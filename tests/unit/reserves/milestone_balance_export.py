# SPDX-License-Identifier: GPL-3.0-or-later
"""Exportar el balance de tierras con proyecto (spec 031, T25; HU-031-2; RF-031-19; RF-011-24, RF-008-15, RF-008-30 y RF-008-31; CE-031-03 y 04; plan 031 §5.1, §5.2.3 y P-14; D-29 de la 011; P-15: lo que monta
un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

Sobre el proyecto del balance de ``milestone_balance_create`` (tres destinos de verdad, tres cubicaciones, el plan con sus excedentes y su balance **creado**). Exportar **no es una operación** (D-29): se
lee de lo registrado, también con el proyecto en solo lectura. Lo que se comprueba:

- **Los datos** (:class:`DataTest`): la cabecera dice el balance, el proyecto, la versión, la revisión, su operación (con la revisión y la fecha), lo que consumió (las tres curvas **por su papel**, con el
  hash de contenido) y los parámetros que leyó; las filas son **las de** ``res_bal_`` (tal cual) y las cifras, las de la operación.
- **El CSV** (:class:`CsvTest`): UTF-8 con BOM, «;», CRLF y coma decimal; cada cifra de la tabla está en su celda a su valor **exacto** y a ≤ 10⁻⁹ de la cuenta a mano (``hand_place``); el déficit de ``ene``
  y el K máximo son los de la cuenta a mano; **ninguna** cifra está en el CSV sin estar en la tabla ni en las cifras de la operación.
- **El destino** (:class:`GuardTest`), como la 011: nunca sobre una entrada ni dentro del proyecto fuera de ``exports/`` ni con otra extensión, un fichero que existe solo con ``overwrite``, con el proyecto
  en solo lectura **fuera** de él, por pasos y sin dejar nada a medias; **nada del proyecto cambia**.
- **Obsoleto** (:class:`StaleTest`): cambiar un K deja el balance obsoleto y el CSV lo dice con su causa; el resto del formato no cambia.
"""

from __future__ import annotations

import codecs
import csv
import io
import os
import re
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.reserves import milestone_balance_create as mbc

balance_export = import_geoblender("reserves.balance_export")
balance_store = import_geoblender("reserves.balance_store")
core_paths = import_geoblender("core.paths")
core_params = import_geoblender("core.params")
gis_messages = import_geoblender("gis.messages")
params_module = import_geoblender("reserves.params")
res_messages = import_geoblender("reserves.messages")
session_mod = import_geoblender("core.project.session")
export_011 = import_geoblender("reserves.export")

NO_READ_ONLY = core_paths.ReadOnlyDirs.from_sources(None, [])
NUMBER = re.compile(r"-?\d+(,\d+)?")
TEXT_COLUMNS = ("Periodo", "Hasta el periodo", "Destino (código)", "Destino", "Unidad", "Nombre", "Tipo", "Marcas", "Nota")


def read(data: bytes) -> tuple[dict[str, list[list[str]]], dict[str, tuple[list[str], list[list[str]]]]]:
    """La cabecera (por su primera celda) y las secciones (título → columnas y filas) de un CSV."""
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), delimiter=";"))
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


class ExportCase(mbc.BalanceCase):
    """El proyecto con el balance **creado** y la carpeta ``exports/`` de su raíz."""

    stored: Any
    exports: Path

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.clock.advance(minutes=1)
        cls.stored = balance_store.create_balance(cls.project, cls.calculated(cls), decided_by=mbc.USER)
        cls.exports = cls.root / "exports"
        cls.exports.mkdir(exist_ok=True)
        cls.hand_case = cls.hand(cls)
        cls.hand_result = dd.hand_place(cls.hand_case)

    def export(self, language: str = "es") -> Any:
        return balance_export.balance_export(self.project, mbc.CODE, version=self.v1.code, language=language)

    def write(self, export: Any, target: Path, *, read_only: Any = NO_READ_ONLY, overwrite: bool = False) -> Path:
        return balance_export.write_balance_csv(export, target, project=self.project, read_only=read_only, overwrite=overwrite)

    def rows(self, query: str, *args: Any) -> list[tuple[Any, ...]]:
        return [tuple(row) for row in self.query(query, *args)]


