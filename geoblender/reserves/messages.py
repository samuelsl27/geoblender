# SPDX-License-Identifier: GPL-3.0-or-later
"""Mensajes de la cubicación (spec 011; plan 011 §5.1, §5.4 y §5.5; constitución,
principio 10).

Cada rechazo, aviso o nota que ``reserves`` puede mostrar tiene un **código** estable en
inglés con el prefijo ``res.`` (``"res.surfaces_mismatch"``), un ``msgid`` en inglés (también
su versión inglesa) y su texto en español, con marcadores de ``str.format`` con nombre en
inglés, los mismos en los dos. El texto nombra el objeto (la superficie, la capa, el
polígono, la unidad) y el valor, y dice qué hacer; el marcador ``{value}`` es siempre el valor
que se rechaza o se avisa (el ``value`` de :class:`ResError`).

- :class:`Message`: un mensaje del catálogo, con su gravedad (:data:`SEVERITIES`):
  ``"error"`` se lanza como :class:`ResError`; ``"warning"`` se informa (la cubicación sigue);
  ``"note"`` es un texto corto que acompaña a una fila de la tabla («sin densidad») o a un
  elemento de una lista (un polígono de ``res.domains_invalid``). :data:`CATALOG`, todos;
  :data:`MESSAGES`, por código.
- :data:`CATALOG_ES`: ``msgid`` → español, para ``core.i18n.install`` al registrar.
- :func:`render`: el texto de un código con sus valores, en español o en inglés.
- :class:`ResError`: el error para el usuario, con código, ``msgid``, valores (JSON), objeto,
  campo y valor (un ``GeoblenderError``).

Las cotas, las áreas y los volúmenes de un mensaje llegan ya escritos como texto
(``core.i18n.format_number``: coma decimal y espacio fino de miles); los demás números, como
números, y :func:`render` los escribe en el formato del idioma (:func:`gis.messages.format_value`).
Un detalle que compone quien lanza el error (la diferencia entre dos rejillas de
``gis.grid``), en español, como en la 006. Las tareas siguientes de la 011 añaden aquí los
códigos que necesiten.
"""

from __future__ import annotations

import string
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from ..core.errors import GeoblenderError
from ..core.i18n import LANGUAGES, THIN_SPACE
from ..gis.messages import MISSING_VALUE, JsonScalar, format_value, json_value

__all__ = [
    "CATALOG",
    "CATALOG_ES",
    "MESSAGES",
    "SEVERITIES",
    "Fixed",
    "Message",
    "Named",
    "ResError",
    "lookup",
    "render",
]

SEVERITIES = ("error", "warning", "note")
"""Las gravedades de un mensaje: se lanza, se informa o acompaña a una fila o a una lista."""

_MATERIALS_EN = "Volumetrics ▸ Materials and densities…"
_MATERIALS_ES = "Cubicación ▸ Materiales y densidades…"
_PLAN_EN = "Planning ▸ Advances plan…"
_PLAN_ES = "Planificación ▸ Plan de avances…"
_BALPLAN_EN = "Reclamation ▸ Fills and waste dumps ▸ Fill manager…"
_BALPLAN_ES = "Restauración ▸ Rellenos y escombreras ▸ Gestor de rellenos…"


@dataclass(frozen=True, slots=True)
class Message:
    """Un mensaje del catálogo: código ``res.*``, ``msgid`` en inglés, texto en español y
    gravedad (una de :data:`SEVERITIES`)."""

    code: str
    msgid: str
    es: str
    severity: str = "error"


