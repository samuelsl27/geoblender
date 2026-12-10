# SPDX-License-Identifier: GPL-3.0-or-later
"""El almacén de los perfiles, sin proyecto (spec 028, T06; RF-028-02, RF-028-05, RF-028-06; plan 028 §5.2 y §5.8, 1; DIFF-028c).

- **Las declaraciones**: dos tipos de operación (``gis.profile`` del proyecto y ``gis.profile_version`` de la versión, porque el
  ámbito de un ``OperationDef`` es uno y una de proyecto no usa datos de una versión: D-14 de la 009), repetibles con la función de
  recálculo del módulo, con sus órdenes y sus ajustes, y que se registran y se quitan sin rastro; sus nombres visibles, traducidos.
- **Los datos** (familia ``prf``): ``gis_prf_<nombre>_trace``, ``_st`` y ``_srf``, con el sufijo ``_<vNN>`` en una versión; la
  ``DatasetSpec`` de cada uno (tipo, lector ``core.gpkg_layer@1``, papel y, la traza, el CRS).
- **Los ajustes y las entradas**: la traza dibujada va en los ajustes con sus float64 exactos (también tras el JSON canónico); las
  superficies son entradas ``Use`` con el papel ``surface_<n>`` en su orden (congeladas si se pide) y la capa de la traza, ``trace``.
- **Las tablas**: escritas en un GeoPackage en memoria y leídas de nuevo dan las mismas estaciones y cotas **bit a bit**, con los
  huecos como ``NULL`` y los mismos intervalos; escribir otra vez sustituye las filas.

Datos inventados: planos inclinados en una rejilla de 2 m alrededor de la ventana sintética de ``core_fixtures``.
"""

from __future__ import annotations

import json
import sqlite3
import unittest

import numpy as np

from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered, snapshot

store = import_geoblender("gis.profile_store")
profiles = import_geoblender("gis.profiles")
gis_raster = import_geoblender("gis.raster")
gis_grid = import_geoblender("gis.grid")
gis_messages = import_geoblender("gis.messages")
contract = import_geoblender("core.provenance.contract")
operations = import_geoblender("core.provenance.operations")
georef = import_geoblender("core.georef")
gpkg_base = import_geoblender("core.gpkg.base")
hashing = import_geoblender("core.hashing")
i18n = import_geoblender("core.i18n")

CATALOG = georef.load_catalog()
CRS = CATALOG.horizontal(25830)
VERTICAL = CATALOG.vertical(5782)
GRID = gis_grid.Grid(699_900.0, 4_400_100.0, 2.0, 2.0, 100, 80)


def _plane(level: float, *, hole: bool = False) -> object:
    rows, cols = np.indices(GRID.shape, dtype=np.float64)
    values = level + 0.013 * cols + 0.031 * rows + np.sqrt(2.0) * 1e-3 * rows * cols
    if hole:
        values[30:50, 40:60] = np.nan
    return gis_raster.Raster(GRID, values, CRS, VERTICAL)


SURFACES = (("Terreno", _plane(600.0, hole=True)), ("Diseño", _plane(590.0)))
TRACE = np.array([[699_910.3, 4_399_960.7], [699_990.1, 4_400_010.2], [700_060.9, 4_399_980.4]])


