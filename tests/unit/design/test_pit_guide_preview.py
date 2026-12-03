# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos de la vista previa de una rampa por guía, **sin GPU** (spec 032, T15; HU-032-1; RF-032-23, RF-015-26; plan 032 §5.5): lo que se
dibuja con ellos, en ``tests/blender/test_des_pit_guide_preview.py``.

La corta de prueba es la de ``test_pit_guide_store`` (tres bancos de 10 m desde un fondo cuadrado de 40 m y una rampa por guía recta por la
pared este, de 401 a 405 m al 10 %, «ampliar»). Los valores son **de prueba**.

- RF-032-23 (a): **antes de calcular**, la guía de la capa (discontinua), el arranque y la tope rotulados, la revuelta en su vértice y los
  trozos de la guía fuera del corte admitido, sobre un intocable o en una zona sin rampa, con su longitud; una guía que no se lee es el
  rechazo de «Calcular».
- RF-032-23 (b): **tras calcular**, el eje con su rasante (rotulada cada 50 m), la banda con su cota, el arranque y la llegada, lo
  retranqueado (las celdas del desmonte de más, a la cota de la corta con la rampa) y lo que va en terraplén; el eje de la rampa por guía no
  sale además entre los de la 018.
- RF-032-23 (c): las piezas de dibujo: los trazos de la guía discontinua, los rótulos cada 50 m, los rellanos sobre el eje, la isla de una
  revuelta, las rayas de unas celdas y el terraplén frente a la tolerancia.
- RF-032-23, RF-015-26 (d): la vista previa de la corta lleva sus rampas por guía antes y después de calcular, con lo que dice en los dos
  idiomas, y no escribe nada.
