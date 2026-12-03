# SPDX-License-Identifier: GPL-3.0-or-later
"""La rampa de la corta por guía dentro de Blender (spec 032, T23; RNF-032-03 y RNF-032-04; plan 032 §7.3, ``tests/rendimiento/blender``), con la forma de
``perf_pit.py`` de la 018, cuyas piezas usa: el proyecto de escala de las entidades (la rejilla de 1.960 × 1.610 celdas de 1 m, **3,2 M**: más que los
2,3 M de RNF-032-01), el registro de cada llamada del hilo de Blender y los eventos del modal.

Se ejecuta con ``tools/check.py --rendimiento`` (o, a mano, con ``tools/run_blender_tests.py -- --carpeta tests/rendimiento/blender --patron
"perf_pit_guide.py"``). Cada prueba imprime su cifra en una línea «RNF-032-nn: …» con el equipo y la compara con su presupuesto, sin relajarlo.

**Datos** (puros, sin cargar ``import_geoblender``, ``docs/trampas.md`` §4): en el proyecto de escala, un terreno llano a 515 m, la capa de fondos con
el fondo rectangular de 500 × 300 m a 400 m en el centro de la rejilla, el perfil de banco «BANCO GUIA PERF» (10 m, 60°, berma 8 m, ancla 400 m), el
perfil de pista «PISTA PERF» y la rampa por guía de RNF-032-01 (``tests/support/pit_guide_perf.py``: ≈ 1,3 km de eje, 2 revueltas y 3 rellanos) con su
guía en una capa de líneas; todo con las órdenes y operaciones reales, como una persona.

- **RNF-032-04** (:meth:`GuideOrderTest.test_a_every_call`): «Nueva corta…» de 12 bancos con la rampa por guía, la orden real: abrir el diálogo, Intro,
  cada evento del modal de «Calcular» y «Crear» con lo que encadena; cada llamada del hilo de Blender en CPU del proceso, sin la transacción final,
  ≤ 0,2 s en la peor de :data:`RUNS` ejecuciones (con un tic del reloj descontado y el margen del 25 % de RNF-018-06, ``perf_pit.check_budget``).
- **RNF-032-04, Esc** (:meth:`GuideOrderTest.test_b_escape`): Esc cuando la barra dice «Insertando la rampa por guía…»: lo que tarda en volver la llamada
  más larga de ese paso más el evento de Esc, ≤ 2 s; el modal acaba cancelado.
- **RNF-032-03** (:meth:`GuideOrderTest.test_c_preview`): «Vista previa» de «Nueva corta…» con la rampa: activarla antes de calcular (la guía, sus
  revueltas, lo fuera) y rehacerla tras calcular (el eje rotulado, la banda, lo retranqueado, los rellanos y las islas), los pasos del temporizador
  con 5 ms de espera cada uno: ≤ 0,4 s cada una (mediana de 5), cada paso ≤ 0,2 s de CPU.

En ``blender -b`` no corren ni el bucle de eventos ni los temporizadores: la prueba hace de ventana (un evento del temporizador del modal cada vez) y de
temporizador (los pasos de la vista previa); la confirmación de «Calcular» (``_ask_confirmation``) se sustituye.
"""

from __future__ import annotations

import gc
import statistics
import time
from types import SimpleNamespace
from typing import Any
from unittest import mock

import bpy
import numpy as np

from tests.rendimiento.blender import perf_constraints as pc
from tests.rendimiento.blender import perf_design as pd
from tests.rendimiento.blender import perf_pit as pt
from tests.rendimiento.blender import perf_stockpiles as ps
from tests.support import pit_guide_perf as gp
from tests.support import road_scale as scale

