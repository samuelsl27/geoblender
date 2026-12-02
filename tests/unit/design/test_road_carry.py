# SPDX-License-Identifier: GPL-3.0-or-later
"""Traer las pistas de una superficie a otra **de la misma versión**: las definiciones (spec 022, T65; HU-022-3; RF-022-31, RF-022-17; D-20; DIFF-022c; RF-015-18, RF-015-04, RF-017-03; plan 022 S-5;
ADR-0034).

``design.road_carry`` copia, dentro de la versión editable, las pistas que parten de una superficie (el MDT de un avance, ``res_mdt_<plan>_<k>``) y sus ramales como pistas **nuevas**, con su propio código y
nombre, **sin resultados** («sin calcular») y con la **superficie siguiente** (el MDT del avance siguiente) como partida; cada ramal parte de la superficie de la pista nueva de la que partía su original.
Es el hermano, dentro de una versión, de ``entity_store.bring_entities`` (que sigue siendo entre versiones: ``des.entity_bring_same``). Estas pruebas cubren lo que **no necesita calcular**: lo que se copia, lo
que no, lo que se rechaza y lo que se avisa; y el orden y la cancelación del cálculo con un calculador de prueba (la prueba con una pista real de la 017 es ``milestone_advance_road.py``).

Sobre la cantera de la 014 (rejilla gruesa) con las entidades escritas como parámetros de V01 (y de V02, para el subconjunto): una cadena ``SOURCE → RDW-001 → RDW-002 → PLT-001`` (la pista «Pista A», su
«Ramal» y una plataforma encima), una rampa aparte (``RDW-003``) que parte de otra superficie, y como superficie siguiente el terreno del proyecto (que existe).
"""

from __future__ import annotations

import json
import unittest
from typing import Any, ClassVar

from tests.support import entity_fixtures as efx
from tests.support import quarry_fixtures as qfx
from tests.support.package import import_geoblender
from tests.support.versions_fixtures import change_counter, create_version

core_params = import_geoblender("core.params")
design_params = import_geoblender("design.params")
entities = import_geoblender("design.entities")
entity_store = import_geoblender("design.entity_store")
messages = import_geoblender("design.messages")
road_carry = import_geoblender("design.road_carry")
versions_model = import_geoblender("core.versions.model")
progress_model = import_geoblender("core.project.model")

SOURCE = "res_mdt_pl01_a1"
TARGET = qfx.START_DATASET  # el terreno del proyecto: existe
OTHER = "res_mdt_pl01_a3"
PERSON = "Samuel (IMGA)"
LABEL = "Año 2"
WORLD: dict[str, tuple[str, dict[str, Any]]] = {
    "RDW-001": ("Pista A", {"mode": "trace", "layer": "gis_fea_pistas_puntos", "profile": "pista_principal", "start": SOURCE, "origin": "Entrada", "destination": "Destino",
                            "supports": "RDW-002, PLT-001"}),
    "RDW-002": ("Ramal", {"mode": "trace", "layer": "gis_fea_pistas_puntos", "profile": "pista_principal", "start": "entity:RDW-001", "support": "entity:RDW-001",
                          "origin": "RDW-001@100,5", "destination": "Destino del ramal", "supports": "RDW-001"}),
    "PLT-001": ("P1", {"layer": "gis_fea_plataformas_ejes", "feature": "Eje 1", "start": "entity:RDW-002"}),
    "RDW-003": ("Rampa aparte", {"mode": "trace", "layer": "gis_fea_pistas_puntos", "profile": "pista_principal", "start": OTHER, "origin": "Entrada", "destination": "Destino"}),
}


def key(code: str, param: str) -> str:
    return design_params.entity_key(code, param)


