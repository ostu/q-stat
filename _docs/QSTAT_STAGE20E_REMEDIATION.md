# Q-Stat — Stage 20e: финальные целевые исправления

Дата: 2026-11-28. Статус: **FIXES-COMPLETE / OWNER-HOLD**. Следующий шаг — независимая повторная проверка Codex.

Исходные материалы — `C:\dev\_reviews\q-stat\stage20d`: QSTAT_FINAL_REMEDIATION_REVIEW.md, QSTAT_FINDINGS_VERIFICATION.md, QSTAT_REGRESSION_RESULTS.md, QSTAT_RELEASE_READINESS.md, findings_verification.json, доказательства `*_evidence.json` и диагностические скрипты. Ревью выполнено на коммитах Q-Stat `fcc9617` и CS2 `ee917ac`. Машиночитаемая матрица — [`qstat_stage20e_remediation_matrix.json`](qstat_stage20e_remediation_matrix.json).

Открыты три дефекта: S20-01 (High), S20-06 (Medium), S20B-02 (Low). Все три исправления — **FIXED_PENDING_INDEPENDENT_REVIEW**. Закрытые Codex дефекты S20-04, S20-07, S20B-01 не пересматривались; их проверки сохранены и прошли повторно. По указанию владельца:
- O-3 оставлено для Stage 21;
- O-4 — штатное исключение непубликуемых манифестов.

## 1. Сводка

| ID | Важность | Остаток после Stage 20d | Статус | Ключевое подтверждение |
|---|---|---|---|---|
| S20-01 | High | Глобальный `[interactive]` принимал файл из `not_published` другого отчёта и публиковал его | FIXED_PENDING_INDEPENDENT_REVIEW | Сценарий Codex: утверждение отклонено с указанием файла и обоих правил, файл не опубликован; конфликт, внесённый вручную, останавливает сборку до записи; 22 теста |
| S20-06 | Medium | `verify_integrated` доверял адресу из проверяемого манифеста; без интегрированного манифеста проверка молча пропускалась | FIXED_PENDING_INDEPENDENT_REVIEW | Сценарий Codex во всех трёх профилях: отсутствие манифеста и перенаправленный адрес — ошибки; 11 тестов |
| S20B-02 | Low | Без mod_alias файлы в `.git`, `.svn`, `.hg` отдавались с кодом 200 | FIXED_PENDING_INDEPENDENT_REVIEW | Apache без mod_alias: 22/22 и 36/36 путей → 410 без содержимого; 550/550 маршрутов со стандартными модулями и без mod_alias; без mod_rewrite — отказ (500) |

Ограничения соблюдены:
- новых функций нет, остальные компоненты не перерабатывались;
- проверки только усилены;
- блокеры, политика владельца (`publication_policy.toml`), `release_assets.toml` и исторические данные не менялись;
- push, merge и FTP не выполнялись, действующий сайт не затрагивался;
- доказательства Codex не перезаписаны: скрипты запускались из копий.

Репозиторий CS2 **не менялся**.

## 2. Дефекты

### S20-01 · High · Явный запрет публикации имеет приоритет над любым разрешением