CALL_BUDGET_S = pt.CALL_BUDGET_S  # RNF-032-04, como RNF-018-06
CALL_MARGIN = pt.CALL_MARGIN
ESC_BUDGET_S = 2.0  # RNF-032-04
PREVIEW_BUDGET_S = 0.4  # RNF-032-03 (UI-10)
TICK_WAIT_S = pt.TICK_WAIT_S
RUNS = 3
ACTIVATIONS = 5
PIT = pt.PIT
FLOORS = "gis_fea_pit_guia_fondos"
GUIDES = "gis_fea_pit_guia_guias"
PROFILE_NAME = "BANCO GUIA PERF"
PROFILE = "banco_guia_perf"
RAMP_NAME = "RAMPA SUR PERF"
PERSON = "Samuel (IMGA)"
SOURCE = "Valores de las pruebas de rendimiento (spec 032, solo pruebas)"
REASON = "Rendimiento de la rampa por guía"
CASE = gp.Case(scale.COLS, scale.ROWS, (scale.COLS / 2.0 - 250.0, scale.COLS / 2.0 + 250.0), (scale.ROWS / 2.0 - 150.0, scale.ROWS / 2.0 + 150.0),
               gp.RNF.face_deg, gp.RNF.berm_m, gp.RNF.benches, gp.RNF.top_z_m)
"""La corta de RNF-032-01 en el centro de la rejilla de escala (1 m)."""
ESCAPE = SimpleNamespace(type="ESC", value="PRESS")
GUIDE_TEXT = "Insertando la rampa por guía"

report = pd.report
number = pd.number
ms = pd.ms
count = pd.count
MACHINE = pd.MACHINE
_module = pt._module  # noqa: SLF001


def setUpModule() -> None:  # noqa: N802
    pt.setUpModule()


def tearDownModule() -> None:  # noqa: N802
    pt.tearDownModule()


def absolute(points: Any) -> np.ndarray:
    return np.asarray(points, dtype=np.float64).reshape(-1, 2) + np.array([scale.WEST, scale.SOUTH])


def write_data(project: Any) -> dict[str, str]:
    """El terreno, los fondos, la guía, los perfiles y la rampa (véase el módulo): los nombres del terreno, del perfil de pista y de la rampa."""
    terrain = pt.write_terrain(project, "guia", CASE.top_z_m)
    (x0, x1), (y0, y1) = CASE.floor_x, CASE.floor_y
    with mock.patch.object(ps, "LAYERS_TYPE", pt.LAYERS_TYPE):
        ps.write_features(project, FLOORS, "polygon", (((pt.close(absolute(((x0, y0), (x1, y0), (x1, y1), (x0, y1)))),),),), ("Fondo de la guía",),
                          {"cota_m": (gp.FLOOR_Z_M,)})
        ps.write_features(project, GUIDES, "line", (((absolute(gp.guide_points(CASE, gp.RNF_RAMP)),),),), (f"guía {gp.RNF_RAMP.code}",), {})
    assert bpy.ops.geoblender.des_save_bench_profile(name=PROFILE_NAME, kind="ADOPTADO", source=SOURCE, decided_by=PERSON, reason=REASON, scope="PROJECT",
                                                      height=f"{gp.HEIGHT_M:g}", face=f"{CASE.face_deg:g}", berm=f"{CASE.berm_m:g}",
                                                      anchor=f"{gp.FLOOR_Z_M:g}") == {"FINISHED"}
    road_profiles = _module("design.road_profiles")
    road = road_profiles.edit_road_profiles(project, (road_profiles.ProfileEdit(name=gp.ROAD_NAME, values=dict(gp.ROAD_VALUES)),),
                                            road_profiles.ProfileDeclaration(source=SOURCE, decided_by=PERSON, reason=REASON)).created[0]
    ramp_def, pit_rose = _module("design.pit_ramp_def"), _module("design.pit_rose")
    ramp = ramp_def.edit_pit_ramps(project, [ramp_def.RampEdit(name=RAMP_NAME, values=gp.ramp_values(gp.RNF_RAMP, layer=GUIDES, road_code=road))],
                                   pit_rose.Declaration(source=SOURCE, decided_by=PERSON, reason=REASON)).created[0]
    return {"terrain": terrain, "ramp": ramp}


