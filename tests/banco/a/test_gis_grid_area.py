# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco A: el área real de celda de la rejilla del proyecto de 1 m frente a una rejilla
derivada del MDT cuyas celdas no miden 1 m² (spec 006, T36; CE-006-05; RF-006-02,
RF-006-11; plan 006 §7.2).

CE-006-05: con el MDT del banco, el volumen sobre una cota base en una zona totalmente
cubierta coincide ±0,01 % entre la rejilla exacta de 1,000 m y la derivada usando el área
real de cada una. Con 1 m² supuesto por celda de la derivada, el volumen queda sesgado en lo
que sus celdas difieren de 1 m².

**Lo que es del expediente no está aquí**: cómo se reconoce el MDT (el patrón de su nombre,
sus celdas y su paso), la cota base y los pasos que debe tener la rejilla derivada se leen
del fichero privado de la documentación (``tests.support.bank_figures``, criterio
:data:`NAME`). Sin la documentación o sin ese fichero, la comparación se omite con su motivo
y no cuenta como verde.

Lo ejecuta el arnés de los bancos de la 001 (``tools/bench_banks.py``) solo con
``tools/check.py --banco`` y con ``GEOBLENDER_BANK_A_DIR`` apuntando a la carpeta del
banco; sin la variable (o si no es una carpeta), se omite. **Solo lectura**: los ficheros del
banco solo se abren para leer, y el arnés comprueba que la carpeta queda igual (RNF-001-05).
Lo que se escribe (la rejilla derivada en GeoTIFF) va a una carpeta temporal de ``%TEMP%``
que se borra. Ni la ruta ni el nombre de ningún fichero del banco se escriben en la salida:
solo las cifras de la comparación.

1. **El MDT** se reconoce sin su nombre completo: un GeoTIFF del banco cuyo nombre casa con
   el patrón del fichero privado, de una banda en coma flotante y con las celdas y el paso
   que dice ese fichero, según su primer IFD. Se lee con el lector de Geoblender
   (RF-006-08). Las copias con las mismas cotas cuentan como uno; si hay varios MDT
   distintos, se comparan todos. Su CRS es el que declara (nunca se supone: si no declara
   ninguno, la comparación falla); la referencia vertical no cambia ningún volumen, y si no
   la declara se usa una referencia local que lo dice.
2. **La rejilla exacta**: la del proyecto de 1,000 m que cubre el MDT (``aligned_grid``),
   con la media por área, el método por defecto con un paso de fuente menor, y la fracción
   mínima por defecto (toda la celda cubierta, D-4) (RF-006-11).
3. **La rejilla derivada**: sus columnas y filas son las del MDT por el cociente entre su
   paso y 1 m, truncadas, con la esquina noroeste y la extensión del MDT, así que sus celdas
   no miden exactamente 1 m. Se calcula con la misma media por área de Geoblender y se
   escribe y se lee como GeoTIFF: es una rejilla importada, cuya área de celda es |a·e| de
   su georreferencia (RF-006-02).
4. **La zona totalmente cubierta**: el mayor rectángulo de metros enteros en el que tienen
   dato todas las celdas de la rejilla exacta y todas las de la derivada que lo tocan, es
   decir, cubiertas enteras por celdas del MDT con dato (al menos 1 ha).
5. **El volumen sobre la cota base** (Σ max(z − base, 0)·área): en la rejilla exacta, con
   ``volume_between`` y la máscara del rectángulo (celdas de 1 m², enteras); en la derivada,
   ``volume_between`` en las celdas enteras dentro del rectángulo más las del borde por la
   fracción de celda que queda dentro, todas con su área real |a·e|; y con 1 m² supuesto,
   las mismas celdas y fracciones con 1 m² cada una. Además (RF-006-11 sobre datos reales),
   el volumen neto de la rejilla exacta en la zona es el del MDT con error ≤ 10⁻⁹.

