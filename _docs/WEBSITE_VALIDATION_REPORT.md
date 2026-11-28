# Q-Stat — отчёт о проверке сайта (Stage 18)

Обновлено: 2026-11-28. Статус: **OWNER-HOLD**. Самопроверка исполнителя; визуальная приёмка владельца (WEB-U1) и независимое ревью не проводились.

## 1. Автоматические тесты

| Набор | Тестов | Результат |
|---|---|---|
| `tests/test_site.py` — перенос, сборки, маршруты, SEO, политика | 26 | ✅ все проходят |
| `tests/e2e/test_site_ui.py` — Playwright (Chromium) | 53 + 21 скриншот | ✅ все проходят |
| Полный регрессионный набор Q-Stat (`pytest -m "not screenshots"`) | 482 | ✅ 482 passed, 29 deselected (скриншоты) |

Соответствие требованиям задания:

| Требование | Чем проверено |
|---|---|
| Все 20 исходных материалов | `test_all_20_items_migrated`, `test_all_historical_urls_exist` |
| Сохранность оригинального текста | `test_original_text_preserved` (38/38 версий совпадают с базой без учёта пробелов), `test_migration_is_deterministic` |
| Языковые версии, без машинного перевода | `test_all_20_items_migrated`, `test_no_machine_translation_for_ru_only`, `test_language_switch` |
| Даты публикаций | `test_dates_and_dtp_first_revision`, `test_seo_tags_on_article` (JSON-LD, `article:published_time`) |
| Категории и архивы | `test_categories_and_archives`, `test_pages_clean[/archive/, /2019/11/, /category/powerbi/]` |
| Сохранение URL, кириллические URL | `test_all_historical_urls_exist`, `test_cyrillic_urls_physical_and_canonical`, `check.url_map_coverage` |
| Редиректы, 410, отсутствие петель | `test_redirects_cover_url_map_and_do_not_loop`, `test_410_only_for_wordpress_internals`, `test_htaccess_template`, `test_local_server_routes` (HTTP 301/410/404 через локальный сервер) |
| Битые внутренние ссылки, якоря | `check.py` (все `href`/`src`, якоря, цели перенаправлений) → `test_builds_pass_checks` |
| Изображения и вложения | `test_media_registry_covers_all_uploads`, `test_local_build_flags_and_full_text`, `test_production_deny_by_default` |
| Поиск | `test_search_index`, `test_search` (браузер: «мультимера», «отходов», пустой результат) |
| RSS, sitemap, robots | `test_sitemap_rss_robots`, `check.py` (валидный XML, URL sitemap существуют) |
| Open Graph, canonical, hreflang | `test_seo_tags_on_article`, `check.py` (на каждой странице; взаимность hreflang и `x-default`) |
| Страница 404 | `test_404_page`, `test_local_server_routes` |
| Адаптивность | `test_responsive_no_horizontal_scroll` (390 / 768 / 1100 px × 5 страниц), `test_mobile_menu` (цели ≥ 44 px), `test_pages_clean` (1440 px) |
| Светлая, тёмная и автоматическая темы | `test_theme_switch_persists`, `test_auto_theme_follows_system` |
| Ошибки JavaScript | `test_pages_clean` (15 страниц × 2 сборки: `pageerror` и `console.error`) |
| Нет обязательных внешних запросов | `test_pages_clean` (все запросы — только к локальному серверу), `check.py` (внешние `src`/`link`, `fetch`, `iframe`) |
| Нет секретов | `check.py` (сканер `src.common.secrets_scan` по всем текстовым файлам сборки, включая `.xml` и `.htaccess`) |
| Нет SQL-дампов и файлов WordPress | `check.py` (запрещённые расширения, имена, каталоги, строки `wp-json`/`wp-admin`/`wp-block-`) |
| Нет материалов с неподтверждёнными правами в production | `test_production_deny_by_default`, `check.py` (каждый файл `uploads` по политике) |
| Имена участников команд | `test_team_names_withheld_in_repository_content`, `test_production_deny_by_default` (SHA-256 токенов; `test_name_check_is_effective_on_originals` подтверждает, что проверка срабатывает на полном тексте) |
| Power BI | `test_powerbi_embeds_replaced_and_inventoried` (28 встраиваний, 15 отчётов, ключи не хранятся), `check.py` (`app.powerbi.com` отсутствует в production) |
| Метрика выключена и защищена | `test_metrika_off_by_default_and_guarded` |
| Воспроизводимость сборки | `test_reproducible_build` (две сборки → одинаковый MANIFEST SHA-256) |
| Отчёты по ссылкам из статей (local) | `test_local_report_links_work` (переход из блока 2026 в `/reports/dtp/`, отчёт загружается без ошибок) |

