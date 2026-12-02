# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco A de las fases y los avances (spec 022, T47; CE-022-07; HU-022-5; RF-022-01, RF-022-06, RF-022-07, RF-022-08, RF-022-09, RF-022-12, RF-022-23; plan 022 §7.1, §8 y S-6;
D-4, D-15, D-16; ``spec.md`` §11).

Solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``, con ``GEOBLENDER_BANK_A_DIR``, de solo lectura); sin él, se omite y **no cuenta como verde**.
``tests/unit/reserves/test_plan_stages_bank.py`` comprueba, con datos sintéticos e inventados y en el «verde», sus ayudas, su montaje y que se omite.

**Las cifras esperadas y la forma del banco no están aquí** (el código es público): se leen del fichero privado de la documentación (:mod:`tests.support.bank_figures`, recurso ``docs``): las
etapas con su duración y sus toneladas, la recuperación, la producción, las reglas de la referencia, las superficies de contraste y con qué ficheros, claves y campos las trae el banco. Sin la
documentación, la comparación se omite con su motivo y **no cuenta como verde**.

**CE-022-07** pide que, con el banco, sus fases como marcas, sus frentes con su reparto, su restauración y sus periodos den las toneladas vendibles de la referencia dentro de ±0,5 % sobre el
**acumulado por etapa** (D-16 en la spec 0.4) y **una sola superficie de fases** en tablas y capas. **Lo que se ejecuta aquí con los datos originales** y **lo que no** (dicho al ejecutarla, sin
nombrar ningún fichero, unidad o versión):

1. **Ejecutado — las fases** (RF-022-01, 06 y 07; ``test_the_reference_phases_as_marks_make_one_partition``): las fases de la referencia, como marcas de polígono con el recinto del banco, pasan por
   las reglas de la malla (sin dilatación ni extensión: ya son las fases), el vectorizado, la simplificación y los vértices numerados: Σ áreas = el recinto a ≤ 10⁻⁹, 0 huecos, 0 solapes, cada área
   frente a la dibujada dentro de lo que cuesta cuantizar la frontera a la malla (media celda de frontera) y **una sola superficie por fase** en la tabla, la capa y el CSV.
2. **Ejecutado — las cifras de la referencia que el banco trae** (``test_the_reference_figures_of_the_bank_are_those_of_the_spec``): sus toneladas vendibles acumuladas por etapa dan las del
   fichero privado (±1 t) y la superficie restaurada de la etapa 1 de su cuadro es la de contraste, con la superficie de cada fase como la dibujada.
3. **Ejecutado — los objetivos del plan** (RF-022-08 y 09; ``test_the_plan_objectives_against_the_reference_stages``): los periodos de la referencia a su producción vendible (la recuperación es
   de R-51: se aplica aquí, no en Geoblender, D-4) dan los objetivos acumulados; se comparan con los acumulados de la referencia a ±0,5 % (D-16) y, además, dentro de la tolerancia de
   calibración referida al periodo (H-5).
4. **NO ejecutado — las toneladas por periodo** (``test_the_periods_in_tonnes_need_the_original_inputs``): calibrar los frentes y cubicar cada avance con la columna de materiales necesita las
   superficies geológicas de las unidades en un formato que Geoblender lea y las líneas o puntos de arranque de los frentes. Sin ellos no hay qué calibrar, y **no se inventan**: con esas faltas
   la prueba **se omite** con ese motivo (**no cuenta como verde**, ``definicion-de-hecho.md`` §3) y, si algún día el banco las trae, **falla** en vez de seguir omitiéndose: entonces se escribe
   su lectura y se compara con :func:`outside` (sobre :func:`accumulate` de lo que dé Geoblender por etapa), que está escrita y probada con datos sintéticos.

**La forma que se espera** (patrones del fichero privado, sin suponer la forma de la carpeta): un GeoPackage de las fases (se toma el de número de versión mayor; el sin número es el 1) con una
capa de polígonos con el campo de la fase (la única cuyo nombre no es una numeración es «el resto» de la partición) y otra con los límites, cuyo campo de código da el recinto; un JSON de la
cubicación acumulada por etapa con las toneladas vendibles de cada frente, y un JSON con las filas del cuadro de superficies por fase y etapa. Lo que no está se omite con su motivo; lo que está
y no tiene esa forma falla.

