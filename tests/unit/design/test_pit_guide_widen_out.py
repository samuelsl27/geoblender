# SPDX-License-Identifier: GPL-3.0-or-later
"""La guía fuera de la corta sin rampa, en «ampliar» (spec 032, T37; DIFF-032f, spec 0.8; HU-032-1 y 2; RF-032-03, 17 y 20; RNF-032-04).

En «ampliar», la guía **puede salir de la corta sin rampa** —la rampa ensancha la corta, como una revuelta excavada detrás de la cara—
siempre que quede dentro del **corte admitido**: en la corta de la 018, el límite sin los intocables (``cut_allowed & ~untouchable``); en el
frente de un avance de la 022, además, el dominio del frente dentro de la huella de la corta final de su fase (donde la final queda por
debajo del terreno), y sin bajar de la final. Fuera de él, la guía se rechaza (``des.pit_guide_outside``) con el punto por donde sale de
ese corte, y el mensaje lo dice; en «dentro», como hasta ahora, contra la huella de la corta sin rampa.

**El caso** (inventado): la pared de un banco de :class:`~tests.support.pit_guide_hand.StraightWall` (fondo a 400 m al sur de ``y = 0``,
cara de 60° hasta 410 m en ``y = 10/tan 60°`` y el terreno llano encima) y la guía de la T36 (``tests.unit.design.test_pit_guide_behind``): ``A``
(0, 16) → ``V`` (90, 16) → ``C``, 110 m a 150° a la izquierda, con la revuelta detrás de la cara en ``V``, de 400 a 409 m al 10 %. **Toda la
guía queda fuera de la corta sin rampa** (de 10 a 65 m más allá de la cresta): hoy se rechaza. En las dos piezas el eje es la guía (la
revuelta detrás de la cara, T36), la banda queda en el terreno llano y su desmonte es **el de la inserción continua de a mano de la T36**
(``oracle_cut_m3``, cuadratura de 0,2 m), en celdas de 0,5 m a ≤ 0,1 % (medido al escribir la prueba: −0,069 %, como en la T36), sin
terraplén:

- **la corta de la 018**: un fondo rectangular de 210 × 30 m con su pared norte en ``y = 0`` (un banco de 10 m, 60°, berma 5 m), en
  celdas de 0,5 m, con el límite entero (o recortado en ``y = 40`` m: la guía sale de él);
- **el frente de un avance de dos frentes** (el 1 al oeste de ``x`` = 140 m, el 2 al este), con la misma pared como excavación del avance y
  una corta final de su fase a 380 m que sube con 60° hasta el terreno en ``y`` = 87,32 m. La guía, 6 m más al norte (:data:`NORTH`), queda
  dentro de su huella; alargada, sale de ella, y con el frente 2 desde ``x`` = 60 m, entra en su dominio. Una final con un rellano a 406 m bajo
  la revuelta (la banda bajaría de la final: rechazo de la banda) y otra con uno a 403 m junto al primer tramo (la envolvente no baja de la
  final: se queda en ella y el desmonte es el de antes menos lo que la final deja). El desmonte, el mismo que en la corta (la misma banda en
  el mismo terreno llano, 12 filas más al norte).

Valores de prueba, inventados.
"""

from __future__ import annotations

import math
import unittest
from typing import Any

import numpy as np

from tests.support import pit_data as pd
from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender
from tests.unit.design import test_pit_guide_behind as behind

grid_mod = import_geoblender("gis.grid")
vector = import_geoblender("gis.vector")
messages = import_geoblender("design.messages")
model = import_geoblender("design.model")
pit_guide = import_geoblender("design.pit_guide")
pit_guide_front = import_geoblender("design.pit_guide_front")
pit_model = import_geoblender("design.pit_model")
pit_store = import_geoblender("design.pit_store")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
provenance = import_geoblender("design.provenance")
road_model = import_geoblender("design.road_model")
road_profiles = import_geoblender("design.road_profiles")

