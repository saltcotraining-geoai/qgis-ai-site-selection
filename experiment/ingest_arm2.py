#!/usr/bin/env python3
"""Arm 2 - turn the AI's JSON answer into a map layer that evaluate.py can check.

    python3 experiment/ingest_arm2.py --response answer.txt --run-id run1 --model "Claude Opus 5.5"

The answer can be the AI's whole reply (prose and ``` fences are fine): the
first JSON object is extracted. Each selected osm_id is matched to its real
footprint; IDs that do not exist in the data are kept in the report as
'unknown' (an invented or mistyped ID is an important finding, not noise).
The AI's own estimates (area, distances) are kept with an `ai_` prefix so
evaluate.py can compare them with the measured values.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from exp_common import extract_json, norm_id, now_utc, run_dir_for, sha256_of, write_meta

from site_common import load_config


def main() -> int:
    parser = argparse.ArgumentParser(description="Arm 2: ingest the AI's answer")
    parser.add_argument("--response", required=True, help="text/JSON file with the AI's reply")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--model", default="unknown")
    parser.add_argument("--notes", default="", help="e.g. 'no code execution', 'files attached as text'")
    parser.add_argument("--config", help="project config (default: config.json)")
    args = parser.parse_args()
    cfg = load_config(args.config)

    run_dir = run_dir_for("arm2", args.run_id)
    raw = run_dir / "ai_response.txt"
    if not Path(args.response).is_file():
        raise SystemExit(f"{args.response} not found - save the AI's reply there first (nano {args.response}).")
    shutil.copyfile(args.response, raw)
    try:
        answer = extract_json(raw.read_text(encoding="utf-8", errors="replace"))
    except ValueError as error:
        print(f"[ERROR] {error}")
        write_meta(run_dir, arm="arm2", run_id=args.run_id, model=args.model, notes=args.notes,
                   created_utc=now_utc(), response_sha256=sha256_of(raw), parse_error=str(error))
        return 1
    selected = answer.get("selected") or []

    # Guard against the most common copy slip: saving the PROMPT instead of the AI's reply.
    # The prompt contains an example answer with the placeholder ID 123456, which
    # extract_json() would otherwise pick up as if it were the AI's selection.
    text = raw.read_text(encoding="utf-8", errors="replace")
    ids = [norm_id((i.get("osm_id") if isinstance(i, dict) else i)) for i in selected]
    if ids == ["123456"] or text.lstrip().startswith("You are a spatial analyst"):
        print("[ERROR] This file looks like the PROMPT (it contains the example answer with osm_id 123456), "
              "not the AI's reply.\n  Copy the AI's reply from the chat, save it over this file, and run again "
              "with the same --run-id.")
        write_meta(run_dir, arm="arm2", run_id=args.run_id, model=args.model, notes=args.notes,
                   created_utc=now_utc(), parse_error="prompt saved instead of the AI reply (copy slip)")
        return 1

    buildings_path = Path(cfg["_config_dir"]) / "all_buildings_evaluated.geojson"
    if not buildings_path.is_file():
        raise SystemExit("all_buildings_evaluated.geojson not found - run phase2_site_selection.py first.")
    by_id = {}
    for f in json.loads(buildings_path.read_text(encoding="utf-8"))["features"]:
        sid = norm_id((f.get("properties") or {}).get("source_id"))
        if sid:
            by_id[sid] = f

    features, unknown = [], []
    for item in selected:
        item = item if isinstance(item, dict) else {"osm_id": item}
        sid = norm_id(item.get("osm_id") or item.get("id") or item.get("source_id"))
        if sid not in by_id:
            unknown.append(sid)
            continue
        props = {"source_id": sid, "osm_id": sid}
        props.update({f"ai_{k}": v for k, v in item.items() if k not in ("osm_id", "id", "source_id")})
        features.append({"type": "Feature", "geometry": by_id[sid]["geometry"], "properties": props})

    out = run_dir / "arm2_result.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False),
                   encoding="utf-8")
    write_meta(run_dir, arm="arm2", run_id=args.run_id, model=args.model, notes=args.notes,
               created_utc=now_utc(), response_sha256=sha256_of(raw), selected_by_ai=len(selected),
               matched=len(features), unknown_ids=unknown,
               method_notes=answer.get("method_notes"), confidence=answer.get("confidence"))
    print(f"AI selected {len(selected)} buildings: {len(features)} matched, {len(unknown)} unknown IDs")
    if unknown:
        print(f"  unknown: {unknown[:20]}{' …' if len(unknown) > 20 else ''}")
    print(f"Result: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
