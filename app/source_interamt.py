"""Источник: INTERAMT — портал вакансий госслужбы (города, земли, госпредприятия).

Поиск вокруг города пользователя (PLZ + радиус) по нескольким запросам из config: вся сфера «IT und Telekommunikation»
и ключевые слова (Digitalisierung, Automatisierung, Projektmanagement, KI, Junior …) во всех сферах.
Сайт на Wicket: форма поиска → список (по 10, «mehr laden» через Ajax) → текст объявления со страницы вакансии."""
import http.cookiejar
import re
import time
import urllib.parse
import urllib.request

from .source_arbeitnow import html_to_text

BASE = "https://interamt.de/koop/app/"
IT_FIELD = "check13"  # чекбокс «IT und Telekommunikation» в форме Detailsuche
F = "stellensucheFilterAttributes."


class Session:
    def __init__(self):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.op.addheaders = [("User-Agent", "Mozilla/5.0 (job-search-mvp/0.1)")]

    def get(self, url, data=None, headers=None):
        req = urllib.request.Request(url, data=data, headers=headers or {})
        with self.op.open(req, timeout=60) as r:
            return r.geturl(), r.read().decode("utf-8", "replace")


def _cells(row):
    return {f: re.sub(r"\s+", " ", html_to_text(v)).strip()
            for f, v in re.findall(r'(?s)data-field="([^"]+)"[^>]*>(.*?)</td>', row)}


def _rows(page):
    out = []
    for row in re.findall(r'(?s)<tr class="ia-e-table__row">(.*?)</tr>', page):
        c = _cells(row)
        m = re.match(r"(\d+)", c.get("StellenangebotId", ""))
        if m:
            c["id"] = m.group(1)
            out.append(c)
    return out


def search(sess, plz, radius, text="", it_field=False, max_more=30):
    """Все строки результата одного запроса."""
    url, page = sess.get(BASE + "stellensuche")
    form = re.search(r'(?s)<form[^>]*aria-label="Stellendetailsuche".*?</form>', page).group(0)
    action = urllib.parse.urljoin(url, re.search(r'action="([^"]+)"', form).group(1).replace("&amp;", "&"))
    data = [(re.search(r'name="([^"]+)"', h).group(1), (re.search(r'value="([^"]*)"', h) or [None, ""])[1])
            for h in re.findall(r'<input\b[^>]*type="hidden"[^>]*>', form) if 'name="' in h]
    data += [(F + "plzDistance:PLZ", plz), (F + "plzDistance:" + F + "maxEntfernung", str(radius)),
             (F + "suchtextContainer:" + F + "suchText", text)]
    if it_field:
        data.append((F + "fachrichtungCluster:inputCell:checkGroup", IT_FIELD))
    data.append(("navFooter:navFooter_body:submitRow:actions:0:button", "1"))
    url, page = sess.get(action, urllib.parse.urlencode(data).encode())
    rows, seen = [], set()
    base = url.rsplit("/", 1)[1]
    for _ in range(max_more + 1):
        for r in _rows(page):
            if r["id"] not in seen:
                seen.add(r["id"])
                rows.append(r)
        lm = re.search(r'"u":"(\./trefferliste\?[^"]*loadMoreLink)"', page)
        if not lm:
            break
        time.sleep(0.3)
        _, page = sess.get(urllib.parse.urljoin(url, lm.group(1)),
                           headers={"Wicket-Ajax": "true", "Wicket-Ajax-BaseURL": base,
                                    "X-Requested-With": "XMLHttpRequest", "Accept": "text/xml"})
    return rows


def detail_text(sess, sid):
    t = html_to_text(sess.get(f"{BASE}stelle?id={sid}")[1])
    i = t.find("Stellenbeschreibung")
    t = t[i + len("Stellenbeschreibung"):] if i >= 0 else t
    j = t.find("Zurück zur Trefferliste")
    t = t[:j] if j > 0 else t
    return re.sub(r"\n\s*\n+", "\n\n", t).strip()


def _date(d):
    m = re.match(r"(\d{2})\.(\d{2})\.(\d{4})", d or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def fetch(queries, plz="", radius=50, known=lambda sid: False, log=print):
    """queries: список {"text": "...", "it": bool}. Возвращает [(job, raw, query_label)]."""
    sess = Session()
    found = {}
    for q in queries:
        label = q.get("text") or "IT und Telekommunikation"
        try:
            for r in search(sess, plz, radius, q.get("text", ""), q.get("it", False)):
                found.setdefault(r["id"], (r, label))
        except Exception as e:
            log(f"Interamt «{label}», ошибка: {e}")
    out = []
    for sid, (r, label) in found.items():
        if known(sid):
            continue
        try:
            desc = detail_text(sess, sid)
            time.sleep(0.3)
        except Exception:
            desc = ""
        km = re.match(r"(\d+)", r.get("EntfernungString", ""))
        pay = r.get("TarifEbeneDisplayString") or r.get("BesoldungGruppeDisplayString") or ""
        head = " · ".join(x for x in [pay and f"Vergütung: {pay}", r.get("Dienstort") and f"Arbeitsort: {r['Dienstort']}",
                                       r.get("Bewerbungsfrist") and f"Bewerbungsfrist: {r['Bewerbungsfrist']}"] if x)
        out.append(({
            "source": "interamt", "source_id": sid, "title": r.get("Stellenbezeichnung", ""),
            "company": r.get("Behoerde", ""), "location": re.sub(r"^\d{5}\s*", "", r.get("PLZOrte", "")),
            "distance_km": int(km.group(1)) if km else None,
            "remote": 1 if re.search(r"hybrid|home", r.get("Dienstort", ""), re.I) else 0,
            "url": f"{BASE}stelle?id={sid}", "external_url": f"{BASE}stelle?id={sid}",
            "published": _date(r.get("Von")), "description": ((head + "\n\n") if head else "") + desc[:14500],
        }, r, label))
    return out
