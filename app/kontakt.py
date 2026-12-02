"""Контакт для отклика (из вставленного текста вакансии) и отправка отклика по e-mail с вашего Gmail.

Отправка происходит ТОЛЬКО по нажатию кнопки в интерфейсе (с подтверждением) — система сама ничего не шлёт."""
import os
import re
import smtplib
from email.message import EmailMessage
from pathlib import Path

from . import bewerbung

def _signature():
    """Подпись письма: имя и телефон из настроек (config.json → absender)."""
    s = bewerbung.sender()
    return s["name"] + (f"\nTel.: {s['telefon']}" if s["telefon"] else "")


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PERSON = re.compile(r"\b(Frau|Herr|Herrn)[ \t]+((?:Dr\.[ \t]+)?[A-ZÄÖÜ][\wäöüß'-]+(?:[ \t]+[A-ZÄÖÜ][\wäöüß'-]+){0,2})")
_NOT_NAME = re.compile(r"^(Am|Im|An|In|Auf|Zum|Zur|Str|Platz|Allee|Weg|Ring|E-?Mail|Telefon|Tel|Fax|Mobil|"
                       r"Stadt|Klingenstadt|Kreis|Gemeinde|Amt|Fachbereich|Abteilung|Team|Personal|GmbH|AG|Bewerbung)$|str\.?$|straße$|strasse$|weg$|platz$|allee$", re.I)
_CONTACT = re.compile(r"Ansprechpartner(?:in|:in|\*in|/in)?(?:nen)?\s*:?\s*"
                      r"((?:Frau|Herrn?|[A-ZÄÖÜ][\wäöüß'-]+)(?:[ \t]+(?:Dr\.[ \t]+)?[A-ZÄÖÜ][\wäöüß'-]+){1,2})")
_REF = re.compile(r"Referenz-?(?:nummer|nr\.?)\s*:?\s*([\w-]{6,})", re.I)


def parse(text, job=None):
    """Достаёт из текста e-mail, обращение и номер вакансии."""
    emails = [e.rstrip(".") for e in _EMAIL.findall(text or "")]
    emails = [e for e in emails if not re.search(r"noreply|no-reply|datenschutz|privacy", e, re.I)]
    # предпочитаем адрес, который стоит после «E-Mail:» в блоке контактов
    m = re.search(r"E-?Mail\s*:?\s*\[?([\w.+-]+@[\w-]+(?:\.[\w-]+)+)", text or "", re.I)
    email = m.group(1).rstrip(".") if m else (emails[-1] if emails else "")
    p = _PERSON.findall(text or "")
    anrede = ""
    if p:
        title, name = p[-1]
        parts = []
        for w in name.split():  # «Herr Aslan Am Thyssenhaus» → только «Aslan»
            if _NOT_NAME.search(w):
                break
            parts.append(w)
        surname = (parts or name.split())[-1]
        anrede = f"Sehr geehrte Frau {surname}," if title == "Frau" else f"Sehr geehrter Herr {surname},"
    # «Ansprechpartner: Claudia Zwanzig» без Frau/Herr (Interamt и др.). Пол по имени не угадываем —
    # нейтральное деловое обращение «Guten Tag Claudia Zwanzig,»; его можно поправить в поле «Обращение».
    a = _CONTACT.search(text or "")
    if a and not re.match(r"(Frau|Herrn?)\b", a.group(1)):
        words = []
        for w in a.group(1).split():  # до первого «не-имени» (E-Mail, Stadt, Straße …)
            if _NOT_NAME.search(w):
                break
            words.append(w)
        if len(words) >= 2 and not any(re.search(r"^stadt|stadt$|kreis$|amt$|verwaltung|werke$|gmbh", w, re.I) for w in words):
            anrede = f"Guten Tag {' '.join(words[:3])},"
    r = _REF.search(text or "")
    ref = r.group(1) if r else (job["source_id"] if job and job.get("source") == "arbeitsagentur" else "")
    return {"email": email, "anrede": anrede, "ref": ref}


def _bereich(title):
    """«Initiativbewerbung – Einstieg in X» → «für eine Einstiegsposition in X»."""
    b = title.split("–", 1)[-1].strip()
    return f"für eine Einstiegsposition in {b[len('Einstieg in '):]}" if b.startswith("Einstieg in ") else f"als {b}"


def clean_title(title):
    return re.sub(r"\s*\((m|w|d|f|x|gn|all)[^)]*\)\s*", " ", title or "", flags=re.I).strip()


def email_draft(job, letter):
    title = clean_title(job["title"])
    ref = job.get("ref") or ""
    anrede = job.get("contact_anrede") or (letter or {}).get("anrede") or "Sehr geehrte Damen und Herren,"
    ref_part = f" (Ref.-Nr. {ref})" if ref else ""
    subject = f"Bewerbung als {title}" + (f" – Ref.-Nr. {ref}" if ref else "")
    intro = f"anbei sende ich Ihnen meine Bewerbungsunterlagen für die Stelle als {title}{ref_part}."
    if job.get("source") == "initiativ":  # вакансии нет: «Initiativbewerbung im Bereich …»
        bereich = _bereich(title)
        subject = (letter or {}).get("betreff") or f"Initiativbewerbung – {title.split('–', 1)[-1].strip()}"
        intro = f"anbei sende ich Ihnen meine Initiativbewerbung {bereich}."
    body = (f"{anrede}\n\n"
            f"{intro}\n\n"
            "Im Anhang finden Sie mein Anschreiben, meinen Lebenslauf und meine Zeugnisse. "
            "Über die Einladung zu einem persönlichen Gespräch freue ich mich sehr.\n\n"
            f"Mit freundlichen Grüßen\n{_signature()}")
    return {"to": job.get("contact_email") or "", "subject": subject, "body": body}


