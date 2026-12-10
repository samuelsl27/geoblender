# SPDX-License-Identifier: GPL-3.0-or-later
"""Las curvas de nivel de una superficie de diseño, sin proyecto (spec 028, T14; HU-028-3; RF-028-15; plan 028 §5.1, §5.2 y §5.4 A4;
D-4; RF-006-18).

- **El parámetro** ``des.contours.index_offset_m``: ADOPTADO −0,25 m «sin confirmar» (D-4), de versión; las curvas del terreno (006)
  conservan ``gis.contours.index_offset_m`` = 0 y no cambian.
- **El cálculo** (A4): ``contours_from_raster_steps`` con el desfase del diseño; cada maestra se traza a su cota más el desfase y su Z
  se reescribe a la cota nominal; las demás, como en la 006 (|Δz| ≤ 1 mm sobre la superficie). Con desfase 0, las de la 006 bit a bit.
- **La operación** ``des.design_contours``: de versión, repetible, sin reproducción; la lanza «Curvas y líneas de rotura del
  diseño…»; sus datos ``des_dcn_<nombre>_<vNN>`` (líneas con Z, ``elevation_m``, ``is_index`` y ``length_m``), la superficie como
  entrada ``Use`` y los parámetros que no se teclean, consumidos.
- **La tabla**: escrita en un GeoPackage en memoria y leída de nuevo da las mismas curvas **bit a bit** (la cerrada, con su primer
  vértice repetido en la geometría).

Lo que necesita proyecto está en ``test_design_contours_store.py``; CE-028-05, en ``tests/referencia/des/test_ref_design_contours.py``.
Datos inventados: un plano inclinado y una corta escalonada sintética con bermas planas a 280, 290, 300 y 310 m.
"""

from __future__ import annotations

import math
import sqlite3
import unittest

import numpy as np

from tests.support.package import import_geoblender

design_contours = import_geoblender("design.design_contours")
design_params = import_geoblender("design.params")
provenance = import_geoblender("design.provenance")
gis_contours = import_geoblender("gis.contours")
gis_params = import_geoblender("gis.params")
gis_grid = import_geoblender("gis.grid")
gis_raster = import_geoblender("gis.raster")
core_params = import_geoblender("core.params")
contract = import_geoblender("core.provenance.contract")
gpkg_base = import_geoblender("core.gpkg.base")
georef = import_geoblender("core.georef")
i18n = import_geoblender("core.i18n")

CATALOG = georef.load_catalog()
CRS = CATALOG.horizontal(25830)
VERTICAL = CATALOG.vertical(5782)
PLANE_GRID = gis_grid.Grid(512_000.0, 4_301_000.0, 2.0, 2.0, 60, 50)
PIT_GRID = gis_grid.Grid(512_000.0, 4_301_000.0, 1.0, 1.0, 200, 200)
PIT_CENTRE = (512_100.0, 4_300_900.0)
BERM_LEVELS = (280.0, 290.0, 300.0, 310.0)
"""Las cotas de las bermas de la corta sintética (inventadas): bancos de 10 m con caras de 4 m en planta y bermas de 8 m."""
FLOOR_M, TOP_M = 270.0, 320.0


def plane() -> object:
    """Un plano inclinado (inventado) de 296,3 a 333,8 m: corta las maestras de 300 a 330 m."""
    rows, cols = np.indices(PLANE_GRID.shape, dtype=np.float64)
    return gis_raster.Raster(PLANE_GRID, 296.3 + 0.41 * cols + 0.27 * rows, CRS, VERTICAL)


