# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco de las fases y los avances, con datos sintéticos e inventados y sin el banco (spec 022, T47; CE-022-07; RF-022-01, RF-022-06 a 09; D-15, D-16).

``tests/banco/a/test_plan_stages.py`` solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``). Aquí, en el «verde», se comprueba que se omite sin la variable (con la
orden que la activa) y sin la documentación privada de sus cifras (con su motivo), que lee ese fichero, y **su montaje** con datos **sintéticos e inventados** (ni sus cifras, ni sus claves ni
sus nombres son de un proyecto; :data:`EXPECTED_TABLE`, :data:`LAYOUT_TABLE` y :data:`REST_TABLE`): las fases como marcas (la que no es una numeración, la que cuenta, un polígono por fase), la
partición con su recinto (Σ áreas, una sola superficie por fase en la tabla, la capa y el CSV, vértices compartidos con un solo número), el plan con sus periodos y su frente, sus objetivos y la
tolerancia de D-16 (:func:`outside`), la lectura de las cifras de la referencia y la detección de lo que el banco no trae (superficies de unidades que Geoblender no lee, líneas de arranque).

El caso inventado, a mano: cuatro tramos por duración de 4, 3, 4 y 5 años a 45.000 t/año vendibles (recuperación 0,6: 75.000 t/año de útil in situ), con un solo frente. Los objetivos son
180.000, 135.000, 180.000 y 225.000 t (acumulados 180.000 / 315.000 / 495.000 / 720.000). La referencia consigue por tramo 180.720, 134.000, 179.550 y 226.800 t (acumulados 180.720 / 314.720 /
494.270 / 721.070): por tramo suelto queda a +0,400 %, −0,741 %, −0,250 % y +0,800 % de su objetivo (el 2 y el 4 se salen de ±0,5 %); los acumulados del objetivo frente a los de la referencia,
a −0,398 %, +0,089 %, +0,148 % y −0,148 % (todo dentro de ±0,5 %), y los acumulados de la referencia frente al objetivo, a +0,400 %, −0,207 %, −0,406 % y +0,476 % del objetivo del periodo
(dentro del 0,5 % de la calibración). Un segundo caso (:data:`REST_TABLE`) prueba un plan cuyo último periodo es «el resto».
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import math
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tests.banco.a import test_plan_stages as bank
from tests.support import bank_figures, docs, resources
from tests.support import quarry_fixtures as qfx
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
geotiff = import_geoblender("gis.geotiff")
vector = import_geoblender("gis.vector")

BASE = np.array([391_000.0, 4_573_000.0])

EXPECTED_TABLE = {
    "etapas": [
        {"codigo": "t1", "nombre": "Tramo 1 (años 1 a 4)", "anios": 4, "vendible_t": 180_720},
        {"codigo": "t2", "nombre": "Tramo 2 (años 5 a 7)", "anios": 3, "vendible_t": 134_000},
        {"codigo": "t3", "nombre": "Tramo 3 (años 8 a 11)", "anios": 4, "vendible_t": 179_550},
        {"codigo": "t4", "nombre": "Tramo 4 (años 12 a 16)", "anios": 5, "vendible_t": 226_800},
    ],
    "recuperacion": 0.6,
    "produccion_vendible_t_anio": 45_000,
    "reparto_frente_pct": 100,
    "retraso_restauracion_m": 40,
    "angulo_transicion_deg": 36,
    "area_minima_m2": 1_200,
    "simplificacion_m": 1.4,
    "restaurada_etapa_1_ha": 2.35,
    "inicio": "2029-09-15",
}
"""Las cifras **inventadas** de la referencia sintética (véase el módulo)."""
REST_TABLE = {
    "etapas": [
        {"codigo": "u1", "nombre": "Parte 1", "anios": 2, "vendible_t": 40_100},
        {"codigo": "u2", "nombre": "Parte 2", "anios": 3, "vendible_t": 59_900},
        {"codigo": "u3", "nombre": "Parte 3", "anios": None, "vendible_t": 51_000},
    ],
    "recuperacion": 0.5,
    "produccion_vendible_t_anio": 20_000,
    "reparto_frente_pct": 100,
    "retraso_restauracion_m": 25,
    "angulo_transicion_deg": 30,
    "area_minima_m2": 900,
    "simplificacion_m": 1,
    "restaurada_etapa_1_ha": 1.2,
    "inicio": "2031-02-01",
}
"""Una referencia sintética distinta cuyo último periodo es «el resto» (sin años): a mano, objetivos de 40.000 y 60.000 t y, con 151.000 t alcanzables, 51.000 t (2,55 años) para el resto."""
LAYOUT_TABLE = {
    "plan": {"codigo": "plan_ensayo", "nombre": "Plan de ensayo"},
    "frentes": [
        {"codigo": "unico", "nombre": "Frente único", "dominios": ["Zona única"], "modo": "azimuth", "azimut": 270},
    ],
    "conjunto": {"codigo": "zonas_ensayo", "nombre": "Zonas de ensayo"},
    "patron_fases": r"(?i)^particion_zonas(?:_n(?P<version>\d+))?\.gpkg$",
    "patron_acumulada": r"(?i)^tonelaje_acumulado\.json$",
    "patron_resumen": r"(?i)^resumen_superficies\.json$",
    "patron_fase_numerada": r"P\d+",
    "patron_superficie_unidad": r"(?i)^horizonte_[a-z]+_",
    "patron_arranque": r"(?i)inicio_avance",
    "campo_fase": "etiqueta",
    "campo_codigo": "clase",
    "codigo_recinto": "ZONA",
    "papel_resto": "activa",
    "papel_numerada": "cierre",
    "claves_etapas_acumuladas": ["a", "b", "c", "d"],
    "claves_frentes": ["total"],
    "clave_filas": "tabla",
    "claves_fila": {"etapa": "tramo", "fase": "zona", "superficie": "sup_ha", "restaurada": "rest_ha", "afectada": "act_ha"},
}
"""La forma **inventada** del banco sintético."""
EXPECTED = bank.Expected.from_mapping(EXPECTED_TABLE)
REST_EXPECTED = bank.Expected.from_mapping(REST_TABLE)
LAYOUT = bank.Layout.from_mapping(LAYOUT_TABLE)
STAGES = EXPECTED.stages
TOTAL_T = 721_070.0
REST = "Base"
"""El nombre de la fase que no es una numeración (la que cuenta para la producción)."""


