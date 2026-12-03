# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que dice la vista previa de semillas, dominios y restricciones (spec 013; RF-013-03, UI-06;
plan 013 §5.1, §5.5 y D-29), sin escribir nada en el proyecto.

:func:`summarize_steps` prepara, por pasos y solo leyendo, el :class:`PreviewSummary` de un cálculo
en preparación: las máscaras de la versión activa (si están al día; **no las compila**, que escribe:
si faltan o están obsoletas lo dice), las semillas y el dominio de trabajo con sus magnitudes
(celdas y área de las semillas y del dominio, porcentaje del dominio con semilla, cotas mínima y
máxima, semillas fuera del dominio, celdas de la zona sin cota), los sectores que el dominio toca
con el estado de su búsqueda de intocables y el estado de las máscaras. Lleva también lo que dibuja
la vista (las máscaras con sus zonas, el conjunto de semillas con su dominio): la vista 3D de
``bl`` no vuelve a leer el proyecto.

Con un diseño de la cantera con dos superficies (spec 014, T12; RF-014-04; plan 014 §5.1 y §5.5),
:func:`quarry_summarize_steps` prepara además, también por pasos y solo leyendo, el
:class:`QuarryPreview`: el recinto excavable, la coronación, las zonas a sostener, los fondos, las
zonas a conservar que siembran los techos de conservación y los corredores (``design.quarry``),
con sus rejillas para la vista y sus notas. El techo mismo (una envolvente ascendente) no se
calcula aquí, como la vista previa de la 013 no calcula envolventes: se calcula al «Calcular».

Con una entidad de diseño (spec 015, T12; RF-015-03, RF-015-13; plan 015 §5.3.2), el resumen de
«Calcular» (:class:`PlatformSummary`) junta las cifras, los avisos y **lo que quedará obsoleto al
crearla** (:class:`Obsolete`, :func:`obsolete_notices`), y :func:`held_notices` dice qué restricción
impide mover unas celdas: la que declara otra entidad (código ``dec__…``), con esa entidad, o una
restricción normal, con su nombre. Sin proyecto: las funciones de este módulo reciben lo que ya se
leyó (``design.entity_store`` lo lee).

Con una **detección de acopios** (spec 016, T12; RF-016-04 a 08, RF-015-03; plan 016 §5.3.2), el resumen de «Calcular» es el
:class:`StockpileSummary`: cada acopio (:class:`StockpileLine`: plano, huella, volumen, espesor máximo y notas), las marcas
**rechazadas** con su caso y su lugar (:class:`RejectedLine`; no se registran), los candidatos (:class:`CandidateLine` y
:class:`CandidateCounts`, nunca una zona sin filtrar) y lo que quedará obsoleto al repetirla (:func:`stockpile_obsolete_notices`,
con el mismo :class:`Obsolete` de la 015). Lo arma ``design.stockpile_store.stockpile_summary`` (este módulo no importa
``design.stockpiles``). Los avisos de los acopios dicen la inclinación, el límite y el umbral a la centésima
(:data:`_CODE_DECIMALS`: por mensaje, sin cambiar los de la 013, la 014 y la 015).

Y **antes de calcular** (spec 015, T29; RF-015-26; plan 015 §5.5), :func:`entity_preview_steps` prepara, por
pasos y solo leyendo, el :class:`EntityPreview` de la plataforma que se está preparando (o de una que ya
está en la versión): su huella, su eje con su sentido (la abscisa 0 en el primer vértice), la cota de la
rasante en sus extremos, lo que se le apoya (las huellas de lo que se apoya en ella, con su nombre y su
volumen) y la zona que declarará si protege, con su resguardo. Un rechazo de la preparación (RF-015-08,
RF-015-09: los mismos mensajes que «Calcular») no es un error: es el aviso de la vista previa en lugar
del dibujo.

Y para la **016** (spec 016, T32; RF-016-23, RF-015-26; plan 016 §5.5), antes de calcular y solo leyendo,
:func:`stockpile_preview_steps` prepara el :class:`StockpilePreview` de una detección de acopios que se prepara —cada marca de su
capa con las celdas que leerá la detección, su margen y la marca ampliada por él (:class:`MarkPreview`)— y
:func:`buttress_preview_steps` el :class:`ButtressPreview` de un contrafuerte —su zona de coronación, las celdas de la geometría
de su capa, y la zona que declarará «sin corte» con su resguardo—. Son más ligeras que la preparación de «Calcular»: no leen la
superficie ni las máscaras (la detección de una versión las compilaría, y la vista previa no escribe), solo la capa y la rejilla del
proyecto; lo que de la capa rechazaría «Calcular» (campos, márgenes, marcas solapadas, la geometría que no está…) es el aviso en
lugar del dibujo, con el mismo texto.

Y para la **017** (spec 017, T28; RF-017-26, RF-015-26; plan 017 §5.5), :func:`road_preview_steps` prepara, también por pasos y solo leyendo, el :class:`RoadPreview` de una pista: **antes de
calcular**, su origen y su destino, **el pasillo de la ruta** (RF-017-09: los nodos de la red 2D de ``road_net`` cuya longitud mínima desde el origen más la que les queda hasta el destino no pasa
de la más corta más la holgura, con la malla de la ruta; ``design.road_store.preview_road_units``) y, en un destino por cota, su zona o, en «sobre un eje» y «eje 3D», la línea que sigue; **tras
calcular** (lo que dejó «Calcular»: :class:`RoadAsk` con su resultado) o de **una pista de la versión** (su eje por estaciones guardado), el eje con la flecha de su sentido, la rasante partida en
**tramos** (:func:`gradient_stretches`: cada uno con su pendiente media y su mayor paso, **coloreados según pd y pm**, :class:`GradientStatus`), los bordes de la sección (:func:`section_edges`) y lo que se
le apoya. Un rechazo de la preparación (el mismo que daría «Calcular») es el aviso en lugar del dibujo, como en la plataforma. Los nombres de las cifras de la rasante dicen ``gradient`` y no la palabra
inglesa de la ley del mineral (glosario §14); los textos siguen diciendo «rasante» y «pendiente».

Lo que dice son avisos y notas con código (:class:`Notice`, de ``design.messages``): el texto en
cada idioma sale de :meth:`Notice.text` y de :meth:`PreviewSummary.lines`, con la coma decimal y el
espacio fino de miles del español o el punto y la coma del inglés.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Generator, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

from typing import TYPE_CHECKING, Any

import numpy as np

from ..core.constraints.model import ConstraintType
from ..core.errors import GeoblenderError
from ..core.i18n import THIN_SPACE
from ..core.project.model import Progress
from ..core.provenance.figures import FigureSpec
from ..core.versions import read as versions_read
from ..gis.masks import access
from ..gis.masks.access import MaskSet, MaskState
from ..gis.masks.compile import STEP_BUDGET_S
from ..gis.store import StoreProject, load_features
from ..gis.vector import FeatureLayer
from .messages import DesignError, lookup, render
from .model import DECLARED_PREFIX, QuarryRequest, SeedKind, Zone, ZoneKind
from .seeds import DomainSet, SeedPlan, SeedSet, pace_progress, seed_units
from .surfaces import project_frame, read_surface
from .zones import constraint_cells, layer_cells

if TYPE_CHECKING:  # design.quarry importa design.report, que importa Notice de aquí
    from ..gis.grid import Grid
    from .quarry import ConserveZone, CorridorMap, FloorMap

__all__ = [
    "BodySummary",
    "ButtressPreview",
    "ButtressSummary",
    "CandidateCounts",
    "CandidateLine",
    "EntityEnd",
    "EntityPreview",
    "GradientStatus",
    "GradientStretch",
    "MarkPreview",
    "Named",
    "Notice",
    "Obsolete",
    "ObsoleteKind",
    "GUIDE_STATION_M",
    "GuideCells",
    "GuideMark",
    "PitArrow",
    "PitAsk",
    "PitGuideRamp",
    "PitLine",
    "PitPreview",
    "PitRampLine",
    "PitShape",
    "PitStart",
    "PitSummary",
    "PlatformSummary",
    "PreviewSummary",
    "QuarryPreview",
    "RejectedLine",
    "RemovalSummary",
    "RestingItem",
    "RestingLine",
    "RoadAsk",
    "RoadPoint",
    "RoadPreview",
    "RoadSummary",
    "SectorStatus",
    "StockpileLine",
    "StockpilePreview",
    "StockpileSummary",
    "pit_preview_steps",
    "buttress_preview_steps",
    "entity_preview_steps",
    "gradient_stretches",
    "fit_summary",
    "guard_zone_units",
    "held_notices",
    "limit_notices",
    "PIT_FINDING_LABELS",
    "finding_labels",
    "obsolete_names",
    "obsolete_notices",
    "quarry_summarize_steps",
    "road_preview_steps",
    "section_edges",
    "seed_notices",
    "stockpile_obsolete_notices",
    "stockpile_preview_steps",
    "summarize_steps",
    "zone_rings",
]

_HECTARE_M2 = 10_000.0
_DECIMALS = {"hectares": 1, "coverage": 1, "low": 1, "high": 1, "thickness": 3, "face": 2,
             "berm": 2, "step": 2, "drop": 3, "above": 3, "amount": 3, "start_level": 2,
             "end_level": 2, "gradient": 2}
"""Los decimales de los números que no son enteros (el área, entera o con uno). ``amount``: la
contrapendiente de una plataforma (spec 015, T09), que ronda la tolerancia de 0,1 m: con un decimal
«0,12 m» se leería «0,1 m», que no pasa de ella. ``start_level``, ``end_level`` y ``gradient``: la rasante
de la vista previa de una entidad (T29), al centímetro y a la centésima de por ciento."""


_CODE_DECIMALS: Mapping[str, Mapping[str, int]] = MappingProxyType({
    "des.stockpile_no_cells": MappingProxyType({"threshold": 2}),
    "des.stockpile_tilt_limited": MappingProxyType({"fitted": 2, "limit": 2, "quantile": 2}),
    "des.stockpile_item": MappingProxyType({"level": 2, "slope": 2}),
    "des.stockpile_candidate_item": MappingProxyType({"level": 2, "slope": 2}),
    "des.body_sections_large": MappingProxyType({"limit": 0}),
    "des.preview_buttress_crown": MappingProxyType({"crown": 2}),
    "des.preview_pit_calculated": MappingProxyType({"cut": 0}),
    "des.preview_pit_guide_calculated": MappingProxyType({"cut": 0, "fill": 0}),
    "des.removal_kept": MappingProxyType({"volume": 0}),
    "des.road_mean_gradient": MappingProxyType({"mean": 2, "limit": 2}),
    "des.propose_mean_gradient": MappingProxyType({"mean": 2, "limit": 2}),
    "des.road_axis3d_gradient": MappingProxyType({"limit": 2}),
    "des.road_axis3d_radius": MappingProxyType({"radius": 2, "minimum": 2}),
    "des.pit_ramp_gradient": MappingProxyType({"gradient": 2, "limit": 2}),
    "des.pit_ramp_mean_gradient": MappingProxyType({"mean": 2, "limit": 2}),
    "des.pit_ramp_radius_reduced": MappingProxyType({"radius": 2, "fitted": 2}),
    "des.pit_ramp_prolonged": MappingProxyType({"value": 2}),
    "des.road_start_level_followed": MappingProxyType({"old": 2, "new": 2}),
    "des.road_end_level_followed": MappingProxyType({"old": 2, "new": 2}),
    "des.preview_road_calculated": MappingProxyType({"limit": 2}),
    "des.preview_road_stored": MappingProxyType({"limit": 2}),
    "des.preview_propose_calculated": MappingProxyType({"limit": 2}),
    "des.preview_road_level_destination": MappingProxyType({"level": 2, "tolerance": 2}),
})
"""Los decimales de los números de **un mensaje concreto** (spec 016, T12), que mandan sobre :data:`_DECIMALS`: los avisos de
los acopios dicen una inclinación de 4,04° frente a un límite de 4° (``fitted``, ``limit``) y un umbral de huella de 0,25 m
(``threshold``) a la centésima; con el decimal de siempre se leerían «4,0° … 4,0°» y «0,2 m». Van **por código** y no por el
nombre del valor porque ``limit`` y ``threshold`` también son valores de los avisos de la 013, la 014 y la 015, que
conservan su decimal. Los de la pista (spec 017, T11): una pendiente media del 10,04 % frente a un límite del 10 % y un radio de
15,96 m frente a un mínimo de 16 m, que con un decimal se leerían «10,0 % … 10,0 %» y «16,0 m … 16,0 m». Y las cotas que una pista vuelve a tomar de su origen al recalcular (T24b: «de 112,00 m a 111,60 m»):
con un decimal, un cambio de 0,04 m se leería «de 112,0 m a 112,0 m»."""


def _number(value: float, decimals: int, language: str) -> str:
    """Un número en el formato de ``language`` (sin depender del idioma activo): en español, coma
    decimal y espacio fino de miles; en inglés, punto y comas."""
    text = f"{float(value):,.{decimals}f}"
    if language == "en":
        return text
    return text.translate(str.maketrans({",": THIN_SPACE, ".": ","}))


@dataclass(frozen=True, slots=True)
class Named:
    """El nombre de algo que no lo trae él mismo (spec 015, T51, H3-1: la capa de entidades o la declaración entre lo que
    queda obsoleto, que se nombraban por el identificador de su tipo): el ``code`` del mensaje del catálogo que lo dice,
    con sus ``values``. Va entre los elementos de una lista de un aviso y se escribe, entre « », al mostrarlo, en el idioma
    pedido."""

    code: str
    values: Mapping[str, object] = field(default_factory=dict)

    def text(self, language: str = "es") -> str:
        return f"«{render(self.code, language=language, **_shown(self.values, language))}»"


def _shown(values: Mapping[str, object], language: str, places: Mapping[str, int] | None = None
           ) -> dict[str, str]:
    """Los valores de un aviso ya escritos para una persona (``places``: los decimales propios de su mensaje, que mandan
    sobre los de siempre; :data:`_CODE_DECIMALS`)."""
    found: dict[str, str] = {}
    for name, value in values.items():
        if isinstance(value, bool):
            found[name] = str(value)
        elif isinstance(value, int):
            found[name] = _number(value, 0, language)
        elif isinstance(value, float):
            if places is not None and name in places:
                decimals = places[name]
            else:
                decimals = (0 if value.is_integer() else 1) if name == "area" else _DECIMALS.get(
                    name, 1)
            if name == "azimuth":  # una dirección: un 359,99999999999847° redondeado a 360,0° es el norte, «0,0°» (spec 016, T48, A-4)
                value = round(value, decimals) % 360.0
            found[name] = _number(value, decimals, language)
        elif isinstance(value, tuple | list):
            found[name] = ", ".join(item.text(language) if isinstance(item, Named) else str(item)
                                    for item in value)
        else:
            found[name] = str(value)
    return found


