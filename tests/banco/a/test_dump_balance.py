# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco del relleno y el balance de tierras (spec 031, T35 y T55; CE-031-06; HU-031-4; RF-031-07, 09, 11, 12, 15; plan 031 §7.2 y S-7; D-9, D-10; ``spec.md`` §11).

Solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``, con ``GEOBLENDER_BANK_A_DIR``, de solo lectura); sin él, se omite y **no cuenta como verde**.
``tests/unit/reserves/test_balance_bank.py`` comprueba, con datos sintéticos e inventados y en el «verde», sus ayudas, su cálculo y que se omite.

**Las cifras esperadas y la forma del banco no están aquí** (el código es público): se leen del fichero privado de la documentación (:mod:`tests.support.bank_figures`, recurso ``docs``): el relleno a
cubrir, el K adoptado y la diferencia del balance de la referencia, y con qué claves y nombres los trae el banco. Sin la documentación, la comparación se omite con su motivo y **no cuenta como verde**.

**CE-031-06** pide que, con el banco, el relleno de la versión vigente por prioridades de zona con el K de la referencia dé el relleno a cubrir (a ± 0,1 %) y la diferencia de su balance (a ± 1.000 m³,
D-9), sin rellenar lo que no se puede rellenar ni tapar lo protegido. **Lo que se ejecuta aquí con los datos originales** y **lo que no** (dicho al ejecutarla, sin nombrar ningún fichero, unidad o
versión):

1. **Ejecutado — las cifras de la referencia** (``test_the_reference_figures_of_the_bank_are_those_of_the_spec``): el relleno a cubrir, el K adoptado y la diferencia del balance del banco son los del
   fichero privado y el banco es coherente consigo mismo: las partidas del relleno suman lo que hay que cubrir y los volúmenes por unidad de sus fases suman su estéril in situ (a ± 1 m³: el banco
   redondea a m³ cada cifra).
2. **Ejecutado — el balance con el motor de la 031** (``test_geoblender_places_the_waste_by_priority_and_leaves_the_balance_of_the_spec``): el estéril in situ de cada unidad y fase (sin las unidades
   útiles) con el K del banco, el excedente declarado (H-21; en la última fase) y las partidas del relleno como destinos de prioridad creciente en el orden del fichero (**declarada**: el banco no trae la
   prioridad de cada zona; no cambia ninguna cifra mientras todo quepa) pasan por ``reserves.balance_terms`` y ``reserves.balance_place``: lo colocado queda a ± 0,1 % del relleno a cubrir, la holgura
   (capacidad menos lo colocado) a ± 1.000 m³ de la diferencia de la referencia, el K máximo admisible a ± 0,0005 del K necesario del banco (da tres decimales), sin déficit en ninguna fase ni capacidad
   cerrada sin usar.
3. **NO ejecutado — las zonas que no se rellenan ni se tapan** (``test_the_zones_of_the_destination_need_the_original_inputs``): comprobarlo con el destino de la 031 (``des.dump``) necesita la rejilla
   del banco en **celdas cuadradas** (la envolvente se calcula en celdas cuadradas, ADR-0014) y las zonas «sin relleno» e «intocable» de la 012. Sin ellas no hay qué comprobar y **no se inventan**: la
   prueba **se omite** con ese motivo (**no cuenta como verde**: CE-031-06 queda, en esto, «sin ejecutar con los datos originales», como CE-017-10 y CE-022-07); si algún día la rejilla es cuadrada,
   **falla** en vez de seguir omitiéndose: entonces se escribe su lectura. La regla se prueba con datos sintéticos en CE-031-05 (T09).

