# SPDX-License-Identifier: GPL-3.0-or-later
"""Calcular el plan de avances por pasos, con progreso y cancelación (spec 022, T30; HU-022-2; RF-022-12 a 24 de punta a punta y RF-022-29; plan 022 §5.3.2 y §5.4 A8 a A14; ADR-0034; CE-022-03 a 06).

Sobre el proyecto de la cantera de ``tests.support.quarry_fixtures`` con la rejilla de 2 m (el de ``milestone_advance_prepare``: tres fases A, B y C, la partida a 1.100 m y la final a 1.020 m, un relleno
en el periodo 1 y una escombrera en el 2, la restaurada, un contorno fijado y la columna de ocho unidades): ``advance_run.advance_calculate_steps`` encadena la calibración (T14 y T15), la escritura de
cada excavación y su cubicación con la 011 (T22), la capacidad y el déficit con K (T18 y T25), la composición de cada MDT (T16 y T17) con su escritura temporal, las áreas «a dos estados» (T23), las
comprobaciones (T19), los momentos (T24) y las toneladas (T25), **sin escribir nada en el proyecto**.

Lo que se comprueba: el resumen coincide **bit a bit** con las mismas piezas llamadas sin el envoltorio sobre el mismo trabajo (las posiciones también con el caso sin proyecto de ``advance_case``); el
aviso de capacidad sale **antes** de componer la primera topografía y no impide crear; un frente que agota su dominio da un cálculo que **no se puede crear**, con la causa (RF-022-13); cerrar el
generador en cada fase, o un fallo, dejan el proyecto idéntico y ningún temporal; mismas entradas, mismos bits; las entradas no cambian; nunca más de un MDT en memoria; el dominio sin conexión con el
arranque se avisa con lo que mide el evaluador de la calibración; y la conversión de los hallazgos geométricos a ``AdvanceFinding`` con su avance, su frente y su lugar.

**Paso «hito» (T63; B-2, DIFF-022g; plan 022 §7.4, errata del 28/11/2026):** esta prueba con proyecto era ``test_advance_steps.py`` y pasó a ``milestone_advance_steps.py``: el «verde» (``tools/check.py``) no la descubre y la ejecuta el paso «hito» de ``--completo`` (la publicación lo pide siempre), para que el coste de la 022 en el «verde» no pase de ≈ +15 s. Se conservan todas sus pruebas y las citas de sus requisitos. Lo que no necesita proyecto (FindingTest (sin proyecto)) se quedó en ``test_advance_steps.py``, en el «verde».
"""

from __future__ import annotations

import dataclasses
import gc
import hashlib
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

from tests.support import advance_case as ac
from tests.support import phases_project as pp
from tests.support import quarry_fixtures as qfx
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.unit.reserves import milestone_advance_prepare as prep

advance_run = import_geoblender("reserves.advance_run")
advance_store = import_geoblender("reserves.advance_store")
calibrate = import_geoblender("reserves.advance_calibrate")
compose = import_geoblender("reserves.advance_compose")
figures = import_geoblender("reserves.advance_figures")
fronts_mod = import_geoblender("reserves.advance_fronts")
tonnage_mod = import_geoblender("reserves.advance_tonnage")
check_mod = import_geoblender("design.advance_check")
model = import_geoblender("reserves.plan_model")
messages = import_geoblender("reserves.messages")
volumes = import_geoblender("reserves.volumes")
gis_reader = import_geoblender("gis.geotiff.reader")
core_params = import_geoblender("core.params")
res_params = import_geoblender("reserves.params")

PERIODS = ("a1", "a2", "a3", "a4")


def drain(steps: Any) -> list[Any]:
    """Todos los ``Progress`` de ``steps``."""
    return list(steps)


def array_digest(*arrays: np.ndarray) -> str:
    digest = hashlib.sha256()
    for array in arrays:
        digest.update(np.ascontiguousarray(array, dtype=np.float64).tobytes())
    return digest.hexdigest()


