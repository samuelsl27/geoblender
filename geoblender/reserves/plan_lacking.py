# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que le falta a un plan de avances para calcularse, con nombres que se entienden (spec 022, T68; RF-022-08, 10, 16; UI-08, UI-09, UI-13; hallazgo E-2 del ensayo de CE-022-09).

Dos preguntas que antes se contestaban por separado, una por intento:

- :func:`lacking`: **todas** las claves de los valores que :func:`~reserves.advance_store.prepare_advances` exige y que no tienen valor: lo que ya dice :meth:`~reserves.plan_model.Plan.missing`
  (la fecha, la producción, el modo de cada periodo y de cada frente, los repartos…), más, **si se calcula con superficie restaurada**, el retraso y el ángulo de transición (D-7: sin valor por defecto),
  los cuatro valores del perfil de banco de cada frente (013) y los cuatro de los parámetros del cálculo que no tienen valor por defecto. El **radio de revuelta** no está: sin él no se comprueban las
  curvas de las pistas, pero se calcula (``advance_run``). La usan el panel del plan (el aviso «faltan N valores»: cuando no avisa, calcular no falla por un valor ausente) y la preparación (que dice
  todos a la vez, no uno por intento).
- :func:`lacking_error` y :func:`names_text`: el ``res.advance_param_missing`` con **los nombres** de lo que falta (el rótulo del valor, que es el del panel «Producción y restauración», y el
  nombre que dio la persona al periodo o al frente) agrupados por **dónde se escriben**, en los dos idiomas, **sin una sola clave** (UI-08): ``res.plan.pl01.restore_lag_m`` es «Retraso de la
  restauración progresiva (en Planificación ▸ Plan de avances… ▸ Producción y restauración ▸ Restauración…)».

Python puro (nivel 10); no lee el proyecto: quien llama da los valores resueltos.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from ..core.i18n import translate
from ..core.params import definition
from .messages import ResError
from .params import ANTHROPIC_PRESENCE, MIN_THICKNESS, PLAN_FAMILIES, STAGES_TOLERANCE, PlanParam, plan_key
from .plan_model import Plan

__all__ = ["BENCH_VALUES", "FACE_TOLERANCE", "TAIL_KEYS", "bench_keys", "lacking", "lacking_error", "layer_label", "names_list", "names_text", "required_keys", "restoration_keys"]

FACE_TOLERANCE = "des.tolerance.face_deg"
"""La tolerancia de cara de la 013 (°), por su clave: se lee sin importar ``design`` (``reserves`` solo importa de él lo que dice la prueba de arquitectura)."""
BENCH_VALUES: tuple[str, ...] = ("height_m", "face_deg", "berm_m", "anchor_m")
"""Los cuatro valores de un perfil de banco de la 013 que lee un frente: ``des.bench.{p}.<valor>``."""
TAIL_KEYS: tuple[str, ...] = (FACE_TOLERANCE, MIN_THICKNESS, ANTHROPIC_PRESENCE, STAGES_TOLERANCE)
"""Los parámetros del cálculo que lee la preparación además de los del plan y los perfiles (casi todos con valor por defecto)."""
_CODE = re.compile(r"[a-z][a-z0-9_]*")

_PLAN_EN, _PLAN_ES = "Planning ▸ Advances plan…", "Planificación ▸ Plan de avances…"
_WHERE: dict[str, tuple[str, str]] = {
    "production": (f"{_PLAN_EN} ▸ Production and restoration ▸ Production…", f"{_PLAN_ES} ▸ Producción y restauración ▸ Producción…"),
    "restoration": (f"{_PLAN_EN} ▸ Production and restoration ▸ Restoration…", f"{_PLAN_ES} ▸ Producción y restauración ▸ Restauración…"),
    "periods": (f"{_PLAN_EN} ▸ Periods ▸ Edit…", f"{_PLAN_ES} ▸ Periodos ▸ Editar…"),
    "fronts": (f"{_PLAN_EN} ▸ Fronts ▸ Edit…", f"{_PLAN_ES} ▸ Frentes ▸ Editar…"),
    "profiles": ("Design ▸ Bench profiles…", "Diseño ▸ Perfiles de banco…"),
    "parameters": ("Parameters", "Parámetros"),
}
_BENCH_LABELS = {"height_m": "Bench height", "face_deg": "Face angle of the bench", "berm_m": "Minimum berm width", "anchor_m": "Anchor elevation"}
_TAIL_LABELS = {FACE_TOLERANCE: "Tolerance on the face angle", MIN_THICKNESS: "Minimum thickness of cut and fill", ANTHROPIC_PRESENCE: "Presence threshold of anthropic units",
                STAGES_TOLERANCE: "Tolerance of the extraction stages"}


