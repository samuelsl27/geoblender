# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparar y calcular por pasos las fases con proyecto, **sin escribir nada** (spec 022, T26; HU-022-1; RF-022-01 a RF-022-05 y RF-022-29; plan 022 §2.1, §5.2.1, §5.2.2, §5.3.2 y §5.4; ADR-0034).

El homólogo, para las fases (``res.phases``), de ``design.pit_store.prepare_pit_units`` y ``design.steps.Calculation`` de la 018: lo que se **lee** y se **rechaza** antes de calcular
(:func:`prepare_phases`, :func:`prepare_phases_units`) y el **cálculo por pasos** (:func:`calculate_steps`) que deja un :class:`PhasesCalculation` (el resumen, los hallazgos y la partición) **en
memoria**. «Crear» —la operación, las capas y las cifras— es de la T27. Todo es de **solo lectura**: ni una operación, ni una fila, ni un parámetro, ni un fichero, ni un temporal (RF-022-29,
RF-011-25): cerrar el generador de pasos a mitad (Esc) no deja nada porque no hay nada que borrar.

**Lo que se lee** (plan 022 §5.2.1; las entradas **nunca** se escriben):

* **La capa de marcas** (modo ``rules``): una capa de entidades del proyecto (polígonos, puntos o líneas) y los campos que elige la persona: el de **nombre** (obligatorio), el de **orden** (la
  prioridad: gana el menor; sin campo, la posición de la entidad en la capa), el de **papel** (texto), el de **«cuenta para la producción»** y el de **«es el resto»** (sin campo: cuenta, y no es el
  resto). **Decisión de T26 sobre las entidades de varias partes** (la T05 dejó que **un polígono de marca es un solo polígono**): una entidad de polígonos de **varias partes se rechaza**
  (``res.phase_mark_multipart``, con su número y cuántas partes tiene: se parte en una entidad por polígono y cada una con su nombre; desdoblarla en marcas del mismo nombre contradiría el rechazo de
  ``res.phase_name_duplicate``, que protege contra dos fases iguales por descuido); un multipunto y una línea de varias partes son **una** marca con todas sus partes. Una capa de **fases dibujadas**
  (modos ``repair`` y ``check``) son polígonos con el mismo campo de nombre y, si lo trae, el de **área** (el valor tal cual está: su desfase lo dice la comprobación); aquí **sí** se admite una fase de
  varias partes (todas son suya).
* **El recinto** (ADR-0028): el **perímetro de actuación ∩ el límite legal** compilados en la versión (``gis_mskg_``; solo lectura, con las máscaras al día: ``core.constraint_masks_*``; solo el
  perímetro o solo el límite, si no hay el otro), o **un polígono que se elija** (una capa de polígonos del proyecto, validada como un ámbito de la 011). Sin ninguno, ``res.phase_enclosure_missing``.
* **Los valores de las reglas** resueltos como una operación que empezara ahora (versión → proyecto → valor por defecto de su definición), cada uno con su **tipo, su unidad y su ámbito**
  (:class:`RuleValue`): sin valor por defecto (D-6; ninguna regla lo tiene) una regla que falta se rechaza con ``res.phase_param_missing`` con su **clave**; **el paso de la malla** (``step_m``,
  ADOPTADO «algoritmo», P-4) sin valor es el de la rejilla del proyecto; el umbral de informe ``res.phases.report_tol_m2`` es el del proyecto (0,01 m², ADOPTADO «sin confirmar»). **No se crea
  ninguna fila de parámetro** (la trampa de §2.1: los parámetros de una entidad nueva se escriben antes de abrir la operación y dentro de su transacción: es cosa de la T27).
* **El CRS**: una capa o un recinto cuyo CRS no es el del proyecto se rechaza con ``res.phase_crs_mismatch`` **nombrándola** (principio 6: nunca un supuesto silencioso).

**Los datos de entrada llevan su hash de contenido** (:attr:`PreparedPhases.sha256`, para la operación de la T27): :func:`marks_sha256` (la geometría y los cinco campos que son datos de la
operación —nombre, orden, papel, «cuenta», «es el resto»—, no otro campo ni el orden de las filas: plan 022 §5.2.1) y :func:`enclosure_sha256` (los anillos).

**Calcular** (:func:`calculate_steps`): un generador de ``Progress`` de ≤ ``budget_s`` por paso que encadena, en el modo ``rules``, ``assign_steps`` → ``vectorize_steps`` → (si ``simplify_m`` tiene valor)
``topology_steps`` y ``simplify_steps`` → ``number_vertices``; en ``repair``, ``repair_steps`` → ``number_vertices`` (**sin simplificar**: reparar conserva la geometría dibujada, A6); en ``check``,
``check_steps`` (RF-022-04: sin partición, sin escribir y sin pedir una versión editable). Su último ``Progress`` lleva el :class:`PhasesCalculation`: el número de fases, el área, el perímetro y los
vértices de cada una **de su geometría**, el área que gana o pierde cada fase al simplificar o reparar, los hallazgos (una astilla, lo no asignado, una marca fuera del recinto) y si se puede
crear (``creatable``). Lo que el cálculo rechaza (``res.phase_vanishes``, un hueco sin vecina ni «resto» al reparar…) sale como ``ResError`` al avanzar.

**Crear** (spec 022, T27; RF-022-01, 07, 25 y 26; plan 022 §2.1, §5.2.2, §5.2.3 y §5.3.2; ADR-0034): :func:`create_phases_steps` (y :func:`create_phases`, de una vez) registra, escribe y completa
en **una** transacción (``reserves.store.ResultWriter.deferred``, la mecánica de ``DesignWriter.commit`` de la 013) lo que :func:`calculate_steps` calculó:

* **el código inmutable** de la partición (:func:`next_phases_code`: ``phs_001``, ``phs_002``… correlativo **por versión**; no se reutiliza: ``res.phase_code_taken``), con el que la persona declara las
  reglas ``res.phases.{c}.…`` antes de calcular;
* **los parámetros antes de abrir la operación y en la misma transacción** (la trampa de §2.1: ``begin_operation`` crea en el proyecto una fila «sin confirmar» de cada clave sin fila de versión, y
  esa fila aparecería en todas las versiones): las seis reglas se escriben como filas **de la versión** las que aún no la tienen (el paso de la malla ADOPTADO «algoritmo»; una regla que viene del
  proyecto, no), también la que no tiene valor (``simplify_m``: una fila vacía, para que ponerle valor después deje obsoleta la partición); la operación las lee todas y se comprueba que son **las que se
  calcularon** (``res.phase_param_changed``) y que la capa de marcas y el recinto siguen siendo los que se leyeron (``res.phase_input_changed``);
* **la operación** ``res.phases`` con sus entradas (la capa de marcas o la dibujada, el recinto o las máscaras de la 012; ``reserves.provenance.phases_inputs``), sus ajustes
  (``phases_settings``: lo que la repite, los hashes de lo leído y los cinco datos de cada fase) y sus parámetros (``phases_params``);
* **las salidas**: ``res_phs_<código>_<vNN>``, ``res_pvx_<código>_<vNN>`` y, si hay hallazgos, ``res_pfn_<código>_<vNN>`` (``reserves.phases_layer``: georreferenciadas, no editables), y **las cifras**
  CALCULADO con ámbito de fase (:func:`phase_figures`: ``res.phase_area_m2``, ``res.phase_perimeter_m``, ``res.phase_vertices``, ``res.phases_area_m2`` del recinto y, con simplificación o reparación,
  ``res.phases_gain_m2``), todas de la geometría.

**Recalcular y reproducir** (spec 022, T28; RF-022-25, RF-008-26, RF-009-11): :func:`recompute_phases` (``reserves.store.recompute_run``: «Recalcular lo obsoleto») vuelve a preparar con las entradas
**vivas** y repite calcular y crear con la operación abierta antes de calcular, sustituyendo a la anterior con **el mismo código** (las mismas capas, sin escribir parámetros); :func:`frozen_phases`
arma la misma preparación desde lo **congelado** (``reserves.reproduce.reproduce_phases``), con el recinto de las máscaras como la geometría compilada que ahora consume la operación (papel ``limits``).

