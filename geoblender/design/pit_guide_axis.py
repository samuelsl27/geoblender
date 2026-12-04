# SPDX-License-Identifier: GPL-3.0-or-later
"""El eje de una rampa por guía (spec 032; HU-032-1; plan 032 §5.3.1 y §5.4): por ahora, **el asiento en la cara** (T04; RF-032-04 con la
DIFF-032a; A2), en la **cara general** y con el margen de cada modo (T30; la DIFF-032c y la DIFF-032b de la spec 0.4), **el suavizado** del eje asentado (T35; la DIFF-032d de la spec 0.5), **la revuelta excavada detrás de la cara** (T36; la DIFF-032e de la spec 0.7), **las curvas horizontales** (T05; RF-032-05; A3), **la rasante** con sus rellanos y acuerdos y la comprobación del eje 3D
de la 017 (T06; RF-032-06 a 08; A4), **la revuelta en rellano** (T07; RF-032-13 y 15; A4), en bombilla donde el arco único no cabe (T29), y
**la banda** (T08; RF-032-14; A5).

**La cara** (:data:`Face`, una función de los puntos en planta) es la **cara general** de la corta **sin rampas por guía** (H-1; RF-032-04 con
la DIFF-032c, spec 0.4): la superficie reglada que une los **pies** de los bancos en «ampliar» (la escalonada queda toda por encima: la banda,
en desmonte) y la que une las **crestas** en «dentro» (la escalonada queda toda por debajo: la banda, sobre lo que se deja). Es lisa: en la
escalonada, el asiento saltaba cada berma que cruzaba (del pie de un banco al del de encima, en un tramo de ``w`` m) y en ese salto no cabía
Rmín (T05). :func:`general_face` la construye con las polilíneas de los pies (y la coronación) o del pie del fondo y las crestas de la corta
de la 018, reglada entre cada dos (con la distancia exacta a cada polilínea, arista a arista). :func:`grid_face`, la de una superficie de la
rejilla por interpolación bilineal entre centros de celda (la regla de la 017; el frente de un avance).

**El asiento** (:func:`seat`).
En cada **estación** de la guía (``0, w, 2w, …`` y la última en su extremo, ``road_axis.stations_for`` de la 017) se busca por la **normal** de
la guía (la del tramo; en un vértice, la bisectriz de las de sus dos tramos) el punto ``c`` de la curva de nivel de la cara a la cota de la
rasante: el último punto de la normal, yendo hacia la roca, con la cara a esa cota o por debajo antes de pasarla (en una berma a su cota, el pie
del banco de encima), y de los cruces que haya, el que deja el eje más cerca de la guía; barrido de :data:`SCAN_M` y bisección. Con la DIFF-032a:

- en «ampliar» (``widen``), el **borde de la banda del lado del hueco** queda en ``c`` desplazado el margen **hacia la roca**, y el eje, a
  ``W/2`` más allá, hacia la roca: toda la banda en desmonte;
- en «dentro» (``inside``), el **borde del lado de la roca** queda en ``c`` desplazado el margen **hacia el hueco** (DIFF-032b: hacia la roca
  excavaría la franja del margen), y el eje, a ``W/2`` más allá, hacia el hueco. El sentido del margen de cada modo está **solo** en
  :data:`MARGIN_TOWARD_ROCK`.

La abscisa del eje es la longitud de la poligonal de sus puntos por las estaciones, y la cota, la de la rasante en esa abscisa
(``z₀ + g·s`` hasta la cota tope y luego la tope; los rellanos, las revueltas y los acuerdos, T06 y T07). Como la rasante depende de la longitud
y la longitud del asiento, se itera guía → asiento → longitud → rasante hasta que ninguna abscisa se mueve más de :data:`CONVERGED_M` (1 mm),
con un tope de :data:`MAX_ITERATIONS` vueltas; el oráculo de la T01 usa la misma regla de estaciones.

**La roca** es el lado de la guía hacia el que sube la cara (la media, en las estaciones, de la cara a un lado menos la cara al otro, a la
distancia de búsqueda): la rampa no tiene un parámetro de lado.

**La revuelta excavada detrás de la cara** (RF-032-04 y 13 con la DIFF-032e, spec 0.7; T36). En «ampliar», si el **vértice de revuelta**
de la guía queda **fuera de la banda asentada**, del lado de la roca (su desvío asentado, ``t + W/2 + margen``, es menor que ``−W/2``; uno
del lado de la roca pero dentro de la banda no cuenta), el eje va **por la guía** (desvío 0) en el **tramo continuo de estaciones** alrededor de ese vértice con la guía de ese lado (:func:`_behind_stretches`;
``Seat.behind``); en el resto de la rampa el asiento no cambia, vaya la guía hacia la roca o hacia el hueco (CE-032-01 a 05, H1, H2 y CE-032-07,
bit a bit). En los extremos de ese tramo el desvío asentado pasa por 0, así que el eje es continuo (un quiebro, que redondean el suavizado de la
T35 y las curvas de la 017); la banda se excava detrás de la cara con la envolvente escalonada de siempre (``pit_guide_insert``): más desmonte,
sin terraplén por ello. Una estación de una revuelta así puede quedar más lejos de su curva de nivel que el alcance de la búsqueda (la guía muy
detrás de la cara): si la cara está por encima de su rasante en todo el barrido (en la roca), la curva de nivel se busca más allá, hacia el
hueco, por pasos de :data:`BEHIND_STEP_M` hasta :data:`BEHIND_REACH_M` (:func:`_behind`); si la estación no cae en el tramo de una revuelta
detrás de la cara, se rechaza como siempre (``des.pit_guide_no_contour``). El borde ``edge`` de esas estaciones es el de la banda del lado del
hueco, ``eje − W/2·normal``. El desvío máximo sigue contando hacia el hueco. En «dentro» nada cambia. La isla de esas revueltas
(:func:`behind_switchbacks`) es la roca entre los dos tramos: :func:`check_switchbacks` no le pide caer sobre la berma de debajo; los demás
rechazos de RF-032-15 (Rmín, la tangente, el límite) siguen.

**Rechazos** (``DesignError``, UI-09; nada se registra): la estación donde la cara no llega a la cota de la rasante a menos de la distancia de
búsqueda (el desvío máximo más el desplazamiento del eje más :data:`REACH_EXTRA_M`; ``des.pit_guide_no_contour``), el asiento que se aparta de
la guía más que el desvío máximo (``des.pit_guide_deviation``, con la estación donde más y el desvío que haría falta, CE-032-02) y el que no
converge (``des.pit_guide_seat_diverges``). Todo en float64, en el **marco local del primer vértice** de la guía (ADR-0005); la guía no se
modifica.

**Las curvas** (:func:`fit_curves`; A3). El eje asentado (la poligonal de sus estaciones) se simplifica a ``margin_m/2`` (Douglas–Peucker
de la 017: así el eje no se aparta del asentado más de la mitad del margen que el asiento dejó entre el borde de la banda y la curva de
nivel) y cada vértice se sustituye por un arco con las reglas de la 017, **llamándolas** (``road_axis.axis_of`` con R, Rmín y ``w`` del
perfil de pista; RF-017-13 y 14): el radio baja al que cabe si las tangentes no caben (aviso ``des.road_radius_reduced``) y, si el que cabe
es menor que Rmín, rechazo con el mensaje de la 017 (``des.road_radius_below_min``, con la capa de la guía, la rampa, el perfil, el vértice
del eje asentado —su estación más uno—, los tramos, el radio que cabría y el lugar): **no baja de Rmín**.

**El suavizado** (:func:`smooth`, :func:`smooth_steps`; RF-032-05 con la DIFF-032d, spec 0.5; T35). La curva de nivel de la cara general de una
corta real tiene esquinas y tramos cortos (de 2 a 6 m: la cara sale de la rejilla y de las polilíneas de la 018) y el eje asentado las copia en
sus estaciones; la simplificación a ``margin_m/2`` no las borra y la 017 rechazaba el eje por el radio. Por eso, **antes** de las curvas, en
cada tramo entre revueltas cuyas curvas no caben (``road_axis.axis_of`` con ``reject_below_minimum=False``: ``Axis.below_minimum`` no vacío),
el eje se suaviza; donde caben, no se toca (el mismo :class:`Seat`, bit a bit). El método (decisión de la tarea, revisable): sobre los vértices
que deja la simplificación, **el de menor radio** que cabe se trata primero; la primera vez, se le añaden como vértices las estaciones de sus
dos tramos a menos de R de él (sin moverlas), para que el quiebro se reparta cerca de donde está; luego se lleva **lo menos posible** (bisección
de ``λ`` de 0 a 1) por la normal de su estación hacia la cuerda de sus dos vecinos, hasta que ni él ni ellos queden por debajo de Rmín; si ni
llevándolo entero caben, se quita (el eje va por la cuerda). Se repite hasta que todo cabe (tras ``4·n`` intentos, solo se quitan: termina).
Las estaciones entre dos vértices que se movieron o entre los que se quitó uno, a más de ``margin_m/4`` del eje nuevo, pasan a él por su normal.
Cada vuelta (hasta :data:`SMOOTH_ROUNDS`) se comprueba con la simplificación de :func:`fit_curves`; si el tramo no llega a caber, queda como
estaba y :func:`fit_curves` lo rechaza como siempre. Los extremos de cada tramo (el comienzo, el final y los **vértices de revuelta**) no se
mueven. El eje suavizado no es el óptimo (el problema no es convexo), sino el más próximo que da esta regla. El **desvío** de cada estación
movida es su distancia a la guía con el signo de la normal; si alguno pasa del desvío máximo, ``des.pit_guide_smooth_deviation`` con la
estación donde más, su lugar y el desvío que haría falta (al milímetro, por arriba). La **rasante** se pone sobre la abscisa del eje suavizado
(``levels`` o ``z₀ + g·s`` hasta la tope, la del asiento); el borde se mueve con el eje. Lo que el suavizado lleva hacia el hueco deja la banda
por encima de la cara —el hallazgo de terraplén de RF-032-16 lo da con su volumen— y lo que lleva hacia la roca lo excava la inserción —el
desmonte de RF-032-20—: no hace falta nada aparte. Por pasos (RNF-032-04): cede el hilo entre llamadas a la 017. ``road_axis.plan_of_line`` da, en
cada estación del eje con curvas, la abscisa del eje asentado que le corresponde y su cota. Un **vértice de revuelta** no se redondea aquí
(A4, T07): el eje se parte en la estación más cercana al vértice de la guía y cada tramo se forma aparte. En una cara escalonada (no la
general) el eje asentado salta cada berma en un tramo de ``w`` m: la simplificación a ``margin_m/2`` no borra ese salto, y si en él no cabe
Rmín, se rechaza como cualquier otro vértice.

**La rasante** (:func:`level_line`, :func:`guide_axis`; A4). Sobre la abscisa del eje: ``z₀ + g·s`` fuera de los rellanos; cada rellano
intermedio, horizontal y de su longitud, desde donde la rasante alcanza su cota (o desde su abscisa, si se dio así), en el orden de sus
abscisas; la cota tope con la pendiente g; el rellano final, a la tope; y la tope hasta el final del eje. Con ``kv_m``, cada cambio de
pendiente se une con una parábola de longitud ``kv·|Δg|`` centrada en el vértice, que tiene que caber en los dos tramos que une. La
rasante sin acuerdos es también la **provisional del asiento** (``seat(…, levels=…)``, A2). :func:`guide_axis` la pone **sobre la abscisa
del eje con curvas** (no la cota interpolada de ``plan_of_line``, que no ve los cambios de pendiente) y comprueba el eje con las reglas del
eje 3D de la 017 (``road_gradient.check_axis_3d``, RF-017-18): cada tramo sobre pd avisa (``des.pit_guide_gradient``) y la media sobre pm
avisa (``des.pit_ramp_mean_gradient``) y pide la confirmación de RF-017-17 (``pit_ramp.confirm_mean``, la de la 018); el eje **no se
corrige**. Rechazos: ``des.pit_guide_landing_place``, ``des.pit_guide_axis_short`` y ``des.pit_guide_vertical_curve``.

**La revuelta en rellano** (:func:`switchback_turns`, :func:`check_switchbacks`; A4, RF-032-13 y 15). Los vértices de revuelta se dan por
su número en la capa (H-5) y :func:`check_switchback_vertices` los comprueba antes de asentar (``des.pit_guide_switchback_vertex``, N-7). El
asiento hace de cada uno una estación y da a cada tramo entre revueltas **su** lado de la roca (una guía que se invierte la tiene a un lado y
luego al otro); el eje con curvas se parte en ellos (A3). En cada uno, el eje es un **arco de radio de eje** ``Re = Ri + W/2 + Δ`` tangente al
último tramo recto que llega y al primero que sale (tangente ``T = Re·tan(|δ|/2)``, longitud ``Re·|δ|``, centro del lado del giro) si esa
tangente cabe en los tramos rectos; si no (una revuelta de casi 180° entre dos tramos de una misma cara pide cientos de metros), **una
bombilla** (T29; decisión técnica de la sesión principal, revisable, que no cambia ningún RF): el arco principal de radio de eje ``Re``
alrededor de un centro en la bisectriz interior del vértice, unido a cada tramo por una **contracurva** de radio Rmín del perfil de pista
(la de la 017) tangente al tramo y, por fuera, al círculo principal; el centro, el más próximo al vértice tal que el arco principal no pasa
del vértice y las bandas de los dos tramos no se solapan donde el eje los deja (:func:`_bulb`). La pendiente ``g_r`` de la revuelta va en
el arco principal (0 %: rellano a la cota donde empieza); las contracurvas llevan la del tramo. :func:`guide_axis` mete la revuelta entera
en el eje entre los tramos recortados en su tangente, con estaciones cada ``w`` m. **La isla**, el círculo de radio ``Ri`` del mismo centro, tiene que caer sobre la
**berma de debajo** (la más alta que no pasa de la cota de entrada): la cara a esa cota en todo el círculo, medida por rayos desde el centro
con la tolerancia que se dé (media celda en la rejilla). Rechazos, con cuál, por qué, lo necesario, lo disponible y el lugar:
``des.pit_guide_switchback_radius`` (``Re`` < Rmín: no baja de Rmín, D-5), ``_angle`` (sin giro o de 180°), ``_tangent`` (ni la tangente
del arco único ni la de la bombilla caben en el tramo recto: se dice la menor), ``_island``, ``_outside`` (la banda del arco principal, de
``Ri`` a ``Re + W/2``, fuera del límite) y ``_place`` (la
revuelta empieza dentro del rellano anterior o pasaría de la tope).

**La banda** (:func:`band_of`, :func:`band_cells`; A5, RF-032-14). Semiancho ``W/2`` a cada lado del eje; en el arco principal de una
revuelta, ``W/2 + Δ`` por dentro (del lado del giro: de ``Ri`` a ``Re + W/2``; las contracurvas, ``W/2``); en un **apartadero**, su ancho más del lado de la roca de su tramo (``Seat.rocks``), a lo
largo de su longitud y horizontal a su cota (la dada, desde donde la rasante la alcanza por primera vez, o la de la rasante en su abscisa); en
el **rellano final**, el ancho pedido (lo que pasa de ``W``, del lado de la roca). Las estaciones de la banda son las del eje más los extremos
de esos tramos y las intercaladas en los arcos (:data:`ARC_STEP_DEG`), con una estación **repetida** donde el ancho cambia de golpe (el de
antes y el de después). Los bordes, con ``pit_ramp.Band`` (horizontales en su anchura, a la cota de la rasante); el polígono, con
``pit_band.band_polygon`` sin margen; las celdas, las de **centro dentro** (D-16 de la 013) con la cota de la rasante en la abscisa de su punto
más próximo del eje (``quarry.axis_abscissa``, la regla de los corredores de la 014; donde esa regla no la da —la unión redonda de fuera
de un vértice antes del plano del principio del eje o después del de su final, que en un eje que da la vuelta cae en medio de la banda—, la
del punto más próximo de su poligonal, T30) y, en un apartadero, la suya. Rechazo:
``des.pit_guide_turnout_place`` (el apartadero que no cabe entero en un tramo del eje entre sus extremos y las revueltas).

**El borde de la banda con su cota** (``BandCells.rings``; A6 y A7). La inserción siembra también un anillo de celdas justo fuera de la
banda con su valor exacto (``pit_guide_insert``): para eso :func:`band_cells` da el polígono de la banda con la cota de cada vértice (la de
la rasante en su estación, lineal a lo largo de cada lado; la de su apartadero en los vértices ensanchados de uno) y deja en su ventana el
ancho de ese anillo (``pit_guide_insert.RING_CELLS``).

**El lado del hueco** (``GuideBand.hollow``, ``BandCells.hollow``; A8, RF-032-12, T11). El caballón rebaja una franja del lado del hueco
del borde de la banda: :func:`band_of` da, por tramo entre estaciones, qué borde mira al hueco (el contrario del de la roca de su tramo,
``Seat.rocks``; en el arco de una revuelta, el que mira al hueco de los dos tramos que une: el exterior al empezar y el interior al acabar,
nunca la cara de la roca del tramo de encima) y :func:`band_cells`, qué lados de su borde son de ese borde (no los extremos de la banda).

Python puro (nivel 8): numpy y lo de ``design``.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING

import numpy as np

from ..gis.grid import Grid
from .messages import DesignError
from .params import PIT_GUIDE_MODES, PitRampParam, pitramp_key
from .pit_band import band_polygon
from .pit_guide import Guide
from .pit_guide_insert import RING_CELLS
from .pit_ramp import Band
from .preview import Notice
from .quarry import axis_abscissa
from .road_axis import Axis, LinePlan, RadiusBelowMinimum, axis_of, plan_of_line, stations_for
from .road_gradient import check_axis_3d, mean_gradient
from .road_section import sample_terrain
from .zones import cells_inside, to_cell_units

if TYPE_CHECKING:
    from .road_axis import Curve
    from .road_profiles import RoadProfile

__all__ = [
    "ARC_STEP_DEG",
    "BAND_SIDES",
    "BEHIND_REACH_M",
    "BEHIND_STEP_M",
    "CONVERGED_M",
    "FACE_CELL_M",
    "ISLAND_RAYS",
    "MARGIN_TOWARD_ROCK",
    "MAX_ITERATIONS",
    "REACH_EXTRA_M",
    "SCAN_M",
    "SEAT_BLOCK",
    "SMOOTH_ROUNDS",
    "BandCells",
    "CurvedAxis",
    "Face",
    "GuideAxis",
    "GuideBand",
    "LevelLine",
    "PlacedLanding",
    "PlacedTurnout",
    "Seat",
    "SwitchbackTurn",
    "VerticalCurve",
    "band_cells",
    "band_of",
    "behind_switchbacks",
    "check_switchback_vertices",
    "check_switchbacks",
    "fit_curves",
    "general_face",
    "grid_face",
    "guide_axis",
    "level_line",
    "seat",
    "seat_steps",
    "smooth",
    "smooth_steps",
    "switchback_turns",
]

Face = Callable[[np.ndarray], np.ndarray]
"""La cara de la corta sin rampa: la cota (m) en los puntos absolutos ``(…, 2)`` de planta, de la forma ``(…)``; ``NaN`` sin dato."""

CONVERGED_M = 1e-3
"""La iteración del asiento termina cuando ninguna abscisa del eje se mueve más que esto (m; plan A2)."""
MAX_ITERATIONS = 10
"""El tope de vueltas de la iteración del asiento (plan A2); sin converger, ``des.pit_guide_seat_diverges``."""
SCAN_M = 0.25
"""El paso (m) del barrido de la normal con que se busca la curva de nivel antes de la bisección."""
REACH_EXTRA_M = 10.0
"""Lo que se busca por la normal (m) más allá del desvío máximo y del desplazamiento del eje, para decir el desvío que haría falta."""
MARGIN_TOWARD_ROCK: Mapping[str, float] = MappingProxyType({"widen": 1.0, "inside": -1.0})
"""El sentido del margen de cada modo (+1 hacia la roca, −1 hacia el hueco; RF-032-01 y 04 con la DIFF-032b, spec 0.4): hacia la roca en
«ampliar» (toda la banda en desmonte) y hacia el hueco en «dentro» (la banda sobre lo que se deja, sin excavar la franja del margen)."""
_BISECTIONS = 40
"""Las bisecciones del cruce: ``SCAN_M/2⁴⁰`` < 10⁻¹² m."""
_VERTEX_TOL_M = 1e-9
"""Una estación a menos de esto (m) de un vértice interior de la guía está en él (su normal, la bisectriz)."""
_DEVIATION_TOL_M = 1e-9
"""La tolerancia (m) del desvío real frente al máximo."""


@dataclass(frozen=True, slots=True, eq=False)
class Seat:
    """El eje asentado en la cara por estaciones (A2), todo en absolutas float64 de solo lectura: la abscisa de la guía ``sigma`` (m), el punto
    de la guía ``guide`` y su normal unitaria hacia la roca ``normal``, el punto ``contour`` de la curva de nivel, el borde asentado ``edge`` (del
    lado del hueco en «ampliar», del de la roca en «dentro»), el eje ``axis``, su desvío con signo respecto de la guía ``offset`` (m, + hacia la
    roca), la abscisa del eje ``s`` (m) y su cota ``z`` (m); ``iterations``, las vueltas hasta converger; ``rock``, el lado de la roca
    (``"right"`` o ``"left"`` del sentido de la guía; el del primer tramo); ``mode``, el modo; ``rocks``, el lado de la roca de cada tramo
    entre revueltas (T07: una guía que se invierte en una revuelta la tiene a un lado en un tramo y al otro en el siguiente); ``smoothed``, las
    estaciones que movió el suavizado (T35; ``axis``, ``edge``, ``offset``, ``s`` y ``z`` son entonces los del eje suavizado); ``behind``, las
    estaciones donde el asiento puso el eje **en la guía**, detrás de la cara (T36, DIFF-032e: en «ampliar», la guía del lado de la roca del
    eje asentado; su desvío es 0 y su ``edge``, el borde de la banda del lado del hueco, ``axis − W/2·normal``)."""

    sigma: np.ndarray
    guide: np.ndarray
    normal: np.ndarray
    contour: np.ndarray
    edge: np.ndarray
    axis: np.ndarray
    offset: np.ndarray
    s: np.ndarray
    z: np.ndarray
    iterations: int
    rock: str
    mode: str
    rocks: tuple[str, ...] = ()
    smoothed: tuple[int, ...] = ()
    behind: tuple[int, ...] = ()

    @property
    def deviation_m(self) -> float:
        """El desvío máximo real del eje respecto de la guía (m; RF-032-19)."""
        return float(np.max(np.abs(self.offset)))

    @property
    def length_m(self) -> float:
        """La longitud del eje asentado (m)."""
        return float(self.s[-1])


def grid_face(surface: np.ndarray, grid: Grid) -> Face:
    """La cara de una superficie de la rejilla ``grid`` (``(nrows, ncols)``, m; ``NaN`` sin dato) por interpolación bilineal entre los cuatro
    centros de celda vecinos (``road_section.sample_terrain``, la regla de la 017; ``NaN`` fuera de los centros). La superficie no se copia ni
    se modifica."""
    values = np.asarray(surface, dtype=np.float64)
    if values.shape != (grid.nrows, grid.ncols):
        raise ValueError(f"la superficie de la cara es de la forma de la rejilla {(grid.nrows, grid.ncols)}, no {values.shape}")

    def face(points: np.ndarray) -> np.ndarray:
        p = np.asarray(points, dtype=np.float64)
        return sample_terrain(values, grid, p[..., 0], p[..., 1])

    return face


_FACE_CHUNK = 4096
"""Los puntos que se miden de una vez contra todos los tramos de una poligonal (la memoria de las distancias, puntos × tramos)."""
FACE_CELL_M = 8.0
"""El lado (m) de las celdas con que :func:`general_face` indexa cada polilínea: en cada celda, solo los tramos que pueden ser el más
próximo de alguno de sus puntos."""


class _Ring:
    """Una polilínea cerrada de la cara general, local y sin tramos nulos, con su índice por celdas de :data:`FACE_CELL_M` (perezoso: cada
    celda se mide la primera vez que un punto cae en ella). En cada celda, desde su centro ``c``: la distancia ``d_c`` a la polilínea, si
    ``c`` está dentro y los tramos a ``d_c + 2·h`` de ``c`` como mucho (``h``, media diagonal): el más próximo de cualquier punto de la celda
    está entre ellos (``d(p) ≤ d_c + h``). Si ``d_c > h`` la polilínea no entra en la celda y todos sus puntos están dentro o fuera como
    ``c``. Dentro o fuera de un punto, por el **tramo más próximo**: a la izquierda de él en un anillo antihorario (a la derecha en uno
    horario) si el más próximo cae dentro del tramo; en un vértice, dentro si el vértice es entrante."""

    def __init__(self, local: np.ndarray) -> None:
        step = np.roll(local, -1, axis=0) - local
        keep = (step * step).sum(axis=1) > 0.0
        self.start = local[keep]
        self.step = np.roll(self.start, -1, axis=0) - self.start
        self.length2 = (self.step * self.step).sum(axis=1)
        x, y = self.start[:, 0], self.start[:, 1]
        self.orient = 1.0 if float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) > 0.0 else -1.0
        before = np.roll(self.step, 1, axis=0)
        self.turn = self.orient * (before[:, 0] * self.step[:, 1] - before[:, 1] * self.step[:, 0])
        # El índice por celdas (T34): los códigos de las celdas ya medidas, ordenados, con el número de cada una (``slots``) y, por número,
        # la distancia de su centro, si su centro está dentro y sus tramos candidatos (``near[first:first + count]``, en orden creciente).
        self.codes = np.empty(0, dtype=np.int64)
        self.slots = np.empty(0, dtype=np.int64)
        self.far = np.empty(0, dtype=np.float64)
        self.centre_inside = np.empty(0, dtype=bool)
        self.first = np.empty(0, dtype=np.int64)
        self.count = np.empty(0, dtype=np.int64)
        self.near = np.empty(0, dtype=np.int64)

    def _nearest(self, points: np.ndarray, edges: np.ndarray, valid: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """``(distancia, dentro, distancias a cada tramo)`` de cada punto ``(n, 2)`` con sus tramos ``edges`` (``(n, m)`` índices, en orden
        creciente; el más próximo está entre ellos); ``valid`` (``(n, m)``), los que cuentan de cada fila (los demás, de relleno, no). En un
        empate, el primero de la fila (la regla de ``argmin``)."""
        start, step, length2 = self.start[edges], self.step[edges], self.length2[edges]
        rel = points[:, None, :] - start
        u = np.clip((rel[..., 0] * step[..., 0] + rel[..., 1] * step[..., 1]) / length2, 0.0, 1.0)
        gap = np.hypot(rel[..., 0] - u * step[..., 0], rel[..., 1] - u * step[..., 1])
        if valid is not None:
            gap[~valid] = np.inf
        best = np.argmin(gap, axis=1)
        pick = np.arange(len(points))
        k, at = edges[pick, best], u[pick, best]
        side = self.orient * (self.step[k, 0] * (points[:, 1] - self.start[k, 1]) - self.step[k, 1] * (points[:, 0] - self.start[k, 0]))
        vertex = np.where(at >= 1.0, (k + 1) % len(self.start), k)
        corner = (at <= 0.0) | (at >= 1.0)
        turn = self.turn[vertex]
        inside = np.where(corner & (turn != 0.0), turn < 0.0, side > 0.0)
        return gap[pick, best], inside, gap

    def _index(self, codes: np.ndarray) -> None:
        """Mide las celdas de ``codes`` (ordenados, sin repetir) que aún no están en el índice: desde el centro ``c`` de cada una, la distancia a
        la polilínea, si ``c`` está dentro y los tramos a ``d_c + 2·h`` de ``c`` como mucho, todas a la vez (por tandas de :data:`_FACE_WORK`
        distancias)."""
        known = np.searchsorted(self.codes, codes)
        found = known < len(self.codes)
        found[found] = self.codes[known[found]] == codes[found]
        new = codes[~found]
        if new.size == 0:
            return
        edges = len(self.start)
        everything = np.arange(edges)
        batch = max(1, _FACE_WORK // edges)
        far, centre_inside, counts, near = [], [], [], []
        for begin in range(0, len(new), batch):
            part = new[begin:begin + batch]
            keys = np.column_stack([part // _KEY_SPAN - _KEY_LIMIT, part % _KEY_SPAN - _KEY_LIMIT])
            centre = (keys.astype(np.float64) + 0.5) * FACE_CELL_M
            distance, inside, gap = self._nearest(centre, np.broadcast_to(everything, (len(part), edges)))
            close = gap <= (distance + 2.0 * _HALF_DIAGONAL_M + _VERTEX_TOL_M)[:, None]
            far.append(distance)
            centre_inside.append(inside)
            counts.append(close.sum(axis=1))
            near.append(np.nonzero(close)[1])
        count = np.concatenate(counts).astype(np.int64)
        first = len(self.near) + np.concatenate([[0], np.cumsum(count)[:-1]]).astype(np.int64)
        slots = len(self.far) + np.arange(len(new), dtype=np.int64)
        self.far = np.concatenate([self.far, *far])
        self.centre_inside = np.concatenate([self.centre_inside, *centre_inside])
        self.first = np.concatenate([self.first, first])
        self.count = np.concatenate([self.count, count])
        self.near = np.concatenate([self.near, *near]).astype(np.int64)
        codes_all = np.concatenate([self.codes, new])
        slots_all = np.concatenate([self.slots, slots])
        order = np.argsort(codes_all, kind="stable")
        self.codes, self.slots = codes_all[order], slots_all[order]

    def measure(self, points: np.ndarray, keys: np.ndarray, *, distance: bool) -> tuple[np.ndarray, np.ndarray]:
        """``(distancia, dentro)`` de los puntos ``(n, 2)`` de las celdas ``keys`` (``(n, 2)`` enteros); sin ``distance``, solo dentro (la
        distancia, ``NaN`` donde no hizo falta medirla)."""
        unique, inverse = cell_codes(keys)
        return self.measure_codes(points, unique, inverse, distance=distance)

    def measure_codes(self, points: np.ndarray, unique: np.ndarray, inverse: np.ndarray, *, distance: bool) -> tuple[np.ndarray, np.ndarray]:
        """:meth:`measure` con las celdas ya codificadas (:func:`cell_codes`): todos los puntos a la vez, cada uno contra los tramos candidatos
        de su celda en su orden (relleno el resto de la fila), y así las mismas distancias y el mismo dentro o fuera que celda a celda."""
        out = np.full(len(points), np.nan)
        if len(points) == 0:
            return out, np.zeros(0, dtype=bool)
        self._index(unique)
        cell = self.slots[np.searchsorted(self.codes, unique)][inverse]
        inside = self.centre_inside[cell].copy()
        need = np.arange(len(points)) if distance else np.flatnonzero(self.far[cell] <= _HALF_DIAGONAL_M)
        if need.size == 0:
            return out, inside
        need = need[np.argsort(cell[need], kind="stable")]
        widest = int(self.count[cell[need]].max())
        batch = max(1, _FACE_WORK // widest)
        for begin in range(0, len(need), batch):
            index = need[begin:begin + batch]
            mine = cell[index]
            count = self.count[mine]
            columns = np.arange(int(count.max()))
            valid = columns[None, :] < count[:, None]
            edges = self.near[self.first[mine][:, None] + np.minimum(columns[None, :], count[:, None] - 1)]
            out[index], inside[index], _gap = self._nearest(points[index], edges, valid)
        return out, inside


_HALF_DIAGONAL_M = FACE_CELL_M * math.sqrt(2.0) / 2.0
_FACE_WORK = 1 << 20
"""Las distancias punto–tramo que se calculan de una vez (la memoria de una tanda: unas decenas de MB)."""
_KEY_LIMIT = 1 << 30
"""Las celdas de la cara general, por su código entero: ``(kx + L)·2L + (ky + L)`` con ``|k| < L`` (en celdas de 8 m, ±8,6·10⁹ m)."""
_KEY_SPAN = 2 * _KEY_LIMIT


def cell_codes(keys: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Los códigos de las celdas ``keys`` (``(n, 2)`` enteros) sin repetir y ordenados, y el de cada punto (su posición en ellos).
    ``ValueError`` si una celda cae a más de ``_KEY_LIMIT`` celdas del origen (un error del programa: la cara es local)."""
    k = np.asarray(keys, dtype=np.int64).reshape(-1, 2)
    if k.size and int(np.abs(k).max()) >= _KEY_LIMIT:
        raise ValueError("un punto de la cara general cae demasiado lejos de su origen")
    unique, inverse = np.unique((k[:, 0] + _KEY_LIMIT) * _KEY_SPAN + (k[:, 1] + _KEY_LIMIT), return_inverse=True)
    return unique, inverse.ravel()


