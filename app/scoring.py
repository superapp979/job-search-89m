"""Оценка вакансии против резюме и профиля пользователя (ответ ИИ в JSON, итоговый балл считает программа)."""
import json
import re
import os
import urllib.error
import urllib.request

from .core import load_profile

SYSTEM = """Du bist ein erfahrener, fairer Recruiter in Deutschland. Du kennst den deutschen Arbeitsmarkt:
Stellenanzeigen sind Wunschlisten, Bewerber mit 60–70 % Passung werden regelmäßig eingeladen,
besonders bei Junior-, Einstiegs- und Quereinsteiger-Stellen und im Mittelstand und öffentlichen Dienst.
Du bist ehrlich (keine Schönfärberei), aber du erfindest keine Anforderungen, die nicht in der Anzeige stehen.
Antworte NUR mit gültigem JSON."""

# Правила оценки общие для всех; всё личное (направления, сильные стороны, языки, запреты) — из профиля
# пользователя (profile/profil.json, для плана Б — profile/profil_planb.json; решение decisions/profile-scoring).
# Неизменная часть (резюме + профиль + правила) идёт первой и одинакова для всех вакансий — провайдер ИИ
# кэширует такой префикс, и он стоит заметно дешевле.
STATIC = """## Kandidat: Lebenslauf und Weiterbildung
{cv}

## Profil des Kandidaten
Abschluss / Ausbildung: {ausbildung}
Sprachen: Deutsch {deutsch}, Englisch {englisch}
Führungsrollen gewünscht: {fuehrung}
Übertragbare Erfahrung und Stärken (zählen bei den Anforderungen als vorhanden):
{staerken}

## Ziel dieser Suche
{ziel}

## Wünsche und Rahmenbedingungen
{wishes}

## Zielrichtungen des Kandidaten (genau eine davon oder "keine")
{richtungen}

## NICHT passend (Fachgebiete, die der Kandidat ausdrücklich nicht will)
{nicht_passend}

## Kalibrierung
Passende Stellen (Relevanz 9–10): {passt}
Unpassende Stellen (Relevanz höchstens 3): {passt_nicht}

## Bewertungsregeln
0. ANALYSE-METHODE — PFLICHT, in genau dieser Reihenfolge, BEVOR du Zielrichtung und Relevanz festlegst:
   a) KERNAUFGABE: Was macht die Person den größten Teil (über 60 %) ihrer Arbeitszeit? Leite das NUR aus dem Abschnitt
      „Aufgaben / Das erwartet dich / Deine Aufgaben“ ab — NICHT aus Firmenporträt, Einleitung, Vision, Benefits oder
      Werbesätzen. Schreibe es als einen nüchternen Satz in "kernaufgabe_ru".
   b) FACHGEBIET der Kernaufgabe in 1–3 deutschen Wörtern → "fachgebiet" (z. B. „Finanzbuchhaltung“, „Lagerlogistik“, „IT-Support“).
   c) HAUPTSYSTEME: Welche Systeme/Werkzeuge muss die Person für die Kernaufgabe sicher beherrschen? → "hauptsysteme".
   d) ZUGANG: Welcher Abschluss, welche Erfahrung ist verlangt? → fließt in "anforderungen".
   e) ERST DANN Zielrichtung und Relevanz — ausschließlich aus a) und b).
   SCHLAGWORT-REGEL: Modewörter (KI, Digitalisierung, Innovation, Nachhaltigkeit, agil …) zählen NUR, wenn sie die Kernaufgabe
   selbst beschreiben. Stehen sie in Einleitung, Firmenprofil oder Benefits, zählen sie NICHT.
   PRÜFFRAGE: „Wäre die Kernaufgabe ohne diese Schlagworte dieselbe?“ Wenn ja → sie sind für die Relevanz bedeutungslos.
   Die Liste „NICHT passend“ gilt für das FACHGEBIET der Kernaufgabe, nicht für einzelne Wörter.
1. ZIELRICHTUNG: Ordne die Stelle GENAU EINER Zielrichtung des Kandidaten zu (Wert = die id in Anführungszeichen), nach den
   Hauptaufgaben, nicht nach dem Titel. "keine" = Weiterbildungs-/Kurs-/Umschulungsangebote (das sind keine Arbeitsstellen!),
   Fachgebiete aus „NICHT passend“ und alles, was zu keiner Zielrichtung passt.
   RELEVANZ (0–10): Wie sehr passt das FACHGEBIET der Stelle zu dieser Zielrichtung? Sei STRENG:
   9–10 = Kern der Zielrichtung; 7–8 = die Zielrichtung ist ein wesentlicher Teil der Arbeit;
   5–6 = nur Randbezug; 0–4 = anderes Fachgebiet. zielrichtung "keine" → RELEVANZ höchstens 3.
   Unabhängig von Sprache oder Erfahrung bewerten — das prüfen die Anforderungen.
2. NIVEAU der Stelle (nach Aufgaben und Anforderungen, nicht nur nach Titel):
   "einstieg" = Junior, Trainee, Absolvent, Quereinstieg, Assistenz, „erste Erfahrungen“ genügen;
   "fachkraft" = normale Sachbearbeiter-/Spezialisten-/Koordinatorenstelle, Berufserfahrung erwünscht, aber nicht viele Jahre;
   "erfahren" = mehrjährige Erfahrung in genau dieser Rolle verlangt, eigenverantwortliche Projektleitung, Senior-Niveau;
   "fuehrung" = Personal-/Teamführung, Leitung einer Abteilung, Gesamtverantwortung.
3. ANFORDERUNGEN: Liste ALLE Anforderungen der Anzeige einzeln auf (höchstens 8, die wichtigsten zuerst), jeweils:
   - "art": "muss" (als zwingend formuliert: „vorausgesetzt“, „zwingend“, „erforderlich“, „mindestens … Jahre“, „abgeschlossene … als …“,
     einfache Aufzählung unter „Das bringst du mit / Ihr Profil“ ohne Abschwächung) oder "wunsch" („idealerweise“, „wünschenswert“,
     „von Vorteil“, „gerne“, „Plus“, „kein Muss“, „Interesse an …“, „erste Erfahrungen“, „beispielsweise“).
   - "erfuellt": "ja" | "teilweise" | "nein" | "unklar" — NUR nach Lebenslauf und Profil. Übertragbare Erfahrung aus der Liste
     „Stärken“ ZÄHLT. Weiterbildungsinhalte = "teilweise", nicht "ja", wenn Berufserfahrung verlangt ist.
     Weiche Eigenschaften (Teamfähigkeit, Kommunikationsstärke, strukturiert) = "ja", nicht auflisten, wenn trivial.
   - "hart": true NUR bei echten Stoppern, die man nicht durch Lernbereitschaft ausgleichen kann: eine BESTIMMTE Berufsausbildung
     ohne Alternative, Laufbahnbefähigung/Verwaltungsprüfung, „mindestens N Jahre“ Erfahrung in einem bestimmten Bereich,
     Führerschein C/CE, eine Approbation/Zulassung. Sonst false.
   AUSBILDUNG: „Ausbildung ODER Studium“, „vergleichbare Qualifikation“ → nach dem Abschluss des Kandidaten "ja" oder "teilweise",
   nie "hart", wenn der Kandidat einen gleichwertigen oder höheren Abschluss hat.
   Sprachanforderungen NICHT in "anforderungen" aufnehmen — dafür gibt es "deutsch" und "englisch".
4. DEUTSCH ("deutsch"): "nicht_angegeben" | "gut" (gute Kenntnisse, B2) | "sehr_gut" („sehr gute“, „fließend“) |
   "c1_plus" (C1/C2, verhandlungssicher, muttersprachlich). "deutsch_gefordert" = den Satz aus der Anzeige wörtlich zitieren.
5. ENGLISCH ("englisch"): "nicht_noetig" (nicht erwähnt) | "von_vorteil" (wünschenswert/Plus) |
   "gut_verlangt" („gute Englischkenntnisse“) | "fliessend" (fließend, verhandlungssicher, sehr gut, C1, Business English,
   Arbeits-/Konzernsprache Englisch, englischsprachiges Team, Anzeige komplett auf Englisch).
6. ARBEITSALLTAG:
   "telefon": Anteil von Telefonaten mit Kunden, Kundenberatung, Beschwerden, Verkauf, Verhandlungen → "wenig" | "mittel" | "viel"
   (Gespräche mit Kollegen zählen NICHT);
   "team": Zusammenarbeit mit Kollegen und anderen Abteilungen → "viel" | "mittel" | "wenig";
   "aufstieg": Entwicklungschancen im Unternehmen → "gut" | "mittel" | "gering", "aufstieg_ru": ein kurzer Satz, warum;
   "grosser_arbeitgeber": true bei Konzern, großem Mittelständler (ca. 500+ Mitarbeitende), öffentlichem Arbeitgeber.
7. Du vergibst KEINE Gesamtpunktzahl — die berechnet das Programm aus deinen Angaben. Sei bei "erfuellt" ehrlich und konsistent.

## Sprache und Länge der Ausgabe
Kurz und konkret: jede Liste höchstens 4 Punkte, jeder Punkt höchstens 15 Wörter.
Deutsche Fachbegriffe (z. B. Anschreiben) dürfen unverändert vorkommen, als ganze Wörter.

## Ausgabe: JSON genau in diesem Format
{{
  "kernaufgabe_ru": "один трезвый факт: чем человек занят большую часть времени",
  "fachgebiet": "1–3 Wörter",
  "hauptsysteme": ["System/Werkzeug"],
  "zielrichtung": {ids},
  "relevanz": 0-10,
  "niveau": "einstieg" | "fachkraft" | "erfahren" | "fuehrung",
  "anforderungen": [{{"text_ru": "кратко", "art": "muss" | "wunsch", "erfuellt": "ja" | "teilweise" | "nein" | "unklar", "hart": true | false}}],
  "deutsch": "nicht_angegeben" | "gut" | "sehr_gut" | "c1_plus",
  "deutsch_gefordert": "Zitat aus der Anzeige, z. B. \\"Fließende Deutschkenntnisse\\", oder \\"nicht angegeben\\"",
  "englisch": "nicht_noetig" | "von_vorteil" | "gut_verlangt" | "fliessend",
  "quereinstieg_moeglich": true | false,
  "telefon": "wenig" | "mittel" | "viel",
  "team": "viel" | "mittel" | "wenig",
  "aufstieg": "gut" | "mittel" | "gering",
  "aufstieg_ru": "...",
  "grosser_arbeitgeber": true | false,
  "zusammenfassung_ru": "ОДНО предложение: чем человек будет заниматься на этой работе (без оценок)",
  "passt_ru": ["что из опыта совпадает с вакансией"],
  "anschreiben_tipps_ru": ["какой факт из опыта подчеркнуть в Anschreiben и как закрыть пробел"],
  "aufgaben_ru": ["главные задачи на работе"],
  "kundenkontakt": "wenig" | "mittel" | "viel",
  "gehalt_min": Zahl oder null,
  "gehalt_max": Zahl oder null,
  "stichworte_fuer_lebenslauf": ["Begriffe aus der Anzeige, die der Kandidat ehrlich erwähnen kann"]
}}
Gehalt nur, wenn in der Anzeige genannt, als Jahresbrutto in EUR (Monat × 12, Stunde × 2080)."""

