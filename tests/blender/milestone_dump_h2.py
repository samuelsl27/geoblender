# SPDX-License-Identifier: GPL-3.0-or-later
"""HITO H2 de las escombreras, los rellenos y el balance de tierras: E1 a E5 en ``blender -b`` con CE-031-01 a CE-031-05 (spec 031, T24; HU-031-1 a HU-031-4; RF-031-01 a RF-031-09, RF-031-11 a RF-031-20,
RF-031-23 y RF-031-24; RF-008-26; RF-009-11; RF-015-15 a RF-015-17; plan 031 §7.1 y §7.5).

Sin pantalla y **sin las órdenes de la interfaz** (que son las fases F y G, T25 a T32): el destino se prepara, se calcula, se crea, se recalcula y se reproduce, y el balance y el estado por periodo
igual, con las funciones del dominio (``design.dump_store``, ``design.dump_stage_store``, ``reserves.balance_store``, ``core.provenance.recompute``, ``core.versions``…) **tal como las deja registradas
la extensión habilitada** (las funciones de recalcular y de reproducir de ``bl.ops.des`` y ``bl.ops.res``, con sus colas de pasos, que en ``blender -b`` se mueven a mano con ``des_tick`` y ``res_tick``),
sobre un proyecto de verdad creado con ``core.project`` y guardado en disco: si el destino, el balance o el estado no se crean, recalculan o reproducen bien aquí, un fallo de los diálogos ya no se
confundiría con uno de la orden (``tasks.md``, H2). Los datos puros, los de ``tests.support.dump_data`` (solo numpy: no cargan una segunda copia del paquete, ``docs/trampas.md`` §4), con los
oráculos del H1 (``frusta_volume``, ``capacity_curve``, ``hand_place`` y ``hand_kmax``: ``tests/unit/design/milestone_dump_h1.py`` y ``tests/unit/reserves/milestone_balance_h1.py``, que este no sustituye);
las cuentas del proyecto, **a mano**.

El proyecto: la ventana de 400 × 400 m con celdas de 2 m (200 × 200) a 1.000 m; el perfil ``PERFIL_DUMP`` (h = 9 m, α = 34°, B = 5 m, ancla 1.000 m: **valores de prueba**, los de CE-031-01); el límite
legal, el perímetro de actuación, un intocable y una zona «sin relleno» (la balsa) de la 012, con dos sectores de búsqueda cerrada; cuatro versiones (**V01** los destinos y el balance, **V02** una plataforma,
**V03** una vaguada y **V04** el ciclo con un plan de la 022). Una sola historia, en el orden de las letras (el proyecto es de la clase; cada prueba parte de lo que dejó la anterior). **V01**:

- **a** (E1; CE-031-01; RF-031-01, RF-031-03, RF-031-04, RF-031-19, RF-031-20): la escombrera cuadrada de 200 m, creada: el volumen analítico de sus bancos y su curva de capacidad a ≤ 0,1 %, la operación con sus
  cinco datos, sus cifras, su fila de la capa de entidades con tipo, prioridad y capacidad y **ninguna restricción declarada**; las entradas no cambian (hash).
- **b** (RF-031-02, RF-031-06): lo que no vale (un perímetro que se corta, una prioridad repetida) se rechaza con la capa, el destino, el campo y el valor, y un tope superado pide confirmación; sin escribir nada.
- **c** (RF-031-23; RF-015-29): cancelar a mitad, al calcular y al crear, no deja nada en el proyecto.
- **d** (E4; CE-031-05; RF-031-07): la segunda escombrera, encadenada, con una balsa «sin relleno» y un intocable dentro de su perímetro: ambos con 0 m³ y su capacidad perdida con su lugar.
- **e** (RF-031-18): un relleno de hueco de dos periodos (capacidad cero antes de excavar).
- **f** (E2, E3; CE-031-03, CE-031-04; RF-031-09, RF-031-11, RF-031-12, RF-031-15, RF-031-16, RF-031-19): el balance sobre las curvas de los tres destinos, por periodo y acumulado, contra la cuenta a mano, con el
  aviso en el periodo en que no cabe, su déficit exacto y el K máximo.
- **g** (RF-031-17, RF-031-24): el estado por periodo de cada destino (volumen = lo colocado, ``NaN`` fuera de su ventana) y el aviso del destino que pisa lo que corta un periodo posterior.
- **h** (E5; RF-009-11): congelar ``V01.r1`` y reproducirla **bit a bit**, sin escribir.
- **i** (E5; RF-031-13, RF-008-26): cambiar un K deja obsoletos el balance y sus estados y **no** la operación de ningún destino; «Recalcular lo obsoleto» rehace el balance primero; lo congelado no cambia.
- **j** (E5; RF-031-14): un K que cierra el balance da el aviso de la hipótesis con el valor anterior, el nuevo y el efecto, y el cambio lleva su motivo.
- **k** (RF-031-13, RF-015-16): cambiar el perímetro del primer destino (editado fuera de Geoblender y aceptado) deja obsoletos los destinos que le siguen, el balance y el estado, que se rehacen en orden.
- **l** (RF-031-13, RF-031-15): cambiar un periodo (su cubicación) o una apertura deja obsoletos el balance y el estado, y recalcular lee lo de hoy.
- **m** (CE-031-02; RF-031-05, RF-031-13, RF-008-26; HT-9): el cierre de un destino a un volumen (el que colocó el balance) rehace el destino y su estado y **no** el balance (su curva no cambia de contenido).
- **n** (RF-015-15): ``V02``: un destino sobre una plataforma la anota como su apoyo («se apoya en»), con su cifra y su lugar en el marco.
- **o** (CE-031-05; RF-031-08): ``V03``: una escombrera que cierra una vaguada da la depresión creada con su volumen y su cota de desborde, sin desagüe ficticio ni corrección de la superficie.
- **p** (RF-031-13, RF-008-26; H-19, T-4): ``V04``: el ciclo con un plan de la 022 que declara los estados como su relleno y un relleno de hueco que lee su excavación: un derrame y un K y «Recalcular lo
  obsoleto» (varias pasadas) lo asienta, con la excavación con el mismo hash.
- **q** (RF-009-11): ``V01.r1`` se reproduce igual tras todo lo anterior.

Y, **dentro de las anteriores, la ficha de la barra N de cada destino** (T26; ``card``: ``bl.ui.des_panels.entity_card``, lo que lee de lo guardado): en **d** la de la segunda escombrera con
las zonas que no se rellenan, **su depresión con su causa** y cada hallazgo con su «Ir a» dentro del perímetro, en **e** la del relleno de hueco con su capacidad por periodo, en **i** el balance
«obsoleto» con su causa y de nuevo al día, y en **j** la hipótesis que cierra el balance.

**Lo que este hito no cubre** (y qué tarea lo cubre): la vista previa y las órdenes del menú «Restauración ▸ Rellenos y escombreras» con sus diálogos (los requisitos 21 y 22 de la spec: T27 y T28 a T32); las capas de
hallazgos y de estados para QGIS y el CSV (T25); la ficha **a 1920 px con el ratón** (H3, T38); las cifras de rendimiento (RNF-031-01 a 05: T33); los bancos privados (CE-031-06 y CE-031-07: T35 y
T36); el ensayo con personas y la demostración con el ratón (CE-031-08 y el H3: T38). **El plan de la 022 del ciclo está hecho a mano** (una operación ``res.advances`` de prueba sobre la rejilla de este
proyecto: el cálculo de avances de la 022 necesita su propia rejilla y sus frentes, como en ``milestone_balance_cycle022``): lo que se prueba es el grafo y el recálculo de los destinos, el balance y los
estados dentro del ciclo.

Las cifras medidas dentro de Blender (tiempos) se escriben a la salida de errores al terminar el módulo. Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import dataclasses
import datetime
import hashlib
import importlib
import json
import math
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

import bpy
import numpy as np

from tests.support import blender_ext
from tests.support import dump_data as dd
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.trees import remove_tree

PERSON = "Samuel (IMGA)"
REASON = "Prueba del hito H2 de los destinos y el balance"
SOURCE = "Valores sintéticos de prueba"
BY_HAND = {"source": SOURCE, "source_kind": "document", "decided_by": PERSON}
LAYERS_TYPE = "gis.test_dump_h2"
WEST = 700_000.0
SOUTH = 4_400_000.0
SIZE_M = 400.0
STEP_M = 2.0
CELLS = int(SIZE_M / STEP_M)
CELL_M2 = STEP_M * STEP_M
GROUND = 1000.0
LOWER = 960.0
PROFILE_NAME, PROFILE = "PERFIL_DUMP", "perfil_dump"
E_M = 0.02
"""``res.verify.min_thickness_m`` (0,02 m, ADOPTADO, 012): el espesor mínimo de lo que cuenta como relleno."""
TOLERANCE = 1e-3
"""CE-031-01 (D-9): el volumen a ≤ 0,1 % con celdas de 2 m."""
# Las cajas (oeste, sur, este, norte), locales
D1_BOX = (100.0, 40.0, 300.0, 240.0)
D2_BOX = (100.0, 260.0, 300.0, 370.0)
BALSA_BOX = (130.0, 290.0, 170.0, 330.0)
ROCK_BOX = (230.0, 300.0, 242.0, 312.0)
HOLE_BOX = (310.0, 40.0, 380.0, 120.0)
PLATFORM_BOX = (100.0, 100.0, 300.0, 280.0)
VALLEY_BOX = (100.0, 40.0, 300.0, 160.0)
D1_LAYER, D2_LAYER, HOLE_LAYER = "gis_fea_h2_d1", "gis_fea_h2_d2", "gis_fea_h2_hueco"
PLATFORM_DUMP_LAYER, VALLEY_LAYER, CYCLE_LAYER = "gis_fea_h2_plataforma_d", "gis_fea_h2_vaguada_d", "gis_fea_h2_ciclo"
BOWTIE_LAYER, PLATFORM_LAYER = "gis_fea_h2_lazo", "gis_fea_h2_plataformas"
NAME_A, NAME_B, NAME_HOLE = "Escombrera A", "Escombrera B", "Relleno del hueco"
FIRST, SECOND, HOLE_DUMP = "DMP-001", "DMP-002", "DMP-003"
CODE = "plan_a"
PERIODS = ("feb", "ene", "mar")
SHOWN = {"feb": "Febrero", "ene": "Enero", "mar": "Marzo"}
SOURCES = {"feb": "Cubicación feb", "ene": "Cubicación ene", "mar": "Cubicación mar"}
SWELL = {"u1": 1.20, "u2": 1.35}
SURPLUS_M3 = 5000.0
STAGE = "Estado del plan A"
EXCAVATION_LAYER = "excavacion_posterior"
CUT_HALF, CUT_DEPTH_M = 6, 5.0
"""El bloque que corta la excavación posterior bajo el centro de la primera escombrera: ``2·CUT_HALF`` celdas de lado, ``CUT_DEPTH_M`` m de hondo."""
CLOSING_REASON = "Se adopta el esponjado del ensayo de campo de 2026"
PLAN_022 = "plan_022"
CYCLE_CODE = "plan_c"
SPAN = ("feb", "ene")
REPORT: list[str] = []


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def tearDownModule() -> None:
    """El informe corto del H2 (a la salida de errores)."""
    import sys

    print("\nINFORME H2 DE LOS DESTINOS Y EL BALANCE (T24):\n  " + "\n  ".join(REPORT), file=sys.stderr)


def absolute(points: Any) -> np.ndarray:
    """Los puntos locales (m desde la esquina suroeste) como absolutos float64 ``(k, 2)``."""
    return np.asarray(points, dtype=np.float64).reshape(-1, 2) + np.array([WEST, SOUTH])


def local(points: np.ndarray) -> np.ndarray:
    return np.asarray(points, dtype=np.float64)[:, :2] - np.array([WEST, SOUTH])


def box_ring(box: tuple[float, float, float, float]) -> np.ndarray:
    """El anillo absoluto, cerrado y antihorario, del rectángulo local ``(oeste, sur, este, norte)``."""
    west, south, east, north = box
    return absolute([(west, south), (east, south), (east, north), (west, north), (west, south)])


def box_entity(box: tuple[float, float, float, float]) -> tuple[tuple[np.ndarray, ...], ...]:
    return ((box_ring(box),),)


def centers() -> tuple[np.ndarray, np.ndarray]:
    """Los centros de celda locales ``(x, y)`` de la ventana (la fila 0 es el norte)."""
    index = np.arange(CELLS, dtype=np.float64)
    return np.meshgrid(STEP_M * index + STEP_M / 2, SIZE_M - (STEP_M * index + STEP_M / 2))


def flat(z: float) -> np.ndarray:
    return np.full((CELLS, CELLS), z, dtype=np.float64)


def inside(box: tuple[float, float, float, float]) -> np.ndarray:
    """Las celdas con el centro dentro de la caja local."""
    x, y = centers()
    west, south, east, north = box
    return (x > west) & (x < east) & (y > south) & (y < north)


def valley_terrain() -> np.ndarray:
    """La vaguada de CE-031-05 (``dump_data.valley``) en la rejilla de 2 m: el eje ``z = 1000 + 0,04·y`` con laderas de 0,2 m/m cortadas por una meseta a 1.020 m, que desagua por el sur."""
    x, y = centers()
    return np.minimum(dd.VALLEY_BASE_M + dd.VALLEY_AXIS_SLOPE * y + dd.VALLEY_SIDE_SLOPE * np.abs(x - 200.0), dd.VALLEY_PLATEAU_M)


def drive(work: Any) -> Any:
    """Lo que devuelve un generador (su ``StopIteration.value``)."""
    while True:
        try:
            next(work)
        except StopIteration as stop:
            return stop.value


def drain(steps: Any) -> Any:
    """Los pasos de ``steps`` hasta el final: lo último que llevó un ``Progress`` en ``result``."""
    found = None
    for step in steps:
        found = step.result if step.result is not None else found
    return found


class DumpH2Test(unittest.TestCase):
    """La extensión habilitada una vez y el proyecto de los destinos, para toda la clase (las pruebas, en el orden de sus letras)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.made: dict[str, Any] = {}  # lo que una prueba deja a la siguiente
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        folder = Path(tempfile.mkdtemp(prefix="gb-h2-"))
        cls.addClassCleanup(remove_tree, folder)
        cls.folder = folder
        (folder / "proyectos").mkdir()
        (folder / "temporal").mkdir()
        for name, module in (("ps", "bl.scene.project_session"), ("session", "bl.ops.core_provenance"), ("res_ops", "bl.ops.res"), ("des_ops", "bl.ops.des"), ("i18n", "core.i18n"),
                             ("core_params", "core.params"), ("gis_store", "gis.store"), ("gis_vector", "gis.vector"), ("gis_raster", "gis.raster"), ("gis_grid", "gis.grid"),
                             ("operations", "core.provenance.operations"), ("recompute", "core.provenance.recompute"), ("contract", "core.provenance.contract"),
                             ("figures_mod", "core.provenance.figures"), ("freeze", "core.versions.freeze"), ("reproduce", "core.versions.reproduce"),
                             ("versions_store", "core.versions.store"), ("external", "core.datasets.external"), ("access", "gis.masks.access"),
                             ("cmodel", "core.constraints.model"), ("cstore", "core.constraints.store"), ("cprov", "core.constraints.provenance"),
                             ("dump_store", "design.dump_store"), ("dump_model", "design.dump_model"), ("stage_store", "design.dump_stage_store"), ("entities", "design.entities"),
                             ("entity_store", "design.entity_store"), ("entity_layer", "design.entity_layer"), ("dstore", "design.store"), ("dprov", "design.provenance"),
                             ("dsteps", "design.steps"), ("dmodel", "design.model"), ("dmessages", "design.messages"), ("surfaces", "design.surfaces"),
                             ("balance_store", "reserves.balance_store"), ("plan_store", "reserves.balance_plan_store"), ("bmodel", "reserves.balance_model"),
                             ("rplan", "reserves.plan_store"), ("materials", "reserves.materials"), ("rsurfaces", "reserves.surfaces"), ("params", "reserves.params"),
                             ("rprov", "reserves.provenance"), ("res_store", "reserves.store"), ("rmessages", "reserves.messages"), ("rtable", "reserves.table"),
                             ("advance_figures", "reserves.advance_figures"), ("gis_writer", "gis.geotiff.writer")):
            setattr(cls, name, _module(module))
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(WEST, SOUTH, WEST + SIZE_M, SOUTH + SIZE_M), grid_step_m=STEP_M))
        cls.project = core_project.create_project(folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = cls.versions_store.create_version(conn, cls.project, feature="destinos", title="Destinos y balance", reason=REASON)
            cls.v02, _revision = cls.versions_store.create_version(conn, cls.project, feature="plataforma", title="Plataforma", reason=REASON)
            cls.v03, _revision = cls.versions_store.create_version(conn, cls.project, feature="vaguada", title="Vaguada", reason=REASON)
            cls.v04, _revision = cls.versions_store.create_version(conn, cls.project, feature="ciclo", title="Ciclo con la 022", reason=REASON)
        cls.project.refresh_header()
        cls.versions = (cls.v01, cls.v02, cls.v03, cls.v04)
        contract = cls.contract
        contract.register_operation(contract.OperationDef(LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False))
        cls.addClassCleanup(contract.unregister_operation, LAYERS_TYPE)
        cls.declare_constraints()
        cls.declare_sectors()
        cls.write_terrains()
        cls.write_layers()
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        assert bpy.ops.geoblender.des_save_bench_profile(name=PROFILE_NAME, kind="ADOPTADO", source=SOURCE, decided_by=PERSON, reason=REASON, scope="PROJECT",
                                                          height="9", face="34", berm="5", anchor="1000") == {"FINISHED"}
        cls.compile_masks()

    # --- El proyecto -----------------------------------------------------------------------------------------------

    @classmethod
    def compile_masks(cls) -> None:
        """Compila y carga las máscaras de las cuatro versiones (cualquier cambio de un sector, una búsqueda o un parámetro las deja obsoletas)."""
        cls.masks = {}
        for version in cls.versions:
            assert bpy.ops.geoblender.core_set_active_version(version_uid=version.uid) == {"FINISHED"}
            assert bpy.ops.geoblender.gis_compile_constraints() == {"FINISHED"}
            cls.masks[version.uid] = cls.access.load_masks(cls.project, version.uid)
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}

    @classmethod
    def declare_constraints(cls) -> None:
        """El límite legal (2 m hacia dentro), el perímetro de actuación, un intocable y la balsa («sin relleno»), estos dos dentro de la segunda escombrera."""
        m, kinds, types = cls.cmodel, cls.cmodel.GeometryKind, cls.cmodel.ConstraintType

        def row(ctype: Any, name: str, box: tuple[float, float, float, float]) -> Any:
            return m.Constraint(uid=hashlib.sha256(name.encode()).hexdigest()[:32], code="", name=name, ctype=ctype, kind=kinds.POLYGON, parts=((box_ring(box),),), priority=0,
                                reason=f"{REASON}: {name}", decided_by=PERSON, decided_on=datetime.date(2026, 11, 29), decision_uid=None, intention_uid=None, source_input=None,
                                source_fid=None, layer=cls.cstore.layer_of(kinds.POLYGON), fid=0)

        rows = [row(types.LEGAL_LIMIT, "Concesión", (8.0, 8.0, 392.0, 392.0)), row(types.ACTION_PERIMETER, "Perímetro", (20.0, 20.0, 380.0, 380.0)),
                row(types.UNTOUCHABLE, "Elemento intocable", ROCK_BOX), row(types.NO_FILL, "Huerta", BALSA_BOX)]
        declaration = cls.cprov.ParamDeclaration(values={m.ConstraintParam.BUFFER_IN: 2.0, m.ConstraintParam.BUFFER_OUT: 0.0, m.ConstraintParam.ACTIVE: True}, source=SOURCE,
                                                 decided_by=PERSON, reason=REASON)
        cls.cprov.edit_constraints(cls.project, rows, params=declaration, srs_id=cls.project.record.crs_epsg)

    @classmethod
    def declare_sectors(cls) -> None:
        """Dos sectores (oeste y este) con la búsqueda de intocables cerrada."""
        boxes = {"Sector oeste": (0.0, 0.0, 200.0, 400.0), "Sector este": (200.0, 0.0, 400.0, 400.0)}
        sectors = tuple(cls.cmodel.Sector(f"sector{index}{'0' * 26}", f"sector_{index}", name, (box_ring(box),)) for index, (name, box) in enumerate(boxes.items(), start=1))
        handle = cls.operations.begin_operation(cls.project, "core.edit_constraints", settings={"count": 0}, executor="blender")
        with cls.project.write_transaction() as conn:
            cls.cstore.write_sectors(conn, sectors, srs_id=cls.project.record.crs_epsg)
            handle.complete(conn, outputs=cls.cstore.dataset_specs(crs_epsg=cls.project.record.crs_epsg), message="Sectores de prueba")
        for sector in sectors:
            handle = cls.operations.begin_operation(cls.project, "core.edit_constraints", settings={"count": 0}, executor="blender")
            record = cls.cmodel.SearchRecord(hashlib.sha256(sector.code.encode()).hexdigest()[:32], handle.uid, sector.code, cls.cstore.sector_sha256(sector), 25.0, PERSON,
                                             "2026-11-29T10:00:00Z")
            with cls.project.write_transaction() as conn:
                cls.cstore.append_search(conn, record, ())
                handle.complete(conn, outputs=cls.cstore.dataset_specs(crs_epsg=cls.project.record.crs_epsg), message="Búsqueda de prueba")

    @classmethod
    def write_grid(cls, name: str, values: np.ndarray) -> str:
        """Una rejilla del proyecto con ``values``; el nombre de su dato."""
        record = cls.project.record
        grid = cls.gis_grid.project_grid(record.window, float(record.grid_step_m))
        crs, vertical = cls.gis_store.project_references(cls.project)
        handle = cls.operations.begin_operation(cls.project, _module("gis.provenance").RESAMPLE, settings={"nombre": name}, executor="blender")
        library, library_version = _module("gis.crs").crs_library()
        with cls.gis_store.ResultWriter(cls.project, handle) as out:
            out.raster(name, cls.gis_raster.Raster(grid, values, crs, vertical))
            records = out.commit(software={library: library_version}, message=REASON)
        return str(records[0].name)

    @classmethod
    def write_terrains(cls) -> None:
        """Los terrenos: de cada superficie parte **una sola** entidad, así que cada cadena tiene el suyo; los dos apoyos del relleno de hueco (``feb`` sin excavar, ``ene`` rebajado a 960 m) y la vaguada."""
        cls.terrain: dict[str, str] = {}
        for label, values in (("llano_a", flat(GROUND)), ("llano_c", flat(GROUND)), ("hueco_feb", flat(GROUND)), ("hueco_ene", flat(LOWER)), ("llano_p", flat(GROUND)),
                              ("vaguada", valley_terrain()), ("llano_ciclo", flat(GROUND)), ("ciclo_feb", flat(GROUND)), ("ciclo_ene", flat(LOWER))):
            cls.terrain[label] = cls.write_grid(f"h2 {label}", values)

    @classmethod
    def write_layer(cls, name: str, kind: str, entities: tuple[Any, ...], columns: tuple[tuple[str, str], ...], rows: tuple[tuple[Any, ...], ...]) -> None:
        """Una capa de entidades del proyecto (``gis_fea_…``) con los campos ``columns`` (nombre y tipo SQL) y los valores de ``rows``, como la deja la 006."""
        vector, datasets, builtin = cls.gis_vector, _module("core.datasets"), _module("core.content.builtin")
        srs = int(cls.project.record.crs_epsg)
        fields = tuple(vector.FieldColumn(field, field.lower(), sql) for field, sql in columns)
        values = {item.column: tuple(row[index] for row in rows) for index, item in enumerate(fields)}
        found = vector.FeatureLayer(kind, tuple(range(1, len(entities) + 1)), entities, fields, values)
        table_rows = cls.gis_store.feature_rows(found, srs)
        names = ", ".join(f'"{item.column}" {item.sql_type}' for item in fields)
        marks = ", ".join("?" for _ in range(len(fields) + 2))
        handle = cls.operations.begin_operation(cls.project, LAYERS_TYPE, settings={"name": name}, executor="blender")
        with cls.project.write_transaction() as conn:
            conn.execute(f'CREATE TABLE "{name}" (fid INTEGER PRIMARY KEY NOT NULL, geom {found.geometry_type}, {names})')
            conn.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier, description, srs_id) VALUES (?, 'features', ?, '', ?)", (name, name, srs))
            conn.execute("INSERT INTO gpkg_geometry_columns (table_name, column_name, geometry_type_name, srs_id, z, m) VALUES (?, 'geom', ?, ?, 0, 0)", (name, found.geometry_type, srs))
            conn.executemany(f'INSERT INTO "{name}" VALUES ({marks})', table_rows)
            handle.complete(conn, outputs=(datasets.DatasetSpec(name, "gis", "vector", datasets.Store.GPKG, name, reader=builtin.GPKG_LAYER.id, role="features", crs_epsg=srs,
                                                                input_uid=None, immutable=False),), message="Capa de prueba del hito H2")

    @classmethod
    def write_layers(cls) -> None:
        """Una capa de perímetros por destino (cambiar la geometría de una **no** toca las demás), la capa del lazo (un perímetro que se corta) y la línea de la plataforma."""
        name = (("nombre", "TEXT"),)
        for layer, label, box in ((D1_LAYER, NAME_A, D1_BOX), (D2_LAYER, NAME_B, D2_BOX), (HOLE_LAYER, NAME_HOLE, HOLE_BOX), (PLATFORM_DUMP_LAYER, "Escombrera sobre la plataforma", PLATFORM_BOX),
                                  (VALLEY_LAYER, "Escombrera de la vaguada", VALLEY_BOX), (CYCLE_LAYER, "Relleno del ciclo", HOLE_BOX)):
            cls.write_layer(layer, "polygon", (box_entity(box),), name, ((label,),))
        bowtie = absolute([(150.0, 150.0), (250.0, 250.0), (250.0, 150.0), (150.0, 250.0), (150.0, 150.0)])
        cls.write_layer(BOWTIE_LAYER, "polygon", (((bowtie,),),), name, (("Lazo",),))
        line = ((absolute([(160.0, 200.0), (240.0, 200.0)]),),)
        cls.write_layer(PLATFORM_LAYER, "line", (line,), (("nombre", "TEXT"), ("ancho", "DOUBLE"), ("cota_inicial", "DOUBLE"), ("pendiente", "DOUBLE")),
                        (("Plataforma bajo la escombrera", 10.0, GROUND + 1.0, 0.0),))

    # --- Ayudas ----------------------------------------------------------------------------------------------------

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def rows(self, sql: str, *args: Any) -> list[tuple[Any, ...]]:
        with self.project.read() as conn:
            return conn.execute(sql, args).fetchall()

    def digest(self) -> str:
        """La huella de **todo** lo que hay bajo la carpeta del proyecto (nombre y contenido de cada fichero, salvo la caché): idéntica antes y después de lo que no escribe nada."""
        digest = hashlib.sha256()
        base = Path(self.project.root)
        for path in sorted(item for item in base.rglob("*") if item.is_file() and "cache" not in item.relative_to(base).parts):
            digest.update(path.relative_to(base).as_posix().encode("utf-8"))
            digest.update(path.read_bytes())
        return digest.hexdigest()

    def state(self) -> tuple[Any, ...]:
        """Todo lo que podría escribir un cálculo: la huella de los ficheros y, aparte, lo que se vería (operaciones, datos y parámetros)."""
        return (self.digest(), self.rows("SELECT uid, status FROM gb_operation ORDER BY rowid"), self.rows("SELECT uid, status, content_sha256 FROM gb_dataset ORDER BY rowid"),
                self.rows("SELECT key, scope, value FROM gb_parameter ORDER BY rowid"))

    def sha(self, name: str) -> str:
        """El hash de contenido del dato vigente ``name`` (el de la versión que lo tenga, el primero si hay varios)."""
        return str(self.rows("SELECT content_sha256 FROM gb_dataset WHERE name = ? AND status = 'current' ORDER BY rowid", name)[0][0])

    def operation_uid(self, code: str, version: Any = None) -> str:
        """La operación vigente de la entidad ``code`` de la versión (V01 por defecto)."""
        entry = self.entities.registry(self.project, (version or self.v01).uid).get(code)
        assert entry is not None and entry.operation_uid is not None, code
        return str(entry.operation_uid)

    def current_of(self, op_type: str, **where: Any) -> str:
        """La única operación ``op_type`` hecha y sin sustituir cuyos ajustes tienen esos valores."""
        found = [uid for (uid, settings) in self.rows("SELECT uid, settings FROM gb_operation WHERE op_type = ? AND status = 'done' AND superseded_by IS NULL ORDER BY rowid", op_type)
                 if all(json.loads(settings).get(key) == value for key, value in where.items())]
        self.assertEqual(len(found), 1, (op_type, where, found))
        return str(found[0])

    def current_balance(self, code: str = CODE) -> str:
        return self.current_of(self.rprov.BALANCE, code=code)

    def current_stage(self) -> str:
        return self.current_of(self.dprov.DUMP_STAGE, name=STAGE)

    def outputs(self, uid: str) -> list[tuple[str, str, str]]:
        """Lo que escribió la operación ``uid``: ``(nombre, ubicación, papel)`` de cada dato, en su orden."""
        return [tuple(row) for row in self.rows("SELECT d.name, d.locator, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid "
                                                "WHERE io.operation_uid = ? AND io.direction = 'out' AND io.item_kind = 'dataset' ORDER BY io.fid", uid)]

    def inputs(self, uid: str) -> list[tuple[str, str]]:
        return [(name, role) for name, role in self.rows("SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? "
                                                         "AND io.direction = 'in' AND io.item_kind = 'dataset' ORDER BY io.fid", uid)]

    def hashes_of(self, uid: str) -> list[str]:
        return [str(row[0]) for row in self.rows("SELECT d.content_sha256 FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? "
                                                 "AND io.direction = 'out' AND io.item_kind = 'dataset' ORDER BY io.fid", uid)]

    def figures_of(self, uid: str) -> dict[tuple[str, str], float]:
        return {(key, self.figures_mod.scope_json(json.loads(scope))): value for key, scope, value in self.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", uid)}

    def supersedes(self, uid: str) -> list[tuple[Any, ...]]:
        return self.rows("SELECT supersedes_uid, status FROM gb_operation WHERE uid = ?", uid)

    def message_of(self, uid: str) -> str:
        return str(self.rows("SELECT message FROM gb_operation WHERE uid = ?", uid)[0][0])

    def settings_of(self, uid: str) -> dict[str, Any]:
        return dict(json.loads(self.rows("SELECT settings FROM gb_operation WHERE uid = ?", uid)[0][0]))

    def op_type_of(self, uid: str) -> str:
        return str(self.rows("SELECT op_type FROM gb_operation WHERE uid = ?", uid)[0][0])

    def stale_causes(self, uid: str) -> set[tuple[str, str]]:
        """Por qué está obsoleta la operación ``uid`` (la caché ``gb_stale`` de la 008): cada causa con su clase y lo que cambió por su nombre."""
        found: set[tuple[str, str]] = set()
        for cause, subject in self.rows("SELECT cause_kind, subject_uid FROM gb_stale WHERE item_kind = 'operation' AND item_uid = ?", uid):
            named = self.rows("SELECT key FROM gb_parameter WHERE uid = ? UNION ALL SELECT name FROM gb_dataset WHERE uid = ?", subject, subject)
            found.add((cause, subject if not named else named[0][0]))
        return found

    def graph_stale(self) -> list[str]:
        """Las operaciones **vigentes** (hechas y sin sustituir) obsoletas: lo que ve «Recalcular lo obsoleto»."""
        return [uid for (uid,) in self.rows("SELECT uid FROM gb_operation WHERE status = 'done' AND superseded_by IS NULL AND op_type NOT LIKE 'core.external_edit%'") if self.stale_causes(uid)]

    def recompute_plan(self) -> list[tuple[str, ...]]:
        """Lo que haría «Recalcular lo obsoleto»: los tipos de cada unidad, en su orden."""
        with self.project.read() as conn:
            _planner, plan = self.recompute._plan(self.recompute.load_graph(conn), self.recompute.SCOPE_ALL, None)  # noqa: SLF001
        return [tuple(unit.op_types) for unit in plan.units if tuple(unit.op_types) != (self.dprov.ENTITY_LAYER,)]  # la capa de entidades (015) se rehace sola con lo que cambia: no se cuenta

    def run_queued(self, work: Any) -> Any:
        """Los pasos de ``work`` con lo que registra la extensión (cada recálculo, en la cola de su módulo: en ``blender -b`` la mueven ``des_tick`` y ``res_tick``): su último resultado."""
        outcome = None
        for _ in range(50_000):
            try:
                step = next(work)
            except StopIteration:
                break
            self.res_ops.res_tick()
            self.des_ops.des_tick()
            outcome = step.result if step.result is not None else outcome
        else:
            self.fail("el recálculo no acaba")
        self.assertEqual((self.res_ops.pending_runs(), self.des_ops.pending_runs()), ([], []))
        return outcome

    def recompute_all(self) -> list[str]:
        """«Recalcular lo obsoleto» (una pasada) con lo que registra la extensión: las operaciones nuevas, en su orden."""
        outcome = self.run_queued(self.recompute.recompute_steps(self.project))
        self.assertEqual([result.status for result in outcome.results], [self.recompute.UnitStatus.DONE] * len(outcome.results), [result for result in outcome.results])
        self.last_results = outcome.results
        return [str(uid) for result in outcome.results for uid in result.operations if self.op_type_of(str(uid)) != self.dprov.ENTITY_LAYER]

    def stale_report(self) -> list[tuple[str, set[tuple[str, str]]]]:
        return [(self.op_type_of(uid), self.stale_causes(uid)) for uid in self.graph_stale()]

    def settle(self) -> Any:
        """«Recalcular lo obsoleto» de una vez (varias pasadas, con tope): lo que pulsa la persona."""
        return self.run_queued(self.recompute.recompute_settled_steps(self.project))

    def change(self, key: str, value: Any, *, version: Any = None, reason: str = "Se cambia un valor de la prueba", kind: str | None = None) -> None:
        options: dict[str, Any] = {} if kind is None else {"kind": kind}
        with self.project.write_transaction() as conn:
            self.core_params.ParameterStore(self.project).change(conn, key, value=value, source=SOURCE, source_kind="person", decided_by=PERSON, reason=reason,
                                                                 version=None if version is None else version.uid, **options)

    @staticmethod
    def dump_key(code: str, name: str) -> str:
        return f"des.dump.{code.lower().replace('-', '_')}.{name}"

    def swell_key(self, unit: str) -> str:
        return str(self.params.swell_key(unit))

    # --- Los destinos -----------------------------------------------------------------------------------------------

    def request(self, name: str, **changes: Any) -> Any:
        base: dict[str, Any] = dict(layer=D1_LAYER, kind="exterior", profile=PROFILE, priority=1, spill_m=0.0, closing="capacity", metric="exact", start=self.terrain["llano_a"])
        base.update(changes)
        return self.dump_store.DumpRequest(name, **base)

    def calculate(self, asked: Any, version: Any = None, **options: Any) -> tuple[Any, Any]:
        """Prepara y calcula ``asked`` (nada se escribe): ``(lo preparado, el cálculo)``."""
        version = version or self.v01
        prepared = self.dump_store.prepare_dump(self.project, asked, version=version.uid, masks=self.masks[version.uid], **options)
        return prepared, self.dump_store.compute(prepared.job)

    def create(self, asked: Any, prepared: Any, outcome: Any, version: Any = None) -> Any:
        """«Crear»: la operación del destino en la versión (V01 por defecto)."""
        with self.dstore.DesignWriter(self.project, self.dprov.DUMP, asked.name, version=(version or self.v01).uid) as writer:
            return self.dump_store.create_dump(self.project, writer, prepared, outcome, decided_by=PERSON)

    def read_surface(self, name: str, version: Any = None) -> np.ndarray:
        """Las cotas de la rejilla ``name`` (con sus ``NaN``)."""
        return np.asarray(drive(self.surfaces.read_surface_steps(self.project, name, version_uid=(version or self.v01).uid)).values)

    def dump_surface(self, name: str, version: Any = None) -> np.ndarray:
        return self.read_surface(self.dprov.dataset_name(self.dprov.ENTITY_SURFACE_GRID, name), version)

    def table(self, name: str, family: str, version: str = "V01") -> list[tuple[Any, ...]]:
        names = [column.name for column in self.dstore.columns_of(self.dprov.DUMP, family)]
        return [tuple(row) for row in self.rows(f'SELECT {", ".join(names)} FROM "{self.dprov.dataset_locator(family, name, version)}" ORDER BY fid')]

    def card(self, code: str, language: str = "es", version: Any = None) -> list[tuple[str, str, bool, str]]:
        """La ficha de la barra N de la entidad ``code`` (``bl.ui.des_panels.entity_card``: lo que lee de lo guardado, en una instantánea de lectura) como ``(tipo de fila, texto, alerta, uid)``, en ``language``."""
        panels = _module("bl.ui.des_panels")
        self.i18n.set_language(language)
        self.addCleanup(self.i18n.set_language, "es")
        with self.project.read() as conn:
            conn.execute("BEGIN")
            try:
                found = panels.entity_card(self.project, (version or self.v01).uid, code, conn=conn)
            finally:
                conn.execute("ROLLBACK")
        self.assertIsNotNone(found, code)
        return [(line.kind, line.text, line.alert, line.uid) for line in (*found.lines, *found.figures)]

    def card_state(self, code: str) -> list[str]:
        """Las líneas de estado **obsoleto** de la entidad ``code`` (la primera de su ficha, en alerta, que no es la del balance): vacía si la entidad está al día."""
        lines = self.card(code)
        return [text for kind, text, alert, _uid in lines[:1] if alert and kind == _module("bl.ui.des_panels").ROW_FIELD]

    # --- a: E1, la escombrera de 200 m -------------------------------------------------------------------------------

    def test_a_e1_the_square_dump_gives_the_analytic_volume_and_its_capacity_curve(self) -> None:
        """E1, CE-031-01, RF-031-01, RF-031-03, RF-031-04, RF-031-19, RF-031-20, RF-015-02, D-4: la escombrera cuadrada de 200 m sobre terreno llano (h = 9 m, α = 34°, B = 5 m: valores de prueba), con
        celdas de 2 m, da el volumen analítico de sus bancos (los troncos de pirámide) y su curva de capacidad por cota a ≤ 0,1 %, **sin escribir nada al calcular**; «Crear» deja **una** operación con sus cinco
        datos, la superficie igual al apoyo fuera del perímetro, sus cifras CALCULADO con el ámbito del destino, su fila de la capa de entidades con tipo, prioridad y capacidad y **ninguna restricción declarada**;
        la capa de perímetros y el terreno no cambian (hash)."""
        asked = self.request(NAME_A)
        inputs_before = {name: self.sha(name) for name in (D1_LAYER, self.terrain["llano_a"])}
        before = self.state()
        started = time.perf_counter()
        prepared, outcome = self.calculate(asked)
        REPORT.append(f"E1: preparar y calcular la escombrera de 200 m (celdas de 2 m): {time.perf_counter() - started:.2f} s")
        self.assertEqual(self.state(), before, "calcular no escribe nada")
        wanted = dd.frusta_volume(200.0, dd.PROFILE, None)
        self.assertAlmostEqual(wanted, 603879.05, delta=0.01)
        found = {figure.key: figure.value for figure in outcome.figures}
        self.assertLessEqual(abs(found["des.dump_volume_m3"] / wanted - 1.0), TOLERANCE, f"{(found['des.dump_volume_m3'] / wanted - 1.0) * 100:+.4f} %")
        self.assertEqual(found["des.dump_capacity_m3"], outcome.capacity_m3)
        curve = dd.capacity_curve(200.0, dd.PROFILE)
        self.assertEqual([round(point.level_m, 9) for point in outcome.curve], [round(row.crown_m, 9) for row in curve])
        for point, row in zip(outcome.curve, curve, strict=True):
            self.assertLessEqual(abs(point.volume_m3 / row.volume_m3 - 1.0), TOLERANCE, point.level_m)
            self.assertGreater(point.area_m2, 0.0)
        self.assertEqual([point.volume_m3 for point in outcome.curve], sorted(point.volume_m3 for point in outcome.curve))
        stored = self.create(asked, prepared, outcome)
        uid = str(stored.handle.uid)
        self.assertEqual(self.rows("SELECT op_type, scope, status FROM gb_operation WHERE uid = ?", uid), [(self.dprov.DUMP, "version", "done")])
        names = [self.dprov.dataset_name(family, FIRST if family in (self.dprov.DUMP_CAPACITY_TABLE, self.dprov.DUMP_FINDINGS_TABLE) else NAME_A)
                 for family in (self.dprov.ENTITY_SURFACE_GRID, self.dprov.ENTITY_TABLE, self.dprov.DUMP_CAPACITY_TABLE, self.dprov.DUMP_FINDINGS_TABLE, self.dprov.ENTITY_REPORT_TABLE)]
        self.assertEqual([row[0] for row in self.outputs(uid)], names)
        self.assertEqual([row[2] for row in self.outputs(uid)], ["entity_surface", "entity", "dump_capacity", "dump_findings", "entity_report"])
        surface = self.dump_surface(NAME_A)
        support = np.full(surface.shape, GROUND)
        perimeter = inside(D1_BOX)
        self.assertTrue(np.array_equal(surface[~perimeter], support[~perimeter]), "fuera del perímetro, la superficie es el apoyo bit a bit")
        self.assertGreaterEqual(float((surface - support).min()), -1.0e-9, "no corta el apoyo")
        volume = math.fsum((surface - support).ravel().tolist()) * CELL_M2
        self.assertLessEqual(abs(volume / wanted - 1.0), TOLERANCE)
        self.assertAlmostEqual(float(surface.max()) - GROUND, found["des.dump_height_max_m"], places=6)
        self.assertEqual(self.table(FIRST, self.dprov.DUMP_CAPACITY_TABLE), self.dump_store.dump_capacity_rows(outcome))
        figures = self.figures_of(uid)
        self.assertEqual(figures[("des.dump_capacity_m3", self.figures_mod.scope_json({"dump": FIRST}))], outcome.capacity_m3)
        self.assertEqual({row[0] for row in self.rows("SELECT DISTINCT kind FROM gb_figure WHERE operation_uid = ?", uid)}, {"CALCULADO"})
        registry = self.entities.registry(self.project, self.v01.uid)
        entry = registry.get(FIRST)
        self.assertEqual((entry.record.kind, entry.record.state, entry.record.name), (self.entities.EntityKind.DUMP, self.entities.EntityState.CURRENT, NAME_A))
        drain(self.entity_store.entity_layer_steps(self.project, self.v01.uid))
        with self.project.read() as conn:
            self.assertFalse(self.entity_store.layer_pending(self.project, conn, self.v01.uid))
            layer = {item.code: item for item in self.entity_layer.read_entity_layer(conn, "des_enl_v01")}
        row = layer[FIRST]
        self.assertEqual((row.kind, row.priority, row.name), (self.entities.EntityKind.DUMP, 1, NAME_A))
        self.assertEqual(row.capacity_m3, outcome.capacity_m3)
        self.assertEqual((row.volume_m3, row.area_m2), (found["des.dump_volume_m3"], found["des.dump_area_m2"]))
        self.assertEqual(self.rows("SELECT count(*) FROM gb_operation WHERE op_type = ?", self.dprov.DECLARE_CONSTRAINTS), [(0,)], "un destino no declara restricciones (D-4)")
        self.assertEqual({name: self.sha(name) for name in inputs_before}, inputs_before, "la capa y el terreno no cambian")
        self.assertEqual(self.settings_of(uid), {"name": NAME_A, "code": FIRST, "fields": {"name_field": None, "group": NAME_A}})
        type(self).made["first"] = (prepared, outcome, uid)
        REPORT.append(f"CE-031-01: volumen {found['des.dump_volume_m3']:,.1f} m³ frente a {wanted:,.1f} m³ ({(found['des.dump_volume_m3'] / wanted - 1.0):+.4%}); capacidad {outcome.capacity_m3:,.1f} m³")

    # --- b: los rechazos y los topes ----------------------------------------------------------------------------------

    def test_b_what_is_not_valid_is_refused_with_the_layer_the_dump_the_field_and_the_value_and_a_cap_asks_for_confirmation(self) -> None:
        """RF-031-02, RF-031-06, RF-015-08: un perímetro que se corta y una prioridad repetida se rechazan con la capa, el destino, el campo y el valor, sin elegir ninguno por la persona y **sin escribir
        nada**; el tope de área superado avisa con la cifra y el tope y pide confirmación: sin ella no se crea (nada escrito), con ella sí cabe (los ajustes dicen quién, cuándo y por qué)."""
        before = self.state()
        with self.assertRaises(self.dmessages.DesignError) as caught:
            self.calculate(self.request("Lazo", layer=BOWTIE_LAYER, start="entity:DMP-001", priority=2))
        self.assertEqual(caught.exception.code, "des.dump_perimeter_cut")
        self.assertEqual((caught.exception.values["layer"], caught.exception.values["dump"]), (BOWTIE_LAYER, "Lazo"))
        self.assertTrue(caught.exception.field.startswith("des.dump.dmp_"), caught.exception.field)
        self.assertIn("value", caught.exception.values)
        with self.assertRaises(self.dmessages.DesignError) as repeated:
            self.calculate(self.request(NAME_B, layer=D2_LAYER, start="entity:DMP-001", priority=1))
        self.assertEqual(repeated.exception.code, "des.dump_priority_repeated")
        self.assertEqual((repeated.exception.field, repeated.exception.value), ("des.dump.dmp_002.priority", 1))
        for error in (caught.exception, repeated.exception):
            for language in ("es", "en"):
                self.assertNotIn("{", error.text_in(language))
        self.assertEqual(self.state(), before, "un rechazo no escribe nada")
        asked = self.request(NAME_B, layer=D2_LAYER, start="entity:DMP-001", priority=2, max_area_m2=1000.0)
        prepared, outcome = self.calculate(asked)
        found = self.dump_store.pending_confirmations(outcome, prepared.job)
        self.assertEqual([item.code for item in found], ["des.dump_cap_area"])
        self.assertEqual(found[0].limit, 1000.0)
        self.assertGreater(found[0].value, 1000.0)
        before = self.state()
        with self.dstore.DesignWriter(self.project, self.dprov.DUMP, asked.name, version=self.v01.uid) as writer, self.assertRaises(ValueError) as unconfirmed:
            self.dump_store.create_dump(self.project, writer, prepared, outcome, decided_by=PERSON)
        self.assertIn("des.dump_cap_area", str(unconfirmed.exception))
        self.assertEqual(self.state(), before, "un tope sin confirmar no deja nada")
        confirmations = self.dump_store.confirm_caps(found, decided_by=PERSON, reason="El perímetro es el del proyecto", decided_on="2026-11-29T10:00:00Z")
        self.assertEqual(self.dump_store.check_confirmed(outcome, confirmations), confirmations)

    # --- c: cancelar --------------------------------------------------------------------------------------------------

    def test_c_closing_the_steps_halfway_leaves_nothing_in_the_project(self) -> None:
        """RF-031-23, RF-015-29, principio 7: cerrar el cálculo a mitad (con su primer paso hecho) y cerrar «Crear» a mitad no dejan **nada** en el proyecto (ni una operación, un dato, un parámetro o un fichero) y
        el cálculo entero, por pasos de ≤ 0,2 s, da lo mismo que de una vez."""
        asked = self.request(NAME_B, layer=D2_LAYER, start="entity:DMP-001", priority=2)
        before = self.state()
        prepared = self.dump_store.prepare_dump(self.project, asked, version=self.v01.uid, masks=self.masks[self.v01.uid])
        work = self.dump_store.compute_steps(prepared.job)
        next(work)
        next(work)
        work.close()
        self.assertEqual(self.state(), before, "calcular a mitad no escribe nada")
        longest, count, last = 0.0, 0, None
        steps = self.dump_store.compute_steps(prepared.job)
        while True:
            began = time.perf_counter()
            try:
                last = next(steps)
            except StopIteration:
                break
            longest = max(longest, time.perf_counter() - began)
            count += 1
        outcome = last.result
        self.assertGreater(count, 3)
        self.assertLessEqual(longest, 0.2, f"un paso tardó {longest:.3f} s")
        once = self.dump_store.compute(prepared.job)
        self.assertEqual((outcome.capacity_m3, [(point.level_m, point.volume_m3) for point in outcome.curve]), (once.capacity_m3, [(point.level_m, point.volume_m3) for point in once.curve]))
        self.assertTrue(np.array_equal(outcome.surface, once.surface))
        with self.dstore.DesignWriter(self.project, self.dprov.DUMP, asked.name, version=self.v01.uid) as writer:
            work = self.dump_store.create_dump_steps(self.project, writer, prepared, outcome, decided_by=PERSON)
            next(work)
            next(work)
            work.close()
        self.assertEqual(self.state(), before, "cerrar «Crear» a mitad no deja nada")
        self.assertEqual(self.rows("SELECT count(*) FROM gb_operation WHERE op_type = ?", self.dprov.DUMP), [(1,)])
        type(self).made["second"] = (asked, prepared, outcome)
        REPORT.append(f"RF-031-23: el cálculo de la segunda escombrera, {count} pasos; el más largo, {longest:.3f} s")

    # --- d: E4, la balsa y el intocable --------------------------------------------------------------------------------

    def test_d_e4_the_balsa_and_the_untouchable_inside_the_perimeter_keep_zero_cubic_metres_and_their_lost_capacity_has_its_place(self) -> None:
        """E4, CE-031-05, RF-031-07, RF-015-04, RF-031-19: la segunda escombrera, encadenada a la primera (parte de su superficie entera), con la balsa «sin relleno» y un intocable dentro de su perímetro: las
        celdas de las dos zonas quedan **iguales al apoyo (0 m³)**, el área que le quitan es la de cada caja, su capacidad perdida y su lugar salen en los hallazgos y en la tabla de hallazgos, y la capacidad es
        menor que la de la misma escombrera sin zonas."""
        asked, prepared, outcome = self.made["second"]
        stored = self.create(asked, prepared, outcome)
        uid = str(stored.handle.uid)
        self.assertEqual(prepared.code, SECOND)
        self.assertEqual([item.code for item in self.entities.chain_of(self.entities.registry(self.project, self.v01.uid).records, FIRST)], [FIRST, SECOND])
        self.assertIn((self.dprov.dataset_name(self.dprov.ENTITY_SURFACE_GRID, NAME_A), "surface"), self.inputs(uid))
        surface, support = self.dump_surface(NAME_B), self.dump_surface(NAME_A)
        for label, box in (("la balsa", BALSA_BOX), ("el intocable", ROCK_BOX)):
            cells = inside(box)
            self.assertTrue(cells.any())
            self.assertTrue(np.array_equal(surface[cells], support[cells]), f"{label}: 0 m³, la superficie es el apoyo")
        self.assertTrue(np.array_equal(surface[~inside(D2_BOX)], support[~inside(D2_BOX)]), "fuera del perímetro, nada")
        self.assertGreater(float((surface - support)[inside(D2_BOX)].max()), 10.0, "el resto del perímetro sí se rellena")
        lost = sorted(outcome.lost, key=lambda item: item.area_m2)
        self.assertEqual([item.area_m2 for item in lost], [float(inside(ROCK_BOX).sum()) * CELL_M2, float(inside(BALSA_BOX).sum()) * CELL_M2])
        self.assertEqual([item.area_m2 for item in lost], [144.0, 1600.0])
        self.assertTrue(all(item.alone_m3 > 0.0 for item in lost))
        self.assertTrue(all(WEST + D2_BOX[0] <= item.place[0] <= WEST + D2_BOX[2] and SOUTH + D2_BOX[1] <= item.place[1] <= SOUTH + D2_BOX[3] for item in lost), "su lugar, dentro del perímetro")
        rows = [row for row in self.table(SECOND, self.dprov.DUMP_FINDINGS_TABLE) if row[0] == "des.dump_lost_zone"]
        self.assertEqual(len(rows), 2)
        figures = {key: value for (key, _scope), value in self.figures_of(uid).items()}
        self.assertEqual(figures["des.dump_lost_area_m2"], 1744.0)
        self.assertEqual(figures["des.dump_depressions"], float(len(outcome.depressions)))
        for depression in outcome.depressions:
            REPORT.append(f"  depresión de la escombrera B: {depression.volume_m3:,.1f} m³, {depression.area_m2:,.0f} m², desborde {depression.spill_level_m:,.2f} m, lugar {local(np.array([depression.place])).round(1).tolist()}")
        self.assertGreater(figures["des.dump_lost_m3"], 0.0)
        self.assertEqual(self.rows("SELECT count(*) FROM gb_operation WHERE op_type = ?", self.dprov.DECLARE_CONSTRAINTS), [(0,)], "un destino no declara restricciones (D-4)")
        side = D2_BOX[2] - D2_BOX[0]
        self.assertLess(outcome.capacity_m3, dd.frusta_volume(min(side, D2_BOX[3] - D2_BOX[1]), dd.PROFILE, None) * 2.0, "la capacidad cabe en el perímetro menos lo que quitan las zonas")
        REPORT.append(f"CE-031-05 (zonas): la balsa y el intocable con 0 m³; área perdida {figures['des.dump_lost_area_m2']:,.0f} m², capacidad perdida {figures['des.dump_lost_m3']:,.1f} m³")
        self.check_card_of_the_second_dump(figures, len(outcome.depressions))

    def check_card_of_the_second_dump(self, figures: dict[str, float], depressions: int) -> None:
        """T26, UI-08, UI-25 (hallazgo 2 del H2; lo que cubre, lo cita la prueba ``d``): la ficha de la segunda escombrera, **leída del proyecto**: su prioridad y su cierre, las cifras CALCULADO, lo que la balsa y
        el intocable le quitan, **su depresión con la causa** (la zona rodeada de relleno), y **cada hallazgo en alerta y con su «Ir a» dentro del perímetro**; sin ninguna clave interna."""
        panels = _module("bl.ui.des_panels")
        lines = self.card(SECOND)
        texts = [text for _kind, text, _alert, _uid in lines]
        self.assertIn("Destino del estéril", texts)
        self.assertTrue(any(text.startswith("Tipo «Escombrera exterior» · prioridad 2 (1 se rellena primero)") for text in texts), texts[:12])
        self.assertIn("Cierre: a la capacidad máxima [ADO]", texts)
        self.assertTrue(any(text.startswith("Cierre del destino: A la capacidad máxima [ADO]") for text in texts), "el parámetro del cierre, con su nombre y no con su clave")
        self.assertFalse(any(": capacity " in text or ": exterior " in text or ": hole " in text for text in texts), "ninguna clave de lista cerrada a la vista (UI-08)")
        self.assertTrue(any(text.startswith("Volumen ") and text.endswith("[CAL]") for text in texts))
        self.assertTrue(any(text.startswith(f"Las restricciones le quitan {self.i18n.format_number(figures['des.dump_lost_area_m2'], 0)} m² de perímetro") for text in texts), texts)
        self.assertGreater(depressions, 0, "la escombrera con zonas rodeadas de relleno crea una depresión (hallazgo 2)")
        cause = [alert for _kind, text, alert, _uid in lines if "causa probable de las depresiones" in text]
        self.assertEqual(cause, [True], "la ficha dice la causa de la depresión, en alerta")
        self.assertTrue(any("no añade ningún desagüe ni corrige la superficie" in text for text in texts))
        placed = [line for line in lines if line[0] == panels.ROW_PLACE]
        self.assertGreaterEqual(len(placed), 3, "las dos zonas y la depresión, cada una con su «Ir a»")
        self.assertTrue(all(alert for _kind, _text, alert, _uid in placed))
        for _kind, _text, _alert, uid in placed:
            x, y, radius = (float(part) for part in uid.split(";"))
            self.assertTrue(WEST + D2_BOX[0] <= x <= WEST + D2_BOX[2] and SOUTH + D2_BOX[1] <= y <= SOUTH + D2_BOX[3], "el «Ir a» lleva a un lugar dentro del perímetro")
            self.assertGreater(radius, 0.0)
        self.assertEqual(len([text for text in texts if text.startswith("Hallazgos (")]), 1)
        for text in texts:
            self.assertNotRegex(text, r"\b(?:des|res|gis|core)\.[a-z_]+(?:\.[A-Za-z0-9_-]+)*\b", f"una clave interna a la vista (UI-08): {text}")
            self.assertNotIn("{", text)
        english = [text for _kind, text, _alert, _uid in self.card(SECOND, "en")]
        self.assertIn("Waste dump", english)
        self.assertTrue(any(text.startswith("Type «Exterior waste dump» · priority 2 (1 is filled first)") for text in english), english[:12])
        REPORT.append("T26: la ficha de la escombrera B dice sus zonas, su depresión con la causa y %d «Ir a» dentro del perímetro" % len(placed))
        REPORT.extend("    " + text[:260] for _kind, text, _alert, _uid in placed)
        type(self).made["card_second"] = texts

    # --- e: el relleno de hueco ---------------------------------------------------------------------------------------

    def test_e_a_hole_fill_has_zero_capacity_before_it_is_dug_and_its_own_capacity_each_period(self) -> None:
        """RF-031-18, RF-031-19, RF-015-08: el relleno de hueco de dos periodos (``feb`` sin excavar y ``ene`` rebajado a 960 m, valores de prueba) guarda el apoyo de cada periodo como parámetro de la versión, tiene
        capacidad cero antes de excavar y la suya al final de ``ene`` (menos que el prisma del hueco), una cifra de capacidad por periodo y la curva con el periodo en cada punto."""
        asked = self.request(NAME_HOLE, layer=HOLE_LAYER, kind="hole", start=self.terrain["llano_c"], priority=3, max_crown_m=GROUND,
                             period_supports=(("feb", self.terrain["hueco_feb"]), ("ene", self.terrain["hueco_ene"])))
        prepared, outcome = self.calculate(asked)
        stored = self.create(asked, prepared, outcome)
        uid = str(stored.handle.uid)
        self.assertEqual(prepared.code, HOLE_DUMP)
        parameters = self.core_params.ParameterStore(self.project)
        for key, _period, name in prepared.period_rows:
            record = parameters.get(key, version=self.v01.uid)
            self.assertEqual((record.value, record.decided_by), (name, PERSON), key)
        self.assertEqual([key for key, _p, _n in prepared.period_rows], [self.dump_key(HOLE_DUMP, "support.feb"), self.dump_key(HOLE_DUMP, "support.ene")])
        feb, ene = (self.dump_model.capacity_of(outcome.curve, period) for period in ("feb", "ene"))
        self.assertEqual(feb, 0.0, "antes de excavar, nada")
        prism = (HOLE_BOX[2] - HOLE_BOX[0]) * (HOLE_BOX[3] - HOLE_BOX[1]) * (GROUND - LOWER)
        self.assertTrue(0.0 < ene < prism, (ene, prism))
        capacity = [(json.loads(scope), value) for key, scope, value in self.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ? AND key = 'des.dump_capacity_m3' ORDER BY fid", uid)]
        self.assertEqual([scope for scope, _value in capacity], [{"dump": HOLE_DUMP, "period": "feb"}, {"dump": HOLE_DUMP, "period": "ene"}])
        self.assertEqual([value for _scope, value in capacity], [feb, ene])
        self.assertEqual({row[5] for row in self.table(HOLE_DUMP, self.dprov.DUMP_CAPACITY_TABLE)}, {"feb", "ene"})
        self.assertEqual(self.settings_of(uid)["periods"], ["feb", "ene"])
        (entity,) = self.table(NAME_HOLE, self.dprov.ENTITY_TABLE)
        self.assertEqual(entity[8], "hole")
        self.made["hole"] = (feb, ene)
        type(self).made["capacity"] = {FIRST: self.made["first"][1].capacity_m3, SECOND: self.made["second"][2].capacity_m3, HOLE_DUMP: {"feb": feb, "ene": ene}}
        self.check_card_of_the_hole(ene)

    def check_card_of_the_hole(self, capacity_ene: float) -> None:
        """T26 (lo que cubre, lo cita la prueba ``e``): la ficha del relleno de hueco, **leída del proyecto**: su tipo, la capacidad **de cada periodo** (cero antes de excavar) y, una sola vez, que **la capacidad de un hueco cuenta
        al final del periodo**."""
        texts = [text for _kind, text, _alert, _uid in self.card(HOLE_DUMP)]
        self.assertTrue(any(text.startswith("Tipo «Relleno de hueco» · prioridad 3 (1 se rellena primero)") for text in texts), texts[:8])
        self.assertIn("Capacidad por periodo", texts)
        self.assertIn("Periodo «feb»: 0 m³ [CAL]", texts)
        self.assertIn(f"Periodo «ene»: {self.i18n.format_number(capacity_ene, 0)} m³ [CAL]", texts)
        self.assertEqual([text for text in texts if "cuenta al final del periodo" in text],
                         [f"La capacidad de «{NAME_HOLE}» cuenta al final del periodo: solo la del hueco ya excavado hasta él, donde la excavación no sigue."])
        REPORT.append("T26: la ficha del relleno de hueco da su capacidad por periodo y dice que cuenta al final del periodo")

    # --- f: E2 y E3, el balance ---------------------------------------------------------------------------------------

    @classmethod
    def period_rows(cls, volumes: dict[str, float]) -> list[Any]:
        """Las filas de ``res_vol_`` de una cubicación por unidades con los m³ in situ de cada unidad y un útil, que no entra en el balance."""
        found = [cls.rtable.row("volume_m3", volume, unit=unit) for unit, volume in volumes.items()]
        found.append(cls.rtable.row("volume_m3", 99999.0, unit="fin"))
        return found

    def write_column(self) -> None:
        """La columna de materiales (u1 y u2 estériles, ``fin`` útil), con los K como parámetros del proyecto (HIPÓTESIS) y guardada con ``res.edit_materials``."""
        units = [self.materials.Unit(code, code, "natural", "waste", "in_situ", self.rsurfaces.SurfaceRef(dataset=f"base_{code}")) for code in SWELL]
        units.append(self.materials.Unit("fin", "Fin", "natural", "useful", "in_situ", None))
        with self.project.write_transaction() as conn:
            store = self.core_params.ParameterStore(self.project)
            for unit, swell in SWELL.items():
                store.create(conn, self.swell_key(unit), swell, kind="HIPÓTESIS", reason=REASON, **BY_HAND)
        handle = self.operations.begin_operation(self.project, self.rprov.EDIT_MATERIALS, settings={"units": len(units)}, executor="blender")
        self.res_store.save_materials(self.project, handle, self.materials.MaterialColumn(tuple(units)))

    def write_cubication(self, name: str, volumes: dict[str, float], *, version: Any = None, supersedes: str | None = None) -> None:
        """Una cubicación por unidades (``res_vol_<nombre>``) en la versión."""
        handle = self.operations.begin_operation(self.project, self.rprov.VOLUME, settings={"name": name, "units": True}, executor="blender", version=(version or self.v01).uid,
                                                 supersedes=supersedes)
        with self.res_store.ResultWriter(self.project, handle) as out:
            out.table(self.rprov.VOLUMES, name, self.period_rows(volumes))
            out.commit(message=f"Cubicación sintética: {name}")

    def make_plan(self, code: str, periods: tuple[str, ...], openings: tuple[tuple[str, str], ...], shown: dict[str, str], sources: dict[str, str], *,
                  adjustments: tuple[Any, ...] = (), version: Any = None) -> Any:
        """El plan del balance: sus periodos (cada uno con su cubicación), los destinos abiertos en cada uno y los ajustes declarados."""
        plan = self.bmodel.BalancePlan(code, f"Plan {code}", tuple(self.bmodel.Period(period, shown[period], sources[period], "units") for period in periods),
                                       tuple(self.bmodel.Opening(period, dump) for period, dump in openings), adjustments)
        self.edit_plan(plan, version)
        return plan

    def edit_plan(self, plan: Any, version: Any = None) -> None:
        declaration = self.rplan.Declaration(source=SOURCE, decided_by=PERSON, reason=REASON, source_kind="document", kind="HIPÓTESIS", version=(version or self.v01).code)
        self.plan_store.edit_balance(self.project, plan, declaration)

    def hand(self) -> Any:
        """El balance a mano de este proyecto: ``hand_place`` con las capacidades de las curvas, los K y las cubicaciones de hoy."""
        capacity = self.made["capacity"]
        first, second, hole = capacity[FIRST], capacity[SECOND], capacity[HOLE_DUMP]
        units = tuple(dd.SterileUnit(code, tuple(self.made["volumes"][period].get(code, 0.0) for period in PERIODS), self.made["swell"][code]) for code in SWELL)
        destinations = (dd.Destination("D1", 1, (first,) * 3, 0, 2), dd.Destination("D2", 2, (second,) * 3, 1, 2), dd.Destination("D3", 3, (hole["feb"], hole["ene"], hole["ene"]), 0, 1))
        return dd.BalanceCase(PERIODS, units, destinations, (0.0, SURPLUS_M3, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))

    def balance_rows(self, uid: str) -> tuple[Any, ...]:
        (name,) = [row[0] for row in self.rows("SELECT d.name FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out'", uid)]
        (locator,) = self.rows("SELECT locator FROM gb_dataset WHERE name = ? AND status = 'current' AND version_uid = ?", name, self.v01.uid)[0]
        with self.project.read() as conn:
            return tuple(self.balance_store.read_balance_rows(conn, locator))

    @staticmethod
    def value(rows: Any, period: str, quantity: str, *, cumulative: bool = False, dump: str | None = None, unit: str | None = None) -> float | None:
        (row,) = [item for item in rows if (item.period, item.cumulative, item.dump, item.unit, item.quantity) == (period, cumulative, dump, unit, quantity)]
        return row.value  # type: ignore[no-any-return]

    def test_f_e2_e3_the_balance_by_period_and_accumulated_is_the_hand_calculation_and_the_period_that_does_not_fit_is_warned(self) -> None:
        """E2, E3, CE-031-03, CE-031-04, RF-031-09, RF-031-11, RF-031-12, RF-031-15, RF-031-16, RF-031-19, RF-031-23, H-21: el balance de tres periodos sobre las **curvas** de los tres destinos creados (su
        capacidad, no una cuenta aparte), con dos unidades estériles de K distintos, un excedente declarado y la re-excavación declarada sin valor: calculado **sin escribir nada** (y cerrar a mitad tampoco), lo
        colocado por destino y periodo, la capacidad libre, el déficit arrastrado y el K máximo admisible son los de la cuenta a mano a ≤ 10⁻⁶ relativo; el aviso sale **al calcular**, en el periodo en que no
        cabe, con su déficit exacto; «Crear» deja una operación con la tabla, las curvas por su papel, los K y las prioridades como parámetros, y no cambia ninguna entrada ni la operación de ningún destino."""
        capacity = self.made["capacity"]
        self.write_column()
        first, second, hole = capacity[FIRST], capacity[SECOND], capacity[HOLE_DUMP]
        feb = 0.4 * first / SWELL["u1"]  # cabe en D1 y deja sitio
        ene_available = (first - 0.4 * first) + second + hole["ene"]
        ene = 1.14 * ene_available / 1.30  # con K entre 1,2 y 1,35: un 14 % más de lo que cabe, con el hueco ya abierto
        mar = 0.05 * (first + second) / 1.30
        volumes = {"feb": {"u1": round(feb, 1), "u2": 0.0}, "ene": {"u1": round(0.6 * ene, 1), "u2": round(0.4 * ene, 1)}, "mar": {"u1": round(0.5 * mar, 1), "u2": round(0.5 * mar, 1)}}
        for period in PERIODS:
            self.write_cubication(SOURCES[period], volumes[period])
        self.made["volumes"], self.made["swell"] = volumes, dict(SWELL)
        openings = tuple((period, FIRST) for period in PERIODS) + (("ene", SECOND), ("mar", SECOND), ("feb", HOLE_DUMP), ("ene", HOLE_DUMP))
        plan = self.make_plan(CODE, PERIODS, openings, SHOWN, SOURCES, adjustments=(self.bmodel.Adjustment("ene", SURPLUS_M3, None),))
        self.made["plan"] = plan
        inputs_before = {name: self.sha(name) for name in ("des_dcc_dmp_001", "des_dcc_dmp_002", "des_dcc_dmp_003", *(self.rprov.dataset_name(self.rprov.VOLUMES, SOURCES[p]) for p in PERIODS))}
        dumps_before = self.rows("SELECT uid, status, superseded_by FROM gb_operation WHERE op_type = ? ORDER BY rowid", self.dprov.DUMP)
        before = self.state()
        started = time.perf_counter()
        prepared = self.balance_store.prepare_balance(self.project, self.balance_store.BalanceRequest(CODE), version=self.v01.uid)
        calculation = self.balance_store.balance_calculate(prepared)
        REPORT.append(f"E2: preparar y calcular el balance de 3 periodos y 3 destinos: {time.perf_counter() - started:.2f} s")
        self.assertEqual(self.state(), before, "calcular el balance no escribe nada")
        job = prepared.job
        capacities = {item.dump: item for item in job.capacities}
        self.assertEqual(set(capacities), {FIRST, SECOND, HOLE_DUMP})
        self.assertEqual([(capacities[code].priority, capacities[code].name) for code in (FIRST, SECOND, HOLE_DUMP)], [(1, NAME_A), (2, NAME_B), (3, NAME_HOLE)])
        self.assertEqual((capacities[FIRST].capacity_m3, capacities[SECOND].capacity_m3), (first, second), "la capacidad de la curva del destino")
        self.assertEqual(dict(capacities[HOLE_DUMP].by_period), hole)
        hand_case = self.hand()
        hand = dd.hand_place(hand_case)
        rows = calculation.rows
        names = {"D1": FIRST, "D2": SECOND, "D3": HOLE_DUMP}
        for index, mine in enumerate(hand.periods):
            for position, destination in enumerate(hand_case.destinations):
                if destination.opens > index or (not destination.is_open(index) and destination.closes < index):
                    continue
                placed = self.value(rows, PERIODS[index], "placed_m3", dump=names[destination.code])
                self.assertAlmostEqual(placed, mine.placed_m3[position], delta=1e-6 * max(abs(mine.placed_m3[position]), 1.0), msg=f"{PERIODS[index]} {destination.code}")
            self.assertAlmostEqual(self.value(rows, PERIODS[index], "diff_m3"), mine.difference_m3, delta=1e-6 * max(abs(mine.available_m3), 1.0))
        carry = [item.carry_m3 for item in hand.periods]
        self.assertEqual(carry[0], 0.0)
        self.assertGreater(carry[1], 0.0)
        self.assertAlmostEqual(self.value(rows, "ene", "deficit_m3", cumulative=True), carry[1], delta=1e-6 * carry[1])
        warnings = [item for item in calculation.findings if item.code == "res.balance_deficit"]
        self.assertEqual(warnings[0].period, "ene", "el aviso sale en el periodo en que no cabe")
        self.assertAlmostEqual(warnings[0].value, carry[1], delta=1e-6 * carry[1])
        self.assertIn(warnings[0].text("es"), calculation.summary("es"))
        kmax = dd.hand_kmax(hand_case, 1)
        self.assertAlmostEqual(self.value(rows, "ene", "kmax", cumulative=True), kmax, delta=1e-6)
        self.assertLess(kmax, 1.30)
        self.assertEqual(self.value(rows, "mar", "capacity_m3", dump=HOLE_DUMP), hole["ene"], "el hueco cerrado conserva su última capacidad")
        self.assertEqual([item.period for item in calculation.findings if item.code == "res.balance_adjust_missing"], ["ene"], "la re-excavación declarada sin valor no cuenta y lo dice")
        self.assertEqual(self.value(rows, "ene", "surplus_m3"), SURPLUS_M3)
        steps = self.balance_store.create_balance_steps(self.project, calculation, decided_by=PERSON)
        next(steps)
        steps.close()
        self.assertEqual(self.state(), before, "cerrar «Crear» a mitad no deja nada")
        stored = self.balance_store.create_balance(self.project, calculation, decided_by=PERSON)
        uid = str(stored.operation_uid)
        self.assertEqual(self.rows("SELECT op_type, scope, status FROM gb_operation WHERE uid = ?", uid), [(self.rprov.BALANCE, "version", "done")])
        self.assertEqual([(name, role) for name, _locator, role in self.outputs(uid)], [("res_bal_plan_a", "balance")])
        self.assertEqual(self.balance_rows(uid), calculation.rows)
        self.assertEqual([name for name, role in self.inputs(uid) if role == "dump_capacity"], ["des_dcc_dmp_001", "des_dcc_dmp_002", "des_dcc_dmp_003"])
        read = {key for (key,) in self.rows("SELECT key FROM gb_operation_param WHERE operation_uid = ?", uid)}
        self.assertTrue({self.swell_key("u1"), self.swell_key("u2"), *(self.balance_store.dump_priority_key(code) for code in (FIRST, SECOND, HOLE_DUMP))} <= read)
        self.assertFalse([key for key in read if key.endswith(".density")], "ninguna densidad")
        self.assertEqual({name: self.sha(name) for name in inputs_before}, inputs_before, "ninguna entrada cambia")
        self.assertEqual(self.rows("SELECT uid, status, superseded_by FROM gb_operation WHERE op_type = ? ORDER BY rowid", self.dprov.DUMP), dumps_before, "la operación de ningún destino cambia")
        self.assertEqual({(key, scope): value for (key, scope), value in self.figures_of(uid).items()},
                         {(item.key, self.figures_mod.scope_json(item.scope)): item.value for item in calculation.figures})
        self.assertIn("res.balance_deficit", [item.code for item in stored.findings])
        with self.assertRaises(self.rmessages.ResError) as again:
            self.balance_store.create_balance_steps(self.project, calculation)
        self.assertEqual(again.exception.code, "res.balance_code_taken")
        type(self).made["hand_carry"] = carry
        REPORT.append(f"CE-031-03/04: déficit del periodo ene {carry[1]:,.1f} m³ (a mano) y K máximo {kmax:.5f} frente al K vigente de 1,20 a 1,35")

    # --- g: el estado por periodo -------------------------------------------------------------------------------------

    def hand_cumulative(self) -> dict[tuple[str, str], float]:
        """El volumen acumulado de cada destino al final de cada periodo **a mano** (``dump_data.hand_place`` con las capacidades de las curvas, los K y las cubicaciones de hoy): lo que da fila al balance."""
        balance = dd.hand_place(self.hand())
        order = {FIRST: (0, 0), SECOND: (1, 1), HOLE_DUMP: (2, 0)}  # (posición en el balance a mano, primer periodo con fila)
        found: dict[tuple[str, str], float] = {}
        for code, (position, opens) in order.items():
            running = 0.0
            for index, period in enumerate(PERIODS):
                running += balance.periods[index].placed_m3[position]
                if index >= opens:
                    found[(code, period)] = running
        return found

    def stage_names(self, uid: str) -> list[str]:
        return [str(name) for (name,) in self.rows("SELECT d.name FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' "
                                                   "AND io.role = 'dump_stage' ORDER BY io.fid", uid)]

    def stage_rows(self, uid: str) -> list[dict[str, Any]]:
        (name,) = [str(row[0]) for row in self.rows("SELECT d.name FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' "
                                                    "AND io.role = 'dump_stage_table'", uid)]
        (locator,) = self.rows("SELECT locator FROM gb_dataset WHERE name = ? AND status = 'current' AND version_uid = ?", name, self.v01.uid)[0]
        columns = [column.name for column in self.dstore.columns_of("des.dump_stage", "dsr")]
        return [dict(zip(columns, row, strict=True)) for row in self.rows(f'SELECT {", ".join(columns)} FROM "{locator}" ORDER BY fid')]

    def test_g_the_state_of_each_dump_by_period_holds_what_the_balance_placed_and_the_dump_that_steps_on_a_later_cut_is_warned(self) -> None:
        """RF-031-17, RF-031-18, RF-031-24, RF-031-19, D-4, HT-3: el estado de **cada destino y periodo** del balance (a petición, con la excavación de un periodo posterior declarada) tiene el volumen que le
        colocó el balance —**contra la cuenta a mano**—, a ≤ 0,1 % y ≤ su capacidad, en la rejilla del proyecto con ``NaN`` fuera de la ventana del destino; el que no tiene nada colocado no da superficie; cada
        estado con su papel, su nombre y sus cuatro cifras; ninguna entrada cambia y no declara nada; y la primera escombrera, que en ``feb`` cubre lo que corta la excavación de ``ene``, da **un** aviso con su
        área (las celdas del bloque por su área), su volumen y su lugar, como fila de la tabla de estados."""
        ground = flat(GROUND)
        excavation = ground.copy()
        center = (D1_BOX[0] + D1_BOX[2]) / 2.0, (D1_BOX[1] + D1_BOX[3]) / 2.0
        block = inside((center[0] - CUT_HALF * STEP_M, center[1] - CUT_HALF * STEP_M, center[0] + CUT_HALF * STEP_M, center[1] + CUT_HALF * STEP_M))
        self.assertEqual(int(block.sum()), (2 * CUT_HALF) ** 2)
        excavation[block] -= CUT_DEPTH_M
        name = self.write_grid(EXCAVATION_LAYER, excavation)
        self.made["excavation"] = name
        excavation_hash = self.sha(name)
        untouched = lambda: (self.rows("SELECT name, content_sha256 FROM gb_dataset WHERE status = 'current' AND name NOT LIKE 'des_dst_%' AND name NOT LIKE 'des_dsr_%' ORDER BY name"),  # noqa: E731
                             self.rows("SELECT uid, status, superseded_by FROM gb_operation WHERE op_type != 'des.dump_stage' ORDER BY rowid"))
        before = untouched()
        balance_name = self.rprov.dataset_name(self.rprov.BALANCE_TABLE, CODE)
        asked = self.stage_store.StageRequest(name=STAGE, balance=balance_name, excavations=(("ene", name),))
        started = time.perf_counter()
        prepared = self.stage_store.prepare_stage(self.project, asked, version=self.v01.uid)
        digest = self.digest()
        outcome, _stored = self.stage_store.create_stage(self.project, prepared)
        REPORT.append(f"RF-031-17: el estado de 3 destinos y 3 periodos (preparar, calcular y crear): {time.perf_counter() - started:.2f} s")
        self.assertNotEqual(self.digest(), digest)
        uid = self.current_stage()
        wanted = self.hand_cumulative()
        done = {(row.dump, row.period) for row in outcome.rows if row.done}
        self.assertEqual(done, {key for key, volume in wanted.items() if volume > 0.0})
        self.assertGreaterEqual(len(done), 6)
        capacity = self.made["capacity"]
        for (code, period), volume in wanted.items():
            with self.subTest(dump=code, period=period):
                self.assertAlmostEqual(outcome.row(code, period).volume_m3, volume, delta=1e-6 * max(volume, 1.0))
                if volume <= 0.0:
                    continue
                state = self.read_surface(f"des_dst_{code.lower().replace('-', '_')}_{period}")
                self.assertEqual((state.shape, state.dtype), ((CELLS, CELLS), np.float64))
                finite = np.isfinite(state)
                self.assertTrue(finite.any() and not finite.all(), "con NaN fuera de la ventana")
                support = self.stage_support(code, period)
                found = float(np.nansum(state - support)) * CELL_M2
                self.assertLessEqual(abs(found - volume), TOLERANCE * volume)
                cap = capacity[code] if not isinstance(capacity[code], dict) else capacity[code][[item for item in capacity[code] if PERIODS.index(item) <= PERIODS.index(period)][-1]]
                self.assertLessEqual(found, cap * (1.0 + TOLERANCE))
        self.assertEqual(sorted(self.stage_names(uid)), sorted(f"des_dst_{code.lower().replace('-', '_')}_{period}" for code, period in done))
        rows = self.stage_rows(uid)
        self.assertEqual(sorted((row["dump"], row["period"]) for row in rows if not row["finding"]), sorted((row.dump, row.period) for row in outcome.rows))
        self.assertIn((balance_name, "balance"), self.inputs(uid))
        self.assertEqual(len(self.rows("SELECT key FROM gb_figure WHERE operation_uid = ?", uid)), 4 * len(done))
        self.assertEqual(untouched(), before, "ninguna entrada ni destino cambia")
        self.assertFalse(self.rows("SELECT 1 FROM gb_operation_io WHERE operation_uid = ? AND role IN ('supported_on', 'support_footprint')", uid), "no se anota «se apoya en» (D-4)")
        self.assertEqual(self.sha(name), excavation_hash)
        self.assertIn((name, "surface"), self.inputs(uid), "la excavación es una entrada")
        findings = [row for row in rows if row["finding"]]
        self.assertEqual([(row["dump"], row["period"], row["finding"], row["later"]) for row in findings], [(FIRST, "feb", "des.dump_stage_over_cut", "ene")])
        state = self.read_surface("des_dst_dmp_001_feb")
        rise = state - ground
        covered = block & (np.nan_to_num(rise, nan=0.0) > E_M)
        self.assertAlmostEqual(findings[0]["area_m2"], float(covered.sum()) * CELL_M2, places=6)
        self.assertAlmostEqual(findings[0]["volume_m3"], float(rise[covered].sum()) * CELL_M2, delta=1e-6 * findings[0]["volume_m3"])
        x, y = findings[0]["x"], findings[0]["y"]
        self.assertTrue(WEST + center[0] - CUT_HALF * STEP_M <= x <= WEST + center[0] + CUT_HALF * STEP_M and SOUTH + center[1] - CUT_HALF * STEP_M <= y <= SOUTH + center[1] + CUT_HALF * STEP_M)
        self.assertIn("pisan una excavación", self.message_of(uid))
        REPORT.append(f"RF-031-24: el aviso de la primera escombrera en feb: {findings[0]['area_m2']:,.0f} m² y {findings[0]['volume_m3']:,.1f} m³ sobre lo que corta ene")

    def stage_support(self, code: str, period: str) -> np.ndarray:
        """El apoyo del destino ``code`` en ``period``: el suyo (la superficie de la que parte); el de un hueco, el del último periodo de su apoyo hasta ese periodo."""
        if code == FIRST:
            return flat(GROUND)
        if code == SECOND:
            return self.dump_surface(NAME_A)
        supports = {"feb": self.terrain["hueco_feb"], "ene": self.terrain["hueco_ene"]}
        last = [item for item in supports if PERIODS.index(item) <= PERIODS.index(period)][-1]
        return self.read_surface(supports[last])

    # --- h: E5, congelar y reproducir ---------------------------------------------------------------------------------

    def freeze_open_revision(self, reason: str) -> str:
        """«Aceptar y congelar» la revisión abierta de V01: el uid de la revisión congelada."""
        plan = self.freeze.freeze_plan(self.project, self.v01.uid)
        self.assertEqual(plan.blockers, ())
        return str(drain(self.freeze.freeze_steps(self.project, self.v01.uid, reason=reason, accepted=self.freeze.Acceptance.of(plan))).frozen.uid)

    def assert_reproduced(self, revision: str, roles: set[str]) -> Any:
        """Reproducir la revisión congelada **sin tocar el proyecto**: cada salida con el mismo hash de contenido (bit a bit) y cada cifra igual, y nada «no reproducible»; lo que se reprodujo incluye ``roles``."""
        before = self.state()
        report = drain(self.reproduce.reproduce_steps(self.project, revision))
        self.assertEqual(self.state(), before, "reproducir no escribe nada")
        mine = {self.dprov.DUMP, self.dprov.DUMP_STAGE, self.rprov.BALANCE}
        self.assertEqual([note for note in report.not_reproducible if note.op_type in mine], [], "los destinos, el balance y los estados se reproducen")
        self.assertEqual({note.op_type for note in report.not_reproducible} - mine, {self.rprov.VOLUME}, "solo las cubicaciones hechas a mano por esta prueba (sin su entrada de materiales) no se reproducen")
        self.assertTrue(all(check.same for check in report.outputs), [(check.role, check.name) for check in report.outputs if not check.same])
        self.assertTrue(report.figures and all(check.same for check in report.figures), [check for check in report.figures if not check.same])
        self.assertTrue(roles <= {check.role for check in report.outputs}, {check.role for check in report.outputs})
        return report

    def frozen_snapshot(self, revision: str) -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]]]:
        """Lo anotado de la revisión ``revision``: de cada operación sus datos (con su hash) y sus cifras."""
        return (self.rows("SELECT io.operation_uid, io.role, io.direction, io.content_sha256 FROM gb_operation_io AS io JOIN gb_operation AS o ON o.uid = io.operation_uid "
                          "WHERE o.revision_uid = ? ORDER BY io.fid", revision),
                self.rows("SELECT f.operation_uid, f.key, f.scope, f.value FROM gb_figure AS f JOIN gb_operation AS o ON o.uid = f.operation_uid WHERE o.revision_uid = ? ORDER BY f.fid", revision))

    ROLES = {"entity_surface", "entity", "dump_capacity", "dump_findings", "entity_report", "balance", "dump_stage", "dump_stage_table"}

    def test_h_e5_the_frozen_revision_with_the_dumps_the_balance_and_the_states_reproduces_bit_by_bit(self) -> None:
        """E5, RF-009-11, RF-031-01, RF-031-17, RF-031-19, RF-009-05: congelada ``V01.r1`` con los tres destinos, el balance y los estados, reproducirla —sin escribir— da de cada dato **el mismo hash**
        (la superficie, la huella, la curva, los hallazgos y el informe de cada destino, la tabla del balance, cada estado y su tabla) y las mismas cifras, y nada queda «no reproducible»."""
        revision = self.freeze_open_revision("Entrega de los destinos y el balance")
        type(self).made["r1"] = revision
        started = time.perf_counter()
        report = self.assert_reproduced(revision, self.ROLES)
        REPORT.append(f"RF-009-11: reproducir V01.r1: {len(report.outputs)} salidas con el mismo hash y {len(report.figures)} cifras iguales, sin escribir nada ({time.perf_counter() - started:.2f} s)")
        type(self).made["r1_snapshot"] = self.frozen_snapshot(revision)
        self.assertTrue(self.made["r1_snapshot"][0] and self.made["r1_snapshot"][1])

    # --- i: E5, la propiedad cambia un K ----------------------------------------------------------------------------

    def test_i_e5_changing_a_k_leaves_the_balance_and_its_states_stale_and_not_the_dumps_and_what_is_frozen_does_not_change(self) -> None:
        """E5, CE-031-03, RF-031-13, RF-008-26, RF-015-16, RF-009-11, RF-031-19: cambiar el K de ``u2`` (sin cruzar el 0: sigue habiendo déficit) deja obsoletos **el balance y el estado** (lo consume por su papel),
        con su causa, y **ninguna operación de ningún destino**; el plan de «Recalcular lo obsoleto» es el balance y después el estado, **el balance primero**; la nueva lee el K nuevo (el cálculo a mano con ese K, a
        ≤ 10⁻⁶) y la curva de cada destino queda como estaba; **lo congelado no cambia** (los datos y las cifras de ``V01.r1``, y reproducirla da lo mismo otra vez)."""
        stage_before, balance_before = self.current_stage(), self.current_balance()
        dumps = [self.operation_uid(code) for code in (FIRST, SECOND, HOLE_DUMP)]
        curves = {name: self.sha(name) for name in ("des_dcc_dmp_001", "des_dcc_dmp_002", "des_dcc_dmp_003")}
        self.change(self.swell_key("u2"), 1.36, reason="Se ajusta el K de la unidad 2")
        self.made["swell"]["u2"] = 1.36
        self.assertEqual(self.stale_causes(balance_before), {("parameter_changed", self.swell_key("u2"))})
        self.assertTrue(self.stale_causes(stage_before), "el estado lee el balance: queda obsoleto con él")
        stale = [(text, alert) for _kind, text, alert, _uid in self.card(FIRST)]  # T26, UI-25: «obsoleto» con su causa, donde se mira
        self.assertTrue(any(text.startswith("Obsoleto: ") and len(text) > len("Obsoleto: ") and alert for text, alert in stale), stale)
        self.assertFalse(any(self.card_state(FIRST)), "la operación del destino sigue al día: solo el balance está obsoleto")
        REPORT.append("T26: la ficha del destino con el balance obsoleto dice: " + next(text for text, _alert in stale if text.startswith("Obsoleto: ")))
        for uid in dumps:
            self.assertEqual(self.stale_causes(uid), set(), "ninguna operación de un destino lee un K")
        self.assertEqual(self.recompute_plan(), [(self.rprov.BALANCE,), (self.dprov.DUMP_STAGE,)])
        self.assertEqual(self.frozen_snapshot(self.made["r1"]), self.made["r1_snapshot"], "lo congelado no cambia al cambiar un K")
        made = self.recompute_all()
        self.assertEqual([self.op_type_of(uid) for uid in made], [self.rprov.BALANCE, self.dprov.DUMP_STAGE], "el balance primero")
        self.assertEqual((self.supersedes(made[0]), self.supersedes(made[1])), ([(balance_before, "done")], [(stage_before, "done")]))
        self.assertEqual((self.stale_report(), self.recompute_plan()), ([], []))
        fresh = [text for _kind, text, _alert, _uid in self.card(FIRST)]
        self.assertTrue(any(text.startswith("Balance de tierras «") for text in fresh), fresh)
        self.assertFalse(any(text.startswith("Obsoleto: ") for text in fresh), "recalculado, el balance está al día en la ficha")
        self.assertEqual([self.operation_uid(code) for code in (FIRST, SECOND, HOLE_DUMP)], dumps, "la operación de ningún destino cambia")
        self.assertEqual({name: self.sha(name) for name in curves}, curves, "su curva no cambia de contenido")
        hand = dd.hand_place(self.hand())
        rows = self.balance_rows(made[0])
        carry = self.value(rows, "mar", "deficit_m3", cumulative=True)
        self.assertAlmostEqual(carry, hand.periods[-1].carry_m3, delta=1e-6 * max(hand.periods[-1].carry_m3, 1.0))
        wanted = self.hand_cumulative()
        found = {(row["dump"], row["period"]): row["volume_m3"] for row in self.stage_rows(made[1]) if not row["finding"]}
        for key, volume in wanted.items():
            self.assertAlmostEqual(found[key], volume, delta=1e-6 * max(volume, 1.0), msg=str(key))
        self.assertEqual(self.frozen_snapshot(self.made["r1"]), self.made["r1_snapshot"], "lo congelado sigue igual tras recalcular")
        self.assert_reproduced(self.made["r1"], self.ROLES)
        ((revision_new, revision_old),) = self.rows("SELECT o.revision_uid, (SELECT revision_uid FROM gb_operation WHERE uid = ?) FROM gb_operation AS o WHERE o.uid = ?", balance_before, made[0])
        self.assertNotEqual(revision_new, revision_old, "la operación nueva es de la revisión abierta, no de la congelada")
        REPORT.append("E5: cambiar el K de u2 deja obsoletos el balance y el estado y no los destinos; recalcular los rehace en orden y V01.r1 se reproduce igual")

    # --- j: E5, el K que cierra el balance -------------------------------------------------------------------------

    def rewrite_cubication(self, period: str, volumes: dict[str, float]) -> None:
        """Otra cubicación por unidades de ``period`` (una operación ``res.volume`` que sustituye a la anterior con el mismo nombre)."""
        previous = self.res_store.previous_operation(self.project, self.rprov.VOLUME, SOURCES[period], version=self.v01.uid)
        self.write_cubication(SOURCES[period], volumes, supersedes=previous)
        self.made["volumes"][period] = dict(volumes)

    def hand_deficit(self, swell: dict[str, float]) -> float:
        case = self.hand()
        units = tuple(dataclasses.replace(unit, swell=swell.get(unit.code, unit.swell)) for unit in case.units)
        return float(dd.hand_place(dataclasses.replace(case, units=units)).periods[-1].carry_m3)

    def test_j_e5_a_k_that_closes_the_balance_says_the_old_value_the_new_one_the_effect_the_reason_and_the_kind(self) -> None:
        """E5, RF-031-14, RF-008-02, principio 2: un K que baja y hace pasar el balance de déficit a cierre da, al recalcular, el aviso de que **una hipótesis cierra el balance** (el primero de sus avisos) con
        el parámetro por su nombre y el valor anterior, el nuevo, el efecto (el cálculo a mano) y el motivo, el tipo y quién decidió el cambio; el cambio **no se registra sin motivo** (el almacén de
        parámetros lo exige) y no impide recalcular."""
        self.rewrite_cubication("mar", {"u1": 0.0, "u2": 0.0})  # marzo sin estéril: con los destinos llenos tras ene, lo único que puede cerrar el balance es que ene quepa
        self.recompute_all()
        old = self.current_balance()
        before = self.hand_deficit(self.made["swell"])
        self.assertGreater(before, 0.0, "antes, el balance tiene déficit")
        wanted = {"u2": 1.0}
        if self.hand_deficit({**self.made["swell"], **wanted}) > 0.0:
            wanted = {"u1": 1.0, "u2": 1.0}
        self.assertEqual(self.hand_deficit({**self.made["swell"], **wanted}), 0.0, "con esos K el estéril cabe")
        counter = self.rows("SELECT count(*) FROM gb_parameter_history") if self.rows("SELECT name FROM sqlite_master WHERE name = 'gb_parameter_history'") else None
        with self.assertRaises(Exception) as caught, self.project.write_transaction() as conn:
            self.core_params.ParameterStore(self.project).change(conn, self.swell_key("u2"), value=1.0, source=SOURCE, source_kind="person", decided_by=PERSON, reason="")
        REPORT.append(f"RF-031-14: un cambio de K sin motivo se rechaza: {type(caught.exception).__name__} {getattr(caught.exception, 'code', '')}")
        self.assertEqual(self.rows("SELECT value FROM gb_parameter WHERE key = ? AND scope = 'project'", self.swell_key("u2")), [(str(self.made["swell"]["u2"]),)])
        if counter is not None:
            self.assertEqual(self.rows("SELECT count(*) FROM gb_parameter_history"), counter)
        previous = dict(self.made["swell"])
        for unit, value in wanted.items():
            self.change(self.swell_key(unit), value, reason=CLOSING_REASON, kind="ADOPTADO")
            self.made["swell"][unit] = value
        self.assertEqual(self.recompute_plan(), [(self.rprov.BALANCE,), (self.dprov.DUMP_STAGE,)])
        made = self.recompute_all()
        message = self.message_of(made[0])
        for needed in ("hipótesis", "Esponjado (K) de", CLOSING_REASON, "ADOPTADO", PERSON):
            self.assertIn(needed, message)
        spanish = lambda number, places=None: (f"{number:,.{places}f}" if places is not None else f"{number:g}").replace(",", " ").replace(".", ",")  # noqa: E731
        for unit, value in wanted.items():
            self.assertIn(f"«{unit}» pasó de {spanish(previous[unit])} a {spanish(value)}", message, "el valor anterior y el nuevo")
        if len(wanted) == 1:
            self.assertIn(f"mueve el balance {spanish(before, 1)} m³", message, "el efecto, el de la cuenta a mano")
        self.assertNotIn("res.unit", message)
        self.assertNotIn("{", message)
        rows = self.balance_rows(made[0])
        self.assertEqual(self.value(rows, "mar", "deficit_m3", cumulative=True), 0.0, "el balance cierra")
        self.assertEqual(self.supersedes(made[0]), [(old, "done")])
        found = {(row["dump"], row["period"]): row["volume_m3"] for row in self.stage_rows(made[1]) if not row["finding"]}
        for key, volume in self.hand_cumulative().items():
            self.assertAlmostEqual(found[key], volume, delta=1e-6 * max(volume, 1.0), msg=str(key))
        REPORT.append(f"RF-031-14: el K de {', '.join(sorted(wanted))} a 1 (antes {', '.join(f'{previous[unit]:g}' for unit in sorted(wanted))}) cierra el balance (efecto a mano {before:,.1f} m³); mensaje: {message[:300]!r}")
        type(self).made["closing_message"] = message
        card = [(text, alert) for _kind, text, alert, _uid in self.card(FIRST)]  # T26, UI-25, RF-031-14: la hipótesis que cierra el balance, donde se mira
        texts = [text for text, _alert in card]
        at = texts.index("Una hipótesis movió este balance (según consta al recalcularlo):")
        self.assertTrue(texts[at + 1].startswith("Una hipótesis está cerrando el balance:"), texts[at:at + 4])
        self.assertTrue(any(text.startswith("Motivo del cambio de «") and CLOSING_REASON in text and PERSON in text and "ADOPTADO" in text for text in texts[at + 2:]), texts[at:at + 6])
        self.assertTrue(all(alert for _text, alert in card[at:at + 3]), "la hipótesis, en alerta")
        self.assertIn("El estéril cabe en los destinos [CAL]", texts)
        self.assertFalse(any(text.startswith("Déficit del balance") for text in texts), "el balance cierra: sin déficit")
        REPORT.append("T26: la ficha del destino dice que una hipótesis cierra el balance, con su motivo, su tipo y quién lo decidió")

    # --- k: la cascada de un perímetro ----------------------------------------------------------------------------

    def edit_outside(self, table: str, box: tuple[float, float, float, float], *, moment: str) -> None:
        """Mueve el único polígono (``fid`` 1) de ``table`` a ``box`` **fuera de Geoblender** (QGIS: su propia conexión y su ``last_change``) y comprueba los datos que lo ven."""
        srs = int(self.project.record.crs_epsg)
        edited = self.gis_vector.FeatureLayer("polygon", (1,), (box_entity(box),), (self.gis_vector.FieldColumn("nombre", "nombre", "TEXT"),), {"nombre": ("x",)})
        (row,) = self.gis_store.feature_rows(edited, srs)
        conn = sqlite3.connect(self.project.database_path, isolation_level=None)
        try:
            conn.execute(f'UPDATE "{table}" SET geom = ? WHERE fid = 1', (row[1],))
            conn.execute("UPDATE gpkg_contents SET last_change = ? WHERE table_name = ?", (moment, table))
        finally:
            conn.close()
        drain(self.external.external_check_steps(self.project))

    def accept_edit(self, table: str) -> None:
        """La persona acepta con su motivo la edición externa de ``table`` (QGIS la dejó **bloqueada**): vuelve a vigente y lo que la consume sigue obsoleto por el cambio de su contenido."""
        with self.project.write_transaction() as conn:
            self.external.accept_edit(conn, self.project, table, "Se acepta el perímetro editado en QGIS")

    def capacity_of_curve(self, code: str, label: str = "V01", period: str = "") -> float:
        """La capacidad (el volumen del último punto) de la curva ``des_dcc_<DMP>`` vigente de la versión ``label`` (la de su ``period`` en un hueco)."""
        names = [column.name for column in self.dstore.columns_of(self.dprov.DUMP, self.dprov.DUMP_CAPACITY_TABLE)]
        rows = [dict(zip(names, row, strict=True)) for row in self.table(code, self.dprov.DUMP_CAPACITY_TABLE, label)]
        return float([row["volume_m3"] for row in rows if row["period"] == period][-1])

    def test_k_changing_the_perimeter_of_the_first_dump_leaves_the_next_one_the_balance_and_the_state_stale_and_they_are_recomputed_in_order(self) -> None:
        """RF-031-13, RF-015-16, RF-008-26, RF-008-56, RF-031-19, T20 (hallazgo 2): mover el perímetro de la primera escombrera (su geometría, editada en QGIS y aceptada: hasta entonces la capa queda **bloqueada**)
        la deja obsoleta **con su causa** y deja obsoleta a la que le sigue en la cadena (parte de su superficie), al balance (lee su curva) y al estado, y **no** al relleno de hueco; «Recalcular lo obsoleto» los repite
        en orden —los destinos, el balance y el estado—, el hash de la huella es el de la geometría nueva, la capacidad es la de un cuadrado de 180 m (a ≤ 0,1 %) y el estado vuelve a dar lo que colocó el balance."""
        first, second, hole = (self.operation_uid(code) for code in (FIRST, SECOND, HOLE_DUMP))
        balance, stage = self.current_balance(), self.current_stage()
        before = str(self.table(NAME_A, self.dprov.ENTITY_TABLE)[0][7])
        new_box = (110.0, 50.0, 290.0, 230.0)
        self.edit_outside(D1_LAYER, new_box, moment="2031-01-01T00:00:01.000Z")
        self.assertEqual(self.stale_causes(first), {("dataset_changed", D1_LAYER), ("dataset_blocked", D1_LAYER)}, "QGIS bloquea la capa hasta que la persona acepta la edición")
        self.accept_edit(D1_LAYER)
        self.assertEqual(self.stale_causes(first), {("dataset_changed", D1_LAYER)})
        self.assertTrue(self.stale_causes(second), "el segundo parte de la superficie del primero: obsoleto en cascada")
        self.assertEqual(self.stale_causes(hole), set(), "el hueco no depende de la cadena de las escombreras")
        self.assertTrue(self.stale_causes(balance) and self.stale_causes(stage))
        self.assertEqual(self.recompute_plan(), [(self.dprov.DUMP,), (self.dprov.DUMP,), (self.rprov.BALANCE,), (self.dprov.DUMP_STAGE,)])
        made = self.recompute_all()
        self.assertEqual([self.op_type_of(uid) for uid in made], [self.dprov.DUMP, self.dprov.DUMP, self.rprov.BALANCE, self.dprov.DUMP_STAGE], "en el orden de la cadena y del balance")
        self.assertEqual([self.supersedes(uid) for uid in made], [[(first, "done")], [(second, "done")], [(balance, "done")], [(stage, "done")]])
        self.assertEqual((self.stale_report(), self.recompute_plan()), ([], []))
        self.assertEqual(self.operation_uid(HOLE_DUMP), hole)
        parts = self.dump_store.perimeter_parts(self.gis_store_layer(D1_LAYER), (0,))
        self.assertEqual(str(self.table(NAME_A, self.dprov.ENTITY_TABLE)[0][7]), self.dump_store._sources_digest({NAME_A: self.dump_store.perimeter_sha256(parts)}))  # noqa: SLF001
        self.assertNotEqual(str(self.table(NAME_A, self.dprov.ENTITY_TABLE)[0][7]), before, "la geometría nueva cambia el hash de la huella")
        capacity = self.capacity_of_curve(FIRST)
        self.assertLessEqual(abs(capacity / dd.frusta_volume(180.0, dd.PROFILE, None) - 1.0), TOLERANCE)
        self.made["capacity"][FIRST] = capacity
        self.made["capacity"][SECOND] = self.capacity_of_curve(SECOND)
        wanted = self.hand_cumulative()
        found = {(row["dump"], row["period"]): row["volume_m3"] for row in self.stage_rows(made[3]) if not row["finding"]}
        for key, volume in wanted.items():
            self.assertAlmostEqual(found[key], volume, delta=1e-6 * max(volume, 1.0), msg=str(key))
        rows = self.balance_rows(made[2])
        hand = dd.hand_place(self.hand())
        self.assertAlmostEqual(self.value(rows, "mar", "deficit_m3", cumulative=True), hand.periods[-1].carry_m3, delta=1e-6 * max(hand.periods[-1].carry_m3, 1.0))
        self.assertEqual(self.frozen_snapshot(self.made["r1"]), self.made["r1_snapshot"], "lo congelado no cambia")
        REPORT.append(f"RF-031-13: mover el perímetro de DMP-001 deja obsoletos los dos destinos, el balance y el estado; recalcular los rehace en orden (capacidad {capacity:,.1f} m³)")

    def gis_store_layer(self, name: str) -> Any:
        """La capa de polígonos ``name`` tal como la lee el destino."""
        return self.dump_store._feature_layer(self.project, name)  # noqa: SLF001

    # --- l: un periodo y una apertura --------------------------------------------------------------------------------

    def test_l_changing_a_period_or_an_opening_leaves_the_balance_and_the_state_stale_and_recomputing_reads_today(self) -> None:
        """RF-031-13, RF-031-15, RF-031-16, RF-008-26: cambiar la cubicación de un periodo (otra operación ``res.volume`` con el mismo nombre) o una apertura del plan (un destino que ya no se abre en un periodo)
        deja obsoletos el balance y el estado con su causa y recalcular **lee lo de hoy**: la tabla es la que da calcular de nuevo, lo colocado y la diferencia son los de la cuenta a mano y, en el periodo sin
        apertura, el destino no recibe nada; con la apertura devuelta, todo vuelve a lo anterior."""
        capacity = self.made["capacity"]
        old, stage = self.current_balance(), self.current_stage()
        self.rewrite_cubication("feb", {"u1": round(0.3 * capacity[FIRST] / self.made["swell"]["u1"], 1), "u2": 0.0})
        self.assertIn(("dataset_changed", self.rprov.dataset_name(self.rprov.VOLUMES, SOURCES["feb"])), self.stale_causes(old))
        self.assertTrue(self.stale_causes(stage))
        with self.project.read() as conn:  # UI-08 (T41; A-3): la causa nombra la cubicación por el nombre que le dio la persona, no el de su tabla
            causes = {language: _module("reserves.balance_card").read_version_balances(conn, self.v01.uid, language=language)[0].stale_cause for language in ("es", "en")}
        self.assertIn(f"cubicación «{SOURCES['feb']}»", causes["es"])
        self.assertIn(f"cubication «{SOURCES['feb']}»", causes["en"])
        for text in causes.values():
            self.assertNotIn("res_vol", text)
        self.assertEqual(self.recompute_plan(), [(self.rprov.BALANCE,), (self.dprov.DUMP_STAGE,)])
        made = self.recompute_all()
        rows = self.balance_rows(made[0])
        hand = dd.hand_place(self.hand())
        placed = self.value(rows, "feb", "placed_m3", dump=FIRST)
        self.assertAlmostEqual(placed, hand.periods[0].placed_m3[0], delta=1e-6 * max(hand.periods[0].placed_m3[0], 1.0))
        found = {(row["dump"], row["period"]): row["volume_m3"] for row in self.stage_rows(made[1]) if not row["finding"]}
        for key, volume in self.hand_cumulative().items():
            self.assertAlmostEqual(found[key], volume, delta=1e-6 * max(volume, 1.0), msg=str(key))
        plan = self.made["plan"]
        without = dataclasses.replace(plan, openings=tuple(item for item in plan.openings if (item.period, item.dump) != ("mar", SECOND)))
        self.edit_plan(without)
        self.assertIn(("dataset_changed", self.plan_store.OPEN_TABLE), self.stale_causes(made[0]))
        with self.project.read() as conn:
            self.assertIn("destinos abiertos del plan del balance", _module("reserves.balance_card").read_version_balances(conn, self.v01.uid, language="es")[0].stale_cause)
        made = self.recompute_all()
        rows = self.balance_rows(made[0])
        self.assertEqual(rows, self.balance_store.balance_calculate(self.balance_store.prepare_balance(self.project, self.balance_store.BalanceRequest(CODE), version=self.v01.uid)).rows,
                         "recalcular da lo que da calcular de nuevo")
        self.assertFalse([row for row in rows if (row.period, row.dump, row.quantity) == ("mar", SECOND, "placed_m3") and row.value], "en marzo el segundo destino ya no recibe nada")
        self.edit_plan(plan)
        made = self.recompute_all()
        again = self.balance_rows(made[0])
        self.assertTrue([row for row in again if (row.period, row.dump, row.quantity) == ("mar", SECOND, "placed_m3")])
        self.assertAlmostEqual(self.value(again, "mar", "deficit_m3", cumulative=True), hand.periods[-1].carry_m3, delta=1e-6 * max(hand.periods[-1].carry_m3, 1.0))
        self.assertEqual((self.stale_report(), self.recompute_plan()), ([], []))
        REPORT.append("RF-031-15: cambiar una cubicación y una apertura rehace el balance y el estado con lo de hoy")

    # --- m: HT-9, cerrar un destino al volumen del balance ----------------------------------------------------------

    def test_m_closing_a_dump_to_the_volume_of_the_balance_remakes_the_dump_and_its_state_and_not_the_balance(self) -> None:
        """CE-031-02, RF-031-05, RF-031-13, RF-008-26, ADR-0025 §5 (S-4, HT-9): una persona cierra la segunda escombrera **al volumen que le colocó el balance** (dos parámetros suyos con su motivo, no un cálculo que
        cambia un parámetro): el destino y su estado quedan obsoletos, «Recalcular lo obsoleto» los rehace y la superficie contiene el volumen a ≤ 0,1 % con el último banco parcial solo en el interior; **su curva
        de capacidad no cambia de contenido y el balance no se rehace** (RF-008-26: se le quita la marca) y todo queda vigente."""
        target = round(self.hand_cumulative()[(SECOND, "mar")], 1)
        self.assertGreater(target, 0.0)
        second, balance, stage = self.operation_uid(SECOND), self.current_balance(), self.current_stage()
        curve = self.sha("des_dcc_dmp_002")
        with self.project.write_transaction() as conn:
            self.entity_store.set_entity_params(self.project, (self.entity_store.EntityParamRow(self.dump_key(SECOND, "target_volume_m3"), "target_volume_m3", target, SOURCE, "person",
                                                                                                  "Cerrar al volumen del balance"),), version=self.v01.uid, decided_by=PERSON, conn=conn)
        self.change(self.dump_key(SECOND, "closing"), "volume", version=self.v01, reason="Cerrar al volumen del balance")
        self.assertIn(("parameter_changed", self.dump_key(SECOND, "closing")), self.stale_causes(second))
        before = self.digest()
        made = self.recompute_all()
        self.assertNotEqual(self.digest(), before)
        REPORT.append(f"HT-9: cerrar la segunda escombrera al volumen del balance ({target:,.1f} m³) rehace {[self.op_type_of(uid) for uid in made]}")
        self.assertEqual([self.op_type_of(uid) for uid in made][0], self.dprov.DUMP)
        self.assertEqual(self.sha("des_dcc_dmp_002"), curve, "la curva de capacidad no cambia de contenido")
        self.assertEqual(self.current_balance(), balance, "el balance no se rehace: su curva es la misma (RF-008-26)")
        self.assertEqual((self.stale_report(), self.recompute_plan()), ([], []))
        surface, support = self.dump_surface(NAME_B), self.dump_surface(NAME_A)
        volume = math.fsum((surface - support)[inside(D2_BOX)].tolist()) * CELL_M2
        self.assertLessEqual(abs(volume / target - 1.0), TOLERANCE, f"{(volume / target - 1.0) * 100:+.4f} %")
        self.assertEqual(self.dump_store.dump_parameters(self.project, self.v01, SECOND)["closing"], "volume")
        self.assertNotEqual(self.current_stage(), stage, "el estado lee los parámetros del destino: se rehace")

    # --- n: V02, «se apoya en» una plataforma ---------------------------------------------------------------------

    def test_n_a_dump_on_a_platform_notes_it_as_what_it_rests_on(self) -> None:
        """RF-015-15, RF-031-01, RF-031-20, D-4 (V02): una escombrera que parte de la superficie de una plataforma la anota como **su apoyo** (su superficie con el papel ``supported_on`` y la cifra de lo que
        apoya), el marco lista el destino entre lo que se apoya en la plataforma y viceversa, el destino **no corta la plataforma** (menos de 1 m³) y la capa de entidades de la versión enseña las dos."""
        fields = self.dmodel.PlatformFields(layer=PLATFORM_LAYER, start_level_field="cota_inicial", gradient_field="pendiente", width_field="ancho")
        asked = self.dmodel.PlatformRequest("Plataforma", fields, "Plataforma bajo la escombrera", self.terrain["llano_p"], mode="cut_fill", edge_angle_deg=35.0, reach_m=10.0)
        platform = drain(self.dsteps.platform_run(self.project, asked, masks=self.masks[self.v02.uid], version=self.v02.uid)).create(decided_by=PERSON)
        self.assertTrue(platform is not None)
        request = self.request("Escombrera sobre la plataforma", layer=PLATFORM_DUMP_LAYER, start="entity:PLT-001")
        prepared, outcome = self.calculate(request, self.v02)
        stored = self.create(request, prepared, outcome, self.v02)
        uid = str(stored.handle.uid)
        self.assertEqual(prepared.code, "DMP-001")
        platform_surface = self.dprov.dataset_name(self.dprov.ENTITY_SURFACE_GRID, "Plataforma")
        found = self.inputs(uid)
        self.assertIn((platform_surface, self.dprov.SUPPORTED_ON_ROLE), found)
        self.assertIn((platform_surface, "surface"), found)
        supported = [(json.loads(scope), value) for key, scope, value in self.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", uid) if key == self.dprov.SUPPORTED_M3]
        self.assertEqual(len(supported), 1)
        self.assertGreater(supported[0][1], 0.0)
        self.assertEqual(supported[0][0]["entity"], "PLT-001")
        rests = self.entities.dependencies_of(self.project, self.v02.uid, "DMP-001")
        self.assertIn(("PLT-001", self.dprov.SUPPORTED_ON_ROLE), [(item.entity, role) for item in rests for role in item.roles])
        dependents = self.entities.dependents(self.project, self.v02.uid, "PLT-001")
        self.assertEqual([(item.name, item.op_type) for item in dependents], [("Escombrera sobre la plataforma", self.dprov.DUMP)])
        self.assertGreater(dependents[0].volume_m3, 0.0)
        self.assertEqual(dependents[0].state, self.entities.EntityState.CURRENT)
        surface, base = self.dump_surface("Escombrera sobre la plataforma", self.v02), self.dump_surface("Plataforma", self.v02)
        self.assertGreater(float(np.minimum(surface - base, 0.0).sum()) * CELL_M2, -1.0, "no corta la plataforma")
        drain(self.entity_store.entity_layer_steps(self.project, self.v02.uid))
        with self.project.read() as conn:
            layer = {item.code: item for item in self.entity_layer.read_entity_layer(conn, "des_enl_v02")}
        self.assertEqual({code: item.kind for code, item in layer.items()}, {"PLT-001": self.entities.EntityKind.PLATFORM, "DMP-001": self.entities.EntityKind.DUMP})
        self.assertEqual(self.rows("SELECT count(*) FROM gb_operation WHERE op_type = ?", self.dprov.DECLARE_CONSTRAINTS), [(0,)])
        REPORT.append(f"RF-015-15: la escombrera sobre la plataforma la anota como su apoyo ({supported[0][1]:,.1f} m³ apoyados)")

    # --- o: V03, la vaguada -------------------------------------------------------------------------------------------

    def test_o_a_dump_that_closes_a_valley_creates_one_pond_with_its_overflow_level_and_invents_no_outlet(self) -> None:
        """CE-031-05, RF-031-08, RF-031-19, D-5, RF-031-20 (V03): la escombrera cuya coronación (1.008 m) cierra la vaguada de ``dump_data`` (en la rejilla de 2 m) crea **una** depresión con su cota de desborde exacta
        (la de la coronación), su área y su volumen **iguales a los de un llenado independiente** (la inundación a 1.008 m de la superficie guardada, con 4 vecinos) y su lugar aguas arriba del perímetro; **no
        añade ningún desagüe ni corrige la superficie** (fuera del perímetro es el terreno, bit a bit) y la depresión sale en la tabla de hallazgos y en las cifras."""
        asked = self.request("Escombrera de la vaguada", layer=VALLEY_LAYER, start=self.terrain["vaguada"], max_crown_m=dd.VALLEY_CREST_M)
        prepared, outcome = self.calculate(asked, self.v03)
        stored = self.create(asked, prepared, outcome, self.v03)
        uid = str(stored.handle.uid)
        self.assertEqual(len(outcome.depressions), 1)
        pond = outcome.depressions[0]
        self.assertEqual(pond.spill_level_m, dd.VALLEY_CREST_M)
        terrain = valley_terrain()
        surface = self.dump_surface(asked.name, self.v03)
        outside = ~inside(VALLEY_BOX)
        self.assertTrue(np.array_equal(surface[outside], terrain[outside]), "fuera del perímetro, el terreno: ninguna corrección")
        place = local(np.array([pond.place]))[0]
        self.assertGreater(local(np.array([pond.centroid]))[0][1], VALLEY_BOX[3], "aguas arriba del destino: su centroide, al norte de su perímetro")
        self.assertGreater(place[1], VALLEY_BOX[3] - 2.0 * STEP_M, "y su celda más baja, en el pie de la primera cara")
        level = dd.VALLEY_CREST_M
        row, col = int((SIZE_M - place[1]) // STEP_M), int(place[0] // STEP_M)
        low = surface < level
        self.assertTrue(low[row, col])
        seen = np.zeros(surface.shape, dtype=bool)
        stack = [(row, col)]
        seen[row, col] = True
        while stack:
            r, c = stack.pop()
            for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                if 0 <= nr < CELLS and 0 <= nc < CELLS and low[nr, nc] and not seen[nr, nc]:
                    seen[nr, nc] = True
                    stack.append((nr, nc))
        self.assertFalse(bool(seen[0].any() or seen[-1].any() or seen[:, 0].any() or seen[:, -1].any()), "la charca no llega al borde del dato: no hay desagüe")
        depressed = seen & ((level - surface) > E_M)
        volume = math.fsum((level - surface)[depressed].tolist()) * CELL_M2
        self.assertEqual(pond.area_m2, float(depressed.sum()) * CELL_M2)
        self.assertLessEqual(abs(pond.volume_m3 - volume), 1e-6 * volume)
        self.assertGreater(pond.volume_m3, 0.0)
        rows = [row for row in self.table(FIRST, self.dprov.DUMP_FINDINGS_TABLE, "V03") if row[0] == "des.dump_depression"]
        self.assertEqual(len(rows), 1)
        figures = {key: value for (key, _scope), value in self.figures_of(uid).items()}
        self.assertEqual((figures["des.dump_depressions"], figures["des.dump_depression_m3"]), (1.0, pond.volume_m3))
        self.assertEqual(self.rows("SELECT count(*) FROM gb_parameter WHERE key LIKE 'des.dump.%.sinks'"), [(0,)], "ningún sumidero declarado: ningún desagüe ficticio")
        REPORT.append(f"CE-031-05 (vaguada): una charca de {pond.volume_m3:,.1f} m³, {pond.area_m2:,.0f} m², desborde {pond.spill_level_m:,.1f} m (independiente: {volume:,.1f} m³)")

    # --- p: V04, el ciclo con la 022 -----------------------------------------------------------------------------------

    def excavation_name(self, period: str) -> str:
        return str(self.rprov.dataset_name(self.rprov.ADVANCE_EXCAVATION, f"{PLAN_022}_{period}"))

    def write_plan_022(self, fills: tuple[str, ...], supersedes: str | None, version: Any) -> Any:
        """La operación ``res.advances`` de prueba: escribe la excavación de cada periodo (siempre **los mismos valores**) y **consume los estados** ``fills`` como su relleno declarado."""
        arrays = {"feb": flat(GROUND), "ene": flat(LOWER)}
        inputs = tuple(self.operations.Use(name, self.rprov.advance_fill_role("relleno")) for name in fills)
        handle = self.operations.begin_operation(self.project, self.rprov.ADVANCES, settings={"code": PLAN_022, "name": "Plan de avances", "fill": list(fills)}, inputs=inputs, executor="blender",
                                                 version=version.uid, supersedes=supersedes)
        record = self.project.record
        grid = self.gis_grid.project_grid(record.window, float(record.grid_step_m))
        crs, vertical = self.gis_store.project_references(self.project)
        with self.res_store.ResultWriter(self.project, handle) as out:
            for period in SPAN:
                final = self.folder / "temporal" / f"exc_{period}_{handle.uid}.tif"
                digest = drive(self.advance_figures.write_surface_steps(self.gis_raster.Raster(grid, arrays[period], crs, vertical), final, self.gis_writer.temporary_path(final)))
                out.adopt_grid(self.rprov.ADVANCE_EXCAVATION, f"{PLAN_022}_{period}", self.gis_writer.temporary_path(final), digest)
            out.commit(message="Excavaciones de prueba del plan de la 022")
        return handle

    def hand_made_plan_022(self, request: Any) -> Any:
        """La función de recálculo de ``res.advances`` de la prueba: lo mismo que escribió, con los estados que declaraban sus ajustes que **siguen vigentes**."""
        wanted = tuple(request.settings.get("fill") or ())
        with request.project.read() as conn:
            found = tuple(name for name in wanted if conn.execute("SELECT 1 FROM gb_dataset WHERE name = ? AND status = 'current'", (name,)).fetchone())
        return self.write_plan_022(found, request.operation_uid, self.v04)

    def cycle_ops(self) -> dict[str, str]:
        """Las operaciones vigentes del ciclo de V04: el destino, el balance, el estado y el plan."""
        return {"dump": self.operation_uid("DMP-001", self.v04), "balance": self.current_of(self.rprov.BALANCE, code=CYCLE_CODE), "stage": self.current_of(self.dprov.DUMP_STAGE, name="Estados del hueco"),
                "plan": self.current_of(self.rprov.ADVANCES)}

    def test_p_the_cycle_with_a_plan_of_the_022_settles_by_itself_with_the_states_declared_as_its_fill(self) -> None:
        """H-19, T-4, RF-031-13, RF-031-17, RF-022-15, RF-008-26 (V04): un relleno de hueco cuyos apoyos son las excavaciones de un plan de la 022 (una operación ``res.advances`` de prueba, con su función de
        recálculo), un balance sobre su curva, **los estados** del hueco y el plan declarándolos como su relleno: **cerrar el ciclo no deja nada obsoleto**; cambiar el derrame del hueco deja obsoletos el destino, el
        balance, el estado y el plan y «Recalcular lo obsoleto» (varias pasadas, con tope) los rehace **en el orden del ciclo** y no queda nada obsoleto, **con la excavación con el mismo hash**; con un K, igual."""
        old_def = self.contract.OPERATIONS[self.rprov.ADVANCES]
        self.contract._OPERATIONS[self.rprov.ADVANCES] = dataclasses.replace(old_def, recompute=self.hand_made_plan_022)  # noqa: SLF001
        self.addCleanup(self.contract._OPERATIONS.__setitem__, self.rprov.ADVANCES, old_def)  # noqa: SLF001
        plan = self.write_plan_022((), None, self.v04)
        asked = self.request("Relleno del ciclo", layer=CYCLE_LAYER, kind="hole", start=self.terrain["llano_ciclo"], priority=1, max_crown_m=GROUND,
                             period_supports=tuple((period, self.excavation_name(period)) for period in SPAN))
        prepared, outcome = self.calculate(asked, self.v04)
        self.create(asked, prepared, outcome, self.v04)
        self.assertEqual(prepared.code, "DMP-001")
        feb, ene = (self.dump_model.capacity_of(outcome.curve, period) for period in SPAN)
        self.assertEqual(feb, 0.0)
        self.assertGreater(ene, 0.0)
        sources = {"feb": "Cubicación c feb", "ene": "Cubicación c ene"}
        volumes = {"feb": {"u1": 1000.0, "u2": 0.0}, "ene": {"u1": round(0.3 * ene / SWELL["u1"], 1), "u2": round(0.2 * ene / SWELL["u2"], 1)}}
        for period in SPAN:
            self.write_cubication(sources[period], volumes[period], version=self.v04)
        v01_balance, v01_hashes = self.current_balance(), None
        v01_hashes = self.hashes_of(v01_balance)
        self.make_plan(CYCLE_CODE, SPAN, tuple((period, "DMP-001") for period in SPAN), SHOWN, sources, version=self.v04)
        self.assertEqual({kind for kind, _name in self.stale_causes(v01_balance)}, {"dataset_changed"}, "las tablas del plan son de todo el proyecto: otro plan deja obsoleto el balance del primero")
        self.recompute_all()
        self.assertEqual(self.hashes_of(self.current_balance()), v01_hashes, "…y rehacerlo da la misma tabla, bit a bit")
        self.assertEqual((self.stale_report(), self.recompute_plan()), ([], []))
        calculation = self.balance_store.balance_calculate(self.balance_store.prepare_balance(self.project, self.balance_store.BalanceRequest(CYCLE_CODE), version=self.v04.uid))
        self.balance_store.create_balance(self.project, calculation, decided_by=PERSON)
        balance_name = self.rprov.dataset_name(self.rprov.BALANCE_TABLE, CYCLE_CODE)
        stage_request = self.stage_store.StageRequest(name="Estados del hueco", balance=balance_name, excavations=tuple((period, self.excavation_name(period)) for period in SPAN))
        self.stage_store.create_stage(self.project, self.stage_store.prepare_stage(self.project, stage_request, version=self.v04.uid))
        stage_names = tuple(str(name) for (name,) in self.rows("SELECT d.name FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' "
                                                                "AND io.role = 'dump_stage' ORDER BY io.fid", self.current_of(self.dprov.DUMP_STAGE, name="Estados del hueco")))
        self.assertTrue(stage_names, "el hueco tiene algún estado con volumen")
        self.write_plan_022(stage_names, self.current_of(self.rprov.ADVANCES), self.v04)
        ops = self.cycle_ops()
        for name in stage_names:
            self.assertIn((name, self.rprov.advance_fill_role("relleno")), self.inputs(ops["plan"]))
        self.assertEqual({name for name, role in self.inputs(ops["dump"]) if role == self.dprov.SURFACE_ROLE and name.startswith("res_exc_")}, {self.excavation_name(period) for period in SPAN})
        self.assertIn((balance_name, "balance"), self.inputs(ops["stage"]))
        self.assertEqual((self.stale_report(), self.recompute_plan()), ([], []), "cerrar el ciclo (declarar el relleno) no deja nada obsoleto")
        excavations = {period: self.sha(self.excavation_name(period)) for period in SPAN}
        # un derrame
        self.change(self.dump_key("DMP-001", "spill_m"), 4.0, version=self.v04, reason="Se cambia el derrame del hueco")
        for key in ("dump", "balance", "stage"):
            self.assertTrue(self.stale_causes(ops[key]), key)
        self.assertEqual(self.recompute_plan(), [(self.dprov.DUMP,), (self.rprov.BALANCE,), (self.dprov.DUMP_STAGE,), (self.rprov.ADVANCES,)])
        outcome_settled = self.settle()
        self.assertEqual([(result.unit.op_types, result.status) for result in outcome_settled.results],
                         [((self.dprov.DUMP,), self.recompute.UnitStatus.DONE), ((self.rprov.BALANCE,), self.recompute.UnitStatus.DONE), ((self.dprov.DUMP_STAGE,), self.recompute.UnitStatus.DONE),
                          ((self.rprov.ADVANCES,), self.recompute.UnitStatus.DONE)], "en el orden del ciclo")
        self.assertFalse(outcome_settled.limit_reached)
        self.assertEqual((self.stale_report(), self.recompute_plan()), ([], []), "todo vigente: el ciclo se asienta")
        after = self.cycle_ops()
        self.assertTrue(all(after[key] != ops[key] for key in ops), "cada una se rehízo")
        self.assertEqual({period: self.sha(self.excavation_name(period)) for period in SPAN}, excavations, "la excavación no cambia: la marca se quita")
        for name in stage_names:
            self.assertIn((name, self.rprov.advance_fill_role("relleno")), self.inputs(after["plan"]), "el plan sigue declarando los estados")
        self.assertEqual(self.capacity_of_cycle(), self.capacity_of_curve("DMP-001", "V04", "ene"), "el balance lee la curva nueva del hueco")
        # un K (project-wide: también el balance de V01 queda obsoleto y se rehace)
        self.change(self.swell_key("u2"), 1.37, reason="Se ajusta el K de la unidad 2 con el ciclo declarado")
        self.made["swell"]["u2"] = 1.37
        self.assertTrue(self.stale_causes(after["balance"]))
        outcome_settled = self.settle()
        self.assertTrue(outcome_settled.results)
        self.assertEqual([result.status for result in outcome_settled.results], [self.recompute.UnitStatus.DONE] * len(outcome_settled.results), list(outcome_settled.results))
        self.assertFalse(outcome_settled.limit_reached)
        self.assertEqual((self.stale_report(), self.recompute_plan()), ([], []))
        self.assertNotEqual(self.cycle_ops()["balance"], after["balance"])
        self.assertEqual({period: self.sha(self.excavation_name(period)) for period in SPAN}, excavations)
        REPORT.append(f"H-19, T-4: el ciclo de {len(ops)} operaciones se asienta con un derrame y con un K ({outcome_settled.passes} pasadas la última vez)")

    def capacity_of_cycle(self) -> float:
        """La capacidad de ``ene`` del hueco que lee el balance del ciclo (su fila ``capacity_m3``)."""
        (name,) = [row[0] for row in self.rows("SELECT d.name FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out'",
                                                self.current_of(self.rprov.BALANCE, code=CYCLE_CODE))]
        (locator,) = self.rows("SELECT locator FROM gb_dataset WHERE name = ? AND status = 'current' AND version_uid = ?", name, self.v04.uid)[0]
        with self.project.read() as conn:
            rows = self.balance_store.read_balance_rows(conn, locator)
        found = [row.value for row in rows if (row.period, row.cumulative, row.dump, row.unit, row.quantity) == ("ene", False, "DMP-001", None, "capacity_m3")]
        return float(found[0])

    # --- q: lo congelado, otra vez -------------------------------------------------------------------------------------

    def test_q_what_was_frozen_in_v01_still_reproduces_after_everything_else(self) -> None:
        """RF-009-11, RF-031-13: tras cambiar un K, un perímetro, un periodo, una apertura y el cierre de un destino, y tras el ciclo de V04, ``V01.r1`` sigue siendo lo que se congeló: sus datos y sus
        cifras no cambiaron y reproducirla da de cada destino, del balance y de los estados el mismo hash y las mismas cifras."""
        self.assertEqual(self.frozen_snapshot(self.made["r1"]), self.made["r1_snapshot"])
        report = self.assert_reproduced(self.made["r1"], self.ROLES)
        REPORT.append(f"RF-009-11: al final, V01.r1 se reproduce igual: {len(report.outputs)} salidas y {len(report.figures)} cifras")
        self.assertEqual((self.stale_report(), self.recompute_plan()), ([], []))
