"""hs-duels: profile of the local historical data files (duels.xlsx and the two .xls note files), stdlib only.

Usage:
    python -I -X utf8 _diagnostics/hs-duels/profile_local.py <hs-duels dir> > _diagnostics/hs-duels/profile_local.json

Only aggregates are printed. Player nicknames are replaced by ordinal labels R1, R2, ... (ordered by
number of runs); no hashes or fragments of nicknames are emitted. Document author fields are reported
as present/absent only. The .xls note files are labelled xls_notes_1 / xls_notes_2 (by size): their file
names may themselves be player nicknames and are never printed.
"""
import collections
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _readers import read_xls, read_xlsx  # noqa: E402

# Deck code grammar as documented in the original q-stat.ru post:
#   [!]CC H T [#feat] [_P1] [_P2] [_ST] (turns)
# CC = class id, H = hero power digit, T = signature treasure digit, feat = starting deck feature,
# P1/P2 = passive ids (3 letters), ST = super-treasure id (2 letters). "!" = loss, "(n)" = turns.
CODE = re.compile(
    r"^(?P<loss>!?)(?P<cls>[A-Z]{2})(?P<hp>\d?)(?P<tr>\d?)(?:#(?P<feat>[a-z]+))?"
    r"(?P<p>(?:_[A-Z]{3}){0,2})(?:_(?P<st>[A-Z]{2}))?(?:\((?P<turns>\d+)\))?$"
)
PLAYER_CODE = re.compile(
    r"^(?P<cls>[A-Z]{2})(?P<hp>\d?)(?P<tr>\d?)(?:#(?P<feat>[a-z]+))?(?P<p>(?:_[A-Z]{3}){0,2})(?:_(?P<st>[A-Z]{2}))?$"
)


def classify_bad(code):
    s = code.strip()
    if "(" not in s:
        return "no_turns"
    if s.endswith("()"):
        return "empty_turns"
    if "__" in s or "_(" in s:
        return "empty_component"
    if "-" in s:
        return "wrong_separator"
    return "other"


def profile_fights(sheet):
    header = sheet[0][1]
    rows = [{header.get(k, k): v for k, v in r.items()} for _, r in sheet[1:]]
    empty_rows = sum(1 for r in rows if not r)
    runs = [r for r in rows if r]
    player_key = next(k for k in header.values() if k.lower() == "player")
    counts = collections.Counter(r.get(player_key) for r in runs)
    labels = {p: "R%d" % (i + 1) for i, (p, _) in enumerate(counts.most_common())}

    fights, bad, bad_kinds, turns, mismatch, partial = 0, 0, collections.Counter(), [], 0, 0
    ends = collections.Counter()
    components = collections.Counter()
    opp_known = collections.Counter()
    player_ok = 0
    by_recorder = collections.defaultdict(lambda: {"runs": 0, "fights": 0, "wins": 0})
    trailing_spaces = 0
    for r in runs:
        rec = labels[r.get(player_key)]
        if PLAYER_CODE.match(r.get("deck", "")):
            player_ok += 1
        fs = [r["f%d" % k] for k in range(1, 15) if r.get("f%d" % k)]
        w = sum(1 for f in fs if not f.startswith("!"))
        lost = len(fs) - w
        ends["%d-%d" % (w, lost)] += 1
        if int(r.get("wins", -1)) != w:
            mismatch += 1
        if w < 12 and lost < 3:
            partial += 1
        by_recorder[rec]["runs"] += 1
        by_recorder[rec]["fights"] += len(fs)
        by_recorder[rec]["wins"] += w
        for f in fs:
            fights += 1
            trailing_spaces += f != f.strip()
            m = CODE.match(f.strip())
            if not m or not m.group("turns"):
                bad += 1
                bad_kinds[classify_bad(f)] += 1
            if m:
                if m.group("turns"):
                    turns.append(int(m.group("turns")))
                components["hero_power_digit"] += bool(m.group("hp"))
                components["treasure_digit"] += bool(m.group("tr"))
                components["deck_feature"] += bool(m.group("feat"))
                n_pass = len([x for x in m.group("p").split("_") if x])
                components["passives_%d" % n_pass] += 1
                components["super_treasure"] += bool(m.group("st"))
                opp_known["parsed"] += 1
    dates = sorted(r["duelDate"] for r in runs if r.get("duelDate"))
    dup = collections.Counter(tuple(sorted(r.items())) for r in runs)
    return {
        "header": list(header.values()),
        "unlabeled_extra_columns": {k: sum(1 for r in runs if k in r)
                                    for k in sorted({k for r in runs for k in r if k not in header.values()})},
        "rows_total": len(rows),
        "empty_trailing_rows": empty_rows,
        "runs": len(runs),
        "recorders": len(counts),
        "runs_by_recorder": {labels[p]: c for p, c in counts.most_common()},
        "fights_wins_by_recorder": dict(by_recorder),
        "date_min": dates[0] if dates else None,
        "date_max": dates[-1] if dates else None,
        "distinct_dates": len(set(dates)),
        "date_format": "YYYY.MM.DD text" if dates and re.match(r"\d{4}\.\d{2}\.\d{2}$", dates[0]) else "other",
        "wins_distribution": dict(sorted(collections.Counter(int(r["wins"]) for r in runs if "wins" in r).items())),
        "fights_recorded": fights,
        "fight_codes_malformed": bad,
        "fight_codes_malformed_share": round(bad / fights, 4) if fights else None,
        "fight_codes_malformed_kinds": dict(bad_kinds),
        "fight_codes_trailing_spaces": trailing_spaces,
        "opponent_code_components_present": dict(components),
        "player_deck_codes_valid": player_ok,
        "runs_wins_field_mismatch_with_fights": mismatch,
        "runs_incomplete_recording(<12 wins and <3 losses)": partial,
        "run_end_states_wins-losses": dict(sorted(ends.items())),
        "turns": {"n": len(turns), "min": min(turns), "max": max(turns),
                  "mean": round(statistics.mean(turns), 2), "median": statistics.median(turns),
                  "share_le_3": round(sum(t <= 3 for t in turns) / len(turns), 3)} if turns else None,
        "player_class_runs": dict(collections.Counter(r["deck"][:2] for r in runs).most_common()),
        "economy_fields_filled": {k: sum(1 for r in runs if r.get(k) not in (None, "")) for k in ("gold", "dust", "packsDust")},
        "exact_duplicate_runs": sum(c - 1 for c in dup.values() if c > 1),
    }


