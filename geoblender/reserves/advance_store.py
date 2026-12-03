# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparar los avances con proyecto, **sin escribir nada** (spec 022, T29; HU-022-2; RF-022-08, 10, 13, 15, 16; §8 de la spec; plan 022 §2.1, §5.2.1, §5.2.2, §5.3.2 y §5.4; ADR-0034).

El homólogo, para los avances (``res.advances``), de ``phases_store.prepare_phases`` (T26) y de ``design.pit_store.prepare_pit_units`` de la 018: lo que se **lee** del proyecto y se **rechaza** antes de
calcular (:func:`prepare_advances`, :func:`prepare_advances_units`), con lo que se arma el :class:`~reserves.plan_model.AdvanceJob` completo de T14 a T25 y los hashes de contenido de todas las entradas
(para la operación de la T31). «Calcular» por pasos es la T30 y «Crear», la T31. Todo es de **solo lectura**: ni una operación, ni una fila, ni un parámetro, ni un fichero, ni un temporal
(RF-022-29, RF-011-25); en particular **no se crea ninguna fila «sin confirmar»** de ningún parámetro (la trampa de §2.1).

**Lo que se lee** (plan 022 §5.2.1; las entradas **nunca** se escriben):

* **El plan** (:func:`~reserves.plan_store.read_plan`): sus tablas ``res_plan*`` y sus valores **resueltos con su tipo** (versión → proyecto). Se valida entero antes de leer nada más
  (:meth:`~reserves.plan_model.Plan.validate`: la estructura, el rango de cada valor —producción cero o negativa, un periodo sin duración, con su rango, RF-008-03—, los dominios disjuntos y los repartos
  del 100 %, nombrando el periodo y la suma) y lo que falta (:meth:`~reserves.plan_model.Plan.missing`: ``res.advance_param_missing`` con la **clave**). Un plan sin periodos o sin frentes se rechaza
  (``res.advance_plan_empty``).
* **La partición de fases** de la versión (``res_phs_<código>``, T27; el código lo da la petición) y, de ella, el dominio de cada frente por los nombres de sus fases
  (``res.advance_phase_unknown`` si el frente nombra una fase que la partición no tiene) y si **cuenta para la producción** (D-15).
* **Las superficies** (la de partida, la final de cada frente, la restaurada y las de relleno y escombrera declaradas por periodo; por su **nombre**, de la versión o del proyecto): lo que rechaza
  :func:`~reserves.surfaces.surface_source` (un TIN, ``res.surface_is_tin``; un dato que no hay o de otra versión) y :func:`~reserves.surfaces.check_pair` (``res.surfaces_mismatch``: otra rejilla,
  otro CRS u otro datum vertical, **nombrando las dos superficies**; nunca un supuesto), **por cabeceras y antes de leer ninguna celda**; después se leen enteras en la rejilla del proyecto (tal como están,
  ``NaN`` sin dato, de solo lectura). **Decisión de T29** (T17 dijo «no existe clave del plan para la superficie restaurada»): ni la superficie de partida ni la restaurada son valores del plan, sino **elecciones
  de la orden** (el diálogo de «Avances por periodo…» las pide: plan 022 §5.3.3, como la capa de marcas en las fases): van en la :class:`AdvanceRequest` y la operación de la T31 las anota en sus ajustes y como
  entradas; no hace falta ningún parámetro nuevo. **Sin superficie restaurada no es un rechazo**: es el aviso ``res.advance_no_restored`` (caso límite de §8), pero **con restauración pedida sin retraso o
  sin ángulo** (``res.plan.{p}.restore_lag_m`` y ``restore_angle_deg``, sin valor por defecto: D-7) es un rechazo con la clave.
* **La columna de materiales** (``res_materials``, 011) con las bases y los espesores de sus unidades (de la misma rejilla; el espesor, sin comparar el datum vertical, como la 011) y las densidades, los K y los
  porcentajes resueltos con su tipo (versión → proyecto; los K van en el trabajo para la capacidad, pero **no** en las claves de la operación: P-8, cambiar un K no rehace los avances). Con la magnitud ``t``
  y sin columna, sin densidad de una unidad útil o con una útil «suelta» se rechaza (``res.advance_column_missing``, ``res.advance_density_missing``, ``res.advance_loose_useful``: los de la calibración, T14);
  con ``m3`` se puede calibrar sin ellas.
* **Los perfiles de banco** (013, por **clave**, sin importar ``design``: ``des.bench.{p}.height_m``, ``face_deg``, ``berm_m`` y ``anchor_m``, versión → proyecto, y la tolerancia de cara
  ``des.tolerance.face_deg``): un :class:`~reserves.plan_model.BenchSpec` por frente en números. Dos frentes con perfiles de distinta altura o de un ancla que no difiere en un número entero de bancos se rechazan
  con su propio mensaje (``res.advance_profile_mismatch``: las rodajas de la cubicación, T22, son de una sola altura).
* **El arranque de cada frente** (una capa del proyecto, ``Front.start``, con un campo opcional ``start_field`` que nombra el frente por su código o su nombre, cuando una capa sirve a varios): **un solo
  punto o una sola línea** (una entidad de varias partes, varias entidades elegidas o un polígono se rechazan con ``res.advance_start_invalid``; **decisión de T29**: el arranque se pasa al cálculo como una
  sola polilínea, así que varias partes se unirían con un tramo que no existe); sin entidad para el frente, ``res.advance_start_missing``; por **distancia**, un arranque fuera del dominio se rechaza con
  su propio mensaje (``res.advance_start_outside``; T15 lo echó en falta). Por azimut el arranque es la referencia del frente y no ha de estar dentro. **El aviso de un dominio sin conexión con el arranque
  (``res.advance_domain_unreachable``) lo da el cálculo**, que ya mide la distancia por el recinto (T30): preparar no la repite.
* **Las rampas por guía de cada avance** (spec 032, T31; RF-032-02, 21 y 22; DIFF-022j): los códigos que el plan nombra por avance (``res.plan.{p}.ramps.{f}.{i}``) se leen
  como las rampas de una corta (:func:`read_advance_ramps`, con ``design.pit_guide_front.read_front_ramps`` y lo vivo de la versión: la definición ``des_pit_ramp`` con sus valores
  ``des.pitramp.{q}.*`` y su perfil de pista) y van al trabajo (``AdvanceJob.ramps``); **sus claves son parámetros de la operación** (cambiar uno deja el plan obsoleto con su causa) y
  **la capa de cada guía, una entrada** (``PreparedAdvances.guides``, con su CRS comprobado y el hash de su registro en ``seen``: editarla en QGIS lo deja obsoleto). Un código que no
  es una rampa, una que no es por guía, un perfil de pista que no está o una capa que no está se rechazan con el avance, el campo y el valor.
* **Los contornos fijados** (RF-022-14, H-10): una capa de **polígonos** del proyecto que se elige (la propuesta editable ``res_apx_`` de la T31 o cualquier otra) con dos campos de texto, ``frente`` y
  ``periodo`` (:data:`CONTOUR_FRONT_FIELD`, :data:`CONTOUR_PERIOD_FIELD`: el código o el nombre), un :class:`~reserves.plan_model.FixedAdvance` por frente y periodo con **todas** sus partes (un contorno de varias
  partes es normal) y sus huecos; un frente o un periodo que el plan no tiene, o una geometría que no es un polígono, se rechazan con ``res.advance_contour_invalid``.
