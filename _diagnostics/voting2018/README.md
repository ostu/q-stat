# voting2018 — диагностика (Stage 11)

Только чтение исторического каталога `voting2018/` (не в Git). Стандартная библиотека Python.

| Скрипт | Результат | Содержание |
|---|---|---|
| `model_audit.py` | `model_audit.json` | Контейнеры PBIX/PBIT, таблицы, шаги Power Query, меры DAX, связи, страницы и визуалы. Mapbox-токен заменяется на `<redacted>` и не выводится. |
| `data_profile.py` | `data_profile.json` | Протоколы УИК трёх дней: суммы, контрольные соотношения, явка в разных определениях, доли кандидатов в трёх знаменателях, размеры УИК, целые проценты против биномиальной модели, сравнение туров, правило PBI, адреса. |
| `_readers.py` | — | Чтение xls (BIFF8), xlsx, частей PBIX/PBIT (копия из `_diagnostics/hs-duels`). |

```powershell
.venv\Scripts\python -I -X utf8 _diagnostics\voting2018\model_audit.py voting2018 > _diagnostics\voting2018\model_audit.json
.venv\Scripts\python -I -X utf8 _diagnostics\voting2018\data_profile.py voting2018 > _diagnostics\voting2018\data_profile.json
```
