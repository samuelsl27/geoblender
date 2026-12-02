# SPDX-License-Identifier: GPL-3.0-or-later
"""Recalcular y reproducir el balance de tierras, la cascada con un K y la hipótesis que lo cierra, con el proyecto (spec 031, T22; HU-031-2; RF-031-13 y RF-031-14; RF-008-26; RF-009-11; RF-015-16;
plan 031 §5.2.3, §5.3.2 y §5.4 A12; P-13; P-15: lo que monta un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

Sobre el proyecto de los destinos de ``milestone_balance_create`` (dos escombreras exteriores encadenadas y un relleno de hueco de dos periodos, la columna con sus K, tres cubicaciones por unidades y el plan del
balance), con ``res.balance`` registrado con su función **real** de recalcular y la de reproducir; lo puro (lo anotado, la hipótesis, el resumen, el contrato de lo que lee) está en ``test_balance_recompute``:

- **Recalcular** (:class:`RecomputeTest`, en orden): repetir sin cambiar nada da una operación nueva que sustituye a la anterior con la **misma tabla bit a bit** y las mismas cifras, sin escribir ningún parámetro;
  **cambiar un K deja obsoleto solo el balance** (con su causa) y **no la operación de ningún destino**, «Recalcular lo obsoleto» lo repite y lo congelado (``V01.r1``) no cambia; un K que **cierra** el balance
  (o que lo abre, al revés) da ``res.balance_closed_by_hypothesis`` con el valor anterior, el nuevo, el efecto (m³) y el motivo y el tipo del cambio, y uno que no cruza el 0, no; cambiar un ajuste, una
  apertura o la cubicación de un periodo deja obsoleto el balance, y el destino que cambia (la curva) deja obsoletos el destino y el balance **en ese orden**; con la curva de un destino obsoleta,
  recalcular el balance se rechaza (``res.balance_curve_missing``) sin tocar nada; cerrar los pasos a mitad deja la operación vigente donde estaba.
- **Reproducir** (:class:`ReproduceTest`, RF-009-11): ``V01.r1`` congelada con un balance por cubicaciones y otro por un plan de avances de la 022 se reproduce **sin proyecto** con la misma tabla y las mismas
  cifras, sin escribir nada.
"""

from __future__ import annotations

import dataclasses
import json
import unittest
from typing import Any, ClassVar
from unittest import mock

from tests.support import dump_data as dd
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.versions_fixtures import change_counter, files
from tests.unit.design.milestone_dump_recompute import KEY, finish_steps
from tests.unit.reserves import milestone_balance_create as mbc
from tests.unit.reserves.milestone_balance_create import CODE, FIRST, HOLE_DUMP, PERIODS, SECOND, SOURCES, SURPLUS_M3, SWELL, USER, BalanceCase

advance_figures = import_geoblender("reserves.advance_figures")
design_provenance = import_geoblender("design.provenance")
balance_plan_store = import_geoblender("reserves.balance_plan_store")
balance_store = import_geoblender("reserves.balance_store")
core_ops = import_geoblender("core.provenance.operations")
core_params = import_geoblender("core.params")
messages = import_geoblender("reserves.messages")
freeze = import_geoblender("core.versions.freeze")
model = import_geoblender("reserves.balance_model")
params_module = import_geoblender("reserves.params")
plan_store = import_geoblender("reserves.plan_store")
provenance = import_geoblender("reserves.provenance")
recompute_mod = import_geoblender("core.provenance.recompute")
reproduce_mod = import_geoblender("core.versions.reproduce")
res_store = import_geoblender("reserves.store")
table_module = import_geoblender("reserves.table")

DUMP_STAGES = "des.dump"
CLOSING_REASON = "Se adopta el esponjado del ensayo de campo de 2026"


def recompute_balance(request: Any) -> Any:
    """Lo que registra ``bl`` como función de recálculo de ``res.balance``: lleva los pasos hasta el final."""
    handle, work = res_store.recompute_run(request)
    finish_steps(work)
    return handle


