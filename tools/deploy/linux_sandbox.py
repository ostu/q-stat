"""Local Linux sandbox for the deployment: no hosting, no network, nothing outside a throw-away container.

    .venv\\Scripts\\python.exe -m tools.deploy.linux_sandbox --seed <old site seed.tar.gz> [--image IMG] [--keep]

A Docker container (network disabled, /var/www on tmpfs, which supports renameat2 RENAME_EXCHANGE) gets the same
layout as the hosting: /var/www/u946446/data/q-stat-deploy-sandbox with its own www/ (the old site as q-stat.ru
plus decoy neighbour sites and owner backups) and its own deploy root. The real client (tools/deploy/local.py,
in a separate process, so simulated crashes are real process exits) and the real server helper (remote.py, sent
on stdin of `python3 -I -` exactly as over SSH) run unchanged; only the transport is `docker exec` / `docker cp`
instead of ssh/scp. Target `sandbox` only. Report: dist/_deploy/linux-sandbox.json.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import local as L
from . import remote as R

IMAGE = "nikolaik/python-nodejs:python3.11-nodejs20"
REPORT = L.WORK / "linux-sandbox.json"
BASE = R.TARGETS["sandbox"]["base"]
ROOT_DIR = R.TARGETS["sandbox"]["root"]


class DockerSSH(L.SSH):
    """Same protocol as L.SSH (helper on stdin, result line), transport `docker exec` / `docker cp`."""
    container = ""

    def __init__(self, cfg: dict):
        if cfg["target"] != "sandbox":
            raise L.DeployError("the Linux sandbox transport is for the sandbox target only")
        self.cfg = cfg
        self.src = (L.HERE / "remote.py").read_bytes()

    def call(self, command: str, params: dict, timeout: int = 600, check: bool = True) -> dict:
        params = dict(params, target=self.cfg["target"])
        b64 = base64.b64encode(json.dumps(params, ensure_ascii=False).encode("utf-8")).decode("ascii")
        argv = ["docker", "exec", "-i", self.container, "python3", "-I", "-", command, b64]
        proc = subprocess.run(argv, input=self.src, capture_output=True, timeout=timeout)
        out = proc.stdout.decode("utf-8", "replace")
        if L.MARK not in out:
            raise L.DeployError(f"SSH failed ({command}): connection lost / no result "
                                f"({proc.stderr.decode('utf-8', 'replace')[-300:] or 'no output'})")
        res = json.loads(out.rsplit(L.MARK, 1)[1].strip().splitlines()[0])
        if check and not res.get("ok"):
            raise L.DeployError(f"server refused {command}: {res.get('error') or res.get('problems')}")
        return res

    def upload(self, files: list[Path], remote_dir: str, timeout: int = 900) -> None:
        for f in files:                              # streamed (docker cp cannot write into a tmpfs mount)
            dest = remote_dir.rstrip("/") + "/" + Path(f).name
            p = subprocess.run(["docker", "exec", "-i", self.container, "sh", "-c", 'test -d "$(dirname "$1")" && '
                                'cat > "$1"', "upload", dest], input=Path(f).read_bytes(), capture_output=True,
                               timeout=timeout)
            if p.returncode != 0:
                raise L.DeployError(f"upload failed: {p.stderr.decode('utf-8', 'replace')[-300:]}")


def client_main(container: str, argv: list[str]) -> int:
    DockerSSH.container = container
    L.SSH = DockerSSH
    return L.main(argv)


# ----------------------------------------------------------------------------------------------- runner

class Lab:
    def __init__(self, container: str):
        self.c = container
        self.cfg = L.load_config("sandbox")
        DockerSSH.container = container
        self.ssh = DockerSSH(self.cfg)
        self.results = []

    def sh(self, cmd: str) -> str:
        p = subprocess.run(["docker", "exec", self.c, "sh", "-c", cmd], capture_output=True, timeout=300)
        return (p.stdout + p.stderr).decode("utf-8", "replace").strip()

    def remote(self, cmd: str, **p) -> dict:
        return self.ssh.call(cmd, p, check=False)

    def client(self, *args: str) -> tuple[int, str]:
        argv = [sys.executable, "-m", "tools.deploy.linux_sandbox", "--client", self.c, "--", *args]
        p = subprocess.run(argv, cwd=L.ROOT, capture_output=True, timeout=1800)
        return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")

    def deploy(self, *extra: str) -> tuple[int, str]:
        return self.client("deploy", "--target", "sandbox", "--skip-checks", "--yes", *extra)

    def rollback(self, *extra: str) -> tuple[int, str]:
        return self.client("rollback", "--target", "sandbox", "--yes", *extra)

    def unlock(self) -> tuple[int, str]:
        return self.client("unlock", "--target", "sandbox", "--yes")

    def state_files(self, deploy: str) -> dict:
        """What must survive an interrupted publication: lock, journal phase, staging folder, backup metadata."""
        code = ("import json,os,sys; sys.path.insert(0,'/tmp'); import remote as R; t=R.TARGETS['sandbox']; "
                f"d='{deploy}'; r=t['root']; j=R.read_json(r+'/state/journal.json',{{}}) or {{}}; "
                "print(json.dumps({'lock': (R.lease(t) or {}).get('deploy'), 'phase': j.get('phase'), "
                "'journal_deploy': j.get('deploy'), 'staging_site': os.path.isdir(r+'/staging/'+d+'/site'), "
                "'archive': os.path.isfile(r+'/staging/'+d+'/site.tar.gz'), "
                "'backup_meta': sorted(os.listdir(r+'/backups/'+d)) if os.path.isdir(r+'/backups/'+d) else []}))")
        return json.loads(self.sh(f"python3 -c \"{code}\"").splitlines()[-1])

    @staticmethod
    def complete_backup(s: dict) -> str:
        """Newest complete backup with a site (metadata of interrupted publications is kept as 'pending')."""
        return next(b["id"] for b in s["backups"] if b["state"] == "complete" and b["has_site"])

    def status(self) -> dict:
        return self.remote("status", **L.probe_params(self.cfg)).get("info") or {}

    def backups_verified(self) -> dict:
        """Every complete backup verified file by file with the server's own rule (verified_backup)."""
        code = ("import json,sys; sys.path.insert(0,'/tmp'); import remote as R; t=R.TARGETS['sandbox']; out={}\n"
                "for b in R.list_backups(t):\n"
                "    if b['state'] != 'complete': out[b['id']]='pending'; continue\n"
                "    try: R.verified_backup(t, b['id']); out[b['id']]='ok'\n"
                "    except Exception as e: out[b['id']]=str(e)[:80]\n"
                "print(json.dumps(out))")
        return json.loads(self.sh(f"python3 -c \"{code}\"").splitlines()[-1])

    def ensure_live(self, digest: str) -> str:
        """Put a given version live (rollback to the backup that holds it), so that the next publication really
        replaces one version by a different one."""
        s = self.status()
        if s["live_digest"] != digest:
            b = next(b for b in s["backups"] if (b.get("content") or {}).get("digest") == digest and b["has_site"])
            rc, out = self.rollback("--to", b["id"])
            assert rc == 0 and self.status()["live_digest"] == digest, out[-800:]
        return digest

    def record(self, sid: str, name: str, ok: bool, **ev) -> None:
        self.results.append(dict(id=sid, name=name, result="PASS" if ok else "FAIL", **ev))
        print(f"{'PASS' if ok else 'FAIL'}  {sid} {name}  {json.dumps(ev, ensure_ascii=False)[:400]}", flush=True)

    # ------------------------------------------------------------------------------------- scenarios
    def run(self, seed: Path) -> None:
        r, st = self.remote, self.status
        assert r("sandbox_init")["ok"]
        self.ssh.upload([seed], BASE)
        assert r("sandbox_seed", seed_sha256=R.sha256_file(str(seed)), extra_file="site-ispmanager.tar.gz")["ok"]
        subprocess.run(["docker", "cp", str(L.HERE / "remote.py"), f"{self.c}:/tmp/remote.py"], check=True)
        decoys0 = r("fingerprint")["entries"]
        old = st()["live_digest"]
        head = L.git("rev-parse", "HEAD")
        print(f"lab ready: python {self.sh('python3 --version')}, old site {old[:12]}, HEAD {head[:7]}", flush=True)

        # L01/L02 publish from the exact commit; an untracked file in the working tree never reaches the package
        marker = L.ROOT / "web" / "qstat-lab-untracked-marker.html"
        marker.write_text("must not be published\n", encoding="utf-8")
        try:
            rc, out = self.deploy()
        finally:
            marker.unlink()
        s = st()
        cur = s.get("current") or {}
        new = s["live_digest"]
        b = (s.get("backups") or [{}])[0]
        self.record("L01", "publication: switched atomically, verified, previous version registered as backup",
                    rc == 0 and "RESULT: PUBLISHED" in out and s["live_matches_current"] and b.get("state") == "complete"
                    and (b.get("content") or {}).get("digest") == old and not s["lock"], rc=rc, backup=b.get("id"))
        mf = json.loads((L.WORK / cur.get("deploy", "x") / "manifest.json").read_text(encoding="utf-8"))
        self.record("L02", "package = git archive of the exact commit; working-tree files are not packed",
                    mf["commit"] == head and mf["source"] == f"git archive {head}" and mf["digest"] == cur.get("digest")
                    and not any("qstat-lab-untracked" in f for f in mf["files"]), commit=mf["commit"][:7])

        # L03 manual rollback: an explicit id is required; the suggestion is the previous working version
        sug = (st().get("rollback_suggestion") or {}).get("id")
        rc0, out0 = self.rollback()
        d0 = st()["live_digest"]
        rc1, out1 = self.rollback("--to", sug or "x")
        s = st()
        self.record("L03", "manual rollback: without -To nothing changes and the suggested backup is named; with -To "
                    "the previous version is restored; the version rolled away from is kept but not suggested",
                    sug == b.get("id") and rc0 != 0 and "NOTHING CHANGED" in out0 and f"-To {sug}" in out0 and d0 == new
                    and rc1 == 0 and "RESULT: ROLLED BACK" in out1 and s["live_digest"] == old
                    and (s.get("rollback_suggestion") or {}).get("id") != sug, rc=[rc0, rc1], suggestion=sug)

        # L04 no automatic removal of backups
        for _ in range(2):
            self.deploy()
        s = st()
        self.record("L04", "backups are never removed automatically (keep_backups 0)",
                    len(s["backups"]) == 3 and all(x["state"] == "complete" for x in s["backups"]),
                    backups=len(s["backups"]))

        # L05 no RENAME_EXCHANGE -> refused before any change
        before = self.ensure_live(old)
        rc, out = self.deploy("--fault", "no_exchange")
        s = st()
        self.record("L05", "without RENAME_EXCHANGE the switch is refused before the live folder changes",
                    rc != 0 and "not available" in out and "before the switch" in out and s["live_digest"] == before
                    and not s["lock"] and not s["staging"], rc=rc)

        # L06 crash right after the exchange: -Unlock is disabled, -Rollback suggests and (with -To) restores
        before = self.ensure_live(old)
        rc, out = self.deploy("--fault", "crash_after_exchange")
        s = st()
        diag = s.get("settle") or {}
        rid = diag.get("deploy")
        f0 = self.state_files(rid)
        rcu, outu = self.unlock()
        f1 = self.state_files(rid)
        s2 = st()
        rcs, outs = self.rollback()
        rcr, outr = self.rollback("--to", rid or "x")
        s3 = st()
        vb = self.backups_verified()
        self.record("L06", "crash after the exchange: result UNKNOWN, -Status sees the switch, -Unlock is disabled and "
                    "changes nothing, -Rollback suggests and (with -To) restores the verified previous version",
                    rc != 0 and "RESULT: UNKNOWN" in out and diag.get("state") == "switched" and rcu != 0
                    and "disabled" in outu and "§5" in outu and f1 == f0 and s2["live_digest"] == new
                    and rcs != 0 and f"-To {rid}" in outs and rcr == 0 and vb.get(rid) == "ok"
                    and s3["live_digest"] == before and not s3["lock"], rc=[rc, rcu, rcr], settle=diag.get("state"),
                    backup=vb.get(rid))

        # L07 crash right before the exchange: reported, nothing changed automatically; manual recovery (§5)
        before = self.ensure_live(old)
        rc, out = self.deploy("--fault", "crash_before_exchange")
        diag = st().get("settle") or {}
        rid = diag.get("deploy")
        f0 = self.state_files(rid)
        rcu, outu = self.unlock()
        wd = r("sandbox_watchdog_fire", deploy=rid)
        f1 = self.state_files(rid)
        s = st()
        rel = r("sandbox_release")
        self.record("L07", "crash before the exchange: -Status sees no switch; -Unlock disabled and the watchdog change "
                    "nothing; lock, journal, staging and backup metadata kept; live untouched",
                    rc != 0 and "RESULT: UNKNOWN" in out and diag.get("state") == "switch_failed" and rcu != 0
                    and "disabled" in outu and wd.get("result") == "nothing" and f1 == f0 and f0["lock"] == rid
                    and f0["phase"] == "switching" and f0["staging_site"] and f0["backup_meta"]
                    and s["live_digest"] == before and rel.get("released") == rid, rc=[rc, rcu], files=f1)

        # L08/L09 prepared candidate left by a crash: concurrency, watchdog race, tampered staging
        last_confirmed = (st().get("current") or {}).get("deploy")
        rc, out = self.deploy("--fault", "kill_after_prepare")
        s = st()
        held = (s.get("lock") or {}).get("deploy")
        rc_d, out_d = self.deploy()
        rc_r, out_r = self.rollback("--to", self.complete_backup(s))
        wd = r("sandbox_watchdog_fire", deploy=last_confirmed or "20000101T000000Z-0000000")
        s2 = st()
        self.record("L08", "one lock for publication and rollback: a second publication and a rollback are refused "
                    "while a run holds it; a stale watchdog changes nothing",
                    rc == 9 and held and rc_d != 0 and "another deployment is active" in out_d and rc_r != 0
                    and "holds the lock" in out_r and wd.get("result") == "nothing"
                    and (s2.get("lock") or {}).get("deploy") == held and held in s2["staging"],
                    rc=[rc, rc_d, rc_r], watchdog=wd.get("result"))
        site_index = f"{ROOT_DIR}/staging/{held}/site/index.html"
        self.sh(f"echo tampered >> {site_index}")
        f0 = self.state_files(held)
        rcu, outu = self.unlock()
        f1 = self.state_files(held)
        intact = self.sh(f"tail -n 1 {site_index}").strip() == "tampered"
        rel = r("sandbox_release")
        self.record("L09", "-Unlock is disabled: lock, journal and the (here tampered) staging folder stay untouched; "
                    "only the manual step releases the lock", rcu != 0 and "disabled" in outu and f1 == f0
                    and f0["lock"] == held and intact and rel.get("released") == held and not st()["lock"], rc=rcu)

        # L10 damaged backup is never restored
        s = st()
        before, bid = s["live_digest"], self.complete_backup(s)
        victim = f"{ROOT_DIR}/backups/{bid}/site/robots.txt"
        self.sh(f"cp {victim} /tmp/robots.keep && echo x >> {victim}")
        rc, out = self.rollback("--to", bid)
        s = st()
        self.sh(f"cp /tmp/robots.keep {victim}")
        self.record("L10", "a damaged backup is refused before the swap; live untouched",
                    rc != 0 and "damaged" in out and s["live_digest"] == before and not s["lock"], rc=rc)

        # L11 smoke failure -> automatic rollback
        before = self.ensure_live(old)
        rc, out = self.deploy("--fault", "smoke_fail")
        s = st()
        self.record("L11", "failed checks after the switch -> automatic rollback to the verified previous version",
                    rc != 0 and "previous version restored" in out and s["live_digest"] == before and not s["lock"],
                    rc=rc)

        # L16 an error reported after the exchange: the client must not claim production is unchanged
        before = self.ensure_live(old)
        rc, out = self.deploy("--fault", "error_after_exchange")
        s = st()
        diag = s.get("settle") or {}
        rid = diag.get("deploy")
        rcr, outr = self.rollback("--to", rid or "x")
        s2 = st()
        self.record("L16", "error after the exchange: RESULT: UNKNOWN (no claim that production is unchanged, no "
                    "clean-up), -Status sees the switch, -Rollback -To restores the replaced version",
                    rc != 0 and "RESULT: UNKNOWN" in out and "-Status" in out and "not changed" not in out
                    and s["live_digest"] == new and diag.get("state") == "switched" and rcr == 0
                    and s2["live_digest"] == before and not s2["lock"], rc=[rc, rcr], settle=diag.get("state"))

        # L17 the last Codex finding: an interrupted publication of a version identical to the live one. The folders
        # cannot tell whether the exchange happened -> ambiguous: nothing is changed automatically, everything is kept
        self.deploy()                                            # live = this commit's version
        same = st()["live_digest"]
        ev, ok = {}, True
        for fault in ("crash_before_exchange", "crash_after_exchange"):
            rc, out = self.deploy("--fault", fault)
            s = st()
            diag = s.get("settle") or {}
            rid = diag.get("deploy")
            f0 = self.state_files(rid)
            rcu, outu = self.unlock()
            rcr, outr = self.rollback("--to", s["backups"][-1]["id"])
            wd = r("sandbox_watchdog_fire", deploy=rid)
            _, outst = self.client("status", "--target", "sandbox")
            f1 = self.state_files(rid)
            s2 = st()
            good = (rc != 0 and "RESULT: UNKNOWN" in out and diag.get("state") == "ambiguous" and rcu != 0
                    and rcr != 0 and wd.get("result") == "nothing" and f1 == f0 and f0["lock"] == rid
                    and f0["phase"] == "switching" and f0["staging_site"] and f0["archive"]
                    and "MANIFEST.json" in f0["backup_meta"] and s2["live_digest"] == same
                    and "KEEP them" in outst and "ambiguous" in outst)
            ev[fault] = {"settle": diag.get("state"), "rc": [rc, rcu, rcr], "watchdog": wd.get("result"), "ok": good}
            ok = ok and good
            r("sandbox_release")                                 # the manual step of DEPLOYMENT.md §5
        self.record("L17", "identical old/new versions, interrupted before and after the exchange: -Status says "
                    "ambiguous; -Unlock, -Rollback and the watchdog change nothing; staging (with the previous live "
                    "folder), backup metadata, journal and lock are all kept", ok, **ev)

        # L12/L13 the server watchdog after a client crash, and after an interrupted switch
        wait = int(self.cfg["watchdog_seconds"]) + 20
        for sid, fault, name in (("L12", "kill_after_switch", "client died after the switch"),
                                 ("L13", "crash_after_exchange", "switch interrupted after the exchange")):
            before = self.ensure_live(old)
            rc, out = self.deploy("--fault", fault)
            mid = st()["live_digest"]
            time.sleep(wait)
            s = st()
            j = s.get("journal") or {}
            self.record(sid, f"{name}: the server watchdog restores the previous version on its own",
                        rc != 0 and mid != before and s["live_digest"] == before and j.get("phase") == "rolled_back"
                        and not s["lock"], rc=rc, phase=j.get("phase"), waited=wait)

        # L14 every backup still verifies; decoy neighbours and owner backups untouched
        vb = self.backups_verified()
        self.record("L14", "every complete backup verifies file by file (no previous version lost); the metadata of "
                    "interrupted publications is kept (pending)",
                    vb and all(v in ("ok", "pending") for v in vb.values()) and list(vb.values()).count("pending") == 3,
                    backups=vb)
        decoys1 = r("fingerprint")["entries"]
        same = {k: decoys0[k] == decoys1.get(k) for k in decoys0 if k != "q-stat.ru"}
        self.record("L15", "decoy neighbour sites and owner backups unchanged", all(same.values()), compared=sorted(same))


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--client"]:
        return client_main(argv[1], argv[3:] if argv[2:3] == ["--"] else argv[2:])
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", required=True, type=Path)
    ap.add_argument("--image", default=IMAGE)
    ap.add_argument("--keep", action="store_true", help="leave the container running for inspection")
    a = ap.parse_args(argv)
    name = "qstat-deploy-lab-" + os.urandom(3).hex()
    subprocess.run(["docker", "run", "-d", "--rm", "--network", "none", "--name", name,
                    "--tmpfs", "/var/www:rw,exec,size=4g", a.image, "sleep", "infinity"], check=True,
                   capture_output=True)
    lab = Lab(name)
    t0 = time.time()
    try:
        lab.sh(f"mkdir -p {R.HOME}")
        lab.run(a.seed)
    finally:
        L.WORK.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps({"time": R.now(), "seconds": round(time.time() - t0), "image": a.image,
                                      "results": lab.results}, ensure_ascii=False, indent=1), encoding="utf-8")
        if not a.keep:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    fails = [x for x in lab.results if x["result"] != "PASS"]
    print(f"{len(lab.results) - len(fails)} / {len(lab.results)} scenarios passed; report {REPORT}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
