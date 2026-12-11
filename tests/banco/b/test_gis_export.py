# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco B de «Capas a GeoPackage…» con las polilíneas de una corta (spec 028, T29; CE-028-07; HU-028-3; RF-028-22, RF-006-25, RF-018-33).

Solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``, con ``GEOBLENDER_BANK_B_DIR``, de solo lectura); sin él, se omite con la orden que la activa y
**no cuenta como verde**. ``tests/unit/gis/test_gis_export_bank.py`` comprueba, con datos inventados y en el «verde», sus ayudas y que se omite.

**Las cifras, los parámetros y la forma del banco no están aquí** (el código es público): se leen del fichero privado de la documentación (:mod:`tests.support.bank_figures`, recurso
``docs``). Sin la documentación, la comparación se omite con su motivo y **no cuenta como verde**. La salida no escribe ninguna ruta, ningún nombre de fichero ni ninguna coordenada del banco.

**CE-028-07** pide que, en el frente del banco donde se probó Geoblender (la evaluación con los bancos, en la documentación privada), «Capas a GeoPackage…» exporte las
polilíneas de la corta y que QGIS 4.2 las abra con su Z y su estilo. El banco no trae un proyecto de Geoblender: esta comparación **lo construye** en una carpeta temporal, con las funciones
de Geoblender, como lo haría una persona con las órdenes (:func:`build_project`):

1. un proyecto con el CRS y la referencia vertical del fichero privado (el GeoTIFF del terreno no los declara: los declara ese fichero, y la superficie del pit de la referencia, que sí
   declara su CRS, ha de tener el mismo y la misma rejilla), su ventana alrededor de lo que excava el pit de la referencia con un margen y el paso de celda del fichero, y una versión;
2. el terreno llevado a esa rejilla con el remuestreo de Geoblender (la orden de la 006);
3. el perfil de banco del fichero (un solo talud: el de la referencia va por material, spec 025) y el fondo de la corta: la mayor meseta del pit de la referencia a la cota de fondo, como
   capa de entidades con su cota;
4. la corta **ascendente** de la 018 desde ese fondo («Calcular» y «Crear», ``design.steps.pit_run``) y las capas de cortas de la versión (``design.pit_layer``, ``des_pit_<vNN>`` y
   ``des_sky_<vNN>``, RF-018-33), con sus máscaras sin restricciones (el banco no trae las del proyecto).

Lo que se ejecuta:

- **La lista** (``test_a_…``): lo que «Capas a GeoPackage…» ofrece de la versión (``gis.export_registry.exportables`` con las familias que registra ``bl``) lleva las polilíneas y la línea de
  cielo de la corta (RF-028-22; la corrección del frente). La salida dice además el volumen de la corta frente al de la referencia (solo para saber que la corta es la del frente).
- **El GeoPackage** (``test_b_…``): lo que hace el trabajo de la orden (``gis.store.export_layer``, el ``layers.npz`` de ``gis.jobs`` y ``gis.vector.write_layers``) da cada capa con su
  tipo de línea, ``z = 1``, el SRS del proyecto, cada coordenada **igual bit a bit** a la de la tabla de la versión y su **estilo por defecto** en ``layer_styles``: el de la capa en el
  proyecto (RF-006-25; CE-028-07). Se lee con el ``sqlite3`` de Python.
- **QGIS** (``test_c_…``): PyQGIS sin interfaz (``GEOBLENDER_QGIS_DIR``) abre cada capa sin editar nada: válida, ``LineStringZ`` en el CRS del proyecto, con sus filas, cada vértice
  (``repr``) el escrito y el estilo por tipo de la capa (reglas). Sin QGIS se omite con «[ENTORNO] qgis» y **no cuenta como verde**.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest
from collections.abc import Iterator, Mapping, Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, ClassVar

import numpy as np

from tests.banco.a.test_pit import _components, perimeter_of
from tests.support import bank_figures
from tests.support import bank_folder as bank
from tests.support import qgis
from tests.support import res_fixtures as fx
from tests.support import stockpile_data as sdata
from tests.support.bank_folder import BankShapeError
from tests.support import constraints_fixtures as cfx
from tests.support import constraints_project as cp
from tests.support.constraints_project import constraints_registered
from tests.support.core_fixtures import FakeClock, make_session, make_settings
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.support.resources import requires

