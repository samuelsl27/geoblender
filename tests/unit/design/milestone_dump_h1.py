# SPDX-License-Identifier: GPL-3.0-or-later
"""HITO H1 del destino del estéril (spec 031, T17; HU-031-1, HU-031-3 y HU-031-4; RF-031-01 a 08 y 18, y las cifras de RF-031-19; CE-031-01, CE-031-02 y CE-031-05; plan 031 §7.1, §7.3 y §7.5).

El destino **sin Blender y sin proyecto**, de punta a punta y con las mismas piezas, en el mismo orden y por pasos, que usará ``des.dump`` (T18): la validación (A1), las celdas del perímetro, la
envolvente única (A2), la curva de capacidad (A3), el cierre a un volumen (A4), la capacidad perdida por restricciones (A5) y la comprobación de depresiones creadas (A6), más la capacidad de un relleno de
hueco por periodo (A7). Si la envolvente, el cierre, las depresiones o la colocación fallaran, todo lo del proyecto, las capas y la interfaz sería indistinguible de un fallo de la orden
(``tasks.md``, H1). Los datos, los de ``tests.support.dump_data``; las cuentas a mano y los oráculos, los de las pruebas de cada tarea (``test_dump_domain``, ``test_dump_closing``,
``test_dump_hole``, ``test_hydrology``): los hitos no repiten sus oráculos, los usan.

- **CE-031-01** (RF-031-01 a 04; T05 a T07): un destino cuadrado de 200 m sobre terreno llano con h = 9 m, α = 34°, B = 5 m (valores de prueba) da el volumen analítico de sus bancos y la curva de
  capacidad a ≤ 0,1 % con celdas de 2 m y de 1 m; ninguna celda se corta, nada sale del perímetro, ninguna cara pasa de α y el apoyo y el perímetro no cambian (hash).
- **CE-031-02** (RF-031-05; T08): pedido un volumen V, la superficie lo contiene a ≤ 0,1 % con el último banco parcial **solo en el interior** y su desplazamiento, el de la forma cerrada; un volumen
  mayor que la capacidad y uno de la «zona muerta» se rechazan sin elegir uno por la persona.
- **CE-031-05** (RF-031-07 y 08; T09 y T10): la balsa «sin relleno» y los intocables dentro del perímetro quedan con **0 m³** y con su capacidad perdida; una escombrera que cierra una vaguada da
  la depresión **creada** con su volumen y su cota de desborde, **sin desagüe ficticio** (la fosa propia del apoyo no cuenta, el borde del dato es el desagüe y un sumidero declarado vacía la charca).
- **RF-031-02 y 06** (T05): lo que no vale se rechaza con la capa, el destino, el campo y el valor; el tope superado pide confirmación y nada se crea sin ella.
- **RF-031-18** (T11): un relleno de hueco por periodos: capacidad 0 antes de excavar, la de cada periodo contra el cálculo a mano, el prisma entero al acabar y nada donde la excavación sigue.
- **La determinación y las entradas**: las mismas entradas dan los mismos bits y ninguna entrada cambia (hash); lo que se calcula por pasos es lo que se calcula de una vez y ningún paso pasa de 0,2 s (RNF-031-05).
- **Las cifras de §7.3**, medidas y anotadas en el informe de salida (:class:`MeasuresTest`): el *priority-flood* (250.000 y 1.000.000 celdas), la comprobación de depresiones de un destino de 50 ha en
  3,2 M celdas y el cálculo de ese destino (celdas, envolvente exacta, curva, cierre y capacidad perdida), con los presupuestos de la spec.

**Lo que este hito no cubre** (y qué tarea lo cubre): los requisitos 13, 17 y 20 a 24 de la spec (la operación, la cascada, el estado por periodo, las capas, la vista y la interfaz: T18 a T32); los bancos
privados (CE-031-06 y CE-031-07: T35 y T36) y el ensayo con personas (CE-031-08: T38); el balance (``milestone_balance_h1.py``); el cierre al volumen **en un relleno de hueco** y la capacidad
perdida por periodo de un hueco (hallazgo 3 de la T11: no está hecha); y el coste de 20 periodos y de 10 destinos a escala completa, de la T33.

Paso «hito» (P-15): monta rejillas de 3,2 M celdas y pasa de 1 s; el «verde» (``tools/check.py``) no lo descubre y lo ejecuta el paso «hito» de ``--completo``.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import sys
import time
import unittest
from collections.abc import Iterator
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support import dump_perf
from tests.support.package import import_geoblender
from tests.unit.design import test_dump_domain as td
from tests.unit.design import test_dump_hole as hole_tests
from tests.unit.design import test_hydrology as hydro_tests
from tests.unit.design.test_dump_closing import analytic_partial

domain = import_geoblender("design.dump_domain")
hole_mod = import_geoblender("design.dump_hole")
hydro = import_geoblender("design.hydrology")
model = import_geoblender("design.dump_model")
surface_mod = import_geoblender("design.dump_surface")
grid_mod = import_geoblender("gis.grid")

REPORT: list[str] = []
"""Las cifras medidas, para el informe de salida."""
ABS = td.ABS
E_M = 0.02
"""``res.verify.min_thickness_m`` (0,02 m, ADOPTADO, 012): el espesor mínimo y la profundidad mínima de una depresión (P-9)."""
TOLERANCE = 1e-3
"""CE-031-01 y CE-031-02 (D-9): el volumen a ≤ 0,1 %."""
STEP_BUDGET_S = 0.2
"""RNF-031-05: cada llamada del hilo de Blender ≤ 0,2 s (con la ejecución en un solo hilo y sin carga ajena; los pasos reales son de ≤ 0,05 s)."""
B_M = dd.PROFILE.berm_m
CROWNS = (1009.0, 1018.0, 1027.0, 1036.0, 1045.0)
BUDGET_DESTINATION_S = 30.0
BUDGET_CLOSING_S = 15.0
BUDGET_DEPRESSIONS_S = 10.0
"""Los presupuestos de la spec: RNF-031-01 (un destino de 50 ha, ≤ 30 s en disco local), RNF-031-02 (el cierre a un volumen, ≤ 15 s) y RNF-031-04 (las depresiones sobre 3,2 M celdas, ≤ 10 s)."""


def tearDownModule() -> None:
    """El informe corto del H1 (a la salida de errores)."""
    print("\nINFORME H1 DEL DESTINO (T17):\n  " + "\n  ".join(REPORT), file=sys.stderr)


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(repr((array.shape, str(array.dtype))).encode())
        sha.update(np.ascontiguousarray(array).tobytes())
    return sha.hexdigest()


def drive(steps: Iterator[Any]) -> tuple[Any, float, int]:
    """El resultado de un generador de pasos (el ``result`` del último ``Progress``), el paso más largo (s: lo que tarda un ``next``) y cuántos hubo."""
    longest, count, last = 0.0, 0, None
    iterator = iter(steps)
    while True:
        began = time.perf_counter()
        try:
            last = next(iterator)
        except StopIteration:
            break
        longest = max(longest, time.perf_counter() - began)
        count += 1
    assert last is not None
    return last.result, longest, count


def square_job(cell: float = 2.0, *, crown_m: float | None = None, balsa: bool = False, untouchables: bool = False, **spec: Any) -> Any:
    """El destino de 200 m (``dump_data.PERIMETER``) sobre terreno llano en una rejilla de ``cell`` metros; ``balsa`` pone la zona «sin relleno» y ``untouchables`` los dos intocables de la 012."""
    n = round(dd.FLAT_ROWS * dd.CELL_M / cell)
    grid = grid_mod.Grid(ABS[0], ABS[1] + n * cell, cell, cell, n, n)

    def mask(rect: dd.Rect) -> np.ndarray:
        return dd.rect_mask(rect, n, n, cell)

    zones = (model.RestrictionZone(dd.ZONES[0].code, mask(dd.ZONES[0].rect)),) if balsa else ()
    untouchable = mask(dd.ZONES[1].rect) | mask(dd.ZONES[2].rect) if untouchables else np.zeros(grid.shape, dtype=bool)
    return model.DumpJob(spec=td.make_spec(max_crown_m=crown_m, metric="exact", **spec), grid=grid, support=np.full(grid.shape, dd.GROUND_M), profile=td.make_profile(), perimeters=td.PERIMETERS,
                         fill_allowed=np.ones(grid.shape, dtype=bool), untouchable=untouchable, zones=zones, min_thickness_m=E_M)


@dataclasses.dataclass(frozen=True, slots=True)
class Flow:
    """Lo que da el cálculo de un destino con las piezas de ``des.dump``, por pasos: las celdas, la envolvente, la curva, la capacidad perdida, el cierre (si se pidió un volumen), la superficie de la
    rejilla entera y la comprobación de depresiones; con el paso más largo de todos."""

    job: Any
    cells: Any
    envelope: Any
    curve: tuple[Any, ...]
    lost: Any
    closing: Any
    surface: np.ndarray
    check: Any
    longest_step_s: float
    steps: int


def run_flow(job: Any, volume_m3: float | None = None, *, d_min_m: float = B_M, sinks: np.ndarray | None = None) -> Flow:
    """Valida, calcula las celdas, la envolvente, la curva, la capacidad perdida, el cierre al volumen (si se pide) y las depresiones creadas, **por pasos y en este orden**: lo que hará ``des.dump``."""
    domain.validate(job.spec, job.perimeters, job.grid, job.support)
    cells = domain.cells_of(job)
    envelope, longest, steps = drive(surface_mod.envelope_steps(cells, job.support, job.profile, job.spec.metric, name=job.spec.name))
    curve, step, count = drive(surface_mod.capacity_curve_steps(envelope, max_crown_m=job.spec.max_crown_m, min_thickness_m=job.min_thickness_m))
    longest, steps = max(longest, step), steps + count
    lost, step, count = drive(surface_mod.lost_capacity_steps(job, curve=curve))
    longest, steps = max(longest, step), steps + count
    closing = None
    if volume_m3 is None:
        surface = surface_mod.compose(envelope, job.support, job.spec.max_crown_m)
    else:
        closing, step, count = drive(surface_mod.close_to_volume_steps(envelope, curve, volume_m3, min_thickness_m=job.min_thickness_m, min_crest_distance_m=d_min_m, name=job.spec.name))
        longest, steps = max(longest, step), steps + count
        surface = closing.compose(job.support)
    check, step, count = drive(hydro.depression_check_steps(job.support, surface, job.grid, job.min_thickness_m, outlets=sinks))
    return Flow(job, cells, envelope, curve, lost, closing, surface, check, max(longest, step), steps + count)


def inside_mask(flow: Flow) -> np.ndarray:
    """``M`` en la rejilla entera: donde se puede rellenar."""
    whole = np.zeros(flow.job.grid.shape, dtype=bool)
    whole[flow.cells.window] = flow.cells.fill
    return whole


# --- CE-031-01: el cuadrado de 200 m ------------------------------------------------------------------------------------------------------------------


class Ce01SquareDumpTest(unittest.TestCase):
    """CE-031-01: el destino cuadrado de 200 m (h = 9, α = 34°, B = 5) por la cadena entera de ``des.dump`` con celdas de 2 m y de 1 m."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.jobs = {cell: square_job(cell) for cell in (2.0, 1.0)}
        cls.before = {cell: digest(job.support, job.perimeters[0][0]) for cell, job in cls.jobs.items()}
        cls.flows = {cell: run_flow(job) for cell, job in cls.jobs.items()}

    def test_a_valid_destination_is_accepted_and_nothing_it_reads_is_modified(self) -> None:
        """RF-031-01, RF-031-02: el destino válido pasa la validación y ni el apoyo ni el perímetro ni las máscaras cambian (hash) tras calcularlo entero."""
        for cell, flow in self.flows.items():
            with self.subTest(cell=cell):
                self.assertEqual(digest(flow.job.support, flow.job.perimeters[0][0]), self.before[cell])
                self.assertFalse(flow.job.support.flags.writeable)
                self.assertIsNone(domain.validate(flow.job.spec, flow.job.perimeters, flow.job.grid, flow.job.support))

    def test_the_volume_of_every_crown_is_the_analytic_volume_of_its_benches(self) -> None:
        """RF-031-03, CE-031-01: la cima (603.879,05 m³, la forma cerrada de los troncos de pirámide) y la coronación en cada ancla (1.009 a 1.045 m) dan el volumen analítico a ≤ 0,1 % con celdas de
        2 m y de 1 m; el corte frente al apoyo es < 1 m³ y nada se rellena fuera del perímetro."""
        wanted = {None: dd.frusta_volume(200.0, dd.PROFILE, None), **{crown: dd.frusta_volume(200.0, dd.PROFILE, crown) for crown in CROWNS}}
        self.assertAlmostEqual(wanted[None], 603879.05, delta=0.01)
        for cell, flow in self.flows.items():
            for crown, volume in wanted.items():
                with self.subTest(cell=cell, crown=crown):
                    fill, cut = surface_mod.fill_cut_m3(flow.envelope, crown)
                    self.assertLess(cut, 1.0)
                    self.assertLessEqual(abs(fill / volume - 1.0), TOLERANCE, f"{(fill / volume - 1.0) * 100:+.4f} %")
            REPORT.append(f"CE-031-01 ({cell:g} m): cima {surface_mod.fill_cut_m3(flow.envelope, None)[0] / wanted[None] - 1.0:+.4%} y 1.027 m "
                          f"{surface_mod.fill_cut_m3(flow.envelope, 1027.0)[0] / wanted[1027.0] - 1.0:+.4%} frente al analítico")

    def test_the_capacity_curve_is_the_analytic_one_by_anchor(self) -> None:
        """RF-031-04, RF-031-19, CE-031-01: la curva de capacidad tiene un punto por ancla (1.009 a 1.054 m, la cima) con el volumen del oráculo a ≤ 0,1 %, el área, la altura máxima y los bancos
        (cifras CALCULADO, no negativas y crecientes) y la capacidad máxima es su último volumen."""
        wanted = dd.capacity_curve(200.0, dd.PROFILE)
        for cell, flow in self.flows.items():
            with self.subTest(cell=cell):
                self.assertEqual([round(point.level_m, 9) for point in flow.curve], [round(row.crown_m, 9) for row in wanted])
                self.assertEqual([round(point.level_m, 9) for point in flow.curve], [1009.0, 1018.0, 1027.0, 1036.0, 1045.0, 1054.0])
                for point, row in zip(flow.curve, wanted, strict=True):
                    self.assertLessEqual(abs(point.volume_m3 / row.volume_m3 - 1.0), TOLERANCE, point.level_m)
                    self.assertGreater(point.area_m2, 0.0)
                    self.assertGreater(point.benches, 0)
                self.assertEqual([point.volume_m3 for point in flow.curve], sorted(point.volume_m3 for point in flow.curve))
                self.assertEqual([point.benches for point in flow.curve], sorted(point.benches for point in flow.curve))
                self.assertEqual(model.capacity_of(flow.curve), flow.curve[-1].volume_m3)
                self.assertLessEqual(abs(model.capacity_of(flow.curve) / dd.frusta_volume(200.0, dd.PROFILE, None) - 1.0), TOLERANCE)

    def test_the_surface_stays_inside_the_perimeter_and_no_face_is_steeper_than_alpha(self) -> None:
        """RF-031-03: ``S ≥ z`` en toda celda, fuera de lo que se rellena la superficie es el apoyo **bit a bit** y la inclinación entre celdas vecinas (8 vecinas) no pasa de ``tan α`` con la métrica
        exacta, con y sin coronación; el pie de la primera berma queda a la cota del apoyo (con celdas de 1 m, a 0,5, 2,5 y 4,5 m del pie)."""
        flow = self.flows[2.0]
        for crown in (None, 1027.0):
            found = surface_mod.compose(flow.envelope, flow.job.support, crown)
            self.assertTrue(np.all(found >= flow.job.support))
            outside = ~inside_mask(flow)
            self.assertTrue(np.array_equal(found[outside], flow.job.support[outside]))
            for shift, run in (((0, 1), 2.0), ((1, 0), 2.0), ((1, 1), 2.0 * math.sqrt(2.0)), ((1, -1), 2.0 * math.sqrt(2.0))):
                a = found[: found.shape[0] - shift[0], max(0, -shift[1]): found.shape[1] - max(0, shift[1])]
                b = found[shift[0]:, max(0, shift[1]): found.shape[1] - max(0, -shift[1])]
                self.assertLessEqual(float(np.abs(a - b).max()) / run, dd.PROFILE.tan_face + 1e-9, (crown, shift))
        fine = self.flows[1.0]
        apex = surface_mod.compose(fine.envelope, fine.job.support, None)
        row = dd.FLAT_ROWS
        for depth in (0.5, 2.5, 4.5):
            self.assertEqual(apex[row, int((dd.PERIMETER.x0 + depth) // 1.0)], dd.GROUND_M, depth)
        self.assertGreater(apex[row, int((dd.PERIMETER.x0 + 6.5) // 1.0)], dd.GROUND_M)

    def test_a_destination_on_flat_ground_creates_no_depression(self) -> None:
        """RF-031-08: una escombrera con forma de pirámide escalonada sobre terreno llano no crea ninguna depresión (la comprobación completa de ``des.dump``, sin desagüe ficticio ni nada creado)."""
        for cell, flow in self.flows.items():
            with self.subTest(cell=cell):
                self.assertEqual(flow.check.created, ())
                self.assertEqual(flow.lost.zones, ())
                self.assertEqual((flow.lost.lost_m3, flow.lost.lost_area_m2), (0.0, 0.0))


# --- CE-031-02: el volumen pedido ------------------------------------------------------------------------------------------------------------------


class Ce02RequestedVolumeTest(unittest.TestCase):
    """CE-031-02: el cierre a un volumen V por la cadena de ``des.dump`` con celdas de 2 m y de 1 m."""

    VOLUMES = ((160000.0, None, 1009.0), (350000.0, 1009.0, 1018.0), (500000.0, 1018.0, 1027.0), (570000.0, 1027.0, 1036.0))
    """El volumen pedido (m³) y las coronaciones entre las que cae (la primera, sobre el terreno: ``None`` no es una cota)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.flows = {cell: {volume: run_flow(square_job(cell, closing="volume", target_volume_m3=volume), volume) for volume, _low, _up in cls.VOLUMES} for cell in (2.0, 1.0)}
        cls.curve = {row.crown_m: row.volume_m3 for row in dd.capacity_curve(200.0, dd.PROFILE)}

    def test_the_requested_volume_is_contained_within_a_tenth_of_a_percent(self) -> None:
        """RF-031-05, CE-031-02: la superficie contiene V a ≤ 0,1 % (160.000, 350.000, 500.000 y 570.000 m³) con celdas de 2 m y de 1 m, en a lo sumo 14 evaluaciones de ``V(δ)``; el área, la altura
        y los bancos del cierre son cifras CALCULADO."""
        for cell, flows in self.flows.items():
            for volume, flow in flows.items():
                with self.subTest(cell=cell, volume=volume):
                    self.assertLessEqual(abs(flow.closing.volume_m3 / volume - 1.0), TOLERANCE)
                    self.assertLessEqual(flow.closing.evaluations, 14)
                    self.assertGreater(flow.closing.area_m2, 0.0)
                    self.assertGreater(flow.closing.height_max_m, 0.0)
                    self.assertGreaterEqual(flow.closing.benches, 1)
                    REPORT.append(f"CE-031-02 ({cell:g} m): V = {volume:,.0f} m³ → error {flow.closing.volume_m3 / volume - 1.0:+.4%}, δ = {flow.closing.shift_m:.2f} m, {flow.closing.evaluations} evaluaciones")

    def test_the_partial_bench_is_inside_and_its_shift_is_the_closed_form_one(self) -> None:
        """RF-031-05, CE-031-02: el último banco parcial va **solo en el interior** (δ ≥ 0, entre la coronación de abajo y la de arriba, ancla = la de abajo), el volumen del cierre es el de la forma cerrada
        del banco desplazado con su δ a ≤ 0,1 % y el δ está a menos de 0,5 m del analítico del volumen pedido."""
        for cell, flows in self.flows.items():
            for volume, low, up in self.VOLUMES[1:]:
                with self.subTest(cell=cell, volume=volume):
                    closing = flows[volume].closing
                    self.assertTrue(closing.partial)
                    self.assertGreater(closing.shift_m, 0.0)
                    self.assertEqual((closing.anchor_m, closing.crown_m), (low, up))
                    self.assertLessEqual(abs(closing.volume_m3 / analytic_partial(low, up, closing.shift_m) - 1.0), TOLERANCE)
                    lo, hi = 0.0, 80.0
                    for _ in range(80):
                        mid = 0.5 * (lo + hi)
                        lo, hi = (mid, hi) if analytic_partial(low, up, mid) > volume else (lo, mid)
                    self.assertLessEqual(abs(closing.shift_m - 0.5 * (lo + hi)), 0.5)
                    below, above = surface_mod.surface(flows[volume].envelope, low), surface_mod.surface(flows[volume].envelope, up)
                    self.assertTrue(bool((closing.surface >= below).all()) and bool((closing.surface <= above).all()))
                    self.assertTrue(np.array_equal(flows[volume].surface[~inside_mask(flows[volume])], flows[volume].job.support[~inside_mask(flows[volume])]))

    def test_the_partial_bench_keeps_its_distance_to_the_crest_and_creates_no_depression(self) -> None:
        """RF-031-05, RF-031-08: con una distancia mínima a la cresta mayor que la berma (9 m, δ ≥ 4 m) el banco parcial queda **más adentro** (δ ≥ 4 m) y el volumen sigue a ≤ 0,1 %; la superficie
        del cierre no crea ninguna depresión."""
        job = square_job(2.0, closing="volume", target_volume_m3=350000.0)
        flow = run_flow(job, 350000.0, d_min_m=9.0)
        self.assertGreaterEqual(flow.closing.shift_m, 9.0 - B_M - 1e-9)
        self.assertLessEqual(abs(flow.closing.volume_m3 / 350000.0 - 1.0), TOLERANCE)
        for flows in self.flows.values():
            for item in flows.values():
                self.assertEqual(item.check.created, ())

    def test_a_volume_over_the_capacity_and_one_in_the_dead_zone_are_rejected_without_choosing_one(self) -> None:
        """RF-031-02, RF-031-05: un volumen mayor que la capacidad se rechaza con la capacidad y el valor (``des.dump_close_over_capacity``), uno que ningún banco parcial a 9 m de la cresta da se rechaza con
        los dos alcanzables más próximos (``des.dump_close_dead_zone``) y ninguno se sustituye por otro."""
        flow = self.flows[2.0][350000.0]
        capacity = model.capacity_of(flow.curve)
        with self.assertRaises(td.messages.DesignError) as caught:
            drive(surface_mod.close_to_volume_steps(flow.envelope, flow.curve, capacity * 1.01, min_thickness_m=E_M, min_crest_distance_m=B_M, name="Norte"))
        self.assertEqual(caught.exception.code, "des.dump_close_over_capacity")
        self.assertEqual((caught.exception.values["capacity"], caught.exception.values["value"]), (capacity, capacity * 1.01))
        reachable = surface_mod.compute_closing(flow.envelope, flow.curve, self.curve[1027.0] * 0.9, min_thickness_m=E_M, min_crest_distance_m=9.0, name="Norte").volume_m3
        wanted = 0.5 * (reachable + self.curve[1036.0])
        with self.assertRaises(td.messages.DesignError) as caught:
            drive(surface_mod.close_to_volume_steps(flow.envelope, flow.curve, wanted, min_thickness_m=E_M, min_crest_distance_m=9.0, name="Norte"))
        self.assertEqual(caught.exception.code, "des.dump_close_dead_zone")
        self.assertEqual((caught.exception.values["distance"], caught.exception.values["berm"], caught.exception.values["value"]), (9.0, B_M, wanted))


# --- CE-031-05: las zonas y la vaguada -------------------------------------------------------------------------------------------------------------


class Ce05ZonesTest(unittest.TestCase):
    """CE-031-05 (la mitad de las zonas, RF-031-07): la balsa «sin relleno» y los dos intocables dentro del perímetro quedan con 0 m³ y quitan su capacidad."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.cell = 2.0
        cls.flow = run_flow(square_job(cls.cell, crown_m=1027.0, balsa=True, untouchables=True))
        cls.free = run_flow(square_job(cls.cell, crown_m=1027.0))

    def test_the_balsa_and_the_untouchables_get_no_fill_at_all(self) -> None:
        """RF-031-07, CE-031-05: ninguna celda de la balsa ni de los intocables recibe relleno (0 m³ exactos: la superficie es el apoyo bit a bit) y el resto del destino sí se rellena."""
        filled = self.flow.surface - self.flow.job.support
        for zone in dd.ZONES:
            with self.subTest(zone=zone.code):
                inside = dd.rect_mask(zone.rect, dd.FLAT_ROWS, dd.FLAT_COLS, self.cell)
                self.assertTrue(inside.any())
                self.assertEqual(float(filled[inside].sum()), 0.0)
        self.assertGreater(float(filled.sum()), 0.0)
        self.assertLess(float(filled.sum()), float((self.free.surface - self.free.job.support).sum()))

    def test_the_area_and_the_capacity_lost_are_the_oracle_ones_with_their_place(self) -> None:
        """RF-031-07, RF-031-19, CE-031-05: la balsa quita 1.200 m² y los dos intocables 800 m² (2.000 m² de perímetro), la capacidad que se pierde es la del oráculo celda a celda a ≤ 0,5 % de la
        capacidad (253.388 m³ con la coronación en 1.027 m) y cada zona da su lugar dentro de ella; la capacidad restringida es la de la curva sin las zonas."""
        lost = self.flow.lost
        self.assertEqual([item.zone for item in lost.zones], ["huerta", surface_mod.UNTOUCHABLE_ZONE])
        self.assertEqual([item.area_m2 for item in lost.zones], [1200.0, 800.0])
        self.assertEqual(lost.lost_area_m2, 2000.0)
        wanted = dd.cell_sum_volume(dd.PROFILE, 1027.0) - dd.cell_sum_volume(dd.PROFILE, 1027.0, zones=dd.ZONES)
        self.assertAlmostEqual(wanted, 253388.42, delta=1.0)
        self.assertLessEqual(abs(lost.lost_m3 - wanted), 5e-3 * lost.unrestricted_m3)
        self.assertAlmostEqual(lost.unrestricted_m3 - lost.restricted_m3, lost.lost_m3, places=6)
        self.assertLessEqual(abs(lost.unrestricted_m3 / self.free.curve[-1].volume_m3 - 1.0), 1e-9, "la capacidad sin restricciones es la de la curva del destino libre")
        balsa = dd.ZONES[0].rect
        x, y = lost.zones[0].place
        self.assertTrue(ABS[0] + balsa.x0 - 2.0 <= x <= ABS[0] + balsa.x1 + 2.0 and ABS[1] + balsa.y0 - 2.0 <= y <= ABS[1] + balsa.y1 + 2.0)
        REPORT.append(f"CE-031-05 (zonas): pierde {lost.lost_m3:,.0f} m³ y {lost.lost_area_m2:,.0f} m² (oráculo {wanted:,.0f} m³, {lost.lost_m3 / wanted - 1.0:+.3%})")

    def test_a_zone_that_covers_the_whole_perimeter_takes_the_whole_capacity(self) -> None:
        """RF-031-07, CE-031-05: una zona de 200 × 200 m no deja relleno: pierde toda la capacidad, 603.879,05 m³ (los troncos de pirámide), a ≤ 0,1 % con celdas de 2 m y de 1 m."""
        for cell in (2.0, 1.0):
            with self.subTest(cell=cell):
                job = square_job(cell)
                n = job.grid.nrows
                everything = dataclasses.replace(job, zones=(model.RestrictionZone("todo", dd.rect_mask(dd.PERIMETER, n, n, cell)),))
                found = surface_mod.compute_lost_capacity(everything)
                self.assertEqual((found.restricted_m3, found.lost_area_m2), (0.0, dd.PERIMETER_SIDE_M**2))
                self.assertLessEqual(abs(found.lost_m3 / dd.frusta_volume(200.0, dd.PROFILE, None) - 1.0), TOLERANCE)


class Ce05ValleyTest(unittest.TestCase):
    """CE-031-05 (la vaguada, RF-031-08): una escombrera que cierra una vaguada da la depresión creada con su volumen y su cota de desborde, sin desagüe ficticio ni corrección."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.valley()
        n = dd.VALLEY_ROWS
        grid = grid_mod.Grid(ABS[0], ABS[1] + n * dd.VALLEY_CELL_M, dd.VALLEY_CELL_M, dd.VALLEY_CELL_M, n, n)
        perimeter = dd.Rect(100.0, 40.0, 300.0, 160.0)
        spec = td.make_spec(max_crown_m=dd.VALLEY_CREST_M)
        cls.job = model.DumpJob(spec=spec, grid=grid, support=cls.case.z, profile=td.make_profile(), perimeters=td.parts_of(perimeter), fill_allowed=np.ones(grid.shape, dtype=bool),
                                untouchable=np.zeros(grid.shape, dtype=bool), min_thickness_m=E_M)
        cls.before = digest(cls.case.z)
        cls.flow = run_flow(cls.job)
        cls.grid = grid

    def test_the_dump_that_closes_the_valley_creates_one_pond_with_its_overflow_level(self) -> None:
        """RF-031-08, CE-031-05: la escombrera cuya coronación (1.008 m) cierra la vaguada crea **una** depresión con su cota de desborde exacta (la de la coronación), su área y su volumen **iguales al
        oráculo de la relajación** (``nivel = máx(z, mín(vecinos))`` sin montículo) y su lugar aguas arriba; la fosa propia del apoyo (450 m³, desborde 1.020 m) **no** cuenta."""
        created = self.flow.check.created
        self.assertEqual(len(created), 1)
        pond = created[0]
        self.assertEqual(pond.spill_level_m, dd.VALLEY_CREST_M)
        surface = self.flow.surface
        level, support_level = hydro_tests.relaxed_level(surface), hydro_tests.relaxed_level(self.case.z)
        own = (support_level - self.case.z) > E_M
        depressed = ((level - surface) > E_M) & ~own
        cell_m2 = dd.VALLEY_CELL_M**2
        self.assertEqual(pond.area_m2, float(depressed.sum()) * cell_m2)
        self.assertLessEqual(abs(pond.volume_m3 - math.fsum((level - surface)[depressed].tolist()) * cell_m2), 1e-9 * pond.volume_m3)
        self.assertGreater(pond.volume_m3, 0.0)
        self.assertTrue(np.array_equal(self.flow.check.before_level, support_level), "el nivel del apoyo es el de la relajación, bit a bit")
        self.assertTrue(np.array_equal(self.flow.check.after_level, level), "el nivel de la superficie es el de la relajación, bit a bit")
        self.assertEqual(float(self.flow.check.after_level[pond_cell(pond, self.job)]), dd.VALLEY_CREST_M)
        own_found = hydro.depressions(self.case.z, self.flow.check.before_level, self.grid, E_M)
        self.assertEqual(len(own_found), 1)
        self.assertAlmostEqual(own_found[0].volume_m3, self.case.pit_volume_m3, places=6)
        self.assertEqual(own_found[0].spill_level_m, self.case.pit_spill_m)
        self.assertGreater(pond.place[1], float(ABS[1]) + 160.0, "aguas arriba del destino: al norte de su perímetro")
        REPORT.append(f"CE-031-05 (vaguada, destino real): una charca de {pond.volume_m3:,.1f} m³, {pond.area_m2:,.0f} m², desborde {pond.spill_level_m:,.1f} m")

    def test_the_hand_built_dam_gives_the_pond_of_the_oracle(self) -> None:
        """RF-031-08, CE-031-05: la presa a mano de ``dump_data`` (10 m de ancho, a 1.008 m) cierra el mismo valle: una charca fuera de su huella con cota de desborde 1.008 m exactos y el volumen de la
        suma celda a celda del oráculo (1.900 m³) a ≤ 0,2 %, a −2,3 % del continuo (1.944 m³); el apoyo solo no crea nada."""
        check = hydro.compute_depression_check(self.case.z, self.case.s, self.grid, E_M)
        self.assertEqual(len(check.created), 1)
        pond = check.created[0]
        self.assertEqual(pond.spill_level_m, dd.VALLEY_CREST_M)
        self.assertLessEqual(abs(pond.volume_m3 - self.case.pond_cell_m3), 0.002 * self.case.pond_cell_m3)
        self.assertLess(abs(pond.volume_m3 - self.case.pond_continuum_m3) / self.case.pond_continuum_m3, 0.03)
        self.assertFalse(bool((self.case.pond_cells & (self.case.s > self.case.z)).any()), "la charca no está en la huella de la presa")
        self.assertEqual(hydro.compute_depression_check(self.case.z, self.case.z.copy(), self.grid, E_M).created, ())
        REPORT.append(f"CE-031-05 (vaguada, presa a mano): {pond.volume_m3:,.1f} m³ frente a {self.case.pond_cell_m3:,.1f} m³ del oráculo y {self.case.pond_continuum_m3:,.1f} m³ del continuo")

    def test_no_outlet_is_invented_and_the_surface_is_not_corrected(self) -> None:
        """RF-031-08, D-5: la comprobación **no añade ningún desagüe** (la charca sigue ahí con el borde del dato como único desagüe; con filas sin dato al sur, la misma), **no corrige la superficie** (el
        apoyo y la superficie no cambian, hash) y solo un **sumidero declarado** en la charca la vacía."""
        self.assertEqual(digest(self.case.z), self.before)
        self.assertEqual(digest(self.flow.surface), digest(surface_mod.compose(self.flow.envelope, self.job.support, dd.VALLEY_CREST_M)))
        sinks = np.zeros(self.grid.shape, dtype=bool)
        pond = self.flow.check.created[0]
        sinks[pond_cell(pond, self.job)] = True
        declared = hydro.compute_depression_check(self.case.z, self.flow.surface, self.grid, E_M, outlets=sinks)
        self.assertEqual(declared.created, (), "un sumidero declarado en la charca la vacía")
        cut = dd.valley(nodata_rows=4)
        same = hydro.compute_depression_check(cut.z, cut.s, self.grid, E_M)
        self.assertEqual(len(same.created), 1)
        self.assertEqual(same.created[0].spill_level_m, dd.VALLEY_CREST_M)

    def test_the_pond_is_the_same_by_steps_and_all_at_once(self) -> None:
        """RF-031-08, RNF-031-05: la comprobación por pasos (con un presupuesto minúsculo da más de 10 pasos) es la de una vez, y ningún paso pasa de 0,2 s."""
        once = hydro.compute_depression_check(self.case.z, self.flow.surface, self.grid, E_M)
        by_steps, longest, count = drive(hydro.depression_check_steps(self.case.z, self.flow.surface, self.grid, E_M, budget_s=1e-9))
        self.assertGreater(count, 10)
        self.assertEqual(by_steps.created, once.created)
        self.assertLessEqual(longest, STEP_BUDGET_S)


def pond_cell(pond: Any, job: Any) -> tuple[int, int]:
    """La celda de la rejilla en que está el lugar (la celda más baja) de una depresión."""
    col = int((pond.place[0] - job.grid.west) // job.grid.dx)
    row = int((job.grid.north - pond.place[1]) // job.grid.dy)
    return row, col


# --- RF-031-02 y 06: los rechazos y los topes ------------------------------------------------------------------------------------------------------


class RejectionsAndCapsTest(unittest.TestCase):
    """RF-031-02 y RF-031-06: lo que no vale se rechaza con la capa, el destino, el campo y el valor; el tope superado pide confirmación y nada se crea sin ella."""

    def test_what_is_not_valid_is_rejected_with_the_layer_the_dump_the_field_and_the_value(self) -> None:
        """RF-031-02: un perímetro que se corta, uno sin área, uno fuera de la rejilla, una cota máxima bajo el apoyo y un relleno de hueco sin cota máxima se rechazan con las cuatro cosas (capa, destino,
        campo y valor) y sin elegir un valor; dos destinos que se solapan y una prioridad repetida, también (con los dos destinos)."""
        flat = dd.flat_terrain()
        bow = np.array([[0.0, 0.0], [10.0, 10.0], [10.0, 0.0], [0.0, 10.0]]) + ABS + [30.0, 30.0]
        line = np.array([[30.0, 30.0], [60.0, 30.0], [90.0, 30.0]]) + ABS
        cases = (("des.dump_perimeter_cut", td.make_spec(), ((bow,),)), ("des.dump_perimeter_empty", td.make_spec(), ((line,),)),
                 ("des.dump_perimeter_outside", td.make_spec(), td.parts_of(dd.Rect(80.0, 20.0, 280.0, 220.0))), ("des.dump_crown_below_support", td.make_spec(max_crown_m=990.0), td.PERIMETERS),
                 ("des.dump_crown_missing", td.make_spec(kind="hole"), td.PERIMETERS))
        for code, spec, parts in cases:
            with self.subTest(code=code):
                error = td.reject(self, code, domain.validate, spec, parts, td.make_grid(), flat)
                self.assertEqual(error.values["layer"], td.LAYER)
                self.assertEqual(error.values["dump"], spec.name)
                self.assertTrue(error.field.startswith("des.dump.dmp_001."))
                self.assertIn("value", error.values)
        first, second = dd.Rect(20.0, 20.0, 100.0, 100.0), dd.Rect(80.0, 20.0, 160.0, 100.0)
        entries = [(td.make_spec("DMP-001", name="Norte", priority=1), td.parts_of(first)), (td.make_spec("DMP-002", name="Sur", priority=2), td.parts_of(second))]
        error = td.reject(self, "des.dump_overlap", domain.check_set, entries, td.make_grid())
        self.assertAlmostEqual(error.value, 1600.0, places=3)
        apart = [(td.make_spec("DMP-001", name="Norte", priority=2), td.parts_of(first)), (td.make_spec("DMP-002", name="Sur", priority=2), td.parts_of(dd.Rect(120.0, 20.0, 200.0, 100.0)))]
        error = td.reject(self, "des.dump_priority_repeated", domain.check_set, apart, td.make_grid())
        self.assertEqual((error.field, error.value), ("des.dump.dmp_002.priority", 2))

    def test_a_cap_that_is_exceeded_needs_a_confirmation_and_nothing_is_created_without_it(self) -> None:
        """RF-031-06, D-7: el área y el volumen que mueve el destino calculado (de la curva de la cadena entera) sobre un tope sin valor por defecto avisan con el destino, la cifra, el tope y el lugar y piden
        confirmación; sin ella no se crea, con la que cubre la cifra sí; un tope sin declarar se dice y no se inventa."""
        flow = run_flow(square_job(2.0, crown_m=1027.0, max_area_m2=30000.0, max_volume_m3=500000.0))
        point = flow.curve[-1]
        self.assertEqual(point.level_m, 1027.0)
        found = domain.magnitude_findings(flow.job.spec, flow.cells, area_m2=point.area_m2, volume_m3=point.volume_m3)
        self.assertEqual([item.code for item in found], ["des.dump_cap_area", "des.dump_cap_volume"])
        self.assertEqual((found[0].value, found[0].limit, found[1].value, found[1].limit), (point.area_m2, 30000.0, point.volume_m3, 500000.0))
        self.assertTrue(all(item.needs_confirmation for item in found))
        self.assertEqual(len(domain.pending_confirmation(found, ())), 2, "sin confirmación no se crea")
        confirmations = (model.DumpConfirmation("DMP-001", "area_m2", point.area_m2 * 1.1, "Aprobado", "samuel", "2026-11-29T10:00:00Z"),
                         model.DumpConfirmation("DMP-001", "volume_m3", point.volume_m3 * 1.1, "Aprobado", "samuel", "2026-11-29T10:00:00Z"))
        self.assertEqual(domain.pending_confirmation(found, confirmations), ())
        undeclared = domain.magnitude_findings(td.make_spec(), flow.cells, area_m2=point.area_m2, volume_m3=point.volume_m3)
        self.assertEqual([item.code for item in undeclared], ["des.dump_cap_unset", "des.dump_cap_unset"])


# --- RF-031-18: el relleno de hueco ----------------------------------------------------------------------------------------------------------------


class HoleTest(unittest.TestCase):
    """RF-031-18: un relleno de hueco por periodos con las piezas del destino: el apoyo de cada periodo, sin rellenar donde la excavación sigue."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.hole()
        cls.before = dd.flat_terrain(hole_tests.ROWS, hole_tests.COLS)
        cls.job = hole_tests.job_of((cls.before, *cls.case.supports), ("P0", "P1", "P2", "P3"))
        cls.hashes = digest(*(item.surface for item in cls.job.hole_supports), cls.job.support)
        cls.found, cls.longest, cls.steps = drive(hole_mod.hole_steps(cls.job))
        cls.final = cls.case.supports[-1]

    def period(self, code: str) -> Any:
        return next(item for item in self.found.periods if item.period == code)

    def test_the_capacity_of_each_period_is_the_hand_calculation(self) -> None:
        """RF-031-18, RF-031-19: capacidad 0 antes de excavar, la de P1, P2 y P3 contra el cálculo a mano a ≤ 10⁻⁹ relativo (con la media celda del pie), el prisma entero al acabar (108.800 m³ exactos)
        y la de P2 menor que la de P1; la capacidad de un periodo es el último punto de su curva."""
        self.assertEqual(self.period("P0").capacity_m3, 0.0)
        for code, support in (("P1", self.case.supports[0]), ("P2", self.case.supports[1]), ("P3", self.case.supports[2])):
            with self.subTest(period=code):
                wanted, _surface, _restricted = hole_tests.oracle(support, self.final)
                self.assertGreater(wanted, 0.0)
                self.assertLessEqual(abs(self.period(code).capacity_m3 - wanted), 1e-9 * wanted)
                self.assertEqual(self.period(code).capacity_m3, self.period(code).curve[-1].volume_m3)
        self.assertAlmostEqual(self.period("P3").capacity_m3, 17.0 * 80.0 * 80.0, delta=1e-6)
        self.assertLess(self.period("P2").capacity_m3, self.period("P1").capacity_m3)
        REPORT.append("RF-031-18: capacidades P0 0, P1 {:,.2f}, P2 {:,.2f} y P3 {:,.2f} m³".format(*(self.period(code).capacity_m3 for code in ("P1", "P2", "P3"))))

    def test_nothing_is_filled_where_the_excavation_continues_and_the_curve_is_the_plain_one(self) -> None:
        """RF-031-18: en las celdas cuya excavación sigue (800 celdas, 3.200 m², en P1 y P2 y 0 en P3) la superficie del periodo es el apoyo bit a bit; la curva plana por periodos da la capacidad de cada
        uno con ``capacity_of``, también la del que no tiene nada."""
        for code, support, cells in (("P1", self.case.supports[0], 800), ("P2", self.case.supports[1], 800), ("P3", self.case.supports[2], 0)):
            with self.subTest(period=code):
                restricted = hole_mod.restricted_cells(self.job, code)
                self.assertEqual(int(restricted.sum()), cells)
                envelope = hole_mod.compute_hole_envelope(self.job, code)
                self.assertTrue(np.array_equal(surface_mod.surface(envelope, hole_tests.CROWN_M)[restricted[envelope.window]], support[envelope.window][restricted[envelope.window]]))
        flat = hole_mod.compute_hole_curves(self.job)
        self.assertEqual(flat, self.found.curve)
        for item in self.found.periods:
            self.assertEqual(model.capacity_of(flat, item.period), item.capacity_m3)

    def test_the_inputs_are_not_modified_and_it_is_the_same_by_steps_and_at_once(self) -> None:
        """RF-031-18, RNF-031-05: los apoyos por periodo y el terreno no cambian (hash), lo calculado por pasos es lo de una vez, dos cálculos dan los mismos bits y ningún paso pasa de 0,2 s."""
        self.assertEqual(digest(*(item.surface for item in self.job.hole_supports), self.job.support), self.hashes)
        self.assertEqual(self.found.curve, hole_mod.compute_hole(self.job).curve)
        self.assertEqual(hole_mod.compute_hole_curves(self.job), hole_mod.compute_hole_curves(self.job))
        self.assertLessEqual(self.longest, STEP_BUDGET_S)


# --- La determinación y las entradas ---------------------------------------------------------------------------------------------------------------


class DeterminismTest(unittest.TestCase):
    """Las mismas entradas dan los mismos bits; lo calculado por pasos es lo de una vez; ningún paso pasa de 0,2 s."""

    VOLUME_M3 = 250000.0
    """Un volumen entre dos anclas del destino con balsa e intocables (su capacidad con la coronación en 1.027 m es 302.262 m³)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = square_job(2.0, crown_m=1027.0, balsa=True, untouchables=True)
        cls.first = run_flow(cls.job, cls.VOLUME_M3)
        cls.second = run_flow(cls.job, cls.VOLUME_M3)

    def test_the_same_inputs_give_the_same_bits(self) -> None:
        """RF-031-01, RF-031-03, RF-031-04, RF-031-05, RF-031-07, RF-031-08: la envolvente, la curva, la capacidad perdida, el cierre, la superficie y el nivel de llenado de dos cálculos con las mismas
        entradas son iguales **bit a bit**."""
        self.assertEqual(digest(self.first.envelope.envelope, self.first.envelope.stairs), digest(self.second.envelope.envelope, self.second.envelope.stairs))
        self.assertEqual(self.first.curve, self.second.curve)
        self.assertEqual(repr(self.first.lost), repr(self.second.lost), "LostCapacity no compara por valor: su repr lleva todas las cifras")
        self.assertEqual(digest(self.first.closing.surface), digest(self.second.closing.surface))
        self.assertEqual((self.first.closing.volume_m3, self.first.closing.shift_m, self.first.closing.evaluations), (self.second.closing.volume_m3, self.second.closing.shift_m, self.second.closing.evaluations))
        self.assertEqual(digest(self.first.surface, self.first.check.after_level), digest(self.second.surface, self.second.check.after_level))

    def test_by_steps_it_is_what_it_is_all_at_once_and_no_step_is_long(self) -> None:
        """RF-031-03, RF-031-04, RF-031-05, RNF-031-05: cada pieza por pasos da lo que da de una vez (envolvente, curva, capacidad perdida y cierre) y el paso más largo de toda la cadena es ≤ 0,2 s."""
        envelope = surface_mod.compute_envelope(self.first.cells, self.job.support, self.job.profile, "exact")
        self.assertEqual(digest(envelope.envelope, envelope.stairs), digest(self.first.envelope.envelope, self.first.envelope.stairs))
        self.assertEqual(surface_mod.compute_capacity_curve(envelope, max_crown_m=1027.0, min_thickness_m=E_M), self.first.curve)
        self.assertEqual(repr(surface_mod.compute_lost_capacity(self.job, curve=self.first.curve)), repr(self.first.lost))
        closing = surface_mod.compute_closing(envelope, self.first.curve, self.VOLUME_M3, min_thickness_m=E_M, min_crest_distance_m=B_M, name=self.job.spec.name)
        self.assertEqual(digest(closing.surface), digest(self.first.closing.surface))
        self.assertGreater(self.first.steps, 3, "la cadena cede el hilo en más de un paso")
        self.assertLessEqual(self.first.longest_step_s, STEP_BUDGET_S)
        REPORT.append(f"pasos: {self.first.steps} en la cadena de un destino de 200 m (2 m); el más largo, {self.first.longest_step_s * 1000:.0f} ms")

    def test_closing_the_generator_midway_changes_nothing(self) -> None:
        """RF-031-03, RF-031-05: cerrar el generador a mitad (la cancelación) no lanza ni cambia ninguna entrada (hash del apoyo, de la envolvente y de la curva) y un cálculo posterior da lo mismo."""
        before = digest(self.job.support)
        steps = surface_mod.envelope_steps(self.first.cells, self.job.support, self.job.profile, "exact", budget_s=1e-9)
        next(steps)
        steps.close()
        steps = surface_mod.close_to_volume_steps(self.first.envelope, self.first.curve, self.VOLUME_M3, min_thickness_m=E_M, min_crest_distance_m=B_M, budget_s=1e-9)
        next(steps)
        steps.close()
        self.assertEqual(digest(self.job.support), before)
        self.assertEqual(digest(self.first.closing.surface), digest(run_flow(self.job, self.VOLUME_M3).closing.surface))


# --- Las cifras de §7.3 ----------------------------------------------------------------------------------------------------------------------------


class MeasuresTest(unittest.TestCase):
    """Las cifras de ``plan.md`` §7.3 con la pasada real: se anotan en el informe y se comparan con los presupuestos de la spec (RNF-031-01, 02, 04 y 05); el rendimiento de verdad, con su A/B, es de la T33."""

    def test_the_priority_flood_pass_at_250000_and_1000000_cells(self) -> None:
        """RF-031-08, RNF-031-04, RNF-031-05: la pasada real del *priority-flood* (por pasos de 0,05 s) a 250.000 y 1.000.000 celdas con ≈ 22 % de las celdas en depresión; µs por celda, extrapolación a 3,2 M
        (plan: 0,94 µs y ≈ 2,6 s; la T10 midió 0,58 a 0,64 µs) y paso más largo ≤ 0,2 s."""
        for rows, cols in ((500, 500), (1000, 1000)):
            got = dump_perf.measure_flood(rows, cols)
            self.assertGreater(got.depressed, 0.1 * got.cells)
            self.assertLessEqual(got.longest_step_s, STEP_BUDGET_S)
            extrapolated = got.us_per_cell * dd.SCALE_ROWS * dd.SCALE_COLS / 1e6
            REPORT.append(f"§7.3 priority-flood {got.cells:,} celdas: {got.seconds:.2f} s, {got.us_per_cell:.2f} µs por celda ({extrapolated:.1f} s a 3,2 M), {got.steps} pasos, el más largo {got.longest_step_s * 1000:.0f} ms")
        self.assertLessEqual(extrapolated, BUDGET_DEPRESSIONS_S / 2.0, "una pasada extrapolada debe caber en la mitad del presupuesto de RNF-031-04 (dos pasadas y el etiquetado)")

    def test_the_depression_check_of_a_fifty_hectare_destination_on_2_81_million_cells(self) -> None:
        """RF-031-08, RNF-031-04: la comprobación completa (dos pasadas y el etiquetado) de un destino de 50 ha en 3,2 M celdas ≤ 10 s (la T10 midió 3,9 a 4,3 s con otra rejilla de varios millones de celdas), con el nivel del apoyo ya hecho (una
        pasada menos por destino de la cadena) más rápida, y el paso más largo ≤ 0,2 s."""
        got = dump_perf.scale_check()
        self.assertLessEqual(got.seconds, BUDGET_DEPRESSIONS_S, f"RNF-031-04: {got.seconds:.2f} s")
        self.assertLessEqual(got.longest_step_s, STEP_BUDGET_S)
        reused = dump_perf.scale_check(reuse_support_level=True)
        self.assertLess(reused.seconds, got.seconds)
        REPORT.append(f"§7.3 comprobación de depresiones a 3,2 M: {got.seconds:.2f} s ({got.created} creadas, {got.steps} pasos, el más largo {got.longest_step_s * 1000:.0f} ms); con el nivel del apoyo hecho, {reused.seconds:.2f} s")

    def test_a_fifty_hectare_destination_and_its_closing_on_2_81_million_cells(self) -> None:
        """RF-031-01, RF-031-03, RF-031-04, RF-031-05, RF-031-07, RNF-031-01, RNF-031-02: el destino de 50 ha (800 × 625 m) de ``dump_data`` sobre 3,2 M celdas de 1 m, con una balsa y un intocable dentro:
        las celdas, la envolvente exacta, la curva, la capacidad perdida y el cierre a un volumen, sumados ≤ 30 s (RNF-031-01) y el cierre ≤ 15 s (RNF-031-02); lo medido, en el informe."""
        grid = grid_mod.Grid(500_000.0, 4_400_000.0 + dd.SCALE_ROWS * dd.SCALE_CELL_M, dd.SCALE_CELL_M, dd.SCALE_CELL_M, dd.SCALE_COLS, dd.SCALE_ROWS)
        shape = grid.shape
        balsa = dd.Rect(600.0, 700.0, 700.0, 780.0)
        untouchable = dd.Rect(900.0, 900.0, 940.0, 940.0)
        job = model.DumpJob(spec=td.make_spec(max_crown_m=1027.0, metric="exact"), grid=grid, support=dd.scale_terrain(), profile=td.make_profile(),
                            perimeters=((dd.SCALE_DUMP.ring() + [500_000.0, 4_400_000.0],),), fill_allowed=np.ones(shape, dtype=bool),
                            untouchable=dd.rect_mask(untouchable, dd.SCALE_ROWS, dd.SCALE_COLS, dd.SCALE_CELL_M),
                            zones=(model.RestrictionZone("huerta", dd.rect_mask(balsa, dd.SCALE_ROWS, dd.SCALE_COLS, dd.SCALE_CELL_M)),), min_thickness_m=E_M)
        times: dict[str, float] = {}
        began = time.perf_counter()
        domain.validate(job.spec, job.perimeters, job.grid, job.support)
        cells = domain.cells_of(job)
        times["celdas"] = time.perf_counter() - began
        envelope, longest, _ = drive(surface_mod.envelope_steps(cells, job.support, job.profile, "exact"))
        times["envolvente"] = time.perf_counter() - began - times["celdas"]
        curve, step, _ = drive(surface_mod.capacity_curve_steps(envelope, max_crown_m=1027.0, min_thickness_m=E_M))
        longest = max(longest, step)
        times["curva"] = time.perf_counter() - began - times["celdas"] - times["envolvente"]
        lost, step, _ = drive(surface_mod.lost_capacity_steps(job, curve=curve))
        longest = max(longest, step)
        calculation = time.perf_counter() - began
        times["pérdida"] = calculation - times["celdas"] - times["envolvente"] - times["curva"]
        volume = 0.5 * (curve[-2].volume_m3 + curve[-1].volume_m3)
        began = time.perf_counter()
        closing, step, _ = drive(surface_mod.close_to_volume_steps(envelope, curve, volume, min_thickness_m=E_M, min_crest_distance_m=B_M))
        closing_s = time.perf_counter() - began
        longest = max(longest, step)
        self.assertLessEqual(abs(closing.volume_m3 / volume - 1.0), TOLERANCE)
        self.assertGreater(lost.lost_m3, 0.0)
        self.assertLessEqual(calculation, BUDGET_DESTINATION_S, f"RNF-031-01: {calculation:.2f} s")
        self.assertLessEqual(closing_s, BUDGET_CLOSING_S, f"RNF-031-02: {closing_s:.2f} s")
        self.assertLessEqual(longest, STEP_BUDGET_S, f"el paso más largo, {longest * 1000:.0f} ms")
        REPORT.append("§7.3 destino de 50 ha a 3,2 M: " + ", ".join(f"{name} {value:.2f} s" for name, value in times.items()) + f"; total {calculation:.2f} s (≤ 30 s); "
                      f"cierre a {volume:,.0f} m³ en {closing_s:.2f} s con {closing.evaluations} evaluaciones (≤ 15 s); paso más largo {longest * 1000:.0f} ms")


if __name__ == "__main__":
    unittest.main()
