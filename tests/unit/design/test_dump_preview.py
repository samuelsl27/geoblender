# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que dibuja la vista previa de los destinos del estéril, sin dibujar (spec 031, T27; HU-031-1, HU-031-3; RF-031-21, RF-031-07, RF-031-08; UI-12, UI-31; plan 031 §5.5; HT-2).

``design.dump_preview`` es la función de dominio pura que arma **lo que se dibuja** de los destinos (puntos, líneas y marcas en coordenadas absolutas float64; ``bl.draw.dump`` las pasa a locales y arma
los lotes): **no escribe nada** en el proyecto **ni calcula nada de minería** (lo que dibuja lo dejaron la preparación, :class:`~design.dump_model.DumpJob`, y «Calcular»,
:class:`~design.dump_model.DumpOutcome`). Sin proyecto y con las mallas de 120 × 120 celdas de 2 m de ``tests.support.dump_data``; los oráculos están **hechos a mano**:

- **la prioridad** (RF-031-21): los perímetros salen por orden de prioridad (1 se rellena primero: ese es el primer color), con su nombre, su tipo y su área (los 40.000 m² de 200 × 200 m);
- **lo que quitan las restricciones** (RF-031-07, A5): la balsa «sin relleno» (30 × 40 m = 1.200 m²) y los dos intocables (2 × 400 m² = 800 m²) con sus **rayas** (una cada 2 filas de celdas de 2 m: la balsa tiene
  20 filas y sale una raya cada dos, a las ordenadas 149, 145 ... 113 m, de 30 m de largo cada una) y, calculado, la capacidad que quita cada una (las dos lecturas de H-14, sin sumarlas);
