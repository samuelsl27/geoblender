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



if __name__ == "__main__":
    unittest.main()
