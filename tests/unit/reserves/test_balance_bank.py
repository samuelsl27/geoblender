# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco del relleno y el balance de tierras, con datos sintéticos y sin el banco (spec 031, T35 y T55; CE-031-06; HU-031-4; RF-031-09, 11, 12, 15; D-9; S-7).

``tests/banco/a/test_dump_balance.py`` solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``). Aquí, en el «verde», se comprueba que se omite sin la variable (con la
orden que la activa) y sin la documentación privada de sus cifras (con su motivo), y **su montaje** con datos **sintéticos e inventados** (ni sus cifras ni sus claves son las de un proyecto; las cuentas
están hechas a mano en cada docstring): las tolerancias de D-9 (volumen ± 0,1 %, balance ± 1.000 m³), la lectura de las cifras y de la forma del fichero privado, la de la referencia (los volúmenes por
unidad y fase, las partidas del relleno, el estéril, el excedente y el K), la colocación del estéril esponjado por prioridad con el motor de la 031 (``reserves.balance_terms`` y ``reserves.balance_place``)
con su holgura, su déficit y su K máximo, la búsqueda del fichero en la carpeta del banco (la versión vigente) y lo que hace falta para comprobar las zonas que no se rellenan (la rejilla de celdas
cuadradas que pide el destino, y lo que mide un ráster de relleno sobre una máscara).

Casos sintéticos, a mano. **Un plan de tres fases** (las unidades «Alfa» y «Beta» son estériles; la «Gamma», útil: no cuenta) con K = 1,5: la fase 1 trae 60.000 + 40.000 = 100.000 m³ in situ (150.000
esponjados), la 2, 50.000 (75.000) y la 3, 10.000 (15.000); el excedente declarado, 2.000 m³; **tres partidas de relleno** de 120.000, 30.000 y 100.000 m³ (250.000 en total, con prioridades 1, 2 y 3 en el
orden del fichero). Se coloca: fase 1, 150.000 (la 1.ª, 120.000; la 2.ª, 30.000); fase 2, 75.000 (la 3.ª); fase 3, 15.000 + 2.000 = 17.000 (la 3.ª): la 3.ª llega a 92.000 de 100.000 y queda una **holgura
de 8.000 m³** (160.000 de estéril in situ × 1,5 + 2.000 = 242.000 colocable frente a 250.000); K máximo ``(250.000 − 2.000)/160.000 = 1,55``. Con K = 2: 200.000 + 100.000 + 22.000 = 322.000 frente a
250.000: **déficit de 72.000 m³** (50.000 al acabar la fase 2 y 72.000 con la 3).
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

import numpy as np

from tests.banco.a import test_dump_balance as bank
from tests.support import bank_figures, docs, resources

REL = 1e-9

SHAPE_TABLE = {"unidades_utiles": ["Gamma"], "patron_fase": r"^etapa_(\d+)", "clave_volumenes": "por_unidad", "clave_rellenos": "destinos", "no_son_partidas": ["aparte", "suma"], "clave_balance": "cierre",
               "clave_esteril": "in_situ", "clave_demanda": "a_cubrir", "clave_excedente": "sobrante", "clave_k": "k_usado", "clave_k_necesario": "k_justo", "clave_con_k": "con_k", "clave_diferencia": "falta",
               "ficheros": {"cubicacion": r"(?i)^medicion_\d+\.json$", "lamina": r"(?i)agua_libre\.tif$", "relleno": r"(?i)^tapado_\d+\.tif$"}}
"""La forma **inventada** de la referencia sintética."""
SHAPE = bank.Shape.from_mapping(SHAPE_TABLE)

