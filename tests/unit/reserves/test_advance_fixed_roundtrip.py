# SPDX-License-Identifier: GPL-3.0-or-later
"""Un contorno propuesto, sin editar, vuelto a fijar da el mismo avance (spec 022, T58; HU-022-2; RF-022-14; hallazgo H3-3 del H3 en pantalla; plan 022 A9, H-10; DIFF-022 4).

«Crear avances» escribe en ``res_apx_`` el borde en planta de lo excavado (``advance_layer.contour_row``) y la persona puede volver a fijar ese polígono. Si no lo toca, el avance
fijado tiene que dar **lo mismo** que el calibrado: la posición del frente y lo alcanzado, hasta lo que la rejilla permite (el polígono es de celdas enteras: la posición que sale de él
se aparta de la calibrada como mucho **media celda**). Antes de T58 no: A1 daba 27,3 kt en vez de 100 kt (−72,7 %) por dos motivos que estas pruebas separan:

- **los lados del dominio no son una cresta**: el polígono escrito está recortado al dominio y la distancia con signo medía también hasta sus lados, de modo que la escalera casi no excavaba cerca de ellos;
- **la escalera baja desde la cota de referencia, no desde el suelo**: el borde del polígono es donde la cara **corta el terreno**, a ``(z_ref − suelo)`` por debajo de la cresta, y la escalera se medía como si su cresta
  estuviera en él (con la cota de referencia 10 m por encima del suelo, 3,25 m de más).

El caso es el de ``tests.support.advance_case`` (dominio de 100 × 100 m en una rejilla de 120 m, suelo a 1.100 m y cota de referencia 1.103 m), aquí con celdas de 0,25 m: media celda de posición
queda por debajo del 2 % del objetivo de un periodo.
"""

from __future__ import annotations

import unittest
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support.package import import_geoblender

fronts = import_geoblender("reserves.advance_fronts")
layer = import_geoblender("reserves.advance_layer")
model = import_geoblender("reserves.plan_model")
polygons = import_geoblender("reserves.polygons")

DOMAIN = case_data.rect_phase("A", 10.0, 110.0, 10.0, 110.0)
CELL_M = case_data.STEP_M / 2.0
GRID = case_data.gis_grid.Grid(case_data.ORIGIN_X, case_data.ORIGIN_Y + case_data.SIZE_M, CELL_M, CELL_M, int(case_data.SIZE_M / CELL_M), int(case_data.SIZE_M / CELL_M))


def build(fixed: tuple[Any, ...] = (), **options: Any) -> Any:
    return case_data.make_multi_case([case_data.FrontSpec("f1", (DOMAIN,), 100.0)], tolerance_pct=0.01, fixed=fixed, grid=GRID, **options)


def proposed(case: Any, calibration: Any) -> dict[str, Any]:
    """La capa propuesta que escribiría «Crear»: por periodo, el :class:`~reserves.plan_model.FixedAdvance` de su polígono (lo que leería «Avances por periodo…» de ``res_apx_``)."""
    outcome = model.AdvanceOutcome(calibration.plan, "t", calibration.dates, calibration.results, findings=calibration.findings)
    found = {}
    for index, period in enumerate(case.plan.periods):
        row = layer.contour_row(case.job, calibration, outcome, calibration.coordinates[0], index)
        assert row is not None
        found[period.code] = model.FixedAdvance("f1", period.code, tuple(polygons.Polygon(number, "", tuple(ring[:-1] for ring in rings)) for number, rings in enumerate(row.polygons, start=1)))
    return found


