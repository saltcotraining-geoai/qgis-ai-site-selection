# Arm 2 — the AI reasons directly (no GIS software)

<!-- Template. prepare_experiment.py fills in the BRIEF and INVENTORY placeholders.
     Attach the packet files from runs/arm2_packet/ to the chat together with
     the FILLED copy (runs/prompts_filled/arm2_reasoning.md).
     Paste everything below the line. Use a chat WITHOUT code execution if you
     want to test pure reasoning; note in run_meta which you used. -->

---

You are a spatial analyst. Do not write or run code and do not use GIS software. Use only the attached files and your own reasoning.

## Task

Find existing building footprints that could host a new community facility.
A building is suitable only if ALL of these are true:

1. Its footprint area is between 800 and 1200 square metres.
2. It is within 1000 metres of a school.
3. It is more than 100 metres from a main highway (OSM highway = motorway, motorway_link, trunk, trunk_link, primary, primary_link).
4. It is more than 300 metres from a river (any waterway).
5. It lies in the mapped urban area (touching or overlapping counts).

Distances are measured from the edge of the building footprint. Use metres, not degrees.

## Attached files (GeoJSON, longitude/latitude, EPSG:4326)

- `buildings_candidates.geojson`: building footprints to evaluate (each has `osm_id`).
- `schools.geojson`, `roads.geojson` (with `highway`), `rivers.geojson` (with `waterway`), `urban.geojson`.
- Roads and rivers were already filtered on their attribute tables to the classes the rules use
  (see `packet_info.json`): check the `highway` / `waterway` values before measuring anything.

The reference layers are clipped to the area around the candidate buildings (features farther away cannot affect any rule) and lightly simplified (edges moved by a few metres at most). `urban.geojson` holds only the urban area within a few tens of metres of the candidate buildings: that is all rule 5 needs, because it only asks whether a footprint touches or lies inside it.

For reference, this is the full dataset the files were taken from:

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