def general_face(lines: Sequence[tuple[float, np.ndarray]]) -> Face:
    """La **cara general** de una corta sin rampa (RF-032-04 con la DIFF-032c; ver el módulo) a partir de sus polilíneas ``lines``: pares
    ``(cota m, anillo (k, 2) absoluto)`` en cotas que suben y anillos **anidados** (cada uno dentro del siguiente), cerrados (sin repetir el
    primer vértice), en cualquier sentido. En «ampliar», los pies de los bancos de la 018 y la coronación; en «dentro», el pie del fondo y las
    crestas. En un punto entre el anillo ``k`` (fuera de él) y el ``k + 1`` (dentro), la cota reglada ``z_k + (z_k+1 − z_k)·d_k/(d_k +
    d_k+1)``, con ``d`` la distancia exacta a cada anillo (tramo a tramo): en anillos desplazados de un fondo convexo, la recta entre los dos.
    Dentro del primero, su cota; fuera del último, la suya; ``NaN`` en un punto que no es finito. Todo en el marco local del primer vértice
    del primer anillo (ADR-0005), con cada anillo indexado por celdas de :data:`FACE_CELL_M` (la cara se evalúa muchas veces en los mismos
    sitios: el barrido y la bisección del asiento). Las polilíneas no se modifican. ``ValueError`` (error del programa) con menos de dos
    polilíneas, cotas que no suben o un anillo de menos de tres vértices distintos o con algo que no es finito."""
    if len(lines) < 2:
        raise ValueError(f"la cara general necesita al menos dos polilíneas, no {len(lines)}")
    levels = np.array([float(level) for level, _ring in lines], dtype=np.float64)
    if not np.all(np.isfinite(levels)) or np.any(np.diff(levels) <= 0.0):
        raise ValueError(f"las cotas de las polilíneas de la cara general tienen que subir, no {levels.tolist()}")
    given = [np.asarray(ring, dtype=np.float64) for _level, ring in lines]
    for ring in given:
        if ring.ndim != 2 or ring.shape[1] != 2 or len(ring) < 3 or not np.all(np.isfinite(ring)):
            raise ValueError(f"cada polilínea de la cara general es un anillo (k ≥ 3, 2) finito, no uno de forma {ring.shape}")
    origin = given[0][0].copy()
    rings = [_Ring(ring - origin) for ring in given]
    if any(len(ring.start) < 3 for ring in rings):
        raise ValueError("cada polilínea de la cara general necesita al menos tres vértices distintos")
    count = len(rings)

    def face(points: np.ndarray) -> np.ndarray:
        p = np.asarray(points, dtype=np.float64)
        flat = p.reshape(-1, 2) - origin
        out = np.full(len(flat), np.nan)
        good = np.flatnonzero(np.all(np.isfinite(flat), axis=1))
        if good.size:
            here = flat[good]
            keys = np.floor(here / FACE_CELL_M).astype(np.int64)
            unique, inverse = cell_codes(keys)
            inside = np.stack([ring.measure_codes(here, unique, inverse, distance=False)[1] for ring in rings])
            outer = np.where(inside.any(axis=0), np.argmax(inside, axis=0), count)
            value = np.where(outer == 0, levels[0], levels[-1])
            for k in range(1, count):
                mine = np.flatnonzero(outer == k)
                if mine.size == 0:
                    continue
                part, where = np.unique(inverse[mine], return_inverse=True)
                codes = unique[part]
                d0, _ = rings[k - 1].measure_codes(here[mine], codes, where.ravel(), distance=True)
                d1, _ = rings[k].measure_codes(here[mine], codes, where.ravel(), distance=True)
                total = d0 + d1
                share = np.divide(d0, total, out=np.zeros_like(d0), where=total > 0.0)
                value[mine] = levels[k - 1] + (levels[k] - levels[k - 1]) * share
            out[good] = value
        return out.reshape(p.shape[:-1])

    return face


