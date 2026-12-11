# SPDX-License-Identifier: GPL-3.0-or-later
"""Si el proyecto tiene alguna capa de líneas para el eje de una serie de perfiles (spec 028, T44; UI-03, UI-13; hallazgo 4 del H3).

``gis.store.has_line_layer`` es lo que mira «Serie de perfiles…» en su ``poll`` y en la comprobación del menú: sin una capa de entidades
de líneas (``gis_fea_``) con alguna entidad, la orden sale en gris con su motivo en vez de dar un error al pulsarla. Se llama cada vez que
se dibuja el menú: una sola lectura y sin descodificar ninguna geometría. Las capas son inventadas.
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

import numpy as np

from tests.support.package import import_geoblender
from tests.unit.core.constraints.test_operations import _LayersCase

gstore = import_geoblender("gis.store")
vector = import_geoblender("gis.vector")

WEST, SOUTH = 431_000.5, 4_502_000.25
COLUMNS = (vector.FieldColumn("nombre", "nombre", "TEXT"),)


def _layer(kind: str, count: int) -> Any:
    """``count`` entidades de la geometría ``kind`` en fila, a 50 m unas de otras."""
    parts = []
    for index in range(count):
        x, y = WEST + 50.0 * index, SOUTH
        if kind == "point":
            parts.append(((np.array([[x, y]]),),))
        elif kind == "line":
            parts.append(((np.array([[x, y], [x + 30.0, y + 10.0]]),),))
        else:
            parts.append(((np.array([[x, y], [x + 20.0, y], [x + 20.0, y + 20.0], [x, y + 20.0], [x, y]]),),))
    return vector.FeatureLayer(kind, tuple(range(1, count + 1)), tuple(parts), COLUMNS,
                               {"nombre": tuple(f"Entidad {index}" for index in range(count))})


class HasLineLayerTest(_LayersCase):
    """Una copia del proyecto de las restricciones a la que se le van añadiendo capas."""

    def test_only_a_layer_of_lines_with_some_line_counts(self) -> None:
        """UI-13: sin capas de entidades, con una de puntos, una de polígonos, una de líneas vacía o una de otra familia (``gis_pts_``),
        no; con una de líneas con alguna línea, sí. Una sola lectura del proyecto."""
        self.assertFalse(gstore.has_line_layer(self.project))
        self.write_layer("gis_fea_pozos", _layer("point", 3))
        self.write_layer("gis_fea_parcelas", _layer("polygon", 2))
        self.write_layer("gis_fea_ejes_vacios", _layer("line", 0))
        self.write_layer("gis_pts_lineas_ajenas", _layer("line", 2))
        self.assertFalse(gstore.has_line_layer(self.project))
        self.write_layer("gis_fea_ejes", _layer("line", 2))
        with mock.patch.object(type(self.project), "read", autospec=True, side_effect=type(self.project).read) as spy:
            self.assertTrue(gstore.has_line_layer(self.project))
        self.assertEqual(spy.call_count, 1)

    def test_a_layer_without_its_table_does_not_count(self) -> None:
        """Una capa de líneas registrada cuya tabla falta no cuenta (la orden lo diría al leerla) y no rompe la comprobación."""
        self.write_layer("gis_fea_sin_tabla", _layer("line", 2))
        with self.project.write_transaction() as conn:
            conn.execute('DROP TABLE "gis_fea_sin_tabla"')
            conn.execute("DELETE FROM gpkg_geometry_columns WHERE table_name = 'gis_fea_sin_tabla'")
        self.assertFalse(gstore.has_line_layer(self.project))


if __name__ == "__main__":
    unittest.main()
