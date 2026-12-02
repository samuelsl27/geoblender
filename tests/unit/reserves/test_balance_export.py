# SPDX-License-Identifier: GPL-3.0-or-later
"""El CSV del balance de tierras, lo que no necesita proyecto (spec 031, T25; HU-031-2; RF-031-19; RF-011-24, RF-008-30; plan 031 §5.1 y P-14; D-29 de la 011): el formato de la 011 §11 (UTF-8 con BOM,
«;», CRLF, coma decimal sin separador de miles ni exponente) con **cada cifra tal cual la tabla** (a ≤ 10⁻⁹ de la cuenta a mano de ``dump_data``), una columna por magnitud y **ninguna que se teclee**.

La parte con proyecto (leer lo registrado, la cabecera con sus operaciones, entradas y parámetros, el destino y la escritura) está en ``milestone_balance_export`` (paso «hito» de ``check.py --completo``)."""

from __future__ import annotations

import codecs
import csv
import io
import re
import unittest
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.reserves import test_balance_prepare as prep

balance_export = import_geoblender("reserves.balance_export")
cubication = import_geoblender("reserves.export")
provenance = import_geoblender("reserves.provenance")

NUMBER = re.compile(r"-?\d+(,\d+)?")
HYPOTHESIS = "depende de una hipótesis"
REL = 1e-9


def export_of(case: Any, *, stale: str = "", marks: tuple[str, ...] = (HYPOTHESIS,), **options: Any) -> Any:
    """La ``BalanceExport`` de un caso de ``dump_data``: sus filas y sus cifras son las que calcula ``reserves.balance_store`` (lo que escribe «Crear»), con una cabecera de prueba."""
    outcome = prep.outcome_of(case, **options)
    code = prep.CODE
    header = balance_export.BalanceHeader(code, "Plan A", "Proyecto de prueba", "V01", "BORRADOR", "V01.r1", "abierta", (), (), (), "2026-11-29T10:00:00Z", "1.2.3", stale)
    periods = tuple((item, item.upper()) for item in dict.fromkeys(row.period for row in outcome.rows))
    dumps = tuple((item, f"Destino {item[-1]}") for item in dict.fromkeys(row.dump for row in outcome.rows if row.dump is not None))
    units = {unit: f"Unidad {unit}" for unit in dict.fromkeys(row.unit for row in outcome.rows if row.unit is not None)}
    figures = tuple(balance_export.BalanceValue(item.key, balance_export._figure_label(item.key), item.scope, item.value, item.unit, "CALCULADO", marks, "uid-1", "V01.r1") for item in outcome.figures)
    return balance_export.BalanceExport(header, periods, dumps, units, tuple(outcome.rows), figures, marks)


def read(data: bytes) -> tuple[dict[str, list[list[str]]], dict[str, tuple[list[str], list[list[str]]]]]:
    """La cabecera (por su primera celda) y las secciones (título → títulos de columna y filas) de un CSV."""
    text = data.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=";"))
    head: dict[str, list[list[str]]] = {}
    sections: dict[str, tuple[list[str], list[list[str]]]] = {}
    index = 0
    while index < len(rows) and rows[index]:
        head.setdefault(rows[index][0], []).append(rows[index][1:])
        index += 1
    while index < len(rows):
        if not rows[index]:
            index += 1
            continue
        title, columns = rows[index][0], rows[index + 1]
        index += 2
        body = []
        while index < len(rows) and rows[index]:
            body.append(rows[index])
            index += 1
        sections[title] = (columns, body)
    return head, sections


def number(cell: str) -> float:
    return float(cell.replace(",", "."))


