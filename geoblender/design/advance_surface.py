# SPDX-License-Identifier: GPL-3.0-or-later
"""La superficie del frente de un avance (spec 022, T12; RF-022-11; plan 022 A8, H-1, §2.1; ADR-0034; S-1).

Es una de las tres piezas de ``design`` que ``reserves`` puede llamar (``advance_surface``, ``advance_distance`` y
``advance_check``): **solo habla de arrays y de números** (la altura, la tangente de la cara, la berma y el ancla
llegan como números, no como un ``BenchProfile``), para que ``reserves`` no importe nada más de ``design``.

- **La coordenada del frente** (:func:`coordinate_azimuth`). La dirección de avance es el **azimut** ``θ`` desde el
  norte en sentido horario, hacia donde avanza la excavación: ``û = (sin θ, cos θ)``. ``s = (x − x₀)·sin θ +
  (y − y₀)·cos θ`` en metros, **0 en la línea de arranque** y positiva hacia el azimut. Las coordenadas son absolutas
  y la resta se hace en float64 antes de proyectar. La referencia ``(x₀, y₀)`` es **el primer vértice** de la línea de
  arranque (o el punto, si es uno): con una línea perpendicular al azimut cualquier vértice da lo mismo; con una
  oblicua, ``s = 0`` es la perpendicular al azimut por ese vértice.
- **La escalera rígida** (:func:`stair`; H-1). Con ``u = d − s`` (``d`` es la posición del frente), la escalera es
  ``bench_cut`` del plano de talud general ``S(u) = z_ref − máx(u + B, 0)·h/a``, con ``a = h/tan α + B``: la **cresta del
  banco más alto está en ``u = 0``**, a la cota de referencia ``z_ref``; la cara baja ``h`` en ``h/tan α`` metros, la
  berma de ``B`` metros queda a esa cota y así sucesivamente (las bermas, en las cotas de ancla ``z₀ + n·h``, las mismas
  que las de la corta); delante de la cresta (``u ≤ 0``) es ``z_ref``. Su pendiente es ≤ tan α en todo punto y no
  sube nunca al crecer ``u``, de modo que, al crecer ``d``, ninguna celda sube y ``V(d)`` no decrece. Sin el ``+ B``
  del plano de talud general habría una berma de ``B`` metros por delante de la cresta (hallazgo de la T01).
- **La cota de referencia** (:func:`reference_level`): el ancla ``z₀ + n·h`` inmediatamente por encima (o igual) del
  máximo de la partida en el dominio. Es CALCULADA; se puede fijar otra, pero **ha de ser una cota de ancla**
  (:func:`stair` rechaza otra: las bermas ya no caerían en las cotas de la corta).
- **Dónde sale la escalera del terreno** (:func:`stair_daylight`; T58): el borde en planta de un área avanzada (la línea donde empieza la excavación) queda por detrás de la cresta, a la distancia a la que
  la cara baja desde ``z_ref`` hasta la cota del terreno. Quien fija un contorno a mano mide la escalera desde ese borde sumando esta distancia.
- **La excavación** (:func:`excavation`): ``E = máx(final, mín(partida, escalera))``. Delante de la cresta
  (``escalera ≥ partida``) es la partida; detrás, las caras y bermas del perfil hasta la final. **El criterio de
  ``NaN``**: ``NaN`` en cualquiera de las tres entradas es ``NaN`` en la salida (sin dato; el kernel de la 011 cuenta
  esas celdas en ``nodata_area_m2`` y no en el desmonte): un dato que falta nunca se vuelve un número, ni la partida
  si falta la final ni la final si falta la partida. Donde la final está por encima de la partida (una entrada
  incoherente) la fórmula da la final; quien llama lo avisa, esta función no lo corrige.

- **La composición del MDT** (:func:`compose_mdt`, :func:`compose_mdt_steps`; T16; RF-022-15; A10). El MDT de un avance es, **en este orden y con cada paso anotado**
  (:class:`MdtNote`: área en m² y volumen en m³ que cambia, con signo): la **partida**; la **excavación** (``excavation``: la superficie hasta el avance, que sustituye a la
  partida donde tiene dato); el **relleno del hueco** (``fill``) y la **escombrera** (``dump``) declarados para el periodo y, preparada para la restauración progresiva
  (T17), la **restauración** (``restoration``): cada superficie declarada es la **forma completa** al final del periodo (no un espesor) y se pone con ``M = máx(M, S)`` donde
  tiene dato. Cada superficie es una :class:`Layer` (los valores en una ventana de la rejilla; ``NaN`` = sin dato, que **no cambia nada**); varias del mismo paso son un solo
  paso (el área, la unión de las celdas que cambian; el volumen, la suma). El orden de los pasos **no depende del de las capas**. Donde la partida no tiene dato, el MDT
  tampoco (ni la excavación ni un relleno lo inventan). La composición está **acotada** a la caja de las ventanas y huellas con dato; fuera de ella el MDT es la partida bit a
  bit; el MDT sale en **toda** la rejilla (un array nuevo de solo lectura) con su neto respecto de la partida, calculado aparte celda a celda. Por bandas de filas (un paso
  por banda: cancelable, nada que dejar), con las mismas celdas y los mismos bits sea cual sea el tamaño de la banda.

- **La restauración progresiva** (:func:`restore`, :func:`restored_cells`; T17; RF-022-16; A10, H-11). En cada celda **excavada** (``E < partida − e``, con ``e`` el espesor mínimo de la 011)
  con la superficie restaurada ``R`` por encima de la excavación (``R > E``) y a **más** del retraso de la cresta del frente (``u_cresta = d − s > lag``; la distancia por el recinto o
  por azimut, la que mide la calibración), el MDT sube a ``mín(R, E + (u_cresta − lag)·tan(ángulo))``: la **transición** es una rampa de relleno que sube desde la excavación al ángulo
  de transición hasta llegar a ``R``. Una celda con ``R ≤ E`` (o sin dato) no se corta; la que no está excavada, tampoco. Da la **capa** de la restauración (``NaN`` = no se restaura)
  que :func:`compose_mdt` pone la última con ``máx(M, capa)``. Lo restaurado **se mantiene** al avanzar: con la capa del periodo anterior (``previous``) el resultado nunca baja de ella
  (``u_cresta`` solo crece, pero la excavación se hace más honda y una cara de banco más empinada que el ángulo haría bajar la rampa sola). ``restored_cells`` da las celdas que llegan a
  ``R`` (las del cuadro «restaurada»; las demás con capa son la transición). Ninguna entrada se modifica.

Ninguna entrada se modifica: cada llamada da arrays nuevos de float64. Python puro (nivel 8), con numpy.
"""

