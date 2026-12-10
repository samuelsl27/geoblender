# SPDX-License-Identifier: GPL-3.0-or-later
"""La capa de un dato de una versión para «Capas a GeoPackage…» (spec 028, T22; HU-028-3; RF-028-22, RF-006-25; plan 028 §5.3 y §5.8, 3).

``gis.store.export_layer`` acepta, además de un dato de la topografía, lo que ofrece el registro de capas exportables de la versión activa
(``gis.export_registry.Exportable``): la capa es la que lee su familia, con el nombre de su tabla (``tst_lin_v01``: el dato y su versión,
estable y en ASCII) o, si el dato no es de la familia (la capa de entidades filtrada de los destinos del estéril), con el código de la familia
en su lugar (``tst_dumps_v01``) y el identificador a juego. En el GeoPackage sintético de ``test_export_registry`` (datos inventados).
"""

import unittest

import numpy as np

from tests.support.package import import_geoblender
from tests.unit.gis.test_export_registry import LINES, SRS, _ProjectCase

export_registry = import_geoblender("gis.export_registry")
store = import_geoblender("gis.store")

LABEL = "Probe lines"


class ExportLayerOfAVersionTest(_ProjectCase):
    """RF-028-22: ``export_layer`` con una capa de una versión."""

    def setUp(self) -> None:
        super().setUp()
        for code, where in (("tst_lin", None), ("tst_dumps", ("kind = ?", ("crest",)))):
            def lister(project: object, version_uid: str, prefix: str = "tst_lin_", where: object = where) -> tuple[object, ...]:
                return export_registry.version_layers(project, version_uid, prefix, where=where)

            def reader(project: object, record: object, where: object = where) -> object:
                return export_registry.table_layer(project, record, LABEL, where=where)

            export_registry.register(code, LABEL, lister, reader)
            self.addCleanup(export_registry.unregister, code, lister)

    def offered(self, family: str, name: str) -> object:
        (found,) = [item for item in export_registry.exportables(self.project, "uid-v1") if (item.family, item.name) == (family, name)]
        return found

    def test_a_a_layer_of_its_family_keeps_the_name_of_its_table(self) -> None:
        """RF-028-22, RF-006-25: el dato de la familia sale como lo lee ella, con el nombre de su tabla y sus filas iguales bit a bit."""
        layer = store.export_layer(self.project, self.offered("tst_lin", "tst_lin"))
        self.assertEqual((layer.name, layer.identifier), ("tst_lin_v01", f"{LABEL}: tst_lin_v01"))
        for got, expected in zip(layer.decoded(SRS).geometries, LINES[:2], strict=True):
            self.assertEqual(np.asarray(got, dtype=np.float64).tobytes(), expected.tobytes())
        self.assertEqual(store.export_layer(self.project, self.offered("tst_lin", "tst_lin_norte")).name, "tst_lin_norte_v01")

    def test_b_a_layer_of_another_dataset_takes_the_family_code(self) -> None:
        """RF-028-22, plan §5.8, 3: un dato que no es de la familia (la capa de entidades con solo los destinos del estéril) lleva el código de la
        familia en lugar del nombre del dato, en el nombre y en el identificador; las filas, las del filtro."""
        layer = store.export_layer(self.project, self.offered("tst_dumps", "tst_lin"))
        self.assertEqual((layer.name, layer.identifier), ("tst_dumps_v01", f"{LABEL}: tst_dumps_v01"))
        self.assertEqual(dict(layer.values)["name"], ("Dos",))
        self.assertEqual(np.asarray(layer.decoded(SRS).geometries[0]).tobytes(), LINES[1].tobytes())


if __name__ == "__main__":
    unittest.main()