class FormatTest(unittest.TestCase):
    """RF-031-19, RF-011-24, P-14: el formato de la 011 §11 y las cuatro secciones, cada una con sus títulos."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.ce031_03()
        cls.export = export_of(cls.case)
        cls.data = balance_export.csv_bytes(cls.export)
        cls.head, cls.sections = read(cls.data)

    def test_it_is_for_excel_in_spanish_like_the_cubication(self) -> None:
        """RF-011-24, P-14: UTF-8 con BOM, «;», CRLF (ninguno suelto) y los números con coma decimal, sin separador de miles ni exponente; el mismo formato que el de la 011 (no otro)."""
        self.assertTrue(self.data.startswith(codecs.BOM_UTF8))
        self.assertEqual((cubication.ENCODING, cubication.SEPARATOR, cubication.LINE_END), ("utf-8-sig", ";", "\r\n"))
        self.assertNotIn(b"\r\r", self.data)
        self.assertEqual(self.data.count(b"\n"), self.data.count(b"\r\n"))
        count = 0
        for _title, (_columns, rows) in self.sections.items():
            for line in rows:
                for cell in line:
                    if re.fullmatch(r"-?[\d.,]+(e[-+]?\d+)?", cell) and cell not in ("",):
                        count += 1
                        self.assertIsNotNone(NUMBER.fullmatch(cell), f"coma decimal, sin separador de miles ni exponente: {cell}")
        self.assertGreater(count, 100)

    def test_the_header_names_the_balance_the_project_the_version_and_the_revision(self) -> None:
        self.assertEqual(self.head["Balance de tierras"], [["Plan A", prep.CODE]])
        self.assertEqual(self.head["Proyecto"], [["Proyecto de prueba"]])
        self.assertEqual(self.head["Versión"], [["V01", "BORRADOR"]])
        self.assertEqual(self.head["Revisión"], [["V01.r1", "abierta"]])
        self.assertEqual(self.head["Versión de Geoblender"], [["1.2.3"]])
        self.assertNotIn(balance_export.STATE_ROW, self.head, "un balance al día no lleva la fila de su estado")

    def test_there_are_four_sections_each_with_its_title_and_columns(self) -> None:
        self.assertEqual(list(self.sections), [balance_export.SECTION_BALANCE, balance_export.SECTION_DUMPS, balance_export.SECTION_UNITS, balance_export.SECTION_FIGURES])
        for title, header in ((balance_export.SECTION_BALANCE, balance_export.BALANCE_HEADER), (balance_export.SECTION_DUMPS, balance_export.DUMPS_HEADER),
                              (balance_export.SECTION_UNITS, balance_export.UNITS_HEADER), (balance_export.SECTION_FIGURES, balance_export.FIGURES_HEADER)):
            columns, rows = self.sections[title]
            self.assertEqual(tuple(columns), header)
            self.assertTrue(rows, title)
            self.assertTrue(all(len(line) == len(columns) for line in rows), title)

    def test_an_obsolete_balance_says_so_with_its_cause_and_the_other_rows_do_not_change(self) -> None:
        """RF-008-31: la fila «Estado del balance» solo la lleva un balance obsoleto, con su causa; el resto del formato es el mismo."""
        stale = read(balance_export.csv_bytes(export_of(self.case, stale="cambió K de la unidad u1")))
        self.assertEqual(stale[0][balance_export.STATE_ROW], [[balance_export.STATE_STALE, "cambió K de la unidad u1"]])
        self.assertEqual(stale[1], self.sections)

    def test_the_default_name_is_the_code_and_the_revision(self) -> None:
        self.assertEqual(self.export.default_name, f"{prep.CODE}_V01.r1.csv")

    def test_only_a_balance_export_is_written(self) -> None:
        with self.assertRaises(TypeError):
            balance_export.csv_rows(object())  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            balance_export.csv_bytes(object())  # type: ignore[arg-type]


class Ce031ThreeTest(unittest.TestCase):
    """CE-031-03 (RF-031-09, 11, 12, 19): cada cifra del CSV es la de la tabla (exacta) y la de la cuenta a mano (≤ 10⁻⁹)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.ce031_03()
        cls.export = export_of(cls.case)
        cls.head, cls.sections = read(balance_export.csv_bytes(cls.export))
        cls.balance = cls.sections[balance_export.SECTION_BALANCE]
        cls.dumps = cls.sections[balance_export.SECTION_DUMPS]
        cls.units = cls.sections[balance_export.SECTION_UNITS]

    def cell(self, section: tuple[list[str], list[list[str]]], title: str, **where: str) -> str:
        columns, rows = section
        (found,) = [line for line in rows if all(line[columns.index(name)] == value for name, value in where.items())]
        return found[columns.index(title)]

    def test_the_balance_section_has_a_column_per_magnitude_for_each_period_and_its_accumulated_row(self) -> None:
        """Una fila por periodo y otra por lo acumulado hasta él (``Hasta el periodo``); P1: 100.000·1,20 + 50.000·1,35 = 187.500 esponjado, 190.000 colocados, 160.000 libres; P2: 154.000 colocados y 6.000
        de holgura."""
        columns, rows = self.balance
        self.assertEqual(len(rows), 4)
        self.assertEqual([(line[0], line[1]) for line in rows], [("P1", "no"), ("P1", "sí"), ("P2", "no"), ("P2", "sí")])
        for period, titles in (("P1", {"Estéril in situ (m³)": 150000.0, "Estéril esponjado (m³)": 187500.0, "Excedentes declarados (m³)": 10000.0, "Relleno de otras entidades (m³)": 7500.0,
                                      "Colocado en destinos (m³)": 190000.0, "Capacidad libre al final (m³)": 160000.0, "Diferencia (m³)": 0.0}),
                               ("P2", {"Re-excavación interna declarada (m³)": 4000.0, "Colocado en destinos (m³)": 154000.0, "Capacidad libre al final (m³)": 6000.0, "Holgura (m³)": 6000.0})):
            for title, expected in titles.items():
                found = number(self.cell(self.balance, title, **{"Periodo": period, "Hasta el periodo": "no"}))
                self.assertLessEqual(abs(found - expected), REL * max(abs(expected), 1.0), (period, title))

    def test_the_k_max_is_the_hand_one_in_the_period_and_in_the_accumulated_row(self) -> None:
        """RF-031-12: K máximo ``(Cap − S − R + O)/V_in``: 347.500/150.000 en P1 y 343.500/270.000 en P2, en las dos filas, a ≤ 10⁻⁶."""
        for period, expected in (("P1", 347500.0 / 150000.0), ("P2", 343500.0 / 270000.0)):
            for cumulative in ("no", "sí"):
                found = number(self.cell(self.balance, "K máximo admisible", **{"Periodo": period, "Hasta el periodo": cumulative}))
                self.assertLessEqual(abs(found - expected), 1e-6 * expected, (period, cumulative))

    def test_the_dumps_section_has_what_each_dump_got_each_period_like_the_hand_balance(self) -> None:
        """RF-031-11: lo colocado, lo libre y lo acumulado por destino y periodo son los de ``hand_place``; la prioridad y la capacidad, las del destino."""
        hand = dd.hand_place(self.case)
        for period, mine in zip(("P1", "P2"), hand.periods, strict=True):
            for destination, expected in zip(("DMP-001", "DMP-002"), mine.placed_m3, strict=True):
                found = number(self.cell(self.dumps, "Colocado en el periodo (m³)", **{"Periodo": period, "Destino (código)": destination}))
                self.assertLessEqual(abs(found - expected), REL * max(abs(expected), 1.0), (period, destination))
        self.assertEqual([self.cell(self.dumps, "Prioridad", **{"Periodo": "P1", "Destino (código)": dump}) for dump in ("DMP-001", "DMP-002")], ["1", "2"])
        self.assertEqual(number(self.cell(self.dumps, "Libre después (m³)", **{"Periodo": "P2", "Destino (código)": "DMP-002"})), 6000.0)
        self.assertEqual(number(self.cell(self.dumps, "Colocado acumulado (m³)", **{"Periodo": "P2", "Destino (código)": "DMP-002"})), 194000.0)
        self.assertEqual(self.cell(self.dumps, "Destino", **{"Periodo": "P1", "Destino (código)": "DMP-001"}), "Destino 1")

    def test_the_units_section_has_the_volume_the_k_and_the_swollen_volume_of_each_unit(self) -> None:
        """RF-031-09: u1 100.000 × 1,20 = 120.000 y u2 50.000 × 1,35 = 67.500 en P1."""
        for unit, insitu, k, swollen in (("u1", 100000.0, 1.20, 120000.0), ("u2", 50000.0, 1.35, 67500.0)):
            where = {"Periodo": "P1", "Unidad": unit}
            for title, expected in (("V in situ (m³)", insitu), ("K", k), ("V esponjado (m³)", swollen)):
                found = number(self.cell(self.units, title, **where))
                self.assertLessEqual(abs(found - expected), REL * max(abs(expected), 1.0), (unit, title))
            self.assertEqual(self.cell(self.units, "Nombre", **where), f"Unidad {unit}")

    def test_every_value_of_the_table_is_in_the_csv_exactly_once_and_exactly(self) -> None:
        """RF-031-19 («sin que ninguna se teclee»): cada valor de ``res_bal_`` está **una vez** en las tres primeras secciones y es el mismo float64 (el decimal más corto que vuelve al mismo número); ninguna
        cifra sobra ni falta: los números de las celdas de datos son, ordenados, los valores de la tabla."""
        text_columns = ("Periodo", "Hasta el periodo", "Destino (código)", "Destino", "Unidad", "Nombre", "Tipo", "Marcas", "Nota")
        found = sorted(number(cell) for title in (balance_export.SECTION_BALANCE, balance_export.SECTION_DUMPS, balance_export.SECTION_UNITS)
                       for line in self.sections[title][1] for name, cell in zip(self.sections[title][0], line, strict=True) if cell and name not in text_columns)
        self.assertEqual(found, sorted(row.value for row in self.export.rows if row.value is not None))

    def test_the_figures_section_has_each_figure_of_the_operation_with_its_scope_unit_type_and_marks(self) -> None:
        """RF-031-19, RF-008-30, RF-008-31: una fila por cifra ``res.bal_*`` (su clave, su nombre, su periodo o lo acumulado, el destino, su valor exacto, su unidad, CALCULADO y las marcas), en el orden de
        la operación; los K máximos y los porcentajes con su unidad."""
        columns, rows = self.sections[balance_export.SECTION_FIGURES]
        self.assertEqual(len(rows), len(self.export.figures))
        for line, item in zip(rows, self.export.figures, strict=True):
            named = dict(zip(columns, line, strict=True))
            self.assertEqual((named["Clave del dato"], named["Dato"], named["Tipo"], named["Marcas"]), (item.key, item.label, "CALCULADO", HYPOTHESIS))
            self.assertEqual(number(named["Valor"]), item.value)
            self.assertEqual(named["Destino"], str(item.scope.get("dump", "")))
            self.assertEqual((named["Periodo"] != "") + (named["Hasta el periodo"] != ""), 1)
        placed = [dict(zip(columns, line, strict=True)) for line in rows if line[columns.index("Clave del dato")] == "res.bal_placed_m3"]
        self.assertTrue(placed and all(item["Destino"].startswith("DMP-") and item["Unidad de medida"] == "m³" for item in placed))
        kmax = [dict(zip(columns, line, strict=True)) for line in rows if line[columns.index("Clave del dato")] == "res.bal_kmax"]
        self.assertTrue(kmax and all(item["Unidad de medida"] == cubication._symbol("-") for item in kmax))
        for item in self.export.figures:
            self.assertNotIn("res.bal_", item.label)
            self.assertNotEqual(item.label, "")

    def test_every_row_carries_its_type_and_the_marks_of_the_operation(self) -> None:
        for section in (self.balance, self.dumps, self.units):
            columns, rows = section
            for line in rows:
                self.assertEqual((line[columns.index("Tipo")], line[columns.index("Marcas")]), ("CALCULADO", HYPOTHESIS))


