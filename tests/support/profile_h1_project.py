# SPDX-License-Identifier: GPL-3.0-or-later
"""El proyecto sintético del recorrido en pantalla del hito H1 de los perfiles (spec 028, T13; HU-028-1 y 2; RF-028-01; plan 028 §7.1).

:func:`build` deja en una carpeta un proyecto **completo y cerrado**, listo para abrirlo en Blender con el perfil de desarrollo: el de la
cantera de la 018 (``tests.support.pit_data``: la ventana de 400 × 400 m con celdas de 2 m en EPSG:25830 + EPSG:5782, de
(699 700; 4 399 700) a (700 100; 4 400 100), V01 y V02 con sus restricciones y sus máscaras) con:

- **el terreno**: ``gis_dtm_corta_llano``, llano a 198 m (y los otros dos de la 018, inclinado y a 100 m, que no se usan);
- **la corta** de la 018 en V01 (``des.pit``, «Corta del perfil»): el fondo circular de 50 m a 158 m (capa ``gis_fea_h1_fondo``) con
  ``BANCO_EXPLOTACION`` (8 m, 65°, 7 m; ancla 158 m), cinco bancos ascendentes hasta el terreno; su superficie es el dato
  ``des_psf_corta_del_perfil`` de V01;
- **dos avances** de la 022 en V01 (plan «Avance hacia la corta», ``res.advances`` y ``res.advance_tonnage``): un frente que arranca en el
  borde oeste de la fase «Corta» (capa ``gis_fea_h1_fases``, de x local 90 a 310 m y de y 90 a 310 m) y avanza hacia el este (azimut 90°)
  hacia la superficie de la corta como final, con el mismo perfil de banco, en dos periodos de un año (A1 y A2) a 300 000 t/año; sus MDT
  son ``res_mdt_<plan>_a1`` y ``_a2``;
- **la capa de ejes** ``gis_fea_h1_ejes`` (campo ``nombre``): el «Eje en L» (150 m al este y 120 m al norte) para la serie cada 50 m y la
  «Traza a −81°» (300 m a −81° del este por el oeste de la corta).

Todo inventado (valores de prueba, ninguno del producto ni de un expediente). Se construye **sin Blender**, con el Python de Blender y
las ayudas de las pruebas (las operaciones de capas y de rejillas son las de prueba de la 018 y la 022, como en sus recorridos)::

    python -B -c "from tests.support.profile_h1_project import build; build(r'<carpeta>')"

desde la raíz del código, con ``PYTHONPATH`` en ``.deps\\site``. :func:`build` crea ``<carpeta>/proyectos/<nombre>.gbproj`` (la carpeta no
debe tener ya ese proyecto) y devuelve su ruta; tarda unos segundos. Al abrirlo, la versión activa ha de ser V01 para ver la corta y los
MDT de los avances.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

import numpy as np

from tests.support import phases_project as pp
from tests.support import pit_data as pd
from tests.support import plan_data as pdata
from tests.support import res_fixtures as fx
from tests.support import stockpile_data as sdata
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered

access = import_geoblender("gis.masks.access")
core_ops = import_geoblender("core.provenance.operations")
core_params = import_geoblender("core.params")
design_params = import_geoblender("design.params")
design_provenance = import_geoblender("design.provenance")
pit_model = import_geoblender("design.pit_model")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
pit_rose = import_geoblender("design.pit_rose")
road_model = import_geoblender("design.road_model")
road_profiles = import_geoblender("design.road_profiles")
design_steps = import_geoblender("design.steps")
advance_run = import_geoblender("reserves.advance_run")
advance_store = import_geoblender("reserves.advance_store")
materials = import_geoblender("reserves.materials")
model = import_geoblender("reserves.plan_model")
params = import_geoblender("reserves.params")
phases_store = import_geoblender("reserves.phases_store")
plan_store = import_geoblender("reserves.plan_store")
res_provenance = import_geoblender("reserves.provenance")
res_store = import_geoblender("reserves.store")
surfaces = import_geoblender("reserves.surfaces")
tonnage_op = import_geoblender("reserves.advance_tonnage_op")
gis = import_geoblender("gis")
read_geotiff = import_geoblender("gis.geotiff.reader").read_geotiff

BY = "Samuel (IMGA)"
REASON = "Proyecto del recorrido del hito H1 de los perfiles (028)"
TERRAIN = pd.dataset_of("corta_llano")
FLOORS = "gis_fea_h1_fondo"
PIT_NAME = "Corta del perfil"
PHASES = "gis_fea_h1_fases"
ENCLOSURE = "gis_fea_h1_recinto"
START_LINE = "gis_fea_h1_arranque"
AXES = "gis_fea_h1_ejes"
PARTITION = "h1"
PLAN_CODE = "h1"
PLAN_NAME = "Avance hacia la corta"
PRODUCTION_T = 300_000.0
PHASE_BOX = (90.0, 90.0, 310.0, 310.0)
"""La fase «Corta» y el recinto (m locales: x0, y0, x1, y1)."""
L_AXIS = ((110.0, 150.0), (260.0, 150.0), (260.0, 270.0))
"""El eje en L de la serie (m locales): 150 m al este y 120 m al norte."""
SKEWED_FROM = (150.0, 350.0)
SKEWED_LENGTH_M = 300.0
SKEWED_DEG = -81.0
PHASE_COLUMNS = (("nombre", "TEXT"), ("orden", "INTEGER"), ("papel", "TEXT"), ("cuenta", "INTEGER"), ("resto", "INTEGER"), ("nota", "DOUBLE"))


@dataclass(frozen=True, slots=True)
class Built:
    """Lo que dejó :func:`build`: la carpeta del proyecto, su nombre, los nombres de sus superficies (terreno, corta y MDT de los
    avances), la capa de ejes, los códigos de V01 y V02 y, en el del H2, las superficies de la cantera de la 014 (final y explotación)."""

    root: Path
    name: str
    terrain: str
    pit: str
    advances: tuple[str, ...]
    axes: str
    versions: tuple[str, str]
    quarry: tuple[str, ...] = ()


def skewed_line() -> np.ndarray:
    """La traza a −81° del este (m locales)."""
    angle = np.radians(SKEWED_DEG)
    start = np.asarray(SKEWED_FROM, dtype=np.float64)
    return np.vstack([start, start + SKEWED_LENGTH_M * np.array([np.cos(angle), np.sin(angle)])])


def _rect(box: tuple[float, float, float, float]) -> np.ndarray:
    x0, y0, x1, y1 = box
    return pp.closed(pp.absolute([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))


class H1ProjectCase(pd.PitProjectCase):
    """El proyecto de :func:`build`, como clase de pruebas: lo de :class:`~tests.support.pit_data.PitProjectCase` y, en ``setUpClass``, la
    corta, los dos avances y la capa de ejes (``cls.pit_surface``, ``cls.advance_surfaces``)."""

    FLOOR_M: ClassVar[float] = pd.FLOOR_Z_M
    """La cota del fondo de la corta y el ancla de su perfil (``BANCO_EXPLOTACION``); el proyecto del H2 (``profile_h2_project``) pone otra."""
    pit_surface: ClassVar[str]
    advance_surfaces: ClassVar[tuple[str, ...]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.register()
        cls.create_pit()
        cls.create_advances()
        lines = (((pp.absolute(L_AXIS),),), ((pp.absolute(skewed_line()),),))
        pp.write_layer(cls.project, cls.clock, pp.Layer(AXES, "line", lines, (("nombre", "TEXT"),), (("Eje en L",), ("Traza a −81°",))))

    @classmethod
    def register(cls) -> None:
        """Lo que registra la extensión habilitada para la corta y los avances (sin funciones de recalcular: aquí no se recalcula)."""
        core_params.register_definitions((*design_params.DEFINITIONS, *design_params.QUARRY_DEFINITIONS))
        cls.addClassCleanup(core_params.unregister_definitions, "des")
        for families in (design_params.FAMILIES, design_params.PIT_FAMILIES, design_params.PIT_SECTOR_FAMILIES, design_params.ROAD_PROFILE_FAMILIES,
                         design_params.ROSE_FAMILIES, design_params.PITRAMP_FAMILIES):
            core_params.register_families(families)
        cls.addClassCleanup(core_params.unregister_families, "des")
        cls.enterClassContext(fx.res_registered())
        core_params.register_definitions((*res_provenance.VERIFY_DEFINITIONS, *params.PLAN_DEFINITIONS))
        core_params.register_families(params.PLAN_FAMILIES)
        cls.addClassCleanup(core_params.unregister_definitions, "res")
        cls.addClassCleanup(core_params.unregister_families, "res")
        cls.enterClassContext(registered(*res_provenance.PLAN_FIGURES))
        cls.enterClassContext(registered(design_provenance.operation_def(design_provenance.PIT, _never, _never), *design_provenance.PIT_FIGURES))
        cls.enterClassContext(registered(*road_profiles.OPERATIONS, *pit_rose.OPERATIONS, *pit_ramp_def.OPERATIONS))
        cls.enterClassContext(fx.content_readers())

    @classmethod
    def create_pit(cls) -> None:
        """El perfil de banco del proyecto, la capa del fondo y la corta ascendente creada en V01 (con las rampas de :meth:`pit_ramps`)."""
        parameters = core_params.ParameterStore(cls.project)
        cls.clock.advance(minutes=1)
        with cls.project.write_transaction() as conn:
            for param, value in (("height_m", pd.EXPL.height_m), ("face_deg", pd.EXPL.face_deg), ("berm_m", pd.EXPL.berm_m),
                                 ("anchor_m", cls.FLOOR_M), ("mesh_factor", 1.0)):
                parameters.create(conn, design_params.bench_key(pd.EXPL.code, param), value, kind="ADOPTADO" if param == "mesh_factor" else "HIPÓTESIS",
                                  reason=REASON, source="Perfil de prueba", source_kind="person", decided_by=BY)
        floor = (((pd.absolute(pd.circle_ring(), cls.grid),),),)
        sdata.write_layer(cls.project, cls.clock, sdata.FieldsLayer(FLOORS, "polygon", floor, ("Fondo de la corta",), {"cota_m": (cls.FLOOR_M,)}))
        ramps = cls.pit_ramps()
        asked = pit_model.PitRequest(PIT_NAME, road_model.LayerFields(FLOORS, "nombre"), "up", TERRAIN, profile=pd.EXPL.code, level_field="cota_m",
                                     arc_tol_m=pd.HYPOTHESES.arc_m, simplify_m=pd.HYPOTHESES.simplify_m, **({"ramps": ramps} if ramps else {}))
        calculation = None
        for step in design_steps.pit_run(cls.project, asked, version=cls.v1.uid, masks=access.load_masks(cls.project, cls.v1.uid)):
            calculation = step.result
        assert calculation is not None
        cls.clock.advance(minutes=1)
        stored = calculation.create(decided_by=BY)
        cls.pit_surface = design_provenance.dataset_name(design_provenance.ENTITY_SURFACE_GRID, PIT_NAME)
        assert cls.pit_surface in {record.name for record in stored.records}
        (record,) = [record for record in stored.records if record.name == cls.pit_surface]
        found = read_geotiff(Path(cls.project.root, *record.locator.split("/")), max_cells=sys.maxsize)
        assert found.grid == cls.grid, "la superficie de la corta no está en la rejilla del proyecto"
        cls.pit_values = np.array(found.values, dtype=np.float64)
        cls.clock.advance(minutes=1)

    @classmethod
    def pit_ramps(cls) -> tuple[str, ...]:
        """Las rampas de la corta (sus códigos), escritas en el proyecto antes de calcularla: en el H1, ninguna."""
        return ()

    @classmethod
    def create_advances(cls) -> None:
        """La columna de materiales entre el terreno y la corta, sus densidades y K, la fase, el plan y los dos avances creados en V01."""
        ground = np.full(cls.grid.shape, pd.TOP_Z_M)
        final = np.where(np.isfinite(cls.pit_values), np.minimum(cls.pit_values, ground), ground)
        bases = [(f"h1_base_{item.code}", base) for item, base in zip(pdata.COLUMN, pdata.column_bases(ground, final), strict=True)
                 if base is not None]
        fx.write_grids(cls.project, [(label, gis.Raster(cls.grid, values, pd.CRS, pd.VERTICAL)) for label, values in bases],
                       message="Bases de las unidades")
        cls.clock.advance(minutes=1)
        last = len(pdata.COLUMN) - 1
        units = [materials.Unit(item.code, item.code.upper(), "natural", "useful" if item.useful else "waste", "in_situ",
                                None if number == last else surfaces.SurfaceRef(dataset=f"gis_dtm_h1_base_{item.code}", label=f"Base {item.code}"))
                 for number, item in enumerate(pdata.COLUMN)]
        handle = core_ops.begin_operation(cls.project, res_provenance.EDIT_MATERIALS, settings={"units": len(units)}, executor="blender")
        res_store.save_materials(cls.project, handle, materials.MaterialColumn(tuple(units)))
        parameters = core_params.ParameterStore(cls.project)
        cls.clock.advance(minutes=1)
        with cls.project.write_transaction() as conn:
            for item in pdata.COLUMN:
                parameters.create(conn, params.density_key(item.code), item.density_t_m3, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason=REASON)
                parameters.create(conn, params.swell_key(item.code), item.swell, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason=REASON,
                                  version=cls.v1.code)
        cls.clock.advance(minutes=1)
        x0, y0, x1, y1 = PHASE_BOX
        phase = ((_rect(PHASE_BOX),),)
        pp.write_layer(cls.project, cls.clock, pp.Layer(PHASES, "polygon", (phase,), PHASE_COLUMNS,
                                                        (("Corta", 1, "explotación", 1, 0, (x1 - x0) * (y1 - y0)),)))
        pp.write_layer(cls.project, cls.clock, pp.Layer(ENCLOSURE, "polygon", (phase,), (("nombre", "TEXT"),), (("Recinto",),)))
        pp.write_layer(cls.project, cls.clock, pp.Layer(START_LINE, "line", (((pp.absolute([(x0, y0), (x0, y1)]),),),),
                                                        (("frente", "TEXT"), ("nota", "TEXT")), (("F1", "borde oeste"),)))
        request = phases_store.PhasesRequest(code=PARTITION, layer=PHASES, name_field="nombre", order_field="orden", role_field="papel",
                                             counts_field="cuenta", rest_field="resto", area_field="nota", enclosure_layer=ENCLOSURE, mode="repair")
        phases_store.create_phases(cls.project, phases_store.calculate(phases_store.prepare_phases(cls.project, request, version=cls.v1.code)))
        cls.clock.advance(minutes=1)
        periods = tuple(model.Period(f"a{number}", f"A{number}", "years", years=1.0) for number in (1, 2))
        front = model.Front("f1", "F1", ("Corta",), "azimuth", 90.0, None, pd.EXPL.code, cls.pit_surface, START_LINE,
                            {period.code: 100.0 for period in periods})
        plan = model.Plan(PLAN_CODE, PLAN_NAME, start_date="2027-01-01", production_t=PRODUCTION_T, turn_radius_m=7.5, periods=periods,
                          fronts=(front,))
        declaration = plan_store.Declaration(source="Valores sintéticos de prueba", decided_by=BY, reason=REASON, source_kind="document",
                                             kind="HIPÓTESIS", version=cls.v1.code)
        plan_store.edit_plan(cls.project, plan, declaration)
        cls.clock.advance(minutes=1)
        prepared = advance_store.prepare_advances(cls.project, advance_store.AdvanceRequest(plan=PLAN_CODE, partition=PARTITION, start=TERRAIN),
                                                  version=cls.v1.code)
        with tempfile.TemporaryDirectory(prefix="gb-h1a-") as scratch:
            calculation = advance_run.advance_calculate(prepared, directory=scratch)
            cls.clock.advance(minutes=1)
            for _step in tonnage_op.create_with_tonnage_steps(cls.project, calculation, decided_by=BY):
                pass
        cls.clock.advance(minutes=1)
        cls.advance_surfaces = tuple(f"res_mdt_{PLAN_CODE}_{period.code}" for period in periods)


def _never(request: Any) -> Any:
    raise AssertionError("el proyecto del H1 no recalcula ni reproduce al construirse")


def build(folder: str | Path) -> Built:
    """Construye el proyecto (véase el módulo) en ``folder/proyectos/<nombre>.gbproj``, cerrado, y lo devuelve. ``FileExistsError`` si ya
    está."""
    built = build_case(folder, H1ProjectCase)
    print(f"Proyecto del H1: {built.root} (terreno {built.terrain}; corta {built.pit} en {built.versions[0]}; "
          f"avances {', '.join(built.advances)}; ejes {built.axes})")
    return built


def build_case(folder: str | Path, case: type[H1ProjectCase]) -> Built:
    """Prepara la clase ``case`` (:class:`H1ProjectCase` o una hija), copia su proyecto cerrado en ``folder/proyectos/`` y lo devuelve.
    ``FileExistsError`` si ya está."""
    target_dir = Path(folder) / "proyectos"
    try:
        case.setUpClass()
        root = Path(case.project.root)
        name = case.project.name
        built = Built(target_dir / root.name, name, TERRAIN, case.pit_surface, case.advance_surfaces, AXES, (case.v1.code, case.v2.code),
                      tuple(getattr(case, "quarry_surfaces", ())))
        if built.root.exists():
            raise FileExistsError(f"ya hay un proyecto en {built.root}")
        case.project.close()
        target_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(root, built.root)
    finally:
        case.doClassCleanups()
        for error in getattr(case, "tearDown_exceptions", ()):
            print(f"Aviso al limpiar: {error[1]!r}", file=sys.stderr)
    return built
