# SPDX-License-Identifier: GPL-3.0-or-later
"""Declaraciones de procedencia de la cubicación (spec 011, T14; RF-011-05, RF-011-20,
RF-011-21, RF-011-22; ADR-0013, ADR-0025 §2; plan 011 §5.2.1, §5.2.3, D-16, D-25, D-30, D-38,
D-39).

Lo que ``res`` registra en la procedencia de la 008 y de la 009, declarado con tipos de
``core``. Importar este módulo no registra nada: lo registra ``bl/ops/res.py`` (T19) con sus
funciones de recálculo y de reproducción, que son de ``bl``; las pruebas, a mano
(``tests/support/res_fixtures.py``).

**Tipos de operación** (:data:`OPERATION_TYPES`, versión :data:`OP_VERSION`; plan §5.2.3):

- ``res.volume`` (:data:`VOLUME`), ``res.tonnage`` (:data:`TONNAGE`), ``res.difference``
  (:data:`DIFFERENCE`) y ``res.stages`` (:data:`STAGES`): de **versión** (RF-011-20; sus
  resultados son de la versión activa), se repiten solos y se reproducen con
  ``figure_tolerance`` :data:`FIGURE_TOLERANCE` (D-38). Una cubicación con unidades son **dos**
  operaciones encadenadas (D-16): ``res.volume`` (la geometría) y ``res.tonnage``, que consume
  su tabla y la columna, para que un K o una densidad no marquen ni rehagan los m³ in situ;
- ``res.edit_materials`` (:data:`EDIT_MATERIALS`): la columna de materiales, del **proyecto**
  (D-12), una edición a mano (no se repite sola);
- (spec 022, T02; plan 022 §5.2.3; ADR-0034) ``res.phases`` (:data:`PHASES`), ``res.advances``
  (:data:`ADVANCES`) y ``res.advance_tonnage`` (:data:`ADVANCE_TONNAGE`): de **versión**, se repiten
  solos y se reproducen como los de la cubicación (``res.advance_tonnage`` va encadenada a
  ``res.advances``, como ``res.tonnage`` a ``res.volume``, D-16), y ``res.edit_plan``
  (:data:`EDIT_PLAN`), el plan de avances, del **proyecto** y a mano. **Declarados antes que su
  comportamiento**: ``res.phases`` ya se recalcula y se reproduce (T28: ``reserves.phases_store.recompute_phases``,
  ``reserves.reproduce.reproduce_phases``) y ``res.advances`` también (T32: ``reserves.advance_recompute.recompute_advances``,
  ``reserves.reproduce.reproduce_advances``) y ``res.advance_tonnage`` también (T33: ``reserves.advance_tonnage_op.recompute_advance_tonnage``,
  ``reserves.reproduce.reproduce_advance_tonnage``; :func:`advance_tonnage_inputs`, :func:`advance_tonnage_settings`: lo que anota al empezar), así que ya no queda ninguno **sin comportamiento**
  (:data:`WITHOUT_BEHAVIOR` quedó vacía), y ninguna orden los lanza todavía (``OperationType.commands`` queda vacío hasta que cada orden tenga su clase real: T39 a T43);
- (spec 031, T02; plan 031 §5.2.3; ADR-0035) ``res.balance`` (:data:`BALANCE`), el balance de tierras, de **versión**, que se repite solo y se reproduce, y ``res.edit_balance``
  (:data:`EDIT_BALANCE`), el plan del balance (periodos, aperturas, excedentes y usos), del **proyecto** y a mano (sus tablas ``res_balplan*`` son de la T04). **Declarados antes que su
  comportamiento** (:data:`WITHOUT_BEHAVIOR` los llenó de la T02 a la T22): ``res.balance`` ya se calcula y se crea (T21: ``reserves.balance_store``), se recalcula (T22: ``reserves.balance_store.recompute_balance``) y
  se reproduce (T22: ``reserves.reproduce.reproduce_balance``), y ninguna orden los lanza todavía.

Cada tipo dice las órdenes que lo lanzan (los ``bl_idname`` del catálogo de la 003) y los
ajustes de su orden que enseña su procedencia (:class:`~..core.provenance.contract.SettingDef`).

**Cifras** (:data:`FIGURES`, plan §5.2.3): las claves de ``reserves.table.QUANTITIES`` y las de
los momentos, con su unidad del catálogo (``m3``, ``m2``, ``t``, ``-``, ``%``, ``m3/m3``,
``t/t``); admiten negativos el neto, el efecto del factor combinado y las diferencias de los
momentos. :data:`DIFFERENCE_FIGURES`, las seis de los totales de ``res.difference``. **Las de la spec 022** (T03; plan 022 §5.2.3): las
veinte cifras nuevas de las fases y los avances, **aparte**, en :data:`PLAN_FIGURES` (``bl`` las registra con las demás).

**Datos** (:data:`FAMILIES`; plan §5.2.1): ``res_<familia>_<nombre>`` (:func:`dataset_name`,
con el nombre de la cubicación en ASCII, ``gis.provenance.dataset_slug``), datos de la versión
con el código de la versión en su ubicación (``core.versions.model.version_locator``, D-34 de la
009: ``res_vol_mensual_v03``, ``rasters/res_dif_mensual_v03.tif``): las tablas de la cubicación
(``vol``), de sus toneladas (``ton``) y de sus momentos (``stg``), tipo ``table`` leídas con
``core.gpkg_layer@1`` (el lector de las tablas del GeoPackage: lee tablas y capas, no
``report``), y la rejilla de diferencias (``dif``), ``raster`` con ``gis.geotiff@1``. La columna
de materiales es el dato del proyecto :data:`MATERIALS` (:func:`materials_spec`). Ninguno es
editable en QGIS (RF-008-56). **Las de la spec 022** (plan 022 §5.2.3): las fases (``phs``),
sus vértices (``pvx``) y sus hallazgos (``pfn``); por avance, su excavación (``exc``) y su MDT
(``mdt``, el que usan las pistas de la 017 como partida, por su nombre), y, por plan, los
contornos (``pad``), la tabla de avances (``adv``), sus hallazgos (``afn``), sus toneladas (``atn``)
y la capa propuesta (``apx``), **la única editable a mano en QGIS** (P-10).

**Lo que anota una operación al empezar** (``core.provenance.operations.begin_operation``):
:func:`volume_inputs` (las superficies con su papel ``start`` y ``final``, o lo congelado de la
revisión de la que parte la versión; el ámbito ``scope``; los dominios ``domains``; la columna
``materials`` y, por unidad, ``base_<u>`` y ``thickness_<u>``, D-39), :func:`volume_params` (el
espesor mínimo y, con unidades, el umbral de presencia: del proyecto, RF-011-21) y
:func:`volume_settings` (lo que la vuelve a pedir igual); :func:`tonnage_inputs` y
:func:`tonnage_params` (la densidad, el K y los porcentajes de cada elemento de la columna,
resueltos versión → proyecto, RF-011-21); :func:`stages_inputs`, :func:`stages_params` y
:func:`stages_settings` (``res.stages``: las tablas de sus momentos con los papeles
``stage_1``… —:func:`stage_role`— y la de la directa, ``direct``, y la tolerancia del proyecto;
A13). :func:`volume_request` es lo contrario de :func:`volume_settings`: la cubicación que
repiten sus ajustes, con su columna y las capas de su ámbito y de sus dominios, al recalcularla
(``reserves.store.recompute_run``, con las vivas) y al reproducirla (``reserves.reproduce``, con
las congeladas; A12, T32). Las funciones de reproducir de los tipos que se repiten son las de
``reserves.reproduce.REPRODUCE``. Python puro (nivel 9).

**La verificación por recinto** (spec 012, T17 y T38; RNF-001-03): lo que ``bl`` registra de
``res.verify_constraints`` al habilitar la extensión —su tipo de operación (:data:`VERIFY`,
:func:`verify_operation_def`), su parámetro del proyecto (:data:`VERIFY_MIN_THICKNESS_DEF`, en
:data:`VERIFY_DEFINITIONS`) y sus cinco cifras (:data:`VERIFY_FIGURES`)— se declara aquí y no en
``reserves.compliance_store``, que lo reexporta con los nombres de siempre (``VERIFY``,
``COMMAND``, ``MIN_THICKNESS``, ``DEFINITIONS``, ``FIGURES``, ``PHASE``, ``operation_def``):
importar el almacén de la verificación arrastra las máscaras, los lectores de GeoTIFF y la cadena
de versiones (unos 25 ms en frío) y habilitar Geoblender no puede pagarlos antes de la primera
orden.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from ..core.content.builtin import GPKG_LAYER
from ..core.content.encoder import ContentDigest
from ..core.datasets.model import DatasetSpec, Store
from ..core.params import ParamDef
from ..core.provenance.contract import (
    FigureDef,
    OperationDef,
    RecomputeFunction,
    ReproduceFunction,
    SettingDef,
    Tolerance,
)
from ..core.provenance.figures import FigureSpec
from ..core.provenance.operations import Use
from ..core.versions.model import version_locator
from ..gis.content import GEOTIFF
from ..gis.provenance import dataset_slug
from .materials import TABLE as MATERIALS_TABLE
from .materials import Kind, MaterialColumn
from .params import (
    ANTHROPIC_PRESENCE,
    MIN_THICKNESS,
    STAGES_TOLERANCE,
    PhaseParam,
    density_key,
    percent_key,
    phase_key,
    swell_key,
)
from .slices import Slices
from .surfaces import FINAL, START, SurfaceRef

if TYPE_CHECKING:  # el cálculo de la cubicación: al ejecutarse lo importa cada función que lo usa, no habilitar (T52 de la 031; RNF-001-03 de la 001)
    from .polygons import Polygon
    from .volumes import DomainLayer, VolumeRequest

__all__ = [
    "ADVANCES",
    "ADVANCES_ROLE",
    "ADVANCE_CONTOURS",
    "ADVANCE_CONTOURS_ROLE",
    "ADVANCE_EXCAVATION",
    "ADVANCE_EXCAVATION_ROLE",
    "ADVANCE_FINDINGS",
    "ADVANCE_FINDINGS_ROLE",
    "ADVANCE_PROPOSAL",
    "ADVANCE_PROPOSAL_ROLE",
    "ADVANCE_RAMPS",
    "ADVANCE_RAMPS_ROLE",
    "ADVANCE_SURFACE",
    "ADVANCE_SURFACE_ROLE",
    "ADVANCE_TABLE",
    "ADVANCE_TONNAGE",
    "ADVANCE_TONNAGE_ROLE",
    "ADVANCE_TONNAGE_TABLE",
    "DIFFERENCE",
    "DIFFERENCE_FIGURES",
    "DIFFERENCE_GRID",
    "DIRECT_ROLE",
    "DOMAINS_ROLE",
    "EDIT_MATERIALS",
    "EDIT_PLAN",
    "FAMILIES",
    "FAMILIES_BY_CODE",
    "FIGURES",
    "FIGURE_TOLERANCE",
    "MATERIALS",
    "MATERIALS_ROLE",
    "MODULE",
    "OPERATION_TYPES",
    "OPERATION_TYPES_BY_NAME",
    "OP_VERSION",
    "PHASES",
    "PHASES_DRAWN_ROLE",
    "PHASES_ENCLOSURE_ROLE",
    "PHASES_LIMITS",
    "PHASES_LIMITS_ROLE",
    "PHASES_MARKS_ROLE",
    "PHASES_ROLE",
    "PHASE_FINDINGS",
    "PHASE_FINDINGS_ROLE",
    "PHASE_LAYER",
    "PHASE_VERTICES",
    "PHASE_VERTICES_ROLE",
    "PLAN_FIGURES",
    "REPRODUCIBLE",
    "SCOPE_ROLE",
    "STAGES",
    "STAGE_TABLE",
    "TONNAGE",
    "TONNES",
    "VERIFY",
    "VERIFY_COMMAND",
    "VERIFY_DEFINITIONS",
    "VERIFY_FIGURES",
    "VERIFY_MIN_THICKNESS",
    "VERIFY_MIN_THICKNESS_DEF",
    "VERIFY_PHASE",
    "VERSION_TYPES",
    "VOLUME",
    "VOLUMES",
    "VOLUMES_ROLE",
    "WITHOUT_BEHAVIOR",
    "BALANCE",
    "BALANCE_COMMAND",
    "BALANCE_DUMP_SCOPE_KEY",
    "BALANCE_FIGURES",
    "BALANCE_PERIOD_SCOPE_KEY",
    "BALANCE_SCOPE_KEY",
    "BALANCE_UNTIL_SCOPE_KEY",
    "BALANCE_ROLE",
    "BALANCE_TABLE",
    "EDIT_BALANCE",
    "ADVANCE_FIXED_ROLE",
    "ADVANCE_GUIDE_ROLE",
    "ADVANCE_GUIDE_SCOPE_KEY",
    "advance_guide_figures",
    "ADVANCE_RESTORED_ROLE",
    "DatasetFamily",
    "OperationType",
    "dataset_locator",
    "dataset_name",
    "advance_final_role",
    "advance_fill_role",
    "advance_start_layer_role",
    "advances_inputs",
    "advances_params",
    "advance_tonnage_inputs",
    "balance_figure_scope",
    "balance_figures",
    "balance_placed_figures",
    "advance_tonnage_settings",
    "advances_settings",
    "dataset_spec",
    "materials_spec",
    "not_yet",
    "operation_def",
    "operation_defs",
    "settings_surface",
    "stage_role",
    "stages_inputs",
    "stages_params",
    "phases_inputs",
    "phases_params",
    "phases_settings",
    "stages_settings",
    "tonnage_inputs",
    "tonnage_params",
    "tonnage_settings",
    "verify_operation_def",
    "volume_inputs",
    "volume_params",
    "volume_request",
    "volume_settings",
]

MODULE = "res"
"""El código de la cubicación y las reservas (``core.catalog.schema.MODULE_CODES``)."""
OP_VERSION = "1.0"
"""La versión inicial del algoritmo de cada tipo (sube cuando un cambio puede mover una cifra,
RF-008-24)."""
FIGURE_TOLERANCE = Tolerance(relative=1e-9)
"""La tolerancia de las cifras al reproducir (D-38, D-14 c): con el mismo Geoblender y numpy
salen bit a bit; con otro numpy, el último bit puede cambiar."""

# --- Tipos de operación ------------------------------------------------------------------------

VOLUME = "res.volume"
TONNAGE = "res.tonnage"
DIFFERENCE = "res.difference"
STAGES = "res.stages"
EDIT_MATERIALS = "res.edit_materials"
PHASES = "res.phases"
"""Las fases (spec 022; plan 022 §5.2.3): de la **versión**, se repite sola y se reproduce."""
EDIT_PLAN = "res.edit_plan"
"""El plan de avances (periodos, frentes, rellenos): del **proyecto**, a mano (no se repite sola), como :data:`EDIT_MATERIALS`."""
ADVANCES = "res.advances"
"""Los avances por periodo (calibración, excavación, MDT y cifras): de la **versión**, se repite sola y se reproduce."""
ADVANCE_TONNAGE = "res.advance_tonnage"
"""Las toneladas, el esponjado y el balance de los avances: de la **versión**, **encadenada** a :data:`ADVANCES` (como :data:`TONNAGE` a :data:`VOLUME`, D-16)."""
BALANCE = "res.balance"
"""El balance de tierras (spec 031; plan 031 §5.2.3): de la **versión**, se repite solo y se reproduce; **encadenado a la cubicación** (o al plan de avances) como :data:`ADVANCE_TONNAGE`,
sin geometría (el balance lee la capacidad de los destinos como un dato, por su papel: P-2, ADR-0035)."""
EDIT_BALANCE = "res.edit_balance"
"""El plan del balance (periodos, destinos abiertos en cada uno, excedentes y usos de otras entidades de relleno): del **proyecto**, a mano (no se repite sola), como :data:`EDIT_PLAN`."""

_BETWEEN = "geoblender.res_compute_volume_between_surfaces"
_BREAKDOWN = "geoblender.res_compute_volume_breakdown"
_DIFFERENCE_COMMAND = "geoblender.res_compute_surface_difference"
_STAGES_COMMAND = "geoblender.res_compute_extraction_stages"
_MATERIALS_COMMAND = "geoblender.res_edit_materials"
BALANCE_COMMAND = "geoblender.res_compute_balance"
"""La orden que lanza el balance de tierras (spec 031, T31): con ella en su tipo de operación, el menú la muestra con su «⚠ obsoleto» y la causa (UI-25, RF-008-61)."""

# --- Familias de datos y papeles ----------------------------------------------------------------

VOLUMES = "vol"
"""La tabla de una cubicación (``res_vol_<nombre>``)."""
TONNES = "ton"
"""La tabla de sus toneladas (``res_ton_<nombre>``)."""
STAGE_TABLE = "stg"
"""La tabla de una cubicación por momentos (``res_stg_<nombre>``)."""
DIFFERENCE_GRID = "dif"
"""La rejilla de diferencias (``rasters/res_dif_<nombre>.tif``)."""
MATERIALS = MATERIALS_TABLE
"""El dato de la columna de materiales del proyecto: ``res_materials`` (su tabla)."""
MATERIALS_ROLE = "materials"
"""El papel de la columna, como entrada y como salida."""
VOLUMES_ROLE = "volumes"
"""El papel de la tabla de una cubicación (la salida de ``res.volume``, la entrada de
``res.tonnage``)."""
SCOPE_ROLE = "scope"
"""El papel de la capa del ámbito."""
DOMAINS_ROLE = "domains"
"""El papel de la capa de dominios."""
DIRECT_ROLE = "direct"
"""El papel de la tabla de la cubicación directa en ``res.stages`` (A13)."""

# Las fases y los avances (spec 022; plan 022 §5.2.3): código de cada familia y papel de sus datos.
PHASE_LAYER = "phs"
"""La partición en fases: polígonos con su área y su perímetro (``res_phs_<nombre>``)."""
PHASE_VERTICES = "pvx"
"""Los vértices numerados de las fases (``res_pvx_<nombre>``)."""
PHASE_FINDINGS = "pfn"
"""Los hallazgos de las fases (``res_pfn_<nombre>``)."""
ADVANCE_EXCAVATION = "exc"
"""La excavación de un avance, con ``NaN`` fuera de la ventana del plan (``rasters/res_exc_<nombre>_<k>.tif``)."""
ADVANCE_SURFACE = "mdt"
"""El MDT de un avance (``rasters/res_mdt_<nombre>_<k>.tif``): una superficie de la versión, de la que parte una pista de la 017 **por su nombre** (ADR-0034)."""
ADVANCE_CONTOURS = "pad"
"""Los contornos de los avances por frente y periodo, con sus fechas (``res_pad_<nombre>``)."""
ADVANCE_TABLE = "adv"
"""La tabla de la cubicación de los avances, con las columnas ``avance`` y ``frente`` (``res_adv_<nombre>``)."""
ADVANCE_FINDINGS = "afn"
"""Los hallazgos de los avances (``res_afn_<nombre>``)."""
ADVANCE_PROPOSAL = "apx"
"""La capa propuesta del área avanzada de cada avance (``res_apx_<nombre>``): **editable a mano en QGIS** (P-10)."""
ADVANCE_RAMPS = "arl"
"""Las líneas de las rampas por guía de los avances (spec 032, T32; RF-032-23): el eje, el anillo de la banda, las revueltas y los rellanos de cada una, con su frente y su periodo
(``res_arl_<nombre>``)."""
ADVANCE_TONNAGE_TABLE = "atn"
"""Las toneladas, el esponjado, el estéril, la capacidad y el déficit de los avances (``res_atn_<nombre>``)."""
PHASES_ROLE = "phases"
PHASE_VERTICES_ROLE = "phase_vertices"
PHASE_FINDINGS_ROLE = "phase_findings"
ADVANCE_EXCAVATION_ROLE = "advance_excavation"
ADVANCE_SURFACE_ROLE = "advance_surface"
ADVANCE_CONTOURS_ROLE = "advance_contours"
ADVANCES_ROLE = "advances"
ADVANCE_FINDINGS_ROLE = "advance_findings"
ADVANCE_PROPOSAL_ROLE = "advance_proposal"
ADVANCE_RAMPS_ROLE = "advance_ramps"
ADVANCE_TONNAGE_ROLE = "advance_tonnage"

# El balance de tierras (spec 031; plan 031 §5.2.3).
BALANCE_TABLE = "bal"
"""La tabla larga del balance, por periodo y acumulado, y por destino y unidad (``res_bal_<código>_<vNN>``)."""
BALANCE_ROLE = "balance"
"""El papel de la tabla del balance: **el mismo nombre** que ``design.provenance.BALANCE_ROLE`` (con él la lee ``des.dump_stage``, que recibe las filas de ``bl``: ``design`` no importa ``reserves``, P-2)."""


def stage_role(position: int) -> str:
    """El papel de la tabla del momento ``position`` (desde 1) en ``res.stages``:
    ``stage_1``…"""
    if isinstance(position, bool) or not isinstance(position, int) or position < 1:
        raise ValueError(f"los momentos se cuentan desde 1, no {position!r}")
    return f"stage_{position}"


_PREFIX = f"{MODULE}_"
_YES_NO = ((True, "Yes"), (False, "No"))


@dataclass(frozen=True, slots=True)
class DatasetFamily:
    """Una familia de datos de ``res`` (plan §5.2.1): su código (``vol``), su tipo y su
    almacén, su lector (con versión), su papel de salida, la extensión de su fichero (``""`` en
    una tabla) y el comienzo de su identificador en ``gpkg_contents`` (una tabla).
    ``qgis_editable`` (spec 022, P-10): si se puede editar a mano en QGIS; solo la capa
    propuesta de los avances (:data:`ADVANCE_PROPOSAL`)."""

    code: str
    kind: str
    store: Store
    reader: str
    role: str
    extension: str
    label: str
    qgis_editable: bool = False

    @property
    def prefix(self) -> str:
        """El comienzo del nombre de sus datos: ``res_<código>_``."""
        return f"{_PREFIX}{self.code}_"


FAMILIES: tuple[DatasetFamily, ...] = (
    DatasetFamily(VOLUMES, "table", Store.GPKG, GPKG_LAYER.id, VOLUMES_ROLE, "", "Cubicación"),
    DatasetFamily(TONNES, "table", Store.GPKG, GPKG_LAYER.id, "tonnage", "",
                  "Toneladas de la cubicación"),
    DatasetFamily(STAGE_TABLE, "table", Store.GPKG, GPKG_LAYER.id, "stages", "",
                  "Cubicación por momentos"),
    DatasetFamily(DIFFERENCE_GRID, "raster", Store.RASTERS, GEOTIFF.id, "difference", ".tif",
                  "Rejilla de diferencias"),
    # Las fases y los avances (spec 022; plan 022 §5.2.3)
    DatasetFamily(PHASE_LAYER, "vector", Store.GPKG, GPKG_LAYER.id, PHASES_ROLE, "",
                  "Fases"),
    DatasetFamily(PHASE_VERTICES, "vector", Store.GPKG, GPKG_LAYER.id, PHASE_VERTICES_ROLE, "",
                  "Vértices de las fases"),
    DatasetFamily(PHASE_FINDINGS, "vector", Store.GPKG, GPKG_LAYER.id, PHASE_FINDINGS_ROLE, "",
                  "Hallazgos de las fases"),
    DatasetFamily(ADVANCE_EXCAVATION, "raster", Store.RASTERS, GEOTIFF.id,
                  ADVANCE_EXCAVATION_ROLE, ".tif", "Excavación del avance"),
    DatasetFamily(ADVANCE_SURFACE, "raster", Store.RASTERS, GEOTIFF.id, ADVANCE_SURFACE_ROLE,
                  ".tif", "MDT del avance"),
    DatasetFamily(ADVANCE_CONTOURS, "vector", Store.GPKG, GPKG_LAYER.id, ADVANCE_CONTOURS_ROLE,
                  "", "Contornos de los avances"),
    DatasetFamily(ADVANCE_TABLE, "table", Store.GPKG, GPKG_LAYER.id, ADVANCES_ROLE, "",
                  "Cubicación de los avances"),
    DatasetFamily(ADVANCE_FINDINGS, "vector", Store.GPKG, GPKG_LAYER.id, ADVANCE_FINDINGS_ROLE,
                  "", "Hallazgos de los avances"),
    DatasetFamily(ADVANCE_PROPOSAL, "vector", Store.GPKG, GPKG_LAYER.id, ADVANCE_PROPOSAL_ROLE,
                  "", "Área avanzada propuesta", qgis_editable=True),
    DatasetFamily(ADVANCE_RAMPS, "vector", Store.GPKG, GPKG_LAYER.id, ADVANCE_RAMPS_ROLE,
                  "", "Rampas por guía de los avances"),
    DatasetFamily(ADVANCE_TONNAGE_TABLE, "table", Store.GPKG, GPKG_LAYER.id,
                  ADVANCE_TONNAGE_ROLE, "", "Toneladas de los avances"),
    # El balance de tierras (spec 031; plan 031 §5.2.3)
    DatasetFamily(BALANCE_TABLE, "table", Store.GPKG, GPKG_LAYER.id, BALANCE_ROLE, "",
                  "Balance de tierras"),
)
"""Las familias de datos de la versión de ``res`` (plan §5.2.1; las de la spec 022, plan 022
§5.2.3; la del balance de la spec 031, plan 031 §5.2.3)."""
FAMILIES_BY_CODE: Mapping[str, DatasetFamily] = MappingProxyType(
    {family.code: family for family in FAMILIES})
"""Las familias por código (solo lectura)."""


def _family(code: object) -> DatasetFamily:
    found = FAMILIES_BY_CODE.get(code) if isinstance(code, str) else None
    if found is None:
        raise ValueError(f"{code!r} no es una familia de datos de la cubicación: es una de "
                         f"{', '.join(FAMILIES_BY_CODE)}")
    return found


def dataset_name(family: str, name: str) -> str:
    """El nombre estable del dato de la familia ``family`` de la cubicación ``name``:
    ``res_<familia>_<nombre>`` (el nombre en ASCII en minúsculas, ``gis.provenance.dataset_slug``:
    el mismo nombre da el mismo dato, D-30). ``GisError`` ``gis.dataset_name_invalid`` si no
    queda ninguna letra ni cifra; ``ValueError`` si la familia no es de ``res``."""
    return _family(family).prefix + dataset_slug(name)


def dataset_locator(family: str, name: str, version_code: str) -> str:
    """La ubicación del dato de la familia ``family`` de la cubicación ``name`` en la versión
    ``version_code`` («V03»): la tabla (``res_vol_<nombre>_v03``) o la ruta en su almacén
    (``rasters/res_dif_<nombre>_v03.tif``; D-34 de la 009)."""
    found = _family(family)
    base = dataset_name(family, name)
    if found.store is Store.GPKG:
        return version_locator(base, version_code)
    return version_locator(f"{found.store}/{base}{found.extension}", version_code)


def dataset_spec(family: str, name: str, version_code: str, *,
                 content: ContentDigest | None = None,
                 crs_epsg: int | None = None) -> DatasetSpec:
    """La ``DatasetSpec`` del dato de la familia ``family`` de la cubicación ``name`` en la
    versión ``version_code`` (RF-008-17, RF-011-22): su nombre, su tipo, su almacén, su
    ubicación, su lector y su papel; sin selector y no editable en QGIS. ``content``: su hash,
    calculado fuera de la transacción (R4); ``crs_epsg``, el de una rejilla."""
    found = _family(family)
    return DatasetSpec(dataset_name(family, name), MODULE, found.kind, found.store,
                       dataset_locator(family, name, version_code), reader=found.reader,
                       role=found.role, content=content, crs_epsg=crs_epsg,
                       qgis_editable=found.qgis_editable)


def materials_spec(content: ContentDigest | None = None) -> DatasetSpec:
    """La ``DatasetSpec`` de la columna de materiales del proyecto (:data:`MATERIALS`; D-12):
    la tabla ``res_materials`` leída con ``core.gpkg_layer@1``, no editable en QGIS."""
    return DatasetSpec(MATERIALS, MODULE, "table", Store.GPKG, MATERIALS_TABLE,
                       reader=GPKG_LAYER.id, role=MATERIALS_ROLE, content=content)


# --- Tipos de operación ------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OperationType:
    """Un tipo de operación de ``res`` sin sus funciones (plan §5.2.3): ``op_type``, su nombre
    visible (``label_msgid``, con su español en ``core/i18n/messages.toml``), su ámbito
    (``version`` o ``project``), si se repite solo (y entonces se reproduce), las órdenes que lo
    lanzan, las familias de datos que produce y los ajustes de su orden que enseña su
    procedencia."""

    op_type: str
    label_msgid: str
    scope: str
    repeatable: bool
    commands: tuple[str, ...]
    outputs: tuple[str, ...] = ()
    settings: tuple[SettingDef, ...] = ()

    def definition(self, recompute: RecomputeFunction | None = None,
                   reproduce: ReproduceFunction | None = None) -> OperationDef:
        """Su ``OperationDef`` (versión :data:`OP_VERSION`) con las funciones de ``bl``: la de
        recálculo y la de reproducción de uno que se repite solo (con
        :data:`FIGURE_TOLERANCE`); ninguna en uno que no (``ValueError`` de
        ``OperationDef`` si no casan)."""
        return OperationDef(
            self.op_type, OP_VERSION, MODULE, self.label_msgid, self.repeatable,
            scope=self.scope, commands=self.commands, recompute=recompute,
            settings=self.settings, reproduce=reproduce,
            figure_tolerance=FIGURE_TOLERANCE if reproduce is not None else None,
        )


def _surface_settings(role: str, label: str) -> SettingDef:
    return SettingDef(f"{role}.elevation_m", label, unit="m")


_VOLUME_SETTINGS = (
    _surface_settings(START, "Constant start elevation"),
    _surface_settings(FINAL, "Constant final elevation"),
    SettingDef("bench_height_m", "Bench height", unit="m"),
    SettingDef("bench_anchor_m", "Bench anchor elevation", unit="m"),
    SettingDef("difference_grid", "Difference grid", choices=_YES_NO),
    SettingDef("point_scale", "Projection scale factor", unit="-"),
)

OPERATION_TYPES: tuple[OperationType, ...] = (
    OperationType(VOLUME, "Volumetrics between surfaces", "version", True,
                  (_BETWEEN, _BREAKDOWN), (VOLUMES, DIFFERENCE_GRID), _VOLUME_SETTINGS),
    OperationType(TONNAGE, "Tonnage of a cubication", "version", True, (_BREAKDOWN,),
                  (TONNES,)),
    OperationType(DIFFERENCE, "Difference between surfaces", "version", True,
                  (_DIFFERENCE_COMMAND,), (DIFFERENCE_GRID,), _VOLUME_SETTINGS[:2]),
    OperationType(STAGES, "Volumetrics by extraction stages", "version", True,
                  (_STAGES_COMMAND,), (STAGE_TABLE,)),
    OperationType(EDIT_MATERIALS, "Edit of the materials column", "project", False,
                  (_MATERIALS_COMMAND,)),
    # La spec 022 (plan 022 §5.2.3), sin comportamiento y sin órdenes hasta T39 a T43
    OperationType(PHASES, "Partition into phases", "version", True, (),
                  (PHASE_LAYER, PHASE_VERTICES, PHASE_FINDINGS)),
    OperationType(EDIT_PLAN, "Edit of the advances plan", "project", False, ()),
    OperationType(ADVANCES, "Advances by period", "version", True, (),
                  (ADVANCE_EXCAVATION, ADVANCE_SURFACE, ADVANCE_CONTOURS, ADVANCE_TABLE,
                   ADVANCE_FINDINGS, ADVANCE_PROPOSAL, ADVANCE_RAMPS)),
    OperationType(ADVANCE_TONNAGE, "Tonnage of the advances", "version", True, (),
                  (ADVANCE_TONNAGE_TABLE,)),
    # La spec 031 (plan 031 §5.2.3); el balance declara su orden desde la T31
    OperationType(BALANCE, "Earth balance", "version", True, (BALANCE_COMMAND,), (BALANCE_TABLE,)),
    OperationType(EDIT_BALANCE, "Edit of the earth balance plan", "project", False, ()),
)
"""Los tipos de operación de ``res``, en el orden del plan §5.2.3 y, detrás, los de la spec 022
(plan 022 §5.2.3) y los de la spec 031 (plan 031 §5.2.3)."""
OPERATION_TYPES_BY_NAME: Mapping[str, OperationType] = MappingProxyType(
    {declared.op_type: declared for declared in OPERATION_TYPES})
"""Los tipos por nombre (solo lectura)."""
VERSION_TYPES: tuple[str, ...] = tuple(t.op_type for t in OPERATION_TYPES
                                       if t.scope == "version")
"""Los tipos de versión (RF-011-20)."""
REPRODUCIBLE: tuple[str, ...] = tuple(t.op_type for t in OPERATION_TYPES if t.repeatable)
"""Los tipos que se repiten solos y se reproducen (los de versión)."""


WITHOUT_BEHAVIOR: tuple[str, ...] = ()
"""Los tipos que **aún no tienen comportamiento**: están declarados y registrados, y recalcularlos o
reproducirlos dice que aún no se hace (:func:`not_yet`). Los de la spec 022 la dejaron: ``res.phases``
en la T28, ``res.advances`` en la T32 y ``res.advance_tonnage`` en la T33, que la **vació**; la spec 031
(T02) la volvió a llenar con ``res.balance``, que la dejó con la T21 (calcular y crear) y la T22
(recalcular y reproducir), que la **vació** otra vez. Es la puerta de los tipos que se declaren antes de tener comportamiento (la
trampa de las listas cerradas): ``reserves.store.recompute_run`` la mira antes de tocar nada."""
_SPEC_OF: Mapping[str, str] = MappingProxyType({
    BALANCE: "la spec 031 (Escombreras, rellenos y balance de tierras), en sus tareas T21 y T22",
})
"""La spec que trae el comportamiento de cada tipo de :data:`WITHOUT_BEHAVIOR`, para decirlo."""


def not_yet(op_type: str, action: str) -> NotImplementedError:
    """El error de recalcular o reproducir (``action``: ``«recalcular»`` o ``«reproducir»``) un
    tipo de :data:`WITHOUT_BEHAVIOR`: lo dice con el tipo y la spec que lo trae, sin tocar el proyecto."""
    return NotImplementedError(f"«{op_type}» todavía no se puede {action}: lo trae "
                               f"{_SPEC_OF.get(op_type, 'la spec 022 (Fases y avances)')}")


def _operation_type(op_type: object) -> OperationType:
    found = OPERATION_TYPES_BY_NAME.get(op_type) if isinstance(op_type, str) else None
    if found is None:
        raise ValueError(f"{op_type!r} no es un tipo de operación de la cubicación: es uno de "
                         f"{', '.join(OPERATION_TYPES_BY_NAME)}")
    return found


def operation_def(op_type: str, recompute: RecomputeFunction | None = None,
                  reproduce: ReproduceFunction | None = None) -> OperationDef:
    """El ``OperationDef`` de ``op_type`` con las funciones de recálculo y de reproducción que
    le da ``bl`` (las de uno que se repite solo; ``None`` en ``res.edit_materials`` y en
    ``res.edit_plan``).
    ``ValueError`` si el tipo no es de ``res`` o las funciones no casan con él."""
    return _operation_type(op_type).definition(recompute, reproduce)


def operation_defs(recompute: Mapping[str, RecomputeFunction],
                   reproduce: Mapping[str, ReproduceFunction]) -> tuple[OperationDef, ...]:
    """Los ``OperationDef`` de todos los tipos de :data:`OPERATION_TYPES`, en su orden, cada
    uno con su función de ``recompute`` y de ``reproduce`` (por tipo: las de cada uno que se
    repite solo y ninguna más). ``ValueError`` si sobra o falta alguna."""
    for name, given in (("recálculo", recompute), ("reproducción", reproduce)):
        if set(given) != set(REPRODUCIBLE):
            raise ValueError(f"las funciones de {name} son las de {', '.join(REPRODUCIBLE)}, "
                             f"no las de {', '.join(sorted(map(str, given)))}")
    return tuple(declared.definition(recompute.get(declared.op_type),
                                     reproduce.get(declared.op_type))
                 for declared in OPERATION_TYPES)


# --- Cifras ------------------------------------------------------------------------------------

DIFFERENCE_FIGURES: tuple[str, ...] = (
    "res.cut_m3", "res.fill_m3", "res.net_m3", "res.area_m2", "res.nodata_area_m2",
    "res.still_area_m2",
)
"""Las seis cifras de los totales de una cubicación: las de ``res.difference`` (RF-011-23)."""

FIGURES: tuple[FigureDef, ...] = (
    FigureDef("res.cut_m3", "m3", "Cut volume"),
    FigureDef("res.fill_m3", "m3", "Fill volume"),
    FigureDef("res.net_m3", "m3", "Net volume", allow_negative=True),
    FigureDef("res.area_m2", "m2", "Area with data in both surfaces"),
    FigureDef("res.nodata_area_m2", "m2", "Area without data"),
    FigureDef("res.still_area_m2", "m2", "Area without movement"),
    FigureDef("res.unit_volume_m3", "m3", "Volume of the unit"),
    FigureDef("res.grid_scale_factor", "-", "Combined scale factor"),
    FigureDef("res.ground_effect_pct", "%", "Effect of the combined scale factor",
              allow_negative=True),
    FigureDef("res.unit_swell_m3", "m3", "Swollen volume of the unit"),
    FigureDef("res.unit_t", "t", "Tonnage of the unit"),
    FigureDef("res.total_t", "t", "Total tonnage"),
    FigureDef("res.useful_m3", "m3", "Useful volume in situ"),
    FigureDef("res.waste_m3", "m3", "Waste volume in situ"),
    FigureDef("res.useful_t", "t", "Useful tonnage"),
    FigureDef("res.waste_t", "t", "Waste tonnage"),
    FigureDef("res.waste_ratio_m3", "m3/m3", "Waste to useful ratio by volume"),
    FigureDef("res.waste_ratio_t", "t/t", "Waste to useful ratio by mass"),
    FigureDef("res.intrinsic_ratio_m3", "m3/m3", "Intrinsic ratio by volume"),
    FigureDef("res.intrinsic_ratio_t", "t/t", "Intrinsic ratio by mass"),
    FigureDef("res.stages_sum_m3", "m3", "Sum of the extraction stages"),
    FigureDef("res.stages_diff_m3", "m3",
              "Difference between the stages and the direct cubication", allow_negative=True),
    FigureDef("res.stages_diff_pct", "%",
              "Relative difference between the stages and the direct cubication",
              allow_negative=True),
)
"""Las cifras de ``res`` (plan §5.2.3; RF-011-22), cada una con su unidad del catálogo."""

_HIDDEN: tuple[str, ...] = ("partition",)
"""La clave del ámbito de las cifras de las fases que es el código de la partición (``phs_001``): identifica la cifra (A-3) y no se enseña (UI-08, T53)."""

PLAN_FIGURES: tuple[FigureDef, ...] = (
    # Las fases (``res.phases``; plan 022 §5.2.3): por fase, y el recinto
    FigureDef("res.phase_area_m2", "m2", "Area of the phase", hidden_scope=_HIDDEN),
    FigureDef("res.phase_perimeter_m", "m", "Perimeter of the phase", hidden_scope=_HIDDEN),
    FigureDef("res.phase_vertices", "-", "Number of vertices of the phase", hidden_scope=_HIDDEN),
    FigureDef("res.phases_area_m2", "m2", "Area of the enclosure divided into phases", hidden_scope=_HIDDEN),
    FigureDef("res.phases_gain_m2", "m2", "Area gained or lost by the phase", allow_negative=True, hidden_scope=_HIDDEN),
    # Los avances (``res.advances``), por frente y periodo. Lo alcanzado y el objetivo, **una cifra por magnitud** (D-4): la de t con la
    # magnitud ``t`` y la de m³ con la ``m3`` (una cifra tiene una unidad fija: el catálogo de unidades no tiene una variable)
    FigureDef("res.advance_position_m", "m", "Position of the front at the end of the period"),
    FigureDef("res.advance_reached_t", "t", "Amount reached by the front, in tonnes"),
    FigureDef("res.advance_reached_m3", "m3", "Amount reached by the front, in cubic metres"),
    FigureDef("res.advance_target_t", "t", "Target of the front, in tonnes"),
    FigureDef("res.advance_target_m3", "m3", "Target of the front, in cubic metres"),
    FigureDef("res.advance_diff_pct", "%", "Difference between the amount reached and the target", allow_negative=True),
    # No hay una unidad de fecha: es el número de días desde la fecha de inicio del plan (la fecha se obtiene sumándolos)
    FigureDef("res.advance_end_date", "d", "End of the period, in days from the start date"),
    FigureDef("res.advance_years", "yr", "Duration of the period"),
    # Por fase y avance: el cuadro «a dos estados» y el neto del MDT del avance
    FigureDef("res.affected_m2", "m2", "Area affected and not restored"),
    FigureDef("res.restored_m2", "m2", "Area restored"),
    FigureDef("res.unaffected_m2", "m2", "Area not affected"),
    FigureDef("res.advance_net_m3", "m3", "Net volume of the surface of the advance", allow_negative=True),
    # Las toneladas de los avances (``res.advance_tonnage``)
    FigureDef("res.waste_swollen_m3", "m3", "Swollen waste volume"),
    FigureDef("res.capacity_m3", "m3", "Capacity of the fill and the dump"),
    FigureDef("res.deficit_m3", "m3", "Deficit of the fill and the dump"),
)
"""Las veinte cifras nuevas de la spec 022 (plan 022 §5.2.3), CALCULADO con su operación y su ámbito; las demás de ``res.advances`` y
``res.advance_tonnage`` (``res.cut_m3``, ``res.unit_t``, ``res.waste_ratio_m3``…) son las de :data:`FIGURES` con ámbito de avance. Van aparte de
:data:`FIGURES` (como :data:`VERIFY_FIGURES`); ``bl`` las registra junto a ellas."""

# --- El balance de tierras (spec 031, T03; plan 031 §5.2.3) --------------------------------------------------------------------------------

BALANCE_FIGURES: tuple[FigureDef, ...] = (
    FigureDef("res.bal_waste_insitu_m3", "m3", "In situ waste volume of the balance"),
    FigureDef("res.bal_swollen_m3", "m3", "Swollen waste volume of the balance"),
    FigureDef("res.bal_surplus_m3", "m3", "Declared surplus of the balance"),
    FigureDef("res.bal_reexcavation_m3", "m3", "Declared internal re-excavation of the balance"),
    FigureDef("res.bal_other_fill_m3", "m3", "Fill placed by the other fill entities"),
    FigureDef("res.bal_placed_m3", "m3", "Waste placed in a dump"),
    FigureDef("res.bal_diff_m3", "m3", "Difference of the earth balance", allow_negative=True),
    FigureDef("res.bal_free_m3", "m3", "Free capacity of the dumps"),
    FigureDef("res.bal_deficit_m3", "m3", "Deficit of the earth balance"),
    FigureDef("res.bal_slack_m3", "m3", "Slack of the earth balance"),
    FigureDef("res.bal_slack_pct", "%", "Relative slack of the earth balance"),
    FigureDef("res.bal_kmax", "-", "Maximum admissible swell factor"),
    FigureDef("res.bal_stranded_m3", "m3", "Closed capacity left unused"),
)
"""Las trece cifras de ``res.balance`` (RF-031-09, 11, 12, 15, 19; plan 031 §5.2.3), CALCULADO con el ámbito de :func:`balance_figure_scope` (``{"balance": código, "period": p}``; el acumulado,
con ``until``; lo colocado por destino, ``res.bal_placed_m3``, lleva además ``dump``): los términos de la ecuación (el estéril in situ, el esponjado, los excedentes, la re-excavación, lo colocado
por las demás entidades de relleno y la diferencia, que admite negativos), lo colocado por destino, la capacidad libre al final, el déficit o la holgura (m³ y %), el **K máximo admisible** (sin
unidad; **puede salir menor que 1** y no se recorta) y la capacidad cerrada sin usar (H-6). Van aparte de :data:`FIGURES` y de :data:`PLAN_FIGURES`; ``bl`` las registra junto a ellas."""

BALANCE_SCOPE_KEY = "balance"
BALANCE_PERIOD_SCOPE_KEY = "period"
BALANCE_UNTIL_SCOPE_KEY = "until"
BALANCE_DUMP_SCOPE_KEY = "dump"
"""Las claves del ámbito de una cifra del balance (plan 031 §2.1; errata del plan 022): el **código de la operación** (sin él, dos balances con el mismo nombre se pisarían al congelar y la
reproducción solo vería el último), el periodo (``period``) o el acumulado hasta él (``until``), y el código del destino (``dump``: ``DMP-001``) en lo colocado."""

_BALANCE_CODE = re.compile(r"[a-z][a-z0-9_]*")
_DUMP_CODE = re.compile(r"DMP-[0-9]{3,}")


def _scope_code(value: object, what: str) -> str:
    if not isinstance(value, str) or _BALANCE_CODE.fullmatch(value) is None:
        raise ValueError(f"el código {what} {value!r} no es [a-z][a-z0-9_]*")
    return value


def balance_figure_scope(code: str, *, period: str | None = None, until: str | None = None, dump: str | None = None) -> dict[str, str]:
    """El ámbito de una cifra del balance ``code``: ``{"balance": código}`` y, si se dan, el periodo (``period``) **o** el acumulado hasta él (``until``) —no los dos— y el destino
    (``dump``, ``DMP-nnn``). :class:`ValueError` si un código no es ``[a-z][a-z0-9_]*`` (el del destino, ``DMP-nnn``) o se dan ``period`` y ``until`` a la vez (errores del programa)."""
    scope = {BALANCE_SCOPE_KEY: _scope_code(code, "del balance")}
    if period is not None and until is not None:
        raise ValueError("una cifra del balance es de un periodo o del acumulado hasta él, no de los dos")
    if period is not None:
        scope[BALANCE_PERIOD_SCOPE_KEY] = _scope_code(period, "del periodo")
    if until is not None:
        scope[BALANCE_UNTIL_SCOPE_KEY] = _scope_code(until, "del periodo")
    if dump is not None:
        if not isinstance(dump, str) or _DUMP_CODE.fullmatch(dump) is None:
            raise ValueError(f"el código del destino {dump!r} no es DMP-nnn")
        scope[BALANCE_DUMP_SCOPE_KEY] = dump
    return scope


def _balance_value(figure: FigureDef, value: object) -> float:
    """``value`` como real finito (``ValueError`` si no lo es: no se registra una cifra NaN ni infinita) y, salvo que la cifra admita negativos, no negativo."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"la cifra «{figure.key}» es un número, no {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"la cifra «{figure.key}» no es un número finito: {value!r} (no se registra una cifra NaN ni infinita)")
    if number < 0.0 and not figure.allow_negative:
        raise ValueError(f"la cifra «{figure.key}» no admite un valor negativo: {value!r}")
    return number