class WithoutKTest(unittest.TestCase):
    """RF-031-10: sin K no hay esponjado ni diferencia, y el CSV lo dice en la fila y no supone ninguno."""

    def test_the_k_dependent_cells_are_empty_with_the_note_and_nothing_is_assumed(self) -> None:
        case = dd.ce031_03()
        job = prep.dataclasses.replace(prep.job_of(case), params={key: None for key in prep.job_of(case).params})
        outcome = prep.store.calculate(job)
        header = balance_export.BalanceHeader(prep.CODE, "Plan A", "P", "V01", "BORRADOR", "V01.r1", "abierta", (), (), (), "2026-11-29T10:00:00Z", "1", "")
        periods = tuple((item, item.upper()) for item in dict.fromkeys(row.period for row in outcome.rows))
        export = balance_export.BalanceExport(header, periods, (), {}, tuple(outcome.rows), (), ())
        _head, sections = read(balance_export.csv_bytes(export))
        columns, rows = sections[balance_export.SECTION_BALANCE]
        self.assertEqual(len(rows), 4)
        for line in rows:
            named = dict(zip(columns, line, strict=True))
            for title in ("Estéril esponjado (m³)", "Colocado en destinos (m³)", "Diferencia (m³)", "K máximo admisible"):
                self.assertEqual(named[title], "", title)
            self.assertNotEqual(named["Estéril in situ (m³)"], "")
            self.assertIn("falta el K de una unidad", named["Nota"])


