# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco A de las restricciones: las de su versión vigente frente a sus superficies de diseño (spec 012, T32; CE-012-08; HU-012-5; RF-012-21, RF-012-22; plan 012 §7.1,
«Banco privado»; constitución, principio 2).

Solo la ejecuta el arnés de los bancos (``tools/bench_banks.py``) con ``tools/check.py --banco`` y con ``GEOBLENDER_BANK_A_DIR`` apuntando a la carpeta del banco; sin la variable (o si no es una
carpeta), se omite y **no cuenta como verde**. ``tests/unit/reserves/test_constraints_bank.py`` comprueba, con una carpeta sintética y una forma **inventada** y en el «verde», la comparación y que
se omite.

**La cifra esperada y la forma del banco no están aquí** (el código es público): se leen del fichero privado de la documentación (:mod:`tests.support.bank_figures`, recurso ``docs``): cuántas
superficies de diseño hay, con qué patrones se buscan los ficheros, qué campo numera las zonas, qué tipo de restricción es cada zona, cuáles entran en el criterio, cuál solo se informa, qué área
se mide (en qué zona y en qué sentido) y cuánto da en la referencia. Sin la documentación, la comparación se omite con su motivo y **no cuenta como verde**.

**Solo lectura**: los GeoPackage se copian a una carpeta temporal de ``%TEMP%`` (``gis.vector.copy_source``: nunca se abren los del banco), los GeoTIFF solo se leen, y el arnés comprueba que la
carpeta queda igual (RNF-001-05). Ni la ruta ni el nombre de ningún fichero, capa o versión del banco se escriben aquí ni en la salida: solo «superficie i de n» y las cifras de la comparación.

**La forma que se espera** (todo se busca en la carpeta y sus subcarpetas, sin seguir enlaces, en un orden fijo; la versión vigente primero y, si no está allí, el resto del banco; las copias
iguales, mismo sha256, cuentan como una; los GeoPackage por el nombre del fichero y por su CRS). Si el banco no la tiene, la comparación dice **todo** lo que no encuentra:

1. **La versión vigente** y **la superficie de partida**: como en ``test_res_volumes``.
2. **Las superficies de diseño**: los GeoTIFF de la versión vigente cuyo nombre casa con el patrón de superficie (menos los sombreados y la de partida), las que diga la forma. Declaran su CRS
   (nunca se supone: si no, la comparación falla); si alguna tiene otra rejilla que la primera, se lleva a ella con el remuestreo de Geoblender (el método por defecto, RF-006-11), en un temporal.
   La rejilla de la primera es la de las máscaras.
3. **El límite legal**, **el perímetro de actuación** y **las zonas**: un GeoPackage cada uno (por su patrón), con una capa de polígonos en el CRS de las superficies (las capas de otro CRS se
   descartan y se cuentan).
4. **Las zonas**: una entidad por zona; su número, el primer entero del primer campo de zona que lo tenga (si ninguno, el número de entidad). Cada zona de la forma se declara con su tipo; las
   demás entidades de la capa no son una restricción. Faltan zonas: se dice cuáles.

**Lo declarado** (``core.constraints.provenance.constraints_from_entities``, como «Crear desde una capa»): el límite legal y el perímetro (uno por entidad) y las zonas, con motivo y decisor de la
comparación, **sin resguardo** (0 m) y peso 1 en las «preferible no afectar» (sin juicio). Se compilan sobre la rejilla de la primera superficie con ``gis.masks.compile`` y se verifica cada
superficie frente a la de partida con ``reserves.compliance`` y el espesor mínimo de 0,02 m (D-6).

