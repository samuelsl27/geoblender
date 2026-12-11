# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco A de las líneas de rotura de cabeza y pie (spec 028, T29; CE-028-06; HU-028-3; RF-028-16, RF-028-17, RF-028-19; D-5; D-13).

Solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``, con ``GEOBLENDER_BANK_A_DIR``, de solo lectura); sin él, se omite con la orden que la activa y
**no cuenta como verde**. ``tests/unit/design/test_breaklines_bank.py`` comprueba, con datos inventados y en el «verde», sus ayudas y que se omite.

**Las cifras esperadas, las tolerancias y la forma del banco no están aquí** (el código es público): se leen del fichero privado de la documentación (:mod:`tests.support.bank_figures`, recurso
``docs``). Sin la documentación, la comparación se omite con su motivo y **no cuenta como verde**. La salida no escribe ninguna ruta, ningún nombre de fichero ni ninguna coordenada del banco.

**CE-028-06** (D-13) pide que, con la versión vigente del banco, las roturas de cabeza y pie de Geoblender **coincidan con las del guion de la referencia** (sus capas de líneas de rotura de
las dos superficies, explotación y final) **donde las bermas caen en múltiplos de la equidistancia del guion** (5 m: el guion solo las busca ahí) con ±0,05 m en cota y ±5 % en longitud total, y
que **aparezcan donde el guion no las encontraba** (las bermas que no caen en un múltiplo). Lo que se ejecuta:

1. **Las líneas de la referencia** (``test_a_…``): las capas del guion traen, por superficie y tipo, la longitud total que dice el fichero privado (la del resumen del propio guion).
2. **Las cabezas y los pies en múltiplos** (``test_b_…``): por superficie, las roturas de Geoblender de **la superficie de la referencia** con **el escalonado registrado en la ficha de la
   cantera del banco** (la de la 014, ``test_quarry``: la altura de banco y el ancla del perfil de cada superficie, o los fondos «al fondo de cada muro», y el espesor mínimo):
   ``design.breaklines.profile_berm_grid`` (la rejilla de cotas de berma que mide la 013, RF-013-28, con su tolerancia de A12), ``from_berm_grid`` y ``filter_breaklines`` con los umbrales
   por defecto de D-5. **La referencia se mide con la tolerancia de cota de D-13** (decisión (a) del cierre de la 028, ``verificacion.md`` §9): sus bermas pueden tener pendiente de
   drenaje (de L a L + 0,05 m), que la rejilla de la 013 (10⁻⁶ m) no toma por berma, así que antes las celdas con movimiento a ±0,05 m de la cota de su berma pasan a esa cota
   (:func:`to_berm_levels`). El producto no cambia: un diseño de Geoblender no hace bermas drenadas. Nada se deduce de las curvas (RF-028-17). Por tipo (cabeza y pie), la longitud total en planta de las de Geoblender a cota múltiplo (±0,05 m) frente a la de las del
   guion, ±5 %; y cada cota de Geoblender, una del guion de la misma superficie y tipo, ±0,05 m. La salida da además, por cota, las longitudes de los dos, qué parte de cada una queda a
   una celda de la otra (:func:`covered`) y lo quebrada que es cada una (:func:`jaggedness`: su longitud frente a la simplificada a 1 m).
3. **Las bermas fuera de los múltiplos** (``test_c_…``): las roturas de Geoblender a una cota que no es múltiplo. Solo pueden salir si la ficha registra un ancla que no cae en la
   retícula del guion (los fondos «al fondo de cada muro» o un ancla fuera de ella); si no, la prueba **se omite con ese motivo** (no cuenta como verde) y la salida dice cuánto de la
   referencia es meseta a otra cota y cuánto da el guion como bordes de plataforma.