def inputs_digest(job: Any) -> str:
    """La huella de todo lo que lee el trabajo (las entradas no cambian)."""
    arrays = [job.start, *(item.final for item in job.fronts), *(item.start_xy for item in job.fronts), *(item.surface for item in job.fills), *job.bases.values()]
    if job.restored is not None:
        arrays.append(job.restored)
    return array_digest(*arrays)


class StepsCase(prep.PrepareCase):
    """El proyecto de la cantera (rejilla de 2 m) y un sitio temporal fuera de él para lo que escribe el cálculo."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(prefix="gba-")
        self.addCleanup(folder.cleanup)
        self.scratch = Path(folder.name)

    def folder(self, name: str) -> Path:
        path = self.scratch / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def full_plan(self, **changes: Any) -> Any:
        """Dos frentes 50/50 (A y B), relleno en A1, escombrera en A2, restauración y un contorno fijado de F1 en A2."""
        return self.store(self.make_plan(fronts=2, **changes))

    def prepared(self, plan: Any, **changes: Any) -> Any:
        return self.prepare(plan, contours="gis_fea_av_contornos", **changes)

    def run_steps(self, prepared: Any, name: str = "run", **keywords: Any) -> tuple[list[Any], Any]:
        """Todos los pasos del cálculo y su resultado (el último paso)."""
        steps = drain(advance_run.advance_calculate_steps(prepared, directory=self.folder(name), **keywords))
        self.assertTrue(steps)
        return steps, steps[-1].result

    def listing(self, folder: Path) -> list[str]:
        return sorted(path.name for path in folder.rglob("*") if path.is_file())


class CalculateTest(StepsCase):
    """El resumen de un plan de 4 periodos × 2 frentes con relleno, escombrera, restauración y un contorno fijado."""

    @classmethod
    def write_surfaces(cls) -> None:
        """Las de la clase base y una restaurada a 1.050 m: con la de 1.030 m el frente no excava tan hondo y no hay nada que restaurar."""
        super().write_surfaces()
        fx.write_grids(cls.project, [("restaurada_media", cls.raster(np.full(cls.grid.shape, 1050.0)))], message="Restaurada a 1.050 m")
        cls.clock.advance(minutes=1)

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls("test_nothing_is_written_in_the_project")  # una instancia para armar el plan con los ayudantes de la clase base
        cls.plan = probe.store(probe.make_plan(fronts=2, restore_lag_m=5.0))
        cls.prepared_plan = probe.prepare(cls.plan, contours="gis_fea_av_contornos", restored=prep.dataset("restaurada_media"))
        cls.keep = tempfile.TemporaryDirectory(prefix="gba-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.entered = inputs_digest(cls.prepared_plan.job)
        cls.steps = drain(advance_run.advance_calculate_steps(cls.prepared_plan, directory=Path(cls.keep.name)))
        cls.calculation = cls.steps[-1].result
        # la misma pasada con un presupuesto minúsculo (un paso por unidad de trabajo): se ve cada mensaje y nunca hay más de un MDT esperando
        cls.fine = []
        cls.peak = 0
        gc.collect()
        others = sum(1 for found in gc.get_objects() if isinstance(found, compose.PeriodMdt) and found.mdt is not None)  # los que **otras** pruebas del mismo proceso tienen vivos (el paso «motor» las junta)
        for number, item in enumerate(advance_run.advance_calculate_steps(cls.prepared_plan, budget_s=1e-9, directory=Path(cls.keep.name) / "fine")):
            cls.fine.append(item)
            if item.phase in ("advance_compose", "advance_mdt", "advance_areas", "advance_checks") and number % 4 == 0:
                gc.collect()
                cls.peak = max(cls.peak, sum(1 for found in gc.get_objects() if isinstance(found, compose.PeriodMdt) and found.mdt is not None) - others)
        cls.fine[-1].result.discard()

    def test_the_summary_is_the_pipeline_without_the_envelope_bit_by_bit(self) -> None:
        """RF-022-12, 15, 20, 22, 23, 24 (CE-022-03, CE-022-05): el resumen de «Calcular» coincide **bit a bit** con T14 a T25 llamadas una a una sobre el mismo trabajo: las posiciones, lo alcanzado y el
        objetivo; las fechas; el hash de cada excavación y de cada MDT escrito; las tablas de cada avance; los pasos del MDT; las áreas; los momentos y las toneladas."""
        job = self.prepared_plan.job
        calc = self.calculation
        self.assertIsInstance(calc, advance_run.AdvanceCalculation)
        self.assertTrue(calc.creatable)
        direct = fronts_mod.calibrate_plan(job)
        self.assertEqual(calc.outcome.results, direct.results)
        self.assertEqual(calc.outcome.dates, direct.dates)
        self.assertTrue(any(item.fixed for item in calc.outcome.results))
        source = self.prepared_plan.sources[volumes.START].header
        other = self.folder("direct")
        paths = figures.temporary_paths(other)
        figs = figures.cubicate(job, direct, crs=source.crs, vertical=source.vertical, grid_paths=paths, sources=dict(self.prepared_plan.sources))
        self.assertEqual([(item.period, item.role, item.digest) for item in calc.figures.grids], [(item.period, item.role, item.digest) for item in figs.grids])
        self.assertEqual([item.rows for item in calc.figures.tables], [item.rows for item in figs.tables])
        mdts = compose.compose(job, direct)
        self.assertEqual(calc.outcome.steps, mdts.steps)
        surface = [item for item in calc.outcome.grids if item.role == "surface"]
        self.assertEqual([item.period for item in surface], list(PERIODS))
        for item, found in zip(surface, mdts.periods, strict=True):
            self.assertTrue(np.array_equal(gis_reader.read_geotiff(item.path).values, found.mdt, equal_nan=True))
        self.assertEqual([item.role for item in calc.outcome.grids], ["excavation"] * 4 + ["surface"] * 4)
        self.assertEqual(calc.areas, figures.areas(job, direct, mdts))
        self.assertEqual([(item.period, item.restored_m2, item.restored_period_m2, item.transition_m2, item.net_m3) for item in calc.mdt.periods],
                         [(item.period, item.restored_m2, item.restored_period_m2, item.transition_m2, item.net_m3) for item in mdts.periods])
        self.assertGreater(calc.mdt.periods[-1].restored_m2, 0.0)
        phases = tuple(item.name for item in job.phases)
        moments = figures.moments(job, figs, crs=source.crs, vertical=source.vertical, grid_paths=paths, tolerance_pct=self.prepared_plan.stages_tolerance_pct,
                                  sources=dict(self.prepared_plan.sources))
        self.assertEqual(calc.moments.figures(), moments.figures())
        self.assertEqual([(item.phase, item.cut, item.fill) for item in calc.moments.phases], [(item.phase, item.cut, item.fill) for item in moments.phases])
        self.assertEqual(len(calc.moments.phases), len(phases) + 1)
        tons = tonnage_mod.advance_tonnage(tonnage_mod.volume_rows(figs), job.column, job.params, figures.fill_capacities(job), plan=job.plan.code,
                                           period_names={item.code: item.shown for item in job.plan.periods})
        self.assertEqual(calc.tonnage.rows(), tons.rows())
        self.assertEqual(calc.tonnage.figures(), tons.figures())
        self.assertEqual(calc.capacity, tons.capacity)

    def test_the_positions_are_those_of_the_case_without_a_project(self) -> None:
        """RF-022-12, 14 (CE-022-03): las posiciones, lo alcanzado y el objetivo del plan de dos frentes 50/50 con el contorno fijado en A2 son los del caso sin proyecto de ``advance_case``."""
        fronts = (ac.FrontSpec("f1", (ac.rect_phase("A", 10.0, 110.0),), 50.0), ac.FrontSpec("f2", (ac.rect_phase("B", 110.0, 210.0),), 50.0))
        fixed = prep.case_job(fronts, self.grid, fixed=(("f1", "a2", 0.0, 50.0, 0.0, 120.0),))
        expected = fronts_mod.calibrate_plan(fixed.job)
        self.assertEqual(prep.positions(self.calculation.calibration), prep.positions(expected))
        self.assertEqual([(item.front, item.period) for item in self.calculation.outcome.results],
                         [(front, period) for period in PERIODS for front in ("f1", "f2")])

    def test_the_summary_carries_what_the_dialog_shows(self) -> None:
        """RF-022-12, 20, 23, 24: por frente y periodo la posición, lo alcanzado, el objetivo y la diferencia (en t y en %); las fechas de fin y los años; lo restaurado y las áreas por fase; el aviso de
        capacidad con su déficit; los momentos; y la magnitud del plan."""
        calc = self.calculation
        outcome = calc.outcome
        self.assertEqual((outcome.plan, outcome.magnitude), (self.plan.code, "t"))
        for item in outcome.results:
            if not item.fixed and item.evaluations:  # el que espera tras un fijado que ya pasa de su objetivo (D-9; T58: la cresta del fijado queda 3,25 m por delante de su borde) no se calibra
                self.assertLessEqual(abs(item.diff), self.plan.effective_tolerance_pct / 100.0 * item.period_target + 1e-9)
            self.assertEqual(item.diff, item.reached - item.target)
        self.assertEqual([item.period for item in outcome.dates], list(PERIODS))
        self.assertEqual([item.years for item in outcome.dates], [1.0] * 4)
        self.assertEqual(outcome.dates[0].start.isoformat(), "2027-01-01")
        self.assertEqual([item.period for item in calc.areas.periods], list(PERIODS))
        self.assertIn("A", {item.phase for item in calc.areas.periods[0].phases})
        deficits = [item for item in outcome.findings if item.code == "res.advance_capacity_deficit"]
        self.assertTrue(deficits)
        self.assertTrue({item.period for item in deficits} <= set(PERIODS))
        self.assertGreater(calc.capacity.period("a1").deficit_m3, 0.0)
        self.assertIsNotNone(calc.moments.total)
        self.assertIsNone(calc.reason)
        self.assertEqual(calc.findings, outcome.findings)

    def test_the_capacity_warning_comes_before_the_first_surface_is_composed_and_does_not_block(self) -> None:
        """RF-022-20, 29 (A12): el aviso de capacidad y de déficit (con K) sale en el progreso **antes** de que empiece la composición de la primera topografía, con el texto del hallazgo; es un aviso
        (``creatable`` sigue verdadero) y ``res.advance_no_capacity`` sale en el periodo que no declara nada y tiene estéril."""
        phases = [item.phase for item in self.steps]
        first_compose = phases.index("advance_compose")
        warned = [number for number, item in enumerate(self.steps) if item.phase == "advance_capacity" and "déficit" in item.message]
        self.assertTrue(warned)
        self.assertLess(warned[0], first_compose)
        self.assertTrue(all(number < first_compose for number in warned))
        self.assertTrue(self.calculation.creatable)
        codes = {(item.code, item.period) for item in self.calculation.findings}
        self.assertIn(("res.advance_capacity_deficit", "a1"), codes)
        self.assertIn(("res.advance_no_capacity", "a3"), codes)

    def test_each_step_names_the_period_and_the_front_and_the_bar_only_goes_forward(self) -> None:
        """RF-022-29: el progreso es **por periodo y frente** (la calibración lo dice en su mensaje), la barra solo avanza, termina en el total y solo el último paso lleva el resultado."""
        messages_seen = [item.message for item in self.fine]
        self.assertTrue(any("«F1»" in text and "«A2»" in text for text in messages_seen), "ningún mensaje nombra el frente F1 y el periodo A2")
        self.assertTrue(any("«F2»" in text and "«A4»" in text for text in messages_seen))
        self.assertTrue(any("MDT" in text and "«A3»" in text for text in messages_seen))
        done = [item.done for item in self.steps]
        self.assertEqual(done, sorted(done))
        self.assertEqual(done[-1], self.steps[-1].total)
        self.assertTrue(all(item.total == self.steps[0].total for item in self.steps))
        self.assertTrue(all(item.result is None for item in self.steps[:-1]))
        order = [item.phase for item in self.steps]
        firsts = [order.index(name) for name in dict.fromkeys(order)]
        self.assertEqual(firsts, sorted(firsts))
        self.assertEqual(list(dict.fromkeys(order))[:3], ["advance_calibrate", "advance_figures", "advance_tonnage"])

    def test_the_geometric_findings_come_with_period_front_and_place(self) -> None:
        """RF-022-18, 19 (CE-022-06): la pared del borde de la escombrera (10 m sobre celdas de 2 m: 78,7° contra los 75° de la cara más 1° de tolerancia) sale como hallazgo del periodo A2, sin frente
        (la escombrera está fuera de los dominios de los frentes), con su lugar en absolutas, su área y su texto; nada se corrige y todos son avisos de ``res.advance_*``."""
        def inside(item: Any) -> bool:
            x, y = item.place
            return 258.0 + qfx.BASE[0] <= x <= 302.0 + qfx.BASE[0] and 18.0 + qfx.BASE[1] <= y <= 62.0 + qfx.BASE[1]

        found = [item for item in self.calculation.findings if item.code == "res.advance_wall" and inside(item)]
        self.assertEqual([item.period for item in found], ["a2"])
        wall = found[0]
        self.assertEqual(wall.front, "")
        self.assertGreater(wall.area_m2, 0.0)
        # los cosidos del borde de cada dominio (la pared entre lo excavado y el terreno natural) son del frente de cuyo dominio son
        edges = {item.front for item in self.calculation.findings if item.code == "res.advance_wall" and item.period in ("a1", "a3", "a4")}
        self.assertEqual(edges, {"f1", "f2"})
        self.assertIn("Avance «A2»", wall.text("es"))
        self.assertIn("Advance «A2»", wall.text("en"))
        self.assertTrue(all(item.code.startswith("res.advance_") and item.severity == "warning" for item in self.calculation.findings))
        self.assertEqual([item.code for item in self.calculation.findings if item.code == "res.advance_mdt_rises"], [])

    def test_only_one_mdt_lives_in_memory_and_nothing_is_kept_in_the_result(self) -> None:
        """RNF-022-06, RF-022-15: cada MDT se escribe a su temporal al recibirlo y no se guarda: en ningún paso de la composición hay más de uno en memoria y el resultado no lleva ninguno."""
        self.assertGreater(len(self.fine), len(self.steps))
        self.assertLessEqual(self.peak, 1)
        self.assertTrue(all(item.mdt is None for item in self.calculation.mdt.periods))

    def test_the_temporaries_are_the_calculations_and_discard_removes_them(self) -> None:
        """RF-022-29, RF-011-25: los temporales (cada excavación y cada MDT con su hash) son de quien recibe el resultado y ``discard`` los borra todos; no se escribe nada en el proyecto."""
        folder = self.folder("discard")
        calc = drain(advance_run.advance_calculate_steps(self.prepared_plan, directory=folder))[-1].result
        names = self.listing(folder)
        self.assertEqual(len(names), 8, names)
        self.assertTrue(all(item.path.is_file() for item in calc.outcome.grids))
        self.assertTrue(all(item.digest is not None for item in calc.outcome.grids))
        self.assertTrue(all(item.path.stat().st_size < 25 * 1024 * 1024 for item in calc.outcome.grids))
        self.assertUntouched()
        calc.discard()
        self.assertEqual(self.listing(folder), [])
        calc.discard()

    def test_the_same_inputs_give_the_same_bits_and_the_inputs_do_not_change(self) -> None:
        """RF-022-12, 15: dos cálculos de las mismas entradas dan el mismo resultado bit a bit (resultados, hashes de cada excavación y de cada MDT, los bytes de los ficheros, hallazgos, áreas, momentos
        y toneladas) y las entradas del trabajo (partida, finales, rellenos, restaurada, bases, arranques) no cambian."""
        again = drain(advance_run.advance_calculate_steps(self.prepared_plan, directory=self.folder("again")))[-1].result
        first = self.calculation
        self.assertEqual(inputs_digest(self.prepared_plan.job), self.entered)
        self.assertEqual(again.outcome.results, first.outcome.results)
        self.assertEqual([(item.role, item.digest) for item in again.outcome.grids], [(item.role, item.digest) for item in first.outcome.grids])
        self.assertEqual([item.path.read_bytes() for item in again.outcome.grids], [item.path.read_bytes() for item in first.outcome.grids])
        self.assertEqual(again.outcome.findings, first.outcome.findings)
        self.assertEqual(again.areas, first.areas)
        self.assertEqual(again.moments.figures(), first.moments.figures())
        self.assertEqual(again.tonnage.rows(), first.tonnage.rows())
        self.assertEqual(again.outcome.steps, first.outcome.steps)
        again.discard()

    def test_nothing_is_written_in_the_project(self) -> None:
        """RF-022-29, RF-011-25: calcular no deja nada en el proyecto (la huella de toda su carpeta y las filas de parámetros son las de antes) ni crea ninguna operación."""
        self.assertUntouched()


class CloseTest(StepsCase):
    """Esc a mitad (cerrar el generador) y un fallo no dejan nada."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls("test_closing_without_a_directory_removes_the_one_it_made")
        cls.plan = probe.store(probe.make_plan(fronts=2))
        cls.prepared_plan = probe.prepare(cls.plan, contours="gis_fea_av_contornos")

    def test_closing_at_every_phase_leaves_the_project_identical_and_no_temporary(self) -> None:
        """RF-022-29, RF-011-25: cerrar el generador en el primer paso de **cada fase** (calibrar, escribir y cubicar las excavaciones, toneladas y capacidad, pesos de las fases, componer el MDT, escribir el
        MDT, áreas, comprobaciones y momentos) deja el proyecto idéntico (huella de su carpeta y de sus filas de parámetros) y la carpeta de temporales sin ningún fichero."""
        folder = self.folder("full")
        full = drain(advance_run.advance_calculate_steps(self.prepared_plan, budget_s=1e-9, directory=folder))  # un paso por unidad de trabajo: el mismo número de pasos con cualquier carga
        full[-1].result.discard()
        order = [item.phase for item in full]
        phases = list(dict.fromkeys(order))
        self.assertGreaterEqual(len(phases), 8, phases)
        for phase in phases:
            for offset in (0, 1):
                number = order.index(phase) + offset
                if number >= len(full) - 1:
                    continue
                with self.subTest(phase=phase, step=number):
                    target = self.folder(f"close_{phase}_{offset}")
                    steps = advance_run.advance_calculate_steps(self.prepared_plan, budget_s=1e-9, directory=target)
                    for _ in range(number + 1):
                        next(steps)
                    steps.close()
                    self.assertEqual(self.listing(target), [])
                    self.assertUntouched()

    def test_closing_without_a_directory_removes_the_one_it_made(self) -> None:
        """RF-022-29: sin carpeta de temporales se crea una en la del sistema y cerrar a mitad (con ya algo escrito) la borra entera."""
        base = self.folder("system")
        with mock.patch.object(tempfile, "tempdir", str(base)):
            steps = advance_run.advance_calculate_steps(self.prepared_plan)
            seen = 0
            for item in steps:
                seen += 1
                if item.phase == "advance_checks":
                    break
            self.assertGreater(seen, 5)
            steps.close()
        self.assertEqual([path for path in base.iterdir()], [])
        self.assertUntouched()

    def test_a_failure_in_the_middle_leaves_nothing_either(self) -> None:
        """RF-022-29, RF-011-25: un fallo a mitad (aquí, al comprobar el avance A3) sube tal cual y no deja ninguna excavación, ningún MDT ni nada en el proyecto."""
        folder = self.folder("failure")
        calls = {"count": 0}
        original = check_mod.check_steps

        def failing(*args: Any, **kwargs: Any) -> Any:
            calls["count"] += 1
            if calls["count"] == 3:
                raise RuntimeError("fallo sembrado")
            return original(*args, **kwargs)

        with mock.patch.object(advance_run, "check_steps", failing):
            with self.assertRaises(RuntimeError):
                drain(advance_run.advance_calculate_steps(self.prepared_plan, directory=folder))
        self.assertEqual(calls["count"], 3)
        self.assertEqual(self.listing(folder), [])
        self.assertUntouched()


