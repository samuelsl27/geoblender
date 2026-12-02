# SPDX-License-Identifier: GPL-3.0-or-later
"""La vista previa del plan (fases y avances) en la Vista 3D (spec 022, T38; HU-022-4; RF-022-18, RF-022-19, RF-022-29; plan 022 §5.5; UI-11, UI-12, UI-16, UI-17, UI-31; principio 8; comprobación manual en la T50).

La vista previa (``bl.draw.plan``, como ``bl.draw.pit`` y ``bl.draw.entity``) es un manejador de dibujo **sin objetos ni escritura**: lo que dibuja se prueba en sus lotes (sin ``gpu``:
``docs/trampas.md`` §3), sus nombres y su leyenda. Lo que dibuja lo calcula ``reserves.plan_preview`` (dominio puro: aquí entra a mano, sin proyecto, como los datos de la corta en
``test_pit_preview.py``) y este módulo solo arma los lotes.

- RF-022-18 (a): **antes de calcular** los avances: la línea de arranque de cada frente, la flecha del azimut **con su explicación** («hacia donde avanza la excavación») y el contorno de cada dominio.
- RF-022-18 (b): **tras calcular**: el contorno de cada avance por frente y periodo, **color por periodo y rótulo con su fecha de fin** (UI-31), y los hallazgos en su lugar.
- RF-022-19 (c): las fases: el recinto, las marcas y, tras calcular, las fases y los hallazgos.
- RF-022-29, UI-16 (d): un cálculo rechazado es el aviso y no un dibujo.
- UI-12 (e): la leyenda cabe **en una esquina**: ningún redibujo la deja pasar del centro de la vista, por muchas filas que tenga.
- RF-022-29, UI-11, UI-16, UI-17 (f): activarla pone los manejadores y el temporizador, la construye por pasos y **se quita** con su control (cancelar), al cambiar de proyecto o de versión y al conmutar
  a la interfaz de Blender; no crea nada en la escena.
- Principio 8 (z): desactivar Geoblender con ella activa lo quita todo.
- RNF-022 (g): el coste de preparar el lote de 8 periodos × 2 frentes con contornos de ≈ 2.000 vértices y el de cada redibujo (con ``gpu`` y ``blf`` sustituidos), medidos y anotados.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import statistics
import time
import unittest
from collections.abc import Generator
from contextlib import ExitStack
from dataclasses import replace
from datetime import date
from types import SimpleNamespace
from typing import Any
from unittest import mock

import bpy
import numpy as np

from tests.support import blender_ext
from tests.support.blender_ext import module_name

WEST, SOUTH, GROUND_M = 700_000, 4_400_000, 100
ORIGIN = SimpleNamespace(x0=WEST, y0=SOUTH, z0=GROUND_M)
VERSION = SimpleNamespace(uid="uid-v01", code="V01")
MAX_PUMPS = 2_000
BUILD_BUDGET_S = 1.0
REDRAW_BUDGET_S = 0.005
REGION = (1920.0, 1001.0)
PERIODS = ("a1", "a2", "a3", "a4", "a5", "a6", "a7", "a8")


def _module(name: str) -> Any:
    return importlib.import_module(f"{module_name()}.{name}")


def _no_ground(*_args: Any, **_kwargs: Any) -> Generator[None, None, None]:
    return None
    yield  # noqa: B901 - lo hace un generador


class PlanPreviewTest(unittest.TestCase):
    """La extensión habilitada una vez; la vista previa se prueba con datos de ``reserves.plan_preview`` hechos a mano y la superficie de partida sustituida."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        for name, module in (("plan", "bl.draw.plan"), ("entity", "bl.draw.entity"), ("constraints", "bl.draw.constraints"), ("pp", "reserves.plan_preview"), ("switcher", "bl.ui.switcher"),
                             ("ps", "bl.scene.project_session"), ("scene_versions", "bl.scene.versions"), ("i18n", "core.i18n"), ("design_draw", "bl.draw.design"), ("draw", "bl.draw"),
                             ("phase_views", "bl.scene.phase_views"), ("dh_overlay", "bl.draw.dh_overlay")):
            setattr(cls, name, _module(module))
        cls.plan_labels = _module("reserves.plan_labels")
        cls.addClassCleanup(cls.plan.disable)

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def tearDown(self) -> None:
        if self.plan.enabled():
            self.plan.disable()

    # --- Datos --------------------------------------------------------------------------------

    @staticmethod
    def absolute(x: float, y: float) -> tuple[float, float]:
        return (WEST + x, SOUTH + y)

    def ring(self, x: float, y: float, width: float, height: float) -> np.ndarray:
        return np.array([self.absolute(x, y), self.absolute(x + width, y), self.absolute(x + width, y + height), self.absolute(x, y + height)])

    def front(self, number: int, azimuth: float | None = 90.0) -> Any:
        """Un frente de 100 × 50 m (``number`` 0: al sur; 1: al norte) con su línea de arranque al oeste y su flecha de 25 m."""
        south = 10.0 + 50.0 * number
        start = np.array([self.absolute(10.0, south), self.absolute(10.0, south + 50.0)])
        mid = (WEST + 10.0, SOUTH + south + 25.0)
        return self.pp.PreviewFront(code=f"f{number + 1}", name=f"F{number + 1}", rank=number, mode="azimuth" if azimuth is not None else "distance", azimuth_deg=azimuth, start=start,
                                    arrow_from=mid if azimuth is not None else None, arrow_length_m=25.0, domain=(self.ring(10.0, south, 100.0, 50.0),), phases=(f"P{number + 1}",),
                                    anchor=(WEST + 60.0, SOUTH + south + 25.0))

    def contour(self, front: int, period: int, size: float | None = None) -> Any:
        grown = size if size is not None else 10.0 * (period + 1)
        south = 10.0 + 50.0 * front
        return self.pp.PreviewContour(front=f"f{front + 1}", front_name=f"F{front + 1}", period=PERIODS[period], period_name=f"A{period + 1}", rank=period, start_date=date(2027 + period, 1, 1),
                                      end_date=date(2028 + period, 1, 1), years=1.0, position_m=grown, reached=1000.0 * (period + 1), target=1000.0 * (period + 1), diff_pct=0.0,
                                      magnitude="t", fixed=False, rings=(self.ring(10.0, south, grown, 50.0),), anchor=(WEST + 10.0, SOUTH + south + 50.0))

    def finding(self, place: tuple[float, float] | None, code: str = "res.advance_wall") -> Any:
        return self.pp.PreviewFinding(code=code, text="Avance «a2»: una pared en torno a (x, y) tiene 87,2° de inclinación", severity="warning", place=place, phase="", front="f1", period="a2")

    def advances(self, *, calculated: bool = False, periods: int = 4, fronts: int = 2, findings: tuple[Any, ...] = (), reason: str = "", azimuth: float | None = 90.0) -> Any:
        contours = tuple(self.contour(f, p) for f in range(fronts) for p in range(periods)) if calculated and not reason else ()
        shown = tuple(self.pp.PreviewPeriod(period=PERIODS[p], name=f"A{p + 1}", rank=p, end_date=date(2028 + p, 1, 1)) for p in range(periods)) if contours else ()
        return self.pp.AdvancesPreview(plan="pl01", plan_name="Plan 1", magnitude="t", fronts=tuple(self.front(f, azimuth) for f in range(fronts)), periods=shown, contours=contours,
                                       findings=findings, calculated=calculated, reason=reason)

    def mark(self, name: str, rank: int, kind: str = "polygon") -> Any:
        parts = {"polygon": (self.ring(10.0 + 70.0 * rank, 10.0, 60.0, 60.0),), "point": (np.array([self.absolute(100.0, 100.0)]),),
                 "line": (np.array([self.absolute(20.0, 180.0), self.absolute(180.0, 180.0)]),)}[kind]
        return self.pp.PreviewShape(name=name, kind=kind, rank=rank, priority=rank + 1, parts=parts, counts=True, rest=kind == "point", area_m2=None)

    def phases(self, *, calculated: bool = False, findings: tuple[Any, ...] = ()) -> Any:
        marks = (self.mark("F1", 0), self.mark("F2", 1), self.mark("Resto", 2, "point"))
        shapes = tuple(self.pp.PreviewShape(name=name, kind="polygon", rank=rank, priority=rank + 1, parts=(self.ring(10.0 + 70.0 * rank, 10.0, 60.0, 180.0),), counts=True, rest=False,
                                            area_m2=10_800.0) for rank, name in enumerate(("F1", "F2"))) if calculated else ()
        return self.pp.PhasesPreview(mode="rules", code="fases", enclosure=(self.ring(0.0, 0.0, 200.0, 200.0),), enclosure_area_m2=40_000.0, marks=marks, phases=shapes, findings=findings,
                                     calculated=calculated, name="Fases del este")

    def request(self, ask: Any, *, version: Any = VERSION, language: str = "es") -> Any:
        return self.plan.Request(SimpleNamespace(origin=ORIGIN), None if version is None else version.uid, "" if version is None else version.code, ask, language, ())

    def ask_advances(self) -> Any:
        return self.plan.PlanAsk(advances=SimpleNamespace(version=VERSION, job=object(), surfaces={"start": "terreno"}, warnings=()))

    def ask_phases(self) -> Any:
        return self.plan.PlanAsk(phases=SimpleNamespace(version=VERSION, job=object(), enclosure=()))

    def build(self, found: Any, *, ask: Any = None, **options: Any) -> Any:
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(self.pp, "advances_preview_steps", side_effect=lambda *_a, **_k: self._steps_of(found)))
            stack.enter_context(mock.patch.object(self.pp, "phases_preview", return_value=found))
            stack.enter_context(mock.patch.object(self.constraints, "ground_steps", side_effect=_no_ground))
            work = self.plan.build_steps(self.request(ask or (self.ask_phases() if isinstance(found, self.pp.PhasesPreview) else self.ask_advances()), **options))
            while True:
                try:
                    next(work)
                except StopIteration as done:
                    return done.value

    @staticmethod
    def _steps_of(found: Any) -> Generator[None, None, Any]:
        yield
        return found

    @staticmethod
    def batch(built: Any, key: str) -> Any:
        return next((batch for batch in built.lines.batches if batch.key == key), None)

    @staticmethod
    def local(batch: Any) -> np.ndarray:
        return batch.positions.astype(np.float64) + [ORIGIN.x0, ORIGIN.y0, ORIGIN.z0]

    @staticmethod
    def hexed(color: tuple[float, ...]) -> str:
        return "#{:02x}{:02x}{:02x}".format(*(round(part * 255.0) for part in color[:3]))

    # --- (a) los avances antes de calcular --------------------------------------------------------

    def test_a_before_calculating_it_draws_the_start_lines_the_arrows_and_the_domains(self) -> None:
        """RF-022-18, UI-12 (M3): antes de calcular, un lote por pieza: las dos líneas de arranque (1 tramo cada una), las dos flechas (el asta y las 2 rayas de la punta: 3 tramos cada una) y los dos
        dominios (4 lados cada uno), sin contornos ni hallazgos; la flecha va **del medio del arranque hacia el este** (90°); los nombres dicen el frente y **qué es el azimut** (hacia donde avanza la
        excavación, desde el norte y en sentido horario), y la leyenda lleva una fila con el color de cada pieza."""
        plan = self.plan
        built = self.build(self.advances())
        self.assertEqual([batch.key for batch in built.lines.batches], [plan.DOMAIN, plan.START, plan.ARROW])
        self.assertEqual([self.batch(built, key).segments for key in (plan.START, plan.ARROW, plan.DOMAIN)], [2, 6, 8])
        arrow = self.local(self.batch(built, plan.ARROW))
        np.testing.assert_allclose(arrow[0], (WEST + 10.0, SOUTH + 35.0, GROUND_M), atol=1e-4)  # el asta sale del medio de la línea de arranque
        np.testing.assert_allclose(arrow[1], (WEST + 35.0, SOUTH + 35.0, GROUND_M), atol=1e-4)  # y acaba 25 m al este
        names = [label.text for label in built.lines.labels]
        self.assertIn("«F1»: la excavación avanza hacia 90° (medido desde el norte, en sentido horario)", names)
        self.assertIn("Arranque de «F2»", names)
        self.assertIn("Dominio de «F1»: P1", names)
        legend = [row.text for row in built.lines.legend]
        self.assertEqual(legend[0], "Vista previa de «Plan 1» · V01")
        self.assertIn("Línea de arranque de cada frente", legend)
        self.assertIn("Flecha: hacia donde avanza la excavación (azimut desde el norte, en sentido horario)", legend)
        self.assertIn("Dominio de cada frente", legend)
        self.assertEqual(legend[-1], "A la cota del GeoOrigin")
        self.assertEqual([alert for _text, alert in built.summary], [False])
        self.assertIn("2 frentes", built.summary[0][0])

    def test_a2_a_front_by_distance_has_a_start_and_no_arrow(self) -> None:
        """RF-022-18: un frente por distancia no tiene flecha: sale su arranque y el nombre dice que el avance se mide **por distancia desde él**, no hacia un rumbo."""
        plan = self.plan
        built = self.build(self.advances(azimuth=None))
        self.assertIsNone(self.batch(built, plan.ARROW))
        names = [label.text for label in built.lines.labels]
        self.assertIn("Arranque de «F1»: el avance se mide como distancia por el recinto desde aquí", names)
        self.assertNotIn("Flecha: hacia donde avanza la excavación (azimut desde el norte, en sentido horario)", [row.text for row in built.lines.legend])

    # --- (b) los avances tras calcular ---------------------------------------------------------------

    def test_b_after_calculating_each_contour_has_the_colour_of_its_period_and_its_end_date(self) -> None:
        """RF-022-18, UI-31 (M3): tras calcular, un lote por periodo (su color es el del orden del periodo, **el mismo que el de los objetos ADVANCE de la escena**), con los contornos de los dos frentes
        (4 lados × 2); el **rótulo** de cada contorno lleva el frente, el periodo y su **fecha de fin** (AAAA-MM-DD) y la leyenda, **una fila por periodo con su color y su fecha de fin**: el color
        nunca es la única señal; se conservan las líneas de arranque y las flechas."""
        plan, views = self.plan, self.phase_views
        built = self.build(self.advances(calculated=True))
        keys = [batch.key for batch in built.lines.batches]
        self.assertEqual(keys, [plan.DOMAIN, *[plan.contour_key(rank) for rank in range(4)], plan.START, plan.ARROW])
        self.assertEqual([self.batch(built, plan.contour_key(rank)).segments for rank in range(4)], [8, 8, 8, 8])
        for rank in range(4):
            self.assertEqual(tuple(self.batch(built, plan.contour_key(rank)).color), views.color_of(rank))
        self.assertEqual(len({self.batch(built, plan.contour_key(rank)).color for rank in range(4)}), 4)
        names = [label.text for label in built.lines.labels]
        self.assertIn("«F1» · «A1» · hasta 2028-01-01", names)
        self.assertIn("«F2» · «A4» · hasta 2031-01-01", names)
        rows = {row.text: row.color for row in built.lines.legend}
        for rank in range(4):
            self.assertEqual(rows[f"«A{rank + 1}» · hasta {2028 + rank}-01-01"], self.hexed(views.color_of(rank)))
        self.assertTrue(built.summary[0][0].startswith("Vista previa de «Plan 1» en V01, tal como la dejó «Calcular»"))
        self.i18n.set_language("en")
        english = self.build(self.advances(calculated=True), language="en")
        self.assertIn("«F1» · «A1» · until 2028-01-01", [label.text for label in english.lines.labels])
        self.assertIn("«A1» · until 2028-01-01", [row.text for row in english.lines.legend])

    def test_b2_the_findings_are_drawn_in_their_place_with_their_text(self) -> None:
        """RF-022-18, RF-022-19, UI-09: cada hallazgo con lugar es una cruz (2 rayas) en su sitio y su texto (el del cálculo, con objeto y valor) junto a ella; el que no tiene lugar no se dibuja pero
        cuenta en el resumen; la leyenda dice cuántos hay."""
        plan = self.plan
        found = self.advances(calculated=True, findings=(self.finding(self.absolute(40.0, 30.0)), self.finding(None, "res.advance_no_restored")))
        built = self.build(found)
        self.assertEqual(self.batch(built, plan.FINDING).segments, 2)  # una sola cruz (la del hallazgo con lugar): dos rayas
        crosses = self.local(self.batch(built, plan.FINDING))
        np.testing.assert_allclose(crosses.mean(axis=0)[:2], (WEST + 40.0, SOUTH + 30.0), atol=1e-4)
        names = [label.text for label in built.lines.labels]
        self.assertIn(self.plan_labels.bounded("Avance «a2»: una pared en torno a (x, y) tiene 87,2° de inclinación"), names)
        self.assertIn("Hallazgos (2)", [row.text for row in built.lines.legend])
        self.assertTrue(any("2 hallazgos" in text for text, _alert in built.summary))

    def test_b3_the_label_of_a_finding_is_short_and_the_detail_stays_in_the_findings_window(self) -> None:
        """RF-022-18, RF-022-19, UI-28 (H3-4): el rótulo de un hallazgo en la vista previa (el del H3 era una línea de más de 600 px que cruzaba la vista) mide como mucho
        ``plan_labels.MAX_LABEL_CHARS`` caracteres, en una línea, y acaba en «…» si se cortó; el texto completo sigue en el hallazgo (la ventana de hallazgos y el resumen lo usan). Los demás nombres
        (la flecha con su explicación, el frente y su fecha) no cambian."""
        long_text = "Avance «A1»: una pared en torno a 700 011,00, 4 400 109,00 tiene 87,2° de inclinación, más que la cara de su perfil más la tolerancia de cara del proyecto"
        place = self.absolute(40.0, 30.0)
        for found in (self.advances(calculated=True, findings=(replace(self.finding(place), text=long_text),)),
                      self.phases(calculated=True, findings=(replace(self.finding(place, "res.phase_unassigned"), text=long_text),))):
            built = self.build(found)
            finding_labels = [label for label in built.lines.labels if label.color == self.plan.FINDING_COLOR]
            self.assertEqual(len(finding_labels), 1)
            shown = finding_labels[0].text
            self.assertLessEqual(len(shown), self.plan_labels.MAX_LABEL_CHARS)
            self.assertTrue(shown.endswith("…"))
            self.assertTrue(long_text.startswith(shown[:-1]))
            self.assertNotIn("\n", shown)
            self.assertEqual(found.findings[0].text, long_text, "el hallazgo conserva su texto entero")
            self.assertLessEqual(7.0 * len(shown), 400.0, "unos 340 px a la escala 1,0 con 7 px por carácter: no cruza la vista")
        built = self.build(self.advances(calculated=True))
        self.assertIn("«F1»: la excavación avanza hacia 90° (medido desde el norte, en sentido horario)", [label.text for label in built.lines.labels], "la explicación del azimut no se acorta")

    # --- (c) las fases ---------------------------------------------------------------------------------

    def test_c_the_phases_the_enclosure_the_marks_and_after_calculating_the_phases_and_the_findings(self) -> None:
        """RF-022-19, UI-31: antes de calcular salen el recinto (4 lados) y cada marca con el color de su orden (los dos polígonos, 4 lados cada uno, y el punto del «resto», una cruz) con su
        nombre y su orden; tras calcular, también cada fase (con el mismo color que su marca y su área) y los hallazgos en su lugar."""
        plan, views = self.plan, self.phase_views
        before = self.build(self.phases())
        self.assertEqual([batch.key for batch in before.lines.batches], [plan.ENCLOSURE, plan.mark_key(0), plan.mark_key(1), plan.mark_key(2)])
        self.assertEqual([batch.segments for batch in before.lines.batches], [4, 4, 4, 2])
        self.assertEqual([batch.key for batch in before.lines.batches if batch.key != plan.ENCLOSURE and tuple(batch.color) == views.color_of(0)], [plan.mark_key(0)])
        names = [label.text for label in before.lines.labels]
        self.assertIn("«F1» · orden 1", names)
        self.assertIn("«Resto» · orden 3 · es el resto", names)
        legend = [row.text for row in before.lines.legend]
        self.assertIn(f"Recinto de las fases ({self.i18n.format_number(40_000.0, 0)} m²)", legend)
        place = self.absolute(100.0, 100.0)
        after = self.build(self.phases(calculated=True, findings=(self.pp.PreviewFinding(code="res.phase_unassigned", text="12,0 m² del recinto en torno a (100, 100) no son de ninguna fase",
                                                                                          severity="error", place=place, phase="", front="", period=""),)))
        keys = [batch.key for batch in after.lines.batches]
        self.assertEqual(keys, [plan.ENCLOSURE, plan.mark_key(0), plan.mark_key(1), plan.mark_key(2), plan.phase_key(0), plan.phase_key(1), plan.FINDING])
        self.assertEqual(tuple(self.batch(after, plan.phase_key(1)).color), views.color_of(1))
        self.assertIn(f"«F2» · {self.i18n.format_number(10_800.0, 0)} m²", [label.text for label in after.lines.labels])
        self.assertTrue(after.summary[0][0].startswith("Vista previa de las fases «Fases del este» en V01, tal como las dejó «Calcular»"))
        self.assertTrue(any(alert for _text, alert in after.summary), "un hallazgo que impide crear sale en alerta")

    # --- (d) lo rechazado ---------------------------------------------------------------------------

    def test_c2_the_name_of_a_phase_is_written_inside_the_phase_even_if_it_is_not_convex(self) -> None:
        """RF-022-19, UI-31 (H3-4): el nombre de cada fase calculada se escribe en un punto **de dentro de la fase** (``plan_labels.interior_point``), no en la media de sus vértices: con una fase en «U»
        o en «L» y otra con un hueco (la media de sus vértices cae en la boca o en el hueco), el rótulo cae dentro de su anillo exterior y fuera de su hueco."""
        shape_u = np.array([self.absolute(*point) for point in ((0, 0), (90, 0), (90, 100), (60, 100), (60, 30), (30, 30), (30, 100), (0, 100))])
        outer = self.ring(200.0, 0.0, 100.0, 100.0)
        hole = self.ring(230.0, 30.0, 40.0, 40.0)
        shapes = (self.pp.PreviewShape(name="U", kind="polygon", rank=0, priority=1, parts=(shape_u,), counts=True, rest=False, area_m2=1.0),
                  self.pp.PreviewShape(name="Anillo", kind="polygon", rank=1, priority=2, parts=(outer, hole), counts=True, rest=False, area_m2=1.0))
        found = replace(self.phases(calculated=True), phases=shapes)
        built = self.build(found)
        labels = {label.text.split(" · ")[0]: label for label in built.lines.labels if label.text.startswith(("«U»", "«Anillo»"))}
        self.assertEqual(set(labels), {"«U»", "«Anillo»"})
        for name, rings in (("«U»", [shape_u]), ("«Anillo»", [outer, hole])):
            x, y, _z = labels[name].xyz
            point = (x + WEST, y + SOUTH)
            with self.subTest(phase=name):
                self.assertTrue(self.inside(point, rings), f"{point} no está dentro de la fase")
        mean = shape_u.mean(axis=0)
        self.assertFalse(self.inside((float(mean[0]), float(mean[1])), [shape_u]), "control positivo: la media de los vértices de la «U» está fuera")

    @staticmethod
    def inside(point: tuple[float, float], rings: list[np.ndarray]) -> bool:
        x, y = point
        crossings = 0
        for each in rings:
            for (x1, y1), (x2, y2) in zip(each, np.roll(each, -1, axis=0), strict=True):
                if ((x1 <= x < x2) or (x2 <= x < x1)) and y1 + (x - x1) / (x2 - x1) * (y2 - y1) > y:
                    crossings += 1
        return crossings % 2 == 1

    def test_d_what_calculating_refused_is_the_warning_next_to_what_is_drawn_and_no_contour(self) -> None:
        """RF-022-29, UI-09: un cálculo rechazado (sin resultado) no dibuja contornos y dice **por qué** en el resumen, en alerta; el arranque, la flecha y el dominio siguen a la vista."""
        plan = self.plan
        built = self.build(self.advances(calculated=True, reason="El frente «F1» no llega a su objetivo"))
        self.assertEqual([batch.key for batch in built.lines.batches], [plan.DOMAIN, plan.START, plan.ARROW])
        self.assertIn(("El frente «F1» no llega a su objetivo", True), built.summary)

    def test_d2_without_the_version_it_only_says_so(self) -> None:
        """UI-13: sin versión activa no hay con qué dibujar ni leer: solo lo dice, sin lotes."""
        built = self.build(self.advances(), version=None)
        self.assertEqual((built.lines.batches, built.lines.labels), ((), ()))
        self.assertTrue(built.summary[0][1])

    def test_d3_a_preview_is_of_one_thing(self) -> None:
        """Una vista previa es de una sola cosa: ni ninguna ni las dos a la vez son un error del programa; el cálculo se da con lo que prepara."""
        plan = self.plan
        self.assertEqual(self.ask_advances().kind, "advances")
        self.assertEqual(self.ask_phases().kind, "phases")
        for bad in ({}, {"advances": object(), "phases": object()}):
            with self.subTest(bad=sorted(bad)), self.assertRaises(ValueError):
                plan.PlanAsk(**bad)

    # --- (e) UI-12: la leyenda en su esquina -------------------------------------------------------------

    def test_e_the_legend_fits_in_its_corner_and_never_reaches_the_centre_of_the_view(self) -> None:
        """UI-12 (M3): con 30 filas, la leyenda se corta para que su borde alto quede **por debajo del centro de la vista** a las tres escalas efectivas (1,0, 1,25 y 1,5556) y acaba con una fila
        «… y N más»; el título se conserva; con pocas filas no se toca. La leyenda se dibuja abajo a la derecha (``bl.draw.constraints``) y el resumen arriba a la izquierda, sin tapar el centro."""
        plan, overlay = self.plan, self.dh_overlay
        rows = tuple(overlay.LegendRow(f"Fila {number}", "#8cd3ff") for number in range(30))
        rows = (overlay.LegendRow("Título"), *rows)
        for scale in (1.0, 1.25, 1.5556):
            with self.subTest(scale=scale):
                fitted = plan.fit_legend(rows, REGION, scale)
                self.assertLess(len(fitted), len(rows))
                self.assertEqual(fitted[0].text, "Título")
                self.assertTrue(fitted[-1].text.startswith("… y "), fitted[-1].text)
                height = (overlay.MARGIN_PX + len(fitted) * overlay.ROW_PX + overlay.PAD_PX) * scale  # el borde alto del fondo de la leyenda, desde abajo
                self.assertLessEqual(height, REGION[1] / 2.0 + 1e-9, "el borde alto de la leyenda queda por debajo del centro")
                self.assertGreaterEqual(len(fitted), 4, "cabe algo más que el título y el aviso")
        few = rows[:5]
        self.assertIs(plan.fit_legend(few, REGION, 1.0), few)

    def test_e2_eight_periods_and_two_fronts_fit_without_cutting_anything(self) -> None:
        """UI-12, UI-31: con 8 periodos × 2 frentes la leyenda lleva una fila por periodo (con su fecha de fin) y **no se corta** a 1,0 ni a 1,5556 en 1920 × 1001 (cabe en su esquina)."""
        built = self.build(self.advances(calculated=True, periods=8))
        for scale in (1.0, 1.5556):
            fitted = self.plan.fit_legend(built.lines.legend, REGION, scale)
            self.assertEqual(len(fitted), len(built.lines.legend), f"a {scale} se cortaría la leyenda de 8 periodos: {len(built.lines.legend)} filas")

    # --- (f) activar y quitar --------------------------------------------------------------------------

    def pump(self) -> Any:
        for _ in range(MAX_PUMPS):
            if self.plan.tick() is None:
                return self.plan.built()
        self.fail("la construcción no acaba")

    def patched(self, found: Any) -> ExitStack:
        stack = ExitStack()
        stack.enter_context(mock.patch.object(self.ps, "current", return_value=SimpleNamespace(origin=ORIGIN)))
        stack.enter_context(mock.patch.object(self.scene_versions, "active", return_value=VERSION))
        stack.enter_context(mock.patch.object(self.pp, "advances_preview_steps", side_effect=lambda *_a, **_k: self._steps_of(found)))
        stack.enter_context(mock.patch.object(self.pp, "phases_preview", return_value=found))
        stack.enter_context(mock.patch.object(self.constraints, "ground_steps", side_effect=_no_ground))
        return stack

    def test_f_it_is_registered_built_by_steps_and_removed_by_every_way_out(self) -> None:
        """RF-022-29, UI-11, UI-16, UI-17 (M3): ``enable`` pone los manejadores de dibujo y el temporizador y la construye por pasos (``tick``); se quita **con su control** (cancelar, cerrar el
        diálogo), **al cambiar de proyecto**, **al cambiar de versión** y **al conmutar a la interfaz de Blender** (volver no la pone sola); lo que se construía a mitad se cierra y el temporizador
        se detiene; no crea ningún objeto en la escena."""
        plan, switcher = self.plan, self.switcher
        before_fingerprint = blender_ext.state_fingerprint()
        scene = (len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.curves), len(bpy.data.collections))
        found = self.advances(calculated=True)
        with self.patched(found):
            plan.enable(self.ask_advances())
            self.assertTrue(plan.enabled() and plan.drawing() and plan.building())
            self.assertTrue(bpy.app.timers.is_registered(plan.tick))
            self.assertEqual(plan.ask().kind, "advances")
            built = self.pump()
            self.assertIs(plan.preview(), found)
            self.assertFalse(plan.building())
            self.assertEqual(len(built.lines.batches), 7)
            plan.replace(self.ask_phases())  # el diálogo cambia lo que se prepara: se rehace
            self.assertTrue(plan.building())
            plan.disable()  # cancelar a mitad: lo que se construía se cierra y el temporizador se va
            self.assertFalse(plan.enabled() or plan.drawing() or plan.building())
            self.assertIsNone(plan.built())
            self.assertFalse(bpy.app.timers.is_registered(plan.tick))
            self.assertNotIn(plan.disable, switcher.blender_hooks())
            plan.enable(self.ask_advances())  # conmutar a la interfaz de Blender: ida y vuelta
            self.pump()
            window = bpy.context.window_manager.windows[0]
            self.addCleanup(switcher.forget)
            with mock.patch.object(switcher, "_marked", return_value={window.workspace.name}):
                self.assertTrue(switcher.toggle(window, "BLENDER").workspace)
            self.assertFalse(plan.enabled() or plan.drawing() or plan.building())
            other_space = next(space.name for space in bpy.data.workspaces if space.name != window.workspace.name)
            with mock.patch.object(switcher, "_marked", return_value={other_space}):
                self.assertEqual(switcher.toggle(window, "GEOBLENDER").workspace, other_space)
            self.assertFalse(plan.enabled(), "volver no la pone sola")
            plan.enable(self.ask_advances())  # cerrar el proyecto
            self.pump()
            plan.on_project_changed(None)
            self.assertFalse(plan.enabled() or plan.drawing())
            plan.enable(self.ask_advances())  # abrir otro proyecto
            plan.on_project_changed(SimpleNamespace(origin=ORIGIN))
            self.assertFalse(plan.enabled() or plan.drawing())
            plan.enable(self.ask_advances())  # cambiar de versión
            self.pump()
            with mock.patch.object(self.scene_versions, "active", return_value=SimpleNamespace(uid="uid-v02", code="V02")):
                plan.on_version_changed()
            self.assertFalse(plan.enabled() or plan.drawing() or plan.building())
        diff = blender_ext.fingerprint_diff(before_fingerprint, blender_ext.state_fingerprint())
        mine = [line for line in diff if line.startswith(("draw_handlers", "handlers", "timers")) and "switcher" not in line]
        self.assertEqual(mine, [], diff)
        self.assertEqual((len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.curves), len(bpy.data.collections)), scene, "no crea nada en la escena")

    @staticmethod
    def fake_view() -> Any:
        """Una Vista 3D de mentira (la de ``blender -b`` no tiene región): lo que lee y escribe ``bl.ui.views.frame_box``."""
        import mathutils

        rv3d = SimpleNamespace(view_location=mathutils.Vector((10.0, 20.0, 30.0)), view_distance=77.0, view_perspective="PERSP")
        space = SimpleNamespace(lens=50.0, clip_start=0.5, clip_end=2000.0)
        area = SimpleNamespace(tag_redraw=lambda: None, type="VIEW_3D")
        return SimpleNamespace(window=object(), area=area, region=SimpleNamespace(width=1920, height=1001), rv3d=rv3d, space=space)

    def test_h_activating_the_preview_frames_the_view_once_on_what_it_draws_and_gives_it_back_on_cancelling(self) -> None:
        """RF-022-18, RF-022-19, UI-11, UI-12, UI-16 (M-2): con la vista previa de «Definir fases…» abierta desde un diálogo modal la persona no puede acercar la vista y no veía nada del recinto ni de las
        marcas; al activarla, la Vista 3D se **encuadra una vez** en lo que dibuja (la caja del recinto y las marcas, en locales respecto al GeoOrigin) cuando acaba de construirse; rehacerla al cambiar
        un campo **no vuelve a encuadrar**; y al quitarla (cancelar, Esc, crear) la vista **vuelve a como estaba**, salvo que la persona la haya movido entretanto (no se le deshace su gesto)."""
        views_ui = _module("bl.ui.views")
        found = self.phases()
        view = self.fake_view()
        before = (tuple(view.rv3d.view_location), view.rv3d.view_distance, view.space.clip_start, view.space.clip_end)
        with self.patched(found), mock.patch.object(views_ui, "target_view3d", return_value=view):
            self.plan.enable(self.ask_phases())
            self.assertEqual(tuple(view.rv3d.view_location), before[0], "hasta que acaba de construirse, la vista no se mueve")
            self.pump()
            location = tuple(float(c) for c in view.rv3d.view_location)  # el recinto de ``phases()``: 200 × 200 m desde (WEST, SOUTH) = el origen: su centro es (100, 100) en locales
            self.assertAlmostEqual(location[0], 100.0, delta=1e-3)
            self.assertAlmostEqual(location[1], 100.0, delta=1e-3)
            self.assertNotEqual(view.rv3d.view_distance, 77.0, "se acercó a lo dibujado")
            self.assertGreater(view.rv3d.view_distance, 0.0)
            applied = (tuple(view.rv3d.view_location), view.rv3d.view_distance)
            self.plan.replace(self.ask_phases())  # un campo del diálogo cambió: se rehace
            self.pump()
            self.assertEqual((tuple(view.rv3d.view_location), view.rv3d.view_distance), applied, "una sola vez")
            self.plan.disable()
            self.assertEqual((tuple(view.rv3d.view_location), view.rv3d.view_distance, view.space.clip_start, view.space.clip_end), before, "cancelar deja la vista como estaba")
            self.plan.enable(self.ask_phases())
            self.pump()
            view.rv3d.view_location = type(view.rv3d.view_location)((1.0, 2.0, 3.0))  # la persona orbita o se desplaza
            self.plan.disable()
            self.assertEqual(tuple(view.rv3d.view_location), (1.0, 2.0, 3.0), "lo que la persona movió, no se le deshace")

    def test_h2_without_a_view_or_a_box_activating_the_preview_changes_nothing(self) -> None:
        """RF-022-18, UI-12 (M-2): sin Vista 3D (un guion, ``blender -b``) o con una vista previa sin nada que dibujar, activarla no cambia ninguna vista ni da error."""
        views_ui = _module("bl.ui.views")
        view = self.fake_view()
        with self.patched(self.phases()), mock.patch.object(views_ui, "target_view3d", return_value=None), mock.patch.object(views_ui, "frame_box") as frame:
            self.plan.enable(self.ask_phases())
            self.pump()
            self.plan.disable()
        frame.assert_not_called()
        empty = self.pp.PhasesPreview(mode="rules", code="fases", enclosure=(), enclosure_area_m2=None, marks=(), phases=(), findings=(), calculated=False, name="")
        with self.patched(empty), mock.patch.object(views_ui, "target_view3d", return_value=view), mock.patch.object(views_ui, "frame_box") as frame:
            self.plan.enable(self.ask_phases())
            self.pump()
            self.plan.disable()
        frame.assert_not_called()

    def test_f2_it_takes_the_summary_of_the_other_previews_and_asks_for_a_project(self) -> None:
        """Comparte el resumen de la vista con las de diseño: activarla quita la de una entidad; sin proyecto abierto es un error del programa."""
        plan, entity = self.plan, self.entity
        with self.patched(self.advances()):
            with mock.patch.object(self.ps, "current", return_value=None), self.assertRaises(RuntimeError):
                plan.enable(self.ask_advances())
            with mock.patch.object(entity, "disable") as off:
                plan.enable(self.ask_advances())
            off.assert_called_once_with()

    def test_f3_a_failure_while_building_says_so_and_removes_it(self) -> None:
        """UI-09, UI-11: si falla un paso (la versión ya no está…) avisa con el motivo y la quita; nunca una traza por fotograma."""
        plan = self.plan

        def broken(*_args: Any, **_kwargs: Any) -> Any:
            raise OSError("el disco se ha ido")
            yield  # noqa: B901
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(self.ps, "current", return_value=SimpleNamespace(origin=ORIGIN)))
            stack.enter_context(mock.patch.object(self.scene_versions, "active", return_value=VERSION))
            stack.enter_context(mock.patch.object(self.pp, "advances_preview_steps", side_effect=broken))
            stack.enter_context(mock.patch.object(self.constraints, "ground_steps", side_effect=_no_ground))
            told = stack.enter_context(mock.patch.object(self.ps, "notify"))
            plan.enable(self.ask_advances())
            self.pump()
        self.assertFalse(plan.enabled())
        self.assertTrue(told.called)
        self.assertIn("la vista previa del plan", told.call_args.args[0].lower())

    def test_z_disabling_geoblender_with_the_preview_on_leaves_nothing(self) -> None:
        """Principio 8: con la vista previa del plan activa, desactivar Geoblender quita los manejadores, los ganchos, el temporizador y los lotes (``bl.draw.unregister`` la quita aunque su módulo se
        importara al usarla)."""
        plan = self.plan
        self.assertEqual(self.draw.PLAN_MODULE, f"{self.draw.__name__}.plan")
        with self.patched(self.advances(calculated=True)):
            plan.enable(self.ask_advances())
            self.assertTrue(plan.drawing())
            blender_ext.release()
        self.assertFalse(plan.enabled() or plan.drawing() or plan.building())
        self.assertIsNone(plan.built())
        self.assertEqual(blender_ext.fingerprint_diff(blender_ext.session_baseline(), blender_ext.state_fingerprint()), [])

    # --- (g) el coste ---------------------------------------------------------------------------------

    @staticmethod
    def rough(center: tuple[float, float], radius: float, vertices: int, seed: int) -> np.ndarray:
        angle = 2.0 * np.pi * np.arange(vertices) / vertices
        wobble = np.random.default_rng(seed).uniform(-0.15, 0.15, vertices)
        return np.column_stack([center[0] + (radius + wobble) * np.cos(angle), center[1] + (radius + wobble) * np.sin(angle)])

    def big(self) -> Any:
        """8 periodos × 2 frentes con un contorno de 2.000 vértices cada uno (16 contornos, 32.000 vértices) y 2 hallazgos."""
        contours = []
        for front in range(2):
            for period in range(8):
                ring = self.rough((WEST + 300.0 + 700.0 * front, SOUTH + 400.0), 80.0 + 20.0 * period, 2000, 10 * front + period)
                contours.append(replace(self.contour(front, period), rings=(ring,), anchor=(float(ring[0, 0]), float(ring[0, 1]))))
        shown = tuple(self.pp.PreviewPeriod(period=PERIODS[p], name=f"A{p + 1}", rank=p, end_date=date(2028 + p, 1, 1)) for p in range(8))
        found = self.pp.AdvancesPreview(plan="pl01", plan_name="Plan 1", magnitude="t", fronts=(self.front(0), self.front(1)), periods=shown, contours=tuple(contours),
                                        findings=(self.finding(self.absolute(40.0, 30.0)), self.finding(self.absolute(900.0, 500.0))), calculated=True, reason="")
        return found

    def test_g_the_cost_of_preparing_the_batch_and_of_each_redraw(self) -> None:
        """RF-022-29, UI-10, UI-12 (M3): preparar el lote de 8 periodos × 2 frentes con contornos de 2.000 vértices (32.000 tramos y 20 nombres) ≤ 1 s (mediana de 5; los pasos del temporizador con 5 ms
        de espera cada uno) con ningún paso de más de 0,05 s, y cada redibujo (los nombres colocados sobre la pantalla, la leyenda y los lotes, con ``gpu`` sustituido: solo el Python de Geoblender; la GPU
        de verdad es de la comprobación manual) ≤ 5 ms (mediana y percentil 95); las cifras se anotan en la salida."""
        found = self.big()
        walls, longest, built = [], [], None
        for _ in range(6):  # la primera, en frío, no cuenta para la mediana
            started, worst, ticks = time.perf_counter(), 0.0, 0
            with ExitStack() as stack:
                stack.enter_context(mock.patch.object(self.pp, "advances_preview_steps", side_effect=lambda *_a, **_k: self._steps_of(found)))
                stack.enter_context(mock.patch.object(self.constraints, "ground_steps", side_effect=_no_ground))
                work = self.plan.build_steps(self.request(self.ask_advances()))
                while True:
                    mark = time.perf_counter()
                    try:
                        next(work)
                        ticks += 1
                    except StopIteration as done:
                        built = done.value
                        break
                    worst = max(worst, time.perf_counter() - mark)
            walls.append(time.perf_counter() - started + 0.005 * ticks)
            longest.append(worst)
        cold, walls, longest = walls[0], walls[1:], longest[1:]
        wall = statistics.median(walls)
        segments = sum(batch.segments for batch in built.lines.batches)
        self.assertGreaterEqual(segments, 16 * 2000)
        print(f"\nRNF-022 (vista previa del plan): preparar el lote de 8 periodos × 2 frentes con contornos de 2.000 vértices ({len(built.lines.batches)} lotes, {segments} segmentos, "
              f"{len(built.lines.labels)} nombres): mediana de 5 {wall:.3f} s (la peor {max(walls):.3f} s; en frío {cold:.3f} s); el paso más largo {max(longest) * 1000:.3f} ms frente a 1 s y 50 ms")
        self.assertLessEqual(wall, BUILD_BUDGET_S)
        self.assertLessEqual(max(longest), 0.05 * 2.0, "ningún paso de más de 0,05 s (con el margen de la carga ajena)")
        from mathutils import Matrix

        gpu = mock.MagicMock()
        gpu.state.depth_test_get.return_value = "NONE"
        half = 900.0
        sx, sy = 1.0 / half, REGION[0] / (REGION[1] * half)
        matrix = np.array([[sx, 0.0, 0.0, -500.0 * sx], [0.0, sy, 0.0, -400.0 * sy], [0.0, 0.0, -0.001, 0.0], [0.0, 0.0, 0.0, 1.0]])
        view = {"view_matrix": Matrix.Identity(4), "projection_matrix": Matrix.Identity(4), "perspective": True, "view_distance": 100.0, "viewport_size": REGION, "pixel_size": 1.0}
        redraws, items = [], []
        with mock.patch.object(self.constraints, "gpu", gpu), mock.patch.object(self.constraints, "batch_for_shader") as lots:
            for index in range(120):
                started = time.perf_counter()
                drawn = self.constraints.draw_lines(built.lines, **view)
                fitted = replace(built, lines=replace(built.lines, legend=self.plan.fit_legend(built.lines.legend, REGION, 1.0)))
                items = self.design_draw.screen_items(fitted, matrix, REGION, measure=lambda text: 8.0 * len(text), scale=1.0)
                if index >= 20:
                    redraws.append(time.perf_counter() - started)
            self.assertEqual((drawn, lots.call_count), (len(built.lines.batches),) * 2)
        percentile = sorted(redraws)[int(0.95 * len(redraws))]
        print(f"RNF-022 (vista previa del plan): cada redibujo ({len(built.lines.batches)} lotes, {len(items)} elementos en pantalla; región de 1.920 × 1.001 px): mediana "
              f"{statistics.median(redraws) * 1000:.3f} ms, p95 {percentile * 1000:.3f} ms, la peor {max(redraws) * 1000:.3f} ms frente a 5 ms")
        self.assertGreaterEqual(len(items), 5, "el redibujo no coloca ningún elemento en pantalla: no mide nada")
        self.assertLessEqual(statistics.median(redraws), REDRAW_BUDGET_S)
        self.assertLessEqual(percentile, REDRAW_BUDGET_S)


if __name__ == "__main__":
    unittest.main()
