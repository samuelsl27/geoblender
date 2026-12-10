# SPDX-License-Identifier: GPL-3.0-or-later
"""HITO H1 de los perfiles, la parte automática: CE-028-01 a 03 **de principio a fin** con el motor real y un proyecto (spec 028, T13;
HU-028-1 y 2; RF-028-01, RF-028-02, RF-028-04, RF-028-05, RF-028-07, RF-028-12; plan 028 §7.1 y §7.5).

Lo que en ``tests/referencia/gis/test_ref_profiles.py`` se comprueba con las rejillas en memoria, aquí pasa por **todo lo que hay sin
Blender**, en coordenadas absolutas a 4,4 Mm (``E0, N0 = 700 000, 4 400 000``): las superficies se escriben como GeoTIFF en un proyecto
(del proyecto y de V01), ``reserves.surfaces.profile_surfaces`` las ofrece, ``gis.profile_store`` guarda el perfil (en el proyecto o, con
una superficie de V01, en V01: DIFF-028c) leyendo cada superficie de su fichero, ``read_profile`` lo lee de sus tablas, el CSV se escribe
con ``export_profile_csv`` y se reabre con ``tests/support/profile_csv.py`` (que no importa el producto). Las cifras se comparan con el
oráculo a mano (``tests/support/profile_hand.py``) y con la fórmula analítica:

- **CE-028-01** (RF-028-01, RF-028-02, RF-028-04, RF-028-05): el plano inclinado, con la traza de tres vértices dibujada y con la línea a
  −81° de una capa (``TraceLayer``): estaciones bit a bit las del oráculo, cotas a ≤ 10⁻⁹ m de la analítica y de la bilineal a mano; la
  abscisa final de la traza a −81° es su longitud (180 m). Con una superficie de V01 con un bloque sin dato, el perfil va a V01 y los
  huecos son los del oráculo.
- **CE-028-02** (RF-028-01): el cono de la 006 por su vértice, de oeste a este y a −81°: ≤ 0,01 m del teórico para r ≥ 20 m y ≤ 10⁻⁹ m
  de la bilineal a mano; la abscisa es la distancia en planta (el alzado no sale comprimido).
- **CE-028-03** (RF-028-07, RF-028-05, RF-028-12): la serie cada 50 m del eje en L **de una capa**, guardada en V01 y releída: los PK y
  los nombres P-0+000 a P-0+250 y el longitudinal, cada transversal bit a bit el del oráculo y perpendicular al eje (±0,01°), las cotas
  a ≤ 10⁻⁹ m; su CSV reabierto da lo guardado **bit a bit**, con los huecos como celdas vacías.

Cada CSV de los tres reabierto da lo que lee ``read_profile`` bit a bit (RF-028-12). Además, :class:`RecorridoProjectTest` construye el
proyecto del recorrido en pantalla (``tests.support.profile_h1_project``: terreno, corta de la 018 y dos avances de la 022 en V01) y
comprueba que ``profile_surfaces`` lo ofrece todo (RF-028-01). Paso «hito» (``check.py --completo``): cada clase crea su proyecto. Datos
inventados (los de los casos de referencia).
"""

from __future__ import annotations

import math
import shutil
import sys
import unittest
from pathlib import Path
from typing import Any, ClassVar

import numpy as np

from tests.referencia.gis import test_ref_profiles as ref
from tests.support import constraints_project as cp
from tests.support import phases_project as pp
from tests.support import profile_csv
from tests.support import profile_h1_project as h1_project
from tests.support import profile_hand as hand
from tests.support.core_fixtures import FakeClock, FakePids, project_tmp
from tests.support.package import import_geoblender
from tests.unit.gis.milestone_profile_store import CRS, VERTICAL, ProfileProjectCase

store = import_geoblender("gis.profile_store")
profiles = import_geoblender("gis.profiles")
read_geotiff = import_geoblender("gis.geotiff.reader").read_geotiff
open_mod = import_geoblender("core.project.open")
userdata = import_geoblender("core.userdata")
registry = import_geoblender("core.datasets.registry")
versions_read = import_geoblender("core.versions.read")
gis_raster = import_geoblender("gis.raster")
gis_grid = import_geoblender("gis.grid")
surfaces_mod = import_geoblender("reserves.surfaces")
paths = import_geoblender("core.paths")

NO_READ_ONLY = paths.ReadOnlyDirs.from_sources(None, [])
STEP_M = ref.STEP_M
TOL_M = ref.TOL_PLANE_M
PLANE_NAME = "gis_dtm_h1_plano"
CONE_NAME = "gis_dtm_h1_cono"
HOLED_NAME = "des_srf_h1_explotacion"
AXES = "gis_fea_h1_ejes"
L_AXIS, SKEWED_LINE = 1, 2
"""Las líneas de la capa :data:`AXES`: el eje en L de CE-028-03 y la traza a −81° de CE-028-01."""
CONE_HALF_M = 55.0


