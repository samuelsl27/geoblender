# SPDX-License-Identifier: GPL-3.0-or-later
"""Las superficies de un perfil en el proyecto sintético de la 022 (spec 028, T05; HU-028-1; RF-028-01, RF-028-02; plan 028 §5.1 y §5.3).

Lo que ``test_profile_surfaces`` comprueba con un proyecto mínimo, aquí con el proyecto de la cantera de la 022 con su plan «Ampliación este» y sus
avances **creados de verdad** en V01 (``test_plan_names.NamesCase``): el MDT de cada avance aparece en la lista de la versión, con el hash de su
registro, la versión, la revisión abierta, el estado vigente, el nombre legible y el CRS y el datum del proyecto; en V02, que no tiene avances, no. La
clase tarda más de 1 s: va al paso «hito» de ``check.py --completo``.
"""

from __future__ import annotations

import unittest

from tests.support.package import import_geoblender
from tests.support.phases_project import project_digest
from tests.unit.reserves import test_plan_names as names

surfaces = import_geoblender("reserves.surfaces")
gis_store = import_geoblender("gis.store")
versions_read = import_geoblender("core.versions.read")


class ProfileSurfacesOfTheAdvancesTest(names.NamesCase):
    """RF-028-01, RF-028-02: los MDT de los avances de la 022 son superficies del perfil de su versión."""

    def test_a_the_mdt_of_each_advance_is_a_surface_of_its_version(self) -> None:
        """RF-028-01 (§11): tras las de ``surface_choices`` (sin cambiar) que son rejillas de cotas (sin la máscara de la 012: T33), el MDT de cada
        avance de V01, en el orden de sus periodos y con su nombre legible; en V02, ninguno; nada vivo de otra versión."""
        listed = surfaces.surface_choices(self.project, version_uid=self.v1.uid)
        choices = [item for item in listed if surfaces.is_elevation_grid(item.name)]
        self.assertIn("gis_msk", {item.name for item in listed} - {item.name for item in choices})
        found = surfaces.profile_surfaces(self.project, self.v1.uid)
        self.assertEqual([(item.ref, item.uid) for item in found[:len(choices)]], [(item.ref, item.uid) for item in choices])
        advances = [item for item in found if item.origin == surfaces.ORIGIN_ADVANCE]
        self.assertEqual([item.name for item in advances], [f"res_mdt_{self.code}_a{number}" for number in range(1, 5)])
        self.assertEqual([item.label for item in advances], [f"MDT de «A{number}» de «{names.PLAN}»" for number in range(1, 5)])
        self.assertEqual(found[len(choices):], tuple(advances))
        self.assertLessEqual({item.version_uid for item in found if item.status != "frozen"}, {"", self.v1.uid})
        other = surfaces.profile_surfaces(self.project, self.v2.uid)
        self.assertFalse([item for item in other if item.name.startswith("res_")])

    def test_b_hash_version_revision_status_and_references(self) -> None:
        """RF-028-02: cada MDT con el hash de su registro, V01 y su revisión abierta, vigente, y el CRS y el datum del proyecto; todas las de la versión
        se pueden juntar en un perfil (``check_profile_references``). Solo lee."""
        crs, vertical = gis_store.project_references(self.project)
        before = project_digest(self.project.root)
        found = surfaces.profile_surfaces(self.project, self.v1.uid)
        with self.project.read() as conn:
            opened = versions_read.open_revision(conn, self.v1.uid)
            hashes = dict(conn.execute("SELECT uid, content_sha256 FROM gb_dataset WHERE version_uid = ? AND name LIKE 'res!_mdt!_%' ESCAPE '!'",
                                       (self.v1.uid,)).fetchall())
        advances = [item for item in found if item.origin == surfaces.ORIGIN_ADVANCE]
        self.assertEqual(len(advances), 4)
        for item in advances:
            with self.subTest(surface=item.name):
                self.assertEqual((item.content_sha256, item.version, item.revision, item.revision_uid, item.status, item.crs, item.vertical),
                                 (hashes[item.uid], self.v1.code, opened.label(self.v1.code), opened.uid, "current", crs, vertical))
                self.assertEqual(len(item.content_sha256), 64)
        surfaces.check_profile_references([item for item in found if item.crs is not None])
        self.assertEqual(project_digest(self.project.root), before)


if __name__ == "__main__":
    unittest.main()
