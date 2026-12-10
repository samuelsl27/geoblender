# SPDX-License-Identifier: GPL-3.0-or-later
"""Los filtros de las líneas de rotura (spec 028, T20; HU-028-3; RF-028-19; D-5; plan 028 §5.2 «Parámetros nuevos» y §5.4 A6.3).

**Los parámetros** (ADR-0027; ``des.breaklines.*``, de versión, todos HIPÓTESIS con los valores por defecto de D-5): la distancia máxima a
una celda de berma (1,5 m), a una cara (2,5 m) más inclinada que un ángulo (25°), la longitud mínima (6 m), el número mínimo de vértices
(4) y la tolerancia de simplificación (0,35 m).

**Qué se filtra** (``design.breaklines.filter_breaklines``, por fuente, :data:`FILTERED`):

- las **cabezas y los pies de la rejilla de bermas** (A6, también los de una cantera de la 014 al vuelo), los seis: cada vértice a no más
  de ``berm_dist_m`` de una celda de berma de su cota y de ``face_dist_m`` de una celda de cara (de pendiente mayor que ``face_min_deg``);
  los tramos que no se separan del resto, se cuentan; cada tramo que queda, con al menos ``min_vertices`` vértices y ``min_length_m`` de
  longitud en planta (si no, se cuenta) y simplificado con ``simplify_m``;
- los **bordes de excavación y de relleno** (A8, trazados en la rejilla como las bermas): vértices, longitud y simplificación;
- las **polilíneas exactas** (la corta, A5; las pistas, A7; los contornos de las plataformas): longitud y simplificación; sus vértices son
  estaciones del diseño, no celdas, y la corta se suma aunque la superficie sea otra (sin distancias a sus celdas).

Cada umbral descarta su caso sintético **y solo ese**: con ese umbral relajado, el caso vuelve y nada más cambia. Datos inventados.
"""

from __future__ import annotations

import math
import unittest
from types import MappingProxyType
from typing import Any

import numpy as np

from tests.support import design_fixtures as dfx
from tests.support.package import import_geoblender
from tests.unit.design import test_breaklines_berms as berm_cases
from tests.unit.design import test_breaklines_edges as edge_cases
from tests.unit.design import test_breaklines_pit as pit_cases

breaklines = import_geoblender("design.breaklines")
design_params = import_geoblender("design.params")
core_params = import_geoblender("core.params")
design_jobs = import_geoblender("design.jobs")
i18n = import_geoblender("core.i18n")
road_layer = import_geoblender("design.road_layer")

X0, Y0 = 512_870.0, 4_377_210.0
"""La esquina suroeste de la rejilla de los casos (absolutas, inventadas)."""
ROWS = COLS = 40
BERM_M = 1287.4
"""La berma de abajo (inventada; no es un múltiplo de 5)."""
FACE_CELL_RISE_M = 2.0
"""Lo que sube la cara por celda de 1 m: 63,4°."""
TOP_M = BERM_M + 4 * FACE_CELL_RISE_M
GENTLE_RISE_M = 0.2
"""Lo que sube o baja la ladera por celda: 11,3°."""
KEYS = ("des.breaklines.berm_dist_m", "des.breaklines.face_dist_m", "des.breaklines.face_min_deg", "des.breaklines.min_length_m",
        "des.breaklines.min_vertices", "des.breaklines.simplify_m")


def bench_case() -> tuple[Any, Any]:
    """La berma de abajo (columnas 0 a 19, filas 0 a 35) a 1 287,4 m, una cara de 63° (columnas 20 a 23) que sube hasta 1 295,4 m y la
    ladera suave (11°) que sigue subiendo hacia el este; al sur de la berma (filas 36 a 39), la ladera suave que baja: la berma acaba
    contra ella. La rejilla de bermas y la superficie (``Raster``)."""
    z = np.empty((ROWS, COLS))
    for col in range(COLS):
        if col < 20:
            z[:, col] = BERM_M
        elif col < 24:
            z[:, col] = BERM_M + FACE_CELL_RISE_M * (col - 19)
        else:
            z[:, col] = TOP_M + GENTLE_RISE_M * (col - 23)
    for row in range(36, ROWS):
        z[row, :20] = BERM_M - GENTLE_RISE_M * (row - 35)
    berm = np.full(z.shape, np.nan)
    berm[:36, :20] = BERM_M
    grid = dfx.grid_from(ROWS, COLS, 1.0, west=X0, south=Y0)
    return dfx.raster(grid, berm), dfx.raster(grid, z)


