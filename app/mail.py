"""Почта: читаем Gmail по IMAP (только чтение), находим ответы работодателей на отклики, ИИ определяет тип письма.

Ничего не удаляем, не отправляем и не помечаем прочитанным (папки открываются readonly, письма — BODY.PEEK).
В OpenAI уходят только письма, похожие на ответ по отклику (совпала фирма / вакансия / слова про Bewerbung)."""
import email
import email.header
import email.utils
import html
import imaplib
import json
import os
import re
from datetime import datetime, timedelta

from .scoring import ScoringError, _chat, lang_rule

IMAP_HOST = "imap.gmail.com"
APPLIED = ("unterlagen", "beworben", "antwort", "interview", "angebot")
# Статус может только «расти»: подтверждение получения не откатит собеседование обратно
RANK = {"unterlagen": 0, "beworben": 1, "antwort": 2, "interview": 3, "absage": 4, "angebot": 5}
TYP_STATUS = {"eingang": "beworben", "aufgabe": "antwort", "einladung": "interview", "absage": "absage", "rueckfrage": "antwort", "angebot": "angebot"}
TYP_RU = {"eingang": "подтверждение получения", "einladung": "приглашение на собеседование", "absage": "отказ",
          "rueckfrage": "вопрос от работодателя", "aufgabe": "задание / тест", "angebot": "предложение работы", "sonstiges": "другое"}
# Тема письма, которая точно про отклик (без этого письмо без явного совпадения с фирмой к ИИ не попадает)
BEWERBUNG_WORDS = re.compile(r"bewerbung|application|vorstellungsgespräch|bewerbungsgespräch|ihre unterlagen", re.I)
# Слова из названий фирм, которые сами по себе ничего не значат: города, регионы, типовые слова
GENERIC = {"ruhr", "rhein", "rheinland", "westfalen", "nordrhein", "niederrhein", "mülheim", "muelheim", "essen",
           "duisburg", "oberhausen", "düsseldorf", "bochum", "dortmund", "gelsenkirchen", "krefeld", "neuss", "solingen",
           "wuppertal", "ratingen", "moers", "hagen", "witten", "herne", "bottrop", "velbert", "remscheid", "stadt",
           "städtische", "sparkasse", "bank", "verwaltung", "verwaltungs", "gemeinde", "kreis", "land", "west", "nord",
           "süd", "ost", "deutsche", "germany", "europe", "international", "consulting", "solutions", "systeme",
           "systems", "technik", "digital", "personal", "fachpersonal", "recruiting", "engineering", "software",
           "verbund", "verkehrsverbund", "werke", "stadtwerke", "management", "partner", "gruppe", "team",
           "marketing", "automation", "automatisierung", "media", "data", "daten", "services", "service", "technology",
           "technologies", "professionals", "recruiting", "personaldienstleistungen", "umwelttechnik", "holding",
           # слова из темы наших же инициативных писем («Einstieg in Digitalisierung, IT & Prozessmanagement») — не признак фирмы
           "digitalisierung", "prozessmanagement", "einstieg", "landes", "ministerium"}
# Уведомления соцсетей и рассылки вакансий — не ответы работодателей (отсекаем без ИИ)
NETWORK_NOISE = re.compile(r"invitations@linkedin|messages-noreply@linkedin|notifications?@linkedin|jobalerts?-noreply|"
                           r"jobs-listings@linkedin|security-noreply|jobalert\.indeed|@jobalert|kontaktanfrage|"
                           r"mailrobot@mail\.xing|news@|newsletter|getbaito\.com|joinrs\.com", re.I)
# Рассылки с подборками вакансий (StudySmarter «Direktbewerbung: …» и т. п.): в тексте фраза-реклама
# «Wir senden deine Bewerbung direkt an …» — это обещание после клика, а не факт; такие письма — не ответ работодателя.
JOB_ADS = re.compile(r"diese E-Mail, weil du dich für (Job|Stellen)[- ]?(empfehlung|alarm|alert|vorschl)|"
                     r"Jobempfehlungen (auf|von|bei) |^Direktbewerbung:", re.I | re.M)
