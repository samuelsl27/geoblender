# SPDX-License-Identifier: GPL-3.0-or-later
"""La operación encadenada ``res.advance_tonnage``: las toneladas, el esponjado, el estéril × K y la capacidad de los avances, con proyecto (spec 022, T33; HU-022-5; RF-022-20, 22 y 25; RF-008-24 y RF-008-26;
RF-009-05, RF-009-07 y RF-009-11; plan 022 §2.1, §5.2.3, §5.3.2 y §5.7 P-8 y P-12; ADR-0034, ADR-0013, ADR-0025, ADR-0026; D-16 de la 011).

Sobre el proyecto de la cantera de ``milestone_advance_create`` (rejilla de 2 m, V01 con su partición, el plan de 4 periodos × 2 frentes con relleno en A1, escombrera en A2 y restauración) y con **las dos**
operaciones registradas con su función **real** de recalcular (``reserves.store.recompute_run``) y de reproducir (``reserves.reproduce``). Lo que se comprueba:

- **Encadenada** (:class:`FlowTest`): crear los avances (``create_with_tonnage_steps``) deja, tras el commit de ``res.advances``, una operación ``res.advance_tonnage`` con sus entradas (la tabla ``res_adv_``,
  la columna, el plan, la partida y las superficies declaradas, cada una con su papel y su hash), los parámetros de la 011 (densidades, **K** y porcentajes) y su tabla ``res_atn_``; las filas y las cifras
  son las de ``reserves.advance_tonnage.advance_tonnage`` sobre las filas de ``res_adv_`` **bit a bit** (CE-022-05) y, con ámbito ``{"plan": código, "advance"|"until": …}``, CALCULADO; el aviso de capacidad
  sale en el informe (con el déficit a mano) y **no impide crear**.
- **Cambiar un K** deja obsoleta **solo** esta operación (los avances no) y «Recalcular lo obsoleto» la rehace **sin rehacer la geometría** ni recalibrar (los hashes de ``res_exc_`` y ``res_mdt_`` no
  cambian, ni se llama a la calibración); **cambiar una densidad** deja obsoletas las dos (la calibración usa densidades, P-8) y se rehacen en su orden.
- **Congelar y reproducir** (:class:`FlowTest`, :class:`TwoPlansTest`): la tabla y las cifras salen **bit a bit** (10⁻⁹) sin proyecto; lo congelado no cambia al cambiar un K después; dos planes de una versión
  no se pisan.
- **Cancelar o fallar** (:class:`CancelTest`): no deja nada; un fallo de las toneladas **no deshace los avances** y lo dice.
- **Volver a pedir las toneladas** (:class:`AskAgainTest`, T54, A-8): ``request_tonnage_steps`` con solo el código del plan y la versión, tras un fallo de las encadenadas o un cambio de K, sin tocar la geometría.
- **Lo puro** (:class:`PureTest`): un caso con 150.000 m³ de déficit, las filas de volumen de ``res_adv_`` y el registro del tipo (ya no hay ninguno sin comportamiento).

**Paso «hito» (T63; B-2, DIFF-022g; plan 022 §7.4, errata del 28/11/2026):** esta prueba con proyecto era ``test_advance_tonnage_op.py`` y pasó a ``milestone_advance_tonnage_op.py``: el «verde» (``tools/check.py``) no la descubre y la ejecuta el paso «hito» de ``--completo`` (la publicación lo pide siempre), para que el coste de la 022 en el «verde» no pase de ≈ +15 s. Se conservan todas sus pruebas y las citas de sus requisitos. Lo que no necesita proyecto (PureTest (sin proyecto)) se quedó en ``test_advance_tonnage_op.py``, en el «verde».
"""

from __future__ import annotations

import json
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

from tests.support import advance_case as ac
from tests.support import plan_data as pdata
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.versions_fixtures import change_counter, files
from tests.unit.reserves import milestone_advance_create as create_tests
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_reproduce as base
from tests.unit.reserves import test_advance_tonnage as tt

advance_create = import_geoblender("reserves.advance_create")
advance_figures = import_geoblender("reserves.advance_figures")
advance_recompute = import_geoblender("reserves.advance_recompute")
advance_run = import_geoblender("reserves.advance_run")
advance_store = import_geoblender("reserves.advance_store")
advance_tonnage = import_geoblender("reserves.advance_tonnage")
tonnage_op = import_geoblender("reserves.advance_tonnage_op")
materials = import_geoblender("reserves.materials")
messages = import_geoblender("reserves.messages")
params = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
res_reproduce = import_geoblender("reserves.reproduce")
res_store = import_geoblender("reserves.store")
core_ops = import_geoblender("core.provenance.operations")
core_params = import_geoblender("core.params")
core_recompute = import_geoblender("core.provenance.recompute")
figures_mod = import_geoblender("core.provenance.figures")
freeze = import_geoblender("core.versions.freeze")
reproduce = import_geoblender("core.versions.reproduce")

PARAMETER = base.PARAMETER
DATASET = base.DATASET
PERIODS = base.PERIODS
WASTE_UNIT = [item for item in pdata.COLUMN if not item.useful][-1]
"""La última unidad estéril de la columna de la cantera: su K mueve el esponjado."""
TONNAGE_KEYS = {"res.unit_t", "res.unit_swell_m3", "res.total_t", "res.useful_m3", "res.waste_m3", "res.useful_t", "res.waste_t", "res.waste_ratio_m3", "res.waste_ratio_t",
                "res.waste_swollen_m3", "res.capacity_m3", "res.deficit_m3"}
"""Las claves que escribe ``res.advance_tonnage``; ninguna es de ``res.advances`` (sus cifras son otras)."""


def drain(steps: Iterator[Any]) -> Any:
    """Los pasos de ``steps`` hasta el final: lo último que llevó un ``Progress`` en ``result``."""
    return base.drain(steps)