def ring(x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], dtype=np.float64) + BASE


def phases_layer(names: list[str], boxes: list[tuple[float, float, float, float]], *, parts: list[int] | None = None) -> object:
    """Una capa de fases sintética con el campo de la fase (cada entidad, un polígono de ``boxes``)."""
    entities = tuple(tuple((ring(*box),) for _ in range(1 if parts is None else parts[index])) for index, box in enumerate(boxes))
    columns = (vector.FieldColumn("etiqueta", "etiqueta", "TEXT"),)
    return vector.FeatureLayer("polygon", tuple(range(1, len(names) + 1)), entities, columns, {"etiqueta": tuple(names)})


def limits_layer(code: str = "ZONA", box: tuple[float, float, float, float] = (0.0, 0.0, 160.0, 90.0)) -> object:
    columns = (vector.FieldColumn("clase", "clase", "TEXT"),)
    return vector.FeatureLayer("polygon", (1, 2), (((ring(*box),),), ((ring(0.0, 0.0, 5.0, 5.0),),)), columns, {"clase": (code, "OTRO")})


def four_phases() -> tuple[object, object]:
    """Un recinto de 160 × 90 m con la P1 al oeste, la P2 y la P3 en medio y la base («Base») al este."""
    layer = phases_layer(["P1", "P2", "P3", REST], [(0.0, 0.0, 40.0, 90.0), (40.0, 0.0, 100.0, 90.0), (100.0, 0.0, 125.0, 90.0), (125.0, 0.0, 160.0, 90.0)])
    return layer, limits_layer()


