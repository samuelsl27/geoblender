# SPDX-License-Identifier: GPL-3.0-or-later
"""«Crear estado» y «Crear balance» desde el pie de su ventana, con el orden en que Blender lo hace, sin proyecto (spec 031, T54; RF-031-17, RF-031-23; UI-14, UI-16, UI-19).

Con ratón real, «Crear estado» daba «el estado «…» ya se creó o se descartó» y no registraba nada. La causa, medida en Blender 5.2.1 con interfaz y eventos simulados (``docs/trampas.md``): el botón de aceptar de un
``template_popup_confirm`` ejecuta **otra instancia** de la orden (que lanza su modal) y **después**, antes del primer evento del temporizador, Blender llama a ``cancel()`` de la instancia de **la ventana** (la misma
llamada que con «Descartar el cálculo» o con Esc). Aquel ``cancel()`` soltaba el cálculo, y ``StageCalculation.create_steps``, un generador que no marca nada hasta su primer ``next``, se lo encontraba cerrado.
Las pruebas de la T49 miraban el pie y ``cancel()`` **por separado** (su contrato) y las de los modales lanzaban «Crear» sin cerrar ninguna ventana.

:meth:`FooterTest.press_create` repite esa secuencia: dibuja la ventana, ejecuta en otra instancia lo que lleva **su pie** y llama a ``cancel()`` de la ventana antes de dar ningún evento; el modal se mueve después
evento a evento (``_StepsModal.modal`` y las ``_result``, ``_arrived`` y ``_registered`` reales). La ``StageCalculation`` y su ``create_steps`` son los reales; solo se sustituye lo que escribe en el proyecto.
Con un proyecto de verdad, en ``milestone_stage_modal`` (paso «hito»).

Se ejecuta con ``tools/run_blender_tests.py`` (sin pantalla).
"""

import importlib
import unittest
from collections.abc import Generator
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.support import blender_ext, step_modals
from tests.support.blender_ext import module_name
from tests.support.fake_layout import FakeLayout, operator_self

STAGE = "geoblender.des_stage_dumps"
BALANCE = "geoblender.res_compute_balance"
CLOSE = "geoblender.des_close_dump_to_balance"
NAME, VERSION = "Estado de Plan plan_a", "V01"
PLAN, PLAN_NAME = "plan_a", "Plan A"
STEPS = 4
ESCAPE = SimpleNamespace(type="ESC", value="PRESS")
DISCARDED = "Cálculo descartado: no se ha escrito nada en el proyecto"


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def _context() -> Any:
    """Lo que ``_StepsModal`` pide del contexto con una ventana: el temporizador, el modal y el avance (sin pantalla)."""
    manager = SimpleNamespace(event_timer_add=lambda _interval, window=None: object(), event_timer_remove=lambda _timer: None, modal_handler_add=lambda _operator: None,
                              progress_begin=lambda _low, _high: None, progress_update=lambda _percent: None, progress_end=lambda: None)
    return SimpleNamespace(window=SimpleNamespace(as_pointer=lambda: 1), window_manager=manager, workspace=None)


class _Writer:
    """El escritor de los temporales del estado: anota cada vez que se cierra y con qué error (cerrar el de verdad borra los temporales que no se registraron)."""

    def __init__(self) -> None:
        self.closed: list[BaseException | None] = []

    def close(self, error: BaseException | None = None) -> None:
        self.closed.append(error)