Se rechaza **antes de escribir nada** lo que no es ``creatable`` o es una comprobación (``res.phase_not_creatable``), una versión que ya no se edita y un código ya usado. Cerrar los pasos antes de la
transacción o fallar durante ella no deja **nada** (ni la operación, ni las filas de las reglas, ni las tablas).
"""

from __future__ import annotations

import hashlib
import math
import numbers
import re
import sqlite3
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import numpy as np

from ..core.datasets import registry as dataset_registry
from ..core.datasets.model import DatasetRecord
from ..core.i18n import format_number
from ..core.units import symbol
from ..core.params import PROJECT_SCOPE, VERSION_SCOPE, ParameterStore, definition
from ..core.project.model import Progress
from ..core.provenance.figures import FigureSpec
from ..core.provenance.operations import Executor, OperationHandle, Use, begin_in_transaction, begin_operation
from ..core.provenance.recompute import RecomputeRequest
from ..core.versions import read as versions_read
from ..core.versions import store as versions_store
from ..core.versions.model import Version, VersionError
from ..gis.masks import access as masks_access
from ..gis.masks import provenance as masks_declared
from ..gis.masks.store import read_shapes
from ..gis.polygons import chain, overlay
from ..gis.store import StoreProject, load_features
from ..gis.vector import FeatureLayer
from . import phases_layer
from . import provenance as declared
from .messages import ResError
from .params import REPORT_TOLERANCE, PhaseParam, phase_key
from .phases_check import DrawnPhase, check_steps, repair_steps
from .phases_layer import VertexRecord, phase_records, vertex_records
from .phases_model import MODES, Assignment, Partition, PhaseFinding, PhaseMark, PhaseRules, PhasesJob, PhaseSpec
from .phases_rules import assign_steps
from .phases_topology import Simplified, simplify_steps, topology_steps
from .phases_vector import group_rings, number_vertices, phase_metrics, vectorize_steps
from .polygons import Polygon, validate_scope
from .store import ResultWriter
from .volumes import STEP_BUDGET_S

__all__ = [
    "MODE_CHECK",
    "REQUEST_MODES",
    "TYPED_ORIGIN",
    "CreatedPhases",
    "PhaseLine",
    "PhasesCalculation",
    "PhasesRequest",
    "PreparedPhases",
    "RuleValue",
    "calculate",
    "calculate_steps",
    "create_phases",
    "create_phases_steps",
    "drawn_of",
    "drawn_sha256",
    "enclosure_of_layer",
    "enclosure_sha256",
    "marks_of",
    "marks_sha256",
    "next_phases_code",
    "phase_figures",
    "enclosure_of_shapes",
    "frozen_phases",
    "prepare_phases",
    "prepare_phases_units",
    "recompute_phases",
    "request_of_settings",
]

MODE_CHECK = "check"
"""El modo de comprobar una capa dibujada (RF-022-04): sin partición y sin escribir."""
REQUEST_MODES: tuple[str, ...] = (*MODES, MODE_CHECK)
"""Los modos de una petición: ``rules`` (las marcas), ``repair`` (una capa dibujada, RF-022-05) y ``check`` (RF-022-04)."""
LIMITS = "limits"
"""El origen del recinto cuando son el perímetro y el límite legal compilados de la versión."""
MARKS = "marks"
ENCLOSURE = "enclosure"
"""Las claves de :attr:`PreparedPhases.sha256`."""
_RULES_NEEDED = (PhaseParam.DILATION.value, PhaseParam.EXTENSION.value, PhaseParam.MIN_WIDTH.value, PhaseParam.MIN_AREA.value)
"""Las reglas que las reglas de la malla exigen (``assign_steps``: no hay valor por defecto)."""
_YES = frozenset({"1", "true", "yes", "y", "si", "sí", "s", "x", "verdadero"})
_NO = frozenset({"0", "false", "no", "n", "falso"})
_CHECK_TOTAL = 100
_NONE = "—"


# --- Lo que se pide y lo que se prepara ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PhasesRequest:
    """Lo que elige la persona en el diálogo de «Definir fases…» (plan 022 §5.3.3): el ``code`` inmutable de la partición (el de sus reglas ``res.phases.{c}.…``), la ``layer`` de marcas —o de fases
    dibujadas en los modos ``repair`` y ``check``— con el campo de ``name_field`` y, si se quieren, el de ``order_field``, ``role_field``, ``counts_field`` y ``rest_field`` (las marcas) o el de
    ``area_field`` (la capa dibujada), el ``enclosure_layer`` (una capa de polígonos que hace de recinto; ``None``: el perímetro de actuación ∩ el límite legal de la versión) y el ``mode``."""

    code: str
    layer: str
    name_field: str
    order_field: str | None = None
    role_field: str | None = None
    counts_field: str | None = None
    rest_field: str | None = None
    area_field: str | None = None
    enclosure_layer: str | None = None
    mode: str = "rules"

    def __post_init__(self) -> None:
        for attr in ("code", "layer", "name_field"):
            if not isinstance(getattr(self, attr), str) or not getattr(self, attr).strip():
                raise ValueError(f"«{attr}» de la petición es un texto que no está vacío, no {getattr(self, attr)!r}")
        phase_key(self.code, PhaseParam.STEP)  # el código ha de ser [a-z][a-z0-9_]*
        if self.mode not in REQUEST_MODES:
            raise ValueError(f"el modo de una petición es uno de {', '.join(REQUEST_MODES)}, no {self.mode!r}")


@dataclass(frozen=True, slots=True)
class RuleValue:
    """El valor de un parámetro de las reglas **resuelto con su tipo**: la ``key``, su ``value`` (``None`` si ningún ámbito lo tiene y no hay valor por defecto), su ``unit``, su ``kind``
    (``HIPÓTESIS``, ``ADOPTADO``…) y su ``origin``: ``version``, ``project`` (el ámbito de la fila que lo da), ``default`` (el de su definición, sin fila) o ``algorithm`` (el paso de la malla, que
    es el de la rejilla del proyecto si no tiene valor: P-4); ``unset`` si falta."""

    key: str
    value: float | None
    unit: str
    kind: str
    origin: str


@dataclass(frozen=True, slots=True, eq=False)
class PreparedPhases:
    """Lo que se lee y se comprueba antes de calcular unas fases (:func:`prepare_phases_units`): la ``request``, la ``version`` (``None`` solo al comprobar sin versión), el ``job`` (el trabajo de las
    reglas de la malla: todo lo leído y nada del proyecto; ``None`` en ``repair`` y ``check``), las fases dibujadas (``drawn``; vacías en ``rules``), el ``enclosure`` y de dónde viene
    (``enclosure_source``: el nombre de la capa o :data:`LIMITS`), las ``rules`` (con el paso de la malla), el ``step_m`` y el umbral de informe ``tolerance_m2``, los ``values`` resueltos con su tipo
    (por clave), los hashes de contenido de lo leído (``sha256``: :data:`MARKS` y :data:`ENCLOSURE`; «Crear» los registra en los ajustes de la operación), el ``crs_epsg`` del proyecto y los
    hashes del registro de las capas leídas (``seen``)."""

    request: PhasesRequest
    version: Version | None
    job: PhasesJob | None
    drawn: tuple[DrawnPhase, ...]
    enclosure: tuple[Polygon, ...]
    enclosure_source: str
    rules: PhaseRules
    step_m: float
    tolerance_m2: float
    values: Mapping[str, RuleValue]
    sha256: Mapping[str, str]
    crs_epsg: int
    seen: Mapping[str, str] = MappingProxyType({})
    """El hash de contenido que tenía en el registro del proyecto cada capa que se leyó (nombre del dato → ``content_sha256``): lo que comprueba «Crear» contra lo que anota la operación (``res.phase_input_changed``)."""

    @property
    def mode(self) -> str:
        """El modo de la petición."""
        return self.request.mode

    @property
    def code(self) -> str:
        """El código de la partición."""
        return self.request.code


@dataclass(frozen=True, slots=True)
class PhaseLine:
    """Una línea del resumen: la fase (``name``, ``order``, ``role``, ``counts``, ``rest``), su ``area_m2``, su ``perimeter_m`` **de su geometría**, sus ``parts`` y ``vertices`` y, si se simplificó o
    se reparó, el área que ``gain_m2`` (m²) y ``gain_pct`` (%) gana o pierde (``None`` si no)."""

    name: str
    order: int
    role: str
    counts: bool
    rest: bool
    area_m2: float
    perimeter_m: float
    parts: int
    vertices: int
    gain_m2: float | None = None
    gain_pct: float | None = None


@dataclass(frozen=True, slots=True, eq=False)
class PhasesCalculation:
    """El resultado de «Calcular» (en memoria; nada se escribió): ``prepared`` (lo que se calculó), ``assignment`` (el resultado de las reglas de la malla; ``None`` en ``repair`` y ``check``),
    ``partition`` (la partición con su geometría, sus vértices y su informe; ``None`` si no se puede crear o se comprobó), ``phases`` (el resumen de cada una), ``rows`` (los vértices numerados:
    la tabla de la T27), los ``findings`` (los de las reglas, de la partición o de la comprobación: una astilla, lo no asignado, una marca fuera del recinto, un hueco o un solape),
    ``enclosure_area_m2`` y si ``simplified``."""

    prepared: PreparedPhases
    assignment: Assignment | None
    partition: Partition | None
    phases: tuple[PhaseLine, ...]
    rows: tuple[VertexRecord, ...]
    findings: tuple[PhaseFinding, ...]
    enclosure_area_m2: float
    simplified: bool

    @property
    def creatable(self) -> bool:
        """Si se puede crear la partición (RF-022-01, RF-022-03): hay partición y ningún hallazgo es un error; comprobar nunca crea."""
        return self.partition is not None and not any(finding.blocking for finding in self.findings)

    @property
    def area_m2(self) -> float:
        """La suma de las áreas de las fases (de su geometría)."""
        return math.fsum(line.area_m2 for line in self.phases)

    @property
    def vertices(self) -> int:
        """Los vértices de todas las fases."""
        return sum(line.vertices for line in self.phases)

    def lines(self, language: str = "es") -> tuple[str, ...]:
        """El resumen en ``language``: una línea con el número de fases, el área y la partición, y una por fase con su área (m² y ha), su perímetro, sus vértices y lo que gana o pierde."""
        es = language == "es"
        count = len(self.phases)
        if self.partition is None and self.prepared.mode != MODE_CHECK:
            head = (f"No se puede crear la partición: {len(self.findings)} hallazgos." if es else f"The partition cannot be created: {len(self.findings)} findings.")
            return (head,)
        if self.prepared.mode == MODE_CHECK:
            return ((f"Capa comprobada: {len(self.findings)} hallazgos en {count} fases." if es
                     else f"Layer checked: {len(self.findings)} findings in {count} phases."),)
        head = (f"{count} fases en un recinto de {format_number(self.enclosure_area_m2, 2)} m²: suman {format_number(self.area_m2, 2)} m²." if es
                else f"{count} phases in an enclosure of {format_number(self.enclosure_area_m2, 2)} m²: they add up to {format_number(self.area_m2, 2)} m².")
        found = [head]
        for line in self.phases:
            text = (f"«{line.name}»: {format_number(line.area_m2, 2)} m² ({format_number(line.area_m2 / 10000.0, 4)} ha), perímetro {format_number(line.perimeter_m, 2)} m, "
                    f"{line.vertices} vértices" if es else
                    f"«{line.name}»: {format_number(line.area_m2, 2)} m² ({format_number(line.area_m2 / 10000.0, 4)} ha), perimeter {format_number(line.perimeter_m, 2)} m, "
                    f"{line.vertices} vertices")
            if line.gain_m2 is not None and line.gain_pct is not None:
                text += (f"; {'gana' if line.gain_m2 >= 0 else 'pierde'} {format_number(abs(line.gain_m2), 2)} m² ({format_number(line.gain_pct, 3)} %)" if es else
                         f"; {'gains' if line.gain_m2 >= 0 else 'loses'} {format_number(abs(line.gain_m2), 2)} m² ({format_number(line.gain_pct, 3)} %)")
            found.append(text + ".")
        return tuple(found)

    def warnings(self, language: str = "es") -> tuple[str, ...]:
        """El texto de cada hallazgo en ``language``."""
        return tuple(finding.text(language) for finding in self.findings)


# --- Leer una capa de entidades --------------------------------------------------------------------------------------------------------


def _obj(layer: str) -> str:
    return f"Capa «{layer}»"


def _column(layer: FeatureLayer, wanted: str, role: str, name: str) -> str:
    """La columna de ``layer`` que se llama ``wanted`` (por su campo o su columna); ``res.phase_field_missing`` con la capa y el campo si no la tiene."""
    for column in layer.columns:
        if wanted in (column.field, column.column):
            return column.column
    raise ResError("res.phase_field_missing", obj=_obj(name), field=role, value=wanted, layer=name)


def _shown(value: object) -> str:
    return _NONE if value is None else str(value)


def _invalid(name: str, mark: str, fid: int, field: str, value: object) -> ResError:
    return ResError("res.phase_mark_invalid", obj=f"Entidad {fid} de la capa «{name}»", field=field, value=_shown(value), mark=mark or _NONE, fid=fid, layer=name)


def _names(layer: FeatureLayer, column: str) -> list[str]:
    return ["" if value is None else str(value).strip() for value in layer.values[column]]


def _order(value: object) -> int | None:
    """El orden como entero, o ``None`` si no vale (vacío, texto, un real con decimales o no finito)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, numbers.Real):
        found = float(value)
        return int(found) if math.isfinite(found) and found.is_integer() else None
    if isinstance(value, str):
        try:
            found = float(value.replace(",", "."))
        except ValueError:
            return None
        return int(found) if math.isfinite(found) and found.is_integer() else None
    return None


