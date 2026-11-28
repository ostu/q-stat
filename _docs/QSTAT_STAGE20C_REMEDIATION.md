# Q-Stat — Stage 20c: целевое устранение дефектов повторного ревью

Дата: 2026-11-28. Статус: **FIXES-COMPLETE / OWNER-HOLD**. Следующий шаг — Stage 20d, независимая проверка (Codex).

Исходные материалы — `C:\dev\_reviews\q-stat\stage20b`: QSTAT_REMEDIATION_REVIEW.md, QSTAT_FINDINGS_VERIFICATION.md, QSTAT_REGRESSION_RESULTS.md, QSTAT_RELEASE_READINESS.md, findings_verification.json, доказательства `*_evidence.json` и диагностические скрипты. Ревью выполнено на коммитах Q-Stat `000d535` и CS2 `ee917ac`. Машиночитаемая матрица — [`qstat_stage20c_remediation_matrix.json`](qstat_stage20c_remediation_matrix.json).

Открытых дефектов было шесть: High — 1, Medium — 3, Low — 2. ID взяты из реестра Codex. Все исправления имеют статус **FIXED_PENDING_INDEPENDENT_REVIEW**, ни один дефект не закрыт. Собственная проверка не заменяет независимую. Решения, которые Codex закрыл на Stage 20b (S20-02, S20-03, S20-05, S20-08, S20-09, S20-10), не пересматривались. Затронутые ими проверки сохранены и прошли повторно.

## 1. Сводка

| ID | Важность | Дефект (Codex, Stage 20b) | Статус | Ключевое подтверждение |
|---|---|---|---|---|
| S20-01 | High | `--approve-report` утверждал весь `web/assets` и `web/components` | FIXED_PENDING_INDEPENDENT_REVIEW | Сценарий Codex: посторонние общие файлы не утверждены и не опубликованы; файл, не внесённый в декларацию, блокирует утверждение и сборку; 19 негативных и позитивных тестов |
| S20-04 | Medium | `data_period` попадал в HTML и JSON-LD временно включённого интерактива | FIXED_PENDING_INDEPENDENT_REVIEW | Единое разрешённое представление исследования; маркеры всех закрытых полей отсутствуют во всех файлах production и staging при `full` |
| S20-06 | Medium | `verify_integrated` не проверял `shared_files` | FIXED_PENDING_INDEPENDENT_REVIEW | Изменённый общий NOTICE обнаружен. Согласованная подмена файла и манифеста обнаружена по доверенному пину |
| S20-07 | Medium | Интерактивные страницы staging без HTML noindex | FIXED_PENDING_INDEPENDENT_REVIEW | Все 9 отчётов в staging: `meta robots noindex`; X-Robots-Tag 21/21 ресурсов; Basic Auth 21/21 — 401 без входа |
| S20B-01 | Low | O-1: отложенный кадр ECharts обращается к освобождённому графику | FIXED_PENDING_INDEPENDENT_REVIEW | Детерминированный тест: до исправления падает в 3 движках, после — 18/18; стресс Codex: 0 ошибок в 3 × 52 прогонах |
| S20B-02 | Low | Вложенный `error_log` отдавался со статусом 200 | FIXED_PENDING_INDEPENDENT_REVIEW | Apache: 20/20 синтетических служебных, лог- и резервных файлов на разной глубине — 410, без содержимого; 550/550 строк карты |

Ограничения Stage 20c соблюдены:
- новых функций нет, объём исследований не расширялся;
- исторические данные, аналитика и рейтинги не менялись, JS отчётов, кроме жизненного цикла графиков в `core.js`, не тронут;
- блокеры публикации и политика владельца (`publication_policy.toml`) не менялись;
- проверки не ослаблены — только усилены;
- push, merge и FTP не выполнялись, действующий сайт не затрагивался, визуальная приёмка не отмечена, к Stage 21 не переходили.

Репозиторий CS2 **не менялся**: исправление S20-06 полностью на стороне Q-Stat.

## 2. Дефекты

### S20-01 · High · Утверждение одного отчёта расширяло разрешения

