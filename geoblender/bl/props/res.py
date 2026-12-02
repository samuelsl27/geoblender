# SPDX-License-Identifier: GPL-3.0-or-later
"""Las propiedades de la cubicación (spec 011, T19 y T20; RF-011-06, RF-011-11, RF-011-15,
RF-011-23; plan 011 §5.1, §5.2.4, §5.5, D-12, D-18).

``WindowManager.geoblender_res_panels`` (:class:`GEOBLENDER_PG_res_panels`) guarda lo que
dibujan N ▸ Proyecto ▸ Cubicaciones, la ventana de una cubicación y la de Materiales y
densidades…: las cubicaciones de la versión activa ya leídas (nombre, revisión, «vigente» o «en
curso», obsoleta), la elegida, sus filas ya presentadas con sus filtros (dominio, rodaja, unidad)
y la columna de materiales en edición. Es una **vista** que se regenera desde el proyecto, nunca
la fuente (nada se lee al dibujar, como la 008 y la 010); vive en ``WindowManager``, que Blender
no guarda en el ``.blend``.

**La columna en edición** (T20; RF-011-11, D-12): :attr:`GEOBLENDER_PG_res_panels.units`, las
unidades de arriba abajo (:class:`GEOBLENDER_PG_res_unit`: su código, D-18, vacío hasta que se
guarda por primera vez; su nombre, clase, papel, estado, base y rejilla de espesores; una
compuesta, sus componentes, :class:`GEOBLENDER_PG_res_component`), las rejillas del proyecto que
se pueden elegir como base o espesor (:attr:`~GEOBLENDER_PG_res_panels.surfaces`, por nombre de
dato) y, ya presentados, la densidad, el K y el porcentaje de cada una con su tipo y su ámbito
(«V01: 1,25 [HIP] · proyecto: sin valor [HIP] sin confirmar») y el umbral de presencia de lo
antrópico. Lo que se edita no se escribe hasta «Guardar la columna» (``bl.ops.res``). Una unidad
nueva nace natural e «In situ»; al elegir la clase «Antrópica» su estado pasa a «Suelto» (spec
016, T52: un acopio no está in situ y se pesaría con V·ρ en vez de V·ρ/K).
:class:`GEOBLENDER_PG_res_percent` es una fila del diálogo «Porcentajes…».

**Las cubicaciones de la versión activa** (T24; RF-011-18, RF-011-19, RF-011-23):
:attr:`~GEOBLENDER_PG_res_panels.cubications` (:class:`GEOBLENDER_PG_res_cubication`: su nombre,
si reparte por unidades y si tiene toneladas), la elegida
(:attr:`~GEOBLENDER_PG_res_panels.cubication`, su nombre) y el filtro de datos de su tabla
(:attr:`~GEOBLENDER_PG_res_panels.quantities`: todos o las relaciones, D-35).
:class:`GEOBLENDER_PG_res_moment` es un momento de «Por momentos de extracción…» (su nombre) y
:class:`GEOBLENDER_PG_res_moment_choice`, una fila de su diálogo (una cubicación y si es momento).

**La ventana de la cubicación** (T25; RF-011-23, D-37): de cada cubicación, también su revisión,
cómo se lee («V01.r1 en curso», «V01 vigente: r1») y si está obsoleta; la elegida en la lista
(:attr:`~GEOBLENDER_PG_res_panels.cubication_index`: elegirla lee su tabla), sus filas ya
presentadas (:class:`GEOBLENDER_PG_res_row`, como mucho las que caben, con cuántas más hay) con
sus filtros (dominio, banco y unidad: enumerados dinámicos de lo leído, con «cualquiera» y «el
total», :data:`FILTER_TOTAL`, el de por defecto; cambiar un filtro solo vuelve a filtrar lo
leído) y lo que dice de ella (:class:`GEOBLENDER_PG_res_line`: su revisión, cada operación con
sus marcas, el factor combinado y los parámetros que leyó).

Ninguna propiedad es una coordenada ni una cota en ``FloatProperty`` (ADR-0005; la cota
constante de una base, en ``StringProperty``: ``docs/trampas.md`` §1). Las propiedades de las
filas no tienen nombre ni descripción: las dibuja la ventana con sus textos.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

WINDOW_MANAGER_PROPERTY = "geoblender_res_panels"
"""El nombre de la propiedad de ``WindowManager`` (la usan los paneles de la cubicación)."""
_STATIC: set[str] = set()  # ni animable ni nada más

KIND_ANTHROPIC = "ANTHROPIC"
KIND_ITEMS = [
    ("NATURAL", "Natural", ""),
    (KIND_ANTHROPIC, "Anthropic", ""),
    ("COMPOUND", "Compound", ""),
]
"""La clase de una unidad (``reserves.materials.Kind``, en mayúsculas)."""
ROLE_NONE = "NONE"
"""El papel aún sin elegir (una unidad nueva: la columna no se guarda sin él)."""
ROLE_ITEMS = [
    (ROLE_NONE, "Not chosen", ""),
    ("USEFUL", "Useful", ""),
    ("WASTE", "Waste", ""),
]
"""El papel de una unidad o de un componente (``reserves.materials.Role``, en mayúsculas)."""
STATE_IN_SITU = "IN_SITU"
STATE_LOOSE = "LOOSE"
STATE_ITEMS = [
    (STATE_IN_SITU, "In situ", ""),
    (STATE_LOOSE, "Loose", ""),
]
"""El estado de una unidad (``reserves.materials.State``, en mayúsculas)."""
BASE_SURFACE = "SURFACE"
BASE_ELEVATION = "ELEVATION"
BASE_ITEMS = [
    (BASE_SURFACE, "Surface", ""),
    (BASE_ELEVATION, "Constant elevation", ""),
]
"""De qué es la base de una unidad (D-24): una rejilla del proyecto o una cota constante."""
QUANTITIES_ALL = "ALL"
QUANTITIES_RATIOS = "RATIOS"
QUANTITY_ITEMS = [
    (QUANTITIES_ALL, "All the data", ""),
    (QUANTITIES_RATIOS, "Waste to useful ratios", ""),
]
"""El filtro de datos de la tabla de la cubicación elegida (T24, D-35): todos o solo las
relaciones (``reserves.table.RATIO_QUANTITIES``), el que pone «Ratios…»."""


class GEOBLENDER_PG_res_surface(bpy.types.PropertyGroup):
    """Una rejilla del proyecto que se puede elegir como base o espesor (``name``: su nombre
    de dato, ``gis_dtm_…``)."""


class GEOBLENDER_PG_res_component(bpy.types.PropertyGroup):
    """Un componente de una unidad compuesta en edición (``name``: su nombre visible)."""

    code: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    saved: BoolProperty(options=_STATIC)  # type: ignore[valid-type]
    role: EnumProperty(items=ROLE_ITEMS, default=ROLE_NONE,  # type: ignore[valid-type]
                       options=_STATIC)
    density: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    swell: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    percent: StringProperty(options=_STATIC)  # type: ignore[valid-type]


def _kind_chosen(unit: Any, _context: object) -> None:
    """Se eligió la clase de una unidad de la columna en edición: la antrópica (un acopio) no
    está in situ, y con el estado por defecto («In situ») se pesaría con V·ρ en vez de V·ρ/K
    (RF-011-16), así que pasa a «Suelto» (spec 016, T52; «Para Samuel», 6).

    Solo si estaba en el de por defecto: lo que la persona haya elegido se respeta, y una
    unidad leída del proyecto conserva su estado (``bl.ui.res_panels._set_unit`` pone la clase
    antes que el estado). Cambiar a otra clase no toca el estado."""
    if unit.kind == KIND_ANTHROPIC and unit.state == STATE_IN_SITU:
        unit.state = STATE_LOOSE


class GEOBLENDER_PG_res_unit(bpy.types.PropertyGroup):
    """Una unidad de la columna en edición (``name``: su nombre visible; véase el módulo).

    Una unidad nueva nace natural e «In situ»; al elegir la clase «Antrópica» (:func:`_kind_chosen`)
    su estado pasa a «Suelto»."""

    code: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    saved: BoolProperty(options=_STATIC)  # type: ignore[valid-type]
    kind: EnumProperty(items=KIND_ITEMS, default="NATURAL",  # type: ignore[valid-type]
                       options=_STATIC, update=_kind_chosen)
    role: EnumProperty(items=ROLE_ITEMS, default=ROLE_NONE,  # type: ignore[valid-type]
                       options=_STATIC)
    state: EnumProperty(items=STATE_ITEMS, default=STATE_IN_SITU,  # type: ignore[valid-type]
                        options=_STATIC)
    base_kind: EnumProperty(items=BASE_ITEMS, default=BASE_SURFACE,  # type: ignore[valid-type]
                            options=_STATIC)
    base_dataset: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    base_elevation: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    thickness_dataset: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    components: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_component, options=_STATIC,
    )
    component_index: IntProperty(options=_STATIC)  # type: ignore[valid-type]
    density: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    swell: StringProperty(options=_STATIC)  # type: ignore[valid-type]


class GEOBLENDER_PG_res_percent(bpy.types.PropertyGroup):
    """El porcentaje de un componente en el diálogo «Porcentajes…» (``name``: el del
    componente; ``value``, lo tecleado)."""

    code: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    value: StringProperty(options=_STATIC)  # type: ignore[valid-type]


class GEOBLENDER_PG_res_moment(bpy.types.PropertyGroup):
    """Un momento de «Por momentos de extracción…» (T24; ``name``: el nombre de su cubicación;
    desde un guion, ``moments=[{"name": …}, …]``: Blender pide todas las propiedades de cada
    elemento, así que no tiene más)."""


class GEOBLENDER_PG_res_moment_choice(bpy.types.PropertyGroup):
    """Una cubicación de la versión activa en el diálogo «Por momentos de extracción…» (T24;
    ``name``: su nombre; ``chosen``: si es uno de los momentos)."""

    chosen: BoolProperty(default=False, options=_STATIC)  # type: ignore[valid-type]


class GEOBLENDER_PG_res_cubication(bpy.types.PropertyGroup):
    """Una cubicación de la versión activa ya leída (T24; ``name``: su nombre; si reparte por
    unidades y si tiene su tabla de toneladas) y, ya presentado (T25), su revisión («V01.r1»),
    cómo se lee («V01.r1 en curso», «V01 vigente: r1»…) y si está obsoleta; ``stages``, si es
    una cubicación por momentos (T38)."""

    units: BoolProperty(options=_STATIC)  # type: ignore[valid-type]
    tonnage: BoolProperty(options=_STATIC)  # type: ignore[valid-type]
    stages: BoolProperty(options=_STATIC)  # type: ignore[valid-type]
    revision: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    status: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    stale: BoolProperty(options=_STATIC)  # type: ignore[valid-type]


class GEOBLENDER_PG_res_row(bpy.types.PropertyGroup):
    """Una fila de la tabla de la cubicación elegida, ya presentada (T25; RF-011-23): el nombre
    de su dato (``name``) y su clave (``quantity``), su ámbito («Fase 2 · [100,5; 101,5) m ·
    Capa útil»; vacío, el total), su valor con su unidad, la insignia de su tipo («[CAL]»), las
    marcas de su operación («depende de una hipótesis»…) y sus notas («sin densidad»…)."""

    quantity: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    scope: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    value: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    badge: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    marks: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    notes: StringProperty(options=_STATIC)  # type: ignore[valid-type]


class GEOBLENDER_PG_res_line(bpy.types.PropertyGroup):
    """Una línea de lo que dice la ventana de la cubicación elegida, ya presentada (T25;
    ``name``: su texto; en alerta, una marca o «obsoleta»)."""

    alert: BoolProperty(options=_STATIC)  # type: ignore[valid-type]


class GEOBLENDER_PG_res_plan_item(bpy.types.PropertyGroup):
    """Una fila de las listas del panel «Plan de avances» (spec 022, T42; RF-022-08, 10, 15), ya presentada: ``name`` es el nombre que le dio la persona, ``code`` su código inmutable
    (nunca se enseña), ``detail`` lo que dice la fila en una línea («por duración · 5,00 años»), ``info`` todo lo de la fila elegida (una línea por dato) y ``alert``, si falta algo."""

    code: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    detail: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    info: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    alert: BoolProperty(options=_STATIC)  # type: ignore[valid-type]
    lacking: StringProperty(options=_STATIC)  # type: ignore[valid-type]


class GEOBLENDER_PG_res_plan_pick(bpy.types.PropertyGroup):
    """Una fase en el dominio de un frente, en su diálogo (T42): ``name`` es la fase y ``chosen`` si entra en el dominio. Una sola propiedad más que el nombre: desde un guion,
    ``domain=[{"name": …, "chosen": …}, …]`` (Blender pide todas las propiedades de cada elemento)."""

    chosen: BoolProperty(default=False, options=_STATIC)  # type: ignore[valid-type]


class GEOBLENDER_PG_res_plan_share(bpy.types.PropertyGroup):
    """El reparto de un frente en un periodo, en el diálogo del periodo (T42): ``name`` es el frente y ``value``, el reparto (%) tecleado, como texto (regla 4 de ``AGENTS.md``: ningún decimal en
    ``FloatProperty``). Desde un guion, ``shares=[{"name": …, "value": …}, …]``."""

    value: StringProperty(options=_STATIC)  # type: ignore[valid-type]


class GEOBLENDER_PG_des_fill_pick(bpy.types.PropertyGroup):
    """Un destino en el diálogo de los destinos abiertos de un periodo (spec 031, T30): ``name`` es el destino tal como lo nombró la persona, ``code`` su código (nunca se enseña) y ``chosen`` si está abierto
    en el periodo. Desde un guion, ``dumps=[{"name": …, "code": …, "chosen": …}, …]`` (Blender pide todas las propiedades de cada elemento)."""

    code: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    chosen: BoolProperty(default=False, options=_STATIC)  # type: ignore[valid-type]


ORIGIN_KIND_ITEMS = [
    ("ASSUMPTION", "Assumption", "The values you write are an assumption: they have no default value and you declare them"),
    ("ADOPTED", "Adopted", "The values you write are adopted from a source you name"),
]
"""El tipo con que se declaran los valores que escribe el panel del plan (D-4 a D-7: ``reserves.plan_store.DECLARED_KINDS``); el seguro es la hipótesis (UI-21)."""


def _plan_chosen(_view: object, _context: object) -> None:
    """Se eligió otro plan en la lista del panel (T42): se leen sus periodos, frentes y rellenos."""
    from ..ui import plan_panels  # al usarlo: bl/ui importa bl/props

    plan_panels.plan_chosen()


def _section_opened(name: str) -> Callable[[object, object], None]:
    """La función ``update`` del pliegue ``name`` del panel del plan (T59; H3-2): al abrirlo se cierran los demás (una sola sección abierta: el panel cabe en la ventana)."""

    def update(view: object, _context: object) -> None:
        from ..ui import plan_panels  # al usarlo: bl/ui importa bl/props

        plan_panels.section_opened(view, name)

    return update


def _fills_plan_chosen(_view: object, _context: object) -> None:
    """Se eligió otro plan del balance en la lista del panel «Rellenos y escombreras» (spec 031, T30): se leen sus periodos y su balance."""
    from ..ui import dump_panels  # al usarlo: bl/ui importa bl/props

    dump_panels.fills_plan_chosen()


def _fills_section_opened(name: str) -> Callable[[object, object], None]:
    """La función ``update`` del pliegue ``name`` del panel «Rellenos y escombreras» (T30): al abrirlo se cierran los demás (una sola sección abierta: el panel cabe en la ventana, UI-01)."""

    def update(view: object, _context: object) -> None:
        from ..ui import dump_panels  # al usarlo: bl/ui importa bl/props

        dump_panels.section_opened(view, name)

    return update


def _finding_filtered(_view: object, _context: object) -> None:
    """Cambió un filtro de la ventana de hallazgos del plan (T44): se vuelve a filtrar lo leído, sin leer el proyecto."""
    from ..ui import plan_findings  # al usarlo: bl/ui importa bl/props

    plan_findings.rows_filtered()


def _finding_kind_items(view: object, context: object) -> list[tuple[str, str, str, int]]:
    from ..ui import plan_findings  # al usarlo: bl/ui importa bl/props

    return plan_findings.kind_items(view, context)


def _finding_subject_items(view: object, context: object) -> list[tuple[str, str, str, int]]:
    from ..ui import plan_findings  # al usarlo: bl/ui importa bl/props

    return plan_findings.subject_items(view, context)


def _cubication_chosen(_view: object, _context: object) -> None:
    """Se eligió otra cubicación en la lista del panel: se lee su tabla (T25)."""
    from ..ui import res_panels  # al usarlo: bl/ui importa bl/props

    res_panels.cubication_chosen()


def _rows_filtered(_view: object, _context: object) -> None:
    """Cambió un filtro de la tabla: se vuelve a filtrar lo leído, sin leer el proyecto."""
    from ..ui import res_panels  # al usarlo: bl/ui importa bl/props

    res_panels.rows_filtered()


def _domain_items(view: object, context: object) -> list[tuple[str, str, str, int]]:
    from ..ui import res_panels  # al usarlo: bl/ui importa bl/props

    return res_panels.domain_filter_items(view, context)


def _bench_items(view: object, context: object) -> list[tuple[str, str, str, int]]:
    from ..ui import res_panels  # al usarlo: bl/ui importa bl/props

    return res_panels.bench_filter_items(view, context)


def _unit_items(view: object, context: object) -> list[tuple[str, str, str, int]]:
    from ..ui import res_panels  # al usarlo: bl/ui importa bl/props

    return res_panels.unit_filter_items(view, context)


FILTER_TOTAL = 1
"""El número del elemento «el total» de los filtros de la tabla (``bl.ui.res_panels``): el
elegido por defecto."""


class GEOBLENDER_PG_res_panels(bpy.types.PropertyGroup):
    """Lo que dibujan los paneles de la cubicación (una vista; véase el módulo)."""

    units: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_unit, options=_STATIC,
    )
    unit_index: IntProperty(options=_STATIC)  # type: ignore[valid-type]
    surfaces: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_surface, options=_STATIC,
    )
    presence: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    materials_project: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    cubications: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_cubication, options=_STATIC,
    )
    cubication: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    quantities: EnumProperty(items=QUANTITY_ITEMS,  # type: ignore[valid-type]
                             default=QUANTITIES_ALL, options=_STATIC, update=_rows_filtered,
                             name="Data", description="All the data or only the ratios")
    # La ventana de la cubicación (T25; RF-011-23).
    cubication_index: IntProperty(  # type: ignore[valid-type]
        default=-1, min=-1, options=_STATIC, update=_cubication_chosen, name="Cubication",
        description="Cubication of the active version whose table is shown",
    )
    domain_filter: EnumProperty(  # type: ignore[valid-type]
        items=_domain_items, default=FILTER_TOTAL, options=_STATIC, update=_rows_filtered,
        name="Domain", description="Only the rows of this domain",
    )
    bench_filter: EnumProperty(  # type: ignore[valid-type]
        items=_bench_items, default=FILTER_TOTAL, options=_STATIC, update=_rows_filtered,
        name="Bench", description="Only the rows of this bench",
    )
    unit_filter: EnumProperty(  # type: ignore[valid-type]
        items=_unit_items, default=FILTER_TOTAL, options=_STATIC, update=_rows_filtered,
        name="Unit", description="Only the rows of this unit (and its components)",
    )
    rows: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_row, options=_STATIC,
    )
    row_index: IntProperty(default=0, min=0, options=_STATIC)  # type: ignore[valid-type]
    rows_more: IntProperty(default=0, min=0, options=_STATIC)  # type: ignore[valid-type]
    rows_of: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    lines: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_line, options=_STATIC,
    )
    parameters: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_line, options=_STATIC,
    )
    # El panel «Plan de avances» (spec 022, T42; RF-022-08, 10, 15): lo ya leído de los planes del proyecto, de los periodos, frentes y rellenos del elegido y de sus cifras (con su tipo).
    plan_project: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    plan_version: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    plan_code: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    plans: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_plan_item, options=_STATIC,
    )
    plan_index: IntProperty(  # type: ignore[valid-type]
        default=-1, min=-1, options=_STATIC, update=_plan_chosen, name="Advances plan", description="Advances plan whose periods, fronts, fills and dumps are shown")
    plan_periods: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_plan_item, options=_STATIC,
    )
    period_index: IntProperty(default=0, min=0, options=_STATIC)  # type: ignore[valid-type]
    plan_fronts: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_plan_item, options=_STATIC,
    )
    front_index: IntProperty(default=0, min=0, options=_STATIC)  # type: ignore[valid-type]
    plan_fills: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_plan_item, options=_STATIC,
    )
    fill_index: IntProperty(default=0, min=0, options=_STATIC)  # type: ignore[valid-type]
    plan_values: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_line, options=_STATIC,
    )
    plan_advanced_values: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_line, options=_STATIC,
    )
    plan_notes: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_line, options=_STATIC,
    )
    show_plan_periods: BoolProperty(  # type: ignore[valid-type]
        default=True, options=_STATIC, update=_section_opened("show_plan_periods"), name="Periods", description="Show or hide the periods of the plan (only one section of the panel is open)")
    show_plan_fronts: BoolProperty(  # type: ignore[valid-type]
        default=False, options=_STATIC, update=_section_opened("show_plan_fronts"), name="Fronts", description="Show or hide the fronts of the plan (only one section of the panel is open)")
    show_plan_fills: BoolProperty(  # type: ignore[valid-type]
        default=False, options=_STATIC, update=_section_opened("show_plan_fills"), name="Fills and dumps",
        description="Show or hide the fills and dumps of the plan (only one section of the panel is open)")
    show_plan_figures: BoolProperty(  # type: ignore[valid-type]
        default=False, options=_STATIC, update=_section_opened("show_plan_figures"), name="Production and restoration",
        description="Show or hide the production and restoration figures of the plan (only one section of the panel is open)")
    show_plan_advanced: BoolProperty(  # type: ignore[valid-type]
        default=False, options=_STATIC, name="Advanced", description="Show or hide the figures that are rarely changed")
    show_plan_origin: BoolProperty(  # type: ignore[valid-type]
        default=False, options=_STATIC, name="Origin of the values", description="Show or hide the origin with which the values of the plan are declared")
    origin_kind: EnumProperty(  # type: ignore[valid-type]
        items=ORIGIN_KIND_ITEMS, default="ASSUMPTION", options=_STATIC, name="Type", description="Type of the values you write in the plan: assumption or adopted")
    origin_source: StringProperty(  # type: ignore[valid-type]
        options=_STATIC, name="Source", description="Document, standard, person or operation the values come from (empty: who decides)")
    origin_by: StringProperty(  # type: ignore[valid-type]
        options=_STATIC, name="Decided by", description="Who decides the values of the plan (empty: you)")
    origin_reason: StringProperty(  # type: ignore[valid-type]
        options=_STATIC, name="Reason", description="Why the plan has these values (recorded in its history)")
    # La ventana de hallazgos del plan (spec 022, T44; RF-022-30): las filas ya presentadas de lo que deja pasar el filtro (``name``: el tipo y de quién; ``code``: ``x;y;radio`` del lugar como texto, vacío si no
    # tiene; ``info``: sus líneas) y los dos filtros, enumerados dinámicos de lo leído (``bl.ui.plan_findings``).
    finding_rows: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_plan_item, options=_STATIC,
    )
    finding_index: IntProperty(default=0, min=0, options=_STATIC)  # type: ignore[valid-type]
    finding_kind: EnumProperty(  # type: ignore[valid-type]
        items=_finding_kind_items, default=0, options=_STATIC, update=_finding_filtered, name="Type", description="Only the findings of this type")
    finding_subject: EnumProperty(  # type: ignore[valid-type]
        items=_finding_subject_items, default=0, options=_STATIC, update=_finding_filtered, name="Phase or advance", description="Only the findings of this phase or this advance")

    # El panel «Rellenos y escombreras» (spec 031, T30; RF-031-22): lo ya leído de los destinos de la versión activa, de los planes del balance del proyecto, de los periodos del elegido y de su balance.
    fills_project: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    fills_version: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    fills_plan_code: StringProperty(options=_STATIC)  # type: ignore[valid-type]
    fills_plans: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_plan_item, options=_STATIC,
    )
    fills_plan_index: IntProperty(  # type: ignore[valid-type]
        default=-1, min=-1, options=_STATIC, update=_fills_plan_chosen, name="Balance plan", description="Plan of the earthworks balance whose periods are shown")
    fills_dumps: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_plan_item, options=_STATIC,
    )
    fills_dump_index: IntProperty(  # type: ignore[valid-type]
        default=0, min=0, options=_STATIC, name="Waste dump", description="Waste dump chosen in the list: its values are shown below, and «Edit…» and «Remove» act on it")
    fills_periods: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_plan_item, options=_STATIC,
    )
    fills_period_index: IntProperty(  # type: ignore[valid-type]
        default=0, min=0, options=_STATIC, name="Period", description="Period chosen in the list: its values are shown below, and «Edit…» and «Remove» act on it")
    fills_balance: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_res_line, options=_STATIC,
    )
    show_fills_dumps: BoolProperty(  # type: ignore[valid-type]
        default=True, options=_STATIC, update=_fills_section_opened("show_fills_dumps"), name="Waste dumps",
        description="Show or hide the waste dumps of the active version (only one section of the panel is open)")
    show_fills_periods: BoolProperty(  # type: ignore[valid-type]
        default=False, options=_STATIC, update=_fills_section_opened("show_fills_periods"), name="Periods",
        description="Show or hide the periods of the earthworks balance plan (only one section of the panel is open)")
    show_fills_balance: BoolProperty(  # type: ignore[valid-type]
        default=False, options=_STATIC, update=_fills_section_opened("show_fills_balance"), name="Balance",
        description="Show or hide the state of the earthworks balance of the plan (only one section of the panel is open)")


# En orden de registro: cada grupo, después de los que contiene.
classes: tuple[type, ...] = (GEOBLENDER_PG_res_surface, GEOBLENDER_PG_res_component,
                             GEOBLENDER_PG_res_unit, GEOBLENDER_PG_res_percent,
                             GEOBLENDER_PG_res_moment, GEOBLENDER_PG_res_moment_choice,
                             GEOBLENDER_PG_res_cubication, GEOBLENDER_PG_res_row,
                             GEOBLENDER_PG_res_line, GEOBLENDER_PG_res_plan_item,
                             GEOBLENDER_PG_res_plan_pick, GEOBLENDER_PG_res_plan_share, GEOBLENDER_PG_des_fill_pick, GEOBLENDER_PG_res_panels)


def register() -> None:
    """Pone ``WindowManager.geoblender_res_panels`` (las clases ya están registradas)."""
    setattr(bpy.types.WindowManager, WINDOW_MANAGER_PROPERTY,
            PointerProperty(type=GEOBLENDER_PG_res_panels, options=_STATIC))


def unregister() -> None:
    """Quita ``WindowManager.geoblender_res_panels`` (antes de desregistrar las clases); sin
    ella, nada."""
    if hasattr(bpy.types.WindowManager, WINDOW_MANAGER_PROPERTY):
        delattr(bpy.types.WindowManager, WINDOW_MANAGER_PROPERTY)
