# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco de las pistas y rampas (spec 017, T36; CE-017-10; HU-017-1; RF-017-13, RF-017-15, RF-017-21, RF-017-24; plan 017 §7.1, §7.2 y §8; D-22; ``spec.md`` §11;
``docs/decisiones-pendientes.md``).

Solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``, con ``GEOBLENDER_BANK_A_DIR``, de solo lectura); sin él, se omite.
``tests/unit/design/test_road_bank.py`` comprueba, con datos sintéticos y en el «verde», sus ayudas y que se omite.

**Lo que el banco trae y lo que no** (se dice al ejecutarla, sin nombrar ningún fichero): trae las cifras de la verificación de la referencia —las de dos pistas y la **cota mínima
alcanzable** sobre la superficie restaurada— y las superficies de explotación y restaurada donde se midieron. **No trae** lo que hace falta para que Geoblender calcule las mismas pistas
(sus ejes, el de la pista principal y los puntos de entrada y umbrales de la accesibilidad). Sin los ejes, Geoblender no tiene qué calcular, y **no se inventan**: la comparación con
las tolerancias de D-22 (:func:`outside`) está escrita y probada con datos sintéticos, y ``test_the_comparison_with_the_original_axes_needs_them`` **se omite** con ese motivo (**no
cuenta como verde**, ``definicion-de-hecho.md`` §3: CE-017-10 queda «sin ejecutar con los datos originales», como CE-016-08) y, si algún día el banco trae un eje, **falla** en vez de
seguir omitiéndose: entonces se escribe su lectura (:func:`figures_of` pone las cifras de una pista de Geoblender como las de la referencia). Lo que sí se contrasta aquí son las cifras
que el banco trae: las de la referencia con las de la spec, a las tolerancias de D-22, y con las superficies donde se midieron.

**Las cifras esperadas y la forma del banco no están en el código** (``tests.support.bank_figures``, CE-017-10, en la documentación privada): las cifras de las pistas, la cota mínima,
el perfil de pista de la referencia, los patrones de los nombres de los ficheros (la verificación, un ``.json``, y los dos GeoTIFF, de cada uno el de versión de número mayor), las claves de
la verificación y los patrones de lo que hace pensar en el eje de una pista. Sin la documentación, o sin ese fichero, la comparación se omite con su motivo. Lo que el banco no trae se
omite con su motivo; lo que está y no tiene esa forma falla.

**Las tolerancias de D-22 y cómo se leen** (HIPÓTESIS: el eje es otro): la longitud y las pendientes, ±2 % **relativo** a la
cifra de la referencia (no ±2 puntos); los volúmenes, ±10 %; el radio mínimo, **mayor o igual** que el de la referencia (sin curvas no hay radio más cerrado: cumple). La pendiente
máxima de la pista principal de la referencia es **en 10 m**: Geoblender la mide entre estaciones consecutivas, así que se compara con una pista de estación ``w`` de 10 m. Nunca se ajusta una tolerancia para que
pase.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
import unittest
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import bank_figures
from tests.support import bank_folder as bank
from tests.support import road_data as rd
from tests.support.bank_folder import BankShapeError
from tests.support.package import import_geoblender

geotiff = import_geoblender("gis.geotiff")
road_profiles = import_geoblender("design.road_profiles")

