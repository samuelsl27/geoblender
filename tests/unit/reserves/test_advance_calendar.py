# SPDX-License-Identifier: GPL-3.0-or-later
"""El calendario del plan de avances (spec 022, T11; HU-022-2; RF-022-08, 09; plan 022 §5.4 A7; D-4, D-19; H-7).

Sin proyecto: ``schedule`` y ``front_targets`` son funciones **puras** del plan (producción, años, objetivos, fecha de inicio y días por año), sin estado ni caché. Por eso «cambiar la
producción» solo puede traducirse en obsolescencia por el grafo de la 008: aquí se prueba que lo calculado depende **únicamente** de las entradas (otra producción, otras
fechas y otros objetivos, y la misma entrada, el mismo resultado); la prueba con proyecto llega en la T32. Los datos, los de ``tests.support.plan_data`` (cuatro periodos de un año a
100.000 t/año desde 2027-01-01, el año de 365,25 días y el redondeo al día más próximo, la mitad hacia arriba, ``end_date_by_hand``).
"""

from __future__ import annotations

import datetime
import unittest
from typing import Any

from tests.support import plan_data as pdata
from tests.support.package import import_geoblender

calendar = import_geoblender("reserves.advance_calendar")
model = import_geoblender("reserves.plan_model")
messages = import_geoblender("reserves.messages")
core_params = import_geoblender("core.params")

ParamError = core_params.ParamError
START = datetime.date(2027, 1, 1)


def years_period(code: str, years: float) -> Any:
    return model.Period(code, code.upper(), "years", years=years)


def target_period(code: str, target: float, magnitude: str = "t") -> Any:
    return model.Period(code, code.upper(), "target", **{f"target_{magnitude}": target})


def rest_period(code: str = "resto") -> Any:
    return model.Period(code, "Resto", "rest")


def make_plan(periods: tuple[Any, ...], **changes: Any) -> Any:
    """Un plan sin frentes a 100.000 t/año desde 2027-01-01; ``changes`` sustituye a sus campos."""
    base: dict[str, Any] = dict(start_date="2027-01-01", production_t=100000.0, periods=periods)
    base.update(changes)
    return model.Plan("cantera", "Cantera", **base)


def four_periods() -> Any:
    data = pdata.four_periods_proportional()
    return make_plan(tuple(years_period(f"a{number}", item.years) for number, item in enumerate(data.periods, start=1)))


def two_fronts(plan: Any, shares: tuple[tuple[float, ...], tuple[float, ...]]) -> Any:
    """``plan`` con dos frentes en dominios distintos y el reparto de cada uno por periodo."""
    fronts = tuple(model.Front(code, code.upper(), (f"Fase {code}",), shares={period.code: value for period, value in zip(plan.periods, row)})
                   for code, row in zip(("f1", "f2"), shares))
    return model.Plan(plan.code, plan.name, **{**{attr: getattr(plan, attr) for attr in ("start_date", "production_t", "production_m3", "magnitude", "days_per_year")},
                                                "periods": plan.periods, "fronts": fronts})


