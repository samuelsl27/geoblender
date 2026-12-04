# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco B de la rampa de la corta por guía (spec 032, T24; CE-032-06; HU-032-1, HU-032-5; RF-032-01, 03, 04, 13, 19, 20; D-11; S-6).

Solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``, con ``GEOBLENDER_BANK_B_DIR``, de solo lectura); sin él, se omite y **no cuenta como verde**.
``tests/unit/design/test_pit_guide_bank.py`` comprueba, con datos sintéticos e inventados y en el «verde», sus ayudas y que se omite.

**Las cifras esperadas, los parámetros y la forma del banco no están aquí** (el código es público): se leen del fichero privado de la documentación (:mod:`tests.support.bank_figures`, recurso
``docs``). Sin la documentación, la comparación se omite con su motivo y **no cuenta como verde**. La salida no escribe ninguna ruta, ningún nombre de fichero ni ninguna coordenada del banco.

**CE-032-06** pide que, con la guía de la referencia (la planta del eje de su rampa), la banda, la pendiente y las cotas del fichero privado, sin rellano intermedio, la rampa por guía dé la
longitud, la pendiente media y la máxima, el desmonte de más, el terraplén (ningún hallazgo con la tolerancia de D-8; el volumen se dice) y las revueltas de la referencia dentro de las tolerancias
de D-11. Lo que se ejecuta:

1. **Las cifras de la referencia** (``test_a_…``): el eje del banco (el de la capa de ejes con el avance y el tipo de la forma) trae las cifras del fichero privado, su longitud en planta es la suya,
   arranca y acaba en las cotas de los parámetros y tiene las revueltas que dice (un tramo que gira al menos :data:`HAIRPIN_DEG` en el menor recorrido: :func:`hairpins`).
2. **Qué es el desmonte de más de la referencia** (``test_b_…``): la excavación del avance **sin la rampa** (la de la forma, ``patron_excavacion_sin_rampa``) menos la del avance **con ella**
   (``patron_excavacion_avance``), donde baja, es el desmonte de la referencia dentro de su tolerancia: es la misma cuenta que ``des.pit_guide_cut_m3`` (lo que la rampa excava de más). Lo que sube
   (la roca que la referencia deja bajo su rampa) se dice.
3. **La rampa por guía en el frente del avance** (``test_c_…``; la de la T20, ``pit_guide_front.front_steps``): el frente sin rampa es la excavación del avance sin ella (sobre el terreno, fuera
   de ella), el terreno es el de partida, la final es la del pit y el dominio, la huella del pit; con cada talud de :data:`faces_of` (el perfil de un solo talud: el de las calizas y el del
   resto, que acotan el real).
4. **La rampa por guía en la corta ascendente** (``test_d_…``; la de la fase B, ``pit_guide_store.guide_steps``): la corta de la 018 **desde el fondo del avance sin rampa** (la mayor meseta a la
   cota de fondo de su huella, ``design.pit_bench.ascend``), sin rampas de la 018, sectores ni roseta (el banco no trae su croquis), con cada talud. **No desde el fondo del pit final**: la guía
   de la referencia va por ese fondo casi entera (la salida dice cuánto) y las paredes del pit final quedan lejos de ella; la rampa de la referencia es la del frente del avance.
5. **El talud por material** (``test_e_…``): el de la referencia es de 72° en las calizas y de 60° en el resto, por material (spec 025, sin hacer): con un solo talud, las cifras de 3 y 4
   **acotan** las reales y **no cuentan como verde**; esta prueba se omite con ese motivo.

**La guía** (:func:`guide_of`; RF-032-01 y 03): la planta del eje de la referencia, con la revuelta en **un vértice**: el punto medio del tramo que gira (:func:`hairpins`); los puntos de la
planta que caen fuera de la huella de la corta sin rampa (o a menos de ``guia_dentro_m`` de su borde) se llevan al centro de la celda más próxima de esa huella a esa distancia (una guía se
dibuja dentro de la corta: RF-032-03) y la planta se simplifica a ``guia_simplificar_m`` sin salir de la huella. La salida dice cuánto se movió. El desvío máximo, el margen, la distancia de la
guía al borde y la simplificación, el paso de estaciones y los radios del perfil de pista son **HIPÓTESIS de esta comparación** (el fichero privado: la referencia no los trae); la pendiente de
la revuelta es la que la referencia lleva en su tramo de giro (medida). Las superficies se llevan a una rejilla **cuadrada** de :data:`CELL_M` (las envolventes la piden, ADR-0014) con el
remuestreo de Geoblender, en la ventana de la huella del avance y la guía con :data:`PAD_M` de margen.

