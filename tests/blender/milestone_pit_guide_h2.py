# SPDX-License-Identifier: GPL-3.0-or-later
"""HITO H2 de la rampa de la corta por guía: E1 a E4 y E6 de principio a fin **por las órdenes reales**, en ``blender -b`` (spec 032, T19; HU-032-1 a 4;
RF-032-01 a 06, 09, 11, 13, 14, 16, 19 a 21, 23 a 25; RF-015-16, RF-015-26, RF-009-11; plan 032 §7.1 y §7.5).

Sin pantalla: las órdenes ``geoblender.*`` de la extensión habilitada (con perfil temporal), sus modales movidos a mano (en ``blender -b`` no corren
los temporizadores) y, de la vista, lo que se puede leer: lo dibujado (los lotes y los rótulos de la vista previa), el resumen y la barra de estado. Lo
visual a 1920 px es del H3 (T27). Solo se sustituyen **el rayo de la vista bajo el ratón** del dibujo de la guía (en ``-b`` no hay regiones: los clics
encajan de verdad, con ``Scene.ray_cast``, en el TIN de la corta que carga «Superficie y sólido…») y las ventanas que abrirían un diálogo.

El proyecto, inventado: una ventana de 400 × 320 m con celdas de 2 m alrededor de :data:`CENTER`; el terreno llano a 430 m (cinco copias: de cada
superficie parte una sola corta); el fondo rectangular de 120 × 40 m a 400 m; el perfil de banco «BANCO ANCHO» (10 m, 45°, berma de 10 m, ancla 400 m);
el perfil de pista «PISTA GUIA» (sección de 8 m, pd 12 %, w 5 m, R 12 m, Rmín 8 m); el límite legal y su sector, con la búsqueda hecha. Los valores son
**de prueba**. Una sola historia, en el orden de las letras:

- **a** (E1): «Nueva corta…» calcula y crea la corta sin rampa (la de la 018), tres bancos.
- **b** (E1, E2; RF-032-24, D-9): «Superficie y sólido…» carga su TIN; «Dibujar la guía en la vista…» con cinco clics (el segundo dobla la esquina
  suroeste) y ``R`` en el cuarto, e Intro: «Guardar la guía dibujada…» deja la capa y el diálogo vuelve con ella, su línea y la revuelta «4».
- **c** (E1; RF-032-02, RF-015-16): «Rampa por guía…» con lo que vuelve el diálogo y lo tecleado (del fondo a 418 m al 10 %, «ampliar», rellano a 403 m,
  apartadero a 406 m, rellano final y la revuelta) crea la rampa y la añade a la corta, que **queda obsoleta por ese parámetro**; «Recalcular lo obsoleto»
  (el modal real) la rehace con la rampa.
- **d** (E1 a E3; RF-032-04 a 06, 13, 14, 19, 23, 25, RF-015-26): «Nueva corta…» de una gemela con la rampa, con «Vista previa» y por pasos: la barra
  dice la rampa que se inserta; la vista previa, tras calcular, dibuja el eje rotulado, la banda, lo retranqueado, el terraplén, los rellanos y la isla;
  el resumen, las cifras y los hallazgos; creada, sus cifras CALCULADO, ``des_prl_`` con los tramos con nombre y ``des_pit_v01`` con el eje, la banda,
  la revuelta y los rellanos. **da** (RF-032-20): las cifras de la rampa suman el volumen de la corta a ≤ 10⁻⁹.
- **e** (E6; RF-032-21, RF-015-16): la guía editada **con el GDAL de QGIS** (el último vértice movido 1,5 m) y «Comprobar los cambios de las entradas»:
  la capa sigue vigente (editable en QGIS) y la corta, obsoleta con la capa como causa; «Recalcular lo obsoleto» la rehace y da lo de una corta nueva
  con la guía nueva (la superficie bit a bit; el eje y la banda a ≤ 10⁻⁹ m).
- **f** (E4; RF-032-11, RF-032-02): otra guía dibujada (sin revuelta) y una rampa «dentro» en la misma corta: obsoleta por ``ramps``; recalculada, 0 m³
  de desmonte y lo que se deja > 0.
- **g** (RF-032-25, RF-015-29): Esc en «Insertando las rampas por guía…» de un cálculo por pasos: nada escrito.
- **h** (UI-17; principio 8): conmutar a Blender (Ctrl+F10) con la vista previa de un cálculo abierto la quita sin dejar manejadores; volver no la pone
  y el proyecto queda como estaba.
- **i** (RF-009-11, RF-018-25): congelar V01 y reproducir las cortas con rampas por guía: el mismo hash de cada dato y las mismas cifras.
- **j** (RF-032-23; QGIS 4.2, PyQGIS sin ventana, sobre una copia): ``des_pit_v01`` con el eje, la banda, la revuelta y los rellanos de la corta, cada
  línea en la regla de su tipo. Sin QGIS (``GEOBLENDER_QGIS_DIR``), **e** edita la capa como QGIS con SQLite y **j** se omite con su motivo.

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import importlib
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
import uuid
from datetime import date
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, ClassVar
from unittest import mock

import bpy
import numpy as np

from tests.blender.test_ui_dialogs import _defaults
from tests.support import blender_ext, qgis, step_modals
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import operator_self
from tests.support.trees import remove_tree

PERSON = "Samuel (IMGA)"
REASON = "Prueba del hito H2 de la rampa por guía"
SOURCE = "Valores de las pruebas (spec 032, solo pruebas)"
LAYERS_TYPE = "gis.test_layers_032_h2"
CENTER = (703000.0, 4402000.0)
HALF_X, HALF_Y, STEP_M = 200.0, 160.0, 2.0
FLOORS = "gis_fea_fondo_h2"
FLOOR_RING = ((-60.0, -20.0), (60.0, -20.0), (60.0, 20.0), (-60.0, 20.0))
FLOOR_Z, TOP_Z = 400.0, 430.0
BENCH = "BANCO ANCHO"
GUIDE_A = ((-64.5, 15.0), (-70.0, -27.0), (-20.0, -40.0), (25.0, -48.0), (-30.0, -62.0))
"""La guía de la rampa sur (locales): baja por la pared oeste, dobla la esquina suroeste, sigue la pared sur y vuelve con una revuelta en el cuarto vértice."""
MOVED_A = (-30.0, -63.5)
"""El último vértice de la guía sur, movido 1,5 m hacia la roca «en QGIS» (E6)."""
GUIDE_B = ((-40.0, 16.5), (40.0, 24.5))
"""La guía de la rampa norte, «dentro» (locales), por la pared norte."""
PIT, TWIN, NEW = "PIT-001", "PIT-002", "PIT-003"
TERRAINS = ("Corta guía", "Corta gemela", "Corta nueva", "Corta de Esc", "Corta conmutada")
STEP = "Insertando las rampas por guía…"
ESCAPE = SimpleNamespace(type="ESC", value="PRESS")
REPORT: list[str] = []
INSPECT = r"""
import json
import sys

from qgis.core import QgsExpression, QgsExpressionContext, QgsVectorLayer