Las cifras se imprimen en una línea ``CE-006-05: …`` por MDT, para anotarlas en la
verificación de la T36. El montaje se comprueba en el «verde» con un MDT inventado
(``tests/unit/gis/test_grid_area_bank.py``).
"""

import hashlib
import os
import re
import sys
import tempfile
import unittest
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import bank_figures
from tests.support import bank_folder as shape
from tests.support.bank_folder import BankShapeError
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
geotiff = import_geoblender("gis.geotiff")
tiff = import_geoblender("gis.geotiff.tiff")
georef = import_geoblender("core.georef")

NAME = "CE-006-05"

TOLERANCE = 1e-4  # CE-006-05: ±0,01 % entre las dos rejillas con su área real
CONSERVATION = 1e-9  # RF-006-11: volumen de la zona totalmente cubierta al remuestrear
GRID_STEP = 1.0  # la rejilla exacta de 1,000 m (RF-006-01)
MIN_ZONE_M2 = 10_000.0  # una zona de al menos 1 ha
NOMINAL_CELL_M2 = 1.0  # el área que se supondría sin mirar la georreferencia
STEP_DIGITS = 6  # los pasos de la rejilla derivada se contrastan a la micra
TIFF_SUFFIXES = (".tif", ".tiff")
SAMPLE_FORMAT_FLOAT = 3  # SampleFormat de TIFF: IEEE en coma flotante
LOCAL_VERTICAL = "cotas del MDT del banco (no declara su referencia vertical)"

CATALOG = georef.load_catalog()
IO = geotiff.GeoTiffIO()


# --- Salida en español ----------------------------------------------------------------------


def _number(value: float, digits: int = 1) -> str:
    """Número con punto de millares y coma decimal."""
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def _percent(ratio: float, digits: int = 6) -> str:
    """Diferencia relativa en %, con su signo."""
    return f"{ratio * 100:+.{digits}f} %".replace(".", ",")


def _report(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


# --- Lo que dice el fichero privado ---------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Form:
    """Cómo se reconoce el MDT del banco y la cota base del volumen (``forma``)."""

    name_pattern: re.Pattern[str]
    rows: int
    columns: int
    step_m: float
    base_m: float

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> "Form":
        counts = [bank_figures.number(table, key) for key in ("filas", "columnas")]
        if any(count != int(count) for count in counts):
            raise BankShapeError("el fichero de las cifras: «filas» y «columnas» son enteros")
        return cls(bank_figures.pattern(table, "patron_nombre"), int(counts[0]),
                   int(counts[1]), bank_figures.number(table, "paso_m"),
                   bank_figures.number(table, "cota_base_m"))


@dataclass(frozen=True, slots=True)
class Expected:
    """Los pasos de la rejilla derivada del MDT del banco, a la micra (``esperado``)."""

    step_x_m: float
    step_y_m: float

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> "Expected":
        return cls(bank_figures.number(table, "paso_derivada_x_m"),
                   bank_figures.number(table, "paso_derivada_y_m"))


def private_figures() -> tuple[Expected, Form]:
    """Las cifras esperadas y la forma del banco, de la documentación privada;
    :class:`unittest.SkipTest` sin ella o sin su fichero."""
    found = bank_figures.figures("a", NAME)
    return (Expected.from_mapping(bank_figures.section(found, "esperado")),
            Form.from_mapping(bank_figures.section(found, "forma")))


# --- El MDT del banco -----------------------------------------------------------------------


def _looks_like_mdt(path: Path, form: Form) -> bool:
    """Si el primer IFD de ``path`` es el de un MDT como el del banco: una banda en coma
    flotante con las celdas y el paso de ``form``. Solo lee la cabecera."""
    try:
        with path.open("rb") as stream:
            ifd = tiff.read_first_ifd(stream, os.fstat(stream.fileno()).st_size)
            scale = ifd.numbers(tiff.MODEL_PIXEL_SCALE) or ()
            return (
                (ifd.number(tiff.IMAGE_LENGTH), ifd.number(tiff.IMAGE_WIDTH))
                == (form.rows, form.columns)
                and ifd.number(tiff.SAMPLES_PER_PIXEL, 1) == 1
                and ifd.number(tiff.SAMPLE_FORMAT, 1) == SAMPLE_FORMAT_FLOAT
                and tuple(scale[:2]) == (form.step_m, form.step_m)
            )
    except (OSError, tiff.TiffError):
        return False


def _candidates(folder: Path, form: Form) -> list[Path]:
    """Los GeoTIFF de ``folder`` (y sus subcarpetas, sin seguir enlaces) que son un MDT como
    el del banco, en un orden fijo."""
    found: list[Path] = []
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for name in sorted(files):
            path = Path(root, name)
            if (
                path.suffix.lower() in TIFF_SUFFIXES
                and form.name_pattern.search(path.stem)
                and _looks_like_mdt(path, form)
            ):
                found.append(path)
    return found


def _distinct_mdts(paths: list[Path]) -> list[tuple[object, int]]:
    """Los MDT distintos (rejilla y cotas, bit a bit) de ``paths``, con su número de copias."""
    seen: dict[bytes, list] = {}
    for path in paths:
        source = geotiff.read_geotiff(path)
        grid = source.grid
        digest = hashlib.sha256(
            repr((grid.west, grid.north, grid.dx, grid.dy, grid.ncols, grid.nrows)).encode()
        )
        digest.update(np.ascontiguousarray(source.values).tobytes())
        entry = seen.setdefault(digest.digest(), [source, 0])
        entry[1] += 1
    return [(source, copies) for source, copies in seen.values()]


# --- Rejillas y zona ------------------------------------------------------------------------


def _derived_grid(mdt: object) -> object:
    """La rejilla derivada «de 1 m» sobre el MDT ``mdt``: sus columnas y filas, las del MDT
    por paso/1 m truncadas; su esquina noroeste y su extensión, las del MDT (la
    transformación del MDT escalada por columnas/columnas nuevas)."""
    grid = mdt.grid
    ncols = int(grid.ncols * (grid.dx / GRID_STEP))
    nrows = int(grid.nrows * (grid.dy / GRID_STEP))
    return gis.Grid(
        grid.west,
        grid.north,
        grid.dx * (grid.ncols / ncols),
        grid.dy * (grid.nrows / nrows),
        ncols,
        nrows,
    )


def _x_edges(grid: object) -> np.ndarray:
    """Los bordes de las columnas, de oeste a este (m, absolutos)."""
    return grid.west + np.arange(grid.ncols + 1, dtype=np.float64) * grid.dx


def _u_edges(grid: object) -> np.ndarray:
    """Los bordes de las filas como u = −y, crecientes de norte a sur (m, absolutos)."""
    return -grid.north + np.arange(grid.nrows + 1, dtype=np.float64) * grid.dy


def _covering(edges: np.ndarray, other: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Para cada celda de un eje con bordes ``edges``, la primera y la última celda del eje
    ``other`` que solapan con ella (con longitud positiva); −1 o ``len(other) − 1`` si la
    celda se sale de ``other``."""
    first = np.searchsorted(other, edges[:-1], side="right") - 1
    last = np.searchsorted(other, edges[1:], side="left") - 1
    return first, last


