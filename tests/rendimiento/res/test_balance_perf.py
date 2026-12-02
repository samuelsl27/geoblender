# SPDX-License-Identifier: GPL-3.0-or-later
"""Rendimiento del balance de tierras (spec 031, T33; RNF-031-03 y RNF-031-05; plan 031 §7.3, ``tests/rendimiento/res``), con la forma de ``test_plan_perf.py`` (022) y de
``test_stockpiles_perf.py`` (016): el guion de medida de ``plan.md`` §7.3 («balance de 10 destinos × 20 periodos y K máximo por bisección de ≈ 40 evaluaciones») y lo que midieron la T14 y la T21,
convertidos en pruebas.

Se ejecuta con ``tools/check.py --rendimiento``, nunca en el «verde»: el Python de Blender (su numpy 2.3.4), en el PC de referencia de la spec 001 §5. Cada cifra se imprime en una línea
``RNF-031-nn: …`` con el equipo y el intérprete (``tools/check.py`` las recoge) y se compara con su presupuesto, **sin relajarlo** (mediana de 5, como la spec 031 §5).

**Datos** (``tests/support/dump_data.py``, T01, que no versiona ninguno): el caso aleatorio y repetible de RNF-031-03 (``scale_balance_case``: semilla 20261129, **10 destinos × 20 periodos × 10
unidades**, algunas sueltas, con los destinos abiertos y cerrados en periodos distintos), convertido en el ``BalanceJob`` de la preparación (``test_balance_prepare.job_of``: el plan con sus periodos
y aperturas, los volúmenes de cada cubicación ya hecha, la columna de materiales, los K y la capacidad de cada destino). **Sin proyecto**: las cubicaciones están hechas y leídas, que es lo que dice
el requisito («sobre cubicaciones ya hechas»); lo que cuesta leerlas del proyecto es de la preparación (``milestone_balance_*``).

- RNF-031-03 (:class:`ScaleTest`): el balance entero —los términos de cada periodo (A8), colocar por prioridad con arrastre (A9), el K máximo admisible de cada uno de los 20 periodos por
  bisección (A10), la tabla por periodo y acumulada con sus avisos (A11) y las filas y cifras que se guardan— ≤ 2 s (mediana de 5).
- RNF-031-05 (:class:`CallsTest`): cada llamada del hilo de Blender mientras se calcula el balance (cada ``next`` de ``calculate_steps`` con el presupuesto de la interfaz, 0,05 s: **un periodo por
  paso**) ≤ 0,2 s, y Esc a mitad (cerrar los pasos) ≤ 2 s sin dejar nada; y cada evaluación del aviso de los diálogos del K y de los porcentajes de la 011 (``balance_guard.closing_effect``, que
  ejecuta cada «Aceptar» del diálogo de un K: T32) con el caso a escala ≤ 0,2 s.

Lo que cuestan las órdenes reales dentro de Blender es de ``tests/rendimiento/blender/perf_dump.py``.
"""

from __future__ import annotations

import dataclasses
import gc
import statistics
import time
import unittest
from collections.abc import Callable
from typing import Any

from tests.support import dump_data as dd
from tests.support import dump_perf as dp
from tests.support import gis_perf
from tests.support.package import import_geoblender
from tests.unit.reserves import test_balance_place as bp
from tests.unit.reserves import test_balance_prepare as prepare

store = import_geoblender("reserves.balance_store")
guard = import_geoblender("reserves.balance_guard")
place_module = import_geoblender("reserves.balance_place")
params_module = import_geoblender("reserves.params")

BALANCE_BUDGET_S = 2.0  # RNF-031-03
CALL_BUDGET_S = 0.2  # RNF-031-05: cada llamada del hilo de Blender
CANCEL_BUDGET_S = 2.0  # RNF-031-05: Esc
STEP_BUDGET_S = 0.05  # el presupuesto de la interfaz de cada paso (``reserves.balance_store.STEP_BUDGET_S``)
RUNS = 5  # spec 031 §5: mediana de 5
MACHINE = gis_perf.MACHINE
number = gis_perf.number
count = gis_perf.count
report = gis_perf.report


def ms(value: float) -> str:
    return number(value * 1000.0, 1)


def median_of(runs: int, make: Callable[[], Any]) -> tuple[list[float], Any]:
    """``runs`` ejecuciones de ``make()`` (con la basura recogida antes de cada una): sus tiempos y el resultado de la última."""
    times: list[float] = []
    last = None
    for _ in range(runs):
        gc.collect()
        began = time.perf_counter()
        last = make()
        times.append(time.perf_counter() - began)
    return times, last


def line(times: list[float]) -> str:
    return gis_perf.median_line(times)


def scale_job() -> Any:
    """El ``BalanceJob`` del caso a escala: 10 destinos × 20 periodos × 10 unidades."""
    case = dd.scale_balance_case()
    assert (len(case.destinations), len(case.periods), len(case.units)) == (10, 20, 10)
    return prepare.job_of(case)


