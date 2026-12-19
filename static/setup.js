// Мастер первого запуска (и «Настройки» потом): ИИ → резюме → профиль → город → источники → план Б → письма → почта → ключи.
// Сервер: app/setup.py (GET /api/setup, POST /api/setup/<шаг>). Тексты — здесь же, RU и DE.
const W_TXT = {
  ru: {
    title: "Настройка поиска", step: "Шаг {n} из {m}", back: "Назад", next: "Дальше", skip: "Пропустить", close: "Закрыть",
    wait: "Подождите, ИИ работает… (до минуты)", saved: "Сохранено ✓", help: "Где это взять? Пошагово",
    s0: "Добро пожаловать", s0t: "Программа сама собирает вакансии с разных сайтов, оценивает каждую по вашему резюме и помогает с откликами. Настройка займёт около 15 минут.",
    s0need: "Что понадобится:", s0l: ["резюме в PDF;", "ключ одного ИИ: Claude, ChatGPT (OpenAI) или Gemini (за оценки платите сами, обычно 2–10 € в месяц);", "по желанию: Gmail (чтобы видеть ответы фирм) и бесплатные ключи Jooble, Adzuna."],
    s0lang: "Язык интерфейса и оценок:",
    s1: "ИИ и ключ", s1t: "ИИ читает резюме и оценивает вакансии. Выберите, у кого у вас есть (или будет) аккаунт.",
    model: "Модель", key: "Ключ (API key)", keyHas: "Ключ уже сохранён. Вставьте новый, только если хотите заменить.", check: "Проверить и сохранить",
    priceNote: "Цена — примерно за 1 000 оценённых вакансий.",
    help_openai: ["Откройте platform.openai.com и войдите (или зарегистрируйтесь).", "Settings → Billing: пополните баланс (от 5 $).", "Откройте platform.openai.com/api-keys → «Create new secret key».", "Скопируйте ключ (начинается с sk-) и вставьте сюда. Второй раз сайт его не покажет."],
    help_anthropic: ["Откройте console.anthropic.com и войдите (или зарегистрируйтесь).", "Settings → Billing: пополните баланс (от 5 $).", "Settings → API keys → «Create key».", "Скопируйте ключ (начинается с sk-ant-) и вставьте сюда."],
    help_gemini: ["Откройте aistudio.google.com/apikey и войдите с Google-аккаунтом.", "Нажмите «Create API key».", "Скопируйте ключ (начинается с AIza) и вставьте сюда.", "Для большого числа оценок подключите оплату в Google Cloud (бесплатный лимит маленький)."],
    s2: "Резюме", s2t: "Загрузите резюме (Lebenslauf) в PDF. ИИ прочитает его и предложит профиль, а вы его поправите. Этот же PDF будет прикладываться к откликам.",
    pdf: "Файл резюме (PDF)", wunsch: "Кем вы хотите работать? Своими словами, можно по-русски", wunschPh: "например: бухгалтерия или контроллинг, офис, можно удалённо",
    modus: "Какие направления предложить", m_beides: "И по желаниям, и близкие к прошлому опыту", m_wunsch: "Только по моим желаниям", m_erfahrung: "Только близкие к прошлому опыту",
    read: "Прочитать резюме", cvHas: "Резюме уже загружено. Загрузите новое, только если хотите всё пересоздать.",
    s3: "Ваш профиль", s3t: "Это черновик от ИИ. Проверьте и поправьте: по нему программа ищет и оценивает вакансии. Можно добавлять и удалять поля.",
    dirs: "Направления поиска", dirName: "Название", dirDesc: "Что это за работа", dirEx: "Примеры должностей (через запятую)", dirQ: "Поисковые запросы (по одному в строке, по-немецки)",
    dirExp: "близко к прошлому опыту", dirDel: "Удалить", dirAdd: "+ Добавить направление",
    notFit: "Что точно не подходит (по одному в строке)", strengths: "Что засчитывать из опыта (по одному в строке)", edu: "Образование",
    de: "Немецкий", en: "Английский", none: "нет", native: "родной", lead: "Готов(а) к руководящим должностям",
    fitEx: "Примеры вакансий, которые подходят (по одному в строке)", nofitEx: "Примеры вакансий, которые не подходят (по одному в строке)",
    wins: "Достижения и проекты для писем (по одному в строке)", wishes: "Пожелания (график, удалёнка, что важно)",
    prefs: "Что для вас важно", p_wenig_telefon: "поменьше телефонных разговоров с клиентами", p_aufstieg_wichtig: "возможность роста в фирме",
    p_ohne_zeitarbeit: "без кадровых агентств (Zeitarbeit)", p_grosser_arbeitgeber: "крупный работодатель", p_team_wichtig: "работа в команде",
    salary: "Минимальная зарплата в год, € (0 — не важно)",
    s4: "Город и радиус", s4t: "Вокруг этого города программа ищет вакансии. Вакансии с полной удалёнкой по Германии подходят всегда.",
    city: "Город", radius: "Радиус, км", find: "Найти", land: "Земля", nearby: "Города в радиусе (можно поправить, по одному в строке)",
    s5: "Источники вакансий", s5t: "Отмечены источники, которые подходят для вашей земли. Остальные можно включить вручную.",
    fits: "подходит для вас", notFits: "другая земля или город", notEn: "вакансии в основном на английском (у вас английский ниже B2)",
    firms: "Сайты фирм: добавить свои (по желанию)", firmsHint: "Программа сама проверяет фирмы вашего региона, чьи вакансии уже нашла. Если нужной фирмы нет, вставьте ссылку на её страницу вакансий вида firma.jobs.personio.de, по одной в строке.",
    bs: "Свои абзацы для писем (по желанию)", bsHint: "Готовые абзацы о вашем опыте на немецком, между ними пустая строка. Для каждого письма ИИ возьмёт 1–3 подходящих и почти не изменит. Всё, что здесь написано, считается проверенными фактами.", bsStory: "Расскажите своими словами, что сделали на прошлых местах и почему ищете эту работу", bsStoryPh: "Например: в прошлой фирме я ввёл новую систему учёта и обучил коллег…", bsDraft: "✨ Предложить абзацы", bsRu: "Перевод, чтобы проверить", bsCheck: "Проверьте факты: исправьте или удалите всё, что неточно.", bsReplace: "Заменить текущие абзацы новым черновиком?",
    s5keys: "Ещё Jooble, Adzuna и Google Jobs: им нужен бесплатный ключ, добавите его на последнем шаге.",
    s6: "План Б (по желанию)", s6t: "Если параллельно хотите искать работу-мост: подработку или офисную работу на время, пока ищете основную. У плана Б свои направления и своя оценка.",
    pbOn: "Искать и план Б", pbText: "Какая работа подойдёт как мост? Своими словами", pbSuggest: "Предложить направления", pbName: "Название",
    s7: "Данные для писем", s7t: "Подставляются в Anschreiben и письма работодателям. Проверьте, ИИ взял их из резюме.",
    name: "Имя и фамилия", ort: "Город", tel: "Телефон", email: "E-mail", start: "С какого числа можете начать (по-немецки)", startPh: "например: ab sofort / ab dem 1. März 2027",
    save: "Сохранить и начать поиск", saveOk: "Готово! Поиск запущен: первые вакансии появятся через несколько минут.",
    s8: "Почта Gmail (по желанию)", s8t: "Программа будет читать ваш Gmail (только чтение), находить ответы фирм (отказы, приглашения) и письма-подписки с вакансиями от StepStone, Indeed, XING, LinkedIn и других площадок. Нужен «пароль приложения», не обычный пароль.",
    help_mail: ["Включите двухэтапную проверку: myaccount.google.com → Безопасность.", "Откройте myaccount.google.com/apppasswords.", "Введите название, например «Job Search», и нажмите «Создать».", "Скопируйте пароль из 16 букв и вставьте сюда вместе с адресом Gmail."],
    mailAddr: "Адрес Gmail", mailPwd: "Пароль приложения (16 букв)", connect: "Подключить", mailHas: "Почта подключена: {a}",
    s9: "Дополнительные ключи (по желанию)", s9t: "Больше источников — больше вакансий. Все ключи бесплатные, вставьте те, что хотите.",
    help_jooble: ["Откройте jooble.org/api/about.", "Заполните форму (имя, e-mail, сайт можно не указывать).", "Ключ придёт на почту, вставьте его сюда."],
    help_adzuna: ["Откройте developer.adzuna.com и зарегистрируйтесь.", "В разделе «Dashboard → API Access Details» есть Application ID и Application Key.", "Вставьте оба значения."],
    help_google: ["Откройте serpapi.com и зарегистрируйтесь (бесплатно 250 поисков в месяц).", "На странице serpapi.com/manage-api-key скопируйте «Your Private API Key».", "Вставьте ключ сюда."],
    appId: "Application ID", appKey: "Application Key", keyOk: "подключён ✓", finish: "Готово",
    err: "Ошибка: ", needKey: "Сначала сохраните ключ ИИ (шаг 2).", needCv: "Сначала загрузите резюме.", needCity: "Сначала найдите город.",
    settings: "⚙ Настройки",
    alSubFirst: "Шаг 2. Подпишитесь на площадках",
    done: "Готово", alMailFirst: "Шаг 1. Подключите Gmail, чтобы программа читала письма площадок",
    goTo: "Перейти к шагу",
    alertsLater: "StepStone, Indeed, XING и LinkedIn тоже будут — через рассылки на почту. Их настроим на шаге 10, после подключения Gmail.", alS: "Рассылки StepStone, Indeed, XING, LinkedIn (по желанию)", alT: "Эти площадки не дают программам забирать вакансии напрямую. Но они сами присылают новые вакансии на почту, если подписаться на поиск. Программа читает эти письма в вашем Gmail и добавляет вакансии в общий список с оценкой. Подписку делаете вы сами, один раз, программа подскажет как.", alNoMail: "Сначала подключите Gmail (шаг 9) — без него письма читать некому. Подписаться можно и сейчас, проверить — после подключения.", alHow: ["Выберите поисковый запрос ниже.", "Нажмите «Открыть поиск» у площадки — откроется её сайт с уже готовым поиском по вашему городу.", "Войдите или зарегистрируйтесь — обязательно тем же Gmail, что подключён в программе.", "Сохраните поиск как подписку (как именно — написано у каждой площадки).", "Повторите для 2–3 запросов. Через день-два нажмите «Проверить письма»."], alQ: "Поисковый запрос для подписки", al_StepStone: "Над результатами нажмите «Suche speichern» / «Jobagent erstellen», частота — «täglich».", al_Indeed: "Над результатами нажмите «Jobalert erhalten» (или «Neue Jobs per E-Mail»), затем подтвердите письмо от Indeed в почте.", al_XING: "Нажмите «Suche speichern» и включите уведомления по e-mail.", al_LinkedIn: "Над результатами включите переключатель «Jobbenachrichtigung», в настройках выберите «E-Mail».", alOpen: "Открыть поиск на {p} ↗", alOthers: "Письма от Jobware, Stellenanzeigen.de, Kimeta, meinestadt.de, Absolventa, jobvector и yourfirm программа тоже читает — если подпишетесь там, вакансии появятся сами.", alCheck: "Проверить письма", alChecked: "Проверено: письма за последние 30 дней.", alOk: "✓ писем за 30 дней: {n}", alNone: "писем пока нет",
    alertsH: "StepStone, Indeed, XING, LinkedIn — через рассылки на почту", alertsT: "Эти площадки не разрешают программам забирать вакансии напрямую. Зато они сами присылают новые вакансии на почту, если подписаться на поиск. Программа читает эти письма в Gmail (шаг «Почта») и добавляет вакансии в общий список с оценкой. Подписаться можно в любой момент, в том числе после мастера.", help_alerts: ["Зарегистрируйтесь на площадке (бесплатно) тем же Gmail, который подключите на шаге «Почта».", "StepStone: введите запрос и город, нажмите «Suche speichern» / «Jobagent erstellen».", "Indeed: после поиска нажмите «Jobalert erhalten» (или переключатель «E-Mail-Benachrichtigung»).", "XING: в поиске вакансий нажмите «Suche speichern» и включите уведомления по e-mail.", "LinkedIn: после поиска включите переключатель «Jobbenachrichtigung» над списком.", "Одна подписка — один запрос. Сделайте 3–5 подписок по своим направлениям. Ниже — ваши запросы, их можно копировать."], alertsQ: "Ваши поисковые запросы (для подписок):",
    dirText: "Что вы хотите искать — своими словами", dirTextHint: "Напишите или надиктуйте: в какой сфере, отрасли или кем хотите работать. Можно по-русски. Затем нажмите «Предложить направления» — ИИ добавит их ниже.", dirTextPh: "например: хочу в бухгалтерию или на склад, можно в логистику, только не продажи", dirSuggest: "✨ Предложить направления", mic: "🎤 Надиктовать", micStop: "⏹ Остановить", micErr: "Микрофон не сработал: ", dirsAdded: "Добавлено направлений: ",
    dirNamePh: "например: Бухгалтерия", dirFill: "✨ Заполнить с помощью ИИ", dirFillNeed: "Сначала впишите название направления.", dirQHint: "Эти слова программа вводит в поиск на сайтах вакансий. Лучше по-немецки, по одному в строке.", dirsHint: "Кем вы хотите работать. По каждому направлению программа отдельно ищет и оценивает вакансии. Лишнее удалите. Чтобы добавить своё, нажмите «+ Добавить направление», впишите название (например, «Бухгалтерия») и нажмите «Заполнить с помощью ИИ»: описание, примеры и запросы появятся сами.", blkLang: "Языки и образование", langHint: "Если в вакансии нужен язык выше вашего уровня, она получит меньше баллов или будет убрана. Ставьте честно.", prefsHint: "Отметьте, что для вас важно: такие вакансии получат больше баллов, неподходящие — меньше. Можно ничего не отмечать.", leadHint: "Не отмечено: вакансии руководителей (Leitung, Teamleiter) убираются. Отмечено: остаются.", wishesHint: "Своими словами: график, удалёнка, что исключить. ИИ учитывает это при оценке.", more: "Дополнительно — можно оставить как есть", moreHint: "ИИ уже заполнил это по резюме. Поправьте, только если видите ошибку.", strHint: "Опыт, который засчитывается при сравнении с требованиями вакансии (например, «руководил командой из 5 человек»).", notHint: "Области, которые вам точно не подходят: такие вакансии получат низкий балл.", exHint: "Названия вакансий для сверки: ИИ сравнивает с ними свою оценку.", winsHint: "Используются в сопроводительных письмах. Только то, что есть в резюме.",
  },
  de: {
    title: "Suche einrichten", step: "Schritt {n} von {m}", back: "Zurück", next: "Weiter", skip: "Überspringen", close: "Schließen",
    wait: "Einen Moment, die KI arbeitet … (bis zu einer Minute)", saved: "Gespeichert ✓", help: "Wo bekomme ich das? Schritt für Schritt",
    s0: "Willkommen", s0t: "Das Programm sammelt Stellen von vielen Seiten, bewertet jede nach Ihrem Lebenslauf und hilft bei Bewerbungen. Die Einrichtung dauert etwa 15 Minuten.",
    s0need: "Sie brauchen:", s0l: ["Ihren Lebenslauf als PDF;", "einen KI-Schlüssel: Claude, ChatGPT (OpenAI) oder Gemini (die Bewertungen zahlen Sie selbst, meist 2–10 € im Monat);", "optional: Gmail (Antworten der Firmen) und kostenlose Schlüssel von Jooble, Adzuna."],
    s0lang: "Sprache der Oberfläche und der Bewertungen:",
    s1: "KI und Schlüssel", s1t: "Die KI liest den Lebenslauf und bewertet Stellen. Wählen Sie den Anbieter, bei dem Sie ein Konto haben (oder anlegen).",
    model: "Modell", key: "Schlüssel (API key)", keyHas: "Ein Schlüssel ist gespeichert. Nur zum Ersetzen einen neuen einfügen.", check: "Prüfen und speichern",
    priceNote: "Preis — etwa für 1 000 bewertete Stellen.",
    help_openai: ["platform.openai.com öffnen und anmelden (oder registrieren).", "Settings → Billing: Guthaben aufladen (ab 5 $).", "platform.openai.com/api-keys → „Create new secret key“.", "Schlüssel (beginnt mit sk-) kopieren und hier einfügen. Die Seite zeigt ihn nur einmal."],
    help_anthropic: ["console.anthropic.com öffnen und anmelden (oder registrieren).", "Settings → Billing: Guthaben aufladen (ab 5 $).", "Settings → API keys → „Create key“.", "Schlüssel (beginnt mit sk-ant-) kopieren und hier einfügen."],
    help_gemini: ["aistudio.google.com/apikey öffnen und mit Google-Konto anmelden.", "„Create API key“ klicken.", "Schlüssel (beginnt mit AIza) kopieren und hier einfügen.", "Für viele Bewertungen Abrechnung in Google Cloud aktivieren (das kostenlose Kontingent ist klein)."],
    s2: "Lebenslauf", s2t: "Laden Sie Ihren Lebenslauf als PDF hoch. Die KI liest ihn und schlägt ein Profil vor, das Sie anpassen. Dasselbe PDF wird den Bewerbungen beigefügt.",
    pdf: "Lebenslauf (PDF)", wunsch: "Als was möchten Sie arbeiten? In eigenen Worten", wunschPh: "z. B. Buchhaltung oder Controlling, Büro, gern Homeoffice",
    modus: "Welche Richtungen vorschlagen", m_beides: "Nach Wünschen und nah an der bisherigen Erfahrung", m_wunsch: "Nur nach meinen Wünschen", m_erfahrung: "Nur nah an der bisherigen Erfahrung",
    read: "Lebenslauf lesen", cvHas: "Ein Lebenslauf ist schon geladen. Nur für einen Neuanfang einen neuen hochladen.",
    s3: "Ihr Profil", s3t: "Ein Entwurf der KI. Prüfen und anpassen: danach sucht und bewertet das Programm. Felder können ergänzt und gelöscht werden.",
    dirs: "Suchrichtungen", dirName: "Name", dirDesc: "Worum geht es", dirEx: "Beispiel-Stellentitel (mit Komma)", dirQ: "Suchbegriffe (je Zeile einer, auf Deutsch)",
    dirExp: "nah an der bisherigen Erfahrung", dirDel: "Löschen", dirAdd: "+ Richtung hinzufügen",
    notFit: "Was nicht passt (je Zeile eins)", strengths: "Was aus der Erfahrung zählt (je Zeile eins)", edu: "Abschluss",
    de: "Deutsch", en: "Englisch", none: "keine", native: "Muttersprache", lead: "Führungspositionen kommen in Frage",
    fitEx: "Beispiele: passt (je Zeile einer)", nofitEx: "Beispiele: passt nicht (je Zeile einer)",
    wins: "Erfolge und Projekte für Anschreiben (je Zeile eins)", wishes: "Wünsche (Arbeitszeit, Homeoffice, was wichtig ist)",
    prefs: "Was Ihnen wichtig ist", p_wenig_telefon: "wenig Telefonate mit Kunden", p_aufstieg_wichtig: "Aufstiegschancen im Unternehmen",
    p_ohne_zeitarbeit: "keine Zeitarbeit", p_grosser_arbeitgeber: "großer Arbeitgeber", p_team_wichtig: "Arbeit im Team",
    salary: "Mindestgehalt pro Jahr, € (0 — egal)",
    s4: "Ort und Umkreis", s4t: "Um diesen Ort sucht das Programm. Stellen mit 100 % Homeoffice in Deutschland passen immer.",
    city: "Ort", radius: "Umkreis, km", find: "Suchen", land: "Bundesland", nearby: "Orte im Umkreis (anpassbar, je Zeile einer)",
    s5: "Stellenquellen", s5t: "Markiert sind Quellen, die zu Ihrem Bundesland passen. Andere können Sie selbst einschalten.",
    fits: "passt zu Ihnen", notFits: "anderes Bundesland oder anderer Ort", notEn: "Stellen meist auf Englisch (Ihr Englisch unter B2)",
    firms: "Firmenseiten: eigene hinzufügen (optional)", firmsHint: "Das Programm prüft selbst die Firmen Ihrer Region, deren Stellen es schon gefunden hat. Fehlt eine Firma, fügen Sie den Link zu ihrer Stellenseite ein (firma.jobs.personio.de), je Zeile einer.",
    bs: "Eigene Absätze für Anschreiben (optional)", bsHint: "Fertige Absätze über Ihre Erfahrung, dazwischen eine Leerzeile. Für jedes Anschreiben nimmt die KI 1–3 passende und ändert sie kaum. Alles hier gilt als geprüfter Fakt.", bsStory: "Erzählen Sie in eigenen Worten, was Sie bisher gemacht haben und warum Sie diese Arbeit suchen", bsStoryPh: "z. B.: In meiner letzten Firma habe ich ein neues System eingeführt und Kollegen geschult …", bsDraft: "✨ Absätze vorschlagen", bsRu: "Übersetzung zur Kontrolle", bsCheck: "Bitte Fakten prüfen: Ungenaues korrigieren oder löschen.", bsReplace: "Aktuelle Absätze durch den neuen Entwurf ersetzen?",
    s5keys: "Außerdem Jooble, Adzuna und Google Jobs: sie brauchen einen kostenlosen Schlüssel (letzter Schritt).",
    s6: "Plan B (optional)", s6t: "Wenn Sie parallel einen Brückenjob suchen: Nebenjob oder Büroarbeit für die Übergangszeit. Plan B hat eigene Richtungen und eine eigene Bewertung.",
    pbOn: "Auch Plan B suchen", pbText: "Welche Arbeit passt als Brücke? In eigenen Worten", pbSuggest: "Richtungen vorschlagen", pbName: "Name",
    s7: "Angaben für Anschreiben", s7t: "Werden in Anschreiben und E-Mails an Arbeitgeber eingesetzt. Bitte prüfen, die KI hat sie aus dem Lebenslauf übernommen.",
    name: "Vor- und Nachname", ort: "Wohnort", tel: "Telefon", email: "E-Mail", start: "Eintrittstermin (auf Deutsch)", startPh: "z. B. ab sofort / ab dem 1. März 2027",
    save: "Speichern und Suche starten", saveOk: "Fertig! Die Suche läuft: die ersten Stellen erscheinen in wenigen Minuten.",
    s8: "Gmail (optional)", s8t: "Das Programm liest Ihr Gmail (nur lesen), erkennt Antworten der Firmen (Absagen, Einladungen) und Jobalarme von StepStone, Indeed, XING, LinkedIn u. a. Nötig ist ein „App-Passwort“, nicht Ihr normales Passwort.",
    help_mail: ["Bestätigung in zwei Schritten einschalten: myaccount.google.com → Sicherheit.", "myaccount.google.com/apppasswords öffnen.", "Namen eingeben, z. B. „Job Search“, und „Erstellen“ klicken.", "Das 16-stellige Passwort kopieren und hier mit der Gmail-Adresse einfügen."],
    mailAddr: "Gmail-Adresse", mailPwd: "App-Passwort (16 Buchstaben)", connect: "Verbinden", mailHas: "Gmail verbunden: {a}",
    s9: "Weitere Schlüssel (optional)", s9t: "Mehr Quellen, mehr Stellen. Alle Schlüssel sind kostenlos, fügen Sie ein, was Sie möchten.",
    help_jooble: ["jooble.org/api/about öffnen.", "Formular ausfüllen (Name, E-Mail; Website optional).", "Der Schlüssel kommt per E-Mail, hier einfügen."],
    help_adzuna: ["developer.adzuna.com öffnen und registrieren.", "Unter „Dashboard → API Access Details“ stehen Application ID und Application Key.", "Beide Werte einfügen."],
    help_google: ["serpapi.com öffnen und registrieren (250 Suchen im Monat kostenlos).", "Auf serpapi.com/manage-api-key „Your Private API Key“ kopieren.", "Schlüssel hier einfügen."],
    appId: "Application ID", appKey: "Application Key", keyOk: "verbunden ✓", finish: "Fertig",
    err: "Fehler: ", needKey: "Bitte zuerst den KI-Schlüssel speichern (Schritt 2).", needCv: "Bitte zuerst den Lebenslauf hochladen.", needCity: "Bitte zuerst den Ort suchen.",
    settings: "⚙ Einstellungen",
    alSubFirst: "Schritt 2. Bei den Jobbörsen abonnieren",
    done: "Fertig", alMailFirst: "Schritt 1. Gmail verbinden, damit das Programm die Jobalarme liest",
    goTo: "Zu Schritt springen",
    alertsLater: "StepStone, Indeed, XING und LinkedIn kommen auch dazu — über E-Mail-Jobalarme. Die richten wir in Schritt 10 ein, nach Gmail.", alS: "Jobalarme von StepStone, Indeed, XING, LinkedIn (optional)", alT: "Diese Jobbörsen erlauben Programmen keinen direkten Abruf. Sie schicken aber neue Stellen per E-Mail, wenn Sie eine Suche abonnieren. Das Programm liest diese Mails in Ihrem Gmail und übernimmt die Stellen mit Bewertung. Das Abo legen Sie einmal selbst an, das Programm zeigt, wie.", alNoMail: "Bitte zuerst Gmail verbinden (Schritt 9) — sonst kann niemand die Mails lesen. Abonnieren geht schon jetzt, prüfen danach.", alHow: ["Unten einen Suchbegriff wählen.", "Bei einer Jobbörse „Suche öffnen“ klicken — die Seite öffnet sich mit fertiger Suche für Ihren Ort.", "Anmelden oder registrieren — unbedingt mit derselben Gmail-Adresse wie im Programm.", "Die Suche als Abo speichern (wie, steht bei jeder Jobbörse).", "Für 2–3 Suchbegriffe wiederholen. Nach ein bis zwei Tagen „Mails prüfen“ klicken."], alQ: "Suchbegriff für das Abo", al_StepStone: "Über den Ergebnissen „Suche speichern“ / „Jobagent erstellen“, Häufigkeit „täglich“.", al_Indeed: "Über den Ergebnissen „Jobalert erhalten“ (oder „Neue Jobs per E-Mail“), dann die Bestätigungsmail von Indeed öffnen.", al_XING: "„Suche speichern“ und E-Mail-Benachrichtigung einschalten.", al_LinkedIn: "Über den Ergebnissen den Schalter „Jobbenachrichtigung“ einschalten, in den Einstellungen „E-Mail“ wählen.", alOpen: "Suche auf {p} öffnen ↗", alOthers: "Mails von Jobware, Stellenanzeigen.de, Kimeta, meinestadt.de, Absolventa, jobvector und yourfirm liest das Programm auch — wenn Sie dort abonnieren, erscheinen die Stellen von selbst.", alCheck: "Mails prüfen", alChecked: "Geprüft: Mails der letzten 30 Tage.", alOk: "✓ Mails in 30 Tagen: {n}", alNone: "noch keine Mails",
    alertsH: "StepStone, Indeed, XING, LinkedIn — über E-Mail-Jobalarme", alertsT: "Diese Jobbörsen erlauben Programmen keinen direkten Abruf. Sie schicken aber neue Stellen per E-Mail, wenn Sie eine Suche abonnieren. Das Programm liest diese Mails in Gmail (Schritt „Gmail“) und übernimmt die Stellen mit Bewertung in die Liste. Abos können Sie jederzeit anlegen, auch nach dem Assistenten.", help_alerts: ["Kostenlos bei der Jobbörse registrieren — mit derselben Gmail-Adresse wie im Schritt „Gmail“.", "StepStone: Suchbegriff und Ort eingeben, „Suche speichern“ / „Jobagent erstellen“.", "Indeed: nach der Suche „Jobalert erhalten“ (oder Schalter „E-Mail-Benachrichtigung“).", "XING: in der Jobsuche „Suche speichern“ und E-Mail-Benachrichtigung einschalten.", "LinkedIn: nach der Suche den Schalter „Jobbenachrichtigung“ über der Liste einschalten.", "Ein Abo = ein Suchbegriff. Legen Sie 3–5 Abos zu Ihren Richtungen an. Unten Ihre Suchbegriffe zum Kopieren."], alertsQ: "Ihre Suchbegriffe (für die Abos):",
    dirText: "Was Sie suchen möchten — in eigenen Worten", dirTextHint: "Schreiben oder diktieren Sie: in welchem Bereich, welcher Branche oder als was Sie arbeiten möchten. Dann „Richtungen vorschlagen“ — die KI fügt sie unten hinzu.", dirTextPh: "z. B.: Buchhaltung oder Lager, gern Logistik, aber kein Vertrieb", dirSuggest: "✨ Richtungen vorschlagen", mic: "🎤 Diktieren", micStop: "⏹ Stopp", micErr: "Mikrofon-Fehler: ", dirsAdded: "Richtungen hinzugefügt: ",
    dirNamePh: "z. B. Buchhaltung", dirFill: "✨ Mit KI ausfüllen", dirFillNeed: "Bitte zuerst den Namen der Richtung eintragen.", dirQHint: "Diese Begriffe gibt das Programm in die Suche der Jobbörsen ein. Auf Deutsch, je Zeile einer.", dirsHint: "Als was Sie arbeiten möchten. Für jede Richtung sucht und bewertet das Programm getrennt. Überflüssiges löschen. Für eine eigene Richtung „+ Richtung hinzufügen“ klicken, Namen eintragen (z. B. „Buchhaltung“) und „Mit KI ausfüllen“: Beschreibung, Beispiele und Suchbegriffe erscheinen von selbst.", blkLang: "Sprachen und Abschluss", langHint: "Verlangt eine Stelle eine höhere Sprachstufe als Ihre, bekommt sie weniger Punkte oder wird aussortiert. Bitte ehrlich angeben.", prefsHint: "Markieren Sie, was Ihnen wichtig ist: passende Stellen bekommen mehr Punkte, unpassende weniger. Nichts markieren ist auch in Ordnung.", leadHint: "Nicht markiert: Führungsstellen (Leitung, Teamleiter) werden aussortiert. Markiert: sie bleiben.", wishesHint: "In eigenen Worten: Arbeitszeit, Homeoffice, was ausgeschlossen ist. Die KI berücksichtigt das.", more: "Weitere Angaben — können so bleiben", moreHint: "Die KI hat das aus dem Lebenslauf übernommen. Nur bei Fehlern ändern.", strHint: "Erfahrung, die beim Abgleich mit den Anforderungen zählt (z. B. „Team von 5 Personen geleitet“).", notHint: "Bereiche, die sicher nicht passen: solche Stellen bekommen wenige Punkte.", exHint: "Stellentitel zum Abgleich: die KI vergleicht ihre Bewertung damit.", winsHint: "Werden in Anschreiben verwendet. Nur, was im Lebenslauf steht.",
  },
};
const PRICE = {  // примерная цена 1 000 оценок (вход ~4 000 токенов с кэшем, ответ ~800)
  "gpt-6-luna": "≈ 1 $", "gpt-6.1-terra": "≈ 7 $", "gpt-6.2-sol": "≈ 13 $",
  "claude-opus-5-5": "≈ 25 $ (самая умная)", "claude-sonnet-5-5": "≈ 12 $", "claude-haiku-5-5": "≈ 0,7 $ (самая дешёвая)",
  "gemini-3.5-flash-lite": "≈ 3 $", "gemini-3.8-flash": "≈ 12 $",
};
const LEVELS = ["keine", "A1", "A2", "B1", "B2", "C1", "C2", "muttersprache"];
const PREFS = ["wenig_telefon", "aufstieg_wichtig", "ohne_zeitarbeit", "grosser_arbeitgeber", "team_wichtig"];
const W_STEPS = 11;
const STEP_KEYS = ["s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "alS", "s9"];
let W = null;  // состояние мастера: {step, st (с сервера), profil, planb, geo, ...}

const wt = (k, v) => { let s = (W_TXT[LANG] || W_TXT.ru)[k] ?? W_TXT.ru[k] ?? k; if (v) Object.entries(v).forEach(([a, b]) => { s = s.replace(`{${a}}`, b); }); return s; };
const wesc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const lines = (a) => (a || []).join("\n");
const unlines = (s) => String(s || "").split(/\n/).map((x) => x.trim()).filter(Boolean);
const helpBox = (key) => `<details class="w-help"><summary>${wt("help")}</summary><ol>${wt(key).map((x) => `<li>${wesc(x)}</li>`).join("")}</ol></details>`;

async function openSetup(step, single) {
  const st = await api("/api/setup");
  W = {
    step: step ?? (st.setup_done || (st.has_key && st.has_draft) ? 3 : st.has_key ? 2 : 0), st, profil: st.profil || { richtungen: [] }, geo: st.geo || {},
    planb: st.planb || { enabled: false, richtungen: [] }, sources: st.sources, absender: st.absender || {},
    location: st.location, radius: st.radius_km || 50, cv_pdf: st.bewerbung?.cv_pdf || "",
    wuensche: st.wuensche || "", wuensche_planb: st.wuensche_planb || "", eintritt: st.bewerbung?.eintritt || "",
    bausteine: st.bausteine || "", firmen: st.firmen || [],
    min_salary: st.min_salary || 0, provider: st.provider, model: st.model, single: !!single,
  };
  $("#wizard").hidden = false;
  wRender();
}

function wRender() {
  const s = W.step, body = [wStep0, wStep1, wStep2, wStep3, wStep4, wStep5, wStep6, wStep7, wStep8, wStepAlerts, wStep9][s]();
  const optional = [6, 8, 9, 10].includes(s);
  if (W.single) {
    $("#wizBody").innerHTML = `<div class="w-top"><span></span><button class="neutral small" data-w="close">${wt("close")}</button></div>
      ${body}<div class="w-msg" id="wMsg"></div>
      <div class="w-nav"><span></span><button data-w="close">${wt("done")}</button></div>`;
    return;
  }
  $("#wizBody").innerHTML = `
    <div class="w-top"><span class="muted">${wt("step", { n: s + 1, m: W_STEPS })}</span>
      ${W.st.setup_done ? `<select id="wGo" title="${wt("goTo")}">${STEP_KEYS.map((k, i) => `<option value="${i}" ${i === s ? "selected" : ""}>${i + 1}. ${wesc(wt(k))}</option>`).join("")}</select>
        <button class="neutral small" data-w="close">${wt("close")}</button>` : ""}</div>
    <div class="w-dots">${Array.from({ length: W_STEPS }, (_, i) => `<span class="${i < s ? "done" : i === s ? "cur" : ""}"></span>`).join("")}</div>
    ${body}
    <div class="w-msg" id="wMsg"></div>
    <div class="w-nav">
      ${s > 0 ? `<button class="neutral" data-w="back">${wt("back")}</button>` : "<span></span>"}
      <span>${optional ? `<button class="ghost" data-w="skip">${wt("skip")}</button> ` : ""}
      ${s === 7 ? `<button data-w="save">${wt("save")}</button>` : s === 10 ? `<button data-w="finish">${wt("finish")}</button>` : `<button data-w="next">${wt("next")}</button>`}</span>
    </div>`;
  $("#wizBody").scrollTop = 0;
}

function wMsg(text, bad) { const m = $("#wMsg"); m.textContent = text || ""; m.classList.toggle("bad", !!bad); }
async function wCall(url, body, btn) {
  if (btn) btn.disabled = true;
  wMsg(wt("wait")); W.busy = true;
  try {
    const r = await api(url, body);
    wMsg(r.ok ? "" : wt("err") + (r.error || "?"), !r.ok);
    return r;
  } catch (e) { wMsg(wt("err") + e, true); return { ok: false }; } finally { if (btn) btn.disabled = false; if (W) W.busy = false; }
}

// ---------- Шаги ----------
function wStep0() {
  return `<h2>${wt("s0")}</h2><p>${wt("s0t")}</p><p><b>${wt("s0need")}</b></p><ul>${wt("s0l").map((x) => `<li>${wesc(x)}</li>`).join("")}</ul>
    <p>${wt("s0lang")} <span class="w-langsel"><button data-wlang="ru" class="${LANG === "ru" ? "active" : ""}">Русский</button><button data-wlang="de" class="${LANG === "de" ? "active" : ""}">Deutsch</button></span></p>`;
}

function wStep1() {
  const P = W.st.providers, p = W.provider;
  return `<h2>${wt("s1")}</h2><p>${wt("s1t")}</p>
    <div class="w-choice">${Object.entries(P).map(([k, v]) => `<label class="w-card ${k === p ? "on" : ""}"><input type="radio" name="wProv" value="${k}" ${k === p ? "checked" : ""}> ${wesc(v.name)}</label>`).join("")}</div>
    <label class="lbl">${wt("model")}<select id="wModel">${P[p].models.map((m) => `<option value="${m}" ${m === W.model ? "selected" : ""}>${m} — ${PRICE[m] || ""}</option>`).join("")}</select></label>
    <p class="muted">${wt("priceNote")}</p>
    <label class="lbl">${wt("key")}<input id="wKey" type="password" autocomplete="off" placeholder="${wesc(P[p].key_hint)}"></label>
    ${W.st.has_key && W.st.provider === p ? `<p class="muted">${wt("keyHas")}</p>` : ""}
    ${helpBox("help_" + p)}
    <p><button data-w="saveAi">${wt("check")}</button></p>`;
}

function wStep2() {
  return `<h2>${wt("s2")}</h2><p>${wt("s2t")}</p>
    ${W.st.has_cv_text ? `<p class="muted">${wt("cvHas")}</p>` : ""}
    <label class="lbl">${wt("pdf")}<input id="wPdf" type="file" accept="application/pdf,.pdf"></label>
    <label class="lbl">${wt("wunsch")}<textarea id="wWunsch" rows="3" placeholder="${wesc(wt("wunschPh"))}"></textarea></label><p>${micBtn("wWunsch")}</p>
    <div class="lbl">${wt("modus")}${["beides", "wunsch", "erfahrung"].map((m, i) => `<label class="w-radio"><input type="radio" name="wModus" value="${m}" ${i === 0 ? "checked" : ""}> ${wt("m_" + m)}</label>`).join("")}</div>
    <p><button data-w="readCv">${wt("read")}</button></p>`;
}

function dirEditor(list, prefix) {
  return `<div id="${prefix}Dirs">${(list || []).map((r, i) => `
    <div class="w-dir" data-i="${i}">
      <div class="w-row"><label class="lbl">${wt("dirName")}<input data-f="name" value="${wesc(r.name)}" placeholder="${wesc(wt("dirNamePh"))}"></label>
        <button class="ghost small" data-wfill="${prefix}" data-i="${i}">${wt("dirFill")}</button></div>
      <label class="lbl">${wt("dirDesc")}<textarea data-f="beschreibung" rows="2">${wesc(r.beschreibung)}</textarea></label>
      <label class="lbl">${wt("dirEx")}<input data-f="beispiele" value="${wesc((r.beispiele || []).join(", "))}"></label>
      <label class="lbl">${wt("dirQ")}<span class="w-hint">${wt("dirQHint")}</span><textarea data-f="queries" rows="4">${wesc(lines(r.queries))}</textarea></label>
      <div class="w-right"><button class="neutral small" data-wdel="${prefix}" data-i="${i}">${wt("dirDel")}</button></div>
    </div>`).join("")}</div>
    <button class="w-add" data-wadd="${prefix}">${wt("dirAdd")}</button>`;
}
function readDirs(prefix, old) {
  return [...document.querySelectorAll(`#${prefix}Dirs .w-dir`)].map((el) => {
    const f = (n) => el.querySelector(`[data-f="${n}"]`);
    const prev = old[+el.dataset.i] || {};
    return { ...prev, name: f("name").value.trim(), beschreibung: f("beschreibung").value.trim(),
      beispiele: f("beispiele").value.split(",").map((x) => x.trim()).filter(Boolean), queries: unlines(f("queries").value) };
  });
}
const lvlSel = (id, val, noneKey) => `<select id="${id}">${LEVELS.map((l) => `<option value="${l}" ${l === val ? "selected" : ""}>${l === "keine" ? wt(noneKey) : l === "muttersprache" ? wt("native") : l}</option>`).join("")}</select>`;

const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const micBtn = (id) => SR ? `<button class="ghost small" data-wmic="${id}">${wt("mic")}</button> ` : "";
let wRec = null;
function wMic(btn) {
  if (wRec) { wRec.stop(); return; }
  const ta = document.getElementById(btn.dataset.wmic), base = ta.value ? ta.value.trimEnd() + " " : "";
  wRec = new SR(); wRec.lang = W.lang === "de" ? "de-DE" : "ru-RU"; wRec.continuous = true; wRec.interimResults = true;
  wRec.onresult = (e) => { ta.value = base + [...e.results].map((r) => r[0].transcript).join(" "); };
  wRec.onerror = (e) => wMsg(wt("micErr") + e.error, true);
  wRec.onend = () => { wRec = null; btn.textContent = wt("mic"); btn.classList.remove("rec"); };
  wRec.start(); btn.textContent = wt("micStop"); btn.classList.add("rec");
}
const hint = (k) => `<p class="w-hint">${wt(k)}</p>`;
function wStep3() {
  const p = W.profil, sp = p.sprachen || {}, v = p.vorlieben || {}, kal = p.kalibrierung || {};
  if (!(p.richtungen || []).length && !W.st.has_cv_text) return `<h2>${wt("s3")}</h2><p class="bad">${wt("needCv")}</p>`;
  return `<h2>${wt("s3")}</h2><p>${wt("s3t")}</p>
    <section class="w-block"><h3>1. ${wt("dirs")}</h3>${hint("dirsHint")}
      <div class="w-ask"><label class="lbl">${wt("dirText")}<span class="w-hint">${wt("dirTextHint")}</span>
        <textarea id="wDirText" rows="3" placeholder="${wesc(wt("dirTextPh"))}">${wesc(W.dirText || "")}</textarea></label>
        <p>${micBtn("wDirText")}<button data-w="suggestDirs">${wt("dirSuggest")}</button></p></div>
      ${dirEditor(p.richtungen, "wMain")}</section>
    <section class="w-block"><h3>2. ${wt("blkLang")}</h3>${hint("langHint")}
      <div class="w-row"><label class="lbl">${wt("de")}${lvlSel("wDe", sp.deutsch || "B1", "none")}</label>
        <label class="lbl">${wt("en")}${lvlSel("wEn", sp.englisch || "keine", "none")}</label></div>
      <label class="lbl">${wt("edu")}<input id="wEdu" value="${wesc(p.ausbildung)}"></label></section>
    <section class="w-block"><h3>3. ${wt("prefs")}</h3>${hint("prefsHint")}
      ${PREFS.map((k) => `<label class="w-radio"><input type="checkbox" data-pref="${k}" ${v[k] ? "checked" : ""}> ${wt("p_" + k)}</label>`).join("")}
      <label class="w-radio"><input type="checkbox" id="wLead" ${p.fuehrung_ok ? "checked" : ""}> ${wt("lead")}</label>${hint("leadHint")}
      <label class="lbl">${wt("salary")}<input id="wSal" type="number" min="0" step="1000" value="${W.min_salary || 0}"></label>
      <label class="lbl">${wt("wishes")}<span class="w-hint">${wt("wishesHint")}</span><textarea id="wWishes" rows="3">${wesc(W.wuensche)}</textarea></label></section>
    <details class="w-block w-more"><summary>${wt("more")}</summary>${hint("moreHint")}
      <label class="lbl">${wt("strengths")}<span class="w-hint">${wt("strHint")}</span><textarea id="wStr" rows="4">${wesc(lines(p.staerken))}</textarea></label>
      <label class="lbl">${wt("notFit")}<span class="w-hint">${wt("notHint")}</span><textarea id="wNot" rows="3">${wesc(lines(p.nicht_passend))}</textarea></label>
      <label class="lbl">${wt("fitEx")}<span class="w-hint">${wt("exHint")}</span><textarea id="wFit" rows="3">${wesc(lines(kal.passt))}</textarea></label>
      <label class="lbl">${wt("nofitEx")}<textarea id="wNofit" rows="3">${wesc(lines(kal.passt_nicht))}</textarea></label>
      <label class="lbl">${wt("wins")}<span class="w-hint">${wt("winsHint")}</span><textarea id="wWins" rows="3">${wesc(lines(p.erfolge))}</textarea></label>
    </details>`;
}
function readStep3() {
  if (!$("#wMainDirs")) return;
  const p = W.profil;
  p.richtungen = readDirs("wMain", p.richtungen || []);
  if ($("#wDirText")) W.dirText = $("#wDirText").value;
  p.staerken = unlines($("#wStr").value); p.ausbildung = $("#wEdu").value.trim();
  p.sprachen = { deutsch: $("#wDe").value, englisch: $("#wEn").value }; p.fuehrung_ok = $("#wLead").checked;
  p.nicht_passend = unlines($("#wNot").value); p.kalibrierung = { passt: unlines($("#wFit").value), passt_nicht: unlines($("#wNofit").value) };
  p.erfolge = unlines($("#wWins").value); W.wuensche = $("#wWishes").value;
  p.vorlieben = Object.fromEntries(PREFS.map((k) => [k, document.querySelector(`[data-pref="${k}"]`).checked]));
  W.min_salary = +$("#wSal").value || 0;
}

function wStep4() {
  const g = W.geo || {};
  return `<h2>${wt("s4")}</h2><p>${wt("s4t")}</p>
    <div class="w-row"><label class="lbl">${wt("city")}<input id="wCity" value="${wesc(W.location || W.absender.ort || "")}"></label>
      <label class="lbl">${wt("radius")}<select id="wRad">${[10, 25, 50, 75, 100].map((r) => `<option ${r === +W.radius ? "selected" : ""}>${r}</option>`).join("")}</select></label></div>
    <p><button data-w="geo">${wt("find")}</button></p>
    ${g.bundesland ? `<p><b>${wt("land")}:</b> ${wesc(g.bundesland)} · PLZ ${wesc(g.plz)}</p>
      <label class="lbl">${wt("nearby")}<textarea id="wNear" rows="6">${wesc(lines(g.nearby))}</textarea></label>` : ""}`;
}
function readStep4() { if ($("#wNear")) W.geo.nearby = unlines($("#wNear").value); if ($("#wCity") && $("#wCity").value.trim()) W.location = W.geo.ort || $("#wCity").value.trim(); }

function wStep5() {
  return `<h2>${wt("s5")}</h2><p>${wt("s5t")}</p>
    ${(W.sources || []).map((s) => `<label class="w-src ${s.fits ? "" : "dim"}"><input type="checkbox" data-src="${s.id}" ${s.enabled ? "checked" : ""}>
      <span>${wesc(s.name)}<br><span class="muted">${s.fits ? wt("fits") : s.why === "english" ? wt("notEn") : wt("notFits")}</span></span></label>`).join("")}
    <label class="lbl">${wt("firms")}<span class="w-hint">${wt("firmsHint")}</span><textarea id="wFirms" rows="3" placeholder="firma.jobs.personio.de">${wesc(lines(W.firmen))}</textarea></label>
    <p class="muted">${wt("s5keys")}</p>
    <p class="w-hint">${wt("alertsLater")}</p>`;
}
function readStep5() { if ($("#wFirms")) W.firmen = unlines($("#wFirms").value); document.querySelectorAll("[data-src]").forEach((c) => { const s = W.sources.find((x) => x.id === c.dataset.src); if (s) s.enabled = c.checked; }); }

function wStep6() {
  const pb = W.planb;
  return `<h2>${wt("s6")}</h2><p>${wt("s6t")}</p>
    <label class="w-radio"><input type="checkbox" id="wPbOn" ${pb.enabled ? "checked" : ""}> ${wt("pbOn")}</label>
    <div id="wPbBox" ${pb.enabled ? "" : "hidden"}>
      <label class="lbl">${wt("pbText")}<textarea id="wPbText" rows="3">${wesc(W.wuensche_planb)}</textarea></label>
      <p><button class="ghost" data-w="pbSuggest">${wt("pbSuggest")}</button></p>
      ${dirEditor(pb.richtungen, "wPb")}
      <label class="lbl">${wt("notFit")}<textarea id="wPbNot" rows="3">${wesc(lines(pb.nicht_passend))}</textarea></label>
      <label class="lbl">${wt("salary")}<input id="wPbSal" type="number" min="0" step="1000" value="${pb.min_salary || 0}"></label>
    </div>`;
}
function readStep6() {
  if (!$("#wPbOn")) return;
  W.planb.enabled = $("#wPbOn").checked;
  if (!$("#wPbDirs")) return;
  W.planb.richtungen = readDirs("wPb", W.planb.richtungen || []);
  W.planb.nicht_passend = unlines($("#wPbNot").value); W.planb.min_salary = +$("#wPbSal").value || 0;
  W.wuensche_planb = $("#wPbText").value;
}

function wStep7() {
  const a = W.absender;
  return `<h2>${wt("s7")}</h2><p>${wt("s7t")}</p>
    <label class="lbl">${wt("name")}<input id="wName" value="${wesc(a.name)}"></label>
    <div class="w-row"><label class="lbl">${wt("ort")}<input id="wOrt" value="${wesc(a.ort)}"></label>
      <label class="lbl">${wt("tel")}<input id="wTel" value="${wesc(a.telefon)}"></label></div>
    <label class="lbl">${wt("email")}<input id="wMail" value="${wesc(a.email)}"></label>
    <label class="lbl">${wt("start")}<input id="wStart" value="${wesc(W.eintritt)}" placeholder="${wesc(wt("startPh"))}"></label>
    <details class="w-block w-more" ${W.bausteine || W.bsStory ? "open" : ""}><summary>${wt("bs")}</summary>${hint("bsHint")}
      <div class="w-ask"><label class="lbl">${wt("bsStory")}<textarea id="wBsStory" rows="3" placeholder="${wesc(wt("bsStoryPh"))}">${wesc(W.bsStory || "")}</textarea></label>
        <p>${micBtn("wBsStory")}<button class="ghost small" data-w="bsDraft">${wt("bsDraft")}</button></p></div>
      <label class="lbl"><textarea id="wBs" rows="10">${wesc(W.bausteine)}</textarea></label>
      ${W.bsRu ? `<p class="bad">${wt("bsCheck")}</p>${LANG === "ru" ? `<div class="w-hint"><b>${wt("bsRu")}</b><br>${wesc(W.bsRu).replace(/\n/g, "<br>")}</div>` : ""}` : ""}
    </details>`;
}
function readStep7() {
  if (!$("#wName")) return;
  W.absender = { name: $("#wName").value, ort: $("#wOrt").value, telefon: $("#wTel").value, email: $("#wMail").value };
  W.eintritt = $("#wStart").value; W.bausteine = $("#wBs").value; W.bsStory = $("#wBsStory").value;
}

function wStep8() {
  return `<h2>${wt("s8")}</h2><p>${wt("s8t")}</p>
    ${W.st.has_mail ? `<p class="good">${wt("mailHas", { a: wesc(W.st.mail_address) })}</p>` : ""}
    ${helpBox("help_mail")}
    <label class="lbl">${wt("mailAddr")}<input id="wMailAddr" value="${wesc(W.st.mail_address || W.absender.email || "")}"></label>
    <label class="lbl">${wt("mailPwd")}<input id="wMailPwd" type="password" autocomplete="off"></label>
    <p><button data-w="mail">${wt("connect")}</button></p>`;
}

const ALERT_URL = {
  StepStone: (q, c) => `https://www.stepstone.de/jobs/${encodeURIComponent(q.toLowerCase().replace(/\s+/g, "-"))}/in-${encodeURIComponent(c.toLowerCase().replace(/\s+/g, "-"))}?radius=30`,
  Indeed: (q, c) => `https://de.indeed.com/jobs?q=${encodeURIComponent(q)}&l=${encodeURIComponent(c)}&radius=25`,
  XING: (q, c) => `https://www.xing.com/jobs/search?keywords=${encodeURIComponent(q)}&location=${encodeURIComponent(c)}&radius=30`,
  LinkedIn: (q, c) => `https://www.linkedin.com/jobs/search/?keywords=${encodeURIComponent(q)}&location=${encodeURIComponent(c + ", Deutschland")}&distance=25`,
};
function wStepAlerts() {
  const qs = [...new Set((W.profil.richtungen || []).flatMap((r) => r.queries || []))];
  W.alertQ = W.alertQ && qs.includes(W.alertQ) ? W.alertQ : qs[0] || "";
  const city = W.location || W.geo.ort || "";
  const counts = W.alertCounts || null;
  const status = (p) => !counts ? "" : counts[p] ? `<span class="good">${wt("alOk", { n: counts[p] })}</span>` : `<span class="muted">${wt("alNone")}</span>`;
  return `<h2>${wt("alS")}</h2><p>${wt("alT")}</p>
    ${W.st.has_mail ? `<p class="good">${wt("mailHas", { a: wesc(W.st.mail_address) })}</p>` : W.single ? `<section class="w-dir"><h3>${wt("alMailFirst")}</h3>
      ${helpBox("help_mail")}
      <label class="lbl">${wt("mailAddr")}<input id="wMailAddr" value="${wesc(W.st.mail_address || W.absender.email || "")}"></label>
      <label class="lbl">${wt("mailPwd")}<input id="wMailPwd" type="password" autocomplete="off"></label>
      <p><button data-w="mail">${wt("connect")}</button></p></section>` : `<p class="bad">${wt("alNoMail")}</p>`}
    ${W.single && !W.st.has_mail ? `<h3>${wt("alSubFirst")}</h3>` : ""}
    <ol class="w-steps">${wt("alHow").map((x) => `<li>${wesc(x)}</li>`).join("")}</ol>
    <label class="lbl">${wt("alQ")}<select id="wAlertQ">${qs.map((q) => `<option ${q === W.alertQ ? "selected" : ""}>${wesc(q)}</option>`).join("")}</select></label>
    ${Object.keys(ALERT_URL).map((p) => `<div class="w-dir w-alert">
      <div class="w-row"><h3>${p}</h3><span>${status(p)}</span></div>
      <p class="w-hint">${wesc(wt("al_" + p))}</p>
      <a class="btn ghost small" target="_blank" rel="noopener" href="${wesc(ALERT_URL[p](W.alertQ, city))}">${wt("alOpen", { p })}</a></div>`).join("")}
    <p class="w-hint">${wt("alOthers")}</p>
    <p><button data-w="alertsCheck" ${W.st.has_mail ? "" : "disabled"}>${wt("alCheck")}</button></p>`;
}

function wStep9() {
  const has = Object.fromEntries((W.st.key_sources || []).map((k) => [k.id, k.has]));
  const ok = (id) => (has[id] ? ` <span class="good">${wt("keyOk")}</span>` : "");
  return `<h2>${wt("s9")}</h2><p>${wt("s9t")}</p>
    <h3>Jooble${ok("jooble")}</h3>${helpBox("help_jooble")}
    <div class="w-row"><input id="wJooble" type="password" autocomplete="off" placeholder="Jooble API key"><button class="small" data-w="jooble">${wt("check")}</button></div>
    <h3>Adzuna${ok("adzuna")}</h3>${helpBox("help_adzuna")}
    <div class="w-row"><input id="wAdzId" placeholder="${wt("appId")}"><input id="wAdzKey" type="password" autocomplete="off" placeholder="${wt("appKey")}"><button class="small" data-w="adzuna">${wt("check")}</button></div>
    <h3>Google Jobs (SerpAPI)${ok("google")}</h3>${helpBox("help_google")}
    <div class="w-row"><input id="wSerp" type="password" autocomplete="off" placeholder="SerpAPI key"><button class="small" data-w="serp">${wt("check")}</button></div>`;
}

function wReadAll() { [readStep3, readStep4, readStep5, readStep6, readStep7].forEach((f) => f()); }

// ---------- Действия ----------
async function wAction(a, btn) {
  wReadAll();
  if (a === "close") { $("#wizard").hidden = true; W = null; return schedulePoll(300); }
  if (a === "back") { W.step--; return wRender(); }
  if (a === "skip" || a === "next") {
    if (a === "next" && W.step === 1 && !W.st.has_key) return wMsg(wt("needKey"), true);
    if (W.busy) return wMsg(wt("wait"));
    if (a === "next" && W.step === 2 && $("#wPdf")?.files[0]) return wAction("readCv", btn);  // файл выбран — читаем
    if (a === "next" && W.step === 2 && !(W.profil.richtungen || []).length) return wMsg(wt("needCv"), true);
    if (a === "next" && W.step === 4 && !W.geo.bundesland) return wMsg(wt("needCity"), true);
    W.step++; return wRender();
  }
  if (a === "saveAi") {
    const r = await wCall("/api/setup/ai", { provider: W.provider, model: $("#wModel").value, key: $("#wKey").value }, btn);
    if (r.ok) { W.st.has_key = true; W.st.provider = W.provider; W.model = $("#wModel").value; W.step = 2; wRender(); }
    return;
  }
  if (a === "suggestDirs") {
    const r = await wCall("/api/setup/dir", { text: W.dirText }, btn);
    if (r.ok) {
      const have = new Set((W.profil.richtungen || []).map((x) => x.id));
      const add = r.richtungen.filter((x) => !have.has(x.id));
      W.profil.richtungen = [...(W.profil.richtungen || []), ...add];
      const y = window.scrollY; wRender(); window.scrollTo(0, y); wMsg(wt("dirsAdded") + add.length);
    }
    return;
  }
  if (a === "alertsCheck") {
    const r = await wCall("/api/setup/alerts", {}, btn);
    if (r.ok) { W.alertCounts = r.counts; wRender(); wMsg(wt("alChecked")); }
    return;
  }
  if (a === "readCv") {
    const f = $("#wPdf").files[0];
    if (!f) { if (W.st.has_cv_text && (W.profil.richtungen || []).length) { W.step = 3; return wRender(); } return wMsg(wt("needCv"), true); }
    const pdf = await new Promise((res) => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.readAsDataURL(f); });
    const r = await wCall("/api/setup/cv", { pdf, filename: f.name, wunsch: $("#wWunsch").value,
      modus: document.querySelector("[name=wModus]:checked").value }, btn);
    if (r.ok) {
      W.profil = { ...r.profil, vorlieben: W.profil.vorlieben || {} }; W.absender = { ...r.absender, ...Object.fromEntries(Object.entries(W.absender).filter(([, v]) => v)) };
      W.cv_pdf = r.cv_pdf; W.st.has_cv_text = true; if ($("#wWunsch").value) W.wuensche = $("#wWunsch").value;
      W.step = 3; wRender();
    }
    return;
  }
  if (a === "geo") {
    const r = await wCall("/api/setup/geo", { city: $("#wCity").value, radius: +$("#wRad").value }, btn);
    if (r.ok) { W.geo = r.geo; W.location = r.geo.ort; W.radius = +$("#wRad").value; W.sources = r.sources; wRender(); }
    return;
  }
  if (a === "bsDraft") {
    if (W.bausteine.trim() && !confirm(wt("bsReplace"))) return;
    const r = await wCall("/api/setup/bausteine", { text: W.bsStory }, btn);
    if (r.ok) { W.bausteine = r.text; W.bsRu = r.ru; wRender(); }
    return;
  }
  if (a === "pbSuggest") {
    const r = await wCall("/api/setup/planb", { text: $("#wPbText").value }, btn);
    if (r.ok) { W.planb = { ...W.planb, ...r.profil, enabled: true }; W.wuensche_planb = $("#wPbText").value; wRender(); }
    return;
  }
  if (a === "save") {
    const r = await wCall("/api/setup/save", { profil: W.profil, planb: W.planb, wuensche: W.wuensche, wuensche_planb: W.wuensche_planb,
      location: W.location, radius_km: W.radius, geo: W.geo, sources: W.sources, absender: W.absender, eintritt: W.eintritt,
      cv_pdf: W.cv_pdf, bausteine: W.bausteine, firmen: W.firmen, min_salary: W.min_salary, ui_lang: LANG }, btn);
    if (r.ok) { W.st.setup_done = true; W.step = 8; wRender(); wMsg(wt("saveOk")); schedulePoll(500); }
    return;
  }
  if (a === "mail") {
    const r = await wCall("/api/settings", { mail_address: $("#wMailAddr").value, mail_password: $("#wMailPwd").value }, btn);
    if (r.ok) { W.st.has_mail = true; W.st.mail_address = $("#wMailAddr").value; W.step = 9; wRender(); wMsg(wt("saved")); }
    return;
  }
  const keyCalls = { jooble: () => ({ jooble_key: $("#wJooble").value }), adzuna: () => ({ adzuna_id: $("#wAdzId").value, adzuna_key: $("#wAdzKey").value }),
    serp: () => ({ serpapi_key: $("#wSerp").value }) };
  if (keyCalls[a]) {
    const r = await wCall("/api/settings", keyCalls[a](), btn);
    if (r.ok) { W.st = await api("/api/setup"); wRender(); wMsg(wt("saved")); }
    return;
  }
  if (a === "finish") { $("#wizard").hidden = true; W = null; schedulePoll(300); load(); }
}

