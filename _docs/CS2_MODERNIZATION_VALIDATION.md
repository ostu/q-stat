# CS2 Tournament Analytics — проверка модернизации (Stage 19b)

Обновлено: 2026-11-28. Статус: **OWNER-HOLD**. Самопроверка исполнителя; визуальная приёмка владельцем (CS2-M5) и независимое ревью не проводились.

## 1. Тесты

| Набор | Результат |
|---|---|
| CS2 `tests/test_modernization_v2.py` (новый, только стандартная библиотека + pytest) | ✅ 14 |
| CS2 `tests/ui/test_report_v2_ui.py` (новый, Playwright) | ✅ 31 |
| CS2 исполнимые старые тесты (`test_about_section.py`, `test_dashboard_js.py` — Node) | ✅ 6 |
| CS2 старые тесты конвейера (`test_io_utils`, `test_marts_integration`, `test_privacy`, `test_roster_anomalies`, `test_team_classification`) | ⚠ **не запускались**: требуют pandas / pyarrow, которых нет ни в одном окружении на этом компьютере (новое окружение не создавалось), и частично — приватные данные; их код не менялся |
| Q-Stat полный регрессионный набор (`pytest -m "not screenshots"`) | ✅ **536 passed**, 43 deselected (скриншоты) |
| `check-site.cmd all` | local: 362 файла, 0 ошибок; production: 194 файла, 0 ошибок |

Запуск тестов CS2: `C:\dev\q-stat\.venv\Scripts\python.exe -m pytest tests\test_modernization_v2.py tests\ui tests\test_about_section.py tests\test_dashboard_js.py` (из папки CS2).

## 2. Соответствие требованиям

| Требование | Проверка |
|---|---|
| Неизменность исторических рейтингов игроков | `test_historical_ratings_unchanged` (full и teams-pseudonymized: все 3 105 событий — before/change/after, все 2 235 изменений по картам, рейтинги в `players`) |
| Отсутствие изменения сырых данных | `test_public_data_unchanged` (SHA-256 девяти файлов `data/public`, независимо от автоконвертации переводов строк), `test_v1_build_unchanged_against_initial_release` (`git diff 147ae0f` по данным и v1) |
| R1 | `test_r1_formula_versions_reproduce_every_stage` (2 234 / 2 234; вес 0,2 не воспроизводит турнир 6), `test_r1_documented_as_owner_confirmed` |
| R2 | `test_r2_score_orientation` (ровно 20 строк, две карты, согласие с W/L, исходные значения, остальные строки без изменений) |
| R3 | `test_r3_calibration_flags_uniform` (36 строк, включая 1 очко, флаг ⇔ расхождение ≠ 0), `test_r3_break_shown_for_tournament_7` (пояснение в профиле) |
| R4 | `test_r4_team_strength_is_historical_sum` (43 / 43, полнота, сопоставимость) |
| Стабильность псевдонимов команд | `test_team_pseudonyms_stable_and_neutral` (одна команда → одна метка `Team NN` во всех таблицах и турнирах; метки не совпадают; детерминированность) |
| Корректность агрегатов и фильтров после псевдонимизации | `test_aggregates_preserved_under_pseudonyms`, `test_filters_tables_profiles` |
| Нет реальных названий и таблицы соответствий в публичных сборках | `test_no_real_team_names_and_no_mapping_in_public_builds` (69 написаний; HTML, JS, JSON, текст, метаданные; вариант C без игроков) |
| Manifest и воспроизводимость | `test_manifest_and_reproducible_export` (хеши всех файлов, две сборки побайтно равны, обязательные поля) ; Q-Stat `test_cs2_pinned_bundle_in_local_build`, `test_cs2_pin_rejects_a_changed_file` |
| Разграничение лицензий кода и данных | `test_licence_scope` (официальный текст Apache-2.0 по SHA-256, NOTICE исключает данные, DATA_USAGE, README, лицензия ECharts) |
| Фильтры, графики, таблицы | `test_filters_tables_profiles`, `test_sections` (12 комбинаций разделов × вариантов, графики на обзоре) |
| Языки и темы | `test_language_and_theme_persist`, Q-Stat `test_cs2_settings_shared_with_site` |
| Desktop / tablet / mobile | `test_layout_no_horizontal_scroll` (390, 768, 1440 × 5 разделов; на телефоне фильтры свёрнуты), Q-Stat `test_cs2_v2_in_site` (3 варианта × 6 разделов) |
| Нет ошибок JavaScript и внешних запросов | все браузерные тесты собирают `pageerror`, `console.error` и запросы к другим хостам |
| Интеграция с Q-Stat | `test_cs2_v2_in_site` (старый адрес → 301 с сохранением языка, ECharts 6.1.0 общая, строка сайта, 6 разделов), `test_cs2_settings_shared_with_site`, `test_production_blocked_reports` |

## 3. Размеры

| Сборка | Объём |
|---|---|
| CS2 `release/full` | 5,0 МБ (из них ECharts 1,1 МБ, данные 3,8 МБ) |
| CS2 `release/teams-pseudonymized` | 4,9 МБ |
| CS2 `release/aggregated` | 1,5 МБ |
| Q-Stat local | 362 файла, 14,8 МБ (CS2 — 3,8 МБ без дубликата ECharts) |
| Q-Stat production | 194 файла, 1,7 МБ (CS2 — карточка) |

## 4. Скриншоты (вне Git — содержат турнирные данные)

- `C:\dev\q-stat\data\derived\site\screenshots\`: `cs2-v2-overview-desktop.png`, `cs2-v2-rating-desktop.png`, `cs2-v2-teammap-desktop-dark.png`, `cs2-v2-overview-mobile.png`, `cs2-v2-players-mobile-dark.png` (полная версия внутри Q-Stat);
- `…\screenshots\cs2-public-candidate\`: 9 снимков варианта `teams-pseudonymized` (обзор, игроки с профилем, команды с профилем, матрица, рейтинговая система, методология; телефон: обзор, игроки, матрица).

## 5. Ручная проверка

Встроенный браузер: каталог Q-Stat (EN) → карточка CS2 → отчёт на английском со строкой «← Q-Stat · Studies · Historical article…», ошибок консоли нет. Playwright-снимки всех разделов desktop и mobile просмотрены; исправлены: таблицы игроков и команд больше не сужаются до выбранной строки, столбцы силы команды начинаются с нуля, поле показателя на телефоне не растягивается, таблица карт игрока показывает выбранный турнир, локальный сервер сохраняет строку запроса при перенаправлении.

## 6. Не проверено

- Старые тесты конвейера CS2 (нет pandas); полный конвейер из приватных источников.
- Браузеры кроме Chromium; экранные дикторы.
- Ограничения работодателя на код (CS2-D8a); разрешение организации на данные (CS2-D7).
- Визуальная приёмка владельцем.

**Статус: OWNER-HOLD.**