def plane_z(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """La cota del :func:`plane` en X e Y absolutas (lineal: la de la rejilla en cualquier punto)."""
    cols = (x - PLANE_GRID.west) / PLANE_GRID.dx - 0.5
    rows = (PLANE_GRID.north - y) / PLANE_GRID.dy - 0.5
    return 296.3 + 0.41 * cols + 0.27 * rows


def pit_profile(r: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """La cota de la corta escalonada sintética a la distancia ``r`` (m) de su centro, y si es una zona llana (el fondo, una berma o
    la coronación): fondo a 270 m hasta 20 m; cada banco, una cara de 10 m de alto en 4 m y una berma de 8 m; coronación a 320 m."""
    z = np.full(r.shape, TOP_M)
    flat = np.ones(r.shape, dtype=bool)
    z[r < 20.0] = FLOOR_M
    start = 20.0
    for level in (*BERM_LEVELS, TOP_M):
        face = (r >= start) & (r < start + 4.0)
        z[face] = level - 10.0 + 10.0 * (r[face] - start) / 4.0
        flat[face] = False
        berm = (r >= start + 4.0) & (r < start + 12.0)
        if level != TOP_M:
            z[berm] = level
        start += 12.0
    return z, flat


def stepped_pit(*, ripple_m: float = 0.0) -> tuple[object, np.ndarray]:
    """La corta escalonada sintética en una rejilla de 1 m (inventada) y la máscara de sus nodos llanos. Con ``ripple_m``, las zonas
    llanas llevan una ondulación suave de esa amplitud alrededor de su cota redonda (la de una superficie calculada o importada, que
    nunca es plana al bit)."""
    x, y = _centres()
    r = np.hypot(x - PIT_CENTRE[0], y - PIT_CENTRE[1])
    z, flat = pit_profile(r)
    if ripple_m:
        z = np.where(flat, z + ripple_m * np.sin(x / 9.7) * np.cos(y / 7.3), z)
    return gis_raster.Raster(PIT_GRID, z, CRS, VERTICAL), flat


def _centres() -> tuple[np.ndarray, np.ndarray]:
    rows, cols = np.indices(PIT_GRID.shape, dtype=np.float64)
    return PIT_GRID.west + (cols + 0.5) * PIT_GRID.dx, PIT_GRID.north - (rows + 0.5) * PIT_GRID.dy


def flat_share(lines: list[object], flat: np.ndarray, grid: object = PIT_GRID, step_m: float = 0.05) -> tuple[float, float]:
    """La longitud en planta de las maestras de ``lines`` que cae dentro de un cuadro de 4 nodos llanos (``flat``) y la de todas
    (m): cada tramo, troceado a ``step_m`` como mucho, cuenta por el cuadro de su punto medio."""
    on_flat = total = 0.0
    for line in lines:
        if not line.is_index:
            continue
        xy = line.xyz[:, :2]
        if line.closed:
            xy = np.vstack([xy, xy[:1]])
        for a, b in zip(xy[:-1], xy[1:], strict=True):
            length = float(math.hypot(*(b - a)))
            pieces = max(1, math.ceil(length / step_m))
            t = (np.arange(pieces) + 0.5) / pieces
            mid = a + t[:, None] * (b - a)
            col = np.floor((mid[:, 0] - grid.west) / grid.dx - 0.5).astype(int)
            row = np.floor((grid.north - mid[:, 1]) / grid.dy - 0.5).astype(int)
            inside = (row >= 0) & (col >= 0) & (row < grid.nrows - 1) & (col < grid.ncols - 1)
            row, col = row[inside], col[inside]
            quad = flat[row, col] & flat[row, col + 1] & flat[row + 1, col] & flat[row + 1, col + 1]
            on_flat += length / pieces * int(np.count_nonzero(quad))
            total += length
    return on_flat, total


class ParameterTest(unittest.TestCase):
    def test_the_design_offset_is_adopted_unconfirmed(self) -> None:
        """D-4 (ADR-0027): ``des.contours.index_offset_m`` es ADOPTADO −0,25 m, de origen ``algorithm`` (se registra «sin confirmar»),
        en m entre −100 y 100 como el de la 006, de versión (cada versión puede tener el suyo), con su procedencia y su nombre visible
        en español; va aparte de los parámetros de la 013 y la 014."""
        self.assertEqual(design_params.CONTOURS_INDEX_OFFSET, "des.contours.index_offset_m")
        (found,) = design_params.CONTOUR_DEFINITIONS
        self.assertIs(design_params.CONTOUR_PARAMS[found.key], found)
        self.assertEqual((found.key, found.value_type, found.unit, found.default), ("des.contours.index_offset_m", "float", "m", -0.25))
        self.assertEqual((found.minimum, found.maximum, found.requirements), (-100.0, 100.0, ("RF-028-15",)))
        self.assertEqual((str(found.kind), found.source_kind, found.scope), ("ADOPTADO", "algorithm", "version"))
        self.assertIn("D-4", found.source)
        self.assertIn("sin confirmar", found.source)
        self.assertEqual(i18n.translate("es", found.label_msgid), "Desfase de las curvas maestras del diseño")
        for others in (design_params.DEFINITIONS, design_params.QUARRY_DEFINITIONS):
            self.assertNotIn(found.key, {item.key for item in others})

    def test_the_terrain_contours_do_not_change(self) -> None:
        """RF-006-18 (D-4: en el terreno, 0): el desfase de las curvas de la 006 sigue en 0 y sus maestras se trazan a su cota."""
        self.assertEqual(gis_params.param("gis.contours.index_offset_m").default, 0.0)
        lines = gis_contours.contours_from_raster(plane())
        index = [line for line in lines if line.is_index]
        self.assertTrue(index)
        for line in index:
            self.assertLess(float(np.max(np.abs(plane_z(line.xyz[:, 0], line.xyz[:, 1]) - line.elevation))), 1e-9)


class DeclarationsTest(unittest.TestCase):
    def test_the_operation_type(self) -> None:
        """RF-028-15 (plan §5.1 y §5.2): ``des.design_contours`` es de versión, del módulo ``des`` en la 1.0, repetible y **no**
        reproducible (se repite desde su superficie); escribe solo ``des_dcn_``; la lanza «Curvas y líneas de rotura del diseño…»
        (RF-028-23); enseña la cota base y los valores tecleados de las reglas de RF-006-18; su nombre, en español."""
        self.assertEqual(provenance.DESIGN_CONTOURS, "des.design_contours")
        (declared,) = provenance.CONTOUR_OPERATION_TYPES
        self.assertIs(provenance.OPERATION_TYPES_BY_NAME[provenance.DESIGN_CONTOURS], declared)
        self.assertEqual(provenance.CONTOUR_VERSION_TYPES, ("des.design_contours",))
        self.assertEqual((declared.outputs, declared.figures, declared.scope), (("dcn",), (), "version"))
        self.assertFalse(declared.reproducible)
        self.assertEqual(declared.commands, ("geoblender.gis_export_breaklines",))
        self.assertEqual([setting.key for setting in declared.settings],
                         ["base_m", "interval_m", "index_every_m", "index_offset_m", "simplify_m", "min_length_m"])
        self.assertEqual(i18n.translate("es", declared.label_msgid), "Curvas de nivel de una superficie de diseño")
        for setting in declared.settings:
            self.assertNotEqual(i18n.translate("es", setting.label_msgid), setting.label_msgid)

        def recompute(_request: object) -> object:
            return None

        (built,) = provenance.contour_operation_defs({provenance.DESIGN_CONTOURS: recompute})
        self.assertIsInstance(built, contract.OperationDef)
        self.assertEqual((built.op_type, built.version, built.module, built.scope, built.repeatable),
                         ("des.design_contours", "1.0", "des", "version", True))
        self.assertIs(built.recompute, recompute)
        self.assertIsNone(built.reproduce)
        with self.assertRaises(ValueError):
            provenance.contour_operation_defs({})

    def test_the_data_family(self) -> None:
        """Plan §5.2: ``des_dcn_<nombre>_<vNN>``, una capa de líneas del GeoPackage del proyecto con su papel, una por operación, no
        editable a mano en QGIS (RF-008-56); su prefijo no es el comienzo de otro ni su papel, el de otra familia."""
        self.assertEqual((provenance.DESIGN_CONTOURS_TABLE, provenance.DESIGN_CONTOURS_ROLE), ("dcn", "design_contours"))
        (family,) = provenance.CONTOUR_DATA_FAMILIES
        self.assertIs(provenance.FAMILIES_BY_CODE["dcn"], family)
        self.assertEqual((family.kind, str(family.store), family.role, family.extension, family.named, family.qgis_editable),
                         ("vector", "gpkg", "design_contours", "", True, False))
        spec = provenance.dataset_spec("dcn", "Corta Norte", "V02", crs_epsg=25830)
        self.assertEqual((spec.name, spec.module, spec.kind, spec.locator, spec.role, spec.crs_epsg),
                         ("des_dcn_corta_norte", "des", "vector", "des_dcn_corta_norte_v02", "design_contours", 25830))
        others = [item for item in provenance.FAMILIES_BY_CODE.values() if item is not family]
        self.assertFalse([item.code for item in others if item.prefix.startswith(family.prefix) or family.prefix.startswith(item.prefix)])
        self.assertNotIn(family.role, {item.role for item in others})

    def test_settings_inputs_and_params(self) -> None:
        """RF-008-05 (D18 de la 006): lo tecleado va en los ajustes (comprobado con su parámetro) y lo demás se consume del proyecto o
        de la versión; la superficie, una entrada ``Use`` con el papel ``surface`` (congelada si se pide)."""
        settings = design_contours.contour_settings("Corta Norte", "des_srf_corta", base_m=0.5, interval_m=2.0, index_offset_m=0.0)
        self.assertEqual(settings, {"name": "Corta Norte", "surface": "des_srf_corta", "base_m": 0.5, "interval_m": 2.0,
                                    "index_offset_m": 0.0})
        self.assertEqual(design_contours.contour_params(settings),
                         ("gis.contours.index_every_m", "gis.contours.simplify_m", "gis.contours.min_length_m"))
        self.assertEqual(design_contours.contour_params(design_contours.contour_settings("Corta", "des_srf_corta")),
                         ("gis.contours.interval_m", "gis.contours.index_every_m", "des.contours.index_offset_m",
                          "gis.contours.simplify_m", "gis.contours.min_length_m"))
        (use,) = design_contours.contour_inputs("des_srf_corta")
        self.assertEqual((use.item, use.role, use.frozen), ("des_srf_corta", "surface", None))
        self.assertEqual(design_contours.contour_inputs("des_srf_corta", frozen="r1")[0].frozen, "r1")
        with self.assertRaises(core_params.ParamError):
            design_contours.contour_settings("Corta", "des_srf_corta", index_offset_m=500.0)
        with self.assertRaises(core_params.ParamError):
            design_contours.contour_settings("Corta", "des_srf_corta", interval_m=0.0)
        with self.assertRaises(ValueError):
            design_contours.contour_settings("Corta", "des_srf_corta", base_m=math.nan)


class ComputeTest(unittest.TestCase):
    def test_index_lines_traced_with_the_offset_and_z_at_their_level(self) -> None:
        """RF-028-15, A4: con el valor por defecto, cada maestra se traza a su cota − 0,25 m (sobre el plano) y su Z es su cota
        nominal **bit a bit**; las demás, sobre la superficie a ≤ 1 mm con Z = su cota."""
        lines = design_contours.design_contours(plane())
        index = [line for line in lines if line.is_index]
        self.assertEqual(sorted({line.elevation for line in index}), [300.0, 305.0, 310.0, 315.0, 320.0, 325.0, 330.0])
        for line in lines:
            with self.subTest(elevation=line.elevation):
                self.assertTrue(np.all(line.xyz[:, 2] == line.elevation))
                traced = line.elevation - 0.25 if line.is_index else line.elevation
                found = plane_z(line.xyz[:, 0], line.xyz[:, 1])
                self.assertLess(float(np.max(np.abs(found - traced))), 1e-3)

    def test_without_offset_they_are_the_006_contours(self) -> None:
        """RF-006-18: con el desfase a 0, las curvas son las de la 006 con los mismos valores, bit a bit."""
        raster, _flat = stepped_pit(ripple_m=5e-4)
        rules = {"interval_m": 1.0, "index_every_m": 5.0, "simplify_m": 0.2, "min_length_m": 2.5}
        found = design_contours.design_contours(raster, index_offset_m=0.0, **rules)
        expected = gis_contours.contours_from_raster(raster, index_offset_m=0.0, **rules)
        self.assertEqual(len(found), len(expected))
        for got, want in zip(found, expected, strict=True):
            self.assertEqual((got.elevation, got.is_index, got.closed), (want.elevation, want.is_index, want.closed))
            self.assertEqual(got.xyz.tobytes(), want.xyz.tobytes())

    def test_z_rewritten_to_the_nominal_level(self) -> None:
        """A4 («como el guion de la referencia»): la Z de cada vértice de una maestra se reescribe a su cota nominal aunque lo trazado venga de otra cota
        (una línea con otra Z, como la daría otro trazador); las que no son maestras no se tocan y las entradas no se modifican."""
        given = [gis_contours.ContourLine(np.array([[0.0, 0.0, 299.75], [1.0, 0.0, 299.7500001]]), 300.0, True, False),
                 gis_contours.ContourLine(np.array([[0.0, 1.0, 301.0], [1.0, 1.0, 301.0]]), 301.0, False, False)]
        before = [line.xyz.copy() for line in given]
        found = design_contours.nominal_levels(given)
        self.assertEqual(found[0].xyz[:, 2].tolist(), [300.0, 300.0])
        self.assertEqual(found[0].xyz[:, :2].tobytes(), given[0].xyz[:, :2].tobytes())
        self.assertIs(found[1], given[1])
        for line, xyz in zip(given, before, strict=True):
            self.assertEqual(line.xyz.tobytes(), xyz.tobytes())

    def test_steps_yield_and_return_the_same(self) -> None:
        """RF-028-24: el generador cede el hilo y su valor es el de una vez; avance hasta 1 y cancelación (``JobCancelled``)."""
        raster = plane()
        seen: list[float] = []
        work = design_contours.design_contours_steps(raster, progress=lambda fraction, _text: seen.append(fraction))
        steps = 0
        while True:
            try:
                next(work)
                steps += 1
            except StopIteration as done:
                found = done.value
                break
        self.assertGreaterEqual(steps, 1)
        self.assertEqual(seen[-1], 1.0)
        once = design_contours.design_contours(raster)
        self.assertEqual([line.xyz.tobytes() for line in found], [line.xyz.tobytes() for line in once])
        with self.assertRaises(import_geoblender("jobs.worker_api").JobCancelled):
            design_contours.design_contours(raster, cancelled=lambda: True)

    def test_bad_values_are_rejected(self) -> None:
        """Un valor fuera de su rango es ``ParamError`` con su clave; una superficie que no es una rejilla, un error del programa."""
        with self.assertRaises(core_params.ParamError) as caught:
            design_contours.design_contours(plane(), index_offset_m=101.0)
        self.assertIn("des.contours.index_offset_m", str(caught.exception.field))
        with self.assertRaises(TypeError):
            design_contours.design_contours(np.zeros((3, 3)))


class TableTest(unittest.TestCase):
    """La tabla ``des_dcn_`` en un GeoPackage en memoria con la estructura del proyecto."""

    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        gpkg_base.create_base(self.conn, CRS)

    def test_rows_and_round_trip_bit_for_bit(self) -> None:
        """Plan §5.2: una fila por curva, ``LINESTRING`` con Z (absoluta en float64; la cerrada, con su primer vértice repetido),
        ``elevation_m``, ``is_index`` (0 o 1) y ``length_m`` (la de :attr:`ContourLine.length_m`); leída, la misma curva bit a bit, con
        su cierre. Escribir otra vez sustituye las filas."""
        raster, _flat = stepped_pit()
        lines = design_contours.design_contours(raster, simplify_m=0.2, min_length_m=2.5)
        self.assertTrue(any(line.closed for line in lines))
        self.assertTrue(any(line.is_index for line in lines) and not all(line.is_index for line in lines))
        self.assertEqual(design_contours.COLUMN_NAMES, ("elevation_m", "is_index", "length_m"))
        rows = design_contours.contour_rows(lines, CRS.epsg)
        self.assertEqual([row[1:] for row in rows], [(line.elevation, int(line.is_index), line.length_m) for line in lines])
        table = provenance.dataset_locator("dcn", "Corta", "V01")
        with self.conn:
            design_contours.write_contours_table(self.conn, table, rows, srs_id=CRS.epsg, identifier="Curvas Corta V01")
        found = design_contours.read_contours_table(self.conn, table)
        self.assertEqual(len(found), len(lines))
        for got, want in zip(found, lines, strict=True):
            self.assertEqual((got.elevation, got.is_index, got.closed), (want.elevation, want.is_index, want.closed))
            self.assertEqual(got.xyz.tobytes(), want.xyz.tobytes())
        with self.conn:
            design_contours.write_contours_table(self.conn, table, rows[:3], srs_id=CRS.epsg, identifier="Curvas Corta V01")
        self.assertEqual(len(design_contours.read_contours_table(self.conn, table)), 3)
        geometry = self.conn.execute("SELECT geometry_type_name, z, srs_id FROM gpkg_geometry_columns WHERE table_name = ?",
                                     (table,)).fetchone()
        self.assertEqual(geometry, ("LINESTRING", 1, 25830))


if __name__ == "__main__":
    unittest.main()
