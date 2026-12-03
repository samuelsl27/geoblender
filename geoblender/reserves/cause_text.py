# SPDX-License-Identifier: GPL-3.0-or-later
"""La causa de que algo esté obsoleto, con nombres de persona y sin códigos (spec 031, T41; hallazgo A-3 de la verificación; UI-08, UI-34; RF-031-13; RF-008-61; RF-022-27).

La 008 dice por qué una operación está obsoleta con lo que sabe: «cambió «res_plan_period»», «cambió Cierre del destino · dmp_002». Es verdad y se guarda así; pero **a la persona** no le dice nada la clave de
una tabla ni el código que Geoblender le puso a un destino. Este módulo la **lee sin cambiar nada de lo guardado** y la presenta con lo que la persona escribió o con lo que el dato es:

- **el rótulo de un parámetro de una entidad lleva su nombre** («Cierre del destino · Relleno oeste», no «… · dmp_002»): los destinos que nombra la operación de un balance (``dumps`` de sus ajustes) o los
  que se le pasen (:func:`entities_of`);
- **el de un ajuste de un periodo del balance, el del plan y el del periodo** («… · Plan A · Enero», no «… · plan_a · ene»; T51, H3R-4), de las tablas del plan del balance (:func:`periods_of`);
- **los datos internos, por lo que son**: las tablas del plan del balance («destinos abiertos del plan del balance») y del plan de avances («periodos del plan de avances»), la columna de materiales, la
  curva de un destino y los datos con nombre detrás del prefijo (una cubicación, sus toneladas, las fases, los avances, un balance…), por el catálogo de idioma (UI-34);
- **el nombre de la cubicación o del plan**, el que dio la persona, de los ajustes de la operación que escribió el dato (:func:`names_in`); sin él, el nombre de la tabla sin prefijo, como antes.

Lo que no reconoce (el nombre de un parámetro, que ya sale leído; un nombre de dato de otro módulo) queda tal cual. **Solo lee**; Python puro (nivel 10), sin importar ``design`` (los segmentos de entidad
son ``[a-z][a-z0-9_]*``: ``DMP-002`` → ``dmp_002``, como en ``design.params.entity_segment``) ni los módulos del balance (lo usan el balance, el plan de avances y el CSV de los dos).
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Mapping

from ..core.i18n import translate
from ..core.provenance.messages import render as core_render
from ..core.provenance.stale import OPERATION, item_text
from .params import BALANCE_FAMILIES

__all__ = ["entities_of", "names_in", "operation_cause", "operation_text", "periods_of", "readable_cause"]

_NAMES: dict[str, str] = {
    "res_balplan": "balance plan",
    "res_balplan_period": "periods of the balance plan",
    "res_balplan_open": "open dumps of the balance plan",
    "res_balplan_adj": "surplus of the balance plan",
    "res_balplan_use": "uses of other entities in the balance plan",
    "res_plan": "advances plan",
    "res_plan_period": "periods of the advances plan",
    "res_plan_front": "fronts of the advances plan",
    "res_plan_fill": "fills of the advances plan",
    "res_materials": "materials column",
}
"""Los datos internos de los que sale una causa de obsolescencia, por el nombre que se lee (``msgid`` del catálogo; UI-08: nunca la clave de una tabla)."""
_PREFIXES: tuple[tuple[str, str, bool], ...] = (
    ("des_dcc_", "capacity of a dump", False),
    ("res_vol_", "cubication", True), ("res_ton_", "tonnage of the cubication", True), ("res_stg_", "cubication by stages", True), ("res_dif_", "difference grid", True),
    ("res_phs_", "phases", True), ("res_pvx_", "vertices of the phases", True), ("res_pfn_", "findings of the phases", True),
    ("res_exc_", "excavation of the advance", True), ("res_mdt_", "DTM of the advance", True), ("res_pad_", "contours of the advances", True), ("res_adv_", "advances", True),
    ("res_afn_", "findings of the advances", True), ("res_apx_", "proposed advanced area", True), ("res_atn_", "tonnage of the advances", True),
    ("res_arl_", "guided ramps of the advances", True),
    ("res_chkv_", "grid of the non-compliances", True), ("res_bal_", "balance", True),
)
"""Los datos con nombre de persona detrás del prefijo (una cubicación, sus toneladas, las fases, los avances, un balance…) y la curva de un destino, de la que solo se dice qué es (el código del destino no se
enseña): el prefijo, el ``msgid`` de lo que es y si lleva detrás el nombre."""
_QUOTED = re.compile(r"«([a-z][a-z0-9_]*)»")
_ENTITY = re.compile(r" · ([a-z][a-z0-9]*_[0-9]{2,})(?!\w)")
"""El segmento de una entidad en el rótulo de un parámetro (``· dmp_002``)."""
_PERIOD_LABELS = tuple(str(family.template.label_msgid) for family in BALANCE_FAMILIES)
"""Las etiquetas de los dos ajustes de un periodo del balance (``res.balance.{b}.adj.{p}.*``): **solo** detrás de ellas se cambian los segmentos por nombres (los de otras familias son los que la 008 enseña y
la 022 comprueba, T41)."""
_PLAN_PERIOD = re.compile("(" + "|".join(re.escape(translate(language, label)) for language in ("es", "en") for label in _PERIOD_LABELS) + r") · ([a-z][a-z0-9_]*) · ([a-z][a-z0-9_]*)(?!\w)")
"""El rótulo de un ajuste de un periodo del balance y sus dos segmentos (``… · plan_a · ene``: el plan y el periodo)."""
_PERIODS = "SELECT b.name, p.name FROM res_balplan_period AS p JOIN res_balplan AS b ON b.code = p.plan WHERE p.plan = ? AND p.code = ?"
_NAME_OF_DATA = "SELECT o.settings FROM gb_dataset AS d JOIN gb_operation AS o ON o.uid = d.operation_uid WHERE d.name = ? ORDER BY d.fid DESC LIMIT 1"
_SETTINGS = "SELECT settings FROM gb_operation WHERE uid = ?"


def _language(language: str) -> str:
    return "en" if language == "en" else "es"


def readable_cause(text: str, language: str = "es", *, entities: Mapping[str, str] | None = None, names: Mapping[str, str] | None = None,
                   periods: Mapping[str, str] | None = None) -> str:
    """``text`` (una causa de obsolescencia de la 008) con los datos internos que nombra **por su nombre de persona** (UI-08): las tablas del plan del balance y del plan de avances, la columna de materiales,
    la curva de un destino y los datos con nombre detrás del prefijo; con ``names`` (nombre del dato → el que dio la persona: :func:`names_in`), «cubicación «Cubicación feb»», y con ``entities`` (segmento
    de la entidad, ``dmp_002`` → su nombre: :func:`entities_of`), el rótulo de un parámetro de una entidad con su nombre («Cierre del destino · Relleno oeste»); con ``periods`` (``plan_a · ene`` →
    «Plan A · Enero»: :func:`periods_of`), el de un ajuste de un periodo del balance. Lo que no reconoce (el nombre de un parámetro, que ya sale leído) queda tal cual."""
    language = _language(language)
    given = names or {}

    def one(found: re.Match[str]) -> str:
        name = found.group(1)
        if name in _NAMES:
            return f"«{translate(language, _NAMES[name])}»"
        for prefix, msgid, with_name in _PREFIXES:
            if name.startswith(prefix):
                shown = translate(language, msgid)
                if with_name and given.get(name):
                    return f"{shown} «{given[name]}»"
                rest = name[len(prefix):].replace("_", " ").strip()
                return f"«{shown} {rest}»" if with_name and rest else f"«{shown}»"
        return found.group(0)

    text = _QUOTED.sub(one, text)
    if entities:
        text = _ENTITY.sub(lambda found: f" · {entities[found.group(1)]}" if entities.get(found.group(1)) else found.group(0), text)
    if periods:
        text = _PLAN_PERIOD.sub(lambda found: _named_period(found, periods), text)
    return text


def _named_period(found: re.Match[str], periods: Mapping[str, str]) -> str:
    shown = periods.get(f"{found.group(2)} · {found.group(3)}")
    return f"{found.group(1)} · {shown}" if shown else found.group(0)


def periods_of(conn: sqlite3.Connection, text: str) -> dict[str, str]:
    """De cada ajuste de un periodo del balance que nombra ``text`` (``· plan_a · ene``), el nombre del plan y el del periodo (``{"plan_a · ene": "Plan A · Enero"}``; sin nombre propio, el código del periodo),
    de las tablas del plan del balance. Lo que ningún plan explica no sale; sin las tablas, ninguno. Solo lee."""
    found: dict[str, str] = {}
    for _label, plan, period in dict.fromkeys(_PLAN_PERIOD.findall(text)):
        try:
            row = conn.execute(_PERIODS, (plan, period)).fetchone()
        except sqlite3.Error:
            return {}
        if row is not None:
            found[f"{plan} · {period}"] = f"{str(row[0]).strip() or plan} · {str(row[1]).strip() or period}"
    return found


def _settings(conn: sqlite3.Connection, sql: str, key: str) -> Mapping[str, object]:
    """Los ajustes (JSON) de la fila que da ``sql``; vacíos si no hay, no se leen o no son un objeto: la causa se presenta igual."""
    try:
        row = conn.execute(sql, (key,)).fetchone()
        found = json.loads(str(row[0])) if row is not None and row[0] else {}
    except (sqlite3.Error, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def entities_of(conn: sqlite3.Connection, operation: str) -> dict[str, str]:
    """Los destinos que nombra la operación ``operation`` en sus ajustes (``dumps``: ``DMP-002`` → «Relleno oeste», como los dejó el balance): ``{dmp_002: «Relleno oeste»}``, por el segmento con que los nombra
    un parámetro. Ninguno si no tiene ajustes, no los nombra o no existe. Solo lee."""
    dumps = _settings(conn, _SETTINGS, operation).get("dumps")
    if not isinstance(dumps, dict):
        return {}
    return {str(code).lower().replace("-", "_"): str(name).strip() for code, name in dumps.items() if isinstance(name, str) and name.strip()}


def names_in(conn: sqlite3.Connection, text: str) -> dict[str, str]:
    """El nombre que la persona dio a cada cubicación, plan de avances o balance que nombra ``text`` entre «» (``res_vol_cubicacion_feb`` → «Cubicación feb»): el ``name`` de los ajustes de la operación que
    escribió el dato. Los que no tienen (el dato no está o su operación no lo guardó) no salen. Solo lee."""
    found: dict[str, str] = {}
    for name in dict.fromkeys(_QUOTED.findall(text)):
        if any(name.startswith(prefix) and with_name for prefix, _msgid, with_name in _PREFIXES):
            shown = _settings(conn, _NAME_OF_DATA, name).get("name")
            if isinstance(shown, str) and shown.strip():
                found[name] = shown.strip()
    return found


def _present(conn: sqlite3.Connection, operation: str, text: str, language: str) -> str:
    return readable_cause(text, language, entities=entities_of(conn, operation), names=names_in(conn, text), periods=periods_of(conn, text))


def operation_text(conn: sqlite3.Connection, operation: str, language: str) -> str | None:
    """«Obsoleto: …» (la causa del grafo de la 008) de la operación ``operation``, en ``language`` y con nombres de persona (:func:`readable_cause`); ``None`` si está al día o no hay operación. Solo lee."""
    text = item_text(conn, OPERATION, operation, language=language) if operation else None
    return None if text is None else _present(conn, operation, text, language)


def operation_cause(conn: sqlite3.Connection, operation: str, language: str) -> str:
    """La causa de que la operación ``operation`` esté obsoleta, en ``language``, **sin** el rótulo «Obsoleto: » (el que llama pone el suyo) y con nombres de persona (:func:`readable_cause`); ``""`` si está al
    día o no hay operación. Solo lee."""
    text = item_text(conn, OPERATION, operation, language=language) if operation else None
    if text is None:
        return ""
    lead = core_render("core.stale", language=language, causes="")
    return _present(conn, operation, text.removeprefix(lead).strip() or text, language)
