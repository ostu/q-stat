"""Approved static resources of the PUBLIC builds (production, staging) — deny by default (Stage 20a/20c, S20-01).

site/release_assets.toml lists, with SHA-256, every source file the public build may copy:
  [static]                       site/static/<name>             -> assets/site/<name>
  [shared]                       web/<path> needed by every page -> <path>
  [interactive]                  web/<path> needed only when an interactive report is published (ECharts, licences)
  [reports.<id>.technical]       code and styles of one report (its own files and the shared components it loads)
  [reports.<id>.materials]       data, texts and maps of one report (own and shared) — a separate approval
A source file that is not listed is NOT copied (reported in build.json -> excluded_unapproved);
a listed file whose content changed stops the build. The local build is not affected.

Stage 20c: what a report may contain is declared by hand in site/report_dependencies.toml (explicit file lists,
no folders, no patterns). Approving a report hashes exactly the declared files of THAT report — never a whole
folder, never another report's files, never a file just because it was found. The command is a dry run unless
the owner confirms a part:

    python -m src.site.assets --status                 # what is approved / changed / unapproved
    python -m src.site.assets --approve static site.css
    python -m src.site.assets --approve shared assets/css/qstat.css
    python -m src.site.assets --approve-report coronavirus                       # dry run: diagnostics + diff
    python -m src.site.assets --approve-report coronavirus --confirm technical   # write the technical part
    python -m src.site.assets --approve-report coronavirus --confirm materials   # write the materials part
"""
from __future__ import annotations

import argparse
import hashlib
import posixpath
import re
import sys
import tomllib
from pathlib import Path

from . import config as C
from .tomlw import dumps

FILE = C.SITE / "release_assets.toml"
DEPS_FILE = C.SITE / "report_dependencies.toml"
PARTS = ("technical", "materials")
TECHNICAL_SUFFIXES = {".html", ".js", ".mjs", ".css"}
# Stage 20e (S20-01): the global sections may hold ONLY these files (exact paths). Everything else a page needs is
# approved per report from site/report_dependencies.toml; a global approval can never reach a report's files.
GLOBAL_SCOPE = {
    "shared": ("assets/css/qstat.css", "components/theme-boot.js"),
    "interactive": ("assets/vendor/echarts/echarts.min.js", "assets/vendor/echarts/LICENSE", "assets/vendor/echarts/NOTICE"),
}
SECTIONS = ("static", "shared", "interactive", "reports")
# site-wide files approved in [shared] / [interactive]; a report uses them but does not approve them
SITE_WIDE = set(GLOBAL_SCOPE["shared"])
SHARED_ROOTS = ("components/", "assets/")


class AssetError(SystemExit):
    pass


TEXT_SUFFIXES = {".css", ".js", ".mjs", ".json", ".html", ".svg", ".txt", ".xml"}


def read_norm(p: Path) -> bytes:
    """File bytes with LF line endings for text files (approval must not depend on git's autocrlf);
    binary and vendored files are taken exactly (web/assets/vendor is -text in .gitattributes)."""
    data = p.read_bytes()
    if (p.suffix.lower() in TEXT_SUFFIXES or p.name in ("LICENSE", "NOTICE")) and "vendor" not in p.parts:
        data = data.replace(bytes([13, 10]), bytes([10]))
    return data


def sha(p: Path) -> str:
    return hashlib.sha256(read_norm(p)).hexdigest()


def load() -> dict:
    d = tomllib.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    for k in ("static", "shared", "interactive", "reports"):
        d.setdefault(k, {})
    return d


def source(section: str, rel: str) -> Path:
    return (C.STATIC / rel) if section == "static" else (C.WEB / rel)


