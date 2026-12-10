# SPDX-License-Identifier: GPL-3.0-or-later
"""Las curvas y las roturas del diseño en el GeoPackage frente a QGIS 4.2 (spec 028, T23; HU-028-3; RF-028-20; plan 028 §5.7 P-4; D-6).

Caso de referencia: las curvas y las roturas inventadas de ``tests.unit.design.test_breaklines_gpkg`` (en absolutas a 4,4 Mm), exportadas con
``design.breakline_export.export_layers`` y ``gis.vector.write_layers`` en EPSG:25830. La referencia externa es QGIS 4.2
(``GEOBLENDER_QGIS_DIR``): PyQGIS sin interfaz, con su GDAL y un perfil temporal, sobre el fichero escrito:

- **cada capa se abre sin editar nada** (RF-028-20): válida, una línea con Z (``LineStringZ``), en EPSG:25830, con sus campos y sus líneas, y
  **con su estilo por defecto** (``layer_styles``): un símbolo único del color del catálogo (el ACI de D-6 en RGB, P-4) y su grosor;
- **las coordenadas, iguales bit a bit** a las del dato: cada vértice que lee QGIS (``repr`` de su doble) es el escrito;
- **la tabla ACI → RGB** (``gis.layer_catalog.ACI_RGB``) es la que aplica el GDAL de QGIS al leer un DXF con los 255 colores: una capa del
  GeoPackage se ve del mismo color que la misma capa del DXF de la 023.

Sin QGIS (sin la variable, o sin su PyQGIS) la clase se omite con «[ENTORNO] qgis», que ``tools/check.py`` cuenta como «VERDE CON OMISIONES»."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any, ClassVar

from tests.support import qgis
from tests.support.package import import_geoblender
from tests.support.resources import requires
from tests.unit.design import test_breaklines_gpkg as cases

bexport = import_geoblender("design.breakline_export")
catalog = import_geoblender("gis.layer_catalog")
crs_catalog = import_geoblender("core.georef")
vector = import_geoblender("gis.vector")

INSPECT_SCRIPT = r"""
import json
import re
import sys

from osgeo import gdal, ogr
from qgis.core import QgsVectorLayer, QgsWkbTypes

gdal.UseExceptions()
gpkg, names, dxf = sys.argv[1], json.loads(sys.argv[2]), sys.argv[3]
found = {"layers": {}, "aci": {}}
for name in names:
    layer = QgsVectorLayer(f"{gpkg}|layername={name}", name, "ogr")
    info = {"valid": layer.isValid(), "features": layer.featureCount(), "wkb": QgsWkbTypes.displayString(layer.wkbType()),
            "crs": layer.crs().authid(), "fields": [field.name() for field in layer.fields()]}
    renderer = layer.renderer()
    info["renderer"] = None if renderer is None else renderer.type()
    symbol = renderer.symbol() if renderer is not None and renderer.type() == "singleSymbol" else None
    info["color"] = None if symbol is None else list(symbol.color().getRgb()[:3])
    info["width"] = None if symbol is None else symbol.width()
    info["vertices"] = [[[repr(point.x()), repr(point.y()), repr(point.z())] for point in feature.geometry().vertices()]
                        for feature in layer.getFeatures()]
    found["layers"][name] = info
source = ogr.Open(dxf)
for feature in source.GetLayer(0):
    match = re.search(r"c:#([0-9a-fA-F]{6})", feature.GetStyleString() or "")
    found["aci"][feature.GetField("Layer")[1:]] = match.group(1).lower() if match else None