class CarryCase(efx.EntityProjectCase):
    """V01 con el mundo de arriba escrito como parámetros (sin operaciones: son definiciones); V02, igual."""

    STEP_M = qfx.COARSE_STEP_M

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        core_params.register_families((*design_params.ENTITY_FAMILIES, *design_params.ROAD_FAMILIES))
        cls.addClassCleanup(core_params.unregister_families, "des")
        store = core_params.ParameterStore(cls.project)
        for version in (cls.v1, cls.v2):
            cls.clock.advance(minutes=1)
            with cls.project.write_transaction() as conn:
                for code, (name, values) in WORLD.items():
                    for param, value in {"name": name, **values}.items():
                        store.create(conn, key(code, param), value, kind="ADOPTADO", source="Prueba de la T65 de la 022", source_kind="person", decided_by=PERSON,
                                     reason="Prueba de la T65", version=version.code)
        cls.clock.advance(minutes=1)

    def query(self, sql: str, *args: Any) -> list[tuple[Any, ...]]:
        with self.project.read() as conn:
            return conn.execute(sql, args).fetchall()

    def values(self, version: Any, code: str) -> dict[str, Any]:
        """Los parámetros de la entidad ``code`` en ``version``, por último segmento de su clave."""
        prefix = key(code, "name").removesuffix("name")
        return {found[len(prefix):]: json.loads(value) for found, value in self.query(
            "SELECT key, value FROM gb_parameter WHERE scope = 'version' AND scope_uid = ? AND key LIKE ? ORDER BY key", version.uid, f"{prefix}%")}

    def registry(self, version: Any) -> dict[str, Any]:
        return {entry.record.code: entry.record for entry in entities.registry(self.project, version.uid)}

    def world(self, title: str) -> Any:
        """Una versión nueva con las dos pistas de la cadena (``RDW-001`` y su ramal ``RDW-002``) escritas como definiciones: lo que necesita cada prueba que parte de cero."""
        version = create_version(self.project, feature=title, title=title)
        store = core_params.ParameterStore(self.project)
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            for code in ("RDW-001", "RDW-002"):
                name, values = WORLD[code]
                for param, value in {"name": name, **values}.items():
                    store.create(conn, key(code, param), value, kind="ADOPTADO", source="Prueba de la T65", source_kind="person", decided_by=PERSON, reason="Prueba", version=version.code)
        self.clock.advance(minutes=1)
        return version

    def footprint(self) -> tuple[int, int, int]:
        """Lo que cambia al escribir: el contador de la base, los parámetros y los datos."""
        return (change_counter(self.root), self.query("SELECT count(*) FROM gb_parameter")[0][0], self.query("SELECT count(*) FROM gb_dataset")[0][0])


