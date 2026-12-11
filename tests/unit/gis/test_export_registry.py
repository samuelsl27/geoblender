# SPDX-License-Identifier: GPL-3.0-or-later
"""El registro de capas exportables (spec 028, T21; HU-028-3; RF-028-22; plan 028 §5.1, §5.3 y §5.8, 3; S-3).

``gis.export_registry`` es el registro al que ``design`` y ``reserves`` apuntan sus capas de líneas para «Capas a GeoPackage…» (la orden las
ofrecerá en la T22) sin que ``gis`` los importe: ``register(family_code, label_msgid, lister, reader)`` y su retirada simétrica, ``lister(project,
version_uid)`` da los registros exportables de la versión activa y ``reader(project, record)`` la capa como ``gis.vector.StoredLayer`` (con Z, el
SRS de sus filas y sus campos, sin descodificar). Lo prueban:

- RF-028-22: registrar, listar, leer y retirar una familia de prueba; registrar dos veces lo mismo no repite nada y otra función con el mismo código
  se rechaza; retirar con otra función no quita la de otro;
- RF-028-22: las ayudas de los módulos, en un GeoPackage sintético con ``gb_dataset``: :func:`version_layers` da los datos vivos de una versión con
  ese comienzo y alguna fila (también la familia sin nombre, ``tst_lin``; un filtro por un campo), y :func:`table_layer` lee su tabla tal como está
  guardada, igual bit a bit al descodificarla;
- RF-028-22, plan §5.8, 3: las familias que declaran ``design`` (corta, línea de cielo, pistas, curvas, roturas y los perímetros de los destinos del
  estéril, la capa de entidades filtrada) y ``reserves`` (fases, contornos de avance y rampas por guía de los avances), con su texto traducido.

Que ``bl`` las registra al habilitar y las quita al deshabilitar lo prueba ``tests/blender/test_gis_export_registry.py``. Datos inventados.
"""

import contextlib
import sqlite3
import unittest
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from tests.support.package import import_geoblender
from tests.support.trees import temp_folder

export_registry = import_geoblender("gis.export_registry")
vector = import_geoblender("gis.vector")
messages = import_geoblender("gis.messages")
gpkg_base = import_geoblender("core.gpkg.base")
wkb = import_geoblender("core.gpkg.wkb")
georef = import_geoblender("core.georef")
schema = import_geoblender("core.provenance.schema")
i18n = import_geoblender("core.i18n")
design_export = import_geoblender("design.export_layers")
reserves_export = import_geoblender("reserves.export_layers")
constraint_styles = import_geoblender("core.constraints.styles")

CATALOG = georef.load_catalog()
CRS = CATALOG.horizontal(25830)
SRS = 25830
Column = gpkg_base.ColumnDef
CODE = "tst_probe"
LABEL = "Probe lines"


def _record(name: str, locator: str = "") -> SimpleNamespace:
    return SimpleNamespace(name=name, locator=locator or name)