def _flag(value: object, default: bool) -> bool | None:
    """Un campo lógico: vacío es ``default``; un número, ``≠ 0``; un texto, sí/no (``None`` si no se entiende)."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, numbers.Real):
        return bool(float(value)) if float(value) in (0.0, 1.0) else None
    text = str(value).strip().lower()
    if not text:
        return default
    if text in _YES:
        return True
    if text in _NO:
        return False
    return None


def _open(ring: np.ndarray) -> np.ndarray:
    """El anillo float64 sin repetir al final el primer vértice (un GeoPackage guarda los anillos cerrados)."""
    array = np.ascontiguousarray(np.asarray(ring, dtype=np.float64)[:, :2])
    if len(array) > 1 and bool((array[0] == array[-1]).all()):
        array = array[:-1]
    return array


def _guard(layer: FeatureLayer, name: str) -> None:
    if len(layer) == 0:
        raise ResError("res.phase_layer_empty", obj=_obj(name), field="entidades", value=0, layer=name)


def marks_of(layer: FeatureLayer, request: PhasesRequest, *, name: str) -> tuple[PhaseMark, ...]:
    """Las marcas de ``layer`` (la capa de entidades ``name``) con los campos de ``request``: una por entidad, en el orden de la capa (véase el módulo). Solo lee. ``res.phase_layer_empty`` sin
    entidades, ``res.phase_field_missing`` si falta un campo elegido, ``res.phase_mark_invalid`` con un nombre en blanco, un orden o un valor lógico que no valen y
    ``res.phase_mark_multipart`` con un polígono de varias partes."""
    _guard(layer, name)
    name_column = _column(layer, request.name_field, "name", name)
    order_column = None if request.order_field is None else _column(layer, request.order_field, "order", name)
    role_column = None if request.role_field is None else _column(layer, request.role_field, "role", name)
    counts_column = None if request.counts_field is None else _column(layer, request.counts_field, "counts", name)
    rest_column = None if request.rest_field is None else _column(layer, request.rest_field, "rest", name)
    names = _names(layer, name_column)
    found: list[PhaseMark] = []
    for index, fid in enumerate(layer.fids):
        label = names[index]
        if not label:
            raise _invalid(name, label, fid, request.name_field, layer.values[name_column][index])
        order = index + 1
        if order_column is not None:
            order_value = layer.values[order_column][index]
            parsed = _order(order_value)
            if parsed is None:
                raise _invalid(name, label, fid, request.order_field or "order", order_value)
            order = parsed
        role = "" if role_column is None or layer.values[role_column][index] is None else str(layer.values[role_column][index]).strip()
        flags: list[bool] = []
        for column, field, default in ((counts_column, request.counts_field, True), (rest_column, request.rest_field, False)):
            if column is None:
                flags.append(default)
                continue
            value = layer.values[column][index]
            parsed_flag = _flag(value, default)
            if parsed_flag is None:
                raise _invalid(name, label, fid, field or "flag", value)
            flags.append(parsed_flag)
        found.append(PhaseMark(label, order, role, flags[0], flags[1], layer.kind, _mark_parts(layer, index, label, fid, name)))
    return tuple(found)


def _mark_parts(layer: FeatureLayer, index: int, label: str, fid: int, name: str) -> tuple[np.ndarray, ...]:
    parts = layer.parts[index]
    if layer.kind == "polygon":
        if len(parts) > 1:
            raise ResError("res.phase_mark_multipart", obj=f"Entidad {fid} de la capa «{name}»", field="geometría", value=len(parts), mark=label, fid=fid, layer=name)
        return tuple(_open(ring) for ring in parts[0]) if parts else ()
    return tuple(np.ascontiguousarray(np.asarray(part[0], dtype=np.float64)[:, :2]) for part in parts)


def drawn_of(layer: FeatureLayer, request: PhasesRequest, *, name: str) -> tuple[DrawnPhase, ...]:
    """Las fases dibujadas de ``layer`` (polígonos): una por entidad con su nombre, su orden, su papel, «cuenta» y «es el resto» (los campos que haya, como en :func:`marks_of`), todos sus
    polígonos (una fase de varias partes se admite) y el valor de ``request.area_field``, si se pide. ``res.phase_layer_kind`` si la capa no es de polígonos."""
    _guard(layer, name)
    if layer.kind != "polygon":
        raise ResError("res.phase_layer_kind", obj=_obj(name), field="geometría", value=layer.kind, layer=name)
    area_column = None if request.area_field is None else _column(layer, request.area_field, "area", name)
    for_marks = marks_of_drawn_fields(layer, request, name)
    found: list[DrawnPhase] = []
    for index, spec in enumerate(for_marks):
        area = None
        if area_column is not None:
            value = layer.values[area_column][index]
            if value is not None and not isinstance(value, bool) and isinstance(value, numbers.Real) and math.isfinite(float(value)):
                area = float(value)
        polygons = tuple(tuple(_open(ring) for ring in part) for part in layer.parts[index])
        if not polygons:
            raise _invalid(name, spec.name, layer.fids[index], "geometría", None)
        found.append(DrawnPhase(spec, polygons, area))
    return tuple(found)


def marks_of_drawn_fields(layer: FeatureLayer, request: PhasesRequest, name: str) -> tuple[PhaseSpec, ...]:
    """Lo que dice la persona de cada fase de una capa dibujada: lo mismo que de una marca, sin comprobar el número de partes (una fase dibujada puede tener varias)."""
    single = FeatureLayer(layer.kind, layer.fids, tuple(parts[:1] for parts in layer.parts), layer.columns, layer.values)
    return tuple(mark.spec for mark in marks_of(single, request, name=name))


# --- Los hashes de contenido ------------------------------------------------------------------------------------------------------------


def _feed(digest: Any, spec: PhaseSpec, kind: str) -> None:
    for text in (spec.name, str(spec.order), spec.role, "1" if spec.counts else "0", "1" if spec.rest else "0", kind):
        data = text.encode("utf-8")
        digest.update(len(data).to_bytes(4, "little"))
        digest.update(data)


def _feed_array(digest: Any, array: np.ndarray) -> None:
    data = np.ascontiguousarray(array, dtype=np.float64)
    digest.update(np.int64(data.shape[0]).tobytes())
    digest.update(data.tobytes())


def marks_sha256(marks: Iterable[PhaseMark]) -> str:
    """El hash del contenido de unas marcas (plan 022 §5.2.1): la geometría absoluta float64 de cada una y los cinco campos que son datos de la operación (nombre, orden, papel, «cuenta» y
    «es el resto»); **no** otro campo ni el orden en que están las filas (van por ``(orden, nombre)``)."""
    digest = hashlib.sha256()
    digest.update(b"phases.marks/1")
    for mark in sorted(marks, key=lambda item: (item.order, item.name)):
        _feed(digest, mark.spec, mark.kind)
        digest.update(np.int64(len(mark.parts)).tobytes())
        for part in mark.parts:
            _feed_array(digest, part)
    return digest.hexdigest()


def drawn_sha256(phases: Iterable[DrawnPhase]) -> str:
    """El hash del contenido de unas fases dibujadas: lo de :func:`marks_sha256` con todos los anillos de todos sus polígonos (no el campo de área: es un atributo, no un dato de la operación)."""
    digest = hashlib.sha256()
    digest.update(b"phases.drawn/1")
    for phase in sorted(phases, key=lambda item: (item.spec.order, item.name)):
        _feed(digest, phase.spec, "polygon")
        digest.update(np.int64(len(phase.polygons)).tobytes())
        for rings in phase.polygons:
            digest.update(np.int64(len(rings)).tobytes())
            for ring in rings:
                _feed_array(digest, ring)
    return digest.hexdigest()


def enclosure_sha256(enclosure: Iterable[Polygon]) -> str:
    """El hash del contenido del recinto: los anillos absolutos float64 de cada polígono, en su orden."""
    digest = hashlib.sha256()
    digest.update(b"phases.enclosure/1")
    for part in enclosure:
        digest.update(np.int64(len(part.rings)).tobytes())
        for ring in part.rings:
            _feed_array(digest, ring)
    return digest.hexdigest()


# --- Lo que se lee del proyecto ---------------------------------------------------------------------------------------------------------


def _epsg(value: object) -> str:
    return _NONE if value is None else f"EPSG:{value}"


def _read_layer(project: StoreProject, name: str) -> FeatureLayer:
    """La capa de entidades ``name`` del proyecto, **solo lectura**, con su CRS comprobado contra el del proyecto: ``gis.dataset_unknown`` si no hay tal dato,
    ``res.phase_layer_kind`` si no es una capa de entidades y ``res.phase_crs_mismatch`` **nombrándola** si su CRS (el de su dato o el de su tabla) no es el del proyecto."""
    found = load_features(project, name)
    if not isinstance(found, FeatureLayer):
        raise ResError("res.phase_layer_kind", obj=_obj(name), field="geometría", value="tabla", layer=name)
    expected = int(project.record.crs_epsg)
    with project.read() as conn:
        record: DatasetRecord | None = dataset_registry.get(conn, name)
        row = None if record is None else conn.execute("SELECT srs_id FROM gpkg_geometry_columns WHERE table_name = ?", (record.locator,)).fetchone()
    declared = [None if record is None else record.crs_epsg, None if row is None else row[0]]
    for epsg in declared:
        if epsg is not None and int(epsg) != expected:
            raise ResError("res.phase_crs_mismatch", obj=_obj(name), field="CRS", value=_epsg(epsg), layer=name, project=_epsg(expected))
    return found


def enclosure_of_layer(layer: FeatureLayer, *, name: str) -> tuple[Polygon, ...]:
    """El recinto de una capa de polígonos (uno por entidad y parte, con sus huecos; anillos abiertos, absolutos float64), validado como un ámbito de la 011 (``res.scope_invalid``: un polígono
    que se corta, sin área o solapado con otro). ``res.phase_layer_kind`` si no es de polígonos y ``res.phase_layer_empty`` si no tiene ninguno."""
    _guard(layer, name)
    if layer.kind != "polygon":
        raise ResError("res.phase_layer_kind", obj=_obj(name), field="geometría", value=layer.kind, layer=name)
    found = tuple(Polygon(int(fid), "", tuple(_open(ring) for ring in part)) for fid, parts in zip(layer.fids, layer.parts, strict=True) for part in parts)
    validate_scope(found, layer=name)
    return found


def _shapes_record(project: StoreProject, version: Version) -> DatasetRecord | None:
    """El dato de los polígonos compilados de las restricciones de ``version`` (``gis_mskg_``), o ``None`` si no lo hay."""
    with project.read() as conn:
        return dataset_registry.get(conn, masks_declared.dataset_name(masks_declared.SHAPES), version_uid=version.uid)


def _limits_enclosure(project: StoreProject, version: Version) -> tuple[Polygon, ...]:
    """El perímetro de actuación ∩ el límite legal compilados en ``version`` (ADR-0028): las máscaras al día (``core.constraint_masks_*`` si no lo están: solo lee) y sus polígonos de
    ``gis_mskg_``; con solo uno de los dos, ese. ``res.phase_enclosure_missing`` si no hay ninguno o si no se tocan."""
    masks_access.require_current(project, version.uid)
    record = _shapes_record(project, version)
    with project.read() as conn:
        shapes = {} if record is None else read_shapes(conn, record.locator)
    return enclosure_of_shapes(shapes, obj=f"Versión «{version.code}»", value=version.code)


def enclosure_of_shapes(shapes: Mapping[str, Any], *, obj: str, value: str) -> tuple[Polygon, ...]:
    """El recinto de los polígonos compilados ``shapes`` de las restricciones (``gis.masks.store.read_shapes``: código → tipo y partes): el perímetro de actuación ∩ el límite legal, o el que haya
    de los dos. Lo mismo lo leen la preparación (del proyecto) y la reproducción (de lo congelado: T28). ``res.phase_enclosure_missing`` (con ``obj`` y ``value``) si no hay ninguno o si no se tocan."""
    found: dict[str, list[tuple[np.ndarray, ...]]] = {"action_perimeter": [], "legal_limit": []}
    for ctype, parts in shapes.values():
        if str(ctype.value) in found:
            found[str(ctype.value)].extend(tuple(np.ascontiguousarray(ring[:, :2]) for ring in part) for part in parts)
    sets = [parts for parts in found.values() if parts]
    if not sets:
        raise ResError("res.phase_enclosure_missing", obj=obj, field="recinto", value=value)
    if len(sets) == 1 and len(sets[0]) == 1:
        return (Polygon(1, "", tuple(_open(ring) for ring in sets[0][0])),)
    everything = [ring for parts in sets for part in parts for ring in part]
    low = np.min([ring.min(axis=0) for ring in everything], axis=0)
    origin = np.floor(low)  # un origen entero: pasar a locales y volver no cambia un bit
    region = overlay(sets[0], sets[1], "intersection", origin=origin) if len(sets) == 2 else overlay(sets[0], [], "union", origin=origin)
    polygons = group_rings(chain(region.edges_local))
    if not polygons:
        raise ResError("res.phase_enclosure_missing", obj=obj, field="recinto", value=value)
    return tuple(Polygon(number, "", tuple(np.ascontiguousarray(ring + origin) for ring in rings)) for number, rings in enumerate(polygons, start=1))


def _resolve(project: StoreProject, version: Version | None, keys: Sequence[str], *, conn: sqlite3.Connection | None = None) -> dict[str, RuleValue]:
    """Los valores de ``keys`` como los resolvería una operación que empezara ahora (versión → proyecto → el de su definición), cada uno con su tipo, su unidad y su ámbito. **No crea ninguna fila.**
    Con ``conn``, en esa conexión (la transacción de «Crear»); sin ella, en una lectura."""
    scopes = (VERSION_SCOPE, PROJECT_SCOPE) if version is not None else (PROJECT_SCOPE,)
    if conn is not None:
        found = ParameterStore(project).resolve_many(conn, keys, scopes, version=None if version is None else version.uid)
    else:
        with project.read() as reading:
            found = ParameterStore(project).resolve_many(reading, keys, scopes, version=None if version is None else version.uid)
    values: dict[str, RuleValue] = {}
    for key in keys:
        resolved = found.get(key)
        declared = definition(key)
        if declared is None:
            raise ValueError(f"«{key}» no es un parámetro registrado (reserves.params)")
        if resolved is not None and resolved.value is not None:
            values[key] = RuleValue(key, float(resolved.value), resolved.unit, str(resolved.kind), str(resolved.scope))
        elif declared.default is not None:
            values[key] = RuleValue(key, float(declared.default), declared.unit, str(declared.kind), "default")
        else:
            values[key] = RuleValue(key, None, declared.unit, str(declared.kind), "unset")
    return values


def _version_of(project: StoreProject, version: str | None, mode: str) -> Version | None:
    """La versión de la petición: editable para crear (``rules`` y ``repair``: ``core.version_required`` sin ella, ``core.version_unknown`` si no existe, ``core.version_not_editable`` si
    está superada o descartada, RF-009-21); al comprobar, la que haya (o ninguna)."""
    with project.read() as conn:
        if mode == MODE_CHECK:
            if version is None or not str(version).strip():
                return None
            found = versions_read.version(conn, str(version))
            if found is None:
                raise VersionError("core.version_unknown", field="versión", value=version, version=version)
            return found
        if version is None or not str(version).strip():
            raise VersionError("core.version_required", field="versión activa", value=version, op_type="res.phases")
        return versions_store.require_editable(conn, str(version))


# --- Preparar -----------------------------------------------------------------------------------------------------------------------------


def _registered(project: StoreProject, request: PhasesRequest) -> Mapping[str, str]:
    """El ``content_sha256`` del registro de cada capa que lee ``request`` (la de marcas o dibujada y, si se eligió, la del recinto): lo que tenían al leerlas."""
    names = [request.layer] + ([] if request.enclosure_layer is None else [request.enclosure_layer])
    found: dict[str, str] = {}
    with project.read() as conn:
        for name in names:
            record = dataset_registry.get(conn, name)
            if record is not None:
                found[name] = record.content_sha256
    return MappingProxyType(found)


TYPED_ORIGIN = "dialog"
"""El ``origin`` de una regla que viene **del diálogo** (spec 022, T40): se escribió al pedir las fases y no está aún en el proyecto; «Crear» la escribe como fila de la versión."""


def _apply_typed(values: dict[str, RuleValue], code: str, typed: Mapping[str, float]) -> None:
    """Pone en ``values`` las reglas que se escribieron en el diálogo (``typed``: el valor de cada una por su último segmento, ``dilation_m``…), cada una con el tipo y la unidad de su parámetro y el
    origen :data:`TYPED_ORIGIN`. Una regla que **ya tiene valor** (en la versión o en el proyecto) solo admite el mismo: otro valor es ``ResError`` ``res.phase_rule_in_version`` o
    ``res.phase_rule_in_project`` con la regla, lo guardado, lo escrito y la salida (cambiarla en Parámetros o dejar el campo vacío), que la interfaz muestra en el idioma de Geoblender. Una regla que no es de las seis, ``ValueError``."""
    for name, number in typed.items():
        key = phase_key(code, PhaseParam(name))
        stored = values[key]
        wanted = float(number)
        if stored.value is not None and stored.origin in (VERSION_SCOPE, PROJECT_SCOPE):
            if stored.value != wanted:
                code_in = "res.phase_rule_in_version" if stored.origin == VERSION_SCOPE else "res.phase_rule_in_project"
                raise ResError(code_in, obj=f"Partición de fases «{code}»", field=name, value=key, stored=float(stored.value), wanted=wanted, unit=symbol(stored.unit))
            continue
        values[key] = RuleValue(key, wanted, stored.unit, stored.kind, TYPED_ORIGIN)


def prepare_phases_units(project: StoreProject, request: PhasesRequest, *, version: str | None, typed: Mapping[str, float] | None = None,
                          require_rules: bool = True) -> Iterator[None]:
    """Las unidades (cada ``yield``, una; para componerlas con ``pace``) que preparan ``request`` en ``version`` (véase el módulo); el valor que devuelve (``StopIteration.value``) es la
    :class:`PreparedPhases`. **Nada se escribe.** Los rechazos salen al avanzar, antes de calcular y en este orden: la versión, el recinto, la capa (su CRS, sus campos y sus marcas), los valores
    de las reglas y el trabajo (nombres repetidos, más de un «resto»). ``typed`` son las reglas que se escribieron en el diálogo (T40): valen **en memoria** donde el proyecto no tiene valor (con su
    tipo y el origen :data:`TYPED_ORIGIN`) y «Crear» las escribe con la partición; sin ellas, las reglas son las del proyecto, como antes. Con ``require_rules`` falso (solo la **vista previa** de
    las marcas, UI-12) una regla sin valor no se rechaza al preparar; calcular con eso sí (:func:`calculate_steps`)."""
    found = _version_of(project, version, request.mode)
    yield
    if request.enclosure_layer is not None:
        enclosure = enclosure_of_layer(_read_layer(project, request.enclosure_layer), name=request.enclosure_layer)
        source = request.enclosure_layer
    else:
        if found is None:
            raise VersionError("core.version_required", field="versión activa", value=version, op_type="res.phases")
        enclosure = _limits_enclosure(project, found)
        source = LIMITS
    yield
    layer = _read_layer(project, request.layer)
    marks: tuple[PhaseMark, ...] = ()
    drawn: tuple[DrawnPhase, ...] = ()
    if request.mode == "rules":
        marks = marks_of(layer, request, name=request.layer)
        digest = marks_sha256(marks)
    else:
        drawn = drawn_of(layer, request, name=request.layer)
        digest = drawn_sha256(drawn)
    yield
    keys = [phase_key(request.code, param) for param in PhaseParam] + [REPORT_TOLERANCE]
    values = _resolve(project, found, keys)
    if typed:
        _apply_typed(values, request.code, typed)
    grid_step = float(project.record.grid_step_m)
    step_key = phase_key(request.code, PhaseParam.STEP)
    if values[step_key].value is None:
        declared = definition(step_key)
        values[step_key] = RuleValue(step_key, grid_step, "m", "ADOPTADO" if declared is None else str(declared.kind), "algorithm")
    step = float(values[step_key].value)  # type: ignore[arg-type]
    rules = PhaseRules(**{param.value: values[phase_key(request.code, param)].value for param in PhaseParam})
    if request.mode == "rules" and require_rules:
        rules.require(request.code, *_RULES_NEEDED)
    tolerance = float(values[REPORT_TOLERANCE].value)  # type: ignore[arg-type]
    job = None
    if request.mode == "rules":
        job = PhasesJob(request.code, request.layer, enclosure, marks, rules, step)
    yield
    return PreparedPhases(request, found, job, drawn, enclosure, source, rules, step, tolerance, MappingProxyType(values),
                          MappingProxyType({MARKS: digest, ENCLOSURE: enclosure_sha256(enclosure)}), int(project.record.crs_epsg),
                          _registered(project, request))  # type: ignore[return-value]


def prepare_phases(project: StoreProject, request: PhasesRequest, *, version: str | None, typed: Mapping[str, float] | None = None,
                   require_rules: bool = True) -> PreparedPhases:
    """La preparación entera de :func:`prepare_phases_units` de una vez (sin ceder el hilo): la :class:`PreparedPhases`, con los mismos rechazos y sin escribir nada."""
    work = prepare_phases_units(project, request, version=version, typed=typed, require_rules=require_rules)
    while True:
        try:
            next(work)
        except StopIteration as stop:
            result: PreparedPhases = stop.value
            return result


# --- Calcular ----------------------------------------------------------------------------------------------------------------------------


def _last(steps: Iterator[Progress], stage: tuple[int, int], phase: str, sink: dict[str, Any]) -> Iterator[Progress]:
    """Los pasos de ``steps`` reescritos en la escala global de la etapa ``(desde, ancho)`` de 100; el ``result`` del último queda en ``sink['result']``."""
    start, width = stage
    last: Progress | None = None
    try:
        for last in steps:
            done = start + int(width * min(last.done, max(last.total, 1)) / max(last.total, 1))
            done = max(min(done, start + width - 1) if last.result is None else start + width - 1, sink.get("top", 0))
            sink["top"] = done
            yield Progress(phase, done, _CHECK_TOTAL, last.message)
    finally:
        close = getattr(steps, "close", None)
        if close is not None:
            close()
    if last is None:  # inalcanzable: cada etapa da al menos un paso
        raise RuntimeError("una etapa del cálculo no dio ningún paso")
    sink["result"] = last.result


def calculate_steps(prepared: PreparedPhases, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos del cálculo de ``prepared`` (véase el módulo), de ``budget_s`` como mucho cada uno; el último ``Progress`` (hecho = total) lleva el :class:`PhasesCalculation`. **Sin escribir
    nada** y sin temporales: cerrar el generador a mitad (Esc) no deja rastro en el proyecto. Al llamar, sin calcular nada, se rechaza lo que las reglas no admiten (``res.phase_param_missing``)."""
    if not isinstance(prepared, PreparedPhases):
        raise TypeError(f"lo preparado es un PreparedPhases, no {prepared!r}")
    if prepared.job is not None:
        prepared.rules.require(prepared.code, *_RULES_NEEDED)
    return _run(prepared, budget_s)


