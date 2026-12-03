# Q-Stat — Report Covers & Authorship v1.0: отчёт о реализации

**Статус: READY_FOR_OWNER_REVIEW → OWNER-HOLD** (слияние в `main`, push и публикация — только по решению владельца).
Дата: 2026-12-03. Ветка `feature/report-covers-authorship`.

| | Commit |
|---|---|
| Исходный (main = origin/main) | `0c05e41` — Almaty air quality 1.5 |
| Реализация | `7f580b6` |
| Итоговый (этот отчёт) | следующий commit ветки после `7f580b6` (хэш коммита не может содержаться в нём самом; см. `git log -1 feature/report-covers-authorship`) |

Merge, push, публикация, настройки хостинга и автопубликации, Seafile и другие параллельные задачи не затрагивались.
Аналитические данные, методология, расчёты и функциональность отчётов не менялись (исходники `web/reports/*` и
закреплённая сборка CS2 — без изменений; полоса обложки добавляется только в копии страниц при сборке сайта).

## 1. Подготовка

- Git: ветка `main`, рабочее дерево чистое, `main` = `origin/main` = `0c05e41`; других worktree нет; локальные ветки
  `feature/almaty-air-quality`, `fix/almaty-air-*`, `stage-2/coronavirus-mvp` не трогались. Порт 8852 при запуске
  предпросмотра оказался занят другим процессом — не трогался, предпросмотр поднят на 8853.
- Исходники: `_incoming/covers/` — 10 файлов `<id>.webp` + `README.txt`. **Архива `q-stat-covers-v2.zip` в папке нет** —
  использованы распакованные файлы (дата 03.12.2026 09:59). Все 10 файлов: WebP, 1672×941 (16:9 с точностью 0,06 %),
  yuv420p, декодируются ffmpeg без ошибок; SHA-256 — в `site/content/covers_lock.json`.
- **Расхождение с заданием (для владельца):** `README.txt` комплекта сообщает, что 7 иллюстраций сгенерированы
  отдельно, а **3 — «provisional crops from approved concept sheet» (hs-duels, panoramas, cs2-tournament)**. Задание
  просит не использовать изображения, нарезанные из коллажей. Других версий этих трёх обложек нет; они входят в
  комплект v2 и использованы как есть. Визуально они того же разрешения и качества (см. контактный лист). Если нужны
  отдельные полноразмерные версии — заменить три файла и перезапустить `tools/prepare_covers.py` (код менять не нужно).
- Идентификаторы совпадают с репозиторием: `almaty-air`, `coronavirus`, `dtp`, `voting2018`, `long-term`, `waste`,
  `wasteRussia`, `hs-duels`, `panoramas`, `cs2-tournament` (`site/content/studies/<id>.toml`, `config.REPORT_IDS` + CS2).

## 2. Соответствие обложек исследованиям

| Обложка | Исследование | Отчёт | Подпись | Ссылка |
|---|---|---|---|---|
| `almaty-air` | Качество воздуха Алматы | `/reports/almaty-air/` | автор | github.com/ostu/q-stat |
| `coronavirus` | COVID-19 | `/reports/coronavirus/` | автор | github.com/ostu/q-stat |
| `dtp` | ДТП в России | `/reports/dtp/` | автор | github.com/ostu/q-stat |
| `voting2018` | Выборы в Приморье | `/reports/voting2018/` | автор | github.com/ostu/q-stat |
| `long-term` | Долгострои Владивостока | `/reports/long-term/` | автор | github.com/ostu/q-stat |
| `waste` | Отходы Приморья | `/reports/waste/` | **проект Q-Stat** | github.com/ostu/q-stat |
| `wasteRussia` | Отходы в России | `/reports/wasteRussia/` | **проект Q-Stat** | github.com/ostu/q-stat |
| `hs-duels` | Hearthstone Duels | `/reports/hs-duels/` | автор | github.com/ostu/q-stat |
| `panoramas` | Google Street View | `/reports/panoramas/` | автор | github.com/ostu/q-stat |
| `cs2-tournament` | Любительские турниры CS2 | `/reports/cs2-tournament/` | автор | **github.com/ostu/cs2-tournament-analytics** |

CS2 ведёт на профильный репозиторий: это соответствует архитектуре (CS2 — закреплённая сборка того репозитория,
`site/content/cs2_source.json`) и уже указанному в `cs2-tournament.toml` полю `github`. Оба репозитория публичные
(`gh repo view`: PUBLIC) и отвечают анонимному запросу HTTP 200 (проверено 03.12.2026).

## 3. Изображения

