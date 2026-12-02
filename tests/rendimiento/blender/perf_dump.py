# SPDX-License-Identifier: GPL-3.0-or-later
"""Los destinos del estéril dentro de Blender (spec 031, T33; RNF-031-05 y RNF-031-01 con el proyecto en ``Z:``; plan 031 §7.3 y el riesgo R4 de la 012, ``tests/rendimiento/blender``), con la forma de
``perf_stockpiles.py`` de la 016 (cuyas piezas usa: el proyecto de escala de las entidades, el registro de cada llamada del hilo de Blender y los eventos del modal) y de ``perf_quarry.py`` (la clase de
la red).

Se ejecuta con ``tools/check.py --rendimiento`` (o, a mano, con ``tools/run_blender_tests.py -- --carpeta tests/rendimiento/blender --patron "perf_dump.py"``). Cada prueba imprime su cifra en una línea
«RNF-031-nn: …» con el equipo y el espacio libre del disco, y la compara con su presupuesto, sin relajarlo.

**Datos** (los puros de ``tests/support/dump_data.py`` y ``design_data.py``, que no versionan ninguno; en Blender nunca se importa una ayuda que cargue ``import_geoblender``, ``docs/trampas.md`` §4): el
proyecto de escala de ``perf_entities.py`` (EPSG:25830 + EPSG:5782, V01 y V02, la rejilla de 3,2 M celdas de 1 m, el límite legal y el perímetro, los 20 sectores, los diez perfiles de
banco, el terreno de la 013 como superficie de partida y las máscaras de V01 al día) con **una capa de perímetros** con el destino de 50 ha (800 × 625 m) y **diez zonas «sin relleno»** de la 012
declaradas dentro de él (restricciones y máscaras recompiladas). Todo con la extensión habilitada, como una persona.

- **RNF-031-05** (:class:`CallsTest`, en el orden de sus letras sobre el mismo estado): las órdenes de la 031, las reales, como desde la interfaz: Intro (``execute`` por ``bpy.ops``, en pasos), cada
  evento del temporizador de su modal hasta que termina (con el tic de los indicadores de la procedencia cuando le toca) y «Crear» (la misma orden con ``confirm``, por pasos, con lo que encadena:
  la capa de entidades). Cada llamada del hilo de Blender se mide: lo que hace Geoblender en ella, **sin la transacción final** (``DesignWriter.commit``: una transacción que no se trocea; el R4 de
  la 012), ≤ 0,2 s **en la peor de las** :data:`RUNS` **ejecuciones** y en CPU del proceso con un tic del reloj descontado (como la T49 de la 016); la pared se anota con un aviso. (a) «Escombrera por
  tongadas…» con el destino de 50 ha, 20 tongadas y diez zonas, «a su capacidad»; (b) la misma «cerrada a un volumen» del 55 % de su capacidad.
- **RNF-031-05, Esc** (:meth:`CallsTest.test_c_esc`): Esc a mitad de «Calcular» de la orden (a mitad de sus eventos) y a mitad de «Crear» (con sus temporales ya escritos): la llamada más larga más lo
  que tarda Esc ≤ 2 s y nada a medias en el proyecto (ni operación «en curso», ni dato, ni cifra, ni fichero, ni temporal).
- **RNF-031-01**, de «Calcular» a «Crear» (con los 50 ms del temporizador del modal de cada evento) ≤ 30 s en disco local (:meth:`CallsTest.test_a_the_dump_of_50_ha_with_ten_zones`).
- **En la red** (:class:`NetworkTest`; recurso «red» de ``tests.support.network``: con ``GEOBLENDER_NET_TEST_DIR``, a mano; sin ella, se omite): lo de arriba con el proyecto en una subcarpeta temporal
  propia de la carpeta de pruebas de ``Z:`` (borrada al terminar) y los datos de usuario en disco local: **RNF-031-01 ≤ 60 s**, cada llamada ≤ 0,2 s de CPU (las esperas de la red de cada llamada, medidas con
  ``tests.support.netwaits``, se anotan aparte, sin presupuesto, como RNF-014-02) y Esc ≤ 2 s. **Ojo**: en el PC de referencia la variable está definida en el usuario y este módulo, lanzado tal cual,
  también corre la de la red (``docs/trampas.md`` §7); para medir solo en local, sin ella: ``env -u GEOBLENDER_NET_TEST_DIR …`` (Git Bash) o ``Remove-Item Env:GEOBLENDER_NET_TEST_DIR`` (PowerShell).

En ``blender -b`` no corren ni el bucle de eventos ni los temporizadores: la prueba hace de ventana (un evento del temporizador del modal cada vez) y de temporizador (las colas de pasos); la
confirmación de «Calcular» (``_ask_confirmation``, que relanza la orden con un temporizador) se sustituye.
"""