def layer_label(dataset: str) -> str:
    """El nombre de una capa de entidades o de dominios como se lee, sin el prefijo de su familia (``gis_fea_av_arranques`` → ``av_arranques``; UI-08: nunca el nombre interno del dato); sin ese
    prefijo, el nombre tal cual."""
    for prefix in ("gis_fea_", "gis_dom_"):
        if dataset.startswith(prefix):
            return dataset.removeprefix(prefix) or dataset
    return dataset


def bench_keys(profile: str) -> tuple[str, ...]:
    """Las claves de los cuatro valores del perfil de banco ``profile`` (su código de la 013): ``des.bench.{p}.height_m``, ``face_deg``, ``berm_m`` y ``anchor_m``."""
    return tuple(f"des.bench.{profile}.{value}" for value in BENCH_VALUES)


def _profile_codes(plan: Plan) -> tuple[str, ...]:
    return tuple(dict.fromkeys(str(front.profile) for front in plan.fronts if front.profile is not None))


def restoration_keys(plan: Plan) -> tuple[str, ...]:
    """Las claves del retraso y del ángulo de transición de la restauración que el plan **no tiene** (sin valor por defecto, D-7): lo que se pide además cuando se calcula con una superficie restaurada."""
    return tuple(plan_key(plan.code, param) for param, value in ((PlanParam.RESTORE_LAG, plan.restore_lag_m), (PlanParam.RESTORE_ANGLE, plan.restore_angle_deg)) if value is None)


def required_keys(plan: Plan) -> tuple[str, ...]:
    """Las claves que hay que **resolver** (versión → proyecto) para saber qué más falta: los cuatro valores del perfil de banco de cada frente y los parámetros del cálculo (:data:`TAIL_KEYS`)."""
    return (*(key for code in _profile_codes(plan) if _CODE.fullmatch(code) is not None for key in bench_keys(code)), *TAIL_KEYS)


def _has_value(resolved: Mapping[str, Any], key: str) -> bool:
    """Si ``key`` tiene valor: el de su fila o, si no tiene, el valor por defecto de su definición."""
    row = resolved.get(key)
    if row is not None and getattr(row, "value", None) is not None:
        return True
    found = definition(key)
    return found is not None and found.default is not None


def lacking(plan: Plan, resolved: Mapping[str, Any], *, restored: bool) -> tuple[str, ...]:
    """Las claves de **todo lo que falta** para preparar los avances de ``plan`` (véase el módulo), en un orden estable y sin repetir: lo de :meth:`~reserves.plan_model.Plan.missing`, con
    ``restored`` el retraso y el ángulo de la restauración, los valores de los perfiles de banco y los parámetros del cálculo sin valor. ``resolved`` son los valores de :func:`required_keys`
    (clave → fila con ``value``); el que no está, no tiene valor. Un código de perfil que no es un código válido se cuenta como falta de su primera cifra."""
    found = list(plan.missing())
    if restored:
        found.extend(restoration_keys(plan))
    for code in _profile_codes(plan):
        if _CODE.fullmatch(code) is None:
            found.append(bench_keys(code)[0])
            continue
        found.extend(key for key in bench_keys(code) if not _has_value(resolved, key))
    found.extend(key for key in TAIL_KEYS if not _has_value(resolved, key))
    return tuple(dict.fromkeys(found))


# --- Los nombres ------------------------------------------------------------------------------------------------------------------------------