print("RESULT" + json.dumps(found))
"""
"""El guion de PyQGIS: el GeoPackage, sus capas y un DXF con los 255 colores ACI; en la salida, lo que ve QGIS de cada capa (validez, tipo,
CRS, campos, renderizador con su color y su grosor, y cada vértice como ``repr``) y el color que da GDAL a cada ACI del DXF."""


def aci_dxf(path: Path) -> None:
    """Un DXF mínimo con una línea por color ACI (de 1 a 255), cada una en la capa ``L<n>``."""
    lines = ["0", "SECTION", "2", "ENTITIES"]
    for index in range(1, 256):
        lines += ["0", "LINE", "8", f"L{index}", "62", str(index), "10", str(index), "20", "0", "30", "0", "11", str(index), "21", "1", "31", "0"]
    lines += ["0", "ENDSEC", "0", "EOF"]
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


@requires(qgis.QGIS, qgis.QGIS_HINT)
class QgisBreaklinesReferenceTest(unittest.TestCase):
    """Las capas de las curvas y las roturas, y los colores ACI, vistos con QGIS (véase el módulo)."""

    seen: ClassVar[dict[str, Any]]
    layers: ClassVar[dict[str, Any]]

    @classmethod
    def setUpClass(cls) -> None:
        started = cls.enterClassContext(qgis.PyqgisProcess(INSPECT_SCRIPT))
        folder = Path(tempfile.mkdtemp(prefix="gb-t23q-"))
        cls.addClassCleanup(shutil.rmtree, folder, True)
        layers = bexport.export_layers(cases.contour_lines(), cases.breakline_lines(), bexport.EXPORT_KINDS, surface="Bancos", version="V01")
        cls.layers = {layer.name: layer for layer in layers}
        found = crs_catalog.load_catalog()
        target = folder / "bancos.gpkg"
        vector.write_layers(target, layers, found.horizontal(cases.CRS), found.local_vertical("cota de prueba"))
        dxf = folder / "aci.dxf"
        aci_dxf(dxf)
        result = started.finish(str(target), json.dumps(list(cls.layers)), str(dxf))
        if result.returncode != 0:
            raise RuntimeError(f"PyQGIS no abrió las capas: {qgis.output_of(result)}")
        (line,) = [text for text in result.stdout.splitlines() if text.startswith("RESULT")]
        cls.seen = json.loads(line.removeprefix("RESULT"))

    def test_a_each_layer_opens_with_its_style_and_its_fields(self) -> None:
        """RF-028-20, P-4: cada capa, válida, ``LineStringZ`` en EPSG:25830, con sus campos y sus líneas, y su estilo por defecto: un símbolo
        único del color del catálogo y su grosor, sin editar nada."""
        self.assertEqual(len(self.layers), 7)
        for name, layer in self.layers.items():
            info = self.seen["layers"][name]
            with self.subTest(layer=layer.identifier):
                self.assertTrue(info["valid"])
                self.assertEqual((info["wkb"], info["crs"], info["features"]), ("LineStringZ", "EPSG:25830", len(layer.geometries)))
                self.assertEqual(info["fields"], ["fid", *(column.name for column in layer.columns)])
                kind = next(kind for kind in bexport.EXPORT_KINDS if catalog.layer(kind).name == layer.identifier)
                self.assertEqual(info["renderer"], "singleSymbol")
                self.assertEqual(tuple(info["color"]), catalog.layer(kind).rgb)
                self.assertAlmostEqual(info["width"], bexport.WIDTHS_MM[kind])

    def test_b_coordinates_bit_for_bit(self) -> None:
        """RF-028-20: cada vértice que lee QGIS es, bit a bit, el escrito (``repr`` de un doble lo da entero)."""
        for name, layer in self.layers.items():
            expected = [[[repr(float(value)) for value in point] for point in geometry] for geometry in layer.geometries]
            with self.subTest(layer=layer.identifier):
                self.assertEqual(self.seen["layers"][name]["vertices"], expected)

    def test_c_the_aci_table_is_the_one_of_gdal(self) -> None:
        """P-4: los 255 colores de ``ACI_RGB``, los que da el GDAL de QGIS a un DXF."""
        for index in range(1, 256):
            r, g, b = catalog.aci_rgb(index)
            with self.subTest(aci=index):
                self.assertEqual(self.seen["aci"][str(index)], f"{r:02x}{g:02x}{b:02x}")


if __name__ == "__main__":
    unittest.main()
