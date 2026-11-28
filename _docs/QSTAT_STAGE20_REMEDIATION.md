# Q-Stat — Stage 20a: устранение замечаний независимого ревью

Дата: 2026-11-28. Статус: **FIXES-COMPLETE / OWNER-HOLD**. Следующий шаг — повторное независимое ревью (Codex).

Исходное ревью: `C:\dev\_reviews\q-stat\stage20` (QSTAT_FINDINGS.md, findings.json; ревью выполнено на коммитах Q-Stat `253d6ff` и CS2 `ee917ac`). Машиночитаемая матрица: [`qstat_stage20_remediation_matrix.json`](qstat_stage20_remediation_matrix.json).

Все исправления имеют статус **FIXED_PENDING_INDEPENDENT_REVIEW**. Ни одно замечание не закрыто: закрытие — только по итогам повторного ревью. Собственная проверка Stage 20a не заменяет независимую.

## 1. Сводка

| ID | Важность | Замечание (Codex) | Статус | Ключевое подтверждение |
|---|---|---|---|---|
| S20-01 | High | Статические ресурсы публикуются без записи в политике | FIXED_PENDING_INDEPENDENT_REVIEW | `site_review.py` Codex: `unapproved_static_copied = false`; 4 негативных теста |
| S20-02 | High | Восемь 301 ведут на несуществующие адреса | FIXED_PENDING_INDEPENDENT_REVIEW | Apache-стенд: 550/550 строк карты (production и staging); `apache_review.py` Codex: 0 расхождений |
| S20-03 | High | Включение интерактива CS2 подставляет локальный вариант full | FIXED_PENDING_INDEPENDENT_REVIEW | 6 негативных и 2 позитивных сценария; `full` в публичной сборке невозможен |
| S20-04 | Medium | Поисковый индекс содержит тексты обновлений, ожидающих утверждения | FIXED_PENDING_INDEPENDENT_REVIEW | тестовая строка отсутствует в HTML/JSON/RSS production; `site_review.py`: `[]` |
| S20-05 | Medium | Кнопка выходит за границу мобильного окна | FIXED_PENDING_INDEPENDENT_REVIEW | Chromium, Firefox, WebKit: 320/360/390 px, RU/EN, 5 разделов — `scrollWidth = ширина окна` |
| S20-06 | Medium | В интегрированный отчёт копируется манифест исходного пакета | FIXED_PENDING_INDEPENDENT_REVIEW | `cs2.verify_integrated() == []`; upstream-манифест сохранён побайтно |
| S20-07 | Medium | Команды подготовки staging и проверки public завершаются ошибкой | FIXED_PENDING_INDEPENDENT_REVIEW | `.\check-site.cmd staging https://new.q-stat.ru` — 0 ошибок |
| S20-08 | Low | Скрытый материал всё равно получает публичные обложки | FIXED_PENDING_INDEPENDENT_REVIEW | `site_review.py`: обложек и страницы нет; тест со скрытым постом |
| S20-09 | Low | Для устаревшего маршрута SQL статус 403 вместо 410 | FIXED_PENDING_INDEPENDENT_REVIEW | Apache: `/u946446_q-stat.sql` → 410, тело канарейки не отдаётся |
| S20-10 | Informational | Текущее время меняет метаданные повторных генераций | FIXED_PENDING_INDEPENDENT_REVIEW (оценено отдельно: решение — документированная нормализация) | 8 конвейеров: нормализованная разница пуста |

Ограничения Stage 20a соблюдены: новых функций и редизайна нет; исторические данные и рейтинги CS2 не менялись; проверки публикации не ослаблены (добавлены новые); лицензионные блокеры, решение владельца по CS2 (`card`) и блокер WEB-B6 сохранены; архив WordPress и действующий q-stat.ru не затрагивались; FTP, push, merge не выполнялись; визуальная приёмка владельцем не отмечена; к Stage 21 не переходили. Репозиторий CS2 **не менялся** (изменения не потребовались).