def balance_figures(code: str, values: Mapping[str, float | None], *, period: str | None = None, until: str | None = None) -> tuple[FigureSpec, ...]:
    """Las cifras CALCULADO de un periodo (``period``) o del acumulado hasta él (``until``) del balance ``code`` (RF-031-19), con el ámbito de :func:`balance_figure_scope`, en el orden de
    :data:`BALANCE_FIGURES` y con su unidad: ``values`` da cada una por su clave (las doce de cada periodo, ninguna de más ni de menos: **lo colocado por destino** es de
    :func:`balance_placed_figures`). Una que no existe (``None``: sin destinos cerrados no hay capacidad cerrada sin usar) no se registra. :class:`ValueError` si no se da el periodo ni el
    acumulado, falta o sobra una clave, o un valor no es un real finito (ni negativo, salvo la diferencia)."""
    if period is None and until is None:
        raise ValueError("las cifras del balance son de un periodo o del acumulado hasta él: falta uno")
    scope = balance_figure_scope(code, period=period, until=until)
    declared = {figure.key: figure for figure in BALANCE_FIGURES if figure.key != "res.bal_placed_m3"}
    if not isinstance(values, Mapping):
        raise ValueError(f"las cifras del balance son un diccionario, no {values!r}")
    extra = sorted(str(key) for key in values if key not in declared)
    if extra:
        raise ValueError(f"{', '.join(extra)} no son cifras de un periodo del balance: son {', '.join(declared)}")
    missing = [key for key in declared if key not in values]
    if missing:
        raise ValueError(f"faltan las cifras del balance «{code}»: {', '.join(missing)} (las que no existen se dan como None)")
    return tuple(FigureSpec(key, _balance_value(figure, values[key]), figure.unit, scope=scope)
                 for key, figure in declared.items() if values[key] is not None)