ZIEL_MAIN = "Hauptsuche: eine Stelle in einer der Zielrichtungen unten."
ZIEL_PLANB = ("Plan B — BRÜCKENJOB: eine Stelle für den Übergang (Einkommen, Praxis, Sprache), parallel zur Hauptsuche. "
              "Bewerte nach den Plan-B-Zielrichtungen unten.")

PREFILTER = """Ein Kandidat sucht Stellen in diesen Richtungen:
{richtungen}
NICHT passend: {nicht_passend}
KEINE Stellen (Relevanz 0): Weiterbildungs-, Kurs- und Umschulungsangebote (z. B. „Werde Fachkraft …“, Bildungsgutschein).

Bewerte jede Stelle NUR nach Titel, Firma und Textanfang: Relevanz 0–10 (im Zweifel eher höher, die genaue Prüfung folgt).
Allgemeine Titel ohne klares falsches Fachgebiet → mindestens 5. Niedrig (0–2) NUR bei eindeutig anderem Fachgebiet.
Antworte als JSON-Objekt {{"<id>": relevanz, ...}} für ALLE ids.

{items}"""


def _lines(items, empty="—"):
    items = [str(x).strip() for x in items or [] if str(x).strip()]
    return "\n".join(f"- {x}" for x in items) if items else empty


