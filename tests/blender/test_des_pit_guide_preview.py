# SPDX-License-Identifier: GPL-3.0-or-later
"""La vista previa de una rampa por guía en la Vista 3D (spec 032, T15; HU-032-1; RF-032-23, RF-015-26; plan 032 §5.5; UI-12, UI-16, UI-17,
UI-31; principio 8).

Es la de la corta (``bl.draw.entity`` con ``EntityPlan(pit=…)``; los lotes los arma ``bl.draw.pit``): un manejador de dibujo **sin objetos ni
escritura**, que se prueba en sus lotes (sin ``gpu``: ``docs/trampas.md`` §3), sus nombres y su leyenda, con una ``design.preview.PitPreview``
sintética que entra por ``pit_preview_steps``.

- RF-032-23 (a): **antes de calcular**, la guía discontinua, el rombo de la revuelta en su vértice y lo que cae fuera de los límites en trazo
  grueso con su cruz; el arranque y la tope rotulados; cada pieza con su fila de la leyenda, que dice su forma (UI-31).
- RF-032-23 (b): **tras calcular**, lo retranqueado sombreado y el terraplén con trama en cruz a su cota, la banda, la guía, el eje, el rellano
  y la isla de la revuelta; la rasante rotulada cada 50 m **a su cota**; en los dos idiomas.
- RF-032-23, RF-015-26, UI-16, UI-17 (c): activarla la construye por pasos y **se quita** al cancelar, al cambiar de proyecto y al conmutar a la
  interfaz de Blender (ida y vuelta); no crea ningún objeto.
- Principio 8 (z): desactivar Geoblender con ella activa no deja nada.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import unittest
from collections.abc import Generator
from contextlib import ExitStack
from types import SimpleNamespace
from typing import Any
from unittest import mock

import bpy
import numpy as np

from tests.support import blender_ext
from tests.support.blender_ext import module_name

WEST, SOUTH, GROUND_M = 700_000, 4_400_000, 100
ORIGIN = SimpleNamespace(x0=WEST, y0=SOUTH, z0=GROUND_M)
VERSION = SimpleNamespace(uid="uid-v01", code="V01")
MAX_PUMPS = 2_000


def _module(name: str) -> Any:
    return importlib.import_module(f"{module_name()}.{name}")


def _no_ground(*_args: Any, **_kwargs: Any) -> Generator[None, None, None]:
    return None
    yield  # noqa: B901 - lo hace un generador


class PitGuidePreviewTest(unittest.TestCase):
    """La extensión habilitada una vez; la vista previa se prueba con datos de ``design`` hechos a mano y los pasos de su preparación sustituidos."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        for name, module in (("entity", "bl.draw.entity"), ("pit", "bl.draw.pit"), ("constraints", "bl.draw.constraints"), ("dpreview", "design.preview"),
                             ("gpreview", "design.pit_guide_preview"), ("switcher", "bl.ui.switcher"), ("ps", "bl.scene.project_session"),
                             ("scene_versions", "bl.scene.versions"), ("i18n", "core.i18n"), ("access", "gis.masks.access"), ("model", "core.project.model")):
            setattr(cls, name, _module(module))
        cls.addClassCleanup(cls.entity.disable)

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def tearDown(self) -> None:
        if self.entity.enabled():
            self.entity.disable()

    # --- Datos --------------------------------------------------------------------------------

    def absolute(self, points: Any) -> np.ndarray:
        return np.asarray(points, dtype=np.float64).reshape(-1, 2) + [WEST, SOUTH]

    def guide(self) -> np.ndarray:
        return self.absolute([(100.0, 100.0), (160.0, 100.0), (160.0, 160.0)])

    def before(self) -> Any:
        dp = self.dpreview
        guide = self.guide()
        marks = (dp.GuideMark("start", *guide[0], level_m=401.0), dp.GuideMark("end", *guide[-1], level_m=405.0), dp.GuideMark("switchback", *guide[1], number=2))
        outside = np.array([[guide[1], guide[1] + [0.0, 10.0]]])
        ramp = dp.PitGuideRamp("RG-1", "Rampa", "widen", guide, (1, 2, 3), marks, outside, 10.0)
        return dp.PitPreview("Corta 1", "PIT-001", "V01", self.access.MaskState.CURRENT, mode="up", start_surface="terreno", cell_m=2.0, guides=(ramp,),
                             notices=(dp.Notice("des.preview_pit_guide_before", {"ramp": "Rampa", "vertices": 3, "length": 120.0, "top": 405.0, "gradient": 10.0}),
                                      dp.Notice("des.preview_pit_guide_outside", {"ramp": "Rampa", "length": 10.0})))

    def after(self) -> Any:
        dp = self.dpreview
        guide = self.guide()
        axis = np.column_stack([guide, [400.0, 406.0, 412.0]])
        ring = np.column_stack([self.absolute([(98.0, 98.0), (162.0, 98.0), (162.0, 162.0), (98.0, 162.0), (98.0, 98.0)]), np.full(5, 406.0)])
        landing = np.column_stack([self.absolute([(120.0, 100.0), (150.0, 100.0)]), np.full(2, 402.0)])
        island = self.gpreview.circle((WEST + 150.0, SOUTH + 110.0), 6.0, 406.0)
        setback = dp.GuideCells(WEST + 170.0, SOUTH + 120.0, 2.0, 2.0, np.array([[True, True]]), np.array([[395.0, 396.0]]))
        fill = dp.GuideCells(WEST + 120.0, SOUTH + 102.0, 2.0, 2.0, np.array([[True]]), np.array([[403.0]]))
        marks = (dp.GuideMark("start", *axis[0], level_m=400.0), dp.GuideMark("end", *axis[-1], level_m=412.0),
                 dp.GuideMark("station", WEST + 150.0, SOUTH + 100.0, 405.0, station_m=50.0, level_m=405.0),
                 dp.GuideMark("landing", WEST + 120.0, SOUTH + 100.0, 402.0, station_m=20.0, level_m=402.0, number=1, length_m=30.0),
                 dp.GuideMark("switchback", WEST + 150.0, SOUTH + 110.0, 406.0, number=2, radius_m=14.0))
        ramp = dp.PitGuideRamp("RG-1", "Rampa", "widen", guide, (1, 2, 3), marks, np.empty((0, 2, 2)), 0.0, calculated=True, axis=axis, band=(ring,),
                               landings=(landing,), islands=(island,), setback=setback, fill=fill, length_m=120.0, gradient_mean_pct=10.0, setback_m=3.5,
                               cut_m3=1200.0, fill_m3=8.0)
        return dp.PitPreview("Corta 1", "PIT-001", "V01", self.access.MaskState.CURRENT, mode="up", start_surface="terreno", cell_m=2.0, calculated=True, guides=(ramp,),
                             notices=(dp.Notice("des.preview_pit_guide_calculated", {"ramp": "Rampa", "length": 120.0, "start_level": 400.0, "end_level": 412.0,
                                                                                      "gradient": 10.0, "setback": 3.5, "cut": 1200.0, "fill": 8.0}),))

    def request(self, *, language: str = "es") -> Any:
        plan = self.entity.EntityPlan(pit=self.dpreview.PitAsk(request=object()))
        return self.entity.Request(SimpleNamespace(origin=ORIGIN), VERSION.uid, VERSION.code, plan, language, ("sello",))

    def steps_of(self, found: Any) -> Any:
        def steps(_project: Any, _ask: Any, _uid: str, *, budget_s: float = 0.0) -> Any:
            return iter([self.model.Progress("preview_pit", 1, 1, "lista", result=found)])
        return steps

    def build(self, found: Any, **options: Any) -> Any:
        with mock.patch.object(self.dpreview, "pit_preview_steps", side_effect=self.steps_of(found)), mock.patch.object(self.constraints, "ground_steps", side_effect=_no_ground):
            work = self.entity.build_steps(self.request(**options))
            while True:
                try:
                    next(work)
                except StopIteration as done:
                    return done.value

    @staticmethod
    def batch(built: Any, key: str) -> Any:
        return next((batch for batch in built.lines.batches if batch.key == key), None)

    def world(self, batch: Any) -> np.ndarray:
        return batch.positions.astype(np.float64) + [ORIGIN.x0, ORIGIN.y0, ORIGIN.z0]

    # --- (a) antes de calcular ------------------------------------------------------------------

    def test_a_before_calculating_the_dashed_guide_its_switchback_and_what_falls_outside(self) -> None:
        """RF-032-23, UI-31: antes de calcular, la guía **discontinua** (los trazos de ``dashes``, sobre la superficie), el rombo de la revuelta
        (4 lados) y lo de fuera en trazo grueso con su cruz (1 + 2); el arranque, la tope, la revuelta y lo de fuera, rotulados; una fila de la
        leyenda por pieza, con su forma; el resumen, con lo de fuera en alerta."""
        pit = self.pit
        built = self.build(self.before())
        keys = [batch.key for batch in built.lines.batches]
        self.assertEqual(keys, [pit.GUIDE, pit.GUIDE_SWITCHBACK, pit.GUIDE_OUTSIDE])
        dashes = self.gpreview.dashes(self.guide(), self.gpreview.dash_m(2.0))
        self.assertEqual([self.batch(built, key).segments for key in keys], [len(dashes), 4, 3])
        self.assertGreater(len(dashes), 10)
        self.assertGreater(self.batch(built, pit.GUIDE_OUTSIDE).width_px, self.batch(built, pit.GUIDE).width_px)
        np.testing.assert_allclose(self.world(self.batch(built, pit.GUIDE))[:, 2], GROUND_M, atol=1e-6)  # sin superficie: a la cota del GeoOrigen
        names = [label.text for label in built.lines.labels]
        for text in ("Arranque de «Rampa»: 401,00 m", "Llegada de «Rampa»: 405,00 m", "Revuelta de «Rampa» en el vértice 2", "«Rampa»: 10,0 m de la guía fuera de los límites"):
            self.assertIn(text, names)
        legend = [row.text for row in built.lines.legend]
        self.assertIn("Guía de una rampa por guía (discontinua)", legend)
        self.assertIn("Revuelta en un vértice de la guía (rombo)", legend)
        self.assertIn("Guía fuera del corte admitido, sobre un intocable o en una zona sin rampa (trazo grueso, con cruz)", legend)
        self.assertEqual([alert for _text, alert in built.summary], [False, True])
        self.assertTrue(all("des." not in text for text in names + legend))

    # --- (b) tras calcular ------------------------------------------------------------------------

    def test_b_after_calculating_the_axis_the_band_the_landing_the_island_the_setback_and_the_fill(self) -> None:
        """RF-032-23, UI-31: tras calcular, en su orden de dibujo, lo retranqueado sombreado (una raya por celda), el terraplén en cruz (2), la
        banda (4 lados), la guía discontinua, el eje (2 tramos), el rellano (1, grueso) y la isla (48 lados), **a su cota**; la rasante rotulada a
        la suya; el resumen y la leyenda en español y en inglés."""
        pit = self.pit
        built = self.build(self.after())
        keys = [batch.key for batch in built.lines.batches]
        self.assertEqual(keys, [pit.GUIDE_SETBACK, pit.GUIDE_FILL, pit.GUIDE_BAND, pit.GUIDE, pit.GUIDE_AXIS, pit.GUIDE_LANDING, pit.GUIDE_ISLAND])
        counts = {key: self.batch(built, key).segments for key in keys}
        self.assertEqual({key: counts[key] for key in (pit.GUIDE_SETBACK, pit.GUIDE_FILL, pit.GUIDE_BAND, pit.GUIDE_AXIS, pit.GUIDE_LANDING, pit.GUIDE_ISLAND)},
                         {pit.GUIDE_SETBACK: 2, pit.GUIDE_FILL: 2, pit.GUIDE_BAND: 4, pit.GUIDE_AXIS: 2, pit.GUIDE_LANDING: 1, pit.GUIDE_ISLAND: 48})
        np.testing.assert_allclose(sorted(set(np.round(self.world(self.batch(built, pit.GUIDE_SETBACK))[:, 2], 4))), [395.0, 396.0], atol=1e-4)
        np.testing.assert_allclose(self.world(self.batch(built, pit.GUIDE_LANDING))[:, 2], 402.0, atol=1e-4)
        np.testing.assert_allclose(self.world(self.batch(built, pit.GUIDE_AXIS))[[0, -1], 2], [400.0, 412.0], atol=1e-4)
        labels = {label.text: label for label in built.lines.labels}
        station = labels["50 m: cota 405,00 m"]
        self.assertAlmostEqual(station.xyz[2] + GROUND_M, 405.0, delta=1e-6)
        for text in ("Arranque de «Rampa»: 400,00 m", "Llegada de «Rampa»: 412,00 m", "Rellano 1: 402,00 m · 30,0 m", "Revuelta en el vértice 2: radio de eje 14,0 m",
                     "Retranqueo de la coronación hasta 3,5 m", "Rampa por guía «Rampa»: 120,0 m · 10,0 % de media"):
            self.assertIn(text, labels)
        legend = [row.text for row in built.lines.legend]
        for text in ("Eje de una rampa por guía, con su rasante cada 50 m", "Banda de una rampa por guía, a su cota", "Rellanos de una rampa por guía (trazo grueso)",
                     "Isla de una revuelta (círculo)", "Retranqueado: desmonte de más fuera de la banda (sombreado)", "Rampa por guía en terraplén (trama en cruz)"):
            self.assertIn(text, legend)
        self.assertTrue(built.summary[0][0].startswith("Rampa por guía «Rampa»: eje de 120,0 m de la cota 400,00 m a la 412,00 m"))
        self.i18n.set_language("en")
        english = self.build(self.after(), language="en")
        self.assertIn("Guided ramp in fill (cross hatching)", [row.text for row in english.lines.legend])
        self.assertIn("50 m: level 405.00 m", [label.text for label in english.lines.labels])
        self.assertTrue(english.summary[0][0].startswith("Guided ramp «Rampa»: axis of 120.0 m"))

    # --- (c) activar y quitar ----------------------------------------------------------------------

    def pump(self) -> Any:
        for _ in range(MAX_PUMPS):
            if self.entity.tick() is None:
                return self.entity.built()
        self.fail("la construcción no acaba")

    def patched(self, found: Any) -> ExitStack:
        stack = ExitStack()
        stack.enter_context(mock.patch.object(self.ps, "current", return_value=SimpleNamespace(origin=ORIGIN)))
        stack.enter_context(mock.patch.object(self.scene_versions, "active", return_value=VERSION))
        stack.enter_context(mock.patch.object(self.entity, "stamp", return_value=("sello",)))
        stack.enter_context(mock.patch.object(self.dpreview, "pit_preview_steps", side_effect=self.steps_of(found)))
        stack.enter_context(mock.patch.object(self.constraints, "ground_steps", side_effect=_no_ground))
        return stack

    def test_c_it_is_drawn_and_removed_on_cancel_on_project_change_and_on_switching(self) -> None:
        """RF-032-23, RF-015-26, UI-16, UI-17: activarla la construye por pasos con las piezas de la rampa por guía; **se quita** al cancelar (su
        control), al cambiar de proyecto y al conmutar a la interfaz de Blender, y volver no la pone sola; no crea ningún objeto ni deja
        manejadores ni temporizadores."""
        entity, switcher, pit = self.entity, self.switcher, self.pit
        before_fingerprint = blender_ext.state_fingerprint()
        scene = (len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.curves), len(bpy.data.collections))
        for found in (self.before(), self.after()):
            with self.subTest(calculated=found.calculated), self.patched(found):
                entity.enable(entity.EntityPlan(pit=self.dpreview.PitAsk(request=object())))
                self.assertTrue(entity.enabled() and entity.drawing())
                built = self.pump()
                self.assertIn(pit.GUIDE, [batch.key for batch in built.lines.batches])
                entity.disable()  # cancelar
                self.assertFalse(entity.enabled() or entity.drawing() or entity.building())
                self.assertIsNone(entity.built())
                entity.enable(entity.EntityPlan(pit=self.dpreview.PitAsk(request=object())))  # conmutar a la interfaz de Blender: ida y vuelta
                self.pump()
                window = bpy.context.window_manager.windows[0]
                self.addCleanup(switcher.forget)
                with mock.patch.object(switcher, "_marked", return_value={window.workspace.name}):
                    self.assertTrue(switcher.toggle(window, "BLENDER").workspace)
                self.assertFalse(entity.enabled() or entity.drawing() or entity.building())
                other_space = next(space.name for space in bpy.data.workspaces if space.name != window.workspace.name)
                with mock.patch.object(switcher, "_marked", return_value={other_space}):
                    self.assertEqual(switcher.toggle(window, "GEOBLENDER").workspace, other_space)
                self.assertFalse(entity.enabled(), "volver no la pone sola")
                entity.enable(entity.EntityPlan(pit=self.dpreview.PitAsk(request=object())))  # cerrar el proyecto
                self.pump()
                entity.on_project_changed(None)
                self.assertFalse(entity.enabled() or entity.drawing())
        diff = blender_ext.fingerprint_diff(before_fingerprint, blender_ext.state_fingerprint())
        mine = [line for line in diff if line.startswith(("draw_handlers", "handlers", "timers")) and "switcher" not in line]
        self.assertEqual(mine, [], diff)
        self.assertEqual((len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.curves), len(bpy.data.collections)), scene, "no crea nada en la escena")

    def test_z_disabling_geoblender_with_it_on_leaves_nothing(self) -> None:
        """Principio 8: con la vista previa de una rampa por guía activa, desactivar Geoblender quita los manejadores, los ganchos, el
        temporizador y los lotes."""
        entity = self.entity
        with self.patched(self.after()):
            entity.enable(entity.EntityPlan(pit=self.dpreview.PitAsk(request=object())))
            self.assertTrue(entity.drawing())
            blender_ext.release()
        self.assertFalse(entity.enabled() or entity.drawing() or entity.building())
        self.assertIsNone(entity.built())
        self.assertEqual(blender_ext.fingerprint_diff(blender_ext.session_baseline(), blender_ext.state_fingerprint()), [])


if __name__ == "__main__":
    unittest.main()
