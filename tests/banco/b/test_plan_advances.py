# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco B de los avances (spec 022, T48; CE-022-08; HU-022-2; RF-022-12, RF-022-14; plan 022 §7.1; D-4, D-5, D-9, D-16; S-4).

Solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``, con ``GEOBLENDER_BANK_B_DIR``, de solo lectura); sin él, se omite y **no cuenta como verde**.
``tests/unit/reserves/test_plan_advances_bank.py`` comprueba, con datos sintéticos e inventados y en el «verde», sus ayudas, su montaje y que se omite.

**Las cifras esperadas y la forma del banco no están aquí** (el código es público): se leen del fichero privado de la documentación (:mod:`tests.support.bank_figures`, recurso ``docs``): las
cifras de los avances, la diferencia del ritmo, lo que la referencia difiere de sus bloques y con qué ficheros, claves y frente los trae el banco. Sin la documentación, la comparación se
omite con su motivo y **no cuenta como verde**.

**CE-022-08** (spec 0.4, DIFF-022b) pide que, con el banco, el **recuento de bloques** de sus avances dé las toneladas de mineral y los m³ de estéril de cada uno **dentro de ±0,1 %** (D-16), que
cubicar sus **superficies de avance** dé su volumen **dentro de lo que la referencia difiere de sus bloques** (≤ 0,6 % en volumen; las toneladas y el estéril, sin tolerancia propia: se dan) y
que calibrarlos con Geoblender dé periodos proporcionales al tiempo, con la diferencia con la referencia explicada.
**Lo que se ejecuta aquí con los datos originales** y **lo que no** (dicho al ejecutarla, sin nombrar ningún fichero, unidad o carpeta del banco):

1. **Ejecutado — las cifras de la referencia** (``test_the_reference_figures_of_the_bank_are_those_of_the_spec``): el resumen de los avances que trae el banco da, por avance, bloques, volumen,
   mineral y estéril; las de los avances con cifra son las del fichero privado dentro de ±0,1 % (D-16) y las de los demás y el total, las del resumen del banco.
2. **Ejecutado — el recuento de los bloques** (``test_the_blocks_give_the_reference_figures``): la asignación de bloques de cada avance y el modelo de bloques (peso, litología y su
   aprovechamiento) dan **las mismas cifras** (≤ 10⁻⁹) que el resumen y las de la referencia **a ±0,1 %** (:func:`outside_count`): mineral = Σ peso de los bloques útiles; estéril = los demás
   bloques por el volumen del bloque. Es el recuento de la referencia, no la cubicación entre superficies (punto 4).
3. **Ejecutado — la calibración y la diferencia con la referencia** (``test_geoblender_calibrates_the_production_proportional_to_time`` y
   ``test_the_difference_with_the_reference_is_explained_by_the_blocks_that_change_advance``): con el calendario de Geoblender (periodos por duración y «el resto», ritmo constante,
   ``advance_calendar``) y **su resolutor** (``advance_calibrate.solve_front_steps``, la regula falsi de Illinois y la tolerancia de H-5) sobre **un evaluador que barre los bloques** en el
   azimut de avance de la referencia, cada periodo sale **proporcional al tiempo** (dentro de la tolerancia de calibración, 0,5 % del objetivo del periodo). La diferencia de la referencia con
   ese ritmo **se explica con los bloques que pasan de un avance a otro** entre sus dos últimas versiones: lo que sale y entra de cada avance suma, exacto, lo que cambia. No es el frente en
   bancos ni la excavación de las superficies: el frente real necesita las superficies (punto 5).
4. **Ejecutado — las superficies que sí trae el banco** (``test_the_pit_surfaces_cubicated_with_the_column_match_the_blocks``): de la topografía actual a la superficie del pit final, dentro de la
   planta de los bloques, con **el núcleo de la 011** (``reserves.volumes``) y la columna de materiales que arman las superficies de las unidades, el desmonte, el mineral y el estéril frente a
   los totales de los bloques. **No es D-16** (±0,1 % es de las superficies de avance): se dice cada diferencia y solo se exige el volumen total a la mayor diferencia que la propia referencia
   da entre sus superficies y sus bloques (en el fichero privado).
5. **NO ejecutado — la cubicación de las superficies de avance** (``test_the_advance_surfaces_need_the_original_inputs``): cubicar **sus superficies de excavación al final de cada avance**
   necesita esas superficies. Si el banco no las trae, la prueba **se omite** con ese motivo (**no cuenta como verde**, ``definicion-de-hecho.md`` §3) y **cubica de verdad el día que las
   traiga** (:func:`cubicate_advances`, escrita y probada con datos sintéticos): su **volumen** se compara con el de los bloques de cada avance a ≤ 0,6 % (:func:`outside_surfaces`) y, si no
   sale, **falla y dice la cifra**; el mineral y el estéril cubicados se **dan** con su diferencia, sin tolerancia propia; nunca se ajusta un parámetro para que pase.

**La forma que se espera** (patrones y claves del fichero privado, sin suponer la forma de la carpeta): un resumen JSON por versión de los avances **del frente** (su campo de zona es el del
frente) con, por avance, sus bloques, volumen, mineral, estéril, años y fechas, junto a la asignación de bloques en ``.npz`` (0 sin explotar y n el avance); el modelo de bloques en ``.npz``
(pesos, litologías y su descripción con la malla y el aprovechamiento) de la misma forma; la base de cada unidad (un GeoTIFF en la malla del modelo), la topografía actual y la superficie del
pit final. Lo que no está se omite con su motivo; lo que está y no tiene esa forma falla.

