# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que le falta a un plan de avances para calcularse, dicho con nombres (spec 022, T68; hallazgo E-2 del ensayo de CE-022-09; RF-022-08, 10, 16; UI-08, UI-09, UI-13).

Sin proyecto: ``reserves.plan_lacking.lacking`` cuenta **todo** lo que ``prepare_advances`` exige y no tiene valor (lo que ya decía ``Plan.missing`` y, además, con superficie restaurada, el retraso y
el ángulo; los valores de los perfiles de banco; los parámetros del cálculo sin valor por defecto), y ``lacking_error`` da el ``res.advance_param_missing`` **una sola vez con todos los nombres**
(el rótulo del panel «Producción y restauración», el nombre que dio la persona al periodo y al frente) agrupados por donde se escriben, sin una sola clave y en los dos idiomas.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any

from tests.support.package import import_geoblender

lacking_mod = import_geoblender("reserves.plan_lacking")
model = import_geoblender("reserves.plan_model")
messages = import_geoblender("reserves.messages")
params = import_geoblender("reserves.params")
core_params = import_geoblender("core.params")

RESTORATION = "Planificación ▸ Plan de avances… ▸ Producción y restauración ▸ Restauración…"


def make_plan(**changes: Any) -> Any:
    """Un plan completo salvo lo que ``changes`` vacíe: dos periodos, un frente «Frente 1» por azimut con su perfil, su superficie final y su arranque, la fecha, la producción y la restauración."""
    periods = (model.Period("a1", "A1", "years", years=1.0), model.Period("a2", "A2", "years", years=1.0))
    front = model.Front("frente_1", "Frente 1", ("A",), "azimuth", 90.0, None, "b12", "gis_dtm_final", "gis_fea_av_arranques", {"a1": 100.0, "a2": 100.0})
    base: dict[str, Any] = dict(start_date="2027-01-01", production_t=100000.0, restore_lag_m=50.0, restore_angle_deg=45.0, turn_radius_m=7.5, periods=periods, fronts=(front,))
    base.update(changes)
    return model.Plan("plan_de_avances_1", "Plan de avances 1", **base)


def resolved(plan: Any, **missing: bool) -> dict[str, Any]:
    """Los valores resueltos de ``required_keys``: todos con valor salvo las claves en ``missing`` (la clave, con el punto cambiado por ``_``)."""
    skipped = {key.replace(".", "_") for key, gone in missing.items() if gone}
    return {key: SimpleNamespace(value=1.0) for key in lacking_mod.required_keys(plan) if key.replace(".", "_") not in skipped}