**Lo que se declara y no se ajusta**: las reglas de las fases son las de la referencia (sin dilatación ni extensión, el ancho mínimo de una celda y su área mínima y simplificación, del fichero
privado) y son el valor de D-6 que declara la comparación; la recuperación, la producción, el reparto, el retraso y el ángulo de la restauración son los de la referencia; la tolerancia sobre el
acumulado por etapa, ±0,5 %, la de D-16. **Nunca se ajusta un parámetro para que pase.**
"""

from __future__ import annotations

import json
import math
import re
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import bank_figures
from tests.support import bank_folder as bank
from tests.support.bank_folder import BankShapeError
from tests.support.package import import_geoblender

calendar = import_geoblender("reserves.advance_calendar")
geometry = import_geoblender("gis.polygons")
geotiff = import_geoblender("gis.geotiff")
gis_messages = import_geoblender("gis.messages")
phases_layer = import_geoblender("reserves.phases_layer")
phases_model = import_geoblender("reserves.phases_model")
phases_rules = import_geoblender("reserves.phases_rules")
phases_topology = import_geoblender("reserves.phases_topology")
phases_vector = import_geoblender("reserves.phases_vector")
plan_model = import_geoblender("reserves.plan_model")
polygons = import_geoblender("reserves.polygons")
vector = import_geoblender("gis.vector")

NAME = "CE-022-07"
BANK_NAME = "a"
TOLERANCE = 0.005
"""D-16 (0.4, DIFF-022a): ±0,5 % sobre el **acumulado por etapa** (relativo al acumulado de la referencia)."""
CALIBRATION_TOLERANCE_PCT = 0.5
"""La tolerancia de calibración por defecto (D-5)."""
MIN_WIDTH_M = 1.0
"""El ancho mínimo de las fases de la comparación: una celda."""
STEP_M = 1.0
"""El paso de la malla de la partición."""
SUM_TOLERANCE = 1e-9
"""Σ áreas de las fases frente al recinto, relativo (RF-022-01)."""
SPEC_ROUNDING_T = 1.0
"""Las cifras de la referencia van redondeadas a la tonelada."""
ROUNDING_HA = 0.005
"""Las superficies del cuadro van a 0,01 ha: medio decimal de redondeo."""


@dataclass(frozen=True, slots=True)
class Stage:
    """Una etapa de la referencia: su ``code`` (el del periodo del plan), su nombre, sus años (``None``: «el resto») y las toneladas vendibles que consiguió (``saleable_t``)."""

    code: str
    name: str
    years: float | None
    saleable_t: float


@dataclass(frozen=True, slots=True)
class Expected:
    """Las cifras y las reglas de la referencia: las ``stages`` (la última puede ser «el resto», sin años), la ``recovery`` y la producción vendible (t/año), el reparto de cada frente (%), el retraso y el ángulo de la
    restauración, el área mínima y la simplificación de las fases, la superficie de contraste de la etapa 1 (ha) y la fecha de inicio del plan."""

    stages: tuple[Stage, ...]
    recovery: float
    production_saleable_t_year: float
    front_share_pct: float
    restore_lag_m: float
    restore_angle_deg: float
    min_area_m2: float
    simplify_m: float
    restored_stage1_ha: float
    start_date: str

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Expected:
        """Las cifras de ``esperado``; :class:`BankShapeError` si falta alguna o no tiene su tipo."""
        number = bank_figures.number
        rows = table.get("etapas")
        if not isinstance(rows, list) or len(rows) < 2 or not all(isinstance(row, Mapping) for row in rows):
            raise BankShapeError("el fichero de las cifras: «etapas» no es una lista de etapas")
        stages = []
        for index, row in enumerate(rows):
            last = index == len(rows) - 1
            if row.get("anios") is None and not last:
                raise BankShapeError("el fichero de las cifras: solo la última etapa puede ser «el resto» (sin años)")
            stages.append(Stage(bank_figures.text(row, "codigo"), bank_figures.text(row, "nombre"), None if row.get("anios") is None else number(row, "anios"), number(row, "vendible_t")))
        return cls(tuple(stages), number(table, "recuperacion"), number(table, "produccion_vendible_t_anio"), number(table, "reparto_frente_pct"), number(table, "retraso_restauracion_m"),
                   number(table, "angulo_transicion_deg"), number(table, "area_minima_m2"), number(table, "simplificacion_m"), number(table, "restaurada_etapa_1_ha"),
                   bank_figures.text(table, "inicio"))


@dataclass(frozen=True, slots=True)
class FrontLayout:
    """Un frente de la referencia: su código, su nombre, sus dominios, el modo (azimut o distancia) y el azimut (``None`` con distancia)."""

    code: str
    name: str
    domains: tuple[str, ...]
    mode: str
    azimuth_deg: float | None


@dataclass(frozen=True, slots=True)
class Layout:
    """Cómo trae el banco la referencia: el plan y sus frentes, el nombre del conjunto de marcas, los patrones de los ficheros y capas, los campos y el código del recinto, los papeles de las fases
    y las claves de sus JSON."""

    plan_code: str
    plan_name: str
    fronts: tuple[FrontLayout, ...]
    set_code: str
    set_name: str
    phases_file: re.Pattern[str]
    cumulative_file: re.Pattern[str]
    summary_file: re.Pattern[str]
    numbered_phase: re.Pattern[str]
    unit_surface: re.Pattern[str]
    start_layer: re.Pattern[str]
    phase_field: str
    code_field: str
    limit_code: str
    rest_role: str
    numbered_role: str
    cumulative_keys: tuple[str, ...]
    front_keys: tuple[str, ...]
    rows_key: str
    stage_key: str
    phase_key: str
    surface_key: str
    restored_key: str
    affected_key: str

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Layout:
        """La forma de ``forma``; :class:`BankShapeError` si falta algo o no tiene su tipo."""
        text, pattern, section = bank_figures.text, bank_figures.pattern, bank_figures.section
        rows = table.get("frentes")
        if not isinstance(rows, list) or not rows or not all(isinstance(row, Mapping) for row in rows):
            raise BankShapeError("el fichero de las cifras: «frentes» no es una lista de frentes")
        fronts = []
        for row in rows:
            mode = text(row, "modo")
            azimuth = row.get("azimut")
            if mode not in ("azimuth", "distance") or (mode == "azimuth") != isinstance(azimuth, (int, float)):
                raise BankShapeError("el fichero de las cifras: un frente va por azimut (con él) o por distancia (sin él)")
            fronts.append(FrontLayout(text(row, "codigo"), text(row, "nombre"), bank_figures.texts(row, "dominios"), mode, None if azimuth is None else float(azimuth)))
        plan, group, keys = section(table, "plan"), section(table, "conjunto"), section(table, "claves_fila")
        cumulative = bank_figures.texts(table, "claves_etapas_acumuladas")
        return cls(text(plan, "codigo"), text(plan, "nombre"), tuple(fronts), text(group, "codigo"), text(group, "nombre"), pattern(table, "patron_fases", "version"),
                   pattern(table, "patron_acumulada"), pattern(table, "patron_resumen"), pattern(table, "patron_fase_numerada"), pattern(table, "patron_superficie_unidad"),
                   pattern(table, "patron_arranque"), text(table, "campo_fase"), text(table, "campo_codigo"), text(table, "codigo_recinto"), text(table, "papel_resto"),
                   text(table, "papel_numerada"), cumulative, bank_figures.texts(table, "claves_frentes"), text(table, "clave_filas"), text(keys, "etapa"), text(keys, "fase"),
                   text(keys, "superficie"), text(keys, "restaurada"), text(keys, "afectada"))


def private_figures() -> tuple[Expected, Layout]:
    """Las cifras y la forma del banco del fichero privado; :class:`unittest.SkipTest` sin la documentación (:func:`tests.support.bank_figures.figures`)."""
    found = bank_figures.figures(BANK_NAME, NAME)
    expected = Expected.from_mapping(bank_figures.section(found, "esperado"))
    layout = Layout.from_mapping(bank_figures.section(found, "forma"))
    if len(layout.cumulative_keys) != len(expected.stages):
        raise BankShapeError("el fichero de las cifras: una clave acumulada por etapa")
    return expected, layout


class NotInBank(BankShapeError):
    """El banco no trae lo que se busca (la comparación se omite con su motivo, no falla)."""


# --- La tolerancia de D-16 ------------------------------------------------------------------------------------------------


def relative(found: float, wanted: float) -> float:
    """La diferencia relativa de ``found`` frente a ``wanted`` (``found / wanted − 1``); ``ValueError`` con una referencia que no es positiva."""
    if not wanted > 0.0:
        raise ValueError(f"la cifra de la referencia ha de ser positiva para compararla (es {wanted!r})")
    return found / wanted - 1.0


def cumulative_figures(wanted: Sequence[Stage]) -> dict[str, float]:
    """Las toneladas vendibles **acumuladas** al final de cada etapa de ``wanted`` (código de etapa → t; ``math.fsum``)."""
    found = {}
    running: list[float] = []
    for stage in wanted:
        running.append(stage.saleable_t)
        found[stage.code] = math.fsum(running)
    return found


def accumulate(per_stage: Mapping[str, float], wanted: Sequence[Stage]) -> dict[str, float]:
    """Lo que Geoblender da **por etapa** (``per_stage``: código de etapa → t vendibles) en acumulado, en el orden de ``wanted``; se corta en la primera etapa que falta (sin ella no hay acumulado)."""
    found = {}
    running: list[float] = []
    for stage in wanted:
        value = per_stage.get(stage.code)
        if value is None:
            break
        running.append(float(value))
        found[stage.code] = math.fsum(running)
    return found


def outside(found: Mapping[str, float], wanted: Sequence[Stage], tolerance: float = TOLERANCE) -> list[str]:
    """Los códigos de las etapas de ``wanted`` cuyas toneladas vendibles **acumuladas** de ``found`` (por código de etapa; :func:`accumulate` de lo que da cada etapa) quedan fuera de ``tolerance``
    (relativo al acumulado de la referencia, :func:`cumulative_figures`) o faltan, en el orden de ``wanted`` (D-16, DIFF-022a)."""
    problems = []
    for code, expected in cumulative_figures(wanted).items():
        value = found.get(code)
        if value is None or abs(relative(float(value), expected)) > tolerance:
            problems.append(code)
    return problems


def saleable(in_situ_useful_t: float, recovery: float) -> float:
    """Las toneladas vendibles de ``in_situ_useful_t`` (útil in situ, D-4) con la recuperación de la referencia (R-51 la hará: aquí la aplica la comparación)."""
    return in_situ_useful_t * recovery


# --- El plan de la referencia ---------------------------------------------------------------------------------------------


def stage_plan(expected: Expected, layout: Layout) -> Any:
    """El plan de avances de la referencia (RF-022-08, 10): sus periodos por duración (y «el resto», si lo hay) a su producción vendible (en toneladas de útil in situ, D-4: la producción entre la recuperación),
    sus frentes (por azimut o por distancia) con su reparto en cada periodo, su restauración y la tolerancia por defecto. Sin perfil, superficie final ni capa de arranque (véase el módulo)."""
    periods = tuple(plan_model.Period(stage.code, stage.name, "rest" if stage.years is None else "years", years=stage.years) for stage in expected.stages)
    shares = {stage.code: expected.front_share_pct for stage in expected.stages}
    fronts = tuple(plan_model.Front(front.code, front.name, front.domains, front.mode, *(() if front.azimuth_deg is None else (front.azimuth_deg,)), shares=dict(shares))
                   for front in layout.fronts)
    return plan_model.Plan(layout.plan_code, layout.plan_name, start_date=expected.start_date, production_t=expected.production_saleable_t_year / expected.recovery, magnitude="t",
                           tolerance_pct=CALIBRATION_TOLERANCE_PCT, restore_lag_m=expected.restore_lag_m, restore_angle_deg=expected.restore_angle_deg, periods=periods, fronts=fronts)


@dataclass(frozen=True, slots=True)
class Objective:
    """El objetivo de un periodo del plan frente a lo que la referencia consiguió, en toneladas vendibles: el ``objective_t`` del periodo, el ``cumulative_t`` objetivo, lo ``reached_t`` (la cifra de la referencia),
    el acumulado de la referencia (``reached_cumulative_t``) y los años del periodo."""

    stage: Stage
    years: float
    objective_t: float
    cumulative_t: float
    reached_t: float
    reached_cumulative_t: float

    @property
    def by_stage(self) -> float:
        """La diferencia relativa de lo que consiguió la referencia en el periodo frente a su objetivo."""
        return relative(self.reached_t, self.objective_t)

    @property
    def cumulative_vs_reference(self) -> float:
        """La diferencia relativa del **acumulado** del objetivo (lo que daría Geoblender con una calibración perfecta) frente al acumulado de la referencia: lo que D-16 acota (±0,5 %, DIFF-022a)."""
        return relative(self.cumulative_t, self.reached_cumulative_t)

    @property
    def cumulative_gap_t(self) -> float:
        """Lo que le falta (negativo) o le sobra (positivo) al acumulado de la referencia frente al objetivo acumulado (t vendibles)."""
        return self.reached_cumulative_t - self.cumulative_t

    @property
    def cumulative_gap_pct_of_period(self) -> float:
        """La diferencia de los acumulados **referida al objetivo del periodo** (%, como la tolerancia de calibración: H-5 del plan 022)."""
        return 100.0 * self.cumulative_gap_t / self.objective_t


def period_objectives(total_saleable_t: float, expected: Expected, layout: Layout) -> tuple[Objective, ...]:
    """Los objetivos del plan de la referencia (``stage_plan``) en toneladas vendibles, con ``total_saleable_t`` como lo alcanzable para «el resto», frente a lo que consiguió la referencia: lo que daría
    una calibración **perfecta** (RF-022-09, A7). El calendario es el de Geoblender (``advance_calendar.schedule``)."""
    recovery = expected.recovery
    plan = stage_plan(expected, layout)
    dates = calendar.schedule(plan, total=total_saleable_t / recovery)
    found = []
    running = 0.0
    for stage, item in zip(expected.stages, dates, strict=True):
        running += stage.saleable_t
        found.append(Objective(stage, float(item.years), saleable(float(item.target), recovery), saleable(float(item.cumulative), recovery), stage.saleable_t, running))
    return tuple(found)


# --- La referencia del banco ----------------------------------------------------------------------------------------------


def latest_phases_file(paths: Sequence[Path], layout: Layout) -> Path:
    """El GeoPackage de las fases del banco de **número de versión mayor** (el sin número es el 1; las copias iguales cuentan como una). :class:`NotInBank` si no hay ninguno."""
    grouped: dict[int, list[Path]] = {}
    for path in paths:
        match = layout.phases_file.match(path.name)
        if match:
            grouped.setdefault(int(match.group("version") or 1), []).append(path)
    if not grouped:
        raise NotInBank("el GeoPackage de las fases: ninguno")
    return bank.one(grouped[max(grouped)], "el GeoPackage de las fases")


def _only(paths: Sequence[Path], pattern: re.Pattern[str], what: str) -> Path:
    found = [path for path in paths if pattern.match(path.name)]
    if not found:
        raise NotInBank(f"{what}: ninguno")
    return bank.one(found, what)


def reference_cumulative(table: Mapping[str, Any], layout: Layout) -> tuple[float, ...]:
    """Las toneladas vendibles **acumuladas** al final de cada etapa de la tabla de cubicación del banco: la suma de las de cada frente. :class:`BankShapeError` con lo que falta o no es un número."""
    found = []
    for key in layout.cumulative_keys:
        item = table.get(key)
        if not isinstance(item, Mapping):
            raise BankShapeError(f"la cubicación acumulada del banco no trae la etapa «{key}»")
        total = 0.0
        for front in layout.front_keys:
            value = item.get(front)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0.0:
                raise BankShapeError(f"la cubicación acumulada del banco, etapa «{key}»: «{front}» no es un número ≥ 0")
            total += float(value)
        found.append(total)
    return tuple(found)


def reference_stages(cumulative: Sequence[float]) -> tuple[float, ...]:
    """Las toneladas vendibles **de cada etapa** a partir de los acumulados: sus diferencias."""
    return tuple(cumulative[0] if index == 0 else cumulative[index] - cumulative[index - 1] for index in range(len(cumulative)))


def reference_surfaces(table: Mapping[str, Any], layout: Layout) -> tuple[Mapping[str, float], Mapping[str, float]]:
    """Del cuadro de «dos estados» del banco, la superficie de cada fase (ha) y la superficie **restaurada** de cada etapa (suma de sus fases, ha). :class:`BankShapeError` si no tiene sus filas."""
    rows = table.get(layout.rows_key)
    if not isinstance(rows, Sequence) or isinstance(rows, str) or not rows:
        raise BankShapeError(f"el cuadro de «dos estados» del banco no trae «{layout.rows_key}»")
    surface: dict[str, float] = {}
    restored: dict[str, float] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            raise BankShapeError("una fila del cuadro de «dos estados» no es un objeto")
        numbers = (layout.surface_key, layout.restored_key, layout.affected_key)
        for key in (layout.stage_key, layout.phase_key, *numbers):
            if key not in row:
                raise BankShapeError(f"una fila del cuadro de «dos estados»: falta «{key}»")
        for key in numbers:
            if isinstance(row[key], bool) or not isinstance(row[key], (int, float)) or not math.isfinite(row[key]):
                raise BankShapeError(f"una fila del cuadro de «dos estados»: «{key}» no es un número")
        surface[str(row[layout.phase_key])] = float(row[layout.surface_key])
        stage = str(row[layout.stage_key])
        restored[stage] = restored.get(stage, 0.0) + float(row[layout.restored_key])
    return surface, restored


# --- Las fases de la referencia ----------------------------------------------------------------------------------------------


def _column(layer: Any, wanted: str) -> str | None:
    return next((item.column for item in layer.columns if item.field.casefold() == wanted), None)


def phase_layer_of(layers: Mapping[str, Any], layout: Layout) -> Any:
    """La capa de polígonos con el campo de la fase de ``layers`` (por nombre); :class:`NotInBank` si no hay ninguna y :class:`BankShapeError` si hay varias."""
    found = [layer for layer in layers.values() if layer.kind == "polygon" and _column(layer, layout.phase_field) is not None]
    if not found:
        raise NotInBank(f"la capa de las fases (polígonos con el campo «{layout.phase_field}»): ninguna")
    if len(found) > 1:
        raise BankShapeError(f"la capa de las fases (polígonos con el campo «{layout.phase_field}»): se esperaba una y hay {len(found)}")
    return found[0]


def marks_of_layer(layer: Any, layout: Layout) -> tuple[Any, ...]:
    """Las marcas de fase (RF-022-01) de la capa de fases: una marca de polígono por fase, en el orden de la capa (su ``order``, desde 1). La fase cuyo nombre **no** es una numeración es «el resto»
    de la partición (se exige exactamente una) y **cuenta para la producción**; las numeradas **no** cuentan (D-15). Cada fase es **un** polígono: una con varias partes es un error de forma del
    banco. Nunca se modifica la capa."""
    column = _column(layer, layout.phase_field)
    if column is None:
        raise BankShapeError(f"la capa de las fases no tiene el campo «{layout.phase_field}»")
    names = [str(value).strip() for value in layer.values[column]]
    if len(set(names)) != len(names) or not all(names):
        raise BankShapeError("la capa de las fases: dos fases se llaman igual o una no tiene nombre")
    rest = [name for name in names if layout.numbered_phase.fullmatch(name) is None]
    if len(rest) != 1:
        raise BankShapeError(f"la capa de las fases: se esperaba una fase que no es una numeración (el resto) y hay {len(rest)}")
    marks = []
    for order, (name, parts) in enumerate(zip(names, layer.parts, strict=True), start=1):
        if len(parts) != 1:
            raise BankShapeError(f"la capa de las fases: una fase tiene {len(parts)} partes y se esperaba un polígono")
        is_rest = name == rest[0]
        marks.append(phases_model.PhaseMark(name, order, layout.rest_role if is_rest else layout.numbered_role, counts=is_rest, rest=is_rest, kind="polygon", parts=tuple(parts[0])))
    return tuple(marks)


def enclosure_of(layers: Mapping[str, Any], layout: Layout) -> tuple[Any, ...]:
    """El recinto: el polígono de las capas de polígonos cuyo campo de código da el del recinto. :class:`NotInBank` si no está y :class:`BankShapeError` si hay varios."""
    found = []
    for layer in layers.values():
        column = _column(layer, layout.code_field)
        if layer.kind != "polygon" or column is None:
            continue
        for fid, value, parts in zip(layer.fids, layer.values[column], layer.parts, strict=True):
            if str(value).strip() == layout.limit_code:
                found.extend(polygons.Polygon(int(fid), layout.limit_code, tuple(part)) for part in parts)
    if not found:
        raise NotInBank(f"el recinto (el límite con el código «{layout.limit_code}»): ninguno")
    if len(found) > 1:
        raise BankShapeError(f"el recinto (el límite con el código «{layout.limit_code}»): se esperaba un polígono y hay {len(found)}")
    return tuple(found)


def phase_rules(expected: Expected) -> Any:
    """Las reglas de la comparación (D-6, **declaradas**; véase el módulo): sin dilatación ni extensión, el ancho mínimo de una celda y el área mínima y la simplificación de la referencia."""
    return phases_model.PhaseRules(dilation_m=0.0, extension_m=0.0, min_width_m=MIN_WIDTH_M, min_area_m2=expected.min_area_m2, simplify_m=expected.simplify_m, step_m=STEP_M)


@dataclass(frozen=True, slots=True, eq=False)
class StagePartition:
    """Lo que da partir el recinto con las fases de la referencia: la ``assignment`` de las reglas de la malla, la partición ``raw`` vectorizada, la ``simplified`` (con lo que gana o pierde cada
    fase) y la ``numbered`` (la misma, con sus vértices numerados), y el ``enclosure``."""

    enclosure: tuple[Any, ...]
    assignment: Any
    raw: Any
    simplified: Any
    numbered: Any


def partition_of(marks: Sequence[Any], enclosure: Sequence[Any], rules: Any, layout: Layout) -> StagePartition:
    """Parte ``enclosure`` con ``marks`` y las reglas de la comparación (:func:`phase_rules`): las reglas de la malla, el vectorizado, la simplificación y los vértices (RF-022-01, 06 y 07), con las
    mismas piezas que usará la orden. :class:`AssertionError` si las reglas no pueden crear la partición."""
    chosen = rules
    job = phases_model.PhasesJob(layout.set_code, layout.set_name, tuple(enclosure), tuple(marks), chosen, chosen.step_m)
    assignment = list(phases_rules.assign_steps(job))[-1].result
    if not assignment.creatable:
        raise AssertionError("las reglas no pueden crear la partición: " + "; ".join(f.code for f in assignment.findings if f.blocking))
    raw = phases_vector.vectorize(assignment, enclosure, rules=chosen)
    simplified = phases_topology.simplify(phases_topology.build_topology(raw, enclosure), chosen.simplify_m)
    return StagePartition(tuple(enclosure), assignment, raw, simplified, phases_vector.number_vertices(simplified))


def ring_area(ring: np.ndarray) -> float:
    """El área con signo de un anillo (la lazada respecto a su primer vértice: float64 con coordenadas de UTM), con ``math.fsum``."""
    rel = np.asarray(ring, dtype=np.float64) - np.asarray(ring, dtype=np.float64)[0]
    x, y = rel[:, 0], rel[:, 1]
    return 0.5 * math.fsum((x * np.roll(y, -1) - np.roll(x, -1) * y).tolist())


def polygon_area(rings: Sequence[np.ndarray]) -> float:
    """El área de un polígono (exterior más huecos con su signo), en valor absoluto."""
    return abs(math.fsum(ring_area(ring) for ring in rings))


def ring_length(ring: np.ndarray) -> float:
    """El perímetro de un anillo (abierto o cerrado)."""
    points = np.asarray(ring, dtype=np.float64)
    closed = np.vstack([points, points[:1]]) if not np.array_equal(points[0], points[-1]) else points
    return float(np.hypot(*np.diff(closed, axis=0).T).sum())


def drawn_areas(marks: Sequence[Any]) -> dict[str, tuple[float, float]]:
    """De cada marca de polígono, el área de su geometría (m², sin leer ningún campo de área) y su perímetro (m): lo que dibuja la referencia."""
    return {mark.name: (polygon_area(mark.parts), math.fsum(ring_length(ring) for ring in mark.parts)) for mark in marks}


def frontier_bound_m2(perimeter_m: float, step_m: float = STEP_M) -> float:
    """Lo que puede cambiar el área de una fase al llevar su frontera a la malla: **media celda de frontera** (P-4: la frontera queda a ≤ media celda de la regla), ``perímetro × paso / 2``."""
    return perimeter_m * step_m / 2.0


def one_surface(partition: Any) -> dict[str, dict[str, float]]:
    """La superficie de cada fase por cada camino por el que sale en una entrega (RF-022-07, RF-022-26; «una sola superficie»): la ``geometry`` (la lazada de los anillos de la partición), la ``table`` (la tabla
    de fases), la ``layer`` (la lazada de los anillos de las filas de la capa ``res_phs_``) y el ``csv`` (la fila-resumen del CSV de vértices, a 2 decimales; en m²), todas en m²."""
    records = {item.phase: item for item in phases_layer.phase_records(partition)}
    layer = {row.name: row for row in phases_layer.phase_layer_rows(partition, gains=True)}
    csv = {}
    for row in phases_layer.vertex_csv_rows(partition):
        if len(row) > 8 and row[1] == phases_layer.SUMMARY:
            csv[row[0]] = float(row[8].replace(".", "").replace(",", "."))
    found = {}
    for phase in partition.phases:
        found[phase.name] = {
            "geometry": math.fsum(polygon_area(rings) for rings in phase.polygons),
            "table": records[phase.name].area_m2,
            "layer": math.fsum(polygon_area(rings) for rings in layer[phase.name].polygons),
            "csv": csv[phase.name]}
    return found


def vertices_are_shared(partition: Any) -> tuple[bool, bool]:
    """Si la numeración de los vértices es **una por punto** en las dos direcciones: ``(un número no nombra dos puntos, un punto tiene un solo número)``. El vértice que comparten varias fases tiene un solo número
    (RF-022-07)."""
    by_number: dict[int, set[tuple[float, float]]] = {}
    by_point: dict[tuple[float, float], set[int]] = {}
    for item in phases_layer.vertex_records(partition):
        by_number.setdefault(item.number, set()).add((item.x, item.y))
        by_point.setdefault((item.x, item.y), set()).add(item.number)
    return all(len(points) == 1 for points in by_number.values()), all(len(numbers) == 1 for numbers in by_point.values())


def gap_and_overlap_m2(partition: Any, enclosure: Sequence[Any]) -> tuple[float, float, float]:
    """De ``partition`` frente a ``enclosure``: el área del recinto que no cubre ninguna fase (huecos), la de las fases que se sale del recinto y la suma de los solapes entre fases (m²)."""
    origin = tuple(float(value) for value in np.asarray(enclosure[0].rings[0], dtype=np.float64)[0])
    every = [rings for phase in partition.phases for rings in phase.polygons]
    parts = [part.rings for part in enclosure]
    gaps = float(geometry.overlay(parts, every, "difference", origin=origin).area_m2)
    outside_m2 = float(geometry.overlay(every, parts, "difference", origin=origin).area_m2)
    overlaps = math.fsum(found.area_m2 for found in geometry.overlaps(every))
    return gaps, outside_m2, overlaps


# --- Lo que el banco no trae --------------------------------------------------------------------------------------------


def _gpkg_layer_names(path: Path) -> list[str]:
    """Los nombres de las capas de entidades de un GeoPackage (solo lee: ``mode=ro`` e ``immutable=1``); vacío si no es legible."""
    import sqlite3

    try:
        connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    except sqlite3.Error:
        return []
    try:
        return [str(row[0]) for row in connection.execute("SELECT table_name FROM gpkg_contents WHERE data_type = 'features'").fetchall()]
    except sqlite3.Error:
        return []
    finally:
        connection.close()


def unreadable_unit_surfaces(paths: Sequence[Path], layout: Layout) -> tuple[int, int, list[str]]:
    """De los GeoTIFF de ``paths`` que son una superficie de unidad geológica (por su patrón), cuántos hay, cuántos **no lee** Geoblender y los códigos distintos de los errores del
    lector. Solo lee; no escribe nada ni dice el nombre de ninguno."""
    found = [path for path in paths if path.suffix.lower() in bank.TIFF_SUFFIXES and layout.unit_surface.match(path.name)]
    codes: set[str] = set()
    unreadable = 0
    for path in found:
        try:
            geotiff.read_geotiff(path)
        except gis_messages.GisError as error:
            unreadable += 1
            codes.add(str(getattr(error, "code", type(error).__name__)))
    return len(found), unreadable, sorted(codes)


def start_geometry_candidates(paths: Sequence[Path], layout: Layout) -> int:
    """Cuántas capas de los GeoPackage de ``paths`` hacen pensar en la línea o el punto de arranque de un frente (por su patrón)."""
    return sum(1 for path in paths if path.suffix.lower() == ".gpkg" for name in _gpkg_layer_names(path) if layout.start_layer.search(name))


def missing_inputs(paths: Sequence[Path], layout: Layout) -> list[str]:
    """Lo que falta en el banco para calibrar los frentes y cubicar los avances con Geoblender (véase el módulo, punto 4), como frases; vacío si no falta nada."""
    problems = []
    total, unreadable, codes = unreadable_unit_surfaces(paths, layout)
    if total == 0:
        problems.append("el banco no trae las superficies geológicas de las unidades para armar la columna de materiales")
    elif unreadable:
        problems.append(f"Geoblender no lee {unreadable} de las {total} superficies geológicas de las unidades ({', '.join(codes)}) y no hay copia en otro formato")
    if start_geometry_candidates(paths, layout) == 0:
        problems.append("el banco no trae las líneas o puntos de arranque de los frentes ni la que reparte el recinto entre ellos")
    return problems


# --- La comparación -------------------------------------------------------------------------------------------------------


def _json(path: Path) -> Mapping[str, Any]:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise BankShapeError("un JSON de la referencia del banco no se puede leer") from None
    if not isinstance(found, Mapping):
        raise BankShapeError("un JSON de la referencia del banco no es un objeto")
    return found


class StagesBankTest(unittest.TestCase):
    """CE-022-07: las fases y los periodos de la referencia contra el banco, con lo que el banco trae (véase el módulo)."""

    expected: Expected
    layout: Layout
    folder: Path
    everything: list[Path]
    marks: tuple[Any, ...]
    enclosure: tuple[Any, ...]
    stage: StagePartition
    cumulative: tuple[float, ...]
    surface_ha: Mapping[str, float]
    restored_ha: Mapping[str, float]

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = bank.bank_folder()
        cls.expected, cls.layout = private_figures()
        cls.everything = bank.files(cls.folder)
        try:
            source = latest_phases_file(cls.everything, cls.layout)
            cumulative = _only(cls.everything, cls.layout.cumulative_file, "la cubicación acumulada por etapa")
            summary = _only(cls.everything, cls.layout.summary_file, "el cuadro de «dos estados» por fase y etapa")
        except NotInBank as error:
            raise unittest.SkipTest(f"OMITIDO: a: el banco no trae lo de CE-022-07: {error}") from None
        temp = tempfile.TemporaryDirectory(prefix="gbs-")
        cls.addClassCleanup(temp.cleanup)
        copy = vector.copy_source(source, Path(temp.name))
        layers = {info.name: vector.features_from_layer(vector.read_layer(copy, info.name))[0] for info in vector.list_layers(copy)
                  if info.importable and info.geometry_type in ("POLYGON", "MULTIPOLYGON")}
        try:
            cls.marks = marks_of_layer(phase_layer_of(layers, cls.layout), cls.layout)
            cls.enclosure = enclosure_of(layers, cls.layout)
        except NotInBank as error:
            raise unittest.SkipTest(f"OMITIDO: a: el banco no trae lo de CE-022-07: {error}") from None
        cls.cumulative = reference_cumulative(_json(cumulative), cls.layout)
        cls.surface_ha, cls.restored_ha = reference_surfaces(_json(summary), cls.layout)
        cls.stage = partition_of(cls.marks, cls.enclosure, phase_rules(cls.expected), cls.layout)

    def test_the_reference_phases_as_marks_make_one_partition(self) -> None:
        """CE-022-07, RF-022-01, RF-022-06, RF-022-07: las fases de la referencia como marcas, con su recinto, dan una partición con Σ áreas = el recinto a ≤ 10⁻⁹, 0 huecos y 0 solapes (antes y
        después de simplificar), cada fase con el área dibujada dentro de media celda de frontera, la simplificación que conserva la suma, un número por vértice (el que comparten dos fases es uno) y
        **una sola superficie por fase**: la de su geometría, la de la tabla, la de la capa y la del CSV son la misma cifra. Escribe cada área con su diferencia."""
        enclosure_m2 = math.fsum(polygon_area(part.rings) for part in self.enclosure)
        drawn = drawn_areas(self.marks)
        bank.report(f"{NAME}: el recinto del límite es de {bank.number(enclosure_m2 / 1e4, 4)} ha; la malla de las reglas, de {bank.number(STEP_M, 1)} m; {len(self.marks)} fases como marcas")
        self.assertTrue(self.stage.assignment.creatable)
        self.assertEqual([item.code for item in self.stage.assignment.findings if item.blocking], [])
        simplified = f"simplificada a {bank.number(self.expected.simplify_m, 0)} m"
        for label, partition in (("sin simplificar", self.stage.raw), (simplified, self.stage.simplified)):
            total = math.fsum(phase.area_m2 for phase in partition.phases)
            gaps, outer, overlaps = gap_and_overlap_m2(partition, self.enclosure)
            bank.report(f"{NAME}: partición {label}: Σ áreas {bank.number(total, 3)} m² frente a {bank.number(enclosure_m2, 3)} m² del recinto ({bank.percent(relative(total, enclosure_m2), 9)}); huecos "
                        f"{bank.number(gaps, 6)} m², fuera del recinto {bank.number(outer, 6)} m², solapes {bank.number(overlaps, 6)} m²")
            with self.subTest(partición=label):
                self.assertLessEqual(abs(relative(total, enclosure_m2)), SUM_TOLERANCE)
                self.assertLessEqual(gaps, 1e-6)
                self.assertLessEqual(outer, 1e-6)
                self.assertLessEqual(overlaps, 1e-6)
        for phase in self.stage.raw.phases:
            area, perimeter = drawn[phase.name]
            bound = frontier_bound_m2(perimeter)
            bank.report(f"{NAME}: fase {phase.name}: {bank.number(phase.area_m2, 1)} m² en la malla frente a {bank.number(area, 1)} m² dibujados ({bank.number(phase.area_m2 - area, 1)} m²; "
                        f"cota de media celda de frontera: {bank.number(bound, 1)} m²)")
            with self.subTest(fase=phase.name):
                self.assertLessEqual(abs(phase.area_m2 - area), bound)
        for gain in self.stage.simplified.gains:
            bank.report(f"{NAME}: fase {gain.phase} al simplificar a {bank.number(self.expected.simplify_m, 0)} m: {bank.number(gain.gain_m2, 1)} m² ({bank.percent(gain.gain_pct / 100.0, 3)})")
        self.assertLessEqual(len(self.stage.numbered.phases), len(self.marks))
        distinct, single = vertices_are_shared(self.stage.numbered)
        self.assertTrue(distinct and single)
        surfaces = one_surface(self.stage.numbered)
        for name, ways in surfaces.items():
            bank.report(f"{NAME}: fase {name}: una superficie de {bank.number(ways['geometry'], 2)} m² ({bank.number(ways['geometry'] / 1e4, 4)} ha) en la geometría, la tabla, la capa y el CSV")
            with self.subTest(fase=name):
                for way in ("table", "layer"):
                    self.assertAlmostEqual(ways[way], ways["geometry"], delta=1e-6)
                self.assertAlmostEqual(ways["csv"], ways["geometry"], delta=0.0051)

    def test_the_reference_figures_of_the_bank_are_those_of_the_spec(self) -> None:
        """CE-022-07: las toneladas vendibles **acumuladas** del banco dan por etapa (las diferencias) las de la referencia (a la tonelada) y la superficie restaurada de la etapa 1 de su cuadro de
        superficies es la cifra de contraste (a 0,01 ha). La superficie de cada fase de su cuadro es la de su fase dibujada (a 0,0001 ha): el banco trae
        **una** superficie por fase. Escribe cada cifra."""
        stages = reference_stages(self.cumulative)
        for stage, found in zip(self.expected.stages, stages, strict=True):
            bank.report(f"{NAME}: {stage.name}: el banco da {bank.number(found, 1)} t vendibles; la spec, {bank.number(stage.saleable_t, 0)} t ({bank.percent(relative(found, stage.saleable_t), 4)})")
            with self.subTest(etapa=stage.code):
                self.assertAlmostEqual(found, stage.saleable_t, delta=SPEC_ROUNDING_T)
        first = self.restored_ha[self.layout.cumulative_keys[0]]
        bank.report(f"{NAME}: superficie restaurada de la etapa 1 en el cuadro del banco: {bank.number(first, 4)} ha (cifra de contraste: {bank.number(self.expected.restored_stage1_ha, 2)} ha)")
        self.assertAlmostEqual(first, self.expected.restored_stage1_ha, delta=ROUNDING_HA)
        drawn = drawn_areas(self.marks)
        for name, (area, _) in drawn.items():
            with self.subTest(fase=name):
                self.assertAlmostEqual(self.surface_ha[name], area / 1e4, delta=1e-4)

    def test_the_plan_objectives_against_the_reference_stages(self) -> None:
        """CE-022-07, RF-022-08, RF-022-09, D-16: los periodos de la referencia (por duración y, si lo hay, «el resto» a su producción vendible) (la recuperación, aquí) dan los objetivos acumulados del
        calendario de Geoblender y sus fechas; con una calibración perfecta, el **acumulado** de cada etapa queda dentro de ±0,5 % del de la referencia (D-16, DIFF-022a) y lo que la referencia
        consiguió está dentro de la tolerancia de calibración de Geoblender referida al periodo (H-5: 0,5 % del objetivo del periodo, sobre el acumulado). Escribe cada objetivo con su diferencia
        (la de cada etapa suelta se dice; no se exige)."""
        total = self.cumulative[-1]
        objectives = period_objectives(total, self.expected, self.layout)
        plan = stage_plan(self.expected, self.layout)
        self.assertEqual([front.shares[objectives[0].stage.code] for front in plan.fronts], [self.expected.front_share_pct] * len(self.layout.fronts))
        for item in objectives:
            bank.report(f"{NAME}: {item.stage.name}: {bank.number(item.years, 2)} años; objetivo {bank.number(item.objective_t, 0)} t vendibles (acumulado {bank.number(item.cumulative_t, 0)} t); "
                        f"la referencia, {bank.number(item.reached_t, 0)} t (acumulado {bank.number(item.reached_cumulative_t, 0)} t); el acumulado del objetivo frente al de la referencia: "
                        f"{bank.percent(item.cumulative_vs_reference, 3)} (tolerancia ±{bank.number(TOLERANCE * 100, 1)} %); por etapa suelta, la referencia queda a {bank.percent(item.by_stage, 3)} "
                        f"de su objetivo; el acumulado, a {bank.number(item.cumulative_gap_pct_of_period, 3)} % del objetivo del periodo")
            with self.subTest(etapa=item.stage.code):
                self.assertLessEqual(abs(item.cumulative_vs_reference), TOLERANCE)
                self.assertLessEqual(abs(item.cumulative_gap_pct_of_period), CALIBRATION_TOLERANCE_PCT)
        self.assertEqual(outside({item.stage.code: item.cumulative_t for item in objectives}, self.expected.stages), [])
        years = [item.years for item, stage in zip(objectives, self.expected.stages, strict=True) if stage.years is not None]
        self.assertEqual(years, [stage.years for stage in self.expected.stages if stage.years is not None])

    def test_the_periods_in_tonnes_need_the_original_inputs(self) -> None:
        """CE-022-07, D-16, RF-022-10, RF-022-12, RF-022-22: calibrar los frentes con su reparto y cubicar cada avance con la columna de materiales (los acumulados de la referencia a ±0,5 %,
        DIFF-022a) necesita las superficies geológicas de las unidades en un formato que Geoblender lea y las líneas de arranque de los frentes. Si el banco **no** los trae, se **omite** con ese
        motivo (no cuenta como verde: «sin ejecutar con los datos originales») y escribe qué queda sin contrastar; si los trae, **falla**: hay datos y falta escribir su lectura y comparar con
        :func:`outside` (los acumulados)."""
        problems = missing_inputs(self.everything, self.layout)
        if problems:
            for text in problems:
                bank.report(f"{NAME}: las toneladas por periodo NO se contrastan con Geoblender: {text}")
            raise unittest.SkipTest("OMITIDO: a: CE-022-07 sin ejecutar con los datos originales: " + "; ".join(problems) + "; se contrastan solo las fases, las cifras de la referencia que el banco trae y "
                                    "los objetivos del plan (las demás pruebas) y la comparación con la tolerancia de D-16 queda escrita y probada con datos sintéticos "
                                    "(tests/unit/reserves/test_plan_stages_bank.py)")
        self.fail("el banco trae las superficies de las unidades en un formato legible y las líneas de arranque: CE-022-07 se puede ejecutar con ellos; escriba su lectura (la columna de "
                  "materiales, los frentes y la calibración) y compare los acumulados con outside() (véase el docstring del módulo)")


if __name__ == "__main__":
    unittest.main()