def calculate(prepared: PreparedPhases) -> PhasesCalculation:
    """:func:`calculate_steps` de una vez: el :class:`PhasesCalculation`."""
    last: Progress | None = None
    for last in calculate_steps(prepared):
        pass
    if last is None or not isinstance(last.result, PhasesCalculation):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("el cálculo no dio un resultado")
    return last.result


def _enclosure_area(enclosure: Sequence[Polygon]) -> float:
    return math.fsum(phase_metrics([part.rings])[0] for part in enclosure)


def _run(prepared: PreparedPhases, budget_s: float) -> Iterator[Progress]:
    mode = prepared.mode
    sink: dict[str, Any] = {}
    assignment: Assignment | None = None
    partition: Partition | None = None
    simplified = False
    findings: list[PhaseFinding] = []
    if mode == MODE_CHECK:
        yield from _last(check_steps(prepared.drawn, prepared.enclosure, area_field=prepared.request.area_field, tol_m2=prepared.tolerance_m2, rules=prepared.rules, budget_s=budget_s),
                         (0, 99), "phases_check", sink)
        findings.extend(sink["result"])
    elif mode == "repair":
        yield from _last(repair_steps(prepared.drawn, prepared.enclosure, prepared.rules, code=prepared.code, budget_s=budget_s), (0, 80), "phases_repair", sink)
        partition = sink["result"]
    else:
        job = prepared.job
        assert job is not None
        yield from _last(assign_steps(job, budget_s=budget_s), (0, 40), "phases_assign", sink)
        assignment = sink["result"]
        assert isinstance(assignment, Assignment)
        findings.extend(assignment.findings)
        if assignment.creatable:
            yield from _last(vectorize_steps(assignment, prepared.enclosure, rules=prepared.rules, budget_s=budget_s), (40, 30), "phases_vector", sink)
            partition = sink["result"]
            if prepared.rules.simplify_m is not None:
                yield from _last(topology_steps(partition, prepared.enclosure, budget_s=budget_s), (70, 5), "phases_topology", sink)
                yield from _last(simplify_steps(sink["result"], float(prepared.rules.simplify_m), budget_s=budget_s), (75, 15), "phases_simplify", sink)
                result = sink["result"]
                assert isinstance(result, Simplified)
                partition = result.partition
                simplified = True
    phases: tuple[PhaseLine, ...] = ()
    rows: tuple[VertexRecord, ...] = ()
    if partition is not None:
        yield Progress("phases_vertices", 95, _CHECK_TOTAL, "Numerando los vértices de las fases…")
        partition = number_vertices(partition)
        findings.extend(partition.findings)
        gains = {gain.phase: gain for gain in partition.gains}
        reported = simplified or mode == "repair"
        phases = tuple(PhaseLine(record.phase, record.order, record.role, spec.counts, spec.rest, record.area_m2, record.perimeter_m, record.parts, record.vertices,
                                 gains[record.phase].gain_m2 if reported and record.phase in gains else None,
                                 gains[record.phase].gain_pct if reported and record.phase in gains else None)
                       for record, spec in ((record, next(phase.spec for phase in partition.phases if phase.name == record.phase)) for record in phase_records(partition)))
        rows = vertex_records(partition)
    calculation = PhasesCalculation(prepared, assignment, partition, phases, rows, tuple(findings), _enclosure_area(prepared.enclosure), simplified)
    yield Progress("phases_done", _CHECK_TOTAL, _CHECK_TOTAL, "Fases calculadas", result=calculation)


