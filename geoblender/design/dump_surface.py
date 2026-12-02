# SPDX-License-Identifier: GPL-3.0-or-later
"""La envolvente ascendente única de un destino del estéril y la superficie de una coronación (spec 031, T06; HU-031-1; RF-031-03; CE-031-01; plan 031 §5.3.1 y §5.4 A2; P-5 y P-7).

El primer cálculo del destino, y el único que parte de las celdas de ``design.dump_domain`` (A1). Lo que entrega:

- **La envolvente única ``E``** (:func:`envelope_steps`, :func:`compute_envelope`; A2, P-5). ``E = mín_q [z_q + t·d(x, q)]`` sobre las **semillas del pie** (la envolvente **ascendente** de la 013,
  ``Direction.UP``: *chamfer* 5×5 o euclídea exacta según el parámetro ``metric``, P-7), con ``t`` el talud general del perfil por su factor de malla. **``E`` no depende de la coronación**: la curva de
  capacidad (T07) y el cierre a un volumen (T08) salen de **una** envolvente y de pasadas baratas sobre ella. Sobre ``E`` se calcula ``F = bench_fill(E; h, tan α, B, z₀)`` (relleno, **berma primero**: la berma
  del pie queda a nivel del apoyo, plan 013 A8): los bancos quedan anclados a ``z₀ + k·h`` (nada de cerrar un volumen moviendo las cotas) y la inclinación de una cara no pasa de α
  (la función es ``tan α / t`` veces ``E``, y ``E`` es 1-Lipschitz con la pendiente ``t``: sin recorte final).
- **La superficie de una coronación** (:func:`surface`, :func:`compose`). ``S_c = máx(z, mín(F, c))`` donde se puede rellenar (``M``) y ``z`` fuera, en la ventana del destino (``surface``) o en la rejilla
  entera (``compose``, el apoyo fuera de la ventana). El corte frente al apoyo es **0 por construcción** (``S ≥ z``; :func:`fill_cut_m3` lo mide y debe dar < 1 m³) y nada sale de ``M``: ni del perímetro
  más el derrame ni del relleno admitido de la 012 (RF-031-03, RF-031-07).

**La media celda del pie** (hallazgo 1 de la T01, decidido aquí). Las semillas son los **centros** de las celdas de fuera de ``M`` (A1); la primera celda de dentro queda así a **una** celda de su semilla y el
borde del pie (donde acaba el relleno admitido) a **media**. Medida la envolvente desde el centro de la semilla, el pie se iba media celda hacia dentro y el volumen de CE-031-01 subía un +3,1 % a 2 m. La
envolvente se mide desde **el borde de la celda de semilla**: ``E' = E − t·s·p/2`` con ``s`` la escala de la métrica (1 en la exacta; 0,98644 en el *chamfer* 5×5, cuyos pesos son los de esa escala) y ``p`` el
paso de la rejilla (:attr:`DumpEnvelope.shift_m`). Es exacta cuando el borde del pie es una recta alineada con la rejilla (un cuadrado: la superficie sale **celda a celda** igual a la del oráculo) y, con una
esquina convexa de una zona (la balsa, un intocable), el pie dista del centro de la semilla algo más de media celda: ≤ 0,35 m de cota y +0,3 % de volumen en la zona de pruebas. Con el *chamfer* 5×5 el
error de distancia de la métrica (±1,4 %, RF-013-12) queda: CE-031-01 se prueba con la **euclídea exacta**.

- **La curva de capacidad** (:func:`capacity_curve_steps`, :func:`compute_capacity_curve`; A3, RF-031-04, H-10). Una pasada por ancla sobre **la misma** ``F`` (sin recalcular la envolvente): con la coronación ``c_k =
  z₀ + k·h`` el volumen ``V = A·Σ (S_c − z)``, el área ``A·#(S_c − z > e)`` con ``e`` el espesor mínimo de la 012 (``res.verify.min_thickness_m``, P-9: lo da quien llama), la altura máxima ``máx (S_c − z)`` y el
  número de bancos. Los niveles van desde el primer ancla con volumen hasta la cota máxima (si la hay) o hasta que otro banco no añade volumen (``V(c_{k+1}) − V(c_k) ≤ 10⁻⁹·V``: «no cabe otro banco»); si la
  cota máxima no es un ancla, **un último punto a esa cota** (H-10). La capacidad máxima es el volumen del último punto (:func:`~design.dump_model.capacity_of`). Cifras CALCULADO.

- **El cierre a un volumen** (:func:`close_to_volume_steps`, :func:`compute_closing`; A4, RF-031-05, CE-031-02, P-6; H-11, H-12, D-8, D-9). Pedido un volumen ``V`` entre dos puntos de la curva
  (``V(c_l) < V ≤ V(c_u)``), el banco de arriba se **desplaza hacia dentro** una distancia ``δ ≥ δ_min``: ``S(δ) = máx(S_{c_l}, mín(bench_fill(E' − t·δ), c_u))`` (``δ = 0`` es el banco entero y ``δ`` grande, el
  de debajo): la cara y la berma del banco parcial conservan su ángulo y su ancla ``z₀ + k·h`` y el banco **no sale** de su posición natural. ``V(δ)`` es continuo y no creciente: se
  resuelve por **regula falsi de Illinois** (con la bisección de respaldo) hasta ``|V(δ) − V| ≤ tolerancia·V`` (D-9: 0,1 %). La distancia de la cresta de la cara de debajo al pie de la parcial es ``B + δ``: la
  distancia mínima ``d_min`` (D-8; la berma ``B`` por defecto, HIPÓTESIS) es ``δ ≥ δ_min = máx(0, d_min − B)``; con ``d_min > B`` los volúmenes entre ``V(δ_min)`` y el banco entero se **rechazan** con
  los dos alcanzables más próximos y no se elige ninguno (H-11). Un volumen mayor que la capacidad se rechaza con la capacidad.

- **La capacidad perdida por restricciones** (:func:`lost_capacity_steps`, :func:`compute_lost_capacity`; A5, RF-031-07, CE-031-05, H-14). Con las semillas de la 012 dentro del perímetro el destino ya **no rellena**
  ni toca un intocable, una zona «sin relleno» (la balsa) ni lo que queda fuera del relleno admitido (T05: ``allowed_cells``). Lo que cada zona le quita es **el área de perímetro** que ocupa (m², con su lugar: la
  celda de la zona más cercana a su centroide, y el centroide) y **la capacidad** (m³): la de la curva sin restricciones menos la de la curva con ellas, a la misma coronación máxima, **total** y **por zona en
  las dos lecturas de «quitando solo esa restricción»**, que **no suman** (H-14): ``marginal_m3`` («además de las demás»: la capacidad sin esa zona menos la de todas) y ``alone_m3`` («si fuera la única»: la
  capacidad sin zonas menos la de solo ella). Cuesta **una envolvente por escenario** (la P-5 no ayuda aquí: cada conjunto de zonas cambia las semillas) y se miden como mucho :data:`MAX_MEASURED_ZONES` zonas
  una a una.

Solo arrays y números (nivel 8, Python puro con numpy): nada del proyecto. Por pasos de ``STEP_BUDGET_S`` como mucho (``pace_progress``, cancelables). Todo en float64 sobre las cotas absolutas del apoyo (el
relleno no toca ninguna coordenada: ADR-0005); ninguna entrada se modifica y cada llamada da arrays nuevos. **Perezoso** (RNF-001-03): habilitar Geoblender no lo importa.
"""

