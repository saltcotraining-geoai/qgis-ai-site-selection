#!/usr/bin/env python3
"""Arm 2 - build the data packet the AI reasons over (no GIS software on the AI side).

    python3 experiment/prepare_arm2_packet.py        (run Phase 2 first)

Writes experiment/runs/arm2_packet/:
    buildings_candidates.geojson   footprints in the packet scope, OSM attributes only
    schools.geojson, roads.geojson, rivers.geojson, urban.geojson
    packet_info.json               scope, sizes, approximate token counts

Scope (documented, so the comparison stays fair): 4,708 footprints do not fit in
an AI chat, so the packet holds only buildings whose planar footprint area is
between 0.5 x min_area and 1.5 x max_area (400-1,800 m2 by default). The AI still
has to work out the 800-1,200 m2 rule itself: no computed values are included.
Every Boolean result lies inside this scope by construction.

Size (so the AI can read the WHOLE packet, not just search fragments of it):
  --clip-m 1500      reference layers are clipped to the candidates' bounding box
                     + 1.5 km. The largest distance rule is 1,000 m, so nothing
                     farther away can change any answer.
  --tolerance-m 5    reference layers simplified at 5 m (rules are 100-1,000 m)
  --precision 5      coordinates rounded to 5 decimals (about 1 m)
  --class-filter on  roads and rivers are first filtered on their ATTRIBUTE table
                     (main_highway_classes, river_classes), the same filter as Phase 2;
                     off keeps every feature
All four are recorded in packet_info.json; building footprints are not simplified.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from exp_common import PROJECT_DIR, RUNS_DIR, now_utc

from site_common import load_config, project_path

KEEP = {
    "buildings": ["osm_id", "building", "name", "building:levels", "amenity"],
    "schools": ["osm_id", "name", "amenity"],
    "roads": ["osm_id", "highway", "name"],
    "rivers": ["osm_id", "waterway", "name"],
    "urban": ["ERF_NO", "MIN_REGION", "MAJ_REGION", "name"],
}


def slim(fc: dict, keep: list[str]) -> dict:
    """Keep only a few attributes so the packet stays small and leaks no computed values."""
    features = []
    for f in fc.get("features", []):
        props = f.get("properties") or {}
        features.append({"type": "Feature", "geometry": f.get("geometry"),
                         "properties": {k: props.get(k) for k in keep if k in props}})
    return {"type": "FeatureCollection", "features": features}


def main() -> int:
    parser = argparse.ArgumentParser(description="Arm 2: build the AI reasoning packet")
    parser.add_argument("--config", help="project config (default: config.json)")
    parser.add_argument("--scope-low", type=float, help="smallest area in the packet (default 0.5 x min_area)")
    parser.add_argument("--scope-high", type=float, help="largest area in the packet (default 1.5 x max_area)")
    parser.add_argument("--clip-m", type=float, default=1500.0,
                        help="clip reference layers to the candidates' extent + this many metres (0 = no clip)")
    parser.add_argument("--tolerance-m", type=float, default=5.0,
                        help="simplify reference layers by this many metres (0 = no simplification)")
    parser.add_argument("--precision", type=int, default=5, help="decimals in packet coordinates (5 = ~1 m)")
    parser.add_argument("--urban-margin-m", type=float, default=50.0,
                        help="clip the urban layer to the candidate footprints + this margin (0 = off). "
                             "Lossless for the urban rule: it only asks whether a footprint touches/lies inside it")
    parser.add_argument("--class-filter", choices=("on", "off"), default="on",
                        help="on = filter roads/rivers by their ATTRIBUTE classes first (main_highway_classes, "
                             "river_classes), like Phase 2 (default, much smaller); off = every feature")
    args = parser.parse_args()
    cfg = load_config(args.config)
    crit = cfg["criteria"]
    low = args.scope_low if args.scope_low is not None else 0.5 * float(crit["min_area_sqm"])
    high = args.scope_high if args.scope_high is not None else 1.5 * float(crit["max_area_sqm"])

    all_buildings = Path(cfg["_config_dir"]) / "all_buildings_evaluated.geojson"
    if not all_buildings.is_file():
        raise SystemExit("all_buildings_evaluated.geojson not found - run phase2_site_selection.py first.")
    out = RUNS_DIR / "arm2_packet"
    out.mkdir(parents=True, exist_ok=True)

    buildings = json.loads(all_buildings.read_text(encoding="utf-8"))
    in_scope = [f for f in buildings["features"]
                if low <= float((f.get("properties") or {}).get("area_sqm") or 0) <= high]
    packet = {"buildings_candidates.geojson": slim({"features": in_scope}, KEEP["buildings"])}

    # Bounding box of the candidate buildings, widened by clip_m (degrees, lon scaled by latitude).
    xs, ys = [], []

    def walk(coords):
        if coords and isinstance(coords[0], (int, float)):
            xs.append(coords[0]); ys.append(coords[1])
        else:
            for c in coords or []:
                walk(c)

    for f in in_scope:
        walk((f.get("geometry") or {}).get("coordinates"))
    extent = None
    if xs and args.clip_m > 0:
        dlat = args.clip_m / 111320.0
        dlon = args.clip_m / (111320.0 * max(0.1, math.cos(math.radians((min(ys) + max(ys)) / 2))))
        extent = [min(xs) - dlon, max(xs) + dlon, min(ys) - dlat, max(ys) + dlat]

    # The reference layers come straight from the dataset, exported to EPSG:4326 by QGIS.
    import qgis_common
    from qgis_common import (ConsoleFeedback, init_qgis, load_vector, output_layer, run_alg, save_vector,
                             shutdown_qgis, simplify_layer, wgs84)  # needs QGIS

    def export_reference_layers() -> dict:
        from phase2_site_selection import main_highways_layer, river_layer  # same attribute filters as Phase 2
        exported = {}
        dataset_dir = project_path(cfg, "dataset_dir")
        for key in ("schools", "roads", "rivers", "urban"):
            layer = load_vector(dataset_dir, cfg["layers"][key])
            feedback = ConsoleFeedback()
            if args.class_filter == "on" and key in ("roads", "rivers"):
                # Attribute-table filter FIRST (Extract by Expression), exactly as Phase 2 does:
                # only these classes are used by any rule, so the rest never enters the packet.
                layer = main_highways_layer(layer, cfg, feedback) if key == "roads" else river_layer(layer, cfg, feedback)
            # Fix + simplify (Vector > Geometry Tools > Simplify), then clip to the study extent
            # (Vector > Research Tools > Extract/Clip by Extent).
            if key == "urban" and args.urban_margin_m > 0 and in_scope:
                # Rule 5 is topological (touches / inside), so only the urban area right around the
                # candidate footprints matters. Clip it there BEFORE simplifying: the edges near the
                # buildings stay exact and the file shrinks from ~24k tokens to a few thousand.
                # GUI: Buffer the candidates (margin, dissolve) -> Clip urban with that buffer.
                cand_path = out / "_candidates_tmp.geojson"
                cand_path.write_text(json.dumps({"type": "FeatureCollection", "features": in_scope}), encoding="utf-8")
                cand = QgsVectorLayer(str(cand_path), "candidates", "ogr")
                cand = output_layer(run_alg("native:reprojectlayer",
                                            {"INPUT": cand, "TARGET_CRS": layer.crs(), "OUTPUT": "TEMPORARY_OUTPUT"},
                                            "Reproject candidates to the urban CRS", feedback), "OUTPUT", "cand_m")
                zone = output_layer(run_alg("native:buffer",
                                            {"INPUT": cand, "DISTANCE": args.urban_margin_m, "SEGMENTS": 8,
                                             "DISSOLVE": True, "OUTPUT": "TEMPORARY_OUTPUT"},
                                            f"Candidates + {args.urban_margin_m:g} m", feedback), "OUTPUT", "cand_zone")
                before_v = sum(f.geometry().constGet().nCoordinates() for f in layer.getFeatures() if f.hasGeometry())
                layer = output_layer(run_alg("native:clip", {"INPUT": layer, "OVERLAY": zone, "OUTPUT": "TEMPORARY_OUTPUT"},
                                             "Clip urban to the candidates' surroundings", feedback), "OUTPUT", "urban_near")
                after_v = sum(f.geometry().constGet().nCoordinates() for f in layer.getFeatures() if f.hasGeometry())
                print(f"      urban vertices {before_v:,} -> {after_v:,} near the candidates")
                del cand, zone
                cand_path.unlink(missing_ok=True)
            # Topological layer: do not simplify the (already small) clipped urban edges.
            tol = None if (key == "urban" and args.urban_margin_m > 0) else (args.tolerance_m or None)
            layer = simplify_layer(layer, tol, key, feedback, fix_first=True)
            if layer.crs() != wgs84():  # prepared (Phase 0) data is in the metric CRS; the packet is lon/lat
                layer = output_layer(
                    run_alg("native:reprojectlayer", {"INPUT": layer, "TARGET_CRS": wgs84(), "OUTPUT": "TEMPORARY_OUTPUT"},
                            f"Reproject {key} to EPSG:4326 for the packet", feedback),
                    "OUTPUT", f"{key}_wgs84")
            if extent:
                before = layer.featureCount()
                # A real rectangle object, not a "xmin,xmax,ymin,ymax [EPSG:4326]" string:
                # Processing first tries a string as a FILE name, which printed GDAL
                # "could not be found" errors (harmless, but confusing in the log).
                rect = QgsReferencedRectangle(QgsRectangle(extent[0], extent[2], extent[1], extent[3]), wgs84())
                layer = output_layer(
                    run_alg("native:extractbyextent",
                            {"INPUT": layer, "CLIP": True, "OUTPUT": "TEMPORARY_OUTPUT", "EXTENT": rect},
                            f"Clip {key} to candidates + {args.clip_m:g} m", feedback),
                    "OUTPUT", f"{key}_clipped")
                print(f"      features {before:,} -> {layer.featureCount():,} inside the clip extent")
            tmp = out / f"_{key}_full.geojson"
            save_vector(layer, tmp, "GeoJSON", wgs84())
            exported[f"{key}.geojson"] = slim(json.loads(tmp.read_text(encoding="utf-8")), KEEP[key])
            tmp.unlink()
        return exported

    app = init_qgis(with_processing=True)
    from qgis.core import QgsRectangle, QgsReferencedRectangle, QgsVectorLayer  # after QGIS has started
    qgis_common.GEOJSON_PRECISION = args.precision
    try:
        packet.update(export_reference_layers())
    finally:
        shutdown_qgis(app)

    sizes = {}
    for name, fc in packet.items():
        text = json.dumps(fc, ensure_ascii=False, separators=(",", ":"))
        (out / name).write_text(text, encoding="utf-8")
        sizes[name] = {"features": len(fc["features"]), "characters": len(text), "approx_tokens": len(text) // 4}
    info = {"generated_utc": now_utc(), "scope_area_sqm": [low, high], "clip_m": args.clip_m,
            "clip_extent_lonlat": extent, "reference_tolerance_m": args.tolerance_m,
            "reference_precision_decimals": args.precision, "class_filter": args.class_filter, "urban_margin_m": args.urban_margin_m,
            "main_highway_classes": crit["main_highway_classes"] if args.class_filter == "on" else None,
            "river_classes": (crit.get("river_classes") or "all") if args.class_filter == "on" else None,
            "buildings_total": len(buildings["features"]), "buildings_in_scope": len(in_scope), "files": sizes}
    (out / "packet_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")

    print(f"Packet in {out}")
    print(f"  scope: footprint {low:g}-{high:g} m² -> {len(in_scope)} of {len(buildings['features'])} buildings")
    total = 0
    for name, s in sizes.items():
        total += s["approx_tokens"]
        print(f"  {name:28s} {s['features']:5d} features  ~{s['approx_tokens']:,} tokens")
    print(f"  total ~{total:,} tokens")
    if total > 60000:
        print("  [WARN] Over ~60k tokens: many chat apps only SEARCH large attachments instead of reading them.\n"
              "         Try --tolerance-m 10 or a narrower --scope-low/--scope-high (both are recorded in packet_info.json).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