FREEMAIL = {"gmail", "googlemail", "gmx", "web", "outlook", "hotmail", "yahoo", "t-online", "icloud", "posteo"}
ATS = {"personio", "softgarden", "workday", "myworkdayjobs", "successfactors", "join", "smartrecruiters", "greenhouse",
       "lever", "recruitee", "onlyfy", "prescreen", "rexx", "dvinci", "umantis", "concludis", "jobteaser", "stepstone",
       "indeed", "xing", "linkedin", "bite", "talention", "coveto", "haufe", "milch-zucker", "compleet"}

PROMPT = """Du analysierst eine E-Mail an einen Bewerber und ordnest sie seinen Bewerbungen zu.

## Bewerbungen des Kandidaten (id: Firma — Stelle)
{jobs}

## E-Mail
Von: {sender}
Betreff: {subject}
Datum: {date}
Text:
{body}

## Aufgabe
Antworte als JSON:
{{
  "job_id": <id aus der Liste oder null, wenn unklar oder ohne Bezug>,
  "typ": "eingang" (Eingangsbestätigung) |
         "einladung" (NUR Einladung zu einem Gespräch/Interview/Telefonat/Videocall/Probearbeit mit dem Arbeitgeber) |
         "aufgabe" (Online-Test, Persönlichkeitstest, Fragebogen, Assessment, Aufgabe/Case zum Bearbeiten) | "absage" |
         "rueckfrage" (Rückfrage, Unterlagen/Termin gewünscht, Bitte um Rückruf) | "angebot" (Vertragsangebot) |
         "sonstiges" (Bezug zur Bewerbung, aber nichts davon) |
         "kein_bezug" (Werbung, Newsletter, Jobalarme, Stellenvorschläge, LinkedIn-/XING-Kontaktanfragen und
                       Netzwerk-Benachrichtigungen, Konto-/Systemmails, andere Themen),
  Wichtig: Kundenpost einer Firma, die zugleich Anbieter des Kandidaten ist (Strom, Internet, Telefon, Bank,
  Versicherung: Vertrag, Tarif, Rechnung, Anschluss, Kündigung eines Vertrags, Zählerstand) ist "kein_bezug" — auch wenn
  er sich bei dieser Firma beworben hat.
  Wichtig: Jobempfehlungen von Jobbörsen/Plattformen (z. B. StudySmarter „Exklusive Direktbewerbung“, „diese Stelle passt
  zu dir“) sind "kein_bezug" — auch wenn dort steht „Wir senden deine Bewerbung direkt an …“: das beschreibt nur, was nach
  einem Klick passieren WÜRDE. Schreibe nie, dass etwas gesendet wurde/wird, wenn es nur angeboten wird.
  Wichtig: Das Wort „Einladung“ allein reicht nicht — eine Kontakt-Einladung ist "kein_bezug", eine Test-Einladung ist "aufgabe".
  "zusammenfassung_ru": "1–2 предложения по-русски: что пишет работодатель",
  "termin": "YYYY-MM-DD HH:MM" oder null (nur wenn ein konkreter Termin genannt ist),
  "handlung_ru": "что кандидату нужно сделать, по-русски; пусто, если ничего",
  "firma": "Name des Arbeitgebers aus der E-Mail (nicht die Jobbörse) oder null",
  "stelle": "Stellentitel aus der E-Mail oder null"
}}"""


def _decode(data, charset):
    """bytes → str. Неизвестная или кривая кодировка («binary», «x-unknown» и т. п.) не должна ронять всю проверку почты."""
    try:
        return data.decode(charset or "utf-8", errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def _dec(s):
    if not s:
        return ""
    out = []
    for part, enc in email.header.decode_header(s):
        out.append(_decode(part, enc) if isinstance(part, bytes) else part)
    return "".join(out)


def _body(msg):
    plain, htm = "", ""
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_maintype() == "multipart" or part.get("Content-Disposition", "").startswith("attachment"):
            continue
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        text = _decode(payload, part.get_content_charset())
        if part.get_content_type() == "text/plain" and not plain:
            plain = text
        elif part.get_content_type() == "text/html" and not htm:
            htm = text
    if not plain and htm:
        plain = re.sub(r"<(br|/p|/div|/li|/tr)[^>]*>", "\n", htm, flags=re.I)
        plain = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(style|script)[^>]*>.*?</\1>", "", plain, flags=re.S | re.I)))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n\n", plain)).strip()