## 2. Замечания

### S20-01 · High · Статические ресурсы публикуются без записи в политике

- **Причина.** Публичная ветка `build.py` копировала весь `site/static/`, а при `mode = "full"` — рекурсивно `web/assets`, `web/components` и каталог отчёта. Политика публикации описывала материалы и отчёты, но не файлы.
- **Изменения.** Явный перечень ресурсов с SHA-256 — `site/release_assets.toml` (разделы `static`, `shared`, `interactive`, `reports`); хеш считается по содержимому с LF, чтобы `core.autocrlf` не менял его. Модуль `src/site/assets.py`: в production и staging копируются только утверждённые файлы; изменённый утверждённый файл, отсутствующий утверждённый файл, отчёт `full` без утверждённого перечня и новый файл в утверждённом отчёте останавливают сборку (`SystemExit`). Неутверждённые файлы `site/static` исключаются и перечисляются в `build.json → excluded_unapproved`. Утверждение — явной командой: `python -m src.site.assets --approve <раздел> <путь>` / `--approve-report <id>`. Новая проверка `check.public_inventory_errors`: каждый файл публичной сборки должен быть объяснён (страница из `pages.json`, служебный файл, утверждённый ресурс, файл интегрированного манифеста CS2, разрешённые медиа, обложка опубликованного материала). Локальная сборка владельца не изменилась.
- **Файлы.** `site/release_assets.toml` (новый), `src/site/assets.py` (новый), `src/site/build.py`, `src/site/check.py`.
- **Тесты.** `tests/test_stage20a.py`: `test_s20_01_unapproved_static_file_is_not_published`, `test_s20_01_changed_approved_file_stops_the_public_build`, `test_s20_01_shared_and_report_files_need_approval`, `test_s20_01_check_rejects_unexplained_files`.
- **Повторная проверка.** Канарейка в `site/static` отсутствует в production и в любом текстовом файле сборки, присутствует в local. Изменённый `site.css` — сборка остановлена. Отчёт `full` без перечня — остановлена; посторонний файл в утверждённом отчёте — остановлена. Посторонние файлы в готовой сборке — ошибки проверки. Скрипт Codex `site_review.py` (запущен из копии): `unapproved_static_copied = false`.
- **Доказательства.** pytest (§4); `site_review.py` → `policy_canary`.
- **Ограничения.** Перечень фиксирует происхождение и неизменность файла, но не оценивает его содержание — утверждение остаётся решением человека. Медиа `wp-content/uploads` регулируются существующей политикой медиа (WEB-B4), а не перечнем ресурсов.

### S20-02 · High · Восемь 301 ведут на несуществующие адреса