class FooterTest(unittest.TestCase):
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
        cls.res_balance = _module("bl.ops.res_balance")
        cls.res_plan = _module("bl.ops.res_plan")
        cls.panels = _module("bl.ui.dump_panels")
        cls.provenance = _module("bl.ui.provenance")
        cls.store = _module("design.dump_stage_store")
        cls.model = _module("design.dump_model")
        cls.layer = _module("design.dump_layer")
        cls.balance_store = _module("reserves.balance_store")
        cls.progress = _module("core.project.model").Progress

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.addCleanup(self.des_dump.discard_stage)
        self.addCleanup(self.res_balance.discard_calculation)
        self.registered: list[str] = []
        self.layers: list[str] = []
        self.failure: BaseException | None = None
        self.closed_halfway: list[bool] = []
        self.reports: list[tuple[str, str]] = []
        for patch in (mock.patch.object(self.store, "create_stage_steps", self.create_stage_steps), mock.patch.object(self.layer, "dump_layer_after_steps", self.layer_steps),
                      mock.patch.object(self.balance_store, "create_balance_steps", self.create_balance_steps), mock.patch.object(self.panels, "refresh_fills"),
                      mock.patch.object(self.provenance, "refresh", return_value=False), mock.patch.object(self.des_dump.undo_watch, "record"),
                      mock.patch.object(self.res_balance.undo_watch, "record")):
            patch.start()
            self.addCleanup(patch.stop)

    # --- Lo que escribiría en el proyecto, sustituido ------------------------------------------------

    def writing_steps(self, name: str, stored: Any) -> Generator[Any, None, Any]:
        """``STEPS`` pasos sin escribir nada y, en el último, lo registrado (``name`` en :attr:`registered`); con :attr:`failure`, falla a mitad; cerrarlos a mitad se anota."""
        try:
            for index in range(STEPS):
                if self.failure is not None and index == 2:
                    raise self.failure
                yield self.progress("store", index, STEPS, "Guardando…")
        except GeneratorExit:
            self.closed_halfway.append(True)
            raise
        self.registered.append(name)
        return stored

    def create_stage_steps(self, _project: Any, _writer: Any, prepared: Any, _outcome: Any, *, budget_s: float = 0.0) -> Generator[Any, None, Any]:
        return self.writing_steps(prepared.name, SimpleNamespace(name=prepared.name, handle=SimpleNamespace(version_uid="v01")))

    def layer_steps(self, _project: Any, version_uid: str, *, budget_s: float = 0.0) -> Generator[Any, None, None]:
        self.layers.append(version_uid)
        yield self.progress("dump_layer", 1, 1, "Capas", result=SimpleNamespace(notices=lambda: []))

    def create_balance_steps(self, _project: Any, _calculation: Any) -> Generator[Any, None, None]:
        def steps() -> Generator[Any, None, None]:
            stored = yield from self.writing_steps(PLAN_NAME, SimpleNamespace(name=PLAN_NAME))
            yield self.progress("store", STEPS, STEPS, "Creado", result=stored)

        return steps()

    # --- Los cálculos abiertos y la secuencia de Blender ---------------------------------------------

    def hold_stage(self) -> _Writer:
        """Un cálculo de estados abierto de la sesión, con la ``StageCalculation`` **de verdad** y el escritor que anota cuándo se cierra."""
        writer = _Writer()
        prepared = SimpleNamespace(name=NAME, version=SimpleNamespace(code=VERSION, uid="v01"))
        calculation = self.store.StageCalculation(SimpleNamespace(), writer, prepared, self.model.StageOutcome((), (), (), (), ()))
        self.des_dump._STAGE_HELD[:] = [self.des_dump._StageHeld(calculation, NAME, VERSION, None, f"Estado «{NAME}» en {VERSION}", 0)]
        self.des_dump._STAGE_SUMMARY.title, self.des_dump._STAGE_SUMMARY.summary = f"Estado «{NAME}» en {VERSION}", [("3 superficies", False)]
        return writer

    def hold_balance(self) -> None:
        self.res_balance._HELD[:] = [self.res_balance._Held(SimpleNamespace(), PLAN_NAME, PLAN, VERSION, None, f"Balance «{PLAN_NAME}» en {VERSION}", 0, False)]
        self.res_balance._SUMMARY.title, self.res_balance._SUMMARY.summary = f"Balance «{PLAN_NAME}» en {VERSION}", [("2 periodos", False)]

    def instance(self, idname: str, **values: Any) -> Any:
        """Una instancia de la orden ``idname`` (cada una, la suya: la de la ventana y la que lanza su botón)."""
        attributes: dict[str, Any] = {"confirm": False, "discard": False, "in_steps": False, "report": lambda level, text: self.reports.append((next(iter(level)), text))}
        attributes.update(values)
        return operator_self(self.commands.registered_class(idname), **attributes)

    def window(self, idname: str) -> tuple[Any, Any]:
        """La ventana de crear abierta: su instancia y el botón del pie que se dibuja en ella."""
        shown = self.instance(idname, confirm=True, name=NAME, balance=PLAN, period="ALL", dump="ALL", plan=PLAN)
        shown.layout = FakeLayout()
        self.commands.registered_class(idname).draw(shown, bpy.context)
        (footer,) = shown.layout.of_kind("template_popup_confirm")
        return shown, footer

    def press_create(self, idname: str) -> tuple[Any, Any, set[str]]:
        """**La secuencia de Blender** al pulsar el botón de aceptar del pie: otra instancia ejecuta la orden con lo que lleva el pie y, **antes de ningún evento del temporizador**, ``cancel()`` de la instancia
        de la ventana. Devuelve la instancia lanzada, su contexto y lo que devolvió ``execute``."""
        shown, footer = self.window(idname)
        self.assertEqual(footer.target, idname, "el pie lleva el botón de crear")
        pressed = self.instance(idname, **footer.properties.__dict__)
        context, cls = _context(), self.commands.registered_class(idname)
        with mock.patch.object(cls, "STEP_BUDGET_S", step_modals.ONE_STEP_S):
            launched = cls.execute(pressed, context)
        pressed.STEP_BUDGET_S = step_modals.ONE_STEP_S  # un paso por evento
        cls.cancel(shown, context)
        return pressed, context, launched

    def finish(self, idname: str, modal: Any, context: Any, *, stop_after: int | None = None) -> set[str]:
        """El modal de verdad, un evento del temporizador cada vez."""
        cls = self.commands.registered_class(idname)
        runner = SimpleNamespace(modal=lambda where, event: cls.modal(modal, where, event))
        state, _events = step_modals.drive(runner, context, stop_after=stop_after)
        return state

    def said(self) -> list[str]:
        return [text for _level, text in self.reports]

    def errors(self) -> list[str]:
        return [text for level, text in self.reports if level == "ERROR"]

    # --- a: «Crear estado» --------------------------------------------------------------------------

    def test_a_create_state_from_the_footer_registers_it_although_blender_cancels_the_window_before_the_first_step(self) -> None:
        """RF-031-17, UI-14, UI-19 (T54): al pulsar «Crear estado», Blender cierra la ventana y llama a su ``cancel()`` **antes** del primer paso del modal: el cálculo sigue valiendo, el modal acaba
        (``FINISHED``) **sin ningún error**, el estado queda registrado una vez, se ponen al día sus capas, los temporales se cierran sin error y **nada dice que se haya descartado**."""
        writer = self.hold_stage()
        modal, context, launched = self.press_create(STAGE)
        self.assertEqual(launched, {"RUNNING_MODAL"})
        closed_with_the_window = list(writer.closed)
        state = self.finish(STAGE, modal, context)
        self.assertEqual((self.errors(), state), ([], {"FINISHED"}), self.said())
        self.assertEqual(closed_with_the_window, [], "cerrar la ventana no borra los temporales que la creación va a registrar")
        self.assertEqual(self.registered, [NAME])
        self.assertEqual(self.layers, ["v01"])
        self.assertEqual(writer.closed, [None])
        self.assertNotIn(DISCARDED, self.said())
        self.assertIn(f"Estado «{NAME}» creado en ", " ".join(self.said()))
        self.assertIsNone(self.des_dump.stage_calculation(), "creado: el cálculo se suelta")
        self.assertEqual(self.des_dump._STAGE_SUMMARY.summary, [])

    def test_b_closing_the_window_of_the_states_without_creating_still_lets_go_of_the_calculation_and_its_temporaries(self) -> None:
        """RF-031-17, UI-14, UI-16 (T54): «Descartar el cálculo», Esc y cerrar la ventana sin crear (solo ``cancel()``) sueltan el cálculo, borran sus temporales y lo dicen; también con el que se calcula después
        de uno creado o descartado."""
        for round_ in range(2):
            with self.subTest(vez=round_):
                self.reports.clear()
                writer = self.hold_stage()
                shown, _footer = self.window(STAGE)
                self.commands.registered_class(STAGE).cancel(shown, _context())
                self.assertEqual((self.des_dump.stage_calculation(), writer.closed, self.said()), (None, [None], [DISCARDED]))
                self.assertEqual((self.registered, self.des_dump._STAGE_SUMMARY.summary), ([], []))

    def test_c_escape_while_the_state_is_being_created_leaves_nothing_not_even_a_temporary(self) -> None:
        """RF-031-17, RF-031-23, UI-11, UI-16 (T54): tras pulsar «Crear estado» (con la ventana ya cerrada por Blender), Esc **antes del primer paso** y **a mitad** de la creación no deja nada: no se registra, los
        temporales se cierran una vez y el cálculo se suelta."""
        for events in (0, 2):
            with self.subTest(eventos=events):
                self.reports.clear()
                self.closed_halfway.clear()
                writer = self.hold_stage()
                modal, context, _launched = self.press_create(STAGE)
                if events:
                    self.assertEqual(self.finish(STAGE, modal, context, stop_after=events), {"RUNNING_MODAL"}, self.said())
                self.assertEqual(self.commands.registered_class(STAGE).modal(modal, context, ESCAPE), {"CANCELLED"})
                self.assertEqual((self.registered, self.layers, self.errors()), ([], [], []))
                self.assertEqual(len(writer.closed), 1, "los temporales, borrados")
                self.assertEqual(self.closed_halfway, [True] if events else [])
                self.assertIsNone(self.des_dump.stage_calculation())
                self.assertIn("Creación cancelada: el estado no se ha creado", " ".join(self.said()))

    def test_d_a_failure_while_the_state_is_being_created_leaves_nothing(self) -> None:
        """RF-031-17, RF-031-23, UI-09, UI-11 (T54): un fallo a mitad de la creación (lanzada desde el pie) se dice como error, no registra nada, cierra los temporales con ese error y suelta el cálculo."""
        writer = self.hold_stage()
        self.failure = OSError("el disco no responde")
        modal, context, _launched = self.press_create(STAGE)
        self.assertEqual(self.finish(STAGE, modal, context), {"CANCELLED"}, self.said())
        self.assertEqual((self.registered, self.layers), ([], []))
        self.assertEqual(writer.closed, [self.failure])
        self.assertIn("el disco no responde", " ".join(self.errors()))
        self.assertIsNone(self.des_dump.stage_calculation())

    def test_e_blender_cancelling_the_running_creation_leaves_nothing_not_even_a_temporary(self) -> None:
        """RF-031-23, UI-16 (T54): si Blender cancela **el modal que está creando** (su ``cancel()``, p. ej. al abrir otro fichero) antes de su primer paso, no queda ni el cálculo ni un temporal."""
        writer = self.hold_stage()
        modal, context, _launched = self.press_create(STAGE)
        self.commands.registered_class(STAGE).cancel(modal, context)
        self.assertEqual((self.registered, writer.closed, self.des_dump.stage_calculation()), ([], [None], None))

    # --- f: «Crear balance» -------------------------------------------------------------------------

    def test_f_create_balance_from_the_footer_creates_it_and_does_not_say_that_the_calculation_was_discarded(self) -> None:
        """RF-031-15, RF-031-23, UI-09, UI-14 (T54): «Crear balance» pasa por la misma secuencia: el ``cancel()`` de la ventana que llega tras el botón **no suelta el cálculo que se está creando ni dice «no se ha
        escrito nada»** mientras se escribe, ni vacía los avisos; el modal acaba y el balance queda registrado."""
        self.hold_balance()
        with mock.patch.object(self.res_plan, "clear_notices") as cleared:
            modal, context, launched = self.press_create(BALANCE)
        self.assertEqual(launched, {"RUNNING_MODAL"})
        self.assertNotIn(DISCARDED, self.said())
        self.assertIsNotNone(self.res_balance.calculation(), "el cálculo es de la creación hasta que registra o para")
        cleared.assert_not_called()
        self.assertEqual(self.finish(BALANCE, modal, context), {"FINISHED"}, self.said())
        self.assertEqual((self.registered, self.errors()), ([PLAN_NAME], []))
        self.assertNotIn(DISCARDED, self.said())
        self.assertIsNone(self.res_balance.calculation())

    def test_g_the_balance_window_closed_without_creating_escape_and_a_failure_leave_nothing(self) -> None:
        """RF-031-15, RF-031-23, UI-11, UI-16 (T54): del balance, cerrar sin crear sigue soltando el cálculo y diciéndolo; Esc antes del primer paso, Esc a mitad, un fallo a mitad y que Blender cancele el modal
        que crea no registran nada y sueltan el cálculo."""
        self.hold_balance()
        shown, _footer = self.window(BALANCE)
        self.commands.registered_class(BALANCE).cancel(shown, _context())
        self.assertEqual((self.res_balance.calculation(), self.said()), (None, [DISCARDED]))
        for case in ("esc antes", "esc a mitad", "fallo", "cancel del modal"):
            with self.subTest(caso=case):
                self.reports.clear()
                self.failure = OSError("el disco no responde") if case == "fallo" else None
                self.hold_balance()
                modal, context, _launched = self.press_create(BALANCE)
                cls = self.commands.registered_class(BALANCE)
                if case == "fallo":
                    self.assertEqual(self.finish(BALANCE, modal, context), {"CANCELLED"}, self.said())
                    self.assertIn("el disco no responde", " ".join(self.errors()))
                elif case == "cancel del modal":
                    cls.cancel(modal, context)
                else:
                    if case == "esc a mitad":
                        self.assertEqual(self.finish(BALANCE, modal, context, stop_after=2), {"RUNNING_MODAL"}, self.said())
                    self.assertEqual(cls.modal(modal, context, ESCAPE), {"CANCELLED"})
                self.assertEqual((self.registered, self.res_balance.calculation(), self.res_balance._SUMMARY.summary), ([], None, []))
                self.assertNotIn(DISCARDED, self.said())

    def test_h_a_balance_rejected_when_create_is_pressed_keeps_its_error_in_the_status_bar(self) -> None:
        """RF-031-15, UI-09, UI-11 (T54): si «Crear balance» se rechaza al pulsarlo (antes del primer paso), el ``cancel()`` de la ventana que llega detrás no dice que se haya descartado nada ni **borra de la
        barra de estado el error** que se acaba de decir; no queda ningún cálculo."""
        self.hold_balance()
        with mock.patch.object(self.balance_store, "create_balance_steps", side_effect=OSError("el disco no responde")), mock.patch.object(self.res_plan, "clear_notices") as cleared:
            _modal, _context_, launched = self.press_create(BALANCE)
        self.assertEqual((launched, self.res_balance.calculation()), ({"CANCELLED"}, None))
        self.assertIn("el disco no responde", " ".join(self.errors()))
        self.assertNotIn(DISCARDED, self.said())
        cleared.assert_not_called()

    # --- i: no hay otra ventana de la 031 con un botón de aceptar en ese pie -------------------------

    def test_i_only_the_states_and_the_balance_have_a_create_button_in_that_footer(self) -> None:
        """RF-031-22, UI-16 (T54): de las órdenes de los destinos y del balance, solo las de los estados y el balance ponen un botón **de aceptar** en un ``template_popup_confirm`` (el que Blender hace seguir de
        ``cancel()``); «Cerrar al volumen del balance…» lo usa sin orden (solo cierra) y no tiene ``cancel()`` que soltar."""
        with_button: list[str] = []
        for module in (self.des_dump, self.res_balance):
            source = importlib.util.find_spec(module.__name__).loader.get_source(module.__name__)
            for line in source.splitlines():
                if ".template_popup_confirm(" in line and 'template_popup_confirm("",' not in line:
                    with_button.append(line.split(".template_popup_confirm(", 1)[1].split(",", 1)[0])
        self.assertEqual(sorted(with_button), ["BALANCE", "STAGE"])
        self.assertNotIn("cancel", vars(self.commands.registered_class(CLOSE)))


if __name__ == "__main__":
    unittest.main()