CATALOG: tuple[Message, ...] = (
    # Las superficies y su compatibilidad (A1; RF-011-02, RF-011-03) ------------------------
    Message(
        "res.surfaces_mismatch",
        "«{surface}» and «{other}» cannot be measured against each other: {detail}. Bring the "
        "surface to the project grid (Topography ▸ Project grid from a DTM…).",
        "No se pueden cubicar «{surface}» y «{other}»: {detail}. Lleve la superficie a la "
        "rejilla del proyecto (Topografía ▸ Rejilla de proyecto desde un MDT…).",
    ),
    Message(
        "res.surface_other_version",
        "«{surface}» belongs to version {version}, which is neither the active version "
        "({active}) nor the one it starts from: choose a surface of the project, of the "
        "active version or frozen in the revision it starts from.",
        "«{surface}» es de la versión {version}, que no es la activa ({active}) ni aquella de "
        "la que parte: elija una superficie del proyecto, de la versión activa o congelada en "
        "la revisión de la que parte.",
    ),
    Message(
        "res.surface_is_tin",
        "«{surface}» is a TIN: bring it to the grid first (Topography ▸ DTM ⇄ TIN…); a "
        "volumetric computation does not resample any surface.",
        "«{surface}» es un TIN: llévelo antes a la rejilla (Topografía ▸ MDT ⇄ TIN…); una "
        "cubicación no remuestrea ninguna superficie.",
    ),
    Message(
        "res.surfaces_no_grid",
        "«{surface}» and «{other}» are both constant elevations: at least one of the two "
        "surfaces has to be a grid of the project, whose cells are measured.",
        "«{surface}» y «{other}» son las dos cotas constantes: al menos una de las dos "
        "superficies ha de ser una rejilla del proyecto, cuyas celdas se cubican.",
    ),
    # Una banda: totales (A2; RF-011-01, §8 de la spec) -------------------------------------
    Message(
        "res.same_surface",
        "«{surface}» is both the starting and the final surface: every volume is zero.",
        "«{surface}» es a la vez la superficie de partida y la final: todos los volúmenes son "
        "cero.",
        "warning",
    ),
    Message(
        "res.no_common_cells",
        "No common cells with data: «{start}» and «{final}» have no cell with data in both "
        "(inside the scope, if there is one); nothing has been computed.",
        "Sin celdas comunes con dato: «{start}» y «{final}» no tienen ninguna celda con dato "
        "en las dos (dentro del ámbito, si lo hay); no se ha cubicado nada.",
    ),
    # Bancos (A4; RF-011-09, RF-008-03) ------------------------------------------------------
    Message(
        "res.bench_height_range",
        "Bench height: {value} m is outside its range {range}.",
        "Altura de banco: {value} m está fuera de su rango {range}.",
    ),
    Message(
        "res.bench_levels_not_increasing",
        "List of bench elevations: {value} comes after {previous} and is not greater; write "
        "the elevations in increasing order, without repeats.",
        "Lista de cotas de los bancos: {value} va después de {previous} y no es mayor; "
        "escriba las cotas en orden creciente, sin repetir.",
    ),
    Message(
        "res.bench_value_not_number",
        "{label}: «{value}» is not a number of metres; write it with digits and a decimal "
        "comma or point.",
        "{label}: «{value}» no es un número de metros; escríbalo con cifras y coma o punto "
        "decimal.",
    ),
    Message(
        "res.bench_value_missing",
        "{label}: the value is missing; write the bench height and the anchor elevation (m), "
        "or a list of elevations.",
        "{label}: falta el valor; escriba la altura de banco y la cota de anclaje (m), o una "
        "lista de cotas.",
    ),
    Message(
        "res.bench_levels_too_few",
        "List of bench elevations: «{value}» has fewer than two elevations; write at least "
        "two, separated by «;».",
        "Lista de cotas de los bancos: «{value}» tiene menos de dos cotas; escriba al menos "
        "dos, separadas por «;».",
    ),
    Message(
        "res.bench_both_ways",
        "Benches: write either the bench height and the anchor elevation or a list of "
        "elevations, not both.",
        "Bancos: escriba la altura de banco y la cota de anclaje o una lista de cotas, no las "
        "dos cosas.",
    ),
    # Dominios (A6; RF-011-07, RF-011-08) ----------------------------------------------------
    Message(
        "res.domains_invalid",
        "Domain layer «{layer}» cannot be used to split by «{attribute}»: {problems}. Correct "
        "it and import it again; nothing has been computed.",
        "La capa de dominios «{layer}» no sirve para repartir por «{attribute}»: {problems}. "
        "Corríjala y vuelva a importarla; no se ha cubicado nada.",
    ),
    Message(
        "res.scope_references_mismatch",
        "The scope layer «{layer}» is in {value}, not in the CRS of the project ({expected}): "
        "import it in the CRS of the project; nothing has been computed.",
        "La capa del ámbito «{layer}» está en {value}, no en el CRS del proyecto ({expected}): "
        "impórtela en el CRS del proyecto; no se ha cubicado nada.",
    ),
    Message(
        "res.domains_references_mismatch",
        "The domain layer «{layer}» is in {value}, not in the CRS of the project ({expected}): "
        "import it in the CRS of the project; nothing has been computed.",
        "La capa de dominios «{layer}» está en {value}, no en el CRS del proyecto "
        "({expected}): impórtela en el CRS del proyecto; no se ha cubicado nada.",
    ),
    Message(
        "res.domain_self_intersecting",
        "polygon {fid} («{domain}») intersects itself",
        "el polígono {fid} («{domain}») se corta a sí mismo",
        "note",
    ),
    Message(
        "res.domain_no_area",
        "polygon {fid} («{domain}») has no area",
        "el polígono {fid} («{domain}») no tiene área",
        "note",
    ),
    Message(
        "res.domain_hole_outside",
        "polygon {fid} («{domain}») has a hole outside its outer ring or inside another hole",
        "el polígono {fid} («{domain}») tiene un hueco fuera de su contorno o dentro de otro "
        "hueco",
        "note",
    ),
    Message(
        "res.domain_value_empty",
        "polygon {fid} has an empty «{attribute}»",
        "el polígono {fid} tiene vacío el campo «{attribute}»",
        "note",
    ),
    Message(
        "res.domain_overlap",
        "polygons {fid} («{domain}») and {other_fid} («{other_domain}») overlap over {area} m²",
        "los polígonos {fid} («{domain}») y {other_fid} («{other_domain}») se solapan en "
        "{area} m²",
        "note",
    ),
    # El ámbito (RF-011-01, con la regla de RF-011-08; T37) ------------------------------------
    Message(
        "res.scope_invalid",
        "Layer «{layer}» cannot be used as the scope: {problems}. Correct it and import it "
        "again; nothing has been computed.",
        "La capa «{layer}» no sirve de ámbito: {problems}. Corríjala y vuelva a importarla; no "
        "se ha cubicado nada.",
    ),
    Message(
        "res.scope_self_intersecting",
        "polygon {fid} intersects itself",
        "el polígono {fid} se corta a sí mismo",
        "note",
    ),
    Message(
        "res.scope_no_area",
        "polygon {fid} has no area",
        "el polígono {fid} no tiene área",
        "note",
    ),
    Message(
        "res.scope_hole_outside",
        "polygon {fid} has a hole outside its outer ring or inside another hole",
        "el polígono {fid} tiene un hueco fuera de su contorno o dentro de otro hueco",
        "note",
    ),
    Message(
        "res.scope_overlap",
        "polygons {fid} and {other_fid} overlap over {area} m²",
        "los polígonos {fid} y {other_fid} se solapan en {area} m²",
        "note",
    ),
    # La columna de materiales (RF-011-11; D-18, D-23, D-24) ----------------------------------
    Message(
        "res.materials_invalid",
        "The material column is not valid: {problems}. Correct it in "
        f"{_MATERIALS_EN}.",
        f"La columna de materiales no es válida: {{problems}}. Corríjala en {_MATERIALS_ES}.",
    ),
    Message("res.materials_empty", "the column has no unit",
            "la columna no tiene ninguna unidad", "note"),
    Message("res.unit_name_empty", "«{unit}» has no name", "«{unit}» no tiene nombre", "note"),
    Message(
        "res.unit_code_invalid",
        "«{unit}» has the code «{code}», which is not valid (lower-case letters without "
        "accents, digits and «_», starting with a letter)",
        "«{unit}» tiene el código «{code}», que no vale (minúsculas sin tilde, cifras y «_», "
        "empezando por una letra)",
        "note",
    ),
    Message(
        "res.unit_code_repeated",
        "«{unit}» repeats the code «{code}» of another element of the column",
        "«{unit}» repite el código «{code}» de otro elemento de la columna",
        "note",
    ),
    Message(
        "res.unit_base_missing",
        "«{unit}» has no base surface: only the last unit has none",
        "«{unit}» no tiene superficie de base: solo la última unidad va sin base",
        "note",
    ),
    Message(
        "res.unit_last_with_base",
        "«{unit}» is the last unit and has no base: it reaches down to the final surface",
        "«{unit}» es la última unidad y va sin base: llega hasta la superficie final",
        "note",
    ),
    Message(
        "res.unit_last_anthropic",
        "«{unit}» is anthropic and cannot be the last unit, which has no base",
        "«{unit}» es antrópica y no puede ser la última unidad, que va sin base",
        "note",
    ),
    Message(
        "res.unit_thickness_missing",
        "«{unit}» is anthropic and has no thickness grid",
        "«{unit}» es antrópica y no tiene rejilla de espesores",
        "note",
    ),
    Message(
        "res.unit_components_missing",
        "«{unit}» is compound and has no components",
        "«{unit}» es compuesta y no tiene componentes",
        "note",
    ),
    Message(
        "res.unit_role_missing",
        "«{unit}» is neither useful nor waste: choose its role",
        "«{unit}» no es útil ni estéril: elija su papel",
        "note",
    ),
    # Unidades de la columna de materiales (A7; RF-011-12 a RF-011-14) -----------------------
    Message(
        "res.thickness_negative",
        "Thickness grid «{surface}» of unit «{unit}» has negative thicknesses (the smallest, "
        "{value} m): a thickness is 0 m or more; correct it and compute again.",
        "La rejilla de espesores «{surface}» de la unidad «{unit}» tiene espesores negativos "
        "(el menor, {value} m): un espesor es de 0 m o más; corríjala y vuelva a cubicar.",
    ),
    Message(
        "res.materials_missing",
        "The project has no material column to split the cut by units: define the materials "
        f"first ({_MATERIALS_EN}).",
        "El proyecto no tiene columna de materiales para repartir el desmonte por unidades: "
        f"defina antes los materiales ({_MATERIALS_ES}).",
    ),
    # Toneladas y relaciones (A8, A9; RF-011-15 a RF-011-18) --------------------------------
    Message(
        "res.percent_sum",
        "The percentages of the components of «{unit}» add up to {value} %, not 100 % (to two "
        f"decimals): correct them in {_MATERIALS_EN}; nothing has been computed.",
        "Los porcentajes de los componentes de «{unit}» suman {value} %, no 100 % (con dos "
        f"decimales): corríjalos en {_MATERIALS_ES}; no se ha calculado nada.",
    ),
    Message(
        "res.density_missing",
        "«{unit}» has volume and lacks parameter «{value}»: it has no tonnes and the "
        f"computation has no total tonnes (declare it in {_MATERIALS_EN}).",
        "«{unit}» tiene volumen y le falta el parámetro «{value}»: sale sin toneladas y la "
        f"cubicación, sin total de toneladas (declárelo en {_MATERIALS_ES}).",
        "warning",
    ),
    Message("res.note_no_density", "no density", "sin densidad", "note"),
    Message("res.note_no_swell", "no K", "sin K", "note"),
    Message("res.note_no_useful", "no useful material", "sin material útil", "note"),
    # Momentos de extracción (A13; RF-011-19) -------------------------------------------------
    Message(
        "res.stages_mismatch",
        "{quantity}: the sum of the stages ({sum} m³) differs from the direct computation "
        "«{direct}» ({direct_volume} m³) by {difference} m³ ({value} %), more than the "
        "tolerance of {tolerance} %; no figure has been adjusted.",
        "{quantity}: la suma de los momentos ({sum} m³) difiere de la cubicación directa "
        "«{direct}» ({direct_volume} m³) en {difference} m³ ({value} %), más que la tolerancia "
        "de {tolerance} %; no se ha ajustado ninguna cifra.",
        "warning",
    ),
    Message(
        "res.stages_materials_differ",
        "«{name}» does not use the same material column as «{direct}»: their units are not "
        "comparable.",
        "«{name}» no usa la misma columna de materiales que «{direct}»: sus unidades no son "
        "comparables.",
        "warning",
    ),
    Message("res.note_stages_no_direct", "no volume in the direct computation",
            "sin volumen en la cubicación directa", "note"),
    Message("res.note_stages_over_tolerance", "above the tolerance", "más que la tolerancia",
            "note"),
    # Factor combinado (A14; D-4 de la spec, D-34) ------------------------------------------
    Message(
        "res.note_no_scale_factor",
        "Combined factor: not available",
        "Factor combinado: no disponible",
        "note",
    ),
    # Exportar (D-29; RF-011-24, RF-011-05) --------------------------------------------------
    Message(
        "res.cubication_unknown",
        "There is no cubication «{value}» in {version}: compute it first (Volumetrics ▸ "
        "Volume between two surfaces…); nothing has been written.",
        "No hay ninguna cubicación «{value}» en {version}: cubíquela antes (Cubicación ▸ "
        "Cubicar entre dos superficies…); no se ha escrito nada.",
    ),
    Message(
        "res.difference_unknown",
        "There is no difference grid «{value}» in {version}; nothing has been written.",
        "No hay ninguna rejilla de diferencias «{value}» en {version}; no se ha escrito nada.",
    ),
    Message(
        "res.export_balance_unknown",
        "The version {version} has no balance «{value}» to export: create it first; nothing has been written.",
        "La versión {version} no tiene el balance «{value}» para exportar: créelo antes; no se ha escrito nada.",
    ),
    Message(
        "res.export_read_only_project",
        "The project «{project}» is open read-only: export «{value}» outside the project; "
        "nothing has been written.",
        "El proyecto «{project}» está abierto en solo lectura: exporte «{value}» fuera del "
        "proyecto; no se ha escrito nada.",
    ),
    # Congelar con lo que no cumple (spec 012, RF-012-25; D-29) -----------------------------
    Message(
        "res.freeze_fails",
        "The check «{check}» does not comply in the final surface «{final}»: {zones}.",
        "La verificación «{check}» no cumple en la final «{final}»: {zones}.",
        "note",
    ),
    Message(
        "res.freeze_stale",
        "The check «{check}» is stale: something it uses has changed and it has to be run "
        "again.",
        "La verificación «{check}» está obsoleta: cambió algo de lo que usa y hay que repetirla.",
        "note",
    ),
    Message(
        "res.freeze_pending",
        "The check «{check}» was run with the search for untouchables pending in {sectors}.",
        "La verificación «{check}» se hizo con la búsqueda de intocables pendiente en "
        "{sectors}.",
        "note",
    ),
    Message(
        "res.freeze_unreadable",
        "The table of the check «{check}» could not be read: it is not known whether it "
        "complies.",
        "No se ha podido leer la tabla de la verificación «{check}»: no se sabe si cumple.",
        "note",
    ),
    Message(
        "res.freeze_surface_unchecked",
        "«{surface}» is a design surface without an up-to-date check: no current check "
        "includes it.",
        "«{surface}» es una superficie de diseño sin verificación al día: ninguna verificación "
        "vigente la incluye.",
        "note",
    ),
    Message("res.freeze_cut", "{zone}: {volume} m³ of cut", "{zone}: {volume} m³ de corte",
            "note"),
    Message("res.freeze_fill", "{zone}: {volume} m³ of fill", "{zone}: {volume} m³ de relleno",
            "note"),
    Message("res.freeze_any", "{zone}: {volume} m³ moved", "{zone}: {volume} m³ de movimiento",
            "note"),
    Message("res.freeze_cut_terrain", "{zone}: {volume} m³ of terrain cut",
            "{zone}: {volume} m³ de corte de terreno", "note"),
    Message("res.freeze_access", "{zone}: not communicated by the accessibility",
            "{zone}: sin comunicar por la accesibilidad", "note"),
    Message("res.freeze_zone_outside_perimeter", "outside the action perimeter",
            "fuera del perímetro de actuación", "note"),
    Message("res.freeze_zone_outside_legal", "outside the legal limit",
            "fuera del límite legal", "note"),
    Message("res.freeze_zone_inner", "«{zone}» (inward band)", "«{zone}» (banda hacia dentro)",
            "note"),
    # La base de los acopios en la verificación (spec 016, T30; RF-012-30, RF-012-31) -----------
    Message(
        "res.verify_base_used",
        "Stockpile base: detection {detection} «{name}» ({material})",
        "Base de acopios: detección {detection} «{name}» ({material})",
        "note",
    ),
    Message(
        "res.verify_base_stale",
        "The stockpile detection {detection} «{name}» is not used as a base: it is stale ({cause}); recompute it and "
        "verify again. All the cut counts as terrain cut.",
        "La detección de acopios {detection} «{name}» no se usa como base: está obsoleta ({cause}); recalcúlela y "
        "verifique otra vez. Todo el corte cuenta como corte de terreno.",
        "warning",
    ),
    Message(
        "res.verify_base_other_surface",
        "The stockpile detection {detection} «{name}» is not used as a base: it was made on «{surface}», not on the "
        "start surface «{start}». All the cut counts as terrain cut.",
        "La detección de acopios {detection} «{name}» no se usa como base: se hizo sobre «{surface}», no sobre la "
        "superficie de partida «{start}». Todo el corte cuenta como corte de terreno.",
        "warning",
    ),
    # La accesibilidad de las pistas en la verificación (spec 017, T18; RF-012-22, RF-012-24; DIFF-017) -----------
    Message(
        "res.verify_access_used",
        "Accessibility of «{final}»: {code} «{name}»",
        "Accesibilidad de «{final}»: {code} «{name}»",
        "note",
    ),
    Message(
        "res.verify_access_stale",
        "The accessibility {code} «{name}» is not used for «{final}»: it is stale ({cause}); recompute it and verify "
        "again. The zones that require access are left unchecked.",
        "La accesibilidad {code} «{name}» no se usa para «{final}»: está obsoleta ({cause}); recalcúlela y "
        "verifique otra vez. Las zonas «requiere acceso» quedan sin comprobar.",
        "warning",
    ),
    Message(
        "res.verify_access_other_surface",
        "The accessibility {code} «{name}» is not used: it was made on «{surface}», which is none of the final "
        "surfaces of the check.",
        "La accesibilidad {code} «{name}» no se usa: se hizo sobre «{surface}», que no es ninguna de las "
        "superficies finales de la verificación.",
        "warning",
    ),
    # Las fases (spec 022, T03; RF-022-01 a 07; plan 022 §5.4 A1 a A6, UI-09) ---------------------------------------
    Message(
        "res.phase_mark_outside",
        "The mark «{mark}» of the layer «{layer}» lies outside the enclosure ({value} m² inside): it is ignored. Check the "
        "layer or choose another enclosure.",
        "La marca «{mark}» de la capa «{layer}» queda fuera del recinto ({value} m² dentro): se ignora. Revise la capa o "
        "elija otro recinto.",
        "warning",
    ),
    Message(
        "res.phase_mark_empty",
        "The mark «{mark}» of the layer «{layer}» covers no cell of the grid of {value} m: it is ignored. Use a smaller "
        "step or draw a larger mark.",
        "La marca «{mark}» de la capa «{layer}» no cubre ninguna celda de la malla de {value} m: se ignora. Use un paso "
        "menor o dibuje una marca mayor.",
        "warning",
    ),
    Message(
        "res.phase_unassigned",
        "{value} m² of the enclosure around {place} belong to no phase and no phase has the role «rest»; the partition is "
        "not created. Give the role «rest» to a phase or enlarge the dilation or the extension.",
        "{value} m² del recinto en torno a {place} no son de ninguna fase y ninguna tiene el papel «resto»; no se crea la "
        "partición. Dé el papel «resto» a una fase o aumente la dilatación o la extensión.",
    ),
    Message(
        "res.phase_rest_many",
        "{value} phases have the role «rest» ({phases}): only one can. Keep it in one phase.",
        "{value} fases tienen el papel «resto» ({phases}): solo una puede tenerlo. Déjelo en una fase.",
    ),
    Message(
        "res.phase_sliver",
        "The phase «{phase}» leaves a sliver of {value} m² and {width} m wide around {place}, below the minimum: it is not "
        "assigned and the partition is not created. Change the marks or the minimum area or width.",
        "La fase «{phase}» deja una astilla de {value} m² y {width} m de ancho en torno a {place}, por debajo del mínimo: "
        "no se asigna y no se crea la partición. Cambie las marcas o el área o el ancho mínimos.",
    ),
    Message(
        "res.phase_gap",
        "Gap of {value} m² around {place} between the phases {phases}. Repair the layer or leave it as it is.",
        "Hueco de {value} m² en torno a {place} entre las fases {phases}. Repare la capa o déjelo como está.",
        "warning",
    ),
    Message(
        "res.phase_overlap",
        "Overlap of {value} m² around {place} between the phases «{phase}» and «{other}». Repair the layer or leave it as it "
        "is.",
        "Solape de {value} m² en torno a {place} entre las fases «{phase}» y «{other}». Repare la capa o déjelo como está.",
        "warning",
    ),
    Message(
        "res.phase_outside_enclosure",
        "The phase «{phase}» goes out of the enclosure by {value} m² around {place}. Repair the layer or choose another "
        "enclosure.",
        "La fase «{phase}» se sale del recinto {value} m² en torno a {place}. Repare la capa o elija otro recinto.",
        "warning",
    ),
    Message(
        "res.phase_invalid",
        "The polygon of the phase «{phase}» is not valid ({value}). Repair it in its layer or with Repair phases.",
        "El polígono de la fase «{phase}» no es válido ({value}). Repárelo en su capa o con «Reparar fases».",
        "warning",
    ),
    Message(
        "res.phase_area_stale",
        "The field «{field}» of the phase «{phase}» says {value} m² and its geometry, {actual} m²: they differ by more than "
        "{tolerance} m². The report uses the geometry; update the field.",
        "El campo «{field}» de la fase «{phase}» dice {value} m² y su geometría, {actual} m²: difieren en más de "
        "{tolerance} m². El informe usa la geometría; actualice el campo.",
        "warning",
    ),
    Message(
        "res.phase_vanishes",
        "Simplifying the boundaries with {value} m would make the phase «{phase}» disappear. Use a smaller tolerance.",
        "Simplificar las fronteras con {value} m haría desaparecer la fase «{phase}». Use una tolerancia menor.",
    ),
    Message(
        "res.phase_simplify_crossing",
        "Simplifying the boundaries with {value} m leaves crossed boundaries around the phase «{phase}» even after halving "
        "the tolerance {times} times. Use a smaller tolerance.",
        "Simplificar las fronteras con {value} m deja fronteras cruzadas en torno a la fase «{phase}» aun dividiendo la "
        "tolerancia por 2 {times} veces. Use una tolerancia menor.",
    ),
    Message(
        "res.phase_crs_mismatch",
        "The layer «{layer}» is in {value}, not in the project CRS {project}. Reproject it before defining the phases.",
        "La capa «{layer}» está en {value}, no en el CRS del proyecto {project}. Reproyéctela antes de definir las fases.",
    ),
    Message(
        "res.phase_field_missing",
        "The layer «{layer}» has no field «{value}». Choose another field.",
        "La capa «{layer}» no tiene el campo «{value}». Elija otro campo.",
    ),
    Message(
        "res.phase_rule_coordinate",
        "The rule «{field}» is a coordinate ({value}): the rules of the phases never have a written coordinate. Draw the "
        "area on a layer and mark it.",
        "La regla «{field}» es una coordenada ({value}): las reglas de las fases no admiten una coordenada escrita. Dibuje "
        "el área en una capa y márquela.",
    ),
    Message(
        "res.phase_param_missing",
        "The rule «{value}» of the partition «{partition}» has no value. Write it in Parameters; there is no "
        "default.",
        "La regla «{value}» de la partición «{partition}» no tiene valor. Escríbalo en Parámetros; no hay valor "
        "por defecto.",
    ),
    Message(
        "res.phase_name_duplicate",
        "Two phases are named «{value}». Give each phase its own name.",
        "Dos fases se llaman «{value}». Dé a cada fase su propio nombre.",
    ),
    # Lo que se lee de las capas de las fases (spec 022, T26; RF-022-01, 04, 05; UI-09) ---------------------------
    Message(
        "res.phase_layer_empty",
        "The layer «{layer}» has {value} features: there is nothing to partition. Choose a layer with at least one.",
        "La capa «{layer}» tiene {value} entidades: no hay nada que repartir. Elija una capa con alguna.",
    ),
    Message(
        "res.phase_layer_kind",
        "The layer «{layer}» holds {value} geometries and the phases need polygons here. Choose a polygon layer.",
        "La capa «{layer}» tiene geometrías de tipo «{value}» y aquí las fases necesitan polígonos. Elija una capa de polígonos.",
    ),
    Message(
        "res.phase_enclosure_missing",
        "The version {value} has no action perimeter or legal limit compiled to use as the enclosure. Compile the masks or "
        "choose a polygon layer as the enclosure.",
        "La versión {value} no tiene perímetro de actuación ni límite legal compilados para usar de recinto. Compile las "
        "máscaras o elija una capa de polígonos como recinto.",
    ),
    Message(
        "res.phase_mark_invalid",
        "The feature «{mark}» (number {fid}) of the layer «{layer}» has no valid value in the field «{field}» ({value}). "
        "Correct it in the layer.",
        "La entidad «{mark}» (número {fid}) de la capa «{layer}» no tiene un valor válido en el campo «{field}» ({value}). "
        "Corríjalo en la capa.",
    ),
    Message(
        "res.phase_mark_multipart",
        "The feature «{mark}» (number {fid}) of the layer «{layer}» has {value} polygon parts: a mark is a single polygon. "
        "Split it into one feature per polygon, each with its own name.",
        "La entidad «{mark}» (número {fid}) de la capa «{layer}» tiene {value} partes poligonales: una marca es un solo "
        "polígono. Pártala en una entidad por polígono, cada una con su nombre.",
    ),
    # Crear las fases (spec 022, T27; RF-022-01, 25; UI-09) -------------------------------------------------------
    Message(
        "res.phase_not_creatable",
        "The partition «{partition}» cannot be created ({value} findings prevent it, or it is only a check). Correct the "
        "findings and calculate again.",
        "La partición «{partition}» no se puede crear ({value} hallazgos lo impiden, o solo es una comprobación). Corrija "
        "los hallazgos y calcule de nuevo.",
    ),
    Message(
        "res.phase_code_taken",
        "The version {version} already has a partition with the code «{value}». Its code never changes and is not reused: "
        "take the next one ({next}).",
        "La versión {version} ya tiene una partición con el código «{value}». Su código no cambia nunca ni se reutiliza: "
        "tome el siguiente ({next}).",
    ),
    Message(
        "res.phase_rule_in_version",
        "The rule «{value}» is already {stored} {unit} in this version and you wrote {wanted} {unit}: change it in Parameters or leave "
        "the field empty.",
        "La regla «{value}» ya vale {stored} {unit} en esta versión y ha escrito {wanted} {unit}: cámbiela en Parámetros o deje "
        "el campo vacío.",
    ),
    Message(
        "res.phase_rule_in_project",
        "The rule «{value}» is already {stored} {unit} in the project and you wrote {wanted} {unit}: change it in Parameters or leave "
        "the field empty.",
        "La regla «{value}» ya vale {stored} {unit} en el proyecto y ha escrito {wanted} {unit}: cámbiela en Parámetros o deje "
        "el campo vacío.",
    ),
    Message(
        "res.phase_param_changed",
        "The rule «{value}» changed between calculating and creating: it was {was} and is now {now}. Calculate again.",
        "La regla «{value}» cambió entre calcular y crear: era {was} y ahora es {now}. Calcule de nuevo.",
    ),
    Message(
        "res.phase_input_changed",
        "The layer «{value}» changed between calculating and creating. Calculate again so that the partition is that of the "
        "layer as it is now.",
        "La capa «{value}» cambió entre calcular y crear. Calcule de nuevo para que la partición sea la de la capa tal como "
        "está ahora.",
    ),
    # Los avances (spec 022, T03; RF-022-08 a 24; plan 022 §5.4 A7 a A14, UI-09) -----------------------------------
    Message(
        "res.advance_share_sum",
        "In the period «{period}» the shares of the fronts add up to {value} %, not 100 %. Correct them in the plan.",
        "En el periodo «{period}» los repartos de los frentes suman {value} %, no 100 %. Corríjalos en el plan.",
    ),
    Message(
        "res.advance_rest_negative",
        "The period «{period}» (the rest) would have a negative target ({value} {unit}): the previous periods already pass "
        "the total. Lower their targets.",
        "El periodo «{period}» (el resto) tendría un objetivo negativo ({value} {unit}): los anteriores ya pasan del "
        "total. Baje sus objetivos.",
    ),
    Message(
        "res.advance_domains_overlap",
        "The fronts «{front}» and «{other}» share the phase «{value}»: the domains of the fronts cannot overlap. Give "
        "each phase to one front.",
        "Los frentes «{front}» y «{other}» comparten la fase «{value}»: los dominios de los frentes no pueden solaparse. "
        "Dé cada fase a un solo frente.",
    ),
    Message(
        "res.advance_domain_exhausted",
        "The front «{front}» exhausts its domain in the period «{period}»: it can reach {reachable} {unit} and the target "
        "is {value} {unit}; nothing is created. Enlarge the domain, lower the target or change the front.",
        "El frente «{front}» agota su dominio en el periodo «{period}»: puede alcanzar {reachable} {unit} y el objetivo "
        "es {value} {unit}; no se crea nada. Amplíe el dominio, baje el objetivo o cambie el frente.",
    ),
    Message(
        "res.advance_jump",
        "The front «{front}» in the period «{period}» jumps a whole bench ({value} {unit}) between two positions and "
        "misses the target by {diff} {unit}; nothing is created. Widen the tolerance or change the front.",
        "El frente «{front}» en el periodo «{period}» salta un banco entero ({value} {unit}) entre dos posiciones y se "
        "queda a {diff} {unit} del objetivo; no se crea nada. Amplíe la tolerancia o cambie el frente.",
    ),
    Message(
        "res.advance_density_missing",
        "The unit «{value}» has no density: the tonnes of the plan cannot be computed. Declare it in Volumetrics ▸ "
        "Materials and densities…, or calibrate in m³.",
        "La unidad «{value}» no tiene densidad: no se pueden calcular las toneladas del plan. Decláresela en Cubicación "
        "▸ Materiales y densidades…, o calibre en m³.",
    ),
    Message(
        "res.advance_column_missing",
        "The plan «{plan}» calibrates in {value} and the project has no column of materials. Define it in Volumetrics ▸ "
        "Materials and densities…, or calibrate in m³.",
        "El plan «{plan}» calibra en {value} y el proyecto no tiene columna de materiales. Defínala en Cubicación ▸ "
        "Materiales y densidades…, o calibre en m³.",
    ),
    Message(
        "res.advance_loose_useful",
        "The useful unit «{value}» is loose (not in situ): a front excavates in situ material. Mark it as in situ or take "
        "it out of the column.",
        "La unidad útil «{value}» es suelta (no in situ): un frente excava material in situ. Márquela como in situ o "
        "quítela de la columna.",
    ),
    Message(
        "res.advance_param_missing",
        "The plan «{plan}» has no value for: {names}. There is no default value.",
        "El plan «{plan}» no tiene valor para: {names}. No hay valor por defecto.",
    ),
    Message(
        "res.advance_start_missing",
        "The front «{front}» has no start line or point in the layer «{value}». Draw it in the layer or choose another start layer in " + _PLAN_EN + " ▸ Fronts ▸ Edit…",
        "El frente «{front}» no tiene línea ni punto de arranque en la capa «{value}». Dibújelo en la capa o elija otra capa de arranque en " + _PLAN_ES + " ▸ Frentes ▸ Editar…",
    ),
    Message(
        "res.advance_start_value",
        "No line or point of the layer «{layer}» has the value «{value}» in its field «{field}», the code of the front (its name, «{name}», also works); the layer has the values {values}. "
        "Write that value in the layer, or give the front the name the layer already has, in " + _PLAN_EN + " ▸ Fronts ▸ Edit… (its code does not change).",
        "Ninguna línea ni punto de la capa «{layer}» tiene en su campo «{field}» el valor «{value}», el código del frente (también vale su nombre, «{name}»); la capa tiene los valores {values}. "
        "Escriba ese valor en la capa, o póngale al frente el nombre que la capa ya tiene, en " + _PLAN_ES + " ▸ Frentes ▸ Editar… (su código no cambia).",
    ),
    Message(
        "res.advance_fixed_clipped",
        "The fixed contour of the advance «{advance}» leaves the domain or the pit by {value} m²: it is clipped to them; "
        "the layer does not change.",
        "El contorno fijado del avance «{advance}» se sale del dominio o de la corta {value} m²: se recorta a ellos; la "
        "capa no cambia.",
        "warning",
    ),
    Message(
        "res.advance_ramp_off_target",
        "The guided ramp «{ramp}» of the advance «{advance}» cuts {value} m³ more than the front: with it the advance reaches {reached} {unit} against a target of {target} {unit} "
        "({diff} %), outside the calibration tolerance of {tolerance} %; the front is not recalibrated: move the ramp to another advance or change the plan.",
        "La rampa por guía «{ramp}» del avance «{advance}» desmonta {value} m³ de más: con ella el avance alcanza {reached} {unit} frente a un objetivo de {target} {unit} "
        "({diff} %), fuera de la tolerancia de calibración del {tolerance} %; el frente no se recalibra: lleve la rampa a otro avance o cambie el plan.",
        "warning",
    ),
    Message(
        "res.advance_ramp_fill",
        "The guided ramp «{ramp}» of the advance «{advance}» runs on fill for {length} m, from {start} to {end} m of its axis, around {place}: {value} m³ above what "
        "supports it, more than the tolerance of {tolerance} m. Nothing is corrected: move its guide, change its mode or its levels.",
        "La rampa por guía «{ramp}» del avance «{advance}» va en terraplén {length} m, de {start} a {end} m de su eje, en torno a {place}: {value} m³ por encima de lo "
        "que la apoya, más que la tolerancia de {tolerance} m. No se corrige nada: mueva su guía, cambie su modo o sus cotas.",
        "warning",
    ),
    Message(
        "res.advance_ramp_berm_narrow",
        "The guided ramp «{ramp}» of the advance «{advance}» leaves the berm of the bench {bench} around {place} {value} m wide, narrower than the {berm} m of its "
        "profile. The berm is not changed: move the guide of the ramp or widen the berm.",
        "La rampa por guía «{ramp}» del avance «{advance}» deja la berma del banco {bench} en torno a {place} con {value} m de ancho, menos que los {berm} m de su "
        "perfil. No se cambia la berma: mueva la guía de la rampa o ensanche la berma.",
        "warning",
    ),
    Message(
        "res.advance_ramp_not_held",
        "The advance «{advance}» no longer has the guided ramp «{value}»: nothing is removed. Open the order again to see the ramps of the advances as they are now.",
        "El avance «{advance}» ya no tiene la rampa por guía «{value}»: no se quita nada. Vuelva a abrir la orden para ver las rampas de los avances como están ahora.",
        "error",
    ),
    Message(
        "res.advance_capacity_deficit",
        "In the period «{period}» the swollen waste, {waste} m³, passes the capacity of the fill and the dump, "
        "{capacity} m³: deficit of {value} m³. The plan can still be created.",
        "En el periodo «{period}» el estéril esponjado, {waste} m³, pasa de la capacidad del relleno y de la escombrera, "
        "{capacity} m³: déficit de {value} m³. El plan se puede crear igualmente.",
        "warning",
    ),
    Message(
        "res.advance_no_capacity",
        "The period «{period}» declares no fill or dump: capacity of 0 m³ for {value} m³ of swollen waste. Declare one "
        "in the plan.",
        "El periodo «{period}» no declara relleno ni escombrera: capacidad de 0 m³ para {value} m³ de estéril esponjado. "
        "Declare una en el plan.",
        "warning",
    ),
    Message(
        "res.advance_no_restored",
        "There is no restored surface ({value}): the advances have no progressive restoration. Choose one in the plan.",
        "No hay superficie restaurada ({value}): los avances no llevan restauración progresiva. Elija una en el plan.",
        "warning",
    ),
    Message(
        "res.advance_stages_diff",
        "For the phase «{phase}» the sum of the advances differs by {value} % ({diff} m³) from the direct cubication, "
        "above the tolerance of {tolerance} %. Nothing is adjusted; check the surfaces.",
        "En la fase «{phase}» la suma de los avances difiere un {value} % ({diff} m³) de la cubicación directa, por "
        "encima de la tolerancia del {tolerance} %. No se ajusta nada; revise las superficies.",
        "warning",
    ),
    Message(
        "res.advance_dig_outside",
        "Advance «{advance}»: {value} m² are dug below the final surface or outside the domain around {place} "
        "({volume} m³, up to {diff} m). Nothing is corrected.",
        "Avance «{advance}»: {value} m² se excavan por debajo de la superficie final o fuera del dominio en torno a "
        "{place} ({volume} m³, hasta {diff} m). No se corrige nada.",
        "warning",
    ),
    Message(
        "res.advance_mdt_rises",
        "Advance «{advance}»: the surface rises above the start surface up to {diff} m over {value} m² around {place} "
        "({volume} m³) with no fill or dump declared. Declare one or check the surfaces.",
        "Avance «{advance}»: la superficie sube sobre la de partida hasta {diff} m en {value} m² en torno a {place} "
        "({volume} m³) sin relleno ni escombrera declarados. Declare uno o revise las superficies.",
        "warning",
    ),
    Message(
        "res.advance_wall",
        "Advance «{advance}»: a wall around {place} is {value}° steep, more than the face of its profile ({face}°) plus the "
        "tolerance. It comes from a join between the front, the pit, the fill or the restoration.",
        "Avance «{advance}»: una pared en torno a {place} tiene {value}° de inclinación, más que la cara de su perfil "
        "({face}°) más la tolerancia. Viene de un cosido entre el frente, la corta, el relleno o la restauración.",
        "warning",
    ),
    Message(
        "res.advance_berm_narrow",
        "Advance «{advance}»: the berm at the elevation {elevation} m around {place} is {value} m wide, narrower than the "
        "{berm} m of its profile.",
        "Avance «{advance}»: la berma a la cota {elevation} m en torno a {place} tiene {value} m de ancho, menos que los "
        "{berm} m de su perfil.",
        "warning",
    ),
    Message(
        "res.advance_berm_unchecked",
        "The berm of {value} m of the profile of the front «{front}» measures less than 3 cells (of {cell} m): its width could not be checked "
        "in the advances. Use cells of {fine} m or less to check it.",
        "La berma de {value} m del perfil del frente «{front}» mide menos de 3 celdas (de {cell} m): no se ha podido comprobar su anchura "
        "en los avances. Use celdas de {fine} m o menos para comprobarla.",
        "warning",
    ),
    Message(
        "res.advance_bench_no_access",
        "Advance «{advance}»: the bench at the elevation {value} m around {place} has no stretch of berm connected to a "
        "road. Check the roads or the profile.",
        "Avance «{advance}»: el banco a la cota {value} m en torno a {place} no tiene ningún tramo de berma comunicado "
        "con una pista. Revise las pistas o el perfil.",
        "warning",
    ),
    Message(
        "res.advance_turn_on_fill",
        "Advance «{advance}»: the curve of radius {value} m around {place} is not larger than the turnaround radius "
        "({radius} m) and its section lies on a fill or a dump. Widen the curve or move the road.",
        "Avance «{advance}»: la curva de radio {value} m en torno a {place} no es mayor que el radio de revuelta "
        "({radius} m) y su sección queda sobre un relleno o una escombrera. Ensanche la curva o mueva la pista.",
        "warning",
    ),
    # Preparar los avances con proyecto (spec 022, T29; RF-022-08, 10, 13, 15, 16; §8 de la spec; UI-09) ---------------------
    Message(
        "res.advance_plan_unknown",
        "The project has no advances plan with the code «{value}». Define it in " + _PLAN_EN + " or choose another.",
        "El proyecto no tiene ningún plan de avances con el código «{value}». Defínalo en " + _PLAN_ES + " o elija otro.",
    ),
    Message(
        "res.advance_plan_empty",
        "The plan «{plan}» has {value} periods and {fronts} fronts: it needs at least one of each. Add them in " + _PLAN_EN + ".",
        "El plan «{plan}» tiene {value} periodos y {fronts} frentes: necesita al menos uno de cada. Añádalos en " + _PLAN_ES + ".",
    ),
    Message(
        "res.advance_partition_missing",
        "The version {version} has no partition of phases with the code «{value}». Define the phases first or choose another partition.",
        "La versión {version} no tiene ninguna partición de fases con el código «{value}». Defina antes las fases o elija otra partición.",
    ),
    Message(
        "res.advance_phase_unknown",
        "The front «{front}» takes the phase «{value}», which the partition «{partition}» does not have. Correct its domain in the plan.",
        "El frente «{front}» toma la fase «{value}», que la partición «{partition}» no tiene. Corrija su dominio en el plan.",
    ),
    Message(
        "res.advance_crs_mismatch",
        "The layer «{layer}» is in {value}, not in the project CRS {project}. Reproject it before calculating the advances.",
        "La capa «{layer}» está en {value}, no en el CRS del proyecto {project}. Reproyéctela antes de calcular los avances.",
    ),
    Message(
        "res.advance_start_invalid",
        "The start of the front «{front}» in the layer «{layer}» is {value}: it must be a single point or a single line. Choose a layer "
        "with one feature of one part per front (and its field of the front name, if the layer serves several).",
        "El arranque del frente «{front}» en la capa «{layer}» es {value}: ha de ser un solo punto o una sola línea. Elija una capa con "
        "una entidad de una parte por frente (y su campo con el nombre del frente, si la capa sirve a varios).",
    ),
    Message(
        "res.advance_start_outside",
        "The start of the front «{front}» ({layer}) lies outside its domain, the phases {value}: a front by distance needs a start inside "
        "its domain. Move the start or change the domain.",
        "El arranque del frente «{front}» ({layer}) queda fuera de su dominio, las fases {value}: un frente por distancia necesita un "
        "arranque dentro de su dominio. Mueva el arranque o cambie el dominio.",
    ),
    Message(
        "res.advance_domain_unreachable",
        "{value} m² of the domain of the front «{front}» have no path from its start: they are never excavated and do not count in what it "
        "can reach. Move the start or accept it.",
        "{value} m² del dominio del frente «{front}» no tienen camino desde su arranque: no se excavan nunca y no cuentan en lo que "
        "alcanza. Mueva el arranque o acéptelo.",
        "warning",
    ),
    Message(
        "res.advance_profile_mismatch",
        "The fronts «{front}» and «{other}» have bench profiles of different height or anchor ({value}): the advances are cubicated by "
        "slices of one height. Give them profiles of the same height and an anchor that differs by a whole number of benches.",
        "Los frentes «{front}» y «{other}» tienen perfiles de banco de distinta altura o ancla ({value}): los avances se cubican por "
        "rodajas de una sola altura. Dé a los dos perfiles de la misma altura y un ancla que difiera en un número entero de bancos.",
    ),
    Message(
        "res.advance_contour_invalid",
        "The feature {fid} of the layer «{layer}» has «{value}» in the field «{field}»: it is not a front or a period of the plan, or not a "
        "polygon. Correct it in the layer.",
        "La entidad {fid} de la capa «{layer}» tiene «{value}» en el campo «{field}»: no es un frente ni un periodo del plan, o no es un "
        "polígono. Corríjala en la capa.",
    ),
    # Crear los avances (spec 022, T31; RF-022-13, 14, 25; UI-09) ---------------------------------------------------
    Message(
        "res.advance_not_creatable",
        "The advances of the plan «{plan}» cannot be created: {value}. Correct it and calculate again.",
        "Los avances del plan «{plan}» no se pueden crear: {value}. Corríjalo y calcule de nuevo.",
    ),
    Message(
        "res.advance_not_created",
        "The plan «{value}» has no advances created in the version {version}: there is no tonnage to ask for. Create them first with «Advances by period…».",
        "El plan «{value}» no tiene avances creados en la versión {version}: no hay toneladas que pedir. Créelos antes con «Avances por periodo…».",
    ),
    Message(
        "res.advance_code_taken",
        "The version {version} already has the advances of the plan «{value}». The advances of a plan are created once per version: recalculate "
        "what is out of date, or create another plan.",
        "La versión {version} ya tiene los avances del plan «{value}». Los avances de un plan se crean una vez por versión: recalcule lo "
        "obsoleto o cree otro plan.",
    ),
    Message(
        "res.advance_param_changed",
        "The value «{value}» changed between calculating and creating: it was {was} and is now {now}. Calculate again.",
        "El valor «{value}» cambió entre calcular y crear: era {was} y ahora es {now}. Calcule de nuevo.",
    ),
    Message(
        "res.advance_input_changed",
        "«{value}» changed between calculating and creating. Calculate again so that the advances are those of the data as they are now.",
        "«{value}» cambió entre calcular y crear. Calcule de nuevo para que los avances sean los de los datos tal como están ahora.",
    ),
    # Traer las pistas al avance siguiente (spec 022, T65; RF-022-31; UI-09): el periodo de partida ha de tener un siguiente en el plan.
    Message(
        "res.carry_last_period",
        "«{value}» is the last period of the plan «{plan}»: there is no next advance to bring the roads to. Choose an earlier period; nothing is done.",
        "«{value}» es el último periodo del plan «{plan}»: no hay un avance siguiente al que traer las pistas. Elija un periodo anterior; no se hace nada.",
    ),
    Message(
        "res.carry_unknown_period",
        "The plan «{plan}» has no period «{value}»: choose one of its periods; nothing is done.",
        "El plan «{plan}» no tiene ningún periodo «{value}»: elija uno de los suyos; no se hace nada.",
    ),
    # Exportar el MDT de un avance (spec 022, T35; RF-022-26) -------------------------------------------------------
    Message(
        "res.advance_grid_unknown",
        "There is no {kind} for «{value}» in {version}: create the advances of the plan first; nothing has been written.",
        "No hay ningún {kind} de «{value}» en {version}: cree antes los avances del plan; no se ha escrito nada.",
    ),
    # El plan de avances: su estructura y sus valores (spec 022, T04; RF-022-08, 10; plan 022 §5.2.2) -------------------
    Message(
        "res.plan_invalid",
        "The advances plan «{plan}» is not valid: {problems}. Correct it in " + _PLAN_EN + ".",
        "El plan de avances «{plan}» no es válido: {problems}. Corríjalo en " + _PLAN_ES + ".",
    ),
    Message("res.plan_name_empty", "the element «{item}» has no name", "el elemento «{item}» no tiene nombre", "note"),
    Message(
        "res.plan_name_repeated",
        "«{item}» repeats the name «{value}» of another element of its kind",
        "«{item}» repite el nombre «{value}» de otro elemento de su clase",
        "note",
    ),
    Message(
        "res.plan_code_invalid",
        "«{item}» has the code «{code}», which is not valid (lower-case letters without accents, digits and «_», starting with a "
        "letter)",
        "«{item}» tiene el código «{code}», que no vale (minúsculas sin tilde, cifras y «_», empezando por una letra)",
        "note",
    ),
    Message(
        "res.plan_code_repeated",
        "«{item}» repeats the code «{code}» of another element of its kind",
        "«{item}» repite el código «{code}» de otro elemento de su clase",
        "note",
    ),
    Message(
        "res.plan_start_date",
        "the start date «{value}» is not a date written YYYY-MM-DD",
        "la fecha de inicio «{value}» no es una fecha escrita AAAA-MM-DD",
        "note",
    ),
    Message(
        "res.plan_magnitude_mismatch",
        "«{item}» has «{field}» filled ({value}) but the plan works in {magnitude}: empty it or change the magnitude",
        "«{item}» tiene escrito «{field}» ({value}) pero el plan trabaja en {magnitude}: vacíelo o cambie la magnitud",
        "note",
    ),
    Message(
        "res.plan_period_extra",
        "the period «{item}» is «{mode}» and has «{field}» filled ({value}): leave it empty",
        "el periodo «{item}» es «{mode}» y tiene escrito «{field}» ({value}): déjelo vacío",
        "note",
    ),
    Message(
        "res.plan_rest_position",
        "the period «{item}» is the rest: only the last period can be it, and only one",
        "el periodo «{item}» es «el resto»: solo el último periodo puede serlo, y uno solo",
        "note",
    ),
    Message(
        "res.plan_front_no_domain",
        "the front «{item}» has no phase in its domain",
        "el frente «{item}» no tiene ninguna fase en su dominio",
        "note",
    ),
    Message(
        "res.plan_front_phase_repeated",
        "the front «{item}» lists the phase «{value}» twice",
        "el frente «{item}» nombra dos veces la fase «{value}»",
        "note",
    ),
    Message(
        "res.plan_share_period_unknown",
        "the front «{item}» has a share in the period «{code}», which the plan does not have",
        "el frente «{item}» tiene un reparto en el periodo «{code}», que el plan no tiene",
        "note",
    ),
    Message(
        "res.plan_ramp_period_unknown",
        "the front «{item}» has guided ramps in the period «{code}», which the plan does not have",
        "el frente «{item}» tiene rampas por guía en el periodo «{code}», que el plan no tiene",
        "note",
    ),
    Message(
        "res.plan_ramp_repeated",
        "the guided ramp «{code}» of the front «{item}» is also in another advance: a guided ramp belongs to one advance (bring it to the next one with «Bring the roads "
        "to the next advance…», which copies it with another code)",
        "la rampa por guía «{code}» del frente «{item}» está también en otro avance: una rampa por guía es de un solo avance (llévela al siguiente con «Traer las "
        "pistas al avance siguiente…», que la copia con otro código)",
        "note",
    ),
    Message(
        "res.plan_fill_period_unknown",
        "«{item}» is declared for the period «{code}», which the plan does not have",
        "«{item}» se declara para el periodo «{code}», que el plan no tiene",
        "note",
    ),
    Message(
        "res.plan_fill_surface_missing",
        "«{item}» has no surface",
        "«{item}» no tiene superficie",
        "note",
    ),
    # El plan del balance: su estructura (spec 031, T04; RF-031-15; plan 031 §5.2.3): los elementos con nombre y código (``res.plan_name_*``, ``res.plan_code_*``) son los del plan de avances; sin claves internas.
    Message(
        "res.balplan_invalid",
        "The balance plan «{plan}» is not valid: {problems}. Correct it in " + _BALPLAN_EN + ".",
        "El plan del balance «{plan}» no es válido: {problems}. Corríjalo en " + _BALPLAN_ES + ".",
    ),
    Message(
        "res.balplan_opening_period_unknown",
        "the dump «{item}» is open in the period «{code}», which the balance plan does not have",
        "el destino «{item}» está abierto en el periodo «{code}», que el plan del balance no tiene",
        "note",
    ),
    Message(
        "res.balplan_dump_code",
        "«{item}» is not the code of a dump (for example DMP-001)",
        "«{item}» no es el código de un destino (por ejemplo DMP-001)",
        "note",
    ),
    Message(
        "res.balplan_opening_repeated",
        "the dump «{item}» is open twice in the period «{code}»",
        "el destino «{item}» está abierto dos veces en el periodo «{code}»",
        "note",
    ),
    Message(
        "res.balplan_adjust_period_unknown",
        "the declared surplus and re-excavation are of the period «{code}», which the balance plan does not have",
        "los excedentes y la re-excavación declarados son del periodo «{code}», que el plan del balance no tiene",
        "note",
    ),
    Message(
        "res.balplan_adjust_repeated",
        "the period «{code}» declares its surplus and re-excavation twice",
        "el periodo «{code}» declara dos veces sus excedentes y su re-excavación",
        "note",
    ),
    Message(
        "res.balplan_use_period_unknown",
        "the entity «{item}» is assigned to the period «{code}», which the balance plan does not have",
        "la entidad «{item}» está asignada al periodo «{code}», que el plan del balance no tiene",
        "note",
    ),
    Message(
        "res.balplan_use_repeated",
        "the entity «{item}» appears twice in the uses of the balance",
        "la entidad «{item}» aparece dos veces en los usos del balance",
        "note",
    ),
    Message(
        "res.balplan_entity_code",
        "«{item}» is not the code of an entity (for example PLT-001)",
        "«{item}» no es el código de una entidad (por ejemplo PLT-001)",
        "note",
    ),
    # El balance de tierras (spec 031, T03; plan 031 §5.4 A8 a A12; RF-031-09 a 16; UI-08, UI-09): sin claves internas; un parámetro se nombra por su nombre y no por su clave.
    Message(
        "res.balance_no_waste_unit",
        "Balance «{balance}»: the materials column «{column}» has no waste unit, so there is no waste to place. Mark a unit as waste in «" + _MATERIALS_EN + "» or choose another column; nothing is calculated.",
        "Balance «{balance}»: la columna de materiales «{column}» no tiene ninguna unidad estéril, así que no hay estéril que colocar. Marque una unidad como estéril en «" + _MATERIALS_ES + "» o elija otra columna; no se calcula nada.",
    ),
    Message(
        "res.balance_source_missing",
        "Balance «{balance}», period «{period}»: there is no cubication by units or plan of advances called «{source}» in the version. Calculate it or choose another source for the period; nothing is calculated.",
        "Balance «{balance}», periodo «{period}»: no hay ninguna cubicación por unidades ni plan de avances llamado «{source}» en la versión. Calcúlelo o elija otra fuente para el periodo; no se calcula nada.",
    ),
    Message(
        "res.balance_no_periods",
        "Balance «{balance}» has no period, neither declared nor from a plan of advances. Declare at least one in the fills manager or create the plan of advances; nothing is calculated.",
        "El balance «{balance}» no tiene ningún periodo, ni declarado ni de un plan de avances. Declare al menos uno en el gestor de rellenos o cree el plan de avances; no se calcula nada.",
    ),
    Message(
        "res.balance_no_dumps",
        "Balance «{balance}»: no dump is open in any period, so the waste has nowhere to go. Create a dump and open it in a period; nothing is calculated.",
        "Balance «{balance}»: ningún destino está abierto en ningún periodo, así que el estéril no tiene adónde ir. Cree un destino y ábralo en un periodo; no se calcula nada.",
    ),
    Message(
        "res.balance_curve_missing",
        "Balance «{balance}»: the dump «{dump}» has no up-to-date capacity curve. Calculate or recalculate the dump and try again; nothing is calculated.",
        "Balance «{balance}»: el destino «{dump}» no tiene una curva de capacidad al día. Calcule o recalcule el destino y repita; no se calcula nada.",
    ),
    Message(
        "res.balance_period_unknown",
        "Balance «{balance}»: the period «{period}» is not in the plan of the balance. Choose one of its periods or add that one; nothing is saved.",
        "Balance «{balance}»: el periodo «{period}» no está en el plan del balance. Elija uno de sus periodos o añada ese; no se guarda nada.",
    ),
    Message(
        "res.balance_other_fill_unknown",
        "Balance «{balance}»: the entity «{entity}» has none of the fill figures the balance counts ({figures}). Take it out of the uses of the balance or choose another; nothing is calculated.",
        "Balance «{balance}»: la entidad «{entity}» no tiene ninguna de las cifras de relleno que cuenta el balance ({figures}). Quítela de los usos del balance o elija otra; no se calcula nada.",
    ),
    Message(
        "res.balance_not_creatable",
        "The balance «{balance}» cannot be created: {value}. Correct it and calculate again.",
        "El balance «{balance}» no se puede crear: {value}. Corríjalo y calcule de nuevo.",
    ),
    Message(
        "res.balance_code_taken",
        "The version {version} already has the balance «{value}». A balance is created once per version: recalculate what is out of date, or create another balance plan.",
        "La versión {version} ya tiene el balance «{value}». Un balance se crea una vez por versión: recalcule lo obsoleto o cree otro plan del balance.",
    ),
    Message(
        "res.balance_hypothesis_no_reason",
        "The change of {parameter} from {previous} to {new} moves the balance by {value} m³ and {effect}: it is not registered without a reason. Write why it changes (who decides it and on what basis) and try again; nothing is changed.",
        "El cambio de {parameter} de {previous} a {new} mueve el balance {value} m³ y {effect}: no se registra sin un motivo. Escriba por qué cambia (quién lo decide y con qué base) y repita; no se cambia nada.",
    ),
    Message(
        "res.balance_k_missing",
        "The unit «{unit}» has {value} m³ of waste and no value for: {parameter}. The balance is given without swollen waste or difference for it; no swell factor is assumed. Declare it in the unit.",
        "La unidad «{unit}» tiene {value} m³ de estéril y no tiene valor para: {parameter}. El balance sale sin estéril esponjado ni diferencia por ella; no se supone ningún K. Declárelo en la unidad.",
        "warning",
    ),
    Message(
        "res.balance_adjust_missing",
        "Period «{period}»: {parameter} is not declared, so it does not count. Declare it if there is any.",
        "Periodo «{period}»: no se declaró {parameter}, así que no cuenta. Declárelo si lo hay.",
        "warning",
    ),
    Message(
        "res.balance_missing_fill",
        "In the period «{period}» the other fill entities ask for {fill} m³ and only {available} m³ of waste are available: {value} m³ are missing (it is not a capacity deficit of the dumps); check the uses of the balance.",
        "En el periodo «{period}» las demás entidades de relleno piden {fill} m³ y solo hay {available} m³ de estéril disponibles: faltan {value} m³ (no es un déficit de capacidad de los destinos); revise los usos del balance.",
        "warning",
    ),
    Message(
        "res.balance_deficit",
        "In the period «{period}» the swollen waste does not fit: accumulated deficit of {value} m³, dumps full: {dumps}. {limit}. The balance can still be created.",
        "En el periodo «{period}» el estéril esponjado no cabe: déficit acumulado de {value} m³, destinos llenos: {dumps}. {limit}. El balance se puede crear igualmente.",
        "warning",
    ),
    Message(
        "res.balance_stranded",
        "The dump «{dump}» closes in the period «{period}» with {value} m³ of capacity unused: it cannot be used in later periods.",
        "El destino «{dump}» se cierra en el periodo «{period}» con {value} m³ de capacidad sin usar: no se puede usar en los periodos siguientes.",
        "warning",
    ),
    Message(
        "res.balance_kmax_below_one",
        "In the period «{period}» the maximum admissible K is {value}, less than 1: the waste does not fit even without swelling. It is given as calculated.",
        "En el periodo «{period}» el K máximo admisible es {value}, menor que 1: el estéril no cabe ni sin esponjar. Se da tal cual sale.",
        "warning",
    ),
    Message(
        "res.balance_closed_by_hypothesis",
        "A hypothesis is closing the balance: {parameter} went from {previous} to {new}, which moves the balance by {value} m³ and takes it from deficit to closed. Check the reason of the change.",
        "Una hipótesis está cerrando el balance: {parameter} pasó de {previous} a {new}, lo que mueve el balance {value} m³ y lo lleva de déficit a cierre. Revise el motivo del cambio.",
        "warning",
    ),
    Message(
        "res.balance_opened_by_hypothesis",
        "A hypothesis is opening a deficit in the balance: {parameter} went from {previous} to {new}, which moves the balance by {value} m³ and takes it from closed to deficit. Check the reason of the change.",
        "Una hipótesis está abriendo un déficit en el balance: {parameter} pasó de {previous} a {new}, lo que mueve el balance {value} m³ y lo lleva de cierre a déficit. Revise el motivo del cambio.",
        "warning",
    ),
    Message(
        "res.balance_other_fill_no_period",
        "The entity «{entity}» has no period in the uses of the balance: its {value} m³ of fill count only in the total of the plan.",
        "La entidad «{entity}» no tiene periodo en los usos del balance: sus {value} m³ de relleno cuentan solo en el total del plan.",
        "warning",
    ),
    Message(
        "res.balance_slack",
        "With the K in force the waste fits with a slack of {value} m³ ({percent} %); maximum admissible K: {kmax}.",
        "Con el K vigente el estéril cabe con una holgura de {value} m³ ({percent} %); K máximo admisible: {kmax}.",
        "note",
    ),
    Message(
        "res.balance_k_from_version",
        "The K of «{unit}» is the one of the active version",
        "El K de «{unit}» es el de la versión activa",
        "note",
    ),
    Message(
        "res.balance_k_from_project",
        "The K of «{unit}» is the one of the project",
        "El K de «{unit}» es el del proyecto",
        "note",
    ),
    # Spec 028, T24 (RF-028-17, D-16): las roturas del MDT de un avance sin herencia trazable.
    Message(
        "res.advance_breaklines_no_benching",
        "MDT «{value}» of an advance: the surfaces its fronts come from ({surfaces}) have no registered benching of their own (neither a pit of "
        "theirs, nor a berm elevation grid of a benching, nor the bench profile of a quarry), so it has no berm break lines: they are never "
        "deduced from the contours. Surfaces of {version} with registered benching: {names}. Its contours and its edges can still be exported; "
        "nothing is created.",
        "MDT «{value}» de un avance: las superficies de las que salen sus frentes ({surfaces}) no tienen escalonado registrado propio (ni una "
        "corta suya, ni rejilla de cotas de berma de un escalonado, ni perfil de banco de una cantera), así que no tiene roturas de berma: "
        "nunca se deducen de las curvas. Superficies de {version} con escalonado registrado: {names}. Sus curvas y sus bordes sí se pueden "
        "exportar; no se crea nada.",
    ),
)

