# SPDX-License-Identifier: GPL-3.0-or-later
"""Los bordes de una superficie de diseño con el proyecto (spec 028, T19; HU-028-3; RF-028-17, RF-028-18; plan 028 §5.4 A8). Hito: la
clase prepara una plataforma de la 015 de verdad (más de 1 s).

La «Plataforma de carga» de las pruebas de la 015 (sobre el terreno de la cantera sintética, inventada), calculada y creada, con la capa
de entidades de V01 al día. Las roturas de su superficie (``des_psf_``) **con los bordes**:

- el terreno del que parte es el de la cantera (la entrada ``surface`` de la operación de la plataforma), y el terreno no parte de nada;
- sin escalonado registrado, con los bordes no se rechaza (RF-028-17: solo los bordes): las fuentes son los bordes y las plataformas, y
  las entradas, la superficie, el terreno (``start_surface``) y la capa de entidades (``entity_map``);
- lo guardado es, bit a bit, ``edges`` de la superficie, el terreno y los anillos de la capa; el contorno de la plataforma lleva la Z de la
  superficie en cada vértice;
- sin los bordes, la misma superficie se sigue rechazando por RF-028-17, y con ellos, el terreno de V02 (sin partida ni plataformas).
"""

from __future__ import annotations

import json
import unittest

import numpy as np

from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.unit.design import test_platform_prepare as prep
from tests.unit.design.test_breaklines_filters import register_filter_params
from tests.unit.design.test_entity_layer import LayerCase, entity_store, provenance, returned

breaklines = import_geoblender("design.breaklines")
messages = import_geoblender("design.messages")
surfaces = import_geoblender("design.surfaces")
gis_raster = import_geoblender("gis.raster")

NAME = "Bordes de la carga"


class EdgesProjectTest(LayerCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        register_filter_params(cls)
        cls.enterClassContext(registered(*provenance.breakline_operation_defs({provenance.BREAKLINES: breaklines.recompute_breaklines})))
        cls.made(prep.request())
        cls.clock.advance(minutes=1)
        assert tuple(returned(entity_store.layers_sync_steps(cls.project))) == ("V01",)
        cls.surface = provenance.dataset_name(provenance.ENTITY_SURFACE_GRID, prep.LOADING)
        cls.clock.advance(minutes=1)
        breaklines.save_breaklines(cls.project, cls.surface, version=cls.v1.uid, name=NAME, edges=True)

    def test_a_the_terrain_it_starts_from(self) -> None:
        """RF-028-18: la superficie de la plataforma parte del terreno de la cantera; el terreno no parte de nada."""
        self.assertEqual(breaklines.terrain_of(self.project, self.v1, self.surface), prep.START)
        self.assertIsNone(breaklines.terrain_of(self.project, self.v1, prep.START))
        layer, rings, discarded = breaklines.platform_rings(self.project, self.v1)
        self.assertEqual((layer, dict(discarded)), (provenance.dataset_name(provenance.ENTITY_MAP_TABLE), {}))
        self.assertGreaterEqual(len(rings), 1)

    def test_b_the_operation_and_its_inputs(self) -> None:
        """RF-028-17, RF-028-18: sin escalonado registrado, con los bordes la operación se hace: sus fuentes son los bordes y las
        plataformas y consume la superficie, el terreno del que parte y la capa de entidades."""
        ((uid, settings),) = self.query(
            "SELECT uid, settings FROM gb_operation WHERE op_type = ? AND status = 'done' AND superseded_by IS NULL", provenance.BREAKLINES)
        self.assertEqual(json.loads(settings), {"name": NAME, "surface": self.surface, "sources": ["edges", "platforms"], "pits": [],
                                                "roads": []})
        inputs = [(str(name), str(role)) for name, role in self.query(
            "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? "
            "AND io.direction = 'in' ORDER BY io.fid", uid)]
        self.assertEqual(inputs, [(self.surface, provenance.SURFACE_ROLE), (prep.START, breaklines.START_SURFACE_ROLE),
                                  (provenance.dataset_name(provenance.ENTITY_MAP_TABLE), provenance.ENTITY_MAP_ROLE)])

    def test_c_the_stored_lines_bit_for_bit(self) -> None:
        """RF-028-18, A8, RF-028-19: lo guardado es lo que dan los bordes de la superficie con su terreno y los anillos de la capa, con los
        filtros de D-5 (T20), bit a bit: bordes
        de excavación o de relleno y el contorno de la plataforma, con la Z de la superficie, de cota variable y con su longitud."""
        design = surfaces.read_surface(self.project, self.surface, version_uid=self.v1.uid)
        terrain = surfaces.read_surface(self.project, prep.START, version_uid=self.v1.uid)
        _layer, rings, _discarded = breaklines.platform_rings(self.project, self.v1)
        filters = breaklines.BreaklineFilters()
        expected = (breaklines.filter_breaklines(breaklines.edges(design, terrain), breaklines.SOURCE_EDGES, filters)
                    + breaklines.filter_breaklines(breaklines.edges(design, None, rings), breaklines.SOURCE_PLATFORMS, filters))
        stored = breaklines.read_breaklines(self.project, NAME, version_uid=self.v1.uid)
        self.assertEqual([(line.kind, line.length_m, line.xyz.tobytes()) for line in stored],
                         [(line.kind, line.length_m, line.xyz.tobytes()) for line in expected.lines])
        kinds = {line.kind for line in stored}
        self.assertIn("platform", kinds)
        self.assertTrue(kinds & {"edge_cut", "edge_fill"}, kinds)
        for line in stored:
            self.assertIsNone(line.level_m)
            if line.kind == "platform":
                np.testing.assert_allclose(line.xyz[:, 2], gis_raster.sample(design, line.xyz[:, :2]), rtol=0.0, atol=1e-9)

    def test_d_without_the_edges_or_anything_it_is_still_rejected(self) -> None:
        """RF-028-17: sin los bordes, la superficie de la plataforma se rechaza (no tiene escalonado registrado); con ellos, el terreno de
        V02 (sin partida y sin plataformas) también; sin escribir ninguna operación."""
        count = self.query("SELECT COUNT(*) FROM gb_operation")
        for surface, version, edges in ((self.surface, self.v1, False), (prep.START, self.v2, True)):
            with self.subTest(surface=surface, edges=edges), self.assertRaises(messages.DesignError) as caught:
                breaklines.save_breaklines(self.project, surface, version=version.uid, name="Sin nada", edges=edges)
            self.assertEqual(caught.exception.code, "des.breaklines_no_benching")
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_operation"), count)


if __name__ == "__main__":
    unittest.main()
