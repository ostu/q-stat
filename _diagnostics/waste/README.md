# waste — диагностика (Stage 13)

Только чтение каталога `waste/` (не в Git). Стандартная библиотека Python.

| Скрипт | Результат | Содержание |
|---|---|---|
| `model_audit.py` | `model_audit.json` | Контейнеры PBIX/PBIT, таблицы, шаги Power Query, меры, связи, страницы и визуалы; поиск токенов (свойства `token`, строки `pk./sk.`) |
| `data_profile.py` | `data_profile.json` | Профиль CSV/XLS: полнота, точность, правдоподобность, дубли, единицы; названия компаний не выводятся, метаданные авторов — только наличие |
| `pdf_text.py` | локально `data/derived/waste/scheme.txt` (вне Git) | Извлечение текста территориальной схемы 2019 г. для поиска таблиц (FlateDecode + ToUnicode) |
| `_readers.py` | — | Чтение xls/xlsx (копия из `_diagnostics/hs-duels`) |

```powershell
.venv\Scripts\python -I -X utf8 _diagnostics\waste\model_audit.py waste Waste > _diagnostics\waste\model_audit.json
.venv\Scripts\python -I -X utf8 _diagnostics\waste\data_profile.py waste > _diagnostics\waste\data_profile.json
.venv\Scripts\python -I -X utf8 _diagnostics\waste\pdf_text.py "waste\Территориальная схема по обращению с отходами  2019для публикации.pdf" data\derived\waste\scheme.txt
```