NAME = "CE-017-10"
BANK = "a"
LENGTH_TOLERANCE = 0.02
SLOPE_TOLERANCE = 0.02
VOLUME_TOLERANCE = 0.10
"""D-22: la longitud y las pendientes ±2 % y los volúmenes ±10 %, relativos a la cifra de la referencia; el radio mínimo, no menor que el de la referencia."""
ROUNDING_M = 0.15
"""Las cotas y el desnivel de la verificación van redondeados a 0,1 m: el desnivel difiere de la resta de las cotas en 0,05 + 0,05 + 0,05 m como mucho."""
ROUNDING_PCT = 0.05
"""Las pendientes de la verificación van redondeadas a 0,1 %: media 0,05 puntos."""
LEVEL_TOLERANCE_M = 0.05
"""Medio decimal de la cota de la spec."""
CELL_TOLERANCE_M = 1e-5
"""Lo que una celda de la superficie puede diferir de la cota de la verificación y ser «esa celda»: menos que la cuantización de un float32 a 140 m (1,5·10⁻⁵ m), es decir, la misma cifra."""
LEVEL_REACH_M = 0.05
"""Lo que una celda de la explotación puede diferir de la cota de inicio o de fin de una pista (que van a 0,1 m) y contarse como «de esa cota»."""
GEOPACKAGE_SUFFIX = ".gpkg"
ROAD_KEYS = ("length_m", "z_start_m", "z_end_m", "drop_m", "mean_pct", "max_pct", "carriageway_m", "platform_m")
"""Las cifras de una pista de la verificación, con los nombres de :class:`ReferenceRoad`: el fichero privado dice la clave de cada una."""


@dataclass(frozen=True, slots=True)
class RoadFigures:
    """Las cifras de una pista con las que se compara con la referencia (D-22): la longitud del eje (m), las pendientes media y máxima (%), el radio mínimo (m; ``None`` sin curvas) y el
    desmonte y el terraplén (m³; ``None`` si no se dan: la verificación de la referencia no trae volúmenes de sus pistas)."""

    length_m: float
    mean_pct: float
    max_pct: float
    min_radius_m: float | None = None
    cut_m3: float | None = None
    fill_m3: float | None = None


@dataclass(frozen=True, slots=True)
class Shape:
    """La forma del banco (``forma`` del fichero privado): los patrones de los nombres de los ficheros, las claves de la verificación, las dos pistas que se buscan (su rótulo y su patrón), el
    rótulo del eje de la pista principal y lo que hace pensar que un GeoPackage trae el eje de una pista (el patrón y las columnas del nombre)."""

    verification: re.Pattern[str]
    exploitation: re.Pattern[str]
    restored: re.Pattern[str]
    axes: re.Pattern[str]
    name_columns: tuple[str, ...]
    check_key: str
    roads_key: str
    name_key: str
    figure_keys: tuple[str, ...]
    level_key: str
    roads: tuple[tuple[str, re.Pattern[str]], ...]
    main_axis_label: str

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Shape:
        """La forma que dice ``table``; :class:`BankShapeError` con lo que falte o no tenga su forma."""
        keys = bank_figures.section(table, "claves_cifras")
        roads = table.get("pistas")
        if not isinstance(roads, list) or len(roads) != 2 or not all(isinstance(item, Mapping) for item in roads):
            raise BankShapeError("el fichero de las cifras: «pistas» ha de listar las dos pistas que se buscan")
        return cls(bank_figures.pattern(table, "patron_verificacion"), bank_figures.pattern(table, "patron_explotacion"),
                   bank_figures.pattern(table, "patron_restaurada"), bank_figures.pattern(table, "patron_ejes"),
                   bank_figures.texts(table, "columnas_nombre"), bank_figures.text(table, "clave_criterio"), bank_figures.text(table, "clave_pistas"),
                   bank_figures.text(table, "clave_nombre"), tuple(bank_figures.text(keys, key) for key in ROAD_KEYS), bank_figures.text(table, "clave_cota_minima"),
                   tuple((bank_figures.text(item, "etiqueta"), bank_figures.pattern(item, "patron")) for item in roads),
                   bank_figures.text(table, "etiqueta_eje_principal"))


