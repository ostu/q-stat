"""waste / wasteRussia: structure of the historical Power BI model and report (PBIT + PBIX), stdlib only.

Usage:
    python -I -X utf8 _diagnostics/wasteRussia/model_audit.py wasteRussia WasteRussia > _diagnostics/wasteRussia/model_audit.json

Output: containers, tables/columns, Power Query steps, DAX measures, relationships, pages and visuals.
SECURITY: the Mapbox visual stores an access token in Report/Layout. Every property whose name contains «token»
and every string that looks like a Mapbox token (pk./sk. + JWT-like body) is replaced by «<redacted>»;
the value is never printed. The output only reports that such a property exists.
"""
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _readers import joined, read_pbi_json  # noqa: E402

TOKEN_RE = re.compile(r"\b[ps]k\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}")
AGG = {0: "Sum", 1: "Avg", 2: "Count", 3: "Min", 4: "Max", 5: "CountNonNull", 6: "Median"}


def scrub(obj, found):
    """deep copy with token-like values removed"""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if "token" in k.lower():
                found.append(k)
                out[k] = "<redacted>"
            else:
                out[k] = scrub(v, found)
        return out
    if isinstance(obj, list):
        return [scrub(v, found) for v in obj]
    if isinstance(obj, str):
        if TOKEN_RE.search(obj):
            found.append("string")
            return TOKEN_RE.sub("<redacted>", obj)
        if obj.startswith(("{", "[")):
            try:
                return json.dumps(scrub(json.loads(obj), found), ensure_ascii=False)
            except ValueError:
                return obj
    return obj


def model(pbit):
    m = read_pbi_json(pbit, "DataModelSchema")["model"]
    tables = []
    for t in m["tables"]:
        if t["name"].startswith(("LocalDateTable_", "DateTableTemplate_")):
            continue
        src = t["partitions"][0]["source"]
        expr = joined(src.get("expression"))
        tables.append({
            "name": t["name"], "source_kind": src.get("type"),
            "columns": [c["name"] for c in t.get("columns", []) if not c["name"].startswith("RowNumber")],
            "measures": {x["name"]: joined(x["expression"]) for x in t.get("measures", [])},
            "files": sorted(set(re.findall(r'File\.Contents\("([^"]+)"\)', expr))),
            "steps": [a or b for a, b in re.findall(r'\n\s+(?:#"([^"]+)"|(\w+)) =', expr)],
            "expression": expr,
        })
    shared = [{"name": e["name"], "files": re.findall(r'File\.Contents\("([^"]+)"\)', joined(e["expression"])),
               "skip_rows": re.findall(r"Table\.Skip\(\w+,(\d+)\)", joined(e["expression"])),
               "region": re.findall(r'"Region", each "([^"]+)"', joined(e["expression"])),
               "candidates": re.findall(r'"(\d\.[А-ЯЁ][^"]+)", Int64', joined(e["expression"]))}
              for e in m.get("expressions", [])]
    rels = [{"from": f'{r["fromTable"]}.{r["fromColumn"]}', "to": f'{r["toTable"]}.{r["toColumn"]}',
             "both": r.get("crossFilteringBehavior") == "bothDirections", "active": r.get("isActive", True)}
            for r in m.get("relationships", [])]
    auto_dates = sum(1 for t in m["tables"] if t["name"].startswith("LocalDateTable_"))
    return {"culture": m.get("culture"), "tables": tables, "shared_expressions": shared, "relationships": rels,
            "auto_date_tables": auto_dates}


def layout(path):
    found = []
    lay = scrub(read_pbi_json(path, "Report/Layout"), found)
    pages = []
    for s in sorted(lay["sections"], key=lambda s: s.get("ordinal", 0)):
        page = {"ordinal": s.get("ordinal"), "name": s["displayName"], "visuals": []}
        for v in sorted(s["visualContainers"], key=lambda v: (v.get("y", 0), v.get("x", 0))):
            c = json.loads(v["config"]) if isinstance(v["config"], str) else v["config"]
            sv = c.get("singleVisual", {})
            vt = sv.get("visualType", "?")
            if vt in ("shape", "basicShape"):
                continue
            fields = []
            for it in sv.get("prototypeQuery", {}).get("Select", []):
                f = {"ref": it["Name"]}
                if "Aggregation" in it:
                    f["agg"] = AGG.get(it["Aggregation"]["Function"])
                fields.append(f)
            title = ""
            try:
                title = sv["vcObjects"]["title"][0]["properties"]["text"]["expr"]["Literal"]["Value"].strip("'")
            except (KeyError, IndexError, TypeError):
                pass
            text = ""
            if vt == "textbox":
                try:
                    paras = sv["objects"]["general"][0]["properties"]["paragraphs"]
                    text = " ".join(r.get("value", "") for p in paras for r in p.get("textRuns", []))
                except (KeyError, IndexError, TypeError):
                    pass
            roles = {k: [p["queryRef"] for p in vv] for k, vv in sv.get("projections", {}).items()}
            page["visuals"].append({"type": vt, "title": title, "roles": roles, "fields": fields, "text": text[:400],
                                    "size": [round(v.get("width", 0)), round(v.get("height", 0))]})
        pages.append(page)
    return pages, sorted(set(found))


def main(src, name):
    pbit, pbix = os.path.join(src, name + ".pbit"), os.path.join(src, name + ".pbix")
    containers = {}
    for p in (pbit, pbix):
        z = zipfile.ZipFile(p)
        containers[os.path.basename(p)] = {
            "parts": {i.filename: i.file_size for i in z.infolist()},
            "zip_timestamp_max": max("%04d-%02d-%02d %02d:%02d" % i.date_time[:5] for i in z.infolist()),
            "version": z.read("Version").decode("utf-16-le"),
            "custom_visuals": sorted({n.split("/")[2] for n in z.namelist() if n.startswith("Report/CustomVisuals/")}),
            "has_datamodel_cache": "DataModel" in z.namelist(),
        }
    pages_t, tok_t = layout(pbit)
    pages_x, tok_x = layout(pbix)
    out = {"containers": containers, "model": model(pbit), "pages": pages_t,
           "layout_pbit_equals_pbix": pages_t == pages_x,
           "secrets": {"token_properties_redacted_pbit": tok_t, "token_properties_redacted_pbix": tok_x,
                       "note": "values not extracted; see SECURITY_AUDIT SEC-2"}}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    # SEC-7: user-profile paths in M code are masked (JSON escapes backslashes as \\)
    text = re.sub(r"[A-Za-z]:(?:\\\\|\\)Users(?:\\\\|\\)[^\\\"]+", "<профиль пользователя>", text)
    # published Google Sheets / Power BI ids are not reproduced in full (same convention as COMMON_DATA_AUDIT)
    text = re.sub(r"(spreadsheets/d/(?:e/)?)([A-Za-z0-9_\-]{12})[A-Za-z0-9_\-]+", r"\1\2…", text)
    text = re.sub(r"(powerbi\.com/view\?r=)[A-Za-z0-9_\-=%]+", r"\1…", text)
    sys.stdout.write(text)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