class TonnageCase(base.AdvancesCase):
    """El proyecto de ``milestone_advance_reproduce`` con **las dos** operaciones de los avances registradas con su recálculo real y las ayudas de las toneladas."""

    @classmethod
    def recompute_functions(cls) -> Any:
        return {provenance.ADVANCES: base.recompute_function, provenance.ADVANCE_TONNAGE: base.recompute_function}

    def change_density(self, key: str, value: float) -> None:
        """Cambia una densidad (un parámetro del **proyecto**: no admite valor propio de una versión)."""
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, key, value=value, reason="Se cambia una densidad")
        type(self).snapshot()

    def chained(self, calculation: Any, **keywords: Any) -> Any:
        """Los avances de ``calculation`` creados y con las toneladas encadenadas (``create_with_tonnage_steps``): lo que dejó (``ChainedAdvances``)."""
        self.clock.advance(minutes=1)
        return drain(tonnage_op.create_with_tonnage_steps(self.project, calculation, **keywords))

    def atn_rows(self, code: str) -> tuple[Any, ...]:
        """Las filas de ``res_atn_<plan>`` de V01, como las guarda el proyecto."""
        record = self.dataset(f"res_atn_{code}")
        with self.project.read() as conn:
            return tonnage_op.read_advance_rows(conn, record.locator)

    def adv_rows(self, code: str) -> tuple[Any, ...]:
        record = self.dataset(f"res_adv_{code}")
        with self.project.read() as conn:
            return tonnage_op.read_advance_rows(conn, record.locator)

    def expected_figures(self, tonnage: Any, code: str) -> dict[tuple[str, str], float]:
        """Las cifras de una ``AdvanceTonnage`` como las guarda el proyecto: (clave, ámbito en JSON con el plan) → valor."""
        return {(item.key, figures_mod.scope_json(item.scope)): item.value for item in tonnage_op.tonnage_figures(tonnage, code)}

    def operation_ids(self, op_type: str) -> list[str]:
        return [uid for (uid,) in self.rows("SELECT uid FROM gb_operation WHERE op_type = ? ORDER BY rowid", op_type)]

    def column(self) -> Any:
        with self.project.read() as conn:
            record = import_geoblender("core.datasets.registry").get(conn, provenance.MATERIALS)
            return materials.read_column(conn, record.locator)

    def swollen_by_hand(self, code: str, swell: dict[str, float]) -> dict[str, float]:
        """El estéril esponjado de cada periodo **a mano**: Σ de los m³ in situ de cada unidad estéril (la fila del total de ``res_adv_``) por su K."""
        found = dict.fromkeys(PERIODS, 0.0)
        waste = {item.code for item in pdata.COLUMN if not item.useful}
        for entry in self.adv_rows(code):
            row = entry.row
            if row.quantity == "volume_m3" and row.domain == "*" and row.bench is None and row.component is None and row.unit in waste:
                found[entry.advance] += row.value * swell[row.unit]
        return found

    def capacity_by_hand(self) -> dict[str, float]:
        """La capacidad declarada de cada periodo a mano: Σ máx(0, S − partida) × el área de la celda de la superficie declarada (el relleno del A1 y la escombrera del A2; los demás, ninguna)."""
        cell = self.grid.dx * self.grid.dy
        start = ac.GROUND
        fill = prep.block(self.grid, (20.0, 20.0, 60.0, 60.0), 1105.0)
        dump = prep.block(self.grid, (260.0, 20.0, 300.0, 60.0), 1110.0)
        by_hand = {}
        for period, surface in (("a1", fill), ("a2", dump)):
            found = surface[np.isfinite(surface)]
            by_hand[period] = float(np.maximum(found - start, 0.0).sum() * cell)
        return {"a1": by_hand["a1"], "a2": by_hand["a2"], "a3": 0.0, "a4": 0.0}