# --- Crear --------------------------------------------------------------------------------------------------------------------------------

CREATE_STEPS = 6
"""Los pasos de :func:`create_phases_steps` **antes** de la transacción (preparar las tres capas y registrar): cerrar el generador en cualquiera de ellos no deja nada; el que sigue es la transacción."""
CODE_PREFIX = "phs_"
"""El comienzo del código correlativo de una partición (``phs_001``)."""
_CODE = re.compile(rf"res\.phases\.({CODE_PREFIX}\d+)\.[a-z0-9_]+")


@dataclass(frozen=True, slots=True, eq=False)
class CreatedPhases:
    """Lo que dejó :func:`create_phases`: el ``code`` inmutable de la partición, su ``name``, el uid de su operación (``operation_uid``), sus salidas registradas (``records``: las capas de fases, de
    vértices y, si hay hallazgos, de hallazgos, en ese orden), las cifras que registró (``figures``) y el ``calculation`` de donde sale."""

    code: str
    name: str
    operation_uid: str
    records: tuple[DatasetRecord, ...]
    figures: tuple[FigureSpec, ...]
    calculation: PhasesCalculation


def next_phases_code(project: StoreProject, version: str) -> str:
    """El código que toca a la próxima partición de ``version`` (código o uid): ``phs_001``, ``phs_002``… correlativo **por versión** (cada una cuenta aparte, como los de las entidades de diseño), sobre
    los códigos que ya tienen alguna regla ``res.phases.{c}.…`` propia de esa versión (una partición creada o con sus reglas ya declaradas). El código no cambia nunca ni se reutiliza. Solo lee.
    ``VersionError`` ``core.version_unknown`` si la versión no existe."""
    with project.read() as conn:
        found = versions_read.version(conn, str(version))
        if found is None:
            raise VersionError("core.version_unknown", field="versión", value=version, version=version)
        rows = conn.execute("SELECT key FROM gb_parameter WHERE scope = ? AND scope_uid = ? AND key LIKE 'res.phases.%'", (VERSION_SCOPE, found.uid)).fetchall()
    used = [int(match.group(1)[len(CODE_PREFIX):]) for (key,) in rows if (match := _CODE.fullmatch(str(key))) is not None]
    return f"{CODE_PREFIX}{max(used, default=0) + 1:03d}"