def near_closing_job() -> Any:
    """El caso a escala con la capacidad de los destinos aumentada (por bisección, el mismo factor para todos) lo justo para que **bajar todos los K un 10 %** cierre el balance (con los K de hoy
    sigue habiendo déficit): el aviso de los diálogos del K sale entero, con su efecto por parámetro. Sin esto, el caso aleatorio tiene un déficit de ≈ 2,3 Mm³ que ningún cambio razonable de K cierra."""
    job = scale_job()
    base = dict(job.params)
    lowered = {key: value * 0.9 if guard.is_hypothesis_key(key) else value for key, value in base.items()}

    def with_factor(factor: float) -> Any:
        return dataclasses.replace(job, capacities=tuple(dataclasses.replace(item, capacity_m3=item.capacity_m3 * factor) for item in job.capacities))

    def deficit(found: Any, params: dict[str, Any]) -> float:
        state = guard._evaluate(found, params)  # noqa: SLF001
        assert state is not None
        return float(state[1])

    low, high = 1.0, 20.0
    assert deficit(with_factor(high), lowered) <= 1e-9
    for _ in range(60):
        middle = (low + high) / 2.0
        low, high = (middle, high) if deficit(with_factor(middle), lowered) > 1e-9 else (low, middle)
    found = with_factor(high * 1.000001)
    assert deficit(found, base) > 1.0, "con los K de hoy el balance tiene que seguir con déficit"
    return found


class ScaleTest(unittest.TestCase):
    """RNF-031-03: el balance de 10 destinos × 20 periodos con su K máximo."""

    def test_the_balance_of_ten_destinations_by_twenty_periods_with_its_maximum_k_in_two_seconds(self) -> None:
        """RNF-031-03, RF-031-09, RF-031-11, RF-031-12, RF-031-15: el balance entero (términos, colocación por prioridad con arrastre, K máximo de cada uno de los 20 periodos, tabla por periodo
        y acumulada, avisos y las filas y cifras que se guardan) de 10 destinos × 20 periodos × 10 unidades sobre cubicaciones ya hechas: ≤ 2 s (mediana de 5)."""
        job = scale_job()
        times, outcome = median_of(RUNS, lambda: store.calculate(job))
        periods = len(job.plan.periods)
        self.assertEqual(periods, 20)
        self.assertEqual(len(outcome.table.rows), 2 * periods, "una fila del periodo y una acumulada por periodo")
        self.assertEqual(len(outcome.rows), len(store.calculate(job).rows), "mismas entradas, mismas filas")
        self.assertGreater(len(outcome.rows), 0)
        report(f"RNF-031-03: balance de {len(job.capacities)} destinos × {periods} periodos × {len(job.column.units) - 1} unidades sobre cubicaciones ya hechas (términos, colocación por prioridad "
               f"con arrastre, K máximo de los {periods} periodos por bisección, tabla por periodo y acumulada y {count(len(outcome.rows))} filas; sin proyecto; {MACHINE}): {line(times)}; "
               f"presupuesto {number(BALANCE_BUDGET_S, 0)} s")
        self.assertLessEqual(statistics.median(times), BALANCE_BUDGET_S)

    def test_the_closed_form_pieces_alone_cost_what_the_plan_estimated(self) -> None:
        """RNF-031-03: colocar por prioridad (``place``), el K máximo de los 20 periodos (``max_admissible_k_by_period``) y la tabla (``balance``) sobre los términos ya hechos, cada uno aparte (se
        anotan, sin presupuesto propio: el del balance entero es el de la otra prueba), y el K máximo de cada periodo es **el de la bisección a mano** en los que se comprueban."""
        case = dd.scale_balance_case()
        terms, capacities, openings = bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case)
        placed, _ = median_of(RUNS, lambda: place_module.place(terms, capacities, openings))
        kmax_times, every = median_of(RUNS, lambda: place_module.max_admissible_k_by_period(terms, capacities, openings))
        table_times, table = median_of(RUNS, lambda: place_module.balance(terms, capacities, openings, kmaxes=every))
        self.assertEqual(len(every), 20)
        self.assertEqual(len(table.rows), 40)
        checked = 0
        for index, item in enumerate(every):
            if item.state == "bounded" and index % 5 == 0:
                self.assertLessEqual(abs(item.kmax - dd.hand_kmax(case, index)), 1e-6)
                checked += 1
        self.assertGreater(checked, 0)
        states = {name: sum(item.state == name for item in every) for name in sorted({item.state for item in every})}
        report(f"RNF-031-03: las piezas del balance de 10 × 20 aparte: colocar por prioridad con arrastre, {line(placed)}; el K máximo de los 20 periodos (estados {states}), {line(kmax_times)}; "
               f"la tabla de 40 filas con el K máximo ya calculado, {line(table_times)}; {MACHINE}")
        self.assertLessEqual(statistics.median(placed) + statistics.median(kmax_times) + statistics.median(table_times), BALANCE_BUDGET_S)


