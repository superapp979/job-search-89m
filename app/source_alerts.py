"""Источник: письма-подписки площадок (Indeed, StepStone, XING, LinkedIn и др.) в вашей почте.

Площадки сами присылают новые вакансии по вашим запросам — это официальная функция, без обхода защит.
Из письма берём название, фирму, город и ссылку (ИИ разбирает письмо, т. к. у каждой площадки свой формат).
Полного текста вакансии в письме нет — его можно вставить в карточке перед подготовкой отклика."""
import email
import hashlib
import html
import json
import re
import urllib.parse
from datetime import datetime, timedelta

from . import mail
from .scoring import ScoringError, _chat

PROMPT = """Das ist eine automatische Jobalarm-E-Mail einer Jobbörse. Extrahiere ALLE darin enthaltenen Stellenangebote.
Links sind als [L<n>] markiert. Ignoriere Navigations-, Konto- und Werbelinks („Alle Jobs ansehen“, „Abmelden“ usw.).
"location": Ort immer auf Deutsch und in lateinischer Schrift (z. B. „Эссен (Гибридный формат работы)“ → „Essen (hybrid)“, „Мюнхен“ → „München“).

{text}

Antwort als JSON:
{{"jobs": [{{"title": "...", "company": "...", "location": "...", "link": "L<n>", "snippet": "kurzer Text aus der Mail, falls vorhanden"}}]}}"""


def _canonical(url):
    """Убираем трекинг из ссылок, где это возможно (Indeed: оставляем только id вакансии)."""
    url = html.unescape(url)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    if "indeed." in url and q.get("jk"):
        return f"https://de.indeed.com/viewjob?jk={q['jk'][0]}"
    if "stepstone.de" in url and "/stellenangebote--" in url:
        return url.split("?")[0]
    if "linkedin.com" in url and "/jobs/view/" in url:
        m = re.search(r"/jobs/view/(\d+)", url)
        return f"https://www.linkedin.com/jobs/view/{m.group(1)}/" if m else url
    if "xing.com" in url and "/jobs/" in url:
        return url.split("?")[0]
    return url


def _text_with_links(msg):
    """HTML письма → текст, где каждая ссылка заменена на [Ln]. Возвращает (текст, {Ln: url})."""
    htm = ""
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_type() == "text/html":
            htm = mail._decode(part.get_payload(decode=True) or b"", part.get_content_charset())
            break
    if not htm:
        return mail._body(msg), {}
    links = {}

    def repl(m):
        href, inner = m.group(1), m.group(2)
        label = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", inner))).strip()
        if not label or href.startswith("mailto:"):
            return " " + label + " "
        key = f"L{len(links) + 1}"
        links[key] = _canonical(href)
        return f" [{key}] {label} "

    htm = re.sub(r"<(style|script)[^>]*>.*?</\1>", "", htm, flags=re.S | re.I)
    htm = re.sub(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', repl, htm, flags=re.S | re.I)
    text = re.sub(r"<(br|/p|/div|/tr|/li|/h\d)[^>]*>", "\n", htm, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"[ \t​\xa0]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip(), links


def fetch(db, cfg, progress=None):
    """Новые письма-подписки → список нормализованных вакансий для общего сбора."""
    acfg = cfg.get("mail_alerts") or {}
    senders = acfg.get("senders") or []
    if not acfg.get("enabled", True) or not senders:
        return []
    last = db.q("SELECT last_at FROM query_runs WHERE query_key='__alerts_last__'")
    start = datetime.fromisoformat(last[0]["last_at"]) - timedelta(days=1) if last else datetime.now() - timedelta(days=14)
    m = mail._connect()
    jobs = []
    try:
        # Входящие + «Спам»: Gmail часто кладёт рассылки LinkedIn в спам
        found_msgs = []
        for folder in mail._folders(m):
            if m.select(folder, readonly=True)[0] != "OK":
                continue
            nums = set()
            for s in senders:  # senders: {"часть адреса отправителя": "название площадки"}
                typ, data = m.search(None, "SINCE", start.strftime("%d-%b-%Y"), "FROM", f'"{s}"')
                nums.update((data[0] or b"").split())
            for num in sorted(nums, key=int):
                typ, raw = m.fetch(num, "(BODY.PEEK[])")
                if typ == "OK" and raw and raw[0]:
                    found_msgs.append((num, raw))
        for num, raw in found_msgs:
            msg = email.message_from_bytes(raw[0][1])
            mid = "alert:" + (msg.get("Message-ID") or num.decode())
            if db.q("SELECT 1 FROM mails WHERE msg_id=?", (mid,)):
                continue
            sender = mail._dec(msg.get("From"))
            platform = next((name for s, name in senders.items() if s in sender.lower()), "Подписка")
            text, links = _text_with_links(msg)
            try:
                res = json.loads(_chat([{"role": "user", "content": PROMPT.format(text=text[:12000])}]))
            except (ScoringError, json.JSONDecodeError) as e:
                if progress:
                    progress.log(f"Подписки: не удалось разобрать письмо {platform}: {e}")
                continue
            found = 0
            for j in res.get("jobs") or []:
                url = links.get(str(j.get("link")), "")
                if not j.get("title") or not url:
                    continue
                found += 1
                jobs.append({
                    "source": "mail_alert",
                    "source_id": hashlib.sha1(url.encode()).hexdigest()[:16],
                    "title": j["title"].strip(), "company": (j.get("company") or "").strip(),
                    "location": (j.get("location") or "").strip(), "distance_km": None,
                    "remote": 1 if re.search(r"remote|homeoffice|home-office", json.dumps(j), re.I) else 0,
                    "url": url, "external_url": None,
                    "published": datetime.now().date().isoformat(),
                    "description": (j.get("snippet") or "").strip(), "via": platform,
                })
            db.x("INSERT OR IGNORE INTO mails(msg_id, typ, checked_at) VALUES(?, 'alert', ?)",
                 (mid, datetime.now().isoformat(timespec="seconds")))
            if progress:
                progress.log(f"Подписка {platform}: в письме {found} вакансий")
    finally:
        try:
            m.logout()
        except Exception:
            pass
    db.x("INSERT OR REPLACE INTO query_runs(query_key, last_at) VALUES('__alerts_last__', ?)",
         (datetime.now().isoformat(timespec="seconds"),))
    return jobs