class ClosedDumpTest(unittest.TestCase):
    """H-6: un destino que se cierra con capacidad libre la conserva y da su capacidad cerrada sin usar, en su fila."""

    def test_the_stranded_capacity_is_in_the_row_of_the_closed_dump(self) -> None:
        export = export_of(dd.ce031_03_closed_d1())
        _head, sections = read(balance_export.csv_bytes(export))
        columns, rows = sections[balance_export.SECTION_DUMPS]
        stranded = [(line[columns.index("Periodo")], line[columns.index("Destino (código)")], number(line[columns.index("Capacidad cerrada sin usar (m³)")])) for line in rows
                    if line[columns.index("Capacidad cerrada sin usar (m³)")]]
        wanted = [(row.period, row.dump, row.value) for row in export.rows if row.quantity == "stranded_m3"]
        self.assertTrue(wanted)
        self.assertEqual(stranded, [(dict(export.periods)[period], dump, value) for period, dump, value in wanted])
        figures = [item for item in export.figures if item.key == "res.bal_stranded_m3"]
        self.assertTrue(figures)
        keys = sections[balance_export.SECTION_FIGURES]
        self.assertIn("res.bal_stranded_m3", [line[keys[0].index("Clave del dato")] for line in keys[1]])


class ArchitectureTest(unittest.TestCase):
    """P-2: el módulo no importa de ``design`` (la lista cerrada ``reserves → design`` no se amplía), ni ``bl`` ni una librería."""

    def test_the_module_imports_nothing_of_design_bl_or_a_library(self) -> None:
        import ast

        from tests.support.repo import EXTENSION_DIR

        tree = ast.parse((EXTENSION_DIR / "reserves" / "balance_export.py").read_text(encoding="utf-8"))
        names = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)] + [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
        self.assertFalse([name for name in names if name.startswith("..design") or ".design" in name or name.split(".")[0] in ("bpy", "bmesh", "gpu", "mathutils", "numpy", "scipy")], names)
        self.assertFalse([name for name in names if name.startswith("..bl") or name.startswith("...bl")], names)
        _ = provenance


if __name__ == "__main__":
    unittest.main()
