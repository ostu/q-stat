"""hs-duels, decision H1 / S1: extract the cached VertiPaq tables from the PBIX snapshot.

Requires the third-party package pbixray (XPress9 decompression), installed outside the project
virtual environment with `pip install --target <pkgs dir> pbixray` (owner approved H1 = S1 + S2).

Usage:
    python -I -X utf8 _diagnostics/hs-duels/extract_pbix_cache.py <pkgs dir> <snapshot.pbix> <out dir>

<out dir> must be outside Git: the cache contains player nicknames. Writes one UTF-8 CSV per table
and cache_manifest.json (rows, columns, SHA-256). Prints only table names and shapes.
"""
import hashlib
import json
import os
import sys


def main(pkgs, pbix, out):
    sys.path.insert(0, os.path.abspath(pkgs))
    from pbixray import PBIXRay  # noqa: E402

    os.makedirs(out, exist_ok=True)
    model = PBIXRay(pbix)
    manifest = {"pbix": os.path.basename(pbix), "tables": {}}
    for name in sorted(model.tables):
        if name.startswith(("LocalDateTable_", "DateTableTemplate_")):
            continue
        df = model.get_table(name)
        path = os.path.join(out, name + ".csv")
        df.to_csv(path, index=False, encoding="utf-8")
        with open(path, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        manifest["tables"][name] = {"rows": int(len(df)), "columns": [str(c) for c in df.columns], "sha256": digest}
        print(f"{name}: {len(df)} rows x {len(df.columns)} cols")
    with open(os.path.join(out, "cache_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
