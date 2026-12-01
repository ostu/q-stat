# Q-Stat Revival — Техническая архитектура статических HTML-отчётов

Версия 0.1, 2026-11-26. Статус: предложение (OWNER-HOLD). Код, репозиторий и окружение **не создавались**.
Цель: архитектура для coronavirus, которую можно переиспользовать в 7 следующих отчётах без преждевременного усложнения.

## 1. Принципы
1. **Статика без backend.** Отчёт — набор HTML, CSS, JS и JSON-файлов. Работает с любого статического хостинга и локально (`python -m http.server`).
2. **Данные готовятся заранее** Python-пайплайном и фиксируются в репозитории вместе с манифестом происхождения. Браузер не обращается к внешним API.
3. **Без сборщика и фреймворка на старте.** Нативные ES-модули и CSS custom properties. Сборщик вводится только при реальной необходимости — например, если суммарный JS превысит разумный размер или общих модулей станет больше 10.
4. **Общее выносится, когда используется дважды.** В coronavirus закладываются общие модули (`qstat-ui`, `qstat_data`), но в них попадает только то, что нужно coronavirus. Расширение — по мере появления второго отчёта (dtp).
5. **Тесты — часть пайплайна.** Расчёты покрыты pytest, интерфейс — Playwright. Сборка без зелёных тестов не публикуется.

## 2. Стек

| Слой | Выбор | Версия (на 2026-11-26) | Лицензия | Обоснование |
|---|---|---|---|---|
| Подготовка данных | Python 3.12 + pandas | pandas 3.1.1 | BSD-3 | Удобные операции unpivot, rolling и merge; объём данных мал (≈300 строк × 1 143 дня) |
| Форматы | CSV (вход), JSON (выход для браузера) | — | — | JSON читается без библиотек; Parquet не нужен при таком объёме |
| Визуализации | **Apache ECharts** | 6.1.0 (npm `latest`) — зафиксировать конкретную версию при старте Stage 2 | Apache-2.0 | Требование владельца; карты, heatmap, темы и dataZoom встроены |
| Интерфейс | HTML5, CSS (custom properties, grid), vanilla JS (ES modules) | — | — | Нет зависимостей и сборки |
| Карты | **Natural Earth Admin-0** → упрощённый GeoJSON | 5.1.2 (последний релиз репозитория `nvkelso/natural-earth-vector`) | **Public domain** (LICENSE.md репозитория) | Без токенов; свободная лицензия |
| Тесты расчётов | pytest | — | MIT | Инварианты из METRIC_SPEC §10 |
| Тесты интерфейса | Playwright for Python | 1.65.2 | Apache-2.0 | Один язык (Python) для всего тулчейна; кросс-браузерность (Chromium, Firefox, WebKit) |
| Качество кода | ruff (линтер) | — | MIT | Один быстрый инструмент |
| Окружение | **одно общее** `.venv` в корне нового репозитория `q-stat` (`python -m venv` или `uv`) | — | — | Разрешено владельцем; на Stage 1 не понадобилось — диагностика написана на стандартной библиотеке |

ECharts подключается **вендорной копией** (`vendor/echarts-6.x.min.js`), а не из CDN: офлайн-работа, неизменность, отсутствие внешних запросов.

## 3. Структура будущего репозитория `ostu/q-stat` (предложение)

```
q-stat/
├─ README.md                    # история Q-Stat, навигация, ссылки на q-stat.ru и q-stat-ru (метаданные)
├─ LICENSE                      # код (решение владельца)
├─ pyproject.toml               # одно окружение: pandas, pytest, playwright, ruff
├─ publish_manifest.yml         # allowlist публикуемых путей (SECURITY_AUDIT §5)
├─ _docs/                       # аудит, спецификации, решения
├─ common/
│  ├─ qstat_data/               # Python: загрузка с фиксацией версий, манифест, валидация схем, форматирование
│  │  ├─ provenance.py          # SHA-256, URL, коммит, лицензия → manifest.json
│  │  ├─ population.py          # UN WPP: выборка, суммирование по ISO3-составу единицы
│  │  └─ schema.py              # проверка JSON-выходов (без лишних полей)
│  ├─ qstat-ui/                 # JS/CSS общий интерфейс
│  │  ├─ tokens.css             # цвета, типографика, отступы (light/dark)
│  │  ├─ layout.css             # оболочка: шапка, вкладки, баннер периода, подвал
│  │  ├─ i18n.js                # загрузка словарей, переключение ru/en, Intl-форматирование
│  │  ├─ theme.js               # светлая/тёмная/системная тема + регистрация тем ECharts
│  │  ├─ state.js               # состояние в URL (query string)
│  │  ├─ chart.js               # фабрика ECharts: тема, responsive resize, aria, «таблица данных»
│  │  └─ components/            # period-banner, kpi-card, country-picker, week-slider, data-table
│  └─ geo/
│     └─ world_admin0.geo.json  # упрощённый Natural Earth (+ SOURCE.md)
├─ reports/
│  └─ coronavirus/
│     ├─ pipeline/              # build.py: raw → prepared; metrics.py; quality.py
│     ├─ data/
│     │  ├─ raw/                # снимки источников P4 (JHU CSV, UN WPP-выборка, OWID excess, WHO) + SOURCE.md
│     │  └─ prepared/           # JSON для страниц + manifest.json
│     ├─ site/                  # index.html, sections/*.js, i18n/{ru,en}.json
│     └─ tests/
│        ├─ test_metrics.py     # инварианты METRIC_SPEC §10
│        └─ e2e/                # Playwright-сценарии
├─ vendor/echarts/              # фиксированная сборка ECharts + LICENSE/NOTICE
└─ .github/workflows/           # (позже) тесты + сканер секретов + публикация на GitHub Pages
```
Исходный архив `C:\dev\q-stat` в репозиторий не входит. Сырые данные копируются в `data/raw/` только из открытых источников (класс P4) — через загрузку по зафиксированным URL и коммитам, а не из архива.