- **Первопричина.** `python -m src.site.assets --approve-report <id>` хешировал каталог отчёта и **рекурсивно весь** `web/assets` и `web/components`. В перечень отчёта попадали любые файлы этих каталогов — чужие геоданные, компоненты других отчётов и посторонние файлы. При `mode = "full"` всё это копировалось в публичную сборку. Список зависимостей нигде не был задан явно, утверждение выполнялось по факту обнаружения файлов.
- **Исправление.**
  1. **Явная декларация** `site/report_dependencies.toml`. Её пишет человек, она никогда не дополняется автоматически. Для каждого из 8 отчётов три явных списка путей:
     - `technical` — HTML, JS-модули и CSS: свои файлы и общие компоненты;
     - `materials` — данные, словари и карты, свои и общие (`assets/geo/*.json`);
     - `not_published` — файлы каталога, которые странице не нужны и не копируются, например `data/manifest.json` у 7 отчётов.

     Правила декларации:
     - только явные пути, без каталогов, масок и `..`;
     - каждый файл каталога отчёта указан ровно один раз;
     - нельзя ссылаться на файлы другого отчёта;
     - нельзя повторять общесайтовые файлы — они утверждаются в `[shared]` и `[interactive]`;
     - тип файла должен совпадать с классом: `.html/.js/.mjs/.css` — технические, остальные — материалы.
  2. **Разграничение классов.** В `site/release_assets.toml` отчёт хранится двумя таблицами: `[reports.<id>.technical]` и `[reports.<id>.materials]`. Каждая подтверждается отдельно: `--confirm technical`, `--confirm materials`. Без подтверждённых материалов сборка отчёта невозможна. Решения о данных заблокированных отчётов по-прежнему принимаются в политике (`mode`, WEB-B6).
  3. **Пробный прогон по умолчанию.** `--approve-report <id>` без `--confirm` ничего не записывает. Он выводит предлагаемое изменение списка по каждому ресурсу: `+` новый, `~` изменён, `-` снят, `=` без изменений, с префиксом SHA-256. Отдельно выводит диагностику:
     - ошибки декларации;
     - ресурсы, на которые ссылается страница, но которых нет в декларации;
     - объявленные файлы без статической ссылки;
     - динамические пути, которые нужно проверить вручную.

     Сканер ссылок (HTML `src/href`, JS `import`, литералы путей к данным) только **диагностический** и никогда ничего не утверждает.
  4. **Отказ при расхождениях.** Подтверждение отклоняется, если в декларации есть ошибки, если в каталоге отчёта есть необъявленный файл или если страница ссылается на необъявленный ресурс. Записывается только `[reports.<id>]`, перечни других отчётов не меняются.
  5. **Сборка.** `report_files()` останавливает сборку в следующих случаях:
     - в каталоге отчёта есть необъявленный файл;
     - в декларации есть ошибки;
     - не подтверждена одна из частей;
     - утверждённый набор отличается от объявленного;
     - изменился хеш файла, в том числе общего.

     Копируется только объединение двух подтверждённых таблиц. `check.public_inventory_errors` учитывает обе части.
- **Файлы.** `site/report_dependencies.toml` (новый), `src/site/assets.py`, `src/site/check.py`.
- **Тесты.** `tests/test_stage20c.py`:
  - `test_s20_01_real_declarations_are_complete_and_valid` — все 8 реальных деклараций валидны и полны;
  - `…_approve_report_is_a_dry_run_by_default`;
  - `…_one_report_approves_only_its_declared_files` — синтетические посторонние файлы в `web/assets`, `web/components`, `web/assets/geo` не утверждены и не опубликованы; чужие `geo-laea.js` и `ru-regions` не попали;
  - `…_approving_a_second_report_keeps_the_first`;
  - `…_undeclared_file_in_the_report_folder_blocks_approval_and_build`;
  - `…_referenced_but_undeclared_shared_file_blocks_approval`;
  - `…_declaration_rules` — 9 случаев: каталог, маска, чужой отчёт, общесайтовый файл, vendor, повтор, неверный класс ×2, выход за `web/`;
  - `…_materials_need_their_own_confirmation`;
  - `…_changed_shared_dependency_or_changed_declaration_stops_the_build`;
  - `…_adding_a_new_study`.

  Существующий тест `test_stage20a.py::test_s20_01_shared_and_report_files_need_approval` переведён на новый интерфейс (`--confirm technical --confirm materials`). Его утверждение `unapproved file in report` не изменилось.