def phase_figures(calculation: PhasesCalculation) -> tuple[FigureSpec, ...]:
    """Las cifras de ``calculation`` (RF-022-07, RF-022-25; CALCULADO con ámbito de fase, todas de la geometría): por fase y en su orden, su área (``res.phase_area_m2``), su perímetro
    (``res.phase_perimeter_m``) y sus vértices (``res.phase_vertices``); el área del recinto repartido en fases (``res.phases_area_m2``, de toda la operación) y, de las fases que lo informan
    (simplificación o reparación), lo que ganan o pierden (``res.phases_gain_m2``). **El ámbito de todas lleva el código de la partición** (``{"partition": código}``, como ``cubication`` en la 011: una
    cifra vigente es la última de su clave y su ámbito en la versión, y con dos particiones de una versión el ámbito de una fase solo, o ninguno, las pisaría al congelar; hallazgo de la T28)."""
    code = calculation.prepared.code
    found: list[FigureSpec] = []
    for line in calculation.phases:
        scope = {"phase": line.name, "partition": code}
        found += [FigureSpec("res.phase_area_m2", line.area_m2, "m2", scope=scope), FigureSpec("res.phase_perimeter_m", line.perimeter_m, "m", scope=scope),
                  FigureSpec("res.phase_vertices", float(line.vertices), "-", scope=scope)]
    found.append(FigureSpec("res.phases_area_m2", calculation.enclosure_area_m2, "m2", scope={"partition": code}))
    found += [FigureSpec("res.phases_gain_m2", line.gain_m2, "m2", scope={"phase": line.name, "partition": code}) for line in calculation.phases if line.gain_m2 is not None]
    return tuple(found)


def create_phases_steps(project: StoreProject, calculation: PhasesCalculation, *, name: str | None = None, decided_by: str | None = None) -> Iterator[Progress]:
    """Los pasos de crear ``calculation`` (véase el módulo) en su versión: :data:`CREATE_STEPS` pasos que preparan las capas y las cifras **sin escribir nada** y un último ``Progress`` (hecho = total)
    con el :class:`CreatedPhases`, que llega cuando la transacción —que abre la operación, escribe las reglas, las tablas y las cifras y la completa— se confirmó. ``name`` es el nombre de la
    partición (sin él, su código); ``decided_by``, quien decide los valores de las reglas que se escriben (sin él, quien tiene abierto el proyecto).

    Al llamar, **antes de escribir nada** y sin avanzar: ``res.phase_not_creatable`` si no se puede crear o es una comprobación, ``core.version_not_editable`` si la versión ya no se edita
    (RF-009-21) y ``res.phase_code_taken`` si su código ya tiene una partición viva en la versión. Al avanzar: ``res.phase_input_changed`` y ``res.phase_param_changed`` si lo leído o una regla no
    es lo calculado, ``core.constraint_masks_*`` si las máscaras del recinto ya no están al día. Cerrar el generador antes de la transacción, o fallar durante ella, no deja **nada**."""
    if not isinstance(calculation, PhasesCalculation):
        raise TypeError(f"lo que se crea es un PhasesCalculation, no {calculation!r}")
    prepared = calculation.prepared
    code = prepared.code
    title = (code if name is None else str(name)).strip()
    if not title:
        raise ValueError("el nombre de una partición no puede quedar en blanco")
    version = prepared.version
    blocking = sum(1 for finding in calculation.findings if finding.blocking)
    if version is None or prepared.mode == MODE_CHECK or calculation.partition is None or not calculation.creatable:
        raise ResError("res.phase_not_creatable", obj=f"Partición «{title}»", field="hallazgos", value=blocking if blocking else len(calculation.findings), partition=title)
    with project.read() as conn:
        versions_store.require_editable(conn, version.uid)
        taken = dataset_registry.get(conn, declared.dataset_name(declared.PHASE_LAYER, code), version_uid=version.uid)
    if taken is not None and taken.live:
        raise ResError("res.phase_code_taken", obj=f"Partición «{code}»", field="código", value=code, version=version.code, next=next_phases_code(project, version.code))
    return _create_steps(project, calculation, title, decided_by)


def create_phases(project: StoreProject, calculation: PhasesCalculation, *, name: str | None = None, decided_by: str | None = None) -> CreatedPhases:
    """:func:`create_phases_steps` de una vez: lo que creó."""
    last: Progress | None = None
    for last in create_phases_steps(project, calculation, name=name, decided_by=decided_by):
        pass
    if last is None or not isinstance(last.result, CreatedPhases):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("crear las fases no dio un resultado")
    return last.result