TABLE = {
    "etapa_1_inicio": {"total": 600000, "por_unidad": {"Alfa": 60000, "Beta": 40000, "Gamma": 500000}, "otro_dato": 1},
    "etapa_2_centro": {"total": 150000, "por_unidad": {"Alfa": 0, "Beta": 50000, "Gamma": 100000}},
    "etapa_3_final": {
        "sin_volumenes": {"corte": 5000, "relleno": 7000, "k": 1.5},
        "grupo_x": {"total": 10005, "por_unidad": {"Alfa": 10000, "Beta": 0, "Gamma": 5}},
        "grupo_y": {"total": 0, "por_unidad": {"Alfa": 0, "Beta": 0, "Gamma": 0}},
    },
    "destinos": {"primero": 120000, "segundo": 30000, "tercero": 100000, "aparte": 7000, "suma": 250000},
    "cierre": {"in_situ": 160000, "a_cubrir": 250000, "sobrante": 2000, "k_justo": 1.55, "k_usado": 1.5, "con_k": {"colocable": 242000, "falta": 8000}},
}


def table(**changes: object) -> dict[str, object]:
    """Una copia profunda de la tabla sintética con ``changes`` encima (una clave dentro de otra, con un punto: ``cierre.k_usado``)."""
    found = copy.deepcopy(TABLE)
    for path, value in changes.items():
        keys = path.split(".")
        item = found
        for key in keys[:-1]:
            item = item[key]  # type: ignore[index]
        if value is bank.DELETE:
            del item[keys[-1]]  # type: ignore[attr-defined]
        else:
            item[keys[-1]] = value  # type: ignore[index]
    return found


class SkippedTest(unittest.TestCase):
    """CE-031-06: sin ``GEOBLENDER_BANK_A_DIR`` o sin la documentación privada de sus cifras, la comparación se omite con su motivo."""

    def run_skipped(self, environ: dict[str, str], documentation: bool = True) -> list[str]:
        """Ejecuta la comparación con el entorno ``environ`` y, sin ``documentation``, sin el recurso ``docs``; da los motivos de sus omisiones (ninguna prueba se ejecuta)."""
        suite = unittest.TestLoader().loadTestsFromTestCase(bank.DumpBalanceBankTest)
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
        """CE-031-06: sin la variable, ninguna prueba se ejecuta y la omisión dice ``OMITIDO: a`` y ``tools/check.py --banco`` (no cuenta como verde)."""
        environ = {key: value for key, value in os.environ.items() if key != bank.bank.ENV}
        for reason in self.run_skipped(environ):
            self.assertIn("OMITIDO: a", reason)
            self.assertIn("tools/check.py --banco", reason)

    def test_it_is_skipped_without_the_private_documentation_and_says_why(self) -> None:
        """CE-031-06 (T55): con la variable pero sin la documentación privada, que es donde están las cifras esperadas, la comparación se omite con su motivo (no cuenta como verde)."""
        with tempfile.TemporaryDirectory(prefix="gbs-") as base:
            environ = {**os.environ, bank.bank.ENV: base}
            for reason in self.run_skipped(environ, documentation=False):
                self.assertIn("OMITIDO: a", reason)
                self.assertIn("documentación privada", reason)
                self.assertIn("GEOBLENDER_DOCS_DIR", reason)

    def test_without_the_file_of_the_figures_it_is_skipped_too_and_a_wrong_one_is_a_shape_error(self) -> None:
        """CE-031-06 (T55): con la documentación pero sin el fichero del banco se omite con su motivo; un fichero que no es JSON o es de otro criterio es un error de forma."""
        with mock.patch.object(resources, "is_available", lambda name: True), mock.patch.object(docs, "read", side_effect=FileNotFoundError("no está")):
            with self.assertRaisesRegex(unittest.SkipTest, "OMITIDO: a.*no tiene el fichero"):
                bank.private_figures()
        for text in ("no es json", json.dumps({"criterio": "CE-000-00", "esperado": {}, "forma": {}}), json.dumps({"criterio": bank.NAME, "esperado": {}})):
            with self.subTest(texto=text[:20]), mock.patch.object(resources, "is_available", lambda name: True), mock.patch.object(docs, "read", return_value=text):
                with self.assertRaises(bank.BankShapeError):
                    bank.private_figures()

    def test_the_figures_and_the_shape_are_read_from_the_file(self) -> None:
        """CE-031-06 (T55): las cifras esperadas y la forma salen del fichero (aquí, uno inventado), nunca del código; una cifra que falta o no es positiva es un error de forma."""
        found = {"criterio": bank.NAME, "esperado": {"relleno_m3": 250000, "balance_m3": 8000, "k": 1.5}, "forma": SHAPE_TABLE}
        with mock.patch.object(resources, "is_available", lambda name: True), mock.patch.object(docs, "read", return_value=json.dumps(found)) as read:
            expected, shape = bank.private_figures()
        self.assertEqual(read.call_args.args[0], bank_figures.relpath("a", "CE-031-06"))
        self.assertEqual((expected.fill_m3, expected.balance_m3, expected.k), (250000.0, 8000.0, 1.5))
        self.assertEqual((shape.useful_units, shape.fills_key), (("Gamma",), "destinos"))
        for wrong in ({"relleno_m3": 250000, "balance_m3": 8000}, {"relleno_m3": 0, "balance_m3": 8000, "k": 1.5}, {"relleno_m3": "mucho", "balance_m3": 8000, "k": 1.5}):
            with self.subTest(esperado=wrong), self.assertRaises(bank.BankShapeError):
                bank.Expected.from_mapping(wrong)
        for wrong in ({**SHAPE_TABLE, "clave_k": ""}, {**SHAPE_TABLE, "patron_fase": "^etapa_"}, {**SHAPE_TABLE, "unidades_utiles": []}):
            with self.subTest(), self.assertRaises(bank.BankShapeError):
                bank.Shape.from_mapping(wrong)

    @docs.requires_docs
    def test_the_private_file_of_the_bank_has_the_shape_the_comparison_reads(self) -> None:
        """CE-031-06 (T55): el fichero privado de la documentación se lee con la forma que pide la comparación (sus cifras no se miran aquí)."""
        expected, shape = bank.private_figures()
        self.assertGreater(expected.fill_m3, expected.balance_m3)
        self.assertGreater(expected.k, 1.0)
        self.assertTrue(shape.useful_units and shape.not_partidas)