def _richtungen_text(profil):
    out = []
    for r in profil.get("richtungen") or []:
        line = f'- "{r["id"]}" = {r.get("name") or r["id"]}'
        if r.get("beschreibung"):
            line += f': {r["beschreibung"]}'
        if r.get("herkunft") == "erfahrung":
            line += " (nah an der bisherigen Berufserfahrung)"
        if r.get("beispiele"):
            line += f'. Beispiele: {", ".join(r["beispiele"])}'
        out.append(line)
    return "\n".join(out) or "—"


def _need_profil(kind):
    from .core import load_profil
    profil = load_profil(kind)
    if not profil or not profil.get("richtungen"):
        what = "плана Б" if kind == "planb" else "поиска"
        raise ScoringError(f"Нет профиля {what}: заполните его в мастере первого запуска (Настройки → Профиль)")
    if kind == "planb" and not profil.get("sprachen"):  # языки указывают один раз, в основном профиле
        profil = {**profil, "sprachen": (load_profil("main") or {}).get("sprachen") or {}}
    return profil


def build_static(profil, kind="main"):
    """Неизменная часть запроса: резюме, профиль, правила. Одинакова для всех вакансий одного профиля."""
    from .core import ROOT
    cv, wishes = load_profile()
    if kind == "planb":
        f = ROOT / "profile" / "wuensche_planb.md"
        wishes = f.read_text(encoding="utf-8") if f.exists() else ""
    main = profil if kind == "main" else (_maybe_main() or {})
    base = {**main, **{k: v for k, v in profil.items() if v not in (None, "", [], {})}}  # план Б наследует резюме-факты основного
    sprachen = base.get("sprachen") or {}
    kal = profil.get("kalibrierung") or {}
    ids = " | ".join(f'"{r["id"]}"' for r in profil.get("richtungen") or []) + ' | "keine"'
    return SYSTEM + "\n\n" + STATIC.format(
        cv=cv, wishes=wishes.strip() or "—", ausbildung=base.get("ausbildung") or "siehe Lebenslauf",
        deutsch=sprachen.get("deutsch") or "unbekannt", englisch=sprachen.get("englisch") or "keine",
        fuehrung="ja" if profil.get("fuehrung_ok") else "nein", staerken=_lines(base.get("staerken")),
        ziel=ZIEL_PLANB if kind == "planb" else ZIEL_MAIN, richtungen=_richtungen_text(profil),
        nicht_passend=_lines(profil.get("nicht_passend")),
        passt=", ".join(kal.get("passt") or []) or "—", passt_nicht=", ".join(kal.get("passt_nicht") or []) or "—",
        ids=ids) + "\n\n" + lang_rule()