from __future__ import annotations

import math
from collections.abc import Generator, Iterator, Sequence
from dataclasses import dataclass
from math import ceil, floor
from typing import NamedTuple

import numpy as np

from ..core.project.model import Progress
from ..gis.grid import Grid
from ..gis.masks.compile import STEP_BUDGET_S
from .benching import bench_fill
from .dump_domain import DumpCells, dump_cells
from .dump_model import CapacityPoint, DumpCode, DumpFinding, DumpJob, FindingCode, LostByZone, capacity_of
from .edges import seed_envelope_steps
from .envelopes import CELLS_PER_UNIT, CHAMFER_SCALE, SlopeField
from .messages import DesignError
from .model import BenchProfile, Direction, Metric
from .road_model import Point, Window
from .seeds import pace_progress

__all__ = [
    "CLOSING_TOLERANCE",
    "MAX_MEASURED_ZONES",
    "OUTSIDE_FILL_ZONE",
    "UNTOUCHABLE_ZONE",
    "Closing",
    "DumpEnvelope",
    "LostCapacity",
    "capacity_curve_steps",
    "close_to_volume_steps",
    "compose",
    "compute_capacity_curve",
    "compute_closing",
    "compute_envelope",
    "compute_lost_capacity",
    "envelope_steps",
    "fill_cut_m3",
    "lost_capacity_steps",
    "surface",
]


def _readonly(array: np.ndarray) -> np.ndarray:
    view = array.view()
    view.flags.writeable = False
    return view


@dataclass(frozen=True, slots=True, eq=False)
class DumpEnvelope:
    """La envolvente de un destino (A2), toda en su ``window`` (filas y columnas de la rejilla del proyecto; ``grid`` es la rejilla de esa ventana y ``shape``, la forma de la **rejilla entera**):
    ``fill`` (``M``: donde se puede rellenar), ``ground`` (el apoyo ``z`` de la ventana, m), ``envelope`` (``E'``: la envolvente ascendente medida desde el borde del pie, m) y ``stairs`` (``F``: su
    escalonado en relleno, anclado a ``z₀ + k·h``, m), de solo lectura y de la forma de la ventana. ``profile`` es el perfil de banco de la 013, ``metric`` la métrica (``exact`` o ``chamfer5``), ``tan``
    la tangente del cono (el talud general del perfil por su factor de malla) y ``shift_m`` la media celda del pie que se resta a la envolvente (véase el módulo). **No depende de ninguna coronación**."""

    window: Window
    grid: Grid
    shape: tuple[int, int]
    fill: np.ndarray
    ground: np.ndarray
    envelope: np.ndarray
    stairs: np.ndarray
    profile: BenchProfile
    metric: str
    tan: float
    shift_m: float

    def __post_init__(self) -> None:
        for attr in ("fill", "ground", "envelope", "stairs"):
            object.__setattr__(self, attr, _readonly(getattr(self, attr)))
        object.__setattr__(self, "metric", Metric(self.metric).value)

    @property
    def cell_area_m2(self) -> float:
        """El área de una celda (m²)."""
        return float(self.grid.cell_area)


# --- A2: la envolvente única ------------------------------------------------------------------------------------------------


def _tan_face(profile: BenchProfile) -> float:
    return math.tan(math.radians(profile.face_deg))


def _check(cells: DumpCells, support: np.ndarray, profile: BenchProfile, metric: Metric | str) -> Metric:
    """Los errores del programa de las entradas (``ValueError`` y ``TypeError``): el apoyo es de la rejilla entera, el perfil es el de la 013, la métrica es una de las dos y hay semillas del pie."""
    if not isinstance(profile, BenchProfile):
        raise TypeError(f"el perfil de un destino es un BenchProfile, no {profile!r}")
    way = Metric(metric)
    levels = np.asarray(support, dtype=np.float64)
    if levels.shape != cells.shape:
        raise ValueError(f"el apoyo es de la forma de la rejilla entera {cells.shape}, no de {levels.shape}")
    if not cells.seeds.any():
        raise ValueError("el destino no tiene semillas del pie (todo lo que tiene dato es relleno): no hay envolvente que calcular")
    return way


