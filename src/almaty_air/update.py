"""Almaty air quality — one command to refresh the report data.

    python -m src.almaty_air.update            # verify the pinned sources, rebuild aggregates and texts
    python -m src.almaty_air.update --check    # also run the study's tests afterwards
    python -m src.almaty_air.update --full     # also rebuild the local copies (full and licensed-only, outside Git)

Three separate steps (each can be run on its own):
  1. download   src.almaty_air.sources (AAI + AirData.kz at pinned commits), src.almaty_air.openaq_fill (Clarity,
                OpenAQ archive), src.almaty_air.boundaries (OpenStreetMap districts) -> data/raw/almaty-air (outside Git);
  2. aggregates src.almaty_air.build -> web/reports/almaty-air/data/*.json (deterministic; public profile: only sources
                whose licence allows republication); with --full also the local research copy under
                data/derived/almaty-air/local-full (never in Git or on the site);
  3. texts      src.almaty_air.i18n  -> web/reports/almaty-air/i18n/{ru,en}.json.
The HTML report itself is static (web/reports/almaty-air); the site build (build-site.cmd) copies it into dist/site.

To take newer data: change AIRDATA_COMMIT / AAI_COMMIT (and AAI_FILES for new months) in sources.py, run
`python -m src.almaty_air.sources --update`, then this command; review the change of meta.json and the tests.
A scheduler is not part of this stage; the command is idempotent and safe to run from one.
"""
from __future__ import annotations

import argparse
import subprocess
import sys

from . import boundaries, build, i18n, openaq_fill, sources


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Refresh the Almaty air quality report data")
    ap.add_argument("--check", action="store_true", help="run tests/test_almaty_air.py afterwards")
    ap.add_argument("--full", action="store_true", help="also rebuild the local research copy over the full data")
    a = ap.parse_args(argv)
    print("[1/3] sources"); recs = sources.fetch()
    print(f"      {len(recs)} pinned files ok")
    lock = openaq_fill.download()
    print(f"      OpenAQ: {lock['files']} day files, manifest {lock['manifest_sha256'][:12]}…")
    if not boundaries.RAW.exists() or not boundaries.LOCK.exists():
        boundaries.download()
    boundaries.load()
    print("      OSM districts ok")
    print("[2/3] aggregates"); build.build(profile=build.PUBLISHED)
    print("[3/3] texts"); i18n.write(build.PUBLISHED)
    if a.full:
        for p in ("full", "licensed"):
            build.build(profile=p)
            i18n.write(p)
            print(f"      local copy ({p}): {build.local_site(p)}")
    if a.check:
        return subprocess.call([sys.executable, "-m", "pytest", "-q", "tests/test_almaty_air.py"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
