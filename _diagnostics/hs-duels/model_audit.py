"""hs-duels: structure of the historical Power BI model and report (PBIT + PBIX), stdlib only.

Usage:
    python -I -X utf8 _diagnostics/hs-duels/model_audit.py <hs-duels dir> > _diagnostics/hs-duels/model_audit.json

Output contains model metadata only. Google document IDs are truncated, and any literal
saved in a player slicer is replaced by "<player-nickname>".
"""
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _readers import joined, read_pbi_json, redact_ids  # noqa: E402

AGG = {0: "Sum", 1: "Avg", 2: "Count", 3: "Min", 4: "Max", 5: "CountNonNull", 6: "Median"}
CMP = {0: "=", 1: ">", 2: ">=", 3: "<=", 4: "<"}


def literal_values(obj):
    return re.findall(r'"Literal": \{"Value": "([^"]+)"\}', json.dumps(obj, ensure_ascii=False))


def describe_where(flt):
    out = []
    for w in (flt or {}).get("Where", []):
        cond = w.get("Condition", {})
        if "In" in cond:
            col = cond["In"]["Expressions"][0].get("Column", {}).get("Property")
            vals = [v[0]["Literal"]["Value"] for v in cond["In"]["Values"]]
            out.append({"column": col, "op": "in", "values": vals})
        elif "Comparison" in cond:
            c = cond["Comparison"]
            out.append({
                "column": c["Left"].get("Column", {}).get("Property"),
                "op": CMP.get(c["ComparisonKind"], c["ComparisonKind"]),
                "value": c["Right"].get("Literal", {}).get("Value"),
            })
        else:
            out.append({"raw": "other"})
    return out


def model_section(pbit):
    schema = read_pbi_json(pbit, "DataModelSchema")
    model = schema["model"]
    tables = []
    for t in model["tables"]:
        part = t["partitions"][0]["source"]
        expr = joined(part.get("expression"))
        auto = t["name"].startswith(("LocalDateTable_", "DateTableTemplate_"))
        entry = {
            "name": t["name"],
            "auto_date_table": auto,
            "source_kind": part.get("type"),
            "columns": [c["name"] for c in t.get("columns", []) if not c["name"].startswith("RowNumber")],
            "calculated_columns": {c["name"]: joined(c.get("expression")) for c in t.get("columns", [])
                                   if c.get("type") == "calculated"} if not auto else "auto",
            "measures": {m["name"]: joined(m["expression"]) for m in t.get("measures", [])},
        }
        if part.get("type") == "m":
            entry["web_sources"] = sorted({redact_ids(u) for u in re.findall(r'Web\.Contents\("([^"]+)"\)', expr)})
            entry["sheet"] = re.findall(r'Item="([^"]+)",Kind="Sheet"', expr)
            entry["references"] = sorted(set(re.findall(r"Source = (\w+),", expr)) |
                                         set(re.findall(r"Table\.Combine\(\{[^}]*?(\w+)\}\)", expr)))
            entry["steps"] = [a or b for a, b in re.findall(r'\n\s+(?:#"([^"]+)"|(\w+)) =', expr)]
            entry["embedded_data"] = "Binary.Decompress" in expr
        elif not auto:
            entry["dax_length"] = len(expr)
        tables.append(entry)
    rels = [{
        "from": f'{r["fromTable"]}.{r["fromColumn"]}', "to": f'{r["toTable"]}.{r["toColumn"]}',
        "bidirectional": r.get("crossFilteringBehavior") == "bothDirections",
        "active": r.get("isActive", True),
    } for r in model.get("relationships", [])]
    shared = []
    for e in model.get("expressions", []):
        ex = joined(e["expression"])
        shared.append({
            "name": e["name"],
            "web_sources": sorted({redact_ids(u) for u in re.findall(r'Web\.Contents\("([^"]+)"\)', ex)}),
            "sheet": re.findall(r'Item="([^"]+)",Kind="Sheet"', ex),
            "uses_now": "FixedLocalNow" in ex or "LocalNow" in ex,
            "type_overrides_any": re.findall(r'\{"(f\d+)", type any\}', ex),
        })
    return schema, model, tables, rels, shared


def ftable_checks(model):
    """Compare the two UNION branches of the calculated table _fTable."""
    t = next(t for t in model["tables"] if t["name"] == "_fTable")
    dax = joined(t["partitions"][0]["source"]["expression"])
    branches = dax.split("SELECTCOLUMNS(")[1:]
    result = []
    for b in branches:
        lang = re.search(r'"language",\s*"(\w+)"', b).group(1)
        cols, keys = {}, {}
        for definition in re.split(r',\s*\n\s*(?=")', b):
            m = re.match(r'\s*"(\w+)",\s*CALCULATE\(LASTNONBLANK\(([^,]+),1\)', definition)
            if not m:
                continue
            cols[m.group(1)] = m.group(2).strip()
            k = re.findall(r"fights\[(deckCode2?)\]", definition)
            keys[m.group(1)] = k[-1] if k else None
        wrong_lang = [n for n, ref in cols.items()
                      if re.search(r"\[(ru|en)", ref) and re.search(r"\[(ru|en)", ref).group(1) != lang]
        result.append({"language": lang, "columns": len(cols) + 5, "lookups": cols,
                       "perspective_key": keys, "columns_with_other_language": wrong_lang})
    all_cols = [c["name"] for c in t["columns"]]
    missing_pairs = sorted(c for c in all_cols if c.startswith("player1") and c.replace("player1", "player2") not in all_cols)
    return {"branches": result, "player1_columns_without_player2_twin": missing_pairs}