def _raster(spec: hand.GridSpec, values: np.ndarray) -> Any:
    grid = gis_grid.Grid(spec.west, spec.north, spec.dx, spec.dy, spec.ncols, spec.nrows)
    return gis_raster.Raster(grid, values, CRS, VERTICAL)


def plane_values() -> np.ndarray:
    return ref.PLANE.z(*ref.PLANE_GRID.centers())


def holed_values() -> np.ndarray:
    """El plano + 5 m con un bloque sin dato (el de CE-028-03, segunda parte)."""
    values = plane_values() + 5.0
    values[100:140, 60:120] = np.nan
    return values


def cone_values() -> np.ndarray:
    return hand.cone_z(*ref.CONE_GRID.centers())


def cone_skewed() -> list[tuple[float, float]]:
    """La traza a −81° por el vértice del cono, de 110 m, dentro de la rejilla."""
    angle = math.radians(ref.ANGLE_DEG)
    ux, uy = math.cos(angle), math.sin(angle)
    ax, ay = hand.CONE_APEX
    return [(ax - CONE_HALF_M * ux, ay - CONE_HALF_M * uy), (ax + CONE_HALF_M * ux, ay + CONE_HALF_M * uy)]


class ProfilesH1Test(ProfileProjectCase):
    """RF-028-01, RF-028-05, RF-028-07, RF-028-12: CE-028-01 a 03 de la superficie del proyecto al CSV reabierto."""

    out: ClassVar[Path]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.write_surface(PLANE_NAME, _raster(ref.PLANE_GRID, plane_values()))
        cls.write_surface(CONE_NAME, _raster(ref.CONE_GRID, cone_values()))
        cls.write_surface(HOLED_NAME, _raster(ref.PLANE_GRID, holed_values()), module="des", version=cls.v1)
        lines = (((np.asarray(ref.SERIES_AXIS, dtype=np.float64),),), ((np.asarray(ref.PLANE_SKEWED, dtype=np.float64),),))
        pp.write_layer(cls.project, cls.clock, pp.Layer(AXES, "line", lines, (("nombre", "TEXT"),), (("Eje en L",), ("Traza a −81°",))))
        cls.out = Path(cls.project.root).parent.parent / "csv"
        cls.out.mkdir(exist_ok=True)
        cls.addClassCleanup(shutil.rmtree, cls.out, ignore_errors=True)

    # --- Ayudas ----------------------------------------------------------------------------------------------------------

    def offered(self) -> dict[str, Any]:
        """Las superficies que ofrece el perfil con V01 activa, por el nombre de su dato."""
        return {item.name: item for item in surfaces_mod.profile_surfaces(self.project, self.v1.uid)}

    def inputs(self, *names: str) -> list[Any]:
        """Las superficies ``names`` como las pide la orden: su nombre visible y su uid, de ``profile_surfaces``."""
        found = self.offered()
        return [store.SurfaceInput(found[name].shown, found[name].uid) for name in names]

    def assertStations(self, section: Any, trace: Any) -> hand.Stations:  # noqa: N802
        """Las estaciones guardadas son, bit a bit, las del oráculo en la traza ``trace``; las devuelve."""
        expected = hand.stations(trace, STEP_M)
        points = section.profile.stations
        for name in ("s", "x", "y", "vertex"):
            self.assertTrue(np.array_equal(getattr(points, name), getattr(expected, name)), f"{section.name}: {name}")
        return expected

    def assertCsvRoundTrip(self, name: str, version_uid: str = "") -> profile_csv.ParsedCsv:  # noqa: N802
        """RF-028-12: el CSV de ``name`` reabierto da lo que lee ``read_profile`` bit a bit (huecos: celdas vacías)."""
        stored = store.read_profile(self.project, name, version_uid=version_uid)
        target = store.export_profile_csv(self.project, name, self.out / f"{stored.records[0].uid}.csv", version_uid=version_uid,
                                          read_only=NO_READ_ONLY)
        parsed = profile_csv.parse(target.read_bytes())
        self.assertEqual(parsed.surfaces, [item.surface for item in stored.surfaces])
        self.assertEqual([item.name for item in parsed.sections], [section.name for section in stored.sections])
        for section, found in zip(stored.sections, parsed.sections, strict=True):
            s, x, y, z = found.arrays()
            points = section.profile.stations
            self.assertEqual((s.tobytes(), x.tobytes(), y.tobytes()), (points.s.tobytes(), points.x.tobytes(), points.y.tobytes()))
            self.assertTrue(np.array_equal(np.isnan(z), np.isnan(section.profile.z)), section.name)
            self.assertEqual(np.nan_to_num(z).tobytes(), np.nan_to_num(section.profile.z).tobytes(), section.name)
        return parsed

    # --- Los casos ---------------------------------------------------------------------------------------------------------

    def test_a_ce01_the_plane_from_the_project_to_the_csv(self) -> None:
        """CE-028-01; RF-028-01, RF-028-02, RF-028-04, RF-028-05: ``profile_surfaces`` ofrece las superficies escritas (vigentes, con el CRS
        y el datum de su fichero); el perfil del plano con la traza dibujada y con la línea a −81° de la capa se guarda en el proyecto y,
        leído de sus tablas, da las estaciones del oráculo bit a bit y cotas a ≤ 10⁻⁹ m de la analítica y de la bilineal a mano; la
        abscisa final a −81° es 180 m. Con la superficie de V01 (un bloque sin dato), el perfil va a V01 y sus huecos son los del oráculo.
        Cada CSV reabierto, bit a bit."""
        offered = self.offered()
        for name, version in ((PLANE_NAME, ""), (CONE_NAME, ""), (HOLED_NAME, self.v1.code)):
            with self.subTest(surface=name):
                item = offered[name]
                self.assertEqual((item.status, item.version, item.origin), ("current", version, surfaces_mod.ORIGIN_SURFACE))
                self.assertEqual((item.crs.epsg, item.vertical.epsg), (25830, 5782))
        values = plane_values()

        drawn = store.save_profile(self.project, "CE01 plano", self.inputs(PLANE_NAME), step_m=STEP_M, trace=np.asarray(ref.PLANE_TRACE),
                                   version=self.v1.uid)
        layered = store.save_profile(self.project, "CE01 a -81", self.inputs(PLANE_NAME), step_m=STEP_M,
                                     trace_layer=store.TraceLayer(AXES, SKEWED_LINE), version=self.v1.uid)
        for stored, trace in ((drawn, ref.PLANE_TRACE), (layered, ref.PLANE_SKEWED)):
            with self.subTest(profile=stored.name):
                self.assertEqual((stored.op_type, stored.version_uid), (store.PROFILE, ""))
                (section,) = store.read_profile(self.project, stored.name).sections
                expected = self.assertStations(section, trace)
                z = section.profile.z[0]
                self.assertLessEqual(float(np.max(np.abs(z - ref.PLANE.z(expected.x, expected.y)))), TOL_M)
                self.assertLessEqual(float(np.max(np.abs(z - hand.bilinear(ref.PLANE_GRID, values, expected.x, expected.y)))), TOL_M)
                self.assertEqual(section.profile.holes, ((),))
                self.assertCsvRoundTrip(stored.name)
        self.assertAlmostEqual(float(store.read_profile(self.project, "CE01 a -81").sections[0].profile.stations.s[-1]), 180.0, delta=TOL_M)

        versioned = store.save_profile(self.project, "CE01 versión", self.inputs(PLANE_NAME, HOLED_NAME), step_m=STEP_M,
                                       trace=np.asarray(ref.PLANE_TRACE), version=self.v1.uid)
        self.assertEqual((versioned.op_type, versioned.version_uid), (store.PROFILE_VERSION, self.v1.uid))
        (section,) = store.read_profile(self.project, "CE01 versión", version_uid=self.v1.uid).sections
        expected = self.assertStations(section, ref.PLANE_TRACE)
        oracle = hand.bilinear(ref.PLANE_GRID, holed_values(), expected.x, expected.y)
        found = section.profile.z[1]
        self.assertTrue(np.array_equal(np.isnan(found), np.isnan(oracle)))
        self.assertTrue(np.isnan(found).any(), "la traza cruza el bloque sin dato")
        finite = np.isfinite(oracle)
        self.assertLessEqual(float(np.max(np.abs(found[finite] - oracle[finite]))), TOL_M)
        self.assertLessEqual(float(np.max(np.abs(found[finite] - ref.PLANE.z(expected.x, expected.y)[finite] - 5.0))), TOL_M)
        self.assertEqual(len(section.profile.holes[1]), len(hand.holes(expected.s, oracle)))
        for (s0, s1), (h0, h1) in zip(section.profile.holes[1], hand.holes(expected.s, oracle), strict=True):
            self.assertAlmostEqual(s0, h0, delta=TOL_M)
            self.assertAlmostEqual(s1, h1, delta=TOL_M)
        parsed = self.assertCsvRoundTrip("CE01 versión", self.v1.uid)
        self.assertEqual(parsed.header[2], ["Versión", self.v1.code])

    def test_b_ce02_the_cone_from_the_project_to_the_csv(self) -> None:
        """CE-028-02; RF-028-01, RF-028-05: el cono de la 006 guardado en el proyecto, de oeste a este y a −81° por su vértice: a ≤ 0,01 m del
        teórico para r ≥ 20 m y a ≤ 10⁻⁹ m de la bilineal a mano; la abscisa de cada estación es la distancia en planta desde el inicio
        (a −81°, 110 m al final: el alzado no sale comprimido). Su CSV reabierto, bit a bit."""
        values = cone_values()
        for name, trace in (("CE02 cono", ref.CONE_TRACE), ("CE02 cono a -81", cone_skewed())):
            with self.subTest(profile=name):
                stored = store.save_profile(self.project, name, self.inputs(CONE_NAME), step_m=STEP_M, trace=np.asarray(trace),
                                            version=self.v1.uid)
                self.assertEqual((stored.op_type, stored.version_uid), (store.PROFILE, ""))
                (section,) = store.read_profile(self.project, name).sections
                expected = self.assertStations(section, trace)
                z = section.profile.z[0]
                radius = np.hypot(expected.x - hand.CONE_APEX[0], expected.y - hand.CONE_APEX[1])
                far = radius >= ref.MIN_RADIUS_M
                self.assertGreater(int(far.sum()), 100)
                self.assertLessEqual(float(np.max(np.abs(z[far] - hand.cone_z(expected.x[far], expected.y[far])))), ref.TOL_CONE_M)
                self.assertLessEqual(float(np.max(np.abs(z - hand.bilinear(ref.CONE_GRID, values, expected.x, expected.y)))), TOL_M)
                start = np.asarray(trace[0], dtype=np.float64)
                planar = np.hypot(expected.x - start[0], expected.y - start[1])
                self.assertLessEqual(float(np.max(np.abs(section.profile.stations.s - planar))), 1e-6)
                self.assertCsvRoundTrip(name)
        last = store.read_profile(self.project, "CE02 cono a -81").sections[0].profile.stations.s[-1]
        self.assertAlmostEqual(float(last), 2 * CONE_HALF_M, delta=TOL_M)

    def test_c_ce03_the_series_of_a_layer_saved_in_the_version_and_its_csv(self) -> None:
        """CE-028-03; RF-028-07, RF-028-05, RF-028-12: la serie cada 50 m del eje en L de la capa, con el plano del proyecto y la superficie
        de V01, se guarda en V01 y, leída, da los PK P-0+000 a P-0+250 y el longitudinal, cada transversal bit a bit el del oráculo, de
        50 m y perpendicular al eje (±0,01°), con las estaciones del oráculo y las cotas a ≤ 10⁻⁹ m de la bilineal a mano (y del plano
        analítico donde hay dato); su CSV reabierto reproduce lo guardado bit a bit, con los huecos como celdas vacías."""
        stored = store.save_series(self.project, "CE03 serie", self.inputs(PLANE_NAME, HOLED_NAME), step_m=STEP_M, start_m=0.0,
                                   spacing_m=ref.SERIES_STEP_M, left_m=ref.SERIES_SIDE_M, right_m=ref.SERIES_SIDE_M, longitudinal=True,
                                   axis_layer=store.TraceLayer(AXES, L_AXIS), version=self.v1.uid)
        self.assertEqual((stored.op_type, stored.version_uid, stored.kind), (store.PROFILE_VERSION, self.v1.uid, store.KIND_SERIES))
        saved = store.read_profile(self.project, "CE03 serie", version_uid=self.v1.uid)
        expected = hand.series(ref.SERIES_AXIS, 0.0, ref.SERIES_STEP_M, ref.SERIES_SIDE_M, ref.SERIES_SIDE_M)
        self.assertEqual([section.name for section in saved.sections], [*(item.name for item in expected), store.LONGITUDINAL_NAME])
        self.assertEqual([item.name for item in expected], ["P-0+000", "P-0+050", "P-0+100", "P-0+150", "P-0+200", "P-0+250"])
        self.assertEqual([section.pk_m for section in saved.sections], [0.0, 50.0, 100.0, 150.0, 200.0, 250.0, None])
        plane, holed = plane_values(), holed_values()
        traces = [item.trace for item in expected] + [np.asarray(ref.SERIES_AXIS, dtype=np.float64)]
        holes = 0
        for section, trace in zip(saved.sections, traces, strict=True):
            with self.subTest(profile=section.name):
                self.assertTrue(np.array_equal(section.trace, trace))
                if section.pk_m is not None:
                    transversal = hand.Transversal(section.name, section.pk_m, section.trace, np.zeros(2))
                    self.assertLessEqual(hand.perpendicular_error_deg(ref.SERIES_AXIS, transversal), ref.TOL_PERPENDICULAR_DEG)
                    self.assertAlmostEqual(float(np.hypot(*(section.trace[1] - section.trace[0]))), 2 * ref.SERIES_SIDE_M, delta=TOL_M)
                points = self.assertStations(section, trace)
                for row, values in enumerate((plane, holed)):
                    oracle = hand.bilinear(ref.PLANE_GRID, values, points.x, points.y)
                    found = section.profile.z[row]
                    self.assertTrue(np.array_equal(np.isnan(found), np.isnan(oracle)))
                    finite = np.isfinite(oracle)
                    if finite.any():
                        self.assertLessEqual(float(np.max(np.abs(found[finite] - oracle[finite]))), TOL_M)
                        analytic = ref.PLANE.z(points.x, points.y)[finite] + 5.0 * row
                        self.assertLessEqual(float(np.max(np.abs(found[finite] - analytic))), TOL_M)
                    holes += int((~finite).sum())
        self.assertGreater(holes, 0, "la serie cruza huecos")
        parsed = self.assertCsvRoundTrip("CE03 serie", self.v1.uid)
        self.assertEqual(parsed.header[0], ["Serie de perfiles", "CE03 serie"])