class DeclarationsTest(unittest.TestCase):
    def test_two_operation_types(self) -> None:
        """RF-028-05, RF-028-06 (DIFF-028c): ``gis.profile`` es del proyecto y ``gis.profile_version`` de la versión; los dos en la
        versión ``1.0``, repetibles con ``recompute_profile`` (nada se recalcula solo: lo pide «Recalcular lo obsoleto»), sin función
        de reproducir, lanzados por las órdenes de dibujar un perfil y de crear una serie, y con sus ajustes."""
        self.assertEqual(store.OP_TYPES, ("gis.profile", "gis.profile_version"))
        found = {definition.op_type: definition for definition in store.OPERATIONS}
        self.assertEqual(list(found), list(store.OP_TYPES))
        self.assertEqual({op: definition.scope for op, definition in found.items()},
                         {"gis.profile": "project", "gis.profile_version": "version"})
        for definition in store.OPERATIONS:
            with self.subTest(op_type=definition.op_type):
                self.assertEqual((definition.module, definition.version), ("gis", "1.0"))
                self.assertTrue(definition.repeatable)
                self.assertIs(definition.recompute, store.recompute_profile)
                self.assertIsNone(definition.reproduce)
                self.assertIsNone(definition.group)
                self.assertEqual(definition.commands, ("geoblender.gis_draw_profile", "geoblender.gis_create_profile_series"))
                self.assertEqual([setting.key for setting in definition.settings],
                                 ["step_m", "start_m", "spacing_m", "left_m", "right_m", "longitudinal"])
                self.assertEqual(i18n.translate("es", definition.label_msgid)[:6], "Perfil")
                for setting in definition.settings:
                    self.assertNotEqual(i18n.translate("es", setting.label_msgid), setting.label_msgid)

    def test_registered_and_removed_without_trace(self) -> None:
        """RF-028-06: los dos tipos se registran en ``core.provenance`` y se quitan sin dejar nada (los registra ``bl``)."""
        before = snapshot()
        with registered(*store.OPERATIONS):
            for op_type in store.OP_TYPES:
                self.assertIn(op_type, contract.OPERATIONS)
        self.assertEqual(snapshot(), before)

    def test_names_locators_and_specs(self) -> None:
        """RF-028-05 (plan §5.2): ``gis_prf_<nombre>_trace``, ``_st`` y ``_srf``, con ``_<vNN>`` en una versión; la traza es una capa
        con el CRS del proyecto y las otras dos, tablas sin geometría; ninguna editable en QGIS ni inmutable."""
        self.assertEqual(store.PREFIX, "gis_prf_")
        self.assertEqual([table.part for table in store.TABLES], ["trace", "st", "srf"])
        self.assertEqual(store.dataset_name("Sección Norte", "st"), "gis_prf_seccion_norte_st")
        self.assertEqual(store.dataset_locator("Sección Norte", "trace"), "gis_prf_seccion_norte_trace")
        self.assertEqual(store.dataset_locator("Sección Norte", "srf", "V01"), "gis_prf_seccion_norte_srf_v01")
        expected = {"trace": ("vector", "profile_trace", 25830), "st": ("table", "profile_stations", None),
                    "srf": ("table", "profile_surfaces", None)}
        for part, (kind, role, crs) in expected.items():
            with self.subTest(part=part):
                spec = store.dataset_spec("Sección Norte", part, "V02", crs_epsg=25830)
                self.assertEqual((spec.name, spec.module, spec.kind, str(spec.store), spec.locator),
                                 (f"gis_prf_seccion_norte_{part}", "gis", kind, "gpkg", f"gis_prf_seccion_norte_{part}_v02"))
                self.assertEqual((spec.reader, spec.role, spec.crs_epsg), ("core.gpkg_layer@1", role, crs))
                self.assertFalse(spec.qgis_editable or spec.immutable)
        self.assertEqual(store.TABLES_BY_PART["st"].names,
                         ("profile", "station", "s_m", "x", "y", "vertex", "surface", "z_m"))
        self.assertEqual(store.TABLES_BY_PART["srf"].names, ("surface", "ref", "version_uid", "revision", "status", "sha256"))
        with self.assertRaises(ValueError):
            store.dataset_name("Norte", "otra")
        with self.assertRaises(gis_messages.GisError) as caught:
            store.dataset_name("¿?", "st")
        self.assertEqual(caught.exception.code, "gis.dataset_name_invalid")