def _positive(value: float, what: str, *, zero: bool = False) -> float:
    number = float(value)
    if not math.isfinite(number) or number < 0.0 or (number == 0.0 and not zero):
        raise ValueError(f"{what} debe ser un número {'no negativo' if zero else 'positivo'} y finito, no {value!r}")
    return number


def _stations(points: np.ndarray, station_m: float, breaks: Sequence[int] = ()
              ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """``(σ, puntos, normales a la derecha, tramo, normales de los tramos)`` de las estaciones de la guía (``points``, locales): la normal del
    tramo; en un vértice interior, la bisectriz de las de sus dos tramos. Los vértices de revuelta (``breaks``, sus índices en ``points``)
    son también estaciones (si no lo son ya), para que el eje se parta exactamente en ellos (A3, A4): la estación interior más próxima, si
    está a menos de medio paso, **pasa** al vértice (no se añade otra a su lado). Una estación a centímetros del vértice se asentaría con la
    normal de su tramo y el vértice con la bisectriz: los dos puntos asentados pueden quedar cambiados de orden y el eje, con un tramo de
    centímetros que vuelve atrás, donde no cabe ninguna curva (``des.road_radius_below_min`` en un vértice que nadie dibujó)."""
    legs = np.diff(points, axis=0)
    lengths = np.hypot(legs[:, 0], legs[:, 1])
    units = legs / lengths[:, None]
    right = np.column_stack([units[:, 1], -units[:, 0]])
    cum = np.concatenate([[0.0], np.cumsum(lengths)])
    sigma = np.array(stations_for(float(cum[-1]), station_m))
    taken: set[float] = set()
    for j in breaks:
        near = int(np.argmin(np.abs(sigma - cum[j])))
        gap = abs(sigma[near] - cum[j])
        inner = 0 < near < len(sigma) - 1 and float(sigma[near]) not in taken
        if gap <= _VERTEX_TOL_M or (inner and gap < station_m / 2.0):
            sigma[near] = cum[j]
        else:
            sigma = np.sort(np.append(sigma, cum[j]))
        taken.add(float(cum[j]))
    leg = np.clip(np.searchsorted(cum, sigma, side="right") - 1, 0, len(legs) - 1)
    found = points[leg] + (sigma - cum[leg])[:, None] * units[leg]
    normals = right[leg].copy()
    for j in range(1, len(legs)):
        at = np.abs(sigma - cum[j]) <= _VERTEX_TOL_M
        if np.any(at):
            bisector = right[j - 1] + right[j]
            normals[at] = bisector / math.hypot(*bisector)
    return sigma, found, normals, leg, right


def check_switchback_vertices(guide: Guide, vertices: Sequence[int]) -> tuple[int, ...]:
    """Los índices en ``guide.points`` de los vértices de revuelta ``vertices`` (sus números en la capa, H-5; N-7). Cada uno tiene que ser
    el número de un **vértice interior** de la guía (no un extremo, ni uno que no existe, ni el repetido que se quitó al leerla) y van en el
    orden de la guía, sin repetirse; si no, ``DesignError`` ``des.pit_guide_switchback_vertex`` con el número y los que valen (RF-032-15;
    nada se registra)."""
    inner = guide.numbers[1:-1]
    found: list[int] = []
    for number in vertices:
        if number not in inner or (found and guide.numbers.index(number) <= found[-1]):
            raise DesignError("des.pit_guide_switchback_vertex", obj=f"Rampa «{guide.ramp}»",
                              field=pitramp_key(guide.code, PitRampParam.SWITCHBACKS), value=number, profile=guide.ramp, vertex=number,
                              vertices=", ".join(str(item) for item in inner) or "—")
        found.append(guide.numbers.index(number))
    return tuple(found)


SEAT_BLOCK = 16
"""Las estaciones que el asiento por pasos (:func:`seat_steps`) mide de una vez antes de mirar si cede el hilo (T34; RNF-032-04): cada
estación es independiente de las demás, así que partirlas no cambia nada."""


class _Pace:
    """Cuándo cede el hilo un cálculo por pasos: al pasar ``budget_s`` segundos desde la última vez (``inf``: nunca; 0: en cada bloque)."""

    def __init__(self, budget_s: float) -> None:
        self.budget_s = float(budget_s)
        self.since = time.perf_counter()

    def due(self) -> bool:
        if time.perf_counter() - self.since < self.budget_s:
            return False
        self.since = time.perf_counter()
        return True


def _blocks(count: int) -> range:
    return range(0, count, SEAT_BLOCK)


def _rock_side(face: Callable[[np.ndarray], np.ndarray], points: np.ndarray, right: np.ndarray, reach: float,
               pace: _Pace) -> Generator[None, None, float]:
    """+1 si la roca (la cara que sube) está a la derecha de la guía, −1 a la izquierda: el signo de la media, en las estaciones y a las
    distancias del barrido hasta ``reach``, de la cara a la derecha menos la cara a la izquierda (solo los pares con dato); +1 si no se puede
    decir (y la búsqueda dirá dónde no hay curva de nivel). Por bloques de estaciones, cediendo el hilo con ``pace``; la media, una sola vez
    sobre todas (la misma que sin partir)."""
    t = np.arange(SCAN_M, reach + SCAN_M / 2, SCAN_M)
    rises = []
    for begin in _blocks(len(points)):
        p, r = points[begin:begin + SEAT_BLOCK], right[begin:begin + SEAT_BLOCK]
        ahead = p[:, None, :] + t[None, :, None] * r[:, None, :]
        behind = p[:, None, :] - t[None, :, None] * r[:, None, :]
        rises.append(face(ahead) - face(behind))
        if pace.due():
            yield
    rise = np.concatenate(rises, axis=0) if rises else np.empty((0, len(t)))
    finite = rise[np.isfinite(rise)]
    return -1.0 if finite.size and float(np.mean(finite)) < 0.0 else 1.0


def _crossings(face: Callable[[np.ndarray], np.ndarray], points: np.ndarray, normals: np.ndarray, z: np.ndarray, shift: float,
               reach: float, pace: _Pace) -> Generator[None, None, tuple[np.ndarray, np.ndarray]]:
    """Por estación, el ``t`` de la normal (hacia la roca) de la curva de nivel ``z``: el último punto con la cara ≤ ``z`` antes de pasar de
    ``z``, el que deja el eje (``t + shift``) más cerca de la guía; ``NaN`` si no hay ninguno a ``± reach``. Barrido de :data:`SCAN_M` y
    bisección, a la vez en todas las estaciones de cada bloque de :data:`SEAT_BLOCK`, cediendo el hilo con ``pace``. Da también, por
    estación, si la cara está **por encima** de ``z`` (y con dato) en todo el barrido: la estación está en la roca (T36)."""
    t = np.arange(-reach, reach + SCAN_M / 2, SCAN_M)
    found_t = np.empty(len(z))
    rock = np.empty(len(z), dtype=bool)
    for begin in _blocks(len(z)):
        end = begin + SEAT_BLOCK
        p, n, level_z = points[begin:end], normals[begin:end], z[begin:end]
        level = face(p[:, None, :] + t[None, :, None] * n[:, None, :])
        below = level <= level_z[:, None]
        above = level > level_z[:, None]
        rock[begin:end] = np.all(above, axis=1)
        starts = below[:, :-1] & above[:, 1:]
        cost = np.where(starts, np.abs(t[None, :-1] + shift), np.inf)
        pick = np.argmin(cost, axis=1)
        found = np.isfinite(cost[np.arange(len(level_z)), pick])
        lo, hi = t[pick].copy(), t[pick + 1].copy()
        for _ in range(_BISECTIONS):
            mid = 0.5 * (lo + hi)
            low = face(p + mid[:, None] * n) <= level_z
            lo, hi = np.where(low, mid, lo), np.where(low, hi, mid)
        found_t[begin:end] = np.where(found, lo, np.nan)
        if pace.due():
            yield
    return found_t, rock


BEHIND_STEP_M = 1.0
"""El paso (m) con que se busca, hacia el hueco y más allá del alcance del asiento, la curva de nivel de una estación que está en la roca
(T36): solo hace falta saber que está ahí (el eje va entonces por la guía); su punto exacto, por bisección."""
BEHIND_REACH_M = 1000.0
"""Hasta dónde (m, más allá del alcance del asiento) se busca hacia el hueco la curva de nivel de una estación en la roca (T36); sin
encontrarla, ``des.pit_guide_no_contour`` como siempre."""
_BEHIND_CHUNK = 64
"""Los puntos de :data:`BEHIND_STEP_M` que se miden de una vez por estación en esa búsqueda (casi siempre basta el primer tramo)."""


def _behind(face: Callable[[np.ndarray], np.ndarray], points: np.ndarray, normals: np.ndarray, z: np.ndarray, reach: float,
            pace: _Pace) -> Generator[None, None, np.ndarray]:
    """Por estación (en la roca: la cara por encima de ``z`` en todo ``± reach``), el ``t`` de la curva de nivel ``z`` hacia el hueco (``t <
    −reach``): el primer punto con la cara ≤ ``z`` yendo de ``−reach`` hacia el hueco por pasos de :data:`BEHIND_STEP_M`, con la cara por
    encima de ``z`` (y con dato) en todos los de antes, afinado por bisección (el último punto con la cara ≤ ``z`` antes de pasar de ella,
    como en :func:`_crossings`); ``NaN`` si no lo hay hasta :data:`BEHIND_REACH_M` más allá o si antes falta el dato. Por bloques de
    :data:`SEAT_BLOCK` estaciones y tramos de :data:`_BEHIND_CHUNK` puntos, cediendo el hilo con ``pace``."""
    found_t = np.full(len(z), np.nan)
    limit = -reach - BEHIND_REACH_M
    for begin in _blocks(len(z)):
        end = begin + SEAT_BLOCK
        p, n, level_z = points[begin:end], normals[begin:end], z[begin:end]
        open_ = np.ones(len(level_z), dtype=bool)
        near = -reach
        while np.any(open_) and near > limit:
            t = near - BEHIND_STEP_M * np.arange(1, _BEHIND_CHUNK + 1)
            t = t[t >= limit] if np.any(t >= limit) else np.array([limit])
            mine = np.flatnonzero(open_)
            level = face(p[mine][:, None, :] + t[None, :, None] * n[mine][:, None, :])
            below = level <= level_z[mine][:, None]
            above = level > level_z[mine][:, None]
            first_below = np.where(below.any(axis=1), below.argmax(axis=1), len(t))
            first_other = np.where((~above).any(axis=1), (~above).argmax(axis=1), len(t))
            hit = (first_below < len(t)) & (first_below == first_other)
            open_[mine[first_other < len(t)]] = False
            if np.any(hit):
                k = first_below[hit]
                lo = t[k].copy()
                hi = np.where(k > 0, t[np.maximum(k - 1, 0)], near)
                q, m, lz = p[mine[hit]], n[mine[hit]], level_z[mine[hit]]
                for _ in range(_BISECTIONS):
                    mid = 0.5 * (lo + hi)
                    low = face(q + mid[:, None] * m) <= lz
                    lo, hi = np.where(low, mid, lo), np.where(low, hi, mid)
                found_t[begin + mine[hit]] = lo
            near = float(t[-1])
            if pace.due():
                yield
    return found_t


def _behind_stretches(offset: np.ndarray, vertices: Sequence[int], half: float) -> np.ndarray:
    """Las estaciones que van por la guía (DIFF-032e, T36; spec 0.7): de cada estación de vértice de revuelta ``vertices`` cuyo desvío
    asentado ``offset`` (por estación; negativo, la guía del lado de la roca del eje asentado) deja la guía **fuera de la banda asentada**
    (``offset < −half``, con ``half`` = W/2), el tramo continuo de estaciones alrededor de ella con la guía del lado de la roca
    (``offset < 0``)."""
    rock_side = offset < 0.0
    found = np.zeros(len(offset), dtype=bool)
    for k in vertices:
        if not offset[k] < -half or found[k]:
            continue
        lo, hi = k, k
        while lo > 0 and rock_side[lo - 1]:
            lo -= 1
        while hi < len(rock_side) - 1 and rock_side[hi + 1]:
            hi += 1
        found[lo:hi + 1] = True
    return found


def _frozen(array: np.ndarray) -> np.ndarray:
    found = np.array(array, dtype=np.float64)
    found.flags.writeable = False
    return found


def seat(guide: Guide, face: Face, *, gradient_pct: float, deviation_m: float, margin_m: float, half_width_m: float, mode: str,
         station_m: float, levels: Callable[[np.ndarray], np.ndarray] | None = None, switchbacks: Sequence[int] = ()) -> Seat:
    """El asiento de :func:`seat_steps` de una vez (sin ceder el hilo): el mismo, bit a bit."""
    work = seat_steps(guide, face, gradient_pct=gradient_pct, deviation_m=deviation_m, margin_m=margin_m, half_width_m=half_width_m, mode=mode,
                      station_m=station_m, levels=levels, switchbacks=switchbacks, budget_s=math.inf)
    while True:
        try:
            next(work)
        except StopIteration as done:
            return done.value


def seat_steps(guide: Guide, face: Face, *, gradient_pct: float, deviation_m: float, margin_m: float, half_width_m: float, mode: str,
               station_m: float, levels: Callable[[np.ndarray], np.ndarray] | None = None, switchbacks: Sequence[int] = (),
               budget_s: float) -> Generator[None, None, Seat]:
    """El eje de la rampa de ``guide`` asentado en la cara ``face`` (A2 con la DIFF-032a; el método, en el módulo): la rasante sube con
    ``gradient_pct`` (%) desde la cota de arranque de la guía hasta la tope; ``deviation_m``, el desvío máximo del eje respecto de la guía (m);
    ``margin_m``, el margen del borde de la banda (m); ``half_width_m``, el semiancho de la banda ``W/2`` (m); ``mode``, ``"widen"`` («ampliar»)
    o ``"inside"`` («dentro»); ``station_m``, el paso de las estaciones (m, el de la 017); ``levels``, la rasante provisional (la cota en
    cada abscisa del eje; A4: :meth:`LevelLine.at` con ``curves=False``, con sus rellanos), y sin ella ``z₀ + g·s`` hasta la tope.
    ``switchbacks``, los números en la capa de los vértices de revuelta (T07; :func:`check_switchback_vertices` los comprueba antes de
    nada): cada uno es una estación, cada tramo entre revueltas tiene **su** lado de la roca y la normal del vértice es la bisectriz de las
    normales hacia la roca de sus dos tramos. **Por pasos** (T34; RNF-032-04): cede el hilo (``yield``) cuando pasan ``budget_s`` segundos, por
    vuelta y por bloques de :data:`SEAT_BLOCK` estaciones, y devuelve el :class:`Seat` (el mismo, bit a bit, que sin ceder). En «ampliar», el
    tramo continuo de una revuelta detrás de la cara va por la guía (T36, DIFF-032e; ``Seat.behind``; el método, en el módulo). Rechaza con
    ``des.pit_guide_switchback_vertex``, ``des.pit_guide_no_contour``,
    ``des.pit_guide_deviation`` o ``des.pit_guide_seat_diverges``; un valor fuera de su dominio es un error del programa (``ValueError``)."""
    breaks = check_switchback_vertices(guide, switchbacks)
    if mode not in PIT_GUIDE_MODES:
        raise ValueError(f"el modo de la rampa por guía es {' o '.join(PIT_GUIDE_MODES)}, no {mode!r}")
    gradient = _positive(gradient_pct, "la pendiente") / 100.0
    allowed = _positive(deviation_m, "el desvío máximo", zero=True)
    margin = _positive(margin_m, "el margen", zero=True)
    half = _positive(half_width_m, "el semiancho de la banda")
    step = _positive(station_m, "el paso de las estaciones")
    origin = np.array(guide.points[0], dtype=np.float64)
    local = np.asarray(guide.points, dtype=np.float64) - origin

    def local_face(points: np.ndarray) -> np.ndarray:
        return np.asarray(face(points + origin), dtype=np.float64)

    start, top = float(guide.start_m), float(guide.top_m)

    def rasante(s: np.ndarray) -> np.ndarray:
        if levels is not None:
            return np.asarray(levels(s), dtype=np.float64)
        return np.minimum(start + gradient * s, top)

    margin_shift = MARGIN_TOWARD_ROCK[mode] * margin
    shift = margin_shift + (half if mode == "widen" else -half)
    reach = allowed + abs(shift) + REACH_EXTRA_M
    sigma, points, right, leg, leg_right = _stations(local, step, breaks)
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(local, axis=0).T))])
    run = np.searchsorted(np.asarray(breaks, dtype=np.intp), leg, side="right")
    corner = np.zeros(len(sigma), dtype=bool)
    for j in breaks:
        corner |= np.abs(sigma - cum[j]) <= _VERTEX_TOL_M
    pace = _Pace(budget_s)
    sides = []
    for k in range(len(breaks) + 1):
        own = (run == k) & ~corner
        own = own if np.any(own) else run == k
        sides.append((yield from _rock_side(local_face, points[own], right[own], reach, pace)))
    normals = np.asarray(sides)[run][:, None] * right
    for k, j in enumerate(breaks):
        bisector = sides[k] * leg_right[j - 1] + sides[k + 1] * leg_right[j]
        size = math.hypot(*bisector)
        normals[np.abs(sigma - cum[j]) <= _VERTEX_TOL_M] = bisector / size if size > _VERTEX_TOL_M else sides[k + 1] * leg_right[j]
    side = sides[0]
    field = pitramp_key(guide.code, PitRampParam.DEVIATION)
    excavated = mode == "widen" and bool(breaks)
    vertex_stations = [int(np.flatnonzero(np.abs(sigma - cum[j]) <= _VERTEX_TOL_M)[0]) for j in breaks]
    s = sigma.copy()
    moved = math.inf
    for iteration in range(1, MAX_ITERATIONS + 1):
        z = rasante(s)
        ts, rock = yield from _crossings(local_face, points, normals, z, shift, reach, pace)
        behind = np.zeros(len(ts), dtype=bool)
        if excavated:  # DIFF-032e (T36): las revueltas excavadas detrás de la cara y su tramo continuo con la guía del lado de la roca
            deep = np.flatnonzero(np.isnan(ts) & rock)
            if deep.size:
                ts[deep] = yield from _behind(local_face, points[deep], normals[deep], z[deep], reach, pace)
            behind = _behind_stretches(ts + shift, vertex_stations, half)
            ts[deep[~behind[deep]]] = np.nan  # fuera de esos tramos, como siempre: sin curva de nivel a su alcance
        missing = np.flatnonzero(np.isnan(ts))
        if missing.size:
            k = int(missing[0])
            raise DesignError("des.pit_guide_no_contour", obj=f"Rampa «{guide.ramp}»", field=field, value=allowed, profile=guide.ramp,
                              station=k, sigma=round(float(sigma[k]), 3), z=round(float(z[k]), 3), reach=round(reach, 3),
                              **_place(points[k] + origin))
        offset = ts + shift
        offset[behind] = 0.0
        axis = points + offset[:, None] * normals
        s_new = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(axis, axis=0).T))])
        moved = float(np.max(np.abs(s_new - s)))
        if moved <= CONVERGED_M:
            k = int(np.argmax(np.abs(offset)))
            if abs(offset[k]) > allowed + _DEVIATION_TOL_M:
                raise DesignError("des.pit_guide_deviation", obj=f"Rampa «{guide.ramp}»", field=field, value=allowed, profile=guide.ramp,
                                  station=k, sigma=round(float(sigma[k]), 3), z=round(float(z[k]), 3),
                                  needed=round(float(abs(offset[k])), 3), **_place(points[k] + origin))
            contour = points + ts[:, None] * normals
            edge = contour + margin_shift * normals
            edge[behind] = axis[behind] - half * normals[behind]
            return Seat(_frozen(sigma), _frozen(points + origin), _frozen(normals), _frozen(contour + origin),
                        _frozen(edge + origin), _frozen(axis + origin), _frozen(offset), _frozen(s_new),
                        _frozen(rasante(s_new)), iteration, "right" if side > 0 else "left", mode,
                        tuple("right" if item > 0 else "left" for item in sides), behind=tuple(int(k) for k in np.flatnonzero(behind)))
        s = s_new
    raise DesignError("des.pit_guide_seat_diverges", obj=f"Rampa «{guide.ramp}»", field=pitramp_key(guide.code, PitRampParam.GUIDE),
                      value=guide.fid, profile=guide.ramp, iterations=MAX_ITERATIONS, moved=round(moved, 3), tolerance=CONVERGED_M,
                      **_place(guide.points[0]))


