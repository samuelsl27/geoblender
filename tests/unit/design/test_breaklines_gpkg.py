# SPDX-License-Identifier: GPL-3.0-or-later
"""Las curvas y las roturas del diseño a GeoPackage, una capa por tipo con su estilo (spec 028, T23; HU-028-3; RF-028-20; plan 028 §5.7 P-4;
D-6 de la 028 y D-7 de la 023).

- **El catálogo de capas** (``gis.layer_catalog``, el único de la 028 y de la 023): los nombres y los colores ACI de D-6 (``CURVAS_1M`` 8,
  ``CURVAS_5M_MAESTRAS`` 7, ``ROTURA_CABEZA`` 5, ``ROTURA_PIE`` 1, ``ROTURA_BORDE_EXCAVACION`` 30, ``ROTURA_BORDE_RELLENO`` 3,
  ``ROTURA_BORDE_PLATAFORMA`` 6 y ``ROTURA_RAMPA`` 2) y los de D-7 de la 023 para lo demás; la tabla ACI → RGB es la que aplica GDAL (y con
  él QGIS) al leer un DXF, con el 7 en negro (papel blanco).
- **Una capa por tipo** (curvas, maestras, cabeza, pie, rampa, cada borde y plataforma): el nombre del catálogo (la tabla, en minúsculas;
  el identificador, como en el catálogo), líneas con Z, los campos de cada tipo, solo las líneas de su tipo y un estilo de QGIS por defecto
  con el color del catálogo en RGB (P-4: QGIS no lee ACI); un tipo sin líneas no da capa.
- **Con un proyecto** (V01 con ``des_dcn_`` y ``des_dbk_`` de una superficie, escritas por una operación de prueba; datos inventados):
  ``export_breaklines_gpkg`` escribe el GeoPackage con el CRS del proyecto, cada coordenada **igual bit a bit** a la guardada y sus estilos
  en ``layer_styles``; no cambia el proyecto; con un destino dentro del proyecto fuera de ``exports/`` o que ya existe, se rechaza sin
  escribir nada (la guarda de la 008); sin nada que exportar, ``des.breakline_export_empty``; ``export_state`` dice qué falta o está obsoleto.
"""

from __future__ import annotations

import dataclasses
import re
import sqlite3
import unittest
from pathlib import Path
from typing import Any, ClassVar

import numpy as np

from tests.support.core_fixtures import FakeClock, make_session, make_settings, project_tmp
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered

catalog = import_geoblender("gis.layer_catalog")
styles = import_geoblender("gis.styles")
vector = import_geoblender("gis.vector")
bexport = import_geoblender("design.breakline_export")
breaklines = import_geoblender("design.breaklines")
design_contours = import_geoblender("design.design_contours")
provenance = import_geoblender("design.provenance")
messages = import_geoblender("design.messages")
gis_contours = import_geoblender("gis.contours")
gis_store = import_geoblender("gis.store")
gis_errors = import_geoblender("gis.messages")
contract = import_geoblender("core.provenance.contract")
operations = import_geoblender("core.provenance.operations")
wkb = import_geoblender("core.gpkg.wkb")
paths = import_geoblender("core.paths")
versions_store = import_geoblender("core.versions.store")
create = import_geoblender("core.project.create")
userdata = import_geoblender("core.userdata")

D6 = {"contours": ("CURVAS_1M", 8), "index_contours": ("CURVAS_5M_MAESTRAS", 7), "crest": ("ROTURA_CABEZA", 5), "toe": ("ROTURA_PIE", 1),
      "edge_cut": ("ROTURA_BORDE_EXCAVACION", 30), "edge_fill": ("ROTURA_BORDE_RELLENO", 3), "platform": ("ROTURA_BORDE_PLATAFORMA", 6),
      "ramp": ("ROTURA_RAMPA", 2)}