class ToleranceTest(unittest.TestCase):
    """D-9: el volumen a ± 0,1 % y el balance a ± 1.000 m³ de CE-031-06."""

    def test_the_tolerances_of_d_9(self) -> None:
        """CE-031-06, D-9: el volumen a ± 0,1 % y el balance a ± 1.000 m³."""
        self.assertEqual((bank.VOLUME_TOLERANCE, bank.BALANCE_TOLERANCE_M3), (0.001, 1000.0))

    def test_the_volume_is_compared_relative_and_inclusive(self) -> None:
        """Un volumen a +0,1 % exacto pasa y a +0,11 % no; el signo no importa; una referencia que no es positiva no se compara."""
        wanted = 1_000_000.0
        self.assertTrue(bank.within_volume(wanted * 1.001, wanted))
        self.assertTrue(bank.within_volume(wanted * 0.999, wanted))
        self.assertFalse(bank.within_volume(wanted * 1.0011, wanted))
        self.assertFalse(bank.within_volume(wanted * 0.9989, wanted))
        self.assertAlmostEqual(bank.relative(999_750.0, wanted), -250.0 / 1_000_000.0, places=12)
        with self.assertRaises(ValueError):
            bank.relative(1.0, 0.0)

    def test_the_balance_is_compared_in_cubic_metres_and_inclusive(self) -> None:
        """500 m³ a ± 1.000: 1.500 y −500 pasan, 1.501 y −501 no."""
        self.assertTrue(bank.within_balance(1500.0, 500.0))
        self.assertTrue(bank.within_balance(-500.0, 500.0))
        self.assertFalse(bank.within_balance(1500.5, 500.0))
        self.assertFalse(bank.within_balance(-501.0, 500.0))