def _place(point: np.ndarray) -> dict[str, float]:
    return {"x": round(float(point[0]), 2), "y": round(float(point[1]), 2)}


# --- Las curvas horizontales (A3; T05) -----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class CurvedAxis:
    """El eje de la rampa con sus curvas horizontales (A3; RF-032-05): un tramo por cada trozo del eje asentado entre dos vértices de
    revuelta (uno solo sin revueltas), cada uno un eje de la 017 (``runs``, :class:`~design.road_axis.Axis`: rectas y arcos, sus estaciones
    cada ``w`` m, sus curvas y sus desviaciones) con la línea asentada en sus estaciones (``lines``, :class:`~design.road_axis.LinePlan`: la
    abscisa del eje asentado que corresponde a cada estación y su cota); ``first``, la estación del asiento donde empieza cada tramo;
    ``switchbacks``, la estación del asiento de cada vértice de revuelta (sin redondear: el final de un tramo y el comienzo del siguiente);
    ``simplify_m``, la tolerancia de la simplificación (``margin_m/2``); ``notices``, los avisos de la 017 (``des.road_radius_reduced``) con
    el vértice del eje asentado."""

    runs: tuple[Axis, ...]
    lines: tuple[LinePlan, ...]
    first: tuple[int, ...]
    switchbacks: tuple[int, ...]
    simplify_m: float
    notices: tuple[Notice, ...]

    @property
    def length_m(self) -> float:
        """La longitud del eje con curvas (m): la suma de sus tramos."""
        return math.fsum(run.length_m for run in self.runs)

    @property
    def starts_m(self) -> tuple[float, ...]:
        """La abscisa (m) donde empieza cada tramo en el eje entero."""
        found, at = [], 0.0
        for run in self.runs:
            found.append(at)
            at += run.length_m
        return tuple(found)

    @property
    def curve_count(self) -> int:
        """El número de curvas (sin las revueltas, que son de la T07)."""
        return sum(run.curve_count for run in self.runs)

    @property
    def min_radius_m(self) -> float | None:
        """El radio mínimo real de las curvas (m); ``None`` sin curvas."""
        return min((run.min_radius_m for run in self.runs if run.min_radius_m is not None), default=None)

    @property
    def deviation_m(self) -> float:
        """La desviación máxima (m) del eje con curvas frente al asentado (la de la 017: simplificación más arcos; una cota)."""
        return max(run.deviation_m for run in self.runs)


def _switchback_stations(guide: Guide, seated: Seat, switchbacks: Sequence[int]) -> tuple[int, ...]:
    """La estación del asiento de cada vértice de revuelta (``switchbacks``, sus números en la capa): la de abscisa de la guía más cercana
    al vértice. ``ValueError`` (error del programa: la T07 rechaza antes con su campo) si un número no es un vértice interior de la guía o dos
    caen en la misma estación o en un extremo."""
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(np.asarray(guide.points, dtype=np.float64), axis=0).T))])
    sigma = np.asarray(seated.sigma, dtype=np.float64)
    found: list[int] = []
    for number in switchbacks:
        if number not in guide.numbers[1:-1]:
            raise ValueError(f"la revuelta en el vértice {number!r} no es un vértice interior de la guía {guide.numbers}")
        k = int(np.argmin(np.abs(sigma - cum[guide.numbers.index(number)])))
        if not 0 < k < len(sigma) - 1 or (found and k <= found[-1]):
            raise ValueError(f"la revuelta en el vértice {number} cae en la estación {k} del asiento: en un extremo o en la de otra revuelta")
        found.append(k)
    return tuple(found)


def fit_curves(guide: Guide, seated: Seat, profile: RoadProfile, *, margin_m: float, layer: str, switchbacks: Sequence[int] = ()) -> CurvedAxis:
    """Las curvas horizontales del eje asentado ``seated`` de ``guide`` (A3; RF-032-05; el método, en el módulo) con el radio R, el mínimo
    Rmín y el paso ``w`` del perfil de pista ``profile``: simplificado a ``margin_m/2`` y con las reglas de la 017 (``road_axis.axis_of``),
    partido en los vértices de revuelta ``switchbacks`` (sus números en la capa; no se redondean). ``layer``, el nombre de la capa de la guía
    (para el rechazo). Si en algún vértice solo cabe un radio menor que Rmín, ``DesignError`` ``des.road_radius_below_min`` (el de la 017) con
    el de menor radio de todo el eje; nada se modifica. ``ValueError`` si un valor está fuera de su dominio (un error del programa)."""
    tolerance = _positive(margin_m, "el margen", zero=True) / 2.0
    count = len(seated.sigma)
    breaks = _switchback_stations(guide, seated, switchbacks)
    bounds = (0, *breaks, count - 1)
    axis = np.asarray(seated.axis, dtype=np.float64)
    levels = np.asarray(seated.z, dtype=np.float64)
    runs: list[Axis] = []
    lines: list[LinePlan] = []
    notices: list[Notice] = []
    offenders: list = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        points = axis[a:b + 1]
        try:
            run = axis_of(points, profile.curve_radius_m, profile.min_radius_m, profile.station_step_m, simplify_m=tolerance)
        except RadiusBelowMinimum as error:
            offenders.extend(replace(curve, vertex=curve.vertex + a) for curve in error.offenders)
            continue
        runs.append(run)
        lines.append(plan_of_line(run, np.column_stack([points, levels[a:b + 1]])))
        notices.extend(Notice(item.code, {**item.values, "vertex": int(item.values["vertex"]) + a}) for item in run.notices(guide.ramp))
    if offenders:
        raise RadiusBelowMinimum(offenders, profile.min_radius_m).error(layer=layer, entity=guide.ramp, profile=profile) from None
    return CurvedAxis(tuple(runs), tuple(lines), bounds[:-1], breaks, tolerance, tuple(notices))


# --- El suavizado del eje asentado (DIFF-032d; T35) ------------------------------------------------------------------------


SMOOTH_ROUNDS = 8
"""Las vueltas del suavizado de un tramo (T35): en cada una, los vértices que quedan de la simplificación y la comprobación con
``fit_curves``; sin caber tras ellas, el tramo queda como estaba y ``fit_curves`` lo rechaza con el mensaje de la 017."""
_MOVE_BISECTIONS = 24
"""Las bisecciones de cuánto se mueve un vértice hacia la cuerda de sus vecinos (``2⁻²⁴`` de lo que hay hasta ella)."""
_CROSS_TOL = 1e-12
"""Por debajo de esto (relativo), la normal de una estación es paralela a la cuerda y no la corta."""
_ON_CHORD_TOL = 1e-9
"""Lo que el corte de la normal puede salir de los extremos de la cuerda (relativo a ella)."""


def smooth(guide: Guide, seated: Seat, profile: RoadProfile, *, gradient_pct: float, deviation_m: float, margin_m: float,
           levels: Callable[[np.ndarray], np.ndarray] | None = None, switchbacks: Sequence[int] = ()) -> Seat:
    """El suavizado de :func:`smooth_steps` de una vez (sin ceder el hilo): el mismo, bit a bit."""
    work = smooth_steps(guide, seated, profile, gradient_pct=gradient_pct, deviation_m=deviation_m, margin_m=margin_m, levels=levels,
                        switchbacks=switchbacks, budget_s=math.inf)
    while True:
        try:
            next(work)
        except StopIteration as done:
            return done.value


def smooth_steps(guide: Guide, seated: Seat, profile: RoadProfile, *, gradient_pct: float, deviation_m: float, margin_m: float,
                 levels: Callable[[np.ndarray], np.ndarray] | None = None, switchbacks: Sequence[int] = (), budget_s: float
                 ) -> Generator[None, None, Seat]:
    """El eje asentado ``seated`` de ``guide`` **suavizado** donde las curvas de Rmín del perfil de pista ``profile`` no caben (RF-032-05 con la
    DIFF-032d; el método, en el módulo), por tramos entre los vértices de revuelta ``switchbacks`` (sus números en la capa), que no se mueven.
    ``margin_m``, el margen de la rampa (la simplificación de :func:`fit_curves` es ``margin_m/2``); ``deviation_m``, el desvío máximo del eje
    respecto de la guía (m); ``gradient_pct`` y ``levels``, la rasante del asiento (la de :func:`seat_steps`), que se pone sobre la abscisa del
    eje suavizado. Si las curvas ya caben en todos los tramos, devuelve **el mismo** ``seated``; si no, un :class:`Seat` nuevo con el eje, el
    borde, el desvío, la abscisa y la cota del eje suavizado y las estaciones movidas en ``smoothed`` (las demás, bit a bit). **Por pasos**
    (RNF-032-04): cede el hilo (``yield``) cuando pasan ``budget_s`` segundos. ``DesignError`` ``des.pit_guide_smooth_deviation`` si el eje
    suavizado se aparta de la guía más que ``deviation_m`` (con la estación donde más y el desvío que haría falta, redondeado al milímetro por
    arriba); nada se modifica. ``ValueError`` si un valor está fuera de su dominio (un error del programa)."""
    tolerance = _positive(margin_m, "el margen", zero=True) / 2.0
    allowed = _positive(deviation_m, "el desvío máximo", zero=True)
    gradient = _positive(gradient_pct, "la pendiente") / 100.0
    count = len(seated.sigma)
    breaks = _switchback_stations(guide, seated, switchbacks)
    bounds = (0, *breaks, count - 1)
    absolute = np.asarray(seated.axis, dtype=np.float64)
    shape = (profile.curve_radius_m, profile.min_radius_m, profile.station_step_m)
    pace = _Pace(budget_s)
    broken: list[tuple[int, int]] = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        if axis_of(absolute[a:b + 1], *shape, simplify_m=tolerance, reject_below_minimum=False).below_minimum:
            broken.append((a, b))
        if pace.due():
            yield
    if not broken:
        return seated
    origin = np.array(guide.points[0], dtype=np.float64)
    local = absolute - origin
    guide_local = np.asarray(seated.guide, dtype=np.float64) - origin
    normals = np.asarray(seated.normal, dtype=np.float64)
    sigma = np.asarray(seated.sigma, dtype=np.float64)
    work = local.copy()
    for a, b in broken:
        work[a:b + 1] = yield from _smooth_run(local[a:b + 1], guide_local[a:b + 1], normals[a:b + 1], sigma[a:b + 1], origin, shape,
                                               tolerance, pace)
    changed = np.flatnonzero(np.any(work != local, axis=1))
    if changed.size == 0:
        return seated
    axis = absolute.copy()
    axis[changed] = work[changed] + origin
    edge = np.array(seated.edge, dtype=np.float64)
    edge[changed] = axis[changed] - (absolute[changed] - edge[changed])
    offset = np.array(seated.offset, dtype=np.float64)
    rel = work[changed] - guide_local[changed]
    offset[changed] = np.copysign(np.hypot(rel[:, 0], rel[:, 1]), np.einsum("ij,ij->i", rel, normals[changed]))
    k = int(np.argmax(np.abs(offset)))
    if abs(offset[k]) > allowed + _DEVIATION_TOL_M:
        raise DesignError("des.pit_guide_smooth_deviation", obj=f"Rampa «{guide.ramp}»", field=pitramp_key(guide.code, PitRampParam.DEVIATION),
                          value=allowed, profile=guide.ramp, road=profile.name, minimum=profile.min_radius_m, station=k,
                          sigma=round(float(seated.sigma[k]), 3), needed=math.ceil(abs(float(offset[k])) * 1000.0 - 1e-6) / 1000.0,
                          **_place(np.asarray(seated.guide[k], dtype=np.float64)))
    s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(work, axis=0).T))])
    z = np.asarray(levels(s), dtype=np.float64) if levels is not None else np.minimum(float(guide.start_m) + gradient * s, float(guide.top_m))
    return replace(seated, axis=_frozen(axis), edge=_frozen(edge), offset=_frozen(offset), s=_frozen(s), z=_frozen(z),
                   smoothed=tuple(int(item) for item in changed))


def _onto(a: np.ndarray, b: np.ndarray, at: np.ndarray, normal: np.ndarray, point: np.ndarray) -> np.ndarray:
    """El punto de la cuerda ``ab`` en la normal de su estación (``at + t·normal``); si la normal no la corta entre sus extremos, la proyección
    de ``point`` sobre la cuerda."""
    chord = b - a
    size2 = float(chord @ chord)
    if size2 == 0.0:
        return a.copy()
    cross = normal[0] * chord[1] - normal[1] * chord[0]
    if abs(cross) > _CROSS_TOL * math.sqrt(size2):
        rel = a - at
        u = (rel[0] * normal[1] - rel[1] * normal[0]) / cross
        if -_ON_CHORD_TOL <= u <= 1.0 + _ON_CHORD_TOL:
            return at + ((rel[0] * chord[1] - rel[1] * chord[0]) / cross) * normal
    u = min(max(float((point - a) @ chord) / size2, 0.0), 1.0)
    return a + u * chord


