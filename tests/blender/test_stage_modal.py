# SPDX-License-Identifier: GPL-3.0-or-later
"""El modal de «Estado de los destinos…» recibe el cálculo, no un paso de dentro, sin proyecto (spec 031, T43; hallazgo H3-1 de la verificación; RF-031-17, RF-031-23; UI-09, UI-14).

«Calcular estados» corre ``design.dump_stage_store.stage_calculate_steps`` en el modal de ``bl/ops/des_dump.py``, que toma **el primer** paso con resultado (``_StepsModal.modal`` y ``_result``). El cálculo
de los estados (``calculate_stage_steps``) cede al acabar un paso con su ``StageOutcome``, y ``stage_calculate_steps`` cede después el suyo, con la ``StageCalculation`` que pide el modal: si el primero sale
afuera, ``_finished`` pide su ``.name`` a un ``StageOutcome`` y «Calcular estados» falla en pantalla (H3-1). Las pruebas de la T31 llegaban al resultado por el camino «de golpe» (``_drain`` toma **el último**) y no
lo vieron.

Esta prueba mueve **el modal de verdad** (``_StepsModal.modal`` con la ``_result``, la ``_arrived`` y la ``_finished`` reales de la orden, un evento del temporizador cada vez) sobre **los pasos reales**
(``stage_calculate_steps``, ``calculate_stage_steps`` y la ``StageCalculation`` reales; solo se sustituye lo que lee del proyecto y el cálculo de las superficies, ``stage_steps``, por uno que cede **los mismos pasos que
documenta**: el último con el ``StageOutcome``). Lo que necesita el proyecto y las superficies (con 3 y con 9 estados, y «Crear estado») está en ``milestone_stage_modal`` (paso «hito»).

Se ejecuta con ``tools/run_blender_tests.py`` (sin pantalla).
"""

import importlib
import unittest
from collections.abc import Generator
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

from tests.support import blender_ext, step_modals
from tests.support.blender_ext import module_name
from tests.support.fake_layout import operator_self

STAGE = "geoblender.des_stage_dumps"
NAME, VERSION = "Estado del ensayo", "V01"


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class _Writer:
    """El escritor de los temporales: aquí no guarda nada."""

    def __init__(self) -> None:
        self.closed: list[Any] = []

    def close(self, error: BaseException | None = None) -> None:
        self.closed.append(error)