## 4. Поток данных (coronavirus)

```
JHU (коммит 4360e50) ─┐
UN WPP 2024 ──────────┼─► pipeline/build.py ─► units.json, weekly.json, global_weekly.json,
OWID excess (SHA) ────┤        │                countries/<ISO3>.json (дневные, лениво),
WHO (SHA, только тест)┘        │                excess.json, recovered_history.json, quality.json,
                               │                manifest.json (версии, SHA-256, лицензии, дата сборки)
                               └─► tests/test_metrics.py (инварианты, контрольные суммы, сверка с WHO)
```
Бюджет размера (оценка, [гипотеза]):
- `weekly.json`: ≈ 200 единиц × 164 недели × 4 показателя ≈ 0.6–1 МБ, ≈ 150–250 КБ в gzip;
- дневные ряды — отдельный файл на страну, загружается по требованию, ≈ 20–40 КБ каждый;
- GeoJSON мира (1:50m, упрощённый) — цель ≤ 600 КБ.

Формат JSON — колоночный (`{"dates": [...], "units": {...: {"new_deaths": [...]}}}`), чтобы не повторять ключи.

## 5. Карты
- Основа — **Natural Earth Admin-0 Countries 1:50m** (баланс детализации и размера; 1:110m теряет малые государства).
- Соответствие единицам JHU — по ISO3:
  - Natural Earth использует поля `ISO_A3` и `ADM0_A3`; для Франции, Норвегии и Косово нужны `ADM0_A3` или ручной маппинг [гипотеза: известная особенность NE; проверить при реализации];
  - составные единицы JHU (France с территориями, UK, Netherlands, Denmark, New Zealand, China с HK и Macau) окрашиваются одинаково по всем входящим полигонам.
- Упрощение геометрии — однократно в пайплайне (Python: shapely/topojson или внешний mapshaper — выбрать на Stage 2). Результат и параметры фиксируются в `common/geo/SOURCE.md`.
- **Спорные территории**: стандартные файлы NE 1:50m отражают границы де-факто. Варианты «точки зрения» конкретных стран в NE 5.x существуют **только в 1:10m** (`ne_10m_admin_0_countries_<iso>.geojson`, около 30 вариантов) [факт: содержимое репозитория]. Использовать ли такой вариант (с упрощением до нужного размера) — **решение владельца**. В методологии — нейтральная оговорка о том, что изображение границ не выражает позиции.
- Регистрация в ECharts: `echarts.registerMap('world', geojson)`, проекция — Equal Earth или Natural Earth (ECharts 6 поддерживает пользовательскую проекцию — [проверить] на прототипе).

## 6. Интерфейс: требования и реализация

| Требование | Реализация |
|---|---|
| Русский и английский | `i18n/{ru,en}.json` на отчёт + общий словарь `qstat-ui`; все подписи графиков из словарей; числа и даты через `Intl.NumberFormat` и `Intl.DateTimeFormat`; язык в URL (`?lang=en`); `<html lang>` переключается |
| Светлая и тёмная темы | токены в `tokens.css` (`:root` и `[data-theme=dark]`, `prefers-color-scheme`); две темы ECharts, сгенерированные из тех же токенов; переключатель «система/светлая/тёмная» хранится в `localStorage` (только как удобство) |
| Адаптивность | CSS grid; брейкпоинты 360 / 768 / 1200 px; графики — `ResizeObserver` → `chart.resize()`; таблицы на мобильном становятся карточками; тепловая карта прокручивается внутри своего блока |
| Единый стиль Q-Stat | `qstat-ui/tokens.css` + компоненты оболочки; логотип и цвета — по решению владельца (исторический логотип `cropped-q-logo` на q-stat.ru — проверить права и наличие исходника) |
| Интерактивность | tooltip, dataZoom, brush, легенды-переключатели, синхронизация через общий `state.js` (событие → URL → перерисовка) |
| Явный период | компонент `period-banner` в шапке; период и дата в каждом tooltip и KPI |
| Документированная методология | раздел «Данные и методология» генерируется из тех же словарей и `manifest.json` (версии и лицензии не дублируются вручную) |
| Доступность | aria-label у графиков, кнопка «таблица данных» под каждым графиком, видимый фокус, контраст WCAG AA |

## 7. Тестирование

| Уровень | Инструмент | Что проверяется |
|---|---|---|
| Unit и инварианты | pytest | METRIC_SPEC §10: сумма дневных = итог; недели = дни; контрольные итоги JHU; null-семантика recovered; агрегирование провинций; население > 0; CFR-пороги |
| Сверка источников | pytest | JHU и WHO, глобальные смерти — в пределах ±2 % на контрольных датах |
| Схема данных | pytest + `schema.py` | Нет лишних полей и строк, похожих на секреты; размеры файлов в бюджете |
| Интерфейс (e2e) | Playwright (Chromium; Firefox и WebKit — в CI) | Загрузка без ошибок в консоли; **ни одного запроса за пределы origin**; переключение ru/en меняет все подписи; переключение темы; ширины 360/768/1280 без горизонтальной прокрутки; фильтры меняют URL и графики; сценарии U1–U7 из REPORT_DESIGN |
| Визуальная регрессия | Playwright screenshots | Базовые скриншоты ключевых экранов в обеих темах (порог различий); обновляются осознанно |
| Безопасность | сканер секретов (pre-commit + CI) | SECURITY_AUDIT §5.3 |