"""

from __future__ import annotations

import math
import unittest
from types import SimpleNamespace
from typing import Any

import numpy as np

from tests.support.package import import_geoblender
from tests.unit.design import test_pit_guide_store as gs

preview = import_geoblender("design.preview")
pit_preview = import_geoblender("design.pit_preview")
guide_preview = import_geoblender("design.pit_guide_preview")
pit_model = import_geoblender("design.pit_model")
messages = import_geoblender("design.messages")
access = import_geoblender("gis.masks.access")
grid_mod = import_geoblender("gis.grid")

NAME = gs.RAMP.upper()
"""El nombre de la rampa de prueba (``check_ramp`` lo da en mayúsculas)."""
SWITCHBACKS = {"vertices": [2], "inner_radius": 6.0, "widening": 2.0, "gradient_pct": 0.0}
BENT = ((27.0, -20.0), (27.0, 10.0), (20.0, 24.0))


def guided_job(**changes: Any) -> Any:
    return gs.job((gs.RAMP, gs.ramp_def(**changes)))


def prepared(job: Any) -> Any:
    return SimpleNamespace(job=job, code="PIT-001", version=SimpleNamespace(code="V01"), start_surface="terreno", notices=())


class BeforeCalculatingTest(unittest.TestCase):
    """RF-032-23 (a): antes de calcular, lo que se lee de la guía."""

    def test_a_the_guide_its_ends_and_its_switchback(self) -> None:
        """RF-032-23: la guía de la capa tal cual (absoluta), con el número de cada vértice; el arranque (401 m) y la tope (405 m) en sus
        extremos y la revuelta en su vértice 2; sin eje ni banda ni celdas (son de «Calcular»); nada fuera."""
        job = gs.job((gs.RAMP, gs.ramp_def(switchbacks=SWITCHBACKS)), layer=gs.guide_layer(BENT))
        (found,) = guide_preview.guides_before(job)
        self.assertEqual((found.code, found.name, found.mode, found.calculated), (gs.RAMP, NAME, "widen", False))
        np.testing.assert_allclose(found.guide, gs.absolute(BENT), atol=1e-9)
        self.assertEqual(found.numbers, (1, 2, 3))
        kinds = {mark.kind: mark for mark in found.marks}
        self.assertEqual(sorted(kinds), ["end", "start", "switchback"])
        self.assertEqual((kinds["start"].level_m, kinds["end"].level_m), (401.0, 405.0))
        np.testing.assert_allclose((kinds["switchback"].x, kinds["switchback"].y), gs.absolute(BENT[1])[0], atol=1e-9)
        self.assertEqual(kinds["switchback"].number, 2)
        self.assertIsNone(found.axis)
        self.assertEqual((found.band, found.setback, found.fill, found.outside_m), ((), None, None, 0.0))
        self.assertEqual(len(found.outside), 0)

    def test_b_a_ramp_from_the_floor_says_so(self) -> None:
        """RF-032-23: la rampa que arranca del fondo no tiene cota de arranque antes de calcular (``None``: la resuelve la corta)."""
        (found,) = guide_preview.guides_before(guided_job(levels={"start": "floor", "top": 405.0}))
        start = next(mark for mark in found.marks if mark.kind == "start")
        self.assertIsNone(start.level_m)

    def test_c_what_falls_outside_is_measured(self) -> None:
        """RF-032-23, RF-032-17: los trozos de la guía en celdas fuera del corte admitido (al norte de y = +10 m), sobre un intocable o en una
        zona sin rampa salen aparte, con su longitud: 14 m de los 44 m de la guía recta."""
        job = guided_job()
        rows = int(round((job.grid.north - (gs.ORIGIN[1] + 10.0)) / job.grid.dy))
        allowed = np.ones(job.grid.shape, bool)
        allowed[:rows] = False
        blocked = guide_preview.blocked_cells(SimpleNamespace(grid=job.grid, cut_allowed=allowed, untouchable=np.zeros(job.grid.shape, bool), noramp=None))
        pieces, length = guide_preview.outside_pieces(gs.absolute(gs.GUIDE_A), job.grid, blocked)
        self.assertAlmostEqual(length, 14.0, delta=1e-9)
        self.assertTrue(bool(np.all(pieces[..., 1] >= gs.ORIGIN[1] + 10.0 - 1e-9)))
        untouchable = np.zeros(job.grid.shape, bool)
        untouchable[:rows] = True
        blocked = guide_preview.blocked_cells(SimpleNamespace(grid=job.grid, cut_allowed=np.ones(job.grid.shape, bool), untouchable=untouchable, noramp=None))
        self.assertAlmostEqual(guide_preview.outside_pieces(gs.absolute(gs.GUIDE_A), job.grid, blocked)[1], 14.0, delta=1e-9)

    def test_d_a_guide_that_cannot_be_read_is_the_refusal(self) -> None:
        """RF-032-23, RF-032-03: una guía que no está en la capa es el rechazo de «Calcular» (el mismo código), no un dibujo."""
        with self.assertRaises(messages.DesignError) as caught:
            guide_preview.guides_before(guided_job(guide={"layer": gs.LAYER, "feature": "no está"}))
        self.assertEqual(caught.exception.code, "des.pit_guide_feature_unknown")


class AfterCalculatingTest(unittest.TestCase):
    """RF-032-23 (b): tras calcular, lo que dejó «Calcular»."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.outcome, _texts = gs.computed("a")
        cls.job = guided_job()
        (cls.guided,) = cls.outcome.extra["guide_ramps"]
        (cls.found,) = guide_preview.guides_after(cls.outcome, cls.job)

    def test_a_the_axis_the_band_and_the_ends(self) -> None:
        """RF-032-23: el eje con su rasante y la banda con su cota (los de «Calcular»), el arranque a 401 m y la llegada a 405 m en los extremos
        del eje; la guía, la leída."""
        found, guided = self.found, self.guided
        self.assertTrue(found.calculated)
        np.testing.assert_allclose(found.axis, guided.axis.line, atol=0.0)
        np.testing.assert_allclose(found.guide, guided.guide.points, atol=0.0)
        self.assertEqual(len(found.band), len(guided.cells.rings))
        self.assertTrue(all(np.allclose(ring[0], ring[-1]) for ring in found.band), "anillos cerrados")
        kinds = {mark.kind: mark for mark in found.marks if mark.kind in ("start", "end")}
        self.assertAlmostEqual(kinds["start"].level_m, 401.0, delta=1e-9)
        self.assertAlmostEqual(kinds["end"].level_m, 405.0, delta=1e-9)
        self.assertAlmostEqual(found.length_m, guided.axis.length_m, delta=1e-12)
        self.assertAlmostEqual(found.gradient_mean_pct, guided.axis.mean_gradient_pct, delta=1e-12)

    def test_b_the_setback_is_the_extra_cut_at_the_new_surface(self) -> None:
        """RF-032-23, RF-032-20: lo retranqueado son las celdas del desmonte de más de la inserción **fuera de la banda** (las que bajan), a
        la cota de la superficie con la rampa; su volumen, ``Σ (antes − después)·dx²``, es parte del desmonte de más de las cifras (el resto
        es el de la banda)."""
        found, guided = self.found, self.guided
        inserted = guided.inserted
        self.assertEqual(found.setback.count, int(np.count_nonzero(inserted.cut)))
        self.assertGreater(found.setback.count, 0)
        rows, cols = np.nonzero(found.setback.mask)
        window = inserted.surface[inserted.rows, inserted.cols]
        np.testing.assert_allclose(found.setback.z[rows, cols], window[rows, cols], atol=0.0)
        before = self.outcome.extra["surface_without_guides"].surface[inserted.rows, inserted.cols]
        volume = float(np.sum((before - window)[found.setback.mask])) * self.job.grid.dx * self.job.grid.dy
        self.assertTrue(bool(np.all((before - window)[found.setback.mask] > 0.0)), "bajan")
        self.assertFalse(bool((found.setback.mask & inserted.band).any()), "fuera de la banda")
        self.assertLess(volume, found.cut_m3)
        self.assertGreater(volume, 0.0)
        self.assertEqual(found.setback_m, guided.figures.values["des.pit_guide_setback_m"])

    def test_c_the_fill_is_what_the_check_finds(self) -> None:
        """RF-032-23, RF-032-16: lo que va en terraplén son las celdas de la banda por encima del apoyo más la tolerancia (las del hallazgo):
        en esta corta, ninguna, como sus hallazgos y su cifra."""
        found, guided = self.found, self.guided
        fills = [item for item in guided.findings if item.kind == "ramp_fill"]
        self.assertEqual((found.fill.count, len(fills), found.fill_m3), (0, 0, 0.0))

    def test_d_the_axis_is_labelled_every_fifty_metres(self) -> None:
        """RF-032-23: la rasante, rotulada cada 50 m de eje (de dibujo): el eje de 44 m no lleva ninguna aparte de sus extremos."""
        self.assertLess(self.found.length_m, preview.GUIDE_STATION_M)
        self.assertEqual([mark for mark in self.found.marks if mark.kind == "station"], [])

    def test_e_its_axis_is_not_drawn_twice(self) -> None:
        """RF-032-23: el eje de la rampa por guía va en su pieza, no entre los ejes de las rampas de la 018."""
        self.assertEqual(pit_preview.outcome_parts(self.outcome)["ramps"], ())