class StageModalTest(unittest.TestCase):
    """La extensión habilitada una vez, sin proyecto abierto."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.commands = _module("bl.ui.commands")
        cls.i18n = _module("core.i18n")
        cls.des_dump = _module("bl.ops.des_dump")
        cls.store = _module("design.dump_stage_store")
        cls.model = _module("design.dump_model")
        cls.progress = _module("core.project.model").Progress

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.addCleanup(self.des_dump.discard_stage)
        self.writer = _Writer()
        self.outcome = self.model.StageOutcome((), (), (), (), ())

    # --- Los pasos de verdad, con lo que lee del proyecto y las superficies sustituidos -------------

    def steps(self, states: int) -> Generator[Any, None, None]:
        """``stage_calculate_steps`` real con ``states`` pasos de estado: lo que lee del proyecto y ``stage_steps`` (las superficies) están sustituidos; ``stage_steps`` cede **lo que documenta**: un paso por
        estado y, al acabar, uno con el ``StageOutcome`` (``result``), que también devuelve."""
        progress, outcome = self.progress, self.outcome
        self.writer = writer = _Writer()
        prepared = SimpleNamespace(job=SimpleNamespace(grid=None, period_names={}), name=NAME, version=SimpleNamespace(code=VERSION))

        def masks(*_args: Any, **_kwargs: Any) -> Generator[Any, None, str]:
            yield progress("masks", 1, 1, "Máscaras")
            return "masks"

        def prepare(*_args: Any, **_kwargs: Any) -> Generator[None, None, Any]:
            yield
            return prepared

        def stage_steps(_job: Any, *, sink: Any = None, budget_s: float = 0.0) -> Generator[Any, None, Any]:
            for index in range(states):
                yield progress("dump_stage", index, states, f"Calculando el estado del destino «Escombrera A» al final del periodo «p{index}»…")
            yield progress("dump_stage", states, max(states, 1), "Estados de los destinos calculados", result=outcome)
            return outcome

        patches = (mock.patch.object(self.store, "require_version", return_value=SimpleNamespace(uid="v01", code=VERSION)), mock.patch.object(self.store, "masks_steps", masks),
                   mock.patch.object(self.store, "prepare_stage_units", prepare), mock.patch.object(self.store, "stage_writer", return_value=writer),
                   mock.patch.object(self.store, "writer_sink", return_value=None), mock.patch.object(self.store, "stage_steps", stage_steps))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        return self.store.stage_calculate_steps(SimpleNamespace(), SimpleNamespace(), version="v01", budget_s=0.0)

    def modal(self, steps: Any) -> tuple[Any, list[str]]:
        """La orden «Calcular estados» con el modal en marcha sobre ``steps`` (``_start`` aparte: sin ventana ni temporizador)."""
        reports: list[str] = []
        cls = self.commands.registered_class(STAGE)
        operator = operator_self(cls, _steps=steps, _project=None, _mode="calculate", in_steps=True, balance="", progress_log=[], report_log=[], _timer=None, _window_key=0,
                                 report=lambda _kind, text: reports.append(text), STEP_BUDGET_S=step_modals.ONE_STEP_S)
        return operator, reports

    # --- a: el modal recibe el cálculo ------------------------------------------------------------

    def test_a_calculate_states_by_steps_ends_with_the_calculation_the_modal_asks_for_and_not_with_the_outcome_of_a_step_inside(self) -> None:
        """RF-031-17, RF-031-23, UI-09, UI-14 (T43; hallazgo H3-1): con **3 y con 9 estados**, «Calcular estados» movido por el modal evento a evento **termina** (``FINISHED``) con el cálculo abierto
        (``StageCalculation``, con su nombre y su versión) y **sin ningún error** en el informe; ningún paso antes del último lleva un resultado y el resumen es el del cálculo."""
        for states in (3, 9):
            with self.subTest(estados=states):
                self.des_dump.discard_stage()
                operator, reports = self.modal(self.steps(states))
                context = SimpleNamespace(window=None, workspace=None, window_manager=SimpleNamespace(progress_update=lambda _percent: None))
                state, events = step_modals.drive(operator, context)
                self.assertEqual(state, {"FINISHED"}, f"{reports}")
                self.assertGreater(events, states, "un evento por paso: más que los estados")
                held = self.des_dump.stage_calculation()
                self.assertIsNotNone(held)
                self.assertIsInstance(held.calculation, self.store.StageCalculation)
                self.assertEqual((held.name, held.version), (NAME, VERSION))
                self.assertIs(held.calculation.outcome, self.outcome)
                self.assertFalse([text for text in reports if "StageOutcome" in text or "attribute" in text], reports)
                self.assertEqual(self.writer.closed, [], "el temporal sigue abierto hasta crear o descartar")

    def test_b_only_the_last_step_carries_a_result_and_it_is_the_calculation(self) -> None:
        """RF-031-17, RF-031-23 (T43): ``stage_calculate_steps`` cede **un solo** paso con resultado, **el último**, y es la ``StageCalculation`` (su docstring: «el último ``Progress`` lleva la
        ``StageCalculation``»); los de dentro (los estados, el cálculo) no llevan ninguno."""
        steps = list(self.steps(4))
        with_result = [step for step in steps if step.result is not None]
        self.assertEqual(len(with_result), 1)
        self.assertIs(with_result[0], steps[-1])
        self.assertIsInstance(steps[-1].result, self.store.StageCalculation)
        self.assertIs(steps[-1].result.outcome, self.outcome)
        steps[-1].result.discard()


if __name__ == "__main__":
    unittest.main()