**Lo que se declara y no se ajusta**: la tolerancia del recuento de bloques, ±0,1 %, y la del volumen de las superficies de avance, 0,6 % (D-16, 0.4); la de la calibración, 0,5 % (D-5); la
densidad de cada unidad, la del modelo de bloques; los 365,25 días por año del calendario (D-19); sin recuperación (R-51: el mineral de la referencia es útil in situ, D-4); el frente de la
calibración, por el azimut de la referencia.
"""

from __future__ import annotations

import datetime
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
calibrate = import_geoblender("reserves.advance_calibrate")
geotiff = import_geoblender("gis.geotiff")
kernel = import_geoblender("reserves.kernel")
materials = import_geoblender("reserves.materials")
params = import_geoblender("reserves.params")
plan_model = import_geoblender("reserves.plan_model")
polygons = import_geoblender("reserves.polygons")
surfaces = import_geoblender("reserves.surfaces")
volumes = import_geoblender("reserves.volumes")

NAME = "CE-022-08"
BANK_NAME = "b"
ENV = bank.ENV_B
TOLERANCE = 0.001
"""D-16 (0.4, DIFF-022b): ±0,1 % al **recuento de bloques** de los avances (relativo a la cifra de la referencia)."""
SURFACE_VOLUME_TOLERANCE = 0.006
"""D-16 (0.4, DIFF-022b): el volumen de las superficies de avance, «dentro de lo que la referencia difiere de sus bloques» (≤ 0,6 %, relativo al volumen de los bloques del avance); el mineral y el
estéril cubicados no tienen tolerancia propia (se dan)."""
CALIBRATION_TOLERANCE_PCT = 0.5
"""La tolerancia de calibración por defecto (D-5, H-5): % del objetivo de cada periodo."""
DAYS_PER_YEAR = 365.25
"""Los días por año del calendario (D-19, ADOPTADO «sin confirmar»)."""
PACE_PP = 0.1
"""Las diferencias de ritmo de la referencia van a un decimal: la comparación admite 0,1 puntos."""
SUM_TOLERANCE = 1e-9
"""El recuento de bloques frente al resumen, relativo."""
ADVANCE_KEYS = ("nombre", "desde", "hasta", "anios", "bloques", "volumen", "mineral", "esteril")
"""Las claves de un avance del resumen por su sentido (las de «claves_avance» en la forma)."""
MODEL_KEYS = ("peso", "litologia", "meta", "malla", "litologias", "x0", "y0", "paso_x", "paso_y", "paso_z", "codigo", "campo", "nombre", "densidad", "aprovechamiento")
"""Las claves del modelo de bloques por su sentido (las de «claves_modelo» en la forma)."""
SWEEP_AZIMUTHS = (0.0, 180.0)
"""Los azimuts que sabe barrer :func:`sweep_of` (por filas: de sur a norte o de norte a sur)."""


@dataclass(frozen=True, slots=True)
class Advance:
    """Un avance de CE-022-08 con las cifras de la referencia: su código, su nombre, el mineral (t) y el estéril (m³)."""

    code: str
    name: str
    ore_t: float
    waste_m3: float


@dataclass(frozen=True, slots=True)
class Expected:
    """Las cifras de la referencia: los ``advances`` con cifra, la diferencia sobre el ritmo medio de los que la tienen (``pace_pct``: código → %) y la mayor diferencia que la propia referencia
    da entre sus superficies y sus bloques (``surfaces_vs_blocks``, relativa)."""

    advances: tuple[Advance, ...]
    pace_pct: Mapping[str, float]
    surfaces_vs_blocks: float

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Expected:
        """Las cifras de ``esperado``; :class:`BankShapeError` si falta alguna o no tiene su tipo."""
        rows = table.get("avances")
        if not isinstance(rows, list) or not rows or not all(isinstance(row, Mapping) for row in rows):
            raise BankShapeError("el fichero de las cifras: «avances» no es una lista de avances")
        advances = tuple(Advance(bank_figures.text(row, "codigo"), bank_figures.text(row, "nombre"), bank_figures.number(row, "mineral_t"), bank_figures.number(row, "esteril_m3"))
                         for row in rows)
        if [item.code for item in advances] != [f"a{number}" for number in range(1, len(advances) + 1)]:
            raise BankShapeError("el fichero de las cifras: los códigos de los avances han de ser a1, a2… en orden")
        pace = bank_figures.section(table, "ritmo_pct")
        if not pace or not all(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) for value in pace.values()):
            raise BankShapeError("el fichero de las cifras: «ritmo_pct» no da números")
        return cls(advances, {str(key): float(value) for key, value in pace.items()}, bank_figures.number(table, "superficies_frente_a_bloques"))


@dataclass(frozen=True, slots=True)
class FrontLayout:
    """El frente de la referencia: su código, su nombre, su dominio y su azimut de avance (0 o 180°)."""

    code: str
    name: str
    domain: str
    azimuth_deg: float


@dataclass(frozen=True, slots=True)
class Layout:
    """Cómo trae el banco la referencia: la zona del frente y sus claves, los patrones de los ficheros, las claves de sus JSON y ``.npz``, el frente y el plan."""

    zone: str
    zone_key: str
    version_key: str
    version_text: re.Pattern[str]
    summary_file: re.Pattern[str]
    assignment_file: str
    assignment_key: str
    advance_prefix: str
    advances_key: str
    advance_keys: Mapping[str, str]
    model_keys: Mapping[str, str]
    unit_base: re.Pattern[str]
    ground_file: re.Pattern[str]
    pit_file: re.Pattern[str]
    advance_surface: re.Pattern[str]
    advance_curves: re.Pattern[str]
    front: FrontLayout
    plan_code: str
    plan_name: str

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Layout:
        """La forma de ``forma``; :class:`BankShapeError` si falta algo o no tiene su tipo."""
        text, pattern, section = bank_figures.text, bank_figures.pattern, bank_figures.section
        advance_keys = section(table, "claves_avance")
        model_keys = section(table, "claves_modelo")
        front, plan = section(table, "frente"), section(table, "plan")
        azimuth = front.get("azimut")
        if isinstance(azimuth, bool) or not isinstance(azimuth, (int, float)) or float(azimuth) not in SWEEP_AZIMUTHS:
            raise BankShapeError("el fichero de las cifras: el azimut del frente es 0 o 180")
        return cls(text(table, "zona"), text(table, "clave_zona"), text(table, "clave_version"), pattern(table, "patron_version", "version"), pattern(table, "patron_resumen"),
                   text(table, "fichero_asignacion"), text(table, "array_asignacion"), text(table, "prefijo_avance"), text(table, "clave_avances"),
                   {key: text(advance_keys, key) for key in ADVANCE_KEYS}, {key: text(model_keys, key) for key in MODEL_KEYS},
                   pattern(table, "patron_base_unidad", "unidad"), pattern(table, "patron_terreno"), pattern(table, "patron_pit"),
                   pattern(table, "patron_superficie_avance", "avance", "version"), pattern(table, "patron_curvas"),
                   FrontLayout(text(front, "codigo"), text(front, "nombre"), text(front, "dominio"), float(azimuth)), text(plan, "codigo"), text(plan, "nombre"))


def private_figures() -> tuple[Expected, Layout]:
    """Las cifras y la forma del banco del fichero privado; :class:`unittest.SkipTest` sin la documentación (:func:`tests.support.bank_figures.figures`)."""
    found = bank_figures.figures(BANK_NAME, NAME)
    return Expected.from_mapping(bank_figures.section(found, "esperado")), Layout.from_mapping(bank_figures.section(found, "forma"))


class NotInBank(BankShapeError):
    """El banco no trae lo que se busca (la comparación se omite con su motivo, no falla)."""


# --- La tolerancia de D-16 ------------------------------------------------------------------------------------------------


def relative(found: float, wanted: float) -> float:
    """La diferencia relativa de ``found`` frente a ``wanted`` (``found / wanted − 1``); ``ValueError`` con una referencia que no es positiva."""
    if not wanted > 0.0:
        raise ValueError(f"la cifra de la referencia ha de ser positiva para compararla (es {wanted!r})")
    return found / wanted - 1.0


def outside(found: Mapping[str, tuple[float, float]], wanted: Sequence[Advance], tolerance: float = TOLERANCE) -> list[str]:
    """Las cifras de ``wanted`` que ``found`` (código de avance → mineral en t y estéril en m³) deja fuera de ``tolerance`` (relativo a la de la referencia) o no trae, como ``código:t`` y ``código:m3``, en el orden de ``wanted``."""
    problems = []
    for item in wanted:
        values = found.get(item.code)
        for label, index, expected in (("t", 0, item.ore_t), ("m3", 1, item.waste_m3)):
            if values is None or abs(relative(float(values[index]), expected)) > tolerance:
                problems.append(f"{item.code}:{label}")
    return problems


def outside_surfaces(found: Mapping[str, float], wanted: Mapping[str, float], tolerance: float = SURFACE_VOLUME_TOLERANCE) -> list[str]:
    """Los códigos de avance de ``wanted`` (volumen de los bloques de cada avance, m³) cuyo volumen cubicado entre superficies en ``found`` queda fuera de ``tolerance`` (relativo al de los bloques: lo que la
    referencia difiere de sus bloques, DIFF-022b) o falta, en el orden de ``wanted``."""
    problems = []
    for code, expected in wanted.items():
        value = found.get(code)
        if value is None or abs(relative(float(value), expected)) > tolerance:
            problems.append(code)
    return problems


# --- La referencia del banco ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Reference:
    """Un avance del resumen de la referencia: nombre, fechas, años (``years``, como los da el resumen), bloques, volumen (m³), mineral (t) y estéril (m³)."""

    name: str
    since: datetime.date
    until: datetime.date
    years: float
    blocks: int
    volume_m3: float
    ore_t: float
    waste_m3: float

    @property
    def days(self) -> int:
        return (self.until - self.since).days


def _json(path: Path) -> Mapping[str, Any]:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise BankShapeError("un JSON de la referencia del banco no se puede leer") from None
    if not isinstance(found, Mapping):
        raise BankShapeError("un JSON de la referencia del banco no es un objeto")
    return found


def _number(row: Mapping[str, Any], key: str, what: str, *, positive: bool = True) -> float:
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0.0 or (positive and value == 0.0):
        raise BankShapeError(f"{what}: «{key}» no es un número{' positivo' if positive else ' ≥ 0'}")
    return float(value)


def _date(row: Mapping[str, Any], key: str, what: str) -> datetime.date:
    try:
        return datetime.date.fromisoformat(str(row.get(key)))
    except ValueError:
        raise BankShapeError(f"{what}: «{key}» no es una fecha AAAA-MM-DD") from None


def read_reference(summary: Mapping[str, Any], layout: Layout) -> tuple[Reference, ...]:
    """Los avances del resumen de la referencia, en su orden. :class:`BankShapeError` con lo que falta, un número que no lo es o fechas que no se siguen."""
    keys = layout.advance_keys
    rows = summary.get(layout.advances_key)
    if not isinstance(rows, Sequence) or isinstance(rows, str) or not rows:
        raise BankShapeError(f"el resumen de los avances del banco no trae «{layout.advances_key}»")
    found = []
    for number, row in enumerate(rows, start=1):
        if not isinstance(row, Mapping):
            raise BankShapeError("un avance del resumen no es un objeto")
        what = f"el avance {number} del resumen"
        since, until = _date(row, keys["desde"], what), _date(row, keys["hasta"], what)
        if until <= since or (found and since != found[-1].until):
            raise BankShapeError(f"{what}: sus fechas no siguen a las del anterior")
        found.append(Reference(str(row.get(keys["nombre"], f"{layout.advance_prefix}{number}")), since, until, _number(row, keys["anios"], what), int(_number(row, keys["bloques"], what)),
                               _number(row, keys["volumen"], what), _number(row, keys["mineral"], what), _number(row, keys["esteril"], what, positive=False)))
    return tuple(found)


@dataclass(frozen=True, slots=True)
class Results:
    """Los resultados de una versión de los avances: su número (``version``), su resumen y la ruta de la asignación de bloques."""

    version: int
    summary: Mapping[str, Any]
    assignment: Path


def front_results(paths: Sequence[Path], layout: Layout) -> tuple[Results, ...]:
    """Los resultados de los avances **del frente** del banco (los de su zona), de la versión menor a la mayor; las copias iguales cuentan como una. :class:`NotInBank` si no hay ninguno;
    :class:`BankShapeError` si una versión no tiene su asignación de bloques o dos versiones distintas llevan el mismo número."""
    grouped: dict[int, list[Path]] = {}
    for path in paths:
        if not layout.summary_file.match(path.name):
            continue
        summary = _json(path)
        if summary.get(layout.zone_key) != layout.zone:
            continue
        match = layout.version_text.match(str(summary.get(layout.version_key, "")))
        if match is None:
            raise BankShapeError("un resumen de avances del frente no dice su versión")
        grouped.setdefault(int(match.group("version")), []).append(path)
    if not grouped:
        raise NotInBank("los avances del frente (un resumen con su zona): ninguno")
    found = []
    for version in sorted(grouped):
        path = bank.one(grouped[version], "el resumen de los avances del frente de una versión")
        assignment = path.with_name(layout.assignment_file)
        if not assignment.is_file():
            raise BankShapeError("una versión de los avances del frente no trae su asignación de bloques")
        found.append(Results(version, _json(path), assignment))
    return tuple(found)


# --- Los bloques ----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class Unit:
    """Una unidad litológica del modelo de bloques: su código en las litologías, su campo (nombre corto), su nombre, su densidad (t/m³) y si es útil (su aprovechamiento es mayor que 0)."""

    code: int
    field: str
    name: str
    density_t_m3: float
    useful: bool


@dataclass(frozen=True, slots=True, eq=False)
class BlockModel:
    """El modelo de bloques de un frente: el mineral de cada bloque en t (``ore_t``, 0 donde no es útil), si el bloque es útil (``useful``), su volumen (``block_m3``), su malla (``origin``: esquina inferior del
    bloque 1,1,1 en ``x``, ``y``; ``step``: ``dx``, ``dy``, ``dz``) y sus unidades de arriba abajo. Los arrays son ``[k, j, i]`` (z, y, x; j = 0 al sur)."""

    ore_t: np.ndarray
    useful: np.ndarray
    block_m3: float
    origin: tuple[float, float]
    step: tuple[float, float, float]
    units: tuple[Unit, ...]

    @property
    def shape(self) -> tuple[int, ...]:
        return tuple(self.ore_t.shape)

    @property
    def footprint(self) -> tuple[float, float, float, float]:
        """La planta: oeste, sur, este y norte (m)."""
        ny, nx = self.shape[1], self.shape[2]
        return self.origin[0], self.origin[1], self.origin[0] + nx * self.step[0], self.origin[1] + ny * self.step[1]


def read_block_model(path: Path, layout: Layout) -> BlockModel:
    """El modelo de bloques de un ``.npz`` con los pesos, las litologías y su descripción (la malla y las litologías con su aprovechamiento). :class:`BankShapeError` si no tiene esa forma (sin
    ``pickle``: nunca se carga un objeto)."""
    keys = layout.model_keys
    try:
        with np.load(path, allow_pickle=False) as data:
            missing = [key for key in (keys["peso"], keys["litologia"], keys["meta"]) if key not in data.files]
            if missing:
                raise BankShapeError("el modelo de bloques no trae " + ", ".join(f"«{key}»" for key in missing))
            weight = np.asarray(data[keys["peso"]], dtype=np.float64)
            lithology = np.asarray(data[keys["litologia"]])
            meta = json.loads(str(data[keys["meta"]]))
    except (OSError, ValueError) as error:
        raise BankShapeError(f"el modelo de bloques no se puede leer ({type(error).__name__})") from None
    if weight.ndim != 3 or weight.shape != lithology.shape:
        raise BankShapeError("el modelo de bloques: los pesos y las litologías no tienen la misma forma de tres dimensiones")
    try:
        grid, kinds = meta[keys["malla"]], meta[keys["litologias"]]
        step = (float(grid[keys["paso_x"]]), float(grid[keys["paso_y"]]), float(grid[keys["paso_z"]]))
        origin = (float(grid[keys["x0"]]), float(grid[keys["y0"]]))
        units = tuple(Unit(int(item[keys["codigo"]]), str(item[keys["campo"]]), str(item[keys["nombre"]]), float(item[keys["densidad"]]), float(item[keys["aprovechamiento"]]) > 0.0)
                      for item in kinds)
    except (KeyError, TypeError, ValueError):
        raise BankShapeError("el modelo de bloques: su descripción no trae la malla y las litologías con su densidad y su aprovechamiento") from None
    if min(step) <= 0.0 or not units:
        raise BankShapeError("el modelo de bloques: la malla o las litologías no son válidas")
    useful = np.isin(lithology, [unit.code for unit in units if unit.useful]) & np.isfinite(weight)
    return BlockModel(np.where(useful, weight, 0.0), useful, step[0] * step[1] * step[2], origin, step, units)


def block_model_of(paths: Sequence[Path], shape: tuple[int, ...], layout: Layout) -> BlockModel:
    """El único modelo de bloques de ``paths`` (``.npz`` con los pesos, las litologías y su descripción) con la forma ``shape`` (la de la asignación de bloques; así no se confunde con el de otro
    frente). :class:`NotInBank` si ninguno."""
    keys = layout.model_keys
    found = []
    for path in paths:
        if path.suffix.lower() != ".npz":
            continue
        try:
            with np.load(path, allow_pickle=False) as data:
                if not {keys["peso"], keys["litologia"], keys["meta"]} <= set(data.files) or tuple(data[keys["peso"]].shape) != tuple(shape):
                    continue
        except (OSError, ValueError):
            continue
        found.append(path)
    if not found:
        raise NotInBank("el modelo de bloques del frente (con la forma de su asignación): ninguno")
    return read_block_model(bank.one(found, "el modelo de bloques del frente"), layout)


def read_assignment(path: Path, layout: Layout) -> np.ndarray:
    """El array de una asignación de bloques (0 sin explotar; n, el avance). :class:`BankShapeError` si no está o no es de enteros."""
    key = layout.assignment_key
    try:
        with np.load(path, allow_pickle=False) as data:
            if key not in data.files:
                raise BankShapeError(f"la asignación de bloques no trae «{key}»")
            found = np.asarray(data[key])
    except (OSError, ValueError):
        raise BankShapeError("la asignación de bloques no se puede leer") from None
    if found.ndim != 3 or found.dtype.kind not in "iu" or int(found.min()) < 0:
        raise BankShapeError("la asignación de bloques no es un array de tres dimensiones de enteros ≥ 0")
    return found


@dataclass(frozen=True, slots=True)
class Tally:
    """El recuento de los bloques de un avance: cuántos (``blocks``), su volumen (m³), el mineral (t) y el estéril (m³)."""

    blocks: int
    volume_m3: float
    ore_t: float
    waste_m3: float


def tally(assignment: np.ndarray, model: BlockModel, advances: Sequence[int]) -> dict[int, Tally]:
    """El recuento de cada avance de ``advances``: **mineral** = Σ peso de sus bloques útiles; **estéril** = sus demás bloques por el volumen del bloque (``math.fsum``). :class:`BankShapeError` si la asignación y el modelo no
    tienen la misma forma."""
    if assignment.shape != model.shape:
        raise BankShapeError("la asignación de bloques y el modelo de bloques no tienen la misma forma")
    found = {}
    for number in advances:
        mask = assignment == number
        blocks = int(mask.sum())
        ore = math.fsum(model.ore_t[mask & model.useful].tolist())
        waste = float((mask & ~model.useful).sum()) * model.block_m3
        found[number] = Tally(blocks, blocks * model.block_m3, ore, waste)
    return found


def outside_count(counted: Mapping[int, Tally], wanted: Sequence[Advance], tolerance: float = TOLERANCE) -> list[str]:
    """Las cifras de ``wanted`` (los avances con cifra de la referencia) que el **recuento de bloques** ``counted`` (número de avance, desde 1 → :class:`Tally`) deja fuera de ``tolerance`` (±0,1 %, D-16) o no trae, como en
    :func:`outside` (``código:t`` y ``código:m3``)."""
    found = {item.code: (counted[number].ore_t, counted[number].waste_m3) for number, item in enumerate(wanted, start=1) if number in counted}
    return outside(found, wanted, tolerance)


@dataclass(frozen=True, slots=True)
class Transfer:
    """Los bloques que pasan del avance ``source`` al ``target`` entre dos asignaciones, con su mineral (t)."""

    source: int
    target: int
    blocks: int
    ore_t: float


def transfers(base: np.ndarray, new: np.ndarray, model: BlockModel) -> tuple[Transfer, ...]:
    """Lo que cambia de avance entre ``base`` y ``new`` (dos asignaciones de la misma forma que el modelo), por pares ``(de, a)`` ordenados, solo entre bloques explotados en las dos; lo que se explota en una y no en la
    otra no se cuenta aquí (:func:`explanation` lo comprueba)."""
    if not (base.shape == new.shape == model.shape):
        raise BankShapeError("las asignaciones y el modelo de bloques no tienen la misma forma")
    found = []
    top = int(max(base.max(), new.max()))
    for source in range(1, top + 1):
        for target in range(1, top + 1):
            if source == target:
                continue
            mask = (base == source) & (new == target)
            if mask.any():
                found.append(Transfer(source, target, int(mask.sum()), math.fsum(model.ore_t[mask].tolist())))
    return tuple(found)


@dataclass(frozen=True, slots=True)
class Explained:
    """Lo que explica la diferencia de un avance entre dos asignaciones: su mineral antes (``base_t``) y después (``new_t``), el que **entra** de otros avances (``into_t``) y el que **sale** a otros (``out_t``), y su
    diferencia ``new_t − base_t`` (t y relativa)."""

    advance: int
    base_t: float
    new_t: float
    into_t: float
    out_t: float

    @property
    def difference_t(self) -> float:
        return self.new_t - self.base_t

    @property
    def difference(self) -> float:
        return relative(self.new_t, self.base_t)

    @property
    def residual_t(self) -> float:
        """Lo que no explican los bloques que cambian de avance (``new − base − (entra − sale)``): 0 si todo lo que cambia son esos bloques."""
        return self.difference_t - (self.into_t - self.out_t)


def explanation(base: Mapping[int, Tally], new: Mapping[int, Tally], moved: Sequence[Transfer]) -> tuple[Explained, ...]:
    """Por avance (en orden), su mineral en ``base`` y en ``new`` y lo que entra y sale con ``moved``: la diferencia de un avance entre las dos asignaciones es lo que entra menos lo que sale (el residuo, 0)."""
    found = []
    for number in sorted(new):
        into = math.fsum(item.ore_t for item in moved if item.target == number)
        out = math.fsum(item.ore_t for item in moved if item.source == number)
        found.append(Explained(number, base[number].ore_t, new[number].ore_t, into, out))
    return tuple(found)


# --- La calibración con el calendario y el resolutor de Geoblender ---------------------------------------------------------


class SweepEvaluator:
    """Un evaluador del resolutor (``advance_calibrate.FrontEvaluator``) que **barre los bloques** en una dirección: ``V(d)`` es el mineral (t) de las filas de bloques que quedan a menos de ``d`` metros del borde de
    partida, interpolado dentro de la fila (continua y no decreciente). No es el frente en bancos: la posición ``d`` es la distancia al borde de partida, a lo largo del azimut de avance."""

    unit = "t"
    zero_at_lower = True

    def __init__(self, ore_by_row_t: Sequence[float], row_m: float) -> None:
        rows = np.asarray(ore_by_row_t, dtype=np.float64)
        if rows.ndim != 1 or not len(rows) or (rows < 0.0).any() or not row_m > 0.0:
            raise ValueError("el barrido necesita una lista no vacía de toneladas por fila ≥ 0 y un ancho de fila positivo")
        self.positions = np.arange(len(rows) + 1, dtype=np.float64) * row_m
        self.cumulative = np.concatenate([[0.0], np.cumsum(rows)])
        self.lower_m = 0.0
        self.upper_m = float(self.positions[-1])

    def evaluate_steps(self, position_m: float):  # type: ignore[no-untyped-def]
        yield
        return float(np.interp(position_m, self.positions, self.cumulative))

    def settle_steps(self, position_m: float):  # type: ignore[no-untyped-def]
        yield


def sweep_of(model: BlockModel, exploited: np.ndarray, azimuth_deg: float) -> SweepEvaluator:
    """El barrido de los bloques ``exploited`` (el array de la asignación > 0) por filas, en el azimut de avance ``azimuth_deg``: 0° de sur a norte y 180° de norte a sur. El mineral de cada fila de
    bloques (j), desde el borde de partida. :class:`ValueError` con otro azimut."""
    if exploited.shape != model.shape:
        raise BankShapeError("la asignación de bloques y el modelo de bloques no tienen la misma forma")
    if azimuth_deg not in SWEEP_AZIMUTHS:
        raise ValueError(f"el barrido por filas solo sabe ir a 0° o a 180°, no a {azimuth_deg!r}")
    by_row = np.where(exploited > 0, model.ore_t, 0.0).sum(axis=(0, 2))
    return SweepEvaluator(by_row if azimuth_deg == 0.0 else by_row[::-1], model.step[1])


def pace_plan(reference: Sequence[Reference], total_t: float, layout: Layout) -> Any:
    """El plan de avances de la comparación (RF-022-08, 10): un periodo por duración por cada avance salvo el último, que es «el resto», con las fechas de la referencia, el frente por su azimut con el
    100 % en cada periodo, la producción **constante** que da ``total_t`` en los años de todo el calendario (``t/año``, útil in situ) y la tolerancia por defecto. :class:`ValueError` con menos de
    dos avances."""
    if len(reference) < 2:
        raise ValueError("el plan de la comparación necesita al menos dos avances")
    codes = [f"a{number}" for number in range(1, len(reference) + 1)]
    total_years = (reference[-1].until - reference[0].since).days / DAYS_PER_YEAR
    periods = tuple(plan_model.Period(code, item.name, "rest" if number == len(reference) else "years", years=None if number == len(reference) else item.days / DAYS_PER_YEAR)
                    for number, (code, item) in enumerate(zip(codes, reference), start=1))
    found = layout.front
    front = plan_model.Front(found.code, found.name, (found.domain,), "azimuth", found.azimuth_deg, shares={code: 100.0 for code in codes})
    return plan_model.Plan(layout.plan_code, layout.plan_name, start_date=reference[0].since.isoformat(), production_t=total_t / total_years, magnitude="t", days_per_year=DAYS_PER_YEAR,
                           tolerance_pct=CALIBRATION_TOLERANCE_PCT, periods=periods, fronts=(front,))


@dataclass(frozen=True, slots=True)
class Calibrated:
    """Lo que da calibrar el plan con un evaluador: las fechas del calendario (``dates``) y el avance del frente en cada periodo (``results``: ``AdvanceResult``), con lo alcanzado **por periodo**."""

    dates: tuple[Any, ...]
    results: tuple[Any, ...]

    def reached_t(self) -> tuple[float, ...]:
        """Lo alcanzado en cada periodo (la diferencia de los acumulados), en t."""
        found, before = [], 0.0
        for item in self.results:
            found.append(item.reached - before)
            before = item.reached
        return tuple(found)


def calibrate_plan(plan: Any, total_t: float, evaluator: Any) -> Calibrated:
    """Calibra ``plan`` (:func:`pace_plan`) con ``evaluator`` y el resolutor de Geoblender (``solve_front_steps``): el calendario con ``total_t`` como lo alcanzable y los objetivos de su frente. Sus rechazos (``ResError``) siguen."""
    dates = calendar.schedule(plan, total=total_t)
    front = plan.fronts[0].code
    targets = tuple(item for item in calendar.front_targets(plan, dates) if item.front == front)
    last = None
    for last in calibrate.solve_front_steps(plan, front, targets, evaluator):
        pass
    if last is None or not isinstance(last.result, calibrate.FrontCalibration):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("la calibración no dio resultado")
    return Calibrated(dates, tuple(last.result.results))


def pace_percent(reference_t: float, objective_t: float) -> float:
    """La diferencia, en %, de lo que consigue un avance frente al objetivo de su periodo (producción constante × sus años): es la del ritmo (t/año) frente al ritmo medio."""
    return 100.0 * relative(reference_t, objective_t)


# --- La cubicación entre superficies con el núcleo de la 011 ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UnitSpec:
    """Una unidad de la columna de la cubicación: su código, su nombre, si es útil, su densidad (t/m³) y su base: un GeoTIFF (``Path``), una cota constante (``float``) o ``None`` (la última, que llega hasta abajo)."""

    code: str
    name: str
    useful: bool
    density_t_m3: float
    base: Path | float | None


@dataclass(frozen=True, slots=True)
class Cubication:
    """Lo que da cubicar de una superficie a otra: el desmonte (m³), el mineral (t, Σ V·ρ de las unidades útiles) y el estéril (m³, el de las unidades que no lo son) y el volumen de cada unidad (m³)."""

    cut_m3: float
    ore_t: float
    waste_m3: float
    by_unit_m3: tuple[float, ...]


def column_of(units: Sequence[UnitSpec]) -> Any:
    """La columna de materiales de ``units`` (de arriba abajo; unidades naturales in situ; papel útil o estéril)."""
    return materials.MaterialColumn(tuple(
        materials.Unit(unit.code, unit.name, "natural", "useful" if unit.useful else "waste", "in_situ",
                       base=None if unit.base is None else (surfaces.SurfaceRef(elevation=unit.base) if isinstance(unit.base, float) else surfaces.SurfaceRef(dataset=f"base_{unit.code}")))
        for unit in units))


def cubicate(start: Path, final: Path, units: Sequence[UnitSpec], temp: Path, *, scope: Sequence[Any] | None = None, tag: str = "c") -> Cubication:
    """Cubica de ``start`` a ``final`` (GeoTIFF; las demás superficies, a la rejilla de ``final``, en ``temp``) con **el núcleo de la 011** (``reserves.volumes.volume_steps``), la columna de ``units`` y su ámbito
    (``scope``: polígonos; ``None``, toda la rejilla); las toneladas, con ``volumes.tonnage_outputs``. Solo lee ``start``, ``final`` y las bases. :class:`BankShapeError` si ``final`` no declara su CRS."""
    last = geotiff.read_geotiff(final)
    crs, vertical = bank.declared(last, "la superficie final")
    column = column_of(units)
    sources = {
        volumes.START: surfaces.grid_source(bank.on_grid(start, last.grid, crs, vertical, temp, f"{tag}_partida", "la superficie de partida"), name="partida", crs=crs, vertical=vertical),
        volumes.FINAL: surfaces.grid_source(final, name="final", crs=crs, vertical=vertical),
    }
    for unit in units:
        if isinstance(unit.base, Path):
            path = bank.on_grid(unit.base, last.grid, crs, vertical, temp, f"{tag}_base_{unit.code}", f"la base de la unidad {unit.name}")
            sources[volumes.base_role(unit.code)] = surfaces.grid_source(path, name=unit.code, crs=crs, vertical=vertical)
        elif isinstance(unit.base, float):
            sources[volumes.base_role(unit.code)] = surfaces.constant_source(unit.base, name=unit.code, crs=crs, vertical=vertical)
    request = volumes.VolumeRequest(f"{NAME} {tag}", surfaces.SurfaceRef(dataset="partida"), surfaces.SurfaceRef(dataset="final"),
                                    scope=None if scope is None else tuple(scope), column=column)
    result = list(volumes.volume_steps(request, sources))[-1].result
    by_unit = tuple(float(value) for value in result.kernel.unit_volume_m3[kernel.ALL][:len(units)])
    densities = {params.density_key(unit.code): unit.density_t_m3 for unit in units}
    weighed = volumes.tonnage_outputs(result.rows, column, densities, name=f"{NAME} {tag}").result
    ore = math.fsum(weighed.row(unit.code).mass_t for unit in units if unit.useful)
    waste = math.fsum(volume for unit, volume in zip(units, by_unit, strict=True) if not unit.useful)
    return Cubication(float(result.cut_m3), ore, waste, by_unit)


def cubicate_advances(ground: Path, finals: Sequence[Path], units: Sequence[UnitSpec], temp: Path, *, scope: Sequence[Any] | None = None) -> tuple[Cubication, ...]:
    """Cubica cada avance: el primero, de ``ground`` (la topografía actual) a su superficie al final del avance; cada siguiente, de la del avance anterior a la suya (``finals``, en orden): lo que se excava en el avance
    (RF-022-15, 22). Con el mineral y el estéril de la columna ``units``. :class:`ValueError` sin superficies."""
    if not finals:
        raise ValueError("cubicar los avances necesita al menos una superficie de avance")
    found = []
    before = ground
    for number, final in enumerate(finals, start=1):
        found.append(cubicate(before, final, units, temp, scope=scope, tag=f"a{number}"))
        before = final
    return tuple(found)


def footprint_scope(model: BlockModel) -> tuple[Any, ...]:
    """La planta del modelo de bloques como ámbito de la cubicación (un rectángulo): la de las superficies «dentro de la planta de los bloques» de la referencia."""
    west, south, east, north = model.footprint
    ring = np.array([[west, south], [east, south], [east, north], [west, north]], dtype=np.float64)
    return (polygons.Polygon(1, "planta", (ring,)),)


def _covers(path: Path, model: BlockModel) -> bool:
    """Si el GeoTIFF ``path`` cubre la planta de los bloques (su rejilla contiene el rectángulo)."""
    try:
        grid = geotiff.read_geotiff(path).grid
    except Exception:  # noqa: BLE001 - un fichero que no se lee no cubre nada
        return False
    west, south, east, north = model.footprint
    return grid.west <= west and grid.north >= north and grid.west + grid.ncols * grid.dx >= east and grid.north - grid.nrows * grid.dy <= south


def unit_specs(paths: Sequence[Path], model: BlockModel, layout: Layout) -> tuple[UnitSpec, ...]:
    """Las unidades de la columna del modelo de bloques, de arriba abajo, con su base (el GeoTIFF de su campo en la malla del modelo; la última, ninguna) y su densidad. :class:`NotInBank` si falta alguna base."""
    candidates = [(match.group("unidad").casefold(), path) for path in paths if path.suffix.lower() in bank.TIFF_SUFFIXES and (match := layout.unit_base.match(path.name))]
    found = []
    for position, unit in enumerate(model.units):
        last = position == len(model.units) - 1
        base: Path | None = None
        if not last:
            named = [path for field, path in candidates if field == unit.field.casefold() and _covers(path, model)]
            if not named:
                raise NotInBank(f"la base de la unidad {position + 1} de {len(model.units)} (su superficie geológica en la malla del modelo de bloques): ninguna")
            base = bank.one(named, f"la base de la unidad {position + 1} de {len(model.units)}")
        found.append(UnitSpec(f"u{position + 1}", unit.name, unit.useful, unit.density_t_m3, base))
    return tuple(found)


def advance_surfaces(paths: Sequence[Path], layout: Layout) -> dict[int, Path]:
    """Las superficies de excavación al final de cada avance del banco (por su patrón), de la versión mayor de cada una: número de avance → GeoTIFF. Vacío si no hay ninguna."""
    best: dict[int, tuple[int, list[Path]]] = {}
    for path in paths:
        match = layout.advance_surface.match(path.name)
        if match:
            number, version = int(match.group("avance")), int(match.group("version"))
            if number not in best or version > best[number][0]:
                best[number] = (version, [])
            if version == best[number][0]:
                best[number][1].append(path)
    return {number: bank.one(group, f"la superficie de excavación del avance {number}") for number, (_, group) in sorted(best.items())}


def curve_files(paths: Sequence[Path], layout: Layout) -> int:
    """Cuántos ficheros del banco son las curvas del plano de un avance (la topografía compuesta del plano, no su excavación)."""
    return sum(1 for path in paths if layout.advance_curves.match(path.name))


# --- La comparación -------------------------------------------------------------------------------------------------------


class AdvancesBankTest(unittest.TestCase):
    """CE-022-08: los avances de la referencia contra el banco, con lo que el banco trae (véase el módulo)."""

    expected: Expected
    layout: Layout
    folder: Path
    everything: list[Path]
    results: tuple[Results, ...]
    reference: tuple[Reference, ...]
    model: BlockModel
    assignment: np.ndarray
    tallies: Mapping[int, Tally]

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = bank.bank_folder(ENV, BANK_NAME)
        cls.expected, cls.layout = private_figures()
        cls.everything = bank.files(cls.folder)
        try:
            cls.results = front_results(cls.everything, cls.layout)
            latest = cls.results[-1]
            cls.reference = read_reference(latest.summary, cls.layout)
            cls.assignment = read_assignment(latest.assignment, cls.layout)
            cls.model = block_model_of(cls.everything, cls.assignment.shape, cls.layout)
        except NotInBank as error:
            raise unittest.SkipTest(f"OMITIDO: {BANK_NAME}: el banco no trae lo de CE-022-08: {error}") from None
        cls.tallies = tally(cls.assignment, cls.model, range(1, len(cls.reference) + 1))

    def test_the_reference_figures_of_the_bank_are_those_of_the_spec(self) -> None:
        """CE-022-08, D-16: el resumen de los avances que trae el banco da, para los avances con cifra, las toneladas de mineral y los m³ de estéril de la referencia dentro de ±0,1 %; escribe cada
        cifra con su diferencia y las de los demás y el total."""
        advances = self.expected.advances
        bank.report(f"{NAME}: la versión {self.results[-1].version} de los avances del frente; {len(self.reference)} avances; la malla de bloques, de {bank.number(self.model.step[0], 1)} × "
                    f"{bank.number(self.model.step[1], 1)} × {bank.number(self.model.step[2], 1)} m")
        found = {}
        for item, spec in zip(self.reference, advances):
            found[spec.code] = (item.ore_t, item.waste_m3)
            bank.report(f"{NAME}: {spec.name}: el banco da {bank.number(item.ore_t, 0)} t y {bank.number(item.waste_m3, 0)} m³; la spec, {bank.number(spec.ore_t, 0)} t "
                        f"({bank.percent(relative(item.ore_t, spec.ore_t), 4)}) y {bank.number(spec.waste_m3, 0)} m³ ({bank.percent(relative(item.waste_m3, spec.waste_m3), 4)})")
        for item in self.reference[len(advances):]:
            bank.report(f"{NAME}: {item.name}: el banco da {bank.number(item.ore_t, 0)} t y {bank.number(item.waste_m3, 0)} m³ (sin cifra en la spec)")
        bank.report(f"{NAME}: total de los avances: {bank.number(math.fsum(item.ore_t for item in self.reference), 0)} t y {bank.number(math.fsum(item.waste_m3 for item in self.reference), 0)} m³")
        self.assertEqual(outside(found, advances), [])

    def test_the_blocks_give_the_reference_figures(self) -> None:
        """CE-022-08, D-16: la asignación de bloques de la versión y el modelo de bloques dan, por avance, los bloques, el volumen, el mineral y el estéril del resumen (≤ 10⁻⁹): el resumen es el recuento de los
        bloques que se ve en el modelo (**no** la cubicación entre superficies); y ese recuento da las cifras de la referencia de los avances con cifra **a ±0,1 %** (DIFF-022b)."""
        for number, item in enumerate(self.reference, start=1):
            counted = self.tallies[number]
            bank.report(f"{NAME}: {item.name}: el recuento de los bloques da {counted.blocks} bloques, {bank.number(counted.volume_m3, 0)} m³, {bank.number(counted.ore_t, 0)} t de mineral y "
                        f"{bank.number(counted.waste_m3, 0)} m³ de estéril; el resumen, {item.blocks}, {bank.number(item.volume_m3, 0)}, {bank.number(item.ore_t, 0)} y {bank.number(item.waste_m3, 0)}")
            with self.subTest(avance=item.name):
                self.assertEqual(counted.blocks, item.blocks)
                for found, wanted in ((counted.volume_m3, item.volume_m3), (counted.ore_t, item.ore_t), (counted.waste_m3, item.waste_m3)):
                    self.assertLessEqual(abs(relative(found, wanted)), SUM_TOLERANCE)
        for item in self.expected.advances:
            number = int(item.code[1:])
            counted = self.tallies[number]
            bank.report(f"{NAME}: {item.name}: el recuento da {bank.number(counted.ore_t, 0)} t ({bank.percent(relative(counted.ore_t, item.ore_t), 4)} frente a {bank.number(item.ore_t, 0)} t) y "
                        f"{bank.number(counted.waste_m3, 0)} m³ ({bank.percent(relative(counted.waste_m3, item.waste_m3), 4)} frente a {bank.number(item.waste_m3, 0)} m³); tolerancia ±{bank.number(TOLERANCE * 100, 1)} % (D-16)")
        self.assertEqual(outside_count(self.tallies, self.expected.advances), [])

    def test_geoblender_calibrates_the_production_proportional_to_time(self) -> None:
        """CE-022-08, HU-022-2, RF-022-12, D-5: con el calendario y el resolutor de Geoblender y un barrido de los bloques en el azimut de la referencia, cada periodo sale proporcional al tiempo (dentro
        del 0,5 % de su objetivo); la referencia queda de ese ritmo medio donde dice el fichero privado (a 0,1 puntos). Escribe cada cifra (la explicación de la diferencia es de la prueba
        siguiente)."""
        total = math.fsum(item.ore_t for item in self.reference)
        plan = pace_plan(self.reference, total, self.layout)
        sweep = sweep_of(self.model, self.assignment, self.layout.front.azimuth_deg)
        self.assertAlmostEqual(sweep.upper_m, self.model.shape[1] * self.model.step[1], places=9)
        self.assertAlmostEqual(float(sweep.cumulative[-1]), total, delta=SUM_TOLERANCE * total)
        done = calibrate_plan(plan, total, sweep)
        reached = done.reached_t()
        bank.report(f"{NAME}: producción constante de {bank.number(plan.production_t, 0)} t/año de mineral (el total, {bank.number(total, 0)} t, en {bank.number(sum(item.years for item in done.dates), 2)} años)")
        for date, advance, result, item in zip(done.dates, done.results, reached, self.reference, strict=True):
            tolerance_t = CALIBRATION_TOLERANCE_PCT / 100.0 * date.target
            bank.report(f"{NAME}: {item.name} (hasta el {date.end.isoformat()}, {bank.number(date.years, 2)} años): Geoblender calibra {bank.number(result, 0)} t con el frente a {bank.number(advance.position_m, 1)} m "
                        f"del borde de partida (objetivo {bank.number(date.target, 0)} t, diferencia {bank.number(result - date.target, 0)} t; tolerancia {bank.number(tolerance_t, 0)} t); la referencia, {bank.number(item.ore_t, 0)} t "
                        f"({bank.number(pace_percent(item.ore_t, date.target), 2)} % del ritmo medio)")
            with self.subTest(avance=item.name):
                self.assertLessEqual(abs(result - date.target), tolerance_t + 1e-6)
        for code, spec in self.expected.pace_pct.items():
            index = int(code[1:]) - 1
            date, item = done.dates[index], self.reference[index]
            with self.subTest(avance=item.name):
                self.assertLessEqual(abs(pace_percent(item.ore_t, date.target) - spec), PACE_PP)

    def test_the_difference_with_the_reference_is_explained_by_the_blocks_that_change_advance(self) -> None:
        """CE-022-08, RF-022-14, D-9: la diferencia de cada avance entre la versión anterior de los avances y la vigente es **lo que entra menos lo que sale** por los bloques que pasan de un avance a
        otro (el residuo es 0). Escribe cada avance y cada traspaso; sin la versión anterior en el banco, se omite con ese motivo."""
        if len(self.results) < 2:
            raise unittest.SkipTest(f"OMITIDO: {BANK_NAME}: el banco no trae la versión anterior de los avances: la diferencia con la vigente no se puede explicar con los bloques que cambian")
        base_assignment = read_assignment(self.results[-2].assignment, self.layout)
        base = tally(base_assignment, self.model, range(1, len(self.reference) + 1))
        moved = transfers(base_assignment, self.assignment, self.model)
        for line in explanation(base, self.tallies, moved):
            name = self.reference[line.advance - 1].name
            bank.report(f"{NAME}: {name}: de la v{self.results[-2].version:02d} a la v{self.results[-1].version:02d} el mineral pasa de {bank.number(line.base_t, 0)} t a {bank.number(line.new_t, 0)} t "
                        f"({bank.number(line.difference_t, 0)} t, {bank.percent(line.difference, 2)}): entran {bank.number(line.into_t, 0)} t y salen {bank.number(line.out_t, 0)} t por bloques que cambian de avance "
                        f"(residuo {bank.number(line.residual_t, 3)} t)")
            with self.subTest(avance=name):
                self.assertAlmostEqual(line.residual_t, 0.0, delta=1e-6)
        for item in moved:
            bank.report(f"{NAME}: {item.blocks} bloques pasan del avance {item.source} al {item.target} ({bank.number(item.ore_t, 0)} t de mineral)")

    def test_the_pit_surfaces_cubicated_with_the_column_match_the_blocks(self) -> None:
        """CE-022-08 (lo que sí trae el banco): de la topografía actual a la superficie del pit final, dentro de la planta de los bloques, con el núcleo de la 011 y la columna de las superficies de las
        unidades, el desmonte queda dentro de la mayor diferencia que la propia referencia da entre sus superficies y sus bloques del volumen de los bloques explotados; el mineral y el estéril, que
        no tienen tolerancia propia, se escriben con su diferencia. **No es D-16.**"""
        try:
            ground = bank.one([path for path in self.everything if self.layout.ground_file.match(path.name)], "la topografía actual")
            pits = [path for path in self.everything if path.suffix.lower() in bank.TIFF_SUFFIXES and self.layout.pit_file.search(path.name) and _covers(path, self.model)]
            final = bank.one(pits, "la superficie del pit final")
            units = unit_specs(self.everything, self.model, self.layout)
        except NotInBank as error:
            raise unittest.SkipTest(f"OMITIDO: {BANK_NAME}: el banco no trae lo de CE-022-08 (superficies del pit): {error}") from None
        with tempfile.TemporaryDirectory(prefix="gbp-") as temp:
            found = cubicate(ground, final, units, Path(temp), scope=footprint_scope(self.model), tag="pit")
        blocks = math.fsum(item.volume_m3 for item in self.tallies.values())
        ore = math.fsum(item.ore_t for item in self.tallies.values())
        waste = math.fsum(item.waste_m3 for item in self.tallies.values())
        limit = self.expected.surfaces_vs_blocks
        bank.report(f"{NAME}: del terreno actual al pit final: desmonte {bank.number(found.cut_m3, 0)} m³ frente a {bank.number(blocks, 0)} m³ de los bloques ({bank.percent(relative(found.cut_m3, blocks), 3)}; la referencia "
                    f"da hasta {bank.percent(limit, 2)} entre sus superficies y sus bloques)")
        bank.report(f"{NAME}: mineral {bank.number(found.ore_t, 0)} t frente a {bank.number(ore, 0)} t ({bank.percent(relative(found.ore_t, ore), 3)}); estéril {bank.number(found.waste_m3, 0)} m³ frente a "
                    f"{bank.number(waste, 0)} m³ ({bank.percent(relative(found.waste_m3, waste), 3)}); columna de {len(units)} unidades")
        self.assertAlmostEqual(math.fsum(found.by_unit_m3), found.cut_m3, delta=1e-9 * found.cut_m3)
        self.assertLessEqual(abs(relative(found.cut_m3, blocks)), limit)

    def test_the_advance_surfaces_need_the_original_inputs(self) -> None:
        """CE-022-08, D-16 (DIFF-022b): cubicar las superficies de excavación al final de cada avance con cifra necesita esas superficies. Si el banco **no** las trae, se **omite** con ese motivo (no cuenta como verde:
        «sin ejecutar con los datos originales») y escribe qué trae en su lugar; si las trae, **cubica de verdad** con el núcleo de la 011 y la columna del modelo de bloques y compara el **volumen** de cada avance con el
        de sus bloques dentro de lo que la referencia difiere de sus bloques (≤ 0,6 %, :func:`outside_surfaces`); el mineral (t) y el estéril (m³) se escriben con su diferencia, sin tolerancia propia."""
        advances = self.expected.advances
        found = advance_surfaces(self.everything, self.layout)
        needed = [number for number in range(1, len(advances) + 1) if number not in found]
        if needed:
            curves = curve_files(self.everything, self.layout)
            reason = (f"el banco no trae las superficies de excavación al final de {', '.join(f'A{number}' for number in needed)} (solo {curves} ficheros de curvas de nivel de sus planos, "
                      "de las que no sale la roca del avance)")
            bank.report(f"{NAME}: la cubicación de las superficies de avance NO se contrasta con Geoblender: {reason}")
            raise unittest.SkipTest(f"OMITIDO: {BANK_NAME}: CE-022-08 sin ejecutar con los datos originales: {reason}; se contrastan solo las cifras de la referencia, el recuento de los bloques, la calibración con la "
                                    "diferencia con la referencia explicada y las superficies del pit (las demás pruebas) y la cubicación entre superficies de avance queda escrita y probada con datos sintéticos "
                                    "(tests/unit/reserves/test_plan_advances_bank.py)")
        ground = bank.one([path for path in self.everything if self.layout.ground_file.match(path.name)], "la topografía actual")
        units = unit_specs(self.everything, self.model, self.layout)
        with tempfile.TemporaryDirectory(prefix="gbp-") as temp:
            cubicated = cubicate_advances(ground, [found[number] for number in range(1, len(advances) + 1)], units, Path(temp), scope=footprint_scope(self.model))
        volumes_found = {}
        volumes_wanted = {}
        for spec, item, counted in zip(advances, cubicated, self.reference[:len(advances)], strict=True):
            volumes_found[spec.code] = item.cut_m3
            volumes_wanted[spec.code] = counted.volume_m3
            bank.report(f"{NAME}: {spec.name}: Geoblender cubica {bank.number(item.cut_m3, 0)} m³ ({bank.percent(relative(item.cut_m3, counted.volume_m3), 4)} frente a {bank.number(counted.volume_m3, 0)} m³ de los "
                        f"bloques; tolerancia ±{bank.number(SURFACE_VOLUME_TOLERANCE * 100, 1)} %, DIFF-022b), {bank.number(item.ore_t, 0)} t de mineral ({bank.percent(relative(item.ore_t, spec.ore_t), 4)} frente a "
                        f"{bank.number(spec.ore_t, 0)} t) y {bank.number(item.waste_m3, 0)} m³ de estéril ({bank.percent(relative(item.waste_m3, spec.waste_m3), 4)} frente a {bank.number(spec.waste_m3, 0)} m³): "
                        "sin tolerancia propia")
        problems = outside_surfaces(volumes_found, volumes_wanted)
        self.assertEqual(problems, [], "volumen de las superficies de avance fuera de lo que la referencia difiere de sus bloques (≤ 0,6 %)")


if __name__ == "__main__":
    unittest.main()
