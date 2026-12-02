---
type: Decision
title: "Код в git, личные данные вне репозитория"
description: "В репозитории только код, инструкции и база знаний; .env, config.json, profile/, lebenslauf/, data/ и bewerbungen/ каждого пользователя исключены через .gitignore и .dockerignore."
tags: [git, gitignore, secrets, privacy]
generated: { by: agent/claude-code, at: "2026-12-02T16:00:00Z" }
status: stable
---

- В репозитории: код (`app/`, `static/`, `server.py`), `config.example.json`, `.env.example`, примеры профилей `profile_example/`, Docker-файлы, `README.md`, `AGENTS.md`, `knowledge/`.
- Не в репозитории (`.gitignore`): `.env` (ключи), `config.json` (личные настройки), `profile/` (профиль и текст резюме), `lebenslauf/` (PDF резюме и приложения), `data/` (база SQLite), `bewerbungen/` (готовые отклики), `__pycache__/`.
- Те же папки исключены из Docker-образа (`.dockerignore`): в контейнер они попадают только через подключённую папку программы.
- Если вы выкладываете свою доработанную версию, проверьте `git status`: в нём не должно быть файлов из списка выше.
