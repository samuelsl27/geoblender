# SPDX-License-Identifier: GPL-3.0-or-later
"""Mensajes del diseño (spec 013; plan 013 §5.1, §5.3.1 y §5.5; constitución, principio 10).

Cada rechazo, aviso o nota que ``design`` puede mostrar tiene un **código** estable en inglés con
el prefijo ``des.`` (``"des.profile_value_range"``), un ``msgid`` en inglés (también su versión
inglesa) y su texto en español, con marcadores de ``str.format`` con nombre en inglés, los mismos
en los dos. El texto nombra el objeto (el perfil, el sector), el campo (la clave del parámetro) y
el valor, y dice qué hacer; el marcador ``{value}`` es siempre el valor que se rechaza (el
``value`` de :class:`DesignError`) y ``{field}``, su campo.

- :class:`Message`: un mensaje del catálogo, con su gravedad (:data:`SEVERITIES`): ``"error"`` se
  lanza como :class:`DesignError`; ``"warning"`` se informa (el cálculo sigue); ``"note"`` es un
  texto corto que acompaña a una fila de una tabla o a un elemento de una lista. :data:`CATALOG`,
  todos; :data:`MESSAGES`, por código.
- :data:`CATALOG_ES`: ``msgid`` → español, para ``core.i18n.install`` al registrar.
- :func:`render`: el texto de un código con sus valores, en español o en inglés.
- :class:`DesignError`: el error para el usuario, con código, ``msgid``, valores (JSON), objeto,
  campo y valor (un ``GeoblenderError``) y, si las lleva, las notas que lo acompañan (T47).

Las cifras de un mensaje llegan ya redondeadas como números (:func:`render` los escribe en el
formato del idioma: coma decimal en español, punto en inglés). Cada tarea de la spec añade aquí los
códigos que necesite (semillas, sectores, envolventes…): los de los perfiles de banco
(RF-013-19, RF-013-20), el del talud impuesto por sector (RF-013-08), los de las superficies y las
zonas de un cálculo (RF-013-01, RF-013-16) y los de las semillas, el dominio de trabajo y lo que
dice la vista previa (RF-013-01 a RF-013-03) y los del rechazo y la marca de un sector con la
búsqueda de intocables pendiente (RF-013-05, RF-013-06), los de la comprobación de cada
envolvente (RF-013-15), los que la rechazan antes de calcular (RF-013-14, RF-013-16), el aviso de
la regularización entre sectores que baja la envolvente (RF-013-26, RF-013-30) y los de exportar
una rejilla a GeoTIFF (RF-013-34). Los de la 014 (plan 014 §5.1, T02) van al final, por
familias: ``des.quarry_*`` (sus parámetros, el recinto, las semillas, las capas, las dos
superficies y «explotación hasta la final»), ``des.floor_*``, ``des.conserve_*``,
``des.corridor_*``, ``des.edge_*``, ``des.fill_only_*`` y ``des.refit_*``. Los de las entidades de
diseño de la 015 (T02, plan 015 §5.1) van detrás de los de la 014: ``des.entity_*`` (el marco
común: nombre, parámetros, partida, falta de dato, lo que no se mueve) y ``des.platform_*`` (la
plataforma: su geometría, su rasante, su contrapendiente y lo que deja fuera de ella). Los de la 016
(plan 016 §5.1, T02) empiezan por ``des.chainless_start`` (nadie parte de la superficie de una entidad de un
tipo sin cadena; va aparte de ``des.entity_*``, que es la familia cerrada de la 015) y siguen, por familias y detrás
de los de la 015 (T03; RF-016-04 a 07, 12 a 15, 18 a 22), ``des.stockpile_*`` (la detección de acopios: el acopio que se
rechaza o se avisa, con su marca y su lugar), ``des.removal_*`` (la retirada, su pared y lo que se le apoya),
``des.buttress_*`` y ``des.body_*``, con el motivo de la restricción que declara cada tipo y la causa de «apoyo
retirado». Los de la 017
(plan 017 §5.1, T02; RF-017-04 a 07, 12, 14, 16 a 18 y 22) van al final, por familias: ``des.road_*`` (la pista: su geometría, su
perfil, sus cotas, lo que avisa de su partida y de su afección, «sin ruta» con sus tres causas y su tramo limitante, el radio
reducido, el desnivel, la pendiente media, el modo «eje 3D» y la calzada que no queda en su rasante) y ``des.access_*`` (la
accesibilidad: sus puntos de entrada, su capa, sus rejillas de bermas y, de T17, lo que avisa y resume al calcular); ninguno empieza por las familias cerradas de la 015 ni de la 016. Un campo
que es un texto de una lista cerrada que la persona ve (el papel de una superficie, el tipo de
geometría de una capa) llega ya en el idioma de quien lo llama: ``render`` no lo traduce; por
eso, lo que cambia con el idioma va en otro código (las partes que vacían el recinto, notas detrás
de ``des.quarry_area_empty``) y un mensaje que cuenta algo lleva su singular (``Message.count``,
T51: «en 1 zona», no «en 1 zonas»).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from ..core.errors import GeoblenderError
from ..core.i18n import LANGUAGES, placeholders
from ..gis.messages import MISSING_VALUE, JsonScalar, format_value, json_value

__all__ = [
    "CATALOG",
    "CATALOG_ES",
    "MESSAGES",
    "SEVERITIES",
    "DesignError",
    "Message",
    "lookup",
    "render",
]

SEVERITIES = ("error", "warning", "note")
"""Las gravedades de un mensaje: se lanza, se informa o acompaña a una fila o a una lista."""


@dataclass(frozen=True, slots=True)
class Message:
    """Un mensaje del catálogo: código ``des.*``, ``msgid`` en inglés, texto en español y
    gravedad (una de :data:`SEVERITIES`).

    Un mensaje que cuenta algo («en {zones} zonas») puede llevar su texto **en singular** (spec
    014, T51): ``count`` es el marcador del número y ``one_msgid`` y ``one_es``, el texto en
    inglés y en español cuando ese número es 1 («en 1 zona»), con los mismos marcadores que el
    plural; :func:`render` elige uno u otro."""

    code: str
    msgid: str
    es: str
    severity: str = "error"
    count: str = ""
    one_msgid: str = ""
    one_es: str = ""

    def templates(self, value: object = None) -> tuple[str, str]:
        """El ``msgid`` y el español que corresponden al número ``value`` de su marcador
        ``count``: los del singular si el mensaje lo tiene y ``value`` es 1; si no, los de
        siempre."""
        if self.count and value == 1 and not isinstance(value, bool):
            return self.one_msgid, self.one_es
        return self.msgid, self.es


CATALOG: tuple[Message, ...] = (
    # Perfiles de banco (RF-013-18, RF-013-19, RF-013-20; D-7, D-17) ---------------------------
    Message(
        "des.profile_name_missing",
        "Bench profile «{profile}» has no name; give it one, for example BANCO_8_65_5.",
        "El perfil de banco «{profile}» no tiene nombre; póngale uno, por ejemplo BANCO_8_65_5.",
    ),
    Message(
        "des.profile_name_repeated",
        "Bench profile «{profile}» has the name «{value}», which profile «{other}» already "
        "has; give each profile its own name.",
        "El perfil de banco «{profile}» se llama «{value}», como el perfil «{other}»; dé a cada "
        "perfil su propio nombre.",
    ),
    Message(
        "des.profile_value_missing",
        "Bench profile «{profile}»: «{field}» has no value and has no default; declare it in "
        "Design ▸ Parameters ▸ Bench profiles… before calculating.",
        "Perfil de banco «{profile}»: «{field}» no tiene valor ni lleva ninguno por defecto; "
        "declárelo en Diseño ▸ Parámetros ▸ Perfiles de banco… antes de calcular.",
    ),
    Message(
        "des.profile_value_range",
        "Bench profile «{profile}»: «{field}» = {value} is outside its range {range}; nothing "
        "is calculated with this profile.",
        "Perfil de banco «{profile}»: «{field}» = {value} está fuera de su rango {range}; no se "
        "calcula nada con este perfil.",
    ),
    Message(
        "des.profile_unresolved",
        "Bench profile «{profile}» is not resolved by the grid: in plan its face takes "
        "{face} m and its berm {berm} m, and the grid step is {step} m; a face or a berm "
        "narrower than a cell cannot be drawn.",
        "El perfil de banco «{profile}» no está resuelto por la rejilla: en planta su cara ocupa "
        "{face} m y su berma {berm} m, y el paso de la rejilla es {step} m; una cara o una berma "
        "más estrecha que una celda no se puede dibujar.",
        "warning",
    ),
    # Talud general máximo impuesto por un sector (RF-013-08; ADR-0029) ------------------------
    Message(
        "des.sector_slope_range",
        "Sector «{sector}»: the maximum general slope «{field}» = {value} is outside its range "
        "{range}.",
        "Sector «{sector}»: el talud general máximo «{field}» = {value} está fuera de su rango "
        "{range}.",
    ),
    # Superficies y zonas de un cálculo (RF-013-01, RF-013-16; T03) ----------------------------
    Message(
        "des.surface_mismatch",
        "«{surface}» ({role}) is not on the project grid: {detail} (project against surface; "
        "«{field}» of the surface = {value}). Bring it to the project grid with Topography ▸ "
        "Surfaces ▸ Project grid from a DTM… before calculating; nothing is calculated or "
        "recorded.",
        "«{surface}» ({role}) no está en la rejilla del proyecto: {detail} (proyecto frente a "
        "superficie; «{field}» de la superficie = {value}). Llévela a la rejilla del proyecto "
        "con Topografía ▸ Superficies ▸ Rejilla de proyecto desde un MDT… antes de calcular; no "
        "se calcula ni se registra nada.",
    ),
    Message(
        "des.surface_is_tin",
        "«{surface}» is a TIN: bring it to a grid first with Topography ▸ Surfaces ▸ "
        "DTM ⇄ TIN…; an envelope does not resample any surface.",
        "«{surface}» es un TIN: llévelo antes a una rejilla con Topografía ▸ Superficies ▸ "
        "MDT ⇄ TIN…; una envolvente no remuestrea ninguna superficie.",
    ),
    Message(
        "des.surface_other_version",
        "«{surface}» belongs to version {version}, not to the active version ({active}): "
        "choose a surface of the project or of the active version.",
        "«{surface}» es de la versión {version}, no de la activa ({active}): elija una "
        "superficie del proyecto o de la versión activa.",
    ),
    Message(
        "des.zone_unknown",
        "Zone «{zone}» is not among the zones of the compiled masks: choose a constraint that "
        "has a zone in Design ▸ Legal limits and constraints ▸ Constraints… or compile the "
        "masks again.",
        "La zona «{zone}» no está entre las de las máscaras compiladas: elija una restricción "
        "que tenga zona en Diseño ▸ Límites y restricciones ▸ Restricciones… o compile de "
        "nuevo las máscaras.",
    ),
    Message(
        "des.layer_not_polygons",
        "Layer «{layer}» holds {value}, not polygons: the cells of a zone come from a polygon "
        "layer of the project.",
        "La capa «{layer}» tiene {value}, no polígonos: las celdas de una zona salen de una "
        "capa de polígonos del proyecto.",
    ),
    # Semillas y dominio de trabajo (RF-013-01, RF-013-02; T04) --------------------------------
    Message(
        "des.seed_missing",
        "The {kind} seeds need «{field}»: choose it in Design ▸ Quarry ▸ Envelopes and "
        "benching… before calculating.",
        "Las semillas de tipo «{kind}» necesitan «{field}»: elíjalo en Diseño ▸ Cantera ▸ "
        "Envolventes y escalonado… antes de calcular.",
    ),
    Message(
        "des.seed_elevation",
        "The fixed elevation of the seeds «{field}» = {value} is not a finite number of metres; "
        "give a real elevation.",
        "La cota fija de las semillas «{field}» = {value} no es un número finito de metros; "
        "dé una cota real.",
    ),
    Message(
        "des.sector_unknown",
        "Sector «{value}» is not one of the search sectors of the project; choose one of "
        "{known} or declare the sectors again in Design ▸ Parameters ▸ Design sectors….",
        "El sector «{value}» no es uno de los sectores de búsqueda del proyecto; elija uno de "
        "{known} o declare de nuevo los sectores en Diseño ▸ Parámetros ▸ Sectores de diseño….",
    ),
    # Sectores con la búsqueda de intocables pendiente (RF-013-05, RF-013-06; T05) -------------
    Message(
        "des.sector_pending",
        "The work domain touches sectors with no current search for untouchables: {value}. "
        "Nothing is calculated or recorded until they are searched; search in Design ▸ Legal "
        "limits and constraints ▸ Find untouchable elements by sector….",
        "El dominio de trabajo toca sectores sin búsqueda de intocables vigente: {value}. No se "
        "calcula ni se registra nada hasta que se busquen; búsqueda en Diseño ▸ Límites y "
        "restricciones ▸ Buscar elementos intocables por sector….",
    ),
    Message(
        "des.sector_pending_mark",
        "Untouchables search pending in {sector}.",
        "Búsqueda de intocables pendiente en {sector}.",
        "warning",
    ),
    # La comprobación de cada envolvente (RF-013-15; T06): fallos del programa, nada se entrega -
    Message(
        "des.envelope_not_fixed_point",
        "Envelope «{envelope}» is not a fixed point: using it as a seed would still change the "
        "cell in row {row}, column {col} (x = {x} m, y = {y} m) by {value} m, more than "
        "{tolerance} m. Nothing is delivered or recorded; this is a fault of the program, so "
        "report it with the log.",
        "La envolvente «{envelope}» no es un punto fijo: usarla como semilla aún cambiaría la "
        "celda de la fila {row}, columna {col} (x = {x} m, y = {y} m) en {value} m, más de "
        "{tolerance} m. No se entrega ni se registra nada; es un fallo del programa, así que "
        "avíselo con el registro.",
    ),
    Message(
        "des.envelope_seed_above",
        "Envelope «{envelope}»: the seed cell in row {row}, column {col} (x = {x} m, y = {y} m) "
        "ends {value} m above the elevation of its seed, {seed} m, and an ascending envelope "
        "must not pass its seeds. Nothing is delivered or recorded; this is a fault of the "
        "program, so report it with the log.",
        "Envolvente «{envelope}»: la celda de semilla de la fila {row}, columna {col} "
        "(x = {x} m, y = {y} m) queda {value} m por encima de la cota de su semilla, {seed} m, y "
        "una envolvente ascendente no puede pasar de sus semillas. No se entrega ni se registra "
        "nada; es un fallo del programa, así que avíselo con el registro.",
    ),
    Message(
        "des.envelope_seed_below",
        "Envelope «{envelope}»: the seed cell in row {row}, column {col} (x = {x} m, y = {y} m) "
        "ends {value} m below the elevation of its seed, {seed} m, and a descending envelope "
        "must not fall under its seeds. Nothing is delivered or recorded; this is a fault of the "
        "program, so report it with the log.",
        "Envolvente «{envelope}»: la celda de semilla de la fila {row}, columna {col} "
        "(x = {x} m, y = {y} m) queda {value} m por debajo de la cota de su semilla, {seed} m, y "
        "una envolvente descendente no puede bajar de sus semillas. No se entrega ni se registra "
        "nada; es un fallo del programa, así que avíselo con el registro.",
    ),
    # Lo que se rechaza antes de calcular una envolvente (RF-013-14, RF-013-16; T07) ------------
    Message(
        "des.slope_range",
        "Envelope «{envelope}»: the slope «{field}» = {value} is not a number of degrees from 0 "
        "(included) to 90 (excluded); fix it in Design ▸ Quarry ▸ Envelopes and benching… before "
        "calculating; nothing is calculated or recorded.",
        "Envolvente «{envelope}»: la pendiente «{field}» = {value} no es un número de grados de 0 "
        "(incluido) a 90 (excluido); corríjala en Diseño ▸ Cantera ▸ Envolventes y escalonado… "
        "antes de calcular; no se calcula ni se registra nada.",
    ),
    Message(
        "des.mesh_factor_range",
        "Envelope «{envelope}»: the mesh factor «{field}» = {value} must be a number greater "
        "than 0 and at most 1; fix it in Design ▸ Quarry ▸ Envelopes and benching… before "
        "calculating; nothing is calculated or recorded.",
        "Envolvente «{envelope}»: el factor de malla «{field}» = {value} debe ser un número mayor "
        "que 0 y como mucho 1; corríjalo en Diseño ▸ Cantera ▸ Envolventes y escalonado… antes "
        "de calcular; no se calcula ni se registra nada.",
    ),
    Message(
        "des.reach_range",
        "Envelope «{envelope}»: the reach «{field}» = {value} m must be a number of metres "
        "greater than 0 (leave it empty for no reach); fix it in Design ▸ Quarry ▸ Envelopes and "
        "benching… before calculating; nothing is calculated or recorded.",
        "Envolvente «{envelope}»: el alcance «{field}» = {value} m debe ser un número de metros "
        "mayor que 0 (déjelo vacío para no limitarlo); corríjalo en Diseño ▸ Cantera ▸ "
        "Envolventes y escalonado… antes de calcular; no se calcula ni se registra nada.",
    ),
    Message(
        "des.exact_needs_constant_slope",
        "Envelope «{envelope}»: the exact Euclidean metric only accepts a constant slope, not "
        "the slope by sectors («{field}» = {value}); choose the 5×5 chamfer metric or a "
        "constant slope in Design ▸ Quarry ▸ Envelopes and benching… before calculating; "
        "nothing is calculated or recorded.",
        "Envolvente «{envelope}»: la euclídea exacta solo admite una pendiente constante, no la "
        "de los sectores («{field}» = {value}); elija la métrica chamfer 5×5 o una pendiente "
        "constante en Diseño ▸ Cantera ▸ Envolventes y escalonado… antes de calcular; no se "
        "calcula ni se registra nada.",
    ),
    Message(
        "des.seeds_empty",
        "Envelope «{envelope}»: the seeds have no cell with a finite elevation («{field}» = "
        "{value} cells; {nodata} cells of their zone have none), so there is nothing to start "
        "from; choose another surface or zone for the seeds in Design ▸ Quarry ▸ Envelopes and "
        "benching… before calculating; nothing is calculated or recorded.",
        "Envolvente «{envelope}»: las semillas no tienen ninguna celda con cota finita "
        "(«{field}» = {value} celdas; {nodata} celdas de su zona no la tienen), así que no hay "
        "de dónde partir; elija otra superficie o zona de semillas en Diseño ▸ Cantera ▸ "
        "Envolventes y escalonado… antes de calcular; no se calcula ni se registra nada.",
    ),
    Message(
        "des.domain_empty",
        "Envelope «{envelope}»: the work domain is empty («{field}» = {value} cells): the "
        "default domain of the masks, the fill-only strip and the chosen sectors or layer have "
        "no cell in common, so nothing would be delivered; choose another bound («Bound to») "
        "in Design ▸ Quarry ▸ Envelopes and benching… or review the limits in Design ▸ Legal "
        "limits and constraints ▸ Constraints… before calculating; nothing is calculated or "
        "recorded.",
        "Envolvente «{envelope}»: el dominio de trabajo está vacío («{field}» = {value} "
        "celdas): el dominio por defecto de las máscaras, la franja de solo relleno y los "
        "sectores o la capa elegidos no tienen ninguna celda en común, así que no se entregaría "
        "nada; elija otro acotado («Acotar a») en Diseño ▸ Cantera ▸ Envolventes y escalonado… "
        "o revise los límites en Diseño ▸ Límites y restricciones ▸ Restricciones… antes de "
        "calcular; no se calcula ni se registra nada.",
    ),
    # Lo que dice la vista previa (RF-013-03; T04): notas y avisos, nunca se lanzan ------------
    Message(
        "des.preview_seeds",
        "Seeds: {cells} cells ({area} m²), elevations {low} to {high} m; work domain: "
        "{hectares} ha; {outside} seed cells outside the work domain.",
        "Semillas: {cells} celdas ({area} m²), cotas {low} a {high} m; dominio: {hectares} ha; "
        "{outside} celdas de semilla fuera del dominio.",
        "note",
    ),
    Message(
        "des.preview_seeds_none",
        "Seeds: none, no cell has a finite elevation; work domain: {hectares} ha. Nothing can be "
        "calculated without seeds.",
        "Semillas: ninguna, ninguna celda tiene una cota finita; dominio: {hectares} ha. No se "
        "puede calcular sin semillas.",
        "warning",
    ),
    Message(
        "des.preview_domain",
        "Work domain: {cells} cells ({area} m²), {coverage} % of it with a seed.",
        "Dominio de trabajo: {cells} celdas ({area} m²), {coverage} % con semilla.",
        "note",
    ),
    Message(
        "des.preview_domain_empty",
        "The work domain is empty: the default domain of the masks, the fill-only strip and the "
        "chosen sectors or layer have no cell in common. Nothing can be calculated.",
        "El dominio de trabajo está vacío: el dominio por defecto de las máscaras, la franja de "
        "solo relleno y los sectores o la capa elegidos no tienen ninguna celda en común. No se "
        "puede calcular nada.",
        "warning",
    ),
    Message(
        "des.seeds_outside_domain",
        "{cells} seed cells ({area} m²) are outside the work domain: the envelope uses them but "
        "nothing is delivered there. Check the seed zone before calculating.",
        "{cells} celdas de semilla ({area} m²) están fuera del dominio de trabajo: la envolvente "
        "las usa, pero allí no se entrega nada. Revise la zona de las semillas antes de calcular.",
        "warning",
    ),
    Message(
        "des.seeds_without_data",
        "{cells} cells ({area} m²) of the seed zone have no finite elevation in «{surface}» and "
        "are not seeds.",
        "{cells} celdas ({area} m²) de la zona de las semillas no tienen una cota finita en "
        "«{surface}» y no son semillas.",
        "warning",
    ),
    Message(
        "des.preview_sectors",
        "Sectors the work domain touches: {sectors}.",
        "Sectores que toca el dominio de trabajo: {sectors}.",
        "note",
    ),
    Message(
        "des.preview_sector_pending",
        "Sector «{sector}»: untouchables search pending; nothing is calculated while the work "
        "domain touches it. Search in Design ▸ Legal limits and constraints ▸ Find "
        "untouchable elements by sector….",
        "Sector «{sector}»: búsqueda de intocables pendiente; no se calcula nada mientras el "
        "dominio de trabajo lo toque. Búsqueda en Diseño ▸ Límites y restricciones ▸ Buscar "
        "elementos intocables por sector….",
        "warning",
    ),
    Message(
        "des.preview_unassigned",
        "{cells} cells of the work domain ({area} m²) belong to no sector; they use the base "
        "profile.",
        "{cells} celdas del dominio de trabajo ({area} m²) no son de ningún sector; usan el "
        "perfil base.",
        "note",
    ),
    Message(
        "des.preview_masks_current",
        "Masks of {version}: up to date.",
        "Máscaras de {version}: al día.",
        "note",
    ),
    Message(
        "des.preview_masks_missing",
        "The masks of {version} have not been compiled, so the work domain cannot be shown; "
        "they are compiled before calculating (Design ▸ Legal limits and constraints ▸ "
        "Constraints…).",
        "Las máscaras de {version} no se han compilado, así que no se puede mostrar el dominio "
        "de trabajo; se compilan antes de calcular (Diseño ▸ Límites y restricciones ▸ "
        "Restricciones…).",
        "warning",
    ),
    Message(
        "des.preview_masks_stale",
        "The masks of {version} are stale: a constraint, a sector, a search or a parameter "
        "changed after compiling them, so the work domain cannot be shown; they are compiled "
        "again before calculating.",
        "Las máscaras de {version} están obsoletas: cambió una restricción, un sector, una "
        "búsqueda o un parámetro después de compilarlas, así que no se puede mostrar el dominio "
        "de trabajo; se compilan de nuevo antes de calcular.",
        "warning",
    ),
    # El informe de un diseño (RF-013-30; T12): avisos y notas, nunca se lanzan ----------------
    Message(
        "des.no_movement",
        "The design does not move any cell by more than the minimum thickness of {thickness} m: "
        "it is the start surface. Check that the seeds are on the side of the surface that the "
        "calculation can reach (below it to cut, above it to fill) and that the work domain has "
        "cells where moving earth is admitted.",
        "El diseño no mueve ninguna celda más del espesor mínimo de {thickness} m: es la "
        "superficie de partida. Compruebe que las semillas están del lado de la superficie al "
        "que llega el cálculo (por debajo para cortar, por encima para rellenar) y que el "
        "dominio de trabajo tiene celdas donde se admite mover tierra.",
        "warning",
    ),
    Message(
        "des.edge_movement",
        "{cells} cells ({area} m²) with movement are on the edge of the grid, so the result is cut "
        "off by it and would go on beyond. Widen the project grid or review the seeds and the "
        "slope before creating the design.",
        "{cells} celdas ({area} m²) con movimiento están en el borde de la rejilla, así que el "
        "resultado queda cortado por ella y seguiría más allá. Amplíe la rejilla del proyecto o "
        "revise las semillas y la pendiente antes de crear el diseño.",
        "warning",
    ),
    Message(
        "des.slope_over_face",
        "{cells} cells with movement are steeper than the face of their profile plus the face "
        "tolerance; the worst is {max}° against a limit of {limit}° (face + {tolerance}°), at "
        "x = {x} m, y = {y} m. Check the profile, the mesh factor and the walls against the "
        "forbidden areas (the edge step).",
        "{cells} celdas con movimiento pasan de la cara de su perfil más la tolerancia de cara; "
        "la peor, {max}° frente a un límite de {limit}° (cara + {tolerance}°), en x = {x} m, "
        "y = {y} m. Revise el perfil, el factor de malla y las paredes contra lo prohibido (el "
        "salto en el borde).",
        "warning",
    ),
    Message(
        "des.regularization_lowered",
        "The regularization between sectors with different general slopes lowered the envelope "
        "by more than the tolerance in {cells} cells (by up to {drop} m; sectors: {sectors}), "
        "because there the envelope is steeper than {slope}°, the steepest general slope of the "
        "sectors involved. The stepped design follows the lowered envelope: in cut it can end up "
        "below the recorded envelope in those cells, and in fill it fills less than it. "
        "Calculate the envelope with «Slope of each sector» or raise the maximum general slope "
        "imposed on the sector.",
        "La regularización entre sectores con taludes generales distintos bajó la envolvente más "
        "que la tolerancia en {cells} celdas (hasta {drop} m; sectores: {sectors}), porque allí "
        "la envolvente es más empinada que {slope}°, el talud general más empinado de los "
        "sectores implicados. El escalonado sigue a la envolvente bajada: en corte puede quedar "
        "por debajo de la envolvente registrada en esas celdas y en relleno rellena menos que "
        "ella. Calcule la envolvente con «Talud de cada sector» o suba el talud general máximo "
        "impuesto del sector.",
        "warning",
    ),
    Message(
        "des.magnitude_cut",
        "The cut ({current} m³) is {ratio} times the {previous} m³ of «{operation}» in the "
        "frozen revision {revision}, above the warning threshold of {threshold} times. Check the "
        "seeds, the slope and the work domain.",
        "El desmonte ({current} m³) es {ratio} veces los {previous} m³ de «{operation}» en la "
        "revisión congelada {revision}, por encima del umbral de aviso de {threshold} veces. "
        "Revise las semillas, la pendiente y el dominio de trabajo.",
        "warning",
    ),
    Message(
        "des.magnitude_fill",
        "The fill ({current} m³) is {ratio} times the {previous} m³ of «{operation}» in the "
        "frozen revision {revision}, above the warning threshold of {threshold} times. Check the "
        "seeds, the slope and the work domain.",
        "El terraplén ({current} m³) es {ratio} veces los {previous} m³ de «{operation}» en la "
        "revisión congelada {revision}, por encima del umbral de aviso de {threshold} veces. "
        "Revise las semillas, la pendiente y el dominio de trabajo.",
        "warning",
    ),
    Message(
        "des.magnitude_no_reference",
        "No frozen revision of the version has an operation like «{operation}» (same type and "
        "name), so the cut and the fill are not compared with an earlier one.",
        "Ninguna revisión congelada de la versión tiene una operación como «{operation}» (mismo "
        "tipo y nombre), así que el desmonte y el terraplén no se comparan con uno anterior.",
        "note",
    ),
    # Registrar el resultado al confirmar (RF-013-04, RF-013-17, RF-013-31; T14) ---------------
    Message(
        "des.operation_name_repeated",
        "«{value}» is already the name of an operation of the design in {version}: its data "
        "«{dataset}» is alive. Choose another name, or recalculate that operation; nothing is "
        "calculated or recorded.",
        "«{value}» ya es el nombre de una operación del diseño en {version}: su dato "
        "«{dataset}» está vigente. Elija otro nombre, o recalcule esa operación; no se calcula "
        "ni se registra nada.",
    ),
    Message(
        "des.operation_name_repeated_project",
        "«{value}» is already the name of an operation of the design in the project: its data "
        "«{dataset}» is alive. Choose another name, or recalculate that operation; nothing is "
        "calculated or recorded.",
        "«{value}» ya es el nombre de una operación del diseño en el proyecto: su dato "
        "«{dataset}» está vigente. Elija otro nombre, o recalcule esa operación; no se calcula "
        "ni se registra nada.",
    ),
    Message(
        "des.input_changed",
        "«{value}» changed after the calculation started, so the result no longer matches it. "
        "Calculate again; nothing is recorded.",
        "«{value}» cambió después de empezar el cálculo, así que el resultado ya no le "
        "corresponde. Calcule de nuevo; no se registra nada.",
    ),
    # Recalcular y reproducir con lo que dicen los ajustes (RF-013-17, RF-013-21; T15) ---------
    Message(
        "des.profile_unassigned",
        "Sector {value} has no profile and imposes no slope, and the envelope uses the slope of "
        "each sector: assign it a profile (or a base profile) in Design ▸ Envelopes and "
        "benching…; nothing is calculated or recorded.",
        "El sector {value} no tiene perfil ni impone ningún talud, y la envolvente usa el talud de "
        "cada sector: asígnele un perfil (o un perfil base) en Diseño ▸ Envolventes y "
        "escalonado…; no se calcula ni se registra nada.",
    ),
    Message(
        "des.anchor_nodata",
        "The grid of anchors «{value}» has no elevation in {cells} cells of the stepped surface; "
        "every cell of the work domain needs an anchor. Use a grid that covers it, or the anchor "
        "of the profile; nothing is calculated or recorded.",
        "La rejilla de anclas «{value}» no tiene cota en {cells} celdas de la superficie que se "
        "escalona; cada celda del dominio de trabajo necesita un ancla. Use una rejilla que lo "
        "cubra, o el ancla del perfil; no se calcula ni se registra nada.",
    ),
    # Exportar a GeoTIFF (RF-013-34; T19) --------------------------------------------------------
    Message(
        "des.export_unknown",
        "Version {version} has no grid «{value}» of the design to export ({dataset}): choose an "
        "envelope, a design surface or a berm grid calculated in that version; nothing has been "
        "written.",
        "La versión {version} no tiene la rejilla «{value}» del diseño para exportar "
        "({dataset}): elija una envolvente, una superficie de diseño o una rejilla de bermas "
        "calculada en esa versión; no se ha escrito nada.",
    ),
    # La rasante de una pista a CSV (spec 017, T27; RF-017-27).
    Message(
        "des.export_road_unknown",
        "Version {version} has no haul road «{value}» calculated whose gradient line can be exported ({dataset}): choose a road calculated in that version; nothing has been written.",
        "La versión {version} no tiene la pista «{value}» calculada de la que exportar su rasante ({dataset}): elija una pista calculada en esa versión; no se ha escrito nada.",
    ),
    # Los hallazgos de una corta a CSV (spec 018, T27; RF-018-33).
    Message(
        "des.export_pit_unknown",
        "Version {version} has no pit «{value}» calculated whose findings can be exported ({dataset}): choose a pit calculated in that version; nothing has been written.",
        "La versión {version} no tiene la corta «{value}» calculada de la que exportar sus hallazgos ({dataset}): elija una corta calculada en esa versión; no se ha escrito nada.",
    ),
    Message(
        "des.export_not_grid",
        "«{value}» is not a live grid of the design (an envelope, a design surface or a berm "
        "grid of a version): choose one in the view; nothing has been written.",
        "«{value}» no es una rejilla viva del diseño (una envolvente, una superficie de diseño "
        "o una rejilla de bermas de una versión): elíjala en la vista; no se ha escrito nada.",
    ),
    Message(
        "des.export_read_only_project",
        "The project «{project}» is open read-only: export «{value}» outside the project; "
        "nothing has been written.",
        "El proyecto «{project}» está abierto en solo lectura: exporte «{value}» fuera del "
        "proyecto; no se ha escrito nada.",
    ),
    # Cantera con dos superficies (spec 014, T02; plan 014 §5.1) ===============================
    # Sus parámetros (plan 014 §5.2.2; D-9) ----------------------------------------------------
    Message(
        "des.quarry_param_missing",
        "«{field}» has no value and has no default; declare it with its origin in Project ▸ "
        "Project parameters… before calculating.",
        "«{field}» no tiene valor ni lleva ninguno por defecto; declárelo con su origen en "
        "Proyecto ▸ Parámetros del proyecto… antes de calcular.",
    ),
    Message(
        "des.quarry_param_range",
        "«{field}» = {value} is outside its range {range}; change it in Project ▸ Project "
        "parameters… before calculating.",
        "«{field}» = {value} está fuera de su rango {range}; cámbielo en Proyecto ▸ Parámetros "
        "del proyecto… antes de calcular.",
    ),
    # Recinto, semillas y capas (RF-014-01 a RF-014-03; spec §7; plan §5.2.1) ------------------
    Message(
        "des.quarry_area_empty",
        "The excavation area of version {version} is empty: no cell is both admitted to cut by "
        "its masks and has terrain data. Review the limit and the constraints; nothing is "
        "calculated or recorded. What empties it:",
        "El recinto excavable de la versión {version} está vacío: ninguna celda tiene a la vez "
        "corte admitido por sus máscaras y dato de terreno. Revise el límite y las "
        "restricciones; no se calcula ni se registra nada. Lo que lo vacía:",
    ),
    # Lo que vacía el recinto, una nota por parte detrás del error (RF-014-01; T51) ----------
    Message(
        "des.quarry_area_outside_limit",
        "Action perimeter outside the legal limit: {area} m².",
        "Perímetro de actuación fuera del límite legal: {area} m².",
        "note",
    ),
    Message(
        "des.quarry_area_untouchable",
        "Untouchables and exclusions: {area} m².",
        "Intocables y exclusiones: {area} m².",
        "note",
    ),
    Message(
        "des.quarry_area_inner_band",
        "Buffer inside the limit: {area} m².",
        "Resguardo hacia dentro del límite: {area} m².",
        "note",
    ),
    Message(
        "des.quarry_area_no_cut",
        "Zones with no cut, fill only or restoration only: {area} m².",
        "Zonas sin corte, solo relleno o solo restauración: {area} m².",
        "note",
    ),
    Message(
        "des.quarry_area_no_terrain",
        "Cells without terrain data: {area} m².",
        "Celdas sin dato de terreno: {area} m².",
        "note",
    ),
    Message(
        "des.quarry_area_no_perimeter",
        "The action perimeter has no cell in the grid.",
        "El perímetro de actuación no tiene ninguna celda en la rejilla.",
        "note",
    ),
    Message(
        "des.quarry_seeds_outside",
        "{cells} seed cells ({area} m²) in {groups} groups fall outside the crown and the zones "
        "to hold: seeding there raises the floors. Confirm to calculate with them, or choose "
        "the seeds «Crown and zones to hold».",
        "{cells} celdas de semillas ({area} m²) en {groups} grupos caen fuera de la coronación y "
        "de las zonas a sostener: sembrar allí sube los fondos. Confirme para calcular con "
        "ellas, o elija las semillas «Coronación y zonas a sostener».",
        "warning",
        count="groups",
        one_msgid="{cells} seed cells ({area} m²) in {groups} group fall outside the crown and the "
        "zones to hold: seeding there raises the floors. Confirm to calculate with them, or "
        "choose the seeds «Crown and zones to hold».",
        one_es="{cells} celdas de semillas ({area} m²) en {groups} grupo caen fuera de la "
        "coronación y de las zonas a sostener: sembrar allí sube los fondos. Confirme para "
        "calcular con ellas, o elija las semillas «Coronación y zonas a sostener».",
    ),
    Message(
        "des.quarry_seed_group",
        "Group {group}: {cells} cells, {area} m², centre at x = {x} m, y = {y} m.",
        "Grupo {group}: {cells} celdas, {area} m², centro en x = {x} m, y = {y} m.",
        "note",
        count="cells",
        one_msgid="Group {group}: {cells} cell, {area} m², centre at x = {x} m, y = {y} m.",
        one_es="Grupo {group}: {cells} celda, {area} m², centro en x = {x} m, y = {y} m.",
    ),
    Message(
        "des.quarry_layer_field",
        "Layer «{layer}» has no numeric field «{value}»: choose one of its fields ({fields}); "
        "nothing is calculated.",
        "La capa «{layer}» no tiene el campo numérico «{value}»: elija uno de sus campos "
        "({fields}); no se calcula nada.",
    ),
    # Lo que dice la vista previa de la cantera (RF-014-04; T12): notas, nunca se lanzan --------
    Message(
        "des.quarry_preview_area",
        "Excavation area: {cells} cells ({area} m², {hectares} ha).",
        "Recinto excavable: {cells} celdas ({area} m², {hectares} ha).",
        "note",
        count="cells",
        one_msgid="Excavation area: {cells} cell ({area} m², {hectares} ha).",
        one_es="Recinto excavable: {cells} celda ({area} m², {hectares} ha).",
    ),
    Message(
        "des.quarry_preview_crown",
        "Crown: ring of {ring} cells outside the excavation area, {cells} cells ({area} m²).",
        "Coronación: anillo de {ring} celdas fuera del recinto, {cells} celdas ({area} m²).",
        "note",
        count="ring",
        one_msgid="Crown: ring of {ring} cell outside the excavation area, {cells} cells "
        "({area} m²).",
        one_es="Coronación: anillo de {ring} celda fuera del recinto, {cells} celdas ({area} m²).",
    ),
    Message(
        "des.quarry_preview_hold",
        "Zones to hold (untouchable and no cut): {cells} cells ({area} m²).",
        "Zonas a sostener (intocables y sin corte): {cells} celdas ({area} m²).",
        "note",
        count="cells",
        one_msgid="Zones to hold (untouchable and no cut): {cells} cell ({area} m²).",
        one_es="Zonas a sostener (intocables y sin corte): {cells} celda ({area} m²).",
    ),
    Message(
        "des.quarry_preview_floors",
        "Floors of «{layer}» («{field}»): {polygons} polygons, {cells} cells ({area} m²), "
        "elevations {low} to {high} m.",
        "Fondos de «{layer}» («{field}»): {polygons} polígonos, {cells} celdas ({area} m²), "
        "cotas {low} a {high} m.",
        "note",
        count="polygons",
        one_msgid="Floors of «{layer}» («{field}»): {polygons} polygon, {cells} cells ({area} m²), "
        "elevations {low} to {high} m.",
        one_es="Fondos de «{layer}» («{field}»): {polygons} polígono, {cells} celdas ({area} m²), "
        "cotas {low} a {high} m.",
    ),
    Message(
        "des.quarry_preview_ceilings",
        "Zones to conserve, which seed the conservation ceilings ({zones}): {cells} cells "
        "({area} m²).",
        "Zonas a conservar, que siembran los techos de conservación ({zones}): {cells} celdas "
        "({area} m²).",
        "note",
        count="cells",
        one_msgid="Zones to conserve, which seed the conservation ceilings ({zones}): {cells} cell "
        "({area} m²).",
        one_es="Zonas a conservar, que siembran los techos de conservación ({zones}): {cells} "
        "celda ({area} m²).",
    ),
    Message(
        "des.quarry_preview_corridors",
        "Corridors of «{layer}»: {corridors} lines, {cells} cells ({area} m²), {length} m of "
        "axis.",
        "Corredores de «{layer}»: {corridors} líneas, {cells} celdas ({area} m²), {length} m de "
        "eje.",
        "note",
        count="corridors",
        one_msgid="Corridors of «{layer}»: {corridors} line, {cells} cells ({area} m²), {length} m "
        "of axis.",
        one_es="Corredores de «{layer}»: {corridors} línea, {cells} celdas ({area} m²), {length} m "
        "de eje.",
    ),
    # La métrica de cada superficie (RF-014-12; T45): solo el chamfer 5×5 ---------------------
    Message(
        "des.quarry_final_exact",
        "Quarry «{quarry}»: the final surface asks for the exact Euclidean metric («{field}» = "
        "{value}), which only accepts a constant slope, and each surface of a quarry follows "
        "the slope of its sectors: use the 5×5 chamfer; nothing is calculated or recorded.",
        "Cantera «{quarry}»: la superficie final pide la euclídea exacta («{field}» = {value}), "
        "que solo admite una pendiente constante, y cada superficie de una cantera va con la "
        "pendiente de sus sectores: use el chamfer 5×5; no se calcula ni se registra nada.",
    ),
    Message(
        "des.quarry_exploitation_exact",
        "Quarry «{quarry}»: the exploitation surface asks for the exact Euclidean metric "
        "(«{field}» = {value}), which only accepts a constant slope, and each surface of a "
        "quarry follows the slope of its sectors: use the 5×5 chamfer; nothing is calculated or "
        "recorded.",
        "Cantera «{quarry}»: la superficie de explotación pide la euclídea exacta («{field}» = "
        "{value}), que solo admite una pendiente constante, y cada superficie de una cantera va "
        "con la pendiente de sus sectores: use el chamfer 5×5; no se calcula ni se registra "
        "nada.",
    ),
    # Las dos superficies y «explotación hasta la final» (RF-014-14, RF-014-17) ----------------
    Message(
        "des.quarry_order_broken",
        "Program error: at x = {x} m, y = {y} m the final surface ({final} m), the exploitation "
        "surface ({exploitation} m) and the terrain ({terrain} m) do not keep final ≤ "
        "exploitation ≤ terrain within 1 mm; nothing is created. Report it with the project.",
        "Error del programa: en x = {x} m, y = {y} m la superficie final ({final} m), la de "
        "explotación ({exploitation} m) y el terreno ({terrain} m) no cumplen final ≤ "
        "explotación ≤ terreno a 1 mm; no se crea nada. Comuníquelo con el proyecto.",
    ),
    # Una superficie de la cantera que no mueve nada (RF-014-12, RF-014-18; T61, el H3): se mide
    # sobre la superficie que se crea (con la regla de orden y «explotación hasta la final»), no
    # sobre el escalonado de un lado, y nombra la superficie (``des.no_movement`` es de la 013).
    Message(
        "des.quarry_final_no_movement",
        "The final surface of «{quarry}» does not move any cell by more than the minimum "
        "thickness of {thickness} m: it is the start surface. Check that its seeds are below "
        "the start surface and that the excavation boundary has cells where cutting is admitted.",
        "La superficie final de «{quarry}» no mueve ninguna celda más del espesor mínimo de "
        "{thickness} m: es la superficie de partida. Compruebe que sus semillas quedan por debajo "
        "de la superficie de partida y que el recinto excavable tiene celdas donde se admite "
        "cortar.",
        "warning",
    ),
    Message(
        "des.quarry_exploitation_no_movement",
        "The exploitation surface of «{quarry}» does not move any cell by more than the minimum "
        "thickness of {thickness} m: it is the start surface. Check that its seeds are below "
        "the start surface and that the excavation boundary has cells where cutting is admitted.",
        "La superficie de explotación de «{quarry}» no mueve ninguna celda más del espesor mínimo "
        "de {thickness} m: es la superficie de partida. Compruebe que sus semillas quedan por "
        "debajo de la superficie de partida y que el recinto excavable tiene celdas donde se "
        "admite cortar.",
        "warning",
    ),
    Message(
        "des.quarry_unsplit_zones",
        "The exploitation does not reach the final surface in {zones} zones: {area} ha and "
        "{volume} m³ of doubled surface over {threshold} m on unexploited terrain, in zones of "
        "more than {min_area} ha. Use «Exploitation down to the final» to lower it there with "
        "anchored benches.",
        "La explotación no llega a la final en {zones} zonas: {area} ha y {volume} m³ de "
        "desdoblado de más de {threshold} m sobre terreno sin explotar, en zonas de más de "
        "{min_area} ha. Use «Explotación hasta la final» para bajarla allí con bancos anclados.",
        "warning",
        count="zones",
        one_msgid="The exploitation does not reach the final surface in {zones} zone: {area} ha "
        "and {volume} m³ of doubled surface over {threshold} m on unexploited terrain, in a zone "
        "of more than {min_area} ha. Use «Exploitation down to the final» to lower it there with "
        "anchored benches.",
        one_es="La explotación no llega a la final en {zones} zona: {area} ha y {volume} m³ de "
        "desdoblado de más de {threshold} m sobre terreno sin explotar, en una zona de más de "
        "{min_area} ha. Use «Explotación hasta la final» para bajarla allí con bancos anclados.",
    ),
    Message(
        "des.quarry_unsplit_zone",
        "Zone {zone}: {area} ha, {volume} m³, centre at x = {x} m, y = {y} m.",
        "Zona {zone}: {area} ha, {volume} m³, centro en x = {x} m, y = {y} m.",
        "note",
    ),
    # Lo que queda tras «explotación hasta la final» en las zonas tratadas (T57, hallazgo F-19):
    # la cota de ancla inmediatamente por encima de la final deja menos de un banco y el aviso no
    # vuelve a ofrecer el modo (RF-014-17, RF-014-18).
    Message(
        "des.quarry_unsplit_remaining",
        "After «Exploitation down to the final», the exploitation still does not reach the final "
        "surface in {zones} zones within the treated ones: {area} ha and {volume} m³ of doubled "
        "surface over {threshold} m on unexploited terrain, in zones of more than {min_area} ha. "
        "It is less than one bench height: the mode does not go below the anchor level "
        "immediately above the final, and there that level leaves the terrain unexploited.",
        "Tras «Explotación hasta la final», la explotación sigue sin llegar a la final en {zones} "
        "zonas dentro de las tratadas: {area} ha y {volume} m³ de desdoblado de más de "
        "{threshold} m sobre terreno sin explotar, en zonas de más de {min_area} ha. Es menos de "
        "una altura de banco: el modo no baja de la cota de ancla inmediatamente por encima de la "
        "final, y allí esa cota deja el terreno sin explotar.",
        "warning",
        count="zones",
        one_msgid="After «Exploitation down to the final», the exploitation still does not reach "
        "the final surface in {zones} zone within the treated ones: {area} ha and {volume} m³ of "
        "doubled surface over {threshold} m on unexploited terrain, in a zone of more than "
        "{min_area} ha. It is less than one bench height: the mode does not go below the anchor "
        "level immediately above the final, and there that level leaves the terrain unexploited.",
        one_es="Tras «Explotación hasta la final», la explotación sigue sin llegar a la final en "
        "{zones} zona dentro de las tratadas: {area} ha y {volume} m³ de desdoblado de más de "
        "{threshold} m sobre terreno sin explotar, en una zona de más de {min_area} ha. Es menos "
        "de una altura de banco: el modo no baja de la cota de ancla inmediatamente por encima de "
        "la final, y allí esa cota deja el terreno sin explotar.",
    ),
    Message(
        "des.quarry_to_final",
        "«Exploitation down to the final» in {zones} zones ({area} ha): {volume} m³ pass from "
        "the doubled surface to the exploitation, with benches anchored at its levels.",
        "«Explotación hasta la final» en {zones} zonas ({area} ha): {volume} m³ pasan del "
        "desdoblado a la explotación, con bancos anclados a sus cotas.",
        "note",
        count="zones",
        one_msgid="«Exploitation down to the final» in {zones} zone ({area} ha): {volume} m³ pass "
        "from the doubled surface to the exploitation, with benches anchored at its levels.",
        one_es="«Explotación hasta la final» en {zones} zona ({area} ha): {volume} m³ pasan del "
        "desdoblado a la explotación, con bancos anclados a sus cotas.",
    ),
    # Fondos (RF-014-05, RF-014-06) -------------------------------------------------------------
    Message(
        "des.floor_overlap",
        "Layer «{layer}»: floor polygons {value} and {other} overlap in {cells} cells; correct "
        "the layer in QGIS (no level is chosen for them) and calculate again.",
        "Capa «{layer}»: los polígonos de fondo {value} y {other} se solapan en {cells} celdas; "
        "corrija la capa en QGIS (no se elige ninguna cota por ellos) y calcule de nuevo.",
        count="cells",
        one_msgid="Layer «{layer}»: floor polygons {value} and {other} overlap in {cells} cell; "
        "correct the layer in QGIS (no level is chosen for them) and calculate again.",
        one_es="Capa «{layer}»: los polígonos de fondo {value} y {other} se solapan en {cells} "
        "celda; corrija la capa en QGIS (no se elige ninguna cota por ellos) y calcule de nuevo.",
    ),
    Message(
        "des.floor_level",
        "Layer «{layer}», polygon {polygon}: «{field}» = {value} is missing or outside the "
        "terrain elevations ± 1 000 m ({low} to {high} m); correct it in QGIS (no level is "
        "chosen for it); nothing is calculated.",
        "Capa «{layer}», polígono {polygon}: «{field}» = {value} falta o está fuera de las cotas "
        "del terreno ± 1.000 m (de {low} a {high} m); corríjalo en QGIS (no se elige ninguna "
        "cota por él); no se calcula nada.",
    ),
    Message(
        "des.floor_above_terrain",
        "{area} m² of the floors are above the terrain: there is no cut there (the surface "
        "never goes above the terrain).",
        "{area} m² de los fondos quedan por encima del terreno: allí no hay corte (la "
        "superficie nunca supera el terreno).",
        "warning",
    ),
    # Zonas a conservar (RF-014-07, RF-014-08) --------------------------------------------------
    Message(
        "des.conserve_moved",
        "The design moves {volume} m³ inside the zones to conserve, in {parts} parts: it is an "
        "error of the design; it is not created.",
        "El diseño mueve {volume} m³ dentro de las zonas a conservar, en {parts} partes: es un "
        "error del diseño; no se crea.",
        count="parts",
        one_msgid="The design moves {volume} m³ inside the zones to conserve, in {parts} part: it "
        "is an error of the design; it is not created.",
        one_es="El diseño mueve {volume} m³ dentro de las zonas a conservar, en {parts} parte: es "
        "un error del diseño; no se crea.",
    ),
    Message(
        "des.conserve_part",
        "«{zone}»: {volume} m³, centre at x = {x} m, y = {y} m.",
        "«{zone}»: {volume} m³, centro en x = {x} m, y = {y} m.",
        "note",
    ),
    Message(
        "des.conserve_nodata",
        "Zone to conserve «{zone}» has no terrain data in {area} m²: those cells do not seed its "
        "conservation ceiling.",
        "La zona a conservar «{zone}» no tiene dato de terreno en {area} m²: esas celdas no "
        "siembran su techo de conservación.",
        "warning",
    ),
    # Corredores (RF-014-09, RF-014-10) ---------------------------------------------------------
    Message(
        "des.corridor_not_lines",
        "Layer «{layer}» holds {value}, not lines: the axis of a corridor is a line layer of "
        "the project.",
        "La capa «{layer}» tiene {value}, no líneas: el eje de un corredor es una capa de líneas "
        "del proyecto.",
    ),
    Message(
        "des.corridor_width",
        "Layer «{layer}», corridor {corridor}: the width «{field}» = {value} m must be greater "
        "than 0; correct it in QGIS; nothing is calculated.",
        "Capa «{layer}», corredor {corridor}: el ancho «{field}» = {value} m tiene que ser mayor "
        "que 0; corríjalo en QGIS; no se calcula nada.",
    ),
    Message(
        "des.corridor_length_zero",
        "Layer «{layer}», corridor {corridor}: its axis has a length of {value} m; draw an axis "
        "with length in QGIS; nothing is calculated.",
        "Capa «{layer}», corredor {corridor}: su eje mide {value} m; dibuje un eje con longitud "
        "en QGIS; no se calcula nada.",
    ),
    Message(
        "des.corridor_level_missing",
        "Layer «{layer}», corridor {corridor}: «{field}» = {value} has no valid value; give it "
        "a level, or a start level and a gradient, in QGIS (none is assumed); nothing is "
        "calculated.",
        "Capa «{layer}», corredor {corridor}: «{field}» = {value} no tiene un valor válido; "
        "dele una cota, o una cota inicial y una pendiente, en QGIS (no se supone ninguna); no "
        "se calcula nada.",
    ),
    Message(
        "des.corridor_level",
        "Layer «{layer}», corridor {corridor}: «{field}» = {value} m is outside the terrain "
        "elevations ± 1 000 m ({low} to {high} m); correct it in QGIS (no level is chosen for "
        "it); nothing is calculated.",
        "Capa «{layer}», corredor {corridor}: «{field}» = {value} m está fuera de las cotas del "
        "terreno ± 1.000 m (de {low} a {high} m); corríjalo en QGIS (no se elige ninguna cota "
        "por él); no se calcula nada.",
    ),
    Message(
        "des.corridor_too_long",
        "Corridor {corridor} measures {length} m, more than its axis ({axis} m) plus its width "
        "({width} m): check its ends.",
        "El corredor {corridor} mide {length} m, más que su eje ({axis} m) más su ancho "
        "({width} m): revise sus extremos.",
        "warning",
    ),
    # Transición del borde y salto creado (RF-014-19 a RF-014-21) -------------------------------
    Message(
        "des.edge_created_step",
        "{share} % of the {pairs} pairs of the edge have a created step greater than "
        "{threshold} m (at least {admitted} % should be within it); the largest, {maximum} m, at "
        "x = {x} m, y = {y} m, in {stretches} stretches. Use «Transitions with the untouched "
        "terrain…».",
        "El {share} % de las {pairs} parejas del borde tiene un salto creado mayor que "
        "{threshold} m (al menos el {admitted} % debería quedar por debajo); el mayor, "
        "{maximum} m, en x = {x} m, y = {y} m, en {stretches} tramos. Use «Transiciones con el "
        "terreno no afectado…».",
        "warning",
        count="stretches",
        one_msgid="{share} % of the {pairs} pairs of the edge have a created step greater than "
        "{threshold} m (at least {admitted} % should be within it); the largest, {maximum} m, at "
        "x = {x} m, y = {y} m, in {stretches} stretch. Use «Transitions with the untouched "
        "terrain…».",
        one_es="El {share} % de las {pairs} parejas del borde tiene un salto creado mayor que "
        "{threshold} m (al menos el {admitted} % debería quedar por debajo); el mayor, "
        "{maximum} m, en x = {x} m, y = {y} m, en {stretches} tramo. Use «Transiciones con el "
        "terreno no afectado…».",
    ),
    Message(
        "des.edge_surface_step",
        "«{surface}»: {share} % of the {pairs} pairs of its edge have a created step greater than "
        "{threshold} m (at least {admitted} % should be within it); the largest, {maximum} m, at "
        "x = {x} m, y = {y} m, in {stretches} stretches. Use «Transitions with the untouched "
        "terrain…».",
        "«{surface}»: el {share} % de las {pairs} parejas de su borde tiene un salto creado mayor "
        "que {threshold} m (al menos el {admitted} % debería quedar por debajo); el mayor, "
        "{maximum} m, en x = {x} m, y = {y} m, en {stretches} tramos. Use «Transiciones con el "
        "terreno no afectado…».",
        "warning",
        count="stretches",
        one_msgid="«{surface}»: {share} % of the {pairs} pairs of its edge have a created step "
        "greater than {threshold} m (at least {admitted} % should be within it); the largest, "
        "{maximum} m, at x = {x} m, y = {y} m, in {stretches} stretch. Use «Transitions with the "
        "untouched terrain…».",
        one_es="«{surface}»: el {share} % de las {pairs} parejas de su borde tiene un salto creado "
        "mayor que {threshold} m (al menos el {admitted} % debería quedar por debajo); el mayor, "
        "{maximum} m, en x = {x} m, y = {y} m, en {stretches} tramo. Use «Transiciones con el "
        "terreno no afectado…».",
    ),
    Message(
        "des.edge_stretch",
        "Stretch {stretch}: {pairs} pairs, up to {maximum} m, centre at x = {x} m, y = {y} m.",
        "Tramo {stretch}: {pairs} parejas, hasta {maximum} m, centro en x = {x} m, y = {y} m.",
        "note",
        count="pairs",
        one_msgid="Stretch {stretch}: {pairs} pair, up to {maximum} m, centre at x = {x} m, "
        "y = {y} m.",
        one_es="Tramo {stretch}: {pairs} pareja, hasta {maximum} m, centro en x = {x} m, "
        "y = {y} m.",
    ),
    # Los tramos que el resumen no enseña (T61, el H3: con 204 tramos, «Crear» quedaba fuera de la
    # ventana); los guarda el informe del diseño. Un ajuste, sin informe, los enseña todos.
    Message(
        "des.edge_more_stretches",
        "… and {stretches} more stretches (in the report).",
        "… y {stretches} tramos más (en el informe).",
        "note",
        count="stretches",
        one_msgid="… and {stretches} more stretch (in the report).",
        one_es="… y {stretches} tramo más (en el informe).",
    ),
    # Los avisos de un código que el diálogo de «Calcular» una pista, una propuesta o una accesibilidad no enseña (T51, el H3: un aviso de radio por vértice, más de veinte, dejaban «Crear» fuera
    # de la ventana); los guarda el informe de la operación y los dice el informe de la orden. Va en ámbar (``warning``) detrás de los avisos que recorta, no cuenta en «Crear con N avisos»
    # (solo está en lo que se enseña) y, si el resumen se corta por filas, se queda con ellos.
    Message(
        "des.summary_more",
        "… and {count} more warnings like this one (in the report).",
        "… y {count} avisos como éste (en el informe).",
        "warning",
        count="count",
        one_msgid="… and {count} more warning like this one (in the report).",
        one_es="… y {count} aviso como éste (en el informe).",
    ),
    Message(
        "des.edge_not_design_surface",
        "«{value}» is not a design surface of the active version: choose a surface of the "
        "design (the exploitation or the final surface of a quarry, a stepped design, a "
        "fill-only design, a transition or a refitted surface); nothing is calculated.",
        "«{value}» no es una superficie de diseño de la versión activa: elija una superficie del "
        "diseño (la de explotación o la final de una cantera, un escalonado, un diseño «solo "
        "relleno», una transición o una superficie ajustada); no se calcula nada.",
    ),
    # Solo relleno (RF-014-22 a RF-014-25) ------------------------------------------------------
    Message(
        "des.fill_only_cuts",
        "The fill-only design would cut {value} m³ (it must cut less than 1 m³): review the "
        "envelope, its profile and its domain; nothing is created.",
        "El diseño «solo relleno» cortaría {value} m³ (tiene que cortar menos de 1 m³): revise "
        "la envolvente, su perfil y su dominio; no se crea nada.",
    ),
    Message(
        "des.fill_only_untouchable",
        "The fill-only design moves {value} m³ in the untouchable «{constraint}»: review the "
        "envelope, its profile and its domain; nothing is created.",
        "El diseño «solo relleno» mueve {value} m³ en el intocable «{constraint}»: revise la "
        "envolvente, su perfil y su dominio; no se crea nada.",
    ),
    Message(
        "des.fill_only_water_level",
        "Layer «{layer}», water sheet {polygon}: «{field}» = {value} is not a valid level; "
        "correct it in QGIS (none is assumed); nothing is calculated.",
        "Capa «{layer}», lámina de agua {polygon}: «{field}» = {value} no es una cota válida; "
        "corríjala en QGIS (no se supone ninguna); no se calcula nada.",
    ),
    Message(
        "des.fill_only_water_overlap",
        "Layer «{layer}»: water sheets {value} and {other} overlap in {cells} cells; correct the "
        "layer in QGIS (no level is chosen for them); nothing is calculated.",
        "Capa «{layer}»: las láminas de agua {value} y {other} se solapan en {cells} celdas; "
        "corrija la capa en QGIS (no se elige ninguna cota por ellas); no se calcula nada.",
        count="cells",
        one_msgid="Layer «{layer}»: water sheets {value} and {other} overlap in {cells} cell; "
        "correct the layer in QGIS (no level is chosen for them); nothing is calculated.",
        one_es="Capa «{layer}»: las láminas de agua {value} y {other} se solapan en {cells} celda; "
        "corrija la capa en QGIS (no se elige ninguna cota por ellas); no se calcula nada.",
    ),
    # La lámina solo es la partida del relleno admitido (RF-014-23, RF-014-24; T55) ---------------
    Message(
        "des.fill_only_water_outside",
        "Layer «{layer}», water sheet {polygon}: {cells} cells ({area} m²) fall outside the "
        "admitted fill or in an untouchable; it is not filled there and the surface stays on the "
        "recorded terrain.",
        "Capa «{layer}», lámina de agua {polygon}: {cells} celdas ({area} m²) caen fuera del "
        "relleno admitido o en un intocable; allí no se rellena y la superficie queda en el "
        "terreno registrado.",
        "warning",
        count="cells",
        one_msgid="Layer «{layer}», water sheet {polygon}: {cells} cell ({area} m²) falls outside "
                  "the admitted fill or in an untouchable; it is not filled there and the surface "
                  "stays on the recorded terrain.",
        one_es="Capa «{layer}», lámina de agua {polygon}: {cells} celda ({area} m²) cae fuera del "
               "relleno admitido o en un intocable; allí no se rellena y la superficie queda en el "
               "terreno registrado.",
    ),
    # Ajuste a un límite nuevo (RF-014-26 a RF-014-28) ------------------------------------------
    Message(
        "des.refit_outside",
        "«{surface}» leaves {volume} m³ in {area} m² outside the current limit of version "
        "{version}: use Design ▸ Quarry ▸ Refit the design to a new limit…",
        "«{surface}» deja {volume} m³ en {area} m² fuera del límite vigente de la versión "
        "{version}: use Diseño ▸ Cantera ▸ Ajustar el diseño a un límite nuevo…",
        "warning",
    ),
    Message(
        "des.refit_not_needed",
        "The new limit does not cut «{surface}»: its refit is 0 m³ and was not needed.",
        "El límite nuevo no corta «{surface}»: su ajuste es de 0 m³ y no hacía falta.",
        "warning",
    ),
    Message(
        "des.refit_angle",
        "«{surface}» is refitted with the face of its own profile «{profile}» ({face}°), not "
        "with {value}°: a refit with another angle gives false volumes; nothing is calculated.",
        "«{surface}» se ajusta con la cara de su propio perfil «{profile}» ({face}°), no con "
        "{value}°: un ajuste con otro ángulo da volúmenes falsos; no se calcula nada.",
    ),
    Message(
        "des.refit_face_missing",
        "«{surface}» cannot be refitted: the operation that made its design did not record "
        "«{field}» of its profile «{profile}», and a refit uses the face the surface was designed "
        "with; calculate that design again; nothing is calculated.",
        "«{surface}» no se puede ajustar: la operación que hizo su diseño no anotó «{field}» de "
        "su perfil «{profile}», y un ajuste usa la cara con que se diseñó la superficie; vuelva a "
        "calcular ese diseño; no se calcula nada.",
    ),
    # El orden de las dos superficies después del ajuste (RF-014-14, RF-014-27; T53) ----------
    Message(
        "des.refit_order",
        "Order rule of quarry «{quarry}» with its two refitted surfaces: «{surface}» changes in "
        "{cells} cells so that final ≤ exploitation ≤ terrain; the refit volume of each one is "
        "still that of the face of its profile.",
        "Regla de orden de la cantera «{quarry}» con sus dos superficies ajustadas: «{surface}» "
        "cambia en {cells} celdas para que final ≤ explotación ≤ terreno; el volumen de ajuste de "
        "cada una sigue siendo el de la cara de su perfil.",
        "note",
        count="cells",
        one_msgid="Order rule of quarry «{quarry}» with its two refitted surfaces: «{surface}» "
                  "changes in {cells} cell so that final ≤ exploitation ≤ terrain; the refit "
                  "volume of each one is still that of the face of its profile.",
        one_es="Regla de orden de la cantera «{quarry}» con sus dos superficies ajustadas: "
               "«{surface}» cambia en {cells} celda para que final ≤ explotación ≤ terreno; el "
               "volumen de ajuste de cada una sigue siendo el de la cara de su perfil.",
    ),
    Message(
        "des.refit_order_side",
        "After refitting «{surface}», the final surface of quarry «{quarry}» is above its "
        "exploitation surface in {cells} cells, up to {above} m (against «{other}», not "
        "refitted): they do not keep final ≤ exploitation ≤ terrain; refit both at once so that "
        "the order rule of the quarry ties them.",
        "Tras ajustar «{surface}», la superficie final de la cantera «{quarry}» queda por encima "
        "de la de explotación en {cells} celdas, hasta {above} m (frente a «{other}», sin "
        "ajustar): no cumplen final ≤ explotación ≤ terreno; ajuste las dos a la vez para que "
        "las ate la regla de orden de la cantera.",
        "warning",
        count="cells",
        one_msgid="After refitting «{surface}», the final surface of quarry «{quarry}» is above "
                  "its exploitation surface in {cells} cell, up to {above} m (against «{other}», "
                  "not refitted): they do not keep final ≤ exploitation ≤ terrain; refit both at "
                  "once so that the order rule of the quarry ties them.",
        one_es="Tras ajustar «{surface}», la superficie final de la cantera «{quarry}» queda por "
               "encima de la de explotación en {cells} celda, hasta {above} m (frente a "
               "«{other}», sin ajustar): no cumplen final ≤ explotación ≤ terreno; ajuste las dos "
               "a la vez para que las ate la regla de orden de la cantera.",
    ),
    # El ajuste frente a lo obsoleto del diseño del que sale (RF-014-27, RF-014-31; T54) --------
    Message(
        "des.refit_source_stale",
        "The design «{design}» is stale: Project ▸ Recompute the stale results computes it again "
        "with the current limit and then redoes this refit of {surfaces} on it, which replaces "
        "the one created now.",
        "El diseño «{design}» está obsoleto: Proyecto ▸ Recalcular lo obsoleto lo vuelve a "
        "calcular con el límite vigente y después rehace sobre él este ajuste de {surfaces}, que "
        "sustituye al que se cree ahora.",
        "warning",
    ),
    # Entidades de diseño: el marco común (spec 015, T02; RF-015-01, RF-015-04, RF-015-08,
    # RF-015-09, RF-015-13, RF-015-14) ---------------------------------------------------------
    Message(
        "des.entity_name_missing",
        "The entity has no name; give it one, for example P1.",
        "La entidad no tiene nombre; póngale uno, por ejemplo P1.",
    ),
    Message(
        "des.entity_name_repeated",
        "The name «{value}» is already used by entity «{other}» in {version}; give each entity "
        "its own name.",
        "El nombre «{value}» ya lo tiene la entidad «{other}» en {version}; dé a cada entidad su "
        "propio nombre.",
    ),
    Message(
        "des.entity_param_missing",
        "Layer «{layer}», entity «{entity}»: «{field}» has no value and has no default; give it a "
        "value in the entity dialog before calculating (no value is chosen for it).",
        "Capa «{layer}», entidad «{entity}»: «{field}» no tiene valor ni lleva ninguno por "
        "defecto; dele un valor en el diálogo de la entidad antes de calcular (no se elige "
        "ninguno por ella).",
    ),
    Message(
        "des.entity_param_range",
        "Layer «{layer}», entity «{entity}»: «{field}» = {value} is outside its range {range}; "
        "correct it in the entity dialog; nothing is calculated.",
        "Capa «{layer}», entidad «{entity}»: «{field}» = {value} está fuera de su rango {range}; "
        "corríjalo en el diálogo de la entidad; no se calcula nada.",
    ),
    Message(
        "des.entity_param_choice",
        "Layer «{layer}», entity «{entity}»: «{field}» = {value} is not one of its options "
        "({choices}); choose one of them; nothing is calculated.",
        "Capa «{layer}», entidad «{entity}»: «{field}» = {value} no es una de sus opciones "
        "({choices}); elija una de ellas; no se calcula nada.",
    ),
    Message(
        "des.entity_field_value",
        "Layer «{layer}», entity «{entity}»: «{field}» = {value} has no valid value; give it one "
        "in QGIS (none is assumed); nothing is calculated.",
        "Capa «{layer}», entidad «{entity}»: «{field}» = {value} no tiene un valor válido; dele "
        "uno en QGIS (no se supone ninguno); no se calcula nada.",
    ),
    Message(
        "des.entity_feature_unknown",
        "Layer «{layer}» has no feature «{value}»: choose the name or the fid of one of its "
        "features; nothing is calculated.",
        "La capa «{layer}» no tiene ninguna geometría «{value}»: elija el nombre o el fid de una "
        "de las suyas; no se calcula nada.",
    ),
    Message(
        "des.entity_feature_ambiguous",
        "Layer «{layer}» has several features called «{value}» (fid {fids}); choose the one you "
        "mean by its fid; nothing is calculated.",
        "La capa «{layer}» tiene varias geometrías llamadas «{value}» (fid {fids}); elija la que "
        "quiere por su fid; no se calcula nada.",
    ),
    Message(
        "des.entity_start_taken",
        "Entity «{entity}» cannot start from «{value}»: entity «{other}» already does and only "
        "one entity starts from each surface; insert the new one before or after «{other}», or "
        "choose another surface (another alternative goes in another version); nothing is "
        "calculated.",
        "La entidad «{entity}» no puede partir de «{value}»: ya parte la entidad «{other}» y de "
        "cada superficie parte una sola entidad; inserte la nueva antes o después de «{other}», "
        "o elija otra superficie (otra alternativa va en otra versión); no se calcula nada.",
    ),
    Message(
        "des.entity_start_unknown",
        "Entity «{entity}»: «{field}» = {value} is not the surface of a calculated entity of "
        "{version} (it does not exist, it has not been calculated yet or it was discarded); "
        "choose the terrain, a design surface or the surface of another entity; nothing is "
        "calculated.",
        "Entidad «{entity}»: «{field}» = {value} no es la superficie de una entidad calculada de "
        "{version} (no existe, aún no se ha calculado o se descartó); elija el terreno, una "
        "superficie de diseño o la superficie de otra entidad; no se calcula nada.",
    ),
    Message(
        "des.entity_supports_unknown",
        "Entity «{entity}»: «{field}» = {value} declares that it rests on {target}, which is not a "
        "calculated entity of {version} on which it can rest ({reason}); correct the declared "
        "dependencies; nothing is calculated.",
        "Entidad «{entity}»: «{field}» = {value} declara que se apoya en {target}, que no es una "
        "entidad calculada de {version} en la que pueda apoyarse ({reason}); corrija las "
        "dependencias declaradas; no se calcula nada.",
    ),
    Message(
        "des.entity_chain_cycle",
        "The chain of entities {chain} loops back on itself: an entity cannot start, directly or "
        "through others, from its own surface; change the start surface of one of them; nothing "
        "is calculated.",
        "La cadena de entidades {chain} se cierra sobre sí misma: una entidad no puede partir, "
        "directa ni indirectamente, de su propia superficie; cambie la superficie de partida de "
        "una de ellas; no se calcula nada.",
    ),
    Message(
        "des.chainless_start",
        "Entity «{entity}» cannot start from «{value}»: «{other}» does not leave a surface to "
        "start from (it only keeps its own data) and no entity can start from it; choose the "
        "terrain, a design surface or the surface of an entity that changes the surface; nothing "
        "is calculated.",
        "La entidad «{entity}» no puede partir de «{value}»: «{other}» no deja una superficie de "
        "la que partir (solo guarda sus propios datos) y ninguna entidad puede partir de ella; "
        "elija el terreno, una superficie de diseño o la superficie de una entidad que cambie la "
        "superficie; no se calcula nada.",
    ),
    Message(
        "des.entity_insert_reason",
        "Entity {inserted} is inserted before {entity}: {entity} now starts from the surface "
        "that {inserted} leaves.",
        "Se inserta la entidad {inserted} antes de {entity}: {entity} pasa a partir de la "
        "superficie que deja {inserted}.",
        "note",
    ),
    Message(
        "des.entity_nodata",
        "Entity «{entity}»: {area} m² of its footprint have no data in the surface «{surface}» "
        "({role}), the first cell at x = {x} m, y = {y} m; complete the surface or move the "
        "geometry; nothing is calculated or recorded.",
        "Entidad «{entity}»: {area} m² de su huella no tienen dato en la superficie «{surface}» "
        "({role}), la primera celda en x = {x} m, y = {y} m; complete la superficie o mueva la "
        "geometría; no se calcula ni se registra nada.",
    ),
    Message(
        "des.entity_held",
        "Entity «{entity}»: {area} m² of its footprint or its edge do not move because of the "
        "constraint «Platform {other} (declared)» (around x = {x} m, y = {y} m); they stay as in "
        "the start surface.",
        "Entidad «{entity}»: {area} m² de su huella o de su borde no se mueven por la "
        "restricción «Plataforma {other} (declarada)» (en torno a x = {x} m, y = {y} m); quedan "
        "como en la superficie de partida.",
        "warning",
    ),
    Message(
        "des.entity_held_constraint",
        "Entity «{entity}»: {area} m² of its footprint or its edge do not move because of the "
        "constraint «{constraint}» (around x = {x} m, y = {y} m); they stay as in the start "
        "surface.",
        "Entidad «{entity}»: {area} m² de su huella o de su borde no se mueven por la "
        "restricción «{constraint}» (en torno a x = {x} m, y = {y} m); quedan como en la "
        "superficie de partida.",
        "warning",
    ),
    Message(
        "des.entity_held_masks",
        "Entity «{entity}»: {area} m² of its footprint or its edge do not move because the masks "
        "of the version do not allow it (limits or the band of a limit; around x = {x} m, "
        "y = {y} m); they stay as in the start surface.",
        "Entidad «{entity}»: {area} m² de su huella o de su borde no se mueven porque las "
        "máscaras de la versión no lo admiten (límites o la banda de un límite; en torno a "
        "x = {x} m, y = {y} m); quedan como en la superficie de partida.",
        "warning",
    ),
    Message(
        "des.entity_edge_outside",
        "Entity «{entity}»: its edge reaches the border of the grid or cells without data "
        "outside its footprint, in {cells} cells ({area} m²), the first at x = {x} m, y = {y} m; "
        "the surface can be cut short there.",
        "Entidad «{entity}»: su borde llega al borde de la rejilla o a celdas sin dato fuera de "
        "su huella, en {cells} celdas ({area} m²), la primera en x = {x} m, y = {y} m; allí la "
        "superficie puede quedar cortada.",
        "warning",
        count="cells",
        one_msgid="Entity «{entity}»: its edge reaches the border of the grid or cells without "
        "data outside its footprint, in {cells} cell ({area} m²), at x = {x} m, y = {y} m; the "
        "surface can be cut short there.",
        one_es="Entidad «{entity}»: su borde llega al borde de la rejilla o a celdas sin dato "
        "fuera de su huella, en {cells} celda ({area} m²), en x = {x} m, y = {y} m; allí la "
        "superficie puede quedar cortada.",
    ),
    Message(
        "des.entity_quarry_order",
        "Entity «{entity}» changes «{surface}», a surface of quarry «{quarry}», and the result "
        "does not keep final ≤ exploitation ≤ terrain against «{other}»: {cells} cells "
        "({area} m²), up to {above} m, the first at x = {x} m, y = {y} m; it can be created "
        "anyway.",
        "La entidad «{entity}» cambia «{surface}», una superficie de la cantera «{quarry}», y el "
        "resultado no cumple final ≤ explotación ≤ terreno frente a «{other}»: {cells} celdas "
        "({area} m²), hasta {above} m, la primera en x = {x} m, y = {y} m; se puede crear "
        "igualmente.",
        "warning",
        count="cells",
        one_msgid="Entity «{entity}» changes «{surface}», a surface of quarry «{quarry}», and "
        "the result does not keep final ≤ exploitation ≤ terrain against «{other}»: {cells} "
        "cell ({area} m²), {above} m, at x = {x} m, y = {y} m; it can be created anyway.",
        one_es="La entidad «{entity}» cambia «{surface}», una superficie de la cantera "
        "«{quarry}», y el resultado no cumple final ≤ explotación ≤ terreno frente a «{other}»: "
        "{cells} celda ({area} m²), {above} m, en x = {x} m, y = {y} m; se puede crear "
        "igualmente.",
    ),
    # La plataforma: el motivo que declara, su geometría y su rasante (RF-015-08, RF-015-10,
    # RF-015-12, RF-015-19, RF-015-23, RF-015-24) -----------------------------------------------
    Message(
        "des.platform_declared_reason",
        "declared by platform {name}",
        "declarada por la plataforma {name}",
        "note",
    ),
    Message(
        "des.platform_layer_kind",
        "Layer «{layer}» holds {value}, not lines or polygons: a platform comes from a line (its "
        "axis, with its width) or from a polygon of a layer of the project.",
        "La capa «{layer}» tiene {value}, no líneas ni polígonos: una plataforma sale de una "
        "línea (su eje, con su ancho) o de un polígono de una capa del proyecto.",
    ),
    Message(
        "des.platform_self_intersects",
        "Layer «{layer}», platform «{entity}»: its geometry crosses itself at x = {x} m, "
        "y = {y} m; correct it in QGIS; nothing is calculated.",
        "Capa «{layer}», plataforma «{entity}»: su geometría se corta a sí misma en x = {x} m, "
        "y = {y} m; corríjala en QGIS; no se calcula nada.",
    ),
    Message(
        "des.platform_axis_length_zero",
        "Layer «{layer}», platform «{entity}»: its axis has a length of {value} m; draw an axis "
        "with length in QGIS; nothing is calculated.",
        "Capa «{layer}», plataforma «{entity}»: su eje mide {value} m; dibuje un eje con "
        "longitud en QGIS; no se calcula nada.",
    ),
    Message(
        "des.platform_axis_closed",
        "Layer «{layer}», platform «{entity}»: its axis is closed (it ends where it starts), so "
        "it has no sense and no abscissa 0; draw it open in QGIS; nothing is calculated.",
        "Capa «{layer}», plataforma «{entity}»: su eje es cerrado (acaba donde empieza), así que "
        "no tiene sentido ni abscisa 0; dibújelo abierto en QGIS; no se calcula nada.",
    ),
    Message(
        "des.platform_axis_parts",
        "Layer «{layer}», platform «{entity}»: its axis has {value} parts; a platform axis is a "
        "single line (the abscissa 0 is at its start: the first vertex of a line or, in a polygon "
        "with a linked line, where the line enters the polygon); join them into one line in QGIS; "
        "nothing is calculated.",
        "Capa «{layer}», plataforma «{entity}»: su eje tiene {value} partes; el eje de una "
        "plataforma es una sola línea (la abscisa 0 está en su inicio: el primer vértice de una "
        "línea o, en un polígono con línea enlazada, donde la línea entra en él); únalas en una "
        "línea en QGIS; no se calcula nada.",
    ),
    Message(
        "des.platform_area_zero",
        "Layer «{layer}», platform «{entity}»: its polygon has an area of {value} m²; draw a "
        "polygon with area in QGIS; nothing is calculated.",
        "Capa «{layer}», plataforma «{entity}»: su polígono tiene {value} m² de área; dibuje un "
        "polígono con área en QGIS; no se calcula nada.",
    ),
    Message(
        "des.platform_no_cells",
        "Layer «{layer}», platform «{entity}»: its footprint has no cell in the project grid (a "
        "cell is part of it if its centre is inside); check its position and its width; "
        "nothing is calculated.",
        "Capa «{layer}», plataforma «{entity}»: su huella no tiene ninguna celda en la rejilla "
        "del proyecto (una celda es suya si su centro queda dentro); revise su posición y su "
        "ancho; no se calcula nada.",
    ),
    Message(
        "des.platform_axis_not_crossing",
        "Layer «{layer}», platform «{entity}»: the axis «{value}» does not cross its polygon "
        "from side to side; draw an axis that enters and leaves the polygon, or remove the link "
        "to use the principal axis; nothing is calculated.",
        "Capa «{layer}», plataforma «{entity}»: el eje «{value}» no cruza su polígono de lado a "
        "lado; dibuje un eje que entre y salga del polígono, o quite el enlace para usar el eje "
        "principal; no se calcula nada.",
    ),
    Message(
        "des.platform_axis_principal",
        "Platform «{entity}» has no linked axis: its principal axis is used, from x = {x} m, "
        "y = {y} m (abscissa 0) towards x = {x_end} m, y = {y_end} m; link an axis in its layer "
        "to choose the sense.",
        "La plataforma «{entity}» no tiene eje enlazado: se usa su eje principal, desde "
        "x = {x} m, y = {y} m (abscisa 0) hacia x = {x_end} m, y = {y_end} m; enlace un eje en "
        "su capa para elegir el sentido.",
        "warning",
    ),
    Message(
        "des.platform_footprint_clipped",
        "Platform «{entity}»: the project grid cuts its footprint: {area} m² of it ({cells} cells) "
        "fall outside the grid, the first at x = {x} m, y = {y} m; only the part inside is "
        "calculated; enlarge the working window of the project or move the platform.",
        "Plataforma «{entity}»: la rejilla del proyecto recorta su huella: {area} m² de ella "
        "({cells} celdas) quedan fuera de la rejilla, la primera en x = {x} m, y = {y} m; solo se "
        "calcula la parte de dentro; amplíe la ventana de trabajo del proyecto o mueva la "
        "plataforma.",
        "warning",
        count="cells",
        one_msgid="Platform «{entity}»: the project grid cuts its footprint: {area} m² of it "
        "({cells} cell) fall outside the grid, at x = {x} m, y = {y} m; only the part inside is "
        "calculated; enlarge the working window of the project or move the platform.",
        one_es="Plataforma «{entity}»: la rejilla del proyecto recorta su huella: {area} m² de ella "
        "({cells} celda) quedan fuera de la rejilla, en x = {x} m, y = {y} m; solo se calcula la "
        "parte de dentro; amplíe la ventana de trabajo del proyecto o mueva la plataforma.",
    ),
    Message(
        "des.platform_level_range",
        "Layer «{layer}», platform «{entity}»: «{field}» = {value} m is outside the terrain "
        "elevations ± 1 000 m ({low} to {high} m); correct it (no level is chosen for it); "
        "nothing is calculated.",
        "Capa «{layer}», plataforma «{entity}»: «{field}» = {value} m está fuera de las cotas "
        "del terreno ± 1.000 m (de {low} a {high} m); corríjalo (no se elige ninguna cota por "
        "ella); no se calcula nada.",
    ),
    Message(
        "des.platform_max_slope",
        "Layer «{layer}», platform «{entity}»: its gradient «{field}» = {value} % exceeds its "
        "maximum gradient of {maximum} %; a gradient like that is a ramp, not a platform: draw "
        "it with the haul roads or raise the maximum; nothing is calculated.",
        "Capa «{layer}», plataforma «{entity}»: su pendiente «{field}» = {value} % supera su "
        "pendiente máxima de {maximum} %; una pendiente así es una rampa, no una plataforma: "
        "dibújela con las pistas o suba el máximo; no se calcula nada.",
    ),
    Message(
        "des.platform_protect_cut_fill",
        "Layer «{layer}», platform «{entity}»: in the «cut and fill» mode it fills its own "
        "footprint, so it cannot protect it with «no fill»; choose the «cut» mode or do not "
        "protect it; nothing is calculated.",
        "Capa «{layer}», plataforma «{entity}»: en el modo «en corte y relleno» rellena su propia "
        "huella, así que no puede protegerla con «sin relleno»; elija el modo «en corte» o no la "
        "proteja; no se calcula nada.",
    ),
    Message(
        "des.platform_counter_slope",
        "Platform «{entity}»: its longitudinal profile rises {amount} m against the sense in "
        "which its level falls, at chainage {chainage} m (x = {x} m, y = {y} m), more than its "
        "tolerance of {tolerance} m; confirm to create it with this counter-gradient.",
        "Plataforma «{entity}»: su perfil longitudinal sube {amount} m en contra del sentido en "
        "que baja su rasante, en la abscisa {chainage} m (x = {x} m, y = {y} m), más que su "
        "tolerancia de {tolerance} m; confirme para crearla con esta contrapendiente.",
        "warning",
    ),
    Message(
        "des.platform_counter_flat",
        "Platform «{entity}»: with a gradient of 0 %, its longitudinal profile varies {amount} m "
        "(from {low} m to {high} m), more than its tolerance of {tolerance} m; the highest point "
        "is at chainage {chainage} m (x = {x} m, y = {y} m); confirm to create it anyway.",
        "Plataforma «{entity}»: con una pendiente del 0 %, su perfil longitudinal varía {amount} m "
        "(de {low} m a {high} m), más que su tolerancia de {tolerance} m; el punto más alto está "
        "en la abscisa {chainage} m (x = {x} m, y = {y} m); confirme para crearla igualmente.",
        "warning",
    ),
    Message(
        "des.platform_counter_unconfirmed",
        "Platform «{entity}» is not created: its longitudinal profile rises {amount} m against the "
        "sense in which its level falls (tolerance {tolerance} m) and it is not created without "
        "your express confirmation; confirm the counter-gradient, or correct the level, the "
        "gradient or the masks; nothing is created.",
        "La plataforma «{entity}» no se crea: su perfil longitudinal sube {amount} m en contra del "
        "sentido en que baja su rasante (tolerancia {tolerance} m) y no se crea sin su "
        "confirmación expresa; confirme la contrapendiente, o corrija la cota, la pendiente o las "
        "máscaras; no se crea nada.",
    ),
    Message(
        "des.platform_below",
        "Platform «{entity}»: {area} m² of its footprint stay below its level, up to {maximum} "
        "m, in {groups} groups, because in the «cut» mode it does not fill.",
        "Plataforma «{entity}»: {area} m² de su huella quedan por debajo de su rasante, hasta "
        "{maximum} m, en {groups} grupos, porque en el modo «en corte» no rellena.",
        "warning",
        count="groups",
        one_msgid="Platform «{entity}»: {area} m² of its footprint stay below its level, up to "
        "{maximum} m, in {groups} group, because in the «cut» mode it does not fill.",
        one_es="Plataforma «{entity}»: {area} m² de su huella quedan por debajo de su rasante, "
        "hasta {maximum} m, en {groups} grupo, porque en el modo «en corte» no rellena.",
    ),
    Message(
        "des.platform_below_group",
        "Group {group}: {cells} cells, {area} m², up to {maximum} m below its level, centre at "
        "x = {x} m, y = {y} m.",
        "Grupo {group}: {cells} celdas, {area} m², hasta {maximum} m por debajo de su rasante, "
        "centro en x = {x} m, y = {y} m.",
        "note",
        count="cells",
        one_msgid="Group {group}: {cells} cell, {area} m², up to {maximum} m below its level, "
        "centre at x = {x} m, y = {y} m.",
        one_es="Grupo {group}: {cells} celda, {area} m², hasta {maximum} m por debajo de su "
        "rasante, centro en x = {x} m, y = {y} m.",
    ),
    Message(
        "des.platform_below_masks",
        "Platform «{entity}»: {area} m² of its footprint stay below its level, up to {maximum} "
        "m, in {groups} groups, because the masks do not allow filling there.",
        "Plataforma «{entity}»: {area} m² de su huella quedan por debajo de su rasante, hasta "
        "{maximum} m, en {groups} grupos, porque las máscaras no admiten allí el relleno.",
        "warning",
        count="groups",
        one_msgid="Platform «{entity}»: {area} m² of its footprint stay below its level, up to "
        "{maximum} m, in {groups} group, because the masks do not allow filling there.",
        one_es="Plataforma «{entity}»: {area} m² de su huella quedan por debajo de su rasante, "
        "hasta {maximum} m, en {groups} grupo, porque las máscaras no admiten allí el relleno.",
    ),
    Message(
        "des.platform_above",
        "Platform «{entity}»: {area} m² of its footprint stay above its level, up to {maximum} "
        "m, in {groups} groups, because the masks do not allow cutting there.",
        "Plataforma «{entity}»: {area} m² de su huella quedan por encima de su rasante, hasta "
        "{maximum} m, en {groups} grupos, porque las máscaras no admiten allí el corte.",
        "warning",
        count="groups",
        one_msgid="Platform «{entity}»: {area} m² of its footprint stay above its level, up to "
        "{maximum} m, in {groups} group, because the masks do not allow cutting there.",
        one_es="Plataforma «{entity}»: {area} m² de su huella quedan por encima de su rasante, "
        "hasta {maximum} m, en {groups} grupo, porque las máscaras no admiten allí el corte.",
    ),
    Message(
        "des.platform_above_group",
        "Group {group}: {cells} cells, {area} m², up to {maximum} m above its level, centre at "
        "x = {x} m, y = {y} m.",
        "Grupo {group}: {cells} celdas, {area} m², hasta {maximum} m por encima de su rasante, "
        "centro en x = {x} m, y = {y} m.",
        "note",
        count="cells",
        one_msgid="Group {group}: {cells} cell, {area} m², up to {maximum} m above its level, "
        "centre at x = {x} m, y = {y} m.",
        one_es="Grupo {group}: {cells} celda, {area} m², hasta {maximum} m por encima de su "
        "rasante, centro en x = {x} m, y = {y} m.",
    ),
    Message(
        "des.platform_no_cut",
        "Platform «{entity}» does not cut: no cell of its footprint ({area} m²) goes down to its "
        "level.",
        "La plataforma «{entity}» no corta: ninguna celda de su huella ({area} m²) baja hasta su "
        "rasante.",
        "warning",
    ),
    # El borde de la plataforma: la pared que queda más empinada que su ángulo (RF-015-22,
    # RF-015-13; T08). La que sale del salto creado, de la magnitud y de lo que llega al borde de la
    # rejilla usa ``des.edge_surface_step``, ``des.magnitude_*`` y ``des.entity_edge_outside``.
    Message(
        "des.platform_edge_steep",
        "Platform «{entity}»: {cells} cells of its edge are steeper than its edge angle "
        "({angle}°) plus the face tolerance ({tolerance}°); the worst is {max}° against a limit "
        "of {limit}°, at x = {x} m, y = {y} m: {at_reach} at the reach limit ({reach} m), "
        "{at_masks} next to what the masks do not let move and {other} because of the platform "
        "itself. Widen the reach or check the slope; a wall like that is only "
        "admitted at those limits.",
        "Plataforma «{entity}»: {cells} celdas de su borde quedan más empinadas que su ángulo de "
        "borde ({angle}°) más la tolerancia de cara ({tolerance}°); la peor, {max}° frente a un "
        "límite de {limit}°, en x = {x} m, y = {y} m: {at_reach} en el límite del alcance "
        "({reach} m), {at_masks} junto a lo que las máscaras no dejan mover y {other} por la "
        "propia plataforma. Amplíe el alcance o revise la ladera; una pared así "
        "solo se admite en esos límites.",
        "warning",
        count="cells",
        one_msgid="Platform «{entity}»: {cells} cell of its edge is steeper than its edge angle "
        "({angle}°) plus the face tolerance ({tolerance}°); it is {max}° against a limit of "
        "{limit}°, at x = {x} m, y = {y} m: {at_reach} at the reach limit ({reach} m), "
        "{at_masks} next to what the masks do not let move and {other} because of the platform "
        "itself. Widen the reach or check the slope; a wall like that is only "
        "admitted at those limits.",
        one_es="Plataforma «{entity}»: {cells} celda de su borde queda más empinada que su ángulo "
        "de borde ({angle}°) más la tolerancia de cara ({tolerance}°); es de {max}° frente a un "
        "límite de {limit}°, en x = {x} m, y = {y} m: {at_reach} en el límite del alcance "
        "({reach} m), {at_masks} junto a lo que las máscaras no dejan mover y {other} por la "
        "propia plataforma. Amplíe el alcance o revise la ladera; una pared así "
        "solo se admite en esos límites.",
    ),
    # El resumen de «Calcular» (RF-015-03, RF-015-13; T12): los grupos que no caben y lo que quedará
    # obsoleto al crear la entidad.
    Message(
        "des.platform_more_groups",
        "… and {groups} more groups (in the report)",
        "… y {groups} grupos más (en el informe)",
        "note",
        count="groups",
        one_msgid="… and {groups} more group (in the report)",
        one_es="… y {groups} grupo más (en el informe)",
    ),
    Message(
        "des.entity_obsolete_masks",
        "Creating the platform «{entity}», which protects its footprint, will make the masks of "
        "{version} stale: they are compiled again with the constraint it declares.",
        "Al crear la plataforma «{entity}», que protege su huella, quedarán obsoletas las "
        "máscaras de {version}: se compilan de nuevo con la restricción que declara.",
        "note",
    ),
    # El nombre de una operación de la versión que no lo lleva en sus ajustes (la capa de entidades, la declaración): lo que
    # las notas de lo que queda obsoleto enseñan en vez del identificador del tipo («des.entity_layer», spec 015, T51, H3-1).
    Message(
        "des.entity_layer_name",
        "the entity layer of {version}",
        "la capa de entidades de {version}",
        "note",
    ),
    Message(
        "des.entity_declaration_name",
        "the declared restrictions of {version}",
        "las restricciones declaradas de {version}",
        "note",
    ),
    Message(
        "des.entity_obsolete_consumers",
        "With them, {operations} operations that used the masks will be stale: {items}; Project ▸ "
        "Recompute the stale results computes them again.",
        "Con ellas quedarán obsoletas {operations} operaciones que usaron las máscaras: {items}; "
        "Proyecto ▸ Recalcular lo obsoleto las vuelve a calcular.",
        "note",
        count="operations",
        one_msgid="With them, {operations} operation that used the masks will be stale: {items}; "
        "Project ▸ Recompute the stale results computes it again.",
        one_es="Con ellas quedará obsoleta {operations} operación que usó las máscaras: {items}; "
        "Proyecto ▸ Recalcular lo obsoleto la vuelve a calcular.",
    ),
    Message(
        "des.entity_obsolete_successor",
        "Inserting the platform «{entity}» will make {entities} entities of the chain stale, the "
        "one that starts from its surface and the ones after it: {items}.",
        "Al insertar la plataforma «{entity}», quedarán obsoletas {entities} entidades de la "
        "cadena, la que parte de su superficie y las que le siguen: {items}.",
        "note",
        count="entities",
        one_msgid="Inserting the platform «{entity}» will make {entities} entity of the chain "
        "stale, the one that starts from its surface: {items}.",
        one_es="Al insertar la plataforma «{entity}», quedará obsoleta {entities} entidad de la "
        "cadena, la que parte de su superficie: {items}.",
    ),
    Message(
        "des.entity_obsolete_dependents",
        "Replacing the operation that made the platform «{entity}» will make {operations} "
        "operations that depended on it stale: {items}.",
        "Al sustituir la operación que hizo la plataforma «{entity}», quedarán obsoletas "
        "{operations} operaciones que dependían de ella: {items}.",
        "note",
        count="operations",
        one_msgid="Replacing the operation that made the platform «{entity}» will make "
        "{operations} operation that depended on it stale: {items}.",
        one_es="Al sustituir la operación que hizo la plataforma «{entity}», quedará obsoleta "
        "{operations} operación que dependía de ella: {items}.",
    ),
    # La lista de dependencias de una entidad (RF-015-15, RF-015-17; T24): una línea por fila, con el nombre, el
    # tipo (el de la operación) y los m³ apoyados o, si solo parte de su superficie, «superficie de partida».
    Message(
        "des.entity_dependent_volume",
        "{name} ({kind}): {volume} m³ supported",
        "{name} ({kind}): {volume} m³ apoyados",
        "note",
    ),
    Message(
        "des.entity_dependent_start",
        "{name} ({kind}): start surface",
        "{name} ({kind}): superficie de partida",
        "note",
    ),
    # Descartar una entidad, «apoyo retirado» y soltar el apoyo (RF-015-17, RF-009-12; D-12; A7, P-6; T25).
    Message(
        "des.entity_discard_reason",
        "Entity «{entity}»: write the reason to discard it; it is recorded with the decision; nothing "
        "is discarded.",
        "Entidad «{entity}»: escriba el motivo para descartarla; queda registrado con la decisión; no "
        "se descarta nada.",
    ),
    Message(
        "des.entity_already_discarded",
        "Entity «{entity}» is already discarded in {version}: it is a record, not to be used; nothing "
        "is done.",
        "La entidad «{entity}» ya está descartada en {version}: es un registro, no se usa; no se hace "
        "nada.",
    ),
    Message(
        "des.entity_release_reason",
        "«{entity}»: write the reason to give it as good without the support it has lost; it is "
        "recorded with the decision; nothing is done.",
        "«{entity}»: escriba el motivo para darla por buena sin el apoyo que ha perdido; queda "
        "registrado con la decisión; no se hace nada.",
    ),
    Message(
        "des.entity_release_unknown",
        "«{entity}» does not have its support on «{target}» removed in {version}: only what rests on "
        "an entity that was discarded can be given as good without that support; nothing is done.",
        "«{entity}» no tiene retirado su apoyo en «{target}» en {version}: solo se da por bueno sin "
        "su apoyo lo que se apoyaba en una entidad que se descartó; no se hace nada.",
    ),
    Message(
        "des.entity_release_nothing",
        "«{entity}» has no support removed in {version}: nothing rests on a discarded entity; nothing "
        "is done.",
        "«{entity}» no tiene ningún apoyo retirado en {version}: nada se apoya en una entidad "
        "descartada; no se hace nada.",
    ),
    Message(
        "des.entity_release_start",
        "«{entity}» starts from the surface of «{target}», which was discarded: without it there is "
        "nothing to repeat it on, so it cannot be given as good; remake it on another surface (change "
        "its start surface) or discard it; nothing is done.",
        "«{entity}» parte de la superficie de «{target}», que se descartó: sin ella no hay sobre qué "
        "repetirla, así que no se puede dar por buena; rehágala sobre otra superficie (cambie su "
        "superficie de partida) o descártela; no se hace nada.",
    ),
    Message(
        "des.entity_release_support_param",
        "«{entity}» has the surface of «{target}», which was discarded, as its support surface: it "
        "cannot be given as good with it; change its support surface or discard it; nothing is done.",
        "«{entity}» tiene la superficie de «{target}», que se descartó, como superficie de apoyo: no "
        "se puede dar por buena con ella; cambie su superficie de apoyo o descártela; no se hace nada.",
    ),
    Message(
        "des.entity_release_others",
        "«{entity}» has also lost its support on {others}: all the supports it has lost are given as "
        "good together, because it cannot keep one that was discarded; do not name the entity; nothing "
        "is done.",
        "«{entity}» ha perdido también su apoyo en {others}: se dan por buenos todos los apoyos "
        "perdidos a la vez, porque no puede conservar uno que se descartó; no indique la entidad; no "
        "se hace nada.",
    ),
    Message(
        "des.support_removed",
        "Support removed: {what}",
        "Apoyo retirado: {what}",
        "note",
    ),
    Message(
        "des.support_removed_platform",
        "the entity «{name}» was discarded",
        "se descartó «{name}»",
        "note",
    ),
    Message(
        "des.support_removed_dataset",
        "«{name}» was discarded",
        "se descartó «{name}»",
        "note",
    ),
    Message(
        "des.event_entity_discarded",
        "Entity «{name}» ({code}) discarded in {version}: {reason}",
        "Entidad «{name}» ({code}) descartada en {version}: {reason}",
        "note",
    ),
    Message(
        "des.event_support_released",
        "«{name}» given as good in {version} without its support on {entities}: {reason}",
        "«{name}» dada por buena en {version} sin su apoyo en {entities}: {reason}",
        "note",
    ),
    # Tras la orden de una entidad (RF-015-10, RF-012-06; T19): la declaración, las máscaras de nuevo, lo
    # ganado y perdido por restricción, lo que quedó obsoleto y lo que no se pudo hacer.
    Message(
        "des.entity_chain_declared",
        "The constraints declared by the entities of {version} are up to date: {count} in all.",
        "Las restricciones que declaran las entidades de {version} están al día: {count} en total.",
        "note",
    ),
    Message(
        "des.entity_chain_masks",
        "The masks of {version} have been compiled again with the constraints the entities declare.",
        "Las máscaras de {version} se han compilado de nuevo con las restricciones que declaran las "
        "entidades.",
        "note",
    ),
    Message(
        "des.entity_chain_change",
        "{name} (declared constraint): polygon +{gained} m² −{lost} m², zone +{zone_gained} m² "
        "−{zone_lost} m²",
        "{name} (restricción declarada): polígono +{gained} m² −{lost} m², zona +{zone_gained} m² "
        "−{zone_lost} m²",
        "note",
    ),
    Message(
        "des.entity_chain_obsolete",
        "With the new masks, {operations} operations that used the old ones are now stale: {items}; "
        "Project ▸ Recompute the stale results computes them again.",
        "Con las máscaras nuevas han quedado obsoletas {operations} operaciones que usaron las "
        "anteriores: {items}; Proyecto ▸ Recalcular lo obsoleto las vuelve a calcular.",
        "note",
        count="operations",
        one_msgid="With the new masks, {operations} operation that used the old ones is now stale: "
        "{items}; Project ▸ Recompute the stale results computes it again.",
        one_es="Con las máscaras nuevas ha quedado obsoleta {operations} operación que usó las "
        "anteriores: {items}; Proyecto ▸ Recalcular lo obsoleto la vuelve a calcular.",
    ),
    Message(
        "des.entity_chain_declare_failed",
        "The constraints declared by the entities of {version} could not be updated: {reason} The "
        "entity is created; they are updated the next time an entity is created or changed.",
        "No se pudieron poner al día las restricciones que declaran las entidades de {version}: "
        "{reason} La entidad está creada; se ponen al día la próxima vez que se cree o cambie una "
        "entidad.",
        "warning",
    ),
    Message(
        "des.entity_chain_masks_failed",
        "The masks of {version} could not be compiled again with the declared constraints: {reason} "
        "They stay stale and are compiled again before the next operation that uses them.",
        "No se pudieron compilar de nuevo las máscaras de {version} con las restricciones "
        "declaradas: {reason} Siguen obsoletas y se compilan de nuevo antes de la próxima "
        "operación que las use.",
        "warning",
    ),
    Message(
        "des.entity_chain_layer_failed",
        "The layer of the entities of {version} could not be updated: {reason} The entity is created; the "
        "layer keeps what it had and is stale if an entity it shows changed (Project ▸ Recompute the stale "
        "results brings it up to date); it is updated the next time an entity is created, changed or "
        "discarded.",
        "No se pudo poner al día la capa de entidades de {version}: {reason} La entidad está creada; la capa "
        "conserva lo que tenía y queda obsoleta si cambió una entidad que enseña (Proyecto ▸ Recalcular lo "
        "obsoleto la pone al día); se pone al día la próxima vez que se cree, cambie o descarte una entidad.",
        "warning",
    ),
    # La tabla de la entidad editada fuera de Geoblender (RF-015-11, RF-008-56, RF-008-57; B-2; T43): la huella de la que
    # sale su zona declarada y su fila de la capa.
    Message(
        "des.entity_footprint_blocked",
        "The table «{table}» of entity «{entity}» (the footprint its declared zone comes from) was edited outside "
        "Geoblender and is not edited by hand: accept the edit with a reason or recompute the entity so it writes the "
        "table again; its constraints are not declared and the masks of {version} are not compiled meanwhile.",
        "La tabla «{table}» de la entidad «{entity}» (la huella de la que sale su zona declarada) se editó fuera de "
        "Geoblender y no se edita a mano: acepte la edición con un motivo o recalcule la entidad para que vuelva a "
        "escribirla; mientras tanto no se declaran sus restricciones ni se compilan las máscaras de {version}.",
    ),
    Message(
        "des.entity_footprint_unusable",
        "The table «{table}» of entity «{entity}» (the footprint its declared zone comes from) is missing, damaged or "
        "is no longer an entity table (its row was deleted outside Geoblender): recompute the entity so it writes the "
        "table again; its constraints are not declared and the masks of {version} are not compiled meanwhile.",
        "La tabla «{table}» de la entidad «{entity}» (la huella de la que sale su zona declarada) falta, está dañada o "
        "ya no es la tabla de una entidad (se borró su fila fuera de Geoblender): recalcule la entidad para que vuelva "
        "a escribirla; mientras tanto no se declaran sus restricciones ni se compilan las máscaras de {version}.",
    ),
    # La capa de ejes de pistas de la versión (spec 017, T26; RF-017-27, RF-008-56; D-19): el eje de una pista editado fuera de Geoblender, lo que falta o está dañado, el fallo de lo que sigue a una
    # orden de pistas y el nombre de la operación. Fuera de la familia ``des.road_*`` (cerrada por ``test_road_messages``).
    Message(
        "des.axes_layer_blocked",
        "The table «{table}» of the road «{entity}» (the axis its row of the roads layer comes from) was edited outside Geoblender and is not edited by hand: accept the edit with a reason or recompute the road "
        "so it writes the table again; the roads layer of {version} is not updated meanwhile.",
        "La tabla «{table}» de la pista «{entity}» (el eje de la que sale su fila de la capa de ejes de pistas) se editó fuera de Geoblender y no se edita a mano: acepte la edición con un motivo o "
        "recalcule la pista para que vuelva a escribirla; mientras tanto no se pone al día la capa de ejes de pistas de {version}.",
    ),
    Message(
        "des.axes_layer_unusable",
        "The table «{table}» of the road «{entity}» (the axis its row of the roads layer comes from) is missing, damaged or is no longer the axis of a road (its rows were deleted outside Geoblender): "
        "recompute the road so it writes the table again; the roads layer of {version} is not updated meanwhile.",
        "La tabla «{table}» de la pista «{entity}» (el eje de la que sale su fila de la capa de ejes de pistas) falta, está dañada o ya no es el eje de una pista (se borraron sus filas fuera de "
        "Geoblender): recalcule la pista para que vuelva a escribirla; mientras tanto no se pone al día la capa de ejes de pistas de {version}.",
    ),
    Message(
        "des.axes_layer_failed",
        "The roads layer of {version} could not be updated: {reason} The road is created; the layer keeps what it had and is stale if a road it shows changed (Project ▸ Recompute the stale results brings it "
        "up to date); it is updated the next time a road is created, changed or discarded.",
        "No se pudo poner al día la capa de ejes de pistas de {version}: {reason} La pista está creada; la capa conserva lo que tenía y queda obsoleta si cambió una pista que enseña (Proyecto ▸ "
        "Recalcular lo obsoleto la pone al día); se pone al día la próxima vez que se cree, cambie o descarte una pista.",
        "warning",
    ),
    Message(
        "des.axes_layer_name",
        "the roads layer of {version}",
        "la capa de ejes de pistas de {version}",
        "note",
    ),
    # Las capas de cortas (spec 018, T27; RF-018-33): fuera de la familia ``des.pit_*``, como las de la capa de pistas con ``des.axes_*``.
    Message(
        "des.pitlayer_blocked",
        "The table «{table}» of the pit «{entity}» (the {field} its rows of the pits layers come from) was edited outside Geoblender and is not edited by hand: accept the edit with a reason or recompute the pit "
        "so it writes the table again; the pits layers of {version} are not updated meanwhile.",
        "La tabla «{table}» de la corta «{entity}» (los datos de {field} de los que salen sus filas de las capas de cortas) se editó fuera de Geoblender y no se edita a mano: acepte la edición con un "
        "motivo o recalcule la corta para que vuelva a escribirla; mientras tanto no se ponen al día las capas de cortas de {version}.",
    ),
    Message(
        "des.pitlayer_unusable",
        "The table «{table}» of the pit «{entity}» (the {field} its rows of the pits layers come from) is missing, damaged or is no longer what the pit wrote (its rows were deleted or changed outside Geoblender): "
        "recompute the pit so it writes the table again; the pits layers of {version} are not updated meanwhile.",
        "La tabla «{table}» de la corta «{entity}» (los datos de {field} de los que salen sus filas de las capas de cortas) falta, está dañada o ya no es lo que escribió la corta (se borraron o cambiaron "
        "sus filas fuera de Geoblender): recalcule la corta para que vuelva a escribirla; mientras tanto no se ponen al día las capas de cortas de {version}.",
    ),
    Message(
        "des.pitlayer_failed",
        "The pits layers of {version} could not be updated: {reason} The pit is created; the layers keep what they had and are stale if a pit they show changed (Project ▸ Recompute the stale results brings "
        "them up to date); they are updated the next time a pit is created, changed or discarded.",
        "No se pudieron poner al día las capas de cortas de {version}: {reason} La corta está creada; las capas conservan lo que tenían y quedan obsoletas si cambió una corta que enseñan (Proyecto ▸ "
        "Recalcular lo obsoleto las pone al día); se ponen al día la próxima vez que se cree, cambie o descarte una corta.",
        "warning",
    ),
    Message(
        "des.pitlayer_name",
        "the pits layers of {version}",
        "las capas de cortas de {version}",
        "note",
    ),
    # Las capas de los destinos del estéril para QGIS (spec 031, T50; RF-031-20, RF-008-56, RF-008-62).
    Message(
        "des.dumplayer_blocked",
        "{owner}: the table «{table}» (the data its rows of the dump layers come from) was edited outside Geoblender and is not edited by hand: accept the edit with a reason or recompute so it is "
        "written again; the dump layers of {version} are not updated meanwhile.",
        "{owner}: la tabla «{table}» (los datos de los que salen sus filas de las capas de los destinos) se editó fuera de Geoblender y no se edita a mano: acepte la edición con un motivo o recalcule "
        "para que se vuelva a escribir; mientras tanto no se ponen al día las capas de los destinos de {version}.",
    ),
    Message(
        "des.dumplayer_unusable",
        "{owner}: the table «{table}» (the data its rows of the dump layers come from) is missing, damaged or is no longer what was written (its rows were deleted or changed outside Geoblender): "
        "recompute so the table is written again; the dump layers of {version} are not updated meanwhile.",
        "{owner}: la tabla «{table}» (los datos de los que salen sus filas de las capas de los destinos) falta, está dañada o ya no es lo que se escribió (se borraron o cambiaron sus filas fuera de "
        "Geoblender): recalcule para que se vuelva a escribir; mientras tanto no se ponen al día las capas de los destinos de {version}.",
    ),
    Message(
        "des.dumplayer_failed",
        "The dump layers of {version} could not be updated: {reason} What was asked for is created; the layers keep what they had and are stale if a dump or a state they show changed (Project ▸ Recompute "
        "the stale results brings them up to date); they are updated the next time a dump or a state is created, changed or discarded.",
        "No se pudieron poner al día las capas de los destinos de {version}: {reason} Lo pedido está creado; las capas conservan lo que tenían y quedan obsoletas si cambió un destino o un estado que "
        "enseñan (Proyecto ▸ Recalcular lo obsoleto las pone al día); se ponen al día la próxima vez que se cree, cambie o descarte un destino o un estado.",
        "warning",
    ),
    Message(
        "des.dumplayer_name",
        "the dump layers of {version}",
        "las capas de los destinos de {version}",
        "note",
    ),
    # «Proponer el trazado» (spec 017, T27; RF-017-28, P-8, principio 7): su capa es del usuario desde que se crea; repetir la operación la sobrescribiría.
    Message(
        "des.route_layer_edited",
        "The layer «{table}» of the proposal «{operation}» was edited outside Geoblender (it is yours: it is edited by hand in QGIS) and repeating the proposal would overwrite what you drew: keep it, "
        "or discard the proposal and propose the route again with another name.",
        "La capa «{table}» de la propuesta «{operation}» se editó fuera de Geoblender (es suya: se edita a mano en QGIS) y repetir la propuesta sobrescribiría lo que usted dibujó: consérvela, o "
        "descarte la propuesta y proponga el trazado otra vez con otro nombre.",
    ),
    # Traer las entidades de otra versión (RF-015-18, RF-009-01; D-18; T26): lo que se rechaza y lo que se avisa.
    Message(
        "des.entity_bring_same",
        "«{version}» is the version the entities are brought to: choose another version as the source; "
        "nothing is brought.",
        "«{version}» es la versión a la que se traen las entidades: elija otra de origen; no se trae "
        "nada.",
    ),
    Message(
        "des.entity_bring_unknown",
        "{source} has no entity «{entity}»; nothing is brought.",
        "{source} no tiene ninguna entidad «{entity}»; no se trae nada.",
    ),
    Message(
        "des.entity_bring_discarded",
        "The entity «{entity}» is discarded in {source}: it is a record, not to be used, so it is not "
        "brought; nothing is brought.",
        "La entidad «{entity}» está descartada en {source}: es un registro, no se usa, así que no se "
        "trae; no se trae nada.",
    ),
    Message(
        "des.entity_bring_nothing",
        "{source} has no entity to bring (the discarded ones are not brought); nothing is done.",
        "{source} no tiene ninguna entidad que traer (las descartadas no se traen); no se hace nada.",
        "note",
    ),
    Message(
        "des.entity_bring_done",
        "{count} entities brought from {source} to {version}, without their results: they are left "
        "as «not calculated» and their dependencies are detected again when they are calculated.",
        "{count} entidades traídas de {source} a {version}, sin sus resultados: quedan «sin "
        "calcular» y sus dependencias se detectan de nuevo al calcularlas.",
        "note",
        count="count",
        one_msgid="{count} entity brought from {source} to {version}, without its results: it is left "
        "as «not calculated» and its dependencies are detected again when it is calculated.",
        one_es="{count} entidad traída de {source} a {version}, sin sus resultados: queda «sin "
        "calcular» y sus dependencias se detectan de nuevo al calcularla.",
    ),
    Message(
        "des.entity_bring_recoded",
        "«{name}» was {old} in {source}; here it is {code}, because {old} is already taken in "
        "{version} (the references between the entities brought follow the new code).",
        "«{name}» era {old} en {source}; aquí es {code}, porque {old} ya está ocupado en {version} "
        "(las referencias entre las entidades traídas siguen el código nuevo).",
        "note",
    ),
    Message(
        "des.entity_bring_renamed",
        "«{old}» is called «{name}» here, because {version} already has an entity or a result with "
        "that name.",
        "«{old}» se llama aquí «{name}», porque {version} ya tiene una entidad o un resultado con "
        "ese nombre.",
        "warning",
    ),
    Message(
        "des.entity_bring_start_lost",
        "«{name}»: its start surface «{surface}» is a result of {source} and does not exist in "
        "{version}; the entity is left without a start surface and cannot be calculated until you "
        "choose one.",
        "«{name}»: su superficie de partida «{surface}» es un resultado de {source} y no existe en "
        "{version}; la entidad queda sin superficie de partida y no se puede calcular hasta que "
        "elija una.",
        "warning",
    ),
    Message(
        "des.entity_bring_support_lost",
        "«{name}»: its support surface «{surface}» is a result of {source} and does not exist in "
        "{version}; the entity is left without a support surface.",
        "«{name}»: su superficie de apoyo «{surface}» es un resultado de {source} y no existe en "
        "{version}; la entidad queda sin superficie de apoyo.",
        "warning",
    ),
    Message(
        "des.entity_bring_start_taken",
        "«{name}»: the surface «{surface}» is already the start of «{other}» in {version}, and each "
        "surface is the start of one entity at most; the entity is left without a start surface and "
        "cannot be calculated until you choose another.",
        "«{name}»: la superficie «{surface}» ya es la de partida de «{other}» en {version}, y de cada "
        "superficie parte una entidad como mucho; la entidad queda sin superficie de partida y no "
        "se puede calcular hasta que elija otra.",
        "warning",
    ),
    Message(
        "des.entity_bring_supports_lost",
        "«{name}»: it was declared to rest on {entities}, which are not brought; that dependency is "
        "not copied (declare it again if it still holds).",
        "«{name}»: se declaró apoyada en {entities}, que no se traen; esa dependencia no se copia "
        "(declárela de nuevo si sigue valiendo).",
        "warning",
    ),
    # Traer las pistas a otra superficie de la misma versión (spec 022, T65; RF-022-31, RF-022-17; D-20): lo que se rechaza, lo que se avisa y por qué una pista queda sin calcular.
    Message(
        "des.carry_same_surface",
        "«{surface}» is both the surface the roads leave and the one they are brought to: choose the surface of the next advance; nothing is brought.",
        "«{surface}» es a la vez la superficie de la que parten las pistas y a la que se traen: elija la del avance siguiente; no se trae nada.",
    ),
    Message(
        "des.carry_target_missing",
        "The surface «{surface}» does not exist in {version} or in the project, so the roads cannot start from it; nothing is brought.",
        "La superficie «{surface}» no existe en {version} ni en el proyecto, así que las pistas no pueden partir de ella; no se trae nada.",
    ),
    Message(
        "des.carry_unknown_road",
        "«{entity}» is not one of the roads that leave «{surface}» in {version}, nor a branch of them; nothing is brought.",
        "«{entity}» no es una de las pistas que parten de «{surface}» en {version} ni un ramal suyo; no se trae nada.",
    ),
    Message(
        "des.carry_nothing",
        "No road leaves «{surface}» in {version}: there is nothing to bring.",
        "Ninguna pista parte de «{surface}» en {version}: no hay nada que traer.",
        "note",
    ),
    Message(
        "des.carry_done",
        "{count} roads brought from «{source}» to «{target}» in {version}, without their results: they are left as «not calculated» and are calculated next, in order; their start surface is «{target}».",
        "{count} pistas traídas de «{source}» a «{target}» en {version}, sin sus resultados: quedan «sin calcular» y se calculan a continuación, por orden; su superficie de partida es «{target}».",
        "note",
        count="count",
        one_msgid="{count} road brought from «{source}» to «{target}» in {version}, without its results: it is left as «not calculated» and is calculated next; its start surface is «{target}».",
        one_es="{count} pista traída de «{source}» a «{target}» en {version}, sin sus resultados: queda «sin calcular» y se calcula a continuación; su superficie de partida es «{target}».",
    ),
    # Las rampas por guía de un avance traídas al siguiente (spec 032, T21; RF-032-22; RF-022-31 con la DIFF-022j) ---------------------------------
    Message(
        "des.carry_unknown_ramp",
        "«{ramp}» is not one of the guided ramps of the advance «{period}» in {version}; nothing is brought.",
        "«{ramp}» no es una de las rampas por guía del avance «{period}» en {version}; no se trae nada.",
    ),
    Message(
        "des.carry_ramps_done",
        "{count} guided ramps brought from the advance «{source}» to «{target}» in {version}, as new ramps with their guide and their values: the plan of advances is out of date "
        "until «Recompute the stale results», which inserts them on the face of «{target}».",
        "{count} rampas por guía traídas del avance «{source}» al «{target}» en {version}, como rampas nuevas con su guía y sus valores: el plan de avances queda obsoleto hasta "
        "«Recalcular lo obsoleto», que las inserta en la cara de «{target}».",
        "note",
        count="count",
        one_msgid="{count} guided ramp brought from the advance «{source}» to «{target}» in {version}, as a new ramp with its guide and its values: the plan of advances is out of date "
        "until «Recompute the stale results», which inserts it on the face of «{target}».",
        one_es="{count} rampa por guía traída del avance «{source}» al «{target}» en {version}, como rampa nueva con su guía y sus valores: el plan de avances queda obsoleto hasta "
        "«Recalcular lo obsoleto», que la inserta en la cara de «{target}».",
    ),
    # La guía copiada, llevada a la cara del avance siguiente (spec 032, T33; RF-032-04 y 22) ----------------------------------------------------------
    Message(
        "des.carry_guide_moved",
        "«{ramp}»: its copied guide was moved toward the rock between {low} and {high} m, vertex by vertex, the distance between the general faces of the front in «{source}» "
        "and in «{target}» at the level of its road surface; check it in QGIS before recomputing.",
        "«{ramp}»: su guía copiada se movió hacia la roca entre {low} y {high} m, vértice a vértice, la distancia entre las caras generales del frente en «{source}» y en "
        "«{target}» a la cota de su rasante; revísela en QGIS antes de recalcular.",
        "note",
    ),
    Message(
        "des.carry_guide_kept",
        "«{ramp}»: its copied guide stays where the original's is (the plan has no calculation with the faces of «{target}» at the level of the ramp); if the face is farther "
        "than its maximum deviation, move it in QGIS before recomputing.",
        "«{ramp}»: su guía copiada queda donde la de la original (el plan no tiene un cálculo con las caras de «{target}» a la cota de la rampa); si la cara queda más lejos "
        "que su desvío máximo, muévala en QGIS antes de recalcular.",
        "warning",
    ),
    Message(
        "des.carry_with_predecessor",
        "«{name}» is brought too: «{other}», which you chose, leaves from its surface and cannot start anywhere else.",
        "«{name}» se trae también: «{other}», que usted eligió, parte de su superficie y no puede partir de otra.",
        "note",
    ),
    Message(
        "des.carry_start_taken",
        "«{name}»: the surface «{surface}» is already the start of «{other}» in {version}, and each surface is the start of one entity at most; it is not brought.",
        "«{name}»: la superficie «{surface}» ya es la de partida de «{other}» en {version}, y de cada superficie parte una entidad como mucho; no se trae.",
        "warning",
    ),
    Message(
        "des.carry_depends_on_skipped",
        "«{name}» leaves from the surface of «{other}», which is not brought: it is not brought either.",
        "«{name}» parte de la superficie de «{other}», que no se trae: tampoco se trae.",
        "warning",
    ),
    Message(
        "des.carry_parent_uncalculated",
        "«{other}», whose surface it leaves from, could not be calculated.",
        "«{other}», de cuya superficie parte, no se pudo calcular.",
        "warning",
    ),
    # Calcular una entidad traída o heredada «sin calcular» (RF-015-18, CE-015-01; hallazgo C-12; T41): lo que se rechaza.
    Message(
        "des.entity_calculate_done",
        "Entity «{entity}» ({code}) already has a result in {version}: «Calculate…» is for the entities "
        "brought or inherited without one; «Recompute the stale results» redoes a stale one; nothing is "
        "calculated.",
        "La entidad «{entity}» ({code}) ya tiene resultado en {version}: «Calcular…» es para las que se "
        "traen o se heredan sin él; «Recalcular lo obsoleto» rehace la que está obsoleta; no se calcula "
        "nada.",
    ),
    Message(
        "des.entity_calculate_missing",
        "Entity «{entity}» ({code}) cannot be calculated in {version}: «{field}» has no value (for "
        "example, when it was brought and the surface it started from was not in {version}, or another "
        "entity already started from it); discard it with «Discard…» and create it again under another "
        "name (the name of a discarded entity stays taken): a platform with «Platform…» and a road "
        "with «Road…»; nothing is calculated.",
        "La entidad «{entity}» ({code}) no se puede calcular en {version}: «{field}» no tiene valor "
        "(por ejemplo, si al traerla la superficie de la que partía no estaba en {version} o ya partía "
        "de ella otra entidad); descártela con «Descartar…» y créela de nuevo con otro nombre (el de "
        "una descartada sigue ocupado): una plataforma con «Plataforma…» y una pista con «Pista…»; no "
        "se calcula nada.",
    ),
    # La vista previa de una entidad de diseño (T29; RF-015-26): lo que dice antes de calcular ---
    Message(
        "des.preview_entity",
        "Preview of «{entity}» ({code}) in {version}: footprint of {cells} cells ({area} m²), "
        "axis of {length} m, level from {start_level} m at the start of the axis (abscissa 0) to "
        "{end_level} m at its end, gradient {gradient} %.",
        "Vista previa de «{entity}» ({code}) en {version}: huella de {cells} celdas ({area} m²), "
        "eje de {length} m, rasante de {start_level} m al inicio del eje (abscisa 0) a "
        "{end_level} m al final, pendiente del {gradient} %.",
        "note",
    ),
    Message(
        "des.preview_entity_declares",
        "It will declare its footprint as a protected zone with a guard of {guard} m: {area} m² "
        "with the guard.",
        "Declarará su huella como una zona protegida con un resguardo de {guard} m: {area} m² con "
        "el resguardo.",
        "note",
    ),
    Message(
        "des.preview_entity_declares_none",
        "It does not protect its footprint: it declares no constraint.",
        "No protege su huella: no declara ninguna restricción.",
        "note",
    ),
    Message(
        "des.preview_entity_supported",
        "{count} designs rest on it or start from it: {items}.",
        "Se apoyan en ella o parten de ella {count} diseños: {items}.",
        "note",
        count="count",
        one_msgid="{count} design rests on it or starts from it: {items}.",
        one_es="Se apoya en ella o parte de ella {count} diseño: {items}.",
    ),
    Message(
        "des.preview_entity_supported_none",
        "Nothing rests on it and nothing starts from it.",
        "Nada se apoya en ella ni parte de ella.",
        "note",
    ),
    Message(
        "des.preview_entity_masks_missing",
        "The masks of {version} have not been compiled, so the preview of «{entity}» cannot be "
        "drawn; they are compiled before calculating (Design ▸ Legal limits and constraints ▸ "
        "Constraints…).",
        "Las máscaras de {version} no se han compilado, así que no se puede dibujar la vista "
        "previa de «{entity}»; se compilan antes de calcular (Diseño ▸ Límites y restricciones ▸ "
        "Restricciones…).",
        "warning",
    ),
    Message(
        "des.preview_entity_masks_stale",
        "The masks of {version} are stale: a constraint, a sector, a search or a parameter changed "
        "after compiling them, so the preview of «{entity}» cannot be drawn; they are compiled "
        "again before calculating.",
        "Las máscaras de {version} están obsoletas: cambió una restricción, un sector, una "
        "búsqueda o un parámetro después de compilarlas, así que no se puede dibujar la vista "
        "previa de «{entity}»; se compilan de nuevo antes de calcular.",
        "warning",
    ),
    Message(
        "des.preview_entity_uncalculated",
        "«{entity}» ({code}) has no result yet, so there is nothing to preview it from; calculate "
        "it first (menu Entity ▾ ▸ Calculate…).",
        "«{entity}» ({code}) aún no tiene resultado, así que no hay de dónde sacar su vista "
        "previa; calcúlela antes (menú Entidad ▾ ▸ Calcular…).",
        "warning",
    ),
    # La vista previa de las marcas de los acopios y de la zona de coronación del contrafuerte (spec 016, T32; RF-016-23): lo que dice
    # antes de calcular. Una detección sobre una superficie de una versión dice la versión; sobre una del proyecto, el proyecto.
    Message(
        "des.preview_stockpile",
        "Preview of «{entity}» ({code}) in {version}: {marks} marks with a total area of {area} m², to be detected on the surface "
        "«{surface}»; each one is enlarged by its margin ({margin} m unless its layer gives another).",
        "Vista previa de «{entity}» ({code}) en {version}: {marks} marcas con un área total de {area} m², que se detectarán sobre la "
        "superficie «{surface}»; cada una se amplía por su margen ({margin} m salvo que su capa dé otro).",
        "note",
        count="marks",
        one_msgid="Preview of «{entity}» ({code}) in {version}: {marks} mark with a total area of {area} m², to be detected on the "
                  "surface «{surface}»; it is enlarged by its margin ({margin} m unless its layer gives another).",
        one_es="Vista previa de «{entity}» ({code}) en {version}: {marks} marca con un área total de {area} m², que se detectará sobre "
               "la superficie «{surface}»; se amplía por su margen ({margin} m salvo que su capa dé otro).",
    ),
    Message(
        "des.preview_stockpile_project",
        "Preview of «{entity}» ({code}) in the project: {marks} marks with a total area of {area} m², to be detected on the surface "
        "«{surface}»; each one is enlarged by its margin ({margin} m unless its layer gives another).",
        "Vista previa de «{entity}» ({code}) en el proyecto: {marks} marcas con un área total de {area} m², que se detectarán sobre la "
        "superficie «{surface}»; cada una se amplía por su margen ({margin} m salvo que su capa dé otro).",
        "note",
        count="marks",
        one_msgid="Preview of «{entity}» ({code}) in the project: {marks} mark with a total area of {area} m², to be detected on the "
                  "surface «{surface}»; it is enlarged by its margin ({margin} m unless its layer gives another).",
        one_es="Vista previa de «{entity}» ({code}) en el proyecto: {marks} marca con un área total de {area} m², que se detectará "
               "sobre la superficie «{surface}»; se amplía por su margen ({margin} m salvo que su capa dé otro).",
    ),
    Message(
        "des.preview_stockpile_candidates",
        "The candidates without a mark will also be searched for in the perimeter of action; they are not drawn, because they have "
        "no mark.",
        "También se buscarán los candidatos sin marca en el perímetro de actuación; no se dibujan, porque no tienen marca.",
        "note",
    ),
    Message(
        "des.preview_buttress",
        "Preview of «{entity}» ({code}) in {version}: crown zone of {cells} cells ({area} m²), the polygon «{feature}» of the layer "
        "«{layer}».",
        "Vista previa de «{entity}» ({code}) en {version}: zona de coronación de {cells} celdas ({area} m²), el polígono «{feature}» "
        "de la capa «{layer}».",
        "note",
    ),
    Message(
        "des.preview_buttress_crown",
        "Crown at {crown} m with the bench profile {profile}.",
        "Coronación a {crown} m con el perfil de banco {profile}.",
        "note",
    ),
    Message(
        "des.preview_buttress_crown_none",
        "The crown elevation is not chosen yet: it has no default value and «Calculate» asks for it (bench profile {profile}).",
        "Aún no se ha elegido la cota de coronación: no tiene valor por defecto y «Calcular» la pide (perfil de banco {profile}).",
        "note",
    ),
    Message(
        "des.preview_buttress_declares",
        "It will declare its crown zone «without cut» with a guard of {guard} m: {area} m² with the guard.",
        "Declarará su zona de coronación «sin corte» con un resguardo de {guard} m: {area} m² con el resguardo.",
        "note",
    ),
    Message(
        "des.preview_buttress_declares_none",
        "It does not protect its crown zone: it declares no constraint.",
        "No protege su zona de coronación: no declara ninguna restricción.",
        "note",
    ),
    Message(
        "des.preview_buttress_guard_missing",
        "It protects its crown zone (the default) but the guard is not chosen yet: it has no default value and «Calculate» asks for "
        "it; only the crown zone is drawn.",
        "Protege su zona de coronación (lo habitual) pero aún no se ha elegido el resguardo: no tiene valor por defecto y «Calcular» "
        "lo pide; solo se dibuja la zona de coronación.",
        "warning",
    ),
    Message(
        "des.preview_buttress_zone_empty",
        "No cell of the grid has its centre inside the polygon «{feature}» of the layer «{layer}»: the buttress would have no crown "
        "zone, so nothing is drawn.",
        "Ninguna celda de la rejilla tiene su centro dentro del polígono «{feature}» de la capa «{layer}»: el contrafuerte no tendría "
        "zona de coronación, así que no se dibuja nada.",
        "warning",
    ),
    # La vista previa de una pista (spec 017, T28; RF-017-26, RF-017-09): lo que dice antes de calcular (el origen, el destino y el pasillo de la ruta o la línea que sigue) y tras calcular
    # o de una pista de la versión (el eje y su rasante). Con la familia ``des.preview_*``: ``des.road_*`` es una familia cerrada.
    Message(
        "des.preview_road_trace",
        "Preview of «{entity}» ({code}) in {version}: the route will be searched from the origin to the destination on «{surface}» with the profile {profile} (section of {section} m, "
        "carriageway of {carriageway} m); nothing is calculated or written.",
        "Vista previa de «{entity}» ({code}) en {version}: la ruta se buscará del origen al destino sobre «{surface}» con el perfil {profile} (sección de {section} m, calzada de "
        "{carriageway} m); no se calcula ni se escribe nada.",
        "note",
    ),
    Message(
        "des.preview_road_corridor",
        "Corridor of the route: the nodes of the 2D network of {mesh} m that lie on a way at most {margin} m longer than the shortest one (corridor nodes: {nodes}); the route is searched "
        "inside it and cannot be shorter than {bound} m (the margin is slack, not a width).",
        "Pasillo de la ruta: los nodos de la red 2D de {mesh} m por los que pasa un camino que mide como mucho {margin} m más que el más corto (nodos del pasillo: {nodes}); la ruta se busca "
        "dentro de él y no puede ser más corta de {bound} m (la holgura no es un ancho).",
        "note",
    ),
    Message(
        "des.preview_road_unreachable",
        "The 2D network does not reach the origin from the destination with the design gradient of the profile and the heights admitted: «Calculate» would find no route, so no corridor is drawn.",
        "La red 2D no llega al origen desde el destino con la pendiente de diseño del perfil y las alturas admitidas: «Calcular» no encontraría ruta, así que no se dibuja ningún pasillo.",
        "warning",
    ),
    Message(
        "des.preview_road_level_destination",
        "The destination is a level: the route ends at the first node of the drawn zone whose ground differs from {level} m by less than {tolerance} m.",
        "El destino es una cota: la ruta acaba en el primer nodo de la zona dibujada cuyo terreno difiere de {level} m en menos de {tolerance} m.",
        "note",
    ),
    Message(
        "des.preview_road_line",
        "Preview of «{entity}» ({code}) in {version}: it follows the line «{feature}» of the layer «{layer}» on «{surface}» with the profile {profile} (section of {section} m, "
        "carriageway of {carriageway} m); no route is searched, so there is no corridor; the axis with its curves and the levels are drawn once calculated.",
        "Vista previa de «{entity}» ({code}) en {version}: sigue la línea «{feature}» de la capa «{layer}» sobre «{surface}» con el perfil {profile} (sección de {section} m, calzada de "
        "{carriageway} m); no se busca ninguna ruta, así que no hay pasillo; el eje con sus curvas y las cotas se dibujan una vez calculado.",
        "note",
    ),
    Message(
        "des.preview_road_calculated",
        "Preview of «{entity}» ({code}) in {version}: axis of {length} m (curves: {curves}) from the level {start_level} m at the origin to {end_level} m at its end, mean gradient {gradient} % "
        "(mean limit of the profile, {limit} %); section of {section} m (carriageway of {carriageway} m). It is what «Calculate» left: nothing is written until it is created.",
        "Vista previa de «{entity}» ({code}) en {version}: eje de {length} m (curvas: {curves}), de la cota {start_level} m en el origen a {end_level} m al final, pendiente media del {gradient} % "
        "(la media máxima del perfil, {limit} %); sección de {section} m (calzada de {carriageway} m). Es lo que dejó «Calcular»: no se escribe nada hasta crearla.",
        "note",
    ),
    Message(
        "des.preview_road_stored",
        "Preview of «{entity}» ({code}) in {version}: axis of {length} m stored in the version, from the level {start_level} m at the origin to {end_level} m at its end, mean gradient {gradient} % "
        "(mean limit of the profile, {limit} %); section of {section} m (carriageway of {carriageway} m).",
        "Vista previa de «{entity}» ({code}) en {version}: eje de {length} m guardado en la versión, de la cota {start_level} m en el origen a {end_level} m al final, pendiente media del {gradient} % "
        "(la media máxima del perfil, {limit} %); sección de {section} m (calzada de {carriageway} m).",
        "note",
    ),
    # La vista previa de la corta por bancos (spec 018, T29; RF-018-32): lo que dice antes de calcular, tras calcular y de una corta de la versión.
    Message(
        "des.preview_pit_before",
        "Preview of «{entity}» ({code}) in {version}: pit on «{surface}»; polygons: {sources}, face direction arrows: {arrows}, ramp starts at a point: {starts}, ramps that start from a bench line (the floor is bench 0): {on_bench}, no-ramp zones: {noramp}, fixed benches: {fixed}; "
        "nothing is calculated or written.",
        "Vista previa de «{entity}» ({code}) en {version}: corta sobre «{surface}»; polígonos: {sources}, flechas de la dirección de la cara: {arrows}, inicios de rampa en un punto: {starts}, rampas que parten de la línea de un banco (el fondo es el banco 0): {on_bench}, zonas sin rampa: "
        "{noramp}, bancos fijados: {fixed}; no se calcula ni se escribe nada.",
        "note",
    ),
    Message(
        "des.preview_pit_calculated",
        "Preview of «{entity}» ({code}) in {version}, as left by «Calculate»: {benches} benches, {cut} m³ of cut, ramps: {ramps}, findings: {findings}; nothing is written.",
        "Vista previa de «{entity}» ({code}) en {version}, tal como la dejó «Calcular»: {benches} bancos, {cut} m³ de corte, rampas: {ramps}, hallazgos: {findings}; no "
        "se escribe nada.",
        "note",
        "benches",
        "Preview of «{entity}» ({code}) in {version}, as left by «Calculate»: {benches} bench, {cut} m³ of cut, ramps: {ramps}, findings: {findings}; nothing is written.",
        "Vista previa de «{entity}» ({code}) en {version}, tal como la dejó «Calcular»: {benches} banco, {cut} m³ de corte, rampas: {ramps}, hallazgos: {findings}; no "
        "se escribe nada.",
    ),
    Message(
        "des.preview_pit_stored",
        "Preview of «{entity}» ({code}) in {version}: {benches} benches stored in the version, ramps: {ramps}, findings: {findings}.",
        "Vista previa de «{entity}» ({code}) en {version}: {benches} bancos guardados en la versión, rampas: {ramps}, hallazgos: {findings}.",
        "note",
        "benches",
        "Preview of «{entity}» ({code}) in {version}: {benches} bench stored in the version, ramps: {ramps}, findings: {findings}.",
        "Vista previa de «{entity}» ({code}) en {version}: {benches} banco guardado en la versión, rampas: {ramps}, hallazgos: {findings}.",
    ),
    # La vista previa de las rampas por guía (spec 032, T15; RF-032-23): antes de calcular, lo que cae fuera de los límites y tras calcular.
    Message(
        "des.preview_pit_guide_before",
        "Guided ramp «{ramp}»: guide of {vertices} vertices and {length} m up to the level {top} m at {gradient} % (dashed); the axis, the band, the "
        "landings, the switchbacks, the setback and the fill are drawn when the pit is calculated.",
        "Rampa por guía «{ramp}»: guía de {vertices} vértices y {length} m hasta la cota {top} m al {gradient} % (discontinua); el eje, la banda, "
        "los rellanos, las revueltas, lo retranqueado y el terraplén se dibujan al calcular la corta.",
        "note",
    ),
    Message(
        "des.preview_pit_guide_outside",
        "Guided ramp «{ramp}»: {length} m of its guide fall outside the allowed cut, over an untouchable area or in a zone without a ramp (in red "
        "with a cross); «Calculate» will reject it like this: move the guide.",
        "Rampa por guía «{ramp}»: {length} m de su guía caen fuera del corte admitido, sobre un intocable o en una zona sin rampa (en rojo y con "
        "cruz); «Calcular» la rechazará así: mueva la guía.",
        "warning",
    ),
    Message(
        "des.preview_pit_guide_calculated",
        "Guided ramp «{ramp}»: axis of {length} m from the level {start_level} m to {end_level} m, mean gradient {gradient} %; crown setback up to "
        "{setback} m, extra cut {cut} m³, fill {fill} m³; nothing is written.",
        "Rampa por guía «{ramp}»: eje de {length} m de la cota {start_level} m a la {end_level} m, pendiente media del {gradient} %; retranqueo "
        "de la coronación hasta {setback} m, desmonte de más {cut} m³, terraplén {fill} m³; no se escribe nada.",
        "note",
    ),
    # La vista previa de «Proponer el trazado…» (T44, D-1; RF-017-26, RF-017-28): una propuesta no es una entidad (sin código) y no tiene sección ni borde: lo que dice antes de calcular y tras calcular.
    Message(
        "des.preview_propose_trace",
        "Preview of the proposed route «{entity}» in {version}: the route will be searched from the origin to the destination on «{surface}» with the profile {profile}; it changes no surface and it is not "
        "an entity, so a surface that another entity already starts from is no obstacle; nothing is calculated or written.",
        "Vista previa de la propuesta «{entity}» en {version}: la ruta se buscará del origen al destino sobre «{surface}» con el perfil {profile}; no cambia ninguna superficie y no es una entidad, así "
        "que una superficie de la que ya parte otra entidad no es un obstáculo; no se calcula ni se escribe nada.",
        "note",
    ),
    Message(
        "des.preview_propose_calculated",
        "Preview of the proposed route «{entity}» in {version}: axis of {length} m (curves: {curves}) from the level {start_level} m at the origin to {end_level} m at its end, mean gradient {gradient} % "
        "(mean limit of the profile, {limit} %). It is what «Calculate» left: it has no section, and nothing is written until it is created.",
        "Vista previa de la propuesta «{entity}» en {version}: eje de {length} m (curvas: {curves}), de la cota {start_level} m en el origen a {end_level} m al final, pendiente media del {gradient} % "
        "(la media máxima del perfil, {limit} %). Es lo que dejó «Calcular»: no tiene sección y no se escribe nada hasta crearla.",
        "note",
    ),
    # Los cuatro tipos de entidad de la 016 (T03; plan 016 §5.1 y §5.5; RF-016-04 a 07, 12 a 15, 18 a 22). La detección de
    # acopios: el acopio que se rechaza (se informa en el resumen y no se registra) nombra su marca, el caso y su lugar.
    Message(
        "des.stockpile_no_cells",
        "Stockpile «{mark}» is not registered: no cell of its mark rises more than {threshold} m above its base "
        "(mark centred at x = {x} m, y = {y} m); check the mark and the surface it is detected on.",
        "El acopio «{mark}» no se registra: ninguna celda de su marca queda a más de {threshold} m sobre su base "
        "(marca centrada en x = {x} m, y = {y} m); revise la marca y la superficie sobre la que se detecta.",
        "warning",
    ),
    Message(
        "des.stockpile_no_terrain",
        "Stockpile «{mark}» is not registered: the surface has no data in its footprint (cells without data: "
        "{cells}; the first one at x = {x} m, y = {y} m); stockpiles are only detected on terrain that exists.",
        "El acopio «{mark}» no se registra: la superficie no tiene dato en su huella (celdas sin dato: {cells}; la "
        "primera en x = {x} m, y = {y} m); los acopios solo se detectan sobre terreno que existe.",
        "warning",
    ),
    Message(
        "des.stockpile_no_terrain_crown",
        "Stockpile «{mark}» is not registered: the surface has no data in its crown, the ring around its footprint "
        "where its base plane is fitted (cells without data: {cells}; the first one at x = {x} m, y = {y} m).",
        "El acopio «{mark}» no se registra: la superficie no tiene dato en su corona, el anillo alrededor de su "
        "huella donde se ajusta su plano de base (celdas sin dato: {cells}; la primera en x = {x} m, y = {y} m).",
        "warning",
    ),
    Message(
        "des.stockpile_no_crown_cells",
        "Stockpile «{mark}» is not registered: its crown, the ring from {inner} m to {outer} m around its "
        "footprint, has no cell to fit its base plane on (mark centred at x = {x} m, y = {y} m); widen the crown or "
        "give the mark a base surface.",
        "El acopio «{mark}» no se registra: su corona, el anillo de {inner} m a {outer} m alrededor de su huella, no "
        "tiene ninguna celda en la que ajustar su plano de base (marca centrada en x = {x} m, y = {y} m); amplíe la "
        "corona o dé a la marca una superficie de base.",
        "warning",
    ),
    Message(
        "des.stockpile_marks_overlap",
        "Marks «{mark}» and «{other}» overlap by {area} m² (around x = {x} m, y = {y} m): neither stockpile is "
        "registered; each stockpile has its own mark, redraw them so that they do not overlap; the other marks are "
        "detected as usual.",
        "Las marcas «{mark}» y «{other}» se solapan en {area} m² (en torno a x = {x} m, y = {y} m): no se registra "
        "ninguno de los dos acopios; cada acopio tiene su propia marca, dibújelas de modo que no se solapen; las demás "
        "marcas se detectan como siempre.",
        "warning",
    ),
    # Lo que rechaza **antes de calcular** la preparación de la detección (T11; RF-016-02, RF-016-04, RF-015-08): la capa
    # de marcas, sus campos, sus polígonos y el nombre de la detección. Un acopio que se rechaza al calcularlo no está aquí.
    Message(
        "des.stockpile_layer_field",
        "Layer «{layer}» has no field «{value}» that can be read as «{field}» (text for the name, the material and "
        "the base; a number for the margin); the fields of the layer are: {fields}; choose another one in the dialog; "
        "nothing is calculated.",
        "La capa «{layer}» no tiene ningún campo «{value}» que se pueda leer como «{field}» (de texto para el nombre, "
        "el material y la base; un número para el margen); sus campos son: {fields}; elija otro en el diálogo; no se "
        "calcula nada.",
    ),
    Message(
        "des.stockpile_mark_repeated",
        "Layer «{layer}» has several marks called «{value}» (fid {fids}); the name of a mark is the key of its "
        "stockpile and each one needs its own; rename them in QGIS; nothing is calculated.",
        "La capa «{layer}» tiene varias marcas llamadas «{value}» (fid {fids}); el nombre de una marca es la clave de "
        "su acopio y cada una necesita el suyo; cámbieles el nombre en QGIS; no se calcula nada.",
    ),
    Message(
        "des.stockpile_mark_geometry",
        "Layer «{layer}», mark «{entity}»: its polygon is not valid ({value}: self_intersecting, it crosses itself; "
        "no_area, it has no area; hole_outside, a hole is outside its outline or inside another hole; overlap, two "
        "of its parts overlap); correct it in QGIS; nothing is calculated.",
        "Capa «{layer}», marca «{entity}»: su polígono no es válido ({value}: self_intersecting, se corta a sí "
        "mismo; no_area, no tiene área; hole_outside, un hueco queda fuera de su contorno o dentro de otro hueco; "
        "overlap, dos de sus partes se solapan); corríjalo en QGIS; no se calcula nada.",
    ),
    Message(
        "des.stockpile_mark_no_cells",
        "Layer «{layer}», mark «{entity}»: its polygon has no cell in the project grid (a cell is part of it if its "
        "centre is inside); check its position and its size; nothing is calculated.",
        "Capa «{layer}», marca «{entity}»: su polígono no tiene ninguna celda en la rejilla del proyecto (una celda "
        "es suya si su centro queda dentro); revise su posición y su tamaño; no se calcula nada.",
    ),
    Message(
        "des.stockpile_no_marks",
        "Layer «{layer}» has no marks and the candidates were not asked for, so there is nothing to detect; draw the "
        "marks in QGIS or ask for the candidates; nothing is calculated.",
        "La capa «{layer}» no tiene ninguna marca y no se pidieron los candidatos, así que no hay nada que detectar; "
        "dibuje las marcas en QGIS o pida los candidatos; no se calcula nada.",
    ),
    Message(
        "des.stockpile_name_repeated_project",
        "The name «{value}» is already used by entity «{other}» in the project; give each detection of the project "
        "its own name; nothing is calculated.",
        "El nombre «{value}» ya lo tiene la entidad «{other}» en el proyecto; dé a cada detección del proyecto su "
        "propio nombre; no se calcula nada.",
    ),
    # Lo que rechaza **al calcular** una detección con decisiones sobre sus candidatos (T13; RF-016-10, P-14).
    Message(
        "des.stockpile_decisions_invalid",
        "The decisions on the candidates of the stockpile detection «{entity}» are not valid ({detail}); the list of "
        "candidates writes them, do not edit them by hand; nothing is calculated.",
        "Las decisiones sobre los candidatos de la detección de acopios «{entity}» no son válidas ({detail}); las "
        "escribe la lista de candidatos, no las edite a mano; no se calcula nada.",
    ),
    Message(
        "des.stockpile_candidate_key_taken",
        "A mark of the layer is called «{value}», the key that the candidate converted into a stockpile needs; the "
        "name of a mark is the key of its stockpile and each one needs its own; rename the mark in QGIS; nothing is "
        "calculated.",
        "Una marca de la capa se llama «{value}», la clave que necesita el candidato convertido en acopio; el nombre "
        "de una marca es la clave de su acopio y cada una necesita la suya; cámbiele el nombre a la marca en QGIS; no "
        "se calcula nada.",
    ),
    Message(
        "des.stockpile_material_repeated",
        "Layer «{layer}» has the materials «{value}» and «{other}», which give the same name of data; each material "
        "has its own base and thickness (one data each), so write each one in the same way; correct the field in "
        "QGIS; nothing is calculated.",
        "La capa «{layer}» tiene los materiales «{value}» y «{other}», que dan el mismo nombre de dato; cada material "
        "tiene su propia base y su espesor (un dato cada uno), así que escriba cada uno de la misma manera; corrija el "
        "campo en QGIS; no se calcula nada.",
    ),
    Message(
        "des.stockpile_scope_changed",
        "The stockpile detection «{name}» was made on a surface of its own scope (the project or a version) and its "
        "surface is now «{surface}», which belongs to another one: a detection takes its scope from its surface (on a "
        "surface of the project it belongs to the project, on one of a version, to that version), so it cannot be "
        "recalculated as the same operation; create the detection again on the surface you want; nothing is calculated.",
        "La detección de acopios «{name}» se hizo sobre una superficie de su ámbito (el proyecto o una versión) y su "
        "superficie es ahora «{surface}», de otro: una detección toma su ámbito de su superficie (sobre una superficie del "
        "proyecto es del proyecto; sobre una de una versión, de esa versión), así que no se puede recalcular como la misma "
        "operación; cree la detección otra vez sobre la superficie que quiera; no se calcula nada.",
    ),
    Message(
        "des.stockpile_footprint_at_edge",
        "Stockpile «{mark}»: its footprint reaches the edge of its mark enlarged by the margin (at x = {x} m, "
        "y = {y} m), so the stockpile may be larger than its mark; the stockpile carries this note.",
        "Acopio «{mark}»: su huella llega al borde de su marca ampliada por el margen (en x = {x} m, y = {y} m), de "
        "modo que el acopio puede ser mayor que su marca; el acopio lleva esta nota.",
        "warning",
    ),
    Message(
        "des.stockpile_several_zones",
        "Stockpile «{mark}»: its mark touches more than one connected zone above its base (zones: {zones}; around "
        "x = {x} m, y = {y} m); the largest one is taken as the stockpile and the stockpile carries this note.",
        "Acopio «{mark}»: su marca toca más de una zona conexa por encima de su base (zonas: {zones}; en torno a "
        "x = {x} m, y = {y} m); se toma la mayor como acopio y el acopio lleva esta nota.",
        "warning",
    ),
    Message(
        "des.stockpile_crown_few_flat",
        "Stockpile «{mark}»: only {area} m² of its crown are flatter than {slope}°, less than the {minimum} m² "
        "needed, so the whole crown is used to fit its base plane (around x = {x} m, y = {y} m); the stockpile "
        "carries this note.",
        "Acopio «{mark}»: solo {area} m² de su corona son más llanos que {slope}°, menos de los {minimum} m² que "
        "hacen falta, así que se usa toda la corona para ajustar su plano de base (en torno a x = {x} m, "
        "y = {y} m); el acopio lleva esta nota.",
        "warning",
    ),
    Message(
        "des.stockpile_not_converged",
        "Stockpile «{mark}»: its base plane and its footprint did not settle in {turns} rounds (around x = {x} m, "
        "y = {y} m); the last ones are kept and the stockpile carries this note.",
        "Acopio «{mark}»: su plano de base y su huella no se estabilizaron en {turns} vueltas (en torno a "
        "x = {x} m, y = {y} m); se quedan los últimos y el acopio lleva esta nota.",
        "warning",
    ),
    Message(
        "des.stockpile_shared_cells",
        "Stockpiles «{mark}» and «{other}» share {area} m² of footprint (around x = {x} m, y = {y} m): each shared "
        "cell is given to the mark that contains it or, if both or neither contain it, to the nearest one.",
        "Los acopios «{mark}» y «{other}» comparten {area} m² de huella (en torno a x = {x} m, y = {y} m): cada "
        "celda común se da a la marca que la contiene o, si la contienen las dos o ninguna, a la más próxima.",
        "warning",
    ),
    Message(
        "des.stockpile_tilt_limited",
        "The base plane of stockpile «{mark}» is tilted {fitted}°, more than the maximum of {limit}° (a "
        "hypothesis): it is limited to {limit}°, keeping the azimuth of its steepest slope and resting its level on "
        "the {quantile} quantile of the residuals of its crown (around x = {x} m, y = {y} m); the stockpile carries "
        "this note.",
        "El plano de base del acopio «{mark}» está inclinado {fitted}°, más que el máximo de {limit}° (una "
        "hipótesis): se limita a {limit}°, conservando el azimut de su máxima pendiente y apoyando su nivel en el "
        "cuantil {quantile} de los residuos de su corona (en torno a x = {x} m, y = {y} m); el acopio lleva esta "
        "nota.",
        "warning",
    ),
    # El resumen de «Calcular» la detección (T12; RF-016-04 a 08, RF-015-03): la cabecera, un renglón por acopio y por
    # candidato, los candidatos y lo que quedará obsoleto al repetir la detección. Notas: lo que avisan son los de arriba.
    Message(
        "des.stockpile_summary",
        "Stockpile detection «{entity}» ({code}): {stockpiles} stockpiles with {area} m² of footprint and {volume} "
        "m³ in total.",
        "Detección de acopios «{entity}» ({code}): {stockpiles} acopios con {area} m² de huella y {volume} m³ en "
        "total.",
        "note",
        count="stockpiles",
        one_msgid="Stockpile detection «{entity}» ({code}): {stockpiles} stockpile with {area} m² of footprint and "
        "{volume} m³ in total.",
        one_es="Detección de acopios «{entity}» ({code}): {stockpiles} acopio con {area} m² de huella y {volume} m³ "
        "en total.",
    ),
    Message(
        "des.stockpile_item",
        "Stockpile «{mark}» (material {material}): footprint {area} m², volume {volume} m³, maximum thickness "
        "{thickness} m; base plane at {level} m at its centre, sloping {slope} % towards {azimuth}° (around x = {x} "
        "m, y = {y} m).",
        "Acopio «{mark}» (material {material}): huella de {area} m², volumen de {volume} m³, espesor máximo de "
        "{thickness} m; plano de base a {level} m en su centro, con una pendiente del {slope} % hacia el azimut "
        "{azimuth}° (en torno a x = {x} m, y = {y} m).",
        "note",
    ),
    Message(
        "des.stockpile_item_own_base",
        "Stockpile «{mark}» (material {material}): footprint {area} m², volume {volume} m³, maximum thickness "
        "{thickness} m; its base is the surface «{base}» (around x = {x} m, y = {y} m).",
        "Acopio «{mark}» (material {material}): huella de {area} m², volumen de {volume} m³, espesor máximo de "
        "{thickness} m; su base es la superficie «{base}» (en torno a x = {x} m, y = {y} m).",
        "note",
    ),
    Message(
        "des.stockpile_candidates",
        "{candidates} candidates without a mark found among {zones} zones that stand out: {on_marks} over a mark, "
        "{out_of_range} out of the area range and {rejected} that could not be formed; none is a stockpile until you "
        "convert it, or discard it with a reason, in the list of candidates.",
        "{candidates} candidatos sin marca entre {zones} zonas que sobresalen: {on_marks} sobre una marca, "
        "{out_of_range} fuera del rango de área y {rejected} que no se pudieron formar; ninguno es un acopio hasta "
        "que lo convierta, o lo descarte con un motivo, en la lista de candidatos.",
        "note",
        count="candidates",
        one_msgid="{candidates} candidate without a mark found among {zones} zones that stand out: {on_marks} over a "
        "mark, {out_of_range} out of the area range and {rejected} that could not be formed; it is not a stockpile "
        "until you convert it, or discard it with a reason, in the list of candidates.",
        one_es="{candidates} candidato sin marca entre {zones} zonas que sobresalen: {on_marks} sobre una marca, "
        "{out_of_range} fuera del rango de área y {rejected} que no se pudieron formar; no es un acopio hasta que lo "
        "convierta, o lo descarte con un motivo, en la lista de candidatos.",
    ),
    Message(
        "des.stockpile_candidate_item",
        "Candidate {candidate}: footprint {area} m², volume {volume} m³, base plane at {level} m at its centre, "
        "sloping {slope} % towards {azimuth}° (around x = {x} m, y = {y} m).",
        "Candidato {candidate}: huella de {area} m², volumen de {volume} m³, plano de base a {level} m en su centro, "
        "con una pendiente del {slope} % hacia el azimut {azimuth}° (en torno a x = {x} m, y = {y} m).",
        "note",
    ),
    Message(
        "des.stockpile_more_candidates",
        "… and {candidates} more candidates (in the list of candidates)",
        "… y {candidates} candidatos más (en la lista de candidatos)",
        "note",
        count="candidates",
        one_msgid="… and {candidates} more candidate (in the list of candidates)",
        one_es="… y {candidates} candidato más (en la lista de candidatos)",
    ),
    Message(
        "des.stockpile_obsolete_dependents",
        "Repeating the stockpile detection «{entity}» will make {operations} operations that depended on it stale: "
        "{items}.",
        "Al repetir la detección de acopios «{entity}», quedarán obsoletas {operations} operaciones que dependían "
        "de ella: {items}.",
        "note",
        count="operations",
        one_msgid="Repeating the stockpile detection «{entity}» will make {operations} operation that depended on "
        "it stale: {items}.",
        one_es="Al repetir la detección de acopios «{entity}», quedará obsoleta {operations} operación que dependía "
        "de ella: {items}.",
    ),
    Message(
        "des.stockpile_declared_reason",
        "declared by stockpile detection {name}",
        "declarada por la detección de acopios {name}",
        "note",
    ),
    Message(
        "des.stockpile_support_removed",
        "the stockpile detection «{name}» was discarded",
        "se descartó la detección de acopios «{name}»",
        "note",
    ),
    # La retirada de un acopio (RF-016-12 a 15).
    Message(
        "des.removal_stockpile_unknown",
        "Removal «{entity}»: «{field}» = {value} is not a stockpile of a calculated detection of {where} (use the "
        "reference of the detection and the key of its mark, for example STK-001#Acopio 1); choose a stockpile of a "
        "detection that is calculated and not discarded; nothing is calculated.",
        "Retirada «{entity}»: «{field}» = {value} no es un acopio de una detección calculada de {where} (use la "
        "referencia de la detección y la clave de su marca, por ejemplo STK-001#Acopio 1); elija un acopio de una "
        "detección calculada y no descartada; no se calcula nada.",
    ),
    Message(
        "des.removal_detection_stale",
        "Stockpile «{stockpile}» cannot be removed: its detection «{detection}» is stale ({cause}); recompute the "
        "detection first; nothing is created.",
        "El acopio «{stockpile}» no se puede retirar: su detección «{detection}» está obsoleta ({cause}); "
        "recalcule antes la detección; no se crea nada.",
    ),
    Message(
        "des.removal_nothing",
        "Stockpile «{stockpile}» is no longer on the start surface: 0 m³ are removed.",
        "El acopio «{stockpile}» ya no está en la superficie de partida: se retiran 0 m³.",
        "warning",
    ),
    Message(
        "des.removal_kept",
        "{volume} m³ of stockpile «{stockpile}» are not removed: the masks do not admit removing there (the perimeter, the "
        "legal limit or an untouchable); most of it is around x = {x} m, y = {y} m; the rest of the stockpile is removed as "
        "usual and what stays is the ground the masks protect.",
        "{volume} m³ del acopio «{stockpile}» no se retiran: las máscaras no admiten retirar ahí (el perímetro, el límite "
        "legal o un intocable); lo no retirado está en torno a x = {x} m, y = {y} m; el resto del acopio se retira como "
        "siempre y lo que queda es el terreno que las máscaras protegen.",
        "warning",
    ),
    # T53 (decisión 8 de «Para Samuel», 20/11/2026): la retirada tolera las celdas de su huella sin dato (la excepción de la 016 a RF-015-09)
    # pero las avisa con su lugar (RF-015-13).
    Message(
        "des.removal_no_data",
        "Removal of stockpile «{stockpile}»: {cells} cells ({area} m²) of its footprint have no data in the start surface, "
        "the first at x = {x} m, y = {y} m; the cells without data are left as they are and do not count in the volume; it "
        "can still be created.",
        "Retirada del acopio «{stockpile}»: {cells} celdas ({area} m²) de su huella no tienen dato en la superficie de "
        "partida, la primera en x = {x} m, y = {y} m; las celdas sin dato se dejan como están y no cuentan en el "
        "volumen; se puede crear igualmente.",
        "warning",
        count="cells",
        one_msgid="Removal of stockpile «{stockpile}»: {cells} cell ({area} m²) of its footprint has no data in the start "
        "surface, at x = {x} m, y = {y} m; the cell without data is left as it is and does not count in the volume; it "
        "can still be created.",
        one_es="Retirada del acopio «{stockpile}»: {cells} celda ({area} m²) de su huella no tiene dato en la superficie "
        "de partida, en x = {x} m, y = {y} m; la celda sin dato se deja como está y no cuenta en el volumen; se puede "
        "crear igualmente.",
    ),
    Message(
        "des.removal_resting",
        "{volume} m³ of material rest on stockpile «{stockpile}», placed by {items}; the stockpile is not removed "
        "without your express confirmation.",
        "Sobre el acopio «{stockpile}» se apoyan {volume} m³ de material, que puso {items}; el acopio no se retira "
        "sin su confirmación expresa.",
        "warning",
    ),
    Message(
        "des.removal_resting_unconfirmed",
        "Stockpile «{stockpile}» is not removed: {volume} m³ rest on it and the removal is not created without your "
        "express confirmation; confirm it, or decide what to do with what rests on it; nothing is created.",
        "El acopio «{stockpile}» no se retira: se apoyan en él {volume} m³ y la retirada no se crea sin su "
        "confirmación expresa; confírmela, o decida qué hacer con lo que se apoya en él; no se crea nada.",
    ),
    Message(
        "des.removal_wall",
        "Removing stockpile «{stockpile}» leaves a wall of {height} m at {angle}°, steeper than the transition angle "
        "plus the face tolerance ({limit}°), where the masks do not allow the removal (at x = {x} m, y = {y} m; "
        "created step of that edge: {step} m); it is not created without your express confirmation.",
        "Retirar el acopio «{stockpile}» deja una pared de {height} m a {angle}°, más empinada que el ángulo de "
        "transición más la tolerancia de cara ({limit}°), donde las máscaras no admiten la retirada (en "
        "x = {x} m, y = {y} m; salto creado de ese borde: {step} m); no se crea sin su confirmación expresa.",
        "warning",
    ),
    Message(
        "des.removal_platform_no_plane",
        "Stockpile «{stockpile}» cannot be removed as a platform: its base is not a plane (it has its own base "
        "surface: it is up to {residual} m away from the best plane through its footprint); remove it with a "
        "transition, or make the platform from a layer; nothing is calculated.",
        "El acopio «{stockpile}» no se puede retirar como plataforma: su base no es un plano (tiene una superficie "
        "de base propia: se separa hasta {residual} m del mejor plano de su huella); retírelo con una transición, "
        "o haga la plataforma desde una capa; no se calcula nada.",
    ),
    Message(
        "des.removal_wall_unconfirmed",
        "The removal of stockpile «{stockpile}» is not created: it leaves a wall of {height} m at {angle}° and it is "
        "not created without your express confirmation; confirm the wall, or change the transition or the masks; "
        "nothing is created.",
        "La retirada del acopio «{stockpile}» no se crea: deja una pared de {height} m a {angle}° y no se crea sin "
        "su confirmación expresa; confirme la pared, o cambie la transición o las máscaras; no se crea nada.",
    ),
    Message(
        "des.removal_wall_reason",
        "The wall that removing stockpile «{stockpile}» leaves, {height} m at {angle}°, is steeper than {min_angle}° "
        "and {min_height} m high or more: it needs a reason that stays recorded; nothing is created.",
        "La pared que deja retirar el acopio «{stockpile}», de {height} m a {angle}°, es más empinada que "
        "{min_angle}° y de {min_height} m o más: pide un motivo que queda registrado; no se crea nada.",
    ),
    Message(
        "des.removal_declared_reason",
        "declared by removal {name}",
        "declarada por la retirada {name}",
        "note",
    ),
    Message(
        "des.removal_support_removed",
        "the removal «{name}» was discarded",
        "se descartó la retirada «{name}»",
        "note",
    ),
    # Lo que se apoyaba en el acopio que se retira y «apoyo retirado» por una retirada viva (RF-016-14, RF-015-17; P-9).
    Message(
        "des.removal_resting_surface",
        "{name} (start surface): {volume} m³ supported",
        "{name} (superficie de partida): {volume} m³ apoyados",
        "note",
    ),
    Message(
        "des.removal_stockpile_removed",
        "the stockpile «{stockpile}» was removed by «{name}»",
        "se retiró el acopio «{stockpile}» (retirada «{name}»)",
        "note",
    ),
    Message(
        "des.removal_recompute_waits",
        "«{operation}» is not recomputed: it rests on stockpile «{stockpile}», which «{removal}» removes; it waits "
        "for a decision (redo it on another surface, discard it or give it as good with a reason); nothing is "
        "recomputed.",
        "«{operation}» no se recalcula: se apoya en el acopio «{stockpile}», que retira «{removal}»; espera una "
        "decisión (rehacerla sobre otra superficie, descartarla o darla por buena con un motivo); no se recalcula "
        "nada.",
    ),
    # El contrafuerte (RF-016-18 y 19).
    Message(
        "des.buttress_crown_off_anchor",
        "Layer «{layer}», buttress «{entity}»: the crown level {value} m is not on the anchor of profile "
        "«{profile}» (z₀ + n·h); the nearest anchor level is {anchor} m; no level is chosen for you; nothing is "
        "created.",
        "Capa «{layer}», contrafuerte «{entity}»: la cota de coronación {value} m no es del ancla del perfil "
        "«{profile}» (z₀ + n·h); la cota del ancla más próxima es {anchor} m; no se elige ninguna cota por usted; no "
        "se crea nada.",
    ),
    Message(
        "des.buttress_crown_below_support",
        "Layer «{layer}», buttress «{entity}»: the crown level {value} m is below its support in the whole crown "
        "zone, so there is no buttress; nothing is created.",
        "Capa «{layer}», contrafuerte «{entity}»: la cota de coronación {value} m queda por debajo de su apoyo en "
        "toda la zona de coronación, así que no hay contrafuerte; no se crea nada.",
    ),
    # T48 (hallazgo C-10 b): la coronación igual al apoyo y la zona sin dato no están «por debajo de su apoyo».
    Message(
        "des.buttress_crown_at_support",
        "Layer «{layer}», buttress «{entity}»: the crown level {value} m is not above its support anywhere in the "
        "crown zone (it is level with it where the support is lowest), so there is no buttress; choose a higher "
        "crown level; nothing is created.",
        "Capa «{layer}», contrafuerte «{entity}»: la cota de coronación {value} m no queda por encima de su apoyo en "
        "ningún punto de la zona de coronación (es igual a él donde el apoyo es más bajo), así que no hay "
        "contrafuerte; elija una cota de coronación más alta; no se crea nada.",
    ),
    Message(
        "des.buttress_zone_no_data",
        "Layer «{layer}», buttress «{entity}»: the start surface has no data in the crown zone, so there is no "
        "support to raise the buttress on; check the zone and the start surface; nothing is created.",
        "Capa «{layer}», contrafuerte «{entity}»: la superficie de partida no tiene dato en la zona de coronación, "
        "así que no hay apoyo sobre el que levantar el contrafuerte; revise la zona y la superficie de partida; no se "
        "crea nada.",
    ),
    Message(
        "des.buttress_nothing_rises",
        "Layer «{layer}», buttress «{entity}»: no cell rises: the fill is not admitted where its slopes would reach, so "
        "there is no buttress; nothing is created.",
        "Capa «{layer}», contrafuerte «{entity}»: no sube ninguna celda: el relleno no está admitido donde llegarían "
        "sus taludes, así que no hay contrafuerte; no se crea nada.",
    ),
    Message(
        "des.buttress_foot_cut",
        "Buttress «{entity}»: its foot is cut by the edge of the admitted fill: {area} m² and {volume} m³ are "
        "missing, with a created step of {step} m at x = {x} m, y = {y} m; it can still be created.",
        "Contrafuerte «{entity}»: su pie queda cortado por el borde del relleno admitido: faltan {area} m² y "
        "{volume} m³, con un salto creado de {step} m en x = {x} m, y = {y} m; se puede crear igualmente.",
        "warning",
    ),
    # RF-015-13 con el contrafuerte (T46): lo que la rejilla recorta de su zona de coronación (lo que llega al borde de la rejilla o a celdas
    # sin dato usa ``des.entity_edge_outside``, el de la plataforma).
    Message(
        "des.buttress_footprint_clipped",
        "Buttress «{entity}»: the project grid cuts its crown zone: {area} m² of it ({cells} cells) fall outside the "
        "grid, the first at x = {x} m, y = {y} m; only the part inside is used; enlarge the working window of the "
        "project or move the zone.",
        "Contrafuerte «{entity}»: la rejilla del proyecto recorta su zona de coronación: {area} m² de ella "
        "({cells} celdas) quedan fuera de la rejilla, la primera en x = {x} m, y = {y} m; solo se usa la parte de "
        "dentro; amplíe la ventana de trabajo del proyecto o mueva la zona.",
        "warning",
        count="cells",
        one_msgid="Buttress «{entity}»: the project grid cuts its crown zone: {area} m² of it ({cells} cell) fall "
        "outside the grid, at x = {x} m, y = {y} m; only the part inside is used; enlarge the working window of the "
        "project or move the zone.",
        one_es="Contrafuerte «{entity}»: la rejilla del proyecto recorta su zona de coronación: {area} m² de ella "
        "({cells} celda) quedan fuera de la rejilla, en x = {x} m, y = {y} m; solo se usa la parte de dentro; amplíe "
        "la ventana de trabajo del proyecto o mueva la zona.",
    ),
    # T53 (decisión 8 de «Para Samuel», 20/11/2026): el contrafuerte tolera las celdas de su zona de coronación sin dato en la partida (la
    # excepción de la 016 a RF-015-09: no siembran ni suben) pero las avisa con su lugar (RF-015-13).
    Message(
        "des.buttress_no_data",
        "Buttress «{entity}»: {cells} cells ({area} m²) of its crown zone have no data in the start surface, the first at "
        "x = {x} m, y = {y} m; the cells without data are left as they are and do not count in the volume; it can still "
        "be created.",
        "Contrafuerte «{entity}»: {cells} celdas ({area} m²) de su zona de coronación no tienen dato en la superficie de "
        "partida, la primera en x = {x} m, y = {y} m; las celdas sin dato se dejan como están y no cuentan en el volumen; "
        "se puede crear igualmente.",
        "warning",
        count="cells",
        one_msgid="Buttress «{entity}»: {cells} cell ({area} m²) of its crown zone has no data in the start surface, at "
        "x = {x} m, y = {y} m; the cell without data is left as it is and does not count in the volume; it can still be "
        "created.",
        one_es="Contrafuerte «{entity}»: {cells} celda ({area} m²) de su zona de coronación no tiene dato en la "
        "superficie de partida, en x = {x} m, y = {y} m; la celda sin dato se deja como está y no cuenta en el volumen; "
        "se puede crear igualmente.",
    ),
    Message(
        "des.buttress_declared_reason",
        "declared by buttress {name}",
        "declarada por el contrafuerte {name}",
        "note",
    ),
    Message(
        "des.buttress_support_removed",
        "the buttress «{name}» was discarded",
        "se descartó el contrafuerte «{name}»",
        "note",
    ),
    # El cuerpo apoyado (RF-016-20 a 22).
    Message(
        "des.body_data_outside",
        "Supported body «{entity}»: some thickness data fall outside its footprint and are ignored (data: "
        "{ignored}).",
        "Cuerpo apoyado «{entity}»: hay datos de espesor fuera de su huella y se ignoran (datos: {ignored}).",
        "warning",
    ),
    Message(
        "des.body_far",
        "Supported body «{entity}»: {area} m² ({volume} m³) are farther than {distance} m from the thickness data "
        "(around x = {x} m, y = {y} m); it can still be created.",
        "Cuerpo apoyado «{entity}»: {area} m² ({volume} m³) quedan a más de {distance} m de los datos de espesor "
        "(en torno a x = {x} m, y = {y} m); se puede crear igualmente.",
        "warning",
    ),
    Message(
        "des.body_no_data",
        "Supported body «{entity}»: no thickness datum of layer «{layer}» falls inside its footprint "
        "«{footprint}»; nothing is created.",
        "Cuerpo apoyado «{entity}»: ningún dato de espesor de la capa «{layer}» cae en su huella «{footprint}»; no "
        "se crea nada.",
    ),
    Message(
        "des.body_all_far",
        "Supported body «{entity}»: no cell of its footprint «{footprint}» is within {distance} m of the thickness "
        "data; nothing is created.",
        "Cuerpo apoyado «{entity}»: ninguna celda de su huella «{footprint}» queda a menos de {distance} m de los "
        "datos de espesor; no se crea nada.",
    ),
    # T48 (hallazgo C-10 a): lo que falta es la superficie conocida entera, no la cercanía de los datos.
    Message(
        "des.body_all_unsupported",
        "Supported body «{entity}»: the known surface «{surface}» has no data in any cell of its footprint "
        "«{footprint}», so there is nothing to build the body on; check the footprint and the known surface; nothing "
        "is created.",
        "Cuerpo apoyado «{entity}»: la superficie conocida «{surface}» no tiene dato en ninguna celda de su huella "
        "«{footprint}», así que no hay sobre qué apoyar el cuerpo; revise la huella y la superficie conocida; no se "
        "crea nada.",
    ),
    # RF-015-13 con el cuerpo (T46): lo que la rejilla recorta de su huella (lo que llega al borde de la rejilla o a celdas sin dato usa
    # ``des.entity_edge_outside``, el de la plataforma).
    Message(
        "des.body_footprint_clipped",
        "Supported body «{entity}»: the project grid cuts its footprint: {area} m² of it ({cells} cells) fall outside "
        "the grid, the first at x = {x} m, y = {y} m; only the part inside is calculated; enlarge the working window of "
        "the project or move the footprint.",
        "Cuerpo apoyado «{entity}»: la rejilla del proyecto recorta su huella: {area} m² de ella ({cells} celdas) "
        "quedan fuera de la rejilla, la primera en x = {x} m, y = {y} m; solo se calcula la parte de dentro; amplíe la "
        "ventana de trabajo del proyecto o mueva la huella.",
        "warning",
        count="cells",
        one_msgid="Supported body «{entity}»: the project grid cuts its footprint: {area} m² of it ({cells} cell) fall "
        "outside the grid, at x = {x} m, y = {y} m; only the part inside is calculated; enlarge the working window of "
        "the project or move the footprint.",
        one_es="Cuerpo apoyado «{entity}»: la rejilla del proyecto recorta su huella: {area} m² de ella ({cells} celda) "
        "quedan fuera de la rejilla, en x = {x} m, y = {y} m; solo se calcula la parte de dentro; amplíe la ventana de "
        "trabajo del proyecto o mueva la huella.",
    ),
    # RF-015-13 con el cuerpo «sobre una base» (T46; decisión de la sesión principal, 19/11/2026): el escalón en que termina en el borde de su
    # huella cuando su espesor ahí no es 0. Un renglón informativo (una nota: no un aviso, no va en ámbar) con el mayor escalón y su lugar.
    Message(
        "des.body_edge_step",
        "Supported body «{entity}»: the body ends in a step of up to {step} m at the edge of its footprint, the largest "
        "at x = {x} m, y = {y} m (its thickness at the edge is not 0).",
        "Cuerpo apoyado «{entity}»: el cuerpo termina en un escalón de hasta {step} m en el borde de su huella, el "
        "mayor en x = {x} m, y = {y} m (su espesor en el borde no es 0).",
        "note",
    ),
    # T48: «Cambiar parámetro…» no puede poner a proteger lo que no declara nada (la retirada, el cuerpo y la detección de acopios).
    Message(
        "des.protect_unsupported",
        "«{entity}» is {kind}, which declares no constraint: it cannot protect an area; only platforms and buttresses "
        "do; leave «protect» as it was; nothing is changed.",
        "«{entity}» es {kind}, que no declara ninguna restricción: no puede proteger una zona; solo lo hacen las "
        "plataformas y los contrafuertes; deje «proteger» como estaba; no se cambia nada.",
    ),
    # T25 (decisiones de la sesión principal, 19/11/2026): las celdas de la huella sin superficie conocida, lo que se
    # triangula y lo lento de un TIN de secciones muy separadas (T44: por su coste estimado, no por el área de la huella), y lo
    # que no se puede leer de la capa de los datos.
    Message(
        "des.body_unsupported",
        "Supported body «{entity}»: {area} m² of its footprint have no data in the known surface «{surface}», so "
        "they have no body there (the start surface stays as it is); it can still be created.",
        "Cuerpo apoyado «{entity}»: {area} m² de su huella no tienen dato en la superficie conocida «{surface}», así "
        "que allí no hay cuerpo (la superficie de partida queda como está); se puede crear igualmente.",
        "warning",
    ),
    Message(
        "des.body_many_data",
        "Supported body «{entity}»: {data} thickness data are triangulated (more than {limit}); calculating takes "
        "several seconds more; it can still be created.",
        "Cuerpo apoyado «{entity}»: se triangulan {data} datos de espesor (más de {limit}); calcular tarda varios "
        "segundos más; se puede crear igualmente.",
        "warning",
    ),
    Message(
        "des.body_sections_large",
        "Supported body «{entity}»: calculating its thickness takes about {seconds} s (estimated; more than {limit} s) "
        "because of the separation of its thickness data: the sections are far apart and the triangles between them are "
        "long and costly to calculate; bring the sections closer or split the footprint; it can still be created.",
        "Cuerpo apoyado «{entity}»: calcular su espesor tarda unos {seconds} s estimados (más de {limit} s) por la "
        "separación de los datos de espesor: las secciones están muy separadas y los triángulos entre ellas son largos y "
        "caros de calcular; acerque las secciones o divida la huella; se puede crear igualmente.",
        "warning",
    ),
    Message(
        "des.body_data_kind",
        "Supported body «{entity}»: layer «{layer}» holds {kind}, and the thickness cannot be read as «{value}» "
        "from it: «field» reads points or polygons of an entity layer (gis_fea_) and «z» reads the Z of the vertices "
        "of a layer of 3D lines (gis_brk_); nothing is created.",
        "Cuerpo apoyado «{entity}»: la capa «{layer}» tiene {kind} y de ella no se puede leer el espesor como "
        "«{value}»: «field» lee los puntos o los polígonos de una capa de entidades (gis_fea_) y «z» lee la Z de los "
        "vértices de una capa de líneas 3D (gis_brk_); no se crea nada.",
    ),
    Message(
        "des.body_data_m",
        "Supported body «{entity}»: the M of the vertices of layer «{layer}» does not reach the project (the import "
        "of layers keeps X, Y and Z and drops M); give the thickness in the Z of 3D lines or in a field of points or "
        "polygons; nothing is created.",
        "Cuerpo apoyado «{entity}»: la M de los vértices de la capa «{layer}» no llega al proyecto (la importación de "
        "capas guarda X, Y y Z y descarta la M); dé el espesor en la Z de líneas 3D o en un campo de puntos o "
        "polígonos; no se crea nada.",
    ),
    Message(
        "des.body_declared_reason",
        "declared by supported body {name}",
        "declarada por el cuerpo apoyado {name}",
        "note",
    ),
    Message(
        "des.body_support_removed",
        "the supported body «{name}» was discarded",
        "se descartó el cuerpo apoyado «{name}»",
        "note",
    ),
    # T47 (hallazgo C-4): traer las entidades de otra versión con el cuerpo apoyado, cuya superficie conocida es una referencia más.
    Message(
        "des.body_bring_surface_lost",
        "«{name}»: its known surface «{surface}» is a result of {source} and does not exist in {version}; the body is left "
        "without a known surface and cannot be calculated until you choose one.",
        "«{name}»: su superficie conocida «{surface}» es un resultado de {source} y no existe en {version}; el cuerpo queda "
        "sin superficie conocida y no se puede calcular hasta que elija una.",
        "warning",
    ),
    # --- La pista y la accesibilidad (spec 017, T02; plan 017 §5.1 y §5.5): ``des.road_*`` y ``des.access_*``. -------------------
    # RF-017-04: lo que se rechaza de la geometría de una pista, con la capa, la pista, el campo y el valor.
    Message(
        "des.road_origin_is_destination",
        "Layer «{layer}», haul road «{entity}»: «{field}» = «{value}»: the origin and the destination are the same "
        "point; choose two different points; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = «{value}»: el origen y el destino son el mismo punto; elija dos "
        "puntos distintos; no se crea nada.",
    ),
    Message(
        "des.road_point_outside_grid",
        "Layer «{layer}», haul road «{entity}»: «{field}» = «{value}» falls outside the project grid (x = {x} m, "
        "y = {y} m); choose a point inside it or enlarge the working window of the project; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = «{value}» cae fuera de la rejilla del proyecto (x = {x} m, "
        "y = {y} m); elija un punto dentro de ella o amplíe la ventana de trabajo del proyecto; no se crea nada.",
    ),
    Message(
        "des.road_point_no_data",
        "Layer «{layer}», haul road «{entity}»: «{field}» = «{value}» has no data in the start surface «{surface}» "
        "(x = {x} m, y = {y} m); choose a point with data or another start surface; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = «{value}» no tiene dato en la superficie de partida "
        "«{surface}» (x = {x} m, y = {y} m); elija un punto con dato u otra superficie de partida; no se crea nada.",
    ),
    Message(
        "des.road_line_self_intersects",
        "Layer «{layer}», haul road «{entity}»: «{field}» = «{value}»: the line crosses itself at x = {x} m, "
        "y = {y} m; draw it without crossings; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = «{value}»: la línea se corta a sí misma en x = {x} m, "
        "y = {y} m; dibújela sin cruces; no se crea nada.",
    ),
    Message(
        "des.road_line_no_length",
        "Layer «{layer}», haul road «{entity}»: «{field}» = «{value}»: the line has no length (all its vertices are "
        "the same point); draw a line with at least two different vertices; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = «{value}»: la línea no tiene longitud (todos sus vértices son "
        "el mismo punto); dibuje una línea con al menos dos vértices distintos; no se crea nada.",
    ),
    Message(
        "des.road_line_multipart",
        "Layer «{layer}», haul road «{entity}»: «{field}» = «{value}»: the line has {parts} parts and a haul road "
        "follows a single line; split it into one feature per haul road; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = «{value}»: la línea tiene {parts} partes y una pista sigue una "
        "sola línea; sepárela en una geometría por pista; no se crea nada.",
    ),
    Message(
        "des.road_line_repeated_vertex",
        "Layer «{layer}», haul road «{entity}»: «{field}» = «{value}»: the line repeats the vertex {vertex} "
        "(x = {x} m, y = {y} m); remove the repeated vertex; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = «{value}»: la línea repite el vértice {vertex} "
        "(x = {x} m, y = {y} m); quite el vértice repetido; no se crea nada.",
    ),
    # T49 (hallazgo T47-3): una línea que vuelve por el mismo camino (A → B → A) no se corta a sí misma —sus dos tramos son contiguos—, pero su eje no tiene longitud.
    Message(
        "des.road_line_doubles_back",
        "Layer «{layer}», haul road «{entity}»: «{field}» = «{value}»: the line goes back over itself at x = {x} m, "
        "y = {y} m (it returns along the same path), so its axis has no length; draw a line that does not return "
        "along its own path; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = «{value}»: la línea vuelve sobre sí misma en x = {x} m, "
        "y = {y} m (regresa por el mismo camino) y su eje no tiene longitud; dibuje una línea que no regrese por su "
        "propio camino; no se crea nada.",
    ),
    # T23-a (decisión de la sesión principal, 20/11/2026): una capa de entidades solo guarda X e Y; la Z llega por una capa de líneas
    # 3D (``gis_brk_``) o por la capa propuesta de «Proponer el trazado…».
    Message(
        "des.road_line_no_z",
        "Layer «{layer}», haul road «{entity}»: «{field}» = «{value}»: the line has no Z, and the «3D axis» mode takes "
        "the levels of the haul road (its level profile) from it; a layer of entities (gis_fea_) keeps only X "
        "and Y: use a layer of 3D lines (gis_brk_) or the layer that «Propose the route…» leaves; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = «{value}»: la línea no tiene Z y el modo «eje 3D» toma de ella "
        "la rasante (el perfil de cotas de la pista); una capa de entidades (gis_fea_) guarda solo X e Y: use una "
        "capa de líneas 3D (gis_brk_) o la que deja «Proponer el trazado…»; no se crea nada.",
    ),
    # RF-017-04 y RF-017-07: el perfil de pista que la pista nombra y el perfil mismo.
    Message(
        "des.road_profile_unknown",
        "Layer «{layer}», haul road «{entity}»: «{field}» = «{value}» is not a haul road profile of the version; the "
        "profiles are: {profiles}; create it in Design ▸ Haul roads and entities ▸ Haul road profile… if it does not "
        "exist; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = «{value}» no es un perfil de pista de la versión; los perfiles "
        "son: {profiles}; créelo en Diseño ▸ Pistas y entidades ▸ Perfil de pista… si no existe; no se crea nada.",
    ),
    Message(
        "des.road_profile_name_missing",
        "Haul road profile «{profile}» has no name; give it one, for example PISTA_PRINCIPAL.",
        "El perfil de pista «{profile}» no tiene nombre; póngale uno, por ejemplo PISTA_PRINCIPAL.",
    ),
    Message(
        "des.road_profile_name_repeated",
        "Haul road profile «{profile}» has the name «{value}», which profile «{other}» already has; give each profile "
        "its own name.",
        "El perfil de pista «{profile}» se llama «{value}», como el perfil «{other}»; dé a cada perfil su propio "
        "nombre.",
    ),
    Message(
        "des.road_profile_value_missing",
        "Haul road profile «{profile}»: «{field}» has no value and has no default; declare it in Design ▸ Haul roads "
        "and entities ▸ Haul road profile… before calculating.",
        "Perfil de pista «{profile}»: «{field}» no tiene valor ni lleva ninguno por defecto; declárelo en Diseño ▸ "
        "Pistas y entidades ▸ Perfil de pista… antes de calcular.",
    ),
    Message(
        "des.road_profile_value_range",
        "Haul road profile «{profile}»: «{field}» = {value} is outside its range {range}; nothing is calculated with "
        "this profile.",
        "Perfil de pista «{profile}»: «{field}» = {value} está fuera de su rango {range}; no se calcula nada con este "
        "perfil.",
    ),
    Message(
        "des.road_profile_radius_order",
        "Haul road profile «{profile}»: «{field}» = {value} m is greater than the radius of its curves ({radius} m); "
        "the minimum radius cannot exceed it; nothing is calculated with this profile.",
        "Perfil de pista «{profile}»: «{field}» = {value} m es mayor que el radio de sus curvas ({radius} m); el "
        "radio mínimo no puede pasar de él; no se calcula nada con este perfil.",
    ),
    Message(
        "des.road_profile_radius_narrow",
        "Haul road profile «{profile}»: «{field}» = {value} m is smaller than the half width of its section "
        "({half_width} m): the inner edge of a curve would fold over itself; raise the minimum radius or narrow the "
        "section; nothing is calculated with this profile.",
        "Perfil de pista «{profile}»: «{field}» = {value} m es menor que la semianchura de su sección "
        "({half_width} m): el borde interior de una curva se plegaría sobre sí mismo; suba el radio mínimo o "
        "estreche la sección; no se calcula nada con este perfil.",
    ),
    # RF-017-04: las cotas de inicio y de fin y el destino por cota.
    Message(
        "des.road_level_range",
        "Layer «{layer}», haul road «{entity}»: «{field}» = {value} m is outside the levels of the terrain "
        "({low} to {high} m) by more than {limit} m; check the level; no level is chosen for you; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = {value} m queda fuera de las cotas del terreno "
        "({low} a {high} m) en más de {limit} m; revise la cota; no se elige ninguna por usted; no se crea nada.",
    ),
    Message(
        "des.road_dest_level_out_of_zone",
        "Layer «{layer}», haul road «{entity}»: «{field}» = {value} m is outside the levels of the terrain inside the "
        "zone «{zone}» ({low} to {high} m), so the destination cannot be reached there; choose a level inside that "
        "range or another zone; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = {value} m queda fuera de las cotas del terreno dentro de la "
        "zona «{zone}» ({low} a {high} m), así que no se puede llegar al destino allí; elija una cota dentro de ese "
        "rango u otra zona; no se crea nada.",
    ),
    # T19 (preparar la pista; RF-017-02, RF-017-03, RF-017-04): lo que la preparación rechaza de la malla de la ruta, de la zona del destino por cota, del destino en una
    # entidad y del origen en el eje de otra pista.
    Message(
        "des.road_layer_kind",
        "Layer «{layer}», haul road «{entity}»: «{field}»: this layer holds {value} and the mode of the haul road needs {expected}; "
        "choose another layer or another mode; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}»: esta capa es de {value} y el modo de la pista necesita {expected}; elija "
        "otra capa u otro modo; no se crea nada.",
    ),
    Message(
        "des.road_layer_field",
        "Layer «{layer}», haul road «{entity}»: «{field}»: the layer has no text field «{value}» for the name of its features; the "
        "text fields are: {fields}; choose one of them; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}»: la capa no tiene ningún campo de texto «{value}» para el nombre de sus "
        "geometrías; los campos de texto son: {fields}; elija uno de ellos; no se crea nada.",
    ),
    Message(
        "des.road_mesh_not_multiple",
        "Layer «{layer}», haul road «{entity}»: «{field}» = {value} m is not a whole multiple of the project step ({step} m); the "
        "route is searched in whole blocks of cells; choose a multiple of {step} m; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = {value} m no es un múltiplo entero del paso del proyecto ({step} m); la "
        "ruta se busca en bloques enteros de celdas; elija un múltiplo de {step} m; no se crea nada.",
    ),
    Message(
        "des.road_dest_zone_empty",
        "Layer «{layer}», haul road «{entity}»: «{field}» = «{value}»: the zone of the destination level contains no node of the "
        "route mesh that can be stepped on (outside the grid, without data or in a forbidden zone); choose another zone; nothing "
        "is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = «{value}»: la zona de la cota de destino no contiene ningún nodo de la "
        "malla de la ruta que se pueda pisar (fuera de la rejilla, sin dato o en una zona prohibida); elija otra zona; no se "
        "crea nada.",
    ),
    Message(
        "des.road_destination_not_in_entity",
        "Layer «{layer}», haul road «{entity}»: «{field}» = {value}: no point of the layer falls inside the footprint of {target}; "
        "put one point of the layer on it; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = {value}: ningún punto de la capa cae en la huella de {target}; ponga un "
        "punto de la capa sobre ella; no se crea nada.",
    ),
    Message(
        "des.road_destination_ambiguous",
        "Layer «{layer}», haul road «{entity}»: «{field}» = {value}: {points} points of the layer fall inside the footprint of "
        "{target}; leave only the one that is the destination; nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = {value}: {points} puntos de la capa caen en la huella de {target}; deje "
        "solo el que es el destino; no se crea nada.",
    ),
    Message(
        "des.road_origin_abscissa",
        "Layer «{layer}», haul road «{entity}»: «{field}» = {value}: the axis of {target} is {length} m long and has no station "
        "at that abscissa; choose one between the start of that axis and its end ({length} m); nothing is created.",
        "Capa «{layer}», pista «{entity}»: «{field}» = {value}: el eje de {target} mide {length} m y no tiene estación en esa "
        "abscisa; elija una entre el principio de ese eje y su final ({length} m); no se crea nada.",
    ),
    # RF-017-04 (con RF-017-24): la accesibilidad sin punto de entrada o con uno sin dato.
    Message(
        "des.access_no_entry",
        "Layer «{layer}», accessibility «{entity}»: the layer of entry points has no point; give at least one; nothing "
        "is created.",
        "Capa «{layer}», accesibilidad «{entity}»: la capa de puntos de entrada no tiene ningún punto; dé al menos "
        "uno; no se crea nada.",
    ),
    Message(
        "des.access_entry_no_data",
        "Layer «{layer}», accessibility «{entity}»: the entry point «{value}» has no data in the surface «{surface}» "
        "(x = {x} m, y = {y} m); move it or choose another surface; nothing is created.",
        "Capa «{layer}», accesibilidad «{entity}»: el punto de entrada «{value}» no tiene dato en la superficie "
        "«{surface}» (x = {x} m, y = {y} m); muévalo o elija otra superficie; no se crea nada.",
    ),
    # T17: lo que prepara la accesibilidad rechaza además de lo anterior (la capa de entradas y las rejillas de bermas), y lo que avisa y dice al calcular.
    Message(
        "des.access_layer_not_points",
        "Layer «{layer}», accessibility «{entity}»: «{field}» = {value}, not points: the entry points of an accessibility "
        "come from a point layer of the project; choose another layer; nothing is created.",
        "Capa «{layer}», accesibilidad «{entity}»: «{field}» = {value}, no puntos: los puntos de entrada de una "
        "accesibilidad salen de una capa de puntos del proyecto; elija otra capa; no se crea nada.",
    ),
    Message(
        "des.access_layer_field",
        "Layer «{layer}», accessibility «{entity}»: it has no text field «{value}» to name the entry points («{field}»); "
        "the fields of the layer are: {fields}; choose another one in the dialog; nothing is created.",
        "Capa «{layer}», accesibilidad «{entity}»: no tiene ningún campo de texto «{value}» para nombrar los puntos de "
        "entrada («{field}»); sus campos son: {fields}; elija otro en el diálogo; no se crea nada.",
    ),
    Message(
        "des.access_berm_unknown",
        "Accessibility «{entity}»: «{field}» = «{value}» is not a berm elevation grid of {version}; choose one of them "
        "or leave the field empty to use all those that are up to date; nothing is created.",
        "Accesibilidad «{entity}»: «{field}» = «{value}» no es una rejilla de cotas de berma de {version}; elija una de "
        "ellas o deje el campo vacío para usar todas las que estén al día; no se crea nada.",
    ),
    Message(
        "des.access_entry_not_walkable",
        "Layer «{layer}», accessibility «{entity}»: the entry point «{value}» (x = {x} m, y = {y} m) is not on walkable "
        "ground (a local gradient above the maximum walkable one, an untouchable zone or a passage narrower than the "
        "minimum width), so it reaches nothing; the calculation goes on with the other entry points.",
        "Capa «{layer}», accesibilidad «{entity}»: el punto de entrada «{value}» (x = {x} m, y = {y} m) no cae en "
        "terreno transitable (una pendiente local mayor que la máxima transitable, una zona intocable o un paso más "
        "estrecho que el ancho mínimo): no alcanza nada; el cálculo sigue con los demás puntos de entrada.",
        "warning",
    ),
    Message(
        "des.access_nothing_reached",
        "Accessibility «{entity}»: no cell is reached from the entry points, so there are no levels or area to give; "
        "check the entry points, the maximum walkable gradient and the minimum width.",
        "Accesibilidad «{entity}»: desde los puntos de entrada no se alcanza ninguna celda, así que no hay cotas ni "
        "área que dar; revise los puntos de entrada, la pendiente máxima transitable y el ancho mínimo.",
        "warning",
    ),
    Message(
        "des.access_final_none",
        "Accessibility «{entity}»: no cell of the final surface of the quarry is reached with the same parameters, so "
        "there is no lowest reachable level on it.",
        "Accesibilidad «{entity}»: sobre la superficie final de la cantera no se alcanza ninguna celda con los mismos "
        "parámetros, así que no hay cota mínima alcanzable sobre ella.",
        "warning",
    ),
    Message(
        "des.access_summary",
        "Accessibility «{entity}» ({code}): {berms_reached} of {berms} berm stretches, {platforms_reached} of "
        "{platforms} platforms and {zones_reached} of {zones} zones that require access are communicated.",
        "Accesibilidad «{entity}» ({code}): quedan comunicados {berms_reached} de {berms} tramos de berma, "
        "{platforms_reached} de {platforms} plataformas y {zones_reached} de {zones} zonas «requiere acceso».",
        "note",
    ),
    Message(
        "des.access_levels",
        "Reachable levels from {z_min} m to {z_max} m over {area} m² (accessibility «{entity}»).",
        "Cotas alcanzables de {z_min} m a {z_max} m sobre {area} m² (accesibilidad «{entity}»).",
        "note",
    ),
    Message(
        "des.access_final",
        "On the final surface «{final}» of the quarry the lowest reachable level is {z_final} m.",
        "Sobre la superficie final «{final}» de la cantera la cota mínima alcanzable es {z_final} m.",
        "note",
    ),
    Message(
        "des.access_berm_missing",
        "Berm stretch {stretch} of «{source}» (level {level} m, {area} m², at x = {x} m, y = {y} m) is not communicated: "
        "no reachable cell touches it.",
        "El tramo de berma {stretch} de «{source}» (cota {level} m, {area} m², en x = {x} m, y = {y} m) no queda "
        "comunicado: ninguna celda alcanzable lo toca.",
        "warning",
    ),
    Message(
        "des.access_platform_missing",
        "Platform {code} is not communicated: no reachable cell falls in its footprint.",
        "La plataforma {code} no queda comunicada: ninguna celda alcanzable cae en su huella.",
        "warning",
    ),
    Message(
        "des.access_zone_missing",
        "Zone «{code}» that requires access is not communicated: the nearest reachable ground is {distance} m away "
        "(level difference {difference} m), next to x = {x} m, y = {y} m.",
        "La zona «{code}» que requiere acceso no queda comunicada: lo alcanzable más próximo está a {distance} m "
        "(diferencia de cota {difference} m), junto a x = {x} m, y = {y} m.",
        "warning",
    ),
    Message(
        "des.access_zone_missing_unplaced",
        "Zone «{code}» that requires access is not communicated, and its distance to the reachable ground cannot be "
        "measured (nothing is reachable or the zone has no cells).",
        "La zona «{code}» que requiere acceso no queda comunicada y no se puede medir su distancia a lo alcanzable "
        "(no hay nada alcanzable o la zona no tiene celdas).",
        "warning",
    ),
    Message(
        "des.access_more",
        "… and {more} more that are not communicated (the whole list is in the summary)",
        "… y {more} más sin comunicar (la lista entera está en el resumen)",
        "note",
    ),
    Message(
        "des.access_obsolete_dependents",
        "Calculating the accessibility «{entity}» again will make {operations} operations that depended on it stale: "
        "{items}.",
        "Al calcular de nuevo la accesibilidad «{entity}», quedarán obsoletas {operations} operaciones que dependían "
        "de ella: {items}.",
        "note",
        count="operations",
        one_msgid="Calculating the accessibility «{entity}» again will make {operations} operation that depended on "
        "it stale: {items}.",
        one_es="Al calcular de nuevo la accesibilidad «{entity}», quedará obsoleta {operations} operación que dependía "
        "de ella: {items}.",
    ),
    # RF-017-05: la partida es la superficie final restaurada (a) y un relleno que la pista no tiene en cuenta (b); se puede crear.
    Message(
        "des.road_start_is_final",
        "Haul road «{entity}»: it starts from the restored final surface «{surface}» and the bottom of the quarry is "
        "not reached on it: the lowest level that can be reached is {z_final} m (on the working surface, {z_pit} m); it "
        "can still be created.",
        "Pista «{entity}»: parte de la superficie final restaurada «{surface}» y sobre ella no se llega al fondo: la "
        "cota mínima alcanzable es {z_final} m (sobre la superficie de explotación, {z_pit} m); se puede crear "
        "igualmente.",
        "warning",
    ),
    Message(
        "des.road_other_design_differs",
        "Haul road «{entity}»: its start surface differs by more than the minimum thickness from that of «{other}», a "
        "design that does not start from it, over {area} m² (largest difference {difference} m, at x = {x} m, "
        "y = {y} m): a fill that the haul road does not take into account; it can still be created.",
        "Pista «{entity}»: su superficie de partida difiere en más del espesor mínimo de la de «{other}», un diseño "
        "que no parte de ella, en {area} m² (diferencia máxima {difference} m, en x = {x} m, y = {y} m): un relleno "
        "que la pista no tiene en cuenta; se puede crear igualmente.",
        "warning",
    ),
    # RF-017-06: la afección de las zonas «preferible no afectar».
    Message(
        "des.road_avoid_affected",
        "Haul road «{entity}»: it affects {area} m² of «preferably do not affect» zones: {volume} m³ moved, {weighted} "
        "m³ weighted; it can still be created.",
        "Pista «{entity}»: afecta a {area} m² de zonas «preferible no afectar»: {volume} m³ movidos, {weighted} m³ "
        "ponderados; se puede crear igualmente.",
        "warning",
    ),
    # RF-017-12: sin ruta, por sus tres causas (la red 2D no llega al origen, el pasillo no tiene ruta 3D y la búsqueda agota su
    # presupuesto de estados), y el tramo limitante con su restricción y su lugar (la nota que va detrás del error).
    Message(
        "des.road_no_route_network",
        "Layer «{layer}», haul road «{entity}»: there is no route: the 2D network does not join the origin with the "
        "destination; from the origin the route reaches as far as level {z_origin} m and from the destination as far "
        "as level {z_destination} m, and a minimum gradient of {gradient} % would be needed; no limit is relaxed; "
        "nothing is created.",
        "Capa «{layer}», pista «{entity}»: no hay ruta: la red 2D no une el origen con el destino; desde el origen la "
        "ruta llega hasta la cota {z_origin} m y desde el destino hasta la cota {z_destination} m, y haría falta una "
        "pendiente mínima del {gradient} %; no se relaja ningún límite; no se crea nada.",
    ),
    Message(
        "des.road_no_route_corridor",
        "Layer «{layer}», haul road «{entity}»: there is no route: the 2D network joins the origin with the "
        "destination, but the 3D search finds no route inside the corridor; from the origin the route reaches as far "
        "as level {z_origin} m and from the destination as far as level {z_destination} m, and a minimum gradient of "
        "{gradient} % would be needed; no limit is relaxed; nothing is created.",
        "Capa «{layer}», pista «{entity}»: no hay ruta: la red 2D une el origen con el destino, pero la búsqueda 3D "
        "no encuentra ninguna ruta dentro del pasillo; desde el origen la ruta llega hasta la cota {z_origin} m y "
        "desde el destino hasta la cota {z_destination} m, y haría falta una pendiente mínima del {gradient} %; no se "
        "relaja ningún límite; no se crea nada.",
    ),
    Message(
        "des.road_budget",
        "Layer «{layer}», haul road «{entity}»: the 3D search used up its budget of {budget} expanded states "
        "({seen} states explored) without reaching the destination: that does not mean there is no route; reduce the "
        "slack of the corridor ({margin} m) or raise the budget and calculate again; no limit is relaxed; nothing is "
        "created.",
        "Capa «{layer}», pista «{entity}»: la búsqueda 3D agotó su presupuesto de {budget} estados expandidos "
        "({seen} estados explorados) sin llegar al destino: no significa que no haya ruta; reduzca la holgura del "
        "pasillo ({margin} m) o suba el presupuesto y calcule de nuevo; no se relaja ningún límite; no se crea nada.",
    ),
    # RF-017-12 (B-2): la cota de inicio o de fin que no cabe en la altura máxima del terreno de su nodo no deja estado donde arrancar o acabar: la causa
    # es la altura máxima (con el margen de los niveles de su nodo), no la pendiente ni la holgura; va con la nota de la altura máxima y su lugar.
    Message(
        "des.road_level_beyond_height",
        "Layer «{layer}», haul road «{entity}»: there is no route: the level asked in «{field}» ({value} m) is {distance} "
        "m from the terrain of its node of the route mesh ({terrain} m) and at that node the route can only lie "
        "between {low} m and {high} m, because the maximum height of cut and fill is {height} m with levels of {step} "
        "m; no route can start or end at that level: use a level inside that margin or raise the maximum height; no "
        "limit is relaxed; nothing is created.",
        "Capa «{layer}», pista «{entity}»: no hay ruta: la cota pedida en «{field}» ({value} m) queda a {distance} m "
        "del terreno de su nodo de la malla de la ruta ({terrain} m) y en ese nodo la ruta solo puede quedar entre "
        "{low} m y {high} m, porque la altura máxima de desmonte y terraplén es de {height} m con niveles de {step} m; "
        "ninguna ruta puede partir ni acabar a esa cota: ponga una cota dentro de ese margen o suba la altura máxima; "
        "no se relaja ningún límite; no se crea nada.",
    ),
    # RF-017-04 (B-3): el origen y el destino en el mismo nodo de la malla de la ruta: no habría ningún tramo (la ruta de un solo nodo no tiene eje).
    Message(
        "des.road_same_node",
        "Layer «{layer}», haul road «{entity}»: the origin and the destination («{field}»: {value}) fall in the same "
        "node of the route mesh ({mesh} m, centre at x = {x} m, y = {y} m): the route would have no stretch; separate "
        "the origin from the destination or reduce the route mesh; nothing is created.",
        "Capa «{layer}», pista «{entity}»: el origen y el destino («{field}»: {value}) caen en el mismo nodo de la "
        "malla de la ruta ({mesh} m, centro en x = {x} m, y = {y} m): la ruta no tendría ningún tramo; separe el "
        "origen del destino o reduzca la malla de la ruta; no se crea nada.",
    ),
    # RF-017-04 (B-5): un paso de cota que da demasiados niveles a cada lado con la altura máxima (la búsqueda tarda minutos y ocupa cientos de MiB).
    Message(
        "des.road_level_step_small",
        "Layer «{layer}», haul road «{entity}»: the level step in «{field}» ({value} m) is too small for the maximum "
        "height of cut and fill ({height} m): it would give {levels} levels on each side and the route search allows "
        "at most {limit}; use a level step of {minimum} m or more, or lower the maximum height; nothing is created.",
        "Capa «{layer}», pista «{entity}»: el paso de cota de «{field}» ({value} m) es demasiado pequeño para la "
        "altura máxima de desmonte y terraplén ({height} m): saldrían {levels} niveles a cada lado y la búsqueda de la "
        "ruta admite como mucho {limit}; use un paso de cota de {minimum} m o más, o baje la altura máxima; no se "
        "crea nada.",
    ),
    # RNF-017-07 (B-5): un presupuesto de estados de más del doble del de por defecto puede ocupar mucha memoria (≈ 140 bytes por estado visto).
    Message(
        "des.road_budget_memory",
        "Haul road «{entity}»: the budget of the 3D search ({budget} states) is more than twice the default ({default}) "
        "and the search can take about {memory} GiB of memory (about {bytes} bytes per state seen); if the computer "
        "does not have so much, lower the budget; it can still be created.",
        "Pista «{entity}»: el presupuesto de la búsqueda 3D ({budget} estados) es más del doble del de por defecto "
        "({default}) y la búsqueda puede ocupar unos {memory} GiB de memoria (unos {bytes} bytes por estado visto); si "
        "el equipo no los tiene, baje el presupuesto; se puede crear igualmente.",
        "warning",
    ),
    Message(
        "des.road_limit_slope",
        "The limiting stretch is at x = {x} m, y = {y} m and its restriction is the maximum design gradient "
        "({gradient} %).",
        "El tramo limitante está en x = {x} m, y = {y} m y su restricción es la pendiente máxima de diseño "
        "({gradient} %).",
        "note",
    ),
    Message(
        "des.road_limit_mask",
        "The limiting stretch is at x = {x} m, y = {y} m and its restriction is a zone that the masks forbid to "
        "cross.",
        "El tramo limitante está en x = {x} m, y = {y} m y su restricción es una zona que las máscaras prohíben "
        "pisar.",
        "note",
    ),
    Message(
        "des.road_limit_height",
        "The limiting stretch is at x = {x} m, y = {y} m and its restriction is the maximum height of cut and fill "
        "({height} m).",
        "El tramo limitante está en x = {x} m, y = {y} m y su restricción es la altura máxima de desmonte y "
        "terraplén ({height} m).",
        "note",
    ),
    Message(
        "des.road_limit_grid_edge",
        "The limiting stretch is at x = {x} m, y = {y} m and its restriction is the edge of the project grid.",
        "El tramo limitante está en x = {x} m, y = {y} m y su restricción es el borde de la rejilla del proyecto.",
        "note",
    ),
    Message(
        "des.road_limit_no_data",
        "The limiting stretch is at x = {x} m, y = {y} m and its restriction is cells without data in the start "
        "surface.",
        "El tramo limitante está en x = {x} m, y = {y} m y su restricción son celdas sin dato en la superficie de "
        "partida.",
        "note",
    ),
    # RF-017-14: el radio que baja al mayor que cabe (aviso) y el rechazo si el que cabe es menor que el radio mínimo.
    Message(
        "des.road_radius_reduced",
        "Haul road «{entity}»: at vertex {vertex} the radius is reduced from {radius} m to {fitted} m because the "
        "tangents do not fit in the stretches it joins (x = {x} m, y = {y} m); it can still be created.",
        "Pista «{entity}»: en el vértice {vertex} el radio baja de {radius} m a {fitted} m porque las tangentes no "
        "caben en los tramos que une (x = {x} m, y = {y} m); se puede crear igualmente.",
        "warning",
    ),
    Message(
        "des.road_radius_below_min",
        "Layer «{layer}», haul road «{entity}»: at vertex {vertex} (x = {x} m, y = {y} m) the stretches it joins are "
        "{length_before} m and {length_after} m long and only a radius of {fitted} m would fit, below the minimum "
        "radius ({minimum} m) of profile «{profile}»; the radius is not lowered for you: move the vertex, simplify "
        "more or less, or use another profile; nothing is created.",
        "Capa «{layer}», pista «{entity}»: en el vértice {vertex} (x = {x} m, y = {y} m) los tramos que une miden "
        "{length_before} m y {length_after} m y solo cabría un radio de {fitted} m, por debajo del radio mínimo "
        "({minimum} m) del perfil «{profile}»; no se baja el radio por usted: mueva el vértice, simplifique más o "
        "menos, o use otro perfil; no se crea nada.",
    ),
    # RF-017-16: el desnivel entre la cota de inicio y la de fin que no cabe en el eje.
    Message(
        "des.road_drop_too_steep",
        "Layer «{layer}», haul road «{entity}»: the drop between the start level and the end level ({drop} m) is more "
        "than the maximum design gradient ({gradient} %) allows over the axis: the axis is {length} m long and {needed} m "
        "are needed; the levels and the gradient are not changed for you; nothing is created.",
        "Capa «{layer}», pista «{entity}»: el desnivel entre la cota de inicio y la de fin ({drop} m) pasa de lo que "
        "permite la pendiente máxima de diseño ({gradient} %) en el eje: el eje mide {length} m y harían falta {needed} "
        "m; no se cambian las cotas ni la pendiente por usted; no se crea nada.",
    ),
    # RF-017-17: la pendiente media por encima de la del perfil: se avisa antes de crear y no se crea sin confirmación expresa y motivo.
    Message(
        "des.road_mean_gradient",
        "Haul road «{entity}»: its mean gradient ({mean} %) is more than the maximum mean gradient of its profile "
        "({limit} %); the steepest stretches are: {stretches}; it is not created without your express confirmation "
        "and a reason, which stay recorded.",
        "Pista «{entity}»: su pendiente media ({mean} %) pasa de la pendiente media máxima de su perfil ({limit} %); "
        "los tramos más empinados son: {stretches}; no se crea sin su confirmación expresa y un motivo, que quedan "
        "registrados.",
        "warning",
    ),
    # RF-017-17, RF-017-28: la pendiente media de una **propuesta del trazado** por encima de la del perfil: solo avisa (no graba ninguna superficie: no pide confirmación ni motivo). Spec 017, T33.
    Message(
        "des.propose_mean_gradient",
        "Proposed route «{entity}»: its mean gradient ({mean} %) is more than the maximum mean gradient of its profile "
        "({limit} %); the steepest stretches are: {stretches}; it is only a warning: the proposal changes no surface and "
        "is created without confirmation.",
        "Trazado propuesto «{entity}»: su pendiente media ({mean} %) pasa de la pendiente media máxima de su perfil "
        "({limit} %); los tramos más empinados son: {stretches}; es solo un aviso: la propuesta no cambia ninguna "
        "superficie y se crea sin confirmación.",
        "warning",
    ),
    # Cada tramo de la lista de arriba (``preview.Named``): su abscisa, su lugar y su pendiente (spec 017, T11).
    Message(
        "des.road_stretch",
        "s = {station} m (x = {x} m, y = {y} m): {gradient} %",
        "abscisa {station} m (x = {x} m, y = {y} m): {gradient} %",
        "note",
    ),
    # RF-017-18: el modo «eje 3D» comprueba la línea y no la corrige; un aviso por tramo con su abscisa y su lugar.
    Message(
        "des.road_axis3d_gradient",
        "Haul road «{entity}»: in the «3D axis» mode the gradient of the stretch at s = {station} m is {gradient} %, more "
        "than the maximum design gradient ({limit} %) (x = {x} m, y = {y} m); the line is not corrected.",
        "Pista «{entity}»: en el modo «eje 3D» la pendiente del tramo en la abscisa {station} m es del {gradient} %, más "
        "que la pendiente máxima de diseño ({limit} %) (x = {x} m, y = {y} m); la línea no se corrige.",
        "warning",
    ),
    Message(
        "des.road_axis3d_radius",
        "Haul road «{entity}»: in the «3D axis» mode the radius of the plan of the line at s = {station} m is "
        "{radius} m, below the minimum radius of its profile ({minimum} m) (x = {x} m, y = {y} m); the line is not "
        "corrected.",
        "Pista «{entity}»: en el modo «eje 3D» el radio de la planta de la línea en la abscisa {station} m es de "
        "{radius} m, por debajo del radio mínimo de su perfil ({minimum} m) (x = {x} m, y = {y} m); la línea no se "
        "corrige.",
        "warning",
    ),
    # RF-017-22: la calzada que no queda en su rasante (el perfil de cotas de la pista), por cada una de sus tres causas; no se crea sin
    # confirmación expresa (una calzada con escalones o huecos no es una pista).
    Message(
        "des.road_carriageway_masks",
        "Haul road «{entity}»: {area} m² of the carriageway do not end up on the level profile of "
        "the haul road, the largest difference being {difference} m, around x = {x} m, y = {y} m, because the masks "
        "do not let the ground be moved there ({blocker}); it is not created without your express confirmation: a "
        "carriageway with steps or gaps is not a haul road.",
        "Pista «{entity}»: {area} m² de la calzada no quedan en su rasante (el perfil de cotas de la pista), con una "
        "diferencia máxima de {difference} m, en torno a x = {x} m, y = {y} m, porque las máscaras no dejan mover el "
        "terreno allí ({blocker}); no se crea sin su confirmación expresa: una calzada con escalones o huecos no es "
        "una pista.",
        "warning",
    ),
    Message(
        "des.road_carriageway_entity",
        "Haul road «{entity}»: {area} m² of the carriageway do not end up on the level profile of "
        "the haul road, the largest difference being {difference} m, around x = {x} m, y = {y} m, because the entity "
        "«{blocker}» does not let the ground be moved there; it is not created without your express confirmation: a "
        "carriageway with steps or gaps is not a haul road.",
        "Pista «{entity}»: {area} m² de la calzada no quedan en su rasante (el perfil de cotas de la pista), con una "
        "diferencia máxima de {difference} m, en torno a x = {x} m, y = {y} m, porque la entidad «{blocker}» no deja "
        "mover el terreno allí; no se crea sin su confirmación expresa: una calzada con escalones o huecos no es una "
        "pista.",
        "warning",
    ),
    Message(
        "des.road_carriageway_height",
        "Haul road «{entity}»: {area} m² of the carriageway do not end up on the level profile of "
        "the haul road, the largest difference being {difference} m, around x = {x} m, y = {y} m, because the cut or "
        "fill at some cell of the carriageway passes the maximum height of cut and fill ({height} m); it is not created without your "
        "express confirmation: a carriageway with steps or gaps is not a haul road.",
        "Pista «{entity}»: {area} m² de la calzada no quedan en su rasante (el perfil de cotas de la pista), con una "
        "diferencia máxima de {difference} m, en torno a x = {x} m, y = {y} m, porque el desmonte o el terraplén de "
        "alguna celda de la calzada pasa de la altura máxima de desmonte y terraplén ({height} m); no se crea sin su confirmación expresa: "
        "una calzada con escalones o huecos no es una pista.",
        "warning",
    ),
    # RF-017-21 (con RF-015-13): la pared del borde de la pista, más empinada que su ángulo de desmonte o de terraplén más la tolerancia de cara. Los demás
    # avisos del borde (el salto creado, lo que llega al borde de la rejilla, el orden con la cantera) usan los de la 013 a la 015.
    Message(
        "des.road_edge_steep",
        "Haul road «{entity}»: {cells} cells of its edge are steeper than its cut angle ({cut_angle}°) or its fill angle ({fill_angle}°) plus the face "
        "tolerance ({tolerance}°); the worst is {max}°, at x = {x} m, y = {y} m: {at_reach} at the reach limit ({reach} m), {at_masks} next to what the masks "
        "do not let move and {other} because of the haul road itself. Widen the reach or check the slope; a wall like that is only admitted at those limits.",
        "Pista «{entity}»: {cells} celdas de su borde quedan más empinadas que su ángulo de desmonte ({cut_angle}°) o de terraplén ({fill_angle}°) más la "
        "tolerancia de cara ({tolerance}°); la peor, {max}°, en x = {x} m, y = {y} m: {at_reach} en el límite del alcance ({reach} m), {at_masks} junto a lo "
        "que las máscaras no dejan mover y {other} por la propia pista. Amplíe el alcance o revise la ladera; una pared así solo se admite en esos límites.",
        "warning",
        count="cells",
        one_msgid="Haul road «{entity}»: {cells} cell of its edge is steeper than its cut angle ({cut_angle}°) or its fill angle ({fill_angle}°) plus the face "
        "tolerance ({tolerance}°); it is {max}°, at x = {x} m, y = {y} m: {at_reach} at the reach limit ({reach} m), {at_masks} next to what the masks "
        "do not let move and {other} because of the haul road itself. Widen the reach or check the slope; a wall like that is only admitted at those limits.",
        one_es="Pista «{entity}»: {cells} celda de su borde queda más empinada que su ángulo de desmonte ({cut_angle}°) o de terraplén ({fill_angle}°) más la "
        "tolerancia de cara ({tolerance}°); es de {max}°, en x = {x} m, y = {y} m: {at_reach} en el límite del alcance ({reach} m), {at_masks} junto a lo "
        "que las máscaras no dejan mover y {other} por la propia pista. Amplíe el alcance o revise la ladera; una pared así solo se admite en esos límites.",
    ),
    # RF-015-13 (último inciso: lo que la rejilla recorta de la huella de toda entidad): la sección de la pista que sale de la rejilla del proyecto.
    Message(
        "des.road_footprint_clipped",
        "Haul road «{entity}»: the project grid cuts its footprint: {area} m² of its section ({cells} cells) fall outside the grid, the first at x = {x} m, "
        "y = {y} m; only the part inside is calculated; enlarge the working window of the project or move the haul road; it can still be created.",
        "Pista «{entity}»: la rejilla del proyecto recorta su huella: {area} m² de su sección ({cells} celdas) quedan fuera de la rejilla, la primera en "
        "x = {x} m, y = {y} m; solo se calcula la parte de dentro; amplíe la ventana de trabajo del proyecto o mueva la pista; se puede crear igualmente.",
        "warning",
        count="cells",
        one_msgid="Haul road «{entity}»: the project grid cuts its footprint: {area} m² of its section ({cells} cell) fall outside the grid, at x = {x} m, "
        "y = {y} m; only the part inside is calculated; enlarge the working window of the project or move the haul road; it can still be created.",
        one_es="Pista «{entity}»: la rejilla del proyecto recorta su huella: {area} m² de su sección ({cells} celda) quedan fuera de la rejilla, en "
        "x = {x} m, y = {y} m; solo se calcula la parte de dentro; amplíe la ventana de trabajo del proyecto o mueva la pista; se puede crear igualmente.",
    ),
    # H-10: la ruta cambia con la holgura del pasillo (en un barranco, un 10 % de coste entre 2 m y 60 m): el resumen la anota.
    Message(
        "des.road_route_margin",
        "Haul road «{entity}»: the route was searched on a mesh of {mesh} m with a corridor slack of {margin} m (the route changes with the slack: a narrower "
        "corridor is faster but can give a worse route); {expanded} states were expanded out of a budget of {budget}.",
        "Pista «{entity}»: la ruta se buscó en una malla de {mesh} m con una holgura del pasillo de {margin} m (la ruta cambia con la holgura: un pasillo más "
        "estrecho es más rápido, pero puede dar una ruta peor); se expandieron {expanded} estados de un presupuesto de {budget}.",
        "note",
    ),
    # RF-017-17 y RF-017-22: la pista no se crea sin la confirmación expresa de la pendiente media por encima de pm (y su motivo) ni de la calzada que no
    # queda en su rasante; el rechazo sale antes de escribir nada y sin cerrar el cálculo (se confirma y se vuelve a crear).
    Message(
        "des.road_mean_unconfirmed",
        "Haul road «{entity}» is not created: its mean gradient ({mean} %) is more than the maximum mean gradient of its profile ({limit} %) and it is not "
        "created without your express confirmation and a reason that stays recorded; confirm it with its reason, or change the route, the levels or the "
        "profile; nothing is created.",
        "La pista «{entity}» no se crea: su pendiente media ({mean} %) pasa de la pendiente media máxima de su perfil ({limit} %) y no se crea sin su "
        "confirmación expresa y un motivo, que queda registrado; confírmela con su motivo, o cambie la ruta, las cotas o el perfil; no se crea nada.",
    ),
    Message(
        "des.road_mean_reason",
        "Haul road «{entity}»: its mean gradient ({mean} %) is more than the maximum mean gradient of its profile ({limit} %) and confirming it needs a "
        "reason that stays recorded, and none was given; nothing is created.",
        "Pista «{entity}»: su pendiente media ({mean} %) pasa de la pendiente media máxima de su perfil ({limit} %) y confirmarla pide un motivo, que queda "
        "registrado, y no se ha dado ninguno; no se crea nada.",
    ),
    Message(
        "des.road_carriageway_unconfirmed",
        "Haul road «{entity}» is not created: {area} m² of its carriageway do not end up on the level profile of the haul road, the largest difference "
        "being {difference} m, and it is not created without your express confirmation: a carriageway with steps or gaps is not a haul road; confirm it, "
        "or change the masks, the restrictions of other entities, the route or the profile; nothing is created.",
        "La pista «{entity}» no se crea: {area} m² de su calzada no quedan en su rasante (el perfil de cotas de la pista), con una diferencia máxima de "
        "{difference} m, y no se crea sin su confirmación expresa: una calzada con escalones o huecos no es una pista; confírmela, o cambie las máscaras, "
        "las restricciones de otras entidades, la ruta o el perfil; no se crea nada.",
    ),
    # Lo que impide mover la calzada cuando ninguna zona de las máscaras lo explica (``preview.Named`` en el valor ``blocker`` de los avisos de arriba).
    Message(
        "des.road_blocker_masks",
        "a limit of the masks of the version or the band of one",
        "un límite de las máscaras de la versión o la banda de uno",
        "note",
    ),
    # T22b (hallazgo C-4 de la 016, con la pista): traer las entidades de otra versión con la pista, cuyo origen (un punto del eje de otra pista) y cuyo destino (una entidad) son
    # una referencia más a otra entidad: si esa no se trae, quedan sin valor y la pista no se puede calcular hasta que se elija otro. Como ``des.body_bring_surface_lost``.
    Message(
        "des.road_bring_origin_lost",
        "«{name}»: its origin is a point of the axis of «{target}», which is not brought from {source} to {version}; the haul road "
        "is left without an origin and cannot be calculated until you choose one.",
        "«{name}»: su origen es un punto del eje de «{target}», que no se trae de {source} a {version}; la pista queda sin origen y no "
        "se puede calcular hasta que elija uno.",
        "warning",
    ),
    Message(
        "des.road_bring_destination_lost",
        "«{name}»: its destination is the entity «{target}», which is not brought from {source} to {version}; the haul road is left "
        "without a destination and cannot be calculated until you choose one.",
        "«{name}»: su destino es la entidad «{target}», que no se trae de {source} a {version}; la pista queda sin destino y no se "
        "puede calcular hasta que elija uno.",
        "warning",
    ),
    # T24 (RF-015-17, RF-017-03): dar por buena una pista sin la entidad que se descartó. Si su origen está en el eje de esa pista o su destino es esa entidad, toma de ella su lugar y su cota:
    # sin ella no se puede repetir. Como ``des.entity_release_start`` y ``des.entity_release_support_param``, que son de la 015.
    Message(
        "des.road_release_geometry",
        "«{entity}» takes its position and its level from «{target}», which was discarded ({field} = {value}): without it the haul road cannot be repeated, so it cannot be given as good; "
        "remake it with another origin or destination (change that value) or discard it; nothing is done.",
        "«{entity}» toma su lugar y su cota de «{target}», que se descartó ({field} = {value}): sin ella no se puede repetir la pista, así que no se puede dar por buena; rehágala con otro "
        "origen o destino (cambie ese valor) o descártela; no se hace nada.",
    ),
    # T24b (RF-017-03, D-13): al recalcular, la cota de inicio o de fin que salió de la superficie de partida, del eje de otra pista o de la entidad de destino se vuelve a tomar de su origen: si cambió, el
    # resumen dice de cuánto a cuánto y de dónde. Una cota que dio la persona nunca se cambia. ``{source}`` es solo el nombre de lo que cambió (vale en los dos idiomas).
    Message(
        "des.road_start_level_followed",
        "Haul road «{entity}»: its start level changes from {old} m to {new} m because it is taken again from {source}, which has changed (a level that you gave yourself is never changed).",
        "Pista «{entity}»: su cota de inicio pasa de {old} m a {new} m porque se vuelve a tomar de {source}, que ha cambiado (una cota que usted dio nunca se cambia).",
        "note",
    ),
    Message(
        "des.road_end_level_followed",
        "Haul road «{entity}»: its end level changes from {old} m to {new} m because it is taken again from {source}, which has changed (a level that you gave yourself is never changed).",
        "Pista «{entity}»: su cota de fin pasa de {old} m a {new} m porque se vuelve a tomar de {source}, que ha cambiado (una cota que usted dio nunca se cambia).",
        "note",
    ),
    # T44 (D-2): el campo de los nombres de la capa no viaja con una pista traída (no es un parámetro de la entidad): «Calcular…» usa el campo por defecto y lo avisa con los puntos que halló, para que
    # se compruebe que son los de la pista original.
    Message(
        "des.road_names_default",
        "Haul road «{entity}» comes from another version and the field of the names of the layer «{layer}» does not travel with it: it is calculated with the default field «{field}» (the layer has "
        "{fields} text fields). It found «{first}» at ({first_x}, {first_y}) and «{second}» at ({second_x}, {second_y}); if the road was made with another field of names, check that they are the same points.",
        "La pista «{entity}» viene de otra versión y el campo de los nombres de la capa «{layer}» no viaja con ella: se calcula con el campo por defecto «{field}» (la capa tiene {fields} campos de "
        "texto). Halló «{first}» en ({first_x}, {first_y}) y «{second}» en ({second_x}, {second_y}); si la pista se hizo con otro campo de nombres, compruebe que son los mismos puntos.",
        "warning",
    ),
    Message(
        "des.road_names_default_one",
        "Haul road «{entity}» comes from another version and the field of the names of the layer «{layer}» does not travel with it: it is calculated with the default field «{field}» (the layer has "
        "{fields} text fields). It found «{first}» at ({first_x}, {first_y}); if the road was made with another field of names, check that it is the same point.",
        "La pista «{entity}» viene de otra versión y el campo de los nombres de la capa «{layer}» no viaja con ella: se calcula con el campo por defecto «{field}» (la capa tiene {fields} campos de "
        "texto). Halló «{first}» en ({first_x}, {first_y}); si la pista se hizo con otro campo de nombres, compruebe que es el mismo punto.",
        "warning",
    ),
    # El motivo declarado de cada tipo (``EntityType.reason``, obligatorio en la clase): la pista y la accesibilidad no declaran restricción
    # alguna (D-15), así que no se usa; existe, como el de la detección de acopios.
    Message(
        "des.road_declared_reason",
        "declared by haul road {name}",
        "declarada por la pista {name}",
        "note",
    ),
    Message(
        "des.access_declared_reason",
        "declared by accessibility {name}",
        "declarada por la accesibilidad {name}",
        "note",
    ),
    # «Apoyo retirado» de cada tipo (``EntityType.removed``; RF-015-17): lo que se apoyaba en una pista o en una accesibilidad descartada.
    Message(
        "des.road_support_removed",
        "the haul road «{name}» was discarded",
        "se descartó la pista «{name}»",
        "note",
    ),
    # La corta (spec 018, T02): como la pista, no declara restricción alguna (D-9); su motivo existe y no se usa.
    Message(
        "des.pit_declared_reason",
        "declared by pit {name}",
        "declarada por la corta {name}",
        "note",
    ),
    Message(
        "des.pit_support_removed",
        "the pit «{name}» was discarded",
        "se descartó la corta «{name}»",
        "note",
    ),
    # La corta por bancos (spec 018, T03; RF-018-04, 06, 07, 14, 15, 19, 20, 23, 24): los rechazos y los avisos con lo que dicen. ------
    Message(
        "des.pit_rose_value_missing",
        "Slope rose «{profile}»: «{field}» has no value; a rose has no default values, give it one.",
        "Roseta de taludes «{profile}»: «{field}» no tiene valor; una roseta no tiene valores por defecto, póngale uno.",
    ),
    Message(
        "des.pit_rose_value_range",
        "Slope rose «{profile}»: «{field}» = {value} is outside its range {range}; nothing is calculated with this rose.",
        "Roseta de taludes «{profile}»: «{field}» = {value} está fuera de su rango {range}; no se calcula nada con esta roseta.",
    ),
    Message(
        "des.pit_ramp_value_missing",
        "Ramp «{profile}»: «{field}» has no value; a ramp definition has no default values, give it one.",
        "Rampa «{profile}»: «{field}» no tiene valor; una definición de rampa no tiene valores por defecto, póngale uno.",
    ),
    Message(
        "des.pit_ramp_value_range",
        "Ramp «{profile}»: «{field}» = {value} is outside its range {range}; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = {value} está fuera de su rango {range}; no se calcula nada con esta rampa.",
    ),
    # La rampa por guía (spec 032, T02; RF-032-01, RF-032-03; UI-09): un valor de lista sin su forma y las cotas al revés. -----------------
    Message(
        "des.pit_ramp_value_form",
        "Ramp «{profile}»: «{field}» = {value} is not valid: {reason}; it is written {form}; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = {value} no vale: {reason}; se escribe {form}; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_levels_order",
        "Ramp «{profile}»: in «{field}» the top level {value} m is not above the start level {start} m; the ramp goes up from the start "
        "to the top: raise the top or lower the start; nothing is calculated with this ramp.",
        "Rampa «{profile}»: en «{field}» la cota tope {value} m no está por encima de la de arranque {start} m; la rampa sube de la de "
        "arranque a la tope: suba la tope o baje la de arranque; no se calcula nada con esta rampa.",
    ),
    # La guía de la rampa (spec 032, T03; RF-032-03, §7 y §8; plan 032 A1; UI-09): la capa, la línea, su forma, la corta y las cotas. --------
    Message(
        "des.pit_guide_crs",
        "Ramp «{profile}»: «{field}»: the guide layer «{layer}» is in {value}, not in the project CRS {project}; bring it to the "
        "project CRS; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}»: la capa de la guía «{layer}» está en {value}, no en el CRS del proyecto {project}; llévela al "
        "CRS del proyecto; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_not_lines",
        "Ramp «{profile}»: «{field}» = «{value}»: the layer «{layer}» is not a layer of lines and the guide is a line in plan; choose "
        "a layer of lines of the project; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = «{value}»: la capa «{layer}» no es una capa de líneas y la guía es una línea en planta; elija "
        "una capa de líneas del proyecto; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_feature_unknown",
        "Ramp «{profile}»: «{field}» = «{value}»: the layer «{layer}» has no line with that name or that fid; choose the name or the "
        "fid of one of its lines; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = «{value}»: la capa «{layer}» no tiene ninguna línea con ese nombre ni con ese fid; elija el "
        "nombre o el fid de una de sus líneas; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_feature_ambiguous",
        "Ramp «{profile}»: «{field}» = «{value}»: the layer «{layer}» has several lines with that name (fid {fids}); choose the one "
        "you mean by its fid; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = «{value}»: la capa «{layer}» tiene varias líneas con ese nombre (fid {fids}); elija la que "
        "quiere por su fid; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_multipart",
        "Ramp «{profile}»: «{field}» = «{value}»: the guide of the layer «{layer}» has {parts} parts from x = {x} m, y = {y} m and a "
        "ramp follows a single line; split it into one line per ramp; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = «{value}»: la guía de la capa «{layer}» tiene {parts} partes desde x = {x} m, y = {y} m y una "
        "rampa sigue una sola línea; sepárela en una línea por rampa; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_too_short",
        "Ramp «{profile}»: «{field}» = «{value}»: the guide of the layer «{layer}» has {vertices} distinct vertices (more than "
        "{tolerance} m apart) at x = {x} m, y = {y} m and a guide needs at least two; draw it with two or more; nothing is calculated "
        "with this ramp.",
        "Rampa «{profile}»: «{field}» = «{value}»: la guía de la capa «{layer}» tiene {vertices} vértices distintos (a más de "
        "{tolerance} m) en x = {x} m, y = {y} m y una guía necesita al menos dos; dibújela con dos o más; no se calcula nada con esta "
        "rampa.",
        count="vertices",
        one_msgid="Ramp «{profile}»: «{field}» = «{value}»: the guide of the layer «{layer}» has {vertices} distinct vertex (more than "
                  "{tolerance} m apart) at x = {x} m, y = {y} m and a guide needs at least two; draw it with two or more; nothing is "
                  "calculated with this ramp.",
        one_es="Rampa «{profile}»: «{field}» = «{value}»: la guía de la capa «{layer}» tiene {vertices} vértice distinto (a más de "
               "{tolerance} m) en x = {x} m, y = {y} m y una guía necesita al menos dos; dibújela con dos o más; no se calcula nada con "
               "esta rampa.",
    ),
    Message(
        "des.pit_guide_self_intersects",
        "Ramp «{profile}»: «{field}» = «{value}»: the guide of the layer «{layer}» crosses itself at x = {x} m, y = {y} m; draw it "
        "without crossings; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = «{value}»: la guía de la capa «{layer}» se corta a sí misma en x = {x} m, y = {y} m; dibújela "
        "sin cruces; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_outside",
        "Ramp «{profile}»: «{field}» = «{value}»: the guide of the layer «{layer}» leaves {region} at x = {x} m, y = {y} m, between "
        "its vertices {first} and {second}; draw it inside; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = «{value}»: la guía de la capa «{layer}» sale {region} en x = {x} m, y = {y} m, entre sus "
        "vértices {first} y {second}; dibújela por dentro; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_top_above_crest",
        "Ramp «{profile}»: in «{field}» the top level {value} m is above the highest crest of the pit, {crest} m, and the ramp would "
        "not reach the surface through the pit: lower the top to {crest} m or less; nothing is calculated with this ramp.",
        "Rampa «{profile}»: en «{field}» la cota tope {value} m está por encima de la cresta más alta de la corta, {crest} m, y la rampa "
        "no llegaría a la superficie por la corta: baje la tope a {crest} m o menos; no se calcula nada con esta rampa.",
    ),
    # El asiento del eje en la cara (spec 032, T04; RF-032-04, CE-032-02; plan 032 A2; UI-09): el desvío, la cara y la iteración. -----------
    Message(
        "des.pit_guide_deviation",
        "Ramp «{profile}»: «{field}» = {value} m: the ramp does not sit on the face: at station {station} of the guide ({sigma} m from "
        "its start, x = {x} m, y = {y} m) the axis at level {z} m would have to move {needed} m away from the guide; move the guide "
        "or raise the deviation to {needed} m or more; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = {value} m: la rampa no se asienta en la cara: en la estación {station} de la guía (a {sigma} m "
        "de su comienzo, x = {x} m, y = {y} m) el eje a la cota {z} m tendría que apartarse {needed} m de la guía; mueva la guía o "
        "aumente el desvío a {needed} m o más; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_no_contour",
        "Ramp «{profile}»: «{field}» = {value} m: the ramp does not sit on the face: at station {station} of the guide ({sigma} m from "
        "its start, x = {x} m, y = {y} m) the face of the pit does not reach level {z} m within {reach} m of the guide; draw the guide "
        "over the face, near the contour of its level; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = {value} m: la rampa no se asienta en la cara: en la estación {station} de la guía (a {sigma} m "
        "de su comienzo, x = {x} m, y = {y} m) la cara de la corta no llega a la cota {z} m a menos de {reach} m de la guía; dibuje la "
        "guía sobre la cara, cerca de la curva de nivel de su cota; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_seat_diverges",
        "Ramp «{profile}»: «{field}» = {value}: the axis of the ramp, from x = {x} m, y = {y} m, does not settle on the face in "
        "{iterations} rounds (the last one still moved it {moved} m, more than {tolerance} m); simplify the guide where it crosses "
        "the berms or draw it closer to the face; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = {value}: el eje de la rampa, desde x = {x} m, y = {y} m, no se asienta en la cara en "
        "{iterations} vueltas (la última aún lo movió {moved} m, más de {tolerance} m); simplifique la guía donde cruza las bermas o "
        "dibújela más cerca de la cara; no se calcula nada con esta rampa.",
    ),
    # El eje asentado, suavizado donde las curvas de Rmín no caben (spec 032, T35; RF-032-05 con la DIFF-032d; UI-09). ----------------------
    Message(
        "des.pit_guide_smooth_deviation",
        "Ramp «{profile}»: «{field}» = {value} m: the axis sits on the face, but the curves of the minimum radius ({minimum} m, profile "
        "«{road}») only fit if it is smoothed over the corners and short stretches of the contour, and then at station {station} of the "
        "guide ({sigma} m from its start, x = {x} m, y = {y} m) it would move {needed} m away from the guide; move the guide, raise the "
        "deviation to {needed} m or more, or use another profile; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = {value} m: el eje se asienta en la cara, pero las curvas del radio mínimo ({minimum} m, perfil "
        "«{road}») solo caben si se suaviza por las esquinas y los tramos cortos de la curva de nivel, y entonces en la estación {station} "
        "de la guía (a {sigma} m de su comienzo, x = {x} m, y = {y} m) se apartaría {needed} m de la guía; mueva la guía, aumente el "
        "desvío a {needed} m o más, o use otro perfil; no se calcula nada con esta rampa.",
    ),
    # La rasante de la rampa por guía (spec 032, T06; RF-032-06 a 08; plan 032 A4; UI-09): rellanos, longitud, acuerdos y pendiente. ------
    Message(
        "des.pit_guide_landing_place",
        "Ramp «{profile}»: in «{field}» the landing {landing} would start {station} m from the start of the axis (level {z} m, x = {x} m, "
        "y = {y} m), and a landing only fits from {low} m (the start of the axis or the end of the previous landing) to {high} m (where "
        "the gradient line reaches the top level); move it, shorten the previous one or raise the top level; nothing is calculated with "
        "this ramp.",
        "Rampa «{profile}»: en «{field}» el rellano {landing} empezaría a {station} m del comienzo del eje (cota {z} m, x = {x} m, "
        "y = {y} m), y un rellano solo cabe desde {low} m (el comienzo del eje o el final del rellano anterior) hasta {high} m (donde la "
        "rasante alcanza la cota tope); muévalo, acorte el anterior o suba la cota tope; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_axis_short",
        "Ramp «{profile}»: «{field}» = {value} m: the axis of the ramp measures {length} m and its gradient line needs {needed} m to "
        "reach the top level (from {start} m at {gradient} %, with {landings} m of landings and a final landing of {final} m); "
        "lengthen the guide beyond its end (x = {x} m, y = {y} m) or lower the top level; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = {value} m: el eje de la rampa mide {length} m y su rasante necesita {needed} m para llegar a la "
        "cota tope (desde {start} m al {gradient} %, con {landings} m de rellanos y un rellano final de {final} m); alargue la guía más "
        "allá de su final (x = {x} m, y = {y} m) o baje la cota tope; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_vertical_curve",
        "Ramp «{profile}»: «{field}» = {value} m: the vertical curve at {station} m from the start of the axis (level {z} m, x = {x} m, "
        "y = {y} m) needs {needed} m and only {available} m fit between the neighbouring changes of gradient; lower Kv to {kv_max} m "
        "or less or space the landings out; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = {value} m: el acuerdo vertical a {station} m del comienzo del eje (cota {z} m, x = {x} m, "
        "y = {y} m) necesita {needed} m y solo caben {available} m entre los cambios de pendiente vecinos; baje Kv a {kv_max} m o menos "
        "o separe los rellanos; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_gradient",
        "Ramp «{entity}»: the gradient of the stretch at s = {station} m of its axis is {gradient} %, more than the maximum design "
        "gradient ({limit} %) (x = {x} m, y = {y} m); the axis is not corrected.",
        "Rampa «{entity}»: la pendiente del tramo en la abscisa {station} m de su eje es del {gradient} %, más que la pendiente máxima "
        "de diseño ({limit} %) (x = {x} m, y = {y} m); el eje no se corrige.",
        "warning",
    ),
    # La revuelta en rellano de la rampa por guía (spec 032, T07; RF-032-13 y 15; plan 032 A4; UI-09): cuál, por qué, lo necesario y lo
    # disponible y el lugar, con qué hacer. -----------------------------------------------------------------------------------------------
    Message(
        "des.pit_guide_switchback_vertex",
        "Ramp «{profile}»: in «{field}» vertex {vertex} cannot take a switchback: a switchback goes at an inner vertex of the guide line, "
        "by its number in the layer and in the order of the guide ({vertices}); mark another vertex or edit the guide in its layer; "
        "nothing is calculated with this ramp.",
        "Rampa «{profile}»: en «{field}» el vértice {vertex} no admite una revuelta: una revuelta va en un vértice interior de la línea "
        "de la guía, por su número en la capa y en el orden de la guía ({vertices}); marque otro vértice o edite la guía en su capa; "
        "no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_switchback_angle",
        "Ramp «{profile}»: in «{field}» the guide turns {angle}° at vertex {vertex} (x = {x} m, y = {y} m), and a switchback needs a "
        "turn of more than 0° and less than 180° between the two stretches that meet there; move the vertex or remove the switchback; "
        "nothing is calculated with this ramp.",
        "Rampa «{profile}»: en «{field}» la guía gira {angle}° en el vértice {vertex} (x = {x} m, y = {y} m), y una revuelta necesita "
        "un giro de más de 0° y menos de 180° entre los dos tramos que llegan a él; mueva el vértice o quite la revuelta; no se calcula "
        "nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_switchback_radius",
        "Ramp «{profile}»: in «{field}» the switchback at vertex {vertex} (x = {x} m, y = {y} m) has an axis radius of {available} m "
        "(inner radius {inner} m, half the band {half_width} m and widening {widening} m), less than the minimum radius of the road "
        "profile «{road}» ({needed} m); raise the inner radius to {inner_min} m or more or the widening; nothing is calculated with "
        "this ramp.",
        "Rampa «{profile}»: en «{field}» la revuelta del vértice {vertex} (x = {x} m, y = {y} m) tiene un radio de eje de {available} m "
        "(radio interior {inner} m, media banda {half_width} m y sobreancho {widening} m), menor que el radio mínimo del perfil de pista "
        "«{road}» ({needed} m); suba el radio interior a {inner_min} m o más o el sobreancho; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_switchback_tangent",
        "Ramp «{profile}»: in «{field}» the switchback at vertex {vertex} (x = {x} m, y = {y} m), with an axis radius of {radius} m "
        "and a turn of {angle}°, needs {needed} m of straight axis next to the vertex for its tangent, and only {available} m fit up "
        "to the nearest curve, switchback or end; lengthen the stretches of the guide that meet there, open the turn or lower the "
        "inner radius; nothing is calculated with this ramp.",
        "Rampa «{profile}»: en «{field}» la revuelta del vértice {vertex} (x = {x} m, y = {y} m), con un radio de eje de {radius} m y "
        "un giro de {angle}°, necesita {needed} m de eje recto junto al vértice para su tangente, y solo caben {available} m hasta la "
        "curva, la revuelta o el extremo más próximos; alargue los tramos de la guía que llegan a él, abra el giro o baje el radio "
        "interior; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_switchback_island",
        "Ramp «{profile}»: in «{field}» the island of the switchback at vertex {vertex} (the circle of radius {needed} m around "
        "x = {x} m, y = {y} m) does not lie on the berm below, at level {berm} m: the berm only reaches {available} m from its centre "
        "(tolerance {tolerance} m); move the vertex, change the level of the switchback or lower the inner radius; nothing is "
        "calculated with this ramp.",
        "Rampa «{profile}»: en «{field}» la isla de la revuelta del vértice {vertex} (el círculo de radio {needed} m alrededor de "
        "x = {x} m, y = {y} m) no queda sobre la berma de debajo, a la cota {berm} m: la berma solo llega a {available} m de su centro "
        "(tolerancia {tolerance} m); mueva el vértice, cambie la cota de la revuelta o baje el radio interior; no se calcula nada con "
        "esta rampa.",
    ),
    Message(
        "des.pit_guide_switchback_outside",
        "Ramp «{profile}»: in «{field}» the band of the switchback at vertex {vertex} reaches {needed} m from the centre of its island "
        "and leaves the limit at {available} m (x = {x} m, y = {y} m); move the vertex or lower the inner radius or the widening; "
        "nothing is calculated with this ramp.",
        "Rampa «{profile}»: en «{field}» la banda de la revuelta del vértice {vertex} llega a {needed} m del centro de su isla y sale "
        "del límite a {available} m (x = {x} m, y = {y} m); mueva el vértice o baje el radio interior o el sobreancho; no se calcula "
        "nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_switchback_place",
        "Ramp «{profile}»: in «{field}» the switchback at vertex {vertex} would start {station} m from the start of the axis (level "
        "{z} m, x = {x} m, y = {y} m), and with its gradient it only fits from {low} m (the start of the axis or the end of the "
        "previous landing or switchback) to {high} m (beyond, it would pass the top level); move the vertex, raise the top level or "
        "lower the gradient of the switchback; nothing is calculated with this ramp.",
        "Rampa «{profile}»: en «{field}» la revuelta del vértice {vertex} empezaría a {station} m del comienzo del eje (cota {z} m, "
        "x = {x} m, y = {y} m), y con su pendiente solo cabe desde {low} m (el comienzo del eje o el final del rellano o la revuelta "
        "anterior) hasta {high} m (más allá pasaría de la cota tope); mueva el vértice, suba la cota tope o baje la pendiente de la "
        "revuelta; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_turnout_place",
        "Ramp «{profile}»: in «{field}» the turnout {turnout} would go from {station} m to {end} m of the axis ({length} m long; "
        "x = {x} m, y = {y} m), and there a turnout only fits from {low} m to {high} m (the stretch of the axis between its ends and the "
        "switchbacks: a turnout does not go in a switchback); move it, shorten it or change its level; nothing is calculated with this "
        "ramp.",
        "Rampa «{profile}»: en «{field}» el apartadero {turnout} iría de {station} m a {end} m del eje ({length} m de largo; x = {x} m, "
        "y = {y} m), y allí un apartadero solo cabe de {low} m a {high} m (el tramo del eje entre sus extremos y las revueltas: un "
        "apartadero no va en una revuelta); muévalo, acórtelo o cambie su cota; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_band_outside",
        "Ramp «{profile}»: the band of the guide in «{field}» leaves the admitted cut (the legal limit or the perimeter of action; in an "
        "advance, the domain of its front without going below the final pit of its phase) along {value} m of the axis, from {station} m of "
        "its start ({area} m² and {volume} m³ of band outside; x = {x} m, y = {y} m); move the guide or shorten it; nothing is calculated "
        "with this ramp.",
        "Rampa «{profile}»: la banda de la guía de «{field}» sale del corte admitido (el límite legal o el perímetro de actuación; en un "
        "avance, el dominio de su frente sin bajar de la corta final de su fase) a lo largo de {value} m del eje, desde {station} m de su "
        "comienzo ({area} m² y {volume} m³ de banda fuera; x = {x} m, y = {y} m); mueva la guía o acórtela; no se calcula nada con esta "
        "rampa.",
    ),
    Message(
        "des.pit_guide_band_untouchable",
        "Ramp «{profile}»: the band of the guide in «{field}» crosses an untouchable area along {value} m of the axis, from {station} m "
        "of its start ({area} m² and {volume} m³ of band on it; x = {x} m, y = {y} m); move the guide; nothing is calculated with this "
        "ramp.",
        "Rampa «{profile}»: la banda de la guía de «{field}» cruza un intocable a lo largo de {value} m del eje, desde {station} m de su "
        "comienzo ({area} m² y {volume} m³ de banda en él; x = {x} m, y = {y} m); mueva la guía; no se calcula nada con esta rampa.",
    ),
    Message(
        "des.pit_guide_ramps_cross",
        "Ramp «{profile}»: its band, from the guide in «{field}», touches the band of the guided ramp «{other}» of the same pit (x = {x} m, "
        "y = {y} m); two ramps that cross or overlap are not calculated: move one of the guides; nothing is calculated with this pit.",
        "Rampa «{profile}»: su banda, de la guía de «{field}», toca la de la rampa por guía «{other}» de la misma corta (x = {x} m, "
        "y = {y} m); dos rampas que se cruzan o se solapan no se calculan: mueva una de las guías; no se calcula nada con esta corta.",
    ),
    Message(
        "des.pit_guide_layer_unknown",
        "Ramp «{profile}»: «{field}» = «{value}»: the project has no layer of entities called «{layer}»; choose a layer of lines of the "
        "project or draw the guide; nothing is calculated with this ramp.",
        "Rampa «{profile}»: «{field}» = «{value}»: el proyecto no tiene ninguna capa de entidades llamada «{layer}»; elija una capa de "
        "líneas del proyecto o dibuje la guía; no se calcula nada con esta rampa.",
    ),
    # La rampa por guía de un avance de la 022 (spec 032, T31; RF-032-22): lo que se rechaza al leerla del plan, antes de calcular. -----------------------
    Message(
        "des.pit_guide_advance_ramp_unknown",
        "{place}: «{field}» = «{value}» is not a ramp definition of the project; the ramps are: {ramps}; create it with Design ▸ Pit by benches ▸ "
        "Guided ramp…; nothing is calculated.",
        "{place}: «{field}» = «{value}» no es una definición de rampa del proyecto; las rampas son: {ramps}; créela con Diseño ▸ Corta por bancos ▸ "
        "Rampa por guía…; no se calcula nada.",
    ),
    Message(
        "des.pit_guide_advance_ramp_type",
        "{place}: the ramp «{ramp}» («{field}» = «{value}») is not a guided ramp (it is a spiral or a zigzag of a pit): an advance only takes guided "
        "ramps; choose one made with «Guided ramp…»; nothing is calculated.",
        "{place}: la rampa «{ramp}» («{field}» = «{value}») no es una rampa por guía (es una espiral o un zig-zag de una corta): en un avance solo "
        "caben rampas por guía; elija una hecha con «Rampa por guía…»; no se calcula nada.",
    ),
    Message(
        "des.pit_guide_advance_road_unknown",
        "{place}: «{field}» = «{value}» of the ramp «{ramp}» is not a haul road profile of the version; the profiles are: {profiles}; create it "
        "in Design ▸ Haul roads and entities ▸ Haul road profile…; nothing is calculated.",
        "{place}: «{field}» = «{value}» de la rampa «{ramp}» no es un perfil de pista de la versión; los perfiles son: {profiles}; créelo en "
        "Diseño ▸ Pistas y entidades ▸ Perfil de pista…; no se calcula nada.",
    ),
    # La guía dibujada en la vista (spec 032, T17; RF-032-24, D-9): se rechaza antes de escribir nada. -----------------------------------
    Message(
        "des.pit_guide_draw_name",
        "Drawn guide: «{field}» = «{value}» has no letter or digit; write the name of the layer, such as GUIA_RAMPA_ESTE; nothing is saved.",
        "Guía dibujada: «{field}» = «{value}» no tiene ninguna letra ni cifra; escriba el nombre de la capa, por ejemplo GUIA_RAMPA_ESTE; no "
        "se guarda nada.",
    ),
    Message(
        "des.pit_guide_draw_short",
        "Drawn guide «{value}»: it has {vertices} distinct vertices (more than {tolerance} m apart) and a guide needs at least two; click on "
        "the surface to add them; nothing is saved.",
        "Guía dibujada «{value}»: tiene {vertices} vértices distintos (a más de {tolerance} m) y una guía necesita al menos dos; haga clic "
        "sobre la superficie para añadirlos; no se guarda nada.",
    ),
    Message(
        "des.pit_guide_draw_crosses",
        "Drawn guide «{value}»: it crosses itself at x = {x} m, y = {y} m; remove the last vertices with Backspace and draw them again; "
        "nothing is saved.",
        "Guía dibujada «{value}»: se corta a sí misma en x = {x} m, y = {y} m; quite los últimos vértices con Retroceso y vuelva a "
        "dibujarlos; no se guarda nada.",
    ),
    Message(
        "des.pit_guide_draw_switchback",
        "Drawn guide: vertex {value} is marked as a switchback, but a switchback turns at an inner vertex (from 2 to {last}); add a vertex "
        "after it or press R on it to remove the mark; nothing is saved.",
        "Guía dibujada: el vértice {value} está marcado como revuelta, pero una revuelta gira en un vértice interior (del 2 al {last}); añada "
        "un vértice detrás o pulse R en él para quitar la marca; no se guarda nada.",
    ),
    Message(
        "des.pit_guide_draw_taken",
        "Drawn guide «{value}»: the project already has a layer called «{value}»; choose another name; nothing is saved.",
        "Guía dibujada «{value}»: el proyecto ya tiene una capa llamada «{value}»; elija otro nombre; no se guarda nada.",
    ),
    Message(
        "des.pit_guide_band_noramp",
        "Ramp «{profile}»: the band of the guide in «{field}» crosses a zone without ramps along {value} m of the axis, from {station} m "
        "of its start ({area} m² and {volume} m³ of band in it; x = {x} m, y = {y} m); move the guide or the zone; nothing is calculated "
        "with this ramp.",
        "Rampa «{profile}»: la banda de la guía de «{field}» cruza una zona sin rampa a lo largo de {value} m del eje, desde {station} m "
        "de su comienzo ({area} m² y {volume} m³ de banda en ella; x = {x} m, y = {y} m); mueva la guía o la zona; no se calcula nada "
        "con esta rampa.",
    ),
    Message(
        "des.pit_rose_gap",
        "Slope rose «{profile}»: there is a gap between {from_deg}° and {to_deg}°; the ranges must cover 0° to 360° without gaps.",
        "Roseta de taludes «{profile}»: hay un hueco entre {from_deg}° y {to_deg}°; los rangos deben cubrir de 0° a 360° sin huecos.",
    ),
    Message(
        "des.pit_rose_overlap",
        "Slope rose «{profile}»: the ranges overlap between {from_deg}° and {to_deg}°; they must not overlap.",
        "Roseta de taludes «{profile}»: los rangos se solapan entre {from_deg}° y {to_deg}°; no deben solaparse.",
    ),
    # La roseta y la definición de rampa (spec 018, T04; RF-018-07, 15): nombres, rangos y la pendiente frente a la pd. -------------------
    Message(
        "des.pit_rose_name_missing",
        "Slope rose «{profile}» has no name; give it one.",
        "La roseta de taludes «{profile}» no tiene nombre; póngale uno.",
    ),
    Message(
        "des.pit_rose_name_repeated",
        "Slope rose «{profile}» has the name «{value}», which rose «{other}» already has; give each rose its own name.",
        "La roseta de taludes «{profile}» se llama «{value}», como la roseta «{other}»; dé a cada roseta su propio nombre.",
    ),
    Message(
        "des.pit_rose_no_ranges",
        "Slope rose «{profile}» has no ranges; it needs at least one that covers 0° to 360°.",
        "La roseta de taludes «{profile}» no tiene rangos; necesita al menos uno que cubra de 0° a 360°.",
    ),
    Message(
        "des.pit_ramp_name_missing",
        "Ramp «{profile}» has no name; give it one.",
        "La rampa «{profile}» no tiene nombre; póngale uno.",
    ),
    Message(
        "des.pit_ramp_name_repeated",
        "Ramp «{profile}» has the name «{value}», which ramp «{other}» already has; give each ramp its own name.",
        "La rampa «{profile}» se llama «{value}», como la rampa «{other}»; dé a cada rampa su propio nombre.",
    ),
    Message(
        "des.pit_ramp_gradient_over",
        "Ramp «{profile}»: the design gradient «{field}» = {value} % is over the maximum design gradient {limit} % of the haul road "
        "profile «{other}»; nothing is relaxed.",
        "Rampa «{profile}»: la pendiente de diseño «{field}» = {value} % pasa de la pendiente máxima de diseño de {limit} % del perfil "
        "de pista «{other}»; no se relaja nada.",
    ),
    Message(
        "des.pit_profiles_differ",
        "Pit «{name}»: the bench profiles «{profile}» ({value}) and «{other}» ({other_value}) have a different height or anchor; "
        "a pit takes profiles of the same height and anchor.",
        "Corta «{name}»: los perfiles de banco «{profile}» ({value}) y «{other}» ({other_value}) tienen distinta altura o ancla; "
        "una corta admite perfiles de la misma altura y ancla.",
    ),
    Message(
        "des.pit_nothing_to_excavate",
        "Pit «{name}»: the floor «{field}» = {value} m is not below the start surface «{start}» at any point of its outline; there is nothing to excavate. "
        "Check the elevation of the floor or choose another «Start surface» (by default the pit starts from the last of the chain, which may be an earlier pit lower than "
        "this floor: choose the ground).",
        "Corta «{name}»: el fondo «{field}» = {value} m no queda por debajo de la superficie de partida «{start}» en ningún punto de su contorno; no hay nada "
        "que excavar. Compruebe la cota del fondo o elija otra «Superficie de partida» (por defecto la corta parte de la última de la cadena, que puede ser una corta "
        "anterior más baja que este fondo: elija el terreno).",
    ),
    Message(
        "des.pit_too_many_benches",
        "Pit «{name}»: more than {limit} benches or {vertices} vertices in a polyline; it is a validity limit, not a mining figure.",
        "Corta «{name}»: más de {limit} bancos o de {vertices} vértices en una polilínea; es un límite de validez, no una cifra minera.",
    ),
    Message(
        "des.pit_not_reaching_surface",
        "Pit «{name}»: it does not reach the surface in {limit} benches (bench {bench}, near {place}); nothing is registered.",
        "Corta «{name}»: no sale a superficie en {limit} bancos (banco {bench}, cerca de {place}); no se registra nada.",
    ),
    Message(
        "des.pit_empty",
        "Pit «{name}»: the limit «{field}» leaves nothing before its first bench: the interior is {width} m wide at bench {bench}, "
        "narrower than the minimum {limit} m (near {place}); nothing is registered.",
        "Corta «{name}»: el límite «{field}» queda vacío antes de su primer banco: el interior mide {width} m de ancho en el banco "
        "{bench}, menos que el mínimo de {limit} m (cerca de {place}); no se registra nada.",
    ),
    Message(
        "des.pit_too_many_parts",
        "Pit «{name}»: the interior of bench {bench} splits into {count} parts, over the limit of {limit} (near {place}); it is a "
        "validity limit, not a mining figure; nothing is registered.",
        "Corta «{name}»: el interior del banco {bench} se parte en {count} partes, más del límite de {limit} (cerca de {place}); es un "
        "límite de validez, no una cifra minera; no se registra nada.",
    ),
    Message(
        "des.pit_floor_too_small",
        "Pit «{name}»: at bench {bench} the floor is {width} m wide, narrower than the minimum {minimum} m; the pit stops there.",
        "Corta «{name}»: en el banco {bench} el fondo mide {width} m de ancho, menos que el mínimo de {minimum} m; la corta para ahí.",
        "warning",
    ),
    Message(
        "des.pit_fixed_level",
        "Fixed bench «{field}» is at {value} m, but bench {bench} is at {level} m.",
        "El banco fijado «{field}» está a {value} m y el banco {bench} está a {level} m.",
    ),
    Message(
        "des.pit_fixed_cross",
        "The fixed benches {bench} and {other} cross or leave no room near x = {x}, y = {y}{note} (they coincide or are closer than 1 mm); the line of the user is not moved: separate it from the neighbouring bench by at least the berm, or fix another bench.",
        "Los bancos fijados {bench} y {other} se cortan o no dejan sitio cerca de x = {x}, y = {y}{note} (coinciden o están a menos de 1 mm); la línea del usuario no se mueve: sepárela del banco vecino al menos la berma o fije otro banco.",
    ),
    Message(
        "des.pit_ramp_mean_over",
        "Ramp «{profile}»: the mean gradient {value} % is over the mean maximum {limit} %; confirm it with a reason to create the pit.",
        "Rampa «{profile}»: la pendiente media {value} % pasa de la media máxima {limit} %; confírmela con un motivo para crear la corta.",
    ),
    Message(
        "des.pit_ramp_radius_below_min",
        "Ramp «{profile}», bench {bench}: the radius that fits, {value} m, is below the minimum {limit} m near {place}; the shortest "
        "straight leg next to that turn (the link between two turns) measures {link} m and leaves no room for more, so the haul road "
        "profile needs a minimum radius of {value} m at most; nothing is relaxed (try another haul road profile, type, sense or start point).",
        "Rampa «{profile}», banco {bench}: el radio que cabe, {value} m, es menor que el mínimo de {limit} m cerca de {place}; el tramo "
        "recto más corto junto a ese giro (el enlace entre dos giros) mide {link} m y no deja sitio a más, así que el perfil de pista "
        "necesita un radio mínimo de {value} m como mucho; no se relaja nada (pruebe otro perfil de pista, otro tipo, otro sentido u otro "
        "punto de inicio).",
    ),
    Message(
        "des.pit_no_ramp_fit",
        "Ramp «{profile}» does not fit at bench {bench}: it needs {needed} m and {available} m are available ({reason}) near {place}; "
        "try another type, sense or start point (nothing was changed).",
        "La rampa «{profile}» no cabe en el banco {bench}: necesita {needed} m y hay {available} m ({reason}) cerca de {place}; pruebe "
        "otro tipo, otro sentido u otro punto de inicio (no se ha cambiado nada).",
    ),
    # RF-018-19: la rampa se comprueba con las reglas del eje 3D de la 017; cada incumplimiento es un aviso con su banco, su abscisa y su lugar.
    Message(
        "des.pit_ramp_gradient",
        "Ramp «{entity}», bench {bench}: the gradient of the stretch at s = {station} m is {gradient} %, more than the maximum design "
        "gradient ({limit} %) (x = {x} m, y = {y} m); the axis is not corrected.",
        "Rampa «{entity}», banco {bench}: la pendiente del tramo en la abscisa {station} m es del {gradient} %, más que la pendiente "
        "máxima de diseño ({limit} %) (x = {x} m, y = {y} m); el eje no se corrige.",
        "warning",
    ),
    Message(
        "des.pit_ramp_mean_gradient",
        "Ramp «{entity}»: its mean gradient ({mean} %) is more than the maximum mean gradient of its haul road profile ({limit} %); the "
        "steepest stretches are: {stretches}; the pit is not created without your express confirmation and a reason, which stay recorded.",
        "Rampa «{entity}»: su pendiente media ({mean} %) pasa de la pendiente media máxima de su perfil de pista ({limit} %); los tramos "
        "más empinados son: {stretches}; la corta no se crea sin su confirmación expresa y un motivo, que quedan registrados.",
        "warning",
    ),
    Message(
        "des.pit_ramp_radius_reduced",
        "Ramp «{entity}», bench {bench}: the curve at vertex {vertex} has a radius of {fitted} m instead of the {radius} m of the haul "
        "road profile, because its tangents do not fit in the stretches (x = {x} m, y = {y} m).",
        "Rampa «{entity}», banco {bench}: la curva del vértice {vertex} tiene un radio de {fitted} m y no los {radius} m del perfil de "
        "pista, porque sus tangentes no caben en los tramos (x = {x} m, y = {y} m).",
        "warning",
    ),
    Message(
        "des.pit_ramp_prolonged",
        "Ramp «{entity}», bench {bench}: its zig-zag stretch or return platform runs {value} m beyond the almost straight side of the pit line "
        "(x = {x} m, y = {y} m); there the band of the ramp stands above the berm. Nothing is changed.",
        "Rampa «{entity}», banco {bench}: su tramo en zig-zag o su plataforma de retorno se prolonga {value} m más allá del lado casi recto de la "
        "polilínea de la corta (x = {x} m, y = {y} m); allí la banda de la rampa queda sobre la berma. No se cambia nada.",
        "warning",
    ),
    Message(
        "des.pit_no_search",
        "The sector «{sector}» that the pit touches has no current search of untouchable elements; search them before calculating.",
        "El sector «{sector}» que toca la corta no tiene la búsqueda de intocables vigente; búsquelos antes de calcular.",
    ),
    Message(
        "des.pit_above_envelope",
        "Pit «{name}»: the ascending surface goes above the benching of spec 013 (same profile, anchor and seeds) by more than one bench height "
        "in {count} cells; the worst is {excess} m, in the bench at level {level} m (near x = {x} m, y = {y} m). Nothing is changed.",
        "Corta «{name}»: la superficie ascendente supera el escalonado de la 013 (mismo perfil, ancla y semillas) en más de una altura de banco "
        "en {count} celdas; el peor exceso es de {excess} m, en el banco de cota {level} m (cerca de x = {x} m, y = {y} m). No se cambia nada.",
        "warning",
    ),
    Message(
        "des.pit_holes",
        "Pit «{name}»: the offset of bench {bench} has {count} holes; each one is kept as its own polyline.",
        "Corta «{name}»: el desfase del banco {bench} tiene {count} huecos; cada uno se guarda como su propia polilínea.",
        "warning",
    ),
    # T21 (preparar la corta; RF-018-04, 06, 08, 11, 13): lo que la preparación rechaza antes de calcular.
    Message(
        "des.pit_layer_kind",
        "Layer «{layer}», pit «{entity}»: «{field}»: this layer holds {value} and a pit needs {expected}; choose another layer; "
        "nothing is created.",
        "Capa «{layer}», corta «{entity}»: «{field}»: esta capa es de {value} y una corta necesita {expected}; elija otra capa; no se "
        "crea nada.",
    ),
    Message(
        "des.pit_layer_field",
        "Layer «{layer}», pit «{entity}»: «{field}»: the layer has no {expected} field «{value}»; the fields are: {fields}; choose one "
        "of them; nothing is created.",
        "Capa «{layer}», corta «{entity}»: «{field}»: la capa no tiene ningún campo {expected} «{value}»; los campos son: {fields}; "
        "elija uno de ellos; no se crea nada.",
    ),
    Message(
        "des.pit_source_holes",
        "Layer «{layer}», pit «{entity}»: the polygon «{value}» has {count} hole(s); an island inside a pit is another geometry; a "
        "polygon without holes is needed (P-13); nothing is created.",
        "Capa «{layer}», corta «{entity}»: el polígono «{value}» tiene {count} hueco(s); una isla dentro de la corta es otra geometría; "
        "hace falta un polígono sin huecos (P-13); no se crea nada.",
    ),
    Message(
        "des.pit_polygon_invalid",
        "Layer «{layer}», pit «{entity}»: the polygon «{value}» is not valid: {reason}{place}; correct it in QGIS; nothing is created.",
        "Capa «{layer}», corta «{entity}»: el polígono «{value}» no es válido: {reason}{place}; corríjalo en QGIS; no se crea nada.",
    ),
    Message(
        "des.pit_polygons_overlap",
        "Layer «{layer}», pit «{entity}»: the polygons «{value}» and «{other}» overlap in {area} m²; nothing is created.",
        "Capa «{layer}», corta «{entity}»: los polígonos «{value}» y «{other}» se solapan en {area} m²; no se crea nada.",
    ),
    Message(
        "des.pit_level_missing",
        "Layer «{layer}», pit «{entity}»: the polygon «{value}» has no valid level in «{level_field}»; an ascending pit needs the level of each "
        "floor (no value is assumed); nothing is created.",
        "Capa «{layer}», corta «{entity}»: el polígono «{value}» no tiene una cota válida en «{level_field}»; una corta ascendente necesita "
        "la cota de cada fondo (no se supone ninguna); no se crea nada.",
    ),
    Message(
        "des.pit_level_off_lattice",
        "Layer «{layer}», pit «{entity}»: the level {level} m of the floor «{value}» is not anchor + j·{step} m (anchor {anchor} m, "
        "j an integer); give it a level of the bench lattice; nothing is created.",
        "Capa «{layer}», corta «{entity}»: la cota {level} m del fondo «{value}» no es ancla + j·{step} m (ancla {anchor} m, j entero); "
        "dele una cota de la retícula de los bancos; no se crea nada.",
    ),
    Message(
        "des.pit_no_stop",
        "Pit «{entity}»: a descending pit needs at least one stop criterion ({fields}: the minimum floor width, the bottom level or "
        "the maximum number of benches); none is chosen for it; nothing is calculated.",
        "Corta «{entity}»: una corta descendente necesita al menos un criterio de parada ({fields}: el ancho mínimo de fondo, la cota "
        "de fondo o el máximo de bancos); no se elige ninguno por ella; no se calcula nada.",
    ),
    Message(
        "des.pit_sector_n_berm",
        "Pit «{entity}»: the sector «{sector}» has {value} benches between berms and the pit has {other}; a pit mixes single and double "
        "benches only with one number for all its sectors; nothing is calculated.",
        "Corta «{entity}»: el sector «{sector}» tiene {value} bancos por berma y la corta tiene {other}; una corta solo admite un número "
        "de bancos por berma para todos sus sectores; no se calcula nada.",
    ),
    # T21b (preparar la corta: bancos fijados, roseta y rampas; RF-018-07, 15, 23, 24): lo que la preparación rechaza antes de calcular.
    Message(
        "des.pit_rose_unknown",
        "Layer «{layer}», pit «{entity}»: «{field}» = «{value}» is not a slope rose of the project; the roses are: {roses}; create it "
        "first; nothing is created.",
        "Capa «{layer}», corta «{entity}»: «{field}» = «{value}» no es una roseta de taludes del proyecto; las rosetas son: {roses}; "
        "créela antes; no se crea nada.",
    ),
    Message(
        "des.pit_ramp_unknown",
        "Layer «{layer}», pit «{entity}»: «{field}» = «{value}» is not a ramp definition of the project; the ramps are: {ramps}; create "
        "it first; nothing is created.",
        "Capa «{layer}», corta «{entity}»: «{field}» = «{value}» no es una definición de rampa del proyecto; las rampas son: {ramps}; "
        "créela antes; no se crea nada.",
    ),
    Message(
        "des.pit_start_invalid",
        "Layer «{layer}», pit «{entity}»: the start «{value}» of the ramp «{ramp}» is not valid: {reason}; use «fondo», «banco N» or "
        "«layer:name» of a points layer; nothing is created.",
        "Capa «{layer}», corta «{entity}»: el inicio «{value}» de la rampa «{ramp}» no es válido: {reason}; use «fondo», «banco N» o "
        "«capa:nombre» de una capa de puntos; no se crea nada.",
    ),
    Message(
        "des.pit_fixed_invalid",
        "Layer «{layer}», pit «{entity}»: the fixed bench «{value}» is not valid: {reason}{place}; correct it in QGIS; the line of the "
        "user is not changed; nothing is created.",
        "Capa «{layer}», corta «{entity}»: el banco fijado «{value}» no es válido: {reason}{place}; corríjalo en QGIS; la línea del "
        "usuario no se cambia; no se crea nada.",
    ),
    # T28 («Expandir banco…»; RF-018-22, P-12): la línea de partida, el paso vacío y la capa que la persona editó.
    Message(
        "des.pit_expand_source",
        "Layer «{layer}», bench expansion «{entity}»: the line «{value}» cannot be expanded: {reason}; nothing is created.",
        "Capa «{layer}», expansión de banco «{entity}»: la línea «{value}» no se puede expandir: {reason}; no se crea nada.",
    ),
    Message(
        "des.pit_expand_empty",
        "Bench expansion «{entity}»: the next bench of «{layer}» is empty (the offset leaves no line); nothing is created.",
        "Expansión de banco «{entity}»: el banco siguiente de «{layer}» queda vacío (el desfase no deja ninguna línea); no se crea nada.",
    ),
    Message(
        "des.pit_expand_layer_edited",
        "The layer «{table}» of the bench expansion «{operation}» was edited outside Geoblender (it is yours: it is edited by hand in QGIS) and repeating the expansion would overwrite what you drew: keep it, "
        "or discard the expansion and expand the bench again with another name.",
        "La capa «{table}» de la expansión de banco «{operation}» se editó fuera de Geoblender (es suya: se edita a mano en QGIS) y repetir la expansión sobrescribiría lo que usted dibujó: consérvela, o "
        "descarte la expansión y expanda el banco otra vez con otro nombre.",
    ),
    Message(
        "des.pit_offset_unreliable",
        "Pit «{name}»: the offset of bench {bench} could not be verified (defect {value} m, over {limit} m); the result is not reliable.",
        "Corta «{name}»: el desfase del banco {bench} no se pudo verificar (defecto de {value} m, más de {limit} m); el resultado no es "
        "fiable.",
        "warning",
    ),
    # T22 (RF-018-10): el cálculo se rechaza si algún desfase no se pudo verificar; nunca en silencio.
    # T22b (RF-018-03): como el de la pista (RF-017-05 (b)), un aviso que no impide crearla.
    Message(
        "des.pit_other_design_differs",
        "Pit «{entity}»: its start surface differs by more than the minimum thickness from that of «{other}», a design that does not start from it, over {area} m² "
        "(largest difference {difference} m, at x = {x} m, y = {y} m): a fill that the pit does not take into account; it can still be created.",
        "Corta «{entity}»: su superficie de partida difiere en más del espesor mínimo de la de «{other}», un diseño que no parte de ella, en {area} m² (diferencia "
        "máxima {difference} m, en x = {x} m, y = {y} m): un relleno que la corta no tiene en cuenta; se puede crear igualmente.",
        "warning",
    ),
    Message(
        "des.pit_offset_not_verified",
        "Pit «{name}»: the offset of bench {bench} could not be verified (defect {value} m, over {limit} m); the calculation is rejected and nothing "
        "is relaxed (try a smaller arc or simplification tolerance, or a simpler outline).",
        "Corta «{name}»: el desfase del banco {bench} no se pudo verificar (defecto de {value} m, más de {limit} m); se rechaza el cálculo y no se "
        "relaja nada (pruebe una tolerancia de arco o de simplificación menor, o un contorno más simple).",
    ),
    # El destino del estéril (spec 031, T02): como la corta, no declara restricción alguna (D-4, P-3); su motivo existe y no se usa.
    Message(
        "des.dump_declared_reason",
        "declared by dump {name}",
        "declarada por el destino {name}",
        "note",
    ),
    Message(
        "des.dump_support_removed",
        "the dump «{name}» was discarded",
        "se descartó el destino «{name}»",
        "note",
    ),
    # Las comprobaciones, los avisos y los hallazgos del destino del estéril (spec 031, T03; plan 031 §5.4 A1 a A13; RF-031-02, 05, 06, 07, 08, 18, 24; UI-09): cada rechazo con la capa, el destino, el campo y el valor.
    Message(
        "des.dump_perimeter_cut",
        "Layer «{layer}», dump «{dump}»: its «{field}» crosses itself at {value} points, the first one around {place}; correct it in QGIS (no perimeter is chosen for it); nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: su «{field}» se corta a sí mismo en {value} puntos, el primero en torno a {place}; corríjalo en QGIS (no se elige ningún perímetro por él); no se calcula nada.",
    ),
    Message(
        "des.dump_perimeter_empty",
        "Layer «{layer}», dump «{dump}»: its «{field}» covers {value} m² and no cell of the {cell} m grid has its centre inside, so there is nothing to fill; correct the perimeter in QGIS or use a finer grid; nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: su «{field}» abarca {value} m² y ninguna celda de la rejilla de {cell} m tiene su centro dentro, así que no hay nada que rellenar; corrija el perímetro en QGIS o use una rejilla más fina; no se calcula nada.",
    ),
    Message(
        "des.dump_perimeter_outside",
        "Layer «{layer}», dump «{dump}»: {value} m² of its «{field}» lie outside the project grid; correct it in QGIS or extend the grid; nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: {value} m² de su «{field}» quedan fuera de la rejilla del proyecto; corríjalo en QGIS o amplíe la rejilla; no se calcula nada.",
    ),
    Message(
        "des.dump_overlap",
        "«{field}» «{layer}»: the dumps «{dump}» and «{other}» overlap by {value} m²; their perimeters cannot cross; correct them in QGIS; nothing is calculated.",
        "«{field}» «{layer}»: los destinos «{dump}» y «{other}» se solapan en {value} m²; sus perímetros no pueden cruzarse; corríjalos en QGIS; no se calcula nada.",
    ),
    Message(
        "des.dump_overlap_layers",
        "«{field}»: the dumps «{dump}» (layer «{layer}») and «{other}» (layer «{other_layer}») overlap by {value} m²; their perimeters cannot cross; correct them in QGIS, in either of the two layers or in both; nothing is calculated.",
        "«{field}»: los destinos «{dump}» (capa «{layer}») y «{other}» (capa «{other_layer}») se solapan en {value} m²; sus perímetros no pueden cruzarse; corríjalos en QGIS, en una de las dos capas o en las dos; no se calcula nada.",
    ),
    Message(
        "des.dump_profile_incomplete",
        "Layer «{layer}», dump «{dump}»: the bench profile «{profile}» has no «{field}» ({value}); a dump needs a height, an angle, a berm and an anchor; complete the profile (no value is chosen for it); nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: el perfil de banco «{profile}» no tiene «{field}» ({value}); un destino necesita altura, ángulo, berma y ancla; complete el perfil (no se elige ningún valor por él); no se calcula nada.",
    ),
    Message(
        "des.dump_priority_repeated",
        "Layer «{layer}»: the dumps «{dump}» and «{other}» have the same priority («{field}» = {value}); 1 is filled first and there is no tie rule; give one of them another priority; nothing is calculated.",
        "Capa «{layer}»: los destinos «{dump}» y «{other}» tienen la misma prioridad («{field}» = {value}); 1 se rellena primero y no hay regla de empate; dele a uno otra prioridad; no se calcula nada.",
    ),
    Message(
        "des.dump_crown_below_support",
        "Layer «{layer}», dump «{dump}»: «{field}» = {value} m is below the support over the whole perimeter (the support goes from {low} to {high} m), so no bench fits; raise it or choose another support (no level is chosen for it); nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: «{field}» = {value} m está por debajo del apoyo en todo el perímetro (el apoyo va de {low} a {high} m), así que no cabe ningún banco; súbala o elija otro apoyo (no se elige ninguna cota por él); no se calcula nada.",
    ),
    Message(
        "des.dump_crown_missing",
        "Layer «{layer}», dump «{dump}»: a pit backfill needs «{field}» ({value}): without it the fill would grow above the edge of the pit like an outside dump; give it a maximum level (none is chosen for it); nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: un relleno de hueco necesita «{field}» ({value}): sin ella el relleno crecería por encima del borde del hueco como una escombrera exterior; dele una cota máxima (no se elige ninguna por él); no se calcula nada.",
    ),
    Message(
        "des.dump_crown_range",
        "Layer «{layer}», dump «{dump}»: «{field}» = {value} m is outside the terrain elevations ± 1 000 m ({low} to {high} m); correct it (no level is chosen for it); nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: «{field}» = {value} m está fuera de las cotas del terreno ± 1.000 m (de {low} a {high} m); corríjala (no se elige ninguna cota por él); no se calcula nada.",
    ),
    Message(
        "des.dump_closing_target",
        "Layer «{layer}», dump «{dump}»: closing to a volume needs «{field}» greater than 0 and it has {value}; give the volume you want or close to the maximum capacity (none is chosen for it); nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: cerrar a un volumen necesita «{field}» mayor que 0 y tiene {value}; dele el volumen que quiere o cierre a la capacidad máxima (no se elige ninguno por él); no se calcula nada.",
    ),
    Message(
        "des.dump_support_tin",
        "Layer «{layer}», dump «{dump}»: «{field}» = «{value}» is a TIN and a dump rests on a grid surface; choose another or bring it to the project grid; nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: «{field}» = «{value}» es un TIN y un destino se apoya en una superficie de rejilla; elija otra o llévela a la rejilla del proyecto; no se calcula nada.",
    ),
    Message(
        "des.dump_crs_mismatch",
        "Layer «{layer}», dump «{dump}»: the layer is in {value}, not in the project CRS {project}; bring it to the project CRS before creating the dump; nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: la capa está en {value}, no en el CRS del proyecto {project}; llévela al CRS del proyecto antes de crear el destino; no se calcula nada.",
    ),
    Message(
        "des.dump_hole_support_missing",
        "Layer «{layer}», dump «{dump}»: the support surface of the period «{period}» is missing; give it one by its name or remove the period (none is chosen for it); nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: falta la superficie de apoyo del periodo «{period}»; dele una por su nombre o quite el periodo (no se elige ninguna por él); no se calcula nada.",
    ),
    Message(
        "des.dump_close_over_capacity",
        "Dump «{dump}»: the requested volume, {value} m³, is greater than its maximum capacity, {capacity} m³; ask for a smaller volume or enlarge the perimeter or the maximum level (no other volume is chosen for it).",
        "Destino «{dump}»: el volumen pedido, {value} m³, es mayor que su capacidad máxima, {capacity} m³; pida un volumen menor o amplíe el perímetro o la cota máxima (no se elige otro volumen por él).",
    ),
    Message(
        "des.dump_close_dead_zone",
        "Dump «{dump}»: no interior partial bench at least {distance} m from the crest (the berm is {berm} m) gives the requested volume, {value} m³; the nearest reachable volumes are {lower} m³ and {upper} m³; ask for one of them or reduce the minimum distance (it chooses none for you).",
        "Destino «{dump}»: ningún banco parcial interior a {distance} m o más de la cresta (la berma es de {berm} m) da el volumen pedido, {value} m³; los volúmenes alcanzables más próximos son {lower} m³ y {upper} m³; pida uno de ellos o reduzca la distancia mínima (no elige ninguno por usted).",
    ),
    Message(
        "des.dump_close_no_convergence",
        "Dump «{dump}»: closing to {value} m³ did not reach the {tolerance} % tolerance after {steps} evaluations; try another volume or a finer grid (no approximate surface is given).",
        "Destino «{dump}»: el cierre a {value} m³ no llegó a la tolerancia de {tolerance} % tras {steps} evaluaciones; pruebe otro volumen o una rejilla más fina (no se da una superficie aproximada).",
    ),
    Message(
        "des.dump_stage_over_capacity",
        "Dump «{dump}», period «{period}»: the accumulated volume, {value} m³, is more than its capacity, {capacity} m³, and a state never exceeds it; recalculate the balance; no state is created.",
        "Destino «{dump}», periodo «{period}»: el volumen acumulado, {value} m³, pasa de su capacidad, {capacity} m³, y un estado nunca la supera; recalcule el balance; no se crea el estado.",
    ),
    Message(
        "des.dump_stage_balance_missing",
        "The balance gives no placed volume for the dump «{dump}» in the period «{period}»; calculate the balance before asking for the state; nothing is created.",
        "El balance no da ningún volumen colocado en el destino «{dump}» en el periodo «{period}»; calcule el balance antes de pedir el estado; no se crea nada.",
    ),
    Message(
        "des.dump_spill_overlap",
        "The spills of the dumps «{dump}» and «{other}» overlap by {area} m²: nothing is broken, but the second rests on the first one of the chain; check their order.",
        "Los derrames de los destinos «{dump}» y «{other}» se solapan en {area} m²: no se incumple nada, pero el segundo se apoya en el primero de la cadena; revise su orden.",
        "warning",
    ),
    Message(
        "des.dump_cap_area",
        "Dump «{dump}»: the area it moves, {value} m², is over its cap of {limit} m² (around {place}); without confirmation it is not created; confirm it with its reason or adjust the perimeter, the spill or the cap.",
        "Destino «{dump}»: el área que mueve, {value} m², supera su tope de {limit} m² (en torno a {place}); sin confirmación no se crea; confírmelo con su motivo o ajuste el perímetro, el derrame o el tope.",
        "warning",
    ),
    Message(
        "des.dump_cap_volume",
        "Dump «{dump}»: the volume it moves, {value} m³, is over its cap of {limit} m³ (around {place}); without confirmation it is not created; confirm it with its reason or adjust the perimeter, the maximum level or the cap.",
        "Destino «{dump}»: el volumen que mueve, {value} m³, supera su tope de {limit} m³ (en torno a {place}); sin confirmación no se crea; confírmelo con su motivo o ajuste el perímetro, la cota máxima o el tope.",
        "warning",
    ),
    Message(
        "des.dump_outside_fill",
        "Dump «{dump}»: the fill would be seeded {value} m² outside its perimeter plus the spill (cap {limit} m²), around {place}; without confirmation it is not created; confirm it with its reason or correct the perimeter.",
        "Destino «{dump}»: el relleno se sembraría {value} m² fuera de su perímetro más el derrame (tope {limit} m²), en torno a {place}; sin confirmación no se crea; confírmelo con su motivo o corrija el perímetro.",
        "warning",
    ),
    Message(
        "des.dump_cap_unset",
        "Dump «{dump}»: no «{field}» is declared, so it is not checked; declare it if you want to be warned.",
        "Destino «{dump}»: no hay «{field}» declarado, así que no se comprueba; declárelo si quiere que se avise.",
        "warning",
    ),
    Message(
        "des.dump_crest_default",
        "Dump «{dump}»: the minimum distance of the last partial bench to the crest was not set; the berm of the profile is used, {value} m (unconfirmed hypothesis); declare its value if it is another.",
        "Destino «{dump}»: no se fijó la distancia mínima del último banco parcial a la cresta; se toma la berma del perfil, {value} m (hipótesis sin confirmar); declare su valor si es otro.",
        "warning",
    ),
    Message(
        "des.dump_lost_zone",
        "Dump «{dump}»: the zone «{zone}» takes {value} m² of perimeter (around {place}) and {alone} m³ of capacity if it were the only one, {marginal} m³ on top of the others; the figures of different zones do not add up.",
        "Destino «{dump}»: la zona «{zone}» le quita {value} m² de perímetro (en torno a {place}) y {alone} m³ de capacidad si fuera la única, {marginal} m³ además de las otras; las cifras de zonas distintas no suman.",
        "warning",
    ),
    Message(
        "des.dump_lost_zones_capped",
        "Dump «{dump}»: it has {value} zones inside the perimeter and only the {limit} largest are measured one by one; the total loss ({total} m³) includes all of them.",
        "Destino «{dump}»: tiene {value} zonas dentro del perímetro y solo se miden una a una las {limit} mayores; la pérdida total ({total} m³) las incluye todas.",
        "warning",
    ),
    Message(
        "des.dump_depression",
        "Dump «{dump}»: the fill creates a closed depression of {value} m³ and {area} m² with a spill level of {spill_level} m, around {place}; no drain is added and the surface is not corrected: check the profile, the support or the sinks.",
        "Destino «{dump}»: el relleno crea una depresión cerrada de {value} m³ y {area} m² con cota de desborde {spill_level} m, en torno a {place}; no se añade ningún desagüe ni se corrige la superficie: revise el perfil, el apoyo o los sumideros.",
        "warning",
    ),
    Message(
        "des.dump_stage_over_cut",
        "Dump «{dump}», period «{period}»: it covers {value} m² that the excavation of the period «{later}» cuts, {volume} m³, around {place}; no restriction is declared and the excavation is not changed: check the period of the dump or the excavation.",
        "Destino «{dump}», periodo «{period}»: cubre {value} m² que corta la excavación del periodo «{later}», con {volume} m³, en torno a {place}; no se declara ninguna restricción ni se cambia la excavación: revise el periodo del destino o la excavación.",
        "warning",
    ),
    Message(
        "des.dump_hole_capacity_end",
        "The capacity of «{dump}» counts at the end of the period: only that of the pit already excavated up to it, where the excavation does not go on.",
        "La capacidad de «{dump}» cuenta al final del periodo: solo la del hueco ya excavado hasta él, donde la excavación no sigue.",
        "note",
    ),
    Message(
        "des.dump_stage_empty",
        "«{dump}» has nothing placed up to the period «{period}»: it gives no surface.",
        "«{dump}» no tiene nada colocado hasta el periodo «{period}»: no da superficie.",
        "note",
    ),
    # La preparación del destino (spec 031, T18; plan 031 §5.2.1 y §5.4 A1): lo que la capa de perímetros y la superficie de apoyo dejan sin pie, sin grupo o sin campo, con la capa, el destino, el campo y el valor.
    Message(
        "des.dumpprep_layer_kind",
        "Layer «{layer}», dump «{dump}»: «{field}»: this layer holds {value} and a dump needs {expected}; choose another layer; nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: «{field}»: esta capa es de {value} y un destino necesita {expected}; elija otra capa; no se calcula nada.",
    ),
    Message(
        "des.dumpprep_layer_field",
        "Layer «{layer}», dump «{dump}»: «{field}»: the layer has no text field «{value}»; the fields are: {fields}; choose one of them (no field is chosen for it); nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: «{field}»: la capa no tiene ningún campo de texto «{value}»; los campos son: {fields}; elija uno de ellos (no se elige ninguno por él); no se calcula nada.",
    ),
    Message(
        "des.dumpprep_group_unknown",
        "Layer «{layer}», dump «{dump}»: «{field}»: the layer has no group of polygons called «{value}» (the groups are: {groups}); give the dump the name of one of them or choose the group "
        "(none is chosen for it); nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: «{field}»: la capa no tiene ningún grupo de polígonos llamado «{value}» (los grupos son: {groups}); dele al destino el nombre de uno de ellos o elija el grupo "
        "(no se elige ninguno por él); no se calcula nada.",
    ),
    Message(
        "des.dumpprep_no_foot",
        "Layer «{layer}», dump «{dump}»: the support surface has no data outside its «{field}» plus the spill ({value} m² of perimeter): with no data where the toe of the slope can rest there is "
        "no fill to calculate; extend the surface or reduce the perimeter or the spill; nothing is calculated.",
        "Capa «{layer}», destino «{dump}»: la superficie de apoyo no tiene dato fuera de su «{field}» más el derrame ({value} m² de perímetro): sin dato donde apoyar el pie del talud no hay relleno "
        "que calcular; amplíe la superficie o reduzca el perímetro o el derrame; no se calcula nada.",
    ),
    Message(
        "des.dumpprep_spill_clipped",
        "Dump «{dump}»: the spill ({spill} m) leaves the project grid by {value} m and is cut at its edge; nothing is seeded outside it: extend the grid or reduce the spill if the dump needs that room.",
        "Destino «{dump}»: el derrame ({spill} m) sale de la rejilla del proyecto {value} m y se corta en su borde; no se siembra nada fuera de ella: amplíe la rejilla o reduzca el derrame si el destino "
        "necesita ese sitio.",
        "warning",
    ),
    Message(
        "des.dumpprep_depressions_capped",
        "Dump «{dump}»: the fill creates {value} closed depressions ({total} m³ in all) and only the {limit} largest are listed; the others add up to {rest} m³ (the figure of depressions counts all of them).",
        "Destino «{dump}»: el relleno crea {value} depresiones cerradas ({total} m³ en total) y solo se listan las {limit} mayores; las demás suman {rest} m³ (la cifra de depresiones las cuenta todas).",
        "note",
    ),
    Message(
        "des.access_support_removed",
        "the accessibility «{name}» was discarded",
        "se descartó la accesibilidad «{name}»",
        "note",
    ),
    # T30 (RF-018-30, RNF-018-09): el TIN y el sólido de una corta como vistas; el aviso de triángulos sale antes de crear nada.
    Message(
        "des.pit_view_large",
        "Pit «{name}»: «{what}» would have about {value} triangles, over the limit of {limit} for a view; nothing is created until you confirm it.",
        "Corta «{name}»: «{what}» tendría unos {value} triángulos, más del límite de {limit} de una vista; no se crea nada hasta que lo confirme.",
    ),
    Message(
        "des.pit_view_empty",
        "Pit «{name}»: «{what}» has nothing to show: {reason}.",
        "Corta «{name}»: «{what}» no tiene nada que mostrar: {reason}.",
    ),
    # T33 (RF-018-29, RF-018-30): las órdenes «Línea de cielo…» y «Superficie y sólido…» piden una corta calculada de la versión activa.
    Message(
        "des.pit_view_unknown",
        "«{name}» is not a pit calculated in {version}: calculate it first or give the code or the name of one.",
        "«{name}» no es una corta calculada en {version}: calcúlela antes o dé el código o el nombre de una.",
    ),
    # Spec 028, T17 (RF-028-17): las roturas de berma de una superficie sin escalonado registrado no se deducen de las curvas.
    Message(
        "des.breaklines_no_benching",
        "Surface «{value}»: it has no registered benching (neither a berm elevation grid of a benched design, nor the bench profile of a "
        "quarry, nor a pit in {version}), so it "
        "has no berm break lines: they are never deduced from the contours. Surfaces of {version} with registered benching: {others}. Its "
        "contours and its edges can still be exported; nothing is created.",
        "Superficie «{value}»: no tiene escalonado registrado (ni rejilla de cotas de berma de un escalonado, ni perfil de banco de una "
        "cantera, ni corta en {version}), así que "
        "no tiene roturas de berma: nunca se deducen de las curvas. Superficies de {version} con escalonado registrado: {others}. Sus curvas "
        "y sus bordes sí se pueden exportar; no se crea nada.",
    ),
    # Spec 028, T23 (RF-028-20): exportar las curvas y las roturas de un diseño sin ninguna línea de lo pedido.
    Message(
        "des.breakline_export_empty",
        "Nothing to export: there are no lines of the layers {value} in {version}; no file has been written.",
        "Nada que exportar: no hay ninguna línea de las capas {value} en {version}; no se ha escrito ningún fichero.",
    ),
)

MESSAGES: Mapping[str, Message] = MappingProxyType({m.code: m for m in CATALOG})
"""Los mensajes por código (solo lectura)."""

CATALOG_ES: Mapping[str, str] = MappingProxyType(
    {msgid: es for m in CATALOG
     for msgid, es in ((m.msgid, m.es), (m.one_msgid, m.one_es)) if msgid})
"""``msgid`` → texto en español, para ``core.i18n.install`` (solo lectura): el de cada mensaje y,
si lo tiene, el de su singular."""


_RENDER_ARGUMENTS = frozenset({"language", "number"})
"""Los argumentos de :func:`render` que no son marcadores: ningún mensaje los usa como tales."""


def _check_catalog() -> None:
    """Un catálogo incoherente es un error del programa: códigos o ``msgid`` repetidos, un
    código que no es ``des.*``, una gravedad desconocida o un singular a medias (sin alguno de
    sus dos textos, con un marcador ``count`` que el plural no tiene o con otros marcadores que
    el plural) o un marcador con el nombre de un argumento de :func:`render` (``language``,
    ``number``)."""
    singular = sum(1 for m in CATALOG if m.one_msgid)
    if len(MESSAGES) != len(CATALOG) or len(CATALOG_ES) != len(CATALOG) + singular:
        raise ValueError("códigos o msgid repetidos en el catálogo del diseño")
    for message in CATALOG:
        if not message.code.startswith("des.") or message.severity not in SEVERITIES:
            raise ValueError(f"mensaje del diseño mal declarado: «{message.code}»")
        if _RENDER_ARGUMENTS & placeholders(message.es):
            raise ValueError(f"el mensaje «{message.code}» tiene un marcador con el nombre de un "
                             f"argumento de render: {', '.join(sorted(_RENDER_ARGUMENTS))}")
        if not (message.count or message.one_msgid or message.one_es):
            continue
        marks = placeholders(message.es)
        if (message.count not in marks or not message.one_msgid or not message.one_es
                or placeholders(message.one_msgid) != marks
                or placeholders(message.one_es) != marks):
            raise ValueError(f"el singular del mensaje «{message.code}» está mal declarado")


_check_catalog()


def lookup(code: str) -> Message:
    """El mensaje de ``code``; :class:`ValueError` si no está en el catálogo (un error del
    programa: todo mensaje de ``design`` tiene aquí su texto en español)."""
    message = MESSAGES.get(code)
    if message is None:
        raise ValueError(
            f"el código de mensaje «{code}» no está en el catálogo del diseño "
            "(design/messages.py)"
        )
    return message


def render(code: str, /, *, language: str = "es", number: object = None,
           **values: object) -> str:
    """El texto de ``code`` con ``values`` en sus marcadores, en ``language`` (``"es"`` o
    ``"en"``, el ``msgid``); en singular si el mensaje lo tiene y el valor de su marcador
    ``count`` es 1 (:meth:`Message.templates`). El marcador sin valor queda «?»; los valores que
    sobran se ignoran. Los decimales salen con coma en español y con punto en inglés.

    ``number`` (spec 014, T60): el número **sin escribir** que elige el singular cuando los
    ``values`` llegan ya escritos para una persona (``preview.Notice.text``, con su espacio fino
    de miles: «1» como texto no es el número 1); sin él, el valor del marcador ``count``."""
    if language not in LANGUAGES:
        raise ValueError(f"el idioma «{language}» no es de Geoblender: {', '.join(LANGUAGES)}")
    message = lookup(code)
    if number is None and message.count:
        number = values.get(message.count)
    msgid, es = message.templates(number)
    template = es if language == "es" else msgid
    if language == "en":  # un valor puede traer su texto inglés bajo «<nombre>_en» (spec 016, T48, D-5: la causa de una obsolescencia)
        values = {**values, **{name[:-3]: value for name, value in values.items() if name.endswith("_en") and name[:-3] in values}}
    shown = _Shown({name: format_value(value, language) for name, value in values.items()})
    return template.format_map(shown)


class DesignError(GeoblenderError):
    """Error del diseño para el usuario: ``code`` del catálogo, ``msgid``, ``values`` (JSON, para
    el registro y para mostrarlo en otro idioma con :func:`render`), el objeto, el campo y el valor
    (``GeoblenderError``) y ``text`` en español, que es también ``str(error)`` y ``message``. El
    valor es el marcador ``{value}`` del texto y el campo, ``{field}``. Un código de aviso o de
    nota no es un error: :class:`ValueError`.

    ``notes`` (spec 014, T47): las notas que acompañan al error, cada una el código de una nota
    del catálogo y sus valores (JSON, como ``values``), que van detrás de su texto, una frase cada
    una (las partes de lo movido en las zonas a conservar, RF-014-08); :meth:`text_in` da el texto
    entero en un idioma. Una nota que no es una nota: :class:`ValueError`."""

    def __init__(
        self,
        code: str,
        /,
        *,
        obj: str,
        field: str,
        value: object = None,
        notes: Sequence[tuple[str, Mapping[str, object]]] = (),
        **values: object,
    ) -> None:
        message = lookup(code)
        if message.severity != "error":
            raise ValueError(f"«{code}» es un {message.severity}, no un error: no se lanza")
        for note, _values in notes:
            found = lookup(note)
            if found.severity != "note":
                raise ValueError(f"«{note}» es un {found.severity}, no una nota: no acompaña a "
                                 "un error")
        shown = {"field": field, "value": value, **values}
        self.msgid = message.msgid
        self.values: dict[str, JsonScalar] = {k: json_value(v) for k, v in shown.items()}
        self.notes: tuple[tuple[str, dict[str, JsonScalar]], ...] = tuple(
            (note, {k: json_value(v) for k, v in note_values.items()})
            for note, note_values in notes)
        self.text = " ".join((render(code, **shown),
                              *(render(note, **note_values) for note, note_values in notes)))
        super().__init__(code, self.text, obj=obj, field=field, value=value,
                         context=self.values)
        self.args = (self.text,)

    def text_in(self, language: str = "es", *, field: str | None = None, overrides: Mapping[str, object] | None = None) -> str:
        """El texto del error en ``language`` (``"es"`` o ``"en"``) con sus notas detrás, de sus
        valores en JSON (:func:`render`). ``field``: el nombre que se enseña en lugar de la clave
        del campo (T40i: el de su etiqueta, para que la interfaz no escriba una clave interna);
        ``overrides``: los demás valores como los lee la persona (spec 031, T46: la capa por su
        nombre y un área con sus miles)."""
        shown = {**self.values, **(overrides or {}), **({} if field is None else {"field": field})}
        return " ".join((render(self.code, language=language, **shown),
                         *(render(note, language=language, **values)
                           for note, values in self.notes)))


class _Shown(dict[str, str]):
    """Valores ya presentados; el que falta se ve como «?» (nunca el marcador ``{…}``)."""

    def __missing__(self, key: str) -> str:
        return MISSING_VALUE