class SkippedTest(unittest.TestCase):
    """CE-022-07: sin ``GEOBLENDER_BANK_A_DIR`` o sin la documentación privada de sus cifras, la comparación se omite con su motivo."""

    def run_skipped(self, environ: dict[str, str], documentation: bool = True) -> list[str]:
        suite = unittest.TestLoader().loadTestsFromTestCase(bank.StagesBankTest)
        result = unittest.TestResult()
        missing = contextlib.nullcontext() if documentation else mock.patch.object(resources, "is_available", lambda name: False if name == docs.DOCS else True)
        with mock.patch.dict(os.environ, environ, clear=True), missing, contextlib.redirect_stderr(io.StringIO()):
            suite.run(result)
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        self.assertEqual(result.testsRun, 0)
        reasons = [reason for _, reason in result.skipped]
        self.assertTrue(reasons)
        return reasons

    def test_it_is_skipped_without_the_variable_and_says_how_to_run_it(self) -> None:
        """CE-022-07: sin la variable, ninguna prueba se ejecuta y la omisión dice ``OMITIDO: a`` y ``tools/check.py --banco``."""
        environ = {key: value for key, value in os.environ.items() if key != bank.bank.ENV}
        for reason in self.run_skipped(environ):
            self.assertIn("OMITIDO: a", reason)
            self.assertIn("tools/check.py --banco", reason)

    def test_it_is_skipped_without_the_private_documentation_and_says_why(self) -> None:
        """CE-022-07: con la variable pero sin la documentación privada, que es donde están las cifras esperadas, la comparación se omite con su motivo (no cuenta como verde)."""
        with tempfile.TemporaryDirectory(prefix="gbs-") as base:
            for reason in self.run_skipped({**os.environ, bank.bank.ENV: base}, documentation=False):
                for needed in ("OMITIDO: a", "documentación privada", "GEOBLENDER_DOCS_DIR"):
                    self.assertIn(needed, reason)

    def test_the_figures_and_the_layout_are_read_from_the_file(self) -> None:
        """CE-022-07: las cifras y la forma salen del fichero (aquí, uno inventado), nunca del código; lo que falta o no tiene su tipo es un error de forma."""
        found = {"criterio": bank.NAME, "esperado": EXPECTED_TABLE, "forma": LAYOUT_TABLE}
        with mock.patch.object(resources, "is_available", lambda name: True), mock.patch.object(docs, "read", return_value=json.dumps(found)) as read:
            expected, layout = bank.private_figures()
        self.assertEqual(read.call_args.args[0], bank_figures.relpath("a", "CE-022-07"))
        self.assertEqual((expected.stages, expected.recovery, layout.limit_code, layout.cumulative_keys), (STAGES, 0.6, "ZONA", ("a", "b", "c", "d")))
        rows = [dict(row) for row in EXPECTED_TABLE["etapas"]]
        rows[0]["anios"] = None
        for wrong in ({**EXPECTED_TABLE, "etapas": rows}, {**EXPECTED_TABLE, "etapas": []}, {**EXPECTED_TABLE, "recuperacion": 0}, {**EXPECTED_TABLE, "inicio": ""}):
            with self.subTest(), self.assertRaises(bank.BankShapeError):
                bank.Expected.from_mapping(wrong)
        distance = {**LAYOUT_TABLE["frentes"][0], "modo": "distance", "azimut": None}
        self.assertEqual(bank.Layout.from_mapping({**LAYOUT_TABLE, "frentes": [distance]}).fronts[0].azimuth_deg, None)
        for front in ({**distance, "azimut": 90}, {**LAYOUT_TABLE["frentes"][0], "azimut": None}, {**distance, "modo": "otro"}):
            with self.subTest(), self.assertRaises(bank.BankShapeError):
                bank.Layout.from_mapping({**LAYOUT_TABLE, "frentes": [front]})
        for wrong in ({**LAYOUT_TABLE, "frentes": []}, {**LAYOUT_TABLE, "patron_fases": r"^particion_zonas"}, {**LAYOUT_TABLE, "claves_frentes": []}):
            with self.subTest(), self.assertRaises(bank.BankShapeError):
                bank.Layout.from_mapping(wrong)
        short = {**found, "forma": {**LAYOUT_TABLE, "claves_etapas_acumuladas": ["a"]}}
        with mock.patch.object(resources, "is_available", lambda name: True), mock.patch.object(docs, "read", return_value=json.dumps(short)):
            with self.assertRaisesRegex(bank.BankShapeError, "una clave acumulada"):
                bank.private_figures()

    def test_the_last_stage_may_be_the_rest_and_only_the_last(self) -> None:
        """CE-022-07: un periodo sin años (el resto) se admite solo al final; una referencia sin resto también es válida."""
        self.assertEqual([stage.years for stage in REST_EXPECTED.stages], [2.0, 3.0, None])
        self.assertEqual([stage.years for stage in EXPECTED.stages], [4.0, 3.0, 4.0, 5.0])
        rows = [dict(row) for row in REST_TABLE["etapas"]]
        rows[1]["anios"] = None
        with self.assertRaisesRegex(bank.BankShapeError, "solo la última"):
            bank.Expected.from_mapping({**REST_TABLE, "etapas": rows})

    @docs.requires_docs
    def test_the_private_file_of_the_bank_has_the_shape_the_comparison_reads(self) -> None:
        """CE-022-07: el fichero privado de la documentación se lee con la forma que pide la comparación (sus cifras no se miran aquí)."""
        expected, layout = bank.private_figures()
        self.assertGreater(len(expected.stages), 0)
        self.assertGreater(expected.production_saleable_t_year, 0.0)
        self.assertEqual(len(layout.cumulative_keys), len(expected.stages))
        self.assertEqual(len(bank.stage_plan(expected, layout).fronts), len(layout.fronts))