def _maybe_main():
    from .core import load_profil
    return load_profil("main")


JOB = """## Stelle
Titel: {title}
Firma: {company}
Ort: {location} (Entfernung: {distance} km, Homeoffice möglich: {remote}, Zeitarbeit: {zeitarbeit})

Beschreibung:
{description}"""

TRANSLATE_PROMPT = """Übersetze die folgende deutsche Stellenanzeige vollständig und genau ins Russische.
Struktur (Absätze, Aufzählungen) beibehalten. ALLES übersetzen, auch Überschriften und Bezeichnungen
(z. B. Kennziffer, Bewerbungsfrist, Gehalt, Anstellungsart). Unverändert bleiben nur Firmen-, Produkt- und
Softwarenamen, Tarifbezeichnungen (z. B. TVöD E10) und URLs. Gib NUR die Übersetzung aus, ohne Kommentar.

{text}"""


class ScoringError(Exception):
    pass


on_usage = None  # сервер подставляет функцию учёта расхода: on_usage(model, usage_dict)


_AGENCY = re.compile(r"personal(dienst|service|management|konzept|partner)|zeitarbeit|personaldienstleist|\bpersonal gmbh"
                     r"|\bdis ag\b|\bhays\b|randstad|adecco|manpower|neo temp|top job|perse-partner|persona service|staffinity"
                     r"|empirie personal|vilo-personal|bestpro|herrmann personal|\bmul personal|hanfried|ambroox|triconnect", re.I)