def approved_files(section: str, rel_paths, approved: dict | None = None) -> dict[str, bytes]:
    """Read the approved files of a section, verifying each hash. Missing approval or a changed hash -> AssetError."""
    approved = approved if approved is not None else load()
    table = approved[section]
    out = {}
    for rel in rel_paths:
        if rel not in table:
            raise AssetError(f"public build: {section}/{rel} is not approved in site/release_assets.toml")
        p = source(section, rel)
        if not p.is_file():
            raise AssetError(f"public build: approved file {section}/{rel} is missing")
        data = read_norm(p)
        if hashlib.sha256(data).hexdigest() != table[rel]:
            raise AssetError(f"public build: {section}/{rel} changed since approval — review and re-approve "
                             f"(python -m src.site.assets --approve {section} {rel})")
        out[rel] = data
    return out


def static_for_public(approved: dict | None = None) -> tuple[dict[str, bytes], list[str]]:
    """Approved site/static files (verified) and the list of unapproved files that were left out."""
    approved = approved if approved is not None else load()
    present = sorted(f.relative_to(C.STATIC).as_posix() for f in C.STATIC.rglob("*") if f.is_file())
    listed = [r for r in present if r in approved["static"]]
    excluded = [r for r in present if r not in approved["static"]]
    missing = [r for r in approved["static"] if r not in present]
    if missing:
        raise AssetError(f"public build: approved static file(s) missing: {missing}")
    return approved_files("static", listed, approved), excluded


# ---------------------------------------------------------------------------------------- report declarations
def declarations() -> dict:
    return tomllib.loads(DEPS_FILE.read_text(encoding="utf-8")) if DEPS_FILE.exists() else {}


def declaration(rid: str) -> tuple[dict, list[str]]:
    """The declared files of a report and the problems of the declaration (empty = valid).

    Rules: explicit file paths only (no folders, no patterns), each existing under web/; a path in exactly one
    list; own files only from web/reports/<rid>/, shared files only from components/ or assets/ (never from
    another report, never a site-wide file); technical = .html/.js/.mjs/.css, everything else is a material;
    every file present in web/reports/<rid>/ is declared (technical, materials or not_published)."""
    d = declarations().get(rid)
    if d is None:
        return {}, [f"report '{rid}' is not declared in site/report_dependencies.toml"]
    problems, seen = [], {}
    own_prefix = f"reports/{rid}/"
    for part in PARTS + ("not_published",):
        for rel in d.get(part, []):
            if rel in seen:
                problems.append(f"{rel}: listed twice ({seen[rel]}, {part})")
            seen[rel] = part
            if any(ch in rel for ch in "*?[") or rel.endswith("/") or ".." in rel.split("/") or rel.startswith("/"):
                problems.append(f"{rel}: not an explicit file path")
                continue
            if not (C.WEB / rel).is_file():
                problems.append(f"{rel}: declared but missing")
            if rel.startswith("reports/") and not rel.startswith(own_prefix):
                problems.append(f"{rel}: belongs to another report")
            elif not rel.startswith(own_prefix) and not rel.startswith(SHARED_ROOTS):
                problems.append(f"{rel}: shared files must be in components/ or assets/")
            if rel in SITE_WIDE or rel.startswith("assets/vendor/"):
                problems.append(f"{rel}: site-wide file — approved in [shared] / [interactive], not per report")
            if part == "not_published" and not rel.startswith(own_prefix):
                problems.append(f"{rel}: not_published is only for files of the report folder")
            if part in PARTS and (Path(rel).suffix.lower() in TECHNICAL_SUFFIXES) != (part == "technical"):
                problems.append(f"{rel}: declared as {part}, but its type is "
                                f"{'technical' if part == 'materials' else 'a material'}")
    present = sorted(f.relative_to(C.WEB).as_posix() for f in (C.WEB / "reports" / rid).rglob("*") if f.is_file())
    problems += [f"{rel}: in the report folder but not declared" for rel in present if rel not in seen]
    return {p: list(d.get(p, [])) for p in PARTS + ("not_published",)}, problems


ATTR = re.compile(r"""(?:src|href)\s*=\s*["']([^"'#?]+)["']""")
IMPORT = re.compile(r"""(?:\bimport\s+(?:[^'";]*?\bfrom\s*)?|\bexport\s+[^'";]*?\bfrom\s*|\bimport\s*\(\s*)['"](\.{1,2}/[^'"]+)['"]""")
BARE_DATA = re.compile(r"""['"`]([\w-]+\.json)['"`]""")
FETCHED = re.compile(r"""['"`]((?:\.{1,2}/)[^'"`\s$]+?\.(?:json|geojson|css|svg|png|jpe?g|webp|txt))['"`]""")