class DataTest(ExportCase):
    """RF-031-19, RF-008-30, RF-008-31: lo que se exporta es lo registrado, sin teclear nada."""

    def test_a_the_header_says_what_the_balance_is_and_where_it_comes_from(self) -> None:
        """La cabecera: el balance (nombre y código), el proyecto, la versión y su estado, la revisión, **su operación** (revisión, fecha y Geoblender), lo que consumió (las tres curvas por su papel con el
        hash de contenido que consumió) y los parámetros que leyó (los K y la prioridad de cada destino) con su tipo."""
        export = self.export()
        header = export.header
        self.assertEqual((header.balance, header.name, header.project, header.version, header.revision, header.revision_state), (mbc.CODE, "Plan A", self.project.name, self.v1.label, "V01.r1", "abierta"))
        self.assertEqual(header.stale, "")
        (operation,) = header.operations
        self.assertEqual((operation.uid, operation.op_type, operation.revision, operation.label), (self.stored.operation_uid, "res.balance", "V01.r1", "Balance de tierras"))
        curves = {item.dataset: item for item in header.inputs if item.role == "dump_capacity"}
        self.assertEqual(sorted(curves), ["des_dcc_dmp_001", "des_dcc_dmp_002", "des_dcc_dmp_003"])
        used = {name: sha for name, sha in self.rows("SELECT d.name, io.content_sha256 FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in'",
                                                     self.stored.operation_uid)}
        for name, item in curves.items():
            self.assertEqual((item.content_sha256, item.label), (used[name], "Curva de capacidad del destino"))
        volumes = [item for item in header.inputs if item.role.startswith("volumes_")]
        self.assertEqual(len(volumes), len(mbc.PERIODS))
        self.assertTrue(all(item.label.startswith("Cubicación por unidades del periodo «") for item in volumes))
        self.assertIn("Columna de materiales", [item.label for item in header.inputs])
        keys = {item.key: item for item in header.parameters}
        self.assertIn(params_module.swell_key("u1"), keys)
        self.assertEqual(keys[params_module.swell_key("u1")].value, mbc.SWELL["u1"])
        self.assertTrue(any(key.endswith(".priority") for key in keys))
        self.assertEqual(header.geoblender_version, str(self.project.session.geoblender_version))

    def test_b_the_rows_are_the_ones_of_the_table_and_the_figures_the_ones_of_the_operation(self) -> None:
        """Las filas son las de ``res_bal_`` tal cual (el valor, a su valor exacto) y las cifras, las ``res.bal_*`` de la operación, con su ámbito, su unidad y su tipo; los periodos con su nombre y los destinos
        con el suyo."""
        export = self.export()
        self.assertEqual(export.rows, self.rows_of(self.stored.operation_uid))
        stored = self.rows("SELECT key, value, unit, kind, scope FROM gb_figure WHERE operation_uid = ? AND key LIKE 'res.bal\\_%' ESCAPE '\\' ORDER BY rowid", self.stored.operation_uid)
        self.assertEqual([(item.key, item.value, item.unit, item.kind) for item in export.figures], [(key, value, unit, kind) for key, value, unit, kind, _scope in stored])
        self.assertGreater(len(stored), 30)
        self.assertEqual(export.periods, tuple((code, mbc.SHOWN[code]) for code in mbc.PERIODS))
        self.assertEqual(dict(export.dumps), {mbc.FIRST: mbc.NORTH, mbc.SECOND: mbc.SOUTH, mbc.HOLE_DUMP: mbc.HOLE_NAME})
        self.assertTrue({row.unit for row in export.rows if row.unit is not None} <= set(export.units))
        for item in export.figures:
            self.assertEqual(item.kind, "CALCULADO")
            self.assertEqual(item.operation, self.stored.operation_uid)
            self.assertEqual(item.revision, "V01.r1")

    def test_c_a_balance_that_does_not_exist_or_a_version_that_does_not_exist_is_refused(self) -> None:
        with self.assertRaises(res_messages.ResError) as caught:
            balance_export.balance_export(self.project, "no_existe", version=self.v1.code)
        self.assertEqual(caught.exception.code, "res.export_balance_unknown")
        with self.assertRaises(Exception) as other:
            balance_export.balance_export(self.project, mbc.CODE, version="V99")
        self.assertEqual(getattr(other.exception, "code", None), "core.version_unknown")
        with self.assertRaises(TypeError):
            balance_export.balance_export(self.project, "", version=self.v1.code)
        with self.assertRaises(ValueError):
            balance_export.balance_export(self.project, mbc.CODE, version=self.v1.code, language="fr")