- **las depresiones** (RF-031-08): la marca de cada una en su lugar con su volumen, su área y su profundidad; con más de 10, las 10 mayores y cuántas hay;
- **solo lo que se lee**: ninguna entrada cambia (huella de las máscaras y del apoyo) y los arrays de salida son float64 absolutos de solo lectura (ADR-0005).
"""

from __future__ import annotations

import hashlib
import unittest
from typing import Any
from unittest import mock

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design.test_dump_domain import ABS, make_grid, make_job, make_profile, make_spec, parts_of, zone_mask

preview = import_geoblender("design.dump_preview")
model = import_geoblender("design.dump_model")
domain = import_geoblender("design.dump_domain")
surface_mod = import_geoblender("design.dump_surface")


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(np.ascontiguousarray(array).tobytes())
    return sha.hexdigest()


def job_with_zones(**changes: Any) -> Any:
    """El destino de 200 m con la balsa «sin relleno» como una zona de la 012 y los dos intocables como la máscara única de los intocables."""
    balsa = next(zone for zone in dd.ZONES if zone.kind == "no_fill")
    untouchable = np.zeros((dd.FLAT_ROWS, dd.FLAT_COLS), dtype=bool)
    for zone in dd.ZONES:
        if zone.kind == "untouchable":
            untouchable |= zone_mask(zone.rect)
    return make_job(make_spec(spill_m=changes.pop("spill_m", 0.0)), zones=[(balsa.code, zone_mask(balsa.rect))], untouchable=untouchable, **changes)


def job_of(code: str, name: str, priority: int, rect: dd.Rect, **spec: Any) -> Any:
    """Un destino sin zonas en el rectángulo ``rect`` (m, locales)."""
    shape = (dd.FLAT_ROWS, dd.FLAT_COLS)
    return model.DumpJob(spec=make_spec(code, name=name, priority=priority, **spec), grid=make_grid(), support=dd.flat_terrain(), profile=make_profile(), perimeters=parts_of(rect),
                         fill_allowed=np.ones(shape, dtype=bool), untouchable=np.zeros(shape, dtype=bool))


def outcome_of(job: Any, *, lost: tuple[Any, ...] = (), depressions: tuple[Any, ...] = ()) -> Any:
    """Lo que dejó «Calcular», a mano: la ventana del destino con una superficie sin cambios (lo que importa a la vista previa son las zonas y las depresiones)."""
    window = domain.dump_window(job.perimeters, job.grid, job.spec.spill_m)
    shape = (window[0].stop - window[0].start, window[1].stop - window[1].start)
    return model.DumpOutcome(code=job.spec.code, window=window, surface=np.full(shape, dd.GROUND_M), footprint=np.zeros(shape, dtype=bool), lost=lost, depressions=depressions)


def depression(index: int, volume_m3: float) -> Any:
    place = (float(ABS[0] + 40.0 + 10.0 * index), float(ABS[1] + 60.0))
    return model.Depression(area_m2=100.0 + index, volume_m3=volume_m3, depth_m=2.5, spill_level_m=1002.5, place=place, centroid=place)


def inside(ring: np.ndarray, point: tuple[float, float]) -> bool:
    """Si ``point`` está dentro de ``ring`` (trazado de un rayo hacia el este: otra manera que la del código)."""
    x, y = point
    found = False
    for (x0, y0), (x1, y1) in zip(ring, np.roll(ring, -1, axis=0), strict=True):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            found = not found
    return found


class PerimetersTest(unittest.TestCase):
    """RF-031-21 (a): los perímetros con su prioridad (color por el orden de la prioridad y rótulo)."""

    def test_a_the_perimeters_come_in_the_order_of_their_priority(self) -> None:
        """RF-031-21, UI-31: ``rank`` es el lugar en el orden de la prioridad (1 se rellena primero: ``rank`` 0, el primer color); a igual prioridad, por código. Cada perímetro lleva su nombre,
        su tipo, su prioridad y su **área** (80 × 80 m = 6.400 m² y 80 × 80 = 6.400 m²), sin ninguna clave interna en el nombre."""
        north = job_of("DMP-001", "Escombrera norte", 2, dd.Rect(20.0, 20.0, 100.0, 100.0))
        south = job_of("DMP-002", "Escombrera sur", 1, dd.Rect(140.0, 140.0, 220.0, 220.0), kind="exterior")
        found = preview.dumps_preview((north, south))
        self.assertEqual([(item.name, item.priority, item.rank) for item in found.dumps], [("Escombrera sur", 1, 0), ("Escombrera norte", 2, 1)])
        self.assertEqual([item.code for item in found.dumps], ["DMP-002", "DMP-001"])
        for item in found.dumps:
            self.assertEqual((item.kind, item.area_m2), ("exterior", 6400.0))
        self.assertFalse(found.calculated)
        self.assertEqual((found.lost, found.depressions, found.depressions_total), ((), (), 0))

    def test_b_equal_priorities_are_told_apart_by_their_code(self) -> None:
        """RF-031-21: con la misma prioridad, el orden es el del código (nunca el azar del orden en que llegan)."""
        first = job_of("DMP-001", "A", 1, dd.Rect(20.0, 20.0, 60.0, 60.0))
        second = job_of("DMP-002", "B", 1, dd.Rect(100.0, 100.0, 140.0, 140.0))
        self.assertEqual([item.code for item in preview.dumps_preview((second, first)).dumps], ["DMP-001", "DMP-002"])

    def test_c_the_rings_are_open_absolute_float64_and_read_only(self) -> None:
        """ADR-0005: los anillos salen abiertos (sin repetir el primer vértice), absolutos (≈ 500.000 m de este, 4,4 Mm de norte: un float32 los redondearía a 0,5 m), float64 y de solo lectura."""
        job = job_of("DMP-001", "A", 1, dd.Rect(20.0, 20.0, 100.0, 100.0))
        (dump,) = preview.dumps_preview((job,)).dumps
        (ring,) = dump.rings
        self.assertEqual((ring.dtype, ring.shape, ring.flags.writeable), (np.float64, (4, 2), False))
        np.testing.assert_array_equal(ring, dd.Rect(20.0, 20.0, 100.0, 100.0).ring() + ABS)
        self.assertGreater(ring[0, 1], 4.0e6)
        closed = model.DumpJob(spec=job.spec, grid=job.grid, support=job.support, profile=job.profile, perimeters=((np.vstack([ring, ring[:1]]),),), fill_allowed=job.fill_allowed,
                               untouchable=job.untouchable)
        (again,) = preview.dumps_preview((closed,)).dumps[0].rings
        self.assertEqual(again.shape, (4, 2), "un anillo cerrado se abre")

    def test_d_the_anchor_of_the_name_is_inside_the_perimeter_even_if_it_is_not_convex(self) -> None:
        """RF-031-21 (rótulo): el nombre va en un punto de **dentro** del perímetro; en un perímetro en «L» el centro de su caja cae fuera (a mano: la «L» de brazos de 40 m, de x = 20 a 200 y de
        y = 20 a 200 m: el centro de la caja es (110, 110), que es el vacío del noreste, x > 60 e y > 60), y el rótulo cae dentro de la «L»."""
        corner = np.array([[20.0, 20.0], [200.0, 20.0], [200.0, 60.0], [60.0, 60.0], [60.0, 200.0], [20.0, 200.0]]) + ABS
        job = model.DumpJob(spec=make_spec(), grid=make_grid(), support=dd.flat_terrain(), profile=make_profile(), perimeters=((corner,),), fill_allowed=np.ones((dd.FLAT_ROWS, dd.FLAT_COLS), bool),
                            untouchable=np.zeros((dd.FLAT_ROWS, dd.FLAT_COLS), bool))
        (dump,) = preview.dumps_preview((job,)).dumps
        self.assertFalse(inside(corner, (ABS[0] + 110.0, ABS[1] + 110.0)), "el centro de la caja cae en el vacío de la «L»")
        self.assertTrue(inside(corner, dump.anchor), dump.anchor)


class RestrictionsTest(unittest.TestCase):
    """RF-031-21 (b), RF-031-07: lo que las restricciones le quitan al destino, con su trama y su rótulo."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = job_with_zones()

    def by_zone(self, found: Any) -> dict[str, Any]:
        return {item.zone: item for item in found.lost}

    def test_a_each_restriction_inside_the_perimeter_has_its_area_and_its_hatching_before_calculating(self) -> None:
        """RF-031-07, RF-031-21: sin calcular salen la balsa (1.200 m²: 30 × 40 m) y los intocables (800 m²: 2 de 400 m²) con el **área de perímetro** que ocupan y sus rayas; todavía sin la capacidad
        que quitan (``None``: se mide al calcular, nunca se inventa)."""
        found = preview.dumps_preview((self.job,))
        lost = self.by_zone(found)
        self.assertEqual(sorted(lost), ["huerta", "intocables"])
        huerta = next(zone for zone in dd.ZONES if zone.kind == "no_fill")
        self.assertEqual(lost["huerta"].area_m2, dd.zone_area_inside(huerta))
        self.assertEqual(lost["huerta"].area_m2, 1200.0)
        self.assertEqual(lost["intocables"].area_m2, 800.0)
        for item in lost.values():
            self.assertEqual((item.dump, item.alone_m3, item.marginal_m3), ("DMP-001", None, None))
            self.assertGreater(len(item.hatch), 0)

    def test_b_the_hatching_is_a_line_every_two_rows_of_cells_by_hand(self) -> None:
        """RF-031-21 (trama): la balsa ocupa 20 filas de celdas de 2 m (de y = 110 a 150, los centros de las celdas en 111 ... 149); con 12 rayas como mucho sale una **cada dos filas**: 10 rayas a las
        ordenadas 149, 145 ... 113 (desde la más al norte), cada una de x = 60 a x = 90 (30 m: 15 celdas), a mano: 10 × 30 = 300 m de raya en total, absolutas y float64."""
        lost = self.by_zone(preview.dumps_preview((self.job,)))["huerta"]
        hatch = lost.hatch
        self.assertEqual((hatch.dtype, hatch.shape, hatch.flags.writeable), (np.float64, (10, 2, 2), False))
        np.testing.assert_allclose(hatch[:, 0, 1], ABS[1] + np.arange(149.0, 112.0, -4.0))
        np.testing.assert_allclose(hatch[:, 1, 1], hatch[:, 0, 1])
        np.testing.assert_allclose(hatch[:, 0, 0], ABS[0] + 60.0)
        np.testing.assert_allclose(hatch[:, 1, 0], ABS[0] + 90.0)
        self.assertAlmostEqual(float(np.hypot(*(hatch[:, 1] - hatch[:, 0]).T).sum()), 300.0)

    def test_c_two_separate_untouchables_are_one_zone_with_a_line_per_run(self) -> None:
        """RF-031-07 (A5): los dos intocables (20 × 20 m cada uno, en x = 96 a 116 y 150 a 170) forman **una zona** («intocables»: así los mide el cálculo): sus rayas son tramos por fila, de 20 m
        cada uno (uno por intocable), nunca una raya que cruce el vacío entre los dos."""
        hatch = self.by_zone(preview.dumps_preview((self.job,)))["intocables"].hatch
        lengths = np.hypot(*(hatch[:, 1] - hatch[:, 0]).T)
        self.assertTrue(np.allclose(lengths, 20.0), lengths)
        self.assertEqual(sorted({round(float(x), 6) for x in hatch[:, 0, 0] - ABS[0]}), [96.0, 150.0])

    def test_d_calculated_it_carries_what_the_calculation_measured_with_both_readings_of_h14(self) -> None:
        """RF-031-07 (H-14): tras calcular, cada zona lleva lo que **dejó el cálculo**: la capacidad que quita si fuera la única (``alone_m3``) y además de las demás (``marginal_m3``), que **no se suman**;
        la vista previa no las toca ni calcula otras."""
        measured = (model.LostByZone("huerta", 1200.0, 120_000.0, 90_000.0, (float(ABS[0] + 75.0), float(ABS[1] + 131.0)), (float(ABS[0] + 75.0), float(ABS[1] + 130.0))),
                    model.LostByZone("intocables", 800.0, 70_000.0, 40_000.0, (float(ABS[0] + 106.0), float(ABS[1] + 121.0)), (float(ABS[0] + 106.0), float(ABS[1] + 120.0))))
        found = preview.dumps_preview((self.job,), {"DMP-001": outcome_of(self.job, lost=measured)})
        lost = self.by_zone(found)
        self.assertTrue(found.calculated)
        self.assertEqual((lost["huerta"].alone_m3, lost["huerta"].marginal_m3), (120_000.0, 90_000.0))
        self.assertEqual((lost["intocables"].alone_m3, lost["intocables"].marginal_m3), (70_000.0, 40_000.0))
        self.assertEqual((lost["huerta"].area_m2, lost["intocables"].area_m2), (1200.0, 800.0))

    def test_e_a_zone_not_measured_keeps_its_hatching_without_figures(self) -> None:
        """RF-031-07 (H-14, tope de zonas medidas): con más zonas que el tope, las que no se midieron salen igual, con su trama y su área, y **sin** capacidad (``None``): no se inventa."""
        measured = (model.LostByZone("huerta", 1200.0, 120_000.0, 90_000.0, (float(ABS[0] + 75.0), float(ABS[1] + 131.0)), (float(ABS[0] + 75.0), float(ABS[1] + 130.0))),)
        lost = self.by_zone(preview.dumps_preview((self.job,), {"DMP-001": outcome_of(self.job, lost=measured)}))
        self.assertEqual(lost["huerta"].alone_m3, 120_000.0)
        self.assertIsNone(lost["intocables"].alone_m3)
        self.assertGreater(len(lost["intocables"].hatch), 0)

    def test_f_the_names_are_the_ones_of_the_person_and_never_a_key(self) -> None:
        """UI-08: el nombre de una zona es el que dieron las máscaras (``zone_names``); las dos zonas del cálculo tienen su nombre en el idioma pedido («Intocables», «Fuera del relleno admitido»)
        y, sin nombre, el código de la zona de la 012 (el que ya enseñan los hallazgos), nunca el nombre estable de una de ellas."""
        names = {"huerta": "Huerta de regadío"}
        shown = {item.zone: item.name for item in preview.dumps_preview((self.job,), zone_names=names).lost}
        self.assertEqual(shown, {"huerta": "Huerta de regadío", "intocables": "Intocables"})
        english = {item.zone: item.name for item in preview.dumps_preview((self.job,), language="en").lost}
        self.assertEqual(english, {"huerta": "huerta", "intocables": "Untouchables"})
        self.assertEqual(preview.zone_name(surface_mod.OUTSIDE_FILL_ZONE, {}, "es"), "Fuera del relleno admitido")
        self.assertEqual(preview.zone_name(surface_mod.OUTSIDE_FILL_ZONE, {}, "en"), "Outside the admitted fill")

    def test_g_what_is_outside_the_admitted_fill_is_a_zone_too(self) -> None:
        """RF-031-07: lo que queda fuera del relleno admitido de la 012 (aquí, una banda de 20 m al oeste del perímetro de 20 m de ancho dentro de él: x = 20 a 40, 200 × 20 = 4.000 m²) es una zona más,
        con su área de perímetro."""
        allowed = np.ones((dd.FLAT_ROWS, dd.FLAT_COLS), dtype=bool)
        allowed[:, 10:20] = False  # x = 20 a 40 m (celdas de 2 m)
        job = make_job(make_spec(), fill_allowed=allowed)
        lost = {item.zone: item for item in preview.dumps_preview((job,)).lost}
        self.assertEqual(sorted(lost), [surface_mod.OUTSIDE_FILL_ZONE])
        self.assertEqual(lost[surface_mod.OUTSIDE_FILL_ZONE].area_m2, 4000.0)

    def test_h_a_zone_only_in_the_spill_has_no_area_but_its_hatching(self) -> None:
        """RF-031-07 (A5): una zona fuera del perímetro pero dentro de su derrame (aquí de 4 a 10 m al este del perímetro con 12 m de derrame) le quita relleno aunque no le quite perímetro: sale con área 0 y
        su trama (la del derrame), como la mide el cálculo (``_zone_place``)."""
        outside = dd.Rect(224.0, 100.0, 230.0, 120.0)
        job = make_job(make_spec(spill_m=12.0), zones=[("vecina", zone_mask(outside))])
        (lost,) = preview.dumps_preview((job,)).lost
        self.assertEqual((lost.zone, lost.area_m2), ("vecina", 0.0))
        self.assertGreater(len(lost.hatch), 0)
        self.assertTrue(np.all(lost.hatch[:, :, 0] >= ABS[0] + 224.0 - 1e-9))

    def test_i_a_restriction_that_touches_nothing_does_not_come_out(self) -> None:
        """RF-031-07: una zona lejos del perímetro y de su derrame no quita nada: no sale (como en el cálculo)."""
        far = dd.Rect(0.0, 0.0, 10.0, 10.0)
        job = make_job(make_spec(), zones=[("lejana", zone_mask(far))])
        self.assertEqual(preview.dumps_preview((job,)).lost, ())

    def test_j_the_hatching_never_passes_the_cap_of_segments(self) -> None:
        """RF-031-21: una zona muy fragmentada (un tablero de celdas alternas en todo el perímetro: 12 filas × 50 tramos = 600 rayas) no da más de ``MAX_HATCH_SEGMENTS``: se aclara, como las de la 012
        (con el tope en 100, sale una de cada seis: 100 rayas)."""
        board = np.zeros((dd.FLAT_ROWS, dd.FLAT_COLS), dtype=bool)
        board[::2, ::2] = True
        job = make_job(make_spec(), zones=[("tablero", board)])
        (whole,) = preview.dumps_preview((job,)).lost
        self.assertGreater(len(whole.hatch), 100)
        with mock.patch.object(preview, "MAX_HATCH_SEGMENTS", 100):
            (thin,) = preview.dumps_preview((job,)).lost
        self.assertLessEqual(len(thin.hatch), 100)
        self.assertGreater(len(thin.hatch), 50)


