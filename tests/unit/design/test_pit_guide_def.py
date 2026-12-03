# SPDX-License-Identifier: GPL-3.0-or-later
"""La definición de una rampa **por guía** (spec 032, T02; HU-032-1; RF-032-01, RF-032-02 y, de RF-032-03, lo que no necesita geometría;
DIFF-018q en RF-018-15; plan 032 §5.2).

Lo puro: el tipo ``guide`` de ``des.pitramp.{q}.type`` y sus diez valores nuevos (``guide``, ``levels``, ``deviation_m``, ``margin_m``,
``mode``, ``landings``, ``turnouts``, ``switchbacks``, ``hump_m``, ``kv_m``), sin valor por defecto; los de lista se guardan como **texto
JSON canónico** (el tipo ``json`` de ``core.params`` es una lista de números de longitud fija). ``check_ramp`` los comprueba con su campo y su
valor, además de ``g ≤ pd`` y de las cotas (la tope por encima de la de arranque; los rellanos entre las dos); ``guide_values`` los lee.
La espiral y el zig-zag no cambian (sus pruebas, ``test_pit_ramp_def``, sin tocar). Crear, completar, leer y rechazar sobre un proyecto, en
``milestone_pit_guide_def_operation`` (paso «hito»). Los valores son de prueba, inventados.
"""

from __future__ import annotations

import json
import math
import unittest
from typing import Any

import numpy as np

from tests.support.package import import_geoblender
from tests.unit.design.test_pit_ramp_def import PD, values as spiral_values, zigzag

messages = import_geoblender("design.messages")
params = import_geoblender("design.params")
pit_model = import_geoblender("design.pit_model")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
pit_param_check = import_geoblender("design.pit_param_check")
provenance = import_geoblender("design.provenance")

NAME = "RAMPA_GUIA"
CODE = "rampa_guia"
ROAD = "PISTA_PRINCIPAL"
GUIDE_ONLY = ("guide", "levels", "deviation_m", "margin_m", "mode", "landings", "turnouts", "switchbacks", "hump_m", "kv_m")
REQUIRED = ("type", "gradient_pct", "road_profile", "guide", "levels", "deviation_m", "margin_m", "mode", "hump_m")


def guide(**changes: object) -> dict[str, object]:
    """Una rampa por guía válida (valores de prueba): 10 % del fondo a 440 m por la guía 3 de la capa ``guias_rampa``, modo «ampliar», desvío
    de 8 m, margen de 0,5 m y caballón a menos de 6 m; sin rellanos, apartaderos, revueltas ni acuerdo vertical."""
    base: dict[str, object] = {"type": "guide", "gradient_pct": 10.0, "road_profile": "pista_principal",
                               "guide": {"layer": "guias_rampa", "feature": "3"}, "levels": {"start": 400.0, "top": 440.0},
                               "deviation_m": 8.0, "margin_m": 0.5, "mode": "widen", "hump_m": 6.0}
    base.update(changes)
    return {key: value for key, value in base.items() if value is not None}


FULL: dict[str, object] = {
    "landings": {"intermediate": [{"level": 420.0, "length": 20.0}, {"station": 150.0, "length": 15.0}],
                 "final": {"length": 25.0, "width": 12.5}},
    "turnouts": [{"level": 410.0, "length": 15.0, "width": 4.0}, {"station": 300.0, "length": 15.0, "width": 4.0}],
    "switchbacks": {"vertices": [5, 3], "inner_radius": 6.5, "widening": 3.0, "gradient_pct": 0.0},
    "kv_m": 400.0,
}


def check(data: dict[str, object], limit: float = PD) -> Any:
    return pit_ramp_def.check_ramp(NAME, CODE, data, max_gradient_pct=limit, road_profile_name=ROAD)


def key(param: str) -> str:
    return f"des.pitramp.{CODE}.{param}"