@dataclass(frozen=True, slots=True)
class Notice:
    """Un aviso o una nota de la vista previa: el ``code`` de ``design.messages`` y sus ``values``
    (sin escribir: los números llegan como números y se escriben al mostrarlos)."""

    code: str
    values: Mapping[str, object] = field(default_factory=dict)

    @property
    def severity(self) -> str:
        """``"note"`` o ``"warning"`` (los errores se lanzan, no se avisan)."""
        return lookup(self.code).severity

    def text(self, language: str = "es") -> str:
        """El texto del aviso en ``language`` (``"es"`` o ``"en"``): sus números, escritos para
        una persona, y, si el mensaje cuenta algo, el singular elegido con el número **sin
        escribir** (spec 014, T60: «en 1 zona», no «en 1 zonas»)."""
        message = lookup(self.code)
        number = self.values.get(message.count) if message.count else None
        return render(self.code, language=language, number=number,
                      **_shown(self.values, language, _CODE_DECIMALS.get(self.code)))


@dataclass(frozen=True, slots=True)
class SectorStatus:
    """Un sector de búsqueda con el estado que enseña la vista previa: si el dominio de trabajo lo
    toca (``touched``, D-15) y si su búsqueda de intocables está pendiente (``pending``)."""

    code: str
    name: str
    touched: bool
    pending: bool


@dataclass(frozen=True, slots=True, eq=False)
class PreviewSummary:
    """La vista previa de un cálculo (RF-013-03): la ``version`` (su código), el estado de sus
    máscaras (``masks_state``) y, solo si están al día, las máscaras (``masks``), las semillas
    con su dominio (``seeds``), los ``sectors`` con su estado y los ``notices`` en el orden en que
    se enseñan; sin máscaras al día no hay semillas ni dominio ni sectores, y se dice."""

    version: str
    masks_state: MaskState
    masks: MaskSet | None
    seeds: SeedSet | None
    sectors: tuple[SectorStatus, ...]
    notices: tuple[Notice, ...]

    @property
    def domain(self) -> DomainSet | None:
        """El dominio de trabajo, si lo hay."""
        return None if self.seeds is None else self.seeds.domain

    @property
    def coverage_pct(self) -> float | None:
        """El porcentaje del dominio de trabajo que tiene semilla (0 a 100), o ``None`` si no hay
        dominio o está vacío."""
        if self.seeds is None or self.seeds.domain.cells == 0:
            return None
        inside = self.seeds.cells - self.seeds.outside_domain
        return 100.0 * inside / self.seeds.domain.cells

    def lines(self, language: str = "es") -> tuple[str, ...]:
        """Todo lo que dice la vista previa, línea a línea, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices)

    def warnings(self, language: str = "es") -> tuple[str, ...]:
        """Solo los avisos, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices
                     if notice.severity == "warning")


def seed_notices(plan: SeedPlan, seeds: SeedSet) -> tuple[Notice, ...]:
    """Los avisos de unas semillas ya formadas de ``plan``: las que caen fuera del dominio de trabajo
    (se conservan, la envolvente las usa) y las celdas de la zona sin cota. Los comparten la vista
    previa y el cálculo (``design.steps``)."""
    found = []
    if seeds.outside_domain:
        found.append(Notice("des.seeds_outside_domain", {
            "cells": seeds.outside_domain, "area": seeds.outside_area_m2}))
    if seeds.nodata_cells:
        source = plan.seeds
        name = source.surface if SeedKind(source.kind) is SeedKind.SURFACE else source.grid
        found.append(Notice("des.seeds_without_data", {
            "cells": seeds.nodata_cells, "area": seeds.nodata_cells * seeds.geometry.cell_area,
            "surface": name or "—"}))
    return tuple(found)


def _notices(version: str, state: MaskState, plan: SeedPlan, masks: MaskSet | None,
             seeds: SeedSet | None) -> tuple[Notice, ...]:
    """Lo que dice el resumen, en orden: semillas, dominio, avisos de las semillas y de los
    sectores."""
    if state is not MaskState.CURRENT or masks is None or seeds is None:
        code = ("des.preview_masks_missing" if state is MaskState.MISSING
                else "des.preview_masks_stale")
        return (Notice(code, {"version": version}),)
    domain = seeds.domain
    hectares = domain.area_m2 / _HECTARE_M2
    found = []
    if seeds.cells:
        assert seeds.min_m is not None and seeds.max_m is not None
        found.append(Notice("des.preview_seeds", {
            "cells": seeds.cells, "area": seeds.area_m2, "low": seeds.min_m,
            "high": seeds.max_m, "hectares": hectares, "outside": seeds.outside_domain}))
    else:
        found.append(Notice("des.preview_seeds_none", {"hectares": hectares}))
    inside = seeds.cells - seeds.outside_domain
    if domain.cells:
        found.append(Notice("des.preview_domain", {
            "cells": domain.cells, "area": domain.area_m2,
            "coverage": 100.0 * inside / domain.cells}))
    else:
        found.append(Notice("des.preview_domain_empty"))
    found.append(Notice("des.preview_masks_current", {"version": version}))
    found.extend(seed_notices(plan, seeds))
    if domain.touched:
        found.append(Notice("des.preview_sectors",
                            {"sectors": tuple(sector.name for sector in domain.touched)}))
        found.extend(Notice("des.preview_sector_pending", {"sector": sector.name})
                     for sector in domain.touched if sector.code in masks.pending_sectors)
    if domain.sectors and domain.unassigned_cells:
        found.append(Notice("des.preview_unassigned", {
            "cells": domain.unassigned_cells, "area": domain.unassigned_area_m2}))
    return tuple(found)


def _statuses(masks: MaskSet, domain: DomainSet) -> tuple[SectorStatus, ...]:
    return tuple(SectorStatus(sector.code, sector.name, sector in domain.touched,
                              sector.code in masks.pending_sectors)
                 for sector in domain.sectors)


def _summary_units(project: StoreProject, plan: SeedPlan, version_uid: str
                   ) -> Generator[None, None, PreviewSummary]:
    state, _pending = access.mask_state(project, version_uid)
    with project.read() as conn:
        version = versions_read.version(conn, version_uid)
    assert version is not None  # mask_state ya lo comprobó
    yield
    masks: MaskSet | None = None
    seeds: SeedSet | None = None
    if state is MaskState.CURRENT:
        masks = yield from access.load_masks_steps(project, version.uid)
        seeds = yield from seed_units(project, plan, masks)
    notices = _notices(version.code, state, plan, masks, seeds)
    sectors = () if masks is None or seeds is None else _statuses(masks, seeds.domain)
    yield
    return PreviewSummary(version.code, state, masks, seeds, sectors, notices)


def summarize_steps(project: StoreProject, plan: SeedPlan, version_uid: str, *,
                    budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """El :class:`PreviewSummary` de ``plan`` (``plan.seeds`` y ``plan.domain``) para la versión
    activa ``version_uid`` (uid o código), por pasos de ``budget_s`` como mucho: el último
    ``Progress`` lleva el resumen. Solo lee: no compila las máscaras que falten ni escribe nada en
    el proyecto (RF-013-03). Rechaza (al avanzar) lo que rechazan las semillas y el dominio
    (``build_seeds_steps``); unas máscaras que no están al día no son un error: se dicen en el
    resumen."""
    return pace_progress(_summary_units(project, plan, version_uid), budget_s, phase="preview",
                         running="Preparando la vista previa…", finished="Vista previa lista",
                         total=10)


# --- La cantera con dos superficies (spec 014, T12; RF-014-04) ---------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class QuarryPreview:
    """La vista previa de un diseño de la cantera con dos superficies (RF-014-04): la ``version``
    (su código), el estado de sus máscaras (``masks_state``) y, solo si están al día, las máscaras
    (``masks``), la superficie de partida (``start``, m, float64), el recinto excavable (``area``,
    A1), la coronación (``crown``, el anillo exterior de A2), las zonas a sostener (``hold``,
    intocables y sin corte), los fondos (``floors``, A4, si se piden), las zonas a conservar que
    siembran los techos (``conserve``, A5) y los corredores (``corridors``, A6, si se piden),
    todas en la rejilla de las máscaras; y los ``notices`` en el orden en que se enseñan. Sin
    máscaras al día no hay nada de eso, y se dice."""

    version: str
    masks_state: MaskState
    masks: MaskSet | None
    start: np.ndarray | None
    area: np.ndarray | None
    crown: np.ndarray | None
    hold: np.ndarray | None
    floors: FloorMap | None
    conserve: tuple[ConserveZone, ...]
    corridors: CorridorMap | None
    notices: tuple[Notice, ...]

    def lines(self, language: str = "es") -> tuple[str, ...]:
        """Todo lo que dice la vista previa, línea a línea, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices)

    def warnings(self, language: str = "es") -> tuple[str, ...]:
        """Solo los avisos, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices
                     if notice.severity == "warning")


def _features(project: StoreProject, name: str) -> FeatureLayer:
    """La capa de entidades ``name`` del proyecto (solo lee); ``ValueError`` si no es una capa de
    entidades (``gis_fea_``)."""
    layer = load_features(project, name)
    if not isinstance(layer, FeatureLayer):
        raise ValueError(f"«{name}» no es una capa de entidades del proyecto (gis_fea_)")
    return layer


def _conserve_mask(project: StoreProject, masks: MaskSet, zone: Zone) -> np.ndarray:
    """Las celdas de una zona a conservar: una restricción de la 012 o una capa de polígonos."""
    kind = ZoneKind(zone.kind)
    if kind not in (ZoneKind.CONSTRAINT, ZoneKind.LAYER) or not zone.name:
        raise ValueError(f"una zona a conservar es una restricción o una capa con su nombre, no "
                         f"{zone!r}")
    if kind is ZoneKind.CONSTRAINT:
        return constraint_cells(masks, zone.name)
    return layer_cells(project, zone.name, masks.grid)


def _cells(mask: np.ndarray, cell_area: float) -> dict[str, object]:
    cells = int(np.count_nonzero(mask))
    return {"cells": cells, "area": cells * cell_area}


def _quarry_notices(ring_cells: int, area: np.ndarray, crown: np.ndarray, hold: np.ndarray,
                    floors: FloorMap | None, conserve: tuple[ConserveZone, ...],
                    corridors: CorridorMap | None, cell_area: float) -> list[Notice]:
    """Las notas de las piezas de la cantera, en el orden en que se enseñan."""
    cells = int(np.count_nonzero(area))
    found = [
        Notice("des.quarry_preview_area", {"cells": cells, "area": cells * cell_area,
                                           "hectares": cells * cell_area / _HECTARE_M2}),
        Notice("des.quarry_preview_crown", {"ring": ring_cells, **_cells(crown, cell_area)}),
        Notice("des.quarry_preview_hold", _cells(hold, cell_area)),
    ]
    if floors is not None:
        levels = floors.levels or (float("nan"),)
        found.append(Notice("des.quarry_preview_floors", {
            "layer": floors.layer, "field": floors.field, "polygons": len(floors.fids),
            "cells": sum(floors.cells), "area": floors.area_m2, "low": min(levels),
            "high": max(levels)}))
    if conserve:
        union = np.zeros(area.shape, dtype=bool)
        for zone in conserve:
            union |= zone.mask
        found.append(Notice("des.quarry_preview_ceilings", {
            "zones": tuple(zone.name for zone in conserve), **_cells(union, cell_area)}))
    if corridors is not None:
        found.append(Notice("des.quarry_preview_corridors", {
            "layer": corridors.floors.layer, "corridors": len(corridors.floors.fids),
            "cells": sum(corridors.floors.cells), "area": corridors.floors.area_m2,
            "length": float(sum(corridors.axes_m))}))
    return found


def _quarry_warnings(start: np.ndarray, floors: FloorMap | None,
                     conserve: tuple[ConserveZone, ...], corridors: CorridorMap | None,
                     cell_area: float) -> list[Notice]:
    """Los avisos que el cálculo dará de las capas, para verlos antes: los fondos y los
    corredores, que son fondos (RF-014-09; T42), por encima del terreno (RF-014-05: un solo aviso
    con el área de los dos, cada celda una vez), las zonas a conservar sin dato de terreno
    (RF-014-07) y los corredores más largos que su eje más su ancho (RF-014-10)."""
    from .quarry import floors_above_terrain  # al usarlo: quarry → report → preview

    found = []
    maps = [item for item in (floors, None if corridors is None else corridors.floors)
            if item is not None]
    if maps:
        above = floors_above_terrain(maps[0], start, *maps[1:])
        if above.cells:
            found.append(Notice("des.floor_above_terrain", {"area": above.area_m2}))
    blank = ~np.isfinite(start)
    for zone in conserve:
        nodata = int(np.count_nonzero(zone.mask & blank))
        if nodata:
            found.append(Notice("des.conserve_nodata", {"zone": zone.name,
                                                        "area": nodata * cell_area}))
    if corridors is not None:
        for fid, axis, length, width in zip(corridors.floors.fids, corridors.axes_m,
                                            corridors.lengths_m, corridors.widths_m,
                                            strict=True):
            if length > axis + width:
                found.append(Notice("des.corridor_too_long", {
                    "corridor": fid, "length": length, "axis": axis, "width": width}))
    return found


def _quarry_units(project: StoreProject, request: QuarryRequest, version_uid: str,
                  ring_cells: int) -> Generator[None, None, QuarryPreview]:
    from . import quarry  # al usarlo: quarry → report → preview (Notice)

    state, _pending = access.mask_state(project, version_uid)
    with project.read() as conn:
        version = versions_read.version(conn, version_uid)
    assert version is not None  # mask_state ya lo comprobó
    yield
    if state is not MaskState.CURRENT:
        code = ("des.preview_masks_missing" if state is MaskState.MISSING
                else "des.preview_masks_stale")
        return QuarryPreview(version.code, state, None, None, None, None, None, None, (), None,
                             (Notice(code, {"version": version.code}),))
    masks: MaskSet = yield from access.load_masks_steps(project, version.uid)
    start = read_surface(project, request.start, version_uid=version.uid,
                         expect=project_frame(project), role="superficie de partida").values
    yield
    geometry = masks.grid
    area = quarry.excavation_area(masks, start, version=version.code)
    crown = quarry.crown_ring(area, start, ring_cells)
    hold = quarry.hold_zones(masks)
    yield
    floors = None
    if request.floors is not None:
        floors = quarry.floor_map(_features(project, request.floors.layer), request.floors, start,
                                  geometry)
        yield
    conserve = []
    for zone in request.conserve:
        assert zone.name is not None  # _conserve_mask lo comprueba
        conserve.append(quarry.ConserveZone(zone.name, _conserve_mask(project, masks, zone)))
        yield
    corridors = None
    if request.corridors is not None:
        corridors = quarry.corridor_cells(_features(project, request.corridors.layer),
                                          request.corridors, geometry, start=start)
        yield
    cell_area = geometry.cell_area
    zones = tuple(conserve)
    notices = [Notice("des.preview_masks_current", {"version": version.code}),
               *_quarry_notices(ring_cells, area, crown, hold, floors, zones, corridors,
                                cell_area),
               *_quarry_warnings(start, floors, zones, corridors, cell_area)]
    return QuarryPreview(version.code, state, masks, start, area, crown, hold, floors, zones,
                         corridors, tuple(notices))


