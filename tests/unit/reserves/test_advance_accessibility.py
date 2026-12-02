# SPDX-License-Identifier: GPL-3.0-or-later
"""La accesibilidad de las pistas en el cálculo de los avances (spec 022, T51; HU-022-4; RF-022-21, RF-022-17, RF-022-25; plan 022 §5.4 A13; ADR-0034; verificación única, hallazgo A-1).

Sobre el proyecto de la cantera de ``milestone_advance_steps`` (rejilla de 2 m, plan de 4 periodos × 2 frentes con un relleno de 1.105 m en A1 y una escombrera de 1.110 m en A2, radio de revuelta de
7,5 m): ``advance_run.advance_calculate_steps`` pide a ``design.advance_check`` los hallazgos de la accesibilidad **cuando lo preparado trae**, para un periodo, las pistas de su MDT, su
accesibilidad y el radio de revuelta del plan (:class:`~reserves.plan_model.AdvanceAccess`, que pone :mod:`reserves.advance_access` al preparar con proyecto: véase ``milestone_advance_access``).

- **Banco sin berma comunicada** (``res.advance_bench_no_access``): con lo alcanzable vacío, cada periodo da el hallazgo de sus bancos; con todo alcanzable, ninguno; y lo demás del cálculo es
  idéntico (los otros hallazgos, bit a bit: **nada se corrige**).
- **Curva sobre relleno** (``res.advance_turn_on_fill``): una curva de 6 m sobre el relleno de A1 sale en A1 y también en A2 (**un relleno de un avance anterior** cuenta); una de 12 m, no; una de 6 m
  sobre el terreno natural, no; sin pistas o sin radio de revuelta, ninguna.
- **No se escriben** (como los avisos de capacidad, T32): dependen de pistas que ``res.advances`` no consume, así que ``written_findings`` no las lleva y la reproducción congelada sigue dando lo mismo.
- El texto sale en español y en inglés con su ``{value}`` (la cota del banco, el radio de la curva), sin «?».
"""

from __future__ import annotations

import dataclasses
import math
import tempfile
import unittest
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import quarry_fixtures as qfx
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_steps as steps_case

advance_create = import_geoblender("reserves.advance_create")
advance_run = import_geoblender("reserves.advance_run")
model = import_geoblender("reserves.plan_model")

PERIODS = ("a1", "a2", "a3", "a4")
BENCH, CURVE = "res.advance_bench_no_access", "res.advance_turn_on_fill"
ACCESS_CODES = (BENCH, CURVE)
CENTER_ON_FILL = (40.0, 40.0)
"""El centro (m locales) del relleno de A1 (de 20 a 60 m): las curvas de la prueba son arcos de este centro."""
CENTER_ON_GROUND = (150.0, 150.0)
"""Un centro sobre el terreno natural (ni el relleno ni la escombrera llegan)."""


def arc(center: tuple[float, float], radius: float, *, half_width: float = 3.0) -> Any:
    """Un grupo de una pista con una curva de radio ``radius`` (m) de medio ancho ``half_width``: la semicircunferencia del centro dado (m locales de la cantera), con una estación por metro y su radio."""
    count = int(math.ceil(math.pi * radius)) + 1
    angles = np.linspace(0.0, math.pi, count)
    east = center[0] + qfx.BASE[0] + radius * np.cos(angles)
    north = center[1] + qfx.BASE[1] + radius * np.sin(angles)
    return model.RoadGroup(half_width, ((east, north, np.full(count, float(radius))),), ("RDW-001",))


