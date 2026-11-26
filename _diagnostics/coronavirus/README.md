# Диагностика coronavirus (Stage 1)

Изолированные read-only скрипты исследования данных. Только стандартная библиотека Python 3.12, отдельное окружение не нужно.
Не часть будущего пайплайна: production-код будет написан заново по CORONAVIRUS_METRIC_SPEC.

| Скрипт | Результат | Что исследует |
|---|---|---|
| `jhu_quality.py` | `jhu_quality.json` | покрытие, структура строк, идентификаторы, отрицательные приросты, ревизии против версий 2020-04-24 и 2021-08-09, recovered |
| `jhu_recovered_activity.py` | `jhu_recovered_activity.json` | фактическое покрытие recovered (активно обновляемые ряды) |
| `jhu_reporting_cadence.py` | `jhu_reporting_cadence.json` | доля дней без новых данных, эффект дня недели |
| `population_and_sources.py` | `population_and_sources.json` | UN WPP 2024, World Bank, JHU lookup и legacy-население; сверка JHU с WHO; покрытие OWID excess mortality |

Входные данные загружались 2026-11-26 во временный кэш вне `C:\dev\q-stat` (структура описана в docstring каждого скрипта):
- JHU — `master` (коммит `4360e50`) и версии на 2020-04-24 / 2021-08-09 (коммиты в CORONAVIRUS_DATA_SOURCES.md §2.4);
- World Bank API `SP.POP.TOTL` 2019–2023;
- UN WPP 2024 `WPP2024_Demographic_Indicators_Medium.csv.gz`;
- WHO `WHO-COVID-19-global-data.csv`;
- OWID `excess_mortality.csv`.

Исходные материалы `C:\dev\q-stat` только читаются: `population_and_sources.py` читает `coronavirus/countries.csv`.
