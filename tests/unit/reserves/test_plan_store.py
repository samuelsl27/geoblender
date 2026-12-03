# SPDX-License-Identifier: GPL-3.0-or-later
"""El modelo del plan de avances, sus tablas de estructura y la operación de proyecto ``res.edit_plan`` (spec 022, T04; HU-022-2; RF-022-08, 10; plan 022 §5.1, §5.2.2 y §2.1; ADR-0027;
RF-008-01, RF-009-24).

Dos niveles: ``ModelTest`` y ``JobTest`` (sin proyecto: los periodos «por duración», «por objetivo» y «el resto», los repartos que no suman 100 %, los dominios solapados, la magnitud,
lo que falta para calcular y los datos de un cálculo) y ``StoreTest`` (con el proyecto de ``tests.support.res_fixtures``: alta, edición y borrado con el código inmutable, los valores como
parámetros **de la versión** con su historial, lo que se rechaza sin escribir nada). Los datos, los de ``tests.support.plan_data`` (cuatro periodos de un año a 100.000 t/año, dos frentes
50/50, el perfil 9/3,5/75/60).
"""

from __future__ import annotations

import datetime
import json
import math
import unittest
from typing import Any

import numpy as np

from tests.support import plan_data as pdata
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender

model = import_geoblender("reserves.plan_model")
plan_store = import_geoblender("reserves.plan_store")
params = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
messages = import_geoblender("reserves.messages")
polygons = import_geoblender("reserves.polygons")
materials = import_geoblender("reserves.materials")
core_params = import_geoblender("core.params")
grid_mod = import_geoblender("gis.grid")
errors = import_geoblender("core.errors")

ParamError = core_params.ParamError
PLAN_KEYS = "res.plan.%"


def make_plan(code: str = "cantera", name: str = "Cantera", **changes: Any) -> Any:
    """Un plan completo de prueba: cuatro periodos «por duración» de un año a 100.000 t/año desde 2027-01-01, dos frentes 50/50 en dominios distintos, el relleno del hueco y la
    escombrera del primer periodo. Los valores de ``changes`` sustituyen a los de los campos del plan."""
    data = pdata.four_periods_proportional()
    periods = tuple(model.Period(f"a{number}", item.name, "years", years=item.years) for number, item in enumerate(data.periods, start=1))
    domains = {"f1": ("Fase 1", "Fase 2"), "f2": ("Fase 3",)}
    fronts = tuple(
        model.Front(share.code.lower(), f"Frente {share.code}", domains[share.code.lower()], "azimuth", 270.0, None, "Banco 12-72", "Final", f"Arranque {share.code}",
                    {period.code: share.share_pct for period in periods})
        for share in pdata.two_fronts_5050())
    fills = (model.Fill("relleno_a1", "Relleno del hueco", "fill", "a1", "Relleno A1"), model.Fill("escombrera_a1", "Escombrera", "dump", "a1", "Escombrera A1"))
    base = dict(start_date=data.start.isoformat(), production_t=data.production_t_year, restore_lag_m=50.0, restore_angle_deg=45.0, turn_radius_m=7.5,
                periods=periods, fronts=fronts, fills=fills)
    base.update(changes)
    return model.Plan(code, name, **base)