class DepressionsTest(unittest.TestCase):
    """RF-031-21 (c), RF-031-08: las depresiones creadas, con su marca y su rótulo."""

    def test_a_each_depression_is_marked_in_its_place_with_its_figures(self) -> None:
        """RF-031-08: la marca de cada depresión está en su lugar (la celda más baja), con su volumen, su área, su profundidad y el destino que la crea; ordenadas de mayor a menor volumen."""
        job = job_of("DMP-001", "Escombrera norte", 1, dd.PERIMETER)
        found = preview.dumps_preview((job,), {"DMP-001": outcome_of(job, depressions=(depression(0, 100.0), depression(1, 450.0)))})
        self.assertEqual([item.volume_m3 for item in found.depressions], [450.0, 100.0])
        biggest = found.depressions[0]
        self.assertEqual((biggest.dump, biggest.dump_name, biggest.area_m2, biggest.depth_m), ("DMP-001", "Escombrera norte", 101.0, 2.5))
        self.assertEqual(biggest.place, (float(ABS[0] + 50.0), float(ABS[1] + 60.0)))
        self.assertEqual((found.depressions_total, found.calculated), (2, True))

    def test_b_with_more_than_ten_it_keeps_the_ten_biggest_and_says_how_many_there_are(self) -> None:
        """RF-031-08, UI-12: con 12 depresiones salen las 10 mayores (el tope de la ficha) y ``depressions_total`` dice que hay 12: la vista no se llena de marcas."""
        job = job_of("DMP-001", "Escombrera norte", 1, dd.PERIMETER)
        many = tuple(depression(index, 10.0 * (index + 1)) for index in range(12))
        found = preview.dumps_preview((job,), {"DMP-001": outcome_of(job, depressions=many)})
        self.assertEqual((len(found.depressions), found.depressions_total), (10, 12))
        self.assertEqual(sorted(item.volume_m3 for item in found.depressions), [30.0 + 10.0 * index for index in range(10)])

    def test_c_the_depressions_of_every_dump_are_together(self) -> None:
        """RF-031-21: con dos destinos calculados, las depresiones de los dos salen juntas, cada una con el nombre del suyo."""
        one = job_of("DMP-001", "Norte", 1, dd.Rect(20.0, 20.0, 100.0, 100.0))
        two = job_of("DMP-002", "Sur", 2, dd.Rect(140.0, 140.0, 220.0, 220.0))
        found = preview.dumps_preview((one, two), {"DMP-001": outcome_of(one, depressions=(depression(0, 5.0),)), "DMP-002": outcome_of(two, depressions=(depression(1, 9.0),))})
        self.assertEqual([(item.dump_name, item.volume_m3) for item in found.depressions], [("Sur", 9.0), ("Norte", 5.0)])

    def test_d_a_dump_without_outcome_has_no_depressions_and_the_rest_are_calculated(self) -> None:
        """RF-031-21: un destino sin resultado (aún no calculado) no tiene depresiones ni cifras de lo que quitan las zonas; el otro, sí."""
        one = job_of("DMP-001", "Norte", 1, dd.Rect(20.0, 20.0, 100.0, 100.0))
        two = job_of("DMP-002", "Sur", 2, dd.Rect(140.0, 140.0, 220.0, 220.0))
        found = preview.dumps_preview((one, two), {"DMP-002": outcome_of(two, depressions=(depression(1, 9.0),))})
        self.assertEqual([item.dump_name for item in found.depressions], ["Sur"])
        self.assertTrue(found.calculated)