class CarryDefinitionsTest(CarryCase):
    """RF-022-31, RF-022-17, D-20: la copia de las definiciones dentro de una versión. **En orden** (``test_a`` a ``test_j``): cada una parte de lo que dejó la anterior."""

    found: ClassVar[Any]

    def test_a_the_candidates_are_the_roads_that_leave_the_surface_and_their_branches(self) -> None:
        """RF-022-31: «las pistas que parten del MDT del periodo y sus ramales» son la cadena de **pistas** desde la superficie: ``RDW-001`` y su ramal ``RDW-002``; no la plataforma que parte de
        la del ramal ni la rampa que parte de otra superficie; leer no escribe nada."""
        before = self.footprint()
        found = road_carry.candidates(self.project, "V01", SOURCE)
        self.assertEqual([(item.code, item.name) for item in found], [("RDW-001", "Pista A"), ("RDW-002", "Ramal")])
        self.assertEqual(road_carry.candidates(self.project, "V01", "res_mdt_pl01_a9"), ())
        self.assertEqual(self.footprint(), before)

    def test_b_the_plan_says_what_will_be_brought_without_writing(self) -> None:
        """RF-022-31, UI-18: ``plan_carry`` dice, **sin escribir**, qué pistas se traerán (su código y nombre nuevos y su partida) y lo que no; coincide con lo que escribirá ``carry_roads``."""
        before = self.footprint()
        plan = road_carry.plan_carry(self.project, "V01", SOURCE, TARGET, label=LABEL)
        self.assertFalse(plan.written)
        self.assertEqual([(item.source_code, item.code, item.name, item.start) for item in plan.carried],
                         [("RDW-001", "RDW-004", "Pista A (Año 2)", TARGET), ("RDW-002", "RDW-005", "Ramal (Año 2)", "entity:RDW-004")])
        self.assertEqual(plan.skipped, ())
        self.assertEqual(self.footprint(), before)

    def test_c_the_roads_are_brought_uncalculated_with_the_next_surface_as_their_start(self) -> None:
        """RF-022-31 (1) y (2), RF-015-18, RF-009-01: ``carry_roads`` crea **una pista nueva** por cada una, con código y nombre propios, **sin calcular** (ningún dato ni cifra), la partida de la
        primera es la superficie siguiente y la del ramal, **la de la pista nueva de la que partía su original** (``entity:RDW-004``); su origen en el eje de la anterior sigue el código nuevo
        (``RDW-004@100,5``); sus parámetros son copia (el tipo, el decisor y la fecha) con un motivo que dice de dónde salen; **las originales no cambian**."""
        before = {code: (self.values(self.v1, code), record.state) for code, record in self.registry(self.v1).items()}
        self.clock.advance(minutes=1)
        found = type(self).found = road_carry.carry_roads(self.project, "V01", SOURCE, TARGET, label=LABEL)
        self.assertTrue(found.written)
        self.assertEqual([(item.source_code, item.code, item.name) for item in found.carried], [("RDW-001", "RDW-004", "Pista A (Año 2)"), ("RDW-002", "RDW-005", "Ramal (Año 2)")])
        records = self.registry(self.v1)
        self.assertEqual({code: str(records[code].state) for code in ("RDW-004", "RDW-005")}, {"RDW-004": "uncalculated", "RDW-005": "uncalculated"})
        self.assertEqual((records["RDW-004"].start, records["RDW-004"].support), (TARGET, None))
        self.assertEqual((records["RDW-005"].start, records["RDW-005"].support), ("entity:RDW-004", "entity:RDW-004"))
        self.assertEqual((records["RDW-004"].name, records["RDW-005"].name), ("Pista A (Año 2)", "Ramal (Año 2)"))
        again = self.values(self.v1, "RDW-005")
        self.assertEqual((again["origin"], again["destination"], again["mode"], again["profile"]), ("RDW-004@100,5", "Destino del ramal", "trace", "pista_principal"))
        self.assertEqual(self.values(self.v1, "RDW-004")["supports"], "RDW-005", "lo que declaró apoyar y también se trae sigue el código nuevo; lo que no, se pierde")
        self.assertEqual({code: (self.values(self.v1, code), records[code].state) for code in before}, before, "las pistas de origen no cambian")
        self.assertEqual(self.query("SELECT count(*) FROM gb_dataset WHERE version_uid = ? AND name LIKE 'des!_%' ESCAPE '!'", self.v1.uid), [(0,)], "sin resultados")
        row = core_params.ParameterStore(self.project).get(key("RDW-004", "mode"), version=self.v1.uid)
        original = core_params.ParameterStore(self.project).get(key("RDW-001", "mode"), version=self.v1.uid)
        self.assertEqual((row.kind, row.decided_by, row.decided_at), (original.kind, original.decided_by, original.decided_at))
        (why,) = [reason for (reason,) in self.query(
            "SELECT h.reason FROM gb_parameter_history AS h JOIN gb_parameter AS p ON p.uid = h.parameter_uid WHERE p.key = ? AND p.scope = 'version' AND p.scope_uid = ? ORDER BY h.rev",
            key("RDW-004", "mode"), self.v1.uid)]
        self.assertIn("Copiada de RDW-001", why)
        self.assertNotIn("Traído de", why)
        store = core_params.ParameterStore(self.project)
        for code in ("RDW-004", "RDW-005"):
            self.assertIsNotNone(store.get(key(code, "name")), "la fila del proyecto del nombre, para renombrarla antes de calcularla")

    def test_d_the_notices_say_what_was_done_and_what_was_lost(self) -> None:
        """RF-022-31, UI-09: la nota de lo hecho (cuántas, de dónde, a dónde) y el aviso de la dependencia declarada que no se copia (``PLT-001``, que no se trae); los textos, sin marcadores
        ``{…}`` en los dos idiomas y con los nombres."""
        found = self.found
        self.assertEqual([item.code for item in road_carry.candidates(self.project, "V01", TARGET)], ["RDW-004", "RDW-005"], "ahora parten de la superficie siguiente")
        codes = [notice.code for notice in found.notices]
        self.assertEqual(codes[0], "des.carry_done")
        self.assertIn("des.entity_bring_supports_lost", codes)
        for notice in found.notices:
            for language in ("es", "en"):
                text = notice.text(language)
                self.assertNotIn("{", text)
        done = found.notices[0]
        self.assertEqual({name: dict(done.values)[name] for name in ("count", "source", "target", "version")}, {"count": 2, "source": SOURCE, "target": TARGET, "version": "V01"})

    def test_e_a_surface_that_is_already_the_start_of_another_entity_is_not_used_and_says_which(self) -> None:
        """RF-022-31, RF-015-04, ``des.entity_start_taken``: con la superficie siguiente ya ocupada (ahora, por ``RDW-004``), no se trae la pista cuya partida ocupa otra entidad —el aviso nombra la
        pista y **la que la ocupa**— ni lo que parte de ella (el ramal, con su aviso), y no se escribe nada."""
        before = self.footprint()
        found = road_carry.carry_roads(self.project, "V01", SOURCE, TARGET, label=LABEL)
        self.assertFalse(found.written)
        self.assertEqual(found.carried, ())
        self.assertEqual([(item.source_code, item.status, item.other) for item in found.skipped], [("RDW-001", "taken", "Pista A (Año 2)"), ("RDW-002", "dependent", "Pista A")])
        taken = [notice for notice in found.notices if notice.code == "des.carry_start_taken"]
        self.assertEqual([dict(notice.values)["other"] for notice in taken], ["Pista A (Año 2)"])
        self.assertEqual(dict(taken[0].values)["name"], "Pista A")
        self.assertEqual([notice.code for notice in found.notices if notice.code == "des.carry_depends_on_skipped"], ["des.carry_depends_on_skipped"])
        self.assertEqual(self.footprint(), before)
        self.assertEqual(messages.lookup("des.carry_start_taken").severity, "warning")

    def test_f_what_cannot_be_brought_is_refused_without_writing(self) -> None:
        """RF-022-31: la superficie siguiente que no existe, la misma superficie de origen y una pista que no sale de la superficie se rechazan **sin escribir nada** (``des.carry_target_missing``,
        ``des.carry_same_surface``, ``des.carry_unknown_road``); una versión que no existe o no es editable, con el rechazo de siempre (``core.version_unknown``, ``core.version_not_editable``)."""
        before = self.footprint()
        for expected, args, extra in (("des.carry_target_missing", (SOURCE, "res_mdt_pl01_a9"), {}), ("des.carry_same_surface", (SOURCE, SOURCE), {}),
                                      ("des.carry_unknown_road", (SOURCE, TARGET), {"codes": ["RDW-003"]}), ("des.carry_unknown_road", (SOURCE, TARGET), {"codes": ["PLT-001"]})):
            with self.subTest(expected=expected, args=args, extra=extra), self.assertRaises(messages.DesignError) as caught:
                road_carry.carry_roads(self.project, "V02", *args, **extra)
            self.assertEqual(caught.exception.code, expected)
            self.assertNotIn("{", caught.exception.text)
            self.assertNotIn("{", caught.exception.text_in("en"))
        v3 = create_version(self.project, feature="Superada", title="Superada")
        with self.project.write_transaction() as conn:
            conn.execute("UPDATE gb_version SET status = 'VIGENTE' WHERE uid = ?", (v3.uid,))
            conn.execute("UPDATE gb_version SET status = 'SUPERADO', reason_closed = ? WHERE uid = ?", ("Prueba", v3.uid))
        before = self.footprint()
        for version, code in (("V99", "core.version_unknown"), (v3.code, "core.version_not_editable")):
            with self.subTest(version=version), self.assertRaises(versions_model.VersionError) as caught:
                road_carry.carry_roads(self.project, version, SOURCE, TARGET)
            self.assertEqual(caught.exception.code, code)
        self.assertEqual(self.footprint(), before)

    def test_g_a_version_without_roads_on_the_surface_brings_nothing(self) -> None:
        """RF-022-31: si ninguna pista parte de la superficie, no se trae nada y se dice (``des.carry_nothing``), sin escribir; las pistas de origen que **ya no** parten de ella tampoco cuentan."""
        before = self.footprint()
        found = road_carry.carry_roads(self.project, "V02", "res_mdt_pl01_a7", TARGET)
        self.assertEqual((found.written, found.roads, [notice.code for notice in found.notices]), (False, (), ["des.carry_nothing"]))
        self.assertEqual(self.footprint(), before)

    def test_h_a_chosen_branch_brings_the_roads_it_leaves_from(self) -> None:
        """RF-022-31 («eligiendo … las pistas»): pedir solo el ramal trae también la pista de la que parte (la cadena no se rompe: sin ella el ramal no tendría de dónde partir) y lo dice
        (``des.carry_with_predecessor``); pedir solo la primera trae solo la primera; en V02, que tiene su propio mundo."""
        self.clock.advance(minutes=1)
        found = road_carry.carry_roads(self.project, "V02", SOURCE, TARGET, codes=["Pista A"], label=LABEL)
        self.assertEqual([(item.source_code, item.code) for item in found.carried], [("RDW-001", "RDW-004")])
        self.assertEqual([notice.code for notice in found.notices if notice.code == "des.carry_with_predecessor"], [])
        records = self.registry(self.v2)
        self.assertEqual(sorted(code for code in records if code not in WORLD), ["RDW-004"])
        self.assertEqual(records["RDW-002"].start, "entity:RDW-001", "el ramal original no cambia")
        v4 = self.world("Subconjunto")
        branch = road_carry.carry_roads(self.project, v4.code, SOURCE, TARGET, codes=["RDW-002"], label=LABEL)
        self.assertEqual([(item.source_code, item.code) for item in branch.carried], [("RDW-001", "RDW-003"), ("RDW-002", "RDW-004")])
        added = [notice for notice in branch.notices if notice.code == "des.carry_with_predecessor"]
        self.assertEqual([(dict(notice.values)["name"], dict(notice.values)["other"]) for notice in added], [("Pista A", "Ramal")])

    def test_i_a_failure_midway_leaves_nothing(self) -> None:
        """RF-022-31, RF-015-18: la copia es **una** transacción: si falla un parámetro a mitad, no queda ninguno de los anteriores."""
        v5 = self.world("A medias")
        before = self.footprint()
        real = core_params.ParameterStore.create
        calls: list[str] = []

        def failing(store: Any, conn: Any, name: str, *args: Any, **kwargs: Any) -> Any:
            calls.append(name)
            if len(calls) == 5:
                raise RuntimeError("fallo de prueba")
            return real(store, conn, name, *args, **kwargs)

        from unittest import mock
        with mock.patch.object(core_params.ParameterStore, "create", failing), self.assertRaises(RuntimeError):
            road_carry.carry_roads(self.project, v5.code, SOURCE, TARGET)
        self.assertGreaterEqual(len(calls), 5)
        self.assertEqual(self.footprint(), before)
        self.assertEqual(sorted(self.registry(v5)), ["RDW-001", "RDW-002"])
        found = road_carry.carry_roads(self.project, v5.code, SOURCE, TARGET)
        self.assertTrue(found.written, "después se puede traer")

    def test_j_a_road_brought_again_takes_the_name_of_its_period_on_the_base_name_and_never_piles_them_up(self) -> None:
        """RF-022-31 (1) («con su propio código y nombre»), UI-09, H3-N5: una pista traída al avance siguiente se llama como la original con el **periodo de destino** entre paréntesis; al traerla otra vez
        al siguiente (con ``source_label``, el nombre del periodo de que parte) **no se acumulan los sufijos** —«Pista A (Año 3)», no «Pista A (Año 2) (Año 3)»— y, si ese nombre ya está ocupado, lleva un
        número («Pista A (Año 3) 2»); sin ``source_label`` (la API de siempre), se conserva el nombre entero de la original. Las superficies siguientes se dan por existentes: la prueba es del nombre."""
        from unittest import mock

        version = self.world("Nombres")
        self.clock.advance(minutes=1)
        first = road_carry.carry_roads(self.project, version.code, SOURCE, TARGET, label="Año 2")
        self.assertEqual([item.name for item in first.carried], ["Pista A (Año 2)", "Ramal (Año 2)"])
        with mock.patch.object(road_carry, "_surface_exists", return_value=True):
            planned = road_carry.plan_carry(self.project, version.code, TARGET, "res_mdt_pl01_a3", label="Año 3")
            self.assertEqual([item.name for item in planned.carried], ["Pista A (Año 2) (Año 3)", "Ramal (Año 2) (Año 3)"], "sin source_label, el nombre entero de la original")
            self.clock.advance(minutes=1)
            second = road_carry.carry_roads(self.project, version.code, TARGET, "res_mdt_pl01_a3", label="Año 3", source_label="Año 2")
            self.assertEqual([item.name for item in second.carried], ["Pista A (Año 3)", "Ramal (Año 3)"])
            self.clock.advance(minutes=1)
            third = road_carry.carry_roads(self.project, version.code, TARGET, "res_mdt_pl01_a4", label="Año 3", source_label="Año 2")
            self.assertEqual([item.name for item in third.carried], ["Pista A (Año 3) 2", "Ramal (Año 3) 2"], "un nombre ocupado lleva un número")
        names = sorted(record.name for record in self.registry(version).values())
        self.assertEqual(len(names), len(set(names)), names)