def _covered_by(grid: object, other: object, valid: np.ndarray) -> np.ndarray:
    """Las celdas de ``grid`` que solo tocan celdas de ``other`` con dato (``valid``), sin
    salirse de ``other``."""
    first_x, last_x = _covering(_x_edges(grid), _x_edges(other))
    first_y, last_y = _covering(_u_edges(grid), _u_edges(other))
    inside_x = (first_x >= 0) & (last_x < other.ncols)
    inside_y = (first_y >= 0) & (last_y < other.nrows)
    covered = inside_y[:, None] & inside_x[None, :]
    span_x = int((last_x - first_x)[inside_x].max(initial=0))
    span_y = int((last_y - first_y)[inside_y].max(initial=0))
    for step_y in range(span_y + 1):
        rows = np.clip(first_y + step_y, 0, other.nrows - 1)
        used_y = first_y + step_y <= last_y
        for step_x in range(span_x + 1):
            cols = np.clip(first_x + step_x, 0, other.ncols - 1)
            used_x = first_x + step_x <= last_x
            touched = used_y[:, None] & used_x[None, :]
            covered &= valid[np.ix_(rows, cols)] | ~touched
    return covered


def _largest_rectangle(mask: np.ndarray) -> tuple[int, int, int, int]:
    """El rectángulo de más celdas de ``mask`` (booleana) con todas verdaderas: filas
    [r0, r1) y columnas [c0, c1); con empate, el primero de arriba abajo e izquierda a
    derecha. Histograma por filas con una pila."""
    nrows, ncols = mask.shape
    heights = np.zeros(ncols, dtype=np.int64)
    best = (0, 0, 0, 0, 0)
    for row in range(nrows):
        heights = np.where(mask[row], heights + 1, 0)
        if int(heights.max(initial=0)) * ncols <= best[0]:
            continue
        stack: list[tuple[int, int]] = []
        for col, height in enumerate([*heights.tolist(), 0]):
            start = col
            while stack and stack[-1][1] >= height:
                start, top = stack.pop()
                area = top * (col - start)
                if area > best[0]:
                    best = (area, row + 1 - top, row + 1, start, col)
            stack.append((start, height))
    return best[1:]


