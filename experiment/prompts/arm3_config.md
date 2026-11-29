# Arm 3 — hybrid: the AI writes the settings, PyQGIS calculates

<!-- Template. prepare_experiment.py fills in the BRIEF and INVENTORY placeholders.
     Give the FILLED copy (runs/prompts_filled/arm3_config.md) to the AI.
     Save its JSON answer and run:  run_arm3.py --config <answer file> --run-id <id>
     Paste everything below the line. -->

---

You configure a site-selection engine that is already written and tested (PyQGIS). Do not calculate any result yourself and do not write code. Translate the request below into the engine's settings.

## Request

{{BRIEF}}

## Data available to the engine

{{INVENTORY}}

## Settings format

Reply with ONE JSON object and nothing else, using exactly these keys:

```json
{
  "criteria": {
    "min_area_sqm": 0,
    "max_area_sqm": 0,
    "school_distance_m": 0,
    "highway_exclusion_m": 0,
    "main_highway_classes": ["..."],
    "river_exclusion_m": 0,
    "river_classes": ["optional: waterway values that count as a river; [] = every waterway"],
    "urban_relation": "intersects"
  },
  "analysis": {
    "analysis_crs": "auto, or a projected EPSG code in metres such as EPSG:32734"
  },
  "fields": {
    "highway": "name of the road-class attribute",
    "waterway": "name of the river-class attribute"
  },
  "assumptions": ["anything you had to interpret"]
}
```

urban_relation must be exactly one word: "intersects" or "within". Choose the one that matches the request.

Use only `highway` and `waterway` values that exist in the layers listed above (check their attribute values first).