class _Case(unittest.TestCase):
    def rejected(self, data: dict[str, object], limit: float = PD) -> Any:
        with self.assertRaises(messages.DesignError) as caught:
            check(data, limit)
        return caught.exception

    def assert_form(self, data: dict[str, object], param: str) -> Any:
        """El valor ``param`` no tiene su forma: ``des.pit_ramp_value_form`` con la rampa, la clave, el valor y el motivo (UI-09)."""
        error = self.rejected(data)
        self.assertEqual((error.code, error.field), ("des.pit_ramp_value_form", key(param)))
        self.assertIn(NAME, error.text)
        self.assertIn(key(param), error.text)
        self.assertTrue(str(error.values["reason"]).strip())
        self.assertNotIn("?", error.text, "ningún marcador sin valor")
        return error


class ValidGuideRampTest(_Case):
    def test_a_guide_ramp_with_only_what_it_needs(self) -> None:
        """RF-032-01, DIFF-018q: el tipo «por guía» con su guía, sus cotas, g, el perfil, el desvío, el margen, el modo y el caballón; sin el
        sentido, el inicio ni la transición, que son de la espiral y el zig-zag; los de lista, en texto JSON canónico."""
        found = check(guide())
        self.assertEqual((found.code, found.name, found.type, found.gradient_pct, found.road_profile, found.deviation_m, found.margin_m,
                          found.mode, found.hump_m), (CODE, NAME, "guide", 10.0, "pista_principal", 8.0, 0.5, "widen", 6.0))
        for attr in ("sense", "start", "transition_m", "turn_radius_m", "min_platform_m", "landings", "turnouts", "switchbacks", "kv_m"):
            with self.subTest(attr=attr):
                self.assertIsNone(getattr(found, attr))
        self.assertEqual(found.guide, '{"layer":"guias_rampa","feature":"3"}')
        self.assertEqual(found.levels, '{"start":400.0,"top":440.0}')
        values = pit_ramp_def.guide_values(found)
        self.assertEqual(values.guide, pit_ramp_def.GuideRef("guias_rampa", "3"))
        self.assertEqual(values.levels, pit_ramp_def.GuideLevels(400.0, 440.0))
        self.assertFalse(values.levels.from_floor)
        self.assertEqual((values.deviation_m, values.margin_m, values.mode, values.hump_m, values.kv_m), (8.0, 0.5, "widen", 6.0, None))
        self.assertEqual((values.landings, values.final_landing, values.turnouts, values.switchbacks), ((), None, (), None))

    def test_a_guide_ramp_with_landings_turnouts_switchbacks_and_kv(self) -> None:
        """RF-032-01, 06, 07, 13 y 14: los rellanos (a una cota o a una abscisa), el rellano final, los apartaderos, las revueltas (vértices de
        la guía, Ri, sobreancho y su pendiente; ordenados) y el acuerdo vertical Kv."""
        found = check(guide(**FULL))
        values = pit_ramp_def.guide_values(found)
        self.assertEqual(values.landings, (pit_ramp_def.Landing(20.0, level=420.0), pit_ramp_def.Landing(15.0, station=150.0)))
        self.assertEqual(values.final_landing, pit_ramp_def.FinalLanding(25.0, 12.5))
        self.assertEqual(values.turnouts, (pit_ramp_def.Turnout(15.0, 4.0, level=410.0), pit_ramp_def.Turnout(15.0, 4.0, station=300.0)))
        self.assertEqual(values.switchbacks, pit_ramp_def.Switchbacks((3, 5), 6.5, 3.0, 0.0))
        self.assertEqual(values.kv_m, 400.0)
        self.assertEqual(json.loads(found.switchbacks), {"vertices": [3, 5], "inner_radius": 6.5, "widening": 3.0, "gradient_pct": 0.0})

    def test_the_json_text_and_the_structure_give_the_same_value(self) -> None:
        """Lo que se teclea («Cambiar parámetro…») y lo que da el diálogo se guardan igual: el mismo texto canónico, con los números en real."""
        typed = check(guide(guide=' { "feature": 3, "layer": "guias_rampa" } ', levels='{"top": 440, "start": 400}',
                            landings=json.dumps(FULL["landings"]), turnouts=json.dumps(FULL["turnouts"]),
                            switchbacks=json.dumps(FULL["switchbacks"])))
        given = check(guide(landings=FULL["landings"], turnouts=FULL["turnouts"], switchbacks=FULL["switchbacks"]))
        for attr in ("guide", "levels", "landings", "turnouts", "switchbacks"):
            with self.subTest(attr=attr):
                self.assertEqual(getattr(typed, attr), getattr(given, attr))
                self.assertIsInstance(getattr(typed, attr), str)

    def test_the_start_may_be_the_floor_and_the_mode_inside(self) -> None:
        """RF-032-01, D-3: la cota de arranque puede ser el fondo (``floor``: la resuelve la geometría, T03) y el modo, «dentro»."""
        values = pit_ramp_def.guide_values(check(guide(levels={"start": "floor", "top": 440.0}, mode="inside")))
        self.assertEqual((values.levels.start, values.levels.top, values.levels.from_floor, values.mode), (None, 440.0, True, "inside"))

    def test_zero_margin_and_zero_hump_are_valid(self) -> None:
        """H-2 y D-7: el margen y la distancia del caballón pueden ser 0 (CE-032-05 usa margen 0)."""
        found = check(guide(margin_m=0.0, hump_m=0.0))
        self.assertEqual((found.margin_m, found.hump_m), (0.0, 0.0))

    def test_the_gradient_may_equal_the_maximum(self) -> None:
        self.assertEqual(check(guide(gradient_pct=PD)).gradient_pct, PD)

    def test_a_guide_ramp_needs_no_landing_turnout_switchback_or_kv(self) -> None:
        """RF-032-06, 07, 13 y 14: los rellanos, los apartaderos, las revueltas y Kv son opcionales (sin ellos, no hay); un objeto o una lista
        vacía es lo mismo que no darlos."""
        values = pit_ramp_def.guide_values(check(guide(landings={}, turnouts=[])))
        self.assertEqual((values.landings, values.final_landing, values.turnouts), ((), None, ()))