class ToleranceTest(unittest.TestCase):
    """D-16 (0.4, DIFF-022a): lo que queda fuera de ±0,5 % sobre el **acumulado por etapa** (CE-022-07)."""

    def found(self, **changes: float) -> dict[str, float]:
        """Los acumulados por etapa de la referencia inventada, con ``changes`` encima."""
        return {**bank.cumulative_figures(STAGES), **changes}

    def test_the_cumulative_figures_add_the_stages_and_the_tolerance_is_that_of_d_16(self) -> None:
        """CE-022-07: 180.720 / 134.000 / 179.550 / 226.800 t por etapa (inventadas), es decir, **acumulados** 180.720 / 314.720 / 494.270 / 721.070 t, y la tolerancia de D-16, 0,5 %."""
        self.assertEqual([stage.saleable_t for stage in STAGES], [180_720.0, 134_000.0, 179_550.0, 226_800.0])
        self.assertEqual(bank.cumulative_figures(STAGES), {"t1": 180_720.0, "t2": 314_720.0, "t3": 494_270.0, "t4": 721_070.0})
        self.assertEqual(bank.TOLERANCE, 0.005)

    def test_the_reference_itself_is_inside(self) -> None:
        """CE-022-07: los acumulados de la referencia están dentro de la tolerancia (de sí mismos)."""
        self.assertEqual(bank.outside(self.found(), STAGES), [])

    def test_half_a_percent_is_compared_relative_to_each_cumulative_figure(self) -> None:
        """D-16 (DIFF-022a): el 0,5 % es del **acumulado** de cada etapa: un acumulado a +0,499 % pasa y a +0,6 % falla; el signo no importa; falla solo la etapa que se pasa."""
        cumulative = bank.cumulative_figures(STAGES)
        t3 = cumulative["t3"]
        self.assertEqual(bank.outside(self.found(t3=t3 * 1.00499), STAGES), [])
        self.assertEqual(bank.outside(self.found(t3=t3 * 1.006), STAGES), ["t3"])
        self.assertEqual(bank.outside(self.found(t3=t3 * 0.99501), STAGES), [])
        self.assertEqual(bank.outside(self.found(t3=t3 * 0.994), STAGES), ["t3"])
        self.assertEqual(bank.outside(self.found(t2=cumulative["t2"] * 1.01, t4=cumulative["t4"] * 0.994), STAGES), ["t2", "t4"])

    def test_the_stage_figures_are_accumulated_before_they_are_compared(self) -> None:
        """DIFF-022a: lo que Geoblender da **por etapa** se suma en acumulado antes de comparar: la primera etapa que se queda un 0,7 % por debajo de su acumulado (1.265,04 t) falla, y las
        siguientes, que lo arrastran (−0,40 %, −0,26 % y −0,18 % de los suyos), siguen dentro (no se exige a cada etapa suelta)."""
        per_stage = {stage.code: stage.saleable_t for stage in STAGES}
        self.assertEqual(bank.accumulate(per_stage, STAGES), bank.cumulative_figures(STAGES))
        self.assertEqual(bank.outside(bank.accumulate(per_stage, STAGES), STAGES), [])
        wrong = {**per_stage, "t1": per_stage["t1"] - 0.007 * bank.cumulative_figures(STAGES)["t1"]}
        self.assertEqual(bank.outside(bank.accumulate(wrong, STAGES), STAGES), ["t1"])

    def test_a_missing_stage_is_outside_and_a_reference_without_tonnes_cannot_be_compared(self) -> None:
        """Una etapa que falta está fuera; el acumulado se corta en la primera que falta; una referencia sin toneladas no se compara."""
        found = self.found()
        del found["t4"]
        self.assertEqual(bank.outside(found, STAGES), ["t4"])
        with self.assertRaises(ValueError):
            bank.relative(1.0, 0.0)
        partial = {"t1": 180_720.0, "t3": 179_550.0, "t4": 226_800.0}
        self.assertEqual(bank.accumulate(partial, STAGES), {"t1": 180_720.0})

    def test_the_recovery_of_the_reference_turns_useful_tonnes_into_saleable_ones(self) -> None:
        """D-4: Geoblender da el útil in situ; la comparación aplica la recuperación (R-51; aquí 0,6): 301.201 t in situ son 180.720,6 t, las 180.720 t de la etapa 1 (a la tonelada)."""
        self.assertAlmostEqual(bank.saleable(301_201.0, EXPECTED.recovery), 180_720.6, places=6)
        self.assertAlmostEqual(bank.saleable(301_201.0, EXPECTED.recovery), STAGES[0].saleable_t, delta=bank.SPEC_ROUNDING_T)