def balance_placed_figures(code: str, placed: Mapping[str, float], *, period: str | None = None, until: str | None = None) -> tuple[FigureSpec, ...]:
    """Lo colocado (``res.bal_placed_m3``) en cada destino de ``placed`` (``{"DMP-001": m³, …}``, en su orden) en un periodo o hasta él, con el ámbito del balance y el código del destino en
    ``dump``. :class:`ValueError` si no se da el periodo ni el acumulado, un código no es ``DMP-nnn`` o un valor no es un real finito no negativo."""
    if period is None and until is None:
        raise ValueError("lo colocado por destino es de un periodo o del acumulado hasta él: falta uno")
    figure = next(item for item in BALANCE_FIGURES if item.key == "res.bal_placed_m3")
    return tuple(FigureSpec(figure.key, _balance_value(figure, value), figure.unit, scope=balance_figure_scope(code, period=period, until=until, dump=dump))
                 for dump, value in placed.items())


# --- La verificación por recinto (spec 012) ----------------------------------------------------

VERIFY = "res.verify_constraints"
"""La operación de **versión** de la verificación: se repite sola y se reproduce con
:data:`FIGURE_TOLERANCE` (10⁻⁹ relativo, D-37 de la 012)."""
VERIFY_COMMAND = "geoblender.res_verify_constraints"
"""La orden del catálogo que la lanza."""
VERIFY_PHASE = "verify"
"""La fase de sus pasos (``Progress.phase``)."""
VERIFY_MIN_THICKNESS = "res.verify.min_thickness_m"
"""El espesor mínimo de verificación (m): la diferencia que no pasa de él no cuenta (D-6)."""
_VERIFY_D6 = ("Spec 012, D-6: 0,02 m, el umbral de la verificación por recinto (tolerancia 0 por "
              "encima de él); propuesta de la spec, sin confirmar")