gis = import_geoblender("gis")
geotiff = import_geoblender("gis.geotiff")
grid_mod = import_geoblender("gis.grid")
georef = import_geoblender("core.georef")
gpkg = import_geoblender("core.gpkg")
core_params = import_geoblender("core.params")
create_mod = import_geoblender("core.project.create")
userdata = import_geoblender("core.userdata")
versions_store = import_geoblender("core.versions.store")
export_registry = import_geoblender("gis.export_registry")
gis_jobs = import_geoblender("gis.jobs")
gis_store = import_geoblender("gis.store")
vector = import_geoblender("gis.vector")
design_export = import_geoblender("design.export_layers")
design_params = import_geoblender("design.params")
design_provenance = import_geoblender("design.provenance")
design_steps = import_geoblender("design.steps")
pit_layer = import_geoblender("design.pit_layer")
pit_model = import_geoblender("design.pit_model")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
pit_rose = import_geoblender("design.pit_rose")
road_model = import_geoblender("design.road_model")
road_profiles = import_geoblender("design.road_profiles")
constraint_styles = import_geoblender("core.constraints.styles")
constraint_model = import_geoblender("core.constraints.model")
constraint_params = import_geoblender("core.constraints.params")
constraint_store = import_geoblender("core.constraints.store")
masks_store = import_geoblender("gis.masks.store")
res_provenance = import_geoblender("reserves.provenance")

NAME = "CE-028-07"
BANK_NAME = "b"
ENV = bank.ENV_B
BY = "Comparación del banco (spec 028)"
REASON = "Comparación de CE-028-07 con el banco"
PROFILE = "banco_del_banco"
TERRAIN = "terreno_del_banco"
FLOORS = "gis_fea_fondo_del_banco"
PIT_NAME = "Corta del banco"
FAMILIES = ("des_pit", "des_sky")
"""Las familias de «Capas a GeoPackage…» que son las polilíneas y la línea de cielo de las cortas (``design.export_layers``)."""
GRID_TOL_M = 1e-3
"""Dos rejillas del banco son la misma si su forma lo es y su origen y su paso (por la extensión) difieren menos que esto (m)."""


def _never(request: Any) -> Any:
    raise AssertionError("la comparación del banco no recalcula ni reproduce")


# --- El fichero privado ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Params:
    """Los parámetros de la comparación (``parametros``): el CRS y la referencia vertical que declara el fichero, la cota de fondo, el perfil de banco (altura, talud, berma; el ancla es el
    fondo), el paso de celda y el margen de la ventana (m), y el desfase y la simplificación de la corta (HIPÓTESIS de esta comparación)."""

    crs_epsg: int
    vertical_epsg: int
    floor_m: float
    height_m: float
    face_deg: float
    berm_m: float
    cell_m: float
    pad_m: float
    arc_tol_m: float
    simplify_m: float

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Params:
        number = bank_figures.number
        return cls(int(number(table, "crs_epsg")), int(number(table, "vertical_epsg")), number(table, "cota_fondo_m"), number(table, "altura_banco_m"), number(table, "talud_deg"),
                   number(table, "berma_m"), number(table, "celda_m"), number(table, "margen_m"), number(table, "desfase_m"), number(table, "simplificacion_m"))


@dataclass(frozen=True, slots=True)
class Layout:
    """La forma del banco (``forma``): el patrón del terreno de partida, el de la superficie del pit de la referencia (con el grupo ``fondo``, su cota de fondo) y el de las carpetas que no
    cuentan (superadas)."""

    ground: re.Pattern[str]
    pit: re.Pattern[str]
    excluded: re.Pattern[str]

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Layout:
        pattern = bank_figures.pattern
        return cls(pattern(table, "patron_terreno"), pattern(table, "patron_pit", "fondo"), pattern(table, "excluir_carpetas"))


def private_figures() -> tuple[Mapping[str, Any], Params, Layout]:
    """Lo del fichero privado de CE-028-07 (``unittest.SkipTest`` sin la documentación o sin el fichero)."""
    found = bank_figures.figures(BANK_NAME, NAME)
    return found["esperado"], Params.from_mapping(bank_figures.section(found, "parametros")), Layout.from_mapping(found["forma"])


# --- Las cuentas (las prueba el «verde» con datos inventados) -------------------------------------------------------------