@dataclass(frozen=True, slots=True)
class _Zone:
    """Rectángulo absoluto de metros enteros (m)."""

    west: float
    south: float
    east: float
    north: float

    @property
    def area_m2(self) -> float:
        return (self.east - self.west) * (self.north - self.south)


def _fractions(edges: np.ndarray, low: float, high: float) -> tuple[np.ndarray, np.ndarray]:
    """Por celda de un eje: la fracción de su longitud dentro de [low, high] y si está
    entera dentro."""
    left, right = edges[:-1], edges[1:]
    inside = np.clip(np.minimum(right, high) - np.maximum(left, low), 0.0, None)
    whole = (left >= low) & (right <= high)
    return np.where(whole, 1.0, inside / (right - left)), whole


# --- La comparación -------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Comparison:
    """Las cifras de un MDT del banco."""

    label: str
    copies: int
    exact_method: str
    exact_fraction: float
    exact_area_m2: float
    derived_method: str
    derived_grid: object  # la rejilla derivada calculada (Grid)
    derived_imported: object  # la misma, leída de su GeoTIFF (Grid)
    derived_same_values: bool
    zone: _Zone
    base_m: float  # la cota base (m)
    mdt_step_m: float
    exact_m3: float  # volumen sobre la cota base, rejilla exacta
    exact_net_m3: float  # Σ (z − base)·área, rejilla exacta
    exact_nodata_m2: float
    mdt_net_m3: float  # Σ (z − base)·área, MDT
    derived_real_m3: float  # volumen sobre la cota base, rejilla derivada con |a·e|
    derived_nominal_m3: float  # el mismo con 1 m² por celda
    derived_zone_m2: float  # el área de la zona según las celdas de la derivada
    derived_nodata_m2: float

    @property
    def real_difference(self) -> float:
        return self.derived_real_m3 / self.exact_m3 - 1.0

    @property
    def nominal_difference(self) -> float:
        return self.derived_nominal_m3 / self.exact_m3 - 1.0

    @property
    def conservation_error(self) -> float:
        return abs(self.exact_net_m3 / self.mdt_net_m3 - 1.0)


def _plane(raster: object, base_m: float) -> object:
    """La cota ``base_m`` en la rejilla de ``raster``."""
    return gis.Raster(
        raster.grid, np.full(raster.grid.shape, base_m), raster.crs, raster.vertical
    )


def _weighted(raster: object, zone: _Zone) -> tuple[np.ndarray, ...]:
    """Las celdas de ``raster`` que tocan ``zone``: sus filas y sus columnas, y en el array
    de esas filas y columnas, sus cotas, la fracción de cada celda dentro de la zona y si
    está entera dentro. Todas deben tener dato."""
    fx, whole_x = _fractions(_x_edges(raster.grid), zone.west, zone.east)
    fu, whole_u = _fractions(_u_edges(raster.grid), -zone.north, -zone.south)
    rows = np.flatnonzero(fu > 0.0)
    cols = np.flatnonzero(fx > 0.0)
    values = raster.values[np.ix_(rows, cols)]
    weights = fu[rows][:, None] * fx[cols][None, :]
    whole = whole_u[rows][:, None] & whole_x[cols][None, :]
    if not np.isfinite(values).all():
        raise AssertionError("la zona toca celdas sin dato: no está totalmente cubierta")
    return rows, cols, values, weights, whole


