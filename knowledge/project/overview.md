---
type: Fact
title: Обзор проекта
description: "Job Search 89M — программа поиска работы в Германии для любого человека: мастер настройки по резюме, сбор вакансий вокруг города, оценка ИИ по профилю, доска откликов, письма и почта."
tags: [overview, job-search]
generated: { by: agent/claude-code, at: "2026-12-02T16:00:00Z" }
status: stable
---

Локальное веб-приложение на Python без фреймворков и внешних пакетов: `server.py` на `http.server`, порт 8765. Запуск — `docker compose up -d` или `python3 server.py` (см. README).

- Фронтенд: `static/` (index.html, app.js, setup.js — мастер, i18n.js — тексты RU/DE, style.css).
- Логика: пакет `app/`; ИИ — `app/llm.py` (OpenAI, Claude, Gemini).
- Данные пользователя: SQLite `data/jobs.db`, `profile/`, `lebenslauf/`, `config.json`, `.env`.
- Разделы UI: «Новые», «Инициатив», «Мои отклики» (канбан), «Напомнить», «Отсеянные», «Статистика»; кнопки «⚙ Настройки» (мастер) и «📬» (рассылки площадок).

# Related Concepts
- [Конвейер обработки вакансий](../architecture/pipeline.md): как обрабатываются вакансии
- [Конфигурация и секреты](../convention/config.md): где менять настройки