- **Причина.** В подстановке `RewriteRule` последовательности `%D0`, `%B8` и т. п. из закодированного кириллического адреса Apache трактует как обратные ссылки `%N` на `RewriteCond` — пары «% + цифра» исчезали. Query-редиректы без флага `NE` повторно экранировали `%` в `%25`. Кириллический каталог без завершающего слеша mod_dir перенаправлял с раскодированными байтами в `Location`. Генератор `.htaccess` не проверялся на настоящем Apache.
- **Изменения.** `redirects.subst()` экранирует `\`, `%`, `$` в подстановках; флаг `NE` у всех правил с закодированными адресами (`[R=301,L,QSD,NE]` для query); правило добавления слеша по исходной строке запроса (`%{THE_REQUEST}`), чтобы `Location` оставался закодированным; правила HTTPS/хоста — внутри `<IfDefine QSTAT_HOST_RULES>` (на хостинге не активны; на стенде включаются ключом `-D`), канонический хост — хост базового адреса сборки. Локальный стенд: `tools/apache-stand/qstat.conf` и `python -m src.site.apache_check --profile production|staging` — официальный образ `httpd:2.4`, закреплённый по дайджесту (`sha256:eef26a14…0959`, Apache 2.4.71), сборка монтируется только на чтение, проверяются **все 550 строк** карты URL, включая 2 строки хоста (через заголовки `X-Forwarded-Proto: http` и `Host: www.<хост>`), цепочки до 6 шагов, циклы, точный путь `Location`.
- **Файлы.** `src/site/redirects.py`, `src/site/apache_check.py` (новый), `tools/apache-stand/qstat.conf` (новый), `tests/test_site.py` (адаптирован `test_htaccess_template`).
- **Тесты.** `test_s20_02_substitutions_are_literal`, `test_s20_02_s20_09_url_map_on_apache` (маркер `apache`; пропускается только при отсутствии Docker-образа), существующие тесты резолвера.
- **Повторная проверка.** Стенд, production: **550 / 550**; staging (`https://new.q-stat.ru`): **550 / 550**. Матрица (`обработка:первый ответ`): `redirect_301:301` 137 (135 редиректов + 2 строки хоста), `gone_410:410` 14, `gone_410:404` 132 (медиа без прав — 404 утверждён владельцем), `drop_404:404` 143, `keep:200` 73, `keep:301` 2 (архивы 2016 → 2018, WEB-D3), `keep:404` 30, `keep_rewrite:200` 2, `new:200` 17. Кириллица в нижнем и верхнем регистре кодирования — 200; без слеша — 301 на закодированный адрес и затем 200; query сохраняется. Скрипт Codex `apache_review.py` против стенда: 548 строк (2 строки хоста скрипт пропускает), `first_or_final_mismatches = []`, `location_path_differences = []` (было 8).
- **Ограничения.** **Локальный Apache не подтверждает совместимость с WebHost1** (версия, модули, прокси TLS, `AllowOverride` хостинга не проверены) — проверки WEB-O1…O8 на тестовом поддомене остаются. Выбор способа принудительного HTTPS на хостинге (панель или правила) — решение владельца после WEB-O.

### S20-03 · High · Включение интерактива CS2 подставляет локальный вариант full

- **Причина.** `reports.cs2_files` брал `local_variant` из `cs2_source.json` (это `full`) и игнорировал поле `variant` политики; `cs2.verify` не сравнивал вариант в манифесте с запрошенным.
- **Изменения.** Для публичных профилей вариант берётся только из политики и обязан входить в `cs2.PUBLIC_VARIANTS = ("teams-pseudonymized", "aggregated")`; `full`, неизвестный или отсутствующий вариант, отсутствующая закреплённая сборка — остановка. `cs2.verify(variant)` требует совпадения варианта в манифесте; `cs2.files(..., public=True)` дополнительно проверяет флаги приватности манифеста. Автоматического перехода к более полной версии нет: local использует `local_variant`, публичные — только явно указанный вариант. Жёсткая проверка `check.py` («local-only path in production: reports/cs2-tournament/data.js») **сохранена** — блокер WEB-B6 по-прежнему не даёт production-сборке с данными CS2 пройти проверку. Политика владельца (`cs2-tournament: mode = "card"`) не менялась; тесты используют временные копии политики.
- **Файлы.** `src/site/reports.py`, `src/site/cs2.py`.
- **Тесты.** `test_s20_03_public_cs2_uses_exactly_the_approved_variant[teams-pseudonymized|aggregated]` (данные побайтно равны закреплённому варианту, ни одно значение данных не совпадает с реальными названиями команд из `full`, в `aggregated` нет игроков; проверка production сообщает только о блокере CS2), `test_s20_03_full_or_unknown_variant_is_rejected[full|None|something-else]`, `test_s20_03_missing_or_tampered_artifact_stops_the_build`, `test_s20_03_manifest_variant_must_match`, `test_s20_03_production_policy_keeps_the_card`.
- **Повторная проверка.** Все сценарии проходят; реальные названия команд в тест не записываются (берутся во время теста из локальной сборки `full`).
- **Ограничения.** Псевдонимизация не устраняет риск повторной идентификации внутри организации (CS2-D6, CS2-D7); публикация CS2 по-прежнему заблокирована (WEB-B6).

