---
type: Fact
title: Конфигурация и секреты
description: "Поиск настраивается мастером: config.json (город, источники, фильтры), profile/ (профиль и резюме), ключи — только в .env; ничего из этого не коммитить."
tags: [config, env, secrets, profile]
generated: { by: agent/claude-code, at: "2026-12-02T16:00:00Z" }
status: stable
---

- `config.json` — личный, не в репозитории. Создаётся из `config.example.json`; новые разделы примера `core.load_config()` дописывает сам. Там: `location`, `radius_km`, `geo` (земля, координаты, соседние города), включённые источники, `absender` (данные для писем), фильтры, `mail_alerts`, `setup_done`.
- `profile/profil.json` (и `profil_planb.json`) — направления, языки, предпочтения ([[decisions/profile-scoring]]); `profile/lebenslauf.txt` — текст резюме; `profile/wuensche.md` — пожелания своими словами.
- `.env` — `AI_PROVIDER`, `AI_MODEL`, ключ ИИ (`OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY`), `MAIL_ADDRESS`, `MAIL_APP_PASSWORD`, ключи Jooble, Adzuna, SerpAPI. Образец — `.env.example`.
- Служебное: `PORT`, `HOST`, `NO_SCHEDULER=1` (без автосбора), `CHROME_PATH`, `IN_DOCKER`.

# Related Concepts
- [Код в git, личные данные вне репозитория](../decisions/git-versioning.md): что не попадает в git