class HandCalendarTest(unittest.TestCase):
    """Los cuatro periodos proporcionales de ``plan_data`` a mano: acumulados, fechas y frentes 50/50 (RF-022-08, 09)."""

    def test_four_periods_of_a_year_match_the_hand_calendar(self) -> None:
        """RF-022-08, 09: producción × años por periodo; acumulados 100.000, 200.000, 300.000 y 400.000 t; el fin de cada periodo es ``end_date_by_hand`` (365,25 días); el inicio
        del primero es la fecha de inicio y el de cada uno, el fin del anterior; los años son el dato exacto."""
        data = pdata.four_periods_proportional()
        dates = calendar.schedule(four_periods())
        self.assertEqual([item.period for item in dates], ["a1", "a2", "a3", "a4"])
        self.assertEqual([item.cumulative for item in dates], [100000.0, 200000.0, 300000.0, 400000.0])
        self.assertEqual([item.cumulative for item in dates], data.cumulative_targets())
        self.assertEqual([item.target for item in dates], [100000.0] * 4)
        self.assertEqual([item.years for item in dates], [1.0] * 4)
        self.assertEqual(dates[0].start, data.start)
        for number, item in enumerate(dates, start=1):
            with self.subTest(period=item.period):
                self.assertEqual(item.end, pdata.end_date_by_hand(data.start, float(number), data.days_per_year))
                self.assertIsInstance(item.end, datetime.date)
                self.assertFalse(item.rest)
        self.assertEqual([item.start for item in dates[1:]], [item.end for item in dates[:-1]])
        self.assertEqual(dates[0].end, datetime.date(2028, 1, 1))  # 365,25 → 365 días
        self.assertEqual(dates[3].end, datetime.date(2031, 1, 1))  # 1461 días

    def test_two_fronts_at_fifty_percent_have_half_of_every_cumulative_target(self) -> None:
        """RF-022-09: el objetivo acumulado de cada frente es Σ reparto × objetivo: 50.000, 100.000, 150.000 y 200.000 t, y el objetivo de su periodo, 50.000 t."""
        plan = two_fronts(four_periods(), ((50.0,) * 4, (50.0,) * 4))
        data = pdata.four_periods_proportional()
        found = calendar.front_targets(plan, calendar.schedule(plan))
        self.assertEqual(len(found), 8)
        for share in pdata.two_fronts_5050():
            rows = [item for item in found if item.front == share.code.lower()]
            self.assertEqual([item.period for item in rows], ["a1", "a2", "a3", "a4"])
            self.assertEqual([item.cumulative for item in rows], data.cumulative_targets_of(share))
            self.assertEqual([item.period_target for item in rows], [50000.0] * 4)

    def test_uneven_shares_accumulate_each_front_with_its_own_share_of_each_period(self) -> None:
        """RF-022-09: con 60/40 y luego 30/70 y 10/90, el acumulado del frente 1 es 0,6·T1, 0,6·T1 + 0,3·T2… (cada periodo con **su** reparto, no el último)."""
        plan = two_fronts(four_periods().without_period("a4"), ((60.0, 30.0, 10.0), (40.0, 70.0, 90.0)))
        found = {(item.front, item.period): item for item in calendar.front_targets(plan, calendar.schedule(plan))}
        self.assertEqual([found["f1", code].period_target for code in ("a1", "a2", "a3")], [60000.0, 30000.0, 10000.0])
        self.assertEqual([found["f1", code].cumulative for code in ("a1", "a2", "a3")], [60000.0, 90000.0, 100000.0])
        self.assertEqual([found["f2", code].cumulative for code in ("a1", "a2", "a3")], [40000.0, 110000.0, 200000.0])
        for code, total in (("a1", 100000.0), ("a2", 200000.0), ("a3", 300000.0)):  # los frentes suman el acumulado del periodo
            self.assertEqual(found["f1", code].cumulative + found["f2", code].cumulative, total)

    def test_the_end_is_rounded_over_the_accumulated_years_half_up(self) -> None:
        """RF-022-09, S-3: 730,5 días → 731 y 182,625 → 183; el redondeo es del **acumulado** (dos medios años: 183 y 365, no 183 y 366); la mitad va hacia arriba (1 año de 364,5
        días → 365; ``round`` de Python daría 364)."""
        two_years = calendar.schedule(make_plan((years_period("a1", 2.0),)))
        self.assertEqual(two_years[0].end, START + datetime.timedelta(days=731))
        half = calendar.schedule(make_plan((years_period("a1", 0.5),)))
        self.assertEqual(half[0].end, START + datetime.timedelta(days=183))
        halves = calendar.schedule(make_plan((years_period("a1", 0.5), years_period("a2", 0.5))))
        self.assertEqual([item.days for item in halves], [183, 182])
        self.assertEqual(halves[1].end, START + datetime.timedelta(days=365))
        up = calendar.schedule(make_plan((years_period("a1", 1.0),), days_per_year=364.5))
        self.assertEqual(up[0].end, START + datetime.timedelta(days=365))
        self.assertEqual(up[0].end, pdata.end_date_by_hand(START, 1.0, 364.5))

    def test_other_days_per_year_and_the_default(self) -> None:
        """D-19: ``days_per_year`` del plan manda (360 → un año = 360 días); sin él, 365,25."""
        plan = make_plan((years_period("a1", 1.0), years_period("a2", 2.5)), days_per_year=360.0)
        dates = calendar.schedule(plan)
        self.assertEqual([item.end for item in dates], [pdata.end_date_by_hand(START, years, 360.0) for years in (1.0, 3.5)])
        self.assertEqual(dates[1].end, START + datetime.timedelta(days=1260))
        self.assertIsNone(make_plan((years_period("a1", 1.0),)).days_per_year)
        default = calendar.schedule(make_plan((years_period("a1", 1.0),), days_per_year=None))
        self.assertEqual(default[0].end, pdata.end_date_by_hand(START, 1.0, 365.25))


