# SPDX-License-Identifier: GPL-3.0-or-later
"""La guía de una rampa por guía (spec 032, T03; HU-032-1; RF-032-03; plan 032 §5.3.1 y §5.4, A1; §7 y §8 de la spec).

La guía es una línea en planta de una capa de líneas del proyecto (D-9: la dibujada en la vista también es una capa), elegida por su ``fid``
o por su nombre (el campo ``nombre`` o ``name``, como en la 015 y la 017); de ella solo cuentan X e Y y **no se modifica** (es una entrada).
:func:`read_guide` la lee y la comprueba, en este orden, con un ``DesignError`` ``des.pit_guide_*`` que nombra la rampa, el campo (la clave de
la guía, ``des.pitramp.{q}.guide``, o la de las cotas, ``des.pitramp.{q}.levels``), el valor y el lugar (UI-09), y sin registrar nada:

1. la capa en otro CRS que el del proyecto (``des.pit_guide_crs``; no se reproyecta, RF-011-03; una capa sin SRS declarado no se compara);
2. una capa que no es de líneas (``des.pit_guide_not_lines``);
3. la línea que no está en la capa o el nombre que llevan varias (``des.pit_guide_feature_unknown`` y ``_ambiguous``, con sus ``fid``);
4. una línea de varias partes (``des.pit_guide_multipart``; la multilínea de una sola parte se admite);
5. quitados los vértices a ≤ :data:`REPEAT_M` (1 mm) del anterior, menos de dos (``des.pit_guide_too_short``);
6. la línea que se corta, se toca o se solapa a sí misma (``des.pit_guide_self_intersects``, con el lugar del primer cruce: la misma
   comprobación que el eje de una pista de la 017);
7. la línea que sale de la huella de la corta sin rampa (``des.pit_guide_outside``, con el punto por donde sale y su tramo), con una celda de
   margen (:data:`FOOTPRINT_PAD_CELLS`): la huella es de la rejilla y la guía que llega a la cresta más alta pisa celdas del borde que la regla
   del centro deja fuera; lo exacto, la banda contra el límite, es de RF-032-17 (A9). **En «ampliar»** (spec 032, T37; DIFF-032f, spec 0.8) la
   guía puede salir de la corta sin rampa: quien llama da entonces el **corte admitido** (``region``, :data:`REGIONS`: ``cut``, el límite sin
   los intocables de la corta de la 018; ``front``, el dominio del frente de un avance dentro de la huella de la corta final de su fase) y el
   mensaje dice de cuál sale;
8. las cotas: la tope no por encima de la de arranque, o del fondo si arranca de él (``des.pit_guide_levels_order``), o por encima de la cresta
   más alta (``des.pit_guide_top_above_crest``, con una tolerancia de :data:`LEVEL_TOL_M`).

Lo que no necesita la geometría (la forma de los valores, la tope frente a una cota de arranque dada) ya lo comprobó
:func:`design.pit_ramp_def.check_ramp` (T02). Python puro (nivel 8): numpy y lo de ``design``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..gis.grid import Grid
from ..gis.vector import FeatureLayer
from . import entity_store
from .messages import DesignError
from .params import PitRampParam, pitramp_key
from .pit_ramp_def import GuideLevels
from .road_store import _first_crossing

__all__ = [
    "FOOTPRINT_PAD_CELLS",
    "LEVEL_TOL_M",
    "REGIONS",
    "REPEAT_M",
    "Guide",
    "guide_line",
    "read_guide",
]

REPEAT_M = 1e-3
"""La distancia (m) a la que un vértice de la guía se toma por el anterior y se quita (plan 032, A1)."""
FOOTPRINT_PAD_CELLS = 1
"""Las celdas de margen de la huella de la corta al mirar si la guía sale de ella (la regla del centro, D-16 de la 013, deja dentro o fuera las
del borde)."""
LEVEL_TOL_M = 1e-3
"""La tolerancia (m) de la cota tope frente a la cresta más alta: la tope en la cresta vale."""
REGIONS: dict[str, tuple[str, str]] = {
    "pit": ("de la corta", "the pit"),
    "cut": ("del corte admitido de la corta (el límite legal y el perímetro de actuación, sin los intocables)",
            "the admitted cut of the pit (the legal limit and the perimeter of action, without the untouchable areas)"),
    "front": ("del corte admitido del avance (el dominio de su frente dentro de la corta final de su fase)",
              "the admitted cut of the advance (the domain of its front inside the final pit of its phase)"),
}
"""De qué sale la guía en el rechazo ``des.pit_guide_outside`` (su ``{region}``, en español con la preposición y en inglés): de la huella de la corta sin rampa
(``pit``; en «dentro», y en «ampliar» quien no da otro) o, en «ampliar», del corte admitido de la corta (``cut``) o del avance (``front``)."""
_NO_SRS = (None, 0, -1)
"""Un SRS sin declarar (GeoPackage: 0 o −1 son «sin definir»): no se compara."""


@dataclass(frozen=True, slots=True, eq=False)
class Guide:
    """La guía de la rampa ``ramp`` (su nombre) leída y comprobada (RF-032-03): la línea ``fid`` de su capa, sus ``points`` en planta
    ``(k, 2)``, k ≥ 2, en absolutas float64 de solo lectura y sin vértices repetidos, el número en la capa (desde 1) de cada uno (``numbers``:
    el de las revueltas, H-5, aunque se haya quitado uno repetido delante), la cota de arranque ``start_m`` (la del fondo, si arranca de él) y la
    tope ``top_m`` (m); ``code``, el código de la rampa (el de sus claves ``des.pitramp.{q}.*``, para nombrar el campo en los rechazos de lo que
    viene después: el asiento, T04)."""

    ramp: str
    fid: int
    points: np.ndarray
    numbers: tuple[int, ...]
    start_m: float
    top_m: float
    code: str

    @property
    def length_m(self) -> float:
        """La longitud en planta de la guía (m)."""
        return float(np.hypot(*np.diff(self.points, axis=0).T).sum())


class _Rejector:
    """Los rechazos de una guía con la rampa, el campo y la capa."""

    def __init__(self, ramp: str, code: str, layer_name: str, feature: str) -> None:
        self.ramp, self.layer, self.feature = ramp, layer_name, feature
        self.guide_field = pitramp_key(code, PitRampParam.GUIDE)
        self.levels_field = pitramp_key(code, PitRampParam.LEVELS)

    def guide(self, code: str, **values: object) -> DesignError:
        found = {"value": self.feature, **values}
        return DesignError(code, obj=f"Rampa «{self.ramp}»", field=self.guide_field, profile=self.ramp, layer=self.layer, **found)

    def levels(self, code: str, value: float, **values: object) -> DesignError:
        return DesignError(code, obj=f"Rampa «{self.ramp}»", field=self.levels_field, value=value, profile=self.ramp, **values)


def _place(point: Sequence[float] | np.ndarray) -> dict[str, float]:
    return {"x": round(float(point[0]), 2), "y": round(float(point[1]), 2)}


def _epsg(srs: int) -> str:
    return f"EPSG:{int(srs)}"


def read_guide(layer: FeatureLayer, feature: str, grid: Grid, pit_footprint: np.ndarray, *, ramp: str, code: str, layer_name: str,
               levels: GuideLevels, floor_m: float, crest_m: float, layer_srs: int | None = None,
               project_epsg: int | None = None, region: str = "pit") -> Guide:
    """La guía de la rampa ``ramp`` (de código ``code``): la línea ``feature`` (su ``fid`` o su nombre) de la capa ``layer`` (de nombre
    ``layer_name`` y SRS ``layer_srs``), comprobada contra la huella de la corta sin rampa ``pit_footprint`` (máscara booleana de ``grid``; en
    «ampliar», el corte admitido, DIFF-032f, y ``region`` dice cuál: :data:`REGIONS`), el CRS del proyecto ``project_epsg``, las cotas
    ``levels``, el fondo ``floor_m`` y la cresta más alta ``crest_m`` (m) de la corta sin rampa (A1, RF-032-03; los rechazos, en el orden del
    módulo). Nada se modifica. :class:`ValueError` si la huella no es de la forma de la rejilla, una cota no es finita o ``region`` no es de
    :data:`REGIONS` (un error del programa)."""
    if region not in REGIONS:
        raise ValueError(f"la guía sale de uno de {', '.join(REGIONS)}, no de {region!r}")
    footprint = np.asarray(pit_footprint)
    if footprint.shape != (grid.nrows, grid.ncols) or footprint.dtype != np.bool_:
        raise ValueError(f"la huella de la corta es una máscara booleana {(grid.nrows, grid.ncols)}, no {footprint.dtype} {footprint.shape}")
    for what, number in (("el fondo", floor_m), ("la cresta más alta", crest_m), ("la cota tope", levels.top)):
        if not math.isfinite(float(number)):
            raise ValueError(f"{what} de la corta no es finita: {number!r}")
    wanted = str(feature).strip()
    reject = _Rejector(ramp, code, layer_name, wanted)
    if layer_srs not in _NO_SRS and project_epsg is not None and int(layer_srs) != int(project_epsg):  # type: ignore[arg-type]
        raise DesignError("des.pit_guide_crs", obj=f"Rampa «{ramp}»", field=reject.guide_field, value=_epsg(layer_srs),  # type: ignore[arg-type]
                          profile=ramp, layer=layer_name, project=_epsg(project_epsg))
    index, points, numbers = _line(layer, wanted, reject)
    exit_at = _first_outside(points, grid, _padded(footprint))
    if exit_at is not None:
        segment, point = exit_at
        spanish, english = REGIONS[region]
        raise reject.guide("des.pit_guide_outside", first=numbers[segment], second=numbers[segment + 1], region=spanish, region_en=english,
                           **_place(point))
    start = float(floor_m) if levels.start is None else float(levels.start)
    top = float(levels.top)
    if top <= start:
        raise reject.levels("des.pit_guide_levels_order", top, start=start)
    if top > float(crest_m) + LEVEL_TOL_M:
        raise reject.levels("des.pit_guide_top_above_crest", top, crest=float(crest_m))
    points.flags.writeable = False
    return Guide(ramp, int(layer.fids[index]), points, numbers, start, top, code)


def guide_line(layer: FeatureLayer, feature: str, *, ramp: str, code: str, layer_name: str) -> tuple[np.ndarray, tuple[int, ...]]:
    """La línea de la guía de la rampa ``ramp`` (de código ``code``) **sin la corta** (spec 032, T15: la vista previa antes de calcular,
    RF-032-23): la línea ``feature`` de la capa ``layer`` (de nombre ``layer_name``) con los rechazos 2 a 6 del módulo, en su orden y los mismos
    que los de :func:`read_guide`; da sus puntos en planta ``(k, 2)`` (absolutos float64 de solo lectura, sin vértices repetidos) y el número
    en la capa de cada uno. Lo que pide la corta (la huella y las cotas) es de :func:`read_guide`. Nada se modifica."""
    wanted = str(feature).strip()
    _index, points, numbers = _line(layer, wanted, _Rejector(ramp, code, layer_name, wanted))
    points.flags.writeable = False
    return points, numbers


def _line(layer: FeatureLayer, wanted: str, reject: _Rejector) -> tuple[int, np.ndarray, tuple[int, ...]]:
    """Los rechazos 2 a 6 del módulo: el índice de la línea en la capa, sus puntos sin repetidos y el número en la capa de cada uno."""
    if layer.kind != "line":
        raise reject.guide("des.pit_guide_not_lines")
    index = _feature_index(layer, wanted, reject)
    parts = layer.parts[index]
    if len(parts) != 1:
        first = np.asarray(parts[0][0], dtype=np.float64).reshape(-1, 2)
        raise reject.guide("des.pit_guide_multipart", parts=len(parts), **_place(first[0]))
    line = np.asarray(parts[0][0], dtype=np.float64).reshape(-1, 2)
    keep = _distinct(line)
    if keep.size < 2:
        where = _place(line[0]) if len(line) else {"x": None, "y": None}
        raise reject.guide("des.pit_guide_too_short", vertices=int(keep.size), tolerance=REPEAT_M, **where)
    points = np.array(line[keep], dtype=np.float64)
    crossing = _first_crossing(points)
    if crossing is not None:
        raise reject.guide("des.pit_guide_self_intersects", **_place(crossing))
    return index, points, tuple(int(i) + 1 for i in keep)


def _feature_index(layer: FeatureLayer, wanted: str, reject: _Rejector) -> int:
    """El índice de la línea que se elige por su ``fid`` (un número que está en la capa) o por su nombre."""
    if wanted.isascii() and wanted.isdigit() and int(wanted) in layer.fids:
        return layer.fids.index(int(wanted))
    found = [index for index, name in enumerate(entity_store._names(layer)) if name == wanted]  # noqa: SLF001  (los nombres de la 015)
    if len(found) == 1:
        return found[0]
    if found:
        raise reject.guide("des.pit_guide_feature_ambiguous", fids=", ".join(str(layer.fids[index]) for index in found))
    raise reject.guide("des.pit_guide_feature_unknown")


def _distinct(line: np.ndarray) -> np.ndarray:
    """Los índices de los vértices que quedan al quitar cada uno a ≤ :data:`REPEAT_M` del último que queda."""
    keep: list[int] = []
    for index in range(len(line)):
        if not keep or math.hypot(*(line[index] - line[keep[-1]])) > REPEAT_M:
            keep.append(index)
    return np.array(keep, dtype=np.int64)


def _padded(footprint: np.ndarray) -> np.ndarray:
    """La huella con :data:`FOOTPRINT_PAD_CELLS` celdas de margen (las ocho vecinas de cada una, por vuelta)."""
    found = footprint.copy()
    for _ in range(FOOTPRINT_PAD_CELLS):
        grown = found.copy()
        grown[1:, :] |= found[:-1, :]
        grown[:-1, :] |= found[1:, :]
        grown[:, 1:] |= found[:, :-1]
        grown[:, :-1] |= found[:, 1:]
        grown[1:, 1:] |= found[:-1, :-1]
        grown[:-1, :-1] |= found[1:, 1:]
        grown[1:, :-1] |= found[:-1, 1:]
        grown[:-1, 1:] |= found[1:, :-1]
        found = grown
    return found


def _first_outside(points: np.ndarray, grid: Grid, footprint: np.ndarray) -> tuple[int, np.ndarray] | None:
    """El primer tramo de ``points`` que pisa una celda fuera de ``footprint`` (o de la rejilla) y el punto por donde entra en ella, o ``None``.
    Cada tramo se parte por las líneas de la rejilla que cruza; el centro de cada trozo dice su celda (la regla de la 017 para un punto en el
    borde de dos: la del este y la del sur)."""
    for segment in range(len(points) - 1):
        a, b = points[segment], points[segment + 1]
        d = b - a
        cuts = [np.array([0.0, 1.0])]
        for axis, origin, step, sign in ((0, grid.west, grid.dx, 1.0), (1, grid.north, grid.dy, -1.0)):
            if d[axis] == 0.0:
                continue
            low, high = sorted(((a[axis] - origin) * sign / step, (b[axis] - origin) * sign / step))
            lines = np.arange(math.ceil(low), math.floor(high) + 1, dtype=np.float64)
            cuts.append((origin + sign * lines * step - a[axis]) / d[axis])
        t = np.unique(np.clip(np.concatenate(cuts), 0.0, 1.0))
        middle = a + ((t[:-1] + t[1:]) / 2.0)[:, None] * d if t.size > 1 else a[None, :]
        column = np.floor((middle[:, 0] - grid.west) / grid.dx).astype(np.int64)
        row = np.floor((grid.north - middle[:, 1]) / grid.dy).astype(np.int64)
        inside = (row >= 0) & (row < grid.nrows) & (column >= 0) & (column < grid.ncols)
        inside[inside] = footprint[row[inside], column[inside]]
        if not bool(inside.all()):
            first = int(np.flatnonzero(~inside)[0])
            return segment, a + t[first] * d
    return None
