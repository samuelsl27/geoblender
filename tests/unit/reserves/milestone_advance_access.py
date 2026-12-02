# SPDX-License-Identifier: GPL-3.0-or-later
"""La accesibilidad de las pistas del MDT de un avance, con proyecto (spec 022, T51; HU-022-4; RF-022-21, RF-022-17, RF-022-25; plan 022 §5.4 A13; ADR-0034; verificación única, hallazgo A-1), como prueba de
**hito**: ``check.py --completo`` la ejecuta (el «verde» tiene la de los hallazgos sin proyecto en ``test_advance_accessibility.py``).

Sobre el proyecto de ``milestone_advance_road`` (la cantera de 2 m con su plan de 4 periodos × 2 frentes en V01) con **una pista real de la 017** que parte del MDT de A1 y una **accesibilidad real**
hecha sobre «el MDT del avance con pistas»; el plan tiene un relleno más (1.100,5 m en la zona C, en A1) y un radio de revuelta de 25 m. La pista es una esquina de 40 m + 40 m con el radio de 20 m del
perfil de la referencia, cuyo arco queda sobre el relleno.

- **Sin pistas o sin accesibilidad no hay nada que comprobar** (:class:`AccessOnMdtTest`, ``test_a`` y ``test_b``): lo preparado no trae accesibilidad.
- **Lo que se lee** (``test_c``): el medio ancho de la calzada (5,25 m = f·A/2), el eje por estaciones con el radio de su curva (20 m) y lo alcanzable, que es la rejilla ``des_acc_`` guardada.
- **Los hallazgos** (``test_d``): un banco sin berma comunicada por cada banco de A1 y la curva de 20 m sobre el relleno (revuelta de 25 m), con su periodo, su lugar y su texto; los demás periodos, ninguno.
- **La ausencia con acceso** (``test_e``): otra accesibilidad con una entrada **sobre la berma** de un banco lo comunica y deja de salir; los demás siguen.
- **No se escriben** (``test_f``): lo que escribe ``res_afn_`` no los lleva y recalcular el avance con pistas al día (el recálculo prepara con lo vivo) los da en su cálculo.
"""

from __future__ import annotations

import dataclasses
import unittest
from typing import Any

import numpy as np

from tests.support import res_fixtures as fx
from tests.support import road_data as rd
from tests.support import stockpile_data as sdata
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.unit.design.test_access_operation import request as access_request
from tests.unit.design.test_platform_operation import finish
from tests.unit.design.test_road_prepare import BY, GRID, PROFILE, request
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_road as road_case

access_store = import_geoblender("design.access_store")
advance_access = import_geoblender("reserves.advance_access")
advance_create = import_geoblender("reserves.advance_create")
advance_recompute = import_geoblender("reserves.advance_recompute")
advance_run = import_geoblender("reserves.advance_run")
core_params = import_geoblender("core.params")
design_params = import_geoblender("design.params")
design_provenance = import_geoblender("design.provenance")
gis_reader = import_geoblender("gis.geotiff.reader")
model = import_geoblender("reserves.plan_model")
steps = import_geoblender("design.steps")

AXES_LAYER, ENTRIES_LAYER = "gis_fea_av_pistas_ejes", "gis_fea_av_pistas_entradas"
CORNER = ((230.0, 60.0), (270.0, 60.0), (270.0, 100.0))
"""La esquina de 40 m + 40 m (m locales) en la zona C, donde ningún frente excava: con R = 18 m, el arco va de (252, 60) a (270, 78)."""
ENTRY = (232.0, 60.0)
"""La entrada de la accesibilidad (m locales): el principio de la pista."""
FILL_BOX = (200.0, 40.0, 300.0, 110.0)
"""El relleno de A1 sobre la esquina (m locales): 0,5 m sobre la partida, así que no pone paredes que la pista no pueda seguir."""
TURN_RADIUS_M = 25.0
BENCH, CURVE = "res.advance_bench_no_access", "res.advance_turn_on_fill"
WIDE_PROFILE = "ancho"
WIDE_BERM_M = 6.5
"""El frente de esta prueba lleva una berma de 6,5 m: con celdas de 2 m tiene al menos tres celdas de ancho y, con ellas, un interior (las ocho vecinas a su cota) en el que apoyar una entrada."""


def line_layer(name: str, paths: tuple[tuple[tuple[float, float], ...], ...], names: tuple[str, ...]) -> Any:
    return sdata.FieldsLayer(name, "line", tuple(((rd.absolute(path, GRID),),) for path in paths), names, {})


