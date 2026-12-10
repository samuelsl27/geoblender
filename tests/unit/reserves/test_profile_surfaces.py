# SPDX-License-Identifier: GPL-3.0-or-later
"""Las superficies de un perfil (spec 028, T05; HU-028-1; RF-028-01, RF-028-02; plan 028 §2.1, §5.1, §5.3 y §5.8; supuestos §11).

- **RF-028-01** (§11): las superficies que puede usar un perfil con la versión activa son las de la cubicación (``surface_choices``: las rejillas vivas
  del proyecto y de la versión y las de versión congeladas en la revisión de la que parte) **más** el MDT de cada avance de esa versión (``res_mdt_``,
  de la 022) y las superficies de los destinos del estéril de esa versión (``des_dst_``, de la 031). Lo de otra versión no aparece; ni una rejilla de
  diferencias, ni la excavación de un avance, ni un TIN. ``surface_choices`` no cambia (la usa la cubicación de la 011).
- **RF-028-02**: cada una con su nombre (y el legible, si el dominio lo sabe), la referencia para leerla, su ``content_sha256`` (el de lo congelado, el de
  su revisión), su versión y su revisión (la abierta de su versión o la congelada) y su estado (vigente, congelada, obsoleta según la caché de la 008,
  o el estado del dato si falta, está bloqueado o dañado), con el CRS horizontal y vertical de su fichero; ``check_profile_references`` rechaza mezclar
  CRS o datum (``gis.profile_crs_mismatch``) y una superficie sin CRS legible (``gis.profile_surface_crs_undeclared``). Solo lee.
- **T33** (convergencia del H1; RF-028-02, UI-04, UI-06): la lista de un perfil no ofrece lo que no es una rejilla de cotas (la máscara de la 012,
  los códigos y los espesores del diseño); ``proposed_profile_surfaces`` marca de partida las de la versión activa y el terreno del que parten, si
  se distingue, o ninguna.

Datos sintéticos e inventados: el proyecto mínimo de ``test_surfaces`` (las tablas reales de los datos, las versiones, lo congelado y la caché de la
obsolescencia, sin disparadores), las dos tablas de los planes de la 022 y GeoTIFF de 48 × 80 celdas de 2 m.
"""

from __future__ import annotations

import contextlib
import hashlib
import sqlite3
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any

from tests.support import res_fixtures as fx
from tests.support.core_fixtures import project_tmp
from tests.support.package import import_geoblender
from tests.unit.reserves import test_surfaces as base

surfaces = import_geoblender("reserves.surfaces")
plan_store = import_geoblender("reserves.plan_store")
gis_messages = import_geoblender("gis.messages")
provenance_schema = import_geoblender("core.provenance.schema")

SurfaceRef = surfaces.SurfaceRef
GisError = gis_messages.GisError
NOW = base.NOW
PLAN = "Plan de prueba"


def _dataset(conn: sqlite3.Connection, name: str, locator: str, *, version: str = "", module: str = "gis", kind: str = "raster",
             status: str = "current") -> str:
    """Un dato con el contenido ``h-<uid>`` y el estado ``status``."""
    uid = base._dataset(conn, name, locator, version=version, module=module, kind=kind, store="rasters" if kind == "raster" else "meshes")
    conn.execute("UPDATE gb_dataset SET status = ? WHERE uid = ?", (status, uid))
    return uid


