"""Build the browser data of «Долгострои Владивостока: семь лет спустя» from the historical cohort and the evidence
journal. Statuses are DERIVED from evidence by fixed rules (never typed by hand); every status links to evidence rows.

    python -m src.long_term.build

Inputs:  long-term_constructions/data.csv (historical, read-only, SHA-256 pinned)
         src/long_term/evidence_v2026-11.csv (normalised evidence journal, one fact per row)
         web/assets/geo/vladivostok-osm.json (derived OSM basemap, see basemap.py)
Outputs: web/reports/long-term/data/{meta,objects,evidence,extras,manifest}.json

Status rules (owner decisions L1–L9; see LONG_TERM_CONSTRUCTIONS_IMPLEMENTATION_REPORT §4):
- only rows that are reachable, of kind official / fund / media and with match confidence high or medium can set
  a status ("eligible"); archive snapshots, indirect hints, low-confidence or unreachable rows are shown but never
  set a status; absence of information is never an event;
- commissioned          — an eligible «commissioned» fact for this very building;
- conflicting           — eligible commissioned AND a later eligible «not commissioned / under construction» fact;
- group_partial         — only a complex-level commissioning fact exists (houses not identified): no house-level status;
- compensation          — eligible decision to restore rights by payments, no commissioning: payments ≠ commissioning;
- not_commissioned      — eligible «not commissioned / under construction / abandoned» fact dated after 2019-10-23
                          (unless a later commissioning hint exists — then unknown with flag «later_commissioning_hint»);
- unknown               — none of the above (may carry indirect hints, e.g. the last archived deadline).
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
from collections import Counter
from pathlib import Path

from src.long_term import cohort as C

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "src" / "long_term" / "evidence_v2026-11.csv"
OUT = ROOT / "web" / "reports" / "long-term" / "data"
BASEMAP = ROOT / "web" / "assets" / "geo" / "vladivostok-osm.json"
MANUAL = ROOT / "src" / "long_term" / "manual_checks_v2026-11.csv"

# Sources used or checked; terms are summarised (see LONG_TERM_CONSTRUCTIONS_DATA_SOURCES). Only single facts with
# a link are used; no texts, photos or systematic copies.
SOURCES = [
    {"name": "Историческая выборка 2019: q-stat-ru/long-term (data.csv), VL.ru", "url": "https://github.com/q-stat-ru/long-term",
     "access": {"ru": "локальная копия; совпадает с GitHub", "en": "local copy; identical to GitHub"},
     "terms": {"ru": "без лицензии; используются только факты (адрес, сроки, застройщик)", "en": "no licence; facts only (address, deadlines, developer)"},
     "used": {"ru": "когорта 31 дома, сроки 2019 г.", "en": "the 31-building cohort, 2019 deadlines"}},
    {"name": "Фонд поддержки обманутых дольщиков Приморского края (fppk.info)", "url": "https://fppk.info/objects/",
     "access": {"ru": "доступен", "en": "reachable"}, "terms": {"ru": "условия не опубликованы; факты со ссылкой", "en": "no published terms; facts with a link"},
     "used": {"ru": "даты ввода, признание проблемным объектом", "en": "commissioning dates, problem-object status"}},
    {"name": "Фонд развития территорий — проекты Фонда (фрт.рф)", "url": "https://xn--p1aee.xn--p1ai/projects/?REGION_ID=456",
     "access": {"ru": "доступен", "en": "reachable"}, "terms": {"ru": "© все права защищены; факты со ссылкой", "en": "© all rights reserved; facts with a link"},
     "used": {"ru": "решения о выплатах возмещения", "en": "decisions on compensation payments"}},
    {"name": "newsvl.ru и другие местные СМИ", "url": "https://www.newsvl.ru/",
     "access": {"ru": "свежие статьи доступны; 2019–2021 — через Internet Archive", "en": "recent articles reachable; 2019–2021 via the Internet Archive"},
     "terms": {"ru": "ссылка обязательна; используются только факты", "en": "link required; facts only"},
     "used": {"ru": "сообщения о вводе и о недостроях", "en": "reports of commissioning and of unfinished buildings"}},
    {"name": "Internet Archive (снимки VL.ru)", "url": "https://web.archive.org/",
     "access": {"ru": "доступен; снимки редкие", "en": "reachable; snapshots are sparse"},
     "terms": {"ru": "права исходных правообладателей; только факт «срок на дату снимка»", "en": "original rights holders; only «deadline as of snapshot date»"},
     "used": {"ru": "косвенные свидетельства (не устанавливают статус)", "en": "indirect hints (never set a status)"}},
    {"name": "ЕИСЖС / наш.дом.рф, портал Приморья, администрация Владивостока, ГИС ЖКХ", "url": "",
     "access": {"ru": "недоступны из среды проверки (403, отказ соединения); не обходились", "en": "unreachable from the checking environment (403, refused); not bypassed"},
     "terms": {"ru": "—", "en": "—"}, "used": {"ru": "не использованы; список ручных проверок — в таблице выше", "en": "not used; manual-check list above"}},
    {"name": "OpenStreetMap (Overpass API, разовая выгрузка)", "url": "https://www.openstreetmap.org/copyright",
     "access": {"ru": "1 запрос, 26.11.2026", "en": "one query, 2026-11-26"}, "terms": {"ru": "ODbL 1.0, атрибуция", "en": "ODbL 1.0, attribution"},
     "used": {"ru": "подложка карты (береговая линия, дороги, подписи)", "en": "basemap (coastline, roads, labels)"}},
]

EVENT_TYPES = {"commissioned", "not_commissioned_on", "under_construction_on", "deadline_seen", "compensation_decision",
               "problem_recognised", "completion_planned", "developer_bankruptcy", "demolition_or_abandoned",
               "no_information", "other"}
SOURCE_KINDS = {"official", "fund", "media", "archive_snapshot", "indirect", "absence"}
CONFIDENCE = {"high", "medium", "low"}
PRECISIONS = {"day", "month", "quarter", "year", "unknown"}
STATUSES = ["commissioned", "conflicting", "group_partial", "compensation", "not_commissioned", "unknown"]
FIELDS = ["ev_id", "ltc_ids", "event_type", "event_from", "event_to", "date_precision", "published_on", "checked_on",
          "source_kind", "source_name", "url", "confidence", "match_basis", "address_alt", "fact", "reachable", "verified_by"]
NOT_DONE = {"not_commissioned_on", "under_construction_on", "demolition_or_abandoned"}


def d(s):
    return dt.date.fromisoformat(s) if s else None


def months(a: dt.date, b: dt.date) -> float:
    return round((b - a).days / 30.4375, 1)


def load_evidence(path: Path = EVIDENCE) -> list[dict]:
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    seen = set()
    for r in rows:
        missing = [f for f in FIELDS if f not in r]
        if missing:
            raise ValueError(f"evidence: missing columns {missing}")
        assert r["ev_id"] not in seen, f"duplicate ev_id {r['ev_id']}"
        seen.add(r["ev_id"])
        assert r["event_type"] in EVENT_TYPES, r
        assert r["source_kind"] in SOURCE_KINDS, r
        assert r["confidence"] in CONFIDENCE, r
        assert r["date_precision"] in PRECISIONS, r
        assert r["reachable"] in ("yes", "no"), r
        assert r["checked_on"], r
        if r["event_from"] and r["event_to"]:
            assert d(r["event_from"]) <= d(r["event_to"]), r
        if r["source_kind"] != "absence":
            assert r["url"].startswith("http"), r
        r["ids"] = [x.strip() for x in r["ltc_ids"].split(";") if x.strip()]
    return rows


def eligible(r) -> bool:
    return (r["reachable"] == "yes" and r["source_kind"] in ("official", "fund", "media")
            and r["confidence"] in ("high", "medium"))


def derive_status(b: C.Building, ev: list[dict]) -> dict:
    own = [r for r in ev if b.ltc_id in r["ids"]]
    grp = [r for r in ev if b.group_id and b.group_id in r["ids"] and b.ltc_id not in r["ids"]]
    el = [r for r in own if eligible(r)]
    comm = [r for r in el if r["event_type"] == "commissioned"]
    notdone = [r for r in el if r["event_type"] in NOT_DONE and r["event_from"] and d(r["event_to"] or r["event_from"]) > C.PUBLISHED]
    comp = [r for r in el if r["event_type"] == "compensation_decision"]
    basis, flags = [], []
    out = {"status": "unknown", "commissioned": None, "not_done_as_of": None, "compensation_on": None}
    if comm:
        ivs = sorted({(r["event_from"], r["event_to"] or r["event_from"]) for r in comm})
        lo = max(d(a) for a, _ in ivs)
        hi = min(d(b2) for _, b2 in ivs)
        if lo > hi:
            flags.append("commissioning_date_conflict")   # non-overlapping dates from different sources — all kept
        # interval used for metrics: the intersection if consistent, else the union (widest honest interval)
        start, end = (lo, hi) if lo <= hi else (min(d(a) for a, _ in ivs), max(d(b2) for _, b2 in ivs))
        out["commissioned"] = {"from": start.isoformat(), "to": end.isoformat()}
        later = [r for r in notdone if d(r["event_from"]) > end]
        out["status"] = "conflicting" if later else "commissioned"
        basis = [r["ev_id"] for r in comm + later]
    elif any(eligible(r) and r["event_type"] == "commissioned" for r in grp):
        out["status"] = "group_partial"
        basis = [r["ev_id"] for r in grp if eligible(r) and r["event_type"] == "commissioned"]
    elif comp:
        out["status"] = "compensation"
        out["compensation_on"] = min(r["event_from"] for r in comp)
        basis = [r["ev_id"] for r in comp]
        if notdone:
            out["not_done_as_of"] = max(r["event_to"] or r["event_from"] for r in notdone)
            basis += [r["ev_id"] for r in notdone]
    elif notdone:
        last = max(notdone, key=lambda r: r["event_to"] or r["event_from"])
        last_d = last["event_to"] or last["event_from"]
        # a later (non-eligible) commissioning hint makes «not commissioned as of X» stale: the status is unknown
        later_hint = [r for r in own if not eligible(r) and r["event_type"] == "commissioned" and r["event_from"] and r["event_from"] > last_d]
        if later_hint:
            flags.append("later_commissioning_hint")
        else:
            out["status"] = "not_commissioned"
            out["not_done_as_of"] = last_d
            basis = [r["ev_id"] for r in notdone]
    hints = [r for r in own + grp if not eligible(r) or r["event_type"] in ("deadline_seen", "problem_recognised", "completion_planned")]
    last_hint = max((r for r in hints if r["event_from"]), key=lambda r: r["event_to"] or r["event_from"], default=None)
    out.update({"basis": basis, "flags": flags, "evidence": [r["ev_id"] for r in own + grp],
                "last_hint": last_hint["ev_id"] if last_hint else None})
    return out


def metrics(b: C.Building, st: dict) -> dict:
    m = {
        "delay_at_publication_m": months(b.deadline_orig, C.PUBLISHED),                    # M1 (fixes L2/L3)
        "shift_2019_m": months(b.deadline_orig, b.deadline_new_2019) if b.deadline_new_2019 else None,  # M2
        "commission_delay_m": None, "duration_y": None, "delay_at_last_confirmation_m": None, "delay_at_snapshot_m": None,
    }
    if st["commissioned"]:
        c0, c1 = d(st["commissioned"]["from"]), d(st["commissioned"]["to"])
        m["commission_delay_m"] = [months(b.deadline_orig, c0), months(b.deadline_orig, c1)]            # M3 interval
        m["duration_y"] = [round((c0 - b.start.end).days / 365.25, 1), round((c1 - b.start.start).days / 365.25, 1)]
    if st["status"] in ("not_commissioned", "compensation") and st["not_done_as_of"]:
        last = d(st["not_done_as_of"])
        m["delay_at_last_confirmation_m"] = months(b.deadline_orig, last)                  # established lower bound
        m["delay_at_snapshot_m"] = months(b.deadline_orig, C.SNAPSHOT)                     # conditional on no change
    return m


def build(log=print) -> dict:
    cohort = C.load_cohort(expected_sha=C.HIST_SHA256)
    ev = load_evidence()
    known = {b.ltc_id for b in cohort} | {b.group_id for b in cohort if b.group_id} | {x["xid"] for x in C.EXTRA}
    for r in ev:
        bad = [i for i in r["ids"] if i not in known]
        assert not bad, f"{r['ev_id']}: unknown ids {bad}"
    objs = []
    for b in cohort:
        st = derive_status(b, ev)
        objs.append({
            "id": b.ltc_id, "group": b.group_id, "complex": b.complex_ru, "complex_en": b.complex_en, "house": b.house,
            "name_2019": b.name_2019, "address_2019": b.address_2019, "address": b.address_norm,
            "address_alt": sorted({r["address_alt"] for r in ev if b.ltc_id in r["ids"] and r["address_alt"]}),
            "developer": b.developer_2019, "developer_type": b.developer_type, "lat": b.lat, "lon": b.lon,
            "start": b.start.iso(), "start_csv": b.start_csv, "deadline_orig": b.deadline_orig.isoformat(),
            "deadline_new_2019": b.deadline_new_2019.isoformat() if b.deadline_new_2019 else None,
            "feb_table": b.feb_table, "notes": b.notes, **st, "metrics": metrics(b, st),
        })
    counts = Counter(o["status"] for o in objs)
    n = len(objs)
    used = {e for o in objs for e in o["evidence"]}
    groups = {}
    for g in sorted({o["group"] for o in objs if o["group"]}):
        rows = [r for r in ev if g in r["ids"]]
        groups[g] = {"members": [o["id"] for o in objs if o["group"] == g], "evidence": [r["ev_id"] for r in rows]}
    extras = []
    for x in C.EXTRA:
        rows = [r for r in ev if x["xid"] in r["ids"]]
        extras.append({**x, "evidence": [r["ev_id"] for r in rows]})
    manual = []
    if MANUAL.exists():
        for r in csv.DictReader(MANUAL.open(encoding="utf-8")):
            manual.append({"ids": [x.strip() for x in r["ids"].split(";") if x.strip()], "what": r["what"], "url": r["url"], "reason": r["reason"]})
    meta = {
        "title": {"ru": "Долгострои Владивостока: семь лет спустя", "en": "Vladivostok's Delayed Housing Projects: Seven Years Later"},
        "published_2019": C.PUBLISHED.isoformat(), "feb_table_date": C.FEB_TABLE_DATE.isoformat(),
        "snapshot": C.SNAPSHOT.isoformat(), "cohort_n": n,
        "status_counts": {s: counts.get(s, 0) for s in STATUSES},
        "shares": {s: {"n": counts.get(s, 0), "of": n} for s in STATUSES},
        "statuses": STATUSES, "groups": groups,
        "evidence_counts": dict(Counter(r["source_kind"] for r in ev)),
        "historical_csv_sha256": C.HIST_SHA256, "sources": SOURCES, "manual_checks": manual,
        "basemap": {"file": "assets/geo/vladivostok-osm.json", "attribution": "© OpenStreetMap contributors (ODbL)"},
        "built": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
    }
    evidence_out = [{k: r[k] for k in FIELDS if k not in ("ltc_ids",)} | {"ids": r["ids"]} for r in ev]
    OUT.mkdir(parents=True, exist_ok=True)
    files = {"meta.json": meta, "objects.json": objs, "evidence.json": evidence_out, "extras.json": extras}
    manifest = {}
    for name, obj in files.items():
        p = OUT / name
        p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        manifest[name] = {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    (OUT / "manifest.json").write_text(json.dumps({"built": meta["built"], "files": manifest}, indent=1), encoding="utf-8")
    log(f"[ltc] cohort {n}, statuses {dict(counts)}, evidence {len(ev)} rows ({len(used)} linked to buildings)")
    return {"objects": objs, "meta": meta, "evidence": ev, "extras": extras}


if __name__ == "__main__":
    build()
