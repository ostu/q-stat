# Stage 17 — диагностика сайта q-stat.ru

Инструменты аудита старого WordPress-сайта. Архив `data/q-stat.ru` читается как данные: PHP не исполняется, база не создаётся, в архив ничего не пишется. Выходные JSON/CSV очищены от секретов, e-mail, IP, идентификаторов Power BI и Google (сканер `src.common.secrets_scan` — 0 находок).

| Файл | Назначение |
|---|---|
| `wp_dump.py` | парсер mysqldump (INSERT → кортежи) без MySQL |
| `inventory.py` | → `archive_profile.json` (структура, версии, наличие секретов без значений), `content_registry.json` (20 материалов + форма), `media_inventory.json` (308 файлов uploads, класс прав) |
| `live_audit.py` | публичные GET/HEAD к q-stat.ru (≤ 1/с) → `live_audit.json`; `--rebuild` — офлайн из `data/derived/website/live/`; `--external` — GitHub и внешние ссылки |
| `url_map.py` | → `url_map.csv`, `url_map.json` (старый URL → новый, обработка, 301/410) |

Порядок: `inventory.py` → `live_audit.py --rebuild` (или онлайн) → `url_map.py`. Запуск: `.venv\Scripts\python.exe -I _diagnostics/website/<script>.py`.

Онлайн-режим `live_audit.py` **не запускать**, пока BitNinja блокирует IP (инцидент 2026-11-27, QSTAT_WEBSITE_AUDIT §4.5). Чувствительные пути (`/error_log`, конфигурации, дампы) скрипт больше не проверяет.