gpkg, name, code = sys.argv[1], sys.argv[2], sys.argv[3]
layer = QgsVectorLayer(f"{gpkg}|layername={name}", name, "ogr")
found = {"valid": layer.isValid(), "renderer": layer.renderer().type(), "lines": []}
rules = [rule for rule in layer.renderer().rootRule().children() if rule.filterExpression() != "ELSE"]
found["rules"] = len(rules)
for feature in layer.getFeatures():
    if feature["code"] != code:
        continue
    context = QgsExpressionContext()
    context.setFields(layer.fields())
    context.setFeature(feature)
    matched = []
    for rule in rules:
        expression = QgsExpression(rule.filterExpression())
        expression.prepare(context)
        if expression.evaluate(context):
            matched.append(rule.label())
    geometry = feature.geometry()
    line = geometry.constGet()
    found["lines"].append({"kind": feature["kind"], "ramp": feature["ramp"], "rules": matched, "valid": geometry.isGeosValid(),
                           "multi": geometry.isMultipart(), "wkb": int(getattr(geometry.wkbType(), "value", geometry.wkbType())),
                           "z": [line.zAt(i) for i in range(line.numPoints())], "closed": line.isClosed()})
print("RESULT" + json.dumps(found))
"""
"""Lo que mira QGIS de la capa de cortas de la versión (en una copia): si es válida, su renderizador por reglas y, de cada línea de la corta, su tipo, su
rampa, las reglas que cumple, si es una ``LineStringZ`` válida y no multiparte, sus cotas y si está cerrada."""
KIND_RULES = {"ramp": "Rampa", "band": "Banda de rampa", "switchback": "Revuelta", "landing": "Rellano"}
LINESTRING_Z = 1002


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def absolute(points: Any) -> np.ndarray:
    return np.asarray(points, dtype=np.float64).reshape(-1, 2) + np.asarray(CENTER)


def press(kind: str, *, at: tuple[float, float] | None = None) -> SimpleNamespace:
    """Un evento simulado del dibujo: ``at``, el punto **local** en planta al que apunta el ratón."""
    return SimpleNamespace(type=kind, value="PRESS", mouse_x=0, mouse_y=0, at=None if at is None else tuple(absolute(at)[0]))


class PitGuideH2Test(unittest.TestCase):
    """La extensión habilitada una vez y el proyecto del hito para toda la clase (las pruebas, en el orden de sus letras)."""

    made: ClassVar[dict[str, Any]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.made = {}
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        folder = Path(tempfile.mkdtemp(prefix="gb-h2g-"))
        cls.addClassCleanup(remove_tree, folder)
        (folder / "proyectos").mkdir()
        cls.folder = folder
        for name, module in (("ps", "bl.scene.project_session"), ("session", "bl.ops.core_provenance"), ("des_ops", "bl.ops.des"), ("des_pit", "bl.ops.des_pit"),
                             ("guide_ops", "bl.ops.des_pit_guide"), ("panels", "bl.ui.des_panels"), ("commands", "bl.ui.commands"), ("draw_pit", "bl.draw.pit"),
                             ("switcher", "bl.ui.switcher"), ("entities", "design.entities"), ("dprov", "design.provenance"), ("params", "design.params"),
                             ("gis_store", "gis.store"), ("i18n", "core.i18n"), ("freeze", "core.versions.freeze"), ("reproduce", "core.versions.reproduce"),
                             ("versions_ops", "bl.ops.versions"), ("wkb", "core.gpkg.wkb")):
            setattr(cls, name, _module(module))
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(CENTER[0] - HALF_X, CENTER[1] - HALF_Y, CENTER[0] + HALF_X, CENTER[1] + HALF_Y),
                                                                  grid_step_m=STEP_M))
        cls.project = core_project.create_project(folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        store = _module("core.versions.store")
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = store.create_version(conn, cls.project, feature="guia", title="Rampa por guía", reason=REASON)
        cls.project.refresh_header()
        contract = _module("core.provenance.contract")
        contract.register_operation(contract.OperationDef(LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False))
        cls.addClassCleanup(contract.unregister_operation, LAYERS_TYPE)
        cls.declare_limit()
        flat = np.full((int(2 * HALF_Y / STEP_M), int(2 * HALF_X / STEP_M)), TOP_Z)
        cls.terrains = {name: cls.write_grid(f"terreno {index}", flat) for index, name in enumerate(TERRAINS, start=1)}
        floor = absolute(FLOOR_RING)
        cls.write_layer(FLOORS, ((np.vstack([floor, floor[:1]]),),), "Fondo", {"cota_m": ("DOUBLE", FLOOR_Z)})
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}
        assert bpy.ops.geoblender.des_save_bench_profile(name=BENCH, kind="ADOPTADO", source=SOURCE, decided_by=PERSON, reason=REASON, scope="PROJECT",
                                                          height="10", face="45", berm="10", anchor="400") == {"FINISHED"}
        road_profiles = _module("design.road_profiles")
        cls.road = road_profiles.edit_road_profiles(cls.project, (road_profiles.ProfileEdit(name="PISTA GUIA", values={
            "vehicle_width_m": 2.0, "lane_factor": 3.0, "shoulder_m": 0.5, "berm_m": 1.5, "max_gradient_pct": 12.0, "station_step_m": 5.0,
            "max_mean_gradient_pct": 10.0, "curve_radius_m": 12.0, "min_radius_m": 8.0, "cut_angle_deg": 53.0, "fill_angle_deg": 31.0, "reach_m": 48.0,
            "class": "Pista de transporte"}),), road_profiles.ProfileDeclaration(source=SOURCE, decided_by=PERSON, reason=REASON)).created[0]
        assert bpy.ops.geoblender.gis_compile_constraints() == {"FINISHED"}
        georef = _module("bl.scene.georef").project_georeference()
        cls.origin = np.array(georef.origin, dtype=np.float64)

    # --- El proyecto ---------------------------------------------------------------------------------------------------------------------

    @classmethod
    def declare_limit(cls) -> None:
        """El límite legal (la ventana menos 10 m a cada lado), su sector y la búsqueda de intocables hecha."""
        m, cstore, cprov = _module("core.constraints.model"), _module("core.constraints.store"), _module("core.constraints.provenance")
        hx, hy = HALF_X - 10.0, HALF_Y - 10.0
        ring = absolute(((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy), (-hx, -hy)))
        row = m.Constraint(uid=uuid.uuid4().hex, code="", name="Concesión", ctype=m.ConstraintType.LEGAL_LIMIT, kind=m.GeometryKind.POLYGON, parts=((ring,),),
                           priority=0, reason=REASON, decided_by=PERSON, decided_on=date(2026, 12, 3), decision_uid=None, intention_uid=None, source_input=None,
                           source_fid=None, layer=cstore.layer_of(m.GeometryKind.POLYGON), fid=0)
        declaration = cprov.ParamDeclaration(values={m.ConstraintParam.BUFFER_IN: 0.0, m.ConstraintParam.BUFFER_OUT: 0.0, m.ConstraintParam.ACTIVE: True},
                                             source="Criterio de la prueba", decided_by=PERSON, reason=REASON)
        cprov.edit_constraints(cls.project, [row], params=declaration, srs_id=cls.project.record.crs_epsg)
        operations = _module("core.provenance.operations")
        sector = m.Sector(f"sector1{'0' * 26}", "sector_1", "Sector único", (ring,))
        handle = operations.begin_operation(cls.project, "core.edit_constraints", settings={"count": 0}, executor="blender")
        with cls.project.write_transaction() as conn:
            cstore.write_sectors(conn, (sector,), srs_id=cls.project.record.crs_epsg)
            handle.complete(conn, outputs=cstore.dataset_specs(crs_epsg=cls.project.record.crs_epsg), message="Sector de prueba")
        with cls.project.read() as conn:
            (sector,) = cstore.read_sectors(conn)
        handle = operations.begin_operation(cls.project, "core.edit_constraints", settings={"count": 0}, executor="blender")
        record = m.SearchRecord(uuid.uuid4().hex, handle.uid, sector.code, cstore.sector_sha256(sector), 25.0, PERSON, "2026-12-03T10:00:00Z")
        with cls.project.write_transaction() as conn:
            cstore.append_search(conn, record, ())
            handle.complete(conn, outputs=cstore.dataset_specs(crs_epsg=cls.project.record.crs_epsg), message="Búsqueda de prueba")

    @classmethod
    def write_grid(cls, name: str, values: np.ndarray) -> str:
        record = cls.project.record
        grid = _module("gis.grid").project_grid(record.window, float(record.grid_step_m))
        crs, vertical = cls.gis_store.project_references(cls.project)
        handle = _module("core.provenance.operations").begin_operation(cls.project, _module("gis.provenance").RESAMPLE, settings={"nombre": name},
                                                                       executor="blender")
        library, library_version = _module("gis.crs").crs_library()
        with cls.gis_store.ResultWriter(cls.project, handle) as out:
            out.raster(name, _module("gis.raster").Raster(grid, values, crs, vertical))
            records = out.commit(software={library: library_version}, message=REASON)
        return str(records[0].name)

    @classmethod
    def write_layer(cls, name: str, entity: tuple[Any, ...], label: str, fields: dict[str, tuple[str, Any]]) -> None:
        """La capa de polígonos ``gis_fea_…`` ``name`` con una entidad llamada ``label`` (como la deja la 006)."""
        vector, datasets, builtin = _module("gis.vector"), _module("core.datasets"), _module("core.content.builtin")
        srs = int(cls.project.record.crs_epsg)
        columns = (vector.FieldColumn("nombre", "nombre", "TEXT"), *(vector.FieldColumn(field, field, sql) for field, (sql, _value) in fields.items()))
        values = {"nombre": (label,), **{field: (value,) for field, (_sql, value) in fields.items()}}
        layer = vector.FeatureLayer("polygon", (1,), (entity,), columns, values)
        rows = cls.gis_store.feature_rows(layer, srs)
        marks = ", ".join("?" for _ in range(len(columns) + 2))
        handle = _module("core.provenance.operations").begin_operation(cls.project, LAYERS_TYPE, settings={"name": name}, executor="blender")
        with cls.project.write_transaction() as conn:
            names = ", ".join(f'"{column.column}" {column.sql_type}' for column in columns)
            conn.execute(f'CREATE TABLE "{name}" (fid INTEGER PRIMARY KEY NOT NULL, geom {layer.geometry_type}, {names})')
            conn.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier, description, srs_id) VALUES (?, 'features', ?, '', ?)", (name, name, srs))
            conn.execute("INSERT INTO gpkg_geometry_columns (table_name, column_name, geometry_type_name, srs_id, z, m) VALUES (?, 'geom', ?, ?, 0, 0)",
                         (name, layer.geometry_type, srs))
            conn.executemany(f'INSERT INTO "{name}" VALUES ({marks})', rows)
            handle.complete(conn, outputs=(datasets.DatasetSpec(name, "gis", "vector", datasets.Store.GPKG, name, reader=builtin.GPKG_LAYER.id, role="features",
                                                                crs_epsg=srs, input_uid=None, immutable=False),), message="Capa de prueba del hito H2")

    # --- Ayudas ----------------------------------------------------------------------------------------------------------------------------

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def rows(self, sql: str, *args: Any) -> list[tuple[Any, ...]]:
        with self.project.read() as conn:
            return conn.execute(sql, args).fetchall()

    def current(self, code: str = PIT) -> str:
        entry = self.entities.registry(self.project, self.v01.uid).get(code)
        assert entry is not None and entry.operation_uid is not None, code
        return str(entry.operation_uid)

    def output(self, uid: str, role: str) -> tuple[str, str]:
        ((name, sha),) = self.rows("SELECT d.locator, d.content_sha256 FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid "
                                   "WHERE io.operation_uid = ? AND io.direction = 'out' AND io.role = ?", uid, role)
        return str(name), str(sha)

    def stale(self, uid: str) -> set[tuple[str, str]]:
        found = set()
        for cause, subject in self.rows("SELECT cause_kind, subject_uid FROM gb_stale WHERE item_kind = 'operation' AND item_uid = ?", uid):
            named = self.rows("SELECT key FROM gb_parameter WHERE uid = ? UNION ALL SELECT name FROM gb_dataset WHERE uid = ?", subject, subject)
            found.add((str(cause), str(subject if not named else named[0][0])))
        return found

    def guide_figures(self, uid: str) -> dict[str, dict[str, float]]:
        """Las cifras ``des.pit_guide_*`` de la operación ``uid`` por rampa: ``{rampa: {clave: valor}}``."""
        found: dict[str, dict[str, float]] = {}
        for key, value, scope in self.rows("SELECT key, value, scope FROM gb_figure WHERE operation_uid = ? AND key LIKE 'des.pit_guide_%'", uid):
            found.setdefault(json.loads(scope)["ramp"], {})[str(key)] = float(value)
        return found

    def pit_figures(self, uid: str) -> dict[str, float]:
        """Las cifras de la corta entera de la operación ``uid`` (sin las de un banco ni las de una rampa)."""
        found = {}
        for key, value, scope in self.rows("SELECT key, value, scope FROM gb_figure WHERE operation_uid = ?", uid):
            if not {"bench", "ramp"} & set(json.loads(scope)):
                found[str(key)] = float(value)
        return found

    def snapshot(self) -> tuple[Any, ...]:
        found = [self.rows(f"SELECT count(*) FROM {table}")[0][0] for table in ("gb_operation", "gb_dataset", "gb_parameter", "gb_figure", "gb_stale")]
        files = sorted(str(path.relative_to(self.project.root)) for path in Path(self.project.root).rglob("*")
                       if path.is_file() and "cache" not in path.parts and not path.name.endswith(("-journal", "-wal", "-shm")))
        return (*found, tuple(files))

    def tick(self) -> None:
        self.des_ops.des_tick()
        _module("bl.ops.gis").masks_tick()
        _module("bl.ops.res").res_tick()

    def recompute(self) -> list[str]:
        """«Recalcular lo obsoleto» (el modal real, ``geoblender.core_recompute_stale``), con las colas movidas a mano, pasada tras pasada hasta que no queda
        nada obsoleto: las fases que fue enseñando."""
        phases: list[str] = []
        original = self.session._RecomputeModal._show  # noqa: SLF001 - se mira lo que enseña

        def spy(operator: Any, context: Any, step: Any) -> None:
            phases.append(f"{step.phase}: {step.message}")
            return original(operator, context, step)

        with mock.patch.object(self.session._RecomputeModal, "_show", spy):  # noqa: SLF001
            for _ in range(6):
                self.assertEqual(bpy.ops.geoblender.core_recompute_stale("EXEC_DEFAULT"), {"RUNNING_MODAL"})
                (operator,) = [op for op in bpy.context.window.modal_operators if isinstance(op, self.session.GEOBLENDER_OT_core_recompute_stale)
                               and getattr(op, "_steps", None) is not None]
                state = {"RUNNING_MODAL"}
                for _event in range(20_000):
                    state = operator.modal(bpy.context, step_modals.TIMER)
                    self.tick()
                    if state != {"RUNNING_MODAL"}:
                        break
                self.assertEqual(state, {"FINISHED"})
                if not self.rows("SELECT 1 FROM gb_stale WHERE item_kind = 'operation' LIMIT 1"):
                    break
        self.assertEqual(self.des_ops.pending_runs(), [])
        return phases

    @property
    def pit_command(self) -> Any:
        return self.commands.registered_class("geoblender.des_create_pit")

    def form(self, name: str, terrain: str, **values: Any) -> dict[str, Any]:
        """Lo pedido en «Nueva corta…»: el fondo, el perfil de banco, la partida y las tolerancias de la prueba."""
        return {"name": name, "mode": "UP", "layer": FLOORS, "name_field": "nombre", "level_field": "cota_m", "profile": "banco_ancho",
                "start": self.terrains[terrain], "arc_tol": "0,05", "simplify": "0,05", "in_steps": False, **values}

    def refresh(self) -> None:
        self.panels.refresh_choices(self.project)
        self.panels.refresh_platform_choices(self.project)
        self.des_pit.refresh_pit_choices(self.project)
        self.des_pit.refresh_ramp_choices(self.project)

    def running(self) -> Any:
        found = [op for op in bpy.context.window.modal_operators if isinstance(op, self.pit_command) and getattr(op, "_steps", None) is not None]
        self.assertEqual(len(found), 1)
        return found[0]

    def calculate_in_steps(self, form: dict[str, Any], *, stop_at: str | None = None) -> tuple[Any, list[str]]:
        """«Calcular» de «Nueva corta…» **por pasos** (el modal de la interfaz, un paso por evento): el modal y lo que dijo la barra de estado. Con ``stop_at``,
        se para (sin acabar) en cuanto la barra lo dice."""
        texts: list[str] = []
        original = self.pit_command._status_text

        def spy(operator: Any, step: Any) -> str:
            text = original(operator, step)
            texts.append(text)
            return text

        with mock.patch.object(self.pit_command, "_status_text", spy), mock.patch.object(self.des_ops, "_ask_confirmation"), \
                mock.patch.object(self.pit_command, "STEP_BUDGET_S", step_modals.ONE_STEP_S):
            self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", **{**form, "in_steps": True}), {"RUNNING_MODAL"})
            modal = self.running()
            for _ in range(step_modals.MAX_EVENTS):
                if stop_at is not None and texts and stop_at in texts[-1]:
                    return modal, texts
                state = modal.modal(bpy.context, step_modals.TIMER)
                if state != {"RUNNING_MODAL"}:
                    self.assertEqual(state, {"FINISHED"})
                    return modal, texts
        self.fail("el cálculo no acaba")

    def drawing_context(self) -> SimpleNamespace:
        self.status: list[Any] = []
        workspace = SimpleNamespace(name="Espacio de la guía", status_text_set=self.status.append)
        return SimpleNamespace(scene=bpy.context.scene, evaluated_depsgraph_get=bpy.context.evaluated_depsgraph_get, workspace=workspace, window=None,
                               window_manager=SimpleNamespace(modal_handler_add=lambda op: None))

    def ray(self, _context: Any, event: Any) -> Any:
        """El rayo vertical de la vista en planta por el punto ``event.at`` (absoluto), en locales y desde arriba."""
        if event.at is None:
            return None
        x, y = (np.asarray(event.at, dtype=np.float64) - self.origin[:2]).tolist()
        return (x, y, 2000.0 - self.origin[2]), (0.0, 0.0, -1.0)

    def draw_guide(self, clicks: tuple[tuple[float, float], ...], *, switchback_at: int | None, dialog: dict[str, Any]) -> dict[str, Any]:
        """«Dibujar la guía en la vista…» desde el diálogo de «Rampa por guía…» (dibujado una vez con ``dialog``, así se recuerda): los clics (locales),
        ``R`` tras el clic ``switchback_at`` e Intro; «Guardar la guía dibujada…» con el nombre propuesto. Lo que vuelve al diálogo de la rampa."""
        cls = self.des_pit.GEOBLENDER_OT_des_pit_guide_ramp
        shown = operator_self(cls, report=lambda kind, text: None, properties=SimpleNamespace(is_property_set=lambda name: False), bl_idname=cls.bl_idname,
                              **{**_defaults(cls), **dialog})
        cls.draw(shown, bpy.context)
        context = self.drawing_context()
        draw_cls = self.guide_ops.GEOBLENDER_OT_des_draw_pit_guide
        drawing = operator_self(draw_cls, report=lambda kind, text: None, bl_idname=draw_cls.bl_idname, **_defaults(draw_cls))
        reopened: list[dict[str, Any]] = []
        order = mock.MagicMock(side_effect=lambda how, **values: reopened.append(values))
        real_order = self.guide_ops._order_of
        with mock.patch.object(self.guide_ops, "view_ray", side_effect=self.ray), mock.patch.object(self.guide_ops, "_has_screen", return_value=True), \
                mock.patch.object(self.guide_ops, "_order_of", side_effect=lambda idname: real_order(idname) if idname.endswith("save_pit_guide") else order):
            self.assertEqual(drawing.invoke(context, None), {"RUNNING_MODAL"})
            for number, at in enumerate(clicks, start=1):
                self.assertEqual(drawing.modal(context, press("LEFTMOUSE", at=at)), {"RUNNING_MODAL"})
                if number == switchback_at:
                    drawing.modal(context, press("R"))
            self.made["labels"] = [text for text, _point, _turned in self.guide_ops.vertex_labels(self.guide_ops.DRAWING.points, self.guide_ops.DRAWING.marks)]
            self.made["points"] = np.array(drawing._points)  # noqa: SLF001
            self.made["status"] = self.status[-1]
            self.assertEqual(drawing.modal(context, press("RET")), {"FINISHED"})
        self.assertFalse(self.guide_ops.DRAWING.active)
        self.assertEqual(len(reopened), 1)
        return reopened[0]

    def ramp_order(self, values: dict[str, Any], *, pit: str = PIT) -> set[str]:
        """«Rampa por guía…» con lo que vuelve el diálogo (``values``) y la corta ``pit``."""
        given = {key: value for key, value in values.items() if key not in ("pit_pick",)}
        return bpy.ops.geoblender.des_pit_guide_ramp("EXEC_DEFAULT", pit=pit, **given)

    def ramp_code(self, name: str) -> str:
        ((code,),) = self.rows("SELECT code FROM des_pit_ramp WHERE name = ?", name)
        return str(code)

    # --- a: la corta de la 018 ------------------------------------------------------------------------------------------------------------

    def test_a_the_pit_without_ramp_is_created_with_new_pit(self) -> None:
        """E1: «Nueva corta…» calcula (sin escribir) y crea la corta sin rampa: tres bancos de 10 m desde el fondo hasta el terreno a 430 m."""
        self.refresh()
        self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", **self.form("Corta guía", "Corta guía")), {"FINISHED"})
        held = self.des_ops.calculation()
        self.assertIsNotNone(held)
        self.assertEqual(held.entity.code, PIT)
        self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", confirm=True, in_steps=False), {"FINISHED"})
        uid = self.current()
        figures = self.pit_figures(uid)
        self.assertEqual(figures["des.pit_benches"], 3.0)
        self.made["cut_without"] = figures["des.pit_cut_m3"]
        REPORT.append(f"a: corta sin rampa {PIT}, 3 bancos, desmonte {figures['des.pit_cut_m3']:,.1f} m³")

    # --- b: dibujar la guía con una revuelta ------------------------------------------------------------------------------------------------

    def test_b_the_guide_is_drawn_on_the_tin_with_a_switchback_and_saved(self) -> None:
        """E1, E2, RF-032-24, D-9: «Superficie y sólido…» carga el TIN de la corta (sin escribir nada); cinco clics encajan en él (absolutas float64 con la
        cota del TIN), ``R`` en el cuarto lo marca («4 · revuelta»); Intro y «Guardar la guía dibujada…» dejan la capa ``gis_fea_guia_rampa_sur`` (operación
        ``des.draw_pit_guide``) y el diálogo de la rampa vuelve con ella, su línea, la revuelta «4» y lo que tenía escrito."""
        before = self.snapshot()
        objects = set(bpy.data.objects)
        self.assertEqual(bpy.ops.geoblender.des_pit_surface("EXEC_DEFAULT", pit=PIT, what="TIN", in_steps=False), {"FINISHED"})
        self.assertEqual(self.snapshot(), before, "cargar el TIN no escribe")
        tin = max(set(bpy.data.objects) - objects, key=lambda obj: len(getattr(obj.data, "polygons", ())))
        self.assertGreater(len(tin.data.polygons), 100)
        operations = self.rows("SELECT count(*) FROM gb_operation")[0][0]
        values = self.draw_guide(GUIDE_A, switchback_at=4, dialog={"name": "RAMPA SUR", "gradient": "10", "levels": "fondo 418", "guide_mode": "widen"})
        self.assertEqual(self.made["labels"], ["1", "2", "3", "4 · revuelta", "5"])
        self.assertIn("5 vértices, 1 revuelta", self.made["status"])
        points = self.made["points"]
        self.assertEqual((points.shape, points.dtype), ((5, 3), np.float64))
        np.testing.assert_allclose(points[:, :2], absolute(GUIDE_A), atol=1e-3)
        self.assertTrue(np.all((points[:, 2] >= FLOOR_Z - 1e-3) & (points[:, 2] <= TOP_Z + 1e-3)), points[:, 2])
        layer = "gis_fea_guia_rampa_sur"
        self.assertEqual((values["guide_layer"], values["guide_feature"], values["switchbacks"]), (layer, "GUÍA RAMPA SUR", "4"))
        self.assertEqual((values["name"], values["gradient"], values["levels"], values["guide_mode"]), ("RAMPA SUR", "10", "fondo 418", "widen"))
        self.assertEqual(self.rows("SELECT op_type, status FROM gb_operation ORDER BY rowid DESC LIMIT 1"), [("des.draw_pit_guide", "done")])
        self.assertEqual(self.rows("SELECT count(*) FROM gb_operation")[0][0], operations + 1)
        self.made["dialog_a"], self.made["layer_a"] = values, layer
        REPORT.append(f"b: TIN de {len(tin.data.polygons):,} triángulos; guía de 5 vértices ({', '.join(self.made['labels'])}) guardada en {layer}")

    # --- c: la rampa, añadida a la corta sin rampa ---------------------------------------------------------------------------------------------

    def test_c_adding_the_guided_ramp_leaves_the_pit_stale(self) -> None:
        """E1, RF-032-02, RF-015-16: «Rampa por guía…» (lo que volvió del dibujo y lo tecleado: del fondo a 418 m al 10 %, «ampliar», desvío 8 m, margen 0,5 m,
        rellano a 403 m de 8 m, rellano final de 15 × 12 m, apartadero a 406 m de 15 × 4 m y la revuelta con Ri 6 m, sobreancho 2 m y 10 %) crea la rampa y la
        añade a la corta, que **queda obsoleta con esa causa** (el parámetro ``ramps``) y su ficha lo dice; «Recalcular lo obsoleto» la rehace con la rampa."""
        old = self.current()
        typed = {**self.made["dialog_a"], "road_profile": self.road, "deviation": "8", "margin": "0,5", "hump": "0", "landings": "403 8", "final_landing": "15 12",
                 "turnouts": "406 15 4", "switchback_values": "6 2 10", "kind": "ADOPTADO", "source": SOURCE, "source_kind": "DOCUMENT", "decided_by": PERSON,
                 "reason": REASON, "scope": "PROJECT"}
        self.assertEqual(self.ramp_order(typed), {"FINISHED"})
        self.made["code_a"] = code = self.ramp_code("RAMPA SUR")
        key = self.params.entity_key(PIT, self.params.PitParam.RAMPS)
        self.assertEqual([json.loads(value) for (value,) in self.rows("SELECT value FROM gb_parameter WHERE key = ? ORDER BY rowid DESC LIMIT 1", key)], [code])
        REPORT.append(f"c: RAMPA SUR ({code}) añadida a {PIT}: causas de obsoleta {sorted(self.stale(old))}")
        self.assertIn(("parameter_changed", key), self.stale(old), "RF-032-02: la corta creada sin rampa no queda obsoleta al añadirle una")
        self.recompute()
        self.assertIn(code, self.guide_figures(self.current()))

    # --- d: la corta con la rampa, con vista previa y por pasos --------------------------------------------------------------------------------

    def test_d_new_pit_with_the_ramp_preview_progress_figures_and_layers(self) -> None:
        """E1 a E3, RF-032-04 a 06, 13, 14, 19, 20, 23, 25, RF-015-26: «Nueva corta…» con la rampa sur, «Vista previa» y «Calcular» por pasos: la barra dice la
        rampa que se inserta («Insertando la rampa por guía «RAMPA SUR» (1 de 1)… · Esc: cancelar»); tras calcular, la vista previa dibuja lo retranqueado, la
        banda, la guía, el eje rotulado cada 50 m a su cota, los rellanos y la isla de la revuelta, con su leyenda, y el resumen da las cifras y los hallazgos.
        Creada: la rampa del fondo (400 m) a 418 m con la revuelta, dos rellanos y un apartadero; sus cifras, CALCULADO; el volumen de la corta, el de sin rampa
        más el desmonte de más; ``des_prl_`` con sus tramos con nombre y ``des_pit_v01`` con el eje, la banda, la revuelta y los rellanos."""
        entity = self.des_ops._entity_preview()  # noqa: SLF001
        self.addCleanup(entity.disable)
        self.refresh()
        code = self.made["code_a"]
        form = self.form("Corta gemela", "Corta gemela", ramps={code})
        self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", preview=True, **form), {"FINISHED"})
        self.assertTrue(entity.enabled())
        _modal, texts = self.calculate_in_steps(form)
        guided = [text for text in texts if "rampa por guía «RAMPA SUR» (1 de 1)" in text]
        self.assertTrue(guided, texts[-5:])
        self.assertTrue(all(text.endswith("· Esc: cancelar") for text in guided))
        held = self.des_ops.calculation()
        self.assertIsNotNone(held)
        self.assertIs(entity.plan().pit.outcome, held.outcome)
        for _ in range(5000):
            if entity.tick() is None:
                break
        built = entity.built()
        keys = [batch.key for batch in built.lines.batches]
        for key in (self.draw_pit.GUIDE_SETBACK, self.draw_pit.GUIDE_BAND, self.draw_pit.GUIDE, self.draw_pit.GUIDE_AXIS, self.draw_pit.GUIDE_LANDING,
                    self.draw_pit.GUIDE_ISLAND):
            self.assertIn(key, keys)
        labels = [label.text for label in built.lines.labels]
        stations = [text for text in labels if " m: cota " in text]
        self.assertGreaterEqual(len(stations), 2, labels)
        legend = [row.text for row in built.lines.legend]
        self.assertIn("Retranqueado: desmonte de más fuera de la banda (sombreado)", legend)
        summary = [(line.name, bool(line.alert)) for line in self.panels.view().summary]
        self.assertTrue(summary, "el resumen del cálculo")
        findings = [f"{str(item.kind)} {item.value:,.2f} {item.unit} (límite {item.limit:,.1f}; {item.detail})" for item in held.outcome.findings]
        turns = [text for text in labels if text.startswith(("Revuelta", "Rellano", "Retranqueo", "Rampa por guía"))]
        self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", confirm=True, in_steps=False), {"FINISHED"})
        self.assertFalse(entity.enabled(), "se quita al crear")
        made = self.current(TWIN)
        figures = self.guide_figures(made)[code]
        self.assertEqual((figures["des.pit_guide_z_start_m"], figures["des.pit_guide_z_end_m"]), (FLOOR_Z, 418.0))
        self.assertEqual((figures["des.pit_guide_switchbacks"], figures["des.pit_guide_landings"], figures["des.pit_guide_turnouts"]), (1.0, 2.0, 1.0))
        self.assertLessEqual(figures["des.pit_guide_gradient_max_pct"], 10.0 + 1e-9)
        self.assertGreaterEqual(figures["des.pit_guide_radius_min_m"], 8.0)
        self.assertLessEqual(figures["des.pit_guide_deviation_m"], 8.0)
        self.assertGreater(figures["des.pit_guide_cut_m3"], 0.0)
        self.assertEqual(figures["des.pit_guide_left_m3"], 0.0)
        kinds = {str(kind) for (kind,) in self.rows("SELECT DISTINCT kind FROM gb_figure WHERE operation_uid = ? AND key LIKE 'des.pit_guide_%'", made)}
        self.assertEqual(kinds, {"CALCULADO"})
        cut = self.pit_figures(made)["des.pit_cut_m3"]
        self.made["twin_figures"], self.made["twin_cut"] = figures, cut
        table, _sha = self.output(made, self.dprov.PIT_RAMPS_ROLE)
        stretches = {str(value) for (value,) in self.rows(f'SELECT DISTINCT stretch FROM "{table}" WHERE ramp = ? AND stretch IS NOT NULL', code)}
        self.assertEqual(stretches, {"switchback", "landing"})
        in_layer = [str(kind) for (kind,) in self.rows('SELECT kind FROM "des_pit_v01" WHERE code = ? AND ramp = ? ORDER BY fid', TWIN, code)]
        self.assertEqual(in_layer[:2], ["ramp", "band"])
        self.assertEqual(set(in_layer), {"ramp", "band", "switchback", "landing"})
        REPORT.append(f"d: barra «{guided[len(guided) // 2]}»")
        REPORT.append(f"d: vista previa {keys}; rótulos de estación {stations}; otros rótulos {turns}")
        REPORT.append("d: resumen " + " | ".join(text for text, _alert in summary))
        REPORT.append(f"d: {TWIN} con RAMPA SUR: " + ", ".join(f"{key.removeprefix('des.pit_guide_')}={value:,.3f}" for key, value in sorted(figures.items())))
        REPORT.append(f"d: desmonte de la corta {cut:,.3f} m³ (sin rampa {self.made['cut_without']:,.3f}); hallazgos {findings}")
        REPORT.append(f"d: des_pit_v01 de la rampa: {in_layer}")

    def test_da_the_figures_of_the_ramp_add_up_to_the_volume_of_the_pit(self) -> None:
        """RF-032-20: el volumen de la corta con la rampa es el de sin ella más el desmonte de más y el caballón, menos lo que se deja y el terraplén, **a ≤ 10⁻⁹
        relativo** (las cifras de la rampa suman el total)."""
        figures, cut = self.made["twin_figures"], self.made["twin_cut"]
        expected = (self.made["cut_without"] + figures["des.pit_guide_cut_m3"] + figures["des.pit_guide_hump_m3"] - figures["des.pit_guide_left_m3"]
                    - figures["des.pit_guide_fill_m3"])
        REPORT.append(f"da: {cut:,.3f} m³ frente a {expected:,.3f} m³ de las cifras (diferencia {cut - expected:,.3f} m³; terraplén de la cifra "
                      f"{figures['des.pit_guide_fill_m3']:,.3f} m³)")
        self.assertAlmostEqual(cut, expected, delta=1e-9 * expected, msg="RF-032-20: las cifras de la rampa no suman el volumen de la corta")

    # --- e: la guía editada en QGIS --------------------------------------------------------------------------------------------------------------

    def test_e_the_guide_edited_in_qgis_makes_the_pit_stale_and_recompute_gives_a_new_ramp(self) -> None:
        """E6, RF-032-21, RF-015-16: el último vértice de la guía movido 1,5 m con el GDAL de QGIS (como al editarla en QGIS) y «Comprobar los cambios de las
        entradas»: la capa queda vigente con su contenido nuevo y la corta que la lee, obsoleta con ella como causa, y su ficha lo dice; «Recalcular lo obsoleto»
        la rehace y da lo de una corta nueva con la guía nueva: la superficie bit a bit y el eje y la banda a ≤ 10⁻⁹ m."""
        layer = self.made["layer_a"]
        old = self.current(TWIN)
        (before,) = self.rows("SELECT content_sha256 FROM gb_dataset WHERE name = ? AND status = 'current'", layer)[0]
        moved = absolute((*GUIDE_A[:-1], MOVED_A))
        wkt = "LINESTRING (" + ", ".join(f"{float(x)!r} {float(y)!r}" for x, y in moved) + ")"
        if qgis.qgis_available():
            outcome = qgis.edit_gpkg(qgis.set_geometry(self.project.database_path, layer, ("nombre", "GUÍA RAMPA SUR"), wkt))
            self.assertEqual([(item.ok, item.error) for item in outcome.results], [(True, None)])
            how = f"el GDAL {outcome.version} de QGIS"
        else:  # como QGIS: la geometría y la marca de cambio de gpkg_contents
            vector = _module("gis.vector")
            line = vector.FeatureLayer("line", (1,), (((moved,),),), (vector.FieldColumn("nombre", "nombre", "TEXT"),), {"nombre": ("GUÍA RAMPA SUR",)})
            geometry = self.gis_store.feature_rows(line, int(self.project.record.crs_epsg))[0][1]
            conn = sqlite3.connect(self.project.database_path, isolation_level=None)
            try:
                conn.execute(f'UPDATE "{layer}" SET geom = ? WHERE fid = 1', (geometry,))
                conn.execute("UPDATE gpkg_contents SET last_change = ? WHERE table_name = ?", ("2031-01-01T00:00:01.000Z", layer))
            finally:
                conn.close()
            how = "SQLite (sin QGIS)"
        self.assertEqual(bpy.ops.geoblender.core_check_inputs("EXEC_DEFAULT"), {"FINISHED"})
        for _ in range(20_000):
            if self.session.check_tick() is None:
                break
        ((after, status),) = self.rows("SELECT content_sha256, status FROM gb_dataset WHERE name = ? AND status = 'current'", layer)
        self.assertNotEqual(after, before)
        self.assertEqual(status, "current")
        self.assertIn(layer, {subject for _cause, subject in self.stale(old)})
        with self.project.read() as conn:
            conn.execute("BEGIN")
            try:
                card = self.panels.entity_card(self.project, self.v01.uid, TWIN, conn=conn)
            finally:
                conn.execute("ROLLBACK")
        self.assertTrue(card.lines[0].alert and card.lines[0].text != "Al día", card.lines[0].text)
        axis_before = np.array(self.rows(f'SELECT x, y FROM "{self.output(old, self.dprov.PIT_RAMPS_ROLE)[0]}" ORDER BY ramp, station'))
        self.recompute()
        made = self.current(TWIN)
        self.assertNotEqual(made, old)
        self.assertEqual(self.stale(made), set())
        self.refresh()
        self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", **self.form("Corta nueva", "Corta nueva", ramps={self.made["code_a"]})), {"FINISHED"})
        self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", confirm=True, in_steps=False), {"FINISHED"})
        fresh = self.current(NEW)
        self.assertEqual(self.output(made, self.dprov.ENTITY_SURFACE_ROLE)[1], self.output(fresh, self.dprov.ENTITY_SURFACE_ROLE)[1])
        a, b = (np.array(self.rows(f'SELECT x, y, level_m, left_m, right_m FROM "{self.output(uid, self.dprov.PIT_RAMPS_ROLE)[0]}" ORDER BY ramp, station'))
                for uid in (made, fresh))
        self.assertEqual(a.shape, b.shape)
        self.assertLessEqual(float(np.max(np.abs(a - b))), 1e-9)
        axis_after = a[:, :2]
        shift = float(np.max(np.hypot(*(axis_after[-3:] - axis_before[-3:]).T))) if axis_after.shape == axis_before.shape else float("nan")
        self.assertGreater(float(np.max(np.abs(axis_after[-3:] - axis_before[-3:]))) if axis_after.shape == axis_before.shape else 1.0, 0.0)
        REPORT.append(f"e: guía editada con {how}; {TWIN} obsoleta por la capa (ficha: «{card.lines[0].text}»); recalculada = corta nueva {NEW} "
                      f"(superficie bit a bit, eje y banda ≤ 10⁻⁹ m); fin del eje movido {shift:.3f} m")

    # --- f: otra rampa, «dentro» ---------------------------------------------------------------------------------------------------------------

    def test_f_an_inside_ramp_leaves_material_and_cuts_nothing(self) -> None:
        """E4, RF-032-11, RF-032-02: otra guía dibujada por la pared norte (sin revuelta) y «Rampa por guía…» en modo «dentro» de 401 a 409 m, añadida a la corta
        que ya tiene una rampa: queda obsoleta por ``ramps``; tras recalcular lleva las dos; la de dentro no excava (0 m³) y deja material (> 0 m³)."""
        values = self.draw_guide(GUIDE_B, switchback_at=None, dialog={"name": "RAMPA NORTE", "gradient": "10", "levels": "401 409", "guide_mode": "inside"})
        self.assertEqual(values["guide_layer"], "gis_fea_guia_rampa_norte")
        typed = {**values, "road_profile": self.road, "deviation": "5", "margin": "0,5", "hump": "0", "kind": "ADOPTADO", "source": SOURCE,
                 "source_kind": "DOCUMENT", "decided_by": PERSON, "reason": REASON, "scope": "PROJECT"}
        old = self.current(TWIN)
        self.assertEqual(self.ramp_order(typed, pit=TWIN), {"FINISHED"})
        code = self.ramp_code("RAMPA NORTE")
        self.assertIn(("parameter_changed", self.params.entity_key(TWIN, self.params.PitParam.RAMPS)), self.stale(old))
        self.recompute()
        figures = self.guide_figures(self.current(TWIN))
        self.assertEqual(set(figures), {self.made["code_a"], code})
        inside = figures[code]
        self.assertEqual(inside["des.pit_guide_cut_m3"], 0.0)
        self.assertGreater(inside["des.pit_guide_left_m3"], 0.0)
        self.assertEqual(inside["des.pit_guide_fill_m3"], 0.0)
        self.made["code_b"] = code
        REPORT.append(f"f: RAMPA NORTE ({code}) «dentro» en {TWIN}: desmonte {inside['des.pit_guide_cut_m3']:.1f} m³, deja {inside['des.pit_guide_left_m3']:,.1f} m³, "
                      f"terraplén {inside['des.pit_guide_fill_m3']:.1f} m³, eje {inside['des.pit_guide_axis_m']:.2f} m, media {inside['des.pit_guide_gradient_mean_pct']:.2f} %")

    # --- g: Esc a mitad -------------------------------------------------------------------------------------------------------------------------

    def test_g_escape_in_the_guided_step_leaves_nothing(self) -> None:
        """RF-032-25, RF-015-29: Esc cuando la barra dice «Insertando la rampa por guía…» de un cálculo por pasos: el modal acaba cancelado, «no queda nada a
        medias» y el proyecto queda igual (operaciones, datos, parámetros, cifras, obsoletos y ficheros)."""
        self.refresh()
        before = self.snapshot()
        modal, texts = self.calculate_in_steps(self.form("Corta de Esc", "Corta de Esc", ramps={self.made["code_a"]}), stop_at="Insertando la rampa por guía")
        self.assertIn("Insertando la rampa por guía", texts[-1])
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
        self.assertIn("Cálculo cancelado: no queda nada a medias", modal.report_log)
        self.assertIsNone(self.des_ops.calculation())
        self.assertEqual(self.snapshot(), before)
        REPORT.append(f"g: Esc en «{texts[-1]}»: nada escrito")

    # --- h: conmutar ida y vuelta ---------------------------------------------------------------------------------------------------------------

    def test_h_switching_to_blender_and_back_removes_the_preview_and_leaves_the_project(self) -> None:
        """UI-17, principio 8: con un cálculo abierto y su vista previa (la rampa por guía dibujada), conmutar a Blender (Ctrl+F10) la quita sin dejar
        manejadores ni temporizadores; volver no la pone; el proyecto queda como estaba."""
        entity = self.des_ops._entity_preview()  # noqa: SLF001
        self.addCleanup(entity.disable)
        self.addCleanup(self.des_ops.discard_calculation)
        self.refresh()
        before = self.snapshot()
        fingerprint = blender_ext.state_fingerprint()
        form = self.form("Corta conmutada", "Corta conmutada", ramps={self.made["code_a"]})
        self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", preview=True, **form), {"FINISHED"})
        self.assertEqual(bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", **form), {"FINISHED"})
        for _ in range(5000):
            if entity.tick() is None:
                break
        self.assertIn(self.draw_pit.GUIDE_AXIS, [batch.key for batch in entity.built().lines.batches])
        window = bpy.context.window_manager.windows[0]
        self.addCleanup(self.switcher.forget)
        home = window.workspace.name
        with mock.patch.object(self.switcher, "_marked", return_value={home}):
            self.assertTrue(self.switcher.toggle(window, "BLENDER").workspace)
        self.assertFalse(entity.enabled() or entity.drawing() or entity.building())
        with mock.patch.object(self.switcher, "_marked", return_value={home}):
            self.switcher.toggle(window, "GEOBLENDER")
        self.assertFalse(entity.enabled(), "volver no la pone sola")
        self.des_ops.discard_calculation()
        self.assertEqual(self.snapshot(), before)
        diff = blender_ext.fingerprint_diff(fingerprint, blender_ext.state_fingerprint())
        mine = [line for line in diff if line.startswith(("draw_handlers", "handlers", "timers")) and "switcher" not in line]
        self.assertEqual(mine, [], diff)
        REPORT.append("h: conmutar ida y vuelta quita la vista previa, sin manejadores ni temporizadores; el proyecto, igual")

    # --- i: congelar y reproducir ---------------------------------------------------------------------------------------------------------------

    def test_i_the_pits_with_guided_ramps_reproduce_the_same(self) -> None:
        """RF-009-11, RF-018-25 (lo pendiente de la T14): congelar V01 y reproducir, sin escribir nada, las cortas con rampas por guía (la capa de cada guía,
        congelada como entrada) da el mismo hash de cada dato que escribieron y las mismas cifras."""
        dialog = self.versions_ops.revision_dialog(self.project, self.v01.uid)
        outcome = None
        for step in self.freeze.freeze_steps(self.project, self.v01.uid, reason="Entrega del hito H2", accepted=self.versions_ops._acceptance(dialog.accepted)):  # noqa: SLF001
            outcome = step.result if step.result is not None else outcome
        revision = str(outcome.frozen.uid)
        before = self.snapshot()
        report = None
        for step in self.reproduce.reproduce_steps(self.project, revision):
            report = step.result if step.result is not None else report
        self.assertEqual(self.snapshot(), before, "reproducir no escribe")
        counted = []
        for code in (TWIN, NEW):
            uid = self.current(code)
            mine = [check for check in report.outputs if check.operation_uid == uid]
            self.assertGreaterEqual(len(mine), 8, code)
            self.assertTrue(all(check.same for check in mine), [(check.name, check.role) for check in mine if not check.same])
            found = [check for check in report.figures if check.operation_uid == uid]
            self.assertTrue(found and all(check.same for check in found), [check for check in found if not check.same])
            self.assertNotIn(uid, [note.operation_uid for note in report.not_reproducible])
            counted.append(f"{code}: {len(mine)} datos y {len(found)} cifras")
        REPORT.append(f"i: V01 congelada y reproducida sin escribir: {'; '.join(counted)}, iguales")

    # --- j: la capa en QGIS ---------------------------------------------------------------------------------------------------------------------

    def test_j_qgis_opens_the_layer_with_the_switchback_and_the_landings(self) -> None:
        """RF-032-23 (lo pendiente de la T18): QGIS 4.2 (PyQGIS sin ventana, sobre una copia del GeoPackage) abre ``des_pit_v01`` con su estilo y, de la corta,
        el eje, la banda (cerrada), la revuelta y los rellanos de sus rampas por guía, cada línea una ``LineStringZ`` válida en **una** regla, la de su tipo."""
        if not qgis.qgis_available():
            self.skipTest(f"[ENTORNO] qgis: {qgis.QGIS_HINT}")
        copy = self.folder / "copia"
        copy.mkdir()
        target = copy / "project.gpkg"
        shutil.copyfile(self.project.database_path, target)
        result = qgis.run_pyqgis(INSPECT, str(target), "des_pit_v01", TWIN)
        self.assertEqual(result.returncode, 0, qgis.output_of(result))
        (line,) = [text for text in result.stdout.splitlines() if text.startswith("RESULT")]
        seen = json.loads(line.removeprefix("RESULT"))
        self.assertTrue(seen["valid"])
        self.assertEqual((seen["renderer"], seen["rules"]), ("RuleRenderer", 21))
        guided = [item for item in seen["lines"] if item["ramp"]]
        self.assertEqual({item["kind"] for item in guided if item["ramp"] == self.made["code_a"]}, {"ramp", "band", "switchback", "landing"})
        for item in guided:
            self.assertEqual(item["rules"], [KIND_RULES[item["kind"]]], item["kind"])
            self.assertTrue(item["valid"] and not item["multi"] and item["wkb"] == LINESTRING_Z, item["kind"])
        self.assertTrue(all(item["closed"] for item in guided if item["kind"] == "band"))
        landings = [item for item in guided if item["kind"] == "landing"]
        self.assertTrue(all(max(item["z"]) - min(item["z"]) < 1e-9 for item in landings))
        counts = {kind: sum(1 for item in guided if item["kind"] == kind) for kind in KIND_RULES}
        REPORT.append(f"j: QGIS abre des_pit_v01 (21 reglas): líneas de las rampas por guía de {TWIN} {counts}, cada una en su regla")


def tearDownModule() -> None:
    """El informe del H2 (a la salida de errores)."""
    print("\nINFORME H2 (spec 032, T19):\n  " + "\n  ".join(REPORT), file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