def _compare(source: object, copies: int, label: str, temp: Path,
             base_m: float) -> _Comparison:
    """Las cifras de CE-006-05 para el MDT ``source`` sobre la cota ``base_m`` (pasos 2 a 5
    del docstring del módulo); ``temp``, la carpeta temporal del GeoTIFF de la derivada."""
    if source.declared_crs is None:
        raise AssertionError(
            f"{label}: el MDT no declara su CRS, y no se supone (constitución, principio 6)"
        )
    vertical = source.declared_vertical or CATALOG.local_vertical(LOCAL_VERTICAL)
    mdt = gis.Raster(source.grid, source.values, source.declared_crs, vertical)

    exact_grid = gis.aligned_grid(mdt.grid.extent, GRID_STEP)
    exact, exact_report = gis.resample_to_grid(
        mdt, exact_grid, method=gis.choose_method(mdt.grid, exact_grid)
    )
    derived = _derived_grid(mdt)
    derived_raster, derived_report = gis.resample_to_grid(
        mdt, derived, method=gis.choose_method(mdt.grid, derived)
    )
    path = temp / "derivada.tif"
    IO.write(derived_raster, path, profile=gis.WriteProfile.PROJECT)
    imported = geotiff.read_geotiff(path)
    same_values = bool(
        np.array_equal(imported.values, derived_raster.values, equal_nan=True)
    )
    reread = gis.Raster(imported.grid, imported.values, mdt.crs, mdt.vertical)

    valid = np.isfinite(exact.values) & _covered_by(
        exact.grid, reread.grid, np.isfinite(reread.values)
    )
    r0, r1, c0, c1 = _largest_rectangle(valid)
    zone = _Zone(
        exact.grid.west + c0 * GRID_STEP,
        exact.grid.north - r1 * GRID_STEP,
        exact.grid.west + c1 * GRID_STEP,
        exact.grid.north - r0 * GRID_STEP,
    )
    if zone.area_m2 < MIN_ZONE_M2:
        raise AssertionError(
            f"{label}: la mayor zona totalmente cubierta mide {_number(zone.area_m2)} m², "
            f"menos de {_number(MIN_ZONE_M2)} m²"
        )

    mask = np.zeros(exact.grid.shape, dtype=bool)
    mask[r0:r1, c0:c1] = True
    exact_volume = gis.volume_between(exact, _plane(exact, base_m), mask=mask)

    _, _, values, weights, _ = _weighted(mdt, zone)
    mdt_net = float(np.sum((values - base_m) * weights)) * mdt.grid.cell_area

    rows, cols, values, weights, whole = _weighted(reread, zone)
    full_mask = np.zeros(reread.grid.shape, dtype=bool)
    full_mask[np.ix_(rows, cols)] = whole
    full = gis.volume_between(reread, _plane(reread, base_m), mask=full_mask)
    above = np.maximum(values - base_m, 0.0)
    border = float(np.sum(np.where(whole, 0.0, above * weights)))
    nominal = float(np.sum(above * weights)) * NOMINAL_CELL_M2

    return _Comparison(
        label=label,
        copies=copies,
        exact_method=exact_report.method,
        exact_fraction=exact_report.min_valid_fraction,
        exact_area_m2=exact_report.cell_area_m2,
        derived_method=derived_report.method,
        derived_grid=derived,
        derived_imported=imported.grid,
        derived_same_values=same_values,
        zone=zone,
        base_m=base_m,
        mdt_step_m=mdt.grid.dx,
        exact_m3=exact_volume.cut_m3,
        exact_net_m3=exact_volume.net_m3,
        exact_nodata_m2=exact_volume.nodata_area_m2,
        mdt_net_m3=mdt_net,
        derived_real_m3=full.cut_m3 + border * reread.grid.cell_area,
        derived_nominal_m3=nominal,
        derived_zone_m2=float(np.sum(weights)) * reread.grid.cell_area,
        derived_nodata_m2=full.nodata_area_m2,
    )


def _line(result: _Comparison) -> str:
    zone = result.zone
    copies = "" if result.copies == 1 else f", {result.copies} copias iguales"
    grid = result.derived_imported
    return (
        f"CE-006-05 (banco A, {result.label}{copies}): zona totalmente "
        f"cubierta de {_number(zone.east - zone.west, 0)} × "
        f"{_number(zone.north - zone.south, 0)} m ({_number(zone.area_m2 / 10_000, 2)} ha); "
        f"volumen sobre la cota {_number(result.base_m, 0)} m: rejilla exacta de 1,000 m "
        f"{_number(result.exact_m3)} m³; rejilla derivada ({_number(grid.dx, 16)} × "
        f"{_number(grid.dy, 16)} m, "
        f"{_number(grid.cell_area, 10)} m² por celda) {_number(result.derived_real_m3)} m³ "
        f"({_percent(result.real_difference)}; tolerancia ±0,01 %); con 1 m² supuesto "
        f"{_number(result.derived_nominal_m3)} m³ ({_percent(result.nominal_difference)}); "
        f"volumen neto del MDT de {_number(result.mdt_step_m)} m en la zona "
        f"{_number(result.mdt_net_m3)} m³ "
        f"(rejilla exacta: error relativo {result.conservation_error:.1e}; máximo 1e-9)"
    )


