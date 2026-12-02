# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco de ``tests/banco/b/`` de los rellenos y el balance de tierras (spec 031, T36 y T55; CE-031-07; HU-031-3; RF-031-09, 11, 15, 16; plan 031 §7.2 y S-7; D-9, D-10; ``spec.md`` §1 y §11).

Solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``, con ``GEOBLENDER_BANK_B_DIR``, de solo lectura, la misma de la 022); sin él, se omite y **no cuenta como verde**.
``tests/unit/reserves/test_balance_b_bank.py`` comprueba, con datos sintéticos e inventados y en el «verde», sus ayudas, su cálculo y que se omite.

**Las cifras esperadas y la forma del banco no están aquí** (el código es público): se leen del fichero privado de la documentación (:mod:`tests.support.bank_figures`, recurso ``docs``): las dos zonas,
qué ficheros se buscan, con qué claves y expresiones se leen y qué cifras han de salir. Qué es cada cifra en la referencia lo dice ese fichero, no el código. Sin la documentación, la comparación se
omite con su motivo y **no cuenta como verde**.

El contrato, con dos zonas **a** y **b** de la referencia:

1. **Un destino frente al estéril de la zona a** (``test_geoblender_balances_one_destination_against_the_waste``): el estéril de cada periodo del resumen vigente, con el K de la configuración de la zona, y
   un volumen de la referencia como un destino abierto desde el primer periodo pasan por ``reserves.balance_terms`` y ``reserves.balance_place``: el estéril esponjado y el volumen son los de la referencia
   (a ± 0,1 %, D-9); se coloca lo que cabe; si no cabe todo, el déficit es la diferencia y el aviso sale en el último periodo; el K máximo es el volumen entre el estéril in situ.
2. **Un destino por periodo** (``test_geoblender_reproduces_the_shortfall_per_period``): parejas de capacidad y demanda por periodo, cada destino abierto solo en su periodo con su demanda como
   estéril a colocar: en cada periodo con cifra en el fichero privado, lo que falta es lo de la referencia (a ± 5 %) y el motor lo avisa allí con el déficit acumulado.
3. **Los destinos de la zona b** (``test_geoblender_places_the_waste_of_the_second_zone_by_priority``): los destinos que declare la forma (de un fichero de datos o de un texto), en su orden de prioridad,
   frente al estéril esponjado de la zona b: las cifras leídas son las de la referencia (iguales, mínimas o a ± 0,1 %, según declare), cuadran entre sí como declare y el estéril cabe o no como en ella.
4. **Lo que necesita más entradas** (``test_the_first_pending_part_needs_its_inputs`` y ``test_the_second_pending_part_needs_its_inputs``): partes del criterio que piden otras superficies. Si el banco **no**
   las trae, cada prueba **se omite** (**no cuenta como verde**: queda «sin ejecutar con los datos originales») y no se simula; si algún día las trae, **falla** para que se escriba su lectura.

**La forma del banco** (sin suponer la forma de la carpeta): lo que no está se omite con su motivo; lo que está y no tiene esa forma falla.