MESSAGES: Mapping[str, Message] = MappingProxyType({m.code: m for m in CATALOG})
"""El catálogo por código (solo lectura)."""

CATALOG_ES: Mapping[str, str] = MappingProxyType({m.msgid: m.es for m in CATALOG})
"""``msgid`` → texto en español, para ``core.i18n.install`` (solo lectura)."""


def _check_catalog() -> None:
    """Un catálogo incoherente es un error del programa: códigos o ``msgid`` repetidos, un
    código que no es ``res.*`` o una gravedad desconocida."""
    if len(MESSAGES) != len(CATALOG) or len(CATALOG_ES) != len(CATALOG):
        raise ValueError("códigos o msgid repetidos en el catálogo de la cubicación")
    for message in CATALOG:
        if not message.code.startswith("res.") or message.severity not in SEVERITIES:
            raise ValueError(f"mensaje de la cubicación mal declarado: «{message.code}»")


_check_catalog()


def lookup(code: str) -> Message:
    """El mensaje de ``code``; :class:`ValueError` si no está en el catálogo (un error del
    programa: todo mensaje de ``res`` tiene aquí su texto en español)."""
    message = MESSAGES.get(code)
    if message is None:
        raise ValueError(
            f"el código de mensaje «{code}» no está en el catálogo de la cubicación "
            "(reserves/messages.py)"
        )
    return message