def references(rid: str) -> tuple[set[str], list[str]]:
    """Diagnostic only: files the report page references statically (HTML src/href, JS imports, literal fetch
    paths — the latter relative to the page). Dynamic paths (templates) are not resolved; the declaration stays
    the source of truth and this list is never used to approve anything."""
    page = C.WEB / "reports" / rid
    seen, todo, notes = set(), [page / "index.html"], []
    web = C.WEB.resolve()
    while todo:
        f = todo.pop().resolve()
        if f in seen:
            continue
        seen.add(f)
        if not f.is_file():
            notes.append(f"referenced but missing: {f.relative_to(web).as_posix() if f.is_relative_to(web) else f.name}")
            continue
        t = f.read_text(encoding="utf-8", errors="replace")
        if f.suffix == ".html":
            todo += [f.parent / x for x in ATTR.findall(t) if not re.match(r"[a-z]+:|/", x)]
        elif f.suffix in (".js", ".mjs"):
            todo += [f.parent / x for x in IMPORT.findall(t)]
            todo += [page / x for x in FETCHED.findall(t)]
            for name in BARE_DATA.findall(t):   # 'meta.json' joined to a './data/' base in code
                todo += [c for c in (page / "data" / name, page / name) if c.is_file()][:1]
            if "${" in t and re.search(r"(?:fetch|json)\s*\(\s*`", t):
                notes.append(f"dynamic path in {f.relative_to(web).as_posix()} — check the declaration by hand")
    files = {p.relative_to(web).as_posix() for p in seen if p.is_file() and p.is_relative_to(web)}
    return files, notes


# ------------------------------------------------------------------ one permission check (Stage 20e, S20-01)
def path_problem(rel) -> str | None:
    """None for a canonical relative path; otherwise why it is refused (no normalisation is ever applied: a path
    that is not already canonical is rejected, so '..', './', '//', '\\', absolute or drive paths cannot reach a
    file by another spelling)."""
    if not isinstance(rel, str) or not rel or rel != rel.strip() or any(ord(ch) < 32 for ch in rel):
        return "empty, padded or control-character path"
    if "\\" in rel or rel.startswith("/") or ":" in rel or "//" in rel or rel.endswith("/"):
        return "not a canonical relative path"
    if rel != posixpath.normpath(rel) or any(part in (".", "..", "") for part in rel.split("/")):
        return "not a canonical relative path"
    return None


