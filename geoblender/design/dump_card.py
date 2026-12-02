# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que el proyecto dice de un destino del estéril para la barra N (spec 031, T26; HU-031-1, HU-031-2; RF-031-19, RF-031-20, RF-031-07, RF-031-08, RF-031-18; RF-015-25; plan 031 §5.5).

**Solo lee**: nada se calcula ni se escribe. Es el dominio de lectura de la ficha de la barra N «Entidad» y «Elemento activo» de un destino (``bl.ui.dump_card``, que solo escribe los textos
traducidos), como :mod:`design.pit_card` lo es de una corta: de lo **guardado** de la operación vigente del destino —su informe ``des_prp_`` (las cifras de RF-031-19, la capacidad **por periodo** de un
relleno de hueco y los avisos y notas) y ``des_dfn_`` (los hallazgos, cada uno con su lugar y los valores de su texto)—, no de un cálculo abierto ni de la vista (RF-015-25).

:func:`read_dump_facts` da :class:`DumpFacts`; ``None`` si la operación no escribió ningún informe (la barra N no inventa cifras). Cada hallazgo (:class:`FindingFact`) se escribe en el idioma que se
pida **con los valores que guardó** (:meth:`FindingFact.text`) y **sin la clave interna** de un parámetro (UI-08: un tope sin declarar dice su nombre, no ``des.dump.DMP-001.max_area_m2``). Las
zonas que quitan capacidad y las depresiones salen aparte (:attr:`DumpFacts.zones`, :attr:`DumpFacts.depressions`): una zona «sin relleno» o un intocable rodeados de relleno **crean** una depresión
(hallazgo 2 del H2: es lo que pide RF-031-08, un hallazgo sin corregir) y la ficha lo dice con su causa (:attr:`DumpFacts.zone_cause`).

Python puro (nivel 8). Perezoso: lo importa la barra N al usarlo, no ``bl`` al registrarse (``tests/unit/architecture/test_lazy_registration.py``). No importa ``reserves``: el balance lo lee
``reserves.balance_card``.
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass

from ..core.i18n import translate
from ..core.params import definition as param_definition
from . import entity_store, provenance
from .dump_model import FindingCode
from .messages import render
from .preview import Notice, _number
from .road_card import report_notices

__all__ = ["DumpFacts", "FindingFact", "read_dump_facts"]

_FIGURE_QUANTITIES = frozenset(figure.key.removeprefix("des.dump_") for figure in provenance.DUMP_FIGURES)
_FINDINGS = 'SELECT code, period, value, limit_value, area_m2, volume_m3, x, y, detail FROM "{table}" ORDER BY fid'
_CAPACITY = "capacity_m3"
_PERIOD_VALUES = ("period", "later")
"""Los valores del texto de un hallazgo que son un periodo: se guardan por su código y se dicen por su nombre (spec 031, T51; H3R-4)."""
_CODES = frozenset(item.value for item in FindingCode)
_PLACES: Mapping[str, Mapping[str, int]] = {"des.dump_crest_default": {"value": 2}, "des.dump_depression": {"spill_level": 2}}
"""Los decimales de los valores de un hallazgo que no son metros cúbicos ni cuadrados (UI-07: un formato por magnitud): la distancia a la cresta y la cota de desborde, al centímetro; el resto, enteros."""
_CAP_TEXT = {"es": "el tope", "en": "the cap"}
"""Cómo se nombra un tope si su parámetro ya no tiene nombre en el catálogo: nunca su clave."""