class ModelTest(unittest.TestCase):
    """El plan sin proyecto: sus periodos, repartos, dominios, magnitud y lo que falta."""

    def test_the_three_period_modes_and_their_values(self) -> None:
        """RF-022-08: un periodo es «por duración» (años), «por objetivo» (t o m³) o «el resto» (sin ningún valor, y solo el último); la duración y el objetivo de la magnitud del
        plan son sus valores y el objetivo se lee en t o en m³ según ella."""
        plan = make_plan(periods=(model.Period("a1", "A1", "years", years=5.0), model.Period("a2", "A2", "target", target_t=700000.0),
                                  model.Period("resto", "El resto", "rest")), fronts=(), fills=())
        plan.validate()
        self.assertEqual([period.mode for period in plan.periods], ["years", "target", "rest"])
        self.assertEqual((plan.period("a1").years, plan.period("a2").target("t"), plan.period("a2").target("m3")), (5.0, 700000.0, None))
        self.assertTrue(plan.period("resto").is_rest and not plan.period("a2").is_rest)
        self.assertEqual(plan.effective_magnitude, "t")

    def test_a_rest_period_is_the_last_and_only_one(self) -> None:
        """RF-022-08, §8 de la spec: «el resto» solo puede ser el último periodo (y uno solo); si no, la estructura se rechaza con ``res.plan_invalid`` y el problema nombra el periodo."""
        shares = {code: 50.0 for code in ("a1", "a2")}
        fronts = tuple(model.Front(code, code.upper(), (phase,), shares=shares) for code, phase in (("f1", "P1"), ("f2", "P2")))
        plan = make_plan(periods=(model.Period("a1", "A1", "rest"), model.Period("a2", "A2", "years", years=1.0)), fronts=fronts, fills=())
        with self.assertRaises(model.PlanError) as caught:
            plan.validate()
        self.assertEqual([problem.code for problem in caught.exception.problems], ["res.plan_rest_position"])
        self.assertIn("«A1»", caught.exception.text)
        self.assertEqual(caught.exception.code, "res.plan_invalid")
        twice = make_plan(periods=(model.Period("a1", "A1", "rest"), model.Period("a2", "A2", "rest")), fronts=fronts, fills=())
        self.assertEqual([problem.code for problem in twice.problems()], ["res.plan_rest_position"])

    def test_values_that_the_mode_does_not_use_are_rejected(self) -> None:
        """RF-022-08: un periodo «por duración» no lleva objetivo, uno «por objetivo» no lleva duración y «el resto» ninguno de los dos; y el objetivo de la otra magnitud se rechaza
        (``res.plan_period_extra``, ``res.plan_magnitude_mismatch``)."""
        cases = {
            "res.plan_period_extra": (model.Period("a1", "A1", "years", years=1.0, target_t=5.0), model.Period("a1", "A1", "target", years=1.0, target_t=5.0),
                                      model.Period("a1", "A1", "rest", years=1.0), model.Period("a1", "A1", "rest", target_m3=3.0)),
            "res.plan_magnitude_mismatch": (model.Period("a1", "A1", "target", target_m3=5.0), model.Period("a1", "A1", None, target_m3=5.0)),
        }
        for code, periods in cases.items():
            for period in periods:
                with self.subTest(code=code, period=period):
                    plan = make_plan(periods=(period,), fronts=(), fills=())
                    self.assertIn(code, [problem.code for problem in plan.problems()])
                    with self.assertRaises(model.PlanError):
                        plan.validate()
        self.assertEqual(make_plan(periods=(model.Period("a1", "A1", "target", target_t=5.0),), fronts=(), fills=()).problems(), ())

    def test_the_magnitude_chooses_which_key_is_read(self) -> None:
        """RF-022-08, D-4: la magnitud ``t`` lee ``production_t`` y ``target_t`` y exige vacías ``production_m3`` y ``target_m3``; con ``m3`` al revés; lo que contradice se rechaza
        nombrando el campo; la magnitud sin declarar es la ``t`` por defecto."""
        plan_t = make_plan()
        self.assertEqual((plan_t.effective_magnitude, plan_t.production(), plan_t.production("m3")), ("t", 100000.0, None))
        plan_m3 = make_plan(magnitude="m3", production_t=None, production_m3=60000.0, periods=(model.Period("a1", "A1", "target", target_m3=1.0e5),),
                            fronts=(), fills=())
        plan_m3.validate()
        self.assertEqual((plan_m3.production(), plan_m3.period("a1").target("m3"), plan_m3.period("a1").target("t")), (60000.0, 1.0e5, None))
        for plan in (make_plan(production_m3=5.0), make_plan(magnitude="m3")):
            with self.subTest(magnitude=plan.magnitude), self.assertRaises(model.PlanError) as caught:
                plan.validate()
            self.assertEqual([problem.code for problem in caught.exception.problems], ["res.plan_magnitude_mismatch"])
            self.assertIn("production_", caught.exception.text)
        with self.assertRaises(ValueError):
            model.Plan("p", "P", magnitude="kg")

    def test_shares_that_do_not_add_up_name_the_period_and_the_sum(self) -> None:
        """RF-022-10, §8: los repartos de un periodo suman 100 % **con dos decimales**; si no, se rechaza nombrando el periodo y la suma (33,33 × 3 = 99,99), y 33,33 + 33,33 + 33,34 sí
        vale; sin frentes no hay repartos que comprobar."""
        domains = ("P1", "P2", "P3")
        for shares, accepted in (((33.33, 33.33, 33.34), True), ((33.33, 33.33, 33.33), False), ((50.0, 50.0, 0.004), True), ((60.0, 30.0, 0.0), False)):
            fronts = tuple(model.Front(f"f{number}", f"F{number}", (domains[number],), shares={"a1": value}) for number, value in enumerate(shares))
            plan = make_plan(periods=(model.Period("a1", "Primero", "years", years=1.0),), fronts=fronts, fills=())
            with self.subTest(shares=shares):
                if accepted:
                    plan.validate()
                    continue
                with self.assertRaises(messages.ResError) as caught:
                    plan.validate()
                total = round(math.fsum(shares), 2)
                self.assertEqual((caught.exception.code, caught.exception.value), ("res.advance_share_sum", total))
                self.assertIn("«Primero»", caught.exception.text)
                self.assertIn(f"{total:g} %".replace(".", ","), caught.exception.text)
        make_plan(fronts=(), fills=()).validate()
        two = make_plan()
        self.assertEqual(two.share_sum("a1"), 100.0)
        with self.assertRaises(messages.ResError) as caught:  # un periodo sin reparto de un frente cuenta cero
            two.with_front(model.Front("f2", "Frente F2", ("Fase 3",), shares={})).validate()
        self.assertEqual((caught.exception.code, caught.exception.value), ("res.advance_share_sum", 50.0))

    def test_domains_of_two_fronts_cannot_share_a_phase(self) -> None:
        """RF-022-10, H-8, P-9: dos frentes con una fase en común se rechazan (``res.advance_domains_overlap``) nombrando los dos frentes y la fase; dominios disjuntos, no."""
        plan = make_plan()
        plan.validate()
        clash = plan.with_front(model.Front("f2", "Frente F2", ("Fase 3", "Fase 2"), shares=dict(plan.front("f2").shares)))
        with self.assertRaises(messages.ResError) as caught:
            clash.validate()
        self.assertEqual((caught.exception.code, caught.exception.value), ("res.advance_domains_overlap", "Fase 2"))
        for needed in ("«Frente F1»", "«Frente F2»", "«Fase 2»"):
            self.assertIn(needed, caught.exception.text)
        with self.assertRaises(model.PlanError) as caught_domain:
            plan.with_front(model.Front("f2", "Frente F2", (), shares=dict(plan.front("f2").shares))).validate()
        self.assertEqual([problem.code for problem in caught_domain.exception.problems], ["res.plan_front_no_domain"])

    def test_values_outside_their_range_are_rejected_with_the_key(self) -> None:
        """RF-022-08, §8 de la spec (RF-008-03): una producción cero o negativa, un periodo sin duración, un azimut de 360° y un reparto de más de 100 se rechazan con ``ParamError`` que
        nombra la clave y el rango, antes de guardar."""
        plan = make_plan()
        cases = {
            "res.plan.cantera.production_t": plan.__class__(**{**_fields(plan), "production_t": 0.0}),
            "res.plan.cantera.per.a1.years": plan.with_period(model.Period("a1", "A1", "years", years=0.0)),
            "res.plan.cantera.front.f1.azimuth_deg": plan.with_front(_front(plan, azimuth_deg=360.0)),
            "res.plan.cantera.restore_angle_deg": plan.__class__(**{**_fields(plan), "restore_angle_deg": 90.0}),
            "res.plan.cantera.share.f1.a1": plan.with_front(_front(plan, shares={"a1": 100.5})),
        }
        for key, bad in cases.items():
            with self.subTest(key=key), self.assertRaises(ParamError) as caught:
                bad.validate()
            self.assertEqual((caught.exception.code, caught.exception.field), ("core.param_out_of_range", key))
        with self.assertRaises(ParamError) as caught:
            plan.__class__(**{**_fields(plan), "production_t": -5.0}).validate()
        self.assertIn("«res.plan.cantera.production_t»", str(caught.exception))
        for bad_date in ("2027-1-1", "01/01/2027", "2027-02-30", "20270101", "2027-W01-1"):
            with self.subTest(date=bad_date), self.assertRaises(model.PlanError) as caught_date:
                plan.__class__(**{**_fields(plan), "start_date": bad_date}).validate()
            self.assertEqual([problem.code for problem in caught_date.exception.problems], ["res.plan_start_date"])

    def test_codes_are_immutable_and_names_are_free(self) -> None:
        """RF-022-08, D-18: el código de un elemento sale de su nombre al crearlo (ASCII, minúsculas, sin repetir los de su clase) y **no cambia al renombrar**; un código que no
        vale o se repite, y un nombre vacío o repetido, se rechazan nombrando el elemento."""
        plan = make_plan()
        self.assertEqual(plan.new_code("period", "Año 5"), "ano_5")
        self.assertEqual(plan.new_code("period", "1-5"), "period_1_5")
        self.assertEqual(plan.new_code("front", "Frente F1"), "frente_f1")
        taken = model.Plan("p", "P", periods=(model.Period("a1", "A1"),))
        self.assertEqual(taken.new_code("period", "a1"), "a1_2")
        renamed = plan.renamed("Cantera 2").with_period(plan.period("a1").renamed("Primero")).with_front(plan.front("f1").renamed("Oeste"))
        self.assertEqual((renamed.code, renamed.period("a1").code, renamed.front("f1").code), ("cantera", "a1", "f1"))
        self.assertEqual((renamed.name, renamed.period("a1").name, renamed.front("f1").name), ("Cantera 2", "Primero", "Oeste"))
        self.assertEqual(renamed.values().keys(), plan.values().keys())  # las claves de los parámetros son las mismas
        bad = model.Plan("Bad Code", "", periods=(model.Period("a1", "x"), model.Period("a1", "X"), model.Period("a3", " "), model.Period("A 4", "y")))
        found = {problem.code for problem in bad.problems()}
        self.assertEqual(found, {"res.plan_name_empty", "res.plan_code_invalid", "res.plan_code_repeated", "res.plan_name_repeated"})
        with self.assertRaises(ValueError):
            plan.new_code("plan", "x")
        with self.assertRaises(KeyError):
            plan.period("zz")

    def test_removing_a_period_removes_what_depends_on_it(self) -> None:
        """RF-022-08, RF-022-10, RF-022-15: quitar un periodo quita el reparto de cada frente en él y los rellenos declarados para él; quitar un frente, su reparto; un relleno, solo él."""
        plan = make_plan()
        less = plan.without_period("a1")
        self.assertEqual([period.code for period in less.periods], ["a2", "a3", "a4"])
        self.assertTrue(all("a1" not in front.shares for front in less.fronts))
        self.assertEqual(less.fills, ())
        self.assertEqual([front.code for front in plan.without_front("f2").fronts], ["f1"])
        self.assertEqual([fill.code for fill in plan.without_fill("escombrera_a1").fills], ["relleno_a1"])
        orphan = plan.with_fill(model.Fill("x", "X", "fill", "a9", "S"))
        self.assertIn("res.plan_fill_period_unknown", [problem.code for problem in orphan.problems()])
        self.assertIn("res.plan_fill_surface_missing", [problem.code for problem in plan.with_fill(model.Fill("y", "Y", "dump", "a1", " ")).problems()])
        self.assertIn("res.plan_share_period_unknown", [problem.code for problem in plan.with_front(_front(plan, shares={"a1": 50.0, "zz": 1.0})).problems()])
        with self.assertRaises(KeyError):
            plan.without_front("zz")

    def test_nothing_has_a_default_but_what_the_params_declare(self) -> None:
        """Principio 2 (D-4 a D-7, D-19): un plan sin valores no inventa ninguno; solo la magnitud (``t``), los días del año (365,25) y la tolerancia (0,5 %) tienen valor efectivo por
        defecto, el que declara ``reserves.params``; lo que falta para calcular se dice con la clave de cada valor."""
        empty = model.Plan("p", "P")
        for attr in ("start_date", "production_t", "production_m3", "magnitude", "days_per_year", "tolerance_pct", "restore_lag_m", "restore_angle_deg", "turn_radius_m"):
            self.assertIsNone(getattr(empty, attr), attr)
        self.assertEqual((empty.effective_magnitude, empty.effective_days_per_year, empty.effective_tolerance_pct), ("t", 365.25, 0.5))
        self.assertEqual(empty.missing(), ("res.plan.p.start_date", "res.plan.p.production_t"))
        sparse = model.Plan("p", "P", periods=(model.Period("a1", "A1"), model.Period("a2", "A2", "years"), model.Period("a3", "A3", "target"), model.Period("a4", "A4", "rest")),
                            fronts=(model.Front("f", "F", ("x",), mode="azimuth"),))
        self.assertEqual(sparse.missing(), (
            "res.plan.p.start_date", "res.plan.p.production_t", "res.plan.p.per.a1.mode", "res.plan.p.per.a2.years", "res.plan.p.per.a3.target_t",
            "res.plan.p.front.f.profile", "res.plan.p.front.f.final", "res.plan.p.front.f.start", "res.plan.p.front.f.azimuth_deg",
            "res.plan.p.share.f.a1", "res.plan.p.share.f.a2", "res.plan.p.share.f.a3", "res.plan.p.share.f.a4"))
        self.assertEqual(make_plan().missing(), ())
        self.assertEqual(make_plan(magnitude="m3", production_t=None).missing(), ("res.plan.cantera.production_m3",))
        for definition in model.Plan.__dataclass_fields__.values():
            if definition.name in ("code", "name", "periods", "fronts", "fills"):
                continue
            self.assertIsNone(definition.default, definition.name)

    def test_values_round_trip_through_the_parameter_keys(self) -> None:
        """RF-022-08, ADR-0027: ``Plan.values`` da cada parámetro por clave (todas las de la familia de cada elemento, vacías incluidas) y ``Plan.from_values`` vuelve a armar el mismo plan
        con la estructura guardada; cada clave casa con una sola familia de ``reserves.params``."""
        plan = make_plan(magnitude="t", days_per_year=365.25, tolerance_pct=0.5)
        values = plan.values()
        families = (*params.FAMILIES, *params.PLAN_FAMILIES)
        for key in values:
            with self.subTest(key=key):
                self.assertEqual(len([family for family in families if family.match(key) is not None]), 1)
        self.assertEqual(values["res.plan.cantera.production_t"], 100000.0)
        self.assertIsNone(values["res.plan.cantera.production_m3"])
        self.assertEqual(values["res.plan.cantera.share.f1.a2"], 50.0)
        self.assertEqual(values["res.plan.cantera.front.f2.start"], "Arranque F2")
        self.assertEqual(len(values), 9 + 4 * 4 + 2 * 6 + 2 * 4 + 2 * 4)  # y las rampas por guía de cada frente en cada periodo (spec 032, T31), vacías
        again = model.Plan.from_values(
            "cantera", "Cantera", [(item.code, item.name) for item in plan.periods], [(item.code, item.name, item.domain) for item in plan.fronts],
            [(item.code, item.name, item.kind, item.period, item.surface) for item in plan.fills], values)
        self.assertEqual(again, plan)