def quarry_summarize_steps(project: StoreProject, request: QuarryRequest, version_uid: str, *,
                           ring_cells: int, budget_s: float = STEP_BUDGET_S
                           ) -> Iterator[Progress]:
    """El :class:`QuarryPreview` de ``request`` (su superficie de partida, sus fondos, sus zonas a
    conservar y sus corredores) para la versión activa ``version_uid`` (uid o código), por pasos
    de ``budget_s`` como mucho: el último ``Progress`` lleva el resumen (RF-014-04). ``ring_cells``
    es el ancho del anillo de coronación (``des.quarry.crown_ring_cells``, el valor que resuelve
    quien llama, como lo leerá la operación). Solo lee: no compila las máscaras que falten ni
    escribe nada en el proyecto. Rechaza (al avanzar) lo que rechazan el recinto vacío
    (``des.quarry_area_empty``), el anillo fuera de rango, los fondos (``floor_map``) y los
    corredores (``corridor_cells``); unas máscaras que no están al día no son un error: se dicen
    en el resumen."""
    return pace_progress(_quarry_units(project, request, version_uid, ring_cells), budget_s,
                         phase="preview", running="Preparando la vista previa…",
                         finished="Vista previa lista", total=10)


# --- El resumen de una entidad de diseño (spec 015, T12; RF-015-03, RF-015-13) -----------------


class ObsoleteKind(StrEnum):
    """Por qué algo quedará obsoleto al crear una entidad (RF-015-03, RF-015-16): ``MASKS`` (las máscaras
    de la versión, porque la entidad que protege declara una restricción y se compilan de nuevo),
    ``CONSUMER`` (lo que usó esas máscaras, y lo que depende de ello), ``SUCCESSOR`` (la entidad que
    parte de la superficie donde se inserta la nueva y las que le siguen, RF-015-05) y ``DEPENDENT``
    (lo que dependía de la operación que sustituye la nueva)."""

    MASKS = "masks"
    CONSUMER = "consumer"
    SUCCESSOR = "successor"
    DEPENDENT = "dependent"


@dataclass(frozen=True, slots=True)
class Obsolete:
    """Algo que quedará obsoleto al crear la entidad: su ``kind``, su ``name`` (el de la operación o la
    entidad; el código de la versión en las máscaras), el tipo de su operación (``op_type``, vacío
    en una entidad sin calcular), su ``uid`` (de la operación; ``""`` si no la tiene) y, si la operación no
    trae su nombre en sus ajustes y ``name`` es el de su tipo, el ``label`` (spec 015, T51; H3-1): el código del
    mensaje de ``design.messages`` que la nombra para una persona («la capa de entidades de V01»)."""

    kind: ObsoleteKind
    name: str
    op_type: str = ""
    uid: str = ""
    label: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "kind", ObsoleteKind(self.kind))


SUMMARY_ITEMS = 10
"""Los nombres de lo que quedará obsoleto que enseña cada nota del resumen; el resto, un «…» (la
lista entera va en :attr:`PlatformSummary.obsolete`). No es una cifra minera: es lo que cabe en la
ventana."""

SUMMARY_PER_CODE = 3
"""Los avisos de cada código que enseña el diálogo de «Calcular» una pista, una propuesta del trazado o una accesibilidad (spec 017, T51; hallazgo H3-4 del H3: una rampa de 13 curvas daba un aviso de
radio por vértice y «Crear» quedaba debajo de lo visible); los demás, una línea con cuántos son (``des.summary_more``). No es una cifra minera: es lo que cabe en la ventana; el informe de la operación
los lleva todos."""
SUMMARY_ROWS = 32
"""Las filas de etiqueta, ya partidas al ancho del diálogo, que enseña como mucho el resumen de «Calcular» una pista, una propuesta o una accesibilidad (T51; H3-4). Sale de la ventana del H3, de
1001 px, con la fuente del diálogo a escala 1,0: una fila de etiqueta mide 20 px; entre una línea del resumen y la siguiente hay 5 px (``templatespace``, unas 14 líneas, 70 px); el título, los botones
y los márgenes del diálogo, unos 100 px; y se dejan **unos 190 px de holgura** para el título del resumen (que el diálogo dibuja también dentro, de una o dos filas), el campo del motivo de la media y lo
que un diálogo mide distinto de lo calculado: (1001 − 100 − 70 − 190) / 20 = 32 filas. Medidas con la fuente del diálogo, una línea de un aviso de radio ocupa 3 filas, la de un grupo de calzada fuera de su
rasante 5 y la de la pendiente media con cinco tramos 7. No es una cifra minera. **No se midió en pantalla** (el H3 se repite con ella: ``tasks.md``, T51)."""


def limit_notices(notices: Iterable[Notice], *, per_code: int = SUMMARY_PER_CODE, exempt: Collection[str] = ()) -> tuple[Notice, ...]:
    """Los avisos ``notices`` como los enseña el diálogo de «Calcular» (spec 017, T51; hallazgo H3-4; RF-017-14, RF-017-22): **hasta** ``per_code`` **avisos de cada código** y, **detrás del último que
    se enseña de cada uno**, ``des.summary_more`` con cuántos faltan («… y 22 avisos como éste (en el informe)»). Solo se recortan los avisos (``warning``): una nota no, ni lo que lleve un código de
    ``exempt`` (lo que el informe guardado no lleva y no se puede recortar sin perderlo). Lo demás, tal cual y en su orden; con ``per_code`` o menos de cada código, la misma lista. **No toca** lo que
    recibe: lo que va al informe de la operación son los ``notices`` enteros. ``ValueError`` (error del programa) si ``per_code`` es negativo."""
    if per_code < 0:
        raise ValueError(f"los avisos de cada código que se enseñan son 0 o más, no {per_code!r}")
    found: list[Notice] = []
    seen: dict[str, int] = {}
    hidden: dict[str, int] = {}
    last: dict[str, int] = {}
    for notice in notices:
        if notice.code in exempt or notice.severity != "warning":
            found.append(notice)
            continue
        last.setdefault(notice.code, len(found) - 1)  # donde irá su línea si no se enseña ninguno: tras lo que hubiera antes
        seen[notice.code] = seen.get(notice.code, 0) + 1
        if seen[notice.code] <= per_code:
            found.append(notice)
            last[notice.code] = len(found) - 1
        else:
            hidden[notice.code] = hidden.get(notice.code, 0) + 1
    for code in sorted(hidden, key=lambda code: last[code], reverse=True):  # de atrás adelante: lo que se inserta no mueve lo que falta por insertar
        found.insert(last[code] + 1, Notice("des.summary_more", {"count": hidden[code]}))
    return tuple(found)


def fit_summary(lines: Sequence[tuple[str, bool]], rows_of: Callable[[str, bool], int], budget: int, *, protect: int = 0, more: Callable[[int], str],
                weights: Sequence[int] | None = None) -> list[tuple[str, bool]]:
    """Las ``lines`` (``(texto, alerta)``) del resumen de «Calcular» como las enseña el diálogo con un tope de ``budget`` **filas** (T51; hallazgo H3-4): ``rows_of(texto, alerta)`` dice las filas de
    etiqueta que ocupa cada una (ya partida al ancho del diálogo: quien llama la mide). Dentro del tope, las mismas. Sobre él, **las ``protect`` primeras** (las cifras: se enseñan aunque ellas solas
    pasen del tope), después **las alertas, y solo entonces las notas**, cada grupo en su orden y mientras quepan **sin saltarse ninguna** (una alerta que no cabe corta también las notas: nunca se
    esconde un aviso para enseñar una nota), **en el orden de siempre**, y al final ``more(n)`` —que dice cuántas líneas faltan— como línea sin alerta, que también cuenta en el tope. ``weights``: cuántas
    líneas del resumen entero cuenta cada una al decir cuántas faltan (1 por defecto; la línea «… y 22 avisos como éste» cuenta 22, que son las que resume: si el tope la esconde, faltan 22 y no una).
    ``ValueError`` (error del programa) si ``budget`` no es positivo, ``protect`` es negativo o ``weights`` no es del largo de ``lines``."""
    if budget <= 0 or protect < 0 or (weights is not None and len(weights) != len(lines)):
        raise ValueError(f"el tope es de 1 fila o más, lo protegido, de 0 o más y los pesos, uno por línea, no {budget!r}, {protect!r} y {weights!r}")
    counted = [1] * len(lines) if weights is None else list(weights)
    rows = [rows_of(text, alert) for text, alert in lines]
    if sum(rows) <= budget:
        return list(lines)
    room = budget - sum(rows[:protect]) - rows_of(more(sum(counted)), False)
    keep = set(range(min(protect, len(lines))))
    fits = True
    for wanted in (True, False):
        for index in range(protect, len(lines)):
            if bool(lines[index][1]) is not wanted or not fits:
                continue
            if rows[index] > room:
                fits = False
                continue
            keep.add(index)
            room -= rows[index]
    found = [lines[index] for index in sorted(keep)]
    if len(keep) < len(lines):
        found.append((more(sum(counted[index] for index in range(len(lines)) if index not in keep)), False))
    return found


@dataclass(frozen=True, slots=True)
class PlatformSummary:
    """El resumen de «Calcular» una plataforma (RF-015-03): su ``name`` y su ``code`` (``PLT-001``), la
    ``version`` (su código), las ``figures`` que se registrarán (CALCULADO, con su unidad y el ámbito
    de la entidad), los ``notices`` en el orden en que se enseñan (los avisos y notas del cálculo, lo
    que no se mueve por una restricción y, al final, lo que quedará obsoleto) y ``obsolete``, lo que
    quedará obsoleto al crearla, con su lista entera."""

    name: str
    code: str
    version: str
    figures: tuple[FigureSpec, ...]
    notices: tuple[Notice, ...]
    obsolete: tuple[Obsolete, ...] = ()

    def lines(self, language: str = "es") -> tuple[str, ...]:
        """Todo lo que dice el resumen, línea a línea, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices)

    def warnings(self, language: str = "es") -> tuple[str, ...]:
        """Solo los avisos, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices
                     if notice.severity == "warning")


def obsolete_names(items: Iterable[Obsolete], version: str) -> tuple[str | Named, ...]:
    """Los nombres de ``items`` entre «», los :data:`SUMMARY_ITEMS` primeros y, si hay más, un «…»: el de una operación
    sin nombre propio (``label``), como :class:`Named` de ``version`` (se escribe en el idioma de quien lo lee), y los
    demás, tal cual (spec 015, T51, H3-1: no el identificador de su tipo)."""
    names: list[str | Named] = [Named(item.label, {"version": version}) if item.label else f"«{item.name}»"
                                for item in items]
    return tuple(names[:SUMMARY_ITEMS]) + (("…",) if len(names) > SUMMARY_ITEMS else ())


def obsolete_notices(entity: str, version: str, items: Iterable[Obsolete]) -> tuple[Notice, ...]:
    """Las notas de lo que quedará obsoleto al crear la entidad ``entity`` en la versión ``version``
    (RF-015-03), por orden: las máscaras (si ``items`` las lleva), lo que las usó, las entidades de la
    cadena que siguen a la que se inserta y lo que dependía de la operación sustituida; cada una con
    su cuenta (con singular) y los nombres. Ninguna si no hay nada."""
    by_kind: dict[ObsoleteKind, list[Obsolete]] = {kind: [] for kind in ObsoleteKind}
    for item in items:
        by_kind[item.kind].append(item)
    found: list[Notice] = []
    if by_kind[ObsoleteKind.MASKS]:
        found.append(Notice("des.entity_obsolete_masks", {"entity": entity, "version": version}))
    for kind, code, count in ((ObsoleteKind.CONSUMER, "des.entity_obsolete_consumers", "operations"),
                              (ObsoleteKind.SUCCESSOR, "des.entity_obsolete_successor", "entities"),
                              (ObsoleteKind.DEPENDENT, "des.entity_obsolete_dependents",
                               "operations")):
        if by_kind[kind]:
            found.append(Notice(code, {"entity": entity, count: len(by_kind[kind]),
                                       "items": obsolete_names(by_kind[kind], version)}))
    return tuple(found)


# --- El resumen de una detección de acopios (spec 016, T12; RF-016-04 a 08, RF-015-03) ----------


@dataclass(frozen=True, slots=True)
class StockpileLine:
    """Un acopio **registrado** en el resumen de «Calcular» la detección (RF-016-04, RF-016-02): su clave y su ``name`` (los de
    su marca), su ``material`` (``None``: sin material), la ``base_surface`` de la que sale su base si es propia (RF-016-03; si no,
    ``None`` y la base es su plano), el área de su huella (``area_m2``), su volumen (``volume_m3``), su espesor máximo
    (``thickness_max_m``), el plano en su centro (``plane_level_m``: la cota, ``plane_slope_percent``, ``plane_azimuth_deg`` y
    ``plane_tilt_deg``; ninguno si la base es propia), el lugar de su centro (``x``, ``y``: absolutas, m: el de «ir a») y sus
    ``notes`` (los avisos y notas de RF-016-05, 06 y 07, con su marca y su lugar)."""

    key: str
    name: str
    material: str | None
    base_surface: str | None
    area_m2: float
    volume_m3: float
    thickness_max_m: float
    plane_level_m: float | None
    plane_slope_percent: float | None
    plane_azimuth_deg: float | None
    plane_tilt_deg: float | None
    x: float
    y: float
    notes: tuple[Notice, ...] = ()


@dataclass(frozen=True, slots=True)
class RejectedLine:
    """Una marca que no da acopio y **no se registra** (RF-016-04): su clave y su ``name`` y el aviso con el caso y el lugar
    (``notice``: un ``des.stockpile_*`` con la marca, ``x`` e ``y``)."""

    key: str
    name: str
    notice: Notice


@dataclass(frozen=True, slots=True)
class CandidateLine:
    """Un candidato sin marca del resumen (RF-016-08): su ``number`` (desde 1, en el orden de lectura de su zona), el área de su
    huella (``area_m2``), su volumen (``volume_m3``), su plano en el centro (``plane_level_m``, ``plane_slope_percent`` y
    ``plane_azimuth_deg``) y el lugar de su centro (``x``, ``y``: absolutas, m)."""

    number: int
    area_m2: float
    volume_m3: float
    plane_level_m: float
    plane_slope_percent: float
    plane_azimuth_deg: float
    x: float
    y: float


@dataclass(frozen=True, slots=True)
class CandidateCounts:
    """Lo que la búsqueda de candidatos descartó **sin listarlo nunca** (RF-016-08): las ``zones`` que salieron de la
    apertura antes de filtrar, las que tienen marca (``on_marks``), las que no llegan al área mínima (``too_small``) o pasan de la
    máxima (``too_large``) y las que pasan los filtros pero no se pudieron formar (``rejected``)."""

    zones: int
    on_marks: int
    too_small: int
    too_large: int
    rejected: int

    @property
    def filtered(self) -> int:
        """Las zonas que descartó el filtro del área."""
        return self.too_small + self.too_large