Подготовка — `tools/prepare_covers.py` (ffmpeg только как инструмент подготовки, как `tools/vendor_*.py`; сборка сайта
остаётся на стандартной библиотеке и просто копирует файлы). Равномерное масштабирование без обрезки (1672×941 →
1600×900 / 960×540, изменение пропорций < 0,1 %), метаданные удалены, ничего не дорисовывается. Каталог — единый
публичный `web/assets/covers/` (публикуется как `/assets/covers/`, доступен и страницам сайта, и отчётам).

| Обложка | Исходник 1672×941 | `<id>.webp` 1600×900 | `<id>-card.webp` 960×540 | `<id>-og.jpg` 1200×630 |
|---|---|---|---|---|
| almaty-air | 415 КБ | 210 КБ | 115 КБ (q86) | 197 КБ |
| coronavirus | 364 КБ | 190 КБ | 104 КБ (q86) | 185 КБ |
| cs2-tournament | 343 КБ | 178 КБ | 101 КБ (q86) | 179 КБ |
| dtp | 495 КБ | 266 КБ | 138 КБ (q86) | 234 КБ |
| hs-duels | 395 КБ | 197 КБ | 113 КБ (q86) | 187 КБ |
| long-term | 514 КБ | 286 КБ | 150 КБ (q86) | 250 КБ |
| panoramas | 425 КБ | 225 КБ | 124 КБ (q86) | 213 КБ |
| voting2018 | 400 КБ | 208 КБ | 112 КБ (q86) | 194 КБ |
| waste | 476 КБ | 257 КБ | 139 КБ (q86) | 229 КБ |
| wasteRussia | 468 КБ | 254 КБ | 136 КБ (q86) | 229 КБ |
| **Итого** | 4 295 КБ | 2 271 КБ | 1 232 КБ | 2 097 КБ |

Облегчённая версия (карточки и полоса отчёта) — 101–150 КБ, в целевом диапазоне 80–180 КБ. Полная версия выдаётся
браузером через `srcset` только на широких экранах/экранах высокой плотности. OG — JPEG (совместимость соцсетей),
центральная часть 16:9 (по 22–23 px сверху и снизу); основные WebP не заменялись.

## 4. Архитектура и компонент

- **Единый источник метаданных:** таблица `[cover]` в `site/content/studies/<id>.toml` (`credit = "author" | "project"`,
  `repo`, `[cover.alt] ru/en`) и `[author]` в `site/content/site.toml` (имя RU/EN, репозиторий по умолчанию, нейтральная
  подпись проекта). Поле `cover` добавлено в белый список `content.STUDY_PUBLIC_FIELDS`.
- **Единый компонент:** `src/site/study_covers.py` — пути файлов, `<img>` карточки (`srcset`, `sizes`, `width/height`),
  обложка страницы-карточки исследования, полоса обложки отчёта, подпись; стили полосы — `web/assets/css/report-cover.css`
  (не зависит от `qstat.css`, поэтому одинаково работает и в CS2).
- **Отчёты:** сборка вставляет полосу перед `<div id="app">` в копию `index.html` (`reports.cover_band`); для CS2 —
  тот же HTML через новый параметр `cs2.files(..., body_prefix=…)`. Полоса вне перерисовываемой части, поэтому не
  мешает отчётам; `cs2.verify_integrated` проходит (в integrated manifest описано преобразование).
- **Карточки:** `Renderer.study_cover_img` — утверждённая обложка, а для исследования без неё — прежняя
  сгенерированная SVG (`covers.py`); генерация SVG/PNG для исследований с обложкой отключена (20 файлов меньше).
- **Open Graph:** `Renderer.og("study-<id>")` → `/assets/covers/<id>-og.jpg`; на страницах отчётов добавлены
  `og:image:type` и `og:image:alt`; `og:image:width/height` = 1200/630, `twitter:card = summary_large_image`,
  абсолютные URL `https://q-stat.ru/...` (staging берёт свой base URL, как и раньше). Остальные страницы (статьи, главная)
  сохраняют свои превью.
- **Новое исследование:** `<id>.webp` в папку исходников → `python tools/prepare_covers.py [папка]` → `[cover]` в toml
  (описано в стандарте §1.12 и чеклисте §4).

### Композиция обложки в отчёте
Полоса над шапкой: вся картинка 16:9 по центру (без обрезки), по бокам — та же картинка с размытием и затемнением.
Высота `clamp(136px, 10vw + 72px, 216px)` — 216 px на 1440, 200 px на 1280, 136 px на телефоне. Полоса прокручивается
со страницей, липкая шапка отчёта остаётся. Измеренный низ шапки (полоса + навигация + заголовок + период + вкладки):
350–400 px при 1440×900, 334–410 px при 1280×800, 372–536 px при 390×844 — KPI и фильтры остаются на первом экране
во всех 10 отчётах (тест `test_cover_desktop_and_mobile`, порог 60 % высоты на десктопе и 80 % на телефоне).

