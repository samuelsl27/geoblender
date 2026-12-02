# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco de ``tests/banco/b/`` del relleno y el balance de tierras, con datos sintéticos y sin el banco (spec 031, T36 y T55; CE-031-07; HU-031-3; RF-031-09, 11, 15, 16; D-9, D-10; S-7).

``tests/banco/b/test_dump_balance.py`` solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``, con ``GEOBLENDER_BANK_B_DIR``); aquí, en el «verde», se comprueba que se
omite sin la variable (con la orden que la activa) y sin la documentación privada de sus cifras (con su motivo), y **su montaje** con datos **sintéticos e inventados** (las cuentas están hechas a mano en
cada docstring): la tolerancia del déficit de D-9 (± 5 %), la lectura de las cifras y de la forma del fichero privado, la de la referencia (los periodos con su estéril y su K, una cifra por su ruta de
claves, las parejas de capacidad y demanda y las cifras de un texto), la colocación del estéril esponjado por destino con el motor de la 031 (``reserves.balance_terms`` y ``reserves.balance_place``) con su
holgura, su déficit por periodo y su K máximo, y la búsqueda de cada fichero en la carpeta del banco.

Casos sintéticos, a mano, con K = 1,35. **Zona a:** cinco periodos con 8.000, 22.000, 14.000, 36.000 y 20.000 m³ de estéril in situ (10.800, 29.700, 18.900, 48.600 y 27.000 esponjados: 135.000) frente a
un destino único de 141.500 m³: cabe todo, con 6.500 de holgura, y el K máximo es ``141.500/100.000 = 1,415``. **Parejas por periodo** (capacidad y demanda): (30.000, 34.050), (12.000, 12.000),
(50.000, 40.000) y (25.000, 31.000), cada destino abierto solo en su periodo: en el 1 **faltan 4.050 m³**; en el 2 la capacidad cubre justo su demanda y el arrastre sigue (déficit acumulado 4.050); en
el 3 sobran 10.000 y absorben el arrastre (quedan 5.950 sin usar, cerrados); en el 4 **faltan 6.000**. **Zona b:** los mismos cinco periodos (135.000 esponjados) frente al destino de datos (90.000) y al
del texto (60.000), por ese orden: caben, con **15.000 de holgura**; el primero se llena en el periodo 4 (10.800 + 29.700 + 18.900 + 30.600) y el segundo recibe 18.000 + 27.000 = 45.000.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.banco.b import test_dump_balance as bank
from tests.support import bank_figures, docs, resources

REL = 1e-9

SHAPE_TABLE = {
    "zona_a": "Z1", "zona_b": "Z2",
    "resumen": {"zona": "sector", "version": "edicion", "periodos": "tramos", "nombre": "tramo", "esteril": "banco_m3", "esponjado": "montado_m3"},
    "config": {"zona": "sector", "k": "coeficiente", "referencia": "control", "esteril": "banco_m3", "esponjado": "montado_m3"},
    "ficheros": {"resumen": r"(?i)^tabla_tramos\.json$", "config": r"(?i)^opciones_sector\.json$"},
    "valor_a": {"patron_fichero": r"(?i)^medidas_v(\d+)\.json$", "ruta": ["areas", "contorno mayor", {"patron": r"^capa_(\d+)$"}, "sobre_m3"]},
    "parejas": {"patron_fichero": r"(?i)^parejas_v(\d+)\.json$", "clave_zona": "origen", "lista": "elementos", "clave_tipo": "clase", "tipo": "con_destino", "periodo": "paso",
                "grupo": "destino", "capacidad": "cabe_m3", "demanda": "pide_m3", "patron_periodo": r"(?i)tramo\s*(\d+)"},
    "valor_b": {"patron_fichero": r"(?i)^datos_z2_v(\d+)\.json$", "ruta": ["capacidad_m3"]},
    "texto": {"patron_fichero": r"(?i)^apuntes\.md$",
              "expresiones": [r"- caja norte (?P<norte>[\d.]+) m³; caja sur (?P<sur>[\d.]+) m³; ángulo (?P<angulo>\d+)°, tongada (?P<tongada>\d+) m, resalte (?P<resalte>\d+) m",
                              r"- cierre: volumen (?P<volumen>[\d.]+) m³ con exceso de (?P<exceso>[\d.]+) m³ \((?P<exceso_pct>[\d,]+) %\)"]},
    "destinos_b": ["datos", "norte"],
    "iguales_al_valor_b": ["sur"],
    "razones_pct": [["exceso", "volumen", "exceso_pct"]],
    "pendientes": [r"(?i)^piso(\d+)_z1\.tif$", r"(?i)^forma_z2\.tif$"],
}
"""La forma **inventada** del banco sintético."""
SHAPE = bank.Shape.from_mapping(SHAPE_TABLE)
EXPECTED_TABLE = {"k": 1.35, "valor_a_m3": 141500, "esteril_a_esponjado_m3": 135000, "falta_por_periodo_m3": {"1": 4050, "4": 6000}, "valor_b_m3": 90000,
                  "texto_volumenes_m3": {"norte": 60000, "sur": 90000}, "texto_exactos": {"angulo": 28, "exceso_pct": 0.24}, "texto_minimos": {"resalte": 4}, "cabe_b": True, "cabe_a": True}