def permission_errors(approved: dict | None = None, decls: dict | None = None) -> list[str]:
    """Every conflict between the approvals (site/release_assets.toml) and the declarations
    (site/report_dependencies.toml), whatever command wrote them. Rules, in order of precedence:
      1. an explicit prohibition (not_published of any report) wins over every approval — global or per report;
         paths are compared exactly and case-insensitively (Windows file systems), never normalised;
      2. the global sections are closed lists: [shared] and [interactive] only the files of GLOBAL_SCOPE,
         [static] only canonical files inside site/static; a global approval never covers a report file;
      3. a per-report approval holds only that report's declared files, in the declared part; a technical
         approval never covers a file declared as a material (by any report) — materials need their own approval;
      4. unknown sections, parts or reports are refused (deny by default).
    Empty list = consistent. Used by every approval command, by the public build before anything is generated,
    and by check-site."""
    approved = approved if approved is not None else load()
    decls = decls if decls is not None else declarations()
    errors = []
    deny, material_of, technical_of = {}, {}, {}
    for rid, d in decls.items():
        for rel in d.get("not_published", []):
            deny.setdefault(str(rel).casefold(), []).append(f"not_published of report '{rid}'")
        for rel in d.get("materials", []):
            material_of.setdefault(str(rel).casefold(), []).append(rid)
        for rel in d.get("technical", []):
            technical_of.setdefault(str(rel).casefold(), []).append(rid)
    for key in material_of.keys() & technical_of.keys():
        errors.append(f"{key}: declared as technical ({technical_of[key]}) and as a material ({material_of[key]})")
    for key in (material_of.keys() | technical_of.keys()) & deny.keys():
        errors.append(f"{key}: declared publishable and {deny[key][0]} — the explicit prohibition wins")

    def check_entry(where: str, rel, allowed_part: str | None = None, rid: str | None = None):
        why = path_problem(rel)
        if why:
            errors.append(f"{rel!r}: {why} ({where})")
            return
        key = rel.casefold()
        if key in deny:
            errors.append(f"{rel}: approved in {where} but {deny[key][0]} — the explicit prohibition wins; "
                          f"remove it from site/release_assets.toml")
        if where.startswith("[shared]") or where.startswith("[interactive]"):
            section = where[1:].split("]")[0]
            if rel not in GLOBAL_SCOPE[section]:
                errors.append(f"{rel}: outside the closed list of {where} (allowed: {', '.join(GLOBAL_SCOPE[section])})")
            if key in material_of:
                errors.append(f"{rel}: a global approval cannot cover a material of report(s) {material_of[key]}")
        if rid is not None:
            if rel.startswith("reports/") and not rel.startswith(f"reports/{rid}/"):
                errors.append(f"{rel}: approved for report '{rid}' but belongs to another report")
            if allowed_part == "technical" and key in material_of:
                errors.append(f"{rel}: technical approval of report '{rid}' cannot cover a material of {material_of[key]}")
            if allowed_part == "materials" and key in technical_of:
                errors.append(f"{rel}: material approval of report '{rid}' for a technical file of {technical_of[key]}")
            declared = {str(x) for x in decls.get(rid, {}).get(allowed_part, [])}
            if rel not in declared:
                errors.append(f"{rel}: approved in [reports.{rid}.{allowed_part}] but not declared there")

    for section in approved:
        if section not in SECTIONS:
            errors.append(f"[{section}]: unknown section in site/release_assets.toml (deny by default)")
    for rel in approved.get("static", {}):
        why = path_problem(rel)
        if why:
            errors.append(f"{rel!r}: {why} ([static])")
        elif not (C.STATIC / rel).resolve().is_relative_to(C.STATIC.resolve()):
            errors.append(f"{rel}: outside site/static ([static])")
    for section in ("shared", "interactive"):
        for rel in approved.get(section, {}):
            check_entry(f"[{section}]", rel)
    for rid, table in approved.get("reports", {}).items():
        if rid not in C.REPORT_IDS:
            errors.append(f"[reports.{rid}]: unknown report (deny by default)")
            continue
        for part, entries in (table or {}).items():
            if part not in PARTS or not isinstance(entries, dict):
                errors.append(f"[reports.{rid}.{part}]: unknown part (deny by default)")
                continue
            for rel in entries:
                check_entry(f"[reports.{rid}.{part}]", rel, part, rid)
    return errors


def ensure_permissions(approved: dict | None = None, context: str = "public build") -> None:
    errs = permission_errors(approved)
    if errs:
        raise AssetError(f"{context}: {len(errs)} permission conflict(s), nothing written: " + "; ".join(errs[:10]))


