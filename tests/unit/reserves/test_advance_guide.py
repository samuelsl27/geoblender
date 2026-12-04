# SPDX-License-Identifier: GPL-3.0-or-later
"""La rampa por guía en el frente de un avance (spec 032, T20; HU-032-5; RF-032-22 con la DIFF-022j de la spec 022 —RF-022-11 y RF-022-15—; plan 032 §5.1, S-5).

Sobre la capa horizontal de ``tests.support.advance_case`` (un frente por azimut con el perfil de prueba 9/3,5/75°, cuatro periodos de 100.000 m³, celdas de 0,5 m, UTM): una rampa
por guía de 10 % entre 1.066 y 1.074 m en el frente del primer avance (valores de prueba inventados, HIPÓTESIS), en «ampliar» y en «dentro». Se comprueba:

- **la cara general del frente en la rejilla** (``design.pit_guide_front.front_face``) frente a la **vectorial** (la recta por los pies o por las crestas de la escalera a mano):
  el asiento de la misma guía en las dos se aparta 0 m con el frente alineado con la rejilla y **≤ 1 mm** (medido: 0,19 mm) con el frente girado 10°, en celdas de 0,5 m;
- **el MDT del avance lleva la rampa a su rasante** (las celdas de la banda, a la cota de la rasante) y lo que excava la rampa es la diferencia de los MDT con y sin ella;
- **sus cifras salen por avance** (``PlanCalibration.ramps``: el frente, el periodo y las de ``PIT_GUIDE_FIGURES``);
- lo que excava una rampa **sigue excavado** en los avances siguientes; fuera del dominio del frente nada cambia; la calibración es la del frente sin rampas;
- en «dentro», la rampa va sobre lo que se deja (nada baja, nada sube de la partida del avance); los rechazos (la guía fuera de lo excavado, dos rampas que se tocan) y los
  errores del programa (una rampa de un avance que el plan no tiene);
- (spec 032, T33) **la rampa traída al avance siguiente**: su guía, llevada a la cara del siguiente (``carried_guide_steps``), y su asiento en el frente **sin ninguna rampa por
  guía**, en un frente que avanza más que el desvío y con la rampa del primero cruzando el mismo tramo de cara;
- (spec 032, T22; CE-032-07) **la rampa hasta la coronación**: la cresta más alta del frente es la del terreno (no la celda excavada más alta) y la
  cara general sube por encima de él, así que una rampa del fondo a la cota del terreno se asienta y la accesibilidad de la 017 llega por ella;
- (spec 032, T32; RF-032-16, 18 y 23) **los hallazgos y las líneas de la rampa de un avance**: una rampa en «dentro» en un avance que avanza menos que su
  banda va **en terraplén** sobre lo que excavó el anterior y da su hallazgo con los del plan (``res.advance_ramp_fill``, con su longitud, sus abscisas y
  su volumen, los del tramo); la berma estrecha, el suyo (``res.advance_ramp_berm_narrow``); y su eje, su banda, sus revueltas y sus rellanos salen como las
  filas de la capa del plan (``res_arl_``), en el orden de las capas de cortas.
"""

from __future__ import annotations

import dataclasses
import math
import unittest
from collections.abc import Generator
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support import road_data as road_data
from tests.support.package import import_geoblender

compose = import_geoblender("reserves.advance_compose")
fronts = import_geoblender("reserves.advance_fronts")
model = import_geoblender("reserves.plan_model")
front_module = import_geoblender("design.pit_guide_front")
pit_guide = import_geoblender("design.pit_guide")
pit_guide_axis = import_geoblender("design.pit_guide_axis")
pit_guide_report = import_geoblender("design.pit_guide_report")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
road_profiles = import_geoblender("design.road_profiles")
messages = import_geoblender("design.messages")
vector = import_geoblender("gis.vector")
gis_grid = import_geoblender("gis.grid")
road_access = import_geoblender("design.road_access")
advance_layer = import_geoblender("reserves.advance_layer")
plan_findings = import_geoblender("reserves.plan_findings")
pit_model = import_geoblender("design.pit_model")
i18n = import_geoblender("core.i18n")

ORIGIN = np.array([case_data.ORIGIN_X, case_data.ORIGIN_Y])
PROFILE = case_data.PROFILE
RUN = PROFILE.h_m / math.tan(math.radians(PROFILE.face_deg)) + PROFILE.berm_m
"""La huella de un banco con su berma (m)."""
LAYER = "gis_fea_guias"
START, TOP = 1066.0, 1074.0
WIDEN_X = 32.8
"""La x local de la guía en «ampliar»: la del eje a media subida (la curva de nivel de 1.070 m de la cara por los pies, más el margen y el semiancho, hacia la roca)."""
INSIDE_X = 20.3
"""La x local de la guía en «dentro» (la de 1.070 m de la cara por las crestas, menos el margen y el semiancho, hacia el hueco)."""


def road() -> Any:
    """Un perfil de pista de prueba con una sección de 8 m: pd 12 %, w = 5 m, R = 30 m, Rmín = 15 m."""
    return road_profiles.RoadProfile("pista_rampa", "PISTA RAMPA", 2.0, 3.0, 0.5, 1.5, 12.0, 5.0, 10.0, 30.0, 15.0, 53.0, 31.0, 48.0,
                                     "Pista de transporte")