def line(kind: str, level: float, xy: list[tuple[float, float]]) -> Any:
    """Una rotura de cota fija ``level`` por los puntos locales ``xy``."""
    points = np.asarray(xy, dtype=np.float64) + (X0, Y0)
    return breaklines.Breakline(np.column_stack([points, np.full(len(points), level)]), kind, level, 8.0, 0)


def column(x: float, first: float, last: float, step: float = 1.0) -> list[tuple[float, float]]:
    return [(x, y) for y in np.arange(first, last + step / 2, step)]


CASES = {
    "good": line("toe", BERM_M, column(20.0, 15.0, 35.0)),
    "far_from_berm": line("toe", BERM_M, column(24.0, 15.0, 35.0)),
    "far_from_face": line("toe", BERM_M, column(12.0, 15.0, 35.0)),
    "gentle_slope": line("crest", BERM_M, [(x, 4.0) for x in np.arange(0.5, 8.6, 1.0)]),
    "too_short": line("toe", BERM_M, column(20.0, 5.0, 9.0)),
    "too_few_vertices": line("toe", BERM_M, column(20.0, 12.0, 22.0, 5.0)),
}
"""Las roturas de los casos: la buena (el pie de la cara), una a la cota de la berma en lo alto de la cara (a 4 m de la berma), una en medio
de la berma (a 7 m de la cara), la cabeza de la berma contra la ladera suave del sur (de 11°: no es una cara), una de 4 m y una de 3
vértices."""
EXPECTED = {"far_from_berm": "far_from_berm", "far_from_face": "far_from_face", "gentle_slope": "far_from_face", "too_short": "too_short",
            "too_few_vertices": "too_few_vertices"}
"""El motivo con que se descarta cada caso con los umbrales de D-5."""
RELAXED = {"far_from_berm": {"berm_dist_m": 5.0}, "far_from_face": {"face_dist_m": 8.0}, "gentle_slope": {"face_min_deg": 10.0},
           "too_short": {"min_length_m": 3.0}, "too_few_vertices": {"min_vertices": 3}}
"""El umbral que, relajado, devuelve cada caso (y solo ese)."""


def run(filters: Any, cases: dict[str, Any] = CASES) -> tuple[dict[str, Any], dict[str, int]]:
    """Las roturas que quedan de ``cases`` (por el nombre del caso, la línea filtrada; un caso con un solo trozo) y lo descartado."""
    berm, surface = bench_case()
    kept: dict[str, Any] = {}
    discarded: dict[str, int] = {}
    for name, item in cases.items():
        found = breaklines.filter_breaklines(breaklines.Breaklines((item,)), breaklines.SOURCE_BERMS, filters, berms=berm, surface=surface)
        if found.lines:
            (kept[name],) = found.lines
        for reason, count in found.discarded.items():
            discarded[reason] = discarded.get(reason, 0) + count
    return kept, discarded


def register_filter_params(case: type[unittest.TestCase]) -> None:
    """Registra las definiciones de los filtros que falten y las quita al terminar (las demás de ``des`` se quedan)."""
    missing = tuple(item for item in design_params.BREAKLINE_DEFINITIONS if item.key not in core_params.DEFINITIONS)
    if not missing:
        return
    core_params.register_definitions(missing)

    def undo() -> None:
        ids = {id(item) for item in missing}
        others = [item for item in core_params.DEFINITIONS.values() if item.module == "des" and id(item) not in ids]
        core_params.unregister_definitions("des")
        if others:
            core_params.register_definitions(others)

    case.addClassCleanup(undo)


