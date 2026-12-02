# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco de las pistas y rampas, con datos sintéticos y sin el banco (spec 017, T36; CE-017-10; RF-017-13, RF-017-15, RF-017-21, RF-017-24; D-22).

``tests/banco/a/test_roads.py`` solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``). Aquí, en el «verde», se comprueba que se omite sin la
variable (con la orden que la activa) y sin la documentación privada de sus cifras (con su motivo), y **sus ayudas** con datos **sintéticos e inventados** (ni sus cifras ni sus claves son las
de un proyecto): las tolerancias de D-22 (longitud y pendientes ±2 %, volúmenes ±10 % y radio mínimo ≥ el de la referencia), la lectura de las cifras y de la forma del fichero privado, la de la
verificación (las dos pistas y la cota mínima alcanzable), la elección de la versión más reciente de cada fichero, la búsqueda de ejes de pista en los GeoPackage del banco y las cifras de una
pista de Geoblender (la esquina de CE-017-02: 72,2743 m, 18 m de radio, la pendiente del terreno y el movimiento de tierras de la sección y del borde juntos) puestas como las de la
referencia, para contrastarlas el día que el banco traiga los ejes.

La verificación sintética tiene dos pistas, la «del embarcadero» (1.250 m de 212 a 272 m: 60 m de desnivel) y la «del vivero» (375 m de 212 a 248 m: 36 m), las dos con la calzada y la
plataforma de un vehículo de 3,25 m con factor 2, 0,75 m de arcén y 1,25 m de caballón (2 · 3,25 = 6,5 m y 6,5 + 0,75 + 1,25 = 8,5 m), y una cota mínima de 233,4140625 m.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import math
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.banco.a import test_roads as bank
from tests.referencia.des import test_ref_roads as h1
from tests.support import bank_figures, docs, resources
from tests.support import road_data as rd
from tests.support.package import import_geoblender
from tests.unit.design.test_road_operation import COMMON, axis_job, last

provenance = import_geoblender("design.provenance")
road_store = import_geoblender("design.road_store")

TOL = 1e-9
ARC_M = 9.0 * math.pi
"""El arco de la esquina de CE-017-02: R·Δ = 18 · π/2."""
CORNER_LENGTH_M = 40.0 + 40.0 - 2.0 * 18.0 + ARC_M
"""La longitud del eje de la esquina de 40 m + 40 m con R = 18 m: 72,2743 m."""


SHAPE_TABLE = {
    "patron_verificacion": r"(?i)^r(\d+)_comprobacion\.json$", "patron_explotacion": r"(?i)^r(\d+)_hueco\.tiff?$", "patron_restaurada": r"(?i)^r(\d+)_cierre\.tiff?$",
    "patron_ejes": r"(?i)rampa|vial|embarcadero|vivero", "columnas_nombre": ["tipo", "rotulo"], "clave_criterio": "accesos", "clave_pistas": "rampas", "clave_nombre": "rotulo",
    "claves_cifras": {"length_m": "longitud", "z_start_m": "z_desde", "z_end_m": "z_hasta", "drop_m": "salto", "mean_pct": "media", "max_pct": "punta", "carriageway_m": "ancho_util",
                      "platform_m": "ancho_total"},
    "clave_cota_minima": "cota_alcanzada", "pistas": [{"etiqueta": "muelle", "patron": "(?i)embarcadero"}, {"etiqueta": "invernadero", "patron": "(?i)vivero"}], "etiqueta_eje_principal": "eje inventado"}
"""La forma **inventada** de la referencia sintética."""
SHAPE = bank.Shape.from_mapping(SHAPE_TABLE)
LEVEL_M = 233.4140625
"""La cota mínima alcanzable inventada (exacta en binario)."""
PROFILE = rd.profile_with(vehicle_width_m=3.25, lane_factor=2.0, shoulder_m=0.75, berm_m=1.25)
"""El perfil inventado de las dos pistas: vehículo de 3,25 m y factor 2 (calzada 6,5 m y plataforma 8,5 m con 0,75 m de arcén y 1,25 m de caballón)."""