## 8. Переиспользование в следующих отчётах

| Компонент | coronavirus | dtp, wasteRussia (РФ) | hs-duels, Panoramas | voting2018, long-term, waste (Приморье) |
|---|---|---|---|---|
| `qstat-ui` оболочка, темы, i18n, state | ✔ | ✔ | ✔ | ✔ |
| `qstat_data.provenance` | ✔ | ✔ | ✔ | ✔ |
| `qstat_data.population` (UN WPP) | ✔ | — (Росстат, `_common_info`) | — | — |
| `common/geo/world` | ✔ | — | — | — |
| `common/geo/russia_regions` | — | ✔ (из `_common_info` после восстановления id) | — | — |
| Карта точек | — | — | — | ✔ (адреса УИК, объекты) |

Не делается заранее: общий движок «конфигурируемых дашбордов», плагинная система, SPA-роутер, серверный рендеринг.

## 9. Хостинг и публикация
- Предложение: **GitHub Pages** из `ostu/q-stat` (каталог `site/` каждого отчёта или общая сборка `dist/`). q-stat.ru не меняется; ссылку с q-stat.ru владелец может добавить сам позже.
- Публикация — только через `publish_manifest.yml` и зелёные тесты (SECURITY_AUDIT §5).
- Push и создание репозитория — только после решения владельца.

## 10. Окружение
- Stage 1 выполнен **без окружения**: стандартная библиотека Python 3.12 (`_diagnostics/coronavirus/*.py`).
- Для Stage 2 нужно одно общее окружение (разрешено): pandas, pytest, playwright (+ браузеры Playwright ≈ 0.5–1 ГБ на диске), ruff; при необходимости shapely для упрощения геометрии. Создаётся в корне нового репозитория, **не** в `C:\dev\q-stat`.

## 11. Решения Stage 2 (фактическая реализация, 2026-11-26)

> Этот раздел имеет приоритет над §2–§10 там, где они расходятся.

### 11.1 Структура (утверждена владельцем на Stage 2, с небольшими дополнениями)
```
q-stat/                        (локальный Git; исторические каталоги исключены .gitignore-allowlist)
├─ src/common/                 общая обработка: provenance (SHA-256 lock), population (UN WPP, M49),
│                              geo + worldmap (Natural Earth), jsonio, secrets_scan
├─ src/coronavirus/            пайплайн отчёта: sources(.lock.json), jhu, metrics, peaks, excess, quality, build
├─ web/assets/                 css/qstat.css (токены, темы), vendor/echarts, geo/world-ne50m.json
├─ web/components/             core.js, widgets.js, theme-boot.js — переиспользуемые компоненты интерфейса
├─ web/reports/coronavirus/    index.html, app.js, sections/, i18n/, data/
├─ web/index.html              список отчётов
├─ tests/                      unit (pytest) + e2e (Playwright)
├─ tools/                      вендоринг ECharts
├─ _docs/, _diagnostics/       документация и диагностика
└─ start-report.cmd            локальный запуск (127.0.0.1:8848)
```
Дополнения к предложению владельца:
- `tools/` — однократные служебные скрипты;
- `web/index.html` — точка входа для будущих отчётов;
- `src/` — Python-пакет; запуск `python -m src.coronavirus.build` из корня.

### 11.2 Стек — что изменилось
- **Без pandas**: пайплайн на стандартной библиотеке Python 3.12. Данных мало, зависимостей меньше; при росте объёма (dtp: 103 МБ CSV) вопрос можно пересмотреть.
- **Одно общее окружение** `.venv` в корне: только pytest 9.2.0 и Playwright 1.65.2 (+ Chromium). Требования — `requirements-dev.txt`.
- **ECharts 6.1.0** — вендорная копия, проверенная по SHA-512 из реестра npm (`tools/vendor_echarts.py`).
- **Без сборщика и фреймворка**: ES-модули, CSS custom properties. CSP `default-src 'self'`, без inline-скриптов.
- **Natural Earth 1:50m**, упрощение собственным кодом (Douglas–Peucker, `src/common/geo.py`) без shapely и mapshaper.

### 11.3 Данные для браузера
- Колоночный JSON, недельная гранулярность:
  - `meta` — период, недели, источники, параметры, KPI;
  - `units` — единицы, население, флаги, пики;
  - `weekly` — 6 рядов на единицу + CFR с лагом;
  - `global` — мир, регионы, CFR, покрытие recovered;
  - `excess` — только производные показатели;
  - `quality` — корректировки, ревизии, WHO, устойчивость пиков;
  - `manifest` — SHA-256 выходных файлов.
- Итого около 1,5 МБ данных + 0,54 МБ карта.
- Сырые источники: кэш `data/raw/` вне Git, проверка по `sources.lock.json`. Публикуются только производные наборы.