## 2. `check-site.cmd`

| Сборка | Файлов | Страниц | URL в sitemap | Ошибок | Предупреждений |
|---|---|---|---|---|---|
| local | 348 | 113 HTML (из них 8 — отчёты) | 102 | 0 | 0 |
| production | 194 | 121 | 118 | 0 | 0 |

## 3. Покрытие карты URL Stage 17 (550 строк)

| Категория | local | production |
|---|---|---|
| `keep` / `keep_rewrite` / `new` — отдаётся | 84 + 2 + 17 | 73 + 2 + 17 |
| `keep` медиа — не копируется по политике (404) | 17 | 28 |
| `keep` архивы 2016 → 301 на 2018 (WEB-D3) | 2 | 2 |
| `redirect_301` — правило есть, цель существует, без цепочек | 135 | 135 |
| правила хоста (http→https, www) — закомментированы до WEB-O | 2 | 2 |
| `gone_410` — внутренние адреса WordPress и лента комментариев | 14 | 14 |
| медиа, в Stage 17 помеченные 410 → **404** до решения о правах | 132 | 132 |
| `drop_404` — неиспользуемые миниатюры | 143 | 143 |
| файлы подтверждения вебмастеров — не копируются | 2 | 2 |

## 4. Проверка в браузере

Встроенный браузер (панель предпросмотра) и Playwright Chromium: главная, каталог исследований, статьи (длинные, с кодом и таблицами), поиск, архивы, рубрики, «О проекте», 404 — desktop 1440 px и mobile 390 px, светлая и тёмная темы. Ошибок в консоли нет; горизонтальной прокрутки нет; меню, переключатели темы и языка, фильтр исследований работают; без JavaScript страницы остаются читаемыми по построению разметки (фильтры и переключатель темы скрыты, меню раскрыто, поиск показывает пояснение) — отдельным тестом не проверялось.

## 5. Скриншоты (`_docs/screenshots/site/`)

| Файл | Что показано |
|---|---|
| `home-desktop-light.png`, `home-desktop-dark.png` | главная, local, 1440 px (полная страница / первый экран) |
| `home-mobile-light.png`, `home-mobile-dark.png` | главная, 390 px |
| `home-production-desktop.png` | главная предварительной production-сборки (статусы исследований) |
| `article-desktop.png`, `article-desktop-dark.png`, `article-mobile.png` | статьи: оглавление, плашка Power BI, код и таблицы |
| `article-update-block.png` | блок «Обновлённое интерактивное исследование, 2026» (черновик) |
| `article-local-flags.png` | отметки local «не войдёт в публичную сборку» на скриншотах |
| `article-team-card-production.png` | карточка командного проекта в production |
| `studies-desktop.png`, `studies-mobile.png` | каталог исследований и фильтры |
| `study-card-production.png` | информационная страница исследования в production |
| `search-desktop.png`, `search-mobile.png` | поиск с результатами |
| `archive-desktop.png`, `archive-month.png`, `category-desktop.png` | архивы и рубрика |
| `about-desktop.png`, `not-found.png` | «О проекте», 404 |

Скриншоты с полным текстом командных проектов (имена участников) не сохранялись.

## 6. Что не проверено

- Поведение Apache, `.htaccess`, BitNinja и FTPS на WebHost1 — только эмуляция и тесты шаблона; проверка на тестовом поддомене (WEB-O1–O8, Stage 22).
- Действующий сайт q-stat.ru на Stage 18 не запрашивался (блокировка BitNinja, WEB-O7).
- Визуальная приёмка владельцем (WEB-U1), проверка текстов 2026 (WEB-T1), независимое ревью (Stage 20).
- Валидаторы внешних сервисов (Rich Results, Open Graph-отладчики) не использовались — сайт не опубликован.

**Статус: OWNER-HOLD.**
