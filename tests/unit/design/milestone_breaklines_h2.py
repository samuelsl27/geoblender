# SPDX-License-Identifier: GPL-3.0-or-later
"""El hito H2 de las curvas y las roturas, de principio a fin (spec 028, T25; HU-028-3; RF-028-15, RF-028-16, RF-028-20, RF-028-22; CE-028-04
y CE-028-05; plan 028 §7.1), como prueba de **hito** (``check.py --completo``: construir el proyecto tarda unos segundos).

Sobre el proyecto del recorrido del H2 (``tests.support.profile_h2_project``: la corta de la 018 con su rampa en espiral y el fondo a 158,3 m,
dos avances de la 022 y una cantera de la 014 calculada, todo en V01 e inventado), para la superficie de la corta, la final y la explotación
de la cantera, **como hace la orden** «Curvas y líneas de rotura del diseño…» (T23) con los tipos marcados de partida: las operaciones
``des.design_contours`` y ``des.breaklines`` (con los bordes, que piden las plataformas) en V01, el GeoPackage con
``design.breakline_export.export_breaklines_gpkg`` y **las capas releídas** del fichero:

- **CE-028-04** (RF-028-16): las cabezas y los pies de la corta y de la cantera, con todos sus vértices a la cota de su berma (±1 mm: aquí, bit a
  bit) —``158,3 + k·8`` (la corta y el sector 2 de la final), ``158,3 + k·6`` (la final) y ``160 + k·8`` o ``202,9 + k·8`` (los fondos de la
  explotación)— y **ninguna en un múltiplo de 5 donde no hay berma**: en la corta y
  en la final, ningún vértice a menos de 1 mm de uno; en la explotación, solo las de la familia de 160 m, que son bermas de verdad. La rampa
  da sus dos bordes, sin cota, de cota variable entre el fondo y el terreno, con su pendiente.
- **CE-028-05** (RF-028-15, D-4): en la explotación, con bermas llanas a cota redonda (160, 200, 240… m), la longitud de las maestras que cae
  sobre una berma (dentro de un cuadro de cuatro celdas de berma de la rejilla de cotas de berma) es ≤ 0,5 % de la de todas; cada maestra,
  con Z = su cota bit a bit.
- **El GeoPackage** (RF-028-20): una capa por tipo con el nombre del catálogo (D-6), ``LINESTRING`` con Z en EPSG:25830, los campos de su
  tipo, sus coordenadas **iguales bit a bit** a las de las tablas del proyecto y su estilo por defecto con el color del catálogo; con QGIS 4.2
  (``GEOBLENDER_QGIS_DIR``), PyQGIS sin ventana abre cada capa válida, con su estilo y cada vértice igual (si no está, esa prueba se omite con
  «[ENTORNO] qgis»).
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

import numpy as np

from tests.support import qgis
from tests.support.package import import_geoblender
from tests.support.profile_h2_project import EXPLOITATION, FINAL, FLOOR_M, QUARRY_FLOOR_LEVELS, H2ProjectCase
from tests.support.provenance_contract import registered
from tests.support.resources import requires
from tests.unit.design.test_breaklines_filters import register_filter_params
from tests.unit.design.test_design_contours import flat_share
from tests.unit.design.test_design_contours_store import _register_params

bexport = import_geoblender("design.breakline_export")
breaklines = import_geoblender("design.breaklines")
catalog = import_geoblender("gis.layer_catalog")
design_contours = import_geoblender("design.design_contours")
provenance = import_geoblender("design.provenance")
paths = import_geoblender("core.paths")
wkb = import_geoblender("core.gpkg.wkb")

CRS = 25830
TOP_M = 198.0
"""El terreno llano de la corta, adonde sube la rampa."""
REPORT: list[str] = []


def family(anchor: float, height: float, low: float = 100.0, high: float = 420.0) -> np.ndarray:
    """Las cotas ``anchor + k·h`` entre ``low`` y ``high`` (a mano)."""
    first, last = np.ceil((low - anchor) / height), np.floor((high - anchor) / height)
    return anchor + np.arange(first, last + 1.0) * height


def near(level: float, levels: np.ndarray) -> bool:
    return bool(levels.size and np.min(np.abs(levels - level)) <= 1e-3)


def round_level(value: float) -> bool:
    return abs(value - 5.0 * round(value / 5.0)) <= 1e-3


class BreaklinesH2Test(H2ProjectCase):
    """RF-028-15, RF-028-16, RF-028-20: véase el módulo."""

    folder: ClassVar[Path]
    exported: ClassVar[dict[str, Any]]
    read: ClassVar[dict[str, dict[str, list[dict[str, Any]]]]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        register_filter_params(cls)
        _register_params(cls)
        cls.enterClassContext(registered(
            *provenance.contour_operation_defs({provenance.DESIGN_CONTOURS: design_contours.recompute_design_contours}),
            *provenance.breakline_operation_defs({provenance.BREAKLINES: breaklines.recompute_breaklines})))
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-028h2-"))
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        kinds = bexport.DEFAULT_KINDS
        edges = any(kind in bexport.EDGE_KINDS for kind in kinds)
        cls.exported, cls.read = {}, {}
        for surface in cls.surfaces():
            cls.clock.advance(minutes=1)
            design_contours.save_design_contours(cls.project, surface, version=cls.v1.uid)
            cls.clock.advance(minutes=1)
            breaklines.save_breaklines(cls.project, surface, version=cls.v1.uid, edges=edges)
            target = cls.folder / f"{surface}.gpkg"
            cls.exported[surface] = bexport.export_breaklines_gpkg(cls.project, cls.v1.uid, surface, kinds, target,
                                                                   read_only=paths.ReadOnlyDirs.from_sources(None, []))
            cls.read[surface] = read_gpkg(target)

    @classmethod
    def surfaces(cls) -> tuple[str, ...]:
        return (cls.pit_surface, FINAL, EXPLOITATION)

    def layer(self, surface: str, name: str) -> list[dict[str, Any]]:
        return self.read[surface].get(name.lower(), [])

    def test_a_ce_028_04_the_pit_with_its_ramp(self) -> None:
        """CE-028-04, RF-028-16: en el GeoPackage de la corta, cada pie a ``158,3 + k·8`` y cada cabeza 8 m más arriba (la de arriba,
        a 198,3 m, la cota de su banco aunque el terreno esté a 198 m), con todos sus vértices a su cota bit a bit; ningún vértice a menos de
        1 mm de un múltiplo de 5; la rampa, sus dos bordes sin cota, de cota variable de 158,3 a 198 m, con su pendiente (la del eje es el 8 %:
        el borde de fuera, más largo en la espiral, sale con menos y el de dentro con más)."""
        pit = self.pit_surface
        toes, crests = self.layer(pit, "ROTURA_PIE"), self.layer(pit, "ROTURA_CABEZA")
        self.assertEqual(len(toes), 5)
        self.assertEqual(len(crests), 5)
        levels = family(FLOOR_M, 8.0)
        for row in (*toes, *crests):
            with self.subTest(kind=row["kind"], level=row["level_m"]):
                self.assertTrue(bool(np.all(row["xyz"][:, 2] == row["level_m"])))
                self.assertTrue(near(row["level_m"], levels))
                self.assertFalse(any(round_level(z) for z in row["xyz"][:, 2]))
        self.assertEqual(sorted(row["level_m"] for row in toes), [FLOOR_M + 8.0 * k for k in range(5)])
        self.assertEqual(sorted(row["level_m"] for row in crests), [FLOOR_M + 8.0 * k for k in range(1, 6)])
        ramp = self.layer(pit, "ROTURA_RAMPA")
        self.assertEqual(sorted(row["kind"] for row in ramp), ["ramp_crest", "ramp_toe"])
        for row in ramp:
            with self.subTest(kind=row["kind"]):
                self.assertIsNone(row["level_m"])
                z = row["xyz"][:, 2]
                self.assertAlmostEqual(float(z.min()), FLOOR_M, delta=0.5)
                self.assertAlmostEqual(float(z.max()), TOP_M, delta=0.5)
                self.assertGreater(row["gradient_pct"], 6.0)
                self.assertLess(row["gradient_pct"], 10.0)
        gradients = {row["kind"]: row["gradient_pct"] for row in ramp}
        self.assertLess(gradients["ramp_toe"], 8.0)
        self.assertGreater(gradients["ramp_crest"], 8.0)
        REPORT.append(f"corta: {len(toes)} pies y {len(crests)} cabezas a {sorted({row['level_m'] for row in (*toes, *crests)})}; rampa "
                      f"{', '.join(f'{row['kind']} {row['gradient_pct']:.2f} %' for row in ramp)}")

    def test_b_ce_028_04_the_quarry(self) -> None:
        """CE-028-04, RF-028-16 (con una cantera calculada por la 014): las cabezas y los pies de la final, a ``158,3 + k·6`` o ``158,3 + k·8``,
        y los de la explotación, a ``160 + k·8`` o ``202,9 + k·8`` (o a una de la final, donde «final primero» la sube a ella), con todos sus
        vértices a su cota bit a bit; en la final, ninguno a menos de 1 mm de un múltiplo de 5; en la explotación, solo los de la familia de
        160 m, que son bermas de verdad (160, 200, 240… m), y los hay."""
        final_families = (family(FLOOR_M, 6.0), family(FLOOR_M, 8.0))
        explo_families = tuple(family(level, 8.0) for level in QUARRY_FLOOR_LEVELS)
        for surface, families in ((FINAL, final_families), (EXPLOITATION, explo_families + final_families)):
            rows = [*self.layer(surface, "ROTURA_CABEZA"), *self.layer(surface, "ROTURA_PIE")]
            self.assertGreater(len(rows), 10)
            for row in rows:
                with self.subTest(surface=surface, kind=row["kind"], level=row["level_m"]):
                    self.assertTrue(bool(np.all(row["xyz"][:, 2] == row["level_m"])))
                    self.assertTrue(any(near(row["level_m"], levels) for levels in families))
                    if surface == FINAL or not near(row["level_m"], explo_families[0]):
                        self.assertFalse(any(round_level(z) for z in row["xyz"][:, 2]))
            REPORT.append(f"{surface}: {len(rows)} cabezas y pies en {len({row['level_m'] for row in rows})} cotas")
        on_round = {row["level_m"] for row in (*self.layer(EXPLOITATION, "ROTURA_CABEZA"), *self.layer(EXPLOITATION, "ROTURA_PIE"))
                    if round_level(row["level_m"])}
        self.assertTrue(on_round, "la explotación tiene bermas a cota redonda")
        REPORT.append(f"explotación: bermas a cota redonda {sorted(on_round)}")

    def test_c_ce_028_05_index_contours_off_the_round_berms(self) -> None:
        """CE-028-05, RF-028-15, D-4: en la explotación, la longitud de las maestras del GeoPackage sobre las bermas (cuadros de cuatro celdas
        de la rejilla de cotas de berma calculada al vuelo) es ≤ 0,5 % de la de todas, con maestras a las cotas de sus bermas redondas; cada
        maestra con Z = su cota bit a bit. Control: las maestras sin el desfase (el de la 006) sobre la misma superficie caen sobre las bermas
        más de cinco veces más."""
        benching = breaklines.quarry_benching_of(self.project, self.v1, EXPLOITATION)
        berms = breaklines.quarry_berm_grid(self.project, self.v1, benching)
        flat = np.isfinite(np.asarray(berms.values, dtype=np.float64))
        round_cells = int(np.count_nonzero(flat & (np.abs(berms.values - 5.0 * np.round(berms.values / 5.0)) <= 1e-6)))
        self.assertGreater(round_cells, 100)
        index = self.layer(EXPLOITATION, "CURVAS_5M_MAESTRAS")
        lines = [SimpleNamespace(is_index=True, closed=False, xyz=row["xyz"]) for row in index]
        on_flat, total = flat_share(lines, flat, berms.grid)
        self.assertGreater(total, 1000.0)
        self.assertLessEqual(on_flat / total, 0.005)
        round_berms = {float(value) for value in np.unique(berms.values[flat]) if round_level(float(value))}
        self.assertTrue(round_berms <= {row["elevation_m"] for row in index})
        for row in index:
            with self.subTest(elevation=row["elevation_m"]):
                self.assertEqual(row["is_index"], 1)
                self.assertTrue(bool(np.all(row["xyz"][:, 2] == row["elevation_m"])))
        surface = import_geoblender("design.surfaces").read_surface(self.project, EXPLOITATION, version_uid=self.v1.uid)
        plain = design_contours.design_contours(surface, index_offset_m=0.0, interval_m=1.0, index_every_m=5.0)
        plain_flat, plain_total = flat_share(plain, flat, berms.grid)
        self.assertGreater(plain_flat / plain_total, 5.0 * on_flat / total)
        REPORT.append(f"CE-028-05: maestras sobre bermas {on_flat:.2f} de {total:.1f} m ({100 * on_flat / total:.3f} %); bermas redondas "
                      f"{sorted(round_berms)} ({round_cells} celdas); sin desfase {100 * plain_flat / plain_total:.2f} %")

    def test_d_the_gpkg_layers_bit_for_bit_with_fields_and_styles(self) -> None:
        """RF-028-20, D-6: cada GeoPackage, una capa por tipo con líneas (el nombre del catálogo), ``LINESTRING`` con Z en EPSG:25830, los campos
        de su tipo, cada coordenada igual **bit a bit** a la de la tabla del proyecto (``des_dcn_``, ``des_dbk_``) y su estilo por defecto con
        el color del catálogo."""
        for surface in self.surfaces():
            with self.subTest(surface=surface):
                target = self.folder / f"{surface}.gpkg"
                with self.project.read() as conn:
                    contours = conn.execute(f'SELECT geom FROM "{provenance.dataset_name(provenance.DESIGN_CONTOURS_TABLE, surface)}_v01" '
                                            "ORDER BY fid").fetchall()
                    lines = conn.execute(f'SELECT geom, kind FROM "{provenance.dataset_name(provenance.BREAKLINES_TABLE, surface)}_v01" '
                                         "ORDER BY fid").fetchall()
                wanted = {kind: name for kind in bexport.DEFAULT_KINDS for name in [catalog.layer(kind).name]}
                kinds_of = {kind: tuple(bexport.BREAKLINE_KINDS.get(kind, ())) for kind in bexport.DEFAULT_KINDS}
                gpkg = sqlite3.connect(target)
                self.addCleanup(gpkg.close)
                tables = {name: (srs, z, kind) for name, kind, srs, z in gpkg.execute(
                    "SELECT table_name, geometry_type_name, srs_id, z FROM gpkg_geometry_columns")}
                self.assertTrue(tables)
                for name, (srs, z, kind) in tables.items():
                    self.assertEqual((srs, z, kind), (CRS, 1, "LINESTRING"))
                self.assertEqual(sorted(tables), sorted(name.lower() for name, _count in self.exported[surface].layers))
                stored_contours = sorted(wkb.decode_geometry(bytes(blob)).coords.tobytes() for (blob,) in contours)
                written_contours = sorted(row["xyz"].tobytes() for table in ("curvas_1m", "curvas_5m_maestras")
                                          for row in self.read[surface].get(table, []))
                self.assertEqual(written_contours, stored_contours)
                exported_kinds = {item for kind in ("crest", "toe", "ramp", "platform") for item in kinds_of[kind]}
                stored_lines = sorted(wkb.decode_geometry(bytes(blob)).coords.tobytes() for blob, kind in lines if kind in exported_kinds)
                written_lines = sorted(row["xyz"].tobytes() for kind in ("crest", "toe", "ramp", "platform")
                                       for row in self.read[surface].get(wanted[kind].lower(), []))
                self.assertEqual(written_lines, stored_lines)
                for kind, name in wanted.items():
                    rows = self.read[surface].get(name.lower())
                    if not rows:
                        continue
                    columns = list(rows[0]["columns"])
                    expected = ["fid", "geom", *(column.name for column in (bexport.CONTOUR_COLUMNS if kind in bexport.CONTOUR_KINDS
                                                                            else bexport.BREAKLINE_COLUMNS))]
                    self.assertEqual(columns, expected)
                    self.assertEqual({row["surface"] for row in rows}, {surface})
                    self.assertEqual({row["version"] for row in rows}, {"V01"})
                styled = {table: qml for table, qml, default in gpkg.execute(
                    "SELECT f_table_name, styleQML, useAsDefault FROM layer_styles") if default}
                self.assertEqual(sorted(styled), sorted(tables))
                for kind, name in wanted.items():
                    if name.lower() in styled:
                        r, g, b = catalog.layer(kind).rgb
                        self.assertIn(f'name="line_color" type="QString" value="{r},{g},{b},255"', styled[name.lower()])
                REPORT.append(f"{surface}: {dict(self.exported[surface].layers)}; sin líneas: {self.exported[surface].empty}")

    @requires(qgis.QGIS, qgis.QGIS_HINT)
    def test_e_qgis_opens_each_layer_with_its_style(self) -> None:
        """RF-028-20, P-4: PyQGIS 4.2 sin ventana abre cada capa de los tres GeoPackage válida, ``LineStringZ`` en EPSG:25830, con su número de
        líneas, su estilo por defecto (un símbolo del color del catálogo y su grosor) sin editar nada, y cada vértice igual bit a bit."""
        from tests.referencia.des.test_ref_breaklines_qgis import INSPECT_SCRIPT, aci_dxf

        dxf = self.folder / "aci.dxf"
        aci_dxf(dxf)
        for surface in self.surfaces():
            with self.subTest(surface=surface):
                names = [name.lower() for name, _count in self.exported[surface].layers]
                result = qgis.run_pyqgis(INSPECT_SCRIPT, str(self.folder / f"{surface}.gpkg"), json.dumps(names), str(dxf))
                self.assertEqual(result.returncode, 0, qgis.output_of(result))
                (line,) = [text for text in result.stdout.splitlines() if text.startswith("RESULT")]
                seen = json.loads(line.removeprefix("RESULT"))["layers"]
                for name, count in self.exported[surface].layers:
                    info = seen[name.lower()]
                    kind = next(kind for kind in bexport.EXPORT_KINDS if catalog.layer(kind).name == name)
                    self.assertTrue(info["valid"])
                    self.assertEqual((info["wkb"], info["crs"], info["features"]), ("LineStringZ", "EPSG:25830", count))
                    self.assertEqual((info["renderer"], tuple(info["color"])), ("singleSymbol", catalog.layer(kind).rgb))
                    self.assertAlmostEqual(info["width"], bexport.WIDTHS_MM[kind])
                    expected = [[[repr(float(value)) for value in point] for point in row["xyz"]] for row in self.read[surface][name.lower()]]
                    self.assertEqual(info["vertices"], expected)
        REPORT.append("QGIS: las capas de los tres GeoPackage, abiertas con su estilo y sus vértices bit a bit")

    @classmethod
    def tearDownClass(cls) -> None:
        super().tearDownClass()
        for line in REPORT:
            print(f"  [H2] {line}")


def read_gpkg(path: Path) -> dict[str, list[dict[str, Any]]]:
    """Las capas de líneas del GeoPackage ``path`` releídas: por tabla, sus filas por ``fid`` con sus columnas, sus valores y sus vértices
    (``xyz``, bit a bit)."""
    found: dict[str, list[dict[str, Any]]] = {}
    with closing(sqlite3.connect(path)) as conn:
        for (table,) in conn.execute("SELECT table_name FROM gpkg_geometry_columns ORDER BY table_name").fetchall():
            columns = [row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')]
            rows = []
            for values in conn.execute(f'SELECT * FROM "{table}" ORDER BY fid'):
                row = dict(zip(columns, values, strict=True))
                row["columns"] = tuple(columns)
                row["xyz"] = np.ascontiguousarray(wkb.decode_geometry(bytes(row["geom"])).coords, dtype=np.float64).reshape(-1, 3)
                rows.append(row)
            found[table] = rows
    return found


if __name__ == "__main__":
    unittest.main()