### 11.4 Компоненты для следующих отчётов
| Компонент | Где | Переиспользование |
|---|---|---|
| Фиксация источников + SHA-256 lock | `src/common/provenance.py` | все отчёты |
| UN WPP + регионы M49 | `src/common/population.py` | отчёты по странам мира |
| Упрощение геометрии, карта мира | `src/common/geo.py`, `worldmap.py` | `geo.py` пригодится для TopoJSON регионов РФ (dtp, wasteRussia) |
| Сканер секретов | `src/common/secrets_scan.py` | все отчёты, будущий CI |
| Компактный JSON | `src/common/jsonio.py` | все отчёты |
| Оболочка, i18n, URL-состояние, темы, ChartHost, виджеты | `web/components/*.js`, `web/assets/css/qstat.css` | все отчёты |
| Специфичное для coronavirus | `src/coronavirus/*`, `web/reports/coronavirus/*` | — |

Не делалось сознательно: универсальный движок дашбордов, плагины, SPA-роутер, серверный рендеринг.

### 11.5 Запуск и тесты
- `start-report.cmd` → http://127.0.0.1:8848/reports/coronavirus/index.html
- `.venv\Scripts\python -m src.coronavirus.build` — пересборка данных
- `.venv\Scripts\python -m pytest` — 51 тест (unit + Playwright), около 40 с

## 12. Решения Stage 4 — dtp (2026-11-26)

> Дополняет §11. Подробности — DTP_IMPLEMENTATION_REPORT.

### 12.1 Новое в структуре
```
src/common/reference/          версионные справочники (regions_ru_v2026-11.csv); исторический _common_info не меняется
src/dtp/                       load_cards (возобновляемый загрузчик API), sources(.lock.json), regions, mvd, cards,
                               privacy, build, report_stats
web/components/geo-laea.js     равновеликая проекция LAEA для ECharts (forward / inverse / echartsProjection)
web/assets/geo/                ru-regions-ne10m.json (85 субъектов, Natural Earth, public domain)
web/reports/dtp/               index.html, app.js, sections/ (6 разделов + card.js), i18n/, data/
tests/test_dtp.py, tests/e2e/test_dtp_ui.py, tests/e2e/conftest.py (общие фикстуры Playwright)
data/raw/dtp/kartdtp/          кэш карточек вне Git: <reg>/<YYYY-MM>.json.gz, state.json, log.jsonl
```

### 12.2 Компоненты, пригодные для следующих отчётов
| Компонент | Где | Для чего |
|---|---|---|
| Возобновляемый загрузчик «ячейка × период» со статусами (`ok / empty_confirmed / incomplete / unconfirmed / invalid / access_denied`), лимитом частоты и SHA-256 | `src/dtp/load_cards.py` (шаблон) | любые API с постраничной выгрузкой |
| Справочник субъектов РФ (коды ГИБДД, ОКАТО, ISO, ФО, сопоставимая единица) | `src/common/reference/regions_ru_v2026-11.csv`, `src/dtp/regions.py` | wasteRussia и другие отчёты по РФ |
| Геометрия субъектов РФ + LAEA | `web/assets/geo/ru-regions-ne10m.json`, `web/components/geo-laea.js` | карты РФ без искажения площадей |
| Контроль раскрытия (порог K, вторичное скрытие в таблицах и сетке, верификатор) | `src/dtp/privacy.py` | любые данные о людях или событиях |
| Генерация числового блока отчёта о проверке | `src/dtp/report_stats.py` (шаблон) | документация следующих отчётов |
| Общие фикстуры Playwright (сервер, браузер) | `tests/e2e/conftest.py` | UI-тесты всех отчётов |

### 12.3 Данные для браузера (dtp)
- `meta`, `official` (МВД по единицам, в сопоставимой географии и итоги), `national` (защищённые таблицы по годам), `regional` (защищённые профили за период), `grid` (индексы ячеек 5 км и счётчики ≥ 10), `quality` (полнота, сверка, координаты, аномалии), `manifest` (SHA-256 каждого файла).
- Объём около 1 МБ JSON + 0,4 МБ геометрия. Сырые карточки в браузер и Git не попадают.

### 12.4 Запуск
- `start-report.cmd 8848 dtp` → http://127.0.0.1:8848/reports/dtp/index.html (без аргумента — coronavirus; `index` — список отчётов).
- `python -m src.dtp.load_cards --all` (то же для возобновления) → `python -m src.dtp.build` → `python -m src.dtp.report_stats` → `python -m pytest`.

## 13. Решения Stage 6 — hs-duels (2026-11-26)

> Дополняет §11–12. Подробности — HS_DUELS_IMPLEMENTATION_REPORT.

### 13.1 Новое в структуре
```
src/common/xlsx.py             чтение .xlsx стандартной библиотекой (значения, общие и встроенные строки)
src/hs_duels/                  codes (грамматика кода колоды, классификация дефектов), data (загрузка снимка, SHA-256 lock,
                               автор по сохранённому срезу PBIT, состояния записей и наборы метрик, сверка S1 ↔ S2),
                               metrics (Wilson, бутстреп, модель забега), build, sources.lock.json (без URL и ID документов)
web/reports/hs-duels/          index.html, app.js, sections/ (6 разделов + common.js, model.js), i18n/, data/
tests/test_hs_duels.py, tests/e2e/test_hs_duels_ui.py
data/raw/hs-duels/snapshot_2026-11-26/   снимок S2 (Google xlsx) + PBIX + извлечённый кэш S1 (вне Git)
data/private/hs-duels/         таблица псевдонимов (вне Git; пайплайну не нужна)
data/tools/pbixray/            pbixray для разового извлечения S1 (`pip --target`, вне .venv)
```