class PlanTest(unittest.TestCase):
    """El plan de la referencia (inventada): cuatro periodos de 4, 3, 4 y 5 años con un solo frente (RF-022-08, 09, 10)."""

    def test_the_periods_and_the_front_are_those_of_the_reference(self) -> None:
        """RF-022-08, RF-022-10: cuatro periodos por duración (4, 3, 4 y 5 años); un frente por azimut 270° con el 100 % de cada periodo; producción en t de útil in situ (la vendible entre 0,6), la
        restauración a 40 m y 36° y la tolerancia del 0,5 %."""
        plan = bank.stage_plan(EXPECTED, LAYOUT)
        self.assertEqual([(period.code, period.mode, period.years) for period in plan.periods], [("t1", "years", 4.0), ("t2", "years", 3.0), ("t3", "years", 4.0), ("t4", "years", 5.0)])
        self.assertEqual([(front.code, front.mode, front.azimuth_deg) for front in plan.fronts], [("unico", "azimuth", 270.0)])
        for period in plan.periods:
            self.assertEqual([front.share(period.code) for front in plan.fronts], [100.0])
        self.assertAlmostEqual(plan.production_t, 75_000.0, places=6)
        self.assertEqual((plan.magnitude, plan.restore_lag_m, plan.restore_angle_deg, plan.effective_tolerance_pct), ("t", 40.0, 36.0, 0.5))

    def test_a_front_by_distance_has_no_azimuth(self) -> None:
        """RF-022-10: un frente por distancia se crea sin azimut."""
        front = dataclasses.replace(LAYOUT.fronts[0], mode="distance", azimuth_deg=None)
        plan = bank.stage_plan(EXPECTED, dataclasses.replace(LAYOUT, fronts=(front,)))
        self.assertEqual([(item.mode, item.azimuth_deg) for item in plan.fronts], [("distance", None)])

    def test_the_objectives_are_the_production_by_the_years(self) -> None:
        """RF-022-08, RF-022-09: el objetivo de cada periodo por duración es la producción vendible × sus años (180.000, 135.000, 180.000 y 225.000 t) y el acumulado los suma (180.000 /
        315.000 / 495.000 / 720.000 t)."""
        objectives = bank.period_objectives(TOTAL_T, EXPECTED, LAYOUT)
        self.assertEqual([item.years for item in objectives], [4.0, 3.0, 4.0, 5.0])
        for item, objective, cumulative in zip(objectives, (180_000.0, 135_000.0, 180_000.0, 225_000.0), (180_000.0, 315_000.0, 495_000.0, 720_000.0), strict=True):
            self.assertAlmostEqual(item.objective_t, objective, places=4)
            self.assertAlmostEqual(item.cumulative_t, cumulative, places=4)

    def test_the_rest_is_what_is_left(self) -> None:
        """RF-022-08, RF-022-09: con un periodo «el resto» al final (otra referencia inventada), el resto es el total alcanzable menos lo anterior: 151.000 − 100.000 = 51.000 t a 20.000 t/año,
        2,55 años; los periodos por duración, 40.000 y 60.000 t."""
        plan = bank.stage_plan(REST_EXPECTED, LAYOUT)
        self.assertEqual([(period.code, period.mode, period.years) for period in plan.periods], [("u1", "years", 2.0), ("u2", "years", 3.0), ("u3", "rest", None)])
        self.assertEqual([front.share(period.code) for front in plan.fronts for period in plan.periods], [100.0, 100.0, 100.0])
        objectives = bank.period_objectives(151_000.0, REST_EXPECTED, LAYOUT)
        self.assertEqual([item.years for item in objectives[:2]], [2.0, 3.0])
        for item, objective in zip(objectives, (40_000.0, 60_000.0, 51_000.0), strict=True):
            self.assertAlmostEqual(item.objective_t, objective, places=4)
        self.assertAlmostEqual(objectives[2].cumulative_t, 151_000.0, places=4)
        self.assertAlmostEqual(objectives[2].years, 2.55, places=9)
        self.assertEqual(bank.cumulative_figures(REST_EXPECTED.stages), {"u1": 40_100.0, "u2": 100_000.0, "u3": 151_000.0})

    def test_a_perfect_calibration_is_inside_the_cumulative_tolerance_in_every_stage(self) -> None:
        """D-16 (DIFF-022a): con los acumulados exactos de la producción (objetivos 180.000 / 315.000 / 495.000 / 720.000 t), **todas** las etapas quedan dentro de ±0,5 % del acumulado de la
        referencia, y dentro de 0,4 % (−0,398 %, +0,089 %, +0,148 % y −0,148 %); **por etapa suelta** la 2 (−0,741 %) y la 4 (+0,800 %) se salen de ±0,5 % y la 1 y la 3 no (+0,400 % y −0,250 %); el
        acumulado de la referencia queda del objetivo del periodo a +0,400 %, −0,207 %, −0,406 % y +0,476 %, dentro del 0,5 % de la calibración."""
        objectives = bank.period_objectives(TOTAL_T, EXPECTED, LAYOUT)
        perfect = {item.stage.code: item.cumulative_t for item in objectives}
        self.assertEqual(bank.outside(perfect, STAGES), [])
        for item, cumulative in zip(objectives, (-720.0 / 180_720.0, 280.0 / 314_720.0, 730.0 / 494_270.0, -1_070.0 / 721_070.0), strict=True):
            with self.subTest(etapa=item.stage.code):
                self.assertLessEqual(abs(item.cumulative_vs_reference), 0.004)
                self.assertAlmostEqual(item.cumulative_vs_reference, cumulative, places=12)
        alone = [abs(item.by_stage) > bank.TOLERANCE for item in objectives]
        self.assertEqual(alone, [False, True, False, True])
        for item, wanted in zip(objectives, (720.0 / 180_000.0, -1_000.0 / 135_000.0, -450.0 / 180_000.0, 1_800.0 / 225_000.0), strict=True):
            self.assertAlmostEqual(item.by_stage, wanted, places=9)
        for item, gap in zip(objectives, (720.0 / 180_000.0, -280.0 / 135_000.0, -730.0 / 180_000.0, 1_070.0 / 225_000.0), strict=True):
            self.assertAlmostEqual(item.cumulative_gap_pct_of_period, 100.0 * gap, places=9)
            self.assertLessEqual(abs(item.cumulative_gap_pct_of_period), 0.5)

    def test_other_shares_and_domains_are_kept(self) -> None:
        other = dataclasses.replace(LAYOUT.fronts[0], code="otro", mode="distance", azimuth_deg=None, domains=("C",))
        fronts = (dataclasses.replace(LAYOUT.fronts[0], domains=("A", "B")), other)
        plan = bank.stage_plan(dataclasses.replace(EXPECTED, front_share_pct=40.0), dataclasses.replace(LAYOUT, fronts=fronts))
        self.assertEqual(plan.fronts[0].domain, ("A", "B"))
        self.assertEqual(plan.fronts[1].share("t4"), 40.0)