def same_grid(a: Any, b: Any) -> bool:
    """Si dos rejillas del banco son la misma (:data:`GRID_TOL_M`)."""
    return (a.shape == b.shape and abs(a.west - b.west) < GRID_TOL_M and abs(a.north - b.north) < GRID_TOL_M
            and abs(a.dx - b.dx) * a.ncols < GRID_TOL_M and abs(a.dy - b.dy) * a.nrows < GRID_TOL_M)


def window_of(grid: Any, mask: np.ndarray, pad_m: float, cell_m: float) -> tuple[float, float, float, float]:
    """La ventana ``(xmin, ymin, xmax, ymax)`` del proyecto: la caja de las celdas ``mask`` de ``grid`` con ``pad_m`` de margen, ajustada hacia fuera a múltiplos de ``cell_m``."""
    rows, cols = np.nonzero(mask)
    if not rows.size:
        raise BankShapeError("el pit de la referencia no excava nada")
    xmin = grid.west + cols.min() * grid.dx - pad_m
    xmax = grid.west + (cols.max() + 1) * grid.dx + pad_m
    ymax = grid.north - rows.min() * grid.dy + pad_m
    ymin = grid.north - (rows.max() + 1) * grid.dy - pad_m
    return (math.floor(xmin / cell_m) * cell_m, math.floor(ymin / cell_m) * cell_m, math.ceil(xmax / cell_m) * cell_m, math.ceil(ymax / cell_m) * cell_m)


def floor_mask(pit: np.ndarray, ground: np.ndarray, floor_m: float, tol_m: float = 0.05) -> np.ndarray:
    """La mayor meseta del pit a ``floor_m`` (±``tol_m``) por debajo del terreno."""
    with np.errstate(invalid="ignore"):
        flat = np.isfinite(pit) & (np.abs(pit - floor_m) <= tol_m) & (pit < ground - tol_m)
    parts = _components(flat)
    if not parts:
        raise BankShapeError("el pit de la referencia no tiene fondo a la cota de fondo")
    largest = max(parts, key=len)
    mask = np.zeros(flat.shape, dtype=bool)
    mask.ravel()[largest] = True
    return mask


def same_bits(a: Any, b: Any) -> bool:
    """Si dos listas de vértices son iguales bit a bit."""
    first, second = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    return first.shape == second.shape and first.tobytes() == second.tobytes()


# --- El proyecto ----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Built:
    """El proyecto construido (abierto) con su versión, su rejilla, la corta y lo que de ella se compara."""

    project: Any
    version: Any
    grid: Any
    crs: Any
    vertical: Any
    pit_volume_m3: float
    reference_volume_m3: float
    floor_area_m2: float


def _registered(stack: ExitStack) -> None:
    """Lo que registra la extensión habilitada para las cortas y sus capas (como ``tests.support.profile_h1_project``), sin funciones de recalcular, y las familias de «Capas a
    GeoPackage…» de ``design`` (las que registra ``bl``)."""
    stack.enter_context(constraints_registered())
    core_params.register_definitions((*design_params.DEFINITIONS, *design_params.QUARRY_DEFINITIONS))
    stack.callback(core_params.unregister_definitions, "des")
    for families in (design_params.FAMILIES, design_params.PIT_FAMILIES, design_params.PIT_SECTOR_FAMILIES, design_params.ROAD_PROFILE_FAMILIES, design_params.ROSE_FAMILIES,
                     design_params.PITRAMP_FAMILIES):
        core_params.register_families(families)
    stack.callback(core_params.unregister_families, "des")
    stack.enter_context(fx.res_registered())
    core_params.register_definitions(res_provenance.VERIFY_DEFINITIONS)
    stack.callback(core_params.unregister_definitions, "res")
    stack.enter_context(registered(design_provenance.operation_def(design_provenance.PIT, _never, _never), *design_provenance.PIT_FIGURES,
                                   design_provenance.operation_def(design_provenance.PIT_LAYER, _never)))
    stack.enter_context(registered(*road_profiles.OPERATIONS, *pit_rose.OPERATIONS, *pit_ramp_def.OPERATIONS))
    stack.enter_context(fx.content_readers())
    for family in design_export.EXPORT_FAMILIES:
        export_registry.register(family.code, family.label_msgid, family.lister, family.reader)
        stack.callback(export_registry.unregister, family.code, family.lister)


