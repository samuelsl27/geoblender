# SPDX-License-Identifier: GPL-3.0-or-later
"""HITO H2 de las fases y los avances: E1 a E6 en ``blender -b`` con CE-022-01 a CE-022-06 (spec 022, T34; HU-022-1 a HU-022-5; RF-022-01, RF-022-02, RF-022-03, RF-022-04, RF-022-05, RF-022-06, RF-022-07, RF-022-08, RF-022-09, RF-022-10, RF-022-11, RF-022-12, RF-022-14, RF-022-15, RF-022-16, RF-022-17, RF-022-19, RF-022-20, RF-022-22, RF-022-23, RF-022-25, RF-022-29; RF-009-11; plan 022 §7.1 y §7.5).

Sin pantalla y **sin las órdenes de la interfaz** (llegan en T39 a T43): las fases y los avances se calculan, se crean, se recalculan, se congelan y se reproducen con las funciones del dominio
(``reserves.phases_store``, ``reserves.plan_store``, ``reserves.advance_store``, ``advance_run``, ``advance_create``, ``advance_tonnage_op``, ``core.versions``…) **tal como las deja registradas la
extensión habilitada** (las funciones de recalcular y de reproducir de ``bl.ops.res`` y ``bl.ops.des``, con sus colas de pasos, que en ``blender -b`` se mueven a mano con ``res_tick`` y
``des_tick``), sobre un proyecto de verdad creado con ``core.project``: si las fases o los avances no se crean, recalculan o reproducen bien aquí, un fallo de la interfaz ya no se confundiría con
uno del dominio. Quedan fuera, con su tarea: las capas para QGIS y el GeoTIFF (T35), el CSV (T36), el catálogo y el menú (T39) y las fichas (T37).

El proyecto: la ventana de 400 × 400 m con celdas de 2 m (200 × 200); la partida plana a 1.100 m y la final plana a 1.020 m; las ocho unidades de ``plan_data`` entre ellas, con sus densidades
y K; el perfil de banco 9/3,5/75/60 (y otro con la berma de 6,5 m); las fases A, B y C dibujadas (la C no cuenta), las marcas y el recinto de CE-022-01, la capa dibujada de CE-022-02, las líneas de
arranque, un relleno y una escombrera, una restaurada a 1.050 m y, para la pista de la 017, su perfil, su capa de puntos y las máscaras de las restricciones. Los datos puros, los de
``tests.support.plan_data`` (solo numpy: no cargan una segunda copia del paquete, ``docs/trampas.md`` §4); las cuentas, **a mano y celda a celda** (la escalera rígida y las toneladas por unidad,
el MDT con el relleno, la escombrera y la restauración, el estéril esponjado y el déficit), como en los hitos sin Blender (``tests/unit/reserves/milestone_plan_h1.py``), que este no sustituye: aquí
se repite lo que no cabe sin la extensión registrada.

Una sola historia, en el orden de las letras (el proyecto es de la clase; cada prueba parte de lo que dejó la anterior). **V01**:

- **a** (E1; CE-022-01; RF-022-01, RF-022-02, RF-022-03, RF-022-06, RF-022-07, RF-022-25): cinco marcas y sus reglas dan la partición simplificada a 2 m, creada: Σ áreas = recinto, la tabla de vértices y la operación con sus cifras.
- **b** (E2; CE-022-02; RF-022-04, RF-022-05): una capa dibujada con un hueco de 4,5 m², un solape de 2,5 m² y un área vieja se comprueba sin escribir y se repara en una partición nueva.
- **c** (E3; CE-022-03; RF-022-08, RF-022-09, RF-022-10, RF-022-11, RF-022-12, RF-022-29): el plan de dos frentes 50/50 en cuatro periodos proporcionales al tiempo (el segundo, también por distancia), preparado y calculado **sin
  escribir nada**: cada periodo dentro de la tolerancia, las fechas y lo alcanzado en la posición del frente, a mano.
- **d** (E3, E4, E5; CE-022-05, CE-022-06; RF-022-15, RF-022-16, RF-022-19, RF-022-20, RF-022-22, RF-022-23, RF-022-25, RF-022-29): los avances creados (cancelar a mitad no deja nada): el MDT de cada avance, las áreas «a dos estados» y
  Σ avances = directa, a mano; el aviso de capacidad con su déficit, sin impedir crear; las toneladas encadenadas con K; las paredes en su lugar.
- **e** (E5; CE-022-05; RF-022-17): una pista de la 017 grabada en el MDT de un avance.
- **f** (E6; CE-022-04; RF-022-09, RF-022-25): congelar, cambiar la producción y la propiedad, «Recalcular lo obsoleto» y reproducir lo congelado bit a bit (las fases también).
- **g** (E3; CE-022-04; RF-022-14, RF-022-25): el contorno de un avance corregido a mano y recalculado: la diferencia del avance y los posteriores recalibrados; congelar y reproducir; un K.
- **h** (E4, E5; CE-022-05, CE-022-06; RF-022-16, RF-022-19): la restauración a 50 m y una berma cortada por un relleno, en su lugar y sin que nada se corrija.

Las cifras medidas dentro de Blender (tiempos, mayor paso, memoria y disco) se escriben a la salida de errores al terminar el módulo.

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import datetime
import hashlib
import importlib
import json
import math
import shutil
import sqlite3
import sys
import tempfile
import time
import tracemalloc
import unittest
from dataclasses import replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import bpy
import numpy as np

from tests.support import blender_ext
from tests.support import plan_data as pdata
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.trees import remove_tree

PERSON = "Samuel (IMGA)"
REASON = "Prueba del hito H2 de las fases y los avances"
SOURCE = "Valores sintéticos de prueba"
LAYERS_TYPE = "gis.test_plan_h2"
WEST = 700_000.0
SOUTH = 4_400_000.0
SIZE_M = 400.0
STEP_M = 2.0
CELLS = int(SIZE_M / STEP_M)
GROUND, FLOOR, RESTORED = 1100.0, 1020.0, 1050.0
PRODUCTION_T = 100_000.0
PERIODS = ("a1", "a2", "a3", "a4")
FRONTS = ("f1", "f2")
PROFILE = "p"
PROFILE_WIDE = "q"
PROFILE_VALUES = {"height_m": pdata.FRONT_PROFILE.h_m, "face_deg": pdata.FRONT_PROFILE.face_deg, "berm_m": pdata.FRONT_PROFILE.berm_m, "anchor_m": pdata.FRONT_PROFILE.anchor_m}
WIDE_PROFILE = pdata.FrontProfile(h_m=9.0, face_deg=75.0, berm_m=6.5, anchor_m=1004.0)
"""Un perfil con la berma de 8 m: con celdas de 2 m, la comprobación de bermas estrechas necesita B ≥ 6 m (su disco ha de caber una celda)."""
WIDE_VALUES = {"height_m": WIDE_PROFILE.h_m, "face_deg": WIDE_PROFILE.face_deg, "berm_m": WIDE_PROFILE.berm_m, "anchor_m": WIDE_PROFILE.anchor_m}
PHASE_COLUMNS = (("nombre", "TEXT"), ("orden", "INTEGER"), ("papel", "TEXT"), ("cuenta", "INTEGER"), ("resto", "INTEGER"), ("nota", "DOUBLE"))
FRONT_COLUMNS = (("frente", "TEXT"), ("nota", "TEXT"))
RULES = {"dilation_m": 10.0, "extension_m": 10.0, "min_width_m": 5.0, "min_area_m2": 100.0, "simplify_m": 2.0}
FIELDS = {"name_field": "nombre", "order_field": "orden", "role_field": "papel", "counts_field": "cuenta", "rest_field": "resto"}
SHIFT = (100.0, 100.0)
"""Dónde cae el recinto de 200 m de ``plan_data`` en la ventana: de (100, 100) a (300, 300)."""
MIB = 1024 * 1024
REPORT: list[str] = []
BY_HAND = {"source": SOURCE, "source_kind": "document", "decided_by": PERSON}
ROAD_PROFILE_VALUES = {"vehicle_width_m": 4.5, "lane_factor": 3.0, "shoulder_m": 1.25, "berm_m": 2.5, "max_gradient_pct": 10.0, "station_step_m": 1.0, "max_mean_gradient_pct": 10.0,
                       "curve_radius_m": 18.0, "min_radius_m": 14.0, "cut_angle_deg": 53.0, "fill_angle_deg": 31.0, "reach_m": 48.0, "class": "Pista de transporte"}
"""El perfil de pista de las pruebas (``spec.md`` de la 017 §11)."""
ROUTE_FIELDS = {"mesh_m": 8.0, "level_step_m": 0.36, "max_cut_fill_m": 11.0, "lambda_per_m": 0.8, "turn_m": 8.0, "margin_m": 48.0, "simplify_m": 8.0, "arrival_tol_m": 0.36,
                "search_budget": 5_000_000}


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def absolute(points: Any, shift: tuple[float, float] = (0.0, 0.0)) -> np.ndarray:
    """Los puntos locales (m desde la esquina suroeste, más ``shift``) como absolutos float64 ``(k, 2)``."""
    return np.asarray(points, dtype=np.float64).reshape(-1, 2) + np.array([WEST + shift[0], SOUTH + shift[1]])


def closed(ring: np.ndarray) -> np.ndarray:
    """El anillo con su primer vértice repetido al final (como los guarda un GeoPackage)."""
    return np.vstack([ring, ring[:1]])


def rect_entity(x_lo: float, y_lo: float, x_hi: float, y_hi: float, shift: tuple[float, float] = (0.0, 0.0)) -> tuple[tuple[np.ndarray, ...], ...]:
    """Un polígono rectangular (un anillo cerrado) en absolutas."""
    return ((closed(absolute(pdata.rect_ring(x_lo, y_lo, x_hi, y_hi), shift)),),)


def line_entity(*points: tuple[float, float]) -> tuple[tuple[np.ndarray, ...], ...]:
    return ((absolute(points),),)


def point_entity(x: float, y: float) -> tuple[tuple[np.ndarray, ...], ...]:
    return ((absolute([(x, y)]),),)


def centers() -> tuple[np.ndarray, np.ndarray]:
    """Los centros de celda locales ``(x, y)`` de la ventana (la fila 0 es el norte)."""
    index = np.arange(CELLS, dtype=np.float64)
    return np.meshgrid(STEP_M * index + STEP_M / 2, SIZE_M - (STEP_M * index + STEP_M / 2))


def flat(z: float) -> np.ndarray:
    return np.full((CELLS, CELLS), z, dtype=np.float64)


def block(box: tuple[float, float, float, float], inside: float) -> np.ndarray:
    """Una superficie que vale ``inside`` en las celdas con el centro dentro de la caja local ``(oeste, sur, este, norte)`` y ``NaN`` en las demás."""
    x, y = centers()
    found = np.full((CELLS, CELLS), np.nan, dtype=np.float64)
    found[(x > box[0]) & (x < box[2]) & (y > box[1]) & (y < box[3])] = inside
    return found


def shoelace(ring: np.ndarray) -> float:
    x, y = ring[:, 0], ring[:, 1]
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2.0)


def file_sha256(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def drain(steps: Any) -> Any:
    """Los pasos de ``steps`` hasta el final: lo último que llevó un ``Progress`` en ``result``."""
    found = None
    for step in steps:
        found = step.result if step.result is not None else found
    return found


def drive(work: Any) -> Any:
    """Lo que devuelve un generador de unidades de preparación."""
    while True:
        try:
            next(work)
        except StopIteration as stop:
            return stop.value


THICKNESS = (GROUND - FLOOR) / len(pdata.COLUMN)
Z_REF = pdata.reference_level_by_hand(pdata.FRONT_PROFILE, GROUND)
"""La cota de referencia del frente a mano: el ancla más un número entero de bancos justo por encima del terreno (1.103 m)."""


def tonnes_per_m2(depth_m: float) -> float:
    """Las toneladas útiles por m² de una excavación de ``depth_m`` desde el suelo: cada unidad útil aporta su densidad por lo que se corta de su espesor (a mano)."""
    return sum(item.density_t_m3 * min(max(depth_m - number * THICKNESS, 0.0), THICKNESS) for number, item in enumerate(pdata.COLUMN) if item.useful)


def hand_depths(start_x: float, end_x: float, crest_m: float, profile: Any = pdata.FRONT_PROFILE) -> np.ndarray:
    """La profundidad excavada por columna de celdas (la de cada centro ``x``) con la cresta a ``crest_m`` de la línea de arranque ``start_x``, en el dominio ``(start_x, end_x)``: la escalera
    rígida de ``plan_data`` a la distancia ``u`` detrás de la cresta (cero delante de ella y fuera del dominio)."""
    x = np.arange(CELLS) * STEP_M + STEP_M / 2
    depth = np.zeros(CELLS)
    for column, value in enumerate(x):
        u = start_x + crest_m - value
        if start_x < value < end_x and u > 0.0:
            depth[column] = pdata.depth_by_hand(u, profile, Z_REF, GROUND, FLOOR)
    return depth


def hand_reached(start_x: float, end_x: float, crest_m: float, rows: int = 50) -> float:
    """Las toneladas útiles excavadas con la cresta a ``crest_m``: Σ de las toneladas por m² de cada celda por su área (``rows`` filas de 2 m de ancho, 100 m de dominio en ``y``)."""
    return math.fsum(tonnes_per_m2(float(value)) for value in hand_depths(start_x, end_x, crest_m)) * rows * STEP_M * STEP_M


def waste_swollen_per_m2(depth_m: float) -> float:
    """Los m³ esponjados de estéril por m² de una excavación de ``depth_m``: lo que se corta de cada unidad estéril por su K (a mano)."""
    return sum(item.swell * min(max(depth_m - number * THICKNESS, 0.0), THICKNESS) for number, item in enumerate(pdata.COLUMN) if not item.useful)


def hand_waste_swollen(start_x: float, end_x: float, crest_m: float, rows: int = 50) -> float:
    """El estéril esponjado (m³) de la excavación de un frente con la cresta a ``crest_m``, celda a celda (a mano)."""
    return math.fsum(waste_swollen_per_m2(float(value)) for value in hand_depths(start_x, end_x, crest_m)) * rows * STEP_M * STEP_M


DOMAINS = {"f1": (10.0, 110.0), "f2": (110.0, 210.0)}
"""El dominio en ``x`` de cada frente (las fases A y B, de 100 m de ``y``: de 10 a 110 m)."""


def hand_mdts(crests: dict[tuple[str, str], float], fills: dict[str, np.ndarray], *, lag_m: float = 5.0, angle_deg: float = 45.0, profile: Any = pdata.FRONT_PROFILE) -> list[dict[str, Any]]:
    """El MDT de cada periodo **a mano, celda a celda**, de las posiciones de los frentes: la partida, la escalera de cada frente en su dominio, el relleno o la escombrera declarados para el
    periodo (``máx(M, S)`` donde tienen dato) y la restauración progresiva (``mín(R, E + (u − L)·tan α)`` en las celdas excavadas con ``R > E`` y ``u > L``, que se mantiene al avanzar).
    Da por periodo el ``mdt``, lo ``dug`` (las celdas excavadas) y lo ``reached`` (las que llegan a la restaurada)."""
    x = np.arange(CELLS) * STEP_M + STEP_M / 2
    y = SIZE_M - (np.arange(CELLS) * STEP_M + STEP_M / 2)
    xs, ys = np.meshgrid(x, y)
    inside_rows = (ys > 10.0) & (ys < 110.0)
    layer = np.full((CELLS, CELLS), -np.inf)
    found = []
    for period in PERIODS:
        depth = np.zeros((CELLS, CELLS))
        behind = np.full((CELLS, CELLS), -np.inf)
        for front, (x_lo, x_hi) in DOMAINS.items():
            crest = crests[(front, period)]
            per_column = hand_depths(x_lo, x_hi, crest, profile)
            mask = inside_rows & (xs > x_lo) & (xs < x_hi)
            depth = np.where(mask, per_column[None, :], depth)
            behind = np.where(mask, x_lo + crest - xs, behind)
        excavated = GROUND - depth
        mdt = excavated.copy()
        fill = fills.get(period)
        if fill is not None:
            mdt = np.where(np.isfinite(fill), np.maximum(mdt, fill), mdt)
        valid = (depth > 0.0) & (RESTORED > excavated) & (behind > lag_m)
        ramp = np.where(valid, np.minimum(RESTORED, excavated + (behind - lag_m) * math.tan(math.radians(angle_deg))), -np.inf)
        layer = np.maximum(layer, ramp)
        mdt = np.maximum(mdt, layer)
        found.append({"mdt": mdt, "dug": depth > 0.0, "reached": layer >= RESTORED, "excavation": excavated})
    return found


class PlanH2Test(unittest.TestCase):
    """La extensión habilitada una vez y el proyecto de las fases y los avances, para toda la clase (las pruebas, en el orden de sus letras)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.made: dict[str, Any] = {}  # lo que una prueba deja a la siguiente
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        folder = Path(tempfile.mkdtemp(prefix="gb-t34-"))
        cls.addClassCleanup(remove_tree, folder)
        cls.folder = folder
        (folder / "proyectos").mkdir()
        (folder / "temporal").mkdir()
        for name, module in (("ps", "bl.scene.project_session"), ("session", "bl.ops.core_provenance"), ("res_ops", "bl.ops.res"), ("des_ops", "bl.ops.des"), ("i18n", "core.i18n"),
                             ("core_params", "core.params"), ("gis_store", "gis.store"), ("gis_vector", "gis.vector"), ("gis_raster", "gis.raster"), ("gis_grid", "gis.grid"),
                             ("gis_reader", "gis.geotiff.reader"), ("operations", "core.provenance.operations"), ("recompute", "core.provenance.recompute"),
                             ("freeze", "core.versions.freeze"), ("reproduce", "core.versions.reproduce"), ("versions_store", "core.versions.store"),
                             ("registry", "core.datasets.registry"), ("figures_mod", "core.provenance.figures"), ("gwkb", "core.gpkg.wkb"), ("external", "core.datasets.external"),
                             ("phases_store", "reserves.phases_store"), ("plan_model", "reserves.plan_model"), ("plan_store", "reserves.plan_store"),
                             ("advance_store", "reserves.advance_store"), ("advance_run", "reserves.advance_run"), ("advance_create", "reserves.advance_create"),
                             ("advance_recompute", "reserves.advance_recompute"), ("tonnage_op", "reserves.advance_tonnage_op"), ("materials", "reserves.materials"),
                             ("surfaces", "reserves.surfaces"), ("params", "reserves.params"), ("provenance", "reserves.provenance"), ("res_store", "reserves.store"),
                             ("messages", "reserves.messages"), ("volumes", "reserves.volumes"), ("road_model", "design.road_model"), ("road_profiles", "design.road_profiles"),
                             ("dprov", "design.provenance"), ("dparams", "design.params"), ("dmessages", "design.messages"), ("steps", "design.steps"),
                             ("entity_store", "design.entity_store"), ("cmodel", "core.constraints.model"), ("cstore", "core.constraints.store"),
                             ("cprov", "core.constraints.provenance"), ("access", "gis.masks.access")):
            setattr(cls, name, _module(module))
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(WEST, SOUTH, WEST + SIZE_M, SOUTH + SIZE_M), grid_step_m=STEP_M))
        cls.project = core_project.create_project(folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = cls.versions_store.create_version(conn, cls.project, feature="avances", title="Avances", reason=REASON)
            cls.v02, _revision = cls.versions_store.create_version(conn, cls.project, feature="traida", title="Traída", reason=REASON)
        cls.project.refresh_header()
        contract = _module("core.provenance.contract")
        contract.register_operation(contract.OperationDef(LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False))
        cls.addClassCleanup(contract.unregister_operation, LAYERS_TYPE)
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        cls.write_surfaces()
        cls.write_layers()
        cls.declare_values()
        cls.declare_constraints()
        cls.declare_sectors()
        cls.compile_masks()

    # --- El proyecto -----------------------------------------------------------------------------------------------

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
    def write_surfaces(cls) -> None:
        """La partida, la final, las restauradas, un relleno, una escombrera y las bases de las unidades, como rejillas del proyecto."""
        ground, floor = flat(GROUND), flat(FLOOR)
        cls.grids: dict[str, str] = {}
        found: dict[str, np.ndarray] = {"partida": ground, "final": floor, "restaurada_media": flat(RESTORED), "relleno": block((20.0, 20.0, 60.0, 60.0), 1105.0),
                                        "escombrera": block((260.0, 20.0, 300.0, 60.0), 1110.0), "berma": block((150.0, 150.0, 154.0, 154.0), 1103.0)}
        for item, base in zip(pdata.COLUMN, pdata.column_bases(ground, floor), strict=True):
            if base is not None:
                found[f"base_{item.code}"] = base
        for label, values in found.items():
            cls.grids[label] = cls.write_grid(label, values)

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
        """Las fases A, B y C dibujadas, las líneas de arranque, las marcas y el recinto de CE-022-01 y la capa dibujada con defectos de CE-022-02."""
        phases = ((("A", 10.0, 110.0), 1, 1), (("B", 110.0, 210.0), 2, 1), (("C", 210.0, 310.0), 3, 0))
        cls.write_layer("gis_fea_av_fases", "polygon", tuple(rect_entity(x_lo, 10.0, x_hi, 110.0) for (_n, x_lo, x_hi), _o, _c in phases), PHASE_COLUMNS,
                        tuple((name, order, "explotación", counts, 0, (x_hi - x_lo) * 100.0) for (name, x_lo, x_hi), order, counts in phases))
        cls.write_layer("gis_fea_av_recinto", "polygon", (rect_entity(10.0, 10.0, 310.0, 110.0),), (("nombre", "TEXT"),), (("Recinto",),))
        cls.write_layer("gis_fea_av_arranques", "line", (line_entity((10.0, 10.0), (10.0, 110.0)), line_entity((110.0, 10.0), (110.0, 110.0))), FRONT_COLUMNS,
                        (("f1", "oeste de A"), ("f2", "oeste de B")))
        cls.write_layer("gis_fea_av_punto", "point", (point_entity(110.0, 60.0),), FRONT_COLUMNS, (("f2", "centro del borde oeste de B"),))
        marks = [(((closed(absolute(mark.parts[0], SHIFT)),),), mark.name, mark.order, mark.role, int(mark.counts), int(mark.rest), 0.5) for mark in pdata.marks_five()
                 if mark.kind == "polygon"]
        marks.append((rect_entity(90.0, 90.0, 110.0, 110.0, SHIFT), "Resto", 5, "restauración", 1, 1, 0.5))
        cls.write_layer("gis_fea_h2_marcas", "polygon", tuple(item[0] for item in marks), PHASE_COLUMNS, tuple(tuple(item[1:]) for item in marks))
        cls.write_layer("gis_fea_h2_recinto", "polygon", (((closed(absolute(pdata.enclosure_200(), SHIFT)),),),), (("nombre", "TEXT"),), (("Recinto",),))
        drawn = pdata.drawn_layer()
        cls.write_layer("gis_fea_h2_dibujada", "polygon", tuple(((closed(absolute(phase.ring, SHIFT)),),) for phase in drawn.phases), PHASE_COLUMNS,
                        tuple((phase.name, number, "explotación", 1, 0, phase.area_field_m2) for number, phase in enumerate(drawn.phases, start=1)))
        cls.write_layer("gis_fea_h2_pistas", "point", (point_entity(100.0, 200.0), point_entity(300.0, 200.0)), (("nombre", "TEXT"),), (("Origen rampa",), ("Destino rampa",)))

    @classmethod
    def declare_values(cls) -> None:
        """La columna de materiales con las bases de las unidades, sus densidades y K, el perfil de banco (013) y las reglas de las fases."""
        units = []
        last = len(pdata.COLUMN) - 1
        for number, item in enumerate(pdata.COLUMN):
            base = None if number == last else cls.surfaces.SurfaceRef(dataset=cls.grids[f"base_{item.code}"], label=f"Base {item.code}")
            units.append(cls.materials.Unit(item.code, item.code.upper(), "natural", "useful" if item.useful else "waste", "in_situ", base))
        handle = cls.operations.begin_operation(cls.project, cls.provenance.EDIT_MATERIALS, settings={"units": len(units)}, executor="blender")
        cls.res_store.save_materials(cls.project, handle, cls.materials.MaterialColumn(tuple(units)))
        parameters = cls.core_params.ParameterStore(cls.project)
        with cls.project.write_transaction() as conn:
            for item in pdata.COLUMN:
                parameters.create(conn, cls.params.density_key(item.code), item.density_t_m3, kind="HIPÓTESIS", **BY_HAND, reason=REASON)
                parameters.create(conn, cls.params.swell_key(item.code), item.swell, kind="HIPÓTESIS", **BY_HAND, reason=REASON, version=cls.v01.code)
            for profile, values in ((PROFILE, PROFILE_VALUES), (PROFILE_WIDE, WIDE_VALUES)):
                for value, number in values.items():
                    parameters.create(conn, f"des.bench.{profile}.{value}", number, kind="HIPÓTESIS", **BY_HAND, reason=REASON, version=cls.v01.code)
        cls.declaration = cls.plan_store.Declaration(source=SOURCE, decided_by=PERSON, reason=REASON, source_kind="document", kind="HIPÓTESIS", version=cls.v01.code)

    @classmethod
    def declare_constraints(cls) -> None:
        """El límite legal (2 m hacia dentro), el perímetro de actuación y un intocable: lo que piden las máscaras de las pistas de la 017."""
        m, kinds, types = cls.cmodel, cls.cmodel.GeometryKind, cls.cmodel.ConstraintType

        def row(ctype: Any, name: str, box: tuple[float, float, float, float]) -> Any:
            ring = absolute([(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3]), (box[0], box[1])])
            return m.Constraint(uid=hashlib.sha256(name.encode()).hexdigest()[:32], code="", name=name, ctype=ctype, kind=kinds.POLYGON, parts=((ring,),), priority=0,
                                reason=f"{REASON}: {name}", decided_by=PERSON, decided_on=datetime.date(2026, 11, 27), decision_uid=None, intention_uid=None, source_input=None,
                                source_fid=None, layer=cls.cstore.layer_of(kinds.POLYGON), fid=0)

        rows = [row(types.LEGAL_LIMIT, "Concesión", (8.0, 8.0, 392.0, 392.0)), row(types.ACTION_PERIMETER, "Perímetro", (20.0, 20.0, 380.0, 340.0)),
                row(types.UNTOUCHABLE, "Elemento intocable", (318.0, 318.0, 326.0, 326.0))]
        declaration = cls.cprov.ParamDeclaration(values={m.ConstraintParam.BUFFER_IN: 2.0, m.ConstraintParam.BUFFER_OUT: 0.0, m.ConstraintParam.ACTIVE: True}, source=SOURCE,
                                                 decided_by=PERSON, reason=REASON)
        cls.cprov.edit_constraints(cls.project, rows, params=declaration, srs_id=cls.project.record.crs_epsg)

    @classmethod
    def declare_sectors(cls) -> None:
        """Dos sectores (oeste y este) con la búsqueda de intocables cerrada."""
        boxes = {"Sector oeste": (0.0, 0.0, 200.0, 400.0), "Sector este": (200.0, 0.0, 400.0, 400.0)}
        sectors = tuple(cls.cmodel.Sector(f"sector{index}{'0' * 26}", f"sector_{index}", name, (absolute([(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]), (b[0], b[1])]),))
                        for index, (name, b) in enumerate(boxes.items(), start=1))
        handle = cls.operations.begin_operation(cls.project, "core.edit_constraints", settings={"count": 0}, executor="blender")
        with cls.project.write_transaction() as conn:
            cls.cstore.write_sectors(conn, sectors, srs_id=cls.project.record.crs_epsg)
            handle.complete(conn, outputs=cls.cstore.dataset_specs(crs_epsg=cls.project.record.crs_epsg), message="Sectores de prueba")
        for sector in sectors:
            handle = cls.operations.begin_operation(cls.project, "core.edit_constraints", settings={"count": 0}, executor="blender")
            record = cls.cmodel.SearchRecord(hashlib.sha256(sector.code.encode()).hexdigest()[:32], handle.uid, sector.code, cls.cstore.sector_sha256(sector), 25.0, PERSON,
                                             "2026-11-27T10:00:00Z")
            with cls.project.write_transaction() as conn:
                cls.cstore.append_search(conn, record, ())
                handle.complete(conn, outputs=cls.cstore.dataset_specs(crs_epsg=cls.project.record.crs_epsg), message="Búsqueda de prueba")

    @classmethod
    def compile_masks(cls) -> None:
        """Compila y carga las máscaras de V01 (cualquier cambio de un sector, una búsqueda o un parámetro las deja obsoletas)."""
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}
        assert bpy.ops.geoblender.gis_compile_constraints() == {"FINISHED"}
        cls.masks = cls.access.load_masks(cls.project, cls.v01.uid)

    # --- Ayudas ----------------------------------------------------------------------------------------------------

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def rows(self, sql: str, *args: Any) -> list[tuple[Any, ...]]:
        with self.project.read() as conn:
            return conn.execute(sql, args).fetchall()

    def dataset(self, name: str, version: Any = None) -> Any:
        """El dato vivo ``name`` de la versión ``version`` (por defecto V01) o del proyecto."""
        with self.project.read() as conn:
            return self.registry.get(conn, name, version_uid=(version or self.v01).uid)

    def digest(self) -> str:
        """La huella de **todo** lo que hay bajo la carpeta del proyecto (nombre y contenido de cada fichero, en orden): idéntica antes y después de lo que no escribe nada."""
        digest = hashlib.sha256()
        base = Path(self.project.root)
        for path in sorted(item for item in base.rglob("*") if item.is_file()):
            digest.update(path.relative_to(base).as_posix().encode("utf-8"))
            digest.update(path.read_bytes())
        return digest.hexdigest()

    def declare_rules(self, code: str, values: dict[str, float] | None = None) -> None:
        parameters = self.core_params.ParameterStore(self.project)
        with self.project.write_transaction() as conn:
            for name, value in (RULES if values is None else values).items():
                parameters.create(conn, self.params.phase_key(code, name), value, kind="HIPÓTESIS", **BY_HAND, reason=REASON, version=self.v01.code)

    def phases_request(self, code: str, **changes: Any) -> Any:
        base: dict[str, Any] = dict(code=code, layer="gis_fea_h2_marcas", enclosure_layer="gis_fea_h2_recinto", **FIELDS)
        base.update(changes)
        return self.phases_store.PhasesRequest(**base)

    def calculate_phases(self, request: Any) -> Any:
        return self.phases_store.calculate(self.phases_store.prepare_phases(self.project, request, version=self.v01.code))

    # --- a: E1, las fases desde unas marcas -----------------------------------------------------------------------

    def test_a_e1_five_marks_and_their_rules_give_the_simplified_partition_with_its_vertex_table(self) -> None:
        """E1, CE-022-01, RF-022-01, RF-022-02, RF-022-03, RF-022-06, RF-022-07, RF-022-25: cinco marcas en un recinto de 200 × 200 m con las reglas (dilatación y extensión de 10 m, ancho mínimo de 5 m, área mínima de 100 m²)
        y simplificadas a 2 m dan una partición con Σ áreas = el recinto a ≤ 10⁻⁹, sin hueco, sin solape ni astilla (la regresión), con la ganancia de la simplificación sumando 0 y
        la tabla de vértices numerados (el vértice común, con un solo número); «Crear» deja la operación ``res.phases`` con su capa, sus vértices y sus cifras, sin cambiar las marcas."""
        self.declare_rules("fa01")
        before = self.digest()
        calc = self.calculate_phases(self.phases_request("fa01"))
        self.assertEqual(self.digest(), before, "calcular no escribe nada")
        self.assertTrue(calc.creatable)
        self.assertTrue(calc.simplified)
        self.assertEqual(len(calc.phases), 5)
        area = math.fsum(line.area_m2 for line in calc.phases)
        self.assertLessEqual(abs(area - 40000.0) / 40000.0, 1e-9)
        self.assertEqual(calc.enclosure_area_m2, 40000.0)
        self.assertFalse([finding.code for finding in calc.findings if finding.blocking])
        self.assertFalse({finding.code for finding in calc.findings} & {"res.phase_gap", "res.phase_overlap"}, "0 huecos y 0 solapes")
        self.assertTrue(all(line.area_m2 >= RULES["min_area_m2"] for line in calc.phases), "0 astillas menores que el área mínima")
        self.assertAlmostEqual(math.fsum(line.gain_m2 for line in calc.phases), 0.0, delta=1e-9)
        by_number: dict[int, set[tuple[float, float]]] = {}
        phases_of: dict[int, set[str]] = {}
        for vertex in calc.rows:
            by_number.setdefault(vertex.number, set()).add((vertex.x, vertex.y))
            phases_of.setdefault(vertex.number, set()).add(vertex.phase)
        self.assertTrue(all(len(coords) == 1 for coords in by_number.values()), "un número, unas coordenadas")
        self.assertTrue([number for number, names in phases_of.items() if len(names) > 1], "hay vértices comunes")
        self.assertEqual(sorted(by_number), list(range(1, len(by_number) + 1)))
        self.assertEqual(sum(line.vertices for line in calc.phases), len(calc.rows))
        again = self.calculate_phases(self.phases_request("fa01"))
        self.assertEqual(again.rows, calc.rows, "mismo resultado bit a bit")
        marks_before = self.rows("SELECT content_sha256 FROM gb_dataset WHERE name = 'gis_fea_h2_marcas'")
        state = self.state()
        work = self.phases_store.calculate_steps(self.phases_store.prepare_phases(self.project, self.phases_request("fa01"), version=self.v01.code))
        next(work)
        work.close()
        self.assertEqual(self.state(), state, "cancelar el cálculo de las fases no deja nada")
        work = self.phases_store.create_phases_steps(self.project, calc)
        next(work)
        next(work)
        work.close()
        self.assertEqual(self.state(), state, "cancelar la creación de las fases no deja nada")
        created = self.phases_store.create_phases(self.project, calc)
        self.assertEqual(self.rows("SELECT content_sha256 FROM gb_dataset WHERE name = 'gis_fea_h2_marcas'"), marks_before, "las marcas no cambian")
        ((op_type, status),) = self.rows("SELECT op_type, status FROM gb_operation WHERE uid = ?", created.operation_uid)
        self.assertEqual((op_type, status), ("res.phases", "done"))
        self.assertEqual(sorted(item.name for item in created.records), [f"res_phs_{created.code}", f"res_pvx_{created.code}"])
        figures = {(key, json.loads(scope).get("phase", "")): value for key, scope, value in self.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?",
                                                                                                    created.operation_uid)}
        self.assertEqual(figures[("res.phases_area_m2", "")], 40000.0)
        self.assertLessEqual(abs(math.fsum(value for (key, _phase), value in figures.items() if key == "res.phase_area_m2") - 40000.0) / 40000.0, 1e-9)
        type(self).made["marks_partition"] = created.code

    # --- b: E2, comprobar y reparar una capa dibujada -------------------------------------------------------------

    def test_b_e2_a_drawn_layer_with_a_hole_an_overlap_and_a_stale_area_is_checked_and_repaired(self) -> None:
        """E2, CE-022-02, RF-022-04, RF-022-05: la capa dibujada con un hueco de 4,5 m², un solape de 2,5 m² y un campo de área viejo da los tres hallazgos con su área a ±0,01 m² sin escribir
        nada (ni cambiar la capa); su reparación es una partición **nueva** sin ellos (Σ áreas = recinto a ≤ 10⁻⁹; A gana 4,5 m² y D pierde 2,5 m²), creada con la capa dibujada como entrada."""
        drawn = "gis_fea_h2_dibujada"
        before, layer_before = self.digest(), self.rows("SELECT content_sha256 FROM gb_dataset WHERE name = ?", drawn)
        checked = self.calculate_phases(self.phases_request("fb01", layer=drawn, mode="check", area_field="nota"))
        self.assertEqual(self.digest(), before, "comprobar no escribe nada")
        by_code = {finding.code: finding for finding in checked.findings}
        self.assertEqual(sorted(by_code), ["res.phase_area_stale", "res.phase_gap", "res.phase_overlap"])
        self.assertAlmostEqual(by_code["res.phase_gap"].area_m2, pdata.HOLE_M2, delta=0.01)
        self.assertAlmostEqual(by_code["res.phase_overlap"].area_m2, pdata.OVERLAP_M2, delta=0.01)
        self.assertEqual(by_code["res.phase_area_stale"].phase, pdata.STALE_PHASE)
        self.assertFalse(checked.creatable, "comprobar nunca crea")
        self.declare_rules("fb02")
        repaired = self.calculate_phases(self.phases_request("fb02", layer=drawn, mode="repair", area_field="nota"))
        self.assertTrue(repaired.creatable)
        self.assertLessEqual(abs(repaired.area_m2 - 40000.0) / 40000.0, 1e-9)
        gains = {line.name: line.gain_m2 for line in repaired.phases}
        self.assertAlmostEqual(gains["A"], pdata.HOLE_M2, delta=0.01)
        self.assertAlmostEqual(gains["D"], -pdata.OVERLAP_M2, delta=0.01)
        created = self.phases_store.create_phases(self.project, repaired)
        self.assertEqual(self.rows("SELECT content_sha256 FROM gb_dataset WHERE name = ?", drawn), layer_before, "la capa dibujada no cambia")
        self.assertNotEqual(created.code, self.made["marks_partition"])

    # --- c: E3, el plan de dos frentes 50/50 -----------------------------------------------------------------------

    def scratch(self, name: str) -> Path:
        """Una carpeta temporal nueva **fuera** del proyecto (lo que escribe el cálculo)."""
        path = self.folder / "temporal" / name
        shutil.rmtree(path, ignore_errors=True)
        path.mkdir(parents=True)
        return path

    def make_plan(self, code: str, *, distance: bool = False, profile: str = PROFILE, **changes: Any) -> Any:
        """Un plan de prueba: cuatro periodos de un año a 100.000 t/año desde 2027-01-01, dos frentes (por azimut 90°; con ``distance``, el segundo por distancia desde un punto) con reparto 50 %,
        un relleno en A1 y una escombrera en A2 y la restauración con un retraso de 5 m a 45° sobre una restaurada a 1.050 m."""
        pm = self.plan_model
        periods = tuple(pm.Period(f"a{number}", f"A{number}", "years", years=1.0) for number in range(1, 5))
        shares = {period.code: 50.0 for period in periods}
        front_one = pm.Front("f1", "F1", ("A",), "azimuth", 90.0, None, profile, self.grids["final"], "gis_fea_av_arranques", shares)
        if distance:
            front_two = pm.Front("f2", "F2", ("B",), "distance", None, None, profile, self.grids["final"], "gis_fea_av_punto", shares)
        else:
            front_two = pm.Front("f2", "F2", ("B",), "azimuth", 90.0, None, profile, self.grids["final"], "gis_fea_av_arranques", shares)
        fills = (pm.Fill("relleno_a1", "Relleno del hueco", "fill", "a1", self.grids["relleno"]), pm.Fill("escombrera_a2", "Escombrera", "dump", "a2", self.grids["escombrera"]))
        values: dict[str, Any] = dict(start_date="2027-01-01", production_t=PRODUCTION_T, restore_lag_m=5.0, restore_angle_deg=45.0, turn_radius_m=7.5,
                                      fronts=(front_one, front_two), fills=fills)
        values.update(changes)
        values["periods"] = periods
        return pm.Plan(code, f"Plan {code}", **values)

    def advances_request(self, plan: Any, **changes: Any) -> Any:
        base: dict[str, Any] = dict(plan=plan.code, partition="av01", start=self.grids["partida"], restored=self.grids["restaurada_media"], start_field="frente")
        base.update(changes)
        return self.advance_store.AdvanceRequest(**base)

    def prepare_advances(self, plan: Any, **changes: Any) -> Any:
        return self.advance_store.prepare_advances(self.project, self.advances_request(plan, **changes), version=self.v01.code)

    def calculate_advances(self, plan: Any, name: str, **changes: Any) -> Any:
        """«Calcula» el plan por pasos (como lo hará la orden): el ``AdvanceCalculation`` y el hueco más largo entre dos pasos."""
        prepared = self.prepare_advances(plan, **changes)
        found, longest, last = None, 0.0, time.perf_counter()
        for step in self.advance_run.advance_calculate_steps(prepared, directory=self.scratch(name)):
            now = time.perf_counter()
            longest = max(longest, now - last)
            last = time.perf_counter()
            found = step.result if step.result is not None else found
        self.assertIsNotNone(found)
        self.longest = longest
        return found

    def test_c_e3_the_plan_of_two_fronts_calibrates_each_period_without_writing_anything(self) -> None:
        """E3, CE-022-03, RF-022-08, RF-022-09, RF-022-10, RF-022-11, RF-022-12, RF-022-29: la partición de las fases A, B y C (la C no cuenta), el plan de dos frentes 50/50 en cuatro periodos de un año y la calibración: **preparar y
        calcular no escriben nada** (la huella de toda la carpeta del proyecto es la de antes); cada periodo de cada frente da su objetivo (50.000 t) dentro de la tolerancia, el acumulado
        crece, la fecha de fin es la del cálculo a mano (365,25 días por año, al día más próximo) y lo alcanzado en la posición del frente es el del cálculo celda a celda a mano (≤ 10⁻⁹)."""
        request = self.phases_store.PhasesRequest(code="av01", layer="gis_fea_av_fases", enclosure_layer="gis_fea_av_recinto", mode="repair", area_field="nota", **FIELDS)
        self.phases_store.create_phases(self.project, self.phases_store.calculate(self.phases_store.prepare_phases(self.project, request, version=self.v01.code)))
        cut = (self.plan_model.Fill("berma_a1", "Relleno que corta una berma", "fill", "a1", self.grids["berma"]),
               self.plan_model.Fill("escombrera_a2", "Escombrera", "dump", "a2", self.grids["escombrera"]))
        plans = {"p": self.make_plan("pl01"), "d": self.make_plan("pl02", distance=True), "r": self.make_plan("pl03", production_t=4 * PRODUCTION_T, restore_lag_m=50.0),
                 "w": self.make_plan("pl04", profile=PROFILE_WIDE, fills=cut)}
        for plan in plans.values():  # guardar un plan reescribe las cuatro tablas del plan: todos antes de crear los avances de ninguno
            self.plan_store.edit_plan(self.project, plan, self.declaration)
        type(self).made["plans"] = plans
        before = self.digest()
        self.prepare_advances(plans["p"])
        self.assertEqual(self.digest(), before, "preparar no escribe nada")
        calc = self.calculate_advances(plans["p"], "c")
        self.assertEqual(self.digest(), before, "calcular no escribe nada en el proyecto")
        self.assertTrue(calc.creatable)
        outcome = calc.outcome
        self.assertEqual([(item.period, item.front) for item in outcome.results], [(period, front) for period in PERIODS for front in FRONTS])
        tolerance = plans["p"].effective_tolerance_pct / 100.0
        starts = {"f1": 10.0, "f2": 110.0}
        for item in outcome.results:
            number = PERIODS.index(item.period) + 1
            self.assertEqual(item.target, 50_000.0 * number, "el objetivo acumulado de cada frente: su mitad")
            self.assertFalse(item.fixed)
            self.assertLessEqual(abs(item.diff), tolerance * item.period_target + 1e-9, "dentro de la tolerancia de la calibración")
            wanted = hand_reached(starts[item.front], starts[item.front] + 100.0, item.position_m)
            self.assertLessEqual(abs(item.reached - wanted), 1e-9 * wanted, f"{item.front} {item.period}: lo alcanzado en su posición, a mano")
        positions = {front: [item.position_m for item in outcome.results if item.front == front] for front in FRONTS}
        self.assertEqual(positions["f1"], positions["f2"], "dos dominios iguales con la mitad cada uno: la misma posición")
        self.assertEqual(positions["f1"], sorted(positions["f1"]))
        self.assertEqual([item.end for item in outcome.dates], [pdata.end_date_by_hand(datetime.date(2027, 1, 1), float(number), 365.25) for number in range(1, 5)])
        REPORT.append("posiciones del frente por periodo: " + ", ".join(f"{value:.2f} m" for value in positions["f1"]))
        REPORT.append("diferencia acumulada por periodo (t): " + ", ".join(f"{item.diff:+.1f}" for item in outcome.results if item.front == "f1"))
        calc.discard()
        # el segundo frente por distancia desde un punto: el primero no cambia y cada periodo del segundo está dentro de la tolerancia
        other = self.calculate_advances(plans["d"], "cd")
        self.assertTrue(other.creatable)
        for item in other.outcome.results:
            self.assertLessEqual(abs(item.diff), tolerance * item.period_target + 1e-9)
        self.assertEqual([item.position_m for item in other.outcome.results if item.front == "f1"], positions["f1"], "el frente por azimut no depende del otro")
        REPORT.append("frente por distancia: " + ", ".join(f"{item.position_m:.2f} m" for item in other.outcome.results if item.front == "f2"))
        other.discard()


    # --- d: crear los avances ------------------------------------------------------------------------------------

    def state(self) -> tuple[Any, ...]:
        """Todo lo que una creación escribiría: filas de operaciones, parámetros, cifras y datos, las tablas del GeoPackage y los ficheros de la carpeta del proyecto."""
        counts = tuple(self.rows(f"SELECT COUNT(*) FROM {table}")[0][0] for table in ("gb_operation", "gb_operation_io", "gb_operation_param", "gb_parameter", "gb_figure", "gb_dataset"))
        tables = tuple(sorted(row[0] for row in self.rows("SELECT name FROM sqlite_master WHERE type = 'table'")))
        root = Path(self.project.root)
        files = tuple(sorted(str(path.relative_to(root)) for path in root.rglob("*") if path.is_file() and path.relative_to(root).parts[0] != "cache" and not path.name.endswith(("-wal", "-shm", "-journal"))))
        return counts, tables, files

    def read_grid(self, name: str) -> np.ndarray:
        """Los valores de la rejilla del proyecto ``name``."""
        return self.gis_reader.read_geotiff(Path(self.project.root) / self.dataset(name).locator).values

    def figures_of(self, uid: str) -> dict[tuple[str, str], float]:
        return {(key, scope): value for key, scope, value in self.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", uid)}

    def scope(self, **scope: Any) -> str:
        return self.figures_mod.scope_json(scope)

    def direct_rows(self, prepared: Any, plan: Any) -> Any:
        """La cubicación **directa** de la 011 de la partida a la última excavación (la 011 llamada sin el envoltorio, con las mismas fases, bancos y columna)."""
        job = prepared.job
        parts = []
        for phase in job.phases:
            for polygon in phase.polygons:
                parts.append(_module("reserves.polygons").Polygon(len(parts) + 1, phase.name, tuple(polygon.rings)))
        profile = job.fronts[0].profile
        slices = _module("reserves.slices")
        request = self.volumes.VolumeRequest("directa", self.surfaces.SurfaceRef(dataset="partida"), self.surfaces.SurfaceRef(dataset="ultima"),
                                             domains=self.volumes.DomainLayer("fases", "fase", tuple(parts)), slices=slices.Slices(profile.height_m, profile.anchor_m, None),
                                             column=job.column, min_thickness_m=job.min_thickness_m, presence_m=job.presence_m)
        last = self.surfaces.surface_source(self.project, self.surfaces.SurfaceRef(dataset=f"res_exc_{plan.code}_a4"), version_uid=self.v01.uid)
        return drain(self.volumes.volume_steps(request, {**prepared.sources, self.volumes.START: prepared.sources[self.volumes.START], self.volumes.FINAL: last}))

    def test_d_e3_e4_e5_the_advances_are_created_with_their_surfaces_figures_and_tonnage(self) -> None:
        """E3, E4, E5, CE-022-05, CE-022-06, RF-022-15, RF-022-16, RF-022-19, RF-022-20, RF-022-22, RF-022-23, RF-022-25, RF-022-29: cancelar el cálculo o la creación a mitad no deja nada (ni una fila, ni una tabla, ni un fichero); «Crear» deja una
        transacción con las doce salidas de ``res.advances`` y, encadenada, ``res.advance_tonnage``; el MDT de cada avance es el de la cuenta celda a celda a mano (la escalera de cada frente,
        el relleno, la escombrera y la restauración a 5 m a 45°); Σ avances = la cubicación directa de la 011 (≤ 10⁻⁹) por fase, banco y unidad; las áreas «a dos estados» suman la fase; el aviso
        de capacidad da el déficit a mano (≤ 10⁻⁹ relativo) **sin impedir crear**; las paredes salen en su lugar; las toneladas llevan K."""
        plan = self.made["plans"]["p"]
        # cancelar el cálculo a mitad no deja nada
        before = self.state()
        prepared = self.prepare_advances(plan)
        work = self.advance_run.advance_calculate_steps(prepared, directory=self.scratch("cancel"))
        for number, step in enumerate(work):
            if step.phase == "advance_mdt" and number > 10:
                break
        work.close()
        self.assertEqual([path for path in (self.folder / "temporal" / "cancel").rglob("*") if path.is_file()], [], "cancelar el cálculo no deja ningún temporal")
        self.assertEqual(self.state(), before, "cancelar el cálculo no deja nada en el proyecto")
        # cancelar la creación a mitad (por pasos, también encadenada) no deja nada y se puede volver a calcular
        for count in (1, 4, 9):
            calc = self.calculate_advances(plan, f"stop{count}")
            work = self.tonnage_op.create_with_tonnage_steps(self.project, calc)
            for _ in range(count):
                next(work)
            work.close()
            self.assertEqual(self.state(), before, f"cancelar la creación tras {count} pasos no deja nada")
            self.assertEqual([path for path in (self.folder / "temporal" / f"stop{count}").rglob("*") if path.is_file()], [], "ni un temporal")
        # el pico de memoria de calcular (una pasada aparte)
        tracemalloc.start()
        calc = self.calculate_advances(plan, "mem")
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        calc.discard()
        # calcular y crear
        started = time.perf_counter()
        calc = self.calculate_advances(plan, "d")
        calculate_s, longest = time.perf_counter() - started, self.longest
        self.assertTrue(calc.creatable)
        self.assertEqual(self.state(), before, "calcular no deja nada")
        started = time.perf_counter()
        result = drain(self.tonnage_op.create_with_tonnage_steps(self.project, calc))
        create_s = time.perf_counter() - started
        self.assertIsNone(result.failure)
        created, stored = result.created, result.tonnage
        type(self).made["created"] = created
        type(self).made["tonnage"] = stored
        type(self).made["calc"] = calc
        REPORT.append(f"calcular el plan de 4 × 2 con rejilla de 2 m (40.000 celdas): {calculate_s:.2f} s, el mayor paso {longest * 1000:.0f} ms; crear con las toneladas: {create_s:.2f} s; "
                      f"pico de memoria de calcular (tracemalloc): {peak / MIB:.1f} MiB")
        # la operación y sus salidas
        ops = self.rows("SELECT uid, op_type, status, revision_uid FROM gb_operation WHERE op_type LIKE 'res.advance%' ORDER BY rowid")
        self.assertEqual([(item[1], item[2]) for item in ops], [("res.advances", "done"), ("res.advance_tonnage", "done")])
        self.assertEqual(ops[0][3], ops[1][3])
        outputs = {name: role for name, role in self.rows(
            "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out'", created.operation_uid)}
        self.assertEqual(len(outputs), 12)
        self.assertEqual(sorted(outputs.values()), sorted(["advance_excavation"] * 4 + ["advance_surface"] * 4 + ["advance_contours", "advances", "advance_findings", "advance_proposal"]))
        inputs = {role for (role,) in self.rows("SELECT io.role FROM gb_operation_io AS io WHERE io.operation_uid = ? AND io.direction = 'in'", created.operation_uid)}
        self.assertTrue({"plan", "plan_periods", "plan_fronts", "plan_fills", "phases", "start", "restored", "materials", "final_f1", "final_f2", "front_start_f1", "front_start_f2",
                         "fill_relleno_a1", "fill_escombrera_a2"} <= inputs, inputs)
        params_of = {key for (key,) in self.rows("SELECT key FROM gb_operation_param WHERE operation_uid = ?", created.operation_uid)}
        self.assertFalse([key for key in params_of if key.endswith(".swell")], "los K no son parámetros de los avances (P-8)")
        self.assertTrue([key for (key,) in self.rows("SELECT key FROM gb_operation_param WHERE operation_uid = ?", stored.operation_uid) if key.endswith(".swell")], "los de las toneladas, sí")
        # el MDT de cada avance, a mano
        crests = {(item.front, item.period): item.position_m for item in calc.outcome.results}
        fills = {"a1": block((20.0, 20.0, 60.0, 60.0), 1105.0), "a2": block((260.0, 20.0, 300.0, 60.0), 1110.0)}
        by_hand = hand_mdts(crests, fills)
        for period, expected in zip(PERIODS, by_hand, strict=True):
            mdt = self.read_grid(f"res_mdt_{plan.code}_{period}")
            self.assertEqual(mdt.shape, (CELLS, CELLS))
            np.testing.assert_allclose(mdt, expected["mdt"], rtol=0.0, atol=1e-9, err_msg=f"el MDT de {period} es el de la cuenta a mano")
            excavation = self.read_grid(f"res_exc_{plan.code}_{period}")
            window = np.isfinite(excavation)
            self.assertTrue(window.any() and not window.all(), "la excavación solo tiene dato en su ventana")
            np.testing.assert_allclose(excavation[window], expected["excavation"][window], rtol=0.0, atol=1e-9)
            area = int(expected["reached"].sum()) * STEP_M * STEP_M
            restored = sum(entry.restored_m2 for entry in calc.areas.period(period).phases)
            REPORT.append(f"restauración a 5 m, {period}: {area:.0f} m² a mano, {restored:.0f} m² del cálculo")
            self.assertLessEqual(abs(restored - area), 1e-9 * max(area, 1.0))
        self.assertGreater(sum(entry.restored_m2 for entry in calc.areas.period("a4").phases), 0.0, "hay restauración")
        # las áreas «a dos estados» suman la fase
        for item in calc.areas.periods:
            for entry in item.phases:
                self.assertLessEqual(abs(entry.affected_m2 + entry.restored_m2 + entry.unaffected_m2 - entry.phase_m2), 1e-9 * entry.phase_m2)
            self.assertEqual({entry.phase: entry.phase_m2 for entry in item.phases}, {"A": 10000.0, "B": 10000.0, "C": 10000.0})
        for period, expected in zip(PERIODS, by_hand, strict=True):  # el cuadro «a dos estados» a mano: celdas cambiadas sin llegar a la restaurada y celdas que llegan a ella, por fase
            x = np.arange(CELLS) * STEP_M + STEP_M / 2
            y = SIZE_M - (np.arange(CELLS) * STEP_M + STEP_M / 2)
            xs, ys = np.meshgrid(x, y)
            changed = expected["mdt"] != GROUND
            for name, (x_lo, x_hi) in (("A", (10.0, 110.0)), ("B", (110.0, 210.0)), ("C", (210.0, 310.0))):
                cells = (xs > x_lo) & (xs < x_hi) & (ys > 10.0) & (ys < 110.0)
                entry = calc.areas.period(period).phase(name)
                self.assertEqual(entry.phase_m2, 10000.0)
                self.assertEqual(entry.restored_m2, float((changed & expected["reached"] & cells).sum()) * STEP_M * STEP_M, f"{name} {period}: restaurada")
                self.assertEqual(entry.affected_m2, float((changed & ~expected["reached"] & cells).sum()) * STEP_M * STEP_M, f"{name} {period}: afectada")
        # Σ avances = directa
        with self.project.read() as conn:
            rows = self.tonnage_op.read_advance_rows(conn, self.dataset(f"res_adv_{plan.code}").locator)
        direct = self.direct_rows(calc.prepared, plan)
        quantities = ("cut_m3", "fill_m3", "net_m3", "volume_m3")

        def key_of(row: Any) -> tuple[Any, ...]:
            return (row.domain, row.bench_z0, row.bench_z1, row.unit, row.component, row.quantity)

        sums: dict[tuple[Any, ...], list[float]] = {}
        for entry in rows:
            if entry.row.quantity in quantities and entry.row.value is not None:
                sums.setdefault(key_of(entry.row), []).append(entry.row.value)
        compared = 0
        for item in direct.rows:
            if item.quantity in quantities and item.value is not None:
                found = math.fsum(sums.get(key_of(item), []))
                self.assertLessEqual(abs(found - item.value), 1e-9 * max(abs(item.value), 1.0), f"Σ avances = directa en {key_of(item)}")
                compared += 1
        self.assertGreater(compared, 200, "por fase, banco y unidad")
        REPORT.append(f"Σ avances = directa: {compared} filas por fase, banco y unidad, ≤ 10⁻⁹")
        # el aviso de capacidad: el déficit a mano, sin impedir crear
        figures = self.figures_of(stored.operation_uid)
        waste = 0.0
        capacity = {"a1": 8000.0, "a2": 16000.0, "a3": 0.0, "a4": 0.0}
        for period in PERIODS:
            waste = math.fsum(hand_waste_swollen(DOMAINS[front][0], DOMAINS[front][1], crests[(front, period)]) for front in FRONTS)
            self.assertEqual(figures[("res.capacity_m3", self.scope(plan=plan.code, advance=period))], capacity[period])
            deficit = figures[("res.deficit_m3", self.scope(plan=plan.code, advance=period))]
            self.assertLessEqual(abs(deficit - (waste - capacity[period])), 1e-9 * (waste - capacity[period]), f"el déficit de {period}")
        warnings = {(item.code, item.period) for item in calc.findings if item.code.startswith("res.advance_capacity") or item.code == "res.advance_no_capacity"}
        self.assertEqual(warnings, {("res.advance_capacity_deficit", "a1"), ("res.advance_capacity_deficit", "a2"), ("res.advance_no_capacity", "a3"), ("res.advance_no_capacity", "a4")})
        REPORT.append(f"déficit de capacidad por periodo (m³): " + ", ".join(f"{figures[('res.deficit_m3', self.scope(plan=plan.code, advance=period))]:.1f}" for period in PERIODS))
        # las paredes verticales de los bordes del relleno y de la escombrera, en su lugar
        walls = [item for item in calc.findings if item.code == "res.advance_wall"]
        self.assertTrue([item for item in walls if item.period == "a1" and 18.0 <= item.place[0] - WEST <= 62.0 and 18.0 <= item.place[1] - SOUTH <= 62.0], "la del relleno, en su borde")
        self.assertTrue([item for item in walls if item.period == "a2" and 258.0 <= item.place[0] - WEST <= 302.0 and 18.0 <= item.place[1] - SOUTH <= 62.0], "la de la escombrera, en su borde")
        # el tamaño en disco por avance
        sizes = []
        for period in PERIODS:
            sizes.append(sum((Path(self.project.root) / self.dataset(f"res_{family}_{plan.code}_{period}").locator).stat().st_size for family in ("exc", "mdt")))
        self.assertLess(max(sizes), 25 * MIB)
        REPORT.append("disco por avance (excavación + MDT): " + ", ".join(f"{size / 1024:.1f} KiB" for size in sizes))


    # --- e: la pista de la 017 grabada en el MDT de un avance ------------------------------------------------------

    def road(self, name: str, *, start: str, **changes: Any) -> tuple[Any, Any]:
        """«Calcula» y «Crea» una pista de la 017 que parte de la superficie ``start`` (la capa de puntos de las pistas: del origen de la rampa al destino): la ``Calculation`` y lo guardado."""
        asked = self.road_model.RoadRequest(name, self.road_model.LayerFields("gis_fea_h2_pistas", "nombre"), "trace", "pista_principal", start, origin="Origen rampa",
                                            destination="Destino rampa", **ROUTE_FIELDS, **changes)
        calculation = drain(self.steps.road_run(self.project, asked, masks=self.masks, version=self.v01.uid))
        return calculation, calculation.create(decided_by=PERSON)

    def test_e_e5_a_road_of_the_017_is_engraved_in_the_mdt_of_an_advance(self) -> None:
        """E5, CE-022-05, RF-022-17, RF-015-04, ADR-0034: una pista real de la 017 creada con ``start = res_mdt_<plan>_a1`` parte del MDT por su nombre (lo lee bit a bit y lo anota como entrada
        con el papel de la superficie de partida de las pistas), queda **grabada** en él (la calzada a 1.096,5 m corta 3,5 m del terreno de 1.100 m y cambian celdas) y «el MDT del avance con
        pistas» pasa a ser su superficie; el del otro avance sigue siendo el suyo; de cada superficie parte una sola entidad (``des.entity_start_taken``)."""
        plan = self.made["plans"]["p"]
        declared = self.road_profiles.ProfileDeclaration(SOURCE, PERSON, REASON, version=self.v01.code)
        self.road_profiles.edit_road_profiles(self.project, (self.road_profiles.ProfileEdit(name="PISTA_PRINCIPAL", values=ROAD_PROFILE_VALUES),), declared)
        mdt_name = f"res_mdt_{plan.code}_a1"
        for period in PERIODS:
            self.assertEqual(self.advance_recompute.advance_tail(self.project, self.v01.uid, plan.code, period), f"res_mdt_{plan.code}_{period}", "sin pistas, el propio MDT")
        calculation, stored = self.road("Pista del avance 1", start=mdt_name, start_level_m=1096.5, end_level_m=1096.5)
        type(self).made["road_uid"] = str(stored.handle.uid)
        used = {(name, role) for name, role in self.rows(
            "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in' AND io.item_kind = 'dataset'",
            self.made["road_uid"])}
        self.assertIn((mdt_name, self.dprov.SURFACE_ROLE), used)
        mdt = self.read_grid(mdt_name)
        np.testing.assert_array_equal(calculation.entity.job.start, mdt, "parte del MDT bit a bit")
        surface_name = self.dprov.dataset_name(self.dprov.ENTITY_SURFACE_GRID, "Pista del avance 1")
        engraved = self.read_grid(surface_name)
        self.assertGreater(int((engraved != mdt).sum()), 0, "la pista está grabada en el MDT")
        self.assertEqual(self.advance_recompute.advance_tail(self.project, self.v01.uid, plan.code, "a1"), surface_name)
        self.assertEqual(self.advance_recompute.advance_tail(self.project, self.v01.uid, plan.code, "a2"), f"res_mdt_{plan.code}_a2")
        before = self.rows("SELECT COUNT(*) FROM gb_operation")
        with self.assertRaises(self.dmessages.DesignError) as caught:
            drain(self.steps.road_run(self.project, self.road_model.RoadRequest("Otra pista", self.road_model.LayerFields("gis_fea_h2_pistas", "nombre"), "trace", "pista_principal",
                                                                              mdt_name, origin="Origen rampa", destination="Destino rampa", **ROUTE_FIELDS), masks=self.masks,
                                      version=self.v01.uid))
        self.assertEqual(caught.exception.code, "des.entity_start_taken")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM gb_operation"), before)


    # --- f: E6, congelar, cambiar la producción y recalcular ---------------------------------------------------------

    def stale_causes(self, uid: str) -> set[tuple[str, str]]:
        """Por qué está obsoleta la operación ``uid`` (la caché ``gb_stale`` de la 008): cada causa con su clase y lo que cambió por su nombre."""
        found: set[tuple[str, str]] = set()
        for cause, subject in self.rows("SELECT cause_kind, subject_uid FROM gb_stale WHERE item_kind = 'operation' AND item_uid = ?", uid):
            named = self.rows("SELECT key FROM gb_parameter WHERE uid = ? UNION ALL SELECT name FROM gb_dataset WHERE uid = ?", subject, subject)
            found.add((cause, subject if not named else named[0][0]))
        return found

    def stale_operations(self) -> set[str]:
        """Las operaciones obsoletas **sin sustituir** que se pueden repetir (no la anotación de una edición hecha fuera de Geoblender)."""
        return {uid for (uid,) in self.rows("SELECT s.item_uid FROM gb_stale AS s JOIN gb_operation AS o ON o.uid = s.item_uid WHERE s.item_kind = 'operation' AND o.superseded_by IS NULL "
                                            "AND o.op_type NOT LIKE 'core.external_edit%'")}

    def recompute_all(self) -> list[Any]:
        """«Recalcular lo obsoleto» con lo que registra la extensión (cada recálculo, en la cola de su módulo: en ``blender -b`` la mueven ``res_tick`` y ``des_tick``)."""
        work = self.recompute.recompute_steps(self.project)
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
        return list(outcome.results)

    def change(self, key: str, value: Any) -> None:
        with self.project.write_transaction() as conn:
            self.core_params.ParameterStore(self.project).change(conn, key, value=value, reason="Se cambia un valor del plan", version=self.v01.code, **BY_HAND)

    def freeze_open_revision(self, reason: str) -> str:
        """«Aceptar y congelar» la revisión abierta de V01: el uid de la revisión congelada."""
        plan = self.freeze.freeze_plan(self.project, self.v01.uid)
        self.assertEqual(plan.blockers, ())
        return str(drain(self.freeze.freeze_steps(self.project, self.v01.uid, reason=reason, accepted=self.freeze.Acceptance.of(plan))).frozen.uid)

    def figure_rows(self, *uids: str) -> list[tuple[Any, ...]]:
        marks = ", ".join("?" for _ in uids)
        return self.rows(f"SELECT operation_uid, key, scope, value FROM gb_figure WHERE operation_uid IN ({marks}) ORDER BY operation_uid, key, scope, value", *uids)

    def assert_reproduced(self, revision: str, roles: set[str]) -> Any:
        """Reproducir la revisión congelada **sin tocar el proyecto**: cada salida con el mismo hash de contenido (bit a bit) y cada cifra igual, y nada «no reproducible»; lo que se reprodujo
        incluye ``roles`` (las fases, los avances, las toneladas y la pista)."""
        before = (self.state(), self.rows("SELECT uid, status FROM gb_operation ORDER BY rowid"))
        report = drain(self.reproduce.reproduce_steps(self.project, revision))
        self.assertEqual((self.state(), self.rows("SELECT uid, status FROM gb_operation ORDER BY rowid")), before, "reproducir no escribe nada")
        self.assertEqual(report.not_reproducible, ())
        self.assertTrue(all(check.same for check in report.outputs), [(check.role, check.name) for check in report.outputs if not check.same])
        self.assertTrue(roles <= {check.role for check in report.outputs}, {check.role for check in report.outputs})
        self.assertTrue(all(check.reproduced == check.frozen for check in report.figures if check.op_type.startswith("res.")), "las cifras de res, igual")
        self.assertTrue(report.matches)
        return report

    def road_surface_start(self) -> str:
        """El dato desde el que parte la pista vigente (su entrada con el papel de la superficie de partida)."""
        (uid,) = [uid for (uid,) in self.rows("SELECT uid FROM gb_operation WHERE op_type = 'des.road' AND superseded_by IS NULL")]
        (name,) = [name for (name,) in self.rows("SELECT d.name FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in' "
                                                 "AND io.role = ?", uid, self.dprov.SURFACE_ROLE)]
        return str(name)

    def test_f_e6_the_owner_changes_the_production_and_what_is_delivered_does_not_change(self) -> None:
        """E6, CE-022-04, RF-022-09, RF-022-25, RF-009-05, RF-009-07, RF-009-11, RF-008-24, RF-008-26: congelada V01.r1 (las fases, los avances, las toneladas y la pista) y
        reproducida **bit a bit**, cambiar la producción y la duración del primer periodo deja obsoletos **las fechas, los avances, las superficies y las cifras** con su causa (y, en cascada,
        las toneladas y la pista grabada en el MDT); «Recalcular lo obsoleto» los repite en la revisión abierta con el mismo código y lo que da hoy el cálculo desde cero; **lo congelado no cambia**
        (las mismas cifras y los mismos hash, y reproducirlo da lo mismo otra vez)."""
        plan = self.made["plans"]["p"]
        old, tonnage, road = self.made["created"].operation_uid, self.made["tonnage"].operation_uid, self.made["road_uid"]
        revision = self.freeze_open_revision("Entrega de los avances de la primera versión")
        type(self).made["r1"] = revision
        figures_r1 = self.figure_rows(old, tonnage, road)
        roles = {"phases", "phase_vertices", "advance_excavation", "advance_surface", "advances", "advance_tonnage"}
        report = self.assert_reproduced(revision, roles)
        REPORT.append(f"reproducir V01.r1: {len(report.outputs)} salidas con el mismo hash y {len(report.figures)} cifras, sin escribir nada")
        # la propiedad cambia la producción y la duración del primer periodo
        production, years = self.params.plan_key(plan.code, "production_t"), self.params.period_key(plan.code, "a1", "years")
        self.change(production, 150000.0)
        self.change(years, 1.5)
        for uid in (old, tonnage, road):
            self.assertIn(("parameter_changed", production), self.stale_causes(uid))
        self.assertIn(("parameter_changed", years), self.stale_causes(old))
        self.assertEqual(self.stale_operations(), {old, tonnage, road})
        names = {name for (name,) in self.rows("SELECT d.name FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out'", old)}
        stale_names = {name for (name,) in self.rows("SELECT d.name FROM gb_stale AS s JOIN gb_dataset AS d ON d.uid = s.item_uid WHERE s.item_kind = 'dataset'")}
        self.assertTrue(names <= stale_names, "las fechas (res_pad_), los avances (res_adv_) y las superficies, obsoletos")
        self.assertEqual(self.figure_rows(old, tonnage, road), figures_r1, "lo congelado no cambia al cambiar un valor")
        self.assert_reproduced(revision, roles)
        # «Recalcular lo obsoleto»
        wanted = self.calculate_advances(plan, "oracle")
        oracle = {(item.key, self.figures_mod.scope_json(item.scope)): item.value for item in self.advance_create.plan_figures(wanted)}
        wanted.discard()
        results = self.recompute_all()
        self.assertEqual([str(item.status) for item in results], ["done"] * 3)
        self.assertEqual(self.stale_operations(), set())
        news = {op_type: uid for uid, op_type in self.rows("SELECT uid, op_type FROM gb_operation WHERE superseded_by IS NULL AND op_type IN ('res.advances', 'res.advance_tonnage', 'des.road')")}
        new = news["res.advances"]
        ((supersedes, revision_new, revision_old),) = self.rows("SELECT o.supersedes_uid, o.revision_uid, (SELECT revision_uid FROM gb_operation WHERE uid = ?) FROM gb_operation AS o "
                                                                "WHERE o.uid = ?", old, new)
        self.assertEqual(supersedes, old)
        self.assertNotEqual(revision_new, revision_old, "la operación nueva es de la revisión abierta, no de la congelada")
        self.assertEqual({name for (name,) in self.rows("SELECT d.name FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? "
                                                        "AND io.direction = 'out'", new)}, names, "las mismas capas y superficies")
        found = self.figures_of(new)
        self.assertEqual(found, oracle, "las cifras de hoy son las del cálculo desde cero")
        first = datetime.date(2027, 1, 1)
        self.assertEqual(found[("res.advance_end_date", self.scope(plan=plan.code, advance="a1"))], float((pdata.end_date_by_hand(first, 1.5, 365.25) - first).days), "la fecha de fin, a mano")
        self.assertEqual(found[("res.advance_end_date", self.scope(plan=plan.code, advance="a2"))], float((pdata.end_date_by_hand(first, 2.5, 365.25) - first).days))
        self.assertEqual(found[("res.advance_target_t", self.scope(plan=plan.code, front="f1", advance="a1"))], 150000.0 * 1.5 / 2.0, "el objetivo con la producción nueva")
        self.assertNotEqual(found[("res.advance_position_m", self.scope(plan=plan.code, front="f1", advance="a1"))], 27.44084052812602)
        self.assertEqual(self.road_surface_start(), f"res_mdt_{plan.code}_a1", "la pista sigue partiendo del MDT del avance")
        self.assertEqual(self.figure_rows(old, tonnage, road), figures_r1, "lo congelado sigue igual tras recalcular")
        self.assert_reproduced(revision, roles)
        type(self).made["advances_new"] = new
        REPORT.append("E6: cambiar la producción y la duración deja obsoletos avances, toneladas y pista; recalcular los repite y V01.r1 se reproduce igual")


    # --- g: CE-022-04, el contorno de un avance corregido a mano -----------------------------------------------------

    def results_of(self, uid: str) -> dict[tuple[str, str], dict[str, float]]:
        """Por frente y periodo, lo que anotó la operación: posición, lo alcanzado, el objetivo y la diferencia."""
        found: dict[tuple[str, str], dict[str, float]] = {}
        for (key, scope), value in self.figures_of(uid).items():
            scoped = json.loads(scope)
            if key.startswith("res.advance_") and "front" in scoped:
                found.setdefault((scoped["front"], scoped["advance"]), {})[key.removeprefix("res.advance_")] = value
        return found

    def current(self, op_type: str) -> str:
        """La operación vigente (sin sustituir) de ese tipo."""
        (uid,) = [uid for (uid,) in self.rows("SELECT uid FROM gb_operation WHERE op_type = ? AND superseded_by IS NULL", op_type)]
        return str(uid)

    def test_g_e3_e6_the_contour_of_an_advance_is_fixed_by_hand_and_the_following_ones_are_recalibrated(self) -> None:
        """E3, CE-022-04, RF-022-14, RF-022-25, RF-008-26, RF-009-11, P-8: acortar a mano el contorno del A3 del frente F1 en la capa propuesta (como lo haría QGIS, con su propia conexión) **no la
        bloquea**; al recalcular, ese avance queda **fijado en el polígono editado** con su diferencia con el objetivo (negativa), no se mueve, **los posteriores se recalibran** (F1 en A4
        produce lo que faltó y vuelve al acumulado, dentro de la tolerancia) y el otro frente no cambia; el polígono viaja en los ajustes y se reproduce igual al congelar; cambiar un K deja obsoletas **solo** las toneladas
        (los avances y la pista no) y lo congelado no cambia."""
        plan = self.made["plans"]["p"]
        old = self.current("res.advances")
        table = self.dataset(f"res_apx_{plan.code}").locator
        layer = self.dataset(f"res_apx_{plan.code}")
        self.assertTrue(layer.qgis_editable)
        rows = {(front, period): (fid, self.gwkb.decode_geometry(bytes(blob))) for fid, front, period, blob in self.rows(f'SELECT fid, frente, periodo, geom FROM "{table}" ORDER BY fid')}
        was = self.results_of(old)
        fid, found = rows[("f1", "a3")]
        west = float(min(np.asarray(ring)[:, 0].min() for polygon in found.coords for ring in polygon))
        shrunk = [[np.column_stack([west + (np.asarray(ring)[:, 0] - west) * 0.7, np.asarray(ring)[:, 1]]) for ring in polygon] for polygon in found.coords]
        blob = self.gwkb.encode_geometry("MULTIPOLYGON", shrunk, 25830, False)
        moment = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        conn = sqlite3.connect(self.project.database_path, isolation_level=None)  # QGIS: su propia conexión y su ``last_change``
        try:
            conn.execute(f'UPDATE "{table}" SET geom = ? WHERE fid = ?', (blob, fid))
            conn.execute("UPDATE gpkg_contents SET last_change = ? WHERE table_name = ?", (moment, table))
        finally:
            conn.close()
        drain(self.external.external_check_steps(self.project))
        after = self.dataset(f"res_apx_{plan.code}")
        self.assertEqual(after.status.value, "current", "editar la capa propuesta no la bloquea")
        self.assertTrue(after.qgis_editable)
        self.assertEqual(self.stale_operations(), set(), "editar lo que escribió la operación no la deja obsoleta: se repite al recalcular")
        ((op_type, settings),) = self.rows("SELECT op_type, settings FROM gb_operation WHERE uid = ?", old)
        request = self.recompute.RecomputeRequest(self.project, old, op_type, json.loads(settings), (), (), version=self.v01.uid)
        handle, steps = self.res_store.recompute_run(request)
        drain(steps)
        fixed_uid = str(handle.uid)
        ((status, supersedes),) = self.rows("SELECT status, supersedes_uid FROM gb_operation WHERE uid = ?", fixed_uid)
        self.assertEqual((status, supersedes), ("done", old))
        now = self.results_of(fixed_uid)
        tolerance = plan.effective_tolerance_pct
        self.assertLess(now[("f1", "a3")]["diff_pct"], -5.0, "el avance fijado da su diferencia")
        self.assertLess(now[("f1", "a3")]["reached_t"], was[("f1", "a3")]["reached_t"])
        produced_now = now[("f1", "a4")]["reached_t"] - now[("f1", "a3")]["reached_t"]
        produced_was = was[("f1", "a4")]["reached_t"] - was[("f1", "a3")]["reached_t"]
        self.assertGreater(produced_now, produced_was, "el posterior se recalibra al acumulado: produce lo que faltó del avance fijado")
        self.assertEqual(now[("f1", "a4")]["target_t"], was[("f1", "a4")]["target_t"], "el objetivo acumulado es el mismo")
        self.assertLessEqual(abs(now[("f1", "a4")]["diff_pct"]), tolerance + 1e-9)
        for period in PERIODS:
            self.assertEqual(now[("f2", period)], was[("f2", period)], "el otro frente no cambia")
        for period in ("a1", "a2"):
            self.assertEqual(now[("f1", period)], was[("f1", period)], "lo anterior al avance fijado no cambia")
        saved = json.loads(settings)
        fixed_settings = json.loads(self.rows("SELECT settings FROM gb_operation WHERE uid = ?", fixed_uid)[0][0])["fixed"]
        self.assertEqual([(item["front"], item["period"]) for item in fixed_settings], [("f1", "a3")])
        self.assertNotIn("fixed", saved)
        REPORT.append(f"contorno fijado a mano: F1 en A3 da {now[('f1', 'a3')]['diff_pct']:+.1f} % y A4 produce {produced_now:.0f} t (antes {produced_was:.0f} t) y vuelve al acumulado")
        # lo que depende de los avances (las toneladas) queda obsoleto y «Recalcular lo obsoleto» lo repite
        self.assertEqual(self.stale_operations(), {self.current("res.advance_tonnage")}, "las toneladas; la pista, no: el MDT del A1 en que está grabada no cambió")
        results = self.recompute_all()
        self.assertEqual([str(item.status) for item in results], ["done"])
        self.assertEqual(self.stale_operations(), set())
        self.assertEqual(self.current("res.advances"), fixed_uid, "el contorno fijado se conserva")
        # congelar y reproducir: el polígono fijado viaja en los ajustes
        revision = self.freeze_open_revision("Entrega con el contorno del A3 corregido")
        roles = {"phases", "phase_vertices", "advance_excavation", "advance_surface", "advances", "advance_tonnage", "advance_proposal"}
        report = self.assert_reproduced(revision, roles)
        REPORT.append(f"reproducir V01.r2 con el contorno fijado: {len(report.outputs)} salidas con el mismo hash y {len(report.figures)} cifras")
        # cambiar un K: solo las toneladas
        tonnage_r2 = self.current("res.advance_tonnage")
        figures_r2 = self.figure_rows(fixed_uid, tonnage_r2)
        hashes = {name: sha for name, sha in self.rows("SELECT name, content_sha256 FROM gb_dataset WHERE name LIKE 'res_exc_%' OR name LIKE 'res_mdt_%'")}
        swell = self.params.swell_key("u2")
        self.change(swell, 1.31)
        self.assertEqual(self.stale_operations(), {self.current("res.advance_tonnage")}, "cambiar un K deja obsoletas solo las toneladas (P-8)")
        self.assertEqual(self.stale_causes(self.current("res.advance_tonnage")), {("parameter_changed", swell)})
        self.assertEqual([str(item.status) for item in self.recompute_all()], ["done"])
        self.assertEqual({name: sha for name, sha in self.rows("SELECT name, content_sha256 FROM gb_dataset WHERE name LIKE 'res_exc_%' OR name LIKE 'res_mdt_%'")}, hashes,
                         "la geometría no se toca")
        self.assertEqual(self.figure_rows(fixed_uid, tonnage_r2), figures_r2, "lo congelado no cambia")
        self.assertNotEqual(self.current("res.advance_tonnage"), tonnage_r2)
        deficit = self.scope(plan=plan.code, advance="a4")
        self.assertNotEqual(self.figures_of(self.current("res.advance_tonnage"))[("res.deficit_m3", deficit)], self.figures_of(tonnage_r2)[("res.deficit_m3", deficit)], "el déficit usa el K nuevo")
        self.assert_reproduced(revision, roles)


    # --- h: E4 con la restauración a 50 m y CE-022-06 con la berma cortada --------------------------------------------

    def test_h_e4_the_restoration_at_50_m_and_a_berm_cut_by_a_fill_are_found_in_their_place(self) -> None:
        """E4, E5, CE-022-05, CE-022-06, RF-022-16, RF-022-19: con una producción de 400.000 t/año los frentes se alejan lo bastante para que la restauración progresiva a **50 m** del frente
        (retraso y ángulo de 45°) restaure celdas, y el MDT de cada avance es el de la cuenta a mano celda a celda con ese retraso; un relleno declarado que corta una berma de la escalera deja una
        **berma estrecha** como hallazgo en su lugar (el frente que la corta y su avance) **y nada se corrige** (el MDT es el de la cuenta a mano, con el relleno tal cual); los hallazgos no
        impiden crear."""
        plans = self.made["plans"]
        fills = {"a1": block((20.0, 20.0, 60.0, 60.0), 1105.0), "a2": block((260.0, 20.0, 300.0, 60.0), 1110.0)}
        calc = self.calculate_advances(plans["r"], "r")
        self.assertTrue(calc.creatable)
        crests = {(item.front, item.period): item.position_m for item in calc.outcome.results}
        by_hand = hand_mdts(crests, fills, lag_m=50.0)
        surfaces = {item.period: item.path for item in calc.outcome.grids if item.role == "surface"}
        restored = []
        for period, expected in zip(PERIODS, by_hand, strict=True):
            np.testing.assert_allclose(self.gis_reader.read_geotiff(surfaces[period]).values, expected["mdt"], rtol=0.0, atol=1e-9, err_msg=f"el MDT de {period} con la restauración a 50 m")
            area = int(expected["reached"].sum()) * STEP_M * STEP_M
            restored.append(area)
            self.assertLessEqual(abs(sum(entry.restored_m2 for entry in calc.areas.period(period).phases) - area), 1e-9 * max(area, 1.0))
        self.assertEqual(restored[0], 0.0, "en el A1 el frente aún no está a 50 m de nada")
        self.assertGreater(restored[-1], 0.0, "al final hay celdas a 50 m del frente: restauradas")
        self.assertEqual(restored, sorted(restored), "lo restaurado se mantiene al avanzar")
        REPORT.append("restauración a 50 m (producción de 400.000 t/año): " + ", ".join(f"{period} {area:.0f} m²" for period, area in zip(PERIODS, restored)) + " (a mano = del cálculo)")
        calc.discard()
        # una berma cortada: con la berma de 8 m, un relleno declarado de 4 m de ancho en mitad de la primera berma la deja en dos tramos de una celda
        first = self.calculate_advances(plans["w"], "w0")
        crest = first.outcome.result("f1", "a1").position_m
        first.discard()
        centre = 10.0 + crest - (WIDE_PROFILE.foot_m + WIDE_PROFILE.berm_m / 2.0)
        seed = block((centre - 2.0, 12.0, centre + 2.0, 108.0), 1103.0)
        self.write_grid("berma", seed)
        seeded = self.calculate_advances(plans["w"], "w")
        self.assertTrue(seeded.creatable, "un hallazgo no impide crear")
        narrow = [item for item in seeded.findings if item.code == "res.advance_berm_narrow"]
        self.assertTrue(narrow, [item.code for item in seeded.findings])
        self.assertTrue([item for item in narrow if item.period == "a1" and item.front == "f1" and abs(item.place[0] - WEST - centre) <= 6.0 and 10.0 <= item.place[1] - SOUTH <= 110.0],
                        [(item.period, item.front, item.place) for item in narrow])
        self.assertTrue(all(item.place[0] - WEST < 120.0 for item in narrow if item.front == "f2"), "las del otro frente, solo en la línea de arranque de su dominio, que corta sus bermas")
        crests = {(item.front, item.period): item.position_m for item in seeded.outcome.results}
        wanted = hand_mdts(crests, {"a1": seed, "a2": fills["a2"]}, profile=WIDE_PROFILE)
        surfaces = {item.period: item.path for item in seeded.outcome.grids if item.role == "surface"}
        np.testing.assert_allclose(self.gis_reader.read_geotiff(surfaces["a1"]).values, wanted[0]["mdt"], rtol=0.0, atol=1e-9, err_msg="el hallazgo no corrige nada")
        REPORT.append(f"berma cortada por un relleno: {len(narrow)} hallazgos de berma estrecha, el primero en {narrow[0].place[0] - WEST:.0f}, {narrow[0].place[1] - SOUTH:.0f} (locales; la sembrada, en x ≈ {centre:.0f} m)")
        seeded.discard()


def tearDownModule() -> None:
    """El informe corto (a la salida de errores)."""
    print("\nINFORME T34:\n  " + "\n  ".join(REPORT), file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