class ModesTest(unittest.TestCase):
    """«Por duración», «por objetivo» y «el resto» (RF-022-08)."""

    def test_mixed_modes_with_the_rest_taking_what_is_left(self) -> None:
        """RF-022-08: p1 por duración (1,5 años → 150.000 t), p2 por objetivo (250.000 t → 2,5 años) y el resto de un total de 700.000 t (300.000 t → 3 años): acumulados 150.000,
        400.000 y 700.000 t; años acumulados 1,5, 4 y 7; el resto lo señala."""
        plan = make_plan((years_period("p1", 1.5), target_period("p2", 250000.0), rest_period()))
        dates = calendar.schedule(plan, total=700000.0)
        self.assertEqual([item.target for item in dates], [150000.0, 250000.0, 300000.0])
        self.assertEqual([item.cumulative for item in dates], [150000.0, 400000.0, 700000.0])
        self.assertEqual([item.years for item in dates], [1.5, 2.5, 3.0])
        self.assertEqual([item.rest for item in dates], [False, False, True])
        self.assertEqual([item.end for item in dates], [pdata.end_date_by_hand(START, years, 365.25) for years in (1.5, 4.0, 7.0)])
        self.assertEqual(dates[0].end, START + datetime.timedelta(days=548))  # 547,875 → 548
        self.assertEqual(dates[1].start, dates[0].end)

    def test_a_target_period_has_target_over_production_years_exactly(self) -> None:
        """RF-022-08: la duración «por objetivo» es objetivo / producción, el dato float64 exacto; se presenta con dos decimales y el dato no se redondea."""
        plan = make_plan((target_period("p1", 100000.0),), production_t=300000.0)
        item = calendar.schedule(plan)[0]
        self.assertEqual(item.years, 100000.0 / 300000.0)
        self.assertNotEqual(item.years, 0.33)
        self.assertEqual(calendar.shown_years(item.years), 0.33)
        self.assertEqual(calendar.YEARS_DECIMALS, 2)
        self.assertEqual(calendar.shown_years(1.005 + 1.0), round(2.005, 2))

    def test_a_years_period_has_production_times_years(self) -> None:
        """RF-022-08: «por duración» es producción × años."""
        item = calendar.schedule(make_plan((years_period("p1", 0.4),), production_t=250000.0))[0]
        self.assertEqual((item.target, item.cumulative, item.years), (250000.0 * 0.4, 250000.0 * 0.4, 0.4))

    def test_the_rest_with_a_negative_target_is_rejected_naming_period_and_amount(self) -> None:
        """RF-022-08, §8: si los anteriores ya pasan del total, el resto tendría un objetivo negativo: ``res.advance_rest_negative`` con el periodo, el valor y la unidad; un resto de
        cero (los anteriores agotan el total justo) tampoco tiene duración y se rechaza igual."""
        plan = make_plan((years_period("p1", 3.0), target_period("p2", 100000.0), rest_period()))
        with self.assertRaises(messages.ResError) as caught:
            calendar.schedule(plan, total=300000.0)
        self.assertEqual(caught.exception.code, "res.advance_rest_negative")
        self.assertEqual(caught.exception.value, -100000.0)
        self.assertIn("«Resto»", caught.exception.text)
        self.assertIn("-100000 t", caught.exception.text)
        with self.assertRaises(messages.ResError) as caught:
            calendar.schedule(plan, total=400000.0)
        self.assertEqual((caught.exception.code, caught.exception.value), ("res.advance_rest_negative", 0.0))
        calendar.schedule(plan, total=400001.0)  # un solo t de resto sí vale

    def test_the_rest_without_the_reachable_total_is_a_program_error_and_a_total_without_rest_is_ignored(self) -> None:
        """RF-022-08: el total alcanzable lo da quien prepara el cálculo; sin él no se puede dar un resto (``ValueError``) y sin resto el total no cuenta."""
        with self.assertRaises(ValueError):
            calendar.schedule(make_plan((years_period("p1", 1.0), rest_period())))
        plan = four_periods()
        self.assertEqual(calendar.schedule(plan, total=1.0), calendar.schedule(plan))

    def test_a_plan_without_periods_has_no_calendar(self) -> None:
        """Sin periodos no hay nada que fechar (y no se rechaza: lo que falta lo dice ``Plan.missing``)."""
        self.assertEqual(calendar.schedule(make_plan(())), ())
        self.assertEqual(calendar.front_targets(make_plan(()), ()), ())

    def test_the_magnitude_chooses_the_keys_and_the_unit(self) -> None:
        """D-4: con ``m3`` se leen ``production_m3`` y ``target_m3``, las cifras son m³ y el resto negativo lo dice en m³."""
        plan = model.Plan("cantera", "Cantera", start_date="2027-01-01", production_m3=60000.0, magnitude="m3",
                          periods=(model.Period("p1", "P1", "years", years=2.0), target_period("p2", 90000.0, "m3"), rest_period()))
        dates = calendar.schedule(plan, total=300000.0)
        self.assertEqual([item.target for item in dates], [120000.0, 90000.0, 90000.0])
        self.assertEqual([item.years for item in dates], [2.0, 1.5, 1.5])
        with self.assertRaises(messages.ResError) as caught:
            calendar.schedule(plan, total=100000.0)
        self.assertEqual(caught.exception.code, "res.advance_rest_negative")
        self.assertIn("m³", caught.exception.text)