from __future__ import annotations

import math
from collections.abc import Generator, Iterable, Sequence
from dataclasses import dataclass

import numpy as np

from .benching import bench_cut

__all__ = ["Composition", "Layer", "MdtNote", "compose_mdt", "compose_mdt_steps", "coordinate_azimuth", "excavation", "reference_level", "restore", "restored_cells", "stair", "stair_daylight"]

ANCHOR_TOLERANCE_M = 1e-6
"""Cuánto puede alejarse ``z_ref`` de una cota de ancla ``z₀ + n·h`` (m) para valer como cota de referencia."""
MDT_STEPS: tuple[str, ...] = ("start", "excavation", "fill", "dump", "restoration")
"""Los pasos de la composición, en su orden (los mismos que ``reserves.plan_model.MDT_STEPS``)."""
LAYER_STEPS: tuple[str, ...] = MDT_STEPS[1:]
"""Los pasos a los que pertenece una :class:`Layer` (la partida no es una capa)."""
BAND_CELLS = 262_144
"""Las celdas de una banda de la composición (un paso): unos pocos milisegundos de numpy."""


def _finite(value: float, name: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} debe ser un número finito, no {value!r}")
    return number


def _positive(value: float, name: str) -> float:
    number = _finite(value, name)
    if number <= 0.0:
        raise ValueError(f"{name} debe ser mayor que 0, no {value!r}")
    return number


