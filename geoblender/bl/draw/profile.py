# SPDX-License-Identifier: GPL-3.0-or-later
"""El alzado 2D de un perfil de superficies (spec 028, T08 y T10; HU-028-1; RF-028-09, RF-028-04, RF-028-11; CE-028-02; plan 028
§5.1, §5.5 y S-2; UI-07, UI-11, UI-12, UI-30, UI-31).

El alzado se dibuja **en píxeles** (``POST_PIXEL``) en la región de **una** Vista 3D, la segunda área de «Geoblender · Diseño y
perfil», **sin objetos en la escena** (S-2): ni geometría en el ``.blend``, ni float32 de coordenadas de mundo (la abscisa y la cota
llegan en float64 y solo los píxeles finales son ``float``). La abscisa es la longitud en planta a lo largo de la traza
(``gis.profiles.Stations.s``): **nada se proyecta sobre Este o Norte**, así que una traza a −81° mide en el alzado su longitud real
(CE-028-02).

- :func:`build` es la **geometría pura** (sin ``gpu`` ni ``blf``; ``measure`` da el ancho de un texto): del :class:`Profile`, el
  tamaño de la región, lo que tapan las regiones que la solapan (``insets``), el encuadre (``frame``; por defecto, todo el perfil)
  y la exageración vertical (H = V por defecto), el :class:`Elevation` con su :class:`Mapping` (de abscisa y cota a píxeles y
  vuelta), los ejes con sus marcas y sus rótulos en m con dos decimales y coma (``core.magnitudes``, UI-07), cada superficie con
  **su trazo** (continuo, discontinuo, punteado, de trazo y punto, de trazo largo) y su color, partida en sus huecos (RF-028-04:
  nunca se une a través de ellos) y con **su nombre al final de su línea** (UI-31), y una leyenda con la exageración rotulada.
  Lo que se pinta son ``bl.draw.dh_overlay.Box``, ``Lines`` y ``Text``.
- **El cursor** (T10; RF-028-11): :func:`probe_at` pasa un píxel de la región a su abscisa con la inversa del :class:`Mapping` y de ella
  a X, Y y las cotas con ``gis.profiles.probe`` (lógica pura); :func:`cursor_items` es lo que se pinta de él (una línea vertical, una
  marca en cada cota con su color y un cuadro con la abscisa, X e Y y la cota de cada superficie, «sin dato» en un hueco, UI-07).
  :func:`hover` lo pone o lo quita. **Nunca entra en lo construido** (``Elevation.items``) **ni en el perfil**: se pinta encima, aparte,
  así que nada de lo que se guarde o se exporte puede llevarlo (RF-028-11).
- :func:`show` pone el perfil en un área (y el manejador, uno solo), :func:`hide` lo quita; :func:`paint_region` pinta solo en el
  área elegida (lo que Blender llama en cada Vista 3D) y guarda lo construido mientras no cambien la región, la escala o el idioma.
  :func:`unregister` (desde ``bl.draw.unregister``) lo quita al desactivar Geoblender (principio 8). Un error al dibujar se
  registra una vez y deja de dibujar: nunca una traza por fotograma.

No se importa al registrar: lo importa la orden que abre el alzado (T09).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import blf
import bpy
import numpy as np

from ...core import magnitudes
from ...core.appearance.catalog import PALETTE
from ...core.i18n import format_number, language, tr
from . import dh_overlay
from .dh_overlay import Box, Lines, Text

if TYPE_CHECKING:
    from ...gis.profiles import Probe, Profile

__all__ = [
    "BACKGROUND_HEX", "DASHES", "FONT_PX", "ROW_PX", "STROKES", "Curve", "Elevation", "Mapping", "build", "cursor", "cursor_items",
    "cursor_texts", "dash_segments", "drawing", "hex_of", "hide", "hover", "nice_ticks", "overlap_insets", "paint_region", "probe_at",
    "register", "show", "shown", "unregister",
]

LOGGER = logging.getLogger("geoblender.bl.draw")

Color = tuple[float, float, float, float]
Rect = tuple[float, float, float, float]

FONT_ID = dh_overlay.FONT_ID
FONT_PX = dh_overlay.FONT_PX
"""El tamaño de los textos, en px a la escala 1 (el de ``dh_overlay.paint``)."""
ROW_PX = 18.0
"""El alto de una fila de texto (la leyenda, los rótulos de las líneas y los de las abscisas)."""
PAD_PX = 6.0
"""El margen entre bloques (los bordes de la región, la leyenda, los rótulos)."""
TICK_PX = 4.0
"""Lo que sale una marca de su eje."""
LABEL_GAP_PX = 6.0
"""Lo que separa el nombre de una superficie del final de su línea."""
SAMPLE_PX = 28.0
"""El largo de la muestra del trazo en la leyenda."""
CURVE_PX = 2.0
AXIS_PX = 1.0
TICK_GAP_PX = 14.0
"""Lo que queda como mínimo entre dos rótulos de abscisa."""
ELEVATION_GAP_ROWS = 1.5
"""La separación mínima entre dos marcas de cota, en filas."""
Z_PAD = 0.05
"""Lo que se deja arriba y abajo de las cotas, en parte de su recorrido."""

BACKGROUND_HEX = "#1A1A1A"
"""El fondo del alzado: tapa la escena de su área (el área es del alzado, S-2), con 3:1 o más frente a cada color de
:data:`~core.appearance.catalog.PALETTE` (UI-30)."""
BACKGROUND: Color = (26 / 255.0, 26 / 255.0, 26 / 255.0, 1.0)
PANEL: Color = (0.16, 0.16, 0.16, 1.0)
AXIS_COLOR: Color = (0.75, 0.75, 0.75, 1.0)
GRID_COLOR: Color = (1.0, 1.0, 1.0, 0.10)
TEXT_COLOR: Color = (0.95, 0.95, 0.95, 1.0)
CURSOR_COLOR: Color = (1.0, 1.0, 1.0, 0.55)
"""La línea vertical del cursor (RF-028-11)."""

STROKES: tuple[str, ...] = ("solid", "dashed", "dotted", "dash_dot", "long_dash")
"""Los trazos de las superficies, por su orden en el perfil (UI-31: no solo el color)."""
DASHES: dict[str, tuple[float, ...] | None] = {
    "solid": None, "dashed": (12.0, 6.0), "dotted": (2.0, 5.0), "dash_dot": (12.0, 5.0, 2.0, 5.0), "long_dash": (26.0, 8.0),
}
"""Lo que pinta y lo que deja cada trazo, alternos, en px a la escala 1."""
_NICE = (1.0, 2.0, 5.0)
_MIN_STEP_M = 0.01


def _rgba(color: str) -> Color:
    return (int(color[1:3], 16) / 255.0, int(color[3:5], 16) / 255.0, int(color[5:7], 16) / 255.0, 1.0)


def hex_of(color: Color) -> str:
    """El color RGBA (0 a 1) como «#RRGGBB»."""
    return "#{:02X}{:02X}{:02X}".format(*(round(part * 255.0) for part in color[:3]))