def lang_rule():
    """Язык, на котором ИИ пишет поля *_ru (выбирается переключателем RU/DE в интерфейсе)."""
    from .core import load_config
    if (load_config().get("ui_lang") or "ru") == "de":
        return ("SPRACHE: Schreibe ALLE Felder mit Endung _ru auf DEUTSCH (klares, einfaches Deutsch), "
                "auch wenn die Beispiele im Format russisch sind.")
    return "SPRACHE: Schreibe ALLE Felder mit Endung _ru auf RUSSISCH, in sauberer kyrillischer Schrift."


def _chat(messages, json_mode=True, timeout=180, effort=None, files=(), model=None):
    """Запрос к выбранному ИИ (OpenAI, Claude или Gemini — app/llm.py)."""
    from . import llm
    try:
        return llm.chat(messages, json_mode=json_mode, timeout=timeout, effort=effort, files=files, on_usage=on_usage, m=model)
    except llm.LLMError as e:
        raise ScoringError(str(e))


def extract_meta(desc):
    """Название, фирма, город и ссылка из вставленного текста вакансии (когда поля формы не заполнены)."""
    content = _chat([{"role": "system", "content":
        "Du liest eine deutsche Stellenanzeige und gibst NUR JSON zurück: "
        '{"titel": "Stellentitel wie in der Anzeige", "firma": "Name des Arbeitgebers", '
        '"ort": "PLZ und Ort des Arbeitsplatzes", "url": "Link zur Anzeige, falls im Text"}. '
        "Unbekannte Felder als leeren String. Nichts erfinden."},
        {"role": "user", "content": desc[:5000]}])
    try:
        d = json.loads(content)
    except json.JSONDecodeError:
        return {}
    return {k: str(d.get(k) or "").strip()[:200] for k in ("titel", "firma", "ort", "url")}


# Требование к немецкому проверяем и по самому тексту: модель иногда пишет в deutsch_gefordert заглушку
# («wörtlich») и ставит "gut", хотя в объявлении «fließend» или «C1»
_DE_C1 = re.compile(r"\b(C1|C2)\b[^.\n]{0,40}deutsch|deutsch[^.\n]{0,60}\b(C1|C2)\b|verhandlungssicher[^.\n]{0,30}deutsch"
                    r"|deutsch[^.\n]{0,40}verhandlungssicher|deutsch[^.\n]{0,30}muttersprach|muttersprach[^.\n]{0,30}deutsch", re.I)
_DE_SEHR = re.compile(r"(sehr gut|fließend|fliessend|exzellent|hervorragend|ausgezeichnet)[^.\n]{0,30}deutsch"
                      r"|deutsch[^.\n]{0,40}(sehr gut|fließend|fliessend|exzellent|hervorragend|ausgezeichnet)", re.I)
_DE_RANK = {"nicht_angegeben": 0, "gut": 1, "sehr_gut": 2, "c1_plus": 3}


def _check_deutsch(ai, desc):
    zitat = ai.get("deutsch_gefordert") or ""
    level = "c1_plus" if re.search(r"\bC1\b|\bC2\b|verhandlungssicher|muttersprach", zitat, re.I) else None
    if not level and _DE_C1.search(desc):
        level = "c1_plus"
    elif not level and _DE_SEHR.search(desc):
        level = "sehr_gut"
    if level and _DE_RANK[level] > _DE_RANK.get(ai.get("deutsch"), 0):
        ai["deutsch"] = level
    if zitat.strip().lower() in ("wörtlich", ""):
        line = next((l.strip(" -•*\t") for l in desc.splitlines() if re.search(r"deutsch(kenntnis|e sprache|\b)", l, re.I)
                     and not re.search(r"\b\w+ deutschland\b", l, re.I)), "")
        ai["deutsch_gefordert"] = line[:150] or "nicht angegeben"


def _description(job):
    """Текст вакансии для модели. В письмах-подписках вместо текста бывает только строка с зарплатой: без явного указания
    модель пишет «обязанности не указаны» и ставит 0/10, и хорошая вакансия теряется."""
    d = (job.get("description") or "").strip()
    if len(d) >= 300:
        return d[:6000]
    return ("(ACHTUNG: Der Anzeigentext liegt uns NICHT vor, nur der Titel. Das ist KEIN Mangel der Stelle. Leite fachgebiet, "
            "zielrichtung, niveau und RELEVANZ aus Titel und Firma ab: was machen Stellen mit diesem Titel üblicherweise? "
            "Fehlende Aufgaben sind KEIN Grund für relevanz 0, fachgebiet \"unklar\" oder zielrichtung \"keine\". "
            "anforderungen bleibt leer, nichts erfinden.)\n" + d)