def compare_all(mdts: list[tuple[object, int]], base_m: float) -> list[_Comparison]:
    """La comparación de cada MDT de ``mdts`` sobre la cota ``base_m``, con su línea."""
    results = []
    with tempfile.TemporaryDirectory(prefix="gb-banco-") as temp:
        for index, (source, copies) in enumerate(mdts, start=1):
            result = _compare(source, copies, f"MDT {index} de {len(mdts)}", Path(temp), base_m)
            _report(_line(result))
            results.append(result)
    return results


class BankGridAreaTest(unittest.TestCase):
    """CE-006-05 con el MDT del banco A (RF-006-02, RF-006-11)."""

    results: list[_Comparison] = []
    expected: Expected

    @classmethod
    def setUpClass(cls) -> None:
        folder = shape.bank_folder()
        cls.expected, form = private_figures()
        mdts = _distinct_mdts(_candidates(folder, form))
        if not mdts:
            raise AssertionError(
                "no se encontró en el banco ningún MDT como el del banco: un GeoTIFF con el "
                "patrón de nombre, la banda en coma flotante, las celdas y el paso que dice "
                "el fichero privado de la comparación"
            )
        cls.results = compare_all(mdts, form.base_m)

    def test_derived_grid_is_imported_with_its_real_cell_area(self) -> None:
        """RF-006-02, CE-006-05: la rejilla derivada del MDT del banco tiene los pasos que
        dice el fichero privado (a la micra), y leída de su GeoTIFF (rejilla importada) su
        área de celda es |a·e| de la georreferencia, no 1 m²."""
        steps = (self.expected.step_x_m, self.expected.step_y_m)
        for result in self.results:
            with self.subTest(mdt=result.label):
                derived, imported = result.derived_grid, result.derived_imported
                self.assertEqual((round(derived.dx, STEP_DIGITS),
                                  round(derived.dy, STEP_DIGITS)), steps)
                self.assertTrue(imported.same_geometry(derived))
                self.assertTrue(result.derived_same_values)
                a, _, _, _, e, _ = imported.transform
                self.assertEqual(imported.cell_area, abs(a * e))
                self.assertNotEqual(imported.cell_area, NOMINAL_CELL_M2)
                self.assertAlmostEqual(imported.cell_area, steps[0] * steps[1], delta=2e-6)
                self.assertEqual(result.derived_method, gis.ResampleMethod.AREA_MEAN)

    def test_exact_grid_keeps_the_mdt_volume(self) -> None:
        """RF-006-11, RF-006-02: la rejilla exacta de 1,000 m sale del MDT con la media por
        área (el método por defecto, en su informe) y toda la celda cubierta; en la zona
        totalmente cubierta, con celdas de 1 m² exactos, conserva el volumen del MDT con
        error relativo ≤ 1e-9 y no tiene celdas sin dato."""
        for result in self.results:
            with self.subTest(mdt=result.label):
                self.assertEqual(result.exact_method, gis.ResampleMethod.AREA_MEAN)
                self.assertEqual(result.exact_fraction, 1.0)
                self.assertEqual(result.exact_area_m2, 1.0)
                self.assertEqual(result.exact_nodata_m2, 0.0)
                self.assertLessEqual(result.conservation_error, CONSERVATION)

    def test_volume_matches_with_the_real_cell_area(self) -> None:
        """CE-006-05, RF-006-02: el volumen sobre la cota base en la zona totalmente cubierta
        coincide ±0,01 % entre la rejilla exacta y la derivada con su área real, y las dos
        rejillas miden la misma zona."""
        for result in self.results:
            with self.subTest(mdt=result.label):
                self.assertEqual(result.derived_nodata_m2, 0.0)
                self.assertAlmostEqual(
                    result.derived_zone_m2 / result.zone.area_m2, 1.0, delta=1e-9
                )
                self.assertGreater(result.exact_m3, 0.0)
                self.assertLessEqual(abs(result.real_difference), TOLERANCE)

    def test_nominal_cell_area_gives_the_bias_of_the_cells(self) -> None:
        """CE-006-05, RF-006-02: con 1 m² supuesto por celda de la derivada, el volumen queda
        por debajo del de la rejilla exacta en el sesgo de sus celdas (1/área − 1 ± 0,01 %):
        lo que evita el área real."""
        for result in self.results:
            with self.subTest(mdt=result.label):
                bias = 1.0 / result.derived_imported.cell_area - 1.0
                self.assertLess(result.nominal_difference, 0.0)
                self.assertLessEqual(abs(result.nominal_difference - bias), TOLERANCE)


if __name__ == "__main__":
    unittest.main()
