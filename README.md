# Q-Stat Revival

Восстановление исторических Power BI-отчётов Q-Stat (q-stat.ru, 2018–2023) в виде статических интерактивных HTML-отчётов на открытых данных.

Исходный архив (каталоги `_common_info`, `coronavirus`, `dtp`, … в корне) **не входит в Git**: это приватный первоисточник. Публикация идёт по принципу allowlist (`.gitignore`, `_docs/SECURITY_AUDIT.md`).

## Отчёты
| Отчёт | Статус | Запуск |
|---|---|---|
| COVID-19: ретроспектива пандемии | MVP, ждёт приёмки | `start-report.cmd` → http://127.0.0.1:8848/reports/coronavirus/index.html |

## Быстрый старт (Windows)
```
start-report.cmd                                       # локальный просмотр
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m playwright install chromium
.venv\Scripts\python -m src.coronavirus.build          # воспроизводимая сборка данных
.venv\Scripts\python -m pytest                         # тесты
```

## Структура
- `src/common`, `src/coronavirus` — подготовка данных на Python 3.12, только стандартная библиотека.
- `web/` — статический HTML, Apache ECharts (вендорная копия), общие стили и компоненты.
- `tests/` — pytest и Playwright.
- `_docs/` — аудит, спецификации, отчёты о реализации и проверке, `ROADMAP.md`.

## Источники coronavirus
- JHU CSSE COVID-19 Data (CC BY 4.0);
- UN World Population Prospects 2024 (CC BY 3.0 IGO);
- Our World in Data — excess mortality (HMD, World Mortality Dataset; публикуются только производные показатели);
- WHO (только сверка);
- Natural Earth (public domain);
- Unicode CLDR.

Подробности — `_docs/CORONAVIRUS_DATA_SOURCES.md` и раздел «Данные и методология» отчёта.

История оригинальных отчётов: q-stat.ru и репозитории github.com/q-stat-ru (ссылки и метаданные, без импорта коммитов).