def verification(**changes: object) -> dict[str, object]:
    """Una verificación **sintética** con la forma inventada: dos pistas (con su nombre, sus cotas, su desnivel, sus pendientes y sus anchuras) y la cota mínima alcanzable."""
    found: dict[str, object] = {
        "accesos": {
            "criterio": "pendiente media máxima y punta",
            "rampas": [
                {"rotulo": "Rampa del Embarcadero de prueba", "longitud": 1250.0, "z_desde": 212.0, "z_hasta": 272.0, "salto": 60.0, "media": 4.8,
                 "punta": 12.5, "ancho_util": 6.5, "ancho_total": 8.5},
                {"rotulo": "Vial del VIVERO de prueba", "longitud": 375.0, "z_desde": 212.0, "z_hasta": 248.0, "salto": 36.0, "media": 9.6,
                 "punta": 11.5, "ancho_util": 6.5, "ancho_total": 8.5}],
            "referencia": "superficie excavada",
            "cota_alcanzada": LEVEL_M,
            "ok": True}}
    found.update(changes)
    return found


def road_values(**changes: float | None) -> dict[str, float | None]:
    """Las veintitrés cifras de una pista con un valor cualquiera (uno cada una; el número de curvas, entero), con ``changes``."""
    values: dict[str, float | None] = {figure.key: 1.0 for figure in provenance.ROAD_FIGURES}
    values["des.road_curves"] = 1
    values.update(changes)
    return values


def with_pistas(*roads: dict[str, object]) -> dict[str, object]:
    """Una verificación con las pistas ``roads``."""
    found = verification()
    found["accesos"] = {**found["accesos"], "rampas": list(roads)}  # type: ignore[dict-item]
    return found


FIGURES = {"eje_principal": {"length_m": 275.0, "mean_pct": 5.5, "max_pct": 8.5, "min_radius_m": 17.0, "cut_m3": 1300.0, "fill_m3": 2200.0},
           "pistas": [{"length_m": 1250.0, "mean_pct": 4.8, "max_pct": 12.5}, {"length_m": 375.0, "mean_pct": 9.6, "max_pct": 11.5}], "cota_minima_m": 233.5,
           "perfil": {name: getattr(PROFILE, name) for name in rd.ProfileData.__dataclass_fields__ if name not in ("mesh_factor", "metric")}}
"""El ``esperado`` **inventado** de un fichero privado."""