### 13.2 Компоненты, пригодные для следующих отчётов
| Компонент | Где | Для чего |
|---|---|---|
| Чтение xlsx без зависимостей | `src/common/xlsx.py` | любые таблицы-первоисточники в xlsx (waste, wasteRussia, Panoramas) |
| Состояния записей + наборы метрик | `src/hs_duels/data.py:classify` (шаблон) | данные ручного сбора: «не исправлять, а классифицировать», у каждой метрики свой допустимый набор |
| Forest plot с порогами выборки | `web/reports/hs-duels/sections/common.js:forest` | сравнение категорий с ДИ и правилом «n < порога — не показывать» |
| Wilson и бутстреп с фиксированным зерном | `src/hs_duels/metrics.py` | доли и средние с неопределённостью |
| Одна модель в Python и JS с тестом равенства | `metrics.run_model` / `sections/model.js` | интерактивные калькуляторы, проверяемые на стороне пайплайна |
| Сканер никнеймов по локальному списку | `tests/test_hs_duels.py` | любые данные с персональными идентификаторами: список живёт только локально |

### 13.3 Данные для браузера (hs-duels)
- `meta` — период, пороги, воронка отбора, сущности и справочники RU/EN, патчи, забеги по месяцам, SHA-256 входов.
- `stats` — все метрики разделов 1–4: «все патчи» и каждый патч.
- `patches` — таблица патчей и доступность героев.
- `economy`, `quality` — состояния, коды, воспроизведение S1, сверка S1 ↔ S2.
- `manifest`.
- Около 110 КБ JSON. Строк забегов, идентификаторов и точных дат забегов нет.

### 13.4 Запуск
- `start-report.cmd 8848 hs-duels` → http://127.0.0.1:8848/reports/hs-duels/index.html
- `.venv\Scripts\python -m src.hs_duels.build` — пересборка (нужен локальный снимок)

## 14. Решения Stage 8 — long-term (2026-11-26)

> Дополняет §11–13. Подробности — LONG_TERM_CONSTRUCTIONS_IMPLEMENTATION_REPORT.

### 14.1 Новое в структуре
```
src/long_term/                 cohort (31 дом, ID, интервалы дат), journal_rows → evidence_v2026-11.csv (журнал доказательств),
                               manual_checks_v2026-11.csv, build (правила статусов, метрики), basemap (OSM → GeoJSON), report_stats
web/assets/geo/vladivostok-osm.json   локальная подложка: береговая линия, дороги, подписи (© участники OSM, ODbL)
web/reports/long-term/         index.html, app.js, ltc.css, sections/ (5 разделов + card.js), i18n/, data/
tests/test_long_term.py, tests/e2e/test_long_term_ui.py
data/raw/long_term/osm/        разовая выгрузка Overpass вне Git (SHA-256 закреплён)
```

### 14.2 Компоненты, пригодные для следующих отчётов
| Компонент | Где | Для чего |
|---|---|---|
| Журнал доказательств: один факт — одна строка; дата события, публикации и проверки; тип источника; уверенность сопоставления. Правила вывода статуса с тестом воспроизводимости | `src/long_term/journal_rows.py`, `build.derive_status` | Любые ретроспективы «что стало с объектами» (voting2018, waste) |
| Даты с точностью (интервалы месяц / квартал / год) | `src/long_term/cohort.parse_fuzzy` | Исторические данные с неточными датами |
| Локальная подложка города из одной выгрузки OSM (линии на компоненте `geo` с `boundingCoords`, без тайлов) | `src/long_term/basemap.py`, `sections/map.js` | Городские карты Приморья (voting2018, waste) |
| Временная диаграмма событий без вымышленных дат (custom series) | `web/reports/long-term/sections/timeline.js` | Хронологии объектов |

### 14.3 Запуск
- `start-report.cmd 8848 long-term` → http://127.0.0.1:8848/reports/long-term/index.html
- `python -m src.long_term.journal_rows` → `python -m src.long_term.build` → `python -m src.long_term.report_stats` → `python -m pytest`

## 15. Решения Stage 10a — panoramas (2026-11-27)

> Дополняет §11–14. Подробности — PANORAMAS_IMPLEMENTATION_REPORT и PANORAMAS_EXPORT_GUIDE.

### 15.1 Новое в структуре
```
src/panoramas/                 history (чтение data.csv только на чтение + snapshots_new.csv, интервалы, округление, серии),
                               build (→ data/{meta,history,manifest}.json), export_catalog (Stage 10b, запускает владелец)
src/panoramas/snapshots_new.csv   новые фактические снимки счётчиков от владельца (сейчас только заголовок)
web/reports/panoramas/         index.html, app.js, pan.css, sections/ (4 раздела + common.js), i18n/, data/
tests/test_panoramas.py, tests/e2e/test_panoramas_ui.py
data/private/panoramas/        OAuth-клиент владельца и (по ключу) токен — вне Git
data/raw/panoramas/catalog/    photos.jsonl, state.json, catalog_<дата>.csv — сырая выгрузка каталога вне Git
```
`.gitignore` дополнительно исключает `client_secret*.json` и `**/token.json` в любом каталоге.