class CallsTest(unittest.TestCase):
    """RNF-031-05: cada llamada del hilo de Blender del balance y Esc."""

    def test_every_step_of_the_calculation_is_one_call_of_the_thread_under_two_tenths_of_a_second(self) -> None:
        """RNF-031-05: llevar ``calculate_steps`` con el presupuesto de la interfaz (0,05 s) como el temporizador del modal: cada ``next`` (un periodo en cada paso) ≤ 0,2 s, en CPU del proceso con
        un tic del reloj descontado (la mejor de las 5 pasadas en pared se anota: la carga ajena solo empeora una medida) y el resultado, el mismo que sin pasos."""
        job = scale_job()
        runs = []
        for _ in range(RUNS):
            gc.collect()
            runs.append(dp.drive(store.calculate_steps(job, budget_s=STEP_BUDGET_S)))
        worst_cpu = max(run.longest_cpu_s for run in runs)
        best_wall = min(run.longest_s for run in runs)
        self.assertEqual(runs[-1].result.rows, store.calculate(job).rows)
        report(f"RNF-031-05: cada llamada del hilo de Blender del balance de 10 destinos × 20 periodos ({len(runs[-1].calls)} pasos, un periodo cada uno; {MACHINE}): la más larga de las {RUNS} "
               f"pasadas, {ms(worst_cpu)} ms de CPU (un tic del reloj, {ms(dp.CLOCK_TICK_S)} ms, descontado) y {ms(max(run.longest_s for run in runs))} ms de pared (la mejor pasada, "
               f"{ms(best_wall)} ms); presupuesto {ms(CALL_BUDGET_S)} ms")
        self.assertLessEqual(worst_cpu - dp.CLOCK_TICK_S, CALL_BUDGET_S)

    def test_esc_in_the_middle_closes_the_steps_at_once_and_leaves_nothing(self) -> None:
        """RNF-031-05: Esc a la mitad del cálculo (cerrar los pasos con medio balance hecho): la llamada más larga hasta entonces más lo que tarda en cerrar ≤ 2 s; las entradas no cambian (el
        mismo cálculo después da lo mismo) y el generador queda cerrado."""
        job = scale_job()
        reference = store.calculate(job).rows
        total = len(dp.drive(store.calculate_steps(job, budget_s=STEP_BUDGET_S)).calls)
        steps = store.calculate_steps(job, budget_s=STEP_BUDGET_S)
        longest = 0.0
        for _ in range(total // 2):
            began = time.perf_counter()
            next(steps)
            longest = max(longest, time.perf_counter() - began)
        began = time.perf_counter()
        steps.close()
        closing_s = time.perf_counter() - began
        with self.assertRaises(StopIteration):
            next(steps)
        self.assertEqual(store.calculate(job).rows, reference)
        report(f"RNF-031-05: Esc a la mitad del cálculo del balance de 10 × 20 ({total // 2} de {total} pasos): la llamada más larga {ms(longest)} ms más {ms(closing_s)} ms de cerrar = "
               f"{ms(longest + closing_s)} ms; presupuesto {number(CANCEL_BUDGET_S, 0)} s; {MACHINE}")
        self.assertLessEqual(longest + closing_s, CANCEL_BUDGET_S)

    def test_the_warning_of_the_k_dialogs_with_ten_destinations_by_twenty_periods_is_one_call_under_two_tenths_of_a_second(self) -> None:
        """RNF-031-05, RF-031-14 (T32): lo que hace cada «Aceptar» y cada cambio del valor tecleado de los diálogos del K y de los porcentajes (``balance_guard.closing_effect``: evaluar el balance
        vigente con el valor de hoy y con el propuesto, y con el viejo por cada parámetro que cambia) con 10 destinos × 20 periodos: ≤ 0,2 s por llamada (la peor de 5), con un K que **cruza** el cierre
        (el aviso sale) y con uno que no."""
        job = near_closing_job()
        base = dict(job.params)
        keys = [key for key in base if guard.is_hypothesis_key(key)]
        self.assertGreater(len(keys), 3)
        crossing = {**base, **{key: base[key] * 0.9 for key in keys}}
        self.assertTrue(guard.closing_effect(job, job, base, crossing), "bajar todos los K un 10 % no cierra el balance: no mide el aviso completo")
        one = {**base, keys[0]: base[keys[0]] * 1.001}
        slow = []
        for params in (crossing, one):
            times, found = median_of(RUNS, lambda params=params: guard.closing_effect(job, job, base, params))
            slow.append((max(times), len(found)))
        report(f"RNF-031-05: el aviso del K en los diálogos de la 011 con 10 destinos × 20 periodos ({len(keys)} K): un cambio de todos que cruza el cierre ({slow[0][1]} avisos), la peor de "
               f"{RUNS}, {ms(slow[0][0])} ms; uno que no lo cruza ({slow[1][1]} avisos), {ms(slow[1][0])} ms; presupuesto {ms(CALL_BUDGET_S)} ms; {MACHINE}")
        for spent, _found in slow:
            self.assertLessEqual(spent, CALL_BUDGET_S)


if __name__ == "__main__":
    unittest.main()
