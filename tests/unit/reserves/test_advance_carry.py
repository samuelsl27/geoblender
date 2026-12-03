# SPDX-License-Identifier: GPL-3.0-or-later
"""El par de superficies de «Traer las pistas al avance siguiente…» (spec 022, T65; HU-022-3; RF-022-31, RF-022-17; D-20; plan 022 S-5).

``reserves`` **nombra** el MDT del periodo y el del siguiente (``res_mdt_<plan>_<k>``, ADR-0034) y se los da a ``design.road_carry``, que no sabe de planes ni de avances: así no se amplía la lista cerrada de
lo que ``reserves`` importa de ``design`` (``test_reserves_design_imports``). Estas pruebas son **puras** (sin proyecto): el periodo siguiente, el último periodo, un periodo que no existe y el plan sin
avances en la versión; las que leen el proyecto están en ``milestone_advance_road.py``.
"""

from __future__ import annotations

import unittest

from tests.support.package import import_geoblender

advance_carry = import_geoblender("reserves.advance_carry")
plan_model = import_geoblender("reserves.plan_model")
res_messages = import_geoblender("reserves.messages")
res_provenance = import_geoblender("reserves.provenance")
params = import_geoblender("reserves.params")


def plan(periods: int = 4) -> object:
    return plan_model.Plan("pl01", "Plan de la cantera", periods=tuple(plan_model.Period(f"a{k}", f"Año {k}", "years", 1.0) for k in range(1, periods + 1)))


class PairTest(unittest.TestCase):
    def test_a_the_pair_is_the_mdt_of_the_period_and_the_one_of_the_next(self) -> None:
        """RF-022-31, RF-022-17, ADR-0034: el par de un periodo es su MDT y el del periodo siguiente del mismo plan, con los nombres que dio la persona (``res_mdt_<plan>_<periodo>``); el último
        periodo no tiene par."""
        found = advance_carry.period_pair(plan(), "a2")
        self.assertEqual((found.plan, found.plan_name, found.period, found.period_name, found.next_period, found.next_name),
                         ("pl01", "Plan de la cantera", "a2", "Año 2", "a3", "Año 3"))
        self.assertEqual((found.source, found.target), ("res_mdt_pl01_a2", "res_mdt_pl01_a3"))
        self.assertEqual(found.source, res_provenance.dataset_name(res_provenance.ADVANCE_SURFACE, "pl01_a2"))
        self.assertEqual([(item.period, item.next_period) for item in advance_carry.pairs_of(plan())], [("a1", "a2"), ("a2", "a3"), ("a3", "a4")])
        self.assertEqual(advance_carry.pairs_of(plan(1)), ())

    def test_b_the_last_period_and_an_unknown_one_are_refused_naming_the_plan_and_the_period(self) -> None:
        """RF-022-31: el periodo elegido es el último del plan, o no existe: rechazo que nombra el plan y el periodo (``res.carry_last_period``, ``res.carry_unknown_period``), en los dos idiomas y sin
        marcadores sin rellenar."""
        for period, code in (("a4", "res.carry_last_period"), ("a9", "res.carry_unknown_period")):
            with self.subTest(period=period), self.assertRaises(res_messages.ResError) as caught:
                advance_carry.period_pair(plan(), period)
            self.assertEqual(caught.exception.code, code)
            for language in ("es", "en"):
                text = caught.exception.text_in(language)
                self.assertNotIn("{", text)
                self.assertIn("Plan de la cantera", text)
            self.assertIn("Año 4" if period == "a4" else "a9", caught.exception.text_in("es"))
        self.assertEqual(res_messages.lookup("res.carry_last_period").severity, "error")

    def test_c_the_pair_names_the_guided_ramps_of_each_front_and_where_they_go(self) -> None:
        """RF-022-31 con la DIFF-022j, RF-032-22: el par de un periodo dice, por cada frente que tiene rampas por guía en él, sus códigos, la clave que las nombra, **la clave del
        mismo frente en el periodo siguiente** (adonde se traen) y las que ya tiene ese avance, con el lugar para una persona; los frentes sin rampas en el periodo no salen."""
        base = plan()
        east = plan_model.Front("este", "Este", ("A",), ramps={"a1": ("rampa_e",), "a2": ("rampa_e2",)})
        west = plan_model.Front("oeste", "Oeste", ("B",), ramps={"a2": ("rampa_o",)})
        with_ramps = plan_model.Plan(base.code, base.name, periods=base.periods, fronts=(east, west))
        (item,) = advance_carry.period_pair(with_ramps, "a1").ramps
        self.assertEqual((item.front, item.front_name, item.codes, item.held), ("este", "Este", ("rampa_e",), ("rampa_e2",)))
        self.assertEqual((item.source_key, item.key), (params.ramps_key("pl01", "este", "a1"), params.ramps_key("pl01", "este", "a2")))
        self.assertEqual(item.place, "Plan «Plan de la cantera», frente «Este», periodo «Año 1»")
        found = advance_carry.period_pair(with_ramps, "a2").ramps
        self.assertEqual([(item.front, item.codes, item.key, item.held) for item in found],
                         [("este", ("rampa_e2",), params.ramps_key("pl01", "este", "a3"), ()), ("oeste", ("rampa_o",), params.ramps_key("pl01", "oeste", "a3"), ())])
        self.assertEqual(advance_carry.period_pair(with_ramps, "a3").ramps, ())
        self.assertEqual(advance_carry.period_pair(base, "a1").ramps, ())


if __name__ == "__main__":
    unittest.main()