from __future__ import annotations

import datetime
import hashlib
import math
import statistics
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

import bpy
import numpy as np

from tests.rendimiento.blender import perf_constraints as pc
from tests.rendimiento.blender import perf_design as pd
from tests.rendimiento.blender import perf_entities as pe
from tests.rendimiento.blender import perf_quarry as pq
from tests.rendimiento.blender import perf_stockpiles as ps
from tests.support import blender_ext, netwaits, network
from tests.support import constraints_data as cdata
from tests.support import design_data as ddata
from tests.support import dump_data as dd
from tests.support.trees import remove_tree

CALL_BUDGET_S = 0.2  # RNF-031-05: lo que hace Geoblender en cada llamada del hilo de Blender
CLOCK_TICK_S = ps.CLOCK_TICK_S
ESC_BUDGET_S = 2.0  # RNF-031-05: Esc a mitad de cualquier cálculo
DUMP_BUDGET_S = 30.0  # RNF-031-01 en disco local
DUMP_NETWORK_BUDGET_S = 60.0  # RNF-031-01 en Z:
RUNS = 3  # cada orden se mide 3 veces y el presupuesto se exige al MÁXIMO de la peor llamada de cada ejecución
DUMP = "geoblender.des_design_waste_dump"
LAYER = "gis_fea_destinos_escala"
"""La capa de perímetros de la prueba (``nombre``): el destino de 50 ha."""
GROUP = "Destino de escala"
ZONES = 10
"""Las zonas «sin relleno» declaradas dentro del destino (el tope de zonas medidas una a una)."""
TONGADAS = 20
ZONE_SIDE_M = 40.0
CLOSING_FRACTION = 0.55
PROFILE = ddata.PerfProfile("perfil_expl_perf", 4.0, 36.0, 5.0)
"""El perfil de banco de la escala: 4 m, 36° y berma de 5 m (``perfil_expl_perf``), con el ancla de 158 m: valores de prueba (se guarda en el proyecto con ``des_save_bench_profile``)."""
PERSON = "Samuel (IMGA)"
REASON = "Rendimiento de los destinos (spec 031, T33)"
LAYERS_TYPE = "gis.perf_dump_layers"
"""El tipo de operación con que se escribe la capa de la prueba (como la importación de la 006)."""
ESCAPE = SimpleNamespace(type="ESC", value="PRESS")

report = pd.report
number = pd.number
ms = pd.ms
count = pd.count
free_space = pd.free_space
MACHINE = pd.MACHINE
CELLS = pd.CELLS
_module = pe._module  # noqa: SLF001


# --- El proyecto de escala con los destinos -------------------------------------------------------------------


def absolute(rect: dd.Rect) -> np.ndarray:
    """El anillo de ``rect`` (m, locales: el oeste y el sur de la ventana son el origen) en coordenadas absolutas float64, cerrado y antihorario."""
    west, south, _east, _north = cdata.window()
    ring = rect.ring() + np.array([west, south])
    return np.vstack([ring, ring[:1]])