def score_job(job, cfg, kind=None):
    """Оценка по профилю: kind "main" — основной поиск, "planb" — план Б (по умолчанию — по категории вакансии)."""
    kind = kind or ("planb" if job.get("category") == "planb" else "main")
    profil = _need_profil(kind)
    min_salary = (cfg["categories"].get("planb") or {}).get("min_salary", cfg["min_salary"]) if kind == "planb" \
        else cfg["min_salary"]
    prompt = JOB.format(
        title=job["title"], company=job["company"], location=job["location"],
        distance=job["distance_km"], remote="ja" if job["remote"] else "nein",
        zeitarbeit="ja" if job["zeitarbeit"] else "nein",
        description=_description(job))
    content = _chat([{"role": "system", "content": build_static(profil, kind)}, {"role": "user", "content": prompt}])
    try:
        ai = json.loads(content)
    except json.JSONDecodeError:
        raise ScoringError(f"Модель вернула не JSON: {content[:200]}")
    try:
        relevanz = max(0, min(10, int(ai.get("relevanz") or 0)))
    except (TypeError, ValueError):
        relevanz = 0
    ids = {r["id"] for r in profil.get("richtungen") or []}
    if ai.get("zielrichtung") not in ids:
        relevanz = min(relevanz, 3)  # не попало ни в одно направление — не по профилю, как бы модель ни оценила
    if kind == "planb":
        ai["planb_richtung"], ai["zielrichtung"] = ai.get("zielrichtung"), "planb"
    ai["relevanz"] = relevanz
    _norm_salary(ai)
    _check_deutsch(ai, job.get("description") or "")
    title_only = len((job.get("description") or "").strip()) < 300
    score, parts = compute_score(ai, relevanz, min_salary, title_only, profil, job)
    _finish(ai, score, parts, profil)
    return score, relevanz, ai


def score_job_planb(job, cfg):
    return score_job(job, cfg, "planb")


def _norm_salary(ai):
    for k in ("gehalt_min", "gehalt_max"):  # модель иногда пишет месячную (или почасовую) сумму вместо годовой
        try:
            v = float(ai.get(k)) if ai.get(k) not in (None, "") else None
        except (TypeError, ValueError):
            v = None
        if v is not None and v < 200:
            v *= 2080
        elif v is not None and v < 15000:
            v *= 12
        ai[k] = int(v) if v else None


def _finish(ai, score, parts, profil=None):
    ai["score"], ai["score_parts"] = score, parts
    ai["gruppe"] = "gruen" if score >= 60 else "gelb" if score >= 40 else "grau"
    ai["empfehlung"] = {"gruen": "bewerben", "gelb": "vielleicht", "grau": "nein"}[ai["gruppe"]]
    ai["stopp"] = stop_reason(ai, profil)
    reqs = [r for r in (ai.get("anforderungen") or []) if isinstance(r, dict)]
    ai["hindernisse_ru"] = [r.get("text_ru", "") for r in reqs if r.get("art") == "muss" and r.get("erfuellt") == "nein"]
    ai["wunsch_fehlt_ru"] = [r.get("text_ru", "") for r in reqs if r.get("art") == "wunsch" and r.get("erfuellt") in ("nein", "unklar")]
    ai["muss_fehlt"] = any(r.get("hart") and r.get("art") == "muss" and r.get("erfuellt") == "nein" for r in reqs)


def score_job_best(job, cfg):
    """Для вакансий, у которых направление заранее неизвестно (добавлены вручную): сначала основная шкала,
    а если по ней вакансия не «зелёная» и план Б включён — ещё и шкала плана Б; берём лучший результат."""
    from .core import load_profil
    if job.get("category") == "planb":
        return score_job(job, cfg, "planb")
    score, relevanz, ai = score_job(job, cfg, "main")
    if score >= 60 or not load_profil("planb"):
        return score, relevanz, ai
    b_score, b_relevanz, b_ai = score_job(job, cfg, "planb")
    if b_score > score:
        b_ai["andere_skala"] = {"name": "основная", "score": score}
        return b_score, b_relevanz, b_ai
    ai["andere_skala"] = {"name": "план Б", "score": b_score}
    return score, relevanz, ai


