# SPDX-License-Identifier: GPL-3.0-or-later
"""La herramienta de perfil dentro de Blender (spec 028, T10; RNF-028-02; plan 028 §7.3, ``tests/rendimiento/blender``).

Se ejecuta con ``tools/check.py --rendimiento`` (o, a mano, con ``tools/run_blender_tests.py -- --carpeta tests/rendimiento/blender
--patron "perf_profile_tool.py"``). La cifra sale por ``stderr`` en una línea «RNF-028-02: …» con el equipo y se compara con su
presupuesto, sin relajarlo.

**Datos** (inventados): un proyecto propio de 1.700 × 1.700 celdas de 1 m (2,89 M por superficie) con **tres superficies** —un terreno
ondulado, un plano y otro plano con un bloque sin dato que corta la traza— escritas como las deja la 006, y una traza de **1 km** (dos
tramos, 600 m al este y 400 m al norte).

**RNF-028-02** (:meth:`ProfileToolSpeedTest.test_each_update_of_the_elevation`): cada actualización del alzado ≤ 0,2 s (UI-10), **el
máximo de 50**, medida en pared (``time.perf_counter``) desde el evento del modal hasta el alzado construido y entregado para pintar:

- **la traza** (50 actualizaciones): los tres clics que la dibujan —con la primera lectura de las tres ventanas y la de la ventana mayor,
  sin caché previa— y, con ella ya de 1 km, clics junto a su final y Retroceso alternos (≈ 1 km cada vez): cada evento muestrea las tres
  superficies en proceso (P-1) con la caché por ventana (P-2) y el redibujo siguiente reconstruye el alzado (``bl.draw.profile.build``);
- **el cursor** (50 actualizaciones, RF-028-11): el ratón por 50 puntos del alzado: cada evento pasa del píxel a la abscisa, X, Y y las
  cotas y el redibujo siguiente pinta el alzado guardado con el cursor encima.

En ``blender -b`` no hay regiones ni GPU: como en ``tests/blender/test_gis_profile_tool.py``, se sustituyen el rayo de la vista, la
disposición y su segunda área, el punto del ratón en ella y ``bl.draw.dh_overlay.paint`` (lo que pinta la GPU, que no es de Geoblender);
el texto se mide con ``blf`` de verdad.
"""

from __future__ import annotations

import gc
import platform
import statistics
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar
from unittest import mock

import bpy
import numpy as np

from tests.blender.test_gis_profile_tool import FakeRows, _module, press, write_grid
from tests.blender.test_ui_dialogs import _defaults
from tests.support import blender_ext
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import operator_self
from tests.support.trees import remove_tree

UPDATE_BUDGET_S = 0.2  # RNF-028-02 (UI-10): cada actualización del alzado, el máximo de 50
UPDATES = 50
CENTER = (612000.0, 4251000.0)
HALF_M, STEP_M = 850.0, 1.0
"""La ventana del proyecto: 1.700 × 1.700 celdas de 1 m alrededor de :data:`CENTER` (inventado)."""
TRACE = ((-500.0, -200.0), (100.0, -200.0), (100.0, 200.0))
"""La traza de 1 km, relativa al centro: 600 m al este y 400 m al norte."""
REGION = (960, 540)
"""La región del alzado: la segunda área de «Diseño y perfil» con la ventana a 1920 px."""
MACHINE = (f"{platform.processor() or platform.machine()}; Blender {bpy.app.version_string} sin interfaz, Python {platform.python_version()}, "
           f"numpy {np.__version__}")


def report(text: str) -> None:
    """Una línea de cifra (``tools/check.py`` recoge las que empiezan por «RNF-NNN-nn: »)."""
    print(text, file=sys.stderr, flush=True)