class FlowTest(TonnageCase):
    """RF-022-20, RF-022-22, RF-022-25, CE-022-04, CE-022-05, CE-022-06, P-8, P-12: un plan con las toneladas encadenadas. **En orden** (``test_a`` a ``test_f``): cada una parte de lo que dejó la anterior."""

    plan: Any
    calc: Any
    result: Any
    revision: str

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.content_readers())
        probe = cls.blank()
        cls.plan = probe.plan_of()
        cls.keep = create_tests.steps.tempfile.TemporaryDirectory(prefix="gbt-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.calc = advance_run.advance_calculate(probe.prepare(cls.plan, restored=prep.dataset("restaurada_media")), directory=Path(cls.keep.name))
        cls.clock.advance(minutes=1)
        cls.result = drain(tonnage_op.create_with_tonnage_steps(cls.project, cls.calc))
        cls.code = cls.plan.code
        cls.created = cls.result.created
        cls.stored = cls.result.tonnage

    # --- Lo que dejó crear los avances --------------------------------------------------------------------------------------------------

    def test_a_creating_the_advances_chains_the_tonnage_after_the_commit_with_its_inputs_params_and_table(self) -> None:
        """RF-022-25, RF-022-22, P-12, plan 022 §5.2.3: crear los avances deja **dos** operaciones hechas, ``res.advances`` y, **después**, ``res.advance_tonnage`` en la misma revisión abierta de V01, con
        su tabla ``res_atn_<plan>`` (papel ``advance_tonnage``) como única salida; consume **cada dato con su papel**: la tabla de los avances, la columna de materiales, las tablas del plan, la partida
        y las superficies declaradas de relleno y escombrera (no las finales, ni la partición, ni la restaurada); sus parámetros son los de la 011 (densidad, **K** y porcentajes de cada unidad) y sus
        ajustes dicen el código, el nombre y la partida."""
        case: Any = self
        self.assertIsNone(self.result.failure)
        advances_uid, tonnage_uid = self.created.operation_uid, self.stored.operation_uid
        self.assertEqual(self.operation_ids(provenance.ADVANCES), [advances_uid])
        self.assertEqual(self.operation_ids(provenance.ADVANCE_TONNAGE), [tonnage_uid])
        order = [uid for (uid,) in self.rows("SELECT uid FROM gb_operation WHERE uid IN (?, ?) ORDER BY rowid", advances_uid, tonnage_uid)]
        self.assertEqual(order, [advances_uid, tonnage_uid], "la de las toneladas empieza después de confirmar la de los avances")
        first, second = (case.operation(uid) for uid in (advances_uid, tonnage_uid))
        self.assertEqual((first["status"], second["status"]), ("done", "done"))
        self.assertEqual(first["revision_uid"], second["revision_uid"])
        self.assertIsNone(second["supersedes_uid"])
        self.assertEqual(case.outputs(tonnage_uid), [(f"res_atn_{self.code}", "advance_tonnage")])
        self.assertEqual([item.name for item in self.stored.records], [f"res_atn_{self.code}"])
        roles = dict(case.inputs(tonnage_uid))
        self.assertEqual(set(roles.values()), {"advances", "plan", "plan_periods", "plan_fronts", "plan_fills", "start", "fill_relleno_a1", "fill_escombrera_a2", "materials"})
        self.assertEqual({name for name, role in case.inputs(tonnage_uid) if role in ("advances", "start")}, {f"res_adv_{self.code}", prep.dataset("partida")})
        self.assertEqual({name for name, role in case.inputs(tonnage_uid) if role.startswith("fill_")}, {prep.dataset("relleno"), prep.dataset("escombrera")})
        keys = {key for (key,) in self.rows("SELECT key FROM gb_operation_param WHERE operation_uid = ?", tonnage_uid)}
        self.assertEqual(keys, set(provenance.tonnage_params(self.column())))
        self.assertTrue([key for key in keys if key.endswith(".swell")], "los K sí son parámetros de esta operación")
        settings = second["settings"]
        self.assertEqual((settings["code"], settings["name"], settings["start"]), (self.code, self.plan.shown, prep.dataset("partida")))
        self.assertNotIn("/", json.dumps(settings))
        self.assertIn(self.code, self.stored.message)

    def test_b_the_table_and_the_figures_are_the_advance_tonnage_of_the_rows_of_the_advances_bit_by_bit(self) -> None:
        """RF-022-22, CE-022-05, P-12: las filas de ``res_atn_`` (toneladas y esponjado de cada fase, banco y unidad, el estéril × K, la capacidad y el déficit, por periodo y acumulado) son **bit a bit** las
        de ``advance_tonnage`` sobre los volúmenes de ``res_adv_`` (las filas del cálculo: ``volume_rows``); las cifras son CALCULADO con el código del plan en su ámbito (``advance`` y, en el acumulado, ``until``)
        y las claves de la operación; **ni una cifra de los avances** (``res.stages_diff_pct`` es de ``res.advances``)."""
        case: Any = self
        wanted = self.calc.tonnage
        self.assertEqual(tonnage_op.volumes_by_period(self.adv_rows(self.code), [item.code for item in self.plan.periods]), advance_tonnage.volume_rows(self.calc.figures))
        self.assertEqual(self.atn_rows(self.code), wanted.rows())
        found = {(key, figures_mod.scope_json(scope)): value for key, value, _unit, kind, scope in case.figures_of(self.stored.operation_uid) if kind == "CALCULADO"}
        self.assertEqual(found, self.expected_figures(wanted, self.code))
        self.assertEqual(len(case.figures_of(self.stored.operation_uid)), len(found))
        keys = {key for key, _scope in found}
        self.assertTrue(keys <= TONNAGE_KEYS, keys - TONNAGE_KEYS)
        self.assertTrue({"res.unit_t", "res.unit_swell_m3", "res.useful_t", "res.waste_swollen_m3", "res.capacity_m3", "res.deficit_m3", "res.waste_ratio_t"} <= keys)
        for _key, value, _unit, _kind, scope in case.figures_of(self.stored.operation_uid):
            self.assertEqual(scope["plan"], self.code)
            self.assertTrue(("advance" in scope) != ("until" in scope), scope)
        self.assertEqual({scope["until"] for _k, _v, _u, _kd, scope in case.figures_of(self.stored.operation_uid) if "until" in scope}, set(PERIODS))
        self.assertEqual(self.stored.tonnage.rows(), wanted.rows(), "lo que da el resultado es lo que se guardó")
        self.assertEqual(self.stored.figures, tonnage_op.tonnage_figures(wanted, self.code))

    def test_c_the_capacity_warning_is_in_the_report_with_the_deficit_by_hand_and_does_not_stop_creating(self) -> None:
        """RF-022-20, CE-022-06: el aviso de capacidad (``res.advance_capacity_deficit`` en los periodos con algo declarado, ``res.advance_no_capacity`` en los demás) sale en el informe de la operación con el
        déficit **a mano** (Σ estéril × K − la capacidad de la superficie declarada, ≤ 10⁻⁹ relativo), también en la cifra ``res.deficit_m3`` y la tabla, **antes** de que nadie componga nada y **sin impedir**
        que los avances y las toneladas queden hechos; son los mismos hallazgos que da «Calcular»; ya **no** los escribe ``res_afn_`` (T32)."""
        case: Any = self
        swell = {item.code: item.swell for item in pdata.COLUMN}
        swollen = self.swollen_by_hand(self.code, swell)
        capacity = self.capacity_by_hand()
        cumulative = 0.0
        expected_codes = []
        for period in PERIODS:
            cumulative += swollen[period]
            deficit = max(0.0, cumulative - capacity[period])
            tt.close(self, self.stored.tonnage.capacity.period(period).deficit_m3, deficit, what=f"déficit de {period}")
            tt.close(self, self.stored.tonnage.capacity.period(period).capacity_m3, capacity[period], what=f"capacidad de {period}")
            if deficit > 0.0:
                expected_codes.append((period, "res.advance_capacity_deficit" if capacity[period] > 0.0 else "res.advance_no_capacity"))
        self.assertTrue(expected_codes, "el plan de la prueba tiene déficit")
        self.assertEqual([(item.period, item.code) for item in self.stored.findings], expected_codes)
        self.assertEqual(self.stored.findings, self.calc.tonnage.findings, "los mismos avisos que da «Calcular»")
        by_period = {scope["advance"]: value for key, value, _unit, _kind, scope in case.figures_of(self.stored.operation_uid) if key == "res.deficit_m3" and "advance" in scope}
        for period in PERIODS:
            tt.close(self, by_period[period], self.stored.tonnage.capacity.period(period).deficit_m3)
        for item in self.stored.findings:
            self.assertEqual(item.severity, "warning")
            self.assertTrue(item.text("es"))
        self.assertIn(str(len(self.stored.findings)), self.stored.message)
        self.assertEqual(case.operation(self.stored.operation_uid)["status"], "done", "un aviso de capacidad no impide crear")
        self.assertEqual(case.operation(self.created.operation_uid)["status"], "done")
        written = {item.code for item in advance_create.written_findings(self.calc)}
        self.assertFalse(written & set(advance_create.K_FINDINGS), "los avisos de capacidad no están en las capas de los avances")
        self.assertEqual(self.stale_operations(), set())

    def test_d_changing_a_swell_factor_leaves_only_the_tonnage_stale_and_recomputing_does_not_touch_the_geometry(self) -> None:
        """RF-022-25, ADR-0034 §4, P-8, CE-022-04: cambiar un K deja obsoleta **solo** ``res.advance_tonnage`` (con su causa, el parámetro; los avances, no) y «Recalcular lo obsoleto» repite **solo** esa: una
        operación nueva que sustituye a la anterior con las mismas entradas, **sin preparar los avances, sin calibrar ni cubicar** (ninguna llamada) y **sin tocar la geometría** (el registro y el hash de
        cada ``res_exc_`` y ``res_mdt_`` son los mismos); el esponjado, el estéril × K y el déficit cambian como corresponde (a mano y bit a bit con ``advance_tonnage``), las toneladas no."""
        case: Any = self
        advances_uid, tonnage_uid = self.created.operation_uid, self.stored.operation_uid
        unit = WASTE_UNIT.code
        key = params.swell_key(unit)
        was = case.figures_by_key(tonnage_uid)
        geometry = {name: (case.dataset(name).uid, case.dataset(name).content_sha256) for name, role in case.outputs(advances_uid) if role in ("advance_excavation", "advance_surface")}
        self.assertEqual(len(geometry), 8)
        old_rows = self.atn_rows(self.code)
        self.change_parameter(key, WASTE_UNIT.swell + 0.2)
        self.assertEqual(self.stale_causes(tonnage_uid), {(PARAMETER, key)})
        self.assertEqual(self.stale_causes(advances_uid), set(), "la geometría no depende de un K")
        self.assertEqual(self.stale_operations(), {tonnage_uid})
        self.assertEqual({name for name, _role in case.outputs(tonnage_uid)}, case.stale_outputs(tonnage_uid))
        self.assertEqual(case.stale_outputs(advances_uid), set())
        self.assertEqual(self.recompute_plan(), [(provenance.ADVANCE_TONNAGE,)])
        with (mock.patch.object(advance_store, "prepare_advances", wraps=advance_store.prepare_advances) as prepared,
              mock.patch.object(advance_recompute, "advance_calculate_steps", wraps=advance_recompute.advance_calculate_steps) as calculated,
              mock.patch.object(advance_run, "calibrate_plan_steps", wraps=advance_run.calibrate_plan_steps) as calibrated):
            (new,) = self.recompute_all()
        self.assertEqual((prepared.call_count, calculated.call_count, calibrated.call_count), (0, 0, 0), "no se prepara, ni se calibra, ni se cubica de nuevo")
        state = case.operation(new)
        self.assertEqual((state["op_type"], state["status"], state["supersedes_uid"]), (provenance.ADVANCE_TONNAGE, "done", tonnage_uid))
        self.assertEqual(case.operation(tonnage_uid)["superseded_by"], new)
        self.assertEqual(state["settings"], case.operation(tonnage_uid)["settings"])
        self.assertEqual(sorted(case.outputs(new)), sorted(case.outputs(tonnage_uid)))
        for name, (uid, digest) in geometry.items():
            self.assertEqual((case.dataset(name).uid, case.dataset(name).content_sha256), (uid, digest), f"{name} no se rehace")
        self.assertIsNone(case.operation(advances_uid)["superseded_by"])
        swell = {item.code: item.swell for item in pdata.COLUMN} | {unit: WASTE_UNIT.swell + 0.2}
        job = self.calc.prepared.job
        moved = {**job.params, key: WASTE_UNIT.swell + 0.2}
        wanted = advance_tonnage.advance_tonnage(advance_tonnage.volume_rows(self.calc.figures), job.column, moved, advance_figures.fill_capacities(job), plan=self.code,
                                                 period_names={item.code: item.shown for item in self.plan.periods})
        self.assertEqual(self.atn_rows(self.code), wanted.rows())
        now = case.figures_by_key(new)
        self.assertEqual(now, self.expected_figures(wanted, self.code))
        self.assertNotEqual(self.atn_rows(self.code), old_rows)
        hand = self.swollen_by_hand(self.code, swell)
        for period in PERIODS:
            tt.close(self, wanted.capacity.period(period).waste_swollen_m3, hand[period], what=f"esponjado de {period}")
        tonnes = [(k, v) for k, v in was.items() if k[0] in ("res.unit_t", "res.total_t", "res.useful_t")]
        self.assertTrue(tonnes)
        for scope_key, value in tonnes:
            self.assertEqual(now[scope_key], value, "las toneladas no dependen de un K")
        swollen = [k for k in was if k[0] in ("res.waste_swollen_m3", "res.deficit_m3")]
        self.assertTrue(any(now[k] != was[k] for k in swollen))
        self.assertEqual(self.stale_operations(), set())
        self.change_parameter(key, WASTE_UNIT.swell)
        self.recompute_all()

    def test_e_changing_a_density_leaves_both_operations_stale_and_recomputing_repeats_them_in_order(self) -> None:
        """RF-022-25, P-8, CE-022-04: la calibración usa densidades, así que cambiar una **deja obsoletas las dos** operaciones (los avances por el parámetro, las toneladas por el parámetro y por su
        tabla) y «Recalcular lo obsoleto» las rehace **en ese orden** (la de las toneladas lee la tabla nueva de los avances); las cifras de las toneladas son bit a bit las de calcular de nuevo
        desde cero con la densidad de hoy."""
        case: Any = self
        advances_uid = self.operation_ids(provenance.ADVANCES)[-1]
        tonnage_uid = self.operation_ids(provenance.ADVANCE_TONNAGE)[-1]
        unit = pdata.COLUMN[-1].code
        key = params.density_key(unit)
        self.change_density(key, pdata.COLUMN[-1].density_t_m3 + 0.05)
        self.assertIn((PARAMETER, key), self.stale_causes(advances_uid))
        self.assertIn((PARAMETER, key), self.stale_causes(tonnage_uid))
        self.assertEqual(self.stale_operations(), {advances_uid, tonnage_uid})
        self.assertEqual(self.recompute_plan(), [(provenance.ADVANCES,), (provenance.ADVANCE_TONNAGE,)], "dos unidades, en ese orden")
        wanted_calculation, wanted = self.oracle(self.plan, "density")
        news = self.recompute_all()
        self.assertEqual([case.operation(uid)["op_type"] for uid in news], [provenance.ADVANCES, provenance.ADVANCE_TONNAGE])
        new_advances, new_tonnage = news
        self.assertEqual((case.operation(new_tonnage)["supersedes_uid"], case.operation(new_advances)["supersedes_uid"]), (tonnage_uid, advances_uid))
        (consumed,) = self.rows("SELECT d.uid FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in' AND io.role = 'advances'", new_tonnage)
        (written,) = self.rows("SELECT d.uid FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' AND io.role = 'advances'", new_advances)
        self.assertEqual(consumed, written, "las toneladas nuevas leen la tabla nueva de los avances")
        self.assertEqual(case.figures_by_key(new_advances), wanted)
        self.assertEqual(case.figures_by_key(new_tonnage), self.expected_figures(wanted_calculation.tonnage, self.code))
        self.assertEqual(self.atn_rows(self.code), wanted_calculation.tonnage.rows())
        self.assertEqual(self.stale_operations(), set())
        self.change_density(key, pdata.COLUMN[-1].density_t_m3)
        self.recompute_all()

    # --- Congelar y reproducir ------------------------------------------------------------------------------------------------------------

    def reproduce_frozen(self) -> Any:
        return drain(reproduce.reproduce_steps(self.project, self.revision))

    def assert_tonnage_reproduced(self, report: Any, uid: str) -> None:
        case: Any = self
        mine = [check for check in report.outputs if check.operation_uid == uid]
        case.assertEqual([check.role for check in mine], ["advance_tonnage"])
        case.assertTrue(all(check.same for check in mine), [(check.role, check.name) for check in mine if not check.same])
        found = {(check.key, figures_mod.scope_json(check.scope)): check.reproduced for check in report.figures if check.operation_uid == uid}
        case.assertEqual(found, case.figures_by_key(uid), "las cifras de las toneladas, bit a bit")
        case.assertTrue(all(check.tolerance == provenance.FIGURE_TOLERANCE for check in report.figures if check.operation_uid == uid))

    def test_f_freezing_and_reproducing_gives_the_same_table_and_figures_and_what_is_frozen_does_not_change(self) -> None:
        """RF-022-25, RF-009-05, RF-009-07, RF-009-11, CE-022-04: congelar V01.r1 y reproducirla **sin proyecto** —con la tabla de los avances, la columna, el plan, la partida y las superficies declaradas y
        los parámetros congelados— da el **mismo hash** de ``res_atn_`` y **las mismas cifras bit a bit** dentro de la tolerancia del tipo, y no escribe nada; cambiar un K **después** deja obsoleta solo la
        operación de las toneladas, la rehace en V01.r2 y **lo congelado no cambia**: reproducirlo da otra vez lo mismo."""
        case: Any = self
        tonnage_uid = self.operation_ids(provenance.ADVANCE_TONNAGE)[-1]
        advances_uid = self.operation_ids(provenance.ADVANCES)[-1]
        self.clock.advance(minutes=1)
        type(self).revision = str(drain(freeze.freeze_steps(self.project, self.v1.uid, reason="Entrega con las toneladas")).frozen.uid)
        before = (files(case.root, skip=(), skip_dirs=("cache",)), change_counter(case.root), case.rows("SELECT uid, status FROM gb_operation ORDER BY rowid"))
        report = self.reproduce_frozen()
        case.assertEqual((files(case.root, skip=(), skip_dirs=("cache",)), change_counter(case.root), case.rows("SELECT uid, status FROM gb_operation ORDER BY rowid")), before, "no escribe nada")
        case.assertEqual(report.not_reproducible, ())
        self.assert_tonnage_reproduced(report, tonnage_uid)
        case.assertTrue(all(check.same for check in report.outputs if check.operation_uid == advances_uid))
        case.assertTrue(report.matches)
        frozen_figures = case.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ? ORDER BY key, scope", tonnage_uid)
        frozen_table = self.atn_rows(self.code)
        unit = WASTE_UNIT.code
        key = params.swell_key(unit)
        self.change_parameter(key, WASTE_UNIT.swell + 0.3)
        self.assertEqual(self.stale_causes(tonnage_uid), {(PARAMETER, key)})
        self.assertEqual(self.stale_operations(), {tonnage_uid})
        (new,) = self.recompute_all()
        state = case.operation(new)
        case.assertNotEqual(state["revision_uid"], case.operation(tonnage_uid)["revision_uid"], "la operación nueva es de la revisión abierta, no de la congelada")
        case.assertEqual(case.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ? ORDER BY key, scope", tonnage_uid), frozen_figures, "las cifras de lo congelado no cambian")
        case.assertNotEqual(self.atn_rows(self.code), frozen_table, "lo vivo sí tiene el K nuevo")
        self.assert_tonnage_reproduced(self.reproduce_frozen(), tonnage_uid)
        self.change_parameter(key, WASTE_UNIT.swell)
        self.recompute_all()
        case.assertEqual(self.stale_operations(), set())


class TwoPlansTest(TonnageCase):
    """RF-022-25, RF-009-11: **dos planes** en una versión, cada uno con sus toneladas encadenadas, no se pisan las cifras ni las tablas y se congelan y reproducen."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.content_readers())
        probe = cls.blank()
        cls.plan_one = probe.plan_of()
        cls.plan_two = probe.store(probe.derived(cls.plan_one, "Segundo plan", production_t=80000.0))
        cls.keep = create_tests.steps.tempfile.TemporaryDirectory(prefix="gbu-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.results = {}
        for label, plan in (("a", cls.plan_one), ("b", cls.plan_two)):
            calculation = advance_run.advance_calculate(probe.prepare(plan, restored=prep.dataset("restaurada_media")), directory=Path(cls.keep.name) / label)
            cls.clock.advance(minutes=1)
            cls.results[plan.code] = (calculation, drain(tonnage_op.create_with_tonnage_steps(cls.project, calculation)))

    def test_the_two_plans_keep_their_own_tables_and_figures(self) -> None:
        """RF-022-25: cada plan tiene su tabla ``res_atn_<código>`` (la de sus avances: bit a bit las de su cálculo) y sus cifras (el código del plan en su ámbito): las cifras vigentes de la versión
        (``core.provenance.lineage.figures_in``) son las de **los dos**."""
        lineage = import_geoblender("core.provenance.lineage")
        found = set()
        for code, (calculation, result) in self.results.items():
            self.assertIsNone(result.failure)
            self.assertEqual(self.atn_rows(code), calculation.tonnage.rows())
            self.assertEqual(self.figures_by_key(result.tonnage.operation_uid), self.expected_figures(calculation.tonnage, code))
            found.add(code)
        self.assertEqual(len(found), 2)
        self.assertNotEqual(self.atn_rows(self.plan_one.code), self.atn_rows(self.plan_two.code))
        with self.project.read() as conn:
            current = lineage.figures_in(conn, self.v1.uid)
        alive = {(item.key, figures_mod.scope_json(item.scope)) for item in current}
        for code, (calculation, _result) in self.results.items():
            self.assertLessEqual(set(self.expected_figures(calculation.tonnage, code)), alive, code)

    def test_freezing_and_reproducing_both_plans_gives_the_same_tables_and_figures(self) -> None:
        """RF-022-25, RF-009-11: congelada V01.r1 con los dos planes (y sus dos operaciones de cada uno), reproducirla sin proyecto da de **cada plan** el mismo hash de ``res_atn_`` y las mismas cifras;
        nada «no reproducible»."""
        self.clock.advance(minutes=1)
        revision = str(drain(freeze.freeze_steps(self.project, self.v1.uid, reason="Dos planes con toneladas")).frozen.uid)
        report = drain(reproduce.reproduce_steps(self.project, revision))
        self.assertEqual(report.not_reproducible, ())
        self.assertTrue(report.matches)
        for code, (_calculation, result) in self.results.items():
            uid = result.tonnage.operation_uid
            mine = [check for check in report.outputs if check.operation_uid == uid]
            self.assertEqual([check.role for check in mine], ["advance_tonnage"], code)
            self.assertTrue(all(check.same for check in mine), code)
            found = {(check.key, figures_mod.scope_json(check.scope)): check.reproduced for check in report.figures if check.operation_uid == uid}
            self.assertEqual(found, self.figures_by_key(uid), code)


class CancelTest(TonnageCase):
    """RF-022-29, RF-011-25: cancelar o fallar las toneladas no deja nada y **no deshace los avances**. **En orden** (``test_a`` a ``test_c``)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls.blank()
        cls.plan_a = probe.plan_of()
        cls.plan_b = probe.plan_of()
        cls.keep = create_tests.steps.tempfile.TemporaryDirectory(prefix="gbk-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.calc_a = advance_run.advance_calculate(probe.prepare(cls.plan_a, restored=prep.dataset("restaurada_media")), directory=Path(cls.keep.name) / "a")
        cls.calc_b = advance_run.advance_calculate(probe.prepare(cls.plan_b, restored=prep.dataset("restaurada_media")), directory=Path(cls.keep.name) / "b")
        cls.clock.advance(minutes=1)
        cls.created_a = advance_create.create_advances(cls.project, cls.calc_a)

    def tonnage_state(self) -> tuple[Any, ...]:
        """Lo que escribirían unas toneladas, salvo las filas de la operación: las tablas del GeoPackage, los ficheros, los datos y el número de cifras."""
        tables = tuple(sorted(row[0] for row in self.rows("SELECT name FROM sqlite_master WHERE type = 'table'")))
        names = tuple(self.rows("SELECT name, status, content_sha256 FROM gb_dataset ORDER BY name, status"))
        return tables, self.state()[2], names, self.rows("SELECT COUNT(*) FROM gb_figure")[0][0]

    def test_a_a_failure_in_the_tonnage_leaves_the_advances_and_says_so(self) -> None:
        """RF-022-29: si las toneladas fallan (aquí, la columna de materiales ya no se lee) **los avances siguen hechos** y el resultado dice qué falló (``failure``: el rechazo para la persona) y que
        faltan las toneladas (``tonnage`` vacío); la operación de las toneladas queda «fallida» sin salidas y no queda ni su tabla ni una cifra suya."""
        before = self.tonnage_state()
        self.clock.advance(minutes=1)
        with mock.patch.object(tonnage_op, "read_column", return_value=None):
            result = drain(tonnage_op.create_with_tonnage_steps(self.project, self.calc_b))
        self.assertIsNone(result.tonnage)
        self.assertIsInstance(result.failure, messages.ResError)
        self.assertEqual(result.failure.code, "res.materials_missing")
        self.assertEqual(self.operation(result.created.operation_uid)["status"], "done", "los avances no se deshacen")
        self.assertEqual(self.dataset(f"res_adv_{self.plan_b.code}").status.value, "current")
        (uid,) = self.operation_ids(provenance.ADVANCE_TONNAGE)
        self.assertEqual(self.operation(uid)["status"], "failed")
        self.assertEqual(self.outputs(uid), [])
        self.assertIsNone(self.record(f"res_atn_{self.plan_b.code}", self.v1))
        self.assertNotIn(f"res_atn_{self.plan_b.code}_v01", self.tonnage_state()[0])
        self.assertEqual(self.figures_of(uid), [])
        self.assertTrue(set(self.tonnage_state()[0]) > set(before[0]), "las tablas de los avances sí están")
        type(self).created_b = result.created

    def test_b_a_hard_failure_while_committing_leaves_nothing_of_the_tonnage(self) -> None:
        """RF-022-29, RF-011-25: un fallo del programa **al escribir** (aquí, la tabla) no deja ni la tabla ni una cifra ni un fichero de las toneladas, la operación queda «fallida» y el error sigue (no se
        traga); los avances, como estaban."""
        before = self.tonnage_state()
        self.clock.advance(minutes=1)
        with mock.patch.object(res_store.ResultWriter, "_write_table", side_effect=RuntimeError("disco lleno")), self.assertRaises(RuntimeError):
            drain(tonnage_op.chain_tonnage_steps(self.project, self.created_b))
        self.assertEqual(self.tonnage_state(), before)
        self.assertEqual([self.operation(uid)["status"] for uid in self.operation_ids(provenance.ADVANCE_TONNAGE)], ["failed", "failed"])
        self.assertEqual(self.operation(self.created_b.operation_uid)["status"], "done")

    def test_c_closing_the_steps_anywhere_leaves_nothing_and_the_operation_cancelled(self) -> None:
        """RF-022-29, RF-011-25: cerrar los pasos de las toneladas encadenadas **tras cada uno de varios pasos** (también antes del primero) no deja ni la tabla ``res_atn_``, ni una cifra, ni un fichero; la
        operación queda «cancelada» sin salidas (o no llegó a empezar) y los avances siguen hechos y vigentes; terminarlas después sale bien (nada estorba), con su tabla y sus cifras."""
        before = self.tonnage_state()
        advances = self.created_a.operation_uid
        stopped = 0
        count = 0
        while True:
            self.clock.advance(minutes=1)
            steps = tonnage_op.chain_tonnage_steps(self.project, self.created_a)
            try:
                for _ in range(count):
                    next(steps)
            except StopIteration:
                pass
            steps.close()
            if any(self.operation(uid)["status"] == "done" for uid in self.operation_ids(provenance.ADVANCE_TONNAGE)):
                break  # ya terminó: lo de antes de cerrar eran los pasos de verdad
            self.assertEqual(self.tonnage_state(), before, f"tras cerrar en el paso {count}")
            self.assertEqual(self.operation(advances)["status"], "done")
            if count:
                last = self.operation_ids(provenance.ADVANCE_TONNAGE)[-1]
                self.assertEqual((self.operation(last)["status"], self.outputs(last)), ("cancelled", []), f"paso {count}")
                stopped += 1
            count = count + 1 if count < 3 else count * 2
            self.assertLess(count, 5000)
        self.assertGreaterEqual(stopped, 4, "se cerró en varios pasos de verdad")
        (done,) = [uid for uid in self.operation_ids(provenance.ADVANCE_TONNAGE) if self.operation(uid)["status"] == "done"]
        self.assertEqual(self.outputs(done), [(f"res_atn_{self.plan_a.code}", "advance_tonnage")])
        self.assertTrue(self.atn_rows(self.plan_a.code))
        self.assertTrue(self.figures_of(done))


class AskAgainTest(TonnageCase):
    """RF-022-20, RF-022-22, RF-022-25 (A-8): volver a pedir las toneladas de unos avances ya creados (``request_tonnage_steps``: solo el código del plan y la versión) cuando las encadenadas fallaron
    o se cancelaron, o cuando un K las dejó obsoletas. **En orden** (``test_a`` a ``test_d``)."""

    plan: Any
    calc: Any

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.content_readers())
        probe = cls.blank()
        cls.plan = probe.plan_of()
        cls.keep = create_tests.steps.tempfile.TemporaryDirectory(prefix="gbq-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.calc = advance_run.advance_calculate(probe.prepare(cls.plan, restored=prep.dataset("restaurada_media")), directory=Path(cls.keep.name))
        cls.clock.advance(minutes=1)
        with mock.patch.object(tonnage_op, "read_column", return_value=None):  # las toneladas encadenadas fallan: los avances quedan hechos y sin toneladas
            cls.first = drain(tonnage_op.create_with_tonnage_steps(cls.project, cls.calc))
        cls.code = cls.plan.code

    def asked(self, **keywords: Any) -> Any:
        self.clock.advance(minutes=1)
        return drain(tonnage_op.request_tonnage_steps(self.project, self.code, version=self.v1.uid, **keywords))

    def test_a_asking_again_after_a_failure_gives_the_tonnage_of_the_calculation_with_the_settings_of_the_advances(self) -> None:
        """RF-022-25, A-8: tras un fallo de las encadenadas (sin toneladas, los avances hechos) bastan el código del plan y la versión: la operación nueva es de ``res.advance_tonnage`` con el nombre y la
        partida de **los avances** (de sus ajustes), no sustituye a nada (no había ninguna hecha), deja su tabla ``res_atn_`` con las filas del cálculo **bit a bit** y sus cifras CALCULADO; los avances
        no se tocan."""
        self.assertIsNone(self.first.tonnage)
        self.assertIsNone(self.record(f"res_atn_{self.code}", self.v1))
        advances = self.first.created.operation_uid
        before = (self.dataset(f"res_adv_{self.code}").uid, self.dataset(f"res_adv_{self.code}").content_sha256)
        stored = self.asked()
        self.assertEqual((stored.code, stored.name), (self.code, self.plan.shown))
        state = self.operation(stored.operation_uid)
        self.assertEqual((state["op_type"], state["status"], state["supersedes_uid"]), (provenance.ADVANCE_TONNAGE, "done", None))
        self.assertEqual((state["settings"]["code"], state["settings"]["name"], state["settings"]["start"]), (self.code, self.plan.shown, prep.dataset("partida")))
        self.assertEqual(self.outputs(stored.operation_uid), [(f"res_atn_{self.code}", "advance_tonnage")])
        self.assertEqual(self.atn_rows(self.code), self.calc.tonnage.rows())
        self.assertEqual(self.figures_by_key(stored.operation_uid), self.expected_figures(self.calc.tonnage, self.code))
        self.assertEqual(self.operation(advances)["status"], "done")
        self.assertEqual((self.dataset(f"res_adv_{self.code}").uid, self.dataset(f"res_adv_{self.code}").content_sha256), before, "los avances no se tocan")
        failed = [uid for uid in self.operation_ids(provenance.ADVANCE_TONNAGE) if self.operation(uid)["status"] == "failed"]
        self.assertEqual(len(failed), 1, "la fallida queda como estaba")

    def test_b_asking_again_after_a_swell_factor_changed_replaces_only_the_tonnage_and_leaves_the_geometry(self) -> None:
        """RF-022-25, P-8, A-8: con las toneladas hechas y un K cambiado (obsoletas), volver a pedirlas hace una operación nueva que **sustituye** a la anterior con los mismos ajustes, **sin preparar,
        calibrar ni cubicar** y sin tocar la geometría (el hash de cada ``res_exc_`` y ``res_mdt_``); lo que cambia es el esponjado, no las toneladas."""
        done = [uid for uid in self.operation_ids(provenance.ADVANCE_TONNAGE) if self.operation(uid)["status"] == "done"][-1]
        unit = WASTE_UNIT.code
        key = params.swell_key(unit)
        geometry = {name: (self.dataset(name).uid, self.dataset(name).content_sha256)
                    for name, role in self.outputs(self.first.created.operation_uid) if role in ("advance_excavation", "advance_surface")}
        was = self.figures_by_key(done)
        self.change_parameter(key, WASTE_UNIT.swell + 0.2)
        self.assertEqual(self.stale_causes(done), {(PARAMETER, key)})
        with (mock.patch.object(advance_store, "prepare_advances", wraps=advance_store.prepare_advances) as prepared,
              mock.patch.object(advance_run, "calibrate_plan_steps", wraps=advance_run.calibrate_plan_steps) as calibrated):
            stored = self.asked()
        self.assertEqual((prepared.call_count, calibrated.call_count), (0, 0))
        state = self.operation(stored.operation_uid)
        self.assertEqual((state["status"], state["supersedes_uid"]), ("done", done))
        self.assertEqual(self.operation(done)["superseded_by"], stored.operation_uid)
        self.assertEqual(self.stale_operations(), set())
        for name, (uid, digest) in geometry.items():
            self.assertEqual((self.dataset(name).uid, self.dataset(name).content_sha256), (uid, digest), f"{name} no se rehace")
        now = self.figures_by_key(stored.operation_uid)
        for scope_key, value in [(k, v) for k, v in was.items() if k[0] in ("res.unit_t", "res.total_t", "res.useful_t")]:
            self.assertEqual(now[scope_key], value, "las toneladas no dependen de un K")
        self.assertTrue(any(now[k] != was[k] for k in was if k[0] in ("res.waste_swollen_m3", "res.deficit_m3")))
        self.change_parameter(key, WASTE_UNIT.swell)
        self.recompute_all()  # el K vuelve a lo que era: las toneladas con el K movido quedan obsoletas y se rehacen, para que la siguiente prueba parta sin nada obsoleto

    def test_c_a_plan_without_advances_in_the_version_is_rejected_when_asking_and_nothing_is_started(self) -> None:
        """RF-022-25, UI-09, A-8: un plan sin avances creados en la versión (o una versión que no existe) se rechaza **al pedirlo**, con el plan, sin empezar ninguna operación ni escribir nada."""
        before = (self.operation_ids(provenance.ADVANCE_TONNAGE), self.rows("SELECT COUNT(*) FROM gb_figure"))
        with self.assertRaises(messages.ResError) as caught:
            tonnage_op.request_tonnage_steps(self.project, "no_existe", version=self.v1.uid)
        self.assertEqual(caught.exception.code, "res.advance_not_created")
        self.assertIn("no_existe", caught.exception.text)
        self.assertIn("«Avances por periodo…»", caught.exception.text)
        self.assertNotIn("{", caught.exception.text)
        with self.assertRaises(Exception):
            tonnage_op.request_tonnage_steps(self.project, self.code, version="no-hay-version")
        self.assertEqual((self.operation_ids(provenance.ADVANCE_TONNAGE), self.rows("SELECT COUNT(*) FROM gb_figure")), before)

    def test_d_closing_the_steps_leaves_nothing_and_the_operation_cancelled(self) -> None:
        """RF-022-29, RF-011-25, A-8: cerrar los pasos de volver a pedir las toneladas a la mitad no deja ni tabla ni cifra nuevas, la operación queda «cancelada» y las toneladas hechas siguen
        vigentes; no se hace nada hasta el primer paso."""
        self.clock.advance(minutes=1)
        before = (self.operation_ids(provenance.ADVANCE_TONNAGE), self.dataset(f"res_atn_{self.code}").uid, self.rows("SELECT COUNT(*) FROM gb_figure"))
        steps = tonnage_op.request_tonnage_steps(self.project, self.code, version=self.v1.uid)
        self.assertEqual(self.operation_ids(provenance.ADVANCE_TONNAGE), before[0], "nada hasta el primer paso")
        next(steps)
        next(steps)
        steps.close()
        after = self.operation_ids(provenance.ADVANCE_TONNAGE)
        self.assertEqual(len(after), len(before[0]) + 1)
        self.assertEqual(self.operation(after[-1])["status"], "cancelled")
        self.assertEqual(self.outputs(after[-1]), [])
        self.assertEqual((self.dataset(f"res_atn_{self.code}").uid, self.rows("SELECT COUNT(*) FROM gb_figure")), before[1:])


if __name__ == "__main__":
    unittest.main()