class GuideOrderTest(pt._PitCase):  # noqa: SLF001
    """El proyecto de escala con la corta y la rampa de RNF-032-01, en el orden de sus letras sobre el mismo estado."""

    made: dict[str, str]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        project = _module("bl.scene.project_session").current()
        if not any(name == GUIDES for (name,) in cls.rows_of(project, "SELECT name FROM gb_dataset")):
            cls.made = write_data(project)
        else:
            ((ramp,),) = cls.rows_of(project, f"SELECT code FROM des_pit_ramp WHERE name = '{RAMP_NAME}'")
            cls.made = {"terrain": "gis_dtm_guia", "ramp": str(ramp)}
        pt.refresh(project)
        _module("bl.ops.des_pit").refresh_ramp_choices(project)

    def form(self, label: str) -> dict[str, Any]:
        return pt.pit_form(self.fresh(label), start=self.made["terrain"], layer=FLOORS, profile=PROFILE, ramps={self.made["ramp"]})

    def test_a_every_call(self) -> None:
        """RNF-032-04 (RF-032-25, RF-015-29): «Nueva corta…» de 12 bancos con la rampa por guía de 1,3 km, «Calcular» (Intro y cada evento de su modal) y
        «Crear» con lo que encadena: ninguna llamada sin la transacción final pasa de 0,2 s de CPU (con el margen del 25 % y su aviso)."""
        runs = []
        for turn in range(RUNS):
            runs.append(pt.run_order(self.form("Corta con guía"), "Corta de 12 bancos con la rampa por guía"))
            if turn < RUNS - 1:
                self.drop(self.last_code())
        found = max(runs, key=lambda run: ps.worst(run.calls).budgeted_cpu)
        each = [(ps.worst(ps.parts(run)[0]).budgeted_cpu, ps.worst(ps.parts(run)[1]).budgeted_cpu) for run in runs]
        report(f"RNF-032-04: «Nueva corta…» de {CASE.benches} bancos con la rampa por guía sobre {count(CASE.cells)} celdas de 1 m ({len(runs)} ejecuciones; "
               f"la peor, {count(len(found.calls))} llamadas del hilo de Blender, {count(found.events)} eventos del modal, {number(found.seconds, 1)} s; {MACHINE}): "
               "la peor llamada de «Calcular» de cada ejecución: " + ", ".join(f"{ms(item[0])} ms" for item in each)
               + " y de «Crear» y lo que encadena: " + ", ".join(f"{ms(item[1])} ms" for item in each)
               + f", de CPU, con un tic del reloj ({ms(pt.CLOCK_TICK_S)} ms) descontado al exigirlo; presupuesto {ms(CALL_BUDGET_S)} ms (margen del 25 %: "
               f"{ms(CALL_BUDGET_S * CALL_MARGIN)} ms); la peor: {ps.worst(found.calls).text()}")
        pt.check_budget(self, runs)
        self.drop(self.last_code())

    def test_b_escape(self) -> None:
        """RNF-032-04 (RF-032-25, RF-015-29): Esc cuando la barra dice «Insertando la rampa por guía…»: la llamada más larga de ese paso (Esc llega al
        acabar) más el evento de Esc ≤ 2 s; el modal acaba cancelado y no deja el cálculo abierto."""
        commands, des_ops = _module("bl.ui.commands"), _module("bl.ops.des")
        cls = commands.registered_class(PIT)
        texts: list[str] = []
        original = cls._status_text

        def spy(operator: Any, step: Any) -> str:
            text = original(operator, step)
            texts.append(text)
            return text

        with mock.patch.object(cls, "_status_text", spy), mock.patch.object(des_ops, "_ask_confirmation"):
            self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", in_steps=True, **self.form("Corta de Esc")), {"RUNNING_MODAL"})
            operator = pc.running(cls)
            longest, seen = 0.0, 0
            for _ in range(pc.MAX_EVENTS):
                began = time.perf_counter()
                state = operator.modal(bpy.context, pd.TIMER)
                if texts and GUIDE_TEXT in texts[-1]:
                    longest = max(longest, time.perf_counter() - began)
                    seen += 1
                self.assertEqual(state, {"RUNNING_MODAL"}, "el cálculo acabó antes de llegar a la mitad de la rampa por guía")
                if seen >= 20:  # a mitad del asiento y de la inserción de la rampa
                    break
            began = time.perf_counter()
            state = operator.modal(bpy.context, ESCAPE)
            escape = time.perf_counter() - began
        report(f"RNF-032-04: Esc en «{texts[-1]}» ({MACHINE}): la llamada más larga de las {seen} de ese paso {ms(longest)} ms y el evento de Esc "
               f"{ms(escape)} ms: responde en {ms(longest + escape)} ms; presupuesto {ms(ESC_BUDGET_S)} ms")
        self.assertEqual(state, {"CANCELLED"})
        self.assertIsNone(des_ops.calculation())
        self.assertLessEqual(longest + escape, ESC_BUDGET_S)

    def build(self, entity: Any) -> tuple[float, float, int]:
        """Los pasos del temporizador de la vista previa hasta que está hecha: su tiempo (con :data:`TICK_WAIT_S` de espera por paso), el paso más largo
        en CPU y cuántos."""
        gc.collect()
        started, longest, ticks = time.perf_counter(), 0.0, 0
        for _ in range(5000):
            cpu = time.process_time()
            done = entity.tick() is None
            longest = max(longest, time.process_time() - cpu)
            ticks += 1
            if done:
                break
        return time.perf_counter() - started + TICK_WAIT_S * ticks, longest, ticks

    def test_c_preview(self) -> None:
        """RNF-032-03 (UI-10, RF-032-23): «Vista previa» de «Nueva corta…» con la rampa: activarla antes de calcular (la guía) y rehacerla tras calcular (el
        eje, la banda, lo retranqueado, los rellanos y las islas) ≤ 0,4 s cada una (mediana de 5), con cada paso ≤ 0,2 s de CPU."""
        des_ops, draw_pit = _module("bl.ops.des"), _module("bl.draw.pit")
        entity = des_ops._entity_preview()  # noqa: SLF001
        self.addCleanup(entity.disable)
        form = self.form("Corta de la vista previa")
        before, steps_before = [], []
        for _ in range(ACTIVATIONS):
            entity.disable()
            began = time.perf_counter()
            self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", preview=True, **form), {"FINISHED"})
            order = time.perf_counter() - began
            wall, longest, _ticks = self.build(entity)
            before.append(order + wall)
            steps_before.append(longest)
        keys = [batch.key for batch in entity.built().lines.batches]
        self.assertIn(draw_pit.GUIDE, keys)
        with mock.patch.object(des_ops, "_ask_confirmation"):
            self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", in_steps=False, **form), {"FINISHED"})
        self.assertIsNotNone(des_ops.calculation())
        after, steps_after = [], []
        for _ in range(ACTIVATIONS):
            entity.rebuild()
            wall, longest, ticks = self.build(entity)
            after.append(wall)
            steps_after.append(longest)
        keys = [batch.key for batch in entity.built().lines.batches]
        for key in (draw_pit.GUIDE_AXIS, draw_pit.GUIDE_BAND, draw_pit.GUIDE_SETBACK, draw_pit.GUIDE_ISLAND, draw_pit.GUIDE_LANDING):
            self.assertIn(key, keys)
        des_ops.discard_calculation()
        report(f"RNF-032-03: la vista previa de la corta de {CASE.benches} bancos con la rampa por guía ({MACHINE}; los pasos del temporizador con "
               f"{ms(TICK_WAIT_S)} ms de espera cada uno): activarla antes de calcular (la guía) mediana de {ACTIVATIONS} {number(statistics.median(before))} s "
               f"(la peor {number(max(before))} s; el paso más largo {ms(max(steps_before))} ms de CPU); rehacerla tras calcular (el eje, la banda, lo "
               f"retranqueado, los rellanos y las islas; {ticks} pasos) mediana {number(statistics.median(after))} s (la peor {number(max(after))} s; el paso más "
               f"largo {ms(max(steps_after))} ms de CPU); presupuesto {number(PREVIEW_BUDGET_S, 1)} s y {ms(CALL_BUDGET_S)} ms por paso")
        self.assertLessEqual(statistics.median(before), PREVIEW_BUDGET_S)
        self.assertLessEqual(statistics.median(after), PREVIEW_BUDGET_S)
        self.assertLessEqual(max(steps_before + steps_after) - pt.CLOCK_TICK_S, CALL_BUDGET_S * CALL_MARGIN)