### 15.2 Компоненты, пригодные для следующих отчётов
| Компонент | Где | Для чего |
|---|---|---|
| Аналитика только по наблюдениям: интервалы между снимками (изменение, длина, средний прирост за интервал), длинные перерывы, отрицательные изменения, годовые значения только при снимках у обеих границ; без интерполяции и без значений после последнего снимка | `src/panoramas/history.py` (`intervals`, `yearly`, `value_near`) | Любые ручные ряды накопленных счётчиков |
| Определение режима округления по хвосту кратных значений и погрешность среднего за интервал | `history.precision_regime`, `_mark_precision` | Источники, которые начали округлять значения |
| Прозрачное выявление «серий» по скачкам накопленного счётчика с датировкой скобкой наблюдений; сравнение «до / после» только при сопоставимых окнах | `history.detect_series`, `views_around` | Публикации, кампании, выпуски — без внешних меток событий |
| Версионный файл новых фактических наблюдений с запретом дублей дат | `snapshots_new.csv`, `history.load` | Продолжение исторических рядов владельцем |
| Локальная выгрузка из Google API от имени владельца: OAuth installed-app + PKCE + loopback, токен в памяти, постраничная выгрузка с возобновлением (`state.json`), повторы 429/5xx, обновление при 401, остановка при 403; HTTP подменяется в тестах | `src/panoramas/export_catalog.py` | Другие личные выгрузки владельца без передачи секретов ассистенту |
| Интервальный график (отрезок на всю длину интервала, custom series `encode: {x: [0, 1], y: 2}`), ось времени с делениями по годам | `web/reports/panoramas/sections/views.js`, `common.timeAxis` | Разреженные ряды с неравными интервалами |

**Расширение под Stage 10b:** разделы каталога добавляются в `SECTIONS`/`ORDER` в `app.js` при `meta.catalog === true` (появление `data/catalog.json`); исторические разделы от каталога не зависят.

### 15.3 Запуск
- `start-report.cmd 8848 panoramas` → http://127.0.0.1:8848/reports/panoramas/index.html
- `python -m src.panoramas.build` → `python -m pytest`
- Stage 10b (владелец): `python -m src.panoramas.export_catalog --client-secret data\private\panoramas\client_secret.json`

## 16. Решения Stage 10b — каталог panoramas (2026-11-27)

> Дополняет §15. Подробности — PANORAMAS_EXTENDED_IMPLEMENTATION_REPORT.

### 16.1 Новое в структуре
```
src/panoramas/catalog.py         загрузка каталога, офлайн-привязка к стране/региону (Natural Earth), профиль аудита
src/panoramas/catalog_build.py   города (GeoNames + NE RU-названия), сетка, агрегаты → web/reports/panoramas/data/catalog.json;
                                 локальные файлы владельца → data/private/panoramas/ (выборка статусов, кандидаты ссылок)
src/panoramas/i18n_catalog.py    тексты RU/EN разделов каталога (слияние в i18n/*.json)
web/reports/panoramas/sections/  geography, popularity, generations, statuses (новые вкладки);
                                 ovcatalog, pubcatalog, mecatalog (блоки каталога в существующих разделах); catcommon
data/raw/geo/geonames/, data/raw/geo/ne_populated/   справочники (вне Git, SHA-256 закреплены в catalog_build)
```
Разделы каталога включаются только при `meta.catalog === true`. Без `catalog.json` отчёт работает как в Stage 10a.

### 16.2 Компоненты, пригодные для следующих отчётов
| Компонент | Где | Для чего |
|---|---|---|
| Офлайн-привязка точек к стране и региону (точка в полигоне с сеткой 1°, береговой резерв ≤ 30 км с пометкой) | `catalog.PolyIndex`, `geo_assign` | Любые точечные данные без геокодирования (voting2018, waste) |
| Населённый пункт по GeoNames: та же страна и тот же регион (через `gn_id`), радиус по населению, «крупнейший в радиусе», RU-названия из NE или по транслитерации | `catalog_build.Cities` | Городская агрегация без внешних сервисов |
| Иерархическая сетка 1 → 5 → 25 км с подавлением n < K и более грубым стартом в чувствительном регионе | `catalog_build.grid` | Карты плотности без раскрытия точек |
| Раздельные наборы агрегатов «география» и «время» + тест, что в одном нет признаков другого | `catalog.json`, `tests/test_panoramas_catalog.py` | Данные о перемещениях людей |
| Описательная концентрация: квантили по ближайшему рангу, Парето, кривая Лоренца, Джини, топ-доли | `catalog_build.quantiles/concentration/lorenz/log_bins` | Распределения с тяжёлым хвостом |

### 16.3 Запуск
- `python -m src.panoramas.catalog_build` → `python -m src.panoramas.build` → `python -m pytest`
- `start-report.cmd 8848 panoramas` → http://127.0.0.1:8848/reports/panoramas/index.html

## 17. Решения Stage 12 — voting2018 (2026-11-27)

> Подробности — VOTING2018_IMPLEMENTATION_REPORT.

### 17.1 Новое в структуре
```
src/common/xls.py              чтение BIFF8 .xls (стандартная библиотека; вынесено из диагностики hs-duels)
src/voting2018/                protocols (разбор протоколов, контрольные соотношения), build (атрибуция ТИК, сопоставление дней,
                               метрики, статистика, чувствительность → data/*.json), i18n (RU/EN), tik_reference.csv
web/reports/voting2018/        index.html, app.js, v18.css, sections/ (6 разделов + common.js), i18n/, data/{meta,uik,stats,manifest}.json
tests/test_voting2018.py, tests/e2e/test_voting2018_ui.py
```
Карты: контур края из `web/assets/geo/ru-regions-ne10m.json` (Natural Earth) и подложка Владивостока `vladivostok-osm.json` (из long-term). Тайлов и ключей нет.