@dataclass(frozen=True, slots=True)
class StockpileSummary:
    """El resumen de «Calcular» una detección de acopios (RF-015-03, RF-016-04 a 08): su ``name`` y su ``code`` (``STK-001``), la
    ``version`` (su código; ``None`` si es **del proyecto**) y el ``scope`` (``project`` o ``version``), las ``figures`` que se
    registrarán (CALCULADO, con su ámbito), los acopios (``stockpiles``), las marcas que no dan acopio (``rejected``) y, si se
    pidieron, los candidatos (``candidates``, con la lista entera, y ``counts``; ambos ``None`` si no se pidieron), los
    ``notices`` en el orden en que se enseñan (la cabecera, las marcas rechazadas, cada acopio con sus avisos y notas, los
    candidatos y, al final, lo que quedará obsoleto) y ``obsolete``, lo que quedará obsoleto al crearla, con su lista entera."""

    name: str
    code: str
    version: str | None
    scope: str
    figures: tuple[FigureSpec, ...]
    stockpiles: tuple[StockpileLine, ...]
    rejected: tuple[RejectedLine, ...]
    candidates: tuple[CandidateLine, ...] | None
    counts: CandidateCounts | None
    notices: tuple[Notice, ...]
    obsolete: tuple[Obsolete, ...] = ()

    def lines(self, language: str = "es") -> tuple[str, ...]:
        """Todo lo que dice el resumen, línea a línea, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices)

    def warnings(self, language: str = "es") -> tuple[str, ...]:
        """Solo los avisos, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices if notice.severity == "warning")


def stockpile_obsolete_notices(entity: str, version: str, items: Iterable[Obsolete]) -> tuple[Notice, ...]:
    """La nota de lo que quedará obsoleto al **repetir** la detección ``entity`` (RF-015-03, RF-016-10, RF-015-16): las
    operaciones que dependían de lo que escribió la anterior (``ObsoleteKind.DEPENDENT``), con su cuenta (con singular) y los
    nombres de las :data:`SUMMARY_ITEMS` primeras. Ninguna si no hay nada. Como :func:`obsolete_notices` para una plataforma,
    con el texto de una detección: una detección no protege ni se inserta en ninguna cadena, así que solo tiene esta clase."""
    found = [item for item in items if item.kind is ObsoleteKind.DEPENDENT]
    if not found:
        return ()
    return (Notice("des.stockpile_obsolete_dependents", {"entity": entity, "operations": len(found),
                                                         "items": obsolete_names(found, version)}),)


# --- El resumen de la retirada de un acopio (spec 016, T20; RF-016-11 a 15, RF-015-03) ----------


@dataclass(frozen=True, slots=True)
class RestingLine:
    """Una fila de la lista **única** de lo que se apoya en el acopio que se retira (RF-016-14, RF-015-17): el ``name`` de quien lo
    puso (la entidad o el diseño de la versión o, de otra versión o del proyecto, el de la superficie), su ``kind`` (el tipo, en
    español: ``None`` si es una superficie), los ``volume_m3`` que puso sobre el acopio y las ``cells`` de su huella donde lo puso."""

    name: str
    kind: str | None
    volume_m3: float
    cells: int


@dataclass(frozen=True, slots=True)
class RemovalSummary:
    """El resumen de «Calcular» la retirada de un acopio (RF-015-03, RF-016-13 a 15): su ``name`` y su ``code`` (``RMV-001``), la
    ``version`` (su código), el acopio (``stockpile``: su referencia, ``STK-001#Acopio 1``, y ``stockpile_name``), las ``figures``
    que se registrarán, **la lista de lo que se le apoya** (``resting``, antes de calcular, sin escribir nada), la pared
    (``wall_height_m`` y ``wall_angle_deg`` del tramo más alto; ``None`` sin pared), si pide confirmar lo apoyado
    (``needs_resting_confirmation``), la pared (``needs_wall_confirmation``) y un motivo (``needs_wall_reason``: RF-016-15), los
    ``notices`` en el orden en que se enseñan (lo apoyado, los avisos de la retirada y, al final, lo que quedará obsoleto) y
    ``obsolete``, lo que quedará obsoleto al crearla (si sustituye a otra)."""

    name: str
    code: str
    version: str
    stockpile: str
    stockpile_name: str
    figures: tuple[FigureSpec, ...]
    resting: tuple[RestingLine, ...]
    wall_height_m: float | None
    wall_angle_deg: float | None
    needs_resting_confirmation: bool
    needs_wall_confirmation: bool
    needs_wall_reason: bool
    notices: tuple[Notice, ...]
    obsolete: tuple[Obsolete, ...] = ()

    def lines(self, language: str = "es") -> tuple[str, ...]:
        """Todo lo que dice el resumen, línea a línea, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices)

    def warnings(self, language: str = "es") -> tuple[str, ...]:
        """Solo los avisos, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices if notice.severity == "warning")


# --- El resumen del cuerpo apoyado (spec 016, T25; RF-016-20 a 22, RF-015-03) ---------------------------------


@dataclass(frozen=True, slots=True)
class BodySummary:
    """El resumen de «Calcular» un cuerpo apoyado (RF-015-03, RF-016-20 a 22): su ``name`` y su ``code`` (``BDY-001``), la ``version``
    (su código), su ``sense`` (``on_base`` o ``under_roof``), la capa de los datos (``data_layer``), las ``figures`` que se
    registrarán (el volumen, el espesor máximo, lo lejano y lo ignorado), el volumen (``volume_m3``), el espesor máximo
    (``thickness_max_m``) y su lugar (``thickness_max_x``, ``thickness_max_y``), el área (``far_m2``) y el volumen (``far_m3``) de lo
    lejano de los datos con su lugar (``far_x``, ``far_y``; ``None`` sin lo lejano), los ``notices`` en el orden en que se enseñan (los
    avisos del cálculo —lo ignorado, lo lejano, lo que no tiene superficie conocida, lo que la rejilla recorta de su huella y lo que
    llega a su borde, lo triangulado— y, tras ellos, **el renglón informativo del escalón del borde** (``des.body_edge_step``: una nota,
    no un aviso: no va en ámbar; T46) y, al final, lo que quedará obsoleto) y ``obsolete``, lo que quedará obsoleto al crearlo (si
    sustituye a otro)."""

    name: str
    code: str
    version: str
    sense: str
    data_layer: str
    figures: tuple[FigureSpec, ...]
    volume_m3: float
    thickness_max_m: float
    thickness_max_x: float
    thickness_max_y: float
    far_m2: float
    far_m3: float
    far_x: float | None
    far_y: float | None
    notices: tuple[Notice, ...]
    obsolete: tuple[Obsolete, ...] = ()

    def lines(self, language: str = "es") -> tuple[str, ...]:
        """Todo lo que dice el resumen, línea a línea, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices)

    def warnings(self, language: str = "es") -> tuple[str, ...]:
        """Solo los avisos, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices if notice.severity == "warning")


# --- El resumen del contrafuerte (spec 016, T27; RF-016-17, RF-016-18, RF-015-03) ---------------------------------


@dataclass(frozen=True, slots=True)
class ButtressSummary:
    """El resumen de «Calcular» un contrafuerte (RF-015-03, RF-016-17): su ``name`` y su ``code`` (``BTR-001``), la ``version`` (su
    código), la capa de la zona de coronación (``layer``), el perfil (``profile``), la cota de coronación (``crown_m``), las ``figures``
    que se registrarán (el volumen, el área y la altura máxima), el volumen (``volume_m3``), el área (``area_m2``) y la altura máxima
    (``height_max_m``) con su lugar (``height_max_x``, ``height_max_y``; ``None`` sin huella), si ``protect`` (declara «sin corte» sobre su
    zona de coronación) y su resguardo (``guard_m``), los ``notices`` en el orden en que se enseñan (los del cálculo y, al final, lo que
    quedará obsoleto) y ``obsolete``, lo que quedará obsoleto al crearlo (si sustituye a otro)."""

    name: str
    code: str
    version: str
    layer: str
    profile: str
    crown_m: float
    figures: tuple[FigureSpec, ...]
    volume_m3: float
    area_m2: float
    height_max_m: float
    height_max_x: float | None
    height_max_y: float | None
    protect: bool
    guard_m: float | None
    notices: tuple[Notice, ...]
    obsolete: tuple[Obsolete, ...] = ()

    def lines(self, language: str = "es") -> tuple[str, ...]:
        """Todo lo que dice el resumen, línea a línea, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices)

    def warnings(self, language: str = "es") -> tuple[str, ...]:
        """Solo los avisos, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices if notice.severity == "warning")


# --- El resumen de la corta (spec 018, T22b; RF-018-03, RF-018-19, RF-018-31, RF-015-03) ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PitSummary:
    """El resumen de «Calcular» una corta (RF-015-03, RF-018-03): su ``name`` y su ``code`` (``PIT-001``), la ``version`` (su código), el ``mode`` (``up`` o ``down``), el código
    del ``profile`` base (vacío si todo sector lleva el suyo), las ``figures`` que se registrarán (CALCULADO, con su unidad y el ámbito de la entidad), los ``benches``, el ``cut_m3``
    y el ``area_m2`` (``None`` si la cifra no está), el número de ``findings`` (RF-018-26: van en el informe y en su capa, no aquí), los códigos de las ``ramps``, **las rampas cuya
    pendiente media pasa de pm y aún no tienen confirmación** (``mean_pending``: ``(código, media %, pm %)``; ``needs_mean_confirmation``: hay alguna, y sin confirmarlas «Crear» se
    rechaza, RF-018-19), los ``notices`` en el orden en que se enseñan (los del cálculo y, al final, lo que quedará obsoleto) y ``obsolete``, lo que quedará obsoleto al crearla (si
    sustituye a otra operación), con su lista entera."""

    name: str
    code: str
    version: str
    mode: str
    profile: str
    figures: tuple[FigureSpec, ...]
    benches: int
    cut_m3: float | None
    area_m2: float | None
    findings: int
    ramps: tuple[str, ...]
    mean_pending: tuple[tuple[str, float, float], ...]
    needs_mean_confirmation: bool
    notices: tuple[Notice, ...]
    obsolete: tuple[Obsolete, ...] = ()

    def lines(self, language: str = "es") -> tuple[str, ...]:
        """Todo lo que dice el resumen, línea a línea, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices)

    def warnings(self, language: str = "es") -> tuple[str, ...]:
        """Solo los avisos, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices if notice.severity == "warning")


# --- El resumen de la pista (spec 017, T20b; RF-017-23, RF-017-17, RF-017-22, RF-017-12, RF-015-03; plan 017 §5.8 H-10) ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RoadSummary:
    """El resumen de «Calcular» una pista (RF-015-03, RF-017-23): su ``name`` y su ``code`` (``RDW-001``), la ``version`` (su código), el ``mode`` (``trace``, ``on_axis`` o ``axis_3d``), el código del
    ``profile``, las ``figures`` que se registrarán (CALCULADO, con su unidad y el ámbito de la entidad), la longitud del eje (``length_m``), las cotas de inicio y de fin (``start_level_m`` y
    ``end_level_m``), la pendiente media (``gradient_mean_pct``) y la máxima (``gradient_max_pct``) con su abscisa y su lugar (``gradient_max_station_m``, ``gradient_max_x``, ``gradient_max_y``), el radio mínimo
    (``radius_min_m``; ``None`` sin curvas) y las curvas, el corte y el relleno **totales** (``cut_m3`` y ``fill_m3``: la sección más el borde) y el neto (``net_m3``) **y los de la sección y los del borde por
    separado** (``section_cut_m3``, ``section_fill_m3``, ``edge_cut_m3`` y ``edge_fill_m3``: RF-017-21 y RF-017-23; son las cifras que se registran), la **desviación máxima del eje** frente a la ruta o a la
    línea (``axis_deviation_m``, m: RF-017-13; ``Axis.deviation_m``), **la holgura del pasillo** de la ruta
    (``margin_m``, m: la ruta cambia con ella, H-10; ``None`` fuera de «trazar», que no busca ruta), si la pendiente media pasa de la del perfil y pide confirmar con un motivo
    (``needs_mean_confirmation``, RF-017-17; el límite del perfil, ``mean_limit_pct``), si hay calzada que no queda en su rasante y pide confirmar (``needs_carriageway_confirmation``, RF-017-22; su área,
    ``carriageway_area_m2``), los ``notices`` en el orden en que se enseñan (la nota de la ruta, los avisos del cálculo con su lugar, los de la calzada con la restricción o la entidad que lo impide, lo que no
    se mueve por una restricción y, al final, lo que quedará obsoleto) y ``obsolete``, lo que quedará obsoleto al crearla (si sustituye a otra operación), con su lista entera."""

    name: str
    code: str
    version: str
    mode: str
    profile: str
    figures: tuple[FigureSpec, ...]
    length_m: float
    start_level_m: float
    end_level_m: float
    gradient_mean_pct: float
    gradient_max_pct: float
    gradient_max_station_m: float
    gradient_max_x: float
    gradient_max_y: float
    radius_min_m: float | None
    curves: int
    cut_m3: float
    fill_m3: float
    net_m3: float
    section_cut_m3: float
    section_fill_m3: float
    edge_cut_m3: float
    edge_fill_m3: float
    axis_deviation_m: float
    margin_m: float | None
    needs_mean_confirmation: bool
    mean_limit_pct: float
    needs_carriageway_confirmation: bool
    carriageway_area_m2: float
    notices: tuple[Notice, ...]
    obsolete: tuple[Obsolete, ...] = ()

    def lines(self, language: str = "es") -> tuple[str, ...]:
        """Todo lo que dice el resumen, línea a línea, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices)

    def warnings(self, language: str = "es") -> tuple[str, ...]:
        """Solo los avisos, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices if notice.severity == "warning")


_INNER = ":inner"
"""El sufijo de la zona de la banda hacia dentro de un límite legal (``MaskSet.zone``)."""


def _rule(masks: MaskSet, code: str) -> tuple[bool, bool] | None:
    """Si la zona ``code`` de ``masks`` impide cortar y rellenar (``None`` si no impide nada o no se
    sabe su tipo: un límite, «preferible no afectar»…). La banda hacia dentro de un límite legal
    (``<código>:inner``) impide cortar; un intocable o una exclusión, las dos cosas."""
    if code.endswith(_INNER):
        return True, False
    value = masks.ctypes.get(code)
    try:
        kind = ConstraintType(value)
    except ValueError:
        return None
    cut = kind.forbids_cut or kind.removes_from_domain
    fill = kind.forbids_fill or kind.removes_from_domain
    return (cut, fill) if cut or fill else None