class ProfileSurfacesTest(unittest.TestCase):
    """RF-028-01, RF-028-02: V01 (r1 congelada, r2 abierta), V02 sin padre y V03, que parte de V01.r1.

    Del proyecto: ``gis_dtm_octubre``, ``gis_src_otro`` (otro datum vertical), ``gis_src_ajeno`` (otro CRS), ``gis_src_septiembre`` (falta su fichero) y un
    TIN. De V01: ``gis_dtm_final`` (congelado en V01.r1; su contenido vivo cambió después), el MDT de dos avances del plan ``pl01`` (el segundo, obsoleto),
    la excavación de un avance y una rejilla de diferencias (que no son superficies) y el estado de un destino. De V02: el MDT del primer avance y el estado
    del destino, con los mismos nombres de plan y destino."""

    @classmethod
    def setUpClass(cls) -> None:
        root = cls.enterClassContext(project_tmp("gb-028-t05-"))
        files = {
            "octubre": ("rasters/gis_dtm_octubre.tif", 610.0, {}),
            "otro": ("rasters/gis_src_otro.tif", 600.0, {"vertical": base.OTHER_VERTICAL}),
            "ajeno": ("rasters/gis_src_ajeno.tif", 605.0, {"crs": base.OTHER_CRS}),
            "final_v01": ("rasters/gis_dtm_final_v01.tif", 580.0, {}),
            "final_v01_r1": ("snapshots/V01.r1/rasters/gis_dtm_final_v01.tif", 585.0, {}),
            "mdt_a1_v01": ("rasters/res_mdt_pl01_a1.tif", 590.0, {}),
            "mdt_a2_v01": ("rasters/res_mdt_pl01_a2.tif", 588.0, {}),
            "exc_a1_v01": ("rasters/res_exc_pl01_a1.tif", 5.0, {}),
            "dst_v01": ("rasters/des_dst_dmp_001_ene_v01.tif", 615.0, {}),
            "mdt_a1_v02": ("rasters/res_mdt_pl01_a1_v02.tif", 592.0, {}),
            "dst_v02": ("rasters/des_dst_dmp_001_ene_v02.tif", 616.0, {}),
        }
        for locator, level, options in files.values():
            base._write(Path(root, *locator.split("/")), base._plane(level), **options)
        locators = {key: value[0] for key, value in files.items()}
        conn = sqlite3.connect(root / "project.gpkg")
        try:
            with conn:
                base._schema(conn)
                conn.execute(provenance_schema.TABLES["gb_stale"])
                conn.execute(plan_store._DDL[plan_store.PLAN_TABLE])
                conn.execute(plan_store._DDL[plan_store.PERIOD_TABLE])
                conn.execute("INSERT INTO res_plan (uid, code, name, created_by, created_at) VALUES ('p-1', 'pl01', ?, 'prueba', ?)", (PLAN, NOW))
                conn.executemany("INSERT INTO res_plan_period (plan, position, code, name) VALUES ('pl01', ?, ?, ?)",
                                 ((1, "a1", "Primer año"), (2, "a2", "Segundo año")))
                v1 = base._version(conn, "V01")
                cls.v1_r1 = base._revision(conn, v1, 1, frozen=True)
                cls.v1_r2 = base._revision(conn, v1, 2)
                v2 = base._version(conn, "V02")
                cls.v2_r1 = base._revision(conn, v2, 1)
                v3 = base._version(conn, "V03", parent=v1, parent_revision=cls.v1_r1)
                cls.v3_r1 = base._revision(conn, v3, 1)
                uids = {
                    "octubre": _dataset(conn, "gis_dtm_octubre", locators["octubre"]),
                    "otro": _dataset(conn, "gis_src_otro", locators["otro"]),
                    "ajeno": _dataset(conn, "gis_src_ajeno", locators["ajeno"]),
                    "septiembre": _dataset(conn, "gis_src_septiembre", "rasters/gis_src_septiembre.tif", status="missing"),
                    "final_v01": _dataset(conn, "gis_dtm_final", locators["final_v01"], version=v1),
                    "mdt_a1_v01": _dataset(conn, "res_mdt_pl01_a1", locators["mdt_a1_v01"], version=v1, module="res"),
                    "mdt_a2_v01": _dataset(conn, "res_mdt_pl01_a2", locators["mdt_a2_v01"], version=v1, module="res"),
                    "dst_v01": _dataset(conn, "des_dst_dmp_001_ene_v01", locators["dst_v01"], version=v1, module="des"),
                    "mdt_a1_v02": _dataset(conn, "res_mdt_pl01_a1", locators["mdt_a1_v02"], version=v2, module="res"),
                    "dst_v02": _dataset(conn, "des_dst_dmp_001_ene_v02", locators["dst_v02"], version=v2, module="des"),
                }
                _dataset(conn, "gis_tin_puntos", "meshes/gis_tin_puntos.npz", kind="mesh")
                _dataset(conn, "res_exc_pl01_a1", locators["exc_a1_v01"], version=v1, module="res")
                _dataset(conn, "res_dif_mensual", locators["exc_a1_v01"], version=v1, module="res")
                base._item(conn, cls.v1_r1, uids["final_v01"], "produced", path=locators["final_v01_r1"], copied=True)
                conn.execute("UPDATE gb_dataset SET content_sha256 = 'h-final-recalculado' WHERE uid = ?", (uids["final_v01"],))
                conn.execute("INSERT INTO gb_stale (item_kind, item_uid, cause_kind, subject_uid, since) VALUES ('dataset', ?, 'dataset_changed', 'd-x', ?)",
                             (uids["mdt_a2_v01"], NOW))
        finally:
            conn.close()
        cls.project = base._Project(root)
        cls.versions = {"": "", "V01": v1, "V02": v2, "V03": v3}
        cls.uids = uids

    def listed(self, version: str) -> tuple[Any, ...]:
        return surfaces.profile_surfaces(self.project, self.versions[version])

    def by_name(self, version: str) -> dict[str, Any]:
        found = self.listed(version)
        self.assertEqual(len({item.name for item in found}), len(found), "cada superficie, una vez")
        return {item.name: item for item in found}

    def test_a_choices_then_the_advances_and_the_dumps_of_the_version(self) -> None:
        """RF-028-01 (§11): las de ``surface_choices`` en su orden, con el estado de los destinos de la versión entre ellas, y después el MDT de cada avance
        de **esa** versión en el orden de sus periodos; lo de otra versión, la excavación, las diferencias y el TIN no aparecen."""
        project = ["gis_dtm_octubre", "gis_src_ajeno", "gis_src_otro", "gis_src_septiembre"]
        expected = {
            "": [(name, "surface") for name in project],
            "V01": [("des_dst_dmp_001_ene_v01", "dump"), ("gis_dtm_final", "surface"), *((name, "surface") for name in project),
                    ("res_mdt_pl01_a1", "advance"), ("res_mdt_pl01_a2", "advance")],
            "V02": [("des_dst_dmp_001_ene_v02", "dump"), *((name, "surface") for name in project), ("res_mdt_pl01_a1", "advance")],
            "V03": [*((name, "surface") for name in project), ("gis_dtm_final", "surface")],
        }
        for version, names in expected.items():
            with self.subTest(version=version):
                found = self.listed(version)
                self.assertEqual([(item.name, item.origin) for item in found], names)
                owners = {item.version_uid for item in found if item.status != "frozen"}
                self.assertLessEqual(owners, {"", self.versions[version]}, "nada vivo de otra versión")
        self.assertEqual(self.by_name("V02")["res_mdt_pl01_a1"].uid, self.uids["mdt_a1_v02"])
        self.assertEqual(self.by_name("V01")["res_mdt_pl01_a1"].uid, self.uids["mdt_a1_v01"])

    def test_b_surface_choices_does_not_change(self) -> None:
        """RF-028-01; RF-011-02: la lista empieza por ``surface_choices`` tal cual (la misma referencia, el mismo dato, la misma versión del dato vivo y
        la misma revisión de lo congelado, en el mismo orden); la de la cubicación no ve los MDT de los avances."""
        for version, uid in self.versions.items():
            with self.subTest(version=version):
                choices = surfaces.surface_choices(self.project, version_uid=uid)
                found = self.listed(version)
                self.assertEqual([(item.ref, item.uid, item.revision_uid if item.status == "frozen" else None,
                                   item.version_uid if item.status != "frozen" else "") for item in found[:len(choices)]],
                                 [(item.ref, item.uid, item.revision_uid, item.version_uid) for item in choices])
                self.assertFalse([item for item in choices if item.name.startswith("res_")])

    def test_c_reference_hash_version_revision_and_status(self) -> None:
        """RF-028-02: la referencia para leerla, el hash de su contenido (el de lo congelado, el de su revisión, no el del dato vivo, que cambió), la
        versión y la revisión (la abierta de su versión; la congelada; ninguna del proyecto) y el estado: vigente, congelada, obsoleta (``gb_stale``) o
        el del dato (falta)."""
        v01 = self.by_name("V01")
        self.assertEqual(
            {name: (item.ref, item.content_sha256, item.version, item.revision, item.revision_uid, item.status) for name, item in v01.items()},
            {
                "des_dst_dmp_001_ene_v01": (SurfaceRef(dataset="des_dst_dmp_001_ene_v01"), f"h-{self.uids['dst_v01']}", "V01", "V01.r2", self.v1_r2,
                                            "current"),
                "gis_dtm_final": (SurfaceRef(dataset="gis_dtm_final"), "h-final-recalculado", "V01", "V01.r2", self.v1_r2, "current"),
                "gis_dtm_octubre": (SurfaceRef(dataset="gis_dtm_octubre"), f"h-{self.uids['octubre']}", "", None, None, "current"),
                "gis_src_ajeno": (SurfaceRef(dataset="gis_src_ajeno"), f"h-{self.uids['ajeno']}", "", None, None, "current"),
                "gis_src_otro": (SurfaceRef(dataset="gis_src_otro"), f"h-{self.uids['otro']}", "", None, None, "current"),
                "gis_src_septiembre": (SurfaceRef(dataset="gis_src_septiembre"), f"h-{self.uids['septiembre']}", "", None, None, "missing"),
                "res_mdt_pl01_a1": (SurfaceRef(dataset="res_mdt_pl01_a1"), f"h-{self.uids['mdt_a1_v01']}", "V01", "V01.r2", self.v1_r2, "current"),
                "res_mdt_pl01_a2": (SurfaceRef(dataset="res_mdt_pl01_a2"), f"h-{self.uids['mdt_a2_v01']}", "V01", "V01.r2", self.v1_r2, "stale"),
            })
        frozen = self.by_name("V03")["gis_dtm_final"]
        self.assertEqual((frozen.ref, frozen.uid, frozen.content_sha256, frozen.version_uid, frozen.version, frozen.revision, frozen.revision_uid,
                          frozen.status),
                         (SurfaceRef(frozen="gis_dtm_final"), self.uids["final_v01"], f"h-{self.uids['final_v01']}", self.versions["V01"], "V01",
                          "V01.r1", self.v1_r1, "frozen"))
        mdt = self.by_name("V02")["res_mdt_pl01_a1"]
        self.assertEqual((mdt.version_uid, mdt.version, mdt.revision, mdt.status), (self.versions["V02"], "V02", "V02.r1", "current"))

    def test_d_names_for_a_person(self) -> None:
        """RF-028-02, UI-08: el MDT de un avance lleva el nombre legible de su periodo y su plan, nunca la clave; lo demás, sin él (lo da ``bl``); el
        nombre que se enseña es el legible o, sin él, el del dato."""
        v01 = self.by_name("V01")
        self.assertEqual((v01["res_mdt_pl01_a1"].label, v01["res_mdt_pl01_a2"].label),
                         (f"MDT de «Primer año» de «{PLAN}»", f"MDT de «Segundo año» de «{PLAN}»"))
        self.assertEqual(v01["res_mdt_pl01_a1"].shown, f"MDT de «Primer año» de «{PLAN}»")
        self.assertEqual((v01["gis_dtm_octubre"].label, v01["gis_dtm_octubre"].shown), ("", "gis_dtm_octubre"))

    def test_e_horizontal_and_vertical_references(self) -> None:
        """RF-028-02: el CRS horizontal y el vertical de cada una, los que declara su fichero (de lo congelado, su copia); sin fichero, ninguno."""
        found = self.by_name("V01")
        references = {name: (item.crs, item.vertical) for name, item in found.items()}
        self.assertEqual(references.pop("gis_src_otro"), (fx.CRS, base.OTHER_VERTICAL))
        self.assertEqual(references.pop("gis_src_ajeno"), (base.OTHER_CRS, fx.VERTICAL))
        self.assertEqual(references.pop("gis_src_septiembre"), (None, None))
        self.assertEqual(set(references.values()), {(fx.CRS, fx.VERTICAL)})
        frozen = self.by_name("V03")["gis_dtm_final"]
        self.assertEqual((frozen.crs, frozen.vertical), (fx.CRS, fx.VERTICAL))

    def test_f_a_profile_does_not_mix_references(self) -> None:
        """RF-028-02: superficies en el mismo CRS y datum pasan; con otro datum vertical u otro CRS, ``gis.profile_crs_mismatch`` con las dos y la
        diferencia; sin CRS legible (falta su fichero), ``gis.profile_surface_crs_undeclared``. No se supone el del proyecto."""
        found = self.by_name("V01")
        surfaces.check_profile_references([found["gis_dtm_octubre"], found["res_mdt_pl01_a1"], found["des_dst_dmp_001_ene_v01"]])
        surfaces.check_profile_references([found["gis_src_otro"]])
        surfaces.check_profile_references([])
        cases = (
            ("gis_src_otro", "vertical", f"EPSG:{base.OTHER_VERTICAL.epsg}"),
            ("gis_src_ajeno", "crs", f"EPSG:{base.OTHER_CRS.epsg}"),
        )
        for name, field, value in cases:
            with self.subTest(name=name):
                with self.assertRaises(GisError) as caught:
                    surfaces.check_profile_references([found["gis_dtm_octubre"], found["res_mdt_pl01_a1"], found[name]])
                error = caught.exception
                self.assertEqual((error.code, error.field, error.value), ("gis.profile_crs_mismatch", field, value))
                for part in ("«gis_dtm_octubre»", f"«{name}»", value):
                    self.assertIn(part, error.text)
        with self.assertRaises(GisError) as caught:
            surfaces.check_profile_references([found["gis_dtm_octubre"], found["gis_src_septiembre"]])
        self.assertEqual(caught.exception.code, "gis.profile_surface_crs_undeclared")
        self.assertIn("«gis_src_septiembre»", caught.exception.text)
        with self.assertRaises(TypeError):
            surfaces.check_profile_references([SurfaceRef(dataset="gis_dtm_octubre")])

    def test_g_it_only_reads(self) -> None:
        """RF-028-01: listar no cambia el proyecto (ni la base ni sus ficheros)."""
        def digest() -> str:
            found = hashlib.sha256()
            for path in sorted(self.project.root.rglob("*")):
                if path.is_file():
                    found.update(path.relative_to(self.project.root).as_posix().encode())
                    found.update(path.read_bytes())
            return found.hexdigest()

        before = digest()
        for version in self.versions:
            self.listed(version)
        self.assertEqual(digest(), before)
        with contextlib.closing(sqlite3.connect(self.project.root / "project.gpkg")) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM gb_stale").fetchone(), (1,))