class ParamsTest(unittest.TestCase):
    def test_the_six_parameters_of_d5(self) -> None:
        """D-5 (ADR-0027, plan §5.2): la familia ``des.breaklines`` con sus seis umbrales, de versión, **HIPÓTESIS** con los valores por
        defecto de D-5 y su unidad, del requisito RF-028-19, con su nombre en los dos idiomas; los filtros, por defecto, son esos."""
        found = {item.key: item for item in design_params.BREAKLINE_DEFINITIONS}
        self.assertEqual(tuple(found), KEYS)
        self.assertEqual(dict(design_params.BREAKLINE_PARAMS), found)
        wanted = {KEYS[0]: ("float", "m", 1.5), KEYS[1]: ("float", "m", 2.5), KEYS[2]: ("float", "deg", 25.0), KEYS[3]: ("float", "m", 6.0),
                  KEYS[4]: ("int", "-", 4), KEYS[5]: ("float", "m", 0.35)}
        for key, item in found.items():
            with self.subTest(key=key):
                self.assertEqual((str(item.value_type), item.unit, item.default), wanted[key])
                self.assertEqual((str(item.kind), item.scope, item.requirements), ("HIPÓTESIS", "version", ("RF-028-19",)))
                self.assertIn("D-5", item.source)
                self.assertNotEqual(i18n.translate("es", item.label_msgid), item.label_msgid)
                self.assertEqual(item.module, "des")
        self.assertEqual(breaklines.FILTER_PARAMS, KEYS)
        self.assertEqual(dict(breaklines.BreaklineFilters().params()), {key: found[key].default for key in KEYS})
        with self.assertRaises(core_params.ParamError):
            breaklines.BreaklineFilters(min_length_m=-1.0)
        with self.assertRaises(core_params.ParamError):
            breaklines.BreaklineFilters(face_min_deg=95.0)

    def test_the_values_of_the_operation(self) -> None:
        """Plan §5.2: los filtros salen de los parámetros que leyó la operación (clave → valor) y vuelven a ellos; los que no leyó, con el
        valor por defecto de D-5."""
        values = {KEYS[0]: 2.0, KEYS[3]: 7.5, KEYS[4]: 5}
        filters = breaklines.BreaklineFilters.from_params(values)
        self.assertEqual((filters.berm_dist_m, filters.min_length_m, filters.min_vertices, filters.simplify_m), (2.0, 7.5, 5, 0.35))
        self.assertEqual(breaklines.BreaklineFilters.from_params(filters.params()), filters)

    def test_what_is_filtered_in_each_source(self) -> None:
        """RF-028-19 (D-5) y plan §5.4 A6.3: los seis umbrales, en las cabezas y los pies de la rejilla de bermas; vértices, longitud y
        simplificación en los bordes trazados en la rejilla; longitud y simplificación en las polilíneas exactas (corta, pistas y
        plataformas). Los motivos nuevos, con su texto."""
        every = ("berm_dist_m", "face_dist_m", "face_min_deg", "min_length_m", "min_vertices", "simplify_m")
        self.assertEqual(dict(breaklines.FILTERED), {"pit": ("min_length_m", "simplify_m"), "berms": every, "roads": ("min_length_m", "simplify_m"),
                                                     "edges": ("min_length_m", "min_vertices", "simplify_m"),
                                                     "platforms": ("min_length_m", "simplify_m")})
        for reason in ("far_from_berm", "far_from_face", "too_short", "too_few_vertices"):
            self.assertTrue(breaklines.discard_text(reason))