class CsvTest(ExportCase):
    """RF-031-19, RF-011-24, P-14, CE-031-03 y 04: el CSV que Excel en español abre, con cada cifra de la tabla."""

    def test_a_the_csv_is_for_excel_in_spanish_and_has_the_four_sections(self) -> None:
        """UTF-8 con BOM, «;», CRLF y los números con coma decimal sin separador de miles ni exponente; cabecera y cuatro secciones con sus títulos y sus filas del ancho de sus columnas."""
        export = self.export()
        target = self.exports / export.default_name
        self.assertEqual(export.default_name, f"{mbc.CODE}_V01.r1.csv")
        self.assertEqual(self.write(export, target), target)
        data = target.read_bytes()
        self.assertTrue(data.startswith(codecs.BOM_UTF8))
        self.assertEqual(data, balance_export.csv_bytes(export))
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        head, sections = read(data)
        self.assertEqual(head["Balance de tierras"], [["Plan A", mbc.CODE]])
        self.assertEqual(head["Revisión"], [["V01.r1", "abierta"]])
        self.assertEqual(head["Versión"], [[self.v1.label, "BORRADOR"]])
        self.assertEqual(list(sections), [balance_export.SECTION_BALANCE, balance_export.SECTION_DUMPS, balance_export.SECTION_UNITS, balance_export.SECTION_FIGURES])
        self.assertEqual([tuple(sections[name][0]) for name in sections],
                         [balance_export.BALANCE_HEADER, balance_export.DUMPS_HEADER, balance_export.UNITS_HEADER, balance_export.FIGURES_HEADER])
        cells = 0
        for _name, (titles, rows) in sections.items():
            for line in rows:
                self.assertEqual(len(line), len(titles))
                for cell in line:
                    if cell and re.fullmatch(r"-?[\d.,]+(e[-+]?\d+)?", cell) and (cell.count(",") + cell.count(".")):
                        cells += 1
                        self.assertIsNotNone(NUMBER.fullmatch(cell), f"coma decimal, sin separador de miles ni exponente: {cell}")
        self.assertGreater(cells, 100)

    def test_b_every_value_of_the_table_is_in_the_csv_exactly(self) -> None:
        """RF-031-19: los valores de las tres primeras secciones son, ordenados, los de ``res_bal_`` (el mismo float64); las cifras de la cuarta, las de la operación."""
        export = self.export()
        _head, sections = read(balance_export.csv_bytes(export))
        found = sorted(number(cell) for title in (balance_export.SECTION_BALANCE, balance_export.SECTION_DUMPS, balance_export.SECTION_UNITS)
                       for line in sections[title][1] for name, cell in zip(sections[title][0], line, strict=True) if cell and name not in TEXT_COLUMNS)
        self.assertEqual(found, sorted(row.value for row in self.rows_of(self.stored.operation_uid) if row.value is not None))
        columns, rows = sections[balance_export.SECTION_FIGURES]
        self.assertEqual([number(line[columns.index("Valor")]) for line in rows], [item.value for item in export.figures])

    def test_c_the_csv_has_the_hand_balance_of_the_dumps_and_the_deficit_and_the_maximum_k(self) -> None:
        """CE-031-03 y 04 con proyecto: lo colocado por destino y periodo es el de ``hand_place`` con las capacidades de las curvas (≤ 10⁻⁹); el déficit de ``ene`` y su K máximo, los de la cuenta a mano."""
        _head, sections = read(balance_export.csv_bytes(self.export()))
        dumps_columns, dumps = sections[balance_export.SECTION_DUMPS]
        names = {"D1": mbc.FIRST, "D2": mbc.SECOND, "D3": mbc.HOLE_DUMP}
        for index, mine in enumerate(self.hand_result.periods):
            period = mbc.SHOWN[mbc.PERIODS[index]]
            for position, destination in enumerate(self.hand_case.destinations):
                if destination.opens > index or (not destination.is_open(index) and destination.closes < index):
                    continue
                (line,) = [row for row in dumps if row[0] == period and row[1] == names[destination.code]]
                found = number(line[dumps_columns.index("Colocado en el periodo (m³)")])
                self.assertLessEqual(abs(found - mine.placed_m3[position]), 1e-9 * max(abs(mine.placed_m3[position]), 1.0), (period, destination.code))
        columns, rows = sections[balance_export.SECTION_BALANCE]
        (january,) = [line for line in rows if line[0] == mbc.SHOWN["ene"] and line[1] == "no"]
        deficit = number(january[columns.index("Déficit (m³)")])
        self.assertGreater(deficit, 0.0)
        self.assertLessEqual(abs(deficit - self.hand_result.periods[1].carry_m3), 1e-9 * deficit)
        kmax = number(january[columns.index("K máximo admisible")])
        self.assertLessEqual(abs(kmax - dd.hand_kmax(self.hand_case, 1)), 1e-6 * kmax)

    def test_d_every_row_has_its_type_and_the_marks_of_the_operation_of_today(self) -> None:
        """RF-008-31: cada fila lleva CALCULADO y las marcas de hoy de su operación (los K son hipótesis: «depende de una hipótesis»), las mismas en las cuatro secciones."""
        export = self.export()
        self.assertTrue(any("hipótesis" in mark for mark in export.marks), export.marks)
        _head, sections = read(balance_export.csv_bytes(export))
        for title, (columns, rows) in sections.items():
            for line in rows:
                self.assertEqual(line[columns.index("Tipo")], "CALCULADO", title)
                self.assertEqual(line[columns.index("Marcas")], " · ".join(export.marks), title)

    def test_e_the_same_inputs_give_the_same_bytes_and_the_language_is_spanish(self) -> None:
        first = balance_export.csv_bytes(self.export())
        self.clock.advance(minutes=1)
        second = balance_export.csv_bytes(self.export())
        self.assertEqual(read(first)[1], read(second)[1])
        self.assertIn("Balance de tierras".encode(), first)


