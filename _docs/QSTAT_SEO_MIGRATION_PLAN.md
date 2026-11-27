# Q-Stat — SEO и сохранение адресов (Stage 17)

Обновлено: 2026-11-27. Статус: **OWNER-HOLD**. Карта URL: `_diagnostics/website/url_map.csv` / `.json` (550 строк; генератор `url_map.py`).
Сохранение поисковых позиций **не гарантируется**: план снижает риски, но ранжирование определяют поисковые системы.

## 1. Правила

1. Все 20 публичных материалов сохраняют **тот же URL** (RU `/<slug>/`, EN `/en/<slug>/`), с завершающим слешем, в нижнем регистре, `https://q-stat.ru` без `www` — как канон сейчас.
2. Каждый сохранённый URL — физический `index.html` (HTTP 200 без `.htaccess`).
3. Всё, что исчезает, получает **301** на ближайший смысловой аналог или **410** (служебное WordPress, отклонённые медиа). Цепочек редиректов нет (≤ 1 переход; кроме http→https + слеш, см. §4).
4. `canonical`, `hreflang`, sitemap и внутренние ссылки указывают только на канонические URL.

## 2. Карта URL — сводка

| Обработка | Строк | Что |
|---|---|---|
| keep | 105 | главная RU/EN, 18 записей + 2 страницы RU и EN (кроме 2 кириллических), рубрики, архивы `/YYYY/` и `/YYYY/MM/`, RSS, sitemap, robots, разрешённые медиа (по тем же путям `/wp-content/uploads/…`), файлы подтверждения, CS2 |
| keep_rewrite | 2 | кириллические URL (DAX 2025, CS2 2026) — тот же адрес; файлы — в ASCII-каталоге или в каталоге с UTF-8-именем (WEB-A2) |
| redirect_301 | 137 | 15 старых slug, `?p=`/`?page_id=` (20), `?attachment_id=` и страницы вложений (39 + 32), фиды комментариев записей (20), `/author/admin/`, `uncategorized`, `/wp-sitemap*.xml`, `/?s=`, `/page/N/`, `/en/<slug>/` для 2 RU-only, без слеша, http→https, www→без www |
| gone_410 | 146 | служебные пути WordPress (`/wp-admin/`, `/wp-json/`, `/xmlrpc.php`, `/wp-*.php`, `readme.html`, `license.txt`, `/error_log`, …), `/comments/feed/`, медиа с неподтверждёнными правами и их миниатюры |
| drop_404 | 143 | миниатюры разрешённых изображений, на которые нет ссылок (не копируются) |
| new | 17 | `/reports/` и 8 отчётов, `/archive/`, `/search/`, `/methodology/`, их EN-версии, `/404.html` |

Колонки: `old_url, new_url, type, handling, redirect_301, source_id, lang, live_status, live_location, note`.

## 3. Проверенные особенности URL

| Аспект | Факт (2026-11-27) | Решение |
|---|---|---|
| Завершающий слеш | без слеша → 301 со слешем | `DirectorySlash` Apache делает то же (см. §4: схема http!) |
| Кириллица | 2 записи + 15 старых slug; WordPress хранит percent-encoding в нижнем регистре; оба регистра кодировки отвечают 200 | Apache декодирует путь → совпадает с UTF-8 именем каталога или правилом `RewriteRule` в UTF-8; canonical — в нижнем регистре кодировки, как сейчас |
| Регистр символов | WordPress отвечает 200 на `/Coronavirus-…/` | на статике — 404; ссылок с заглавными не найдено; приемлемо (canonical всегда был в нижнем регистре) |
| Query-параметры | `?utm_*` → та же страница; `?p=`, `?page_id=`, `?attachment_id=`, `?s=` | статика игнорирует лишние параметры; явные правила для четырёх WP-параметров |
| Структура рубрик | `/category/<slug>/` (база по умолчанию) | сохраняется; `uncategorized` → 301 `/archive/` |
| Вложения | страницы вложений открыты (200) | 301 на запись-родителя |
| HTTP/HTTPS | HTTP отвечает 200 без перехода | 301 на HTTPS (§4) |
| www | 301 на без www | сохранить |
| canonical | есть на записях/страницах, нет на главной | на всех страницах |
| Мета/OG/JSON-LD | отсутствуют | добавить (§5) |
| hreflang | ru-RU/en-US на всех | `ru`, `en`, `x-default` (=RU) — только для страниц, где есть оба языка |

## 4. `.htaccess` (черновик; проверять только на тестовом поддомене)

