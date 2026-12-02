# SPDX-License-Identifier: GPL-3.0-or-later
"""El dominio del destino del estéril: el perímetro a celdas, el derrame, las semillas del pie, la validación y los topes (spec 031, T05; HU-031-1; RF-031-01, 02, 06, 07; plan 031 §5.3.1 y §5.4 A1).

Solo arrays y números (nivel 8, Python puro con numpy): nada del proyecto. Lo que entrega:

- **Las celdas** (A1; :func:`dump_cells`, :class:`DumpCells`). El perímetro pasa a celdas con la regla de la 013 (D-16: **el centro de la celda dentro**, :func:`design.zones.polygons_cells`) y se
  ensancha con el derrame (:func:`design.morphology.dilate`, disco exacto). ``M`` (:attr:`DumpCells.fill`) es ``(perímetro ⊕ derrame) ∩ relleno admitido ∩ celdas con dato``; **las semillas del pie**
  (:attr:`DumpCells.seeds`) son todas las celdas de la ventana con dato **fuera de** ``M`` —también las que la 012 prohíbe rellenar dentro del perímetro (un intocable, la balsa; :attr:`DumpCells.blocked`)—,
  cada una a la cota del apoyo (:meth:`DumpCells.seed_levels`). Todo se calcula en la **ventana** del destino (:func:`dump_window`: la caja del perímetro más el derrame más tres celdas, recortada a la
  rejilla), con las coordenadas absolutas en float64 y los arrays de solo lectura. Con el máximo de la rejilla de pasos cuadrados (ADR-0014).
- **La validación** (RF-031-02; :func:`validate`, :func:`profile_of`, :func:`check_set`): **siempre con la capa, el destino, el campo y el valor** y sin elegir ningún valor por la persona. Un rechazo es un
  :class:`~design.messages.DesignError` (el primero que se encuentra); lo único que devuelve son los **avisos** que no impiden crear (el solape de dos derrames, H-13, que solo avisa).
- **Los topes** (RF-031-06; :func:`magnitude_findings`, :func:`pending_confirmation`): el área, el volumen y el relleno fuera del perímetro más el derrame, como un **aviso** con el destino, la cifra, el tope
  y el lugar; sin la confirmación de una persona (:class:`~design.dump_model.DumpConfirmation`) no se crea.

Ninguna entrada se modifica. **Perezoso** (RNF-001-03): habilitar Geoblender no lo importa.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from ..gis import polygons
from ..gis.coverage import signed_area
from ..gis.grid import Grid
from .dump_model import DumpClosing, DumpCode, DumpConfirmation, DumpFinding, DumpJob, DumpSpec, FindingCode
from .messages import DesignError
from .model import BenchProfile
from .morphology import dilate
from .params import BenchParam, DumpParam, bench_key, check_crown_level, check_entity_param, check_priorities, entity_key
from .road_model import Parts, Point, Window
from .zones import polygons_cells

__all__ = [
    "MARGIN_CELLS",
    "DumpCells",
    "allowed_cells",
    "cells_of",
    "check_set",
    "dump_cells",
    "dump_window",
    "magnitude_findings",
    "pending_confirmation",
    "profile_of",
    "validate",
]

MARGIN_CELLS = 3
"""Las celdas de más por lado de la ventana de un destino, sobre el perímetro y el derrame (plan 031 §5.4: «la caja del perímetro más el derrame más 3 celdas»)."""
OUTSIDE_LIMIT_M2 = 0.0
"""El tope del relleno fuera del perímetro más el derrame (m²): ninguno (RF-031-06: «SI el relleno se sembrara fuera de su perímetro»); es la red de seguridad, que por construcción no salta."""
_TOLERANCE = 1e-9
"""Lo que se resta al cociente del derrame entre el paso antes de redondear hacia arriba: ``0,3 / 0,1`` da ``2,9999999999999996``."""
_REQUIRED_PROFILE = (BenchParam.HEIGHT, BenchParam.FACE, BenchParam.BERM, BenchParam.ANCHOR)
"""Los cuatro valores del perfil que una persona declara siempre (h, α, B y ancla; el factor de malla es opcional, como en la 013)."""


# --- Las celdas (A1) ---------------------------------------------------------------------------------------------------------


def _readonly(array: np.ndarray) -> np.ndarray:
    view = array.view()
    view.flags.writeable = False
    return view


def _square(grid: Grid) -> float:
    """El paso de la rejilla; :class:`ValueError` si las celdas no son cuadradas (ADR-0014: las envolventes se calculan en celdas cuadradas)."""
    if not isinstance(grid, Grid):
        raise TypeError(f"la rejilla de un destino es un Grid, no {grid!r}")
    if grid.dx != grid.dy:
        raise ValueError(f"la rejilla de un destino es la del proyecto, de celdas cuadradas, no {grid.dx} × {grid.dy}")
    return float(grid.dx)


def _whole(value: object, grid: Grid, what: str, dtype: type) -> np.ndarray:
    """``value`` como un array de la rejilla entera (``dtype``); :class:`ValueError` si no es de su forma."""
    array = np.asarray(value, dtype=dtype)
    if array.shape != grid.shape:
        raise ValueError(f"{what} es de la forma de la rejilla {grid.shape}, no {array.shape}")
    return array


def _spill(spill_m: object) -> float:
    if isinstance(spill_m, bool) or not isinstance(spill_m, (int, float, np.integer, np.floating)) or not math.isfinite(float(spill_m)) or spill_m < 0:  # type: ignore[operator]
        raise ValueError(f"el derrame es un número finito ≥ 0, no {spill_m!r}")
    return float(spill_m)


def _points(perimeters: Parts) -> np.ndarray:
    """Todos los vértices del perímetro (``(n, 2)``, float64); :class:`ValueError` si no tiene ninguno."""
    found = [np.asarray(ring, dtype=np.float64)[:, :2] for part in perimeters for ring in part]
    if not found or not sum(len(item) for item in found):
        raise ValueError("el perímetro de un destino tiene al menos un polígono con vértices")
    return np.concatenate(found)


def dump_window(perimeters: Parts, grid: Grid, spill_m: float) -> Window:
    """La **ventana** del destino (A1): la caja de su perímetro (``perimeters``: las partes de los polígonos, absolutas) ampliada por el derrame ``spill_m`` y tres celdas por cada lado
    (:data:`MARGIN_CELLS`), recortada a la rejilla: ``(filas, columnas)`` de ``grid``. Un perímetro que no toca la rejilla no tiene ventana: :class:`ValueError` (lo rechaza antes :func:`validate`,
    ``des.dump_perimeter_outside``). Celdas no cuadradas, un derrame que no es un número finito ≥ 0 o un perímetro sin vértices, también."""
    step = _square(grid)
    spill = _spill(spill_m)
    points = _points(perimeters)
    pad = max(math.ceil(spill / step - _TOLERANCE), 0) + MARGIN_CELLS
    first_col = math.floor((points[:, 0].min() - grid.west) / grid.dx) - pad
    last_col = math.ceil((points[:, 0].max() - grid.west) / grid.dx) + pad
    first_row = math.floor((grid.north - points[:, 1].max()) / grid.dy) - pad
    last_row = math.ceil((grid.north - points[:, 1].min()) / grid.dy) + pad
    rows = slice(max(first_row, 0), min(last_row, grid.nrows))
    cols = slice(max(first_col, 0), min(last_col, grid.ncols))
    if rows.start >= rows.stop or cols.start >= cols.stop:
        raise ValueError("el perímetro del destino no toca la rejilla del proyecto: no tiene ventana")
    return slice(int(rows.start), int(rows.stop)), slice(int(cols.start), int(cols.stop))


def _window_grid(grid: Grid, window: Window) -> Grid:
    rows, cols = window
    return Grid(grid.west + cols.start * grid.dx, grid.north - rows.start * grid.dy, grid.dx, grid.dy, cols.stop - cols.start, rows.stop - rows.start)


@dataclass(frozen=True, slots=True, eq=False)
class DumpCells:
    """Las celdas de un destino (A1), todas en su ``window`` (filas y columnas de la rejilla del proyecto, de forma ``shape``; ``grid``, la rejilla de esa ventana): ``perimeter`` (las celdas con el **centro dentro** del
    perímetro, D-16), ``reach`` (el perímetro más el derrame, el disco exacto), ``fill`` (``M``: ``reach`` con relleno admitido y con dato: **donde se puede rellenar**), ``seeds`` (las **semillas del pie**:
    toda celda de la ventana con dato que no es de ``M``, incluidas las que la 012 prohíbe rellenar dentro del perímetro) y ``blocked`` (las celdas del derrame con dato que la 012 prohíbe rellenar:
    lo que le quitan al destino el intocable y la balsa, RF-031-07). Booleanas, de la forma de la ventana, de solo lectura y nuevas en cada cálculo."""

    window: Window
    grid: Grid
    shape: tuple[int, int]
    perimeter: np.ndarray
    reach: np.ndarray
    fill: np.ndarray
    seeds: np.ndarray
    blocked: np.ndarray

    @property
    def perimeter_area_m2(self) -> float:
        """El área del perímetro en celdas (m²)."""
        return float(np.count_nonzero(self.perimeter)) * self.grid.cell_area

    @property
    def fill_area_m2(self) -> float:
        """El área de ``M`` (m²): donde se puede rellenar."""
        return float(np.count_nonzero(self.fill)) * self.grid.cell_area

    @property
    def blocked_area_m2(self) -> float:
        """El área del derrame que la 012 prohíbe rellenar (m²)."""
        return float(np.count_nonzero(self.blocked)) * self.grid.cell_area

    def crop(self, array: np.ndarray) -> np.ndarray:
        """La parte de un array de la **rejilla entera** que cae en la ventana (una vista); :class:`ValueError` si no es de la forma de la rejilla del proyecto."""
        whole = np.asarray(array)
        if whole.shape != self.shape:
            raise ValueError(f"se recorta un array de la rejilla entera {self.shape}, no de la forma {whole.shape}")
        return whole[self.window]

    def seed_levels(self, support: np.ndarray) -> np.ndarray:
        """La cota de cada semilla del pie: el apoyo de la **rejilla entera** (``support``, m) recortado a la ventana donde hay una semilla y ``NaN`` donde no (float64, nuevo)."""
        levels = np.where(self.seeds, self.crop(np.asarray(support, dtype=np.float64)), np.nan)
        return np.asarray(levels, dtype=np.float64)

    def centre(self, mask: np.ndarray) -> Point | None:
        """El centro (absoluto, ``(x, y)``, float64) de las celdas de ``mask`` (booleana de la ventana), o ``None`` si no tiene ninguna."""
        found = np.asarray(mask, dtype=bool)
        if found.shape != self.perimeter.shape:
            raise ValueError(f"la máscara es de la forma de la ventana {self.perimeter.shape}, no {found.shape}")
        return _centre_of(self.grid, found)


def _centre_of(grid: Grid, mask: np.ndarray) -> Point | None:
    """El centro absoluto de las celdas de ``mask`` (de la rejilla ``grid``), o ``None`` si no tiene ninguna."""
    rows, cols = np.nonzero(mask)
    if rows.size == 0:
        return None
    return (float(grid.west + (cols.mean() + 0.5) * grid.dx), float(grid.north - (rows.mean() + 0.5) * grid.dy))


def _reach(perimeters: Parts, grid: Grid, spill_m: float) -> tuple[Window, np.ndarray, np.ndarray]:
    """La ventana, el perímetro y su derrame (arrays nuevos de la ventana), sin las máscaras de la 012."""
    window = dump_window(perimeters, grid, spill_m)
    perimeter = np.array(polygons_cells(perimeters, grid)[window], dtype=bool)
    reach = dilate(perimeter, spill_m, float(grid.dx)) if spill_m > 0.0 else perimeter.copy()
    return window, perimeter, reach


def dump_cells(perimeters: Parts, grid: Grid, *, spill_m: float, fill_allowed: np.ndarray, data: np.ndarray) -> DumpCells:
    """**A1** (RF-031-01 y 07): las celdas del destino de perímetro ``perimeters`` (las partes de sus polígonos, absolutas, float64) en la rejilla ``grid`` con el derrame ``spill_m`` (m ≥ 0): el perímetro
    por el centro de la celda, su derrame con el disco exacto, ``M = (perímetro ⊕ derrame) ∩ fill_allowed ∩ data`` y las semillas del pie, todo en la ventana (:func:`dump_window`). ``fill_allowed``
    (booleana de la **rejilla entera**) es lo que la 012 admite rellenar **ya sin** los intocables ni las zonas «sin relleno» (:func:`allowed_cells`) y ``data``, las celdas con dato en el apoyo.
    :class:`ValueError` si la rejilla no es de celdas cuadradas, una máscara no es de su forma, el derrame no es un número finito ≥ 0 o el perímetro no toca la rejilla. Ninguna entrada se modifica."""
    _square(grid)
    spill = _spill(spill_m)
    allowed = _whole(fill_allowed, grid, "el relleno admitido", np.bool_)
    with_data = _whole(data, grid, "las celdas con dato", np.bool_)
    window, perimeter, reach = _reach(perimeters, grid, spill)
    allowed_window, data_window = allowed[window], with_data[window]
    fill = reach & allowed_window & data_window
    seeds = ~fill & data_window
    blocked = reach & data_window & ~allowed_window
    return DumpCells(window, _window_grid(grid, window), grid.shape, _readonly(perimeter), _readonly(reach), _readonly(fill), _readonly(seeds), _readonly(blocked))


def allowed_cells(job: DumpJob, *, skip: Sequence[str] = ()) -> np.ndarray:
    """Las celdas de la **rejilla entera** donde un trabajo puede rellenar (RF-031-07): el relleno admitido de la 012 **sin** los intocables ni las zonas «sin relleno» (la balsa), salvo las zonas de
    ``skip`` (sus códigos: la capacidad que cada una quita se mide quitándola sola, A5). Un array nuevo; :class:`ValueError` si un código de ``skip`` no es de una zona del trabajo."""
    codes = {zone.code for zone in job.zones}
    for code in skip:
        if code not in codes:
            raise ValueError(f"el destino «{job.spec.code}» no tiene la zona «{code}» (tiene {', '.join(sorted(codes)) or 'ninguna'})")
    allowed = job.fill_allowed & ~job.untouchable
    for zone in job.zones:
        if zone.code not in skip:
            allowed &= ~zone.mask
    return np.asarray(allowed)


def cells_of(job: DumpJob, *, skip: Sequence[str] = ()) -> DumpCells:
    """Las celdas de un trabajo (:func:`dump_cells` con su perímetro, su derrame, :func:`allowed_cells` y las celdas con dato de su apoyo)."""
    return dump_cells(job.perimeters, job.grid, spill_m=job.spec.spill_m, fill_allowed=allowed_cells(job, skip=skip), data=np.isfinite(job.support))


# --- La validación (RF-031-02) --------------------------------------------------------------------------------------------------


def _text(spec: DumpSpec) -> str:
    return f"Destino «{spec.name}»"


def _reject(code: DumpCode, spec: DumpSpec, param: DumpParam | str, value: object, **values: object) -> DesignError:
    """El rechazo ``code`` del destino ``spec``: la capa, el destino, el campo (la clave del parámetro) y el valor."""
    return DesignError(code.value, obj=_text(spec), field=entity_key(spec.code, param), value=value, layer=spec.layer, dump=spec.name, **values)


def _place(point: Point) -> str:
    return f"{point[0]:.1f}, {point[1]:.1f}"


def _area_of(rings: Sequence[np.ndarray]) -> float:
    """El área (m²) de un polígono con sus huecos: la del exterior menos la de los huecos, por la fórmula del lazo."""
    areas = [abs(signed_area(np.asarray(ring, dtype=np.float64)[:, :2] - np.asarray(ring, dtype=np.float64)[:, :2].min(axis=0))) for ring in rings]
    return max(areas[0] - sum(areas[1:]), 0.0) if areas else 0.0


def _cut_place(rings: Sequence[np.ndarray]) -> tuple[int, Point]:
    """Cuántas veces se cruzan las aristas de un polígono y dónde la primera (absolutas); si lo que lo invalida es un contacto sin cruce (dos lados que se tocan o vuelven sobre sí), uno y su primer vértice."""
    origin = np.min([np.asarray(ring, dtype=np.float64)[:, :2].min(axis=0) for ring in rings], axis=0)
    starts, ends = [], []
    for ring in rings:
        points = np.asarray(ring, dtype=np.float64)[:, :2] - origin
        if len(points) > 1 and np.array_equal(points[0], points[-1]):
            points = points[:-1]
        starts.append(points)
        ends.append(np.roll(points, -1, axis=0))
    first, second = np.concatenate(starts), np.concatenate(ends)
    i, j, _t, _u, cut = polygons.crossings(first, second, first, second)
    keep = i < j
    if bool(keep.any()):
        found = cut[keep][0] + origin
        return int(keep.sum()), (float(found[0]), float(found[1]))
    vertex = starts[0][0] + origin
    return 1, (float(vertex[0]), float(vertex[1]))


_PROBLEM_CODES = {"self_intersecting": DumpCode.PERIMETER_CUT, "hole_outside": DumpCode.PERIMETER_CUT, "no_area": DumpCode.PERIMETER_EMPTY}


def _check_perimeter(spec: DumpSpec, perimeters: Parts, grid: Grid) -> None:
    """RF-031-02: el perímetro es válido (simple y con área), cae dentro de la rejilla y tiene al menos una celda con el centro dentro."""
    shapes = [tuple(np.asarray(ring, dtype=np.float64)[:, :2] for ring in part) for part in perimeters]
    for problem in polygons.problems(shapes):
        if problem.problem == "overlap":
            continue  # dos partes de un mismo destino que se solapan son su unión: no estorba
        code = _PROBLEM_CODES[problem.problem]
        rings = shapes[problem.index]
        if code is DumpCode.PERIMETER_CUT:
            count, place = _cut_place(rings)
            raise _reject(code, spec, DumpParam.LAYER, count, place=_place(place))
        raise _reject(code, spec, DumpParam.LAYER, round(_area_of(rings), 3), cell=float(grid.dx))
    south, east = grid.north - grid.nrows * grid.dy, grid.west + grid.ncols * grid.dx
    frame = (np.array([[grid.west, south], [east, south], [east, grid.north], [grid.west, grid.north]], dtype=np.float64),)
    outside = polygons.overlay(shapes, [frame], "difference", origin=(grid.west, south)).area_m2
    if outside > polygons.AREA_TOLERANCE_M2:
        raise _reject(DumpCode.PERIMETER_OUTSIDE, spec, DumpParam.LAYER, round(outside, 3))


def _check_values(spec: DumpSpec) -> None:
    """RF-031-02: la prioridad (entero ≥ 1), el derrame (≥ 0) y los topes y la distancia a la cresta (> 0) están en sus rangos (:func:`~design.params.check_entity_param`: la capa, el destino, el campo y
    el valor), y un cierre a un volumen tiene su volumen objetivo (> 0, ``des.dump_closing_target``)."""
    for param, value in ((DumpParam.PRIORITY, spec.priority), (DumpParam.SPILL, spec.spill_m), (DumpParam.MAX_AREA, spec.max_area_m2), (DumpParam.MAX_VOLUME, spec.max_volume_m3),
                         (DumpParam.MIN_CREST, spec.min_crest_distance_m)):
        check_entity_param(spec.name, spec.code, param.value, value, layer=spec.layer)
    if spec.closing is DumpClosing.VOLUME:
        target = spec.target_volume_m3
        if target is None or not target > 0.0:
            raise _reject(DumpCode.CLOSING_TARGET, spec, DumpParam.TARGET_VOLUME, target)
    elif spec.target_volume_m3 is not None:
        check_entity_param(spec.name, spec.code, DumpParam.TARGET_VOLUME.value, spec.target_volume_m3, layer=spec.layer)


def _check_crown(spec: DumpSpec, perimeter: np.ndarray, support: np.ndarray) -> None:
    """RF-031-02 y H-9: un relleno de hueco lleva su cota máxima; esta (si la hay) está dentro de las cotas del terreno ± 1.000 m y no queda por debajo del apoyo en todo el perímetro."""
    crown = spec.max_crown_m
    if crown is None:
        if spec.is_hole:
            raise _reject(DumpCode.CROWN_MISSING, spec, DumpParam.MAX_CROWN, None)
        return
    finite = np.isfinite(support)
    if not finite.any():
        return
    check_crown_level(spec.layer, spec.name, spec.code, crown, low=float(support[finite].min()), high=float(support[finite].max()))
    levels = support[perimeter & finite]
    if levels.size and crown < float(levels.min()):
        raise _reject(DumpCode.CROWN_BELOW_SUPPORT, spec, DumpParam.MAX_CROWN, crown, low=round(float(levels.min()), 3), high=round(float(levels.max()), 3))


def validate(spec: DumpSpec, perimeters: Parts, grid: Grid, support: np.ndarray) -> None:
    """**RF-031-02**: rechaza el destino ``spec`` (de perímetro ``perimeters``, apoyo ``support`` de la rejilla entera, m) si no es válido, **siempre con la capa, el destino, el campo y el valor** y sin
    elegir ningún valor por la persona (como RF-015-08): una prioridad que no es un entero ≥ 1, un derrame o un tope fuera de su rango, un cierre a un volumen sin volumen objetivo
    (``des.dump_closing_target``), un perímetro que se corta (``des.dump_perimeter_cut``), sin área o sin celdas con el centro dentro (``des.dump_perimeter_empty``) o fuera de la rejilla
    (``des.dump_perimeter_outside``), una cota máxima fuera del terreno ± 1.000 m (``des.dump_crown_range``), por debajo del apoyo en todo el perímetro (``des.dump_crown_below_support``) o que falta en un
    relleno de hueco (``des.dump_crown_missing``, H-9). El primero que se encuentra; no devuelve nada (el solape de dos destinos y la prioridad repetida son de :func:`check_set`; el perfil
    incompleto, de :func:`profile_of`). :class:`ValueError` si la rejilla no es de celdas cuadradas o el apoyo no es de su forma. No modifica nada."""
    _square(grid)
    levels = _whole(support, grid, "el apoyo", np.float64)
    _check_values(spec)
    _check_perimeter(spec, perimeters, grid)
    perimeter = np.asarray(polygons_cells(perimeters, grid), dtype=bool)
    if not perimeter.any():
        shapes = [tuple(np.asarray(ring, dtype=np.float64)[:, :2] for ring in part) for part in perimeters]
        raise _reject(DumpCode.PERIMETER_EMPTY, spec, DumpParam.LAYER, round(math.fsum(_area_of(rings) for rings in shapes), 3), cell=float(grid.dx))
    _check_crown(spec, perimeter, levels)


def profile_of(spec: DumpSpec, code: str, name: str, values: Mapping[str, object]) -> BenchProfile:
    """**RF-031-02**: el perfil de banco de la 013 de código ``code`` y nombre ``name`` que lleva el destino ``spec``, de sus ``values`` (por el último segmento de su clave: ``height_m``, ``face_deg``,
    ``berm_m``, ``anchor_m`` y, opcional, ``mesh_factor``). Si falta h, α, B o el ancla: ``des.dump_profile_incomplete`` con la capa, el destino, el perfil, el campo (la clave del valor del perfil) y el
    valor (``None``), sin elegir ninguno por la persona. Un valor fuera de su rango lo rechaza la 013 (``des.profile_value_range``)."""
    for param in _REQUIRED_PROFILE:
        if values.get(param.value) is None:
            raise DesignError(DumpCode.PROFILE_INCOMPLETE.value, obj=_text(spec), field=bench_key(code, param), value=None, layer=spec.layer, dump=spec.name, profile=name)
    mesh = values.get(BenchParam.MESH_FACTOR.value)
    extra = {} if mesh is None else {"mesh_factor": mesh}
    return BenchProfile(code, name, values[BenchParam.HEIGHT.value], values[BenchParam.FACE.value], values[BenchParam.BERM.value], values[BenchParam.ANCHOR.value], **extra)  # type: ignore[arg-type]


def _entry_overlaps(entries: Sequence[tuple[DumpSpec, Parts]]) -> None:
    """Dos destinos cuyos perímetros se solapan se rechazan con los dos destinos, el campo y el área común (la suma de la de cada par de polígonos) y **las capas de los dos** (T51; H3R-6): de la misma capa,
    ``des.dump_overlap``, que la nombra una sola vez; de dos, ``des.dump_overlap_layers``, que dice la de cada uno (en el diálogo, la del que ya existía y la elegida para el nuevo)."""
    flat = [(owner, tuple(np.asarray(ring, dtype=np.float64)[:, :2] for ring in part)) for owner, (_spec, parts) in enumerate(entries) for part in parts]
    shared: dict[tuple[int, int], float] = {}
    for found in polygons.overlaps([rings for _owner, rings in flat]):
        first, second = flat[found.first][0], flat[found.second][0]
        if first != second:
            key = (min(first, second), max(first, second))
            shared[key] = shared.get(key, 0.0) + found.area_m2
    if shared:
        first, second = min(shared)
        a, b = entries[first][0], entries[second][0]
        area = round(shared[(first, second)], 3)
        if a.layer == b.layer:
            raise _reject(DumpCode.OVERLAP, a, DumpParam.LAYER, area, other=b.name)
        raise _reject(DumpCode.OVERLAP_LAYERS, a, DumpParam.LAYER, area, other=b.name, other_layer=b.layer)


def check_set(entries: Sequence[tuple[DumpSpec, Parts]], grid: Grid) -> tuple[DumpFinding, ...]:
    """**RF-031-02** de los destinos de una versión (``entries``: cada :class:`~design.dump_model.DumpSpec` con su perímetro, ya pasado por :func:`validate`, en el orden de la cadena): **dos perímetros que se
    solapan** se rechazan (``des.dump_overlap`` o, de dos capas, ``des.dump_overlap_layers``), una **prioridad repetida** o menor que 1 también (``des.dump_priority_repeated`` y ``des.entity_param_range``; 1 se rellena primero y no hay regla de
    empate, H-8), y el **solape de los derrames** de dos destinos (que no incumple nada, H-13) da un aviso por par (``des.dump_spill_overlap``: los dos destinos, el área y el lugar), en el orden de los
    destinos. :class:`ValueError` si la rejilla no es de celdas cuadradas. No modifica nada."""
    _square(grid)
    for index, (spec, _parts) in enumerate(entries):
        check_priorities(spec.layer, [(item.code, item.name, item.priority) for item, _p in entries[:index + 1]])
    _entry_overlaps(entries)
    reaches = [_reach(parts, grid, spec.spill_m) for spec, parts in entries]
    found: list[DumpFinding] = []
    for i in range(len(entries)):
        for j in range(i + 1, len(entries)):
            (rows_a, cols_a), _pa, reach_a = reaches[i][0], reaches[i][1], reaches[i][2]
            (rows_b, cols_b), reach_b = reaches[j][0], reaches[j][2]
            rows = slice(max(rows_a.start, rows_b.start), min(rows_a.stop, rows_b.stop))
            cols = slice(max(cols_a.start, cols_b.start), min(cols_a.stop, cols_b.stop))
            if rows.start >= rows.stop or cols.start >= cols.stop:
                continue
            common = (reach_a[rows.start - rows_a.start:rows.stop - rows_a.start, cols.start - cols_a.start:cols.stop - cols_a.start]
                      & reach_b[rows.start - rows_b.start:rows.stop - rows_b.start, cols.start - cols_b.start:cols.stop - cols_b.start])
            count = int(np.count_nonzero(common))
            if count == 0:
                continue
            area = count * grid.cell_area
            place = _centre_of(_window_grid(grid, (rows, cols)), common)
            assert place is not None
            first, second = entries[i][0], entries[j][0]
            found.append(DumpFinding(FindingCode.SPILL_OVERLAP.value, first.code, place=place, area_m2=area,
                                     values={"dump": first.name, "other": second.name, "area": round(area, 3), "place": _place(place)}))
    return tuple(found)


# --- Los topes (RF-031-06) -----------------------------------------------------------------------------------------------------


def magnitude_findings(spec: DumpSpec, cells: DumpCells, *, area_m2: float | None, volume_m3: float | None, filled: np.ndarray | None = None) -> tuple[DumpFinding, ...]:
    """**RF-031-06** (D-7): los avisos de los topes del destino ``spec`` con sus ``cells``: el **área** que mueve (``area_m2``), el **volumen** (``volume_m3``) y el **relleno fuera del perímetro más el
    derrame** (``filled``: la huella con relleno, booleana de la ventana). Una cifra que pasa de su tope (``max_area_m2``, ``max_volume_m3``; el del relleno de fuera es 0 m²) es un aviso con el destino, la
    cifra, el tope y el lugar (``des.dump_cap_area``, ``des.dump_cap_volume`` y ``des.dump_outside_fill``) **con el que no se crea el destino sin confirmación** (:func:`pending_confirmation`); una cifra
    que se da y cuyo tope no está declarado no se comprueba y **se dice** (``des.dump_cap_unset``). Una cifra que no se da (``None``) no se mira. En el orden: área, volumen y relleno de fuera. No
    modifica nada."""
    found: list[DumpFinding] = []
    place = cells.centre(cells.fill)
    for param, figure, limit, code in ((DumpParam.MAX_AREA, area_m2, spec.max_area_m2, FindingCode.CAP_AREA), (DumpParam.MAX_VOLUME, volume_m3, spec.max_volume_m3, FindingCode.CAP_VOLUME)):
        if figure is None:
            continue
        if limit is None:
            found.append(DumpFinding(FindingCode.CAP_UNSET.value, spec.code, values={"dump": spec.name, "field": entity_key(spec.code, param)}))
        elif figure > limit:
            extra = {"area_m2": figure} if code is FindingCode.CAP_AREA else {"volume_m3": figure}
            found.append(DumpFinding(code.value, spec.code, place=place, value=figure, limit=limit, values={"dump": spec.name, "value": round(figure, 3), "limit": limit, "place": _place(place) if place else "?"},
                                     **extra))
    if filled is not None:
        outside = np.asarray(filled, dtype=bool) & ~cells.reach
        count = int(np.count_nonzero(outside))
        area = count * cells.grid.cell_area
        if area > OUTSIDE_LIMIT_M2:
            where = cells.centre(outside)
            assert where is not None
            found.append(DumpFinding(FindingCode.OUTSIDE_FILL.value, spec.code, place=where, area_m2=area, value=area, limit=OUTSIDE_LIMIT_M2,
                                     values={"dump": spec.name, "value": round(area, 3), "limit": OUTSIDE_LIMIT_M2, "place": _place(where)}))
    return tuple(found)


def pending_confirmation(findings: Sequence[DumpFinding], confirmations: Sequence[DumpConfirmation]) -> tuple[DumpFinding, ...]:
    """**RF-031-06**: los hallazgos con los que **no se crea el destino sin confirmación** (:attr:`~design.dump_model.DumpFinding.needs_confirmation`) que ninguna de las ``confirmations`` cubre: la de su
    destino y su tope, con una cifra confirmada que no es menor que la del hallazgo (:meth:`~design.dump_model.DumpConfirmation.covers`: una cifra mayor, aunque ya se confirmara otra, vuelve a pedirla).
    Los avisos que no piden confirmación no se quedan pendientes. En su orden."""
    pending: list[DumpFinding] = []
    for finding in findings:
        if not finding.needs_confirmation:
            continue
        for item in confirmations:
            if item.dump == finding.dump and item.finding == finding.code and finding.value is not None and item.covers(finding.value):
                break
        else:
            pending.append(finding)
    return tuple(pending)
