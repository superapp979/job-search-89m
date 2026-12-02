---
type: Decision
title: Полный текст вакансий из писем по ссылке (только открытые площадки)
description: "Вакансии из писем Absolventa, Stellenanzeigen.de, kimeta, heise и yourfirm получают полный текст со страницы по ссылке из письма; StepStone, Indeed, LinkedIn и XING не открываем, Adzuna, jobvector и meinestadt закрыты 403."
tags: [mail_alert, enrich, fulltext, sources]
generated: { by: agent/mcp, at: "2026-12-02T08:21:32Z" }
status: stable
---

## Решение (02.12.2026)

Проблема: в письмах-подписках есть только название, фирма и город. Arbeitsagentur находила полный текст лишь для 1 из 14 вакансий, остальные оценивались по названию с потолком 60. В первый день вышло 14 вакансий подряд с оценкой ровно 60.

Как сделано: `app/fulltext.py` (`fetch(url, via, title)`), вызывается в `enrich()` до поиска в Arbeitsagentur.
- Разрешены только площадки из `ALLOWED`: Absolventa, Stellenanzeigen.de, Kimeta, heise Jobs, yourfirm. После переадресации проверяется домен.
- `FORBIDDEN` (stepstone, indeed, linkedin, xing): переадресация туда обрывается. Правила этих площадок запрещают автоматический сбор, есть риск бана, пользователь это подтвердил.
- Adzuna, jobvector и meinestadt (через mailtrack) отвечают 403 из-за защиты от ботов. Обходить её не будем.
- Текст берётся из JSON-LD JobPosting, а если его нет, то из текста страницы вокруг раздела «Aufgaben». Сначала проверяется, что `<title>` или `<h1>` похожи на название вакансии (`similar_title`): снятая вакансия ведёт на поиск или 404.
- Одна страница на вакансию и только для тех, что прошли фильтры (`enrich` берёт `status in (neu, interessant)` и `filter_reason IS NULL`).

Проверка 02.12: из 40 вакансий получилось 30. Отказы: 404/410 (вакансию сняли) и общие страницы Absolventa. После пересчёта две вакансии kimeta ушли в архив, потому что в полном тексте нашлось требование свободного английского.

Для StepStone, Indeed и LinkedIn полный текст пользователь вставляет в карточку сам.

Связано: [[architecture/sources]].