class MarksTest(unittest.TestCase):
    """Las fases como marcas (RF-022-01, D-15)."""

    def test_each_phase_is_a_polygon_mark_and_the_one_that_is_not_numbered_is_the_one_that_counts(self) -> None:
        """RF-022-01, D-15: una marca de polígono por fase, en el orden de la capa; la que no es una numeración es la que **cuenta** para la producción; las numeradas no cuentan; la capa no
        cambia."""
        layer, _ = four_phases()
        before = [np.copy(part) for parts in layer.parts for rings in parts for part in rings]
        marks = bank.marks_of_layer(layer, LAYOUT)
        self.assertEqual([(mark.name, mark.order, mark.counts, mark.rest, mark.kind) for mark in marks],
                         [("P1", 1, False, False, "polygon"), ("P2", 2, False, False, "polygon"), ("P3", 3, False, False, "polygon"), (REST, 4, True, True, "polygon")])
        self.assertEqual([mark.role for mark in marks], ["cierre", "cierre", "cierre", "activa"])
        after = [np.copy(part) for parts in layer.parts for rings in parts for part in rings]
        for a, b in zip(before, after):
            np.testing.assert_array_equal(a, b)

    def test_what_has_not_the_form_is_a_shape_error(self) -> None:
        """La capa sin el campo de la fase, con dos fases que no son numeradas, con todas numeradas, con nombres repetidos o con una fase de dos partes no tiene la forma esperada."""
        with self.assertRaisesRegex(bank.BankShapeError, "etiqueta"):
            bank.marks_of_layer(limits_layer(), LAYOUT)
        boxes = [(0.0, 0.0, 50.0, 90.0), (50.0, 0.0, 120.0, 90.0)]
        with self.assertRaisesRegex(bank.BankShapeError, "no es una numeración"):
            bank.marks_of_layer(phases_layer(["Norte", "Resto"], boxes), LAYOUT)
        with self.assertRaisesRegex(bank.BankShapeError, "no es una numeración"):
            bank.marks_of_layer(phases_layer(["P1", "P2"], boxes), LAYOUT)
        with self.assertRaisesRegex(bank.BankShapeError, "se llaman igual"):
            bank.marks_of_layer(phases_layer(["P1", "P1"], boxes), LAYOUT)
        with self.assertRaisesRegex(bank.BankShapeError, "partes"):
            bank.marks_of_layer(phases_layer(["P1", "Resto"], boxes, parts=[1, 2]), LAYOUT)

    def test_the_layer_of_phases_and_the_enclosure_are_found_by_their_fields(self) -> None:
        """La capa de fases es la de polígonos con el campo de la fase (una sola) y el recinto, el polígono cuyo código es el del recinto (uno solo); sin ellos, el banco no los trae."""
        layer, limits = four_phases()
        self.assertIs(bank.phase_layer_of({"a": layer, "b": limits}, LAYOUT), layer)
        with self.assertRaises(bank.NotInBank):
            bank.phase_layer_of({"b": limits}, LAYOUT)
        with self.assertRaisesRegex(bank.BankShapeError, "hay 2"):
            bank.phase_layer_of({"a": layer, "b": layer}, LAYOUT)
        enclosure = bank.enclosure_of({"a": layer, "b": limits}, LAYOUT)
        self.assertEqual(len(enclosure), 1)
        self.assertAlmostEqual(bank.polygon_area(enclosure[0].rings), 14_400.0, places=6)
        with self.assertRaises(bank.NotInBank):
            bank.enclosure_of({"b": limits_layer("XX")}, LAYOUT)
        with self.assertRaisesRegex(bank.BankShapeError, "hay 2"):
            bank.enclosure_of({"a": limits, "b": limits}, LAYOUT)


class PartitionTest(unittest.TestCase):
    """La partición del recinto con las marcas (RF-022-01, 06, 07; CE-022-07)."""

    @classmethod
    def setUpClass(cls) -> None:
        layer, limits = four_phases()
        cls.marks = bank.marks_of_layer(layer, LAYOUT)
        cls.enclosure = bank.enclosure_of({"a": layer, "b": limits}, LAYOUT)
        cls.stage = bank.partition_of(cls.marks, cls.enclosure, bank.phase_rules(EXPECTED), LAYOUT)

    def test_the_areas_add_up_to_the_enclosure_with_no_gaps_or_overlaps(self) -> None:
        """RF-022-01: Σ áreas = el recinto (14.400 m²) a ≤ 10⁻⁹, 0 huecos, 0 solapes y nada fuera, antes y después de simplificar; cada fase es la dibujada (los lados caen en el borde de la malla)."""
        for partition in (self.stage.raw, self.stage.simplified):
            total = math.fsum(phase.area_m2 for phase in partition.phases)
            self.assertLessEqual(abs(bank.relative(total, 14_400.0)), bank.SUM_TOLERANCE)
            gaps, outer, overlaps = bank.gap_and_overlap_m2(partition, self.enclosure)
            self.assertEqual((round(gaps, 6), round(outer, 6), round(overlaps, 6)), (0.0, 0.0, 0.0))
        by_name = {phase.name: phase.area_m2 for phase in self.stage.raw.phases}
        for name, area in (("P1", 3_600.0), ("P2", 5_400.0), ("P3", 2_250.0), (REST, 3_150.0)):
            self.assertAlmostEqual(by_name[name], area, delta=1e-6)

    def test_the_drawn_areas_and_the_frontier_bound(self) -> None:
        """P-4: el área dibujada de cada marca y su perímetro dan la cota de media celda de frontera (``perímetro × paso / 2``)."""
        drawn = bank.drawn_areas(self.marks)
        self.assertEqual({name: round(area, 6) for name, (area, _) in drawn.items()}, {"P1": 3_600.0, "P2": 5_400.0, "P3": 2_250.0, REST: 3_150.0})
        self.assertAlmostEqual(drawn["P1"][1], 260.0, places=9)
        self.assertAlmostEqual(bank.frontier_bound_m2(260.0), 130.0, places=12)
        self.assertAlmostEqual(bank.frontier_bound_m2(260.0, 2.0), 260.0, places=12)

    def test_there_is_a_single_surface_per_phase_in_the_table_the_layer_and_the_csv(self) -> None:
        """RF-022-07, RF-022-26, CE-022-07: la superficie de cada fase es la misma cifra en su geometría, en la tabla de fases, en los anillos de la capa y en la fila-resumen del CSV (a 2
        decimales): una."""
        surfaces = bank.one_surface(self.stage.numbered)
        self.assertEqual(sorted(surfaces), sorted(["P1", "P2", "P3", REST]))
        for name, ways in surfaces.items():
            with self.subTest(fase=name):
                self.assertAlmostEqual(ways["table"], ways["geometry"], delta=1e-9)
                self.assertAlmostEqual(ways["layer"], ways["geometry"], delta=1e-9)
                self.assertAlmostEqual(ways["csv"], ways["geometry"], delta=0.0051)

    def test_a_vertex_that_two_phases_share_has_one_number(self) -> None:
        """RF-022-07: la numeración es una por punto: un número no nombra dos puntos y un punto no tiene dos números; los vértices de la frontera común de dos fases son uno."""
        self.assertEqual(bank.vertices_are_shared(self.stage.numbered), (True, True))
        records = bank.phases_layer.vertex_records(self.stage.numbered)
        by_point: dict[tuple[float, float], set[str]] = {}
        for item in records:
            by_point.setdefault((item.x, item.y), set()).add(item.phase)
        self.assertTrue(any(len(phases) >= 2 for phases in by_point.values()))

    def test_rules_that_cannot_make_the_partition_are_an_error(self) -> None:
        """Una marca que no cubre el recinto y sin fase que reciba el resto no crea la partición (RF-022-01): se dice, no se parte."""
        layer = phases_layer(["P1", REST], [(0.0, 0.0, 40.0, 90.0), (125.0, 0.0, 160.0, 90.0)])
        marks = bank.marks_of_layer(layer, LAYOUT)
        stripped = tuple(bank.phases_model.PhaseMark(m.name, m.order, m.role, m.counts, False, m.kind, m.parts) for m in marks)
        with self.assertRaisesRegex(AssertionError, "no pueden crear"):
            bank.partition_of(stripped, self.enclosure, bank.phase_rules(EXPECTED), LAYOUT)


