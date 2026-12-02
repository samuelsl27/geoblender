# SPDX-License-Identifier: GPL-3.0-or-later
"""Los tipos y las listas cerradas de ``design`` de las escombreras y los rellenos, **sin comportamiento** (spec 031, T02; HU-031-1, HU-031-2; RF-031-01, RF-031-13, RF-031-19; plan 031
§2.1, §5.1, §5.2.3, §5.7 P-3 y §8; ADR-0035; ADR-0030).

La 031 añade a ``design`` un tipo de entidad (``dump``, ``DMP-001``: **con cadena y con huella**, que **no declara restricciones**, P-3), dos tipos de operación (``des.dump``, la entidad, y
``des.dump_stage``, el estado por periodo a petición) y cuatro familias de datos (``dcc``, ``dfn``, ``dst`` y ``dsr``). **Las listas cerradas por tipo de operación** (``design.provenance``:
``OPERATION_TYPES_BY_NAME``, ``FAMILIES_BY_CODE``, ``ENTITY_OP_NAMES``; ``design.store``: ``RECOMPUTED``, ``_OWN_CODE_TYPES``; en ``bl/ops/des.py``, el recálculo y la reproducción de cada tipo) y
**el estilo de la capa de entidades** son la trampa de las specs 015 a 018: un tipo nuevo que cae en la cadena por defecto de ``recompute_run`` (la de un escalonado de la 013) o al que le falta su
estilo. Esta tarea los declara **antes** que su comportamiento (T03 a T23): se registran, se desregistran sin dejar rastro, y recalcularlos o reproducirlos dice con claridad qué tarea falta, sin
tocar el proyecto. Un tipo de entidad **de prueba**, sin comportamiento, se registra junto al real y no cambia nada de lo suyo.
"""

from __future__ import annotations

import sqlite3
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import numpy as np

from tests.support import constraints_fixtures as cfx
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered, snapshot

provenance = import_geoblender("design.provenance")
params = import_geoblender("design.params")
entities = import_geoblender("design.entities")
entity_store = import_geoblender("design.entity_store")
entity_layer = import_geoblender("design.entity_layer")
messages = import_geoblender("design.messages")
store = import_geoblender("design.store")
reproduce_mod = import_geoblender("design.reproduce")
contract = import_geoblender("core.provenance.contract")
recompute_mod = import_geoblender("core.provenance.recompute")
versions_reproduce = import_geoblender("core.versions.reproduce")
datasets_model = import_geoblender("core.datasets.model")
base = import_geoblender("core.gpkg.base")
cstyles = import_geoblender("core.constraints.styles")
reserves_provenance = import_geoblender("reserves.provenance")

DUMP = "des.dump"
DUMP_STAGE = "des.dump_stage"
DUMP_TYPES = (DUMP, DUMP_STAGE)
PROGRAM_KINDS = ["platform", "stockpile", "removal", "buttress", "body", "road", "access", "pit", "dump"]
"""Los tipos del programa en su orden: el destino detrás de los de la 018."""
GROUND = "gis_dtm_ladera"
FAMILIES = {  # código: (tipo de dato, almacén, papel de salida, extensión, la produce)
    "dcc": ("table", "gpkg", "dump_capacity", "", DUMP),
    "dfn": ("table", "gpkg", "dump_findings", "", DUMP),
    "dst": ("raster", "rasters", "dump_stage", ".tif", DUMP_STAGE),
    "dsr": ("table", "gpkg", "dump_stage_table", "", DUMP_STAGE),
}
"""Las cuatro familias nuevas (plan 031 §5.2.3): la curva de capacidad, los hallazgos, el estado de un destino en un periodo y la tabla de los estados. Ninguna es editable a mano en QGIS."""


def never(request: Any) -> Any:
    raise AssertionError("esta prueba no recalcula ni reproduce con la función de bl")