class RealCalculationTest(unittest.TestCase):
    """RF-031-21, RF-031-07, RF-031-08: con **el cálculo de verdad** (``dump_store.compute``, 0,1 s con la malla de 120 × 120 celdas de 2 m), lo que dibuja la vista previa es lo que midió."""

    @classmethod
    def setUpClass(cls) -> None:
        zoned = job_with_zones()
        cls.job = model.DumpJob(spec=make_spec(max_crown_m=1030.0), grid=zoned.grid, support=zoned.support, profile=zoned.profile, perimeters=zoned.perimeters, fill_allowed=zoned.fill_allowed,
                                untouchable=zoned.untouchable, zones=zoned.zones, min_thickness_m=0.02)
        cls.outcome = import_geoblender("design.dump_store").compute(cls.job)
        cls.found = preview.dumps_preview((cls.job,), {cls.job.spec.code: cls.outcome})

    def test_a_the_zones_carry_what_the_calculation_measured_and_their_label_is_where_it_put_them(self) -> None:
        """RF-031-07: cada zona medida sale con **su área, su capacidad quitada (las dos lecturas) y su lugar** exactamente como los dejó el cálculo (``LostByZone``): el rótulo está en la celda que el
        cálculo llama su lugar (la misma regla), a mano 1.200 m² la balsa y 800 m² los intocables."""
        measured = {item.zone: item for item in self.outcome.lost}
        shown = {item.zone: item for item in self.found.lost}
        self.assertEqual(sorted(shown), sorted(measured))
        self.assertEqual({code: item.area_m2 for code, item in shown.items()}, {"huerta": 1200.0, "intocables": 800.0})
        for code, item in shown.items():
            self.assertEqual((item.area_m2, item.alone_m3, item.marginal_m3, item.anchor), (measured[code].area_m2, measured[code].alone_m3, measured[code].marginal_m3, measured[code].place), code)

    def test_b_the_depressions_are_the_ones_the_fill_creates_around_the_zones(self) -> None:
        """RF-031-08: las depresiones marcadas son las que midió el cálculo (la balsa y el intocable quedan rodeados de relleno: dos depresiones cerradas), cada una en su lugar y con su volumen, de la
        mayor a la menor; nada se corrige."""
        measured = sorted(self.outcome.depressions, key=lambda item: -item.volume_m3)
        self.assertEqual(len(measured), 2)
        self.assertEqual([(item.volume_m3, item.place, item.depth_m, item.area_m2) for item in self.found.depressions], [(item.volume_m3, item.place, item.depth_m, item.area_m2) for item in measured])
        self.assertEqual((self.found.depressions_total, self.found.calculated), (2, True))