- **Сценарий Codex.** Копия `controls_review.py` адаптирована только под новый интерфейс утверждения, сами проверки не менялись. Результаты:
  - `approved_benign_shared_paths = []`;
  - `foreign_paths_emitted = false`;
  - пробный прогон не изменил файл;
  - утверждение с синтетическим файлом в `reports/coronavirus/data/` отклонено («not declared»), сборка с ним остановлена;
  - без него сборка проходит, канареек в сборке нет;
  - политика не изменилась.
- **Удобство добавления исследования.** Порядок: файлы в `web/reports/<id>/` → декларация в `site/report_dependencies.toml` → пробный прогон с диагностикой → `--confirm`. Порядок записан в заголовке декларации и в docstring `assets.py`, проверен тестом `test_s20_01_adding_a_new_study`. Новый id добавляется в `C.REPORT_IDS`, как и прежде.
- **Ограничения.** Хеш подтверждает происхождение и неизменность файла, но не оценивает содержание: утверждение остаётся решением человека. Сканер ссылок не разрешает динамические пути, например `` `./data/${n}.json` `` у wasteRussia, — для этого диагностика печатает предупреждение. Перечень CS2 по-прежнему задаётся пином сборки CS2 (`cs2_source.json`), а не декларацией.

### S20-04 · Medium · Закрытое поле data_period в HTML и JSON-LD интерактива

- **Первопричина.** Поля исследования проверялись в каждом генераторе отдельно. Карточки, блоки обновлений и поиск учитывали `update_blocks` и `study_kpis`, а заголовок интерактивного отчёта (`reports.py`: статическое резюме и JSON-LD `temporalCoverage`) брал `data_period` напрямую. Поэтому включение интерактива неявно публиковало метаданные WEB-B10. Штатный сканер закрытых текстов не искал `data_period`.
- **Исправление.**
  - **Единое разрешённое представление исследования** — `content.study_view()` и `published_view()`. Сборка (`build.build`) сразу заменяет исследования их представлением для профиля. Все выходы — HTML-страницы, заголовок интерактива (статическое резюме, JSON-LD, Open Graph), поисковый индекс, RSS, sitemap, обложки — создаются только из него.
  - Представление построено по **белому списку**: открытые поля (`title`, `question`, `sources`, `geography`, `period`, `updated` и т. д.) плюс управляемые поля, только когда включён их переключатель. `update`, `changes`, `data_period` открываются через `update_blocks`, `kpis` — через `study_kpis`. Любое новое или неизвестное поле в публичных профилях не попадает в выход.
  - Локальный профиль видит все поля, как раньше.
  - Режим отчёта `full` метаданные не открывает.
  - Сканер `unapproved_text_errors` теперь ищет и `data_period`, причём во всех формах записи: обычной, JSON с `ensure_ascii` и без него, HTML-экранированной.
- **Файлы.** `src/site/content.py`, `src/site/build.py`, `src/site/reports.py`, `src/site/render.py`, `src/site/check.py`.
- **Тесты.** `test_s20_04_withheld_fields_absent_with_interactive_report[production|staging]` проверяет случай, когда интерактив включён `full`. Уникальные маркеры стоят во всех 4 закрытых полях и в неизвестном поле. Проверяются байты **всех** файлов сборки, при этом в выходе нет `temporalCoverage` и строки «Период данных».

  Остальные тесты:
  - `…_positive_control_fields_appear_only_when_allowed` — поля появляются только при включённых переключателях, неизвестное поле не появляется никогда;
  - `…_local_profile_keeps_every_field`;
  - `…_study_view_is_a_whitelist`;
  - `…_scanner_catches_the_data_period`.
