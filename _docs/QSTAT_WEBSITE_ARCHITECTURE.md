# Q-Stat — архитектура нового сайта (Stage 17)

Обновлено: 2026-11-27. Статус: **OWNER-HOLD** — предложение; код не написан. Дополняет QSTAT_ARCHITECTURE (архитектура отчётов).

## 1. Решение

**Статический сайт, собираемый Python-генератором из структурированного контента.** На хостинге — только файлы (HTML, CSS, JS, JSON, изображения, `.htaccess`). Без WordPress, PHP и базы данных в production. Аудит не выявил функций, требующих серверной части: комментарии и формы не использовались, поиск и RSS заменяются статическими аналогами (QSTAT_WEBSITE_AUDIT §5).

Каждый URL — физический файл `…/index.html` (не SPA): прямые ссылки работают без серверного fallback; `.htaccess` нужен только для перенаправлений, 410 и заголовков (при его отсутствии сайт работает, теряются лишь редиректы).

## 2. Каталоги (совместимо с текущим репозиторием)

```
q-stat/
  src/site/                 # генератор (новый пакет; отчёты в src/<report>/ не трогаются)
    build.py                # точка входа: python -m src.site.build --profile local|public
    content.py              # загрузка site/content, валидация meta.toml
    migrate.py              # Stage 18: SQL-дамп → site/content/posts (один раз, детерминированно)
    render.py               # шаблоны → HTML
    seo.py                  # title/description/canonical/hreflang/OG/JSON-LD, sitemap, RSS
    search_index.py         # индекс для локального поиска
    policy.py               # deny-by-default отбор для public
    check.py                # проверка сборки (§7)
    templates/              # base, home, article, list, report-card, search, 404
  site/
    content/
      posts/<id>-<slug>/    # meta.toml, body.ru.html, body.en.html, update-2026.*.md, media/
      pages/about/, pages/methodology/, pages/open-data/
      studies/<id>.toml     # карточки 8 исследований (+ cs2): название, вопрос, период, охват, источники, статус
      topics.toml           # рубрики (slug, RU/EN названия)
    i18n/ru.toml, en.toml   # строки интерфейса сайта
    static/                 # css/site.css (поверх web/assets/css/qstat.css), js/search.js, js/nav.js, icons.svg
    publication_policy.toml # что разрешено в public (по умолчанию — ничего)
    htaccess.tmpl           # шаблон .htaccess (редиректы генерируются из url_map)
  web/                      # существующие отчёты — без изменений структуры
    assets/ components/ reports/<8>/
  build/                    # вне Git
    site-local/             # полная версия для владельца
    site-public/            # реализовано как dist/production (и dist/staging — та же сборка с noindex)
    reports/                # отчёты проверок сборки
  build-site.cmd  start-site.cmd  check-site.cmd
```
`.gitignore` (allowlist): добавить `!/site/`, `!/build-site.cmd`, `!/start-site.cmd`, `!/check-site.cmd`; `/build/` — игнорировать.

## 3. Формат контента

- `meta.toml` (stdlib `tomllib`): `id`, `slug`, `url`, `type`, `published`, `modified`, `first_revision`, `date_note`, `topics`, `languages`, `cover`, `study`, `study_relation`, `rights`, `editorial_notes[]`, `public`-основание — в политике, не здесь.
- Исторический текст — очищенный HTML (`body.<lang>.html`); новый текст — Markdown (`*.md`).
- Изменение статьи = правка одного каталога; списки, рубрики, архивы, sitemap, RSS, поисковый индекс, ссылки «связанное» генерируются.

## 4. Зависимости

| Пакет | Назначение | Лицензия | Альтернатива |
|---|---|---|---|
| Python 3.12 stdlib | tomllib, html, json, pathlib, http.server | PSF | — |
| `jinja2` | шаблоны | BSD-3 | `string.Template` (беднее, без наследования) |
| `markdown-it-py` | Markdown новых текстов | MIT | только HTML-контент |
| `Pillow` (опц.) | превью/WebP | MIT-CMU | готовые изображения без пережатия |
Версии фиксируются в `requirements-site.txt` (решение WEB-A1: разрешить три пакета в общем `.venv`). Без Node.js, без сборщиков JS.

