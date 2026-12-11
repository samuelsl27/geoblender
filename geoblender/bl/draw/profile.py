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
- **El encuadre** (T34, hallazgo 2 del H1): la abscisa va siempre de la primera a la última estación (de 0 a la longitud) a todo lo
  ancho, con un margen en píxeles; el sobrante, en vertical. La exageración la elige la persona a la vista entre :data:`EXAGGERATIONS`
  (H = V, ×2, ×5 y ×10) y «ajustada» (``None``: la mayor de la serie 1, 2, 5 × 10ⁿ con la que el perfil cabe entero en el alto, menor
  que 1 si sus cotas son muy dispares o muy grande si es llano); :func:`next_exaggeration`, la tecla ``V`` de la orden (T40). **Se
  dibuja siempre con la elegida y se rotula con ella** (T42, hallazgo 2 del H3: ni se comprime ni se exagera por su cuenta): si así no
  cabe en alto, se encuadra en el centro de sus cotas (o en la cota que pida ``centre``, dentro de las suyas), lo que se sale se
  recorta al rectángulo de las curvas, la leyenda lo dice y :func:`scroll` (Mayús+rueda o Ctrl+rueda sobre el alzado) lo sube y lo
  baja. Solo en la vista (D-9: ni el perfil ni lo guardado o exportado la llevan). La leyenda se pliega en columnas (y resume lo que no
  quepa) y los rótulos de las líneas se separan una fila o, si no caben cerca de su final, quedan solo en la leyenda: nada se sale ni se
  pisa (UI-28).
- **Legible a cualquier escala** (T43, hallazgo 3 del H3): el área del alzado tiene un alto mínimo en px de pantalla que crece con la
  escala (:func:`area_height`; la orden sube el borde con la planta, que conserva la mitad de la columna), las curvas tienen el suyo
  (:data:`PLOT_MIN_PX`: la leyenda se pliega antes y sus cabeceras van una tras otra en la misma fila), el eje de cotas lleva siempre dos
  rótulos como poco y la lectura del cursor se pone donde no tapa ninguna línea (o se pliega en columnas si no cabe en alto).
- **El cursor** (T10; RF-028-11): :func:`probe_at` pasa un píxel de la región a su abscisa con la inversa del :class:`Mapping` y de ella
  a X, Y y las cotas con ``gis.profiles.probe`` (lógica pura); :func:`cursor_items` es lo que se pinta de él (una línea vertical, una
  marca en cada cota con su color y un cuadro con la abscisa, X e Y y la cota de cada superficie, «sin dato» en un hueco, UI-07).
  :func:`hover` lo pone o lo quita. **Nunca entra en lo construido** (``Elevation.items``) **ni en el perfil**: se pinta encima, aparte,
  así que nada de lo que se guarde o se exporte puede llevarlo (RF-028-11).