- **Сценарий Codex.** `controls_review.py` (копия): `interactive_staging.withheld_fields` — все 4 маркера `[]` (было: `data_period` в `reports/coronavirus/index.html`). Дополнительно production с тем же сценарием — тоже `[]`. Положительный контроль `editorial_visible` по-прежнему находит маркеры, то есть сканер работает. Текущий production не изменился: побайтно равен сборке `000d535`, кроме `.htaccess` из S20B-02.
- **Ограничения.** Собственные файлы отчёта (словари, данные) — это материалы, которые утверждаются отдельно. Если в них повторяется текст закрытого поля, сканер это ловит и сообщает (см. наблюдение O-3).

### S20-06 · Medium · verify_integrated пропускал изменения общих файлов CS2

- **Первопричина.** `verify_integrated` сверял только файлы внутри `reports/cs2-tournament/` и хеш сохранённого upstream-манифеста относительно собственного `manifest.json`. Общие файлы, которые страница загружает вместо копий из пакета (`/assets/vendor/echarts/*`), не проверялись. Согласованную подмену файла вместе с его записью в манифесте проверка не замечала. Проверка запускалась только для локального профиля.
- **Исправление.** `verify_integrated(directory, site_root=None)` теперь проверяет:
  - каждый файл `manifest.json` и отсутствие лишних;
  - каждый `shared_files[*].replaced_by` относительно корня сайта (по SHA-256), где бы ни лежал файл;
  - upstream-манифест по хешу provenance **и** по **доверенному пину** варианта в `site/content/cs2_source.json`;
  - хеши общих файлов и всех файлов, которые Q-Stat копирует без изменений, — по закреплённому upstream-манифесту;
  - соответствие `shared_files` vendor-файлам upstream и наличие всех upstream-файлов в интегрированном манифесте.

  `check.py` запускает проверку во **всех** профилях. Сборочная проверка пина (`cs2.verify`) не ослаблена.
- **Файлы.** `src/site/cs2.py`, `src/site/check.py`.
- **Тесты.** `test_s20_06_shared_file_change_is_detected`: изменённый и удалённый NOTICE ловятся и в `verify_integrated`, и в `check-site`. `test_s20_06_consistent_rewrite_is_caught_by_the_pin`: согласованная подмена `data.js` с записью манифеста, а затем upstream-манифеста с хешем provenance, ловится по пину. Прежние тесты `test_site_reports.py` и `test_stage20a.py` не изменены и проходят.
- **Сценарий Codex.** `controls_review.py` (копия): `verify_after_shared_changed = ["shared /assets/vendor/echarts/NOTICE"]` (было `[]`). Изменённый `index.html` по-прежнему ловится. Пины всех трёх вариантов совпадают, отказы при отсутствии пакета, изменённом манифесте и изменённом файле сохранены.

### S20-07 · Medium · Интерактивные страницы staging без HTML noindex

- **Первопричина.** Страницы сайта получали `noindex` через `Renderer.noindex_all` (local и staging). Заголовок интерактивного отчёта (`reports.head_extra`) ставил его только при `r.local`. Поэтому при `full` отчёты и CS2 в staging имели только HTTP-заголовок X-Robots-Tag.
- **Исправление.** `head_extra` использует тот же `noindex_all`. Так `meta robots noindex, nofollow` получают все 8 отчётов и CS2 в local и staging и никогда — в production. Сохранены:
  - X-Robots-Tag и закрытый `robots.txt`;
  - шаблон Basic Auth;
  - проверка `check-site` («staging page without noindex» и «noindex on a public page»).

  У Apache-стенда два новых режима:
  - для staging запрашиваются прямые ссылки на ресурсы каждого типа (HTML, JSON, JS, CSS, SVG, PNG, XML, TXT, файлы отчётов) и проверяется X-Robots-Tag;
  - `--auth` включает документированную Basic Auth в **копии** сборки с одноразовыми случайными учётными данными, которые не сохраняются, и проверяет 401 без входа (без тела файла) и 200 + noindex со входом.
- **Файлы.** `src/site/reports.py`, `src/site/apache_check.py`.
- **Тесты.** `test_s20_07_every_staging_report_page_has_html_noindex`: в staging включены все 8 отчётов и CS2. Каждый `reports/*/index.html` содержит noindex, `check-site` не находит ошибок noindex. Та же политика в production даёт индексируемые страницы без X-Robots-Tag. Apache-тесты:
  - `test_s20b_02_s20_07_apache_service_files_and_staging_headers[staging]`;
  - `test_s20_07_staging_basic_auth_on_the_stand`.