class RejectionsTest(unittest.TestCase):
    """Lo que no se calcula: rangos, lo que falta y la fecha (RF-022-08, 09; RF-008-03)."""

    def test_a_production_of_zero_or_less_is_rejected_with_its_range(self) -> None:
        """RF-008-03: la producción ≤ 0 se rechaza con la clave y el rango (0; ∞), sin calcular nada."""
        for value in (0.0, -5.0):
            with self.subTest(production=value), self.assertRaises(ParamError) as caught:
                calendar.schedule(make_plan((years_period("a1", 1.0),), production_t=value))
            self.assertEqual(caught.exception.code, "core.param_out_of_range")
            self.assertIn("res.plan.cantera.production_t", caught.exception.text)
            self.assertIn("(0", caught.exception.text)

    def test_a_period_without_duration_or_target_is_rejected_with_its_range(self) -> None:
        """RF-008-03: un periodo de duración 0 o negativa, o de objetivo 0, se rechaza con su clave y su rango."""
        for period, key in ((years_period("a1", 0.0), "res.plan.cantera.per.a1.years"), (years_period("a1", -1.0), "res.plan.cantera.per.a1.years"),
                            (target_period("a1", 0.0), "res.plan.cantera.per.a1.target_t")):
            with self.subTest(key=key, period=period), self.assertRaises(ParamError) as caught:
                calendar.schedule(make_plan((period,)))
            self.assertEqual(caught.exception.code, "core.param_out_of_range")
            self.assertIn(key, caught.exception.text)

    def test_days_per_year_of_zero_or_less_is_rejected_with_its_range(self) -> None:
        """D-19: los días del año en (0; ∞)."""
        with self.assertRaises(ParamError) as caught:
            calendar.schedule(make_plan((years_period("a1", 1.0),), days_per_year=0.0))
        self.assertIn("res.plan.cantera.days_per_year", caught.exception.text)

    def test_what_is_missing_is_rejected_naming_the_key(self) -> None:
        """RF-022-08: sin producción, sin fecha de inicio, sin modo de un periodo o sin su duración o su objetivo, ``res.advance_param_missing`` con la clave y el plan."""
        cases = {
            "res.plan.cantera.production_t": make_plan((years_period("a1", 1.0),), production_t=None),
            "res.plan.cantera.start_date": make_plan((years_period("a1", 1.0),), start_date=None),
            "res.plan.cantera.per.a1.mode": make_plan((model.Period("a1", "A1"),)),
            "res.plan.cantera.per.a1.years": make_plan((model.Period("a1", "A1", "years"),)),
            "res.plan.cantera.per.a1.target_t": make_plan((model.Period("a1", "A1", "target"),)),
        }
        for key, plan in cases.items():
            with self.subTest(key=key), self.assertRaises(messages.ResError) as caught:
                calendar.schedule(plan)
            self.assertEqual((caught.exception.code, caught.exception.value), ("res.advance_param_missing", key))
            self.assertIn("«Cantera»", caught.exception.text)
        m3 = make_plan((years_period("a1", 1.0),), magnitude="m3", production_t=None)
        with self.assertRaises(messages.ResError) as caught:
            calendar.schedule(m3)
        self.assertEqual(caught.exception.value, "res.plan.cantera.production_m3")

    def test_an_invalid_start_date_is_rejected_with_its_value(self) -> None:
        """RF-022-08: una fecha que no es AAAA-MM-DD o no existe se rechaza con el valor (``res.plan_invalid`` con la nota ``res.plan_start_date``); las demás formas ISO tampoco valen."""
        for text in ("2027-02-30", "27-1-1", "2027/01/01", "20270101", "2027-W01-1", "mañana"):
            with self.subTest(text=text), self.assertRaises(model.PlanError) as caught:
                calendar.schedule(make_plan((years_period("a1", 1.0),), start_date=text))
            self.assertEqual([problem.code for problem in caught.exception.problems], ["res.plan_start_date"])
            self.assertIn(text, caught.exception.text)

    def test_a_front_without_share_in_a_period_is_rejected(self) -> None:
        """RF-022-10: un frente sin reparto en un periodo no tiene objetivo: ``res.advance_param_missing`` con su clave (un reparto vacío no cuenta cero en silencio, aunque los demás sumen 100 %)."""
        free = two_fronts(four_periods(), ((100.0,) * 4, (0.0,) * 4)).with_front(model.Front("f2", "F2", ("Fase f2",), shares={}))
        with self.assertRaises(messages.ResError) as caught:
            calendar.front_targets(free, calendar.schedule(free))
        self.assertEqual((caught.exception.code, caught.exception.value), ("res.advance_param_missing", "res.plan.cantera.share.f2.a1"))


