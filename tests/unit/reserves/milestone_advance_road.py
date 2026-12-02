# SPDX-License-Identifier: GPL-3.0-or-later
"""Las pistas sobre el MDT de un avance (spec 022, T32; HU-022-3; RF-022-17 y RF-022-25; CE-022-05; RF-015-04, RF-015-16 y RF-015-18; plan 022 §2.1, §5.2.3 y §8; ADR-0034), como prueba de **hito**:
``check.py --completo`` la ejecuta; el «verde» tiene las suyas, sin pistas, en ``milestone_advance_reproduce.py`` y la de que una pista parte de un MDT por su nombre en ``test_plan_registration.py``.

Sobre el proyecto de la cantera de ``milestone_advance_create`` (rejilla de 2 m, V01 con su plan de 4 periodos × 2 frentes) con lo mínimo del proyecto de las pistas de la 017 (su perfil de referencia, la capa de
puntos de origen y destino, los tipos de las entidades de la 015 y la pista): una **pista real de la 017 se crea con** ``start = res_mdt_<plan>_<k>`` **y queda grabada en ese MDT**.

- **«El MDT del avance con pistas» es la última superficie de su cadena** (:class:`RoadOnMdtTest`, RF-022-17): sin pistas es el propio MDT (``reserves.advance_recompute.advance_tail``); con una pista
  que parte de él, la superficie de la pista, **grabada** en el MDT (la superficie de partida de la pista es el MDT bit a bit, con la sección y la calzada puestas encima); con una segunda
  pista que parte de la superficie de la primera, la de la segunda.
- **Recalcular el avance deja la pista obsoleta con su causa** (RF-015-16, sin regla nueva del grafo): al cambiar la producción, el MDT del avance cambia de contenido y la pista que parte de él queda
  obsoleta con el MDT por causa (o, en cascada, lo que cambió el avance); recalcular el avance la deja obsoleta con **el MDT** como causa, y la pista **no se rehace sola sobre el MDT** de otro avance.
- **Traer las pistas de un avance al siguiente** (RF-022-17, RF-015-18: «Traer las entidades de…»): la pista se trae a otra versión **sin su partida** (el MDT era un dato de la versión de origen, ``entity_bring``
  la deja sin valor, con su aviso) y la persona le pone el MDT del avance siguiente como nueva partida; **de cada superficie parte una sola entidad** (``des.entity_start_taken``): dos pistas no parten
  del mismo MDT.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import res_fixtures as fx
from tests.support import road_data as rd
from tests.support import stockpile_data as sdata
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.unit.design import test_platform_prepare as platform_prep
from tests.unit.design.test_platform_operation import finish
from tests.unit.design.test_road_prepare import BY, GRID, KEY, PROFILE, request
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_reproduce as base

access = import_geoblender("gis.masks.access")
gis_reader = import_geoblender("gis.geotiff.reader")
params = import_geoblender("reserves.params")
design_messages = import_geoblender("design.messages")
advance_carry = import_geoblender("reserves.advance_carry")
advance_recompute = import_geoblender("reserves.advance_recompute")
res_messages = import_geoblender("reserves.messages")
road_carry = import_geoblender("design.road_carry")
core_params = import_geoblender("core.params")
design_params = import_geoblender("design.params")
design_provenance = import_geoblender("design.provenance")
entities = import_geoblender("design.entities")
entity_store = import_geoblender("design.entity_store")
res_provenance = import_geoblender("reserves.provenance")
road_profiles = import_geoblender("design.road_profiles")
steps = import_geoblender("design.steps")

DATASET = base.DATASET


def never(request: Any) -> Any:
    raise AssertionError("esta prueba no recalcula ni reproduce las pistas")


class RoadOnMdtCase(base.AdvancesCase):
    """Los avances de un plan en V01 y, además, lo mínimo de la 017: el perfil de referencia, la capa de puntos de las pistas y los tipos de las entidades y de la pista."""

    plan: Any
    created: Any
    masks_v1: Any

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        core_params.register_definitions(design_params.QUARRY_DEFINITIONS)
        cls.addClassCleanup(core_params.unregister_definitions, "des")
        core_params.register_definitions(res_provenance.VERIFY_DEFINITIONS)
        core_params.register_families(design_params.ROAD_PROFILE_FAMILIES)
        core_params.register_families(design_params.ROAD_FAMILIES)
        core_params.register_families(design_params.ENTITY_FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "des")
        cls.enterClassContext(registered(*road_profiles.OPERATIONS, design_provenance.operation_def(design_provenance.ROAD, never, never), *design_provenance.ROAD_FIGURES,
                                         *platform_prep.entity_definitions()))
        cls.masks_v1 = access.load_masks(cls.project, cls.v1.uid)
        declared = road_profiles.ProfileDeclaration("ITC 07.1.03 de la prueba", BY, "Perfil de la prueba de la T32", version=cls.v1.code)
        values = {param: getattr(rd.PROFILE, "class_name" if param.value == "class" else param.value) for param in design_params.RoadProfileParam}
        cls.clock.advance(minutes=1)
        road_profiles.edit_road_profiles(cls.project, (road_profiles.ProfileEdit(name="PISTA_PRINCIPAL", values=values),), declared)
        sdata.write_layer(cls.project, cls.clock, rd.layers()[0])
        cls.clock.advance(minutes=1)
        cls.store_plans("p")
        cls.plan, cls.created = cls.plans["p"], None

    @classmethod
    def advances(cls) -> Any:
        probe = cls.blank()
        probe.scratch = Path(__import__("tempfile").mkdtemp(prefix="gbr-"))
        cls.addClassCleanup(__import__("shutil").rmtree, probe.scratch, True)
        cls.created = probe.create(probe.calculate(cls.plan, folder=probe.folder("avances")))
        return cls.created

    def mdt(self, period: str) -> str:
        return f"res_mdt_{self.plan.code}_{period}"

    def road(self, name: str, *, start: str, **changes: Any) -> Any:
        """«Calcula» y «Crea» una pista de la 017 que parte de la superficie ``start`` (la capa de puntos de las pistas: del origen de la rampa al destino): la ``Calculation`` y lo guardado."""
        self.clock.advance(minutes=1)
        asked = request(name, surface=start, **changes)
        calculation = finish(steps.road_run(self.project, asked, masks=self.masks_v1, version=self.v1.uid))
        stored = calculation.create(decided_by=BY)
        self.clock.advance(minutes=1)
        return calculation, stored


class RoadOnMdtTest(RoadOnMdtCase):
    """RF-022-17, CE-022-05: una pista de la 017 grabada en el MDT de un avance. **En orden** (``test_a`` a ``test_d``)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.advances()

    def test_a_without_roads_the_mdt_with_roads_is_the_mdt_itself(self) -> None:
        """RF-022-17: sin ninguna pista que parta de él, «el MDT del avance con pistas» es el propio MDT del avance."""
        for period in ("a1", "a2"):
            self.assertEqual(advance_recompute.advance_tail(self.project, self.v1.uid, self.plan.code, period), self.mdt(period))

    def test_b_a_road_of_the_017_is_engraved_in_the_mdt_of_an_advance(self) -> None:
        """RF-022-17, CE-022-05, RF-015-04, ADR-0034: una pista real de la 017 creada con ``start = res_mdt_<plan>_a1`` **parte del MDT por su nombre** (lo lee bit a bit y lo anota como entrada con el papel de
        la superficie de partida de las pistas), queda **grabada** en él (su superficie es el MDT con la sección y la calzada puestas encima: la calzada a 1.096,5 m corta 3,5 m del terreno plano de 1.100 m y cambian celdas) y «el MDT del avance con pistas» pasa a ser **su
        superficie**; el MDT del otro avance sigue siendo el suyo."""
        calculation, stored = self.road("Pista del avance 1", start=self.mdt("a1"), start_level_m=1096.5, end_level_m=1096.5)
        type(self).road_uid, type(self).road_name = str(stored.handle.uid), "Pista del avance 1"
        used = {(name, role) for name, role in self.rows(
            "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in' AND io.item_kind = 'dataset'", self.road_uid)}
        self.assertIn((self.mdt("a1"), design_provenance.SURFACE_ROLE), used)
        mdt = gis_reader.read_geotiff(self.project.root / self.dataset(self.mdt("a1")).locator).values
        np.testing.assert_array_equal(calculation.entity.job.start, mdt)
        surface_name = design_provenance.dataset_name(design_provenance.ENTITY_SURFACE_GRID, self.road_name)
        engraved = gis_reader.read_geotiff(self.project.root / self.dataset(surface_name).locator).values
        self.assertGreater(int((engraved != mdt).sum()), 0, "la pista está grabada en el MDT")
        self.assertEqual(advance_recompute.advance_tail(self.project, self.v1.uid, self.plan.code, "a1"), surface_name)
        self.assertEqual(advance_recompute.advance_tail(self.project, self.v1.uid, self.plan.code, "a2"), self.mdt("a2"))

    def test_c_only_one_entity_starts_from_each_surface(self) -> None:
        """RF-022-17, ADR-0034, RF-015-04: de cada superficie parte una sola entidad: una segunda pista que parte del mismo MDT se rechaza con ``des.entity_start_taken`` (se dice al crearla, sin escribir nada);
        el límite es el de la 015 y no hay regla nueva."""
        before = self.rows("SELECT COUNT(*) FROM gb_operation")
        with self.assertRaises(design_messages.DesignError) as caught:
            finish(steps.road_run(self.project, request("Otra pista del avance 1", surface=self.mdt("a1")), masks=self.masks_v1, version=self.v1.uid))
        self.assertEqual(caught.exception.code, "des.entity_start_taken")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM gb_operation"), before)

    def test_d_bringing_the_roads_to_another_version_leaves_them_without_a_start_until_the_mdt_of_the_next_advance_is_chosen(self) -> None:
        """RF-022-17, RF-015-18, ADR-0034: «traer las pistas de un avance al siguiente» es «Traer las entidades de…» de la 015: la pista se trae a otra versión **sin su partida** (el MDT era un dato de V01,
        así que queda sin valor, con el aviso ``des.entity_bring_start_lost`` que lo nombra: **el límite**: se trae entre versiones, no dentro de una, y de cada superficie parte una sola entidad) y la
        persona le pone el MDT del avance siguiente como nueva partida; la pista queda sin calcular, con esa partida, y «el MDT con pistas» de ese avance sigue siendo el suyo hasta que se calcule."""
        brought = entity_store.bring_entities(self.project, self.v1.uid, self.v2.uid)
        (item,) = [entity for entity in brought.entities if entity.source_name == self.road_name]
        self.assertIsNone(item.start)
        lost = [notice for notice in brought.notices if notice.code == "des.entity_bring_start_lost"]
        self.assertTrue(lost)
        self.assertIn(self.mdt("a1"), str(lost[0].values))
        next_mdt = self.mdt("a2")
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, design_params.entity_key(item.code, "start"), value=next_mdt, reason="El MDT del avance siguiente", version=self.v2.code, **fx.PARAMS_BY_HAND)
        entry = entities.registry(self.project, self.v2.uid).get(item.code)
        self.assertEqual((entry.record.start, entry.record.state), (next_mdt, entities.EntityState.UNCALCULATED))
        self.assertEqual(advance_recompute.advance_tail(self.project, self.v2.uid, self.plan.code, "a2"), next_mdt)

    def test_z_recomputing_the_advance_leaves_the_road_stale_with_its_cause(self) -> None:
        """RF-022-17, RF-015-16, RF-022-25, CE-022-04: cambiar la producción deja obsoleto el avance y, **en cascada**, la pista grabada en su MDT, sin regla nueva del grafo; recalcular el avance cambia el
        contenido del MDT, así que la pista queda obsoleta **con el MDT por causa** (RF-015-16: su superficie de entrada cambió de hash) y no se rehace sola sobre el MDT de otro avance. Lo que partía del
        MDT del otro avance (ninguna pista) no cambia."""
        advances = self.created.operation_uid
        key = params.plan_key(self.plan.code, "production_t")
        self.assertEqual(self.stale_causes(self.road_uid), set())
        self.change_parameter(key, 150000.0)
        self.assertIn((base.PARAMETER, key), self.stale_causes(advances))
        self.assertTrue(self.stale_causes(self.road_uid), "la pista queda obsoleta en cascada con el avance")
        new = self.recompute_by_hand(advances)
        self.assertEqual(self.operation(new)["status"], "done")
        self.assertIn((DATASET, self.mdt("a1")), self.stale_causes(self.road_uid))
        self.assertEqual(self.stale_causes(new), set())