class Fixed(float):
    """Un número con los decimales con que se presenta (``Fixed(33538.123, 1)``): vale lo que vale (el dato no se redondea) y :func:`render` lo escribe con esos decimales, el separador de miles y la
    marca decimal **del idioma pedido** (``33 538,1`` en español, ``33,538.1`` en inglés). Un valor que ya se escribió al crear el hallazgo llevaba la marca del idioma de entonces."""

    decimals: int

    def __new__(cls, value: float, decimals: int) -> Fixed:
        found = super().__new__(cls, value)
        found.decimals = int(decimals)
        return found

    def shown(self, language: str) -> str:
        """El número escrito en ``language``, sin «-0»."""
        text = f"{float(self):,.{self.decimals}f}"
        if text.startswith("-") and float(text.replace(",", "")) == 0:
            text = text[1:]
        return text if language == "en" else text.translate(str.maketrans({",": THIN_SPACE, ".": ","}))


class Named(str):
    """Un nombre que se compuso en los dos idiomas (``Named("Esponjado (K) de «Estéril 1»", "Swell (K) of «Waste 1»")``; spec 031, T12): vale su español (es un ``str``: lo que se guarda y se compara) y
    :func:`render` escribe la versión inglesa cuando se pide ``en``. Para el nombre de un parámetro en un aviso (UI-08: nunca su clave) sin que el hallazgo tenga que saber el idioma de quien lo lee."""

    english: str

    def __new__(cls, spanish: str, english: str) -> Named:
        found = super().__new__(cls, spanish)
        found.english = str(english)
        return found

    def shown(self, language: str) -> str:
        """El nombre en ``language``: el inglés con ``en``; en otro caso, el español."""
        return self.english if language == "en" else str(self)