document.addEventListener("click", (e) => {
  if (!W) return;
  const b = e.target.closest("[data-w]");
  if (b) { e.preventDefault(); return wAction(b.dataset.w, b); }
  const wl = e.target.closest("[data-wlang]");
  if (wl) { setLang(wl.dataset.wlang).then(wRender); return; }
  const add = e.target.closest("[data-wadd]");
  if (add) {
    wReadAll();
    (add.dataset.wadd === "wMain" ? W.profil : W.planb).richtungen = [...((add.dataset.wadd === "wMain" ? W.profil : W.planb).richtungen || []),
      { name: "", beschreibung: "", beispiele: [], queries: [], herkunft: "wunsch" }];
    return wRender();
  }
  const mic = e.target.closest("[data-wmic]");
  if (mic) { wMic(mic); return; }
  const fill = e.target.closest("[data-wfill]");
  if (fill) {
    wReadAll();
    const obj = fill.dataset.wfill === "wMain" ? W.profil : W.planb, r = obj.richtungen[+fill.dataset.i];
    if (!r?.name) return wMsg(wt("dirFillNeed"), true);
    wCall("/api/setup/dir", { name: r.name, planb: fill.dataset.wfill !== "wMain" }, fill).then((res) => {
      if (!res.ok) return;
      Object.assign(r, res.richtung, { name: r.name });
      const y = window.scrollY; wRender(); window.scrollTo(0, y);
    });
    return;
  }
  const del = e.target.closest("[data-wdel]");
  if (del) {
    wReadAll();
    const obj = del.dataset.wdel === "wMain" ? W.profil : W.planb;
    obj.richtungen.splice(+del.dataset.i, 1);
    return wRender();
  }
});
document.addEventListener("change", (e) => {
  if (!W) return;
  if (e.target.name === "wProv") { W.provider = e.target.value; W.model = W.st.providers[W.provider].models[0]; wRender(); }
  if (e.target.id === "wPbOn") { wReadAll(); W.planb.enabled = e.target.checked; wRender(); }
  if (e.target.id === "wGo") { wReadAll(); W.step = +e.target.value; wRender(); }
  if (e.target.id === "wAlertQ") { W.alertQ = e.target.value; const y = $("#wizBody").scrollTop; wRender(); $("#wizBody").scrollTop = y; }
});
