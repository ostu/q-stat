"""Pinned external inputs of the coronavirus retrospective (see _docs/CORONAVIRUS_DATA_SOURCES.md)."""
from src.common.provenance import Source

JHU_COMMIT = "4360e50239b4eb6b22f3a1759323748f36752177"          # final commit, 2023-03-10
JHU_TS = "csse_covid_19_data/csse_covid_19_time_series"
_JHU = "https://raw.githubusercontent.com/CSSEGISandData/COVID-19"
JHU_ATTR = ("COVID-19 Data Repository by the Center for Systems Science and Engineering (CSSE) at Johns "
            "Hopkins University, https://github.com/CSSEGISandData/COVID-19. Dong E, Du H, Gardner L. "
            "An interactive web-based dashboard to track COVID-19 in real time. Lancet Inf Dis. "
            "20(5):533-534. doi:10.1016/S1473-3099(20)30120-1")
OWID_COMMIT = "dc00e7296b17ab5548092c9e388b6fac6751f095"         # owid/covid-19-data (archived)
NE_TAG = "v5.1.2"
CLDR_TAG = "49.0.0"

# historical JHU file versions used to measure later revisions
SNAPSHOTS = {
    "2020-04-24": {"confirmed": "efc3a44f1b055fdfbd6ef77735285ec2475d6bcc",
                   "deaths": "19299ca1750e06041c7dd0dbd29b5bb473ebe533"},
    "2021-08-09": {"confirmed": "aee774c612237c1a43fcaf88d9b36c3fe44475d1",
                   "deaths": "2c09059bd6b58aa2dea71d9c1a0848350727e598"},
}


def _jhu(kind, commit=JHU_COMMIT, sid=None, title=None):
    return Source(
        id=sid or f"jhu_{kind}", title=title or f"JHU CSSE time series — {kind} (global)",
        url=f"{_JHU}/{commit}/{JHU_TS}/time_series_covid19_{kind}_global.csv",
        filename=f"time_series_covid19_{kind}_global.csv", license="CC BY 4.0", attribution=JHU_ATTR,
        version=commit, publish_raw=True)


SOURCES = [
    _jhu("confirmed"), _jhu("deaths"), _jhu("recovered"),
    Source(id="jhu_lookup", title="JHU CSSE UID/ISO/FIPS lookup table",
           url=f"{_JHU}/{JHU_COMMIT}/csse_covid_19_data/UID_ISO_FIPS_LookUp_Table.csv",
           filename="UID_ISO_FIPS_LookUp_Table.csv", license="CC BY 4.0", attribution=JHU_ATTR,
           version=JHU_COMMIT, publish_raw=True),
    *[_jhu(kind, commit, sid=f"jhu_{kind}_{tag.replace('-', '')}",
           title=f"JHU CSSE time series — {kind}, version of {tag}")
      for tag, kinds in SNAPSHOTS.items() for kind, commit in kinds.items()],
    Source(id="un_wpp2024", title="UN World Population Prospects 2024 — Demographic Indicators (Medium)",
           url="https://population.un.org/wpp/assets/Excel%20Files/1_Indicator%20(Standard)/CSV_FILES/"
               "WPP2024_Demographic_Indicators_Medium.csv.gz",
           filename="WPP2024_Demographic_Indicators_Medium.csv.gz", license="CC BY 3.0 IGO",
           attribution="United Nations, Department of Economic and Social Affairs, Population Division (2024). "
                       "World Population Prospects 2024, Online Edition.",
           version="WPP 2024", publish_raw=False,
           note="Only derived population totals are published; the raw file stays in the local cache."),
    Source(id="owid_excess", title="Our World in Data — Excess mortality (HMD STMF + World Mortality Dataset)",
           url=f"https://raw.githubusercontent.com/owid/covid-19-data/{OWID_COMMIT}/public/data/"
               "excess_mortality/excess_mortality.csv",
           filename="excess_mortality.csv",
           license="OWID processing: CC BY 4.0; HMD-constructed data: CC BY 4.0 (input data remain under "
                   "national providers' licenses); World Mortality Dataset: MIT",
           attribution="Our World in Data (2024), Excess mortality during the Coronavirus pandemic (COVID-19); "
                       "Human Mortality Database, Short-term Mortality Fluctuations (STMF); Karlinsky & Kobak "
                       "(2021), World Mortality Dataset, eLife 10:e69336.",
           version=OWID_COMMIT, publish_raw=False,
           note="Raw all-cause death counts are NOT redistributed (mixed provider licenses). Only derived "
                "indicators (P-scores, cumulative excess per million) are published."),
    Source(id="who_global", title="WHO COVID-19 global data (weekly) — used only for automated reconciliation",
           url="https://srhdpeuwpubsa.blob.core.windows.net/whdh/COVID/WHO-COVID-19-global-data.csv",
           filename="WHO-COVID-19-global-data.csv", license="CC BY 4.0 with WHO additional terms",
           attribution="World Health Organization, WHO COVID-19 dashboard data (data.who.int).",
           version="snapshot", publish_raw=False,
           note="Moving file: the build is pinned to the SHA-256 in sources.lock.json."),
    Source(id="ne_admin0_50m", title="Natural Earth Admin 0 – Countries, 1:50m",
           url=f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{NE_TAG}/geojson/"
               "ne_50m_admin_0_countries.geojson",
           filename="ne_50m_admin_0_countries.geojson", license="Public domain",
           attribution="Made with Natural Earth. Free vector and raster map data @ naturalearthdata.com.",
           version=NE_TAG, publish_raw=False, note="Published only in simplified form."),
    Source(id="cldr_ru", title="Unicode CLDR — territory names (ru)",
           url=f"https://raw.githubusercontent.com/unicode-org/cldr-json/{CLDR_TAG}/cldr-json/"
               "cldr-localenames-full/main/ru/territories.json",
           filename="territories_ru.json", license="Unicode License v3",
           attribution="Unicode Common Locale Data Repository (CLDR), © Unicode, Inc.", version=CLDR_TAG),
]
SOURCE_BY_ID = {s.id: s for s in SOURCES}