def _present(value: object, language: str) -> str:
    return value.shown(language) if isinstance(value, (Fixed, Named)) else format_value(value, language)


def render(code: str, /, *, language: str = "es", **values: object) -> str:
    """El texto de ``code`` con ``values`` en sus marcadores, en ``language`` (``"es"`` o
    ``"en"``, el ``msgid``). El marcador sin valor queda «?»; los valores que sobran se
    ignoran. Los decimales salen con coma en español y con punto en inglés; un :class:`Fixed`,
    con sus decimales y el separador de miles."""
    if language not in LANGUAGES:
        raise ValueError(f"el idioma «{language}» no es de Geoblender: {', '.join(LANGUAGES)}")
    message = lookup(code)
    template = message.es if language == "es" else message.msgid
    if language == "en" and "names_en" in values:  # una lista de nombres que se compuso en los dos idiomas (``reserves.plan_lacking``): en inglés, la inglesa
        values = {**values, "names": values["names_en"]}
    shown = _Shown({name: _present(value, language) for name, value in values.items()})
    return template.format_map(shown)


class ResError(GeoblenderError):
    """Error de la cubicación para el usuario: ``code`` del catálogo, ``msgid``, ``values``
    (JSON, para el registro y para mostrarlo en otro idioma con :func:`render`), el objeto,
    el campo y el valor (``GeoblenderError``) y ``text`` en español, que es también
    ``str(error)`` y ``message`` (:meth:`text_in` lo da en el idioma que se pida). El valor es también el marcador ``{value}`` del texto y, si el texto nombra ``{field}``, el
    campo se rellena también (T53: sin él salía «?»). Un
    código de aviso o de nota no es un error: :class:`ValueError`."""

    def __init__(
        self,
        code: str,
        /,
        *,
        obj: str,
        field: str,
        value: object = None,
        **values: object,
    ) -> None:
        message = lookup(code)
        if message.severity != "error":
            raise ValueError(f"«{code}» es un {message.severity}, no un error: no se lanza")
        shown = {"value": value, **values}
        if "field" not in shown and "field" in _placeholders(message.es):
            shown["field"] = field  # ``field`` es un argumento del error, no un marcador: si el texto lo nombra, se rellena (sin él salía «?»)
        self.msgid = message.msgid
        self.values: dict[str, JsonScalar] = {k: json_value(v) for k, v in shown.items()}
        self._written = {k: v for k, v in shown.items() if isinstance(v, (Fixed, Named))}  # con su formato: en JSON se perdería (spec 031, T46: el K del rechazo sin motivo)
        self.text = render(code, **shown)
        super().__init__(code, self.text, obj=obj, field=field, value=value,
                         context=self.values)
        self.args = (self.text,)

    def text_in(self, language: str = "es") -> str:
        """El error en ``language`` (``"es"`` o ``"en"``), de su código y sus valores: lo que muestra la interfaz en el idioma de Geoblender (``bl.ops.core_provenance.error_text``)."""
        return render(self.code, language=language, **{**self.values, **self._written})


def _placeholders(template: str) -> set[str]:
    return {name for _text, name, _spec, _conv in string.Formatter().parse(template) if name}


class _Shown(dict[str, str]):
    """Valores ya presentados; el que falta se ve como «?» (nunca el marcador ``{…}``)."""

    def __missing__(self, key: str) -> str:
        return MISSING_VALUE
