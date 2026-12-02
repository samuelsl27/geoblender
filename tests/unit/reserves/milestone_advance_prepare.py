# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparar los avances con proyecto, sin escribir nada (spec 022, T29; HU-022-2; RF-022-08, 10, 13, 15, 16; §8 de la spec «Casos límite»; plan 022 §2.1, §5.2.1, §5.2.2, §5.3.2 y §5.4; ADR-0034).

Sobre el proyecto de la cantera de ``tests.support.quarry_fixtures`` (V01 con sus máscaras; V02 sin compilar) con rejilla gruesa de 2 m (200 × 200 celdas) y, para la rejilla fina, de 1 m:
una partida plana a 1.100 m y una final plana a 1.020 m (la capa horizontal homogénea de ``tests.support.advance_case``, CE-022-03), las bases de las ocho unidades de ``plan_data`` como rejillas
del proyecto, la columna de materiales guardada con ``res.edit_materials`` y sus densidades y K, el perfil de banco 9/3,5/75/60 (013) por sus claves ``des.bench.p.*``, una partición de fases
(``res.phases``, modo ``repair`` con la capa dibujada: la geometría tal cual, T27), las capas de arranque y de contornos fijados y los planes (``res.edit_plan``, T04). **Nada se escribe al preparar**
(la huella de toda la carpeta del proyecto es la de antes y no se crea ninguna fila «sin confirmar» de ningún parámetro).

Lo que se comprueba: el :class:`~reserves.plan_model.AdvanceJob` que se arma da con ``calibrate_plan`` (T15) **las mismas posiciones** que el caso de ``advance_case`` sin proyecto; los hashes de
contenido de las entradas cambian con la geometría y no con un campo ajeno; el determinismo bit a bit; y cada rechazo de §8 de la spec (con su texto: objeto, campo, valor y salida).