def _tokens(s):
    stop = {"gmbh", "co", "kg", "ag", "se", "mbh", "und", "der", "die", "das", "für", "fur", "the", "deutschland",
            "niederlassung", "office", "group", "holding", "service", "services", "gesellschaft", "aör", "ggmbh", "m", "w", "d"}
    return {t for t in re.findall(r"[a-zäöüß0-9]{3,}", (s or "").lower()) if t not in stop}


def _sender_domain(sender):
    m = re.search(r"<([^<>@\s]+@[^<>\s]+)>", sender or "")  # «Karriere@TÜVNORD <x@tuev-nord.de>» parseaddr не разбирает
    addr = (m.group(1) if m else email.utils.parseaddr(sender)[1]).lower()
    dom = addr.split("@")[-1] if "@" in addr else ""
    parts = dom.split(".")
    return parts[-2] if len(parts) >= 2 else dom


def _distinct(company):
    """Отличительные слова названия фирмы (без городов и типовых слов)."""
    return {t for t in _tokens(company) if len(t) >= 4 and t not in GENERIC}


def _compact_in_domain(company, dom):
    """«TÜV NORD GROUP» ↔ tuev-nord.de: название целиком (умлауты → ae/oe/ue, без пробелов) входит в домен."""
    tr = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
    words = [t for t in re.findall(r"[a-zäöüß0-9]+", (company or "").lower())
             if t not in {"gmbh", "co", "kg", "ag", "se", "mbh", "group", "gruppe", "holding", "und"}]
    compact = "".join(words).translate(tr)
    return len(compact) >= 6 and compact in re.sub(r"[^a-z0-9]", "", dom)


def candidates(sender, subject, body, jobs):
    """Сопоставление письма с откликами без ИИ. Нужен СИЛЬНЫЙ признак: домен отправителя = фирма,
    название фирмы в имени отправителя/теме, номер вакансии в тексте, или тема про Bewerbung + фирма в тексте."""
    head = f"{sender} {subject}".lower()
    text = f"{head} {body[:4000]}".lower()
    dom = _sender_domain(sender)
    subject_is_application = bool(BEWERBUNG_WORDS.search(subject or ""))
    scored = []
    for j in jobs:
        comp = _distinct(j["company"])
        s = 0
        if dom and dom not in FREEMAIL and dom not in ATS and (any(dom == c or (len(c) >= 5 and c in dom) for c in comp)
                                                               or _compact_in_domain(j["company"], dom)):
            s += 10
        if any(re.search(rf"\b{re.escape(c)}\b", head) for c in comp):
            s += 8
        if j.get("source_id") and len(j["source_id"]) >= 8 and j["source_id"].lower() in text:
            s += 10
        if subject_is_application and any(re.search(rf"\b{re.escape(c)}\b", text) for c in comp):
            s += 6
        if s >= 6:
            scored.append((s, j))
    return [j for s, j in sorted(scored, key=lambda x: -x[0])]


def _connect():
    addr, pwd = os.environ.get("MAIL_ADDRESS", ""), os.environ.get("MAIL_APP_PASSWORD", "").replace(" ", "")
    if not addr or not pwd:
        raise ScoringError("Почта не подключена")
    m = imaplib.IMAP4_SSL(IMAP_HOST, timeout=60)  # без тайм-аута соединение могло зависнуть навсегда после сна Mac
    m.login(addr, pwd)
    return m


def test_login(addr, pwd):
    m = imaplib.IMAP4_SSL(IMAP_HOST, timeout=30)
    try:
        m.login(addr, pwd.replace(" ", ""))
    finally:
        try:
            m.logout()
        except Exception:
            pass


def _folders(m):
    """Входящие + папка спама (у немецкого Gmail она называется по-разному, ищем по флагу \\Junk)."""
    out = ["INBOX"]
    typ, data = m.list()
    for line in data or []:
        line = line.decode(errors="replace")
        if "\\Junk" in line:
            name = line.rsplit(' "/" ', 1)[-1].strip()
            out.append(name if name.startswith('"') else f'"{name}"')
    return out