class LackingTest(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(core_params.unregister_families, "res")
        self.addCleanup(core_params.unregister_definitions, "res")
        core_params.register_definitions((*params.DEFINITIONS, *params.PLAN_DEFINITIONS))
        core_params.register_families((*params.FAMILIES, *params.PLAN_FAMILIES))

    def test_a_a_complete_plan_lacks_nothing(self) -> None:
        """RF-022-08, RF-022-16: un plan con todo y los perfiles resueltos no echa nada en falta, con o sin superficie restaurada."""
        plan = make_plan()
        for restored in (True, False):
            self.assertEqual(lacking_mod.lacking(plan, resolved(plan), restored=restored), ())

    def test_b_the_restoration_counts_only_with_a_restored_surface_and_the_turn_radius_never(self) -> None:
        """RF-022-16, D-7 (hallazgo E-2): el retraso y el ángulo de la restauración se cuentan **con** superficie restaurada (sin valor por defecto) y no sin ella; el radio de revuelta no se cuenta
        nunca: sin él se calcula y solo no se comprueban las curvas de las pistas."""
        plan = make_plan(start_date=None, restore_lag_m=None, restore_angle_deg=None, turn_radius_m=None)
        with_surface = lacking_mod.lacking(plan, resolved(plan), restored=True)
        without = lacking_mod.lacking(plan, resolved(plan), restored=False)
        self.assertEqual(with_surface, ("res.plan.plan_de_avances_1.start_date", "res.plan.plan_de_avances_1.restore_lag_m", "res.plan.plan_de_avances_1.restore_angle_deg"))
        self.assertEqual(without, ("res.plan.plan_de_avances_1.start_date",))

    def test_c_what_the_plan_already_missed_comes_first_and_is_not_repeated(self) -> None:
        """RF-022-08: lo de ``Plan.missing()`` (la fecha, la producción, el modo…) viene antes y no se repite; el resultado es estable (las mismas entradas, el mismo orden)."""
        plan = make_plan(start_date=None, production_t=None)
        first = lacking_mod.lacking(plan, resolved(plan), restored=True)
        self.assertEqual(first[:2], plan.missing())
        self.assertEqual(len(first), len(set(first)))
        self.assertEqual(first, lacking_mod.lacking(plan, resolved(plan), restored=True))

    def test_d_the_bench_profile_and_the_calculation_parameters_without_value_count(self) -> None:
        """RF-010-10, RF-013-18 (la 013): los cuatro valores de un perfil de banco de un frente que el proyecto no tiene cuentan como faltas, y de los parámetros del cálculo, los que no
        tienen valor ni valor por defecto (la tolerancia de cara de la 013, sin su definición registrada); los que tienen valor por defecto, no."""
        plan = make_plan()
        keys = lacking_mod.required_keys(plan)
        self.assertEqual(sum(1 for key in keys if key.startswith("des.bench.b12.")), 4)
        found = lacking_mod.lacking(plan, {}, restored=False)
        self.assertEqual(tuple(key for key in found if key.startswith("des.bench.b12.")), lacking_mod.bench_keys("b12"))
        self.assertIn(lacking_mod.FACE_TOLERANCE, found, "la tolerancia de cara de la 013 no está registrada aquí: sin fila ni valor por defecto, falta")
        self.assertNotIn(params.MIN_THICKNESS, found, "el espesor mínimo tiene valor por defecto")


class NamesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(core_params.unregister_families, "res")
        self.addCleanup(core_params.unregister_definitions, "res")
        core_params.register_definitions((*params.DEFINITIONS, *params.PLAN_DEFINITIONS))
        core_params.register_families((*params.FAMILIES, *params.PLAN_FAMILIES))

    def error(self, plan: Any, keys: tuple[str, ...], **extra: Any) -> Any:
        return lacking_mod.lacking_error(plan, keys, **extra)

    def test_a_the_restoration_is_named_once_with_all_its_values_and_where_it_is_written(self) -> None:
        """RF-022-16, UI-08, UI-09 (hallazgo E-2): «Vista previa» y «Calcular» dicen **una vez** todos los valores que faltan, con el rótulo que tienen en el panel del plan y dónde se escriben
        («Planificación ▸ Plan de avances… ▸ Producción y restauración ▸ Restauración…»), y **ninguna clave** (``res.plan…``, ``restore_lag_m``) sale en el texto."""
        plan = make_plan(restore_lag_m=None, restore_angle_deg=None)
        error = self.error(plan, lacking_mod.lacking(plan, resolved(plan), restored=True))
        self.assertEqual(error.code, "res.advance_param_missing")
        for needed in ("«Plan de avances 1»", "Retraso de la restauración progresiva", "Ángulo de transición de la restauración", RESTORATION):
            self.assertIn(needed, error.text)
        for key in ("res.plan", "restore_lag_m", "restore_angle_deg", "plan_de_avances_1"):
            self.assertNotIn(key, error.text)
        self.assertEqual(error.text.count(RESTORATION), 1, "el lugar se dice una vez por grupo")
        self.assertNotIn("?", error.text)

    def test_b_the_same_error_in_english_names_the_english_labels_and_the_english_menu(self) -> None:
        """UI-34: el mismo error en inglés (``text_in("en")``) nombra los rótulos y el menú en inglés, sin claves ni «?»."""
        plan = make_plan(restore_lag_m=None, restore_angle_deg=None)
        error = self.error(plan, lacking_mod.lacking(plan, resolved(plan), restored=True))
        text = error.text_in("en")
        for needed in ("«Plan de avances 1»", "Lag of the progressive restoration", "Transition angle of the restoration", "Planning ▸ Advances plan… ▸ Production and restoration ▸ Restoration…"):
            self.assertIn(needed, text)
        self.assertNotIn("Retraso", text)
        self.assertNotIn("res.plan", text)
        self.assertNotIn("?", text)

    def test_c_periods_and_fronts_are_named_with_the_name_the_person_gave_them(self) -> None:
        """UI-08: el modo de un periodo, el azimut de un frente y el reparto de un frente en un periodo se dicen con el nombre del periodo y del frente («Frente 1», «A2»), nunca con sus códigos,
        y cada grupo con su lugar (Periodos ▸ Editar…, Frentes ▸ Editar…)."""
        plan = make_plan(periods=(model.Period("a1", "A1", "years", years=1.0), model.Period("a2", "A2", None)),
                         fronts=(model.Front("frente_1", "Frente 1", ("A",), "azimuth", None, None, "b12", "gis_dtm_final", "gis_fea_av_arranques", {"a1": 100.0}),))
        found = lacking_mod.lacking(plan, resolved(plan), restored=False)
        text = self.error(plan, found).text
        for needed in ("Modo del periodo («A2»)", "Planificación ▸ Plan de avances… ▸ Periodos ▸ Editar…", "Planificación ▸ Plan de avances… ▸ Frentes ▸ Editar…", "(«Frente 1»)"):
            self.assertIn(needed, text)
        self.assertIn("Reparto del frente en el periodo («Frente 1», «A2»)", text)
        for key in ("frente_1", "res.plan", "azimuth_deg", ".per."):
            self.assertNotIn(key, text)

    def test_d_a_bench_profile_is_named_with_the_name_of_the_person_or_its_code_without_one(self) -> None:
        """UI-08, RF-013-18: un valor del perfil de banco se dice con el nombre del perfil si se lo da (``profiles``) y se escribe en Diseño ▸ Perfiles de banco…; los parámetros del cálculo, en
        Parámetros."""
        plan = make_plan()
        keys = (*lacking_mod.bench_keys("b12"), lacking_mod.FACE_TOLERANCE)
        text = self.error(plan, keys, profiles={"b12": "Banco de 12 m"}).text
        for needed in ("Altura de banco («Banco de 12 m»)", "Diseño ▸ Perfiles de banco…", "Tolerancia sobre la inclinación de la cara", "(en Parámetros)"):
            self.assertIn(needed, text)
        self.assertIn("Tolerance on the face angle", self.error(plan, keys).text_in("en"))
        self.assertIn("Altura de banco («b12»)", self.error(plan, keys).text, "sin el nombre del perfil, su código")
        self.assertNotIn("des.bench", text)
        self.assertNotIn("des.tolerance", text)

    def test_e_the_error_keeps_the_first_key_as_its_value_and_an_empty_list_is_a_program_error(self) -> None:
        """RF-022-08: ``value`` es la primera clave (para el registro: no sale en el texto) y el campo, la misma; sin claves, no hay nada que rechazar (``ValueError``)."""
        plan = make_plan(start_date=None)
        error = self.error(plan, plan.missing())
        self.assertEqual(error.value, "res.plan.plan_de_avances_1.start_date")
        self.assertNotIn(error.value, error.text)
        with self.assertRaises(ValueError):
            lacking_mod.lacking_error(plan, ())


if __name__ == "__main__":
    unittest.main()