**Paso «hito» (T63; B-2, DIFF-022g; plan 022 §7.4, errata del 28/11/2026):** esta prueba con proyecto era ``test_advance_prepare.py`` y pasó a ``milestone_advance_prepare.py``: el «verde» (``tools/check.py``) no la descubre y la ejecuta el paso «hito» de ``--completo`` (la publicación lo pide siempre), para que el coste de la 022 en el «verde» no pase de ≈ +15 s. Se conservan todas sus pruebas y las citas de sus requisitos.
"""

from __future__ import annotations

import dataclasses
import unittest
from pathlib import Path
from collections.abc import Sequence
from typing import Any
from unittest import mock

import numpy as np

from tests.support import advance_case as ac
from tests.support import phases_project as pp
from tests.support import plan_data as pdata
from tests.support import quarry_fixtures as qfx
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered

advance_store = import_geoblender("reserves.advance_store")
fronts_mod = import_geoblender("reserves.advance_fronts")
model = import_geoblender("reserves.plan_model")
plan_store = import_geoblender("reserves.plan_store")
phases_store = import_geoblender("reserves.phases_store")
materials = import_geoblender("reserves.materials")
surfaces = import_geoblender("reserves.surfaces")
params = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
res_store = import_geoblender("reserves.store")
messages = import_geoblender("reserves.messages")
polygons_mod = import_geoblender("reserves.polygons")
volumes = import_geoblender("reserves.volumes")
design_params = import_geoblender("design.params")
core_params = import_geoblender("core.params")
core_ops = import_geoblender("core.provenance.operations")
versions_store = import_geoblender("core.versions.store")
versions_model = import_geoblender("core.versions.model")
session_mod = import_geoblender("core.project.session")
provenance_messages = import_geoblender("core.provenance.messages")
gis = import_geoblender("gis")
gis_writer = import_geoblender("gis.geotiff.writer")
gis_messages = import_geoblender("gis.messages")

PHASE_COLUMNS = (("nombre", "TEXT"), ("orden", "INTEGER"), ("papel", "TEXT"), ("cuenta", "INTEGER"), ("resto", "INTEGER"), ("nota", "DOUBLE"))
FRONT_COLUMNS = (("frente", "TEXT"), ("nota", "TEXT"))
CONTOUR_COLUMNS = (("frente", "TEXT"), ("periodo", "TEXT"), ("nota", "TEXT"))
PARTITION = "av01"
"""El código de la partición de fases de V01."""
PROFILE = "p"
"""El perfil de banco 9/3,5/75/60 de ``plan_data`` (``des.bench.p.*``)."""
PROFILE_VALUES = {"height_m": pdata.FRONT_PROFILE.h_m, "face_deg": pdata.FRONT_PROFILE.face_deg, "berm_m": pdata.FRONT_PROFILE.berm_m, "anchor_m": pdata.FRONT_PROFILE.anchor_m}
PRODUCTION_T = 100000.0
SURFACES = ("partida", "final", "restaurada", "relleno", "escombrera")


def dataset(label: str) -> str:
    """El dato de la rejilla del proyecto que se escribe con la etiqueta ``label`` (``gis_dtm_<etiqueta>``)."""
    return f"gis_dtm_{label}"


def local(points: Sequence[Sequence[float]]) -> np.ndarray:
    """Puntos locales (m desde la esquina de la cantera) en absolutas float64."""
    return pp.absolute(points)


def line_entity(*points: tuple[float, float]) -> tuple[tuple[np.ndarray, ...], ...]:
    return ((local(points),),)


def point_entity(x: float, y: float) -> tuple[tuple[np.ndarray, ...], ...]:
    return ((local([(x, y)]),),)


def rect_entity(x0: float, y0: float, x1: float, y1: float) -> tuple[tuple[np.ndarray, ...], ...]:
    """Un polígono rectangular (un anillo cerrado) en absolutas."""
    return ((pp.closed(local(pdata.rect_ring(x0, y0, x1, y1))),),)


def multipart_rect_entity(*boxes: tuple[float, float, float, float]) -> tuple[tuple[np.ndarray, ...], ...]:
    """Una entidad de varias partes poligonales (una por caja)."""
    return tuple((pp.closed(local(pdata.rect_ring(*box))),) for box in boxes)


def block(grid: Any, box: tuple[float, float, float, float], inside: float, outside: float = np.nan) -> np.ndarray:
    """Una superficie de ``grid`` que vale ``inside`` en las celdas con el centro dentro de la caja local ``(x0, y0, x1, y1)`` y ``outside`` en las demás."""
    x, y = qfx.local_centers(grid)
    found = np.full(grid.shape, outside, dtype=np.float64)
    found[(x > box[0]) & (x < box[2]) & (y > box[1]) & (y < box[3])] = inside
    return found


QuarryTestCase = qfx.QuarryProjectCase
"""El proyecto de la cantera como clase de pruebas (el nombre acaba en «TestCase»: así la regla TST-08 reconoce las mezclas)."""


class PrepareCase(QuarryTestCase):
    """El proyecto de la cantera (rejilla de 2 m) con todo lo que lee el plan de avances; cada prueba crea sus planes con un código propio (las pruebas de una clase comparten el proyecto)."""

    STEP_M = qfx.COARSE_STEP_M
    WITH_COLUMN = True
    SKIP_DENSITY: tuple[str, ...] = ()
    LOOSE_FIRST = False
    serial = 0
    declaration: Any

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.populate()

    @classmethod
    def populate(cls) -> None:
        """Lo que la clase pone en el proyecto ya abierto (``project``, ``clock``, ``v1`` y ``grid``): los registros, las superficies, las capas, los valores y la partición. Aparte para que el
        rendimiento (``tests.support.plan_perf``) lo haga sobre un proyecto de otra rejilla."""
        cls.enterClassContext(fx.res_registered(cls.recompute_functions()))
        cls.enterClassContext(registered(*provenance.PLAN_FIGURES))
        core_params.register_definitions(params.PLAN_DEFINITIONS)
        core_params.register_families(params.PLAN_FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "res")
        core_params.register_definitions(design_params.DEFINITIONS)
        core_params.register_families(design_params.FAMILIES)
        cls.addClassCleanup(core_params.unregister_definitions, "des")
        cls.addClassCleanup(core_params.unregister_families, "des")
        cls.declaration = plan_store.Declaration(source="Valores sintéticos de prueba", decided_by="Samuel (IMGA)", reason="Prueba de los avances", source_kind="document",
                                                 kind="HIPÓTESIS", version=cls.v1.code)
        cls.write_surfaces()
        cls.write_layers()
        cls.declare_values()
        cls.create_partition()
        cls.snapshot()

    @classmethod
    def recompute_functions(cls) -> Any:
        """Las funciones de recálculo reales que registra la clase por tipo de operación (``fx.res_registered``): ninguna por defecto (las pruebas de preparar no recalculan; T32 pone la de ``res.advances``)."""
        return None

    # --- El proyecto ------------------------------------------------------------------------------------------------------------------

    @classmethod
    def raster(cls, values: np.ndarray) -> Any:
        return gis.Raster(cls.grid, values, qfx.CRS, qfx.VERTICAL)

    @classmethod
    def write_surfaces(cls) -> None:
        """La partida (1.100 m) y la final (1.020 m) planas, la restaurada (1.030 m), un relleno y una escombrera con su huella, y las bases de las unidades, como rejillas del proyecto."""
        ground, floor = np.full(cls.grid.shape, ac.GROUND), np.full(cls.grid.shape, ac.FLOOR)
        found: dict[str, np.ndarray] = {"partida": ground, "final": floor, "restaurada": np.full(cls.grid.shape, 1030.0),
                                        "relleno": block(cls.grid, (20.0, 20.0, 60.0, 60.0), 1105.0), "escombrera": block(cls.grid, (260.0, 20.0, 300.0, 60.0), 1110.0)}
        if cls.WITH_COLUMN:
            for item, base in zip(pdata.COLUMN, pdata.column_bases(ground, floor), strict=True):
                if base is not None:
                    found[f"base_{item.code}"] = base
        fx.write_grids(cls.project, [(label, cls.raster(values)) for label, values in found.items()], message="Superficies de los avances")
        cls.clock.advance(minutes=1)

    @classmethod
    def write_layers(cls) -> None:
        """Las fases dibujadas A, B y C (la C no cuenta para la producción), las líneas de arranque (de un frente, de dos y un punto) y los contornos fijados."""
        phases = ((("A", 10.0, 110.0), 1, 1), (("B", 110.0, 210.0), 2, 1), (("C", 210.0, 310.0), 3, 0))
        entities = tuple(rect_entity(x0, 10.0, x1, 110.0) for (_name, x0, x1), _order, _counts in phases)
        rows = tuple((name, order, "explotación", counts, 0, (x1 - x0) * 100.0) for (name, x0, x1), order, counts in phases)
        pp.write_layer(cls.project, cls.clock, pp.Layer("gis_fea_av_fases", "polygon", entities, PHASE_COLUMNS, rows))
        pp.write_layer(cls.project, cls.clock, pp.Layer("gis_fea_av_recinto", "polygon", (rect_entity(10.0, 10.0, 310.0, 110.0),), (("nombre", "TEXT"),), (("Recinto",),)))
        pp.write_layer(cls.project, cls.clock, pp.Layer("gis_fea_av_arranque_f1", "line", (line_entity((10.0, 10.0), (10.0, 110.0)),), FRONT_COLUMNS, (("F1", "oeste de A"),)))
        pp.write_layer(cls.project, cls.clock, pp.Layer("gis_fea_av_arranques", "line", (line_entity((10.0, 10.0), (10.0, 110.0)), line_entity((110.0, 10.0), (110.0, 110.0))),
                                                         FRONT_COLUMNS, (("f1", "oeste de A"), ("F2", "oeste de B"))))
        pp.write_layer(cls.project, cls.clock, pp.Layer("gis_fea_av_punto", "point", (point_entity(10.0, 60.0),), FRONT_COLUMNS, (("F1", "centro del borde oeste"),)))
        pp.write_layer(cls.project, cls.clock, pp.Layer("gis_fea_av_contornos", "polygon", (rect_entity(0.0, 0.0, 50.0, 120.0),), CONTOUR_COLUMNS, (("F1", "a2", "corregido a mano"),)))

    @classmethod
    def declare_values(cls) -> None:
        """La columna de materiales (``res.edit_materials``) con las bases de las unidades, sus densidades y K, y el perfil de banco (013), como valores de V01."""
        if cls.WITH_COLUMN:
            last = len(pdata.COLUMN) - 1
            units = []
            for number, item in enumerate(pdata.COLUMN):
                state = "loose" if cls.LOOSE_FIRST and number == 0 else "in_situ"
                base = None if number == last else surfaces.SurfaceRef(dataset=dataset(f"base_{item.code}"), label=f"Base {item.code}")
                units.append(materials.Unit(item.code, item.code.upper(), "natural", "useful" if item.useful else "waste", state, base))
            handle = core_ops.begin_operation(cls.project, provenance.EDIT_MATERIALS, settings={"units": len(units)}, executor="blender")
            res_store.save_materials(cls.project, handle, materials.MaterialColumn(tuple(units)))
        parameters = core_params.ParameterStore(cls.project)
        cls.clock.advance(minutes=1)
        with cls.project.write_transaction() as conn:
            for item in pdata.COLUMN:
                if cls.WITH_COLUMN and item.code not in cls.SKIP_DENSITY:
                    parameters.create(conn, params.density_key(item.code), item.density_t_m3, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason="Prueba de los avances")
                if cls.WITH_COLUMN:
                    parameters.create(conn, params.swell_key(item.code), item.swell, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason="Prueba de los avances", version=cls.v1.code)
            for value, number in PROFILE_VALUES.items():
                parameters.create(conn, f"des.bench.{PROFILE}.{value}", number, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason="Prueba de los avances", version=cls.v1.code)
        cls.clock.advance(minutes=1)

    @classmethod
    def create_partition(cls) -> None:
        """La partición de V01 (``phs``, modo ``repair`` con la capa dibujada: la geometría tal cual) con las fases A, B y C."""
        request = phases_store.PhasesRequest(code=PARTITION, layer="gis_fea_av_fases", name_field="nombre", order_field="orden", role_field="papel", counts_field="cuenta",
                                             rest_field="resto", area_field="nota", enclosure_layer="gis_fea_av_recinto", mode="repair")
        calculation = phases_store.calculate(phases_store.prepare_phases(cls.project, request, version=cls.v1.code))
        phases_store.create_phases(cls.project, calculation)
        cls.clock.advance(minutes=1)

    @classmethod
    def snapshot(cls) -> None:
        cls.base = pp.project_digest(cls.root)
        cls.parameter_rows = cls.rows("SELECT COUNT(*) FROM gb_parameter")

    @classmethod
    def rows(cls, sql: str, *args: Any) -> list[tuple[Any, ...]]:
        with cls.project.read() as conn:
            return conn.execute(sql, args).fetchall()

    # --- Planes y peticiones --------------------------------------------------------------------------------------------------

    def plan_code(self) -> str:
        type(self).serial += 1
        return f"pl{self.serial:02d}"

    def make_plan(self, *, fronts: int = 1, restored: bool = True, fills: bool = True, **changes: Any) -> Any:
        """Un plan de prueba (cuatro periodos de un año a 100.000 t/año desde 2027-01-01; 1 ó 2 frentes por azimut 90° con reparto 100 % ó 50 %; un relleno en A1 y una escombrera en A2)."""
        periods = tuple(model.Period(f"a{number}", f"A{number}", "years", years=1.0) for number in range(1, 5))
        periods = changes.get("periods", periods)
        share = 100.0 / max(fronts, 1)
        front_one = model.Front("f1", "F1", ("A",), "azimuth", 90.0, None, PROFILE, dataset("final"), "gis_fea_av_arranque_f1" if fronts == 1 else "gis_fea_av_arranques",
                                {period.code: share for period in periods})
        front_two = model.Front("f2", "F2", ("B",), "azimuth", 90.0, None, PROFILE, dataset("final"), "gis_fea_av_arranques", {period.code: share for period in periods})
        built = (front_one, front_two)[:fronts]
        filled = (model.Fill("relleno_a1", "Relleno del hueco", "fill", "a1", dataset("relleno")), model.Fill("escombrera_a2", "Escombrera", "dump", "a2", dataset("escombrera")))
        values: dict[str, Any] = dict(start_date="2027-01-01", production_t=PRODUCTION_T, restore_lag_m=50.0 if restored else None, restore_angle_deg=45.0 if restored else None,
                                      turn_radius_m=7.5, fronts=built, fills=filled if fills else ())
        values.update(changes)
        values["periods"] = periods
        code = self.plan_code()
        return model.Plan(code, f"Plan {code}", **values)

    def store(self, plan: Any) -> Any:
        """Guarda el plan (``res.edit_plan``, valores de V01) y devuelve el plan guardado."""
        self.clock.advance(minutes=1)
        plan_store.edit_plan(self.project, plan, self.declaration)
        type(self).snapshot()
        return plan

    def request(self, plan: Any, **changes: Any) -> Any:
        base: dict[str, Any] = dict(plan=plan.code, partition=PARTITION, start=dataset("partida"), restored=dataset("restaurada"))
        if len(plan.fronts) > 1:
            base["start_field"] = "frente"
        base.update(changes)
        return advance_store.AdvanceRequest(**base)

    def prepare(self, plan: Any, version: Any = None, **changes: Any) -> Any:
        return advance_store.prepare_advances(self.project, self.request(plan, **changes), version=(self.v1 if version is None else version).code)

    def reject(self, plan: Any, code: str, **changes: Any) -> Any:
        with self.assertRaises(messages.ResError) as caught:
            self.prepare(plan, **changes)
        self.assertEqual(caught.exception.code, code, caught.exception.text)
        self.assertUntouched()
        return caught.exception

    def change_parameter(self, key: str, value: Any) -> None:
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, key, value=value, reason="Se cambia un valor del plan", version=self.v1.code)
        type(self).snapshot()

    def assertUntouched(self) -> None:  # noqa: N802
        """Ni una operación, ni un parámetro, ni una fila, ni un fichero: la huella de toda la carpeta del proyecto es la de antes y no hay ninguna fila de parámetro más."""
        self.assertEqual(pp.project_digest(self.root), self.base)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM gb_parameter"), self.parameter_rows)

    FIELDS = ("start_date", "production_t", "production_m3", "magnitude", "days_per_year", "tolerance_pct", "restore_lag_m", "restore_angle_deg", "turn_radius_m", "periods", "fronts", "fills")

    def derived(self, base: Any, name: str, **changes: Any) -> Any:
        """Otro plan (con un código nuevo) con los valores de ``base`` y los de ``changes`` en su lugar."""
        code = self.plan_code()
        return model.Plan(code, f"{name} {code}", **{**{field: getattr(base, field) for field in self.FIELDS}, **changes})


def case_job(fronts: Sequence[Any], grid: Any, fixed: Sequence[tuple[Any, ...]] = ()) -> Any:
    """El mismo caso **sin proyecto** de ``advance_case``, en la esquina de la cantera (``ORIGIN_X`` y ``ORIGIN_Y`` del caso son la esquina local (0, 0) de la rejilla); ``fixed``, los avances
    fijados como ``(frente, periodo, x0, x1, y0, y1)`` en locales."""
    with mock.patch.object(ac, "ORIGIN_X", qfx.BASE[0]), mock.patch.object(ac, "ORIGIN_Y", qfx.BASE[1]):
        return ac.make_multi_case(fronts, grid=grid, fixed=tuple(ac.fixed_rect(*item) for item in fixed))


def positions(calibration: Any) -> list[tuple[str, str, float, float, float, bool]]:
    """Por periodo y frente, la posición, lo alcanzado, el objetivo y si está fijado."""
    return [(item.front, item.period, item.position_m, item.reached, item.target, item.fixed) for item in calibration.results]


class Common:
    """Lo que se comprueba en las dos rejillas (la gruesa de 2 m y la fina de 1 m)."""

    def test_a_complete_plan_gives_the_job_with_everything_the_motor_needs(self) -> None:
        """RF-022-08, 10, 15, 16, 22: preparar un plan completo (dos frentes 50/50, relleno y escombrera, restauración, un contorno fijado) da un ``AdvanceJob`` con el plan (resuelto con su
        tipo), la rejilla del proyecto, la partida, las fases con su «cuenta», el perfil, la final y el arranque de cada frente, las superficies declaradas, la restaurada, el contorno fijado, la
        columna con sus bases y los parámetros de la 011, y los umbrales: lo que necesitan T14 a T25."""
        case: Any = self
        plan = case.store(case.make_plan(fronts=2))
        prepared = case.prepare(plan, contours="gis_fea_av_contornos")
        job = prepared.job
        case.assertEqual(job.plan, plan)
        case.assertTrue(job.grid.same_geometry(case.grid))
        case.assertEqual(job.start.shape, case.grid.shape)
        case.assertEqual(float(job.start[0, 0]), ac.GROUND)
        case.assertEqual([(item.name, item.counts) for item in job.phases], [("A", True), ("B", True), ("C", False)])
        case.assertTrue(all(isinstance(item, model.PhaseDomain) for item in job.phases))
        case.assertEqual([item.front for item in job.fronts], ["f1", "f2"])
        first = job.front_input("f1")
        case.assertEqual((first.profile.code, first.profile.height_m, first.profile.face_deg, first.profile.berm_m, first.profile.anchor_m),
                         (PROFILE, 9.0, 75.0, 3.5, pdata.FRONT_PROFILE.anchor_m))
        case.assertEqual(float(first.final[0, 0]), ac.FLOOR)
        case.assertEqual(np.round(first.start_xy - np.asarray(qfx.BASE), 6).tolist(), [[10.0, 10.0], [10.0, 110.0]])
        case.assertEqual(np.round(job.front_input("f2").start_xy - np.asarray(qfx.BASE), 6).tolist(), [[110.0, 10.0], [110.0, 110.0]])
        case.assertEqual([item.fill for item in job.fills], ["relleno_a1", "escombrera_a2"])
        case.assertTrue(np.isnan(job.fill_input("relleno_a1").surface[0, 0]))
        case.assertEqual(float(np.nanmax(job.fill_input("escombrera_a2").surface)), 1110.0)
        case.assertEqual(float(job.restored[0, 0]), 1030.0)
        case.assertEqual([(item.front, item.period, len(item.polygons)) for item in job.fixed], [("f1", "a2", 1)])
        case.assertEqual(job.column.codes, tuple(item.code for item in pdata.COLUMN))
        case.assertEqual(sorted(job.bases), [item.code for item in pdata.COLUMN][:-1])
        case.assertEqual(job.thicknesses, {})
        for item in pdata.COLUMN:
            case.assertEqual(job.params[params.density_key(item.code)].value, item.density_t_m3)
            case.assertEqual(job.params[params.swell_key(item.code)].value, item.swell)
        case.assertEqual((job.min_thickness_m, job.presence_m, job.face_tolerance_deg, job.point_scale), (0.0, 0.30, 1.0, None))
        case.assertEqual(prepared.warnings, ())
        case.assertEqual(prepared.crs_epsg, 25830)
        case.assertEqual(prepared.version.code, case.v1.code)
        case.assertEqual(prepared.partition_dataset, "res_phs_av01")
        case.assertEqual(set(prepared.sources), {volumes.START, *(volumes.base_role(code) for code in job.bases)})
        case.assertEqual(prepared.surfaces["restored"], dataset("restaurada"))
        case.assertEqual(prepared.surfaces["fill:escombrera_a2"], dataset("escombrera"))
        case.assertUntouched()

    def test_the_job_calibrates_exactly_like_the_case_without_a_project(self) -> None:
        """RF-022-12, RF-022-10 (CE-022-03): ``calibrate_plan`` (T15) con el trabajo preparado del proyecto da las **mismas posiciones, lo alcanzado y el objetivo** que el mismo caso sin proyecto de
        ``advance_case`` (dos frentes 50/50 en dominios distintos), y con el contorno fijado del A2, también."""
        case: Any = self
        plan = case.store(case.make_plan(fronts=2))
        found = fronts_mod.calibrate_plan(case.prepare(plan).job)
        fronts = (ac.FrontSpec("f1", (ac.rect_phase("A", 10.0, 110.0),), 50.0), ac.FrontSpec("f2", (ac.rect_phase("B", 110.0, 210.0),), 50.0))
        expected = fronts_mod.calibrate_plan(case_job(fronts, case.grid).job)
        case.assertEqual(positions(found), positions(expected))
        case.assertEqual([item.position_m for item in found.results], [item.position_m for item in expected.results])
        fixed = case_job(fronts, case.grid, fixed=(("f1", "a2", 0.0, 50.0, 0.0, 120.0),))
        mine = fronts_mod.calibrate_plan(case.prepare(plan, contours="gis_fea_av_contornos").job)
        case.assertEqual(positions(mine), positions(fronts_mod.calibrate_plan(fixed.job)))
        case.assertTrue(any(item.fixed for item in mine.results))
        case.assertUntouched()

    def test_the_same_inputs_give_the_same_bits(self) -> None:
        """RF-022-12: mismas entradas, mismo resultado bit a bit: dos preparaciones dan las mismas celdas, los mismos hashes de contenido, las mismas claves y los mismos valores."""
        case: Any = self
        plan = case.store(case.make_plan(fronts=2))
        one, two = case.prepare(plan, contours="gis_fea_av_contornos"), case.prepare(plan, contours="gis_fea_av_contornos")
        case.assertEqual(dict(one.sha256), dict(two.sha256))
        case.assertEqual(one.keys, two.keys)
        case.assertEqual(dict(one.seen), dict(two.seen))
        case.assertEqual(one.job.start.tobytes(), two.job.start.tobytes())
        for first, second in zip(one.job.fronts, two.job.fronts, strict=True):
            case.assertEqual(first.final.tobytes(), second.final.tobytes())
            case.assertEqual(first.start_xy.tobytes(), second.start_xy.tobytes())
        for code in one.job.bases:
            case.assertEqual(one.job.bases[code].tobytes(), two.job.bases[code].tobytes())
        case.assertEqual({key: None if value is None else value.value_sha256 for key, value in one.values.items()},
                         {key: None if value is None else value.value_sha256 for key, value in two.values.items()})
        case.assertEqual([(item.name, [ring.tobytes() for part in item.polygons for ring in part.rings]) for item in one.job.phases],
                         [(item.name, [ring.tobytes() for part in item.polygons for ring in part.rings]) for item in two.job.phases])


class PrepareTest(Common, PrepareCase):
    """La rejilla gruesa de 2 m: todo lo que se lee, lo que no cambia y cada rechazo."""

    # --- Lo que se lee ------------------------------------------------------------------------------------------------------------

    def test_the_keys_of_the_operation_leave_the_swell_factors_out(self) -> None:
        """RF-022-25, P-8 (ADR-0034): las claves de los parámetros de que depende la operación (``res.advances``) son las del plan (cada valor), las de cada perfil, los umbrales de la 011 y la
        tolerancia de cara, y las densidades y los porcentajes de la columna, **sin los K** (cambiar un K no rehace los avances: es de ``res.advance_tonnage``); los K sí están en los valores del trabajo
        para la capacidad. Cada valor, con su tipo."""
        plan = self.store(self.make_plan(fronts=2))
        prepared = self.prepare(plan)
        for key in (params.plan_key(plan.code, "production_t"), params.period_key(plan.code, "a1", "years"), params.front_key(plan.code, "f2", "azimuth_deg"),
                    params.share_key(plan.code, "f1", "a4"), "des.bench.p.height_m", "des.bench.p.anchor_m", params.MIN_THICKNESS, params.ANTHROPIC_PRESENCE, advance_store.FACE_TOLERANCE,
                    params.density_key("u1"), params.density_key("u8")):
            self.assertIn(key, prepared.keys)
        self.assertFalse([key for key in prepared.keys if key.endswith(".swell")])
        self.assertIn(params.swell_key("u1"), prepared.job.params)
        found = prepared.values[params.plan_key(plan.code, "production_t")]
        self.assertEqual((found.value, found.kind, found.unit, found.scope), (PRODUCTION_T, "HIPÓTESIS", "t/yr", "version"))
        density = prepared.values[params.density_key("u1")]
        self.assertEqual((density.value, density.scope), (2.2, "project"))
        self.assertIsNone(prepared.values[params.plan_key(plan.code, "days_per_year")])
        self.assertEqual(len(prepared.keys), len(set(prepared.keys)))
        self.assertUntouched()

    def test_a_front_by_distance_takes_its_start_point(self) -> None:
        """RF-022-10: un frente **por distancia** parte de un punto del proyecto (el borde oeste del dominio) y el trabajo lleva ese punto."""
        plan = self.make_plan(fronts=1)
        front = dataclasses.replace(plan.front("f1"), mode="distance", azimuth_deg=None, start="gis_fea_av_punto")
        by_distance = self.store(self.derived(plan, "Por distancia", fronts=(front,)))
        prepared = self.prepare(by_distance)
        self.assertEqual(np.round(prepared.job.front_input("f1").start_xy - np.asarray(qfx.BASE), 6).tolist(), [[10.0, 60.0]])

    def test_the_marks_a_multipart_contour_and_the_fields_the_person_chose(self) -> None:
        """RF-022-14: un contorno fijado de **varias partes** (una entidad con dos polígonos) es un solo ``FixedAdvance`` con las dos partes; el frente y el periodo se nombran por su código o su
        nombre; los demás campos de la capa no importan; varias entidades del mismo frente y periodo se suman."""
        plan = self.store(self.make_plan(fronts=2))
        entities = (multipart_rect_entity((0.0, 0.0, 25.0, 120.0), (25.0, 0.0, 50.0, 120.0)), rect_entity(100.0, 0.0, 150.0, 120.0), rect_entity(150.0, 0.0, 200.0, 120.0))
        rows = (("f1", "A2", "dos partes"), ("F2", "a3", "una"), ("f2", "A3", "otra del mismo avance"))
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_contornos_2", "polygon", entities, CONTOUR_COLUMNS, rows))
        type(self).snapshot()
        found = self.prepare(plan, contours="gis_fea_av_contornos_2").job.fixed
        self.assertEqual([(item.front, item.period, len(item.polygons)) for item in found], [("f1", "a2", 2), ("f2", "a3", 2)])

    # --- Los hashes ---------------------------------------------------------------------------------------------------------------

    def test_the_content_hashes_change_with_the_geometry_and_not_with_other_fields(self) -> None:
        """RF-022-25, plan 022 §5.2.1: los hashes de contenido de las entradas cambian con la **geometría** (otra final, otro arranque, otro contorno) y **no** con un campo ajeno ni con el orden de
        las entidades; los de lo demás no cambian."""
        plan = self.store(self.make_plan(fronts=2))
        base = self.prepare(plan, contours="gis_fea_av_contornos")
        sha = dict(base.sha256)
        self.assertEqual(set(sha), {"plan", "phases", "contours", "materials", "surface:start", "surface:restored", "surface:final:f1", "surface:final:f2", "surface:fill:relleno_a1",
                                    "surface:fill:escombrera_a2", "start:f1", "start:f2", *(f"surface:{volumes.base_role(item.code)}" for item in pdata.COLUMN[:-1])})
        self.assertEqual(sha["surface:final:f1"], sha["surface:final:f2"], "la misma superficie, el mismo hash")
        self.assertNotEqual(sha["surface:start"], sha["surface:final:f1"])
        # otro campo y otro orden: lo mismo
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_arranques_b", "line", (line_entity((110.0, 10.0), (110.0, 110.0)), line_entity((10.0, 10.0), (10.0, 110.0))),
                                                         FRONT_COLUMNS, (("F2", "otro texto"), ("f1", "otro texto"))))
        type(self).snapshot()
        other = self.store(self.derived(plan, "Otra capa", fronts=tuple(dataclasses.replace(item, start="gis_fea_av_arranques_b") for item in plan.fronts)))
        again = dict(self.prepare(other, contours="gis_fea_av_contornos").sha256)
        self.assertEqual((again["start:f1"], again["start:f2"]), (sha["start:f1"], sha["start:f2"]))
        for key in ("phases", "contours", "materials", "surface:start", "surface:restored", "surface:final:f1"):
            self.assertEqual(again[key], sha[key], key)
        self.assertNotEqual(again["plan"], sha["plan"], "otro plan (otro código)")
        # otra geometría: cambia
        fills = self.store(self.make_plan(fronts=2, fills=False))
        self.assertNotEqual(dict(self.prepare(fills, contours="gis_fea_av_contornos").sha256)["plan"], sha["plan"])
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_contornos_b", "polygon", (rect_entity(0.0, 0.0, 52.0, 120.0),), CONTOUR_COLUMNS, (("F1", "a2", "corregido a mano"),)))
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_arranques_c", "line", (line_entity((12.0, 10.0), (12.0, 110.0)), line_entity((110.0, 10.0), (110.0, 110.0))),
                                                         FRONT_COLUMNS, (("f1", "x"), ("F2", "y"))))
        fx.write_grids(self.project, [("final_b", self.raster(np.full(self.grid.shape, 1021.0)))], message="Otra final")
        type(self).snapshot()
        moved = self.store(self.derived(plan, "Geometrías", fronts=tuple(dataclasses.replace(item, final=dataset("final_b"), start="gis_fea_av_arranques_c") for item in plan.fronts)))
        found = dict(self.prepare(moved, contours="gis_fea_av_contornos_b").sha256)
        self.assertNotEqual(found["contours"], sha["contours"])
        self.assertNotEqual(found["start:f1"], sha["start:f1"])
        self.assertEqual(found["start:f2"], sha["start:f2"])
        self.assertNotEqual(found["surface:final:f1"], sha["surface:final:f1"])
        self.assertEqual(found["surface:start"], sha["surface:start"])
        self.assertEqual(found["phases"], sha["phases"])

    def test_the_registry_hash_of_every_dataset_that_was_read_is_kept(self) -> None:
        """RF-022-25: ``seen`` guarda el hash que tenía en el registro del proyecto cada dato leído (la partición, las capas de arranque y de contornos, las superficies y la columna): lo que
        compara «Crear» (T31) para saber si cambió entre calcular y crear."""
        plan = self.store(self.make_plan(fronts=2))
        prepared = self.prepare(plan, contours="gis_fea_av_contornos")
        for name in ("res_phs_av01", "gis_fea_av_arranques", "gis_fea_av_contornos", dataset("partida"), dataset("final"), dataset("restaurada"), dataset("relleno"), dataset("escombrera"),
                     dataset("base_u1"), provenance.MATERIALS):
            self.assertIn(name, prepared.seen)
            with self.project.read() as conn:
                found = conn.execute("SELECT content_sha256 FROM gb_dataset WHERE name = ?", (name,)).fetchone()
            self.assertEqual(prepared.seen[name], found[0], name)

    # --- Rechazos del plan -------------------------------------------------------------------------------------------------------

    def test_a_plan_that_is_not_there_is_rejected_naming_it(self) -> None:
        """§8: un plan que el proyecto no tiene se rechaza con su código; nada se escribe."""
        plan = self.make_plan()
        error = self.reject(plan, "res.advance_plan_unknown")
        self.assertIn(plan.code, error.text)

    def test_a_plan_without_periods_or_fronts_is_rejected(self) -> None:
        """RF-022-08: un plan sin frentes (o sin periodos) no se puede calcular: se rechaza diciendo cuántos tiene."""
        plan = self.store(self.make_plan(fronts=0))
        error = self.reject(plan, "res.advance_plan_empty")
        self.assertEqual((error.value, error.values["fronts"]), (4, 0))

    def test_a_production_without_value_is_rejected_naming_its_key(self) -> None:
        """RF-022-08, §8: sin producción (no hay valor por defecto) se rechaza con ``res.advance_param_missing`` cuyo valor es la clave ``res.plan.{p}.production_t`` (el registro) y cuyo texto dice
        **el nombre** («Producción anual del plan, en toneladas», con dónde se escribe), no la clave (T68, UI-08)."""
        plan = self.store(self.make_plan(production_t=None))
        error = self.reject(plan, "res.advance_param_missing")
        self.assertEqual(error.value, params.plan_key(plan.code, "production_t"))
        self.assertNotIn(error.value, error.text)
        self.assertIn("Producción anual del plan, en toneladas", error.text)

    def test_a_period_without_duration_is_rejected_naming_its_key(self) -> None:
        """§8: un periodo «por duración» sin duración se rechaza con su clave ``res.plan.{p}.per.{i}.years``."""
        periods = tuple(model.Period(f"a{number}", f"A{number}", "years", years=None if number == 3 else 1.0) for number in range(1, 5))
        plan = self.store(self.make_plan(periods=periods))
        error = self.reject(plan, "res.advance_param_missing")
        self.assertEqual(error.value, params.period_key(plan.code, "a3", "years"))

    def test_a_production_of_zero_or_a_negative_one_is_rejected_with_its_range(self) -> None:
        """RF-008-03, §8: una producción cero o negativa se rechaza con su clave y su rango (``Plan.validate``, que prepara llama antes de leer nada más); el valor no se puede guardar por las vías
        normales (el rango lo comprueba el almacén de parámetros), así que se lee con el plan que daría un valor fuera de rango."""
        plan = self.store(self.make_plan())
        for value in (0.0, -5.0):
            bad = model.Plan(plan.code, plan.name, **{name: getattr(plan, name) for name in ("start_date", "restore_lag_m", "restore_angle_deg", "periods", "fronts", "fills")}, production_t=value)
            with self.subTest(value=value), mock.patch.object(advance_store, "read_plan", return_value=bad), self.assertRaises(core_params.ParamError) as caught:
                self.prepare(plan)
            self.assertIn(params.plan_key(plan.code, "production_t"), str(caught.exception))
        self.assertUntouched()

    def test_shares_that_do_not_add_up_to_100_are_rejected_naming_the_period_and_the_sum(self) -> None:
        """RF-022-10, §8: unos repartos que no suman 100 % con dos decimales se rechazan nombrando el periodo y la suma (se cambia un reparto como lo haría la persona en Parámetros)."""
        plan = self.store(self.make_plan(fronts=2))
        self.change_parameter(params.share_key(plan.code, "f2", "a3"), 40.0)
        error = self.reject(plan, "res.advance_share_sum")
        self.assertEqual((error.value, error.values["period"]), (90.0, "A3"))
        self.assertIn("«A3»", error.text)
        self.assertIn("90", error.text)

    def test_overlapping_domains_are_rejected_naming_the_fronts_and_the_phase(self) -> None:
        """RF-022-10, §8: dos frentes con una fase en común se rechazan nombrando los dos frentes y la fase (se cambia el dominio de un frente en la tabla, como lo haría quien edite fuera)."""
        plan = self.store(self.make_plan(fronts=2))
        with self.project.write_transaction() as conn:
            conn.execute("UPDATE res_plan_front SET domain = ? WHERE plan = ? AND code = 'f2'", ('["A", "B"]', plan.code))
        type(self).snapshot()
        error = self.reject(plan, "res.advance_domains_overlap")
        self.assertEqual(error.value, "A")
        for needed in ("«F1»", "«F2»", "«A»"):
            self.assertIn(needed, error.text)

    def test_a_front_that_takes_a_phase_the_partition_does_not_have_is_rejected(self) -> None:
        """RF-022-10, UI-08: un frente cuyo dominio nombra una fase que la partición no tiene se rechaza con el frente, la fase y la partición, **por su nombre y no por su código** (T57; nunca un error del programa)."""
        plan = self.store(self.make_plan(fronts=2))
        with self.project.write_transaction() as conn:
            conn.execute("UPDATE res_plan_front SET domain = ? WHERE plan = ? AND code = 'f2'", ('["B", "Z"]', plan.code))
        type(self).snapshot()
        error = self.reject(plan, "res.advance_phase_unknown")
        self.assertEqual(error.value, "Z")
        self.assertIn("«F2»", error.text)
        self.assertIn("«Partición 1»", error.text, "la partición sin nombre propio, con su rótulo genérico")
        self.assertNotIn(PARTITION, error.text, "nunca su código")

    def test_a_partition_the_version_does_not_have_is_rejected(self) -> None:
        """RF-022-10, UI-08: una partición que la versión no tiene (otro código, u otra versión) se rechaza con su rótulo («Partición 99», no su código) y la versión."""
        plan = self.store(self.make_plan())
        error = self.reject(plan, "res.advance_partition_missing", partition="av99")
        self.assertEqual(error.value, "Partición 99")
        self.assertNotIn("av99", error.text)
        self.assertIn(self.v1.code, error.text)

    def test_a_front_with_a_missing_value_is_rejected_naming_its_key(self) -> None:
        """RF-022-10: sin superficie final, sin perfil, sin capa de arranque o sin azimut (por azimut) se rechaza con la clave de lo que falta."""
        for field in ("final", "profile", "start", "azimuth_deg"):
            plan = self.store(self.make_plan(fronts=1))
            self.change_front(plan, "f1", **{field: None})
            error = self.reject(plan, "res.advance_param_missing")
            self.assertEqual(error.value, params.front_key(plan.code, "f1", field), field)

    def change_front(self, plan: Any, code: str, **changes: Any) -> None:
        """Vacía un valor de un frente guardado (con la fila de su versión, como lo haría la persona en Parámetros)."""
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            for field, value in changes.items():
                core_params.ParameterStore(self.project).change(conn, params.front_key(plan.code, code, field), value=value, reason="Se vacía un valor del frente", version=self.v1.code)
        type(self).snapshot()

    # --- Rechazos de las superficies ---------------------------------------------------------------------------------------------

    def test_a_tin_is_rejected_naming_it(self) -> None:
        """RF-011-03, §8: una superficie en TIN se rechaza nombrándola (con la orden que la lleva a rejilla); una de otra versión y una que no existe, también, sin supuestos."""
        fx.write_grids(self.project, [("para_tin", self.raster(np.full(self.grid.shape, 1022.0)))], message="Un TIN de prueba")
        type(self).snapshot()
        tin = dataset("para_tin")
        plan = self.store(self.make_plan(fronts=1))
        in_final = self.store(self.derived(plan, "Final en TIN", fronts=(dataclasses.replace(plan.front("f1"), final=tin),)))
        # el almacén no deja renombrar un dato: ``surface_source`` (T11) lo trata como un TIN con este patrón, que es lo que se prueba aquí (que preparar propaga el rechazo)
        with mock.patch.object(surfaces, "_is_tin", lambda record: record.name == tin):
            for role, changes in (("start", {"start": tin}), ("restored", {"restored": tin})):
                with self.subTest(role=role):
                    error = self.reject(plan, "res.surface_is_tin", **changes)
                    self.assertEqual(error.value, tin)
            self.assertEqual(self.reject(in_final, "res.surface_is_tin").value, tin)
        with self.assertRaises(gis_messages.GisError) as caught:
            self.prepare(plan, start="gis_dtm_no_existe")
        self.assertEqual((caught.exception.code, caught.exception.value), ("gis.dataset_unknown", "gis_dtm_no_existe"))
        self.assertUntouched()

    def test_a_surface_with_another_datum_or_grid_is_rejected_naming_both(self) -> None:
        """RF-011-03, principio 6, §8: una superficie con **otro datum vertical** o de **otra rejilla** (la final, la restaurada o la escombrera) se rechaza nombrando las dos superficies y la
        diferencia; nunca se supone el datum ni se remuestrea. Por cabeceras, antes de leer ninguna celda."""
        other_vertical = next(item for item in fx.CATALOG.verticals() if item.epsg != qfx.VERTICAL.epsg)
        for label, grid, vertical, field in (("otro_datum", self.grid, other_vertical, "vertical"),
                                             ("otra_rejilla", gis.Grid(self.grid.west + self.grid.dx, self.grid.north, self.grid.dx, self.grid.dy, self.grid.ncols, self.grid.nrows),
                                              qfx.VERTICAL, "west")):
            fx.write_grids(self.project, [(label, self.raster(np.full(self.grid.shape, 1023.0)))], message="Una superficie ajena")
            with self.project.read() as conn:
                locator = conn.execute("SELECT locator FROM gb_dataset WHERE name = ?", (dataset(label),)).fetchone()[0]
            gis_writer.write_geotiff(gis.Raster(grid, np.full(grid.shape, 1023.0), qfx.CRS, vertical), Path(self.root, *locator.split("/")), profile="project")
            type(self).snapshot()
            plan = self.store(self.make_plan(fronts=1))
            for where, changes in (("restored", {"restored": dataset(label)}),):
                with self.subTest(surface=label, where=where):
                    error = self.reject(plan, "res.surfaces_mismatch", **changes)
                    self.assertEqual(error.field, field)
                    self.assertIn(dataset(label), error.text)
                    self.assertIn(dataset("partida"), error.text)
            in_fill = self.store(self.derived(plan, "Escombrera ajena", fills=(model.Fill("escombrera_a1", "Escombrera", "dump", "a1", dataset(label)),)))
            with self.subTest(surface=label, where="fill"):
                error = self.reject(in_fill, "res.surfaces_mismatch")
                self.assertIn(dataset(label), error.text)

    # --- Rechazos de la restauración, los perfiles y las capas ------------------------------------------------------------------

    def test_without_a_restored_surface_it_is_a_warning_and_not_a_rejection(self) -> None:
        """RF-022-16, §8: sin superficie restaurada **no es un rechazo**: el trabajo no lleva restauración y sale el aviso ``res.advance_no_restored``; no hace falta ni el retraso ni el ángulo."""
        plan = self.store(self.make_plan(restored=False))
        prepared = self.prepare(plan, restored=None)
        self.assertIsNone(prepared.job.restored)
        self.assertEqual([item.code for item in prepared.warnings], ["res.advance_no_restored"])
        self.assertIn(plan.code, prepared.warnings[0].text())
        self.assertEqual(prepared.warnings[0].severity, "warning")
        self.assertNotIn("restored", prepared.surfaces)
        self.assertUntouched()

    def test_a_restoration_without_lag_or_angle_is_rejected_naming_the_key(self) -> None:
        """RF-022-16, D-7, §8: pedir la restauración (con superficie) sin retraso o sin ángulo de transición se rechaza con su clave: no hay valor por defecto."""
        for field in ("restore_lag_m", "restore_angle_deg"):
            plan = self.store(self.make_plan(**{field: None}))
            error = self.reject(plan, "res.advance_param_missing")
            self.assertEqual(error.value, params.plan_key(plan.code, field), field)

    def test_every_missing_value_is_named_once_in_one_rejection(self) -> None:
        """RF-022-08, RF-022-16, D-7, UI-08, UI-09 (T68, hallazgo E-2): un plan sin producción, sin retraso ni ángulo de la restauración y con un frente cuyo perfil no tiene valores no se rechaza **un
        valor por intento**: ``res.advance_param_missing`` dice **todos a la vez**, con su nombre (el del panel del plan; el perfil, por su código si no tiene otro) y dónde se escriben, sin una clave;
        sin superficie restaurada, el retraso y el ángulo no se piden; y la preparación no escribe nada."""
        plan = self.store(self.make_plan(production_t=None, restore_lag_m=None, restore_angle_deg=None))
        self.change_front(plan, "f1", profile="sin_perfil")
        error = self.reject(plan, "res.advance_param_missing")
        for needed in ("Producción anual del plan, en toneladas", "Retraso de la restauración progresiva", "Ángulo de transición de la restauración", "Altura de banco («sin_perfil»)",
                       "Planificación ▸ Plan de avances… ▸ Producción y restauración ▸ Restauración…", "Diseño ▸ Perfiles de banco…"):
            self.assertIn(needed, error.text)
        for key in ("res.plan", "restore_lag_m", "des.bench"):
            self.assertNotIn(key, error.text)
        self.assertEqual(error.text.count("Retraso de la restauración progresiva"), 1)
        without = self.reject(plan, "res.advance_param_missing", restored=None)
        self.assertNotIn("restauración progresiva", without.text)
        self.assertIn("Producción anual del plan, en toneladas", without.text)

    def test_profiles_with_another_height_or_anchor_between_fronts_are_rejected(self) -> None:
        """RF-022-22 (T22): dos frentes con perfiles de **otra altura** o de un ancla que no difiere en un número entero de bancos se rechazan con su propio mensaje (no el error del programa de
        las rodajas), nombrando los dos frentes y los valores; con la misma altura y un ancla a un banco de distancia, valen."""
        parameters = core_params.ParameterStore(self.project)
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            for code, values in (("q_alto", {"height_m": 11.0, "face_deg": 75.0, "berm_m": 3.5, "anchor_m": 1004.0}), ("q_ancla", {**PROFILE_VALUES, "anchor_m": 1004.0 + 5.0}),
                                 ("q_banco", {**PROFILE_VALUES, "anchor_m": 1004.0 + 18.0})):
                for value, number in values.items():
                    parameters.create(conn, f"des.bench.{code}.{value}", number, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason="Prueba de los perfiles", version=self.v1.code)
        type(self).snapshot()
        for code, rejected in (("q_alto", True), ("q_ancla", True), ("q_banco", False)):
            base = self.make_plan(fronts=2)
            plan = self.store(self.derived(base, "Perfiles", fronts=(base.front("f1"), dataclasses.replace(base.front("f2"), profile=code))))
            if rejected:
                error = self.reject(plan, "res.advance_profile_mismatch")
                for needed in ("«F1»", "«F2»", "9.0 m"):
                    self.assertIn(needed, error.text, code)
            else:
                self.assertEqual({item.profile.code for item in self.prepare(plan).job.fronts}, {PROFILE, code})

    def test_a_profile_without_values_is_rejected_naming_the_key(self) -> None:
        """RF-022-10, RF-013-18: un frente con un perfil que no tiene altura (o cuyo nombre no es un código de perfil) se rechaza con la clave ``des.bench.{p}.height_m``."""
        for profile in ("sin_perfil", "Banco 12-72"):
            plan = self.store(self.make_plan())
            self.change_front(plan, "f1", profile=profile)
            error = self.reject(plan, "res.advance_param_missing")
            self.assertEqual(error.value, f"des.bench.{profile}.height_m", profile)

    def test_the_start_of_a_front_is_one_point_or_one_line(self) -> None:
        """RF-022-10, §8: el arranque es **un solo punto o una sola línea**: una entidad de varias partes, varias entidades elegidas, una capa de polígonos o una sin entidad del frente se
        rechazan (``res.advance_start_invalid`` / ``res.advance_start_missing``) nombrando el frente y la capa; una capa de dos frentes sin el campo que los nombra, también."""
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_multi", "line", (((local([(10.0, 10.0), (10.0, 50.0)]),), (local([(10.0, 70.0), (10.0, 110.0)]),)),),
                                                         FRONT_COLUMNS, (("F1", "dos tramos"),)))
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_poligono", "polygon", (rect_entity(10.0, 10.0, 20.0, 110.0),), FRONT_COLUMNS, (("F1", "un polígono"),)))
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_dos", "line", (line_entity((10.0, 10.0), (10.0, 110.0)), line_entity((10.0, 10.0), (10.0, 60.0))), FRONT_COLUMNS,
                                                         (("F1", "una"), ("f1", "otra"))))
        type(self).snapshot()
        cases = (("gis_fea_av_multi", "de 2 partes"), ("gis_fea_av_poligono", "de tipo polygon"), ("gis_fea_av_dos", "2 entidades"))
        for layer, shown in cases:
            base = self.make_plan()
            plan = self.store(self.derived(base, "Arranque", fronts=(dataclasses.replace(base.front("f1"), start=layer),)))
            with self.subTest(layer=layer):
                error = self.reject(plan, "res.advance_start_invalid", start_field="frente" if layer == "gis_fea_av_dos" else None)
                self.assertEqual(error.value, shown)
                self.assertIn(layer, error.text)
                self.assertIn("«F1»", error.text)
        plan = self.store(self.make_plan(fronts=2))
        error = self.reject(plan, "res.advance_start_invalid", start_field=None)
        self.assertEqual(error.value, "2 entidades")

    def test_a_front_with_no_feature_in_its_start_layer_is_rejected(self) -> None:
        """RF-022-10: si la capa de arranque tiene el campo pero ninguna entidad nombra al frente (por su código o su nombre), se rechaza con ``res.advance_start_missing`` nombrando el frente."""
        plan = self.store(self.make_plan(fronts=2))
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_solo_f1", "line", (line_entity((10.0, 10.0), (10.0, 110.0)),), FRONT_COLUMNS, (("F1", "solo el primero"),)))
        type(self).snapshot()
        self.change_front(plan, "f2", start="gis_fea_av_solo_f1")
        error = self.reject(plan, "res.advance_start_value")
        self.assertIn("«F2»", error.text)

    def test_a_front_whose_code_the_start_layer_does_not_have_says_the_value_the_field_must_have(self) -> None:
        """RF-022-10, UI-08, UI-09, UI-13 (T68, hallazgo E-3): con un frente recién creado («Frente 1», de código ``frente_1``) y una capa de arranque cuyo campo «frente» vale «f1» y «f2», el
        rechazo no manda a «elegir un elemento» (no hay dónde): dice **el valor que debe tener el campo** en esa capa (el código del frente, o su nombre), los valores que la capa tiene y qué hacer
        (escribirlo en la capa o ponerle al frente el nombre que la capa ya tiene), con el nombre de la capa sin su prefijo y **sin claves**; y el nombre del frente también casa (el comportamiento
        aprobado: «su código o su nombre»)."""
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_arranques_ff", "line", (line_entity((10.0, 10.0), (10.0, 110.0)), line_entity((110.0, 10.0), (110.0, 110.0))),
                                                          FRONT_COLUMNS, (("f1", "oeste de A"), ("f2", "oeste de B"))))
        type(self).snapshot()
        plan = self.store(self.make_plan(fronts=2))
        base = plan.front("f1")
        named = dataclasses.replace(base, code="frente_1", name="Frente 1", start="gis_fea_av_arranques_ff", shares=base.shares)
        other = dataclasses.replace(plan.front("f2"), start="gis_fea_av_arranques_ff")
        plan = self.store(self.derived(plan, "Frente nuevo", fronts=(named, other)))
        error = self.reject(plan, "res.advance_start_value")
        for needed in ("«av_arranques_ff»", "«frente»", "«frente_1»", "«Frente 1»", "«f1», «f2»", "Planificación ▸ Plan de avances… ▸ Frentes ▸ Editar…"):
            self.assertIn(needed, error.text)
        for key in ("gis_fea_", "res.plan", "arranque ("):
            self.assertNotIn(key, error.text)
        renamed = self.store(self.derived(plan, "Frente con el nombre de la capa", fronts=(dataclasses.replace(named, name="f1"), other)))
        self.assertEqual(self.prepare(renamed).job.fronts[0].front, "frente_1", "con el nombre «f1» la capa lo encuentra: el código no cambia")

    def test_a_missing_field_of_the_start_layer_is_rejected_naming_it(self) -> None:
        """RF-022-10: un campo que la capa de arranque no tiene se rechaza nombrando la capa y el campo."""
        plan = self.store(self.make_plan(fronts=2))
        error = self.reject(plan, "res.phase_field_missing", start_field="no_existe")
        self.assertEqual(error.value, "no_existe")
        self.assertIn("gis_fea_av_arranques", error.text)

    def test_a_start_outside_the_domain_is_rejected_for_a_front_by_distance(self) -> None:
        """RF-022-10, §8 (T15 lo echó en falta): un frente **por distancia** con el arranque fuera de su dominio se rechaza con ``res.advance_start_outside`` nombrando el frente, la capa y las
        fases; por azimut, un arranque fuera del dominio vale (es la referencia de la coordenada del frente)."""
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_fuera", "point", (point_entity(150.0, 60.0),), FRONT_COLUMNS, (("F1", "dentro de B, no de A"),)))
        type(self).snapshot()
        base = self.make_plan()
        by_distance = self.store(self.derived(base, "Por distancia", fronts=(dataclasses.replace(base.front("f1"), mode="distance", azimuth_deg=None, start="gis_fea_av_fuera"),)))
        error = self.reject(by_distance, "res.advance_start_outside")
        self.assertEqual(error.value, "A")
        for needed in ("«F1»", "gis_fea_av_fuera"):
            self.assertIn(needed, error.text)
        by_azimuth = self.store(self.derived(base, "Por azimut", fronts=(dataclasses.replace(base.front("f1"), start="gis_fea_av_fuera"),)))
        self.assertEqual(self.prepare(by_azimuth).job.front_input("f1").start_xy.shape, (1, 2))

    def test_a_layer_in_another_crs_is_rejected_naming_it(self) -> None:
        """Principio 6, §8: una capa de arranque o de contornos cuyo CRS no es el del proyecto se rechaza **nombrándola**, con los dos CRS."""
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_ajena", "line", (line_entity((10.0, 10.0), (10.0, 110.0)),), FRONT_COLUMNS, (("F1", "ajena"),)), declared_epsg=25829)
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_contornos_ajenos", "polygon", (rect_entity(0.0, 0.0, 50.0, 120.0),), CONTOUR_COLUMNS, (("F1", "a2", "ajena"),)), declared_epsg=4326)
        type(self).snapshot()
        base = self.make_plan()
        plan = self.store(self.derived(base, "Arranque ajeno", fronts=(dataclasses.replace(base.front("f1"), start="gis_fea_av_ajena"),)))
        error = self.reject(plan, "res.advance_crs_mismatch")
        self.assertIn("gis_fea_av_ajena", error.text)
        self.assertIn("25829", error.text)
        own = self.store(self.make_plan())
        error = self.reject(own, "res.advance_crs_mismatch", contours="gis_fea_av_contornos_ajenos")
        self.assertIn("gis_fea_av_contornos_ajenos", error.text)
        self.assertIn("4326", error.text)

    def test_a_contour_that_names_what_the_plan_does_not_have_is_rejected(self) -> None:
        """RF-022-14: un contorno que nombra un frente o un periodo que el plan no tiene, una capa que no es de polígonos o a la que le falta un campo se rechazan nombrando la capa, la entidad, el
        campo y el valor."""
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_c_frente", "polygon", (rect_entity(0.0, 0.0, 50.0, 120.0),), CONTOUR_COLUMNS, (("Z9", "a2", ""),)))
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_c_periodo", "polygon", (rect_entity(0.0, 0.0, 50.0, 120.0),), CONTOUR_COLUMNS, (("f1", "a9", ""),)))
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_c_lineas", "line", (line_entity((0.0, 0.0), (50.0, 0.0)),), CONTOUR_COLUMNS, (("f1", "a2", ""),)))
        pp.write_layer(self.project, self.clock, pp.Layer("gis_fea_av_c_sin_campo", "polygon", (rect_entity(0.0, 0.0, 50.0, 120.0),), (("frente", "TEXT"),), (("f1",),)))
        type(self).snapshot()
        plan = self.store(self.make_plan())
        for layer, field, value in (("gis_fea_av_c_frente", "frente", "Z9"), ("gis_fea_av_c_periodo", "periodo", "a9"), ("gis_fea_av_c_lineas", "geometría", "line")):
            with self.subTest(layer=layer):
                error = self.reject(plan, "res.advance_contour_invalid", contours=layer)
                self.assertEqual((error.field, error.value), (field, value))
                self.assertIn(layer, error.text)
        error = self.reject(plan, "res.phase_field_missing", contours="gis_fea_av_c_sin_campo")
        self.assertEqual(error.value, "periodo")

    # --- Rechazos del proyecto y de la versión ---------------------------------------------------------------------------------

    def test_a_read_only_project_or_a_version_that_cannot_be_edited_is_rejected(self) -> None:
        """§8, RF-009-21: preparar —el paso previo de crear— se rechaza con el proyecto en solo lectura (``core.read_only``, el mismo rechazo de abrir la operación) o con una versión que ya
        no se edita (``core.version_not_editable``); sin versión, ``core.version_required``. Nada se escribe."""
        plan = self.store(self.make_plan())
        with mock.patch.object(session_mod.Project, "writable", new_callable=mock.PropertyMock, return_value=False):
            with self.assertRaises(provenance_messages.ProvenanceError) as caught:
                self.prepare(plan)
            self.assertEqual(caught.exception.code, "core.read_only")
        with self.project.write_transaction() as conn:
            version, _revision = versions_store.create_version(conn, self.project, feature="descarte_av", title="Descarte", reason="Prueba del descarte")
            versions_store.set_status(conn, self.project, version.uid, "DESCARTADO", reason="No sirve")
        type(self).snapshot()
        with self.assertRaises(versions_model.VersionError) as caught:
            self.prepare(plan, version=version)
        self.assertEqual(caught.exception.code, "core.version_not_editable")
        with self.assertRaises(versions_model.VersionError) as caught:
            advance_store.prepare_advances(self.project, self.request(plan), version=None)
        self.assertEqual(caught.exception.code, "core.version_required")
        self.assertUntouched()

    # --- Lo que da el cálculo, con el trabajo preparado ------------------------------------------------------------------------

    def test_a_rest_period_with_a_negative_target_is_rejected_by_the_calibration_of_the_job(self) -> None:
        """RF-022-08, §8: «el resto» con un objetivo menor que cero (los periodos anteriores ya pasan de lo alcanzable) y un frente que agota su dominio se rechazan con el trabajo que prepara
        esta tarea (``res.advance_rest_negative``, ``res.advance_domain_exhausted``): dependen de lo alcanzable de los frentes y lo mide el cálculo, no la preparación."""
        periods = (model.Period("a1", "A1", "target", target_t=9.0e9), model.Period("a2", "A2", "rest"))
        plan = self.store(self.make_plan(periods=periods, fills=False))
        job = self.prepare(plan).job
        with self.assertRaises(messages.ResError) as caught:
            fronts_mod.calibrate_plan(job)
        self.assertEqual(caught.exception.code, "res.advance_rest_negative")
        big = self.store(self.make_plan(production_t=5.0e8, fills=False))
        with self.assertRaises(messages.ResError) as caught:
            fronts_mod.calibrate_plan(self.prepare(big).job)
        self.assertEqual(caught.exception.code, "res.advance_domain_exhausted")


class FineGridTest(Common, PrepareCase):
    """La rejilla fina de 1 m (400 × 400 celdas): el mismo trabajo, las mismas posiciones, los mismos bits."""

    STEP_M = qfx.STEP_M


class NoColumnTest(PrepareCase):
    """Un proyecto sin columna de materiales: en toneladas se pide; en m³ se puede calibrar."""

    WITH_COLUMN = False

    def test_tonnes_without_a_column_are_rejected_and_cubic_metres_are_not(self) -> None:
        """RF-022-13, §8: sin columna de materiales y con la magnitud ``t`` se rechaza (``res.advance_column_missing``: se pide); con ``m3`` se prepara (sin columna ni densidades) y se calibra."""
        plan = self.store(self.make_plan(fills=False))
        error = self.reject(plan, "res.advance_column_missing")
        self.assertEqual(error.value, "t")
        cubic = self.store(self.make_plan(fills=False, production_t=None, production_m3=50000.0, magnitude="m3"))
        prepared = self.prepare(cubic)
        self.assertIsNone(prepared.job.column)
        self.assertEqual(prepared.job.bases, {})
        self.assertEqual(prepared.job.plan.effective_magnitude, "m3")
        self.assertEqual(len(fronts_mod.calibrate_plan(prepared.job).results), 4)
        self.assertUntouched()


class NoDensityTest(PrepareCase):
    """Una unidad útil sin densidad (u3)."""

    SKIP_DENSITY = ("u3",)

    def test_a_useful_unit_without_density_is_rejected_in_tonnes_and_not_in_cubic_metres(self) -> None:
        """RF-022-13, §8: con la magnitud ``t``, una unidad útil sin densidad se rechaza (``res.advance_density_missing``, con la clave de su densidad); con ``m3``, se calibra."""
        plan = self.store(self.make_plan(fills=False))
        error = self.reject(plan, "res.advance_density_missing")
        self.assertEqual(error.field, params.density_key("u3"))
        self.assertIn("U3", error.text)
        cubic = self.store(self.make_plan(fills=False, production_t=None, production_m3=50000.0, magnitude="m3"))
        self.assertEqual(self.prepare(cubic).job.plan.effective_magnitude, "m3")


class LooseUnitTest(PrepareCase):
    """Una unidad útil «suelta» (u1)."""

    LOOSE_FIRST = True

    def test_a_loose_useful_unit_is_rejected_naming_it(self) -> None:
        """P-8, H-12, §8: una unidad útil «suelta» (no in situ) se rechaza al preparar (``res.advance_loose_useful``): un frente excava material in situ."""
        plan = self.store(self.make_plan(fills=False))
        error = self.reject(plan, "res.advance_loose_useful")
        self.assertEqual(error.value, "U1")
        self.assertIn("«U1»", error.text)


if __name__ == "__main__":
    unittest.main()