@dataclass(frozen=True, slots=True)
class Expected:
    """Lo que la spec dice de la referencia (``esperado`` del fichero privado): las cifras de la pista principal y de las dos pistas, la cota mínima alcanzable (m) y el perfil de pista."""

    main_axis: RoadFigures
    roads: tuple[RoadFigures, RoadFigures]
    level_m: float
    profile: rd.ProfileData

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Expected:
        """Lo que dice ``table``; :class:`BankShapeError` con lo que falte o no sea un número positivo."""
        main = bank_figures.section(table, "eje_principal")
        roads = table.get("pistas")
        if not isinstance(roads, list) or len(roads) != 2 or not all(isinstance(item, Mapping) for item in roads):
            raise BankShapeError("el fichero de las cifras: «pistas» ha de traer las cifras de las dos pistas")
        try:
            profile = rd.ProfileData(**bank_figures.section(table, "perfil"))
        except TypeError:
            raise BankShapeError("el fichero de las cifras: «perfil» no tiene los campos de un perfil de pista") from None
        figures = tuple(RoadFigures(*(bank_figures.number(item, key) for key in ("length_m", "mean_pct", "max_pct"))) for item in roads)
        return cls(RoadFigures(*(bank_figures.number(main, key) for key in ("length_m", "mean_pct", "max_pct", "min_radius_m", "cut_m3", "fill_m3"))),
                   (figures[0], figures[1]), bank_figures.number(table, "cota_minima_m"), profile)


def private_figures() -> tuple[Expected, Shape]:
    """Las cifras y la forma del banco desde la documentación privada (:func:`bank_figures.figures`: sin ella, se omite)."""
    found = bank_figures.figures(BANK, NAME)
    return Expected.from_mapping(found["esperado"]), Shape.from_mapping(found["forma"])


class NotInBank(BankShapeError):
    """El banco no trae lo que se busca (la comparación se omite con su motivo, no falla)."""


@dataclass(frozen=True, slots=True)
class ReferenceRoad:
    """Una pista de la verificación de la referencia: su nombre, su longitud (m), sus cotas de inicio y de fin y su desnivel (m), sus pendientes media y máxima (%) y las anchuras de su
    calzada y de su plataforma (m)."""

    name: str
    length_m: float
    z_start_m: float
    z_end_m: float
    drop_m: float
    mean_pct: float
    max_pct: float
    carriageway_m: float
    platform_m: float

    @property
    def figures(self) -> RoadFigures:
        """Las cifras de la comparación (la longitud y las pendientes; la verificación no trae ni radio ni volúmenes)."""
        return RoadFigures(self.length_m, self.mean_pct, self.max_pct)


# --- La tolerancia de D-22 ----------------------------------------------------------------------------------------


def relative(found: float, wanted: float) -> float:
    """La diferencia relativa de ``found`` frente a ``wanted`` (``found / wanted − 1``); ``ValueError`` con una referencia que no es positiva."""
    if not wanted > 0.0:
        raise ValueError(f"la cifra de la referencia ha de ser positiva para compararla (es {wanted!r})")
    return found / wanted - 1.0


def _differs(found: float | None, wanted: float | None, tolerance: float) -> bool:
    """Si ``found`` difiere de ``wanted`` más de ``tolerance`` (relativo); sin cifra de la referencia no se compara y, con ella y sin la de la pista, queda fuera."""
    if wanted is None:
        return False
    return found is None or abs(relative(found, wanted)) > tolerance


def outside(found: RoadFigures, wanted: RoadFigures) -> list[str]:
    """Lo que de ``found`` queda fuera de la tolerancia de D-22 frente a ``wanted``, en este orden: ``longitud``, ``pendiente media``, ``pendiente máxima``, ``radio mínimo``, ``desmonte``,
    ``terraplén``. Las pendientes y la longitud, ±2 %; los volúmenes, ±10 % (solo si la referencia los tiene); el radio mínimo, no menor que el de la referencia (sin curvas, cumple)."""
    problems = []
    if _differs(found.length_m, wanted.length_m, LENGTH_TOLERANCE):
        problems.append("longitud")
    if _differs(found.mean_pct, wanted.mean_pct, SLOPE_TOLERANCE):
        problems.append("pendiente media")
    if _differs(found.max_pct, wanted.max_pct, SLOPE_TOLERANCE):
        problems.append("pendiente máxima")
    if wanted.min_radius_m is not None and found.min_radius_m is not None and found.min_radius_m < wanted.min_radius_m:
        problems.append("radio mínimo")
    if _differs(found.cut_m3, wanted.cut_m3, VOLUME_TOLERANCE):
        problems.append("desmonte")
    if _differs(found.fill_m3, wanted.fill_m3, VOLUME_TOLERANCE):
        problems.append("terraplén")
    return problems


