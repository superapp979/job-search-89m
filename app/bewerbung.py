"""Подготовка отклика: Anschreiben под вакансию (OpenAI) + PDF + папка с документами."""
import html
import json
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

from .core import ROOT, load_config, load_profil, load_profile
from .scoring import ScoringError, _chat, lang_rule

OUT_DIR = ROOT / "bewerbungen"
LEBENSLAUF_DIR = ROOT / "lebenslauf"


def cv_pdf():
    """Утверждённое резюме: файл из config.json → bewerbung.cv_pdf, иначе первый PDF «Lebenslauf*» в lebenslauf/."""
    name = (load_config().get("bewerbung") or {}).get("cv_pdf") or ""
    if name:
        return LEBENSLAUF_DIR / name
    found = sorted(LEBENSLAUF_DIR.glob("Lebenslauf*.pdf")) if LEBENSLAUF_DIR.exists() else []
    return found[0] if found else LEBENSLAUF_DIR / "Lebenslauf.pdf"


def sender():
    """Данные отправителя для писем — из config.json → absender (заполняются в мастере первого запуска)."""
    a = load_config().get("absender") or {}
    return {k: (a.get(k) or "").strip() for k in ("name", "ort", "telefon", "email")}


def file_suffix():
    """«Vorname_Nachname» для имени PDF; без имени — пусто."""
    name = re.sub(r"[^\w-]+", "_", sender()["name"]).strip("_")
    return f"_{name}" if name else ""
ANLAGEN_DIR = ROOT / "lebenslauf" / "anlagen"  # дипломы и Urkunde: прикладываются к каждому отклику


def add_anlagen(folder):
    """Кладёт в папку отклика все PDF из lebenslauf/anlagen (если их там нет или они изменились)."""
    folder = Path(folder)
    for f in sorted(ANLAGEN_DIR.glob("*.pdf")) if ANLAGEN_DIR.exists() else []:
        dst = folder / f.name
        if not dst.exists() or dst.stat().st_size != f.stat().st_size:
            shutil.copy(f, dst)


def ordered_pdfs(folder):
    """PDF отклика в порядке: Anschreiben, Lebenslauf, затем приложения."""
    rank = lambda f: (0 if f.name.startswith("Anschreiben") else 1 if f.name.startswith("Lebenslauf") else 2, f.name)
    return sorted(Path(folder).glob("*.pdf"), key=rank)
def chrome():
    """Браузер для печати письма в PDF: CHROME_PATH, Chrome на Mac, Chrome/Edge на Windows или Chromium (Linux, Docker)."""
    import os
    for c in [os.environ.get("CHROME_PATH", ""), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]:
        if c and Path(c).exists():
            return c
    return next((shutil.which(n) for n in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable")
                 if shutil.which(n)), None)


