# Architecture
* [Конвейер обработки вакансий](pipeline.md) - Сбор → фильтры/дедуп → префильтр ИИ → оценка score_job против резюме; запускается при старте и раз в сутки планировщиком.
* [Источники вакансий](sources.md) - Каждый источник — отдельный модуль app/source_*.py: BA Jobbörse, Adzuna, Arbeitnow, Bund, Google, Jooble, Karriere NRW, Interamt, e-mail алерты.