def _segment_gap(point: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    chord = b - a
    size2 = float(chord @ chord)
    u = 0.0 if size2 == 0.0 else min(max(float((point - a) @ chord) / size2, 0.0), 1.0)
    return float(np.hypot(*(point - a - u * chord)))


def _narrow(points: np.ndarray, shape: tuple[float, float, float]) -> list[Curve]:
    """Las curvas por debajo de Rmín de la poligonal ``points`` (sin simplificar), con las reglas de la 017."""
    return list(axis_of(points, *shape, reject_below_minimum=False).below_minimum)


def _least_move(points: np.ndarray, p: int, target: np.ndarray, shape: tuple[float, float, float], pace: _Pace
                ) -> Generator[None, None, float | None]:
    """Lo menos (``λ`` de 0 a 1) que hay que llevar el vértice ``p`` de ``points`` hacia ``target`` para que ni él ni sus dos vecinos queden por
    debajo de Rmín; ``None`` si ni llevándolo entero caben (bisección de :data:`_MOVE_BISECTIONS` pasos)."""
    start = points[p].copy()
    trial = points.copy()

    def fits(share: float) -> bool:
        trial[p] = start + share * (target - start)
        return not any(p - 1 <= curve.vertex - 1 <= p + 1 for curve in _narrow(trial, shape))

    if not fits(1.0):
        return None
    low, high = 0.0, 1.0
    for _ in range(_MOVE_BISECTIONS):
        middle = 0.5 * (low + high)
        if fits(middle):
            high = middle
        else:
            low = middle
        if pace.due():
            yield
    return high


def _smooth_run(original: np.ndarray, guide: np.ndarray, normals: np.ndarray, sigma: np.ndarray, origin: np.ndarray,
                shape: tuple[float, float, float], tolerance: float, pace: _Pace) -> Generator[None, None, np.ndarray]:
    """Un tramo del eje asentado (``original``, local, con su guía y sus normales por estación), suavizado (el método, en el módulo): sus
    extremos no se mueven; si no llega a caber en :data:`SMOOTH_ROUNDS` vueltas, el tramo como estaba."""
    work = original.copy()
    for _round in range(SMOOTH_ROUNDS):
        run = axis_of(work + origin, *shape, simplify_m=tolerance, reject_below_minimum=False)
        if pace.due():
            yield
        if not run.below_minimum:
            return work
        vertices = [int(item) for item in run.kept]
        moved: set[int] = set()
        removed: list[int] = []
        dense: set[int] = set()
        tries, limit = 0, 4 * len(work)
        while True:
            narrow = _narrow(work[vertices], shape)
            if pace.due():
                yield
            if not narrow:
                break
            p = min(narrow, key=lambda curve: curve.radius_m).vertex - 1
            v = vertices[p]
            if v not in dense:
                dense.add(v)
                near = [i for i in range(vertices[p - 1] + 1, vertices[p + 1]) if i != v and abs(sigma[i] - sigma[v]) <= shape[0]
                        and i not in removed]
                if near:
                    vertices = sorted({*vertices, *near})
                    continue
            target = _onto(work[vertices[p - 1]], work[vertices[p + 1]], guide[v], normals[v], work[v])
            tries += 1
            share = (yield from _least_move(work[vertices], p, target, shape, pace)) if tries <= limit else None
            if share is None or share >= 1.0 - _ON_CHORD_TOL:
                removed.append(vertices.pop(p))
            else:
                work[v] = work[v] + share * (target - work[v])
                moved.add(v)
        for lo, hi in zip(vertices[:-1], vertices[1:]):
            if lo not in moved and hi not in moved and not any(lo < item < hi for item in removed):
                continue
            for i in range(lo + 1, hi):
                gap = _segment_gap(work[i], work[lo], work[hi])
                if gap > tolerance / 2.0 or (tolerance == 0.0 and gap > 0.0):
                    work[i] = _onto(work[lo], work[hi], guide[i], normals[i], work[i])
    if axis_of(work + origin, *shape, simplify_m=tolerance, reject_below_minimum=False).below_minimum:
        return original.copy()
    return work


# --- La revuelta en rellano (A4; T07) --------------------------------------------------------------------------------------


_TURN_TOL_RAD = 1e-9
"""Un giro de menos de esto (rad) o a menos de esto de 180° no admite una revuelta tangente a sus dos tramos."""
_FIT_TOL_M = 1e-9
"""La tolerancia (m) de las medidas de la revuelta frente a lo que cabe (Rmín, el tramo recto, la berma, el límite)."""
_BERM_TOL_M = 1e-6
"""La tolerancia en cota (m) de la cara frente a la berma de debajo: la berma de una rejilla, a su cota salvo el redondeo."""
ISLAND_RAYS = 720
"""Los rayos (uno cada medio grado) con que se mide hasta dónde la isla cae sobre la berma de debajo y la banda de la revuelta dentro del
límite: el error del rayo de en medio es ``r·(1 − cos 0,25°)`` < 10⁻⁵·r."""


@dataclass(frozen=True, slots=True, eq=False)
class SwitchbackTurn:
    """Una revuelta en rellano (A4; RF-032-13): el ``vertex`` de la guía (su número en la capa), el radio interior ``Ri`` (``inner_m``),
    el sobreancho ``Δ`` (``widening_m``), el semiancho de la banda ``W/2`` (``half_width_m``) y el **radio de eje** ``Re = Ri + W/2 + Δ``
    (``radius_m``), todos en m; la pendiente en la revuelta ``g_r`` (``gradient_pct``, %; 0 = rellano); el giro ``δ`` (``deflection_rad``,
    con signo: + a la izquierda, antihorario), la tangente ``tangent_m`` (del vértice a donde el eje deja cada tramo, m) y el arco principal
    ``arc_m`` (``Re·|ψ|``, m); el vértice del eje asentado (``corner``), el centro de la isla (``center``) y los puntos de tangencia del arco
    principal de entrada (``start``) y de salida (``end``), absolutos float64 de solo lectura; la abscisa del comienzo del arco principal en el
    eje entero (``start_m``, m). **La bombilla** (T29): el radio de las contracurvas ``Rc`` (``reverse_radius_m``, Rmín del perfil) y su
    giro ``φ`` (``reverse_rad``, sin signo; 0 en el arco único, que no tiene), y los puntos donde el eje deja el tramo de llegada
    (``entry_point``) y llega al de salida (``exit_point``; en el arco único, ``start`` y ``end``). En el eje con su rasante
    (:func:`guide_axis`), la cota de la rasante al entrar en el arco principal y al salir de él (``level_in_m`` y ``level_out_m``, m; la
    poligonal, sin acuerdos)."""

    vertex: int
    inner_m: float
    widening_m: float
    half_width_m: float
    radius_m: float
    gradient_pct: float
    deflection_rad: float
    tangent_m: float
    arc_m: float
    corner: np.ndarray
    center: np.ndarray
    start: np.ndarray
    end: np.ndarray
    start_m: float
    reverse_radius_m: float
    reverse_rad: float
    entry_point: np.ndarray
    exit_point: np.ndarray
    level_in_m: float = math.nan
    level_out_m: float = math.nan

    @property
    def bulb(self) -> bool:
        """Si es una bombilla (con contracurvas) y no el arco único tangente a los dos tramos."""
        return self.reverse_rad > 0.0

    @property
    def end_m(self) -> float:
        """La abscisa del final del arco principal en el eje entero (m)."""
        return self.start_m + self.arc_m

    @property
    def reverse_m(self) -> float:
        """La longitud de eje de cada contracurva (m; ``Rc·φ``, 0 en el arco único)."""
        return self.reverse_radius_m * self.reverse_rad if self.bulb else 0.0

    @property
    def entry_m(self) -> float:
        """La abscisa donde el eje deja el tramo de llegada (m): el comienzo de la primera contracurva (o del arco único)."""
        return self.start_m - self.reverse_m

    @property
    def exit_m(self) -> float:
        """La abscisa donde el eje llega al tramo de salida (m): el final de la segunda contracurva (o del arco único)."""
        return self.end_m + self.reverse_m

    @property
    def total_m(self) -> float:
        """La longitud de eje de la revuelta entera (m): las dos contracurvas y el arco principal."""
        return self.arc_m + 2.0 * self.reverse_m

    @property
    def sweep_rad(self) -> float:
        """El giro del arco principal (rad, con el signo del giro): ``ψ = |δ| + 2φ``; en el arco único, ``δ``."""
        return math.copysign(abs(self.deflection_rad) + 2.0 * self.reverse_rad, self.deflection_rad)

    @property
    def reverse_centers(self) -> tuple[np.ndarray, np.ndarray]:
        """Los centros de las dos contracurvas (absolutos; del lado de fuera de cada tramo, a ``Rc`` de donde el eje lo deja); en el arco
        único, el centro de la isla."""
        if not self.bulb:
            return self.center, self.center
        sign = math.copysign(1.0, self.deflection_rad)
        found = []
        for point, heading in ((self.entry_point, self.corner - self.entry_point), (self.exit_point, self.exit_point - self.corner)):
            unit = np.asarray(heading, dtype=np.float64) / math.hypot(*heading)
            found.append(_frozen(point - sign * self.reverse_radius_m * np.array([-unit[1], unit[0]])))
        return found[0], found[1]

    @property
    def outer_m(self) -> float:
        """El radio del borde exterior de la banda en la revuelta (m): ``Re + W/2`` (la banda va de ``Ri`` a él: el sobreancho, por dentro)."""
        return self.radius_m + self.half_width_m

    @property
    def deflection_deg(self) -> float:
        """El giro en valor absoluto (°)."""
        return math.degrees(abs(self.deflection_rad))

    def at(self, t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """El punto (absoluto, ``(n, 2)``) y el azimut (rad, desde el norte en sentido horario) del arco principal a ``t`` m de su comienzo."""
        sign = math.copysign(1.0, self.deflection_rad)
        return _on_arc(self.corner, self.start, self.center, sign, self.radius_m, t)

    def path(self, t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """El punto (absoluto, ``(n, 2)``) y el azimut (rad) de la revuelta entera a ``t`` m de donde el eje deja el tramo de llegada: la
        primera contracurva, el arco principal y la segunda (en el arco único, el arco)."""
        along = np.asarray(t, dtype=np.float64).reshape(-1)
        if not self.bulb:
            return self.at(along)
        sign = math.copysign(1.0, self.deflection_rad)
        first, last = self.reverse_centers
        points, azimuth = np.empty((len(along), 2)), np.empty(len(along))
        pieces = ((along <= self.reverse_m, self.entry_point, first, -sign, self.reverse_radius_m, 0.0),
                  ((along > self.reverse_m) & (along <= self.reverse_m + self.arc_m), self.start, self.center, sign, self.radius_m,
                   self.reverse_m),
                  (along > self.reverse_m + self.arc_m, self.end, last, -sign, self.reverse_radius_m, self.reverse_m + self.arc_m))
        for mine, origin, centre, turn, radius, shift in pieces:
            if np.any(mine):
                points[mine], azimuth[mine] = _on_arc(self.corner, origin, centre, turn, radius, along[mine] - shift)
        return points, azimuth


def _on_arc(frame: np.ndarray, origin: np.ndarray, centre: np.ndarray, sign: float, radius: float, t: np.ndarray
            ) -> tuple[np.ndarray, np.ndarray]:
    """El punto (absoluto) y el azimut (rad, desde el norte en sentido horario) a ``t`` m de ``origin`` por el círculo de centro ``centre`` y
    radio ``radius``, girando a la izquierda (``sign`` = +1, antihorario) o a la derecha (−1); en el marco local de ``frame`` (ADR-0005)."""
    along = np.asarray(t, dtype=np.float64)
    turn = sign * along / radius
    corner = np.asarray(frame, dtype=np.float64)
    rel = np.asarray(origin, dtype=np.float64) - np.asarray(centre, dtype=np.float64)
    local = np.asarray(centre, dtype=np.float64) - corner
    cos, sin = np.cos(turn), np.sin(turn)
    points = np.column_stack([local[0] + rel[0] * cos - rel[1] * sin, local[1] + rel[0] * sin + rel[1] * cos]) + corner
    tangent = sign * np.array([-rel[1], rel[0]])
    return points, math.atan2(float(tangent[0]), float(tangent[1])) - turn


def _straights(run: Axis) -> tuple[float, float]:
    """Lo recto al comienzo y al final de un tramo del eje con curvas (m): hasta su primera curva y desde su última (todo, sin curvas)."""
    if not run.curves:
        return run.length_m, run.length_m
    last = run.curves[-1]
    return run.curves[0].station_m, run.length_m - (last.station_m + last.length_m)


def switchback_turns(guide: Guide, curved: CurvedAxis, profile: RoadProfile, switchbacks: object, *, half_width_m: float
                     ) -> tuple[SwitchbackTurn, ...]:
    """Las revueltas en rellano del eje con curvas ``curved`` de ``guide`` (A4; RF-032-13; el método, en el módulo), una por vértice de
    ``switchbacks`` (``pit_ramp_def.Switchbacks``: los vértices, ``Ri``, ``Δ`` y ``g_r``) en el orden de los cortes del eje: en cada una, el
    arco de radio ``Re = Ri + W/2 + Δ`` (``half_width_m`` = ``W/2``) tangente al último tramo recto del eje que llega al vértice y al primero
    que sale, con el centro del lado del giro (la isla), **si su tangente cabe** (las revueltas que cabían así no cambian); si no, la
    **bombilla** (T29; :func:`_bulb`, con las contracurvas de Rmín del perfil de pista ``profile``) si pide menos tangente: de una en una, la
    del tramo que no cabe con el arco único más largo, hasta que caben todas. Rechazos (RF-032-15; UI-09; nada se registra ni se cambia), con
    el vértice, las medidas necesaria y disponible y el lugar: ``des.pit_guide_switchback_radius`` (``Re`` < Rmín; el radio no baja de Rmín,
    D-5), ``des.pit_guide_switchback_angle`` (un vértice sin giro o de 180°) y ``des.pit_guide_switchback_tangent`` (ni con la bombilla cabe
    la tangente en el tramo recto del eje junto al vértice, hasta la curva de la 017 o la revuelta más próximas: la necesaria es la menor de
    las dos). ``ValueError`` si los vértices no son los cortes del eje o un valor está fuera de su dominio (errores del programa)."""
    vertices = tuple(getattr(switchbacks, "vertices"))
    if len(vertices) != len(curved.switchbacks):
        raise ValueError(f"las revueltas {vertices} no son los {len(curved.switchbacks)} cortes del eje con curvas")
    inner = _positive(getattr(switchbacks, "inner_radius_m"), "el radio interior de la revuelta")
    widening = _positive(getattr(switchbacks, "widening_m"), "el sobreancho de la revuelta", zero=True)
    gradient = _positive(getattr(switchbacks, "gradient_pct"), "la pendiente de la revuelta", zero=True)
    half = _positive(half_width_m, "el semiancho de la banda")
    radius = inner + half + widening
    runs = curved.runs
    common: dict[str, object] = {"obj": f"Rampa «{guide.ramp}»", "field": pitramp_key(guide.code, PitRampParam.SWITCHBACKS),
                                 "profile": guide.ramp}
    corners = [np.asarray(runs[k].vertices[-1], dtype=np.float64) for k in range(len(vertices))]
    minimum = float(profile.min_radius_m)
    if vertices and radius < minimum - _FIT_TOL_M:
        raise DesignError("des.pit_guide_switchback_radius", value=inner, vertex=vertices[0], needed=round(minimum, 3),
                          available=round(radius, 3), inner=round(inner, 3), half_width=round(half, 3), widening=round(widening, 3),
                          inner_min=round(minimum - half - widening, 3), road=profile.name, **_place(corners[0]), **common)
    shapes: list[tuple[float, np.ndarray, np.ndarray, float]] = []
    for k, number in enumerate(vertices):
        corner = corners[k]
        u1 = corner - np.asarray(runs[k].vertices[-2], dtype=np.float64)
        u2 = np.asarray(runs[k + 1].vertices[1], dtype=np.float64) - corner
        u1, u2 = u1 / math.hypot(*u1), u2 / math.hypot(*u2)
        delta = math.atan2(float(u1[0] * u2[1] - u1[1] * u2[0]), float(u1 @ u2))
        if not _TURN_TOL_RAD < abs(delta) < math.pi - _TURN_TOL_RAD:
            raise DesignError("des.pit_guide_switchback_angle", value=number, vertex=number, angle=round(math.degrees(abs(delta)), 3),
                              **_place(corner), **common)
        shapes.append((delta, u1, u2, radius * math.tan(abs(delta) / 2.0)))
    reverse = float(profile.min_radius_m)
    bulbs = [_bulb(delta, radius, reverse, half) for delta, _u1, _u2, _single in shapes]
    bulb_tangent = [math.inf if item is None else item[2] for item in bulbs]
    chosen = [False] * len(shapes)

    def tangents() -> list[float]:
        return [bulb_tangent[k] if chosen[k] else shape[3] for k, shape in enumerate(shapes)]

    def short_run() -> tuple[int, tuple[int, ...], float, float] | None:
        """La primera revuelta cuya tangente no cabe en un tramo recto del eje, las revueltas de ese tramo que lo piden, lo necesario y lo
        disponible; ``None`` si caben todas."""
        found = tangents()
        head, tail = [0.0, *found], [*found, 0.0]
        for r, run in enumerate(runs):
            first, last = _straights(run)
            if not run.curves and head[r] + tail[r] > run.length_m + _FIT_TOL_M:
                return (r if tail[r] > 0.0 else r - 1), (r - 1, r), head[r] + tail[r], run.length_m
            if tail[r] > last + _FIT_TOL_M:
                return r, (r,), tail[r], last
            if head[r] > first + _FIT_TOL_M:
                return r - 1, (r - 1,), head[r], first
        return None

    # El arco único donde cabe (las revueltas que ya cabían no cambian); donde no, la bombilla, si pide menos tangente: de una en una, la
    # del tramo que no cabe con el arco único más largo, hasta que caben todas o ninguna bombilla más lo arregla.
    while (short := short_run()) is not None:
        k, touching, needed, available = short
        helps = [j for j in touching if 0 <= j < len(shapes) and not chosen[j] and bulb_tangent[j] < shapes[j][3] - _FIT_TOL_M]
        if not helps:
            raise DesignError("des.pit_guide_switchback_tangent", value=vertices[k], vertex=vertices[k], needed=round(needed, 3),
                              available=round(available, 3), radius=round(radius, 3), angle=round(math.degrees(abs(shapes[k][0])), 3),
                              **_place(corners[k]), **common)
        chosen[max(helps, key=lambda j: shapes[j][3])] = True
    found = tangents()
    head, tail = [0.0, *found], [*found, 0.0]
    turns: list[SwitchbackTurn] = []
    at = 0.0
    for k, (delta, u1, u2, single) in enumerate(shapes):
        at += runs[k].length_m - head[k] - tail[k]
        corner = corners[k]
        sign = math.copysign(1.0, delta)
        if chosen[k]:
            distance, phi, tangent = bulbs[k] or (0.0, 0.0, single)  # elegida, nunca None
            bisector = (u2 - u1) / math.hypot(*(u2 - u1))
            center = distance * bisector
            entry, leave = -tangent * u1, tangent * u2
            joints = []
            for point, unit in ((entry, u1), (leave, u2)):
                q = point - sign * reverse * np.array([-unit[1], unit[0]])
                joints.append(q + reverse * (center - q) / math.hypot(*(center - q)))
            start, end = joints
            arc = radius * (abs(delta) + 2.0 * phi)
        else:
            phi, tangent = 0.0, single
            start, end = -tangent * u1, tangent * u2
            center = start + sign * radius * np.array([-u1[1], u1[0]])
            entry, leave = start, end
            arc = radius * abs(delta)
        turn = SwitchbackTurn(int(vertices[k]), inner, widening, half, radius, gradient, delta, tangent, arc, _frozen(corner),
                              _frozen(center + corner), _frozen(start + corner), _frozen(end + corner), 0.0, reverse if chosen[k] else 0.0,
                              phi, _frozen(entry + corner), _frozen(leave + corner))
        turns.append(replace(turn, start_m=at + turn.reverse_m))
        at += turn.total_m
    return tuple(turns)


def _bulb(delta: float, radius: float, reverse: float, half: float) -> tuple[float, float, float] | None:
    """La revuelta en bombilla de un giro ``delta`` (rad) con el radio de eje ``radius``, las contracurvas de radio ``reverse`` y el
    semiancho ``half`` (m): ``(d, φ, T)``, la distancia del vértice al centro de la isla por la bisectriz interior, el giro de cada
    contracurva y la tangente (del vértice a donde el eje deja cada tramo); ``None`` si no hay bombilla (el arco único es ya la que pide la
    regla, o un giro tan suave que ni él separa las bandas de los dos tramos). Con ``θ = π − |δ|`` y ``h = d·sen(θ/2)``:
    ``T(d) = d·cos(θ/2) + √((Re + Rc)² − (h + Rc)²)``, ``cos φ = (h + Rc)/(Re + Rc)``. **La regla de ``d``** (decisión técnica de la T29):
    la más próxima al vértice tal que el arco principal **no pasa del vértice** (``d ≥ Re``) y **las bandas de los dos tramos no se
    solapan** donde el eje los deja (sus ejes, a ``2·T·sen(θ/2) ≥ W``): ``T`` es cóncava en ``d`` hasta el arco único (``Re/sen(θ/2)``),
    así que basta la menor raíz de ``T(d) = W/(2·sen(θ/2))``, que es la de una cuadrática."""
    s, c = math.cos(abs(delta) / 2.0), math.sin(abs(delta) / 2.0)  # sen(θ/2) y cos(θ/2)
    single = radius / s
    reach = radius + reverse

    def tangent(d: float) -> float:
        return d * c + math.sqrt(max(reach * reach - (d * s + reverse) ** 2, 0.0))

    apart = half / s  # la tangente con la que los ejes de los dos tramos quedan a W
    if tangent(single) < apart - _FIT_TOL_M:
        return None
    if tangent(0.0) >= apart:
        least = 0.0
    else:  # d² + 2·(s·Rc − K·c)·d + (Rc² + K² − (Re + Rc)²) = 0, con K = W/(2·sen(θ/2))
        b = s * reverse - apart * c
        disc = max(b * b - (reverse * reverse + apart * apart - reach * reach), 0.0)
        roots = [d for d in (-b - math.sqrt(disc), -b + math.sqrt(disc))
                 if -_FIT_TOL_M <= d <= single + _FIT_TOL_M and abs(tangent(d) - apart) <= 1e-6 * max(apart, 1.0)]
        if not roots:
            return None
        least = max(min(roots), 0.0)
    distance = max(radius, least)
    if distance >= single - _FIT_TOL_M:
        return None
    phi = math.acos(min((distance * s + reverse) / reach, 1.0))
    return distance, phi, tangent(distance)


# --- La rasante: pendiente, rellanos y acuerdos (A4; T06) ----------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PlacedLanding:
    """Un rellano de la rasante, situado (RF-032-06): su número (el orden en que se dio, desde 1; 0 el final), la abscisa donde empieza
    (``start_m``), su longitud de eje y su cota (m); ``final``, si es el rellano final (a la cota tope)."""

    number: int
    start_m: float
    length_m: float
    level_m: float
    final: bool

    @property
    def end_m(self) -> float:
        """La abscisa donde acaba (m)."""
        return self.start_m + self.length_m


@dataclass(frozen=True, slots=True)
class VerticalCurve:
    """Un acuerdo vertical parabólico (RF-032-07): el vértice de la rasante que redondea (``station_m`` y ``level_m``, m), su longitud
    ``kv·|Δg|`` (m, centrada en el vértice) y las pendientes de entrada y de salida (%)."""

    station_m: float
    level_m: float
    length_m: float
    gradient_in_pct: float
    gradient_out_pct: float

    @property
    def start_m(self) -> float:
        """La abscisa donde empieza (m)."""
        return self.station_m - self.length_m / 2.0

    @property
    def end_m(self) -> float:
        """La abscisa donde acaba (m)."""
        return self.station_m + self.length_m / 2.0


@dataclass(frozen=True, slots=True, eq=False)
class LevelLine:
    """La rasante de una rampa por guía sobre la abscisa de su eje (A4; RF-032-06 y 07): de la cota de arranque ``start_m`` a la tope
    ``top_m`` con la pendiente ``gradient_pct`` (%); los vértices de la rasante poligonal (``breaks_s`` y ``breaks_z``, m, de solo lectura;
    el último, el final del eje si se dio su longitud); los rellanos situados, por abscisa y con el final al cabo (``landings``); los acuerdos
    de ``kv_m`` (``curves``; vacío sin ``kv_m``); la abscisa donde se alcanza la tope (``top_station_m``), el final de la rasante pedida
    (``end_m``: la tope más el rellano final) y la longitud que cubre (``length_m``: la del eje, si se dio, o ``end_m``)."""

    start_m: float
    top_m: float
    gradient_pct: float
    kv_m: float | None
    breaks_s: np.ndarray
    breaks_z: np.ndarray
    landings: tuple[PlacedLanding, ...]
    curves: tuple[VerticalCurve, ...]
    top_station_m: float
    end_m: float
    length_m: float

    @property
    def ramp_m(self) -> float:
        """La longitud con pendiente (m): ``(tope − arranque)/g``."""
        return (self.top_m - self.start_m) * 100.0 / self.gradient_pct

    @property
    def landings_m(self) -> float:
        """La longitud de los rellanos intermedios (m)."""
        return math.fsum(item.length_m for item in self.landings if not item.final)

    @property
    def final_m(self) -> float:
        """La longitud del rellano final (m; 0 sin él)."""
        return math.fsum(item.length_m for item in self.landings if item.final)

    def at(self, s: np.ndarray, *, curves: bool = True) -> np.ndarray:
        """La cota de la rasante (m) en las abscisas ``s`` (m; antes del comienzo, la de arranque, y después del final, la tope): la poligonal
        y, con ``curves`` (y ``kv_m``), los acuerdos parabólicos ``z = z_v − g₁·L/2 + g₁·x + Δg·x²/(2L)``, ``x`` desde su comienzo."""
        x = np.asarray(s, dtype=np.float64)
        z = np.interp(x, self.breaks_s, self.breaks_z)
        if not curves:
            return z
        for curve in self.curves:
            g1, g2 = curve.gradient_in_pct / 100.0, curve.gradient_out_pct / 100.0
            inside = (x >= curve.start_m) & (x <= curve.end_m)
            if np.any(inside):
                u = x[inside] - curve.start_m
                z[inside] = curve.level_m - g1 * curve.length_m / 2.0 + g1 * u + (g2 - g1) * u * u / (2.0 * curve.length_m)
        return z


_LEVEL_TOL_M = 1e-9
"""La tolerancia (m) de las abscisas de la rasante: un rellano que empieza a 10⁻⁹ m del final del anterior empieza en él."""
_FLAT_CHANGE = 1e-12
"""Un cambio de pendiente (tanto por uno) menor que esto no es un cambio: no lleva acuerdo."""


def _shown_place(place: Callable[[float], Sequence[float]], s: float) -> dict[str, float]:
    x, y = place(float(s))
    return {"x": round(float(x), 2), "y": round(float(y), 2)}


def _landing_start(landing: object, s: float, z: float, pct: float) -> float:
    """La abscisa donde empieza ``landing`` desde el punto ``(s, z)`` de la rasante: la suya o donde la rasante alcanza su cota."""
    station = getattr(landing, "station", None)
    if station is not None:
        return float(station)
    return s + (float(getattr(landing, "level")) - z) * 100.0 / pct


def level_line(start_m: float, top_m: float, gradient_pct: float, *, landings: Sequence[object] = (), final_landing: object = None,
               kv_m: float | None = None, length_m: float | None = None, ramp: str, code: str,
               place: Callable[[float], Sequence[float]], turns: Sequence[SwitchbackTurn] = ()) -> LevelLine:
    """La rasante de la rampa ``ramp`` (de código ``code``) sobre la abscisa de su eje (A4; RF-032-06 y 07): ``z₀ + g·s`` desde
    ``start_m`` con ``gradient_pct`` (%) fuera de los rellanos; cada rellano intermedio de ``landings`` (``pit_ramp_def.Landing``: su
    longitud y su cota **o** su abscisa), horizontal y de su longitud, desde donde la rasante alcanza su cota (o desde su abscisa), en el
    orden de sus abscisas; la tope ``top_m`` con la pendiente g después del último; el rellano final de ``final_landing``
    (``pit_ramp_def.FinalLanding``), a la tope; con ``length_m`` (la longitud del eje), la tope hasta su final. Con ``kv_m``, cada cambio de
    pendiente se une con una parábola de longitud ``kv·|Δg|`` centrada en el vértice (su pendiente queda entre las dos que une, ≤ g ≤ pd).
    Cada revuelta de ``turns`` (:class:`SwitchbackTurn`, T07; RF-032-13) es un tramo de su arco desde su abscisa con su pendiente ``g_r``
    (0 %: un rellano a la cota donde empieza), en el orden de las abscisas con los rellanos; tiene que empezar después del rellano o la
    revuelta anterior y acabar sin pasar de la tope (``des.pit_guide_switchback_place``).
    ``place`` da el lugar (x, y absolutos) de una abscisa, para los rechazos (UI-09; nada se registra ni se corrige):
    ``des.pit_guide_landing_place`` (un rellano que empieza dentro del anterior o donde la rasante ya llegó a la tope),
    ``des.pit_guide_axis_short`` (el eje no llega a la tope con su rellano final) y ``des.pit_guide_vertical_curve`` (un acuerdo más largo
    que alguno de los tramos que une). En float64; las abscisas, ``Δz·100/g``, exactas con cifras redondas. ``ValueError`` si un valor está
    fuera de su dominio (un error del programa: la definición ya los comprobó)."""
    start, top = float(start_m), float(top_m)
    pct = _positive(gradient_pct, "la pendiente")
    if not top > start:
        raise ValueError(f"la cota tope ({top}) debe estar por encima de la de arranque ({start})")
    s, z = 0.0, start
    breaks: list[tuple[float, float]] = [(s, z)]
    placed: list[PlacedLanding] = []
    pending: list[tuple[int, int, object]] = [(0, number, item) for number, item in enumerate(landings, start=1)]
    pending += [(1, k, turn) for k, turn in enumerate(turns)]

    def begin_of(entry: tuple[int, int, object]) -> float:
        kind, _number, item = entry
        return float(getattr(item, "start_m")) if kind else _landing_start(item, s, z, pct)

    while pending:
        index = min(range(len(pending)), key=lambda i: (begin_of(pending[i]), pending[i][0], pending[i][1]))
        kind, number, landing = pending.pop(index)
        begin = begin_of((kind, number, landing))
        if kind:
            rise = float(getattr(landing, "gradient_pct")) * float(getattr(landing, "arc_m")) / 100.0
            high = s + (top - z - rise) * 100.0 / pct
            if begin < s - _LEVEL_TOL_M or begin > high + _LEVEL_TOL_M:
                vertex = int(getattr(landing, "vertex"))
                raise DesignError("des.pit_guide_switchback_place", obj=f"Rampa «{ramp}»",
                                  field=pitramp_key(code, PitRampParam.SWITCHBACKS), value=vertex, profile=ramp, vertex=vertex,
                                  station=round(begin, 3), z=round(z + (begin - s) * pct / 100.0, 3), low=round(s, 3),
                                  high=round(max(high, s), 3), **_shown_place(place, max(begin, 0.0)))
            begin = max(begin, s)
            level = z + (begin - s) * pct / 100.0
            if begin > s:
                breaks.append((begin, level))
            s, z = begin + float(getattr(landing, "arc_m")), level + rise
            breaks.append((s, z))
            continue
        high = s + (top - z) * 100.0 / pct
        if begin < s - _LEVEL_TOL_M or begin >= high - _LEVEL_TOL_M:
            raise DesignError("des.pit_guide_landing_place", obj=f"Rampa «{ramp}»", field=pitramp_key(code, PitRampParam.LANDINGS),
                              value=number, profile=ramp, landing=number, station=round(begin, 3),
                              z=round(z + (begin - s) * pct / 100.0, 3), low=round(s, 3), high=round(high, 3),
                              **_shown_place(place, max(begin, 0.0)))
        begin = max(begin, s)
        given = getattr(landing, "level", None)
        level = float(given) if getattr(landing, "station", None) is None and given is not None else z + (begin - s) * pct / 100.0
        length = _positive(getattr(landing, "length_m"), "la longitud del rellano")
        if begin > s:
            breaks.append((begin, level))
        breaks.append((begin + length, level))
        placed.append(PlacedLanding(number, begin, length, level, False))
        s, z = begin + length, level
    if top - z > _LEVEL_TOL_M:
        s += (top - z) * 100.0 / pct
        breaks.append((s, top))
    top_station = s
    if final_landing is not None:
        final = _positive(getattr(final_landing, "length_m"), "el largo del rellano final")
        placed.append(PlacedLanding(0, s, final, top, True))
        s += final
        breaks.append((s, top))
    end = covered = s
    if length_m is not None:
        covered = float(length_m)
        if covered < end - _LEVEL_TOL_M:
            raise DesignError("des.pit_guide_axis_short", obj=f"Rampa «{ramp}»", field=pitramp_key(code, PitRampParam.LEVELS), value=top,
                              profile=ramp, length=round(covered, 3), needed=round(end, 3), start=start, gradient=pct,
                              landings=round(math.fsum(item.length_m for item in placed if not item.final), 3),
                              final=round(end - top_station, 3), **_shown_place(place, covered))
        if covered > end + _LEVEL_TOL_M:
            breaks.append((covered, top))
        else:
            covered = end
    bs = np.array([item[0] for item in breaks], dtype=np.float64)
    bz = np.array([item[1] for item in breaks], dtype=np.float64)
    curves: list[VerticalCurve] = []
    if kv_m is not None:
        kv = _positive(kv_m, "el parámetro del acuerdo vertical")
        steps = np.diff(bs)
        slopes = np.diff(bz) / steps
        for i in range(1, len(bs) - 1):
            change = float(slopes[i] - slopes[i - 1])
            if abs(change) <= _FLAT_CHANGE:
                continue
            needed = kv * abs(change)
            available = float(min(steps[i - 1], steps[i]))
            if needed > available + _LEVEL_TOL_M:
                raise DesignError("des.pit_guide_vertical_curve", obj=f"Rampa «{ramp}»", field=pitramp_key(code, PitRampParam.KV), value=kv,
                                  profile=ramp, station=round(float(bs[i]), 3), z=round(float(bz[i]), 3), needed=round(needed, 3),
                                  available=round(available, 3), kv_max=round(available / abs(change), 3),
                                  **_shown_place(place, float(bs[i])))
            curves.append(VerticalCurve(float(bs[i]), float(bz[i]), needed, float(slopes[i - 1] * 100.0), float(slopes[i] * 100.0)))
    return LevelLine(start, top, pct, None if kv_m is None else float(kv_m), _frozen(bs), _frozen(bz), tuple(placed), tuple(curves),
                     top_station, end, covered)


@dataclass(frozen=True, slots=True, eq=False)
class GuideAxis:
    """El eje 3D de una rampa por guía con su rasante (A4; RF-032-06 a 08): ``code`` y ``name`` de la rampa, su perfil de pista
    (``profile``), el eje con curvas (``curved``, :class:`CurvedAxis`), la rasante (``levels``, :class:`LevelLine`), las estaciones del eje
    entero (``stations``, m: las de sus tramos, seguidas, sin repetir la de un vértice de revuelta), sus puntos (``points``, ``(n, 2)``
    absolutos) y su cota (``z``), de solo lectura; los avisos (los de las curvas de la 017, ``des.pit_guide_gradient`` por cada tramo sobre
    pd y ``des.pit_ramp_mean_gradient`` si la media pasa de pm), la pendiente media y la mayor (%) y si la media pasa de pm
    (``mean_exceeded``: la corta no se crea sin ``pit_ramp.confirm_mean``, la confirmación de RF-017-17 de la 018); y las revueltas (``turns``,
    :class:`SwitchbackTurn` con sus cotas de entrada y de salida; T07)."""

    code: str
    name: str
    profile: RoadProfile
    curved: CurvedAxis
    levels: LevelLine
    stations: np.ndarray
    points: np.ndarray
    z: np.ndarray
    notices: tuple[Notice, ...]
    mean_gradient_pct: float
    max_gradient_pct: float
    mean_exceeded: bool
    turns: tuple[SwitchbackTurn, ...] = ()

    @property
    def length_m(self) -> float:
        """La longitud del eje con curvas (m)."""
        return float(self.stations[-1])

    @property
    def line(self) -> np.ndarray:
        """El eje con su cota por estaciones, ``(n, 3)`` absolutas y de solo lectura: la línea del eje 3D (RF-017-18)."""
        return _frozen(np.column_stack([self.points, self.z]))


def _whole(curved: CurvedAxis, turns: Sequence[SwitchbackTurn]
           ) -> tuple[Axis, np.ndarray, np.ndarray, Callable[[np.ndarray], tuple[np.ndarray, np.ndarray]]]:
    """El eje entero por estaciones: ``(eje, estaciones, puntos, punto y azimut en otras abscisas)``. Con un tramo, el suyo; con revueltas, cada tramo sin las tangentes de sus
    revueltas y cada revuelta entera entre ellos (en una bombilla, sus contracurvas y su arco principal; ``SwitchbackTurn.path``), con estaciones cada ``w`` m del eje entero y la última en su extremo (las de la 017), en una
    vista del primer tramo con las estaciones, los puntos y el azimut de todo y sin curvas: la que leen las comprobaciones de la 017 (solo
    estaciones y puntos; las curvas ya cumplen Rmín, A3, y las revueltas, A4). ``ValueError`` si las revueltas no son los cortes del eje."""
    runs = curved.runs
    if len(turns) != len(runs) - 1:
        raise ValueError(f"el eje con curvas tiene {len(runs) - 1} cortes de revuelta y llegan {len(turns)} revueltas (switchback_turns)")
    if len(runs) == 1:
        run = runs[0]
        return (run, np.asarray(run.stations, dtype=np.float64), np.asarray(run.points, dtype=np.float64),
                lambda s: run.sample(np.asarray(s, dtype=np.float64).reshape(-1)))
    head = [0.0] + [turn.tangent_m for turn in turns]
    tail = [turn.tangent_m for turn in turns] + [0.0]
    pieces: list[tuple[float, float, object, float]] = []  # (comienzo en el eje entero, largo, tramo o revuelta, desfase en el tramo)
    at = 0.0
    for k, run in enumerate(runs):
        size = run.length_m - head[k] - tail[k]
        pieces.append((at, size, run, head[k]))
        at += size
        if k < len(turns):
            pieces.append((at, turns[k].total_m, turns[k], 0.0))
            at += turns[k].total_m
    starts = np.array([piece[0] for piece in pieces])

    def sample(abscissa: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        x = np.clip(np.asarray(abscissa, dtype=np.float64).reshape(-1), 0.0, at)
        which = np.clip(np.searchsorted(starts, x, side="right") - 1, 0, len(pieces) - 1)
        points, azimuth = np.empty((len(x), 2)), np.empty(len(x))
        for i, (begin, size, item, shift) in enumerate(pieces):
            mine = which == i
            if np.any(mine):
                local = np.clip(x[mine] - begin, 0.0, size) + shift
                points[mine], azimuth[mine] = item.sample(local) if isinstance(item, Axis) else item.path(local)
        points[x <= 0.0], points[x >= at] = runs[0].points[0], runs[-1].points[-1]
        return points, np.angle(np.exp(1j * azimuth))  # el azimut, en (−π, π]

    stations = np.asarray(stations_for(at, runs[0].step_m), dtype=np.float64)
    points, azimuth = sample(stations)
    s, p = _frozen(stations), _frozen(points)
    whole = replace(runs[0], curves=(), length_m=float(s[-1]), stations=s, points=p, azimuth=_frozen(azimuth))
    return whole, s, p, sample


def guide_axis(guide: Guide, curved: CurvedAxis, profile: RoadProfile, *, gradient_pct: float, landings: Sequence[object] = (),
               final_landing: object = None, kv_m: float | None = None, turns: Sequence[SwitchbackTurn] = ()) -> GuideAxis:
    """La rasante del eje con curvas ``curved`` de ``guide`` (A4; RF-032-06 a 08; el método, en :func:`level_line`) **sobre su abscisa**
    (no la cota interpolada de ``road_axis.plan_of_line``, que no ve los cambios de pendiente; N-9), desde la cota de arranque de la guía a
    su tope con ``gradient_pct`` (%), los rellanos ``landings``, el rellano final ``final_landing`` y los acuerdos de ``kv_m``; la tope sigue
    hasta el final del eje. Después, la comprobación del eje 3D de la 017 (RF-017-18, ``road_gradient.check_axis_3d`` con el perfil de pista
    ``profile``): cada tramo entre estaciones sobre pd avisa (``des.pit_guide_gradient``, con su abscisa y su lugar) y la media sobre pm
    avisa (``des.pit_ramp_mean_gradient``) y pide la confirmación de RF-017-17 (``mean_exceeded``); **el eje no se corrige**. Los rechazos,
    los de :func:`level_line`, con el lugar en el eje. Un eje partido en revueltas (``curved.switchbacks``) lleva las suyas (``turns``, de
    :func:`switchback_turns`; T07): cada tramo sin sus tangentes y el arco de cada revuelta entre ellos, con su pendiente ``g_r`` en la
    rasante y estaciones cada ``w`` m del eje entero; ``ValueError`` si no son sus cortes (un error del programa)."""
    whole, stations, points, sample = _whole(curved, turns)

    def place(s: float) -> tuple[float, float]:
        x, y = sample(np.array([s]))[0][0]
        return float(x), float(y)

    levels = level_line(guide.start_m, guide.top_m, gradient_pct, landings=landings, final_landing=final_landing, kv_m=kv_m,
                        length_m=float(stations[-1]), ramp=guide.ramp, code=guide.code, place=place, turns=turns)
    z = levels.at(stations)
    placed = tuple(replace(turn, level_in_m=float(levels.at(np.array([turn.start_m]), curves=False)[0]),
                           level_out_m=float(levels.at(np.array([turn.end_m]), curves=False)[0])) for turn in turns)
    notices: list[Notice] = list(curved.notices)
    exceeded = False
    for item in check_axis_3d(whole, z, profile, guide.ramp):
        if item.code == "des.road_axis3d_gradient":
            notices.append(Notice("des.pit_guide_gradient", dict(item.values)))
        elif item.code == "des.road_mean_gradient":
            exceeded = True
            notices.append(Notice("des.pit_ramp_mean_gradient", dict(item.values)))
    gradients = np.abs(np.diff(z)) / np.diff(stations)
    return GuideAxis(guide.code, guide.ramp, profile, curved, levels, _frozen(stations), _frozen(points), _frozen(z), tuple(notices),
                     mean_gradient(stations, z) * 100.0, float(gradients.max(initial=0.0)) * 100.0, exceeded, placed)


def _first_failure(test: Callable[[np.ndarray], np.ndarray], centre: np.ndarray, angles: np.ndarray, low: float, high: float
                   ) -> tuple[float, np.ndarray]:
    """Por los rayos de ``centre`` (local) en las direcciones ``angles`` (rad), la menor distancia en ``[low, high]`` donde ``test`` (sobre
    puntos locales) deja de cumplirse, y ese punto (local): barrido de :data:`SCAN_M` y bisección; ``high`` si se cumple en todo el
    tramo."""
    directions = np.column_stack([np.cos(angles), np.sin(angles)])
    t = np.arange(low, high, SCAN_M)
    t = np.append(t, high) if t.size == 0 or high - t[-1] > _FIT_TOL_M else t
    passed = np.asarray(test(centre + t[None, :, None] * directions[:, None, :]), dtype=bool)
    failing = ~passed
    if not np.any(failing):
        return high, centre + high * directions[0]
    first = np.where(failing.any(axis=1), failing.argmax(axis=1), len(t))
    reach = np.full(len(angles), high)
    for ray in np.flatnonzero(first < len(t)):
        k = int(first[ray])
        if k == 0:
            reach[ray] = t[0]
            continue
        lo, hi = float(t[k - 1]), float(t[k])
        for _ in range(_BISECTIONS):
            mid = 0.5 * (lo + hi)
            if bool(np.asarray(test((centre + mid * directions[ray])[None, :]), dtype=bool)[0]):
                lo = mid
            else:
                hi = mid
        reach[ray] = lo
    ray = int(np.argmin(reach))
    return float(reach[ray]), centre + reach[ray] * directions[ray]


def behind_switchbacks(guide: Guide, seated: Seat, switchbacks: Sequence[int]) -> tuple[int, ...]:
    """Los vértices de revuelta (``switchbacks``, sus números en la capa) **excavados detrás de la cara** (RF-032-13 con la DIFF-032e; T36):
    aquellos cuya estación del asiento ``seated`` va por la guía (``Seat.behind``). Su isla es la roca entre los dos tramos y
    :func:`check_switchbacks` no le pide caer sobre la berma de debajo. ``ValueError`` si un número no es un vértice interior de la guía (un
    error del programa: :func:`check_switchback_vertices` rechaza antes)."""
    stations = _switchback_stations(guide, seated, switchbacks)
    behind = set(seated.behind)
    return tuple(int(number) for number, k in zip(switchbacks, stations, strict=True) if k in behind)


def check_switchbacks(axis: GuideAxis, face: Face, *, berm_levels_m: Sequence[float], tolerance_m: float,
                      limit: Callable[[np.ndarray], np.ndarray] | None = None, behind: Sequence[int] = ()) -> None:
    """Las comprobaciones de las revueltas del eje ``axis`` (A4; RF-032-13 y 15) sobre la cara de la corta sin rampa ``face``: **la isla**
    (el círculo de radio ``Ri`` alrededor del centro del arco) **cae sobre la berma de debajo** —la más alta de ``berm_levels_m`` (las cotas
    de las bermas de la corta, con el fondo) que no pasa de la cota de entrada de la revuelta—: la cara llega a esa cota en todo el círculo,
    medido por :data:`ISLAND_RAYS` rayos desde el centro; y, con ``limit`` (la función que dice si cada punto absoluto ``(…, 2)`` está dentro
    del corte admitido de la 012), **la banda de la revuelta** (de ``Ri`` a ``Re + W/2`` del centro, entre sus dos tangencias) queda dentro.
    En una bombilla (T29), la banda que se mira es la de su arco principal (los ``ψ`` de su giro); las contracurvas son banda de tramo.
    ``tolerance_m`` es lo que una medida puede quedarse corta (m; media celda en una cara de la rejilla, plan A4). Rechazos (UI-09; nada se
    registra ni se cambia): ``des.pit_guide_switchback_island`` (con el radio necesario, ``Ri``, el disponible, la berma y el centro) y
    ``des.pit_guide_switchback_outside`` (con el radio exterior de la banda, el que queda dentro y el punto por donde sale). Las revueltas de
    ``behind`` (sus vértices; :func:`behind_switchbacks`) van **excavadas detrás de la cara** (DIFF-032e, T36): su isla es la roca entre los
    dos tramos y no se le pide caer sobre la berma; el límite, sí. ``ValueError`` si ninguna berma queda por debajo de una revuelta cuya isla
    se mira (un error del programa: la lista empieza en el fondo)."""
    tolerance = _positive(tolerance_m, "la tolerancia", zero=True)
    berms = sorted(float(level) for level in berm_levels_m)
    excavated = {int(number) for number in behind}
    common: dict[str, object] = {"obj": f"Rampa «{axis.name}»", "field": pitramp_key(axis.code, PitRampParam.SWITCHBACKS),
                                 "profile": axis.name}
    for turn in axis.turns:
        origin = np.asarray(turn.center, dtype=np.float64)
        if turn.vertex not in excavated:
            below = [level for level in berms if level <= turn.level_in_m + _BERM_TOL_M]
            if not below:
                raise ValueError(f"ninguna berma de {berms} está por debajo de la revuelta del vértice {turn.vertex} ({turn.level_in_m} m)")
            berm = below[-1]

            def on_berm(points: np.ndarray, origin: np.ndarray = origin, berm: float = berm) -> np.ndarray:
                level = np.asarray(face(points + origin), dtype=np.float64)
                return np.isfinite(level) & (level >= berm - _BERM_TOL_M)

            angles = np.arange(ISLAND_RAYS) * (2.0 * math.pi / ISLAND_RAYS)
            reach, _point = _first_failure(on_berm, np.zeros(2), angles, 0.0, turn.inner_m)
            if reach + tolerance < turn.inner_m - _FIT_TOL_M:
                raise DesignError("des.pit_guide_switchback_island", value=turn.inner_m, vertex=turn.vertex, needed=round(turn.inner_m, 3),
                                  available=round(reach, 3), berm=round(berm, 3), tolerance=round(tolerance, 3), **_place(origin),
                                  **common)
        if limit is None:
            continue

        def inside(points: np.ndarray, origin: np.ndarray = origin) -> np.ndarray:
            return np.asarray(limit(points + origin), dtype=bool)

        first = np.asarray(turn.start, dtype=np.float64) - origin
        sweep = np.linspace(0.0, turn.sweep_rad, max(2, math.ceil(abs(turn.sweep_rad) / (2.0 * math.pi) * ISLAND_RAYS) + 1))
        reach, point = _first_failure(inside, np.zeros(2), math.atan2(float(first[1]), float(first[0])) + sweep, turn.inner_m, turn.outer_m)
        if reach + tolerance < turn.outer_m - _FIT_TOL_M:
            raise DesignError("des.pit_guide_switchback_outside", value=turn.vertex, vertex=turn.vertex, needed=round(turn.outer_m, 3),
                              available=round(reach, 3), **_place(point + origin), **common)


# --- La banda (A5; T08) ------------------------------------------------------------------------------------------------------


ARC_STEP_DEG = 1.0
"""El giro máximo (°) del eje entre dos estaciones seguidas de la banda: en las curvas de la 017 y en las revueltas se intercalan estaciones
para que los bordes y el polígono no recorten los arcos (una cuerda de 1° deja fuera menos de 10⁻⁴ del área de su sector)."""
BAND_SIDES = ("left", "right")
"""Los lados de la banda, a la izquierda y a la derecha del sentido de la guía (el lado de la roca de cada tramo, ``Seat.rocks``)."""
_BAND_TOL_M = 1e-9
"""La tolerancia (m) de las abscisas de la banda: un cambio de ancho a menos de esto de una estación cae en ella."""
_TURNOUT_TOL_M = 1e-6
"""Lo que puede apartarse un vértice ensanchado del polígono de la banda del anillo de su apartadero (m): los dos salen de las mismas
estaciones por caminos distintos."""


def _ring_area(ring: np.ndarray) -> float:
    """El área (m²) de un anillo abierto ``(k, 2)`` (fórmula del área de Gauss, desde su primer vértice: sin perder precisión a 4,4 Mm)."""
    rel = np.asarray(ring, dtype=np.float64) - np.asarray(ring, dtype=np.float64)[0]
    x, y = rel[:, 0], rel[:, 1]
    return abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))) / 2.0


@dataclass(frozen=True, slots=True, eq=False)
class PlacedTurnout:
    """Un apartadero situado (A5; RF-032-14): su número (el orden en que se dio, desde 1), la abscisa del eje donde empieza (``start_m``),
    su largo y su ancho (m), su cota (``level_m``: la dada o la de la rasante en su comienzo; horizontal), su lado (``side``, el de la roca
    del tramo: ``"left"`` o ``"right"`` del sentido de la guía) y su anillo (``ring``, ``(k, 2)`` absoluto y abierto, de solo lectura): la
    franja entre el borde de la banda (``W/2``) y ``W/2`` más su ancho, a lo largo de su longitud."""

    number: int
    start_m: float
    length_m: float
    width_m: float
    level_m: float
    side: str
    ring: np.ndarray

    @property
    def end_m(self) -> float:
        """La abscisa donde acaba (m)."""
        return self.start_m + self.length_m

    @property
    def area_m2(self) -> float:
        """El área de su anillo (m²)."""
        return _ring_area(self.ring)


@dataclass(frozen=True, slots=True, eq=False)
class GuideBand:
    """La banda de una rampa por guía (A5; RF-032-13, 14 y 06): ``code`` y ``name`` de la rampa, el semiancho ``W/2`` (``half_width_m``), su
    rasante (``levels``, :class:`LevelLine`); por estación (las del eje, más los comienzos y finales de las revueltas, los apartaderos y el
    rellano final, y las intercaladas en los arcos, :data:`ARC_STEP_DEG`; **repetida** donde el ancho cambia de golpe: con el de antes y el de
    después), la abscisa (``stations``, m), el punto del eje (``points``, ``(n, 2)`` absolutos), la cota de la rasante (``z``) y el semiancho a
    la izquierda y a la derecha (``left_m`` y ``right_m``, m: ``W/2``, más el sobreancho ``Δ`` por dentro de una revuelta, el ancho de un
    apartadero o lo que el rellano final pasa de ``W``, del lado de la roca), de solo lectura; los bordes (``band``, ``pit_ramp.Band``: el
    eje y los bordes izquierdo y derecho con la cota de la rasante, horizontal en su anchura), el polígono (``polygon``, ``(m, 2)`` absoluto y
    abierto: ``pit_band.band_polygon`` sin margen, el borde izquierdo de ida y el derecho de vuelta), los apartaderos (``turnouts``,
    :class:`PlacedTurnout`), el rellano final (``final``, el :class:`PlacedLanding` de la rasante, con su ancho ``final_width_m``; ``None``
    sin él) y, por tramo entre dos estaciones seguidas, **el lado del hueco** (``hollow``, ``(n − 1, 2)`` de solo lectura, en el orden de
    :data:`BAND_SIDES`: si el borde izquierdo y el derecho de ese tramo miran al hueco; A8, RF-032-12): en los tramos del eje, el contrario
    del de la roca (``Seat.rocks``); en el arco de una revuelta, el borde que mira al hueco de los dos tramos que une (su normal hacia fuera,
    con producto escalar positivo con la suma de las normales hacia el hueco del final del tramo de llegada y del comienzo del de salida: el
    exterior al empezar, el interior al acabar, y nunca la cara de la roca); ninguno en los tramos de longitud nula (los cambios de ancho)."""

    code: str
    name: str
    half_width_m: float
    levels: LevelLine
    stations: np.ndarray
    points: np.ndarray
    z: np.ndarray
    left_m: np.ndarray
    right_m: np.ndarray
    band: Band
    polygon: np.ndarray
    turnouts: tuple[PlacedTurnout, ...]
    final: PlacedLanding | None
    final_width_m: float | None
    hollow: np.ndarray

    @property
    def length_m(self) -> float:
        """La longitud del eje (m)."""
        return float(self.stations[-1])

    @property
    def area_m2(self) -> float:
        """El área del polígono de la banda (m²): la calzada, el sobreancho de las revueltas, los apartaderos y el rellano final."""
        return _ring_area(self.polygon)


@dataclass(frozen=True, slots=True, eq=False)
class BandCells:
    """Las celdas de la banda en una rejilla (A5): la ventana de la rejilla que la contiene (``rows`` y ``cols``) y, en ella, las celdas con
    el centro dentro del polígono de la banda (``inside``, D-16 de la 013), la abscisa del eje de su punto más próximo (``abscissa``, m), su
    cota (``level``, m: la de la rasante en esa abscisa o, en un apartadero, la suya) y el número del apartadero (``turnout``; 0 fuera de
    ellos), ``NaN`` (y 0) fuera de la banda; el borde de la banda con su cota (``rings``: el polígono ``(m, 3)``, absoluto y abierto, con
    la cota de cada vértice, de solo lectura), el que la inserción usa para su anillo; y, por vértice de cada anillo, si el lado que empieza
    en él es del **borde del hueco** (``hollow``, ``(m,)`` de solo lectura; ``GuideBand.hollow``; los extremos de la banda no lo son), el
    que usa el caballón (A8). Arrays nuevos."""

    rows: slice
    cols: slice
    inside: np.ndarray
    abscissa: np.ndarray
    level: np.ndarray
    turnout: np.ndarray
    rings: tuple[np.ndarray, ...]
    hollow: tuple[np.ndarray, ...]

    @property
    def count(self) -> int:
        """El número de celdas de la banda."""
        return int(np.count_nonzero(self.inside))


def _turnout_start(turnout: object, levels: LevelLine) -> tuple[float, float]:
    """``(abscisa, cota)`` del comienzo de ``turnout``: la suya y la de la rasante allí (sin acuerdos), o donde la rasante (la poligonal)
    alcanza su cota por primera vez y esa cota."""
    station = getattr(turnout, "station", None)
    if station is not None:
        s = float(station)
        return s, float(levels.at(np.array([s]), curves=False)[0])
    level = float(getattr(turnout, "level"))
    bs, bz = np.asarray(levels.breaks_s), np.asarray(levels.breaks_z)
    if level <= bz[0] + _BAND_TOL_M:
        return float(bs[0]), level
    for s_lo, s_hi, z_lo, z_hi in zip(bs[:-1], bs[1:], bz[:-1], bz[1:]):
        if z_lo < level <= z_hi + _BAND_TOL_M:
            return float(s_lo + (min(level, z_hi) - z_lo) * (s_hi - s_lo) / (z_hi - z_lo)), level
    raise ValueError(f"la rasante no alcanza la cota {level} del apartadero (entre {bz[0]} y {bz[-1]} m)")


def _band_stations(abscissae: np.ndarray, azimuth: np.ndarray, length: float) -> np.ndarray:
    """Las abscisas ``abscissae`` (crecientes) con estaciones intercaladas donde el eje gira más de :data:`ARC_STEP_DEG` entre dos."""
    turning = np.degrees(np.abs(np.angle(np.exp(1j * np.diff(azimuth)))))
    steps = np.maximum(1, np.ceil(turning / ARC_STEP_DEG - 1e-9)).astype(int)
    pieces = [abscissae[:1]]
    for k, count in enumerate(steps):
        pieces.append(np.linspace(abscissae[k], abscissae[k + 1], count + 1)[1:])
    found = np.concatenate(pieces)
    found[-1] = length
    return found


def band_of(axis: GuideAxis, *, half_width_m: float, rocks: Sequence[str], turnouts: Sequence[object] = (),
            final_landing: object = None) -> GuideBand:
    """La banda del eje ``axis`` (A5; RF-032-13, 14 y 06; el método, en el módulo) con el semiancho ``half_width_m`` (``W/2``, m), el lado
    de la roca de cada tramo entre revueltas (``rocks``, ``Seat.rocks``), los apartaderos ``turnouts`` (``pit_ramp_def.Turnout``: largo, ancho
    y cota **o** abscisa) y el rellano final ``final_landing`` (``pit_ramp_def.FinalLanding``: largo y ancho; el de la rasante del eje).
    Semiancho ``W/2`` a cada lado; en el arco principal de cada revuelta, ``W/2 + Δ`` por dentro (del lado del giro: la banda va de ``Ri`` a
    ``Re + W/2``; las contracurvas de una bombilla, ``W/2``); en un
    apartadero, su ancho más del lado de la roca a lo largo de su longitud, horizontal a su cota (la dada, desde donde la rasante la alcanza,
    o la de la rasante en su abscisa); en el rellano final, el ancho pedido (lo que pasa de ``W``, del lado de la roca; si no pasa, ``W``).
    Rechazo (RF-032-15; UI-09; nada se registra): ``des.pit_guide_turnout_place`` si un apartadero no cabe entero en un tramo del eje entre
    sus extremos y las revueltas (con el apartadero, de dónde a dónde iría, el tramo donde cabría y el lugar). ``ValueError`` si los lados de
    la roca no son uno por tramo, el semiancho no es el de las revueltas o el rellano final no es el de la rasante (errores del programa)."""
    half = _positive(half_width_m, "el semiancho de la banda")
    turns = axis.turns
    if len(rocks) != len(turns) + 1 or any(side not in BAND_SIDES for side in rocks):
        raise ValueError(f"los lados de la roca son uno por tramo entre revueltas ({len(turns) + 1}) y {' o '.join(BAND_SIDES)}, no {rocks!r}")
    for turn in turns:
        if abs(turn.half_width_m - half) > _BAND_TOL_M:
            raise ValueError(f"el semiancho de la banda ({half} m) no es el de la revuelta del vértice {turn.vertex} ({turn.half_width_m} m)")
    levels = axis.levels
    final = next((item for item in levels.landings if item.final), None)
    if (final is None) != (final_landing is None):
        raise ValueError("el rellano final de la banda es el de la rasante del eje: los dos o ninguno")
    if final is not None and abs(float(getattr(final_landing, "length_m")) - final.length_m) > _BAND_TOL_M:
        raise ValueError(f"el rellano final de la banda ({getattr(final_landing, 'length_m')} m) no es el de la rasante ({final.length_m} m)")
    sample = _whole(axis.curved, turns)[3]
    length = axis.length_m
    bounds = [0.0, *(item for turn in turns for item in (turn.entry_m, turn.exit_m)), length]
    runs = [(bounds[2 * k], bounds[2 * k + 1]) for k in range(len(turns) + 1)]
    side_of = {side: k for k, side in enumerate(BAND_SIDES)}
    features = [(turn.start_m, turn.end_m, 0 if turn.deflection_rad > 0.0 else 1, turn.widening_m) for turn in turns]
    placed: list[tuple[int, float, float, float, float, int]] = []
    for number, turnout in enumerate(turnouts, start=1):
        start, level = _turnout_start(turnout, levels)
        size = _positive(getattr(turnout, "length_m"), "el largo del apartadero")
        width = _positive(getattr(turnout, "width_m"), "el ancho del apartadero")
        home = [k for k, (lo, hi) in enumerate(runs) if lo - _BAND_TOL_M <= start and start + size <= hi + _BAND_TOL_M]
        if not home:
            at = min(max(start, 0.0), length)
            low, high = next(((lo, hi) for lo, hi in runs if at <= hi + _BAND_TOL_M), runs[-1])
            raise DesignError("des.pit_guide_turnout_place", obj=f"Rampa «{axis.name}»", field=pitramp_key(axis.code, PitRampParam.TURNOUTS),
                              value=number, profile=axis.name, turnout=number, station=round(start, 3), end=round(start + size, 3),
                              length=round(size, 3), low=round(low, 3), high=round(high, 3), **_place(sample(np.array([at]))[0][0]))
        side = side_of[rocks[home[0]]]
        placed.append((number, start, size, width, level, side))
        features.append((start, start + size, side, width))
    final_width: float | None = None
    if final is not None:
        final_width = _positive(getattr(final_landing, "width_m"), "el ancho del rellano final")
        features.append((final.start_m, final.end_m, side_of[rocks[-1]], max(final_width - 2.0 * half, 0.0)))
    marks = np.array([b for lo, hi, _side, _extra in features for b in (lo, hi) if 0.0 < b < length])
    abscissae = np.unique(np.clip(np.concatenate([np.asarray(axis.stations, dtype=np.float64), marks]), 0.0, length))
    abscissae = abscissae[np.concatenate([[True], np.diff(abscissae) > _BAND_TOL_M])]
    abscissae[-1] = length
    s_all = _band_stations(abscissae, sample(abscissae)[1], length)

    def widths(s: np.ndarray, before: bool) -> np.ndarray:
        found = np.full((len(s), 2), half)
        for lo, hi, side, extra in features:
            on = (s > lo + _BAND_TOL_M) & (s <= hi + _BAND_TOL_M) if before else (s >= lo - _BAND_TOL_M) & (s < hi - _BAND_TOL_M)
            found[on, side] = np.maximum(found[on, side], half + extra)
        return found

    before, after = widths(s_all, True), widths(s_all, False)
    before[0], after[-1] = after[0], before[-1]
    count = np.where(np.any(before != after, axis=1), 2, 1)
    stations = np.repeat(s_all, count)
    first = np.cumsum(count) - count
    sides = np.empty((len(stations), 2))
    sides[first] = before
    sides[first + count - 1] = after
    points, azimuth = sample(stations)
    z = levels.at(stations)
    normal = np.column_stack([-np.cos(azimuth), np.sin(azimuth)])
    left, right = points + sides[:, :1] * normal, points - sides[:, 1:] * normal
    hollow = _hollow_sides(axis, rocks, stations, points, left, right)
    band = Band(half, _frozen(np.column_stack([points, z])), _frozen(np.column_stack([left, z])), _frozen(np.column_stack([right, z])))
    with np.errstate(invalid="ignore", divide="ignore"):  # las estaciones repetidas: band_polygon solo usa la dirección de los extremos
        outline = band_polygon(band, 0.0)
    outline = outline[np.hypot(*(outline - np.roll(outline, 1, axis=0)).T) > _BAND_TOL_M]
    found_turnouts = []
    for number, start, size, width, level, side in placed:
        at, heading = sample(s_all[(s_all >= start - _BAND_TOL_M) & (s_all <= start + size + _BAND_TOL_M)])
        across = (1.0 if side == 0 else -1.0) * np.column_stack([-np.cos(heading), np.sin(heading)])
        ring = np.vstack([at + half * across, (at + (half + width) * across)[::-1]])
        found_turnouts.append(PlacedTurnout(number, start, size, width, level, BAND_SIDES[side], _frozen(ring)))
    return GuideBand(axis.code, axis.name, half, levels, _frozen(stations), _frozen(points), _frozen(z), _frozen(sides[:, 0]),
                     _frozen(sides[:, 1]), band, _frozen(outline), tuple(found_turnouts), final, final_width, _frozen(hollow))


def _hollow_normal(sample: Callable[[np.ndarray], tuple[np.ndarray, np.ndarray]], s: float, rock: str) -> np.ndarray:
    """La normal unitaria hacia el hueco del eje en la abscisa ``s`` con la roca a ``rock``."""
    azimuth = float(sample(np.array([s]))[1][0])
    left = np.array([-math.cos(azimuth), math.sin(azimuth)])
    return left if rock == "right" else -left


def _hollow_sides(axis: GuideAxis, rocks: Sequence[str], stations: np.ndarray, points: np.ndarray, left: np.ndarray, right: np.ndarray
                  ) -> np.ndarray:
    """``GuideBand.hollow``: por tramo entre dos estaciones, si su borde izquierdo y su derecho son del hueco (A8)."""
    found = np.zeros((len(stations) - 1, 2), dtype=bool)
    middle = (stations[:-1] + stations[1:]) / 2.0
    real = np.diff(stations) > _BAND_TOL_M
    turns = axis.turns
    run = np.searchsorted(np.array([turn.end_m for turn in turns]), middle, side="right")
    for k, rock in enumerate(rocks):
        found[real & (run == k), BAND_SIDES.index(rock) ^ 1] = True
    if turns:
        sample = _whole(axis.curved, turns)[3]
        centre = (points[:-1] + points[1:]) / 2.0
        outward = np.stack([(left[:-1] + left[1:]) / 2.0 - centre, (right[:-1] + right[1:]) / 2.0 - centre], axis=1)
        for j, turn in enumerate(turns):
            arriving = _hollow_normal(sample, turn.entry_m, rocks[j])
            towards = arriving + _hollow_normal(sample, turn.exit_m, rocks[j + 1])
            if math.hypot(*towards) <= 1e-9:  # dos tramos con el hueco en sentidos opuestos: el de llegada
                towards = arriving
            mine = real & (middle > turn.start_m) & (middle < turn.end_m)
            found[mine] = (outward[mine] @ towards) > 0.0
    return found


def _band_edges(band: GuideBand) -> tuple[np.ndarray, np.ndarray]:
    """El polígono de la banda ``(m, 3)`` (el borde izquierdo de ida y el derecho de vuelta sin vértices repetidos, como ``polygon``) con la
    cota de cada vértice:
    la de la rasante en su estación y, en los vértices **ensanchados** de un apartadero (más allá de ``W/2`` y sobre su anillo, a
    :data:`_TURNOUT_TOL_M`), la del apartadero, que es horizontal; y, por vértice, si el lado que empieza en él es del borde del hueco
    (``GuideBand.hollow``; los dos extremos de la banda no lo son). De solo lectura."""
    left, right = np.asarray(band.band.left, dtype=np.float64), np.asarray(band.band.right, dtype=np.float64)
    edges = np.vstack([left, right[::-1]])
    widened = np.concatenate([np.asarray(band.left_m), np.asarray(band.right_m)[::-1]]) > band.half_width_m + _BAND_TOL_M
    for item in band.turnouts:
        ring = np.asarray(item.ring, dtype=np.float64)
        a, b = ring, np.roll(ring, -1, axis=0)
        e = b - a
        rel = edges[:, None, :2] - a[None, :, :]
        u = np.clip(np.sum(rel * e[None], axis=-1) / np.sum(e * e, axis=-1)[None], 0.0, 1.0)
        on_ring = np.min(np.hypot(*(rel - u[..., None] * e[None]).transpose(2, 0, 1)), axis=1) <= _TURNOUT_TOL_M
        edges[widened & on_ring, 2] = item.level_m
    hollow = np.asarray(band.hollow)
    flags = np.concatenate([hollow[:, 0], [False], hollow[::-1, 1], [False]])
    kept = np.hypot(*(edges[:, :2] - np.roll(edges[:, :2], 1, axis=0)).T) > _BAND_TOL_M  # sin los repetidos, como ``polygon``
    previous = None
    for k in range(len(edges)):
        if kept[k]:
            previous = k
        elif previous is not None:
            flags[previous] = flags[k]  # el lado que sale del vértice que se queda es el que salía del repetido
    edges, flags = edges[kept], flags[kept]
    edges.flags.writeable = False
    flags.flags.writeable = False
    return edges, flags


def _nearest_chord(grid: Grid, rows: slice, cols: slice, mask: np.ndarray, path: np.ndarray, chord: np.ndarray) -> np.ndarray:
    """La abscisa (m, a lo largo de la poligonal ``path`` de abscisas ``chord`` en sus vértices) del punto más próximo de ella a los centros de
    las celdas ``mask`` de la ventana ``rows`` × ``cols`` de ``grid``; a igual distancia, el tramo anterior. Para las celdas de la banda que la
    regla de la 014 deja sin abscisa (:func:`band_cells`)."""
    r, c = np.nonzero(mask)
    x = grid.west + (cols.start + c + 0.5) * grid.dx - path[0, 0]
    y = grid.north - (rows.start + r + 0.5) * grid.dy - path[0, 1]
    local = path - path[0]
    start, step = local[:-1], np.diff(local, axis=0)
    length2 = (step * step).sum(axis=1)
    found = np.empty(len(r))
    for begin in range(0, len(r), _FACE_CHUNK):
        px, py = x[begin:begin + _FACE_CHUNK, None], y[begin:begin + _FACE_CHUNK, None]
        u = np.clip(((px - start[:, 0]) * step[:, 0] + (py - start[:, 1]) * step[:, 1]) / np.where(length2 > 0.0, length2, 1.0), 0.0, 1.0)
        gap = np.hypot(px - start[:, 0] - u * step[:, 0], py - start[:, 1] - u * step[:, 1])
        best = np.argmin(gap, axis=1)
        pick = np.arange(len(best))
        found[begin:begin + _FACE_CHUNK] = chord[best] + u[pick, best] * (chord[best + 1] - chord[best])
    return found


def band_cells(band: GuideBand, grid: Grid) -> BandCells:
    """Las celdas de ``band`` en la rejilla ``grid`` (A5): las de centro dentro de su polígono (D-16 de la 013) en la ventana de la rejilla
    que lo contiene, con la abscisa de su punto más próximo del eje (``quarry.axis_abscissa``, la regla de los corredores de la 014, sobre
    el eje por las estaciones de la banda y llevada de la longitud de esa poligonal a la abscisa del eje) y la cota de la rasante en ella
    (``LevelLine.at``, con sus acuerdos); en las de un apartadero, su cota y su número. La ventana deja fuera del polígono el ancho del anillo
    de la inserción (``pit_guide_insert.RING_CELLS`` celdas y una más), ``rings`` lleva el borde con su cota y ``hollow``, sus lados del
    borde del hueco (:func:`_band_edges`). Una banda fuera de la rejilla no tiene celdas."""
    polygon = np.asarray(band.polygon, dtype=np.float64)
    units = to_cell_units([polygon], grid)[0]
    pad = int(math.ceil(RING_CELLS)) + 1
    c0 = min(max(int(math.floor(units[:, 0].min())) - pad, 0), grid.ncols)
    r0 = min(max(int(math.floor(units[:, 1].min())) - pad, 0), grid.nrows)
    c1 = max(min(int(math.ceil(units[:, 0].max())) + pad, grid.ncols), c0)
    r1 = max(min(int(math.ceil(units[:, 1].max())) + pad, grid.nrows), r0)
    rows, cols = slice(r0, r1), slice(c0, c1)
    shape = (r1 - r0, c1 - c0)
    level = np.full(shape, np.nan)
    abscissa = np.full(shape, np.nan)
    turnout = np.zeros(shape, dtype=np.int64)
    edges, flags = _band_edges(band)
    rings, hollow = (edges,), (flags,)
    if 0 in shape:
        return BandCells(rows, cols, np.zeros(shape, dtype=bool), abscissa, level, turnout, rings, hollow)
    shift = np.array([c0, r0], dtype=np.float64)
    inside = cells_inside([units - shift], *shape)
    points = np.asarray(band.points, dtype=np.float64)
    distinct = np.concatenate([[True], np.hypot(*np.diff(points, axis=0).T) > _BAND_TOL_M])
    path, along = points[distinct], np.asarray(band.stations, dtype=np.float64)[distinct]
    chord = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
    reach = max(float(np.max(band.left_m)), float(np.max(band.right_m)), *(band.half_width_m + item.width_m for item in band.turnouts))
    sigma, _unclipped = axis_abscissa([path], reach + math.hypot(grid.dx, grid.dy), grid, (rows, cols))
    lost = inside & ~np.isfinite(sigma)
    if np.any(lost):
        sigma[lost] = _nearest_chord(grid, rows, cols, lost, path, chord)
    inside &= np.isfinite(sigma)
    abscissa[inside] = np.interp(sigma[inside], chord, along)
    level[inside] = band.levels.at(abscissa[inside])
    for item in band.turnouts:
        mine = cells_inside([to_cell_units([item.ring], grid)[0] - shift], *shape) & inside & (turnout == 0)
        level[mine] = item.level_m
        turnout[mine] = item.number
    return BandCells(rows, cols, inside, abscissa, level, turnout, rings, hollow)