def _drive(steps: Iterator[Any]) -> Any:
    last = None
    for last in steps:
        pass
    return None if last is None else last.result


def _close_searches(project: Any, clock: FakeClock, version: Any) -> None:
    """Cierra la búsqueda de intocables de cada sector de búsqueda (sin sectores, el del límite), sin ninguno encontrado: el banco no trae intocables (como ``quarry_fixtures``)."""
    operations = import_geoblender("core.provenance.operations")
    with project.read() as conn:
        found = masks_store.search_sectors(conn, project, version.uid)
    for index, (sector, _source) in enumerate(found, start=1):
        clock.advance(minutes=1)
        handle = operations.begin_operation(project, cp.EDIT_TYPE, settings={"count": 0}, executor="blender")
        record = constraint_model.SearchRecord(f"bsearch{index}{'0' * 25}", handle.uid, sector.code, constraint_store.sector_sha256(sector), cfx.SEARCH_DISTANCE_M, BY,
                                               "2026-12-11T10:00:00Z")
        with project.write_transaction() as conn:
            constraint_store.append_search(conn, record, ())
            handle.complete(conn, outputs=constraint_store.dataset_specs(crs_epsg=project.record.crs_epsg), message="Búsqueda de la comparación del banco")


def build_project(stack: ExitStack, folder: Path, ground: Any, pit: np.ndarray, params: Params) -> Built:
    """El proyecto de la comparación (véase el módulo, 1 a 4) en ``folder``, abierto en ``stack``; ``ground`` es el terreno (``Raster`` en su rejilla) y ``pit``, la superficie del pit de la
    referencia en la misma rejilla."""
    catalog = georef.load_catalog()
    crs, vertical = catalog.horizontal(params.crs_epsg), catalog.vertical(params.vertical_epsg)
    native = ground.grid
    with np.errstate(invalid="ignore"):
        dug = np.isfinite(pit) & np.isfinite(ground.values) & (pit < ground.values - 0.05)
    window = window_of(native, dug, params.pad_m, params.cell_m)
    (folder / "proyectos").mkdir(parents=True)
    clock = FakeClock()
    settings = make_settings(window=window, grid_step_m=params.cell_m, crs_epsg=params.crs_epsg, vcrs_epsg=params.vertical_epsg)
    project = create_mod.create_project(folder / "proyectos", settings, make_session(), userdata.UserData(folder / "u"), clock=clock).project
    stack.callback(project.close)
    clock.advance(minutes=1)
    with project.write_transaction() as conn:
        version, _revision = versions_store.create_version(conn, project, feature="banco", title="Banco", reason=REASON)
    project.refresh_header()
    xmin, ymin, xmax, ymax = window
    limit = np.array([(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax), (xmin, ymin)], dtype=np.float64)
    clock.advance(minutes=1)
    cp.edit_constraints(project, (constraint_model.Constraint(
        uid=f"{'ventana':0<32}", code="ventana", name="Ventana de la comparación", ctype=constraint_model.ConstraintType.LEGAL_LIMIT,
        kind=constraint_model.GeometryKind.POLYGON, parts=((limit,),), priority=0, reason=REASON, decided_by=BY, decided_on=date(2026, 12, 11), decision_uid=None,
        intention_uid=None, source_input=None, source_fid=None, layer=constraint_store.layer_of(constraint_model.GeometryKind.POLYGON), fid=0),))
    cp.declare(project, clock, {constraint_params.active_key("ventana"): True, constraint_params.buffer_in_key("ventana"): 0.0})
    _close_searches(project, clock, version)
    grid = grid_mod.Grid(window[0], window[3], params.cell_m, params.cell_m, round((window[2] - window[0]) / params.cell_m), round((window[3] - window[1]) / params.cell_m))
    terrain, _report = gis.resample_to_grid(gis.Raster(native, ground.values, crs, vertical), grid, method=gis.choose_method(native, grid))
    reference, _report = gis.resample_to_grid(gis.Raster(native, pit, crs, vertical), grid, method=gis.choose_method(native, grid))
    clock.advance(minutes=1)
    fx.write_grids(project, [(TERRAIN, gis.Raster(grid, terrain.values, crs, vertical))], message="Terreno del banco")
    parameters = core_params.ParameterStore(project)
    clock.advance(minutes=1)
    with project.write_transaction() as conn:
        for param, value in (("height_m", params.height_m), ("face_deg", params.face_deg), ("berm_m", params.berm_m), ("anchor_m", params.floor_m), ("mesh_factor", 1.0)):
            parameters.create(conn, design_params.bench_key(PROFILE, param), value, kind="ADOPTADO" if param == "mesh_factor" else "HIPÓTESIS", reason=REASON,
                              source="Fichero privado del banco", source_kind="document", decided_by=BY)
    start = np.asarray(terrain.values, dtype=np.float64)
    floor = floor_mask(np.asarray(reference.values, dtype=np.float64), start, params.floor_m)
    ring = perimeter_of(floor, grid, crs, vertical)
    sdata.write_layer(project, clock, sdata.FieldsLayer(FLOORS, "polygon", (((ring,),),), ("Fondo de la corta",), {"cota_m": (params.floor_m,)}))
    asked = pit_model.PitRequest(PIT_NAME, road_model.LayerFields(FLOORS, "nombre"), "up", f"gis_dtm_{TERRAIN}", profile=PROFILE, level_field="cota_m",
                                 arc_tol_m=params.arc_tol_m, simplify_m=params.simplify_m)
    calculation = _drive(design_steps.pit_run(project, asked, version=version.uid))
    clock.advance(minutes=1)
    stored = calculation.create(decided_by=BY)
    clock.advance(minutes=1)
    _drive(pit_layer.pit_layer_steps(project, version.uid))
    name = design_provenance.dataset_name(design_provenance.ENTITY_SURFACE_GRID, PIT_NAME)
    (record,) = [item for item in stored.records if item.name == name]
    surface = np.asarray(geotiff.read_geotiff(Path(project.root, *str(record.locator).split("/")), max_cells=sys.maxsize).values, dtype=np.float64)
    cell_area = grid.cell_area
    ref = np.asarray(reference.values, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        reference_m3 = float(np.nansum(np.where(ref < start, start - ref, 0.0))) * cell_area
        pit_m3 = float(np.nansum(np.where(surface < start, start - surface, 0.0))) * cell_area
    return Built(project, version, grid, crs, vertical, pit_m3, reference_m3, float(floor.sum()) * cell_area)


# --- El banco -------------------------------------------------------------------------------------------------------------


def read_bank(folder: Path, params: Params, layout: Layout) -> tuple[Any, np.ndarray]:
    """El terreno de partida (``Raster`` en su rejilla, con el CRS y la referencia vertical del fichero privado) y la superficie del pit de la referencia a la cota de fondo, en la misma rejilla."""
    paths = [path for path in bank.files(folder) if not any(layout.excluded.search(part) for part in path.relative_to(folder).parts[:-1])]
    tiffs = [path for path in paths if path.suffix.lower() in bank.TIFF_SUFFIXES]
    ground_path = bank.one([path for path in tiffs if layout.ground.match(path.name)], "el terreno de partida")
    pits = [path for path in tiffs if (match := layout.pit.search(path.name)) and float(match.group("fondo")) == params.floor_m]
    pit_path = bank.one(pits, "la superficie del pit de la referencia a la cota de fondo")
    catalog = georef.load_catalog()
    crs, vertical = catalog.horizontal(params.crs_epsg), catalog.vertical(params.vertical_epsg)
    ground = geotiff.read_geotiff(ground_path)
    pit = geotiff.read_geotiff(pit_path)
    if ground.declared_crs is not None and ground.declared_crs != crs:
        raise BankShapeError("el terreno de partida declara otro CRS que el del fichero privado")
    if pit.declared_crs != crs:
        raise BankShapeError("la superficie del pit de la referencia no declara el CRS del fichero privado")
    if not same_grid(ground.grid, pit.grid):
        raise BankShapeError("el terreno y el pit de la referencia no son de la misma rejilla")
    bank.report(f"{NAME}: el terreno {'declara' if ground.declared_crs is not None else 'no declara'} su CRS; el pit de la referencia, EPSG:{params.crs_epsg} (el del fichero privado)")
    return gis.Raster(ground.grid, np.asarray(ground.values, dtype=np.float64), crs, vertical), np.asarray(pit.values, dtype=np.float64)


# --- La comparación -------------------------------------------------------------------------------------------------------


INSPECT_SCRIPT = r"""
import json
import sys

from qgis.core import QgsVectorLayer, QgsWkbTypes

gpkg, names = sys.argv[1], json.loads(sys.argv[2])
found = {}
for name in names:
    layer = QgsVectorLayer(f"{gpkg}|layername={name}", name, "ogr")
    info = {"valid": layer.isValid(), "features": layer.featureCount(), "wkb": QgsWkbTypes.displayString(layer.wkbType()),
            "crs": layer.crs().authid(), "editable": layer.isEditable()}
    renderer = layer.renderer()
    info["renderer"] = None if renderer is None else renderer.type()
    info["rules"] = [rule.label() for rule in renderer.rootRule().children()] if renderer is not None and renderer.type() == "RuleRenderer" else []
    info["vertices"] = [[[repr(point.x()), repr(point.y()), repr(point.z())] for point in feature.geometry().vertices()] for feature in layer.getFeatures()]
    found[name] = info
print("RESULT" + json.dumps(found))
"""
"""El guion de PyQGIS: el GeoPackage y sus capas; en la salida, lo que ve QGIS de cada capa (validez, filas, tipo, CRS, renderizador y sus reglas, y cada vértice como ``repr``)."""


class GisExportBankTest(unittest.TestCase):
    """CE-028-07: «Capas a GeoPackage…» con las polilíneas de la corta del frente del banco B (véase el módulo)."""

    expected: ClassVar[Mapping[str, Any]]
    params: ClassVar[Params]
    built: ClassVar[Built]
    offered: ClassVar[dict[str, Any]]
    layers: ClassVar[dict[str, Any]]
    target: ClassVar[Path]

    @classmethod
    def setUpClass(cls) -> None:
        folder = bank.bank_folder(ENV, BANK_NAME)
        cls.expected, cls.params, layout = private_figures()
        ground, pit = read_bank(folder, cls.params, layout)
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        temp = Path(tempfile.mkdtemp(prefix="gb-banco-028b-"))
        stack.callback(shutil.rmtree, temp, True)
        _registered(stack)
        try:
            cls.built = build_project(stack, temp / "p", ground, pit, cls.params)
        except Exception as error:
            if not hasattr(error, "code"):
                raise
            raise AssertionError(f"{NAME}: Geoblender rechaza el proyecto de la comparación: {error.code}") from None  # sin su texto: lleva coordenadas del banco
        project, version = cls.built.project, cls.built.version
        cls.offered = {item.family: item for item in export_registry.exportables(project, version.uid) if item.family in FAMILIES}
        stored = [gis_store.export_layer(project, cls.offered[family]) for family in FAMILIES if family in cls.offered]
        npz = temp / "layers.npz"
        gis_jobs.write_export_layers(npz, stored)
        decoded = [layer.decoded(cls.built.crs.epsg) for layer in gis_jobs.read_export_layers(npz)]
        cls.layers = {layer.name: layer for layer in decoded}
        cls.target = temp / "salida" / "cortas.gpkg"
        cls.target.parent.mkdir()
        vector.write_layers(cls.target, decoded, cls.built.crs, cls.built.vertical)

    def table_rows(self, table: str) -> list[np.ndarray]:
        """Las coordenadas de cada fila con geometría de ``table`` en el proyecto, por ``fid``."""
        with self.built.project.read() as conn:
            blobs = [bytes(blob) for (blob,) in conn.execute(f'SELECT geom FROM "{table}" WHERE geom IS NOT NULL ORDER BY fid')]
        return [np.asarray(gpkg.decode_geometry(blob).coords, dtype=np.float64) for blob in blobs]

    def test_a_the_order_offers_the_polylines_of_the_pit(self) -> None:
        """CE-028-07, RF-028-22: «Capas a GeoPackage…» ofrece de la versión las polilíneas y la línea de cielo de la corta (lo que en la prueba del frente no encontraba)."""
        built = self.built
        bank.report(f"{NAME}: proyecto de {built.grid.ncols} × {built.grid.nrows} celdas de {bank.number(built.grid.dx, 2)} m; fondo de {bank.number(built.floor_area_m2, 0)} m² a "
                    f"{bank.number(self.params.floor_m, 2)} m; corta ascendente de un talud de {bank.number(self.params.face_deg, 1)}°: {bank.number(built.pit_volume_m3, 0)} m³ frente a "
                    f"{bank.number(built.reference_volume_m3, 0)} m³ del pit de la referencia en la misma rejilla ({bank.percent(built.pit_volume_m3 / built.reference_volume_m3 - 1.0, 2)}; "
                    "solo para saber que es la corta del frente: la referencia va por material)")
        self.assertEqual(sorted(self.offered), sorted(FAMILIES))
        for family, item in self.offered.items():
            with self.subTest(familia=family):
                self.assertEqual(item.record.locator, f"{family}_{built.version.code.lower()}")

    def test_b_the_geopackage_has_the_lines_with_their_z_and_their_style(self) -> None:
        """CE-028-07, RF-028-22, RF-006-25, RF-018-33: cada capa, de líneas con ``z = 1`` en el SRS del proyecto, con las filas de la tabla de la versión bit a bit y su estilo por defecto,
        el de la capa en el proyecto."""
        conn = sqlite3.connect(f"file:{self.target.as_posix()}?mode=ro", uri=True)
        try:
            columns = dict(((name, (kind, z, srs)) for name, kind, z, srs in conn.execute("SELECT table_name, geometry_type_name, z, srs_id FROM gpkg_geometry_columns")))
            styles = {name: (style, qml) for name, style, qml in conn.execute("SELECT f_table_name, styleName, styleQML FROM layer_styles WHERE useAsDefault")}
            written = {name: [np.asarray(gpkg.decode_geometry(bytes(blob)).coords, dtype=np.float64) for (blob,) in conn.execute(f'SELECT geom FROM "{name}" ORDER BY fid')]
                       for name in self.layers}
        finally:
            conn.close()
        for name in self.layers:
            stored = self.table_rows(name)
            vertices = sum(len(item) for item in stored)
            low = min(float(item[:, 2].min()) for item in stored)
            high = max(float(item[:, 2].max()) for item in stored)
            bank.report(f"{NAME}: {name}: {len(stored)} líneas, {vertices} vértices, Z de {bank.number(low, 2)} a {bank.number(high, 2)} m; estilo «{styles.get(name, ('ninguno',))[0]}»")
            with self.subTest(capa=name):
                self.assertEqual(columns[name], ("LINESTRING", 1, self.built.crs.epsg))
                self.assertEqual(len(written[name]), len(stored))
                self.assertTrue(all(same_bits(a, b) for a, b in zip(written[name], stored, strict=True)), "cada coordenada, bit a bit")
                wanted = constraint_styles.style_for(name, ("fid", *(column.name for column in self.layers[name].columns)))
                self.assertEqual(styles.get(name), (wanted.name, wanted.qml), "su estilo por defecto, el de la capa en el proyecto")
                self.assertGreater(high, low, "las líneas llevan su cota en la Z")

    @requires(qgis.QGIS, qgis.QGIS_HINT)
    def test_c_qgis_opens_them_with_their_z_and_their_style(self) -> None:
        """CE-028-07, RF-028-22: PyQGIS sin interfaz abre cada capa sin editarla: válida, ``LineStringZ`` en el CRS del proyecto, con sus filas y cada vértice el escrito, y con el estilo
        por tipo de la capa (reglas)."""
        started = qgis.PyqgisProcess(INSPECT_SCRIPT)
        result = started.finish(str(self.target), json.dumps(list(self.layers)))
        if result.returncode != 0:
            self.fail(f"PyQGIS no abrió las capas: {qgis.output_of(result)}")
        (line,) = [text for text in result.stdout.splitlines() if text.startswith("RESULT")]
        seen = json.loads(line.removeprefix("RESULT"))
        for name, layer in self.layers.items():
            info = seen[name]
            bank.report(f"{NAME}: QGIS abre {name}: {'válida' if info['valid'] else 'NO válida'}, {info['wkb']}, {info['crs']}, {info['features']} filas, renderizador {info['renderer']} "
                        f"con {len(info['rules'])} reglas")
            with self.subTest(capa=name):
                self.assertTrue(info["valid"])
                self.assertEqual((info["wkb"], info["crs"], info["features"], info["editable"]), ("LineStringZ", f"EPSG:{self.built.crs.epsg}", len(layer.geometries), False))
                self.assertEqual(info["renderer"], "RuleRenderer")
                self.assertTrue(info["rules"])
                expected = [[[repr(float(value)) for value in point] for point in geometry] for geometry in layer.geometries]
                self.assertEqual(info["vertices"], expected)


if __name__ == "__main__":
    unittest.main()
