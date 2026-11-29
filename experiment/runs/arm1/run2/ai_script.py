import os
import sys

# Ensure QGIS Python plugins path (where `processing` lives) is on sys.path
for prefix in (os.environ.get("QGIS_PREFIX_PATH", "/usr"), "/usr", "/usr/local"):
    plugin_path = os.path.join(prefix, "share", "qgis", "python", "plugins")
    if os.path.isdir(plugin_path) and plugin_path not in sys.path:
        sys.path.insert(0, plugin_path)

from qgis.core import (
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsField,
    QgsFields,
    QgsFeature,
    QgsProcessingFeedback,
    QgsProject,
    QgsVectorFileWriter,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QMetaType
import processing
from processing.core.Processing import Processing


def load_gpkg_layer(dataset_dir: str, name: str) -> QgsVectorLayer:
    uri = f"{os.path.join(dataset_dir, f'{name}.gpkg')}|layername={name}"
    layer = QgsVectorLayer(uri, name, "ogr")
    if not layer.isValid():
        raise RuntimeError(f"Failed to load layer '{name}' from {uri}")
    return layer


def run_alg(alg_id: str, params: dict, feedback: QgsProcessingFeedback) -> QgsVectorLayer:
    result = processing.run(alg_id, params, feedback=feedback)
    out = result["OUTPUT"]
    if not isinstance(out, QgsVectorLayer) or not out.isValid():
        raise RuntimeError(f"Algorithm '{alg_id}' did not return a valid vector layer.")
    return out


def main() -> None:
    dataset_dir = os.environ.get("DATASET_DIR")
    output_path = os.environ.get("OUTPUT_PATH")
    if not dataset_dir:
        raise EnvironmentError("Environment variable DATASET_DIR is not set.")
    if not output_path:
        raise EnvironmentError("Environment variable OUTPUT_PATH is not set.")

    # Initialize headless QGIS and Processing
    QgsApplication.setPrefixPath(os.environ.get("QGIS_PREFIX_PATH", "/usr"), True)
    qgs = QgsApplication([], False)
    qgs.initQgis()
    Processing.initialize()

    feedback = QgsProcessingFeedback()

    try:
        print("Step 0: Loading input layers...")
        buildings = load_gpkg_layer(dataset_dir, "buildings")
        schools = load_gpkg_layer(dataset_dir, "schools")
        roads = load_gpkg_layer(dataset_dir, "roads")
        rivers = load_gpkg_layer(dataset_dir, "rivers")
        urban = load_gpkg_layer(dataset_dir, "urban")
        print(f"  Initial buildings count: {buildings.featureCount()}")

        # Step 1: Add planar area in square metres (EPSG:32734 uses metres) and filter 800..1200 sqm
        print("Step 1: Filtering buildings with footprint area between 800 and 1200 m²...")
        buildings_with_area = run_alg(
            "native:fieldcalculator",
            {
                "INPUT": buildings,
                "FIELD_NAME": "area_sqm",
                "FIELD_TYPE": 0,  # Double / Float
                "FIELD_LENGTH": 20,
                "FIELD_PRECISION": 4,
                "FORMULA": "$area",
                "OUTPUT": "memory:",
            },
            feedback,
        )
        step1 = run_alg(
            "native:extractbyexpression",
            {
                "INPUT": buildings_with_area,
                "EXPRESSION": '"area_sqm" >= 800 AND "area_sqm" <= 1200',
                "OUTPUT": "memory:",
            },
            feedback,
        )
        print(f"  Buildings remaining after Step 1 (area 800–1200 m²): {step1.featureCount()}")

        # Step 2: Within 1000 metres of a school (edge-to-edge distance <= 1000 m)
        print("Step 2: Filtering buildings within 1000 m of a school...")
        step2 = run_alg(
            "native:extractwithindistance",
            {
                "INPUT": step1,
                "REFERENCE": schools,
                "DISTANCE": 1000.0,
                "OUTPUT": "memory:",
            },
            feedback,
        )
        print(f"  Buildings remaining after Step 2 (<= 1000 m from school): {step2.featureCount()}")

        # Step 3: More than 100 metres from a main highway
        print("Step 3: Filtering buildings more than 100 m from a main highway...")
        main_highways = run_alg(
            "native:extractbyexpression",
            {
                "INPUT": roads,
                "EXPRESSION": (
                    "\"highway\" IN ('motorway', 'motorway_link', "
                    "'trunk', 'trunk_link', 'primary', 'primary_link')"
                ),
                "OUTPUT": "memory:",
            },
            feedback,
        )
        # Extract buildings NOT within 100 m (i.e., edge-to-edge distance > 100 m)
        step3 = run_alg(
            "native:extractwithindistance",
            {
                "INPUT": step2,
                "REFERENCE": main_highways,
                "DISTANCE": 100.0,
                "OUTPUT": "TEMPORARY_OUTPUT",
                "NON_MATCHING": "memory:",
            },
            feedback,
        )
        # Re-run cleanly capturing NON_MATCHING explicitly
        res3 = processing.run(
            "native:extractwithindistance",
            {
                "INPUT": step2,
                "REFERENCE": main_highways,
                "DISTANCE": 100.0,
                "OUTPUT": "TEMPORARY_OUTPUT",
                "NON_MATCHING": "memory:",
            },
            feedback=feedback,
        )
        step3 = res3["NON_MATCHING"]
        print(f"  Buildings remaining after Step 3 (> 100 m from main highway): {step3.featureCount()}")

        # Step 4: More than 300 metres from a river (any waterway)
        print("Step 4: Filtering buildings more than 300 m from a river/waterway...")
        waterways = run_alg(
            "native:extractbyexpression",
            {
                "INPUT": rivers,
                "EXPRESSION": '"waterway" IS NOT NULL AND trim("waterway") <> \'\'',
                "OUTPUT": "memory:",
            },
            feedback,
        )
        res4 = processing.run(
            "native:extractwithindistance",
            {
                "INPUT": step3,
                "REFERENCE": waterways,
                "DISTANCE": 300.0,
                "OUTPUT": "TEMPORARY_OUTPUT",
                "NON_MATCHING": "memory:",
            },
            feedback=feedback,
        )
        step4 = res4["NON_MATCHING"]
        print(f"  Buildings remaining after Step 4 (> 300 m from waterway): {step4.featureCount()}")

        # Step 5: Lies in the mapped urban area (touching or overlapping counts -> intersects)
        print("Step 5: Filtering buildings intersecting the mapped urban area...")
        step5 = run_alg(
            "native:extractbylocation",
            {
                "INPUT": step4,
                "PREDICATE": [0],  # 0 = intersects (includes within, overlaps, touches)
                "INTERSECT": urban,
                "OUTPUT": "memory:",
            },
            feedback,
        )
        print(f"  Buildings remaining after Step 5 (in/touching urban area): {step5.featureCount()}")

        # Prepare final output layer with only `osm_id` and `area_sqm`, reprojected to EPSG:4326
        print(f"Step 6: Reprojecting to EPSG:4326 and writing GeoJSON to {output_path}...")
        out_dir = os.path.dirname(os.path.abspath(output_path))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)

        source_crs = step5.crs()
        target_crs = QgsCoordinateReferenceSystem("EPSG:4326")
        transform = QgsCoordinateTransform(source_crs, target_crs, QgsProject.instance())

        out_fields = QgsFields()
        osm_field_idx = step5.fields().indexOf("osm_id")
        if osm_field_idx >= 0:
            orig_osm_field = step5.fields().field(osm_field_idx)
            out_fields.append(QgsField("osm_id", orig_osm_field.type()))
        else:
            out_fields.append(QgsField("osm_id", QMetaType.Type.QString))
        out_fields.append(QgsField("area_sqm", QMetaType.Type.Double))

        writer_options = QgsVectorFileWriter.SaveVectorOptions()
        writer_options.driverName = "GeoJSON"
        writer_options.fileEncoding = "UTF-8"

        writer = QgsVectorFileWriter.create(
            output_path,
            out_fields,
            step5.wkbType(),
            target_crs,
            QgsProject.instance().transformContext(),
            writer_options,
        )
        if writer.hasError() != QgsVectorFileWriter.NoError:
            raise RuntimeError(f"Error creating GeoJSON writer: {writer.errorMessage()}")

        for feat in step5.getFeatures():
            geom = feat.geometry()
            if geom and not geom.isEmpty():
                geom.transform(transform)
            new_feat = QgsFeature(out_fields)
            new_feat.setGeometry(geom)
            osm_val = feat["osm_id"] if osm_field_idx >= 0 else None
            new_feat.setAttributes([osm_val, round(float(feat["area_sqm"]), 4)])
            writer.addFeature(new_feat)

        del writer
        print(f"Done. Wrote {step5.featureCount()} features to {output_path}.")

    finally:
        # Clean up references before exitQgis() to avoid segfaults on Linux
        for var in list(locals().values()):
            if isinstance(var, QgsVectorLayer):
                del var
        QgsProject.instance().clear()
        qgs.exitQgis()


if __name__ == "__main__":
    main()