VERIFY_MIN_THICKNESS_DEF = ParamDef(
    VERIFY_MIN_THICKNESS, "float", "m", 0.02, 0.0, 10.0, ("RF-012-21",), _VERIFY_D6,
    label_msgid="Minimum thickness of the compliance check")
VERIFY_DEFINITIONS: tuple[ParamDef, ...] = (VERIFY_MIN_THICKNESS_DEF,)
"""Los parámetros de la verificación (los registra ``bl`` con los de ``res``)."""


def verify_operation_def(recompute: RecomputeFunction | None = None,
                         reproduce: ReproduceFunction | None = None) -> OperationDef:
    """El ``OperationDef`` de :data:`VERIFY` con las funciones de ``bl``."""
    return OperationDef(VERIFY, OP_VERSION, MODULE, "Compliance check by zone", True,
                        scope="version", commands=(VERIFY_COMMAND,), recompute=recompute,
                        reproduce=reproduce,
                        figure_tolerance=FIGURE_TOLERANCE if reproduce is not None else None)


VERIFY_FIGURES: tuple[FigureDef, ...] = (
    FigureDef("res.check_cut_m3", "m3", "Cut volume in the zone"),
    FigureDef("res.check_fill_m3", "m3", "Fill volume in the zone"),
    FigureDef("res.check_moved_area_m2", "m2", "Area with movement in the zone"),
    FigureDef("res.check_nodata_area_m2", "m2", "Area without data in the zone"),
    FigureDef("res.check_avoid_weighted_m3", "m3", "Weighted volume in the area to avoid"),
    FigureDef("res.check_stockpile_cut_m3", "m3", "Stockpile cut volume in the zone"),
)
"""Las cifras de la verificación (plan 012 §5.2.3; la del corte de acopios, de la 016, T30: solo con la base de los
acopios, en las zonas que cuentan el corte de terreno, RF-012-30)."""