def layer_of(*lines: Any) -> Any:
    names = tuple(f"guía {index}" for index in range(1, len(lines) + 1))
    return vector.FeatureLayer("line", tuple(range(1, len(lines) + 1)), tuple(((np.asarray(line, dtype=np.float64) + ORIGIN,),) for line in lines),
                               (vector.FieldColumn("nombre", "nombre", "TEXT"),), {"nombre": names})


def front_ramp(code: str = "r1", *, x: float = WIDEN_X, mode: str = "widen", feature: str = "guía 1", line: Any = None, layer: Any = None) -> Any:
    values = {"type": "guide", "gradient_pct": 10.0, "road_profile": "pista_rampa", "guide": {"layer": LAYER, "feature": feature},
              "levels": {"start": START, "top": TOP}, "deviation_m": 5.0, "margin_m": 0.5, "mode": mode, "hump_m": 0.0}
    ramp = pit_ramp_def.check_ramp(code.upper(), code, values, max_gradient_pct=12.0, road_profile_name="PISTA RAMPA")
    found = layer if layer is not None else layer_of(line if line is not None else ((x, 15.0), (x, 105.0)))
    return front_module.FrontRamp(ramp, found, LAYER, road())


def base_case() -> Any:
    return case_data.make_case(magnitude="m3", production=100000.0, tolerance_pct=0.01)


def with_guides(case: Any, *guides: tuple[str, str, Any]) -> Any:
    return dataclasses.replace(case.job, ramps=tuple(model.AdvanceGuide(front, period, ramp) for front, period, ramp in guides))


def whole(job: Any, calibration: Any, index: int) -> np.ndarray:
    """La excavación del periodo ``index`` en la rejilla entera."""
    found = np.array(job.start, dtype=np.float64)
    found[calibration.window] = calibration.excavations[index]
    return found


def run[T](steps: Generator[Any, None, T]) -> T:
    try:
        while True:
            next(steps)
    except StopIteration as stop:
        return stop.value  # type: ignore[no-any-return]


class FrontFaceTest(unittest.TestCase):
    """RF-032-04 con la DIFF-032c en el frente de un avance: la cara general de la rejilla frente a la vectorial."""

    def measure(self, azimuth: float, mode: str) -> tuple[float, float]:
        """El mayor apartamiento (m) entre el asiento de una guía en la cara de la rejilla y en la vectorial, y la mayor diferencia de cota de las dos caras en la curva de
        nivel asentada, con el frente de azimut ``azimuth`` (el primer avance) y el modo ``mode``."""
        case = case_data.make_case(magnitude="m3", production=100000.0, tolerance_pct=0.01, azimuth=azimuth)
        calibration = fronts.calibrate_plan(case.job)
        d = calibration.results[0].position_m
        job = case.job
        grid = job.grid
        surface = whole(job, calibration, 0)
        theta = math.radians(azimuth)
        toward = np.array([math.sin(theta), math.cos(theta)])
        along = np.array([math.cos(theta), -math.sin(theta)])

        def vector_face(points: np.ndarray) -> np.ndarray:
            p = np.asarray(points, dtype=np.float64) - ORIGIN
            u = d - ((p[..., 0] - case_data.DOMAIN_X0) * toward[0] + (p[..., 1] - case_data.DOMAIN_Y0) * toward[1])
            shift = PROFILE.berm_m if mode == "widen" else 0.0  # por los pies (u = n·a − B) o por las crestas (u = n·a)
            return case_data.Z_REF - PROFILE.h_m * (u + shift) / RUN

        u70 = (case_data.Z_REF - 1070.0) * RUN / PROFILE.h_m - (PROFILE.berm_m if mode == "widen" else 0.0)
        offset = 4.5 if mode == "widen" else -4.5  # el margen y el semiancho: hacia la roca en «ampliar», hacia el hueco en «dentro»
        centre = np.array([case_data.DOMAIN_X0, case_data.DOMAIN_Y0]) + (d - u70) * toward + offset * toward
        centre = centre + along * float(np.dot(np.array([60.0, 60.0]) - centre, along))
        points = np.array([centre - 42.0 * along, centre + 42.0 * along])
        domain = np.zeros(grid.shape, dtype=bool)
        for item in calibration.coordinates:
            domain[item.window] = item.domain
        footprint = domain & (surface < job.start - 1e-6)
        guide = pit_guide.read_guide(layer_of(points), "guía 1", grid, footprint, ramp="R1", code="r1", layer_name=LAYER,
                                     levels=pit_ramp_def.GuideLevels(START, TOP), floor_m=float(surface[footprint].min()),
                                     crest_m=float(surface[footprint].max()))
        face = run(front_module.front_face(surface, grid, ground=job.start, final=job.front_input("f1").final, mode=mode, height_m=PROFILE.h_m,
                                           face_deg=PROFILE.face_deg, berm_m=PROFILE.berm_m, anchor_m=PROFILE.anchor_m, rows=slice(0, grid.nrows),
                                           cols=slice(0, grid.ncols)))
        options = {"gradient_pct": 10.0, "deviation_m": 6.0, "margin_m": 0.5, "half_width_m": 4.0, "mode": mode, "station_m": 5.0}
        on_grid = pit_guide_axis.seat(guide, face, **options)
        on_vector = pit_guide_axis.seat(guide, vector_face, **options)
        apart = float(np.hypot(*(on_grid.axis - on_vector.axis).T).max())
        dz = float(np.abs(face(on_vector.contour) - vector_face(on_vector.contour)).max())
        return apart, dz

    def test_aligned_with_the_grid_it_is_the_vector_face(self) -> None:
        """RF-032-04: con el frente alineado con la rejilla (azimut 90°), la cara general de la rejilla **es** la vectorial (la escalera llevada a su cara general en cada
        celda y la envolvente exacta con la pendiente general): el asiento no se aparta (≤ 10⁻⁹ m), en los dos modos."""
        for mode in ("widen", "inside"):
            with self.subTest(modo=mode):
                apart, dz = self.measure(90.0, mode)
                self.assertLessEqual(apart, 1e-9)
                self.assertLessEqual(dz, 1e-9)

    def test_turned_it_stays_within_a_millimetre(self) -> None:
        """RF-032-04 (el error de la rejilla, medido y dicho): con el frente girado 10° respecto de la rejilla, el asiento en la cara de la rejilla se aparta del de la
        vectorial ≤ 1 mm en celdas de 0,5 m (medido: 0,19 mm en «ampliar»; en celdas de 1 m, 5,9 mm), y las dos caras difieren ≤ 1 mm en la curva de nivel asentada."""
        for mode in ("widen", "inside"):
            with self.subTest(modo=mode):
                apart, dz = self.measure(80.0, mode)
                self.assertLessEqual(apart, 1e-3)
                self.assertLessEqual(dz, 1e-3)