class PiecesTest(unittest.TestCase):
    """RF-032-23 (c): las piezas de dibujo, con datos hechos a mano."""

    def test_a_the_dashes_of_the_guide(self) -> None:
        """RF-032-23: la guía discontinua: trazos de ``dash_m`` m y huecos de ``GAP_FRACTION`` de él a lo largo de la poligonal (también por el
        codo), el primero desde su primer vértice; lo trazado es la fracción ``1 / (1 + GAP_FRACTION)`` de la longitud, ± un trazo."""
        line = np.array([[0.0, 0.0], [30.0, 0.0], [30.0, 40.0]])
        dashes = guide_preview.dashes(line, 4.0)
        self.assertEqual(dashes.shape[1:], (2, 2))
        np.testing.assert_allclose(dashes[0, 0], (0.0, 0.0), atol=1e-12)
        drawn = float(np.hypot(*(dashes[:, 1] - dashes[:, 0]).T).sum())
        share = 70.0 / (1.0 + guide_preview.GAP_FRACTION)
        self.assertLessEqual(abs(drawn - share), 4.0 + 1e-9)
        on_line = (np.isclose(dashes[..., 1], 0.0) & (dashes[..., 0] <= 30.0 + 1e-9)) | (np.isclose(dashes[..., 0], 30.0) & (dashes[..., 1] <= 40.0 + 1e-9))
        self.assertTrue(bool(on_line.all()), "los trazos van sobre la guía")
        self.assertEqual(len(guide_preview.dashes(np.array([[0.0, 0.0], [0.0, 0.0]]), 4.0)), 0)

    def test_b_the_marks_every_fifty_metres(self) -> None:
        """RF-032-23: un eje de 120 m de 400 a 412 m lleva la rasante rotulada a 50 y 100 m (los extremos son el arranque y la llegada), con su
        lugar y su cota interpolados."""
        stations = np.array([0.0, 60.0, 120.0])
        points = np.array([[0.0, 0.0], [60.0, 0.0], [60.0, 60.0]])
        z = np.array([400.0, 406.0, 412.0])
        marks = guide_preview.station_marks(stations, points, z)
        self.assertEqual([(mark.kind, mark.station_m) for mark in marks], [("station", 50.0), ("station", 100.0)])
        self.assertEqual([(mark.x, mark.y) for mark in marks], [(50.0, 0.0), (60.0, 40.0)])
        np.testing.assert_allclose([mark.level_m for mark in marks], [405.0, 410.0], atol=1e-12)
        self.assertEqual([mark.z for mark in marks], [mark.level_m for mark in marks])

    def test_c_a_landing_on_the_axis(self) -> None:
        """RF-032-23, RF-032-06: el rellano de 20 a 50 m sobre el eje, a su cota, con los vértices del eje que caen dentro."""
        stations = np.array([0.0, 30.0, 60.0])
        points = np.array([[0.0, 0.0], [30.0, 0.0], [30.0, 30.0]])
        landing = SimpleNamespace(number=1, start_m=20.0, end_m=50.0, length_m=30.0, level_m=402.0, final=False)
        (line,) = guide_preview.landing_lines(stations, points, (landing,))
        np.testing.assert_allclose(line, [[20.0, 0.0, 402.0], [30.0, 0.0, 402.0], [30.0, 20.0, 402.0]], atol=1e-12)

    def test_d_the_island_of_a_switchback(self) -> None:
        """RF-032-23, RF-032-13: la isla de una revuelta es el círculo de su radio interior alrededor de su centro, cerrado y a su cota."""
        ring = guide_preview.circle((10.0, 20.0), 6.0, 400.0)
        np.testing.assert_allclose(ring[0], ring[-1], atol=1e-12)
        np.testing.assert_allclose(np.hypot(ring[:, 0] - 10.0, ring[:, 1] - 20.0), 6.0, atol=1e-9)
        np.testing.assert_allclose(ring[:, 2], 400.0, atol=0.0)

    def test_e_the_hatch_of_some_cells(self) -> None:
        """RF-032-23, UI-31: las rayas de unas celdas, una por celda a su cota (el sombreado de lo retranqueado) o una cruz (la trama del
        terraplén): la forma, no solo el color."""
        mask = np.array([[True, False], [True, True]])
        z = np.where(mask, np.array([[10.0, 0.0], [11.0, 12.0]]), np.nan)
        cells = preview.GuideCells(100.0, 200.0, 2.0, 2.0, mask, z)
        shade = guide_preview.cell_hatch(cells)
        self.assertEqual(shade.shape, (3, 2, 3))
        np.testing.assert_allclose(shade[0], [[100.0, 199.0, 10.0], [102.0, 199.0, 10.0]], atol=1e-12)
        cross = guide_preview.cell_hatch(cells, cross=True)
        self.assertEqual(len(cross), 6)
        self.assertEqual(cells.count, 3)
        self.assertEqual(cells.area_m2, 12.0)
        np.testing.assert_allclose(cells.centres(), [[101.0, 199.0], [101.0, 197.0], [103.0, 197.0]], atol=1e-12)

    def test_f_the_fill_against_the_tolerance(self) -> None:
        """RF-032-23, RF-032-16 (D-8): una celda de la banda va en terraplén si su rasante pasa de su apoyo más la tolerancia; a la tolerancia
        justa, no."""
        grid = grid_mod.Grid(0.0, 4.0, 2.0, 2.0, 2, 2)
        cells = SimpleNamespace(rows=slice(0, 2), cols=slice(0, 2), inside=np.array([[True, True], [True, False]]),
                                level=np.array([[10.0, 10.6], [10.5, 99.0]]))
        support = np.full((2, 2), 10.0)
        found = guide_preview.fill_cells(cells, grid, support, tolerance_m=0.5)
        self.assertEqual(found.mask.tolist(), [[False, True], [False, False]])
        self.assertEqual((found.west, found.north), (0.0, 4.0))
        self.assertAlmostEqual(float(found.z[0, 1]), 10.6, delta=0.0)