PROMPT = """Du schreibst ein Anschreiben (Bewerbungsanschreiben) auf Deutsch für den Kandidaten unten.

## Lebenslauf und Weiterbildung des Kandidaten
{cv}

## Stelle
Titel: {title}
Firma: {company}
Ort: {location}
Beschreibung:
{description}

## Hinweise aus der Vorab-Analyse
Passt: {passt}
Tipps: {tipps}

## Regeln
- WAHRHEIT ist das wichtigste: Jede Aussage über den Kandidaten muss sich auf eine konkrete Zeile im Lebenslauf stützen.
  Nichts erfinden und nichts aufwerten: keine Zahlen, Tools, Zertifikate, Branchen, Methoden (z. B. Moderation, Scrum,
  Workshops), Projekte oder Eigenschaften von Projekten, die dort nicht stehen.
  Keine Versprechen über Ergebnisse. Lieber weniger, aber stimmig.
- Weiterbildungsinhalte als „in meiner Weiterbildung“ kennzeichnen, nicht als Berufserfahrung.
- „Langjährig“/„mehrjährig“ nur, wenn der Lebenslauf das für genau diesen Bereich belegt.
- Abschluss des Kandidaten: {ausbildung}. Genau so bezeichnen (ein Studium nicht „Ausbildung“ nennen und umgekehrt).
- RELEVANZ vor Vollständigkeit: Wähle die 2–3 Erfahrungen, die zu DIESER Stelle am besten passen.
  Erfolge und eigene Projekte des Kandidaten (nur erwähnen, wenn sie zur Stelle passen; Details nur aus dem Lebenslauf):
{erfolge}
{hinweise}- KEINE SÄTZE AUS DEM LEBENSLAUF ABSCHREIBEN. Der Personaler hat den Lebenslauf schon. Jede Erfahrung mit eigenen Worten
  und passend zu einer konkreten Aufgabe DIESER Anzeige erzählen: lieber EINE Tätigkeit mit einem anschaulichen Beispiel
  als eine Aufzählung.
- Bei Einstiegs-, Junior- und Sachbearbeiterstellen frühere Leitungsfunktionen nicht betonen (wirkt überqualifiziert).
- SPRACHE: sachlicher, professioneller Geschäftston, klar und ohne Pathos. Nicht kindlich-einfach und keine
  Alltagserzählung („ich habe gemerkt …“), aber auch nicht übertrieben gehoben. Überwiegend kurze Sätze (meist unter
  20 Wörtern), aktive Verben, keine Schachtelsätze. Selbstbewusst, freundlich. Kein Englisch.
- KEINE FLOSKELN: keine Gedankenstriche (– oder —), stattdessen Punkt oder Komma; keine Dreier-Aufzählungen
  von Eigenschaften („motiviert, engagiert und teamfähig“); keine Sätze wie „genau das beschreiben Sie“, „das passt
  perfekt“, „ich bin überzeugt, dass …“, „mit großer Begeisterung“, „Ihr innovatives Unternehmen“, „spricht mich an,
  weil“, „hiermit bewerbe ich mich“, „mit großem Interesse habe ich gelesen“, „Mehrwert“, „spannende Herausforderung“.
- Einstieg mit einem KONKRETEN Bezug: eine bestimmte Aufgabe, ein Produkt, ein Projekt oder ein Detail aus der Anzeige
  (nichts erfinden). Nicht mit „Die Stelle als … passt zu mir“ beginnen.
- Diese Regeln sind nur für dich: NIE im Brief erwähnen oder kommentieren. Tätigkeiten nur nennen, wenn sie wörtlich oder
  sinngemäß im Lebenslauf stehen.
- Aufbau: 1) Einstieg: konkret, warum genau diese Stelle/Aufgabe passt (Bezug auf die Anzeige).
  2) 2–3 konkrete Belege: Anforderungen der Anzeige ↔ passende Erfahrung des Kandidaten.
  3) Lücken positiv auffangen (Weiterbildung, schnelle Einarbeitung), ohne Schwächen zu betonen.
  4) Schluss: Eintritt {eintritt} — genau so, NICHTS hinzufügen (kein „früher möglich“). Getrennt davon: für ein
     Vorstellungsgespräch steht der Kandidat schon jetzt kurzfristig zur Verfügung. Diesen Satz JEDES MAL anders und
     kurz formulieren (keine feste Standardformel). Gespräch ja, Arbeitsbeginn erst ab dem genannten Termin.
- Deutschniveau nicht erwähnen, außer die Anzeige fragt ausdrücklich danach.
- Gehaltsvorstellung: {gehalt}
- Länge: STRENG 170–240 Wörter, 4 Absätze. Kürzer ist besser als länger. Ohne Grußformel und ohne Namen am Ende (das ergänzt die Vorlage).
- Deutsche Briefnorm: Nach der Anrede mit Komma beginnt der erste Satz mit KLEINBUCHSTABEN (z. B. „die Stelle …“),
  außer das erste Wort ist ein Substantiv oder Name.
- Ansprechpartner: Wenn in der Anzeige eine Person genannt ist, „Sehr geehrte Frau …“ / „Sehr geehrter Herr …“,
  sonst „Sehr geehrte Damen und Herren,“.

## Ausgabe als JSON
{{
  "betreff": "Bewerbung als <Stellentitel ohne (m/w/d)>",
  "anrede": "Sehr geehrte ...,",
  "text": "Absätze, getrennt durch eine Leerzeile",
  "gehalt_gefragt": true | false,
  "eintritt_gefragt": true | false,
  "zusammenfassung_ru": "2–3 предложения на чистом русском языке (без немецких слов): что сказано в письме",
  "pruefen_ru": ["что кандидату стоит проверить или дополнить перед отправкой, ПО-РУССКИ; пусто, если нечего"]
}}"""