**La comparación**: (a) el informe de los límites es coherente (la intersección y la franja suman el perímetro) y hay franja o no como en la referencia; (b) 0 m³ de corte fuera del límite legal,
de movimiento fuera del perímetro y de corte en las zonas del criterio, en cada superficie (``counted_m3`` exactamente 0: basta una celda por encima del espesor mínimo para no cumplir); (c) el
**área medida** que declara la forma (las celdas de una zona —fuera del límite legal, fuera del perímetro o dentro de una zona numerada— cuyo movimiento en un sentido, corte o relleno, pasa del
espesor mínimo, recontado aparte con las rejillas), de la superficie que más tiene, frente a la de la referencia, que contó celdas nominales: ``R · A / A_nominal`` (``A`` el área real de la
celda; ``A_nominal`` el producto de los pasos al centímetro, como en CE-011-05). La diferencia admitida es la que explica la regla de borde de D-1 (la referencia puede contar las celdas por su
centro u otra regla): solo puede diferir en las celdas de borde (las de la zona contiguas, de lado o esquina, a una que no es de ella) con ese movimiento, más medio m² nominal del redondeo de la
referencia. Las cifras se imprimen en líneas ``CE-012-08: …``, para anotarlas en la verificación del H3.
"""

from __future__ import annotations

import re
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import numpy as np

from tests.support import bank_figures
from tests.support import bank_folder as shape
from tests.support.bank_folder import ENV, BankShapeError
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
geotiff = import_geoblender("gis.geotiff")
vector = import_geoblender("gis.vector")
gis_messages = import_geoblender("gis.messages")
model = import_geoblender("core.constraints.model")
cparams = import_geoblender("core.constraints.params")
cprov = import_geoblender("core.constraints.provenance")
combine = import_geoblender("gis.masks.combine")
compile_mod = import_geoblender("gis.masks.compile")
overlay = import_geoblender("gis.masks.overlay")
compliance = import_geoblender("reserves.compliance")

T = model.ConstraintType
P = model.ConstraintParam

NAME = "CE-012-08"  # el nombre de las líneas de la comparación
BANK_NAME = "a"
MIN_THICKNESS_M = 0.02
"""El espesor mínimo de verificación (D-6)."""
BUFFER_M = 0.0
AVOID_WEIGHT = 1.0
DECLARED_ON = date(2026, 11, 1)
DECLARED_BY = "Comparación del banco (CE-012-08)"
REASON = "Declarada por la comparación del banco (CE-012-08)"
BUDGET_S = 60.0
"""Lo que dura un paso de compilar como mucho: todo de una vez, no hay interfaz que atender."""

GPKG_SUFFIX = ".gpkg"
POLYGON_TYPES = ("POLYGON", "MULTIPOLYGON", "GEOMETRY")
CRITERIA = ("corte fuera del límite legal", "movimiento fuera del perímetro",
            "corte en las zonas del criterio")
OUTSIDE_REGIONS = {"limite_legal": (combine.ClassBit.LEGAL, compliance.OUTSIDE_LEGAL),
                   "perimetro": (combine.ClassBit.PERIMETER, compliance.OUTSIDE_PERIMETER)}
"""Las zonas medidas que son lo de fuera de un límite: su bit de la rejilla de clases y su
recinto de la verificación. Cualquier otra ha de ser el número de una zona de la forma."""
SENSES = ("corte", "relleno")
"""Los sentidos del movimiento que se puede medir."""


# --- La cifra esperada y la forma del banco (del fichero privado) -----------------------------


@dataclass(frozen=True, slots=True)
class Expected:
    """Las cifras de la referencia: el área medida (m², celdas nominales) y si el perímetro
    tiene franja fuera del límite legal."""

    area_m2: float
    has_strip: bool

    @classmethod
    def from_mapping(cls, table: Mapping[str, object]) -> Expected:
        """Las cifras de ``esperado``; :class:`BankShapeError` si faltan o no tienen su tipo."""
        strip = table.get("hay_franja")
        if not isinstance(strip, bool):
            raise BankShapeError("el fichero de las cifras: «hay_franja» no es verdadero o falso")
        return cls(bank_figures.number(table, "area_medida_m2"), strip)


@dataclass(frozen=True, slots=True)
class Layout:
    """La forma del banco: cuántas superficies de diseño hay, los patrones de los ficheros, los
    campos que numeran las zonas, el tipo de restricción de cada zona, las del criterio, la que
    solo se informa y el área que se mide (su zona y su sentido)."""

    surfaces: int
    surface: re.Pattern[str]
    shade: re.Pattern[str]
    legal: re.Pattern[str]
    perimeter: re.Pattern[str]
    zones: re.Pattern[str]
    zone_fields: tuple[str, ...]
    zone_types: Mapping[str, model.ConstraintType]
    criterion_zones: tuple[str, ...]
    reported_zone: str
    measure_region: str
    measure_sense: str

    @classmethod
    def from_mapping(cls, table: Mapping[str, object]) -> Layout:
        """La forma de ``forma``; :class:`BankShapeError` si falta algo o no tiene su tipo."""
        pattern = bank_figures.pattern
        count = bank_figures.number(table, "superficies")
        if count != int(count):
            raise BankShapeError("el fichero de las cifras: «superficies» no es un entero")
        types = bank_figures.section(table, "tipos_zona")
        try:
            kinds = {str(number): model.ConstraintType(value) for number, value in types.items()}
        except ValueError:
            raise BankShapeError("el fichero de las cifras: «tipos_zona» tiene un tipo que "
                                 "no es de restricción") from None
        criterion = bank_figures.texts(table, "zonas_criterio")
        reported = bank_figures.text(table, "zona_informada")
        if not kinds or not set(criterion) <= set(kinds) or reported not in kinds:
            raise BankShapeError("el fichero de las cifras: las zonas del criterio y la "
                                 "informada han de estar en «tipos_zona»")
        measure = bank_figures.section(table, "medida")
        region = bank_figures.text(measure, "zona")
        sense = bank_figures.text(measure, "sentido")
        if (region not in OUTSIDE_REGIONS and region not in kinds) or sense not in SENSES:
            raise BankShapeError("el fichero de las cifras: «medida» necesita una zona conocida y "
                                 "un sentido («corte» o «relleno»)")
        return cls(int(count), pattern(table, "patron_superficie"),
                   pattern(table, "patron_sombreado"), pattern(table, "patron_limite_legal"),
                   pattern(table, "patron_perimetro"), pattern(table, "patron_recintos"),
                   bank_figures.texts(table, "campos_zona"), kinds, criterion, reported, region,
                   sense)


def private_figures() -> tuple[Expected, Layout]:
    """Las cifras esperadas y la forma del banco del fichero privado; :class:`unittest.SkipTest` sin
    la documentación (:func:`tests.support.bank_figures.figures`)."""
    found = bank_figures.figures(BANK_NAME, NAME)
    return (Expected.from_mapping(bank_figures.section(found, "esperado")),
            Layout.from_mapping(bank_figures.section(found, "forma")))


# --- Buscar en el banco ---------------------------------------------------------------------


def _count(found: Sequence[object]) -> str:
    return "ninguna" if not found else f"{len(found)} distintas"


def _gpkgs(paths: list[Path], pattern: re.Pattern[str]) -> list[Path]:
    return [path for path in paths
            if path.suffix.lower() == GPKG_SUFFIX and pattern.search(path.stem)]


def _polygon_layers(paths: list[Path], crs: object, temp: Path
                    ) -> tuple[list[tuple[Path, object]], int]:
    """Las capas de polígonos en el CRS ``crs`` de los GeoPackage ``paths`` (sobre sus copias en
    ``temp``) y cuántas hay en otro CRS."""
    found: list[tuple[Path, object]] = []
    other = 0
    for number, path in enumerate(paths):
        target = temp / f"copia-{len(list(temp.iterdir()))}-{number}"
        target.mkdir()
        try:
            copy = vector.copy_source(path, target)
            layers = vector.list_layers(copy)
        except gis_messages.GisError:
            continue  # ilegible: no es una capa; si falta, se dice
        for info in layers:
            if not info.importable or info.geometry_type not in POLYGON_TYPES:
                continue
            if info.declared_crs is None or info.declared_crs.epsg != crs.epsg:
                other += 1
            else:
                found.append((copy, info))
    return found, other


def _layer(what: str, pattern: re.Pattern[str], version: list[Path], everything: list[Path],
           crs: object, temp: Path, problems: list[str]) -> object | None:
    """La capa de polígonos de ``what`` (véase la forma del banco, punto 3) como
    ``FeatureLayer``; si no está, o hay varias, se anota en ``problems``."""
    found, other = _polygon_layers(shape.distinct(_gpkgs(version, pattern)), crs, temp)
    if not found:
        rest = [path for path in _gpkgs(everything, pattern) if path not in version]
        more, others = _polygon_layers(shape.distinct(rest), crs, temp)
        found, other = more, other + others
    if len(found) != 1:
        extra = f"; {other} capas de polígonos en otro CRS" if other else ""
        problems.append(f"{what}: se esperaba un GeoPackage con una capa de polígonos en el CRS "
                        f"de las superficies (EPSG:{crs.epsg}) y hay {_count(found)}{extra}")
        return None
    copy, info = found[0]
    layer, _ = vector.features_from_layer(vector.read_layer(copy, info.name))
    if layer.kind != "polygon" or not len(layer):
        problems.append(f"{what}: la capa no tiene polígonos")
        return None
    return layer


# --- Lo declarado ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class Declared:
    """Las restricciones declaradas del banco con los valores de sus parámetros, el código de
    las de cada zona y cuántas entidades de los recintos no son una restricción."""

    constraints: tuple[model.Constraint, ...]
    resolved: Mapping[str, object]
    zone_codes: Mapping[str, tuple[str, ...]]
    rejected: int


def _first_integer(value: object) -> str | None:
    match = None if value is None else re.search(r"\d+", str(value))
    return None if match is None else str(int(match.group()))


def _zone_numbers(layer: object, fields: Sequence[str]) -> list[str]:
    """El número de zona de cada entidad de la capa de zonas (punto 4 de la forma)."""
    for wanted in fields:
        column = next((item.column for item in layer.columns
                       if item.field.casefold() == wanted), None)
        if column is None:
            continue
        numbers = [_first_integer(value) for value in layer.values[column]]
        if any(number is not None for number in numbers):
            return [number or "" for number in numbers]
    return [str(fid) for fid in layer.fids]


def _entities(layer: object, zones: Sequence[str] | None = None) -> tuple[object, ...]:
    kind = model.GeometryKind(layer.kind)
    return tuple(
        cprov.SourceEntity(int(fid), kind, parts, {} if zones is None else {"zona": zones[index]})
        for index, (fid, parts) in enumerate(zip(layer.fids, layer.parts, strict=True)))


def declare(limit: object, perimeter: object, zones: object, layout: Layout,
            problems: list[str]) -> Declared | None:
    """Declara las restricciones del banco (véase el módulo): el límite legal, el perímetro de
    actuación y las zonas de la forma."""
    named: list[tuple[str, object]] = []
    numbers = _zone_numbers(zones, layout.zone_fields)
    by_fid = dict(zip(zones.fids, numbers, strict=True))
    for layer, ctype, title, zone_numbers in (
            (limit, T.LEGAL_LIMIT, "Límite legal", None),
            (perimeter, T.ACTION_PERIMETER, "Perímetro de actuación", None),
            (zones, None, "Zona", numbers)):
        mapping = cprov.LayerMapping(
            ctype=ctype, type_field=None if ctype else "zona",
            type_values=None if ctype else layout.zone_types, reason=REASON, decided_by=DECLARED_BY,
            decided_on=DECLARED_ON)
        rows, _ = cprov.constraints_from_entities(
            _entities(layer, zone_numbers), mapping, layer=title, source_input=None)
        for index, row in enumerate(rows, start=1):
            label = f"{title} {by_fid[row.source_fid]}" if zone_numbers else (
                title if len(rows) == 1 else f"{title} {index}")
            named.append((label, row))
    missing = sorted(set(layout.zone_types) - {by_fid[row.source_fid] for label, row in named
                                               if label.startswith("Zona")})
    if missing:
        problems.append("los recintos de las zonas " + ", ".join(missing) + " (una entidad por "
                        "zona, con su número en un campo de zona)")
        return None
    taken: set[str] = set()
    rows: list[model.Constraint] = []
    codes: dict[str, list[str]] = {}
    for label, row in named:
        code = model.constraint_code(label, taken)
        taken.add(code)
        rows.append(replace(row, name=label, code=code))
        if label.startswith("Zona"):
            codes.setdefault(by_fid[row.source_fid], []).append(code)
    resolved: dict[str, object] = {}
    values = {P.ACTIVE: True, P.BUFFER_OUT: BUFFER_M, P.BUFFER_IN: BUFFER_M,
              P.WEIGHT: AVOID_WEIGHT}
    for row in rows:
        for param in row.ctype.requires:
            resolved[cparams.param_key(row.code, param)] = values[param]
    skipped = sum(1 for number in numbers if number not in layout.zone_types)
    return Declared(tuple(rows), resolved, {key: tuple(value) for key, value in codes.items()},
                    skipped)


# --- La comparación -------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class SurfaceResult:
    """Una superficie verificada: su etiqueta («superficie i de n»), la verificación por recinto,
    las celdas del área medida (recontadas aparte) y, de ellas, las de borde."""

    label: str
    check: object
    cells: int
    edge_cells: int


@dataclass(frozen=True, slots=True, eq=False)
class Comparison:
    """Las cifras de la versión vigente del banco."""

    cell_area_m2: float
    nominal_m2: float
    report: object
    declared: int
    rejected: int
    zone_codes: Mapping[str, tuple[str, ...]]
    surfaces: tuple[SurfaceResult, ...]
    reference_area_m2: float
    has_strip: bool
    layout: Layout

    @property
    def best(self) -> SurfaceResult:
        """La superficie con más área medida (la primera si hay empate)."""
        return max(self.surfaces, key=lambda item: item.cells)

    @property
    def reference_m2(self) -> float:
        """La cifra de referencia corregida por el área real de la celda (D-14 d)."""
        return self.reference_area_m2 * self.cell_area_m2 / self.nominal_m2

    def difference_m2(self) -> float:
        """Lo que sobra (+) o falta (−) del área medida frente a la referencia."""
        return self.best.cells * self.cell_area_m2 - self.reference_m2

    def explained_m2(self) -> tuple[float, float]:
        """La diferencia que se admite: (mínima, máxima), la regla de borde de D-1 y el redondeo
        de la referencia al m² nominal."""
        rounding = 0.5 * self.cell_area_m2 / self.nominal_m2
        return -rounding, self.best.edge_cells * self.cell_area_m2 + rounding

    def region_codes(self) -> tuple[str, ...]:
        """Los recintos de la verificación que forman la zona medida."""
        region = self.layout.measure_region
        if region in OUTSIDE_REGIONS:
            return (OUTSIDE_REGIONS[region][1],)
        return self.zone_codes[region]


def nominal_area(grid: object) -> float:
    """El área nominal de la celda: el producto de los pasos redondeados al centímetro."""
    return round(grid.dx, 2) * round(grid.dy, 2)


def _region(result: object, declared: Declared, layout: Layout, shape_: tuple[int, int]) -> np.ndarray:
    """La máscara de la zona medida: las celdas que no están enteras dentro de un límite, o las
    de los recintos de una zona numerada."""
    if layout.measure_region in OUTSIDE_REGIONS:
        bit = np.uint16(OUTSIDE_REGIONS[layout.measure_region][0])
        return (result.masks.classes & bit) == 0
    found = np.zeros(shape_, dtype=bool)
    for code in declared.zone_codes[layout.measure_region]:
        found |= result.prepared.zones[code].runs.mask(shape_)
    return found


def _measured(region: np.ndarray, start: np.ndarray, final: np.ndarray, sense: str) -> tuple[int, int]:
    """Las celdas de ``region`` con un movimiento del sentido ``sense`` que pasa del espesor
    mínimo y, de ellas, las de borde: las contiguas (8 vecinas) a una que no es de la zona."""
    with np.errstate(invalid="ignore"):
        change = final - start if sense == "relleno" else start - final
        moved = change > MIN_THICKNESS_M
    height, width = region.shape
    padded = np.pad(~region, 1)
    near = np.zeros_like(region)
    for dr in (0, 1, 2):
        for dc in (0, 1, 2):
            near |= padded[dr:dr + height, dc:dc + width]
    found = moved & region
    return int(np.count_nonzero(found)), int(np.count_nonzero(found & near))


def _compile(declared: Declared, grid: object) -> object:
    request = compile_mod.CompileRequest(declared.constraints, declared.resolved, grid=grid)
    last = None
    for step in compile_mod.compile_steps(request, budget_s=BUDGET_S):
        last = step
    return last.result


def _check_zones(result: object) -> tuple[object, ...]:
    """Los recintos de la verificación, como los da la compilación (``gis_mskz_``)."""
    prepared = result.prepared
    zones = {code: zone.runs for code, zone in prepared.zones.items()}
    for code in prepared.limits.legal_codes:
        zones[f"{code}{compliance.INNER_SUFFIX}"] = prepared.limits.legal_bands[code]
    ctypes = {code: zone.ctype for code, zone in prepared.zones.items()}
    weights = {code: zone.weight for code, zone in prepared.zones.items()
               if zone.weight is not None}
    return compliance.check_zones(result.masks.classes, zones, ctypes, weights)


def compare(folder: Path, expected: Expected, layout: Layout) -> Comparison:
    """CE-012-08 sobre el banco ``folder`` (véase el módulo)."""
    version = shape.files(shape.find_version(folder))
    everything = shape.files(folder)
    problems: list[str] = []
    paths = shape.distinct([
        path for path in shape.tiffs(version, layout.surface)
        if not layout.shade.search(path.stem) and not shape.START_PATTERN.search(path.stem)])
    if len(paths) != layout.surfaces:
        problems.append(f"las superficies de diseño de la versión vigente (GeoTIFF con el "
                        f"nombre de superficie, sin sombreados ni la de partida): se "
                        f"esperaban {layout.surfaces} y hay {len(paths)}")
    starts = shape.distinct(shape.tiffs(version, shape.START_PATTERN)
                            or shape.tiffs(everything, shape.START_PATTERN))
    if len(starts) != 1:
        problems.append("la superficie de partida (GeoTIFF con MDT, DEM, DTM o terreno en el "
                        f"nombre): se esperaba una y hay {_count(starts)}")
    if not paths:
        raise BankShapeError(_shape_message(problems))
    first = geotiff.read_geotiff(paths[0])
    crs, vertical = shape.declared(first, "la primera superficie de diseño")
    grid = first.grid
    with tempfile.TemporaryDirectory(prefix="gb-banco-012-") as name:
        temp = Path(name)
        limit = _layer("el límite legal", layout.legal, version, everything, crs, temp, problems)
        perimeter = _layer("el perímetro de actuación", layout.perimeter, version, everything,
                           crs, temp, problems)
        zones = _layer("los recintos", layout.zones, version, everything, crs, temp, problems)
        declared = (declare(limit, perimeter, zones, layout, problems)
                    if None not in (limit, perimeter, zones) else None)
        if problems or declared is None or len(starts) != 1:
            raise BankShapeError(_shape_message(problems))

        def values(path: Path, role: str, what: str) -> np.ndarray:
            ready = shape.on_grid(path, grid, crs, vertical, temp, role, what)
            return geotiff.read_geotiff(ready).values

        result = _compile(declared, grid)
        zones_to_check = _check_zones(result)
        region = _region(result, declared, layout, grid.shape)
        start = values(starts[0], "partida", "la superficie de partida")
        checked = []
        for number, path in enumerate(paths, start=1):
            final = values(path, f"final-{number}", f"la superficie de diseño {number}")
            check = compliance.check(grid, zones_to_check, start, final, MIN_THICKNESS_M)
            cells, edge = _measured(region, start, final, layout.measure_sense)
            checked.append(SurfaceResult(f"superficie {number} de {len(paths)}", check, cells,
                                         edge))
    return Comparison(grid.cell_area, nominal_area(grid), result.report, len(declared.constraints),
                      declared.rejected, declared.zone_codes, tuple(checked),
                      expected.area_m2, expected.has_strip, layout)


def _shape_message(problems: Sequence[str]) -> str:
    return ("el banco no tiene la forma que espera la comparación (véase el docstring de la "
            "comparación); no se encuentra:\n  - " + "\n  - ".join(problems))


# --- Salida en español ----------------------------------------------------------------------


def _where() -> str:
    return f"{NAME} (banco A, versión vigente"


def limits_line(result: Comparison) -> str:
    report = result.report
    outside = len(report.outside)
    return (
        f"{_where()}): restricciones declaradas: {result.declared}; entidades de los recintos "
        f"sin restricción: {result.rejected}; límite legal {shape.number(report.legal_ha, 2)} "
        f"ha, perímetro {shape.number(report.perimeter_ha, 2)} ha, intersección "
        f"{shape.number(report.intersection_ha, 2)} ha, franja perímetro ∖ límite legal "
        f"{shape.number(report.strip_ha, 2)} ha ({shape.number(report.strip_m2)} m²; partes: "
        f"{len(report.strip_parts)}); restricciones con parte fuera de la rejilla: {outside}"
    )


def surface_line(result: Comparison, item: SurfaceResult) -> str:
    check = item.check
    legal = check.zone(compliance.OUTSIDE_LEGAL)
    perimeter = check.zone(compliance.OUTSIDE_PERIMETER)
    protected = sum(check.zone(code).counted_m3 for number in result.layout.criterion_zones
                    for code in result.zone_codes[number])
    avoid = [check.zone(code) for code in result.zone_codes[result.layout.reported_zone]]
    return (
        f"{_where()}, {item.label}): fuera del límite legal, corte "
        f"{shape.number(legal.cut_m3)} m³ y relleno {shape.number(legal.fill_m3)} m³ "
        f"({shape.number(legal.moved_m2)} m² con movimiento); fuera del perímetro "
        f"{shape.number(perimeter.counted_m3)} m³; zonas del criterio {shape.number(protected)} m³; "
        f"zona informada {shape.number(sum(zone.cut_m3 for zone in avoid))} m³ de corte y "
        f"{shape.number(sum(zone.fill_m3 for zone in avoid))} m³ de relleno en "
        f"{shape.number(sum(zone.moved_m2 for zone in avoid))} m²; recintos que no cumplen: "
        f"{sum(1 for zone in check.totals if zone.verdict is compliance.Verdict.FAILS)}"
    )


def measure_line(result: Comparison) -> str:
    best = result.best
    low, high = result.explained_m2()
    return (
        f"{_where()}, área medida, {best.label}): Geoblender "
        f"{shape.number(best.cells * result.cell_area_m2)} m² "
        f"({best.cells} celdas de {shape.number(result.cell_area_m2, 6)} m²); referencia "
        f"{shape.number(result.reference_area_m2)} m² corregida (×"
        f"{shape.number(result.cell_area_m2 / result.nominal_m2, 9)}: celda real frente a "
        f"nominal de {shape.number(result.nominal_m2, 4)} m²) "
        f"{shape.number(result.reference_m2, 2)} m²; diferencia "
        f"{shape.number(result.difference_m2(), 2)} m² "
        f"({shape.percent(result.difference_m2() / result.reference_m2, 3)}); la regla de borde "
        f"(D-1) admite de {shape.number(low, 2)} a {shape.number(high, 2)} m² "
        f"({best.edge_cells} celdas de borde)"
    )


class ReferenceConstraintsTest(unittest.TestCase):
    """CE-012-08 con el banco A (RF-012-21, RF-012-22)."""

    result: Comparison | None = None

    @classmethod
    def setUpClass(cls) -> None:
        cls.result = None
        folder = shape.bank_folder()
        expected, layout = private_figures()
        result = compare(folder, expected, layout)
        shape.report(limits_line(result))
        for item in result.surfaces:
            shape.report(surface_line(result, item))
        shape.report(measure_line(result))
        cls.result = result

    def test_the_limits_report_is_consistent_with_the_reference(self) -> None:
        """CE-012-08, RF-012-05: sobre un límite legal y un perímetro declarados y con área, la
        intersección y la franja suman el perímetro, y hay franja o no como en la referencia."""
        report = self.result.report
        self.assertGreater(report.legal_m2, 0.0)
        self.assertGreater(report.perimeter_m2, 0.0)
        self.assertFalse(report.perimeter_from_legal)
        self.assertAlmostEqual(report.intersection_m2 + report.strip_m2, report.perimeter_m2,
                               delta=1e-9 * report.perimeter_m2)
        self.assertEqual(report.strip_m2 > 1e-9 * report.perimeter_m2, self.result.has_strip)

    def test_limits_and_protected_zones_are_zero_in_every_surface(self) -> None:
        """CE-012-08, RF-012-21, RF-012-22: en cada superficie de diseño, 0 m³ de corte fuera
        del límite legal, 0 m³ de movimiento fuera del perímetro y 0 m³ de corte en las zonas
        del criterio (cualquier celda por encima del espesor mínimo incumple)."""
        self.assertEqual(len(self.result.surfaces), self.result.layout.surfaces)
        for item in self.result.surfaces:
            check = item.check
            volumes = (
                check.zone(compliance.OUTSIDE_LEGAL).counted_m3,
                check.zone(compliance.OUTSIDE_PERIMETER).counted_m3,
                sum(check.zone(code).counted_m3 for number in self.result.layout.criterion_zones
                    for code in self.result.zone_codes[number]),
            )
            for criterion, volume in zip(CRITERIA, volumes, strict=True):
                with self.subTest(surface=item.label, criterion=criterion):
                    self.assertEqual(volume, 0.0, f"{shape.number(volume)} m³ incumplen")

    def test_the_measured_area_is_the_one_of_the_reference(self) -> None:
        """CE-012-08, RF-012-21: el área medida de la superficie que más tiene reproduce la de la
        referencia (corregida por el área real de la celda) salvo lo que explica la regla de
        borde de D-1; y, si en la zona solo hay movimiento de ese sentido, coincide con el área
        con movimiento que da la verificación."""
        result = self.result
        best = result.best
        low, high = result.explained_m2()
        difference = result.difference_m2()
        self.assertGreater(best.cells, 0)
        self.assertTrue(low <= difference <= high,
                        f"diferencia de {shape.number(difference, 2)} m² fuera de lo que "
                        f"explica la regla de borde ({shape.number(low, 2)} a "
                        f"{shape.number(high, 2)} m²)")
        codes = result.region_codes()
        zone = best.check.zone(codes[0])
        opposite = zone.cut_m3 if result.layout.measure_sense == "relleno" else zone.fill_m3
        if len(codes) == 1 and opposite == 0.0:
            counted = best.cells * result.cell_area_m2
            self.assertLessEqual(abs(zone.moved_m2 - counted), 1e-9 * max(counted, 1.0))


if __name__ == "__main__":
    unittest.main()