### S20-04 · Medium · Поисковый индекс содержит тексты обновлений, ожидающих утверждения

- **Причина.** Поисковая запись исследования собиралась из всех текстовых полей карточки без учёта `update_blocks` и `study_kpis`.
- **Изменения.** `build.study_search_text()` включает блоки обновления, изменения и период данных только при `update_blocks()`, ключевые показатели — только при `study_kpis()`. Новая проверка `check.unapproved_text_errors`: тексты, удерживаемые политикой, ищутся во всех HTML, JSON, XML, JS и TXT публичной сборки (в том числе в JSON-экранированном виде).
- **Файлы.** `src/site/build.py`, `src/site/check.py`.
- **Тесты.** `test_s20_04_withheld_update_text_absent_everywhere`: уникальная строка в `update` исследования отсутствует во всех файлах production, присутствует в local (страница и индекс); после `update_blocks = true` во временной политике — появляется в индексе production.
- **Повторная проверка.** Проходит; `site_review.py` Codex: `studies_with_unapproved_update_in_search = []`.
- **Ограничения.** Проверка пропускает фрагменты короче 13 символов и показатели без цифр (иначе совпадения с названиями регионов и категорий давали ложные ошибки).

### S20-05 · Medium · Кнопка выходит за границу мобильного окна

- **Причина.** В блоке `@media (max-width: 560px)` строка слайдера (`.qs-slider`: подпись, ползунок, кнопки `qs-btn`) не переносилась, подпись имела минимальную ширину. При расширенной проверке Stage 20a найдена вторая причина того же дефекта: длинный URL в ссылке на источник JHU в разделе «Данные и методология» не переносился (320 px, Chromium и WebKit).
- **Изменения.** В том же мобильном блоке `web/assets/css/qstat.css`: `.qs-slider { flex-basis: 100%; flex-wrap: wrap; }`, `.qs-slider__label { min-width: 0; flex: 1 1 100%; }`, `.qs-card p, .qs-card li { overflow-wrap: break-word; }`. Хеш `qstat.css` повторно утверждён в `release_assets.toml`.
- **Файлы.** `web/assets/css/qstat.css`, `site/release_assets.toml`.
- **Тесты.** `tests/e2e/test_stage20a_ui.py`: `test_s20_05_coronavirus_fits_narrow_phones[chromium|firefox|webkit × ru|en]` — 320/360/390 px, все 5 разделов, `scrollWidth ≤ ширины окна`, каждая видимая `qs-btn` целиком в окне и получает фокус с клавиатуры; `test_s20_05_all_reports_fit_320[...]` — 8 отчётов × RU/EN при 320 px. Отсутствие движка — ошибка, а не пропуск.
- **Повторная проверка.** 9 / 9 (три запуска подряд). Движки: Playwright 1.65.2 — Chromium 159.0.8154.6, Firefox 159.0, WebKit 27.2. До исправления воспроизведено: `scrollWidth` 381–389 при 320/360. `browser_detail.py` Codex: переполнение при 360 px — 0 элементов во всех трёх движках (было 381/381/389).
- **Ограничения.** Движки Playwright — не реальные устройства iOS/Android; визуальная приёмка владельцем (WEB-U1) не выполнялась.

### S20-06 · Medium · В интегрированный отчёт копируется манифест исходного пакета