* **El CRS**: una capa (de arranque o de contornos) que no está en el del proyecto se rechaza **nombrándola** (``res.advance_crs_mismatch``).
* **El espesor mínimo de la 011** (``res.min_thickness_m``), el umbral de presencia (``res.anthropic_presence_m``) y la tolerancia de cara (``des.tolerance.face_deg``), con el valor por defecto de su definición
  si no tienen fila: **el espesor mínimo de los avances es el de la 011** (no hay otro: §11 de la spec); las máscaras de la 012 entran por la partición (su recinto), no por separado. Con la proyección
  (``point_scale``), si quien llama la tiene.
* **La versión** editable (``core.version_not_editable``, RF-009-21) y **el proyecto en escritura** (``core.read_only``, como al abrir una operación): preparar, aunque no escriba, es el paso previo de crear.

Lo que **no** se rechaza al preparar porque solo lo sabe el cálculo (T30): que un frente agote su dominio o salte un banco (``res.advance_domain_exhausted``, ``res.advance_jump``) y que «el resto» tenga un
objetivo negativo (``res.advance_rest_negative``: depende de lo alcanzable de los frentes); salen de ``calibrate_plan`` con el trabajo que da :func:`prepare_advances`.

**Los hashes de contenido** (:attr:`PreparedAdvances.sha256`, para la operación de la T31): del plan (estructura y valores), de la partición (los polígonos y «cuenta» de cada fase), de cada superficie leída
(sus celdas y su rejilla), de cada arranque (su geometría), de los contornos (su geometría por frente y periodo) y de la columna; **cambian con la geometría o el contenido y no con un campo ajeno** (otro
atributo de la capa de arranque, el orden de las entidades). :attr:`PreparedAdvances.seen` guarda el hash de contenido que tenía en el registro del proyecto cada dato leído, para que «Crear» detecte
(``res.phase_input_changed``-like, T31) que cambió entre calcular y crear.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from collections.abc import Callable, Collection, Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import numpy as np

from ..core.datasets import registry as dataset_registry
from ..core.datasets.model import DatasetRecord
from ..core.params import PROJECT_SCOPE, VERSION_SCOPE, ParameterStore, ResolvedParam, definition
from ..core.provenance.messages import ProvenanceError
from ..core.versions import store as versions_store
from ..core.versions.model import Version, VersionError
from ..gis.grid import Grid
from ..gis.messages import GisError
from ..gis.store import StoreProject, read_features
from ..gis.vector import FeatureLayer
from . import provenance as declared
from .advance_calibrate import KernelEvaluator
from .materials import MaterialColumn, column_rows, read_column
from .messages import ResError
from .params import ANTHROPIC_PRESENCE, MIN_THICKNESS, STAGES_TOLERANCE, FrontParam, PlanParam, front_key, plan_key, ramps_key
from .phases_layer import read_phase_layer
from .phases_rules import line_cells
from .plan_lacking import BENCH_VALUES, FACE_TOLERANCE, bench_keys, lacking, lacking_error, layer_label, required_keys
from .plan_model import AdvanceAccess, AdvanceFinding, AdvanceGuide, AdvanceJob, BenchSpec, FillInput, FixedAdvance, Front, FrontInput, Period, PhaseDomain, Plan
from .plan_names import partition_label
from .plan_store import read_plan
from .polygons import Polygon, domain_edges, weights
from .surfaces import BAND_ROWS, SurfaceRef, SurfaceSource, band_reader, check_pair, surface_source
from .volumes import START, base_role, thickness_role

__all__ = [
    "CONTOUR_FRONT_FIELD",
    "CONTOUR_PERIOD_FIELD",
    "FACE_TOLERANCE",
    "AdvanceRequest",
    "PreparedAdvances",
    "bench_keys",
    "contours_sha256",
    "edited_contours",
    "merge_fixed",
    "partition_sha256",
    "phase_domains",
    "plan_sha256",
    "prepare_advances",
    "prepare_advances_units",
    "read_advance_ramps",
    "start_sha256",
    "surface_sha256",
]

CONTOUR_FRONT_FIELD = "frente"
"""El campo de texto de la capa de contornos fijados que nombra el frente (su código o su nombre): el que escribirá la capa propuesta ``res_apx_`` (T31)."""
CONTOUR_PERIOD_FIELD = "periodo"
"""El campo que nombra el periodo (su código o su nombre)."""
_CODE = re.compile(r"[a-z][a-z0-9_]*")
_POINT, _LINE, _POLYGON = "point", "line", "polygon"
_NONE = "—"
MAX_SEEN = 6
"""Cuántos valores del campo «frente» de una capa de arranque nombra el rechazo de ``res.advance_start_value`` (los demás, «…»)."""


# --- Lo que se pide y lo que se prepara -------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AdvanceRequest:
    """Lo que elige la persona en el diálogo de «Avances por periodo…» (plan 022 §5.3.3): el ``plan`` (su código en ``res_plan``), la ``partition`` de fases de la versión (su código,
    ``phs_001``), la superficie de ``start`` (por su nombre), la ``restored`` (``None``: sin restauración progresiva, con aviso), el ``start_field`` (el campo de las capas de arranque que nombra el
    frente: ``None`` si cada capa es de un solo frente) y la capa de ``contours`` fijados (``None``: ninguno) con sus campos de frente y de periodo."""

    plan: str
    partition: str
    start: str
    restored: str | None = None
    start_field: str | None = None
    contours: str | None = None
    contour_front_field: str = CONTOUR_FRONT_FIELD
    contour_period_field: str = CONTOUR_PERIOD_FIELD

    def __post_init__(self) -> None:
        for attr in ("plan", "partition", "start", "contour_front_field", "contour_period_field"):
            value = getattr(self, attr)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"«{attr}» de la petición es un texto que no está vacío, no {value!r}")
        for attr in ("restored", "start_field", "contours"):
            value = getattr(self, attr)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"«{attr}» de la petición es un texto que no está vacío o ``None``, no {value!r}")


