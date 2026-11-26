import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = ROOT / "web" / "reports" / "coronavirus" / "data"


@pytest.fixture(scope="session")
def built():
    """Recompute everything from the pinned, checksum-verified source cache without writing outputs."""
    from src.coronavirus.build import build
    return build(ROOT / "data" / "raw", log=lambda *a: None, write=False)


@pytest.fixture(scope="session")
def exported():
    return {name: json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))
            for name in ("meta", "units", "weekly", "global", "excess", "quality", "manifest")}
