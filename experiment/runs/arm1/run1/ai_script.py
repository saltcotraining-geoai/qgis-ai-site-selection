#!/usr/bin/env python3
"""
Standalone PyQGIS (QGIS 3.40 LTR) script to select suitable building footprints
for a new community facility in EPSG:32734 (UTM Zone 34S, metres) and export
the filtered polygons to GeoJSON in EPSG:4326.
"""

import os
import sys

# Ensure QGIS Python paths are available when running standalone on Linux
QGIS_PREFIX = os.environ.get("QGIS_PREFIX_PATH", "/usr")
sys.path.extend([
    os.path.join(QGIS_PREFIX, "share/qgis/python"),
    os.path.join(QGIS_PREFIX, "share/qgis/python/plugins"),
])

from qgis.core import (
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsExpression,
    QgsFeature,
    QgsFeatureRequest,
    QgsField,
    QgsFields,
    QgsGeometry,
    QgsProject,
    QgsVectorFileWriter,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QMetaType
import processing
from processing.core.Processing import Processing


def load_gpkg_layer(dataset_dir: str, name: str) -> QgsVectorLayer:
    """Load a GeoPackage layer by name without modifying the source file."""
    gpkg_path = os.path.join(dataset_dir, f"{name}.gpkg")
    uri = f"{gpkg_path}|layername={name}"
    layer = QgsVectorLayer(uri, name, "ogr")
    if not layer.isValid():
        raise RuntimeError(f"Failed to load layer '{name}' from {gpkg_path}")
    return layer


def fix_geometries(layer: QgsVectorLayer) -> QgsVectorLayer:
    """Run native:fixgeometries in memory to ensure valid topology."""
    res = processing.run(
        "native:fixgeometries",
        {"INPUT": layer, "OUTPUT": "TEMPORARY_OUTPUT"},
    )
    return res["OUTPUT"]


def dissolved_geometry(layer: QgsVectorLayer) -> QgsGeometry:
    """Combine all features of a layer into a single valid QgsGeometry."""
    geoms = [
        f.geometry()
        for f in layer.getFeatures()
        if f.hasGeometry() and not f.geometry().isEmpty()
    ]
    if not geoms:
        return QgsGeometry()
    combined = QgsGeometry.unaryUnion(geoms)
    if not combined.isGeosValid():
        combined = combined.makeValid()
    return combined


def main() -> None:
    dataset_dir = os.environ.get("DATASET_DIR")
    output_path = os.environ.get("OUTPUT_PATH")
    if not dataset_dir or not output_path:
        raise EnvironmentError(
            "Both DATASET_DIR and OUTPUT_PATH environment variables must be set."
        )

    # Initialise QGIS headless
    QgsApplication.setPrefixPath(QGIS_PREFIX, True)
    qgs = QgsApplication([], False)
    qgs.initQgis()

    try:
        Processing.initialize()

        # 1. Load input layers (all in EPSG:32734, units = metres)
        buildings_raw = load_gpkg_layer(dataset_dir, "buildings")
        schools_raw = load_gpkg_layer(dataset_dir, "schools")
        roads_raw = load_gpkg_layer(dataset_dir, "roads")
        rivers_raw = load_gpkg_layer(dataset_dir, "rivers")
        urban_raw = load_gpkg_layer(dataset_dir, "urban")

        print(f"Step 0 - Loaded buildings: {buildings_raw.featureCount()}")

        # Clean geometries in memory to prevent GEOS topology errors
        buildings = fix_geometries(buildings_raw)
        schools = fix_geometries(schools_raw)
        roads = fix_geometries(roads_raw)
        rivers = fix_geometries(rivers_raw)
        urban = fix_geometries(urban_raw)

        # Criterion 1: Footprint area between 800 and 1200 square metres (inclusive)
        area_candidates = []
        for feat in buildings.getFeatures():
            geom = feat.geometry()
            if geom.isNull() or geom.isEmpty():
                continue
            area_sqm = geom.area()
            if 800.0 <= area_sqm <= 1200.0:
                area_candidates.append((feat, area_sqm))

        print(
            f"Step 1 - Area between 800 and 1200 sqm: "
            f"{len(area_candidates)} buildings remaining"
        )

        # Criterion 2: Within 1000 metres of a school (edge-to-edge <= 1000 m)
        school_geom = dissolved_geometry(schools)
        school_candidates = []
        if not school_geom.isEmpty():
            for feat, area_sqm in area_candidates:
                if feat.geometry().distance(school_geom) <= 1000.0:
                    school_candidates.append((feat, area_sqm))

        print(
            f"Step 2 - Within 1000 m of a school: "
            f"{len(school_candidates)} buildings remaining"
        )

        # Criterion 3: More than 100 metres from a main highway (distance > 100 m)
        highway_classes = (
            "'motorway','motorway_link',"
            "'trunk','trunk_link',"
            "'primary','primary_link'"
        )
        road_req = QgsFeatureRequest().setFilterExpression(
            f'"highway" IN ({highway_classes})'
        )
        highway_geoms = [
            f.geometry()
            for f in roads.getFeatures(road_req)
            if f.hasGeometry() and not f.geometry().isEmpty()
        ]
        highway_union = (
            QgsGeometry.unaryUnion(highway_geoms) if highway_geoms else QgsGeometry()
        )
        if not highway_union.isEmpty() and not highway_union.isGeosValid():
            highway_union = highway_union.makeValid()

        highway_candidates = []
        for feat, area_sqm in school_candidates:
            if highway_union.isEmpty() or feat.geometry().distance(highway_union) > 100.0:
                highway_candidates.append((feat, area_sqm))

        print(
            f"Step 3 - More than 100 m from main highway: "
            f"{len(highway_candidates)} buildings remaining"
        )

        # Criterion 4: More than 300 metres from a river / any waterway (distance > 300 m)
        river_req = QgsFeatureRequest().setFilterExpression(
            '"waterway" IS NOT NULL AND trim("waterway") != \'\''
        )
        river_geoms = [
            f.geometry()
            for f in rivers.getFeatures(river_req)
            if f.hasGeometry() and not f.geometry().isEmpty()
        ]
        river_union = (
            QgsGeometry.unaryUnion(river_geoms) if river_geoms else QgsGeometry()
        )
        if not river_union.isEmpty() and not river_union.isGeosValid():
            river_union = river_union.makeValid()

        river_candidates = []
        for feat, area_sqm in highway_candidates:
            if river_union.isEmpty() or feat.geometry().distance(river_union) > 300.0:
                river_candidates.append((feat, area_sqm))

        print(
            f"Step 4 - More than 300 m from a river/waterway: "
            f"{len(river_candidates)} buildings remaining"
        )

        # Criterion 5: Lies in the mapped urban area (touching or overlapping counts)
        urban_geom = dissolved_geometry(urban)
        final_candidates = []
        if not urban_geom.isEmpty():
            for feat, area_sqm in river_candidates:
                if feat.geometry().intersects(urban_geom):
                    final_candidates.append((feat, area_sqm))

        print(
            f"Step 5 - Intersects (inside/touching/overlapping) mapped urban area: "
            f"{len(final_candidates)} buildings remaining"
        )

        # Prepare output memory layer in EPSG:32734, then export reprojected to EPSG:4326
        out_fields = QgsFields()
        osm_field_idx = buildings.fields().indexOf("osm_id")
        if osm_field_idx != -1:
            out_fields.append(buildings.fields().field(osm_field_idx))
        else:
            out_fields.append(QgsField("osm_id", QMetaType.Type.QString))
        out_fields.append(QgsField("area_sqm", QMetaType.Type.Double))

        src_crs = QgsCoordinateReferenceSystem("EPSG:32734")
        dst_crs = QgsCoordinateReferenceSystem("EPSG:4326")
        transform = QgsCoordinateTransform(src_crs, dst_crs, QgsProject.instance())

        out_dir = os.path.dirname(os.path.abspath(output_path))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)

        save_options = QgsVectorFileWriter.SaveVectorOptions()
        save_options.driverName = "GeoJSON"
        save_options.fileEncoding = "UTF-8"

        writer = QgsVectorFileWriter.create(
            output_path,
            out_fields,
            QgsWkbTypes.MultiPolygon,
            dst_crs,
            QgsProject.instance().transformContext(),
            save_options,
        )
        if writer.hasError() != QgsVectorFileWriter.NoError:
            raise RuntimeError(f"Error creating GeoJSON writer: {writer.errorMessage()}")

        for feat, area_sqm in final_candidates:
            out_feat = QgsFeature(out_fields)
            geom = QgsGeometry(feat.geometry())
            geom.convertToMultiType()
            geom.transform(transform)
            out_feat.setGeometry(geom)

            osm_val = feat["osm_id"] if osm_field_idx != -1 else None
            out_feat.setAttributes([osm_val, round(float(area_sqm), 4)])
            writer.addFeature(out_feat)

        del writer
        print(f"Exported {len(final_candidates)} suitable buildings to {output_path}")

    finally:
        qgs.exitQgis()


if __name__ == "__main__":
    main()