@dataclass(frozen=True, slots=True, eq=False)
class PreparedAdvances:
    """Lo que se lee y se comprueba antes de calcular unos avances (:func:`prepare_advances_units`): la ``request``, la ``version``, el ``job`` (:class:`~reserves.plan_model.AdvanceJob`
    completo: todo lo leído y nada del proyecto), las ``sources`` (las superficies fijas de la 011 por papel —``volumes.START``, ``base_role`` y ``thickness_role`` de cada unidad—, que son **las mismas**
    que lee el trabajo: ``advance_figures.cubicate_steps`` no escribe otra copia), las ``surfaces`` leídas por papel con su nombre de dato (``start``, ``restored``, ``final:<frente>``,
    ``fill:<relleno>``), el nombre del dato de la partición (``partition_dataset``), las claves de los parámetros de que depende la operación (``keys``: **sin los K**, P-8) y todos los que lee el trabajo
    resueltos con su tipo (``values``: la clave, ``None`` si ningún ámbito la tiene), los hashes de contenido de lo leído (``sha256``; véase el módulo), el hash del registro de cada dato leído
    (``seen``), los avisos (``warnings``: de momento, la falta de superficie restaurada), el CRS del proyecto (``crs_epsg``) y la tolerancia de los momentos de la 011 (``stages_tolerance_pct``, %:
    ``res.stages_tolerance_pct`` con su valor por defecto si no tiene fila; T30: la comparación de la suma de los avances con la directa la necesita) y, desde la T32, los avances **fijados a mano**
    sobre la propia capa propuesta (``hand_fixed``: los que **trae** un recálculo, ``reserves.advance_recompute``; ya están dentro de ``job.fixed``, con su hash propio en ``sha256["hand_fixed"]``) y,
    desde la T51, la accesibilidad de las pistas de sus MDT (``access``: ``None`` al preparar; la pone :func:`reserves.advance_access.attach_access` con el proyecto, solo para «Calcular» y el recálculo;
    **no es una entrada de la operación**: no entra en ``sha256``, ``seen`` ni ``keys``, y la reproducción congelada nunca la tiene). Desde la spec 032 (T31), las capas de las guías de
    sus rampas por guía (``guides``, sin repetir: entradas de la operación) y el nombre de cada rampa (``ramp_names``, código → nombre: lo anota la operación en sus ajustes para reproducir)."""

    request: AdvanceRequest
    version: Version
    job: AdvanceJob
    sources: Mapping[str, SurfaceSource]
    surfaces: Mapping[str, str]
    partition_dataset: str
    keys: tuple[str, ...]
    values: Mapping[str, ResolvedParam | None]
    sha256: Mapping[str, str]
    seen: Mapping[str, str]
    warnings: tuple[AdvanceFinding, ...]
    crs_epsg: int
    stages_tolerance_pct: float
    hand_fixed: tuple[FixedAdvance, ...] = ()
    access: AdvanceAccess | None = None
    guides: tuple[str, ...] = ()
    ramp_names: Mapping[str, str] = MappingProxyType({})

    @property
    def plan(self) -> Plan:
        """El plan leído."""
        return self.job.plan

    @property
    def code(self) -> str:
        """El código del plan."""
        return self.request.plan


# --- Los hashes de contenido -------------------------------------------------------------------------------------------------------------


def _text(digest: Any, *items: str) -> None:
    for item in items:
        data = item.encode("utf-8")
        digest.update(len(data).to_bytes(4, "little"))
        digest.update(data)


def _array(digest: Any, array: np.ndarray) -> None:
    data = np.ascontiguousarray(array, dtype=np.float64)
    digest.update(np.int64(data.shape[0]).tobytes())
    digest.update(data.tobytes())


def _rings(digest: Any, polygons: Sequence[Polygon]) -> None:
    digest.update(np.int64(len(polygons)).tobytes())
    for part in polygons:
        digest.update(np.int64(len(part.rings)).tobytes())
        for ring in part.rings:
            _array(digest, ring)


def plan_sha256(plan: Plan) -> str:
    """El hash del contenido del plan: su estructura (periodos, frentes con su dominio, rellenos, cada uno con su código y su nombre) y todos sus valores por clave, ordenados (``None``: sin declarar)."""
    body = {
        "code": plan.code, "name": plan.name, "periods": [(item.code, item.name) for item in plan.periods],
        "fronts": [(item.code, item.name, list(item.domain)) for item in plan.fronts],
        "fills": [(item.code, item.name, item.kind, item.period, item.surface) for item in plan.fills],
        "values": sorted(plan.values().items()),
    }
    digest = hashlib.sha256(b"advances.plan/1")
    digest.update(json.dumps(body, ensure_ascii=False, sort_keys=True, allow_nan=False, default=str).encode("utf-8"))
    return digest.hexdigest()


def partition_sha256(phases: Sequence[PhaseDomain]) -> str:
    """El hash de la partición leída: por fase (por nombre) su «cuenta» y los anillos de sus polígonos."""
    digest = hashlib.sha256(b"advances.phases/1")
    for phase in sorted(phases, key=lambda item: item.name):
        _text(digest, phase.name, "1" if phase.counts else "0")
        _rings(digest, phase.polygons)
    return digest.hexdigest()


def surface_sha256(grid: Grid, values: np.ndarray) -> str:
    """El hash de una superficie leída: la geometría de su rejilla (oeste, norte, pasos y tamaño) y sus celdas float64 tal como están."""
    digest = hashlib.sha256(b"advances.surface/1")
    digest.update(np.array([grid.west, grid.north, grid.dx, grid.dy, grid.ncols, grid.nrows], dtype=np.float64).tobytes())
    digest.update(np.ascontiguousarray(values, dtype=np.float64).tobytes())
    return digest.hexdigest()


def start_sha256(points: np.ndarray) -> str:
    """El hash del arranque de un frente: su geometría absoluta float64 (no los campos de su capa)."""
    digest = hashlib.sha256(b"advances.start/1")
    _array(digest, np.asarray(points, dtype=np.float64))
    return digest.hexdigest()


def contours_sha256(fixed: Sequence[FixedAdvance]) -> str:
    """El hash de los contornos fijados: por frente y periodo (en ese orden) los anillos de sus polígonos (no otro campo de la capa)."""
    digest = hashlib.sha256(b"advances.contours/1")
    for item in sorted(fixed, key=lambda value: (value.front, value.period)):
        _text(digest, item.front, item.period)
        _rings(digest, item.polygons)
    return digest.hexdigest()


def _column_sha256(column: MaterialColumn | None) -> str:
    digest = hashlib.sha256(b"advances.materials/1")
    if column is not None:
        digest.update(json.dumps([[str(cell) for cell in row] for row in column_rows(column)], ensure_ascii=False, allow_nan=False).encode("utf-8"))
    return digest.hexdigest()


# --- Lo que se lee del proyecto ----------------------------------------------------------------------------------------------------------


def _obj_plan(plan: Plan) -> str:
    return f"Plan de avances «{plan.shown}»"


def _missing(plan: Plan, key: str) -> ResError:
    return lacking_error(plan, (key,))


def _profile_names(project: StoreProject) -> dict[str, str]:
    """Código → nombre que le dio la persona de cada perfil de banco del proyecto (``des_bench_profile``), para decir lo que falta de un perfil por su nombre (UI-08); sin la tabla, vacío."""
    with project.read() as conn:
        try:
            return {str(code): str(name) for code, name in conn.execute("SELECT code, name FROM des_bench_profile")}
        except sqlite3.OperationalError:
            return {}


def _require_writable(project: StoreProject) -> None:
    """Un proyecto en solo lectura no prepara lo que luego se crearía (``core.read_only``, el mismo rechazo que al abrir la operación)."""
    if project.writable:
        return
    reason = "cerrado" if project.closed else str(project.status.message).removeprefix("Solo lectura: ")
    raise ProvenanceError("core.read_only", project=project.name, reason=reason)


def _version(project: StoreProject, version: str | None) -> Version:
    with project.read() as conn:
        if version is None or not str(version).strip():
            raise VersionError("core.version_required", field="versión activa", value=version, op_type=declared.ADVANCES)
        return versions_store.require_editable(conn, str(version))


def _open(ring: np.ndarray) -> np.ndarray:
    """El anillo float64 sin repetir al final el primer vértice (un GeoPackage guarda los anillos cerrados)."""
    array = np.ascontiguousarray(np.asarray(ring, dtype=np.float64)[:, :2])
    if len(array) > 1 and bool((array[0] == array[-1]).all()):
        array = array[:-1]
    return array


def _epsg(value: object) -> str:
    return _NONE if value is None else f"EPSG:{value}"


def _record(conn: sqlite3.Connection, name: str, version: Version) -> DatasetRecord | None:
    """El dato vivo ``name`` de la versión o, si no lo tiene, del proyecto."""
    found = dataset_registry.get(conn, name, version_uid=version.uid)
    if found is None:
        found = dataset_registry.get(conn, name)
    return found if found is not None and found.live else None