def _place(grid: Grid, origin: tuple[int, int], mask: np.ndarray) -> tuple[float, float]:
    """El centro absoluto (m, float64) de la primera celda de ``mask`` de norte a sur y de oeste a
    este, al cm; ``origin`` es la fila y la columna de la rejilla donde empieza ``mask``."""
    rows, cols = np.nonzero(mask)
    x = grid.west + (int(cols[0]) + origin[1] + 0.5) * grid.dx
    y = grid.north - (int(rows[0]) + origin[0] + 0.5) * grid.dy
    return round(float(x), 2), round(float(y), 2)


def held_notices(entity: str, masks: MaskSet, window: tuple[slice, slice], *, cut: np.ndarray,
                 fill: np.ndarray, edge: np.ndarray, names: Mapping[str, str],
                 declared: Mapping[str, str]) -> tuple[Notice, ...]:
    """**Lo que la entidad ``entity`` no mueve por una restricción** (RF-015-13), con su área (m²) y su
    lugar: ``cut`` y ``fill`` son las celdas de su huella que las máscaras no dejan cortar y rellenar,
    ``edge`` las de su borde que no dejan mover (todas de la forma de la ventana ``window`` de la
    rejilla de ``masks``). Cada zona de las máscaras que impide lo que se le pide a esas celdas (un
    intocable o una exclusión, «sin corte», «solo relleno», «solo restauración», la banda de resguardo,
    «sin relleno» y la banda hacia dentro de un límite legal) da un aviso con sus celdas: si su
    código empieza por ``dec__`` (la declara una entidad, RF-015-10), ``des.entity_held`` con esa
    entidad (``declared``: código de la restricción → nombre de la entidad; sin ella, el código de la
    entidad, ``PLT-001`` de ``dec__plt_001``) y el texto la nombra como «Ver restricciones y límites»
    («Plataforma P1 (declarada)», nunca por su código interno: T45, E-8; el tipo de la entidad, «Plataforma», va en el
    texto del mensaje: la 016 añade el suyo); si no, ``des.entity_held_constraint`` con su nombre (``names``: código →
    nombre) y su código. Lo que ninguna zona explica (fuera del límite…) sale en ``des.entity_held_masks``. Una
    celda en dos zonas cuenta en las dos. Sin celdas, ninguno."""
    held = cut | fill | edge
    if not held.any():
        return ()
    grid = masks.grid
    shape = held.shape
    origin = (window[0].start, window[1].start)
    rows, cols = np.nonzero(held)
    top, bottom = int(rows.min()) + origin[0], int(rows.max()) + origin[0]  # la caja de lo que no se mueve
    left, right = int(cols.min()) + origin[1], int(cols.max()) + 1 + origin[1]
    explained = np.zeros(shape, dtype=bool)
    found: list[Notice] = []
    for code in sorted(masks.zones):
        rule = _rule(masks, code)
        if rule is None:
            continue
        runs = masks.zones[code].between_rows(top, bottom)
        if not len(runs):
            continue
        low, high = max(top, int(runs.row.min())), min(bottom, int(runs.row.max()))
        west = max(left, int(runs.col0.min()))
        east = min(right, int(runs.col1.max()))
        if east <= west:
            continue
        box = (slice(low - origin[0], high + 1 - origin[0]), slice(west - origin[1], east - origin[1]))
        asked = edge[box].copy()  # solo la caja común a la zona y a lo que no se mueve
        if rule[0]:
            asked |= cut[box]
        if rule[1]:
            asked |= fill[box]
        hit = runs.mask((high - low + 1, east - west), (low, west)) & asked
        if not hit.any():
            continue
        explained[box] |= hit
        base = code[:-len(_INNER)] if code.endswith(_INNER) else code
        area = int(np.count_nonzero(hit)) * grid.cell_area
        x, y = _place(grid, (low, west), hit)
        if base.startswith(DECLARED_PREFIX):
            other = declared.get(base, base[len(DECLARED_PREFIX):].upper().replace("_", "-"))
            found.append(Notice("des.entity_held", {
                "entity": entity, "area": area, "constraint": base, "other": other,
                "x": x, "y": y}))
            continue
        name = names.get(base, "")
        shown = f"{name} ({base})" if name and name != base else base
        found.append(Notice("des.entity_held_constraint", {
            "entity": entity, "area": area, "constraint": shown, "x": x, "y": y}))
    loose = held & ~explained
    if loose.any():
        x, y = _place(grid, origin, loose)
        found.append(Notice("des.entity_held_masks", {
            "entity": entity, "area": int(np.count_nonzero(loose)) * grid.cell_area, "x": x,
            "y": y}))
    return tuple(found)


# --- La vista previa de una entidad de diseño (spec 015, T29; RF-015-26) ------------------------

_ENTITY_PHASE = "preview_entity"
_ITEMS_LISTED = SUMMARY_ITEMS
"""Los nombres de lo que se apoya que enseña la nota del resumen; el resto, un «…» (la lista entera va en
:attr:`EntityPreview.resting`)."""


@dataclass(frozen=True, slots=True)
class EntityEnd:
    """Un extremo del eje de una entidad con la cota de su rasante: ``which`` (``"start"``: el primer vértice,
    la **abscisa 0** que decide el signo de la pendiente; ``"end"``: el último), sus coordenadas absolutas
    ``x`` e ``y`` (m, float64) y ``level_m``, la cota de la rasante ahí (m)."""

    which: str
    x: float
    y: float
    level_m: float


@dataclass(frozen=True, slots=True, eq=False)
class RestingItem:
    """Algo que se apoya en la entidad o parte de su superficie (``design.entities.Dependent``): su ``name``, su
    código si es una entidad (``entity``), el tipo de su operación (``op_type``), su estado (``state``, el valor
    de ``design.entities.EntityState``), lo que se le apoya en m³ (``volume_m3``; ``None`` si solo parte de la
    superficie) y, si es una entidad viva, los anillos de su huella (``rings``: ``(k, 2)`` absolutos, float64;
    vacío si es un diseño, que no tiene huella propia)."""

    name: str
    entity: str | None
    op_type: str
    state: str
    volume_m3: float | None
    rings: tuple[np.ndarray, ...] = ()


@dataclass(frozen=True, slots=True, eq=False)
class EntityPreview:
    """Lo que enseña la vista previa de una entidad **antes de calcularla** (RF-015-26): su ``name``, su ``code``
    (``PLT-001``; el que tendría), la ``version`` (su código) y el estado de las máscaras (``masks``), la
    superficie de partida (``start_surface``, el nombre de su dato: sobre la que se dibuja), la huella
    (``outline``: los anillos de su contorno, con sus huecos, ``(k, 2)`` absolutos float64), el eje (``axis``: sus
    vértices ``(x, y)`` absolutos, en el sentido de digitalización, con la abscisa 0 en el primero), la cota de la
    rasante en sus extremos (``ends``), la huella en celdas y m², el lado de las celdas de la rejilla (``cell_m``, m: lo
    que mide una celda en el dibujo), la longitud del eje (m) y su pendiente (%), lo
    que se le apoya (``resting``: **solo** si la entidad ya está en la versión; una nueva no tiene nada apoyado),
    si protege (``protects``) y, entonces, el resguardo (``guard_m``), el contorno de la zona con su resguardo
    (``zone``: los anillos de las celdas a ≤ resguardo de la huella, ajustado a la rejilla), las celdas y el área
    de esa zona, y el tipo de restricción que declara (``declares``).

    Con **máscaras que no están al día**, **sin resultado** (una entidad sin calcular) o con el **rechazo** de la
    preparación (``refusal``: lo que rechazaría «Calcular», RF-015-08 y RF-015-09), no hay dibujo: solo el aviso
    (``notices`` y ``refusal``). :meth:`lines` es todo lo que dice, línea a línea."""

    name: str
    code: str
    version: str
    masks: MaskState
    start_surface: str = ""
    outline: tuple[np.ndarray, ...] = ()
    axis: tuple[tuple[float, float], ...] = ()
    principal: bool = False
    ends: tuple[EntityEnd, ...] = ()
    cells: int = 0
    area_m2: float = 0.0
    cell_m: float = 0.0
    length_m: float = 0.0
    gradient_pct: float = 0.0
    resting: tuple[RestingItem, ...] = ()
    protects: bool = False
    guard_m: float | None = None
    zone: tuple[np.ndarray, ...] = ()
    zone_cells: int = 0
    zone_area_m2: float = 0.0
    declares: ConstraintType | None = None
    notices: tuple[Notice, ...] = ()
    refusal: GeoblenderError | None = None

    @property
    def drawable(self) -> bool:
        """Si hay algo que dibujar (la huella): sin máscaras al día, sin resultado o rechazada, no."""
        return bool(self.outline)

    def lines(self, language: str = "es") -> tuple[tuple[str, bool], ...]:
        """Todo lo que dice la vista previa en ``language``, línea a línea con si va en alerta: el rechazo de
        «Calcular», con los mismos mensajes (en alerta), y los avisos y notas en su orden."""
        found: list[tuple[str, bool]] = []
        if self.refusal is not None:
            text = (self.refusal.text_in(language) if isinstance(self.refusal, DesignError)
                    else self.refusal.message)
            found.append((text, True))
        found.extend((notice.text(language), notice.severity == "warning") for notice in self.notices)
        return tuple(found)


def zone_rings(zone: Any) -> tuple[np.ndarray, ...]:
    """Los anillos de una ``design.entities.DeclaredZone`` (el exterior y sus huecos, de cada parte)."""
    return tuple(ring for part in zone.parts for ring in part)


_rings = zone_rings


def _listed_names(items: Iterable[RestingItem]) -> tuple[str, ...]:
    """Los nombres de ``items`` entre «», los :data:`_ITEMS_LISTED` primeros y, si hay más, un «…»."""
    names = [f"«{item.name}»" for item in items]
    return tuple(names[:_ITEMS_LISTED]) + (("…",) if len(names) > _ITEMS_LISTED else ())


def _guard_units(footprint: Any, grid: Grid, guard_m: float
                 ) -> Generator[None, None, tuple[tuple[np.ndarray, ...], int]]:
    """El contorno de la zona de la huella con su resguardo ``guard_m`` (m) y sus celdas: las de la ventana de
    ``footprint`` (``design.platform.Footprint``) y las que quedan a ≤ resguardo de ella con la distancia
    euclídea entre centros de celda (``design.envelopes.reach_steps``): lo que la compilación de la 012
    admitirá, a una celda como mucho. Con resguardo 0, la propia huella."""
    return (yield from guard_zone_units(footprint.cells, footprint.window, grid, guard_m))


def guard_zone_units(cells: Any, window: tuple[slice, slice], grid: Grid, guard_m: float
                     ) -> Generator[None, None, tuple[tuple[np.ndarray, ...], int]]:
    """:func:`_guard_units` de unas celdas cualesquiera (spec 016, T32: la zona de coronación de un contrafuerte): ``cells`` es la
    máscara de la ventana ``window`` (filas y columnas de ``grid``) que es la zona; el contorno de lo que queda a ≤ ``guard_m`` m de
    ella, entre centros de celda, y sus celdas. Con resguardo 0, la propia zona. Solo lee."""
    from . import entities, platform  # al usarlo: platform importa Notice de aquí
    from .envelopes import reach_steps
    from .model import Metric

    cells = np.asarray(cells, dtype=bool)
    top, left = window[0].start, window[1].start
    if guard_m <= 0.0:
        zone = entities.declared_zone(cells, grid, 0.0, offset=(top, left))
        yield
        return _rings(zone), zone.cells
    rows, cols = np.flatnonzero(cells.any(axis=1)), np.flatnonzero(cells.any(axis=0))
    box = (slice(top + int(rows[0]), top + int(rows[-1]) + 1),
           slice(left + int(cols[0]), left + int(cols[-1]) + 1))
    window = platform.work_window(box[0], box[1], guard_m, grid, Metric.EXACT)
    around = platform._window_grid(grid, window)  # noqa: SLF001 - la ventana de la rejilla del proyecto
    seed = np.full(around.shape, np.nan, dtype=np.float64)
    inside_box = cells[int(rows[0]):int(rows[-1]) + 1, int(cols[0]):int(cols[-1]) + 1]
    first, second = box[0].start - window[0].start, box[1].start - window[1].start
    block = seed[first:first + inside_box.shape[0], second:second + inside_box.shape[1]]
    block[inside_box] = 0.0
    distance = yield from platform._drain(  # noqa: SLF001 - las unidades de un cálculo por pasos
        reach_steps(seed, around, guard_m, Metric.EXACT, name="resguardo"))
    inside = np.isfinite(distance)
    zone = entities.declared_zone(inside, grid, 0.0, offset=(window[0].start, window[1].start))
    yield
    return _rings(zone), zone.cells


def _resting_units(project: StoreProject, version_uid: str, code: str, grid: Grid
                   ) -> Generator[None, None, tuple[RestingItem, ...]]:
    """Lo que se apoya en la entidad ``code`` o parte de su superficie (``design.entities.dependents``, una sola
    lista) con, de las entidades vivas, su huella (``design.entity_store.read_entity_footprint``). Solo lee."""
    from . import entities, entity_store  # al usarlo: entity_store importa Notice de aquí

    rows = entities.dependents(project, version_uid, code)
    yield
    if not rows:
        return ()
    listed = entities.registry(project, version_uid)
    yield
    found: list[RestingItem] = []
    with project.read() as conn:
        surfaces = entity_store.entity_surfaces(conn, listed)
        for row in rows:
            rings: tuple[np.ndarray, ...] = ()
            where = surfaces.get(row.entity) if row.entity is not None else None
            if where is not None:
                shape = entity_store.read_entity_footprint(conn, where.locator)
                rings = _rings(entities.declared_zone_of_runs(shape.runs, grid, 0.0))
            found.append(RestingItem(row.name, row.entity, row.op_type, str(row.state.value),
                                     row.volume_m3, rings))
            yield
    return tuple(found)


def _entity_request(project: StoreProject, version: Any, code: str) -> Any:
    """La petición de la entidad ``code`` que ya está en la versión ``version``: su operación vigente (los campos de
    su capa) con los **parámetros vigentes** de la entidad (``entity_store.platform_parameters``, RF-015-01), como
    la que recalcularía «Recalcular lo obsoleto»; ``None`` si no tiene operación (sin calcular)."""
    import json

    from . import entities, entity_store, provenance  # al usarlo: importan Notice de aquí

    entry = entities.registry(project, version.uid).get(code)
    if entry is None:
        raise ValueError(f"la entidad «{code}» no es de la versión {version.code}")
    if entry.operation_uid is None:
        return None
    with project.read() as conn:
        row = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?",
                           (entry.operation_uid,)).fetchone()
    settings = json.loads(str(row[0])) if row is not None and row[0] else {}
    return provenance.platform_request(
        settings, entity_store.platform_parameters(project, version, entry.record.code))


