# SPDX-License-Identifier: GPL-3.0-or-later
"""El catálogo y el menú de los destinos del estéril y del balance de tierras (spec 031, T28; HU-031-1, HU-031-2; RF-031-22; P-17; plan 031 §5.3.3 y §5.5; HT-4; UI-06, UI-08, UI-13, UI-34).

- **Qué hay**: las cinco órdenes de la entrada 031 («Gestor de rellenos…», «Escombrera por tongadas…», «Balance de tierras…», «Estado de los destinos…» y «Cerrar al volumen del balance…») tienen su
  **clase real** (``bl.ops.des_dump`` y ``bl.ops.res_balance``) y están disponibles en el menú Restauración ▸ Rellenos y escombreras (la del balance, también en Volumetría ▸ Materiales y balance);
  «Relleno mínimo de un talud…» **sigue provisional** (S-2, H-17) y la provisional ``des_show_earthworks_balance`` ya no existe (P-17).
- **El estado** (RF-031-22, UI-13): sin proyecto, en solo lectura o con la versión activa no editable, cada una está desactivada **con su motivo** en el idioma de Geoblender (el mismo texto que las de
  Diseño); con un proyecto en escritura y una versión editable (o ninguna activa: la orden la pide al lanzarse), activas.
- **Sin diálogo todavía** (HT-4: el cuerpo de cada una lo escriben T29 a T31): su ``invoke`` dice que aún no está y **no escribe nada** (la de «Escombrera por tongadas…», que ya lo tiene desde la T29, no cuenta).
- **Registro simétrico**: ``unregister()`` quita las comprobaciones de estado y ``register()`` las pone, sin repetirse ni pisar la de otro.

RF-031-22 sigue en ``PENDING`` del guardián de cobertura hasta que la T31 cierre las órdenes (la T28 solo catalogó y puso su estado): por eso los métodos de esta prueba **no lo citan**.

Un proyecto para toda la clase (V01 activa y V02). Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

import bpy

from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import draw
from tests.support.trees import remove_tree

REASON = "Prueba del catálogo de los destinos del estéril"
WEST, SOUTH, SIZE_M = 700_000.0, 4_400_000.0, 400.0
EDIT_FILLS, DESIGN, BALANCE = "geoblender.des_edit_fills", "geoblender.des_design_waste_dump", "geoblender.res_compute_balance"
STAGE, CLOSE = "geoblender.des_stage_dumps", "geoblender.des_close_dump_to_balance"
FIVE = (EDIT_FILLS, DESIGN, BALANCE, STAGE, CLOSE)
"""Las cinco órdenes de la 031."""
EDIT_DUMP = "geoblender.des_edit_dump"
INTERNAL = tuple(f"geoblender.{name}" for name in ("res_edit_balance_plan", "res_edit_balance_period", "res_edit_balance_opening", "res_edit_balance_adjustment", "res_edit_balance_use",
                                                   "res_remove_balance_item", "res_export_balance_csv"))
"""Las órdenes internas del panel «Rellenos y escombreras»: los diálogos de cada fila (T30) y «Exportar el balance…» (T31); no están en el menú."""
WITHOUT_DIALOG: tuple[str, ...] = ()
"""Las que aún no tienen su ventana: **ninguna** desde la T31 («Escombrera por tongadas…», T29; «Gestor de rellenos…», T30; «Balance de tierras…», «Estado de los destinos…» y «Cerrar al volumen del balance…», T31:
``test_balance_dialogs`` y ``milestone_balance_dialogs``)."""
PROVISIONAL = "geoblender.des_fill_slope"
"""La que sigue provisional (S-2)."""
RECLAMATION = "GEOBLENDER_MT_ui_reclamation"
MENU_ORDER = (EDIT_FILLS, PROVISIONAL, DESIGN, BALANCE, STAGE, CLOSE)
NO_PROJECT = "Abra un proyecto"
NOT_EDITABLE = "V02 está en estado SUPERADO: cree una versión nueva a partir de ella"


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class DumpCatalogNoProjectTest(unittest.TestCase):
    """La extensión habilitada, sin ningún proyecto abierto."""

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

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def test_the_five_orders_are_real_and_available_and_the_slope_fill_is_still_provisional(self) -> None:
        """P-17, S-2, UI-13 (plan 031 §5.5): las cinco órdenes tienen su clase real (no provisional), su comprobación de estado y están disponibles (la entrada 031 está entregada); «Relleno mínimo de un
        talud…» sigue provisional y no disponible; y la provisional del balance ya no existe."""
        for idname in FIVE:
            with self.subTest(orden=idname):
                cls = self.commands.registered_class(idname)
                self.assertIsNotNone(cls)
                self.assertFalse(self.commands.is_provisional(cls))
                self.assertIsNotNone(self.commands.check_of(idname))
                self.assertTrue(self.commands.is_available(idname))
        provisional = self.commands.registered_class(PROVISIONAL)
        self.assertTrue(self.commands.is_provisional(provisional))
        self.assertFalse(self.commands.is_available(PROVISIONAL))
        self.assertIsNone(self.commands.registered_class("geoblender.des_show_earthworks_balance"))
        self.assertEqual({cls.bl_idname for cls in self.des_dump.classes}, {EDIT_FILLS, EDIT_DUMP, DESIGN, STAGE, CLOSE}, "las cuatro del menú y «Editar…» de un destino, interna (T30)")
        self.assertEqual({cls.bl_idname for cls in self.res_balance.classes}, {BALANCE, *INTERNAL}, "«Balance de tierras…» y los diálogos internos del plan del balance (T30)")

    def test_without_a_project_every_order_says_to_open_one(self) -> None:
        """UI-13 (plan 031 §5.5): sin proyecto abierto, las cinco están desactivadas con «Abra un proyecto» (y, en inglés, «Open a project») y el ``poll`` de cada clase real lo dice."""
        cat = self.commands.catalog()
        for idname in FIVE:
            with self.subTest(orden=idname):
                self.assertEqual(self.commands.not_applicable(bpy.context, cat.commands[idname]), NO_PROJECT)
                self.assertFalse(self.commands.registered_class(idname).poll(bpy.context))
        self.i18n.set_language("en")
        self.assertEqual(self.commands.not_applicable(bpy.context, cat.commands[DESIGN]), "Open a project")
        self.assertEqual(self.des_dump.reason_of(STAGE), "Open a project")
        self.assertEqual(self.res_balance.reason_of(BALANCE), "Open a project")

    def test_the_reclamation_menu_draws_the_group_in_order_with_the_five_disabled(self) -> None:
        """(BS §8.8, plan 031 §5.5, UI-34, UI-08): el menú Restauración dibuja el grupo en su orden, con el rótulo de cada una en el idioma de Geoblender (sin ninguna clave interna) y las seis
        desactivadas sin proyecto (la provisional, por serlo)."""
        cat = self.commands.catalog()
        for language in ("es", "en"):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                layout = draw(bpy.types.GEOBLENDER_MT_ui_reclamation, bpy.context)
                shown = [item for item in layout.of_kind("operator") if item.target in MENU_ORDER]
                self.assertEqual([item.target for item in shown], list(MENU_ORDER))
                for item in shown:
                    command = cat.commands[item.target]
                    self.assertEqual(item.text, command.label_es if language == "es" else command.label)
                    self.assertNotIn("des_", item.text)
                    self.assertNotIn("geoblender.", item.text)
                    self.assertFalse(item.enabled, item.target)

    def test_the_volumetrics_menu_draws_the_balance_as_a_cross_access(self) -> None:
        """P-17: Volumetría ▸ Materiales y balance dibuja «Balance de tierras…» (``res_compute_balance``, por ``ref``) y no la provisional que sustituyó."""
        layout = draw(bpy.types.GEOBLENDER_MT_ui_volumetrics, bpy.context)
        targets = [item.target for item in layout.of_kind("operator")]
        self.assertEqual(targets.count(BALANCE), 1)
        self.assertNotIn("geoblender.des_show_earthworks_balance", targets)

    def test_registering_twice_does_not_repeat_the_checks_and_unregistering_removes_only_ours(self) -> None:
        """Principio 8: ``unregister()`` de los dos módulos quita las comprobaciones que pusieron (la que otro cambió después es suya) y ``register()`` las vuelve a poner sin pisar la de otro; idempotentes."""
        checks = {**self.des_dump.CHECKS, **self.res_balance.CHECKS}
        self.assertEqual(set(checks), set(FIVE))
        self.des_dump.register()
        self.des_dump.register()
        self.res_balance.register()
        for idname, check in checks.items():
            self.assertIs(self.commands.check_of(idname), check, idname)
        other = lambda _context, _cmd: "otra"  # noqa: E731 - la de otro módulo
        self.commands.register_check(CLOSE, other)
        try:
            self.des_dump.unregister()
            self.assertIs(self.commands.check_of(CLOSE), other, "no se quita la comprobación de otro")
            self.assertIsNone(self.commands.check_of(EDIT_FILLS))
        finally:
            self.commands.unregister_check(CLOSE)
            self.des_dump.register()
        self.res_balance.unregister()
        self.assertIsNone(self.commands.check_of(BALANCE))
        self.res_balance.register()
        self.assertIs(self.commands.check_of(BALANCE), self.res_balance.CHECKS[BALANCE])
        self.assertIs(self.commands.check_of(DESIGN), self.des_dump.CHECKS[DESIGN])


class DumpCatalogStateTest(unittest.TestCase):
    """La extensión habilitada una vez y un proyecto con V01 activa y V02."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-t28-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        for name, module in (("ps", "bl.scene.project_session"), ("session", "bl.ops.core_provenance"), ("commands", "bl.ui.commands"), ("i18n", "core.i18n"), ("des_dump", "bl.ops.des_dump")):
            setattr(cls, name, _module(module))
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(WEST, SOUTH, WEST + SIZE_M, SOUTH + SIZE_M), grid_step_m=2.0))
        cls.project = core_project.create_project(cls.folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        store = _module("core.versions.store")
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = store.create_version(conn, cls.project, feature="destinos", title="Destinos", reason=REASON)
            cls.v02, _revision = store.create_version(conn, cls.project, feature="otra", title="Otra", reason=REASON)
        cls.project.refresh_header()
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        cls.set_active(cls.v01)

    @staticmethod
    def set_active(version: Any) -> None:
        assert bpy.ops.geoblender.core_set_active_version(version_uid="" if version is None else version.uid) == {"FINISHED"}

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def reasons(self) -> dict[str, str]:
        """Lo que dice la comprobación de cada una de las cinco ahora."""
        cat = self.commands.catalog()
        return {idname: self.commands.not_applicable(bpy.context, cat.commands[idname]) for idname in FIVE}

    def operations(self) -> int:
        """Las operaciones del proyecto (lo que escribiría una orden): ninguna orden de esta tarea debe cambiarlo."""
        with self.project.read() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM gb_operation").fetchone()[0])

    def test_a_with_an_editable_version_all_five_are_enabled(self) -> None:
        """UI-13 (plan 031 §5.5): con el proyecto en escritura y V01 (editable) activa, las cinco están activas (la comprobación da "" y el ``poll`` de su clase, verdadero) y el menú las dibuja activas, en los
        dos idiomas; sin versión activa siguen activas (la orden la pide al lanzarse, RF-009-05, como las de Diseño)."""
        self.assertEqual(self.reasons(), dict.fromkeys(FIVE, ""))
        for idname in FIVE:
            self.assertTrue(self.commands.registered_class(idname).poll(bpy.context), idname)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            shown = {item.target: item.enabled for item in draw(bpy.types.GEOBLENDER_MT_ui_reclamation, bpy.context).of_kind("operator") if item.target in MENU_ORDER}
            with self.subTest(idioma=language):
                self.assertTrue(all(shown[idname] for idname in FIVE), shown)
                self.assertFalse(shown[PROVISIONAL], "la provisional sigue desactivada")
        self.set_active(None)
        self.addCleanup(self.set_active, self.v01)
        self.assertEqual(self.reasons(), dict.fromkeys(FIVE, ""))

    def test_b_a_read_only_project_disables_all_five_with_its_cause(self) -> None:
        """UI-13 (plan 031 §5.5): con el proyecto en solo lectura las cinco están desactivadas con «Proyecto en solo lectura: …» (el mismo texto que las de Diseño y la cubicación), su ``poll`` es falso y el
        menú las dibuja desactivadas, en los dos idiomas; al volver a escritura, todas se pueden."""
        project = self.project
        with mock.patch.object(project, "_status", project.status):
            project.set_read_only(_module("core.project").ReadOnlyCode.REQUESTED, "prueba")
            reason = self.session.write_unavailable()
            self.assertTrue(reason.startswith("Proyecto en solo lectura: "), reason)
            self.assertEqual(self.reasons(), dict.fromkeys(FIVE, reason))
            for idname in FIVE:
                self.assertFalse(self.commands.registered_class(idname).poll(bpy.context), idname)
            for language in ("es", "en"):
                self.i18n.set_language(language)
                shown = {item.target: item.enabled for item in draw(bpy.types.GEOBLENDER_MT_ui_reclamation, bpy.context).of_kind("operator") if item.target in FIVE}
                with self.subTest(idioma=language):
                    self.assertFalse(any(shown.values()), shown)
            self.i18n.set_language("en")
            self.assertEqual(self.reasons()[DESIGN], self.session.write_unavailable())
            self.i18n.set_language("es")
        self.assertEqual(self.reasons(), dict.fromkeys(FIVE, ""))

    def test_c_a_version_that_is_not_editable_disables_all_five_with_its_cause(self) -> None:
        """UI-13, RF-009-21 (plan 031 §5.5): con la versión activa SUPERADO («V02 está en estado SUPERADO: cree una versión nueva a partir de ella») las cinco están desactivadas con ese texto y, con V01, todas
        se pueden."""
        with self.project.write_transaction() as conn:  # V02 VIGENTE y después SUPERADO
            conn.execute("UPDATE gb_version SET status = 'VIGENTE' WHERE uid = ?", (self.v02.uid,))
            conn.execute("UPDATE gb_version SET status = 'SUPERADO', reason_closed = ? WHERE uid = ?", (REASON, self.v02.uid))
        self.set_active(self.v02)
        self.addCleanup(self.set_active, self.v01)
        self.assertEqual(self.reasons(), dict.fromkeys(FIVE, NOT_EDITABLE))
        for idname in FIVE:
            self.assertFalse(self.commands.registered_class(idname).poll(bpy.context), idname)
        self.set_active(self.v01)
        self.assertEqual(self.reasons(), dict.fromkeys(FIVE, ""))

    def test_d_every_order_has_its_own_window_and_none_says_it_is_not_available(self) -> None:
        """RF-031-22, HT-4, UI-18 (plan 031 §5.5; T31): ninguna de las cinco conserva el ``execute`` provisional que decía «aún no está disponible» (cada una hace lo suyo: el gestor abre su panel y las demás tienen su
        diálogo); lo que ya no se lanza, no escribe nada. El texto de «aún no» sigue siendo el de una orden **de la 031 sin ventana** (su nombre tal cual lo dice el menú, en los dos idiomas y sin ninguna clave
        interna) por si una orden futura lo necesita."""
        self.set_active(self.v01)
        before = self.operations()
        for idname in FIVE:
            with self.subTest(orden=idname):
                self.assertIsNot(getattr(self.commands.registered_class(idname), "execute"), self.des_dump.StatefulCommand.execute)
        for idname in FIVE:
            command = self.commands.catalog().commands[idname]
            self.assertEqual(self.des_dump.not_available_text(idname), f"«{command.label_es}» aún no está disponible: su ventana llegará en una próxima actualización de Geoblender")
            self.i18n.set_language("en")
            self.assertEqual(self.des_dump.not_available_text(idname), f"«{command.label}» is not available yet: its window arrives in a later update of Geoblender")
            self.i18n.set_language("es")
            self.assertNotIn("geoblender.", self.des_dump.not_available_text(idname))
        self.assertEqual(self.operations(), before)

    def test_e_the_cause_of_a_disabled_order_is_said_once_by_its_poll_and_not_repeated_in_its_description(self) -> None:
        """UI-09, UI-13 (T46; H3-16): el motivo de una orden desactivada lo da su ``poll`` (Blender lo enseña en el tooltip como «Disabled: …») y la descripción no lo repite; la de una activa no lleva otra línea."""
        for idname in FIVE:
            cls = self.commands.registered_class(idname)
            self.assertNotIn("\n", cls.description(bpy.context, None))
        project = self.project
        with mock.patch.object(project, "_status", project.status):
            project.set_read_only(_module("core.project").ReadOnlyCode.REQUESTED, "prueba")
            reason = self.session.write_unavailable()
            for idname in FIVE:
                with self.subTest(orden=idname):
                    cls = self.commands.registered_class(idname)
                    with mock.patch.object(cls, "poll_message_set") as said:
                        self.assertFalse(cls.poll(bpy.context))
                    said.assert_called_once_with(reason)
                    self.assertNotIn(reason, cls.description(bpy.context, None))


if __name__ == "__main__":
    unittest.main()