def _read_layer(project: StoreProject, name: str, version: Version) -> tuple[FeatureLayer, DatasetRecord]:
    """La capa de entidades ``name`` (de la versión o del proyecto), **solo lectura**, con su CRS comprobado contra el del proyecto: ``gis.dataset_unknown`` si no hay tal dato,
    ``res.advance_crs_mismatch`` **nombrándola** si su CRS (el de su dato o el de su tabla) no es el del proyecto."""
    expected = int(project.record.crs_epsg)
    with project.read() as conn:
        record = _record(conn, name, version)
        if record is None:
            raise GisError("gis.dataset_unknown", obj=f"Capa «{name}»", field="dato", value=name)
        row = conn.execute("SELECT srs_id FROM gpkg_geometry_columns WHERE table_name = ?", (record.locator,)).fetchone()
        found = read_features(conn, record.locator)
    for epsg in (record.crs_epsg, None if row is None else row[0]):
        if epsg is not None and int(epsg) != expected:
            raise ResError("res.advance_crs_mismatch", obj=f"Capa «{name}»", field="CRS", value=_epsg(epsg), layer=name, project=_epsg(expected))
    return found, record


def _column(layer: FeatureLayer, wanted: str, name: str) -> str:
    """La columna de ``layer`` que se llama ``wanted`` (por su campo o su columna); ``res.phase_field_missing`` con la capa y el campo si no la tiene."""
    for column in layer.columns:
        if wanted in (column.field, column.column):
            return column.column
    raise ResError("res.phase_field_missing", obj=f"Capa «{name}»", field="campo", value=wanted, layer=name)


def _partition(project: StoreProject, request: AdvanceRequest, version: Version) -> tuple[str, tuple[PhaseDomain, ...], str]:
    """La partición ``request.partition`` de la versión: el nombre de su dato, sus fases (:class:`~reserves.plan_model.PhaseDomain`, anillos abiertos float64, en su orden) y el hash de su registro.
    ``res.advance_partition_missing`` si la versión no la tiene."""
    name = declared.dataset_name(declared.PHASE_LAYER, request.partition)
    with project.read() as conn:
        record = dataset_registry.get(conn, name, version_uid=version.uid)
        rows = () if record is None or not record.live else read_phase_layer(conn, record.locator)
    if record is None or not record.live or not rows:
        with project.read() as conn:
            shown = partition_label(conn, request.partition, version.uid)  # el nombre que le dio la persona, nunca su código (UI-08; T57)
        raise ResError("res.advance_partition_missing", obj=f"Partición «{shown}»", field="partición", value=shown, version=version.code)
    return record.name, phase_domains(rows), record.content_sha256


def phase_domains(rows: Sequence[Any]) -> tuple[PhaseDomain, ...]:
    """Las fases de las filas de una capa de la partición (``reserves.phases_layer.read_phase_layer``) como dominios de los frentes (:class:`~reserves.plan_model.PhaseDomain`: anillos abiertos float64, en su
    orden): lo que lee la preparación del proyecto y lo que lee la reproducción de lo congelado (T32), el mismo código."""
    phases = []
    fid = 0
    for row in sorted(rows, key=lambda item: (item.order, item.name)):
        parts = []
        for rings in row.polygons:
            fid += 1
            parts.append(Polygon(fid, row.name, tuple(_open(ring) for ring in rings)))
        phases.append(PhaseDomain(row.name, tuple(parts), bool(row.counts)))
    return tuple(phases)


def _resolve(project: StoreProject, version: Version, keys: Sequence[str]) -> dict[str, ResolvedParam]:
    """Los valores de ``keys`` como los resolvería una operación que empezara ahora (versión → proyecto), con su tipo, su unidad y su ámbito. **No crea ninguna fila.** Las claves que ningún
    ámbito tiene no salen."""
    if not keys:
        return {}
    with project.read() as conn:
        return ParameterStore(project).resolve_many(conn, list(keys), (VERSION_SCOPE, PROJECT_SCOPE), version=version.uid)  # type: ignore[arg-type]


def _number(found: Mapping[str, ResolvedParam], key: str) -> float | None:
    """El valor de ``key`` como número: el de su fila o, si no tiene, el valor por defecto de su definición (``None`` si no hay ni uno ni otro)."""
    row = found.get(key)
    if row is not None and row.value is not None:
        return float(row.value)  # type: ignore[arg-type]
    declared_default = definition(key)
    return None if declared_default is None or declared_default.default is None else float(declared_default.default)  # type: ignore[arg-type]


# --- Preparar ------------------------------------------------------------------------------------------------------------------------------


def prepare_advances(project: StoreProject, request: AdvanceRequest, *, version: str | None, point_scale: float | None = None,
                     hand_fixed: Callable[[Plan], Sequence[FixedAdvance]] | None = None) -> PreparedAdvances:
    """La preparación entera de :func:`prepare_advances_units` de una vez (sin ceder el hilo): la :class:`PreparedAdvances`, con los mismos rechazos y sin escribir nada."""
    work = prepare_advances_units(project, request, version=version, point_scale=point_scale, hand_fixed=hand_fixed)
    while True:
        try:
            next(work)
        except StopIteration as stop:
            result: PreparedAdvances = stop.value
            return result