def zone_rects() -> tuple[dd.Rect, ...]:
    """Las :data:`ZONES` zonas «sin relleno» de :data:`ZONE_SIDE_M` m repartidas en el destino de 50 ha (5 por fila, centradas en su casilla)."""
    rect = dd.SCALE_DUMP
    per_row = 5
    rows = max(1, -(-ZONES // per_row))
    found = []
    for index in range(ZONES):
        column, row = index % per_row, index // per_row
        cx = rect.x0 + rect.width * (column + 0.5) / per_row
        cy = rect.y0 + rect.height * (row + 0.5) / rows
        found.append(dd.Rect(cx - ZONE_SIDE_M / 2, cy - ZONE_SIDE_M / 2, cx + ZONE_SIDE_M / 2, cy + ZONE_SIDE_M / 2))
    return tuple(found)


def forbidden_zones(shape: tuple[int, int]) -> np.ndarray:
    """Las celdas de las zonas «sin relleno»."""
    found = np.zeros(shape, dtype=bool)
    for rect in zone_rects():
        found |= dd.rect_mask(rect, shape[0], shape[1], 1.0)
    return found


def crown_m() -> float:
    """La cota máxima de coronación que da :data:`TONGADAS` tongadas sobre el terreno de la 013 en el destino de 50 ha: la del ancla :data:`TONGADAS` − 1 por encima de la primera sobre su terreno más bajo."""
    terrain = ddata.terrain()
    inside = dd.rect_mask(dd.SCALE_DUMP, terrain.shape[0], terrain.shape[1], 1.0)
    low = float(terrain[inside & ~forbidden_zones(terrain.shape)].min())
    first = math.floor((low - PROFILE.anchor_m) / PROFILE.height_m + 1e-9) + 1
    return float(PROFILE.anchor_m + (first + TONGADAS - 1) * PROFILE.height_m)


def write_zones(project: Any) -> None:
    """Declara :data:`ZONES` zonas «sin relleno» de la 012 dentro del destino de 50 ha (restricciones activas con su motivo); las máscaras de V01 quedan obsoletas."""
    m, kinds, types = _module("core.constraints.model"), _module("core.constraints.model").GeometryKind, _module("core.constraints.model").ConstraintType
    store, provenance = _module("core.constraints.store"), _module("core.constraints.provenance")
    found = []
    for index, box in enumerate(zone_rects()):
        name = f"Zona sin relleno {index + 1:02d}"
        found.append(m.Constraint(uid=hashlib.sha256(name.encode()).hexdigest()[:32], code="", name=name, ctype=types.NO_FILL, kind=kinds.POLYGON, parts=((absolute(box),),), priority=0,
                                  reason=f"{REASON}: {name}", decided_by=PERSON, decided_on=datetime.date(2026, 11, 29), decision_uid=None, intention_uid=None, source_input=None,
                                  source_fid=None, layer=store.layer_of(kinds.POLYGON), fid=0))
    declaration = provenance.ParamDeclaration(values={m.ConstraintParam.BUFFER_IN: 0.0, m.ConstraintParam.BUFFER_OUT: 0.0, m.ConstraintParam.ACTIVE: True}, source="Valores sintéticos de prueba",
                                              decided_by=PERSON, reason=REASON)
    provenance.edit_constraints(project, found, params=declaration, srs_id=project.record.crs_epsg)


def refresh(project: Any) -> None:
    """Las listas de los diálogos (las de las entidades y las de los destinos), leídas de nuevo (un guion no abre el diálogo que las lee)."""
    pe.refresh(project)
    _module("bl.ui.dump_panels").refresh_choices(project)


def build(parent: Path) -> pd.Built:
    """El proyecto de escala de las entidades (:func:`perf_entities.build`) con la capa de perímetros del destino de 50 ha y las diez zonas «sin relleno» declaradas, abierto en la sesión con V01 activa
    y sus máscaras al día."""
    built = pe.build(parent)
    project = _module("bl.scene.project_session").current()
    ps.write_features(project, LAYER, "polygon", ((((absolute(dd.SCALE_DUMP)),),),), (GROUP,), {})
    write_zones(project)
    assert bpy.ops.geoblender.des_save_bench_profile(name=pd.profile_name(PROFILE), kind="ADOPTADO", source="Valores sintéticos de prueba", decided_by=PERSON, reason=REASON, scope="PROJECT",
                                                      height=f"{PROFILE.height_m:g}", face=f"{PROFILE.face_deg:g}", berm=f"{PROFILE.berm_m:g}", anchor=f"{PROFILE.anchor_m:g}") == {"FINISHED"}
    pc.ensure_masks(project, built)
    refresh(project)
    return built


class _Local:
    """El proyecto de escala en disco local, uno para todo el módulo (se construye la primera vez que se pide), en la sesión."""

    def __init__(self) -> None:
        self.folder: Path | None = None
        self.made: pd.Built | None = None

    def built(self) -> pd.Built:
        """El proyecto, abierto en la sesión (construido, si aún no lo está)."""
        if self.made is None:
            self.folder = Path(tempfile.mkdtemp(prefix="gb-031-t33-"))
            self.made = build(self.folder / "proyectos")
        elif _module("bl.scene.project_session").current() is None:
            pd.base.reopen(self.made)
            refresh(_module("bl.scene.project_session").current())
        return self.made

    def restore(self) -> None:
        """Vuelve a abrirlo en la sesión, si ya se construyó."""
        if self.made is not None:
            self.built()

    def close(self) -> None:
        if self.folder is not None:
            remove_tree(self.folder)
        self.folder = self.made = None


_LOCAL = _Local()


def setUpModule() -> None:  # noqa: N802
    blender_ext.release()
    blender_ext.load_file()
    blender_ext.enable()
    i18n = _module("core.i18n")
    unittest.addModuleCleanup(i18n.set_language, i18n.language())
    i18n.set_language("es")
    contract = _module("core.provenance.contract")
    for op_type in (LAYERS_TYPE, ps.LAYERS_TYPE, pe.LAYERS_TYPE):  # el de las capas de esta prueba y los de las que usa ``perf_entities.build``
        contract.register_operation(contract.OperationDef(op_type, "1.0", "gis", "Layers of the performance tests", False))


def tearDownModule() -> None:  # noqa: N802
    try:
        _module("bl.draw.entity").disable()
        _module("bl.draw.design").disable()
        _module("bl.draw.dump").disable()
        _module("bl.scene.project_session").close()
        _LOCAL.close()
        for op_type in (LAYERS_TYPE, ps.LAYERS_TYPE, pe.LAYERS_TYPE):
            _module("core.provenance.contract").unregister_operation(op_type)
    finally:
        blender_ext.load_file()
        blender_ext.release()


# --- Lo que se pide en el diálogo ------------------------------------------------------------------------------


def dump_form(name: str, built: pd.Built, **changes: Any) -> dict[str, Any]:
    """«Escombrera por tongadas…» del destino de 50 ha: exterior, de la capa de perímetros, con el perfil de la escala, sin derrame, a su capacidad máxima con la coronación de las 20 tongadas y la
    envolvente euclídea exacta, desde el terreno de la 013."""
    return {"name": name, "kind": "exterior", "layer": LAYER, "name_field": "nombre", "profile": PROFILE.code, "priority": 1, "start": built.start, "spill": "0",
            "closing": "capacity", "metric": "exact", "max_crown": f"{crown_m():g}", **changes}


def open_dialog(project: Any) -> None:
    """Lo que lee el ``invoke`` de la orden al abrir su diálogo: las listas de superficies, capas y perfiles (lo que mide la llamada «abrir el diálogo»)."""
    panels = _module("bl.ui.des_panels")
    panels.refresh_choices(project)
    panels.refresh_platform_choices(project)
    _module("bl.ui.dump_panels").refresh_choices(project)


def run_order(form: dict[str, Any], what: str, waits: netwaits.NetworkWaits | None = None) -> pd.Run:
    """La orden como desde la interfaz: abrir el diálogo, «Calcular» (Intro y cada evento de su modal) y «Crear» con lo que encadena, cada llamada del hilo de Blender medida."""
    project = _module("bl.scene.project_session").current()

    def steps(recorder: pq.Recorder) -> None:
        recorder.call(f"abrir el diálogo ({what})", open_dialog, project)
        pq.calculate(recorder, DUMP, form, what)
        ps.create(recorder, DUMP, what)

    return pq.measure(what, steps, waits)


def budget_text(runs: list[pd.Run]) -> str:
    """La peor llamada de «Calcular» y de «Crear» de cada ejecución (CPU, sin la transacción final), con su mediana y su máximo."""
    each = [(ps.worst(ps.parts(run)[0]).budgeted_cpu, ps.worst(ps.parts(run)[1]).budgeted_cpu) for run in runs]
    return (f"la peor llamada de «Calcular» de cada ejecución: " + ", ".join(f"{ms(item[0])} ms" for item in each)
            + f" (máximo {ms(max(item[0] for item in each))} ms) y de «Crear» y lo que encadena: " + ", ".join(f"{ms(item[1])} ms" for item in each)
            + f" (máximo {ms(max(item[1] for item in each))} ms), de CPU; se exige el máximo con un tic del reloj ({ms(CLOCK_TICK_S)} ms) descontado; presupuesto {number(CALL_BUDGET_S * 1000, 0)} ms")


# --- RNF-031-05 y RNF-031-01 -----------------------------------------------------------------------------------------


class Stopped(pe.Stopped):
    """Esc a mitad de un cálculo (véase :class:`perf_entities.Stopped`)."""


class CallsTest(pe._Case):  # noqa: SLF001
    """RNF-031-05 y RNF-031-01 con el proyecto de escala en disco local, en el orden de sus letras sobre el mismo estado. Cada orden se mide :data:`RUNS` veces con un nombre nuevo (cada destino parte de
    la misma superficie y se descarta al medirlo) y el presupuesto se exige al **máximo** de la peor llamada de cada ejecución, con un tic del reloj descontado (:func:`perf_stockpiles.check_budget`)."""

    built: pd.Built
    runs: dict[str, list[pd.Run]] = {}
    counter = 0
    capacity_m3 = 0.0

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.built = _LOCAL.built()

    @classmethod
    def fresh(cls, label: str) -> str:
        """Un nombre que no se ha usado: «``label`` n»."""
        cls.counter += 1
        return f"{label} {cls.counter}"

    def drop(self) -> None:
        """Descarta el último destino de V01 (de cada superficie parte una sola) con lo que encadena la orden, para repetir."""
        entity_store = _module("design.entity_store")
        registry = _module("design.entities").registry(self.project(), self.built.version_uid)
        code = [entry.record.code for entry in registry if entry.record.code.startswith("DMP")][-1]
        for _step in entity_store.discard_entity_steps(self.project(), self.built.version_uid, code, reason="Medición de rendimiento"):
            pass

    def repeat(self, name: str, what: str, turns: int = RUNS, **changes: Any) -> list[pd.Run]:
        runs = []
        for _turn in range(turns):
            self.refresh()
            runs.append(run_order(dump_form(self.fresh(name), self.built, **changes), what))
            found = self.rows("SELECT value FROM gb_figure WHERE key = 'des.dump_capacity_m3' ORDER BY fid DESC LIMIT 1")
            if found:
                CallsTest.capacity_m3 = float(found[0][0])
            self.drop()
        return runs

    def report_runs(self, text: str, runs: list[pd.Run], rnf: str = "RNF-031-05") -> None:
        found = max(runs, key=lambda run: ps.worst(run.calls).budgeted_cpu)
        report(f"{rnf}: {text} con {count(CELLS)} celdas de 1 m ({len(runs)} ejecuciones; la peor, {count(len(found.calls))} llamadas del hilo de Blender, {count(found.events)} eventos del modal, "
               f"{number(found.seconds, 1)} s; {MACHINE}); {budget_text(runs)}; la peor ejecución, {pd.calls_line(found, f'«{found.label}», con el proyecto en disco local', network_waits=False)}; "
               f"{free_space(self.built.root)}")
        for run in runs:
            over = [call for call in run.calls if call.budgeted > CALL_BUDGET_S]
            if over:
                report(f"Aviso {rnf} ({run.label}): {len(over)} llamadas de más de {number(CALL_BUDGET_S, 1)} s de pared sin la transacción final (con el equipo cargado por otros programas se repite "
                       f"en reposo; el presupuesto se exige a la CPU): " + "; ".join(f"{ms(call.budgeted)} ms de pared y {ms(call.budgeted_cpu)} de CPU ({call.text()})" for call in over))
            long = [(op, seconds - waited) for call in run.with_commits for op, seconds, _cpu, waited in call.commits if seconds - waited > CALL_BUDGET_S]
            if long:
                report(f"Aviso {rnf} ({run.label}; R4 de la 012, la cifra para Samuel): la transacción final pasa de {number(CALL_BUDGET_S, 1)} s: "
                       + "; ".join(f"{op} {ms(seconds)} ms" for op, seconds in long))

    def test_a_the_dump_of_50_ha_with_ten_zones(self) -> None:
        """RNF-031-05, RNF-031-01 (RF-031-22, RF-031-23, RF-015-29): «Escombrera por tongadas…» con el destino de 50 ha, 20 tongadas y diez zonas «sin relleno» sobre 3,2 M celdas, como desde la
        interfaz: en ninguna llamada de «Calcular» (abrir el diálogo, Intro, cada evento de su modal y el tic de los indicadores) ni de «Crear» (por pasos, con la capa de entidades) lo que hace
        Geoblender pasa de 0,2 s de CPU sin la transacción final (la **primera** vez de la sesión, que importa el cálculo, se anota aparte); y de «Calcular» a «Crear» (con los 50 ms del temporizador
        del modal) ≤ 30 s."""
        cold = self.repeat("Destino en frío", "Escombrera por tongadas, la primera de la sesión", turns=1)
        first = ps.worst(cold[0].calls)
        report(f"RNF-031-05 (se anota: la primera vez de la sesión, en frío): la primera «Escombrera por tongadas…» tras habilitar Geoblender (la extensión **importa el cálculo al usarlo**, no al "
               f"habilitarla: el AGENTS.md de la extensión, «Registro»; sin el caché de bytecode del paso «rendimiento» además compila) deja como peor llamada {ms(first.budgeted_cpu)} ms de CPU y "
               f"{ms(first.budgeted)} ms de pared ({first.text()}); las demás, ya en caliente, abajo; {MACHINE}")
        runs = self.repeat("Destino de escala", "Escombrera por tongadas")
        CallsTest.runs["dump"] = runs
        self.report_runs(f"«Escombrera por tongadas…» del destino de 50 ha con {TONGADAS} tongadas y {ZONES} zonas, a su capacidad", runs)
        total = [run.with_modal_waits for run in runs]
        report(f"RNF-031-01: «Escombrera por tongadas…» del destino de 50 ha con {TONGADAS} tongadas y {ZONES} zonas, de «Calcular» a «Crear» con las órdenes reales y los {number(pd.TIMER_INTERVAL_S * 1000, 0)} ms "
               f"del temporizador del modal de cada evento, disco local ({MACHINE}): mediana {number(statistics.median(total), 2)} s de {len(total)} (mín. {number(min(total), 2)}, máx. {number(max(total), 2)}); "
               f"presupuesto {number(DUMP_BUDGET_S, 0)} s")
        self.assertGreater(CallsTest.capacity_m3, 0.0, "no se guardó la capacidad del destino")
        ps.check_budget(self, runs)
        self.assertLessEqual(statistics.median(total), DUMP_BUDGET_S)

    def test_b_the_same_dump_closed_to_a_volume(self) -> None:
        """RNF-031-05 (RF-031-05, RF-031-22): la misma orden «cerrada a un volumen» del 55 % de la capacidad (la envolvente, la curva, lo perdido, el cierre y las depresiones): en ninguna llamada de
        «Calcular» ni de «Crear» lo que hace Geoblender pasa de 0,2 s de CPU sin la transacción final."""
        target = f"{CallsTest.capacity_m3 * CLOSING_FRACTION:.0f}"
        runs = self.repeat("Destino cerrado", "Escombrera por tongadas cerrada a un volumen", closing="volume", target_volume=target)
        CallsTest.runs["closing"] = runs
        self.report_runs(f"«Escombrera por tongadas…» cerrada a un volumen de {count(int(target))} m³", runs)
        ps.check_budget(self, runs)

    # --- Esc (RNF-031-05) ---------------------------------------------------------------------

    def esc_in_calculation(self, form: dict[str, Any], *, after_events: int, where: str) -> Stopped:
        """«Calcular» ``form`` hasta ``after_events`` eventos del modal y Esc: lo que tardó la llamada más larga hasta entonces y lo que tardó Esc; el cálculo no deja nada en el proyecto."""
        self.refresh()
        before = self.state()
        cls = _module("bl.ui.commands").registered_class(DUMP)
        order = getattr(bpy.ops.geoblender, DUMP.removeprefix("geoblender."))
        longest = (0.0, 0.0)
        with mock.patch.object(self.des_ops, "_ask_confirmation"):
            result, wall, cpu = pe._timed_call(order, "EXEC_DEFAULT", in_steps=True, **form)  # noqa: SLF001
            self.assertEqual(result, {"RUNNING_MODAL"}, f"{where}: no empieza")
            longest = max(longest, (wall, cpu), key=lambda call: call[1])
            operator = pc.running(cls)
            events = 0
            for events in range(1, pc.MAX_EVENTS):
                if events > after_events:
                    break
                state, wall, cpu = pe._timed_call(operator.modal, bpy.context, pc.TIMER)  # noqa: SLF001
                self.assertEqual(state, {"RUNNING_MODAL"}, f"{where}: acabó antes de Esc (evento {events})")
                longest = max(longest, (wall, cpu), key=lambda call: call[1])
            else:
                self.fail(f"{where}: no llega al momento de Esc")
            waiting = len(self.tmp_files())
            state, wall, cpu = pe._timed_call(operator.modal, bpy.context, ESCAPE)  # noqa: SLF001
        self.assertEqual(state, {"CANCELLED"}, where)
        self.assertIsNone(self.des_ops.calculation())
        self.assertEqual(self.state(), before, f"{where}: Esc dejó algo en el proyecto")
        return Stopped(where, events, longest, (wall, cpu), waiting)

    def esc_in_creation(self, form: dict[str, Any], where: str) -> Stopped:
        """«Calcular» ``form`` hasta el final y «Crear» hasta la mitad de sus eventos (los de la primera ejecución de la a, sin la transacción final), con ya ficheros temporales en el disco, y Esc: lo que
        tardó la llamada más larga hasta entonces y lo que tardó Esc; el proyecto queda como estaba (sin operación, dato, cifra, fichero ni temporal) y el cálculo, descartado."""
        self.refresh()
        total = sum(call.what.startswith("evento") for call in ps.parts(self.runs["dump"][0])[1])
        before = self.state()
        cls = _module("bl.ui.commands").registered_class(DUMP)
        order = getattr(bpy.ops.geoblender, DUMP.removeprefix("geoblender."))
        pq.measure(where, lambda recorder: pq.calculate(recorder, DUMP, form, where))  # deja el cálculo abierto
        self.assertEqual(self.state(), before, f"{where}: «Calcular» escribió algo")
        with mock.patch.object(self.des_ops, "_ask_confirmation"):
            result, wall, cpu = pe._timed_call(order, "EXEC_DEFAULT", confirm=True, in_steps=True)  # noqa: SLF001
            self.assertEqual(result, {"RUNNING_MODAL"}, f"{where}: «Crear» no empieza por pasos")
            longest = (wall, cpu)
            operator = pc.running(cls)
            events = 0
            for events in range(1, max(2, total // 2) + 1):
                state, wall, cpu = pe._timed_call(operator.modal, bpy.context, pc.TIMER)  # noqa: SLF001
                self.assertEqual(state, {"RUNNING_MODAL"}, f"{where}: acabó antes de Esc (evento {events})")
                longest = max(longest, (wall, cpu), key=lambda call: call[1])
            waiting = len(self.tmp_files())
            state, wall, cpu = pe._timed_call(operator.modal, bpy.context, ESCAPE)  # noqa: SLF001
        self.assertEqual(state, {"CANCELLED"}, where)
        self.assertIsNone(self.des_ops.calculation())
        self.assertEqual(self.state(), before, f"{where}: Esc dejó algo en el proyecto")
        return Stopped(f"{where}, a mitad de sus eventos ({events} de {total})", events, longest, (wall, cpu), waiting)

    def test_c_esc(self) -> None:
        """RNF-031-05 (RF-031-23, RF-015-29): Esc a mitad de «Calcular» de la orden sobre 3,2 M celdas —a la mitad de sus eventos— y a mitad de «Crear» (T29: por pasos, con sus temporales ya escritos): la
        llamada más larga más lo que tarda Esc ≤ 2 s y nada a medias en el proyecto: ni operación, ni dato, ni cifra, ni fichero ni temporal."""
        total = ps.calculation_events(self.runs["dump"][0])
        half = max(1, total // 2)
        stops = [self.esc_in_calculation(dump_form(self.fresh("Destino de Esc"), self.built), after_events=half,
                                         where=f"«Escombrera por tongadas…», a mitad de sus eventos ({half} de {total})")]
        stops.append(self.esc_in_creation(dump_form(self.fresh("Destino de Esc en Crear"), self.built), "Escombrera por tongadas: «Crear»"))
        self.assertGreater(stops[-1].temporaries, 0, "«Crear» no llegó a escribir un temporal")
        worst_stop = max(stops, key=lambda stop: stop.wall)
        report(f"RNF-031-05: Esc a mitad de «Calcular» y de «Crear» de la 031 sobre {count(CELLS)} celdas (la llamada más larga más lo que tarda Esc; nada queda a medias en el proyecto; {MACHINE}): "
               + "; ".join(stop.text() for stop in stops) + f"; presupuesto {number(ESC_BUDGET_S, 0)} s; {free_space(self.built.root)}")
        self.assertLessEqual(worst_stop.wall, ESC_BUDGET_S, worst_stop.text())


class NetworkTest(pe._Case):  # noqa: SLF001
    """RNF-031-01 y RNF-031-05 con el proyecto en la carpeta de pruebas de la red (``Z:``): un proyecto propio en una subcarpeta temporal (borrada al terminar) y los datos de usuario en disco local; al
    terminar, vuelve el del módulo."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        if not network.net_available():
            raise unittest.SkipTest(network.NET_HINT)
        cls.ps.close()
        cls.addClassCleanup(_LOCAL.restore)  # lo último: los de la clase, al revés
        remote = cls.enterClassContext(network.net_tmp("gb-031-t33-"))
        cls.addClassCleanup(cls.ps.close)  # lo primero: antes de borrar su carpeta
        cls.remote = remote
        cls.built = build(remote / "proyectos")

    def test_the_dump_on_the_network(self) -> None:
        """RNF-031-01 y RNF-031-05 en ``Z:`` (como RNF-014-02 y RNF-015-03): «Escombrera por tongadas…» del destino de 50 ha con 20 tongadas y diez zonas con el proyecto en la red, de «Calcular» a
        «Crear», ≤ 60 s (con los 50 ms del temporizador del modal de cada evento); lo que hace Geoblender en cada llamada del hilo de Blender, sin sus esperas de la red (medidas en la llamada y
        anotadas aparte, sin presupuesto) ni la transacción final (aparte), no pasa de 0,2 s de CPU; y Esc a mitad de «Calcular» ≤ 2 s."""
        built = self.built
        project = self.ps.current()
        self.assertTrue(project.is_network, "el proyecto de la carpeta de la red")
        where = "con el proyecto en la carpeta de pruebas de la red"
        with netwaits.NetworkWaits(self.remote, projects=[project]) as waits:
            self.refresh()
            run = run_order(dump_form("Destino en la red", built), "destino en la red", waits)
            longest = waits.longest
        report(f"RNF-031-01 y RNF-031-05: «Escombrera por tongadas…» del destino de 50 ha con {TONGADAS} tongadas y {ZONES} zonas sobre {count(CELLS)} celdas de 1 m ({MACHINE}): "
               f"{number(run.with_modal_waits, 2)} s con los {number(pd.TIMER_INTERVAL_S * 1000, 0)} ms del temporizador del modal ({number(run.seconds, 2)} s de trabajo) frente a "
               f"{number(DUMP_NETWORK_BUDGET_S, 0)} s; {pd.calls_line(run, where, network_waits=True)}; la espera de la red más larga, {longest[0]} {ms(longest[1])} ms; {free_space(built.root)}")
        waited = [call for call in run.calls if call.seconds > CALL_BUDGET_S >= call.own]
        if waited:
            report(f"Nota RNF-031-05 ({where}): {len(waited)} llamadas de más de {number(CALL_BUDGET_S, 1)} s solo por sus esperas de la red (se anotan, sin presupuesto): "
                   + "; ".join(f"{ms(call.seconds)} ms ({call.text()})" for call in waited))
        self.assertLessEqual(run.worst_cpu.budgeted_cpu, CALL_BUDGET_S, run.worst_cpu.text())
        self.assertLessEqual(run.with_modal_waits, DUMP_NETWORK_BUDGET_S)
        # Esc a mitad de «Calcular», con el proyecto en la red (sin el destino que se acaba de crear: dos perímetros iguales se rechazan, RF-031-02)
        CallsTest.drop(self)  # type: ignore[arg-type]
        total = ps.calculation_events(run)
        stop = CallsTest.esc_in_calculation(self, dump_form("Destino de Esc en la red", built), after_events=max(1, total // 2), where="«Escombrera por tongadas…» en la red, a mitad de sus eventos")  # type: ignore[arg-type]
        report(f"RNF-031-05: Esc a mitad de «Calcular» con el proyecto en la red ({MACHINE}): {stop.text()}; presupuesto {number(ESC_BUDGET_S, 0)} s")
        self.assertLessEqual(stop.wall, ESC_BUDGET_S, stop.text())


if __name__ == "__main__":
    unittest.main()