ORIGIN = np.array([700000.0, 4400000.0])
"""Un origen UTM inventado (las cuentas, en locales más él)."""
CELL_M = 0.5
LAYER = "gis_fea_guias"
RAMP = "rampa_norte"
GUIDE = (behind.A, behind.V, behind.C)
NORTH = np.array([0.0, 6.0])
"""Lo que se mueve la guía al norte en el frente: su cara general (la de los pies, con la pendiente general) es más tendida que la pared y,
en ``y`` = 16 m, el vértice de la revuelta quedaría dentro de la banda asentada (no iría detrás de la cara)."""
FRONT_GUIDE = tuple(point + NORTH for point in GUIDE)
LONG = (behind.A + NORTH, behind.V + NORTH, behind.V + NORTH + 150.0 * behind.U2)
"""La guía del frente con el segundo tramo de 150 m: llega a ``y`` = 97 m, fuera de la corta final del avance."""
START, TOP = 400.0, 409.0
WALL = behind.WALL
FINAL_FLOOR, FINAL_FOOT_Y = 380.0, 70.0
PER_MIL = 1e-3
COMMON = {provenance.TOLERANCE_FACE: 1.0}


def local(grid: Any) -> np.ndarray:
    xx, yy = grid.centers()
    return np.stack([xx - ORIGIN[0], yy - ORIGIN[1]], axis=-1)


def layer_of(points: Any) -> Any:
    line = np.asarray(points, dtype=np.float64) + ORIGIN
    return vector.FeatureLayer("line", (1,), (((line,),),), (vector.FieldColumn("nombre", "nombre", "TEXT"),), {"nombre": ("guía",)})


def road() -> Any:
    """Un perfil de pista de prueba con la banda de la T36 (W/2 = 4 m), pd 12 %, w = 5 m, R = 30 m y Rmín = 10 m."""
    return road_profiles.RoadProfile("pista_rampa", "PISTA_RAMPA", 2.0, 3.0, 0.5, 1.5, 12.0, hand.STATION_M, 10.0, 30.0, behind.RMIN_M, 53.0,
                                     31.0, 48.0, "Pista de transporte")


def ramp(mode: str = "widen") -> Any:
    values = {"type": "guide", "gradient_pct": 10.0, "road_profile": "pista_rampa", "guide": {"layer": LAYER, "feature": "guía"},
              "levels": {"start": START, "top": TOP}, "deviation_m": behind.ALLOWED_M, "margin_m": hand.MARGIN_M, "mode": mode,
              "hump_m": 0.0, "switchbacks": {"vertices": [2], "inner_radius": behind.INNER_M, "widening": behind.WIDENING_M,
                                             "gradient_pct": 0.0}}
    return pit_ramp_def.check_ramp(RAMP.upper(), RAMP, values, max_gradient_pct=12.0, road_profile_name="PISTA_RAMPA")


_CACHE: dict[str, Any] = {}


def oracle() -> float:
    """El desmonte de la inserción continua de a mano de la T36 (m³): la banda en el terreno llano, como aquí."""
    if "oracle" not in _CACHE:
        _CACHE["oracle"] = behind.oracle_cut_m3((-20.0, -15.0, 105.0, 85.0))
    return float(_CACHE["oracle"])


def seat_axis() -> np.ndarray:
    """El eje asentado de la T36 (locales): la guía por estaciones, con la revuelta detrás de la cara."""
    if "axis" not in _CACHE:
        _CACHE["axis"] = np.asarray(behind.seat_of(GUIDE, WALL.surface)[1].axis)
    return np.asarray(_CACHE["axis"])


# --- La corta de la 018 ---------------------------------------------------------------------------------------------------------


def pit_grid() -> Any:
    return grid_mod.Grid(ORIGIN[0] - 100.0, ORIGIN[1] + 90.0, CELL_M, CELL_M, int(250.0 / CELL_M), int(135.0 / CELL_M))


