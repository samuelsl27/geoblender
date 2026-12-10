# SPDX-License-Identifier: GPL-3.0-or-later
"""Rendimiento de «Capas a GeoPackage…» con una capa de una versión (spec 028, T22; RNF-028-06 y RNF-028-07; plan 028 §7.3).

Se ejecuta con ``tools/check.py --rendimiento``: el Python de Blender (su numpy 2.3.4) en el PC de referencia de la spec 001 §5. La cifra es la
mediana de 5 repeticiones, en una línea ``RNF-028-06: …`` con el equipo y el intérprete.

- RNF-028-06: exportar a GeoPackage **50.000 polilíneas con Z de 30 vértices (1,5 M)** de una tabla de una versión del proyecto, por el camino
  entero de la orden salvo lanzar el proceso: lo que hace ``bl`` (``gis.store.export_layer`` con lo que ofrece el registro de capas exportables,
  la tabla tal como está guardada, y ``gis.jobs.write_export_layers``, el ``in/layers.npz``) y lo que hace el trabajo ``gis_export``
  (``read_export_layers``, descodificar cada fila y ``gis.vector.write_layers`` con su índice R*Tree): ≤ 15 s (como RNF-006-07). En la unidad
  de red (≤ 30 s) se mide a mano en la T28, nunca en una carpeta de expedientes.
- RNF-028-07: el pico de memoria adicional (``tracemalloc``) de esa exportación, ≤ 1,5 GB.

Datos inventados (las polilíneas de RNF-006-07 en otro sitio), generados aquí en ``%TEMP%`` y no versionados.
"""

from __future__ import annotations

import contextlib
import sqlite3
import statistics
import tempfile
import unittest
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from tests.support import gis_perf as perf
from tests.support.package import import_geoblender
from tests.support.trees import remove_tree

georef = import_geoblender("core.georef")
gpkg = import_geoblender("core.gpkg")
gpkg_base = import_geoblender("core.gpkg.base")
wkb = import_geoblender("core.gpkg.wkb")
schema = import_geoblender("core.provenance.schema")
export_registry = import_geoblender("gis.export_registry")
jobs = import_geoblender("gis.jobs")
store = import_geoblender("gis.store")
vector = import_geoblender("gis.vector")

BUDGET_S = 15.0  # RNF-028-06
MEMORY_BUDGET = 1.5 * 1024**3  # RNF-028-07
LINES = 50_000
VERTICES = 30  # 50.000 × 30 = 1,5 M de vértices
SRS = 25830
CATALOG = georef.load_catalog()
CRS, VERTICAL = CATALOG.horizontal(SRS), CATALOG.vertical(5782)
FAMILY = "prf_pit"
TABLE = "prf_pit_v01"
VERSION_UID = "uid-v1"
COLUMNS = (gpkg_base.ColumnDef("kind", "TEXT", True), gpkg_base.ColumnDef("bench", "INTEGER", False),
           gpkg_base.ColumnDef("z_m", "DOUBLE", False))