- **Причина.** `cs2.files` копировал upstream `manifest.json` без изменений, хотя `index.html` переписывается, а три файла `vendor/` заменяются общей копией — манифест не описывал распространяемое дерево.
- **Изменения.** Upstream-манифест сохраняется побайтно как `upstream-manifest.json` (provenance). `manifest.json` генерируется для интегрированного дерева: каждый файл с SHA-256, `provenance` (SHA-256 upstream-манифеста = пин в `site/content/cs2_source.json`), `transformations` (что изменено в `index.html`), `shared_files` (vendor-файлы → `/assets/vendor/...` с хешами). `cs2.verify_integrated(dir)` сверяет дерево с манифестом; вызывается `check-site.cmd local`.
- **Файлы.** `src/site/cs2.py`, `src/site/check.py`, `tests/test_site_reports.py` (адаптирован `test_cs2_pinned_bundle_in_local_build`).
- **Тесты.** `test_s20_06_integrated_manifest_matches_distributed_files` (в т. ч. подмена `index.html` и лишний файл обнаруживаются).
- **Повторная проверка.** `verify_integrated == []`; `upstream_manifest_sha256` = пин. `site_review.py` Codex: `cs2_embedded_manifest_differences = ["manifest.json"]` — единственное расхождение — сам манифест (файл не может содержать собственный хеш; `verify_integrated` это учитывает). Было: расхождение `index.html` и трёх vendor-файлов.
- **Ограничения.** Скрипт Codex сравнивает все файлы каталога с перечнем манифеста и поэтому всегда покажет `manifest.json`; при повторном ревью это ожидаемо.

### S20-07 · Medium · Команды подготовки staging и проверки public завершаются ошибкой

- **Причина.** Документация ссылалась на несуществующий профиль `public` и ключ `--staging`; профиля staging не было.
- **Изменения.** Профиль `staging` (`dist/staging`): содержание production + `noindex, nofollow` на всех страницах, `robots.txt: Disallow: /`, `Header always set X-Robots-Tag "noindex, nofollow"`, закомментированный шаблон Basic Auth. `build-site.cmd` и `check-site.cmd` принимают второй аргумент — базовый адрес (canonical, Open Graph, цели редиректов, правила хоста стенда). Проверка staging: noindex на каждой странице, robots, заголовок. Документация исправлена (`QSTAT_WEBHOST1_DEPLOYMENT_PLAN.md`, `QSTAT_PUBLICATION_BLOCKERS.md`, `ROADMAP.md`, `QSTAT_WEBSITE_ARCHITECTURE.md`); в плане размещения заодно исправлен повреждённый символ в команде (`.\build-site.cmd`).
- **Файлы.** `src/site/config.py`, `content.py`, `render.py`, `build.py`, `check.py`, `serve.py`, `redirects.py`, `apache_check.py`, `build-site.cmd`, `check-site.cmd`, документы выше.
- **Тесты.** `test_s20_07_staging_profile`, `test_s20_07_documented_commands_exist`.
- **Повторная проверка.** Буквально из инструкции: `.\build-site.cmd staging https://new.q-stat.ru` и `.\check-site.cmd staging https://new.q-stat.ru` — 194 файла, 121 страница, **0 ошибок**; canonical → `https://new.q-stat.ru/`. Apache-стенд staging: 550 / 550, ответы содержат `X-Robots-Tag: noindex, nofollow`.
- **Ограничения.** Поддомен и пароль на каталог создаются владельцем в панели хостинга; загрузка не выполнялась.

### S20-08 · Low · Скрытый материал всё равно получает публичные обложки

- **Причина.** Обложки и OG-изображения генерировались для всех постов независимо от режима публикации.
- **Изменения.** Генерация пропускается при `post_mode == "hidden"`; `public_inventory_errors` сообщает о производных файлах неопубликованных материалов.
- **Файлы.** `src/site/build.py`, `src/site/check.py`.
- **Тесты.** `test_s20_08_hidden_post_has_no_derived_files` — синтетический скрытый пост во временной копии контента: нет страницы, обложек, OG, записи поиска, RSS, sitemap; в local всё есть.
- **Повторная проверка.** Проходит; `site_review.py` Codex: `unapproved_post_page_present = false`, `unapproved_post_covers_present = []`.
- **Ограничения.** Нет.

### S20-09 · Low · Для одного устаревшего маршрута SQL статус 403 вместо 410