def _entity_units(project: StoreProject, request: Any, code: str | None, version_uid: str,
                  insert_before: str | None = None) -> Generator[None, None, EntityPreview]:
    """Las unidades de :func:`entity_preview_steps` (``insert_before``: la entidad que pasaría a partir de la nueva, si se
    previsualiza una inserción: RF-015-05)."""
    from . import entities, entity_store  # al usarlo: importan Notice de aquí
    from .entities import EntityKind

    state, _pending = access.mask_state(project, version_uid)
    with project.read() as conn:
        version = versions_read.version(conn, version_uid)
    assert version is not None  # mask_state ya lo comprobó
    yield
    existing = None
    name = getattr(request, "name", "") or ""
    if code is not None:
        existing = entities.registry(project, version.uid).get(code)
        if existing is None:
            raise ValueError(f"la entidad «{code}» no es de la versión {version.code}")
        name = existing.record.name
    named = "" if existing is None else existing.record.code
    if state is not MaskState.CURRENT:
        found = ("des.preview_entity_masks_missing" if state is MaskState.MISSING
                 else "des.preview_entity_masks_stale")
        return EntityPreview(name, named, version.code, state, notices=(
            Notice(found, {"version": version.code, "entity": name}),))
    if existing is not None:
        request = _entity_request(project, version, existing.record.code)
        if request is None:
            return EntityPreview(name, named, version.code, state, notices=(
                Notice("des.preview_entity_uncalculated", {"entity": name, "code": named}),))
    yield
    masks: MaskSet = yield from access.load_masks_steps(project, version.uid)
    try:
        prepared = yield from entity_store.prepare_platform_units(
            project, request, version, masks, code=None if existing is None else named,
            supersedes=None if existing is None else existing.operation_uid,  # como lo recalcularía la orden
            insert_before=insert_before)
    except (DesignError, GeoblenderError) as refused:  # lo que rechazaría «Calcular»: es el aviso
        return EntityPreview(name, named, version.code, state, refusal=refused)
    grid = prepared.job.grid
    foot = prepared.footprint
    shape = entities.declared_zone(foot.cells, grid, 0.0,
                                   offset=(foot.window[0].start, foot.window[1].start))
    yield
    axis = foot.axis
    start, end = axis.vertices[0], axis.vertices[-1]
    ends = (EntityEnd("start", start[0], start[1], float(foot.start_level_m)),
            EntityEnd("end", end[0], end[1], float(foot.end_level_m)))
    protects = bool(prepared.values.get("protect"))
    guard = prepared.values.get("guard_m") if protects else None
    zone: tuple[np.ndarray, ...] = ()
    zone_cells = 0
    declares: ConstraintType | None = None
    notices = [Notice("des.preview_entity", {
        "entity": name, "code": prepared.code, "version": version.code, "cells": foot.cell_count,
        "area": float(foot.area_m2), "length": float(axis.length_m),
        "start_level": float(foot.start_level_m), "end_level": float(foot.end_level_m),
        "gradient": float(foot.gradient_pct)}), *foot.notices]
    if protects and guard is not None:
        zone, zone_cells = yield from _guard_units(foot, grid, float(guard))
        declares = ConstraintType.NO_FILL  # lo que declara una plataforma que protege (D-4)
        notices.append(Notice("des.preview_entity_declares", {
            "guard": float(guard), "area": zone_cells * float(grid.cell_area)}))
    else:
        notices.append(Notice("des.preview_entity_declares_none"))
    resting: tuple[RestingItem, ...] = ()
    if existing is not None:
        resting = yield from _resting_units(project, version.uid, named, grid)
        if resting:
            notices.append(Notice("des.preview_entity_supported", {
                "count": len(resting), "items": _listed_names(resting)}))
        else:
            notices.append(Notice("des.preview_entity_supported_none"))
    return EntityPreview(
        name, prepared.code, version.code, state, prepared.start_surface, _rings(shape),
        tuple(axis.vertices), bool(axis.principal), ends, foot.cell_count, float(foot.area_m2),
        float(max(grid.dx, grid.dy)), float(axis.length_m), float(foot.gradient_pct), resting, protects,
        None if guard is None else float(guard), zone, zone_cells,
        zone_cells * float(grid.cell_area), declares, tuple(notices))