- **Доказательства.** Отдельный прогон: staging со всеми 9 интерактивами во временной копии политики, 338 файлов.
  - 0 страниц без HTML noindex;
  - Apache — 550/550 строк;
  - X-Robots-Tag — 21/21 прямых ссылок, в том числе `app.js`, `data/*.json` и файлы CS2;
  - Basic Auth — 21/21: без входа 401, со входом 200.
- **Ограничения.** Локальный стенд **не подтверждает** конфигурацию WebHost1. Перед загрузкой данных нужно повторить анонимный запрос к закрытому каталогу на хостинге (WEB-O1–O8). Пароль каталога задаёт владелец.

### S20B-01 · Low · O-1: отложенный кадр обращается к освобождённому графику

- **Первопричина.** Прогрессивная отрисовка ECharts 6.1.0 (`CanvasPainter._paintList`) при незавершённом кадре ставит продолжение через `requestAnimationFrame`. Продолжение выполняется, если `_redrawId` художника не изменился. При смене раздела `ChartHost.drop` вызывал `chart.dispose()`: художник обнулял слои (`_i = null`), но сохранял `_redrawId`. Поэтому поставленный кадр читал освобождённый объект (`layerStack` of null). Вероятность зависела от нагрузки и движка.
- **Исправление** (`web/components/core.js`, `ChartHost.drop`), в таком порядке:
  1. перед `dispose()` `_redrawId` художника делается недействительным, и собственная проверка ECharts пропускает отложенный кадр;
  2. после `dispose()` точка входа отрисовки освобождённого художника становится пустой операцией;
  3. повторный `dispose` исключён (`isDisposed`);
  4. ссылка `el.__qsChart` обнуляется, чтобы ResizeObserver не обращался к освобождённому графику.

  ECharts (vendor) не менялся: он побайтно совпадает с копией в пакете CS2. Аналитические расчёты не затронуты.
- **Тест** — `tests/e2e/test_stage20c_ui.py`, все сценарии в Chromium, Firefox и WebKit.
  - `test_o1_queued_paint_after_dispose_is_skipped` — **детерминированный**, без зависимости от тайминга:
    1. кадр продолжения перехватывается;
    2. раздел переключается, график освобождается;
    3. перехваченный кадр выполняется.

    На коде `000d535` тест **падает во всех трёх движках** с ошибкой Codex: Chromium — `Cannot read properties of null (reading 'layerStack')`, Firefox — `can't access property "layerStack", t is null`, WebKit — `null is not an object (evaluating 't.layerStack')`. После исправления проходит. Затем проверяется, что на «Смертности» 3 графика, а смена фильтра меняет состояние и адрес.
  - `test_o1_fast_section_switches` — 5 серий быстрых переходов: 20–350 мс, 320/360/390 px, DPR 1–3. Результат: 0 ошибок страницы, 3 графика, ни одного освобождённого, фильтр работает.
- **Сценарии Codex** (копии):
  - `o1_painter_review.py` — `pageerrors: []`, в трассе нет обращения после `dispose` (было `layerStack`);
  - `firefox_stress.py` — 52 прогона, 0 ошибок (было 4/48). Та же копия, параметризованная по движку: Chromium 52/52 и WebKit 52/52 без ошибок;
  - `firefox_uninstrumented.py` — 12 прогонов, 0 ошибок (было 3/12);
  - `coronavirus_review.py` — 3 движка × 30 проходов геометрии, гонки без ошибок, состояние сохраняется 23/23.

### S20B-02 · Low · Вложенный error_log отдавался со статусом 200