def coordinate_azimuth(xx: np.ndarray, yy: np.ndarray, line_xy: Sequence[float] | np.ndarray,
                       azimuth_deg: float) -> np.ndarray:
    """La coordenada ``s`` (m) de cada punto ``(xx, yy)`` (absolutas, de la misma forma): 0 en la línea de arranque,
    positiva hacia el azimut de avance ``azimuth_deg`` (°, desde el norte, sentido horario).

    ``line_xy`` es la línea de arranque, de forma ``(n, 2)`` (``x, y`` absolutas), o un punto ``(x, y)``: la referencia
    es su primer vértice. Es un error (``ValueError``) que las dos rejillas no coincidan, que el azimut o la línea no
    sean finitos o que la línea no tenga vértices. Array nuevo de float64."""
    x = np.asarray(xx, dtype=np.float64)
    y = np.asarray(yy, dtype=np.float64)
    if x.shape != y.shape:
        raise ValueError(f"las coordenadas X {x.shape} e Y {y.shape} deben tener la misma forma")
    theta = math.radians(_finite(azimuth_deg, "el azimut de avance"))
    line = np.asarray(line_xy, dtype=np.float64)
    if line.ndim == 1 and line.shape == (2,):
        first = line
    elif line.ndim == 2 and line.shape[1] == 2 and line.shape[0] >= 1:
        first = line[0]
    else:
        raise ValueError(f"la línea de arranque debe ser un punto (x, y) o un array (n, 2) con n ≥ 1, no {line.shape}")
    if not np.isfinite(line).all():
        raise ValueError("la línea de arranque debe tener coordenadas finitas")
    ref_x, ref_y = float(first[0]), float(first[1])
    found = x - ref_x
    found *= math.sin(theta)
    found += (y - ref_y) * math.cos(theta)
    return found


def reference_level(anchor_m: float, height_m: float, max_ground_m: float) -> float:
    """La cota de referencia del frente (m): el ancla ``z₀ + n·h`` inmediatamente por encima (o igual) del máximo de la
    partida en el dominio (``max_ground_m``). ``ValueError`` si algún dato no es finito o la altura no es positiva."""
    base = _finite(anchor_m, "el ancla")
    h = _positive(height_m, "la altura de banco")
    top = _finite(max_ground_m, "la cota máxima de la partida")
    return base + math.ceil((top - base) / h) * h


def stair(u: np.ndarray, height_m: float, tan_face: float, berm_m: float, anchor_m: float,
          z_ref_m: float) -> np.ndarray:
    """La escalera rígida (m) a la distancia ``u`` (m, ``d − s``) detrás de la cresta del banco más alto: ``bench_cut`` del
    plano de talud general ``z_ref − máx(u + B, 0)·h/a`` con ``a = h/tan α + B``. Es ``z_ref`` para ``u ≤ 0``; sus bermas
    están a ``z₀ + n·h``. ``NaN`` donde ``u`` no es finita.

    ``height_m`` (``h``) y ``tan_face`` (``tan α``) deben ser finitos y mayores que 0, ``berm_m`` (``B``) finita y no
    negativa, ``anchor_m`` (``z₀``) finita y ``z_ref_m`` una cota de ancla (``z₀ + n·h`` a ≤ 1 µm): si no, ``ValueError``.
    Array nuevo de float64 de la forma de ``u``."""
    h = _positive(height_m, "la altura de banco")
    tangent = _positive(tan_face, "la tangente de la cara")
    berm = _finite(berm_m, "la berma")
    if berm < 0.0:
        raise ValueError(f"la berma debe ser no negativa, no {berm_m!r}")
    base = _finite(anchor_m, "el ancla")
    z_ref = _finite(z_ref_m, "la cota de referencia")
    levels = (z_ref - base) / h
    if abs(levels - round(levels)) * h > ANCHOR_TOLERANCE_M:
        raise ValueError(f"la cota de referencia {z_ref_m!r} no es una cota de ancla (z₀ + n·h con z₀ = {anchor_m!r} y "
                         f"h = {height_m!r})")
    run = h / tangent + berm
    behind = np.asarray(u, dtype=np.float64) + berm
    np.maximum(behind, 0.0, out=behind)  # un array nuevo: ``+`` no toca ``u``
    behind *= h / run
    plane = z_ref - behind
    return bench_cut(plane, h, tangent, berm, base)


