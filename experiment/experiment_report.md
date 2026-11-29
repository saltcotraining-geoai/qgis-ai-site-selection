# AI vs GIS site selection: evaluation report

Generated 2026-11-29T02:22:24+00:00 · ground truth: `criteria_matrix.csv` (4,708 buildings, **9** pass all criteria)

## Results

| Method / run | Model | Selected | Unknown IDs | Valid | Precision | Recall | F1 | Jaccard | MCE overlap |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Boolean (Phase 2) |  | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| MCE (Phase 2b) |  | 9 | 0 | 6 | 67% | 67% | 0.67 | 0.50 | 9 |
| arm1 / run1 | Claude Opus 5.5 | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| arm1 / run2 | Claude Opus 5.5 | no result | | | | | | | |
| arm1 / run2b | Claude Opus 5.5 | no result | | | | | | | |
| arm1 / run2c | Claude Opus 5.5 | no result | | | | | | | |
| arm1 / run3 | Claude Opus 5.5 | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| arm2 / run1 | Claude Opus 5.5 | 7 | 0 | 2 | 29% | 22% | 0.25 | 0.14 | 2 |
| arm2 / run2 | Claude Opus 5.5 | 8 | 0 | 2 | 25% | 22% | 0.23 | 0.13 | 3 |
| arm2 / run3 | Claude Opus 5.5 | 3 | 0 | 2 | 67% | 22% | 0.33 | 0.20 | 0 |
| arm3 / run4 | Claude Opus 5.5 | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| arm3 / run5 | Claude Opus 5.5 | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| arm3 / run6 | Claude Opus 5.5 | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| arm3 / run_cv2_1 | Claude Opus 5.5 | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| arm3 / run_cv2_2 | Claude Opus 5.5 | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| arm3 / run_cv2_3 | Claude Opus 5.5 | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| arm3 / run_g4_1 | Ollama gemma4:latest | no result | | | | | | | |
| arm3 / run_g4_2 | Ollama gemma4:latest | no result | | | | | | | |
| arm3 / run_g4_3 | Ollama gemma4:latest | no result | | | | | | | |
| arm3 / run_g4v2_1 | Ollama gemma4:latest | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| arm3 / run_g4v2_2 | Ollama gemma4:latest | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| arm3 / run_g4v2_3 | Ollama gemma4:latest | 9 | 0 | 9 | 100% | 100% | 1.00 | 1.00 | 6 |
| arm3 / run_l1 | Ollama qwen2.5-coder:3b | no result | | | | | | | |
| arm3 / run_l2 | Ollama qwen2.5-coder:3b | no result | | | | | | | |
| arm3 / run_l3 | Ollama qwen2.5-coder:3b | no result | | | | | | | |
| arm3 / run_q4_1 | Ollama qwen3.5:4b | no result | | | | | | | |
| arm3 / run_q4_2 | Ollama qwen3.5:4b | no result | | | | | | | |
| arm3 / run_q4_3 | Ollama qwen3.5:4b | no result | | | | | | | |

*Valid* = selected buildings that really pass all five criteria. *Precision* = valid ÷ selected. *Recall* = share of the truly suitable buildings that were found.

## Rule violations among the selected buildings

