# SPDX-License-Identifier: GPL-3.0-or-later
"""El CSV de perfiles, sin proyecto (spec 028, T07; RF-028-12, RF-028-04; CE-028-03; plan 028 §5.1 y §5.3; D-29 de la 011).

- **El formato**, el del CSV de la cubicación de la 011 (RF-011-24): UTF-8 con su BOM, «;», filas acabadas en CRLF y números con coma
  decimal, sin separador de miles ni exponente, **el decimal más corto que vuelve al mismo float64** (``repr`` con coma); −0, «0».
- **Las filas**: una cabecera (el perfil o la serie, el proyecto, la versión, el CRS y la referencia vertical del proyecto y, por
  superficie, su dato, su versión, su revisión, su estado y su hash), una fila vacía, los títulos y **una fila por estación** con el
  perfil, la abscisa, X, Y y la cota de cada superficie (m); el hueco de RF-028-04, celda vacía.
- **Reabierto** (``tests/support/profile_csv.py``, que no importa el producto), da las estaciones y las cotas guardadas **bit a bit**.

Lo que necesita un proyecto (exportar lo guardado, el destino y que el proyecto no cambie) está en ``milestone_profile_csv.py``.
Datos inventados: planos inclinados en una rejilla de 2 m alrededor de la ventana sintética de ``core_fixtures``.
"""

from __future__ import annotations

import math
import sqlite3
import unittest

import numpy as np

from tests.support import profile_csv
from tests.support.package import import_geoblender

store = import_geoblender("gis.profile_store")
profiles = import_geoblender("gis.profiles")
gis_raster = import_geoblender("gis.raster")
gis_grid = import_geoblender("gis.grid")
georef = import_geoblender("core.georef")
gpkg_base = import_geoblender("core.gpkg.base")

CATALOG = georef.load_catalog()
CRS = CATALOG.horizontal(25830)
VERTICAL = CATALOG.vertical(5782)
GRID = gis_grid.Grid(699_900.0, 4_400_100.0, 2.0, 2.0, 100, 80)
TRACE = np.array([[699_910.3, 4_399_960.7], [699_990.1, 4_400_010.2], [700_060.9, 4_399_980.4]])
SURFACE_ROWS = [("Terreno", "gis_dtm_terreno", "", "", "current", "a" * 64),
                ("Diseño", "des_srf_diseno", "v-1", "r-2", "stale", "b" * 64)]


def _plane(level: float, *, hole: bool = False) -> object:
    rows, cols = np.indices(GRID.shape, dtype=np.float64)
    values = level + 0.013 * cols + 0.031 * rows + np.sqrt(2.0) * 1e-3 * rows * cols
    if hole:
        values[30:50, 40:60] = np.nan
    return gis_raster.Raster(GRID, values, CRS, VERTICAL)


SURFACES = (("Terreno", _plane(600.0, hole=True)), ("Diseño", _plane(590.0)))


def stored_series(conn: sqlite3.Connection) -> object:
    """Un perfil y los transversales de una serie guardados en el GeoPackage ``conn`` y leídos de nuevo (lo guardado), como
    ``StoredProfile`` de la versión ``v-1``."""
    axis = profiles.series(TRACE, 5.0, 40.0, 15.0, 12.0, longitudinal=False)
    sections = [store.Section(0, "Norte", None, TRACE, profiles.sample_profile(profiles.stations(TRACE, 3.0), SURFACES))]
    for index, item in enumerate(axis.profiles, start=1):
        sections.append(store.Section(index, item.name, item.pk_m, item.trace,
                                      profiles.sample_profile(profiles.stations(item.trace, 3.0), SURFACES)))
    locators = {table.part: store.dataset_locator("Norte", table.part, "V01") for table in store.TABLES}
    rows = {"trace": store.trace_rows(sections, CRS.epsg), "st": store.station_rows(sections), "srf": SURFACE_ROWS}
    with conn:
        for part, locator in locators.items():
            store.write_table(conn, part, locator, rows[part], srs_id=CRS.epsg, identifier=f"Perfil {locator}")
    found, surfaces = store.read_tables(conn, locators)
    return store.StoredProfile("Norte", store.KIND_SERIES, "v-1", "op-1", store.PROFILE_VERSION, {}, found, surfaces, ())


