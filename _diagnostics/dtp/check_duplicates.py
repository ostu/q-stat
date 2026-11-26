"""Stage 4 diagnostic: what is a duplicate ДТП card?

1. Repeated (region code, card number): same crash (identical fingerprint) or number reuse (different crash)?
2. Cards with byte-identical content (canonical JSON of the card): within one region-month cell or across cells.
3. Fingerprint collisions among cards without a number: identical content or different content?
Writes aggregate counts only (no card numbers, dates or coordinates) to check_duplicates.json.
"""
import collections
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.dtp import cards as C  # noqa: E402
from src.dtp.load_cards import CACHE, FINAL  # noqa: E402

state = json.loads((CACHE / "state.json").read_text(encoding="utf-8"))
by_number, by_content, by_fp = {}, {}, {}
stats = collections.Counter()
by_kind_year = collections.defaultdict(collections.Counter)
months_gap = collections.Counter()


def raw_cards(path):
    d = json.loads(gzip.open(path).read())
    if "results" in d:
        d = d["results"]["region_list"][0]
    return d["pok_list"][0]["result"][0]["dtpcardlist"]["info_dtp"]


for key, st in sorted(state.items()):
    if st["status"] not in FINAL:
        continue
    g, ym = key.split("|")
    path = CACHE / g / f"{ym}.json.gz"
    for raw, c in zip(raw_cards(path), C.iter_cell(path, g, ym)):
        stats["cards"] += 1
        h = hashlib.sha256(json.dumps(raw, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        ck = (g, h)
        if ck in by_content:
            stats["content_dup_same_cell" if by_content[ck] == ym else "content_dup_other_cell"] += 1
            by_kind_year["content_dup"][ym[:4]] += 1
        else:
            by_content[ck] = ym
        fp = (c.date, c.hour, c.lat, c.lon, c.ctype, c.n_participants, c.killed, c.injured)
        if c.card_id:
            k = (g, c.card_id)
            if k in by_number:
                fp0, ym0 = by_number[k]
                kind = ("identical" if fp0 == fp else "collision") + ("_same_cell" if ym0 == ym else "_other_cell")
                stats["number_" + kind] += 1
                by_kind_year["number_" + kind][ym[:4]] += 1
                if ym0 != ym:
                    y0, m0 = map(int, ym0.split("-")); y1, m1 = map(int, ym.split("-"))
                    months_gap[min(24, abs((y1 - y0) * 12 + m1 - m0))] += 1
            else:
                by_number[k] = (fp, ym)
        else:
            stats["no_number"] += 1
            k = (g,) + fp
            if k in by_fp:
                stats["fingerprint_repeat_identical_content" if by_fp[k] == h else "fingerprint_repeat_different_content"] += 1
            else:
                by_fp[k] = h
out = {"stats": dict(stats), "by_kind_year": {k: dict(sorted(v.items())) for k, v in by_kind_year.items()},
       "months_between_number_reuse": dict(sorted(months_gap.items()))}
Path(__file__).with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))
