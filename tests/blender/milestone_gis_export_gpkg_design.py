# SPDX-License-Identifier: GPL-3.0-or-later
"""«Capas a GeoPackage…» con las capas de la versión activa (spec 028, T22; HU-028-3; RF-028-22, RF-006-25; plan 028 §5.3 y §5.8, 3; S-3; UI-04, UI-06/08,
UI-28; la corrección del frente norte, CE-028-07 con datos sintéticos).

Sobre el proyecto del hito H2 de la 018 (como ``test_pit_view_ops.py``: el de ``milestone_pit_ops.py`` con una corta circular ascendente creada en V01), la orden
``geoblender.gis_export_gpkg`` ofrece, además de lo de ``gis`` (en el mismo orden y con los mismos nombres de siempre), lo que ``design`` y ``reserves`` apuntan en
``gis.export_registry`` de la versión activa, cada capa con un nombre para personas y su versión y su estado; y exporta las polilíneas de la corta con su Z, el CRS del
proyecto y las coordenadas iguales bit a bit a las guardadas, como operación ``gis.export_gpkg``. Las pruebas, en el orden de sus letras sobre el mismo estado.

- RF-028-22, UI-04, UI-06/08 (a): la lista lleva primero lo de ``gis`` (sus nombres, en su orden) y después las capas de V01 con su nombre visible, nunca solo la clave
  interna, y «V01 · vigente»; sin versión activa, solo lo de ``gis``.
- RF-028-22, RF-006-25 (b): las polilíneas y la línea de cielo de la corta a un GeoPackage fuera del proyecto: cada capa con un nombre estable (el de su tabla:
  ``des_pit_v01``), su tipo, ``z = 1``, EPSG:25830 y cada coordenada igual bit a bit a la de la tabla del proyecto; la operación es ``gis.export_gpkg`` y sus ajustes dicen
  la versión y cada dato exportado con su contenido.
- RF-028-22 (c): un dato de la versión que no se ofrece (de otra familia) se rechaza con su nombre, sin empezar nada.

Pesa (el proyecto del hito H2 y una corta): va al paso «hito» de ``tools/check.py --completo``; se ejecuta con
``tools/run_blender_tests.py --patron milestone_gis_export_gpkg_design.py``.
"""

import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any

import bpy
import numpy as np

from tests.blender import milestone_pit_h2 as h2
from tests.blender import milestone_pit_ops as pit_ops
from tests.blender import test_platform_ops as platform_ops
from tests.support.trees import remove_tree

EXPORT_GPKG = "geoblender.gis_export_gpkg"
PIT_NAME = "Corta del frente norte"
JOB_WAIT_S = 120.0
EPSG = 25830


def _same(test: unittest.TestCase, got: object, expected: object) -> None:
    """``got`` y ``expected`` iguales bit a bit (también anidadas en listas)."""
    if isinstance(expected, list | tuple):
        test.assertEqual(len(got), len(expected))  # type: ignore[arg-type]
        for inner, wanted in zip(got, expected, strict=True):  # type: ignore[call-overload]
            _same(test, inner, wanted)
        return
    got, expected = np.asarray(got), np.asarray(expected)
    test.assertEqual((got.shape, got.dtype), (expected.shape, expected.dtype))
    test.assertTrue(np.array_equal(got.view(np.uint8), expected.view(np.uint8)))