def _create_steps(project: StoreProject, calculation: PhasesCalculation, title: str, decided_by: str | None) -> Iterator[Progress]:
    prepared = calculation.prepared
    request = prepared.request
    code = prepared.code
    version = prepared.version
    partition = calculation.partition
    assert version is not None and partition is not None
    total = CREATE_STEPS
    label = f"«{title}» {version.code}"
    srs = prepared.crs_epsg
    yield Progress("phases_create", 0, total, f"Preparando las capas de las fases «{title}»…")
    with ResultWriter.deferred(project, declared.PHASES, version_uid=version.uid) as out:
        yield from _stage_layers(out, calculation, label=label, srs=srs, scale=lambda step: step)
        uses = _enclosure_uses(project, prepared, version)
        figures = phase_figures(calculation)
        yield Progress("phases_create", 4, total, "Comprobando lo leído antes de registrar…")
        settings = declared.phases_settings(
            code=code, name=title, mode=prepared.mode, layer=request.layer, enclosure=prepared.enclosure_source, step_m=prepared.step_m, sha256=dict(prepared.sha256),
            fields=_fields_of(request), phases=[{"name": line.name, "order": line.order, "role": line.role, "counts": line.counts, "rest": line.rest} for line in calculation.phases])
        inputs = declared.phases_inputs(request.layer, prepared.mode, enclosure_layer=request.enclosure_layer, masks=uses)
        keys = declared.phases_params(code)

        def before_begin(conn: sqlite3.Connection) -> None:
            _write_rules(project, prepared, keys, title, decided_by, conn)

        def start(conn: sqlite3.Connection) -> Any:
            handle = begin_in_transaction(conn, project, declared.PHASES, settings=settings, inputs=inputs, params=keys, executor="blender", version=version.uid)
            for item in handle.inputs:
                if item.name in prepared.seen and item.content_sha256 != prepared.seen[item.name]:
                    raise ResError("res.phase_input_changed", obj=f"Capa «{item.name}»", field="contenido", value=item.name)
            return handle

        yield Progress("phases_create", 5, total, f"Registrando las fases «{title}»…")
        message = (f"Fases «{title}» ({code}) de la versión {version.code}: {len(calculation.phases)} fases, {format_number(calculation.area_m2, 2)} m², "
                   f"{calculation.vertices} vértices")
        records = out.commit(figures=figures, message=message, start=start, before_begin=before_begin)
        operation_uid = out.handle.uid if out.handle is not None else ""
    yield Progress("phases_done", total, total, f"Fases «{title}» creadas", result=CreatedPhases(code, title, operation_uid, records, figures, calculation))


def _fields_of(request: PhasesRequest) -> dict[str, str | None]:
    """Los campos que eligió la persona, como los anotan los ajustes de la operación."""
    return {"name_field": request.name_field, "order_field": request.order_field, "role_field": request.role_field, "counts_field": request.counts_field, "rest_field": request.rest_field,
            "area_field": request.area_field}


def _stage_layers(out: ResultWriter, calculation: PhasesCalculation, *, label: str, srs: int, scale: Callable[[int], int]) -> Iterator[Progress]:
    """Prepara en ``out`` las capas de ``calculation`` (fases, vértices y, si hay hallazgos, hallazgos) **sin escribir nada**: lo mismo al crear (T27) y al recalcular (T28), que solo cambian la
    escala del avance (``scale``: el paso de preparar las capas, de 0 a :data:`CREATE_STEPS`, → el ``done`` que se da)."""
    partition = calculation.partition
    assert partition is not None
    code = calculation.prepared.code
    total = scale(CREATE_STEPS)
    reported = calculation.simplified or calculation.prepared.mode == "repair"
    phase_rows = phases_layer.phase_layer_rows(partition, gains=reported)
    out.layer(declared.PHASE_LAYER, code, lambda conn, table: phases_layer.write_phase_layer(conn, table, phase_rows, srs_id=srs, label=label))
    yield Progress("phases_create", scale(1), total, "Preparando la capa de las fases…")
    out.layer(declared.PHASE_VERTICES, code, lambda conn, table: phases_layer.write_vertex_layer(conn, table, calculation.rows, srs_id=srs, label=label))
    yield Progress("phases_create", scale(2), total, "Preparando la capa de los vértices…")
    if calculation.findings:
        finding_rows = phases_layer.finding_layer_rows(calculation.findings)
        out.layer(declared.PHASE_FINDINGS, code, lambda conn, table: phases_layer.write_finding_layer(conn, table, finding_rows, srs_id=srs, label=label))
    yield Progress("phases_create", scale(3), total, "Preparando la capa de los hallazgos…")


def _enclosure_uses(project: StoreProject, prepared: PreparedPhases, version: Version) -> tuple[Any, ...]:
    """Lo que consume el recinto cuando no es una capa elegida: las máscaras compiladas de la versión (``MaskError`` si ya no están al día), el dato de sus polígonos compilados (papel
    ``limits``: la geometría del recinto que **reproducir** necesita, T28) y, de paso, que su recinto sigue siendo el que se leyó (``res.phase_input_changed``). Con una capa elegida, nada: su
    contenido lo comprueba la operación al abrirse (``PreparedPhases.seen``)."""
    if prepared.enclosure_source != LIMITS:
        return ()
    source = masks_access.open_masks(project, version.uid)
    if enclosure_sha256(_limits_enclosure(project, version)) != prepared.sha256[ENCLOSURE]:
        raise ResError("res.phase_input_changed", obj=f"Versión «{version.code}»", field="recinto", value="perímetro de actuación ∩ límite legal")
    shapes = _shapes_record(project, version)
    assert shapes is not None  # inalcanzable: el recinto salió de sus polígonos
    return (*source.uses(), Use(shapes.uid, declared.PHASES_LIMITS_ROLE))


def _write_rules(project: StoreProject, prepared: PreparedPhases, keys: Sequence[str], title: str, decided_by: str | None, conn: sqlite3.Connection) -> None:
    """Lo que va **antes de abrir la operación**, en su transacción (la trampa de §2.1): las reglas que aún no son filas de la versión, como filas de la versión (el paso de la malla, ADOPTADO
    «algoritmo»; una regla sin valor, una fila vacía), y la comprobación de que lo que la operación va a leer es lo que se calculó (``res.phase_param_changed``). Una regla que viene del proyecto o que
    ya es de la versión se deja como está."""
    version = prepared.version
    assert version is not None
    parameters = ParameterStore(project)
    who = decided_by or project.session.user_host
    reason = f"Reglas de la partición «{title}» ({prepared.code}) al crearla"
    for key in keys:
        if parameters.get(key, version=version.uid, conn=conn) is not None:
            continue
        rule = prepared.values[key]
        if rule.origin == "project":
            continue
        if rule.origin == "algorithm":
            source, source_kind = "Paso de la rejilla del proyecto (algoritmo de las fases)", "algorithm"
        elif rule.origin == TYPED_ORIGIN:
            source, source_kind = f"Valor escrito al definir la partición «{title}» ({prepared.code})", "person"
        else:
            declared_def = definition(key)
            source, source_kind = f"Sin valor al crear la partición «{title}»", "person" if declared_def is None else str(declared_def.source_kind)
        parameters.create(conn, key, rule.value, kind=rule.kind, source=source, source_kind=source_kind, decided_by=who, reason=reason, version=version.uid)
    now = _resolve(project, version, keys, conn=conn)
    for key in keys:
        if now[key].value != prepared.values[key].value:
            raise ResError("res.phase_param_changed", obj=f"Regla «{key}»", field="valor", value=key, was=prepared.values[key].value, now=now[key].value)


# --- Repetir: recalcular y reproducir (spec 022, T28; RF-022-25; RF-008-26; RF-009-11) ------------------------------------------------------

_CALCULATING = 90
"""Del avance de un recálculo (de 100), lo que ocupa calcular; el resto, preparar y escribir las capas."""


def request_of_settings(settings: Mapping[str, Any]) -> PhasesRequest:
    """La petición que repiten los ajustes de una operación ``res.phases`` (``reserves.provenance.phases_settings``): el código, la capa de marcas o dibujada con los campos que se eligieron, el recinto
    (el nombre de su capa o, si eran las máscaras, ``None``) y el modo. Lo que repite quien recalcula y quien reproduce. ``ValueError`` si faltan o no son los de unas fases."""
    if not isinstance(settings, Mapping):
        raise ValueError("los ajustes de res.phases son un diccionario")
    for key in ("code", "layer", "mode", "enclosure", "fields"):
        if key not in settings:
            raise ValueError(f"los ajustes de res.phases llevan «{key}»")
    fields = settings["fields"]
    if not isinstance(fields, Mapping) or not isinstance(fields.get("name_field"), str):
        raise ValueError("los ajustes de res.phases llevan el campo del nombre de las fases (fields.name_field)")
    enclosure = settings["enclosure"]
    return PhasesRequest(
        code=settings["code"], layer=settings["layer"], name_field=fields["name_field"], order_field=fields.get("order_field"), role_field=fields.get("role_field"),
        counts_field=fields.get("counts_field"), rest_field=fields.get("rest_field"), area_field=fields.get("area_field"),
        enclosure_layer=None if enclosure == declared.PHASES_LIMITS else enclosure, mode=settings["mode"])