"""D-6 de la 028 (resuelta el 10/12/2026): el catálogo inicial de IMGA más ``ROTURA_RAMPA``."""
D7 = {"pit_toe": ("CORTA_PIE", 1), "pit_crest": ("CORTA_CRESTA", 5), "pit_skyline": ("CORTA_LINEA_CIELO", 6), "road_axis": ("PISTA_EJE", 2),
      "road_edge": ("PISTA_BORDE", 8), "phase": ("FASE", 4), "advance": ("AVANCE", 140), "dump": ("ESCOMBRERA", 3),
      "legal_limit": ("LIMITE_LEGAL", 1), "action_perimeter": ("PERIMETRO_ACTUACION", 30), "points": ("PUNTOS", 7), "surface": ("SUPERFICIE", 9)}
"""D-7 de la 023 (resuelta el 10/12/2026): lo demás."""
GDAL_ACI = {1: (255, 0, 0), 2: (255, 255, 0), 3: (0, 255, 0), 4: (0, 255, 255), 5: (0, 0, 255), 6: (255, 0, 255), 7: (0, 0, 0),
            8: (127, 127, 127), 9: (191, 191, 191), 10: (255, 0, 0), 11: (255, 127, 127), 30: (255, 127, 0), 140: (0, 191, 255),
            250: (84, 84, 84), 255: (255, 255, 255)}
"""Lo que da el GDAL de QGIS 4.2 a los colores ACI de un DXF (leído en la T23; la tabla entera la compara la prueba con QGIS)."""
CRS = 25830
X0, Y0 = 512_300.0, 4_381_200.0
VERSION_OP = contract.OperationDef("core.test_breaklines_gpkg", "1.0", "core", "Design lines of the GeoPackage tests", False, scope="version")
SURFACE = "des_srf_bancos"


def line(*points: tuple[float, float, float]) -> np.ndarray:
    return np.asarray([(X0 + x, Y0 + y, z) for x, y, z in points], dtype=np.float64)


def contour_lines() -> list[Any]:
    """Tres curvas inventadas: una intermedia abierta a 731,0 m, una maestra cerrada a 735,0 m y otra intermedia a 732,0 m."""
    ring = line((0.1, 0.2, 735.0), (10.3, 0.2, 735.0), (10.3, 7.7, 735.0), (0.1, 7.7, 735.0))
    return [gis_contours.ContourLine(line((0.3, 1.1, 731.0), (4.7, 2.9, 731.0), (9.1, 3.3, 731.0)), 731.0, False, False),
            gis_contours.ContourLine(ring, 735.0, True, True),
            gis_contours.ContourLine(line((1.0, 5.0, 732.0), (2.0 / 3.0, 6.0, 732.0)), 732.0, False, False)]


def breakline_lines() -> list[Any]:
    """Una de cada tipo de rotura salvo ``edge_fill``, con valores inventados (las cotas no son múltiplos de 5)."""
    b = breaklines.Breakline
    return [b(line((0.0, 0.0, 731.4), (8.0, 0.1, 731.4), (16.0, 0.0, 731.4)), "crest", 731.4, 8.0, 0, 16.0, None),
            b(line((0.0, 3.0, 739.4), (16.0, 3.0, 739.4)), "toe", 739.4, 8.0, 1, 16.0, None),
            b(line((0.0, 5.0, 731.4), (20.0, 5.0, 733.3)), "ramp_toe", None, None, None, 20.0, 9.5),
            b(line((0.0, 6.0, 731.4), (20.0, 6.0, 733.3)), "ramp_crest", None, None, None, 20.0, 9.5),
            b(line((2.0, 2.0, 740.1), (3.0, 2.5, 740.0), (2.0, 3.0, 740.2), (2.0, 2.0, 740.1)), "edge_cut", None, None, None, 2.4142, None),
            b(line((5.0, 5.0, 741.0), (6.0, 5.0, 741.2), (6.0, 6.0, 741.3), (5.0, 5.0, 741.0)), "platform", None, None, None, 3.4142, None)]


