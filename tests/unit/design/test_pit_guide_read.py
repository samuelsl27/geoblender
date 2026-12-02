# SPDX-License-Identifier: GPL-3.0-or-later
"""La guía de una rampa por guía (spec 032, T03; HU-032-1; RF-032-03; plan 032 §5.3.1 y §5.4, A1; §7 y §8 de la spec).

``pit_guide.read_guide`` lee la línea de la capa (por su ``fid`` o su nombre), quita los vértices repetidos (≤ 1 mm) y la rechaza, con la
rampa, el campo, el valor y el lugar (UI-09) y sin registrar nada, si la capa está en otro CRS que el del proyecto (RF-011-03), si no es de
líneas, si no tiene esa línea o tiene varias con ese nombre, si la línea tiene varias partes, si tiene menos de dos vértices distintos, si se
corta a sí misma, si sale de la huella de la corta sin rampa o si la cota tope no está por encima de la de arranque (el fondo, si arranca de
él) o está por encima de la cresta más alta. La guía de CE-032-01 sobre su corta se lee entera. Los valores son de prueba, inventados.
"""

from __future__ import annotations

import unittest

import numpy as np

from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender

grid_mod = import_geoblender("gis.grid")
vector = import_geoblender("gis.vector")
messages = import_geoblender("design.messages")
pit_guide = import_geoblender("design.pit_guide")
pit_ramp_def = import_geoblender("design.pit_ramp_def")

NAME = "RAMPA_GUIA"
CODE = "rampa_guia"
LAYER = "guias_rampa"
GUIDE_FIELD = "des.pitramp.rampa_guia.guide"
LEVELS_FIELD = "des.pitramp.rampa_guia.levels"
FLOOR_M = hand.FLOOR_Z_M
CREST_M = hand.FLOOR_Z_M + hand.BENCHES * hand.HEIGHT_M
FROM_FLOOR = pit_ramp_def.GuideLevels(None, hand.CE01_TOP_Z_M)


def layer_of(lines: list[list[list[tuple[float, float]]]], names: list[str | None] | None = None, *, kind: str = "line",
             fids: list[int] | None = None) -> object:
    """Una capa de entidades con una geometría por elemento de ``lines`` (cada una, sus partes; cada parte, sus vértices) y un campo
    ``nombre``."""
    count = len(lines)
    found_fids = tuple(fids or range(1, count + 1))
    parts = tuple(tuple((np.asarray(part, dtype=np.float64),) for part in feature) for feature in lines)
    names = names if names is not None else [f"guia {fid}" for fid in found_fids]
    return vector.FeatureLayer(kind, found_fids, parts, (vector.FieldColumn("nombre", "nombre", "TEXT"),), {"nombre": tuple(names)})


def ce01_grid() -> tuple[object, np.ndarray]:
    """La rejilla de 1 m de CE-032-01 y la huella de su corta (las celdas cuyo centro queda por debajo del terreno, a 460 m)."""
    grid = grid_mod.Grid(-100.0, 220.0, 1.0, 1.0, 320, 320)
    x = grid.west + (np.arange(grid.ncols) + 0.5) * grid.dx
    y = grid.north - (np.arange(grid.nrows) + 0.5) * grid.dy
    centers = np.stack(np.meshgrid(x, y), axis=-1)
    pit = hand.ce01_pit()
    return grid, pit.surface(centers) < pit.terrain_z - 1e-9


def box_grid() -> tuple[object, np.ndarray]:
    """Una rejilla de 1 m de 100 × 100 m desde (0, 100) con la huella en la mitad oeste (``x < 50``)."""
    grid = grid_mod.Grid(0.0, 100.0, 1.0, 1.0, 100, 100)
    footprint = np.zeros((100, 100), dtype=bool)
    footprint[:, :50] = True
    return grid, footprint


def read(layer: object, feature: str = "1", grid_footprint: tuple[object, np.ndarray] | None = None, *,
         levels: object = FROM_FLOOR, floor_m: float = FLOOR_M, crest_m: float = CREST_M, **kwargs: object) -> object:
    grid, footprint = grid_footprint if grid_footprint is not None else CE01
    return pit_guide.read_guide(layer, feature, grid, footprint, ramp=NAME, code=CODE, layer_name=LAYER, levels=levels, floor_m=floor_m,
                                crest_m=crest_m, **kwargs)