class EachThresholdTest(unittest.TestCase):
    def test_each_threshold_discards_its_case_and_only_that(self) -> None:
        """RF-028-19: con los umbrales de D-5 queda solo la buena y cada caso se descarta con su motivo, uno por caso; relajando cada umbral
        vuelve su caso y nada más cambia."""
        kept, discarded = run(breaklines.BreaklineFilters())
        self.assertEqual(sorted(kept), ["good"])
        counted: dict[str, int] = {}
        for reason in EXPECTED.values():
            counted[reason] = counted.get(reason, 0) + 1
        self.assertEqual(discarded, counted)
        for name, change in RELAXED.items():
            with self.subTest(case=name):
                kept_now, discarded_now = run(breaklines.BreaklineFilters(**change))
                self.assertEqual(sorted(kept_now), sorted(["good", name]))
                expected = dict(counted)
                expected[EXPECTED[name]] -= 1
                self.assertEqual(discarded_now, {reason: count for reason, count in expected.items() if count})

    def test_the_simplification(self) -> None:
        """D-5: la buena (recta, 21 vértices) se simplifica a sus dos extremos; una que zigzaguea 0,2 m (menos que 0,35 m) también, y con
        una tolerancia de 0,1 m conserva sus vértices; sin simplificación, todos. La cota, la altura, el banco y el tipo no cambian; la
        longitud es la de la línea simplificada."""
        zigzag = line("toe", BERM_M, [(20.0 + (0.2 if k % 2 else 0.0), 15.0 + k) for k in range(21)])
        kept, discarded = run(breaklines.BreaklineFilters(), {"good": CASES["good"], "zigzag": zigzag})
        self.assertEqual(discarded, {})
        for name in ("good", "zigzag"):
            found = kept[name]
            source = CASES["good"] if name == "good" else zigzag
            self.assertEqual(found.xyz.tolist(), [source.xyz[0].tolist(), source.xyz[-1].tolist()])
            self.assertEqual((found.kind, found.level_m, found.bench_height_m, found.bench), ("toe", BERM_M, 8.0, 0))
            self.assertAlmostEqual(found.length_m, 20.0, delta=1e-9)
        fine, _ = run(breaklines.BreaklineFilters(simplify_m=0.1), {"zigzag": zigzag})
        self.assertEqual(len(fine["zigzag"].xyz), 21)
        raw, _ = run(breaklines.BreaklineFilters(simplify_m=0.0), {"good": CASES["good"]})
        self.assertEqual(raw["good"].xyz.tobytes(), CASES["good"].xyz.tobytes())

    def test_a_line_is_split_where_it_leaves_the_face(self) -> None:
        """RF-028-19: la cabeza de la berma contra la ladera del sur, entera (de x = 0,5 a 19,5 m), conserva solo el trozo a menos de
        2,5 m de la cara (de 16,5 a 19,5 m: 3 m, más corto que 6 m, también se descarta): un tramo lejos de la cara y un trozo corto; con
        una longitud mínima de 2 m queda ese trozo."""
        whole = line("crest", BERM_M, [(x, 4.0) for x in np.arange(0.5, 19.6, 1.0)])
        kept, discarded = run(breaklines.BreaklineFilters(), {"whole": whole})
        self.assertEqual((kept, discarded), ({}, {"far_from_face": 1, "too_short": 1}))
        kept, discarded = run(breaklines.BreaklineFilters(min_length_m=2.0, simplify_m=0.0), {"whole": whole})
        self.assertEqual(discarded, {"far_from_face": 1})
        self.assertEqual(kept["whole"].xyz[:, 0].tolist(), [X0 + 16.5, X0 + 17.5, X0 + 18.5, X0 + 19.5])

    def test_a_closed_line_kept_whole_stays_closed(self) -> None:
        """Un pie cerrado entero (el anillo de un fondo) sigue cerrado al simplificarlo, con al menos tres vértices distintos."""
        surface = np.full((30, 30), BERM_M + 8.0)
        surface[5:25, 5:25] = BERM_M
        surface[4, 4:26] = surface[25, 4:26] = surface[4:26, 4] = surface[4:26, 25] = BERM_M + 4.0
        berm = np.where(surface == BERM_M, BERM_M, np.nan)
        found = breaklines.from_berm_grid(*berm_cases.rasters(berm, surface))
        (ring,) = found.lines
        berms, raster = berm_cases.rasters(berm, surface)
        (kept,) = breaklines.filter_breaklines(found, breaklines.SOURCE_BERMS, breaklines.BreaklineFilters(), berms=berms, surface=raster).lines
        self.assertEqual(kept.xyz[0].tolist(), kept.xyz[-1].tolist())
        self.assertGreaterEqual(len(kept.xyz), 4)
        self.assertLess(len(kept.xyz), len(ring.xyz))
        self.assertTrue(bool(np.all(kept.xyz[:, 2] == BERM_M)))


