# Q-Stat — проверка интеграции отчётов (Stage 19)

Обновлено: 2026-11-28. Статус: **OWNER-HOLD**. Самопроверка исполнителя; визуальная приёмка (WEB-U1) и независимое ревью не проводились.

## 1. Автоматические проверки

| Набор | Результат |
|---|---|
| Полный регрессионный набор Q-Stat (`pytest -m "not screenshots"`) | ✅ **532 passed**, 41 deselected (скриншоты); 4 мин 09 с |
| `tests/test_site_reports.py` (новый, сборка) | 19 тестов ✅ |
| `tests/e2e/test_site_reports_ui.py` (новый, Playwright) | 31 тест ✅ + 12 скриншотов |
| `tests/test_site.py`, `tests/e2e/test_site_ui.py` (Stage 18) | 26 + 53 ✅ (обновлены под страницу владельца) |
| `tests/test_waste.py`, `tests/test_waste_russia.py` | ✅ (проверки строк «Экосети» обновлены) |
| `check-site.cmd all` | local: 356 файлов, 0 ошибок, 0 предупреждений; production: 195 файлов, 0 ошибок, 0 предупреждений |
| Сканер секретов по новым и изменённым файлам | 0 находок |

В журнале полного прогона одна строка `Exception occurred during processing of request` от тестового HTTP-сервера — разрыв соединения, когда браузер уходит со страницы во время загрузки; на результаты не влияет, тест не падает.

## 2. Соответствие требованиям задания

| Требование | Проверка |
|---|---|
| Все разрешённые локальные отчёты доступны | `test_local_build_has_all_reports` (8 + CS2), `test_catalogue_to_every_report` (9 ссылок каталога → 200) |
| Переходы статья ↔ отчёт | `test_article_to_report_and_back` (блок 2026 → отчёт → «Историческая статья» → блок → методология), `test_report_back_links_to_articles` |
| Язык и тема сохраняются | `test_settings_shared_site_to_report_and_back` (главная EN + тёмная → каталог → отчёт EN + тёмная → переключение на RU → «← Q-Stat» → `/` RU тёмная → отчёт без `?lang` берёт сохранённый язык), `test_report_in_site` (авто-тема по системе) |
| Нет битых внутренних ссылок | `check.py` по всем страницам и копиям отчётов (относительные пути `../../assets`, `./data`) |
| Нет ошибок JavaScript и внешних запросов | `test_report_in_site` (8 отчётов × 3 варианта), `test_cs2_with_local_echarts`, Stage 18 `test_pages_clean` |
| Исторические URL | Stage 18 тесты + `/reports/cs2-tournament` → 301 → `/reports/cs2-tournament/` |
| Метаданные | `test_report_page_metadata` (8 отчётов: title, description, canonical, hreflang, OG, favicon, `dcterms.modified`, JSON-LD `Report`, описание без JS), `check.py` (все страницы) |
| Заблокированное не попадает в production | `test_production_blocked_reports`, `check.py` (данные отчётов, CS2, `/_owner/`, HTML-комментарии, индекс поиска, OG) |
| CS2 на локальной библиотеке | `test_cs2_local_build_offline_and_unchanged` (нет CDN и inline-скриптов, CSP, `data.js`/`app.js` байт в байт равны исходным), `test_cs2_with_local_echarts` (ECharts 6.1.0, 4 вкладки, фильтр, без ошибок и внешних запросов) |
| Нет секретов | `check.py` (сканер по сборкам), сканер по репозиторию |
| Обе сборки воспроизводимы | `test_both_builds_reproducible` (local и production, MANIFEST SHA-256) |

## 3. Интерфейс

| Проверка | Отчёты | Результат |
|---|---|---|
| Desktop 1440, RU, светлая | 8 | ✅ без ошибок; строка навигации; ссылка «Q» → главная |
| Mobile 390, EN, тёмная (touch) | 8 | ✅ без горизонтальной прокрутки; «← Q-Stat» → `/en/` |
| Tablet 768, RU, тёмная | 8 | ✅ |
| Авто-тема | 8 | ✅ следует системной схеме |
| Прямая ссылка + обновление (`?lang=en#methodology`) | waste, dtp, panoramas | ✅ язык и раздел сохраняются |
| Переход из каталога | 9 | ✅ |
| Переход из статьи и обратно | coronavirus (+ ручная проверка dtp EN во встроенном браузере) | ✅ |
| CS2: вкладки «Обзор», «Игроки», «Команды», «Team × Map», фильтр турнира, строка Q-Stat, старый адрес | CS2 | ✅; на 390 px — горизонтальная прокрутка (вёрстка отчёта от 1100 px, предупреждение в строке Q-Stat) |

Ручная проверка во встроенном браузере: `/en/dtp-russia/` → «Open the study» → отчёт ДТП на английском со строкой «← Q-Stat · Studies · Historical article: Accidents in Russia (2018) · Historical article: Open data (2018)»; CS2 по адресу без слеша → редирект, данные и графики, ошибок консоли нет.

## 4. Скриншоты

`_docs/screenshots/site19/`: каталог (desktop, mobile тёмная, tablet EN), блок 2026 в статье о выборах и отчёт voting2018 со строкой навигации, waste EN тёмная, wasteRussia «История» на телефоне, coronavirus на планшете в тёмной теме.
`data/derived/site/screenshots/` (вне Git): CS2 — обзор, «Team × Map», телефон; страница владельца с пятью изображениями. Причина: на них реальные названия команд, псевдонимы игроков и изображения с неподтверждёнными правами (WEB-B6, WEB-B4).

## 5. Объём сборок

| Сборка | Файлов | Байт | Отчёты |
|---|---|---|---|
| local | 356 | 14 634 171 (14,6 МБ) | 9 полных |
| production | 195 | 1 657 630 (1,7 МБ) | 0 полных; 9 × 2 информационные страницы |

## 6. Не проверено

- Apache, `.htaccess`, прокси BitNinja и FTPS на хостинге (тестовый поддомен, WEB-O1–O8, Stage 22).
- Браузеры кроме Chromium (Firefox, Safari, Edge) и экранные дикторы — QSTAT_REVIEW_PLAN R13.
- Независимое ревью расчётов (R5), в том числе CS2-R1…R4.
- Визуальная приёмка владельцем — QSTAT_REVIEW_PLAN §3.

**Статус: OWNER-HOLD.**
