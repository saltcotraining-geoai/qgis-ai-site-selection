# Arm 2 diagnosis: the AI's estimates vs the measured values

Generated 2026-11-14T14:19:30+00:00 · ground truth: `criteria_matrix.csv` (9 truly suitable buildings).

**flip** = the AI's estimate and the measured value fall on different sides of the rule's threshold, which is where an estimation error becomes a wrong decision.

## Run `run1` (Claude Opus 5.5)

Notes: incognito; packet 700-1300, urban margin 50 m; files referenced as 'sources'; no code shown  
AI's stated confidence: medium, because manual coordinate geometry estimation without code or GIS software introduces slight rounding uncertainty (~15-30 m on distances and ~50-80 sqm on complex polygon areas), particularly for candidates near the 800/1200 sqm area bounds or the 300 m Koornlands River buffer.

### Buildings the AI selected

| osm_id | area AI / real (800–1200 m²) | school AI / real (≤ 1000 m) | highway AI / real (> 100 m) | river AI / real (> 300 m) | real verdict |
|---|---|---|---|---|---|
| 195567551 | 980 / 728 (+252) **flip** | 250 / 265 (-15) | 155 / 89 (+66) **flip** | 405 / 83 (+322) **flip** | ✘ area 728 m² outside 800–1200; highway 89 m ≤ 100 m; river 83 m ≤ 300 m |
| 195567793 | 1,150 / 1,030 (+120) | 205 / 161 (+44) | 270 / 223 (+47) | 325 / 41 (+284) **flip** | ✘ river 41 m ≤ 300 m |
| 195567920 | 1,030 / 1,240 (-210) **flip** | 440 / 429 (+11) | 345 / 301 (+44) | 320 / 95 (+225) **flip** | ✘ area 1,240 m² outside 800–1200; river 95 m ≤ 300 m |
| 201083998 | 1,080 / 943 (+137) | 80 / 66 (+14) | 1,050 / 541 (+509) | 1,350 / 734 (+616) | ✔ passes all |
| 204667822 | 920 / 902 (+18) | 0 / 0 (+0) | 1,180 / 656 (+524) | 1,480 / 904 (+576) | ✔ passes all |
| 206278785 | 1,060 / 1,025 (+35) | 280 / 252 (+28) | 240 / 176 (+64) | 320 / 23 (+297) **flip** | ✘ river 23 m ≤ 300 m |
| 208063323 | 950 / 945 (+5) | 115 / 74 (+41) | 130 / 35 (+95) **flip** | 395 / 239 (+156) **flip** | ✘ highway 35 m ≤ 100 m; river 239 m ≤ 300 m |

### Truly suitable buildings the AI missed (7)

| osm_id | area | school | highway | river | closest call |
|---|---:|---:|---:|---:|---|
| 190726002 | 941 | 933 | 572 | 356 | river (56 from the limit) |
| 194740312 | 842 | 283 | 871 | 383 | area (42 from the limit) |
| 194902376 | 911 | 0 | 1,190 | 846 | area (111 from the limit) |
| 195204798 | 901 | 863 | 513 | 351 | river (51 from the limit) |
| 197350933 | 848 | 475 | 138 | 467 | highway (38 from the limit) |
| 198034623 | 869 | 132 | 785 | 426 | area (69 from the limit) |
| 207293911 | 1,149 | 193 | 746 | 333 | river (33 from the limit) |

## Run `run3` (Claude Opus 5.5)

Notes: incognito; packet 700-1300, urban margin 50 m  
AI's stated confidence: medium, because manual coordinate-to-metre conversions and shoelace area approximations on multi-vertex polygons without GIS software carry a ~5-10% margin of error near threshold boundaries.

### Buildings the AI selected

| osm_id | area AI / real (800–1200 m²) | school AI / real (≤ 1000 m) | highway AI / real (> 100 m) | river AI / real (> 300 m) | real verdict |
|---|---|---|---|---|---|
| 190726002 | 980 / 941 (+39) | 680 / 933 (-253) | 580 / 572 (+8) | 440 / 356 (+84) | ✔ passes all |
| 195204798 | 920 / 901 (+19) | 610 / 863 (-253) | 510 / 513 (-3) | 400 / 351 (+49) | ✔ passes all |
| 195861502 | 960 / 856 (+104) | 780 / 1,024 (-244) **flip** | 760 / 796 (-36) | 340 / 146 (+194) **flip** | ✘ school 1,024 m > 1000 m; river 146 m ≤ 300 m |

### Truly suitable buildings the AI missed (7)

| osm_id | area | school | highway | river | closest call |
|---|---:|---:|---:|---:|---|
| 194740312 | 842 | 283 | 871 | 383 | area (42 from the limit) |
| 194902376 | 911 | 0 | 1,190 | 846 | area (111 from the limit) |
| 197350933 | 848 | 475 | 138 | 467 | highway (38 from the limit) |
| 198034623 | 869 | 132 | 785 | 426 | area (69 from the limit) |
| 201083998 | 943 | 66 | 541 | 734 | area (143 from the limit) |
| 204667822 | 902 | 0 | 656 | 904 | area (102 from the limit) |
| 207293911 | 1,149 | 193 | 746 | 333 | river (33 from the limit) |

## Summary: the error budget of reasoning without GIS

MAE = mean absolute error of the AI's estimates for the buildings it selected. Bias = mean signed error (+ means the AI over-estimated).

| run | selected | correct | missed | area MAE / bias / flips | school MAE / bias / flips | highway MAE / bias / flips | river MAE / bias / flips |
|---|---:|---:|---:|---|---|---|---|
| run1 | 7 | 2 | 7 | 111 / +51 / 2 | 22 / +18 / 0 | 193 / +193 / 2 | 354 / +354 / 5 |
| run3 | 3 | 2 | 7 | 54 / +54 / 0 | 250 / -250 / 1 | 16 / -10 / 0 | 109 / +109 / 1 |