**Lo que se declara y no se ajusta**: las unidades útiles y el K son los de la referencia (los del fichero privado); el excedente va en la última fase y la re-excavación declarada es 0; la prioridad de
cada partida, su orden en el fichero; ninguna partida se abre o se cierra por periodo (todas abiertas desde la primera fase). Los K máximos y la holgura son los de Geoblender: **nunca se ajusta un
parámetro para que pase**.
"""

from __future__ import annotations

import json
import math
import re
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

geotiff = import_geoblender("gis.geotiff")
materials = import_geoblender("reserves.materials")
model = import_geoblender("reserves.balance_model")
params = import_geoblender("reserves.params")
place = import_geoblender("reserves.balance_place")
surfaces = import_geoblender("reserves.surfaces")
terms_module = import_geoblender("reserves.balance_terms")

NAME = "CE-031-06"
BANK_NAME = "a"
VOLUME_TOLERANCE = 0.001
"""D-9: el volumen a ± 0,1 % (relativo)."""
BALANCE_TOLERANCE_M3 = 1000.0
"""D-9: el balance a ± 1.000 m³."""
K_ROUNDING = 0.0005
"""El K necesario de la referencia va a tres decimales: medio milésimo de redondeo."""
ROUNDING_M3 = 1.0
"""Las cifras del banco van redondeadas al m³ (y suman con ese redondeo)."""
DELETE = object()
"""Un valor que las pruebas sintéticas usan para quitar una clave (no es de la comparación)."""



class NotInBank(BankShapeError):
    """El banco no trae lo que se busca (la comparación se omite con su motivo, no falla)."""


# --- Las tolerancias de D-9 -----------------------------------------------------------------------------------------------


def relative(found: float, wanted: float) -> float:
    """La diferencia relativa de ``found`` frente a ``wanted`` (``found / wanted − 1``); ``ValueError`` con una referencia que no es positiva."""
    if not wanted > 0.0:
        raise ValueError(f"la cifra de la referencia ha de ser positiva para compararla (es {wanted!r})")
    return found / wanted - 1.0


def within_volume(found: float, wanted: float, tolerance: float = VOLUME_TOLERANCE) -> bool:
    """Si ``found`` está a ± ``tolerance`` (relativo, inclusive; D-9: 0,1 %) de ``wanted``."""
    return abs(relative(found, wanted)) <= tolerance * (1.0 + 1e-12)


def within_balance(found: float, wanted: float, tolerance_m3: float = BALANCE_TOLERANCE_M3) -> bool:
    """Si ``found`` está a ± ``tolerance_m3`` m³ (inclusive; D-9: 1.000) de ``wanted``."""
    return abs(found - wanted) <= tolerance_m3 * (1.0 + 1e-12)


# --- Las cifras esperadas y la forma del banco (del fichero privado) -------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Expected:
    """Las cifras de la referencia que pide el criterio: el relleno a cubrir (``fill_m3``), la diferencia de su balance (``balance_m3``) y el K adoptado (``k``)."""

    fill_m3: float
    balance_m3: float
    k: float

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Expected:
        """Las cifras de ``esperado``; :class:`BankShapeError` si falta alguna o no es un número positivo."""
        return cls(bank_figures.number(table, "relleno_m3"), bank_figures.number(table, "balance_m3"), bank_figures.number(table, "k"))


@dataclass(frozen=True, slots=True)
class Shape:
    """Cómo trae el banco la referencia: las unidades útiles (no cuentan en el balance), la expresión de las claves de las fases (su grupo 1 es el número), las claves de cada dato y los patrones de
    los nombres de sus ficheros (``files``: ``cubicacion``, ``lamina`` y ``relleno``)."""

    useful_units: tuple[str, ...]
    phase_key: re.Pattern[str]
    volumes_key: str
    fills_key: str
    not_partidas: tuple[str, ...]
    balance_key: str
    sterile_key: str
    demand_key: str
    surplus_key: str
    k_key: str
    k_needed_key: str
    adopted_key: str
    difference_key: str
    files: Mapping[str, re.Pattern[str]]

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Shape:
        """La forma de ``forma``; :class:`BankShapeError` si falta algo o no tiene su tipo."""
        text = bank_figures.text
        phase = bank_figures.pattern(table, "patron_fase")
        if phase.groups < 1:
            raise BankShapeError("el fichero de las cifras: «patron_fase» necesita el grupo del número de la fase")
        named = bank_figures.section(table, "ficheros")
        files = {key: bank_figures.pattern(named, key) for key in ("cubicacion", "lamina", "relleno")}
        return cls(bank_figures.texts(table, "unidades_utiles"), phase, text(table, "clave_volumenes"), text(table, "clave_rellenos"), bank_figures.texts(table, "no_son_partidas"),
                   text(table, "clave_balance"), text(table, "clave_esteril"), text(table, "clave_demanda"), text(table, "clave_excedente"), text(table, "clave_k"), text(table, "clave_k_necesario"),
                   text(table, "clave_con_k"), text(table, "clave_diferencia"), files)


def private_figures() -> tuple[Expected, Shape]:
    """Las cifras esperadas y la forma del banco del fichero privado; :class:`unittest.SkipTest` sin la documentación (:func:`tests.support.bank_figures.figures`)."""
    found = bank_figures.figures(BANK_NAME, NAME)
    return Expected.from_mapping(bank_figures.section(found, "esperado")), Shape.from_mapping(bank_figures.section(found, "forma"))


# --- La referencia del banco ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Phase:
    """Una fase de la referencia como periodo del balance: su ``period`` (``p<n>``, con el número de su clave), el nombre de su ``key`` en el banco y su estéril in situ por unidad (``units``: nombre
    de la unidad → m³; sin las unidades útiles)."""

    period: str
    key: str
    units: Mapping[str, float]

    @property
    def sterile_m3(self) -> float:
        """El estéril in situ de la fase (m³)."""
        return math.fsum(self.units.values())


@dataclass(frozen=True, slots=True)
class Partida:
    """Una partida del relleno de la referencia: su ``name`` (la clave del banco) y su ``volume_m3``."""

    name: str
    volume_m3: float


@dataclass(frozen=True, slots=True)
class Reference:
    """Lo que el banco da del balance de la referencia: las ``phases`` (el estéril in situ por unidad), las ``partidas`` del relleno, el estéril in situ (``sterile_m3``), lo que hay que cubrir
    (``demand_m3``), el excedente declarado (``surplus_m3``), el K adoptado (``k``), el K necesario (``k_needed``; ``None`` si no lo da) y la diferencia del balance (``difference_m3``)."""

    phases: tuple[Phase, ...]
    partidas: tuple[Partida, ...]
    sterile_m3: float
    demand_m3: float
    surplus_m3: float
    k: float
    difference_m3: float
    k_needed: float | None = None

    @property
    def listed_sterile_m3(self) -> float:
        """El estéril in situ que suman los volúmenes por unidad de todas las fases (m³)."""
        return math.fsum(item.sterile_m3 for item in self.phases)

    @property
    def partidas_m3(self) -> float:
        """Lo que suman las partidas del relleno (m³)."""
        return math.fsum(item.volume_m3 for item in self.partidas)


def _number(value: object, where: str, *, non_negative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise BankShapeError(f"la referencia del banco: «{where}» no es un número")
    if non_negative and value < 0.0:
        raise BankShapeError(f"la referencia del banco: «{where}» es negativo")
    return float(value)


def _section(table: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    found = table.get(key)
    if not isinstance(found, Mapping):
        raise BankShapeError(f"la referencia del banco no trae «{key}»")
    return found


def _volume_groups(item: Mapping[str, Any], key: str, depth: int = 0) -> list[Mapping[str, Any]]:
    """Los volúmenes por unidad de una fase (su clave, ``key``): el suyo y los de sus grupos (a lo sumo dos niveles)."""
    found = []
    volumes = item.get(key)
    if isinstance(volumes, Mapping):
        found.append(volumes)
    if depth < 2:
        for value in item.values():
            if isinstance(value, Mapping) and value is not volumes:
                found.extend(_volume_groups(value, key, depth + 1))
    return found


def _phases(table: Mapping[str, Any], shape: Shape) -> tuple[Phase, ...]:
    keys = sorted((key for key in table if shape.phase_key.match(key)), key=lambda key: int(shape.phase_key.match(key).group(1)))  # type: ignore[union-attr]
    if not keys:
        raise BankShapeError("la referencia del banco no trae fases")
    found = []
    for key in keys:
        item = table[key]
        groups = _volume_groups(item, shape.volumes_key) if isinstance(item, Mapping) else []
        if not groups:
            raise BankShapeError("la referencia del banco: una fase no trae sus volúmenes por unidad")
        units: dict[str, float] = {}
        for group in groups:
            for unit, value in group.items():
                if unit in shape.useful_units:
                    _number(value, f"{unit}", non_negative=True)
                    continue
                units[unit] = units.get(unit, 0.0) + _number(value, f"{unit}", non_negative=True)
        found.append(Phase(f"p{int(shape.phase_key.match(key).group(1))}", key, units))  # type: ignore[union-attr]
    if len({item.period for item in found}) != len(found):
        raise BankShapeError("la referencia del banco: dos fases tienen el mismo número")
    return tuple(found)


def reference_of(table: Mapping[str, Any], shape: Shape) -> Reference:
    """La referencia del balance de la tabla de cubicación del banco, con la forma ``shape``: las fases con su estéril por unidad, las partidas, las cifras del balance y el K. :class:`BankShapeError` con
    lo que falta o no es un número; nada se corrige (lo que no suma lo dice la comparación)."""
    phases = _phases(table, shape)
    fills = _section(table, shape.fills_key)
    partidas = tuple(Partida(str(name), _number(value, name, non_negative=True)) for name, value in fills.items() if name not in shape.not_partidas)
    if not partidas:
        raise BankShapeError(f"la referencia del banco no trae partidas de relleno (en «{shape.fills_key}»)")
    balance = _section(table, shape.balance_key)
    adopted = _section(balance, shape.adopted_key)
    needed = balance.get(shape.k_needed_key)
    return Reference(phases, partidas, _number(balance.get(shape.sterile_key), shape.sterile_key, non_negative=True),
                     _number(balance.get(shape.demand_key), shape.demand_key, non_negative=True),
                     _number(balance.get(shape.surplus_key), shape.surplus_key, non_negative=True), _number(balance.get(shape.k_key), shape.k_key),
                     _number(adopted.get(shape.difference_key), shape.difference_key), None if needed is None else _number(needed, shape.k_needed_key))


def cubicacion_file(paths: Sequence[Path], shape: Shape) -> Path:
    """El JSON de la cubicación de la versión vigente del banco (su patrón, en la forma privada; las copias iguales cuentan como una). :class:`NotInBank` si no hay ninguno y :class:`BankShapeError` si hay varios distintos."""
    found = [path for path in paths if shape.files["cubicacion"].match(path.name)]
    if not found:
        raise NotInBank("la cubicación de la versión vigente: ninguna")
    return bank.one(found, "la cubicación de la versión vigente")


def read_json(path: Path) -> Mapping[str, Any]:
    """El JSON de ``path`` (UTF-8, un objeto); :class:`BankShapeError` sin decir el nombre del fichero."""
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise BankShapeError("un JSON de la referencia del banco no se puede leer") from None
    if not isinstance(found, Mapping):
        raise BankShapeError("un JSON de la referencia del banco no es un objeto")
    return found


# --- El balance con el motor de la 031 --------------------------------------------------------------------------------------


def unit_code(name: str) -> str:
    """El código de columna de una unidad del banco (``[a-z][a-z0-9_]*``): su nombre en minúsculas, sin acentos ni signos."""
    plain = re.sub(r"[^a-z0-9]+", "_", name.lower().encode("ascii", "ignore").decode("ascii")).strip("_")
    return plain if plain and plain[0].isalpha() else f"u_{plain}"


def _ref(name: str) -> Any:
    return surfaces.SurfaceRef(dataset=name)


@dataclass(frozen=True, slots=True, eq=False)
class Computed:
    """Lo que da el balance de la referencia con el motor de la 031: la ``table`` (con sus hallazgos), lo colocado en total (``placed_m3``), la capacidad de las partidas (``capacity_m3``), la holgura al final
    (``slack_m3`` = capacidad − colocado), el déficit al final (``deficit_m3``), la capacidad cerrada sin usar (``stranded_m3``), el K máximo admisible del último periodo (``kmax``) y lo colocado en cada
    partida (``by_dump``: nombre → m³, en su prioridad)."""

    table: Any
    placed_m3: float
    capacity_m3: float
    slack_m3: float
    deficit_m3: float
    stranded_m3: float
    kmax: float | None
    by_dump: tuple[tuple[str, float], ...]


def compute(reference: Reference, *, k: float | None = None, surplus_m3: float | None = None) -> Computed:
    """El balance de ``reference`` con ``reserves.balance_terms`` y ``reserves.balance_place`` (véase el módulo, punto 2): un periodo por fase, el K ``k`` (el del banco si no se da) a todo el estéril, el
    excedente ``surplus_m3`` (el del banco si no se da) declarado en el último periodo y una partida como destino de prioridad creciente, abiertos todos desde el primer periodo. ``ValueError`` con un K que no
    es un número positivo. Las entradas solo se leen."""
    swell = reference.k if k is None else k
    if isinstance(swell, bool) or not isinstance(swell, (int, float)) or not math.isfinite(swell) or swell <= 0.0:
        raise ValueError(f"el K ha de ser un número finito > 0, no {swell!r}")
    surplus = reference.surplus_m3 if surplus_m3 is None else surplus_m3
    names = sorted({unit for item in reference.phases for unit in item.units})
    codes = {name: unit_code(name) for name in names}
    if len(set(codes.values())) != len(codes):
        raise BankShapeError("la referencia del banco: dos unidades tienen el mismo código")
    column = materials.MaterialColumn((*(materials.Unit(codes[name], name, "natural", "waste", "in_situ", _ref("base")) for name in names),
                                       materials.Unit("util", "Útil", "natural", "useful", "in_situ", None)))
    values = {params.swell_key(code): float(swell) for code in codes.values()}
    periods = [item.period for item in reference.phases]
    volumes = [model.PeriodVolumes(item.period, {codes[name]: value for name, value in item.units.items()}) for item in reference.phases]
    adjustments = [model.Adjustment(periods[-1], float(surplus), 0.0)]
    found = terms_module.terms(periods, volumes, column, values, adjustments=adjustments)
    capacities = [model.DumpCapacity(f"DMP-{number:03d}", item.name, number, capacity_m3=item.volume_m3) for number, item in enumerate(reference.partidas, start=1)]
    openings = [model.Opening(period, capacity.dump) for period in periods for capacity in capacities]
    table = place.balance(found.terms, capacities, openings)
    kmax = place.max_admissible_k(found.terms, capacities, openings)
    last = table.row(periods[-1], cumulative=True)
    placed = {capacity.dump: 0.0 for capacity in capacities}
    for item in table.placements:
        placed[item.dump] += item.placed_m3
    capacity_total = math.fsum(item.volume_m3 for item in reference.partidas)
    placed_total = math.fsum(placed.values())
    return Computed(table, placed_total, capacity_total, max(capacity_total - placed_total, 0.0), last.deficit_m3 or 0.0, table.stranded_m3, kmax.kmax,
                    tuple((item.name, placed[capacity.dump]) for item, capacity in zip(reference.partidas, capacities, strict=True)))


# --- Lo que el banco no trae para las zonas del destino -------------------------------------------------------------------


def restriction_gaps(dx: float, dy: float) -> list[str]:
    """Lo que falta para comprobar con el destino de la 031 las zonas que no se rellenan ni se tapan (véase el módulo, punto 3), como frases; vacío si no falta nada: la rejilla de celdas
    cuadradas (``dx`` y ``dy``, los pasos de la rejilla del banco en m; ADR-0014)."""
    problems = []
    if not math.isclose(dx, dy, rel_tol=1e-12, abs_tol=0.0):
        problems.append(f"la rejilla del banco no es de celdas cuadradas ({bank.number(dx, 6)} × {bank.number(dy, 6)} m) y el destino de la 031 las pide cuadradas (ADR-0014)")
    return problems


def overlap_with(fill: np.ndarray, mask: np.ndarray, cell_area_m2: float) -> tuple[int, float]:
    """Cuánto rellena la referencia (``fill``: espesor de relleno, m, ``NaN`` sin dato) sobre ``mask`` (las celdas con dato mayor que 0): las celdas con espesor > 0 y su volumen (m³) con el área de celda
    real ``cell_area_m2``. ``ValueError`` si no son de la misma forma."""
    thickness = np.asarray(fill, dtype=np.float64)
    wanted = np.asarray(mask, dtype=np.float64)
    if thickness.shape != wanted.shape:
        raise ValueError("el relleno y la máscara son de la misma rejilla")
    inside = np.isfinite(thickness) & (thickness > 0.0) & np.isfinite(wanted) & (wanted > 0.0)
    return int(np.count_nonzero(inside)), float(math.fsum(thickness[inside].tolist())) * cell_area_m2


# --- La comparación -------------------------------------------------------------------------------------------------------


def _text_of(found: float, wanted: float) -> str:
    return f"{bank.number(found, 1)} m³ frente a {bank.number(wanted, 0)} m³ ({bank.percent(relative(found, wanted), 4)})"


class DumpBalanceBankTest(unittest.TestCase):
    """CE-031-06: el relleno y el balance de la referencia contra el banco, con lo que el banco trae (véase el módulo)."""

    folder: Path
    everything: list[Path]
    version: Path
    reference: Reference
    expected: Expected

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = bank.bank_folder()
        cls.expected, shape = private_figures()
        cls.shape = shape
        cls.everything = bank.files(cls.folder)
        try:
            version = bank.find_version(cls.folder)
        except BankShapeError as error:
            raise unittest.SkipTest(f"OMITIDO: a: el banco no trae lo de CE-031-06: {error}") from None
        cls.version = version
        inside = [path for path in cls.everything if version in path.parents]
        try:
            source = cubicacion_file(inside, shape)
        except NotInBank as error:
            raise unittest.SkipTest(f"OMITIDO: a: el banco no trae lo de CE-031-06: {error}") from None
        cls.reference = reference_of(read_json(source), shape)

    def test_the_reference_figures_of_the_bank_are_those_of_the_spec(self) -> None:
        """CE-031-06, D-9: el relleno a cubrir del banco es el de la referencia (a ± 0,1 %), su K adoptado el de la referencia y la diferencia de su balance la de la referencia (a ± 1.000 m³); y el banco
        es coherente consigo mismo: las partidas del relleno suman lo que hay que cubrir y los volúmenes por unidad de sus fases suman su estéril in situ (a ± 1 m³: cada cifra va redondeada). Escribe
        cada cifra con su diferencia."""
        found, wanted = self.reference, self.expected
        bank.report(f"{NAME}: el banco da {_text_of(found.demand_m3, wanted.fill_m3)} de relleno a cubrir; K adoptado {bank.number(found.k, 2)}; diferencia del balance {bank.number(found.difference_m3, 0)} m³ "
                    f"(la de la spec, {bank.number(wanted.balance_m3, 0)} m³)")
        bank.report(f"{NAME}: {len(found.phases)} fases y {len(found.partidas)} partidas de relleno; las partidas suman {bank.number(found.partidas_m3, 0)} m³; el estéril in situ del banco, "
                    f"{bank.number(found.sterile_m3, 0)} m³, y el de la suma de sus unidades, {bank.number(found.listed_sterile_m3, 0)} m³")
        self.assertTrue(within_volume(found.demand_m3, wanted.fill_m3))
        self.assertEqual(found.k, wanted.k)
        self.assertTrue(within_balance(found.difference_m3, wanted.balance_m3))
        self.assertTrue(within_volume(found.partidas_m3, found.demand_m3))
        self.assertAlmostEqual(found.listed_sterile_m3, found.sterile_m3, delta=ROUNDING_M3 * len(found.phases))

    def test_geoblender_places_the_waste_by_priority_and_leaves_the_balance_of_the_spec(self) -> None:
        """CE-031-06, RF-031-09, 11, 12, 15, D-9: el estéril in situ de cada unidad y fase del banco con su K, el excedente declarado y las partidas del relleno como destinos por prioridad pasan por el
        motor de la 031: lo colocado queda a ± 0,1 % del relleno de la referencia, la holgura a ± 1.000 m³ de su diferencia, el K máximo admisible a ± 0,0005 de su K necesario, sin déficit en ninguna
        fase ni capacidad cerrada sin usar, y ninguna partida con más de su volumen. Escribe cada cifra con su diferencia."""
        wanted = self.expected
        found = compute(self.reference)
        bank.report(f"{NAME}: Geoblender coloca {_text_of(found.placed_m3, wanted.fill_m3)} en {bank.number(found.capacity_m3, 0)} m³ de partidas con K = {bank.number(self.reference.k, 2)} y "
                    f"{bank.number(self.reference.surplus_m3, 0)} m³ de excedente declarado")
        bank.report(f"{NAME}: holgura (balance) de {bank.number(found.slack_m3, 2)} m³ frente a {bank.number(wanted.balance_m3, 0)} m³ (diferencia {bank.number(found.slack_m3 - wanted.balance_m3, 2)} m³; "
                    f"tolerancia ± {bank.number(BALANCE_TOLERANCE_M3, 0)} m³); déficit {bank.number(found.deficit_m3, 1)} m³; capacidad cerrada sin usar {bank.number(found.stranded_m3, 1)} m³")
        needed = self.reference.k_needed
        bank.report(f"{NAME}: K máximo admisible {bank.number(found.kmax or 0.0, 5)}; el K necesario del banco, "
                    f"{'—' if needed is None else bank.number(needed, 3)}")
        for name, placed in found.by_dump:
            bank.report(f"{NAME}: partida {name}: {bank.number(placed, 1)} m³ colocados (por su prioridad: el orden del banco)")
        self.assertTrue(within_volume(found.placed_m3, wanted.fill_m3))
        self.assertTrue(within_balance(found.slack_m3, wanted.balance_m3))
        self.assertEqual(found.deficit_m3, 0.0)
        self.assertEqual(found.stranded_m3, 0.0)
        self.assertEqual([item.code for item in found.table.findings if item.severity == "warning"], [])
        if needed is not None:
            assert found.kmax is not None
            self.assertAlmostEqual(found.kmax, needed, delta=K_ROUNDING)
        for (name, placed), partida in zip(found.by_dump, self.reference.partidas, strict=True):
            with self.subTest(partida=name):
                self.assertLessEqual(placed, partida.volume_m3 * (1.0 + 1e-9))

    def test_the_zones_of_the_destination_need_the_original_inputs(self) -> None:
        """CE-031-06, RF-031-07: no rellenar ni tapar con el destino de la 031 lo que pide el criterio necesita la rejilla del banco en celdas cuadradas y las zonas de la 012. Si el banco **no** lo trae,
        se **omite** con ese motivo (no cuenta como verde: «sin ejecutar con los datos originales») y se escribe lo que la propia referencia rellena sobre la máscara de la comparación (sin nombrar ningún
        fichero); si lo trae, **falla**: hay datos y falta escribir su lectura."""
        fill_file = [path for path in self.everything if self.version in path.parents and self.shape.files["relleno"].match(path.name)]
        mask_file = [path for path in self.everything if self.version in path.parents and self.shape.files["lamina"].search(path.name)]
        if not fill_file or not mask_file:
            raise unittest.SkipTest("OMITIDO: a: CE-031-06 sin ejecutar con los datos originales: el banco no trae los dos rásteres que la comparación busca; se contrastan solo las cifras "
                                    "de la referencia y el balance (las demás pruebas) y la regla se prueba con datos sintéticos (CE-031-05, tests/unit/design/test_dump_lost.py)")
        filled = geotiff.read_geotiff(bank.one(fill_file, "el ráster del relleno"))
        mask = geotiff.read_geotiff(bank.one(mask_file, "el ráster de la máscara"))
        if not filled.grid.same_geometry(mask.grid):
            raise BankShapeError("el ráster del relleno y el de la máscara no son de la misma rejilla")
        grid = filled.grid
        cells, volume = overlap_with(filled.values, mask.values, grid.cell_area)
        problems = restriction_gaps(grid.dx, grid.dy)
        bank.report(f"{NAME}: el relleno de la propia referencia pisa la máscara en {cells} celdas y {bank.number(volume, 1)} m³ (celda real de {bank.number(grid.cell_area, 6)} m²); no se compara "
                    "con Geoblender: el banco no la trae como zona de la 012")
        if problems:
            for text in problems:
                bank.report(f"{NAME}: las zonas que no se rellenan NO se contrastan con Geoblender: {text}")
            raise unittest.SkipTest("OMITIDO: a: CE-031-06 sin ejecutar con los datos originales: " + "; ".join(problems) + "; el banco no trae las zonas «sin relleno» e «intocable» de la 012; "
                                    "se contrastan solo las cifras de la referencia y el balance (las demás pruebas) y la regla se prueba con datos sintéticos "
                                    "(CE-031-05, tests/unit/design/test_dump_lost.py)")
        self.fail("el banco trae la rejilla de celdas cuadradas: CE-031-06 se puede ejecutar con el destino de la 031; escriba la lectura de las zonas «sin relleno» e «intocable» de la 012 y compruebe "
                  "que quedan con 0 m³ de relleno (véase el docstring del módulo)")


if __name__ == "__main__":
    unittest.main()
