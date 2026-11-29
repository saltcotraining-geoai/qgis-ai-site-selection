#!/usr/bin/env python3
"""Arm 3 (hybrid) - the AI writes the settings, the tested PyQGIS engine calculates.

    python3 experiment/run_arm3.py --config ai_answer.txt --run-id run1 --model "Claude Opus 5.5"

Steps
    1. Extract the AI's JSON from its reply.
    2. VALIDATE it: required keys, numbers in sensible ranges, min < max, a real
       urban relation, highway classes that exist in the roads layer, a metric CRS.
       Errors stop the run; warnings are recorded.
    3. Record how the AI's settings differ from the reference config.json - this
       is the main finding of arm 3: did the AI translate the request correctly?
    4. Run phase2_site_selection.py with those settings, writing everything into
       experiment/runs/arm3/<run-id>/ (the main project outputs are not touched).
    5. Copy the result to arm3_result.geojson for evaluate.py.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from exp_common import EXPERIMENT_DIR, PROJECT_DIR, extract_json, now_utc, run_dir_for, sha256_of, write_meta

from site_common import load_config, project_path

ALLOWED = {
    "criteria": {"min_area_sqm", "max_area_sqm", "school_distance_m", "highway_exclusion_m",
                 "main_highway_classes", "river_exclusion_m", "urban_relation"},
    "analysis": {"analysis_crs"},
    "fields": {"highway", "waterway"},
}
OPTIONAL_CRITERIA = {"river_classes"}   # may be omitted; empty / missing = every waterway


def highway_values() -> set[str] | None:
    """highway values present in the roads layer (from prepare_experiment.py's inventory)."""
    path = EXPERIMENT_DIR / "data_inventory.json"
    if not path.is_file():
        return None
    for layer in json.loads(path.read_text(encoding="utf-8"))["layers"]:
        if "highway" in layer.get("value_counts", {}):
            return set(layer["value_counts"]["highway"])
    return None


def validate(ai: dict, reference: dict) -> tuple[list[str], list[str], dict]:
    """Return (errors, warnings, differences from the reference criteria)."""
    errors, warnings = [], []
    crit = ai.get("criteria")
    if not isinstance(crit, dict):
        return ["'criteria' object is missing"], warnings, {}
    for section, keys in ALLOWED.items():
        extra = set((ai.get(section) or {})) - keys - (OPTIONAL_CRITERIA if section == "criteria" else set())
        if extra:
            warnings.append(f"ignored unknown {section} keys: {sorted(extra)}")
    missing = ALLOWED["criteria"] - set(crit)
    if missing:
        errors.append(f"missing criteria: {sorted(missing)}")
    for key in ("min_area_sqm", "max_area_sqm", "school_distance_m", "highway_exclusion_m", "river_exclusion_m"):
        value = crit.get(key)
        if key in crit and (not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0):
            errors.append(f"{key} must be a number ≥ 0 (got {value!r})")
        elif isinstance(value, (int, float)) and value > 100000:
            warnings.append(f"{key} = {value} is very large - degrees vs metres confusion?")
        elif isinstance(value, (int, float)) and 0 < value < 1 and key.endswith("_m"):
            warnings.append(f"{key} = {value} looks like DEGREES, not metres")
    if isinstance(crit.get("min_area_sqm"), (int, float)) and isinstance(crit.get("max_area_sqm"), (int, float)) \
            and crit["min_area_sqm"] >= crit["max_area_sqm"]:
        errors.append("min_area_sqm must be smaller than max_area_sqm")
    if crit.get("urban_relation") not in ("intersects", "within"):
        errors.append(f"urban_relation must be 'intersects' or 'within' (got {crit.get('urban_relation')!r})")
    classes = crit.get("main_highway_classes")
    if not isinstance(classes, list) or not classes or not all(isinstance(c, str) for c in classes):
        errors.append("main_highway_classes must be a non-empty list of strings")
    else:
        present = highway_values()
        if present is not None:
            absent = [c for c in classes if c not in present]
            if absent:
                warnings.append(f"highway classes not in the roads layer (harmless, match nothing): {absent}")
    crs = str((ai.get("analysis") or {}).get("analysis_crs", "auto"))
    if crs.lower() != "auto":
        if not re.fullmatch(r"EPSG:\d{4,6}", crs):
            errors.append(f"analysis_crs must be 'auto' or 'EPSG:<code>' (got {crs!r})")
        elif crs in ("EPSG:4326", "EPSG:4269", "EPSG:3857"):
            errors.append(f"{crs} is not suitable for metric analysis (degrees or Web Mercator)")

    rc = crit.get("river_classes")
    if rc is not None and (not isinstance(rc, list) or not all(isinstance(c, str) for c in rc)):
        errors.append("river_classes must be a list of strings (empty = every waterway)")

    diff = {}
    for key in ALLOWED["criteria"] | ({"river_classes"} & set(crit)):
        ref, got = reference.get(key), crit.get(key)
        same = sorted(ref) == sorted(got) if isinstance(ref, list) and isinstance(got, list) else ref == got
        if not same:
            diff[key] = {"reference": ref, "ai": got}
    return errors, warnings, diff


def main() -> int:
    parser = argparse.ArgumentParser(description="Arm 3: run the engine with AI-written settings")
    parser.add_argument("--config", required=True, help="file with the AI's reply (JSON settings)")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--model", default="unknown")
    parser.add_argument("--notes", default="")
    parser.add_argument("--project-config", help="reference project config (default: config.json)")
    parser.add_argument("--with-mce", action="store_true", help="also run Phase 2b with these settings")
    args = parser.parse_args()

    base = load_config(args.project_config)
    run_dir = run_dir_for("arm3", args.run_id)
    raw = run_dir / "ai_response.txt"
    shutil.copyfile(args.config, raw)
    try:
        ai = extract_json(raw.read_text(encoding="utf-8", errors="replace"))
    except ValueError as error:
        print(f"[ERROR] {error}")
        write_meta(run_dir, arm="arm3", run_id=args.run_id, model=args.model, notes=args.notes,
                   created_utc=now_utc(), response_sha256=sha256_of(raw), validation_errors=[str(error)])
        return 1

    errors, warnings, diff = validate(ai, base["criteria"])
    print("=" * 64 + "\nARM 3 - validating the AI's settings\n" + "=" * 64)
    for w in warnings:
        print(f"  [WARN] {w}")
    for key, d in diff.items():
        print(f"  [DIFF] {key}: reference {d['reference']!r}  vs  AI {d['ai']!r}")
    if not diff:
        print("  Settings match the reference config exactly ✔")
    write_meta(run_dir, arm="arm3", run_id=args.run_id, model=args.model, notes=args.notes,
               created_utc=now_utc(), response_sha256=sha256_of(raw), validation_errors=errors,
               validation_warnings=warnings, config_diff=diff, assumptions=ai.get("assumptions"))
    if errors:
        for e in errors:
            print(f"  [ERROR] {e}")
        print("Not run: the settings are invalid. That is a valid outcome - record it, do not fix by hand.")
        return 1

    # Full run config: reference settings + the AI's criteria, outputs inside the run folder.
    run_cfg = {k: copy.deepcopy(v) for k, v in base.items() if not k.startswith("_")}
    run_cfg["criteria"].update({k: ai["criteria"][k] for k in ALLOWED["criteria"] | (OPTIONAL_CRITERIA & set(ai["criteria"]))})
    if (ai.get("analysis") or {}).get("analysis_crs"):
        run_cfg["analysis"]["analysis_crs"] = ai["analysis"]["analysis_crs"]
    for fkey in ("highway", "waterway"):
        if (ai.get("fields") or {}).get(fkey):
            run_cfg["fields"][fkey] = ai["fields"][fkey]
    run_cfg["paths"].update({
        "dataset_dir": str(project_path(base, "dataset_dir")),
        "satellite_image": str(project_path(base, "satellite_image")),
        "analysis_dir": "analysis_data", "zones_dir": "analysis_zones", "web_assets_dir": "web_assets",
    })
    # dataset_dir above is already the prepared (Phase 0) folder: do not prepare again in the run folder.
    run_cfg.setdefault("study_area", {})["enabled"] = False
    config_path = run_dir / "config.json"
    config_path.write_text(json.dumps(run_cfg, indent=2, ensure_ascii=False), encoding="utf-8")

    scripts = ["phase2_site_selection.py"] + (["phase2b_mce.py"] if args.with_mce else [])
    for script in scripts:
        print(f"\nRunning {script} with the AI's settings …\n" + "-" * 64)
        code = subprocess.call([sys.executable, str(PROJECT_DIR / script), "--config", str(config_path)])
        if code != 0:
            write_meta(run_dir, exit_code=code, failed_script=script)
            print(f"{script} failed (exit {code}).")
            return 1
    result = run_dir / "suitable_sites.geojson"
    shutil.copyfile(result, run_dir / "arm3_result.geojson")
    write_meta(run_dir, exit_code=0, finished_utc=now_utc())
    print(f"\nResult: {run_dir / 'arm3_result.geojson'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
