# SPDX-License-Identifier: GPL-3.0-or-later
"""Exportar a CSV los perfiles guardados en un proyecto (spec 028, T07; RF-028-12, RF-028-02, RF-028-04; CE-028-03; D-29 de la 011).

Paso «hito» (``check.py --completo``): la clase crea su proyecto (el de ``milestone_profile_store.py``). Lo que no necesita proyecto está
en ``test_profile_csv.py``.

- **RF-028-12**: el CSV de un perfil del proyecto y el de uno de V01, reabiertos con ``tests/support/profile_csv.py``, dan las
  estaciones y las cotas que lee ``read_profile`` **bit a bit** (el hueco, celda vacía); la cabecera dice cada superficie con su dato,
  su versión («V01» o «Del proyecto»), su revisión abierta («V01.r1»), su estado y su hash, y el CRS y la referencia vertical del
  proyecto.
- **No modifica nada del proyecto**: ni el contador de cambios de la base, ni las operaciones, ni los datos, ni sus ficheros; exportar
  otra vez da los mismos bytes. Los rechazos (perfil que no está, extensión, dentro del proyecto fuera de ``exports/``, en solo lectura,
  un fichero que ya existe) no escriben nada.

Datos inventados: planos inclinados de 2 m en la ventana sintética de ``core_fixtures``.
"""

from __future__ import annotations

import shutil
import unittest
from pathlib import Path
from typing import Any, ClassVar

import numpy as np

from tests.support import profile_csv
from tests.support.package import import_geoblender
from tests.support.versions_fixtures import change_counter, files
from tests.unit.gis.milestone_profile_store import TRACE, ProfileProjectCase

store = import_geoblender("gis.profile_store")
gis_messages = import_geoblender("gis.messages")
paths = import_geoblender("core.paths")

NO_READ_ONLY = paths.ReadOnlyDirs.from_sources(None, [])


class _ReadOnly:
    """El proyecto como si se hubiese abierto en solo lectura."""

    def __init__(self, project: Any) -> None:
        self._project = project

    writable = False

    def __getattr__(self, name: str) -> Any:
        return getattr(self._project, name)


