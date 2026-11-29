"""Physical boundary of the public content (Stage 21d, S21C-01).

The site is built from the public folders site/ and web/ only. A file system redirection inside them — an NTFS
junction, a symbolic link, any other reparse point (mount point, cloud placeholder) or a hard link to a file kept
elsewhere — would make the build read and publish a file that physically lies outside them. Such entries are
refused, and so is any path whose real (resolved) location is not inside its public root.

The check is applied to the whole of site/ and web/ before the build reads anything, and again to every single
source file just before it is read or copied (so a change between the two checks cannot slip through).
There are no exceptions to configure: a redirection inside a public folder is always an error."""
from __future__ import annotations

import os
import stat
from pathlib import Path

from . import config as C

REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


class BoundaryError(SystemExit):
    pass


def public_roots() -> list[Path]:
    """Folders the generator may read in full: the public site content and the reports, plus every folder the
    build copies from (they normally lie inside site/ and are then covered by it)."""
    cands = [C.SITE, C.WEB, C.STATIC, C.MEDIA, C.SITE / "analytics"]
    out = []
    for r in cands:
        if not any(r != o and r.is_relative_to(o) for o in cands) and r not in out:
            out.append(r)
    return out


def root_of(p: Path) -> Path:
    """The innermost public folder that contains p; a path outside every public folder is an error."""
    roots = [r for r in [C.SITE, C.WEB, C.STATIC, C.MEDIA, C.SITE / "analytics"] if p.is_relative_to(r)]
    if not roots:
        raise BoundaryError(f"source outside the public folders: {_rel(p)}")
    return max(roots, key=lambda r: len(r.parts))


def redirection(p: Path) -> str | None:
    """Kind of file system redirection at p itself (not followed), or None for an ordinary file or folder."""
    try:
        st = os.lstat(p)
    except OSError as e:
        return f"unreadable ({e.__class__.__name__})"
    if stat.S_ISLNK(st.st_mode):
        return "symbolic link"
    if getattr(os.path, "isjunction", None) and os.path.isjunction(p):
        return "NTFS junction"
    if getattr(st, "st_file_attributes", 0) & REPARSE_POINT:
        return "reparse point"
    if stat.S_ISREG(st.st_mode) and st.st_nlink > 1:
        return "hard link"
    return None


def name_problem(name: str) -> str | None:
    """Names that Windows maps onto another name (trailing dot or space), alternate data streams and 8.3 short
    names: they can make a forbidden file look harmless."""
    if name != name.rstrip(". ") and name not in (".", ".."):
        return "name ends with a dot or a space"
    if ":" in name:
        return "alternate data stream"
    if "~" in name.rstrip("~") and any(ch.isdigit() for ch in name.split("~", 1)[1][:1]):
        return "8.3 short name alias"
    return None


def _rel(p: Path) -> str:
    return p.relative_to(C.ROOT).as_posix() if p.is_relative_to(C.ROOT) else p.as_posix()


def errors(roots: list[Path] | None = None) -> list[str]:
    """Every boundary violation in the given folders (default: site/ and web/), without following any link."""
    out = []
    for root in roots or public_roots():
        if not root.exists():
            continue
        kind = redirection(root)
        if kind:
            out.append(f"public root is a {kind}: {_rel(root)}")
            continue
        real_root = root.resolve(strict=True)
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            here = Path(dirpath)
            for name in sorted(dirnames):
                p = here / name
                kind = redirection(p) or name_problem(name)
                if kind:
                    out.append(f"{kind} inside a public folder: {_rel(p)}")
                    dirnames.remove(name)               # never descend into it
                elif not p.resolve().is_relative_to(real_root):
                    out.append(f"folder resolves outside its public root: {_rel(p)}")
                    dirnames.remove(name)
            for name in sorted(filenames):
                p = here / name
                kind = redirection(p) or name_problem(name)
                if kind:
                    out.append(f"{kind} inside a public folder: {_rel(p)}")
                elif not p.resolve().is_relative_to(real_root):
                    out.append(f"file resolves outside its public root: {_rel(p)}")
    return out


def checked(p: Path, root: Path) -> Path:
    """The path itself, after checking that neither it nor any folder between it and its public root is a
    redirection and that it really lies inside the root. Called right before a source file is read or copied."""
    real_root = root.resolve(strict=True)
    if redirection(root):
        raise BoundaryError(f"public root is a {redirection(root)}: {_rel(root)}")
    cur = p
    while True:
        kind = redirection(cur) or name_problem(cur.name)
        if kind:
            raise BoundaryError(f"{kind} inside a public folder: {_rel(cur)}")
        if cur.parent == cur or cur == root or cur.parent == root:
            break
        cur = cur.parent
    if not p.resolve(strict=True).is_relative_to(real_root):
        raise BoundaryError(f"file resolves outside its public root: {_rel(p)}")
    return p


def files(folder: Path) -> list[Path]:
    """Ordinary files of a public folder, walked without following any link; a redirection is an error."""
    problems = errors([folder])
    if problems:
        raise BoundaryError("public content crosses its boundary:\n  " + "\n  ".join(problems[:20]))
    found = []
    for dirpath, _dirs, filenames in os.walk(folder, followlinks=False):
        found += [Path(dirpath) / n for n in filenames]
    return sorted(found)