class _Calibrated(unittest.TestCase):
    """El caso calibrado sin rampas y con una rampa por guía en el frente del primer avance, una vez por clase."""

    mode = "widen"
    x = WIDEN_X

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = base_case()
        cls.plain = fronts.calibrate_plan(cls.case.job)
        cls.job = with_guides(cls.case, ("f1", "a1", front_ramp(mode=cls.mode, x=cls.x)))
        cls.calibration = fronts.calibrate_plan(cls.job)
        cls.mdt = compose.compose(cls.job, cls.calibration)
        cls.plain_mdt = compose.compose(cls.case.job, cls.plain)

    def domain(self) -> np.ndarray:
        found = np.zeros(self.job.grid.shape, dtype=bool)
        for item in self.calibration.coordinates:
            found[item.window] = item.domain
        return found


class AdvanceGuideTest(_Calibrated):
    """RF-032-22 (DIFF-022j: RF-022-11 y RF-022-15) en «ampliar»."""

    def test_a_the_mdt_of_the_advance_carries_the_ramp_at_its_level(self) -> None:
        """RF-032-22, RF-022-15: en el MDT del primer avance, cada celda de la banda está a la cota de la rasante (≤ 10⁻⁹ m)."""
        (item,) = self.calibration.ramps
        cells = item.ramp.cells
        inside = np.asarray(cells.inside, dtype=bool)
        mdt = self.mdt.period("a1").mdt[cells.rows, cells.cols]
        self.assertGreater(int(inside.sum()), 1000)
        np.testing.assert_allclose(mdt[inside], np.asarray(cells.level, dtype=np.float64)[inside], rtol=0.0, atol=1e-9)

    def test_b_its_figures_come_out_by_advance(self) -> None:
        """RF-032-22, RF-032-19 y 20 por avance: la rampa sale con su frente y su periodo y con las cifras de ``PIT_GUIDE_FIGURES``, en su orden; sube de 1.066 a
        1.074 m al 10 %, va entera en desmonte (sin terraplén ni hallazgos) y el eje se aparta de la guía lo que pide la cara (2,63 m a mano: la guía está a mitad de
        la subida)."""
        (item,) = self.calibration.ramps
        self.assertEqual((item.front, item.period, item.code), ("f1", "a1", "r1"))
        self.assertEqual(tuple(item.values), pit_guide_report.FIGURE_KEYS)
        values = item.values
        self.assertAlmostEqual(values["des.pit_guide_z_start_m"], START, delta=1e-9)
        self.assertAlmostEqual(values["des.pit_guide_z_end_m"], TOP, delta=1e-9)
        self.assertAlmostEqual(values["des.pit_guide_gradient_max_pct"], 10.0, delta=1e-9)
        self.assertAlmostEqual(values["des.pit_guide_ramp_m"], 80.0, delta=1e-6)
        x_axis = lambda z: case_data.DOMAIN_X0 + self.plain.results[0].position_m - ((case_data.Z_REF - z) * RUN / PROFILE.h_m - PROFILE.berm_m) + 4.5  # noqa: E731
        self.assertAlmostEqual(values["des.pit_guide_deviation_m"], max(abs(x_axis(START) - WIDEN_X), abs(x_axis(TOP) - WIDEN_X)), delta=1e-6)
        self.assertGreater(values["des.pit_guide_cut_m3"], 0.0)
        self.assertEqual((values["des.pit_guide_fill_m3"], values["des.pit_guide_left_m3"]), (0.0, 0.0))
        self.assertEqual(item.ramp.findings, ())
        self.assertEqual(item.ramp.path.ramp_type, "guide")

    def test_c_the_extra_cut_is_what_the_mdt_loses(self) -> None:
        """RF-032-20 por avance: lo que la rampa excava de más es lo que baja el MDT del avance frente al del mismo plan sin ella (≤ 10⁻⁹ relativo)."""
        (item,) = self.calibration.ramps
        lost = self.plain_mdt.period("a1").net_m3 - self.mdt.period("a1").net_m3
        self.assertAlmostEqual(lost, item.values["des.pit_guide_cut_m3"], delta=1e-9 * lost)

    def test_d_what_a_ramp_digs_stays_dug(self) -> None:
        """RF-022-11 con la DIFF-022j: lo que excava la rampa del primer avance sigue excavado en los siguientes (cada excavación es el mínimo de la suya sin rampas y la del
        avance anterior), y ninguna sube de la anterior."""
        job = self.job
        before = whole(job, self.calibration, 0)
        for index in range(1, len(job.plan.periods)):
            with self.subTest(periodo=index):
                now = whole(job, self.calibration, index)
                plain = whole(job, self.plain, index)
                np.testing.assert_array_equal(now, np.minimum(plain, before))
                self.assertTrue(bool(np.all(now <= before)))
                before = now
        dug = whole(job, self.calibration, 0) < whole(job, self.plain, 0)
        self.assertTrue(bool(np.all(whole(job, self.calibration, 1)[dug] < whole(job, self.plain, 0)[dug])))

    def test_e_nothing_changes_outside_the_domain_of_the_front(self) -> None:
        """RF-022-11 (cada frente actúa en su dominio): fuera del dominio del frente, el MDT del avance es la partida bit a bit, aunque los bancos que retroceden lleguen a su
        borde."""
        outside = ~self.domain()
        mdt = self.mdt.period("a1").mdt
        np.testing.assert_array_equal(mdt[outside], self.job.start[outside])
        changed = whole(self.job, self.calibration, 0) != whole(self.job, self.plain, 0)
        self.assertTrue(bool(changed.any()))

    def test_f_the_positions_are_those_without_ramps_and_the_extra_cut_counts_in_what_is_reached(self) -> None:
        """RF-022-12 (spec 032, T31; decisión menor de la sesión principal, revisable): las posiciones y los objetivos son los del frente sin rampas (la rampa se inserta tras calibrar y
        no recalibra), pero **su desmonte de más cuenta en lo alcanzado** del periodo (≤ 10⁻⁹ relativo en m³) y, como lo saca de la tolerancia del 0,01 %, sale el aviso
        ``res.advance_ramp_off_target`` del avance, con la rampa; sin rampas, ``ramps`` vacío y ningún aviso."""
        self.assertEqual([(item.front, item.period, item.position_m, item.target) for item in self.calibration.results],
                         [(item.front, item.period, item.position_m, item.target) for item in self.plain.results])
        (item,) = self.calibration.ramps
        cut = item.values["des.pit_guide_cut_m3"]
        first, plain = self.calibration.results[0], self.plain.results[0]
        self.assertAlmostEqual(first.reached - plain.reached, cut, delta=1e-9 * cut)
        self.assertGreater(abs(first.diff), self.job.plan.effective_tolerance_pct / 100.0 * first.period_target)
        warned = [finding for finding in self.calibration.findings if finding.code == "res.advance_ramp_off_target"]
        self.assertEqual([(finding.front, finding.period, finding.values["ramp"]) for finding in warned], [("f1", "a1", "R1")])
        self.assertIn("R1", warned[0].text("es"))
        for later, before in zip(self.calibration.results[1:], self.plain.results[1:], strict=True):
            self.assertGreaterEqual(later.reached, before.reached)
        self.assertEqual(self.plain.ramps, ())
        self.assertFalse([finding for finding in self.plain.findings if finding.code == "res.advance_ramp_off_target"])