def _fields(plan: Any) -> dict[str, Any]:
    return {name: getattr(plan, name) for name in plan.__dataclass_fields__}


def _front(plan: Any, code: str = "f1", **changes: Any) -> Any:
    front = plan.front(code)
    return front.__class__(**{**{name: getattr(front, name) for name in front.__dataclass_fields__}, **changes})


# --- Lo que lee y da el cálculo ---------------------------------------------------------------------------------------------------


GRID = grid_mod.Grid(west=1000.0, north=2000.0, dx=10.0, dy=10.0, ncols=6, nrows=4)


def _surface(value: float = 100.0) -> np.ndarray:
    return np.full(GRID.shape, value)


def _job_plan() -> Any:
    return make_plan(fills=(model.Fill("relleno_a1", "Relleno", "fill", "a1", "Relleno A1"),))


def _phases() -> tuple[Any, ...]:
    square = polygons.Polygon(1, "", (np.array([[1000.0, 1960.0], [1060.0, 1960.0], [1060.0, 2000.0], [1000.0, 2000.0], [1000.0, 1960.0]]),))
    return tuple(model.PhaseDomain(name, (square,), counts) for name, counts in (("Fase 1", True), ("Fase 2", True), ("Fase 3", False)))


def _inputs() -> dict[str, Any]:
    profile = model.BenchSpec("Banco 12-72", pdata.FRONT_PROFILE.h_m, pdata.FRONT_PROFILE.face_deg, pdata.FRONT_PROFILE.berm_m, pdata.FRONT_PROFILE.anchor_m)
    return dict(
        plan=_job_plan(), grid=GRID, start=_surface(), phases=_phases(),
        fronts=tuple(model.FrontInput(code, profile, _surface(90.0), np.array([[1000.0, 1980.0], [1060.0, 1980.0]])) for code in ("f1", "f2")),
        fills=(model.FillInput("relleno_a1", _surface(95.0)),))


