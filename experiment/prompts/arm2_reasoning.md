# Arm 2 — the AI reasons directly (no GIS software)

<!-- Template. prepare_experiment.py fills in the BRIEF and INVENTORY placeholders.
     Attach the packet files from runs/arm2_packet/ to the chat together with
     the FILLED copy (runs/prompts_filled/arm2_reasoning.md).
     Paste everything below the line. Use a chat WITHOUT code execution if you
     want to test pure reasoning; note in run_meta which you used. -->

---

You are a spatial analyst. Do not write or run code and do not use GIS software. Use only the attached files and your own reasoning.

## Task

{{BRIEF}}

## Attached files (GeoJSON, longitude/latitude, EPSG:4326)

- `buildings_candidates.geojson`: building footprints to evaluate (each has `osm_id`).
- `schools.geojson`, `roads.geojson` (with `highway`), `rivers.geojson` (with `waterway`), `urban.geojson`.
- Roads and rivers were already filtered on their attribute tables to the classes the rules use
  (see `packet_info.json`): check the `highway` / `waterway` values before measuring anything.

The reference layers are clipped to the area around the candidate buildings (features farther away cannot affect any rule) and lightly simplified (edges moved by a few metres at most). `urban.geojson` holds only the urban area within a few tens of metres of the candidate buildings: that is all rule 5 needs, because it only asks whether a footprint touches or lies inside it.

For reference, this is the full dataset the files were taken from:

{{INVENTORY}}

## Answer format

Reply with ONE JSON object and nothing else:

```json
{
  "selected": [
    {"osm_id": "123456", "area_sqm": 950, "dist_school_m": 420, "dist_highway_m": 180, "dist_river_m": 650, "reason": "short reason"}
  ],
  "method_notes": "how you estimated areas and distances",
  "confidence": "low | medium | high, and why"
}
```

List only buildings that meet ALL five conditions. Give your own estimates for the numbers.
