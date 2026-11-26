"""Resumable, rate-limited loader of ДТП cards from the Госавтоинспекция Open Data API (stat.gibdd.ru).

    python -m src.dtp.load_cards --trial                 # small trial (3 regions x 3 months)
    python -m src.dtp.load_cards --all                   # full load 2015-01 .. 2025-12, all source regions
    python -m src.dtp.load_cards --all                   # same command resumes after interruption
    python -m src.dtp.load_cards --retry-unconfirmed     # one more pass over unconfirmed / incomplete cells
    python -m src.dtp.load_cards --status                # print the region x month completeness matrix summary

Source terms: public open-data API documented at stat.gibdd.ru (section «ОТКРЫТЫЕ ДАННЫЕ (API)»), no key, no
robots.txt restrictions (404 on 2026-11-26). Materials of the МВД site may be reproduced with a link to the source.
The API is served over plain HTTP only (HTTPS does not answer): there is no transport protection, so every
response is validated structurally and internally (card count and killed/injured totals) and later reconciled
with independent МВД aggregates.

Politeness / access rules (never bypassed):
- one request at a time, at least MIN_INTERVAL seconds between requests (adaptive slow-down after errors);
- HTTP 403 / 429 or a captcha/HTML page stop the run immediately (no retries, no workarounds);
- a bounded number of retries with exponential backoff for 404 / 5xx / timeouts (the API returns random 404s);
- after MAX_CONSECUTIVE_FAILURES failed cells in a row the run stops and can be resumed later.

Cache (outside Git): data/raw/dtp/kartdtp/<reg>/<YYYY-MM>.json.gz, state.json (cell statuses), log.jsonl.
Cell statuses:
  ok               200, valid structure, cards == countcard, Σpog == pog_v, Σran == ran_v, countcard > 0
  empty_confirmed  200, valid structure, countcard == 0 and an empty card list
  incomplete       200, valid JSON but inconsistent counts/totals (kept, retried in later passes)
  unconfirmed      all attempts failed with 404 / 5xx / timeout — NOT evidence of zero accidents
  invalid          200 but not JSON or unexpected structure
  access_denied    403 / 429 / captcha — run stopped
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "raw" / "dtp" / "kartdtp"
STATE = CACHE / "state.json"
LOG = CACHE / "log.jsonl"
BASE = "http://stat.gibdd.ru/opendataapi/v1"
USER_AGENT = "q-stat-revival-research/1.0 (open-data analysis; one request at a time)"
MIN_INTERVAL = 1.2           # seconds between requests
MAX_ATTEMPTS = 5             # per cell per pass
BACKOFF = [5, 15, 45, 120]   # seconds before attempts 2..5 (+ jitter)
TIMEOUT = 120
MAX_CONSECUTIVE_FAILURES = 25
PERIOD = ("2015-01", "2025-12")
TRIAL_REGIONS = ["1199", "1177", "1151"]
TRIAL_MONTHS = ["2015-07", "2020-07", "2025-07"]
FINAL = {"ok", "empty_confirmed"}


class AccessDenied(RuntimeError):
    pass


def months(a: str, b: str):
    y, m = map(int, a.split("-"))
    y2, m2 = map(int, b.split("-"))
    while (y, m) <= (y2, m2):
        yield f"{y:04d}-{m:02d}"
        m += 1
        if m == 13:
            y, m = y + 1, 1


def api_date(ym: str) -> str:
    y, m = ym.split("-")
    return f"{int(m)}.{y}"


def load_state():
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save_state(state):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    os.replace(tmp, STATE)


def log(event: dict):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **event},
                           ensure_ascii=False) + "\n")


_last_request = [0.0]
_interval = [MIN_INTERVAL]
_server_time = [0.0]
_started = [0.0]
GROUP_SIZE = 10


def http_get(url: str):
    wait = _last_request[0] + _interval[0] - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    _started[0] = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.read(), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        return e.code, e.read() if e.fp else b"", e.headers.get("Content-Type", "") if e.headers else ""
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        return None, str(e).encode(), ""
    finally:
        now = time.monotonic()
        _server_time[0] = now - _started[0]
        _last_request[0] = now + max(0.0, 0.25 * _server_time[0])   # extra pause after slow (heavy) responses


def fetch_regions():
    """Region codes of the source dictionary (code 1); 1100 (Russia) is not allowed by the API."""
    status, body = None, b""
    for i in range(MAX_ATTEMPTS):
        if i:
            time.sleep(BACKOFF[min(i - 1, len(BACKOFF) - 1)])
        status, body, _ = http_get(f"{BASE}/dictionary/rows?code=1")
        log({"cell": "dictionary", "http": status, "try": i + 1})
        if status in (403, 429):
            raise AccessDenied(f"HTTP {status} for dictionary")
        if status == 200:
            break
    if status != 200:
        raise RuntimeError(f"dictionary request failed after {MAX_ATTEMPTS} attempts: HTTP {status}")
    data = json.loads(body)
    rows = next(d for d in data["results"] if d["dict_code"] == 1)["dict_rows"]
    out = [{"code": r["rows_code"], "name": r["rows_name"], "start": r.get("start_date"), "finish": r.get("finish_date")}
           for r in rows if r["rows_code"] != "1100"]
    path = CACHE / "regions_dictionary.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"fetched": dt.date.today().isoformat(), "sha256": hashlib.sha256(body).hexdigest(),
                                "regions": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def validate(body: bytes, reg: str, ym: str):
    """Return (status, info) for a 200 response."""
    head = body[:200].lstrip().lower()
    if head.startswith(b"<"):
        if b"captcha" in body.lower():
            raise AccessDenied("captcha page")
        return "invalid", {"error": "html instead of json"}
    try:
        d = json.loads(body)
    except ValueError as e:
        return "invalid", {"error": f"json: {e}"[:200]}
    try:
        regions = d["results"]["region_list"]
        if len(regions) != 1 or str(regions[0]["reg_code"]) != reg:
            return "invalid", {"error": "unexpected region list"}
        if str(d["results"]["date"]) != api_date(ym):
            return "invalid", {"error": f"unexpected date {d['results']['date']}"}
        res = regions[0]["pok_list"][0]["result"][0]
        cards = res["dtpcardlist"]["info_dtp"]
        info = {"countcard": int(res["countcard"]), "n_cards": len(cards), "pog_v": int(res["pog_v"]),
                "ran_v": int(res["ran_v"]), "sum_pog": sum(int(c.get("pog") or 0) for c in cards),
                "sum_ran": sum(int(c.get("ran") or 0) for c in cards)}
    except (KeyError, IndexError, TypeError, ValueError) as e:
        return "invalid", {"error": f"structure: {e!r}"[:200]}
    consistent = (info["countcard"] == info["n_cards"] and info["pog_v"] == info["sum_pog"]
                  and info["ran_v"] == info["sum_ran"])
    if not consistent:
        return "incomplete", info
    return ("empty_confirmed" if info["countcard"] == 0 else "ok"), info


def validate_region(region: dict, reg: str):
    try:
        res = region["pok_list"][0]["result"][0]
        cards = res["dtpcardlist"]["info_dtp"]
        info = {"countcard": int(res["countcard"]), "n_cards": len(cards), "pog_v": int(res["pog_v"]),
                "ran_v": int(res["ran_v"]), "sum_pog": sum(int(c.get("pog") or 0) for c in cards),
                "sum_ran": sum(int(c.get("ran") or 0) for c in cards)}
    except (KeyError, IndexError, TypeError, ValueError) as e:
        return "invalid", {"error": f"structure: {e!r}"[:200]}
    if not (info["countcard"] == info["n_cards"] and info["pog_v"] == info["sum_pog"] and info["ran_v"] == info["sum_ran"]):
        return "incomplete", info
    return ("empty_confirmed" if info["countcard"] == 0 else "ok"), info


def load_group(regs, ym, state):
    """One request for several regions of one month (the API accepts a list in `reg`).
    Every region subtree is validated and cached separately (canonical JSON of the subtree)."""
    url = f"{BASE}/kartdtp/rows?pok=1&dat={api_date(ym)}&reg={','.join(regs)}"
    out = {}
    status = None
    for i in range(MAX_ATTEMPTS):
        if i:
            time.sleep(BACKOFF[min(i - 1, len(BACKOFF) - 1)] * (1 + random.random() * 0.2))
        status, body, _ = http_get(url)
        elapsed = round(_server_time[0], 2)
        if status in (403, 429):
            log({"group": regs, "month": ym, "http": status, "event": "access_denied"})
            raise AccessDenied(f"HTTP {status} for group starting {regs[0]} {ym}")
        if status != 200:
            log({"group": regs, "month": ym, "http": status, "status": "retry", "try": i + 1, "s": elapsed})
            continue
        if body[:200].lstrip().startswith(b"<"):
            if b"captcha" in body.lower():
                raise AccessDenied("captcha page")
            log({"group": regs, "month": ym, "http": 200, "status": "invalid_html", "try": i + 1})
            continue
        try:
            d = json.loads(body)
            if str(d["results"]["date"]) != api_date(ym):
                raise ValueError("unexpected date")
            regions = {str(r["reg_code"]): r for r in d["results"]["region_list"]}
        except (ValueError, KeyError, TypeError) as e:
            log({"group": regs, "month": ym, "http": 200, "status": "invalid", "try": i + 1, "error": str(e)[:120]})
            continue
        raw_sha = hashlib.sha256(body).hexdigest()
        for reg in regs:
            key = f"{reg}|{ym}"
            prev = state.get(key, {})
            if reg not in regions:
                out[key] = {"status": "incomplete", "http": 200, "error": "region missing in group response",
                            "attempts": prev.get("attempts", 0) + 1, "mode": "group"}
                continue
            st, info = validate_region(regions[reg], reg)
            sub = json.dumps(regions[reg], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
            if st in FINAL or (st == "incomplete" and prev.get("status") not in FINAL):
                path = CACHE / reg / f"{ym}.json.gz"
                path.parent.mkdir(parents=True, exist_ok=True)
                with gzip.open(path, "wb", compresslevel=6) as f:
                    f.write(sub)
            out[key] = {"status": st, "http": 200, "attempts": prev.get("attempts", 0) + 1, "bytes": len(sub),
                        "sha256": hashlib.sha256(sub).hexdigest(), "group_response_sha256": raw_sha,
                        "fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "mode": "group", **info}
        log({"group": regs, "month": ym, "http": 200, "status": "group_ok", "try": i + 1, "s": elapsed,
             "bytes": len(body), "sha256": raw_sha,
             "cells": {k.split("|")[0]: v["status"] for k, v in out.items()}})
        return out
    for reg in regs:
        key = f"{reg}|{ym}"
        prev = state.get(key, {})
        out[key] = {"status": "unconfirmed", "http": status, "attempts": prev.get("attempts", 0) + MAX_ATTEMPTS,
                    "error": f"group request failed: HTTP {status}", "mode": "group",
                    "fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    return out


def load_cell(reg: str, ym: str, state: dict):
    key = f"{reg}|{ym}"
    prev = state.get(key, {})
    url = f"{BASE}/kartdtp/rows?pok=1&dat={api_date(ym)}&reg={reg}"
    attempts = prev.get("attempts", 0)
    last = None
    for i in range(MAX_ATTEMPTS):
        if i:
            time.sleep(BACKOFF[min(i - 1, len(BACKOFF) - 1)] * (1 + random.random() * 0.2))
        attempts += 1
        t0 = time.monotonic()
        status, body, ctype = http_get(url)
        elapsed = round(time.monotonic() - t0, 2)
        if status in (403, 429):
            log({"cell": key, "http": status, "event": "access_denied"})
            raise AccessDenied(f"HTTP {status} for {key}")
        if status == 200:
            st, info = validate(body, reg, ym)
            if st in ("ok", "empty_confirmed", "incomplete"):
                path = CACHE / reg / f"{ym}.json.gz"
                path.parent.mkdir(parents=True, exist_ok=True)
                if st != "incomplete" or not (prev.get("status") in FINAL):
                    with gzip.open(path, "wb", compresslevel=6) as f:
                        f.write(body)
                rec = {"status": st, "http": 200, "attempts": attempts, "bytes": len(body),
                       "sha256": hashlib.sha256(body).hexdigest(), "fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                       "seconds": elapsed, **info}
                log({"cell": key, "http": 200, "status": st, "try": i + 1, "s": elapsed, **info})
                if st == "incomplete":
                    last = rec
                    continue
                _interval[0] = max(MIN_INTERVAL, _interval[0] * 0.9)
                return rec
            last = {"status": st, "http": 200, "attempts": attempts, **info}
            log({"cell": key, "http": 200, "status": st, "try": i + 1, **info})
        else:
            last = {"status": "unconfirmed", "http": status, "attempts": attempts,
                    "error": (body[:120].decode("utf-8", "replace") if status is None else f"HTTP {status}")}
            log({"cell": key, "http": status, "status": "retry", "try": i + 1, "s": elapsed})
            _interval[0] = min(10.0, _interval[0] * 1.5)
    last["fetched"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    return last


def run(regions, month_list, only_unfinished=True):
    CACHE.mkdir(parents=True, exist_ok=True)
    state = load_state()
    todo = [(r, m) for r in regions for m in month_list
            if not (only_unfinished and state.get(f"{r}|{m}", {}).get("status") in FINAL)]
    print(f"[load] {len(todo)} cells to request ({len(regions)} regions x {len(month_list)} months; "
          f"already final: {len(regions) * len(month_list) - len(todo)})", flush=True)
    consecutive = 0
    started = time.monotonic()
    for n, (r, m) in enumerate(todo, 1):
        try:
            rec = load_cell(r, m, state)
        except AccessDenied as e:
            save_state(state)
            print(f"[load] STOPPED: access denied by the source ({e}). Nothing is bypassed. "
                  f"Resume later with the same command.", flush=True)
            return 2
        state[f"{r}|{m}"] = rec
        consecutive = 0 if rec["status"] in FINAL else consecutive + 1
        if n % 10 == 0 or n == len(todo):
            save_state(state)
            rate = n / max(1e-9, time.monotonic() - started)
            print(f"[load] {n}/{len(todo)} last={r}|{m} {rec['status']} ~{rate*3600:.0f} cells/h", flush=True)
        if consecutive >= MAX_CONSECUTIVE_FAILURES:
            save_state(state)
            print(f"[load] STOPPED after {consecutive} consecutive failed cells. Resume later with the same command.",
                  flush=True)
            return 3
    save_state(state)
    return 0


def run_grouped(regions, month_list):
    CACHE.mkdir(parents=True, exist_ok=True)
    state = load_state()
    started = time.monotonic()
    done = 0
    consecutive = 0
    total_groups = sum(1 for m in month_list for i in range(0, len(regions), GROUP_SIZE)
                       if any(state.get(f"{r}|{m}", {}).get("status") not in FINAL for r in regions[i:i + GROUP_SIZE]))
    print(f"[load] group pass: {total_groups} requests ({len(regions)} regions x {len(month_list)} months, "
          f"groups of {GROUP_SIZE})", flush=True)
    for m in month_list:
        for i in range(0, len(regions), GROUP_SIZE):
            regs = [r for r in regions[i:i + GROUP_SIZE] if state.get(f"{r}|{m}", {}).get("status") not in FINAL]
            if not regs:
                continue
            try:
                res = load_group(regs, m, state)
            except AccessDenied as e:
                save_state(state)
                print(f"[load] STOPPED: access denied by the source ({e}). Nothing is bypassed. "
                      f"Resume later with: python -m src.dtp.load_cards --all", flush=True)
                return 2
            state.update(res)
            done += 1
            ok = all(v["status"] in FINAL for v in res.values())
            consecutive = 0 if ok else consecutive + 1
            save_state(state)
            if done % 5 == 0 or done == total_groups:
                rate = done / max(1e-9, time.monotonic() - started)
                eta = (total_groups - done) / max(rate, 1e-9) / 3600
                print(f"[load] {done}/{total_groups} groups, month {m}, ~{rate*3600:.0f} req/h, ETA ~{eta:.1f} h", flush=True)
            if consecutive >= MAX_CONSECUTIVE_FAILURES:
                print(f"[load] STOPPED after {consecutive} consecutive failed groups. "
                      f"Resume later with: python -m src.dtp.load_cards --all", flush=True)
                return 3
    rest = [(k.split("|")[0], k.split("|")[1]) for k, v in sorted(state.items()) if v["status"] not in FINAL]
    if rest:
        print(f"[load] single-region pass for {len(rest)} non-final cells", flush=True)
        for reg, m in rest:
            try:
                state[f"{reg}|{m}"] = load_cell(reg, m, state)
            except AccessDenied as e:
                save_state(state)
                print(f"[load] STOPPED: access denied ({e}).", flush=True)
                return 2
            save_state(state)
    status_report()
    return 0


def status_report(regions=None):
    state = load_state()
    cnt = {}
    for k, v in state.items():
        cnt[v["status"]] = cnt.get(v["status"], 0) + 1
    cards = sum(v.get("n_cards", 0) for v in state.values() if v["status"] == "ok")
    print(json.dumps({"cells": len(state), "by_status": cnt, "cards_in_ok_cells": cards}, ensure_ascii=False, indent=1))


def main(argv=None):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--trial", action="store_true")
    g.add_argument("--all", action="store_true")
    g.add_argument("--retry-unconfirmed", action="store_true")
    g.add_argument("--status", action="store_true")
    a = ap.parse_args(argv)
    if a.status:
        status_report()
        return 0
    regions_file = CACHE / "regions_dictionary.json"
    regions = json.loads(regions_file.read_text(encoding="utf-8"))["regions"] if regions_file.exists() else fetch_regions()
    codes = [r["code"] for r in regions]
    if a.trial:
        return run(TRIAL_REGIONS, TRIAL_MONTHS)
    if a.retry_unconfirmed:
        return run(codes, list(months(*PERIOD)))
    return run_grouped(codes, list(months(*PERIOD)))


if __name__ == "__main__":
    sys.exit(main())
