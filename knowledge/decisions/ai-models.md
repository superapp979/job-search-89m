---
type: Decision
title: "Модели ИИ: замена отключённых и отдельная модель для писем"
description: "Список моделей в app/llm.py; отключённые имена заменяются сами (REPLACED); письма пишет модель посильнее (LETTER_UPGRADE)."
tags: [ai, models]
generated: { by: "claude-opus-5-5", at: "2026-12-18T16:00:00+01:00" }
status: stable
---

- В 12.2026 OpenAI отключил `gpt-5-mini`: проверка ключа и оценка переставали работать. Google с 01.12.2026 перенаправляет `gemini-2.5-*` на другие модели.
- По умолчанию: `gpt-6-luna`, `claude-opus-5-5` (дешевле: `claude-haiku-5-5`), `gemini-3.5-flash-lite`.
- `REPLACED`: старое имя в `.env` заменяется новым при каждом запросе, человеку ничего делать не нужно.
- Модели gpt-6 не знают `reasoning_effort: minimal`, наименьшее значение — `low`.
- `letter_model()`: письма и черновики абзацев пишет модель посильнее того же провайдера; `AI_LETTER_MODEL` в `.env` задаёт свою. Если ключу она недоступна, письмо пишет обычная.
- Цены в `config.example.json` → `openai_prices`; новые цены сами добавляются в старый `config.json`. У `gemini-3.8-flash` указана цена с 01.01.2027.

Когда провайдер снова отключит модель: поправить `PROVIDERS`, `REPLACED`, `LETTER_UPGRADE`, цены и таблицы в `README.md` и `static/setup.js`.