class RecorridoProjectTest(unittest.TestCase):
    """RF-028-01 (E1 a E3 en pantalla): el proyecto del recorrido del H1 (``tests.support.profile_h1_project``) se construye en una carpeta y,
    abierto de nuevo, ``profile_surfaces`` de V01 ofrece el terreno, la corta de la 018 y los MDT de los dos avances de la 022, vigentes; la
    traza a −81° de su capa de ejes corta las cuatro superficies donde son distintas. Tarda unos segundos: paso «hito»."""

    def test_the_project_offers_the_terrain_the_pit_and_the_two_advances(self) -> None:
        with project_tmp("gb-h1p-") as folder:
            built = h1_project.build(folder)
            self.assertEqual(built.root.parent, folder / "proyectos")
            with self.assertRaises(FileExistsError):
                h1_project.build(folder)
            project = open_mod.open_project(built.root, cp.SESSION, userdata.UserData(folder / "u"), clock=FakeClock(),
                                            pid_alive=FakePids({cp.SESSION.pid})).project
            try:
                with project.read() as conn:
                    v1 = versions_read.version(conn, built.versions[0])
                    layer = conn.execute(f'SELECT fid, nombre FROM "{built.axes}" ORDER BY fid').fetchall()
                self.assertEqual(layer, [(1, "Eje en L"), (2, "Traza a −81°")])
                offered = {item.name: item for item in surfaces_mod.profile_surfaces(project, v1.uid)}
                expected = {built.terrain: ("", surfaces_mod.ORIGIN_SURFACE), built.pit: (v1.code, surfaces_mod.ORIGIN_SURFACE),
                            **{name: (v1.code, surfaces_mod.ORIGIN_ADVANCE) for name in built.advances}}
                for name, (version, origin) in expected.items():
                    with self.subTest(surface=name):
                        self.assertEqual((offered[name].status, offered[name].version, offered[name].origin), ("current", version, origin))
                self.assertEqual(len(built.advances), 2)
                with project.read() as conn:
                    records = {name: registry.get(conn, offered[name].uid) for name in expected}
                grids = [read_geotiff(Path(project.root, *records[name].locator.split("/")), max_cells=sys.maxsize)
                         for name in (built.terrain, built.pit, *built.advances)]
                trace = h1_project.pp.absolute(h1_project.skewed_line())
                found = profiles.sample_profile(profiles.stations(trace, 1.0), [(str(index), gis_raster.Raster(item.grid, item.values, CRS, VERTICAL))
                                                                               for index, item in enumerate(grids)])
                terrain, pit, a1, a2 = found.z
                self.assertFalse(np.isnan(found.z).any())
                self.assertLess(float(np.min(pit)), float(np.min(terrain)) - 8.0, "la traza cruza la corta")
                self.assertTrue((a1 < terrain - 1.0).any() and (a2 < a1 - 1.0).any(), "y los dos avances")
                self.assertTrue((a2 <= a1 + 1e-9).all() and (a2 >= pit - 1e-9).all())
            finally:
                project.close()


if __name__ == "__main__":
    unittest.main()