class AccessRunCase(steps_case.StepsCase):
    """El plan de 4 periodos × 2 frentes de ``milestone_advance_steps`` preparado una vez y calculado sin accesibilidad (la referencia de cada prueba)."""

    @classmethod
    def write_surfaces(cls) -> None:
        super().write_surfaces()
        fx.write_grids(cls.project, [("restaurada_media", cls.raster(np.full(cls.grid.shape, 1050.0)))], message="Restaurada a 1.050 m")
        cls.clock.advance(minutes=1)

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls()  # una instancia (sin prueba) para armar el plan con los ayudantes de la clase base
        plan = probe.store(probe.make_plan(fronts=2, restore_lag_m=5.0))
        cls.prepared_plan = probe.prepare(plan, contours="gis_fea_av_contornos", restored=prep.dataset("restaurada_media"))
        cls.keep = tempfile.TemporaryDirectory(prefix="gba-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.reference = cls.calculate(cls.prepared_plan, "reference")

    @classmethod
    def calculate(cls, prepared: Any, name: str) -> Any:
        """El cálculo entero de ``prepared`` (el último paso lleva el resultado), con sus temporales en una carpeta de la clase."""
        done = steps_case.drain(advance_run.advance_calculate_steps(prepared, directory=Path(cls.keep.name) / name))
        return done[-1].result

    def with_access(self, name: str, *, reachable: bool | None = None, groups: dict[str, tuple[Any, ...]] | None = None) -> Any:
        """El cálculo con la accesibilidad de ``reachable`` (todo alcanzable o nada) en cada periodo y las pistas de ``groups`` (por periodo)."""
        shape = self.prepared_plan.job.grid.shape
        by_period = []
        for period in PERIODS:
            roads = (groups or {}).get(period, ())
            mask = np.full(shape, bool(reachable)) if reachable is not None else np.zeros(shape, dtype=bool)
            by_period.append(model.PeriodAccess(period, f"tail_{period}", mask, roads, ("ACC-001",)))
        prepared = dataclasses.replace(self.prepared_plan, access=model.AdvanceAccess(tuple(by_period)))
        return self.calculate(prepared, name)

    def found(self, calculation: Any, code: str) -> list[Any]:
        return [item for item in calculation.findings if item.code == code]

    def others(self, calculation: Any) -> list[tuple[Any, ...]]:
        """Los hallazgos que no son de la accesibilidad, en su orden y con todo lo que llevan."""
        return [(item.code, item.period, item.front, item.place, item.area_m2, item.length_m, item.volume_m3, item.max_diff_m, tuple(item.values.items()))
                for item in calculation.findings if item.code not in ACCESS_CODES]


class BenchTest(AccessRunCase):
    """RF-022-21: los bancos sin un tramo de berma comunicado."""

    def test_the_reference_has_no_access_findings(self) -> None:
        """RF-022-21: sin accesibilidad en lo preparado (ninguna pista sobre un MDT), el cálculo no da hallazgos de accesibilidad: lo de siempre."""
        self.assertEqual([item.code for item in self.reference.findings if item.code in ACCESS_CODES], [])
        self.assertIsNone(self.prepared_plan.access)

    def test_with_nothing_reachable_each_period_gives_its_benches(self) -> None:
        """RF-022-21 (CE-022-06): con lo alcanzable vacío, los periodos con bermas dan ``res.advance_bench_no_access`` por banco, con su periodo, su lugar en absolutas, el área de sus celdas de berma y
        la cota en el texto ({value}); **lo demás del cálculo no cambia** (los otros hallazgos, bit a bit) y no se corrige nada."""
        calculation = self.with_access("none", reachable=False)
        found = self.found(calculation, BENCH)
        self.assertGreater(len(found), 0)
        self.assertTrue({item.period for item in found} <= set(PERIODS))
        for item in found:
            with self.subTest(period=item.period, place=item.place):
                self.assertEqual(item.severity, "warning")
                self.assertIsNotNone(item.place)
                self.assertGreater(item.area_m2 or 0.0, 0.0)
                self.assertNotIn("?", item.text("es"))
                self.assertNotIn("?", item.text("en"))
                self.assertIn(str(item.values["value"]), item.text("es"))
                self.assertIn(str(item.values["value"]), item.text("en"))
                self.assertIn(f"«{item.period.upper()}»", item.text("es"))
        self.assertEqual(self.others(calculation), self.others(self.reference))
        self.assertEqual([item.code for item in calculation.findings if item.code == CURVE], [])

    def test_with_everything_reachable_no_bench_is_found(self) -> None:
        """RF-022-21: con todo alcanzable cada banco tiene un tramo de berma comunicado: ningún hallazgo (la ausencia del hallazgo cuando hay acceso)."""
        calculation = self.with_access("all", reachable=True)
        self.assertEqual(self.found(calculation, BENCH), [])
        self.assertEqual(self.others(calculation), self.others(self.reference))

    def test_one_reachable_cell_of_a_berm_is_enough(self) -> None:
        """RF-022-21, A11 de la 017: basta una celda alcanzable de un banco para que esté comunicado: alcanzable solo la de un banco, ese deja de salir y los demás siguen."""
        none = self.with_access("none_again", reachable=False)
        first = self.found(none, BENCH)[0]
        grid = self.prepared_plan.job.grid
        col = int((first.place[0] - grid.west) // grid.dx)
        row = int((grid.north - first.place[1]) // grid.dy)
        mask = np.zeros(grid.shape, dtype=bool)
        mask[row, col] = True
        access = model.AdvanceAccess(tuple(model.PeriodAccess(period, f"tail_{period}", mask, (), ("ACC-001",)) for period in PERIODS))
        calculation = self.calculate(dataclasses.replace(self.prepared_plan, access=access), "one")
        before = [(item.period, item.values["value"]) for item in self.found(none, BENCH)]
        after = [(item.period, item.values["value"]) for item in self.found(calculation, BENCH)]
        self.assertLess(len(after), len(before))
        self.assertNotIn((first.period, first.values["value"]), after)


class CurveTest(AccessRunCase):
    """RF-022-21: las curvas de pista de radio no mayor que el radio de revuelta sobre un relleno o una escombrera."""

    def test_a_curve_of_6_m_on_the_fill_is_found_in_its_advance_and_in_the_next_ones(self) -> None:
        """RF-022-21, D-18 (radio de revuelta de 7,5 m): una curva de 6 m sobre el relleno de A1 sale en A1 con su radio ({value}) y el de revuelta ({radius}); y también en A2, porque el relleno de un
        avance anterior cuenta. Con todo alcanzable no hay hallazgos de bancos: solo el de la curva."""
        arcs = (arc(CENTER_ON_FILL, 6.0),)
        calculation = self.with_access("curve", reachable=True, groups={"a1": arcs, "a2": arcs})
        found = self.found(calculation, CURVE)
        self.assertEqual([item.period for item in found], ["a1", "a2"])
        for item in found:
            with self.subTest(period=item.period):
                self.assertEqual((item.values["value"], item.values["radius"]), ("6,00", "7,50"))
                self.assertGreater(item.length_m or 0.0, 0.0)
                self.assertGreater(item.area_m2 or 0.0, 0.0)
                self.assertIn("6,00", item.text("es"))
                self.assertIn("6,00", item.text("en"))
                self.assertNotIn("?", item.text("es"))
        self.assertEqual(self.found(calculation, BENCH), [])
        self.assertEqual(self.others(calculation), self.others(self.reference))

    def test_a_wide_curve_or_one_on_natural_ground_is_not_found(self) -> None:
        """RF-022-21: una curva de 12 m (mayor que el radio de revuelta) sobre el relleno no sale; una de 6 m sobre el terreno natural, tampoco."""
        calculation = self.with_access("fine", reachable=True, groups={"a1": (arc(CENTER_ON_FILL, 12.0), arc(CENTER_ON_GROUND, 6.0)), "a2": (arc(CENTER_ON_GROUND, 6.0),)})
        self.assertEqual(self.found(calculation, CURVE), [])

    def test_a_curve_on_the_dump_of_a_later_advance_is_found_only_from_then_on(self) -> None:
        """RF-022-21: la escombrera de A2 (1.110 m en 260 a 300 m) no existe en A1: la misma curva de 6 m sobre ella sale en A2 y no en A1."""
        dump = arc((280.0, 40.0), 6.0)
        calculation = self.with_access("dump", reachable=True, groups={"a1": (dump,), "a2": (dump,)})
        self.assertEqual([item.period for item in self.found(calculation, CURVE)], ["a2"])

    def test_without_the_turning_radius_of_the_plan_no_curve_is_checked(self) -> None:
        """RF-022-21, D-7 y D-18: el radio de revuelta no tiene valor por defecto: sin él en el plan no se comprueba ninguna curva (los bancos, sí)."""
        job = dataclasses.replace(self.prepared_plan.job, plan=dataclasses.replace(self.prepared_plan.job.plan, turn_radius_m=None))
        shape = job.grid.shape
        access = model.AdvanceAccess(tuple(model.PeriodAccess(period, f"tail_{period}", np.ones(shape, dtype=bool), (arc(CENTER_ON_FILL, 6.0),), ("ACC-001",)) for period in PERIODS))
        calculation = self.calculate(dataclasses.replace(self.prepared_plan, job=job, access=access), "no_radius")
        self.assertEqual(self.found(calculation, CURVE), [])


class RecordTest(AccessRunCase):
    """RF-022-25: lo que no consume la operación no se escribe."""

    def test_the_access_findings_are_not_written_by_res_advances(self) -> None:
        """RF-022-21, RF-022-25, T32 (los avisos de K): los hallazgos de la accesibilidad dependen de pistas que ``res.advances`` no consume y la reproducción congelada no las tiene: salen en el cálculo
        (lo que enseña «Calcular») y ``written_findings``, lo que escribe ``res_afn_``, no los lleva; el resto, sí."""
        calculation = self.with_access("record", reachable=False, groups={"a1": (arc(CENTER_ON_FILL, 6.0),)})
        self.assertTrue(self.found(calculation, BENCH) and self.found(calculation, CURVE))
        written = advance_create.written_findings(calculation)
        self.assertEqual([item.code for item in written if item.code in ACCESS_CODES], [])
        self.assertEqual(len(written), len(self.reference.findings) - len([item for item in self.reference.findings if item.code in advance_create.K_FINDINGS]))
        self.assertEqual(advance_create.ACCESS_FINDINGS, ACCESS_CODES)


class AccessModelTest(unittest.TestCase):
    """Lo que acepta ``AdvanceAccess``: lo que no case es un error del programa."""

    def test_the_period_access_is_checked(self) -> None:
        """RF-022-21: una máscara que no es booleana de dos dimensiones, un medio ancho que no es un número finito ≥ 0 o un eje con estaciones que no casan se rechazan nombrándolos."""
        mask = np.zeros((4, 5), dtype=bool)
        good = model.RoadGroup(3.0, ((np.zeros(3), np.zeros(3), np.full(3, np.nan)),), ("RDW-001",))
        self.assertEqual(model.PeriodAccess("a1", "tail", mask, (good,), ("ACC-001",)).reachable.shape, (4, 5))
        with self.assertRaises(ValueError):
            model.PeriodAccess("a1", "tail", np.zeros((4, 5)), (good,), ("ACC-001",))
        with self.assertRaises(ValueError):
            model.RoadGroup(-1.0, good.axes, ("RDW-001",))
        with self.assertRaises(ValueError):
            model.RoadGroup(float("nan"), good.axes, ("RDW-001",))
        with self.assertRaises(ValueError):
            model.RoadGroup(3.0, ((np.zeros(3), np.zeros(2), np.zeros(3)),), ("RDW-001",))
        access = model.AdvanceAccess((model.PeriodAccess("a1", "tail", mask, (good,), ("ACC-001",)),))
        self.assertIs(access.of("a1"), access.periods[0])
        self.assertIsNone(access.of("a2"))


if __name__ == "__main__":
    unittest.main()