class ReferenceTest(unittest.TestCase):
    """La lectura de las cifras de la referencia (RF-031-09)."""

    def test_the_volumes_by_unit_and_phase_the_partidas_and_the_figures_are_read(self) -> None:
        """Las fases en su orden (``p1``, ``p2``, ``p3``); la unidad útil no está entre los estériles; los volúmenes de una fase suman los de todos los grupos de la fase (la 3 tiene dos); las
        partidas son las del relleno salvo las que la forma dice que no lo son; el estéril, el excedente, K y el balance de la referencia."""
        found = bank.reference_of(TABLE, SHAPE)
        self.assertEqual([item.period for item in found.phases], ["p1", "p2", "p3"])
        self.assertEqual([dict(item.units) for item in found.phases], [{"Alfa": 60000.0, "Beta": 40000.0}, {"Alfa": 0.0, "Beta": 50000.0}, {"Alfa": 10000.0, "Beta": 0.0}])
        self.assertEqual([(item.name, item.volume_m3) for item in found.partidas], [("primero", 120000.0), ("segundo", 30000.0), ("tercero", 100000.0)])
        self.assertEqual((found.sterile_m3, found.demand_m3, found.surplus_m3, found.k, found.difference_m3), (160000.0, 250000.0, 2000.0, 1.5, 8000.0))
        self.assertEqual((found.listed_sterile_m3, found.partidas_m3), (160000.0, 250000.0))

    def test_the_waste_of_a_phase_with_two_groups_adds_up(self) -> None:
        """Una fase con dos grupos de volúmenes suma unidad a unidad."""
        changed = table(**{"etapa_3_final.grupo_y.por_unidad": {"Alfa": 5.0, "Beta": 7.0, "Gamma": 9.0}})
        third = bank.reference_of(changed, SHAPE).phases[2]
        self.assertEqual(dict(third.units), {"Alfa": 10005.0, "Beta": 7.0})

    def test_what_is_missing_or_is_not_a_number_is_a_shape_error(self) -> None:
        """Sin el balance, sin las partidas, con un K que no es un número, un volumen negativo o una fase sin volúmenes, el banco no tiene la forma esperada (se dice, no se supone)."""
        with self.assertRaisesRegex(bank.BankShapeError, "cierre"):
            bank.reference_of(table(cierre=bank.DELETE), SHAPE)
        with self.assertRaisesRegex(bank.BankShapeError, "destinos"):
            bank.reference_of(table(destinos=bank.DELETE), SHAPE)
        with self.assertRaisesRegex(bank.BankShapeError, "k_usado"):
            bank.reference_of(table(**{"cierre.k_usado": "mucho"}), SHAPE)
        with self.assertRaisesRegex(bank.BankShapeError, "a_cubrir"):
            bank.reference_of(table(**{"cierre.a_cubrir": True}), SHAPE)
        with self.assertRaisesRegex(bank.BankShapeError, "Beta"):
            bank.reference_of(table(**{"etapa_2_centro.por_unidad": {"Beta": -1.0, "Gamma": 1.0}}), SHAPE)
        with self.assertRaisesRegex(bank.BankShapeError, "volúmenes"):
            bank.reference_of(table(etapa_2_centro={"total": 1}), SHAPE)
        with self.assertRaisesRegex(bank.BankShapeError, "partidas"):
            bank.reference_of(table(destinos={"suma": 1.0}), SHAPE)
        with self.assertRaisesRegex(bank.BankShapeError, "fases"):
            bank.reference_of({key: value for key, value in TABLE.items() if not key.startswith("etapa_")}, SHAPE)

    def test_a_listing_that_does_not_add_up_is_visible_and_not_hidden(self) -> None:
        """Si el estéril que da el banco no es la suma de sus unidades, o las partidas no suman el relleno a cubrir, la lectura las da tal cual y es la comparación la que lo dice (no se corrige)."""
        found = bank.reference_of(table(**{"cierre.in_situ": 150000, "destinos.primero": 119000}), SHAPE)
        self.assertEqual((found.sterile_m3, found.listed_sterile_m3), (150000.0, 160000.0))
        self.assertEqual((found.demand_m3, found.partidas_m3), (250000.0, 249000.0))


