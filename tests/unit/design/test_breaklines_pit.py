# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura de una corta (spec 028, T16; HU-028-3; RF-028-16; plan 028 §5.2, §5.3 y §5.4 A5).

``design.breaklines.from_pit`` toma las polilíneas de la corta tal como las da la capa de la versión (``design.pit_layer``: las filas de
``des_pit_<vNN>`` o, sin leer la tabla, las de ``pit_layer_rows``) y el ancho de sus rampas (``des_prl_``), **sin muestrear nada**:

- **pie y cresta** → ``toe`` y ``crest`` con la cota de su banco (la Z guardada, ni redondeada ni supuesta en un múltiplo de nada) y la
  altura de su banco (cresta − pie); una cresta que sigue al terreno es de cota variable (``level_m`` vacío);
- **cada rampa** (018 y 032) → sus dos bordes, ``ramp_toe`` (el de la pared que sube) y ``ramp_crest`` (el del lado de la corta), con la
  Z de su rasante en cada estación, **de cota variable** y con su pendiente (%); la banda, las revueltas y los rellanos de la capa no
  son roturas aparte (son la misma rampa).

Sin proyecto: los casos son filas sintéticas (inventadas) en coordenadas absolutas. La operación ``des.breaklines`` con un proyecto y
una corta calculada de verdad está en ``milestone_breaklines_pit.py`` (hito: tarda más de 1 s); CE-028-04, en
``tests/referencia/des/test_ref_breaklines_pit.py``.
"""

from __future__ import annotations

import math
import sqlite3
import unittest
from typing import Any

import numpy as np

from tests.support import constraints_fixtures as cfx
from tests.support.package import import_geoblender

base = import_geoblender("core.gpkg.base")
breaklines = import_geoblender("design.breaklines")
contract = import_geoblender("core.provenance.contract")
i18n = import_geoblender("core.i18n")
pit_layer = import_geoblender("design.pit_layer")
provenance = import_geoblender("design.provenance")

X0, Y0 = 731_250.0, 4_412_870.0
"""La esquina de la corta sintética (absolutas, inventadas)."""
CENTER = (X0 + 100.0, Y0 + 100.0)
FLOOR_M = 287.4
"""La cota del pie del primer banco (inventada; no es un múltiplo de 5)."""
HEIGHT_M = 7.3
BENCHES = 4
FOOT_HALF_M = 40.0
SETBACK_M = 3.4
BERM_M = 8.6
RAMP_HALF_M = 5.25
GRADIENT_PCT = 9.5
RAMP_START_M = -30.0
"""Dónde empieza el eje de la rampa en el lado sur, desde el centro de la corta (m, hacia el este)."""


def square(half: float, z: float | np.ndarray, center: tuple[float, float] = CENTER) -> np.ndarray:
    """Un anillo cuadrado antihorario de 4 vértices (sin repetir el primero) de semilado ``half`` y cota ``z``."""
    cx, cy = center
    xy = np.array([[cx - half, cy - half], [cx + half, cy - half], [cx + half, cy + half], [cx - half, cy + half]], dtype=np.float64)
    return np.column_stack([xy, np.broadcast_to(np.asarray(z, dtype=np.float64), (4,))])


def levels(bench: int) -> tuple[float, float]:
    """La cota del pie y de la cresta del banco ``bench`` (m)."""
    foot = FLOOR_M + bench * HEIGHT_M
    return foot, foot + HEIGHT_M


def ramp_axis(stations: int = 17) -> np.ndarray:
    """El eje de la rampa del banco 0: recto hacia el este, fuera del pie por el sur a ``RAMP_HALF_M`` (como la de la 018, «pegada al
    pie»), con la rasante a ``GRADIENT_PCT`` desde el pie hasta la cresta del banco."""
    run = HEIGHT_M / (GRADIENT_PCT / 100.0)
    s = np.linspace(0.0, run, stations)
    x = CENTER[0] + RAMP_START_M + s
    y = np.full_like(s, CENTER[1] - FOOT_HALF_M - RAMP_HALF_M)
    return np.column_stack([x, y, FLOOR_M + GRADIENT_PCT / 100.0 * s])


def pit_rows(code: str = "PIT-001", *, ramp: bool = True, band: bool = False, terrain_crest: bool = False) -> list[Any]:
    """Las filas de la capa de una corta sintética de ``BENCHES`` bancos cuadrados como las da ``pit_layer_rows`` (los anillos sin
    repetir el primer vértice, ``closed``): pie y cresta de cada banco y, si se pide, la rampa del banco 0 (y la banda de una rampa por
    guía). ``terrain_crest``: la cresta del último banco sigue al terreno (cotas distintas en cada vértice)."""
    rows = []
    ordinal = 0
    for bench in range(BENCHES):
        foot, crest = levels(bench)
        half = FOOT_HALF_M + bench * (SETBACK_M + BERM_M)
        ordinal += 1
        rows.append(pit_layer.PitLayerRow(code, "Corta sintética", "current", bench, "foot", square(half, foot), ordinal=ordinal, z_m=foot,
                                          length_m=8.0 * half, closed=True))
        top: float | np.ndarray = crest
        if terrain_crest and bench == BENCHES - 1:
            top = np.array([crest, crest + 0.8, crest + 1.6, crest + 0.4])
        ordinal += 1
        rows.append(pit_layer.PitLayerRow(code, "Corta sintética", "current", bench, "crest", square(half + SETBACK_M, top), ordinal=ordinal,
                                          z_m=crest, length_m=8.0 * (half + SETBACK_M), closed=True))
    if ramp:
        axis = ramp_axis()
        ordinal += 1
        rows.append(pit_layer.PitLayerRow(code, "Corta sintética", "current", 0, "ramp", axis, ordinal=ordinal, ramp="rampa",
                                          length_m=float(np.hypot(*np.diff(axis[:, :2], axis=0).T).sum())))
        if band:
            ring = pit_layer.band_ring(axis, np.full(len(axis), RAMP_HALF_M), np.full(len(axis), RAMP_HALF_M))
            ordinal += 1
            rows.append(pit_layer.PitLayerRow(code, "Corta sintética", "current", 0, "band", ring, ordinal=ordinal, ramp="rampa",
                                              length_m=1.0, closed=True))
    return rows


def ramp_sides(code: str = "PIT-001", left: float = RAMP_HALF_M, right: float = RAMP_HALF_M) -> Any:
    count = len(ramp_axis())
    return breaklines.RampSides(code, "rampa", 0, np.full(count, left), np.full(count, right))


def by_kind(found: Any, kind: str) -> list[Any]:
    return [line for line in found.lines if line.kind == kind]


class DeclarationsTest(unittest.TestCase):
    def test_the_operation_type(self) -> None:
        """RF-028-16 (plan §5.1 y §5.2): ``des.breaklines`` es de versión, del módulo ``des`` en la 1.0, repetible y **no** reproducible
        (se repite desde lo vigente, como las curvas); escribe solo ``des_dbk_``; la lanza «Curvas y líneas de rotura del diseño…»
        (RF-028-23); reúne ella misma lo vigente (una corta descartada sale de sus entradas); su nombre, en español."""
        self.assertEqual(provenance.BREAKLINES, "des.breaklines")
        (declared,) = provenance.BREAKLINE_OPERATION_TYPES
        self.assertIs(provenance.OPERATION_TYPES_BY_NAME[provenance.BREAKLINES], declared)
        self.assertEqual(provenance.BREAKLINE_VERSION_TYPES, ("des.breaklines",))
        self.assertEqual((declared.outputs, declared.figures, declared.scope, declared.settings), (("dbk",), (), "version", ()))
        self.assertFalse(declared.reproducible)
        self.assertTrue(declared.drops_discarded)
        self.assertEqual(declared.commands, ("geoblender.gis_export_breaklines",))
        self.assertEqual(i18n.translate("es", declared.label_msgid), "Líneas de rotura de una superficie de diseño")

        def recompute(_request: object) -> object:
            return None

        (built,) = provenance.breakline_operation_defs({provenance.BREAKLINES: recompute})
        self.assertIsInstance(built, contract.OperationDef)
        self.assertEqual((built.op_type, built.version, built.module, built.scope, built.repeatable),
                         ("des.breaklines", "1.0", "des", "version", True))
        self.assertIs(built.recompute, recompute)
        self.assertIsNone(built.reproduce)
        with self.assertRaises(ValueError):
            provenance.breakline_operation_defs({})

    def test_the_data_family(self) -> None:
        """Plan §5.2: ``des_dbk_<superficie>_<vNN>``, una capa de líneas con Z del GeoPackage del proyecto con su papel, una por operación,
        no editable a mano en QGIS (RF-008-56); su prefijo no es el comienzo de otro ni su papel, el de otra familia."""
        self.assertEqual((provenance.BREAKLINES_TABLE, provenance.BREAKLINES_ROLE), ("dbk", "breaklines"))
        (family,) = provenance.BREAKLINE_DATA_FAMILIES
        self.assertIs(provenance.FAMILIES_BY_CODE["dbk"], family)
        self.assertEqual((family.kind, str(family.store), family.role, family.extension, family.named, family.qgis_editable),
                         ("vector", "gpkg", "breaklines", "", True, False))
        spec = provenance.dataset_spec("dbk", "Corta Norte", "V02", crs_epsg=25830)
        self.assertEqual((spec.name, spec.locator, spec.role), ("des_dbk_corta_norte", "des_dbk_corta_norte_v02", "breaklines"))
        others = [item for item in provenance.FAMILIES_BY_CODE.values() if item is not family]
        self.assertFalse([item.code for item in others if item.prefix.startswith(family.prefix) or family.prefix.startswith(item.prefix)])
        self.assertNotIn(family.role, {item.role for item in others})

    def test_settings_and_inputs_are_ready_for_the_other_sources(self) -> None:
        """Plan §5.3 (T16 a T20): los ajustes llevan el nombre, la superficie, **las fuentes** (la corta, la primera; las bermas, de la
        T17, en ``test_breaklines_berms``; las pistas y los bordes las añaden sus tareas) y las cortas por código; las entradas, la
        superficie (papel ``surface``, congelada si se pide) y, de cada corta, sus polilíneas y sus rampas con sus papeles."""
        self.assertEqual(breaklines.SOURCES[0], "pit")
        settings = breaklines.breakline_settings("Corta Norte", "des_psf_corta_norte", sources=["pit"], pits=["PIT-002", "PIT-001"])
        self.assertEqual(settings, {"name": "Corta Norte", "surface": "des_psf_corta_norte", "sources": ["pit"], "pits": ["PIT-001", "PIT-002"], "roads": []})
        uses = breaklines.breakline_inputs("des_psf_corta_norte", [("des_pbl_corta_norte", "des_prl_corta_norte")], frozen="r1")
        self.assertEqual([(use.item, use.role, use.frozen) for use in uses],
                         [("des_psf_corta_norte", "surface", "r1"), ("des_pbl_corta_norte", "pit_polylines", None),
                          ("des_prl_corta_norte", "pit_ramps", None)])
        for wrong in ({"sources": ["pistas"]}, {"sources": []}, {"pits": ["PLT-001"]}, {"pits": ["PIT-001", "PIT-001"]}):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                breaklines.breakline_settings("Corta", "des_psf_corta", **wrong)


class BreaklineTest(unittest.TestCase):
    def test_the_kinds_and_what_a_line_carries(self) -> None:
        """Plan §5.2: los tipos de todas las fuentes (T16 a T19); la longitud en planta se calcula; una de cota fija tiene sus vértices a
        esa cota (±1 mm) y una de rampa **nunca** lleva cota (RF-028-16: no se fuerza a la de una berma)."""
        self.assertEqual(breaklines.KINDS, ("crest", "toe", "ramp_crest", "ramp_toe", "edge_cut", "edge_fill", "platform"))
        line = breaklines.Breakline([[X0, Y0, 287.4], [X0 + 3.0, Y0 + 4.0, 287.4004]], "toe", 287.4, 7.3, 0)
        self.assertEqual((line.length_m, line.level_m, line.bench_height_m, line.bench, line.gradient_pct), (5.0, 287.4, 7.3, 0, None))
        self.assertFalse(line.xyz.flags.writeable)
        with self.assertRaises(ValueError):
            breaklines.Breakline([[X0, Y0, 287.4], [X0 + 1.0, Y0, 287.402]], "toe", 287.4)
        with self.assertRaises(ValueError):
            breaklines.Breakline([[X0, Y0, 287.4], [X0 + 1.0, Y0, 287.5]], "ramp_toe", 287.4)
        with self.assertRaises(ValueError):
            breaklines.Breakline([[X0, Y0, 287.4], [X0 + 1.0, Y0, 287.5]], "berm")
        with self.assertRaises(ValueError):
            breaklines.Breakline([[X0, Y0, 287.4]], "crest")
        with self.assertRaises(ValueError):
            breaklines.Breakline([[X0, Y0, math.nan], [X0 + 1.0, Y0, 287.5]], "crest")


class FromPitTest(unittest.TestCase):
    def test_foot_and_crest_at_the_level_of_their_bench(self) -> None:
        """RF-028-16, A5: cada pie es un ``toe`` y cada cresta un ``crest`` con **la cota de su banco** —la Z guardada, bit a bit— y la
        altura de su banco (cresta − pie); los vértices, los de la polilínea con el anillo cerrado; la longitud, la de la planta."""
        found = breaklines.from_pit(pit_rows(ramp=False))
        self.assertEqual([(line.kind, line.bench) for line in found.lines],
                         [(kind, bench) for bench in range(BENCHES) for kind in ("toe", "crest")])
        for line, row in zip(found.lines, pit_rows(ramp=False), strict=True):
            with self.subTest(kind=line.kind, bench=line.bench):
                self.assertEqual(line.level_m, row.z_m)
                self.assertEqual(line.xyz.tobytes(), np.vstack([row.points, row.points[:1]]).tobytes())
                self.assertAlmostEqual(line.bench_height_m, HEIGHT_M, delta=1e-9)
                self.assertAlmostEqual(line.length_m, row.length_m, delta=1e-6)
                self.assertIsNone(line.gradient_pct)
        self.assertEqual(dict(found.discarded), {})

    def test_the_rows_read_from_the_layer_give_the_same_lines(self) -> None:
        """RF-018-33 y A5: las filas leídas de ``des_pit_<vNN>`` (``read_pit_layer``: el anillo con su primer vértice repetido) dan las
        mismas roturas bit a bit que las de ``pit_layer_rows``."""
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        base.create_base(conn, cfx.CRS)
        rows = pit_rows(band=True)
        pit_layer.write_pit_layer(conn, "des_pit_v01", rows, srs_id=cfx.CRS.epsg)
        read = pit_layer.read_pit_layer(conn, "des_pit_v01")
        direct = breaklines.from_pit(rows, [ramp_sides()])
        again = breaklines.from_pit(read, [ramp_sides()])
        self.assertEqual([(line.kind, line.level_m, line.bench, line.xyz.tobytes()) for line in again.lines],
                         [(line.kind, line.level_m, line.bench, line.xyz.tobytes()) for line in direct.lines])

    def test_a_crest_that_follows_the_terrain_has_a_variable_level(self) -> None:
        """RF-028-16: una cresta que sigue al terreno no se lleva a ninguna cota: sale de cota variable, con su Z, y su banco sin altura
        (no se sabe); el pie de ese banco conserva su cota."""
        found = breaklines.from_pit(pit_rows(ramp=False, terrain_crest=True))
        last = [line for line in found.lines if line.bench == BENCHES - 1]
        self.assertEqual([(line.kind, line.level_m is None, line.bench_height_m) for line in last],
                         [("toe", False, None), ("crest", True, None)])
        self.assertEqual(last[0].level_m, levels(BENCHES - 1)[0])
        self.assertEqual(sorted(set(last[1].xyz[:, 2].tolist())), sorted({levels(BENCHES - 1)[1] + dz for dz in (0.0, 0.8, 1.6, 0.4)}))

    def test_a_ramp_gives_its_two_edges_with_variable_level_and_its_grade(self) -> None:
        """RF-028-16, A5: la rampa da su ``ramp_toe`` (el borde de la pared, hacia fuera de la corta) y su ``ramp_crest`` (el del lado de
        la corta, sobre el pie): a su semiancho del eje, con la Z de la rasante en cada estación bit a bit, **sin cota** y con la pendiente
        de la rampa (%); su banco, el de la rampa. La banda de la capa no es otra rotura."""
        found = breaklines.from_pit(pit_rows(band=True), [ramp_sides()])
        axis = ramp_axis()
        (toe,) = by_kind(found, "ramp_toe")
        (crest,) = by_kind(found, "ramp_crest")
        self.assertEqual(len(found.lines), 2 * BENCHES + 2)
        for line, y in ((toe, CENTER[1] - FOOT_HALF_M - 2.0 * RAMP_HALF_M), (crest, CENTER[1] - FOOT_HALF_M)):
            with self.subTest(kind=line.kind):
                self.assertEqual((line.level_m, line.bench_height_m, line.bench), (None, None, 0))
                self.assertEqual(line.xyz[:, 2].tobytes(), axis[:, 2].tobytes())
                np.testing.assert_allclose(line.xyz[:, 0], axis[:, 0], rtol=0.0, atol=1e-9)
                np.testing.assert_allclose(line.xyz[:, 1], y, rtol=0.0, atol=1e-9)
                self.assertAlmostEqual(line.gradient_pct, GRADIENT_PCT, delta=1e-6)
                self.assertGreater(float(np.ptp(line.xyz[:, 2])), 7.0)

    def test_the_edges_are_the_two_sides_of_the_band_of_a_guide_ramp(self) -> None:
        """RF-032-23 y A5: con los semianchos asimétricos de una rampa por guía, los bordes son los dos lados de su banda (``band_ring``),
        bit a bit; el borde de la pared es el de fuera aunque el eje vaya en el otro sentido."""
        left, right = 4.0, 6.5
        sides = ramp_sides(left=left, right=right)
        found = breaklines.from_pit(pit_rows(), [sides])
        axis = ramp_axis()
        edge_left, edge_right = pit_layer.band_edges(axis, sides.left_m, sides.right_m)
        ring = pit_layer.band_ring(axis, sides.left_m, sides.right_m)
        self.assertEqual(np.vstack([edge_left, edge_right[::-1]]).tobytes(), ring.tobytes())
        self.assertEqual(by_kind(found, "ramp_crest")[0].xyz.tobytes(), edge_left.tobytes())
        self.assertEqual(by_kind(found, "ramp_toe")[0].xyz.tobytes(), edge_right.tobytes())
        reversed_rows = [row if row.kind != "ramp" else pit_layer.PitLayerRow(row.code, row.name, row.state, 0, "ramp", axis[::-1], ordinal=row.ordinal,
                                                                                ramp="rampa", length_m=row.length_m) for row in pit_rows()]
        back = breaklines.from_pit(reversed_rows, [ramp_sides(left=right, right=left)])
        np.testing.assert_allclose(by_kind(back, "ramp_toe")[0].xyz, edge_right[::-1], rtol=0.0, atol=1e-9)
        np.testing.assert_allclose(by_kind(back, "ramp_crest")[0].xyz, edge_left[::-1], rtol=0.0, atol=1e-9)

    def test_what_cannot_be_drawn_is_counted_with_its_reason(self) -> None:
        """Plan §5.3 («más un recuento de lo descartado y por qué»): una rampa sin su ancho, o sin pies ni crestas de su corta para saber
        de qué lado está la pared, no se dibuja y se cuenta con su motivo; nunca se inventa."""
        no_width = breaklines.from_pit(pit_rows())
        self.assertEqual(dict(no_width.discarded), {"ramp_without_width": 1})
        self.assertEqual(by_kind(no_width, "ramp_toe"), [])
        alone = [row for row in pit_rows() if row.kind == "ramp"]
        unknown = breaklines.from_pit(alone, [ramp_sides()])
        self.assertEqual((unknown.lines, dict(unknown.discarded)), ((), {"ramp_side_unknown": 1}))
        self.assertLessEqual({"ramp_without_width", "ramp_side_unknown", "ramp_degenerate", "pit_not_live"}, set(breaklines.DISCARD_REASONS))
        for reason in breaklines.DISCARD_REASONS:
            self.assertTrue(breaklines.discard_text(reason))

    def test_two_pits_keep_their_own_benches(self) -> None:
        """A5: con dos cortas, la altura de banco de cada una sale de sus propias líneas (el mismo banco en otra corta no se mezcla)."""
        other = [pit_layer.PitLayerRow("PIT-002", "Otra", "current", row.bench, row.kind,
                                       np.column_stack([row.points[:, :2] + [500.0, 0.0], row.points[:, 2] + (2.0 if row.kind == "crest" else 0.0)]),
                                       ordinal=row.ordinal, z_m=row.z_m + (2.0 if row.kind == "crest" else 0.0), length_m=row.length_m, closed=True)
                 for row in pit_rows(ramp=False)]
        found = breaklines.from_pit([*pit_rows(ramp=False), *other])
        heights = {round(line.bench_height_m, 6) for line in found.lines}
        self.assertEqual(heights, {round(HEIGHT_M, 6), round(HEIGHT_M + 2.0, 6)})


class RampSidesTest(unittest.TestCase):
    def test_read_from_the_ramps_of_a_pit(self) -> None:
        """RF-018-16, RF-032-23: el ancho de cada rampa sale de ``des_prl_``: el semiancho simétrico de la 018 (sin las columnas de la
        032, o con ellas vacías) y los dos semianchos de una rampa por guía, por estación y en el orden de la tabla."""
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE des_prl_a (fid INTEGER PRIMARY KEY, ramp TEXT, bench INTEGER, station INTEGER, x REAL, y REAL, level_m REAL, half_width_m REAL)")
        conn.executemany("INSERT INTO des_prl_a (ramp, bench, station, x, y, level_m, half_width_m) VALUES (?, ?, ?, ?, ?, ?, ?)",
                         [("r", 0, 1, X0, Y0, 287.4, 5.0), ("r", 0, 2, X0 + 10.0, Y0, 288.4, 5.0)])
        conn.execute("CREATE TABLE des_prl_b (fid INTEGER PRIMARY KEY, ramp TEXT, bench INTEGER, station INTEGER, x REAL, y REAL, level_m REAL, half_width_m REAL,"
                     " left_m REAL, right_m REAL, stretch TEXT)")
        conn.executemany("INSERT INTO des_prl_b (ramp, bench, station, x, y, level_m, half_width_m, left_m, right_m) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         [("g", 2, 1, X0, Y0, 300.0, 5.0, 4.0, 6.0), ("g", 2, 2, X0 + 10.0, Y0, 301.0, 5.5, 4.5, 6.5),
                          ("s", 1, 1, X0, Y0, 290.0, 3.0, None, None), ("s", 1, 2, X0 + 5.0, Y0, 290.5, 3.0, None, None)])
        (sym,) = breaklines.read_ramp_sides(conn, "des_prl_a", "PIT-001")
        self.assertEqual((sym.code, sym.ramp, sym.bench, sym.left_m.tolist(), sym.right_m.tolist()), ("PIT-001", "r", 0, [5.0, 5.0], [5.0, 5.0]))
        guide, plain = breaklines.read_ramp_sides(conn, "des_prl_b", "PIT-002")
        self.assertEqual((guide.ramp, guide.bench, guide.left_m.tolist(), guide.right_m.tolist()), ("g", 2, [4.0, 4.5], [6.0, 6.5]))
        self.assertEqual((plain.ramp, plain.left_m.tolist(), plain.right_m.tolist()), ("s", [3.0, 3.0], [3.0, 3.0]))


class TableTest(unittest.TestCase):
    def test_written_and_read_back_bit_for_bit(self) -> None:
        """Plan §5.2: ``des_dbk_`` es una capa ``LINESTRING`` con Z con ``kind``, ``level_m`` (vacía si la cota es variable),
        ``bench_height_m``, ``bench``, ``length_m`` y ``gradient_pct``; se escribe entera y se lee bit a bit."""
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        base.create_base(conn, cfx.CRS)
        found = breaklines.from_pit(pit_rows(), [ramp_sides()])
        self.assertEqual(breaklines.COLUMN_NAMES, ("kind", "level_m", "bench_height_m", "bench", "length_m", "gradient_pct"))
        table = "des_dbk_corta_v01"
        breaklines.write_breaklines_table(conn, table, breaklines.breakline_rows(found.lines, cfx.CRS.epsg), srs_id=cfx.CRS.epsg,
                                          identifier="Líneas de rotura corta V01")
        self.assertEqual(conn.execute("SELECT geometry_type_name, z, srs_id FROM gpkg_geometry_columns WHERE table_name = ?", (table,)).fetchone(),
                         ("LINESTRING", 1, cfx.CRS.epsg))
        read = breaklines.read_breaklines_table(conn, table)
        self.assertEqual(len(read), len(found.lines))
        for got, want in zip(read, found.lines, strict=True):
            self.assertEqual((got.kind, got.level_m, got.bench_height_m, got.bench, got.length_m, got.gradient_pct, got.xyz.tobytes()),
                             (want.kind, want.level_m, want.bench_height_m, want.bench, want.length_m, want.gradient_pct, want.xyz.tobytes()))
        self.assertEqual(conn.execute(f'SELECT COUNT(*) FROM "{table}" WHERE level_m IS NULL').fetchone(), (2,))
        breaklines.write_breaklines_table(conn, table, breaklines.breakline_rows(found.lines[:1], cfx.CRS.epsg), srs_id=cfx.CRS.epsg, identifier="x")
        self.assertEqual(len(breaklines.read_breaklines_table(conn, table)), 1)


if __name__ == "__main__":
    unittest.main()