# --- Lo que anota una operación al empezar ---------------------------------------------------


def _surface_use(ref: SurfaceRef, role: str, frozen: str | None) -> Use | None:
    """Lo que consume la superficie ``ref`` con el papel ``role``: un dato, lo congelado en la
    revisión ``frozen`` (la de la que parte la versión) o nada (una cota constante)."""
    if ref.dataset is not None:
        return Use(ref.dataset, role)
    if ref.frozen is not None:
        if frozen is None:
            raise ValueError(f"«{ref.shown}» está congelada: falta la revisión de la que parte "
                             "la versión (frozen)")
        return Use(ref.frozen, role, frozen=frozen)
    return None


def volume_inputs(request: VolumeRequest, *, scope: str | None = None,
                  frozen: str | None = None) -> tuple[Use, ...]:
    """Lo que consume la cubicación ``request`` (``Use``, RF-011-20; D-39), en su orden: la
    superficie de partida (``start``) y la final (``final``) —un dato, o lo congelado en la
    revisión ``frozen``; una cota constante no es una entrada—, la capa del ámbito ``scope`` (su
    nombre: obligatorio si la cubicación tiene ámbito), la de dominios y, con la columna, la
    columna (:data:`MATERIALS`) y la base y el espesor de cada unidad que los tiene como datos.
    ``ValueError`` si falta el nombre del ámbito o la revisión de lo congelado."""
    from .volumes import base_role, thickness_role  # al usarlo: habilitar no lo carga (T52 de la 031)
    found = [use for use in (_surface_use(request.start, START, frozen),
                             _surface_use(request.final, FINAL, frozen)) if use is not None]
    if request.scope is not None:
        if not isinstance(scope, str) or not scope.strip():
            raise ValueError(f"la cubicación «{request.name}» tiene ámbito: falta el nombre del "
                             "dato de su capa (scope)")
        found.append(Use(scope, SCOPE_ROLE))
    elif scope is not None:
        raise ValueError(f"la cubicación «{request.name}» no tiene ámbito: sobra «{scope}»")
    if request.domains is not None:
        found.append(Use(request.domains.layer, DOMAINS_ROLE))
    if request.column is not None:
        found.append(Use(MATERIALS, MATERIALS_ROLE))
        for unit in request.column.units:
            for ref, role in ((unit.base, base_role(unit.code)),
                              (unit.thickness, thickness_role(unit.code))):
                if ref is not None and ref.dataset is not None:
                    found.append(Use(ref.dataset, role))
    return tuple(found)