class RecomputeCase(BalanceCase):
    """Lo de ``BalanceCase`` con ``res.balance`` registrado con su función **real** de recalcular."""

    @classmethod
    def res_functions(cls) -> Any:
        return {"res.balance": recompute_balance}

    def current_balance(self, code: str = CODE) -> str:
        """El uid de la operación ``res.balance`` vigente (hecha y sin sustituir) del plan ``code``."""
        found = [uid for (uid, settings) in self.query("SELECT uid, settings FROM gb_operation WHERE op_type = 'res.balance' AND status = 'done' AND superseded_by IS NULL ORDER BY rowid")
                 if json.loads(settings)["code"] == code]
        self.assertEqual(len(found), 1, found)
        return str(found[0])

    def dump_operations(self) -> list[tuple[Any, ...]]:
        return self.query("SELECT uid, status, superseded_by FROM gb_operation WHERE op_type = 'des.dump' ORDER BY rowid")

    def request_for(self, uid: str) -> Any:
        ((op_type, settings),) = self.query("SELECT op_type, settings FROM gb_operation WHERE uid = ?", uid)
        return recompute_mod.RecomputeRequest(self.project, uid, op_type, json.loads(settings), (), (), version=self.v1.uid)

    def settings_of(self, uid: str) -> str:
        return str(self.query("SELECT settings FROM gb_operation WHERE uid = ?", uid)[0][0])

    def supersedes(self, uid: str) -> list[tuple[Any, ...]]:
        return self.query("SELECT supersedes_uid, status FROM gb_operation WHERE uid = ?", uid)

    def hashes_of(self, uid: str) -> list[str]:
        return [str(row[0]) for row in self.query(
            "SELECT d.content_sha256 FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' "
            "AND io.item_kind = 'dataset' ORDER BY io.fid", uid)]

    def figures_stored(self, uid: str) -> list[tuple[str, float, str]]:
        return [(key, value, scope) for key, scope, value in self.query("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ? ORDER BY fid", uid)]

    def change_k(self, unit: str, value: float, *, reason: str, kind: str | None = None) -> None:
        """Cambia el K de ``unit`` (un parámetro **del proyecto**, como los dejó ``write_column``) con su motivo."""
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            options: dict[str, Any] = {} if kind is None else {"kind": kind}
            core_params.ParameterStore(self.project).change(conn, params_module.swell_key(unit), value=value, source="prueba de recalcular (T22)", source_kind="person", decided_by=USER,
                                                            reason=reason, **options)

    def change_dump(self, code: str, name: str, value: float) -> None:
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, f"des.dump.{code.lower().replace('-', '_')}.{name}", value=value, source="prueba de recalcular (T22)", source_kind="person",
                                                            decided_by=USER, reason="Se cambia un parámetro del destino", version=self.v1.uid)

    def rewrite_cubication(self, period: str, volumes: dict[str, float], *, recompute: bool = True) -> None:
        """Otra cubicación por unidades del periodo ``period`` (una operación ``res.volume`` que sustituye a la anterior con el mismo nombre) y, con ``recompute``, recalcula lo obsoleto (el balance, sin cruzar ningún
        K: sin hipótesis)."""
        previous = res_store.previous_operation(self.project, provenance.VOLUME, SOURCES[period], version=self.v1.uid)
        self.clock.advance(minutes=1)
        handle = core_ops.begin_operation(self.project, provenance.VOLUME, settings={"name": SOURCES[period], "units": True}, executor="blender", version=self.v1.uid, supersedes=previous)
        with res_store.ResultWriter(self.project, handle) as out:
            out.table(provenance.VOLUMES, SOURCES[period], mbc.period_rows(volumes))
            out.commit(message=f"Cubicación de {period} con otros volúmenes")
        self.volumes[period] = dict(volumes)
        if recompute:
            self.clock.advance(minutes=1)
            self.recompute_all()

    def recompute_all(self) -> list[str]:
        outcome = finish_steps(recompute_mod.recompute_steps(self.project))
        self.assertEqual([result.status for result in outcome.results], [recompute_mod.UnitStatus.DONE] * len(outcome.results), [result for result in outcome.results])
        return [str(uid) for result in outcome.results for uid in result.operations]

    def recompute_one(self, uid: str) -> Any:
        self.clock.advance(minutes=1)
        handle, work = res_store.recompute_run(self.request_for(uid))
        return handle, finish_steps(work)

    @staticmethod
    def value(rows: Any, period: str, quantity: str, *, cumulative: bool = False, dump: str | None = None, unit: str | None = None) -> float | None:
        (row,) = [item for item in rows if (item.period, item.cumulative, item.dump, item.unit, item.quantity) == (period, cumulative, dump, unit, quantity)]
        return row.value  # type: ignore[no-any-return]

    def hand_with(self, swell: dict[str, float]) -> Any:
        """El balance a mano con los K de ``swell`` (los que no se dicen, los de ``SWELL``) y las cubicaciones de hoy (``self.volumes``)."""
        case = self.hand()
        units = tuple(dataclasses.replace(unit, swell=swell.get(unit.code, unit.swell), in_situ_m3=tuple(self.volumes[period].get(unit.code, 0.0) for period in PERIODS)) for unit in case.units)
        return dataclasses.replace(case, units=units)

    def hand_deficit(self, swell: dict[str, float]) -> float:
        return dd.hand_place(self.hand_with(swell)).periods[-1].carry_m3  # type: ignore[no-any-return]