class RoadCarryTest(RoadOnMdtCase):
    """RF-022-31, RF-022-17, D-20, RF-015-16, CE-022-05: **«Traer las pistas al avance siguiente…» con una pista real de la 017**, dentro de la misma versión. **En orden** (``test_a`` a ``test_z``): (a) el par
    de superficies de un plan, (b) las definiciones, (c) calcularlas, (d) una que no cabe y (z) recalcular el avance deja la pista nueva obsoleta con su causa."""

    carry: Any
    original_op: str
    new_op: str

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.advances()

    def pair(self, period: str = "a1") -> Any:
        return advance_carry.carry_pair(self.project, self.plan.code, period, version=self.v1.uid)

    def entry(self, code: str) -> Any:
        return entities.registry(self.project, self.v1.uid).get(code)

    def test_a_the_pair_of_surfaces_is_the_mdt_of_the_period_and_the_next_one(self) -> None:
        """RF-022-31, RF-022-17: ``reserves`` nombra el par de un periodo del plan **creado en la versión** (el MDT del A1 y el del A2); el último periodo del plan y un plan sin avances creados en la
        versión se rechazan nombrando el plan y el periodo (o la versión), sin escribir nada."""
        pair = self.pair()
        self.assertEqual((pair.source, pair.target, pair.period_name, pair.next_name), (self.mdt("a1"), self.mdt("a2"), "A1", "A2"))
        before = self.rows("SELECT COUNT(*) FROM gb_operation")
        with self.assertRaises(res_messages.ResError) as caught:
            self.pair("a4")
        self.assertEqual(caught.exception.code, "res.carry_last_period")
        self.assertIn("A4", caught.exception.text)
        with self.assertRaises(res_messages.ResError) as caught:
            advance_carry.carry_pair(self.project, self.plan.code, "a1", version=self.v2.uid)
        self.assertEqual(caught.exception.code, "res.advance_not_created")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM gb_operation"), before)

    def test_b_the_definitions_are_copied_in_the_same_version_with_the_mdt_of_the_next_advance(self) -> None:
        """RF-022-31 (1): la pista del A1 (una pista real de la 017, creada con su MDT) se trae al A2 **en la misma versión**: pista nueva (``RDW-002``) con su código y nombre, copia de su definición, **sin
        calcular** y con ``res_mdt_<plan>_a2`` como partida; **la original, con su operación, su estado y su superficie, no cambia**."""
        _calculation, stored = self.road("Pista del avance 1", start=self.mdt("a1"), start_level_m=1096.5, end_level_m=1096.5)
        type(self).original_op = str(stored.handle.uid)
        before = self.entry("RDW-001")
        self.assertEqual((str(before.record.state), before.record.start), ("current", self.mdt("a1")))
        pair = self.pair()
        self.assertEqual([item.code for item in road_carry.candidates(self.project, self.v1.uid, pair.source)], ["RDW-001"])
        self.clock.advance(minutes=1)
        found = type(self).carry = road_carry.carry_roads(self.project, self.v1.uid, pair.source, pair.target, label=pair.next_name)
        self.assertTrue(found.written)
        self.assertEqual([(item.source_code, item.code, item.name, item.start) for item in found.carried], [("RDW-001", "RDW-002", "Pista del avance 1 (A2)", self.mdt("a2"))])
        new, again = self.entry("RDW-002"), self.entry("RDW-001")
        self.assertEqual((str(new.record.state), new.record.start, new.operation_uid), ("uncalculated", self.mdt("a2"), None))
        self.assertEqual((str(again.record.state), again.record.start, again.operation_uid), (str(before.record.state), before.record.start, before.operation_uid))
        self.assertEqual(advance_recompute.advance_tail(self.project, self.v1.uid, self.plan.code, "a2"), self.mdt("a2"), "sin calcular, el MDT con pistas del A2 es el suyo")
        store = core_params.ParameterStore(self.project)
        for item in ("origin", "destination", "profile"):
            self.assertEqual(store.get(design_params.entity_key("RDW-002", item), version=self.v1.uid).value, store.get(design_params.entity_key("RDW-001", item), version=self.v1.uid).value, item)

    def test_c_they_are_calculated_on_the_next_mdt_and_engraved_in_it(self) -> None:
        """RF-022-31 (3), RF-022-17, D-20, CE-022-05: la pista nueva se **calcula** con las reglas de la 017 sobre el MDT del A2: queda creada (``CURRENT``), **grabada en él** (su superficie es el MDT del A2
        con la sección y la calzada puestas encima: cambian celdas) y «el MDT del avance con pistas» del A2 pasa a ser la suya; lo que lee es el MDT del A2 (papel de la superficie de partida) y **no** el
        del A1; la original sigue como estaba; lo que sigue a toda orden de entidades (la capa de entidades) se pone al día."""
        report = road_carry.CarryReport(self.carry.version)
        seen = list(road_carry.carry_calculate_steps(self.project, self.carry, report=report))
        self.assertGreater(len(seen), 2)
        self.assertEqual([(item.code, item.created, item.cause) for item in report.roads], [("RDW-002", True, None)])
        self.assertEqual((report.pending, report.cancelled), ((), False))
        self.assertIsNotNone(report.chain)
        self.assertIsNone(report.chain.layer_failure)
        new = self.entry("RDW-002")
        type(self).new_op = str(new.operation_uid)
        self.assertEqual((str(new.record.state), new.record.start), ("current", self.mdt("a2")))
        used = {(name, role) for name, role in self.rows(
            "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in' AND io.item_kind = 'dataset'", self.new_op)}
        self.assertIn((self.mdt("a2"), design_provenance.SURFACE_ROLE), used)
        self.assertNotIn((self.mdt("a1"), design_provenance.SURFACE_ROLE), used)
        surface = design_provenance.dataset_name(design_provenance.ENTITY_SURFACE_GRID, "Pista del avance 1 (A2)")
        mdt = gis_reader.read_geotiff(self.project.root / self.dataset(self.mdt("a2")).locator).values
        engraved = gis_reader.read_geotiff(self.project.root / self.dataset(surface).locator).values
        self.assertGreater(int((engraved != mdt).sum()), 0, "la pista está grabada en el MDT del A2")
        self.assertEqual(advance_recompute.advance_tail(self.project, self.v1.uid, self.plan.code, "a2"), surface)
        original = self.entry("RDW-001")
        self.assertEqual((str(original.record.state), str(original.operation_uid)), ("current", self.original_op))
        self.assertEqual(advance_recompute.advance_tail(self.project, self.v1.uid, self.plan.code, "a1"),
                         design_provenance.dataset_name(design_provenance.ENTITY_SURFACE_GRID, "Pista del avance 1"))

    def test_d_a_road_that_does_not_fit_is_left_uncalculated_with_the_cause_of_the_017(self) -> None:
        """RF-022-31 (último párrafo), RF-017-16: la pista del A2 traída al A3 con una cota de fin que no cabe en su eje (un desnivel de 400 m en la distancia de la rampa) **queda creada sin calcular, con la
        causa y el lugar de la 017** (el rechazo de ``des.road_*``, con su nombre), sin cambiar la traza para que quepa ni tocar nada del A3 ni de las pistas de antes."""
        pair = self.pair("a2")
        self.clock.advance(minutes=1)
        found = road_carry.carry_roads(self.project, self.v1.uid, pair.source, pair.target, label=pair.next_name)
        (item,) = found.carried
        self.assertEqual((item.source_code, item.code, item.start), ("RDW-002", "RDW-003", self.mdt("a3")))
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, design_params.entity_key("RDW-003", "end_level_m"), value=1500.0, reason="Una cota de fin que no cabe", version=self.v1.code,
                                                            **fx.PARAMS_BY_HAND)
        report = road_carry.CarryReport(found.version)
        list(road_carry.carry_calculate_steps(self.project, found, report=report))
        (result,) = report.roads
        self.assertEqual((result.code, result.created), ("RDW-003", False))
        self.assertTrue(result.cause.code.startswith("des."), result.cause.code)
        self.assertIn("Pista del avance 1 (A2) (A3)", result.cause.text("es"))
        self.assertEqual(report.pending, ("RDW-003",))
        self.assertIsNone(report.chain, "sin ninguna creada, no hay nada que poner al día")
        unchanged = self.entry("RDW-003")
        self.assertEqual((str(unchanged.record.state), unchanged.operation_uid), ("uncalculated", None))
        self.assertEqual(advance_recompute.advance_tail(self.project, self.v1.uid, self.plan.code, "a3"), self.mdt("a3"))
        self.assertEqual(self.stale_causes(self.original_op), set())

    def test_z_recomputing_the_advance_leaves_the_new_road_stale_with_the_mdt_as_the_cause(self) -> None:
        """RF-022-31 (último párrafo), RF-022-17, RF-015-16, RF-022-25: recalcular el avance siguiente (cambiar la producción y repetir ``res.advances``) cambia el contenido del MDT del A2, así que la pista
        nueva queda **obsoleta con el MDT del A2 como causa**, como la del A1 con el suyo; recalcular el avance no la rehace sola."""
        advances = self.created.operation_uid
        key = params.plan_key(self.plan.code, "production_t")
        self.change_parameter(key, 150000.0)
        new = self.recompute_by_hand(advances)
        self.assertEqual(self.operation(new)["status"], "done")
        self.assertIn((DATASET, self.mdt("a2")), self.stale_causes(self.new_op))
        self.assertIn((DATASET, self.mdt("a1")), self.stale_causes(self.original_op))
        self.assertEqual(self.stale_causes(new), set())
        self.assertEqual(str(self.entry("RDW-002").record.state), "stale")


if __name__ == "__main__":
    unittest.main()