### 17.2 Компоненты, пригодные для следующих отчётов
| Компонент | Где | Для чего |
|---|---|---|
| Разбор протоколов по тексту строк + контрольные соотношения 67-ФЗ | `src/voting2018/protocols.py` | Другие выборы в формате «Сводная таблица» |
| Сопоставление объектов между срезами по составному ключу (территория, номер) с допуском и категориями «сопоставлен / неопределённо / новый / отсутствует / отменён» | `build.correspond` | Любые панельные сравнения участков, объектов, точек |
| Три явных знаменателя и «только отношения сумм» (тест: итог ≠ среднее процентов) | `build.summary`, `sections/common.js` | Любые доли |
| Гистограммы с двумя весами в браузере по построчным данным | `sections/common.js` (`hist`, `filterRows`) | Распределения с фильтрами без пересборки |
| Модели-ориентиры с фиксированным зерном (биномиальная, размытая, внутри группы) | `build.integer_pct` | Проверки «круглых» значений |
| Робастный z внутри группы | `build.robust_z` | Поиск необычных объектов с учётом неоднородности |
| Анализ чувствительности к критериям отбора с пересчётом знаменателей и видимым официальным итогом | `build.sensitivity`, `sections/statistics.js` | Любая «фильтрация выбросов» |

### 17.3 Запуск
- `python -m src.voting2018.build` → `python -m pytest`
- `start-report.cmd 8848 voting2018` → http://127.0.0.1:8848/reports/voting2018/index.html

## 18. Решения Stage 14 — waste (2026-11-27)

> Подробности — WASTE_IMPLEMENTATION_REPORT.

### 18.1 Новое в структуре
```
src/waste/                     pdf (текстовый слой PDF: FlateDecode + ToUnicode), scheme (таблицы 3.2, 4.1, 4.5, 6.3, 8.1),
                               rpn_fetch (загрузка 7 файлов 2-ТП, lock), rpn (раскладки 2019/2020+, тождество баланса),
                               build (→ data/*.json), i18n (RU/EN), rpn_lock.json
data/raw/waste/rpn/            исходные xlsx 2-ТП (вне Git; SHA-256 в rpn_lock.json)
web/reports/waste/             index.html, app.js, ws.css, sections/ (7 разделов + common.js), i18n/, data/{meta,historical,modern,manifest}.json
tests/test_waste.py, tests/e2e/test_waste_ui.py
```
Карта: контур края `RU-PRI` из `web/assets/geo/ru-regions-ne10m.json` (Natural Earth), без подложек и ключей.

### 18.2 Компоненты, пригодные для следующих отчётов
| Компонент | Где | Для чего |
|---|---|---|
| Извлечение текста PDF стандартной библиотекой | `src/waste/pdf.py` | Официальные документы без внешних зависимостей |
| Последовательный разбор таблиц по печатным номерам строк (переносы через страницы, разрывы цифр) | `scheme.table_4_1`, `table_6_3` | Длинные таблицы в PDF |
| Загрузка с закреплением хешей и отказом при изменении файла | `rpn_fetch.py` | Любые повторяемые загрузки ограниченного набора файлов |
| Сопоставление столбцов по номеру графы + проверка текста заголовка | `rpn.CHECK` | Ведомственные формы, меняющиеся по годам |
| Таблица сопоставимости (статус + пояснение RU/EN) | `build.COMPARABILITY`, `sections/methodology.js` | Сравнение исторических и современных рядов без склейки |
| Строка «Период · Источник · Единица · Категория» у каждой визуализации | `sections/common.js` (`metaLine`) + тест | Обязательная подпись графиков |

### 18.3 Запуск
- `python -m src.waste.rpn_fetch` (однократно) → `python -m src.waste.build` → `python -m pytest`
- `start-report.cmd 8848 waste` → http://127.0.0.1:8848/reports/waste/index.html

## 19. Решения Stage 16 — wasteRussia и общий слой Росприроднадзора (2026-11-27)

> Подробности — WASTERUSSIA_IMPLEMENTATION_REPORT.

### 19.1 Новое в структуре
```
src/common/rpn/                общий слой 2-ТП (отходы): registry (единый lock 21 файла, SHA-256, регистрация файлов прежних этапов
                               без копий), fetch (только отсутствующие файлы), forms (раскладки 18/29 граф, показатели, версии формы,
                               тождество баланса), subjects (unit_id + словарь вариантов названий), parse (разделы I, II, ФККО),
                               checks (итог = сумма, тождества, разрывы, покрытие), lock.json
src/wasteRussia/               osm_fetch (один запрос Overpass + osm_lock.json), population (импорт и проверка численности),
                               build (→ data/*.json), i18n (RU/EN)
data/raw/rpn/{section2,fkko}/  сырые файлы 2-ТП (вне Git); раздел I — в data/raw/waste/rpn/ (Stage 14)
data/raw/osm/                  снимок OSM (вне Git)
web/reports/wasteRussia/       index.html, app.js, wr.css, sections/ (9 разделов + common.js), i18n/, data/{meta,s1,s2,fkko,osm,percapita,manifest}.json
tests/test_waste_russia.py, tests/e2e/test_waste_russia_ui.py
```
Карты: `ru-regions-ne10m.json` (85 субъектов, Natural Earth) + `geo-laea.js`; точки OSM — scatter на geo с атрибуцией ODbL.