def _finite(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(float(value)) else None  # type: ignore[arg-type]


def _field_name(key: object, language: str) -> str:
    """El nombre, en ``language``, del parámetro cuya clave es ``key`` (un tope declarable): lo que dice su definición; sin ella, «el tope». Nunca la clave (UI-08)."""
    defn = param_definition(key) if isinstance(key, str) else None
    if defn is not None and defn.label_msgid:
        return translate(language, defn.label_msgid)
    return _CAP_TEXT.get(language, _CAP_TEXT["es"])


@dataclass(frozen=True, slots=True)
class FindingFact:
    """Un hallazgo guardado de un destino (``des_dfn_``): su ``code`` (``des.dump_*``), el ``period`` (``""`` si no es de uno), la cifra y su tope (``value``, ``limit_value``), el ``area_m2``, el
    ``volume_m3``, su ``place`` absoluto ``(x, y)`` en float64 (``None`` si no es de un sitio: «no hay un tope declarado») y los ``values`` de su texto, tal como se guardaron."""

    code: str
    period: str
    value: float | None
    limit_value: float | None
    area_m2: float | None
    volume_m3: float | None
    place: tuple[float, float] | None
    values: Mapping[str, object]

    def text(self, language: str = "es", *, periods: Mapping[str, str] | None = None) -> str:
        """El hallazgo en ``language``, con los valores guardados **escritos con un formato por magnitud** (UI-07: miles, coma o punto del idioma, m² y m³ enteros, el lugar como «x = …, y = …»); un tope
        sin declarar dice el **nombre** del parámetro, no su clave. ``periods``: el nombre de cada periodo (código → nombre): lo guardado lleva el código y se dice con el nombre (UI-08; T51, H3R-4)."""
        places = _PLACES.get(self.code, {})
        values: dict[str, object] = {}
        for name, value in self.values.items():
            if name == "place" and self.place is not None:
                values[name] = f"x = {_number(self.place[0], 0, language)} m, y = {_number(self.place[1], 0, language)} m"
            elif isinstance(value, int | float) and not isinstance(value, bool):
                values[name] = _number(value, places.get(name, 0), language)
            else:
                values[name] = value
        if self.code == FindingCode.CAP_UNSET.value:
            values["field"] = _field_name(self.values.get("field"), language)
        for name in _PERIOD_VALUES:
            if periods and isinstance(values.get(name), str):
                values[name] = periods.get(str(values[name]), values[name])
        return render(self.code, language=language, **values)


@dataclass(frozen=True, slots=True)
class DumpFacts:
    """Lo guardado de la operación vigente de un destino (:func:`read_dump_facts`): sus cifras (``figures``: la clave sin ``des.dump_``, p. ej. ``volume_m3`` o ``benches``; sin la capacidad si es un
    relleno de hueco), **la capacidad por periodo** de un relleno de hueco (``capacities``: ``(periodo, m³)`` en el orden en que se registraron), **todos sus hallazgos** (``findings``, en el orden
    del cálculo) y los avisos y notas del cálculo (``notices``)."""

    figures: Mapping[str, float]
    capacities: tuple[tuple[str, float], ...]
    findings: tuple[FindingFact, ...]
    notices: tuple[Notice, ...]

    @property
    def depressions(self) -> tuple[FindingFact, ...]:
        """Los hallazgos de una depresión creada (RF-031-08)."""
        return tuple(item for item in self.findings if item.code == FindingCode.DEPRESSION.value)

    @property
    def zones(self) -> tuple[str, ...]:
        """El nombre de cada zona dentro del perímetro que le quita capacidad (RF-031-07: un intocable, una zona «sin relleno»), sin repetir y en el orden en que salen."""
        names: dict[str, None] = {}
        for item in self.findings:
            if item.code == FindingCode.LOST_ZONE.value and item.values.get("zone") not in (None, ""):
                names.setdefault(str(item.values["zone"]), None)
        return tuple(names)

    @property
    def zone_cause(self) -> bool:
        """Si el destino tiene **a la vez** zonas dentro del perímetro y depresiones creadas: la causa probable de la depresión es el relleno que rodea a la zona (hallazgo 2 del H2)."""
        return bool(self.zones) and bool(self.depressions)


def _findings(conn: sqlite3.Connection, operation_uid: str) -> tuple[FindingFact, ...]:
    table = entity_store.operation_table(conn, operation_uid, provenance.DUMP_FINDINGS_ROLE)
    if table is None:
        return ()
    found: list[FindingFact] = []
    for code, period, value, limit, area, volume, x, y, detail in conn.execute(_FINDINGS.format(table=table)).fetchall():
        if str(code) not in _CODES:  # un código que ya no es del dominio: no se inventa
            continue
        try:
            values = json.loads(str(detail)) if detail else {}
        except ValueError:
            values = {}
        place = None if x is None or y is None else (float(x), float(y))
        found.append(FindingFact(str(code), "" if period is None else str(period), _finite(value), _finite(limit), _finite(area), _finite(volume), place, values if isinstance(values, dict) else {}))
    return tuple(found)


def read_dump_facts(conn: sqlite3.Connection, operation_uid: str) -> DumpFacts | None:
    """Lo que guardó la operación ``operation_uid`` de un destino, leído con ``conn``; ``None`` si no escribió ningún informe (RF-015-25: sin lo guardado, la barra N no inventa cifras). Un
    hallazgo o un aviso cuyo código ya no es del dominio no sale. Solo lee; ``sqlite3.Error`` sigue."""
    report = entity_store.read_entity_report(conn, operation_uid)
    if not report:
        return None
    figures: dict[str, float] = {}
    capacities: list[tuple[str, float]] = []
    for quantity, value, _unit, note in report:
        number = _finite(value)
        if quantity not in _FIGURE_QUANTITIES or number is None:
            continue
        if quantity == _CAPACITY and note:
            capacities.append((str(note), number))
        elif quantity not in figures:
            figures[quantity] = number
    if capacities:  # una por periodo: no hay una cifra sin periodo
        figures.pop(_CAPACITY, None)
    return DumpFacts(figures, tuple(capacities), _findings(conn, operation_uid), report_notices(report))