class InsideGuideTest(_Calibrated):
    """RF-032-22 en «dentro»: la rampa del frente sobre lo que se deja."""

    mode = "inside"
    x = INSIDE_X

    def test_the_ramp_is_left_on_the_advance(self) -> None:
        """RF-032-11 en el frente: nada baja del MDT sin la rampa, nada sube de la partida del avance, la banda va a su rasante y lo que se deja es lo que sube el MDT."""
        (item,) = self.calibration.ramps
        values = item.values
        self.assertEqual(values["des.pit_guide_cut_m3"], 0.0)
        self.assertGreater(values["des.pit_guide_left_m3"], 0.0)
        self.assertEqual(values["des.pit_guide_fill_m3"], 0.0)
        with_ramp = self.mdt.period("a1").mdt
        plain = self.plain_mdt.period("a1").mdt
        self.assertTrue(bool(np.all(with_ramp >= plain)))
        self.assertTrue(bool(np.all(with_ramp <= self.job.start)))
        cells = item.ramp.cells
        inside = np.asarray(cells.inside, dtype=bool)
        np.testing.assert_allclose(with_ramp[cells.rows, cells.cols][inside], np.asarray(cells.level, dtype=np.float64)[inside], rtol=0.0, atol=1e-9)
        gained = self.mdt.period("a1").net_m3 - self.plain_mdt.period("a1").net_m3
        self.assertAlmostEqual(gained, values["des.pit_guide_left_m3"], delta=1e-9 * gained)


SHORT_YEARS = (1.0, 0.5, 1.0, 1.0)
"""Los años de los periodos del caso de la rampa traída: el segundo, de medio año, para que el frente avance más que el desvío (5 m) y menos que lo que excava la rampa del primero
(8,10 m en el caso: su desmonte sigue en la cara del segundo)."""