def volume_params(request: VolumeRequest) -> tuple[str, ...]:
    """Los parámetros que lee la cubicación ``request`` (RF-011-21: del proyecto): el espesor
    mínimo y, si reparte por unidades, el umbral de presencia de lo antrópico."""
    if request.column is None:
        return (MIN_THICKNESS,)
    return (MIN_THICKNESS, ANTHROPIC_PRESENCE)


def _surface_setting(ref: SurfaceRef) -> dict[str, Any]:
    if ref.dataset is not None:
        return {"dataset": ref.dataset}
    if ref.frozen is not None:
        return {"frozen": ref.frozen}
    return {"elevation_m": ref.elevation}


def volume_settings(request: VolumeRequest, *, scope: str | None = None) -> dict[str, Any]:
    """Los ajustes de la cubicación ``request`` (``gb_operation.settings``; JSON sin rutas): lo
    que la vuelve a pedir igual con sus entradas (el nombre, las superficies —el dato, lo
    congelado o la cota constante, m—, el ámbito, el campo de dominios, las rodajas —altura y
    anclaje o la lista de cotas, m—, si reparte por unidades, si escribe la rejilla y el factor
    de escala de la proyección que recibió, D-34)."""
    slices = request.slices
    return {
        "name": request.name,
        START: _surface_setting(request.start),
        FINAL: _surface_setting(request.final),
        "scope": scope,
        "domains_field": None if request.domains is None else request.domains.field,
        "bench_height_m": None if slices is None else slices.height_m,
        "bench_anchor_m": None if slices is None else slices.anchor_m,
        "bench_levels_m": None if slices is None or slices.levels is None
        else list(slices.levels),
        "units": request.column is not None,
        "difference_grid": request.difference_grid,
        "point_scale": request.point_scale,
    }


def _surface_ref(value: object, role: str) -> SurfaceRef:
    """La superficie ``role`` de los ajustes de una cubicación (:func:`_surface_setting`)."""
    if not isinstance(value, Mapping) or len(value) != 1:
        raise ValueError(f"los ajustes de la superficie «{role}» son el dato, lo congelado o la "
                         f"cota constante (uno), no {value!r}")
    ((kind, given),) = value.items()
    if kind == "dataset":
        return SurfaceRef(dataset=given)
    if kind == "frozen":
        return SurfaceRef(frozen=given)
    if kind == "elevation_m":
        return SurfaceRef(elevation=given)
    raise ValueError(f"los ajustes de la superficie «{role}» no dicen «{kind}»")


def settings_surface(settings: Mapping[str, Any], role: str) -> SurfaceRef:
    """La superficie ``role`` (:data:`START` o :data:`FINAL`) de los ajustes ``settings`` de una
    cubicación (:func:`volume_settings`): el dato, lo congelado o la cota constante (lo que
    dibuja la vista de su rejilla de diferencias, A15). ``ValueError`` si no la dicen."""
    return _surface_ref(settings.get(role), role)


def _slices(settings: Mapping[str, Any]) -> Slices | None:
    """Las rodajas de los ajustes de una cubicación (o ninguna)."""
    height, anchor = settings.get("bench_height_m"), settings.get("bench_anchor_m")
    levels = settings.get("bench_levels_m")
    if height is None and anchor is None and levels is None:
        return None
    return Slices(height, anchor, None if levels is None else tuple(levels))


def volume_request(settings: Mapping[str, Any], *,
                   column: MaterialColumn | None = None,
                   scope: Sequence[Polygon] | None = None,
                   domains: DomainLayer | None = None) -> VolumeRequest:
    """La cubicación que repiten los ajustes ``settings`` de una operación ``res.volume`` o
    ``res.difference`` (los de :func:`volume_settings`), con lo que consume y lee quien la
    repite (A12; RF-011-20): la columna ``column`` si reparte por unidades, el ámbito ``scope``
    si sus ajustes lo nombran y la capa de dominios ``domains`` si repartía por su campo (las
    capas de sus papeles :data:`SCOPE_ROLE` y :data:`DOMAINS_ROLE`, D-32: las vivas al
    recalcularla, ``reserves.store.recompute_run``; las congeladas al reproducirla,
    ``reserves.reproduce``). El espesor mínimo y el umbral de presencia no son ajustes: los de
    la operación (``reserves.store.volume_run``) o los congelados (``reserves.reproduce``).

    ``ValueError`` si los ajustes no son los de una cubicación o si la columna, el ámbito o la
    capa de dominios sobran o faltan (la capa, con el campo de sus ajustes)."""
    from .volumes import VolumeRequest  # al usarlo: habilitar no lo carga (T52 de la 031)
    if not isinstance(settings, Mapping):
        raise TypeError(f"los ajustes de una cubicación son un diccionario, no {settings!r}")
    name = settings.get("name")
    if not isinstance(name, str):
        raise ValueError(f"los ajustes de una cubicación llevan su nombre, no {name!r}")
    units = settings.get("units", False)
    if not isinstance(units, bool) or units != (column is not None):
        raise ValueError(f"la cubicación «{name}» {'' if units else 'no '}reparte por unidades: "
                         f"{'falta' if units else 'sobra'} la columna de materiales")
    if (settings.get("scope") is None) != (scope is None):
        raise ValueError(f"la cubicación «{name}» {'no ' if scope is not None else ''}tiene "
                         f"ámbito: {'sobra' if scope is not None else 'falta'} el de su capa")
    field = settings.get("domains_field")
    if (field is None) != (domains is None):
        raise ValueError(f"la cubicación «{name}» {'no ' if domains is not None else ''}reparte "
                         f"por dominios: {'sobra' if domains is not None else 'falta'} su capa")
    if domains is not None and domains.field != field:
        raise ValueError(f"la cubicación «{name}» reparte por «{field}», no por "
                         f"«{domains.field}»")
    grid = settings.get("difference_grid", False)
    return VolumeRequest(name, _surface_ref(settings.get(START), START),
                         _surface_ref(settings.get(FINAL), FINAL),
                         scope=None if scope is None else tuple(scope), domains=domains,
                         slices=_slices(settings), column=column, difference_grid=grid,
                         point_scale=settings.get("point_scale"),
                         scope_layer=str(settings.get("scope") or ""))


