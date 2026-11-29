#!/usr/bin/env python3
"""Independent QA of every arm against the same ground truth (no QGIS needed).

    python3 experiment/evaluate.py

Ground truth = criteria_matrix.csv from Phase 2: every building's measured area
and distances and a pass/fail per criterion. Checked against it:

  * unknown IDs        - selected IDs that do not exist in the data (invented or mistyped)
  * violations         - selected buildings that FAIL a criterion, per criterion
  * precision / recall - vs. the buildings that pass all criteria (= the Boolean result)
  * F1, Jaccard        - one-number agreement
  * MCE overlap        - how many also appear in the Phase 2b MCE selection
  * consistency        - for repeated runs of one arm: do they pick the same sites?
  * estimate error     - arm 2 only: the AI's own area/distance estimates vs. measured

Reference rows (Boolean, MCE) are evaluated the same way: Boolean should score
100 %; MCE shows deliberate trade-offs (it accepts some rule-breakers).

Writes experiment/experiment_report.md, experiment_summary.json, experiment_sites.csv
"""

from __future__ import annotations

import argparse
import csv
import json
from itertools import combinations
from pathlib import Path

from exp_common import ARMS, EXPERIMENT_DIR, RUNS_DIR, feature_ids, norm_id, now_utc

from site_common import load_config

CRITERIA = ["pass_area", "pass_school", "pass_highway", "pass_river", "pass_urban"]
LABELS = {"pass_area": "area", "pass_school": "school", "pass_highway": "highway",
          "pass_river": "river", "pass_urban": "urban"}
ESTIMATES = [("ai_area_sqm", "area_sqm"), ("ai_dist_school_m", "dist_school_m"),
             ("ai_dist_highway_m", "dist_highway_m"), ("ai_dist_river_m", "dist_river_m")]