class PitPreviewTest(unittest.TestCase):
    """RF-032-23, RF-015-26 (d): la vista previa de la corta lleva sus rampas por guía."""

    def test_a_before_calculating(self) -> None:
        """RF-032-23: antes de calcular, la vista previa de la corta lleva la guía y dice que el eje y lo demás salen al calcular."""
        job = guided_job()
        found = pit_preview._prepared(prepared(job), preview.PitAsk(request=job.request), access.MaskState.CURRENT)
        self.assertTrue(found.drawable)
        (guide,) = found.guides
        self.assertFalse(guide.calculated)
        codes = [notice.code for notice in found.notices]
        self.assertIn("des.preview_pit_guide_before", codes)
        text = dict(found.lines("es"))
        line = next(item for item in text if item.startswith(f"Rampa por guía «{NAME}»"))
        self.assertIn("44,0 m", line)
        self.assertIn("se dibujan al calcular", line)
        english = next(item for item, _alert in found.lines("en") if item.startswith(f"Guided ramp «{NAME}»"))
        self.assertIn("44.0 m", english)

    def test_b_a_guide_outside_is_warned(self) -> None:
        """RF-032-23, RF-032-17: la guía con un trozo fuera del corte admitido lo dice en alerta, con su longitud."""
        job = guided_job()
        rows = int(round((job.grid.north - (gs.ORIGIN[1] + 10.0)) / job.grid.dy))
        allowed = np.ones(job.grid.shape, bool)
        allowed[:rows] = False
        job = pit_model.PitJob(**{**{name: getattr(job, name) for name in job.__dataclass_fields__}, "cut_allowed": allowed})
        found = pit_preview._prepared(prepared(job), preview.PitAsk(request=job.request), access.MaskState.CURRENT)
        alerts = [text for text, alert in found.lines("es") if alert]
        self.assertTrue(any("14,0 m" in text and "fuera" in text for text in alerts), alerts)
        self.assertAlmostEqual(found.guides[0].outside_m, 14.0, delta=1e-9)

    def test_c_after_calculating(self) -> None:
        """RF-032-23: tras calcular, la vista previa lleva la rampa por guía calculada y lo dice (eje, pendiente media, retranqueo, desmonte de
        más y terraplén); su eje no está entre los de la 018 y la cuenta de rampas de la corta sí la incluye."""
        job = guided_job()
        outcome, _texts = gs.computed("a")
        found = pit_preview._prepared(prepared(job), preview.PitAsk(request=job.request, outcome=outcome), access.MaskState.CURRENT)
        (guide,) = found.guides
        self.assertTrue(guide.calculated)
        self.assertEqual(found.ramps, ())
        calculated = next(notice for notice in found.notices if notice.code == "des.preview_pit_calculated")
        self.assertEqual(calculated.values["ramps"], 1)
        line = next(text for text, _alert in found.lines("es") if text.startswith(f"Rampa por guía «{NAME}»"))
        self.assertIn("no se escribe nada", line)
        self.assertIn(f"{guide.length_m:.1f}".replace(".", ","), line)

    def test_d_nothing_is_written(self) -> None:
        """RF-015-26: preparar la vista previa no cambia la capa de la guía ni la corta (lee sus arrays, de solo lectura)."""
        job = guided_job()
        layer = job.guides[0].layer
        before = [np.array(part, copy=True) for parts in layer.parts for ring in parts for part in (ring,)]
        guide_preview.guides_before(job)
        after = [np.asarray(part) for parts in layer.parts for ring in parts for part in (ring,)]
        self.assertTrue(all(np.array_equal(a, b) for a, b in zip(before, after, strict=True)))
        (found,) = guide_preview.guides_before(job)
        self.assertFalse(found.guide.flags.writeable)
        self.assertTrue(math.isclose(float(np.hypot(*np.diff(found.guide, axis=0).T).sum()), 44.0))


if __name__ == "__main__":
    unittest.main()
