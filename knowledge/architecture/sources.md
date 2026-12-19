---
type: Architecture
title: Источники вакансий
description: "Каждый источник — отдельный модуль app/source_*.py: BA Jobbörse, Adzuna, Arbeitnow, Bund, Google, Jooble, Karriere NRW, Interamt, сайты фирм (Personio), e-mail алерты."
tags: [sources, scraping, api]
generated: { by: agent/mcp, at: "2026-12-01T10:04:41Z" }
status: stable
---

Новый источник = новый файл `app/source_<name>.py` + подключение в `app/collect.py`.

# Related Concepts
- [Сайты фирм региона](../decisions/company-sites.md): самопоиск и свои ссылки
- [Региональные источники от города пользователя](../decisions/regional-sources.md): поиск по земле и радиусу; StepStone и др. только через рассылки
- [Вкладка «Инициатив»: инициативные отклики как строки jobs](../decisions/initiativ-tab.md): Инициативные отклики — особый «источник» source='initiativ', заполняется Claude вручную
- [Полный текст вакансий из писем по ссылке](../decisions/alert-fulltext.md): только открытые площадки; StepStone/Indeed/LinkedIn/XING не открываем