def stair_daylight(ground: np.ndarray, height_m: float, tan_face: float, berm_m: float, z_ref_m: float) -> np.ndarray:
    """La distancia ``u`` (m, ``d − s``) a la que la escalera rígida **sale del terreno** a la cota ``ground`` (T58; RF-022-14): el mayor ``u`` con ``stair(u) ≥ ground``, es decir, donde empieza la
    excavación (``stair < ground``) detrás de la cresta (``u = 0``, a la cota de referencia). Con ``D = z_ref − ground``, ``j = ⌊D/h⌋`` bancos enteros y ``r = D − j·h``: ``j·(h/tan α + B) + r/tan α``
    (una cota que cae en una berma da el final de la berma: la cara empieza a cortar justo después). Es 0 con el terreno a la cota de referencia o por encima (``D ≤ 0``: la escalera es plana a
    ``z_ref`` hasta la cresta) y ``NaN`` donde ``ground`` no es finita. Un contorno fijado (el borde de un área avanzada) es esta línea y no la cresta: la escalera se mide desde él sumando esta
    distancia. Array nuevo de float64 de la forma de ``ground``; los datos del perfil se validan como en :func:`stair` (``ValueError``)."""
    h = _positive(height_m, "la altura de banco")
    tangent = _positive(tan_face, "la tangente de la cara")
    berm = _finite(berm_m, "la berma")
    if berm < 0.0:
        raise ValueError(f"la berma debe ser no negativa, no {berm_m!r}")
    z_ref = _finite(z_ref_m, "la cota de referencia")
    depth = np.maximum(z_ref - np.asarray(ground, dtype=np.float64), 0.0)
    levels = np.floor(depth / h + 1e-12)  # un pelo de tolerancia: una cota que cae en una berma por redondeo no salta una berma entera
    rest = np.maximum(depth - levels * h, 0.0)
    return levels * (h / tangent + berm) + rest / tangent


def excavation(start: np.ndarray, final: np.ndarray, tread: np.ndarray) -> np.ndarray:
    """La superficie de excavación ``E = máx(final, mín(partida, escalera))`` (m): la partida delante de la cresta y, detrás,
    la escalera hasta la final. ``NaN`` donde falta alguno de los tres datos (ver el módulo). Las tres son de la misma
    forma (``ValueError`` si no). Array nuevo de float64."""
    a = np.asarray(start, dtype=np.float64)
    b = np.asarray(final, dtype=np.float64)
    c = np.asarray(tread, dtype=np.float64)
    if not (a.shape == b.shape == c.shape):
        raise ValueError(f"la partida {a.shape}, la final {b.shape} y la escalera {c.shape} deben tener la misma forma")
    found = np.minimum(a, c)  # propaga NaN
    np.maximum(found, b, out=found)
    return found


# --- La composición del MDT (T16; RF-022-15; A10) --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class Layer:
    """Una superficie que se compone: su ``step`` (uno de :data:`LAYER_STEPS`), su ``name`` (para rechazarla por su nombre) y sus ``values`` (m, float64, ``NaN`` sin dato) en
    la ventana ``rows`` × ``cols`` de la rejilla (``slice`` de enteros; sin ellas, la rejilla entera). Fuera de su ventana no tiene dato. Se lee: nunca se modifica."""

    step: str
    name: str
    values: np.ndarray
    rows: slice | None = None
    cols: slice | None = None

    def __post_init__(self) -> None:
        if self.step not in LAYER_STEPS:
            raise ValueError(f"el paso de una capa es uno de {', '.join(LAYER_STEPS)}, no {self.step!r}")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError(f"el nombre de una capa es un texto, no {self.name!r}")
        values = np.asarray(self.values, dtype=np.float64)
        if values.ndim != 2:
            raise ValueError(f"la superficie «{self.name}» es un array de dos dimensiones, no {values.shape}")
        object.__setattr__(self, "values", values)
        if (self.rows is None) != (self.cols is None):
            raise ValueError(f"la ventana de la superficie «{self.name}» da las filas y las columnas, o ninguna")


@dataclass(frozen=True, slots=True)
class MdtNote:
    """Un paso de la composición (RF-022-15: «con cada paso anotado»): el ``step`` (de :data:`MDT_STEPS`), el ``area_m2`` de las celdas que cambia (la partida: el área con
    dato) y el ``volume_m3`` que mueve, con signo (la excavación quita; el relleno, la escombrera y la restauración ponen; la partida, 0)."""

    step: str
    area_m2: float
    volume_m3: float