class ProfileListTest(unittest.TestCase):
    """Spec 028, T33 (convergencia del H1; RF-028-02, UI-04, UI-06/08): qué ofrece la lista de un perfil y qué marca de partida.

    Del proyecto: dos MDT de la 006, ``gis_dtm_llano`` (el terreno: lo consumen las dos operaciones que escribieron lo de V01) y ``gis_dtm_otro``, y
    ``gis_src_base`` (lo consume solo una). De V01: la superficie de una corta (``des_psf_corta``, de la operación ``op-pit``), el MDT de un avance
    (``op-adv``) y las rejillas que **no son cotas**: la máscara de las restricciones de la 012 (``gis_msk``), un recinto excavable (``des_rcn_``), una
    clasificación (``des_cls_``), lo alcanzable por las pistas (``des_acc_``) y dos espesores (``des_stt_``, ``des_bdt_``). V02, vacía."""

    @classmethod
    def setUpClass(cls) -> None:
        root = cls.enterClassContext(project_tmp("gb-028-t33-"))
        names = {"gis_dtm_llano": "", "gis_dtm_otro": "", "gis_src_base": "", "des_psf_corta": "V01", "res_mdt_pl01_a1": "V01",
                 "gis_msk": "V01", "des_rcn_recinto": "V01", "des_cls_cantera": "V01", "des_acc_pistas": "V01", "des_stt_acopios_arena": "V01",
                 "des_bdt_cuerpo": "V01"}
        conn = sqlite3.connect(root / "project.gpkg")
        try:
            with conn:
                base._schema(conn)
                conn.execute(provenance_schema.TABLES["gb_operation_io"])
                conn.execute(plan_store._DDL[plan_store.PLAN_TABLE])
                conn.execute(plan_store._DDL[plan_store.PERIOD_TABLE])
                conn.execute("INSERT INTO res_plan (uid, code, name, created_by, created_at) VALUES ('p-1', 'pl01', ?, 'prueba', ?)", (PLAN, NOW))
                conn.execute("INSERT INTO res_plan_period (plan, position, code, name) VALUES ('pl01', 1, 'a1', 'Primer año')")
                v1 = base._version(conn, "V01")
                base._revision(conn, v1, 1)
                v2 = base._version(conn, "V02")
                base._revision(conn, v2, 1)
                uids = {}
                for number, (name, version) in enumerate(names.items()):
                    locator = f"rasters/{name}{'_v01' if version else ''}.tif"
                    base._write(Path(root, *locator.split("/")), base._plane(600.0 - number))
                    module = name.partition("_")[0]
                    uids[name] = _dataset(conn, name, locator, version=v1 if version else "", module=module)
                conn.executemany("UPDATE gb_dataset SET operation_uid = ? WHERE uid = ?",
                                 (("op-pit", uids["des_psf_corta"]), ("op-adv", uids["res_mdt_pl01_a1"])))
                conn.executemany("INSERT INTO gb_operation_io (operation_uid, direction, item_kind, item_uid, content_sha256, role) "
                                 "VALUES (?, 'in', 'dataset', ?, 'h', ?)",
                                 (("op-pit", uids["gis_dtm_llano"], "surface"), ("op-pit", uids["gis_msk"], "masks_classes"),
                                  ("op-adv", uids["gis_dtm_llano"], "start"), ("op-adv", uids["des_psf_corta"], "final_f1"),
                                  ("op-adv", uids["gis_src_base"], "base_u1")))
        finally:
            conn.close()
        cls.project = base._Project(root)
        cls.v1, cls.v2 = v1, v2
        cls.uids = uids

    def test_a_only_elevation_grids_are_offered(self) -> None:
        """RF-028-02, UI-06: la lista de un perfil no ofrece lo que no es una superficie de cotas (la máscara de la 012, el recinto, la clasificación,
        lo alcanzable y los espesores); las cotas, todas. La de la cubicación (``surface_choices``) no cambia."""
        found = [item.name for item in surfaces.profile_surfaces(self.project, self.v1)]
        self.assertEqual(found, ["des_psf_corta", "gis_dtm_llano", "gis_dtm_otro", "gis_src_base", "res_mdt_pl01_a1"])
        self.assertIn("gis_msk", [item.name for item in surfaces.surface_choices(self.project, version_uid=self.v1)])
        for name in ("gis_msk", "des_rcn_recinto", "des_cls_cantera", "des_acc_pistas", "des_stt_acopios_arena", "des_bdt_cuerpo"):
            self.assertFalse(surfaces.is_elevation_grid(name), name)
        for name in ("gis_dtm_llano", "gis_src_base", "des_psf_corta", "des_srf_diseno", "des_brm_bermas", "res_mdt_pl01_a1", "gis_mskx"):
            self.assertTrue(surfaces.is_elevation_grid(name), name)

    def test_b_proposed_the_version_and_the_terrain_it_starts_from(self) -> None:
        """RF-028-02, UI-04 (T33): de partida, las de la versión activa y el terreno que consumen todas las operaciones que las escribieron (no la base,
        que consume solo una, ni el otro MDT)."""
        offered = surfaces.profile_surfaces(self.project, self.v1)
        proposed = surfaces.proposed_profile_surfaces(self.project, offered, self.v1)
        self.assertEqual(proposed, (self.uids["des_psf_corta"], self.uids["gis_dtm_llano"], self.uids["res_mdt_pl01_a1"]))

    def test_c_without_the_version_the_terrain_only_if_it_is_the_only_one(self) -> None:
        """UI-04 (T33): sin nada de la versión activa (V02, o sin versión), el terreno solo si es el único MDT del proyecto; con tres, ninguna (la
        interfaz pide elegir). Lo congelado o lo que falta no se propone."""
        for version in ("", self.v2):
            with self.subTest(version=version):
                offered = surfaces.profile_surfaces(self.project, version)
                self.assertEqual(surfaces.proposed_profile_surfaces(self.project, offered, version), ())
                alone = [item for item in offered if item.name == "gis_dtm_otro"]
                self.assertEqual(surfaces.proposed_profile_surfaces(self.project, alone, version), (self.uids["gis_dtm_otro"],))
                missing = [replace(item, status=surfaces.SurfaceStatus.MISSING) for item in alone]
                self.assertEqual(surfaces.proposed_profile_surfaces(self.project, missing, version), ())


if __name__ == "__main__":
    unittest.main()