### Компонент авторства
- Ссылка в правом нижнем углу рамки обложки: «Алексей Федорищев · GitHub ↗» / «Aleksei Fedorishchev · GitHub ↗»;
  для waste и wasteRussia — «Проект Q-Stat · GitHub ↗» / «Q-Stat project · GitHub ↗» (сведения о команде «Путёвка» в
  текстах отчётов и статьях не менялись).
- HTML/CSS: 11,5 px (11 px на телефоне), белый текст на подложке `rgba(6,12,20,.72)` — контраст ≥ 7:1 при любом фоне
  картинки; `:hover` — подчёркивание; `:focus-visible` — белая обводка 2 px с тёмным кольцом.
- Клавиатура: первая остановка Tab на странице отчёта, Enter открывает репозиторий (та же вкладка; «↗» скрыт от
  экранного диктора). Ссылка отдельная — на карточках подписи нет, конфликтов вложенных ссылок нет.
- Локализация без JavaScript: в разметке обе версии, CSS показывает версию по `<html lang>` (его выставляет каждый
  отчёт; переключение RU/EN меняет подпись и `alt` сразу). Без JS — русская версия.
- `alt`: локализованные описания в полосе отчёта и на странице-карточке исследования. На карточках главной и каталога
  `alt=""` осознанно: картинка внутри ссылки карточки рядом с заголовком, описательный `alt` дублировал бы название
  ссылки для экранного диктора.
- Имя на кириллице «Алексей Федорищев» взято из задания владельца (03.12.2026); ранее в проекте подтверждалось только
  латинское написание (Q1).

### Лицензии
`NOTICE`, п. 3: обложки — декоративные AI-иллюстрации, не данные и не документальные фото; исключительные права и
CC BY 4.0 на них не заявляются; игры, бренды и места, на которые они намекают, принадлежат владельцам. Подпись
авторства — текст страницы, а не часть изображения; для командных исследований называет проект, а не человека.

## 5. Изменённые файлы

Новые: `src/site/study_covers.py`, `web/assets/css/report-cover.css`, `web/assets/covers/` (30 файлов),
`site/content/covers_lock.json`, `tools/prepare_covers.py`, `tests/test_report_covers.py`,
`tests/e2e/test_report_covers_ui.py`, `_docs/screenshots/report-covers/` (29 файлов), этот отчёт.

Изменённые: `src/site/render.py` (карточки, страница исследования, OG), `src/site/reports.py` (полоса, OG, CSS),
`src/site/cs2.py` (`body_prefix`), `src/site/build.py` (нет генерации для исследований с обложкой),
`src/site/content.py` (поле `cover`), `site/content/site.toml` (`[author]`), `site/content/studies/*.toml` (10 × `[cover]`),
`tests/test_site_reports.py` (ожидаемый `og:image`), `tests/test_site.py` (исключение таблицы `[author]` в проверке имён команды), `_docs/REPORT_DESIGN_STANDARD.md` (v1.1, §1.12, §3.1, §3.5, §4, TD-10),
`_docs/README.md`, `NOTICE`, `.gitattributes` (`*.webp binary`).

## 6. Проверки

| Проверка | Результат |
|---|---|
| Полный набор тестов (`.venv\Scripts\python.exe -m pytest`) | 867 passed, 1 skipped (symlink без прав, как раньше), 1 failed → исправлено: `test_team_names_only_for_the_confirmed_team` срабатывал на имя владельца в `site.toml [author]` (владелец — участник команды «Путёвка», имя входит в хэши токенов). Тест теперь пропускает только таблицу `[author]` в `site.toml`, остальное проверяется как прежде; повторный прогон `tests/test_site.py` + `tests/test_report_covers.py`: 53 passed |
| Новые тесты: `tests/test_report_covers.py` (метаданные, размеры/хэши файлов, полоса во всех 10 отчётах, OG, карточки RU/EN, `_incoming` не в сборке) | 27 passed |
| Новые e2e: `tests/e2e/test_report_covers_ui.py` (10 отчётов × 1440/1280/390 × light/dark × RU/EN; язык, клавиатура, CLS, первый экран; карточки) | 18 passed |
| Production-сборка `python -m src.site.build` | 115 страниц, 402 файла, 19,1 МБ, 0 ошибок |
| `python -m src.site.check` (отсутствующие ресурсы, og:image-файлы, внешние ресурсы, секреты, запрещённые файлы) | 0 ошибок, 0 предупреждений |
| `python -m src.site.release_check` (манифест + статика + Chromium по отчётам 1280/390) | RELEASE CHECK PASSED: manifest 0, static 0, browser 0 problem(s) in 20 report runs (10 отчётов × 2 ширины) |
| `tools/prepare_covers.py --check` | covers: OK |
| GitHub-ссылки (ostu/q-stat, ostu/cs2-tournament-analytics) | PUBLIC, HTTP 200 |
| Внешние сетевые запросы на главной, в каталоге и во всех отчётах | 0 (тесты блокируют и считают все запросы вне локального сервера) |
| Ошибки консоли | 0 |
| CLS полосы обложки | < 0,05 во всех прогонах |
| Горизонтальная прокрутка на 390 px | нет |
| `_incoming` и исходники в сборке | нет: ни одного файла с SHA-256 исходника, ни строки `_incoming`; `_incoming/` вне Git (allowlist `.gitignore`) |
| CS2 `verify_integrated` | без замечаний |

