"""RU / EN texts of the Almaty air quality report -> web/reports/almaty-air/i18n/{ru,en}.json.

    python -m src.almaty_air.i18n                  # public texts -> web/reports/almaty-air/i18n
    python -m src.almaty_air.i18n --profile full   # texts of the local research copy (build.LOCAL_FULL_REPORT)

T holds the texts of the full local build; ANALYTICAL (the public build: own statistical results of all sources) and
LICENSED (the local licensed-only copy) override the keys that describe sources, licences and limitations
(etl.PROFILES, ALMATY_AIR_DATA_SOURCES §6).

Numbers never live here: placeholders {x} are filled in the browser from data/meta.json and the live selection.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "reports" / "almaty-air" / "i18n"

AAI = "Almaty Air Initiative"
T: dict[str, tuple[str, str]] = {
    # ------------------------------------------------------------------ shell
    "doc_title": ("Качество воздуха в Алматы: где дышится легче — Q-Stat", "Air quality in Almaty: where the air is cleaner — Q-Stat"),
    "report_title": ("Качество воздуха в Алматы: где дышится легче", "Air quality in Almaty: where the air is cleaner"),
    "language": ("Язык", "Language"), "theme": ("Тема", "Theme"), "sections": ("Разделы", "Sections"), "close": ("Закрыть", "Close"),
    "na": ("нет данных", "no data"), "u": ("мкг/м³", "µg/m³"),
    "period_banner": ("PM2.5, мкг/м³ · наблюдения {first} – {last}", "PM2.5, µg/m³ · observations {first} – {last}"),
    "period_info_link": ("данные и методология", "data and methodology"),
    "footer_sources": (
        "Источники: AirData.kz (Kazhydromet, монитор посольства США через OpenAQ; CC BY-NC 4.0) · Almaty Air Initiative, открытые данные датчиков "
        "(AirKaz, Clarity, AirGradient; «для исследований и образования») · архив OpenAQ (Clarity, январь–июнь 2025) · границы районов © участники "
        "OpenStreetMap (ODbL). Расчёты Q-Stat, 2026. Внешние запросы — только карта OpenStreetMap в разделе «География», после её включения.",
        "Sources: AirData.kz (Kazhydromet, the US Embassy monitor via OpenAQ; CC BY-NC 4.0) · Almaty Air Initiative open sensor data (AirKaz, "
        "Clarity, AirGradient; “for research and education”) · OpenAQ archive (Clarity, January–June 2025) · district boundaries © OpenStreetMap "
        "contributors (ODbL). Calculations by Q-Stat, 2026. External requests: only the OpenStreetMap map in Geography, after you enable it."),
    "tab_overview": ("Обзор", "Overview"), "tab_geography": ("География", "Geography"), "tab_districts": ("Районы", "Districts"),
    "tab_dynamics": ("Динамика", "Dynamics"), "tab_seasonality": ("Сезонность", "Seasonality"), "tab_episodes": ("Эпизоды", "Episodes"),
    "tab_quality": ("Данные и методология", "Data and methodology"),
    # ------------------------------------------------------------------ common labels
    "net_lowcost": ("Недорогие датчики", "Low-cost sensors"), "net_reference": ("Эталонные станции", "Reference monitors"),
    "src_lowcost": (f"{AAI} (AirKaz, Clarity, AirGradient); архив OpenAQ (Clarity)", f"{AAI} (AirKaz, Clarity, AirGradient); OpenAQ archive (Clarity)"),
    "src_reference": ("AirData.kz: Казгидромет и посольство США (OpenAQ)", "AirData.kz: Kazhydromet and the US Embassy (OpenAQ)"),
    "lbl_period": ("Период", "Period"), "lbl_source": ("Источник", "Source"), "lbl_unit": ("Единица", "Unit"), "lbl_note": ("Примечание", "Note"),
    "unit_daily_mean": ("PM2.5, мкг/м³, среднесуточные значения", "PM2.5, µg/m³, daily means"),
    "unit_monthly_mean": ("PM2.5, мкг/м³, среднее за месяц из суточных значений", "PM2.5, µg/m³, monthly mean of daily values"),
    "unit_period_mean": ("PM2.5, мкг/м³, среднее за период из суточных значений", "PM2.5, µg/m³, period mean of daily values"),
    "unit_hourly_mean": ("PM2.5, мкг/м³, средние по часам местного времени", "PM2.5, µg/m³, means by hour of local time"),
    "unit_days": ("число дней", "number of days"), "unit_valid_share": ("доля валидных суток в месяце", "share of valid days in the month"),
    "unit_ds_table": ("PM2.5, мкг/м³; доли — от валидных суток района", "PM2.5, µg/m³; shares of the district's valid days"),
    "all_years": ("Все годы", "All years"), "all_years_short": ("все годы", "all years"), "all_winters": ("Все зимы", "All winters"),
    "season_all": ("Весь год", "Whole year"), "season_winter": ("Зима", "Winter"), "season_spring": ("Весна", "Spring"),
    "season_summer": ("Лето", "Summer"), "season_autumn": ("Осень", "Autumn"),
    "season_heating": ("Холодные месяцы (ноя–мар)", "Cold months (Nov–Mar)"), "season_nonheating": ("Тёплые месяцы (май–сен)", "Warm months (May–Sep)"),
    "partial_year": ("неполный год", "incomplete year"), "partial_short": ("неполный", "incomplete"),
    "f_net": ("Сеть", "Network"), "f_year": ("Год", "Year"), "f_season": ("Сезон", "Season"), "f_from": ("С", "From"), "f_to": ("по", "to"),
    "f_district": ("Район", "District"), "f_station": ("Станция", "Station"), "all_districts": ("Все районы", "All districts"),
    "all_stations": ("Все станции", "All stations"), "reset": ("Сбросить фильтры", "Reset filters"),
    "note_partial": ("Выбран неполный год: данные сети в этом году — {from} – {to}. Значения нельзя сравнивать с годовыми средними других лет — для сравнения используйте одинаковые месяцы (раздел «Динамика»).",
                     "An incomplete year is selected: the network's data in this year cover {from} – {to}. Its values are not comparable with annual means of other years — compare the same months instead (Dynamics)."),
    "note_reference": ("Эталонная сеть после контроля качества редкая: многие каналы PM2.5 Казгидромета отключены как неисправные, пять адресных постов исключены (тип прибора не подтверждён), в расчёт попадают 1–2 поста в год. Используйте её для сверки, а не для рейтинга районов.",
                       "The reference network is sparse after quality control: many Kazhydromet PM2.5 channels are removed as faulty and five address-named posts are excluded (instrument type not confirmed), so 1–2 monitors a year qualify. Use it as a cross-check, not for ranking districts."),
    "note_few_districts": ("Сопоставимые станции есть только в {n} из 8 районов: среднее по городу описывает эти районы, а не весь город.",
                           "Comparable stations exist in only {n} of 8 districts: the city value describes these districts, not the whole city."),
    "note_no_comparable": ("В выбранном периоде нет станций с достаточным покрытием (≥ 75 % суток и ≥ 50 % суток каждого месяца).",
                           "No station has enough coverage in the selected period (≥ 75 % of days and ≥ 50 % of the days of every month)."),
    "city": ("Город (среднее районов)", "City (mean of districts)"), "city_short": ("Город", "City"), "district": ("Район", "District"), "station": ("Станция", "Station"),
    "stations": ("Станций", "Stations"), "provider": ("Поставщик", "Provider"), "providers": ("Поставщики", "Providers"), "network": ("Сеть", "Network"),
    "coordinates": ("Координаты", "Coordinates"), "status": ("Статус", "Status"), "area": ("Территория", "Area"), "ratio": ("Отношение", "Ratio"),
    "period": ("Период", "Period"), "date": ("Дата", "Date"), "count": ("Количество", "Count"), "note": ("Примечание", "Note"),
    "mean": ("Среднее", "Mean"), "median": ("Медиана", "Median"), "p90": ("90-й перц.", "90th pct."), "p95": ("95-й перц.", "95th pct."),
    "m_mean": ("Среднее", "Mean"), "m_p95": ("95-й перцентиль суточных значений", "95th percentile of daily values"),
    "coverage": ("Покрытие", "Coverage"), "comparable": ("в рейтинге", "ranked"),
    "not_comparable": ("недостаточное покрытие — не участвует в рейтинге", "insufficient coverage — not ranked"),
    "not_comparable_short": ("мало данных", "insufficient data"),
    "no_comparable_stations": ("нет станций с достаточным покрытием", "no station with enough coverage"),
    "stations_n": ("станций: {n}", "stations: {n}"), "districts_n": ("районов: {n}", "districts: {n}"),
    "stations_comparable": ("Станций в расчёте / всего", "Stations used / total"),
    "days_above_15": ("Дни > 15 (ВОЗ)", "Days > 15 (WHO)"), "days_above_375": ("Дни > 37,5", "Days > 37.5"),
    "days_short": ("дн.", "days"), "valid_days": ("Валидных суток", "Valid days"), "valid_days_short": ("валидных суток", "valid days"),
    "station_period": ("Период работы", "Operating period"), "daily_mean": ("Среднесуточное, мкг/м³", "Daily mean, µg/m³"),
    "reporting": ("Сообщали", "Reporting"), "threshold": ("Порог", "Threshold"), "whole_history": ("вся история", "whole history"),
    "who_daily": ("Рекомендация ВОЗ (сутки)", "WHO guideline (24 h)"), "who_daily_short": ("ВОЗ 15", "WHO 15"),
    "prov_airgradient": ("AirGradient (AAI)", "AirGradient (AAI)"), "prov_clarity": ("Clarity", "Clarity"), "prov_airkaz": ("AirKaz", "AirKaz"),
    "prov_kazhydromet": ("Казгидромет", "Kazhydromet"), "prov_us_embassy": ("Посольство США", "US Embassy"),
    "data_origin": ("Набор данных", "Dataset"), "origin_airdata": ("AirData.kz", "AirData.kz"), "origin_aai": (AAI, AAI),
    "origin_aai_openaq": (f"{AAI} + архив OpenAQ (январь–июнь 2025)", f"{AAI} + OpenAQ archive (January–June 2025)"),
    "origin_aai_openaq_short": ("I пол. 2025 из OpenAQ", "H1 2025 from OpenAQ"),
    "origin_openaq": ("Архив OpenAQ (CC0 1.0)", "OpenAQ archive (CC0 1.0)"),
    "moved": ("Перемещалась", "Moved"), "moved_note": ("координаты менялись более чем на 250 м — каждое положение считается отдельной станцией",
                                                     "coordinates changed by more than 250 m — each position is a separate station"),
    "interval": ("Интервал", "Interval"), "two_hourly_note": ("показания раз в 2 часа в {n} мес. (норма суток — 9 из 12)", "readings every 2 hours in {n} months (a day needs 9 of 12)"),
    "two_hourly_short": ("раз в 2 часа", "every 2 hours"),
    # ------------------------------------------------------------------ overview
    "ov_intro": ("<b>Где в Алматы воздух чище на длинной дистанции, а не в отдельный момент.</b> Показатель — концентрация мелкодисперсных частиц PM2.5 "
                 "(мкг/м³), усреднённая по суткам местного времени. Недорогие датчики и эталонные станции не смешиваются; в рейтинг попадают только станции, "
                 "работавшие большую часть выбранного периода. Сеть и период действуют на все показатели раздела; фильтр района — на карточки показателей и график по месяцам, "
                 "а рейтинг районов, карта и выводы всегда показывают все районы (это указано в строке «Территория» каждой карточки).",
                 "<b>Where in Almaty the air is cleaner over the long run, not at a single moment.</b> The measure is the concentration of fine particulate "
                 "matter PM2.5 (µg/m³) averaged over local days. Low-cost sensors and reference monitors are never mixed; only stations that worked through most "
                 "of the selected period are ranked. Network and period drive every figure of the section; the district filter applies to the indicator tiles and the "
                 "monthly chart, while the district bars, the map and the findings always cover all districts (the “Area” label of each card says which)."),
    "k_mean": ("Средняя концентрация", "Mean concentration"), "k_mean_meta": ("{area}; среднее суточных значений", "{area}; mean of daily values"),
    "k_median": ("Медиана", "Median"), "k_median_meta": ("медиана суточных значений", "median of daily values"),
    "k_stations": ("Станции с достаточным покрытием", "Stations with enough coverage"), "k_stations_meta": ("из {n} станций с данными в сети", "of {n} stations of the network"),
    "k_obs": ("Валидные наблюдения", "Valid observations"), "k_obs_meta": ("часовые показания станций в расчёте", "hourly readings of the stations used"),
    "k_who": ("Дни выше рекомендации ВОЗ", "Days above the WHO guideline"), "k_who_meta": ("> 15 мкг/м³ за сутки: {n} из {of} суток", "> 15 µg/m³ (24 h): {n} of {of} days"),
    "k_period": ("Период наблюдений", "Observation period"),
    "ov_dyn_title": ("Динамика по месяцам", "Monthly dynamics"),
    "ov_dyn_note": ("Линия — месяцы со значением города не менее чем за 75 % суток; полые точки — неполные месяцы (не менее 7 суток с данными, описательно; "
                    "в подсказке — число суток и покрытие); разрыв — данных нет. Пропуски не соединяются и не заполняются. Красная линия — суточная "
                    "рекомендация ВОЗ (15 мкг/м³), ориентир, а не месячная норма.",
                    "The line: months with a city value on at least 75 % of their days; hollow points: incomplete months (at least 7 days with data, descriptive; "
                    "the tooltip gives the days and coverage); a gap: no data. Gaps are neither bridged nor filled. The red line is the WHO 24-hour guideline "
                    "(15 µg/m³), a reference, not a monthly standard."),
    "ov_districts_title": ("Районы: средняя концентрация", "Districts: mean concentration"),
    "ov_districts_note": ("Пунктир — район без станций с достаточным покрытием. Красная линия — среднегодовая рекомендация ВОЗ (5 мкг/м³); она относится к годовому среднему.",
                          "Dashed bars: no station with enough coverage. Red line: the WHO annual guideline (5 µg/m³), meaningful for annual means."),
    "ov_map_title": ("Станции на карте", "Stations on the map"),
    "ov_map_note": ("Цвет — среднее за период. Полые кружки — станции с недостаточным покрытием. Подробная карта — во вкладке «География».",
                    "Colour = mean of the period. Hollow circles: not enough coverage. The detailed map is on the Geography tab."),
    "ov_findings_title": ("Главное по выбранным фильтрам", "Key findings for the selection"),
    "ov_findings_note": ("Формулировки строятся из рассчитанных значений текущего выбора и меняются вместе с фильтрами.",
                         "Sentences are built from the values computed for the current selection and change with the filters."),
    "districts_aria": ("Районы по средней концентрации PM2.5", "Districts by mean PM2.5"), "monthly_aria": ("Средние PM2.5 по месяцам", "Monthly mean PM2.5"),
    "fd_districts": ("Самый чистый воздух среди {n} районов с достаточным покрытием — <b>{lo}</b> ({lov} мкг/м³), самый загрязнённый — <b>{hi}</b> ({hiv} мкг/м³): разница в {ratio} раза.",
                     "Among {n} districts with enough coverage the cleanest air is in <b>{lo}</b> ({lov} µg/m³), the most polluted in <b>{hi}</b> ({hiv} µg/m³): {ratio} times higher."),
    "fd_no_districts": ("Для выбранного периода недостаточно данных, чтобы сравнить районы.", "There are not enough data to compare districts in this period."),
    "fd_stations": ("Самые низкие средние среди станций с достаточным покрытием: {list}.", "Lowest means among stations with enough coverage: {list}."),
    "fd_north_south": ("Южная треть станций (ближе к горам) — в среднем <b>{s}</b> мкг/м³, северная треть — <b>{n}</b> мкг/м³ (по {k} станций): на севере в {ratio} раза выше.",
                       "The southern third of stations (nearer the mountains) averages <b>{s}</b> µg/m³, the northern third <b>{n}</b> µg/m³ ({k} stations each): {ratio} times higher in the north."),
    "fd_who": ("Средняя по городу — <b>{mean}</b> мкг/м³, в {x} раза выше среднегодовой рекомендации ВОЗ (5). Суточная рекомендация (15) превышена в <b>{share}</b> суток ({n} из {of}).",
               "The city mean is <b>{mean}</b> µg/m³, {x} times the WHO annual guideline (5). The 24-hour guideline (15) is exceeded on <b>{share}</b> of days ({n} of {of})."),
    "fd_season": ("Зимой средняя по городу <b>{w}</b> мкг/м³, летом <b>{s}</b> — в {x} раза ниже.", "In winter the city mean is <b>{w}</b> µg/m³, in summer <b>{s}</b> — {x} times lower."),
    "fd_caveat": ("Недорогие оптические датчики дают оценку, а не эталонное измерение; сравнение сетей — во вкладке «Данные и методология».",
                  "Low-cost optical sensors give an estimate, not a reference measurement; the networks are compared on the Data and methodology tab."),
    # ------------------------------------------------------------------ map / geography
    "map_aria": ("Карта станций Алматы с цветом по средней концентрации PM2.5", "Map of Almaty stations coloured by mean PM2.5"),
    "map_note": ("На карте только измеренные точки: значения между станциями не интерполируются — данных недостаточно, чтобы судить об отдельной улице или доме. "
                 "Ромбы — эталонные станции, кружки — недорогие датчики. Щелчок по району выбирает район, по точке — станцию. Границы районов © участники OpenStreetMap (ODbL).",
                 "Only measured points are drawn: values between stations are not interpolated — the data cannot speak for a particular street or building. "
                 "Diamonds are reference monitors, circles low-cost sensors. Click a district to select it, a point to open the station. District boundaries © OpenStreetMap contributors (ODbL)."),
    "geo_intro": ("Каждая точка — реальная станция. Цвет — средняя концентрация за выбранный период; полые точки работали слишком мало, чтобы сравнивать их с остальными. "
                  "Выберите станцию на карте или в таблице, чтобы увидеть её историю, и вторую — для прямого сравнения по одним и тем же суткам.",
                  "Every point is a real station. Colour = mean concentration in the selected period; hollow points worked too little to be compared. "
                  "Pick a station on the map or in the table to see its history, and a second one to compare them on the same days."),
    "show_choropleth": ("Закрасить районы", "Shade districts"), "geo_map_title": ("Карта станций", "Station map"),
    "geo_station_title": ("Станция", "Station"), "geo_pick_hint": ("Выберите станцию на карте, в таблице или в фильтре.", "Pick a station on the map, in the table or in the filter."),
    "compare_none": ("— не сравнивать —", "— no comparison —"), "compare_with": ("Сравнить с", "Compare with"), "clear_station": ("Снять выбор", "Clear"),
    "geo_history_title": ("История станции по месяцам", "Station history by month"),
    "geo_history_note": ("Вся история станции независимо от фильтра периода; месяц показан при ≥ 75 % валидных суток.", "Whole history regardless of the period filter; a month is shown with ≥ 75 % valid days."),
    "geo_compare_title": ("Прямое сравнение двух станций", "Direct comparison of two stations"),
    "geo_compare_note": ("Используются только сутки, когда обе станции дали валидное значение.", "Only days on which both stations have a valid value are used."),
    "compare_summary": ("За {n} общих суток: <b>{a}</b> — {ma} мкг/м³, <b>{b}</b> — {mb} мкг/м³. Вторая станция грязнее в {higher} общих суток.",
                        "Over {n} common days: <b>{a}</b> — {ma} µg/m³, <b>{b}</b> — {mb} µg/m³. The second station is higher on {higher} of the common days."),
    "compare_few": ("Слишком мало общих суток для сравнения ({n}).", "Too few common days to compare ({n})."),
    "compare_aria": ("Суточные значения двух станций", "Daily values of two stations"), "station_history_aria": ("История станции по месяцам", "Station history by month"),
    "geo_table_title": ("Все станции выбранного периода", "All stations in the selected period"),
    # ------------------------------------------------------------------ districts
    "ds_intro": ("Значение района — среднее суточных значений его станций с достаточным покрытием (каждая станция с равным весом). "
                 "Районы без таких станций не ранжируются и перечислены отдельно. Щёлкните заголовок столбца, чтобы отсортировать таблицу.",
                 "A district value is the mean of the daily values of its stations with enough coverage (equal weight per station). Districts without such stations "
                 "are not ranked and are listed separately. Click a column header to sort."),
    "ds_table_title": ("Рейтинг районов", "District ranking"),
    "ds_table_note": ("⚠ — в районе только одна станция с достаточным покрытием: значение описывает одну точку. Перцентили — по суточным значениям района. "
                      "Колонка зимы относится к той же сети и тому же году (декабрь предыдущего года + январь–февраль).",
                      "⚠ — only one station with enough coverage: the value describes one point. Percentiles are of the district's daily values. "
                      "The winter column uses the same network and year (December of the previous year + January–February)."),
    "ds_rest_title": ("Районы без достаточного покрытия", "Districts without enough coverage"),
    "ds_rest_cov": ("покрытие {cov}, станций {n} — не ранжируется", "coverage {cov}, stations {n} — not ranked"),
    "ds_rest_none": ("нет станций с достаточным покрытием (станций с данными: {n})", "no station with enough coverage (stations with data: {n})"),
    "ds_rest_note": ("Отсутствие района в рейтинге не означает чистый воздух — это отсутствие данных.", "A district missing from the ranking does not mean clean air — it means missing data."),
    "ds_bar_mean": ("Средняя концентрация", "Mean concentration"), "ds_bar_winter": ("Зимнее загрязнение: {w}", "Winter pollution: {w}"),
    "ds_bar_winter_note": ("Станции и районы проверяются на покрытие отдельно для зимних суток.", "Coverage is checked separately on the winter days."),
    "ds_p95_title": ("Самые загрязнённые сутки: 95-й перцентиль", "The worst days: 95th percentile"),
    "ds_p95_note": ("В 5 % суток района концентрация была выше этого значения.", "On 5 % of the district's days the concentration was above this value."),
    # ------------------------------------------------------------------ dynamics
    "dyn_intro": ("Годы сравниваются по одним и тем же месяцам: выберите месяцы в фильтре или нажмите кнопку справа, чтобы сравнить все годы по месяцам, полностью прошедшим в последнем году данных. "
                  "Каждый год использует свои станции с достаточным покрытием, поэтому состав станций между годами меняется.",
                  "Years are compared on the same months: choose months in the filter or press the button to compare every year on the months fully observed in the last year of data. "
                  "Each year uses its own stations with enough coverage, so the set of stations changes between years."),
    "same_months": ("Сравнить годы за {m1}–{m2}", "Compare years on {m1}–{m2}"),
    "yearly_window": ("Во всех годах одни и те же даты: {from} – {to}.", "The same dates in every year: {from} – {to}."),
    "yearly_incomplete": ("* — данные покрывают окно года не полностью: {list}.", "* — the data do not cover the whole window of the year: {list}."),
    "lbl_area": ("Территория", "Area"),
    "scope_all": ("город и все районы (фильтр района здесь не применяется)", "the city and all districts (the district filter does not apply here)"),
    "scope_city": ("город (среднее районов)", "the city (mean of districts)"),
    "scope_city_and": ("город и {area}", "the city and {area}"),
    "no_area_data": ("Нет данных: у территории «{area}» нет станций с достаточным покрытием в выбранной сети и периоде. Данные других территорий сюда не подставляются.",
                     "No data: “{area}” has no station with enough coverage in the selected network and period. Data of other areas are never shown in its place."),
    "no_area_data_short": ("{area}: нет данных в выбранной сети и периоде (на графике не показан)", "{area}: no data in the selected network and period (not drawn)"),
    "sparse_label": ("Станции: {list}", "Stations: {list}"),
    "fd_sparse": ("Достаточное покрытие только у {n} станц.: {list}. Этого мало для рейтинга районов и вывода о городе в целом — значения описывают эти точки.",
                  "Only {n} station(s) have enough coverage: {list}. That is too few to rank districts or describe the whole city — the values describe these points."),
    "default_period": ("Период по умолчанию", "Default period"),
    "month_incomplete": ("неполный месяц: {n} сут. с данными, покрытие {cov} — описательно", "incomplete month: {n} days with data, coverage {cov} — descriptive"),
    "who_daily_monthly": ("ВОЗ 15 — суточная рекомендация (ориентир)", "WHO 15 — 24-hour guideline (reference)"),
    "gmode": ("Режим карты", "Map mode"),
    "gmode_desc": ("Доступные наблюдения", "Available observations"),
    "gmode_strict": ("Строго сопоставимые данные", "Strictly comparable data"),
    "gmode_desc_note": ("доступные наблюдения — среднее станции по её валидным суткам в выбранных месяцах; показано при ≥ 30 сутках и полноте ≥ 50 % относительно периода работы станции (станций со значением: {n}); станции наблюдали разные годы — значения несопоставимы напрямую",
                        "available observations — a station's mean over its valid days in the selected months; shown with ≥ 30 days and ≥ 50 % completeness within the station's operating period ({n} stations with a value); stations observed different years — values are not directly comparable"),
    "gmode_strict_note": ("строго сопоставимые данные — только станции с ≥ 75 % суток всего периода и ≥ 50 % суток каждого месяца (станций со значением: {n})",
                          "strictly comparable data — only stations with ≥ 75 % of the days of the whole period and ≥ 50 % of every month ({n} stations with a value)"),
    "geo_too_few": ("мало данных (< 30 суток или полнота < 50 % периода работы)", "too few data (< 30 days or < 50 % of the operating period)"),
    "geo_observed": ("Наблюдения", "Observed"), "geo_seasons": ("Сезонов с данными", "Seasons with data"), "geo_years": ("Лет с данными", "Years with data"),
    "geo_cov_operating": ("Полнота за период работы", "Completeness in operating period"),
    "geo_cov_selection": ("Полнота за весь выбранный период", "Completeness in the whole selection"),
    "geo_desc_warning": ("Описательное значение: станции работали в разные годы, поэтому их средние несопоставимы напрямую.",
                         "Descriptive value: stations worked in different years, so their means are not directly comparable."),
    "osm_enable_text": ("<b>Карта OpenStreetMap с улицами, зданиями и номерами домов.</b> Её фрагменты (тайлы) и поиск адреса загружаются с серверов "
                        "OpenStreetMap Foundation (tile.openstreetmap.org, nominatim.openstreetmap.org): ваш браузер передаст им IP-адрес и адрес этой страницы. "
                        "Без включения работает векторная карта ниже. Выбор сохраняется только в этом браузере.",
                        "<b>OpenStreetMap map with streets, buildings and house numbers.</b> Its tiles and the address search are loaded from the servers of the "
                        "OpenStreetMap Foundation (tile.openstreetmap.org, nominatim.openstreetmap.org): your browser will send them its IP address and the address of "
                        "this page. Without it the vector map below works. The choice is kept in this browser only."),
    "osm_enable_btn": ("Показать карту OpenStreetMap", "Show the OpenStreetMap map"),
    "osm_disable": ("Отключить карту OpenStreetMap", "Turn the OpenStreetMap map off"),
    "osm_disabled": ("Карта OpenStreetMap отключена; показана векторная карта.", "The OpenStreetMap map is off; the vector map is shown."),
    "osm_fallback": ("Карта OpenStreetMap сейчас недоступна — показана векторная карта районов.", "The OpenStreetMap map is not available now — the vector map of districts is shown."),
    "layer_stations": ("Станции", "Stations"), "layer_sectors": ("Сектора ближайших станций", "Nearest-station sectors"), "layer_districts": ("Районы", "Districts"),
    "legend_title": ("PM2.5, мкг/м³, среднее за период", "PM2.5, µg/m³, period mean"),
    "sectors_note": ("<b>Сектора</b> — зоны, ближайшие к каждой станции с данными за выбранный период (ячейки Вороного), не дальше {r} км от станции и в "
                     "границах районов. Цвет сектора — значение его станции, а не измеренная концентрация в каждой точке: между станциями воздух не измерялся. "
                     "Щелчок по карте выбирает точку и показывает три ближайшие станции.",
                     "<b>Sectors</b> are the areas nearest to each station with data for the selected period (Voronoi cells), at most {r} km from the station and "
                     "within the districts. A sector's colour is its station's value, not a concentration measured at every point: the air between stations was "
                     "not measured. Click the map to choose a point and see the three nearest stations."),
    "point_hint": ("Щёлкните по карте или найдите адрес, чтобы увидеть ближайшие станции.", "Click the map or search an address to see the nearest stations."),
    "point_coords": ("Выбранная точка", "Chosen point"), "distance": ("Расстояние", "Distance"), "open_card": ("Карточка", "Card"),
    "m_short": ("м", "m"), "km_short": ("км", "km"),
    "nearest_none": ("В выбранном периоде нет станций с данными.", "No station has data in the selected period."),
    "point_disclaimer": ("Значения — средние ближайших станций за выбранный период, а не измерение качества воздуха по этому адресу.",
                         "The values are the nearest stations' means for the selected period, not a measurement of the air at this address."),
    "point_disclaimer_desc": ("Значения — описательные средние ближайших станций за неполный период, а не измерение качества воздуха по этому адресу.",
                              "The values are the nearest stations' descriptive means for an incomplete period, not a measurement of the air at this address."),
    "search_placeholder": ("Адрес в Алматы: улица, дом", "Address in Almaty: street, house"), "search_btn": ("Найти", "Search"),
    "search_wait": ("Поиск…", "Searching…"), "search_none": ("Ничего не найдено", "Nothing found"), "search_error": ("Поиск недоступен", "Search is not available"),
    "search_attr": ("Поиск адреса: Nominatim, данные © участники OpenStreetMap (ODbL). Запрос отправляется только по кнопке.",
                    "Address search: Nominatim, data © OpenStreetMap contributors (ODbL). A request is sent only on the button."),
    "desc_note": ("<b>Описательные показатели — неполные данные.</b> Для выбранного периода строгие сопоставимые значения не рассчитываются: ни одна станция "
                  "не покрывает ≥ 75 % его суток и ≥ 50 % суток каждого месяца (сеть датчиков менялась). Показаны средние по всем имеющимся валидным суткам: "
                  "данные города {from} – {to}, {days} из {of} суток (полнота {cov}), станций с данными — {stations}, часовых наблюдений — {obs}. "
                  "Значения несопоставимы с полными периодами: рейтинг районов, сравнение лет и сравнение с годовой рекомендацией ВОЗ для них не строятся. "
                  "Пропуски не заполняются.",
                  "<b>Descriptive figures — incomplete data.</b> No strict comparable values exist for the selected period: no station covers ≥ 75 % of "
                  "its days and ≥ 50 % of the days of every month (the sensor network changed). Shown are means over all available valid days: city data "
                  "{from} – {to}, {days} of {of} days (completeness {cov}), stations with data: {stations}, hourly readings: {obs}. The values are not "
                  "comparable with full periods: no district ranking, comparison of years or comparison with the WHO annual guideline is made from them. "
                  "Gaps are not filled."),
    "desc_short": ("описательно, неполные данные", "descriptive, incomplete data"),
    "desc_not_ranking": ("описательно, не рейтинг", "descriptive, not a ranking"),
    "k_stations_desc": ("Станции с данными (описательно)", "Stations with data (descriptive)"),
    "ds_desc_title": ("Районы: описательные значения (не рейтинг)", "Districts: descriptive values (not a ranking)"),
    "fd_desc": ("По имеющимся данным средняя по городу — <b>{mean}</b> мкг/м³ (медиана {median}); суточная рекомендация ВОЗ (15) превышена в <b>{share}</b> "
                "суток с данными ({n} из {of}). Это описательные значения неполного периода: строгий рейтинг районов и сравнение с годовой рекомендацией "
                "ВОЗ не строятся; сравнение лет — в разделе «Динамика» по строгим годовым значениям.",
                "From the available data the city mean is <b>{mean}</b> µg/m³ (median {median}); the WHO 24-hour guideline (15) is exceeded on <b>{share}</b> of "
                "the days with data ({n} of {of}). These are descriptive values of an incomplete period: no strict district ranking or comparison with "
                "the WHO annual guideline is made; years are compared in Dynamics on strict annual values."),
    "pre_no_daily": ("В публичной версии суточные ряды районов и станций не публикуются — только их сводные показатели; помесячные значения района — на графике выше.",
                     "The public version does not publish daily series of districts and stations — only their summary figures; the district's monthly values are on the chart above."),
    "pre_no_city_daily": ("Суточный ряд города публикуется только для календарного года сети недорогих датчиков и только по суткам, объединяющим не менее трёх районов.",
                          "The city's daily series is published only for a calendar year of the low-cost network and only for days that combine at least three districts."),
    "pre_single_monthly": ("{area}: помесячные значения района с одной станцией не публикуются", "{area}: monthly values of a single-station district are not published"),
    "pre_hidden_area": ("Значения этой территории в выбранном периоде не публикуются: они описывают одну станцию, а показатели отдельных станций публикуются только за календарный год и полный сезон.",
                        "This area's values for the selected period are not published: they describe a single station, and single-station figures are published only for a calendar year and a complete season."),
    "pre_hidden_note": ("Часть значений не показана: показатели, описывающие одну станцию, публикуются только за календарный год и полный сезон; помесячные значения районов с одной станцией не публикуются.",
                        "Some values are not shown: figures that describe a single station are published only for a calendar year and a complete season; monthly values of single-station districts are not published."),
    "pre_top_hidden": ("Самые загрязнённые сутки публикуются только для города за календарный год (по суткам, объединяющим не менее трёх районов): суточные значения районов и отдельных станций в публичной версии не раскрываются.",
                       "The most polluted days are published only for the city in a calendar year (days combining at least three districts): daily values of districts and single stations are not disclosed in the public version."),
    "pre_history_note": ("Средние станции за каждый календарный год (тот же расчёт, что и в таблицах); помесячная и суточная история отдельных станций в публичной версии не публикуется.",
                         "The station's mean in every calendar year (the same calculation as in the tables); monthly and daily histories of single stations are not published in the public version."),
    "pre_compare_note": ("Показатели двух станций за выбранный период. Посуточное сравнение по общим суткам в публичной версии недоступно: суточные ряды станций не публикуются.",
                         "The two stations' figures for the selected period. A day-by-day comparison on common days is not available in the public version: daily station series are not published."),
    "pre_months_note": ("В публичной версии доступны готовые выборки: весь год, сезоны и одинаковые месяцы для сравнения лет ({ranges}); другой диапазон месяцев заменён на январь–декабрь.",
                        "The public version offers precomputed selections: the whole year, seasons and the same months for comparing years ({ranges}); another month range is replaced by January–December."),
    "fd_who_period": ("Средняя за выбранный период — <b>{mean}</b> мкг/м³. Годовая рекомендация ВОЗ (5 мкг/м³) относится к среднему за полный календарный год, поэтому с ней сравнивается только год целиком. Суточная рекомендация (15) превышена в <b>{share}</b> суток ({n} из {of}).",
                      "The mean of the selected period is <b>{mean}</b> µg/m³. The WHO annual guideline (5 µg/m³) applies to a full calendar year, so only whole years are compared with it. The 24-hour guideline (15) is exceeded on <b>{share}</b> of days ({n} of {of})."),
    "dyn_years_title": ("Динамика по годам", "Year by year"), "dyn_years_period": ("каждый год, месяцы: {months}", "each year, months: {months}"),
    "dyn_years_note": ("Каждый год берётся по одним и тем же календарным месяцам. * — данные покрывают эти месяцы года не полностью (даты — под графиком). Точка не ставится, если у района или города недостаточное покрытие. Изменение состава станций между годами может сдвигать уровни.",
                       "Every year uses the same calendar months. * — the data do not cover these months of the year completely (dates under the chart). No point when the district or the city lacks coverage. Changes of the station set between years may shift the levels."),
    "yearly_aria": ("Средние PM2.5 по годам", "Mean PM2.5 by year"),
    "dyn_months_title": ("Динамика по месяцам: город и районы", "Monthly dynamics: city and districts"),
    "dyn_months_note": ("Выберите район или станцию в фильтре, чтобы оставить только их линии. Полые точки — неполные месяцы (не менее 7 суток с данными, описательно); "
                        "разрыв — данных нет. Красная линия — суточная рекомендация ВОЗ, ориентир.",
                        "Pick a district or a station in the filter to keep only their lines. Hollow points: incomplete months (at least 7 days with data, descriptive); "
                        "a gap: no data. The red line is the WHO 24-hour guideline, a reference."),
    "dyn_days_title": ("Суточные значения", "Daily values"), "rolling7": ("Скользящее среднее за 7 суток", "7-day rolling mean"),
    "dyn_days_note": ("Пустые места — сутки без валидного значения; скользящее среднее считается при ≥ 5 значениях из 7.", "Blank gaps are days without a valid value; the rolling mean needs ≥ 5 of 7 values."),
    "daily_missing": ("Без значения: {n} из {of} суток.", "Without a value: {n} of {of} days."), "daily_aria": ("Суточные значения PM2.5", "Daily PM2.5 values"),
    # ------------------------------------------------------------------ seasonality
    "sea_intro": ("Насколько различаются зима и лето и в какие часы концентрации выше. Время — местное гражданское время Алматы (UTC+6 до 1 марта 2024 года, UTC+5 после). "
                  "Профили по часам строятся по всем станциям с валидными сутками выбранной территории.",
                  "How different winter and summer are and at what hours concentrations peak. Time is Almaty local civil time (UTC+6 until 1 March 2024, UTC+5 since). "
                  "Hourly profiles use all stations with valid days in the selected area."),
    "sea_bars_title": ("Средние по сезонам: город и районы", "Seasonal means: city and districts"),
    "sea_bars_note": ("Зима = декабрь предыдущего года + январь–февраль. Пустой столбец — недостаточное покрытие в этом сезоне.", "Winter = December of the previous year + January–February. A missing bar means insufficient coverage in that season."),
    "season_bars_aria": ("Средние PM2.5 по сезонам", "Mean PM2.5 by season"),
    "sea_months_title": ("Средние по месяцам в каждом году", "Monthly means in each year"),
    "sea_months_note": ("Город — среднее районов; месяц показан при ≥ 75 % валидных суток.", "City = mean of districts; a month is shown with ≥ 75 % valid days."),
    "months_by_year_aria": ("Средние PM2.5 по месяцам и годам", "Mean PM2.5 by month and year"),
    "sea_diurnal_title": ("Суточный профиль: {area}", "Daily cycle: {area}"),
    "sea_diurnal_note": ("Рабочие дни — понедельник–пятница, выходные — суббота и воскресенье (праздники не выделяются).", "Working days are Monday–Friday, weekends Saturday–Sunday (holidays are not separated)."),
    "diurnal_summary": ("Ниже всего концентрация около <b>{lo}</b> ({lov} мкг/м³), выше всего — около <b>{hi}</b> ({hiv} мкг/м³).",
                        "Concentrations are lowest around <b>{lo}</b> ({lov} µg/m³) and highest around <b>{hi}</b> ({hiv} µg/m³)."),
    "diurnal_aria": ("Средние PM2.5 по часам суток", "Mean PM2.5 by hour of day"),
    "all_days": ("Все дни", "All days"), "working_days": ("Рабочие дни", "Working days"), "weekends": ("Выходные", "Weekends"),
    "profile_note_short": ("территория: {area}; все станции с валидными сутками", "area: {area}; all stations with valid days"),
    "sea_heat_mh_title": ("Месяц × час суток: {area}", "Month × hour of day: {area}"), "heat_mh_aria": ("Тепловая карта месяц на час", "Heatmap month by hour"),
    "sea_heat_wh_title": ("День недели × час суток: {area}", "Weekday × hour of day: {area}"), "heat_wh_aria": ("Тепловая карта день недели на час", "Heatmap weekday by hour"),
    "wh_note": ("строится по метеорологическим сезонам выбранного года", "built from the meteorological seasons of the selected year"),
    "sea_heating_title": ("Холодные и тёплые месяцы", "Cold and warm months"),
    "sea_heating_note": ("Официальные даты отопительного сезона ежегодно утверждаются акиматом и здесь не используются: сравниваются ноябрь–март и май–сентябрь, переходные апрель и октябрь исключены.",
                         "The official heating-season dates are set by the city every year and are not used here: November–March is compared with May–September; the transitional April and October are left out."),
    # ------------------------------------------------------------------ episodes
    "ep_intro": ("Эпизод — не менее трёх суток подряд со среднесуточным значением выше порога. Сутки без данных прерывают эпизод: пропуск никогда не считается загрязнённым или чистым днём. "
                 "Пороги — суточная рекомендация ВОЗ 2021 (15 мкг/м³) и промежуточные цели (25; 37,5; 50; 75).",
                 "An episode is at least three consecutive days with a daily mean above the threshold. A day without data ends an episode: a gap is never counted as polluted or clean. "
                 "Thresholds are the WHO 2021 24-hour guideline (15 µg/m³) and interim targets (25; 37.5; 50; 75)."),
    "ep_hist_title": ("Распределение суточных значений: {area}", "Distribution of daily values: {area}"),
    "ep_hist_note": ("Валидных суток: {n}. Шаг 5 мкг/м³.", "Valid days: {n}. Bin width 5 µg/m³."), "hist_aria": ("Гистограмма суточных значений", "Histogram of daily values"),
    "ep_top_title": ("Самые загрязнённые сутки: {area}", "The most polluted days: {area}"),
    "ep_top_note": ("Для города указано, сколько районов дали значение в эти сутки.", "For the city: how many districts reported that day."),
    "ep_above_title": ("Сутки выше порогов ВОЗ", "Days above the WHO levels"),
    "ep_above_note": ("Доля — от валидных суток той же территории. Суточная рекомендация ВОЗ задана как 99-й перцентиль: допускается 3–4 превышения в год.",
                      "Shares are of the same area's valid days. The WHO 24-hour guideline is defined as the 99th percentile: 3–4 exceedance days per year are allowed."),
    "ep_runs_title": ("Эпизоды загрязнения по районам", "Pollution episodes by district"),
    "ep_runs_note": ("Эпизод — ≥ {n} суток подряд выше порога; учитываются только районы с достаточным покрытием.", "Episode = ≥ {n} consecutive days above the threshold; only districts with enough coverage."),
    "ep_count": ("Эпизодов", "Episodes"), "ep_longest": ("Самый длинный, сут.", "Longest, days"), "ep_days": ("Суток в эпизодах", "Days in episodes"),
    "ep_longest_dates": ("Даты самого длинного", "Dates of the longest"),
    "ep_fmt": ("{d} суток в эпизодах, самый длинный — {l} сут.", "{d} days in episodes, the longest {l} days"),
    # ------------------------------------------------------------------ quality
    "q_intro": ("Откуда данные, что исключено и почему, как считаются показатели и чем они ограничены. Версия данных: <code>{version}</code>.",
                "Where the data come from, what was excluded and why, how the figures are computed and what limits them. Data version: <code>{version}</code>."),
    "q_sources_title": ("Источники", "Sources"),
    "q_sources_html": (
        "<table><tr><th>Источник</th><th>Что используется</th><th>Лицензия / условия</th></tr>"
        "<tr><td><a href='https://github.com/Almaty-Air-Initiative/kz-open-air-quality-data'>Almaty Air Initiative, kz-open-air-quality-data</a> (коммит {aai})</td>"
        "<td>Сеть недорогих датчиков: часовые PM2.5 AirKaz (2019–2026), Clarity (2022–2025), AirGradient (2025–2026); время в файлах — UTC+5</td>"
        "<td>Файла лицензии нет; в описании — «открыто для исследований и образования». Публикуются только производные агрегаты со ссылкой.</td></tr>"
        "<tr><td><a href='https://github.com/qazybekb/AirDatakz-OpenData'>AirData.kz Open Data</a> (коммит {airdata})</td>"
        "<td>Эталонная сеть: очищенные часовые PM2.5 постов Казгидромета (2020–2026) и монитора посольства США (копия OpenAQ, 2020–2025)</td>"
        "<td>CC BY-NC 4.0 (некоммерческое использование с указанием авторства); данные посольства США на OpenAQ — общественное достояние США</td></tr>"
        "<tr><td><a href='https://docs.openaq.org/aws/about'>Архив OpenAQ</a> (манифест {openaq})</td>"
        "<td>Узлы Clarity за январь–июнь 2025 года, которых нет в файлах AAI; часовое среднее из показаний внутри часа (≥ 2)</td>"
        "<td>Условия OpenAQ: ссылка на OpenAQ и поставщика</td></tr>"
        "<tr><td><a href='https://www.openstreetmap.org/relation/2465058'>OpenStreetMap</a> (снимок {osm})</td><td>Границы 8 районов Алматы (admin_level 6)</td><td>ODbL 1.0, © участники OpenStreetMap</td></tr>"
        "<tr><td><a href='https://www.who.int/publications/i/item/9789240034228'>ВОЗ, Глобальные рекомендации по качеству воздуха, 2021</a></td>"
        "<td>Пороги: 5 мкг/м³ (год), 15 мкг/м³ (сутки, 99-й перцентиль), промежуточные цели</td><td>—</td></tr></table>"
        "<h3>Не использованы</h3><ul>"
        "<li>AirGradient и AirKaz из AirData.kz — те же датчики, что в файлах AAI (повтор). Значения AirGradient у двух агрегаторов различаются: у AAI в среднем на 26 % ниже при корреляции 0,98 — по-видимому, разная коррекция; используется один набор, AAI.</li>"
        "<li>Clarity, опубликованный в файлах AAI через OpenAQ, и «Reference Site» — копии узлов Clarity и монитора посольства США.</li>"
        "<li>WAQI/aqicn — перепубликация (Казгидромет, AirKaz, sensor.community), часть значений пересчитана из индекса AQI.</li>"
        "<li>Датчики IQAir (и PurpleAir через IQAir) — условия IQAir запрещают перепубликацию данных.</li>"
        "<li>Сырые файлы Казгидромета в репозитории AAI (2024–2025) — те же посты, что в AirData.kz, но без очистки неисправных каналов.</li>"
        "<li>AirKaz 2017–2018 из AirData.kz — только суточные значения, полноту суток проверить нельзя.</li>"
        "<li>Kazhydromet напрямую: открытой почасовой истории нет (бюллетени PDF; на data.egov.kz — городские сводки).</li></ul>",
        "<table><tr><th>Source</th><th>What is used</th><th>Licence / terms</th></tr>"
        "<tr><td><a href='https://github.com/Almaty-Air-Initiative/kz-open-air-quality-data'>Almaty Air Initiative, kz-open-air-quality-data</a> (commit {aai})</td>"
        "<td>Low-cost network: hourly PM2.5 of AirKaz (2019–2026), Clarity (2022–2025), AirGradient (2025–2026); file times are UTC+5</td>"
        "<td>No licence file; the description says “open for research and educational use”. Only derived aggregates are published, with attribution.</td></tr>"
        "<tr><td><a href='https://github.com/qazybekb/AirDatakz-OpenData'>AirData.kz Open Data</a> (commit {airdata})</td>"
        "<td>Reference network: cleaned hourly PM2.5 of Kazhydromet monitors (2020–2026) and of the US Embassy monitor (OpenAQ copy, 2020–2025)</td>"
        "<td>CC BY-NC 4.0 (non-commercial, with attribution); US Embassy data on OpenAQ are US public domain</td></tr>"
        "<tr><td><a href='https://docs.openaq.org/aws/about'>OpenAQ archive</a> (manifest {openaq})</td>"
        "<td>Clarity nodes for January–June 2025, missing in the AAI files; hourly mean of the readings within the hour (≥ 2)</td>"
        "<td>OpenAQ terms: credit OpenAQ and the provider</td></tr>"
        "<tr><td><a href='https://www.openstreetmap.org/relation/2465058'>OpenStreetMap</a> (snapshot {osm})</td><td>Boundaries of Almaty's 8 districts (admin_level 6)</td><td>ODbL 1.0, © OpenStreetMap contributors</td></tr>"
        "<tr><td><a href='https://www.who.int/publications/i/item/9789240034228'>WHO global air quality guidelines, 2021</a></td>"
        "<td>Levels: 5 µg/m³ (annual), 15 µg/m³ (24 h, 99th percentile), interim targets</td><td>—</td></tr></table>"
        "<h3>Not used</h3><ul>"
        "<li>AirGradient and AirKaz from AirData.kz — the same sensors as in the AAI files (duplicates). The two aggregators' AirGradient values differ: AAI is 26 % lower on average with r = 0.98 — apparently a different correction; one set, AAI, is used.</li>"
        "<li>Clarity republished in the AAI files via OpenAQ and the “Reference Site” — copies of the Clarity nodes and of the US Embassy monitor.</li>"
        "<li>WAQI/aqicn — republication (Kazhydromet, AirKaz, sensor.community), partly reconverted from the AQI index.</li>"
        "<li>IQAir sensors (and PurpleAir via IQAir) — IQAir's terms forbid republishing the data.</li>"
        "<li>Raw Kazhydromet files in the AAI repository (2024–2025) — the same monitors as in AirData.kz but without removal of faulty channels.</li>"
        "<li>AirKaz 2017–2018 from AirData.kz — daily values only; daily completeness cannot be checked.</li>"
        "<li>Kazhydromet directly: no open hourly history (PDF bulletins; city summaries on data.egov.kz).</li></ul>"),
    "q_networks_title": ("Сети измерений", "Measurement networks"),
    "q_networks_note": ("Сети не смешиваются: эталонные станции и недорогие датчики дают разные уровни, поэтому каждая показывается отдельно и выбирается фильтром «Сеть».",
                        "Networks are never mixed: reference monitors and low-cost sensors give different levels, so each is shown on its own and chosen with the Network filter."),
    "valid_station_days": ("Валидные станцио-сутки", "Valid station-days"), "incomplete_station_days": ("Неполные станцио-сутки", "Incomplete station-days"),
    "default_year": ("Период по умолчанию", "Default period"),
    "q_excl_title": ("Отбор наблюдений", "Selection of observations"), "stage": ("Этап", "Stage"), "reason": ("Причина", "Reason"),
    "stage_lowcost": ("недорогие датчики", "low-cost sensors"), "stage_reference": ("эталонные станции", "reference monitors"),
    "stage_aai": ("файлы AAI", "AAI files"), "stage_airdata": ("файлы AirData.kz", "AirData.kz files"),
    "q_excl_note": ("Числа — часовые показания (для «станций вне города» — станции). Пропуски не заменяются нулями и не заполняются.",
                    "Counts are hourly readings (stations for “stations outside the city”). Gaps are never replaced by zeros or filled."),
    "q_checks_title": ("Проверки метода", "Method checks"),
    "q_checks_html": (
        "<ul><li><b>Часовой пояс.</b> Файлы AAI записаны в постоянном UTC+5 во все годы: ряды монитора посольства США (2023–2025) и датчиков AirGradient (2026) "
        "совпадают с UTC-рядами AirData.kz при сдвиге ровно на 5 часов (посольство — 100 % часов равны). Сутки и часы считаются в местном гражданском времени: "
        "UTC+6 до 1 марта 2024 года, UTC+5 после (постановление правительства РК, tzdata 2024a). Сутки 29 февраля 2024 года длились 25 часов.</li>"
        "<li><b>Повторы.</b> Узлы Clarity, перепубликованные через OpenAQ, совпадают с исходными в 92–94 % часов (±0,5 мкг/м³) при тех же названиях и координатах — исключены как дубли.</li>"
        "<li><b>Восполнение из OpenAQ.</b> Часовые средние, построенные из показаний архива OpenAQ, сравнены с часовыми значениями AAI за декабрь 2024 года: {oq_pairs} пар, "
        "медианная разница {oq_med} мкг/м³, в пределах ±1 мкг/м³ — {oq_w1}, 95-й перцентиль модуля разницы — {oq_p95} мкг/м³. Час из OpenAQ используется, только если в AAI этого часа нет.</li>"
        "<li><b>Единицы.</b> Казгидромет передаёт мг/м³; значение AirData.kz проверяется как исходное × 1000 (несовпадения отбрасываются).</li></ul>",
        "<ul><li><b>Time zone.</b> The AAI files are written in fixed UTC+5 in every year: the US Embassy series (2023–2025) and AirGradient sensors (2026) match the UTC series of "
        "AirData.kz at a shift of exactly 5 hours (Embassy: 100 % of hours equal). Days and hours use local civil time: UTC+6 until 1 March 2024, UTC+5 since "
        "(Government of Kazakhstan resolution; tzdata 2024a). The local day of 29 February 2024 lasted 25 hours.</li>"
        "<li><b>Duplicates.</b> Clarity nodes republished via OpenAQ equal the originals in 92–94 % of hours (±0.5 µg/m³) with the same names and positions — excluded as duplicates.</li>"
        "<li><b>OpenAQ fill.</b> Hourly means built from the OpenAQ archive readings were compared with the AAI hourly values for December 2024: {oq_pairs} pairs, "
        "median difference {oq_med} µg/m³, within ±1 µg/m³: {oq_w1}, 95th percentile of the absolute difference {oq_p95} µg/m³. An OpenAQ hour is used only where AAI has no value.</li>"
        "<li><b>Units.</b> Kazhydromet reports mg/m³; the AirData.kz value is checked as raw × 1000 (mismatches are dropped).</li></ul>"),
    "q_coll_title": ("Недорогие датчики рядом с эталонными станциями", "Low-cost sensors next to reference monitors"),
    "q_coll_note": ("Пары «эталонная станция — датчик» на расстоянии до {m} м; сравниваются только общие сутки. Отношение > 1 — датчик показывает больше эталона. "
                    "Это не калибровка: значения датчиков не корректируются, сети показываются раздельно. Пары с r < 0,5 (например, ПНЗ №28 и ПНЗ №5 в 2023 году: среднее эталона 3–12 мкг/м³ без связи с соседним датчиком) указывают на неисправный канал эталонной станции, который не отсёк контроль качества AirData.kz. "
                    "Адресные посты Казгидромета 155, 157, 159, 299 и 300 исключены из эталонной сети: они стоят в 5–440 м от датчиков AirKaz с теми же адресами и номерами, повторяют их уровень, а осенью 2025 года — и почасовые значения; тип прибора и независимость не подтверждены.",
                    "Pairs of a reference monitor and a sensor within {m} m; only common days are compared. A ratio above 1 means the sensor reads higher. "
                    "This is not a calibration: sensor values are not corrected, and the networks are shown separately. Pairs with r < 0.5 (e.g. PCP #28 and PCP #5 in 2023: reference means of 3–12 µg/m³ unrelated to the nearby sensor) point at a faulty reference channel that AirData.kz quality control did not catch. "
                    "The address-named Kazhydromet posts 155, 157, 159, 299 and 300 are excluded from the reference network: they stand 5–440 m from AirKaz sensors with the same addresses and numbers, repeat their level and, in autumn 2025, their hourly values; instrument type and independence are not confirmed."),
    "reference_station": ("Эталонная станция", "Reference monitor"), "lowcost_station": ("Датчик", "Sensor"), "distance_m": ("Расстояние, м", "Distance, m"),
    "paired_days": ("Общих суток", "Common days"), "mean_reference": ("Эталон, мкг/м³", "Reference, µg/m³"), "mean_lowcost": ("Датчик, мкг/м³", "Sensor, µg/m³"),
    "corr_r": ("Корреляция r", "Correlation r"),
    "suspect": ("канал под подозрением", "suspect channel"),
    "coll_range": ("в медиане {med} (от {lo} до {hi}; {n} пар с r ≥ 0,7)", "{med} in the median ({lo} to {hi}; {n} pairs with r ≥ 0.7)"),
    "q_aai_title": ("Сравнение с отчётом Almaty Air Initiative за 2025 год", "Comparison with the Almaty Air Initiative 2025 report"),
    "aai_published": ("AAI, опубликовано", "AAI, published"), "ours_year": ("Q-Stat, 2025 год", "Q-Stat, 2025"), "ours_jan_sep": ("Q-Stat, январь–сентябрь 2025", "Q-Stat, January–September 2025"),
    "ours_ind_year": ("Q-Stat ориентировочно, 2025", "Q-Stat indicative, 2025"), "ours_ind_jan_sep": ("Q-Stat ориентировочно, янв–сен 2025", "Q-Stat indicative, Jan–Sep 2025"),
    "st_short": ("ст.", "st."),
    "q_aai_note": ("Опубликованные значения — <a href='{url}'>новость AAI</a> и <a href='{report}'>отчёт «Каким был воздух в Алматы в 2025 году?»</a> ({date}); † Ауэзовский и Медеуский опубликованы одним значением. "
                   "Числа AAI используются только для сравнения, не для графиков. Столбец «Q-Stat, 2025 год» по правилам отчёта пуст: ни одна станция не покрывает 2025 год (сеть Clarity работала до 30.09.2025, архив OpenAQ за январь–июнь неполный, AirGradient — с октября). "
                   "«Ориентировочно» — средние района по всем валидным суткам всех его станций без требования к покрытию (в скобках — суток и станций); они нужны только для сопоставления с AAI. Причины расхождений: AAI считала январь–сентябрь по сети Clarity, а с октября добавила около 170 новых датчиков и данные IQAir/OpenAQ; "
                   "правила полноты, привязки к районам и усреднения в отчёте AAI не описаны. Q-Stat не включает IQAir, требует ≥ 75 % суток года и ≥ 50 % суток каждого месяца (датчики, появившиеся в октябре, в годовое среднее 2025 года не входят) и усредняет станции района с равным весом.",
                   "Published values: <a href='{url}'>AAI news post</a> and <a href='{report}'>report “What was the air in Almaty like in 2025?”</a> ({date}); † Auezov and Medeu are published as one value. "
                   "AAI numbers are used for comparison only, never for charts. The “Q-Stat, 2025” column is empty under the report's rules: no station covers 2025 (the Clarity network ran until 30 Sep 2025, the OpenAQ archive for January–June is incomplete, AirGradient starts in October). "
                   "“Indicative” = district means over all valid days of all its stations without the coverage rule (days and stations in brackets); they serve only the comparison with AAI. Reasons for differences: AAI used the Clarity network for January–September and added about 170 new sensors plus IQAir/OpenAQ data from October; "
                   "its completeness, district assignment and averaging rules are not described. Q-Stat leaves out IQAir, needs ≥ 75 % of the year's days and ≥ 50 % of every month's days (sensors installed in October do not enter the 2025 annual mean) and weights the stations of a district equally."),
    "q_cov_title": ("Покрытие данных: станции × месяцы", "Data coverage: stations × months"),
    "q_cov_note": ("Цвет — доля суток месяца с валидным значением станции. Пустые клетки — станция не работала или не дала ни одних валидных суток.",
                   "Colour = share of the month's days with a valid station value. Empty cells: the station did not work or had no valid day."),
    "coverage_aria": ("Тепловая карта покрытия данных", "Data coverage heatmap"),
    "q_stations_title": ("Список станций", "Station list"),
    "q_method_title": ("Методология расчётов", "Methodology"),
    "q_method_html": (
        "<h3>Очистка часовых значений</h3><ul><li>Отрицательные значения и значения ≥ {cap} мкг/м³ исключаются как физически невозможные или предельные показания прибора.</li>"
        "<li>Одно и то же значение ≥ {stuck} часов подряд — «зависший» канал, исключается.</li>"
        "<li>Сутки с медианой ниже {dead} мкг/м³, если таких суток ≥ {deadd} в окне {deadw} суток, — «мёртвый» канал, исключаются.</li>"
        "<li>Повтор часа станции учитывается один раз; станция, сменившая положение более чем на {move} м, становится новой станцией.</li>"
        "<li>Флаг недостоверности источника (is_valid = false) исключает показание. Выбросы по сравнению с соседями не удаляются: местные различия — предмет исследования.</li></ul>"
        "<h3>Сутки, месяцы, периоды</h3><ul><li><b>Сутки</b> валидны при ≥ {day} ожидаемых показаний: 18 из 24 для ежечасных датчиков, 9 из 12 для AirKaz, который до 2024 года "
        "передавал данные раз в 2 часа (интервал определяется по данным каждого месяца). Значение суток — среднее показаний местных суток. Порог 75 % — общепринятый минимум полноты "
        "(например, для 24-часовых средних в US EPA); при нём суточный цикл (утро, вечер, ночь) представлен почти полностью.</li>"
        "<li><b>Месяц</b> показывается при ≥ 75 % валидных суток.</li>"
        "<li><b>Станция в периоде</b> участвует в рейтинге, если её валидные сутки покрывают ≥ {sel} суток периода и ≥ {month} суток каждого календарного месяца периода. "
        "Так станция, работавшая только летом, не сравнивается с круглогодичной.</li>"
        "<li><b>Район</b>: среднее суточных значений его станций из рейтинга (равный вес); метрики района — по его суткам с тем же требованием покрытия.</li>"
        "<li><b>Город</b>: среднее районов (равный вес), сутки засчитываются, если сообщила хотя бы половина районов со станциями. Это среднее по районам со станциями, а не по территории или населению.</li>"
        "<li><b>Год</b>: календарный год местного времени; годы сравниваются по одним и тем же календарным месяцам (январь — последний полный месяц последнего года данных), год с неполным окном отмечается *. Зима 2025 = декабрь 2024 + январь–февраль 2025.</li></ul>"
        "<h3>Показатели</h3><ul><li>Среднее, медиана, 90-й и 95-й перцентили — по суточным значениям (перцентиль с линейной интерполяцией).</li>"
        "<li>Доля суток выше порога = число суток со значением выше порога / число валидных суток той же территории в периоде.</li>"
        "<li>Рекомендации ВОЗ 2021: 5 мкг/м³ — к годовому среднему, 15 мкг/м³ — к суточному (как 99-й перцентиль, 3–4 превышения в год допустимы). Индекс AQI не используется.</li>"
        "<li>Эпизод — ≥ {ep} суток подряд выше порога; пропуск прерывает эпизод.</li>"
        "<li>Тепловая (интерполированная) карта не строится: станции распределены неравномерно, а интерполяция создала бы иллюзию точности там, где измерений нет.</li></ul>",
        "<h3>Cleaning of hourly values</h3><ul><li>Negative values and values ≥ {cap} µg/m³ are dropped as physically impossible or instrument limits.</li>"
        "<li>The same value for ≥ {stuck} hours in a row is a frozen channel and is dropped.</li>"
        "<li>Days with a median below {dead} µg/m³, when ≥ {deadd} such days fall within {deadw} days, are a dead channel and are dropped.</li>"
        "<li>A repeated station-hour counts once; a station that moved more than {move} m becomes a new station.</li>"
        "<li>The source's invalid flag (is_valid = false) drops a reading. Outliers against neighbours are not removed: local differences are what the study measures.</li></ul>"
        "<h3>Days, months, periods</h3><ul><li>A <b>day</b> is valid with ≥ {day} of the expected readings: 18 of 24 for hourly sensors, 9 of 12 for AirKaz, which reported every 2 hours "
        "until 2024 (the interval is detected from the data of each month). The daily value is the mean of the readings of the local day. 75 % is the usual completeness minimum "
        "(e.g. US EPA for 24-hour means); with it the daily cycle (morning, evening, night) is almost fully represented.</li>"
        "<li>A <b>month</b> is shown with ≥ 75 % valid days.</li>"
        "<li>A <b>station in a period</b> is ranked when its valid days cover ≥ {sel} of the period's days and ≥ {month} of the days of every calendar month in it. "
        "A summer-only station is therefore never compared with a year-round one.</li>"
        "<li>A <b>district</b>: mean of the daily values of its ranked stations (equal weight); district metrics are taken over its days with the same coverage rule.</li>"
        "<li>The <b>city</b>: mean of districts (equal weight); a day counts when at least half of the districts with stations reported. It is a mean of districts with stations, not of the territory or the population.</li>"
        "<li>A <b>year</b> is a calendar year of local time; years are compared on the same calendar months (January to the last complete month of the final year of data), a year with an incomplete window is marked *. Winter 2025 = December 2024 + January–February 2025.</li></ul>"
        "<h3>Indicators</h3><ul><li>Mean, median, 90th and 95th percentiles are of daily values (percentiles with linear interpolation).</li>"
        "<li>Share of days above a threshold = days with a value above it / valid days of the same area in the period.</li>"
        "<li>WHO 2021: 5 µg/m³ applies to annual means, 15 µg/m³ to daily means (as the 99th percentile, 3–4 exceedances a year allowed). The AQI index is not used.</li>"
        "<li>An episode is ≥ {ep} consecutive days above a threshold; a gap ends it.</li>"
        "<li>No interpolated heat map is drawn: stations are unevenly spread, and interpolation would suggest precision where nothing was measured.</li></ul>"),
    "q_limits_title": ("Ограничения", "Limitations"),
    "q_limits_html": (
        "<ul><li>Среднее по станциям — не концентрация на всей территории города и не воздействие на население: станции стоят там, где их установили, а не по равномерной сетке.</li>"
        "<li>Недорогие оптические датчики завышают или занижают PM2.5 в зависимости от влажности и состава частиц; у разных агрегаторов одни и те же датчики AirGradient отличаются на ~26 %. Уровни сетей не сравниваются напрямую.</li>"
        "<li>Состав датчиков менялся: AirKaz (2019–2024, редкая сеть), Clarity (с 2023 года), AirGradient (с октября 2025 года, ~170 датчиков). Межгодовые изменения частично отражают смену сети.</li>"
        "<li>Эталонная сеть после удаления неисправных каналов Казгидромета и пяти адресных постов с неподтверждённым прибором редкая (1–2 поста в год с достаточным покрытием); перерывы сбора AirData.kz: 22.12.2025–17.03.2026 и 25.04–08.10.2026.</li>"
        "<li>В файлах AAI нет данных датчиков за январь–июнь 2025 года; узлы Clarity восполнены из архива OpenAQ, AirGradient и AirKaz за этот период отсутствуют.</li>"
        "<li>Границы районов — по снимку OpenStreetMap 2026 года и применяются ко всему периоду; станции вне границ города исключены.</li>"
        "<li>Холодные и тёплые месяцы — календарное приближение отопительного сезона.</li>"
        "<li>Дата данных: недорогие датчики — до последнего файла AAI, эталонные — до последнего обновления AirData.kz (см. раздел «Сети измерений»).</li></ul>",
        "<ul><li>A mean over stations is not the concentration over the whole city or the population's exposure: stations stand where they were installed, not on an even grid.</li>"
        "<li>Low-cost optical sensors over- or under-read PM2.5 depending on humidity and particle mix; the same AirGradient sensors differ by ~26 % between aggregators. Network levels are not compared directly.</li>"
        "<li>The sensor fleet changed: AirKaz (2019–2024, sparse), Clarity (from 2023), AirGradient (from October 2025, ~170 sensors). Changes between years partly reflect the change of network.</li>"
        "<li>The reference network is sparse after removing faulty Kazhydromet channels and five address-named posts with an unconfirmed instrument (1–2 monitors a year with enough coverage); AirData.kz collection gaps: 22 Dec 2025–17 Mar 2026 and 25 Apr–8 Oct 2026.</li>"
        "<li>The AAI files have no sensor data for January–June 2025; Clarity nodes are filled from the OpenAQ archive, AirGradient and AirKaz are missing for that period.</li>"
        "<li>District boundaries are those of a 2026 OpenStreetMap snapshot applied to the whole period; stations outside the city are left out.</li>"
        "<li>Cold and warm months are a calendar approximation of the heating season.</li>"
        "<li>Data date: low-cost sensors up to the last AAI file, reference monitors up to the last AirData.kz update (see Measurement networks).</li></ul>"),
    "q_answers_title": ("Ответы на вопросы исследования", "Answers to the study questions"),
    "q_answers_note": ("Ответы рассчитаны при сборке данных (src/almaty_air/build.py) по сети недорогих датчиков за период по умолчанию; интерактивные разделы позволяют проверить их для других периодов.",
                       "Answers are computed when the data are built (src/almaty_air/build.py) for the low-cost network in the default period; the interactive sections let you check them for other periods."),
    "answers_html": (
        "<ol><li><b>Где воздух в среднем лучше?</b> За {period} ниже всего среднее в районах: {best}.</li>"
        "<li><b>Где хуже?</b> {worst}; разница между крайними районами — в {ratio} раза.</li>"
        "<li><b>Станции с наименьшими концентрациями:</b> {stations}.</li>"
        "<li><b>Север и юг.</b> Южная треть станций — {south} мкг/м³, северная — {north} мкг/м³; в среднем +{slope} мкг/м³ на каждые 10 км к северу.</li>"
        "<li><b>Сохраняется ли рейтинг зимой и летом?</b> Ранговая корреляция районов зимой и летом — {rho} (1 — порядок полностью совпадает). Зимой город — {wcity} мкг/м³, летом — {scity}.</li>"
        "<li><b>Длительные эпизоды</b> (≥ 3 суток подряд выше 37,5 мкг/м³) чаще всего: {ep1}, затем {ep2}; реже всего — {epl}.</li>"
        "<li><b>Время суток.</b> {diurnal}</li>"
        "<li><b>Между годами</b> (недорогие датчики, город, одни и те же месяцы {window}; в скобках — станций в расчёте): {yearly}. * — данные покрывают эти месяцы года не полностью. Уровни разных лет получены разными датчиками и сравниваются осторожно.</li>"
        "<li><b>Зависимость от источника.</b> Эталонная сеть после контроля качества и исключения пяти неподтверждённых постов покрывает лишь 1–2 поста в год и не позволяет ранжировать районы. Рядом стоящие датчик и эталон дают отношение средних {coll} (таблица выше). "
        "Одни и те же датчики AirGradient у двух агрегаторов отличаются на ~26 %. Ориентировочные значения Q-Stat за 2025 год и опубликованные AAI совпадают по порядку районов (ранговая корреляция {rho_aai}), но не точно по величине.</li>"
        "<li><b>Выбор района для жизни.</b> Во всех годах сети недорогих датчиков (одни и те же месяцы), где сопоставимы не менее 6 районов, самое низкое среднее — у южного района ({lowest}), самое высокое — у северного ({highest}); зимой разрыв в абсолютных значениях больше. "
        "Но внутри района разброс средних между станциями доходит до {within} мкг/м³ ({within_d}) при разнице между районами {between} мкг/м³ — ближайшая станция информативнее среднего по району. "
        "Данные не позволяют судить о конкретной улице или доме; летом концентрации низкие почти везде.</li></ol>",
        "<ol><li><b>Where is the air better on average?</b> In {period} the lowest means are in: {best}.</li>"
        "<li><b>Where is it worse?</b> {worst}; the extreme districts differ {ratio} times.</li>"
        "<li><b>Stations with the lowest concentrations:</b> {stations}.</li>"
        "<li><b>North and south.</b> The southern third of stations: {south} µg/m³, the northern third: {north} µg/m³; on average +{slope} µg/m³ per 10 km northwards.</li>"
        "<li><b>Does the ranking hold in winter and summer?</b> Rank correlation of districts between winter and summer: {rho} (1 = same order). City in winter {wcity} µg/m³, in summer {scity}.</li>"
        "<li><b>Long episodes</b> (≥ 3 days in a row above 37.5 µg/m³) are most frequent in {ep1}, then {ep2}; least frequent in {epl}.</li>"
        "<li><b>Time of day.</b> {diurnal}</li>"
        "<li><b>Between years</b> (low-cost sensors, city, the same months {window}; stations used in brackets): {yearly}. * — the data do not cover these months of the year completely. Different years come from different sensors and are compared with care.</li>"
        "<li><b>Dependence on the source.</b> After quality control and the exclusion of five unconfirmed posts the reference network has only 1–2 monitors a year and cannot rank districts. A sensor and a reference monitor standing together give a ratio of means of {coll} (table above). "
        "The same AirGradient sensors differ by ~26 % between the two aggregators. Q-Stat's indicative 2025 values and the AAI publication agree on the order of districts (rank correlation {rho_aai}) but not exactly on the levels.</li>"
        "<li><b>Choosing a district to live in.</b> In every year of the low-cost network (the same months) with at least 6 comparable districts the lowest mean is in a southern district ({lowest}) and the highest in a northern one ({highest}); in winter the absolute gap is larger. "
        "Yet within a district the station means differ by up to {within} µg/m³ ({within_d}) against a gap of {between} µg/m³ between districts — the nearest station says more than the district mean. "
        "The data cannot speak for a particular street or building; in summer concentrations are low almost everywhere.</li></ol>"),
    "diurnal_answer": ("По городу за {period} ниже всего около {lo} ({lov} мкг/м³), выше всего около {hi} ({hiv}); зимой минимум около {wlo}, максимум около {whi}.",
                       "City-wide in {period} the lowest values are around {lo} ({lov} µg/m³), the highest around {hi} ({hiv}); in winter the minimum is around {wlo}, the maximum around {whi}."),
    "q_licence_title": ("Лицензии, атрибуция и дата данных", "Licences, attribution and data date"),
    "q_licence_html": (
        "<p>Производные агрегаты этого отчёта (суточные средние станций, профили, таблицы) публикуются на условиях исходных данных: AirData.kz — CC BY-NC 4.0 (некоммерческое использование, "
        "с указанием авторства и изменений); Almaty Air Initiative — «для исследований и образования» с указанием источника; OpenAQ — с указанием OpenAQ и поставщика; границы районов — ODbL 1.0 "
        "(© участники OpenStreetMap). Почасовые исходные данные не публикуются. Тексты и визуализации Q-Stat — CC BY 4.0, код — Apache-2.0 (см. NOTICE репозитория).</p>"
        "<p>Данные: недорогие датчики — до {lc}, эталонные станции — до {rf}. Обновление: <code>python -m src.almaty_air.update</code> (загрузка → агрегаты → тексты).</p>",
        "<p>The derived aggregates of this report (daily station means, profiles, tables) follow the terms of the source data: AirData.kz — CC BY-NC 4.0 (non-commercial, with attribution and "
        "a note of changes); Almaty Air Initiative — “for research and education” with attribution; OpenAQ — credit OpenAQ and the provider; district boundaries — ODbL 1.0 (© OpenStreetMap "
        "contributors). Hourly source data are not published. Q-Stat texts and visualisations are CC BY 4.0, code Apache-2.0 (see the repository NOTICE).</p>"
        "<p>Data: low-cost sensors until {lc}, reference monitors until {rf}. Update: <code>python -m src.almaty_air.update</code> (download → aggregates → texts).</p>"),
}

REASONS = {
    "rows_read": ("прочитано часовых показаний станций", "station hourly readings read"),
    "missing": ("пустое значение (пропуск, не ноль)", "empty value (a gap, not zero)"),
    "source_invalid": ("помечено источником как недостоверное", "flagged invalid by the source"),
    "duplicate_hour": ("повтор часа станции", "repeated station-hour"),
    "dup_aai_hour": ("час OpenAQ уже есть в AAI (не используется)", "OpenAQ hour already in AAI (not used)"),
    "negative": ("отрицательное значение", "negative value"), "above_cap": ("≥ 1000 мкг/м³ (предел прибора)", "≥ 1000 µg/m³ (instrument limit)"),
    "stuck": ("зависший канал (≥ 24 ч одно значение)", "frozen channel (≥ 24 h one value)"),
    "dead_channel": ("мёртвый канал (медиана суток < 1)", "dead channel (daily median < 1)"),
    "outside_city_hours": ("показания станций вне границ города", "readings of stations outside the city"),
    "outside_city_stations": ("станций вне границ города", "stations outside the city"),
    "valid_hours": ("валидных часовых показаний в городе", "valid hourly readings in the city"),
    "openaq_fill_hours": ("часов Clarity восполнено из OpenAQ", "Clarity hours filled from OpenAQ"),
    "openaq_hour_too_few_readings": ("час OpenAQ с < 2 показаниями", "OpenAQ hour with < 2 readings"),
    "openaq_unmatched_location": ("локация OpenAQ не сопоставлена", "OpenAQ location not matched"),
    "openaq_fill_unavailable": ("архив OpenAQ недоступен", "OpenAQ archive unavailable"),
    "no_coordinates": ("нет координат", "no coordinates"), "unit_mismatch": ("не сходится пересчёт мг/м³ → мкг/м³", "mg/m³ → µg/m³ check failed"),
    "station_without_valid_day": ("станций без единых валидных суток", "stations without a single valid day"),
    "dup_clarity_openaq": ("копия Clarity через OpenAQ (повтор)", "Clarity copy via OpenAQ (duplicate)"),
    "dup_us_embassy": ("копия монитора посольства США (повтор)", "copy of the US Embassy monitor (duplicate)"),
    "iqair_terms": ("сеть IQAir (условия запрещают перепубликацию)", "IQAir network (terms forbid republication)"),
    "waqi_republication": ("перепубликация WAQI/aqicn", "WAQI/aqicn republication"),
    "dup_aai_network": ("те же датчики, что в файлах AAI (повтор)", "same sensors as in the AAI files (duplicate)"),
    "other_origin": ("прочие источники", "other origins"),
    "kgmt_unconfirmed_instrument": ("адресные посты Казгидромета 155, 157, 159, 299, 300 (тип прибора не подтверждён)",
                                    "Kazhydromet address posts 155, 157, 159, 299, 300 (instrument type not confirmed)"),
    "edge_month_days": ("станцио-сутки неполного крайнего месяца (< 7 дней наблюдений; не публикуются)", "station-days of a sparse edge month (< 7 days of data; not published)"),
    "airkaz_not_confirmed": ("показания AirKaz (право использования не подтверждено; только локальная версия)",
                             "AirKaz readings (right of use not confirmed; local version only)"),
    "not_licensed_for_publication": ("посты Казгидромета (нет права на дальнейшее распространение; только локальная версия)",
                                     "Kazhydromet posts (no right of further distribution; local version only)"),
}
for k, v in REASONS.items():
    T["reason_" + k] = v


# ---------------------------------------------------------------------------------------------- public build texts
OA = "<a href='https://docs.openaq.org/aws/about'>"
LICENSED: dict[str, tuple[str, str]] = {
    "footer_sources": (
        "Источники: архив OpenAQ — узлы сети Clarity (CC0 1.0) · монитор посольства США (AirNow, общественное достояние США; копия AirData.kz, "
        "CC BY-NC 4.0) · границы районов © участники OpenStreetMap (ODbL). Расчёты Q-Stat, 2026. Внешние запросы — только карта OpenStreetMap в разделе «География», после её включения.",
        "Sources: OpenAQ archive — Clarity network nodes (CC0 1.0) · US Embassy monitor (AirNow, US public domain; AirData.kz copy, CC BY-NC 4.0) · "
        "district boundaries © OpenStreetMap contributors (ODbL). Calculations by Q-Stat, 2026. External requests: only the OpenStreetMap map in Geography, after you enable it."),
    "src_lowcost": ("архив OpenAQ: узлы Clarity (CC0 1.0)", "OpenAQ archive: Clarity nodes (CC0 1.0)"),
    "src_reference": ("монитор посольства США (AirNow; копия AirData.kz)", "US Embassy monitor (AirNow; AirData.kz copy)"),
    "note_reference": ("Эталонная сеть публичной версии — один монитор посольства США (Алмалинский район): он описывает одну точку, а не город и не районы. "
                       "Ряды постов Казгидромета не публикуются — право на их распространение не подтверждено.",
                       "The reference network of the public version is one monitor, the US Embassy (Almaly district): it describes one point, not the city or the districts. "
                       "Kazhydromet series are not published — a right to redistribute them is not confirmed."),
    "q_sources_html": (
        "<table><tr><th>Источник</th><th>Что используется</th><th>Лицензия / условия</th></tr>"
        "<tr><td>" + OA + "Архив OpenAQ</a> (AWS Open Data, манифест {openaq})</td>"
        "<td>Сеть недорогих датчиков: 37 локаций Clarity в Алматы, показания каждые ~17 минут, апрель 2024 – октябрь 2025; часовое среднее из ≥ 2 показаний</td>"
        "<td><b>CC0 1.0</b> — указана на странице каждой локации OpenAQ (explore.openaq.org/locations/…; проверено 01.12.2026)</td></tr>"
        "<tr><td><a href='https://github.com/qazybekb/AirDatakz-OpenData'>AirData.kz Open Data</a> (коммит {airdata})</td>"
        "<td>Эталонная сеть: часовые PM2.5 монитора посольства США (AirNow, копия OpenAQ, локация 8876), 2020–2025</td>"
        "<td>Набор AirData.kz — CC BY-NC 4.0 (некоммерческое использование, атрибуция, указание изменений); первичные данные AirNow — общественное достояние США</td></tr>"
        "<tr><td><a href='https://www.openstreetmap.org/relation/2465058'>OpenStreetMap</a> (снимок {osm})</td><td>Границы 8 районов Алматы (admin_level 6)</td><td>ODbL 1.0, © участники OpenStreetMap</td></tr>"
        "<tr><td><a href='https://www.who.int/publications/i/item/9789240034228'>ВОЗ, Глобальные рекомендации по качеству воздуха, 2021</a></td>"
        "<td>Пороги: 5 мкг/м³ (год), 15 мкг/м³ (сутки, 99-й перцентиль), промежуточные цели</td><td>—</td></tr></table>"
        "<h3>Не публикуются</h3><p>Используются только в локальной исследовательской версии (вне репозитория и сайта), потому что право на их публичное распространение не подтверждено:</p><ul>"
        "<li>Almaty Air Initiative, открытые данные датчиков (AirKaz 2019–2026, Clarity 2023 – март 2024, AirGradient с октября 2025): лицензии нет, заявлено только «для исследований и образования».</li>"
        "<li>Посты Казгидромета (через AirData.kz): AirData.kz сохраняет условия первичного поставщика, права на дальнейшее распространение не найдено.</li>"
        "<li>AirGradient (в том числе через AirData.kz): по условиям AirGradient данные принадлежат владельцу монитора, открытой лицензии на данные нет.</li>"
        "<li>AirKaz напрямую: на сайте — запрет использования без согласия автора.</li></ul>"
        "<h3>Не используются совсем</h3><ul><li>IQAir (и PurpleAir через IQAir) — условия запрещают перепубликацию.</li>"
        "<li>WAQI/aqicn — перепубликация, часть значений пересчитана из индекса AQI.</li>"
        "<li>OpenAQ API — нужен ключ; архив OpenAQ содержит те же измерения.</li></ul>",
        "<table><tr><th>Source</th><th>What is used</th><th>Licence / terms</th></tr>"
        "<tr><td>" + OA + "OpenAQ archive</a> (AWS Open Data, manifest {openaq})</td>"
        "<td>Low-cost network: 37 Clarity locations in Almaty, readings every ~17 minutes, April 2024 – October 2025; hourly mean of ≥ 2 readings</td>"
        "<td><b>CC0 1.0</b> — shown on the page of every OpenAQ location (explore.openaq.org/locations/…; checked 1 Dec 2026)</td></tr>"
        "<tr><td><a href='https://github.com/qazybekb/AirDatakz-OpenData'>AirData.kz Open Data</a> (commit {airdata})</td>"
        "<td>Reference network: hourly PM2.5 of the US Embassy monitor (AirNow, OpenAQ copy, location 8876), 2020–2025</td>"
        "<td>AirData.kz dataset — CC BY-NC 4.0 (non-commercial, attribution, note of changes); the primary AirNow data are US public domain</td></tr>"
        "<tr><td><a href='https://www.openstreetmap.org/relation/2465058'>OpenStreetMap</a> (snapshot {osm})</td><td>Boundaries of Almaty's 8 districts (admin_level 6)</td><td>ODbL 1.0, © OpenStreetMap contributors</td></tr>"
        "<tr><td><a href='https://www.who.int/publications/i/item/9789240034228'>WHO global air quality guidelines, 2021</a></td>"
        "<td>Levels: 5 µg/m³ (annual), 15 µg/m³ (24 h, 99th percentile), interim targets</td><td>—</td></tr></table>"
        "<h3>Not published</h3><p>Used only in the local research version (outside the repository and the site), because a right to distribute them publicly is not confirmed:</p><ul>"
        "<li>Almaty Air Initiative open sensor data (AirKaz 2019–2026, Clarity 2023 – March 2024, AirGradient from October 2025): no licence, only “for research and educational use”.</li>"
        "<li>Kazhydromet monitors (via AirData.kz): AirData.kz keeps the primary provider's terms; no right of further distribution was found.</li>"
        "<li>AirGradient (also via AirData.kz): under AirGradient's terms the data belong to the monitor owner; there is no open data licence.</li>"
        "<li>AirKaz directly: the site forbids use without the author's consent.</li></ul>"
        "<h3>Not used at all</h3><ul><li>IQAir (and PurpleAir via IQAir) — terms forbid republication.</li>"
        "<li>WAQI/aqicn — republication, partly reconverted from the AQI index.</li>"
        "<li>OpenAQ API — needs a key; the OpenAQ archive holds the same measurements.</li></ul>"),
    "q_checks_html": (
        "<ul><li><b>Время.</b> Метки архива OpenAQ и AirData.kz содержат смещение от UTC и переводятся в UTC. Сутки и часы считаются в местном гражданском времени: "
        "UTC+6 до 1 марта 2024 года, UTC+5 после (постановление правительства РК, tzdata 2024a). Сутки 29 февраля 2024 года длились 25 часов.</li>"
        "<li><b>Часы из показаний.</b> Clarity передаёт показание каждые ~17 минут; значение часа — среднее показаний внутри часа, час с одним показанием не используется. "
        "Метод сверен с часовыми значениями той же сети в другом наборе: медианная разница 0,00 мкг/м³, 100 % в пределах ±1 мкг/м³ (декабрь 2024 года, 15 358 пар; ALMATY_AIR_METHODOLOGY §3).</li>"
        "<li><b>Повторы.</b> Каждая локация OpenAQ — одна станция; повтор часа учитывается один раз.</li></ul>",
        "<ul><li><b>Time.</b> OpenAQ archive and AirData.kz timestamps carry their UTC offset and are converted to UTC. Days and hours use local civil time: "
        "UTC+6 until 1 March 2024, UTC+5 since (Government of Kazakhstan resolution; tzdata 2024a). The local day of 29 February 2024 lasted 25 hours.</li>"
        "<li><b>Hours from readings.</b> Clarity reports every ~17 minutes; the hourly value is the mean of the readings within the hour, an hour with a single reading is not used. "
        "The method was checked against the hourly values of the same network in another dataset: median difference 0.00 µg/m³, 100 % within ±1 µg/m³ (December 2024, 15,358 pairs; ALMATY_AIR_METHODOLOGY §3).</li>"
        "<li><b>Duplicates.</b> Every OpenAQ location is one station; a repeated hour counts once.</li></ul>"),
    "q_coll_note": ("Пары «эталонная станция — датчик» на расстоянии до {m} м; сравниваются только общие сутки. Отношение > 1 — датчик показывает больше эталона. "
                    "Это не калибровка: значения датчиков не корректируются, сети показываются раздельно.",
                    "Pairs of a reference monitor and a sensor within {m} m; only common days are compared. A ratio above 1 means the sensor reads higher. "
                    "This is not a calibration: sensor values are not corrected, and the networks are shown separately."),
    "q_aai_note": ("Опубликованные значения — <a href='{url}'>новость AAI</a> и <a href='{report}'>отчёт «Каким был воздух в Алматы в 2025 году?»</a> ({date}); † Ауэзовский и Медеуский опубликованы одним значением. "
                   "Числа AAI используются только для сравнения, не для графиков. Публичная версия Q-Stat содержит только узлы Clarity из архива OpenAQ — ту же сеть, по которой AAI считала январь–сентябрь; "
                   "с октября AAI добавила около 170 датчиков AirGradient и данные IQAir, которых здесь нет. Столбец «Q-Stat, 2025 год» по правилам отчёта пуст: сеть Clarity перестала передавать данные в октябре 2025 года. "
                   "«Ориентировочно» — средние района по всем валидным суткам всех его станций без требования к покрытию (в скобках — суток и станций); они нужны только для сопоставления с AAI. "
                   "Правила полноты, привязки к районам и усреднения в отчёте AAI не описаны; Q-Stat усредняет станции района с равным весом.",
                   "Published values: <a href='{url}'>AAI news post</a> and <a href='{report}'>report “What was the air in Almaty like in 2025?”</a> ({date}); † Auezov and Medeu are published as one value. "
                   "AAI numbers are used for comparison only, never for charts. The public Q-Stat version holds only the Clarity nodes of the OpenAQ archive — the network AAI used for January–September; "
                   "from October AAI added about 170 AirGradient sensors and IQAir data, which are not here. The “Q-Stat, 2025” column is empty under the report's rules: the Clarity network stopped reporting in October 2025. "
                   "“Indicative” = district means over all valid days of all its stations without the coverage rule (days and stations in brackets); they serve only the comparison with AAI. "
                   "AAI's completeness, district assignment and averaging rules are not described; Q-Stat weights the stations of a district equally."),
    "q_limits_html": (
        "<ul><li><b>Публичная версия ограничена данными с открытой лицензией.</b> Сеть недорогих датчиков — только узлы Clarity из архива OpenAQ (апрель 2024 – октябрь 2025): "
        "полного календарного года нет, история 2019 – марта 2024 года (AirKaz, ранний Clarity) и новая сеть AirGradient (с октября 2025 года) не публикуются. "
        "Эталонная сеть — один монитор посольства США; посты Казгидромета не публикуются.</li>"
        "<li>Среднее по станциям — не концентрация на всей территории города и не воздействие на население: станции стоят там, где их установили, а не по равномерной сетке.</li>"
        "<li>Недорогие оптические датчики завышают или занижают PM2.5 в зависимости от влажности и состава частиц; уровни сетей не сравниваются напрямую.</li>"
        "<li>В архиве OpenAQ есть пропуски (в первой половине 2025 года — около 70 % часов); сутки с неполными данными не используются.</li>"
        "<li>Границы районов — по снимку OpenStreetMap 2026 года и применяются ко всему периоду; станции вне границ города исключены.</li>"
        "<li>Холодные и тёплые месяцы — календарное приближение отопительного сезона.</li>"
        "<li>Дата данных: недорогие датчики — до последнего файла архива OpenAQ, эталонная станция — до последнего значения в AirData.kz (см. раздел «Сети измерений»).</li></ul>",
        "<ul><li><b>The public version is limited to openly licensed data.</b> The low-cost network is only the Clarity nodes of the OpenAQ archive (April 2024 – October 2025): "
        "there is no full calendar year; the 2019 – March 2024 history (AirKaz, early Clarity) and the new AirGradient network (from October 2025) are not published. "
        "The reference network is one monitor, the US Embassy; Kazhydromet monitors are not published.</li>"
        "<li>A mean over stations is not the concentration over the whole city or the population's exposure: stations stand where they were installed, not on an even grid.</li>"
        "<li>Low-cost optical sensors over- or under-read PM2.5 depending on humidity and particle mix; network levels are not compared directly.</li>"
        "<li>The OpenAQ archive has gaps (about 70 % of hours in the first half of 2025); incomplete days are not used.</li>"
        "<li>District boundaries are those of a 2026 OpenStreetMap snapshot applied to the whole period; stations outside the city are left out.</li>"
        "<li>Cold and warm months are a calendar approximation of the heating season.</li>"
        "<li>Data date: low-cost sensors up to the last OpenAQ archive file, the reference monitor up to its last value in AirData.kz (see Measurement networks).</li></ul>"),
    "q_licence_html": (
        "<p>Публичная версия содержит производные агрегаты (суточные средние станций, часовые профили районов, таблицы) только тех данных, чья лицензия разрешает публикацию: "
        "узлы Clarity из архива OpenAQ — CC0 1.0; монитор посольства США — общественное достояние США, получен из набора AirData.kz на условиях CC BY-NC 4.0 "
        "(некоммерческое использование, атрибуция AirData.kz, указание изменений: часовые значения очищены и усреднены до суток); границы районов — ODbL 1.0 (© участники OpenStreetMap). "
        "Файл <code>data/daily-reference.json</code> и части <code>meta.json</code> и <code>profiles-reference.json</code>, описывающие эталонную сеть, остаются под CC BY-NC 4.0 "
        "и не переходят под лицензию Q-Stat. Почасовые исходные данные не публикуются. Тексты и визуализации Q-Stat — CC BY 4.0, код — Apache-2.0 (см. NOTICE репозитория).</p>"
        "<p>Данные: недорогие датчики — до {lc}, эталонная станция — до {rf}. Обновление: <code>python -m src.almaty_air.update</code> (загрузка → агрегаты → тексты).</p>",
        "<p>The public version holds derived aggregates (daily station means, hourly district profiles, tables) only of data whose licence allows publication: "
        "the Clarity nodes of the OpenAQ archive — CC0 1.0; the US Embassy monitor — US public domain, taken from the AirData.kz dataset under CC BY-NC 4.0 "
        "(non-commercial use, attribution to AirData.kz, note of changes: hourly values cleaned and averaged to days); district boundaries — ODbL 1.0 (© OpenStreetMap contributors). "
        "The file <code>data/daily-reference.json</code> and the parts of <code>meta.json</code> and <code>profiles-reference.json</code> describing the reference network remain under CC BY-NC 4.0 "
        "and do not pass to the Q-Stat licence. Hourly source data are not published. Q-Stat texts and visualisations are CC BY 4.0, code Apache-2.0 (see the repository NOTICE).</p>"
        "<p>Data: low-cost sensors until {lc}, reference monitor until {rf}. Update: <code>python -m src.almaty_air.update</code> (download → aggregates → texts).</p>"),
}
_A = T["answers_html"]
LICENSED["answers_html"] = tuple(
    s.replace(s[s.index("<li><b>Зависимость от источника.") if i == 0 else s.index("<li><b>Dependence on the source."):s.index("<li><b>Выбор района") if i == 0 else s.index("<li><b>Choosing a district")],
              ("<li><b>Зависимость от источника.</b> Эталонная сеть публичной версии — один монитор посольства США: она служит для сверки, а не для рейтинга районов. "
               "Рядом стоящие датчик и эталон дают отношение средних {coll} (таблица выше). Ориентировочные значения Q-Stat за 2025 год (узлы Clarity, только сутки с полными данными архива OpenAQ) и опубликованные AAI "
               "в целом согласуются по порядку районов (ранговая корреляция {rho_aai}; 1 — полное совпадение), но не по величине.</li>") if i == 0 else
              ("<li><b>Dependence on the source.</b> The reference network of the public version is one monitor, the US Embassy: it serves as a cross-check, not for ranking districts. "
               "A sensor and a reference monitor standing together give a ratio of means of {coll} (table above). Q-Stat's indicative 2025 values (Clarity nodes, only days with complete OpenAQ archive data) and the AAI "
               "publication broadly agree on the order of districts (rank correlation {rho_aai}; 1 = the same order) but not on the levels.</li>"))
    for i, s in enumerate(_A))


# ---------------------------------------------------------------------------------------------- analytical public build
ANALYTICAL: dict[str, tuple[str, str]] = {
    "src_lowcost": (f"{AAI} (Clarity, AirGradient); архив OpenAQ (Clarity)", f"{AAI} (Clarity, AirGradient); OpenAQ archive (Clarity)"),
    "footer_sources": (
        "Источники: Almaty Air Initiative, открытые данные датчиков Clarity и AirGradient (коммит 06304b5; «для исследований и образования») · архив OpenAQ "
        "(Clarity, CC0 1.0) · монитор посольства США (AirNow, общественное достояние США; через AirData.kz Open Data, CC BY-NC 4.0, коммит 693f746) · границы "
        "районов © участники OpenStreetMap (ODbL). Данные получены 30.11–01.12.2026. Публикуются только собственные статистические результаты Q-Stat, без "
        "исходных почасовых значений и рядов станций. Данные AirKaz и Казгидромета в публичную версию не входят. Внешние запросы — только карта OpenStreetMap в разделе «География», после её включения.",
        "Sources: Almaty Air Initiative open sensor data, Clarity and AirGradient (commit 06304b5; “for research and education”) · OpenAQ archive "
        "(Clarity, CC0 1.0) · US Embassy monitor (AirNow, US public domain; via AirData.kz Open Data, CC BY-NC 4.0, commit 693f746) · district boundaries "
        "© OpenStreetMap contributors (ODbL). Data retrieved 30 Nov – 1 Dec 2026. Only Q-Stat's own statistical results are published, without hourly "
        "source values or station series. AirKaz and Kazhydromet data are not part of the public version. External requests: only the OpenStreetMap map in Geography, after you enable it."),
    "q_licence_html": (
        "<p><b>Что публикуется.</b> Отчёт — результат самостоятельного некоммерческого статистического исследования. Опубликованы только собственные расчёты Q-Stat "
        "по правилам раздела «Методология»: показатели станций, районов и города за календарные годы, сезоны и окна месяцев (среднее, медиана, перцентили, "
        "доли суток выше порогов ВОЗ, покрытие), помесячные средние районов и города, часовые профили районов и города, статистика эпизодов и самые "
        "загрязнённые сутки, суточный ряд города (среднее районов; только сеть недорогих датчиков и только когда он объединяет не меньше трёх районов), "
        "сравнение сетей и сравнение с публикацией AAI. <b>Не публикуются</b>: исходные почасовые значения, суточные ряды станций и районов, помесячные ряды "
        "станций и районов с одной станцией; показатели, описывающие одну станцию, — только за календарный год и полный сезон. <b>Не используются</b> в публичной "
        "версии: AirKaz (оператор запрещает использование без согласия) и посты Казгидромета (условия первичного поставщика не опубликованы); они есть только в "
        "локальной исследовательской версии.</p>"
        "<p><b>Источники и условия.</b> Almaty Air Initiative, kz-open-air-quality-data (github.com/Almaty-Air-Initiative, коммит 06304b5 от 20.10.2026, получен "
        "01.12.2026) — лицензии нет, сеть заявляет данные «открытыми для исследований и образования»; используются датчики Clarity (те же узлы опубликованы "
        "в OpenAQ под CC0) и AirGradient (сеть AAI); AirData.kz Open Data (github.com/qazybekb/AirDatakz-OpenData, коммит 693f746 от 29.11.2026, получен "
        "01.12.2026) — CC BY-NC 4.0, используется только монитор посольства США (AirNow, общественное достояние США); архив OpenAQ (узлы Clarity, получен 01.12.2026) — CC0 1.0; "
        "OpenStreetMap (снимок 31.05.2026) — ODbL 1.0. <b>Преобразования Q-Stat</b>: очистка часовых значений, перевод в местное время, суточные средние "
        "с порогом полноты, отбор сопоставимых станций, равновесные средние районов и города, статистика — описаны в разделе «Методология».</p>"
        "<p><b>Разграничение лицензий.</b> Тексты и визуализации Q-Stat — CC BY 4.0, код — Apache-2.0; на исходные данные и их правообладателей лицензия Q-Stat "
        "не распространяется. Результаты, полученные из набора AirData.kz (монитор посольства США), используются на условиях CC BY-NC 4.0 — только некоммерческое "
        "использование. Правовое основание публикации собственных результатов и оставшиеся неопределённости описаны в документации репозитория "
        "(ALMATY_AIR_DATA_SOURCES.md §6); при возражении правообладателя соответствующие результаты будут убраны.</p>"
        "<p>Данные: недорогие датчики — до {lc}, эталонные станции — до {rf}. Обновление: <code>python -m src.almaty_air.update</code>.</p>",
        "<p><b>What is published.</b> The report is the result of an independent non-commercial statistical study. Only Q-Stat's own calculations under the rules "
        "of the Methodology are published: figures of stations, districts and the city for calendar years, seasons and month windows (mean, median, "
        "percentiles, shares of days above the WHO levels, coverage), monthly means of districts and the city, hourly profiles of districts and the city, "
        "episode statistics and the most polluted days, the city's daily series (mean of districts; low-cost network only and only when it combines at least "
        "three districts), the network comparison and the comparison with the AAI publication. <b>Not published</b>: hourly source values, daily series of stations "
        "and districts, monthly series of stations and of single-station districts; figures describing one station appear only for a calendar year and a "
        "complete season. <b>Not used</b> in the public version: AirKaz (the operator forbids use without consent) and Kazhydromet monitors (the primary "
        "provider's terms are not published); they are only in the local research version.</p>"
        "<p><b>Sources and terms.</b> Almaty Air Initiative, kz-open-air-quality-data (github.com/Almaty-Air-Initiative, commit 06304b5 of 20 Oct 2026, "
        "retrieved 1 Dec 2026) — no licence, the network states the data are “open for research and educational use”; Clarity sensors (the same nodes are "
        "published on OpenAQ under CC0) and AirGradient (the AAI network) are used; AirData.kz Open Data (github.com/qazybekb/AirDatakz-OpenData, commit 693f746 "
        "of 29 Nov 2026, retrieved 1 Dec 2026) — CC BY-NC 4.0, only the US Embassy monitor is used (AirNow, US public domain); OpenAQ archive (Clarity nodes, "
        "retrieved 1 Dec 2026) — CC0 1.0; OpenStreetMap "
        "(snapshot of 31 May 2026) — ODbL 1.0. <b>Q-Stat's transformations</b>: cleaning of hourly values, conversion to local time, daily means with a "
        "completeness threshold, selection of comparable stations, equal-weight district and city means, statistics — see the Methodology.</p>"
        "<p><b>Licences.</b> Q-Stat texts and visualisations are CC BY 4.0, code Apache-2.0; the Q-Stat licence does not extend to the source data or their "
        "owners. Results derived from the AirData.kz dataset (the US Embassy monitor) are used under CC BY-NC 4.0 — non-commercial use only. The legal basis "
        "for publishing own results and the remaining uncertainties are described in the repository documentation (ALMATY_AIR_DATA_SOURCES.md §6); if a "
        "rights holder objects, the affected results will be removed.</p>"
        "<p>Data: low-cost sensors until {lc}, reference monitors until {rf}. Update: <code>python -m src.almaty_air.update</code>.</p>"),
}
for _k in ("src_reference", "note_reference", "q_coll_note", "answers_html"):
    ANALYTICAL[_k] = LICENSED[_k]
ANALYTICAL["answers_html"] = tuple(s.replace("публичной версии", "публичной версии").replace("(узлы Clarity, только сутки с полными данными архива OpenAQ)", "(узлы Clarity и AirGradient)")
                                   .replace("(Clarity nodes, only days with complete OpenAQ archive data)", "(Clarity and AirGradient nodes)") for s in LICENSED["answers_html"])
ANALYTICAL["q_sources_html"] = (
    "<table><tr><th>Источник</th><th>Что используется</th><th>Лицензия / условия</th></tr>"
    "<tr><td><a href='https://github.com/Almaty-Air-Initiative/kz-open-air-quality-data'>Almaty Air Initiative, kz-open-air-quality-data</a> (коммит {aai})</td>"
    "<td>Сеть недорогих датчиков: часовые PM2.5 Clarity (2022–2025) и AirGradient (2025–2026); время в файлах — UTC+5</td>"
    "<td>Файла лицензии нет; сеть заявляет данные «открытыми для исследований и образования». Публикуются только собственные статистические результаты.</td></tr>"
    "<tr><td><a href='https://docs.openaq.org/aws/about'>Архив OpenAQ</a> (манифест {openaq})</td><td>Узлы Clarity за январь–июнь 2025 года, которых нет в файлах AAI</td><td>CC0 1.0</td></tr>"
    "<tr><td><a href='https://github.com/qazybekb/AirDatakz-OpenData'>AirData.kz Open Data</a> (коммит {airdata})</td>"
    "<td>Эталонная станция: монитор посольства США (AirNow, копия OpenAQ), 2020–2025</td><td>CC BY-NC 4.0; данные AirNow — общественное достояние США</td></tr>"
    "<tr><td><a href='https://www.openstreetmap.org/relation/2465058'>OpenStreetMap</a> (снимок {osm})</td><td>Границы 8 районов Алматы</td><td>ODbL 1.0, © участники OpenStreetMap</td></tr>"
    "<tr><td><a href='https://www.who.int/publications/i/item/9789240034228'>ВОЗ, Глобальные рекомендации по качеству воздуха, 2021</a></td><td>Пороги</td><td>—</td></tr></table>"
    "<h3>Не входят в публичную версию</h3><ul><li>AirKaz (через файлы AAI): на airkaz.org использование без согласия автора запрещено; право использования не подтверждено.</li>"
    "<li>Посты Казгидромета (через AirData.kz): AirData.kz сохраняет условия первичного поставщика, они не опубликованы; на сайте Казгидромета — «Все права защищены».</li>"
    "<li>IQAir (условия запрещают перепубликацию), WAQI/aqicn (перепубликация, пересчёт из AQI).</li></ul>",
    "<table><tr><th>Source</th><th>What is used</th><th>Licence / terms</th></tr>"
    "<tr><td><a href='https://github.com/Almaty-Air-Initiative/kz-open-air-quality-data'>Almaty Air Initiative, kz-open-air-quality-data</a> (commit {aai})</td>"
    "<td>Low-cost network: hourly PM2.5 of Clarity (2022–2025) and AirGradient (2025–2026); file times are UTC+5</td>"
    "<td>No licence file; the network states the data are “open for research and educational use”. Only Q-Stat's own statistical results are published.</td></tr>"
    "<tr><td><a href='https://docs.openaq.org/aws/about'>OpenAQ archive</a> (manifest {openaq})</td><td>Clarity nodes for January–June 2025, missing in the AAI files</td><td>CC0 1.0</td></tr>"
    "<tr><td><a href='https://github.com/qazybekb/AirDatakz-OpenData'>AirData.kz Open Data</a> (commit {airdata})</td>"
    "<td>Reference monitor: the US Embassy (AirNow, OpenAQ copy), 2020–2025</td><td>CC BY-NC 4.0; AirNow data are US public domain</td></tr>"
    "<tr><td><a href='https://www.openstreetmap.org/relation/2465058'>OpenStreetMap</a> (snapshot {osm})</td><td>Boundaries of Almaty's 8 districts</td><td>ODbL 1.0, © OpenStreetMap contributors</td></tr>"
    "<tr><td><a href='https://www.who.int/publications/i/item/9789240034228'>WHO global air quality guidelines, 2021</a></td><td>Levels</td><td>—</td></tr></table>"
    "<h3>Not part of the public version</h3><ul><li>AirKaz (through the AAI files): airkaz.org forbids use without the author's consent; a right of use is not confirmed.</li>"
    "<li>Kazhydromet monitors (through AirData.kz): AirData.kz keeps the primary provider's terms, which are not published; the Kazhydromet site says “All rights reserved”.</li>"
    "<li>IQAir (terms forbid republication), WAQI/aqicn (republication, reconverted from AQI).</li></ul>")
_L = T["q_limits_html"]
ANALYTICAL["q_limits_html"] = (
    "<ul><li><b>Публичная версия публикует только сводные результаты</b> и не использует AirKaz и посты Казгидромета. Фильтры работают с готовыми выборками "
    "(годы, сезоны, весь год, одинаковые месяцы для сравнения лет); показатели одной станции — только за календарный год и полный сезон; суточные ряды "
    "районов и станций, помесячная история станций и посуточное сравнение двух станций есть только в локальной исследовательской версии.</li>"
    "<li>Среднее по станциям — не концентрация на всей территории города и не воздействие на население.</li>"
    "<li>Недорогие оптические датчики завышают или занижают PM2.5 в зависимости от влажности и состава частиц; уровни сетей не сравниваются напрямую.</li>"
    "<li>Сеть менялась: Clarity (с 2023 года), AirGradient (с октября 2025 года, ~140 датчиков в городе). Межгодовые изменения частично отражают смену сети.</li>"
    "<li>В файлах AAI нет данных за январь–июнь 2025 года; узлы Clarity восполнены из архива OpenAQ (~70 % часов).</li>"
    "<li>Эталонная сеть — один монитор посольства США; она служит для сверки, а не для рейтинга районов.</li>"
    "<li>Границы районов — по снимку OpenStreetMap 2026 года для всего периода; холодные и тёплые месяцы — календарное приближение отопительного сезона.</li></ul>",
    "<ul><li><b>The public version publishes summary results only</b> and does not use AirKaz or Kazhydromet monitors. Filters work with precomputed "
    "selections (years, seasons, the whole year, the same months for comparing years); single-station figures appear only for a calendar year and a complete "
    "season; daily series of districts and stations, monthly station histories and the day-by-day comparison of two stations exist only in the local research version.</li>"
    "<li>A mean over stations is not the concentration over the whole city or the population's exposure.</li>"
    "<li>Low-cost optical sensors over- or under-read PM2.5 depending on humidity and particle mix; network levels are not compared directly.</li>"
    "<li>The fleet changed: Clarity (from 2023), AirGradient (from October 2025, ~140 sensors in the city). Changes between years partly reflect the change of network.</li>"
    "<li>The AAI files have no data for January–June 2025; Clarity nodes are filled from the OpenAQ archive (~70 % of hours).</li>"
    "<li>The reference network is one monitor, the US Embassy; it is a cross-check, not a district ranking.</li>"
    "<li>District boundaries come from a 2026 OpenStreetMap snapshot for the whole period; cold and warm months approximate the heating season.</li></ul>")


def texts(profile: str = "analytical") -> dict[str, tuple[str, str]]:
    return {**T, **{"licensed": LICENSED, "analytical": ANALYTICAL, "full": {}}[profile]}


def write(profile: str = "analytical", out: Path | None = None) -> Path:
    if out is None:
        from .build import report_dir
        out = report_dir(profile) / "i18n"
    out.mkdir(parents=True, exist_ok=True)
    tx = texts(profile)
    for i, lang in enumerate(("ru", "en")):
        d = {k: v[i] for k, v in tx.items()}
        (out / f"{lang}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return out


def main(argv=None) -> int:
    import argparse
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=("analytical", "licensed", "full"), default="analytical")
    a = ap.parse_args(argv)
    out = write(a.profile)
    print(f"{len(texts(a.profile))} keys -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
