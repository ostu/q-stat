"""UN World Population Prospects helpers (Q-Stat common).

Reads WPP2024_Demographic_Indicators_Medium.csv.gz (TPopulation1July, thousands) and the UN M49
geographic hierarchy (LocID / ParentID) contained in the same file.
"""
from __future__ import annotations

import csv
import gzip
from pathlib import Path

GEO_REGIONS = ("Africa", "Asia", "Europe", "Latin America and the Caribbean", "Northern America", "Oceania")
# Countries whose ParentID chain in the WPP file does not reach a geographic region
REGION_FALLBACK = {"USA": "Northern America", "CAN": "Northern America", "BMU": "Northern America",
                   "GRL": "Northern America", "SPM": "Northern America"}


class WPP:
    def __init__(self, path: Path, years=(2019, 2020, 2021, 2022, 2023)):
        self.pop: dict[str, dict[int, float]] = {}
        self.names: dict[str, str] = {}
        self._loc: dict[str, dict] = {}
        self._iso_loc: dict[str, str] = {}
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                loc = r["LocID"]
                if loc not in self._loc:
                    self._loc[loc] = {"name": r["Location"], "type": r["LocTypeName"], "parent": r["ParentID"]}
                iso = r["ISO3_code"]
                if not iso:
                    continue
                self._iso_loc[iso] = loc
                self.names[iso] = r["Location"]
                y = int(r["Time"])
                if y in years and r["TPopulation1July"]:
                    self.pop.setdefault(iso, {})[y] = float(r["TPopulation1July"]) * 1000.0

    def population(self, iso3: str, year: int):
        return self.pop.get(iso3, {}).get(year)

    def region(self, iso3: str):
        """(geographic region, subregion) per UN M49 as used by WPP."""
        loc = self._iso_loc.get(iso3)
        sub = reg = None
        seen = set()
        p = self._loc.get(loc, {}).get("parent") if loc else None
        while p and p in self._loc and p not in seen:
            seen.add(p)
            node = self._loc[p]
            if node["type"] == "Subregion" and sub is None:
                sub = node["name"]
            if node["type"] == "Geographic region" and node["name"] in GEO_REGIONS and reg is None:
                reg = node["name"]
            p = node["parent"]
        if reg is None:
            reg = REGION_FALLBACK.get(iso3)
        if sub is None and reg == "Northern America":
            sub = "Northern America"
        return reg, sub
