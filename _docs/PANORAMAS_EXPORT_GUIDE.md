# Panoramas — как выгрузить каталог метаданных своих панорам (подготовка Stage 10b)

Обновлено: 2026-11-27 (выгрузка выполнена — PANORAMAS_CATALOG_AUDIT §1). Документ для владельца. Q-Stat не авторизуется от вашего имени, не получает пароли, токены и файл OAuth-клиента и не скачивает изображения.

## 1. Сравнение официальных способов

Проверено по официальной документации Google 2026-11-27. Ссылки — в §5.

| | **Street View Publish API** (`photos.list`) | **Data Portability API** (`streetview.imagery`) | **Google Takeout** («Street View») | **Профиль в Картах, приложение, Street View Studio** |
|---|---|---|---|---|
| Доступность | Да; документация действует, уведомлений о закрытии нет. В заметках о выпусках — «v1.0 alpha» (2017) | Только для пользователей ЕЭЗ, Швейцарии и Великобритании | По сообщениям пользователей — да; официальной страницы о составе нет | Только просмотр |
| Идентификатор панорамы | `photoId` | Нет | Не документирован | Только в URL |
| Координаты | `pose.latLngPair` | GPS в JSON | Вероятно, в EXIF/XMP изображений | Позиция на карте |
| Дата съёмки | `captureTime` (может отсутствовать) | `capture_time` у GPS-точек | Вероятно, EXIF | В интерфейсе |
| Дата загрузки | `uploadTime` | Нет | Неизвестно | Нет |
| Просмотры | `viewCount` | Нет | Вероятно, нет | В интерфейсе, без экспорта |
| Публичная ссылка | `shareLink` | Нет | Нет | URL в браузере |
| Статус публикации | `mapsPublishStatus`, `transferStatus` | Нет | Нет | Косвенно |
| OAuth / проект Google Cloud | Да: область `https://www.googleapis.com/auth/streetviewpublish` | Да: чувствительная область + проверка приложения | Нет | Нет |
| Только метаданные, без изображений | **Да**: `view=BASIC` не возвращает ссылку на файл изображения | **Нет**: в группу входят сами изображения и видео | **Нет**: экспортируются изображения (≈ 100–400 ГБ для 19 тыс. панорам — оценка) | Экспорта нет |

**Рекомендация.** Street View Publish API, метод `photos.list` с `view=BASIC`. Это единственный официальный способ получить нужные поля без изображений. Для ≈ 19 тыс. панорам — около 190 запросов по 100 записей при дневной квоте 2 000 запросов.

Ограничения по документации:
- только что созданные и ещё индексируемые фото в ответ не попадают — для загрузок 2013–2022 гг. это не важно;
- поля `captureTime`, `pose`, `places` необязательны;
- `mapsPublishStatus` может быть не заполнен;
- `viewCount` — текущее значение на дату выгрузки, без истории.

## 2. Пошаговая инструкция

Всё выполняется в вашей учётной записи Google. Скрипт работает только на вашем компьютере.

1. **Проект.** Откройте https://console.cloud.google.com/ → создайте проект (например, `q-stat-panoramas-export`).
2. **API.** APIs & Services → Library → найдите «Street View Publish API» → Enable.
3. **Экран согласия OAuth** (APIs & Services → OAuth consent screen):
   - тип — External (или Personal, если консоль предлагает: такой режим доступен только вашей учётной записи и не требует проверки);
   - статус публикации — Testing;
   - в Test users добавьте свою учётную запись;
   - в Scopes добавьте `.../auth/streetviewpublish`.

   Проверка приложения Google не нужна: им пользуетесь только вы. При входе появится предупреждение «приложение не проверено» — это ваше приложение, нажмите «Продолжить».
4. **OAuth-клиент.** APIs & Services → Credentials → Create credentials → OAuth client ID → тип **Desktop app** → Create → Download JSON.
   - Сохраните файл как `C:\dev\q-stat\data\credentials\google_oauth_client.json` (так сделано 27.11.2026; поддерживается и `data\private\panoramas\client_secret.json`). Папка `data/`, любые `credentials/`, `client_secret*.json` и `google_oauth_client*.json` исключены из Git.
   - Никому не пересылайте этот файл, в том числе в чат с ассистентом.
5. **Выгрузка.** В каталоге проекта:
   ```powershell
   .venv\Scripts\python -X utf8 -m src.panoramas.export_catalog --trial 5 --save-token   # проба: 5 записей, отчёт о полях
   .venv\Scripts\python -X utf8 -m src.panoramas.export_catalog --save-token             # полная выгрузка
   ```
   Откроется браузер: войдите своей учётной записью и разрешите доступ «просмотр и управление панорамами Street View». Скрипт только читает список и ничего не изменяет. Дальше скрипт сам постранично запрашивает `photos.list?view=BASIC&pageSize=100` с паузой 0,5 с.