class SourcesTest(unittest.TestCase):
    def test_the_berm_grid_against_a_gentle_hillside(self) -> None:
        """RF-028-19 y T17: de la rejilla de bermas del caso, la berma da su pie contra la cara (entero) y su cabeza contra la ladera suave
        del sur; esa cabeza, lejos de la cara, se descarta y del pie no se pierde nada. Por ``breaklines_from`` con los filtros, lo mismo;
        sin filtros, lo de la T17."""
        berm, surface = bench_case()
        raw = breaklines.from_berm_grid(berm, surface)
        self.assertEqual(sorted(item.kind for item in raw.lines), ["crest", "toe"])
        sources = breaklines.BreaklineSources(("berms",), berms="des_brm_caso", filters=breaklines.BreaklineFilters())
        found = breaklines.breaklines_from(sources, surface, berm)
        self.assertEqual([(item.kind, item.level_m) for item in found.lines], [("toe", BERM_M)])
        self.assertEqual(found.discarded["far_from_face"], 1)
        (toe,) = found.lines
        (raw_toe,) = [item for item in raw.lines if item.kind == "toe"]
        self.assertAlmostEqual(toe.length_m, raw_toe.length_m, delta=1e-9)
        unfiltered = breaklines.breaklines_from(breaklines.BreaklineSources(("berms",), berms="des_brm_caso"), surface, berm)
        self.assertEqual([item.xyz.tobytes() for item in unfiltered.lines], [item.xyz.tobytes() for item in raw.lines])

    def test_the_exact_polylines_of_a_pit(self) -> None:
        """RF-028-19 en la corta (A5): sus polilíneas son exactas, así que no se miden contra la rejilla: la corta sintética entera queda
        (ninguna más corta que 6 m), sus vértices son de las polilíneas y sus cotas, las mismas; una cresta de 4 m se descarta."""
        rows = pit_cases.pit_rows()
        raw = breaklines.from_pit(rows, (pit_cases.ramp_sides(),))
        found = breaklines.filter_breaklines(raw, breaklines.SOURCE_PIT, breaklines.BreaklineFilters())
        self.assertEqual([(item.kind, item.level_m, item.bench) for item in found.lines], [(item.kind, item.level_m, item.bench) for item in raw.lines])
        for got, want in zip(found.lines, raw.lines, strict=True):
            original = {tuple(point) for point in want.xyz.tolist()}
            self.assertLessEqual({tuple(point) for point in got.xyz.tolist()}, original)
            self.assertEqual(got.gradient_pct, want.gradient_pct)
        self.assertEqual(dict(found.discarded), {})
        tiny = breaklines.Breakline(np.array([[X0, Y0, 300.1], [X0 + 4.0, Y0, 300.1]]), "crest", 300.1)
        found = breaklines.filter_breaklines(breaklines.Breaklines((tiny,)), breaklines.SOURCE_PIT, breaklines.BreaklineFilters())
        self.assertEqual((found.lines, dict(found.discarded)), ((), {"too_short": 1}))

    def test_the_edges_traced_on_the_grid(self) -> None:
        """RF-028-19 en los bordes (A8): sin distancias a una berma; un borde de excavación de una sola celda (anillo de 4 m) se descarta
        por corto, y los de la excavación y del relleno del caso de la T19 quedan, simplificados, con su tipo."""
        design, terrain = edge_cases.surfaces(edge_cases.cut_and_fill)
        values = np.array(design.values, copy=True)
        values[90, 90] -= 3.0
        design = dfx.raster(design.grid, values)
        raw = breaklines.edges(design, terrain)
        found = breaklines.filter_breaklines(raw, breaklines.SOURCE_EDGES, breaklines.BreaklineFilters())
        self.assertEqual(sorted(item.kind for item in raw.lines), ["edge_cut", "edge_cut", "edge_fill"])
        self.assertEqual(sorted(item.kind for item in found.lines), ["edge_cut", "edge_fill"])
        self.assertEqual(dict(found.discarded), {"too_short": 1})
        for item in found.lines:
            self.assertEqual(item.xyz[0].tolist(), item.xyz[-1].tolist())
            self.assertLess(len(item.xyz), max(len(other.xyz) for other in raw.lines))

    def test_the_road_edges_and_the_job(self) -> None:
        """RF-028-19 en las pistas (A7) y en el trabajo: los filtros van en la petición y el trabajo filtra igual que el cálculo directo; un
        trozo de borde de pista de menos de 6 m se descarta por corto."""
        axis = np.column_stack([X0 + np.array([2.0, 5.0]), np.full(2, Y0 + 20.0), np.array([1300.0, 1300.2])])
        road = road_layer.RoadLayerRow(code="RDW-001", name="Pista", class_name="", state="current", profile="", points=axis, width_m=4.0)
        _berm, surface = bench_case()
        raw = breaklines.from_roads((road,), surface)
        found = breaklines.filter_breaklines(raw, breaklines.SOURCE_ROADS, breaklines.BreaklineFilters())
        self.assertGreater(len(raw.lines), 0)
        self.assertEqual((found.lines, found.discarded["too_short"]), ((), len(raw.lines)))
        filters = breaklines.BreaklineFilters(min_length_m=7.5)
        sources = breaklines.BreaklineSources(("pit",), tuple(pit_cases.pit_rows()), (pit_cases.ramp_sides(),),
                                              discarded=MappingProxyType({}), filters=filters)
        params, _arrays = design_jobs.breakline_job_payload(sources)
        self.assertEqual(params["filters"], dict(filters.params()))
        plain, _arrays = design_jobs.breakline_job_payload(breaklines.BreaklineSources(("pit",)))
        self.assertIsNone(plain["filters"])


if __name__ == "__main__":
    unittest.main()
