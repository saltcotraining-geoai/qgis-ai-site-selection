#!/usr/bin/env python3
"""Step 1 of the experiment: describe the data and fill in the three prompts.

No QGIS needed - a GeoPackage is an SQLite database, so the standard library
can read its layer list, CRS, fields and attribute values.

    python3 experiment/prepare_experiment.py            [--config config.json]

Writes
    experiment/data_inventory.json / .md     what every arm is told about the data
    experiment/runs/prompts_filled/brief.md  the shared task description
    experiment/runs/prompts_filled/arm1_code.md, arm2_reasoning.md, arm3_config.md

Fairness rule: all three arms get the SAME brief and the SAME inventory.
Only the way the AI is allowed to work differs.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from exp_common import EXPERIMENT_DIR, PROMPTS_DIR, RUNS_DIR, now_utc

from site_common import load_config, project_path

PROFILE_FIELDS = ("highway", "waterway", "amenity", "building", "natural", "place", "landuse")


def inspect_gpkg(path: Path) -> list[dict]:
    """Layers in one GeoPackage: name, geometry type, CRS, count, fields, extent, key values."""
    layers = []
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT c.table_name, c.srs_id, c.min_x, c.min_y, c.max_x, c.max_y, g.geometry_type_name, g.column_name "
            "FROM gpkg_contents c LEFT JOIN gpkg_geometry_columns g ON g.table_name = c.table_name "
            "WHERE c.data_type = 'features'"
        ).fetchall()
        for table, srs_id, x0, y0, x1, y1, gtype, gcol in rows:
            srs = con.execute(
                "SELECT organization, organization_coordsys_id, srs_name FROM gpkg_spatial_ref_sys WHERE srs_id = ?",
                (srs_id,),
            ).fetchone()
            quoted = '"' + table.replace('"', '""') + '"'
            columns = [r[1] for r in con.execute(f"PRAGMA table_info({quoted})") if r[1] != gcol]
            count = con.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
            profiles = {}
            for field in PROFILE_FIELDS:
                if field in columns:
                    col = '"' + field.replace('"', '""') + '"'
                    values = con.execute(
                        f"SELECT {col}, COUNT(*) n FROM {quoted} WHERE {col} IS NOT NULL "
                        f"GROUP BY {col} ORDER BY n DESC LIMIT 20"
                    ).fetchall()
                    profiles[field] = {str(v): n for v, n in values}
            layers.append({
                "file": path.name,
                "layer": table,
                "geometry": gtype,
                "crs": f"{srs[0]}:{srs[1]}" if srs else f"srs_id {srs_id}",
                "crs_name": srs[2] if srs else None,
                "features": count,
                "extent": [x0, y0, x1, y1],
                "fields": columns,
                "value_counts": profiles,
            })
    finally:
        con.close()
    return layers


def inventory_markdown(inv: list[dict]) -> str:
    lines = ["| File / layer | Geometry | CRS | Features | Fields |", "|---|---|---|---:|---|"]
    for layer in inv:
        fields = ", ".join(layer["fields"][:25]) + (" …" if len(layer["fields"]) > 25 else "")
        lines.append(f"| {layer['file']} / {layer['layer']} | {layer['geometry']} | {layer['crs']} | "
                     f"{layer['features']:,} | {fields} |")
    for layer in inv:
        for field, values in layer["value_counts"].items():
            top = ", ".join(f"{v} ({n})" for v, n in list(values.items())[:15])
            lines.append(f"\n`{layer['layer']}.{field}` values: {top}")
    return "\n".join(lines)


def brief_from_config(cfg: dict) -> str:
    """The shared task description - every criterion stated explicitly, in plain words."""
    c = cfg["criteria"]
    classes = ", ".join(c["main_highway_classes"])
    relation = "touching or overlapping counts" if c.get("urban_relation", "intersects") == "intersects" \
        else "the whole footprint must be inside"
    return (
        "Find existing building footprints that could host a new community facility.\n"
        "A building is suitable only if ALL of these are true:\n\n"
        f"1. Its footprint area is between {c['min_area_sqm']:g} and {c['max_area_sqm']:g} square metres.\n"
        f"2. It is within {c['school_distance_m']:g} metres of a school.\n"
        f"3. It is more than {c['highway_exclusion_m']:g} metres from a main highway "
        f"(OSM highway = {classes}).\n"
        f"4. It is more than {c['river_exclusion_m']:g} metres from a river"
        + (f" (OSM waterway = {', '.join(c['river_classes'])}).\n" if c.get("river_classes") else " (any waterway).\n") +
        f"5. It lies in the mapped urban area ({relation}).\n\n"
        "Distances are measured from the edge of the building footprint. Use metres, not degrees."
    )


def fill(template: str, values: dict) -> str:
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", value)
    return template


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare the AI-vs-GIS experiment")
    parser.add_argument("--config", help="project config JSON (default: config.json)")
    args = parser.parse_args()
    cfg = load_config(args.config)
    dataset_dir = project_path(cfg, "dataset_dir")

    inventory = []
    for key in ("buildings", "schools", "roads", "rivers", "urban"):
        path = dataset_dir / f"{cfg['layers'][key]}.gpkg"
        if not path.is_file():
            raise SystemExit(f"Missing {path}")
        inventory += inspect_gpkg(path)

    (EXPERIMENT_DIR / "data_inventory.json").write_text(
        json.dumps({"generated_utc": now_utc(), "dataset_dir": str(dataset_dir), "layers": inventory},
                   indent=2, ensure_ascii=False), encoding="utf-8")
    inv_md = inventory_markdown(inventory)
    (EXPERIMENT_DIR / "data_inventory.md").write_text("# Data inventory\n\n" + inv_md + "\n", encoding="utf-8")

    out = RUNS_DIR / "prompts_filled"
    out.mkdir(parents=True, exist_ok=True)
    brief = brief_from_config(cfg)
    (out / "brief.md").write_text(brief + "\n", encoding="utf-8")
    values = {"BRIEF": brief, "INVENTORY": inv_md, "QGIS_VERSION": "3.40 LTR"}
    for name in ("arm1_code.md", "arm2_reasoning.md", "arm3_config.md"):
        template = (PROMPTS_DIR / name).read_text(encoding="utf-8")
        (out / name).write_text(fill(template, values), encoding="utf-8")

    print("Data inventory:")
    for layer in inventory:
        print(f"  {layer['layer']:10s} {layer['geometry'] or '?':16s} {layer['crs']:10s} {layer['features']:6,d} features")
    print(f"\nFilled prompts in {out}:")
    for name in ("brief.md", "arm1_code.md", "arm2_reasoning.md", "arm3_config.md"):
        print(f"  {name}")
    print("\nNext:\n  Arm 1: give arm1_code.md to the AI, save its script, then run_arm1.py"
          "\n  Arm 2: python3 experiment/prepare_arm2_packet.py, then give arm2_reasoning.md + packet files to the AI"
          "\n  Arm 3: give arm3_config.md to the AI, save its JSON, then run_arm3.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