class RejectedGuideRampTest(_Case):
    def test_a_missing_value_is_rejected_with_its_field(self) -> None:
        """RF-032-01: sin valor por defecto; cada valor que pide la rampa por guía, con su clave."""
        for param in REQUIRED:
            with self.subTest(param=param):
                error = self.rejected(guide(**{param: None}))
                self.assertEqual((error.code, error.field), ("des.pit_ramp_value_missing", key(param)))

    def test_a_gradient_over_the_maximum_is_rejected(self) -> None:
        """RF-032-01: ``g ≤ pd`` del perfil de pista, como en la 018."""
        error = self.rejected(guide(gradient_pct=PD + 0.5))
        self.assertEqual((error.code, error.field), ("des.pit_ramp_gradient_over", key("gradient_pct")))

    def test_a_value_out_of_range_is_rejected(self) -> None:
        """RF-032-01: el desvío y Kv > 0; el margen y el caballón ≥ 0; el modo, «widen» o «inside»."""
        for param, bad in (("deviation_m", 0.0), ("deviation_m", -1.0), ("margin_m", -0.1), ("hump_m", -1.0), ("kv_m", 0.0),
                           ("mode", "ampliar"), ("deviation_m", math.nan)):
            with self.subTest(param=param, bad=bad):
                error = self.rejected(guide(**{param: bad}))
                self.assertEqual((error.code, error.field), ("des.pit_ramp_value_range", key(param)))

    def test_a_guide_without_its_form_is_rejected(self) -> None:
        """RF-032-03 (sin geometría), UI-09: la guía es la capa y el elemento."""
        for bad in ("no es json", "[1, 2]", {"layer": "", "feature": "3"}, {"layer": "guias"}, {"layer": "guias", "feature": " "},
                    {"layer": "guias", "feature": 3, "z": 1}, {"layer": "guias", "feature": True}, {"layer": "guias", "feature": 2.5}):
            with self.subTest(bad=bad):
                error = self.assert_form(guide(guide=bad), "guide")
                self.assertEqual(error.values["value"], bad if isinstance(bad, str) else json.dumps(bad, ensure_ascii=False))

    def test_levels_without_their_form_are_rejected(self) -> None:
        """RF-032-01: las cotas de arranque (un número o ``floor``) y tope (un número), en m."""
        for bad in ({"start": 400.0}, {"top": 440.0}, {"start": "fondo", "top": 440.0}, {"start": 400.0, "top": "440"},
                    {"start": 400.0, "top": None}, {"start": True, "top": 440.0}, '{"start": 400, "top": NaN}', "400"):
            with self.subTest(bad=bad):
                self.assert_form(guide(levels=bad), "levels")

    def test_a_top_not_above_the_start_is_rejected(self) -> None:
        """RF-032-03: la cota tope no está por encima de la de arranque: la rampa, el campo, las dos cotas."""
        for top in (400.0, 390.0):
            with self.subTest(top=top):
                error = self.rejected(guide(levels={"start": 400.0, "top": top}))
                self.assertEqual((error.code, error.field, error.values["value"], error.values["start"]),
                                 ("des.pit_guide_levels_order", key("levels"), top, 400.0))
                self.assertIn(NAME, error.text)

    def test_landings_without_their_form_are_rejected(self) -> None:
        """RF-032-06: cada rellano, a una cota **o** a una abscisa (≥ 0), con su longitud (> 0); el final, con su largo y su ancho (> 0)."""
        for bad in ({"intermediate": [{"length": 20.0}]}, {"intermediate": [{"level": 420.0, "station": 10.0, "length": 20.0}]},
                    {"intermediate": [{"level": 420.0, "length": 0.0}]}, {"intermediate": [{"station": -1.0, "length": 20.0}]},
                    {"intermediate": {"level": 420.0, "length": 20.0}}, {"final": {"length": 25.0}}, {"final": {"length": 25.0, "width": -1.0}},
                    {"landings": []}, [{"level": 420.0, "length": 20.0}]):
            with self.subTest(bad=bad):
                self.assert_form(guide(landings=bad), "landings")

    def test_a_landing_out_of_the_levels_is_rejected(self) -> None:
        """RF-032-06: un rellano intermedio queda entre la cota de arranque y la tope (sin llegar a ellas)."""
        for level in (400.0, 440.0, 450.0, 380.0):
            with self.subTest(level=level):
                error = self.assert_form(guide(landings={"intermediate": [{"level": level, "length": 20.0}]}), "landings")
                self.assertIn("440", error.values["reason"])
        found = check(guide(levels={"start": "floor", "top": 440.0}, landings={"intermediate": [{"level": 380.0, "length": 20.0}]}))
        self.assertEqual(pit_ramp_def.guide_values(found).landings[0].level, 380.0, "con el fondo, la de abajo la mira la geometría (T03)")

    def test_turnouts_without_their_form_are_rejected(self) -> None:
        """RF-032-14: cada apartadero, a una cota **o** a una abscisa, con su largo y su ancho (> 0), dentro de las cotas de la rampa."""
        for bad in ([{"length": 15.0, "width": 4.0}], [{"level": 410.0, "station": 3.0, "length": 15.0, "width": 4.0}],
                    [{"level": 410.0, "length": 15.0}], [{"level": 410.0, "length": 15.0, "width": 0.0}],
                    [{"level": 445.0, "length": 15.0, "width": 4.0}], {"level": 410.0, "length": 15.0, "width": 4.0}):
            with self.subTest(bad=bad):
                self.assert_form(guide(turnouts=bad), "turnouts")

    def test_switchbacks_without_their_form_are_rejected(self) -> None:
        """RF-032-13 y D-5, H-5: las revueltas en los vértices de la guía que se dicen (números desde 2, sin repetir), con Ri > 0, sobreancho
        ≥ 0 y su pendiente en [0, 100) %."""
        base = dict(FULL["switchbacks"])  # type: ignore[arg-type]
        for change in ({"vertices": []}, {"vertices": [1]}, {"vertices": [3, 3]}, {"vertices": [2.5]}, {"vertices": [True]},
                       {"inner_radius": 0.0}, {"widening": -1.0}, {"gradient_pct": 100.0}, {"gradient_pct": -1.0}, {"extra": 1}):
            with self.subTest(change=change):
                self.assert_form(guide(switchbacks={**base, **change}), "switchbacks")
        missing = {name: value for name, value in base.items() if name != "widening"}
        self.assert_form(guide(switchbacks=missing), "switchbacks")

    def test_a_wrong_type_is_a_program_error(self) -> None:
        with self.assertRaises(TypeError):
            check(guide(guide=5))
        with self.assertRaises(TypeError):
            check(guide(deviation_m="ocho"))
        with self.assertRaises(TypeError):
            check(guide(mode=1))


