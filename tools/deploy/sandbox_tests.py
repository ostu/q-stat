"""Scenario tests of the deployment against the ISOLATED sandbox on the hosting (never the real site).

    .venv\\Scripts\\python.exe -m tools.deploy.sandbox_tests --seed <old site .tar.gz> [--keep]

The sandbox is <home>/q-stat-deploy-sandbox (outside www/, not served): its own www/ with the old site as
q-stat.ru and decoy folders named like the neighbour sites and the owner's backups, and its own deploy root.
Every scenario runs the real entry point (deploy-production.ps1 -Target sandbox …) in Windows PowerShell 5.1;
faults are injected only through the sandbox-only switches. At the end the sandbox is removed (unless --keep)
and a JSON report is written to dist/_deploy/sandbox-tests.json. Requires a clean Git tree (like a deploy)
and an existing production build in dist/site (build-site.cmd production)."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from . import local as L
from . import remote as R

PS1 = L.ROOT / "deploy-production.ps1"
REPORT = L.WORK / "sandbox-tests.json"


PAUSE = 20        # seconds between scenario runs: bursts of SSH logins get the client blocked by the hosting firewall
BLOCKED = "server not reachable"     # ssh_problem() wording for timeouts / dropped connections


class NetworkStop(SystemExit):
    """The server stopped answering (network problem or the hosting firewall): stop all server tests at once."""


def ps(*args: str, timeout: int = 900) -> tuple[int, str]:
    time.sleep(PAUSE)
    argv = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(PS1), "-Target", "sandbox",
            *args]
    p = subprocess.run(argv, cwd=L.ROOT, capture_output=True, timeout=timeout)
    out = (p.stdout + p.stderr).decode("utf-8", "replace")
    if BLOCKED in out:
        raise NetworkStop(f"stopped: {' '.join(args)} could not reach the server — {out[-600:]}")
    return p.returncode, out


def ssh_count() -> int:
    try:
        return int(json.loads(L.PACE_FILE.read_text(encoding="utf-8")).get("count", 0))
    except (OSError, ValueError):
        return 0


class Runner:
    def __init__(self, seed: Path):
        self.cfg = L.load_config("sandbox")
        self.ssh = L.SSH(self.cfg)
        self.seed = seed
        self.results = []

    def call(self, cmd, **p):
        try:
            return self.ssh.call(cmd, p, check=False)
        except L.DeployError as e:
            raise NetworkStop(f"stopped: {cmd} failed — {e}")

    def status(self) -> dict:
        return self.call("status", **L.probe_params(self.cfg)).get("info") or {}

    def record(self, sid, name, ok, **evidence):
        self.results.append(dict(id=sid, name=name, result="PASS" if ok else "FAIL", **evidence))
        print(f"{'PASS' if ok else 'FAIL'}  {sid} {name}  {json.dumps(evidence, ensure_ascii=False)[:300]}", flush=True)

    def deploy(self, *extra, timeout=900):
        return ps("-SkipChecks", "-Yes", *extra, timeout=timeout)

    def run(self, keep: bool):
        c = self.call
        # ---------------------------------------------------------------- setup
        c("sandbox_destroy")
        assert c("sandbox_init")["ok"]
        self.ssh.upload([self.seed], R.TARGETS["sandbox"]["base"])
        remote_seed = R.TARGETS["sandbox"]["base"] + "/" + self.seed.name
        if self.seed.name != "seed.tar.gz":
            raise SystemExit("the seed file must be named seed.tar.gz (copy it under that name)")
        seeded = c("sandbox_seed", seed_sha256=R.sha256_file(str(self.seed)), extra_file="site-ispmanager.tar.gz")
        assert seeded["ok"], seeded
        decoys0 = c("fingerprint")["entries"]
        st0 = self.status()
        seed_digest = st0["live_digest"]
        print(f"sandbox ready: {seeded['files']} files, digest {seed_digest[:16]}, remote seed {remote_seed}")

        # 14/15 path guard self-test on both targets (read-only)
        g_s = c("selftest_guard")
        g_p = L.SSH(L.load_config("production")).call("selftest_guard", {}, check=False)
        self.record("T14a", "path guard refuses neighbours/backups/escapes (sandbox rules)", g_s["ok"],
                    refused=len(g_s["guard"]) + len(g_s["rmtree"]) - len(g_s["allowed"]), allowed=g_s["allowed"])
        self.record("T14b", "path guard refuses neighbours/backups/escapes (production rules, read-only)", g_p["ok"],
                    allowed=g_p["allowed"])

        # 2 dry run changes nothing
        rc, out = self.deploy("-DryRun")
        st = self.status()
        self.record("T02", "DryRun changes nothing", rc == 0 and "DRY RUN OK" in out and st["live_digest"] == seed_digest
                    and not st["root_exists"], rc=rc, deploy_root_created=st["root_exists"])

        # 3 SSH errors
        rc, out = self.deploy("-Fault", "ssh_error")
        self.record("T03a", "SSH error (host not resolved) stops before any change", rc != 0 and "not resolved" in out, rc=rc)

        # 6 wrong target path
        rc, out = self.deploy("-Fault", "wrong_path")
        self.record("T06", "wrong target path refused by the server", rc != 0 and "mismatch" in out, rc=rc)

        # 7 disk budget
        rc, out = self.deploy("-BudgetMb", "1")
        self.record("T07", "insufficient disk budget stops the deployment", rc != 0 and "disk budget" in out, rc=rc)

        # 5 incomplete build
        rc, out = self.deploy("-Fault", "incomplete_build")
        self.record("T05", "incomplete build refused before upload", rc != 0 and "required file missing" in out, rc=rc)

        # 4 damaged archive
        rc, out = self.deploy("-Fault", "corrupt_archive")
        st = self.status()
        self.record("T04", "damaged archive detected, live site untouched, lock released",
                    rc != 0 and "damaged upload" in out and st["live_digest"] == seed_digest and not st["lock"]
                    and not st["staging"], rc=rc)

        # 8 unpacking error
        rc, out = self.deploy("-Fault", "extract_fail")
        st = self.status()
        self.record("T08", "unpacking error, live site untouched, staging cleaned", rc != 0 and "unpacking failed" in out
                    and st["live_digest"] == seed_digest and not st["lock"] and not st["staging"], rc=rc)

        # unknown server file blocks (and is not lost)
        c("sandbox_plant", rel=".user.ini", text="display_errors=0\n")
        rc, out = self.deploy()
        st = self.status()
        c("sandbox_plant", rel=".user.ini", remove=True)
        self.record("T17", "unknown server config file (.user.ini) blocks the deployment", rc != 0 and ".user.ini" in out
                    and not st["lock"], rc=rc)

        # 13a interruption before the switch; -Unlock is disabled; the manual step of §5 releases the lock
        rc, out = self.deploy("-Fault", "kill_after_upload")
        st = self.status()
        locked = bool(st["lock"])
        rc2, out2 = self.deploy()                                    # must refuse: lock held
        rcu, outu = ps("-Unlock", "-Yes")
        st1 = self.status()
        c("sandbox_release")
        st2 = self.status()
        self.record("T13a", "crash before the switch: lock kept, next run refused, -Unlock disabled (nothing changed), "
                    "manual release; staging kept, site untouched",
                    rc == 9 and locked and rc2 != 0 and "another deployment is active" in out2 and rcu != 0
                    and "disabled" in outu and st1["lock"] == st["lock"] and not st2["lock"] and st2["staging"]
                    and st2["live_digest"] == seed_digest, rc=rc, rc_second=rc2, rc_unlock=rcu)

        # 1 successful deployment (+ carry-over of verification files, drop of the upload leftover)
        c("sandbox_plant", rel=".well-known/acme-challenge/token", text="acme\n")
        c("sandbox_plant", rel="google0123456789.html", text="google-site-verification\n")
        before_digest = self.status()["live_digest"]
        rc, out = self.deploy()
        st = self.status()
        cur = st.get("current") or {}
        backups = st.get("backups") or []
        new_digest = cur.get("digest")
        # live_matches_current: the server hashed every live file and compared with the deploy record's manifest
        self.record("T01", "successful deployment: verified, switched atomically, backup of the old site kept",
                    rc == 0 and "RESULT: PUBLISHED" in out and st["live_matches_current"]
                    and "every SHA-256" in out
                    and backups and backups[0]["content"]["digest"] == before_digest
                    and "exchange in" in out and not st["lock"],
                    rc=rc, live_files=st["live_files"], backup=backups[0]["id"] if backups else None,
                    switch=[ln for ln in out.splitlines() if "[switch]" in ln][:1])
        carried = "carry: .well-known/acme-challenge/token" in out and "carry: google0123456789.html" in out
        dropped = "drop: site-ispmanager.tar.gz" in out
        self.record("T01b", "verification files carried over, upload leftover left in the backup only",
                    carried and dropped, carried=carried, dropped=dropped)

        # 11 manual rollback: without -To nothing changes (the suggestion is shown); with -To it restores
        sug = (self.status().get("rollback_suggestion") or {}).get("id")
        rc0, out0 = ps("-Rollback", "-Yes")
        unchanged = self.status()["live_digest"] == new_digest
        rc, out = ps("-Rollback", "-To", sug or "none", "-Yes")
        st = self.status()
        self.record("T11", "manual rollback needs -To (suggestion shown, nothing changed); with -To the previous "
                    "site is restored",
                    rc0 != 0 and "NOTHING CHANGED" in out0 and unchanged and rc == 0 and "RESULT: ROLLED BACK" in out
                    and st["live_digest"] != new_digest, rc=[rc0, rc], suggestion=sug)
        old_digest = self.status()["live_digest"]

        # 9/10 smoke failure -> automatic rollback
        rc, out = self.deploy("-Fault", "smoke_fail")
        st = self.status()
        self.record("T09", "smoke test failure detected after the switch", rc != 0 and "smoke tests failed" in out, rc=rc)
        self.record("T10", "automatic rollback restores and re-checks the previous version",
                    "RESULT: FAILED, previous version restored" in out and st["live_digest"] == old_digest
                    and not st["lock"] and not st["staging"], live=st["live_digest"][:12], expected=old_digest[:12])

        # server-side folder check failure -> automatic rollback
        rc, out = self.deploy("-Fault", "verify_fail")
        st = self.status()
        self.record("T10b", "server-side folder check failure -> automatic rollback",
                    rc != 0 and "previous version restored" in out and st["live_digest"] == old_digest, rc=rc)

        # 13b Ctrl+C after the switch -> local automatic rollback
        rc, out = self.deploy("-Fault", "interrupt_after_switch")
        st = self.status()
        self.record("T13b", "interruption after the switch -> automatic rollback",
                    rc != 0 and "previous version restored" in out and st["live_digest"] == old_digest
                    and not st["lock"], rc=rc)

        # 13c crash after the switch (no client any more) -> server watchdog rolls back
        rc, out = self.deploy("-Fault", "kill_after_switch")
        st_mid = self.status()
        live_new = st_mid["live_digest"] != old_digest and bool(st_mid["lock"])
        wd = self.cfg["watchdog_seconds"]
        time.sleep(wd + 20)
        st = self.status()
        j = st.get("journal") or {}
        self.record("T13c", "crash right after the switch: the server watchdog rolls back on its own",
                    rc == 9 and live_new and st["live_digest"] == old_digest and not st["lock"]
                    and j.get("phase") == "rolled_back", rc=rc, phase=j.get("phase"), waited=wd + 20)

        # 12 two deployments at once
        a = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(PS1),
                              "-Target", "sandbox", "-SkipChecks", "-Yes", "-Fault", "hold_after_prepare"],
                             cwd=L.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        time.sleep(PAUSE + 25)               # probe, begin, upload, prepare at the paced rate; then the lock is held
        for _ in range(4):
            if self.status().get("lock"):
                break
            time.sleep(10)
        rc_b, out_b = self.deploy()
        out_a = a.communicate(timeout=900)[0].decode("utf-8", "replace")
        st = self.status()
        self.record("T12", "second simultaneous deployment refused; the first completes",
                    rc_b != 0 and "another deployment is active" in out_b and a.returncode == 0
                    and "RESULT: PUBLISHED" in out_a and st["live_matches_current"], rc_first=a.returncode, rc_second=rc_b)

        # backup retention (keep 3)
        for _ in range(2):
            self.deploy()
        st = self.status()
        self.record("T18", "backups are not removed automatically (keep_backups 0)", len(st["backups"]) >= 3
                    and st["live_matches_current"], backups=[b["id"] for b in st["backups"]])

        # 14/15 decoy neighbours and backups untouched; real www/ untouched
        decoys1 = c("fingerprint")["entries"]
        same = {k: decoys0[k] == decoys1.get(k) for k in decoys0 if k != "q-stat.ru"}
        self.record("T14c/T15", "decoy neighbour sites and decoy historical backups unchanged (names, sizes, "
                    "mtimes, inodes of every entry)", all(same.values()), compared=sorted(same))

        rc, out = ps("-Status")
        self.record("T19", "-Status works", rc == 0 and "deploy record" in out, rc=rc)
        rc, out = self.deploy("-Fault", "hostkey_mismatch")
        self.record("T03b", "SSH host key mismatch stops before any change", rc != 0 and "HOST KEY MISMATCH" in out, rc=rc)

        if not keep:
            d = c("sandbox_destroy")
            self.record("T20", "sandbox removed", d.get("ok") and not d.get("exists"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", required=True, type=Path, help="old site archive named seed.tar.gz")
    ap.add_argument("--keep", action="store_true", help="keep the sandbox for inspection")
    a = ap.parse_args(argv)
    r = Runner(a.seed)
    t0, n0, stopped = time.time(), ssh_count(), None
    try:
        r.run(a.keep)
    except NetworkStop as e:
        stopped = str(e)
        print(stopped, flush=True)
    finally:
        L.WORK.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps({"time": R.now(), "seconds": round(time.time() - t0),
                                      "ssh_connections": ssh_count() - n0, "https_requests_to_site": 0,
                                      "stopped": stopped, "results": r.results},
                                     ensure_ascii=False, indent=1), encoding="utf-8")
    fails = [x for x in r.results if x["result"] != "PASS"]
    print(f"{len(r.results) - len(fails)} / {len(r.results)} scenarios passed; {ssh_count() - n0} SSH connections "
          f"in {round(time.time() - t0)} s; report {REPORT}")
    return 1 if fails or stopped else 0


if __name__ == "__main__":
    sys.exit(main())