class RegistryTest(unittest.TestCase):
    """RF-028-22: el registro de familias (S-3)."""

    def setUp(self) -> None:
        self.before = export_registry.families()
        self.addCleanup(self.restore)
        self.calls: list[tuple[object, ...]] = []
        self.records = (_record("tst_probe_a"), _record("tst_probe_b"))

    def restore(self) -> None:
        for family in export_registry.families():
            if family not in self.before:
                export_registry.unregister(family.code)

    def lister(self, project: object, version_uid: str) -> tuple[SimpleNamespace, ...]:
        self.calls.append(("list", project, version_uid))
        return self.records

    def reader(self, project: object, record: SimpleNamespace) -> str:
        self.calls.append(("read", project, record.name))
        return f"capa {record.name}"

    def test_a_register_list_read_and_unregister(self) -> None:
        """RF-028-22: una familia registrada sale con su código, su texto y sus funciones; ``exportables`` da cada registro de su ``lister`` con
        la versión pedida y ``read``, lo que da su ``reader``; retirada, no queda nada de ella."""
        project = object()
        family = export_registry.register(CODE, LABEL, self.lister, self.reader)
        self.assertEqual((family.code, family.label_msgid, family.lister, family.reader), (CODE, LABEL, self.lister, self.reader))
        self.assertIn(family, export_registry.families())
        self.assertIs(export_registry.family(CODE), family)
        found = export_registry.exportables(project, "uid-v1")
        mine = [item for item in found if item.family == CODE]
        self.assertEqual([item.record for item in mine], list(self.records))
        self.assertEqual([item.name for item in mine], ["tst_probe_a", "tst_probe_b"])
        self.assertIn(("list", project, "uid-v1"), self.calls)
        self.assertEqual(export_registry.read(project, mine[1]), "capa tst_probe_b")
        self.assertEqual(self.calls[-1], ("read", project, "tst_probe_b"))

        self.assertTrue(export_registry.unregister(CODE, self.lister))
        self.assertIsNone(export_registry.family(CODE))
        self.assertNotIn(CODE, [item.code for item in export_registry.families()])
        self.assertEqual([item for item in export_registry.exportables(project, "uid-v1") if item.family == CODE], [])
        with self.assertRaises(ValueError):
            export_registry.read(project, mine[0])
        self.assertFalse(export_registry.unregister(CODE), "retirar lo que no está no hace nada")

    def test_b_register_twice_and_unregister_someone_elses(self) -> None:
        """RF-028-22: registrar otra vez lo mismo no repite la familia; otra función con el mismo código se rechaza (dos módulos no comparten
        familia); retirar con otra función deja la que está (lo que otro cambió es suyo)."""
        family = export_registry.register(CODE, LABEL, self.lister, self.reader)
        self.assertIs(export_registry.register(CODE, LABEL, self.lister, self.reader), family)
        self.assertEqual([item.code for item in export_registry.families()].count(CODE), 1)
        with self.assertRaises(ValueError):
            export_registry.register(CODE, LABEL, lambda project, version_uid: (), self.reader)
        with self.assertRaises(ValueError):
            export_registry.register(CODE, "Other lines", self.lister, self.reader)
        self.assertFalse(export_registry.unregister(CODE, lambda project, version_uid: ()))
        self.assertIs(export_registry.family(CODE), family)

    def test_c_bad_arguments(self) -> None:
        """RF-028-22: un código que no es un identificador en minúsculas, un texto vacío o una función que no lo es se rechazan sin registrar nada."""
        for code in ("", "Tst_probe", "tst probe", "1tst", None):
            with self.subTest(code=code), self.assertRaises((ValueError, TypeError)):
                export_registry.register(code, LABEL, self.lister, self.reader)
        with self.assertRaises(ValueError):
            export_registry.register(CODE, "", self.lister, self.reader)
        with self.assertRaises(TypeError):
            export_registry.register(CODE, LABEL, "no", self.reader)
        with self.assertRaises(TypeError):
            export_registry.register(CODE, LABEL, self.lister, None)
        self.assertEqual(export_registry.families(), self.before)

    def test_d_order(self) -> None:
        """RF-028-22: las familias, en el orden en que se registraron, y los registros de cada una, en el de su ``lister``."""
        export_registry.register("tst_second", "Second lines", lambda project, version_uid: (_record("tst_second_z"),), self.reader)
        export_registry.register(CODE, LABEL, self.lister, self.reader)
        names = [item.name for item in export_registry.exportables(None, "v") if item.family in ("tst_second", CODE)]
        self.assertEqual(names, ["tst_second_z", "tst_probe_a", "tst_probe_b"])