- **La traza en planta** (T41, hallazgo 1 del H3): :func:`plan_trace` proyecta en float64 sus vértices y la marca del cursor a píxeles
  de cada región con la matriz de la vista (lógica pura); la orden los pinta sin profundidad, así que la traza sale entera con
  cualquier encuadre, sin que la recorten ``clip_start`` ni ``clip_end`` ni la cota de sus vértices.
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
    "BACKGROUND_HEX", "DASHES", "EXAGGERATIONS", "FONT_PX", "PLAN_W_MIN", "ROW_PX", "STROKES", "Curve", "Elevation", "Mapping",
    "PlanTrace", "build", "cursor",
    "cursor_items", "cursor_texts", "dash_segments", "drawing", "exaggeration_text", "hex_of", "hide", "hover", "next_exaggeration",
    "nice_ticks", "overlap_insets", "paint_region", "plan_trace", "probe_at", "register", "scroll", "show", "shown", "unregister",
    "SCROLL_SHARE", "AREA_MIN_PX", "PLAN_SHARE_MIN", "PLOT_MIN_PX", "area_height",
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
SCROLL_SHARE = 0.25
"""Lo que sube o baja el alzado que no cabe en alto con cada paso de la rueda (:func:`scroll`), en parte de las cotas que se ven (T42)."""
LABEL_SHIFT_ROWS = 2.0
"""Lo más que se aparta un rótulo del final de su línea, en filas, para no pisar a otro (T34); si no cabe, solo en la leyenda."""
LEGEND_SHARE = 0.4
"""La parte del alto de la región que puede ocupar la leyenda; lo que no quepa, plegado en columnas, se resume (T34)."""
LABELS_SHARE = 0.3
"""La parte del ancho de la región que pueden ocupar los rótulos al final de las líneas (T34)."""
PLOT_MIN_PX = 100.0
"""El alto útil mínimo del rectángulo de las curvas, en px a la escala 1 (T43, hallazgo 3 del H3): unas cinco filas de texto, sitio para
varios rótulos de cota y para la lectura del cursor con dos superficies. La leyenda no se lo quita (se pliega antes) y el área del alzado
crece para tenerlo (:data:`AREA_MIN_PX`)."""
AREA_MIN_PX = 280.0
"""El alto mínimo del área del alzado de «Diseño y perfil», en px a la escala 1 (× la escala de la interfaz; T43): con sus dos cabeceras,
la leyenda y el eje de abscisas deja :data:`PLOT_MIN_PX` a las curvas. A 1,0 el reparto del generador (el 35 % de la columna) ya lo da."""
PLAN_SHARE_MIN = 0.5
"""Lo que conserva como poco la vista en planta de la columna que comparte con el alzado (T43): sigue siendo la vista de trabajo."""
HEAD_GAP_PX = 18.0
"""Lo que separa dos cabeceras de la leyenda en la misma fila (la nota, la exageración, el aviso de que no cabe; T43)."""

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
EXAGGERATIONS: tuple[float, ...] = (1.0, 2.0, 5.0, 10.0)
"""Las exageraciones verticales que se eligen a la vista (spec 028, T40; RF-028-09): H = V, ×2, ×5 y ×10, en ese orden, y después
«ajustada» (``None``, T42; la tecla ``V`` de la herramienta y de un perfil abierto las recorre). Solo la vista (D-9): nunca entran en el
perfil, lo guardado ni lo exportado."""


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
    un array ``(n, 2)`` por racha de estaciones con cota; un hueco parte la línea), el rótulo con su nombre al final de su línea
    (``None`` sin ningún dato o si su final no se ve) y lo que se pinta de ella (``segments``, ``(2k, 2)`` px: cada dos filas un
    trazo, recortados al rectángulo de las curvas si el perfil no cabe en alto; T42)."""

    name: str
    stroke: str
    color: Color
    runs: tuple[np.ndarray, ...]
    label: Text | None
    segments: np.ndarray


@dataclass(frozen=True, eq=False)
class Elevation:
    """El alzado construido: su :class:`Mapping`, el rectángulo de las curvas (``plot``: x0, y0, x1, y1 en px), las curvas, las
    marcas de los ejes (``(valor en m, rótulo)``) y lo que se pinta, de debajo arriba (``items``). ``scroll``, si el perfil no cabe en
    alto con su exageración, es la cota más baja y la más alta que puede tener el centro del alzado (``mapping.zc``; T42); si cabe,
    ``None``."""

    mapping: Mapping
    plot: Rect
    curves: tuple[Curve, ...]
    chainage_ticks: tuple[tuple[float, str], ...]
    elevation_ticks: tuple[tuple[float, str], ...]
    items: tuple[Any, ...]
    scroll: tuple[float, float] | None = None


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


def _factor(exaggeration: float) -> str:
    """El factor de una exageración como se rotula («5,0», «0,05»): un decimal o los que hagan falta si es menor que 1."""
    return format_number(exaggeration, max(1, -math.floor(math.log10(exaggeration))))


def next_exaggeration(current: float | None) -> float | None:
    """La exageración de :data:`EXAGGERATIONS` que sigue a ``current`` (la siguiente mayor; T40); tras la última, «ajustada» (``None``),
    y tras ella, H = V (T42)."""
    if current is None:
        return EXAGGERATIONS[0]
    return next((value for value in EXAGGERATIONS if value > current * (1.0 + 1e-12)), None)


def exaggeration_text(exaggeration: float | None) -> str:
    """La exageración elegida, corta (la barra de estado; T40): «H = V», «×5,0» (con el factor como en el rótulo del alzado) o
    «ajustada» (``None``; T42)."""
    if exaggeration is None:
        return tr("fitted")
    if exaggeration == 1.0:
        return tr("H = V")
    return f"×{_factor(exaggeration)}"


def _exaggeration_text(exaggeration: float, fitted: bool) -> str:
    """El rótulo de la exageración con que se dibuja (T42: siempre la elegida): «H = V», «Exageración vertical ×5,0» o, con «ajustada»
    (``fitted``), la que encaja el perfil en el alto, dicho así («…, ajustada al alto del alzado»)."""
    factor = _factor(exaggeration)
    if fitted:
        return tr("Vertical exaggeration ×{factor}, fitted to the height of the elevation", factor=factor)
    if exaggeration == 1.0:
        return tr("H = V (no vertical exaggeration)")
    return tr("Vertical exaggeration ×{factor}", factor=factor)


def _nice(value: float, *, up: bool) -> float:
    """El valor de la serie 1, 2, 5 × 10ⁿ más cercano a ``value`` por arriba (``up``) o por abajo."""
    power = math.floor(math.log10(value))
    candidates = [nice * 10.0**exponent for exponent in (power - 1, power, power + 1) for nice in _NICE]
    if up:
        return min(candidate for candidate in candidates if candidate >= value * (1.0 - 1e-12))
    return max(candidate for candidate in candidates if candidate <= value * (1.0 + 1e-12))


def _fitted_exaggeration(z_span: float, z_extent: float, k: float, height: float) -> float:
    """La exageración «ajustada» (T34 y T42): la mayor de la serie 1, 2, 5 × 10ⁿ con la que el relieve (``z_extent`` m con su aire)
    cabe en ``height`` px con ``k`` px por metro de abscisa; sin relieve (``z_span`` < 1 cm), H = V."""
    if z_span < _MIN_STEP_M:
        return 1.0
    return _nice(height / (k * z_extent), up=False)


def _clip_segments(segments: np.ndarray, low: Sequence[float], high: Sequence[float]) -> np.ndarray:
    """Los trazos ``segments`` (``(2k, 2)`` px, cada dos filas uno) recortados al rectángulo ``low``–``high`` (T42): lo de fuera no se
    pinta."""
    if not len(segments):
        return segments
    a, b, keep = _clip_rect(segments[0::2], segments[1::2], np.asarray(low, dtype=np.float64), np.asarray(high, dtype=np.float64))
    out = np.empty((2 * len(a), 2), dtype=np.float64)
    out[0::2], out[1::2] = a, b
    return out[np.repeat(keep, 2)]


def _pack_labels(wanted: dict[int, float], row: float, low: float, high: float, shift: float) -> dict[int, float]:
    """Las alturas de los rótulos ``wanted`` (índice: la que querrían, en px) separadas una fila como poco, entre ``low`` y ``high``:
    se bajan de arriba abajo y se suben de abajo arriba; el rótulo que acabe más lejos de la suya que ``shift`` (o que no quepa) se
    quita, el más apartado primero, y se vuelve a empezar."""
    keep = sorted(wanted, key=lambda index: (-wanted[index], index))
    while keep:
        spots: list[float] = []
        for index in keep:
            spot = min(wanted[index], high)
            spots.append(min(spot, spots[-1] - row) if spots else spot)
        for place in range(len(spots) - 1, -1, -1):
            floor = low if place == len(spots) - 1 else spots[place + 1] + row
            spots[place] = max(spots[place], floor)
        moved = [abs(spot - wanted[index]) for spot, index in zip(spots, keep, strict=True)]
        worst = max(range(len(keep)), key=lambda place: (moved[place], keep[place]))
        if spots[0] <= high + 1e-9 and moved[worst] <= shift + 1e-9:
            return dict(zip(keep, spots, strict=True))
        keep.pop(worst)
    return {}


def area_height(current: float, column: float, scale: float) -> int:
    """El alto en px de pantalla que debe tener el área del alzado (T43, hallazgo 3 del H3), que mide ``current`` y comparte con la vista en
    planta una columna de ``column`` px, a la escala de la interfaz ``scale``: :data:`AREA_MIN_PX` × ``scale`` como poco, sin quitar a la
    planta más de lo que deja :data:`PLAN_SHARE_MIN`, y nunca menos de lo que ya mide (lo que la persona agrandó, se queda)."""
    scale = _positive("la escala de la interfaz", scale)
    wanted = min(AREA_MIN_PX * scale, (1.0 - PLAN_SHARE_MIN) * float(column))
    return int(max(math.floor(float(current)), math.floor(wanted)))


def _flow(widths: Sequence[float], room: float, gap: float) -> list[list[int]]:
    """Las filas (índices, en orden) en que caben los textos de anchos ``widths`` uno tras otro, separados ``gap``, en ``room`` px: uno
    más ancho que ``room``, solo en su fila."""
    rows: list[list[int]] = []
    used = 0.0
    for index, width in enumerate(widths):
        if rows and used + gap + width <= room + 1e-9:
            rows[-1].append(index)
            used += gap + width
        else:
            rows.append([index])
            used = width
    return rows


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


def build(profile: Profile, size: Sequence[float], *, measure: Callable[[str], float], exaggeration: float | None = 1.0,
          scale: float = 1.0, insets: Sequence[float] = (0.0, 0.0, 0.0, 0.0),
          frame: Sequence[float] | None = None, note: str = "", centre: float | None = None) -> Elevation:
    """El alzado de ``profile`` en una región de ``size`` (ancho, alto) px, sin la parte que tapan otras regiones (``insets``:
    izquierda, abajo, derecha, arriba), a la escala de la interfaz ``scale`` y con la exageración vertical ``exaggeration`` (1:
    H = V; ``None``: «ajustada», la que lo encaja en el alto). Se dibuja siempre con ella (``mapping.exaggeration``) y se rotula con
    ella (T42): si así no cabe en alto, el centro del alzado va a la cota ``centre`` (por defecto, la del medio de sus cotas) dentro de
    sus cotas (``Elevation.scroll``), lo de fuera se recorta y la leyenda lo dice. ``measure`` da el ancho en px de un texto a esa
    escala. ``frame`` (``s0, s1, z_bot, z_top``) es el encuadre; sin él, el perfil entero. ``note``, si lo hay, va en la primera fila
    de la leyenda (el perfil sin guardar de la herramienta, UI-14; T09); con saltos de línea, cada parte es una cabecera aparte, que
    va en la misma fila que la anterior si cabe (spec 028, T47: un perfil obsoleto de una serie, con su causa y lo que lo rehace). Solo usa las abscisas y las cotas del perfil (nunca X ni Y) y
    no lo modifica. Una exageración, una escala o un encuadre imposibles, ``ValueError``."""
    requested = None if exaggeration is None else _positive("la exageración vertical", exaggeration)
    scale = _positive("la escala de la interfaz", scale)
    width, height = float(size[0]), float(size[1])
    inner = (float(insets[0]), float(insets[1]), width - float(insets[2]), height - float(insets[3]))
    s0, s1, z_bot, z_top, has_data = _frame(profile, frame)
    row, pad, tick, font = ROW_PX * scale, PAD_PX * scale, TICK_PX * scale, FONT_PX * scale
    baseline = (row - font) / 2.0 + 2.0 * scale
    names = tuple(profile.names)
    colors = tuple(_rgba(PALETTE[index % len(PALETTE)]) for index in range(len(names)))
    strokes = tuple(STROKES[index % len(STROKES)] for index in range(len(names)))

    # Lo que mide la leyenda: la muestra del trazo, los huecos y el sitio a la derecha del título de las cotas.
    sample, gap = SAMPLE_PX * scale, LABEL_GAP_PX * scale
    column_gap = 2.0 * gap
    inner_w, inner_h = inner[2] - inner[0], inner[3] - inner[1]
    legend_x0, legend_x1 = inner[0] + 3.0 * pad + measure(tr("Elevation")), inner[2] - pad
    room = max(legend_x1 - legend_x0, 1.0)

    # Los márgenes que no dependen de la leyenda: las abscisas y su título abajo; las cotas a la izquierda; los nombres de las
    # superficies a la derecha (LABELS_SHARE del ancho como mucho: el nombre que no quepa, solo en la leyenda).
    z_span = max(z_top - z_bot, 0.0)
    z_lo, z_hi = z_bot - z_span - 1.0, z_top + z_span + 1.0
    left = (max(measure(magnitudes.format("length", value)) for value in (z_lo, z_hi)) + tick + 2.0 * pad
            if has_data else tick + 2.0 * pad)
    label_room = min(max((measure(name) for name in names), default=0.0), LABELS_SHARE * inner_w)
    right = label_room + gap + pad if names else pad
    bottom = tick + 2.0 * row + pad
    margin = Z_PAD * max(z_span, 1.0)
    z_extent = z_span + 2.0 * margin
    hint = tr("It does not fit in height: Shift+Wheel or Ctrl+Wheel moves it")

    # La leyenda, arriba (T34): las cabeceras (la nota, la exageración y, si el perfil no cabe en alto, cómo se desplaza; T42), una fila
    # cada una, y las superficies plegadas en columnas a la derecha del título de las cotas, en LEGEND_SHARE del alto como mucho; lo que
    # no quepa, resumido en «… y N más». El encuadre (T34): la abscisa, de s0 a s1 a todo lo ancho (con un margen de píxeles, nunca
    # abscisas fuera del perfil); el sobrante, en vertical. La exageración, la elegida (T42) o, «ajustada», la que lo encaja en el alto.
    # Si con ella no cabe, la fila que lo dice quita alto a las curvas: se vuelve a repartir con ella (sigue sin caber). Las cabeceras van
    # una tras otra en la misma fila mientras quepan (T43: en un alzado bajo y ancho, cada fila cuenta); la de la exageración «ajustada»,
    # que aún no se sabe, se mide con el factor más largo que puede salir. Las superficies no quitan a las curvas su alto mínimo
    # (PLOT_MIN_PX): antes se resumen en «… y N más».
    head_gap = HEAD_GAP_PX * scale
    guess = _exaggeration_text(1e-4 if requested is None else requested, requested is None)
    notes = tuple(part for part in str(note).split("\n") if part)
    for extra in (0, 1):
        wanted_heads = [text for text in (*notes, guess, hint if extra else "") if text]
        head_rows = len(_flow([measure(text) for text in wanted_heads], room, head_gap))
        shown, more = len(names), ""
        column_w, columns, legend_rows = 0.0, 1, 0
        if names:
            column_w = max(sample + gap + measure(name) for name in names)
            columns = max(1, min(len(names), int((room + column_gap) // (column_w + column_gap))))
            most = max(1, min(int(LEGEND_SHARE * inner_h // row),
                              int((inner_h - bottom - PLOT_MIN_PX * scale - 2.0 * pad) // row)) - head_rows)
            if math.ceil(len(names) / columns) > most:
                shown = max(columns * most - 1, 0)
                more = tr("… and {count} more", count=len(names) - shown)
                column_w = max(column_w, measure(more))
            legend_rows = math.ceil((shown + (1 if more else 0)) / columns)
        legend_h = (head_rows + legend_rows) * row
        top = max(legend_h, row) + 2.0 * pad
        px0, py0 = inner[0] + left, inner[1] + bottom
        px1, py1 = max(inner[2] - right, px0 + 1.0), max(inner[3] - top, py0 + 1.0)
        k = max(px1 - px0 - 2.0 * pad, 1.0) / (s1 - s0)
        if requested is not None:
            e = requested
        else:
            e = _fitted_exaggeration(z_span, z_extent, k, py1 - py0) if has_data else 1.0
        clipped = has_data and z_extent * k * e > (py1 - py0) * (1.0 + 1e-12)
        if not clipped or extra:
            break
    plot = (px0, py0, px1, py1)

    middle = (z_bot + z_top) / 2.0 if has_data else 0.0
    limits = None
    if clipped:  # el centro, en la cota pedida, sin pasar de la más baja ni de la más alta con su aire (T42)
        half = (py1 - py0) / 2.0 / (k * e)
        limits = (z_bot - margin + half, z_top + margin - half)
        middle = min(max(middle if centre is None or not math.isfinite(centre) else float(centre), limits[0]), limits[1])
    mapping = Mapping(s0, middle, px0 + pad, (py0 + py1) / 2.0, k, e)
    exaggeration_text = _exaggeration_text(e, requested is None)
    heads = tuple(text for text in (*notes, exaggeration_text, hint if clipped else "") if text)
    _vis_s0, vis_z0 = mapping.from_px(px0, py0)
    _vis_s1, vis_z1 = mapping.from_px(px1, py1)

    items: list[Any] = [Box(0.0, 0.0, width, height, BACKGROUND)]
    grid: list[tuple[float, float]] = []
    marks: list[tuple[float, float]] = []
    texts: list[Text] = []

    # Las abscisas: un rótulo centrado bajo cada marca, sin pisarse ni salir de la región.
    def chainage_fits(step_px: float, values: list[float]) -> bool:
        widest = max((measure(magnitudes.format("length", value)) for value in values), default=0.0)
        return step_px >= widest + TICK_GAP_PX * scale

    _step, values = nice_ticks(s0, s1, k, chainage_fits)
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

    # Las cotas: un rótulo a la izquierda de cada marca, a fila y media como poco; si así sale uno solo, a una fila o al alto de la letra,
    # para que haya siempre dos (T43: con uno solo, el eje no da la escala).
    elevation: list[tuple[float, str]] = []
    if has_data:
        values = []
        for gap_px in (ELEVATION_GAP_ROWS * row, row, font):
            _step, values = nice_ticks(float(vis_z0), float(vis_z1), k * e,
                                       lambda step_px, found, gap_px=gap_px: step_px >= gap_px and len(found) >= 2)
            if len(values) >= 2:
                break
        else:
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

    # Las superficies: sus tramos con dato (un hueco parte la línea), su trazo y su nombre al final. Si el perfil no cabe en alto, lo
    # que se pinta se recorta al rectángulo de las curvas (T42).
    s = np.asarray(profile.stations.s, dtype=np.float64)
    runs_by: list[tuple[np.ndarray, ...]] = []
    painted_by: list[np.ndarray] = []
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
            painted = np.vstack(segments)
        elif len(runs):  # una sola estación con cota: una marca corta, para que se vea
            point = runs[0][0]
            painted = np.array([point - (tick, 0.0), point + (tick, 0.0)], dtype=np.float64)
        else:
            painted = np.empty((0, 2), dtype=np.float64)
        if clipped:
            painted = _clip_segments(painted, (px0, py0), (px1, py1))
        painted_by.append(painted)
        if len(painted):
            items.append(Lines(painted, colors[row_index], CURVE_PX * scale))
    # Los rótulos al final de las líneas (T34): a la altura de su final, separados una fila, dentro del alto de las curvas y a
    # LABEL_SHIFT_ROWS filas de su final como mucho; el que no quepa (o sea más ancho que su margen, o su final no se vea), solo en la
    # leyenda.
    wanted = {index: float(runs[-1][-1][1]) - font * 0.35 for index, runs in enumerate(runs_by)
              if runs and measure(names[index]) <= label_room + 1e-9 and py0 <= float(runs[-1][-1][1]) <= py1}
    placed = _pack_labels(wanted, row, py0, py1 - font, LABEL_SHIFT_ROWS * row)
    curves: list[Curve] = []
    for index, name in enumerate(names):
        runs = runs_by[index]
        label = None
        if index in placed:
            label = Text(float(runs[-1][-1][0]) + gap, placed[index], name, colors[index])
            items.append(label)
        curves.append(Curve(name, strokes[index], colors[index], runs, label, painted_by[index]))
    if not has_data:
        note = tr("No data")
        items.append(Text((px0 + px1 - measure(note)) / 2.0, (py0 + py1) / 2.0, note, TEXT_COLOR))

    # La leyenda, arriba a la derecha: las cabeceras (una tras otra mientras quepan) y las superficies, por columnas, con la muestra de su
    # trazo; «… y N más» al final.
    used = max(1, min(columns, shown + (1 if more else 0)))
    head_w = [measure(text) for text in heads]
    head_flow = _flow(head_w, room, head_gap)
    rows_w = [sum(head_w[index] for index in line) + (len(line) - 1) * head_gap for line in head_flow]
    legend_w = max([*rows_w, used * column_w + (used - 1) * column_gap])
    legend_h = (len(head_flow) + legend_rows) * row
    lx1, ly1 = legend_x1, inner[3] - pad
    lx0 = max(lx1 - legend_w, legend_x0)
    items.append(Box(lx0 - pad / 2.0, ly1 - legend_h - pad / 2.0, lx1 + pad / 2.0, ly1 + pad / 2.0, PANEL))
    for line_index, line in enumerate(head_flow):
        x = lx0
        for index in line:
            items.append(Text(x, ly1 - (line_index + 1) * row + baseline, heads[index], TEXT_COLOR))
            x += head_w[index] + head_gap
    for slot in range(shown + (1 if more else 0)):
        x = lx0 + (slot // legend_rows) * (column_w + column_gap)
        low = ly1 - (slot % legend_rows + 1 + len(head_flow)) * row
        if slot == shown:
            items.append(Text(x, low + baseline, more, TEXT_COLOR))
            continue
        middle = low + row / 2.0
        pattern = DASHES[strokes[slot]]
        dashes = None if pattern is None else tuple(part * scale for part in pattern)
        piece = dash_segments(np.array([(x, middle), (x + sample, middle)], dtype=np.float64), dashes)
        items.append(Lines(piece, colors[slot], CURVE_PX * scale))
        items.append(Text(x + sample + gap, low + baseline, names[slot], TEXT_COLOR))
    return Elevation(mapping, plot, tuple(curves), tuple(chainage), tuple(elevation), tuple(items), limits)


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
    en el rectángulo de las curvas, una cruz en cada cota con dato con el color de su superficie y un cuadro con :func:`cursor_texts`
    dentro del rectángulo de las curvas, donde no tape ninguna línea (T43): junto a la línea arriba (a la derecha o a la izquierda), abajo
    o en una esquina, y plegado si así no cabe en ningún hueco (:func:`_readout_shapes`, :func:`_readout_spot`)."""
    scale = _positive("la escala de la interfaz", scale)
    left, bottom, right, top = elevation.plot
    row, pad, tick, gap = ROW_PX * scale, PAD_PX * scale, TICK_PX * scale, LABEL_GAP_PX * scale
    baseline = (row - FONT_PX * scale) / 2.0 + 2.0 * scale
    at = float(elevation.mapping.to_px(found.s, 0.0)[0])
    items: list[Any] = [Lines(np.array([(at, bottom), (at, top)], dtype=np.float64), CURSOR_COLOR, AXIS_PX * scale)]
    for curve, z in zip(elevation.curves, found.z, strict=True):
        if math.isfinite(z):
            y = float(elevation.mapping.to_px(found.s, z)[1])
            if not bottom <= y <= top:  # fuera de lo que se ve del alzado que no cabe en alto (T42)
                continue
            cross = np.array([(at - tick, y), (at + tick, y), (at, y - tick), (at, y + tick)], dtype=np.float64)
            items.append(Lines(cross, curve.color, CURVE_PX * scale))
    texts = cursor_texts(found)
    widths = [measure(text) for text in texts]
    painted = [curve.segments for curve in elevation.curves if len(curve.segments)]
    a = np.vstack([segments[0::2] for segments in painted]) if painted else np.empty((0, 2))
    b = np.vstack([segments[1::2] for segments in painted]) if painted else np.empty((0, 2))
    # T43 (hallazgo 3 del H3): la lectura no tapa las líneas. Se prueba como es (una fila por texto) y, si en ningún sitio deja de tapar,
    # plegada: las cotas en columnas, la abscisa y X e Y en una fila, y todo en una fila; la primera forma y el primer sitio que no tapan
    # nada. Si ninguno, la forma más alta que cabe en el alto de las curvas, donde menos tape.
    room_w, room_h = right - left - 2.0 * pad, top - bottom - 2.0 * pad
    shapes = _readout_shapes(widths, row, 2.0 * gap)
    fitting = [shape for shape in shapes if shape[1] <= room_h + 1e-9 and shape[0] <= room_w + 1e-9] or shapes[:1]
    chosen = fitting[0]
    hits, start, high = _readout_spot(elevation, at, chosen[0], chosen[1], scale, a, b)
    for shape in fitting[1:]:
        if not hits:
            break
        found_hits, found_start, found_high = _readout_spot(elevation, at, shape[0], shape[1], scale, a, b)
        if not found_hits:  # plegada, solo si así deja de tapar; si tapa en todas, la menos plegada donde menos tape
            chosen, hits, start, high = shape, found_hits, found_start, found_high
    width, height, places = chosen
    items.append(Box(start - pad / 2.0, high - height - pad / 2.0, start + width + pad / 2.0, high + pad / 2.0, PANEL))
    items.extend(Text(start + dx, high - dy - row + baseline, text, TEXT_COLOR) for text, (dx, dy) in zip(texts, places, strict=True))
    return tuple(items)