def _family_label(tokens: Sequence[str]) -> str | None:
    """El ``msgid`` de la etiqueta de la familia del plan que casa con ``tokens`` (``res``, ``plan``, código, …): cada variable ``{x}`` casa con un segmento."""
    for family in PLAN_FAMILIES:
        pattern = family.pattern.split(".")
        if len(pattern) == len(tokens) and all(want.startswith("{") or want == have for want, have in zip(pattern, tokens, strict=True)):
            return family.template.label_msgid
    return None


def _shown(items: Iterable[Any], code: str) -> str:
    return next((str(item.shown) for item in items if item.code == code), code)


def _describe(plan: Plan, key: str, language: str, profiles: Mapping[str, str]) -> tuple[str, str]:
    """``(grupo del lugar donde se escribe, nombre legible)`` de la clave ``key`` en ``language``."""
    tokens = key.split(".")
    if tokens[:2] == ["res", "plan"] and len(tokens) >= 4:
        rest = tokens[3:]
        label = _family_label(tokens)
        text = translate(language, label) if label else rest[-1]
        if rest[0] == "per" and len(rest) == 3:
            return "periods", f"{text} («{_shown(plan.periods, rest[1])}»)"
        if rest[0] == "front" and len(rest) == 3:
            return "fronts", f"{text} («{_shown(plan.fronts, rest[1])}»)"
        if rest[0] == "share" and len(rest) == 3:
            return "periods", f"{text} («{_shown(plan.fronts, rest[1])}», «{_shown(plan.periods, rest[2])}»)"
        if rest[0] in (PlanParam.RESTORE_LAG.value, PlanParam.RESTORE_ANGLE.value, PlanParam.TURN_RADIUS.value):
            return "restoration", text
        return "production", text
    if tokens[:2] == ["des", "bench"] and len(tokens) == 4:
        label = _BENCH_LABELS.get(tokens[3])
        text = translate(language, label) if label else tokens[3]
        return "profiles", f"{text} («{profiles.get(tokens[2], tokens[2])}»)"
    label = _TAIL_LABELS.get(key)
    return "parameters", translate(language, label) if label else key


def names_list(plan: Plan, keys: Sequence[str], language: str = "es", profiles: Mapping[str, str] | None = None) -> tuple[str, ...]:
    """Los nombres legibles de ``keys`` en ``language`` (sin el lugar donde se escriben), uno por clave y sin repetir, en su orden: lo que enseña el aviso del panel del plan."""
    return tuple(_describe(plan, key, language, profiles or {})[1] for key in dict.fromkeys(keys))


def names_text(plan: Plan, keys: Sequence[str], language: str = "es", profiles: Mapping[str, str] | None = None) -> str:
    """Los valores ``keys`` por su nombre en ``language``, **agrupados por dónde se escriben** y cada grupo con su lugar: «Retraso de la restauración progresiva, Ángulo de transición de la
    restauración (en Planificación ▸ Plan de avances… ▸ Producción y restauración ▸ Restauración…); Modo del periodo («A1») (en Planificación ▸ Plan de avances… ▸ Periodos ▸ Editar…)».
    ``profiles`` (código → nombre que le dio la persona) para los perfiles de banco; sin él, su código."""
    groups: dict[str, list[str]] = {}
    for key in dict.fromkeys(keys):
        group, name = _describe(plan, key, language, profiles or {})
        groups.setdefault(group, []).append(name)
    column = 0 if language == "en" else 1
    word = "in" if language == "en" else "en"
    return "; ".join(f"{', '.join(names)} ({word} {_WHERE[group][column]})" for group, names in groups.items())


def lacking_error(plan: Plan, keys: Sequence[str], profiles: Mapping[str, str] | None = None) -> ResError:
    """El ``res.advance_param_missing`` de **todo** lo que falta (``keys``, no vacío) con los nombres legibles en español y en inglés (``names`` y ``names_en``) y el lugar donde se escribe cada
    uno; ``value`` es la primera clave (para el registro y las pruebas: no sale en el texto)."""
    if not keys:
        raise ValueError("no falta ningún valor: no hay nada que rechazar")
    return ResError("res.advance_param_missing", obj=f"Plan de avances «{plan.shown}»", field=keys[0], value=keys[0], plan=plan.shown,
                    names=names_text(plan, keys, "es", profiles), names_en=names_text(plan, keys, "en", profiles))