def point_layer(name: str, points: tuple[tuple[float, float], ...], names: tuple[str, ...]) -> Any:
    return sdata.FieldsLayer(name, "point", tuple(((rd.absolute([point], GRID),),) for point in points), names, {})


class AccessOnMdtCase(road_case.RoadOnMdtCase):
    """El proyecto de la pista sobre el MDT con la accesibilidad registrada, la capa de ejes de la esquina y la de entradas."""

    @classmethod
    def declare_values(cls) -> None:
        super().declare_values()
        parameters = core_params.ParameterStore(cls.project)
        with cls.project.write_transaction() as conn:
            for value, number in {**prep.PROFILE_VALUES, "berm_m": WIDE_BERM_M}.items():
                parameters.create(conn, f"des.bench.{WIDE_PROFILE}.{value}", number, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason="Prueba de la accesibilidad", version=cls.v1.code)
        cls.clock.advance(minutes=1)

    @classmethod
    def write_surfaces(cls) -> None:
        super().write_surfaces()
        fx.write_grids(cls.project, [("relleno_camino", cls.raster(prep.block(cls.grid, FILL_BOX, 1100.5)))], message="Relleno de la zona C, 0,5 m sobre la partida")
        cls.clock.advance(minutes=1)

    @classmethod
    def store_plans(cls, *labels: str) -> None:
        probe = cls.blank()
        base = probe.make_plan(fronts=2, restore_lag_m=5.0, turn_radius_m=TURN_RADIUS_M)
        base = dataclasses.replace(base, fronts=tuple(dataclasses.replace(front, profile=WIDE_PROFILE) for front in base.fronts))
        fills = (*base.fills, model.Fill("relleno_camino", "Relleno del camino", "fill", "a1", prep.dataset("relleno_camino")))
        cls.plans = {label: probe.store(probe.derived(base, "Plan con pista", fills=fills)) for label in labels}

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        core_params.register_families(design_params.ACCESS_FAMILIES)
        cls.enterClassContext(registered(design_provenance.operation_def(design_provenance.ROAD_ACCESS, road_case.never, road_case.never), *design_provenance.ACCESS_FIGURES))
        sdata.write_layer(cls.project, cls.clock, line_layer(AXES_LAYER, (CORNER,), ("Esquina de la zona C",)))
        sdata.write_layer(cls.project, cls.clock, point_layer(ENTRIES_LAYER, (ENTRY,), ("Entrada de la pista",)))
        cls.clock.advance(minutes=1)
        cls.road_surface = ""

    # --- Ayudas ----------------------------------------------------------------------------------------------------------------

    def prepared(self) -> Any:
        """Lo preparado del plan con lo vivo del proyecto y, aparte, con la accesibilidad leída (``advance_access.attach_access``)."""
        return self.prepare(self.plan, restored=prep.dataset("restaurada_media"))

    def road_on_a1(self) -> str:
        """Crea la pista de la esquina que parte del MDT de A1: el nombre de su superficie (el MDT con pistas)."""
        asked = request("Pista de la zona C", mode="on_axis", layer=AXES_LAYER, surface=self.mdt("a1"), feature="Esquina de la zona C", profile=PROFILE, start_level_m=1100.5)
        self.clock.advance(minutes=1)
        calculation = finish(steps.road_run(self.project, asked, masks=self.masks_v1, version=self.v1.uid))
        stored = calculation.create(decided_by=BY)
        self.clock.advance(minutes=1)
        type(self).road_op = str(stored.handle.uid)
        return design_provenance.dataset_name(design_provenance.ENTITY_SURFACE_GRID, "Pista de la zona C")

    def accessibility(self, name: str, entry_layer: str = ENTRIES_LAYER, **changes: Any) -> Any:
        """Calcula y crea una accesibilidad de ``entry_layer`` sobre «el MDT con pistas» de A1."""
        asked = access_request(name, layer=entry_layer, surface=self.road_surface, name_field="nombre", **changes)
        self.clock.advance(minutes=1)
        calculation = finish(steps.access_run(self.project, asked, version=self.v1.uid, masks=self.masks_v1))
        stored = calculation.create(decided_by=BY)
        self.clock.advance(minutes=1)
        return calculation, stored

    def found(self, calculation: Any, code: str) -> list[Any]:
        return [item for item in calculation.findings if item.code == code]


