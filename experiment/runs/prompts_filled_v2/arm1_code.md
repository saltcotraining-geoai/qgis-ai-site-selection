# Arm 1 — the AI writes the code

<!-- Template. prepare_experiment.py fills in the BRIEF and INVENTORY placeholders.
     Give the FILLED copy (runs/prompts_filled/arm1_code.md) to the AI, unchanged.
     Paste everything below the line. -->

---

You are a GIS developer. Write ONE standalone Python script that uses PyQGIS (QGIS 3.40 LTR) to solve the task below. I will run it without QGIS Desktop open, using the Python that comes with QGIS on Linux.

## Task

Find existing building footprints that could host a new community facility.
A building is suitable only if ALL of these are true:

1. Its footprint area is between 800 and 1200 square metres.
2. It is within 1000 metres of a school.
3. It is more than 100 metres from a main highway (OSM highway = motorway, motorway_link, trunk, trunk_link, primary, primary_link).
4. It is more than 300 metres from a river (any waterway).
5. It lies in the mapped urban area (touching or overlapping counts).

Distances are measured from the edge of the building footprint. Use metres, not degrees.

## Data

All input layers are GeoPackages in the folder given by the environment variable `DATASET_DIR`. Each file holds one layer with the same name as the file (for example `buildings.gpkg`, layer `buildings`).

| File / layer | Geometry | CRS | Features | Fields |
|---|---|---|---:|---|
| buildings.gpkg / buildings | MULTIPOLYGON | EPSG:32734 | 4,708 | fid, full_id, osm_id, osm_type, building, healthcare:speciality, operator, height, internet_access:fee, layer, man_made, sport, level, addr:erf, old_name, building:roof, opening_hours, description, wikidata, name:en, addr:housenumber:source, name:af, email, service_times, fax … |
| schools.gpkg / schools | MULTIPOLYGON | EPSG:32734 | 4 | fid, full_id, osm_id, osm_type, amenity, building, building:levels, building:walls, name, website, name:af |
| roads.gpkg / roads | MULTILINESTRING | EPSG:32734 | 716 | fid, full_id, osm_id, osm_type, highway, lanes, maxspeed, oneway, ref, surface, name, embankment, maxweight, destination:backward, destination:forward, destination:ref:backward, destination:symbol:forward, cutting, access, hgv, foot, sac_scale, name:af, lanes:backward, lanes:forward … |
| rivers.gpkg / rivers | MULTILINESTRING | EPSG:32734 | 6 | fid, full_id, osm_id, osm_type, name, name_af, name_en, waterway, boat, wikipedia |
| urban.gpkg / urban | MULTIPOLYGON | EPSG:32734 | 3 | fid, AG_CAD_ID, SG_CODE, ERF_NO, PORTION, MIN_REGION, MAJ_REGION, X, Y, AREA_TABLE, AG_SGTN_ID, SGTOWN, AG_SGAD_ID, SGADMIN, AG_SUB_ID, AG_SUB_CDE, SUBURB, AG_TOWN_ID, TOWN, AG_MUN_ID, MUNIC, AG_PROV_ID, PROVINCE, SOURCE, UPDATED |

`buildings.amenity` values: restaurant (12), place_of_worship (7), bank (5), fuel (3), social_facility (2), school (2), police (2), library (2), pub (1), morgue (1), fire_station (1), doctors (1), cafe (1), atm (1), arts_centre (1)

`buildings.building` values: yes (4425), house (232), greenhouse (19), shed (5), retail (5), roof (4), hospital (4), church (3), hangar (2), garage (2), toilets (1), telephone_exchange (1), residential (1), hut (1), hotel (1)

`schools.amenity` values: school (4)

`schools.building` values:  (3), yes (1)

`roads.highway` values: residential (268), track (132), service (87), unclassified (76), trunk (57), tertiary (34), path (32), primary (12), footway (10), trunk_link (5), secondary (2), road (1)

`rivers.waterway` values: river (6)

## Requirements for the script

1. Read the input folder from `os.environ["DATASET_DIR"]` and write the result to the path in `os.environ["OUTPUT_PATH"]`.
2. Initialise QGIS headless (`QgsApplication([], False)`), initialise Processing, and shut QGIS down at the end.
3. Do not modify the input files. Do not use the internet. Do not install packages.
4. Output: a GeoJSON file in EPSG:4326 with the selected building polygons (not points). Keep the original `osm_id` attribute and add `area_sqm` (the footprint area in square metres that you used).
5. Print a short log of each step and the number of buildings remaining after each criterion.

Reply with the complete script in one Python code block, then a short list of the assumptions you made.