class CarriedTest(unittest.TestCase):
    """RF-032-22, RF-032-04 (spec 032, T33): la rampa del primer avance traída al segundo, con su guía llevada a la cara del segundo, en un frente que avanza más que el desvío y con
    la rampa del primero cruzando el mismo tramo de cara."""

    def carried(self, azimuth: float, mode: str, x: float, *, target: Any = None) -> tuple[Any, float, Any]:
        """La guía de la rampa del primer avance (en la x local ``x``, tres vértices) llevada al segundo (``design.pit_guide_front.carried_guide_steps``) con las excavaciones sin
        rampas del caso con el frente de azimut ``azimuth``, lo que avanzó el frente y el caso."""
        case = case_data.make_case(magnitude="m3", production=100000.0, tolerance_pct=0.01, years=SHORT_YEARS, azimuth=azimuth)
        plain = fronts.calibrate_plan(case.job)
        advanced = plain.results[1].position_m - plain.results[0].position_m
        job = case.job
        domain = np.zeros(job.grid.shape, dtype=bool)
        for item in plain.coordinates:
            domain[item.window] = item.domain
        line = np.array([[x, 15.0], [x, 60.0], [x, 105.0]]) + ORIGIN
        given = job.front_input("f1")
        found = run(front_module.carried_guide_steps(front_ramp("r1", mode=mode, x=x), line, job.grid, source=whole(job, plain, 0),
                                                     target=whole(job, plain, 1) if target is None else target, ground=job.start, final=given.final, domain=domain,
                                                     height_m=PROFILE.h_m, face_deg=PROFILE.face_deg, berm_m=PROFILE.berm_m, anchor_m=PROFILE.anchor_m, span_m=advanced + 20.0))
        return found, advanced, case

    def test_a_each_vertex_moves_toward_the_rock_the_distance_between_the_faces(self) -> None:
        """RF-032-04, RF-032-22: cada vértice se mueve por su normal hacia la roca (aquí, al este) la distancia entre las caras generales del frente en los dos avances a la cota de su
        rasante: lo que avanzó el frente (8,10 m) con el frente alineado con la rejilla (≤ 10⁻⁹ m) y lo que avanzó entre cos 10° con el frente girado 10° (≤ 1 mm; medido: 0,02 mm),
        en «ampliar» y en «dentro»."""
        for azimuth, tolerance in ((90.0, 1e-9), (80.0, 1e-3)):
            for mode, x in (("widen", WIDEN_X), ("inside", INSIDE_X)):
                with self.subTest(azimut=azimuth, modo=mode):
                    found, advanced, _case = self.carried(azimuth, mode, x)
                    self.assertTrue(found.moved)
                    self.assertTrue(bool(found.measured.all()))
                    expected = advanced / math.cos(math.radians(90.0 - azimuth))
                    np.testing.assert_allclose(found.shifts, expected, rtol=0.0, atol=tolerance)
                    np.testing.assert_allclose(found.points[:, 0] - (np.array([x, x, x]) + ORIGIN[0]), expected, rtol=0.0, atol=tolerance)
                    np.testing.assert_allclose(found.points[:, 1], np.array([15.0, 60.0, 105.0]) + ORIGIN[1], rtol=0.0, atol=1e-9)

    def test_b_without_the_faces_at_the_level_of_the_ramp_the_guide_is_kept(self) -> None:
        """RF-032-22: si el avance siguiente no tiene la cara a la cota de la rampa (aquí, nada excavado), la guía queda como está."""
        case = case_data.make_case(magnitude="m3", production=100000.0, tolerance_pct=0.01, years=SHORT_YEARS)
        found, _advanced, _case = self.carried(90.0, "widen", WIDEN_X, target=np.array(case.job.start))
        self.assertFalse(found.moved)
        np.testing.assert_array_equal(found.points, np.array([[WIDEN_X, 15.0], [WIDEN_X, 60.0], [WIDEN_X, 105.0]]) + ORIGIN)
        np.testing.assert_array_equal(found.shifts, np.zeros(3))

    def test_c_the_ramp_brought_to_the_next_advance_seats_on_its_face_without_ramps(self) -> None:
        """RF-032-04, RF-032-22 (spec 032, T33, *Hecho cuando*): la rampa del primer avance traída al segundo con su guía llevada a su cara **se calcula**, aunque el desmonte de la del
        primero (que cruza el mismo tramo de cara y sigue excavado) llegue a la cara del segundo: se asienta en la cara del frente **sin ninguna rampa por guía**, con el eje dentro del
        desvío (el mismo apartamiento que la del primero, 2,63 m) y los radios ≥ Rmín; cada celda de su banda va a su rasante en la excavación del segundo y, fuera de ella, lo excavado
        por la del primero sigue excavado (donde su banda pisa lo que bajó la del primero, al arrancar, lo rellena: 0,92 m³, sin hallazgo)."""
        found, advanced, case = self.carried(90.0, "widen", WIDEN_X)
        self.assertGreater(advanced, 5.0, "el frente avanza más que el desvío")
        shared = layer_of(((WIDEN_X, 15.0), (WIDEN_X, 105.0)), found.points[[0, 2]] - ORIGIN)
        job = dataclasses.replace(case.job, ramps=(model.AdvanceGuide("f1", "a1", front_ramp("r1", layer=shared)),
                                                  model.AdvanceGuide("f1", "a2", front_ramp("r2", layer=shared, feature="guía 2"))))
        calibration = fronts.calibrate_plan(job)
        first, second = calibration.ramps
        self.assertEqual((second.period, second.code), ("a2", "r2"))
        reached = whole(job, calibration, 0) < whole(job, fronts.calibrate_plan(case.job), 0)
        self.assertTrue(bool((reached & (whole(job, fronts.calibrate_plan(case.job), 1) > whole(job, calibration, 0))).any()),
                        "el desmonte de la rampa del primero llega más allá de la cara del segundo")
        self.assertLessEqual(second.values["des.pit_guide_deviation_m"], 5.0)
        self.assertAlmostEqual(second.values["des.pit_guide_deviation_m"], first.values["des.pit_guide_deviation_m"], delta=1e-6)
        self.assertGreaterEqual(second.values["des.pit_guide_radius_min_m"], road().min_radius_m)
        cells = second.ramp.cells
        inside = np.asarray(cells.inside, dtype=bool)
        np.testing.assert_allclose(whole(job, calibration, 1)[cells.rows, cells.cols][inside], np.asarray(cells.level, dtype=np.float64)[inside], rtol=0.0, atol=1e-9)
        band = np.zeros(job.grid.shape, dtype=bool)
        band[cells.rows, cells.cols] = inside
        self.assertTrue(bool(np.all((whole(job, calibration, 1) <= whole(job, calibration, 0))[~band])), "fuera de su banda, lo excavado sigue excavado")
        self.assertEqual(second.ramp.findings, (), "lo que su banda rellena donde bajó la del primero (0,92 m³) queda bajo la tolerancia del terraplén")