class JobTest(unittest.TestCase):
    """Los datos de un cálculo (``AdvanceJob``) y su resultado, sin proyecto."""

    def test_a_job_holds_everything_read_and_nothing_of_the_project(self) -> None:
        """§5.3.1 del plan: ``AdvanceJob`` lleva lo leído (el plan, la rejilla, la partida, las fases, el perfil, la final y el arranque de cada frente, el relleno), con los arrays de la
        rejilla entera, float64 y **de solo lectura**, sin copiar la entrada del llamante (no la modifica); ni ruta, ni conexión, ni proyecto, ni versión."""
        mine = _surface()
        job = model.AdvanceJob(**{**_inputs(), "start": mine})
        self.assertEqual(job.start.shape, GRID.shape)
        self.assertFalse(job.start.flags.writeable)
        self.assertTrue(mine.flags.writeable)
        mine[0, 0] = -1.0
        self.assertEqual(job.start[0, 0], 100.0)
        self.assertFalse(job.front_input("f1").final.flags.writeable)
        self.assertFalse(job.front_input("f1").start_xy.flags.writeable)
        self.assertEqual(job.phase("Fase 3").counts, False)
        self.assertEqual(job.fill_input("relleno_a1").surface[0, 0], 95.0)
        self.assertIsNone(job.restored)
        self.assertEqual((job.min_thickness_m, job.presence_m, job.face_tolerance_deg, job.point_scale, job.fixed, job.column), (0.0, 0.0, 0.0, None, (), None))
        banned = ("path", "conn", "project", "version", "sqlite", "uid")
        self.assertFalse([name for name in model.AdvanceJob.__dataclass_fields__ if any(word in name for word in banned)])
        with self.assertRaises(KeyError):
            job.front_input("zz")
        profile = job.front_input("f1").profile
        self.assertAlmostEqual(profile.run_m, 9.0 / math.tan(math.radians(75.0)) + 3.5, places=12)

    def test_a_malformed_job_is_a_program_error(self) -> None:
        """§5.3.1: un array que no es de la rejilla, un frente del plan sin su lectura, una fase del dominio que la partición no tiene, un relleno sin superficie, un avance fijado de un
        frente que no existe y los valores fuera de rango son ``ValueError`` o ``TypeError`` (la preparación rechazó antes, con un error para la persona)."""
        base = _inputs()
        wrong: list[tuple[str, dict[str, Any], type[Exception]]] = [
            ("start", {"start": np.zeros((2, 2))}, ValueError),
            ("front", {"fronts": base["fronts"][:1]}, ValueError),
            ("phase", {"phases": base["phases"][:2]}, ValueError),
            ("fill", {"fills": ()}, ValueError),
            ("final", {"fronts": (model.FrontInput("f1", base["fronts"][0].profile, np.zeros((1, 1)), np.array([[0.0, 0.0]])), base["fronts"][1])}, ValueError),
            ("fixed", {"fixed": (model.FixedAdvance("zz", "a1", base["phases"][0].polygons),)}, ValueError),
            ("fixed period", {"fixed": (model.FixedAdvance("f1", "zz", base["phases"][0].polygons),)}, ValueError),
            ("min", {"min_thickness_m": -1.0}, ValueError),
            ("plan", {"plan": "cantera"}, TypeError),
            ("grid", {"grid": (1, 2)}, TypeError),
            ("column", {"column": 3}, TypeError),
            ("phase twice", {"phases": (*base["phases"], base["phases"][0])}, ValueError),
        ]
        for label, changes, kind in wrong:
            with self.subTest(label), self.assertRaises(kind):
                model.AdvanceJob(**{**base, **changes})
        fixed = model.FixedAdvance("f1", "a2", base["phases"][0].polygons)
        model.AdvanceJob(**{**base, "fixed": (fixed,)})
        for what in (lambda: model.BenchSpec("p", 0.0, 75.0, 3.5, 1004.0), lambda: model.BenchSpec("p", 9.0, 90.0, 3.5, 1004.0),
                     lambda: model.BenchSpec("p", 9.0, 75.0, -1.0, 1004.0), lambda: model.FrontInput("f", base["fronts"][0].profile, _surface(), np.zeros((0, 2))),
                     lambda: model.FixedAdvance("f", "a", ()), lambda: model.PhaseDomain("x", ())):
            with self.assertRaises(ValueError):
                what()

    def test_the_outcome_holds_dates_results_steps_grids_and_findings(self) -> None:
        """§5.3.1, RF-022-09, 12, 15, 18, 20: las fechas, la posición, lo alcanzado y el objetivo de cada frente y periodo (con su diferencia y su % del objetivo **del periodo**, H-5),
        cada paso del MDT y los hallazgos (solo avisos de ``res.advance_*``: nunca un error); todo finito."""
        start = datetime.date(2027, 1, 1)
        dates = (model.PeriodDates("a1", start, start + datetime.timedelta(days=365), 1.0, 50000.0, 50000.0),)
        self.assertEqual(dates[0].days, 365)
        first = model.AdvanceResult("f1", "a1", 123.4, 50100.0, 50000.0, 50000.0, evaluations=9)
        self.assertEqual((first.diff, first.diff_pct), (100.0, 0.2))
        later = model.AdvanceResult("f1", "a2", 200.0, 99700.0, 100000.0, 50000.0, fixed=True)
        self.assertAlmostEqual(later.diff_pct, -0.6, places=12)  # sobre el objetivo del periodo, no sobre el acumulado
        finding = model.AdvanceFinding("res.advance_capacity_deficit", "a2", "f1", (1500.0, 2500.0), area_m2=10.0, volume_m3=150000.0,
                                       values={"period": "A2", "waste": 900000.0, "capacity": 750000.0, "value": 150000.0})
        self.assertEqual(finding.severity, "warning")
        self.assertIn("150000", finding.text())
        self.assertIn("A2", finding.text("en"))
        steps = tuple(model.MdtStep("a1", step, 100.0, volume) for step, volume in zip(model.MDT_STEPS, (0.0, -5.0, 2.0, 1.0, 0.5), strict=True))
        outcome = model.AdvanceOutcome("cantera", "t", dates, (first, later), steps, (), (finding,))
        self.assertIs(outcome.result("f1", "a2"), later)
        self.assertEqual([step.step for step in outcome.steps], list(model.MDT_STEPS))
        with self.assertRaises(KeyError):
            outcome.result("f2", "a1")
        for bad in (lambda: model.AdvanceFinding("res.advance_share_sum", "a1"), lambda: model.AdvanceFinding("res.nonsense", "a1"),
                    lambda: model.AdvanceResult("f", "a", math.nan, 1.0, 1.0, 1.0), lambda: model.AdvanceResult("f", "a", 1.0, math.inf, 1.0, 1.0),
                    lambda: model.AdvanceResult("f", "a", 1.0, 1.0, 1.0, -1.0), lambda: model.MdtStep("a", "paint", 1.0, 1.0),
                    lambda: model.PeriodDates("a", start, start - datetime.timedelta(days=1), 1.0, 1.0, 1.0),
                    lambda: model.AdvanceOutcome("p", "kg", (), ()), lambda: model.AdvanceOutcome("p", "t", (), (first, first))):
            with self.assertRaises(ValueError):
                bad()