def tonnage_inputs(name: str) -> tuple[Use, ...]:
    """Lo que consume ``res.tonnage`` de la cubicación ``name`` (D-16): su tabla de volúmenes
    (``res_vol_<nombre>``, de la versión; papel ``volumes``) y la columna de materiales."""
    return (Use(dataset_name(VOLUMES, name), VOLUMES_ROLE), Use(MATERIALS, MATERIALS_ROLE))


def tonnage_settings(name: str) -> dict[str, Any]:
    """Los ajustes de ``res.tonnage`` de la cubicación ``name``: su nombre."""
    return {"name": name}


def stages_inputs(moments: Sequence[str], direct: str) -> tuple[Use, ...]:
    """Lo que consume ``res.stages`` (A13, D-33): la tabla de volúmenes (``res_vol_``, de la
    versión) de cada momento ``moments`` (sus nombres de cubicación, en su orden; papeles
    :func:`stage_role`) y la de la directa ``direct`` (:data:`DIRECT_ROLE`). ``ValueError`` si
    los nombres no valen (``reserves.stages.check_names``) o dos dan el mismo dato."""
    from .stages import check_names  # al usarlo: habilitar no lo carga (T52 de la 031)
    names, direct = check_names(moments, direct)
    found = [Use(dataset_name(VOLUMES, name), stage_role(position))
             for position, name in enumerate(names, start=1)]
    found.append(Use(dataset_name(VOLUMES, direct), DIRECT_ROLE))
    if len({use.item for use in found}) != len(found):
        raise ValueError(f"dos cubicaciones de los momentos son el mismo dato: "
                         f"{[use.item for use in found]}")
    return tuple(found)


def stages_params() -> tuple[str, ...]:
    """Los parámetros que lee ``res.stages``: la tolerancia de los momentos (del proyecto)."""
    return (STAGES_TOLERANCE,)


def stages_settings(name: str, moments: Sequence[str], direct: str) -> dict[str, Any]:
    """Los ajustes de ``res.stages``: su nombre, los momentos (en su orden) y la directa (los
    nombres de sus cubicaciones)."""
    from .stages import check_names  # al usarlo: habilitar no lo carga (T52 de la 031)
    names, direct = check_names(moments, direct)
    return {"name": name, "moments": list(names), "direct": direct}


PHASES_MARKS_ROLE = "marks"
"""El papel de la capa de marcas que consume ``res.phases`` en el modo ``rules``."""
PHASES_DRAWN_ROLE = "drawn"
"""El papel de la capa de fases dibujada que consume ``res.phases`` en el modo ``repair``."""
PHASES_ENCLOSURE_ROLE = "enclosure"
"""El papel de la capa de polígonos que hace de recinto de ``res.phases`` (sin ella, son las máscaras de la 012: sus propios papeles)."""
PHASES_LIMITS = "limits"
"""El recinto de ``res.phases`` cuando es el perímetro de actuación ∩ el límite legal compilados de la versión (en sus ajustes)."""
PHASES_LIMITS_ROLE = "limits"
"""El papel del dato de los polígonos compilados de las restricciones de la versión (``gis_mskg_``) que consume ``res.phases`` cuando su recinto es :data:`PHASES_LIMITS` (T28; como ``pit_limits``
de la 018, DIFF-018g): la geometría del recinto que **reproducir** necesita y que las tres entradas de las máscaras (clases, zonas e informe) no llevan."""


def phases_inputs(layer: str, mode: str, *, enclosure_layer: str | None = None, masks: Sequence[Use] = ()) -> tuple[Use, ...]:
    """Lo que consume ``res.phases`` (spec 022, T27; plan 022 §5.2.3; RF-022-25): la capa de marcas (papel :data:`PHASES_MARKS_ROLE`) o, en el modo ``repair``, la de fases dibujada
    (:data:`PHASES_DRAWN_ROLE`), y el recinto: la capa de polígonos que se eligió (:data:`PHASES_ENCLOSURE_ROLE`) o, sin ella, ``masks`` (las máscaras compiladas de la versión, con sus
    papeles, ``gis.masks.access.MaskSource.uses``). ``ValueError`` si el modo no es ``rules`` ni ``repair``, o si faltan a la vez la capa del recinto y las máscaras o sobran las dos."""
    if mode not in ("rules", "repair"):
        raise ValueError(f"se crean las fases con las marcas (rules) o reparando una capa (repair), no con {mode!r}")
    if (enclosure_layer is None) == (not masks):
        raise ValueError("el recinto de las fases es una capa de polígonos o las máscaras de la versión: una de las dos, no las dos ni ninguna")
    found = [Use(layer, PHASES_MARKS_ROLE if mode == "rules" else PHASES_DRAWN_ROLE)]
    found.extend([Use(enclosure_layer, PHASES_ENCLOSURE_ROLE)] if enclosure_layer is not None else masks)
    return tuple(found)


def phases_params(code: str) -> tuple[str, ...]:
    """Los parámetros que lee ``res.phases`` de la partición ``code`` (RF-022-02, RF-022-25): los seis valores de sus reglas (``res.phases.{code}.…``), todos de la versión. El umbral de informe
    (``res.phases.report_tol_m2``) no se lee: solo lo usa comprobar, que no es una operación. Los escribe antes de abrirla quien crea la partición (``reserves.phases_store``: la trampa
    de ``begin_operation`` de §2.1)."""
    return tuple(phase_key(code, param) for param in PhaseParam)