def _readout_shapes(widths: Sequence[float], row: float, gap: float) -> list[tuple[float, float, list[tuple[float, float]]]]:
    """Las formas de la lectura del cursor de textos de anchos ``widths`` (la abscisa, X e Y y una cota por superficie), de la menos a la
    más plegada (T43): ``(ancho, alto, [(dx, dy) de cada texto desde la esquina de arriba a la izquierda])``. Primero una fila por texto
    y las cotas en 1, 2… columnas; después la abscisa y X e Y en una fila y las cotas debajo en 1, 2… columnas; al final, todo en una
    fila."""
    heads, values = list(widths[:2]), list(widths[2:])
    column_w = max(values, default=0.0)
    shapes: list[tuple[float, float, list[tuple[float, float]]]] = []
    for joined in (False, True):
        if joined:
            places = [(0.0, 0.0), (heads[0] + gap, 0.0)]
            head_w, head_rows = heads[0] + gap + heads[1], 1
        else:
            places = [(0.0, 0.0), (0.0, row)]
            head_w, head_rows = max(heads), 2
        for columns in range(1, max(len(values), 1) + 1):
            rows = math.ceil(len(values) / columns) if values else 0
            spots = [((slot // max(rows, 1)) * (column_w + gap), (head_rows + slot % max(rows, 1)) * row) for slot in range(len(values))]
            width = max(head_w, columns * column_w + (columns - 1) * gap if values else 0.0)
            shapes.append((width, (head_rows + rows) * row, places + spots))
    x, line = 0.0, []
    for width in widths:
        line.append((x, 0.0))
        x += width + gap
    shapes.append((x - gap, row, line))
    return shapes


def _readout_spot(elevation: Elevation, at: float, width: float, height: float, scale: float, a: np.ndarray,
                  b: np.ndarray) -> tuple[int, float, float]:
    """Dónde va el cuadro de la lectura del cursor (``width`` × ``height`` px de texto) en la abscisa ``at`` (T43, hallazgo 3 del H3): el
    primer sitio del rectángulo de las curvas en que no tapa ninguno de los trazos pintados ``a``–``b``, por este orden: junto a la línea
    del cursor arriba (a la derecha y a la izquierda), junto a ella abajo y en las cuatro esquinas; lo que no cabe a lo ancho junto a la
    línea, después y ajustado al rectángulo; si todos tapan alguno, el que menos. Devuelve cuántos tapa, el borde izquierdo de los textos y
    lo alto de la primera fila."""
    left, bottom, right, top = elevation.plot
    pad, gap = PAD_PX * scale, LABEL_GAP_PX * scale
    lowest, highest = bottom + pad + height, top - pad
    spots: list[tuple[float, float]] = []
    for high in (highest, lowest):
        spots += [(at + gap, high), (at - gap - width, high)]
    spots += [(left + pad, highest), (right - pad - width, highest), (left + pad, lowest), (right - pad - width, lowest)]
    ranked = sorted(enumerate(spots), key=lambda item: (not left + pad - 1e-9 <= item[1][0] <= right - pad - width + 1e-9, item[0]))
    best = (math.inf, 0.0, 0.0)
    for _order, (start, high) in ranked:
        start = min(max(start, left + pad), max(right - pad - width, left + pad))
        high = max(min(high, highest), min(lowest, highest))
        low_corner = np.array((start - pad / 2.0, high - height - pad / 2.0))
        high_corner = np.array((start + width + pad / 2.0, high + pad / 2.0))
        hits = int(_clip_rect(a, b, low_corner, high_corner)[2].sum()) if len(a) else 0
        if hits < best[0]:
            best = (hits, start, high)
        if not hits:
            break
    return int(best[0]), best[1], best[2]


# --- La traza en planta (pura; T41) --------------------------------------------------------------------------------------------

PLAN_W_MIN = 1e-6
"""Lo más cerca del ojo (la ``w`` de la proyección, en perspectiva la distancia a lo largo de la mirada) que se dibuja de la traza: lo
de detrás, no."""


@dataclass(frozen=True, eq=False)
class PlanTrace:
    """La traza en planta en píxeles de la región (float64): ``segments`` (2k, 2), cada dos filas un tramo, recortados a la parte
    delante del ojo y a la región ampliada un ancho de ella por cada lado; ``vertices`` (m, 2), los vértices que se ven; ``mark``, la
    marca del cursor o ``None``."""

    segments: np.ndarray
    vertices: np.ndarray
    mark: np.ndarray | None


def _clip_rect(a: np.ndarray, b: np.ndarray, low: np.ndarray, high: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Los tramos ``a``–``b`` (k, 2) recortados al rectángulo ``low``–``high`` (Liang y Barsky): los extremos y cuáles quedan."""
    d = b - a
    t0, t1 = np.zeros(len(a)), np.ones(len(a))
    keep = np.ones(len(a), dtype=bool)
    for p, q in ((-d[:, 0], a[:, 0] - low[0]), (d[:, 0], high[0] - a[:, 0]), (-d[:, 1], a[:, 1] - low[1]), (d[:, 1], high[1] - a[:, 1])):
        parallel = p == 0.0
        keep &= ~(parallel & (q < 0.0))
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.where(parallel, 0.0, q / np.where(parallel, 1.0, p))
        t0 = np.where(~parallel & (p < 0.0), np.maximum(t0, r), t0)
        t1 = np.where(~parallel & (p > 0.0), np.minimum(t1, r), t1)
    keep &= t0 <= t1
    return a + t0[:, None] * d, a + t1[:, None] * d, keep


def plan_trace(points: np.ndarray, mark: np.ndarray | None, matrix: Any, size: Sequence[float]) -> PlanTrace:
    """La traza en planta (``points``, los vértices (n, 3) en locales; ``mark``, la marca del cursor (3,) o ``None``) en píxeles de la
    región de tamaño ``size`` con la matriz de la vista ``matrix`` (``RegionView3D.perspective_matrix``, 4 × 4), en float64 (T41,
    hallazgo 1 del H3). Lo que se dibuja en píxeles no lo recorta la profundidad de la vista (``clip_start`` y ``clip_end``: en
    ortográfica, ±``clip_end``/2 alrededor de su centro), así que la traza sale **entera** con cualquier encuadre y cualquier cota de sus
    vértices. Solo se quita lo de detrás del ojo (en perspectiva, cada tramo se corta en ``w`` = :data:`PLAN_W_MIN`) y lo que cae lejos
    de la región. Ni ``points`` ni ``mark`` cambian."""
    width, height = float(size[0]), float(size[1])
    extent = np.array((width, height), dtype=np.float64)
    reach = max(width, height)
    low, high = np.array((-reach, -reach)), extent + reach
    projection = np.asarray(matrix, dtype=np.float64).reshape(4, 4)

    def clip_of(values: np.ndarray) -> np.ndarray:
        found = np.asarray(values, dtype=np.float64).reshape(-1, 3)
        return np.column_stack((found, np.ones(len(found)))) @ projection.T

    def to_px(clip: np.ndarray) -> np.ndarray:
        return (clip[:, :2] / clip[:, 3:4] + 1.0) / 2.0 * extent

    def visible(clip: np.ndarray) -> np.ndarray:
        px = to_px(clip[clip[:, 3] >= PLAN_W_MIN])
        return px[np.all((px >= low) & (px <= high), axis=1)]

    clip = clip_of(points)
    segments = np.empty((0, 2), dtype=np.float64)
    if len(clip) > 1:
        a, b = clip[:-1].copy(), clip[1:].copy()
        wa, wb = a[:, 3], b[:, 3]
        keep = (wa >= PLAN_W_MIN) | (wb >= PLAN_W_MIN)
        with np.errstate(divide="ignore", invalid="ignore"):
            ta = np.where(wa < PLAN_W_MIN, (PLAN_W_MIN - wa) / (wb - wa), 0.0)
            tb = np.where(wb < PLAN_W_MIN, (PLAN_W_MIN - wb) / (wa - wb), 0.0)
        a, b = a + ta[:, None] * (b - a), b + tb[:, None] * (a - b)
        a, b = a[keep], b[keep]
        start, stop, inside = _clip_rect(to_px(a), to_px(b), low, high)
        segments = np.column_stack((start[inside], stop[inside])).reshape(-1, 2)
    vertices = visible(clip)
    marked = visible(clip_of(mark)) if mark is not None else np.empty((0, 2))
    return PlanTrace(segments, vertices, marked[0] if len(marked) else None)


# --- El dibujo (``gpu`` y ``blf``) ------------------------------------------------------------------------------------------


class _State:
    """Lo de la sesión (no se guarda en el ``.blend``): el manejador, el perfil, el área y lo construido."""

    def __init__(self) -> None:
        self.handle: Any = None
        self.profile: Profile | None = None
        self.area = 0
        self.exaggeration: float | None = 1.0
        self.centre: float | None = None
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


def show(profile: Profile, area: Any, *, exaggeration: float | None = 1.0, frame: Sequence[float] | None = None,
         note: str = "", keep_centre: bool = False) -> None:
    """Dibuja el alzado de ``profile`` en ``area`` (una Vista 3D: la segunda de «Diseño y perfil») con la exageración vertical
    ``exaggeration`` (``None``: «ajustada»), el encuadre ``frame`` (por defecto, el perfil entero) y ``note`` en la leyenda
    (:func:`build`); sustituye al que hubiera. Con el mismo perfil, el alzado sigue centrado en la cota a la que se desplazó
    (:func:`scroll`); con otro, en el medio de sus cotas (T42), salvo con ``keep_centre`` (otro perfil de la misma serie, spec 028,
    T47: sigue en esa cota, dentro de las del nuevo). Pone el manejador si no estaba. Una exageración que no es positiva y
    finita, ``ValueError`` sin cambiar nada."""
    e = None if exaggeration is None else _positive("la exageración vertical", exaggeration)
    framed = None if frame is None else tuple(float(value) for value in frame)
    if profile is not _STATE.profile and not keep_centre:
        _STATE.centre = None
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
    _STATE.cursor, _STATE.centre = None, None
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
    key = (_STATE.serial, size, float(scale), insets, language(), _STATE.centre)
    if _STATE.key != key or _STATE.built is None:
        blf.size(FONT_ID, FONT_PX * scale)
        _STATE.built = build(profile, size, measure=_measure, exaggeration=_STATE.exaggeration, scale=scale, insets=insets,
                             frame=_STATE.frame, note=_STATE.note, centre=_STATE.centre)
        _STATE.key = key
    items: tuple[Any, ...] = _STATE.built.items
    if _STATE.cursor is not None:
        blf.size(FONT_ID, FONT_PX * scale)
        items = items + cursor_items(_STATE.built, _STATE.cursor, measure=_measure, scale=scale)
    dh_overlay.paint(items, size, scale=scale)
    return _STATE.built


def scroll(steps: int) -> bool:
    """Sube (``steps`` > 0) o baja el alzado que no cabe en alto con su exageración, :data:`SCROLL_SHARE` de las cotas que se ven por
    paso, sin pasar de su cota más alta ni de la más baja (``Elevation.scroll``; T42: Mayús+rueda o Ctrl+rueda sobre el alzado). Solo
    la vista: el perfil no cambia. Si se movió; sin alzado construido, si cabe o ya está en su límite, ``False`` y nada."""
    built = _STATE.built
    if _STATE.profile is None or built is None or built.scroll is None or not steps:
        return False
    low, high = built.scroll
    left, bottom, _right, top = built.plot
    seen = float(built.mapping.from_px(left, top)[1]) - float(built.mapping.from_px(left, bottom)[1])
    # Desde la cota pedida por el paso anterior (puede no haberse redibujado aún: dos pasos seguidos suman) o, sin ella, la del centro.
    current = built.mapping.zc if _STATE.centre is None else min(max(_STATE.centre, low), high)
    wanted = min(max(current + int(steps) * SCROLL_SHARE * seen, low), high)
    if abs(wanted - current) <= 1e-9 * max(1.0, abs(wanted)):
        return False
    _STATE.centre = wanted
    if _STATE.area:
        _redraw(_STATE.area)
    return True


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