class LayerCatalogTest(unittest.TestCase):
    """D-6 y D-7 en ``gis.layer_catalog`` y la tabla ACI → RGB."""

    def test_a_the_d6_and_d7_names_and_colours(self) -> None:
        """D-6 (028) y D-7 (023): cada tipo con su nombre y su color ACI; un solo catálogo para las dos specs."""
        for key, (name, aci) in {**D6, **D7}.items():
            with self.subTest(key=key):
                found = catalog.DEFAULT_CATALOG[key]
                self.assertEqual((found.key, found.name, found.aci), (key, name, aci))
                self.assertEqual(found.rgb, catalog.aci_rgb(aci))
        self.assertEqual(sorted(catalog.DEFAULT_CATALOG), sorted({**D6, **D7}))
        self.assertEqual(catalog.layer("crest").name, "ROTURA_CABEZA")
        with self.assertRaises(KeyError):
            catalog.layer("nada")

    def test_b_aci_to_rgb_as_gdal_reads_a_dxf(self) -> None:
        """P-4: la tabla de 255 colores, la que aplica GDAL al leer un DXF (el 7, negro sobre papel blanco); 0 y 256 no son colores."""
        self.assertEqual(len(catalog.ACI_RGB), 256)
        for index, rgb in GDAL_ACI.items():
            with self.subTest(aci=index):
                self.assertEqual(catalog.aci_rgb(index), rgb)
        for bad in (0, 256, -1, True, 3.0):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                catalog.aci_rgb(bad)


class BreaklineLayersTest(unittest.TestCase):
    """RF-028-20: las capas que se escriben, sin proyecto."""

    def setUp(self) -> None:
        self.layers = {layer.identifier: layer for layer in bexport.export_layers(
            contour_lines(), breakline_lines(), bexport.EXPORT_KINDS, surface="Bancos", version="V01")}

    def test_a_one_layer_per_kind_with_the_catalog_name(self) -> None:
        """Una capa por tipo con líneas, con el nombre del catálogo; ``edge_fill`` (sin líneas) no sale. Cada capa, solo lo de su tipo."""
        expected = [D6[kind][0] for kind in bexport.EXPORT_KINDS if kind != "edge_fill"]
        self.assertEqual(list(self.layers), expected)
        for identifier, layer in self.layers.items():
            with self.subTest(layer=identifier):
                self.assertEqual(layer.name, identifier.lower())
                self.assertEqual((layer.geometry_type, layer.has_z), ("LINESTRING", True))
        counts = {identifier: len(layer.geometries) for identifier, layer in self.layers.items()}
        self.assertEqual(counts, {"CURVAS_1M": 2, "CURVAS_5M_MAESTRAS": 1, "ROTURA_CABEZA": 1, "ROTURA_PIE": 1, "ROTURA_RAMPA": 2,
                                  "ROTURA_BORDE_EXCAVACION": 1, "ROTURA_BORDE_PLATAFORMA": 1})
        self.assertEqual(self.layers["ROTURA_RAMPA"].values["kind"], ("ramp_toe", "ramp_crest"))
        only = bexport.export_layers(contour_lines(), breakline_lines(), ("toe",), surface="Bancos", version="V01")
        self.assertEqual([layer.identifier for layer in only], ["ROTURA_PIE"])
        with self.assertRaises(ValueError):
            bexport.export_layers((), (), ("nada",), surface="Bancos", version="V01")

    def test_b_fields_of_each_kind(self) -> None:
        """Sus campos: la superficie y la versión, y los de su dato (``des_dcn_``: cota, maestra, longitud; ``des_dbk_``: los de la rotura)."""
        contours = self.layers["CURVAS_1M"]
        self.assertEqual([column.name for column in contours.columns], ["surface", "version", "elevation_m", "is_index", "length_m"])
        self.assertEqual(contours.values["elevation_m"], (731.0, 732.0))
        self.assertEqual(contours.values["is_index"], (0, 0))
        self.assertEqual(contours.values["surface"], ("Bancos", "Bancos"))
        self.assertEqual(self.layers["CURVAS_5M_MAESTRAS"].values["is_index"], (1,))
        crest = self.layers["ROTURA_CABEZA"]
        self.assertEqual([column.name for column in crest.columns],
                         ["surface", "version", "kind", "level_m", "bench_height_m", "bench", "length_m", "gradient_pct"])
        self.assertEqual((crest.values["level_m"], crest.values["bench_height_m"], crest.values["bench"], crest.values["version"]),
                         ((731.4,), (8.0,), (0,), ("V01",)))
        self.assertEqual(self.layers["ROTURA_RAMPA"].values["gradient_pct"], (9.5, 9.5))

    def test_c_coordinates_as_stored(self) -> None:
        """Las coordenadas, las del dato bit a bit; la curva cerrada, con su primer vértice repetido (como en ``des_dcn_``)."""
        ring = contour_lines()[1]
        (stored,) = self.layers["CURVAS_5M_MAESTRAS"].geometries
        self.assertEqual(np.asarray(stored).tobytes(), np.vstack([ring.xyz, ring.xyz[:1]]).tobytes())
        self.assertEqual(np.asarray(self.layers["ROTURA_PIE"].geometries[0]).tobytes(), breakline_lines()[1].xyz.tobytes())

    def test_d_a_style_per_layer_with_the_catalog_colour(self) -> None:
        """P-4: cada capa con su estilo de QGIS (un símbolo de línea) del color de su ACI en RGB, con su nombre; las maestras, más gruesas."""
        for identifier, layer in self.layers.items():
            kind = next(kind for kind, (name, _aci) in D6.items() if name == identifier)
            with self.subTest(layer=identifier):
                self.assertIsInstance(layer.style, styles.LayerStyle)
                self.assertEqual(layer.style.name, identifier)
                r, g, b = catalog.aci_rgb(D6[kind][1])
                self.assertIn(f'name="line_color" type="QString" value="{r},{g},{b},255"', layer.style.qml)
                self.assertIn('type="singleSymbol"', layer.style.qml)
        width = {identifier: float(re.search(r'name="line_width" type="QString" value="([0-9.]+)"', layer.style.qml).group(1))
                 for identifier, layer in self.layers.items()}
        self.assertGreater(width["CURVAS_5M_MAESTRAS"], width["CURVAS_1M"])
        self.assertEqual(styles.line_style("X", (1, 2, 3), 0.3).qml, styles.line_style("X", (1, 2, 3), 0.3).qml)