class ComputeTest(unittest.TestCase):
    """La colocación del estéril esponjado por prioridad con el motor de la 031 (RF-031-09, 11, 12, 15; CE-031-06)."""

    def test_the_waste_fills_the_first_priority_first_and_leaves_a_slack(self) -> None:
        """K = 1,5 de la referencia sintética: 150.000 + 75.000 + 15.000 + 2.000 = 242.000 m³ colocados (120.000 + 30.000 + 92.000); holgura de 8.000 = 250.000 − 242.000, que es lo que da la referencia; la
        3.ª queda con 8.000 libres y las dos primeras llenas; el K máximo es ``(250.000 − 2.000)/160.000 = 1,55`` (su K necesario) y no hay déficit ni capacidad cerrada sin usar."""
        found = bank.compute(bank.reference_of(TABLE, SHAPE))
        self.assertAlmostEqual(found.placed_m3, 242000.0, delta=REL * 242000.0)
        self.assertAlmostEqual(found.slack_m3, 8000.0, delta=REL * 8000.0)
        self.assertAlmostEqual(found.capacity_m3, 250000.0, delta=REL * 250000.0)
        self.assertAlmostEqual(found.kmax, 1.55, delta=1e-9)
        self.assertEqual(found.deficit_m3, 0.0)
        self.assertEqual(found.stranded_m3, 0.0)
        by_dump = dict(found.by_dump)
        self.assertEqual(list(by_dump), ["primero", "segundo", "tercero"])
        self.assertAlmostEqual(by_dump["primero"], 120000.0, delta=1e-6)
        self.assertAlmostEqual(by_dump["segundo"], 30000.0, delta=1e-6)
        self.assertAlmostEqual(by_dump["tercero"], 92000.0, delta=1e-6)
        self.assertEqual([item.code for item in found.table.findings if item.severity == "warning"], [])

    def test_the_priority_is_the_order_of_the_file_and_nothing_goes_to_a_later_one_before_an_earlier_is_full(self) -> None:
        """Con una sola fase de 100.000 m³ in situ a K = 1,5 (150.000): la 1.ª partida (120.000) se llena y la 2.ª recibe 30.000, la 3.ª, nada: ninguna recibe antes de que la anterior esté llena."""
        changed = table(**{"etapa_2_centro.por_unidad": {"Alfa": 0, "Beta": 0, "Gamma": 0}, "etapa_3_final.grupo_x.por_unidad": {"Alfa": 0, "Beta": 0, "Gamma": 0}})
        found = bank.compute(bank.reference_of(changed, SHAPE), surplus_m3=0.0)
        self.assertEqual(dict(found.by_dump), {"primero": 120000.0, "segundo": 30000.0, "tercero": 0.0})

    def test_a_k_that_leaves_waste_without_room_is_a_deficit_and_it_is_not_hidden(self) -> None:
        """K = 2: 200.000 en la fase 1 (la 3.ª recibe 50.000), 100.000 en la 2 (caben 50.000: déficit de 50.000) y 20.000 + 2.000 + 50.000 de arrastre en la 3 (caben 50.000 más: **déficit de 72.000**); el
        aviso de déficit sale y la holgura es 0; el K máximo sigue siendo 1,55 (el que cabe)."""
        found = bank.compute(bank.reference_of(TABLE, SHAPE), k=2.0)
        self.assertAlmostEqual(found.deficit_m3, 72000.0, delta=REL * 72000.0)
        self.assertEqual(found.slack_m3, 0.0)
        self.assertAlmostEqual(found.placed_m3, 250000.0, delta=REL * 250000.0)
        self.assertAlmostEqual(found.kmax, 1.55, delta=1e-9)
        self.assertIn("res.balance_deficit", [item.code for item in found.table.findings])
        self.assertAlmostEqual(found.table.row("p2", cumulative=True).deficit_m3, 50000.0, delta=1e-6)

    def test_the_k_of_the_bank_is_not_assumed_and_a_k_without_value_is_an_error(self) -> None:
        """El K lo da el banco o quien llama; un K que no es un número positivo no se admite (nunca se supone)."""
        with self.assertRaises(ValueError):
            bank.compute(bank.reference_of(TABLE, SHAPE), k=0.0)
        with self.assertRaises(ValueError):
            bank.compute(bank.reference_of(table(**{"cierre.k_usado": -1.0}), SHAPE))

    def test_the_inputs_are_not_changed(self) -> None:
        """Las entradas solo se leen: la tabla leída no cambia al calcular, y dos cálculos iguales dan los mismos bits."""
        before = json.dumps(TABLE, sort_keys=True)
        reference = bank.reference_of(TABLE, SHAPE)
        first = bank.compute(reference)
        second = bank.compute(reference)
        self.assertEqual(json.dumps(TABLE, sort_keys=True), before)
        self.assertEqual((first.placed_m3, first.slack_m3, first.kmax, first.by_dump), (second.placed_m3, second.slack_m3, second.kmax, second.by_dump))

    def test_figures_that_do_not_add_up_to_a_round_number_stay_within_the_tolerances(self) -> None:
        """CE-031-06, D-9: con cifras que no cierran redondas —800.000 m³ in situ (500.000, 250.000 y 50.000), K = 1,25, excedente de 5.000 y partidas de 400.000, 100.000 y 505.400— se colocan
        ``800.000 × 1,25 + 5.000 = 1.005.000`` m³, a −0,040 % de las partidas (± 0,1 %); la holgura es ``1.005.400 − 1.005.000 = 400`` m³ (a ± 1.000 de 400) y el K máximo
        ``(1.005.400 − 5.000)/800.000 = 1,2505``."""
        zero = {"Alfa": 0, "Gamma": 1}
        big = table(**{"etapa_1_inicio.por_unidad": {**zero, "Beta": 500_000}, "etapa_2_centro.por_unidad": {**zero, "Beta": 250_000}, "etapa_3_final.grupo_x.por_unidad": {**zero, "Beta": 50_000},
                       "destinos": {"primero": 400_000, "segundo": 100_000, "tercero": 505_400, "aparte": 7_000, "suma": 1_005_400},
                       "cierre": {"in_situ": 800_000, "a_cubrir": 1_005_400, "sobrante": 5_000, "k_usado": 1.25, "con_k": {"colocable": 1_005_000, "falta": 400}}})
        reference = bank.reference_of(big, SHAPE)
        self.assertEqual(reference.listed_sterile_m3, 800_000.0)
        found = bank.compute(reference)
        self.assertAlmostEqual(found.placed_m3, 1_005_000.0, delta=1e-6 * 1_005_000.0)
        self.assertTrue(bank.within_volume(found.placed_m3, 1_005_400.0))
        self.assertAlmostEqual(bank.relative(found.placed_m3, 1_005_400.0), -400.0 / 1_005_400.0, places=9)
        self.assertAlmostEqual(found.slack_m3, 400.0, delta=1e-3)
        self.assertTrue(bank.within_balance(found.slack_m3, 400.0))
        self.assertAlmostEqual(found.kmax, 1.2505, delta=2e-7)