- **Причина.** `.htaccess` закрывал исходные и служебные файлы через `<FilesMatch> Require all denied` (403), тогда как карта URL и резолвер обещали 410.
- **Изменения.** `RedirectMatch gone` для расширений исходных/резервных файлов и `/error_log` внутри `<IfModule mod_alias.c>` (ответ до чтения файла); при отсутствии mod_alias — прежний запрет (403). Резолвер `redirects.GONE` дополнен тем же шаблоном.
- **Файлы.** `src/site/redirects.py`.
- **Тесты.** `test_s20_09_sources_and_dumps_are_gone`, `test_s20_02_s20_09_url_map_on_apache` (канарейка `u946446_q-stat.sql` кладётся в копию корня стенда).
- **Повторная проверка.** Apache: `/u946446_q-stat.sql` → 410 со стандартной страницей ошибки, содержимое канарейки не отдаётся; вложенный `/assets/x.sql` → 410; `/error_log` → 410.
- **Ограничения.** Если на хостинге нет mod_alias, ответ будет 403 (файл всё равно не отдаётся) — проверить в WEB-O.

### S20-10 · Informational · Текущее время меняет метаданные повторных генераций (оценено отдельно)

- **Оценка.** Конвейеры отчётов (`src/<отчёт>/build.py`) пишут момент запуска в `meta.json` (`built`) и в `manifest.json` (`built` и хеш `meta.json`). Аналитические файлы детерминированы. Сайт и экспорт CS2 используют фиксированные даты и повторяются побайтно. Дефектом воспроизводимости это не является; изменение пяти–восьми конвейеров ради метки времени — функциональное изменение вне задачи. **Решение:** документированная политика нормализации, без изменения конвейеров.
- **Изменения.** `src/common/reproducibility.py`: политика (метка `built` информационная) и функции `normalized_digest()` / `equivalent()` — два запуска эквивалентны, если файлы совпадают побайтно после удаления `built` и записей `meta.json`/`manifest.json` из перечня манифеста.
- **Тесты.** `test_s20_10_normalised_comparison` (различие только во времени — эквивалентны; различие в данных — обнаруживается).
- **Повторная проверка.** Все 8 конвейеров запущены дважды во временные каталоги (копия `rebuild_review.py` Codex + `equivalent()`): побайтные различия только `meta.json` и `manifest.json`, нормализованная разница **пуста** у всех восьми. Сайт: две сборки local и production — `repeat_differences = []`, `manifest_differences = []` (`site_review.py`). CS2: каждый из трёх вариантов экспортирован дважды — побайтно одинаково, совпадает с `release/` и с пинами манифестов в `cs2_source.json`.
- **Ограничения.** Для coronavirus и dtp сравнение с установленными в `web/reports/*/data` файлами показывает `manifest.json` — в установленном манифесте есть `geo.json`, который скрипт ревью исключает из выборки; данные совпадают.

## 3. Новые наблюдения Stage 20a (не замечания Codex; не исправлялись)

| ID | Наблюдение | Воспроизведение | Решение |
|---|---|---|---|
| O-1 | coronavirus в Firefox: при переключении разделов быстрее ~0,4 с при переходе на «Смертность» ECharts выдаёт `TypeError: can't access property "layerStack", t is null` (гонка освобождения графика). Предшествует Stage 20a: воспроизводится и со стилями из `253d6ff`. В Chromium и WebKit не наблюдалось | Playwright Firefox, 320–390 px: `location.hash` = overview → compare → waves → mortality с паузой 350 мс | Вне объёма Stage 20a (только замечания ревью). Передаётся на повторное ревью и владельцу. Тест S20-05 ждёт 1,2 с на раздел, чтобы проверять вёрстку, а не эту гонку |
| O-2 | Скрипт `browser_review.py` Codex изредка фиксирует `Load failed` / `Failed to fetch` на разных страницах | Наблюдалось и в исходном прогоне Codex (на других страницах) | Прерванные запросы при переходе на тестовом stdlib-сервере; не дефект сайта |

## 4. Прогоны

