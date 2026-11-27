# wasteRussia — диагностика (Stage 15)

Только чтение каталога `wasteRussia/` (не в Git). Стандартная библиотека Python (+ читатели xlsx проекта).

| Скрипт | Результат | Содержание |
|---|---|---|
| `model_audit.py` | `model_audit.json` | PBIX/PBIT: таблицы, шаги Power Query, связи, страницы и визуалы; поиск токенов; ID опубликованных Google-таблиц и ссылок Power BI сокращаются |
| `data_profile.py` | `data_profile.json` | Профиль CSV: строки, покрытие 85 субъектов, координаты (bbox России, перестановка, удалённость московских точек), дубликаты, категории, контакты (только число), признаки моделирования; совпадения с `waste/`. Адреса и названия организаций не выводятся |
| `rpn_section2_fetch.py` | `rpn_section2_lock.json`; файлы — `data/raw/rpn/section2/` (вне Git) | Загрузка 7 файлов 2-ТП (отходы), раздел 2 (ТКО), 2019–2025, с официальной страницы Росприроднадзора; SHA-256; изменённый файл молча не заменяется |
| `rpn_profile.py` | `rpn_profile.json` | Разделы 1 и 2 по всем субъектам: покрытие, канонизация названий, «итог = сумма», тождества, перевод 2021→2022, сравнение разделов (без суммирования) |
| `_readers.py` | — | Чтение xls/xlsx и JSON Power BI (копия из `_diagnostics/waste`) |

Локально (вне Git): текст презентации `data/derived/wasteRussia/presentation.txt` (извлечён `src/waste/pdf.py`; в документы имена не переносятся).

```powershell
.venv\Scripts\python -I -X utf8 _diagnostics\wasteRussia\model_audit.py wasteRussia WasteRussia > _diagnostics\wasteRussia\model_audit.json
.venv\Scripts\python -X utf8 _diagnostics\wasteRussia\data_profile.py > _diagnostics\wasteRussia\data_profile.json
.venv\Scripts\python -I -X utf8 _diagnostics\wasteRussia\rpn_section2_fetch.py .
.venv\Scripts\python -X utf8 _diagnostics\wasteRussia\rpn_profile.py > _diagnostics\wasteRussia\rpn_profile.json
```