**Lo que se declara y no se ajusta**: las tolerancias de D-13 y los umbrales de D-5. **Nunca se ajusta un parámetro para que pase**: una cifra fuera de su tolerancia **falla y dice la
cifra**, con su explicación en la salida.
"""

from __future__ import annotations

import math
import re
import shutil
import sqlite3
import tempfile
import time
import unittest
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from tests.banco.a import test_quarry as quarry_bank
from tests.support import bank_figures
from tests.support import bank_folder as bank
from tests.support.bank_folder import BankShapeError
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
geotiff = import_geoblender("gis.geotiff")
breaklines = import_geoblender("design.breaklines")
design_model = import_geoblender("design.model")
design_report = import_geoblender("design.report")
quarry = import_geoblender("design.quarry")
wkb = import_geoblender("core.gpkg.wkb")

NAME = "CE-028-06"
BANK_NAME = "a"
ENV = bank.ENV
KINDS = ("crest", "toe")
"""Los tipos de Geoblender que se comparan: la cabeza y el pie de un banco."""
KIND_LABELS = {"crest": "cabezas", "toe": "pies"}
REACH_CELLS = 1
"""Hasta dónde se busca la otra línea al medir lo que se cubre (celdas de 1 m a cada lado, más la propia)."""
JAGGED_SIMPLIFY_M = 1.0
"""La simplificación con que se mide lo quebrada que es una línea (m)."""
STEP_M = 0.5
"""El paso con que se densifica una línea al medir lo que se cubre (m)."""


# --- El fichero privado ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Expected:
    """Las tolerancias de D-13 (cota en m y longitud en %), la equidistancia del guion (m) y, por superficie del guion, la longitud total de sus líneas por tipo (m, la de su resumen)."""

    level_tol_m: float
    length_tol_pct: float
    multiple_m: float
    totals: Mapping[str, Mapping[str, float]]

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Expected:
        number = bank_figures.number
        found = bank_figures.section(table, "longitudes_m")
        totals: dict[str, dict[str, float]] = {}
        for surface, kinds in found.items():
            if not isinstance(kinds, Mapping) or not kinds:
                raise BankShapeError(f"el fichero de las cifras: «longitudes_m.{surface}» no es un objeto de longitudes")
            totals[str(surface)] = {str(kind): number(kinds, kind) for kind in kinds}
        return cls(number(table, "cota_tolerancia_m"), number(table, "longitud_tolerancia_pct"), number(table, "multiplo_m"), totals)


@dataclass(frozen=True, slots=True)
class Layout:
    """La forma del banco (``forma``): el patrón de las capas de rotura del guion (con los grupos ``version`` y ``superficie``), su capa y sus campos, el nombre de cada tipo en el guion
    (cabeza, pie y borde de plataforma) y, por superficie del guion, el lado de la ficha de la cantera que es (``final`` o ``explotacion``)."""

    lines: re.Pattern[str]
    layer: str
    kind_field: str
    level_field: str
    kinds: Mapping[str, str]
    platform: str
    sides: Mapping[str, str]

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Layout:
        text = bank_figures.text
        kinds = bank_figures.section(table, "tipos")
        sides = bank_figures.section(table, "lados")
        if set(kinds) != {*KINDS, "platform"}:
            raise BankShapeError("el fichero de las cifras: «forma.tipos» da el nombre de crest, toe y platform")
        if not sides or any(str(value) not in quarry_bank.SIDES.values() for value in sides.values()):
            raise BankShapeError("el fichero de las cifras: «forma.lados» da, por superficie del guion, «final» o «explotacion»")
        return cls(bank_figures.pattern(table, "patron_roturas", "version", "superficie"), text(table, "capa"), text(table, "campo_tipo"), text(table, "campo_cota"),
                   {kind: text(kinds, kind) for kind in KINDS}, text(kinds, "platform"), {str(key): str(value) for key, value in sides.items()})


def private_figures() -> tuple[Expected, Layout]:
    """Lo del fichero privado de CE-028-06 (``unittest.SkipTest`` sin la documentación o sin el fichero)."""
    found = bank_figures.figures(BANK_NAME, NAME)
    return Expected.from_mapping(found["esperado"]), Layout.from_mapping(found["forma"])


# --- Las cuentas (las prueba el «verde» con datos inventados) -------------------------------------------------------------


def plan_length(xyz: np.ndarray) -> float:
    """La longitud en planta de una línea ``(n, 2 o 3)`` (m)."""
    points = np.asarray(xyz, dtype=np.float64)
    return float(np.hypot(*np.diff(points[:, :2], axis=0).T).sum()) if len(points) > 1 else 0.0


def on_multiple(level: float, multiple_m: float, tol_m: float) -> bool:
    """Si la cota ``level`` está a ±``tol_m`` de un múltiplo de ``multiple_m``."""
    return abs(level - multiple_m * round(level / multiple_m)) <= tol_m


@dataclass(frozen=True, slots=True)
class Line:
    """Una línea de una de las dos fuentes: su tipo (``crest`` o ``toe``), su cota (m) y sus vértices ``(n, 3)``."""

    kind: str
    level_m: float
    xyz: np.ndarray

    @property
    def length_m(self) -> float:
        return plan_length(self.xyz)


def by_level(lines: Iterable[Line], kind: str) -> dict[float, float]:
    """La longitud en planta (m) de las líneas del tipo ``kind`` por su cota, de menor a mayor."""
    found: Counter[float] = Counter()
    for line in lines:
        if line.kind == kind:
            found[line.level_m] += line.length_m
    return dict(sorted(found.items()))


def unmatched_levels(found: Iterable[float], reference: Iterable[float], tol_m: float) -> list[float]:
    """Las cotas de ``found`` sin una de ``reference`` a ±``tol_m``, en su orden."""
    wanted = sorted(set(reference))
    return [level for level in found if not any(abs(level - other) <= tol_m for other in wanted)]


def relative_pct(found: float, wanted: float) -> float:
    """La diferencia de ``found`` frente a ``wanted`` (%)."""
    return 100.0 * (found - wanted) / wanted if wanted else (math.inf if found else 0.0)


def check_totals(found: Mapping[str, float], reference: Mapping[str, float], tol_pct: float) -> list[tuple[str, bool, str]]:
    """Por tipo: (tipo, dentro de ±``tol_pct``, texto) de la longitud total de Geoblender frente a la del guion."""
    checks = []
    for kind in KINDS:
        mine, theirs = found.get(kind, 0.0), reference.get(kind, 0.0)
        difference = relative_pct(mine, theirs)
        inside = abs(difference) <= tol_pct
        checks.append((kind, inside, f"{KIND_LABELS[kind]}: Geoblender {bank.number(mine, 1)} m, el guion {bank.number(theirs, 1)} m, "
                                     f"{bank.percent(difference / 100.0, 3)} (±{bank.number(tol_pct, 1)} %)"))
    return checks


def densified(xyz: np.ndarray, step_m: float = STEP_M) -> np.ndarray:
    """Los puntos en planta de una línea cada ``step_m`` como mucho, con sus vértices."""
    points = np.asarray(xyz, dtype=np.float64)[:, :2]
    parts = [points[:1]]
    for a, b in zip(points[:-1], points[1:], strict=True):
        count = max(1, math.ceil(float(np.hypot(*(b - a))) / step_m))
        parts.append(a + (b - a) * (np.arange(1, count + 1) / count)[:, None])
    return np.vstack(parts)


def _cells(points: np.ndarray) -> np.ndarray:
    return np.floor(points).astype(np.int64)


def covered(lines: Sequence[np.ndarray], others: Sequence[np.ndarray], reach_cells: int = REACH_CELLS) -> float:
    """Qué parte (de 0 a 1, por puntos densificados) de ``lines`` cae a ``reach_cells`` celdas de 1 m o menos de una de ``others`` (1 si no hay ``lines``)."""
    near: set[tuple[int, int]] = set()
    for xyz in others:
        cells = _cells(densified(xyz))
        for d_x in range(-reach_cells, reach_cells + 1):
            for d_y in range(-reach_cells, reach_cells + 1):
                near.update(map(tuple, (cells + (d_x, d_y)).tolist()))
    total = hit = 0
    for xyz in lines:
        cells = _cells(densified(xyz)).tolist()
        total += len(cells)
        hit += sum(1 for cell in cells if tuple(cell) in near)
    return hit / total if total else 1.0


def to_berm_levels(values: np.ndarray, moved: np.ndarray, height: float | np.ndarray, anchor: float | np.ndarray, tol_m: float) -> tuple[np.ndarray, int]:
    """La decisión (a) del cierre de la 028 (``verificacion.md`` §9): la referencia se mide con la tolerancia de cota de D-13. Una copia de ``values`` (m) con cada celda con movimiento
    (``moved``) a ±``tol_m`` de la cota de su berma (``anchor + k · height``, la de A12) llevada a esa cota, y cuántas cambian de cota (más de 10⁻⁶ m). Así una berma con pendiente
    de drenaje (de L a L + 0,05 m) es una berma para la rejilla de la 013, que solo toma las celdas a 10⁻⁶ m de su cota. La cota se compara como la guarda el fichero, en float32:
    a ``tol_m`` se le suma un ulp de float32 de la cota (1,5·10⁻⁵ m a 200 m), para que L + 0,05 escrito en el fichero entre. Las entradas no se modifican."""
    levels = np.asarray(values, dtype=np.float64)
    with np.errstate(invalid="ignore", over="ignore"):
        nearest = anchor + height * np.rint((levels - anchor) / height)
        gap = np.abs(levels - nearest)
        stored = np.spacing(np.abs(levels).astype(np.float32)).astype(np.float64)
        take = np.asarray(moved, dtype=bool) & np.isfinite(levels) & (gap <= tol_m + stored)
    found = levels.copy()
    found[take] = nearest[take]
    return found, int(np.count_nonzero(take & (gap > breaklines.ANCHOR_TOLERANCE_M)))


def jaggedness(lines: Sequence[np.ndarray], simplify_m: float = JAGGED_SIMPLIFY_M) -> float:
    """La longitud en planta de ``lines`` frente a la de las mismas simplificadas con ``simplify_m`` (1 si no hay)."""
    whole = sum(plan_length(xyz) for xyz in lines)
    simple = sum(plan_length(breaklines._simplify(np.asarray(xyz, dtype=np.float64), simplify_m)) for xyz in lines)
    return whole / simple if simple else 1.0


# --- El banco -------------------------------------------------------------------------------------------------------------


def read_script_lines(path: Path, layout: Layout, temp: Path) -> tuple[list[Line], list[np.ndarray], float]:
    """Las cabezas y los pies del guion de una capa de rotura (copiada a ``temp``: un GeoPackage no se abre en el banco), sus bordes de plataforma y la longitud total de estos (m)."""
    copy = temp / f"roturas{len(list(temp.iterdir()))}.gpkg"
    shutil.copyfile(path, copy)
    names = {value: kind for kind, value in layout.kinds.items()}
    conn = sqlite3.connect(f"file:{copy.as_posix()}?mode=ro", uri=True)
    try:
        (column,) = conn.execute("SELECT column_name FROM gpkg_geometry_columns WHERE table_name = ?", (layout.layer,)).fetchone()
        rows = conn.execute(f'SELECT "{layout.kind_field}", "{layout.level_field}", "{column}" FROM "{layout.layer}" WHERE "{column}" IS NOT NULL ORDER BY fid').fetchall()
    except (sqlite3.Error, TypeError) as error:
        raise BankShapeError(f"la capa de rotura del guion no tiene la capa, los campos o la geometría de la forma ({type(error).__name__})") from None
    finally:
        conn.close()
    found: list[Line] = []
    platforms: list[np.ndarray] = []
    for kind, level, blob in rows:
        xyz = np.asarray(wkb.decode_geometry(bytes(blob)).coords, dtype=np.float64)
        if kind in names:
            found.append(Line(names[kind], float(level), xyz))
        elif kind == layout.platform:
            platforms.append(xyz)
    return found, platforms, sum(plan_length(xyz) for xyz in platforms)


def anchor_of(side: Any, floors: np.ndarray | None, grid: Any) -> float | np.ndarray:
    """El ancla registrada en la ficha para un lado: la de su perfil o, «al fondo de cada muro», la rejilla de anclas de sus fondos (RF-014-11)."""
    if side.anchor is design_model.AnchorMode.NEAREST_FLOOR:
        if floors is None:
            raise BankShapeError("la ficha ancla un lado «al fondo de cada muro» sin sus fondos")
        return quarry_bank._last(quarry.floor_anchor_steps(quarry_bank._floor_map(floors, grid), grid, budget_s=quarry_bank.BUDGET_S)).grid
    return float(side.profile.anchor_m)


@dataclass(frozen=True, slots=True)
class SideResult:
    """Lo de una superficie: las roturas de Geoblender (cabezas y pies), lo que descartaron los filtros, las del guion, sus bordes de plataforma y su longitud, la altura y el ancla de la
    ficha (``None`` si es una rejilla), lo que de la referencia es meseta (celdas con movimiento y una vecina a su misma cota) fuera de los múltiplos (celdas y cotas distintas) y las
    celdas que la tolerancia de cota de D-13 llevó a la cota de su berma (:func:`to_berm_levels`)."""

    mine: list[Line]
    discarded: Mapping[str, int]
    theirs: list[Line]
    platforms: list[np.ndarray]
    platform_m: float
    height_m: float
    anchor_m: float | None
    off_cells: int
    off_levels: int
    seconds: float
    drained_cells: int


def off_multiple_flats(surface: np.ndarray, moved: np.ndarray, multiple_m: float, tol_m: float, min_cells: int = 30) -> tuple[int, int]:
    """Solo para la salida (no hace roturas: RF-028-17): las celdas con movimiento de ``surface`` con una vecina de su fila o su columna a su misma cota (±10⁻⁶ m) que no están en un múltiplo,
    en cotas con al menos ``min_cells`` celdas, y cuántas cotas distintas son."""
    same = np.zeros(surface.shape, dtype=bool)
    with np.errstate(invalid="ignore"):
        across = np.abs(surface[:, 1:] - surface[:, :-1]) <= 1e-6
        down = np.abs(surface[1:, :] - surface[:-1, :]) <= 1e-6
    same[:, 1:] |= across
    same[:, :-1] |= across
    same[1:, :] |= down
    same[:-1, :] |= down
    values = np.round(surface[same & moved & np.isfinite(surface)], 6)
    counts = Counter(values.tolist())
    off = {level: count for level, count in counts.items() if count >= min_cells and not on_multiple(level, multiple_m, tol_m)}
    return sum(off.values()), len(off)


def compare_side(surface: Any, start: np.ndarray, side: Any, floors: np.ndarray | None, min_thickness_m: float, theirs: list[Line], platforms: list[np.ndarray],
                 platform_m: float, expected: Expected) -> SideResult:
    """Las roturas de Geoblender de la superficie de la referencia ``surface`` con el escalonado del lado ``side`` de la ficha (véase el módulo, 2)."""
    began = time.perf_counter()
    anchor = anchor_of(side, floors, surface.grid)
    height = float(side.profile.height_m)
    values = np.asarray(surface.values, dtype=np.float64)
    moved = design_report.moved_cells(start, values, min_thickness_m)
    measured, drained = to_berm_levels(values, moved, height, anchor, expected.level_tol_m)
    leveled = gis.Raster(surface.grid, measured, surface.crs, surface.vertical)
    berms = breaklines.profile_berm_grid(leveled, start, height, anchor, min_thickness_m)
    found = breaklines.filter_breaklines(breaklines.from_berm_grid(berms, leveled), "berms", breaklines.BreaklineFilters(), berms=berms, surface=leveled)
    seconds = time.perf_counter() - began
    mine = [Line(line.kind, float(line.level_m), line.xyz) for line in found.lines if line.kind in KINDS and line.level_m is not None]
    off_cells, off_levels = off_multiple_flats(values, moved, expected.multiple_m, expected.level_tol_m)
    return SideResult(mine, found.discarded, theirs, platforms, platform_m, height, None if isinstance(anchor, np.ndarray) else anchor, off_cells, off_levels, seconds,
                      drained)


def read_bank(folder: Path, expected: Expected, layout: Layout) -> dict[str, SideResult]:
    """Las dos superficies del guion comparadas (véase el módulo)."""
    version_dir = bank.find_version(folder)
    match = bank.VERSION_PATTERN.match(version_dir.name)
    assert match is not None
    number = int(match.group(1))
    version = bank.files(version_dir)
    everything = bank.files(folder)
    problems: list[str] = []
    sheet = quarry_bank._read_sheet(version, everything, problems)
    starts = bank.distinct(bank.tiffs(version, bank.START_PATTERN) or bank.tiffs(everything, bank.START_PATTERN))
    if len(starts) != 1:
        problems.append(f"la superficie de partida: se esperaba una y hay {quarry_bank._count(starts)}")
    paths = {} if sheet is None else quarry_bank._resolve(sheet, version, everything, problems)
    scripts: dict[str, Path] = {}
    for surface in layout.sides:
        found = [path for path in (version or everything) if (hit := layout.lines.match(path.name)) and int(hit.group("version")) == number
                 and hit.group("superficie").casefold() == surface.casefold()]
        found = bank.distinct(found)
        if len(found) != 1:
            problems.append(f"la capa de rotura del guion de la superficie «{surface}» de la versión vigente: se esperaba una y hay {quarry_bank._count(found)}")
        else:
            scripts[surface] = found[0]
    if problems or sheet is None:
        raise BankShapeError(quarry_bank._shape_message(problems))
    final = geotiff.read_geotiff(paths[quarry_bank._key(sheet.final.reference)])
    crs, vertical = bank.declared(final, "la superficie final de la referencia")
    grid = final.grid
    floors = None
    if sheet.floors is not None:
        floors = quarry_bank._read(paths[quarry_bank._key(sheet.floors)], grid, crs, "los fondos", problems)
    sides = {"final": sheet.final, "explotacion": sheet.exploitation}
    surfaces = {}
    for surface, side_key in layout.sides.items():
        values = quarry_bank._read(paths[quarry_bank._key(sides[side_key].reference)], grid, crs, f"la superficie «{surface}» de la referencia", problems)
        surfaces[surface] = values
    if problems:
        raise BankShapeError(quarry_bank._shape_message(problems))
    results: dict[str, SideResult] = {}
    with tempfile.TemporaryDirectory(prefix="gb-banco-028-") as name:
        temp = Path(name)
        ready = bank.on_grid(starts[0], grid, crs, vertical, temp, "partida", "la superficie de partida")
        start = np.asarray(geotiff.read_geotiff(ready).values, dtype=np.float64)
        for surface, side_key in layout.sides.items():
            theirs, platforms, platform_m = read_script_lines(scripts[surface], layout, temp)
            raster = gis.Raster(grid, surfaces[surface], crs, vertical)
            results[surface] = compare_side(raster, start, sides[side_key], floors, sheet.min_thickness_m, theirs, platforms, platform_m, expected)
    return results


# --- La comparación -------------------------------------------------------------------------------------------------------


class BreaklinesBankTest(unittest.TestCase):
    """CE-028-06: las roturas de cabeza y pie de Geoblender frente a las del guion de la referencia del banco A (véase el módulo)."""

    expected: Expected
    layout: Layout
    results: dict[str, SideResult]

    @classmethod
    def setUpClass(cls) -> None:
        folder = bank.bank_folder(ENV, BANK_NAME)
        cls.expected, cls.layout = private_figures()
        cls.results = read_bank(folder, cls.expected, cls.layout)

    def test_a_the_script_lines_are_those_of_the_private_file(self) -> None:
        """CE-028-06: las capas del guion traen, por superficie y tipo, la longitud total de su resumen (±1 m: el resumen va en metros enteros)."""
        for surface, result in self.results.items():
            wanted = self.expected.totals[surface]
            found = {kind: sum(line.length_m for line in result.theirs if line.kind == kind) for kind in KINDS}
            found["platform"] = result.platform_m
            bank.report(f"{NAME}: el guion, {surface}: cabezas {bank.number(found['crest'], 1)} m, pies {bank.number(found['toe'], 1)} m y bordes de plataforma "
                        f"{bank.number(found['platform'], 1)} m; cotas de cabezas y pies de {bank.number(min(line.level_m for line in result.theirs), 2)} a "
                        f"{bank.number(max(line.level_m for line in result.theirs), 2)} m")
            for kind, value in found.items():
                with self.subTest(superficie=surface, tipo=kind):
                    self.assertAlmostEqual(value, wanted[kind], delta=1.0)
            with self.subTest(superficie=surface, que="cotas en múltiplos"):
                self.assertTrue(all(on_multiple(line.level_m, self.expected.multiple_m, self.expected.level_tol_m) for line in result.theirs))

    def test_b_crests_and_toes_where_the_berms_fall_on_multiples(self) -> None:
        """CE-028-06, RF-028-16, RF-028-19, D-13: por superficie y tipo, la longitud total de las roturas de Geoblender en múltiplos frente a la del guion (±5 %) y cada cota de Geoblender, una
        del guion (±0,05 m)."""
        expected = self.expected
        failures: list[str] = []
        for surface, result in self.results.items():
            anchor = "una rejilla de anclas" if result.anchor_m is None else f"ancla {bank.number(result.anchor_m, 2)} m"
            discarded = ", ".join(f"{count} {reason}" for reason, count in sorted(result.discarded.items())) or "ninguna"
            bank.report(f"{NAME}: {surface}: escalonado de la ficha, banco de {bank.number(result.height_m, 1)} m y {anchor}; Geoblender da {len(result.mine)} cabezas y pies en "
                        f"{bank.number(result.seconds, 1)} s (descartadas: {discarded}); celdas llevadas a la cota de su berma con la tolerancia de cota: {result.drained_cells}")
            mine = [line for line in result.mine if on_multiple(line.level_m, expected.multiple_m, expected.level_tol_m)]
            totals_mine = {kind: sum(line.length_m for line in mine if line.kind == kind) for kind in KINDS}
            totals_theirs = {kind: sum(line.length_m for line in result.theirs if line.kind == kind) for kind in KINDS}
            for kind, inside, text in check_totals(totals_mine, totals_theirs, expected.length_tol_pct):
                bank.report(f"{NAME}: {surface}: {text}: {'dentro' if inside else 'FUERA'}")
                if not inside:
                    failures.append(f"{surface}: {text}")
                levels_mine, levels_theirs = by_level(mine, kind), by_level(result.theirs, kind)
                for level in sorted(set(levels_mine) | set(levels_theirs)):
                    bank.report(f"{NAME}: {surface}: {KIND_LABELS[kind]} a {bank.number(level, 2)} m: Geoblender {bank.number(levels_mine.get(level, 0.0), 1)} m, "
                                f"el guion {bank.number(levels_theirs.get(level, 0.0), 1)} m")
                lost = unmatched_levels(levels_mine, levels_theirs, expected.level_tol_m)
                if lost:
                    failures.append(f"{surface}, {KIND_LABELS[kind]}: cotas de Geoblender que el guion no tiene: {', '.join(bank.number(level, 2) for level in lost)} m")
                ours = [line.xyz for line in mine if line.kind == kind]
                others = [line.xyz for line in result.theirs if line.kind == kind]
                bank.report(f"{NAME}: {surface}: {KIND_LABELS[kind]}: de Geoblender, {bank.number(100 * covered(ours, others), 1)} % a una celda de las del guion; del guion, "
                            f"{bank.number(100 * covered(others, ours), 1)} % a una celda de las de Geoblender; quiebro (longitud frente a la simplificada a "
                            f"{bank.number(JAGGED_SIMPLIFY_M, 1)} m): Geoblender {bank.number(jaggedness(ours), 4)}, el guion {bank.number(jaggedness(others), 4)}")
        if failures:
            self.fail("CE-028-06 fuera de la tolerancia de D-13: " + "; ".join(failures))

    def test_c_berms_off_the_multiples_where_the_script_did_not_find_them(self) -> None:
        """CE-028-06, RF-028-16: las cabezas y los pies de Geoblender a una cota que no es múltiplo, que el guion no encontraba (los daba como bordes de plataforma de cota variable)."""
        expected = self.expected
        anchored = []
        for surface, result in self.results.items():
            off = [line for line in result.mine if not on_multiple(line.level_m, expected.multiple_m, expected.level_tol_m)]
            bank.report(f"{NAME}: {surface}: la referencia tiene {result.off_cells} celdas de meseta con movimiento en {result.off_levels} cotas que no son múltiplo (≥ 30 celdas por cota); "
                        f"el guion da {len(result.platforms)} bordes de plataforma ({bank.number(result.platform_m, 1)} m); Geoblender, {len(off)} cabezas y pies fuera de los múltiplos "
                        f"({bank.number(sum(line.length_m for line in off), 1)} m)")
            if result.anchor_m is not None and on_multiple(result.anchor_m, expected.multiple_m, expected.level_tol_m) \
                    and on_multiple(result.height_m, expected.multiple_m, expected.level_tol_m):
                anchored.append(surface)
                continue
            with self.subTest(superficie=surface):
                self.assertTrue(off, "con un ancla fuera de los múltiplos, Geoblender da cabezas y pies fuera de ellos")
        if anchored:
            raise unittest.SkipTest(f"OMITIDO: {BANK_NAME}: {NAME}, fuera de los múltiplos: la ficha del banco registra para {', '.join(anchored)} un ancla fija en la retícula del guion (sin los fondos «al "
                                    "fondo de cada muro»): con ese escalonado registrado no hay bermas fuera de los múltiplos que comparar; la referencia ancla la explotación al fondo "
                                    "de cada muro y el banco no trae esos fondos")


if __name__ == "__main__":
    unittest.main()
