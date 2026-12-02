# SPDX-License-Identifier: GPL-3.0-or-later
"""El aviso de «no cabe» al proponer los avances de la 022, con proyecto y destinos de verdad (spec 031, T39; HU-031-3; RF-031-16; CE-031-04; plan 031 §5.4 A11 y A12; hallazgo A-1 de la verificación única;
P-15: lo que monta un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

Sobre el proyecto de ``milestone_balance_create`` (tres destinos de verdad, la columna con sus K y tres cubicaciones cuyo segundo periodo, ``ene``, **no cabe**), un plan del balance cuyos periodos
leen su estéril **de un plan de avances de la 022** (``kind="advances"``, de fuente ``plan_022``) y los avances **propuestos** de ese plan (las cifras en memoria de «Calcular avances», ``AdvanceFigures``,
con **los mismos volúmenes**): el aviso sale **al proponer**, sin que los avances existan en el proyecto, y es **el mismo** que da el balance declarado con esas cubicaciones —con la **misma función de
colocar**, no una propia—: el periodo ``ene``, el déficit acumulado a mano (``hand_place``) y el K máximo de ese periodo.

- (a) el periodo que no cabe se avisa con el déficit exacto del cálculo a mano y con lo mismo que el balance declarado (RF-031-16, CE-031-04);
- (b) un plan que cabe no dice nada y los avances propuestos no cambian el proyecto (ni un dato, ni una operación, ni un fichero: leer no es escribir);
- (c) solo se comprueban los planes del balance que leen **este** plan de avances (no una cubicación por unidades, ni otro plan);
- (d) los avances propuestos mandan sobre los ya creados con el mismo nombre (se recalculan y la tabla de ``res_adv_`` aún es la de antes);
- (e) lo que no se puede comprobar (un destino sin curva, un periodo que el plan propuesto no tiene) **no es un error de «Calcular avances»**: se dice con su causa y lo demás se comprueba;
- (f) por pasos, y cerrarlos a mitad no deja nada; (g) sin ningún plan del balance, no hay nada que decir ni nada que leer.
"""

from __future__ import annotations

from typing import Any

from tests.support import dump_data as dd
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.versions_fixtures import change_counter, files
from tests.unit.reserves import milestone_balance_create as mbc
from tests.unit.reserves.milestone_balance_create import CODE, PERIODS, SHOWN, BalanceCase

advance_figures = import_geoblender("reserves.advance_figures")
balance_plan_store = import_geoblender("reserves.balance_plan_store")
balance_store = import_geoblender("reserves.balance_store")
core_ops = import_geoblender("core.provenance.operations")
messages = import_geoblender("reserves.messages")
model = import_geoblender("reserves.balance_model")
plan_store = import_geoblender("reserves.plan_store")
provenance = import_geoblender("reserves.provenance")
res_store = import_geoblender("reserves.store")
table_module = import_geoblender("reserves.table")
warning = import_geoblender("reserves.balance_advance_warning")

PLAN = "plan_022"
"""El plan de avances de la 022 que se propone."""
ADVANCES = "plan_b"
"""El plan del balance que lee su estéril de ese plan de avances."""


def figures_of(volumes: dict[str, dict[str, float]]) -> Any:
    """Las ``AdvanceFigures`` de los avances propuestos: la tabla de cada periodo con el volumen in situ de cada unidad (la fila del total) y un útil, que no entra en el balance."""
    tables = []
    for period in PERIODS:
        rows = [advance_figures.AdvanceRow(period, advance_figures.ALL_FRONTS, table_module.row("volume_m3", volume, unit=unit)) for unit, volume in volumes[period].items()]
        rows.append(advance_figures.AdvanceRow(period, advance_figures.ALL_FRONTS, table_module.row("volume_m3", 99999.0, unit="fin")))
        tables.append(advance_figures.AdvanceTable(period, tuple(rows)))
    return advance_figures.AdvanceFigures(PLAN, tuple(tables))