def check(db, progress=None, notify=None):
    """Читает новые письма с момента последней проверки, привязывает к откликам, обновляет статусы."""
    jobs = db.q(f"SELECT id, company, title, source_id, status FROM jobs WHERE status IN {APPLIED}")
    # все вакансии за 90 дней — на случай, если отклик отправлен напрямую и не отмечен в системе
    all_jobs = db.q("SELECT id, company, title, source_id, status FROM jobs WHERE created_at >= date('now', '-90 day')")
    last = db.q("SELECT last_at FROM query_runs WHERE query_key='__mail_last__'")
    start = datetime.fromisoformat(last[0]["last_at"]) - timedelta(days=1) if last else datetime.now() - timedelta(days=21)
    since = start.strftime("%d-%b-%Y")
    m = _connect()
    stats = {"geprueft": 0, "zugeordnet": 0, "neu_wichtig": 0}
    try:
        for folder in _folders(m):
            if m.select(folder, readonly=True)[0] != "OK":
                continue
            typ, data = m.search(None, "SINCE", since)
            ids = (data[0] or b"").split()
            for num in ids[-300:]:
                typ, raw = m.fetch(num, "(BODY.PEEK[])")
                if typ != "OK" or not raw or not raw[0]:
                    continue
                try:  # одно «кривое» письмо не должно останавливать проверку всех остальных
                    msg = email.message_from_bytes(raw[0][1])
                    mid = msg.get("Message-ID") or f"{folder}-{num.decode()}-{msg.get('Date')}"
                    if db.q("SELECT 1 FROM mails WHERE msg_id=?", (mid,)):
                        continue
                    sender, subject = _dec(msg.get("From")), _dec(msg.get("Subject"))
                    own = os.environ.get("MAIL_ADDRESS", "").lower()
                    if own and own in sender.lower():
                        db.x("INSERT OR IGNORE INTO mails(msg_id, typ, checked_at) VALUES(?, 'eigene', ?)", (mid, _now()))
                        continue
                    if NETWORK_NOISE.search(sender + " " + subject):
                        db.x("INSERT OR IGNORE INTO mails(msg_id, typ, checked_at) VALUES(?, 'kein_bezug', ?)", (mid, _now()))
                        continue
                    body = _body(msg)
                    if JOB_ADS.search(subject) or JOB_ADS.search(body[-1500:] + "\n" + body[:300]):
                        db.x("INSERT OR IGNORE INTO mails(msg_id, typ, checked_at) VALUES(?, 'kein_bezug', ?)", (mid, _now()))
                        continue
                    stats["geprueft"] += 1
                    cands = candidates(sender, subject, body, jobs)
                    if not cands and BEWERBUNG_WORDS.search(subject or ""):
                        # фирма не среди отмеченных откликов, но тема явно про Bewerbung — ищем среди всех вакансий
                        cands = candidates(sender, subject, body, all_jobs)
                    if not cands and not BEWERBUNG_WORDS.search(subject or ""):
                        db.x("INSERT OR IGNORE INTO mails(msg_id, typ, checked_at) VALUES(?, 'kein_bezug', ?)", (mid, _now()))
                        continue
                    pool = (cands or jobs)[:12]  # нет совпадения, но тема явно про Bewerbung — даём ИИ выбрать из откликов
                    try:
                        res = json.loads(_chat([{"role": "user", "content": PROMPT.format(
                            jobs="\n".join(f"{j['id']}: {j['company']} — {j['title']}" for j in pool),
                            sender=sender, subject=subject, date=msg.get("Date", ""), body=body[:5000]) + "\n\n" + lang_rule()}]))
                    except (ScoringError, json.JSONDecodeError) as e:
                        if progress:
                            progress.log(f"Почта: не удалось разобрать письмо «{subject[:50]}»: {e}")
                        continue
                    jid = res.get("job_id") if res.get("job_id") in {j["id"] for j in pool} else None
                    rtyp = res.get("typ") or "sonstiges"
                    if rtyp == "kein_bezug":  # не по теме — ничего из письма не храним
                        db.x("INSERT OR IGNORE INTO mails(msg_id, typ, checked_at) VALUES(?, 'kein_bezug', ?)", (mid, _now()))
                        continue
                    when = email.utils.parsedate_to_datetime(msg.get("Date")).isoformat() if msg.get("Date") else _now()
                    db.x("""INSERT OR IGNORE INTO mails(msg_id, job_id, typ, sender, subject, received_at, summary_ru,
                            termin, handlung_ru, folder, seen, checked_at) VALUES(?,?,?,?,?,?,?,?,?,?,0,?)""",
                         (mid, jid, rtyp, sender, subject, when, res.get("zusammenfassung_ru"), res.get("termin"),
                          res.get("handlung_ru"), folder.strip('"'), _now()))
                    if not jid and rtyp in ("eingang", "einladung", "absage", "rueckfrage", "angebot", "aufgabe") and res.get("firma"):
                        jid = _create_job_from_mail(db, res)  # отклик был мимо системы — заводим карточку, чтобы ничего не терялось
                        db.x("UPDATE mails SET job_id=? WHERE msg_id=?", (jid, mid))
                    if jid:
                        stats["zugeordnet"] += 1
                        _apply(db, jid, rtyp, res, subject)
                    if rtyp in ("einladung", "rueckfrage", "angebot", "aufgabe"):
                        stats["neu_wichtig"] += 1
                        if notify:
                            company = next((j["company"] for j in pool if j["id"] == jid), sender)
                            notify(f"{TYP_RU.get(rtyp)}: {company}", res.get("zusammenfassung_ru") or subject)
                except Exception as e:
                    if progress:
                        progress.log(f"Почта: пропущено письмо из-за ошибки — {str(e)[:120]}")
                    continue
    finally:
        try:
            m.logout()
        except Exception:
            pass
    db.x("INSERT OR REPLACE INTO query_runs(query_key, last_at) VALUES('__mail_last__', ?)", (_now(),))
    return stats


