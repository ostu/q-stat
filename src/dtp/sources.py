"""Pinned inputs of the DTP report (see _docs/DTP_DATA_SOURCES.md).

МВД open data set 7727739372-MVD_GIAC_3.1 «Дорожно-транспортные происшествия»: for every year exactly one
version contains the full calendar year (header «январь - декабрь YYYY»); verified 2026-11-26 by reading the
headers of all January–March versions. The card data (Госавтоинспекция API) are not listed here: they are loaded
by src.dtp.load_cards into the local cache with their own per-cell SHA-256 state file.
"""
import urllib.parse

from src.common.provenance import Source

_MVD_BASE = ("https://xn--b1aew.xn--p1ai/" + urllib.parse.quote("открытые-данные") + "/7727739372-MVD_GIAC_3.1/")
MVD_ATTR = ("МВД России, открытые данные: набор 7727739372-MVD_GIAC_3.1 «Дорожно-транспортные происшествия» "
            "(мвд.рф/открытые-данные). Условия использования открытых данных МВД: свободно, со ссылкой на источник.")
MVD_LICENSE = "Открытые данные МВД России: свободное использование со ссылкой на источник"
MVD_YEAR_VERSIONS = {
    2014: "data-20150124-structure-20170116.csv",
    2015: "data-20160127-structure-20170927.csv",
    2016: "data-20170127-structure-20170927.csv",
    2017: "data-20180127-structure-20171227.csv",
    2018: "data-20190128-structure-20181123.csv",
    2019: "data-20200127-structure-20190827.csv",
    2020: "data-20210125-structure-20201026.csv",
    2021: "data-20220127-structure-20210728.csv",
    2022: "data-20230116-structure-20210728.csv",
    2023: "data-20240126-structure-20210728.csv",
    2024: "data-20250206-structure-20210728.csv",
    2025: "data-20260203-structure-20210728.csv",
}
GIBDD_ATTR = ("Госавтоинспекция МВД России, Открытые данные (API) «Карточки ДТП», stat.gibdd.ru. "
              "Материалы сайта МВД могут быть воспроизведены со ссылкой на источник.")
NE_ATTR = "Made with Natural Earth. Free vector and raster map data @ naturalearthdata.com."

SOURCES = [
    *[Source(id=f"mvd31_{y}", title=f"МВД open data 3.1 — ДТП, январь–декабрь {y}", url=_MVD_BASE + f,
             filename=f, license=MVD_LICENSE, attribution=MVD_ATTR, version=f[5:13], publish_raw=True)
      for y, f in MVD_YEAR_VERSIONS.items()],
    Source(id="ne_admin1_10m", title="Natural Earth Admin 1 – States, Provinces, 1:10m",
           url="https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/"
               "ne_10m_admin_1_states_provinces.geojson",
           filename="ne_10m_admin_1_states_provinces.geojson", license="Public domain", attribution=NE_ATTR,
           version="v5.1.2", publish_raw=False, note="Published only as simplified geometry of Russian units."),
]