"""Las cifras **inventadas** del banco sintético."""

SUMMARY_A = {
    "edicion": "v03",
    "sector": "Z1",
    "tramos": [
        {"tramo": "Tramo 1", "banco_m3": 8000.0, "montado_m3": 10800.0},
        {"tramo": "Tramo 2", "banco_m3": 22000.0, "montado_m3": 29700.0},
        {"tramo": "Tramo 3", "banco_m3": 14000.0, "montado_m3": 18900.0},
        {"tramo": "Tramo 4", "banco_m3": 36000.0, "montado_m3": 48600.0},
        {"tramo": "Tramo 5", "banco_m3": 20000.0, "montado_m3": 27000.0},
    ],
}
SUMMARY_B = {**copy.deepcopy(SUMMARY_A), "sector": "Z2"}
CONFIG_A = {"sector": "Z1", "coeficiente": 1.35, "control": {"banco_m3": 100000, "montado_m3": 135000}}
CONFIG_B = {**copy.deepcopy(CONFIG_A), "sector": "Z2"}
MEASURES = {"areas": {"1": {"capa_7": {"sobre_m3": 1}}, "contorno mayor": {"otra": {"sobre_m3": 5}, "capa_2": {"sobre_m3": 99}, "capa_7": {"sobre_m3": 141500}}}}
PAIRS = {"origen": "cuentas_Z1", "elementos": [{"clase": "de_paso", "paso": "Tramo 1"},
                                                {"clase": "con_destino", "paso": "Tramo 1", "destino": {"cabe_m3": 30000, "pide_m3": 34050}},
                                                {"clase": "con_destino", "paso": "Tramo 2", "destino": {"cabe_m3": 12000, "pide_m3": 12000}},
                                                {"clase": "con_destino", "paso": "Tramo 3", "destino": {"cabe_m3": 50000, "pide_m3": 40000}},
                                                {"clase": "con_destino", "paso": "Tramo 4", "destino": {"cabe_m3": 25000, "pide_m3": 31000}}]}
PAIRS_B = {"origen": "cuentas_Z2", "elementos": [{"clase": "con_destino", "paso": "Tramo 1", "destino": {"cabe_m3": 1, "pide_m3": 1}}]}
DATA_B = {"otro_total": 1, "capacidad_m3": 90000.0}
DATA_NAME = "Datos_Z2_v01.json"
TEXT = """# Apuntes inventados

- caja norte 60.000 m³; caja sur 90.000 m³; ángulo 28°, tongada 6 m, resalte 4 m
- cierre: volumen 5.000 m³ con exceso de 12 m³ (0,24 %)
"""