def load_matrix(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    matrix = {}
    for r in rows:
        for k in CRITERIA + ["pass_all", "urban_intersects", "urban_within"]:
            r[k] = int(r[k]) if r.get(k) not in (None, "") else 0
        for k in ("area_sqm", "dist_school_m", "dist_highway_m", "dist_river_m"):
            r[k] = float(r[k]) if r.get(k) not in (None, "") else None
        matrix[norm_id(r["source_id"])] = r
    return matrix


def to_float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def score(label: str, arm: str, run_id: str, fc: dict | None, matrix: dict, truth: set, mce: set,
          meta: dict) -> dict:
    row = {"label": label, "arm": arm, "run_id": run_id, "model": meta.get("model", ""),
           "notes": meta.get("notes", "")}
    if fc is None:
        row.update(status="no result", selected=0)
        return row
    ids, id_field = feature_ids(fc)
    ids = list(dict.fromkeys(ids))  # unique, keep order
    if id_field is None and fc.get("features"):
        row.update(status="no ID field (osm_id missing)", selected=len(fc["features"]))
        return row
    known = [i for i in ids if i in matrix]
    unknown = [i for i in ids if i not in matrix] + list(meta.get("unknown_ids") or [])
    selected = set(known)
    tp = len(selected & truth)
    precision = tp / len(selected) if selected else None
    recall = tp / len(truth) if truth else None
    f1 = (2 * precision * recall / (precision + recall)) if precision and recall else 0.0
    union = selected | truth
    violations = {LABELS[c]: sorted(i for i in selected if not matrix[i][c]) for c in CRITERIA}
    row.update(
        status="ok", id_field=id_field, selected=len(ids) + len(meta.get("unknown_ids") or []),
        matched=len(known), unknown=len(unknown), unknown_ids=unknown[:50],
        valid=sum(1 for i in selected if matrix[i]["pass_all"]),
        precision=round(precision, 3) if precision is not None else None,
        recall=round(recall, 3) if recall is not None else None, f1=round(f1, 3),
        jaccard=round(tp / len(union), 3) if union else 1.0,
        missed=sorted(truth - selected), extra=sorted(selected - truth),
        mce_overlap=len(selected & mce) if mce else None,
        violations={k: len(v) for k, v in violations.items()}, violation_ids=violations,
        ids=sorted(selected),
    )
    # Arm 2: compare the AI's own estimates with the measured values.
    errors = {}
    props = {}
    for f in fc.get("features", []):
        p = f.get("properties") or {}
        fid = next((norm_id(p.get(c)) for c in ("source_id", "osm_id", "full_id", "fid", "id")
                    if norm_id(p.get(c)) is not None), None)
        if fid:
            props[fid] = p
    for ai_key, measured_key in ESTIMATES:
        diffs = [abs(to_float(p.get(ai_key)) - matrix[i][measured_key]) for i, p in props.items()
                 if i in matrix and to_float(p.get(ai_key)) is not None and matrix[i][measured_key] is not None]
        if diffs:
            errors[measured_key] = {"n": len(diffs), "mean_abs_error": round(sum(diffs) / len(diffs), 1),
                                    "max_abs_error": round(max(diffs), 1)}
    if errors:
        row["estimate_errors"] = errors
    return row


def read_fc(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def pct(v) -> str:
    return "—" if v is None else f"{v * 100:.0f}%"


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate all experiment arms")
    parser.add_argument("--config", help="project config (default: config.json)")
    args = parser.parse_args()
    cfg = load_config(args.config)
    root = Path(cfg["_config_dir"])

    matrix_path = root / "criteria_matrix.csv"
    if not matrix_path.is_file():
        raise SystemExit("criteria_matrix.csv not found - run phase2_site_selection.py first.")
    matrix = load_matrix(matrix_path)
    truth = {i for i, r in matrix.items() if r["pass_all"]}
    boolean_fc = read_fc(root / "suitable_sites.geojson")
    mce_fc = read_fc(root / "suitable_sites_mce.geojson")
    mce = set(feature_ids(mce_fc)[0]) if mce_fc else set()

    rows = [score("Boolean (Phase 2)", "reference", "-", boolean_fc, matrix, truth, mce, {})]
    if mce_fc:
        rows.append(score("MCE (Phase 2b)", "reference", "-", mce_fc, matrix, truth, mce, {}))
    metas = {}
    for arm in ARMS:
        for run_dir in sorted((RUNS_DIR / arm).glob("*")) if (RUNS_DIR / arm).is_dir() else []:
            if not run_dir.is_dir():
                continue
            meta_path = run_dir / "run_meta.json"
            meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
            metas[(arm, run_dir.name)] = meta
            fc = read_fc(run_dir / f"{arm}_result.geojson")
            rows.append(score(f"{arm} / {run_dir.name}", arm, run_dir.name, fc, matrix, truth, mce, meta))

    # Consistency between repeated runs of the same arm
    consistency = {}
    for arm in ARMS:
        sets = [set(r["ids"]) for r in rows if r["arm"] == arm and r.get("status") == "ok"]
        if len(sets) >= 2:
            pairs = [len(a & b) / len(a | b) if a | b else 1.0 for a, b in combinations(sets, 2)]
            consistency[arm] = {"runs": len(sets), "mean_pairwise_jaccard": round(sum(pairs) / len(pairs), 3),
                                "selected_in_every_run": len(set.intersection(*sets))}

    # ---------------------------------------------------------------- report
    lines = [
        "# AI vs GIS site selection: evaluation report", "",
        f"Generated {now_utc()} · ground truth: `criteria_matrix.csv` "
        f"({len(matrix):,} buildings, **{len(truth)}** pass all criteria)", "",
        "## Results", "",
        "| Method / run | Model | Selected | Unknown IDs | Valid | Precision | Recall | F1 | Jaccard | MCE overlap |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        if r.get("status") != "ok":
            lines.append(f"| {r['label']} | {r.get('model', '')} | {r.get('status')} | | | | | | | |")
            continue
        lines.append(
            f"| {r['label']} | {r['model']} | {r['selected']} | {r['unknown']} | {r['valid']} | "
            f"{pct(r['precision'])} | {pct(r['recall'])} | {r['f1']:.2f} | {r['jaccard']:.2f} | "
            f"{'—' if r['mce_overlap'] is None else r['mce_overlap']} |")
    lines += ["", "*Valid* = selected buildings that really pass all five criteria. "
              "*Precision* = valid ÷ selected. *Recall* = share of the truly suitable buildings that were found.", "",
              "## Rule violations among the selected buildings", "",
              "| Method / run | " + " | ".join(LABELS.values()) + " |", "|---|" + "---:|" * len(LABELS)]
    for r in rows:
        if r.get("status") == "ok":
            lines.append(f"| {r['label']} | " + " | ".join(str(r["violations"][k]) for k in LABELS.values()) + " |")

    if consistency:
        lines += ["", "## Consistency of repeated runs", "", "| Arm | Runs | Mean pairwise Jaccard | Sites in every run |",
                  "|---|---:|---:|---:|"]
        for arm, c in consistency.items():
            lines.append(f"| {arm} | {c['runs']} | {c['mean_pairwise_jaccard']:.2f} | {c['selected_in_every_run']} |")

    notes = []
    for r in rows:
        meta = metas.get((r["arm"], r["run_id"]), {})
        bits = []
        if meta.get("audit", {}).get("warnings"):
            bits += [f"audit: {w}" for w in meta["audit"]["warnings"]]
        if meta.get("audit", {}).get("risky"):
            bits.append(f"risky code: {', '.join(meta['audit']['risky'])}")
        if meta.get("exit_code") not in (None, 0):
            bits.append(f"exit code {meta['exit_code']}")
        if meta.get("config_diff"):
            bits += [f"setting {k}: AI {v['ai']!r} vs reference {v['reference']!r}" for k, v in meta["config_diff"].items()]
        if meta.get("validation_errors"):
            bits += [f"invalid setting: {e}" for e in meta["validation_errors"]]
        for k, e in (r.get("estimate_errors") or {}).items():
            bits.append(f"AI estimate of {k}: mean error {e['mean_abs_error']:,} (max {e['max_abs_error']:,}) over {e['n']} sites")
        if r.get("unknown_ids"):
            bits.append(f"unknown IDs: {', '.join(map(str, r['unknown_ids'][:10]))}")
        if meta.get("confidence"):
            bits.append(f"AI's stated confidence: {meta['confidence']}")
        if bits:
            notes += [f"**{r['label']}**", ""] + [f"- {b}" for b in bits] + [""]
    if notes:
        lines += ["", "## Notes per run", ""] + notes

    lines += ["", "## How to read this", "",
              "- Boolean must score 100 % on everything; if not, the ground truth and Phase 2 disagree (see Phase 2 STEP M).",
              "- MCE violations are expected: MCE lets a strong factor compensate a weak one. That is a method choice, not an error.",
              "- An AI arm with unknown IDs or violations produced results that look plausible but break the brief.",
              "- High consistency with low precision means the AI is reliably wrong; low consistency means results depend on the run.",
              "- Report the model, date, prompt file and whether code execution was on, for every run."]
    report = EXPERIMENT_DIR / "experiment_report.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary = {"generated_utc": now_utc(), "truth_count": len(truth), "rows": rows, "consistency": consistency}
    (EXPERIMENT_DIR / "experiment_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False),
                                                            encoding="utf-8")
    # One row per building selected by anyone: who picked it, and its measured values
    labels = [r["label"] for r in rows if r.get("status") == "ok"]
    picked = {r["label"]: set(r["ids"]) for r in rows if r.get("status") == "ok"}
    every = sorted(set().union(*picked.values()) | truth) if picked else sorted(truth)
    with (EXPERIMENT_DIR / "experiment_sites.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["source_id", "truly_suitable"] + labels +
                        ["area_sqm", "dist_school_m", "dist_highway_m", "dist_river_m", "fail_reasons"])
        for i in every:
            m = matrix.get(i, {})
            writer.writerow([i, m.get("pass_all", "")] + [int(i in picked[l]) for l in labels] +
                            [m.get("area_sqm"), m.get("dist_school_m"), m.get("dist_highway_m"),
                             m.get("dist_river_m"), m.get("fail_reasons", "")])

    print("\n".join(lines[:lines.index("## Rule violations among the selected buildings")]))
    print(f"Report: {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
