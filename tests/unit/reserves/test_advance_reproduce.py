# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que no necesita proyecto de los avances fijados, su recálculo y su reproducción (spec 022, T32; RF-022-14, RF-022-20 y RF-022-25): los ajustes de la operación como JSON exacto, la petición que repiten el recálculo y la reproducción y los avisos de capacidad, que no son de ``res.advances``.

Las clases con proyecto (``RecomputeTest``, ``EveryInputTest``, ``FixTest`` y ``FreezeTest``; ≈ 18 s) pasaron al paso «hito» en la T63 (B-2, DIFF-022g; plan 022 §7.4): están en ``milestone_advance_reproduce.py``, que ``tools/check.py --completo`` ejecuta."""

from __future__ import annotations

import json
import unittest
from typing import Any

import numpy as np

from tests.support.package import import_geoblender

advance_create = import_geoblender("reserves.advance_create")
advance_recompute = import_geoblender("reserves.advance_recompute")
model = import_geoblender("reserves.plan_model")
polygons_mod = import_geoblender("reserves.polygons")
provenance = import_geoblender("reserves.provenance")


class PureTest(unittest.TestCase):
    """RF-022-14, RF-022-25: lo que no necesita proyecto."""

    @staticmethod
    def fixed(front: str, period: str, *rings: list[list[float]]) -> Any:
        return model.FixedAdvance(front, period, (polygons_mod.Polygon(1, "", tuple(np.asarray(ring, dtype=np.float64) for ring in rings)),))

    def test_the_fixed_advances_of_the_settings_are_exact_json(self) -> None:
        """RF-022-14, RF-022-25: un avance fijado a mano viaja en los ajustes de la operación como JSON y vuelve **igual bit a bit** (floats de un contorno de coordenadas UTM con decimales), con su
        hueco; ordenado por frente y periodo del plan, y sin repetir uno que ya estaba."""
        outer = [[500000.123456789, 4400000.987654321], [500060.1, 4400000.0], [500060.1, 4400100.3333333335], [500000.123456789, 4400100.3333333335]]
        hole = [[500020.5, 4400020.5], [500020.5, 4400040.25], [500040.5, 4400040.25]]
        item = self.fixed("f1", "a3", outer, hole)
        saved = advance_recompute.fixed_settings((item,))
        self.assertEqual(json.loads(json.dumps(saved)), saved)
        plan = model.Plan("pl", "Plan", periods=tuple(model.Period(f"a{n}", f"A{n}", "years", years=1.0) for n in range(1, 5)),
                          fronts=(model.Front("f1", "F1", ("A",), "azimuth", 90.0, None, "p", "x", "y", {}),))
        back = advance_recompute.fixed_from_settings({"fixed": saved}, plan)
        self.assertEqual([(entry.front, entry.period) for entry in back], [("f1", "a3")])
        for ring_back, ring in zip(back[0].polygons[0].rings, item.polygons[0].rings, strict=True):
            np.testing.assert_array_equal(ring_back, ring)
        self.assertEqual(advance_recompute.fixed_from_settings({}, plan), ())
        other = model.Plan("pl", "Plan", periods=plan.periods, fronts=(model.Front("f9", "F9", ("A",), "azimuth", 90.0, None, "p", "x", "y", {}),))
        self.assertEqual(advance_recompute.fixed_from_settings({"fixed": saved}, other), (), "un frente que el plan ya no tiene no se aplica")

    def test_the_request_comes_back_from_the_settings_and_refuses_what_is_not_an_advances_operation(self) -> None:
        """RF-022-25: la petición que repiten el recálculo y la reproducción sale de los ajustes (el código del plan, la partición, la partida, la restaurada, el campo del arranque y los contornos con sus
        campos); unos ajustes que no son los de unos avances se rechazan (``ValueError``) nombrando lo que falta."""
        settings = provenance.advances_settings(code="pl01", name="Plan", partition="av01", start="gis_dtm_partida", restored="gis_dtm_restaurada", start_field="frente", contours=None, contour_front_field="frente",
                                                contour_period_field="periodo", magnitude="t", sha256={})
        found = advance_recompute.request_of_settings(settings)
        self.assertEqual((found.plan, found.partition, found.start, found.restored, found.start_field, found.contours), ("pl01", "av01", "gis_dtm_partida", "gis_dtm_restaurada", "frente", None))
        for missing in ("code", "partition", "start"):
            with self.subTest(sin=missing), self.assertRaises(ValueError) as caught:
                advance_recompute.request_of_settings({key: value for key, value in settings.items() if key != missing})
            self.assertIn(missing, str(caught.exception))
        with self.assertRaises(ValueError):
            advance_recompute.request_of_settings(["no", "un", "diccionario"])  # type: ignore[arg-type]

    def test_the_capacity_warnings_depend_on_k_and_are_not_written_by_the_advances(self) -> None:
        """RF-022-20, RF-022-25, P-8, P-12: los avisos de capacidad (``res.advance_capacity_deficit`` y ``res.advance_no_capacity``) dependen de un K, que no es parámetro de ``res.advances``: lo suyo es
        la operación de las toneladas (T33); los hallazgos que escribe ``res.advances`` son solo los que no dependen de un K (y así se pueden reproducir sin él)."""
        self.assertEqual(advance_create.K_FINDINGS, ("res.advance_capacity_deficit", "res.advance_no_capacity"))


if __name__ == "__main__":
    unittest.main()