INITIATIV_RULES = """

## SONDERFALL: INITIATIVBEWERBUNG (es gibt KEINE Stellenanzeige)
Diese Regeln gehen den obigen Regeln zu Aufbau, Betreff und Anrede vor.
- Betreff: „Initiativbewerbung – <Zielbereich ohne Beispiele>“ (Zielbereich steht in der Beschreibung). Der Kandidat ist
  offen für VERSCHIEDENE Positionen in diesem Bereich; die Beispiele aus dem Zielbereich im Text nennen.
- Anrede: „Sehr geehrte Damen und Herren,“ (außer in der Beschreibung ist eine Ansprechperson genannt).
- Haltung: ehrlich, warm, motiviert — kein „Superheld“.
- Aufbau (4 Absätze):
  1) Warum genau DIESES Unternehmen: ein konkreter Bezug NUR aus den Firmeninformationen in der Beschreibung
     (nichts über das Unternehmen erfinden); dann „deshalb bewerbe ich mich initiativ für eine Position in <Bereich> –
     zum Beispiel als <1–2 Beispiele>“.
  2) Persönliche Motivation in 1–2 Sätzen und 2 passende Belege aus dem Lebenslauf.
  3) Lernbereitschaft: Weiterbildung, Erfolge oder eigene Projekte aus dem Lebenslauf als Beleg (1–2 passende).
  4) Teamarbeit + Wunsch, bei genau diesem Unternehmen zu arbeiten; Eintritt + Gespräch (wie oben).
- Nicht von „der Stelle“ oder „der Anzeige“ sprechen — es gibt keine. Keine Anforderungen erfinden.
"""

VERIFY = """Prüfe das folgende Anschreiben streng gegen den Lebenslauf des Kandidaten.

## Lebenslauf und Weiterbildung
{cv}

## Anschreiben
{text}

## Aufgabe
Finde jede Aussage über den Kandidaten, die NICHT eindeutig durch den Lebenslauf belegt ist
(erfundene Tätigkeiten, Methoden wie Moderation/Workshops/Scrum, Branchen, Tools, Zahlen, übertriebene Formulierungen,
falsche Zuordnung von Aufgaben zu Projekten).
Zeiträume beachten: „langjährig“ oder „mehrjährig“ nur, wenn der Lebenslauf das für genau diesen Bereich belegt. Streiche oder korrigiere nur diese Stellen minimal, alles andere bleibt
wörtlich gleich. Absätze beibehalten.
Antwort als JSON: {{"text": "korrigierter Brieftext", "entfernt_ru": ["что убрано или исправлено, по-русски"]}}"""

# Кириллические буквы, похожие на латинские: модель иногда вставляет их в немецкие слова
_HOMOGLYPHS = str.maketrans("аеорсухкмтвнАЕОРСУХКМТВН", "aeopcyxkmtbhAEOPCYXKMTBH")


def clean_text(text):
    text = text.translate(_HOMOGLYPHS)
    # Неразрывные дефисы и тире посреди предложения в деловом письме выглядят чужеродно.
    # Тире между числами (2024 – 2025) оставляем, остальные заменяем запятой.
    text = text.replace("‑", "-").replace("\u00ad", "")
    text = re.sub(r"(?<![\d\s])\s*[–—]\s*(?!\d)|(?<=[^\d\s])[ ]+-[ ]+(?=[^\d\s])", ", ", text)
    text = re.sub(r",\s*([.,;:!?])", r"\1", text)
    # Модель иногда пишет с маленькой буквы и середину письма («… in Leipzig. deshalb bewerbe ich …»):
    # после точки/!/? новое предложение — с большой, кроме сокращений (z. B., u. a., bzw., ca. …)
    abbr = re.compile(r"(?:z\.\s?B\.|u\.\s?a\.|d\.\s?h\.|o\.\s?ä\.|\b(?:z|u|d|o|v|s|e|i|ca|bzw|Nr|evtl|ggf|inkl|usw|etc|bspw|Dr|Hr|Fr|Tel|vgl|sog)\.|\b\d{1,2}\.)\s+$")
    text = re.sub(r"([.!?])(\s+)([a-zäöü])",
                  lambda m: m.group(0) if abbr.search(text[max(0, m.start() - 8):m.start() + 1] + m.group(2))
                  else m.group(1) + m.group(2) + m.group(3).upper(), text)
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    # После «Sehr geehrte …,» с маленькой буквы начинается только первый абзац; остальные — с большой
    return "\n\n".join([paras[0]] + [p[0].upper() + p[1:] for p in paras[1:]]) if paras else text