class SkippedTest(unittest.TestCase):
    """CE-017-10: sin ``GEOBLENDER_BANK_A_DIR`` o sin la documentación privada de sus cifras, la comparación se omite con su motivo."""

    def run_skipped(self, environ: dict[str, str], documentation: bool = True) -> str:
        """Ejecuta la comparación con el entorno ``environ`` y, sin ``documentation``, sin el recurso ``docs``; da el motivo de su omisión (ninguna prueba se ejecuta)."""
        suite = unittest.TestLoader().loadTestsFromTestCase(bank.RoadsBankTest)
        result = unittest.TestResult()
        missing = contextlib.nullcontext() if documentation else mock.patch.object(resources, "is_available", lambda name: name != docs.DOCS)
        with mock.patch.dict(os.environ, environ, clear=True), missing, contextlib.redirect_stderr(io.StringIO()):
            suite.run(result)
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        self.assertEqual(result.testsRun, 0)
        ((_, reason),) = result.skipped
        return reason

    def test_it_is_skipped_without_the_variable_and_says_how_to_run_it(self) -> None:
        """CE-017-10: sin la variable, ninguna prueba se ejecuta y la omisión dice ``OMITIDO: a`` y ``tools/check.py --banco``."""
        reason = self.run_skipped({key: value for key, value in os.environ.items() if key != bank.bank.ENV})
        self.assertIn("OMITIDO: a", reason)
        self.assertIn("tools/check.py --banco", reason)

    def test_it_is_skipped_without_the_private_documentation_and_says_why(self) -> None:
        """CE-017-10: con la carpeta del banco y sin la documentación de sus cifras, la comparación se omite diciéndolo (no cuenta como verde)."""
        with tempfile.TemporaryDirectory(prefix="gb-rb-") as folder:
            reason = self.run_skipped({**os.environ, bank.bank.ENV: folder}, documentation=False)
        self.assertIn("OMITIDO: a", reason)
        self.assertIn("documentación privada", reason)

    def test_the_figures_and_the_shape_are_read_from_the_file(self) -> None:
        """CE-017-10: las cifras y la forma se leen del fichero del banco A de CE-017-10 (aquí, uno inventado)."""
        text = json.dumps({"criterio": bank.NAME, "origen": "inventado", "esperado": FIGURES, "forma": SHAPE_TABLE})
        with mock.patch.object(resources, "is_available", lambda name: True), mock.patch.object(docs, "read", return_value=text) as read:
            expected, shape = bank.private_figures()
        self.assertEqual(read.call_args.args[0], bank_figures.relpath("a", "CE-017-10"))
        self.assertEqual(expected.main_axis, bank.RoadFigures(275.0, 5.5, 8.5, 17.0, 1300.0, 2200.0))
        self.assertEqual(expected.roads, (bank.RoadFigures(1250.0, 4.8, 12.5), bank.RoadFigures(375.0, 9.6, 11.5)))
        self.assertEqual((expected.level_m, expected.profile.carriageway_m, expected.profile.section_m), (233.5, 6.5, 8.5))
        self.assertEqual(shape, SHAPE)
        broken = copy.deepcopy(FIGURES)
        del broken["cota_minima_m"]
        with self.assertRaises(bank.BankShapeError):
            bank.Expected.from_mapping(broken)
        with self.assertRaises(bank.BankShapeError):
            bank.Shape.from_mapping({**SHAPE_TABLE, "pistas": [SHAPE_TABLE["pistas"][0]]})

    @docs.requires_docs
    def test_the_private_file_of_the_bank_has_the_shape_the_comparison_reads(self) -> None:
        """CE-017-10: el fichero privado del banco A tiene la forma que lee la comparación, sus patrones distinguen la superficie de explotación de la restaurada y la verificación de otro
        fichero, y su perfil es coherente (la plataforma no es menor que la calzada)."""
        expected, shape = bank.private_figures()
        for name in ("verification", "exploitation", "restored"):
            with self.subTest(patron=name):
                self.assertEqual(getattr(shape, name).groups, 1)
        self.assertEqual(len(shape.figure_keys), len(bank.ROAD_KEYS))
        self.assertGreaterEqual(expected.profile.section_m, expected.profile.carriageway_m)
        self.assertLess(0.0, expected.level_m)