def prepare_advances_units(project: StoreProject, request: AdvanceRequest, *, version: str | None, point_scale: float | None = None,
                           hand_fixed: Callable[[Plan], Sequence[FixedAdvance]] | None = None) -> Iterator[None]:
    """Las unidades (cada ``yield``, una; para componerlas con ``pace``) que preparan ``request`` en ``version`` (código o uid; véase el módulo): el valor que devuelve (``StopIteration.value``) es la
    :class:`PreparedAdvances`. **Nada se escribe.** Los rechazos salen al avanzar y **de lo barato a lo caro**: el proyecto y la versión, el plan y sus parámetros, la partición, los perfiles, las
    superficies (por cabeceras, antes de leer ninguna celda), las capas, la columna y, con el trabajo armado, lo que impide pesar la magnitud. ``hand_fixed`` (T32; RF-022-14; solo lo da un recálculo,
    ``reserves.advance_recompute``): lo que da, del plan ya leído, son los avances **fijados a mano** que se añaden a los de la capa de contornos y los **sustituyen** si son del mismo frente y periodo."""
    if not isinstance(request, AdvanceRequest):
        raise TypeError(f"se prepara una AdvanceRequest, no {request!r}")
    _require_writable(project)
    found = _version(project, version)
    yield
    plan = _plan(project, request, found)
    yield
    partition_dataset, phases, partition_seen = _partition(project, request, found)
    by_name = {item.name: item for item in phases}
    for front in plan.fronts:
        for phase in front.domain:
            if phase not in by_name:
                with project.read() as conn:
                    shown = partition_label(conn, request.partition, found.uid)  # el nombre de la partición, no su código (UI-08; T57)
                raise ResError("res.advance_phase_unknown", obj=f"Frente «{front.shown}»", field="dominio", value=phase, front=front.shown, partition=shown)
    yield
    profiles, profile_values = _profiles(project, plan, found)
    resolved_tail = _resolve(project, found, (FACE_TOLERANCE, MIN_THICKNESS, ANTHROPIC_PRESENCE, STAGES_TOLERANCE))
    face_tolerance = _number(resolved_tail, FACE_TOLERANCE)
    if face_tolerance is None:
        raise _missing(plan, FACE_TOLERANCE)
    min_thickness = _number(resolved_tail, MIN_THICKNESS)
    presence = _number(resolved_tail, ANTHROPIC_PRESENCE)
    if min_thickness is None:
        raise _missing(plan, MIN_THICKNESS)
    if presence is None:
        raise _missing(plan, ANTHROPIC_PRESENCE)
    stages_tolerance = _number(resolved_tail, STAGES_TOLERANCE)
    if stages_tolerance is None:
        raise _missing(plan, STAGES_TOLERANCE)
    warnings = _restoration(plan, request)
    yield
    names = _surface_names(plan, request)
    sources = {role: _surface(project, name, found) for role, name in names.items()}
    start_source = sources["start"]
    grid = start_source.grid
    if grid is None:  # inalcanzable: la partida es un dato por su nombre, que siempre es una rejilla
        raise ValueError("la superficie de partida no tiene rejilla")
    for role, source in sources.items():
        if role != "start":
            check_pair(start_source, source)
    yield
    layers: dict[str, tuple[FeatureLayer, DatasetRecord]] = {}
    for front in plan.fronts:
        assert front.start is not None
        if front.start not in layers:
            layers[front.start] = _read_layer(project, front.start, found)
    contours: tuple[FixedAdvance, ...] = ()
    contour_seen: dict[str, str] = {}
    if request.contours is not None:
        layer, record = _read_layer(project, request.contours, found)
        contours = _fixed(layer, request, plan, only=_own_proposal_edits(project, found.uid, request, plan))
        contour_seen[record.name] = record.content_sha256
    by_hand = () if hand_fixed is None else merge_fixed((), tuple(hand_fixed(plan)))
    starts = {front.code: _start_xy(layers[str(front.start)][0], str(front.start), front, request.start_field) for front in plan.fronts}
    guide_records: dict[str, tuple[FeatureLayer, DatasetRecord]] = {}
    ramps, ramp_keys, guides, ramp_names = read_advance_ramps(plan, lambda: _project_source(project, found, guide_records))
    yield
    column, column_sources, column_datasets = _column_of(project, found)
    for role, source in column_sources.items():
        check_pair(start_source, source, vertical=not role.startswith("thickness_"))
    yield
    arrays: dict[str, np.ndarray] = {}
    for role, source in sources.items():
        arrays[role] = yield from _read(source, grid)
    base_arrays: dict[str, np.ndarray] = {}
    for role, source in column_sources.items():
        base_arrays[role] = yield from _read(source, grid)
    for front in plan.fronts:
        if front.mode == "distance":
            domain = tuple(polygon for phase in front.domain for polygon in by_name[phase].polygons)
            if not _starts_inside(starts[front.code], domain, grid):
                raise ResError("res.advance_start_outside", obj=f"Frente «{front.shown}»", field=front_key(plan.code, front.code, FrontParam.START), value=", ".join(front.domain),
                               front=front.shown, layer=str(front.start))
    yield
    column_keys = () if column is None else declared.tonnage_params(column)
    resolved_column = _resolve(project, found, column_keys)
    plan_keys = tuple(plan.values())
    keys = (*plan_keys, *(key for profile in profiles for key in bench_keys(profile)), MIN_THICKNESS, ANTHROPIC_PRESENCE, FACE_TOLERANCE, STAGES_TOLERANCE,
            *(key for key in column_keys if not key.endswith(".swell")), *ramp_keys)
    resolved_plan = _resolve(project, found, plan_keys)
    values: dict[str, ResolvedParam | None] = {key: resolved_plan.get(key) for key in plan_keys}
    values.update({key: profile_values.get(key) for key in profile_values})
    values.update({key: resolved_tail.get(key) for key in (MIN_THICKNESS, ANTHROPIC_PRESENCE, FACE_TOLERANCE, STAGES_TOLERANCE)})
    values.update({key: resolved_column.get(key) for key in column_keys})
    if ramp_keys:
        resolved_ramps = _resolve(project, found, ramp_keys)
        values.update({key: resolved_ramps.get(key) for key in ramp_keys})
    fronts = tuple(FrontInput(front.code, profiles_by_front(plan, profiles)[front.code], arrays[f"final:{front.code}"], starts[front.code]) for front in plan.fronts)
    fills = tuple(FillInput(fill.code, arrays[f"fill:{fill.code}"]) for fill in plan.fills)
    job = AdvanceJob(plan, grid, arrays["start"], phases, fronts, fills, arrays.get("restored"), merge_fixed(contours, by_hand), column,
                     {code: base_arrays[base_role(code)] for code in _codes(column, "base", base_arrays)},
                     {code: base_arrays[thickness_role(code)] for code in _codes(column, "thickness", base_arrays)},
                     {key: row for key, row in resolved_column.items()}, min_thickness, presence, face_tolerance, point_scale, ramps)
    for front in plan.fronts:  # lo que impide pesar la magnitud o medir el frente: los rechazos de la calibración (T14), al llamar y sin calcular nada
        KernelEvaluator.prepare(job, front.code).close()
    yield
    sha = _hashes(plan, phases, names, arrays, grid, starts, contours, column, base_arrays)
    if by_hand:
        sha["hand_fixed"] = contours_sha256(by_hand)
    seen = _seen(project, found, (*names.values(), *column_datasets.values()), {**layers, **guide_records}, contour_seen, partition_dataset, partition_seen)
    return PreparedAdvances(  # type: ignore[return-value]
        request, found, job, MappingProxyType({START: start_source, **{role: source for role, source in column_sources.items()}}),
        MappingProxyType(dict(names)), partition_dataset, tuple(dict.fromkeys(keys)), MappingProxyType(values), MappingProxyType(sha), MappingProxyType(seen), warnings,
        int(project.record.crs_epsg), stages_tolerance, by_hand, None, guides, MappingProxyType(ramp_names))


def _project_source(project: StoreProject, version: Version, records: dict[str, tuple[FeatureLayer, DatasetRecord]]) -> Any:
    """Lo vivo de la versión para leer las rampas por guía de los avances (``design.pit_guide_front.ProjectRampSource``): la capa de cada guía, con :func:`_read_layer` (su CRS) y una sola vez,
    y su registro en ``records`` (el hash de lo que se leyó, ``seen``)."""
    from ..design.pit_guide_front import ProjectRampSource  # solo con rampas por guía: el plan sin ellas no carga la cadena de la 032

    def guide_layer(name: str) -> FeatureLayer:
        if name not in records:
            records[name] = _read_layer(project, name, version)
        return records[name][0]

    return ProjectRampSource(project, version.uid, guide_layer)


def read_advance_ramps(plan: Plan, source: Callable[[], Any]) -> tuple[tuple[AdvanceGuide, ...], tuple[str, ...], tuple[str, ...], dict[str, str]]:
    """Las rampas por guía de los avances de ``plan`` (spec 032, T31; RF-032-22): por frente y periodo, en el orden del plan, las que nombra ``res.plan.{p}.ramps.{f}.{i}``, leídas de la
    ``RampSource`` que da ``source`` (``design.pit_guide_front``: lo vivo al preparar, lo congelado al reproducir; solo se pide si el plan tiene alguna). Devuelve los avances con sus rampas
    (:class:`~reserves.plan_model.AdvanceGuide`), las claves de los parámetros que se leyeron, las capas de sus guías (sin repetir) y el nombre de cada rampa. Los rechazos, de
    ``read_front_ramps``, nombran el plan, el frente, el periodo y la clave."""
    wanted = [(front, period, front.ramps_in(period.code)) for front in plan.fronts for period in plan.periods if front.ramps_in(period.code)]
    if not wanted:
        return (), (), (), {}
    from ..design.pit_guide_front import read_front_ramps  # solo con rampas por guía

    reader = source()
    found: list[AdvanceGuide] = []
    keys: list[str] = []
    layers: list[str] = []
    names: dict[str, str] = {}
    for front, period, codes in wanted:
        place = f"Plan «{plan.shown}», frente «{front.shown}», periodo «{period.shown}»"
        read = read_front_ramps(codes, reader, place=place, field=ramps_key(plan.code, front.code, period.code))
        found += [AdvanceGuide(front.code, period.code, ramp) for ramp in read.ramps]
        keys += read.keys
        layers += read.layers
        names.update({ramp.ramp.code: ramp.ramp.name for ramp in read.ramps})
    return tuple(found), tuple(dict.fromkeys(keys)), tuple(dict.fromkeys(layers)), names