class RoundTripTest(unittest.TestCase):
    """RF-022-14: el contorno propuesto vuelto a fijar reproduce el avance calibrado."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = build()
        cls.calibrated = fronts.calibrate_plan(cls.case.job)
        cls.fixed = proposed(cls.case, cls.calibrated)

    def refix(self, period: str) -> Any:
        """El avance del ``period`` fijado con su contorno propuesto (los demás, calibrados), y el calibrado original."""
        again = fronts.calibrate_plan(build((self.fixed[period],)).job)
        return again.result("f1", period), self.calibrated.result("f1", period)

    def test_the_cause_is_the_stair_not_the_target(self) -> None:
        """El caso parte de una cota de referencia por encima del suelo (la escalera corta el terreno detrás de su cresta) y de un dominio recortado en el polígono."""
        self.assertGreater(case_data.Z_REF, case_data.GROUND + 1.0)
        for period in ("a1", "a2", "a3", "a4"):
            self.assertEqual(len(self.fixed[period].polygons), 1)

    def test_every_period_gives_the_same_position_within_half_a_cell(self) -> None:
        """RF-022-14, H3-3: la posición del frente de un avance fijado con su propio contorno es la calibrada, a media celda (la del borde entre dos centros de celda)."""
        for period in ("a1", "a2", "a3", "a4"):
            with self.subTest(period=period):
                fixed, calibrated = self.refix(period)
                self.assertTrue(fixed.fixed and not calibrated.fixed)
                self.assertAlmostEqual(fixed.position_m, calibrated.position_m, delta=0.5 * CELL_M + 1e-9)

    def test_every_period_reaches_the_same_amount_within_the_grid(self) -> None:
        """RF-022-14, H3-3: lo alcanzado es lo calibrado a media celda de posición, es decir, ``Δ ≤ V'(d)·g/2`` (la pendiente de V, a mano con la cuenta de ``advance_case``: de 6 a 15 kt/m; antes
        de T58, la diferencia con el objetivo iba de −72 % a −85 %)."""
        for period in ("a1", "a2", "a3", "a4"):
            with self.subTest(period=period):
                fixed, calibrated = self.refix(period)
                rate = case_data.WIDTH_M * (case_data.hand_tonnes_per_width(calibrated.position_m + 0.5) - case_data.hand_tonnes_per_width(calibrated.position_m - 0.5))
                self.assertGreater(rate, 2000.0)
                self.assertAlmostEqual(fixed.reached, calibrated.reached, delta=1.05 * rate * 0.5 * CELL_M)
                self.assertLess(abs(fixed.diff_pct), 2.0)

    def test_the_later_periods_are_still_calibrated_against_what_was_dug(self) -> None:
        """D-9: tras fijar A1 con su contorno propuesto, A2 a A4 vuelven a su objetivo acumulado (dentro de la tolerancia) y se apartan de su posición calibrada como mucho una celda."""
        again = fronts.calibrate_plan(build((self.fixed["a1"],)).job)
        for period in ("a2", "a3", "a4"):
            with self.subTest(period=period):
                result, calibrated = again.result("f1", period), self.calibrated.result("f1", period)
                self.assertFalse(result.fixed)
                self.assertAlmostEqual(result.position_m, calibrated.position_m, delta=CELL_M)
                self.assertLess(abs(result.diff_pct), 0.1)

    def test_the_excavation_of_the_refixed_advance_matches_the_calibrated_one(self) -> None:
        """RF-022-14: la superficie de excavación del avance fijado con su contorno es la calibrada: se aparta de ella como mucho lo que mueve la cara medio paso de celda
        (``g/2 · tan α`` = 0,47 m) y solo en la franja de la escalera, no en lados del dominio (antes de T58, hasta 10 m más alta cerca de ellos)."""
        again = fronts.calibrate_plan(build((self.fixed["a1"],)).job)
        dug, wanted = again.excavations[0], self.calibrated.excavations[0]
        self.assertEqual(dug.shape, wanted.shape)
        tan_face = float(np.tan(np.radians(case_data.PROFILE.face_deg)))
        self.assertLessEqual(float(np.abs(dug - wanted).max()), 0.5 * CELL_M * tan_face + 1e-9)
        self.assertGreater(float((wanted - dug).max()) + float((dug - wanted).max()), -1.0)  # las dos del mismo tamaño y finitas
        self.assertTrue(np.isfinite(dug).all())

    def test_the_sides_of_the_domain_are_not_a_crest(self) -> None:
        """H3-3: el polígono de «Crear» está recortado al dominio; la distancia con signo no mide hasta sus lados (que no son el frente): en la fila pegada al lado sur del dominio,
        la excavación del fijado coincide con la de la fila central."""
        again = fronts.calibrate_plan(build((self.fixed["a1"],)).job)
        rows, _cols = again.window
        dug = again.excavations[0]
        centre, side = 60.25, 10.25  # y local en metros: la fila central y la pegada al lado sur
        row_of = {value: index for index, value in enumerate(case_data.cell_centers()[1][:, 0])}
        for y in (centre, side):
            self.assertIn(y, row_of)
        middle, edge = dug[row_of[centre] - rows.start], dug[row_of[side] - rows.start]
        np.testing.assert_allclose(edge, middle, rtol=0.0, atol=1e-6)


if __name__ == "__main__":
    unittest.main()