def _envelope_units(cells: DumpCells, support: np.ndarray, profile: BenchProfile, metric: Metric, name: str) -> Generator[None, None, DumpEnvelope]:
    """Las unidades de :func:`envelope_steps`: la envolvente ascendente de las semillas del pie, la media celda del pie y el escalonado en relleno, por bandas de filas."""
    tan = profile.general_tan * profile.mesh_factor
    step = float(cells.grid.dx)
    shift = 0.5 * tan * step * (CHAMFER_SCALE if metric is Metric.CHAMFER5 else 1.0)
    ground = cells.crop(np.asarray(support, dtype=np.float64))
    yield None
    levels = cells.seed_levels(support)
    yield None
    found = yield from seed_envelope_steps(levels, cells.grid, SlopeField(tan), metric, Direction.UP, name)
    envelope = np.array(found, dtype=np.float64, copy=True)
    del found, levels
    stairs = np.empty_like(envelope)
    face = _tan_face(profile)
    rows = max(1, CELLS_PER_UNIT // max(envelope.shape[1], 1))
    for first in range(0, envelope.shape[0], rows):
        band = slice(first, first + rows)
        envelope[band] -= shift
        stairs[band] = bench_fill(envelope[band], profile.height_m, face, profile.berm_m, profile.anchor_m)
        yield None
    return DumpEnvelope(cells.window, cells.grid, cells.shape, cells.fill, np.array(ground, copy=True), envelope, stairs, profile, metric.value, tan, shift)


def envelope_steps(cells: DumpCells, support: np.ndarray, profile: BenchProfile, metric: Metric | str, *, name: str = "", budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """**A2** (RF-031-03): la envolvente única :class:`DumpEnvelope` del destino de ``cells`` (:func:`~design.dump_domain.dump_cells`: ``M`` y las semillas del pie) sobre el apoyo ``support`` (m, float64, de la
    **rejilla entera**) con el perfil de banco ``profile`` (el de la 013) y la ``metric`` (``exact`` o ``chamfer5``; P-7), por pasos de ``budget_s`` como mucho: el último ``Progress`` (fase «envelope») lleva
    el resultado en ``result``. Cerrar el generador a mitad no deja nada; las entradas no se modifican. ``name`` es el del destino en los mensajes de la envolvente. Un apoyo que no es de la rejilla entera,
    un perfil que no es un ``BenchProfile``, una métrica desconocida o un destino sin semillas del pie son errores del programa (``ValueError``, ``TypeError``): la preparación (T18) rechaza antes, con su capa,
    su destino, su campo y su valor."""
    way = _check(cells, support, profile, metric)
    label = f"{name} (destino)" if name else "destino"
    return pace_progress(_envelope_units(cells, support, profile, way, label), budget_s, phase="envelope", running="Calculando la envolvente del destino…", finished="Envolvente del destino calculada")


def compute_envelope(cells: DumpCells, support: np.ndarray, profile: BenchProfile, metric: Metric | str, *, name: str = "") -> DumpEnvelope:
    """:func:`envelope_steps` de una vez (sin ceder el hilo): para las pruebas y para quien compone otros pasos con el suyo."""
    last: Progress | None = None
    for last in envelope_steps(cells, support, profile, metric, name=name):
        pass
    assert last is not None and isinstance(last.result, DumpEnvelope)
    return last.result


# --- La superficie de una coronación ----------------------------------------------------------------------------------------


def _crown(crown_m: float | None) -> float:
    """La cota de coronación como número (``+inf`` si no hay): ``ValueError`` si no es un número finito ni ``None``."""
    if crown_m is None:
        return math.inf
    if isinstance(crown_m, bool) or not isinstance(crown_m, (int, float, np.integer, np.floating)) or not math.isfinite(float(crown_m)):
        raise ValueError(f"la cota de coronación es un número finito o ninguna, no {crown_m!r}")
    return float(crown_m)


def surface(envelope: DumpEnvelope, crown_m: float | None = None) -> np.ndarray:
    """**A2**: la superficie ``S_c = máx(z, mín(F, c))`` del destino con la coronación ``crown_m`` (m; ``None``: sin coronación, la cima) **en la ventana** (float64, nueva) donde se puede rellenar (``M``) y el apoyo
    fuera. Cada banco queda anclado a ``z₀ + k·h`` y, con la coronación en un ancla, plana a esa cota. ``ValueError`` si la cota no es un número finito."""
    top = _crown(crown_m)
    with np.errstate(invalid="ignore"):
        filled = np.maximum(envelope.ground, np.minimum(envelope.stairs, top))
    return np.asarray(np.where(envelope.fill, filled, envelope.ground), dtype=np.float64)


def compose(envelope: DumpEnvelope, support: np.ndarray, crown_m: float | None = None) -> np.ndarray:
    """La superficie de la **rejilla entera**: ``support`` (m) con la ventana sustituida por :func:`surface` (una rejilla nueva; el apoyo, bit a bit fuera de la ventana). ``ValueError`` si ``support`` no es de
    la rejilla entera del destino."""
    whole = np.array(support, dtype=np.float64, copy=True)
    if whole.shape != envelope.shape:
        raise ValueError(f"el apoyo es de la forma de la rejilla entera {envelope.shape}, no de {whole.shape}")
    whole[envelope.window] = surface(envelope, crown_m)
    return whole


def fill_cut_m3(envelope: DumpEnvelope, crown_m: float | None = None) -> tuple[float, float]:
    """El volumen que la superficie de la coronación ``crown_m`` **rellena** (``Σ (S − z)⁺·A``) y **corta** (``Σ (z − S)⁺·A``) frente al apoyo, en m³ de cuadrícula (ADR-0014). El corte es 0 por construcción
    (``S ≥ z``) y se mide para comprobarlo: RF-031-03 lo pide menor que 1 m³."""
    diff = surface(envelope, crown_m) - envelope.ground
    area = envelope.cell_area_m2
    with np.errstate(invalid="ignore"):
        fill = float(np.sum(np.where(diff > 0.0, diff, 0.0), dtype=np.float64)) * area
        cut = float(np.sum(np.where(diff < 0.0, -diff, 0.0), dtype=np.float64)) * area
    return fill, cut


# --- A3: la curva de capacidad ----------------------------------------------------------------------------------------------

ANCHOR_EPS = 1e-12
"""La tolerancia (en alturas de banco) con que una cota «es» un ancla ``z₀ + k·h``."""
NO_NEW_VOLUME = 1e-9
"""«No cabe otro banco»: el volumen de un nivel que no pasa del anterior en más de esta fracción no añade nada (plan 031 A3)."""


def _thickness(value: object) -> float:
    """El espesor mínimo (m) como float: un número finito ≥ 0 (``ValueError`` y ``TypeError`` si no: error del programa)."""
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise TypeError(f"el espesor mínimo es un número, no {value!r}")
    thickness = float(value)
    if not math.isfinite(thickness) or thickness < 0.0:
        raise ValueError(f"el espesor mínimo es un número finito ≥ 0, no {thickness!r}")
    return thickness


def _benches(ground_min: float, top: float, anchor_m: float, height_m: float, thickness_m: float) -> int:
    """Los bancos de un relleno cuya huella (celdas con más de ``e`` de relleno) tiene el terreno más bajo a ``ground_min`` y la superficie más alta a ``top``: las franjas de altura ``h`` entre anclas
    ``z₀ + (j−1)·h`` y ``z₀ + j·h`` que el relleno ocupa, de la que contiene al terreno más bajo (la primera con su techo por encima de él) a la que contiene la cota más alta menos ``e``."""
    first = floor((ground_min - anchor_m) / height_m + ANCHOR_EPS) + 1
    last = ceil((top - anchor_m - thickness_m) / height_m - ANCHOR_EPS)
    return max(0, last - first + 1)


def _level_units(envelope: DumpEnvelope, crown_m: float, thickness_m: float, period: str) -> Generator[None, None, CapacityPoint]:
    """Una pasada de la curva (la coronación ``crown_m``) por bandas de filas, cediendo el hilo entre ellas: ``S_c − z`` como en :func:`surface` (el relleno solo en ``M``), su suma (volumen), las celdas con más
    de ``e`` (área), su máximo y los bancos. Un punto de la curva."""
    fill, ground, stairs = envelope.fill, envelope.ground, envelope.stairs
    area = envelope.cell_area_m2
    volumes: list[float] = []
    cells = 0
    rise_max = 0.0
    ground_min, top = math.inf, -math.inf
    rows = max(1, CELLS_PER_UNIT // max(fill.shape[1], 1))
    for first in range(0, fill.shape[0], rows):
        band = slice(first, first + rows)
        z = ground[band]
        with np.errstate(invalid="ignore"):
            rise = np.where(fill[band], np.maximum(np.minimum(stairs[band], crown_m) - z, 0.0), 0.0)
        volumes.append(float(np.sum(rise, dtype=np.float64)))
        foot = rise > thickness_m
        if foot.any():
            cells += int(foot.sum())
            rise_max = max(rise_max, float(rise[foot].max()))
            ground_min = min(ground_min, float(z[foot].min()))
            top = max(top, float((z[foot] + rise[foot]).max()))
        yield None
    benches = _benches(ground_min, top, envelope.profile.anchor_m, envelope.profile.height_m, thickness_m) if cells else 0
    return CapacityPoint(crown_m, math.fsum(volumes) * area, cells * area, rise_max, benches, period)


def _capacity_units(envelope: DumpEnvelope, max_crown_m: float | None, thickness_m: float, period: str) -> Generator[None, None, tuple[CapacityPoint, ...]]:
    """Las unidades de :func:`capacity_curve_steps`: los niveles ``c_k`` (un ancla cada uno), cada uno una pasada, y el último punto de la cota máxima si no es un ancla (H-10)."""
    top = _crown(max_crown_m)
    profile = envelope.profile
    usable = envelope.fill & np.isfinite(envelope.ground) & np.isfinite(envelope.stairs)
    yield None
    if not usable.any():
        return ()
    ground_low = float(envelope.ground[usable].min())
    summit = float(envelope.stairs[usable].max())
    points: list[CapacityPoint] = []
    previous = 0.0
    k = floor((ground_low - profile.anchor_m) / profile.height_m + ANCHOR_EPS) + 1
    while True:
        level = profile.anchor_m + k * profile.height_m
        if level > top + ANCHOR_EPS:
            break
        point = yield from _level_units(envelope, level, thickness_m, period)
        k += 1
        if point.volume_m3 <= 0.0:
            if level >= summit:
                break
            continue
        if points and point.volume_m3 <= previous * (1.0 + NO_NEW_VOLUME):
            break
        points.append(point)
        previous = point.volume_m3
    if math.isfinite(top) and (not points or abs(points[-1].level_m - top) > ANCHOR_EPS):
        last = yield from _level_units(envelope, top, thickness_m, period)
        if last.volume_m3 > 0.0 and (not points or last.volume_m3 > previous * (1.0 + NO_NEW_VOLUME)):
            points.append(last)
    return tuple(points)


def capacity_curve_steps(envelope: DumpEnvelope, *, max_crown_m: float | None, min_thickness_m: float, period: str = "", budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """**A3** (RF-031-04, H-10): la curva de capacidad del destino de ``envelope`` (:func:`envelope_steps`; la misma ``F``, sin recalcularla) como una tupla de :class:`~design.dump_model.CapacityPoint`
    (cota de coronación, volumen m³, área m², altura máxima m y bancos; CALCULADO) con la coronación en cada ancla ``z₀ + k·h``, desde el primer ancla con volumen hasta ``max_crown_m`` (``None``: hasta que
    otro banco no añade volumen, «no cabe otro banco») y, si ``max_crown_m`` no es un ancla, un último punto a esa cota; **vacía** si ni a la cota máxima hay volumen (capacidad 0). ``min_thickness_m`` es el
    espesor mínimo de la 012 (``res.verify.min_thickness_m``: el de las celdas que cuentan para el área); ``period`` rotula los puntos de un relleno de hueco (``""`` en una escombrera exterior).
    Por pasos de ``budget_s`` como mucho: el último ``Progress`` (fase «capacity») lleva la tupla en ``result``. Cerrar el generador a mitad no deja nada; las entradas no se modifican. Una envolvente que no
    es una ``DumpEnvelope``, un espesor o una cota máxima que no son un número finito (≥ 0 el espesor) son errores del programa (``TypeError``, ``ValueError``)."""
    if not isinstance(envelope, DumpEnvelope):
        raise TypeError(f"la curva de capacidad sale de una DumpEnvelope, no de {envelope!r}")
    thickness = _thickness(min_thickness_m)
    _crown(max_crown_m)
    return pace_progress(_capacity_units(envelope, max_crown_m, thickness, period), budget_s, phase="capacity", running="Calculando la curva de capacidad del destino…",
                         finished="Curva de capacidad del destino calculada")


def compute_capacity_curve(envelope: DumpEnvelope, *, max_crown_m: float | None, min_thickness_m: float, period: str = "") -> tuple[CapacityPoint, ...]:
    """:func:`capacity_curve_steps` de una vez (sin ceder el hilo): para las pruebas y para quien compone otros pasos con el suyo."""
    last: Progress | None = None
    for last in capacity_curve_steps(envelope, max_crown_m=max_crown_m, min_thickness_m=min_thickness_m, period=period):
        pass
    assert last is not None and isinstance(last.result, tuple)
    return last.result


# --- A4: el cierre a un volumen ---------------------------------------------------------------------------------------------

CLOSING_TOLERANCE = 1e-3
"""D-9 (spec 031): el volumen del cierre a ≤ 0,1 % del pedido. La tolerancia por defecto de :func:`close_to_volume_steps` (no es una cifra minera: la de aceptación de la spec)."""
MAX_EVALUATIONS = 60
"""El tope de evaluaciones de ``V(δ)`` (la regula falsi de Illinois da 8 a 12; la bisección de respaldo entra después de ``_BISECT_AFTER``): pasado, ``des.dump_close_no_convergence``."""
_BISECT_AFTER = 12
_SHIFT_EPS_M = 1e-9
"""Un intervalo de ``δ`` más estrecho que esto (m) ya no se parte: no hay más precisión que dar."""


@dataclass(frozen=True, slots=True, eq=False)
class Closing:
    """El cierre de un destino a un volumen (A4; RF-031-05): la ``surface`` (m, float64, de solo lectura, en la **ventana** del destino y de su forma: el relleno solo donde se puede, el apoyo fuera),
    el volumen pedido (``requested_m3``) y el que da (``volume_m3``, m³ de cuadrícula: ``Σ (S − z)·A``), el ``anchor_m`` (la cota de la berma de debajo del banco parcial, el último banco entero; el ancla
    del terreno si no hay ninguno), el desplazamiento ``shift_m`` (δ, m: cuánto está el banco parcial más adentro de su posición natural), la cota de coronación ``crown_m`` (el tope del banco parcial: el
    ancla de arriba o la cota máxima), el área (``area_m2``, las celdas con más del espesor mínimo), la altura máxima (``height_max_m``) y los ``benches``, si es un banco ``partial`` (``False``: el volumen
    coincide con el de una coronación de la curva y la superficie es la de la coronación, sin desplazar), el desplazamiento mínimo admitido (``min_shift_m``: ``máx(0, d_min − B)``), las ``evaluations`` de
    ``V(δ)`` y la ``tolerance`` con que se pidió. **CALCULADO**; nada se modifica por él."""

    surface: np.ndarray
    window: Window
    shape: tuple[int, int]
    requested_m3: float
    volume_m3: float
    anchor_m: float
    shift_m: float
    crown_m: float
    area_m2: float
    height_max_m: float
    benches: int
    partial: bool
    min_shift_m: float
    evaluations: int
    tolerance: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "surface", _readonly(self.surface))

    @property
    def error(self) -> float:
        """El error relativo del volumen que da frente al pedido (``V_dado / V_pedido − 1``)."""
        return self.volume_m3 / self.requested_m3 - 1.0

    def compose(self, support: np.ndarray) -> np.ndarray:
        """La superficie de la **rejilla entera**: ``support`` (m) con la ventana sustituida por la del cierre (una rejilla nueva; el apoyo, bit a bit fuera de la ventana). ``ValueError`` si ``support`` no
        es de la rejilla entera del destino."""
        whole = np.array(support, dtype=np.float64, copy=True)
        if whole.shape != self.shape:
            raise ValueError(f"el apoyo es de la forma de la rejilla entera {self.shape}, no de {whole.shape}")
        whole[self.window] = self.surface
        return whole


class _Pass(NamedTuple):
    """Lo que da una pasada del cierre: el volumen y, si se pidió, la superficie y sus cifras."""

    volume_m3: float
    surface: np.ndarray | None
    cells: int
    rise_max: float
    ground_min: float
    top: float


def _partial_pass(envelope: DumpEnvelope, lower_m: float | None, cap_m: float, shift_m: float, thickness_m: float, *, build: bool) -> Generator[None, None, _Pass]:
    """Una evaluación de ``V(δ)``: la superficie ``máx(S_{c_l}, mín(bench_fill(E' − t·δ), c_u))`` (con ``S_{c_l} = z`` si no hay banco entero debajo, ``lower_m = None``) donde se puede rellenar (``M``), por
    bandas de filas cediendo el hilo entre ellas; con ``δ = 0`` es **bit a bit** la de :func:`surface` y el volumen el de la curva. ``build`` pide además la superficie de la ventana y sus cifras."""
    fill, ground, stairs, base_env = envelope.fill, envelope.ground, envelope.stairs, envelope.envelope
    profile = envelope.profile
    face = _tan_face(profile)
    drop = envelope.tan * shift_m
    area = envelope.cell_area_m2
    surface = np.empty(fill.shape, dtype=np.float64) if build else None
    volumes: list[float] = []
    cells = 0
    rise_max = 0.0
    ground_min, top = math.inf, -math.inf
    rows = max(1, CELLS_PER_UNIT // max(fill.shape[1], 1))
    for first in range(0, fill.shape[0], rows):
        band = slice(first, first + rows)
        z = ground[band]
        with np.errstate(invalid="ignore"):
            base = z if lower_m is None else np.maximum(z, np.minimum(stairs[band], lower_m))
            moved = stairs[band] if shift_m == 0.0 else bench_fill(base_env[band] - drop, profile.height_m, face, profile.berm_m, profile.anchor_m)
            crest = np.maximum(base, np.minimum(moved, cap_m))
            rise = np.where(fill[band], crest - z, 0.0)
        volumes.append(float(np.sum(rise, dtype=np.float64)))
        if build:
            assert surface is not None
            surface[band] = np.where(fill[band], crest, z)
            foot = rise > thickness_m
            if foot.any():
                cells += int(foot.sum())
                rise_max = max(rise_max, float(rise[foot].max()))
                ground_min = min(ground_min, float(z[foot].min()))
                top = max(top, float((z[foot] + rise[foot]).max()))
        yield None
    return _Pass(math.fsum(volumes) * area, surface, cells, rise_max, ground_min, top)


def _anchor_below(level_m: float, profile: BenchProfile) -> float:
    """El mayor ancla ``z₀ + k·h`` **por debajo** de ``level_m`` (la berma sobre la que se apoya un banco que acaba en ``level_m``)."""
    return profile.anchor_m + (ceil((level_m - profile.anchor_m) / profile.height_m - ANCHOR_EPS) - 1) * profile.height_m


def _real_in(value: object, what: str, *, low: float, high: float = math.inf) -> float:
    """``value`` como float finito con ``low < value < high`` (``TypeError`` si no es un número real, ``ValueError`` si no es finito o está fuera): errores del programa."""
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise TypeError(f"{what} es un número, no {value!r}")
    found = float(value)
    if not (math.isfinite(found) and low < found < high):
        bound = f" y menor que {high}" if math.isfinite(high) else ""
        raise ValueError(f"{what} es un número finito mayor que {low}{bound}, no {value!r}")
    return found


def _check_closing(envelope: object, curve: object, volume_m3: object, tolerance: object, distance_m: object,
                   thickness: object) -> tuple[tuple[CapacityPoint, ...], float, float, float, float]:
    """Los errores del programa de las entradas del cierre; da la curva, el volumen, la tolerancia, la distancia mínima y el espesor mínimo como números."""
    if not isinstance(envelope, DumpEnvelope):
        raise TypeError(f"el cierre sale de una DumpEnvelope, no de {envelope!r}")
    points = tuple(curve)  # type: ignore[call-overload]
    for point in points:
        if not isinstance(point, CapacityPoint):
            raise TypeError(f"la curva de capacidad es una tupla de CapacityPoint, no de {point!r}")
    if len({point.period for point in points}) > 1:
        raise ValueError("el cierre es de una curva de un solo periodo (una escombrera exterior): la de un relleno de hueco lleva varios")
    return (points, _real_in(volume_m3, "el volumen pedido", low=0.0), _real_in(tolerance, "la tolerancia del cierre", low=0.0, high=1.0), _real_in(distance_m, "la distancia mínima a la cresta", low=0.0),
            _thickness(thickness))


def _reject(code: DumpCode, name: str, field: str, value: float, **values: object) -> DesignError:
    return DesignError(code.value, obj=f"Destino «{name}»" if name else "Destino", field=field, value=value, dump=name, **values)


def _closing_units(envelope: DumpEnvelope, points: tuple[CapacityPoint, ...], volume: float, tolerance: float, d_min_m: float, thickness_m: float, name: str,
                   field: str) -> Generator[None, None, Closing]:
    """Las unidades de :func:`close_to_volume_steps`: el tramo de la curva, el desplazamiento mínimo, la zona muerta y la regula falsi de Illinois sobre ``V(δ)``."""
    capacity = points[-1].volume_m3 if points else 0.0
    if volume > capacity * (1.0 + tolerance):
        raise _reject(DumpCode.CLOSE_OVER_CAPACITY, name, field, volume, capacity=capacity)
    index = next(i for i, point in enumerate(points) if point.volume_m3 >= volume * (1.0 - tolerance))
    upper = points[index]
    min_shift = max(0.0, d_min_m - envelope.profile.berm_m)
    if upper.volume_m3 <= volume * (1.0 + tolerance):  # el volumen de una coronación de la curva: el banco entero, sin desplazar
        whole = surface(envelope, upper.level_m)
        yield None
        return Closing(whole, envelope.window, envelope.shape, volume, upper.volume_m3, upper.level_m, 0.0, upper.level_m, upper.area_m2, upper.height_max_m, upper.benches, False, min_shift, 0, tolerance)
    lower_m = points[index - 1].level_m if index else None
    lower_volume = points[index - 1].volume_m3 if index else 0.0
    anchor_m = lower_m if lower_m is not None else _anchor_below(upper.level_m, envelope.profile)
    evaluations = 0

    def at(shift_m: float) -> Generator[None, None, float]:
        nonlocal evaluations
        found = yield from _partial_pass(envelope, lower_m, upper.level_m, shift_m, thickness_m, build=False)
        evaluations += 1
        return found.volume_m3

    def build(shift_m: float) -> Generator[None, None, Closing]:
        built = yield from _partial_pass(envelope, lower_m, upper.level_m, shift_m, thickness_m, build=True)
        assert built.surface is not None
        profile = envelope.profile
        benches = _benches(built.ground_min, built.top, profile.anchor_m, profile.height_m, thickness_m) if built.cells else 0
        return Closing(built.surface, envelope.window, envelope.shape, volume, built.volume_m3, anchor_m, shift_m, upper.level_m, built.cells * envelope.cell_area_m2, built.rise_max, benches, True, min_shift,
                       evaluations, tolerance)

    near = volume * tolerance
    low, f_low = min_shift, upper.volume_m3 - volume
    if min_shift > 0.0:
        reached = yield from at(min_shift)
        if reached < volume - near:  # la zona muerta (H-11): entre el último banco parcial interior y el banco entero no hay nada que dar
            raise _reject(DumpCode.CLOSE_DEAD_ZONE, name, field, volume, lower=reached, upper=upper.volume_m3, distance=d_min_m, berm=envelope.profile.berm_m)
        f_low = reached - volume
        if f_low <= near:
            return (yield from build(min_shift))
    usable = envelope.fill & np.isfinite(envelope.envelope)
    reference = lower_m if lower_m is not None else upper.level_m - envelope.profile.height_m
    high = max(low, (float(envelope.envelope[usable].max()) - reference) / envelope.tan)
    f_high = lower_volume - volume
    side = 0
    reach = None
    for attempt in range(MAX_EVALUATIONS):
        if high - low <= _SHIFT_EPS_M:
            break
        if attempt >= _BISECT_AFTER and attempt % 2 == 1:
            guess = 0.5 * (low + high)
        else:
            guess = (low * f_high - high * f_low) / (f_high - f_low)
            if not low < guess < high:
                guess = 0.5 * (low + high)
        f_guess = (yield from at(guess)) - volume
        if abs(f_guess) <= near:
            reach = guess
            break
        if f_guess > 0.0:  # todavía da más de lo pedido: el desplazamiento está más adentro
            low, f_low = guess, f_guess
            if side == 1:
                f_high *= 0.5
            side = 1
        else:
            high, f_high = guess, f_guess
            if side == -1:
                f_low *= 0.5
            side = -1
    if reach is None:
        raise _reject(DumpCode.CLOSE_NO_CONVERGENCE, name, field, volume, tolerance=tolerance * 100.0, steps=evaluations)
    return (yield from build(reach))


def close_to_volume_steps(envelope: DumpEnvelope, curve: tuple[CapacityPoint, ...], volume_m3: float, *, min_thickness_m: float, min_crest_distance_m: float, tolerance: float = CLOSING_TOLERANCE,
                          name: str = "", field: str = "target_volume_m3", budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """**A4** (RF-031-05, CE-031-02): la superficie del destino de ``envelope`` (:func:`envelope_steps`) que contiene el volumen ``volume_m3`` (m³) a ≤ ``tolerance`` de él (D-9: 0,1 %), con la coronación en
    la cota de ancla que lo cubre y el último banco parcial **solo en el interior**, como un :class:`Closing`, por pasos de ``budget_s`` como mucho (uno por banda de una evaluación de ``V(δ)``: el último
    ``Progress``, fase «closing», lo lleva en ``result``). ``curve`` es la curva de capacidad del destino (:func:`capacity_curve_steps`, de un solo periodo: una escombrera exterior); ``min_crest_distance_m``,
    la distancia mínima del último banco parcial a la cresta del talud exterior (D-8: la berma ``B`` del perfil por defecto, la resuelve quien llama con ``params.min_crest_distance``) y
    ``min_thickness_m``, el espesor mínimo de la 012 (el del área).

    **Rechazos** (``DesignError``, con el destino ``name``, el campo ``field`` y el valor; no se elige ningún volumen ni superficie por la persona): un volumen mayor que la capacidad
    (``des.dump_close_over_capacity``), un volumen que ningún banco parcial interior a ``min_crest_distance_m`` o más de la cresta da, con los dos alcanzables más próximos
    (``des.dump_close_dead_zone``, H-11) y un cierre que no llega a la tolerancia tras :data:`MAX_EVALUATIONS` evaluaciones (``des.dump_close_no_convergence``). Cerrar el generador a mitad no deja nada; las
    entradas no se modifican. Una envolvente o una curva que no son las suyas, o un volumen, una tolerancia (entre 0 y 1), una distancia o un espesor que no son números finitos válidos, son errores del
    programa (``TypeError``, ``ValueError``): la preparación (T18) rechaza antes con la capa, el destino, el campo y el valor."""
    points, volume, wanted, distance, thickness = _check_closing(envelope, curve, volume_m3, tolerance, min_crest_distance_m, min_thickness_m)
    return pace_progress(_closing_units(envelope, points, volume, wanted, distance, thickness, name, field), budget_s, phase="closing", running="Cerrando el destino al volumen pedido…",
                         finished="Cierre del destino calculado")


def compute_closing(envelope: DumpEnvelope, curve: tuple[CapacityPoint, ...], volume_m3: float, *, min_thickness_m: float, min_crest_distance_m: float, tolerance: float = CLOSING_TOLERANCE,
                    name: str = "", field: str = "target_volume_m3") -> Closing:
    """:func:`close_to_volume_steps` de una vez (sin ceder el hilo): para las pruebas y para quien compone otros pasos con el suyo."""
    last: Progress | None = None
    for last in close_to_volume_steps(envelope, curve, volume_m3, min_thickness_m=min_thickness_m, min_crest_distance_m=min_crest_distance_m, tolerance=tolerance, name=name, field=field):
        pass
    assert last is not None and isinstance(last.result, Closing)
    return last.result


# --- A5: la capacidad perdida por restricciones ------------------------------------------------------------------------------

MAX_MEASURED_ZONES = 10
"""El tope de zonas que se miden **una a una** por destino (plan 031 A5; tasks T09): cada una cuesta dos envolventes más. Con más, la pérdida total las incluye todas, se miden las ``MAX_MEASURED_ZONES``
de más área y se avisa (``des.dump_lost_zones_capped``)."""
UNTOUCHABLE_ZONE = "intocables"
"""El código de la zona que forman **todos los intocables** de la 012: un trabajo (:class:`~design.dump_model.DumpJob`) los lleva en una sola máscara (``untouchable``) y se miden juntos."""
OUTSIDE_FILL_ZONE = "fuera_relleno_admitido"
"""El código de la zona que forma lo que queda **fuera del relleno admitido** de la 012 (``~fill_allowed``): se mide como una zona más."""


@dataclass(frozen=True, slots=True, eq=False)
class LostCapacity:
    """Lo que las restricciones de la 012 le quitan a un destino (A5; RF-031-07; CE-031-05), todo **CALCULADO**: ``unrestricted_m3`` y ``restricted_m3`` (la capacidad máxima de la curva sin restricciones y con
    todas, a la misma coronación máxima, m³), ``lost_m3`` (la diferencia: la **pérdida total**, la cifra ``des.dump_lost_m3``), ``lost_area_m2`` (el área de perímetro que quita **la unión** de las zonas, sin
    contar dos veces una celda de dos de ellas: ``des.dump_lost_area_m2``), ``zones`` (:class:`~design.dump_model.LostByZone` de las zonas **medidas**, en el orden en que se declararon: el área de perímetro que
    quita cada una, lo que quita **si fuera la única** y **además de las demás**, y su lugar; **no suman**, H-14), ``zone_count`` (las zonas con celdas en el destino: las que están en su perímetro o en su
    derrame, medidas o no), ``findings`` (un ``des.dump_lost_zone`` por zona medida y, si hay más zonas que el tope, un ``des.dump_lost_zones_capped``) y ``evaluations`` (las envolventes que costó)."""

    unrestricted_m3: float
    restricted_m3: float
    lost_m3: float
    lost_area_m2: float
    zones: tuple[LostByZone, ...]
    zone_count: int
    findings: tuple[DumpFinding, ...]
    evaluations: int

    @property
    def capped(self) -> bool:
        """Si hay más zonas con celdas en el destino que las medidas una a una (:data:`MAX_MEASURED_ZONES`)."""
        return self.zone_count > len(self.zones)


class _Restriction(NamedTuple):
    """Una restricción con celdas en el destino: su código, su máscara en la ventana (de **lo prohibido**), las celdas con dato que ocupa en el perímetro y en el derrame."""

    code: str
    forbidden: np.ndarray
    perimeter_cells: int
    reach_cells: int


def _place_text(point: Point) -> str:
    return f"{point[0]:.1f}, {point[1]:.1f}"


def _restrictions(job: DumpJob, base: DumpCells, data: np.ndarray) -> list[_Restriction]:
    """Las restricciones del trabajo con alguna celda con dato en el perímetro o en su derrame, en su orden: las zonas (cada una con su código), los intocables y lo que queda fuera del relleno admitido.
    Las que no tocan el destino no cambian nada (todo lo de fuera de ``M`` ya es semilla del pie) y no salen."""
    window = base.window
    found: list[_Restriction] = []
    candidates = [(zone.code, np.asarray(zone.mask[window])) for zone in job.zones]
    codes = {code for code, _mask in candidates}
    if UNTOUCHABLE_ZONE in codes or OUTSIDE_FILL_ZONE in codes:
        raise ValueError(f"el destino «{job.spec.code}» tiene una zona con el código «{UNTOUCHABLE_ZONE}» o «{OUTSIDE_FILL_ZONE}», que son los de los intocables y de lo que queda fuera del relleno admitido")
    if job.untouchable.any():
        candidates.append((UNTOUCHABLE_ZONE, np.asarray(job.untouchable[window])))
    if not job.fill_allowed.all():
        candidates.append((OUTSIDE_FILL_ZONE, ~np.asarray(job.fill_allowed[window])))
    for code, mask in candidates:
        reach = int(np.count_nonzero(mask & base.reach & data))
        if reach:
            found.append(_Restriction(code, mask, int(np.count_nonzero(mask & base.perimeter & data)), reach))
    return found


def _cells_without(base: DumpCells, forbidden: Sequence[np.ndarray], data: np.ndarray) -> DumpCells:
    """Las celdas de ``base`` con las celdas de ``forbidden`` (máscaras de la ventana) sin poder rellenarse: ``M`` sin ellas y todo lo demás con dato fuera de ``M``, semilla del pie (A1)."""
    allowed = np.ones(base.perimeter.shape, dtype=bool)
    for mask in forbidden:
        allowed &= ~mask
    fill = base.reach & allowed & data
    return DumpCells(base.window, base.grid, base.shape, base.perimeter, base.reach, _readonly(fill), _readonly(~fill & data), _readonly(base.reach & data & ~allowed))


def _zone_place(base: DumpCells, restriction: _Restriction, data: np.ndarray) -> tuple[Point, Point]:
    """El lugar de una zona (la celda de la zona más cercana a su centroide: la primera por filas si hay dos igual de cerca) y su centroide, absolutos: de sus celdas en el perímetro o, si no tiene
    ninguna (solo está en el derrame), de sus celdas en el derrame."""
    mask = restriction.forbidden & (base.perimeter if restriction.perimeter_cells else base.reach) & data
    rows, cols = np.nonzero(mask)
    nearest = int(np.argmin((cols - cols.mean()) ** 2 + (rows - rows.mean()) ** 2))
    grid = base.grid
    place = (float(grid.west + (cols[nearest] + 0.5) * grid.dx), float(grid.north - (rows[nearest] + 0.5) * grid.dy))
    centroid = base.centre(mask)
    assert centroid is not None
    return place, centroid


def _lost_units(job: DumpJob, points: tuple[CapacityPoint, ...] | None, limit: int) -> Generator[None, None, LostCapacity]:
    """Las unidades de :func:`lost_capacity_steps`: las restricciones con celdas en el destino, la capacidad sin ellas y con todas y, de cada zona medida, la de las demás y la de ella sola."""
    spec = job.spec
    data_whole = np.isfinite(job.support)
    base = dump_cells(job.perimeters, job.grid, spill_m=spec.spill_m, fill_allowed=np.ones(job.grid.shape, dtype=bool), data=data_whole)
    data = data_whole[base.window]
    yield None
    found = _restrictions(job, base, data)
    yield None
    evaluations = 0
    way = Metric(spec.metric)

    def capacity(active: Sequence[int], what: str) -> Generator[None, None, float]:
        """La capacidad máxima (m³) del destino con solo las restricciones ``active`` (índices de ``found``): una envolvente y su curva."""
        nonlocal evaluations
        cells = _cells_without(base, [found[i].forbidden for i in active], data)
        if not cells.seeds.any():
            raise ValueError(f"el destino «{spec.code}» no tiene semillas del pie {what} (todo lo que tiene dato es relleno): no hay envolvente con la que compararlo")
        _check(cells, job.support, job.profile, way)
        envelope = yield from _envelope_units(cells, job.support, job.profile, way, f"{spec.name} (destino)")
        curve = yield from _capacity_units(envelope, spec.max_crown_m, job.min_thickness_m, "")
        evaluations += 1
        return capacity_of(curve)

    everyone = tuple(range(len(found)))
    restricted = capacity_of(points) if points is not None else None
    if not found:
        free = restricted if restricted is not None else (yield from capacity((), "del destino"))
        return LostCapacity(free, free, 0.0, 0.0, (), 0, (), evaluations)
    unrestricted = yield from capacity((), "sin las restricciones")
    if restricted is None:
        restricted = yield from capacity(everyone, "con las restricciones")
    lost = max(0.0, unrestricted - restricted)
    union = np.zeros(base.perimeter.shape, dtype=bool)
    for item in found:
        union |= item.forbidden
    lost_area = float(np.count_nonzero(union & base.perimeter & data)) * base.grid.cell_area
    ranking = sorted(everyone, key=lambda i: (-found[i].perimeter_cells, -found[i].reach_cells, i))
    measured = sorted(ranking[:limit])
    zones: list[LostByZone] = []
    findings: list[DumpFinding] = []
    for i in measured:
        item = found[i]
        if len(found) == 1:  # con una sola zona, lo que quita sola, de más y el total son lo mismo
            alone = marginal = lost
        else:
            without = yield from capacity(tuple(j for j in everyone if j != i), "sin una zona")
            only = yield from capacity((i,), "con una sola zona")
            marginal, alone = max(0.0, without - restricted), max(0.0, unrestricted - only)
        area = item.perimeter_cells * base.grid.cell_area
        place, centroid = _zone_place(base, item, data)
        zones.append(LostByZone(item.code, area, alone, marginal, place, centroid))
        findings.append(DumpFinding(FindingCode.LOST_ZONE.value, spec.code, place=place, area_m2=area, volume_m3=marginal, value=area,
                                    values={"dump": spec.name, "zone": item.code, "value": round(area, 3), "place": _place_text(place), "alone": round(alone, 3), "marginal": round(marginal, 3)}))
    if len(found) > len(measured):
        findings.append(DumpFinding(FindingCode.LOST_ZONES_CAPPED.value, spec.code, value=float(len(found)), limit=float(limit),
                                    values={"dump": spec.name, "value": len(found), "limit": limit, "total": round(lost, 3)}))
    return LostCapacity(unrestricted, restricted, lost, lost_area, tuple(zones), len(found), tuple(findings), evaluations)


def lost_capacity_steps(job: DumpJob, *, curve: Sequence[CapacityPoint] | None = None, max_zones: int = MAX_MEASURED_ZONES, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """**A5** (RF-031-07, CE-031-05, H-14): lo que las restricciones de la 012 le quitan al destino de ``job`` (:class:`~design.dump_model.DumpJob`), como un :class:`LostCapacity`, por pasos de ``budget_s`` como
    mucho: el último ``Progress`` (fase «lost») lo lleva en ``result``. Las restricciones son las zonas «sin relleno» del trabajo (cada una con su código), los intocables (``intocables``) y lo que queda
    fuera del relleno admitido (``fuera_relleno_admitido``) con alguna celda en el perímetro o en su derrame; el destino ya **no rellena** en ellas (``allowed_cells``: son semillas del pie, T05) y se
    miden: el **área de perímetro** de cada una (m²), su **lugar** y la **capacidad** que se pierde (m³) —la curva sin restricciones menos la curva con ellas, **a la misma coronación máxima**
    (``spec.max_crown_m``; sin ella, la cima de cada una)—, **total** y **por zona** en las dos lecturas de H-14, que no suman (``marginal_m3`` y ``alone_m3``).

    ``curve`` es la curva de capacidad del propio destino (con todas las restricciones, de un solo periodo: la que ya calculó quien llama con :func:`capacity_curve_steps`): con ella no se vuelve a calcular
    la envolvente de todas las restricciones. ``max_zones`` es el tope de zonas medidas una a una (:data:`MAX_MEASURED_ZONES`): con más, se miden las de más área, la pérdida total las incluye todas y se
    avisa. Cuesta una envolvente por escenario: sin restricciones, todas y, de cada zona medida (si hay más de una), todas menos ella y solo ella. Un trabajo que no es un ``DumpJob``, una curva que no es una tupla
    de ``CapacityPoint`` de un solo periodo, un tope que no es un entero ≥ 1, un destino cuyos datos terminan en el perímetro (sin semillas del pie sin las restricciones: nada con que compararlo) o una
    zona con el código de los intocables o del relleno admitido son errores del programa (``TypeError``, ``ValueError``): la preparación rechaza antes. Nada se modifica."""
    if not isinstance(job, DumpJob):
        raise TypeError(f"la capacidad perdida de un destino sale de un DumpJob, no de {job!r}")
    if isinstance(max_zones, bool) or not isinstance(max_zones, (int, np.integer)):
        raise TypeError(f"el tope de zonas medidas es un entero, no {max_zones!r}")
    if max_zones < 1:
        raise ValueError(f"el tope de zonas medidas es un entero ≥ 1, no {max_zones!r}")
    points: tuple[CapacityPoint, ...] | None = None
    if curve is not None:
        points = tuple(curve)
        for point in points:
            if not isinstance(point, CapacityPoint):
                raise TypeError(f"la curva de capacidad es una tupla de CapacityPoint, no de {point!r}")
        if len({point.period for point in points}) > 1:
            raise ValueError("la capacidad perdida es de una curva de un solo periodo (una escombrera exterior): la de un relleno de hueco lleva varios")
    return pace_progress(_lost_units(job, points, int(max_zones)), budget_s, phase="lost", running="Midiendo lo que las restricciones le quitan al destino…", finished="Capacidad perdida del destino medida")


def compute_lost_capacity(job: DumpJob, *, curve: Sequence[CapacityPoint] | None = None, max_zones: int = MAX_MEASURED_ZONES) -> LostCapacity:
    """:func:`lost_capacity_steps` de una vez (sin ceder el hilo): para las pruebas y para quien compone otros pasos con el suyo."""
    last: Progress | None = None
    for last in lost_capacity_steps(job, curve=curve, max_zones=max_zones):
        pass
    assert last is not None and isinstance(last.result, LostCapacity)
    return last.result