class SpiralAndZigzagTest(_Case):
    def test_the_spiral_and_the_zigzag_do_not_need_the_guide_values(self) -> None:
        """DIFF-018q: la espiral y el zig-zag no cambian; los valores de la guía no les hacen falta."""
        for found in (check(spiral_values()), check(zigzag(), 10.0)):
            with self.subTest(type=found.type):
                for attr in GUIDE_ONLY:
                    self.assertIsNone(getattr(found, attr))

    def test_the_guide_values_of_a_spiral_are_checked_if_given(self) -> None:
        self.assertEqual(check(spiral_values(mode="inside")).mode, "inside")
        self.assertEqual(self.rejected(spiral_values(deviation_m=-1.0)).code, "des.pit_ramp_value_range")

    def test_guide_values_is_only_for_a_guide_ramp(self) -> None:
        with self.assertRaises(ValueError):
            pit_ramp_def.guide_values(check(spiral_values()))

    def test_the_operation_of_a_spiral_does_not_read_the_guide_values(self) -> None:
        """La corta con espiral o zig-zag lee los mismos parámetros que antes (``provenance.pit_params``)."""
        keys = provenance.pit_params("PIT-001", ramps=[("espiral", False), ("zz", True)])
        for param in GUIDE_ONLY:
            with self.subTest(param=param):
                self.assertNotIn(f"des.pitramp.espiral.{param}", keys)
                self.assertNotIn(f"des.pitramp.zz.{param}", keys)
        self.assertEqual(sum(1 for item in keys if item.startswith("des.pitramp.espiral.")), 6)
        self.assertEqual(sum(1 for item in keys if item.startswith("des.pitramp.zz.")), 8)