class RejectionTest(StepsCase):
    """Lo que impide crear el plan (RF-022-13): se dice y no se crea nada."""

    def test_a_front_that_exhausts_its_domain_is_not_creatable_and_says_why(self) -> None:
        """RF-022-13: si un frente no alcanza su objetivo (aquí, 5 Mt por año en un dominio que da mucho menos) el cálculo termina con ``creatable`` falso y la causa (``res.advance_domain_exhausted``: el
        frente, el periodo, lo alcanzable y el objetivo), sin resultado, sin repartir la diferencia en otro periodo o frente y sin dejar ningún temporal."""
        plan = self.store(self.make_plan(fronts=1, production_t=5_000_000.0))
        steps, calc = self.run_steps(self.prepare(plan), "exhaust")
        self.assertFalse(calc.creatable)
        self.assertIsNone(calc.outcome)
        self.assertEqual(calc.reason.code, "res.advance_domain_exhausted")
        self.assertIn("«F1»", calc.reason.text)
        self.assertEqual(calc.findings, ())
        self.assertEqual(self.listing(self.scratch / "exhaust"), [])
        self.assertTrue(all(item.result is None for item in steps[:-1]))
        self.assertEqual(steps[-1].done, steps[-1].total)
        self.assertUntouched()

    def test_a_jump_of_a_whole_bench_is_not_creatable_either(self) -> None:
        """RF-022-13: el salto de un banco entero que pasa de la tolerancia (un frente cuyo objetivo cae en el hueco de una berma: ``res.advance_jump``) tampoco se puede crear: misma forma, con la causa."""
        plan = self.store(self.make_plan(fronts=1))
        prepared = self.prepare(plan)
        with mock.patch.object(advance_run, "calibrate_plan_steps", side_effect=messages.ResError("res.advance_jump", obj="Frente «F1»", field="x", value=1.0, front="F1", period="A1", diff=2.0, unit="t")):
            _steps, calc = self.run_steps(prepared, "jump")
        self.assertFalse(calc.creatable)
        self.assertEqual(calc.reason.code, "res.advance_jump")

    def test_the_domain_without_a_connection_to_the_start_is_warned_with_what_the_evaluator_measures(self) -> None:
        """RF-022-10, 13 (A9 bis): un frente por distancia cuyo dominio tiene una parte sin camino desde el arranque (la fase C, a 100 m de A) da el aviso ``res.advance_domain_unreachable`` con el frente y los
        m² que mide ``KernelEvaluator.unreachable_m2``; el cálculo sigue y se puede crear."""
        plan = self.make_plan(fronts=1)
        front = dataclasses.replace(plan.front("f1"), mode="distance", azimuth_deg=None, start="gis_fea_av_punto", domain=("A", "C"))
        by_distance = self.store(self.derived(plan, "Por distancia", fronts=(front,)))
        prepared = self.prepare(by_distance)
        _steps, calc = self.run_steps(prepared, "unreachable")
        self.assertTrue(calc.creatable)
        found = [item for item in calc.findings if item.code == "res.advance_domain_unreachable"]
        self.assertEqual(len(found), 1)
        steps = calibrate.KernelEvaluator.prepare(prepared.job, "f1")
        try:
            while True:
                next(steps)
        except StopIteration as stop:
            evaluator = stop.value
        self.assertGreater(evaluator.unreachable_m2, 0.0)
        self.assertEqual(found[0].area_m2, evaluator.unreachable_m2)
        self.assertEqual((found[0].front, found[0].values["front"]), ("f1", "F1"))
        self.assertIsNotNone(found[0].place)
        self.assertIn("«F1»", found[0].text("es"))
        self.assertEqual([item for item in calc.findings if item.code == "res.advance_domain_unreachable"], found)
        calc.discard()
        self.assertUntouched()

    def test_a_berm_of_less_than_three_cells_is_warned_once_per_front_and_not_once_per_bench_or_period(self) -> None:
        """RF-022-19 (A-5): con celdas de 2 m y la berma de 3,5 m del perfil (1,75 celdas) la comprobación de bermas estrechas no se ejecuta; el cálculo lo dice con **un** aviso por frente
        (``res.advance_berm_unchecked``: sin periodo, el frente, la berma y la celda), no uno por banco ni por periodo; se lee en español y en inglés y el cálculo sigue y se puede crear."""
        plan = self.full_plan()
        prepared = self.prepared(plan)
        self.assertEqual((prepared.job.grid.dx, [item.profile.berm_m for item in prepared.job.fronts]), (2.0, [3.5, 3.5]))
        _steps, calc = self.run_steps(prepared, "berm_unchecked")
        self.assertTrue(calc.creatable)
        found = [item for item in calc.findings if item.code == "res.advance_berm_unchecked"]
        self.assertEqual(sorted(item.front for item in found), sorted(item.front for item in prepared.job.fronts), "uno por frente")
        self.assertEqual({item.period for item in found}, {""}, "de todo el plan, no de un periodo")
        self.assertTrue(all(item.severity == "warning" and item.place is None for item in found))
        first = found[0]
        for language, words in (("es", ("3,50 m", "menos de 3 celdas", "2,00 m", "no se ha podido comprobar")), ("en", ("3.50 m", "less than 3 cells", "2.00 m", "could not be checked"))):
            text = first.text(language)
            for word in words:
                self.assertIn(word, text, language)
            self.assertNotIn("res.advance", text)
        self.assertEqual(len([item for item in calc.findings if item.code == "res.advance_berm_narrow"]), 0, "la comprobación de bermas estrechas no se ejecutó")
        calc.discard()
        self.assertUntouched()

    def test_a_berm_of_three_cells_or_more_gives_no_unchecked_warning(self) -> None:
        """RF-022-19 (A-5): con la berma del perfil en 6 m (3 celdas de 2 m) la comprobación sí se ejecuta y no hay aviso; con una berma de 0 m (sin berma) tampoco."""
        prepared = self.prepared(self.full_plan())
        for berm in (6.0, 12.0, 0.0):
            fronts = tuple(dataclasses.replace(item, profile=dataclasses.replace(item.profile, berm_m=berm)) for item in prepared.job.fronts)
            job = dataclasses.replace(prepared.job, fronts=fronts)
            with self.subTest(berm=berm):
                self.assertEqual(advance_run.unchecked_berms(job), ())
        weak = dataclasses.replace(prepared.job.fronts[1], profile=dataclasses.replace(prepared.job.fronts[1].profile, berm_m=4.0))
        job = dataclasses.replace(prepared.job, fronts=(prepared.job.fronts[0], weak))
        self.assertEqual([item.front for item in advance_run.unchecked_berms(job)], [prepared.job.fronts[0].front, weak.front], "cada frente con el suyo")
        mixed = dataclasses.replace(prepared.job.fronts[0], profile=dataclasses.replace(prepared.job.fronts[0].profile, berm_m=6.0))
        job = dataclasses.replace(prepared.job, fronts=(mixed, weak))
        self.assertEqual([item.front for item in advance_run.unchecked_berms(job)], [weak.front], "solo el frente cuya berma no se comprueba")

    def test_the_stages_tolerance_is_read_with_the_plan(self) -> None:
        """RF-022-24: preparar lee la tolerancia de los momentos de la 011 (``res.stages_tolerance_pct``, con el valor por defecto de su definición si no tiene fila) y la lleva con su valor resuelto y entre las
        claves de que depende la operación."""
        plan = self.store(self.make_plan(fronts=1))
        prepared = self.prepare(plan)
        self.assertEqual(prepared.stages_tolerance_pct, 1.0)
        self.assertIn(res_params.STAGES_TOLERANCE, prepared.keys)
        self.assertIn(res_params.STAGES_TOLERANCE, prepared.values)
        self.assertUntouched()

    def test_a_calculation_needs_a_prepared_plan_and_a_positive_budget(self) -> None:
        """RF-022-29: lo que no es una preparación o un presupuesto no positivo son errores del programa y salen al llamar, sin hacer nada."""
        with self.assertRaises(TypeError):
            advance_run.advance_calculate_steps(object())  # type: ignore[arg-type]
        plan = self.store(self.make_plan(fronts=1))
        with self.assertRaises(ValueError):
            advance_run.advance_calculate_steps(self.prepare(plan), budget_s=0.0)
        self.assertUntouched()


if __name__ == "__main__":
    unittest.main()