class FakeRoads:
    """Un calculador de prueba: la pista de código ``code`` se «calcula» (queda en ``done``) o falla con el error que se le dio."""

    def __init__(self, fail: dict[str, Exception] | None = None) -> None:
        self.fail = fail or {}
        self.done: list[str] = []

    def __call__(self, project: Any, version: str, code: str, *, decided_by: str | None, budget_s: float) -> Any:
        yield progress_model.Progress("fake", 0, 2, f"calculando {code}")
        if code in self.fail:
            raise self.fail[code]
        yield progress_model.Progress("fake", 1, 2, f"guardando {code}")
        self.done.append(code)


class CarryCalculationTest(CarryCase):
    """RF-022-31 (3), D-20: calcular las pistas traídas **en orden de dependencia**, con progreso y Esc, dejando sin calcular, con su causa, la que no cabe y lo que parte de ella; con un calculador de
    prueba (la real, en ``milestone_advance_road.py``). Cada prueba parte de una versión nueva con ``RDW-001`` y su ramal; lo traído es ``RDW-003`` (la pista) y ``RDW-004`` (el ramal)."""

    def bring(self, title: str) -> Any:
        """Una versión nueva con las dos pistas y lo que trae ``carry_roads`` a la superficie siguiente."""
        version = self.world(title)
        return road_carry.carry_roads(self.project, version.code, SOURCE, TARGET, label=LABEL)

    @staticmethod
    def drive(work: Any) -> tuple[list[Any], Any]:
        shown = []
        for step in work:
            if step.result is not None:
                return shown, step.result
            shown.append(step)
        raise AssertionError("los pasos terminaron sin resultado")

    def test_a_they_are_calculated_in_the_order_of_the_chain_with_progress(self) -> None:
        """RF-022-31, D-20, RF-022-29: se calculan **primero la pista y después su ramal** (el ramal parte de la superficie de la primera), cada una con su avance (el porcentaje no retrocede, ``done`` ≤
        ``total``) y el último paso lleva el informe: las dos creadas, ninguna sin calcular, sin causas."""
        found = self.bring("En orden")
        fake = FakeRoads()
        shown, report = self.drive(road_carry.carry_calculate_steps(self.project, found, calculator=fake, chain=False))
        self.assertEqual(fake.done, ["RDW-003", "RDW-004"])
        self.assertEqual([(item.code, item.created, item.cause) for item in report.roads], [("RDW-003", True, None), ("RDW-004", True, None)])
        self.assertFalse(report.cancelled)
        self.assertEqual(report.pending, ())
        self.assertTrue(shown)
        self.assertEqual([step.done for step in shown], sorted(step.done for step in shown), "el avance no retrocede")
        self.assertTrue(all(step.done <= step.total for step in shown))
        self.assertTrue(any("Pista A (Año 2)" in step.message for step in shown), "el avance dice qué pista se calcula")

    def test_b_a_road_that_does_not_fit_stays_uncalculated_and_so_does_what_leaves_from_it(self) -> None:
        """RF-022-31 (último párrafo): una pista que no cabe en el MDT siguiente —aquí, un rechazo de la 017— queda **sin calcular con la causa y el lugar** que da la 017, y **también** lo que parte de
        ella (con su causa: «de la que parte, no se calculó»), sin que eso impida lo demás; la causa se da en los dos idiomas."""
        found = self.bring("No cabe")
        reason = messages.DesignError("des.entity_start_unknown", obj="Pista «Pista A (Año 2)»", field="des.road.rdw_003.origin", value="Entrada", entity="Pista A (Año 2)", version="V05")
        fake = FakeRoads({"RDW-003": reason})
        _shown, report = self.drive(road_carry.carry_calculate_steps(self.project, found, calculator=fake, chain=False))
        self.assertEqual(fake.done, [], "ni la que falla ni la que parte de ella se calcularon")
        first, second = report.roads
        self.assertEqual((first.code, first.created, first.cause.code), ("RDW-003", False, "des.entity_start_unknown"))
        self.assertIn("Pista A (Año 2)", first.cause.text("es"))
        self.assertIn("Entrada", first.cause.text("es"))
        self.assertEqual((second.code, second.created, second.cause.code), ("RDW-004", False, "des.carry_parent_uncalculated"))
        for language in ("es", "en"):
            self.assertIn("Pista A (Año 2)", second.cause.text(language))
            self.assertNotIn("{", second.cause.text(language))
        self.assertEqual(report.pending, ("RDW-003", "RDW-004"))
        states = {code: str(record.state) for code, record in self.registry_of(found.version).items() if code in ("RDW-003", "RDW-004")}
        self.assertEqual(states, {"RDW-003": "uncalculated", "RDW-004": "uncalculated"})

    def test_c_a_foreign_error_is_not_swallowed_and_what_was_done_stays(self) -> None:
        """RF-022-31: el rechazo de una pista (un error de Geoblender) se cuenta y se sigue; un error que **no** es de Geoblender (un fallo del programa) no se traga: sube, y lo ya calculado queda
        calculado."""
        found = self.bring("Fallo del programa")
        broken = FakeRoads({"RDW-004": RuntimeError("fallo del programa")})
        with self.assertRaises(RuntimeError):
            self.drive(road_carry.carry_calculate_steps(self.project, found, calculator=broken, chain=False))
        self.assertEqual(broken.done, ["RDW-003"])

    def test_d_closing_the_steps_with_esc_leaves_the_calculated_ones_and_says_so(self) -> None:
        """RF-022-31, RF-022-29, UI-16: cerrar los pasos (Esc) a mitad **deja completas las ya calculadas y sin calcular las demás**, y el informe (que quien llama conserva) lo dice
        (``cancelled``, y lo que queda en ``pending``); las definiciones siguen en la versión."""
        found = self.bring("Esc")
        fake = FakeRoads()
        report = road_carry.CarryReport(found.version)
        work = road_carry.carry_calculate_steps(self.project, found, calculator=fake, chain=False, report=report)
        for step in work:
            if fake.done == ["RDW-003"] and "Ramal" in step.message:
                break
        work.close()
        self.assertEqual(fake.done, ["RDW-003"])
        self.assertTrue(report.cancelled)
        self.assertEqual([(item.code, item.created) for item in report.roads], [("RDW-003", True)])
        self.assertEqual(report.pending, ("RDW-004",), "lo que quedó sin calcular")
        self.assertEqual(sorted(code for code in self.registry_of(found.version) if code in ("RDW-003", "RDW-004")), ["RDW-003", "RDW-004"])

    def registry_of(self, version_code: str) -> dict[str, Any]:
        with self.project.read() as conn:
            uid = conn.execute("SELECT uid FROM gb_version WHERE code = ?", (version_code,)).fetchone()[0]
        return {entry.record.code: entry.record for entry in entities.registry(self.project, uid)}


if __name__ == "__main__":
    unittest.main()