def profile_dictionary(sheet):
    header = sheet[0][1]
    rows = [r for _, r in sheet[1:] if r]
    ids = [r.get("A") for r in rows]
    image_hosts = collections.Counter()
    for r in rows:
        for col, name in header.items():
            if "image" in name.lower() and r.get(col):
                image_hosts[re.sub(r"^https?://([^/]+)/.*$", r"\1", r[col])] += 1
    return {
        "columns": list(header.values()),
        "rows": len(rows),
        "duplicate_ids": len(ids) - len(set(ids)),
        "missing_en_name": sum(1 for r in rows if not any(r.get(c) for c, n in header.items() if n.startswith("en"))),
        "image_url_hosts": dict(image_hosts),
    }


def main(src):
    data, z = read_xlsx(os.path.join(src, "duels.xlsx"))
    core = z.read("docProps/core.xml").decode("utf-8")
    app = z.read("docProps/app.xml").decode("utf-8")
    out = {
        "duels.xlsx": {
            "sheets": {n: len([r for _, r in rows if r]) - 1 for n, rows in data.items()},
            "doc_created": re.search(r"<dcterms:created[^>]*>([^<]+)<", core).group(1),
            "doc_modified": (re.search(r"<dcterms:modified[^>]*>([^<]+)<", core) or [None, None])[1],
            "author_field_present": "<dc:creator>" in core,
            "last_modified_by_present": "<cp:lastModifiedBy>" in core,
            # major.minor only: a full "x.y.z.w" version string looks like an IPv4 address to the secrets scanner
            "application": re.sub(r"^(\w+)/(\d+\.\d+).*$", r"\1 \2", re.search(r"<Application>([^<]+)<", app).group(1)),
            "fights": profile_fights(data["Fights"]),
            "dictionaries": {n: profile_dictionary(rows) for n, rows in data.items() if n != "Fights"},
        },
    }
    xls_files = sorted((f for f in os.listdir(src) if f.lower().endswith(".xls")),
                       key=lambda f: os.path.getsize(os.path.join(src, f)))
    labels = {}
    for i, fname in enumerate(xls_files, start=1):
        name = "xls_notes_%d" % i
        labels[name] = fname
        sheets, cells = read_xls(os.path.join(src, fname))
        nums = [v for v in cells.values() if isinstance(v, float)]
        texts = [v for v in cells.values() if isinstance(v, str)]
        out[name] = {
            "bytes": os.path.getsize(os.path.join(src, fname)),
            "sheets": sheets,
            "rows": len({k[1] for k in cells}),
            "columns_used": sorted({k[2] for k in cells}),
            "numeric_cells": len(nums),
            "text_cells": len(texts),
            "fraction_like_texts": sum(bool(re.match(r"^\d+/\d+$", t)) for t in texts),
            "runs_avg_notes": sorted({t for t in texts if re.match(r"^\d+ runs [\d.]+ avg$", t)}),
        }
    nos = read_xls(os.path.join(src, labels["xls_notes_2"]))[1]
    vals = [v for k, v in nos.items() if k[2] == 2]
    out["xls_notes_2"]["column_C"] = {"n": len(vals), "sum": sum(vals), "mean": round(sum(vals) / len(vals), 1),
                                      "value_counts": dict(collections.Counter(vals).most_common())}
    import json
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "hs-duels")