def _codes(column: MaterialColumn | None, what: str, arrays: Mapping[str, np.ndarray]) -> tuple[str, ...]:
    """Los códigos de las unidades de ``column`` con base (``base``) o espesor (``thickness``) leídos en ``arrays``."""
    if column is None:
        return ()
    role = base_role if what == "base" else thickness_role
    return tuple(unit.code for unit in column.units if role(unit.code) in arrays)


def profiles_by_front(plan: Plan, profiles: Mapping[str, BenchSpec]) -> dict[str, BenchSpec]:
    """El perfil de banco de cada frente (su código) de los ``profiles`` leídos por código de perfil."""
    return {front.code: profiles[str(front.profile)] for front in plan.fronts}


def _plan(project: StoreProject, request: AdvanceRequest, version: Version) -> Plan:
    """El plan ``request.plan`` leído y validado (véase el módulo): ``res.advance_plan_unknown``, la estructura, los rangos, los dominios, los repartos, lo que falta y un plan vacío."""
    plan = read_plan(project, request.plan, version=version.uid)
    if plan is None:
        raise ResError("res.advance_plan_unknown", obj=f"Plan «{request.plan}»", field="plan", value=request.plan)
    plan.validate()
    if not plan.periods or not plan.fronts:
        raise ResError("res.advance_plan_empty", obj=_obj_plan(plan), field="periodos y frentes", value=len(plan.periods), plan=plan.shown, fronts=len(plan.fronts))
    found = lacking(plan, _resolve(project, version, required_keys(plan)), restored=request.restored is not None)
    if found:  # todo lo que falta, dicho una vez y por su nombre (T68, E-2)
        raise lacking_error(plan, found, _profile_names(project))
    return plan


def _profiles(project: StoreProject, plan: Plan, version: Version) -> tuple[dict[str, BenchSpec], dict[str, ResolvedParam | None]]:
    """El perfil de banco de cada código que usan los frentes (:class:`~reserves.plan_model.BenchSpec` en números) y los valores resueltos con su tipo; ``res.advance_param_missing`` con la clave si falta
    alguno; ``res.advance_profile_mismatch`` si dos frentes no comparten la altura y el ancla de banco (módulo la altura)."""
    codes = tuple(dict.fromkeys(str(front.profile) for front in plan.fronts))
    for code in codes:
        if _CODE.fullmatch(code) is None:
            raise _missing(plan, f"des.bench.{code}.{BENCH_VALUES[0]}")
    resolved = _resolve(project, version, [key for code in codes for key in bench_keys(code)])
    found: dict[str, BenchSpec] = {}
    for code in codes:
        numbers = []
        for key in bench_keys(code):
            row = resolved.get(key)
            if row is None or row.value is None:
                raise _missing(plan, key)
            numbers.append(float(row.value))  # type: ignore[arg-type]
        found[code] = BenchSpec(code, *numbers)
    first = plan.fronts[0]
    for other in plan.fronts[1:]:
        a, b = found[str(first.profile)], found[str(other.profile)]
        shift = (b.anchor_m - a.anchor_m) / a.height_m
        if b.height_m != a.height_m or abs(shift - round(shift)) > 1e-9:
            raise ResError("res.advance_profile_mismatch", obj=f"Frente «{other.shown}»", field=front_key(plan.code, other.code, FrontParam.PROFILE),
                           value=f"{a.height_m} m y {a.anchor_m} m frente a {b.height_m} m y {b.anchor_m} m", front=first.shown, other=other.shown)
    return found, {key: resolved.get(key) for code in codes for key in bench_keys(code)}


def _restoration(plan: Plan, request: AdvanceRequest) -> tuple[AdvanceFinding, ...]:
    """Con superficie restaurada, el retraso y el ángulo de transición (sin valor por defecto: D-7) o ``res.advance_param_missing`` con la clave; sin ella, el aviso ``res.advance_no_restored``."""
    if request.restored is None:
        return (AdvanceFinding("res.advance_no_restored", "", values={"value": plan.code}),)
    for param, value in ((PlanParam.RESTORE_LAG, plan.restore_lag_m), (PlanParam.RESTORE_ANGLE, plan.restore_angle_deg)):
        if value is None:
            raise _missing(plan, plan_key(plan.code, param))
    return ()


def _surface_names(plan: Plan, request: AdvanceRequest) -> dict[str, str]:
    """Las superficies que se leen por papel (``start``, ``final:<frente>``, ``fill:<relleno>``, ``restored``) con su nombre de dato, en el orden en que se comprueban."""
    names = {"start": request.start}
    for front in plan.fronts:
        names[f"final:{front.code}"] = str(front.final)
    for fill in plan.fills:
        names[f"fill:{fill.code}"] = fill.surface
    if request.restored is not None:
        names["restored"] = request.restored
    return names


def _surface(project: StoreProject, name: str, version: Version) -> SurfaceSource:
    """La superficie ``name`` (de la versión o del proyecto; ``res.surface_is_tin``, ``gis.dataset_unknown``, ``res.surface_other_version``) como fuente, sin leer sus celdas."""
    return surface_source(project, SurfaceRef(dataset=name, label=name), version_uid=version.uid)


def _read(source: SurfaceSource, grid: Grid) -> Generator[None, None, np.ndarray]:
    """Las celdas de ``source`` en ``grid`` tal como están (``NaN`` sin dato; una cota constante, en toda la rejilla), una banda por unidad de trabajo, de solo lectura."""
    found = np.empty(grid.shape, dtype=np.float64)
    reader = band_reader(source, grid, rows=BAND_ROWS)
    try:
        for top, band in reader:
            found[top:top + BAND_ROWS] = band
            yield
    finally:
        reader.close()
    found.flags.writeable = False
    return found


def _column_of(project: StoreProject, version: Version) -> tuple[MaterialColumn | None, dict[str, SurfaceSource], dict[str, str]]:
    """La columna de materiales vigente (``None`` si el proyecto no tiene ninguna), las superficies de sus unidades por papel (``base_<u>`` y ``thickness_<u>``), sin leer celdas, y el nombre del dato
    de cada una (las que son un dato; una cota constante no). La columna se valida (``res.materials_invalid``)."""
    with project.read() as conn:
        record = dataset_registry.get(conn, declared.MATERIALS)
        column = None if record is None else read_column(conn, record.locator)
    if column is None:
        return None, {}, {}
    column.validate()
    found: dict[str, SurfaceSource] = {}
    datasets: dict[str, str] = {}
    for unit in column.units:
        for ref, role in ((unit.base, base_role(unit.code)), (unit.thickness, thickness_role(unit.code))):
            if ref is not None:
                found[role] = surface_source(project, ref, version_uid=version.uid)
                if ref.dataset is not None:
                    datasets[role] = ref.dataset
    return column, found, datasets