def phases_settings(*, code: str, name: str, mode: str, layer: str, enclosure: str, fields: Mapping[str, str | None], step_m: float, sha256: Mapping[str, str],
                    phases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Los ajustes de ``res.phases`` (``gb_operation.settings``; JSON sin rutas; spec 022, T27; plan 022 §5.2.3): lo que la vuelve a pedir igual con sus entradas —el ``code`` inmutable
    y el ``name`` de la partición, el ``mode``, la capa de marcas (``layer``) y la del recinto (``enclosure``: su nombre o :data:`PHASES_LIMITS`), los ``fields`` que eligió la persona (nombre,
    orden, papel, «cuenta», «es el resto» y área), el paso de la malla— y lo que **son datos de la operación**, no cifras: el hash de contenido de lo leído (``sha256``) y los cinco
    datos de cada fase (``phases``: nombre, orden, papel, «cuenta» y «es el resto»)."""
    return {"code": code, "name": name, "mode": mode, "layer": layer, "enclosure": enclosure, "fields": dict(fields), "step_m": step_m, "sha256": dict(sha256),
            "phases": [dict(item) for item in phases]}


ADVANCE_RESTORED_ROLE = "restored"
"""El papel de la superficie restaurada que consume ``res.advances`` (la de partida es :data:`~reserves.volumes.START`)."""
ADVANCE_FIXED_ROLE = "fixed_contours"
"""El papel de la capa de contornos fijados que consume ``res.advances`` (la propuesta editable ``res_apx_`` de otro plan, u otra capa de polígonos)."""
ADVANCE_GUIDE_ROLE = "advance_guide"
"""El papel de la capa de la guía de una rampa por guía de un avance (spec 032, T31; RF-032-21): una capa de líneas del proyecto que consume ``res.advances`` (su geometría y su hash;
editarla en QGIS deja el plan obsoleto). Varias capas de guías comparten el papel; se distinguen por su nombre."""
ADVANCE_GUIDE_SCOPE_KEY = "ramp"
"""La clave del ámbito de una cifra de una rampa por guía de un avance (spec 032, T31): el código de la rampa, con ``plan``, ``front`` y ``advance`` (el periodo)."""


def advance_final_role(front: str) -> str:
    """El papel de la superficie final del frente ``front`` (su código) entre las entradas de ``res.advances``: ``final_<frente>``."""
    return f"final_{front}"


def advance_fill_role(fill: str) -> str:
    """El papel de la superficie declarada del relleno o la escombrera ``fill`` (su código): ``fill_<relleno>``."""
    return f"fill_{fill}"


def advance_start_layer_role(front: str) -> str:
    """El papel de la capa de arranque del frente ``front`` (su código): ``front_start_<frente>``."""
    return f"front_start_{front}"


def advances_inputs(*, plan_tables: Sequence[Use], partition: str, surfaces: Mapping[str, str], front_layers: Mapping[str, str], contours: str | None = None,
                    column: MaterialColumn | None = None, guides: Sequence[str] = ()) -> tuple[Use, ...]:
    """Lo que consume ``res.advances`` (spec 022, T31; plan 022 §5.2.3; RF-022-25), en su orden, **cada dato con su papel** (uno que se repite con el mismo papel es un error de la 008): las tablas
    del plan (``plan_tables``, con sus papeles), la partición (``partition``: el dato ``res_phs_``, papel :data:`PHASES_ROLE`), las superficies (``surfaces``: por papel de ``reserves.advance_store`` ``start``,
    ``final:<frente>``, ``fill:<relleno>`` y ``restored`` → el nombre de su dato: papeles :data:`~reserves.volumes.START`, :func:`advance_final_role`, :func:`advance_fill_role` y
    :data:`ADVANCE_RESTORED_ROLE`), la capa de arranque de cada frente (``front_layers``: código del frente → el nombre de su capa; :func:`advance_start_layer_role`), los contornos fijados si los hay
    (:data:`ADVANCE_FIXED_ROLE`) y, con la columna de materiales, la columna (:data:`MATERIALS_ROLE`) y la base y el espesor de cada unidad que los tiene como datos
    (:func:`~reserves.volumes.base_role` y :func:`~reserves.volumes.thickness_role`, como la cubicación). **No** los parámetros ni los K (P-8): eso es :func:`advances_params`.
    Spec 032 (T31): ``guides``, las capas de las guías de las rampas por guía de sus avances (:data:`ADVANCE_GUIDE_ROLE`), al final.
    ``ValueError`` si una superficie tiene un papel que no conoce."""
    from .volumes import base_role, thickness_role  # al usarlo: habilitar no lo carga (T52 de la 031)
    found: list[Use] = list(plan_tables)
    found.append(Use(partition, PHASES_ROLE))
    for role, dataset in surfaces.items():
        kind, _colon, code = role.partition(":")
        if role == "start":
            used = START
        elif role == "restored":
            used = ADVANCE_RESTORED_ROLE
        elif kind == "final" and code:
            used = advance_final_role(code)
        elif kind == "fill" and code:
            used = advance_fill_role(code)
        else:
            raise ValueError(f"la superficie «{role}» de los avances no es de las conocidas (start, restored, final:<frente> y fill:<relleno>)")
        found.append(Use(dataset, used))
    for front, layer in front_layers.items():
        found.append(Use(layer, advance_start_layer_role(front)))
    if contours is not None:
        found.append(Use(contours, ADVANCE_FIXED_ROLE))
    if column is not None:
        found.append(Use(MATERIALS, MATERIALS_ROLE))
        for unit in column.units:
            for ref, role in ((unit.base, base_role(unit.code)), (unit.thickness, thickness_role(unit.code))):
                if ref is not None and ref.dataset is not None:
                    found.append(Use(ref.dataset, role))
    found.extend(Use(name, ADVANCE_GUIDE_ROLE) for name in dict.fromkeys(guides))
    return tuple(found)


def advances_params(keys: Sequence[str]) -> tuple[str, ...]:
    """Los parámetros que lee ``res.advances`` (spec 022, T31; RF-022-25): ``keys``, las claves de lo preparado (``reserves.advance_store.PreparedAdvances.keys``: los valores del plan, los de los
    perfiles de banco, el espesor mínimo, el umbral de presencia, la tolerancia de cara y de los momentos y, con la columna, las densidades y los porcentajes; **sin los K**, P-8). Los escribe
    antes de abrir la operación quien crea el plan (``reserves.advance_create``: la trampa de ``begin_operation`` de §2.1)."""
    return tuple(dict.fromkeys(keys))


def advances_settings(*, code: str, name: str, partition: str, start: str, restored: str | None, start_field: str | None, contours: str | None, contour_front_field: str,
                      contour_period_field: str, magnitude: str, sha256: Mapping[str, str], point_scale: float | None = None,
                      fixed: Sequence[Mapping[str, Any]] = (), ramp_names: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Los ajustes de ``res.advances`` (``gb_operation.settings``; JSON sin rutas; spec 022, T31): lo que la vuelve a pedir igual con sus entradas —el ``code`` inmutable del plan y su ``name``, el
    código de la ``partition`` de fases, la superficie de ``start`` y la ``restored`` (o ``None``), el campo ``start_field`` de las capas de arranque, la capa de ``contours`` fijados con sus dos campos, la
    ``magnitude`` (``t`` o ``m3``) en que se calibró— y el hash de contenido de todo lo leído (``sha256``: el plan, la partición, cada superficie, cada arranque, los contornos y la columna). Desde la
    T32, y solo si los hay, el factor de escala de la proyección con que se cubicó (``point_scale``: lo repiten el recálculo y la reproducción) y los avances **fijados a mano** sobre la propia capa
    propuesta (``fixed``: ``reserves.advance_recompute.fixed_settings``; son datos de la operación, no cifras: su geometría exacta). Desde la spec 032 (T31), y solo si los hay, el nombre
    libre de cada rampa por guía de sus avances (``ramp_names``, código → nombre: reproducir no tiene el proyecto)."""
    found: dict[str, Any] = {"code": code, "name": name, "partition": partition, "start": start, "restored": restored, "start_field": start_field, "contours": contours,
                             "contour_front_field": contour_front_field, "contour_period_field": contour_period_field, "magnitude": magnitude, "sha256": dict(sha256)}
    if point_scale is not None:
        found["point_scale"] = point_scale
    if fixed:
        found["fixed"] = [dict(item) for item in fixed]
    if ramp_names:
        found["ramp_names"] = dict(ramp_names)
    return found


def advance_guide_figures(plan: str, front: str, period: str, ramp: str, values: Mapping[str, float | int | None]) -> tuple[FigureSpec, ...]:
    """Las cifras CALCULADO de la rampa por guía ``ramp`` del frente ``front`` en el periodo ``period`` del plan ``plan`` (spec 032, T31; RF-032-19, 20 y 22): las de
    ``design.provenance.PIT_GUIDE_FIGURES`` (las de una rampa por guía de una corta: la misma definición, la misma unidad), en su orden, con el ámbito ``{"plan", "front", "advance",
    "ramp"}`` (el de las cifras de un avance, más el código de la rampa). ``values`` da cada una por su clave (todas; ``None`` la que no existe, que no se registra). ``ValueError`` si falta o
    sobra una, un código no es ``[a-z][a-z0-9_]*`` o un valor no es un real finito (ni negativo, salvo las cotas) o un recuento no es un entero."""
    from ..design.provenance import PIT_GUIDE_FIGURES  # al usarlo: la 022 sin rampas por guía no lo carga

    scope = {"plan": _scope_code(plan, "del plan"), "front": _scope_code(front, "del frente"), "advance": _scope_code(period, "del periodo"),
             ADVANCE_GUIDE_SCOPE_KEY: _scope_code(ramp, "de la rampa")}
    declared = {figure.key: figure for figure in PIT_GUIDE_FIGURES}
    if not isinstance(values, Mapping):
        raise ValueError(f"las cifras de una rampa por guía son un diccionario, no {values!r}")
    extra = sorted(str(key) for key in values if key not in declared)
    missing = [key for key in declared if key not in values]
    if extra or missing:
        raise ValueError(f"las cifras de la rampa «{ramp}»: sobran {', '.join(extra) or 'ninguna'} y faltan {', '.join(missing) or 'ninguna'}")
    found: list[FigureSpec] = []
    for key, figure in declared.items():
        value = values[key]
        if value is None:
            continue
        if figure.unit == "-":
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"la cifra «{key}» es un entero no negativo, no {value!r}")
            found.append(FigureSpec(key, value, figure.unit, scope=scope))
            continue
        number = _balance_value(figure, value)
        found.append(FigureSpec(key, number, figure.unit, scope=scope))
    return tuple(found)


def advance_tonnage_inputs(*, advances: str, plan_tables: Sequence[Use], start: str | None, fills: Mapping[str, str]) -> tuple[Use, ...]:
    """Lo que consume ``res.advance_tonnage`` (spec 022, T33; plan 022 §5.2.3; RF-022-20, 22 y 25; D-16 de la 011), en su orden, **cada dato con su papel**: la tabla de los avances (``advances``: el dato
    ``res_adv_``, papel :data:`ADVANCES_ROLE`, la salida de ``res.advances`` que esta operación pesa sin releer ninguna superficie), las tablas del plan (``plan_tables``, con sus papeles: la capacidad
    necesita los rellenos y los periodos), la superficie de partida (``start``, papel :data:`~reserves.volumes.START`) y cada superficie declarada de relleno o escombrera (``fills``: código del relleno → el
    nombre de su dato; :func:`advance_fill_role`) para medir su capacidad, y la columna de materiales (:data:`MATERIALS_ROLE`). **No** los parámetros (densidades, **K** y porcentajes: ``tonnage_params``,
    los de la 011), ni la partición, las superficies finales o la restaurada (eso es de ``res.advances``): cambiar un K deja obsoleta solo esta operación. Sin rellenos declarados no hace falta la partida.
    ``ValueError`` si hay rellenos y falta la partida."""
    found: list[Use] = [Use(advances, ADVANCES_ROLE), *plan_tables]
    if fills:
        if start is None:
            raise ValueError("la capacidad de unos rellenos se mide sobre la superficie de partida: falta su nombre (start)")
        found.append(Use(start, START))
        found.extend(Use(dataset, advance_fill_role(code)) for code, dataset in fills.items())
    found.append(Use(MATERIALS, MATERIALS_ROLE))
    return tuple(found)


def advance_tonnage_settings(*, code: str, name: str, start: str | None) -> dict[str, Any]:
    """Los ajustes de ``res.advance_tonnage`` (``gb_operation.settings``; JSON sin rutas; spec 022, T33): lo que la vuelve a pedir igual —el ``code`` inmutable del plan y su ``name`` (los de sus avances, de
    donde sale su tabla ``res_adv_``) y el nombre de la superficie de ``start`` (``None``: sin ella)—. Todo lo demás se lee de lo vivo al recalcular y de lo congelado al reproducir."""
    return {"code": code, "name": name, "start": start}


def tonnage_params(column: MaterialColumn) -> tuple[str, ...]:
    """Los parámetros que lee ``res.tonnage`` con la columna ``column`` (RF-011-21, D-11): de
    arriba abajo, la densidad y el K de cada unidad que no es compuesta y, de cada componente de
    una compuesta, la densidad, el K y su porcentaje."""
    found: list[str] = []
    for unit in column.units:
        if unit.kind is not Kind.COMPOUND:
            found += [density_key(unit.code), swell_key(unit.code)]
            continue
        for component in unit.components:
            found += [density_key(unit.code, component.code),
                      swell_key(unit.code, component.code),
                      percent_key(unit.code, component.code)]
    return tuple(found)
