#!/usr/bin/env python3
"""What-if preview: change a number in config.json, see in seconds what would change.

No QGIS needed. Phase 2 measured every rule for every building and saved it in
criteria_matrix.csv (STEP M). This script re-applies the Boolean rules and the
MCE to those measured distances, once with the settings of your LAST real run
(read from site_selection_summary.json and mce_summary.json) and once with the
settings in config.json NOW, and shows the difference:

    how many sites, which buildings are new, which dropped out, and why.

    python3 whatif.py                      # compare config.json with the last run
    python3 whatif.py --config my_town.json
    python3 whatif.py --all                # list every changed building (default: up to 15)

It is a PREVIEW. Confirm with a real run (it prints the command). Changes that
need new measurements (other data, road/river classes, the study area, the CRS,
the optional water/restaurant criteria) are detected and sent to a full run.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import sys
from pathlib import Path

from site_common import load_config
import mce_core

FACTORS = ("school", "highway", "river")

# Settings that change WHAT was measured. The criteria matrix can't answer these.
NEEDS_FULL_RUN = [
    ("criteria.main_highway_classes", "which roads count as main highways"),
    ("criteria.river_classes", "which waterways count as rivers"),
    ("fields", "attribute field names"),
    ("layers", "input layers"),
    ("study_area", "the study area / edge buffer (also re-run Phase 0)"),
    ("analysis.analysis_crs", "the analysis CRS (also re-run Phase 0)"),
    ("performance.simplify_analysis", "simplification of the reference layers"),
]


# --------------------------------------------------------------------- helpers
def get(d: dict, path: str, default=None):
    for key in path.split("."):
        if not isinstance(d, dict) or key not in d:
            return default
        d = d[key]
    return d


def strip_notes(value):
    """Drop '_note'-style keys so only real settings are compared."""
    if isinstance(value, dict):
        return {k: strip_notes(v) for k, v in value.items() if not str(k).startswith("_")}
    return value


def flat(d, prefix=""):
    """{'a': {'b': 1}} -> {'a.b': 1}"""
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            out.update(flat(v, f"{prefix}{k}."))
    else:
        out[prefix[:-1]] = d
    return out


def num(v):
    return None if v in (None, "", "None") else float(v)


def lin(d, zero, one):
    """Linear membership, exactly as Phase 2/2b: 0 at `zero`, 1 at `one`, clamped."""
    if d is None or zero == one:
        return 1.0
    return max(0.0, min(1.0, (d - zero) / (one - zero)))


def fmt_m(v):
    return "—" if v is None else f"{v:,.0f} m"


# --------------------------------------------------------------------- the rules
def boolean(rows: list[dict], crit: dict) -> dict:
    lo, hi = float(crit["min_area_sqm"]), float(crit["max_area_sqm"])
    school, hwy, river = (float(crit["school_distance_m"]), float(crit["highway_exclusion_m"]),
                          float(crit["river_exclusion_m"]))
    within = str(crit.get("urban_relation", "intersects")).lower() == "within"
    a = [r for r in rows if lo <= r["area"] <= hi]
    b = [r for r in a if r["school"] is not None and r["school"] <= school]
    c = [r for r in b if r["highway"] is None or r["highway"] > hwy]
    d = [r for r in c if r["river"] is None or r["river"] > river]
    e = [r for r in d if (r["within"] if within else r["intersects"])]
    return {"cascade": [len(a), len(b), len(c), len(d), len(e)], "ids": [r["id"] for r in e]}


def why_fails(r: dict, crit: dict) -> str:
    reasons = []
    if not float(crit["min_area_sqm"]) <= r["area"] <= float(crit["max_area_sqm"]):
        reasons.append(f"area {r['area']:,.0f} m²")
    if r["school"] is None or r["school"] > float(crit["school_distance_m"]):
        reasons.append(f"school {fmt_m(r['school'])} > {float(crit['school_distance_m']):g} m")
    if r["highway"] is not None and r["highway"] <= float(crit["highway_exclusion_m"]):
        reasons.append(f"highway {fmt_m(r['highway'])} ≤ {float(crit['highway_exclusion_m']):g} m")
    if r["river"] is not None and r["river"] <= float(crit["river_exclusion_m"]):
        reasons.append(f"river {fmt_m(r['river'])} ≤ {float(crit['river_exclusion_m']):g} m")
    within = str(crit.get("urban_relation", "intersects")).lower() == "within"
    if not (r["within"] if within else r["intersects"]):
        reasons.append(f"not {'within' if within else 'touching'} the urban area")
    return "; ".join(reasons) or "passes every rule"


def mce(rows: list[dict], m: dict, n_boolean: int) -> dict:
    k = m["constraints"]
    def on(name):
        return bool(k.get(name, {}).get("enabled", True))
    c1 = [r for r in rows if not on("area") or float(k["area"]["min_sqm"]) <= r["area"] <= float(k["area"]["max_sqm"])]
    within = str(k.get("urban", {}).get("relation", "intersects")).lower() == "within"
    c2 = [r for r in c1 if not on("urban") or (r["within"] if within else r["intersects"])]
    c3 = [r for r in c2 if not on("river_setback") or r["river"] is None or r["river"] > float(k["river_setback"]["distance_m"])]
    c4 = [r for r in c3 if not on("highway_setback") or r["highway"] is None or r["highway"] > float(k["highway_setback"]["distance_m"])]

    weights, info = mce_core.resolve_weights(m)
    f = m["factors"]
    scored = []
    for r in c4:
        fs = {name: lin(r[name], float(f[name]["zero_at_m"]), float(f[name]["one_at_m"])) for name in FACTORS}
        scored.append({"id": r["id"], "factors": fs, "area": r["area"],
                       "score": round(mce_core.weighted_score(fs, weights), 3)})
    # Same ranking rule as Phase 2b: score, then the larger footprint, then the ID.
    scored.sort(key=lambda s: (-s["score"], -s["area"], str(s["id"])))
    for rank, s in enumerate(scored, start=1):
        s["rank"] = rank

    sel = m.get("selection", {})
    method = str(sel.get("method", "match_boolean")).lower()
    if method == "match_boolean":
        n = n_boolean
    elif method == "top_n":
        n = max(1, int(sel.get("top_n", 10)))
    else:  # min_score
        n = sum(1 for s in scored if s["score"] >= float(sel.get("min_score", 0.6)))
    chosen = [s["id"] for s in scored[:n]]
    sens = mce_core.sensitivity(scored, weights, n, float(m.get("sensitivity", {}).get("weight_change", 0.2))) if n else {"stability": {}}
    stab = sens["stability"]
    return {"constraints": [len(c1), len(c2), len(c3), len(c4)], "weights": weights, "cr": info.get("cr"),
            "selected": chosen, "by_id": {s["id"]: s for s in scored},
            "stability": (sum(stab.values()) / len(stab)) if stab else None, "method": method, "n": n}


# --------------------------------------------------------------------- main
def main() -> int:
    parser = argparse.ArgumentParser(description="What-if preview: what changes if I edit config.json?")
    parser.add_argument("--config", help="config JSON (default: config.json)")
    parser.add_argument("--all", action="store_true", help="list every changed building, not just the first 15")
    args = parser.parse_args()
    try:  # Windows consoles: print ▲ ▼ ² … without crashing
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    cfg = load_config(args.config)
    root = Path(cfg["_config_dir"])
    matrix_path = root / "criteria_matrix.csv"
    bool_summary_path = root / "site_selection_summary.json"
    mce_summary_path = root / "mce_summary.json"
    if not matrix_path.is_file() or not bool_summary_path.is_file():
        print("No previous run found (criteria_matrix.csv / site_selection_summary.json).\n"
              "Run the full workflow once first:  python3 demo.py --no-pause")
        return 1

    last_bool = json.loads(bool_summary_path.read_text(encoding="utf-8"))
    last_mce = json.loads(mce_summary_path.read_text(encoding="utf-8")) if mce_summary_path.is_file() else None

    rows = []
    with matrix_path.open(encoding="utf-8") as handle:
        for r in csv.DictReader(handle):
            rows.append({"id": r["source_id"], "area": num(r["area_sqm"]) or 0.0, "school": num(r["dist_school_m"]),
                         "highway": num(r["dist_highway_m"]), "river": num(r["dist_river_m"]),
                         "intersects": r["urban_intersects"] == "1", "within": r["urban_within"] == "1"})
    by_id = {r["id"]: r for r in rows}

    # ---- the settings of the last run vs now
    then_crit = strip_notes(last_bool.get("criteria", {}))
    now_crit = strip_notes(cfg["criteria"])
    now_mce = strip_notes(cfg.get("mce", {}))
    then_mce = None
    if last_mce:
        then_mce = copy.deepcopy(now_mce)
        then_mce["constraints"] = last_mce.get("constraints", now_mce.get("constraints"))
        then_mce["factors"] = last_mce.get("factors", now_mce.get("factors"))
        wi = last_mce.get("weights_info", {})
        then_mce["weights"] = dict(now_mce.get("weights", {}))
        then_mce["weights"]["method"] = wi.get("method", "ahp")
        if wi.get("method") == "ahp":
            then_mce["weights"]["ahp_pairwise"] = wi.get("pairwise", {})
        else:
            then_mce["weights"]["direct"] = last_mce.get("weights", {})
        sel = last_mce.get("selection", {})
        then_mce["selection"] = {**now_mce.get("selection", {}), "method": sel.get("method", "match_boolean")}
        if sel.get("method") == "top_n":
            then_mce["selection"]["top_n"] = sel.get("n_select")

    print("=" * 72)
    print("WHAT-IF PREVIEW  (no QGIS: uses the distances measured in your last run)")
    print(f"last run: {last_bool.get('generated_utc', '?')} UTC · QGIS {last_bool.get('qgis_version', '?')} · "
          f"{len(rows):,} buildings")
    print("=" * 72)

    changes = []
    a, b = flat({"criteria": then_crit}), flat({"criteria": now_crit})
    if then_mce:
        a.update(flat({"mce": strip_notes(then_mce)}))
        b.update(flat({"mce": now_mce}))
    for key in sorted(set(a) | set(b)):
        if key.startswith("mce.sensitivity") or key.startswith("mce.selection.min_score") and \
                str(b.get("mce.selection.method")) != "min_score":
            continue
        if key.startswith("mce.selection.top_n") and str(b.get("mce.selection.method")) != "top_n":
            continue
        if key.startswith("mce.weights.direct") and str(b.get("mce.weights.method")) != "direct":
            continue
        if key.startswith("mce.weights.ahp_pairwise") and "restaurant" in key:
            continue
        if a.get(key) != b.get(key):
            changes.append((key, a.get(key), b.get(key)))
    print("\nSettings changed since the last run:")
    if not changes:
        print("  none - config.json matches the last run (edit a number and run this again)")
    for key, old, new in changes:
        print(f"  {key}: {old} -> {new}")

    # ---- changes this preview can't answer
    blockers = []
    then_full = {"criteria": {"main_highway_classes": then_crit.get("main_highway_classes"),
                              "river_classes": then_crit.get("river_classes")}}
    for path, label in NEEDS_FULL_RUN:
        if path.startswith("criteria.") and get(then_full, path) != get({"criteria": now_crit}, path):
            blockers.append(f"{path} ({label})")
    for name in ("water_setback",):
        if get(now_mce, f"constraints.{name}.enabled"):
            blockers.append(f"mce.constraints.{name} is on (water distances aren't in the criteria matrix)")
    if get(now_mce, "factors.restaurant.enabled"):
        blockers.append("mce.factors.restaurant is on (restaurant distances aren't in the criteria matrix)")
    buffer_m = cfg.get("study_area", {}).get("reference_buffer_m", "auto")
    largest = max([float(now_crit["school_distance_m"]), float(now_crit["highway_exclusion_m"]),
                   float(now_crit["river_exclusion_m"])] +
                  [float(v) for f in FACTORS for k2, v in now_mce.get("factors", {}).get(f, {}).items()
                   if k2 in ("zero_at_m", "one_at_m")])
    if isinstance(buffer_m, (int, float)) and largest > float(buffer_m):
        blockers.append(f"a distance of {largest:g} m is larger than the {buffer_m} m edge buffer "
                        "(raise study_area.reference_buffer_m and re-run Phase 0)")
    if blockers:
        print("\n[!] These changes need NEW measurements, so this preview can't show them:")
        for b_ in blockers:
            print(f"    - {b_}")
        print("    Run the full workflow instead:  python3 demo.py --no-pause --skip-phase1")
        return 2

    limit = None if args.all else 15

    # ---- Boolean
    before, after = boolean(rows, then_crit), boolean(rows, now_crit)
    B0, B1 = set(before["ids"]), set(after["ids"])
    labels = ["A area", "B school", "C highway", "D river", "E urban"]
    print("\nBOOLEAN SCREENING (Phase 2)")
    print(f"  {'step':12s} {'last run':>9s} {'now':>6s}")
    for lab, x, y in zip(labels, before["cascade"], after["cascade"]):
        mark = "" if x == y else ("  ▲" if y > x else "  ▼")
        print(f"  {lab:12s} {x:>9,} {y:>6,}{mark}")
    print(f"  => suitable sites: {len(B0)} -> {len(B1)}   (+{len(B1 - B0)} new, -{len(B0 - B1)} removed)")
    for i, sid in enumerate(sorted(B1 - B0)):
        if limit and i >= limit:
            print(f"     … {len(B1 - B0) - limit} more (use --all)"); break
        r = by_id[sid]
        print(f"     + {sid:>12s}  school {fmt_m(r['school']):>8s} · highway {fmt_m(r['highway']):>8s} · "
              f"river {fmt_m(r['river']):>8s}   (last run: {why_fails(r, then_crit)})")
    for i, sid in enumerate(sorted(B0 - B1)):
        if limit and i >= limit:
            print(f"     … {len(B0 - B1) - limit} more (use --all)"); break
        r = by_id[sid]
        print(f"     - {sid:>12s}  now fails: {why_fails(r, now_crit)}")

    # ---- MCE
    if then_mce:
        m0, m1 = mce(rows, then_mce, len(B0)), mce(rows, now_mce, len(B1))
        X0, X1 = set(m0["selected"]), set(m1["selected"])
        print("\nMULTI-CRITERIA EVALUATION (Phase 2b)")
        clabels = ["C1 area", "C2 urban", "C3 river", "C4 highway"]
        print(f"  {'constraint':12s} {'last run':>9s} {'now':>6s}")
        for lab, x, y in zip(clabels, m0["constraints"], m1["constraints"]):
            mark = "" if x == y else ("  ▲" if y > x else "  ▼")
            print(f"  {lab:12s} {x:>9,} {y:>6,}{mark}")
        w0 = " / ".join(f"{m0['weights'][f]:.3f}" for f in FACTORS)
        w1 = " / ".join(f"{m1['weights'][f]:.3f}" for f in FACTORS)
        print(f"  weights S/H/R: {w0}  ->  {w1}")
        cr1 = m1["cr"]
        if cr1 is not None:
            print(f"  consistency ratio: {m0['cr'] or 0:.3f} -> {cr1:.3f}"
                  + ("   [!] TOO HIGH (> 0.10): the AHP judgements contradict each other" if cr1 > 0.10 else "   (OK)"))
        st0, st1 = m0["stability"], m1["stability"]
        if st0 is not None and st1 is not None:
            print(f"  mean stability: {st0:.3f} -> {st1:.3f}")
        print(f"  => selected sites: {len(X0)} -> {len(X1)}   (+{len(X1 - X0)} new, -{len(X0 - X1)} removed)"
              + (f"   [{m1['method']}: {m1['n']} sites]" if m1["method"] != "match_boolean" else "   [same number as Boolean]"))
        for i, sid in enumerate(sorted(X1 - X0, key=lambda s: m1["by_id"][s]["rank"])):
            if limit and i >= limit:
                print(f"     … more (use --all)"); break
            s = m1["by_id"][sid]
            print(f"     + {sid:>12s}  rank {s['rank']:>2} · score {s['score']:.3f}")
        for i, sid in enumerate(sorted(X0 - X1)):
            if limit and i >= limit:
                print(f"     … more (use --all)"); break
            s = m1["by_id"].get(sid)
            print(f"     - {sid:>12s}  " + (f"now rank {s['rank']} · score {s['score']:.3f}" if s else "now fails an MCE constraint"))
        agree0 = (len(B0 & X0), len(X0 - B0), len(B0 - X0))
        agree1 = (len(B1 & X1), len(X1 - B1), len(B1 - X1))
        print(f"\nBOOLEAN vs MCE   both / MCE only / Boolean only:  "
              f"{agree0[0]} / {agree0[1]} / {agree0[2]}  ->  {agree1[0]} / {agree1[1]} / {agree1[2]}")

    # ---- what to run to confirm
    bool_changed = any(k.startswith("criteria.") for k, _, _ in changes)
    print("\nConfirm with a real run:")
    if bool_changed or not changes:
        print("  python3 phase2_site_selection.py && python3 phase2b_mce.py && python3 phase3_showcase.py")
    else:
        print("  python3 phase2b_mce.py && python3 phase3_showcase.py")
    print("  (Preview = the same rules applied to the distances QGIS measured; the real run re-measures.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
