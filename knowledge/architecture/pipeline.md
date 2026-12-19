---
type: Architecture
title: Конвейер обработки вакансий
description: Сбор → фильтры/дедуп → префильтр ИИ → оценка score_job против резюме; запускается при старте и раз в сутки планировщиком.
tags: [pipeline, scoring, openai]
generated: { by: agent/mcp, at: "2026-11-24T09:54:53Z" }
status: stable
---

- `server.py`: `run_pipeline`, `run_prefilter`, `score_pending`, `scheduler`, учёт расходов `record_usage` / `over_budget`.
- `app/collect.py` — сбор со всех источников.
- `app/dubletten.py` — нестрогие повторы, до и после оценки.
- `app/filters.py` — уровень должности по профилю, дедупликация (`dedup_key`), сроки, истёкшие вакансии.
- `app/scoring.py` — `prefilter`, `score_job`, `translate` (OpenAI, через `app/llm.py`, модель из `.env` `AI_MODEL`).
- `app/enrich.py`, `app/bewerbung.py`, `app/kontakt.py`, `app/mail.py` — обогащение, отклики, контакты, проверка почты.

# Related Concepts
- [Модели ИИ](../decisions/ai-models.md): выбор, замена отключённых, модель для писем
- [Повторы вакансий](../decisions/fuzzy-duplicates.md): удаление до и после оценки
- [Уровень должности](../decisions/manager-titles.md): отбор по профилю
- [Письма](../decisions/letters.md): стиль, свои абзацы, заметка
- [Источники вакансий](sources.md): откуда берутся вакансии
- [Метод оценки: сначала суть работы, потом профильность](../decisions/scoring-method.md): Метод оценки score_job: сначала суть работы и область, затем профильность; потолки FACH_CAP
- [Ручное добавление: две шкалы, проверка дублей и немецкого](../decisions/manual-add-dual-scale.md): ручная вакансия оценивается по IT и по плану Б, дубль автопоиска не создаётся