class AccessOnMdtTest(AccessOnMdtCase):
    """RF-022-21 con una pista y una accesibilidad reales. **En orden** (``test_a`` a ``test_z``)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.advances()

    def test_a_without_roads_there_is_nothing_to_check(self) -> None:
        """RF-022-21 («cuando haya pistas en el MDT»): sin ninguna pista sobre un MDT, lo preparado con proyecto no trae accesibilidad y el cálculo no da hallazgos de este tipo."""
        prepared = advance_access.attach_access(self.project, self.prepared())
        self.assertIsNone(prepared.access)
        calculation = advance_run.advance_calculate(prepared, directory=self.folder("a"))
        self.assertEqual([item.code for item in calculation.findings if item.code in advance_create.ACCESS_FINDINGS], [])

    def test_b_a_road_without_accessibility_is_not_checked(self) -> None:
        """RF-022-21 («y su accesibilidad»): con la pista sobre el MDT de A1 y **sin** accesibilidad al día sobre su superficie, el periodo no tiene accesibilidad: lo que no se puede comprobar no se
        inventa (ningún hallazgo de este tipo)."""
        type(self).road_surface = self.road_on_a1()
        self.assertEqual(advance_recompute.advance_tail(self.project, self.v1.uid, self.plan.code, "a1"), self.road_surface)
        (road,) = access_store.roads_from(self.project, self.v1.uid, self.mdt("a1"))
        self.assertEqual(road.code, "RDW-001")
        prepared = advance_access.attach_access(self.project, self.prepared())
        self.assertIsNone(prepared.access)

    def test_c_what_is_read_is_the_road_its_section_and_what_is_reachable(self) -> None:
        """RF-022-21, RF-017-24, RF-017-25: con la accesibilidad hecha sobre la superficie de la pista, lo preparado trae, **solo en A1**, lo alcanzable (la rejilla ``des_acc_`` guardada: 1 alcanzable), la
        pista (su eje por estaciones de ``des_rdx_`` con el radio de su curva —18 m— y las rectas con ``NaN``) y el medio ancho de su calzada (f·A/2 = 3 · 4,5 / 2 = 6,75 m)."""
        calculation, _stored = self.accessibility("Accesibilidad de la zona C")
        self.assertTrue(calculation.entity is not None)
        prepared = advance_access.attach_access(self.project, self.prepared())
        self.assertIsNotNone(prepared.access)
        self.assertEqual([item.period for item in prepared.access.periods], ["a1"])
        period = prepared.access.of("a1")
        self.assertEqual((period.tail, period.accessibilities), (self.road_surface, ("ACC-001",)))
        stored_grid = gis_reader.read_geotiff(self.project.root / self.dataset(design_provenance.dataset_name(design_provenance.ACCESS_GRID, "Accesibilidad de la zona C")).locator).values
        np.testing.assert_array_equal(period.reachable, stored_grid > 0.5)
        self.assertTrue(period.reachable.any() and not period.reachable.all())
        (group,) = period.roads
        self.assertEqual((group.half_width_m, group.codes), (6.75, ("RDW-001",)))
        ((east, north, radius),) = group.axes
        self.assertEqual(east.shape, north.shape)
        self.assertEqual(set(np.unique(radius[np.isfinite(radius)]).tolist()), {18.0})
        self.assertTrue(np.isnan(radius).any() and np.isfinite(radius).any())
        self.assertAlmostEqual(float(east[0]), rd.absolute([CORNER[0]], GRID)[0][0], delta=1e-6)
        type(self).prepared_access = prepared

    def test_d_the_calculation_gives_the_bench_and_the_curve_findings_only_where_there_are_roads(self) -> None:
        """RF-022-21, CE-022-06: el cálculo da, en A1, un ``res.advance_bench_no_access`` por banco sin tramo de berma comunicado (la pista y lo alcanzable están en la zona C; los bancos del frente, en
        la A) y la curva de 18 m sobre el relleno (``res.advance_turn_on_fill``: revuelta de 25 m, el relleno de A1 pasa a los periodos siguientes pero **la pista no**: solo A1 tiene accesibilidad);
        los demás periodos no tienen ninguno. Cada uno con su periodo, su lugar y su texto en los dos idiomas, sin «?»."""
        calculation = advance_run.advance_calculate(self.prepared_access, directory=self.folder("d"))
        benches, curves = self.found(calculation, BENCH), self.found(calculation, CURVE)
        self.assertGreater(len(benches), 0)
        self.assertEqual([item.period for item in curves], ["a1"])
        self.assertEqual({item.period for item in benches}, {"a1"})
        (curve,) = curves
        self.assertEqual((curve.values["value"], curve.values["radius"]), ("18,00", "25,00"))
        self.assertGreater(curve.length_m or 0.0, 0.0)
        x, y = curve.place
        east, north = rd.absolute([(250.0, 60.0)], GRID)[0]
        self.assertTrue(abs(x - east) <= 25.0 and abs(y - north) <= 25.0, (x, y))
        for item in (*benches, *curves):
            for language in ("es", "en"):
                self.assertNotIn("?", item.text(language))
            self.assertIn("«A1»", item.text("es"))
        type(self).benches_without = len(benches)
        type(self).bench_places = [item.place for item in benches]

    def test_e_a_bench_with_a_reachable_berm_is_not_found(self) -> None:
        """RF-022-21, A11 de la 017 (la ausencia del hallazgo cuando hay acceso): una **segunda accesibilidad** con una entrada sobre la berma de un banco (la unión de las alcanzables, como en la
        verificación de la 012) lo comunica: ese banco deja de salir y los demás siguen."""
        before = self.found(advance_run.advance_calculate(self.prepared_access, directory=self.folder("e0")), BENCH)
        grid = self.prepared_access.job.grid
        mdt = gis_reader.read_geotiff(self.project.root / self.dataset(self.mdt("a1")).locator).values
        for first in before:  # el primer banco avisado cuya berma tiene interior (en el más bajo, junto al arranque, solo asoma una franja)
            row, col = int((grid.north - first.place[1]) // grid.dy), int((first.place[0] - grid.west) // grid.dx)
            level = float(mdt[row, col])
            flat = np.abs(mdt - level) < 1e-6  # la berma: las celdas de su cota con las ocho vecinas a la misma cota (en su interior, donde se puede andar: no en el borde de una pared)
            inner = flat.copy()
            for shift_row in (-1, 0, 1):
                for shift_col in (-1, 0, 1):
                    inner &= np.roll(np.roll(flat, shift_row, axis=0), shift_col, axis=1)
            if inner.any():
                break
        rows, cols = np.nonzero(inner)
        self.assertGreater(len(rows), 0)
        middle = len(rows) // 2
        east, north = grid.west + (cols[middle] + 0.5) * grid.dx, grid.north - (rows[middle] + 0.5) * grid.dy
        origin = rd.absolute([(0.0, 0.0)], GRID)[0]
        sdata.write_layer(self.project, self.clock, point_layer("gis_fea_av_entradas_berma", ((float(east - origin[0]), float(north - origin[1])),), ("Entrada sobre una berma",)))
        self.clock.advance(minutes=1)
        self.accessibility("Accesibilidad de la berma", "gis_fea_av_entradas_berma", walk_width_m=2.0)
        prepared = advance_access.attach_access(self.project, self.prepared())
        self.assertEqual(prepared.access.of("a1").accessibilities, ("ACC-001", "ACC-002"))
        after = self.found(advance_run.advance_calculate(prepared, directory=self.folder("e1")), BENCH)
        self.assertLess(len(after), len(before))
        self.assertNotIn(first.values["value"], [item.values["value"] for item in after if item.period == first.period])

    def test_z_what_res_advances_writes_does_not_carry_them_and_a_recalculation_gives_them_in_its_calculation(self) -> None:
        """RF-022-21, RF-022-25, T32: ``written_findings`` (lo que escribe ``res_afn_``) no lleva los de la accesibilidad, y recalcular el avance con las pistas al día (el recálculo prepara con lo vivo)
        los da en su cálculo: ``CreatedAdvances.calculation``."""
        calculation = advance_run.advance_calculate(self.prepared_access, directory=self.folder("z"))
        self.assertTrue(self.found(calculation, BENCH) and self.found(calculation, CURVE))
        self.assertEqual([item.code for item in advance_create.written_findings(calculation) if item.code in advance_create.ACCESS_FINDINGS], [])
        handle, work = advance_recompute.recompute_advances(self.request_for(self.created.operation_uid))
        self.assertTrue(handle.uid)
        last = None
        for last in work:
            pass
        redone = last.result.calculation
        self.assertTrue(self.found(redone, BENCH) and self.found(redone, CURVE))


if __name__ == "__main__":
    unittest.main()