class ReferenceTest(unittest.TestCase):
    """La referencia que trae el banco: las toneladas acumuladas por etapa y el cuadro de superficies."""

    TABLE = {"a": {"total": 180_720.3}, "b": {"total": 314_719.6}, "c": {"total": 494_270.4}, "d": {"total": 721_069.9}}

    def test_the_cumulative_and_the_stage_figures_are_read(self) -> None:
        """Las toneladas acumuladas son las del frente de cada etapa; las de cada etapa, sus diferencias (a la tonelada, las de la referencia: 180.720,3; 133.999,3; 179.550,8 y 226.799,5 t)."""
        cumulative = bank.reference_cumulative(self.TABLE, LAYOUT)
        self.assertEqual(len(cumulative), 4)
        stages = bank.reference_stages(cumulative)
        for stage, found in zip(STAGES, stages, strict=True):
            self.assertAlmostEqual(found, stage.saleable_t, delta=bank.SPEC_ROUNDING_T)

    def test_the_fronts_of_each_stage_are_added(self) -> None:
        """Con dos claves de frente (aquí «p» y «q»), el acumulado de cada etapa es la suma de las dos: 100.000,2 + 80.720,1; 170.500,9 + 144.218,7; 260.100,4 + 234.170,0 y 380.000,5 + 341.069,4."""
        two = dataclasses.replace(LAYOUT, front_keys=("p", "q"))
        table = {"a": {"p": 100_000.2, "q": 80_720.1}, "b": {"p": 170_500.9, "q": 144_218.7}, "c": {"p": 260_100.4, "q": 234_170.0}, "d": {"p": 380_000.5, "q": 341_069.4}}
        found = bank.reference_cumulative(table, two)
        for value, wanted in zip(found, (180_720.3, 314_719.6, 494_270.4, 721_069.9), strict=True):
            self.assertAlmostEqual(value, wanted, places=6)

    def test_what_is_missing_or_is_not_a_number_is_a_shape_error(self) -> None:
        broken = {key: dict(value) for key, value in self.TABLE.items()}
        del broken["c"]
        with self.assertRaisesRegex(bank.BankShapeError, "«c»"):
            bank.reference_cumulative(broken, LAYOUT)
        text = {key: dict(value) for key, value in self.TABLE.items()}
        text["d"]["total"] = "mucho"
        with self.assertRaisesRegex(bank.BankShapeError, "total"):
            bank.reference_cumulative(text, LAYOUT)
        negative = {key: dict(value) for key, value in self.TABLE.items()}
        negative["a"]["total"] = -1.0
        with self.assertRaisesRegex(bank.BankShapeError, "total"):
            bank.reference_cumulative(negative, LAYOUT)

    def test_the_two_states_table_gives_the_surface_of_each_phase_and_the_restored_one_of_each_stage(self) -> None:
        """RF-022-23: la superficie de cada fase y la restaurada de cada etapa (suma de sus fases)."""
        rows = [{"tramo": "a", "zona": "P1", "sup_ha": 3.6, "rest_ha": 1.25, "act_ha": 2.35},
                {"tramo": "a", "zona": "Base", "sup_ha": 4.9, "rest_ha": 0.75, "act_ha": 4.15},
                {"tramo": "b", "zona": "P1", "sup_ha": 3.6, "rest_ha": 2.5, "act_ha": 1.1}]
        surface, restored = bank.reference_surfaces({"tabla": rows}, LAYOUT)
        self.assertEqual(surface, {"P1": 3.6, "Base": 4.9})
        self.assertEqual(restored, {"a": 2.0, "b": 2.5})
        with self.assertRaisesRegex(bank.BankShapeError, "tabla"):
            bank.reference_surfaces({}, LAYOUT)
        with self.assertRaisesRegex(bank.BankShapeError, "sup_ha"):
            bank.reference_surfaces({"tabla": [{"tramo": "a", "zona": "P1", "rest_ha": 1.0, "act_ha": 1.0}]}, LAYOUT)
        with self.assertRaisesRegex(bank.BankShapeError, "no es un número"):
            bank.reference_surfaces({"tabla": [{**rows[0], "rest_ha": "2"}]}, LAYOUT)