# --- El arranque, los contornos y el dominio ------------------------------------------------------------------------------------------------


def _same(value: object, front: Front | Period) -> bool:
    text = "" if value is None else str(value).strip().casefold()
    return bool(text) and text in (front.code.casefold(), front.name.strip().casefold())


def _start_xy(layer: FeatureLayer, name: str, front: Front, field: str | None) -> np.ndarray:
    """El arranque de ``front`` en la capa ``name``: un solo punto o una sola línea, ``(k, 2)`` absolutas float64. Con ``field``, las entidades que lo nombran por su código o su nombre; sin él,
    todas. ``res.advance_start_missing`` sin entidad; ``res.advance_start_invalid`` si hay más de una, si no es un punto o una línea o si tiene varias partes."""
    chosen = list(range(len(layer)))
    if field is not None:
        column = _column(layer, field, name)
        chosen = [index for index in chosen if _same(layer.values[column][index], front)]
    key = str(front.start)
    if not chosen:
        if field is not None:  # la capa tiene el campo y ninguna entidad nombra al frente: el valor que debe tener y los que tiene (T68, E-3)
            seen = list(dict.fromkeys(str(value).strip() for value in layer.values[_column(layer, field, name)] if value is not None and str(value).strip()))
            values = (", ".join(f"«{value}»" for value in seen[:MAX_SEEN]) + (" …" if len(seen) > MAX_SEEN else "")) if seen else "—"
            raise ResError("res.advance_start_value", obj=f"Frente «{front.shown}»", field=field, value=front.code, front=front.shown, layer=layer_label(key),
                           name=front.name.strip() or front.code, values=values)
        raise ResError("res.advance_start_missing", obj=f"Frente «{front.shown}»", field="arranque", value=layer_label(key), front=front.shown)
    if len(chosen) > 1:
        raise ResError("res.advance_start_invalid", obj=f"Frente «{front.shown}»", field="arranque", value=f"{len(chosen)} entidades", front=front.shown, layer=name)
    parts = layer.parts[chosen[0]]
    if layer.kind not in (_POINT, _LINE):
        raise ResError("res.advance_start_invalid", obj=f"Frente «{front.shown}»", field="arranque", value=f"de tipo {layer.kind}", front=front.shown, layer=name)
    if len(parts) != 1:
        raise ResError("res.advance_start_invalid", obj=f"Frente «{front.shown}»", field="arranque", value=f"de {len(parts)} partes", front=front.shown, layer=name)
    points = np.ascontiguousarray(np.asarray(parts[0][0], dtype=np.float64)[:, :2])
    if points.shape[0] < 1:
        raise ResError("res.advance_start_invalid", obj=f"Frente «{front.shown}»", field="arranque", value="vacío", front=front.shown, layer=name)
    points.flags.writeable = False
    return points


def _fixed(layer: FeatureLayer, request: AdvanceRequest, plan: Plan, only: Collection[tuple[str, str]] | None = None) -> tuple[FixedAdvance, ...]:
    """Los contornos fijados de ``layer`` (RF-022-14): un :class:`~reserves.plan_model.FixedAdvance` por frente y periodo, en el orden del plan, con todas las partes de sus entidades. Un campo que
    falta, una entidad que no es un polígono o que nombra un frente o un periodo que el plan no tiene: rechazo con la capa, la entidad, el campo y el valor. ``only`` (T32): solo los de esos
    ``(frente, periodo)`` (por su código); lo demás de la capa se lee igual (y se rechaza igual) pero no se devuelve."""
    name = str(request.contours)
    front_column = _column(layer, request.contour_front_field, name)
    period_column = _column(layer, request.contour_period_field, name)
    if layer.kind != _POLYGON:
        raise ResError("res.advance_contour_invalid", obj=f"Capa «{name}»", field="geometría", value=layer.kind, fid=0, layer=name)
    found: dict[tuple[str, str], list[Polygon]] = {}
    for index, fid in enumerate(layer.fids):
        front = next((item for item in plan.fronts if _same(layer.values[front_column][index], item)), None)
        if front is None:
            raise ResError("res.advance_contour_invalid", obj=f"Entidad {fid} de la capa «{name}»", field=request.contour_front_field, value=_shown(layer.values[front_column][index]), fid=fid,
                           layer=name)
        period = next((item for item in plan.periods if _same(layer.values[period_column][index], item)), None)
        if period is None:
            raise ResError("res.advance_contour_invalid", obj=f"Entidad {fid} de la capa «{name}»", field=request.contour_period_field, value=_shown(layer.values[period_column][index]), fid=fid,
                           layer=name)
        if only is not None and (front.code, period.code) not in only:
            continue
        for rings in layer.parts[index]:
            found.setdefault((front.code, period.code), []).append(Polygon(fid, "", tuple(_open(ring) for ring in rings)))
    order = {(front.code, period.code): (position, number) for position, front in enumerate(plan.fronts) for number, period in enumerate(plan.periods)}
    return tuple(FixedAdvance(front, period, tuple(polygons)) for (front, period), polygons in sorted(found.items(), key=lambda item: order[item[0]]))


def _shown(value: object) -> str:
    return _NONE if value is None else str(value)


def _edited_keys(project: StoreProject, version: str, code: str, plan: Plan) -> tuple[FeatureLayer, set[tuple[str, str]]] | None:
    """La capa propuesta (``res_apx_``) del plan ``code`` en la versión ``version`` (uid) y los ``(frente, periodo)`` (códigos de ``plan``) cuyos polígonos ya **no son los que escribió la
    operación**, que los escribió también, idénticos y como líneas, en ``res_pad_`` (no editable: la referencia). Se compara la geometría exacta (los anillos, bit a bit; lo que QGIS no toca no
    cambia al guardar). ``None`` sin esas dos capas vivas en la versión (los avances aún no creados, o descartados)."""
    proposal_name, contour_name = declared.dataset_name(declared.ADVANCE_PROPOSAL, code), declared.dataset_name(declared.ADVANCE_CONTOURS, code)
    with project.read() as conn:
        mine = dataset_registry.get(conn, proposal_name, version_uid=version)
        written = dataset_registry.get(conn, contour_name, version_uid=version)
        if mine is None or written is None or not mine.live or not written.live:
            return None
        proposal = read_features(conn, mine.locator)
        contours = read_features(conn, written.locator)
    front_column, period_column = _column(contours, "front", contour_name), _column(contours, "period", contour_name)
    reference: dict[tuple[str, str], list[np.ndarray]] = {}
    for index in range(len(contours)):
        key = (str(contours.values[front_column][index]), str(contours.values[period_column][index]))
        reference.setdefault(key, []).extend(np.ascontiguousarray(np.asarray(part[0], dtype=np.float64)[:, :2]) for part in contours.parts[index])
    asked = AdvanceRequest(plan=code, partition=_NONE, start=_NONE, contours=proposal_name)
    front_field, period_field = _column(proposal, asked.contour_front_field, proposal_name), _column(proposal, asked.contour_period_field, proposal_name)
    found: dict[tuple[str, str], list[np.ndarray]] = {}
    for index in range(len(proposal)):
        front = next((item for item in plan.fronts if _same(proposal.values[front_field][index], item)), None)
        period = next((item for item in plan.periods if _same(proposal.values[period_field][index], item)), None)
        if front is not None and period is not None:
            found.setdefault((front.code, period.code), []).extend(np.ascontiguousarray(np.asarray(ring, dtype=np.float64)[:, :2]) for rings in proposal.parts[index] for ring in rings)
    edited = {key for key, rings in found.items()
              if len(rings) != len(reference.get(key, ())) or any(not np.array_equal(ring, other) for ring, other in zip(rings, reference.get(key, ()), strict=True))}
    return proposal, edited