def slug(s, n=40):
    s = re.sub(r"\((m|w|d|f|x|gn|all)[^)]*\)", "", s or "", flags=re.I)
    s = re.sub(r"[^A-Za-z0-9ÄÖÜäöüß]+", "_", s).strip("_")
    return s[:n].rstrip("_") or "stelle"


BAUSTEINE_FILE = ROOT / "profile" / "bausteine.md"  # свои абзацы пользователя (мастер, шаг «Данные для писем»)

BAUSTEINE_RULES = """

## FREIGEGEBENE ABSÄTZE DES KANDIDATEN (haben VORRANG vor den Regeln zu Aufbau und Belegen oben)
Diese Absätze hat der Kandidat selbst geprüft und freigegeben. Alle Fakten darin sind bestätigt.
<<<
{bausteine}
>>>
So verwendest du sie:
- Absatz 1 schreibst du NEU: konkreter Bezug auf diese Stelle bzw. dieses Unternehmen, 2–3 kurze Sätze.
- Für die Absätze 2 und 3 wählst du die 1–3 freigegebenen Absätze, die zu DIESER Stelle am besten passen. Nie alle verwenden.
- Den Wortlaut nur minimal anpassen: Übergänge, Bezug zur Stelle, Grammatik. KEINE neuen Fakten hinzufügen, nichts übertreiben.
- Passt kein Absatz zur Stelle, dann wie oben beschrieben aus dem Lebenslauf schreiben.
- Anforderungen, die weder im Lebenslauf noch in den Absätzen stehen: KEINE Kenntnisse behaupten.
"""

NOTIZ_RULES = """

## PERSÖNLICHE NOTIZ DES KANDIDATEN (wichtigste Quelle für Absatz 1)
Der Kandidat hat in eigenen Worten (evtl. auf Russisch, evtl. diktiert, daher umgangssprachlich) notiert, warum er sich
gerade hier bewirbt:
<<<{notiz}>>>
- Absatz 1 baut auf dieser Notiz auf: Gedanken sinngemäß in sachliches, professionelles Deutsch übertragen
  (nicht wörtlich übersetzen, Umgangssprache und Füllwörter weglassen, keinen Pathos hinzufügen).
- Nur verwenden, was in der Notiz steht oder durch Lebenslauf/freigegebene Absätze belegt ist. Nichts hinzuerfinden,
  nichts übertreiben. Was zur Stelle nicht passt, weglassen.
- Fakten aus der Notiz gelten als vom Kandidaten bestätigt.
- ALLE Hauptgedanken der Notiz aufnehmen, besonders was ihn am Unternehmen anspricht (z. B. Größe, Struktur,
  Produkte, Branche). Diese Gedanken gehören in Absatz 1.
- Ein Projekt, das schon in Absatz 1 vorkommt, in Absatz 2 NICHT noch einmal erzählen: dort ein anderes Beispiel
  wählen oder nur ein neues Detail ergänzen.
"""


def load_bausteine():
    return BAUSTEINE_FILE.read_text(encoding="utf-8").strip() if BAUSTEINE_FILE.exists() else ""


def _ask_letter(content):
    """Письма пишет модель посильнее (llm.letter_model); если она этому ключу недоступна — обычная выбранная модель."""
    from . import llm
    strong = llm.letter_model()
    try:
        return _chat([{"role": "user", "content": content}], effort="low", model=strong)
    except ScoringError as e:
        if strong == llm.model() or not re.search(r"\b(400|403|404)\b", str(e)):
            raise
        return _chat([{"role": "user", "content": content}], effort="low")


