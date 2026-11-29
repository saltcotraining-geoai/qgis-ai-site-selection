#!/usr/bin/env python3
"""Arm 2 diagnosis: WHERE did the AI's own geometry go wrong?

    python3 experiment/compare_arm2_estimates.py            (after ingest_arm2.py)

evaluate.py says HOW MANY arm 2 picks were right. This script explains WHY,
building by building, by putting the AI's own estimates next to the values
QGIS measured (Phase 2 criteria matrix = ground truth).

For every arm 2 run it reports:
  1. Each building the AI selected:
       AI estimate vs measured value for area, school, highway and river
       distance, the error in metres / m², and the real verdict.
       "flip" = the AI's estimate and the measured value fall on DIFFERENT
       sides of a rule's threshold. A flip is what turns a small estimation
       error into a wrong decision.
  2. Each truly suitable building the AI MISSED, with its measured values,
     so you can see whether it was a near-threshold case or an easy one.
  3. A summary: mean absolute error per measurement and the number of flips
     per rule - the "error budget" of reasoning without GIS.

Writes experiment/arm2_estimates.md. No QGIS needed.

How to read it (for analysts):
  * Large errors far from a threshold do no harm; small errors NEAR a
    threshold decide the result. Check the flip count, not just the error.
  * Errors that all go the same way (e.g. distances always too large) point
    to a systematic method problem, such as a degree-to-metre conversion or
    measuring centroid-to-centroid instead of edge-to-edge.
  * A missed site that is far from every threshold means the AI did not
    really evaluate it (it searched or skimmed the files) - not an
    estimation error.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from exp_common import EXPERIMENT_DIR, PROJECT_DIR, RUNS_DIR, norm_id, now_utc

from site_common import load_config

# (AI field, measured field, label, unit)
MEASURES = [
    ("area_sqm", "area_sqm", "area", "m²"),
    ("dist_school_m", "dist_school_m", "school", "m"),
    ("dist_highway_m", "dist_highway_m", "highway", "m"),
    ("dist_river_m", "dist_river_m", "river", "m"),
]


def to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def passes(label: str, value, crit: dict):
    """Apply one rule to one number - the same thresholds as Phase 2 STEP M."""
    if value is None:
        return None
    if label == "area":
        return float(crit["min_area_sqm"]) <= value <= float(crit["max_area_sqm"])
    if label == "school":
        return value <= float(crit["school_distance_m"])
    if label == "highway":
        return value > float(crit["highway_exclusion_m"])
    if label == "river":
        return value > float(crit["river_exclusion_m"])
    return None


def threshold_text(label: str, crit: dict) -> str:
    return {
        "area": f"{crit['min_area_sqm']:g}–{crit['max_area_sqm']:g} m²",
        "school": f"≤ {crit['school_distance_m']:g} m",
        "highway": f"> {crit['highway_exclusion_m']:g} m",
        "river": f"> {crit['river_exclusion_m']:g} m",
    }[label]


def main() -> int:
    cfg = load_config(None)
    crit = cfg["criteria"]
    matrix_path = PROJECT_DIR / "criteria_matrix.csv"
    if not matrix_path.is_file():
        raise SystemExit("criteria_matrix.csv not found - run phase2_site_selection.py first.")
    matrix = {norm_id(r["source_id"]): r for r in csv.DictReader(matrix_path.open(encoding="utf-8"))}
    truth = {i for i, r in matrix.items() if r.get("pass_all") == "1"}

    runs = sorted((RUNS_DIR / "arm2").glob("*/arm2_result.geojson"))
    if not runs:
        raise SystemExit("No arm 2 results yet - run ingest_arm2.py first.")

    lines = [
        "# Arm 2 diagnosis: the AI's estimates vs the measured values",
        "",
        f"Generated {now_utc()} · ground truth: `criteria_matrix.csv` ({len(truth)} truly suitable buildings).",
        "",
        "**flip** = the AI's estimate and the measured value fall on different sides of the rule's threshold, "
        "which is where an estimation error becomes a wrong decision.",
    ]
    summary_rows = []

    for path in runs:
        run_id = path.parent.name
        fc = json.loads(path.read_text(encoding="utf-8"))
        meta_path = path.parent / "run_meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
        errors = {m[2]: [] for m in MEASURES}
        flips = {m[2]: 0 for m in MEASURES}
        selected = set()

        lines += ["", f"## Run `{run_id}` ({meta.get('model', '?')})", "",
                  f"Notes: {meta.get('notes', '')}  ",
                  f"AI's stated confidence: {meta.get('confidence', '?')}", "",
                  "### Buildings the AI selected", "",
                  "| osm_id | " + " | ".join(f"{m[2]} AI / real ({threshold_text(m[2], crit)})" for m in MEASURES)
                  + " | real verdict |",
                  "|---|" + "---|" * len(MEASURES) + "---|"]

        for feature in fc.get("features", []):
            p = feature.get("properties") or {}
            sid = norm_id(p.get("source_id"))
            selected.add(sid)
            row = matrix.get(sid)
            if row is None:
                lines.append(f"| {sid} | " + " | ".join("–" for _ in MEASURES) + " | not in the data |")
                continue
            cells = []
            for ai_key, real_key, label, unit in MEASURES:
                ai, real = to_float(p.get(f"ai_{ai_key}")), to_float(row.get(real_key))
                if ai is None or real is None:
                    cells.append(f"{ai if ai is not None else '?'} / {real if real is not None else '?'}")
                    continue
                errors[label].append(ai - real)
                flip = passes(label, ai, crit) != passes(label, real, crit)
                flips[label] += int(flip)
                cells.append(f"{ai:,.0f} / {real:,.0f} ({ai - real:+,.0f}){' **flip**' if flip else ''}")
            verdict = "✔ passes all" if row.get("pass_all") == "1" else "✘ " + (row.get("fail_reasons") or "fails")
            lines.append(f"| {sid} | " + " | ".join(cells) + f" | {verdict} |")

        missed = sorted(truth - selected)
        lines += ["", f"### Truly suitable buildings the AI missed ({len(missed)})", ""]
        if missed:
            lines += ["| osm_id | area | school | highway | river | closest call |", "|---|---:|---:|---:|---:|---|"]
            for sid in missed:
                r = matrix[sid]
                vals = {m[2]: to_float(r.get(m[1])) for m in MEASURES}
                # How close was each rule? The smallest margin to a threshold = the hardest call.
                margins = {
                    "area": min(abs(vals["area"] - float(crit["min_area_sqm"])),
                                abs(vals["area"] - float(crit["max_area_sqm"]))) if vals["area"] is not None else None,
                    "school": abs(vals["school"] - float(crit["school_distance_m"])) if vals["school"] is not None else None,
                    "highway": abs(vals["highway"] - float(crit["highway_exclusion_m"])) if vals["highway"] is not None else None,
                    "river": abs(vals["river"] - float(crit["river_exclusion_m"])) if vals["river"] is not None else None,
                }
                known = {k: v for k, v in margins.items() if v is not None}
                closest = min(known, key=known.get) if known else "?"
                lines.append(f"| {sid} | " + " | ".join(f"{vals[m[2]]:,.0f}" if vals[m[2]] is not None else "–"
                                                       for m in MEASURES)
                             + f" | {closest} ({known.get(closest, 0):,.0f} from the limit) |")
        else:
            lines.append("None: the AI found every suitable building.")

        mae = {k: (sum(abs(e) for e in v) / len(v)) if v else None for k, v in errors.items()}
        bias = {k: (sum(v) / len(v)) if v else None for k, v in errors.items()}
        summary_rows.append((run_id, mae, bias, flips, len(selected), len(selected & truth), len(missed)))

    lines += ["", "## Summary: the error budget of reasoning without GIS", "",
              "MAE = mean absolute error of the AI's estimates for the buildings it selected. "
              "Bias = mean signed error (+ means the AI over-estimated).", "",
              "| run | selected | correct | missed | " + " | ".join(f"{m[2]} MAE / bias / flips" for m in MEASURES) + " |",
              "|---|---:|---:|---:|" + "---|" * len(MEASURES)]
    for run_id, mae, bias, flips, n_sel, n_ok, n_miss in summary_rows:
        cells = []
        for m in MEASURES:
            k = m[2]
            cells.append("–" if mae[k] is None else f"{mae[k]:,.0f} / {bias[k]:+,.0f} / {flips[k]}")
        lines.append(f"| {run_id} | {n_sel} | {n_ok} | {n_miss} | " + " | ".join(cells) + " |")

    out = EXPERIMENT_DIR / "arm2_estimates.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[lines.index("## Summary: the error budget of reasoning without GIS"):]))
    print(f"\nFull diagnosis: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