def pit_job(*, mode: str = "widen", points: Any = GUIDE, limit_y: float | None = None) -> Any:
    found = pit_grid()
    allowed = np.ones(found.shape, bool) if limit_y is None else local(found)[..., 1] < limit_y
    floor = np.array([(-80.0, -30.0), (130.0, -30.0), (130.0, 0.0), (-80.0, 0.0)]) + ORIGIN
    request = pit_model.PitRequest(name="Corta norte", fields=road_model.LayerFields("gis_fea_fondos", "nombre"), mode="up", start="terreno",
                                   level_field="cota_m", ramps=(RAMP,))
    return pit_model.PitJob(
        request=request, code="PIT-001", grid=found, start=np.full(found.shape, WALL.terrain_z), cut_allowed=allowed,
        fill_allowed=np.zeros(found.shape, bool), untouchable=np.zeros(found.shape, bool),
        sources=(pit_model.PitSource("fondo", floor, hand.FLOOR_Z_M),),
        params=pit_model.PitParams(arc_tol_m=pd.HYPOTHESES.arc_m, simplify_m=pd.HYPOTHESES.simplify_m),
        profile=model.BenchProfile("banco_prueba", "BANCO PRUEBA", hand.HEIGHT_M, hand.FACE_DEG, hand.BERM_M, hand.FLOOR_Z_M),
        road_profiles=(road(),), guides=(pit_model.GuideRamp(ramp(mode), layer_of(points), LAYER),))


def run(job: Any) -> Any:
    work = pit_store.compute_steps(job, (slice(0, job.grid.nrows), slice(0, job.grid.ncols)), COMMON, crs=pd.CRS, vertical=pd.VERTICAL)
    while True:
        try:
            next(work)
        except StopIteration as done:
            return done.value