class ToleranceTest(unittest.TestCase):
    """D-22: lo que queda fuera de la tolerancia del banco (RF-017-13, RF-017-15, RF-017-21, RF-017-24)."""

    WANTED = bank.RoadFigures(1_000.0, 7.0, 10.0, 15.0, 5_000.0, 9_000.0)

    def found(self, **changes: float | None) -> object:
        return bank.RoadFigures(**{**{"length_m": 1_000.0, "mean_pct": 7.0, "max_pct": 10.0, "min_radius_m": 15.0, "cut_m3": 5_000.0, "fill_m3": 9_000.0}, **changes})

    def test_the_tolerances_are_the_ones_of_d_22(self) -> None:
        """D-22 (CE-017-10): la longitud y las pendientes, ±2 %; los volúmenes, ±10 %; el radio mínimo, no menor que el de la referencia."""
        self.assertEqual((bank.LENGTH_TOLERANCE, bank.SLOPE_TOLERANCE, bank.VOLUME_TOLERANCE), (0.02, 0.02, 0.10))
        self.assertAlmostEqual(bank.relative(103.0, 100.0), 0.03, places=12)
        self.assertAlmostEqual(bank.relative(97.0, 100.0), -0.03, places=12)

    def test_the_figures_of_the_reference_itself_are_inside(self) -> None:
        """RF-017-13, RF-017-15, RF-017-21: una pista con las cifras de la referencia no tiene nada fuera de la tolerancia."""
        self.assertEqual(bank.outside(self.found(), self.WANTED), [])

    def test_the_length_and_the_slopes_are_compared_at_2_percent(self) -> None:
        """RF-017-13, RF-017-15: la longitud y las pendientes media y máxima se comparan por separado, a ±2 % **relativo** de la referencia; más allá, el nombre de la cifra que falla."""
        self.assertEqual(bank.outside(self.found(length_m=1_019.9, mean_pct=7.13, max_pct=10.19), self.WANTED), [])
        self.assertEqual(bank.outside(self.found(length_m=980.1), self.WANTED), [])
        self.assertEqual(bank.outside(self.found(length_m=1_020.1), self.WANTED), ["longitud"])
        self.assertEqual(bank.outside(self.found(length_m=979.9), self.WANTED), ["longitud"])
        self.assertEqual(bank.outside(self.found(mean_pct=7.15), self.WANTED), ["pendiente media"])
        self.assertEqual(bank.outside(self.found(max_pct=9.79), self.WANTED), ["pendiente máxima"])
        self.assertEqual(bank.outside(self.found(length_m=2_000.0, mean_pct=1.0, max_pct=1.0), self.WANTED), ["longitud", "pendiente media", "pendiente máxima"])

    def test_the_volumes_are_compared_at_10_percent_and_only_if_the_reference_has_them(self) -> None:
        """RF-017-21: el desmonte y el terraplén, a ±10 % de la referencia; una referencia sin volúmenes (las dos pistas de la verificación) no los compara; una pista que no los da, cuando la
        referencia sí, queda fuera."""
        self.assertEqual(bank.outside(self.found(cut_m3=5_499.0, fill_m3=8_101.0), self.WANTED), [])
        self.assertEqual(bank.outside(self.found(cut_m3=5_501.0), self.WANTED), ["desmonte"])
        self.assertEqual(bank.outside(self.found(fill_m3=8_099.0), self.WANTED), ["terraplén"])
        self.assertEqual(bank.outside(self.found(cut_m3=None, fill_m3=None), self.WANTED), ["desmonte", "terraplén"])
        without = bank.RoadFigures(1_000.0, 7.0, 10.0)
        self.assertEqual(bank.outside(self.found(cut_m3=1.0e9, fill_m3=0.0, min_radius_m=1.0), without), [])

    def test_the_minimum_radius_must_not_be_below_the_reference(self) -> None:
        """RF-017-13 (D-22): el radio mínimo ha de ser **mayor o igual** que el de la referencia (aquí, 15 m); una pista sin curvas (sin radio) no tiene ninguna más cerrada y cumple."""
        self.assertEqual(bank.outside(self.found(min_radius_m=15.0), self.WANTED), [])
        self.assertEqual(bank.outside(self.found(min_radius_m=40.0), self.WANTED), [])
        self.assertEqual(bank.outside(self.found(min_radius_m=14.99), self.WANTED), ["radio mínimo"])
        self.assertEqual(bank.outside(self.found(min_radius_m=None), self.WANTED), [])

    def test_a_reference_without_a_length_cannot_be_compared(self) -> None:
        """La referencia ha de tener una longitud y unas pendientes positivas: con cero no hay diferencia relativa (``ValueError``)."""
        with self.assertRaises(ValueError):
            bank.relative(1.0, 0.0)
        with self.assertRaises(ValueError):
            bank.outside(self.found(), bank.RoadFigures(0.0, 7.0, 10.0))


