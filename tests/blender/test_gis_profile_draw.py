# SPDX-License-Identifier: GPL-3.0-or-later
"""El alzado 2D de un perfil (spec 028, T08; HU-028-1; RF-028-09, RF-028-04; CE-028-02, segunda parte; plan 028 §5.1, §5.5 y S-2;
UI-07, UI-12, UI-30, UI-31).

El alzado se dibuja **en píxeles** en la región de una Vista 3D concreta (la segunda área de «Diseño y perfil»), sin objetos en la
escena: ``bl.draw.profile.build`` es la geometría pura (de abscisa y cota en float64 a píxeles, dado el tamaño de la región, sus
márgenes, el encuadre y la exageración) y se prueba sin GPU; ``paint_region`` la pinta con ``bl.draw.dh_overlay.paint`` (aquí,
sustituido) solo en el área elegida. Los perfiles son **de prueba**, inventados: un plano z = 400 + 0,12·Δx − 0,05·Δy a 4,4 Mm de
norte, con trazas a −81° y a 0°.

- RF-028-09, CE-028-02 (a): nada se proyecta sobre Este o Norte: la misma abscisa y las mismas cotas dan los mismos píxeles con la
  traza a −81° que a 0°, y **la abscisa medida en el alzado es la longitud real** (180 m, no 180·cos 81°).
- RF-028-09 (b): H = V por defecto (un metro de abscisa y uno de cota, los mismos píxeles) y la exageración elegida multiplica la
  escala vertical; las dos, **rotuladas** en el alzado.
- RF-028-04 (c): un hueco parte la línea: ningún segmento lo cruza y la parte de cada lado se dibuja.
- UI-07 (d): las abscisas y las cotas de los ejes, en m con dos decimales y coma, en su sitio.
- UI-31, UI-30 (e): cada superficie con su trazo (continuo, discontinuo, punteado) y su color, su rótulo al final de su línea y su
  fila en la leyenda; los colores llegan a 3:1 con el fondo del alzado.
- RF-028-09, UI-12, UI-28 (g; T34, hallazgo 2 del H1): con 15 superficies de cotas dispares y con una traza de 19 m, la abscisa va
  de 0 a la longitud y llena el ancho; la exageración «ajustada» (desde la T42, solo si se elige) encaja el perfil en el alto, solo
  en la vista, y se rotula; la leyenda (plegada) y los rótulos de las líneas caben y no se pisan.
- RF-028-09, D-9 (h; T40): la exageración se elige a la vista entre H = V, ×2, ×5 y ×10 (y «ajustada», T42); la elegida se aplica y
  se rotula aunque el perfil no quepa en alto (T42); el perfil, sus filas del CSV y sus bytes no cambian.
- UI-07 (i; T41, hallazgo 1 del H3): la traza en planta sale entera en una vista en planta alejada, sea cual sea la cota de sus
  vértices: se proyecta a píxeles en float64 y se pinta sin profundidad ni matrices de la vista.
- RF-028-09, D-9, UI-02 (j; T42, hallazgo 2 del H3): el alzado se dibuja siempre con la exageración elegida y la rotula; si el perfil
  no cabe en alto, se encuadra en el centro de sus cotas, se recorta al rectángulo de las curvas, lo dice y se desplaza en vertical
  (``scroll``); «ajustada» lo encaja entero y lo rotula así. «Para que se lea» ya no sale; el perfil y su CSV no cambian.
- UI-28, UI-12, RF-028-11 (l; T43, hallazgo 3 del H3): a 1,0, 1,25 y 1,5556 el área del alzado tiene un alto mínimo (la planta conserva
  la mitad), el rectángulo de las curvas llega a su mínimo, el eje de cotas lleva al menos dos rótulos y ni la leyenda ni la lectura del
  cursor tapan las líneas.
- Principio 8, S-2 (f): ``show`` pone un manejador ``POST_PIXEL`` (uno solo aunque se repita), ``hide`` lo quita y desactivar
  Geoblender lo quita también; solo se pinta en el área elegida.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import math
import re
import unittest
from types import ModuleType, SimpleNamespace
from unittest import mock

import bpy
import numpy as np

from tests.support import blender_ext
from tests.support.blender_ext import module_name

X0, Y0 = 700_123.0, 4_400_456.0  # el arranque de las trazas (inventado)
SIZE = (900, 500)  # la región, en píxeles
LENGTH_M = 180.0
NAMES = ("Terreno", "Diseño", "Avance")


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def _measure(text: str) -> float:
    """Un ancho de texto fijo por carácter (sin ``blf``)."""
    return 7.0 * len(text)


class ProfileDrawTest(unittest.TestCase):
    """Con la extensión habilitada una vez (sin importarla otra vez)."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.load_file()
        blender_ext.enable()
        cls.draw = _module("bl.draw.profile")
        cls.overlay = _module("bl.draw.dh_overlay")
        cls.profiles = _module("gis.profiles")
        cls.i18n = _module("core.i18n")
        cls.contrast = _module("core.appearance.contrast")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.draw.hide()
        blender_ext.load_file()
        blender_ext.release()

    def setUp(self) -> None:
        previous = self.i18n.language()
        self.i18n.set_language("es")
        self.addCleanup(self.i18n.set_language, previous)
        self.addCleanup(self.draw.hide)

    # --- Perfiles de prueba ---------------------------------------------------------------------------------------------------

    def _profile(self, azimuth_deg: float, rows: int = 1, *, gap: tuple[float, float] | None = None) -> object:
        """El perfil de ``rows`` superficies (el plano y otras paralelas, 6 m más abajo cada una) a lo largo de una traza recta de
        :data:`LENGTH_M` m que forma ``azimuth_deg`` con el este, cada 5 m; ``gap``: abscisas sin dato en la segunda superficie
        (o en la primera, si es la única)."""
        angle = math.radians(azimuth_deg)
        trace = np.array([[X0, Y0], [X0 + LENGTH_M * math.cos(angle), Y0 + LENGTH_M * math.sin(angle)]])
        stations = self.profiles.stations(trace, 5.0)
        plane = 400.0 + 0.12 * (stations.x - X0) - 0.05 * (stations.y - Y0)
        z = np.vstack([plane - 6.0 * row for row in range(rows)])
        if gap is not None:
            inside = (stations.s > gap[0]) & (stations.s < gap[1])
            z[min(1, rows - 1), inside] = np.nan
        holes = tuple(self._holes(stations.s, z[row]) for row in range(rows))
        return self.profiles.Profile(stations, NAMES[:rows], z, holes)

    @staticmethod
    def _holes(s: np.ndarray, z: np.ndarray) -> tuple[tuple[float, float], ...]:
        missing = np.isnan(z)
        edges = np.diff(np.concatenate([[0], missing.astype(np.int8), [0]]))
        starts, stops = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1) - 1
        return tuple((float(s[a]), float(s[b])) for a, b in zip(starts, stops, strict=True))

    def _build(self, profile: object, **options: object) -> object:
        return self.draw.build(profile, SIZE, measure=_measure, **options)

    def _texts(self, built: object) -> list[str]:
        return [item.text for item in built.items if isinstance(item, self.overlay.Text)]

    # --- (a) Nada sobre Este o Norte ------------------------------------------------------------------------------------------

    def test_abscissa_in_the_elevation_is_the_real_length(self) -> None:
        """RF-028-09, CE-028-02 (segunda parte): con la traza a −81°, la abscisa medida en el alzado entre la primera y la última
        estación es la longitud real (180 m, a 10⁻⁹ m), no su proyección sobre el este (28,16 m); y las mismas abscisas y cotas
        con las X e Y de la traza a 0° dan los mismos píxeles, bit a bit (nada se proyecta sobre Este o Norte)."""
        steep = self._profile(-81.0)
        built = self._build(steep)
        run = built.curves[0].runs[0]
        mapping = built.mapping
        s_first, _ = mapping.from_px(run[0, 0], run[0, 1])
        s_last, _ = mapping.from_px(run[-1, 0], run[-1, 1])
        self.assertAlmostEqual(float(s_first), 0.0, delta=1e-9)
        self.assertAlmostEqual(float(s_last), LENGTH_M, delta=1e-9)
        self.assertAlmostEqual(float(run[-1, 0] - run[0, 0]) / mapping.k, LENGTH_M, delta=1e-9)
        s, z = mapping.from_px(run[:, 0], run[:, 1])
        np.testing.assert_allclose(s, steep.stations.s, rtol=0.0, atol=1e-9)
        np.testing.assert_allclose(z, steep.z[0], rtol=0.0, atol=1e-9)
        east = self._profile(0.0)
        np.testing.assert_allclose(east.stations.s, steep.stations.s, rtol=0.0, atol=1e-9)
        moved = self.profiles.Stations(steep.stations.s, east.stations.x, east.stations.y, steep.stations.vertex)
        same = self.profiles.Profile(moved, steep.names, steep.z.copy(), steep.holes)
        np.testing.assert_array_equal(self._build(same).curves[0].runs[0], run)

    # --- (b) H = V y la exageración, rotuladas ----------------------------------------------------------------------------------

    def test_h_equals_v_by_default_and_the_exaggeration_scales_the_vertical(self) -> None:
        """RF-028-09: por defecto, un metro de abscisa y uno de cota miden lo mismo en píxeles y el alzado lo dice («H = V»); con
        la exageración 3, la escala vertical es el triple de la horizontal y el alzado dice «Exageración vertical ×3,0». Una
        exageración que no es positiva y finita es un error del programa."""
        profile = self._profile(-81.0)
        plain = self._build(profile)
        self.assertEqual(plain.mapping.exaggeration, 1.0)
        x0, y0 = plain.mapping.to_px(0.0, 400.0)
        x1, y1 = plain.mapping.to_px(10.0, 410.0)
        self.assertAlmostEqual(float(x1 - x0), float(y1 - y0), delta=1e-9)
        self.assertIn("H = V (sin exageración vertical)", self._texts(plain))
        tall = self._build(profile, exaggeration=3.0)
        x0, y0 = tall.mapping.to_px(0.0, 400.0)
        x1, y1 = tall.mapping.to_px(10.0, 410.0)
        self.assertAlmostEqual(float(y1 - y0), 3.0 * float(x1 - x0), delta=1e-9)
        self.assertIn("Exageración vertical ×3,0", self._texts(tall))
        self.assertNotIn("H = V (sin exageración vertical)", self._texts(tall))
        for wrong in (0.0, -2.0, math.nan, math.inf):
            with self.subTest(exaggeration=wrong), self.assertRaises(ValueError):
                self._build(profile, exaggeration=wrong)

    def test_everything_fits_inside_the_region_and_its_insets(self) -> None:
        """UI-12, S-2: el alzado entero (fondo, ejes, curvas, rótulos y leyenda) cabe en la región y lo que tapan las regiones que
        la solapan (la cabecera, las herramientas, la barra lateral) queda libre: el área es suya, sin tapar otra."""
        profile = self._profile(-81.0, rows=3, gap=(60.0, 90.0))
        insets = (40.0, 0.0, 200.0, 30.0)  # izquierda, abajo, derecha, arriba
        built = self._build(profile, insets=insets, exaggeration=2.0)
        left, bottom, right, top = insets[0], insets[1], SIZE[0] - insets[2], SIZE[1] - insets[3]
        for item in built.items:
            if isinstance(item, self.overlay.Text):
                with self.subTest(text=item.text):
                    self.assertGreaterEqual(item.x, left - 1e-6)
                    self.assertLessEqual(item.x + _measure(item.text), right + 1e-6)
                    self.assertGreaterEqual(item.y, bottom - 1e-6)
                    self.assertLessEqual(item.y + self.overlay.FONT_PX, top + 1e-6)
            elif isinstance(item, self.overlay.Lines) and len(item.points):
                self.assertGreaterEqual(float(item.points[:, 0].min()), 0.0)
                self.assertLessEqual(float(item.points[:, 0].max()), SIZE[0])
        background = built.items[0]
        self.assertIsInstance(background, self.overlay.Box)
        self.assertEqual((background.x0, background.y0, background.x1, background.y1), (0.0, 0.0, float(SIZE[0]), float(SIZE[1])))
        for curve in built.curves:
            for run in curve.runs:
                self.assertTrue(((run[:, 0] >= built.plot[0] - 1e-6) & (run[:, 0] <= built.plot[2] + 1e-6)).all())
                self.assertTrue(((run[:, 1] >= built.plot[1] - 1e-6) & (run[:, 1] <= built.plot[3] + 1e-6)).all())
        self.assertEqual(self.draw.overlap_insets((0, 0, 900, 500), [(0, 470, 900, 30), (0, 0, 40, 470), (700, 0, 200, 470)]),
                         insets)
        self.assertEqual(self.draw.overlap_insets((0, 0, 900, 500), [(0, 500, 900, 26)]), (0.0, 0.0, 0.0, 0.0))

    # --- (c) Huecos sin unir ----------------------------------------------------------------------------------------------------

    def test_holes_split_the_line(self) -> None:
        """RF-028-04: la superficie con un hueco entre 60 y 90 m de abscisa se dibuja en dos partes, una a cada lado; ningún
        segmento (tampoco los de los trazos discontinuos) cruza el hueco; la superficie sin hueco, en una."""
        profile = self._profile(-81.0, rows=2, gap=(60.0, 90.0))
        built = self._build(profile)
        whole, broken = built.curves
        self.assertEqual(len(whole.runs), 1)
        self.assertEqual(len(broken.runs), 2)
        s_before, _ = built.mapping.from_px(broken.runs[0][:, 0], broken.runs[0][:, 1])
        s_after, _ = built.mapping.from_px(broken.runs[1][:, 0], broken.runs[1][:, 1])
        self.assertAlmostEqual(float(s_before[-1]), 60.0, delta=1e-9)
        self.assertAlmostEqual(float(s_after[0]), 90.0, delta=1e-9)
        lines = [item for item in built.items if isinstance(item, self.overlay.Lines) and item.color == broken.color]
        self.assertTrue(lines)
        for item in lines:
            s, _ = built.mapping.from_px(item.points[:, 0], item.points[:, 1])
            for a, b in zip(s[0::2], s[1::2], strict=True):
                self.assertFalse(min(a, b) < 75.0 < max(a, b), f"un segmento cruza el hueco: {a} → {b}")

    def test_a_profile_without_any_data_says_so(self) -> None:
        """RF-028-04, UI-13: sin ninguna cota (la traza fuera de las superficies), el alzado dibuja las abscisas y dice «Sin dato»,
        sin cotas inventadas en su eje."""
        profile = self._profile(-81.0)
        empty = self.profiles.Profile(profile.stations, profile.names, np.full_like(profile.z, np.nan), (((0.0, LENGTH_M),),))
        built = self._build(empty)
        self.assertEqual(built.curves[0].runs, ())
        self.assertIn("Sin dato", self._texts(built))
        self.assertEqual(built.elevation_ticks, ())
        self.assertTrue(built.chainage_ticks)

    # --- (d) Rótulos de los ejes ------------------------------------------------------------------------------------------------

    def test_axis_labels_in_metres_with_two_decimals_and_comma(self) -> None:
        """UI-07: cada rótulo de las abscisas y de las cotas es «<número> m» con dos decimales y coma, va en su sitio (la abscisa,
        centrada bajo su marca; la cota, a la izquierda de la suya), no se pisa con el siguiente y cubre el alzado de punta a
        punta."""
        built = self._build(self._profile(-81.0, rows=2))
        pattern = re.compile(r"^-?\d{1,3}(?: \d{3})*,\d{2} m$")
        self.assertGreaterEqual(len(built.chainage_ticks), 3)
        self.assertGreaterEqual(len(built.elevation_ticks), 3)
        for value, text in (*built.chainage_ticks, *built.elevation_ticks):
            with self.subTest(text=text):
                self.assertRegex(text, pattern)
                self.assertAlmostEqual(float(text[:-2].replace(" ", "").replace(",", ".")), value, delta=0.005)
        by_text = {item.text: item for item in built.items if isinstance(item, self.overlay.Text)}
        for value, text in built.chainage_ticks:
            x, _ = built.mapping.to_px(value, 0.0)
            self.assertAlmostEqual(by_text[text].x + _measure(text) / 2.0, float(x), delta=1e-6)
        for value, text in built.elevation_ticks:
            _, y = built.mapping.to_px(0.0, value)
            self.assertLess(by_text[text].x + _measure(text), built.plot[0])
            self.assertAlmostEqual(by_text[text].y, float(y), delta=8.0)
        xs = sorted(by_text[text].x for _value, text in built.chainage_ticks)
        widths = max(_measure(text) for _value, text in built.chainage_ticks)
        self.assertTrue(all(b - a > widths for a, b in zip(xs, xs[1:], strict=False)))
        step = built.chainage_ticks[1][0] - built.chainage_ticks[0][0]
        self.assertLessEqual(built.chainage_ticks[0][0], step)
        self.assertGreaterEqual(built.chainage_ticks[-1][0], LENGTH_M - step)
        self.assertIn("Abscisa", self._texts(built))
        self.assertIn("Cota", self._texts(built))

    # --- (e) Trazo, rótulo, leyenda y contraste ---------------------------------------------------------------------------------

    def test_each_surface_has_its_stroke_label_and_legend_row(self) -> None:
        """UI-31, UI-30: tres superficies con tres trazos (continuo, discontinuo, punteado) y tres colores; el rótulo de cada una,
        su nombre, junto al final de su línea y sin pisar a las otras; una fila en la leyenda con la muestra de su trazo; los
        colores, a 3:1 como mínimo del fondo del alzado. El discontinuo y el punteado dejan huecos en su línea (más segmentos y
        más cortos que el continuo)."""
        built = self._build(self._profile(-81.0, rows=3))
        strokes = [curve.stroke for curve in built.curves]
        self.assertEqual(strokes, ["solid", "dashed", "dotted"])
        self.assertEqual(len({curve.color for curve in built.curves}), 3)
        texts = self._texts(built)
        labels = []
        for curve in built.curves:
            with self.subTest(surface=curve.name):
                self.assertEqual(curve.label.text, curve.name)
                end = curve.runs[-1][-1]
                self.assertGreater(curve.label.x, float(end[0]))
                self.assertLess(curve.label.x - float(end[0]), 20.0)
                self.assertGreaterEqual(texts.count(curve.name), 2)  # el rótulo y la leyenda
                labels.append(curve.label.y)
                ratio = self.contrast.contrast_ratio(self.draw.hex_of(curve.color), self.draw.BACKGROUND_HEX)
                self.assertGreaterEqual(ratio, self.contrast.GRAPHIC_MIN)
        labels.sort()
        self.assertTrue(all(b - a >= self.draw.ROW_PX - 1e-9 for a, b in zip(labels, labels[1:], strict=False)))
        lengths = {}
        for curve in built.curves:
            segments = [item for item in built.items if isinstance(item, self.overlay.Lines) and item.color == curve.color]
            points = np.vstack([item.points for item in segments])
            pieces = np.hypot(*(points[1::2] - points[0::2]).T)
            lengths[curve.stroke] = (len(pieces), float(pieces.sum()))
        self.assertGreater(lengths["dashed"][0], lengths["solid"][0])
        self.assertGreater(lengths["dotted"][0], lengths["dashed"][0])
        self.assertLess(lengths["dashed"][1], lengths["solid"][1])
        self.assertLess(lengths["dotted"][1], lengths["dashed"][1])

    # --- (g) El encuadre con muchas superficies y cotas dispares (T34, hallazgo 2 del H1) ---------------------------------------

    def _many(self, length_m: float, rows: int = 15, *, relief_m: float = 200.0) -> object:
        """El perfil del H1 (inventado): ``rows`` superficies a lo largo de una traza recta a −81° de ``length_m`` m, cada metro (o
        en 20 estaciones si es más corta): las cinco primeras (terreno, corta y avances) acaban todas a la misma cota (198 m) y las
        demás son bases llanas repartidas en ``relief_m`` m por debajo (cotas muy dispares)."""
        angle = math.radians(-81.0)
        trace = np.array([[X0, Y0], [X0 + length_m * math.cos(angle), Y0 + length_m * math.sin(angle)]])
        stations = self.profiles.stations(trace, min(1.0, length_m / 20.0))
        t = stations.s / length_m
        z = np.empty((rows, stations.s.size))
        for row in range(rows):
            if row < 5:
                z[row] = 198.0 - (row * 8.0 + 4.0) * np.sin(np.pi * t)  # se separan dentro y se juntan en los extremos
            else:
                z[row] = 198.0 - relief_m * (row - 4) / (rows - 4)
        names = tuple(f"Superficie de prueba {row + 1:02d} · V01" for row in range(rows))
        return self.profiles.Profile(stations, names, z, tuple(() for _row in range(rows)))

    def test_chainage_always_from_zero_to_the_length(self) -> None:
        """RF-028-09, UI-12 (T34): con 15 superficies de cotas muy dispares, en el longitudinal (270 m) y en una traza corta (19 m),
        a dos tamaños de región, la abscisa va de 0 a la longitud de la traza: ninguna marca negativa ni pasada de la longitud, la
        primera en 0 y la última a menos de un paso del final; el perfil llena el ancho del rectángulo de las curvas (el sobrante, en
        vertical) y ninguna curva se sale de él."""
        for length in (270.0, 19.0):
            profile = self._many(length)
            for size in (SIZE, (1400, 380)):
                with self.subTest(length=length, size=size):
                    built = self.draw.build(profile, size, measure=_measure)
                    values = [value for value, _text in built.chainage_ticks]
                    self.assertTrue(values)
                    self.assertGreaterEqual(min(values), 0.0)
                    self.assertLessEqual(max(values), length + 1e-9)
                    self.assertEqual(values[0], 0.0)
                    if len(values) > 1:
                        self.assertGreaterEqual(values[-1], length - (values[1] - values[0]) - 1e-9)
                    left, bottom, right, top = built.plot
                    s_left, _ = built.mapping.from_px(left, bottom)
                    self.assertGreaterEqual(float(s_left), -10.0 / built.mapping.k)  # un margen de píxeles, no de metros
                    self.assertGreaterEqual(length * built.mapping.k, 0.95 * (right - left))
                    for curve in built.curves:  # lo que se pinta, dentro (lo que no cabe en alto, recortado; T42)
                        self.assertTrue(((curve.segments[:, 0] >= left - 1e-6) & (curve.segments[:, 0] <= right + 1e-6)).all())
                        self.assertTrue(((curve.segments[:, 1] >= bottom - 1e-6) & (curve.segments[:, 1] <= top + 1e-6)).all())

    def test_the_fitted_exaggeration_is_labelled(self) -> None:
        """RF-028-09, D-9 (T34; desde la T42, solo si se elige «ajustada»): un longitudinal largo y llano (2 000 m con 3 m de relieve) a
        H = V mide unos pocos píxeles de alto y se dibuja así, rotulado «H = V» (la elegida); «ajustada» aplica la exageración que lo
        encaja en el alto (el relieve, a 40 px o más, sin salirse) y la rotula («…, ajustada al alto del alzado»); con cotas tan dispares
        que a H = V no cabe en alto, «ajustada» lo encaja con una menor que 1, rotulada igual. Solo en la vista: el perfil no cambia."""
        profile = self._many(2000.0, rows=2, relief_m=3.0)
        z_before = profile.z.copy()
        plain = self._build(profile)
        self.assertEqual(plain.mapping.exaggeration, 1.0)
        self.assertIn("H = V (sin exageración vertical)", self._texts(plain))
        built = self._build(profile, exaggeration=None)
        e = built.mapping.exaggeration
        self.assertGreater(e, 1.0)
        span = float(np.nanmax(profile.z) - np.nanmin(profile.z))
        self.assertGreaterEqual(span * built.mapping.k * e, 40.0)
        self.assertLessEqual(span * built.mapping.k * e, built.plot[3] - built.plot[1])
        factor = self.i18n.format_number(e, 1)
        self.assertIn(f"Exageración vertical ×{factor}, ajustada al alto del alzado", self._texts(built))
        self.assertNotIn("H = V (sin exageración vertical)", self._texts(built))
        np.testing.assert_array_equal(profile.z, z_before)
        tall = self._build(self._many(19.0), exaggeration=None)
        self.assertLess(tall.mapping.exaggeration, 1.0)
        self.assertTrue([text for text in self._texts(tall) if text.endswith(", ajustada al alto del alzado")])
        self.assertFalse([text for text in self._texts(tall) + self._texts(built) if "para que se lea" in text])

    def test_legend_and_line_labels_fit_without_overlapping(self) -> None:
        """UI-28, UI-31 (T34): con 15 superficies (cinco acaban a la misma cota) y dos tamaños de región, a las escalas 1,0 y 1,5556,
        cada texto (ejes, leyenda plegada en columnas, rótulos al final de las líneas) y el recuadro de la leyenda caben en la región y
        ningún texto pisa a otro; cada superficie se nombra en la leyenda o al final de su línea, salvo las que resume «… y N más»."""
        profile = self._many(270.0)
        for scale in (1.0, 1.5556):
            def measure(text: str, scale: float = scale) -> float:
                return 7.0 * scale * len(text)

            for size in (SIZE, (1400, 380)):
                with self.subTest(scale=scale, size=size):
                    built = self.draw.build(profile, size, measure=measure, scale=scale)
                    font = self.overlay.FONT_PX * scale
                    texts = [item for item in built.items if isinstance(item, self.overlay.Text)]
                    for item in texts:
                        self.assertGreaterEqual(item.x, -1e-6, item.text)
                        self.assertLessEqual(item.x + measure(item.text), size[0] + 1e-6, item.text)
                        self.assertGreaterEqual(item.y, -1e-6, item.text)
                        self.assertLessEqual(item.y + font, size[1] + 1e-6, item.text)
                    for box in built.items[1:]:
                        if isinstance(box, self.overlay.Box):
                            self.assertGreaterEqual(min(box.x0, box.y0), -1e-6)
                            self.assertLessEqual(box.x1, size[0] + 1e-6)
                            self.assertLessEqual(box.y1, size[1] + 1e-6)
                    for index, a in enumerate(texts):
                        for b in texts[index + 1:]:
                            apart = (a.x + measure(a.text) <= b.x + 1e-6 or b.x + measure(b.text) <= a.x + 1e-6
                                     or a.y + font <= b.y + 1e-6 or b.y + font <= a.y + 1e-6)
                            self.assertTrue(apart, f"«{a.text}» pisa a «{b.text}»")
                    named = [item.text for item in texts]
                    more = [text for text in named if text.startswith("… y ")]
                    missing = [name for name in profile.names if name not in named]
                    self.assertLessEqual(len(missing), int(more[0].split()[2]) if more else 0, missing)
                    labels = [curve.label for curve in built.curves if curve.label is not None]
                    if scale == 1.0:  # a 1,5556 en 900 px, los nombres son más anchos que su margen: solo en la leyenda
                        self.assertTrue(labels)
                    for curve in built.curves:
                        if curve.label is not None:
                            self.assertLessEqual(abs(curve.label.y + 0.35 * font - float(curve.runs[-1][-1][1])),
                                                 2.0 * self.draw.ROW_PX * scale + 1e-6, curve.name)

    # --- (h) La exageración elegida a la vista (T40) -----------------------------------------------------------------------------

    def test_the_chosen_exaggeration_only_changes_the_view(self) -> None:
        """RF-028-09, D-9 (T40; sale de la verificación única): la exageración se elige a la vista entre H = V, ×2, ×5 y ×10 (la tecla de
        la herramienta las recorre en ese orden y, desde la T42, pasa por «ajustada» antes de volver a H = V). Con ×5 elegida, el alzado
        pintado la aplica (``mapping.exaggeration`` = 5: un metro de cota mide cinco de abscisa) y la rotula («Exageración vertical ×5,0»);
        con ×10 en una región baja, donde el perfil no cabe, desde la T42 la aplica igual y lo dice (antes mandaba el encuadre de la T34).
        El perfil, sus filas del CSV y sus bytes, bit a bit iguales que con H = V: la exageración nunca entra en lo guardado ni en lo
        exportado."""
        draw, store = self.draw, _module("gis.profile_store")
        self.assertEqual(draw.EXAGGERATIONS, (1.0, 2.0, 5.0, 10.0))
        self.assertEqual([draw.next_exaggeration(value) for value in draw.EXAGGERATIONS], [2.0, 5.0, 10.0, None])
        self.assertEqual(draw.next_exaggeration(3.0), 5.0)  # una que no es de la lista: la siguiente
        self.assertEqual(draw.next_exaggeration(40.0), None)
        self.assertEqual(draw.exaggeration_text(1.0), "H = V")
        self.assertEqual(draw.exaggeration_text(5.0), "×5,0")
        profile = self._profile(-81.0, rows=2, gap=(60.0, 90.0))

        def csv(shown: object) -> tuple[list[tuple[str, ...]], bytes]:
            stored = SimpleNamespace(sections=(SimpleNamespace(name="Perfil de prueba", profile=shown),), surfaces=())
            rows = store.profile_csv_rows(stored)
            return rows, store.profile_csv_bytes(rows)

        rows_before, bytes_before = csv(profile)
        z_before, s_before = profile.z.tobytes(), profile.stations.s.tobytes()
        area = SimpleNamespace(as_pointer=lambda: 4343, tag_redraw=lambda: None, regions=())
        tall_region = SimpleNamespace(type="WINDOW", x=0, y=0, width=900, height=900)
        low_region = SimpleNamespace(type="WINDOW", x=0, y=0, width=900, height=400)  # ×10 no cabe; ×2, sí
        with mock.patch.object(self.overlay, "paint"), mock.patch.object(draw, "_measure", _measure):
            draw.show(profile, area)
            plain = draw.paint_region(area, tall_region, scale=1.0)
            draw.show(profile, area, exaggeration=5.0)
            five = draw.paint_region(area, tall_region, scale=1.0)
            draw.show(profile, area, exaggeration=10.0)
            fitted = draw.paint_region(area, low_region, scale=1.0)
        self.assertEqual(plain.mapping.exaggeration, 1.0)
        self.assertIn("H = V (sin exageración vertical)", self._texts(plain))
        self.assertEqual(five.mapping.exaggeration, 5.0)
        x0, y0 = five.mapping.to_px(0.0, 400.0)
        x1, y1 = five.mapping.to_px(10.0, 410.0)
        self.assertAlmostEqual(float(y1 - y0), 5.0 * float(x1 - x0), delta=1e-9)
        self.assertIn("Exageración vertical ×5,0", self._texts(five))
        self.assertNotIn("H = V (sin exageración vertical)", self._texts(five))
        self.assertEqual(fitted.mapping.exaggeration, 10.0)  # T42: la elegida, aunque no quepa
        self.assertIn("Exageración vertical ×10,0", self._texts(fitted))
        self.assertIn("No cabe en alto: Mayús+rueda o Ctrl+rueda lo desplaza", self._texts(fitted))
        self.assertFalse([text for text in self._texts(fitted) if "para que se lea" in text], self._texts(fitted))
        self.assertIs(draw.shown(), profile)
        self.assertEqual((profile.z.tobytes(), profile.stations.s.tobytes()), (z_before, s_before))
        rows_after, bytes_after = csv(draw.shown())
        self.assertEqual(rows_after, rows_before)
        self.assertEqual(bytes_after, bytes_before)

    # --- (j) La exageración elegida, a la vista aunque no quepa (T42, hallazgo 2 del H3) ----------------------------------------------

    def _h3(self) -> object:
        """El perfil del H3 (inventado): una traza recta de 600 m a −81°, cada 5 m, con dos superficies que suben 150 m (de 1 200 a
        1 350 m la primera, con un resalte en medio, y 12 m por debajo la segunda)."""
        angle = math.radians(-81.0)
        trace = np.array([[X0, Y0], [X0 + 600.0 * math.cos(angle), Y0 + 600.0 * math.sin(angle)]])
        stations = self.profiles.stations(trace, 5.0)
        t = stations.s / 600.0
        first = 1200.0 + 150.0 * t + 6.0 * np.sin(4.0 * np.pi * t)
        z = np.vstack([first, first - 12.0])
        return self.profiles.Profile(stations, NAMES[:2], z, ((), ()))

    def _painted_segments_inside(self, built: object) -> None:
        left, bottom, right, top = built.plot
        for curve in built.curves:
            with self.subTest(curve=curve.name):
                self.assertTrue(len(curve.segments))
                self.assertTrue(((curve.segments[:, 1] >= bottom - 1e-6) & (curve.segments[:, 1] <= top + 1e-6)).all())
                self.assertTrue(((curve.segments[:, 0] >= left - 1e-6) & (curve.segments[:, 0] <= right + 1e-6)).all())
                if curve.label is not None:
                    self.assertGreaterEqual(curve.label.y, bottom - 1e-6)
                    self.assertLessEqual(curve.label.y, top + 1e-6)

    def test_the_chosen_exaggeration_is_drawn_even_if_it_does_not_fit(self) -> None:
        """RF-028-09, D-9, UI-02 (T42, hallazgo 2 del H3): en un área baja (900 × 260 px) el perfil del H3 (600 m y 150 m de desnivel) no
        cabe en alto a H = V; con H = V, ×2 y ×5 elegidas el alzado aplica **la elegida** (``mapping.exaggeration``) y la rotula con esa
        cifra, sin volver a comprimir; se encuadra en el centro de sus cotas, lo que se sale se recorta al rectángulo de las curvas, las
        marcas de cota son las de lo que se ve y una fila dice que no cabe y con qué se desplaza. ``centre`` lo desplaza dentro de sus
        cotas (no más allá de la más alta ni de la más baja). «Ajustada» (``None``) lo encaja entero con la de la serie 1, 2, 5 × 10ⁿ que
        cabe y lo rotula así. «Para que se lea» no sale nunca; el perfil, sus filas del CSV y sus bytes, iguales con cualquiera (D-9)."""
        draw, store = self.draw, _module("gis.profile_store")
        profile = self._h3()
        low = (900, 260)
        z_bot, z_top = float(np.nanmin(profile.z)), float(np.nanmax(profile.z))

        def csv() -> bytes:
            stored = SimpleNamespace(sections=(SimpleNamespace(name="Perfil de prueba", profile=profile),), surfaces=())
            return store.profile_csv_bytes(store.profile_csv_rows(stored))

        before, z_before = csv(), profile.z.tobytes()
        for chosen, label in ((1.0, "H = V (sin exageración vertical)"), (2.0, "Exageración vertical ×2,0"),
                              (5.0, "Exageración vertical ×5,0")):
            with self.subTest(exaggeration=chosen):
                built = draw.build(profile, low, measure=_measure, exaggeration=chosen)
                texts = self._texts(built)
                self.assertEqual(built.mapping.exaggeration, chosen)
                self.assertIn(label, texts)
                self.assertFalse([text for text in texts if "para que se lea" in text], texts)
                self.assertIn("No cabe en alto: Mayús+rueda o Ctrl+rueda lo desplaza", texts)
                self.assertIsNotNone(built.scroll)
                self.assertAlmostEqual(built.mapping.zc, (z_bot + z_top) / 2.0, delta=1e-9)  # centrado en sus cotas
                self._painted_segments_inside(built)
                _s, seen_low = built.mapping.from_px(built.plot[0], built.plot[1])
                _s, seen_high = built.mapping.from_px(built.plot[0], built.plot[3])
                self.assertTrue(built.elevation_ticks)
                for value, _text in built.elevation_ticks:
                    self.assertTrue(float(seen_low) - 1e-9 <= value <= float(seen_high) + 1e-9, value)
                for centre, edge in ((1e6, z_top), (-1e6, z_bot)):  # desplazado, hasta su cota más alta o la más baja con su aire
                    moved = draw.build(profile, low, measure=_measure, exaggeration=chosen, centre=centre)
                    self.assertEqual(moved.mapping.exaggeration, chosen)
                    self.assertEqual(moved.scroll, built.scroll)
                    _s, seen = moved.mapping.from_px(moved.plot[0], moved.plot[3] if centre > 0 else moved.plot[1])
                    margin = draw.Z_PAD * (z_top - z_bot)
                    self.assertAlmostEqual(float(seen), edge + margin if centre > 0 else edge - margin, delta=1e-6)
                    self._painted_segments_inside(moved)
        fitted = draw.build(profile, low, measure=_measure, exaggeration=None)
        texts = self._texts(fitted)
        e = fitted.mapping.exaggeration
        self.assertLess(e, 1.0)
        self.assertIn(f"Exageración vertical ×{self.i18n.format_number(e, 1)}, ajustada al alto del alzado", texts)
        self.assertIsNone(fitted.scroll)
        self.assertFalse([text for text in texts if "rueda" in text or "para que se lea" in text], texts)
        for curve in fitted.curves:
            for run in curve.runs:
                self.assertTrue(((run[:, 1] >= fitted.plot[1] - 1e-6) & (run[:, 1] <= fitted.plot[3] + 1e-6)).all())
        roomy = draw.build(profile, (900, 900), measure=_measure, exaggeration=1.0)  # si cabe: centrado, sin aviso ni desplazamiento
        self.assertIsNone(roomy.scroll)
        self.assertFalse([text for text in self._texts(roomy) if "rueda" in text])
        self.assertEqual(draw.build(profile, (900, 900), measure=_measure, centre=1e6).mapping, roomy.mapping)
        self.assertEqual(draw.next_exaggeration(10.0), None)  # tras ×10, «ajustada»; tras ella, H = V
        self.assertEqual(draw.next_exaggeration(None), 1.0)
        self.assertEqual(draw.exaggeration_text(None), "ajustada")
        self.assertEqual((csv(), profile.z.tobytes()), (before, z_before))

    def test_the_elevation_scrolls_up_and_down_when_it_does_not_fit(self) -> None:
        """RF-028-09, UI-02, UI-05 (T42): con el alzado pintado a ×5 en un área baja, ``scroll`` lo sube y lo baja un cuarto de lo que se
        ve por paso y se para en la cota más alta y en la más baja (entonces dice que no se movió); cambiar la exageración del mismo perfil
        mantiene la cota del centro, otro perfil vuelve a centrar; si cabe, no se mueve. Nada del perfil cambia."""
        draw = self.draw
        profile = self._h3()
        z_before = profile.z.tobytes()
        area = SimpleNamespace(as_pointer=lambda: 4444, tag_redraw=lambda: None, regions=())
        low = SimpleNamespace(type="WINDOW", x=0, y=0, width=900, height=260)
        with mock.patch.object(self.overlay, "paint"), mock.patch.object(draw, "_measure", _measure):
            self.assertFalse(draw.scroll(1))  # sin alzado
            draw.show(profile, area, exaggeration=5.0)
            first = draw.paint_region(area, low, scale=1.0)
            seen = first.mapping.from_px(0.0, first.plot[3])[1] - first.mapping.from_px(0.0, first.plot[1])[1]
            self.assertTrue(draw.scroll(1))
            up = draw.paint_region(area, low, scale=1.0)
            self.assertAlmostEqual(up.mapping.zc - first.mapping.zc, draw.SCROLL_SHARE * float(seen), delta=1e-9)
            self.assertTrue(draw.scroll(-2))
            down = draw.paint_region(area, low, scale=1.0)
            self.assertAlmostEqual(first.mapping.zc - down.mapping.zc, draw.SCROLL_SHARE * float(seen), delta=1e-9)
            for _ in range(200):
                if not draw.scroll(1):
                    break
                top = draw.paint_region(area, low, scale=1.0)
            self.assertAlmostEqual(top.mapping.zc, top.scroll[1], delta=1e-9)
            self.assertFalse(draw.scroll(1))
            draw.show(profile, area, exaggeration=2.0)  # el mismo perfil: la misma cota en el centro, si cabe en sus límites
            two = draw.paint_region(area, low, scale=1.0)
            self.assertEqual(two.mapping.exaggeration, 2.0)
            self.assertAlmostEqual(two.mapping.zc, min(top.mapping.zc, two.scroll[1]), delta=1e-9)
            other = self._h3()
            draw.show(other, area, exaggeration=2.0)
            again = draw.paint_region(area, low, scale=1.0)
            self.assertAlmostEqual(again.mapping.zc, first.mapping.zc, delta=1e-9)  # otro perfil: centrado otra vez
            draw.show(other, area, exaggeration=None)
            draw.paint_region(area, low, scale=1.0)
            self.assertFalse(draw.scroll(1))  # ajustada: cabe, no se mueve
        self.assertEqual(profile.z.tobytes(), z_before)

    # --- (l) Legible a las tres escalas (T43, hallazgo 3 del H3) -----------------------------------------------------------------

    @staticmethod
    def _crosses(box: object, segments: list[np.ndarray]) -> bool:
        """Si algún trazo pintado (``(2k, 2)`` px, cada dos filas uno) entra en el recuadro ``box``: cada trazo, muestreado cada medio
        píxel."""
        for painted in segments:
            for a, b in zip(painted[0::2], painted[1::2], strict=True):
                count = int(math.ceil(2.0 * float(np.hypot(*(b - a))))) + 2
                t = np.linspace(0.0, 1.0, count)[:, None]
                points = a + t * (b - a)
                inside = ((points[:, 0] > box.x0) & (points[:, 0] < box.x1) & (points[:, 1] > box.y0) & (points[:, 1] < box.y1))
                if inside.any():
                    return True
        return False

    def test_the_elevation_reads_at_the_three_scales(self) -> None:
        """UI-28, UI-12, RF-028-09, RF-028-11 (T43, hallazgo 3 del H3): en «Diseño y perfil» con la ventana de 1920 × 1001 (un modelo: la
        columna de las vistas es la ventana menos la barra superior y la de estado, 47 px a la escala 1, y el alzado lleva sus dos
        cabeceras, 26 px cada una, y la barra de herramientas, 40 px), a 1,0, 1,25 y 1,5556:

        - el área del alzado mide al menos :data:`AREA_MIN_PX` × la escala (sin pasar de la mitad de la columna: la planta sigue siendo
          útil) y nunca menos que con el reparto del generador (el 35 %); a 1,0 no cambia;
        - con el perfil del H3 (600 m y 150 m de desnivel), sin guardar, a H = V, ×5 y «ajustada», el rectángulo de las curvas mide al
          menos :data:`PLOT_MIN_PX` × la escala de alto (en el H3, a 1,5556, unos 50 px);
        - el eje de cotas tiene al menos dos rótulos;
        - ni el recuadro de la leyenda ni el de la lectura del cursor (en siete abscisas, de 0 a 600 m) tapan las líneas pintadas, y la
          lectura cabe en el rectángulo de las curvas."""
        draw, profiles = self.draw, self.profiles
        profile = self._h3()
        note = "Perfil provisional (sin guardar)"
        for scale in (1.0, 1.25, 1.5556):
            column = 1001.0 - 47.0 * scale
            before = math.floor(0.35 * column)
            height = draw.area_height(before, column, scale)
            with self.subTest(escala=scale, area=height):
                self.assertGreaterEqual(height, before)
                self.assertGreaterEqual(height, min(draw.AREA_MIN_PX * scale, column / 2.0) - 1.0)
                self.assertGreaterEqual(column - height, column / 2.0 - 1e-6)  # la planta, la mitad como poco
                if scale == 1.0:
                    self.assertEqual(height, before)  # lo que ya se leía, igual

            def measure(text: str, scale: float = scale) -> float:
                return 7.0 * scale * len(text)

            insets = (40.0 * scale, 0.0, 0.0, 52.0 * scale)
            for chosen in (1.0, 5.0, None):
                with self.subTest(escala=scale, exageracion=chosen):
                    built = draw.build(profile, (1400.0, float(height)), measure=measure, exaggeration=chosen, scale=scale,
                                       insets=insets, note=note)
                    left, bottom, right, top = built.plot
                    self.assertGreaterEqual(top - bottom, draw.PLOT_MIN_PX * scale - 1e-6, built.plot)
                    self.assertGreaterEqual(len(built.elevation_ticks), 2, built.elevation_ticks)
                    segments = [curve.segments for curve in built.curves]
                    legend = [item for item in built.items[1:] if isinstance(item, self.overlay.Box)]
                    self.assertEqual(len(legend), 1)
                    self.assertFalse(self._crosses(legend[0], segments), "la leyenda tapa una línea")
                    for s in (0.0, 60.0, 150.0, 300.0, 450.0, 540.0, 600.0):
                        found = profiles.probe(profile, min(s, float(profile.stations.s[-1])))
                        boxes = [item for item in draw.cursor_items(built, found, measure=measure, scale=scale)
                                 if isinstance(item, self.overlay.Box)]
                        self.assertEqual(len(boxes), 1)
                        box = boxes[0]
                        self.assertFalse(self._crosses(box, segments), f"la lectura del cursor en {s} m tapa una línea")
                        self.assertTrue(left - 1e-6 <= box.x0 and box.x1 <= right + 1e-6, (s, box))
                        self.assertTrue(bottom - 1e-6 <= box.y0 and box.y1 <= top + 1e-6, (s, box))

    # --- (f) El manejador y el área ---------------------------------------------------------------------------------------------

    def test_handler_added_once_removed_on_hide_and_on_disable(self) -> None:
        """Principio 8, S-2: ``show`` pone un manejador ``POST_PIXEL`` (uno solo aunque se muestre otro perfil), ``hide`` lo quita
        (dos veces, sin error) y desactivar Geoblender también; sin objetos en la escena."""
        draw = self.draw
        area = SimpleNamespace(as_pointer=lambda: 4242, tag_redraw=lambda: None)
        objects = len(bpy.data.objects)
        self.assertFalse(draw.drawing())
        draw.show(self._profile(-81.0), area)
        handle = draw._STATE.handle
        self.assertTrue(draw.drawing())
        draw.show(self._profile(0.0, rows=2), area, exaggeration=2.0)
        self.assertIs(draw._STATE.handle, handle)
        self.assertEqual(draw.shown().names, NAMES[:2])
        self.assertEqual(len(bpy.data.objects), objects)
        for _ in range(2):
            draw.hide()
            self.assertFalse(draw.drawing())
            self.assertIsNone(draw.shown())
        draw.show(self._profile(-81.0), area)
        self.addCleanup(blender_ext.enable)
        blender_ext.disable()
        self.assertFalse(draw.drawing())
        self.assertIsNone(draw.shown())
        with self.assertRaises(ValueError):
            draw.show(self._profile(-81.0), area, exaggeration=0.0)
        self.assertFalse(draw.drawing())

    def test_paints_only_in_its_area(self) -> None:
        """S-2, UI-12: el manejador, que Blender llama en cada Vista 3D, pinta el alzado solo en el área elegida (a la escala de la
        interfaz y dejando libre lo que tapan las regiones que la solapan); en otra área, o sin perfil, no pinta nada."""
        draw = self.draw
        area = SimpleNamespace(as_pointer=lambda: 4242, tag_redraw=lambda: None, regions=())
        other = SimpleNamespace(as_pointer=lambda: 99, tag_redraw=lambda: None, regions=())
        region = SimpleNamespace(type="WINDOW", x=0, y=0, width=SIZE[0], height=SIZE[1])
        with mock.patch.object(self.overlay, "paint") as paint, mock.patch.object(draw, "_measure", _measure):
            self.assertIsNone(draw.paint_region(area, region, scale=1.0))
            draw.show(self._profile(-81.0, rows=2), area)
            self.assertIsNone(draw.paint_region(other, region, scale=1.0))
            paint.assert_not_called()
            built = draw.paint_region(area, region, scale=1.25)
            self.assertIsNotNone(built)
            paint.assert_called_once()
            self.assertEqual(paint.call_args.args[1], (float(SIZE[0]), float(SIZE[1])))
            self.assertEqual(list(paint.call_args.args[0]), list(built.items))
            self.assertEqual(paint.call_args.kwargs["scale"], 1.25)
            self.assertIs(draw.paint_region(area, region, scale=1.25), built)  # lo mismo, sin rehacerlo

    # --- (i) La traza en planta, entera con cualquier encuadre (T41) ----------------------------------------------------------------

    @staticmethod
    def _ortho_plan_view(size: tuple[int, int], px_per_m: float, centre: tuple[float, float, float], clip_end: float) -> np.ndarray:
        """La matriz de proyección por la de vista (``RegionView3D.perspective_matrix``) de una Vista 3D ortográfica en planta, como
        la hace Blender: el ojo en el centro de la vista (``view_location``), ``px_per_m`` px por metro y, en profundidad, de
        −``clip_end``/2 a ``clip_end``/2 alrededor del centro a lo largo de la mirada."""
        width, height = size
        window = np.diag([2.0 * px_per_m / width, 2.0 * px_per_m / height, -2.0 / clip_end, 1.0])
        view = np.eye(4)
        view[:3, 3] = -np.asarray(centre, dtype=np.float64)
        return window @ view

    def test_the_plan_trace_is_whole_with_any_framing(self) -> None:
        """UI-07 (T41, hallazgo 1 del H3): en la vista en planta alejada del H3 (ortográfica, 0,37 px por metro) una traza de dos
        vértices y 600 m sobre una superficie de cotas de 1.200 a 1.400 m (GeoOrigin con Z = 0) se dibujaba solo hasta la mitad. La
        causa: era una línea 3D a la cota de la superficie, y la vista recorta en profundidad (en ortográfica, ±``clip_end``/2 alrededor
        de su centro; con el de una Vista 3D nueva, 1.000 m, y el centro a 800 m, todo lo que pasa de 1.300 m). Ahora la traza se
        proyecta a píxeles en float64 (``bl.draw.profile.plan_trace``): sus dos vértices caen dentro de la región, el tramo va de uno a
        otro entero, y se pinta en coordenadas de la región con z = 0, sin matrices de la vista ni prueba ni escritura de profundidad.
        En perspectiva, lo de detrás del ojo se recorta en el plano w = 0 y no sale nada fuera de una región ampliada. La traza y la
        marca guardadas por la herramienta no cambian."""
        draw, tool = self.draw, _module("bl.ops.gis_profile")
        size = (1200, 800)
        centre = (150.0, -40.0, 800.0)
        matrix = self._ortho_plan_view(size, 0.37, centre, 1000.0)
        angle = math.radians(-81.0)
        local = np.array([[0.0, 0.0, 1200.0], [600.0 * math.cos(angle), 600.0 * math.sin(angle), 1400.0]])
        mark = np.array([300.0 * math.cos(angle), 300.0 * math.sin(angle), 1300.0])
        local_before, mark_before = local.tobytes(), mark.tobytes()
        # La causa: con las matrices de la vista, el vértice lejano cae fuera de la profundidad que se dibuja (|z| > w).
        clip = np.column_stack((local, np.ones(2))) @ matrix.T
        self.assertLessEqual(abs(clip[0, 2]), clip[0, 3])
        self.assertGreater(abs(clip[1, 2]), clip[1, 3])

        shown = draw.plan_trace(local, mark, matrix, size)
        self.assertEqual((local.tobytes(), mark.tobytes()), (local_before, mark_before))
        expected = np.array([[size[0] / 2 + 0.37 * (x - centre[0]), size[1] / 2 + 0.37 * (y - centre[1])] for x, y, _z in local])
        self.assertEqual(shown.vertices.shape, (2, 2))
        np.testing.assert_allclose(shown.vertices, expected, atol=1e-9)
        self.assertTrue(np.all((shown.vertices >= 0.0) & (shown.vertices <= np.array(size, dtype=np.float64))))
        np.testing.assert_allclose(shown.segments, expected, atol=1e-9)  # un tramo, de un vértice al otro: entero
        self.assertAlmostEqual(float(np.hypot(*(shown.segments[1] - shown.segments[0]))), 0.37 * 600.0, delta=1e-9)
        np.testing.assert_allclose(shown.mark, expected.mean(axis=0), atol=1e-9)

        # Se pinta encima de todo: z = 0 en las coordenadas de la región, la identidad por matrices, sin profundidad.
        calls: list[tuple[str, list[tuple[float, ...]]]] = []
        fake = mock.MagicMock()
        fake.state.depth_test_get.return_value = "LESS_EQUAL"
        fake.state.depth_mask_get.return_value = True
        with mock.patch.object(tool, "gpu", fake), mock.patch.object(
                tool, "batch_for_shader", side_effect=lambda shader, kind, content: calls.append((kind, content["pos"])) or mock.MagicMock()):
            tool.paint_trace(shown, size, scale=1.0)
        self.assertEqual([kind for kind, _pos in calls], ["LINES", "POINTS", "POINTS"])
        for _kind, positions in calls:
            ndc = np.array(positions, dtype=np.float64)
            self.assertTrue(np.all(ndc[:, 2] == 0.0))
            self.assertTrue(np.all(np.abs(ndc[:, :2]) <= 1.0))
        np.testing.assert_allclose(np.array(calls[0][1])[:, :2], expected / np.array(size) * 2.0 - 1.0, atol=1e-6)
        fake.matrix.load_identity.assert_called_once_with()
        projection = fake.matrix.load_projection_matrix.call_args.args[0]
        np.testing.assert_array_equal(np.array(projection), np.eye(4))
        self.assertEqual(fake.state.depth_test_set.call_args_list, [mock.call("NONE"), mock.call("LESS_EQUAL")])
        self.assertEqual(fake.state.depth_mask_set.call_args_list, [mock.call(False), mock.call(True)])

        # En perspectiva, con el ojo entre los dos vértices: lo de detrás no se dibuja y nada sale lejos de la región.
        perspective = np.array([[1.0, 0.0, 0.0, 0.0], [0.0, 1.5, 0.0, 0.0], [0.0, 0.0, -1.0, -0.2], [0.0, 0.0, -1.0, 0.0]])
        behind = draw.plan_trace(np.array([[0.0, 0.0, -50.0], [0.0, 0.0, 50.0], [10.0, 5.0, -80.0]]), None, perspective, size)
        self.assertEqual(behind.vertices.shape, (2, 2))  # el de z = 50 queda detrás del ojo
        self.assertIsNone(behind.mark)
        self.assertEqual(len(behind.segments) % 2, 0)
        self.assertTrue(np.all(np.isfinite(behind.segments)))
        reach = max(size) + 1e-6
        self.assertTrue(np.all((behind.segments >= -reach) & (behind.segments <= np.array(size) + reach)))
        self.assertEqual(len(behind.segments), 4)  # los dos tramos, cortados en el ojo o enteros, delante de él



if __name__ == "__main__":
    unittest.main()
