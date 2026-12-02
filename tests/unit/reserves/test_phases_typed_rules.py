# SPDX-License-Identifier: GPL-3.0-or-later
"""Las reglas que se escriben en el diálogo de «Definir fases…» entran en el cálculo **sin escribir nada** y se escriben al crear (spec 022, T40; HU-022-1; RF-022-01, RF-022-02, RF-022-29;
plan 022 §5.2.2 y §5.3.3; UI-03, UI-18).

La T26 resolvía las reglas desde el proyecto (versión → proyecto → valor por defecto, que no tienen): una persona tenía que declararlas en Parámetros **antes** de calcular. El diálogo las pide
(dilatación, extensión, ancho y área mínimos, simplificación y paso de la malla) y «Calcular» **no puede escribir nada** (UI-18): ``prepare_phases(…, typed=…)`` las da en memoria, cada una con su
tipo (HIPÓTESIS, sin valor por defecto) y su origen ``dialog``, y «Crear» las escribe como filas de la versión, con la partición y en su transacción (``_write_rules``).

Sobre el proyecto de la cantera de ``tests.support.quarry_fixtures`` (rejilla gruesa) con las cinco marcas de CE-022-01 en el recinto de 200 m × 200 m de ``tests.support.plan_data``.
"""

from __future__ import annotations

import unittest
from typing import Any

import numpy as np

from tests.support import phases_project as pp
from tests.support import plan_data as pdata
from tests.support import quarry_fixtures as qfx
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered

store = import_geoblender("reserves.phases_store")
params = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
messages = import_geoblender("reserves.messages")
core_params = import_geoblender("core.params")

SHIFT = (100.0, 100.0)
COLUMNS = (("nombre", "TEXT"), ("orden", "INTEGER"), ("papel", "TEXT"), ("cuenta", "INTEGER"), ("resto", "INTEGER"))
FIELDS = {"name_field": "nombre", "order_field": "orden", "role_field": "papel", "counts_field": "cuenta", "rest_field": "resto"}
TYPED = {"dilation_m": 10.0, "extension_m": 10.0, "min_width_m": 5.0, "min_area_m2": 100.0, "simplify_m": 2.0}
ENCLOSURE_M2 = 40000.0


def polygon_entity(local: np.ndarray) -> tuple[tuple[np.ndarray, ...], ...]:
    return ((pp.closed(pp.absolute(local, SHIFT)),),)


def five_polygons() -> list[tuple[Any, ...]]:
    items = [(polygon_entity(mark.parts[0]), mark.name, mark.order, mark.role, int(mark.counts), int(mark.rest)) for mark in pdata.marks_five() if mark.kind == "polygon"]
    items.append((polygon_entity(pdata.rect_ring(90.0, 90.0, 110.0, 110.0)), "Resto", 5, "restauración", 1, 1))
    return items


