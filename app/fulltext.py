"""Полный текст вакансии по ссылке из письма-подписки — только с площадок, где это не запрещено и не закрыто.

Письма дают лишь название, фирму и город; без текста ИИ оценивает по названию (потолок 60).
Открываем одну страницу вакансии, как при обычном клике, и берём описание:
сначала из разметки JobPosting (JSON-LD), иначе — текст страницы вокруг раздела «Aufgaben».

StepStone, Indeed, LinkedIn и XING сюда не входят: их правила запрещают автоматический сбор, есть риск бана аккаунта.
Adzuna, jobvector и meinestadt отвечают 403 (защита от ботов) — не обходим, просто не включаем."""
import html
import json
import re
import urllib.request
from urllib.parse import urlparse

from .source_arbeitnow import html_to_text

# via (площадка из письма) → домены, на которые должна вести ссылка после переадресации
ALLOWED = {
    "Absolventa": ("absolventa.de",),
    "Stellenanzeigen.de": ("stellenanzeigen.de",),
    "Kimeta": ("kimeta.de",),
    "heise Jobs": ("jobs.heise.de", "jobs2.heise.de"),
    "yourfirm": ("yourfirm.de",),
}
FORBIDDEN = ("stepstone.", "indeed.", "linkedin.", "xing.")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"


class _StopForbidden(urllib.request.HTTPRedirectHandler):
    """Не идём по переадресации на запрещённые площадки (трекинговая ссылка могла вести туда)."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if any(f in urlparse(newurl).netloc for f in FORBIDDEN):
            raise urllib.error.URLError("redirect to forbidden site")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_StopForbidden)


def supported(via):
    return via in ALLOWED


def _from_jsonld(page):
    for block in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.S | re.I):
        if "JobPosting" not in block:
            continue
        try:
            data = json.loads(block)
        except ValueError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for it in items:
            if isinstance(it, dict) and "JobPosting" in str(it.get("@type")) and it.get("description"):
                return html_to_text(html.unescape(it["description"]))
    return ""


def _from_page(page):
    body = re.sub(r"<(script|style|noscript|nav|header|footer|svg|form)\b.*?</\1>", " ", page, flags=re.S | re.I)
    text = html_to_text(body)
    text = "\n".join(l.strip() for l in text.splitlines() if l.strip())
    m = re.search(r"\b(Deine|Ihre|Deine zukünftigen|Ihre zukünftigen)?\s*Aufgaben\b", text)
    if not m:
        return ""
    return text[max(0, m.start() - 1500): m.start() + 6000]


def fetch(url, via, title):
    """Полный текст или "" (не та площадка, ошибка, страница не про эту вакансию)."""
    if via not in ALLOWED or not url:
        return ""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "de-DE,de;q=0.9"})
    with _opener.open(req, timeout=20) as r:
        final = r.geturl()
        page = r.read(3_000_000).decode("utf-8", "replace")
    if not any(d in urlparse(final).netloc for d in ALLOWED[via]):
        return ""
    # страница должна быть про эту вакансию (вакансию могли снять — тогда там поиск или главная)
    head = html.unescape((re.search(r"<title>(.*?)</title>", page, re.S | re.I) or [None, ""])[1])
    from .enrich import similar_title
    h1 = html_to_text((re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S | re.I) or [None, ""])[1])
    if not similar_title(title, head) and not similar_title(title, h1):
        return ""
    text = _from_jsonld(page) or _from_page(page)
    return text.strip()[:15000]