def _phase_data(prepared: PreparedPhases) -> list[dict[str, Any]]:
    """Los cinco datos de cada fase que anotarán los ajustes de la operación, **antes de calcular** (una operación de recálculo se abre antes de calcular): los de las marcas o de las fases dibujadas,
    por orden de prioridad (el de la tabla de fases)."""
    specs = [mark.spec for mark in prepared.job.marks] if prepared.job is not None else [phase.spec for phase in prepared.drawn]
    return [{"name": spec.name, "order": spec.order, "role": spec.role, "counts": spec.counts, "rest": spec.rest} for spec in sorted(specs, key=lambda item: (item.order, item.name))]


def recompute_phases(request: RecomputeRequest, *, budget_s: float = STEP_BUDGET_S) -> tuple[OperationHandle, Iterator[Progress]]:
    """Repite la operación ``res.phases`` de ``request`` («Recalcular lo obsoleto», RF-008-26; :func:`~.store.recompute_run`; spec 022, T28; RF-022-25, RF-009-05): prepara con las entradas **vivas**
    —la capa de marcas o la dibujada con su hash, el recinto (la capa elegida o las máscaras de hoy) y las seis reglas resueltas de nuevo en su versión— (:func:`prepare_phases`), empieza la
    operación nueva, que **sustituye** a la anterior en la revisión abierta de su versión con **el mismo código** y los mismos ajustes (con lo leído hoy), y devuelve su ``OperationHandle`` «en curso»
    y sus pasos, que avanza quien la llama: calcular (:func:`calculate_steps`), escribir en las **mismas** capas ``res_phs_``, ``res_pvx_`` y ``res_pfn_`` y completar, en una transacción. El último
    ``Progress`` lleva el :class:`CreatedPhases`. **No escribe ningún parámetro** (las filas de las reglas ya son de la versión desde que se creó) y no confirma nada por la persona.

    Al llamar, **sin empezar nada**: ``TypeError`` si no es una ``RecomputeRequest``; ``ValueError`` si no es de ``res.phases``, sus ajustes no lo son o falta la versión; los rechazos de preparar
    (``res.phase_param_missing`` si una regla ya no tiene valor, la capa o el recinto que ya no están o cambiaron de CRS, ``core.version_not_editable``…); los de ``begin_operation``. Al avanzar: los
    del cálculo, ``res.phase_input_changed`` y ``res.phase_param_changed`` si lo leído o una regla cambió desde que empezó, y ``res.phase_not_creatable`` si con lo de hoy ya no se puede crear; en
    todos, la operación queda «fallida» o «cancelada» (cerrar los pasos) sin dejar nada."""
    if not isinstance(request, RecomputeRequest):
        raise TypeError(f"se recalcula una RecomputeRequest, no {request!r}")
    if request.op_type != declared.PHASES:
        raise ValueError(f"recompute_phases repite {declared.PHASES}, no «{request.op_type}»")
    if not request.version:
        raise ValueError("unas fases son de una versión: la petición de recalcular lleva su uid")
    project: StoreProject = request.project  # type: ignore[assignment]
    asked = request_of_settings(request.settings)
    title = str(request.settings.get("name") or asked.code).strip() or asked.code
    prepared = prepare_phases(project, asked, version=request.version)
    steps = calculate_steps(prepared, budget_s=budget_s)  # al llamar: res.phase_param_missing si una regla ya no tiene valor
    version = prepared.version
    assert version is not None
    uses = _enclosure_uses(project, prepared, version)
    settings = declared.phases_settings(code=asked.code, name=title, mode=prepared.mode, layer=asked.layer, enclosure=prepared.enclosure_source, step_m=prepared.step_m, sha256=dict(prepared.sha256),
                                        fields=_fields_of(asked), phases=_phase_data(prepared))
    inputs = declared.phases_inputs(asked.layer, prepared.mode, enclosure_layer=asked.enclosure_layer, masks=uses)
    handle = begin_operation(project, declared.PHASES, executor=Executor.BLENDER, settings=settings, inputs=inputs, params=declared.phases_params(asked.code), group_uid=request.group_uid,
                             supersedes=request.operation_uid, version=version.uid)
    return handle, _recompute_steps(project, handle, prepared, steps, title, settings["phases"])


def _check_recorded(handle: OperationHandle, prepared: PreparedPhases) -> None:
    """Lo que anotó la operación al empezar es lo que leyó la preparación (la trampa de §2.1): las seis reglas (``res.phase_param_changed``) y el contenido de las capas leídas
    (``res.phase_input_changed``); si algo cambió entre las dos cosas, el resultado ya no le corresponde."""
    for param in handle.params:
        rule = prepared.values.get(param.key)
        if rule is not None and param.value != rule.value:
            raise ResError("res.phase_param_changed", obj=f"Regla «{param.key}»", field="valor", value=param.key, was=rule.value, now=param.value)
    for item in handle.inputs:
        if item.name in prepared.seen and item.content_sha256 != prepared.seen[item.name]:
            raise ResError("res.phase_input_changed", obj=f"Capa «{item.name}»", field="contenido", value=item.name)


def _recompute_steps(project: StoreProject, handle: OperationHandle, prepared: PreparedPhases, steps: Iterator[Progress], title: str,
                     expected: Sequence[Mapping[str, Any]]) -> Iterator[Progress]:
    version = prepared.version
    assert version is not None
    label = f"«{title}» {version.code}"
    with ResultWriter(project, handle) as out:
        _check_recorded(handle, prepared)
        calculation: PhasesCalculation | None = None
        for step in steps:
            if isinstance(step.result, PhasesCalculation):
                calculation = step.result
            else:
                yield Progress(step.phase, step.done * _CALCULATING // max(step.total, 1), _CHECK_TOTAL, step.message)
        if calculation is None:  # inalcanzable: el último paso lleva el resultado
            raise RuntimeError("el cálculo no dio un resultado")
        if calculation.partition is None or not calculation.creatable:
            blocking = sum(1 for finding in calculation.findings if finding.blocking)
            raise ResError("res.phase_not_creatable", obj=f"Partición «{title}»", field="hallazgos", value=blocking if blocking else len(calculation.findings), partition=title)
        found = [{"name": line.name, "order": line.order, "role": line.role, "counts": line.counts, "rest": line.rest} for line in calculation.phases]
        if found != [dict(item) for item in expected]:  # inalcanzable: los ajustes se anotaron antes de calcular
            raise RuntimeError("las fases calculadas no son las que anotaron los ajustes de la operación")

        def scale(step: int) -> int:
            return _CALCULATING + step * (_CHECK_TOTAL - _CALCULATING) // CREATE_STEPS

        yield from _stage_layers(out, calculation, label=label, srs=prepared.crs_epsg, scale=scale)
        figures = phase_figures(calculation)
        message = (f"Fases «{title}» ({prepared.code}) de la versión {version.code}, recalculadas: {len(calculation.phases)} fases, {format_number(calculation.area_m2, 2)} m², "
                   f"{calculation.vertices} vértices")
        records = out.commit(figures=figures, message=message)
    yield Progress("phases_done", _CHECK_TOTAL, _CHECK_TOTAL, f"Fases «{title}» recalculadas", result=CreatedPhases(prepared.code, title, handle.uid, records, figures, calculation))


def frozen_phases(settings: Mapping[str, Any], *, layer: FeatureLayer, layer_name: str, enclosure: Sequence[Polygon], enclosure_source: str, rules: Mapping[str, float | None],
                  crs_epsg: int) -> PreparedPhases:
    """Lo que prepara la reproducción (:func:`~.reproduce.reproduce_phases`, T28) **sin el proyecto**: el mismo :class:`PreparedPhases` que leería la preparación, con la capa de marcas o dibujada
    (``layer``, la **congelada**, que se llama ``layer_name``), el recinto (``enclosure``, ``enclosure_source``) y las reglas congeladas (``rules``: valor de cada una por su último segmento; el paso
    de la malla es el de los ajustes). Se comprueba que lo congelado es **lo que leyó la operación**: los hashes de contenido de sus ajustes (``ValueError`` si no). ``version`` es ``None``: no se crea."""
    asked = request_of_settings(settings)
    step = float(settings["step_m"])
    given = {param.value: rules.get(param.value) for param in PhaseParam}
    given[PhaseParam.STEP.value] = step
    found = PhaseRules(**given)
    marks: tuple[PhaseMark, ...] = ()
    drawn: tuple[DrawnPhase, ...] = ()
    if asked.mode == "rules":
        marks = marks_of(layer, asked, name=layer_name)
        digest = marks_sha256(marks)
    else:
        drawn = drawn_of(layer, asked, name=layer_name)
        digest = drawn_sha256(drawn)
    hashes = {MARKS: digest, ENCLOSURE: enclosure_sha256(enclosure)}
    recorded = settings.get("sha256")
    if isinstance(recorded, Mapping):
        for key, what in ((MARKS, "las marcas"), (ENCLOSURE, "el recinto")):
            if key in recorded and recorded[key] != hashes[key]:
                raise ValueError(f"lo congelado de {what} de las fases «{asked.code}» no es lo que leyó la operación")
    job = PhasesJob(asked.code, layer_name, tuple(enclosure), marks, found, step) if asked.mode == "rules" else None
    declared_tolerance = definition(REPORT_TOLERANCE)
    tolerance = float(declared_tolerance.default) if declared_tolerance is not None and declared_tolerance.default is not None else 0.01
    return PreparedPhases(asked, None, job, drawn, tuple(enclosure), enclosure_source, found, step, tolerance, MappingProxyType({}), MappingProxyType(hashes), crs_epsg)