class GuardTest(ExportCase):
    """RF-008-15, D-29: dónde se escribe, con el proyecto en solo lectura, por pasos y sin cambiar nada."""

    def test_a_never_over_an_input_nor_inside_the_project_and_over_a_file_only_with_overwrite(self) -> None:
        export = self.export()
        dossiers = self.root.parent.parent / "expedientes_balance"
        dossiers.mkdir(exist_ok=True)
        read_only = core_paths.ReadOnlyDirs.from_sources(str(dossiers), [])
        for target, code in ((dossiers / "balance.csv", "core.write_target_read_only"), (self.root / "rasters" / "balance.csv", "gis.export_inside_project"),
                             (self.exports / "balance.txt", "gis.export_extension_invalid")):
            with self.subTest(code=code), self.assertRaises(Exception) as caught:
                self.write(export, target, read_only=read_only)
            self.assertEqual(getattr(caught.exception, "code", None), code)
            self.assertFalse(target.exists())
            self.assertFalse(target.with_name(target.name + ".tmp").exists())
        self.assertEqual(os.listdir(dossiers), [])
        existing = self.exports / "existente.csv"
        existing.write_bytes(b"anterior")
        with self.assertRaises(gis_messages.GisError) as caught:
            self.write(export, existing)
        self.assertEqual(caught.exception.code, "gis.export_target_exists")
        self.assertEqual(existing.read_bytes(), b"anterior")
        self.write(export, existing, overwrite=True)
        self.assertEqual(existing.read_bytes(), balance_export.csv_bytes(export))
        with self.assertRaises(TypeError):
            balance_export.write_balance_csv(object(), self.exports / "x.csv", project=self.project, read_only=NO_READ_ONLY)  # type: ignore[arg-type]

    def test_b_nothing_of_the_project_changes_and_a_read_only_project_exports_outside_it(self) -> None:
        """Exportar **no es una operación**: ni una fila de operación, cifra o dato, ni un hash, ni un fichero del proyecto cambian; con el proyecto en solo lectura el CSV se escribe fuera de él (dentro,
        ``res.export_read_only_project``)."""
        before = (self.rows("SELECT name, content_sha256 FROM gb_dataset ORDER BY name"), [self.rows(f"SELECT COUNT(*) FROM {table}")[0][0] for table in ("gb_operation", "gb_figure", "gb_dataset")],
                  sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*") if path.is_file() and path.parent != self.exports))
        outside = self.root.parent.parent / "fuera_balance"
        outside.mkdir(exist_ok=True)
        with mock.patch.object(session_mod.Project, "writable", new_callable=mock.PropertyMock, return_value=False):
            export = self.export()
            with self.assertRaises(res_messages.ResError) as caught:
                self.write(export, self.exports / "solo_lectura.csv")
            self.assertEqual(caught.exception.code, "res.export_read_only_project")
            written = self.write(export, outside / "balance.csv")
        self.assertEqual(written.read_bytes(), balance_export.csv_bytes(export))
        self.write(self.export(), self.exports / "balance_a.csv", overwrite=True)
        after = (self.rows("SELECT name, content_sha256 FROM gb_dataset ORDER BY name"), [self.rows(f"SELECT COUNT(*) FROM {table}")[0][0] for table in ("gb_operation", "gb_figure", "gb_dataset")],
                 sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*") if path.is_file() and path.parent != self.exports))
        self.assertEqual(after, before)

    def test_c_the_steps_are_cancellable_and_leave_neither_the_target_nor_its_temporary(self) -> None:
        """El destino se comprueba **al llamar**; los pasos avanzan 0, 0,5 y 1; cerrarlos antes de escribir no deja ni el destino ni su temporal."""
        export = self.export()
        target = self.exports / "por_pasos.csv"
        steps = balance_export.write_balance_csv_steps(export, target, project=self.project, read_only=NO_READ_ONLY)
        self.assertEqual((next(steps), next(steps)), (0.0, 0.5))
        steps.close()
        self.assertFalse(target.exists())
        self.assertFalse(target.with_name(target.name + ".tmp").exists())
        done = list(balance_export.write_balance_csv_steps(export, target, project=self.project, read_only=NO_READ_ONLY))
        self.assertEqual(done, [0.0, 0.5, 1.0])
        self.assertEqual(target.read_bytes(), balance_export.csv_bytes(export))
        with self.assertRaises(gis_messages.GisError):
            balance_export.write_balance_csv_steps(export, target, project=self.project, read_only=NO_READ_ONLY)
        self.assertEqual(export_011.CSV_SUFFIXES, (".csv",))


class StaleTest(ExportCase):
    """RF-008-31: un balance obsoleto se exporta con su causa (sus cifras son las de la última vez que se calcularon)."""

    def test_a_changing_a_k_makes_the_balance_stale_and_the_csv_says_why(self) -> None:
        self.assertEqual(balance_export.stale_cause(self.project, mbc.CODE, version=self.v1.code), "")
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, params_module.swell_key("u1"), value=1.3, source="prueba del CSV obsoleto (T25)", source_kind="person", decided_by=mbc.USER,
                                                            reason="Prueba del CSV obsoleto")
        cause = balance_export.stale_cause(self.project, mbc.CODE, version=self.v1.code)
        self.assertNotEqual(cause, "")
        self.assertNotIn("Obsoleto: ", cause)
        head, sections = read(balance_export.csv_bytes(self.export()))
        self.assertEqual(head[balance_export.STATE_ROW], [[balance_export.STATE_STALE, cause]])
        self.assertEqual(list(sections), [balance_export.SECTION_BALANCE, balance_export.SECTION_DUMPS, balance_export.SECTION_UNITS, balance_export.SECTION_FIGURES])
        self.assertEqual(balance_export.stale_cause(self.project, "no_existe", version=self.v1.code), "")
        with self.assertRaises(ValueError):
            balance_export.stale_cause(self.project, mbc.CODE, version=self.v1.code, language="fr")


if __name__ == "__main__":
    unittest.main()