class ProfileCsvExportTest(ProfileProjectCase):
    out: ClassVar[Path]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        surfaces = [store.SurfaceInput("Terreno", "gis_dtm_terreno"), store.SurfaceInput("Vuelo", "gis_dtm_vuelo")]
        store.save_profile(cls.project, "Norte", surfaces, step_m=3.0, trace=TRACE)
        store.save_profile(cls.project, "Diseño", [store.SurfaceInput("Terreno", "gis_dtm_terreno"),
                                                   store.SurfaceInput("Diseño", "des_srf_diseno")],
                           step_m=4.0, trace=TRACE, version=cls.v1.uid)
        cls.out = Path(cls.project.root).parent.parent / "fuera"
        cls.out.mkdir(exist_ok=True)
        cls.addClassCleanup(shutil.rmtree, cls.out, ignore_errors=True)

    def snapshot(self) -> dict[str, Any]:
        with self.project.read() as conn:
            operations = conn.execute("SELECT uid, status FROM gb_operation ORDER BY rowid").fetchall()
            datasets = conn.execute("SELECT uid, status, content_sha256 FROM gb_dataset ORDER BY rowid").fetchall()
        return {"counter": change_counter(self.project.root), "operations": operations, "datasets": datasets,
                "files": files(self.project.root, skip=(), skip_dirs=("cache",))}

    def assertSameAsSaved(self, data: bytes, stored: Any) -> profile_csv.ParsedCsv:
        parsed = profile_csv.parse(data)
        self.assertEqual(parsed.surfaces, [item.surface for item in stored.surfaces])
        for section, found in zip(stored.sections, parsed.sections, strict=True):
            s, x, y, z = found.arrays()
            self.assertEqual(found.name, section.name)
            self.assertEqual(s.tobytes(), section.profile.stations.s.tobytes())
            self.assertEqual(x.tobytes(), section.profile.stations.x.tobytes())
            self.assertEqual(y.tobytes(), section.profile.stations.y.tobytes())
            self.assertTrue(np.array_equal(np.isnan(z), np.isnan(section.profile.z)))
            self.assertEqual(np.nan_to_num(z).tobytes(), np.nan_to_num(section.profile.z).tobytes())
        return parsed

    def test_the_csv_reopened_gives_the_saved_values_and_the_project_does_not_change(self) -> None:
        """RF-028-12, RF-028-04, RF-028-02 (CE-028-03): el CSV de un perfil del proyecto y el de uno de V01 reabiertos dan lo que lee
        ``read_profile`` bit a bit, con el hueco de «Terreno» como celda vacía; su cabecera, el CRS y la referencia vertical del
        proyecto y cada superficie con su versión y su revisión. Exportar no cambia nada del proyecto y otra vez da los mismos bytes."""
        before = self.snapshot()
        target = store.export_profile_csv(self.project, "Norte", self.out / "norte.csv", read_only=NO_READ_ONLY)
        self.assertEqual(target, self.out / "norte.csv")
        data = target.read_bytes()
        parsed = self.assertSameAsSaved(data, store.read_profile(self.project, "Norte"))
        self.assertTrue(np.isnan(parsed.sections[0].arrays()[3][0]).any(), "el hueco de «Terreno», celda vacía")
        record = self.project.record
        self.assertEqual(parsed.header[:5], [["Perfil", "Norte"], ["Proyecto", self.project.name], ["Versión", "Del proyecto"],
                                             ["Sistema de referencia", f"EPSG:{record.crs_epsg} ({record.crs_name})"],
                                             ["Referencia vertical", f"EPSG:{record.vcrs_epsg} ({record.vcrs_name})"]])
        self.assertEqual([row[:6] for row in parsed.header[5:]],
                         [["Superficie", "Terreno", "Dato", "gis_dtm_terreno", "Versión", "Del proyecto"],
                          ["Superficie", "Vuelo", "Dato", "gis_dtm_vuelo", "Versión", "Del proyecto"]])

        found = store.export_profile_csv(self.project, "Diseño", self.out / "diseno.csv", version_uid=self.v1.uid,
                                         read_only=NO_READ_ONLY)
        parsed = self.assertSameAsSaved(found.read_bytes(), store.read_profile(self.project, "Diseño", version_uid=self.v1.uid))
        self.assertEqual(parsed.header[2], ["Versión", "V01"])
        self.assertEqual(parsed.header[6][4:10], ["Versión", "V01", "Revisión", "V01.r1", "Estado", "vigente"])
        self.assertEqual(self.snapshot(), before)

        again = store.export_profile_csv(self.project, "Norte", self.out / "norte.csv", read_only=NO_READ_ONLY, overwrite=True)
        self.assertEqual(again.read_bytes(), data)
        self.assertEqual(self.snapshot(), before)

    def test_refusals_write_nothing(self) -> None:
        """RF-028-12, RF-008-15: el perfil que no está, otra extensión, dentro del proyecto fuera de ``exports/``, con el proyecto en
        solo lectura o sobre un fichero que ya existe se rechazan con su código y sin escribir nada; en ``exports/``, sí."""
        existing = self.out / "existe.csv"
        existing.write_bytes(b"antes")
        root = Path(self.project.root)
        before = self.snapshot()
        cases = (
            (lambda: store.export_profile_csv(self.project, "Sur", self.out / "sur.csv", read_only=NO_READ_ONLY), "gis.profile_unknown"),
            (lambda: store.export_profile_csv(self.project, "Norte", self.out / "norte.txt", read_only=NO_READ_ONLY),
             "gis.export_extension_invalid"),
            (lambda: store.export_profile_csv(self.project, "Norte", root / "norte.csv", read_only=NO_READ_ONLY),
             "gis.export_inside_project"),
            (lambda: store.export_profile_csv(_ReadOnly(self.project), "Norte", root / "exports" / "norte.csv", read_only=NO_READ_ONLY),
             "gis.export_read_only_project"),
            (lambda: store.export_profile_csv(self.project, "Norte", existing, read_only=NO_READ_ONLY), "gis.export_target_exists"),
        )
        for call, code in cases:
            with self.subTest(code=code), self.assertRaises(gis_messages.GisError) as caught:
                call()
            self.assertEqual(caught.exception.code, code)
        self.assertEqual(existing.read_bytes(), b"antes")
        self.assertEqual([item.name for item in self.out.iterdir() if item.name not in ("norte.csv", "diseno.csv")], ["existe.csv"])
        self.assertEqual(self.snapshot(), before)
        inside = store.export_profile_csv(self.project, "Norte", root / "exports" / "norte.csv", read_only=NO_READ_ONLY)
        self.assertTrue(inside.is_file())


if __name__ == "__main__":
    unittest.main()