# --- La geometría (pura) ------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Mapping:
    """De abscisa ``s`` y cota ``z`` (m, float64) a píxeles de la región: el punto ``(sc, zc)`` cae en ``(cx, cy)`` y ``k`` px son
    un metro de abscisa; uno de cota son ``k · exaggeration`` (H = V con 1)."""

    sc: float
    zc: float
    cx: float
    cy: float
    k: float
    exaggeration: float

    def to_px(self, s: Any, z: Any) -> tuple[Any, Any]:
        """Los píxeles ``(x, y)`` de ``(s, z)`` (números o arrays)."""
        s_arr, z_arr = np.asarray(s, dtype=np.float64), np.asarray(z, dtype=np.float64)
        return self.cx + (s_arr - self.sc) * self.k, self.cy + (z_arr - self.zc) * (self.k * self.exaggeration)

    def from_px(self, x: Any, y: Any) -> tuple[Any, Any]:
        """La abscisa y la cota ``(s, z)`` de los píxeles ``(x, y)``: lo que mide quien lee el alzado."""
        x_arr, y_arr = np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)
        return self.sc + (x_arr - self.cx) / self.k, self.zc + (y_arr - self.cy) / (self.k * self.exaggeration)


@dataclass(frozen=True, eq=False)
class Curve:
    """Una superficie del alzado: su ``name``, su trazo (:data:`STROKES`) y su color, sus tramos con dato en píxeles (``runs``:
    un array ``(n, 2)`` por racha de estaciones con cota; un hueco parte la línea) y el rótulo con su nombre al final de su línea
    (``None`` sin ningún dato)."""

    name: str
    stroke: str
    color: Color
    runs: tuple[np.ndarray, ...]
    label: Text | None