| Набор | Результат |
|---|---|
| Q-Stat pytest, весь набор кроме генерации скриншотов (`-m "not screenshots"`) | **566 passed, 0 failed** (§4.1) |
| `tests/test_stage20a.py` | 21 passed |
| `tests/e2e/test_stage20a_ui.py` (3 движка) | 9 passed |
| `.\check-site.cmd all` | local: 363 файла, 113 страниц, 0 ошибок; production: 194 файла, 121 страница, 0 ошибок |
| `.\check-site.cmd staging https://new.q-stat.ru` | 194 файла, 121 страница, 0 ошибок |
| `python -m src.site.migrate --check` | 77 файлов, 0 изменений |
| `python -m src.site.apache_check --profile production` / `--profile staging` | 550 / 550 и 550 / 550 |
| Диагностика Codex (копии в рабочем каталоге, доказательства ревьюера не перезаписаны): `site_review.py`, `apache_review.py`, `browser_review.py`, `browser_detail.py`, `rebuild_review.py` | см. §2 |
| CS2 pytest (окружение ревью с pandas) | **72 passed, 41 skipped** — совпадает с Codex; см. §5 |
| CS2 экспорт ×2, 3 варианта | побайтно одинаково, = `release/`, = пины |

### 4.1 Q-Stat pytest

`.venv\Scripts\python.exe -m pytest -q -m "not screenshots"` — **566 passed, 0 failed**, 43 deselected (генерация скриншотов), 12 мин 37 с; включает 21 тест `test_stage20a.py` (в т. ч. Apache-стенд в Docker) и 9 кросс-браузерных e2e.

Изменённые существующие тесты (контракт изменился намеренно): `test_site.py::test_htaccess_template` — правила хоста допустимы только внутри `<IfDefine QSTAT_HOST_RULES>`; `test_site_reports.py::test_cs2_pinned_bundle_in_local_build` — побайтно сравнивается `upstream-manifest.json`, интегрированный манифест проверяется `verify_integrated`. `tests/e2e/conftest.py`: один экземпляр Playwright на сессию (второй `sync_playwright()` внутри первого невозможен).

## 5. CS2: 41 пропущенный тест

Окружение: `.venv` каталога ревью (pandas), репозиторий CS2 на `ee917ac`. В рабочей копии **нет** `data/raw/` и `data/private/` (исходные выгрузки и таблица реальных имён хранятся у владельца вне Git), поэтому промежуточные витрины конвейера не строятся. Подменять их искусственными данными запрещено заданием — пропуски сохранены.

| Файл | Пропущено | Причина (из теста) | Что нужно для запуска |
|---|---|---|---|
| `test_marts_integration.py` | 17 | конвейер не собран (витрины `build_*.py`) | `data/raw/` и `pipeline/run_pipeline.ps1` |
| `test_team_classification.py` | 12 | конвейер не собран | то же |
| `test_roster_anomalies.py` | 5 | конвейер не собран (`mart_team_summary`) | то же |
| `test_roster_anomalies.py` | 3 | `pipeline/audit_team_rosters.py` не запускался | конвейер + аудит составов |
| `test_io_utils.py` | 2 | `config/team_aliases_review.csv` не публикуется (строится из `data/raw/`) | приватные данные |
| `test_privacy.py` | 2 | нет `data/raw/` и `data/private/` — список известных идентификаторов пуст, скан был бы пустым | приватные данные |
| **Итого** | **41** | | |

Тесты, не зависящие от приватных данных (модернизация v2, экспорт, интерфейс, раздел «О проекте», JS-логика дашборда), проходят: 72.

## 6. Контрольные коммиты для повторного ревью

- Q-Stat: см. итоговое сообщение Stage 20a (коммит в ветке `stage-2/coronavirus-mvp`, родитель `253d6ff`).
- CS2: `ee917ac` (`feature/qstat-modernization`) — без изменений на Stage 20a.

**Статус: FIXES-COMPLETE / OWNER-HOLD.** Следующий этап — повторное независимое ревью Codex; Stage 21 не начинается.