def dump_row(code: str = "DMP-001", name: str = "Escombrera", **changes: Any) -> Any:
    """Una fila de la capa de entidades de un destino de prueba (un cuadrado de 10 m de lado)."""
    ring = np.array([[725_000.0, 4_400_000.0], [725_010.0, 4_400_000.0], [725_010.0, 4_400_010.0],
                     [725_000.0, 4_400_010.0], [725_000.0, 4_400_000.0]], dtype=np.float64)
    values: dict[str, Any] = {"code": code, "name": name, "kind": "dump", "state": "current", "start": GROUND,
                              "supports": "", "chain": f"{GROUND} → {name}", "parts": ((ring,),), "area_m2": 100.0}
    return entity_layer.EntityLayerRow(**{**values, **changes})


def record(code: str, name: str, kind: str, start: str | None = None, **changes: Any) -> Any:
    return entities.EntityRecord(code=code, name=name, kind=kind, start=start, **changes)


class DumpTypeTest(unittest.TestCase):
    """RF-031-01, RF-031-13, RF-015-01, RF-015-02: ``dump`` (``DMP``) es un miembro de ``EntityKind`` y el último tipo registrado."""

    def test_the_registry_lists_the_dump_after_the_types_of_the_018(self) -> None:
        """RF-031-01, RF-015-01: el registro y la enumeración lo cuentan; el código ``DMP-001`` es de un destino; encadena."""
        self.assertEqual([item.kind for item in entities.registered_types()], PROGRAM_KINDS)
        self.assertEqual([item.value for item in entities.EntityKind], PROGRAM_KINDS)
        self.assertIs(entities.EntityKind.DUMP, entities.EntityKind("dump"))
        self.assertIs(entities.kind_of_code("DMP-001"), entities.EntityKind.DUMP)
        self.assertEqual((entities.EntityKind.DUMP.prefix, entities.EntityKind.DUMP.chained), ("DMP", True))
        self.assertEqual(entities.format_code("dump", 1), "DMP-001")
        self.assertEqual(entities.next_code("dump", ["DMP-001", "PLT-007", "DMP-003"]), "DMP-004")

    def test_what_the_registry_knows_of_the_dump(self) -> None:
        """RF-031-01, RF-015-04, RF-015-27 (P-3): encadena (tiene ``start``), deja su superficie entera y la tabla de su huella con los papeles de toda entidad (sale en la capa de entidades
        y se puede apoyar en ella) y **no declara** restricciones: no tiene ``protect`` ni ``guard_m`` (D-4)."""
        spec = entities.entity_type("dump")
        self.assertEqual((spec.kind, spec.prefix, spec.key_prefix, spec.op_type, spec.chained, spec.project_op_type),
                         ("dump", "DMP", "des.dump", provenance.DUMP, True, None))
        self.assertEqual(provenance.DUMP, DUMP)
        self.assertEqual((spec.surface_role, spec.table_role, spec.has_footprint, spec.own_zone),
                         (provenance.ENTITY_SURFACE_ROLE, provenance.ENTITY_ROLE, True, False))
        self.assertEqual((spec.reason, spec.removed), ("des.dump_declared_reason", "des.dump_support_removed"))
        self.assertIs(spec.params, params.entity_params("dump"))
        self.assertIs(spec.params, params.DUMP_ENTITY)
        for name in ("name", "kind", "layer", "start", "support", "supports", "discarded", "reason"):
            self.assertIn(name, spec.params.names)
        for name in ("protect", "guard_m"):
            self.assertNotIn(name, spec.params.names)
        self.assertNotIn(entities.EntityKind.DUMP, entity_store._DECLARES)  # noqa: SLF001 - el destino no declara
        self.assertNotIn(DUMP, provenance.DECLARING_OP_NAMES)
        self.assertEqual(params.entity_key("DMP-001", "kind"), "des.dump.dmp_001.kind")
        self.assertEqual(spec.params.template("kind").choices, ("exterior", "hole"))

    def test_the_kind_and_the_names_are_checked_like_any_entity_value(self) -> None:
        """RF-031-01, RF-031-02, RF-015-08: el tipo del destino es uno de dos (``exterior``, ``hole``) y **no tiene valor por defecto** (lo elige una persona); sin valor o con otro, se
        rechaza con la capa, el destino, el campo y el valor; ``discarded`` es falso por defecto; el destino no tiene ``protect``."""
        family = {item.pattern: item for item in params.DUMP_FAMILIES}
        self.assertIsNone(family["des.dump.{e}.kind"].template.default)
        self.assertIs(family["des.dump.{e}.discarded"].template.default, False)
        self.assertEqual(len(params.DUMP_FAMILIES), len(params.DUMP_ENTITY.names))
        self.assertNotIn("des.dump.{e}.protect", family)
        self.assertEqual(params.check_entity_param("Escombrera", "DMP-001", "kind", "hole", layer="Perímetros"), "hole")
        with self.assertRaises(messages.DesignError) as missing:
            params.check_entity_param("Escombrera", "DMP-001", "kind", None, layer="Perímetros")
        self.assertEqual(missing.exception.code, "des.entity_param_missing")
        with self.assertRaises(messages.DesignError) as wrong:
            params.check_entity_param("Escombrera", "DMP-001", "kind", "interior", layer="Perímetros")
        self.assertEqual(wrong.exception.code, "des.entity_param_choice")
        self.assertIn("des.dump.dmp_001.kind", str(wrong.exception))
        self.assertIn("interior", str(wrong.exception))

    def test_the_dump_is_a_permanent_type(self) -> None:
        """RF-031-01: es del programa, no de una prueba: no se puede quitar y lo registrado queda igual."""
        before = (entities.registered_types(), params.registered_entity_params())
        with self.assertRaises(ValueError):
            entities.unregister_entity_type("dump")
        with self.assertRaises(ValueError):
            params.unregister_entity_params("dump")
        self.assertEqual((entities.registered_types(), params.registered_entity_params()), before)

    def test_dmp_001_goes_through_the_chain_with_its_code(self) -> None:
        """RF-031-13, RF-015-04, RF-015-05 (ADR-0030): ``DMP-001`` encadena como cualquier entidad: parte de una superficie, deja la suya, y otra entidad (una plataforma) puede partir de ella;
        un destino que parte de otro se encadena detrás; el registro de la versión lo ve por su código."""
        first = record("DMP-001", "D1", "dump", GROUND)
        second = record("DMP-002", "D2", "dump", entities.surface_ref("DMP-001"))
        platform = record("PLT-001", "P1", "platform", entities.surface_ref("DMP-002"))
        every = [first, second, platform]
        self.assertEqual([item.code for item in entities.chain_tails(every)], ["PLT-001"])
        self.assertEqual([item.code for item in entities.chain_of(every, "D1")], ["DMP-001", "DMP-002", "PLT-001"])
        self.assertEqual(entities.predecessor_of(every, "DMP-002").code, "DMP-001")
        self.assertEqual(entities.successor_of(every, "DMP-001").code, "DMP-002")
        self.assertIsNone(entities.check_chain(every))
        self.assertIs(first.kind, entities.EntityKind.DUMP)
        self.assertEqual(first.segment, "dmp_001")
        with self.assertRaises(ValueError):  # un código que no es el de su tipo
            record("PLT-001", "X", "dump", GROUND)

    def test_the_names_have_their_spanish_and_the_declared_reason_exists(self) -> None:
        """RF-031-01: los dos mensajes del tipo (el motivo declarado, que no se usa, y «se descartó el destino») tienen su español y su inglés."""
        self.assertEqual(messages.render("des.dump_declared_reason", name="D1"), "declarada por el destino D1")
        self.assertEqual(messages.render("des.dump_support_removed", name="D1"), "se descartó el destino «D1»")
        self.assertIn("D1", messages.render("des.dump_declared_reason", language="en", name="D1"))
        self.assertIn("D1", messages.render("des.dump_support_removed", language="en", name="D1"))
        self.assertEqual(entities.declared_reason("dump", "D1"), "declarada por el destino D1")