- **Первопричина.** Правило `.htaccess` было привязано к корню: `RedirectMatch gone "^/error_log$"`. Расширения резервных и редакторских файлов (`.swp`, `~`, `.sqlite`, `.yml` и т. п.) не перечислялись.
- **Исправление.** Правила mod_alias действуют на **любой глубине** каталогов (410):
  - расширения исходников, дампов, логов и резервных копий (`sql|log|bak|old|orig|…|swp|swo|tmp|save|backup|sqlite|sqlite3|db|yml|yaml|rar|tgz|dump`);
  - служебные имена: `error_log`, `php_errorlog`, `php_error_log`, `.env*`, `.DS_Store`, `Thumbs.db`, `.user.ini`, `wp-config.php*`;
  - файлы с `~` в конце;
  - каталоги `.git/.svn/.hg`.

  Без mod_alias те же имена закрыты через `FilesMatch → Require all denied` (403). `check.py` считает такие файлы запрещёнными в сборке. Apache-стенд на каждом прогоне кладёт в **копию** корня 20 синтетических файлов на разной глубине и требует отказа без тела.
- **Файлы.** `src/site/redirects.py`, `src/site/check.py`, `src/site/apache_check.py`.
- **Тесты.**
  - `test_s20b_02_service_files_are_gone_at_any_depth` — 23 адреса, в том числе 4 уровня вложенности и разный регистр;
  - `test_s20b_02_no_published_file_is_blocked` — ни один реальный файл production и local не попадает под правила;
  - `test_s20b_02_check_rejects_service_files`;
  - Apache `test_s20b_02_s20_07_apache_service_files_and_staging_headers[production|staging]`.
- **Доказательства.**
  - Apache production и staging: 20/20 канареек — 410, тело не отдаётся;
  - со включённой Basic Auth — 401;
  - 550/550 строк карты в обоих профилях: матрица та же, что в Stage 20a, включая `/error_log` → 410 и `wp-config`-маршруты;
  - Codex `apache_review.py` (копия) — см. §4.
- **Ограничения.** Точный статус на WebHost1 (наличие mod_alias) проверяется на хостинге (WEB-O).

## 3. Наблюдения Stage 20c (не дефекты Codex; не исправлялись)

| ID | Наблюдение | Решение |
|---|---|---|
| O-3 | Если в staging или production временно включить **все** интерактивы, `check-site` сообщает о закрытом тексте (`kpis`) в собственных словарях двух отчётов: `reports/panoramas/i18n/ru.json` и `reports/cs2-tournament/i18n.js`. Метаданные сайта его больше не содержат (S20-04) — это содержимое самих отчётов. Там же ожидаемо срабатывают блокеры «report data in production» и данных CS2 (WEB-B6) | Сканер не ослаблен. Решение — на Stage 21 вместе с режимами отчётов: включить `study_kpis` или утвердить материалы с этим текстом |
| O-4 | В отчётах dtp, hs-duels, long-term, panoramas, voting2018, waste и wasteRussia файл `data/manifest.json` не загружается страницей, поэтому объявлен `not_published`. В coronavirus он доступен для скачивания в разделе методологии и объявлен материалом | Не публиковать служебные файлы без необходимости. Владелец может перевести файл в `materials` |

## 4. Прогоны

