# SPDX-License-Identifier: GPL-3.0-or-later
"""La partición leída de lo guardado y la cabecera del CSV de los vértices (spec 022, T41; HU-022-1; RF-022-07; plan 022 §5.4 A5; D-10).

«Vértices replanteables de las fases…» no recalcula la partición: la **lee** de su capa ``res_phs_`` (``read_phase_layer``) y de ella saca la tabla y el CSV de T09. ``partition_of_rows`` hace de las
filas guardadas (anillos cerrados) una ``Partition`` con la misma geometría; el área y el perímetro de la tabla salen **de esa geometría**, no de las columnas guardadas (RF-022-07), y los vértices,
con su número global, son los que se guardaron en ``res_pvx_``. ``vertex_csv_header`` es la cabecera del CSV (el proyecto, la versión, la partición y el CRS).
"""

from __future__ import annotations

import dataclasses
import unittest

from tests.support.package import import_geoblender
from tests.unit.reserves import test_phases_vertices as tv

layer = import_geoblender("reserves.phases_layer")


class PartitionOfRowsTest(unittest.TestCase):
    def rows(self, partition: object) -> tuple[object, ...]:
        return layer.phase_layer_rows(partition, gains=False)

    def test_the_partition_read_back_has_the_same_vertices_and_numbers_bit_by_bit(self) -> None:
        """RF-022-07: de las filas que escribe «Crear» (anillos cerrados), ``partition_of_rows`` da una partición cuyos vértices —el mismo número para el común a tres fases, X e Y float64 completas— y
        cuyas fases son bit a bit los de la partición de la que salen."""
        original = tv.three_phases()
        again = layer.partition_of_rows(self.rows(original))
        self.assertEqual(layer.vertex_records(again), layer.vertex_records(original))
        self.assertEqual(layer.phase_records(again), layer.phase_records(original))
        common = [record for record in layer.vertex_records(again) if (record.x, record.y) == (tv.BASE[0] + 10.0, tv.BASE[1] + 10.0)]
        self.assertEqual({record.phase for record in common}, {"A", "B", "C"})
        self.assertEqual(len({record.number for record in common}), 1, "el mismo número en las tres")

    def test_area_and_perimeter_are_those_of_the_geometry_not_of_the_saved_columns(self) -> None:
        """RF-022-07: con un ``area_m2`` y un ``perimeter_m`` falsos guardados en la fila, la tabla de fases sigue dando los de la geometría (los de la entrada no se leen); con huecos y varias
        partes también."""
        original = tv.island_case()
        rows = tuple(dataclasses.replace(row, area_m2=1.0, perimeter_m=2.0) for row in self.rows(original))
        self.assertEqual(layer.phase_records(layer.partition_of_rows(rows)), layer.phase_records(original))
        self.assertNotEqual(layer.phase_records(original)[0].area_m2, 1.0)

    def test_the_csv_of_the_read_partition_is_the_csv_of_the_original(self) -> None:
        """RF-022-07, D-10: el CSV de la partición leída es el mismo, byte a byte, que el de la original a 2 decimales y a 3."""
        original = tv.island_case()
        again = layer.partition_of_rows(self.rows(original))
        for decimals in (2, 3):
            self.assertEqual(layer.vertex_csv_bytes(layer.vertex_csv_rows(again, decimals=decimals)), layer.vertex_csv_bytes(layer.vertex_csv_rows(original, decimals=decimals)))

    def test_an_empty_layer_gives_an_empty_partition_and_a_bad_row_is_rejected(self) -> None:
        """RF-022-07: sin filas, una partición sin fases (su tabla, solo los títulos); algo que no es una fila es un error del programa."""
        empty = layer.partition_of_rows(())
        self.assertEqual((empty.phases, layer.vertex_records(empty)), ((), ()))
        self.assertEqual(layer.vertex_csv_rows(empty), [layer.TABLE_HEADER])
        with self.assertRaises(TypeError):
            layer.partition_of_rows(("A",))  # type: ignore[arg-type]


class VertexCsvHeaderTest(unittest.TestCase):
    def test_the_header_names_the_project_the_version_the_partition_and_the_crs(self) -> None:
        """RF-022-07, D-10: la cabecera dice el proyecto, la versión, la partición con su código, el sistema de referencia y los decimales; cada fila, su título y su valor."""
        found = layer.vertex_csv_header(project="Cantera", version="V01", partition="Fases de la mina", code="phs_002", crs="EPSG:25830", decimals=2)
        self.assertEqual(found, [("Proyecto", "Cantera"), ("Versión", "V01"), ("Partición", "Fases de la mina (phs_002)"), ("Sistema de referencia", "EPSG:25830"),
                                 ("Decimales de las coordenadas", "2")])
        rows = layer.vertex_csv_rows(tv.three_phases(), header=found)
        self.assertEqual(rows[:5], found)
        self.assertEqual((rows[5], rows[6]), ((), layer.TABLE_HEADER), "una fila vacía y los títulos de la tabla")


if __name__ == "__main__":
    unittest.main()