class DumpOperationTest(unittest.TestCase):
    """RF-031-01, RF-031-13, RF-009-11, RF-008-26: los dos tipos de operación (de la versión, repetibles y reproducibles) y las listas cerradas por tipo de operación de ``design``, sin
    comportamiento todavía."""

    def test_the_operation_types_are_declared(self) -> None:
        """RF-031-01, RF-015-02 (plan 031 §5.2.3): ``des.dump`` deja la superficie entera, su huella, la curva de capacidad, los hallazgos y su informe; ``des.dump_stage``, la superficie
        de cada estado y su tabla; los dos, de la versión, repetibles y reproducibles, versión 1.0, con su nombre visible en inglés y sin cifras todavía (las pone la T03). Las capas de los destinos
        (``des.dump_layer``, T50) van aparte (``test_dump_layer.OperationTest``): de la versión, repetibles y **no** reproducibles."""
        by_name = {declared.op_type: declared for declared in provenance.DUMP_OPERATION_TYPES}
        self.assertEqual(tuple(by_name), (*DUMP_TYPES, provenance.DUMP_LAYER))
        self.assertEqual(provenance.DUMP_VERSION_TYPES, (*DUMP_TYPES, provenance.DUMP_LAYER))
        self.assertEqual(provenance.DUMP_REPRODUCIBLE, DUMP_TYPES)
        dump, stage = by_name[DUMP], by_name[DUMP_STAGE]
        self.assertEqual((dump.label_msgid, stage.label_msgid), ("Waste dump", "State of the dumps"))
        self.assertEqual(dump.outputs, (provenance.ENTITY_SURFACE_GRID, provenance.ENTITY_TABLE, "dcc", "dfn", provenance.ENTITY_REPORT_TABLE))
        self.assertEqual(stage.outputs, ("dst", "dsr"))
        for declared in (dump, stage):
            with self.subTest(operacion=declared.op_type):
                self.assertEqual((declared.scope, declared.reproducible, declared.drops_discarded), ("version", True, False))
                self.assertTrue(declared.label_msgid.isascii() and declared.label_msgid[0].isupper())
                self.assertEqual(provenance.OPERATION_TYPES_BY_NAME[declared.op_type], declared)
                definition = declared.definition(never, never)
                self.assertIsInstance(definition, contract.OperationDef)
                self.assertEqual((definition.version, definition.module, definition.scope, definition.repeatable), ("1.0", "des", "version", True))
                self.assertEqual(definition.figure_tolerance, provenance.FIGURE_TOLERANCE)
        self.assertEqual(dump.commands, (provenance.DUMP_COMMAND,))
        self.assertEqual(provenance.DUMP_COMMAND, "geoblender.des_design_waste_dump")  # «Escombrera por tongadas…»: en el catálogo con su clase real desde la T28
        self.assertEqual(stage.commands, (provenance.DUMP_STAGE_COMMAND,))  # «Estado de los destinos…» entra en el catálogo con la T28
        self.assertEqual(provenance.DUMP_STAGE_COMMAND, "geoblender.des_stage_dumps")

    def test_the_definition_has_its_functions_and_a_missing_one_is_a_fault(self) -> None:
        """RF-009-11: la definición lleva su recálculo y su reproducción; falta o sobra una función, ``ValueError``."""

        def one(request: Any) -> Any:
            raise AssertionError("no se llama")

        every = {name: one for name in provenance.DUMP_VERSION_TYPES}
        wanted = {name: one for name in provenance.DUMP_REPRODUCIBLE}
        built = provenance.dump_operation_defs(every, wanted)
        self.assertEqual([definition.op_type for definition in built], [*DUMP_TYPES, provenance.DUMP_LAYER])
        for definition in built:
            self.assertEqual((definition.scope, definition.recompute is one, definition.reproduce is one), ("version", True, definition.op_type in DUMP_TYPES), definition.op_type)
        for recompute, reproduce in (({}, wanted), (every, {}), ({**every, "des.otra": one}, wanted), ({DUMP: one}, wanted), (every, {DUMP_STAGE: one})):
            with self.subTest(recompute=list(recompute), reproduce=list(reproduce)), self.assertRaises(ValueError):
                provenance.dump_operation_defs(recompute, reproduce)

    def test_the_closed_lists_count_the_dump_and_not_the_stage_as_an_entity(self) -> None:
        """RF-008-26, RF-015-27 (hallazgos D-1 y D-2 de la 016): ``RECOMPUTED`` (lo que repite «Recalcular lo obsoleto») lleva los dos tipos, sin repetir; ``ENTITY_OP_NAMES`` (lo que cuenta como
        entidad) y ``_OWN_CODE_TYPES`` (el gancho de las dependencias), **solo** ``des.dump``: el estado por periodo no es una entidad (no tiene código propio ni superficie de la cadena)."""
        for op_type in DUMP_TYPES:
            self.assertIn(op_type, store.RECOMPUTED)
        self.assertEqual(len(set(store.RECOMPUTED)), len(store.RECOMPUTED))
        self.assertEqual(provenance.ENTITY_OP_NAMES[-1], DUMP)
        self.assertEqual(provenance.ENTITY_OP_NAMES[:8], (provenance.PLATFORM, provenance.STOCKPILE_DETECT, provenance.STOCKPILE_REMOVAL, provenance.BUTTRESS, provenance.BODY,
                                                          provenance.ROAD, provenance.ROAD_ACCESS, provenance.PIT))
        self.assertNotIn(DUMP_STAGE, provenance.ENTITY_OP_NAMES)
        self.assertIn(DUMP, store._OWN_CODE_TYPES)  # noqa: SLF001
        self.assertNotIn(DUMP_STAGE, store._OWN_CODE_TYPES)  # noqa: SLF001
        self.assertNotIn(DUMP, store._NO_REST_TYPES)  # noqa: SLF001

    def test_recomputing_the_stage_checks_its_settings_and_never_falls_into_a_stepped_design(self) -> None:
        """RF-008-26 (la trampa de las specs 013 a 018): ``recompute_run`` del estado por periodo comprueba sus ajustes (``ValueError``) **antes de tocar el proyecto** (aquí, un objeto que no se puede
        usar) y no cae en la cadena por defecto, que repetiría un escalonado de la 013. El destino (T20: ``test_dump_recompute``) y el estado (T23) tienen ya su cálculo."""
        request = recompute_mod.RecomputeRequest(object(), "uid", DUMP_STAGE, {}, (), ())
        with self.assertRaises(ValueError) as caught:
            store.recompute_run(request)
        self.assertNotIn("escalonado", str(caught.exception))

    def test_reproducing_checks_the_request_and_the_settings(self) -> None:
        """RF-009-11: ``reproduce_dump`` y ``reproduce_dump_stage`` comprueban la petición (lo que no es una ``ReproduceRequest``, ``TypeError``; una de otro tipo, ``ValueError``) y, el estado por periodo
        (T23), sus ajustes **antes de leer nada** (``ValueError``); ninguna está entre las de la 013 (``REPRODUCE``)."""
        for name, op_type in (("reproduce_dump", DUMP), ("reproduce_dump_stage", DUMP_STAGE)):
            function = getattr(reproduce_mod, name)
            with self.subTest(funcion=name):
                with self.assertRaises(TypeError):
                    function("petición")
                with self.assertRaises(ValueError):
                    function(versions_reproduce.ReproduceRequest("des.quarry", {}, (), {}, ".", None))
                self.assertNotIn(name, reproduce_mod.REPRODUCE)
        with self.assertRaises(ValueError):
            reproduce_mod.reproduce_dump_stage(versions_reproduce.ReproduceRequest(DUMP_STAGE, {}, (), {}, ".", None))