def report_files(rid: str, approved: dict | None = None) -> dict[str, bytes]:
    """The approved files of one interactive report (web-relative path -> bytes), verified against its declaration:
    both parts approved, approved set == declared set, every hash unchanged, no undeclared file in its folder."""
    approved = approved if approved is not None else load()
    table = approved["reports"].get(rid) or {}
    if not table:
        raise AssetError(f"public build: interactive report '{rid}' has mode=full but no approved file list "
                         f"(python -m src.site.assets --approve-report {rid})")
    decl, problems = declaration(rid)
    known = {rel for part in PARTS + ("not_published",) for rel in decl.get(part, [])}
    for f in sorted((C.WEB / "reports" / rid).rglob("*")):   # a new file in the report folder is never published silently
        rel = f.relative_to(C.WEB).as_posix()
        if f.is_file() and rel not in known:
            raise AssetError(f"public build: unapproved file in report '{rid}': {rel} (not declared)")
    if problems:
        raise AssetError(f"public build: report '{rid}': " + "; ".join(problems[:10]))
    out = {}
    for part in PARTS:
        got = table.get(part)
        if not isinstance(got, dict):
            raise AssetError(f"public build: report '{rid}': the {part} part is not approved "
                             f"(python -m src.site.assets --approve-report {rid} --confirm {part})")
        declared = set(decl[part])
        if set(got) != declared:
            raise AssetError(f"public build: report '{rid}' {part}: approval differs from the declaration "
                             f"(approved only: {sorted(set(got) - declared)}, declared only: {sorted(declared - set(got))})")
        for rel, h in got.items():
            p = C.WEB / rel
            if not p.is_file() or sha(p) != h:
                raise AssetError(f"public build: approved file of report '{rid}' missing or changed: {rel}")
            out[rel] = read_norm(p)
    return out


def approved_report_paths(approved: dict) -> dict[str, set[str]]:
    """{report id: approved web-relative paths} (both parts)."""
    return {rid: {rel for part in PARTS for rel in (t.get(part) or {})} for rid, t in approved["reports"].items()}


def proposal(rid: str, approved: dict | None = None) -> dict:
    """What --approve-report would change for one report: diagnostics and, per part, the per-file difference."""
    approved = approved if approved is not None else load()
    decl, problems = declaration(rid)
    refs, notes = references(rid) if (C.WEB / "reports" / rid / "index.html").is_file() else (set(), [])
    declared_all = {rel for part in PARTS for rel in decl.get(part, [])}
    base = SITE_WIDE | {r for r in refs if r.startswith("assets/vendor/")}
    diag = {
        "declaration_problems": problems,
        "referenced_not_declared": sorted(r for r in refs if r not in declared_all and r not in base
                                          and r not in decl.get("not_published", [])),
        "declared_not_referenced": sorted(r for r in declared_all if r not in refs),
        "notes": notes,
    }
    current = approved["reports"].get(rid) or {}
    diff = {}
    for part in PARTS:
        old = current.get(part) or {}
        new = {rel: sha(C.WEB / rel) for rel in decl.get(part, []) if (C.WEB / rel).is_file()}
        diff[part] = {
            "add": sorted(r for r in new if r not in old),
            "change": sorted(r for r in new if r in old and old[r] != new[r]),
            "remove": sorted(r for r in old if r not in new),
            "unchanged": sorted(r for r in new if r in old and old[r] == new[r]),
            "new_table": new,
        }
    return {"report": rid, "diagnostics": diag, "diff": diff}


def _print_proposal(pr: dict, confirm: list[str]) -> None:
    rid, dg = pr["report"], pr["diagnostics"]
    print(f"report {rid}: proposed change of site/release_assets.toml [reports.{rid}.*]")
    for part in PARTS:
        d = pr["diff"][part]
        print(f"  {part}: +{len(d['add'])} ~{len(d['change'])} -{len(d['remove'])} ={len(d['unchanged'])}"
              + ("   <- will be written" if part in confirm else ""))
        for k, sign in (("add", "+"), ("change", "~"), ("remove", "-")):
            for rel in d[k]:
                print(f"    {sign} {rel}  {d['new_table'].get(rel, '')[:16]}")
    for key, title in (("declaration_problems", "declaration problems (approval refused)"),
                       ("referenced_not_declared", "referenced by the page but not declared (not approved; declare after review)"),
                       ("declared_not_referenced", "declared but no static reference found (check by hand)"),
                       ("notes", "notes")):
        if dg[key]:
            print(f"  {title}:")
            for x in dg[key]:
                print(f"    {x}")
    if not confirm:
        print("  dry run — nothing written. Confirm a part: --confirm technical | --confirm materials")