class GuideParamsTest(unittest.TestCase):
    def test_the_families_of_the_guide_ramp(self) -> None:
        """RF-032-01, ADR-0027: diez familias nuevas en ``des.pitramp.{q}``, sin valor por defecto, de versión; el tipo gana ``guide``; los de
        lista son texto («-»), los de longitud, m."""
        self.assertEqual(len(params.PitRampParam), 18)
        self.assertEqual(len(params.PITRAMP_FAMILIES), 18)
        self.assertEqual(tuple(item.value for item in params.PITRAMP_GUIDE_ONLY), GUIDE_ONLY)
        self.assertEqual(params.PIT_RAMP_TYPES, ("spiral", "zigzag", "guide"))
        self.assertEqual(params.PIT_GUIDE_MODES, ("widen", "inside"))
        found = {item.pattern.rsplit(".", 1)[1]: item.template for item in params.PITRAMP_FAMILIES}
        self.assertEqual(found["type"].choices, ("spiral", "zigzag", "guide"))
        self.assertEqual(found["mode"].choices, ("widen", "inside"))
        for name in GUIDE_ONLY:
            with self.subTest(name=name):
                template = found[name]
                self.assertIsNone(template.default)
                self.assertEqual(str(template.scope), "version")
                self.assertIn("RF-032-01", template.requirements)
                structured = name in ("guide", "levels", "landings", "turnouts", "switchbacks")
                self.assertEqual(str(template.value_type), "text" if structured or name == "mode" else "float")
                self.assertEqual(template.unit, "-" if structured or name == "mode" else "m")
        self.assertEqual(found["deviation_m"].kind, "HIPÓTESIS")
        self.assertEqual(found["margin_m"].kind, "ADOPTADO")

    def test_the_label_of_the_margin_holds_in_both_modes(self) -> None:
        """RF-032-01, RF-032-04 (DIFF-032b): el margen va hacia la roca en «ampliar» y hacia el hueco en «dentro»; su nombre (el de la ficha y
        la procedencia) no dice ningún sentido, en inglés ni en español, y tiene su traducción."""
        i18n = import_geoblender("core.i18n")
        found = {item.pattern.rsplit(".", 1)[1]: item.template for item in params.PITRAMP_FAMILIES}
        label = found["margin_m"].label_msgid
        spanish = i18n.translate("es", label)
        self.assertNotEqual(spanish, label, "el nombre del margen tiene su traducción")
        for text, words in ((label, ("rock", "hollow")), (spanish, ("roca", "hueco"))):
            for word in words:
                with self.subTest(text=text, word=word):
                    self.assertNotIn(word, text.lower())

    def test_check_pitramp_value_gives_the_canonical_text(self) -> None:
        check_value = params.check_pitramp_value
        self.assertEqual(check_value("Rampa", "rampa_1", "levels", {"top": 440, "start": "floor"}), '{"start":"floor","top":440.0}')
        self.assertEqual(check_value("Rampa", "rampa_1", "type", " guide "), "guide")
        self.assertIsNone(check_value("Rampa", "rampa_1", "turnouts", None, required=False))
        self.assertIsNone(check_value("Rampa", "rampa_1", "turnouts", "  ", required=False))
        with self.assertRaises(messages.DesignError) as caught:
            check_value("Rampa", "rampa_1", "guide", None)
        self.assertEqual(caught.exception.code, "des.pit_ramp_value_missing")

    def test_the_messages_of_the_task(self) -> None:
        """UI-09: los dos rechazos nuevos, en los dos idiomas, con la rampa, el campo, el valor y lo que hace falta."""
        for code, names in (("des.pit_ramp_value_form", {"profile", "field", "value", "reason", "form"}),
                            ("des.pit_guide_levels_order", {"profile", "field", "value", "start"})):
            with self.subTest(code=code):
                found = messages.lookup(code)
                self.assertEqual(found.severity, "error")
                for name in names:
                    self.assertIn("{" + name + "}", found.es)
                    self.assertIn("{" + name + "}", found.msgid)