| Method / run | area | school | highway | river | urban |
|---|---:|---:|---:|---:|---:|
| Boolean (Phase 2) | 0 | 0 | 0 | 0 | 0 |
| MCE (Phase 2b) | 0 | 0 | 0 | 3 | 0 |
| arm1 / run1 | 0 | 0 | 0 | 0 | 0 |
| arm1 / run3 | 0 | 0 | 0 | 0 | 0 |
| arm2 / run1 | 2 | 0 | 2 | 5 | 0 |
| arm2 / run2 | 3 | 0 | 0 | 5 | 0 |
| arm2 / run3 | 0 | 1 | 0 | 1 | 0 |
| arm3 / run4 | 0 | 0 | 0 | 0 | 0 |
| arm3 / run5 | 0 | 0 | 0 | 0 | 0 |
| arm3 / run6 | 0 | 0 | 0 | 0 | 0 |
| arm3 / run_cv2_1 | 0 | 0 | 0 | 0 | 0 |
| arm3 / run_cv2_2 | 0 | 0 | 0 | 0 | 0 |
| arm3 / run_cv2_3 | 0 | 0 | 0 | 0 | 0 |
| arm3 / run_g4v2_1 | 0 | 0 | 0 | 0 | 0 |
| arm3 / run_g4v2_2 | 0 | 0 | 0 | 0 | 0 |
| arm3 / run_g4v2_3 | 0 | 0 | 0 | 0 | 0 |

## Consistency of repeated runs

| Arm | Runs | Mean pairwise Jaccard | Sites in every run |
|---|---:|---:|---:|
| arm1 | 2 | 1.00 | 9 |
| arm2 | 3 | 0.08 | 0 |
| arm3 | 9 | 1.00 | 9 |

## Notes per run

**arm1 / run1**

- exit code -11

**arm1 / run2**

- audit: $area depends on the ellipsoid setting; results can differ slightly from planar area.
- exit code -11

**arm1 / run2b**

- exit code 1

**arm1 / run2c**

- exit code 1

**arm1 / run3**

- exit code -11

**arm2 / run1**

- AI estimate of area_sqm: mean error 111.0 (max 251.6) over 7 sites
- AI estimate of dist_school_m: mean error 21.8 (max 43.7) over 7 sites
- AI estimate of dist_highway_m: mean error 192.6 (max 523.6) over 7 sites
- AI estimate of dist_river_m: mean error 353.6 (max 615.6) over 7 sites
- AI's stated confidence: medium, because manual coordinate geometry estimation without code or GIS software introduces slight rounding uncertainty (~15-30 m on distances and ~50-80 sqm on complex polygon areas), particularly for candidates near the 800/1200 sqm area bounds or the 300 m Koornlands River buffer.

**arm2 / run2**

- AI estimate of area_sqm: mean error 142.8 (max 236.7) over 8 sites
- AI estimate of dist_school_m: mean error 75.2 (max 147.2) over 8 sites
- AI estimate of dist_highway_m: mean error 137.8 (max 443.6) over 8 sites
- AI estimate of dist_river_m: mean error 259.2 (max 495.9) over 8 sites
- AI's stated confidence: medium, because manual coordinate projection and visual/geometric estimation from raw GeoJSON vertices without GIS software introduces ~5–10% variance on boundary area thresholds (near 800 or 1200 sqm) and ~15–30 m variance on edge-to-edge distances (notably 207186712 near the 300 m Koornlands River buffer).

**arm2 / run3**

- AI estimate of area_sqm: mean error 54.1 (max 104.3) over 3 sites
- AI estimate of dist_school_m: mean error 250.2 (max 253.4) over 3 sites
- AI estimate of dist_highway_m: mean error 15.7 (max 36.2) over 3 sites
- AI estimate of dist_river_m: mean error 109.0 (max 193.9) over 3 sites
- AI's stated confidence: medium, because manual coordinate-to-metre conversions and shoelace area approximations on multi-vertex polygons without GIS software carry a ~5-10% margin of error near threshold boundaries.

**arm3 / run4**

- setting main_highway_classes: AI ['trunk', 'trunk_link', 'primary'] vs reference ['motorway', 'motorway_link', 'trunk', 'trunk_link', 'primary', 'primary_link']

**arm3 / run5**

- setting main_highway_classes: AI ['trunk', 'trunk_link', 'primary'] vs reference ['motorway', 'motorway_link', 'trunk', 'trunk_link', 'primary', 'primary_link']

**arm3 / run6**