def write(path: Path, content: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path


def build(base: Path) -> Path:
    """Una carpeta de banco sintética con la forma inventada."""
    write(base / "z1" / "opciones_sector.json", CONFIG_A)
    write(base / "z2" / "opciones_sector.json", CONFIG_B)
    write(base / "z1" / "r" / "v02" / "tabla_tramos.json", {**copy.deepcopy(SUMMARY_A), "edicion": "v02", "tramos": SUMMARY_A["tramos"][:2]})
    write(base / "z1" / "r" / "v03" / "tabla_tramos.json", SUMMARY_A)
    write(base / "z2" / "r" / "v03" / "tabla_tramos.json", SUMMARY_B)
    write(base / "z1" / "c" / "Medidas_v01.json", MEASURES)
    write(base / "z1" / "c" / "Parejas_v03.json", PAIRS)
    write(base / "z2" / "c" / "Parejas_v02.json", PAIRS_B)
    write(base / "z2" / "c" / DATA_NAME, DATA_B)
    write(base / "notas" / "apuntes.md", TEXT)
    return base


class SkippedTest(unittest.TestCase):
    """CE-031-07: sin ``GEOBLENDER_BANK_B_DIR`` o sin la documentación privada de sus cifras, la comparación se omite con su motivo."""

    def run_skipped(self, environ: dict[str, str], documentation: bool = True) -> list[str]:
        """Ejecuta la comparación con el entorno ``environ`` y, sin ``documentation``, sin el recurso ``docs``; da los motivos de sus omisiones (ninguna prueba se ejecuta)."""
        suite = unittest.TestLoader().loadTestsFromTestCase(bank.BankBDumpBalanceTest)
        result = unittest.TestResult()
        missing = contextlib.nullcontext() if documentation else mock.patch.object(resources, "is_available", lambda name: False if name == docs.DOCS else True)
        with mock.patch.dict(os.environ, environ, clear=True), missing, contextlib.redirect_stderr(io.StringIO()):
            suite.run(result)
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        self.assertEqual(result.testsRun, 0)
        reasons = [reason for _, reason in result.skipped]
        self.assertTrue(reasons)
        return reasons

    def test_it_is_skipped_without_the_variable_and_says_how_to_run_it(self) -> None:
        """CE-031-07: sin la variable, ninguna prueba se ejecuta y la omisión dice ``OMITIDO: b`` y ``tools/check.py --banco`` (no cuenta como verde)."""
        environ = {key: value for key, value in os.environ.items() if key != bank.ENV}
        for reason in self.run_skipped(environ):
            self.assertIn("OMITIDO: b", reason)
            self.assertIn("tools/check.py --banco", reason)

    def test_it_is_skipped_without_the_private_documentation_and_says_why(self) -> None:
        """CE-031-07 (T55): con la variable pero sin la documentación privada, que es donde están las cifras esperadas, la comparación se omite con su motivo (no cuenta como verde)."""
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            environ = {**os.environ, bank.ENV: base}
            for reason in self.run_skipped(environ, documentation=False):
                self.assertIn("OMITIDO: b", reason)
                self.assertIn("documentación privada", reason)
                self.assertIn("GEOBLENDER_DOCS_DIR", reason)

    def test_the_figures_and_the_shape_are_read_from_the_file(self) -> None:
        """CE-031-07 (T55): las cifras esperadas y la forma salen del fichero (aquí, uno inventado), nunca del código; lo que falta, un número que no es positivo, un periodo que no es un número o una forma
        que no cuadra consigo misma son un error de forma."""
        found = {"criterio": bank.NAME, "esperado": EXPECTED_TABLE, "forma": SHAPE_TABLE}
        with mock.patch.object(resources, "is_available", lambda name: True), mock.patch.object(docs, "read", return_value=json.dumps(found)) as read:
            expected, shape = bank.private_figures()
        self.assertEqual(read.call_args.args[0], bank_figures.relpath("b", "CE-031-07"))
        self.assertEqual((expected.value_a_m3, expected.swollen_a_m3, expected.k, dict(expected.shortfalls), expected.b_fits), (141500.0, 135000.0, 1.35, {1: 4050.0, 4: 6000.0}, True))
        self.assertEqual((shape.zone_a, shape.zone_b, shape.dumps_b), ("Z1", "Z2", ("datos", "norte")))
        for wrong in ({**EXPECTED_TABLE, "k": 0}, {**EXPECTED_TABLE, "falta_por_periodo_m3": {"uno": 5}}, {**EXPECTED_TABLE, "falta_por_periodo_m3": {"1.5": 5}},
                      {**EXPECTED_TABLE, "falta_por_periodo_m3": {"0": 5}}, {**EXPECTED_TABLE, "falta_por_periodo_m3": {"2": 0}}, {**EXPECTED_TABLE, "cabe_b": 1}, {**EXPECTED_TABLE, "cabe_a": 0},
                      {key: value for key, value in EXPECTED_TABLE.items() if key != "valor_a_m3"}, {key: value for key, value in EXPECTED_TABLE.items() if key != "falta_por_periodo_m3"}):
            with self.subTest(), self.assertRaises(bank.BankShapeError):
                bank.Expected.from_mapping(wrong)
        for wrong in ({**SHAPE_TABLE, "zona_a": " "}, {**SHAPE_TABLE, "pendientes": ["^uno$"]}, {**SHAPE_TABLE, "parejas": {**SHAPE_TABLE["parejas"], "patron_periodo": "^tramo$"}}, {**SHAPE_TABLE, "destinos_b": ["otro_grupo"]},
                      {**SHAPE_TABLE, "valor_b": {"patron_fichero": "^sin_grupo$", "ruta": ["capacidad_m3"]}}, {**SHAPE_TABLE, "razones_pct": [["exceso", "nada", "exceso_pct"]]},
                      {**SHAPE_TABLE, "texto": {**SHAPE_TABLE["texto"], "expresiones": ["volumen ("]}}):
            with self.subTest(), self.assertRaises(bank.BankShapeError):
                bank.Shape.from_mapping(wrong)

    @docs.requires_docs
    def test_the_private_file_of_the_bank_has_the_shape_the_comparison_reads(self) -> None:
        """CE-031-07 (T55): el fichero privado de la documentación se lee con la forma que pide la comparación (sus cifras no se miran aquí)."""
        expected, shape = bank.private_figures()
        self.assertTrue(expected.shortfalls)
        self.assertGreaterEqual(min(expected.shortfalls), 1)
        self.assertNotEqual(shape.zone_a, shape.zone_b)


class WholeBankTest(unittest.TestCase):
    """La comparación entera sobre la carpeta sintética, con las cifras y la forma inventadas en lugar de las del fichero privado (CE-031-07)."""

    def run_whole(self, expected: dict[str, object]) -> unittest.TestResult:
        suite = unittest.TestLoader().loadTestsFromTestCase(bank.BankBDumpBalanceTest)
        result = unittest.TestResult()
        figures = (bank.Expected.from_mapping(expected), SHAPE)
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            root = build(Path(base))
            exact = copy.deepcopy(PAIRS)
            exact["elementos"][3]["destino"]["cabe_m3"] = 44050  # el destino del periodo 3 admite justo su demanda y el arrastre (40.000 + 4.050): no cierra nada sin usar
            write(root / "z1" / "c" / "Parejas_v03.json", exact)
            with mock.patch.dict(os.environ, {bank.ENV: str(root)}), mock.patch.object(bank, "private_figures", return_value=figures), contextlib.redirect_stderr(io.StringIO()):
                suite.run(result)
        return result

    def test_the_synthetic_bank_passes_and_the_pending_parts_are_skipped(self) -> None:
        """CE-031-07: con la carpeta sintética, las tres comparaciones pasan y las dos partes pendientes se omiten (no cuentan como verde)."""
        result = self.run_whole(EXPECTED_TABLE)
        self.assertEqual((result.testsRun, result.failures, result.errors), (5, [], []))
        self.assertEqual(len(result.skipped), 2)

    def test_a_reference_where_the_waste_does_not_fit_one_destination_fails_only_that_comparison(self) -> None:
        """CE-031-07, D-9: si la referencia dice que el estéril no cabe en el destino único y aquí cabe, falla solo esa comparación."""
        result = self.run_whole({**EXPECTED_TABLE, "cabe_a": False})
        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.failures), 1, result.failures)
        self.assertIn("test_geoblender_balances_one_destination_against_the_waste", str(result.failures[0][0]))