# --- Las cifras de una pista de Geoblender, como las de la referencia ---------------------------------------------


def figures_of(figures: Iterable[Any]) -> RoadFigures:
    """Las cifras de una pista de Geoblender (``RoadOutcome.figures``: ``FigureSpec`` de RF-017-23) como las de la referencia: la longitud, las pendientes media y máxima, el radio mínimo
    (``None`` sin curvas) y el desmonte y el terraplén **de la sección y del borde juntos** (``None`` si no los trae). ``KeyError`` con la cifra que falta si no es una pista."""
    by_key = {figure.key: figure.value for figure in figures}

    def need(key: str) -> float:
        value = by_key.get(key)
        if value is None:
            raise KeyError(key)
        return float(value)

    def total(section: str, edge: str) -> float | None:
        if by_key.get(section) is None or by_key.get(edge) is None:
            return None
        return float(by_key[section]) + float(by_key[edge])

    radius = by_key.get("des.road_radius_min_m")
    return RoadFigures(need("des.road_length_m"), need("des.road_gradient_mean_pct"), need("des.road_gradient_max_pct"), None if radius is None else float(radius),
                       total("des.road_cut_m3", "des.road_edge_cut_m3"), total("des.road_fill_m3", "des.road_edge_fill_m3"))


def widths_of(profile: Any) -> tuple[float, float]:
    """La anchura de la calzada y la de la plataforma (la sección) que derivan de un perfil de pista (``road_profiles.derived``), en m."""
    widths = road_profiles.derived(profile)
    return float(widths.carriageway_m), float(widths.section_m)


# --- La verificación de la referencia ------------------------------------------------------------------------------


def _check(verification: Mapping[str, Any], shape: Shape) -> Mapping[str, Any]:
    check = verification.get(shape.check_key)
    if not isinstance(check, Mapping):
        raise BankShapeError("la verificación del banco no trae el criterio de las pistas y la cota mínima alcanzable")
    return check


