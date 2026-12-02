# SPDX-License-Identifier: GPL-3.0-or-later
"""Los tipos de operación, la familia de datos y el papel del balance de tierras, **sin comportamiento** (spec 031, T02; HU-031-2; RF-031-09, RF-031-13, RF-031-19; plan 031 §2.1, §5.2.3, §5.7
P-2 y P-10; ADR-0035; ADR-0034; ADR-0025 §2).

La spec 031 añade a ``res`` dos tipos de operación (``res.balance``, de la versión, y ``res.edit_balance``, del proyecto) y una familia de datos (``bal``, la tabla del balance). **Las listas
cerradas por tipo de operación** (``reserves.provenance.OPERATION_TYPES``, ``VERSION_TYPES``, ``REPRODUCIBLE``, ``WITHOUT_BEHAVIOR``, ``FAMILIES``; ``reserves.store.RECOMPUTED``;
``reserves.reproduce.REPRODUCE``; en ``bl/ops/res.py``, ``RECOMPUTE`` y ``REPRODUCE``) son la trampa de las specs 011 a 022: un tipo nuevo que cae en la cadena por defecto de ``recompute_run`` (la
de la cubicación) o al que le falta su función. Esta tarea los declara **antes** que su comportamiento (T04 y T21 a T23): se registran, se desregistran sin dejar rastro, y recalcularlos o
reproducirlos dice con claridad qué spec falta, sin tocar el proyecto. Las tablas de estructura ``res_balplan*`` y su edición son de la T04.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered, snapshot

provenance = import_geoblender("reserves.provenance")
store = import_geoblender("reserves.store")
res_reproduce = import_geoblender("reserves.reproduce")
contract = import_geoblender("core.provenance.contract")
datasets_model = import_geoblender("core.datasets.model")
recompute = import_geoblender("core.provenance.recompute")
reproduce = import_geoblender("core.versions.reproduce")
design_provenance = import_geoblender("design.provenance")

BALANCE_OPERATIONS = ("res.balance", "res.edit_balance")
"""Los dos tipos nuevos, en el orden de §5.2.3 del plan."""
OLD_OPERATIONS = ("res.volume", "res.tonnage", "res.difference", "res.stages", "res.edit_materials", "res.phases", "res.edit_plan", "res.advances", "res.advance_tonnage")
VERSION_OLD = ("res.volume", "res.tonnage", "res.difference", "res.stages", "res.phases", "res.advances", "res.advance_tonnage")
"""Los tipos de la versión de las specs 011 y 022 (``res.edit_materials`` y ``res.edit_plan`` son del proyecto)."""


def never(request: Any) -> Any:
    raise AssertionError("esta prueba no recalcula ni reproduce con la función de bl")


class BalanceTypesTest(unittest.TestCase):
    """Los dos tipos, la familia y las listas cerradas (sin proyecto)."""

    def test_the_two_types_are_declared_after_the_nine_of_the_011_and_the_022(self) -> None:
        """RF-031-19 (plan 031 §5.2.3): ``res.balance`` y ``res.edit_balance``, versión 1.0, detrás de los nueve anteriores (que no cambian de sitio); ``res.balance`` es de la versión, se repite
        solo y se reproduce; ``res.edit_balance``, del proyecto, no (como ``res.edit_materials`` y ``res.edit_plan``); lo que produce es la familia ``bal`` y cada nombre visible es un ``msgid`` en
        inglés."""
        found = tuple(declared.op_type for declared in provenance.OPERATION_TYPES)
        self.assertEqual(found, (*OLD_OPERATIONS, *BALANCE_OPERATIONS))
        self.assertEqual((provenance.BALANCE, provenance.EDIT_BALANCE), BALANCE_OPERATIONS)
        expected = {"res.balance": ("version", True, ("bal",)), "res.edit_balance": ("project", False, ())}
        for op_type, (scope, repeats, outputs) in expected.items():
            with self.subTest(operation=op_type):
                declared = provenance.OPERATION_TYPES_BY_NAME[op_type]
                self.assertEqual((declared.scope, declared.repeatable, declared.outputs), (scope, repeats, outputs))
                self.assertTrue(declared.label_msgid.isascii() and declared.label_msgid[0].isupper())
                definition = declared.definition(never, never) if repeats else declared.definition()
                self.assertEqual((definition.version, definition.module, definition.scope, definition.repeatable), ("1.0", "res", scope, repeats))
                self.assertEqual(definition.figure_tolerance, provenance.FIGURE_TOLERANCE if repeats else None)
                self.assertEqual(declared.commands, ("geoblender.res_compute_balance",) if op_type == "res.balance" else ())  # T31: el balance declara su orden (el menú muestra su «⚠ obsoleto»); la edición del plan, no
        self.assertEqual(provenance.OPERATION_TYPES_BY_NAME["res.balance"].label_msgid, "Earth balance")

    def test_the_closed_lists_hold_the_balance_and_not_its_edit(self) -> None:
        """RF-031-19 (plan 031 §2.1: las listas cerradas por tipo de operación): ``VERSION_TYPES``, ``REPRODUCIBLE``, ``RECOMPUTED`` y ``REPRODUCE`` llevan ``res.balance`` detrás de los de la
        versión que ya tenían y no ``res.edit_balance``; las funciones de ``operation_defs`` son justo las de ``REPRODUCIBLE`` (si falta ``res.balance``, ``ValueError``: no hay un tipo que
        caiga en la cadena por defecto)."""
        self.assertEqual(provenance.VERSION_TYPES, (*VERSION_OLD, "res.balance"))
        self.assertEqual(provenance.REPRODUCIBLE, (*VERSION_OLD, "res.balance"))
        self.assertEqual(store.RECOMPUTED, (*VERSION_OLD, "res.balance"))
        self.assertEqual(set(res_reproduce.REPRODUCE), set(provenance.REPRODUCIBLE))
        for listed in (provenance.VERSION_TYPES, provenance.REPRODUCIBLE, store.RECOMPUTED, tuple(res_reproduce.REPRODUCE)):
            self.assertNotIn("res.edit_balance", listed)
            self.assertNotIn("res.edit_plan", listed)
        functions = {op_type: never for op_type in provenance.REPRODUCIBLE}
        again = dict(res_reproduce.REPRODUCE)
        built = provenance.operation_defs(functions, again)
        self.assertEqual([definition.op_type for definition in built], [declared.op_type for declared in provenance.OPERATION_TYPES])
        with self.assertRaises(ValueError):
            provenance.operation_defs({op_type: fn for op_type, fn in functions.items() if op_type != "res.balance"}, again)
        with self.assertRaises(ValueError):
            provenance.operation_defs(functions, {op_type: fn for op_type, fn in again.items() if op_type != "res.balance"})

    def test_the_family_and_its_role(self) -> None:
        """RF-031-19 (plan 031 §5.2.3): la familia ``bal`` (``res_bal_<código>_<vNN>``: una tabla del GeoPackage) con su papel ``balance``; la produce solo ``res.balance``; no es editable a mano en
        QGIS; el nombre empieza por ``res_bal_`` y no es el comienzo de otro (``res_balplan_…`` no lo empieza); el papel no se repite ni con los de ``res`` ni con los de ``des``, salvo que es
        **el mismo** que el papel ``balance`` de ``design.provenance`` (el nombre es un contrato entre los dos paquetes, P-2)."""
        family = provenance.FAMILIES_BY_CODE["bal"]
        self.assertEqual((family.kind, family.store, family.role, family.extension), ("table", datasets_model.Store.GPKG, "balance", ""))
        self.assertEqual((family.prefix, family.qgis_editable), ("res_bal_", False))
        self.assertTrue(family.label and family.label[0].isupper())
        self.assertEqual((provenance.BALANCE_TABLE, provenance.BALANCE_ROLE), ("bal", "balance"))
        self.assertEqual([declared.op_type for declared in provenance.OPERATION_TYPES if "bal" in declared.outputs], ["res.balance"])
        prefixes = [item.prefix for item in provenance.FAMILIES_BY_CODE.values()]
        self.assertEqual(len(set(prefixes)), len(prefixes))
        self.assertFalse([one for one in prefixes for other in prefixes if one != other and other.startswith(one)])
        self.assertFalse(any("res_balplan_".startswith(prefix) or prefix.startswith("res_balplan") for prefix in prefixes))
        roles = [item.role for item in provenance.FAMILIES_BY_CODE.values()]
        self.assertEqual(len(set(roles)), len(roles))
        self.assertEqual(provenance.BALANCE_ROLE, design_provenance.BALANCE_ROLE)
        design_roles = {item.role for item in design_provenance.FAMILIES_BY_CODE.values()}
        self.assertNotIn(provenance.BALANCE_ROLE, design_roles)  # en ``design`` es un papel de entrada, no el de una familia suya
        spec = provenance.dataset_spec("bal", "Plan 1", "V01", crs_epsg=25830)
        self.assertEqual((spec.module, spec.kind, spec.store, spec.role, spec.reader, spec.qgis_editable),
                         ("res", "table", datasets_model.Store.GPKG, "balance", family.reader, False))

    def test_the_names_and_the_locators_of_the_balance(self) -> None:
        """RF-031-19 (plan 031 §2.1: los datos se nombran con el código de la operación): la tabla es ``res_bal_<código>_<vNN>``; el nombre es el de la operación en ASCII y en minúsculas; una
        familia que no es de ``res``, rechazada."""
        self.assertEqual(provenance.dataset_name("bal", "Plan A_1"), "res_bal_plan_a_1")
        self.assertEqual(provenance.dataset_locator("bal", "Plan A_1", "V07"), "res_bal_plan_a_1_v07")
        with self.assertRaises(ValueError):
            provenance.dataset_name("dcc", "x")  # ``dcc`` es de ``des``

    def test_registering_and_unregistering_leaves_no_trace(self) -> None:
        """RF-031-19, ADR-0025 §2: registrar los tipos de ``res`` (con las funciones de recálculo y de reproducción por tipo) pone los dos nuevos en el contrato de la 008 con su versión, su ámbito y
        la tolerancia de sus cifras; al salir, el registro es **exactamente** el de antes (dos veces: ninguna huella)."""
        before = snapshot()
        for _ in range(2):
            built = provenance.operation_defs({op_type: never for op_type in provenance.REPRODUCIBLE}, dict(res_reproduce.REPRODUCE))
            with registered(*built):
                for op_type in BALANCE_OPERATIONS:
                    definition = contract.OPERATIONS[op_type]
                    self.assertEqual((definition.module, definition.version), ("res", "1.0"))
                    self.assertEqual(definition.scope, "version" if op_type == "res.balance" else "project")
                    self.assertEqual(callable(definition.reproduce), op_type == "res.balance")
                self.assertEqual(len(contract.OPERATIONS), len(before[0]) + len(built))
            self.assertEqual(snapshot(), before)


class BalanceWithoutBehaviorTest(unittest.TestCase):
    """Un tipo declarado antes de su comportamiento (la trampa de las specs 011 a 022): dice qué spec falta y no toca el proyecto. Con la T22 el balance ya tiene el suyo y la puerta queda vacía."""

    def test_the_balance_is_no_longer_without_behavior(self) -> None:
        """RF-031-19: ``WITHOUT_BEHAVIOR`` (la puerta de los tipos declarados antes de tener comportamiento) llevó ``res.balance`` de la T02 a la T22, que le dio su recálculo y su reproducción: vuelve a quedar vacía."""
        self.assertEqual(provenance.WITHOUT_BEHAVIOR, ())

    def test_recompute_run_does_not_take_the_balance_for_a_cubication(self) -> None:
        """RF-031-19 (la trampa de las specs 011 a 022): ``recompute_run`` de ``res.balance`` lo delega en **su** recálculo (``ValueError`` de unos ajustes sin el código del plan) **antes de empezar nada ni
        mirar el proyecto** (aquí, uno que no se puede tocar) —no cae en la cadena de la cubicación, que leería la columna de materiales y empezaría una operación ``res.volume``—; ``res.edit_balance``, que no
        se repite, es ``ValueError``."""
        asked = recompute.RecomputeRequest(SimpleNamespace(), "uid-1", "res.balance", {}, (), (), version="uid-v")  # un proyecto que no se puede tocar
        with self.assertRaises(ValueError) as caught:
            store.recompute_run(asked)
        self.assertIn("res.balance", str(caught.exception))
        self.assertNotIn("cubicación", str(caught.exception))
        with self.assertRaises(ValueError):
            store.recompute_run(recompute.RecomputeRequest(SimpleNamespace(), "uid-1", "res.edit_balance", {}, (), ()))

    def test_the_old_types_say_the_spec_they_belong_to(self) -> None:
        """RF-031-19: ``not_yet`` (que ya no usa ningún tipo) nombra la spec **del tipo** (031 para el balance); un tipo que no está en ``_SPEC_OF`` dice la de la 022."""
        text = str(provenance.not_yet("res.balance", "recalcular"))
        self.assertIn("031", text)
        self.assertNotIn("022", text)
        self.assertIn("reproducir", str(provenance.not_yet("res.balance", "reproducir")))

    def test_reproducing_the_balance_checks_the_request_and_its_settings(self) -> None:
        """RF-009-11, RF-031-19: la función de reproducir ``res.balance`` (con comportamiento desde la T22) comprueba la petición (``ValueError`` si es de otro tipo o sus ajustes no llevan el código del plan),
        sin escribir nada."""
        other = reproduce.ReproduceRequest("res.volume", {}, (), {}, Path("trabajo"), None)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            res_reproduce.REPRODUCE["res.balance"](other)
        mine = reproduce.ReproduceRequest("res.balance", {}, (), {}, Path("trabajo"), None)  # type: ignore[arg-type]
        with self.assertRaises(ValueError) as caught:
            res_reproduce.REPRODUCE["res.balance"](mine)
        self.assertIn("code", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
