# SPDX-License-Identifier: GPL-3.0-or-later
"""Los hallazgos de las fases y de los avances para su ventana (spec 022, T44; HU-022-4; RF-022-03, 04, 18, 19, 21, 30; plan 022 §5.5 y A13; UI-07, UI-08, UI-09, UI-13, UI-31, UI-34).

**Solo lee** y **nunca corrige** (§4.4 de la spec): nada se calcula ni se escribe. Es el dominio de lectura de «Hallazgos del plan…» (``bl.ui.plan_findings``, que solo pone las líneas en la
interfaz): de **lo guardado** —los hallazgos de una partición (``res_pfn_``) y de unos avances (``res_afn_``)— o **del cálculo abierto en memoria** (los de «Comprobar fases…» no se escriben nunca y
los de «Avances por periodo…» no se escriben hasta «Crear avances»), cada hallazgo es un :class:`FindingEntry` con lo que tiene de **tipo** (un texto: «Astilla», «Pared», «Berma estrecha»…, nunca
la clave del mensaje), **fase o avance y frente** (con el nombre que les dio la persona), **lugar** (``(x, y)`` absolutas float64, el de «Ir a»), **área**, **volumen**, **longitud**, **diferencia
máxima** y **ancho**, con un formato por magnitud (UI-07: dos decimales y su unidad, coma decimal). Los textos salen en el idioma de Geoblender (UI-34) de los campos del hallazgo y no del texto
guardado (que está solo en español).

- :func:`phase_entry` y :func:`advance_entry` pasan un hallazgo del dominio (``PhaseFinding``, ``AdvanceFinding``) o una fila guardada (``phases_layer.FindingRow``, ``advance_layer.FindingRow``) a
  un :class:`FindingEntry`; :class:`FindingList` es la lista con su origen (guardada o abierta), sus tipos, sus avances o fases y sus filtros (:meth:`FindingList.matching`).
- :func:`read_phase_findings` y :func:`read_advance_findings` leen lo guardado de una partición o de un plan en una versión; :func:`held_phase_findings` y :func:`held_advance_findings` arman la lista
  de un cálculo abierto; :func:`count_advance_findings` cuenta lo guardado de un plan (el panel del plan).
- :func:`read_partition_check` y :class:`PartitionCheck` son **la comprobación de la partición** de la ficha de una fase (RF-022-01, RF-022-30): la suma de las áreas de sus fases frente al área del
  recinto que se guardó, de lo guardado y sin recalcular.

Python puro (nivel 10); lo importa ``bl`` al usarlo, no al registrarse.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..core.datasets import LIVE_STATUSES
from ..core.datasets import registry as dataset_registry
from ..core.datasets.model import DatasetRecord
from ..core.i18n import format_number, language, tr, translate
from ..core.versions import read as versions_read
from . import provenance as declared
from .advance_layer import FindingRow as AdvanceRow
from .advance_layer import read_contour_layer
from .advance_layer import read_finding_layer as read_advance_layer
from .phases_layer import FindingRow as PhaseRow
from .phases_layer import read_finding_layer as read_phase_layer
from .plan_format import quantity_text

__all__ = [
    "ANY",
    "AREA_TOLERANCE",
    "SCOPE_ADVANCES",
    "SCOPE_PHASES",
    "FindingEntry",
    "FindingList",
    "PartitionCheck",
    "advance_entry",
    "advance_plans",
    "count_advance_findings",
    "held_advance_findings",
    "held_phase_findings",
    "phase_entry",
    "read_advance_findings",
    "read_partition_check",
    "read_phase_findings",
    "type_text",
]

SCOPE_PHASES = "phases"
"""Los hallazgos de una partición en fases."""
SCOPE_ADVANCES = "advances"
"""Los hallazgos de un plan de avances."""
ANY = ""
"""El valor de un filtro que no filtra."""
AREA_TOLERANCE = 1.0e-9
"""El error relativo con que la suma de las áreas de las fases es la del recinto (RF-022-01)."""
_FRONT_ALL = "*"
_AREA_FIGURE = "res.phases_area_m2"

_TYPES: Mapping[str, str] = {
    "res.phase_unassigned": "Unassigned area",
    "res.phase_sliver": "Sliver",
    "res.phase_gap": "Gap",
    "res.phase_overlap": "Overlap",
    "res.phase_outside_enclosure": "Outside the enclosure",
    "res.phase_invalid": "Polygon not valid",
    "res.phase_area_stale": "Out-of-date area",
    "res.phase_mark_outside": "Mark outside the enclosure",
    "res.phase_mark_empty": "Mark without cells",
    "res.advance_dig_outside": "Excavation out of place",
    "res.advance_mdt_rises": "Undeclared fill",
    "res.advance_wall": "Wall",
    "res.advance_berm_narrow": "Narrow berm",
    "res.advance_berm_unchecked": "Berm not checked",
    "res.advance_bench_no_access": "Bench without a connected berm",
    "res.advance_turn_on_fill": "Turning curve on a fill",
    "res.advance_ramp_fill": "Guided ramp on fill",
    "res.advance_ramp_berm_narrow": "Berm narrowed by a guided ramp",
    "res.advance_capacity_deficit": "Capacity deficit",
    "res.advance_no_capacity": "No fill or dump declared",
    "res.advance_no_restored": "No restored surface",
    "res.advance_stages_diff": "Advances differ from the direct cubication",
    "res.advance_fixed_clipped": "Fixed contour clipped",
    "res.advance_domain_unreachable": "Unreachable domain",
}
"""El tipo de cada hallazgo (el ``msgid`` de su texto corto; todos están en ``messages.toml``)."""


def type_text(code: str) -> str:
    """El tipo del hallazgo ``code`` en el idioma de Geoblender («Astilla», «Pared»…); uno que no está en la tabla se llama como lo que es, «Hallazgo de las fases» o «de los avances»."""
    msgid = _TYPES.get(code)
    if msgid is None:
        return tr("Finding of the phases") if code.startswith("res.phase_") else tr("Finding of the advances")
    return translate(language(), msgid)


def _real(value: float, unit: str) -> str:
    """``value`` con el formato único de su magnitud en R-50 (UI-07; ``reserves.plan_format``): m² con dos decimales, m³ con uno, m con dos; coma decimal en español."""
    return quantity_text(float(value), unit)


@dataclass(frozen=True, slots=True)
class FindingEntry:
    """Un hallazgo para la ventana: de las fases (``scope`` :data:`SCOPE_PHASES`; la ``phase`` y la ``other`` que tenga) o de los avances (:data:`SCOPE_ADVANCES`; el periodo, ``advance``, y el frente,
    ``front``, con el nombre que les dio la persona: ``advance_name`` y ``front_name``). ``code`` es el del mensaje (nunca se enseña), ``severity`` ``error`` o ``warning`` (con un error no se crea la
    partición), ``place`` el lugar absoluto de «Ir a» y lo demás, lo que tenga el hallazgo."""

    scope: str
    code: str
    severity: str = "warning"
    phase: str = ""
    other: str = ""
    advance: str = ""
    advance_name: str = ""
    front: str = ""
    front_name: str = ""
    place: tuple[float, float] | None = None
    area_m2: float | None = None
    volume_m3: float | None = None
    length_m: float | None = None
    max_diff_m: float | None = None
    width_m: float | None = None

    @property
    def blocking(self) -> bool:
        """Si impide crear la partición (un error de las fases)."""
        return self.severity == "error"

    @property
    def kind_text(self) -> str:
        """El tipo en el idioma de Geoblender (:func:`type_text`)."""
        return type_text(self.code)

    @property
    def subjects(self) -> tuple[tuple[str, str], ...]:
        """De qué fase o avance es, por lo que se filtra: ``(clave, nombre)`` de cada fase (la ``phase`` y la ``other``) o del periodo; ninguno si es de todo el plan o de toda la partición."""
        if self.scope == SCOPE_PHASES:
            return tuple((name, name) for name in dict.fromkeys(item for item in (self.phase, self.other) if item))
        return ((self.advance, self.advance_name or self.advance),) if self.advance else ()

    @property
    def subject_text(self) -> str:
        """De qué es, entero: «Fases «A» y «B»», «Avance «Año 2» · frente «Frente oeste»», «Todo el plan»."""
        if self.scope == SCOPE_PHASES:
            if self.phase and self.other:
                return tr("Phases «{phase}» and «{other}»", phase=self.phase, other=self.other)
            if self.phase or self.other:
                return tr("Phase «{phase}»", phase=self.phase or self.other)
            return tr("The whole partition")
        advance, front = self.advance_name or self.advance, self.front_name or (self.front if self.front != _FRONT_ALL else "")
        if advance and front:
            return tr("Advance «{advance}» · front «{front}»", advance=advance, front=front)
        if advance:
            return tr("Advance «{advance}»", advance=advance)
        return tr("The whole plan")

    @property
    def short_text(self) -> str:
        """La fila de la lista: el tipo y de quién es, corto («Pared · Año 2 · Frente oeste», «Hueco · A, B»)."""
        if self.scope == SCOPE_PHASES:
            who = ", ".join(item for item in (self.phase, self.other) if item)
        else:
            who = " · ".join(item for item in (self.advance_name or self.advance, self.front_name or (self.front if self.front != _FRONT_ALL else "")) if item)
        return f"{self.kind_text} · {who}" if who else self.kind_text

    @property
    def place_text(self) -> str | None:
        """El lugar como se lee (X e Y absolutas con dos decimales, como en las listas de los vértices); ``None`` si no tiene."""
        if self.place is None:
            return None
        return tr("Place: X {x} · Y {y}", x=format_number(self.place[0], 2), y=format_number(self.place[1], 2))

    @property
    def magnitudes(self) -> tuple[str, ...]:
        """Lo que tiene de área, volumen, longitud, diferencia máxima y ancho, cada uno con su unidad y su formato (UI-07); ninguna línea para lo que no tiene."""
        found: list[str] = []
        if self.area_m2 is not None:
            found.append(tr("Area {value}", value=_real(self.area_m2, "m2")))
        if self.volume_m3 is not None:
            found.append(tr("Volume {value}", value=_real(self.volume_m3, "m3")))
        if self.length_m is not None:
            found.append(tr("Length {value}", value=_real(self.length_m, "m")))
        if self.max_diff_m is not None:
            found.append(tr("Maximum difference {value}", value=_real(self.max_diff_m, "m")))
        if self.width_m is not None:
            found.append(tr("Width {value}", value=_real(self.width_m, "m")))
        return tuple(found)

    @property
    def card_text(self) -> str:
        """El hallazgo en una línea para la ficha de una fase o de un avance (RF-022-30): el tipo, de quién es y lo que mide, en el idioma de Geoblender («Hueco · A, B · Área 2,80 m²»). El lugar no va:
        es el «Ir a» de la línea. **No es el texto guardado** (``res_pfn_``, ``res_afn_``: la capa para QGIS, solo en español)."""
        return " · ".join((self.short_text, *self.magnitudes))

    @property
    def radius_basis_m2(self) -> float:
        """El área (m²) que da el radio de «Ir a» (``constraint_panels.place_of``): la del hallazgo o, sin ella, la de un cuadrado del lado de su longitud; 0 sin ninguna (el radio mínimo)."""
        if self.area_m2 is not None:
            return max(0.0, float(self.area_m2))
        if self.length_m is not None:
            return max(0.0, float(self.length_m)) ** 2
        return 0.0

    @property
    def lines(self) -> tuple[str, ...]:
        """Todo lo del hallazgo, una línea por dato: el tipo, de quién es, el lugar (o que no lo tiene), lo que mide y, si impide crear la partición, que lo impide (con texto, no solo con color)."""
        nowhere = tr("No place: it is about the whole partition") if self.scope == SCOPE_PHASES else tr("No place: it is about the whole plan")
        found = [self.kind_text, self.subject_text, self.place_text or nowhere]
        if self.magnitudes:
            found.append(" · ".join(self.magnitudes))
        if self.blocking:
            found.append(tr("It prevents creating the partition: it has to be fixed first"))
        return tuple(found)

    @property
    def report_text(self) -> str:
        """El hallazgo en una línea para el informe de la orden: el tipo, de quién es, el lugar y lo que mide."""
        return " · ".join((self.kind_text, self.subject_text, *([self.place_text] if self.place_text else []), *self.magnitudes))


# --- De un hallazgo a una entrada --------------------------------------------------------------------------------------------------------


def phase_entry(item: Any) -> FindingEntry:
    """El hallazgo de una fase ``item`` (``phases_model.PhaseFinding`` o ``phases_layer.FindingRow``: ambos traen ``code``, ``severity``, ``phase``, ``other``, ``place``, ``area_m2`` y ``width_m``)."""
    return FindingEntry(SCOPE_PHASES, str(item.code), str(item.severity), str(item.phase), str(item.other), place=None if item.place is None else (float(item.place[0]), float(item.place[1])),
                        area_m2=item.area_m2, width_m=item.width_m)


def advance_entry(item: Any, periods: Mapping[str, str] | None = None, fronts: Mapping[str, str] | None = None) -> FindingEntry:
    """El hallazgo de un avance ``item`` (``plan_model.AdvanceFinding``, con ``period``, o ``advance_layer.FindingRow``, con ``advance``) con los nombres de los periodos y de los frentes (por código);
    sin el nombre de uno, su código."""
    period = str(getattr(item, "period", None) if hasattr(item, "period") else item.advance)
    front = str(item.front)
    names, shown = periods or {}, fronts or {}
    return FindingEntry(SCOPE_ADVANCES, str(item.code), str(item.severity), advance=period, advance_name=names.get(period, period), front=front,
                        front_name="" if front in ("", _FRONT_ALL) else shown.get(front, front), place=None if item.place is None else (float(item.place[0]), float(item.place[1])),
                        area_m2=item.area_m2, volume_m3=item.volume_m3, length_m=item.length_m, max_diff_m=item.max_diff_m)


# --- La lista ----------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FindingList:
    """Los hallazgos de una partición o de un plan, **guardados** (``stored``: leídos de ``res_pfn_`` o ``res_afn_``; ``layer`` dice si la capa existe) o **abiertos** (``held``: los del cálculo abierto en
    memoria), con el nombre que le dio la persona a la partición o al plan (``name``) y la versión (``version``, su código)."""

    scope: str
    name: str
    version: str
    entries: tuple[FindingEntry, ...]
    held: bool = False
    layer: bool = True
    title: str = ""

    @property
    def where(self) -> str:
        """De dónde son: «Partición «Fases de la cantera» · V01», «Plan «Plan de la cantera» · V01» o el título del cálculo abierto («Comprobación de «dibujada»»)."""
        if self.held:
            return tr("Open calculation: {title}", title=self.title or self.name)
        if self.scope == SCOPE_PHASES:
            return tr("Partition «{name}» · {version}", name=self.name, version=self.version or "—")
        return tr("Plan «{name}» · {version}", name=self.name, version=self.version or "—")

    @property
    def kinds(self) -> tuple[tuple[str, str], ...]:
        """Los tipos que hay, por el orden en que aparecen: ``(código del mensaje, tipo en el idioma de Geoblender)``."""
        return tuple((code, type_text(code)) for code in dict.fromkeys(item.code for item in self.entries))

    @property
    def subjects(self) -> tuple[tuple[str, str], ...]:
        """Las fases o los avances que tienen algún hallazgo, por el orden en que aparecen: ``(clave, nombre)``."""
        return tuple(dict(item for entry in self.entries for item in entry.subjects).items())

    @property
    def subject_label(self) -> str:
        """Cómo se llama el filtro de lo que tiene cada hallazgo: «Fase» o «Avance»."""
        return tr("Phase") if self.scope == SCOPE_PHASES else tr("Advance")

    @property
    def subject_any(self) -> str:
        """El elemento «cualquiera» de ese filtro: «Cualquier fase» o «Cualquier avance»."""
        return tr("Any phase") if self.scope == SCOPE_PHASES else tr("Any advance")

    def matching(self, kind: str = ANY, subject: str = ANY) -> tuple[FindingEntry, ...]:
        """Los hallazgos del tipo ``kind`` (el código del mensaje) y de la fase o el avance ``subject`` (su clave); ``ANY`` no filtra por ese lado."""
        return tuple(item for item in self.entries if (not kind or item.code == kind) and (not subject or any(key == subject for key, _name in item.subjects)))

    def empty_text(self, kind: str = ANY, subject: str = ANY) -> str:
        """Por qué no hay nada que enseñar y qué hacer (UI-13); vacío si hay algo. Distingue: sin cálculo abierto o sin hallazgos guardados, ninguno en esta fase o este avance y ninguno con el filtro."""
        if self.matching(kind, subject):
            return ""
        if self.entries and subject and not self.matching(ANY, subject):
            return tr("There are no findings in this phase") if self.scope == SCOPE_PHASES else tr("There are no findings in this advance")
        if self.entries:
            return tr("No finding matches the filter: choose another type or show all of them")
        if self.held:
            return tr("The open calculation has no findings: nothing was found")
        if not self.layer:
            return tr("There are no findings stored for «{name}»: calculate and create it again to get them", name=self.name)
        return tr("«{name}» has no findings: the calculation found nothing", name=self.name)


def held_phase_findings(findings: Iterable[Any], *, title: str, name: str = "", version: str = "") -> FindingList:
    """La lista del cálculo de fases abierto: ``findings`` (``PhaseFinding`` de la ``PhasesCalculation``), con el ``title`` del cálculo («Comprobación de «dibujada»»)."""
    return FindingList(SCOPE_PHASES, name or title, version, tuple(phase_entry(item) for item in findings), held=True, title=title)


def held_advance_findings(findings: Iterable[Any], plan: Any, *, title: str, version: str = "") -> FindingList:
    """La lista del cálculo de avances abierto: ``findings`` (``AdvanceFinding``) con los nombres de los periodos y de los frentes de ``plan`` (``plan_model.Plan``: ``periods`` y ``fronts`` con su
    ``code`` y su ``shown``)."""
    periods = {item.code: item.shown for item in plan.periods}
    fronts = {item.code: item.shown for item in plan.fronts}
    return FindingList(SCOPE_ADVANCES, str(plan.shown), version, tuple(advance_entry(item, periods, fronts) for item in findings), held=True, title=title)


def _dataset(conn: sqlite3.Connection, family: str, code: str, version_uid: str) -> DatasetRecord | None:
    found = dataset_registry.get(conn, declared.dataset_name(family, code), version_uid=version_uid)
    return found if found is not None and found.live else None


def _version_code(conn: sqlite3.Connection, version_uid: str) -> str:
    found = versions_read.version(conn, version_uid) if version_uid else None
    return "" if found is None else str(found.code)


def _settings_name(conn: sqlite3.Connection, operation_uid: str, code: str) -> str:
    """El nombre que le dio la persona a la partición o al plan de la operación ``operation_uid`` (sus ajustes); sin él, su código."""
    import json

    if not operation_uid:
        return code
    row = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (operation_uid,)).fetchone()
    try:
        found = json.loads(row[0]) if row is not None and row[0] else {}
    except ValueError:
        found = {}
    name = found.get("name") if isinstance(found, dict) else None
    return name.strip() if isinstance(name, str) and name.strip() else code


def _name_of(conn: sqlite3.Connection, record: DatasetRecord | None, code: str) -> str:
    """El nombre que le dio la persona a la partición o al plan de ``record`` (los ajustes de su operación); sin él, su código."""
    return code if record is None else _settings_name(conn, record.operation_uid, code)


def advance_plans(conn: sqlite3.Connection, version_uid: str) -> tuple[tuple[str, str], ...]:
    """Los planes que tienen avances creados en la versión ``version_uid`` —un contorno ``res_pad_<plan>`` vivo suyo—, por código, con el nombre que les dio la persona: ``(código, nombre)``. Ninguno sin versión, sin
    la tabla de datos o en un proyecto del esquema 2. Solo lee."""
    prefix = declared.FAMILIES_BY_CODE[declared.ADVANCE_CONTOURS].prefix
    if not version_uid or conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'gb_dataset'").fetchone() is None:
        return ()
    live = tuple(str(status) for status in LIVE_STATUSES)
    marks = ", ".join("?" for _ in live)
    try:
        rows = conn.execute(f"SELECT name, operation_uid FROM gb_dataset WHERE substr(name, 1, ?) = ? AND status IN ({marks}) AND version_uid = ? ORDER BY name",
                            (len(prefix), prefix, *live, version_uid)).fetchall()
    except sqlite3.OperationalError as exc:  # el esquema 2: sin versiones
        if "version_uid" in str(exc):
            return ()
        raise
    return tuple((str(name)[len(prefix):], _settings_name(conn, str(operation_uid or ""), str(name)[len(prefix):])) for name, operation_uid in rows)


def read_phase_findings(conn: sqlite3.Connection, code: str, version_uid: str) -> FindingList:
    """Los hallazgos **guardados** de la partición ``code`` de la versión ``version_uid`` (``res_pfn_``; la ``layer`` dice si existe). Solo lee; ``sqlite3.Error`` sigue."""
    partition = _dataset(conn, declared.PHASE_LAYER, code, version_uid)
    layer = _dataset(conn, declared.PHASE_FINDINGS, code, version_uid)
    entries = () if layer is None else tuple(phase_entry(row) for row in read_phase_layer(conn, layer.locator))
    return FindingList(SCOPE_PHASES, _name_of(conn, partition, code), _version_code(conn, version_uid), entries, layer=layer is not None)


def read_advance_findings(conn: sqlite3.Connection, code: str, version_uid: str) -> FindingList:
    """Los hallazgos **guardados** del plan ``code`` en la versión ``version_uid`` (``res_afn_``), con los nombres de los periodos y los frentes que dejó su contorno (``res_pad_``). Solo lee."""
    contours = _dataset(conn, declared.ADVANCE_CONTOURS, code, version_uid)
    layer = _dataset(conn, declared.ADVANCE_FINDINGS, code, version_uid)
    periods: dict[str, str] = {}
    fronts: dict[str, str] = {}
    if contours is not None:
        for row in read_contour_layer(conn, contours.locator):
            periods.setdefault(row.period, row.period_name or row.period)
            fronts.setdefault(row.front, row.front_name or row.front)
    entries = () if layer is None else tuple(advance_entry(row, periods, fronts) for row in read_advance_layer(conn, layer.locator))
    return FindingList(SCOPE_ADVANCES, _name_of(conn, contours, code), _version_code(conn, version_uid), entries, layer=layer is not None)


def count_advance_findings(conn: sqlite3.Connection, code: str, version_uid: str) -> int | None:
    """Cuántos hallazgos tiene guardados el plan ``code`` en la versión; ``None`` si no tiene avances creados en ella (el panel del plan no ofrece la ventana)."""
    if not version_uid or _dataset(conn, declared.ADVANCE_CONTOURS, code, version_uid) is None:
        return None
    layer = _dataset(conn, declared.ADVANCE_FINDINGS, code, version_uid)
    return 0 if layer is None else len(read_advance_layer(conn, layer.locator))


# --- La comprobación de la partición -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PartitionCheck:
    """La comprobación de una partición guardada (RF-022-01, RF-022-30): el número de fases (``phases``), la suma de sus áreas (``total_m2``, de la capa ``res_phs_``) y el área del recinto que se guardó
    (``enclosure_m2``; ``None`` si no hay cifra). Cumple si la suma es la del recinto con error relativo ≤ :data:`AREA_TOLERANCE` (``res.phases_area_m2``): sin huecos ni solapes."""

    phases: int
    total_m2: float
    enclosure_m2: float | None

    @property
    def difference_m2(self) -> float | None:
        """La suma menos el recinto (m²); ``None`` sin la cifra del recinto."""
        return None if self.enclosure_m2 is None else self.total_m2 - self.enclosure_m2

    @property
    def relative_error(self) -> float | None:
        """El error relativo de la suma respecto del recinto; ``None`` sin la cifra o con un recinto de área 0."""
        if self.enclosure_m2 is None or self.enclosure_m2 == 0.0:
            return None
        return abs(self.total_m2 - self.enclosure_m2) / abs(self.enclosure_m2)

    @property
    def ok(self) -> bool | None:
        """``True`` si cumple, ``False`` si no y ``None`` si no se puede decir (sin la cifra del recinto)."""
        error = self.relative_error
        return None if error is None else error <= AREA_TOLERANCE

    @property
    def text(self) -> str:
        """El resultado con su causa, en el idioma de Geoblender (UI-25: a la vista; UI-31: con texto, no solo con color): cumple, no cumple con la diferencia en m² (hay un hueco o un solape) o no se puede
        comprobar porque no se guardó el área del recinto."""
        if self.enclosure_m2 is None or self.difference_m2 is None:
            return tr("The partition cannot be checked: the area of its enclosure was not recorded")
        counts = dict(count=self.phases, total=_real(self.total_m2, "m2"), enclosure=_real(self.enclosure_m2, "m2"))
        if self.ok:
            return tr("Partition check passed: the areas of the {count} phases add up to {total} and the enclosure is {enclosure} (no gaps, no overlaps)", **counts)
        sign = "+" if self.difference_m2 >= 0.0 else "−"
        return tr("Partition check failed: the areas of the {count} phases add up to {total} and the enclosure is {enclosure} (difference {difference}): there is a gap or an overlap", **counts,
                  difference=f"{sign}{_real(abs(self.difference_m2), 'm2')}")


def read_partition_check(project: Any, conn: sqlite3.Connection, record: DatasetRecord, rows: Sequence[Any]) -> PartitionCheck:
    """La comprobación de la partición de ``record`` (``res_phs_``) con las filas ya leídas de su capa (``rows``: el ``area_m2`` de cada fase) y el área del recinto que guardó su operación
    (``res.phases_area_m2``, de la partición). Solo lee."""
    from ..core.views import card as core_card  # al usarlo: lee las cifras guardadas

    code = record.name.removeprefix(declared.FAMILIES_BY_CODE[declared.PHASE_LAYER].prefix)
    found = core_card.dataset_figures(project, [record.uid], marks=False, conn=conn)
    enclosure = None
    if found:
        for figure in found[0].figures:
            if figure.key == _AREA_FIGURE and figure.scope.get("partition") == code and "phase" not in figure.scope:
                enclosure = None if figure.value is None else float(figure.value)
    return PartitionCheck(len(rows), float(sum(float(row.area_m2) for row in rows)), enclosure)