class ReferenceTest(unittest.TestCase):
    """La lectura de la verificación del banco: las dos pistas y la cota mínima alcanzable (CE-017-10, RF-017-15, RF-017-24)."""

    def test_the_two_roads_are_read_by_their_names(self) -> None:
        """CE-017-10: las dos pistas, buscadas por su nombre (sin importar mayúsculas ni el resto del nombre) y en el orden de la forma, con su longitud, sus cotas, su desnivel, sus
        pendientes y las anchuras de su calzada y de su plataforma; ``figures`` da las de la comparación (longitud y pendientes)."""
        first, second = bank.reference_roads(verification(), SHAPE)
        self.assertEqual((first.length_m, first.z_start_m, first.z_end_m, first.drop_m, first.mean_pct, first.max_pct, first.carriageway_m, first.platform_m),
                         (1250.0, 212.0, 272.0, 60.0, 4.8, 12.5, 6.5, 8.5))
        self.assertEqual((second.length_m, second.drop_m, second.mean_pct), (375.0, 36.0, 9.6))
        self.assertEqual(first.figures, bank.RoadFigures(1250.0, 4.8, 12.5))
        self.assertEqual(second.figures, bank.RoadFigures(375.0, 9.6, 11.5))

    def test_the_minimum_reachable_level_is_read(self) -> None:
        """RF-017-24: la cota mínima alcanzable sobre la superficie restaurada, tal como la da la verificación (float64 del JSON)."""
        self.assertEqual(bank.reference_level(verification(), SHAPE), LEVEL_M)

    def test_what_the_bank_lacks_is_said(self) -> None:
        """Lo que la verificación no trae se dice con su motivo (``BankShapeError``): sin el criterio, sin pistas, sin la segunda, una cifra que falta o que no es un número, y sin la cota mínima."""
        with self.assertRaisesRegex(bank.BankShapeError, "criterio"):
            bank.reference_roads({}, SHAPE)
        with self.assertRaisesRegex(bank.BankShapeError, "pistas"):
            bank.reference_roads({"accesos": {"referencia": "x"}}, SHAPE)
        first = verification()["accesos"]["rampas"][0]  # type: ignore[index]
        with self.assertRaisesRegex(bank.BankShapeError, "invernadero"):
            bank.reference_roads(with_pistas(first), SHAPE)
        for key in ("longitud", "media", "ancho_util"):
            with self.subTest(clave=key):
                broken = {name: value for name, value in first.items() if name != key}
                with self.assertRaisesRegex(bank.BankShapeError, key):
                    bank.reference_roads(with_pistas(broken, verification()["accesos"]["rampas"][1]), SHAPE)  # type: ignore[index]
        with self.assertRaisesRegex(bank.BankShapeError, "longitud"):
            bank.reference_roads(with_pistas({**first, "longitud": "mil"}, verification()["accesos"]["rampas"][1]), SHAPE)  # type: ignore[index]
        with self.assertRaisesRegex(bank.BankShapeError, "cota mínima"):
            bank.reference_level({"accesos": {"rampas": []}}, SHAPE)
        with self.assertRaisesRegex(bank.BankShapeError, "cota mínima"):
            bank.reference_level({"accesos": {"cota_alcanzada": None}}, SHAPE)

    def test_the_widths_of_the_reference_profile_are_the_ones_of_the_roads(self) -> None:
        """RF-017-21: la calzada y la plataforma que declara la referencia (6,5 y 8,5 m) son las que derivan del perfil inventado (vehículo de 3,25 m, factor 2, arcén de 0,75 m y caballón de 1,25 m) con
        ``road_profiles.derived``, a ≤ 10⁻⁹ m; con otro perfil, no."""
        first, _second = bank.reference_roads(verification(), SHAPE)
        carriageway, section = bank.widths_of(rd.road_profile(PROFILE))
        self.assertAlmostEqual(carriageway, first.carriageway_m, delta=TOL)
        self.assertAlmostEqual(section, first.platform_m, delta=TOL)
        narrow = bank.widths_of(rd.road_profile(rd.profile_with(vehicle_width_m=3.0)))
        self.assertNotAlmostEqual(narrow[0], first.carriageway_m, delta=0.1)


class LatestTest(unittest.TestCase):
    """La elección de la versión más reciente de un fichero del banco (``r<nn>_…`` en la forma inventada)."""

    def test_the_highest_version_is_taken_and_the_copies_count_as_one(self) -> None:
        """Entre ``R9_…`` y ``R10_…`` (el 10 es mayor que el 9, no por orden alfabético) se toma la de número mayor; dos copias iguales de ella cuentan como una y dos distintas, no."""
        with tempfile.TemporaryDirectory(prefix="gb-rb-") as folder:
            root = Path(folder)
            for name, text in (("R9_comprobacion.json", "9"), ("R10_comprobacion.json", "10"), ("otro.json", "x"), ("R11_otra_cosa.json", "11")):
                (root / name).write_text(text, encoding="utf-8")
            (root / "copia").mkdir()
            (root / "copia" / "R10_comprobacion.json").write_text("10", encoding="utf-8")
            found = bank.latest(bank.bank.files(root), SHAPE.verification, "la verificación")
            self.assertEqual(found.read_text(encoding="utf-8"), "10")
            (root / "copia" / "R10_comprobacion.json").write_text("diferente", encoding="utf-8")
            with self.assertRaisesRegex(bank.BankShapeError, "la verificación"):
                bank.latest(bank.bank.files(root), SHAPE.verification, "la verificación")
            with self.assertRaisesRegex(bank.BankShapeError, "ninguna"):
                bank.latest(bank.bank.files(root), SHAPE.restored, "la superficie restaurada")

    def test_the_suffix_and_the_pattern_of_each_file(self) -> None:
        """Los patrones (del nombre entero, con su extensión): la verificación es un ``.json`` y las superficies, un GeoTIFF; una no se confunde con otra ni con otra extensión (los de la
        referencia real los comprueba, con la documentación, la prueba de su fichero privado)."""
        self.assertTrue(SHAPE.verification.match("R10_comprobacion.json"))
        self.assertTrue(SHAPE.restored.match("R10_cierre.tif"))
        self.assertTrue(SHAPE.restored.match("r9_CIERRE.TIFF"))
        self.assertTrue(SHAPE.exploitation.match("R10_hueco.tif"))
        self.assertFalse(SHAPE.restored.match("R10_hueco.tif"))
        self.assertFalse(SHAPE.exploitation.match("R10_original.tif"))
        self.assertFalse(SHAPE.verification.match("R10_comprobacion_antigua.json"))
        self.assertFalse(SHAPE.verification.match("R10_comprobacion.txt"))
        self.assertFalse(SHAPE.restored.match("R10_cierre.npy"))