class SettingsTest(unittest.TestCase):
    def test_drawn_trace_exact_in_the_settings(self) -> None:
        """RF-028-05: la traza dibujada va en los ajustes con sus float64 exactos, también tras su JSON canónico (como los guarda la
        operación); el nombre, las superficies en su orden y el paso."""
        settings = store.profile_settings("Norte", ["Terreno", "Diseño"], step_m=2.5, trace=TRACE)
        back = json.loads(hashing.canonical_json(settings))
        self.assertEqual(back, settings)
        self.assertEqual(np.asarray(back["trace"], dtype=np.float64).tobytes(), TRACE.tobytes())
        self.assertEqual((back["kind"], back["name"], back["surfaces"], back["step_m"]),
                         ("profile", "Norte", ["Terreno", "Diseño"], 2.5))
        self.assertNotIn("trace_feature", back)
        layer = store.profile_settings("Norte", ["Terreno"], step_m=1, trace_feature=7)
        self.assertEqual((layer["trace_feature"], "trace" in layer), (7, False))

    def test_series_settings(self) -> None:
        """RF-028-07 (plan §5.2): una serie lleva además la abscisa inicial, el paso entre transversales, los semianchos y el
        longitudinal."""
        settings = store.series_settings("Eje", ["Terreno"], step_m=1.0, start_m=10, spacing_m=25.0, left_m=30.0,
                                         right_m=20.0, longitudinal=True, axis_feature=3)
        self.assertEqual({key: settings[key] for key in ("kind", "start_m", "spacing_m", "left_m", "right_m", "longitudinal",
                                                         "trace_feature")},
                         {"kind": "series", "start_m": 10.0, "spacing_m": 25.0, "left_m": 30.0, "right_m": 20.0,
                          "longitudinal": True, "trace_feature": 3})

    def test_rejections(self) -> None:
        """Errores del programa, antes de registrar nada: superficies repetidas o ninguna, las dos trazas o ninguna, un paso que no
        es positivo, una traza de un solo vértice."""
        cases = {
            "repetidas": lambda: store.profile_settings("A", ["T", "T"], step_m=1, trace=TRACE),
            "ninguna": lambda: store.profile_settings("A", [], step_m=1, trace=TRACE),
            "dos trazas": lambda: store.profile_settings("A", ["T"], step_m=1, trace=TRACE, trace_feature=1),
            "sin traza": lambda: store.profile_settings("A", ["T"], step_m=1),
            "paso": lambda: store.profile_settings("A", ["T"], step_m=0, trace=TRACE),
            "un vértice": lambda: store.profile_settings("A", ["T"], step_m=1, trace=TRACE[:1]),
            "espaciado": lambda: store.series_settings("A", ["T"], step_m=1, start_m=0, spacing_m=-1, left_m=1, right_m=1,
                                                       axis=TRACE),
        }
        for name, call in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                call()

    def test_inputs_in_order_with_their_roles(self) -> None:
        """RF-028-02, RF-028-06: cada superficie es una entrada con el papel ``surface_<n>`` en su orden (la congelada, con su
        revisión) y la capa de la traza, con el papel ``trace``: así su hash queda sellado y la obsolescencia es la común."""
        uses = store.profile_inputs(
            [store.SurfaceInput("Terreno", "gis_dtm_terreno"), store.SurfaceInput("Final", "des_fin_a", frozen="r-1")],
            store.TraceLayer("gis_fea_ejes", 4))
        self.assertEqual(uses, (operations.Use("gis_dtm_terreno", "surface_1"),
                                operations.Use("des_fin_a", "surface_2", frozen="r-1"),
                                operations.Use("gis_fea_ejes", "trace")))
        self.assertEqual(store.surface_role(12), "surface_12")
        with self.assertRaises(ValueError):
            store.surface_role(0)