def generate(job, cfg, extra_facts="", notiz=""):
    """extra_facts — дополнительные правдивые факты, подтверждённые кандидатом (их можно использовать в письме).
    notiz — личная заметка «почему именно сюда»: из неё строится первый абзац."""
    cv, _ = load_profile()
    profil = load_profil("main") or {}
    if extra_facts:
        cv += "\n\n## Zusätzliche, vom Kandidaten bestätigte Fakten\n" + extra_facts
    bausteine, notiz = load_bausteine()[:12000], notiz[:2000]
    extra_rules = ""
    if bausteine:  # подтверждённые факты: проверка по резюме (VERIFY) не должна их вычёркивать
        cv += "\n\n## Vom Kandidaten freigegebene Absätze (bestätigt)\n" + bausteine
        extra_rules += BAUSTEINE_RULES.replace("{bausteine}", bausteine)
    if notiz:
        cv += "\n\n## Persönliche Notiz des Kandidaten (bestätigt)\n" + notiz
        extra_rules += NOTIZ_RULES.replace("{notiz}", notiz)
    ai = json.loads(job["ai"]) if job.get("ai") else {}
    bcfg = cfg.get("bewerbung") or {}
    gehalt = bcfg.get("gehaltsvorstellung") or ""
    # то, что человек сам указал в настройках, — тоже факты: проверка не должна вычёркивать дату выхода и собеседование
    bestaetigt = "\n\n## Vom Kandidaten bestätigt\n- Für ein Vorstellungsgespräch kurzfristig verfügbar." + \
        (f"\n- Möglicher Eintritt: {bcfg['eintritt']}" if bcfg.get("eintritt") else "\n- Eintritt: nach Absprache") + \
        (f"\n- Gehaltsvorstellung: {gehalt}" if gehalt else "") + \
        "".join(f"\n- {x}" for x in profil.get("erfolge") or [])
    content = _ask_letter(PROMPT.format(
        cv=cv, title=job["title"], company=job["company"], location=job["location"],
        description=(job["description"] or "(keine Beschreibung)")[:7000],
        passt="; ".join(ai.get("passt_ru") or []) or "-",
        tipps="; ".join(ai.get("anschreiben_tipps_ru") or []) or "-",
        eintritt=bcfg.get("eintritt") or "nach Absprache",
        ausbildung=profil.get("ausbildung") or "siehe Lebenslauf",
        erfolge="\n".join(f"  - {x}" for x in profil.get("erfolge") or []) or "  - (keine Angaben, nur Lebenslauf)",
        hinweise="\n".join(f"- {x}" for x in profil.get("brief_hinweise") or []),
        gehalt=(f"Nur wenn die Anzeige danach fragt: {gehalt}." if gehalt
                else "Nicht erwähnen. Wenn die Anzeige danach fragt, gehalt_gefragt=true setzen."),
    ) + (INITIATIV_RULES if job.get("source") == "initiativ" else "") + extra_rules + "\n\n" + lang_rule())
    try:
        letter = json.loads(content)
    except json.JSONDecodeError:
        raise ScoringError(f"Модель вернула не JSON: {content[:200]}")
    for k in ("betreff", "anrede", "text"):
        if not letter.get(k):
            raise ScoringError(f"В письме нет поля {k}")
    # Второй проход: отдельная проверка письма по резюме — вычёркиваем всё, что не подтверждается
    try:
        checked = json.loads(_ask_letter(VERIFY.format(cv=cv + bestaetigt, text=letter["text"]) + "\n\n" + lang_rule()))
        if checked.get("text") and len(checked["text"]) > len(letter["text"]) * 0.6:
            letter["text"] = checked["text"]
            removed = checked.get("entfernt_ru") or []
            if removed:
                prefix = "Faktenprüfung hat entfernt/korrigiert" if "DEUTSCH" in lang_rule() else "Проверка по резюме убрала/исправила"
                letter["pruefen_ru"] = [f"{prefix}: {r}" for r in removed] + (letter.get("pruefen_ru") or [])
    except (ScoringError, json.JSONDecodeError):
        pass  # проверка не удалась — письмо остаётся, но без второго прохода
    letter["text"] = clean_text(letter["text"])
    letter["betreff"] = letter["betreff"].translate(_HOMOGLYPHS)
    letter["anrede"] = letter["anrede"].translate(_HOMOGLYPHS)
    if notiz:
        letter["notiz"] = notiz  # сохраняем, чтобы «Написать заново» снова использовал заметку
    return letter