def entity_preview_steps(project: StoreProject, request: Any, version_uid: str, *,
                         code: str | None = None, insert_before: str | None = None,
                         budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """El :class:`EntityPreview` de una plataforma **antes de calcularla** (RF-015-26) para la versión
    ``version_uid`` (uid o código), por pasos de ``budget_s`` como mucho: el último ``Progress`` lleva el
    resumen. Dos maneras de pedirla: ``request`` (``design.model.PlatformRequest``, la que se prepara en el
    diálogo de «Plataforma…»; una entidad nueva, con el código que tendría) o ``code`` (el código o el nombre de
    una entidad que ya está en la versión, con sus parámetros vigentes: lo que recalcularía; ``request`` es
    entonces ``None``). Es la **preparación entera** de la orden (``entity_store.prepare_platform_units``), sin
    calcular la plataforma ni escribir nada: ni los parámetros, ni la operación, ni los datos, ni **las
    máscaras**, que no compila (si faltan o están obsoletas, lo dice en lugar de dibujar). Un rechazo de la
    preparación (RF-015-08, RF-015-09: la geometría, los campos, los parámetros, la partida, la falta de dato…)
    no es un error: es ``EntityPreview.refusal``, con el mismo mensaje que «Calcular». Otros errores (una
    versión que no existe, una entidad que no es de la versión: ``ValueError``) sí se lanzan al avanzar. ``insert_before``
    (T31; RF-015-05): la entidad que pasaría a partir de la nueva si ``request`` se inserta antes de ella (la misma
    preparación que «Calcular»: la partida ocupada por ella no se rechaza); solo con ``request``."""
    if (request is None) == (code is None):
        raise ValueError("la vista previa de una entidad es de una petición (la que se prepara) o de una "
                         "entidad de la versión (su código), no de las dos ni de ninguna")
    if insert_before is not None and request is None:
        raise ValueError("«insert_before» solo vale con la plataforma que se prepara (su petición), no con una entidad "
                         "que ya está en la versión")
    return pace_progress(_entity_units(project, request, code, version_uid, insert_before), budget_s,
                         phase=_ENTITY_PHASE, running="Preparando la vista previa de la entidad…",
                         finished="Vista previa de la entidad lista", total=10)


# --- La vista previa de las marcas de los acopios y de la zona de coronación (spec 016, T32; RF-016-23) ----------

_STOCKPILE_PHASE = "preview_stockpile"
_BUTTRESS_PHASE = "preview_buttress"


@dataclass(frozen=True, slots=True, eq=False)
class MarkPreview:
    """Una marca de la capa de marcas de una detección tal como la leerá ella (RF-016-23): su ``key`` (la clave del acopio) y su
    ``name``, su ``material`` y su ``base`` (``None``: sin ellos), el margen con que se amplía (``margin_m``, m: el de su campo o el de
    la detección; ``own_margin`` si es el de su campo), las celdas de la marca (``cells``: las de **centro dentro de su polígono**) y
    su área (``area_m2``), los anillos de su contorno (``rings``: ``(k, 2)`` absolutos, float64, de celda en celda), los de la marca
    ampliada por su margen (``enlarged``: la dilatación de esas celdas con un disco de ``margin_m``; vacío si el margen es 0: la
    ampliada es la marca) y sus celdas (``enlarged_cells``) y el centro de su caja (``x``, ``y``: absolutas, m)."""

    key: str
    name: str
    material: str | None
    base: str | None
    margin_m: float
    own_margin: bool
    cells: int
    area_m2: float
    rings: tuple[np.ndarray, ...]
    enlarged: tuple[np.ndarray, ...]
    enlarged_cells: int
    x: float
    y: float


@dataclass(frozen=True, slots=True, eq=False)
class StockpilePreview:
    """Lo que enseña la vista previa de una detección de acopios **antes de calcularla** (RF-016-23): su ``name`` y el ``code`` que
    tendría (``STK-001``), el ámbito (``scope``: ``project`` o ``version``) y la ``version`` (su código; vacío si es del proyecto), la
    superficie sobre la que se detectaría (``surface``, el nombre de su dato: sobre la que se dibuja), la capa de marcas (``layer``),
    sus ``marks`` con su margen, el margen de la detección (``margin_m``: el de las marcas que no traen el suyo), si se piden también
    los candidatos (``candidates``: no se dibujan), el lado de las celdas de la rejilla (``cell_m``, m) y los ``notices`` en el orden
    en que se enseñan. Con lo que rechazaría la preparación de la detección (``refusal``: la capa, sus campos, los márgenes, las
    marcas solapadas, los parámetros…) no hay dibujo: solo el aviso, con el mismo texto que «Calcular». :meth:`lines` es todo lo que
    dice, línea a línea."""

    name: str
    code: str
    scope: str = ""
    version: str = ""
    surface: str = ""
    layer: str = ""
    marks: tuple[MarkPreview, ...] = ()
    margin_m: float = 0.0
    candidates: bool = False
    cell_m: float = 0.0
    notices: tuple[Notice, ...] = ()
    refusal: GeoblenderError | None = None

    @property
    def drawable(self) -> bool:
        """Si hay algo que dibujar (alguna marca): rechazada, no."""
        return bool(self.marks)

    def lines(self, language: str = "es") -> tuple[tuple[str, bool], ...]:
        """Todo lo que dice la vista previa en ``language``, línea a línea con si va en alerta: el rechazo de «Calcular», con los mismos
        mensajes (en alerta), y los avisos y notas en su orden."""
        return _preview_lines(self.refusal, self.notices, language)


@dataclass(frozen=True, slots=True, eq=False)
class ButtressPreview:
    """Lo que enseña la vista previa de un contrafuerte **antes de calcularlo** (RF-016-23): su ``name`` y el ``code`` que tendría
    (``BTR-001``), la ``version`` (su código), la superficie de partida (``start_surface``, el nombre de su dato: sobre la que se
    dibuja), la capa de las zonas (``layer``) y la geometría que se elige (``feature``: su nombre o su ``fid``, como se pidió) con su
    ``fid``, la **zona de coronación** (``crown_rings``: los anillos de su contorno, ``(k, 2)`` absolutos float64, de celda en celda;
    ``crown_cells``, ``crown_area_m2`` y el centro de su caja, ``x`` e ``y``), el lado de las celdas (``cell_m``, m), la cota de
    coronación (``crown_m``; ``None``: aún sin elegir) y el perfil de banco (``profile``), si protege (``protects``: por defecto sí, D-1)
    y, entonces, el resguardo (``guard_m``; ``None``: aún sin elegir, D-19), el contorno de la zona que declarará «sin corte» con su
    resguardo (``zone``, sus celdas y su área, ``zone_cells`` y ``zone_area_m2``) y el tipo de restricción que declara
    (``declares``). Con lo que rechazaría «Calcular» de la capa, la geometría, el resguardo o la partida (``refusal``), o sin ninguna
    celda en la zona, no hay dibujo: solo el aviso. :meth:`lines` es todo lo que dice."""

    name: str
    code: str
    version: str
    start_surface: str = ""
    layer: str = ""
    feature: str = ""
    fid: int | None = None
    crown_rings: tuple[np.ndarray, ...] = ()
    crown_cells: int = 0
    crown_area_m2: float = 0.0
    x: float = 0.0
    y: float = 0.0
    cell_m: float = 0.0
    crown_m: float | None = None
    profile: str = ""
    protects: bool = True
    guard_m: float | None = None
    zone: tuple[np.ndarray, ...] = ()
    zone_cells: int = 0
    zone_area_m2: float = 0.0
    declares: ConstraintType | None = None
    notices: tuple[Notice, ...] = ()
    refusal: GeoblenderError | None = None

    @property
    def drawable(self) -> bool:
        """Si hay algo que dibujar (la zona de coronación): rechazada o sin celdas, no."""
        return bool(self.crown_rings)

    def lines(self, language: str = "es") -> tuple[tuple[str, bool], ...]:
        """Todo lo que dice la vista previa en ``language``, línea a línea con si va en alerta (como la de una detección)."""
        return _preview_lines(self.refusal, self.notices, language)


def _preview_lines(refusal: GeoblenderError | None, notices: Iterable[Notice], language: str
                   ) -> tuple[tuple[str, bool], ...]:
    """Las líneas de una vista previa: el rechazo (en alerta) y los avisos y notas en su orden."""
    found: list[tuple[str, bool]] = []
    if refusal is not None:
        text = refusal.text_in(language) if isinstance(refusal, DesignError) else refusal.message
        found.append((text, True))
    found.extend((notice.text(language), notice.severity == "warning") for notice in notices)
    return tuple(found)


def stockpile_preview_steps(project: StoreProject, request: Any, version_uid: str | None, *,
                            budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """El :class:`StockpilePreview` de la detección ``request`` (``design.model.StockpileRequest``) **antes de calcularla** (RF-016-23)
    para la versión activa ``version_uid`` (uid o código; ``None``: sin versión, la detección de una superficie del proyecto, D-15), por
    pasos de ``budget_s`` como mucho: el último ``Progress`` lleva el resumen. Solo lee: la capa de marcas con sus campos, la rejilla del
    proyecto y el registro de las entidades (el código y el nombre únicos); **no** lee la superficie ni las máscaras, ni compila nada,
    ni escribe. Lo que de eso rechazaría la preparación de «Calcular» (``design.stockpile_store.prepare_detection``: la versión, el
    nombre repetido, la capa y sus campos, los márgenes, los polígonos, los materiales, los parámetros y las marcas solapadas) no es un
    error: es ``StockpilePreview.refusal``, con el mismo mensaje. Otros errores (una capa que no es de entidades: ``ValueError``) sí se
    lanzan al avanzar. Cerrar los pasos a mitad no deja nada."""
    from . import stockpile_store  # al usarlo: stockpile_store importa Notice de aquí

    return pace_progress(stockpile_store.preview_marks_units(project, request, version=version_uid), budget_s,
                         phase=_STOCKPILE_PHASE, running="Preparando la vista previa de las marcas…",
                         finished="Vista previa de las marcas lista", total=10)


def buttress_preview_steps(project: StoreProject, request: Any, version_uid: str, *,
                           budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """El :class:`ButtressPreview` del contrafuerte ``request`` (``design.model.ButtressRequest``) **antes de calcularlo** (RF-016-23)
    para la versión ``version_uid`` (uid o código), por pasos de ``budget_s`` como mucho: el último ``Progress`` lleva el resumen. Solo
    lee la capa de las zonas, la rejilla del proyecto y el registro de las entidades: no lee la partida, las máscaras ni el perfil, ni
    calcula ni escribe nada. Lo que rechazaría «Calcular» de la capa, la geometría, el resguardo y la partida es ``refusal`` (el mismo
    mensaje); la cota de coronación y el resguardo que aún no se han elegido (no tienen valor por defecto) se dicen, no se rechazan.
    Una versión que no existe es un ``ValueError`` al avanzar."""
    from . import supported_store  # al usarlo: supported_store importa Notice de aquí

    return pace_progress(supported_store.preview_buttress_units(project, request, version_uid), budget_s,
                         phase=_BUTTRESS_PHASE, running="Preparando la vista previa de la zona de coronación…",
                         finished="Vista previa de la zona de coronación lista", total=10)


# --- La vista previa de una pista (spec 017, T28; RF-017-26, RF-015-26, RF-017-09, RF-017-15, RF-017-17) -----------------------

_ROAD_PHASE = "preview_road"
_GRADIENT_TOLERANCE_PCT = 1e-9
"""Lo que puede pasar una pendiente (%) de un límite y seguir dentro de él (el margen de la rasante, ``road_gradient._GRADIENT_TOLERANCE``, en %)."""
STRETCH_MIN_M = 50.0
STRETCHES_MAX = 40
"""Cómo se parte la rasante para dibujarla: tramos de unos :data:`STRETCH_MIN_M` m y no más de :data:`STRETCHES_MAX` (con 5 km a 1 m, 40 tramos de 125 m: los que se leen en pantalla). Son **de dibujo**, no
una cifra minera: la rasante y su cálculo no cambian con ellas."""


class GradientStatus(StrEnum):
    """El estado de un tramo de la rasante frente a los límites del perfil (RF-017-26): ``WITHIN`` (su pendiente media no pasa de la media máxima pm y ningún paso pasa de la de diseño pd),
    ``ABOVE_MEAN`` (su media pasa de pm) y ``ABOVE_DESIGN`` (algún paso pasa de pd: lo que la rasante de «trazar» y «sobre un eje» nunca hace y el modo «eje 3D» avisa)."""

    WITHIN = "within"
    ABOVE_MEAN = "above_mean"
    ABOVE_DESIGN = "above_design"


@dataclass(frozen=True, slots=True)
class GradientStretch:
    """Un tramo de la rasante de una pista (RF-017-26): de la estación ``first`` a la ``last`` (índices de las estaciones, las dos incluidas; un tramo acaba en la estación en que empieza el siguiente), de la
    abscisa ``start_m`` a la ``end_m`` (m) y de la cota ``start_level_m`` a la ``end_level_m`` (m), su pendiente media ``gradient_pct`` (%, en valor absoluto: ``Σ|Δcota| / S``, D-7, la misma que la de la
    pista entera), su mayor paso entre estaciones ``max_gradient_pct`` (%) y su ``status`` frente a pd y pm."""

    first: int
    last: int
    start_m: float
    end_m: float
    start_level_m: float
    end_level_m: float
    gradient_pct: float
    max_gradient_pct: float
    status: GradientStatus

    @property
    def length_m(self) -> float:
        """La longitud del tramo (m)."""
        return self.end_m - self.start_m


def _check_positive(value: float, what: str) -> float:
    number = float(value)
    if not np.isfinite(number) or number <= 0.0:
        raise ValueError(f"{what} es un número positivo, no {value!r}")
    return number


def gradient_stretches(stations: Any, levels: Any, pd_pct: float, pm_pct: float, *, min_length_m: float = STRETCH_MIN_M,
                       max_count: int = STRETCHES_MAX) -> tuple[GradientStretch, ...]:
    """La rasante ``levels`` (m) en las estaciones ``stations`` (m desde el origen, estrictamente crecientes) partida en tramos de unos ``min_length_m`` m (como mucho ``max_count``; un eje más corto es uno solo) y
    cada uno con su estado frente a pd (``pd_pct``, %: la pendiente de diseño, que manda **sobre cada paso**) y pm (``pm_pct``, %: la media máxima, que manda **sobre la media del tramo**): ``ABOVE_DESIGN`` si
    algún paso del tramo pasa de pd, si no ``ABOVE_MEAN`` si su media pasa de pm, si no ``WITHIN``; un límite no se pasa por el ruido de la última cifra (10⁻⁹ %). Los tramos cubren el eje sin huecos: el
    primero empieza en la primera estación, el último acaba en la última y cada uno empieza donde acaba el anterior. La pendiente media es la de D-7 (``road_gradient.mean_gradient``). Solo dibuja: **no
    cambia ninguna cifra**. ``ValueError`` (error del programa) si las estaciones no crecen, la rasante no es de su forma o un límite no es positivo."""
    from .road_gradient import mean_gradient  # al usarlo: road_gradient importa Notice de aquí y es un módulo pesado

    s = np.asarray(stations, dtype=np.float64)
    z = np.asarray(levels, dtype=np.float64)
    if s.ndim != 1 or s.shape != z.shape or s.size < 2:
        raise ValueError(f"la rasante son dos vectores de la misma forma, de al menos dos estaciones: {s.shape} y {z.shape}")
    if not bool(np.isfinite(s).all() and np.isfinite(z).all()) or not bool((np.diff(s) > 0.0).all()):
        raise ValueError("las estaciones son números finitos estrictamente crecientes y la rasante, números finitos")
    pd = _check_positive(pd_pct, "la pendiente de diseño pd")
    pm = _check_positive(pm_pct, "la pendiente media máxima pm")
    shortest = _check_positive(min_length_m, "la longitud mínima de un tramo")
    if isinstance(max_count, bool) or int(max_count) != max_count or max_count < 1:
        raise ValueError(f"el número máximo de tramos es un entero de 1 en adelante, no {max_count!r}")
    count = int(min(max(1, round(float(s[-1] - s[0]) / shortest)), int(max_count), s.size - 1))
    bounds = np.unique(np.rint(np.linspace(0, s.size - 1, count + 1)).astype(np.int64))
    found: list[GradientStretch] = []
    for first, last in zip(bounds[:-1].tolist(), bounds[1:].tolist(), strict=True):
        piece, rise = s[first:last + 1], z[first:last + 1]
        steepest = float((np.abs(np.diff(rise)) / np.diff(piece)).max()) * 100.0
        mean = mean_gradient(piece, rise) * 100.0
        if steepest > pd + _GRADIENT_TOLERANCE_PCT:
            status = GradientStatus.ABOVE_DESIGN
        elif mean > pm + _GRADIENT_TOLERANCE_PCT:
            status = GradientStatus.ABOVE_MEAN
        else:
            status = GradientStatus.WITHIN
        found.append(GradientStretch(int(first), int(last), float(piece[0]), float(piece[-1]), float(rise[0]), float(rise[-1]), mean, steepest, status))
    return tuple(found)


def section_edges(points: Any, half_width_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Los dos bordes de la sección de un eje de puntos ``points`` (``(n, 2)`` absolutos, float64, en el sentido de la marcha): el **izquierdo** y el **derecho** (``(n, 2)`` cada uno), a ``half_width_m`` m
    (la semianchura de la sección) de cada punto, en la perpendicular a la dirección del eje ahí (la cuerda entre sus dos vecinos: en un arco es la tangente exacta; en los extremos, la del primer o último
    tramo; con puntos repetidos, la del más cercano que sí tiene dirección). Es la anchura de la sección **como se dibuja** (RF-017-26): la huella grabada en celdas es la de ``des_epr_``. ``ValueError`` si
    no hay dos puntos, no son (n, 2), la semianchura no es positiva o todos los puntos son el mismo."""
    p = np.asarray(points, dtype=np.float64)
    if p.ndim != 2 or p.shape[1] != 2 or p.shape[0] < 2:
        raise ValueError(f"un eje son al menos dos puntos (n, 2), no de forma {p.shape}")
    half = _check_positive(half_width_m, "la semianchura de la sección")
    tangent = np.empty_like(p)
    tangent[1:-1] = p[2:] - p[:-2]
    tangent[0] = p[1] - p[0]
    tangent[-1] = p[-1] - p[-2]
    length = np.hypot(tangent[:, 0], tangent[:, 1])
    good = length > 0.0
    if not bool(good.any()):
        raise ValueError("los puntos del eje son todos el mismo: no tiene dirección")
    index = np.arange(len(p))
    nearest = np.maximum.accumulate(np.where(good, index, -1))  # el último con dirección antes de cada punto (y el primero, para los del principio)
    nearest = np.where(nearest < 0, int(np.argmax(good)), nearest)
    tangent, length = tangent[nearest], length[nearest]
    normal = np.column_stack([-tangent[:, 1], tangent[:, 0]]) / length[:, None]  # a la izquierda del sentido de la marcha
    return p + half * normal, p - half * normal


@dataclass(frozen=True, slots=True)
class RoadPoint:
    """El origen o el destino de una pista en la vista previa (RF-017-26): ``which`` (``"origin"`` o ``"destination"``), su lugar absoluto (``x`` e ``y``, m, float64) y la cota de la rasante ahí
    (``level_m``; ``None`` si aún no se conoce: el destino de una rampa a una cota, que lo alcanza la ruta)."""

    which: str
    x: float
    y: float
    level_m: float | None = None


@dataclass(frozen=True, slots=True, eq=False)
class RoadAsk:
    """De qué pista se pide la vista previa (RF-017-26; una sola cosa): la que **se prepara** (``request``, la ``design.road_model.RoadRequest`` del diálogo de «Pista…»; una pista nueva con el código que
    tendría) o **una de la versión** (``code``, su código: su eje guardado con los parámetros vigentes de su perfil). Con ``request`` puede traer lo que ya hizo «Calcular»: la preparación (``prepared``, la
    ``design.road_store.PreparedRoad``: con ella no se repite) y el resultado (``outcome``, la ``design.road_model.RoadOutcome``: con él la vista previa es la de **tras calcular**; sin él, la de antes).
    **Una propuesta del trazado** («Proponer el trazado…», RF-017-28; T44, D-1) es ``propose=True`` con su ``request`` (y, tras «Calcular», ``prepared``, la ``design.road_store.PreparedProposal``, y ``outcome``,
    la ``design.road_model.ProposalOutcome``): **no es una entidad y no apoya nada**, así que se prepara como ella (:func:`~.road_store.prepare_propose_units`: sin la comprobación de que de cada
    superficie parte una sola entidad ni la cadena), no tiene sección y no es de la versión. Ni el resultado sin su petición, ni las dos peticiones a la vez, ni una propuesta de la versión: ``ValueError``."""

    request: Any = None
    code: str | None = None
    prepared: Any = None
    outcome: Any = None
    propose: bool = False

    def __post_init__(self) -> None:
        if (self.request is None) == (self.code is None):
            raise ValueError("la vista previa de una pista es de la que se prepara (su petición) o de una de la versión (su código), no de las dos ni de ninguna")
        if self.code is not None and (self.prepared is not None or self.outcome is not None):
            raise ValueError("lo que ya hizo «Calcular» (la preparación y el resultado) es de la pista que se prepara, no de una de la versión")
        if self.propose and self.code is not None:
            raise ValueError("una propuesta del trazado no es una entidad de la versión: su vista previa es la de su petición, no la de un código")


@dataclass(frozen=True, slots=True, eq=False)
class RoadPreview:
    """Lo que enseña la vista previa de una pista (RF-017-26): su ``name`` y su ``code`` (``RDW-001``; el que tendría), la ``version`` (su código) y el estado de sus máscaras (``masks``), el ``mode``
    (``trace``, ``on_axis`` o ``axis_3d``), la superficie de partida (``start_surface``, el nombre de su dato: sobre la que se dibuja), el nombre de su ``profile`` y el lado de las celdas (``cell_m``).

    **Antes de calcular**: el origen y el destino (``points``; el destino de una rampa a una cota no es un punto: lo alcanza la ruta), la línea que sigue (``line``: «sobre un eje» y «eje 3D»; ``(k, 2)``
    absolutos), la zona del destino por cota (``zone``: sus anillos; ``target_level_m`` y ``target_tolerance_m``), y **el pasillo** de la ruta (``corridor``: los anillos de los nodos de la red 2D en el
    pasillo, ``corridor_nodes``, con la malla ``mesh_m``, la holgura ``margin_m``, la cota inferior de la longitud ``lower_bound_m`` y si el origen es alcanzable, ``reachable``: ``None`` fuera de «trazar»).

    **Tras calcular** (``calculated``; lo que dejó «Calcular» o el eje guardado de una pista de la versión): el eje (``axis``: sus estaciones ``(n, 2)`` absolutas, con las curvas, en el sentido de la marcha,
    la abscisa 0 en el primero), ``stations`` y la rasante (``levels``), los dos bordes de la sección (``edges``: el izquierdo y el derecho), la longitud (``length_m``), el número de curvas y el radio mínimo
    (``curves`` y ``min_radius_m``; ``None`` si no se conocen), la pendiente media (``gradient_mean_pct``), la calzada y la sección (``carriageway_m`` y ``section_m``), pd y pm del perfil
    (``max_gradient_pct`` y ``max_mean_gradient_pct``) y los ``stretches`` (:func:`gradient_stretches`), y lo que se le apoya (``resting``: **solo** si la pista ya está en la versión).

    Con **máscaras que no están al día**, **sin resultado** (una pista sin calcular) o con el **rechazo** de la preparación (``refusal``: lo que rechazaría «Calcular», RF-015-08 y RF-017-04) no hay dibujo:
    solo el aviso (``notices`` y ``refusal``). :meth:`lines` es todo lo que dice, línea a línea."""

    name: str
    code: str
    version: str
    masks: MaskState
    mode: str = ""
    start_surface: str = ""
    profile: str = ""
    cell_m: float = 0.0
    points: tuple[RoadPoint, ...] = ()
    line: np.ndarray | None = None
    zone: tuple[np.ndarray, ...] = ()
    target_level_m: float | None = None
    target_tolerance_m: float | None = None
    mesh_m: float | None = None
    margin_m: float | None = None
    corridor: tuple[np.ndarray, ...] = ()
    corridor_nodes: int = 0
    lower_bound_m: float | None = None
    reachable: bool | None = None
    calculated: bool = False
    axis: np.ndarray | None = None
    stations: np.ndarray | None = None
    levels: np.ndarray | None = None
    edges: tuple[np.ndarray, np.ndarray] | None = None
    length_m: float = 0.0
    curves: int | None = None
    min_radius_m: float | None = None
    gradient_mean_pct: float | None = None
    carriageway_m: float = 0.0
    section_m: float = 0.0
    max_gradient_pct: float | None = None
    max_mean_gradient_pct: float | None = None
    stretches: tuple[GradientStretch, ...] = ()
    resting: tuple[RestingItem, ...] = ()
    notices: tuple[Notice, ...] = ()
    refusal: GeoblenderError | None = None

    @property
    def drawable(self) -> bool:
        """Si hay algo que dibujar (el origen o el destino, la línea o el eje): sin máscaras al día, sin resultado o rechazada, no."""
        return bool(self.points) or self.line is not None or self.axis is not None

    def lines(self, language: str = "es") -> tuple[tuple[str, bool], ...]:
        """Todo lo que dice la vista previa en ``language``, línea a línea con si va en alerta (como la de una plataforma): el rechazo de «Calcular», con los mismos mensajes (en alerta), y los avisos y
        notas en su orden."""
        return _preview_lines(self.refusal, self.notices, language)


def road_preview_steps(project: StoreProject, ask: RoadAsk, version_uid: str, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """El :class:`RoadPreview` de ``ask`` (:class:`RoadAsk`) para la versión ``version_uid`` (su uid), por pasos de ``budget_s`` como mucho: el último ``Progress`` lleva el resumen. **Solo lee**: la
    preparación entera de la pista (``design.road_store.prepare_road_units``: la capa de origen, la superficie de partida, las máscaras de la versión **al día** —no las compila: si faltan o están
    obsoletas lo dice— y los parámetros), la red 2D desde el destino y desde el origen y el pasillo (RF-017-09), o, tras calcular, lo que dejó «Calcular»; no calcula la ruta ni la rasante ni escribe
    nada (ni los parámetros, ni la operación, ni los datos). Un rechazo de la preparación (RF-015-08, RF-017-04: la capa, la geometría, el perfil, la partida, los parámetros…) no es un error: es
    ``RoadPreview.refusal``, con el mismo mensaje que «Calcular». Otros errores (una versión que no existe, una entidad que no es una pista de la versión: ``ValueError``) sí se lanzan al avanzar. Cerrar
    los pasos a mitad no deja nada."""
    if not isinstance(ask, RoadAsk):
        raise TypeError(f"la vista previa de una pista se pide con RoadAsk, no con {ask!r}")
    from . import road_store  # al usarlo: road_store importa Notice de aquí y es un módulo pesado

    return pace_progress(road_store.preview_road_units(project, ask, version_uid, budget_s=budget_s), budget_s, phase=_ROAD_PHASE, running="Preparando la vista previa de la pista…",
                         finished="Vista previa de la pista lista", total=10)


# --- La vista previa de la corta (spec 018, T29; HU-018-1, HU-018-4; RF-018-32, RF-015-26; plan 018 §5.5) ------------------------------------------------------------------------------------

_PIT_PHASE = "preview_pit"
PIT_COLOR_BY = ("bench", "type")
"""Cómo se colorean las polilíneas de una corta tras calcular: por banco o por tipo (pie, cresta)."""


@dataclass(frozen=True, slots=True, eq=False)
class PitAsk:
    """De qué corta se pide la vista previa (RF-018-32; una sola cosa): la que **se prepara** (``request``, la ``design.pit_model.PitRequest`` de «Nueva corta…») o **una de la versión** (``code``, su
    código). Con ``request`` puede traer lo que ya hizo «Calcular»: la preparación (``prepared``, la ``design.pit_store.PreparedPit``: con ella no se repite) y el resultado (``outcome``, la
    ``design.pit_model.PitOutcome``: la vista previa es la de **tras calcular**). ``by``: ``bench`` o ``type``, cómo se colorean las polilíneas. Lo que no cuadra: ``ValueError``."""

    request: Any = None
    code: str | None = None
    prepared: Any = None
    outcome: Any = None
    by: str = "bench"

    def __post_init__(self) -> None:
        if (self.request is None) == (self.code is None):
            raise ValueError("la vista previa de una corta es de la que se prepara (su petición) o de una de la versión (su código), no de las dos ni de ninguna")
        if self.code is not None and (self.prepared is not None or self.outcome is not None):
            raise ValueError("lo que ya hizo «Calcular» es de la corta que se prepara, no de una de la versión")
        if self.by not in PIT_COLOR_BY:
            raise ValueError(f"las polilíneas se colorean por {' o '.join(PIT_COLOR_BY)}, no por {self.by!r}")


@dataclass(frozen=True, slots=True, eq=False)
class PitShape:
    """Un polígono de la vista previa de una corta: su ``name``, sus anillos (``(k, 2)`` absolutos) y su cota ``level_m`` si la lleva."""

    name: str
    rings: tuple[np.ndarray, ...]
    level_m: float | None = None


@dataclass(frozen=True, slots=True)
class PitArrow:
    """La flecha de un rango de la roseta (RF-018-32): sale de ``(x, y)`` (absolutos) hacia el ``azimuth_deg`` (el medio del rango, desde el norte hacia el este: **hacia donde baja la cara**) y mide
    ``length_m`` m; lleva el rango (``from_deg``, ``to_deg``), la inclinación de cara ``face_deg``, la berma ``berm_m`` y el ``sector`` (``""``: la roseta de la corta)."""

    x: float
    y: float
    azimuth_deg: float
    length_m: float
    from_deg: float
    to_deg: float
    face_deg: float
    berm_m: float
    sector: str = ""


@dataclass(frozen=True, slots=True, eq=False)
class PitLine:
    """Una línea con su Z de la vista previa de una corta: su ``kind`` (``foot``, ``crest``, ``fixed`` o ``sky``), el ``bench`` (``None`` si no es de uno) y sus ``vertices`` ``(k, 3)`` absolutos."""

    kind: str
    bench: int | None
    vertices: np.ndarray
    closed: bool = False


@dataclass(frozen=True, slots=True, eq=False)
class PitRampLine:
    """El eje de una rampa (``axis`` ``(k, 3)``), con su código, el banco de arriba, su longitud en planta (m) y su pendiente media y máxima (%)."""

    code: str
    bench: int
    axis: np.ndarray
    length_m: float
    gradient_mean_pct: float
    gradient_max_pct: float


@dataclass(frozen=True, slots=True)
class PitStart:
    """El punto de inicio de una rampa leído de su capa (``x``, ``y`` absolutos)."""

    ramp: str
    x: float
    y: float
    name: str = ""


GUIDE_STATION_M = 50.0
"""Cada cuántos metros de eje se rotula la rasante de una rampa por guía en la vista previa (RF-032-23; plan 032 §5.5): **de dibujo**, no una
cifra minera."""


@dataclass(frozen=True, slots=True, eq=False)
class GuideCells:
    """Unas celdas de la rejilla de la vista previa de una rampa por guía (RF-032-23): la ventana de la rejilla, con el oeste y el norte de su
    primera celda (``west``, ``north``, absolutos) y el lado de las celdas (``dx``, ``dy``, m); en ella, las celdas elegidas (``mask``,
    booleana) y la cota a la que se dibuja cada una (``z``, m; ``NaN`` fuera)."""

    west: float
    north: float
    dx: float
    dy: float
    mask: np.ndarray
    z: np.ndarray

    @property
    def count(self) -> int:
        """Cuántas celdas son."""
        return int(np.count_nonzero(self.mask))

    @property
    def area_m2(self) -> float:
        """Su área (m²)."""
        return self.count * self.dx * self.dy

    def centres(self) -> np.ndarray:
        """El centro de cada celda elegida, ``(k, 2)`` absoluto (float64), fila a fila de norte a sur."""
        rows, cols = np.nonzero(self.mask)
        return np.column_stack([self.west + (cols + 0.5) * self.dx, self.north - (rows + 0.5) * self.dy])


@dataclass(frozen=True, slots=True)
class GuideMark:
    """Un lugar rotulado de una rampa por guía en la vista previa (RF-032-23): su ``kind`` —``start`` (el arranque), ``end`` (la llegada),
    ``station`` (la rasante cada :data:`GUIDE_STATION_M` m de eje), ``switchback`` (una revuelta, en su vértice), ``landing`` (un rellano,
    en su comienzo; ``number`` 0, el final)—, su lugar (``x``, ``y`` absolutos y ``z``, la cota a la que se dibuja; ``None``: sobre la
    superficie) y lo que dice: la abscisa (``station_m``), la cota (``level_m``; ``None``: el fondo de la corta), el número (del vértice o del
    rellano), la longitud (``length_m``) y el radio de eje (``radius_m``), lo que tenga."""

    kind: str
    x: float
    y: float
    z: float | None = None
    station_m: float | None = None
    level_m: float | None = None
    number: int | None = None
    length_m: float | None = None
    radius_m: float | None = None


@dataclass(frozen=True, slots=True, eq=False)
class PitGuideRamp:
    """Lo que dibuja la vista previa de una rampa por guía (spec 032, T15; RF-032-23): su ``code``, su ``name`` y su ``mode``, la guía
    (``guide``, ``(k, 2)`` absoluta: se dibuja discontinua) y el número en la capa de cada vértice (``numbers``), los lugares rotulados
    (``marks``) y los trozos de la guía **fuera** del corte admitido, sobre un intocable o en una zona sin rampa (``outside``, tramos
    ``(m, 2, 2)`` absolutos, y su longitud ``outside_m``: «Calcular» la rechazará así, RF-032-17).

    **Tras calcular** (``calculated``): el eje con su rasante (``axis``, ``(n, 3)``), el borde de la banda con su cota (``band``: anillos
    ``(m, 3)`` cerrados, con las revueltas, los apartaderos y el rellano final), cada rellano sobre el eje (``landings``: líneas ``(k, 3)``),
    la isla de cada revuelta (``islands``: anillos ``(k, 3)``), lo **retranqueado** (``setback``: las celdas del desmonte de más, a la cota
    de la corta con la rampa) y lo que va **en terraplén** (``fill``: las celdas de la banda por encima del apoyo más la tolerancia de D-8, a
    la de la rasante), con la longitud del eje, su pendiente media, el retranqueo máximo de la coronación y el desmonte de más y el terraplén."""

    code: str
    name: str
    mode: str
    guide: np.ndarray
    numbers: tuple[int, ...] = ()
    marks: tuple[GuideMark, ...] = ()
    outside: np.ndarray | None = None
    outside_m: float = 0.0
    calculated: bool = False
    axis: np.ndarray | None = None
    band: tuple[np.ndarray, ...] = ()
    landings: tuple[np.ndarray, ...] = ()
    islands: tuple[np.ndarray, ...] = ()
    setback: GuideCells | None = None
    fill: GuideCells | None = None
    length_m: float = 0.0
    gradient_mean_pct: float | None = None
    setback_m: float | None = None
    cut_m3: float | None = None
    fill_m3: float | None = None


@dataclass(frozen=True, slots=True, eq=False)
class PitPreview:
    """Lo que enseña la vista previa de una corta (RF-018-32): su ``name`` y su ``code``, la ``version``, el estado de las máscaras, el ``mode``, la superficie de partida (``start_surface``), el
    ``profile`` y el lado de las celdas (``cell_m``).

    **Antes de calcular**: los polígonos de fondo o de límite (``sources``), los de cada sector (``sectors``), una flecha por rango de roseta (``arrows``), el inicio de las rampas (``starts``), las zonas
    sin rampa (``noramp``: anillos) y los bancos fijados (``fixed``). **Tras calcular** (``calculated``): las ``polylines`` por banco o por tipo (``by``), la línea de cielo (``skyline``), el eje de
    cada rampa (``ramps``), los ``findings`` (``design.pit_model.Finding``, cada uno en su lugar), los números de banco (``bench_numbers``), el criterio que paró y el corte (``cut_m3``).
    **Las rampas por guía** (``guides``, :class:`PitGuideRamp`; spec 032, T15): antes de calcular, su guía; tras calcular, también su eje, su banda, sus rellanos, sus revueltas, lo
    retranqueado y el terraplén.

    Con las máscaras sin estar al día, o con el rechazo de «Calcular» (``refusal``), no hay dibujo, solo el aviso."""

    name: str
    code: str
    version: str
    masks: MaskState
    mode: str = ""
    start_surface: str = ""
    profile: str = ""
    cell_m: float = 0.0
    by: str = "bench"
    sources: tuple[PitShape, ...] = ()
    sectors: tuple[PitShape, ...] = ()
    arrows: tuple[PitArrow, ...] = ()
    starts: tuple[PitStart, ...] = ()
    noramp: tuple[np.ndarray, ...] = ()
    fixed: tuple[PitLine, ...] = ()
    calculated: bool = False
    polylines: tuple[PitLine, ...] = ()
    skyline: tuple[PitLine, ...] = ()
    ramps: tuple[PitRampLine, ...] = ()
    findings: tuple[Any, ...] = ()
    bench_numbers: tuple[int, ...] = ()
    stop: str | None = None
    cut_m3: float | None = None
    guides: tuple[PitGuideRamp, ...] = ()
    notices: tuple[Notice, ...] = ()
    refusal: GeoblenderError | None = None

    @property
    def drawable(self) -> bool:
        """Si hay algo que dibujar: sin máscaras al día, sin resultado o rechazada, no."""
        return bool(self.sources or self.sectors or self.arrows or self.starts or self.noramp or self.fixed or self.polylines or self.skyline or self.ramps
                    or self.guides)

    def lines(self, language: str = "es") -> tuple[tuple[str, bool], ...]:
        """Lo que dice la vista previa en ``language``, línea a línea con si va en alerta: **hasta** :data:`SUMMARY_PER_CODE` **avisos de cada código** y, tras ellos, «… y N avisos como éste»
        (T40c; H3-2: 21 avisos de una rampa tapaban media vista); todos van en el informe de la operación."""
        return _preview_lines(self.refusal, limit_notices(self.notices), language)


PIT_FINDING_LABELS = 8
"""Los hallazgos de una corta a los que la vista previa pone nombre junto a su cruz (T40c; H3-2: con 21 se solapaban); las cruces se dibujan todas. No es una cifra minera: es lo que se lee en la vista."""


def finding_labels(findings: Iterable[Any]) -> tuple[Any, ...]:
    """Los hallazgos de ``findings`` que llevan nombre en la vista previa (T40c; H3-2): **uno por lugar** (al metro: varios en el mismo punto se leerían uno sobre otro), el primero de cada uno, y
    como mucho :data:`PIT_FINDING_LABELS`, en su orden."""
    named: list[Any] = []
    seen: set[tuple[int, int]] = set()
    for item in findings:
        place = (round(float(item.place[0])), round(float(item.place[1])))
        if place in seen:
            continue
        seen.add(place)
        named.append(item)
        if len(named) >= PIT_FINDING_LABELS:
            break
    return tuple(named)


def pit_preview_steps(project: StoreProject, ask: PitAsk, version_uid: str, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """El :class:`PitPreview` de ``ask`` (:class:`PitAsk`) para la versión ``version_uid``, por pasos de ``budget_s`` como mucho: el último ``Progress`` lleva el resumen. **Solo lee** (RF-015-26): la
    preparación entera de la corta (``design.pit_store.prepare_pit_units``) o, tras calcular, lo que dejó «Calcular»; no calcula ni escribe nada. Un rechazo de la preparación no es un error: es
    ``PitPreview.refusal``. Cerrar los pasos a mitad no deja nada."""
    if not isinstance(ask, PitAsk):
        raise TypeError(f"la vista previa de una corta se pide con PitAsk, no con {ask!r}")
    from . import pit_preview  # al usarlo: pit_preview importa Notice de aquí y es un módulo pesado

    return pace_progress(pit_preview.preview_pit_units(project, ask, version_uid), budget_s, phase=_PIT_PHASE, running="Preparando la vista previa de la corta…",
                         finished="Vista previa de la corta lista", total=10)