@dataclass(frozen=True, slots=True, eq=False)
class Composition:
    """El MDT compuesto: ``mdt`` (toda la rejilla, float64, de solo lectura, array nuevo), los ``notes`` de los cinco pasos en su orden, el ``net_m3`` del MDT respecto de la
    partida (celda a celda, aparte de los pasos) y la ``box`` (filas y columnas de lo compuesto; ``None`` si ninguna capa tiene dato: el MDT es la partida)."""

    mdt: np.ndarray
    notes: tuple[MdtNote, ...]
    net_m3: float
    box: tuple[slice, slice] | None


def _window(layer: Layer, shape: tuple[int, int]) -> tuple[slice, slice]:
    """La ventana de ``layer`` en una rejilla de ``shape`` (filas, columnas), comprobada: dentro de la rejilla y de la forma de sus valores."""
    if layer.rows is None or layer.cols is None:
        rows, cols = slice(0, shape[0]), slice(0, shape[1])
    else:
        rows, cols = layer.rows, layer.cols
    for name, one, size in (("filas", rows, shape[0]), ("columnas", cols, shape[1])):
        if not isinstance(one, slice) or one.step not in (None, 1) or not isinstance(one.start, int) or not isinstance(one.stop, int):
            raise ValueError(f"las {name} de la ventana de la superficie «{layer.name}» son un intervalo de enteros, no {one!r}")
        if not 0 <= one.start < one.stop <= size:
            raise ValueError(f"las {name} {one.start}–{one.stop} de la ventana de la superficie «{layer.name}» no caben en la rejilla ({size} {name})")
    if layer.values.shape != (rows.stop - rows.start, cols.stop - cols.start):
        raise ValueError(f"la superficie «{layer.name}» ({layer.values.shape}) no es de la rejilla de la partida {shape}: debe estar en la misma rejilla, celda a celda")
    return rows, cols


def _footprint(layer: Layer, rows: slice, cols: slice) -> tuple[slice, slice] | None:
    """La caja (filas y columnas de la rejilla) de las celdas con dato de ``layer``; ``None`` si no tiene ninguna."""
    finite = np.isfinite(layer.values)
    by_row = np.flatnonzero(finite.any(axis=1))
    if by_row.size == 0:
        return None
    by_col = np.flatnonzero(finite.any(axis=0))
    return (slice(rows.start + int(by_row[0]), rows.start + int(by_row[-1]) + 1), slice(cols.start + int(by_col[0]), cols.start + int(by_col[-1]) + 1))


def compose_mdt_steps(start: np.ndarray, layers: Iterable[Layer] = (), *, cell_m2: float) -> Generator[None, None, Composition]:
    """Los pasos de componer el MDT sobre ``start`` (la partida: la rejilla entera, m, ``NaN`` sin dato) con las ``layers``, siendo ``cell_m2`` el área de una celda (m²):
    una unidad de trabajo por ``next`` (copiar la partida, la caja de cada capa, contar la partida y cada banda de :data:`BAND_CELLS` celdas); lo que devuelve es la
    :class:`Composition`. Cancelable: cerrar el generador no deja nada. Rechaza **al llamar** (``ValueError``/``TypeError``: errores del programa) una partida que no sea 2D, una
    celda que no sea positiva y finita, una capa que no sea una :class:`Layer`, de otra rejilla o con la ventana fuera de ella (nombrándola)."""
    base = np.asarray(start, dtype=np.float64)
    if base.ndim != 2 or base.size == 0:
        raise ValueError(f"la partida es un array de dos dimensiones con celdas, no {base.shape}")
    cell = float(cell_m2)
    if not math.isfinite(cell) or cell <= 0.0:
        raise ValueError(f"el área de la celda es un número finito mayor que 0, no {cell_m2!r}")
    given = tuple(layers)
    for layer in given:
        if not isinstance(layer, Layer):
            raise TypeError(f"se compone con capas (Layer), no con {layer!r}")
    windows = [_window(layer, base.shape) for layer in given]
    order = sorted(range(len(given)), key=lambda index: LAYER_STEPS.index(given[index].step))  # estable: el orden de las capas de un mismo paso se respeta
    return _compose(base, [(given[index], *windows[index]) for index in order], cell)


