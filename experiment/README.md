# AI vs GIS site selection: the three-arm experiment

The question: **can an AI produce site-selection results that are as correct, explainable and reproducible as a tested GIS workflow, and in which way of working?**

Every arm gets the same data, the same five criteria and the same data description. Every result is checked against the same ground truth: Phase 2's criteria matrix, which records every building's measured area and distances.

| Arm | What the AI does | What we measure |
|---|---|---|
| **1. AI writes the code** | Writes a PyQGIS script from a prompt; we run it | Does it run? Does it reproject, measure in metres, use the right predicates and road classes? Which buildings does it select? |
| **2. AI reasons directly** | Reads GeoJSON files and picks buildings without running any GIS | Invented IDs, rule violations, and how far its area/distance estimates are from the measured values |
| **3. Hybrid** | Turns the request into engine settings; the tested PyQGIS engine calculates | Did it translate the request correctly (setting by setting)? The result should then match the Boolean result exactly |
| Reference | Boolean (Phase 2) and MCE (Phase 2b) | Boolean should score 100%. MCE shows deliberate trade-offs. |

## Fairness rules

1. All arms use the same filled prompts, unchanged. `prepare_experiment.py` writes them to `runs/prompts_filled/`; the exact prompts used in v3.0.0 are kept in `runs/prompts_filled_v1/` and `runs/prompts_filled_v2/` (see *Prompt versions* below).
2. **Never fix AI output by hand.** "It did not run" or "invalid settings" are results. If you retry, use a new run ID and say so in `--notes`.
3. Run each arm **at least 3 times** in fresh chats, each with its own run ID (for example `mine_1`, `mine_2`, `mine_3`; don't reuse the IDs already in `runs/`). This measures consistency.
4. For every run, record the model and version, the date, and whether code execution or file tools were on. The runners save this in `run_meta.json`.
5. **Arm 2's packet is reduced so the AI can read all of it.** Many chat apps only *search* large attachments, so a packet that's too big makes arm 2 unfair. The packet contains:
   - only buildings with a footprint between 700 and 1,300 m² (every Boolean result lies inside that range): 40 candidates in the v3.0.0 run
   - reference layers clipped to the candidates' area plus 1.5 km (larger than the biggest rule, 1,000 m), simplified at 5 m, with coordinates rounded to about 1 m

   The settings and token counts are in `packet_info.json`; aim for under about 60k tokens.

## Steps

Run everything from the project folder with the QGIS Python (`/usr/bin/python3` on your Linux machine).

```bash
# 0. Prepared data, ground truth and references
python3 phase0_prepare_data.py        # study area, CRS, fix, clip - every arm uses this same data
python3 phase2_site_selection.py      # writes criteria_matrix.csv + all_buildings_evaluated.geojson
python3 phase2b_mce.py                # optional: MCE reference

# 1. Describe the data and fill the prompts
python3 experiment/prepare_experiment.py

# 2. Arm 1: paste runs/prompts_filled/arm1_code.md into the AI, save its script as experiment/replies/arm1_mine_1.py
python3 experiment/run_arm1.py --script experiment/replies/arm1_mine_1.py --run-id mine_1 --model "<model + version>"
#    (shows a code audit first and asks before running - read the script!)

# 3. Arm 2: build the packet, attach its files + arm2_reasoning.md, save the reply as experiment/replies/arm2_mine_1.txt
python3 experiment/prepare_arm2_packet.py
python3 experiment/ingest_arm2.py --response experiment/replies/arm2_mine_1.txt --run-id mine_1 --model "<model>" --notes "no code execution"

# 4. Arm 3: paste arm3_config.md into the AI, save the reply as experiment/replies/arm3_mine_1.txt
python3 experiment/run_arm3.py --config experiment/replies/arm3_mine_1.txt --run-id mine_1 --model "<model>"

# 5. Evaluate everything found under experiment/runs/
python3 experiment/evaluate.py
```

### Offline models (Ollama)

Approach 3 works with a local model too. Each `ollama run` starts with no memory of the last one, so every run is a fresh chat:

```bash
sed -n '/^---$/,$p' experiment/runs/prompts_filled/arm3_config.md | tail -n +2 > /tmp/arm3_prompt.txt
ollama run gemma4 --hidethinking "$(cat /tmp/arm3_prompt.txt)" > experiment/replies/arm3_run_mine_1.txt
python3 experiment/run_arm3.py --config experiment/replies/arm3_run_mine_1.txt --run-id run_mine_1 --model "Ollama gemma4" --notes "local CPU"
```

For approach 2, raise the context window first (for example `num_ctx 32768`): the packet is about 18,000 tokens, and a small default window silently drops most of it.

## Results in v3.0.0 (28 Nov 2026)

Answer key: 9 of 4,708 buildings (Phase 2 criteria matrix). Full table: `experiment_report.md`.

| Approach | Model | Prompt | Runs | Result |
|---|---|---|---|---|
| 1. AI writes code | Claude Opus 5.5 | v1 | 3 fresh + 2 with error feedback | 2 of 3 fresh runs: 9 of 9. Run 2 used an output `native:extractwithindistance` doesn't have (`NON_MATCHING`); both feedback fixes failed |
| 2. AI estimates | Claude Opus 5.5 | v1 | 3 | 2 valid sites each run (precision 25–67 %, recall 22 %); no building in all three runs; distance errors up to 616 m |
| 3. AI writes settings | Claude Opus 5.5 | v1 | 3 | 9 of 9 every run |
| 3. AI writes settings | Claude Opus 5.5 | v2 | 3 | 9 of 9 every run |
| 3. AI writes settings | gemma4 (Ollama, 8-core CPU, no GPU) | v1 | 3 | stopped by the validator: copied the placeholder `"intersects or within"` |
| 3. AI writes settings | gemma4 | v2 | 3 | 9 of 9 every run, about 5 min each |
| 3. AI writes settings | qwen2.5-coder 3B, qwen3.5 4B | v1 | 3 each | stopped by the validator, or no reply |

Limits: one town, one cloud model, three runs per condition.

### Prompt versions

- **v1** (`runs/prompts_filled_v1/`): the original prompts.
- **v2** (`runs/prompts_filled_v2/`): approach 3 only. The settings template showed `"urban_relation": "intersects or within"` as a placeholder, which small models copied word for word. v2 shows `"intersects"` and adds one line: *urban_relation must be exactly one word: "intersects" or "within"*. Note that the example value is also the right answer here, so for gemma4 choosing and copying look the same on that field. `prompts/arm3_config.md` is now v2.

Run IDs say which prompt was used: `cv2_*` and `g4v2_*` are v2; all others are v1.

### What is in this folder

- `runs/`: one folder per run, with the AI's reply or script, `run_meta.json` and the result layer. Files the engine regenerates (criteria matrix, analysis layers, maps) are left out; re-run `run_arm3.py` to rebuild them.
- `replies/`: the raw replies as saved (see its README).
- `excluded_runs/`: runs set aside, and why (see its README).

## What you get

- **`experiment_report.md`**:
  - a results table (selected, invented IDs, valid, precision, recall, F1, Jaccard, MCE overlap)
  - rule violations per criterion
  - consistency of repeated runs
  - notes for each run: code-audit warnings, settings that differ from the reference, the AI's own estimate errors and stated confidence
- **`experiment_sites.csv`**: one row per building that any method selected, showing who selected it, its measured values, and why it fails, if it does.
- **`experiment_summary.json`**: everything above in machine-readable form.

### How to read the numbers

- **Precision**: of the buildings the AI chose, how many really meet all five rules.
- **Recall**: of the buildings that really meet the rules, how many it found.
- **Unknown IDs**: buildings that don't exist in the data, so they were invented or mistyped.
- **Consistency**: whether repeated runs pick the same sites. Consistently wrong and inconsistent are different problems.

## Using it in class

| Activity | Arm | Discussion question |
|---|---|---|
| Read the code audit together | 1 | Did the AI measure in degrees? Why does `$area` differ from `area($geometry)`? |
| Compare the AI's estimates with the measured values | 2 | Why is a confident answer not a correct answer? |
| Look at the setting differences | 3 | Which words in the brief did the AI misread? |
| Map `experiment_sites.csv` in QGIS | all | Where are the AI's mistakes, and are they near a threshold? |

These activities also match the planned blog posts: *Prompt patterns that produce working PyQGIS* (arm 1), *What LLMs can and cannot do for GIS* (arm 2), and the design of the SALTCO GeoAI application (arm 3).

## Files

| File | Needs QGIS? | Purpose |
|---|---|---|
| `exp_common.py` | no | Shared helpers: ID matching, JSON extraction from AI replies, run metadata |
| `prepare_experiment.py` | no | Data inventory (reads the GeoPackages as SQLite) and filled prompts |
| `prompts/*.md` | – | Prompt templates. Edit these, then re-run `prepare_experiment.py`. |
| `run_arm1.py` | runs the AI's script with the QGIS Python | Code audit, confirmation, run, log |
| `prepare_arm2_packet.py` | yes | GeoJSON packet for arm 2 |
| `ingest_arm2.py` | no | The AI's JSON answer → map layer, plus a list of invented IDs |
| `run_arm3.py` | runs Phase 2 | Validates the AI's settings, records differences, runs the engine |
| `evaluate.py` | no | Independent check against the ground truth and the report |