def _write(d: dict):
    head = FILE.read_text(encoding="utf-8").split("\n[", 1)[0] if FILE.exists() else ""
    body = dumps({k: d[k] for k in ("static", "shared", "interactive") if k in d} | {"reports": d.get("reports", {})})
    FILE.write_text((head.rstrip() + "\n\n" if head.strip().startswith("#") else "") + body, encoding="utf-8", newline="\n")


def approve_report(rid: str, confirm: list[str], approved: dict | None = None) -> dict:
    """Dry run (confirm=[]) or write the confirmed parts. Refused while the declaration has problems or the page
    references a file that is not declared. Only [reports.<rid>] changes; other reports are untouched."""
    d = approved if approved is not None else load()
    pr = proposal(rid, d)
    bad = pr["diagnostics"]["declaration_problems"] + [f"{r}: referenced but not declared"
                                                       for r in pr["diagnostics"]["referenced_not_declared"]]
    if confirm and bad:
        raise AssetError(f"approval of report '{rid}' refused: " + "; ".join(bad[:10]))
    if confirm:
        entry = dict(d["reports"].get(rid) or {})
        for part in confirm:
            entry[part] = pr["diff"][part]["new_table"]
        candidate = {**d, "reports": {**d["reports"], rid: entry}}
        ensure_permissions(candidate, f"approval of report '{rid}' refused")   # same rules as the build (S20-01)
        d["reports"][rid] = entry
        _write(d)
    return pr


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--approve", nargs=2, metavar=("SECTION", "PATH"))
    ap.add_argument("--approve-report", metavar="REPORT_ID")
    ap.add_argument("--confirm", action="append", choices=PARTS, default=[],
                    help="with --approve-report: write this part (repeat for both); without it the command is a dry run")
    a = ap.parse_args(argv)
    d = load()
    if a.approve:
        section, rel = a.approve
        if section not in ("static", "shared", "interactive"):
            raise SystemExit("section: static | shared | interactive (reports: --approve-report)")
        why = path_problem(rel)
        if why:
            raise AssetError(f"approval of {section}/{rel!r} refused: {why}")
        if not source(section, rel).is_file():
            raise SystemExit(f"no such file: {section}/{rel}")
        candidate = {**d, section: {**d[section], rel: sha(source(section, rel))}}
        ensure_permissions(candidate, f"approval of {section}/{rel} refused")   # same rules as the build (S20-01)
        d[section][rel] = candidate[section][rel]
        _write(d)
        print(f"approved {section}/{rel}")
    elif a.approve_report:
        rid = a.approve_report
        if rid not in C.REPORT_IDS:
            raise SystemExit(f"unknown report {rid!r} (CS2 is checked by its pin, src/site/cs2.py)")
        confirm = sorted(set(a.confirm), key=PARTS.index)
        pr = approve_report(rid, confirm, d)
        _print_proposal(pr, confirm)
        if confirm:
            print(f"approved report {rid}: " + ", ".join(f"{p} ({len(pr['diff'][p]['new_table'])} files)" for p in confirm))
    else:
        if a.confirm:
            raise SystemExit("--confirm needs --approve-report")
        for section in ("static", "shared", "interactive"):
            for rel, h in sorted(d[section].items()):
                p = source(section, rel)
                state = "ok" if p.is_file() and sha(p) == h else ("missing" if not p.is_file() else "CHANGED")
                print(f"{section:12} {state:8} {rel}")
        _, excluded = (lambda: static_for_public(d))() if all(
            source("static", r).is_file() for r in d["static"]) else ({}, [])
        for rel in excluded:
            print(f"{'static':12} {'UNAPPROVED':8} {rel}")
        for err in permission_errors(d):
            print(f"{'CONFLICT':12} {err}")
        for rid in C.REPORT_IDS:
            t = d["reports"].get(rid) or {}
            _, problems = declaration(rid)
            parts = ", ".join(f"{p} {len(t[p])}" for p in PARTS if isinstance(t.get(p), dict)) or "not approved"
            print(f"{'report':12} {rid:12} {parts}" + (f"; declaration: {len(problems)} problem(s)" if problems else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