class AxesTest(unittest.TestCase):
    """La búsqueda de ejes de pista en los GeoPackage del banco: lo que decide si CE-017-10 se puede ejecutar o sigue sin los datos originales."""

    @staticmethod
    def geopackage(path: Path, layer: str, column: str, values: tuple[str, ...]) -> None:
        connection = sqlite3.connect(path)
        try:
            connection.execute("PRAGMA synchronous = OFF")  # un fichero de prueba: sin esperar al disco (el «verde» tiene un margen de décimas de segundo)
            connection.execute("PRAGMA journal_mode = OFF")
            connection.execute("CREATE TABLE gpkg_contents (table_name TEXT, data_type TEXT, srs_id INTEGER)")
            connection.execute("INSERT INTO gpkg_contents VALUES (?, 'features', 25830)", (layer,))
            connection.execute(f'CREATE TABLE "{layer}" (fid INTEGER PRIMARY KEY, geom BLOB, "{column}" TEXT)')
            connection.executemany(f'INSERT INTO "{layer}" (geom, "{column}") VALUES (NULL, ?)', [(value,) for value in values])
            connection.commit()
        finally:
            connection.close()

    def test_a_bank_without_roads_has_no_axes(self) -> None:
        """CE-017-10: un banco con marcas de diseño y unos límites no trae ningún eje de pista: la comparación sigue sin los datos originales."""
        with tempfile.TemporaryDirectory(prefix="gb-rb-") as folder:
            root = Path(folder)
            self.geopackage(root / "marcas.gpkg", "marcas", "tipo", ("talud", "zona_minima", "cauce"))
            self.geopackage(root / "limites.gpkg", "contorno", "rotulo", ("Contorno general",))
            (root / "nota.txt").write_text("rampa del vivero", encoding="utf-8")  # un fichero que no es un GeoPackage no cuenta
            self.assertEqual(bank.axis_candidates(bank.bank.files(root), SHAPE), 0)

    def test_a_layer_or_a_value_that_names_a_road_is_found(self) -> None:
        """CE-017-10: el nombre de una capa o un valor de su campo de nombre (las columnas de la forma) que casa con el patrón de los ejes (sin mayúsculas) es un candidato: cuenta cada uno."""
        with tempfile.TemporaryDirectory(prefix="gb-rb-") as folder:
            root = Path(folder)
            self.geopackage(root / "a.gpkg", "marcas", "tipo", ("talud", "Rampa_1", "eje_vivero"))
            self.geopackage(root / "b.gpkg", "Viales_2", "otro", ("sin nombre",))
            self.geopackage(root / "c.gpkg", "zonas", "rotulo", ("Acceso al embarcadero",))
            self.assertEqual(bank.axis_candidates(bank.bank.files(root), SHAPE), 4)

    def test_a_broken_file_is_not_an_axis_and_the_bank_is_not_written(self) -> None:
        """Un ``.gpkg`` que no es una base de datos no es candidato (no rompe la búsqueda) y la búsqueda no escribe nada en el banco (sin ``-wal`` ni ``-journal``; las fechas, iguales)."""
        with tempfile.TemporaryDirectory(prefix="gb-rb-") as folder:
            root = Path(folder)
            (root / "roto.gpkg").write_bytes(b"esto no es sqlite")
            self.geopackage(root / "bueno.gpkg", "marcas", "tipo", ("rampa",))
            before = {path.name: path.stat().st_mtime_ns for path in root.iterdir()}
            self.assertEqual(bank.axis_candidates(bank.bank.files(root), SHAPE), 1)
            self.assertEqual({path.name: path.stat().st_mtime_ns for path in root.iterdir()}, before)