**Lo que se declara y no se ajusta**: el K es el de la configuración de cada zona (no es un valor por defecto); la prioridad es el orden que declara la forma; las capacidades y las demandas son las del banco:
**nunca se ajusta un parámetro para que pase**.
"""

from __future__ import annotations

import json
import math
import re
import unittest
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

from tests.banco.a.test_dump_balance import relative, within_volume
from tests.support import bank_figures
from tests.support import bank_folder as bank
from tests.support.bank_folder import BankShapeError
from tests.support.package import import_geoblender

materials = import_geoblender("reserves.materials")
model = import_geoblender("reserves.balance_model")
params = import_geoblender("reserves.params")
place = import_geoblender("reserves.balance_place")
surfaces = import_geoblender("reserves.surfaces")
terms_module = import_geoblender("reserves.balance_terms")

NAME = "CE-031-07"
BANK_NAME = "b"
ENV = bank.ENV_B
DEFICIT_TOLERANCE = 0.05
"""D-9: el déficit a ± 5 % (relativo)."""
VOLUME_TOLERANCE = 0.001
"""D-9: el volumen a ± 0,1 % (relativo)."""
ROUNDING_M3 = 1.0
"""Las cifras del banco van redondeadas al m³."""
SINGLE_DUMP = "destino único"
DATA_DUMP = "destino de datos"
TEXT_DUMP = "destino de texto"
VALUE_SOURCE = "datos"
"""El origen de un destino de la zona b que es el valor leído de un fichero de datos."""

VERSION_TEXT = re.compile(r"(?i)^v(\d+)$")

T = TypeVar("T")


class NotInBank(BankShapeError):
    """El banco no trae lo que se busca (la comparación se omite con su motivo, no falla)."""


# --- La tolerancia de D-9 -------------------------------------------------------------------------------------------------


def within_deficit(found: float, wanted: float, tolerance: float = DEFICIT_TOLERANCE) -> bool:
    """Si ``found`` está a ± ``tolerance`` (relativo, inclusive; D-9: 5 %) de ``wanted``; ``ValueError`` con una referencia que no es positiva."""
    return abs(relative(found, wanted)) <= tolerance * (1.0 + 1e-12)


# --- Las cifras esperadas y la forma del banco (del fichero privado) -------------------------------------------------------


def _numbers(table: Mapping[str, Any], key: str) -> dict[str, float]:
    found = bank_figures.section(table, key)
    return {name: bank_figures.number(found, name) for name in found}


@dataclass(frozen=True, slots=True)
class Expected:
    """Las cifras de la referencia: el K (``k``), el volumen del destino único (``value_a_m3``) y el estéril esponjado de la zona a (``swollen_a_m3``), lo que falta en cada periodo con cifra (``shortfalls``:
    número de periodo → m³), si el destino único admite todo el estéril de la zona a (``a_fits``), el valor de datos de la zona b (``value_b_m3``), las cifras del texto que son volúmenes (``text_volumes``), exactas (``text_exact``) o un mínimo (``text_minimum``) y si el
    estéril de la zona b cabe en sus destinos (``b_fits``)."""

    k: float
    value_a_m3: float
    swollen_a_m3: float
    shortfalls: Mapping[int, float]
    value_b_m3: float
    text_volumes: Mapping[str, float]
    text_exact: Mapping[str, float]
    text_minimum: Mapping[str, float]
    b_fits: bool
    a_fits: bool

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Expected:
        """Las cifras de ``esperado``; :class:`BankShapeError` si falta alguna o no tiene su tipo."""
        number = bank_figures.number
        shortfalls = _numbers(table, "falta_por_periodo_m3")
        if not all(key.isdigit() and int(key) >= 1 for key in shortfalls):
            raise BankShapeError("el fichero de las cifras: «falta_por_periodo_m3» se indexa por el número del periodo")
        fits, fits_a = table.get("cabe_b"), table.get("cabe_a")
        if not isinstance(fits, bool):
            raise BankShapeError("el fichero de las cifras: «cabe_b» no es verdadero o falso")
        if not isinstance(fits_a, bool):
            raise BankShapeError("el fichero de las cifras: «cabe_a» no es verdadero o falso")
        return cls(number(table, "k"), number(table, "valor_a_m3"), number(table, "esteril_a_esponjado_m3"), {int(key): value for key, value in shortfalls.items()}, number(table, "valor_b_m3"),
                   _numbers(table, "texto_volumenes_m3"), _numbers(table, "texto_exactos"), _numbers(table, "texto_minimos"), fits, fits_a)


@dataclass(frozen=True, slots=True)
class ValueSpec:
    """Dónde está una cifra: los ficheros (``files``, su grupo 1 es la versión; manda la mayor) y la ``path`` de claves; un paso puede ser una expresión con el grupo de la versión (manda la mayor)."""

    files: re.Pattern[str]
    path: tuple[str | re.Pattern[str], ...]

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> ValueSpec:
        pattern = bank_figures.pattern(table, "patron_fichero")
        steps = table.get("ruta")
        if pattern.groups < 1 or not isinstance(steps, list) or not steps:
            raise BankShapeError("el fichero de las cifras: una cifra pide «patron_fichero» (con el grupo de la versión) y «ruta»")
        path: list[str | re.Pattern[str]] = []
        for step in steps:
            if isinstance(step, Mapping):
                found = bank_figures.pattern(step, "patron")
                if found.groups < 1:
                    raise BankShapeError("el fichero de las cifras: el patrón de un paso de «ruta» necesita el grupo de la versión")
                path.append(found)
            elif isinstance(step, str) and step:
                path.append(step)
            else:
                raise BankShapeError("el fichero de las cifras: un paso de «ruta» no es una clave ni un patrón")
        return cls(pattern, tuple(path))


@dataclass(frozen=True, slots=True)
class Shape:
    """Cómo trae el banco la referencia: las dos zonas, los ficheros y las claves de los resúmenes y de las configuraciones, las dos cifras (``value_a`` y ``value_b``), las parejas por periodo
    (``pairs``: claves, con ``files`` aparte en ``pair_files``), el texto (``text_files`` y ``text_patterns``, con grupos con nombre), los destinos de la zona b (``dumps_b``: de datos o un grupo del texto),
    las cifras del texto iguales al valor de datos (``equal_to_value_b``), las relaciones que han de cuadrar (``ratios``: numerador, denominador y porcentaje) y los patrones de las dos partes pendientes."""

    zone_a: str
    zone_b: str
    files: Mapping[str, re.Pattern[str]]
    summary: Mapping[str, str]
    config: Mapping[str, str]
    value_a: ValueSpec
    pair_files: re.Pattern[str]
    pairs: Mapping[str, str]
    pair_period: re.Pattern[str]
    value_b: ValueSpec
    text_files: re.Pattern[str]
    text_patterns: tuple[re.Pattern[str], ...]
    dumps_b: tuple[str, ...]
    equal_to_value_b: tuple[str, ...]
    ratios: tuple[tuple[str, str, str], ...]
    pending: tuple[re.Pattern[str], re.Pattern[str]]

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Shape:
        """La forma de ``forma``; :class:`BankShapeError` si falta algo o no tiene su tipo."""
        section, text = bank_figures.section, bank_figures.text

        def keys(source: str, *names: str) -> dict[str, str]:
            found = section(table, source)
            return {name: text(found, name) for name in names}

        named = section(table, "ficheros")
        pairs_table = section(table, "parejas")
        pair_files = bank_figures.pattern(pairs_table, "patron_fichero")
        if pair_files.groups < 1:
            raise BankShapeError("el fichero de las cifras: el patrón de las parejas necesita el grupo de la versión")
        prose = section(table, "texto")
        sources = prose.get("expresiones")
        if not isinstance(sources, list) or not sources:
            raise BankShapeError("el fichero de las cifras: «texto» no trae «expresiones»")
        patterns = tuple(bank_figures.pattern({"expresion": source}, "expresion") for source in sources)
        period = bank_figures.pattern(pairs_table, "patron_periodo")
        if period.groups < 1:
            raise BankShapeError("el fichero de las cifras: «patron_periodo» necesita el grupo del número del periodo")
        names = [name for pattern in patterns for name in pattern.groupindex]
        if len(names) != len(set(names)) or not all(pattern.groupindex for pattern in patterns):
            raise BankShapeError("el fichero de las cifras: las expresiones del texto necesitan grupos con nombres distintos")
        dumps = bank_figures.texts(table, "destinos_b")
        ratios = table.get("razones_pct", [])
        if not isinstance(ratios, list) or not all(isinstance(item, list) and len(item) == 3 and set(item) <= set(names) for item in ratios):
            raise BankShapeError("el fichero de las cifras: «razones_pct» son ternas de grupos del texto")
        equal = bank_figures.texts(table, "iguales_al_valor_b")
        if not set(equal) <= set(names) or not all(item == VALUE_SOURCE or item in names for item in dumps):
            raise BankShapeError("el fichero de las cifras: un destino o una igualdad nombran un grupo que el texto no tiene")
        pending = bank_figures.texts(table, "pendientes")
        if len(pending) != 2:
            raise BankShapeError("el fichero de las cifras: «pendientes» son dos patrones")
        first, second = (bank_figures.pattern({"patron": source}, "patron") for source in pending)
        return cls(text(table, "zona_a"), text(table, "zona_b"), {key: bank_figures.pattern(named, key) for key in ("resumen", "config")},
                   keys("resumen", "zona", "version", "periodos", "nombre", "esteril", "esponjado"), keys("config", "zona", "k", "referencia", "esteril", "esponjado"),
                   ValueSpec.from_mapping(section(table, "valor_a")), pair_files,
                   {name: text(pairs_table, name) for name in ("clave_zona", "lista", "clave_tipo", "tipo", "periodo", "grupo", "capacidad", "demanda")}, period,
                   ValueSpec.from_mapping(section(table, "valor_b")), bank_figures.pattern(prose, "patron_fichero"), patterns, dumps, equal,
                   tuple((item[0], item[1], item[2]) for item in ratios), (first, second))


def private_figures() -> tuple[Expected, Shape]:
    """Las cifras esperadas y la forma del banco del fichero privado; :class:`unittest.SkipTest` sin la documentación (:func:`tests.support.bank_figures.figures`)."""
    found = bank_figures.figures(BANK_NAME, NAME)
    return Expected.from_mapping(bank_figures.section(found, "esperado")), Shape.from_mapping(bank_figures.section(found, "forma"))


# --- La referencia del banco ----------------------------------------------------------------------------------------------


def read_json(path: Path) -> Mapping[str, Any]:
    """El JSON de ``path`` (UTF-8, un objeto); :class:`BankShapeError` sin decir el nombre del fichero."""
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise BankShapeError("un JSON de la referencia del banco no se puede leer") from None
    if not isinstance(found, Mapping):
        raise BankShapeError("un JSON de la referencia del banco no es un objeto")
    return found


def _number(value: object, where: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0.0 or (positive and value == 0.0):
        raise BankShapeError(f"la referencia del banco: «{where}» no es un número{' positivo' if positive else ' ≥ 0'}")
    return float(value)


def _superseded(path: Path) -> bool:
    return path.parent.name.upper().startswith("_SUPERADO")


def _latest(paths: Sequence[Path], pattern: re.Pattern[str], what: str) -> tuple[int, Path]:
    """La versión mayor de los ficheros de ``paths`` con ``pattern`` (su grupo 1 es el número), fuera de las carpetas de lo superado; las copias iguales cuentan como una. :class:`NotInBank` si no hay ninguno."""
    grouped: dict[int, list[Path]] = {}
    for path in paths:
        match = pattern.match(path.name)
        if match and not _superseded(path):
            grouped.setdefault(int(match.group(1)), []).append(path)
    if not grouped:
        raise NotInBank(f"{what}: ninguno")
    version = max(grouped)
    return version, bank.one(grouped[version], what)


@dataclass(frozen=True, slots=True)
class PeriodWaste:
    """El estéril de un periodo de la referencia: su nombre, el estéril in situ (m³) y el esponjado (m³)."""

    name: str
    waste_m3: float
    swollen_m3: float


@dataclass(frozen=True, slots=True)
class ZonePeriods:
    """Los periodos vigentes de una zona: la ``version`` del resumen, el ``k`` de la configuración de la zona, los ``periods`` y el estéril de la referencia de reservas (``reference_waste_m3`` y
    ``reference_swollen_m3``; ``None`` si la configuración no los trae)."""

    version: int
    k: float
    periods: tuple[PeriodWaste, ...]
    reference_waste_m3: float | None = None
    reference_swollen_m3: float | None = None

    @property
    def waste_m3(self) -> float:
        """El estéril in situ de todos los periodos (m³)."""
        return math.fsum(item.waste_m3 for item in self.periods)

    @property
    def swollen_m3(self) -> float:
        """El estéril esponjado de todos los periodos (m³)."""
        return math.fsum(item.swollen_m3 for item in self.periods)


def periods_of(paths: Sequence[Path], zone: str, shape: Shape) -> ZonePeriods:
    """Los periodos de la versión mayor del resumen de la zona ``zone`` con el K de su configuración. :class:`NotInBank` si no hay resumen o configuración de la zona; :class:`BankShapeError` con lo que no es
    un número, un K que no es positivo o un estéril esponjado que no es el estéril por el K (a ± 1 m³ por periodo: el banco redondea al m³)."""
    keys, settings = shape.summary, shape.config
    grouped: dict[int, list[Path]] = {}
    for path in paths:
        if not shape.files["resumen"].match(path.name) or _superseded(path):
            continue
        summary = read_json(path)
        if summary.get(keys["zona"]) != zone:
            continue
        match = VERSION_TEXT.match(str(summary.get(keys["version"], "")))
        if match is None:
            raise BankShapeError("un resumen de periodos no dice su versión")
        grouped.setdefault(int(match.group(1)), []).append(path)
    if not grouped:
        raise NotInBank("los periodos de una zona (un resumen con esa zona): ninguno")
    version = max(grouped)
    summary = read_json(bank.one(grouped[version], "el resumen de los periodos de la zona"))
    configs = [path for path in paths if shape.files["config"].match(path.name) and not _superseded(path) and read_json(path).get(settings["zona"]) == zone]
    if not configs:
        raise NotInBank("la configuración de una zona: ninguna")
    config = read_json(bank.one(configs, "la configuración de la zona"))
    k = _number(config.get(settings["k"]), settings["k"], positive=True)
    rows = summary.get(keys["periodos"])
    if not isinstance(rows, Sequence) or isinstance(rows, str) or not rows:
        raise BankShapeError(f"el resumen de los periodos del banco no trae «{keys['periodos']}»")
    found = []
    for number, row in enumerate(rows, start=1):
        if not isinstance(row, Mapping):
            raise BankShapeError("un periodo del resumen no es un objeto")
        waste = _number(row.get(keys["esteril"]), f"{keys['esteril']} del periodo {number}")
        swollen = _number(row.get(keys["esponjado"]), f"{keys['esponjado']} del periodo {number}")
        if abs(swollen - waste * k) > ROUNDING_M3:
            raise BankShapeError(f"el estéril esponjado del periodo {number} no es su estéril por el K de la zona")
        found.append(PeriodWaste(str(row.get(keys["nombre"], f"Periodo {number}")), waste, swollen))
    reserves = config.get(settings["referencia"])
    reference = reserves if isinstance(reserves, Mapping) else {}
    waste_ref = reference.get(settings["esteril"])
    swollen_ref = reference.get(settings["esponjado"])
    return ZonePeriods(version, k, tuple(found), None if waste_ref is None else _number(waste_ref, settings["esteril"]),
                         None if swollen_ref is None else _number(swollen_ref, settings["esponjado"]))


def value_of(paths: Sequence[Path], spec: ValueSpec, what: str) -> float:
    """La cifra de ``spec`` en la versión mayor de sus ficheros. :class:`NotInBank` si no la trae; :class:`BankShapeError` si lo que hay no es un número ≥ 0."""
    _, path = _latest(paths, spec.files, what)
    found: Any = read_json(path)
    for step in spec.path:
        if not isinstance(found, Mapping):
            raise NotInBank(f"{what}: la referencia no trae esa ruta")
        if isinstance(step, str):
            if step not in found:
                raise NotInBank(f"{what}: la referencia no trae esa ruta")
            found = found[step]
        else:
            versions = {int(match.group(1)): key for key in found if (match := step.match(key))}
            if not versions:
                raise NotInBank(f"{what}: la referencia no trae esa ruta")
            found = found[versions[max(versions)]]
    return _number(found, what)


@dataclass(frozen=True, slots=True)
class PeriodDump:
    """Un destino de un solo periodo: su ``period`` (nombre), su ``capacity_m3`` y la ``demand_m3`` que se le pide colocar."""

    period: str
    capacity_m3: float
    demand_m3: float

    @property
    def shortfall_m3(self) -> float:
        """Lo que falta (m³): la demanda menos la capacidad; 0 si cabe."""
        return max(self.demand_m3 - self.capacity_m3, 0.0)


def period_dumps(paths: Sequence[Path], shape: Shape) -> tuple[PeriodDump, ...]:
    """Las parejas de capacidad y demanda por periodo de la zona a (los elementos del tipo pedido en los ficheros que nombran esa zona), en el orden de los periodos. :class:`NotInBank` si no hay."""
    keys = shape.pairs
    grouped: dict[int, list[Path]] = {}
    for path in paths:
        match = shape.pair_files.match(path.name)
        if match and not _superseded(path) and shape.zone_a in str(read_json(path).get(keys["clave_zona"], "")):
            grouped.setdefault(int(match.group(1)), []).append(path)
    if not grouped:
        raise NotInBank("las parejas por periodo de la zona a: ningún fichero")
    items = read_json(bank.one(grouped[max(grouped)], "las parejas por periodo")).get(keys["lista"])
    if not isinstance(items, Sequence) or isinstance(items, str):
        raise BankShapeError(f"las parejas por periodo del banco no traen «{keys['lista']}»")
    found: dict[int, PeriodDump] = {}
    for item in items:
        if not isinstance(item, Mapping) or item.get(keys["clave_tipo"]) != keys["tipo"]:
            continue
        group = item.get(keys["grupo"])
        match = shape.pair_period.search(str(item.get(keys["periodo"], "")))
        if not isinstance(group, Mapping) or match is None:
            raise BankShapeError("una pareja no trae su periodo o sus cifras")
        number = int(match.group(1))
        if number in found:
            raise BankShapeError("dos parejas son del mismo periodo")
        found[number] = PeriodDump(f"Periodo {number}", _number(group.get(keys["capacidad"]), keys["capacidad"]), _number(group.get(keys["demanda"]), keys["demanda"]))
    if not found:
        raise NotInBank("las parejas por periodo de la zona a: ninguna")
    return tuple(found[number] for number in sorted(found))


def text_of(paths: Sequence[Path], shape: Shape) -> str:
    """El texto del fichero que declara la forma (UTF-8). :class:`NotInBank` si no hay; :class:`BankShapeError` si no se puede leer o hay dos distintos."""
    found = [path for path in paths if shape.text_files.match(path.name)]
    if not found:
        raise NotInBank("el texto de la referencia: ninguno")
    try:
        return bank.one(found, "el texto de la referencia").read_text(encoding="utf-8")
    except (OSError, ValueError):
        raise BankShapeError("el texto de la referencia no se puede leer") from None


def _spanish(text: str) -> float:
    """Un número con el punto como miles y la coma como decimal (``12.345``, ``0,25``)."""
    return float(text.replace(".", "").replace(",", "."))


def text_figures(text: str, shape: Shape) -> dict[str, float]:
    """Las cifras de cada grupo con nombre de las expresiones del texto. :class:`NotInBank` si una expresión no casa; :class:`BankShapeError` si casa con dos cosas distintas."""
    found: dict[str, float] = {}
    for number, pattern in enumerate(shape.text_patterns, start=1):
        names = tuple(pattern.groupindex)
        matches = {tuple(match.group(name) for name in names) for match in pattern.finditer(text)}
        if not matches:
            raise NotInBank(f"el texto de la referencia no trae lo de la expresión {number}")
        if len(matches) > 1:
            raise BankShapeError(f"el texto de la referencia dice dos veces, y distinto, lo de la expresión {number}")
        found.update({name: _spanish(value) for name, value in zip(names, next(iter(matches)), strict=True)})
    return found


def dumps_of_zone_b(value_b_m3: float, figures: Mapping[str, float], periods: Sequence[str], shape: Shape) -> list[Dump]:
    """Los destinos de la zona b que declara la forma, en su orden de prioridad, abiertos en todos los periodos."""
    return [Dump(DATA_DUMP, value_b_m3, tuple(periods)) if source == VALUE_SOURCE else Dump(f"{TEXT_DUMP} {number}", figures[source], tuple(periods))
            for number, source in enumerate(shape.dumps_b, start=1)]


# --- El balance con el motor de la 031 --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Dump:
    """Un destino del cálculo: su ``name``, su capacidad máxima (``capacity_m3``) y los periodos en que está abierto (``periods``). La prioridad es el orden de la lista."""

    name: str
    capacity_m3: float
    periods: tuple[str, ...]


@dataclass(frozen=True, slots=True, eq=False)
class Computed:
    """Lo que da el balance con el motor de la 031: la ``table``, lo que hay que colocar (``demand_m3``, el estéril esponjado y sus ajustes), lo colocado (``placed_m3``), la capacidad (``capacity_m3``), la
    holgura al final (``slack_m3``), el déficit al final (``deficit_m3``), los periodos con aviso y su déficit acumulado (``deficits``), la capacidad cerrada sin usar (``stranded_m3``), el K máximo
    admisible (``kmax``) y lo colocado en cada destino (``by_dump``, en su prioridad)."""

    table: Any
    demand_m3: float
    placed_m3: float
    capacity_m3: float
    slack_m3: float
    deficit_m3: float
    deficits: tuple[tuple[str, float], ...]
    stranded_m3: float
    kmax: float | None
    by_dump: tuple[tuple[str, float], ...]


def _positive_k(k: object) -> float:
    if isinstance(k, bool) or not isinstance(k, (int, float)) or not math.isfinite(k) or k <= 0.0:
        raise ValueError(f"el K ha de ser un número finito > 0, no {k!r}")
    return float(k)


def compute(periods: Sequence[str], waste_m3: Sequence[float], k: float, dumps: Sequence[Dump]) -> Computed:
    """El balance de ``periods`` con el estéril in situ de cada uno (``waste_m3``) y el K ``k`` a todo, frente a ``dumps`` (prioridad creciente en el orden de la lista) con ``reserves.balance_terms`` y
    ``reserves.balance_place``. ``ValueError`` con un K que no es un número positivo o con un estéril por periodo que no es de la misma longitud. Las entradas solo se leen."""
    swell = _positive_k(k)
    if len(periods) != len(waste_m3) or not periods:
        raise ValueError("hace falta el estéril de cada periodo")
    column = materials.MaterialColumn((materials.Unit("est", "Estéril", "natural", "waste", "in_situ", surfaces.SurfaceRef(dataset="base")),
                                       materials.Unit("util", "Útil", "natural", "useful", "in_situ", None)))
    values = {params.swell_key("est"): swell}
    volumes = [model.PeriodVolumes(period, {"est": float(value)}) for period, value in zip(periods, waste_m3, strict=True)]
    found = terms_module.terms(list(periods), volumes, column, values)
    capacities = [model.DumpCapacity(f"DMP-{number:03d}", item.name, number, capacity_m3=item.capacity_m3) for number, item in enumerate(dumps, start=1)]
    openings = [model.Opening(period, capacity.dump) for item, capacity in zip(dumps, capacities, strict=True) for period in item.periods]
    table = place.balance(found.terms, capacities, openings)
    kmax = place.max_admissible_k(found.terms, capacities, openings)
    placed = {capacity.dump: 0.0 for capacity in capacities}
    for item in table.placements:
        placed[item.dump] += item.placed_m3
    deficits = []
    for period in periods:
        value = table.row(period, cumulative=True).deficit_m3 or 0.0
        if value > 1e-6:
            deficits.append((period, value))
    capacity_total = math.fsum(item.capacity_m3 for item in dumps)
    placed_total = math.fsum(placed.values())
    last = table.row(periods[-1], cumulative=True)
    return Computed(table, math.fsum(float(value) * swell for value in waste_m3), placed_total, capacity_total, max(capacity_total - placed_total, 0.0), last.deficit_m3 or 0.0, tuple(deficits),
                    table.stranded_m3, kmax.kmax, tuple((item.name, placed[capacity.dump]) for item, capacity in zip(dumps, capacities, strict=True)))


def compute_period_dumps(dumps: Sequence[PeriodDump], k: float) -> Computed:
    """El balance de un destino por periodo (:func:`period_dumps`): la demanda de cada uno como estéril a colocar (esponjado: ``demanda / k`` in situ por ``k``) y un destino con su capacidad, abierto solo
    en su periodo."""
    swell = _positive_k(k)
    periods = [f"p{number}" for number in range(1, len(dumps) + 1)]
    return compute(periods, [item.demand_m3 / swell for item in dumps], swell, [Dump(item.period, item.capacity_m3, (period,)) for item, period in zip(dumps, periods, strict=True)])


def _against(found: float, wanted: float) -> str:
    return f"{bank.number(found, 1)} m³ frente a {bank.number(wanted, 0)} m³ ({bank.percent(relative(found, wanted), 4)})"


def _needed(source: Callable[[], T]) -> T:
    """Lo que da ``source`` o, si el banco no lo trae, la omisión con su motivo (no cuenta como verde)."""
    try:
        return source()
    except NotInBank as error:
        raise unittest.SkipTest(f"OMITIDO: {BANK_NAME}: el banco no trae lo de {NAME}: {error}") from None


# --- La comparación -------------------------------------------------------------------------------------------------------


class BankBDumpBalanceTest(unittest.TestCase):
    """CE-031-07: el relleno y el balance contra el banco, con lo que el banco trae (véase el módulo)."""

    folder: Path
    everything: list[Path]
    expected: Expected
    shape: Shape

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = bank.bank_folder(ENV, BANK_NAME)
        cls.expected, cls.shape = private_figures()
        cls.everything = bank.files(cls.folder)

    def test_geoblender_balances_one_destination_against_the_waste(self) -> None:
        """CE-031-07, RF-031-09, 11, 15, D-9: el estéril de los periodos de la zona a con su K da el estéril esponjado de la referencia y el destino único, su volumen (los dos a ± 0,1 %); el motor coloca lo
        que cabe; que quepa o no es lo de la referencia, lo que no cabe es la diferencia y su aviso sale solo en el último periodo; el K máximo es el volumen entre el estéril in situ. Escribe cada cifra."""
        wanted, shape = self.expected, self.shape
        zone = _needed(lambda: periods_of(self.everything, shape.zone_a, shape))
        value = _needed(lambda: value_of(self.everything, shape.value_a, "el volumen del destino único"))
        periods = [f"p{number}" for number in range(1, len(zone.periods) + 1)]
        found = compute(periods, [item.waste_m3 for item in zone.periods], zone.k, [Dump(SINGLE_DUMP, value, tuple(periods))])
        bank.report(f"{NAME}: zona a, versión v{zone.version:02d}: {len(zone.periods)} periodos, K = {bank.number(zone.k, 2)}; estéril {bank.number(zone.waste_m3, 0)} m³ in situ y "
                    f"{_against(zone.swollen_m3, wanted.swollen_a_m3)} esponjado")
        bank.report(f"{NAME}: volumen del destino único: {_against(value, wanted.value_a_m3)}")
        bank.report(f"{NAME}: Geoblender coloca {_against(found.placed_m3, wanted.value_a_m3)}; déficit {bank.number(found.deficit_m3, 1)} m³ "
                    f"({bank.percent(found.deficit_m3 / found.demand_m3, 3)} del estéril esponjado); aviso en {', '.join(period for period, _ in found.deficits) or '—'}; "
                    f"K máximo admisible {bank.number(found.kmax or 0.0, 5)}")
        if zone.reference_waste_m3 is not None and zone.reference_swollen_m3 is not None:
            bank.report(f"{NAME}: la configuración de la zona da {bank.number(zone.reference_waste_m3, 0)} m³ de estéril y {bank.number(zone.reference_swollen_m3, 0)} m³ esponjado")
            self.assertAlmostEqual(zone.waste_m3, zone.reference_waste_m3, delta=ROUNDING_M3 * len(zone.periods))
            self.assertAlmostEqual(zone.swollen_m3, zone.reference_swollen_m3, delta=ROUNDING_M3 * len(zone.periods))
        self.assertEqual(zone.k, wanted.k)
        self.assertTrue(within_volume(zone.swollen_m3, wanted.swollen_a_m3))
        self.assertTrue(within_volume(value, wanted.value_a_m3))
        self.assertTrue(within_volume(found.demand_m3, wanted.swollen_a_m3))
        self.assertAlmostEqual(found.placed_m3, min(value, found.demand_m3), delta=1e-9 * value)
        self.assertAlmostEqual(found.deficit_m3, max(found.demand_m3 - value, 0.0), delta=1e-6)
        self.assertEqual(found.demand_m3 <= value, wanted.a_fits)
        self.assertEqual([period for period, _ in found.deficits], [] if wanted.a_fits else [periods[-1]])  # el aviso, solo en el último periodo
        self.assertEqual(found.stranded_m3, 0.0)
        assert found.kmax is not None
        self.assertAlmostEqual(found.kmax, value / zone.waste_m3, delta=1e-9)

    def test_geoblender_reproduces_the_shortfall_per_period(self) -> None:
        """CE-031-07, HU-031-3, RF-031-15, 16, D-9: con un destino por periodo, abierto solo en el suyo, y su demanda como estéril a colocar, en cada periodo con cifra de contraste lo que falta es lo de la referencia (a
        ± 5 %) y el motor avisa en él con el déficit acumulado (también a ± 5 %). Escribe cada periodo."""
        wanted, shape = self.expected, self.shape
        zone = _needed(lambda: periods_of(self.everything, shape.zone_a, shape))
        dumps = _needed(lambda: period_dumps(self.everything, shape))
        found = compute_period_dumps(dumps, zone.k)
        for number, item in enumerate(dumps, start=1):
            row = found.table.row(f"p{number}", cumulative=True)
            bank.report(f"{NAME}: {item.period}: capacidad {bank.number(item.capacity_m3, 0)} m³ y demanda {bank.number(item.demand_m3, 0)} m³: "
                        f"{'faltan ' + bank.number(item.shortfall_m3, 0) + ' m³' if item.shortfall_m3 > 0.0 else 'sobran ' + bank.number(item.capacity_m3 - item.demand_m3, 0) + ' m³'}; "
                        f"déficit acumulado del motor {bank.number(row.deficit_m3 or 0.0, 1)} m³")
        bank.report(f"{NAME}: avisos del motor: " + (", ".join(f"{period}: {bank.number(value, 1)} m³" for period, value in found.deficits) or "ninguno")
                    + f"; al final, déficit {bank.number(found.deficit_m3, 1)} m³ y holgura {bank.number(found.slack_m3, 1)} m³")
        warned = dict(found.deficits)
        for number, value in sorted(wanted.shortfalls.items()):
            with self.subTest(periodo=number):
                short = dumps[number - 1]
                bank.report(f"{NAME}: periodo {number}: faltan {_against(short.shortfall_m3, value)}, tolerancia ± {bank.number(DEFICIT_TOLERANCE * 100, 0)} % (D-9)")
                self.assertTrue(within_deficit(short.shortfall_m3, value))
                self.assertIn(f"p{number}", warned)
                self.assertTrue(within_deficit(warned[f"p{number}"], value))
        for item, (name, placed) in zip(dumps, found.by_dump, strict=True):
            with self.subTest(destino=name):
                self.assertLessEqual(placed, item.capacity_m3 * (1.0 + 1e-9))
        self.assertEqual(found.stranded_m3, 0.0)

    def test_geoblender_places_the_waste_of_the_second_zone_by_priority(self) -> None:
        """CE-031-07, RF-031-09, 11, D-9: las cifras que declara la forma de la zona b son las de la referencia (a ± 0,1 %, iguales o no menores que su mínimo) y cuadran entre sí; el estéril esponjado de
        sus periodos, en sus destinos por orden de prioridad, cabe o no como en la referencia. Escribe cada cifra."""
        wanted, shape = self.expected, self.shape
        zone = _needed(lambda: periods_of(self.everything, shape.zone_b, shape))
        value = _needed(lambda: value_of(self.everything, shape.value_b, "el valor de la zona b"))
        figures = _needed(lambda: text_figures(text_of(self.everything, shape), shape))
        periods = [f"p{number}" for number in range(1, len(zone.periods) + 1)]
        dumps = dumps_of_zone_b(value, figures, periods, shape)
        found = compute(periods, [item.waste_m3 for item in zone.periods], zone.k, dumps)
        bank.report(f"{NAME}: zona b, versión v{zone.version:02d}: estéril {bank.number(zone.waste_m3, 0)} m³ in situ y {bank.number(zone.swollen_m3, 0)} m³ esponjado con K = {bank.number(zone.k, 2)}")
        bank.report(f"{NAME}: valor de datos de la zona b: {_against(value, wanted.value_b_m3)}")
        bank.report(f"{NAME}: cifras leídas: " + ", ".join(f"{name} = {bank.number(figure, 2)}" for name, figure in figures.items()))
        bank.report(f"{NAME}: Geoblender coloca {bank.number(found.placed_m3, 0)} m³ (por prioridad: {', '.join(f'{name} {bank.number(placed, 0)} m³' for name, placed in found.by_dump)}) en "
                    f"{bank.number(found.capacity_m3, 0)} m³ de destinos: holgura {bank.number(found.slack_m3, 0)} m³ ({bank.percent(found.slack_m3 / found.capacity_m3, 2)} de la capacidad), déficit "
                    f"{bank.number(found.deficit_m3, 0)} m³, K máximo {bank.number(found.kmax or 0.0, 4)}")
        self.assertTrue(within_volume(value, wanted.value_b_m3))
        for name, volume in wanted.text_volumes.items():
            with self.subTest(cifra=name):
                self.assertTrue(within_volume(figures[name], volume))
        for name, exact in wanted.text_exact.items():
            with self.subTest(cifra=name):
                self.assertAlmostEqual(figures[name], exact)
        for name, minimum in wanted.text_minimum.items():
            with self.subTest(cifra=name):
                self.assertGreaterEqual(figures[name], minimum)
        for name in shape.equal_to_value_b:
            self.assertAlmostEqual(figures[name], value, delta=ROUNDING_M3)
        for part, whole, percentage in shape.ratios:
            ratio = 100.0 * figures[part] / figures[whole]
            bank.report(f"{NAME}: relación {part}/{whole}: {bank.number(ratio, 3)} %")
            self.assertAlmostEqual(round(ratio, 2), figures[percentage])
        self.assertEqual(zone.k, wanted.k)
        self.assertEqual(found.deficit_m3 <= 1e-6, wanted.b_fits)
        if wanted.b_fits:
            self.assertAlmostEqual(found.placed_m3, found.demand_m3, delta=1e-9 * found.demand_m3)
            self.assertEqual((found.deficit_m3, found.deficits, found.stranded_m3), (0.0, (), 0.0))
        if zone.reference_swollen_m3 is not None:
            self.assertAlmostEqual(zone.swollen_m3, zone.reference_swollen_m3, delta=ROUNDING_M3 * len(zone.periods))
        self.assertEqual(found.by_dump[0][0], dumps[0].name)
        self.assertLessEqual(found.by_dump[0][1], dumps[0].capacity_m3 * (1.0 + 1e-9))

    def _pending(self, number: int) -> None:
        """Una parte pendiente: sin sus entradas se omite; con ellas falla para que se escriba su lectura."""
        found = [path for path in self.everything if self.shape.pending[number - 1].search(path.name)]
        if not found:
            reason = f"el banco no trae las entradas de la parte pendiente {number}"
            bank.report(f"{NAME}: la parte pendiente {number} NO se contrasta con Geoblender: {reason}")
            raise unittest.SkipTest(f"OMITIDO: {BANK_NAME}: {NAME} sin ejecutar con los datos originales: {reason}; la regla de los destinos se prueba con datos sintéticos (CE-031-01 y 02, "
                                    "tests/unit/design/)")
        self.fail(f"el banco trae las entradas de la parte pendiente {number}: {NAME} se puede ejecutar; escriba su lectura (véase el docstring del módulo)")

    def test_the_first_pending_part_needs_its_inputs(self) -> None:
        """CE-031-07, HU-031-3: la primera parte pendiente se omite sin sus entradas (no cuenta como verde) y, con ellas, falla."""
        self._pending(1)

    def test_the_second_pending_part_needs_its_inputs(self) -> None:
        """CE-031-07, D-9: la segunda parte pendiente, igual."""
        self._pending(2)


if __name__ == "__main__":
    unittest.main()
