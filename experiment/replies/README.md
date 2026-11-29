# Raw AI replies

The text each AI returned, as saved before it was run or scored. Each run's own folder under `runs/` keeps a copy (`ai_script.py` or `ai_response.txt`) next to its `run_meta.json`.

- `arm1_run*.py`, `arm1_run*_assumptions.txt`: approach 1 scripts and the assumptions the AI listed. `arm1_run2_v1.py` and `arm1_run2_v1c.py` are the two fixes the AI wrote after we pasted the error back (runs `run2b`, `run2c`).
- `arm2_run*.txt`: approach 2 answers.
- `arm3_run*.txt`: approach 3 settings. `cv2` = Claude on prompt v2, `g4` / `g4v2` = gemma4 on prompt v1 / v2, `l` = qwen2.5-coder 3B, `q4` = qwen3.5 4B.

`arm3_run_g4_2.txt` and `arm3_run_g4_3.txt` are empty: they were overwritten by an accidental re-run on 28 Nov 2026. The failure they recorded is still in `runs/arm3/run_g4_2/run_meta.json` and `run_g4_3/run_meta.json` (`config_diff`: `urban_relation` = "intersects or within"). The `run_q4` files hold an empty reply: that model returned nothing.