class ExportGpkgDesignTest(pit_ops.PitOpsTest):
    """El proyecto del hito H2 con la extensión habilitada y la corta del frente norte creada en V01."""

    names = platform_ops.CreatePlatformTest.names
    state = platform_ops.CreatePlatformTest.state

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.gis_ops = h2._module("bl.ops.gis")
        cls.jobs_ops = h2._module("bl.ops.jobs")
        cls.vector = h2._module("gis.vector")
        cls.gpkg = h2._module("core.gpkg")
        cls.refresh()
        assert bpy.ops.geoblender.des_create_pit("EXEC_DEFAULT", **cls.form(cls, name=PIT_NAME)) == {"FINISHED"}  # type: ignore[arg-type]
        assert cls.create_pit(cls) == {"FINISHED"}  # type: ignore[arg-type]
        cls.refresh()
        folder = Path(tempfile.mkdtemp(prefix="gb-t22-"))
        cls.addClassCleanup(remove_tree, folder)
        cls.out = folder

    def setUp(self) -> None:
        super().setUp()
        self.addCleanup(self.jobs_ops.MONITOR.stop)
        assert bpy.ops.geoblender.core_set_active_version(version_uid=self.v01.uid) == {"FINISHED"}

    # --- Ayudas -------------------------------------------------------------------------------

    def rows(self, sql: str, *args: Any) -> list[tuple[Any, ...]]:
        with self.project.read() as conn:
            return conn.execute(sql, args).fetchall()

    def finish(self) -> None:
        """Avanza a mano el monitor de los trabajos y las incorporaciones hasta que no queda nada (sin temporizadores en ``blender -b``)."""
        runner = self.jobs_ops.MONITOR.runner
        deadline = time.monotonic() + JOB_WAIT_S
        while time.monotonic() < deadline:
            self.jobs_ops.tick()
            self.gis_ops.incorporation_tick()
            if not any(snapshot.active for snapshot in runner.snapshots()):
                self.jobs_ops.tick()
                while self.gis_ops.pending_incorporations():
                    self.gis_ops.incorporation_tick()
                return
            time.sleep(0.002)
        self.fail("los trabajos no terminan")

    def launch(self, **props: Any) -> str:
        """«Capas a GeoPackage…» desde un guion y su trabajo hasta el final; el uid de su operación."""
        before = set(self.session.pending_ingests())
        self.assertEqual(bpy.ops.geoblender.gis_export_gpkg("EXEC_DEFAULT", **props), {"FINISHED"})
        launched = [op for job, op in self.session.pending_ingests().items() if job not in before]
        self.assertEqual(len(launched), 1)
        self.finish()
        return str(launched[0])

    def stored(self, table: str) -> list[Any]:
        """Las coordenadas de cada fila con geometría de ``table`` en el GeoPackage del proyecto, por ``fid``."""
        with self.project.read() as conn:
            (column,) = conn.execute("SELECT column_name FROM gpkg_geometry_columns WHERE table_name = ?", (table,)).fetchone()
            blobs = [bytes(blob) for (blob,) in conn.execute(f'SELECT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL ORDER BY fid')]
        return [self.gpkg.decode_geometry(blob).coords for blob in blobs]

    # --- a: la lista --------------------------------------------------------------------------

    def test_a_the_list_offers_the_layers_of_the_active_version(self) -> None:
        """RF-028-22, UI-04, UI-06/08: primero lo de ``gis`` (los nombres y el orden de la 006) y después las capas de V01 con su nombre visible y «V01 · vigente»;
        las polilíneas de la corta, entre ellas; sin versión activa, solo lo de ``gis``."""
        gis_store = h2._module("gis.store")
        gis_names = [record.name for record in gis_store.list_gis_datasets(self.project, families=self.gis_ops.LAYER_FAMILIES)]
        choices = self.gis_ops.export_choices(self.project, self.v01.uid)
        names = [choice.name for choice in choices]
        self.assertEqual(sorted(names[:len(gis_names)]), sorted(gis_names))
        self.assertEqual([choice.label for choice in choices[:len(gis_names)]], names[:len(gis_names)])
        version = {choice.name: choice for choice in choices[len(gis_names):]}
        self.assertIn("des_pit", version)
        self.assertIn("des_sky", version)
        pit = version["des_pit"]
        self.assertEqual((pit.label, pit.detail), ("Polilíneas de las cortas", "V01 · vigente"))
        for choice in version.values():
            with self.subTest(capa=choice.name):
                self.assertNotEqual(choice.label, choice.name)
                self.assertTrue(choice.detail.startswith("V01 · "))
        self.assertEqual([choice.name for choice in self.gis_ops.export_choices(self.project, "")], names[:len(gis_names)])

    # --- b: exportar ----------------------------------------------------------------------------

    def test_b_the_pit_polylines_are_exported_with_z_bit_for_bit(self) -> None:
        """RF-028-22, RF-006-25 (CE-028-07 con datos sintéticos): las polilíneas y la línea de cielo de la corta a un GeoPackage fuera del proyecto, con su nombre
        estable, su tipo, Z y EPSG:25830, iguales bit a bit a las guardadas; la operación ``gis.export_gpkg`` con la versión y los datos exportados en sus ajustes."""
        target = self.out / "frente_norte.gpkg"
        uid = self.launch(filepath=str(target), items=[{"name": "des_pit", "selected": True}, {"name": "des_sky", "selected": True}])
        ((op_type, status, settings, message),) = self.rows("SELECT op_type, status, settings, message FROM gb_operation WHERE uid = ?", uid)
        self.assertEqual((op_type, status), ("gis.export_gpkg", "done"), message)
        settings = json.loads(settings)
        self.assertEqual((settings["layers"], settings["file"], settings["in_exports"], settings["version"]),
                         (["des_pit", "des_sky"], "frente_norte.gpkg", False, "V01"))
        tables = {}
        for name in ("des_pit", "des_sky"):
            ((dataset_uid, table, digest),) = self.rows("SELECT uid, locator, content_sha256 FROM gb_dataset WHERE name = ? AND version_uid = ? AND status = 'current'",
                                                        name, self.v01.uid)
            tables[name] = table
            self.assertIn({"name": name, "uid": dataset_uid, "table": table, "content_sha256": digest}, settings["version_layers"])
        self.assertEqual(tables["des_pit"], "des_pit_v01")
        self.assertIn("GeoPackage «frente_norte.gpkg» exportado con 2 capas", message)

        copy = self.vector.copy_source(target, self.out / "lectura")
        listed = {info.name: info for info in self.vector.list_layers(copy)}
        self.assertEqual(sorted(listed), sorted(tables.values()))
        for name, table in tables.items():
            with self.subTest(capa=table):
                info = listed[table]
                wanted = self.stored(table)
                self.assertGreater(len(wanted), 0)
                self.assertEqual((info.geometry_type, info.z, info.declared_crs.epsg, info.features), ("LINESTRING", 1, EPSG, len(wanted)))
                features = self.vector.read_layer(copy, table)
                for geometry, coords in zip(features.geometries, wanted, strict=True):
                    _same(self, geometry.coords, coords)
        with sqlite3.connect(f"file:{copy.as_posix()}?mode=ro", uri=True) as conn:
            identifiers = dict(conn.execute("SELECT table_name, identifier FROM gpkg_contents"))
        conn.close()
        self.assertEqual(identifiers["des_pit_v01"], "Polilíneas de las cortas: des_pit_v01")

    # --- c: lo que no se ofrece -------------------------------------------------------------------

    def test_c_a_version_dataset_that_is_not_offered_is_refused(self) -> None:
        """RF-028-22: un dato de la versión que no es de una familia registrada (la capa de entidades sin filtro, las cifras por banco…) se rechaza con su nombre y
        sin empezar nada."""
        (before,) = self.rows("SELECT count(*) FROM gb_operation")
        with self.assertRaises(RuntimeError) as caught:
            bpy.ops.geoblender.gis_export_gpkg("EXEC_DEFAULT", filepath=str(self.out / "nada.gpkg"), items=[{"name": "des_pbk_corta_del_frente_norte", "selected": True}])
        self.assertIn("des_pbk_corta_del_frente_norte", str(caught.exception))
        self.assertEqual(self.rows("SELECT count(*) FROM gb_operation"), [before])


for _name in [name for name in dir(pit_ops.PitOpsTest) if name.startswith("test_") and name not in ExportGpkgDesignTest.__dict__]:
    setattr(ExportGpkgDesignTest, _name, None)  # las pruebas de «Nueva corta…» no se repiten aquí


if __name__ == "__main__":
    unittest.main()