Поддержка `.htaccess` с mod_rewrite **фактически подтверждена** работой ЧПУ WordPress (правила в корневом `.htaccess`), но `AllowOverride`, наличие `mod_headers`/`mod_deflate` и поведение прокси подтверждает владелец/поддержка WebHost1 (WEB-O3). Важно: TLS завершается на прокси BitNinja — Apache видит HTTP (редирект «без слеша» уходит на `http://`). Поэтому правило `%{HTTPS} off` **приведёт к бесконечному редиректу**. Варианты: (A, предпочтительно) включить «Принудительный HTTPS» в панели хостинга; (B) правило по `X-Forwarded-Proto`, если прокси его передаёт — проверить на тестовом поддомене.

```apache
# Q-Stat static site — DRAFT (generated from url_map by src/site/build.py). Test on staging first.
Options -Indexes -MultiViews
DirectoryIndex index.html index.xml
AddDefaultCharset utf-8
AddType text/javascript .js
AddType application/json .json
ErrorDocument 404 /404.html
ErrorDocument 410 /404.html

<IfModule mod_rewrite.c>
RewriteEngine On
RewriteBase /

# host: www -> apex
RewriteCond %{HTTP_HOST} ^www\.q-stat\.ru$ [NC]
RewriteRule ^ https://q-stat.ru%{REQUEST_URI} [R=301,L,NE]
# http -> https: variant B only if staging shows X-Forwarded-Proto (otherwise use the panel, variant A)
# RewriteCond %{HTTP:X-Forwarded-Proto} =http
# RewriteRule ^ https://q-stat.ru%{REQUEST_URI} [R=301,L,NE]
# missing trailing slash on directories -> https in one hop (instead of mod_dir's http:// redirect);
# if staging still shows mod_dir's http:// redirect, add "DirectorySlash Off" (safe together with -Indexes)
RewriteCond %{REQUEST_FILENAME} -d
RewriteRule ^(.+[^/])$ https://q-stat.ru/$1/ [R=301,L,NE]

# WordPress internals -> 410 Gone
RewriteRule ^(wp-admin|wp-includes|wp-json)(/|$) - [G,L]
RewriteRule ^wp-content/(plugins|themes|languages|upgrade)/ - [G,L]
RewriteRule ^(xmlrpc\.php|wp-[a-z-]+\.php|readme\.html|license\.txt|error_log)$ - [G,L]
RewriteRule ^comments/feed/?$ - [G,L]

# WordPress query links (generated: one block per id)
RewriteCond %{QUERY_STRING} (^|&)p=199(&|$)
RewriteRule ^$ /coronavirus-2019-ncov/? [R=301,L]
RewriteCond %{QUERY_STRING} (^|&)page_id=74(&|$)
RewriteRule ^$ /about/? [R=301,L]
RewriteCond %{QUERY_STRING} (^|&)attachment_id=29(&|$)
RewriteRule ^$ /dtp-russia/? [R=301,L]
RewriteCond %{QUERY_STRING} (^|&)s=([^&]*)
RewriteRule ^$ /search/?q=%2 [R=301,L,NE]

# old slugs (generated; patterns are matched against the DECODED UTF-8 path, file saved as UTF-8)
RewriteRule ^hello-world/?$ /dtp-russia/ [R=301,L]
RewriteRule ^выборы-и-фальсификация-приморский-кр/?$ /elections-and-rigging-2018/ [R=301,L]
# … 13 more from url_map.csv

# comment feeds of posts, attachment pages, author, pagination, sitemaps, categories
RewriteCond %{REQUEST_URI} !^/en/feed/
RewriteRule ^(en/)?[^/]+/feed/?$ /$1feed/ [R=301,L]
RewriteRule ^dtp-russia/gen340x2_2718402/?$ /dtp-russia/ [R=301,L]
# … other attachment pages from url_map.csv
RewriteRule ^author/[^/]+/?$ /about/ [R=301,L]
RewriteRule ^(en/)?category/uncategorized/?$ /$1archive/ [R=301,L]
RewriteRule ^(en/)?page/[0-9]+/?$ /$1archive/ [R=301,L]
RewriteRule ^wp-sitemap.*\.(xml|xsl)$ /sitemap.xml [R=301,L]

# media with unconfirmed rights -> 410 (generated per original incl. its thumbnails)
RewriteRule ^wp-content/uploads/2016/05/gen340x2_2718402(-\d+x\d+)?\.jpg$ - [G,L]
# …

# Cyrillic posts served from ASCII folders (only if WEB-A2 = rewrite; URL in the browser stays the same)
# RewriteRule ^топ-продвинутых-dax-приёмов-в-power-bi-var-topn-rankx-и-друг/?$ /_p/387/ [L]
</IfModule>

<IfModule mod_headers.c>
Header always set X-Content-Type-Options "nosniff"
Header always set Referrer-Policy "strict-origin-when-cross-origin"
Header always set X-Frame-Options "SAMEORIGIN"
Header always set Permissions-Policy "camera=(), microphone=(), geolocation=()"
# HSTS only after HTTPS is verified on production for a few days:
# Header always set Strict-Transport-Security "max-age=31536000"
<FilesMatch "\.html$">
  Header set Cache-Control "no-cache"
</FilesMatch>
<FilesMatch "\.(js|css|json)$">
  Header set Cache-Control "public, max-age=3600"
</FilesMatch>
<FilesMatch "\.(png|jpe?g|webp|svg|ico)$">
  Header set Cache-Control "public, max-age=2592000"
</FilesMatch>
</IfModule>
<IfModule mod_deflate.c>
AddOutputFilterByType DEFLATE text/html text/css text/javascript application/javascript application/json application/xml image/svg+xml
</IfModule>
```
Политика CSP задаётся `<meta http-equiv="Content-Security-Policy">` в HTML (как в отчётах), чтобы не зависеть от `.htaccess`. Если `.htaccess` окажется недоступен: сайт работает; теряются 301/410 и заголовки — тогда для старых slug генерируются страницы-заглушки с `<link rel="canonical">` и `<meta http-equiv="refresh" content="0; url=…">` (хуже 301, но лучше 404).