def count(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def ms(value: float) -> str:
    return f"{value * 1000.0:.1f}".replace(".", ",")


def terrain(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    return 640.0 + 0.04 * (x - CENTER[0]) + 12.0 * np.sin((y - CENTER[1]) / 90.0)


def floor(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    return 590.0 + 0.01 * (x - CENTER[0]) - 0.02 * (y - CENTER[1])


def design(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    values = 575.0 + 0.03 * (y - CENTER[1])
    values[(x >= CENTER[0] - 150.0) & (x < CENTER[0] - 50.0)] = np.nan
    return values


class ProfileToolSpeedTest(unittest.TestCase):
    """RNF-028-02 con el proyecto de 3 superficies de 2,89 M celdas (véase el módulo)."""

    project: ClassVar[Any]
    origin: ClassVar[np.ndarray]
    surfaces: ClassVar[tuple[str, ...]]

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        folder = Path(tempfile.mkdtemp(prefix="gb-p10-"))
        cls.addClassCleanup(remove_tree, folder)
        (folder / "proyectos").mkdir()
        cls.ps = _module("bl.scene.project_session")
        session = _module("bl.ops.core_provenance")
        cls.tool = _module("bl.ops.gis_profile")
        cls.drawn = _module("bl.draw.profile")
        core_project = _module("core.project")
        window = (CENTER[0] - HALF_M, CENTER[1] - HALF_M, CENTER[0] + HALF_M, CENTER[1] + HALF_M)
        settings = core_project.ProjectSettings(**settings_values(window=window, grid_step_m=STEP_M))
        cls.project = core_project.create_project(folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        grid = _module("gis.grid").project_grid(cls.project.record.window, STEP_M)
        x, y = grid.centers()
        x, y = np.broadcast_to(x, (grid.nrows, grid.ncols)), np.broadcast_to(y, (grid.nrows, grid.ncols))
        cls.cells = grid.nrows * grid.ncols
        cls.surfaces = tuple(write_grid(cls.project, name, function(x, y))
                             for name, function in (("terreno rend", terrain), ("suelo rend", floor), ("diseño rend", design)))
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if session.check_tick() is None:
                break
        georef = _module("bl.scene.georef").project_georeference()
        cls.origin = np.array(georef.origin, dtype=np.float64)

    def setUp(self) -> None:
        self.workspace = SimpleNamespace(name="Geoblender · Diseño y perfil", status_text_set=lambda text: None)
        self.context = SimpleNamespace(scene=bpy.context.scene, evaluated_depsgraph_get=bpy.context.evaluated_depsgraph_get,
                                       workspace=self.workspace, window=None, window_manager=SimpleNamespace(modal_handler_add=lambda op: None))
        self.region = SimpleNamespace(type="WINDOW", x=0, y=0, width=REGION[0], height=REGION[1])
        self.area = SimpleNamespace(as_pointer=lambda: 70707, tag_redraw=lambda: None, type="VIEW_3D", regions=(self.region,))
        self.pixel: tuple[float, float] | None = None
        patches = (
            mock.patch.object(self.tool, "view_ray", side_effect=self.ray),
            mock.patch.object(self.tool, "pick_tolerance_m", return_value=5.0),
            mock.patch.object(self.tool, "open_layout", return_value=(self.workspace.name, None)),
            mock.patch.object(self.tool, "elevation_area", return_value=self.area),
            mock.patch.object(self.tool, "restore_layout"),
            mock.patch.object(self.tool, "elevation_point", side_effect=lambda context, event, area: self.pixel),
            mock.patch.object(_module("bl.draw.dh_overlay"), "paint"),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.tool.close_all)

    def ray(self, _context: Any, event: Any, _skip: int = 0) -> Any:
        x, y = (np.asarray(event.at, dtype=np.float64) + np.asarray(CENTER) - self.origin[:2]).tolist()
        return (x, y, 3000.0 - self.origin[2]), (0.0, 0.0, -1.0)

    def start(self) -> Any:
        cls = self.tool.GEOBLENDER_OT_gis_draw_profile
        tool = operator_self(cls, report=lambda kind, text: None, bl_idname=cls.bl_idname, **_defaults(cls))
        tool.surfaces = FakeRows()
        context = SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(
            modal_handler_add=lambda op: None, invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})})
        self.assertEqual(tool.invoke(context, None), {"RUNNING_MODAL"})
        # Sin versión activa y con tres rejillas del proyecto, el terreno no se distingue y ninguna sale marcada (T33): se marcan las tres.
        for row in tool.surfaces:
            row.use = True
        self.assertEqual(tool.execute(self.context), {"RUNNING_MODAL"})
        return tool

    def update(self, tool: Any, event: Any) -> float:
        """Lo que tarda una actualización: el evento del modal y el redibujo siguiente del alzado (sin la GPU)."""
        start = time.perf_counter()
        tool.modal(self.context, event)
        self.drawn.paint_region(self.area, self.region, scale=1.0)
        return time.perf_counter() - start

    def test_each_update_of_the_elevation(self) -> None:
        """RNF-028-02 (UI-10): con 3 superficies y una traza de 1 km, cada actualización del alzado —la de la traza, con la primera lectura
        de las ventanas incluida, y la del cursor— tarda ≤ 0,2 s (el máximo de 50 de cada una)."""
        self.assertEqual(len(self.tool.CACHE), 0)
        tool = self.start()
        gc.collect()
        trace_times = [self.update(tool, press("LEFTMOUSE", at=at)) for at in TRACE]
        profile = self.drawn.shown()
        self.assertIsNotNone(profile)
        self.assertEqual(len(profile.names), 3)
        self.assertAlmostEqual(float(profile.stations.s[-1]), 1000.0, delta=1e-9)
        stations = len(profile.stations)
        end = TRACE[-1]
        turn = 0
        while len(trace_times) < UPDATES:
            if len(tool._points) == len(TRACE):
                turn += 1
                at = (end[0] - 2.0 - turn % 7, end[1] - 1.0 - turn % 3)  # junto al final, dentro de la ventana ya leída
                trace_times.append(self.update(tool, press("LEFTMOUSE", at=at)))
            else:
                trace_times.append(self.update(tool, press("BACK_SPACE")))
            self.assertGreaterEqual(float(self.drawn.shown().stations.s[-1]), 1000.0 - 1e-9)
        built = self.drawn.paint_region(self.area, self.region, scale=1.0)
        left, bottom, right, top = built.plot
        cursor_times = []
        for index in range(UPDATES):
            self.pixel = (left + (right - left) * (index + 0.5) / UPDATES, (bottom + top) / 2.0)
            cursor_times.append(self.update(tool, press("MOUSEMOVE", value="NOTHING")))
            self.assertIsNotNone(self.drawn.cursor())
        self.assertIs(self.drawn.paint_region(self.area, self.region, scale=1.0), built)
        windows = sum(raster.grid.nrows * raster.grid.ncols for raster in self.tool.CACHE.entries())
        worst: Callable[[list[float]], float] = max
        report(f"RNF-028-02: perfil interactivo con 3 superficies de {count(self.cells)} celdas de 1 m y una traza de 1 km ({count(stations)} "
               f"estaciones; las ventanas leídas, {count(windows)} celdas en total; {MACHINE}): "
               + f"la traza, {UPDATES} actualizaciones, máximo {ms(worst(trace_times))} ms (los tres primeros clics, con la lectura de las ventanas: "
               + ", ".join(f"{ms(value)} ms" for value in trace_times[:3])
               + f"; mediana {ms(statistics.median(trace_times))} ms); el cursor, {UPDATES} actualizaciones, máximo "
               + f"{ms(worst(cursor_times))} ms (mediana {ms(statistics.median(cursor_times))} ms); presupuesto {ms(UPDATE_BUDGET_S)} ms")
        self.assertLessEqual(worst(trace_times), UPDATE_BUDGET_S)
        self.assertLessEqual(worst(cursor_times), UPDATE_BUDGET_S)


if __name__ == "__main__":
    unittest.main()