class BreaklineGpkgProjectTest(unittest.TestCase):
    """Un proyecto con V01 y, escritas por una operación de prueba, las curvas y las roturas de ``des_srf_bancos``."""

    project: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        cls.enterClassContext(registered(VERSION_OP))
        folder = cls.enterClassContext(project_tmp("gb-028-t23-"))
        (folder / "proyectos").mkdir()
        cls.folder = folder
        cls.clock = FakeClock()
        cls.project = create.create_project(folder / "proyectos", make_settings(grid_step_m=1.0), make_session(),
                                            userdata.UserData(folder / "u"), clock=cls.clock).project
        cls.addClassCleanup(cls.project.close)
        with cls.project.write_transaction() as conn:
            cls.v1, _revision = versions_store.create_version(conn, cls.project, feature="roturas", title="Roturas", reason="Prueba de la 028")
        cls.project.refresh_header()
        cls.write_lines(contour_lines(), breakline_lines())

    @classmethod
    def write_lines(cls, contours: list[Any], lines: list[Any]) -> None:
        """``des_dcn_des_srf_bancos_v01`` y ``des_dbk_des_srf_bancos_v01`` (el nombre por defecto: el de la superficie) por una operación."""
        cls.clock.advance(minutes=1)
        found = []
        handle = operations.begin_operation(cls.project, VERSION_OP.op_type, settings={"name": SURFACE}, executor="blender", version=cls.v1.uid)
        with cls.project.write_transaction() as conn:
            for family, rows, writer in (
                    (provenance.DESIGN_CONTOURS_TABLE, design_contours.contour_rows(contours, CRS), design_contours.write_contours_table),
                    (provenance.BREAKLINES_TABLE, breaklines.breakline_rows(lines, CRS), breaklines.write_breaklines_table)):
                spec = provenance.dataset_spec(family, SURFACE, cls.v1.code, crs_epsg=CRS)
                writer(conn, spec.locator, rows, srs_id=CRS, identifier=spec.locator)
                found.append(spec)
            handle.complete(conn, outputs=found)

    def read_only(self) -> Any:
        return paths.ReadOnlyDirs.from_sources(None, [])

    def snapshot(self) -> Any:
        with self.project.read() as conn:
            return (conn.execute("SELECT uid, name, status, content_sha256 FROM gb_dataset ORDER BY uid").fetchall(),
                    conn.execute("SELECT count(*) FROM gb_operation").fetchone()[0])

    def test_a_written_with_the_crs_bit_for_bit_and_with_styles(self) -> None:
        """RF-028-20: el GeoPackage con una capa por tipo, el CRS del proyecto, Z y las coordenadas de las tablas bit a bit; cada capa con su
        estilo por defecto en ``layer_styles``; el proyecto, sin cambios."""
        before = self.snapshot()
        target = Path(self.folder, "fuera", "bancos.gpkg")
        target.parent.mkdir(exist_ok=True)
        done = bexport.export_breaklines_gpkg(self.project, self.v1.uid, SURFACE, bexport.EXPORT_KINDS, target, read_only=self.read_only())
        self.assertEqual(done.target, target)
        self.assertEqual(done.empty, ("edge_fill",))
        self.assertEqual(dict(done.layers)["ROTURA_RAMPA"], 2)
        self.assertEqual(self.snapshot(), before)
        conn = sqlite3.connect(target)
        self.addCleanup(conn.close)
        tables = {name: (srs, z) for name, srs, z in conn.execute("SELECT table_name, srs_id, z FROM gpkg_geometry_columns")}
        self.assertEqual(tables, {name.lower(): (CRS, 1) for name in ("CURVAS_1M", "CURVAS_5M_MAESTRAS", "ROTURA_CABEZA", "ROTURA_PIE", "ROTURA_RAMPA",
                                                                      "ROTURA_BORDE_EXCAVACION", "ROTURA_BORDE_PLATAFORMA")})
        identifiers = dict(conn.execute("SELECT table_name, identifier FROM gpkg_contents WHERE data_type = 'features'").fetchall())
        self.assertEqual(identifiers["rotura_cabeza"], "ROTURA_CABEZA")
        with self.project.read() as project_conn:
            stored = [bytes(blob) for (blob,) in project_conn.execute(f'SELECT geom FROM "des_dbk_des_srf_bancos_v01" ORDER BY fid')]
        written = [bytes(blob) for table in ("rotura_cabeza", "rotura_pie", "rotura_rampa", "rotura_borde_excavacion", "rotura_borde_plataforma")
                   for (blob,) in conn.execute(f'SELECT geom FROM "{table}" ORDER BY fid')]
        self.assertEqual(sorted(wkb.decode_geometry(blob).coords.tobytes() for blob in written),
                         sorted(wkb.decode_geometry(blob).coords.tobytes() for blob in stored))
        styled = {table: (name, qml) for table, name, qml, default in conn.execute(
            "SELECT f_table_name, styleName, styleQML, useAsDefault FROM layer_styles") if default}
        self.assertEqual(sorted(styled), sorted(tables))
        r, g, b = catalog.aci_rgb(30)
        self.assertIn(f"{r},{g},{b},255", styled["rotura_borde_excavacion"][1])

    def test_b_the_target_guard_and_nothing_to_export(self) -> None:
        """La guarda de la 008: dentro del proyecto, solo en ``exports/``; un fichero que ya existe, solo con «Sustituir»; la extensión, la de un
        GeoPackage. Sin ninguna línea de lo pedido, ``des.breakline_export_empty``. Nada se escribe."""
        inside = Path(self.project.root, "bancos.gpkg")
        with self.assertRaises(gis_errors.GisError) as caught:
            bexport.export_breaklines_gpkg(self.project, self.v1.uid, SURFACE, ("toe",), inside, read_only=self.read_only())
        self.assertEqual(caught.exception.code, "gis.export_inside_project")
        self.assertFalse(inside.exists())
        with self.assertRaises(gis_errors.GisError) as caught:
            bexport.export_breaklines_gpkg(self.project, self.v1.uid, SURFACE, ("toe",), Path(self.folder, "x.shp"), read_only=self.read_only())
        self.assertEqual(caught.exception.code, "gis.export_extension_invalid")
        existing = Path(self.folder, "existe.gpkg")
        existing.write_bytes(b"antes")
        with self.assertRaises(gis_errors.GisError) as caught:
            bexport.export_breaklines_gpkg(self.project, self.v1.uid, SURFACE, ("toe",), existing, read_only=self.read_only())
        self.assertEqual(caught.exception.code, "gis.export_target_exists")
        self.assertEqual(existing.read_bytes(), b"antes")
        bexport.export_breaklines_gpkg(self.project, self.v1.uid, SURFACE, ("toe",), existing, read_only=self.read_only(), overwrite=True)
        self.assertNotEqual(existing.read_bytes(), b"antes")
        empty = Path(self.folder, "vacio.gpkg")
        with self.assertRaises(messages.DesignError) as caught:
            bexport.export_breaklines_gpkg(self.project, self.v1.uid, SURFACE, ("edge_fill",), empty, read_only=self.read_only())
        self.assertEqual(caught.exception.code, "des.breakline_export_empty")
        self.assertIn("ROTURA_BORDE_RELLENO", str(caught.exception))
        self.assertFalse(empty.exists())

    def test_c_what_is_stored_and_what_is_missing(self) -> None:
        """``export_state``: las curvas y las roturas guardadas de la superficie en la versión (sin las de otra superficie)."""
        state = bexport.export_state(self.project, self.v1.uid, SURFACE)
        self.assertEqual((state.contours.name, state.breaklines.name), ("des_dcn_des_srf_bancos", "des_dbk_des_srf_bancos"))
        self.assertTrue(state.contours_current)
        other = bexport.export_state(self.project, self.v1.uid, "des_srf_otra")
        self.assertEqual((other.contours, other.breaklines, other.contours_current, other.breaklines_current), (None, None, False, False))
        self.assertEqual(bexport.missing_contours(other, ("toe",)), False)
        self.assertEqual(bexport.missing_contours(other, ("contours",)), True)

    def test_d_the_lines_of_each_layer_known_before_exporting(self) -> None:
        """RF-028-20 (T46, hallazgo 7 del H3): ``known_counts`` dice, sin escribir nada, cuántas líneas tendrá cada capa de lo guardado al día
        (0: la capa no se escribirá) y ``None`` de lo que no se sabe antes de calcular: lo que falta o está obsoleto, todo con
        ``recompute`` y, con ``bench_apart`` (un avance, T37), la cabeza, el pie y las rampas."""
        before = self.snapshot()
        state = dataclasses.replace(bexport.export_state(self.project, self.v1.uid, SURFACE), contours_current=True, breaklines_current=True)
        everything = {"contours": 2, "index_contours": 1, "crest": 1, "toe": 1, "ramp": 2, "edge_cut": 1, "edge_fill": 0, "platform": 1}
        self.assertEqual(bexport.known_counts(self.project, state, bexport.EXPORT_KINDS), everything)
        self.assertEqual(bexport.known_counts(self.project, state, ("toe", "edge_fill")), {"toe": 1, "edge_fill": 0})
        self.assertEqual(bexport.known_counts(self.project, state, bexport.EXPORT_KINDS, recompute=True),
                         dict.fromkeys(bexport.EXPORT_KINDS))
        stale_lines = dataclasses.replace(state, breaklines_current=False)
        self.assertEqual(bexport.known_counts(self.project, stale_lines, ("contours", "index_contours", "crest", "platform")),
                         {"contours": 2, "index_contours": 1, "crest": None, "platform": None})
        stale_contours = dataclasses.replace(state, contours_current=False)
        self.assertEqual(bexport.known_counts(self.project, stale_contours, ("contours", "toe")), {"contours": None, "toe": 1})
        advance = dataclasses.replace(state, bench_apart=True)
        self.assertEqual(bexport.known_counts(self.project, advance, ("crest", "toe", "ramp", "edge_cut")),
                         {"crest": None, "toe": None, "ramp": None, "edge_cut": 1})
        other = bexport.export_state(self.project, self.v1.uid, "des_srf_otra")
        self.assertEqual(bexport.known_counts(self.project, other, ("contours", "crest")), {"contours": None, "crest": None})
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