**Lo que se declara y no se ajusta**: las tolerancias de D-11 (longitud ±5 %, desmonte ±10 %, pendiente media entre las dos cifras, máxima ≤ la de diseño, ningún hallazgo de terraplén con la
tolerancia de D-8, las revueltas de la referencia) y los parámetros del fichero privado. **Nunca se ajusta un parámetro para que pase**: una cifra fuera de su tolerancia, o una rampa que
Geoblender rechaza, **falla y dice la cifra o el rechazo**.
"""

from __future__ import annotations

import math
import re
import tempfile
import unittest
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from tests.banco.a.test_pit import _components, perimeter_of
from tests.support import bank_figures
from tests.support import bank_folder as bank
from tests.support.bank_folder import BankShapeError
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
geotiff = import_geoblender("gis.geotiff")
grid_mod = import_geoblender("gis.grid")
vector = import_geoblender("gis.vector")
design_model = import_geoblender("design.model")
messages = import_geoblender("design.messages")
pit_bench = import_geoblender("design.pit_bench")
pit_guide_front = import_geoblender("design.pit_guide_front")
pit_guide_store = import_geoblender("design.pit_guide_store")
pit_model = import_geoblender("design.pit_model")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
pit_surface = import_geoblender("design.pit_surface")
road_model = import_geoblender("design.road_model")
road_profiles = import_geoblender("design.road_profiles")

NAME = "CE-032-06"
BANK_NAME = "b"
ENV = bank.ENV_B
CELL_M = 0.5
"""El paso de la rejilla cuadrada de la comparación (m): el del banco, redondeado (sus celdas no son cuadradas)."""
PAD_M = 160.0
"""El margen de la ventana de la comparación alrededor de la huella del avance y de la guía (m): caben las paredes de la corta ascendente."""
HAIRPIN_DEG = 170.0
"""Lo que gira, como poco, el tramo de una revuelta de la referencia (°)."""
FLAT_TOL_M = 0.05
"""Una celda está en el fondo si dista de su cota a lo sumo esto (m)."""
FACE_TOL_M = 1e-6
"""Lo que una celda tiene que quedar bajo el terreno para ser de la huella (m; el de ``pit_guide_front``)."""
LEVEL_TOL_M = 1e-6
GRADIENT_TOL_PCT = 1e-6
"""La pendiente máxima puede pasar de la de diseño solo por el redondeo (%)."""
ROAD_CODE = "pista_banco"
ROAD_NAME = "PISTA DEL BANCO"
RAMP_CODE = "rampa_banco"
RAMP_NAME = "RAMPA DEL BANCO"
LAYER = "gis_fea_guia_banco"
FEATURE = "guía del banco"
LANES = 3.0
"""El ancho de la banda es la calzada del perfil de pista (``LANES`` × el ancho del vehículo, sin arcén ni caballón: lo que el fichero privado da es el ancho)."""
ROAD_CLASS = "Pista de transporte"
CUT_ANGLE_DEG, FILL_ANGLE_DEG, REACH_M = 53.0, 31.0, 48.0
"""Los valores del perfil de pista que la rampa por guía no usa (los de la 017: taludes de la pista y alcance de la búsqueda)."""


class NotInBank(BankShapeError):
    """El banco no trae lo que se busca (la comparación se omite con su motivo, no falla)."""


# --- El fichero privado ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Expected:
    """Las cifras de la referencia (``esperado``): longitud (m) y su tolerancia (%), pendiente media mínima y máxima (%), pendiente máxima (%), desmonte (m³) y su tolerancia (%), terraplén (m³) y
    revueltas."""

    length_m: float
    length_tol_pct: float
    mean_min_pct: float
    mean_max_pct: float
    max_pct: float
    cut_m3: float
    cut_tol_pct: float
    fill_m3: float
    switchbacks: int

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Expected:
        number = bank_figures.number
        fill = table.get("terraplen_m3")
        turns = table.get("revueltas")
        if isinstance(fill, bool) or not isinstance(fill, (int, float)) or not math.isfinite(fill) or fill < 0:
            raise BankShapeError("el fichero de las cifras: «terraplen_m3» no es un número ≥ 0")
        if isinstance(turns, bool) or not isinstance(turns, int) or turns < 0:
            raise BankShapeError("el fichero de las cifras: «revueltas» no es un entero ≥ 0")
        return cls(number(table, "longitud_m"), number(table, "longitud_tolerancia_pct"), number(table, "pendiente_media_min_pct"), number(table, "pendiente_media_max_pct"),
                   number(table, "pendiente_max_pct"), number(table, "desmonte_m3"), number(table, "desmonte_tolerancia_pct"), float(fill), turns)


@dataclass(frozen=True, slots=True)
class Params:
    """Los parámetros de la comparación (``parametros``): los de la referencia (banda, pendiente, cotas, revuelta, rellano final, caballón, perfil de banco y taludes, modo) y las HIPÓTESIS de
    esta comparación (desvío, margen, la guía dentro de la corta y su simplificación, paso de estaciones y radios del perfil de pista)."""

    width_m: float
    gradient_pct: float
    start_m: float
    top_m: float
    inner_radius_m: float
    widening_m: float
    axis_radius_m: float
    final_length_m: float
    final_width_m: float
    hump_m: float
    height_m: float
    berm_m: float
    face_hard_deg: float
    face_rest_deg: float
    floor_m: float
    mode: str
    deviation_m: float
    margin_m: float
    inset_m: float
    simplify_m: float
    station_m: float
    curve_radius_m: float
    min_radius_m: float

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Params:
        number = bank_figures.number
        if table.get("rellanos_intermedios") != []:
            raise BankShapeError("el fichero de las cifras: CE-032-06 es sin rellano intermedio («rellanos_intermedios» = [])")
        margin = table.get("margen_m")
        if isinstance(margin, bool) or not isinstance(margin, (int, float)) or not math.isfinite(margin) or margin < 0:
            raise BankShapeError("el fichero de las cifras: «margen_m» no es un número ≥ 0")
        mode = bank_figures.text(table, "modo")
        if mode not in ("widen", "inside"):
            raise BankShapeError("el fichero de las cifras: «modo» es «widen» o «inside»")
        return cls(number(table, "ancho_m"), number(table, "pendiente_pct"), number(table, "cota_arranque_m"), number(table, "cota_tope_m"), number(table, "radio_interior_revuelta_m"),
                   number(table, "sobreancho_m"), number(table, "radio_eje_m"), number(table, "rellano_final_largo_m"), number(table, "rellano_final_ancho_m"), number(table, "caballon_m"),
                   number(table, "altura_banco_m"), number(table, "berma_m"), number(table, "talud_calizas_deg"), number(table, "talud_resto_deg"), number(table, "cota_fondo_m"), mode,
                   number(table, "desvio_m"), float(margin), number(table, "guia_dentro_m"), number(table, "guia_simplificar_m"), number(table, "estacion_m"),
                   number(table, "radio_curva_m"), number(table, "radio_minimo_m"))


def faces_of(params: Params) -> tuple[float, ...]:
    """Los taludes con que se compara (°): el de las calizas y el del resto, cada uno como talud único (acotan el real, que es por material)."""
    return tuple(dict.fromkeys((params.face_hard_deg, params.face_rest_deg)))


@dataclass(frozen=True, slots=True)
class Layout:
    """Cómo trae el banco la referencia: los patrones de los ficheros y sus versiones, la carpeta que se excluye, la capa de ejes, el avance y el tipo, y las claves de sus cifras."""

    roads: re.Pattern[str]
    version: int
    excluded: re.Pattern[str]
    axes_layer: str
    advance_key: str
    advance: str
    kind_key: str
    kind: str
    figure_keys: Mapping[str, str]
    ground: re.Pattern[str]
    pit: re.Pattern[str]
    advance_surface: re.Pattern[str]
    plain_surface: re.Pattern[str]
    plain_version: int

    @classmethod
    def from_mapping(cls, table: Mapping[str, Any]) -> Layout:
        text, pattern = bank_figures.text, bank_figures.pattern
        keys = bank_figures.section(table, "claves_cifras")
        versions = []
        for key in ("version", "version_sin_rampa"):
            value = table.get(key)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise BankShapeError(f"el fichero de las cifras: «{key}» no es un entero ≥ 0")
            versions.append(value)
        number = re.compile(r"\d+")
        match = number.search(text(table, "valor_avance"))
        if match is None:
            raise BankShapeError("el fichero de las cifras: «valor_avance» no lleva el número del avance")
        return cls(pattern(table, "patron_pistas", "version"), versions[0], pattern(table, "excluir_carpetas"), text(table, "capa_ejes"), text(table, "clave_avance"),
                   text(table, "valor_avance"), text(table, "clave_tipo"), text(table, "valor_tipo"),
                   {key: text(keys, key) for key in ("longitud", "pendiente_media", "pendiente_max", "revueltas", "desmonte", "terraplen")},
                   pattern(table, "patron_terreno"), pattern(table, "patron_pit", "fondo"), pattern(table, "patron_excavacion_avance", "avance", "version"),
                   pattern(table, "patron_excavacion_sin_rampa", "avance", "version"), versions[1])

    @property
    def advance_number(self) -> int:
        return int(re.search(r"\d+", self.advance).group(0))  # type: ignore[union-attr]  # comprobado al leer


def private_figures() -> tuple[Expected, Params, Layout]:
    """Las cifras, los parámetros y la forma del fichero privado; :class:`unittest.SkipTest` sin la documentación."""
    found = bank_figures.figures(BANK_NAME, NAME)
    return (Expected.from_mapping(bank_figures.section(found, "esperado")), Params.from_mapping(bank_figures.section(found, "parametros")),
            Layout.from_mapping(bank_figures.section(found, "forma")))


# --- La tolerancia de D-11 ------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Figures:
    """Las cifras de una rampa (las de la referencia o las de Geoblender): longitud (m), pendiente media y máxima (%), desmonte de más (m³), terraplén (m³; con ``fill_found``, si hay hallazgo de
    terraplén con la tolerancia de D-8) y revueltas; y, para decirlas, lo que se deja (m³), el desvío real (m) y el radio mínimo (m)."""

    length_m: float
    mean_pct: float
    max_pct: float
    cut_m3: float
    fill_m3: float
    fill_found: bool
    switchbacks: int
    left_m3: float | None = None
    deviation_m: float | None = None
    radius_m: float | None = None


def relative(found: float, wanted: float) -> float:
    """``found / wanted − 1``; ``ValueError`` con una referencia que no es positiva."""
    if not wanted > 0.0:
        raise ValueError(f"la cifra de la referencia ha de ser positiva para compararla (es {wanted!r})")
    return found / wanted - 1.0


def checks(found: Figures, expected: Expected) -> list[tuple[str, bool, str]]:
    """Cada cifra de ``found`` frente a su tolerancia (D-11): ``(nombre, dentro, texto)``, en el orden de CE-032-06."""
    length = relative(found.length_m, expected.length_m)
    cut = relative(found.cut_m3, expected.cut_m3)
    return [
        ("longitud", abs(length) * 100.0 <= expected.length_tol_pct,
         f"longitud {bank.number(found.length_m, 2)} m frente a {bank.number(expected.length_m, 1)} m ({bank.percent(length, 2)}; tolerancia ±{bank.number(expected.length_tol_pct, 1)} %)"),
        ("pendiente media", expected.mean_min_pct - GRADIENT_TOL_PCT <= found.mean_pct <= expected.mean_max_pct + GRADIENT_TOL_PCT,
         f"pendiente media {bank.number(found.mean_pct, 2)} % (entre {bank.number(expected.mean_min_pct, 2)} y {bank.number(expected.mean_max_pct, 2)} %)"),
        ("pendiente máxima", found.max_pct <= expected.max_pct + GRADIENT_TOL_PCT,
         f"pendiente máxima {bank.number(found.max_pct, 2)} % (≤ {bank.number(expected.max_pct, 2)} %)"),
        ("desmonte de más", abs(cut) * 100.0 <= expected.cut_tol_pct,
         f"desmonte de más {bank.number(found.cut_m3, 0)} m³ frente a {bank.number(expected.cut_m3, 0)} m³ ({bank.percent(cut, 2)}; tolerancia ±{bank.number(expected.cut_tol_pct, 1)} %)"),
        ("terraplén", not found.fill_found if expected.fill_m3 == 0.0 else found.fill_found,
         f"terraplén {bank.number(found.fill_m3, 1)} m³, {'con' if found.fill_found else 'sin'} hallazgo con la tolerancia de D-8 (la referencia, {bank.number(expected.fill_m3, 0)} m³)"),
        ("revueltas", found.switchbacks == expected.switchbacks, f"revueltas {found.switchbacks} (la referencia, {expected.switchbacks})"),
    ]


def outside(found: Figures, expected: Expected) -> list[str]:
    """Los nombres de las cifras de ``found`` fuera de su tolerancia (D-11), en su orden."""
    return [name for name, inside, _text in checks(found, expected) if not inside]


# --- La geometría de la referencia ----------------------------------------------------------------------------------------


def stations(points: np.ndarray) -> np.ndarray:
    """La abscisa en planta (m) de cada punto de ``points`` ``(k, ≥ 2)``."""
    xy = np.asarray(points, dtype=np.float64)[:, :2]
    return np.concatenate(([0.0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))))


def hairpins(points: np.ndarray, min_turn_deg: float = HAIRPIN_DEG) -> list[tuple[int, int]]:
    """Los tramos de revuelta de la planta ``points`` (``(k, ≥ 2)``): de cada vértice, el menor recorrido hasta uno en que el rumbo ha girado al menos ``min_turn_deg`` en un sentido; de los que se
    solapan, el más corto, y sin solaparse, en su orden. Cada uno, ``(i, j)``: los índices de los vértices donde empieza y acaba."""
    xy = np.asarray(points, dtype=np.float64)[:, :2]
    segments = np.diff(xy, axis=0)
    keep = np.hypot(*segments.T) > 0.0
    index = np.flatnonzero(keep)
    heading = np.unwrap(np.arctan2(segments[keep, 1], segments[keep, 0]))
    s = stations(xy)
    limit = math.radians(min_turn_deg)
    windows: list[tuple[float, int, int]] = []
    for a in range(len(heading)):
        hit = np.flatnonzero(np.abs(heading[a:] - heading[a]) >= limit)
        if hit.size:
            b = a + int(hit[0])
            i, j = int(index[a]), int(index[b]) + 1
            windows.append((s[j] - s[i], i, j))
    chosen: list[tuple[int, int]] = []
    for _length, i, j in sorted(windows):
        if all(j <= a or i >= b for a, b in chosen):
            chosen.append((i, j))
    return sorted(chosen)


def apex_of(points: np.ndarray, window: tuple[int, int]) -> int:
    """El vértice de la planta ``points`` en la mitad del recorrido del tramo de revuelta ``window``."""
    s = stations(points)
    i, j = window
    return int(i + np.argmin(np.abs(s[i:j + 1] - (s[i] + s[j]) / 2.0)))


def eroded(mask: np.ndarray, cells: int) -> np.ndarray:
    """``mask`` sin las celdas a menos de ``cells`` celdas (cuatro vecinas por vuelta) de una que no lo es; fuera de la rejilla, no."""
    found = np.asarray(mask, dtype=bool).copy()
    for _ in range(max(int(cells), 0)):
        step = found.copy()
        step[0, :] = step[-1, :] = False
        step[:, 0] = step[:, -1] = False
        step[1:, :] &= found[:-1, :]
        step[:-1, :] &= found[1:, :]
        step[:, 1:] &= found[:, :-1]
        step[:, :-1] &= found[:, 1:]
        found = step
    return found


@dataclass(frozen=True, slots=True)
class GuideBuilt:
    """La guía de la comparación: sus vértices (absolutas ``(k, 2)``), el número de su vértice de revuelta (desde 1; ``None`` sin revuelta), lo que se movió la planta de la referencia para
    dejarla dentro (la longitud de planta movida y el mayor movimiento, m) y la longitud de la guía (m)."""

    points: np.ndarray
    switchback: int | None
    moved_m: float
    moved_max_m: float

    @property
    def length_m(self) -> float:
        return float(stations(self.points)[-1])


class _Inside:
    """Si un punto o un segmento cae en las celdas de ``mask`` (de ``grid``), y el centro de la celda de ``within`` más próxima a un punto."""

    def __init__(self, mask: np.ndarray, within: np.ndarray, grid: Any) -> None:
        self.mask, self.grid = np.asarray(mask, dtype=bool), grid
        rows, cols = np.nonzero(within)
        if not rows.size:
            raise BankShapeError("la huella de la corta sin rampa no tiene celdas a la distancia de su borde de la guía")
        self.centres = np.column_stack([grid.west + (cols + 0.5) * grid.dx, grid.north - (rows + 0.5) * grid.dy])
        self.within = np.asarray(within, dtype=bool)

    def cell(self, p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        p = np.asarray(p, dtype=np.float64).reshape(-1, 2)
        return np.floor((self.grid.north - p[:, 1]) / self.grid.dy).astype(np.int64), np.floor((p[:, 0] - self.grid.west) / self.grid.dx).astype(np.int64)

    def _on(self, mask: np.ndarray, p: np.ndarray) -> np.ndarray:
        rows, cols = self.cell(p)
        good = (rows >= 0) & (cols >= 0) & (rows < mask.shape[0]) & (cols < mask.shape[1])
        out = np.zeros(len(rows), dtype=bool)
        out[good] = mask[rows[good], cols[good]]
        return out

    def point(self, p: np.ndarray) -> bool:
        return bool(self._on(self.within, p)[0])

    def segment(self, a: np.ndarray, b: np.ndarray) -> bool:
        count = max(2, int(math.hypot(*(b - a)) / (self.grid.dx / 4.0)) + 2)
        t = np.linspace(0.0, 1.0, count)[:, None]
        return bool(self._on(self.mask, a + t * (b - a)).all())

    def nearest(self, p: np.ndarray) -> np.ndarray:
        return self.centres[int(np.argmin(np.hypot(*(self.centres - p).T)))]


def _bridge(inside: _Inside, a: np.ndarray, b: np.ndarray, depth: int = 0) -> list[np.ndarray]:
    """``[a, …, b]``: el segmento, partido por el centro de la celda de dentro más próxima a su mitad mientras salga de la huella."""
    if inside.segment(a, b) or depth > 40:
        return [a, b]
    middle = inside.nearest((a + b) / 2.0)
    if math.hypot(*(middle - a)) < 1e-9 or math.hypot(*(middle - b)) < 1e-9:
        return [a, b]
    return _bridge(inside, a, middle, depth + 1)[:-1] + _bridge(inside, middle, b, depth + 1)


def _simplified(inside: _Inside, points: np.ndarray, tolerance_m: float) -> np.ndarray:
    """``points`` simplificada a ``tolerance_m`` hacia delante (cada vértice, el más lejano cuya cuerda pasa a menos de ``tolerance_m`` de los de en medio y no sale de la huella)."""
    out = [points[0]]
    i = 0
    while i < len(points) - 1:
        j = i + 1
        for k in range(i + 2, len(points)):
            a, b = points[i], points[k]
            ab = b - a
            length = math.hypot(*ab)
            between = points[i + 1:k]
            gap = np.abs(ab[0] * (between[:, 1] - a[1]) - ab[1] * (between[:, 0] - a[0])) / length if length > 0.0 else np.hypot(*(between - a).T)
            if float(gap.max()) > tolerance_m or not inside.segment(a, b):
                break
            j = k
        out.append(points[j])
        i = j
    return np.asarray(out, dtype=np.float64)


def guide_of(points: np.ndarray, footprint: np.ndarray, grid: Any, *, inset_m: float, simplify_m: float, min_turn_deg: float = HAIRPIN_DEG) -> GuideBuilt:
    """La guía de la comparación (véase el módulo) de la planta ``points`` de la referencia (``(k, ≥ 2)``) en la huella ``footprint`` de la corta sin rampa (máscara de ``grid``): la revuelta (la
    primera de :func:`hairpins`), en su vértice de en medio; los puntos fuera de la huella o a menos de ``inset_m`` de su borde, al centro de la celda más próxima a esa distancia; y la planta
    simplificada a ``simplify_m`` sin salir de la huella, con la revuelta como vértice. :class:`BankShapeError` si la huella no deja sitio."""
    xy = np.asarray(points, dtype=np.float64)[:, :2]
    inside = _Inside(footprint, eroded(footprint, int(math.ceil(inset_m / grid.dx))), grid)
    turns = hairpins(xy, min_turn_deg)
    apex = apex_of(xy, turns[0]) if turns else None
    moved = np.zeros(len(xy))
    placed = []
    for k, p in enumerate(xy):
        q = p if inside.point(p) else inside.nearest(p)
        moved[k] = math.hypot(*(q - p))
        placed.append(q)
    s = stations(xy)
    moved_m = float(np.sum(np.diff(s) * ((moved[:-1] > 0.0) | (moved[1:] > 0.0))))
    dense = [placed[0]]
    apex_at = None
    for k in range(1, len(placed)):
        if math.hypot(*(placed[k] - dense[-1])) > 1e-9:
            dense.extend(_bridge(inside, dense[-1], placed[k])[1:])
        if k == apex:
            apex_at = len(dense) - 1
    route = np.asarray(dense, dtype=np.float64)
    if apex_at is None:
        return GuideBuilt(_simplified(inside, route, simplify_m), None, moved_m, float(moved.max()))
    first = _simplified(inside, route[:apex_at + 1], simplify_m)
    second = _simplified(inside, route[apex_at:], simplify_m)
    return GuideBuilt(np.vstack([first, second[1:]]), len(first), moved_m, float(moved.max()))


def turn_at(points: np.ndarray, vertex: int) -> float:
    """Lo que gira la poligonal ``points`` en su vértice ``vertex`` (desde 1), en grados."""
    a, b, c = (np.asarray(points[vertex - 2 + k], dtype=np.float64) for k in range(3))
    u, v = b - a, c - b
    return abs(math.degrees(math.atan2(float(u[0] * v[1] - u[1] * v[0]), float(u @ v))))


def hairpin_gradient_pct(points: np.ndarray, window: tuple[int, int]) -> float:
    """La pendiente media (%) del eje 3D ``points`` en su tramo de revuelta ``window``."""
    s = stations(points)
    i, j = window
    return 100.0 * float(points[j, 2] - points[i, 2]) / float(s[j] - s[i])


# --- Los datos del banco --------------------------------------------------------------------------------------------------


def _kept(paths: Sequence[Path], folder: Path, layout: Layout) -> list[Path]:
    """Los ficheros de ``paths`` que no están en una carpeta excluida por la forma (las copias superadas)."""
    return [path for path in paths if not any(layout.excluded.search(part) for part in path.relative_to(folder).parts[:-1])]


def _versioned(paths: Sequence[Path], pattern: re.Pattern[str], version: int, what: str, *, advance: int | None = None) -> Path:
    found = [path for path in paths if (match := pattern.match(path.name)) and int(match.group("version")) == version
             and (advance is None or int(match.group("avance")) == advance)]
    if not found:
        raise NotInBank(f"{what}: ninguno")
    return bank.one(found, what)


@dataclass(frozen=True, slots=True)
class Reference:
    """El eje de la referencia (``(k, 3)``, absolutas, float64) y sus cifras (las de la capa, por su sentido)."""

    axis: np.ndarray
    figures: Mapping[str, float]


def read_reference(gpkg: Path, layout: Layout, temp: Path) -> Reference:
    """El eje de la referencia: la entidad de la capa de ejes con el avance y el tipo de la forma, leída de una **copia** del GeoPackage (el banco es de solo lectura). :class:`BankShapeError` si no
    hay una sola o no es una línea 3D."""
    copy = vector.copy_source(gpkg, temp)
    features = vector.read_layer(copy, layout.axes_layer)
    rows = [k for k in range(len(features)) if features.attributes.get(layout.advance_key, ())[k] == layout.advance
            and features.attributes.get(layout.kind_key, ())[k] == layout.kind]
    if len(rows) != 1:
        raise BankShapeError(f"la capa de ejes: se esperaba un eje del avance y el tipo de la forma y hay {len(rows)}")
    row = rows[0]
    geometry = features.geometries[row]
    coords = np.asarray(geometry.coords, dtype=np.float64)
    if coords.ndim != 2 or coords.shape[1] < 3 or len(coords) < 2:
        raise BankShapeError("el eje de la referencia no es una línea con cotas")
    values = {}
    for meaning, key in layout.figure_keys.items():
        value = features.attributes.get(key, (None,) * len(features))[row]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise BankShapeError(f"el eje de la referencia no trae la cifra de «{meaning}»")
        values[meaning] = float(value)
    return Reference(coords[:, :3], values)


@dataclass(frozen=True, slots=True)
class Surfaces:
    """Las superficies de la comparación en la rejilla cuadrada ``grid`` (m, float64): el terreno de partida, la del pit final, la del avance sin rampa (sobre el terreno fuera de ella) y la del
    avance con la rampa de la referencia; con el CRS y la referencia vertical."""

    grid: Any
    ground: np.ndarray
    pit: np.ndarray
    plain: np.ndarray
    planned: np.ndarray
    crs: Any
    vertical: Any


def _window(grid: Any, low: np.ndarray, high: np.ndarray) -> tuple[slice, slice]:
    rows = slice(max(int(math.floor((grid.north - high[1]) / grid.dy)), 0), min(int(math.ceil((grid.north - low[1]) / grid.dy)), grid.nrows))
    cols = slice(max(int(math.floor((low[0] - grid.west) / grid.dx)), 0), min(int(math.ceil((high[0] - grid.west) / grid.dx)), grid.ncols))
    return rows, cols


GRID_TOL_M = 1e-3
"""Dos rejillas del banco son la misma si su forma lo es y su origen y su paso (por la extensión) difieren menos que esto (m): el banco escribe el mismo origen con distintos decimales."""


def _same_grid(a: Any, b: Any) -> bool:
    return (a.shape == b.shape and abs(a.west - b.west) < GRID_TOL_M and abs(a.north - b.north) < GRID_TOL_M
            and abs(a.dx - b.dx) * a.ncols < GRID_TOL_M and abs(a.dy - b.dy) * a.nrows < GRID_TOL_M)


def read_surfaces(paths: Mapping[str, Path], axis: np.ndarray) -> Surfaces:
    """Las cuatro superficies (``ground``, ``pit``, ``plain``, ``planned``) en la ventana de la huella del avance sin rampa y del eje con :data:`PAD_M`, llevadas a la rejilla cuadrada de
    :data:`CELL_M` con el remuestreo de Geoblender. :class:`BankShapeError` si no declaran el mismo CRS o no son de la misma rejilla."""
    read = {key: geotiff.read_geotiff(path) for key, path in paths.items()}
    crs, vertical = bank.declared(read["ground"], "el terreno de partida")
    native = read["ground"].grid
    for key, source in read.items():
        found, _ = bank.declared(source, f"la superficie «{key}»")
        if found != crs or not _same_grid(source.grid, native):
            raise BankShapeError("las superficies del banco no son de la misma rejilla y el mismo CRS")
    ground = np.asarray(read["ground"].values, dtype=np.float64)
    plain = np.asarray(read["plain"].values, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        dug = np.isfinite(plain) & (plain < ground - FACE_TOL_M)
    rows, cols = np.nonzero(dug)
    if not rows.size:
        raise BankShapeError("la excavación del avance sin rampa no baja del terreno")
    xs = native.west + (cols + 0.5) * native.dx
    ys = native.north - (rows + 0.5) * native.dy
    low = np.minimum([xs.min(), ys.min()], axis[:, :2].min(axis=0)) - PAD_M
    high = np.maximum([xs.max(), ys.max()], axis[:, :2].max(axis=0)) + PAD_M
    window = _window(native, low, high)
    west = native.west + window[1].start * native.dx
    north = native.north - window[0].start * native.dy
    width = (window[1].stop - window[1].start) * native.dx
    height = (window[0].stop - window[0].start) * native.dy
    target = grid_mod.Grid(west, north, CELL_M, CELL_M, int(width // CELL_M), int(height // CELL_M))
    sub = grid_mod.Grid(west, north, native.dx, native.dy, window[1].stop - window[1].start, window[0].stop - window[0].start)
    base = ground[window]
    arrays = {"ground": base, "pit": np.asarray(read["pit"].values, dtype=np.float64)[window],
              "plain": np.where(np.isfinite(plain[window]), plain[window], base), "planned": np.asarray(read["planned"].values, dtype=np.float64)[window]}
    found = {}
    for key, values in arrays.items():
        raster, _report = gis.resample_to_grid(gis.Raster(sub, np.ascontiguousarray(values), crs, vertical), target, method=gis.choose_method(sub, target))
        found[key] = np.asarray(raster.values, dtype=np.float64)
    return Surfaces(target, found["ground"], found["pit"], found["plain"], found["planned"], crs, vertical)


# --- La rampa por guía de Geoblender --------------------------------------------------------------------------------------


def road_of(params: Params) -> Any:
    """El perfil de pista de la comparación: la calzada es el ancho del fichero privado, sin arcén ni caballón; pd y pm, la pendiente de diseño; el paso de estaciones y los radios, sus HIPÓTESIS."""
    return road_profiles.RoadProfile(ROAD_CODE, ROAD_NAME, params.width_m / LANES, LANES, 0.0, 0.0, params.gradient_pct, params.station_m, params.gradient_pct,
                                     params.curve_radius_m, params.min_radius_m, CUT_ANGLE_DEG, FILL_ANGLE_DEG, REACH_M, ROAD_CLASS)


def ramp_of(params: Params, guide: GuideBuilt, switchback_pct: float) -> Any:
    """La definición de la rampa por guía de la comparación (los valores de ``des.pitramp.*``), comprobada como la del producto."""
    values: dict[str, Any] = {
        "type": "guide", "gradient_pct": params.gradient_pct, "road_profile": ROAD_CODE, "guide": {"layer": LAYER, "feature": FEATURE},
        "levels": {"start": params.start_m, "top": params.top_m}, "deviation_m": params.deviation_m, "margin_m": params.margin_m, "mode": params.mode,
        "hump_m": params.hump_m, "landings": {"intermediate": [], "final": {"length": params.final_length_m, "width": params.final_width_m}}}
    if guide.switchback is not None:
        values["switchbacks"] = {"vertices": [guide.switchback], "inner_radius": params.inner_radius_m, "widening": params.widening_m, "gradient_pct": round(max(switchback_pct, 0.0), 3)}
    return pit_ramp_def.check_ramp(RAMP_NAME, RAMP_CODE, values, max_gradient_pct=params.gradient_pct, road_profile_name=ROAD_NAME)


def layer_of(guide: GuideBuilt) -> Any:
    """La capa de líneas con la guía de la comparación."""
    return vector.FeatureLayer("line", (1,), (((np.asarray(guide.points, dtype=np.float64),),),), (vector.FieldColumn("nombre", "nombre", "TEXT"),), {"nombre": (FEATURE,)})


def drive[T](steps: Iterator[Any]) -> T:
    """Los pasos ``steps`` seguidos: lo que devuelven."""
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def figures_of(values: Mapping[str, Any], findings: Sequence[Any]) -> Figures:
    """Las cifras de una rampa por guía de Geoblender (``values``, por la clave de ``PIT_GUIDE_FIGURES``) con sus hallazgos."""
    fill_kind = pit_model.FindingKind.RAMP_FILL
    return Figures(float(values["des.pit_guide_axis_m"]), float(values["des.pit_guide_gradient_mean_pct"]), float(values["des.pit_guide_gradient_max_pct"]),
                   float(values["des.pit_guide_cut_m3"]), float(values["des.pit_guide_fill_m3"]), any(item.kind is fill_kind for item in findings),
                   int(values["des.pit_guide_switchbacks"]), float(values["des.pit_guide_left_m3"]), float(values["des.pit_guide_deviation_m"]),
                   None if values["des.pit_guide_radius_min_m"] is None else float(values["des.pit_guide_radius_min_m"]))


_PLACE = re.compile(r"x = -?[\d.,]+ m, y = -?[\d.,]+ m")


def rejection(error: Exception) -> str:
    """El texto de un rechazo de Geoblender sin las coordenadas del lugar (la salida no escribe coordenadas del banco)."""
    return _PLACE.sub("x = …, y = …", str(error))


def front_figures(surfaces: Surfaces, params: Params, face_deg: float, guide: GuideBuilt, switchback_pct: float) -> Figures:
    """La rampa por guía en el frente del avance (la T20): el frente sin rampa, el terreno de partida, el pit como final y su huella como dominio, con el talud ``face_deg``."""
    road = road_of(params)
    item = pit_guide_front.FrontRamp(ramp_of(params, guide, switchback_pct), layer_of(guide), LAYER, road)
    with np.errstate(invalid="ignore"):
        domain = surfaces.pit < surfaces.ground - FACE_TOL_M
    done = drive(pit_guide_front.front_steps(surfaces.plain, surfaces.grid, [item], ground=surfaces.ground, before=surfaces.ground, final=surfaces.pit, domain=domain,
                                             height_m=params.height_m, face_deg=face_deg, berm_m=params.berm_m, anchor_m=params.floor_m, plain=surfaces.plain))
    (ramp,) = done.ramps
    return figures_of(ramp.values, ramp.findings)


def front_footprint(surfaces: Surfaces) -> np.ndarray:
    """La huella del frente sin rampa en el dominio del pit (la de ``pit_guide_front``)."""
    with np.errstate(invalid="ignore"):
        return (surfaces.pit < surfaces.ground - FACE_TOL_M) & np.isfinite(surfaces.plain) & (surfaces.plain < surfaces.ground - FACE_TOL_M)


def floor_ring(surfaces: Surfaces, footprint: np.ndarray, floor_m: float) -> tuple[np.ndarray, float]:
    """El borde del fondo del avance sin rampa (la mayor meseta a ``floor_m`` de su huella) y su área (m²)."""
    flat = footprint & (np.abs(surfaces.plain - floor_m) <= FLAT_TOL_M)
    parts = _components(flat)
    if not parts:
        raise BankShapeError("el avance sin rampa no tiene fondo a la cota de fondo")
    largest = max(parts, key=len)
    mask = np.zeros(flat.shape, dtype=bool)
    mask.ravel()[largest] = True
    return perimeter_of(mask, surfaces.grid, surfaces.crs, surfaces.vertical), float(len(largest)) * surfaces.grid.cell_area


def pit_job(surfaces: Surfaces, params: Params, face_deg: float, ring: np.ndarray, guides: tuple[Any, ...] = ()) -> Any:
    """La corta ascendente de la 018 desde el fondo ``ring`` con el perfil de un solo talud ``face_deg`` y las rampas por guía ``guides``."""
    profile = design_model.BenchProfile("banco_b", "BANCO DEL BANCO", params.height_m, face_deg, params.berm_m, params.floor_m)
    request = pit_model.PitRequest(name="Corta del banco", fields=road_model.LayerFields("gis_fea_fondos", "nombre"), mode="up", start="terreno", level_field="cota_m",
                                   ramps=tuple(item.code for item in guides))
    shape = surfaces.grid.shape
    return pit_model.PitJob(request=request, code="PIT-001", grid=surfaces.grid, start=surfaces.ground, cut_allowed=np.ones(shape, bool), fill_allowed=np.zeros(shape, bool),
                            untouchable=np.zeros(shape, bool), sources=(pit_model.PitSource("fondo", ring, params.floor_m),),
                            params=pit_model.PitParams(arc_tol_m=0.2, simplify_m=1.0), profile=profile, road_profiles=(road_of(params),), guides=guides)


@dataclass(frozen=True, slots=True)
class Ascended:
    """La corta ascendente sin rampas: su trabajo, sus polilíneas, su superficie y su huella."""

    job: Any
    polylines: Any
    surface: Any
    footprint: np.ndarray


def ascended(surfaces: Surfaces, params: Params, face_deg: float, ring: np.ndarray) -> Ascended:
    job = pit_job(surfaces, params, face_deg, ring)
    benches = pit_bench.ascend(job)
    surface = pit_surface.rasterize(job, benches, crs=surfaces.crs, vertical=surfaces.vertical)
    with np.errstate(invalid="ignore"):
        footprint = np.asarray(surface.surface, dtype=np.float64) < surfaces.ground - FACE_TOL_M
    return Ascended(job, benches.polylines, surface, footprint)


def pit_figures(surfaces: Surfaces, params: Params, face_deg: float, ring: np.ndarray, pit: Ascended, guide: GuideBuilt, switchback_pct: float) -> Figures:
    """La rampa por guía en la corta ascendente ``pit`` (la de la fase B, ``guide_steps``), con el talud ``face_deg``."""
    item = pit_model.GuideRamp(ramp_of(params, guide, switchback_pct), layer_of(guide), LAYER)
    job = pit_job(surfaces, params, face_deg, ring, (item,))
    done = drive(pit_guide_store.guide_steps(job, pit.polylines, pit.surface))
    (ramp,) = done.ramps
    return figures_of(ramp.figures.values, ramp.findings)


# --- La comparación -------------------------------------------------------------------------------------------------------


class PitGuideBankTest(unittest.TestCase):
    """CE-032-06: la rampa por guía con la guía de la referencia del banco B (véase el módulo)."""

    expected: Expected
    params: Params
    layout: Layout
    reference: Reference
    surfaces: Surfaces
    turns: list[tuple[int, int]]
    switchback_pct: float

    @classmethod
    def setUpClass(cls) -> None:
        folder = bank.bank_folder(ENV, BANK_NAME)
        cls.expected, cls.params, cls.layout = private_figures()
        layout = cls.layout
        everything = _kept(bank.files(folder), folder, layout)
        try:
            gpkg = _versioned([path for path in everything if path.suffix.lower() == ".gpkg"], layout.roads, layout.version, "el GeoPackage de las pistas de la versión")
            tiffs = [path for path in everything if path.suffix.lower() in bank.TIFF_SUFFIXES]
            ground = bank.one([path for path in tiffs if layout.ground.match(path.name)], "el terreno de partida")
            pits = [path for path in tiffs if (match := layout.pit.search(path.name)) and float(match.group("fondo")) == cls.params.floor_m]
            if not pits:
                raise NotInBank("la superficie del pit a la cota de fondo: ninguna")
            pit = bank.one(pits, "la superficie del pit a la cota de fondo")
            number = layout.advance_number
            planned = _versioned(tiffs, layout.advance_surface, layout.version, "la excavación del avance con la rampa", advance=number)
            plain = _versioned(tiffs, layout.plain_surface, layout.plain_version, "la excavación del avance sin la rampa", advance=number)
        except NotInBank as error:
            raise unittest.SkipTest(f"OMITIDO: {BANK_NAME}: el banco no trae lo de {NAME}: {error}") from None
        with tempfile.TemporaryDirectory(prefix="gbg-") as temp:
            cls.reference = read_reference(gpkg, layout, Path(temp))
        cls.surfaces = read_surfaces({"ground": ground, "pit": pit, "plain": plain, "planned": planned}, cls.reference.axis)
        cls.turns = hairpins(cls.reference.axis)
        cls.switchback_pct = hairpin_gradient_pct(cls.reference.axis, cls.turns[0]) if cls.turns else 0.0

    def report_figures(self, what: str, found: Figures) -> list[str]:
        for _name, inside, text in checks(found, self.expected):
            bank.report(f"{NAME}: {what}: {text}: {'dentro' if inside else 'FUERA'}")
        radius = "sin curvas" if found.radius_m is None else f"{bank.number(found.radius_m, 2)} m"
        bank.report(f"{NAME}: {what}: además, deja {bank.number(found.left_m3 or 0.0, 0)} m³, se aparta de la guía {bank.number(found.deviation_m or 0.0, 2)} m como mucho y su radio "
                    f"mínimo es {radius} (la referencia: radio de eje {bank.number(self.params.axis_radius_m, 1)} m)")
        return outside(found, self.expected)

    def guide_line(self, what: str, guide: GuideBuilt) -> None:
        turn = "sin revuelta" if guide.switchback is None else f"revuelta en el vértice {guide.switchback} (gira {bank.number(turn_at(guide.points, guide.switchback), 1)}°)"
        bank.report(f"{NAME}: {what}: la guía tiene {len(guide.points)} vértices y {bank.number(guide.length_m, 2)} m, {turn}; para dejarla dentro de la corta sin rampa, a "
                    f"{bank.number(self.params.inset_m, 1)} m de su borde, se movieron {bank.number(guide.moved_m, 1)} m de la planta de la referencia, hasta {bank.number(guide.moved_max_m, 2)} m")

    def test_a_the_reference_figures_are_those_of_the_spec(self) -> None:
        """CE-032-06: el eje de la referencia trae las cifras del fichero privado, su longitud en planta, sus cotas de arranque y tope y sus revueltas."""
        axis, values, expected = self.reference.axis, self.reference.figures, self.expected
        length = float(stations(axis)[-1])
        bank.report(f"{NAME}: el eje de la referencia: {len(axis)} vértices, {bank.number(length, 2)} m en planta, de {bank.number(axis[0, 2], 2)} a {bank.number(axis[-1, 2], 2)} m; "
                    f"{len(self.turns)} tramos de revuelta (giro ≥ {bank.number(HAIRPIN_DEG, 0)}°), con la pendiente media de {bank.number(self.switchback_pct, 2)} % en el primero")
        bank.report(f"{NAME}: la capa da {bank.number(values['longitud'], 1)} m, {bank.number(values['pendiente_media'], 2)} % de media, {bank.number(values['pendiente_max'], 2)} % de máxima, "
                    f"{bank.number(values['desmonte'], 0)} m³ de desmonte, {bank.number(values['terraplen'], 0)} m³ de terraplén y {int(values['revueltas'])} revueltas")
        self.assertAlmostEqual(values["longitud"], expected.length_m, delta=0.05)
        self.assertAlmostEqual(values["pendiente_media"], expected.mean_min_pct, delta=0.005)
        self.assertAlmostEqual(values["pendiente_max"], expected.max_pct, delta=0.005)
        self.assertAlmostEqual(values["desmonte"], expected.cut_m3, delta=0.5)
        self.assertAlmostEqual(values["terraplen"], expected.fill_m3, delta=0.5)
        self.assertEqual(int(values["revueltas"]), expected.switchbacks)
        self.assertAlmostEqual(length, expected.length_m, delta=0.05)
        self.assertAlmostEqual(float(axis[0, 2]), self.params.start_m, delta=LEVEL_TOL_M)
        self.assertAlmostEqual(float(axis[-1, 2]), self.params.top_m, delta=LEVEL_TOL_M)
        self.assertEqual(len(self.turns), expected.switchbacks)

    def test_b_the_reference_cut_is_the_advance_without_the_ramp_minus_the_advance_with_it(self) -> None:
        """CE-032-06: lo que la excavación del avance con la rampa baja de la del avance sin ella es el desmonte de más de la referencia (a su tolerancia, D-11); lo que sube se dice."""
        s = self.surfaces
        area = s.grid.cell_area
        with np.errstate(invalid="ignore"):
            drop = np.where(np.isfinite(s.plain - s.planned), s.plain - s.planned, 0.0)
        cut = float(np.sum(np.maximum(drop, 0.0))) * area
        left = float(np.sum(np.maximum(-drop, 0.0))) * area
        gap = relative(cut, self.expected.cut_m3)
        bank.report(f"{NAME}: el avance sin la rampa menos el avance con ella: baja {bank.number(cut, 0)} m³ (desmonte de más; la referencia, {bank.number(self.expected.cut_m3, 0)} m³, "
                    f"{bank.percent(gap, 2)}) y sube {bank.number(left, 0)} m³ (la roca que la referencia deja bajo su rampa); rejilla de {bank.number(CELL_M, 2)} m")
        self.assertLessEqual(abs(gap) * 100.0, self.expected.cut_tol_pct)

    def test_c_geoblender_on_the_front_of_the_advance(self) -> None:
        """CE-032-06 en el frente del avance (la T20): con la guía de la referencia y cada talud único, cada cifra dentro de su tolerancia (D-11); un rechazo de Geoblender falla y se dice."""
        s, params = self.surfaces, self.params
        footprint = front_footprint(s)
        guide = guide_of(self.reference.axis, footprint, s.grid, inset_m=params.inset_m, simplify_m=params.simplify_m)
        self.guide_line("frente del avance", guide)
        for face in faces_of(params):
            what = f"frente del avance con {bank.number(face, 0)}°"
            with self.subTest(talud=face):
                refused = None
                try:
                    found = front_figures(s, params, face, guide, self.switchback_pct)
                except messages.DesignError as error:  # sin la traza: el texto lleva el lugar
                    refused = error.code
                    bank.report(f"{NAME}: {what}: Geoblender rechaza la rampa: {rejection(error)}")
                if refused is not None:
                    self.fail(f"{what}: Geoblender rechaza la rampa ({refused})")
                self.assertEqual(self.report_figures(what, found), [], f"{what}: cifras fuera de su tolerancia (D-11)")

    def test_d_geoblender_on_the_ascending_pit(self) -> None:
        """CE-032-06 en la corta ascendente de la 018 desde el fondo del avance sin rampa (la fase B): con la guía de la referencia y cada talud único, cada cifra dentro de su tolerancia (D-11);
        un rechazo de Geoblender falla y se dice. Dice antes cuánto de la guía va por el fondo del pit final (por qué no se parte de él)."""
        s, params = self.surfaces, self.params
        axis = self.reference.axis
        rows = np.floor((s.grid.north - axis[:, 1]) / s.grid.dy).astype(np.int64)
        cols = np.floor((axis[:, 0] - s.grid.west) / s.grid.dx).astype(np.int64)
        on_floor = np.abs(s.pit[rows, cols] - params.floor_m) <= FLAT_TOL_M
        steps = np.diff(stations(axis))
        floor_m = float(np.sum(steps * (on_floor[:-1] & on_floor[1:])))
        ring, area = floor_ring(s, front_footprint(s), params.floor_m)
        bank.report(f"{NAME}: la guía de la referencia va {bank.number(floor_m, 1)} m de {bank.number(float(steps.sum()), 1)} m por el fondo del pit final: la corta ascendente parte del fondo del "
                    f"avance sin rampa ({bank.number(area, 0)} m² a {bank.number(params.floor_m, 1)} m)")
        for face in faces_of(params):
            what = f"corta ascendente con {bank.number(face, 0)}°"
            with self.subTest(talud=face):
                pit = ascended(s, params, face, ring)
                guide = guide_of(axis, pit.footprint, s.grid, inset_m=params.inset_m, simplify_m=params.simplify_m)
                self.guide_line(what, guide)
                refused = None
                try:
                    found = pit_figures(s, params, face, ring, pit, guide, self.switchback_pct)
                except messages.DesignError as error:  # sin la traza: el texto lleva el lugar
                    refused = error.code
                    bank.report(f"{NAME}: {what}: Geoblender rechaza la rampa: {rejection(error)}")
                if refused is not None:
                    self.fail(f"{what}: Geoblender rechaza la rampa ({refused})")
                self.assertEqual(self.report_figures(what, found), [], f"{what}: cifras fuera de su tolerancia (D-11)")

    def test_e_the_slope_by_material_is_not_compared(self) -> None:
        """CE-032-06: el talud de la referencia es por material (spec 025, sin hacer): con dos taludes, las cifras de las pruebas de Geoblender (un talud único cada vez) lo acotan y **no
        cuentan como verde**, y esta se omite con ese motivo; con uno solo, no falta nada."""
        faces = faces_of(self.params)
        if len(faces) > 1:
            shown = " y ".join(f"{bank.number(face, 0)}°" for face in faces)
            raise unittest.SkipTest(f"OMITIDO: {BANK_NAME}: {NAME} sin el talud por material de la referencia ({shown} según el material, spec 025): las rampas de Geoblender se calculan "
                                    "con un talud único y lo acotan; lo que depende de él (todas sus cifras) no cuenta como verde")
        bank.report(f"{NAME}: la referencia lleva un solo talud ({bank.number(faces[0], 0)}°): las pruebas de Geoblender lo usan y no falta nada")


if __name__ == "__main__":
    unittest.main()