@dataclass(frozen=True, eq=False)
class Elevation:
    """El alzado construido: su :class:`Mapping`, el rectángulo de las curvas (``plot``: x0, y0, x1, y1 en px), las curvas, las
    marcas de los ejes (``(valor en m, rótulo)``) y lo que se pinta, de debajo arriba (``items``)."""

    mapping: Mapping
    plot: Rect
    curves: tuple[Curve, ...]
    chainage_ticks: tuple[tuple[float, str], ...]
    elevation_ticks: tuple[tuple[float, str], ...]
    items: tuple[Any, ...]


def _positive(name: str, value: float) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} es positiva y finita, no {value!r}")
    return number


def overlap_insets(window: Sequence[float], others: Sequence[Sequence[float]]) -> Rect:
    """Lo que tapan de la región ``window`` (``x, y, ancho, alto`` en px de la ventana) las regiones ``others`` que la solapan
    (la cabecera, las herramientas, la barra lateral con «solapar regiones»), como márgenes ``(izquierda, abajo, derecha,
    arriba)``. Una banda más ancha que alta (en parte de la región) tapa arriba o abajo; si no, a un lado."""
    wx0, wy0 = float(window[0]), float(window[1])
    wx1, wy1 = wx0 + float(window[2]), wy0 + float(window[3])
    left = bottom = right = top = 0.0
    for x, y, w, h in others:
        ox0, oy0 = float(x), float(y)
        ox1, oy1 = ox0 + float(w), oy0 + float(h)
        across, along = min(wx1, ox1) - max(wx0, ox0), min(wy1, oy1) - max(wy0, oy0)
        if across <= 0.0 or along <= 0.0:
            continue
        if across / (wx1 - wx0) >= along / (wy1 - wy0):
            if (oy0 + oy1) > (wy0 + wy1):
                top = max(top, wy1 - max(oy0, wy0))
            else:
                bottom = max(bottom, min(oy1, wy1) - wy0)
        elif (ox0 + ox1) > (wx0 + wx1):
            right = max(right, wx1 - max(ox0, wx0))
        else:
            left = max(left, min(ox1, wx1) - wx0)
    return (left, bottom, right, top)


def nice_ticks(lo: float, hi: float, px_per_m: float, fits: Callable[[float, list[float]], bool]) -> tuple[float, list[float]]:
    """El paso más fino de la serie 1, 2, 5 × 10ⁿ m (≥ 0,01 m) cuyas marcas de ``lo`` a ``hi`` caben (``fits(paso en px,
    valores)``), y sus valores (múltiplos exactos del paso)."""
    span = max(hi - lo, _MIN_STEP_M)
    power = math.floor(math.log10(max(span / 200.0, _MIN_STEP_M)))
    step, values = 0.0, []
    for _ in range(60):
        for nice in _NICE:
            step = max(nice * 10.0**power, _MIN_STEP_M)
            first, last = math.ceil(lo / step - 1e-9), math.floor(hi / step + 1e-9)
            values = [index * step + 0.0 for index in range(first, last + 1)]
            if fits(step * px_per_m, values):
                return step, values
        power += 1
    return step, values


def dash_segments(points: np.ndarray, pattern: Sequence[float] | None) -> np.ndarray:
    """Los segmentos ``(2k, 2)`` px que pintan la polilínea ``points`` (``(n, 2)``) con ``pattern`` (lo que pinta y lo que deja,
    alternos; ``None``: continua). El trazo sigue de un tramo al siguiente sin empezar de nuevo en cada vértice."""
    if len(points) < 2:
        return np.empty((0, 2), dtype=np.float64)
    if pattern is None:
        return np.repeat(points, 2, axis=0)[1:-1].copy()
    pieces: list[np.ndarray] = []
    index, left = 0, float(pattern[0])
    for a, b in zip(points[:-1], points[1:], strict=True):
        length = float(np.hypot(*(b - a)))
        done = 0.0
        while length - done > 1e-9:
            step = min(left, length - done)
            if index % 2 == 0:
                pieces += [a + (b - a) * (done / length), a + (b - a) * ((done + step) / length)]
            done += step
            left -= step
            if left <= 1e-9:
                index = (index + 1) % len(pattern)
                left = float(pattern[index])
    return np.array(pieces, dtype=np.float64) if pieces else np.empty((0, 2), dtype=np.float64)