def reminder_draft(job):
    """Короткое напоминание работодателю. Шаблон без ИИ — ничего не стоит и не придумывает фактов."""
    title = clean_title(job["title"])
    ref = job.get("ref") or ""
    anrede = job.get("contact_anrede") or "Sehr geehrte Damen und Herren,"
    ref_part = f" (Ref.-Nr. {ref})" if ref else ""
    a = (job.get("applied_at") or "")[:10]
    datum = f"am {a[8:10]}.{a[5:7]}.{a[:4]} " if len(a) == 10 else ""
    first = f"{datum}habe ich mich bei Ihnen als {title}{ref_part} beworben."
    subject = f"Nachfrage zu meiner Bewerbung als {title}"
    if job.get("source") == "initiativ":  # инициативный отклик: «meine Initiativbewerbung als …»
        first = f"{datum}habe ich Ihnen meine Initiativbewerbung {_bereich(title)} gesendet."
        subject = "Nachfrage zu meiner Initiativbewerbung"
    r = (job.get("reminded_at") or "")[:10]
    if len(r) == 10:  # повторное напоминание (второе и последнее): вежливо, коротко, с интересом к позиции
        subject = "Erneute " + subject
        body = (f"{anrede}\n\n"
                f"{first} Am {r[8:10]}.{r[5:7]}.{r[:4]} hatte ich bereits nach dem Stand gefragt, bisher aber noch keine "
                "Rückmeldung erhalten. Ich bin weiterhin sehr interessiert und würde mich freuen, kurz zu erfahren, "
                "ob meine Bewerbung noch berücksichtigt wird.\n\n"
                "Vielen Dank für Ihre Zeit.\n\n"
                f"Mit freundlichen Grüßen\n{_signature()}")
        return {"to": job.get("contact_email") or "", "subject": subject, "body": body, "again": True}
    body = (f"{anrede}\n\n"
            f"{first} Bisher habe ich noch keine Rückmeldung erhalten. "
            "Daher möchte ich gerne nachfragen, wie der aktuelle Stand meiner Bewerbung ist.\n\n"
            "Über eine kurze Rückmeldung freue ich mich.\n\n"
            f"Mit freundlichen Grüßen\n{_signature()}")
    return {"to": job.get("contact_email") or "", "subject": subject, "body": body}


def reminder_attachments(folder):
    """Документы для напоминания: Anschreiben из папки отклика (если есть), ВСЕГДА утверждённое резюме, дипломы и Urkunde."""
    files = [f for f in (sorted(Path(folder).glob("Anschreiben*.pdf")) if folder and Path(folder).exists() else [])]
    if bewerbung.cv_pdf().exists():
        files.append(bewerbung.cv_pdf())
    if bewerbung.ANLAGEN_DIR.exists():
        files += sorted(bewerbung.ANLAGEN_DIR.glob("*.pdf"))
    return files


def send_reminder(to, subject, body, attachments=()):
    """Напоминание через Gmail. По умолчанию без вложений; attachments — список PDF (если пользователь отметил «приложить»)."""
    addr, pwd = os.environ.get("MAIL_ADDRESS", ""), os.environ.get("MAIL_APP_PASSWORD", "")
    if not addr or not pwd:
        raise RuntimeError("Почта не подключена (вкладка «Статистика» → Почта Gmail)")
    if not _EMAIL.fullmatch(to or ""):
        raise RuntimeError("Некорректный адрес получателя")
    msg = EmailMessage()
    msg["From"] = f"{bewerbung.sender()['name']} <{addr}>"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    for f in attachments:
        msg.add_attachment(Path(f).read_bytes(), maintype="application", subtype="pdf", filename=Path(f).name)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=120) as s:
        s.login(addr, pwd)
        s.send_message(msg)


def send(to, subject, body, folder):
    """Отправка через Gmail (тот же пароль приложения, что и для чтения почты). Вложения — все PDF из папки отклика."""
    addr, pwd = os.environ.get("MAIL_ADDRESS", ""), os.environ.get("MAIL_APP_PASSWORD", "")
    if not addr or not pwd:
        raise RuntimeError("Почта не подключена (вкладка «Статистика» → Почта Gmail)")
    if not _EMAIL.fullmatch(to or ""):
        raise RuntimeError("Некорректный адрес получателя")
    bewerbung.add_anlagen(folder)  # отклики, подготовленные до появления приложений, тоже получат дипломы
    pdfs = bewerbung.ordered_pdfs(folder)
    if not any(f.name.startswith("Anschreiben") for f in pdfs) or not any(f.name.startswith("Lebenslauf") for f in pdfs):
        raise RuntimeError("В папке отклика нет обоих PDF — сначала подготовьте Anschreiben")
    msg = EmailMessage()
    msg["From"] = f"{bewerbung.sender()['name']} <{addr}>"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    for f in pdfs:
        msg.add_attachment(f.read_bytes(), maintype="application", subtype="pdf", filename=f.name)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
        s.login(addr, pwd)
        s.send_message(msg)
    return [f.name for f in pdfs]