class PitTest(unittest.TestCase):
    """RF-032-03 (DIFF-032f), 17 y 20 en la corta de la 018."""

    @classmethod
    def setUpClass(cls) -> None:
        if "pit" not in _CACHE:
            _CACHE["pit"] = run(pit_job())
        cls.outcome = _CACHE["pit"]
        (cls.guided,) = cls.outcome.extra["guide_ramps"]

    def test_a_the_guide_out_of_the_pit_forms_the_ramp(self) -> None:
        """RF-032-03 (DIFF-032f): la guía, entera fuera de la huella de la corta sin rampa (con ella, como hasta ahora, se rechaza), se admite
        en «ampliar» dentro del límite y la rampa se forma: el eje es la guía (la revuelta detrás de la cara de la T36) y sube de 400 a 409 m."""
        guided = self.guided
        grid = pit_grid()
        enclosure = WALL.surface(local(grid)) < WALL.terrain_z - 1e-6  # más que la huella de la corta sin rampa: la pared, indefinida
        with self.assertRaises(messages.DesignError) as caught:
            pit_guide.read_guide(layer_of(GUIDE), "guía", grid, enclosure, ramp=RAMP.upper(), code=RAMP, layer_name=LAYER,
                                 levels=pit_ramp_def.GuideLevels(START, TOP), floor_m=START, crest_m=WALL.terrain_z)
        self.assertEqual(caught.exception.code, "des.pit_guide_outside")
        self.assertEqual(guided.mode, "widen")
        self.assertEqual(guided.seat.behind, tuple(range(len(guided.seat.sigma))))
        np.testing.assert_allclose(np.asarray(guided.seat.axis) - ORIGIN, seat_axis(), rtol=0.0, atol=1e-6)
        (turn,) = guided.axis.turns
        self.assertFalse(turn.bulb)
        self.assertAlmostEqual(turn.deflection_deg, 150.0, delta=1e-6)
        path = guided.path
        self.assertAlmostEqual(float(path.axis[0, 2]), START, delta=1e-9)
        self.assertAlmostEqual(float(path.axis[-1, 2]), TOP, delta=1e-9)

    def test_b_the_band_is_excavated_and_counted(self) -> None:
        """RF-032-04 y 20: la banda, a su rasante; el desmonte de más, el de la inserción continua de a mano a ≤ 0,1 % (celdas de 0,5 m), sin
        terraplén ni su hallazgo (RF-032-16); el volumen de la corta, el de antes más ese desmonte (≤ 10⁻⁹ relativo)."""
        guided = self.guided
        cells = guided.cells
        inside = np.asarray(cells.inside, dtype=bool)
        here = np.asarray(guided.inserted.surface)[cells.rows, cells.cols]
        np.testing.assert_allclose(here[inside], np.asarray(cells.level)[inside], rtol=0.0, atol=1e-9)
        values = guided.figures.values
        self.assertLess(abs(values["des.pit_guide_cut_m3"] / oracle() - 1.0), PER_MIL, (values["des.pit_guide_cut_m3"], oracle()))
        self.assertEqual(values["des.pit_guide_fill_m3"], 0.0)
        self.assertEqual([item for item in guided.findings if item.kind is pit_model.FindingKind.RAMP_FILL], [])

    def test_c_out_of_the_limit_is_refused_where_it_leaves(self) -> None:
        """RF-032-03 (DIFF-032f): con el límite en ``y`` = 40 m, la misma guía sale de él por su segundo tramo y se rechaza
        (``des.pit_guide_outside``) con el punto por donde sale del corte admitido (a una celda de margen del límite, sobre la guía) y el
        mensaje lo dice."""
        with self.assertRaises(messages.DesignError) as caught:
            run(pit_job(limit_y=40.0))
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_outside")
        self.assertEqual((error.values["first"], error.values["second"]), (2, 3))
        point = np.array([error.values["x"], error.values["y"]]) - ORIGIN
        self.assertAlmostEqual(float(point[1]), 40.0 + CELL_M, delta=0.01)
        rel = point - behind.V
        self.assertLess(abs(float(rel[0] * behind.U2[1] - rel[1] * behind.U2[0])), 0.01)
        self.assertIn("sale del corte admitido de la corta", str(error))
        self.assertIn("leaves the admitted cut of the pit", messages.render(error.code, language="en", **error.values))

    def test_d_inside_is_refused_as_before(self) -> None:
        """RF-032-03: en «dentro», la misma guía se rechaza contra la huella de la corta sin rampa, como hasta ahora: sale por su primer
        vértice, y el mensaje habla de la corta."""
        with self.assertRaises(messages.DesignError) as caught:
            run(pit_job(mode="inside"))
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_outside")
        self.assertEqual((error.values["first"], error.values["second"]), (1, 2))
        self.assertAlmostEqual(float(error.values["x"]) - ORIGIN[0], 0.0, delta=1e-6)
        self.assertAlmostEqual(float(error.values["y"]) - ORIGIN[1], 16.0, delta=1e-6)
        self.assertIn("sale de la corta en", str(error))


# --- El frente de un avance ------------------------------------------------------------------------------------------------------


def front_grid() -> Any:
    return grid_mod.Grid(ORIGIN[0] - 60.0, ORIGIN[1] + 110.0, CELL_M, CELL_M, int(210.0 / CELL_M), int(150.0 / CELL_M))


def final_of(points: np.ndarray, shelf: tuple[float, float, float, float, float] | None = None) -> np.ndarray:
    """La corta final de la fase: 380 m al sur de ``y`` = 70 m y una cara de 60° hasta el terreno (410 m en ``y`` = 87,32 m); con ``shelf``
    (``x0, x1, y0, y1, z``), un rellano a ``z`` en ese recuadro."""
    y = points[..., 1]
    found = np.minimum(FINAL_FLOOR + hand.TAN_FACE * np.maximum(y - FINAL_FOOT_Y, 0.0), WALL.terrain_z)
    if shelf is not None:
        x0, x1, y0, y1, z = shelf
        box = (points[..., 0] >= x0) & (points[..., 0] <= x1) & (y >= y0) & (y <= y1)
        found = np.where(box, z, found)
    return found