# --- Las tablas y la operación ---------------------------------------------------------------------------------------------------


class StoreTest(fx.ResProjectCase):
    """``res.edit_plan`` con proyecto: alta, edición y borrado con el código inmutable; los valores, parámetros de la versión con su historial."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        core_params.register_definitions(params.PLAN_DEFINITIONS)
        core_params.register_families(params.PLAN_FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "res")
        cls.declaration = plan_store.Declaration(source="Valores sintéticos de prueba", decided_by="Samuel (IMGA)", reason="Prueba del plan de avances",
                                                 source_kind="document", kind="HIPÓTESIS", version=cls.v1.code)

    # --- Ayudas ----------------------------------------------------------------------------------------------------------------

    def edit(self, plan: Any, declaration: Any = "default") -> Any:
        self.clock.advance(minutes=1)
        return plan_store.edit_plan(self.project, plan, self.declaration if declaration == "default" else declaration)

    def read(self, code: str, version: Any = "default") -> Any:
        return plan_store.read_plan(self.project, code, version=self.v1.code if version == "default" else version)

    def rows(self, table: str, code: str) -> list[tuple[Any, ...]]:
        if not self.query("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", table):
            return []
        if table == "res_plan":
            return self.query("SELECT code, name, created_by, created_at, fid FROM res_plan WHERE code = ?", code)
        return self.query(f"SELECT code, position, name FROM {table} WHERE plan = ? ORDER BY position", code)

    def operations(self) -> int:
        return self.query("SELECT COUNT(*) FROM gb_operation WHERE op_type = 'res.edit_plan'")[0][0]

    def parameters(self, code: str, scope: str | None = None) -> dict[str, tuple[Any, ...]]:
        marks = "" if scope is None else f" AND p.scope = '{scope}'"
        return {key: (None if value is None else json.loads(value), scope_uid, rev) for key, value, scope_uid, rev in self.query(
            f"SELECT p.key, p.value, p.scope_uid, p.rev FROM gb_parameter AS p WHERE p.key LIKE ?{marks}", f"res.plan.{code}.%")}

    def assertNothingWritten(self, label: str, code: str, run: Any, kind: type[Exception] = errors.GeoblenderError) -> None:  # noqa: N802
        """Ni una operación (ni fallida), ni un parámetro, ni una fila: ``run()`` lanza ``kind`` antes de escribir."""
        before = (self.operations(), self.query("SELECT COUNT(*) FROM gb_parameter")[0][0], self.rows("res_plan_period", code), self.rows("res_plan_front", code))
        with self.subTest(label), self.assertRaises(kind):
            run()
        after = (self.operations(), self.query("SELECT COUNT(*) FROM gb_parameter")[0][0], self.rows("res_plan_period", code), self.rows("res_plan_front", code))
        self.assertEqual(before, after, label)

    # --- Alta ------------------------------------------------------------------------------------------------------------------

    def test_create_a_plan(self) -> None:
        """RF-022-08, RF-022-10, RF-009-24: guardar un plan nuevo crea las cuatro tablas (de atributos, con su papel) y las filas con su código, su nombre y su orden; **todos los
        valores son parámetros de la versión** (HIPÓTESIS, con su origen, su decisor y su motivo en el historial), ninguno del proyecto; la operación es de proyecto, queda hecha y
        declara las cuatro tablas; el plan vuelve a leerse igual."""
        plan = make_plan("alta", "Alta")
        done = self.edit(plan)
        self.assertEqual((done.created, done.plan), (True, plan))
        self.assertEqual(sorted(done.written), sorted(key for key, value in plan.values().items() if value is not None))
        self.assertEqual(self.rows("res_plan", "alta")[0][:3], ("alta", "Alta", self.project.session.user_host))
        self.assertEqual(self.rows("res_plan_period", "alta"), [(f"a{n}", n, f"A{n}") for n in range(1, 5)])
        self.assertEqual([row[0] for row in self.rows("res_plan_front", "alta")], ["f1", "f2"])
        self.assertEqual(json.loads(self.query("SELECT domain FROM res_plan_front WHERE plan = 'alta' AND code = 'f1'")[0][0]), ["Fase 1", "Fase 2"])
        self.assertEqual(self.query("SELECT code, kind, period, surface FROM res_plan_fill WHERE plan = 'alta' ORDER BY position"),
                         [("relleno_a1", "fill", "a1", "Relleno A1"), ("escombrera_a1", "dump", "a1", "Escombrera A1")])
        for table in plan_store.TABLES:
            kind = self.query("SELECT data_type FROM gpkg_contents WHERE table_name = ?", table)
            self.assertEqual(kind, [("attributes",)], table)
            record = self.record(table)
            self.assertIsNotNone(record, table)
            self.assertEqual((record.qgis_editable, record.live), (False, True))
        (row,) = self.query("SELECT status FROM gb_operation WHERE uid = ?", done.operation_uid)
        self.assertEqual(row[0], "done")
        roles = self.query("SELECT role FROM gb_operation_io WHERE operation_uid = ? AND direction = 'out'", done.operation_uid)
        self.assertEqual(sorted(role for (role,) in roles), sorted(plan_store.ROLES.values()))
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_dataset WHERE operation_uid = ?", done.operation_uid)[0][0], 4)
        stored = self.parameters("alta")
        self.assertEqual(set(stored), set(done.written))
        self.assertEqual({scope_uid for _v, scope_uid, _r in stored.values()}, {self.v1.uid})
        self.assertEqual(self.parameters("alta", "project"), {})
        (entry,) = self.query("SELECT h.action, h.kind, h.source, h.decided_by, h.reason FROM gb_parameter_history AS h JOIN gb_parameter AS p ON p.uid = h.parameter_uid "
                              "WHERE p.key = 'res.plan.alta.production_t'")
        self.assertEqual(entry, ("create", "HIPÓTESIS", "Valores sintéticos de prueba", "Samuel (IMGA)", "Prueba del plan de avances"))
        self.assertEqual(self.read("alta"), plan)
        self.assertIsNone(self.read("zzz"))
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_parameter WHERE key LIKE 'res.plan.alta.%' AND value IS NULL")[0][0], 0)

    def test_the_three_modes_and_the_magnitude_are_stored_and_read(self) -> None:
        """RF-022-08, D-4: periodos «por duración», «por objetivo» y «el resto», con la magnitud ``m3`` declarada, se guardan y se leen: el objetivo va en ``target_m3``, la producción en
        ``production_m3`` y las claves de la otra magnitud ni existen."""
        periods = (model.Period("a1", "A1-5", "years", years=5.0), model.Period("a2", "A6-16", "target", target_m3=1.5e6), model.Period("resto", "El resto", "rest"))
        fronts = (model.Front("oeste", "Oeste", ("O1",), "distance", None, 1060.5, "Banco", "Final", "Arranque", {"a1": 100.0, "a2": 100.0, "resto": 100.0}),)
        plan = make_plan("modos", "Modos", magnitude="m3", production_t=None, production_m3=700000.0, periods=periods, fronts=fronts, fills=())
        self.edit(plan)
        keys = self.parameters("modos")
        self.assertIn("res.plan.modos.production_m3", keys)
        self.assertIn("res.plan.modos.per.a2.target_m3", keys)
        self.assertIn("res.plan.modos.magnitude", keys)
        self.assertEqual(keys["res.plan.modos.magnitude"][0], "m3")
        self.assertFalse([key for key in keys if key.endswith(("production_t", "target_t"))])
        self.assertNotIn("res.plan.modos.per.resto.years", keys)
        self.assertEqual(self.read("modos"), plan)
        self.assertEqual(self.read("modos").front("oeste").z_ref_m, 1060.5)

    def test_values_in_the_project_scope_need_no_version(self) -> None:
        """RF-009-24: sin versión en la declaración, los valores son los del proyecto y se leen sin versión; la clave no tiene fila de versión."""
        plan = make_plan("global", "Global", fronts=(), fills=())
        declaration = plan_store.Declaration("Valores de prueba", "Samuel (IMGA)", "Plan del proyecto", "document", "ADOPTADO")
        self.edit(plan, declaration)
        self.assertEqual({scope_uid for _v, scope_uid, _r in self.parameters("global").values()}, {""})
        self.assertEqual(self.read("global", None), plan)
        self.assertEqual(self.read("global"), plan)  # la versión sin valor propio lee el del proyecto

    # --- Edición ---------------------------------------------------------------------------------------------------------------

    def test_edit_keeps_the_codes_and_renames(self) -> None:
        """RF-022-08, D-18: renombrar el plan, un periodo o un frente **no cambia su código** ni su fila (la misma ``fid``, quién la creó y cuándo); un periodo nuevo recibe su código del
        nombre; un valor cambiado es un ``change`` con su motivo (la revisión sube) y uno igual no se vuelve a escribir."""
        plan = make_plan("edicion", "Edición")
        self.edit(plan)
        before = self.rows("res_plan", "edicion")[0]
        fids = dict(self.query("SELECT code, fid FROM res_plan_period WHERE plan = 'edicion'"))
        revs = {key: rev for key, (_v, _s, rev) in self.parameters("edicion").items()}
        shares = {"f1": {"a1": 25.0, "a2": 50.0, "a3": 50.0, "a4": 50.0, "a5": 25.0}, "f2": {"a1": 75.0, "a2": 50.0, "a3": 50.0, "a4": 50.0, "a5": 75.0}}
        edited = plan.renamed("Edición nueva").with_period(plan.period("a1").renamed("Primero")).with_period(model.Period("a5", "A5", "years", years=2.0))
        edited = edited.with_front(_front(edited, "f1", name="Oeste", shares=shares["f1"])).with_front(_front(edited, "f2", shares=shares["f2"]))
        self.assertEqual(edited.new_code("period", "A5"), "a5_2")  # a5 ya está: un nombre igual no lo repite
        done = self.edit(edited)
        self.assertFalse(done.created)
        after = self.rows("res_plan", "edicion")[0]
        self.assertEqual((after[0], after[1], after[2], after[3], after[4]), ("edicion", "Edición nueva", before[2], before[3], before[4]))
        now = dict(self.query("SELECT code, fid FROM res_plan_period WHERE plan = 'edicion'"))
        self.assertEqual({code: fid for code, fid in now.items() if code != "a5"}, fids)  # las filas de siempre, las mismas
        self.assertGreater(now["a5"], max(fids.values()))
        self.assertEqual(self.rows("res_plan_period", "edicion")[0], ("a1", 1, "Primero"))
        self.assertEqual(self.rows("res_plan_front", "edicion")[0], ("f1", 1, "Oeste"))
        self.assertEqual(self.read("edicion"), edited)
        changed = {key for key, (_v, _s, rev) in self.parameters("edicion").items() if revs.get(key, 0) != rev}
        self.assertIn("res.plan.edicion.share.f1.a1", changed)
        self.assertNotIn("res.plan.edicion.production_t", changed)  # sin cambio, sin revisión
        self.assertEqual(set(done.written), changed)
        self.assertEqual(self.parameters("edicion")["res.plan.edicion.share.f1.a1"][2], 2)
        (entry,) = self.query("SELECT h.action, h.reason FROM gb_parameter_history AS h JOIN gb_parameter AS p ON p.uid = h.parameter_uid "
                              "WHERE p.key = 'res.plan.edicion.share.f1.a1' AND h.rev = 2")
        self.assertEqual(entry, ("change", "Prueba del plan de avances"))
        created = self.query("SELECT h.action FROM gb_parameter_history AS h JOIN gb_parameter AS p ON p.uid = h.parameter_uid WHERE p.key = 'res.plan.edicion.share.f1.a5'")
        self.assertEqual(created, [("create",)])

    def test_delete_elements_and_reuse_a_code_without_inheriting(self) -> None:
        """RF-022-08, D-18: quitar un periodo o un frente borra su fila y deja sus parámetros en el historial; **volver a crear un código no hereda lo del anterior**: lo que el
        elemento nuevo no declara se vacía (``change`` a ``None``), también el modo."""
        plan = make_plan("borrado", "Borrado")
        self.edit(plan)
        fewer = plan.without_period("a4").without_front("f2").with_front(_front(plan.without_period("a4"), "f1", shares={"a1": 100.0, "a2": 100.0, "a3": 100.0}))
        fewer = fewer.without_fill("relleno_a1")
        self.edit(fewer)
        self.assertEqual([row[0] for row in self.rows("res_plan_period", "borrado")], ["a1", "a2", "a3"])
        self.assertEqual([row[0] for row in self.rows("res_plan_front", "borrado")], ["f1"])
        self.assertEqual([row[0] for row in self.query("SELECT code FROM res_plan_fill WHERE plan = 'borrado'")], ["escombrera_a1"])
        self.assertEqual(self.read("borrado"), fewer)
        self.assertIn("res.plan.borrado.per.a4.years", self.parameters("borrado"))  # el parámetro del borrado queda
        self.assertEqual(self.parameters("borrado")["res.plan.borrado.per.a4.years"][0], 1.0)
        again = fewer.with_period(model.Period("a4", "Otro", "target", target_t=50000.0))
        again = again.with_front(_front(again, "f1", shares={"a1": 100.0, "a2": 100.0, "a3": 100.0, "a4": 100.0}))
        self.edit(again)
        reread = self.read("borrado")
        self.assertEqual(reread.period("a4"), model.Period("a4", "Otro", "target", None, 50000.0, None))
        self.assertEqual(reread, again)
        self.assertIsNone(self.parameters("borrado")["res.plan.borrado.per.a4.years"][0])  # vaciado, no heredado
        self.assertEqual(self.parameters("borrado")["res.plan.borrado.per.a4.mode"][0], "target")

    def test_delete_a_plan_keeps_its_parameters(self) -> None:
        """RF-022-08: borrar un plan quita sus filas de las cuatro tablas (una operación ``res.edit_plan``) y no toca sus parámetros ni lo de otros planes."""
        keep = make_plan("queda", "Queda")
        gone = make_plan("se_va", "Se va")
        self.edit(keep)
        self.edit(gone)
        count = len(self.parameters("se_va"))
        done = plan_store.delete_plan(self.project, "se_va")
        self.assertEqual((done.plan, done.created, done.written), (None, False, ()))
        for table in plan_store.TABLES:
            self.assertEqual(self.query(f"SELECT COUNT(*) FROM {table} WHERE code = 'se_va'" if table == "res_plan" else f"SELECT COUNT(*) FROM {table} WHERE plan = 'se_va'"), [(0,)])
        self.assertIsNone(self.read("se_va"))
        self.assertEqual(len(self.parameters("se_va")), count)
        self.assertEqual(self.read("queda"), keep)
        with self.assertRaises(ValueError):
            plan_store.delete_plan(self.project, "se_va")

    # --- Rechazos --------------------------------------------------------------------------------------------------------------

    def test_rejections_write_nothing(self) -> None:
        """RF-022-10, §8 de la spec: los repartos que no suman 100 % (nombrando el periodo y la suma), los dominios solapados, una producción cero, un nombre vacío o repetido, un nombre de
        plan ya usado y la edición que no cambia nada **no registran ni una operación fallida**, ni un parámetro, ni una fila."""
        plan = make_plan("rechazo", "Rechazo")
        self.edit(plan)
        other = make_plan("otro", "Otro", fronts=(), fills=())
        self.edit(other)
        code = "rechazo"
        short = plan.with_front(_front(plan, "f1", shares={"a1": 50.0, "a2": 50.0, "a3": 50.0, "a4": 49.0}))
        with self.assertRaises(messages.ResError) as caught:
            self.edit(short)
        self.assertEqual((caught.exception.code, caught.exception.value), ("res.advance_share_sum", 99.0))
        self.assertIn("«A4»", caught.exception.text)
        cases = {
            "shares": lambda: self.edit(short),
            "overlap": lambda: self.edit(plan.with_front(_front(plan, "f2", domain=("Fase 3", "Fase 1")))),
            "production": lambda: self.edit(plan.__class__(**{**_fields(plan), "production_t": 0.0})),
            "empty name": lambda: self.edit(plan.with_period(plan.period("a1").renamed(" "))),
            "repeated name": lambda: self.edit(plan.with_period(plan.period("a1").renamed("a2"))),
            "plan name": lambda: self.edit(plan.renamed("OTRO")),
            "magnitude": lambda: self.edit(plan.__class__(**{**_fields(plan), "production_m3": 5.0})),
        }
        for label, run in cases.items():
            self.assertNothingWritten(label, code, run)
        with self.assertRaises(model.PlanError) as caught_plan:
            self.edit(plan.renamed("OTRO"))
        self.assertEqual([item.code for item in caught_plan.exception.problems], ["res.plan_name_repeated"])
        self.assertNothingWritten("no change", code, lambda: self.edit(plan), ValueError)  # no cambia nada
        self.assertNothingWritten("no declaration", code, lambda: self.edit(plan.__class__(**{**_fields(plan), "turn_radius_m": 7.0}), None), ValueError)
        self.assertEqual(self.read(code), plan)

    def test_a_value_that_fails_inside_the_transaction_leaves_nothing(self) -> None:
        """RF-008-01, RF-011-25: lo que falla dentro de la transacción (un origen en blanco, que ``ParameterStore`` rechaza) la deshace entera —ni tablas, ni filas, ni parámetros— y
        deja la operación «fallida» con su motivo."""
        plan = make_plan("falla", "Falla")
        blank = plan_store.Declaration(source=" ", decided_by="Samuel (IMGA)", reason="Prueba", source_kind="document", kind="HIPÓTESIS", version=self.v1.code)
        ops = self.operations()
        with self.assertRaises(ParamError):
            self.edit(plan, blank)
        self.assertEqual(self.operations(), ops + 1)
        (status, reason) = self.query("SELECT status, status_reason FROM gb_operation WHERE op_type = 'res.edit_plan' ORDER BY started_at DESC, uid DESC LIMIT 1")[0]
        self.assertEqual(status, "failed")
        self.assertTrue(reason)
        self.assertEqual(self.rows("res_plan", "falla"), [])
        self.assertEqual(self.parameters("falla"), {})
        self.assertIsNone(self.read("falla"))

    def test_a_frozen_or_unknown_version_is_rejected(self) -> None:
        """RF-009-04: una versión que no existe se rechaza antes de registrar nada (``VersionError``)."""
        plan = make_plan("version", "Versión")
        unknown = plan_store.Declaration("x", "y", "z", "document", "HIPÓTESIS", "V99")
        ops = self.operations()
        with self.assertRaises(errors.GeoblenderError):
            self.edit(plan, unknown)
        self.assertEqual(self.operations(), ops)

    def test_the_operation_reads_no_parameter(self) -> None:
        """Trampa de plan 022 §2.1 (``begin_operation`` crea la fila «sin confirmar» de lo que lee): ``res.edit_plan`` no lee parámetros —solo los escribe en su transacción—, así que
        no deja ninguna fila del proyecto ni ninguna anotada como leída."""
        plan = make_plan("trampa", "Trampa")
        done = self.edit(plan)
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_operation_param WHERE operation_uid = ?", done.operation_uid), [(0,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_parameter WHERE scope = 'project' AND key LIKE 'res.plan.%'"), [(0,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_operation_io WHERE operation_uid = ? AND direction = 'in'", done.operation_uid), [(0,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_operation_io WHERE operation_uid = ? AND direction = 'out'", done.operation_uid), [(4,)])


if __name__ == "__main__":
    unittest.main()