## 5. Генерация

- Порядок: загрузка контента → политика (local/public) → рендер страниц RU/EN → копирование `web/assets`, `web/components`, разрешённых `web/reports/<id>` → sitemap/RSS/индекс → `.htaccess` → проверка (§7) → `build/<profile>/MANIFEST.json` (SHA-256 каждого файла).
- **Воспроизводимость:** сортировки по id, фиксированные даты из контента (не `now()`; дата сборки — один параметр `--build-date`, по умолчанию из последнего коммита), стабильный JSON (`sort_keys`), без случайности. Тест: две сборки подряд → одинаковый MANIFEST.
- Поиск: `search-index.<lang>.json` (заголовок, URL, дата, темы, нормализованный текст ≤ 2 000 знаков на материал) ≈ 150–250 КБ; `search.js` (~5 КБ) ищет по токенам с русской нормализацией (ё→е, регистр, простое отсечение окончаний), загружается только на `/search/`.
- Языки: RU — корень, EN — `/en/`; `hreflang` + `x-default`; отчёты — один URL, язык по `?lang=en` (как сейчас); на `/en/` ссылки на отчёты получают `?lang=en`.
- Тема: `theme-boot.js` и ключ `qstat-theme` — общие с отчётами.

## 6. Локальная и публичная сборки

| | `local` (A) | `public` (B) |
|---|---|---|
| Назначение | полная версия для владельца | загрузка на WebHost1 |
| Контент | всё, включая заблокированные материалы, с плашкой «не для публикации» | только `public = true` в `publication_policy.toml` |
| Отчёты | все 8 полностью | по QSTAT_PUBLICATION_BLOCKERS: полный / карточка / «временно недоступно» |
| Медиа | все из uploads | только классы прав, разрешённые политикой |
| `noindex` | везде (`<meta name="robots" content="noindex">`) | нет |
| Запуск | `start-site.cmd 8850 local` (127.0.0.1) | `start-site.cmd 8851 public` |

Политика `deny by default`:
```toml
[defaults]
public = false

[posts.0162]                      # comparison-of-time-periods
public = true
basis = "owner text; own screenshots confirmed 2026-MM-DD (WEB-B4)"

[reports.coronavirus]
mode = "card"                     # full | card | methodology | unavailable
basis = "independent review pending (Stage 20)"
```
Жёсткие запреты в `policy.py` (не отключаются флагами): исходный архив WordPress и любые `*.sql`, `*.pbix/*.pbit`, `*.xls*`, токены/учётные файлы (`credentials`, `token.json`, `client_secret*`), каталоги `data/`, `_diagnostics/`, `tests/`, `test-results/`, `_docs/`, `src/`, файлы `*.map`, `*.log`, приватные данные (`data/private`), сторонние каталоги без лицензии. Проверка — по белому списку расширений и путей **и** по чёрному списку имён.

## 7. Проверка production-сборки (`check-site.cmd production`; staging — `check-site.cmd staging`)

1. Сканер секретов `src.common.secrets_scan` по всему `build/site-public` — 0 находок.
2. Запрещённые типы и пути (§6) — 0.
3. Все внутренние ссылки и `src` разрешаются в файлы сборки; якоря существуют.
4. Каждая страница: один `<title>`, `meta description`, `canonical` (абсолютный, https, без www), `og:*`, `hreflang`-пары взаимны, `lang`.
5. `sitemap.xml` валиден, содержит только индексируемые 200-страницы; `robots.txt` указывает на него.
6. Нет внешних runtime-запросов (`<script src=http…>`, `<link href=http…>`, `fetch('http…')`), как `test_report_has_no_external_runtime_urls`.
7. Каждая строка `url_map` с `keep`/`redirect_301` покрыта файлом или правилом `.htaccess`.
8. Бюджеты размеров (страница ≤ 100 КБ без изображений; файл ≤ 5 МБ; всего — отчёт).
9. Нет материалов с `public = false`; нет плашек «не для публикации».
10. MANIFEST совпадает при повторной сборке.
Плюс Playwright-смоук (уже есть в проекте): открыть главную, статью, поиск, 2 отчёта в обеих темах и языках.