class PurityTest(unittest.TestCase):
    """Sin estado ni caché: todo sale de las entradas (RF-022-09)."""

    def test_the_same_input_gives_the_same_calendar_and_the_plan_is_not_touched(self) -> None:
        """RF-022-09: dos llamadas con la misma entrada dan lo mismo (valor por valor) y el plan no cambia."""
        plan = make_plan((years_period("p1", 1.5), target_period("p2", 250000.0), rest_period()))
        before = plan.values()
        first, second = calendar.schedule(plan, total=700000.0), calendar.schedule(plan, total=700000.0)
        self.assertEqual(first, second)
        self.assertEqual(plan.values(), before)

    def test_changing_the_production_changes_every_date_and_figure_with_no_memory_of_the_old_one(self) -> None:
        """RF-022-09: al doblar la producción, los objetivos «por duración» se doblan y las duraciones «por objetivo» se parten por la mitad; volver a la primera da la primera: nada
        queda guardado entre llamadas. Que eso deje obsoletos los avances y las cifras es del grafo de la 008 (prueba con proyecto en la T32)."""
        def plan_with(production: float) -> Any:
            return make_plan((years_period("p1", 1.0), target_period("p2", 200000.0)), production_t=production)
        base = calendar.schedule(plan_with(100000.0))
        doubled = calendar.schedule(plan_with(200000.0))
        self.assertEqual([item.target for item in base], [100000.0, 200000.0])
        self.assertEqual([item.target for item in doubled], [200000.0, 200000.0])
        self.assertEqual([item.years for item in base], [1.0, 2.0])
        self.assertEqual([item.years for item in doubled], [1.0, 1.0])
        self.assertNotEqual([item.end for item in base], [item.end for item in doubled])
        self.assertEqual(calendar.schedule(plan_with(100000.0)), base)

    def test_the_module_has_no_state_between_calls(self) -> None:
        """RF-022-09 (plan 022 §5.4 A7: «no hay un número guardado aparte»): ni cachés ni variables de módulo que cambien; lo público es lo que la tarea dice."""
        self.assertEqual(sorted(calendar.__all__), sorted(["YEARS_DECIMALS", "FrontTarget", "front_targets", "schedule", "shown_years"]))
        for name in calendar.__all__:
            self.assertFalse(isinstance(getattr(calendar, name), (dict, list, set)), name)


if __name__ == "__main__":
    unittest.main()