def edited_contours(project: StoreProject, version: str, code: str, plan: Plan) -> tuple[FixedAdvance, ...]:
    """Los avances que la persona **corrigió a mano** sobre la capa propuesta (``res_apx_``) del plan ``code`` en la versión ``version`` (uid; spec 022, T32; RF-022-14, P-10): un
    :class:`~reserves.plan_model.FixedAdvance` por cada frente y periodo (``plan``: el plan ya leído) cuyos polígonos ya **no son los que escribió la operación** (:func:`_edited_keys`: se
    compara con ``res_pad_``, la geometría exacta y no el hash de la capa: un campo editado, la ``nota``, no fija nada). Sin esas dos capas vivas en la versión (los avances aún no creados, o
    descartados), ninguno. Una entidad de la capa propuesta que nombra un frente o un periodo que el plan no tiene, o que no es un polígono, se rechaza como en :func:`prepare_advances`
    (``res.advance_contour_invalid``). Solo lee."""
    found = _edited_keys(project, version, code, plan)
    if found is None or not found[1]:
        return ()
    proposal, edited = found
    return _fixed(proposal, AdvanceRequest(plan=code, partition=_NONE, start=_NONE, contours=declared.dataset_name(declared.ADVANCE_PROPOSAL, code)), plan, only=edited)


def _own_proposal_edits(project: StoreProject, version: str, request: AdvanceRequest, plan: Plan) -> set[tuple[str, str]] | None:
    """Los ``(frente, periodo)`` que la persona editó, si la capa de contornos fijados de ``request`` es **la propuesta del propio plan** en la versión (``res_apx_<plan>``; spec 022, T58;
    RF-022-14, H3-3): esa capa trae un polígono para **todos** los avances y solo valen como fijados los editados (:func:`_edited_keys`); los demás los sigue calculando la calibración. ``None``
    si es otra capa (cada polígono es un avance fijado: es lo que la persona eligió) o si la propuesta no tiene su ``res_pad_`` vivo (nada con qué comparar)."""
    if request.contours != declared.dataset_name(declared.ADVANCE_PROPOSAL, request.plan):
        return None
    found = _edited_keys(project, version, request.plan, plan)
    return None if found is None else found[1]


def merge_fixed(base: Sequence[FixedAdvance], by_hand: Sequence[FixedAdvance]) -> tuple[FixedAdvance, ...]:
    """Los avances fijados de ``base`` (la capa de contornos) y los de ``by_hand`` (a mano, T32): uno por frente y periodo, **mandando el de ``by_hand``**; en el orden de ``base`` y, detrás, los demás
    de ``by_hand``. Sin ``by_hand``, ``base`` tal cual (el mismo orden)."""
    if not by_hand:
        return tuple(base)
    wanted = {(item.front, item.period): item for item in by_hand}
    kept = [wanted.pop((item.front, item.period), item) for item in base]
    return (*kept, *wanted.values())


def _starts_inside(points: np.ndarray, polygons: Sequence[Polygon], grid: Grid) -> bool:
    """Si alguna celda del arranque (las que pisa una línea con longitud o la de cada vértice) toca el dominio (``polygons``): lo que hace falta a un frente **por distancia** (el campo se mide desde
    las celdas de arranque que están en el dominio). Se mide en la ventana del dominio (su caja más una celda)."""
    rings = np.concatenate([ring for part in polygons for ring in part.rings])
    c0 = max(math.floor((float(rings[:, 0].min()) - grid.west) / grid.dx) - 1, 0)
    c1 = min(math.floor((float(rings[:, 0].max()) - grid.west) / grid.dx) + 2, grid.ncols)
    r0 = max(math.floor((grid.north - float(rings[:, 1].max())) / grid.dy) - 1, 0)
    r1 = min(math.floor((grid.north - float(rings[:, 1].min())) / grid.dy) + 2, grid.nrows)
    if c1 <= c0 or r1 <= r0:
        return False
    sub = Grid(grid.west + c0 * grid.dx, grid.north - r0 * grid.dy, grid.dx, grid.dy, c1 - c0, r1 - r0)
    edges = domain_edges([Polygon(part.fid, "front", part.rings) for part in polygons], sub)
    found = weights([edges[0].edges], None, sub, slice(0, sub.nrows))
    chosen = (found.domain == 0) & (found.weight > 0.0)
    mask = np.zeros(sub.shape, dtype=bool)
    mask[found.rows[chosen], found.cols[chosen]] = True
    rows = cols = np.zeros(0, dtype=np.int64)
    if points.shape[0] > 1:
        rows, cols = line_cells(points, sub)
    if rows.size == 0:
        cols = np.floor((points[:, 0] - sub.west) / sub.dx).astype(np.int64)
        rows = np.floor((sub.north - points[:, 1]) / sub.dy).astype(np.int64)
        keep = (rows >= 0) & (rows < sub.nrows) & (cols >= 0) & (cols < sub.ncols)
        rows, cols = rows[keep], cols[keep]
    return bool(mask[rows, cols].any())


# --- Los hashes y lo visto ------------------------------------------------------------------------------------------------------------------


def _hashes(plan: Plan, phases: Sequence[PhaseDomain], names: Mapping[str, str], arrays: Mapping[str, np.ndarray], grid: Grid, starts: Mapping[str, np.ndarray],
            contours: Sequence[FixedAdvance], column: MaterialColumn | None, bases: Mapping[str, np.ndarray]) -> dict[str, str]:
    """Los hashes de contenido de todo lo leído (véase el módulo): una sola vez por superficie por nombre de dato."""
    found: dict[str, str] = {"plan": plan_sha256(plan), "phases": partition_sha256(phases), "contours": contours_sha256(contours), "materials": _column_sha256(column)}
    done: dict[str, str] = {}
    for role, array in arrays.items():
        name = names[role]
        if name not in done:
            done[name] = surface_sha256(grid, array)
        found[f"surface:{role}"] = done[name]
    for role, array in bases.items():
        found[f"surface:{role}"] = surface_sha256(grid, array)
    for code, points in starts.items():
        found[f"start:{code}"] = start_sha256(points)
    return found


def _seen(project: StoreProject, version: Version, datasets: Sequence[str], layers: Mapping[str, tuple[FeatureLayer, DatasetRecord]], contour_seen: Mapping[str, str],
          partition_dataset: str, partition_seen: str) -> dict[str, str]:
    """El ``content_sha256`` del registro de cada dato leído (por nombre): lo que tenían al leerlos. ``datasets`` son los de las superficies; ``layers``, las capas de arranque."""
    found: dict[str, str] = {partition_dataset: partition_seen, **contour_seen}
    for _layer, record in layers.values():
        found[record.name] = record.content_sha256
    with project.read() as conn:
        for name in dict.fromkeys(datasets):
            record = _record(conn, name, version)
            if record is not None:
                found[record.name] = record.content_sha256
        materials = dataset_registry.get(conn, declared.MATERIALS)
        if materials is not None:
            found[materials.name] = materials.content_sha256
    return found