class FiguresTest(unittest.TestCase):
    """La tolerancia del déficit de D-9."""

    def test_the_tolerances_of_d_9(self) -> None:
        """CE-031-07, D-9: el volumen a ± 0,1 % y el déficit a ± 5 %."""
        self.assertEqual((bank.VOLUME_TOLERANCE, bank.DEFICIT_TOLERANCE), (0.001, 0.05))

    def test_the_deficit_is_compared_relative_and_inclusive(self) -> None:
        """20.000 m³ a ± 5 %: 21.000 y 19.000 pasan, 21.001 y 18.999 no; una referencia que no es positiva no se compara."""
        self.assertTrue(bank.within_deficit(21000.0, 20000.0))
        self.assertTrue(bank.within_deficit(19000.0, 20000.0))
        self.assertFalse(bank.within_deficit(21001.0, 20000.0))
        self.assertFalse(bank.within_deficit(18999.0, 20000.0))
        with self.assertRaises(ValueError):
            bank.within_deficit(1.0, 0.0)


class ReadTest(unittest.TestCase):
    """La lectura de las cifras de la referencia (RF-031-09)."""

    def test_the_periods_of_a_zone_are_read_with_their_waste_and_the_k(self) -> None:
        """Los periodos del resumen de la versión mayor de una zona, en su orden, con su estéril in situ y esponjado; el K de la configuración de la zona; un resumen de otra zona o de otra versión no cuenta."""
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            files = bank.bank.files(build(Path(base)))
            found = bank.periods_of(files, SHAPE.zone_a, SHAPE)
            self.assertEqual([(item.name, item.waste_m3, item.swollen_m3) for item in found.periods],
                             [("Tramo 1", 8000.0, 10800.0), ("Tramo 2", 22000.0, 29700.0), ("Tramo 3", 14000.0, 18900.0), ("Tramo 4", 36000.0, 48600.0), ("Tramo 5", 20000.0, 27000.0)])
            self.assertEqual((found.version, found.k), (3, 1.35))
            self.assertEqual(found.waste_m3, 100000.0)
            self.assertEqual(found.swollen_m3, 135000.0)
            self.assertEqual((found.reference_waste_m3, found.reference_swollen_m3), (100000.0, 135000.0))
            self.assertEqual(len(bank.periods_of(files, SHAPE.zone_b, SHAPE).periods), 5)

    def test_a_zone_without_summary_is_not_in_the_bank_and_a_listing_that_is_not_one_is_a_shape_error(self) -> None:
        """Sin resumen de la zona, el banco no lo trae (se omite con su motivo); con un estéril negativo, un K que no es un número o un estéril esponjado que no es el estéril por el K, el banco no tiene la forma."""
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            root = Path(base)
            write(root / "a" / "tabla_tramos.json", {"sector": "Z9", "edicion": "v01", "tramos": []})
            with self.assertRaises(bank.NotInBank):
                bank.periods_of(bank.bank.files(root), SHAPE.zone_a, SHAPE)
        cases = (("tramos", 1, "montado_m3", 31000.0, "esponjado"), ("tramos", 0, "banco_m3", -1.0, "banco_m3"))
        for rows, index, key, value, message in cases:
            with self.subTest(clave=key), tempfile.TemporaryDirectory(prefix="gbp-") as base:
                root = build(Path(base))
                changed = copy.deepcopy(SUMMARY_A)
                changed[rows][index][key] = value
                write(root / "z1" / "r" / "v03" / "tabla_tramos.json", changed)
                with self.assertRaisesRegex(bank.BankShapeError, message):
                    bank.periods_of(bank.bank.files(root), SHAPE.zone_a, SHAPE)
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            root = build(Path(base))
            write(root / "z1" / "opciones_sector.json", {**CONFIG_A, "coeficiente": "mucho"})
            with self.assertRaisesRegex(bank.BankShapeError, "coeficiente"):
                bank.periods_of(bank.bank.files(root), SHAPE.zone_a, SHAPE)

    def test_a_value_is_read_by_its_path_taking_the_latest_version_of_the_pattern(self) -> None:
        """La cifra de una ruta de claves, con un paso que es un patrón (manda la versión mayor: 141.500, no la de ``capa_2`` ni la de otro contorno); sin la ruta, el banco no la trae."""
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            files = bank.bank.files(build(Path(base)))
            self.assertEqual(bank.value_of(files, SHAPE.value_a, "valor"), 141500.0)
        for content in ({"areas": {"1": {}}}, {"areas": {"contorno mayor": {"otra": 1}}}):
            with self.subTest(), tempfile.TemporaryDirectory(prefix="gbp-") as base:
                root = build(Path(base))
                write(root / "z1" / "c" / "Medidas_v01.json", content)
                with self.assertRaises(bank.NotInBank):
                    bank.value_of(bank.bank.files(root), SHAPE.value_a, "valor")

    def test_the_pairs_per_period_are_read_with_their_capacity_and_their_demand(self) -> None:
        """Las parejas de la zona a (las de su fichero y su tipo), en el orden de los periodos, con lo que falta en cada una; las de la otra zona no cuentan."""
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            found = bank.period_dumps(bank.bank.files(build(Path(base))), SHAPE)
            self.assertEqual([(item.period, item.capacity_m3, item.demand_m3) for item in found],
                             [("Periodo 1", 30000.0, 34050.0), ("Periodo 2", 12000.0, 12000.0), ("Periodo 3", 50000.0, 40000.0), ("Periodo 4", 25000.0, 31000.0)])
            self.assertEqual([item.shortfall_m3 for item in found], [4050.0, 0.0, 0.0, 6000.0])
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            root = build(Path(base))
            unnamed = copy.deepcopy(PAIRS)
            unnamed["elementos"][1]["paso"] = "el 1"
            write(root / "z1" / "c" / "Parejas_v03.json", unnamed)
            with self.assertRaisesRegex(bank.BankShapeError, "periodo"):
                bank.period_dumps(bank.bank.files(root), SHAPE)

    def test_the_data_value_and_the_figures_of_the_text_are_read(self) -> None:
        """El valor de datos de la zona b (90.000) y las cifras del texto por sus grupos (60.000 y 90.000, 28°, 6 y 4 m; 5.000, 12 y 0,24 %), con los puntos como miles y la coma como decimal."""
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            files = bank.bank.files(build(Path(base)))
            self.assertEqual(bank.value_of(files, SHAPE.value_b, "valor"), 90000.0)
            found = bank.text_figures(bank.text_of(files, SHAPE), SHAPE)
            self.assertEqual(found, {"norte": 60000.0, "sur": 90000.0, "angulo": 28.0, "tongada": 6.0, "resalte": 4.0, "volumen": 5000.0, "exceso": 12.0, "exceso_pct": 0.24})
            dumps = bank.dumps_of_zone_b(90000.0, found, ("p1",), SHAPE)
            self.assertEqual([(item.name, item.capacity_m3) for item in dumps], [(bank.DATA_DUMP, 90000.0), (f"{bank.TEXT_DUMP} 2", 60000.0)])

    def test_a_text_that_does_not_say_it_is_not_in_the_bank_and_two_different_ones_are_a_shape_error(self) -> None:
        """Sin lo de una expresión, el texto no la trae (se omite con su motivo); con dos líneas distintas, no se sabe cuál es (error de forma)."""
        with self.assertRaises(bank.NotInBank):
            bank.text_figures("# nada\n", SHAPE)
        with self.assertRaises(bank.NotInBank):
            bank.text_figures(TEXT.split("- cierre")[0], SHAPE)
        with self.assertRaises(bank.BankShapeError):
            bank.text_figures(TEXT + "- cierre: volumen 5.100 m³ con exceso de 12 m³ (0,24 %)\n", SHAPE)

    def test_a_missing_file_is_not_in_the_bank_and_two_different_ones_are_a_shape_error(self) -> None:
        """Sin el fichero, el banco no lo trae (se omite con su motivo); con dos distintos, no se sabe cuál es (error de forma); un JSON que no se puede leer no dice su nombre."""
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            root = Path(base)
            write(root / "x" / "otro.json", {})
            with self.assertRaises(bank.NotInBank):
                bank.value_of(bank.bank.files(root), SHAPE.value_b, "valor")
            with self.assertRaises(bank.NotInBank):
                bank.text_of(bank.bank.files(root), SHAPE)
            write(root / "a" / DATA_NAME, DATA_B)
            write(root / "b" / DATA_NAME, {**DATA_B, "capacidad_m3": 1.0})
            with self.assertRaisesRegex(bank.BankShapeError, "distintas"):
                bank.value_of(bank.bank.files(root), SHAPE.value_b, "valor")
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            path = write(Path(base) / DATA_NAME, "[1]")
            with self.assertRaises(bank.BankShapeError) as error:
                bank.read_json(path)
            self.assertNotIn("Datos_Z2", str(error.exception))
            path.write_text("no es json", encoding="utf-8")
            with self.assertRaises(bank.BankShapeError):
                bank.read_json(path)