class LatestTest(unittest.TestCase):
    """El GeoPackage de las fases de número de versión mayor."""

    def test_the_highest_version_is_taken_and_the_unnumbered_one_is_the_first(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gbs-") as base:
            paths = []
            for name, body in (("Particion_zonas.gpkg", b"uno"), ("Particion_zonas_n2.gpkg", b"dos"), ("otro.gpkg", b"x")):
                path = Path(base, name)
                path.write_bytes(body)
                paths.append(path)
            self.assertEqual(bank.latest_phases_file(paths, LAYOUT).name, "Particion_zonas_n2.gpkg")
            self.assertEqual(bank.latest_phases_file(paths[:1], LAYOUT).name, "Particion_zonas.gpkg")
            with self.assertRaises(bank.NotInBank):
                bank.latest_phases_file(paths[2:], LAYOUT)


class MissingTest(unittest.TestCase):
    """Lo que el banco no trae para calibrar y cubicar con Geoblender (CE-022-07, RF-022-12, RF-022-22)."""

    @staticmethod
    def readable_surface(path: Path) -> None:
        grid = gis.Grid(391_000.0, 4_573_010.0, 1.0, 1.0, 10, 10)
        raster = gis.Raster(grid, np.full(grid.shape, 100.0), qfx.CRS, qfx.VERTICAL)
        geotiff.GeoTiffIO().write(raster, path, profile=gis.WriteProfile.PROJECT)

    @staticmethod
    def geopackage(path: Path, layer: str) -> None:
        connection = sqlite3.connect(path)
        try:
            connection.execute("CREATE TABLE gpkg_contents (table_name TEXT, data_type TEXT)")
            connection.execute("INSERT INTO gpkg_contents VALUES (?, 'features')", (layer,))
            connection.commit()
        finally:
            connection.close()

    def test_an_empty_bank_lacks_both_things_and_says_so_without_naming_files(self) -> None:
        """Sin superficies de unidades ni capas de arranque: las dos faltas, y ningún nombre de fichero en el motivo."""
        problems = bank.missing_inputs([], LAYOUT)
        self.assertEqual(len(problems), 2)
        self.assertIn("superficies geológicas", problems[0])
        self.assertIn("arranque", problems[1])

    def test_a_surface_that_geoblender_cannot_read_is_counted_and_not_named(self) -> None:
        """Un GeoTIFF de unidad que el lector rechaza cuenta como ilegible (y sale su código, no su nombre); uno legible, no; lo que no se llama como una unidad no cuenta."""
        with tempfile.TemporaryDirectory(prefix="gbs-") as base:
            good = Path(base, "Horizonte_x_A.tif")
            self.readable_surface(good)
            broken = Path(base, "Horizonte_y_B.tif")
            broken.write_bytes(b"no es un GeoTIFF")
            other = Path(base, "Diseno_final.tif")
            other.write_bytes(b"no es un GeoTIFF")
            total, unreadable, codes = bank.unreadable_unit_surfaces([good, broken, other], LAYOUT)
            self.assertEqual((total, unreadable), (2, 1))
            self.assertEqual(len(codes), 1)
            problems = bank.missing_inputs([good, broken], LAYOUT)
            self.assertEqual(len(problems), 2)
            self.assertIn("no lee 1 de las 2", problems[0])
            self.assertNotIn("Horizonte_y", " ".join(problems))

    def test_readable_surfaces_and_start_layers_leave_nothing_missing(self) -> None:
        """Con las superficies legibles y una capa de arranque, no falta nada: la comparación ya no se omite (falla, para que se escriba su lectura)."""
        with tempfile.TemporaryDirectory(prefix="gbs-") as base:
            good = Path(base, "Horizonte_x_A.tif")
            self.readable_surface(good)
            starts = Path(base, "inicios.gpkg")
            self.geopackage(starts, "Inicio_avance_1")
            self.assertEqual(bank.start_geometry_candidates([starts, good], LAYOUT), 1)
            self.assertEqual(bank.missing_inputs([good, starts], LAYOUT), [])

    def test_a_file_that_is_not_a_geopackage_is_not_a_start_layer(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gbs-") as base:
            fake = Path(base, "inicio_avance.gpkg")
            fake.write_bytes(b"no es SQLite")
            self.assertEqual(bank.start_geometry_candidates([fake], LAYOUT), 0)


if __name__ == "__main__":
    unittest.main()
