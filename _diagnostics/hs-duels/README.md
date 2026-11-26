# Диагностика hs-duels (Stage 5)

Скрипты используют только стандартную библиотеку Python. Они читают исторический каталог `hs-duels/` и ничего в нём не меняют. В вывод попадают только агрегаты и метаданные модели.

| Скрипт | Вывод | Что проверяет |
|---|---|---|
| `model_audit.py` | `model_audit.json` | Таблицы, Power Query, DAX и связи из PBIT; страницы и визуалы с фактической агрегацией (имена `queryRef` устарели); сохранённые состояния срезов; сравнение макетов PBIX и PBIT; проверка ветвей `_fTable` |
| `profile_local.py` | `profile_local.json` | Локальный снимок `duels.xlsx` от 2021-07-18 (забеги, бои, коды колод, расхождения, справочники); сводка по двум xls-файлам заметок (`xls_notes_1`, `xls_notes_2` по размеру) |
| `_readers.py` | — | Чтение xlsx, BIFF8 xls и частей PBIX/PBIT стандартной библиотекой |
| `snapshot_sources.py` | `data/raw/hs-duels/snapshot_<дата>/` (вне Git) | H1 / S2: снимок двух Google-таблиц (URL читаются из PBIT, в Git не хранятся) + копия PBIX; `snapshot.lock.json` с SHA-256 |
| `extract_pbix_cache.py` | `…/pbix_cache/*.csv` (вне Git) | H1 / S1: извлечение кэша VertiPaq; требует `pbixray` в отдельном каталоге (`pip install --target data/tools/pbixray pbixray`), `.venv` не меняется |
| `full_profile.py` | `full_profile.json`; побочно `data/private/hs-duels/recorders.csv` (вне Git) | Полный набор: инвентарь, качество, размеры выборки, воспроизведение мер оригинала, сверка S1 ↔ S2; псевдонимы `R01…` по дате первого забега |

```
python -I -X utf8 _diagnostics/hs-duels/model_audit.py   hs-duels > _diagnostics/hs-duels/model_audit.json
python -I -X utf8 _diagnostics/hs-duels/profile_local.py hs-duels > _diagnostics/hs-duels/profile_local.json
python -I -X utf8 _diagnostics/hs-duels/snapshot_sources.py hs-duels data/raw/hs-duels/snapshot_2026-11-26
python -m pip install --target data/tools/pbixray pbixray
python -I -X utf8 _diagnostics/hs-duels/extract_pbix_cache.py data/tools/pbixray data/raw/hs-duels/snapshot_2026-11-26/hs-duels_2022-05-01.pbix data/raw/hs-duels/snapshot_2026-11-26/pbix_cache
python -I -X utf8 _diagnostics/hs-duels/full_profile.py data/tools/pbixray data/raw/hs-duels/snapshot_2026-11-26 hs-duels > _diagnostics/hs-duels/full_profile.json
```

Правила конфиденциальности:
- никнеймы игроков заменяются порядковыми метками `R1`, `R2`… по числу забегов. Хэши и фрагменты никнеймов не выводятся: короткий хэш никнейма можно подобрать по словарю;
- значение, сохранённое в срезе «Игрок», выводится как `<player-nickname>`;
- поля автора документа выводятся только как «есть / нет»;
- идентификаторы Google-документов сокращаются до последних 4 символов.
- имена двух xls-файлов заметок не выводятся: имя одного из них совпадает с никнеймом записавшего (проверено по `data/private`), второе тоже может быть никнеймом.

После решения H1 = S1 + S2 кэш PBIX и Google-таблицы получены (HS_DUELS_DATA_SOURCES.md §8). Не проверялся только PBIX в `q-stat-ru/hs-duels` (S3).