def _letter_html(job, letter):
    e = html.escape
    paras = "".join(f"<p>{e(p.strip())}</p>" for p in re.split(r"\n\s*\n", letter["text"]) if p.strip())
    today = date.today().strftime("%d.%m.%Y")
    s = sender()
    return f"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif:wght@400;700&display=swap" rel="stylesheet">
<style>
 @page {{ size: A4; margin: 20mm 22mm 18mm 25mm; }}
 body {{ font: 10.5pt/1.5 "Noto Serif", Georgia, serif; color: #2b2b2b; margin: 0; }}
 .sender {{ text-align: right; font-size: 9.5pt; line-height: 1.5; color: #333; }}
 .sender b {{ color: #1f3550; font-size: 11pt; }}
 .recipient {{ margin-top: 14mm; }}
 .date {{ text-align: right; margin-top: 8mm; }}
 .subject {{ font-weight: 700; color: #1f3550; margin: 8mm 0 6mm; }}
 p {{ margin: 0 0 3.2mm; text-align: left; }}
 .closing {{ margin-top: 6mm; }}
</style></head><body>
<div class="sender"><b>{e(s['name'])}</b><br>{e(s['ort'])}<br>{e(s['telefon'])}<br>{e(s['email'])}</div>
<div class="recipient">{e(job['company'])}<br>{e(job['location'] or '')}</div>
<div class="date">{e(s['ort'])}, {today}</div>
<div class="subject">{e(letter['betreff'])}</div>
<p>{e(letter['anrede'])}</p>
{paras}
<div class="closing"><p>Mit freundlichen Grüßen</p><p>{e(s['name'])}</p></div>
<p style="margin-top:8mm;font-size:9.5pt;color:#555">{"Anlagen: Lebenslauf, Zeugnisse" if any(ANLAGEN_DIR.glob("*.pdf")) else "Anlage: Lebenslauf"}</p>
</body></html>"""


def build_documents(job, letter):
    """Создаёт папку отклика: Anschreiben.pdf (+ .html) и копию резюме. Возвращает путь к папке."""
    folder = OUT_DIR / f"{date.today().isoformat()}_{slug(job['company'], 30)}_{slug(job['title'])}"
    if job.get("bewerbung_dir") and Path(job["bewerbung_dir"]).exists():
        folder = Path(job["bewerbung_dir"])
    folder.mkdir(parents=True, exist_ok=True)
    tech = folder / ".technisch"  # служебные файлы прячем, чтобы в папке были только PDF для отправки
    tech.mkdir(exist_ok=True)
    html_path = tech / "Anschreiben.html"
    html_path.write_text(_letter_html(job, letter), encoding="utf-8")
    pdf_path = folder / f"Anschreiben{file_suffix()}.pdf"
    browser = chrome()
    if browser:
        import os
        sandbox = ["--no-sandbox"] if os.environ.get("IN_DOCKER") else []  # в контейнере Chromium без песочницы
        subprocess.run([browser, *sandbox, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        "--virtual-time-budget=6000", f"--print-to-pdf={pdf_path}", html_path.as_uri()],
                       capture_output=True, timeout=90)
    # ВСЕГДА утверждённое резюме пользователя без изменений (решение 17.11.2026: никаких своих версий резюме)
    cv_src = cv_pdf()
    if cv_src.exists():
        # при отправке прикладываются все PDF из папки: убираем прежнее резюме и устаревшую сборку письмо + резюме
        for old in list(folder.glob("Lebenslauf_*.pdf")) + list(folder.glob("Bewerbung_*_komplett.pdf")):
            old.unlink()
        shutil.copy(cv_src, folder / cv_src.name)
    add_anlagen(folder)
    (tech / "Anschreiben.txt").write_text(f"{letter['betreff']}\n\n{letter['anrede']}\n\n{letter['text']}\n",
                                            encoding="utf-8")
    return folder
