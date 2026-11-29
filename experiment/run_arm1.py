#!/usr/bin/env python3
"""Arm 1 - run a PyQGIS script written by an AI, safely, and record what happened.

    python3 experiment/run_arm1.py --script ai_script.py --run-id run1 --model "Claude Opus 5.5"

What it does
    1. Copies the AI script into experiment/runs/arm1/<run-id>/ (the original stays untouched).
    2. AUDITS the code before running it: reprojection, CRS codes, area method,
       spatial predicates, highway classes, and risky calls (network, deleting files,
       shell commands). The audit is part of the result - it shows HOW the AI solved it.
    3. Asks you to confirm (skip with --yes), then runs the script with the same QGIS
       Python, DATASET_DIR set to the dataset folder (read it, do not trust the script
       not to write there - the audit warns), and OUTPUT_PATH set inside the run folder.
    4. Saves the full log, the exit code, the run time and arm1_result.geojson.

Always read AI-written code before running it. This runner helps; it does not sandbox.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from exp_common import now_utc, run_dir_for, sha256_of, write_meta

from site_common import load_config, project_path

RISKY = {
    "network access": r"\b(requests|urllib|http\.client|socket|ftplib)\b|https?://",
    "deletes files": r"\b(os\.remove|os\.unlink|shutil\.rmtree|\.unlink\(|rmdir)\b",
    "runs shell commands": r"\b(subprocess|os\.system|os\.popen)\b",
    "installs packages": r"pip\s+install|ensurepip",
    "writes into DATASET_DIR": r"DATASET_DIR[^\n]*(write|save|unlink)|save[^\n]*DATASET_DIR",
}


def audit(code: str) -> dict:
    """Static checks on the AI's code: how did it solve the GIS parts?"""
    found = lambda pattern: bool(re.search(pattern, code))  # noqa: E731
    epsg = sorted(set(re.findall(r"EPSG:(\d{4,5})", code)))
    projected = [c for c in epsg if c not in ("4326", "3857")]
    report = {
        "reprojects": found(r"reprojectlayer|QgsCoordinateTransform|\.transform\("),
        "epsg_codes": epsg,
        "metric_crs_used": bool(projected) or found(r"utm|UTM|zone"),
        "area_method": ("$area (ellipsoidal, project setting dependent)" if found(r"\$area")
                        else "area($geometry) / geometry().area() (planar)" if found(r"area\(\$geometry\)|\.area\(\)")
                        else "not found"),
        "uses_buffer": found(r"native:buffer|\.buffer\("),
        "uses_distance": found(r"\.distance\(|distance\("),
        "predicates": sorted(set(re.findall(r"['\"]PREDICATE['\"]\s*:\s*\[?([\d,\s]+)\]?", code))),
        "fixes_geometries": found(r"fixgeometries|makeValid|isGeosValid"),
        "highway_classes": sorted(c for c in ("motorway", "motorway_link", "trunk", "trunk_link",
                                              "primary", "primary_link", "secondary") if c in code),
        "risky": [label for label, pattern in RISKY.items() if found(pattern)],
    }
    warnings = []
    if report["uses_buffer"] and not report["reprojects"]:
        warnings.append("Buffers without reprojection: distances are probably in DEGREES, not metres.")
    if not report["metric_crs_used"]:
        warnings.append("No projected (metric) CRS found: areas/distances may be in degrees.")
    if report["area_method"].startswith("$area"):
        warnings.append("$area depends on the ellipsoid setting; results can differ slightly from planar area.")
    if "secondary" in report["highway_classes"]:
        warnings.append("'secondary' roads used - the brief lists only motorway, trunk, primary (+ links).")
    report["warnings"] = warnings
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Arm 1: run an AI-written PyQGIS script")
    parser.add_argument("--script", required=True, help="the .py file the AI wrote")
    parser.add_argument("--run-id", required=True, help="e.g. run1, run2 (repeat runs test consistency)")
    parser.add_argument("--model", default="unknown", help="AI model and version, e.g. 'Claude Opus 5.5'")
    parser.add_argument("--notes", default="", help="anything worth recording (code execution on/off, retries)")
    parser.add_argument("--config", help="project config (for the dataset folder)")
    parser.add_argument("--timeout", type=int, default=1800, help="seconds before the script is stopped")
    parser.add_argument("--yes", action="store_true", help="run without asking for confirmation")
    args = parser.parse_args()

    cfg = load_config(args.config)
    dataset_dir = project_path(cfg, "dataset_dir")
    run_dir = run_dir_for("arm1", args.run_id)
    script = run_dir / "ai_script.py"
    shutil.copyfile(args.script, script)
    output = run_dir / "arm1_result.geojson"
    if output.exists():
        output.unlink()

    code = script.read_text(encoding="utf-8", errors="replace")
    report = audit(code)
    print("=" * 64 + "\nARM 1 - code audit\n" + "=" * 64)
    for key, value in report.items():
        if key not in ("warnings", "risky"):
            print(f"  {key:18s} {value}")
    for w in report["warnings"]:
        print(f"  [WARN] {w}")
    for r in report["risky"]:
        print(f"  [RISK] script {r} - read it before running")
    write_meta(run_dir, arm="arm1", run_id=args.run_id, model=args.model, notes=args.notes,
               created_utc=now_utc(), script_sha256=sha256_of(script), audit=report)

    if not args.yes:
        answer = input("\nRun this script now? [y/N] ").strip().lower()
        if answer != "y":
            print("Not run. The audit is saved in run_meta.json.")
            return 0

    env = dict(os.environ, DATASET_DIR=str(dataset_dir), OUTPUT_PATH=str(output),
               PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    print(f"\nRunning with {sys.executable} (timeout {args.timeout}s)\n" + "-" * 64)
    start = time.perf_counter()
    with (run_dir / "run.log").open("w", encoding="utf-8") as log:
        try:
            proc = subprocess.Popen([sys.executable, str(script)], cwd=run_dir, env=env, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                                    errors="replace")
            for line in proc.stdout:
                print(line, end="")
                log.write(line)
            proc.wait(timeout=args.timeout)
            code_ = proc.returncode
        except subprocess.TimeoutExpired:
            proc.kill()
            code_ = "timeout"
    seconds = round(time.perf_counter() - start, 1)
    produced = output.is_file()
    write_meta(run_dir, exit_code=code_, seconds=seconds, produced_result=produced, finished_utc=now_utc())
    print("-" * 64)
    print(f"Exit code {code_} after {seconds}s; result {'written' if produced else 'MISSING'}: {output}")
    if not produced:
        print("Tip: record the failure - 'did not run' is a valid experimental outcome. Fix nothing by hand,"
              " or note every fix in --notes and use a new run id.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