class TypedRulesTest(qfx.QuarryProjectCase):
    """Preparar, calcular y crear con las reglas del diálogo: nada se escribe antes de crear."""

    STEP_M = qfx.COARSE_STEP_M
    ENCLOSURE = "gis_fea_recinto_t"
    MARKS = "gis_fea_marcas_t"
    serial = 0

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.res_registered())
        core_params.register_definitions(params.PLAN_DEFINITIONS)
        core_params.register_families(params.PLAN_FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "res")
        cls.enterClassContext(registered(*provenance.PLAN_FIGURES))
        pp.write_layer(cls.project, cls.clock, pp.Layer(cls.ENCLOSURE, "polygon", (polygon_entity(pdata.enclosure_200()),), (("nombre", "TEXT"),), (("Recinto",),)))
        items = five_polygons()
        pp.write_layer(cls.project, cls.clock, pp.Layer(cls.MARKS, "polygon", tuple(item[0] for item in items), COLUMNS, tuple(tuple(item[1:]) for item in items)))

    def request(self, code: str) -> Any:
        return store.PhasesRequest(code=code, layer=self.MARKS, enclosure_layer=self.ENCLOSURE, **FIELDS)

    def new_code(self) -> str:
        type(self).serial += 1
        return f"d{self.serial:02d}"

    def parameters(self) -> int:
        return int(self.query("SELECT COUNT(*) FROM gb_parameter")[0][0])

    def operations(self) -> int:
        return int(self.query("SELECT COUNT(*) FROM gb_operation")[0][0])

    def test_a_without_typed_rules_and_without_declared_ones_preparing_refuses_with_the_key(self) -> None:
        """RF-022-02, D-6: sin valor en el proyecto y sin lo tecleado, una regla falta: ``res.phase_param_missing`` con su clave (no hay valor por defecto)."""
        code = self.new_code()
        with self.assertRaises(messages.ResError) as raised:
            store.prepare_phases(self.project, self.request(code), version=self.v1.code)
        self.assertEqual(raised.exception.code, "res.phase_param_missing")

    def test_b_typed_rules_prepare_in_memory_with_their_type_and_write_nothing(self) -> None:
        """RF-022-02, UI-03, UI-18: con las reglas tecleadas, preparar y calcular dan lo que daría declararlas antes, cada regla con su **tipo** (HIPÓTESIS), su unidad y su origen ``dialog``; el
        paso de la malla, sin teclear, sigue siendo el de la rejilla del proyecto (ADOPTADO «algoritmo»); **ni una fila de parámetro, ni una operación** (la huella de la carpeta no cambia)."""
        code = self.new_code()
        before = (self.parameters(), self.operations(), pp.project_digest(self.root))
        prepared = store.prepare_phases(self.project, self.request(code), version=self.v1.code, typed=TYPED)
        for name, value in TYPED.items():
            found = prepared.values[params.phase_key(code, name)]
            self.assertEqual((found.value, found.kind, found.origin), (value, "HIPÓTESIS", "dialog"), name)
        self.assertEqual(prepared.rules.dilation_m, 10.0)
        self.assertEqual(prepared.job.rules, prepared.rules)
        step = prepared.values[params.phase_key(code, "step_m")]
        self.assertEqual((step.value, step.origin), (prepared.step_m, "algorithm"))
        calculation = store.calculate(prepared)
        self.assertTrue(calculation.creatable)
        self.assertLessEqual(abs(calculation.area_m2 - ENCLOSURE_M2) / ENCLOSURE_M2, 1e-9)
        self.assertEqual((self.parameters(), self.operations(), pp.project_digest(self.root)), before)

    def test_c_creating_writes_the_typed_rules_as_rows_of_the_version_in_the_same_transaction(self) -> None:
        """RF-022-02, RF-022-25: «Crear» escribe las reglas tecleadas como filas de la versión (con su valor, su tipo HIPÓTESIS y quién y por qué), y la operación las lee **de la versión**; el
        paso de la malla, ADOPTADO «algoritmo»; una regla sin teclear ni valor (aquí, ninguna: se teclearon las cinco) quedaría vacía."""
        code = self.new_code()
        calculation = store.calculate(store.prepare_phases(self.project, self.request(code), version=self.v1.code, typed=TYPED))
        self.clock.advance(minutes=1)
        created = store.create_phases(self.project, calculation)
        rows = {key: (float(value), kind) for key, value, kind in self.query(
            "SELECT key, value, kind FROM gb_parameter WHERE scope = 'version' AND scope_uid = ? AND key LIKE ?", self.v1.uid, f"res.phases.{code}.%")}
        for name, value in TYPED.items():
            self.assertEqual(rows[params.phase_key(code, name)], (value, "HIPÓTESIS"), name)
        self.assertEqual(rows[params.phase_key(code, "step_m")][1], "ADOPTADO")
        used = {key: float(value) for key, value in self.query("SELECT key, value FROM gb_operation_param WHERE operation_uid = ?", created.operation_uid) if key.startswith("res.phases.")}
        for name, value in TYPED.items():
            self.assertEqual(used[params.phase_key(code, name)], value, name)
        again = store.prepare_phases(self.project, self.request(code), version=self.v1.code)  # ya son de la versión: sin teclear
        self.assertEqual(again.rules.dilation_m, 10.0)

    def test_d_a_typed_value_that_differs_from_a_stored_one_is_refused_with_both(self) -> None:
        """RF-022-02, UI-09: si una regla ya tiene valor en la versión o el proyecto, lo tecleado solo puede ser el mismo; otro valor se rechaza nombrando la regla, lo tecleado, lo guardado y
        la salida (cambiarlo en Parámetros o dejar el campo vacío); el mismo valor, no."""
        code = self.new_code()
        parameters = core_params.ParameterStore(self.project)
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            parameters.create(conn, params.phase_key(code, "dilation_m"), 12.0, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason="Prueba de las reglas tecleadas", version=self.v1.code)
        with self.assertRaises(messages.ResError) as raised:  # T53 (A-2): un error de Geoblender que se muestra en los dos idiomas, no un ValueError en español
            store.prepare_phases(self.project, self.request(code), version=self.v1.code, typed=TYPED)
        self.assertEqual(raised.exception.code, "res.phase_rule_in_version")
        for text in (str(raised.exception), raised.exception.text_in("es"), raised.exception.text_in("en")):
            self.assertIn(params.phase_key(code, "dilation_m"), text)
            self.assertIn("10", text)
            self.assertIn("12", text)
        self.assertIn("Parameters", raised.exception.text_in("en"))
        prepared = store.prepare_phases(self.project, self.request(code), version=self.v1.code, typed={**TYPED, "dilation_m": 12.0})
        self.assertEqual((prepared.rules.dilation_m, prepared.values[params.phase_key(code, "dilation_m")].origin), (12.0, "version"))

    def test_e_a_typed_value_out_of_range_is_refused_before_calculating(self) -> None:
        """RF-022-02: una dilatación negativa o un ancho mínimo nulo no tienen sentido: se rechazan al preparar (``ValueError`` de las reglas), sin escribir nada."""
        code = self.new_code()
        before = (self.parameters(), self.operations())
        for name, wrong in (("dilation_m", -1.0), ("min_width_m", 0.0)):
            with self.subTest(regla=name), self.assertRaises(ValueError):
                store.prepare_phases(self.project, self.request(code), version=self.v1.code, typed={**TYPED, name: wrong})
        self.assertEqual((self.parameters(), self.operations()), before)

    def test_f_an_unknown_rule_is_refused(self) -> None:
        """Lo tecleado solo puede ser una de las seis reglas: otro nombre es un fallo del programa (``ValueError``)."""
        with self.assertRaises(ValueError):
            store.prepare_phases(self.project, self.request(self.new_code()), version=self.v1.code, typed={**TYPED, "coordinate_x": 1.0})

    def test_g_a_preview_only_preparation_does_not_ask_for_the_rules(self) -> None:
        """UI-12: la vista previa de las marcas se ve **antes** de dar las reglas: con ``require_rules=False`` preparar no rechaza una regla sin valor (``res.phase_param_missing``); calcular con
        eso sí lo rechaza (las reglas siguen siendo obligatorias para calcular) y no se escribe nada."""
        code = self.new_code()
        before = (self.parameters(), self.operations())
        prepared = store.prepare_phases(self.project, self.request(code), version=self.v1.code, require_rules=False)
        self.assertEqual(len(prepared.job.marks), 5)
        self.assertIsNone(prepared.rules.dilation_m)
        with self.assertRaises(messages.ResError) as raised:
            store.calculate_steps(prepared)
        self.assertEqual(raised.exception.code, "res.phase_param_missing")
        self.assertEqual((self.parameters(), self.operations()), before)


if __name__ == "__main__":
    unittest.main()