class ExtentAndReadingTest(unittest.TestCase):
    """UI-12 (encuadre) y solo lectura."""

    def test_a_the_extent_is_the_box_of_everything_that_is_drawn(self) -> None:
        """UI-12: la caja es la de los perímetros y las marcas de las depresiones (a mano: el perímetro de 20 a 220 m y una depresión dentro: la del perímetro), en absolutas; sin nada, ``None``."""
        job = job_with_zones()
        found = preview.dumps_preview((job,), {"DMP-001": outcome_of(job, depressions=(depression(0, 5.0),))})
        self.assertEqual(preview.extent(found), (float(ABS[0] + 20.0), float(ABS[1] + 20.0), float(ABS[0] + 220.0), float(ABS[1] + 220.0)))
        far = model.Depression(area_m2=10.0, volume_m3=1.0, depth_m=1.0, spill_level_m=1000.0, place=(float(ABS[0] + 300.0), float(ABS[1] + 100.0)), centroid=(float(ABS[0] + 300.0), float(ABS[1] + 100.0)))
        wider = preview.dumps_preview((job,), {"DMP-001": outcome_of(job, depressions=(far,))})
        self.assertEqual(preview.extent(wider)[2], float(ABS[0] + 300.0))
        self.assertIsNone(preview.extent(preview.dumps_preview(())))

    def test_b_nothing_that_is_read_changes(self) -> None:
        """Solo lee (principio 7): la huella de las máscaras y del apoyo de lo leído es la misma antes y después, y los arrays de salida no comparten memoria con ellos."""
        job = job_with_zones()
        arrays = (job.support, job.fill_allowed, job.untouchable, *(zone.mask for zone in job.zones), *job.perimeters[0])
        before = digest(*arrays)
        found = preview.dumps_preview((job,))
        self.assertEqual(digest(*arrays), before)
        for item in found.lost:
            self.assertFalse(item.hatch.flags.writeable)
            self.assertFalse(np.shares_memory(item.hatch, job.untouchable))

    def test_c_a_dump_is_not_drawn_twice_and_without_jobs_there_is_nothing(self) -> None:
        """Un destino que se repite es un error del programa (``ValueError``); sin trabajos no hay nada que dibujar."""
        job = job_of("DMP-001", "A", 1, dd.Rect(20.0, 20.0, 60.0, 60.0))
        with self.assertRaises(ValueError):
            preview.dumps_preview((job, job))
        empty = preview.dumps_preview(())
        self.assertEqual((empty.dumps, empty.lost, empty.depressions, empty.calculated), ((), (), (), False))


if __name__ == "__main__":
    unittest.main()
