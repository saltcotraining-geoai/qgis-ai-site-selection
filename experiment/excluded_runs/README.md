# Runs set aside

These runs are kept for transparency but are **not** in `experiment_report.md`. `evaluate.py` only reads `experiment/runs/`.

| Run | Why it was set aside | Replaced by |
|---|---|---|
| `arm2/run2_pastemixup` | The saved "AI reply" is byte-identical to the arm 1 run 3 script: a copy/paste mix-up, not a real arm 2 answer. `assumptions_pasted.txt` is the text that came with it. | `runs/arm2/run2` (fresh chat, 27 Nov 2026) |
| `arm3/run1`, `run2`, `run3` | All three replies are byte-identical and were processed seconds apart, so we could not show they came from three separate chats. Their results (9 of 9) are not counted. | `runs/arm3/run4`, `run5`, `run6` (verified fresh chats) |