class WarningCase(BalanceCase):
    """El proyecto de los destinos con el plan del balance de los **periodos de la 022** (``plan_b``)."""

    @classmethod
    def make_advances_plan(cls, code: str, source: str, *, dumps: tuple[tuple[str, str], ...] | None = None, periods: tuple[str, ...] = PERIODS) -> Any:
        """Un plan del balance como el de ``make_plan`` (los mismos destinos abiertos y los mismos excedentes) con los periodos leídos del plan de avances ``source``."""
        openings = dumps if dumps is not None else tuple((opening.period, opening.dump) for opening in cls.plan.openings)
        plan = model.BalancePlan(code, f"Plan {code}", tuple(model.Period(period, SHOWN.get(period, period.upper()), source, "advances") for period in periods),
                                 tuple(model.Opening(period, dump) for period, dump in openings), cls.plan.adjustments)
        declaration = plan_store.Declaration(source="Valores sintéticos de prueba", decided_by=mbc.USER, reason="Prueba del aviso", source_kind="document", kind="HIPÓTESIS", version=cls.v1.code)
        cls.clock.advance(minutes=1)
        balance_plan_store.edit_balance(cls.project, plan, declaration)
        return plan

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.make_advances_plan(ADVANCES, PLAN)

    def warnings(self, volumes: dict[str, dict[str, float]] | None = None) -> tuple[Any, ...]:
        return warning.advance_balance_warnings(self.project, version=self.v1.uid, code=PLAN, figures=figures_of(self.volumes if volumes is None else volumes))


class ProposalTest(WarningCase):
    """RF-031-16: el aviso de que un periodo no cabe sale **al proponer** los avances, con la misma función de colocar que el balance."""

    def test_a_the_period_that_does_not_fit_is_warned_with_the_hand_deficit_and_what_the_declared_balance_says(self) -> None:
        """CE-031-04 con los avances de la 022: ``ene`` no cabe y el aviso sale **sin crear nada**, con el déficit acumulado de ``hand_place``, los destinos llenos y el K máximo de ese periodo; es lo mismo
        que dice el balance declarado con esas cubicaciones."""
        (found,) = self.warnings()
        self.assertEqual((found.plan, found.name), (ADVANCES, f"Plan {ADVANCES}"))
        self.assertIsNone(found.problem)
        carry = [item.carry_m3 for item in dd.hand_place(self.hand()).periods]
        self.assertGreater(carry[1], 0.0)
        expected = [(PERIODS[index], value) for index, value in enumerate(carry) if value > 0.0]
        self.assertEqual([item.period for item in found.findings], [period for period, _value in expected])
        for item, (_period, value) in zip(found.findings, expected, strict=True):
            self.assertEqual(item.code, "res.balance_deficit")
            self.assertAlmostEqual(item.value, value, delta=1e-6 * value)
        declared = [item for item in self.calculated(CODE).findings if item.code == "res.balance_deficit"]
        self.assertEqual([item.text("es") for item in found.findings], [item.text("es") for item in declared], "lo mismo que dice el balance declarado: la misma función de colocar")
        self.assertEqual([item.text("en") for item in found.findings], [item.text("en") for item in declared])
        first = found.findings[0]
        self.assertIn(SHOWN["ene"], first.text("es"))
        self.assertIn("K", first.text("es"))
        for text in (first.text("es"), first.text("en")):
            self.assertNotIn("{", text)

    def test_b_a_plan_that_fits_says_nothing_and_proposing_does_not_change_the_project(self) -> None:
        """Con la décima parte del estéril todo cabe: ningún aviso; y proponer (como calcular) no escribe nada: la base, las operaciones, los datos y los ficheros son los de antes."""
        before = (self.state(), self.disk())
        small = {period: {unit: volume / 10.0 for unit, volume in units.items()} for period, units in self.volumes.items()}
        found = self.warnings(small)
        self.assertEqual([item.plan for item in found], [ADVANCES], "el plan se comprueba")
        self.assertEqual([item for item in found if item.says_something], [], "un plan que cabe no avisa")
        self.warnings()
        self.assertEqual((self.state(), self.disk()), before, "proponer ha escrito algo")

    def test_c_only_the_balances_that_read_this_plan_of_advances_are_checked(self) -> None:
        """El plan del balance por cubicaciones (``plan_a``) y el que lee otro plan de avances no son de esta propuesta."""
        self.make_advances_plan("plan_c", "plan_023")
        found = self.warnings()
        self.assertEqual([item.plan for item in found], [ADVANCES])

    def test_d_the_proposed_advances_win_over_the_created_ones_of_the_same_plan(self) -> None:
        """Se vuelve a calcular un plan que ya está creado: la tabla ``res_adv_`` guarda las cifras de antes (aquí, ridículas: todo cabría) y el aviso es el de lo que se propone ahora."""
        rows = [advance_figures.AdvanceRow(period, advance_figures.ALL_FRONTS, table_module.row("volume_m3", 1.0, unit="u1")) for period in PERIODS]
        self.clock.advance(minutes=1)
        handle = core_ops.begin_operation(self.project, provenance.ADVANCES, settings={"code": PLAN, "name": "Plan de avances"}, executor="blender", version=self.v1.uid)
        with res_store.ResultWriter(self.project, handle) as out:
            work = out.advance_table_steps(PLAN, rows)
            while True:
                try:
                    next(work)
                except StopIteration:
                    break
            out.commit(message="Avances sintéticos de la prueba")
        created = balance_store.balance_calculate(self.prepared(ADVANCES))
        self.assertEqual([item for item in created.findings if item.code == "res.balance_deficit"], [], "los creados caben")
        (found,) = self.warnings()
        self.assertTrue(found.findings, "los propuestos no caben")