class CsvCase(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        gpkg_base.create_base(self.conn, CRS)
        self.stored = stored_series(self.conn)
        self.header = store.profile_csv_header(self.stored, project="Proyecto de prueba", crs="EPSG:25830 (ETRS89 / UTM zone 30N)",
                                               vertical="EPSG:5782 (Alicante height)", versions={"v-1": "V01"},
                                               revisions={"r-2": "V01.r2"})
        self.data = store.profile_csv_bytes(store.profile_csv_rows(self.stored, header=self.header))


class NumberTest(unittest.TestCase):
    def test_shortest_decimal_that_comes_back_with_a_comma(self) -> None:
        """RF-028-12 (convenio de RF-011-24): coma decimal, sin exponente ni separador de miles, el decimal más corto que vuelve al
        mismo float64; −0, «0»; NaN, vacío (un hueco)."""
        cases = {4_400_010.2: "4400010,2", 600.0: "600", 1e-7: "0,0000001", -12.5: "-12,5", -0.0: "0", 1e16: "10000000000000000",
                 0.1 + 0.2: "0,30000000000000004"}
        for value, text in cases.items():
            with self.subTest(value=value):
                self.assertEqual(store.csv_number(value), text)
        self.assertEqual(store.csv_number(math.nan), "")
        for value in (np.nextafter(4_400_010.2, np.inf), 699_990.1000000001, 1 / 3, 2.0 ** -40):
            with self.subTest(value=value):
                self.assertEqual(float(store.csv_number(float(value)).replace(",", ".")), float(value))


class CsvTest(CsvCase):
    def test_format_of_the_cubication(self) -> None:
        """RF-028-12: UTF-8 con BOM, «;» y CRLF; la primera celda no es «ID» (Excel lo tomaría por SYLK)."""
        self.assertTrue(self.data.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", self.data.replace(b"\r\n", b""))
        self.assertFalse(self.data[3:].startswith(b"ID"))
        self.assertEqual(store.CSV_SUFFIXES, (".csv",))

    def test_header_names_each_surface_its_version_and_the_crs(self) -> None:
        """RF-028-12, RF-028-02: la cabecera dice la serie, el proyecto, la versión del perfil, el CRS y la referencia vertical del
        proyecto y, por superficie en su orden, su nombre, su dato, su versión («Del proyecto» si no tiene), su revisión, su estado y
        su hash."""
        parsed = profile_csv.parse(self.data)
        self.assertEqual(parsed.header[:5], [["Serie de perfiles", "Norte"], ["Proyecto", "Proyecto de prueba"], ["Versión", "V01"],
                                             ["Sistema de referencia", "EPSG:25830 (ETRS89 / UTM zone 30N)"],
                                             ["Referencia vertical", "EPSG:5782 (Alicante height)"]])
        self.assertEqual(parsed.header[5:], [
            ["Superficie", "Terreno", "Dato", "gis_dtm_terreno", "Versión", "Del proyecto", "Revisión", "", "Estado", "vigente",
             "Hash de contenido", "a" * 64],
            ["Superficie", "Diseño", "Dato", "des_srf_diseno", "Versión", "V01", "Revisión", "V01.r2", "Estado", "obsoleta",
             "Hash de contenido", "b" * 64]])
        single = store.StoredProfile("Sur", store.KIND_PROFILE, "", "op-2", store.PROFILE, {}, (), (), ())
        self.assertEqual(store.profile_csv_header(single, project="P", crs="c", vertical="v")[:3],
                         [("Perfil", "Sur"), ("Proyecto", "P"), ("Versión", "Del proyecto")])

    def test_one_row_per_station_with_the_hole_as_an_empty_cell(self) -> None:
        """RF-028-12, RF-028-04: los títulos (perfil, abscisa, X, Y y la cota de cada superficie, en m) y una fila por estación de cada
        perfil, en su orden; la cota de un hueco es una celda vacía y solo la de un hueco."""
        parsed = profile_csv.parse(self.data)
        self.assertEqual(parsed.titles, ["Perfil", "Abscisa (m)", "X (m)", "Y (m)", "Cota de «Terreno» (m)", "Cota de «Diseño» (m)"])
        self.assertEqual(parsed.surfaces, ["Terreno", "Diseño"])
        self.assertEqual([item.name for item in parsed.sections], [item.name for item in self.stored.sections])
        rows = store.profile_csv_rows(self.stored)
        self.assertEqual(rows[0], tuple(parsed.titles), "sin cabecera, los títulos primero")
        self.assertEqual(len(rows) - 1, sum(len(item.profile.stations) for item in self.stored.sections))
        self.assertTrue(self.stored.sections[0].profile.holes[0], "el perfil cruza el hueco de «Terreno»")
        empty = sum(cell == "" for row in rows[1:] for cell in row)
        self.assertEqual(empty, int(sum(np.isnan(item.profile.z).sum() for item in self.stored.sections)))

    def test_reopened_gives_the_saved_values_bit_for_bit(self) -> None:
        """RF-028-12 (CE-028-03): el CSV reabierto da, de cada perfil, la abscisa, X, Y y las cotas guardadas **bit a bit**, con NaN
        en los mismos huecos."""
        parsed = profile_csv.parse(self.data)
        for section, found in zip(self.stored.sections, parsed.sections, strict=True):
            with self.subTest(profile=section.name):
                s, x, y, z = found.arrays()
                stations = section.profile.stations
                self.assertEqual(s.tobytes(), stations.s.tobytes())
                self.assertEqual(x.tobytes(), stations.x.tobytes())
                self.assertEqual(y.tobytes(), stations.y.tobytes())
                self.assertTrue(np.array_equal(np.isnan(z), np.isnan(section.profile.z)))
                self.assertEqual(np.nan_to_num(z).tobytes(), np.nan_to_num(section.profile.z).tobytes())


if __name__ == "__main__":
    unittest.main()