def layout_section(path):
    layout = read_pbi_json(path, "Report/Layout")
    pages = []
    saved_slicers = {}
    for s in sorted(layout["sections"], key=lambda s: s.get("ordinal", 0)):
        cfg = json.loads(s.get("config", "{}"))
        page = {
            "ordinal": s.get("ordinal"), "name": s["displayName"],
            "hidden_tooltip_page": cfg.get("visibility") == 1,
            "page_filters": [describe_where(f.get("filter")) for f in json.loads(s.get("filters", "[]"))],
            "visuals": [],
        }
        for v in sorted(s["visualContainers"], key=lambda v: (v.get("y", 0), v.get("x", 0))):
            c = json.loads(v["config"])
            sv = c.get("singleVisual", {})
            vt = sv.get("visualType", "?")
            if vt == "shape":
                continue
            props = sv.get("columnProperties", {})
            fields = []
            for it in sv.get("prototypeQuery", {}).get("Select", []):
                f = {"query_ref": it["Name"]}
                if "Aggregation" in it:
                    f["actual_aggregation"] = AGG.get(it["Aggregation"]["Function"])
                if props.get(it["Name"], {}).get("displayName"):
                    f["display_name"] = props[it["Name"]]["displayName"]
                fields.append(f)
            title = ""
            try:
                title = sv["vcObjects"]["title"][0]["properties"]["text"]["expr"]["Literal"]["Value"].strip("'")
            except (KeyError, IndexError):
                pass
            roles = {k: [p["queryRef"] for p in vv] for k, vv in sv.get("projections", {}).items()}
            entry = {"type": vt if not vt.startswith("simpleImage") else "customVisual:simpleImage",
                     "title": title, "roles": roles, "fields": fields,
                     "visual_filters": [describe_where(f.get("filter")) for f in json.loads(v.get("filters", "[]"))]}
            try:
                entry["tooltip_page"] = sv["vcObjects"]["visualTooltip"][0]["properties"]["section"]["expr"]["Literal"]["Value"]
            except (KeyError, IndexError):
                pass
            if vt == "slicer":
                field = roles.get("Values", ["?"])[0]
                sel = []
                for g in sv.get("objects", {}).get("general", []):
                    flt = g.get("properties", {}).get("filter", {}).get("filter")
                    if flt:
                        for cond in describe_where(flt):
                            sel += cond.get("values", [cond.get("value")])
                if field == "fights.player":
                    sel = ["<player-nickname>" for _ in sel]
                if sel:
                    saved_slicers.setdefault(field, {}).setdefault(json.dumps(sel, ensure_ascii=False), []).append(s["displayName"])
            page["visuals"].append(entry)
        pages.append(page)
    report_filters = [describe_where(f.get("filter")) for f in json.loads(layout.get("filters", "[]"))]
    return layout, pages, saved_slicers, report_filters


def main(src):
    pbit = os.path.join(src, "hs-duels.pbit")
    pbix = os.path.join(src, "hs-duels.pbix")
    containers = {}
    for p in (pbit, pbix):
        z = zipfile.ZipFile(p)
        containers[os.path.basename(p)] = {
            "parts": {i.filename: i.file_size for i in z.infolist()},
            "zip_timestamp_max": max("%04d-%02d-%02d %02d:%02d" % i.date_time[:5] for i in z.infolist()),
            "version": z.read("Version").decode("utf-16-le"),
            "custom_visuals": sorted({n.split("/")[2] for n in z.namelist() if n.startswith("Report/CustomVisuals/")}),
        }
    lay_t = zipfile.ZipFile(pbit).read("Report/Layout")
    lay_x = zipfile.ZipFile(pbix).read("Report/Layout")
    schema, model, tables, rels, shared = model_section(pbit)
    _, pages, saved, rfilters = layout_section(pbit)
    _, pages_x, saved_x, _ = layout_section(pbix)
    out = {
        "containers": containers,
        "layout_pbit_vs_pbix": {
            "byte_identical": lay_t == lay_x,
            "semantically_identical_pages": pages == pages_x and saved == saved_x,
        },
        "model": {
            "compatibility_level": schema.get("compatibilityLevel"),
            "culture": model.get("culture"),
            "tables_total": len(tables),
            "tables_non_auto": len([t for t in tables if not t["auto_date_table"]]),
            "relationships_total": len(rels),
            "relationships_bidirectional": sum(r["bidirectional"] for r in rels),
            "tables": tables,
            "relationships": rels,
            "shared_expressions": shared,
            "query_order": next((json.loads(a["value"]) for a in model.get("annotations", [])
                                 if a["name"] == "PBI_QueryOrder"), None),
        },
        "ftable_checks": ftable_checks(model),
        "report": {
            "report_level_filters": rfilters,
            "pages_total": len(pages),
            "pages": pages,
            "saved_slicer_selections": saved,
        },
    }
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "hs-duels")