CE01 = ce01_grid()


class ReadGuideTest(unittest.TestCase):
    def test_the_guide_of_ce01_is_read_whole(self) -> None:
        """RF-032-03, RF-032-01 (CE-032-01): la guía de nueve vértices de CE-032-01, por su ``fid`` y por su nombre, sale tal cual en
        absolutas float64 de solo lectura, con sus vértices numerados desde 1, su ``fid`` y las cotas de arranque (el fondo) y tope; la capa
        no cambia."""
        layer = layer_of([[list(hand.CE01_GUIDE)]], names=["rampa este"], fids=[7])
        before = np.array(layer.parts[0][0][0], copy=True)
        for feature in ("7", "rampa este"):
            with self.subTest(feature=feature):
                found = read(layer, feature)
                self.assertIsInstance(found, pit_guide.Guide)
                np.testing.assert_array_equal(found.points, np.array(hand.CE01_GUIDE))
                self.assertEqual(found.points.dtype, np.float64)
                self.assertFalse(found.points.flags.writeable)
                self.assertEqual(found.numbers, tuple(range(1, 10)))
                self.assertEqual(found.fid, 7)
                self.assertEqual((found.ramp, found.start_m, found.top_m), (NAME, FLOOR_M, hand.CE01_TOP_Z_M))
                lengths = np.hypot(*np.diff(np.array(hand.CE01_GUIDE), axis=0).T)
                self.assertAlmostEqual(found.length_m, float(lengths.sum()), places=9)
        np.testing.assert_array_equal(layer.parts[0][0][0], before)

    def test_the_shifted_guides_of_ce02_are_read(self) -> None:
        """RF-032-03 (CE-032-02): el primer tramo desplazado 3 m y 12 m hacia el hueco sigue en la corta: se lee (el desvío lo mira el asiento,
        T04)."""
        for shift in (hand.CE02_SHIFT_OK_M, hand.CE02_SHIFT_FAR_M):
            with self.subTest(shift=shift):
                guide = list(hand.ce02_guide(shift))
                found = read(layer_of([[guide]]))
                np.testing.assert_array_equal(found.points, np.array(guide))

    def test_repeated_vertices_within_a_millimetre_go_and_keep_their_numbers(self) -> None:
        """RF-032-03 (A1): un vértice a ≤ 1 mm del anterior se quita; los demás guardan su número en la capa (el de las revueltas, H-5)."""
        guide = [(5.0, -6.0), (55.0, -6.0), (55.0005, -6.0), (102.0, 11.0), (102.0, 11.0), (121.0, 56.0)]
        found = read(layer_of([[guide]]))
        np.testing.assert_array_equal(found.points, np.array([guide[0], guide[1], guide[3], guide[5]]))
        self.assertEqual(found.numbers, (1, 2, 4, 6))

    def test_a_single_part_multiline_is_a_line(self) -> None:
        """RF-032-03 (A1): una multilínea de una sola parte se admite; de dos, se rechaza con el número de partes."""
        self.assertEqual(len(read(layer_of([[list(hand.CE01_GUIDE)]])).points), 9)
        with self.assertRaises(messages.DesignError) as caught:
            read(layer_of([[list(hand.CE01_GUIDE[:3]), list(hand.CE01_GUIDE[4:])]]))
        self.assertEqual(caught.exception.code, "des.pit_guide_multipart")
        self.assertEqual(caught.exception.values["parts"], 2)

    def test_fewer_than_two_distinct_vertices(self) -> None:
        """RF-032-03: con menos de dos vértices distintos (a más de 1 mm), rechazo con su lugar."""
        for guide in ([(5.0, -6.0), (5.0005, -6.0)], [(5.0, -6.0), (5.0, -6.0), (5.0, -6.0)]):
            with self.subTest(guide=guide), self.assertRaises(messages.DesignError) as caught:
                read(layer_of([[guide]]))
            self.assertEqual(caught.exception.code, "des.pit_guide_too_short")
            self.assertEqual((caught.exception.values["x"], caught.exception.values["y"]), (5.0, -6.0))
            self.assertEqual(caught.exception.values["vertices"], 1)

    def test_a_guide_that_crosses_itself(self) -> None:
        """RF-032-03: la guía que se corta a sí misma se rechaza con el lugar del cruce; la que toca un tramo anterior, también."""
        for guide, place in (([(0.0, 0.0), (40.0, 40.0), (40.0, 0.0), (0.0, 40.0)], (20.0, 20.0)),
                             ([(0.0, 0.0), (40.0, 0.0), (40.0, 30.0), (20.0, 0.0)], (20.0, 0.0))):
            with self.subTest(guide=guide), self.assertRaises(messages.DesignError) as caught:
                read(layer_of([[guide]]))
            self.assertEqual(caught.exception.code, "des.pit_guide_self_intersects")
            self.assertEqual((caught.exception.values["x"], caught.exception.values["y"]), place)

    def test_a_guide_out_of_the_pit(self) -> None:
        """RF-032-03, §8: la guía que sale de la huella de la corta sin rampa se rechaza con el lugar por donde sale y su tramo; la huella
        cuenta con una celda de margen (la del borde, que la regla del centro deja dentro o fuera). Fuera de la rejilla, igual."""
        box = box_grid()
        found = read(layer_of([[[(10.0, 50.0), (50.6, 50.0)]]]), grid_footprint=box)
        self.assertEqual(len(found.points), 2)
        for guide, place, tramo in (([(10.0, 50.0), (30.0, 50.0), (80.0, 50.0)], (51.0, 50.0), (2, 3)),
                                    ([(10.0, 50.0), (10.0, 120.0)], (10.0, 100.0), (1, 2)),
                                    ([(70.0, 50.0), (20.0, 50.0)], (70.0, 50.0), (1, 2))):
            with self.subTest(guide=guide), self.assertRaises(messages.DesignError) as caught:
                read(layer_of([[guide]]), grid_footprint=box)
            error = caught.exception
            self.assertEqual(error.code, "des.pit_guide_outside")
            self.assertAlmostEqual(error.values["x"], place[0], places=6)
            self.assertAlmostEqual(error.values["y"], place[1], places=6)
            self.assertEqual((error.values["first"], error.values["second"]), tramo)
        far = list(hand.CE01_GUIDE) + [(-120.0, 104.0)]
        with self.assertRaises(messages.DesignError) as caught:
            read(layer_of([[far]]))
        self.assertEqual(caught.exception.code, "des.pit_guide_outside")
        self.assertEqual((caught.exception.values["first"], caught.exception.values["second"]), (9, 10))

    def test_levels_against_the_floor_and_the_highest_crest(self) -> None:
        """RF-032-03, §8: la cota tope no por encima de la de arranque (el fondo, si arranca de él) y la tope por encima de la cresta más
        alta se rechazan con las cotas; la tope en la cresta más alta vale."""
        layer = layer_of([[list(hand.CE01_GUIDE)]])
        cases = ((pit_ramp_def.GuideLevels(None, FLOOR_M), "des.pit_guide_levels_order", {"start": FLOOR_M}),
                 (pit_ramp_def.GuideLevels(None, FLOOR_M - 5.0), "des.pit_guide_levels_order", {"start": FLOOR_M}),
                 (pit_ramp_def.GuideLevels(420.0, 415.0), "des.pit_guide_levels_order", {"start": 420.0}),
                 (pit_ramp_def.GuideLevels(None, CREST_M + 0.5), "des.pit_guide_top_above_crest", {"crest": CREST_M}))
        for levels, code, values in cases:
            with self.subTest(levels=levels), self.assertRaises(messages.DesignError) as caught:
                read(layer, levels=levels)
            self.assertEqual(caught.exception.code, code)
            self.assertEqual(caught.exception.field, LEVELS_FIELD)
            self.assertEqual(caught.exception.value, levels.top)
            for key, value in values.items():
                self.assertEqual(caught.exception.values[key], value)
        found = read(layer, levels=pit_ramp_def.GuideLevels(410.0, CREST_M))
        self.assertEqual((found.start_m, found.top_m), (410.0, CREST_M))

    def test_layer_in_another_crs_or_not_of_lines(self) -> None:
        """RF-032-03, §7 (RF-011-03): una capa en otro CRS que el del proyecto se rechaza (no se reproyecta); sin SRS declarado no se compara.
        Una capa que no es de líneas, también."""
        layer = layer_of([[list(hand.CE01_GUIDE)]])
        with self.assertRaises(messages.DesignError) as caught:
            read(layer, layer_srs=25829, project_epsg=25830)
        self.assertEqual(caught.exception.code, "des.pit_guide_crs")
        self.assertEqual((caught.exception.value, caught.exception.values["project"]), ("EPSG:25829", "EPSG:25830"))
        self.assertEqual(len(read(layer, layer_srs=25830, project_epsg=25830).points), 9)
        self.assertEqual(len(read(layer, layer_srs=None, project_epsg=25830).points), 9)
        points = vector.FeatureLayer("point", (1,), (((np.array([[5.0, -6.0]]),),),), (), {})
        with self.assertRaises(messages.DesignError) as caught:
            read(points)
        self.assertEqual(caught.exception.code, "des.pit_guide_not_lines")

    def test_the_feature_by_fid_or_name(self) -> None:
        """RF-032-03: la línea que no está en la capa, o el nombre que llevan varias (con sus ``fid``), se rechaza."""
        layer = layer_of([[list(hand.CE01_GUIDE)], [list(hand.ce02_guide(3.0))], [list(hand.ce02_guide(5.0))]],
                         names=["norte", "sur", "sur"], fids=[3, 5, 8])
        self.assertEqual(read(layer, "norte").fid, 3)
        self.assertEqual(read(layer, "8").fid, 8)
        with self.assertRaises(messages.DesignError) as caught:
            read(layer, "oeste")
        self.assertEqual(caught.exception.code, "des.pit_guide_feature_unknown")
        with self.assertRaises(messages.DesignError) as caught:
            read(layer, "sur")
        self.assertEqual(caught.exception.code, "des.pit_guide_feature_ambiguous")
        self.assertEqual(caught.exception.values["fids"], "5, 8")

    def test_every_rejection_names_the_ramp_the_field_the_value_and_the_place(self) -> None:
        """RF-032-03, UI-09: cada rechazo de la guía nombra la rampa, el campo (la clave de la guía o la de las cotas), el valor y, si lo
        tiene, el lugar (x, y), en los dos idiomas."""
        box = box_grid()
        cases = (
            (layer_of([[[(0.0, 0.0), (40.0, 40.0), (40.0, 0.0), (0.0, 40.0)]]]), {}),
            (layer_of([[[(10.0, 50.0), (80.0, 50.0)]]]), {"grid_footprint": box}),
            (layer_of([[[(5.0, -6.0), (5.0, -6.0)]]]), {}),
            (layer_of([[list(hand.CE01_GUIDE[:3]), list(hand.CE01_GUIDE[4:])]]), {}),
            (layer_of([[list(hand.CE01_GUIDE)]]), {"layer_srs": 4258, "project_epsg": 25830}),
            (layer_of([[list(hand.CE01_GUIDE)]]), {"levels": pit_ramp_def.GuideLevels(None, 480.0)}),
        )
        for layer, kwargs in cases:
            with self.assertRaises(messages.DesignError) as caught:
                read(layer, **kwargs)
            error = caught.exception
            with self.subTest(code=error.code):
                self.assertTrue(error.code.startswith("des.pit_guide_"))
                self.assertIn(f"Rampa «{NAME}»", error.obj)
                self.assertIn(error.field, (GUIDE_FIELD, LEVELS_FIELD))
                self.assertIsNotNone(error.value)
                self.assertIn(NAME, str(error))
                self.assertIn(error.field, str(error))
                self.assertIn(NAME, messages.render(error.code, language="en", **error.values))
                if "x" in error.values:
                    self.assertIn("x = ", str(error))

    def test_a_footprint_of_another_shape_is_a_program_error(self) -> None:
        """RF-032-03: la huella es una máscara booleana de la rejilla; otra forma es un error del programa."""
        grid, _footprint = box_grid()
        with self.assertRaises(ValueError):
            read(layer_of([[[(10.0, 50.0), (30.0, 50.0)]]]), grid_footprint=(grid, np.ones((10, 10), dtype=bool)))


if __name__ == "__main__":
    unittest.main()