def front(*, mode: str = "widen", points: Any = FRONT_GUIDE, east_x: float = 140.0, shelf: tuple[float, float, float, float, float] | None = None
          ) -> tuple[Any, Any, dict[str, np.ndarray]]:
    """El frente 1 (al oeste de ``east_x``; el 2, al este) del avance con la rampa: el resultado de ``front_steps``, la rejilla y sus superficies."""
    grid = front_grid()
    p = local(grid)
    ground = np.full(grid.shape, WALL.terrain_z)
    arrays = {"plain": WALL.surface(p), "ground": ground, "final": final_of(p, shelf), "domain": p[..., 0] < east_x}
    item = pit_guide_front.FrontRamp(ramp(mode), layer_of(points), LAYER, road())
    work = pit_guide_front.front_steps(arrays["plain"], grid, [item], ground=ground, before=ground, final=arrays["final"], domain=arrays["domain"],
                                       height_m=hand.HEIGHT_M, face_deg=hand.FACE_DEG, berm_m=hand.BERM_M, anchor_m=hand.FLOOR_Z_M)
    while True:
        try:
            next(work)
        except StopIteration as done:
            return done.value, grid, arrays


class FrontTest(unittest.TestCase):
    """RF-032-03 (DIFF-032f), 17 y 20 en el frente de un avance (RF-032-22)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.found, cls.grid, cls.arrays = front()
        (cls.guided,) = cls.found.ramps

    def test_a_the_guide_out_of_the_advance_forms_the_ramp(self) -> None:
        """RF-032-03 (DIFF-032f): fuera de lo excavado en el avance pero dentro de la corta final y del dominio del frente, la rampa se forma: el
        eje es la guía, como en la corta."""
        guided = self.guided
        self.assertEqual(guided.seat.behind, tuple(range(len(guided.seat.sigma))))
        np.testing.assert_allclose(np.asarray(guided.seat.axis) - ORIGIN - NORTH, seat_axis(), rtol=0.0, atol=1e-6)
        self.assertAlmostEqual(float(guided.path.axis[-1, 2]), TOP, delta=1e-9)

    def test_b_the_band_is_excavated_and_counted_without_going_below_the_final(self) -> None:
        """RF-032-04, 20 y 22: la banda a su rasante, el desmonte el de a mano a ≤ 0,1 % (y el de la corta), sin terraplén; nada baja de la final
        ni cambia fuera del dominio del frente."""
        guided = self.guided
        cells = guided.cells
        inside = np.asarray(cells.inside, dtype=bool)
        here = np.asarray(self.found.surface)[cells.rows, cells.cols]
        np.testing.assert_allclose(here[inside], np.asarray(cells.level)[inside], rtol=0.0, atol=1e-9)
        cut = guided.values["des.pit_guide_cut_m3"]
        self.assertLess(abs(cut / oracle() - 1.0), PER_MIL, (cut, oracle()))
        self.assertEqual(guided.values["des.pit_guide_fill_m3"], 0.0)
        self.assertEqual([item for item in guided.findings if item.kind is pit_model.FindingKind.RAMP_FILL], [])
        surface = np.asarray(self.found.surface)
        self.assertTrue(bool(np.all(surface >= self.arrays["final"] - 1e-9)))
        self.assertTrue(np.array_equal(surface[~self.arrays["domain"]], self.arrays["plain"][~self.arrays["domain"]]))
        if "pit" not in _CACHE:
            _CACHE["pit"] = run(pit_job())
        (in_pit,) = _CACHE["pit"].extra["guide_ramps"]
        self.assertAlmostEqual(cut, in_pit.figures.values["des.pit_guide_cut_m3"], delta=1e-9 * cut)

    def test_c_out_of_the_final_pit_is_refused_where_it_leaves(self) -> None:
        """RF-032-03 (DIFF-032f): la guía alargada sale de la huella de la corta final por su segundo tramo: rechazo con el punto por donde sale
        (a una celda de margen de donde la final llega al terreno) y el mensaje habla del corte admitido del avance."""
        with self.assertRaises(messages.DesignError) as caught:
            front(points=LONG)
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_outside")
        self.assertEqual((error.values["first"], error.values["second"]), (2, 3))
        y = float(error.values["y"]) - ORIGIN[1]
        crest = FINAL_FOOT_Y + (WALL.terrain_z - FINAL_FLOOR) / hand.TAN_FACE
        self.assertLess(crest, y)
        self.assertLess(y, crest + 2.0 * CELL_M + 0.01)
        self.assertIn("sale del corte admitido del avance", str(error))

    def test_d_into_the_other_front_is_refused(self) -> None:
        """RF-032-03 y RF-022-11: con el frente 2 desde ``x`` = 60 m, la guía entra en su dominio por el primer tramo: rechazo en ``x`` = 60,5 m."""
        with self.assertRaises(messages.DesignError) as caught:
            front(east_x=60.0)
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_outside")
        self.assertEqual((error.values["first"], error.values["second"]), (1, 2))
        self.assertAlmostEqual(float(error.values["x"]) - ORIGIN[0], 60.0 + CELL_M, delta=0.01)

    def test_e_inside_is_refused_as_before(self) -> None:
        """RF-032-03: en «dentro», contra lo excavado en el avance, como hasta ahora: sale por su primer vértice."""
        with self.assertRaises(messages.DesignError) as caught:
            front(mode="inside")
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_outside")
        self.assertEqual((error.values["first"], error.values["second"]), (1, 2))
        self.assertAlmostEqual(float(error.values["y"]) - ORIGIN[1], 22.0, delta=1e-6)

    def test_f_a_band_below_the_final_is_refused(self) -> None:
        """RF-032-03 y 17 (DIFF-032f: sin bajar de la final): con un rellano de la final a 406 m bajo la revuelta (a 404,5 m), la banda saldría
        del corte admitido del avance: ``des.pit_guide_band_outside``."""
        with self.assertRaises(messages.DesignError) as caught:
            front(shelf=(25.0, 65.0, 24.0, 50.0, 406.0))
        self.assertEqual(caught.exception.code, "des.pit_guide_band_outside")
        self.assertIn("sin bajar de la corta final", str(caught.exception))

    def test_g_the_envelope_stays_on_the_final(self) -> None:
        """DIFF-032f: con un rellano de la final a 403 m junto al primer tramo (al norte de la banda, que no lo pisa), la envolvente que bajaría de
        él se queda en él: la banda igual, nada por debajo de la final y el desmonte, el de antes menos lo que la final deja (≤ 10⁻⁹ relativo)."""
        shelf = (-20.0, 20.0, 27.0, 36.0, 403.0)
        found, grid, arrays = front(shelf=shelf)
        (guided,) = found.ramps
        surface = np.asarray(found.surface)
        before = np.asarray(self.found.surface)
        final = arrays["final"]
        self.assertTrue(bool(np.all(surface >= final - 1e-9)))
        held = before < final
        self.assertGreater(int(held.sum()), 0)
        np.testing.assert_array_equal(surface[~held], before[~held])
        np.testing.assert_array_equal(surface[held], final[held])
        lost = math.fsum((final[held] - before[held]).tolist()) * grid.dx * grid.dy
        expected = self.guided.values["des.pit_guide_cut_m3"] - lost
        self.assertAlmostEqual(guided.values["des.pit_guide_cut_m3"], expected, delta=1e-9 * expected)


if __name__ == "__main__":
    unittest.main()