def _compose(base: np.ndarray, layers: list[tuple[Layer, slice, slice]], cell: float) -> Generator[None, None, Composition]:
    mdt = base.copy()
    yield
    boxes: list[tuple[slice, slice]] = []
    for layer, rows, cols in layers:
        found = _footprint(layer, rows, cols)
        if found is not None:
            boxes.append(found)
        yield
    data_cells = int(np.count_nonzero(np.isfinite(base)))
    yield
    area = dict.fromkeys(LAYER_STEPS, 0)
    volume: dict[str, list[float]] = {step: [] for step in LAYER_STEPS}
    net: list[float] = []
    box: tuple[slice, slice] | None = None
    if boxes:
        box = (slice(min(item[0].start for item in boxes), max(item[0].stop for item in boxes)),
               slice(min(item[1].start for item in boxes), max(item[1].stop for item in boxes)))
        width = box[1].stop - box[1].start
        height = max(1, int(BAND_CELLS) // width)
        for top in range(box[0].start, box[0].stop, height):
            band = slice(top, min(top + height, box[0].stop))
            _band(mdt, base, layers, band, box[1], area, volume, net)
            yield
    mdt.flags.writeable = False
    notes = [MdtNote("start", data_cells * cell, 0.0)]
    notes.extend(MdtNote(step, area[step] * cell, math.fsum(volume[step]) * cell) for step in LAYER_STEPS)
    return Composition(mdt, tuple(notes), math.fsum(net) * cell, box)


def _band(mdt: np.ndarray, base: np.ndarray, layers: list[tuple[Layer, slice, slice]], band: slice, cols: slice, area: dict[str, int],
          volume: dict[str, list[float]], net: list[float]) -> None:
    """Compone la banda ``band`` × ``cols`` de ``mdt`` (en su sitio) con las capas que la tocan, en su orden, y suma lo que cambia a cada paso."""
    changed: dict[str, np.ndarray] = {}
    for layer, rows, cols_of in layers:
        first, last = max(band.start, rows.start), min(band.stop, rows.stop)
        left, right = max(cols.start, cols_of.start), min(cols.stop, cols_of.stop)
        if first >= last or left >= right:
            continue
        values = layer.values[first - rows.start:last - rows.start, left - cols_of.start:right - cols_of.start]
        target = mdt[first:last, left:right]
        if layer.step == "excavation":  # la superficie hasta el avance: sustituye a la partida donde ambas tienen dato
            hit = np.isfinite(values) & np.isfinite(target) & (values != target)
        else:  # relleno, escombrera y restauración: ``máx`` donde la superficie tiene dato (NaN no compara: no cambia)
            hit = values > target
            hit &= np.isfinite(target)
        if not hit.any():
            continue
        volume[layer.step].append(float(np.sum(values[hit] - target[hit])))
        target[hit] = values[hit]
        mark = changed.setdefault(layer.step, np.zeros((band.stop - band.start, cols.stop - cols.start), dtype=bool))
        mark[first - band.start:last - band.start, left - cols.start:right - cols.start] |= hit
    for step, mark in changed.items():
        area[step] += int(np.count_nonzero(mark))
    here = mdt[band, cols]
    before = base[band, cols]
    both = np.isfinite(here) & np.isfinite(before)
    net.append(float(np.sum(here[both] - before[both])))


def compose_mdt(start: np.ndarray, layers: Iterable[Layer] = (), *, cell_m2: float) -> Composition:
    """:func:`compose_mdt_steps` de una vez: la :class:`Composition`. Mismos rechazos."""
    steps = compose_mdt_steps(start, layers, cell_m2=cell_m2)
    try:
        while True:
            next(steps)
    except StopIteration as stop:
        return stop.value  # type: ignore[no-any-return]


# --- La restauración progresiva (T17; RF-022-16; A10, H-11) -------------------------------------------------------------------


def _non_negative(value: float, name: str) -> float:
    number = _finite(value, name)
    if number < 0.0:
        raise ValueError(f"{name} debe ser no negativo, no {value!r}")
    return number


def restore(excavated: np.ndarray, start: np.ndarray, restored: np.ndarray, u_crest: np.ndarray, lag_m: float, angle_deg: float, e_m: float, *,
            previous: np.ndarray | None = None) -> np.ndarray:
    """La capa de la restauración progresiva (m; ``NaN`` = no se restaura): en cada celda excavada (``E < partida − e``, estricto) con ``R > E`` y ``u_crest > lag`` (estricto),
    ``mín(R, E + (u_crest − lag)·tan(ángulo))``: la rampa de relleno que sube desde la excavación ``excavated`` al ángulo de transición hasta la superficie ``restored``.

    ``start`` es la partida y ``u_crest`` la distancia (m) de cada celda a la cresta de su frente al final del periodo (``d − s``; ``NaN`` fuera de todo frente); las cuatro son de la
    misma forma, en la rejilla o en una ventana de ella (``ValueError`` si no). ``lag_m`` (el retraso de la restauración) es finito y no negativo, ``angle_deg`` (el ángulo de
    transición) está en el intervalo abierto (0, 90) y ``e_m`` (el espesor mínimo de la 011) es finito y no negativo: si no, ``ValueError``. **Sin valor por defecto** (D-7): quien llama
    los toma del plan. ``NaN`` (o infinito) en cualquiera de las cuatro entradas deja la celda sin restaurar.

    ``previous`` es la capa del periodo anterior (de la misma forma): lo restaurado **se mantiene**, así que donde ya había restauración el resultado es el mayor de los dos y donde ahora
    no se restaura se queda lo de antes. Array nuevo de float64; ninguna entrada se modifica."""
    ground = np.asarray(excavated, dtype=np.float64)
    top = np.asarray(start, dtype=np.float64)
    target = np.asarray(restored, dtype=np.float64)
    behind = np.asarray(u_crest, dtype=np.float64)
    if not (ground.shape == top.shape == target.shape == behind.shape):
        raise ValueError(f"la excavación {ground.shape}, la partida {top.shape}, la restaurada {target.shape} y la distancia a la cresta {behind.shape} deben tener la misma forma")
    lag = _non_negative(lag_m, "el retraso de la restauración")
    angle = _finite(angle_deg, "el ángulo de transición")
    if not 0.0 < angle < 90.0:
        raise ValueError(f"el ángulo de transición está entre 0° y 90° (sin incluirlos), no {angle_deg!r}")
    thickness = _non_negative(e_m, "el espesor mínimo")
    before = None
    if previous is not None:
        before = np.asarray(previous, dtype=np.float64)
        if before.shape != ground.shape:
            raise ValueError(f"la restauración anterior {before.shape} debe tener la forma de la excavación {ground.shape}")
    with np.errstate(invalid="ignore"):
        ready = (ground < top - thickness) & (target > ground) & (behind > lag)  # NaN no compara: queda fuera
        ready &= np.isfinite(behind)
        found = np.full(ground.shape, np.nan)
        ramp = ground[ready] + (behind[ready] - lag) * math.tan(math.radians(angle))
        found[ready] = np.minimum(target[ready], ramp)
        if before is not None:
            kept = np.isfinite(before)
            found = np.where(kept & ~np.isfinite(found), before, np.where(kept, np.fmax(found, before), found))
    return np.asarray(found, dtype=np.float64)


def restored_cells(values: np.ndarray, restored: np.ndarray) -> np.ndarray:
    """Las celdas (máscara booleana) de la capa de la restauración ``values`` que **llegan** a la superficie restaurada ``restored``: las que cuentan como restauradas en el cuadro
    «a dos estados» (RF-022-23); las demás celdas con dato de la capa son la transición. ``NaN`` en cualquiera de las dos no llega. Misma forma (``ValueError`` si no)."""
    got = np.asarray(values, dtype=np.float64)
    top = np.asarray(restored, dtype=np.float64)
    if got.shape != top.shape:
        raise ValueError(f"la restauración {got.shape} y la superficie restaurada {top.shape} deben tener la misma forma")
    with np.errstate(invalid="ignore"):
        return np.asarray(np.isfinite(got) & np.isfinite(top) & (got >= top), dtype=bool)