class DumpDataTest(unittest.TestCase):
    """RF-031-01, RF-031-04, RF-031-07, RF-031-17 (plan 031 §5.2.3): las cuatro familias de datos y los cinco papeles."""

    def test_the_four_families_and_their_roles(self) -> None:
        """RF-031-04 (plan 031 §5.2.3): las cuatro familias nuevas con su tipo de dato, su almacén, su papel de salida y su extensión; las produce justo el tipo que dice §5.2.3 y ninguna otra; el
        nombre de cada una empieza por ``des_<código>_`` y ninguno es el comienzo de otro; los papeles no se repiten (ni con los de las specs 013 a 018 ni con los de ``res``); **ninguna es
        editable a mano en QGIS**; todas con un dato por operación (``named``)."""
        by_code = provenance.FAMILIES_BY_CODE
        stores = {"gpkg": datasets_model.Store.GPKG, "rasters": datasets_model.Store.RASTERS}
        produced: dict[str, list[str]] = {}
        for declared in provenance.OPERATION_TYPES_BY_NAME.values():
            for code in declared.outputs:
                produced.setdefault(code, []).append(declared.op_type)
        for code, (kind, store_name, role, extension, producer) in FAMILIES.items():
            with self.subTest(familia=code):
                family = by_code[code]
                self.assertEqual((family.kind, family.store, family.role, family.extension), (kind, stores[store_name], role, extension))
                self.assertEqual((family.prefix, family.named, family.qgis_editable), (f"des_{code}_", True, False))
                self.assertTrue(family.label and family.label[0].isupper())
                self.assertEqual(produced[code], [producer])
                spec = provenance.dataset_spec(code, "DMP-001", "V01", crs_epsg=25830)
                self.assertEqual((spec.module, spec.kind, spec.store, spec.role, spec.reader, spec.qgis_editable), ("des", kind, stores[store_name], role, family.reader, False))
        prefixes = [family.prefix for family in by_code.values()]
        self.assertEqual(len(set(prefixes)), len(prefixes))
        self.assertFalse([one for one in prefixes for other in prefixes if one != other and other.startswith(one)])
        roles = [family.role for family in by_code.values() if family.code not in FAMILIES]
        self.assertFalse({family.role for family in by_code.values() if family.code in FAMILIES} & set(roles))
        reserves_roles = {family.role for family in reserves_provenance.FAMILIES_BY_CODE.values()}
        self.assertFalse(set(FAMILIES[code][2] for code in FAMILIES) & reserves_roles)
        self.assertEqual(sorted(code for code in FAMILIES if len(produced[code]) != 1), [])

    def test_the_roles_are_constants_of_design_provenance(self) -> None:
        """RF-031-09, RF-031-17 (P-2, ADR-0035): los papeles son las constantes de ``design.provenance`` por las que ``reserves`` lee la capacidad sin importar geometría y ``des.dump_stage`` lee
        la tabla del balance; el papel ``balance`` es **el mismo** que el de la familia ``bal`` de ``res`` (el nombre es un contrato entre los dos paquetes)."""
        self.assertEqual((provenance.DUMP_CAPACITY_ROLE, provenance.DUMP_FINDINGS_ROLE, provenance.DUMP_STAGE_ROLE, provenance.DUMP_STAGE_TABLE_ROLE, provenance.BALANCE_ROLE),
                         ("dump_capacity", "dump_findings", "dump_stage", "dump_stage_table", "balance"))
        self.assertEqual(provenance.BALANCE_ROLE, reserves_provenance.BALANCE_ROLE)
        self.assertEqual(provenance.ENTITY_SURFACE_ROLE, "entity_surface")  # ya existe: la superficie del destino es la de toda entidad
        self.assertEqual(entities.entity_type("dump").surface_role, provenance.ENTITY_SURFACE_ROLE)

    def test_the_names_and_the_locators_use_the_code_not_the_name_of_the_person(self) -> None:
        """RF-031-01 (plan 031 §2.1, errata de la 016): los datos de ``des.dump`` van por ``DMP-nnn`` (dos destinos que solo se distinguen por mayúsculas o tildes darían el mismo nombre); la
        curva es ``des_dcc_<DMP>_<vNN>`` y el estado de un destino en un periodo, ``rasters/des_dst_<DMP>_<p>_<vNN>.tif``; una familia que no es de ``des``, rechazada."""
        self.assertEqual(provenance.dataset_name("dcc", "DMP-001"), "des_dcc_dmp_001")
        self.assertEqual(provenance.dataset_locator("dcc", "DMP-001", "V02"), "des_dcc_dmp_001_v02")
        self.assertEqual(provenance.dataset_locator("dfn", "DMP-001", "V12"), "des_dfn_dmp_001_v12")
        self.assertEqual(provenance.dataset_locator("dst", "DMP-001_p3", "V02"), "rasters/des_dst_dmp_001_p3_v02.tif")
        self.assertEqual(provenance.dataset_locator("dsr", "Estados", "V02"), "des_dsr_estados_v02")
        with self.assertRaises(ValueError):
            provenance.dataset_name("bal", "x")  # ``bal`` es de ``res``