class FolderTest(unittest.TestCase):
    """La búsqueda del fichero de la referencia en la carpeta del banco (la versión vigente) sin suponer su forma."""

    @staticmethod
    def build(base: Path, *, version: str = "V03_prueba_VIGENTE", name: str = "Medicion_03.json", content: object = None) -> Path:
        folder = Path(base, "Planos", version, "modelos")
        folder.mkdir(parents=True)
        path = folder / name
        path.write_text(json.dumps(TABLE if content is None else content), encoding="utf-8")
        return path

    def test_the_cubicacion_of_the_current_version_is_found_by_its_pattern(self) -> None:
        """Entre los ficheros de la versión vigente, el JSON que casa con el patrón de la forma es el de la referencia; uno de otra clase (el de las etapas) no lo es; si hay copias iguales, cuentan como una."""
        with tempfile.TemporaryDirectory(prefix="gbs-") as base:
            wanted = self.build(Path(base))
            other = Path(wanted.parent.parent, "etapas")
            other.mkdir()
            (other / "otra_medicion_sumada.json").write_text("{}", encoding="utf-8")
            copy_of = Path(wanted.parent.parent, "copia")
            copy_of.mkdir()
            (copy_of / "Medicion_03.json").write_text(json.dumps(TABLE), encoding="utf-8")
            self.assertEqual(bank.cubicacion_file(bank.bank.files(Path(base)), SHAPE).name, "Medicion_03.json")

    def test_the_bank_without_it_does_not_bring_it_and_two_different_ones_are_a_shape_error(self) -> None:
        """Sin el fichero, el banco no lo trae (se omite con su motivo); con dos distintos, no se sabe cuál es (error de forma)."""
        with tempfile.TemporaryDirectory(prefix="gbs-") as base:
            Path(base, "x").mkdir()
            Path(base, "x", "otro.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(bank.NotInBank):
                bank.cubicacion_file(bank.bank.files(Path(base)), SHAPE)
        with tempfile.TemporaryDirectory(prefix="gbs-") as base:
            self.build(Path(base))
            second = Path(base, "Planos", "V04_otra_VIGENTE", "m")
            second.mkdir(parents=True)
            (second / "Medicion_04.json").write_text(json.dumps(table(**{"cierre.k_usado": 1.4})), encoding="utf-8")
            with self.assertRaisesRegex(bank.BankShapeError, "distintas"):
                bank.cubicacion_file(bank.bank.files(Path(base)), SHAPE)

    def test_it_is_read_with_its_shape_errors_in_spanish_and_without_its_name(self) -> None:
        """Un JSON que no se puede leer o no es un objeto es un error de forma sin el nombre del fichero."""
        with tempfile.TemporaryDirectory(prefix="gbs-") as base:
            path = self.build(Path(base))
            self.assertEqual(bank.read_json(path)["cierre"]["k_usado"], 1.5)
            path.write_text("[1, 2]", encoding="utf-8")
            with self.assertRaises(bank.BankShapeError) as error:
                bank.read_json(path)
            self.assertNotIn("Medicion_03", str(error.exception))
            path.write_text("no es json", encoding="utf-8")
            with self.assertRaises(bank.BankShapeError):
                bank.read_json(path)


class RestrictionTest(unittest.TestCase):
    """Lo que hace falta para comprobar con el destino de la 031 las zonas que no se rellenan (RF-031-07; CE-031-06)."""

    def test_a_grid_of_non_square_cells_is_a_gap_and_a_square_one_is_not(self) -> None:
        """El destino pide celdas cuadradas (ADR-0014): una rejilla de 1,0005 × 1,0007 m no vale y la falta se dice con los dos pasos; una de 1 × 1 m, no falta nada."""
        gaps = bank.restriction_gaps(1.0005, 1.0007)
        self.assertEqual(len(gaps), 1)
        self.assertIn("cuadradas", gaps[0])
        self.assertIn("1,000500", gaps[0])
        self.assertIn("1,000700", gaps[0])
        self.assertEqual(bank.restriction_gaps(1.0, 1.0), [])

    def test_what_the_reference_fills_over_a_mask_is_measured_with_the_real_cell(self) -> None:
        """El relleno de la propia referencia sobre una máscara: celdas con espesor > 0 donde la máscara tiene dato y su volumen con el área de celda real. Tres celdas de relleno
        (0,5 y 1,5 y 2 m) y dos de máscara (una solapa con la de 1,5 m, otra con una celda sin relleno): 1 celda y 1,5 × 2 m² = 3 m³; el NaN del relleno no cuenta."""
        fill = np.array([[0.5, 1.5, np.nan], [0.0, 2.0, 0.0]])
        mask = np.array([[np.nan, 4.0, np.nan], [1.0, np.nan, np.nan]])
        cells, volume = bank.overlap_with(fill, mask, 2.0)
        self.assertEqual(cells, 1)
        self.assertAlmostEqual(volume, 3.0, delta=1e-12)
        self.assertEqual(bank.overlap_with(fill, np.full(fill.shape, np.nan), 2.0), (0, 0.0))
        with self.assertRaises(ValueError):
            bank.overlap_with(fill, mask[:1], 2.0)


if __name__ == "__main__":
    unittest.main()