def _number(item: Mapping[str, Any], key: str, what: str) -> float:
    if key not in item:
        raise BankShapeError(f"{what}: falta «{key}»")
    value = item[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise BankShapeError(f"{what}: «{key}» no es un número")
    return float(value)


def reference_roads(verification: Mapping[str, Any], shape: Shape) -> tuple[ReferenceRoad, ReferenceRoad]:
    """Las dos pistas de la verificación de la referencia que dice ``shape`` (las que su nombre dice), en ese orden. :class:`BankShapeError` con lo que falta o no es un número."""
    pistas = _check(verification, shape).get(shape.roads_key)
    if not isinstance(pistas, Sequence) or isinstance(pistas, str) or not pistas:
        raise BankShapeError("el criterio de la verificación del banco no trae las pistas")
    found = []
    for label, pattern in shape.roads:
        matching = [item for item in pistas if isinstance(item, Mapping) and pattern.search(str(item.get(shape.name_key, "")))]
        if len(matching) != 1:
            raise BankShapeError(f"el criterio de la verificación del banco: se esperaba una pista del {label} y hay {len(matching)}")
        item, what = matching[0], f"la pista del {label}"
        found.append(ReferenceRoad(str(item[shape.name_key]), *(_number(item, key, what) for key in shape.figure_keys)))
    return found[0], found[1]


def reference_level(verification: Mapping[str, Any], shape: Shape) -> float:
    """La cota mínima alcanzable sobre la superficie restaurada de la verificación de la referencia (m)."""
    check = _check(verification, shape)
    if check.get(shape.level_key) is None:
        raise BankShapeError("el criterio de la verificación del banco no trae la cota mínima alcanzable sobre la restaurada")
    return _number(check, shape.level_key, "la cota mínima alcanzable")


# --- Buscar en el banco --------------------------------------------------------------------------------------------


def latest(paths: Sequence[Path], pattern: re.Pattern[str], what: str) -> Path:
    """El fichero de ``paths`` cuyo nombre casa con ``pattern`` (el grupo 1 es el número de versión ``V<nn>``) de **número mayor**; las copias iguales cuentan como una.
    :class:`NotInBank` si no hay ninguno y :class:`BankShapeError` si, con el número mayor, hay varios distintos."""
    grouped: dict[int, list[Path]] = {}
    for path in paths:
        match = pattern.match(path.name)
        if match:
            grouped.setdefault(int(match.group(1)), []).append(path)
    if not grouped:
        raise NotInBank(f"{what}: ninguna (véase la forma del banco en el docstring de la comparación)")
    return bank.one(grouped[max(grouped)], what)


def _quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _candidates_of(connection: sqlite3.Connection, shape: Shape) -> int:
    count = 0
    for (layer,) in connection.execute("SELECT table_name FROM gpkg_contents WHERE data_type = 'features'").fetchall():
        if shape.axes.search(layer):
            count += 1
        columns = {str(row[1]).lower(): str(row[1]) for row in connection.execute(f"PRAGMA table_info({_quoted(layer)})").fetchall()}
        for key in shape.name_columns:
            if key not in columns:
                continue
            column = _quoted(columns[key])
            count += sum(1 for (value,) in connection.execute(f"SELECT DISTINCT {column} FROM {_quoted(layer)}").fetchall()
                         if isinstance(value, str) and shape.axes.search(value))
    return count


def axis_candidates(paths: Iterable[Path], shape: Shape) -> int:
    """Cuántas capas o valores de los campos de nombre (``shape.name_columns``) de los GeoPackage de ``paths`` hacen pensar en el eje de una pista (``shape.axes``). Solo lee
    (``mode=ro`` e ``immutable=1``: ni diario ni ``-wal``); un fichero que no es un GeoPackage legible no cuenta."""
    found = 0
    for path in paths:
        if path.suffix.lower() != GEOPACKAGE_SUFFIX:
            continue
        try:
            connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
        except sqlite3.Error:
            continue
        try:
            found += _candidates_of(connection, shape)
        except sqlite3.Error:
            pass
        finally:
            connection.close()
    return found


def _read(path: Path, what: str) -> Any:
    surface = geotiff.read_geotiff(path)
    bank.declared(surface, what)
    return surface


class RoadsBankTest(unittest.TestCase):
    """CE-017-10: las pistas de la referencia contra el banco, con lo que el banco trae (véase el módulo)."""

    folder: Path
    everything: list[Path]
    expected: Expected
    shape: Shape
    verification: Mapping[str, Any]
    exploitation: Any
    restored: Any
    first: ReferenceRoad
    second: ReferenceRoad
    level_m: float

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = bank.bank_folder()
        cls.expected, cls.shape = private_figures()
        cls.everything = bank.files(cls.folder)
        try:
            sheet = latest(cls.everything, cls.shape.verification, "la verificación de la referencia")
            exploitation = latest(cls.everything, cls.shape.exploitation, "la superficie de explotación de la referencia")
            restored = latest(cls.everything, cls.shape.restored, "la superficie restaurada de la referencia")
        except NotInBank as error:
            raise unittest.SkipTest(f"OMITIDO: a: el banco no trae lo de CE-017-10: {error}") from None
        cls.verification = json.loads(sheet.read_text(encoding="utf-8"))
        cls.first, cls.second = reference_roads(cls.verification, cls.shape)
        cls.level_m = reference_level(cls.verification, cls.shape)
        cls.exploitation = _read(exploitation, "la superficie de explotación")
        cls.restored = _read(restored, "la superficie restaurada")

    def roads(self) -> tuple[tuple[str, ReferenceRoad, RoadFigures], ...]:
        """El rótulo, la pista de la verificación y las cifras de la spec de cada una de las dos pistas."""
        return tuple((label, found, wanted) for (label, _), found, wanted in zip(self.shape.roads, (self.first, self.second), self.expected.roads, strict=True))

    def test_the_reference_roads_of_the_bank_are_the_ones_of_the_spec_and_fit_the_reference_profile(self) -> None:
        """CE-017-10, D-22, RF-017-15, RF-017-21: las dos pistas de la verificación del banco dan **las cifras de la spec** dentro de la tolerancia de D-22 (longitud y pendientes ±2 %); su
        desnivel es la resta de sus cotas (a 0,1 m de redondeo) y su pendiente media no baja del desnivel entre la longitud (D-7: Σ|Δcota| ≥ el desnivel neto); y **caben en el perfil de
        referencia**: su calzada y su plataforma son las que derivan de él (``road_profiles.derived``) y sus pendientes no pasan de pd ni de pm. Escribe cada cifra con su diferencia."""
        profile = self.expected.profile
        carriageway, section = widths_of(rd.road_profile(profile))
        for label, found, wanted in self.roads():
            bank.report(f"{NAME}: pista del {label} de la referencia: {bank.number(found.length_m, 1)} m ({bank.percent(relative(found.length_m, wanted.length_m), 2)} de la spec), "
                        f"pendiente media {bank.number(found.mean_pct, 1)} % ({bank.percent(relative(found.mean_pct, wanted.mean_pct), 2)}), máxima {bank.number(found.max_pct, 1)} % "
                        f"({bank.percent(relative(found.max_pct, wanted.max_pct), 2)}), de {bank.number(found.z_start_m, 1)} m a {bank.number(found.z_end_m, 1)} m "
                        f"(desnivel {bank.number(found.drop_m, 1)} m), calzada {bank.number(found.carriageway_m, 1)} m y plataforma {bank.number(found.platform_m, 1)} m")
            with self.subTest(pista=label):
                self.assertEqual(outside(found.figures, wanted), [])
                self.assertAlmostEqual(found.drop_m, found.z_end_m - found.z_start_m, delta=ROUNDING_M)
                self.assertGreaterEqual(found.mean_pct + ROUNDING_PCT, 100.0 * found.drop_m / found.length_m)
                self.assertAlmostEqual(found.carriageway_m, carriageway, delta=1e-9)
                self.assertAlmostEqual(found.platform_m, section, delta=1e-9)
                self.assertLessEqual(found.max_pct, profile.max_gradient_pct + ROUNDING_PCT)
                self.assertLessEqual(found.mean_pct, profile.max_mean_gradient_pct + ROUNDING_PCT)

    def test_the_minimum_reachable_level_is_a_cell_of_the_restored_surface(self) -> None:
        """CE-017-10, RF-017-24: la cota mínima alcanzable de la verificación es la de la spec (a medio decimal) y **es la cota de alguna celda** de la superficie
        restaurada del banco, que declara su CRS y está en la misma rejilla que la de explotación: las cifras y las superficies del banco son de los mismos datos. Escribe cuántas
        celdas la tienen. (Qué celdas se alcanzan desde una entrada, con qué pendiente y qué ancho, no se puede contrastar: el banco no trae la entrada ni los umbrales.)"""
        values = np.asarray(self.restored.values, dtype=np.float64)
        cells = int(np.count_nonzero(np.isclose(values, self.level_m, rtol=0.0, atol=CELL_TOLERANCE_M)))
        grid = self.restored.grid
        bank.report(f"{NAME}: cota mínima alcanzable de la referencia sobre la restaurada: {bank.number(self.level_m, 4)} m (spec: {bank.number(self.expected.level_m, 1)} m); la restaurada tiene "
                    f"{bank.number(float(np.nanmin(values)), 1)} a {bank.number(float(np.nanmax(values)), 1)} m en {bank.number(float(grid.nrows), 0)} × {bank.number(float(grid.ncols), 0)} celdas de {bank.number(grid.dx, 3)} m, "
                    f"y {bank.number(float(cells), 0)} celdas a esa cota")
        self.assertAlmostEqual(self.level_m, self.expected.level_m, delta=LEVEL_TOLERANCE_M)
        self.assertGreaterEqual(cells, 1)
        self.assertTrue(float(np.nanmin(values)) <= self.level_m <= float(np.nanmax(values)))
        self.assertTrue(grid.same_geometry(self.exploitation.grid))
        self.assertEqual(self.restored.declared_crs, self.exploitation.declared_crs)

    def test_the_levels_of_the_roads_are_levels_of_the_exploitation_surface(self) -> None:
        """CE-017-10, RF-017-15: las cotas de inicio y de fin de las dos pistas están dentro del rango de la superficie de explotación del banco y la tienen celdas (a medio
        decimal): las pistas se midieron sobre esa superficie. La pista parte por encima del fondo de la corta (la cota mínima de la explotación). Escribe cuántas celdas hay a cada cota."""
        values = np.asarray(self.exploitation.values, dtype=np.float64)
        lowest, highest = float(np.nanmin(values)), float(np.nanmax(values))
        for label, found, _wanted in self.roads():
            counts = {}
            for which, level in (("inicio", found.z_start_m), ("fin", found.z_end_m)):
                counts[which] = int(np.count_nonzero(np.abs(values - level) <= LEVEL_REACH_M))
            bank.report(f"{NAME}: pista del {label}: la explotación tiene {bank.number(float(counts['inicio']), 0)} celdas a la cota de inicio ({bank.number(found.z_start_m, 1)} m) y "
                        f"{bank.number(float(counts['fin']), 0)} a la de fin "
                        f"({bank.number(found.z_end_m, 1)} m); su rango es de {bank.number(lowest, 1)} a {bank.number(highest, 1)} m")
            with self.subTest(pista=label):
                self.assertTrue(lowest < found.z_start_m <= highest and lowest < found.z_end_m <= highest)
                self.assertGreaterEqual(min(counts.values()), 1)

    def test_the_comparison_with_the_original_axes_needs_them(self) -> None:
        """CE-017-10, D-22, RF-017-13, RF-017-15, RF-017-21: la comparación de **Geoblender** con las cifras de la referencia (:func:`outside`) necesita el eje de la pista principal, los ejes
        de las otras dos pistas y los puntos de entrada de la accesibilidad. Si el banco **no** los trae (se busca en sus GeoPackage), se **omite** con ese motivo (no cuenta como verde:
        «sin ejecutar con los datos originales») y escribe las cifras de la referencia que quedan sin contrastar; si alguna capa o nombre parece uno, **falla**: hay datos y falta escribir
        su lectura."""
        candidates = axis_candidates(self.everything, self.shape)
        if not candidates:
            main = self.expected.main_axis
            first, second = (label for label, _ in self.shape.roads)
            bank.report(f"{NAME}: la pista principal «{self.shape.main_axis_label}» NO se contrasta: el banco no trae su croquis (la referencia da {bank.number(main.length_m, 0)} m, "
                        f"{bank.number(main.mean_pct, 1)} % de media, {bank.number(main.max_pct, 1)} % de máxima en 10 m, radio mínimo de {bank.number(main.min_radius_m, 1)} m, desmonte de "
                        f"{bank.number(main.cut_m3, 0)} m³ y terraplén de {bank.number(main.fill_m3, 0)} m³)")
            bank.report(f"{NAME}: las pistas del {first} y del {second} NO se contrastan con Geoblender: el banco trae sus cifras y las superficies, pero no sus ejes")
            bank.report(f"{NAME}: la cota mínima alcanzable ({bank.number(self.expected.level_m, 1)} m) NO se contrasta con la accesibilidad de Geoblender: el banco no trae la entrada ni los umbrales")
            raise unittest.SkipTest(
                "OMITIDO: a: CE-017-10 sin ejecutar con los datos originales: el banco no trae el croquis con el eje de la pista principal, los ejes de las otras dos "
                "pistas ni los puntos de entrada de la accesibilidad; se contrastan solo las cifras de la referencia que el banco sí trae (las demás pruebas) y la comparación con "
                "las tolerancias de D-22 queda escrita y probada con datos sintéticos (tests/unit/design/test_road_bank.py)")
        self.fail(f"el banco trae {candidates} capas o nombres que parecen ejes de pista: CE-017-10 se puede ejecutar con ellos; escriba su lectura y compare con outside() "
                  "(véase el docstring del módulo)")

if __name__ == "__main__":
    unittest.main()