class FiguresTest(unittest.TestCase):
    """Las cifras de una pista de Geoblender puestas como las de la referencia (RF-017-13, RF-017-15, RF-017-21, RF-017-23)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.outcome = last(road_store.road_compute_steps(axis_job(rd.CORNER_LONG, profile=h1.SHORT), COMMON))

    def test_the_corner_of_ce_017_02_gives_its_figures_in_the_form_of_the_reference(self) -> None:
        """RF-017-13, RF-017-15, RF-017-21: la pista «sobre un eje» de la esquina de 40 m + 40 m con R = 18 m sobre el plano del 4 % da, como ``RoadFigures``: la longitud de 72,2743 m, el radio
        mínimo de 18 m, la pendiente máxima del 4 % (la del terreno: pd = 10 % no actúa), la media del cálculo a mano (el terreno sube 1,6 m en los 40 m que avanza hacia el este, sobre
        72,2743 m) y el desmonte y el terraplén de la **sección y del borde juntos**."""
        found = bank.figures_of(self.outcome.figures)
        self.assertAlmostEqual(found.length_m, CORNER_LENGTH_M, delta=TOL)
        self.assertAlmostEqual(found.min_radius_m, 18.0, delta=TOL)
        self.assertAlmostEqual(found.max_pct, 4.0, delta=1e-6)
        self.assertAlmostEqual(found.mean_pct, 160.0 / CORNER_LENGTH_M, delta=1e-6)
        by_key = {figure.key: figure.value for figure in self.outcome.figures}
        self.assertAlmostEqual(found.cut_m3, by_key["des.road_cut_m3"] + by_key["des.road_edge_cut_m3"], delta=TOL)
        self.assertAlmostEqual(found.fill_m3, by_key["des.road_fill_m3"] + by_key["des.road_edge_fill_m3"], delta=TOL)
        self.assertGreater(found.cut_m3, 1.0)
        self.assertGreater(found.fill_m3, 1.0)

    def test_the_same_figures_are_inside_and_other_ones_are_not(self) -> None:
        """CE-017-10: contra sí misma, la pista no tiene nada fuera de la tolerancia; contra una referencia con otra longitud, otra pendiente media y menos radio, sí (con sus nombres)."""
        found = bank.figures_of(self.outcome.figures)
        self.assertEqual(bank.outside(found, found), [])
        other = bank.RoadFigures(found.length_m * 1.05, found.mean_pct * 0.9, found.max_pct, found.min_radius_m * 2.0, found.cut_m3 * 1.05, found.fill_m3 * 0.8)
        self.assertEqual(bank.outside(found, other), ["longitud", "pendiente media", "radio mínimo", "terraplén"])

    def test_a_road_without_curves_has_no_radius(self) -> None:
        """RF-017-13: sin curvas no existe el radio mínimo (``des.road_radius_min_m`` no está): ``min_radius_m`` es ``None``; sin las cifras del grabado, tampoco hay volúmenes."""
        values = road_values(**{"des.road_radius_min_m": None})
        found = bank.figures_of(provenance.road_figures("Pista recta", "RDW-001", values))
        self.assertIsNone(found.min_radius_m)
        self.assertEqual((found.length_m, found.mean_pct, found.max_pct), (1.0, 1.0, 1.0))
        self.assertEqual((found.cut_m3, found.fill_m3), (2.0, 2.0))

    def test_the_figures_of_another_operation_are_rejected(self) -> None:
        """Sin la longitud o las pendientes la pista no se puede comparar: ``KeyError`` con la cifra que falta (las de «Proponer el trazado…» no traen pendiente media, por ejemplo)."""
        proposal = provenance.propose_figures("Trazado", {"des.road_length_m": 100.0, "des.road_gradient_max_pct": 5.0})
        with self.assertRaisesRegex(KeyError, "des.road_gradient_mean_pct"):
            bank.figures_of(proposal)


if __name__ == "__main__":
    unittest.main()