## 8. Команды

```
build-site.cmd [local|public]          # python -m src.site.build --profile …
start-site.cmd [port] [local|public]   # python -m http.server на 127.0.0.1 из build/site-<profile>
check-site.cmd [production|staging|local|all]   # python -m src.site.check --profile … --build
```
`start-site.cmd` имитирует хостинг не полностью (нет `.htaccess`): редиректы проверяются отдельно тестом по `url_map` и на тестовом поддомене (QSTAT_WEBHOST1_DEPLOYMENT_PLAN).

## 9. Интеграция восьми отчётов (проверка готовности к статическому хостингу)

Расчёты и пайплайны отчётов не меняются. Проверено по `web/` на 2026-11-27:

| Аспект | Состояние | Что нужно (Stage 19) |
|---|---|---|
| Пути | все относительные (`../../assets/…`, `./app.js`, `./data/*.json`); абсолютных и `localhost` нет | раскладка в сборке: `/assets/`, `/components/`, `/reports/<id>/` — пути работают без правок |
| Локальный HTTP-сервер | нужен только потому, что ES-модули и `fetch` не работают с `file://`; на хостинге — не нужен | — |
| Загрузка JSON | `fetch(path)` относительных файлов; размеры данных: coronavirus 1,6 МБ, dtp 1,4 МБ, voting2018 0,74 МБ, panoramas 0,66 МБ, wasteRussia 0,55 МБ, остальные < 0,2 МБ | включить сжатие (`mod_deflate`) — JSON сжимается в 5–10 раз |
| MIME | `.js` должен отдаваться как JavaScript (строгая проверка для модулей), `.json` — `application/json` | `AddType` в `.htaccess` (SEO-план §4); проверить на поддомене |
| Внешние запросы | нет (тест `test_report_has_no_external_runtime_urls`); внешние адреса — только ссылки на источники | — |
| Объём | отчёты 6,3 МБ, общие ресурсы 2,3 МБ (ECharts 1,1 МБ, геоданные 1,2 МБ) | ECharts грузится только на страницах отчётов |
| ECharts | одна общая копия v6.1.0 (`web/assets/vendor/echarts`, Apache-2.0, LICENSE/NOTICE) — дублирования нет | отчёт CS2 использует 5.5.1 с jsDelivr → перевести на общую локальную копию (WEB-B6) |
| Общие CSS/JS | `qstat.css`, `components/core.js`, `widgets.js`, `theme-boot.js` | сайт использует те же токены и `theme-boot.js` |
| Тема | `localStorage['qstat-theme']` + `?theme=` — общий ключ для сайта и отчётов на одном домене | — |
| Язык | `?lang=` + язык браузера, без сохранения | ссылки с `/en/…` → `?lang=en` |
| Навигация | ссылки обратно на сайт нет | одна ссылка «← Q-Stat» и «Историческая статья» в шапке отчёта (общий компонент, минимальная правка) |
| Реальный домен | ничего не зависит от хоста | — |
| Прямые ссылки | `/reports/<id>/` (DirectoryIndex) и `#раздел` работают | без слеша — 301 (SEO-план §4) |
| Кэш | модули без хешей в именах — после обновления браузер может держать старые файлы | `Cache-Control: max-age=3600` для js/json, `no-cache` для html; позже — версия в query при сборке |
| Метаданные | у отчётов нет description/canonical/OG | сборка сайта дописывает в копию `index.html` (исходники в `web/` не меняются) |
| Блокеры | QSTAT_PUBLICATION_BLOCKERS §2 | заблокированный отчёт в public не копируется (ни HTML, ни JSON) — вместо него страница-карточка по тому же URL |

## 10. Расширяемость

Новая статья: каталог `site/content/posts/<id>-<slug>/` + запись в политике. Новое исследование: `web/reports/<id>/` (как сейчас) + `site/content/studies/<id>.toml`. Новая рубрика: строка в `topics.toml`. Ни одна операция не требует ручной правки сгенерированного HTML. Редактирование агентами — по этим же файлам; агенту достаточно `build-site.cmd` и `check-site.cmd`.

**Статус: OWNER-HOLD.**