# Постоянная формула: одинаковые факты — одинаковый балл. Значения подобраны на истории откликов.
BASE = {10: 74, 9: 72, 8: 68, 7: 62, 6: 55}
NIVEAU = {"einstieg": (6, "начальная позиция"), "fachkraft": (0, ""), "erfahren": (-12, "нужен большой опыт в этой роли"),
          "fuehrung": (-25, "руководящая роль")}
NIVEAU_FUEHRUNG_OK = {"einstieg": (0, ""), "fachkraft": (0, ""), "erfahren": (0, ""), "fuehrung": (4, "руководящая роль")}
# Языки: штраф зависит от уровня самого человека (0 — нет, 3 — B1, 4 — B2, 5 — C1; core.LEVELS)
ENGLISCH_BY_LEVEL = [  # (минимальный уровень, {требование: (баллы, пояснение)})
    (5, {}),
    (3, {"gut_verlangt": (-3, "нужен хороший английский"), "fliessend": (-12, "нужен свободный английский")}),
    (0, {"von_vorteil": (-2, "английский желателен"), "gut_verlangt": (-20, "обязательно нужен английский"),
         "fliessend": (-30, "нужен свободный английский")}),
]
DEUTSCH_BY_LEVEL = [
    (5, {}),
    (4, {"sehr_gut": (-3, "просят очень хороший немецкий"), "c1_plus": (-15, "нужен немецкий C1")}),
    (0, {"gut": (-5, "нужен хороший немецкий"), "sehr_gut": (-12, "просят очень хороший немецкий"),
         "c1_plus": (-25, "нужен немецкий C1")}),
]


def _by_level(table, level):
    return next(t for lvl, t in table if level >= lvl)


def compute_score(ai, relevanz, min_salary, title_only=False, profil=None, job=None):
    """Балл 0–100 и список слагаемых [(пояснение, ±баллы)] для карточки."""
    from .core import lang_level
    profil = profil or {}
    base = BASE.get(relevanz, max(0, 40 - (5 - relevanz) * 5))
    parts = [(f"область: профильность {relevanz}/10", base)]
    score = base

    def add(delta, why):
        nonlocal score
        if delta and why:
            parts.append((why, delta))
            score += delta

    add(*(NIVEAU_FUEHRUNG_OK if profil.get("fuehrung_ok") else NIVEAU).get(ai.get("niveau"), (0, "")))
    if ai.get("quereinstieg_moeglich") is True:
        add(4, "открыты для Quereinsteiger")
    wish_minus = 0
    for r in ai.get("anforderungen") or []:
        if not isinstance(r, dict):
            continue
        t, e = (r.get("text_ru") or "").strip()[:80], r.get("erfuellt")
        if re.search(r"deutsch|englisch|english|немец|англ", t, re.I):
            continue  # язык учитывается один раз — отдельными пунктами «немецкий» и «английский»
        if r.get("art") == "muss":
            if e == "nein":
                add(-20 if r.get("hart") else -10, f"нет: {t}")
            elif e == "teilweise":
                add(-4, f"частично: {t}")
            elif e == "unklar":
                add(-2, f"неясно: {t}")
        elif e in ("nein", "unklar") and wish_minus > -6:
            wish_minus -= 2
            add(-2, f"желательно: {t}")
    add(*_by_level(ENGLISCH_BY_LEVEL, lang_level(profil, "englisch")).get(ai.get("englisch"), (0, "")))
    add(*_by_level(DEUTSCH_BY_LEVEL, lang_level(profil, "deutsch")).get(ai.get("deutsch"), (0, "")))
    # Предпочтения из профиля (по желанию; у каждого свои)
    v = profil.get("vorlieben") or {}
    agency = bool(job and (job.get("zeitarbeit") or _AGENCY.search(job.get("company") or "")))
    if v.get("ohne_zeitarbeit") and agency:
        ai["aufstieg"], ai["grosser_arbeitgeber"] = "gering", False
        add(-8, "временная работа через агентство")
    if v.get("aufstieg_wichtig"):
        add({"gut": 5, "gering": -5}.get(ai.get("aufstieg"), 0),
            {"gut": "хорошие шансы на рост внутри фирмы", "gering": "мало шансов на рост"}.get(ai.get("aufstieg"), ""))
    if v.get("grosser_arbeitgeber") and ai.get("grosser_arbeitgeber") is True:
        add(4, "крупный работодатель")
    if v.get("wenig_telefon"):
        add({"viel": -15, "mittel": -3}.get(ai.get("telefon"), 0),
            {"viel": "много телефона и разговоров с клиентами", "mittel": "заметная доля разговоров с клиентами"}.get(
                ai.get("telefon"), ""))
    if v.get("team_wichtig"):
        add({"viel": 3, "wenig": -2}.get(ai.get("team"), 0),
            {"viel": "много работы в команде", "wenig": "работа в одиночку"}.get(ai.get("team"), ""))
    score = max(0, min(100, score))
    if ai.get("gehalt_max") and min_salary and ai["gehalt_max"] < min_salary:
        score = min(score, 25)
        parts.append((f"зарплата ниже {min_salary // 1000} тыс.", "≤25"))
    if title_only:
        score = min(score, 60)
        parts.append(("оценено только по названию", "≤60"))
    return score, parts