### 19.2 Компоненты, пригодные для следующих отчётов
| Компонент | Где | Для чего |
|---|---|---|
| Единый lock с регистрацией существующих файлов | `src/common/rpn/registry.py` | Повторное использование загрузок без копий |
| Разбор ведомственных форм по номерам граф с проверкой заголовков и версий формы | `forms.py`, `parse.py` | Любая форма с меняющейся структурой |
| Словарь вариантов названий субъектов → unit_id | `subjects.py` | Сопоставление таблиц «по субъектам» |
| «Итог источника» и «сумма субъектов» как разные ряды | `parse.section2`, `sections/tko.js` | Таблицы с итогами, исключающими перемещения |
| Концентрация (топ-N, накопленная доля, HHI) | `wasteRussia/build.concentration` | Региональные распределения |
| Импорт данных владельца с проверкой и lock | `wasteRussia/population.py` | Данные, недоступные автоматически |
| Один воспроизводимый запрос Overpass + дедупликация + point-in-polygon | `wasteRussia/osm_fetch.py`, `build.osm` | Объекты OSM по субъектам |
| Строка метаданных с полем «Ограничение» | `wasteRussia/sections/common.js` | Перенос в `web/components` — вместе с рефакторингом waste (WR-15) |

### 19.3 Запуск
- `python -m src.common.rpn.registry` → `python -m src.wasteRussia.build` → `python -m pytest`
- `start-report.cmd 8848 wasteRussia` → http://127.0.0.1:8848/reports/wasteRussia/index.html

## 20. Новое исследование — almaty-air (2026-12-01)

> Подробности — ALMATY_AIR_IMPLEMENTATION_REPORT, общий стандарт — REPORT_DESIGN_STANDARD.

### 20.1 Структура
```
src/almaty_air/                sources (AAI + AirData.kz по коммитам, sources.lock.json), openaq_fill (архив OpenAQ,
                               openaq_lock.json), boundaries (районы OSM, osm_lock.json, сборка колец, точка в полигоне),
                               etl (чтение, UTC, очистка, перемещения, районы), metrics (правила полноты и агрегирования),
                               build (агрегаты → data/*.json, детерминированно), i18n (RU/EN), update (одна команда)
web/reports/almaty-air/        index.html, app.js, aq.css, sections/ (7 разделов + calc.js, common.js, map.js, findings.js),
                               i18n/, data/{meta,districts,daily-*,profiles-*,manifest}.json, LICENSE-ODbL.txt
tests/test_almaty_air.py, tests/e2e/test_almaty_air_ui.py
data/raw/almaty-air/           кэш источников вне Git (~600 МБ AAI/AirData.kz, дневные файлы OpenAQ, ответ Overpass)
data/derived/almaty-air/local-full/  локальная исследовательская версия (полные данные, копия отчёта) — вне Git и сайта
```

Три профиля сборки (`etl.PROFILES`, версия 1.2): **analytical** — публичный (Git, сайт): все источники, но в
`web/reports/almaty-air/data` пишутся только собственные результаты — готовые выборки `results-*.json`
(`src/almaty_air/results.py`), без суточных рядов станций; браузер берёт их через `calc.lookup` / `ctx.evalSel` вместо
пересчёта; **licensed** — только Clarity из архива OpenAQ и монитор посольства США; **full** — все источники с
суточными рядами. Licensed и full пишутся в `data/derived/almaty-air/<licensed|local-full>` с копией отчёта
(`build.local_site`); каталог `data/` не входит в allowlist `.gitignore`. Тексты: `i18n.T` (полная) + `i18n.ANALYTICAL`
/ `i18n.LICENSED`.

### 20.2 Новое по сравнению с прежними отчётами
| Компонент | Где | Для чего |
|---|---|---|
| Интерактивные расчёты в браузере по дневным агрегатам с эталоном на Python и тестом равенства | `sections/calc.js` ↔ `src/almaty_air/metrics.py` | фильтры по любому периоду/сезону/месяцам без пересборки |
| Правило сопоставимости «≥ 75 % периода и ≥ 50 % каждого месяца» | `metrics.comparable` | сравнение объектов с разной длиной рядов |
| Полнота суток от собственного интервала датчика | `etl.native_interval`, `metrics.day_valid` | датчики с редким расписанием |
| Учёт смены часового пояса (UTC+6 → UTC+5, 25-часовые сутки) | `etl.local_offset`, `metrics.expected_readings` | Казахстан с 01.03.2024 |
| Сборка мультиполигонов OSM и точка в полигоне без GIS-библиотек | `boundaries.stitch`, `point_in_polygon` | привязка точек к районам |
| Детерминированная сборка без времени в данных | `build.py` + тест | воспроизводимость |
| Период по умолчанию — полный год или серия полных месяцев | `build.default_period` | публичный набор без полного года |
| Межгодовое сравнение в одном календарном окне (январь — последний полный месяц последнего года) | `build.year_window`, `dynamics.js` | одинаковые даты во всех годах |
| Пустое состояние вместо чужого ряда; строка «Территория» у каждой карточки | `common.noData`, `common.scope` | область действия фильтров |

### 20.3 Запуск
- `python -m src.almaty_air.update` (загрузка → агрегаты → тексты) → `python -m pytest tests/test_almaty_air.py tests/e2e/test_almaty_air_ui.py`
- `start-report.cmd 8848 almaty-air` → http://127.0.0.1:8848/reports/almaty-air/index.html
- локальные копии: `python -m src.almaty_air.build --profile licensed` (порт 8853) и `--profile full` →
  `python -m http.server 8850 --directory data/derived/almaty-air/local-full/web` → http://127.0.0.1:8850/reports/almaty-air/index.html