class RampPathTypeTest(unittest.TestCase):
    def test_a_ramp_path_says_its_type(self) -> None:
        """Plan 032 §5.1: ``RampPath`` admite el tipo de su definición (sin él, el de las de la 018, que no lo dicen)."""
        axis = np.array([[0.0, 0.0, 400.0], [10.0, 0.0, 401.0], [20.0, 0.0, 402.0]])
        self.assertIsNone(pit_model.RampPath("r1", 0, axis, np.full(3, 4.0)).ramp_type)
        self.assertEqual(pit_model.RampPath("r1", 0, axis, np.full(3, 4.0), ramp_type="guide").ramp_type, "guide")
        with self.assertRaises(ValueError):
            pit_model.RampPath("r1", 0, axis, np.full(3, 4.0), ramp_type="helix")


class EditCheckTest(unittest.TestCase):
    """«Cambiar parámetro…» de un valor de una rampa por guía, con las reglas de crear (``pit_param_check.check_ramp_edit``)."""

    CURRENT = {"type": "guide", "gradient_pct": 10.0, "road_profile": "pista_principal", "levels": '{"start":400.0,"top":440.0}',
               "landings": '{"intermediate":[{"level":420.0,"length":20.0}]}'}

    def edit(self, param: str, value: object) -> None:
        pit_param_check.check_ramp_edit(NAME, CODE, param, value, self.CURRENT, lambda profile: (ROAD, PD))

    def test_a_good_change_passes(self) -> None:
        self.edit("levels", {"start": 400.0, "top": 450.0})
        self.edit("landings", '{"intermediate":[{"level":430.0,"length":20.0}]}')

    def test_the_levels_and_the_landings_are_crossed(self) -> None:
        for param, value, code in (("levels", {"start": 400.0, "top": 390.0}, "des.pit_guide_levels_order"),
                                   ("levels", {"start": 400.0, "top": 415.0}, "des.pit_ramp_value_form"),
                                   ("landings", {"intermediate": [{"level": 445.0, "length": 20.0}]}, "des.pit_ramp_value_form"),
                                   ("guide", "no es json", "des.pit_ramp_value_form")):
            with self.subTest(param=param, value=value), self.assertRaises(messages.DesignError) as caught:
                self.edit(param, value)
            self.assertEqual(caught.exception.code, code)


if __name__ == "__main__":
    unittest.main()