class _Project:
    """Lo que las ayudas leen de un proyecto: ``read()``, una conexión de lectura a su GeoPackage."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @contextlib.contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        try:
            yield conn
        finally:
            conn.close()


LINES = (
    np.array([[1000.125, 4000.5, 310.25], [1010.0, 4005.75, 311.5], [1020.375, 4003.0, 312.0]]),
    np.array([[1100.0, 4100.0, 300.0], [1110.5, 4111.25, 300.0]]),
    np.array([[1200.0, 4200.0, 290.0], [1205.0, 4210.0, 291.0]]),
)
COLUMNS = (Column("name", "TEXT", True), Column("kind", "TEXT", True), Column("z_m", "DOUBLE", False))


class _ProjectCase(unittest.TestCase):
    """Un GeoPackage sintético con ``gb_dataset`` (con la versión del esquema 3) y unas capas de líneas inventadas."""

    def setUp(self) -> None:
        path = temp_folder(self, "gb-028-t21-") / "project.gpkg"
        conn = sqlite3.connect(path)
        try:
            with conn:
                gpkg_base.create_base(conn, CRS)
                conn.execute(schema.TABLES["gb_dataset"])
                for column, definition in schema.SCHEMA_3_COLUMNS["gb_dataset"].items():
                    conn.execute(f"ALTER TABLE gb_dataset ADD COLUMN {column} {definition}")
                self.table(conn, "tst_lin_v01", ((LINES[0], "Uno", "foot", 310.25), (LINES[1], "Dos", "crest", None), (None, "Sin geometría", "foot", 1.0)))
                self.table(conn, "tst_lin_norte_v01", ((LINES[2], "Tres", "foot", 290.0),))
                self.table(conn, "tst_lin_vacia_v01", ())
                self.table(conn, "tst_lin_v02", ((LINES[2], "Otra versión", "foot", 290.0),))
                self.table(conn, "tst_other_v01", ((LINES[0], "Otra familia", "foot", 290.0),))
                self.dataset(conn, "tst_lin", "tst_lin_v01", "uid-v1")
                self.dataset(conn, "tst_lin_norte", "tst_lin_norte_v01", "uid-v1")
                self.dataset(conn, "tst_lin_vacia", "tst_lin_vacia_v01", "uid-v1")
                self.dataset(conn, "tst_lin_vieja", "tst_lin_norte_v01", "uid-v1", status="superseded")
                self.dataset(conn, "tst_lin_falta", "tst_lin_falta_v01", "uid-v1", status="missing")
                self.dataset(conn, "tst_lin", "tst_lin_v02", "uid-v2")
                self.dataset(conn, "tst_other", "tst_other_v01", "uid-v1")
        finally:
            conn.close()
        self.project = _Project(path)

    def table(self, conn: sqlite3.Connection, name: str, rows: tuple[tuple[object, ...], ...]) -> None:
        gpkg_base.create_feature_table(conn, name, "LINESTRING", SRS, True, COLUMNS, f"Prueba {name}")
        for line, *values in rows:
            blob = None if line is None else wkb.encode_geometry("LINESTRING", line, SRS, True)
            conn.execute(f'INSERT INTO "{name}" (geom, name, kind, z_m) VALUES (?, ?, ?, ?)', (blob, *values))

    def dataset(self, conn: sqlite3.Connection, name: str, locator: str, version_uid: str, *, status: str = "current") -> None:
        uid = f"{name}-{version_uid}-{status}"
        conn.execute(
            "INSERT INTO gb_dataset (uid, name, module, kind, store, locator, reader, normalizer, content_sha256, crs_epsg, operation_uid, status,"
            " created_at, modified_at, version_uid) VALUES (?, ?, 'tst', 'vector', 'gpkg', ?, 'core.gpkg_layer@1', 'core.canonical@1', 'x', 25830,"
            " 'op', ?, '2026-12-10T00:00:00.000Z', '2026-12-10T00:00:00.000Z', ?)",
            (uid, name, locator, status, version_uid))


class VersionLayersTest(_ProjectCase):
    """RF-028-22: lo que da el ``lister`` de una familia de un módulo."""

    def test_a_live_layers_of_the_version_with_rows(self) -> None:
        """RF-028-22: los datos vivos de la versión con ese comienzo (también el de la familia sin nombre) y con alguna fila con geometría, por
        nombre; ni los de otra versión, ni los superados, ni los vacíos, ni los de otra familia; el que falta, tampoco (no hay tabla que leer)."""
        found = export_registry.version_layers(self.project, "uid-v1", "tst_lin_")
        self.assertEqual([(record.name, record.locator) for record in found], [("tst_lin", "tst_lin_v01"), ("tst_lin_norte", "tst_lin_norte_v01")])
        self.assertEqual([record.locator for record in export_registry.version_layers(self.project, "uid-v2", "tst_lin_")], ["tst_lin_v02"])
        self.assertEqual(export_registry.version_layers(self.project, "", "tst_lin_"), (), "sin versión activa no hay capas de versión")
        self.assertEqual(export_registry.version_layers(self.project, "uid-v9", "tst_lin_"), ())

    def test_b_a_filter(self) -> None:
        """RF-028-22, plan §5.8, 3: con un filtro, solo las capas con alguna fila que lo cumple."""
        found = export_registry.version_layers(self.project, "uid-v1", "tst_lin_", where=("kind = ?", ("crest",)))
        self.assertEqual([record.name for record in found], ["tst_lin"])
        self.assertEqual(export_registry.version_layers(self.project, "uid-v1", "tst_lin_", where=("kind = ?", ("ramp",))), ())


class TableLayerTest(_ProjectCase):
    """RF-028-22: lo que da el ``reader`` de una familia de un módulo."""

    def record(self, name: str, version_uid: str = "uid-v1") -> object:
        (record,) = [item for item in export_registry.version_layers(self.project, version_uid, "tst_lin_") if item.name == name]
        return record

    def test_a_the_table_as_stored(self) -> None:
        """RF-028-22: la tabla tal como está guardada, con el nombre de su tabla (el de la versión), su tipo con Z, sus columnas y sus filas con
        geometría por ``fid``; descodificada, cada coordenada igual bit a bit."""
        layer = export_registry.table_layer(self.project, self.record("tst_lin"), "Polilíneas de prueba")
        self.assertIsInstance(layer, vector.StoredLayer)
        self.assertEqual((layer.name, layer.geometry_type, layer.has_z), ("tst_lin_v01", "LINESTRING", True))
        self.assertEqual([(column.name, column.sql_type, column.not_null) for column in layer.columns],
                         [("name", "TEXT", True), ("kind", "TEXT", True), ("z_m", "DOUBLE", False)])
        self.assertEqual(dict(layer.values), {"name": ("Uno", "Dos"), "kind": ("foot", "crest"), "z_m": (310.25, None)})
        self.assertEqual((layer.identifier, layer.description), ("Polilíneas de prueba: tst_lin_v01", "Polilíneas de prueba: entregable de Geoblender"))
        decoded = layer.decoded(SRS)
        self.assertEqual(len(decoded.geometries), 2)
        for got, expected in zip(decoded.geometries, LINES[:2], strict=True):
            self.assertEqual(np.asarray(got, dtype=np.float64).tobytes(), expected.tobytes())

    def test_b_filtered(self) -> None:
        """RF-028-22, plan §5.8, 3: con un filtro, solo sus filas."""
        layer = export_registry.table_layer(self.project, self.record("tst_lin"), "Prueba", where=("kind = ?", ("crest",)))
        self.assertEqual(dict(layer.values), {"name": ("Dos",), "kind": ("crest",), "z_m": (None,)})
        self.assertEqual(np.asarray(layer.decoded(SRS).geometries[0]).tobytes(), LINES[1].tobytes())

    def test_c_missing_table(self) -> None:
        """RF-028-22: si falta la tabla, ``gis.dataset_file_missing`` con el dato."""
        with self.assertRaises(messages.GisError) as caught:
            export_registry.table_layer(self.project, SimpleNamespace(name="tst_lin_falta", locator="tst_lin_falta_v01"), "Prueba")
        self.assertEqual((caught.exception.code, caught.exception.value), ("gis.dataset_file_missing", "tst_lin_falta_v01"))

    def test_d_a_multilinestring_is_written(self) -> None:
        """RF-028-22, RF-006-25: una capa ``MULTILINESTRING`` sin Z (como los contornos de los avances de la 022, ``res_pad_``) se lee y se escribe
        en un GeoPackage entregable con cada coordenada igual bit a bit."""
        rings = [np.array([[1000.0, 4000.0], [1010.5, 4000.0], [1010.5, 4012.25], [1000.0, 4000.0]]), np.array([[1100.0, 4100.0], [1101.0, 4102.0]])]
        conn = sqlite3.connect(self.project.path)
        try:
            with conn:
                gpkg_base.create_feature_table(conn, "tst_mls_v01", "MULTILINESTRING", SRS, False, (Column("name", "TEXT", True),), "Prueba")
                conn.execute('INSERT INTO "tst_mls_v01" (geom, name) VALUES (?, ?)', (wkb.encode_geometry("MULTILINESTRING", rings, SRS, False), "Uno"))
        finally:
            conn.close()
        layer = export_registry.table_layer(self.project, SimpleNamespace(name="tst_mls", locator="tst_mls_v01"), "Contornos")
        self.assertEqual((layer.geometry_type, layer.has_z), ("MULTILINESTRING", False))
        target = self.project.path.with_name("entregable.gpkg")
        vector.write_layers(target, [layer.decoded(SRS)], CRS, CATALOG.vertical(5782))
        out = sqlite3.connect(target)
        try:
            (blob,) = out.execute('SELECT geom FROM "tst_mls_v01"').fetchone()
        finally:
            out.close()
        written = wkb.decode_geometry(bytes(blob))
        self.assertEqual(written.geometry_type, "MULTILINESTRING")
        for got, expected in zip(written.coords, rings, strict=True):
            self.assertEqual(np.asarray(got, dtype=np.float64).tobytes(), expected.tobytes())

    def pit_table(self, *, project_style: str | None = None) -> None:
        """Una capa de cortas inventada, ``des_pit_v01``, con los campos de la de la 018 que lee su estilo y, con ``project_style``, el estilo por
        defecto que el proyecto le guardó (como el que escribe una persona desde QGIS)."""
        columns = (Column("code", "TEXT", True), Column("name", "TEXT", True), Column("state", "TEXT", True), Column("kind", "TEXT", True),
                   Column("z_m", "DOUBLE", False))
        conn = sqlite3.connect(self.project.path)
        try:
            with conn:
                gpkg_base.create_feature_table(conn, "des_pit_v01", "LINESTRING", SRS, True, columns, "Prueba")
                conn.execute('INSERT INTO "des_pit_v01" (geom, code, name, state, kind, z_m) VALUES (?, ?, ?, ?, ?, ?)',
                             (wkb.encode_geometry("LINESTRING", LINES[1], SRS, True), "PIT-001", "Corta", "live", "toe", 300.0))
                if project_style is not None:
                    conn.execute(constraint_styles._STYLES_DDL)
                    conn.execute(constraint_styles._STYLES_INSERT, ("des_pit_v01", "geom", "Mi estilo", project_style, "De una persona"))
        finally:
            conn.close()

    def test_e_a_version_layer_keeps_the_style_it_opens_with(self) -> None:
        """CE-028-07, RF-028-22, RF-018-33: una capa de versión con estilo (las polilíneas de las cortas) se exporta con el estilo por tipo con que
        QGIS la abre desde el proyecto, el que le da Geoblender con sus campos; las demás, sin estilo, como antes. Regresión: «Capas a GeoPackage…»
        la exportaba sin estilo y QGIS la abría con un solo color."""
        self.pit_table()
        layer = export_registry.table_layer(self.project, SimpleNamespace(name="des_pit", locator="des_pit_v01"), "Polilíneas de las cortas")
        wanted = constraint_styles.style_for("des_pit_v01", ("fid", "code", "name", "state", "kind", "z_m"))
        self.assertIsNotNone(layer.style)
        self.assertEqual((layer.style.name, layer.style.qml, layer.style.description), (wanted.name, wanted.qml, wanted.description))
        self.assertIsNone(export_registry.table_layer(self.project, self.record("tst_lin"), "Prueba").style)
        target = self.project.path.with_name("cortas.gpkg")
        vector.write_layers(target, [layer.decoded(SRS)], CRS, CATALOG.vertical(5782))
        out = sqlite3.connect(target)
        try:
            rows = out.execute("SELECT f_table_name, styleName, styleQML, useAsDefault FROM layer_styles").fetchall()
        finally:
            out.close()
        self.assertEqual(rows, [("des_pit_v01", wanted.name, wanted.qml, 1)])

    def test_f_the_style_the_project_keeps_wins(self) -> None:
        """CE-028-07, RF-028-22: si el proyecto guarda un estilo por defecto para la tabla (el que una persona guardó desde QGIS), es ese el que se
        exporta."""
        qml = constraint_styles.style_for("des_pit_v01").qml.replace("Polilíneas", "Mis polilíneas")
        self.pit_table(project_style=qml)
        layer = export_registry.table_layer(self.project, SimpleNamespace(name="des_pit", locator="des_pit_v01"), "Polilíneas de las cortas")
        self.assertEqual((layer.style.name, layer.style.qml, layer.style.description), ("Mi estilo", qml, "De una persona"))


DESIGN_FAMILIES = ("des_pit", "des_sky", "des_rax", "des_dcn", "des_dbk", "des_dumps")
RESERVES_FAMILIES = ("res_phs", "res_pad", "res_arl")


class ModuleFamiliesTest(unittest.TestCase):
    """RF-028-22, plan §5.8, 3: lo que declaran ``design`` y ``reserves`` para que ``bl`` lo registre."""

    def test_a_the_families(self) -> None:
        """RF-028-22: ``design`` declara la corta, la línea de cielo, las pistas, las curvas y las roturas del diseño y los perímetros de los destinos
        del estéril; ``reserves``, las fases, los contornos de los avances y sus rampas por guía. Cada una con su texto en inglés, traducido, y sus
        dos funciones."""
        for module, expected in ((design_export, DESIGN_FAMILIES), (reserves_export, RESERVES_FAMILIES)):
            with self.subTest(module=module.__name__):
                families = module.EXPORT_FAMILIES
                self.assertEqual(tuple(family.code for family in families), expected)
                self.assertEqual(i18n.untranslated(family.label_msgid for family in families), [])
                for family in families:
                    self.assertIsInstance(family, export_registry.ExportFamily)
                    self.assertTrue(callable(family.lister) and callable(family.reader), family.code)

    def test_b_the_dumps_are_the_entity_layer_filtered(self) -> None:
        """Plan §5.8, 3: los perímetros de las escombreras y los rellenos (los destinos del estéril, ``dump``, de los dos tipos) son la capa de
        entidades de la versión (``des_enl``) con solo sus filas."""
        self.assertEqual(design_export.DUMP_FILTER, ("kind = ?", ("dump",)))
        self.assertEqual(design_export.SOURCES["des_dumps"], "des_enl_")
        self.assertEqual({code: design_export.SOURCES[code] for code in DESIGN_FAMILIES[:5]},
                         {code: code + "_" for code in DESIGN_FAMILIES[:5]})
        self.assertEqual({code: reserves_export.SOURCES[code] for code in RESERVES_FAMILIES}, {code: code + "_" for code in RESERVES_FAMILIES})


if __name__ == "__main__":
    unittest.main()