## 5. Метаданные страниц

| Поле | Источник | Правило |
|---|---|---|
| `<title>` | заголовок материала | «Заголовок — Q-Stat»; уникален; ≤ 65 знаков, иначе без суффикса |
| meta description | `meta.toml: description.<lang>` (пишется при миграции, утверждает владелец); иначе первый абзац | 120–160 знаков, уникален (проверка сборки) |
| canonical | URL материала | абсолютный https, без www, со слешем, кириллица — percent-encoding нижнего регистра |
| `og:title` / `og:description` | = title (без суффикса) / description | |
| `og:image` | обложка с подтверждёнными правами; иначе сгенерированная карточка 1200×630 (логотип + заголовок) | никогда — стороннее фото |
| `og:type`, `og:locale` | `article` / `website`; `ru_RU`, `en_US` (+ `og:locale:alternate`) | |
| `hreflang` | пары RU/EN | только если обе версии существуют; `x-default` → RU |
| JSON-LD | записи — `BlogPosting` (headline, datePublished, dateModified, inLanguage, image, author, publisher, mainEntityOfPage); исследования — `Article` + `isBasedOn` (источники данных); главная — `WebSite` + `SearchAction`; везде `BreadcrumbList` | `author` — «Q-Stat» (Organization) или имя владельца (решение WEB-D6) |
| `datePublished` | исходная дата публикации | для dtp — по решению WEB-D3; `dateModified` — исходная дата изменения, а при добавлении блока 2026 — дата блока |

`sitemap.xml`: все индексируемые страницы RU и EN, `lastmod` = дата изменения материала (не дата сборки), `xhtml:link` для пар языков; отчёты — с датой сборки данных. `robots.txt`: `User-agent: *`, `Allow: /`, `Disallow: /search/?`, `Sitemap: https://q-stat.ru/sitemap.xml`. RSS: 20 последних материалов, полный текст как в WordPress (`rss_use_excerpt=0`).

## 6. Риски

| Риск | Вероятность | Мера |
|---|---|---|
| Колебание позиций после смены вёрстки | высокая (временно) | сохранить URL, заголовки, тексты; не менять всё одновременно; не гарантировать позиции |
| Бесконечный редирект HTTPS за прокси | высокая при наивном правиле | вариант A (панель) или проверенный B; тест на поддомене |
| Кириллические имена файлов при FTP | средняя | FTPS-клиент с UTF-8 (FileZilla: «Принудительно UTF-8») или ASCII-каталоги + rewrite (WEB-A2); тест на поддомене |
| `.htaccess` не применяется | низкая (сейчас работает) | заглушки с canonical + refresh |
| Заглавные буквы в старых внешних ссылках | низкая | ссылок не найдено; принять 404 |
| Потеря EN-трафика | средняя | сохранить `/en/` и hreflang |
| Удаление Метрики (WEB-B9) — нет данных о трафике после переноса | — | Яндекс.Вебмастер (без скриптов на сайте) + журналы хостинга |
| Индексация тестового поддомена | средняя | на тестовом поддомене — `noindex` + `Disallow: /` + пароль/ограничение в панели |
| Дубли через `http://` до переключения | есть сейчас | закрыть при переключении |

После переключения: отправить `sitemap.xml` в Яндекс.Вебмастер и Google Search Console (если используются), проверить «Переезд сайта» не нужен (домен тот же), следить за 404 в журналах 4–8 недель.

**Статус: OWNER-HOLD.**
