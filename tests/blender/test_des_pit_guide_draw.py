# SPDX-License-Identifier: GPL-3.0-or-later
"""Dibujar la guía de una rampa por guía en la vista, con eventos simulados (spec 032, T17; HU-032-1; RF-032-24, D-9; plan 032 §5.3.3, §5.5 y S-3;
UI-09, UI-13, UI-16, UI-17, UI-28, UI-31, UI-32).

Un proyecto propio (200 × 200 m, V01) abierto en escritura y, en la escena, una superficie inclinada (una malla de dos triángulos, en locales) sobre
la que encajan los clics. En ``blender -b`` no hay regiones: la prueba sustituye solo **el rayo de la vista** bajo el ratón
(``des_pit_guide.view_ray``) y el resto es de verdad (``Scene.ray_cast`` contra la malla, el modal con sus eventos, la orden que guarda, el
proyecto). Los valores son **de prueba**, inventados.

- RF-032-24, UI-31, UI-32 (a): cada clic sobre la superficie añade un vértice **encajado a ella** (en absolutas float64, con la cota de la
  superficie); un clic fuera no añade nada y lo dice; ``R`` marca y desmarca la revuelta en el último (no en el primero), Retroceso quita el
  último y su marca; la barra de estado dice las teclas y lo que hay; la vista dibuja los números y las revueltas con su texto; orbitar pasa a
  Blender.
- RF-032-24, RF-032-21 (b): Intro guarda la guía como **capa de líneas del proyecto con su nombre** (la operación de proyecto ``des.draw_pit_guide``,
  con la capa ``gis_fea_…`` como una importada, **editable en QGIS** (E6): la lista de capas de líneas la ofrece y la corta la lee) y vuelve el diálogo de la rampa **con
  la capa elegida**, su línea y las revueltas, y lo que tenía escrito.
- UI-16, UI-17 (c): Esc y conmutar a Blender no dejan rastro: ni operaciones, ni datos, ni dibujo, ni texto en la barra; vuelve el diálogo
  como estaba (con Esc).
- UI-09 (d): Intro con un solo vértice, o con una revuelta en el último, no guarda nada: lo dice y el dibujo sigue; un nombre que ya tiene
  otra capa se rechaza sin escribir nada (y el nombre propuesto no choca).
- RF-032-24, UI-28 (e): el diálogo de la rampa por guía lleva el botón «Dibujar la guía en la vista…» en el grupo de la guía, a todo el ancho;
  las dos órdenes son internas de la entrada 032 del catálogo; sin proyecto en escritura, desactivada con su causa (UI-13).
- RF-032-24, UI-16 (f; spec 032, T38, fallo 1 del H3): el diálogo vuelve **con la orden de verdad**: lo recuerda una instancia real de «Rampa por
  guía…» (que da su ``bl_idname`` en la forma de C, ``GEOBLENDER_OT_…``) y ``reopen_ramp_dialog`` lanza la orden registrada con lo que tenía (en
  ``blender -b`` solo se sustituye ``_has_screen`` y lo que hace la orden al lanzarse, no ``_order_of``).
- UI-16 (g; T38, el diálogo que tapaba la vista): el botón de la guía es de ``template_popup_confirm`` (cierra la ventana al empezar el dibujo, sin ser
  el de Intro) y la orden dibuja su pie, «Guardar» y «Cancelar», que ejecuta otra instancia con todo lo escrito y ``from_dialog``; esa instancia
  recupera lo que la de la ventana tenía (lanzada desde la interfaz y lo ya declarado).
- RF-032-24, UI-02 (h; T39, segunda pasada del H3): lanzado desde el diálogo (contexto sin ``workspace``, con ``window.workspace``), la barra de
  estado enseña las instrucciones desde el principio; las vuelve a poner si la ventana emergente las borra al cerrarse; Esc las quita y conmutar
  sigue cancelando.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, ClassVar
from unittest import mock

import bpy
import numpy as np

from tests.blender.test_ui_dialogs import _defaults
from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import operator_self
from tests.support.trees import remove_tree

REASON = "Prueba de la guía dibujada en la vista"
CENTER = (612000.0, 4251000.0)
HALF_M = 100.0
SLOPE = 0.1
"""La superficie: z = 400 + 0,1·(x − x₀) m, de 80 m de lado alrededor del centro."""
DRAW_GUIDE, SAVE_GUIDE = "geoblender.des_draw_pit_guide", "geoblender.des_save_pit_guide"
GUIDE_RAMP = "geoblender.des_pit_guide_ramp"


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def press(kind: str, *, at: tuple[float, float] | None = None, value: str = "PRESS") -> SimpleNamespace:
    """Un evento simulado: ``at``, el punto absoluto en planta al que apunta el ratón (lo traduce el rayo sustituido)."""
    return SimpleNamespace(type=kind, value=value, mouse_x=0, mouse_y=0, at=at)


class GuideDrawTest(unittest.TestCase):
    """La extensión habilitada y un proyecto en escritura para toda la clase."""

    origin: ClassVar[np.ndarray]

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        folder = Path(tempfile.mkdtemp(prefix="gb-g17-"))
        cls.addClassCleanup(remove_tree, folder)
        (folder / "proyectos").mkdir()
        cls.ps = _module("bl.scene.project_session")
        cls.session = _module("bl.ops.core_provenance")
        cls.guide = _module("bl.ops.des_pit_guide")
        cls.des_pit = _module("bl.ops.des_pit")
        cls.gis_store = _module("gis.store")
        cls.i18n = _module("core.i18n")
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(CENTER[0] - HALF_M, CENTER[1] - HALF_M, CENTER[0] + HALF_M,
                                                                          CENTER[1] + HALF_M), grid_step_m=2.0))
        cls.project = core_project.create_project(folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        store = _module("core.versions.store")
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = store.create_version(conn, cls.project, feature="guia", title="Guía", reason=REASON)
        cls.project.refresh_header()
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}
        georef = _module("bl.scene.georef").project_georeference()
        cls.origin = np.array(georef.origin, dtype=np.float64)
        cls.surface = cls.make_surface()

    @classmethod
    def make_surface(cls) -> Any:
        """Una superficie inclinada de 80 m de lado en la escena (en locales: absoluta − GeoOrigin), sobre la que encajan los clics."""
        corners = np.array([(CENTER[0] + dx, CENTER[1] + dy) for dx, dy in ((-40, -40), (40, -40), (40, 40), (-40, 40))], dtype=np.float64)
        z = 400.0 + SLOPE * (corners[:, 0] - CENTER[0])
        local = np.column_stack([corners, z]) - cls.origin
        mesh = bpy.data.meshes.new("superficie_guia")
        mesh.from_pydata([tuple(map(float, row)) for row in local], [], [(0, 1, 2), (0, 2, 3)])
        obj = bpy.data.objects.new("superficie_guia", mesh)
        bpy.context.scene.collection.objects.link(obj)
        bpy.context.view_layer.update()
        return obj

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.status: list[Any] = []
        self.workspace = SimpleNamespace(name="Espacio de la guía", status_text_set=self.status.append)
        self.context = SimpleNamespace(scene=bpy.context.scene, evaluated_depsgraph_get=bpy.context.evaluated_depsgraph_get, workspace=self.workspace,
                                       window=None, window_manager=SimpleNamespace(modal_handler_add=lambda op: None))
        patcher = mock.patch.object(self.guide, "view_ray", side_effect=self.ray)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.guide.DRAWING.stop)
        self.reports: list[tuple[str, str]] = []

    def ray(self, _context: Any, event: Any) -> Any:
        """El rayo vertical de la vista en planta que pasa por el punto ``event.at`` (en locales), desde arriba."""
        if event.at is None:
            return None
        x, y = (np.asarray(event.at, dtype=np.float64) - self.origin[:2]).tolist()
        return (x, y, 2000.0 - self.origin[2]), (0.0, 0.0, -1.0)

    def operator(self, **values: Any) -> Any:
        cls = self.guide.GEOBLENDER_OT_des_draw_pit_guide
        return operator_self(cls, report=lambda kind, text: self.reports.append((next(iter(kind)), text)), bl_idname=cls.bl_idname,
                             **{**_defaults(cls), **values})

    def start(self, **values: Any) -> Any:
        drawing = self.operator(**values)
        self.assertEqual(drawing.invoke(self.context, None), {"RUNNING_MODAL"})
        return drawing

    def counts(self) -> tuple[int, int]:
        with self.project.read() as conn:
            return (int(conn.execute("SELECT count(*) FROM gb_operation").fetchone()[0]),
                    int(conn.execute("SELECT count(*) FROM gb_dataset").fetchone()[0]))

    def remember_dialog(self, **values: Any) -> None:
        """El diálogo de «Rampa por guía…» dibujado una vez con ``values`` (así se recuerda lo escrito)."""
        cls = self.des_pit.GEOBLENDER_OT_des_pit_guide_ramp
        dialog = operator_self(cls, report=lambda kind, text: None, properties=SimpleNamespace(is_property_set=lambda name: False),
                               bl_idname=cls.bl_idname, **{**_defaults(cls), **values})
        cls.draw(dialog, bpy.context)

    # --- (a) Los clics, las teclas y lo que se dibuja -------------------------------------------------------------------------------------

    def test_a_clicks_snap_to_the_surface_and_the_keys_work(self) -> None:
        """RF-032-24, UI-31, UI-32: los clics encajan a la superficie (absolutas float64 con su cota); fuera de ella no se añade nada y se dice;
        ``R`` marca y desmarca la revuelta (no en el primero); Retroceso quita el último y su marca; la barra dice las teclas; orbitar pasa."""
        drawing = self.start()
        self.assertTrue(self.guide.DRAWING.active)
        self.assertIn("Intro: guardar", self.status[-1])
        self.assertIn("Esc: cancelar", self.status[-1])
        self.assertEqual(drawing.modal(self.context, press("R")), {"RUNNING_MODAL"})  # sin vértices: el primero es el arranque
        self.assertIn("primer vértice", self.status[-1])
        clicks = [(CENTER[0] - 30.0, CENTER[1] - 20.0), (CENTER[0] + 10.25, CENTER[1] - 20.0), (CENTER[0] + 10.25, CENTER[1] + 15.5)]
        for at in clicks:
            self.assertEqual(drawing.modal(self.context, press("LEFTMOUSE", at=at)), {"RUNNING_MODAL"})
        self.assertEqual(drawing.modal(self.context, press("LEFTMOUSE", at=(CENTER[0] + 60.0, CENTER[1]))), {"RUNNING_MODAL"})  # fuera
        self.assertIn("No hay ninguna superficie", self.status[-1])
        self.assertEqual(drawing.modal(self.context, press("LEFTMOUSE", at=None)), {"RUNNING_MODAL"})  # el ratón fuera de la vista
        points = np.array(drawing._points)
        self.assertEqual(points.shape, (3, 3))
        self.assertEqual(points.dtype, np.float64)
        self.assertTrue(np.allclose(points[:, :2], clicks, atol=1e-3))
        self.assertTrue(np.allclose(points[:, 2], 400.0 + SLOPE * (points[:, 0] - CENTER[0]), atol=1e-3))  # la cota, la de la superficie
        drawing.modal(self.context, press("R"))
        self.assertEqual(drawing._marks, {3})
        drawing.modal(self.context, press("R"))
        self.assertEqual(drawing._marks, set())
        drawing.modal(self.context, press("R"))
        drawing.modal(self.context, press("BACK_SPACE"))
        self.assertEqual((len(drawing._points), drawing._marks), (2, set()))
        drawing.modal(self.context, press("LEFTMOUSE", at=clicks[2]))
        drawing.modal(self.context, press("R", value="RELEASE"))  # soltar no hace nada
        self.assertEqual(drawing._marks, set())
        self.assertEqual(drawing.modal(self.context, press("MIDDLEMOUSE")), {"PASS_THROUGH"})  # orbitar y encuadrar siguen
        self.assertEqual(drawing.modal(self.context, press("WHEELUPMOUSE")), {"PASS_THROUGH"})
        self.assertIn("3 vértices, 0 revueltas", self.status[-1])
        drawing.modal(self.context, press("LEFTMOUSE", at=(CENTER[0] + 10.25, CENTER[1] + 30.0)))
        drawing.modal(self.context, press("BACK_SPACE"))
        drawing.modal(self.context, press("R"))
        labels = self.guide.vertex_labels(self.guide.DRAWING.points, self.guide.DRAWING.marks)  # lo que dibuja la vista: los mismos puntos
        self.assertEqual([text for text, _point, _turned in labels], ["1", "2", "3 · revuelta"])
        self.assertEqual(drawing.modal(self.context, press("ESC")), {"CANCELLED"})

    # --- (b) Intro guarda la capa y la deja elegida ---------------------------------------------------------------------------------------

    def test_b_enter_saves_the_layer_and_chooses_it_in_the_dialog(self) -> None:
        """RF-032-24: Intro guarda la guía como capa de líneas del proyecto **con su nombre** (operación ``des.draw_pit_guide``, de proyecto); la
        lista de capas de líneas del diálogo la ofrece, la corta la lee como una importada y el diálogo de la rampa vuelve con ella elegida, su
        línea, las revueltas y lo que tenía escrito."""
        self.remember_dialog(name="RAMPA ESTE", gradient="9,5", guide_mode="widen", levels="fondo 440")
        reopened: list[tuple[str, dict[str, Any]]] = []
        order = mock.MagicMock(side_effect=lambda how, **values: reopened.append((how, values)))
        operations, _datasets = self.counts()
        drawing = self.start()
        clicks = [(CENTER[0] - 30.0, CENTER[1] - 20.0), (CENTER[0] + 10.0, CENTER[1] - 20.0), (CENTER[0] + 10.0, CENTER[1] + 15.0),
                  (CENTER[0] - 20.0, CENTER[1] + 15.0)]
        for at in clicks:
            drawing.modal(self.context, press("LEFTMOUSE", at=at))
            if at == clicks[2]:
                drawing.modal(self.context, press("R"))
        real_order = self.guide._order_of
        with mock.patch.object(self.guide, "_has_screen", return_value=True), \
                mock.patch.object(self.guide, "_order_of", side_effect=lambda idname: real_order(idname) if idname == SAVE_GUIDE else order):
            self.assertEqual(drawing.modal(self.context, press("RET")), {"FINISHED"})
        self.assertFalse(self.guide.DRAWING.active)
        self.assertIsNone(self.status[-1])
        dataset = "gis_fea_guia_rampa_este"
        records = {record.name: record for record in self.gis_store.list_gis_datasets(self.project)}
        self.assertIn(dataset, records)
        self.assertTrue(records[dataset].qgis_editable, "RF-032-21, E6: la guía dibujada se edita en QGIS sin que se bloquee (hito H2, T19)")
        with self.project.read() as conn:
            ops = conn.execute("SELECT op_type, status FROM gb_operation ORDER BY rowid DESC LIMIT 1").fetchall()
            count = int(conn.execute("SELECT count(*) FROM gb_operation").fetchone()[0])
        self.assertEqual(ops, [("des.draw_pit_guide", "done")])
        self.assertEqual(count, operations + 1)
        layer = self.gis_store.load_features(self.project, dataset)
        self.assertEqual((layer.kind, layer.fids), ("line", (1,)))
        self.assertTrue(np.allclose(layer.parts[0][0][0], clicks, atol=1e-3))
        self.assertEqual((layer.values["nombre"], layer.values["revueltas"]), (("GUÍA RAMPA ESTE",), ("3",)))
        self.assertIn(dataset, [item[0] for item in self.des_pit.guide_layer_items(None, None)])
        line = _module("design.pit_guide").guide_line(layer, "GUÍA RAMPA ESTE", ramp="RAMPA ESTE", code="q", layer_name=dataset)
        self.assertEqual(line[1], (1, 2, 3, 4))
        self.assertEqual(len(reopened), 1)
        how, values = reopened[0]
        self.assertEqual(how, "INVOKE_DEFAULT")
        self.assertEqual((values["guide_layer"], values["guide_feature"], values["switchbacks"]), (dataset, "GUÍA RAMPA ESTE", "3"))
        self.assertEqual((values["name"], values["gradient"], values["guide_mode"], values["levels"]), ("RAMPA ESTE", "9,5", "widen", "fondo 440"))

    # --- (c) Esc y conmutar no dejan rastro -----------------------------------------------------------------------------------------------

    def test_c_esc_and_switching_leave_no_trace(self) -> None:
        """UI-16, UI-17: Esc tras dibujar, y conmutar a Blender (otro espacio de trabajo), no escriben nada en el proyecto, quitan el dibujo y el
        texto de la barra; con Esc vuelve el diálogo de la rampa como estaba (sin cambios)."""
        self.remember_dialog(name="RAMPA OESTE", gradient="8")
        before = self.counts()
        reopened: list[dict[str, Any]] = []
        for how in ("esc", "switch"):
            with self.subTest(como=how), mock.patch.object(self.guide, "reopen_ramp_dialog", side_effect=lambda changes=None: reopened.append(changes or {})):
                del reopened[:]
                drawing = self.start()
                for at in ((CENTER[0], CENTER[1]), (CENTER[0] + 20.0, CENTER[1]), (CENTER[0] + 20.0, CENTER[1] + 20.0)):
                    drawing.modal(self.context, press("LEFTMOUSE", at=at))
                drawing.modal(self.context, press("R"))
                if how == "esc":
                    self.assertEqual(drawing.modal(self.context, press("ESC")), {"CANCELLED"})
                    self.assertEqual(reopened, [{}])
                else:
                    switched = SimpleNamespace(**{**vars(self.context), "workspace": SimpleNamespace(name="Layout", status_text_set=self.status.append)})
                    self.assertEqual(drawing.modal(switched, press("MOUSEMOVE")), {"CANCELLED"})
                    self.assertEqual(reopened, [])
                self.assertFalse(self.guide.DRAWING.active)
                self.assertEqual((self.guide.DRAWING.points, self.guide.DRAWING.marks), ([], set()))
                self.assertIsNone(self.status[-1])
                self.assertEqual(self.counts(), before)

    # --- (d) Lo que no vale -----------------------------------------------------------------------------------------------------------------

    def test_d_what_does_not_hold_saves_nothing(self) -> None:
        """UI-09: Intro con un vértice o con la revuelta en el último no guarda nada, lo dice y el dibujo sigue; un nombre que ya tiene otra capa
        se rechaza sin escribir nada, y el nombre que se propone no choca («… 2»)."""
        before = self.counts()
        drawing = self.start()
        drawing.modal(self.context, press("LEFTMOUSE", at=(CENTER[0], CENTER[1])))
        self.assertEqual(drawing.modal(self.context, press("RET")), {"RUNNING_MODAL"})
        self.assertIn("necesita al menos dos", self.status[-1])
        drawing.modal(self.context, press("LEFTMOUSE", at=(CENTER[0] + 15.0, CENTER[1])))
        drawing.modal(self.context, press("R"))
        self.assertEqual(drawing.modal(self.context, press("RET")), {"RUNNING_MODAL"})
        self.assertIn("revuelta gira en un vértice interior", self.status[-1])
        self.assertTrue(self.guide.DRAWING.active)
        self.assertEqual(self.counts(), before)
        drawing.modal(self.context, press("ESC"))
        draw = _module("design.pit_guide_draw")
        line = np.array(((CENTER[0], CENTER[1]), (CENTER[0] + 15.0, CENTER[1] + 5.0)))
        draw.save_drawn_guide(self.project, "GUÍA OCUPADA", line)
        after = self.counts()
        with self.assertRaises(_module("design.messages").DesignError) as caught:
            draw.save_drawn_guide(self.project, "Guía ocupada", line)
        self.assertEqual(caught.exception.code, "des.pit_guide_draw_taken")
        self.assertEqual(self.counts(), after)
        self.assertEqual(self.guide.free_name("GUÍA OCUPADA"), "GUÍA OCUPADA 2")
        with self.assertRaises(RuntimeError):  # la orden que guarda lo dice y no escribe nada
            bpy.ops.geoblender.des_save_pit_guide(layer_name="guia ocupada", points=self.guide.points_text(list(line)), switchbacks="")
        self.assertEqual(self.counts(), after)

    # --- (e) El botón del diálogo y las órdenes ---------------------------------------------------------------------------------------------

    def test_e_the_button_of_the_dialog_and_the_orders(self) -> None:
        """RF-032-24, UI-28: el diálogo de «Rampa por guía…» lleva «Dibujar la guía en la vista…» en el grupo de la guía, en su fila, a todo el
        ancho; las dos órdenes, internas de la entrada 032 del catálogo, con sus textos en español; con el proyecto en escritura, disponible."""
        cls = self.des_pit.GEOBLENDER_OT_des_pit_guide_ramp
        dialog = operator_self(cls, report=lambda kind, text: None, properties=SimpleNamespace(is_property_set=lambda name: False),
                               bl_idname=cls.bl_idname, **_defaults(cls))
        cls.draw(dialog, bpy.context)
        items = dialog.layout.items
        buttons = [item for item in items if item.kind == "template_popup_confirm" and item.target == DRAW_GUIDE]
        self.assertEqual([item.text for item in buttons], ["Dibujar la guía en la vista…"])
        names = [item.target for item in items if item.kind in ("prop", "operator", "template_popup_confirm")]
        self.assertLess(names.index("guide_feature"), names.index(DRAW_GUIDE))
        self.assertLess(names.index(DRAW_GUIDE), names.index("levels"))
        self.assertFalse(buttons[0].property_split)
        catalog = _module("bl.ui.commands").catalog()
        for key, label in ((DRAW_GUIDE, "Dibujar la guía en la vista…"), (SAVE_GUIDE, "Guardar la guía dibujada…")):
            command = catalog.commands[key]
            self.assertEqual((command.entry, command.kind, command.label_es), ("032", "internal", label))
        self.assertTrue(bpy.ops.geoblender.des_draw_pit_guide.poll())
        with self.assertRaises(RuntimeError):  # desde un guion no hay nada que dibujar
            bpy.ops.geoblender.des_draw_pit_guide()

    # --- (f) El diálogo vuelve con la orden de verdad (T38) ---------------------------------------------------------------------------------

    def test_f_the_dialog_comes_back_with_the_real_order(self) -> None:
        """RF-032-24, UI-16 (spec 032, T38; fallo 1 del H3): lo recuerda una **instancia real** de «Rampa por guía…» (su ``bl_idname`` es
        ``GEOBLENDER_OT_des_pit_guide_ramp``, no el de su clase) y ``reopen_ramp_dialog`` lanza **la orden registrada** con lo que tenía y lo que
        cambia: antes, ``AttributeError`` («could not be found»). Se sustituyen solo ``_has_screen`` (en ``blender -b`` no hay ventanas) y lo que
        hace la orden al lanzarse (en ``blender -b``, ``INVOKE_DEFAULT`` ejecuta ``execute``: trampas §2), nunca ``_order_of``."""
        cls = self.des_pit.GEOBLENDER_OT_des_pit_guide_ramp
        seen: list[tuple[str, dict[str, Any]]] = []

        def remembers(operator: Any, _context: Any) -> set[str]:
            seen.append(("idname", {"bl_idname": operator.bl_idname}))
            self.guide.remember_ramp_dialog(operator)
            return {"FINISHED"}

        with mock.patch.object(cls, "execute", remembers):
            self.assertEqual(bpy.ops.geoblender.des_pit_guide_ramp("EXEC_DEFAULT", name="RAMPA NORTE", gradient="7,5", levels="fondo 430"), {"FINISHED"})
        self.assertEqual(seen, [("idname", {"bl_idname": "GEOBLENDER_OT_des_pit_guide_ramp"})])  # la forma de C: la que daba el fallo
        remembered = self.guide.remembered_dialog()
        self.assertEqual(remembered["order"], "geoblender.des_pit_guide_ramp")
        self.assertEqual(self.guide.python_idname("GEOBLENDER_OT_des_pit_guide_ramp"), "geoblender.des_pit_guide_ramp")
        self.assertEqual(self.guide._order_of("GEOBLENDER_OT_des_pit_guide_ramp").idname(), "GEOBLENDER_OT_des_pit_guide_ramp")
        reopened: list[dict[str, Any]] = []

        def reopens(operator: Any, _context: Any) -> set[str]:
            reopened.append({name: getattr(operator, name) for name in ("name", "gradient", "levels", "guide_feature", "switchbacks")})
            return {"FINISHED"}

        with mock.patch.object(self.guide, "_has_screen", return_value=True), mock.patch.object(cls, "execute", reopens):
            self.assertTrue(self.guide.reopen_ramp_dialog({"guide_feature": "GUÍA NORTE", "switchbacks": "3"}))
        self.assertEqual(reopened, [{"name": "RAMPA NORTE", "gradient": "7,5", "levels": "fondo 430", "guide_feature": "GUÍA NORTE", "switchbacks": "3"}])

    # --- (g) El botón de la guía cierra la ventana; el pie la guarda (T38) --------------------------------------------------------------------

    def test_g_the_guide_button_closes_the_dialog_and_the_footer_saves(self) -> None:
        """UI-16 (spec 032, T38; el diálogo tapaba la vista mientras se dibujaba): «Dibujar la guía en la vista…» es un botón de
        ``template_popup_confirm`` (cierra la ventana al pulsarlo; lanza el dibujo con ``INVOKE_DEFAULT``; sin el de cancelar y sin ser el de Intro), y
        con él la orden dibuja su pie: «Guardar», que ejecuta (``EXEC_DEFAULT``) otra instancia de la misma orden con **todo lo escrito** y
        ``from_dialog``, y «Cancelar». Esa instancia recupera lo que la de la ventana tenía y no es una propiedad. Con la guía ya declarada, ni botón ni
        pie: los de la ventana."""
        for cls in (self.des_pit.GEOBLENDER_OT_des_pit_guide_ramp, self.des_pit.GEOBLENDER_OT_des_save_pit_ramp):
            with self.subTest(orden=cls.bl_idname):
                typed = {"name": "RAMPA SUR", "gradient": "8", "levels": "fondo 420", "deviation": "6", "ramp_type": "guide", "guide_mode": "widen"}
                dialog = operator_self(cls, report=lambda kind, text: None, properties=SimpleNamespace(is_property_set=lambda name: False),
                                       bl_idname=cls.bl_idname, **{**_defaults(cls), **typed})
                cls.draw(dialog, bpy.context)
                confirms = dialog.layout.of_kind("template_popup_confirm")
                self.assertEqual([item.target for item in confirms], [DRAW_GUIDE, cls.bl_idname])
                draw, footer = confirms
                self.assertEqual((draw.operator_context, draw.options["cancel_text"], draw.options["cancel_default"]), ("INVOKE_DEFAULT", "", True))
                self.assertEqual((footer.operator_context, footer.text, footer.options["cancel_text"]), ("EXEC_DEFAULT", "Guardar", "Cancelar"))
                self.assertIs(dialog.layout.items[-1], footer)
                self.assertTrue(footer.properties.from_dialog)
                for name, value in typed.items():
                    self.assertEqual(getattr(footer.properties, name), value, name)
                saving = operator_self(cls, report=lambda kind, text: None, **{**_defaults(cls), **vars(footer.properties)})
                self.assertFalse(saving.provenance_dialog)
                cls._resume(saving)
                self.assertEqual((saving.provenance_dialog, saving._known), (True, {}))
        declared = operator_self(self.des_pit.GEOBLENDER_OT_des_pit_guide_ramp, report=lambda kind, text: None,
                                 properties=SimpleNamespace(is_property_set=lambda name: False), bl_idname=GUIDE_RAMP,
                                 _known={"param:guide": {"PROJECT": "GUÍA · capa"}}, **_defaults(self.des_pit.GEOBLENDER_OT_des_pit_guide_ramp))
        self.des_pit.GEOBLENDER_OT_des_pit_guide_ramp.draw(declared, bpy.context)
        self.assertEqual(declared.layout.of_kind("template_popup_confirm"), [])

    # --- (h) Las instrucciones desde el principio, lanzado desde el diálogo (T39) -------------------------------------------------------------

    def test_h_the_status_text_from_the_start_when_launched_from_the_dialog(self) -> None:
        """RF-032-24, UI-02 (spec 032, T39; segunda pasada del H3): lanzado desde el botón del diálogo, el dibujo recibe el contexto de la ventana
        emergente, **sin** ``workspace`` pero con ``window.workspace``: la barra de estado enseña las instrucciones **al empezar** (antes, solo tras
        el primer clic). Si al cerrarse la ventana se borra el texto, el siguiente evento (mover el ratón) lo vuelve a poner, con el aviso que
        hubiera; el primer evento con el contexto completo, del mismo espacio de trabajo, no cancela el dibujo; Esc quita el texto; conmutar a otro
        espacio de trabajo sigue cancelando."""
        window = SimpleNamespace(workspace=self.workspace, screen=None)
        popup = SimpleNamespace(**{**vars(self.context), "workspace": None, "window": window})
        full = SimpleNamespace(**{**vars(self.context), "window": window})
        for how in ("esc", "switch"):
            with self.subTest(como=how), mock.patch.object(self.guide, "reopen_ramp_dialog", return_value=True):
                del self.status[:]
                drawing = self.operator()
                self.assertEqual(drawing.invoke(popup, None), {"RUNNING_MODAL"})
                self.assertTrue(self.status, "la barra de estado no enseña nada al empezar el dibujo")
                self.assertIn("0 vértices, 0 revueltas", self.status[-1])
                self.assertIn("Clic: añadir un vértice", self.status[-1])
                self.assertIn("Esc: cancelar", self.status[-1])
                self.status.append(None)  # la ventana emergente, al cerrarse, borra el texto de la barra
                self.assertEqual(drawing.modal(full, press("MOUSEMOVE", value="NOTHING")), {"PASS_THROUGH"})
                self.assertTrue(self.guide.DRAWING.active, "el primer evento, del mismo espacio de trabajo, no cancela el dibujo")
                self.assertIn("0 vértices, 0 revueltas", self.status[-1])
                self.assertEqual(drawing.modal(full, press("LEFTMOUSE", at=(CENTER[0] + 60.0, CENTER[1]))), {"RUNNING_MODAL"})  # fuera
                self.assertEqual(drawing.modal(full, press("MOUSEMOVE", value="NOTHING")), {"PASS_THROUGH"})
                self.assertIn("No hay ninguna superficie", self.status[-1], "mover el ratón no borra el aviso")
                self.assertEqual(drawing.modal(full, press("LEFTMOUSE", at=(CENTER[0], CENTER[1]))), {"RUNNING_MODAL"})
                self.assertIn("1 vértices, 0 revueltas", self.status[-1])
                if how == "esc":
                    self.assertEqual(drawing.modal(full, press("ESC")), {"CANCELLED"})
                else:
                    other = SimpleNamespace(name="Layout", status_text_set=self.status.append)
                    switched = SimpleNamespace(**{**vars(full), "workspace": other, "window": SimpleNamespace(workspace=other, screen=None)})
                    self.assertEqual(drawing.modal(switched, press("MOUSEMOVE", value="NOTHING")), {"CANCELLED"})
                self.assertFalse(self.guide.DRAWING.active)
                self.assertIsNone(self.status[-1])


if __name__ == "__main__":
    unittest.main()
