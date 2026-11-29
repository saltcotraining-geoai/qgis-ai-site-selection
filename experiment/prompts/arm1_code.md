# Arm 1 — the AI writes the code

<!-- Template. prepare_experiment.py fills in the BRIEF and INVENTORY placeholders.
     Give the FILLED copy (runs/prompts_filled/arm1_code.md) to the AI, unchanged.
     Paste everything below the line. -->

---

You are a GIS developer. Write ONE standalone Python script that uses PyQGIS (QGIS {{QGIS_VERSION}}) to solve the task below. I will run it without QGIS Desktop open, using the Python that comes with QGIS on Linux.

## Task

{{BRIEF}}

## Data

All input layers are GeoPackages in the folder given by the environment variable `DATASET_DIR`. Each file holds one layer with the same name as the file (for example `buildings.gpkg`, layer `buildings`).

{{INVENTORY}}

## Requirements for the script

1. Read the input folder from `os.environ["DATASET_DIR"]` and write the result to the path in `os.environ["OUTPUT_PATH"]`.
2. Initialise QGIS headless (`QgsApplication([], False)`), initialise Processing, and shut QGIS down at the end.
3. Do not modify the input files. Do not use the internet. Do not install packages.
4. Output: a GeoJSON file in EPSG:4326 with the selected building polygons (not points). Keep the original `osm_id` attribute and add `area_sqm` (the footprint area in square metres that you used).
5. Print a short log of each step and the number of buildings remaining after each criterion.

Reply with the complete script in one Python code block, then a short list of the assumptions you made.
