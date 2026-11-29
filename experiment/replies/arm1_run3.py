import os
import sys

# Ensure QGIS Python paths are available when running standalone on Linux
for qgis_python_path in (
    "/usr/share/qgis/python",
    "/usr/share/qgis/python/plugins",
):
    if os.path.isdir(qgis_python_path) and qgis_python_path not in sys.path:
        sys.path.append(qgis_python_path)

from qgis.core import (
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsFeatureRequest,
    QgsField,
    QgsFields,
    QgsGeometry,
    QgsProject,
    QgsSpatialIndex,
    QgsVectorFileWriter,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QMetaType
import processing
from processing.core.Processing import Processing


def load_gpkg_layer(dataset_dir: str, name: str) -> QgsVectorLayer:
    """Load a GeoPackage layer by name from dataset_dir."""
    gpkg_path = os.path.join(dataset_dir, f"{name}.gpkg")
    uri = f"{gpkg_path}|layername={name}"
    layer = QgsVectorLayer(uri, name, "ogr")
    if not layer.isValid():
        raise RuntimeError(f"Failed to load valid layer from {uri}")
    return layer


def sanitize_geometry(geom: QgsGeometry) -> QgsGeometry:
    """Return a valid copy of geom without mutating the input."""
    if geom.isNull() or geom.isEmpty():
        return QgsGeometry()
    clean = QgsGeometry(geom)
    if not clean.isGeosValid():
        clean = clean.makeValid()
    return clean


def build_dissolved_geometry(layer: QgsVectorLayer, filter_expr: str = "") -> QgsGeometry:
    """Collect and union all geometries matching an optional filter expression."""
    request = QgsFeatureRequest()
    if filter_expr:
        request.setFilterExpression(filter_expr)

    geoms = []
    for feat in layer.getFeatures(request):
        g = sanitize_geometry(feat.geometry())
        if not g.isNull() and not g.isEmpty():
            geoms.append(g)

    if not geoms:
        return QgsGeometry()
    return QgsGeometry.unaryUnion(geoms)


def main() -> None:
    dataset_dir = os.environ["DATASET_DIR"]
    output_path = os.environ["OUTPUT_PATH"]

    # Headless QGIS setup on Linux
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QgsApplication.setPrefixPath("/usr", True)
    qgs = QgsApplication([], False)
    qgs.initQgis()
    Processing.initialize()

    try:
        print("Step 1: Loading input GeoPackage layers (EPSG:32734)...")
        buildings_layer = load_gpkg_layer(dataset_dir, "buildings")
        schools_layer = load_gpkg_layer(dataset_dir, "schools")
        roads_layer = load_gpkg_layer(dataset_dir, "roads")
        rivers_layer = load_gpkg_layer(dataset_dir, "rivers")
        urban_layer = load_gpkg_layer(dataset_dir, "urban")

        # Criterion 1: Footprint area between 800 and 1200 square metres (inclusive)
        candidates = []
        for feat in buildings_layer.getFeatures():
            geom = sanitize_geometry(feat.geometry())
            if geom.isNull() or geom.isEmpty():
                continue
            area_sqm = geom.area()
            if 800.0 <= area_sqm <= 1200.0:
                candidates.append((feat["osm_id"], area_sqm, geom))
        print(
            f"Criterion 1 (area 800–1200 m²): {len(candidates)} buildings remaining "
            f"(from {buildings_layer.featureCount()} total)."
        )

        # Criterion 2: Within 1000 metres of a school (edge-to-edge <= 1000 m)
        school_geoms = []
        school_index = QgsSpatialIndex()
        for idx, feat in enumerate(schools_layer.getFeatures()):
            sg = sanitize_geometry(feat.geometry())
            if not sg.isNull() and not sg.isEmpty():
                school_geoms.append(sg)
                idx_feat = QgsFeature(idx)
                idx_feat.setGeometry(sg)
                school_index.addFeature(idx_feat)

        after_school = []
        for osm_id, area_sqm, geom in candidates:
            search_bbox = geom.boundingBox()
            search_bbox.grow(1000.0)
            nearby_ids = school_index.intersects(search_bbox)
            if any(geom.distance(school_geoms[sid]) <= 1000.0 for sid in nearby_ids):
                after_school.append((osm_id, area_sqm, geom))
        print(
            f"Criterion 2 (within 1000 m of a school): {len(after_school)} buildings remaining."
        )

        # Criterion 3: More than 100 metres from a main highway (edge-to-edge > 100 m)
        highway_expr = (
            "\"highway\" IN ('motorway', 'motorway_link', 'trunk', "
            "'trunk_link', 'primary', 'primary_link')"
        )
        main_highways_geom = build_dissolved_geometry(roads_layer, highway_expr)

        after_highway = []
        for osm_id, area_sqm, geom in after_school:
            if main_highways_geom.isEmpty() or geom.distance(main_highways_geom) > 100.0:
                after_highway.append((osm_id, area_sqm, geom))
        print(
            f"Criterion 3 (> 100 m from main highway): {len(after_highway)} buildings remaining."
        )

        # Criterion 4: More than 300 metres from a river / any waterway (edge-to-edge > 300 m)
        rivers_geom = build_dissolved_geometry(rivers_layer, "\"waterway\" IS NOT NULL AND \"waterway\" <> ''")

        after_river = []
        for osm_id, area_sqm, geom in after_highway:
            if rivers_geom.isEmpty() or geom.distance(rivers_geom) > 300.0:
                after_river.append((osm_id, area_sqm, geom))
        print(
            f"Criterion 4 (> 300 m from a river/waterway): {len(after_river)} buildings remaining."
        )

        # Criterion 5: Lies in the mapped urban area (touching or overlapping counts -> intersects)
        urban_geom = build_dissolved_geometry(urban_layer)

        selected = []
        for osm_id, area_sqm, geom in after_river:
            if not urban_geom.isEmpty() and geom.intersects(urban_geom):
                selected.append((osm_id, area_sqm, geom))
        print(
            f"Criterion 5 (in mapped urban area): {len(selected)} buildings remaining."
        )

        # Step 6: Reproject selected building polygons to EPSG:4326 and write GeoJSON
        src_crs = buildings_layer.crs()
        dst_crs = QgsCoordinateReferenceSystem("EPSG:4326")
        transform = QgsCoordinateTransform(src_crs, dst_crs, QgsProject.instance())

        out_dir = os.path.dirname(os.path.abspath(output_path))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)

        fields = QgsFields()
        fields.append(QgsField("osm_id", QMetaType.Type.QString))
        fields.append(QgsField("area_sqm", QMetaType.Type.Double))

        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GeoJSON"
        options.fileEncoding = "UTF-8"

        writer = QgsVectorFileWriter.create(
            output_path,
            fields,
            QgsWkbTypes.MultiPolygon,
            dst_crs,
            QgsProject.instance().transformContext(),
            options,
        )
        if writer.hasError() != QgsVectorFileWriter.NoError:
            raise RuntimeError(f"Error creating GeoJSON writer: {writer.errorMessage()}")

        for osm_id, area_sqm, geom in selected:
            out_geom = QgsGeometry(geom)
            if not out_geom.isMultipart():
                out_geom.convertToMultiType()
            out_geom.transform(transform)

            out_feat = QgsFeature(fields)
            out_feat.setGeometry(out_geom)
            out_feat.setAttributes([str(osm_id) if osm_id is not None else None, round(area_sqm, 2)])
            writer.addFeature(out_feat)

        del writer
        print(f"Step 6: Wrote {len(selected)} selected building polygons to {output_path} (EPSG:4326).")

    finally:
        qgs.exitQgis()


if __name__ == "__main__":
    main()