- setting main_highway_classes: AI ['trunk', 'trunk_link', 'primary'] vs reference ['motorway', 'motorway_link', 'trunk', 'trunk_link', 'primary', 'primary_link']

**arm3 / run_cv2_1**

- setting main_highway_classes: AI ['trunk', 'trunk_link', 'primary'] vs reference ['motorway', 'motorway_link', 'trunk', 'trunk_link', 'primary', 'primary_link']

**arm3 / run_cv2_2**

- setting main_highway_classes: AI ['trunk', 'trunk_link', 'primary'] vs reference ['motorway', 'motorway_link', 'trunk', 'trunk_link', 'primary', 'primary_link']

**arm3 / run_cv2_3**

- setting main_highway_classes: AI ['trunk', 'trunk_link', 'primary'] vs reference ['motorway', 'motorway_link', 'trunk', 'trunk_link', 'primary', 'primary_link']

**arm3 / run_g4_1**

- setting urban_relation: AI 'intersects or within' vs reference 'intersects'
- invalid setting: urban_relation must be 'intersects' or 'within' (got 'intersects or within')

**arm3 / run_g4_2**

- setting urban_relation: AI 'intersects or within' vs reference 'intersects'
- setting main_highway_classes: AI ['trunk', 'trunk_link', 'primary'] vs reference ['motorway', 'motorway_link', 'trunk', 'trunk_link', 'primary', 'primary_link']
- invalid setting: No valid JSON object found in the AI answer (0 characters): the file is EMPTY - the reply was not pasted/saved.

**arm3 / run_g4_3**

- setting main_highway_classes: AI ['trunk', 'trunk_link', 'primary'] vs reference ['motorway', 'motorway_link', 'trunk', 'trunk_link', 'primary', 'primary_link']
- setting urban_relation: AI 'intersects or within' vs reference 'intersects'
- invalid setting: No valid JSON object found in the AI answer (0 characters): the file is EMPTY - the reply was not pasted/saved.

**arm3 / run_g4v2_3**

- setting main_highway_classes: AI ['trunk', 'trunk_link', 'primary'] vs reference ['motorway', 'motorway_link', 'trunk', 'trunk_link', 'primary', 'primary_link']

**arm3 / run_l1**

- setting river_classes: AI ['river'] vs reference []
- setting urban_relation: AI 'intersects or within' vs reference 'intersects'
- invalid setting: urban_relation must be 'intersects' or 'within' (got 'intersects or within')

**arm3 / run_l2**

- setting river_classes: AI ['river'] vs reference []
- setting urban_relation: AI 'intersects or within' vs reference 'intersects'
- invalid setting: urban_relation must be 'intersects' or 'within' (got 'intersects or within')

**arm3 / run_l3**

- setting river_classes: AI ['river'] vs reference []
- setting urban_relation: AI 'intersects or within' vs reference 'intersects'
- invalid setting: urban_relation must be 'intersects' or 'within' (got 'intersects or within')

**arm3 / run_q4_1**

- invalid setting: No valid JSON object found in the AI answer (2 characters): the file is EMPTY - the reply was not pasted/saved.

**arm3 / run_q4_2**

- setting urban_relation: AI 'intersects or within' vs reference 'intersects'
- invalid setting: No valid JSON object found in the AI answer (2 characters): the file is EMPTY - the reply was not pasted/saved.

**arm3 / run_q4_3**

- invalid setting: No valid JSON object found in the AI answer (2 characters): the file is EMPTY - the reply was not pasted/saved.


## How to read this

- Boolean must score 100 % on everything; if not, the ground truth and Phase 2 disagree (see Phase 2 STEP M).
- MCE violations are expected: MCE lets a strong factor compensate a weak one. That is a method choice, not an error.
- An AI arm with unknown IDs or violations produced results that look plausible but break the brief.
- High consistency with low precision means the AI is reliably wrong; low consistency means results depend on the run.
- Report the model, date, prompt file and whether code execution was on, for every run.