class UnreadableTest(WarningCase):
    """Lo que no se puede comprobar no rompe «Calcular avances»: se dice con su causa y lo demás se comprueba (RF-031-16)."""

    def test_e_a_dump_without_a_curve_or_a_period_the_plan_does_not_have_is_a_problem_not_an_error(self) -> None:
        self.make_advances_plan("plan_d", PLAN, dumps=(("feb", "DMP-009"),))
        self.make_advances_plan("plan_e", PLAN, periods=(*PERIODS, "abr"))
        found = {item.plan: item for item in self.warnings()}
        self.assertEqual(set(found), {ADVANCES, "plan_d", "plan_e"})
        self.assertTrue(found[ADVANCES].findings, "los demás planes se comprueban igualmente")
        self.assertEqual(found["plan_d"].findings, ())
        self.assertIsInstance(found["plan_d"].problem, messages.ResError)
        self.assertEqual(found["plan_d"].problem.code, "res.balance_curve_missing")
        self.assertIsInstance(found["plan_e"].problem, messages.ResError)
        self.assertEqual(found["plan_e"].problem.code, "res.balance_source_missing")
        for item in (found["plan_d"], found["plan_e"]):
            self.assertTrue(item.says_something)
            for language in ("es", "en"):
                self.assertNotIn("{", item.problem.text_in(language))

    def test_f_by_steps_and_closing_them_in_the_middle_leaves_nothing(self) -> None:
        figures = figures_of(self.volumes)
        steps = warning.advance_balance_steps(self.project, version=self.v1.uid, code=PLAN, figures=figures)
        before = (self.state(), self.disk())
        next(steps)
        steps.close()
        self.assertEqual((self.state(), self.disk()), before)
        count = 0
        result = None
        work = warning.advance_balance_steps(self.project, version=self.v1.uid, code=PLAN, figures=figures)
        while True:
            try:
                next(work)
                count += 1
            except StopIteration as stop:
                result = stop.value
                break
        self.assertGreater(count, 1, "el trabajo se cede por pasos")
        self.assertEqual([(item.plan, [(f.period, f.value) for f in item.findings]) for item in result],
                         [(item.plan, [(f.period, f.value) for f in item.findings]) for item in self.warnings()])
        self.assertEqual((self.state(), self.disk()), before)


class WithoutBalanceTest(fx.ResProjectCase):
    """Sin ningún plan del balance (el caso de casi todo proyecto de la 022): nada que decir, nada que leer, nada que escribir."""

    def test_g_no_balance_plan_means_nothing_to_say_and_nothing_written(self) -> None:
        before = (change_counter(self.root), files(self.root, skip=(), skip_dirs=("cache",)))
        found = warning.advance_balance_warnings(self.project, version=self.v1.uid, code=PLAN, figures=figures_of({period: {"u1": 1.0} for period in PERIODS}))
        self.assertEqual(found, ())
        self.assertEqual((change_counter(self.root), files(self.root, skip=(), skip_dirs=("cache",))), before)