class DumpRegistrationTest(unittest.TestCase):
    """RF-031-01, ADR-0025 §2: registrar y desregistrar sin dejar rastro."""

    def test_registering_and_unregistering_leaves_no_trace(self) -> None:
        """ADR-0025 §2: registrar las definiciones de los dos tipos (con sus funciones) las pone en el contrato de la 008 con su versión, su ámbito y la tolerancia de sus cifras; al salir, el
        registro es **exactamente** el de antes (dos veces: ninguna huella)."""
        before = snapshot()
        for _ in range(2):
            built = provenance.dump_operation_defs({name: never for name in provenance.DUMP_VERSION_TYPES}, {name: never for name in provenance.DUMP_REPRODUCIBLE})
            with registered(*built):
                for op_type in DUMP_TYPES:
                    definition = contract.OPERATIONS[op_type]
                    self.assertEqual((definition.module, definition.version, definition.scope), ("des", "1.0", "version"))
                    self.assertTrue(callable(definition.reproduce))
            self.assertEqual(snapshot(), before)

    @staticmethod
    @contextmanager
    def probe_registered() -> Iterator[Any]:
        """Un tipo de entidad **de prueba** sin comportamiento (``dprobe``, ``DPB``): con cadena y con los papeles de toda entidad, registrado solo desde aquí y quitado al salir."""
        names = ("name", "start", "support", "supports", "discarded", "reason")
        kinds = {"discarded": "bool"}
        families = tuple(params.entity_family("des.dprobe", name, kinds.get(name, "text"), False if name == "discarded" else None, (), ("RF-031-01",),
                                              "Prueba de la T02 de la 031 (sin valor real)", f"{name} of the probe") for name in names)
        spec = params.EntityParams("dprobe", "DPB", names, families, optional=("support", "supports", "reason"), label="Prueba")
        declared = entities.EntityType(spec, "des.dprobe", "des.dump_declared_reason", "des.dump_support_removed", provenance.ENTITY_SURFACE_ROLE, provenance.ENTITY_ROLE)
        entities.register_entity_type(declared)
        try:
            yield declared
        finally:
            entities.unregister_entity_type("dprobe")

    def test_a_probe_type_registers_next_to_the_dump_and_leaves_nothing(self) -> None:
        """RF-031-01 (la lección de la 016: un tipo de prueba antes del real): un tipo de entidad de prueba sin comportamiento se registra detrás del destino, el código ``DPB-001`` es suyo, el
        destino sigue siendo el mismo objeto y, al salir, el registro, la enumeración y los parámetros vuelven a ser los del programa (dos veces)."""
        dump_before = (entities.entity_type("dump"), params.entity_params("dump"))
        for _ in range(2):
            before = ([item.kind for item in entities.registered_types()], [item.value for item in entities.EntityKind], [item.kind for item in params.registered_entity_params()])
            with self.probe_registered() as declared:
                self.assertEqual([item.kind for item in entities.registered_types()], [*PROGRAM_KINDS, "dprobe"])
                self.assertEqual([item.value for item in entities.EntityKind], PROGRAM_KINDS)  # la enumeración es la de los tipos del programa
                self.assertIs(entities.kind_of_code("DPB-001"), entities.EntityKind("dprobe"))
                self.assertIs(entities.kind_of_code("DMP-001"), entities.EntityKind.DUMP)
                self.assertEqual(declared.prefix, "DPB")
                with self.assertRaises(ValueError):  # el prefijo y el tipo ya están
                    entities.register_entity_type(declared)
                self.assertIs(entities.entity_type("dump"), dump_before[0])
            self.assertEqual(([item.kind for item in entities.registered_types()], [item.value for item in entities.EntityKind], [item.kind for item in params.registered_entity_params()]), before)
            with self.assertRaises(ValueError):
                entities.kind_of_code("DPB-001")
        self.assertEqual((entities.entity_type("dump"), params.entity_params("dump")), dump_before)