class RecomputeTest(RecomputeCase):
    """RF-031-13, RF-031-14, RF-008-26, RF-015-16: recalcular el balance, la cascada con un K y la hipótesis. **En orden** (``test_a`` en adelante)."""

    stored: ClassVar[Any]
    frozen_revision: ClassVar[str]
    swell: ClassVar[dict[str, float]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.stored = balance_store.create_balance(cls.project, cls.calculated(cls), decided_by=USER)
        cls.swell = dict(SWELL)
        cls.clock.advance(minutes=1)

    def test_a_recomputing_without_changing_anything_gives_the_same_table_bit_by_bit_and_writes_no_parameter(self) -> None:
        """RF-031-13, RF-008-26: «Recalcular» sin cambiar nada es una operación nueva que sustituye a la anterior con los mismos ajustes, **la misma tabla bit a bit**, las mismas entradas y cifras; no escribe
        ningún parámetro; es la vigente y está al día, y **no toca la operación de ningún destino**."""
        old = self.current_balance()
        parameters = self.query("SELECT key, scope, value, rev FROM gb_parameter ORDER BY rowid")
        before = (self.hashes_of(old), self.figures_stored(old), self.settings_of(old), set(self.inputs(old)), self.dump_operations())
        handle, stored = self.recompute_one(old)
        new = str(handle.uid)
        self.assertEqual(self.supersedes(new), [(old, "done")])
        self.assertEqual((str(stored.operation_uid), self.current_balance()), (new, new))
        self.assertEqual(self.hashes_of(new), before[0], "lo recalculado es igual bit a bit")
        self.assertEqual(self.rows_of(new), self.rows_of(old))
        self.assertEqual(self.figures_stored(new), before[1])
        self.assertEqual(self.settings_of(new), before[2])
        self.assertEqual(set(self.inputs(new)), before[3])
        self.assertEqual(self.dump_operations(), before[4], "ninguna operación de un destino se toca")
        self.assertEqual(self.query("SELECT key, scope, value, rev FROM gb_parameter ORDER BY rowid"), parameters, "recalcular no escribe ningún parámetro")
        self.assertEqual((self.stale_causes(new), self.recompute_plan()), (set(), []))
        self.assertEqual(stored.hypotheses, (), "nada cambió: ninguna hipótesis")
        self.assertEqual([item.code for item in stored.findings], [item.code for item in self.stored.findings])

    def test_b_a_k_makes_only_the_balance_stale_and_recomputing_repeats_it_without_touching_the_dumps(self) -> None:
        """RF-031-13, RF-015-16, RF-008-26: cambiar un K (sin cruzar el 0: sigue habiendo déficit) deja obsoleto **solo el balance** con su causa y **ninguna operación de un destino**; el plan de «Recalcular lo obsoleto» es
        la operación del balance; la nueva lee el K nuevo (el cálculo a mano con ese K) y la curva de cada destino queda como estaba."""
        old = self.current_balance()
        old_hashes = self.hashes_of(old)
        dumps = self.dump_operations()
        curves = {name: self.record(name, self.v1).content_sha256 for name in ("des_dcc_dmp_001", "des_dcc_dmp_002", "des_dcc_dmp_003")}
        self.change_k("u2", 1.36, reason="Se ajusta el K de la unidad 2")
        self.swell["u2"] = 1.36
        self.assertEqual(self.stale_causes(old), {("parameter_changed", params_module.swell_key("u2"))})
        for uid, _status, _superseded in dumps:
            self.assertEqual(self.stale_causes(uid), set(), "el destino no lee ningún K: su operación no queda obsoleta")
        self.assertEqual(self.recompute_plan(), [(provenance.BALANCE,)])
        self.clock.advance(minutes=1)
        (made,) = self.recompute_all()
        self.assertEqual(self.supersedes(made), [(old, "done")])
        self.assertEqual((self.current_balance(), self.stale_causes(made), self.recompute_plan()), (made, set(), []))
        self.assertEqual(self.dump_operations(), dumps, "la operación de ningún destino cambia")
        self.assertEqual({name: self.record(name, self.v1).content_sha256 for name in curves}, curves, "su curva no cambia de contenido")
        rows = self.rows_of(made)
        hand = dd.hand_place(self.hand_with(self.swell))
        carry = self.value(rows, "mar", "deficit_m3", cumulative=True)
        self.assertAlmostEqual(carry, hand.periods[-1].carry_m3, delta=1e-6 * max(hand.periods[-1].carry_m3, 1.0))
        self.assertNotEqual(self.hashes_of(made), old_hashes, "el K nuevo cambia la tabla")
        stored = balance_store.balance_calculate(self.prepared())
        self.assertEqual(rows, stored.rows, "recalcular da lo que da calcular de nuevo")
        message = str(self.query("SELECT message FROM gb_operation WHERE uid = ?", made)[0][0])
        self.assertNotIn("hipótesis", message, "sigue habiendo déficit: ninguna hipótesis cierra el balance")

    def test_c_a_k_that_closes_the_balance_says_the_old_value_the_new_one_the_effect_the_reason_and_the_kind(self) -> None:
        """RF-031-14: un K que baja y hace pasar el balance de déficit a cierre da, al recalcular, ``res.balance_closed_by_hypothesis`` **el primero** de sus avisos, con el parámetro por su nombre, el valor anterior,
        el nuevo y el efecto (el cálculo a mano) y, en el resumen y en el resultado, el motivo y el tipo del cambio del historial; el resumen lo dice en los dos idiomas; **no impide recalcular**."""
        self.rewrite_cubication("mar", {"u1": 0.0, "u2": 0.0})  # marzo sin estéril: con los destinos llenos tras ``ene``, lo único que puede cerrar el balance es que ``ene`` quepa (un K no baja de 1)
        old = self.current_balance()
        before = self.hand_deficit(self.swell)
        self.assertGreater(before, 0.0, "antes, el balance tiene déficit")
        wanted = {"u2": 1.0}
        if self.hand_deficit({**self.swell, **wanted}) > 0.0:
            wanted = {"u1": 1.0, "u2": 1.0}
        self.assertEqual(self.hand_deficit({**self.swell, **wanted}), 0.0, "con esos K el estéril cabe")
        previous = dict(self.swell)
        for unit, value in wanted.items():
            self.change_k(unit, value, reason=CLOSING_REASON, kind="ADOPTADO")
            self.swell[unit] = value
        self.assertEqual(self.recompute_plan(), [(provenance.BALANCE,)])
        handle, stored = self.recompute_one(old)
        found = stored.hypotheses
        self.assertEqual(sorted(item.finding.key for item in found), sorted(params_module.swell_key(unit) for unit in wanted))
        for item in found:
            unit = item.finding.key.removeprefix("res.unit.").removesuffix(".swell")
            self.assertEqual((item.finding.direction, item.finding.previous, item.finding.new), ("closed", previous[unit], wanted[unit]))
            self.assertGreater(item.finding.effect_m3, 0.0)
            self.assertEqual((item.kind, item.reason, item.decided_by), ("ADOPTADO", CLOSING_REASON, USER))
        if len(wanted) == 1:  # un solo parámetro: el efecto es lo que dejó de sobrar, contra el cálculo a mano
            self.assertAlmostEqual(found[0].finding.effect_m3, before, delta=1e-6 * before)
        first = stored.findings[0]
        self.assertEqual(first.code, "res.balance_closed_by_hypothesis")
        self.assertEqual([item.code for item in stored.findings[:len(found)]], ["res.balance_closed_by_hypothesis"] * len(found))
        self.assertGreater(len(stored.findings), len(found), "los avisos del balance siguen detrás")
        message = str(self.query("SELECT message FROM gb_operation WHERE uid = ?", str(handle.uid))[0][0])
        self.assertEqual(message, stored.message)
        for needed in ("hipótesis", "Esponjado (K) de", CLOSING_REASON, "ADOPTADO", USER):
            self.assertIn(needed, message)
        english = stored.calculation.outcome.summary("en")
        self.assertIn("hypothesis", english)
        self.assertIn(CLOSING_REASON, english)
        for text in (message, english):
            self.assertNotIn("res.unit", text)
            self.assertNotIn("{", text)
        self.assertEqual(self.value(self.rows_of(str(handle.uid)), "mar", "deficit_m3", cumulative=True), 0.0)
        self.assertEqual(self.supersedes(str(handle.uid)), [(old, "done")])

    def test_d_the_k_back_opens_the_balance_the_other_way_round(self) -> None:
        """RF-031-14 «o al revés»: devolver el K a lo que era vuelve a abrir el déficit: ``res.balance_opened_by_hypothesis`` con el efecto negativo y el motivo de ese cambio."""
        old = self.current_balance()
        for unit, value in SWELL.items():
            if self.swell[unit] != value:
                self.change_k(unit, value, reason="Se vuelve al esponjado del proyecto", kind="HIPÓTESIS")
                self.swell[unit] = value
        _handle, stored = self.recompute_one(old)
        self.assertTrue(stored.hypotheses)
        for item in stored.hypotheses:
            self.assertEqual((item.finding.direction, item.reason, item.kind), ("opened", "Se vuelve al esponjado del proyecto", "HIPÓTESIS"))
            self.assertLess(item.finding.effect_m3, 0.0)
        self.assertEqual(stored.findings[0].code, "res.balance_opened_by_hypothesis")
        self.assertGreater(self.value(self.rows_of(stored.operation_uid), "mar", "deficit_m3", cumulative=True), 0.0)

    def test_e_freezing_and_changing_a_k_leaves_what_is_frozen_as_it_was(self) -> None:
        """RF-031-13 (sin cambiar lo congelado), RF-009-11: congelar V01 con el balance vigente (``V01.r1``), cambiar un K y recalcular **no cambia nada de lo congelado** (los datos de la revisión congelada y su
        procedencia); el balance de la revisión abierta sí cambia."""
        frozen_uid = self.current_balance()
        self.clock.advance(minutes=1)
        revision = str(finish_steps(freeze.freeze_steps(self.project, self.v1.uid, reason="Entrega del balance")).frozen.uid)
        type(self).frozen_revision = revision
        what = ("SELECT io.operation_uid, io.role, io.direction, io.content_sha256 FROM gb_operation_io AS io JOIN gb_operation AS o ON o.uid = io.operation_uid WHERE o.revision_uid = ? "
                "ORDER BY io.fid")
        before = self.query(what, revision)
        self.assertTrue(before)
        frozen_hashes = self.hashes_of(frozen_uid)
        self.change_k("u1", 1.25, reason="Se ajusta el K de la unidad 1 tras congelar")
        self.swell["u1"] = 1.25
        self.assertTrue(self.stale_causes(frozen_uid) or self.stale_causes(self.current_balance()))
        self.clock.advance(minutes=1)
        (made,) = self.recompute_all()
        self.assertNotEqual(self.hashes_of(made), frozen_hashes)
        after = self.query(what, revision)
        self.assertEqual(after, before, "lo congelado no cambia")
        self.assertEqual(self.query("SELECT status, superseded_by FROM gb_operation WHERE uid = ?", frozen_uid), [("done", made)], "la anterior queda como historia, sustituida por la nueva")

    def test_f_changing_an_adjustment_an_opening_or_a_cubication_leaves_the_balance_stale_and_recomputing_reads_them(self) -> None:
        """RF-031-13: cambiar un ajuste del plan (un parámetro), una apertura (una tabla del plan) o la cubicación de un periodo deja obsoleto el balance con su causa y recalcular lee lo de hoy: la tabla es la que da
        calcular de nuevo."""
        declaration = plan_store.Declaration(source="Valores sintéticos de prueba", decided_by=USER, reason="Se cambia el ajuste", source_kind="document", kind="HIPÓTESIS", version=self.v1.code)
        # (1) un ajuste
        plan = dataclasses.replace(self.plan, adjustments=(model.Adjustment("ene", 2000.0, None),))
        self.clock.advance(minutes=1)
        balance_plan_store.edit_balance(self.project, plan, declaration)
        old = self.current_balance()
        self.assertEqual(self.stale_causes(old), {("parameter_changed", params_module.balance_key(CODE, "ene", "surplus_m3"))})
        self.assertEqual(self.recompute_plan(), [(provenance.BALANCE,)])
        self.clock.advance(minutes=1)
        (made,) = self.recompute_all()
        self.assertEqual(self.value(self.rows_of(made), "ene", "surplus_m3"), 2000.0)
        # (2) una apertura: el segundo destino ya no se abre en marzo
        openings = tuple(item for item in self.plan.openings if (item.period, item.dump) != ("mar", SECOND))
        self.clock.advance(minutes=1)
        balance_plan_store.edit_balance(self.project, dataclasses.replace(plan, openings=openings), declaration)
        self.assertEqual({kind for kind, _name in self.stale_causes(made)}, {"dataset_changed"})
        self.assertIn(("dataset_changed", balance_plan_store.OPEN_TABLE), self.stale_causes(made))
        self.clock.advance(minutes=1)
        (second,) = self.recompute_all()
        rows = self.rows_of(second)
        self.assertEqual(rows, balance_store.balance_calculate(self.prepared()).rows)
        self.assertFalse([row for row in rows if (row.period, row.dump, row.quantity) == ("mar", SECOND, "placed_m3") and row.value], "en marzo el segundo destino ya no recibe nada")
        # (3) la cubicación de un periodo
        self.rewrite_cubication("mar", {"u1": 1000.0, "u2": 1500.0}, recompute=False)
        self.assertIn(("dataset_changed", provenance.dataset_name(provenance.VOLUMES, SOURCES["mar"])), self.stale_causes(second))
        self.clock.advance(minutes=1)
        (third,) = self.recompute_all()
        self.assertEqual(self.value(self.rows_of(third), "mar", "insitu_m3", unit="u1"), 1000.0)
        self.assertEqual(self.rows_of(third), balance_store.balance_calculate(self.prepared()).rows)
        self.assertEqual((self.stale_causes(third), self.recompute_plan()), (set(), []))

    def test_g_a_dump_that_changes_leaves_the_dump_and_the_balance_stale_and_they_are_recomputed_in_order(self) -> None:
        """RF-031-13, RF-015-16, RF-008-26: cambiar un parámetro de un destino (el derrame) deja obsoletos **el destino y el balance** (lee su curva); con la curva obsoleta, recalcular el balance **se rechaza**
        (``res.balance_curve_missing``) sin escribir nada y deja la vigente donde estaba; «Recalcular lo obsoleto» los rehace **en orden** —el destino y después el balance— y el balance lee la curva nueva."""
        old = self.current_balance()
        before_curve = self.record("des_dcc_dmp_002", self.v1).content_sha256
        self.change_dump(SECOND, "spill_m", 4.0)
        self.assertTrue(self.stale_causes(old), "el balance depende de la curva del destino que cambia")
        plan = self.recompute_plan()
        self.assertEqual(plan, [(design_provenance.DUMP,), (provenance.BALANCE,)])
        state = (self.state(), self.disk())
        with self.assertRaises(Exception) as caught:
            res_store.recompute_run(self.request_for(old))
        self.assertEqual(caught.exception.code, "res.balance_curve_missing")  # type: ignore[attr-defined]
        self.assertEqual((self.state(), self.disk()), state, "el rechazo no escribe nada")
        self.assertEqual(self.current_balance(), old)
        self.clock.advance(minutes=1)
        made = self.recompute_all()
        self.assertEqual(self.query("SELECT op_type FROM gb_operation WHERE uid = ?", made[0]), [(design_provenance.DUMP,)])
        self.assertEqual(self.query("SELECT op_type FROM gb_operation WHERE uid = ?", made[-1]), [(provenance.BALANCE,)])
        self.assertNotEqual(self.record("des_dcc_dmp_002", self.v1).content_sha256, before_curve)
        rows = self.rows_of(self.current_balance())
        capacity = self.value(rows, "mar", "capacity_m3", dump=SECOND)
        self.assertEqual(capacity, balance_store.balance_calculate(self.prepared()).prepared.job.capacity(SECOND).capacity_m3, "el balance lee la curva nueva")
        self.assertEqual((self.stale_causes(self.current_balance()), self.recompute_plan()), (set(), []))

    def test_h_closing_the_steps_halfway_leaves_the_current_operation_where_it_was(self) -> None:
        """RF-015-29 (Esc): cerrar los pasos de recalcular a mitad deja la operación vigente y su tabla como estaban y la nueva no queda «hecha»."""
        if self.recompute_plan():
            self.recompute_all()
        old = self.current_balance()
        hashes = self.hashes_of(old)
        self.clock.advance(minutes=1)
        counter = change_counter(self.root)
        handle, work = res_store.recompute_run(self.request_for(old))
        next(work)
        next(work)
        work.close()
        self.assertEqual((self.current_balance(), self.hashes_of(old)), (old, hashes))
        self.assertNotIn(self.query("SELECT status FROM gb_operation WHERE uid = ?", str(handle.uid))[0][0], ("running", "done"))
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_dataset WHERE operation_uid = ?", str(handle.uid)), [(0,)])
        self.assertGreaterEqual(change_counter(self.root) - counter, 0)

    def test_i_what_changed_between_preparing_and_starting_is_refused_and_leaves_the_current_operation(self) -> None:
        """RF-031-13, RF-015-29 (nada a medias): si un dato leído al preparar no es el que anota la operación al empezar (otra persona lo cambió), el recálculo se rechaza al avanzar con
        ``res.balance_not_creatable`` que nombra el dato; la vigente sigue donde estaba y la nueva no queda hecha."""
        old = self.current_balance()
        hashes = self.hashes_of(old)
        original = balance_store.prepare_balance

        def forged(*args: Any, **kwargs: Any) -> Any:
            found = original(*args, **kwargs)
            return dataclasses.replace(found, seen={**found.seen, provenance.MATERIALS: "0" * 64})

        self.clock.advance(minutes=1)
        with mock.patch.object(balance_store, "prepare_balance", forged):
            handle, work = res_store.recompute_run(self.request_for(old))
            with self.assertRaises(messages.ResError) as caught:
                finish_steps(work)
        self.assertEqual(caught.exception.code, "res.balance_not_creatable")
        self.assertIn(provenance.MATERIALS, caught.exception.text_in("es"))
        self.assertEqual((self.current_balance(), self.hashes_of(old)), (old, hashes))
        self.assertNotIn(self.query("SELECT status FROM gb_operation WHERE uid = ?", str(handle.uid))[0][0], ("running", "done"))


class ReproduceTest(RecomputeCase):
    """RF-009-11, RF-031-13, RF-031-19: los balances de V01 congelados en ``V01.r1`` y reproducidos **sin proyecto**: uno con las cubicaciones declaradas y otro con un plan de avances de la 022."""

    revision: ClassVar[str]
    balances: ClassVar[dict[str, str]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        rows = []
        for period in PERIODS:
            for unit, volume in cls.volumes[period].items():
                rows.append(advance_figures.AdvanceRow(period, advance_figures.ALL_FRONTS, table_module.row("volume_m3", volume, unit=unit)))
            rows.append(advance_figures.AdvanceRow(period, advance_figures.ALL_FRONTS, table_module.row("volume_m3", 99999.0, unit="fin")))
        cls.clock.advance(minutes=1)
        handle = core_ops.begin_operation(cls.project, provenance.ADVANCES, settings={"code": "plan_022", "name": "Plan de avances"}, executor="blender", version=cls.v1.uid)
        with res_store.ResultWriter(cls.project, handle) as out:
            work = out.advance_table_steps("Plan de avances", rows)
            while True:
                try:
                    next(work)
                except StopIteration:
                    break
            out.commit(message="Avances sintéticos de la prueba")
        cls.make_plan("plan_b", "advances")
        cls.balances = {}
        for code in (CODE, "plan_b"):
            cls.clock.advance(minutes=1)
            cls.balances[code] = balance_store.create_balance(cls.project, cls.calculated(cls, code), decided_by=USER).operation_uid
        cls.clock.advance(minutes=1)
        cls.revision = str(finish_steps(freeze.freeze_steps(cls.project, cls.v1.uid, reason="Entrega del balance")).frozen.uid)
        cls.clock.advance(minutes=1)

    def test_a_reproducing_the_frozen_revision_gives_the_same_table_and_figures_without_writing(self) -> None:
        """RF-009-11, RF-031-13: reproducir ``V01.r1`` —sin proyecto, desde las tablas del plan, las cubicaciones o el plan de avances, la columna, las curvas de los destinos y los parámetros congelados— da de
        cada balance **la misma tabla** (el mismo hash) y **las mismas cifras**, sin escribir nada en el proyecto (ni ficheros ni el contador de cambios de la base)."""
        before = (files(self.root, skip=(), skip_dirs=("cache",)), change_counter(self.root))
        report = finish_steps(reproduce_mod.reproduce_steps(self.project, self.revision))
        self.assertEqual((files(self.root, skip=(), skip_dirs=("cache",)), change_counter(self.root)), before, "reproducir no escribe en el proyecto")
        for code, uid in self.balances.items():
            with self.subTest(balance=code):
                mine = [check for check in report.outputs if check.operation_uid == uid]
                self.assertEqual([check.role for check in mine], ["balance"])
                self.assertTrue(all(check.same for check in mine), [check for check in mine if not check.same])
                found = [check for check in report.figures if check.operation_uid == uid]
                self.assertEqual(len(found), len(self.figures_stored(uid)))
                self.assertTrue(found and all(check.same for check in found), [check for check in found if not check.same])
                self.assertNotIn(uid, [note.operation_uid for note in report.not_reproducible])

    def test_b_the_two_balances_are_the_same_numbers(self) -> None:
        """P-11: los periodos declarados y los del plan de avances de la 022 dan **la misma tabla** (la reproducción de los dos coincide con ella)."""
        declared_rows, advances_rows = (self.rows_of(self.balances[code]) for code in (CODE, "plan_b"))
        self.assertEqual([dataclasses.replace(row) for row in declared_rows], [dataclasses.replace(row) for row in advances_rows])


if __name__ == "__main__":
    unittest.main()