def _runs(values: np.ndarray) -> list[tuple[int, int]]:
    """Las rachas ``[a, b)`` de valores finitos de ``values``."""
    finite = np.isfinite(values)
    edges = np.diff(np.concatenate([[0], finite.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(edges == 1).tolist(), np.flatnonzero(edges == -1).tolist(), strict=True))


def _exaggeration_text(exaggeration: float) -> str:
    if exaggeration == 1.0:
        return tr("H = V (no vertical exaggeration)")
    return tr("Vertical exaggeration ×{factor}", factor=format_number(exaggeration, 1))


def _frame(profile: Profile, frame: Sequence[float] | None) -> tuple[float, float, float, float, bool]:
    """El encuadre ``(s0, s1, z_bot, z_top)`` y si hay alguna cota: el pedido o, sin él, de la primera a la última estación y de la
    cota más baja a la más alta."""
    z = np.asarray(profile.z, dtype=np.float64)
    finite = z[np.isfinite(z)]
    has_data = bool(finite.size)
    if frame is not None:
        s0, s1, z_bot, z_top = (float(value) for value in frame)
        if not all(math.isfinite(value) for value in (s0, s1, z_bot, z_top)) or s1 <= s0 or z_top < z_bot:
            raise ValueError(f"el encuadre es (s0, s1, z_bot, z_top) finito con s1 > s0 y z_top ≥ z_bot, no {tuple(frame)!r}")
        return s0, s1, z_bot, z_top, has_data
    s = np.asarray(profile.stations.s, dtype=np.float64)
    s0, s1 = float(s[0]), float(s[-1])
    if not s1 > s0:
        raise ValueError(f"el perfil necesita abscisas crecientes, no de {s0!r} a {s1!r}")
    if not has_data:
        return s0, s1, 0.0, 0.0, False
    return s0, s1, float(finite.min()), float(finite.max()), True


def build(profile: Profile, size: Sequence[float], *, measure: Callable[[str], float], exaggeration: float = 1.0,
          scale: float = 1.0, insets: Sequence[float] = (0.0, 0.0, 0.0, 0.0),
          frame: Sequence[float] | None = None, note: str = "") -> Elevation:
    """El alzado de ``profile`` en una región de ``size`` (ancho, alto) px, sin la parte que tapan otras regiones (``insets``:
    izquierda, abajo, derecha, arriba), a la escala de la interfaz ``scale`` y con la exageración vertical ``exaggeration`` (1:
    H = V). ``measure`` da el ancho en px de un texto a esa escala. ``frame`` (``s0, s1, z_bot, z_top``) es el encuadre; sin él, el
    perfil entero. ``note``, si lo hay, va en la primera fila de la leyenda (el perfil sin guardar de la herramienta, UI-14; T09). Solo usa las abscisas y las cotas del perfil (nunca X ni Y) y no lo modifica. Una exageración, una escala o un
    encuadre imposibles, ``ValueError``."""
    e = _positive("la exageración vertical", exaggeration)
    scale = _positive("la escala de la interfaz", scale)
    width, height = float(size[0]), float(size[1])
    inner = (float(insets[0]), float(insets[1]), width - float(insets[2]), height - float(insets[3]))
    s0, s1, z_bot, z_top, has_data = _frame(profile, frame)
    row, pad, tick, font = ROW_PX * scale, PAD_PX * scale, TICK_PX * scale, FONT_PX * scale
    baseline = (row - font) / 2.0 + 2.0 * scale
    names = tuple(profile.names)
    colors = tuple(_rgba(PALETTE[index % len(PALETTE)]) for index in range(len(names)))
    strokes = tuple(STROKES[index % len(STROKES)] for index in range(len(names)))

    # Los márgenes: la leyenda (con la exageración) y el título de las cotas arriba; las abscisas y su título abajo; las cotas a la
    # izquierda; los nombres de las superficies a la derecha.
    exaggeration_text = _exaggeration_text(e)
    sample, gap = SAMPLE_PX * scale, LABEL_GAP_PX * scale
    heads = (note, exaggeration_text) if note else (exaggeration_text,)
    legend_w = max([measure(text) for text in heads] + [sample + gap + measure(name) for name in names])
    legend_h = (len(heads) + len(names)) * row
    z_span = max(z_top - z_bot, 0.0)
    z_lo, z_hi = z_bot - z_span - 1.0, z_top + z_span + 1.0
    left = (max(measure(magnitudes.format("length", value)) for value in (z_lo, z_hi)) + tick + 2.0 * pad
            if has_data else tick + 2.0 * pad)
    right = max(measure(name) for name in names) + gap + pad if names else pad
    bottom = tick + 2.0 * row + pad
    top = max(legend_h, row) + 2.0 * pad
    px0, py0 = inner[0] + left, inner[1] + bottom
    px1, py1 = max(inner[2] - right, px0 + 1.0), max(inner[3] - top, py0 + 1.0)
    plot = (px0, py0, px1, py1)

    # El encuadre: H = V (por la exageración), centrado, con algo de aire arriba y abajo.
    margin = Z_PAD * max(z_span, 1.0)
    k = (px1 - px0) / (s1 - s0)
    if has_data:
        k = min(k, (py1 - py0) / (e * (z_span + 2.0 * margin)))
    mapping = Mapping((s0 + s1) / 2.0, (z_bot + z_top) / 2.0 if has_data else 0.0, (px0 + px1) / 2.0, (py0 + py1) / 2.0, k, e)
    vis_s0, vis_z0 = mapping.from_px(px0, py0)
    vis_s1, vis_z1 = mapping.from_px(px1, py1)

    items: list[Any] = [Box(0.0, 0.0, width, height, BACKGROUND)]
    grid: list[tuple[float, float]] = []
    marks: list[tuple[float, float]] = []
    texts: list[Text] = []

    # Las abscisas: un rótulo centrado bajo cada marca, sin pisarse ni salir de la región.
    def chainage_fits(step_px: float, values: list[float]) -> bool:
        widest = max((measure(magnitudes.format("length", value)) for value in values), default=0.0)
        return step_px >= widest + TICK_GAP_PX * scale

    _step, values = nice_ticks(float(vis_s0), float(vis_s1), k, chainage_fits)
    chainage: list[tuple[float, str]] = []
    for value in values:
        x = float(mapping.to_px(value, 0.0)[0])
        text = magnitudes.format("length", value)
        w = measure(text)
        if x - w / 2.0 < inner[0] or x + w / 2.0 > inner[2]:
            continue
        chainage.append((value, text))
        grid += [(x, py0), (x, py1)]
        marks += [(x, py0), (x, py0 - tick)]
        texts.append(Text(x - w / 2.0, py0 - tick - row + baseline, text, TEXT_COLOR))

    # Las cotas: un rótulo a la izquierda de cada marca, a fila y media como poco.
    elevation: list[tuple[float, str]] = []
    if has_data:
        _step, values = nice_ticks(float(vis_z0), float(vis_z1), k * e,
                                   lambda step_px, _values: step_px >= ELEVATION_GAP_ROWS * row)
        for value in values:
            y = float(mapping.to_px(0.0, value)[1])
            text = magnitudes.format("length", value)
            w = measure(text)
            x = px0 - tick - pad - w
            if x < inner[0]:
                continue
            elevation.append((value, text))
            grid += [(px0, y), (px1, y)]
            marks += [(px0, y), (px0 - tick, y)]
            texts.append(Text(x, y - font * 0.35, text, TEXT_COLOR))
    if grid:
        items.append(Lines(np.array(grid, dtype=np.float64), GRID_COLOR, AXIS_PX * scale))
    axes = [(px0, py0), (px1, py0), (px0, py0), (px0, py1), *marks]
    items.append(Lines(np.array(axes, dtype=np.float64), AXIS_COLOR, AXIS_PX * scale))
    title = tr("Chainage")
    texts.append(Text((px0 + px1 - measure(title)) / 2.0, py0 - tick - 2.0 * row + baseline, title, TEXT_COLOR))
    title = tr("Elevation")
    texts.append(Text(inner[0] + pad, inner[3] - pad - row + baseline, title, TEXT_COLOR))
    items.extend(texts)

    # Las superficies: sus tramos con dato (un hueco parte la línea), su trazo y su nombre al final.
    s = np.asarray(profile.stations.s, dtype=np.float64)
    runs_by: list[tuple[np.ndarray, ...]] = []
    for row_index in range(len(names)):
        z = np.asarray(profile.z[row_index], dtype=np.float64)
        runs = []
        for a, b in _runs(z):
            x, y = mapping.to_px(s[a:b], z[a:b])
            runs.append(np.column_stack((x, y)))
        runs_by.append(tuple(runs))
        pattern = DASHES[strokes[row_index]]
        dashes = None if pattern is None else tuple(part * scale for part in pattern)
        segments = [dash_segments(run, dashes) for run in runs]
        segments = [piece for piece in segments if len(piece)]
        if segments:
            items.append(Lines(np.vstack(segments), colors[row_index], CURVE_PX * scale))
        elif len(runs):  # una sola estación con cota: una marca corta, para que se vea
            point = runs[0][0]
            items.append(Lines(np.array([point - (tick, 0.0), point + (tick, 0.0)]), colors[row_index], CURVE_PX * scale))
    ends = sorted(((float(runs[-1][-1][1]), index) for index, runs in enumerate(runs_by) if runs), reverse=True)
    placed: dict[int, float] = {}
    lowest = inner[1] + pad
    for y, index in ends:
        spot = y - font * 0.35
        above = [placed[other] for other in placed]
        if above:
            spot = min(spot, min(above) - row)
        placed[index] = max(spot, lowest)
    curves: list[Curve] = []
    for index, name in enumerate(names):
        runs = runs_by[index]
        label = None
        if runs:
            label = Text(float(runs[-1][-1][0]) + gap, placed[index], name, colors[index])
            items.append(label)
        curves.append(Curve(name, strokes[index], colors[index], runs, label))
    if not has_data:
        note = tr("No data")
        items.append(Text((px0 + px1 - measure(note)) / 2.0, (py0 + py1) / 2.0, note, TEXT_COLOR))

    # La leyenda, arriba a la derecha: la exageración y una fila por superficie con la muestra de su trazo.
    lx1, ly1 = inner[2] - pad, inner[3] - pad
    lx0 = max(lx1 - legend_w, inner[0] + pad)
    items.append(Box(lx0 - pad / 2.0, ly1 - legend_h - pad / 2.0, lx1 + pad / 2.0, ly1 + pad / 2.0, PANEL))
    for index, text in enumerate(heads):
        items.append(Text(lx0, ly1 - (index + 1) * row + baseline, text, TEXT_COLOR))
    for index, name in enumerate(names):
        low = ly1 - (index + 1 + len(heads)) * row
        middle = low + row / 2.0
        pattern = DASHES[strokes[index]]
        dashes = None if pattern is None else tuple(part * scale for part in pattern)
        piece = dash_segments(np.array([(lx0, middle), (lx0 + sample, middle)], dtype=np.float64), dashes)
        items.append(Lines(piece, colors[index], CURVE_PX * scale))
        items.append(Text(lx0 + sample + gap, low + baseline, name, TEXT_COLOR))
    return Elevation(mapping, plot, tuple(curves), tuple(chainage), tuple(elevation), tuple(items))


# --- El cursor (pura; T10, RF-028-11) ---------------------------------------------------------------------------------------


def probe_at(elevation: Elevation, profile: Profile, x: float, y: float) -> Probe | None:
    """Lo que dice el cursor en el píxel ``(x, y)`` de la región del alzado ``elevation`` de ``profile``: la abscisa con la inversa de
    su :class:`Mapping` (``from_px``) y, de ella, X, Y y las cotas (``gis.profiles.probe``). ``None`` fuera del rectángulo de las curvas
    o de las abscisas del perfil. No modifica nada."""
    from ...gis.profiles import probe

    left, bottom, right, top = elevation.plot
    if not (math.isfinite(x) and math.isfinite(y) and left <= x <= right and bottom <= y <= top):
        return None
    return probe(profile, float(elevation.mapping.from_px(x, y)[0]))


def cursor_texts(found: Probe) -> tuple[str, ...]:
    """Las filas del cuadro del cursor (UI-07, ``core.magnitudes``): «Abscisa 120,00 m», «X … m · Y … m» y «<superficie>: 412,35 m» por
    superficie («sin dato» en un hueco)."""
    rows = [tr("Chainage {value}", value=magnitudes.format("length", found.s)),
            tr("X {x} · Y {y}", x=magnitudes.format("coordinate", found.x), y=magnitudes.format("coordinate", found.y))]
    for name, z in zip(found.names, found.z, strict=True):
        value = magnitudes.format("length", z) if math.isfinite(z) else tr("no data")
        rows.append(tr("{name}: {value}", name=name, value=value))
    return tuple(rows)


def cursor_items(elevation: Elevation, found: Probe, *, measure: Callable[[str], float], scale: float = 1.0) -> tuple[Any, ...]:
    """Lo que se pinta del cursor **encima** del alzado, aparte de ``elevation.items`` (que no cambia): una línea vertical por su abscisa
    en el rectángulo de las curvas, una cruz en cada cota con dato con el color de su superficie y, arriba, un cuadro con
    :func:`cursor_texts` junto a la línea (a la derecha o, si no cabe, a la izquierda), dentro del rectángulo de las curvas."""
    scale = _positive("la escala de la interfaz", scale)
    left, bottom, right, top = elevation.plot
    row, pad, tick, gap = ROW_PX * scale, PAD_PX * scale, TICK_PX * scale, LABEL_GAP_PX * scale
    baseline = (row - FONT_PX * scale) / 2.0 + 2.0 * scale
    at = float(elevation.mapping.to_px(found.s, 0.0)[0])
    items: list[Any] = [Lines(np.array([(at, bottom), (at, top)], dtype=np.float64), CURSOR_COLOR, AXIS_PX * scale)]
    for curve, z in zip(elevation.curves, found.z, strict=True):
        if math.isfinite(z):
            y = float(elevation.mapping.to_px(found.s, z)[1])
            cross = np.array([(at - tick, y), (at + tick, y), (at, y - tick), (at, y + tick)], dtype=np.float64)
            items.append(Lines(cross, curve.color, CURVE_PX * scale))
    texts = cursor_texts(found)
    width, height = max(measure(text) for text in texts), len(texts) * row
    start = at + gap
    if start + width + pad > right:
        start = at - gap - width
    start = max(start, left + pad)
    high = top - pad
    items.append(Box(start - pad / 2.0, high - height - pad / 2.0, start + width + pad / 2.0, high + pad / 2.0, PANEL))
    items.extend(Text(start, high - (index + 1) * row + baseline, text, TEXT_COLOR) for index, text in enumerate(texts))
    return tuple(items)


# --- El dibujo (``gpu`` y ``blf``) ------------------------------------------------------------------------------------------


class _State:
    """Lo de la sesión (no se guarda en el ``.blend``): el manejador, el perfil, el área y lo construido."""

    def __init__(self) -> None:
        self.handle: Any = None
        self.profile: Profile | None = None
        self.area = 0
        self.exaggeration = 1.0
        self.frame: tuple[float, ...] | None = None
        self.note = ""
        self.serial = 0
        self.key: tuple[Any, ...] | None = None
        self.built: Elevation | None = None
        self.cursor: Probe | None = None
        self.failed = False


_STATE = _State()


def drawing() -> bool:
    """Si el manejador de dibujo del alzado está puesto."""
    return _STATE.handle is not None


def shown() -> Profile | None:
    """El perfil que se dibuja; ``None`` si ninguno."""
    return _STATE.profile


def cursor() -> Probe | None:
    """Lo que dice el cursor sobre el alzado; ``None`` si no está sobre él."""
    return _STATE.cursor


def hover(point: Sequence[float] | None) -> Probe | None:
    """El cursor en el píxel ``point`` de la región del alzado (RF-028-11), con lo construido en el último redibujo (:func:`probe_at`);
    ``None`` (o fuera de las curvas, o sin alzado construido aún) lo quita. Redibuja su área si cambia. Devuelve lo que dice."""
    built, profile = _STATE.built, _STATE.profile
    found = None
    if point is not None and built is not None and profile is not None:
        found = probe_at(built, profile, float(point[0]), float(point[1]))
    if found is not None or _STATE.cursor is not None:
        _STATE.cursor = found
        if _STATE.area:
            _redraw(_STATE.area)
    return found


def _measure(text: str) -> float:
    return float(blf.dimensions(FONT_ID, text)[0])


def _redraw(pointer: int) -> None:
    """Pide redibujar el área de ``pointer`` en las ventanas abiertas (sin guardar el área: puede no existir ya)."""
    manager = getattr(bpy.context, "window_manager", None)
    for window in getattr(manager, "windows", ()):
        for area in getattr(window.screen, "areas", ()):
            if area.as_pointer() == pointer:
                area.tag_redraw()


def show(profile: Profile, area: Any, *, exaggeration: float = 1.0, frame: Sequence[float] | None = None, note: str = "") -> None:
    """Dibuja el alzado de ``profile`` en ``area`` (una Vista 3D: la segunda de «Diseño y perfil») con la exageración vertical
    ``exaggeration``, el encuadre ``frame`` (por defecto, el perfil entero) y ``note`` en la leyenda (:func:`build`); sustituye al
    que hubiera. Pone el manejador si no estaba. Una exageración que no es positiva y finita, ``ValueError`` sin cambiar nada."""
    e = _positive("la exageración vertical", exaggeration)
    framed = None if frame is None else tuple(float(value) for value in frame)
    _STATE.profile, _STATE.area, _STATE.exaggeration, _STATE.frame = profile, int(area.as_pointer()), e, framed
    _STATE.note = str(note)
    _STATE.serial += 1
    _STATE.key, _STATE.built, _STATE.failed, _STATE.cursor = None, None, False, None
    if _STATE.handle is None:
        _STATE.handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL")
    area.tag_redraw()


def hide() -> None:
    """Quita el alzado y su manejador (y redibuja su área). Ya quitado, nada."""
    handle, _STATE.handle = _STATE.handle, None
    if handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(handle, "WINDOW")
    pointer = _STATE.area
    _STATE.profile, _STATE.area, _STATE.frame, _STATE.key, _STATE.built, _STATE.note = None, 0, None, None, None, ""
    _STATE.cursor = None
    if handle is not None and pointer:
        try:
            _redraw(pointer)
        except Exception:  # noqa: BLE001 - quitarlo importa más que redibujar
            LOGGER.debug("No se pudo redibujar el área del alzado", exc_info=True)


def paint_region(area: Any, region: Any, *, scale: float) -> Elevation | None:
    """Pinta el alzado en ``region`` si es la de su área (``None``, y nada pintado, si no lo es o no hay perfil): lo que tapan
    las regiones que la solapan queda libre. Lo construido se guarda mientras no cambien el perfil, la región, la escala ni el
    idioma. El cursor, si lo hay, se pinta encima (:func:`cursor_items`), sin entrar en lo construido."""
    profile = _STATE.profile
    if profile is None or area is None or region is None or int(area.as_pointer()) != _STATE.area:
        return None
    size = (float(region.width), float(region.height))
    others = [(other.x, other.y, other.width, other.height) for other in getattr(area, "regions", ())
              if other.type != "WINDOW" and other.width > 1 and other.height > 1]
    insets = overlap_insets((region.x, region.y, region.width, region.height), others)
    key = (_STATE.serial, size, float(scale), insets, language())
    if _STATE.key != key or _STATE.built is None:
        blf.size(FONT_ID, FONT_PX * scale)
        _STATE.built = build(profile, size, measure=_measure, exaggeration=_STATE.exaggeration, scale=scale, insets=insets,
                             frame=_STATE.frame, note=_STATE.note)
        _STATE.key = key
    items: tuple[Any, ...] = _STATE.built.items
    if _STATE.cursor is not None:
        blf.size(FONT_ID, FONT_PX * scale)
        items = items + cursor_items(_STATE.built, _STATE.cursor, measure=_measure, scale=scale)
    dh_overlay.paint(items, size, scale=scale)
    return _STATE.built


def _draw() -> None:
    """El manejador ``POST_PIXEL`` de cada Vista 3D: el alzado, solo en su área."""
    if _STATE.failed or _STATE.profile is None:
        return
    try:
        context = bpy.context
        paint_region(context.area, context.region, scale=float(context.preferences.system.ui_scale))
    except Exception:  # una traza por fotograma no ayuda a nadie
        _STATE.failed = True
        LOGGER.exception("No se puede dibujar el alzado del perfil: deja de dibujarse")


def register() -> None:
    """Nada que poner: el manejador solo está mientras se ve un alzado."""
    _STATE.failed = False


def unregister() -> None:
    """Quita el alzado y su manejador (principio 8)."""
    hide()