6. **Если выгрузка прервалась** (сеть, ошибка 5xx, закрыли окно) — выполните ту же команду ещё раз: продолжение начнётся со страницы из `data\raw\panoramas\catalog\state.json`.
   - Если между запусками прошло много времени и Google отклоняет старый токен страницы, удалите `state.json` и `photos.jsonl` из этой папки и начните заново.
7. **Результат:**
   - `data\raw\panoramas\catalog\photos.jsonl` — сырые ответы, без `downloadUrl` и `thumbnailUrl`;
   - `data\raw\panoramas\catalog\catalog_<дата>.csv` — по одной строке на `photo_id`. Поля: `photo_id, capture_time, upload_time, lat, lon, altitude, heading, view_count, share_link, maps_publish_status, transfer_status, place_ids, place_names, export_date`.

   Сообщите в чат только факт, что файл готов, — сам файл пересылать не нужно: пайплайн Stage 10b прочитает его локально.
8. **После выгрузки** можно:
   - отозвать доступ: https://myaccount.google.com/permissions;
   - удалить OAuth-клиент или проект в консоли.

   Токен по умолчанию хранится только в памяти. С ключом `--save-token` он сохраняется в `data\private\panoramas\token.json`: этот файл тоже исключён из Git, удалите его после работы.

Пересобрать CSV из уже скачанного `photos.jsonl`:
```powershell
.venv\Scripts\python -X utf8 -m src.panoramas.export_catalog --to-csv
```

## 3. Что будет сделано с каталогом в Stage 10b (по решениям P-L3, P-L4)

- **Публикуются только агрегаты:**
  - страна, регион, город — офлайн-привязка по границам Natural Earth и справочнику Q-Stat;
  - сетка не мельче 1 км;
  - распределения по месяцам съёмки и загрузки;
  - просмотры по группам.
- **Сочетания точных координат и точного времени съёмки не публикуются.**
- **Ссылки — только на отобранные публичные панорамы** (например, топ по просмотрам) с точностью места до города и года.
- **Полнота** проверяется сверкой суммы `view_count` со счётчиком профиля на дату выгрузки. Расхождение документируется.
- **Исторические разделы отчёта (Stage 10a) не меняются**: добавляются новые разделы, когда появляется `web/reports/panoramas/data/catalog.json`.

## 4. Безопасность

- В Git не попадают `client_secret*.json`, `google_oauth_client*.json`, каталоги `credentials/`, `token.json`, `auth_url.txt` и всё содержимое `data/` (правила `.gitignore` проверяются тестом `test_export_outputs_are_outside_git`).
- Скрипт никогда не печатает токены, использует только чтение (`photos.list`), не запрашивает ссылки на изображения и удаляет из ответов `downloadUrl` и `thumbnailUrl`.
- При ответе HTTP 403 (API не включён, нет доступа) выгрузка останавливается и ничего не обходит.

## 5. Источники (проверено 2026-11-27)

- Street View Publish API:
  - `photos.list` — https://developers.google.com/streetview/publish/reference/rest/v1/photos/list
  - ресурс Photo — https://developers.google.com/streetview/publish/reference/rest/v1/photo
  - PhotoView (`BASIC` без ссылки на файл) — https://developers.google.com/streetview/publish/reference/rest/v1/PhotoView
  - авторизация — https://developers.google.com/streetview/publish/authorizing
  - квоты — https://developers.google.com/streetview/publish/limits
  - первые шаги — https://developers.google.com/streetview/publish/first-app
  - заметки о выпусках — https://developers.google.com/streetview/publish/release-notes
- OAuth для установленных приложений — https://developers.google.com/identity/protocols/oauth2
- Режимы публикации приложения (Testing / Personal) — https://support.google.com/cloud/answer/13464323
- Data Portability API:
  - схема Street View — https://developers.google.com/data-portability/schema-reference/streetview
  - области — https://developers.google.com/data-portability/user-guide/scopes
  - доступность по странам — https://support.google.com/accounts/answer/14452558
- Google Takeout (общая справка) — https://support.google.com/accounts/answer/3024190
- Street View Studio (статистика, без экспорта) — https://www.google.com/streetview/contribute/

Часть выводов основана на сообщениях пользователей (состав Takeout для Street View, отображение просмотров в Картах). В таблице §1 они помечены словами «по сообщениям», «вероятно» и «оценка».
