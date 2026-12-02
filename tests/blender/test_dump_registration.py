# SPDX-License-Identifier: GPL-3.0-or-later
"""El registro de los destinos del estéril y del balance en Blender, **sin comportamiento** (spec 031, T02; HU-031-1, HU-031-2; RF-031-01, RF-031-13, RF-031-19; plan 031 §2.1, §5.1 y §5.2.3; ADR-0025 §2,
ADR-0027; principio 8).

- ADR-0025 §2, ADR-0027: habilitar registra en ``core`` lo que declara la 031: de ``des``, los dos tipos de operación del destino (``des.dump``, la entidad, y ``des.dump_stage``, el estado por
  periodo; de la versión, repetibles y reproducibles) y las ocho familias de parámetros de un destino (``des.dump.{e}.*``); de ``res``, los dos del balance (``res.balance``, de la versión, repetible y
  reproducible, y ``res.edit_balance``, del proyecto, a mano). ``bl/ops/des.py`` y ``bl/ops/res.py`` lo quitan y lo vuelven a poner con los mismos objetos.
- La trampa de las listas cerradas por tipo de operación (specs 013 a 022): un tipo recalculado o reproducido desde ``bl`` comprueba su petición y sus ajustes antes de tocar el proyecto
  (``ValueError``; en la T23 el estado por periodo ya tiene su cálculo) y no cae en la cadena de otra operación.
- Principio 8: deshabilitar no deja ninguno de ellos en los registros de ``core``.

Sin proyecto: es el registro, no el cálculo (RNF-001-01). Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import unittest
from types import ModuleType
from typing import Any

from tests.support import blender_ext
from tests.support.blender_ext import module_name

DUMP_OPERATIONS = ("des.dump", "des.dump_stage")
BALANCE_OPERATIONS = ("res.balance", "res.edit_balance")
DUMP_FAMILY_VALUES = ("name", "kind", "layer", "start", "support", "supports", "priority", "profile", "spill_m", "closing", "metric", "max_crown_m", "target_volume_m3", "max_area_m2",
                      "max_volume_m3", "min_crest_distance_m", "sinks", "discarded", "reason")
"""Los diecinueve valores de un destino (la T02 registró los comunes, el tipo y la capa; la T03, los demás), más el apoyo por periodo (``des.dump.{e}.support.{p}``)."""


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class DumpRegisteredTest(unittest.TestCase):
    """Con la extensión habilitada (sin importarla otra vez: ``blender_ext.release``)."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()

    @classmethod
    def tearDownClass(cls) -> None:
        blender_ext.release()

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()

    @staticmethod
    def ours() -> dict[str, list[str]]:
        """Lo de la 031 que hay en los registros de ``core``: operaciones y familias de parámetros."""
        contract = _module("core.provenance.contract")
        params = _module("core.params")
        return {"operaciones": sorted(key for key in contract.OPERATIONS if key in (*DUMP_OPERATIONS, *BALANCE_OPERATIONS)),
                "familias": sorted(key for key in params.FAMILIES if key.startswith("des.dump."))}

    def test_the_types_and_the_families_are_registered_with_the_contract_of_008(self) -> None:
        """RF-031-01, RF-031-19, ADR-0025 §2, ADR-0027 (RF-008-26, RF-009-05, RF-009-11): habilitada, ``core`` tiene los dos tipos de ``des`` y los dos de ``res`` de la 031, versión 1.0, sin
        grupo, con la tolerancia de sus cifras los de la versión y las funciones de ``bl`` (recálculo y reproducción) los repetibles; ``res.edit_balance``, del proyecto y sin ellas; y las ocho
        familias de parámetros de un destino, **las mismas** que declara ``design.params``."""
        contract = _module("core.provenance.contract")
        params = _module("core.params")
        des_ops = _module("bl.ops.des")
        res_ops = _module("bl.ops.res")
        des_params = _module("design.params")
        for op_type in (*DUMP_OPERATIONS, *BALANCE_OPERATIONS):
            with self.subTest(operación=op_type):
                defn = contract.OPERATIONS[op_type]
                repeats = op_type != "res.edit_balance"
                self.assertEqual((defn.version, defn.group, defn.repeatable), ("1.0", None, repeats))
                self.assertEqual(defn.scope, "version" if repeats else "project")
                self.assertEqual(callable(defn.recompute), repeats)
                self.assertEqual(callable(defn.reproduce), repeats)
                self.assertEqual(defn.module, op_type.partition(".")[0])
        self.assertIs(contract.OPERATIONS["des.dump"].recompute, des_ops.DUMP_RECOMPUTE["des.dump"])
        self.assertIs(contract.OPERATIONS["des.dump_stage"].reproduce, des_ops.DUMP_REPRODUCE["des.dump_stage"])
        self.assertIs(contract.OPERATIONS["res.balance"].recompute, res_ops.RECOMPUTE["res.balance"])
        self.assertIs(contract.OPERATIONS["res.balance"].reproduce, res_ops.REPRODUCE["res.balance"])
        self.assertEqual(self.ours()["familias"], sorted([*(f"des.dump.{{e}}.{name}" for name in DUMP_FAMILY_VALUES), "des.dump.{e}.support.{p}"]))
        for family in (*des_params.DUMP_FAMILIES, *des_params.DUMP_PERIOD_FAMILIES):
            self.assertIs(params.FAMILIES[family.pattern], family)
        self.assertEqual(_module("core.i18n").untranslated([_module("design.provenance").OPERATION_TYPES_BY_NAME[op].label_msgid for op in DUMP_OPERATIONS]
                                                           + [_module("reserves.provenance").OPERATION_TYPES_BY_NAME[op].label_msgid for op in BALANCE_OPERATIONS]
                                                           + [family.template.label_msgid for family in (*des_params.DUMP_FAMILIES, *des_params.DUMP_PERIOD_FAMILIES)]), [])

    def test_recomputing_and_reproducing_from_bl_check_the_request_before_touching_the_project(self) -> None:
        """RF-031-01, RF-031-17, RF-031-19, RF-009-11 (la trampa de las listas cerradas): el recálculo y la reproducción de cada tipo de la 031 que registra ``bl`` comprueban la petición y los ajustes
        (``ValueError`` si no son los de su tipo; ``TypeError`` si no es una petición) **antes de tocar el proyecto** —aquí, uno que no existe—; ninguno cae en la cadena de una cubicación ni de un
        escalonado. Los dos tipos tienen ya su comportamiento (el destino, T20; su estado por periodo, T23; y el balance, T22: ``res.balance``)."""
        recompute = _module("core.provenance.recompute")
        reproduce = _module("core.versions.reproduce")
        des_ops = _module("bl.ops.des")
        res_ops = _module("bl.ops.res")
        for ops, name, op_type in ((des_ops, "recompute_dump_stage", "des.dump_stage"), (res_ops, "recompute_balance", "res.balance")):
            with self.subTest(recalcular=op_type):
                request = recompute.RecomputeRequest(object(), "uid", op_type, {}, (), (), version="uid-v")
                with self.assertRaises(ValueError):
                    getattr(ops, name)(request)
        with self.assertRaises(TypeError):  # el destino ya se reproduce (T20: ``milestone_dump_recompute``): solo comprueba la petición
            des_ops.reproduce_dump("petición")
        for ops, name, op_type in ((des_ops, "reproduce_dump_stage", "des.dump_stage"), (res_ops, "reproduce_balance", "res.balance")):
            with self.subTest(reproducir=op_type):
                function = getattr(ops, name)
                with self.assertRaises(TypeError):
                    function("petición")
                asked: Any = reproduce.ReproduceRequest(op_type, {}, (), {}, ".", None)
                with self.assertRaises(ValueError):  # unos ajustes sin lo que lleva su tipo (el código del plan, el balance de los estados)
                    function(asked)

    def test_register_unregister_and_disable_leave_core_as_it_was(self) -> None:
        """Principio 8, ADR-0025 §2: ``bl/ops/des.py`` y ``bl/ops/res.py`` quitan lo de la 031 (dos veces: nada más cambia) y lo vuelven a poner (dos veces) con los mismos objetos; deshabilitar
        Geoblender no deja ningún tipo de operación ni familia de un destino en ``core``."""
        des_ops = _module("bl.ops.des")
        res_ops = _module("bl.ops.res")
        contract = _module("core.provenance.contract")
        enabled = self.ours()
        self.assertEqual(enabled["operaciones"], sorted((*DUMP_OPERATIONS, *BALANCE_OPERATIONS)))
        items = {key: contract.OPERATIONS[key] for key in enabled["operaciones"]}
        for _ in range(2):
            res_ops.unregister()
            des_ops.unregister()
            self.assertEqual(self.ours(), {"operaciones": [], "familias": []})
        for _ in range(2):
            des_ops.register()
            res_ops.register()
            self.assertEqual(self.ours(), enabled)
        for key, item in items.items():
            self.assertIs(contract.OPERATIONS[key], item)
        self.addCleanup(blender_ext.enable)  # las demás pruebas de la clase, habilitada
        blender_ext.disable()
        self.assertEqual(self.ours(), {"operaciones": [], "familias": []})


if __name__ == "__main__":
    unittest.main()