class TablesTest(unittest.TestCase):
    """Las tres tablas en un GeoPackage en memoria con la estructura del proyecto."""

    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        gpkg_base.create_base(self.conn, CRS)

    def sections(self, surfaces: object = SURFACES) -> list[object]:
        axis = profiles.series(TRACE, 5.0, 40.0, 15.0, 12.0, longitudinal=False)
        found = [store.Section(0, "Norte", None, TRACE, profiles.sample_profile(profiles.stations(TRACE, 3.0), surfaces))]
        for index, item in enumerate(axis.profiles, start=1):
            found.append(store.Section(index, item.name, item.pk_m, item.trace,
                                       profiles.sample_profile(profiles.stations(item.trace, 3.0), surfaces)))
        return found

    def write(self, sections: list[object], surface_rows: list[tuple[str, ...]]) -> dict[str, str]:
        locators = {table.part: store.dataset_locator("Norte", table.part, "V01") for table in store.TABLES}
        rows = {"trace": store.trace_rows(sections, CRS.epsg), "st": store.station_rows(sections), "srf": surface_rows}
        with self.conn:
            for part, locator in locators.items():
                store.write_table(self.conn, part, locator, rows[part], srs_id=CRS.epsg, identifier=f"Perfil {locator}")
        return locators

    def assertSameSections(self, found: tuple[object, ...], expected: list[object]) -> None:
        self.assertEqual(len(found), len(expected))
        for got, want in zip(found, expected, strict=True):
            with self.subTest(profile=want.name):
                self.assertEqual((got.index, got.name, got.pk_m), (want.index, want.name, want.pk_m))
                self.assertEqual(got.trace.tobytes(), np.asarray(want.trace, dtype=np.float64).tobytes())
                for field in ("s", "x", "y", "vertex"):
                    self.assertEqual(getattr(got.profile.stations, field).tobytes(),
                                     getattr(want.profile.stations, field).tobytes(), field)
                self.assertEqual(got.profile.names, want.profile.names)
                self.assertEqual(got.profile.z.tobytes(), want.profile.z.tobytes())
                self.assertEqual(got.profile.holes, want.profile.holes)

    def test_round_trip_bit_for_bit(self) -> None:
        """RF-028-05, RF-028-04: las estaciones (abscisa, X, Y y si son vértice) y las cotas de cada superficie, guardadas en formato
        largo y leídas, son las mismas **bit a bit**; un hueco se guarda ``NULL`` y vuelve NaN con los mismos intervalos; cada traza,
        con su nombre (el PK de un transversal) y su PK; las superficies, en su orden."""
        sections = self.sections()
        self.assertTrue(sections[0].profile.holes[0], "el perfil cruza el hueco de «Terreno»")
        surface_rows = [("Terreno", "gis_dtm_terreno", "", "", "current", "a" * 64),
                        ("Diseño", "des_srf_diseno", "v-1", "r-2", "stale", "b" * 64)]
        locators = self.write(sections, surface_rows)
        found, surfaces = store.read_tables(self.conn, locators)
        self.assertSameSections(found, sections)
        self.assertEqual([tuple(vars_of(item)) for item in surfaces], surface_rows)
        nulls = self.conn.execute(f'SELECT count(*) FROM "{locators["st"]}" WHERE z_m IS NULL').fetchone()[0]
        self.assertEqual(nulls, int(sum(np.isnan(section.profile.z).sum() for section in sections)))
        kinds = dict(self.conn.execute("SELECT table_name, data_type FROM gpkg_contents"))
        self.assertEqual([kinds[locators[part]] for part in ("trace", "st", "srf")], ["features", "attributes", "attributes"])
        box = self.conn.execute("SELECT min_x, min_y, max_x, max_y FROM gpkg_contents WHERE table_name = ?",
                                (locators["trace"],)).fetchone()
        every = np.vstack([np.asarray(section.trace) for section in sections])
        self.assertEqual(box, (every[:, 0].min(), every[:, 1].min(), every[:, 0].max(), every[:, 1].max()))

    def test_written_again_replaces_the_rows(self) -> None:
        """RF-028-06: escribir otra vez (un recálculo) cambia las filas de las mismas tablas sin dejar las anteriores."""
        rows = [("Terreno", "gis_dtm_terreno", "", "", "current", "a" * 64), ("Diseño", "des_srf_diseno", "", "", "current", "c" * 64)]
        self.write(self.sections(), rows)
        moved = (("Terreno", _plane(601.0, hole=True)), ("Diseño", _plane(590.0)))
        again = self.sections(moved)
        locators = self.write(again, rows)
        found, _surfaces = store.read_tables(self.conn, locators)
        self.assertSameSections(found, again)


def vars_of(item: object) -> tuple[str, ...]:
    return (item.surface, item.ref, item.version_uid, item.revision, item.status, item.sha256)


if __name__ == "__main__":
    unittest.main()