- **Первопричина.** Разрешения проверялись в разных местах, и каждое место знало только свой механизм. Поотчётное утверждение (`--approve-report`) учитывало декларацию отчёта, а глобальная команда `--approve shared|interactive <путь>` принимала **любой** существующий файл. Сборка копировала весь `[interactive]`, как только хотя бы один отчёт был `full`. Поэтому `not_published` отчёта dtp и режим `card` этого отчёта не мешали глобальному списку опубликовать `reports/dtp/data/manifest.json`. Единого правила приоритета и проверки путей на каноничность не было.
- **Исправление.** Одна функция `assets.permission_errors()` для всех механизмов:
  - команда `--approve` проверяет кандидата перед записью;
  - `--approve-report` — тоже перед записью;
  - публичная сборка вызывает `ensure_permissions()` **первым действием**, до генерации страниц и до очистки `dist`;
  - `check-site` добавляет конфликты как ошибки `permission conflict`;
  - `--status` печатает их как `CONFLICT`.

  Правила, в порядке приоритета:
  1. **Явный запрет побеждает.** `not_published` любого отчёта отменяет любое разрешение: в `[shared]`, `[interactive]`, `[reports.<id>.*]`, а также объявление файла публикуемым в декларации другого отчёта. Сравнение точное и без учёта регистра, потому что файловая система Windows регистр не различает.
  2. **Глобальные разделы — закрытые списки.** `[shared]` — только `assets/css/qstat.css` и `components/theme-boot.js`. `[interactive]` — только три файла `assets/vendor/echarts/`. `[static]` — только канонические пути внутри `site/static`. Глобальное утверждение не может охватить файл отчёта или материал.
  3. **Поотчётное утверждение** содержит только объявленные файлы этого отчёта в объявленной части. Техническое утверждение не покрывает материал (ни свой, ни чужой), материалы утверждаются отдельно.
  4. **Неизвестное запрещено.** Неизвестные разделы, части и отчёты в `release_assets.toml` — ошибка.
  5. **Пути не нормализуются, а проверяются.** Неканонический путь (`..`, `./`, `//`, `\`, абсолютный, с диском, с пробелами или управляющими символами) отклоняется, поэтому обойти запрет другим написанием нельзя.

  Сообщение указывает файл и оба конфликтующих правила, например:
  `reports/dtp/data/manifest.json: approved in [interactive] but not_published of report 'dtp' — the explicit prohibition wins`.
- **Файлы.** `src/site/assets.py`, `src/site/build.py`, `src/site/check.py`.
- **Проверены все команды утверждения:**
  - `--approve static|shared|interactive`;
  - `--approve-report` (пробный прогон и `--confirm`);
  - `--status`;
  - ручная правка TOML (её ловят сборка и `check-site`).
- **Тесты** — `tests/test_stage20e.py`, всего 22:
  - `test_s20_01_real_approvals_and_declarations_have_no_conflict`;
  - `…_codex_global_interactive_cannot_approve_a_not_published_file` — исходный сценарий Codex;
  - `…_hand_edited_conflict_stops_the_build_before_anything_is_written` — предыдущий `dist` не тронут, файл не опубликован, `check-site` сообщает о конфликте;
  - `…_global_sections_are_closed_lists` — 4 случая;
  - `…_path_spelling_cannot_bypass_the_prohibition` — 8 написаний, в том числе другой регистр;
  - `…_per_report_approval_cannot_override_not_published`;
  - `…_technical_approval_does_not_cover_a_material`;
  - `…_declared_publishable_and_not_published_elsewhere`;
  - `…_unknown_sections_parts_and_reports_are_denied` — 3 случая;
  - `…_status_lists_conflicts`.
- **Сценарий Codex** (`controls_review.py`, копия): `global_approval_error` — отказ с двумя конфликтами (`not_published` и закрытый список), `excluded_material_emitted = false`, сообщений `dtp/data` у `check-site` нет. Остальные контроли S20-01 без изменений. Политика владельца не изменилась.
- **Ограничения.** Закрытые списки глобальных разделов заданы в коде (`GLOBAL_SCOPE`). Добавление новой общей библиотеки потребует его изменения — это сознательное решение в пользу запрета по умолчанию.

### S20-06 · Medium · Обязательная целостность встроенного CS2

- **Первопричина.**
  - Адрес общего файла брался из поля `replaced_by` проверяемого `manifest.json`. Если файл перенести и поменять адрес в манифесте, проверка находила файл по новому адресу и принимала его, хотя страница загружает ECharts по старому.
  - `check.py` запускал `verify_integrated` только при наличии `manifest.json`, поэтому его удаление делало проверку зелёной. Сама функция при отсутствии манифеста падала с `FileNotFoundError`.
- **Исправление.**
  - Доверие берётся только из пина (`cs2_source.json`) и правил Q-Stat: `shared_target()` — `vendor/<x>` из закреплённого пакета обслуживается как `/assets/vendor/<x>`; `ECHARTS_SRC` — адрес, с которого страница загружает ECharts. Тот же код используется при сборке.
  - `verify_integrated(directory, site_root, expected_variant)` проверяет:
    - **обязательность** `manifest.json`: отсутствие возвращает ошибку `integrated manifest.json missing`, нечитаемый манифест — ошибку;
    - upstream-манифест по хешу provenance **и** по пину **ожидаемого** варианта: для публичных профилей — вариант из политики, для local — из lock;
    - каждый общий файл по доверенному адресу с закреплённым SHA-256; `shared_files` установленного манифеста должен **точно** совпадать с доверенной картой, перенаправленный адрес — ошибка;
    - каждый обязательный файл закреплённой сборки: наличие, запись в манифесте, SHA-256 (кроме преобразуемого `index.html`); лишние и посторонние файлы;
    - адрес загрузки ECharts в `index.html`.
  - `check.cs2_integrity_errors()` во **всех** профилях. Если профиль публикует интерактивный CS2 (local — закреплённая сборка доступна; production и staging — политика `full`), пакет и манифест обязательны; отсутствие каталога — ошибка. Профиль без интерактива (сейчас production и staging: `card`) допускает только страницу-карточку `reports/cs2-tournament/index.html`; любой другой файл там проверяется как установленный пакет и без манифеста даёт ошибку.
  - Сборочная проверка пина (`cs2.verify`) не изменилась.
- **Файлы.** `src/site/cs2.py`, `src/site/check.py`.
- **Тесты** — `tests/test_stage20e.py`, всего 11:
  - `test_s20_06_missing_manifest_is_an_error[local|production|staging]` — удаление манифеста, затем всего пакета;
  - `…_codex_repointed_shared_address_is_detected[local|production|staging]`;
  - `…_several_related_fields_changed_together` — байты NOTICE, его адрес, хеш в `shared_files` и записи манифеста;
  - `…_required_file_removed_with_its_manifest_entry`;
  - `…_page_must_load_echarts_from_the_trusted_address`;
  - `…_installed_variant_must_be_the_approved_one` — подмена варианта целиком согласованным пакетом;
  - `…_card_profile_needs_no_package_but_rejects_leftovers`.

  Прежние тесты Stage 20a и 20c для CS2 не менялись и проходят.
- **Сценарий Codex** (`controls_review.py` и `gate_review.py`, копии), во всех трёх профилях:
  - `canonical_shared_missing_but_untrusted_path_repointed`: `["shared /assets/vendor/echarts/echarts.min.js", "shared_files differ from the trusted map …"]` (было `[]`);
  - `standalone_without_manifest`: без исключения; `check-site` сообщает `integrated manifest.json missing` (было `[]`);
  - `missing_integrated_manifest_local.after_absence_errors`: ошибка (было `[]`);
  - изменённый NOTICE, удалённый `app.js` и согласованная подмена NOTICE в манифесте обнаруживаются.
- **Ограничения.** Пин доверен постольку, поскольку доверен `site/content/cs2_source.json` в Git. Его изменение — решение владельца при обновлении сборки CS2.

### S20B-02 · Low · Защита служебных файлов без mod_alias

- **Первопричина.** Каталоги систем контроля версий закрывались только правилом `RedirectMatch` (mod_alias). Запасной механизм без mod_alias (`FilesMatch`) сравнивает лишь имя файла, а не путь каталога. Поэтому `.git/config`, `.svn/entries`, `.hg/requires` отдавались с кодом 200.
- **Исправление.**
  - Без mod_alias те же правила действуют через **mod_rewrite**: блок `<IfModule !mod_alias.c>` сразу после `RewriteBase`, перед всеми остальными правилами, с флагом `[G]` → 410. Он покрывает расширения исходников, дампов, логов и резервных копий, служебные имена, `~` в конце, каталоги `.git`, `.svn`, `.hg` на любой глубине, без учёта регистра.
  - Статусы совпадают с вариантом на mod_alias, поэтому вся карта URL (550 строк) одинакова в обеих конфигурациях.
  - mod_rewrite и так обязателен для `.htaccess` (карта URL). Без него Apache отвечает 500 на **любой** запрос — неподдерживаемая конфигурация блокируется, а не обслуживается.
  - Apache-стенд получил режим `--modules standard|no-alias|no-rewrite`. Фактический набор модулей читается через `httpd -M` и записывается в результат. Список синтетических канареек расширен до 36 и включает все 22 имени сценария Codex.
- **Файлы.** `src/site/redirects.py`, `src/site/apache_check.py`.
- **Тесты** — `tests/test_stage20e.py`:
  - `test_s20b_02_rewrite_fallback_covers_every_service_path`;
  - `…_rewrite_fallback_blocks_no_published_file` — ни один файл production и local не попадает под правила;
  - Apache `test_s20b_02_apache_with_and_without_mod_alias[production|staging × standard|no-alias]`: 550/550, все канарейки 410;
  - `test_s20b_02_apache_without_mod_rewrite_fails_closed`.

  Прежний тест `test_stage20a.py::test_s20_09_sources_and_dumps_are_gone` (наличие `<IfModule !mod_alias.c>`) не менялся и проходит.
- **Доказательства.**
  - `apache_check`: production со стандартными модулями — 550/550, 36/36; без mod_alias — 550/550, 36/36; без mod_rewrite — 40/40 запросов 500 без тела.
  - Копия `apache_full_review.py` Codex: `no_mod_alias` — 22/22 → 410 без содержимого (было 3 × 200); 550/550 в четырёх конфигурациях (обычные и интерактивные production и staging); Basic Auth 66/66.
- **Ограничения.** Локальный стенд не подтверждает WebHost1. Набор модулей хостинга проверяется на этапе WEB-O.

## 3. Наблюдения

| ID | Решение владельца (Stage 20e) | Состояние |
|---|---|---|
| O-3 | Оставить для Stage 21 | Без изменений: при включении всех интерактивов `check-site` по-прежнему сообщает о тексте `kpis` в словарях panoramas и CS2 (копия `gate_review.py` Codex) |
| O-4 | Штатное исключение непубликуемых манифестов | `not_published` теперь имеет приоритет над любым разрешением (S20-01) |

## 4. Прогоны

| Набор | Результат |
|---|---|
| Q-Stat pytest, весь набор с генерацией скриншотов | **700 passed, 0 failed, 0 skipped** (19 мин 49 с) |
| `tests/test_stage20e.py` | 40 passed (35 + 5 Apache в Docker): S20-01 — 22, S20-06 — 11, S20B-02 — 7 |
| `.\check-site.cmd all` и `.\check-site.cmd staging https://new.q-stat.ru` | local: 363 файла, 113 страниц, 0 ошибок; production: 194 / 121 / 0; staging: 194 / 121 / 0 |
| `python -m src.site.migrate --check` | 77 файлов, 0 изменений |
| Apache: `standard`, `no-alias`, `no-rewrite` | 550/550 + 36/36; 550/550 + 36/36; отказ 40/40 |
| Воспроизводимость | local 363, production 194, staging 194 файла: две сборки побайтно одинаковы (`MANIFEST.json`); копия `controls_review.py` Codex — `sha_reproducible = true` во всех трёх профилях |
| Текущий production относительно `fcc9617` | побайтно равен, кроме `.htaccess` (S20B-02) |
| Копии сценариев Codex 20d: `controls_review.py`, `gate_review.py`, `apache_full_review.py` | см. §2; метаданные S20-04 — 0/6/2/8 маркеров при флагах 00/10/01/11 (как у Codex) |
| Проверка утечек в изменённых файлах | 0 совпадений (секреты, локальные пути, личные идентификаторы, названия команд и ники из полной сборки CS2) |
| CS2 pytest | **72 passed, 41 skipped** — без изменений; репозиторий `ee917ac`, рабочая копия чистая. Пропуски — как в QSTAT_STAGE20C_REMEDIATION §5: нет `data/raw` и `data/private`, данные не подменялись |

### 4.1 Q-Stat pytest

`.venv\Scripts\python.exe -m pytest -q` — весь набор, включая 43 теста генерации скриншотов, e2e в трёх движках и Apache-стенд в Docker: **700 passed**. Сравнение идентификаторов с JUnit Codex Stage 20d: все **660/660** прежних тестов присутствуют и проходят, добавлено **40** (`tests/test_stage20e.py`). Существующие тесты не изменялись и не удалялись. Ранее закрытые дефекты (S20-02, S20-03, S20-04, S20-05, S20-07, S20-08, S20-09, S20B-01) покрыты прежними тестами, которые прошли. Скриншоты, которые пересоздаёт набор, возвращены к закоммиченному состоянию.

## 5. Контрольные коммиты для повторного ревью

- Q-Stat: коммит Stage 20e в ветке `stage-2/coronavirus-mvp` (родитель `fcc9617`). Хеш указан в итоговом сообщении Stage 20e и в `git log`: коммит не может содержать собственный хеш.
- CS2: `ee917ac` (`feature/qstat-modernization`) — без изменений.

**Статус: FIXES-COMPLETE / OWNER-HOLD.** Следующий шаг — независимая повторная проверка Codex. Stage 21 не начинается.