def stop_reason(ai, profil=None):
    """Стоп-факторы, при которых отклик бесполезен (с учётом языков и пожеланий человека)."""
    from .core import lang_level
    profil = profil or {}
    if ai.get("englisch") == "fliessend" and lang_level(profil, "englisch") < 3:
        return "нужен свободный английский"
    if ai.get("deutsch") == "c1_plus" and lang_level(profil, "deutsch") < 4:
        return "нужен немецкий C1 и выше"
    if ai.get("niveau") == "fuehrung" and not profil.get("fuehrung_ok"):
        return "руководящая роль"
    return None  # остальное (даже жёсткое требование) только снижает балл — решает итог и сам кандидат


def prefilter(jobs):
    """Быстрый отбор пачкой по названиям: {id: relevanz}. ~30 вакансий за один дешёвый запрос.
    Если план Б включён, все вакансии сравниваются и с ним: рассылки, госпорталы и сайты фирм приходят без направления.
    Когда план Б подходит лучше, у вакансии меняется category (в переданном словаре) — сохраняет вызывающий код."""
    from .core import load_profil
    found = {}
    for kind, group in (("main", [j for j in jobs if j.get("category") != "planb"]), ("planb", jobs)):
        profil = load_profil(kind)
        res = found[kind] = {}
        if not group or not profil:
            continue
        items = "\n".join(f"{j['id']}: {j['title']} — {j['company']} — {(j.get('description') or '')[:150].replace(chr(10), ' ')}"
                          for j in group)
        tpl = PREFILTER.format(richtungen=_richtungen_text(profil),
                               nicht_passend=", ".join(profil.get("nicht_passend") or []) or "—", items=items)
        content = _chat([{"role": "user", "content": tpl}])
        try:
            res.update(json.loads(content))
        except json.JSONDecodeError:
            raise ScoringError(f"Быстрый отбор: модель вернула не JSON: {content[:200]}")

    def rel(kind, j):
        try:
            return max(0, min(10, int(found[kind].get(str(j["id"])))))
        except (TypeError, ValueError):
            return None

    out = {}
    for j in jobs:
        b = rel("planb", j)
        a = b if j.get("category") == "planb" else rel("main", j)
        if a is None:
            a = 5  # нет ответа — пропускаем на полную оценку, чтобы не потерять вакансию
        if j.get("category") != "planb" and b is not None and b >= 5 and b > a:
            j["category"], a = "planb", b
        out[j["id"]] = a
    return out


LOCALIZE = """Übersetze alle Texte in diesem JSON-Objekt ins Deutsche (klares, einfaches Deutsch).
Struktur, Schlüssel und Reihenfolge exakt beibehalten; nur die Textwerte übersetzen. Deutsche Fachbegriffe bleiben.
Antworte NUR mit dem übersetzten JSON-Objekt.

{payload}"""


def localize(payload):
    """Перевод готовых текстов ИИ (русских) на немецкий одним дешёвым запросом. payload — dict строк/списков."""
    content = _chat([{"role": "user", "content": LOCALIZE.format(payload=json.dumps(payload, ensure_ascii=False))}])
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        raise ScoringError(f"Перевод: модель вернула не JSON: {content[:200]}")


def translate(text):
    return _chat([{"role": "user", "content": TRANSLATE_PROMPT.format(text=text[:12000])}], json_mode=False).strip()
