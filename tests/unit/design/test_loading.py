# SPDX-License-Identifier: GPL-3.0-or-later
"""Los pasos que importan el cálculo antes de lanzarlo (spec 017, RNF-017-06 y RF-017-30; spec 031, T53; ``design.loading``).

Que la lista de módulos sea la que toca y vaya en orden lo comprueba ``tests/unit/architecture/test_calculation_loading.py``; aquí, lo que hacen los pasos.
"""

import importlib
import unittest
from collections.abc import Iterator
from types import ModuleType
from unittest import mock

from geoblender.core.project.model import Progress
from geoblender.design import loading
from geoblender.gis.masks import compile as compile_module
from tests.support import step_modals

BUDGET_S = 0.05
"""El presupuesto de cada paso de las órdenes que calculan."""


class CalculationStepsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.asked: list[str] = []

    def run_of(self, found: ModuleType) -> Iterator[Progress]:
        """Un «cálculo» de un paso que anota con qué módulo se le pidió."""
        self.asked.append(found.__name__)
        return iter((Progress("calculated", 1, 1, "Calculado", result=7),))

    def loading_steps(self) -> Iterator[Progress]:
        return loading.calculation_steps(self.run_of, budget_s=BUDGET_S)

    def test_what_is_already_imported_takes_one_step_and_then_come_the_steps_of_the_calculation(self) -> None:
        """RNF-017-06, RF-017-30: los pasos de la carga **agrupan con su presupuesto** (como los demás: ``gis.masks.compile.pace_units``): con todo ya importado es **un solo paso**, que lo dice, y
        detrás van los del cálculo, pedido a ``design.steps``."""
        for name in loading.CALCULATION_MODULES:
            importlib.import_module(f"geoblender.{name}")
        with step_modals.ticking_clock(0.0, compile_module):  # un reloj parado: nada gasta presupuesto
            found = list(self.loading_steps())
        total = len(loading.CALCULATION_MODULES)
        self.assertEqual([(step.phase, step.done, step.total, step.result) for step in found], [(loading.LOADING_PHASE, total, total, None), ("calculated", 1, 1, 7)])
        self.assertEqual(self.asked, ["geoblender.design.steps"])

    def test_when_each_module_spends_the_budget_each_step_imports_the_next_one(self) -> None:
        """RNF-017-06: con un presupuesto que cada módulo gasta, **cada paso importa el que le toca, uno solo y en el orden de la lista** (ninguna llamada importa dos de golpe), y el número de pasos
        no depende de si ya estaban importados: con el reloj de mentira de las pruebas de Esc es el mismo la primera vez que las siguientes."""
        imported: list[str] = []
        real = importlib.import_module

        def record(name: str, package: str | None = None) -> ModuleType:
            imported.append(name)
            return real(name, package)

        total = len(loading.CALCULATION_MODULES)
        with mock.patch.object(loading, "import_module", record), step_modals.ticking_clock(BUDGET_S * 2, compile_module):
            steps = self.loading_steps()
            for done, name in enumerate(loading.CALCULATION_MODULES, 1):
                step = next(steps)
                self.assertEqual((imported[done - 1:], step.phase, step.done, step.total), ([f"..{name}"], loading.LOADING_PHASE, done, total))
            last = next(steps)
            self.assertEqual((len(imported), last.phase, last.done), (total, loading.LOADING_PHASE, total))
            self.assertEqual(next(steps).result, 7)

    def test_the_calculation_is_not_asked_until_everything_is_loaded_and_closing_midway_never_asks_it(self) -> None:
        """RNF-017-06, RF-017-30, RF-015-29: no se pide el cálculo (ni salen sus rechazos) hasta el paso siguiente al último de la carga, y cerrar los pasos a mitad (Esc) no lo pide nunca."""
        with step_modals.ticking_clock(BUDGET_S * 2, compile_module):
            for until in (1, len(loading.CALCULATION_MODULES) + 1):
                with self.subTest(pasos=until):
                    steps = self.loading_steps()
                    for _step in range(until):
                        self.assertEqual(next(steps).phase, loading.LOADING_PHASE)
                    steps.close()
                    self.assertEqual(self.asked, [])
                    self.assertRaises(StopIteration, next, steps)


if __name__ == "__main__":
    unittest.main()