## 7. Скриншоты (Chromium, локальная production-сборка)

`_docs/screenshots/report-covers/`:
- `00-contact-sheet-review-only.jpg` — контактный лист 10 обложек (только для проверки, не источник production);
- `01-home-desktop-{light,dark}.jpg`, `02-home-studies-desktop-{light,dark}.jpg` — главная;
- `03-catalogue-ru-light.jpg`, `03-catalogue-en-dark.jpg` — каталог исследований (вся страница);
- `10-report-01…09-*-desktop-*.jpg` — 9 отчётов на 1440×900 (RU/EN, светлая/тёмная);
  `10-report-10-cs2-tournament-cover-band-ru-dark.jpg` — полоса CS2;
- `20-home-mobile-{light,dark}.jpg`, `21-home-mobile-cards-{light,dark}.jpg` — мобильная главная;
- `30-report-mobile-{dtp,waste,almaty-air,hs-duels}-*.jpg` — мобильные отчёты (автор/проект, RU/EN, обе темы);
- `40-credit-author-ru.png`, `41-credit-author-en-focus.png` (фокус клавиатуры), `42-credit-project-ru.png`,
  `43-credit-cs2-ru.png` — крупный план подписи (2×).

Полностраничные скриншоты CS2 (десктоп и мобильный) — вне Git, в `data/derived/site/screenshots/report-covers/`,
по действующему правилу проекта для скриншотов CS2.

## 8. Локальная сборка для приёмки

Сборка: `dist/site` (production-профиль). Запуск для владельца:

```
start-site.cmd
```

(или `.venv\Scripts\python.exe -m src.site.serve --profile production --port 8853`). Во время работы предпросмотр
был поднят на **http://localhost:8853/** (порт 8852 занят другим процессом). Проверить: `/`, `/reports/`, `/en/reports/`,
`/reports/<id>/`, `/reports/<id>/?lang=en`.

## 9. Ограничения и замечания

1. Архива `q-stat-covers-v2.zip` нет в `_incoming/covers/` — использованы распакованные файлы.
2. Три обложки (hs-duels, panoramas, cs2-tournament) по `README.txt` — предварительные вырезки из концепт-листа (§1).
3. Отчёт, открытый напрямую из `web/` (`start-report.cmd`), полосы обложки не показывает — она добавляется сборкой
   сайта (как навигация `#qs-site`).
4. OG-превью обрезано до 1,91:1 (по 3,4 % сверху и снизу); соцсети сами дополнительно кадрируют превью.
5. hs-duels и cs2-tournament изображают игровые мотивы (фэнтези-карты, киберспортсмен с оружием) — сгенерированные
   образы, без логотипов; товарные знаки указаны в `NOTICE`. Решение о допустимости — за владельцем.
6. Скриншоты добавляют ~7,7 МБ в Git (`_docs/screenshots/report-covers/`).
7. `site.toml` по-прежнему содержит `github = "https://github.com/q-stat-ru"` (исторический аккаунт, используется на
   других страницах) — не менялся; подпись обложек ведёт на `ostu/q-stat`.
8. Полный прогон e2e перезаписывает скриншоты других отчётов в `_docs/screenshots/` — после прогона они восстановлены
   `git checkout`, в коммит не входят.

**Итог: READY_FOR_OWNER_REVIEW.** Следующий шаг — визуальная приёмка владельцем; затем, по его решению, слияние в `main`, push и
выкладка (пакет загрузки собирается отдельно, как в предыдущих релизах).