class _Project:
    """Lo que leen la orden y el registro de un proyecto: ``read()``, una conexión de lectura a su GeoPackage."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @contextlib.contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        try:
            yield conn
        finally:
            conn.close()


def _lines() -> list[np.ndarray]:
    """50.000 polilíneas abiertas de 30 vértices con Z (cotas de banco), en 2 × 2 km de un sitio inventado."""
    rng = np.random.default_rng(perf.SEED + 28)
    start = rng.uniform(0.0, 2000.0, (LINES, 1, 2)) + [perf.WEST + 3000.0, perf.SOUTH + 3000.0]
    xy = np.concatenate((start, start + np.cumsum(rng.normal(0.0, 2.0, (LINES, VERTICES - 1, 2)), axis=1)), axis=1)
    levels = np.round(rng.uniform(800.0, 950.0, LINES), 2)
    return [np.column_stack((xy[index], np.full(VERTICES, levels[index]))) for index in range(LINES)]


def _project(folder: Path, lines: list[np.ndarray]) -> _Project:
    """Un GeoPackage de proyecto con ``gb_dataset`` (esquema 3) y la tabla de la versión con las polilíneas."""
    path = folder / "project.gpkg"
    conn = sqlite3.connect(path)
    try:
        with conn:
            gpkg_base.create_base(conn, CRS)
            conn.execute(schema.TABLES["gb_dataset"])
            for column, definition in schema.SCHEMA_3_COLUMNS["gb_dataset"].items():
                conn.execute(f"ALTER TABLE gb_dataset ADD COLUMN {column} {definition}")
            gpkg_base.create_feature_table(conn, TABLE, "LINESTRING", SRS, True, COLUMNS, "Polilíneas de rendimiento")
            conn.executemany(f'INSERT INTO "{TABLE}" (geom, kind, bench, z_m) VALUES (?, ?, ?, ?)',
                             ((wkb.encode_geometry("LINESTRING", line, SRS, True), "foot" if index % 2 else "crest", index % 20,
                               float(line[0, 2])) for index, line in enumerate(lines)))
            conn.execute(
                "INSERT INTO gb_dataset (uid, name, module, kind, store, locator, reader, normalizer, content_sha256, crs_epsg, operation_uid, status,"
                " created_at, modified_at, version_uid) VALUES ('uid-prf', ?, 'prf', 'vector', 'gpkg', ?, 'core.gpkg_layer@1', 'core.canonical@1', 'x',"
                " ?, 'op', 'current', '2026-12-10T00:00:00.000Z', '2026-12-10T00:00:00.000Z', ?)",
                (FAMILY, TABLE, SRS, VERSION_UID))
    finally:
        conn.close()
    return _Project(path)


def _export(project: _Project, folder: Path) -> int:
    """El camino de la orden: la capa ofrecida (``bl``), su ``layers.npz`` y lo que hace el trabajo; devuelve las filas escritas."""
    (offered,) = export_registry.exportables(project, VERSION_UID)
    listed = folder / "layers.npz"
    jobs.write_export_layers(listed, [store.export_layer(project, offered)])
    layers = [item.decoded(SRS) for item in jobs.read_export_layers(listed)]
    target = folder / "export.gpkg"
    vector.write_layers(target, layers, CRS, VERTICAL)
    return sum(len(layer.geometries) for layer in layers)


class ExportVersionLayerTest(unittest.TestCase):
    """RNF-028-06, RNF-028-07: 50.000 polilíneas de una versión a GeoPackage."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-028-t22-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        cls.lines = _lines()
        cls.project = _project(cls.folder, cls.lines)

        def lister(project: object, version_uid: str) -> tuple[object, ...]:
            return export_registry.version_layers(project, version_uid, f"{FAMILY}_")

        def reader(project: object, record: object) -> object:
            return export_registry.table_layer(project, record, "Polilíneas de rendimiento")

        export_registry.register(FAMILY, "Pit polylines", lister, reader)
        cls.addClassCleanup(export_registry.unregister, FAMILY, lister)

    def test_export_50000_lines_of_a_version(self) -> None:
        """RNF-028-06: ≤ 15 s (mediana de 5) por el camino de la orden; las geometrías se leen iguales bit a bit. RNF-028-07: pico ≤ 1,5 GB."""
        times, written = perf.measure(lambda: _export(self.project, self.folder))
        peak = perf.peak_bytes(lambda: _export(self.project, self.folder))
        vertices = sum(len(line) for line in self.lines)
        perf.report(f"RNF-028-06: exportar a GeoPackage {perf.count(LINES)} polilíneas de una versión con {perf.count(vertices)} vértices "
                    f"(export_layer del registro, layers.npz, descodificar y write_layers con su R*Tree; {perf.MACHINE}): {perf.median_line(times)}, "
                    f"presupuesto {perf.number(BUDGET_S, 0)} s")
        perf.report(f"RNF-028-07: pico de memoria adicional de esa exportación: {perf.number(peak / 1024**2, 0)} MB, presupuesto 1.536 MB")
        self.assertEqual((written, vertices), (LINES, LINES * VERTICES))
        target = self.folder / "export.gpkg"
        with sqlite3.connect(f"file:{target.as_posix()}?mode=ro", uri=True) as conn:
            (count,) = conn.execute(f'SELECT COUNT(*) FROM "{TABLE}"').fetchone()
            (z,) = conn.execute("SELECT z FROM gpkg_geometry_columns WHERE table_name = ?", (TABLE,)).fetchone()
            first, last = (gpkg.decode_geometry(blob).coords for (blob,) in conn.execute(
                f'SELECT geom FROM "{TABLE}" WHERE fid IN (SELECT min(fid) FROM "{TABLE}" UNION SELECT max(fid) FROM "{TABLE}") ORDER BY fid'))
        conn.close()
        self.assertEqual((count, z), (LINES, 1))
        self.assertEqual(np.asarray(first, dtype=np.float64).tobytes(), self.lines[0].tobytes())
        self.assertEqual(np.asarray(last, dtype=np.float64).tobytes(), self.lines[-1].tobytes())
        self.assertLessEqual(statistics.median(times), BUDGET_S)
        self.assertLessEqual(peak, MEMORY_BUDGET)


if __name__ == "__main__":
    unittest.main()