CROWN_FLOOR = 1091.0
"""La final del caso de la coronación (m): un frente de un banco y medio (1.100 → 1.094 → 1.091 m)."""


class CrownTest(unittest.TestCase):
    """RF-032-03 y RF-032-04 en el frente (spec 032, T22; CE-032-07): una rampa del fondo a la **coronación** (la cota del terreno, 1.100 m) en un frente de celdas de 2 m con la
    final a 1.091 m, en «ampliar» (al 12 %, con un rellano de arranque de 10 m y el caballón rebajado a 6 m; una pista de sección 12 m; valores inventados)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.grid = gis_grid.Grid(case_data.ORIGIN_X, case_data.ORIGIN_Y + case_data.SIZE_M, 2.0, 2.0, 60, 60)
        cls.case = case_data.make_case(magnitude="m3", production=20000.0, tolerance_pct=0.01, final=np.full(cls.grid.shape, CROWN_FLOOR), grid=cls.grid,
                                       years=(1.0, 1.0))
        cls.plain = fronts.calibrate_plan(cls.case.job)
        x = case_data.DOMAIN_X0 + cls.plain.results[0].position_m - 1.0
        cls.layer = layer_of(((x, 15.0), (x, 105.0)))

    def ramp(self, top: float) -> Any:
        values = {"type": "guide", "gradient_pct": 12.0, "road_profile": "pista_ancha", "guide": {"layer": LAYER, "feature": "guía 1"},
                  "levels": {"start": "floor", "top": top}, "landings": {"intermediate": [{"station": 0.0, "length": 10.0}], "final": None},
                  "deviation_m": 10.0, "margin_m": 0.5, "mode": "widen", "hump_m": 6.0}
        ramp = pit_ramp_def.check_ramp("R1", "r1", values, max_gradient_pct=12.0, road_profile_name="PISTA ANCHA")
        road = road_profiles.RoadProfile("pista_ancha", "PISTA ANCHA", 3.0, 3.0, 0.5, 2.5, 12.0, 5.0, 10.0, 30.0, 15.0, 53.0, 31.0, 48.0, "Pista de transporte")
        return front_module.FrontRamp(ramp, self.layer, LAYER, road)

    def test_a_ramp_to_the_crown_seats_and_the_floor_reaches_the_crown_by_it(self) -> None:
        """RF-032-03, RF-032-04, CE-032-07: la tope en la cota del terreno (la cresta más alta del frente: donde su cara llega al terreno; la celda excavada más alta queda a 1.094,4 m)
        se admite y se asienta (la cara general por los pies sigue por encima del terreno: el terreno sin excavar no es semilla), la rampa acaba a 1.100 m sin terraplén y, en el MDT
        del avance, la accesibilidad de la 017 (14 %, 4 m) desde el fondo llega a la coronación; sin la rampa, no sale del fondo."""
        job = dataclasses.replace(self.case.job, ramps=(model.AdvanceGuide("f1", "a1", self.ramp(case_data.GROUND)),))
        calibration = fronts.calibrate_plan(job)
        (item,) = calibration.ramps
        self.assertEqual(item.values["des.pit_guide_z_end_m"], case_data.GROUND)
        self.assertEqual(item.values["des.pit_guide_fill_m3"], 0.0)
        floor_end = case_data.DOMAIN_X0 + self.plain.results[0].position_m - 7.0
        entry, crown = ((case_data.DOMAIN_X0 + floor_end) / 2.0, 60.0), (100.0, 60.0)
        row, col = int((case_data.SIZE_M - crown[1]) // 2.0), int(crown[0] // 2.0)
        for label, surface, reaches in (("sin rampa", compose.compose(self.case.job, self.plain).period("a1").mdt, False),
                                        ("con rampa", compose.compose(job, calibration).period("a1").mdt, True)):
            with self.subTest(label):
                outcome = road_access.access(road_data.access_job(self.grid, surface, [entry]))
                self.assertEqual(bool(outcome.reachable[row, col]), reaches)
                self.assertEqual(outcome.z_max_m, case_data.GROUND if reaches else CROWN_FLOOR)

    def test_b_a_top_above_the_ground_is_refused_with_the_ground_as_the_crest(self) -> None:
        """RF-032-03: por encima del terreno, la tope se rechaza (``des.pit_guide_top_above_crest``) con la cresta más alta en la cota del terreno."""
        job = dataclasses.replace(self.case.job, ramps=(model.AdvanceGuide("f1", "a1", self.ramp(case_data.GROUND + 0.5)),))
        with self.assertRaises(messages.DesignError) as caught:
            fronts.calibrate_plan(job)
        self.assertEqual(caught.exception.code, "des.pit_guide_top_above_crest")
        self.assertIn("1100 m", caught.exception.text)


FILL_YEARS = (1.0, 0.25, 1.0, 1.0)
"""Los años de los periodos del caso de la rampa en terraplén: el segundo, de un cuarto de año, para que el frente avance menos (4,23 m) que lo que la banda de una rampa en «dentro»
se aparta de su cara hacia el hueco (el margen y la sección, 8,5 m): la banda queda sobre lo que excavó el primero, por debajo de su rasante."""


class RampFindingsTest(unittest.TestCase):
    """RF-032-16, 18, 22 y 23 (spec 032, T32): los hallazgos y las líneas de la rampa por guía de un avance."""

    @classmethod
    def setUpClass(cls) -> None:
        case = case_data.make_case(magnitude="m3", production=100000.0, tolerance_pct=0.01, years=FILL_YEARS)
        plain = fronts.calibrate_plan(case.job)
        cls.advanced = plain.results[1].position_m - plain.results[0].position_m
        cls.job = with_guides(case, ("f1", "a2", front_ramp("r2", mode="inside", x=INSIDE_X + cls.advanced)))
        cls.calibration = fronts.calibrate_plan(cls.job)
        cls.plain = plain

    def setUp(self) -> None:
        self.addCleanup(i18n.set_language, i18n.language())
        i18n.set_language("es")

    def test_a_a_ramp_on_fill_gives_its_finding_with_the_ones_of_the_plan(self) -> None:
        """RF-032-16, RF-032-22: la rampa en «dentro» del segundo avance, sobre lo que excavó el primero, va en terraplén: su hallazgo (el de ``pit_guide_report.check``, con la tolerancia de
        D-8) sale con los del plan como ``res.advance_ramp_fill`` del frente y del avance, con la longitud, las abscisas y el volumen de su tramo (``FrontGuided.fills``), su lugar y su texto
        (la rampa, el avance, la longitud, el volumen y la tolerancia); su tipo, «Rampa por guía en terraplén»; y su fila de ``res_afn_`` lleva la longitud y el volumen. Sin rampas, ninguno."""
        self.assertLess(self.advanced, 8.5)
        (item,) = self.calibration.ramps
        (finding,) = item.ramp.findings
        (stretch,) = item.ramp.fills
        self.assertEqual(finding.kind, pit_model.FindingKind.RAMP_FILL)
        self.assertEqual(finding.value, stretch.volume_m3)
        self.assertGreater(stretch.volume_m3, 100.0)
        self.assertGreater(stretch.length_m, 10.0)
        found = [entry for entry in self.calibration.findings if entry.code == "res.advance_ramp_fill"]
        self.assertEqual(len(found), 1)
        (entry,) = found
        self.assertEqual((entry.front, entry.period, entry.severity), ("f1", "a2", "warning"))
        self.assertEqual((entry.length_m, entry.volume_m3), (stretch.length_m, stretch.volume_m3))
        self.assertEqual(entry.place, tuple(float(value) for value in finding.place))
        text = entry.text("es")
        for part in ("«R2»", "«Frente 1 · A2»", "en terraplén", i18n.format_number(stretch.length_m, 2), i18n.format_number(stretch.volume_m3, 1), "0,50 m"):
            self.assertIn(part, text)
        self.assertNotIn("res.", entry.text("en"))
        self.assertEqual(plan_findings.type_text("res.advance_ramp_fill"), "Rampa por guía en terraplén")
        (row,) = [row for row in advance_layer.finding_rows(self.calibration.findings) if row.code == "res.advance_ramp_fill"]
        self.assertEqual((row.advance, row.front, row.length_m, row.volume_m3, row.place), ("a2", "f1", stretch.length_m, stretch.volume_m3, entry.place))
        self.assertEqual(row.text, text)
        self.assertFalse([entry for entry in self.plain.findings if entry.code.startswith(("res.advance_ramp_fill", "res.advance_ramp_berm"))])

    def test_b_a_berm_left_narrow_by_the_ramp_gives_its_finding(self) -> None:
        """RF-032-18, RF-032-22: la berma que la rampa deja estrecha (``FindingKind.BERM_WIDTH`` de ``check``) sale como ``res.advance_ramp_berm_narrow`` del frente y del avance, con el
        banco, el ancho que queda y el de su perfil en el texto; su tipo, «Berma estrechada por una rampa por guía»."""
        (item,) = self.calibration.ramps
        place = (500_030.25, 4_400_040.75)
        narrow = pit_model.Finding(pit_model.FindingKind.BERM_WIDTH, 2.25, 3.5, place, 2, detail="R2")
        ramp = fronts.AdvanceRamp(item.front, item.period, dataclasses.replace(item.ramp, findings=(narrow,), fills=()))
        (entry,) = fronts._guide_findings(self.job, (ramp,))
        self.assertEqual((entry.code, entry.front, entry.period, entry.place, entry.length_m, entry.volume_m3), ("res.advance_ramp_berm_narrow", "f1", "a2", place, None, None))
        text = entry.text("es")
        for part in ("«R2»", "banco 2", "2,25 m", "3,50 m", i18n.format_number(500_030.25, 2)):
            self.assertIn(part, text)
        self.assertEqual(plan_findings.type_text("res.advance_ramp_berm_narrow"), "Berma estrechada por una rampa por guía")
        self.assertEqual(fronts._guide_findings(self.job, ()), ())

    def test_c_its_axis_and_band_are_the_lines_of_the_layer_of_the_plan(self) -> None:
        """RF-032-23 (spec 032, T32): ``design.pit_guide_front.ramp_lines`` da el eje de la rampa (sus estaciones, con la rasante en la Z) y, tras él, el anillo de su banda (cerrado, a los
        semianchos de cada estación) en el orden de las capas de cortas; ``reserves.advance_layer.ramp_rows`` las numera en el plan con el frente, el periodo y la rampa por su nombre; sin rampas,
        ninguna fila."""
        (item,) = self.calibration.ramps
        lines = front_module.ramp_lines(item.ramp)
        self.assertEqual([line.kind for line in lines], ["ramp", "band"])
        np.testing.assert_array_equal(lines[0].points, item.ramp.path.axis)
        self.assertFalse(lines[0].closed)
        self.assertIsNone(lines[0].z_m)
        self.assertTrue(lines[1].closed)
        self.assertAlmostEqual(lines[0].length_m, float(item.values["des.pit_guide_axis_m"]), delta=0.01)  # la poligonal de las estaciones frente al eje con sus arcos
        width = 2.0 * float(np.mean(item.ramp.path.half_width_m))
        self.assertAlmostEqual(lines[1].length_m, 2.0 * lines[0].length_m + 2.0 * width, delta=0.5)
        rows = advance_layer.ramp_rows(self.job, self.calibration)
        self.assertEqual([(row.front, row.front_name, row.period, row.period_name, row.ramp, row.ramp_name, row.kind, row.ordinal) for row in rows],
                         [("f1", "Frente 1", "a2", "A2", "r2", "R2", "ramp", 1), ("f1", "Frente 1", "a2", "A2", "r2", "R2", "band", 2)])
        self.assertEqual({row.bench for row in rows}, {item.ramp.path.bench})
        self.assertEqual(advance_layer.ramp_rows(self.job, self.plain), ())


class RejectionTest(unittest.TestCase):
    """Los rechazos (UI-09: nada se calcula) y los errores del programa."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = base_case()

    def test_a_guide_outside_what_the_advance_digs_is_refused(self) -> None:
        """RF-032-03 en el frente: en «dentro», una guía que sale de lo excavado en el avance (al este de su cresta) se rechaza con su lugar. En
        «ampliar» (spec 0.8, DIFF-032f; T37) puede salir de lo excavado dentro de la corta final: ``tests/unit/design/test_pit_guide_widen_out.py``."""
        job = with_guides(self.case, ("f1", "a1", front_ramp(mode="inside", line=((32.8, 50.0), (80.0, 50.0)))))
        with self.assertRaises(messages.DesignError) as caught:
            fronts.calibrate_plan(job)
        self.assertEqual(caught.exception.code, "des.pit_guide_outside")

    def test_ramps_that_touch_are_refused(self) -> None:
        """H-4 de la 032 en el frente: dos rampas del mismo avance cuyas bandas se tocan se rechazan, con las dos."""
        line = ((WIDEN_X, 15.0), (WIDEN_X, 105.0))
        shared = layer_of(line, ((WIDEN_X + 2.0, 15.0), (WIDEN_X + 2.0, 105.0)))
        job = with_guides(self.case, ("f1", "a1", front_ramp("r1", layer=shared)), ("f1", "a1", front_ramp("r2", layer=shared, feature="guía 2")))
        with self.assertRaises(messages.DesignError) as caught:
            fronts.calibrate_plan(job)
        self.assertEqual(caught.exception.code, "des.pit_guide_ramps_cross")

    def test_a_ramp_of_an_advance_the_plan_lacks_is_a_programming_error(self) -> None:
        """Una rampa de un frente o un periodo que el plan no tiene, o dos con el mismo código, son errores del programa (la preparación rechaza antes)."""
        with self.assertRaises(ValueError):
            with_guides(self.case, ("f9", "a1", front_ramp()))
        with self.assertRaises(ValueError):
            with_guides(self.case, ("f1", "a9", front_ramp()))
        with self.assertRaises(ValueError):
            with_guides(self.case, ("f1", "a1", front_ramp()), ("f1", "a2", front_ramp()))
        with self.assertRaises(TypeError):
            model.AdvanceGuide("f1", "a1", object())


if __name__ == "__main__":
    unittest.main()