class ComputeTest(unittest.TestCase):
    """La colocación del estéril esponjado por destino con el motor de la 031 (RF-031-09, 11, 15, 16; CE-031-07)."""

    PERIODS = ("p1", "p2", "p3", "p4", "p5")
    WASTE = (8000.0, 22000.0, 14000.0, 36000.0, 20000.0)

    def test_the_waste_that_does_not_fit_one_destination_is_a_deficit_in_the_last_period(self) -> None:
        """K = 1,35: 10.800 + 29.700 + 18.900 + 48.600 = 108.000 colocados en los cuatro primeros periodos y, en el quinto, 12.000 de los 27.000 (cabe hasta 120.000): **déficit de 15.000 m³** y sin holgura;
        el K máximo es ``120.000/100.000 = 1,2``; el aviso sale solo en el quinto periodo."""
        found = bank.compute(self.PERIODS, self.WASTE, 1.35, [bank.Dump("uno", 120000.0, self.PERIODS)])
        self.assertAlmostEqual(found.placed_m3, 120000.0, delta=REL * 120000.0)
        self.assertAlmostEqual(found.demand_m3, 135000.0, delta=REL * 135000.0)
        self.assertAlmostEqual(found.deficit_m3, 15000.0, delta=1e-6)
        self.assertEqual(found.slack_m3, 0.0)
        self.assertAlmostEqual(found.kmax, 1.2, delta=1e-9)
        self.assertEqual([(period, round(value, 6)) for period, value in found.deficits], [("p5", 15000.0)])
        self.assertEqual(found.stranded_m3, 0.0)

    def test_the_waste_that_fits_leaves_a_slack_and_fills_by_priority(self) -> None:
        """Con el destino A (90.000) antes que el B (60.000): A recibe 10.800 + 29.700 + 18.900 + 30.600 = 90.000 (llena en el periodo 4) y B, 18.000 + 27.000 = 45.000; holgura de
        ``150.000 − 135.000 = 15.000`` m³, sin déficit; el K máximo es ``150.000/100.000 = 1,5``."""
        found = bank.compute(self.PERIODS, self.WASTE, 1.35, [bank.Dump("A", 90000.0, self.PERIODS), bank.Dump("B", 60000.0, self.PERIODS)])
        self.assertEqual([(name, round(value, 6)) for name, value in found.by_dump], [("A", 90000.0), ("B", 45000.0)])
        self.assertAlmostEqual(found.slack_m3, 15000.0, delta=1e-6)
        self.assertEqual((found.deficit_m3, found.deficits, found.stranded_m3), (0.0, (), 0.0))
        self.assertAlmostEqual(found.kmax, 1.5, delta=1e-9)
        self.assertAlmostEqual(found.capacity_m3, 150000.0, delta=1e-6)

    def test_a_destination_of_one_period_warns_where_it_misses_and_a_later_one_absorbs_the_carry(self) -> None:
        """Las parejas del módulo: en el periodo 1 faltan 4.050 m³ (aviso en el 1 y en el 2, que no sobra nada); el 3 absorbe el arrastre y cierra 5.950 sin usar; en el 4 faltan 6.000 (aviso y déficit
        final)."""
        pairs = [bank.PeriodDump("a", 30000.0, 34050.0), bank.PeriodDump("b", 12000.0, 12000.0), bank.PeriodDump("c", 50000.0, 40000.0), bank.PeriodDump("d", 25000.0, 31000.0)]
        found = bank.compute_period_dumps(pairs, 1.35)
        self.assertEqual([(period, round(value, 6)) for period, value in found.deficits], [("p1", 4050.0), ("p2", 4050.0), ("p4", 6000.0)])
        self.assertAlmostEqual(found.deficit_m3, 6000.0, delta=1e-6)
        self.assertAlmostEqual(found.stranded_m3, 5950.0, delta=1e-6)
        self.assertEqual([(name, round(value, 6)) for name, value in found.by_dump], [("a", 30000.0), ("b", 12000.0), ("c", 44050.0), ("d", 25000.0)])
        self.assertAlmostEqual(found.demand_m3, 117050.0, delta=1e-6)
        # Hasta el tercer periodo: el destino posterior absorbe el arrastre (40.000 + 4.050 = 44.050 de 50.000), sin déficit al final y con 5.950 de holgura.
        absorbed = bank.compute_period_dumps(pairs[:3], 1.35)
        self.assertEqual([(period, round(value, 6)) for period, value in absorbed.deficits], [("p1", 4050.0), ("p2", 4050.0)])
        self.assertAlmostEqual(absorbed.deficit_m3, 0.0, delta=1e-6)
        self.assertAlmostEqual(absorbed.slack_m3, 5950.0, delta=1e-6)
        self.assertEqual([(name, round(value, 6)) for name, value in absorbed.by_dump], [("a", 30000.0), ("b", 12000.0), ("c", 44050.0)])
        self.assertAlmostEqual(absorbed.demand_m3, 86050.0, delta=1e-6)

    def test_a_k_without_value_is_an_error_and_the_inputs_are_not_changed(self) -> None:
        """Un K que no es un número positivo no se admite (nunca se supone) y dos cálculos iguales dan los mismos bits."""
        for value in (0.0, -1.0, float("nan"), True):
            with self.assertRaises(ValueError):
                bank.compute(self.PERIODS, self.WASTE, value, [bank.Dump("uno", 1.0, self.PERIODS)])  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            bank.compute(self.PERIODS, self.WASTE[:3], 1.35, [bank.Dump("uno", 1.0, self.PERIODS)])
        first = bank.compute(self.PERIODS, self.WASTE, 1.35, [bank.Dump("uno", 120000.0, self.PERIODS)])
        second = bank.compute(self.PERIODS, self.WASTE, 1.35, [bank.Dump("uno", 120000.0, self.PERIODS)])
        self.assertEqual((first.placed_m3, first.deficit_m3, first.kmax, first.deficits), (second.placed_m3, second.deficit_m3, second.kmax, second.deficits))


if __name__ == "__main__":
    unittest.main()