class DumpLayerTest(unittest.TestCase):
    """RF-031-13, RF-015-27: la huella de un destino sale en ``des_enl_<vNN>``, con su estilo por tipo."""

    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        base.create_base(self.conn, cfx.CRS)

    def test_the_footprint_of_a_dump_comes_out_in_the_entity_layer(self) -> None:
        """RF-031-13, RF-015-27: la fila de un destino se escribe y se lee con su tipo, su estado y su contorno en float64."""
        row = dump_row()
        self.assertIs(row.kind, entities.EntityKind.DUMP)
        self.assertEqual(entity_layer.write_entity_layer(self.conn, "des_enl_v01", (row,), srs_id=25830), (1,))
        (found,) = entity_layer.read_entity_layer(self.conn, "des_enl_v01")
        self.assertEqual((found.code, str(found.kind), found.area_m2), ("DMP-001", "dump", 100.0))
        self.assertEqual(found.parts[0][0].tobytes(), row.parts[0][0].tobytes())

    def test_the_layer_has_its_style_by_type(self) -> None:
        """RF-031-13, RF-015-27 (los guardianes cuentan los tipos): el estilo de la capa de entidades lleva una regla por tipo, también la del destino (con su nombre en español y un color propio,
        distinto del de los demás tipos); las cifras por tipo de la capa (``LAYER_FIGURES``) lo llevan desde la T19 (su área, su volumen y su altura máxima; la prioridad y la capacidad son de
        ``EXTRA_COLUMNS``)."""
        self.assertIn("dump", cstyles.ENTITY_KINDS)
        label, color = cstyles.ENTITY_KINDS["dump"]
        self.assertEqual(label, "Escombrera")
        self.assertEqual(len(color), 3)
        others = [value[1] for kind, value in cstyles.ENTITY_KINDS.items() if kind != "dump"]
        self.assertNotIn(color, others)
        self.assertEqual([column for column, _key in entity_store.LAYER_FIGURES["dump"]], ["area_m2", "volume_m3", "thickness_max_m"])
        self.assertEqual(list(cstyles.ENTITY_KINDS)[-1], "dump")


if __name__ == "__main__":
    unittest.main()