def _create_job_from_mail(db, res):
    import hashlib
    firma, stelle = res["firma"].strip(), (res.get("stelle") or "Bewerbung (aus E-Mail)").strip()
    sid = hashlib.sha1(f"{firma}|{stelle}".lower().encode()).hexdigest()[:16]
    row = db.q("SELECT id FROM jobs WHERE source='mail' AND source_id=?", (sid,))
    if row:
        return row[0]["id"]
    # Сначала ищем уже отправленный отклик в эту фирму с похожим названием (ИИ иногда не узнаёт карточку,
    # например ответ на «Nachfrage zu meiner Bewerbung …»): иначе появляется дубль, а исходная карточка висит «без ответа».
    from .filters import dedup_key, same_company
    key = dedup_key(stelle, firma)
    words = {w for w in key.split("|")[0].split() if len(w) > 3}
    best, best_n = None, 0
    for r in db.q(f"SELECT id, title, company FROM jobs WHERE applied_at IS NOT NULL AND status IN {APPLIED}"):
        rk = dedup_key(r["title"], r["company"])
        if not same_company(key.split("|")[1], rk.split("|")[1]):
            continue
        n = len(words & {w for w in rk.split("|")[0].split() if len(w) > 3})
        if n > best_n:
            best, best_n = r["id"], n
    if best and (best_n >= 2 or best_n >= len(words)):
        return best
    jid = db.x("""INSERT INTO jobs(source, source_id, dedup_key, category, query, title, company, location, url, description, raw,
                  via, score, relevanz, ai, status, applied_at, status_changed_at, created_at, pre_relevanz)
                  VALUES('mail', ?, ?, 'projekt', 'из почты', ?, ?, '', '', 'Карточка создана автоматически из письма работодателя.',
                  '{}', 'E-Mail', 0, 0, '{}', 'beworben', ?, ?, ?, 10)""",
               (sid, f"{stelle.lower()}|{firma.lower()}", stelle, firma, _now(), _now(), _now()))
    db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (jid, _now(), "beworben"))
    return jid


def _apply(db, jid, rtyp, res, subject):
    """Переносит карточку в нужную колонку (только вперёд) и дописывает заметку."""
    row = db.q("SELECT status, notes FROM jobs WHERE id=?", (jid,))[0]
    new = TYP_STATUS.get(rtyp)
    if new and RANK.get(new, 0) > RANK.get(row["status"], 0):
        db.x("UPDATE jobs SET status=?, status_changed_at=? WHERE id=?", (new, _now(), jid))
        if new == "beworben":
            db.x("UPDATE jobs SET applied_at=COALESCE(applied_at, ?) WHERE id=?", (_now(), jid))
        db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (jid, _now(), new))
    line = f"📧 {datetime.now():%d.%m.} {TYP_RU.get(rtyp, rtyp)}: {res.get('zusammenfassung_ru') or subject}"
    if res.get("termin"):
        line += f" — ТЕРМИН: {res['termin']}"
    db.x("UPDATE jobs SET notes=? WHERE id=?", (((row["notes"] or "") + "\n" + line).strip(), jid))


def _now():
    return datetime.now().isoformat(timespec="seconds")