| Набор | Результат |
|---|---|
| Q-Stat pytest, весь набор с генерацией скриншотов | ****660 passed, 0 failed, 0 skipped**** (§4.1) |
| из них прежние 609 тестов | все прошли; один тест переведён на новый интерфейс без изменения утверждения |
| `tests/test_stage20c.py` | 33 passed (30 + 3 Apache в Docker) |
| `tests/e2e/test_stage20c_ui.py` (3 движка) | 18 passed; на `000d535` детерминированный тест падает в 3/3 движках |
| `.\check-site.cmd all` | local: 363 файла, 113 страниц, 0 ошибок; production: 194 файла, 121 страница, 0 ошибок |
| `.\check-site.cmd staging https://new.q-stat.ru` | 194 файла, 121 страница, 0 ошибок |
| `python -m src.site.migrate --check` | 77 файлов, 0 изменений |
| `python -m src.site.apache_check --profile production` / `staging` / `staging --auth` | 550/550 и 550/550; канарейки 20/20 (410); X-Robots-Tag 14/14; Basic Auth 14/14 |
| staging со всеми 9 интерактивами (временная копия политики) | 0 страниц без noindex; 550/550; X-Robots-Tag 21/21; Basic Auth 21/21 |
| Воспроизводимость сайта | local 363, production 194, staging 194 файла: две сборки побайтно одинаковы (`MANIFEST.json`) |
| Воспроизводимость конвейеров отчётов (`rebuild_review.py`, копия) | 8/8: нормализованная разница пуста; относительно закоммиченных данных — как на Stage 20b (`manifest.json` coronavirus и dtp) |
| Текущий production относительно `000d535` | побайтно равен, кроме `.htaccess` (S20B-02) |
| Диагностика Codex (копии, доказательства ревьюера не перезаписаны) | `controls_review.py` (адаптирован под `--confirm`), `o1_painter_review.py`, `firefox_stress.py` (+ Chromium и WebKit), `firefox_uninstrumented.py`, `coronavirus_review.py`, `apache_review.py` — см. §2 и `apache_review.py`: 550/550 в production и staging, вложенный `/assets/error_log` → 410 (было 200), канарейки не отдаются, Basic Auth: 401 → 200 |
| Проверка утечек | изменённые файлы: 0 совпадений (секреты, локальные пути, личные идентификаторы, названия команд и ники из полной сборки CS2) |
| CS2 pytest (окружение ревью с pandas) | **72 passed, 41 skipped** — без изменений; см. §5 |
| CS2 пины | `manifest.json` трёх вариантов в `release/` совпадают с `cs2_source.json`; репозиторий на `ee917ac`, рабочая копия чистая |

### 4.1 Q-Stat pytest

`.venv\Scripts\python.exe -m pytest -q` (весь набор, включая 43 теста генерации скриншотов, e2e в трёх движках и Apache-стенд в Docker) — **660 passed** за 20 мин 32 с. Сравнение идентификаторов с JUnit Codex Stage 20b: все **609/609** прежних тестов присутствуют и проходят, добавлено **51**: 33 в `test_stage20c.py` и 18 в `test_stage20c_ui.py`. Скриншоты, которые пересоздаёт набор, возвращены к закоммиченному состоянию: визуальная приёмка не входит в Stage 20c.

Промежуточный полный прогон показал 659 passed и 1 failed: штатный сканер секретов (`test_security.py`) принял имя переменной одноразового пароля Basic Auth в `apache_check.py` за присваивание пароля. Переменная переименована, сканер не менялся. После этого — 660 passed.

Изменённые существующие тесты: `test_stage20a.py::test_s20_01_shared_and_report_files_need_approval` — вызов `--approve-report` дополнен `--confirm technical --confirm materials`, потому что без них команда теперь только пробный прогон. Проверяемое утверждение `unapproved file in report` не изменилось. Других изменений существующих тестов нет, тесты не удалялись.

## 5. CS2: 41 пропущенный тест

Состав тот же, что на Stage 20a и Stage 20b. В рабочей копии CS2 нет `data/raw/` и `data/private/`: исходные выгрузки и таблица реальных имён хранятся у владельца вне Git. Подменять их искусственными данными нельзя.

| Файл | Пропущено | Причина |
|---|---|---|
| `test_marts_integration.py` | 17 | конвейер не собран (витрины из `data/raw/`) |
| `test_team_classification.py` | 12 | конвейер не собран |
| `test_roster_anomalies.py` | 8 | конвейер и аудит составов не запускались |
| `test_io_utils.py` | 2 | `config/team_aliases_review.csv` строится из `data/raw/` |
| `test_privacy.py` | 2 | нет `data/raw/` и `data/private/` |
| **Итого** | **41** | |

## 6. Контрольные коммиты для Stage 20d

- Q-Stat: коммит Stage 20c в ветке `stage-2/coronavirus-mvp` (родитель `000d535`). Хеш указан в итоговом сообщении Stage 20c, в `git log` и в памяти проекта: коммит не может содержать собственный хеш.
- CS2: `ee917ac` (`feature/qstat-modernization`) — без изменений.

**Статус: FIXES-COMPLETE / OWNER-HOLD.** Следующий этап — Stage 20d, независимая проверка Codex. Stage 21 не начинается.
