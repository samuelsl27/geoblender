# SPDX-License-Identifier: GPL-3.0-or-later
"""La matriz de la verificación única de la 022 frente al código (spec 022, T49; ``flujo.md`` §10).

``specs/022-res-fases-y-avances/verificacion.md`` dice, requisito a requisito, qué prueba lo cubre y con qué resultado. Estas pruebas la guardan para que no se pudra (como el guardián
de cobertura, ``test_milestone_coverage_022.py``, guarda que cada requisito lo cite una prueba que corre): **la matriz nombra los 31 requisitos funcionales, los 9 criterios de finalización y
los 6 requisitos no funcionales; cada fichero de prueba que cita existe y cita ese requisito (o ese criterio); cada clase de prueba que cita está definida en uno de los ficheros de su fila;
cada hallazgo que la matriz referencia está definido en su sección de hallazgos; y no queda ningún marcador sin rellenar.** El texto de la matriz es de una persona (o de un agente) y su
resultado («✔», «hueco»…) no se comprueba aquí: lo que se comprueba es que no cita lo que no existe.

Este fichero **no cita ningún requisito en el docstring de una prueba**: el guardián de cobertura cuenta esos docstrings y los suyos serían una cobertura de mentira. Sin la carpeta de la
documentación, las comprobaciones sobre el documento real se omiten (recurso ``docs``); los controles positivos del analizador, no.
"""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.support import docs
from tests.support.repo import ROOT

MATRIX_RELPATH = "specs/022-res-fases-y-avances/verificacion.md"
FUNCTIONAL = range(1, 32)
PENDING_FUNCTIONAL: set[int] = set()
"""Los requisitos funcionales sin prueba hasta su tarea: su fila de la matriz dice que está pendiente y no cita ficheros, como la del criterio 9. **Ninguno desde la T65** (el RF-022-31, el último que
añadió la spec 0.4, ya tiene su prueba y su fila rellena); el control de lo pendiente se pasa con uno de mentira."""
CRITERIA = range(1, 10)
NONFUNCTIONAL = range(1, 7)
FILE_TOKEN = re.compile(r"`(tests/[A-Za-z0-9_/.\-]+\.py)`")
CLASS_TOKEN = re.compile(r"`([A-Z][A-Za-z0-9]*Test)`")
FINDING_REFERENCE = re.compile(r"\b([ABC]-\d{1,2})\b")
FINDING_DEFINITION = re.compile(r"^- \*\*([ABC]-\d{1,2}) ·", re.MULTILINE)


def section(text: str, start: str, end: str | None) -> str:
    """El texto entre el encabezado ``start`` y el siguiente ``end`` (o el final): vacío si falta ``start``."""
    begin = text.find(start)
    if begin < 0:
        return ""
    finish = text.find(end, begin + len(start)) if end else -1
    return text[begin:] if finish < 0 else text[begin:finish]


def rows(block: str) -> list[list[str]]:
    """Las filas de datos de las tablas de ``block``: sus celdas, sin la cabecera ni la línea de guiones."""
    found = []
    for line in block.splitlines():
        if not line.startswith("| ") or re.fullmatch(r"\|[ \-|]+\|?", line.strip()):
            continue
        found.append([cell.strip() for cell in line.strip().strip("|").split(" | ")])
    return found[1:] if found and found[0][0] in {"RF", "RNF", "Criterio"} else found


def row_for(table: list[list[str]], prefix: str) -> list[str] | None:
    """La fila cuya primera celda empieza por ``prefix`` (``RF-022-07``…), o ``None``."""
    for cells in table:
        if cells and re.match(re.escape(prefix) + r"(?!\d)", cells[0]):
            return cells
    return None


def problems(text: str, root: Path = ROOT) -> list[str]:
    """Todo lo que la matriz de ``text`` dice mal: requisitos sin fila, ficheros o clases que no existen, requisitos que el fichero citado no cita, hallazgos sin definir y marcadores sin rellenar."""
    found: list[str] = []
    functional = rows(section(text, "### 2.1", "### 2.2"))
    nonfunctional = rows(section(text, "### 2.2", "### 2.3"))
    criteria = rows(section(text, "### 2.3", "\n## 3."))
    for number in FUNCTIONAL:
        identifier = f"RF-022-{number:02d}"
        cells = row_for(functional, identifier)
        if cells is None:
            found.append(f"{identifier}: sin fila en la matriz (§2.1)")
            continue
        pending = number in PENDING_FUNCTIONAL
        found.extend(_check_row(identifier, cells, root, need_files=not pending))
        if pending and "pendiente" not in " ".join(cells).lower():
            found.append(f"{identifier}: sin ficheros y sin decir que está pendiente")
    for number in NONFUNCTIONAL:
        identifier = f"RNF-022-{number:02d}"
        cells = row_for(nonfunctional, identifier)
        if cells is None:
            found.append(f"{identifier}: sin fila en la matriz (§2.2)")
            continue
        found.extend(_check_row(identifier, cells, root, need_files=True))
    for number in CRITERIA:
        identifier = f"CE-022-{number:02d}"
        cells = row_for(criteria, identifier)
        if cells is None:
            found.append(f"{identifier}: sin fila en la matriz (§2.3)")
            continue
        found.extend(_check_row(identifier, cells, root, need_files=number != 9))
        if number == 9 and "pendiente" not in " ".join(cells).lower():
            found.append(f"{identifier}: sin ficheros y sin decir que está pendiente")
    for path in sorted(set(FILE_TOKEN.findall(text))):
        if not (root / path).is_file():
            found.append(f"{path}: el fichero de prueba citado no existe")
    defined = set(FINDING_DEFINITION.findall(text))
    referenced = set(FINDING_REFERENCE.findall(text))
    found.extend(f"{identifier}: hallazgo citado y no definido en §5" for identifier in sorted(referenced - defined))
    if "@@" in text:
        found.append("quedan marcadores «@@» sin rellenar")
    return found


def _check_row(identifier: str, cells: list[str], root: Path, *, need_files: bool) -> list[str]:
    """Los problemas de una fila: cita algún fichero (si hace falta), alguno de ellos cita el identificador y cada clase está definida en alguno de sus ficheros."""
    found: list[str] = []
    joined = " ".join(cells)
    paths = sorted(set(FILE_TOKEN.findall(joined)))
    if need_files and not paths:
        return [f"{identifier}: la fila no cita ninguna prueba"]
    texts = {}
    for path in paths:
        file = root / path
        if file.is_file():
            texts[path] = file.read_text(encoding="utf-8")
    if need_files and not any(identifier in body for body in texts.values()):
        found.append(f"{identifier}: ninguno de los ficheros citados lo cita")
    for name in sorted(set(CLASS_TOKEN.findall(joined))):
        if not any(re.search(rf"^class {name}\b", body, re.MULTILINE) for body in texts.values()):
            found.append(f"{identifier}: la clase {name} no está definida en los ficheros de su fila")
    return found


class MatrixTest(unittest.TestCase):
    """La matriz real de la 022."""

    @classmethod
    def setUpClass(cls) -> None:
        if not docs.docs_available():
            raise unittest.SkipTest("[ENTORNO] sin la carpeta de la documentación (recurso docs)")
        cls.text = docs.with_current_names(docs.read(MATRIX_RELPATH))

    def test_the_matrix_names_every_requirement_and_cites_tests_that_exist(self) -> None:
        """La verificación única nombra los 31 requisitos funcionales, los 9 criterios y los 6 no funcionales, cada fila cita pruebas que existen y que citan lo que prueban, y cada
        clase y cada hallazgo que menciona existen."""
        self.assertEqual(problems(self.text), [])

    def test_the_matrix_has_the_sections_the_task_asks_for(self) -> None:
        """La verificación única trae la matriz, los criterios, lo ejecutado, los hitos, los hallazgos clasificados (a corregir, a decidir y aceptados) y la convergencia propuesta."""
        for heading in ("## 1. Resultado en una página", "### 2.1", "### 2.2", "### 2.3", "## 3. Lo que se ejecutó", "## 4. Hitos", "## 5. Hallazgos",
                        "**(a) Fallos o huecos de código", "**(b) Requieren una decisión", "**(c) Limitaciones aceptadas", "## 6. Convergencia propuesta"):
            with self.subTest(heading=heading):
                self.assertIn(heading, self.text)


class AnalyzerTest(unittest.TestCase):
    """Los controles positivos del analizador: deja pasar una matriz completa y nota lo que debe notar."""

    FILE = "tests/fake/test_fake.py"

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(prefix="gb-matrix-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "tests" / "fake").mkdir(parents=True)
        ids = [f"RF-022-{n:02d}" for n in FUNCTIONAL] + [f"CE-022-{n:02d}" for n in CRITERIA] + [f"RNF-022-{n:02d}" for n in NONFUNCTIONAL]
        (self.root / self.FILE).write_text("# " + " ".join(ids) + "\n\n\nclass FakeTest:\n    pass\n", encoding="utf-8")

    def matrix(self, *, skip_rf: int | None = None, file: str = FILE, klass: str = "FakeTest", finding: str = "") -> str:
        """Una matriz mínima y completa que cita el fichero de mentira (que contiene todos los identificadores y la clase ``FakeTest``)."""
        lines = ["### 2.1", "| RF | Pruebas | Res. | Nota |", "| --- | --- | --- | --- |"]
        lines += [f"| RF-022-{n:02d} | `{file}` (`{klass}`) | ok | {finding} |" for n in FUNCTIONAL if n != skip_rf and n not in PENDING_FUNCTIONAL]
        lines += [f"| RF-022-{n:02d} | pendiente (T65) | pendiente | {finding} |" for n in FUNCTIONAL if n != skip_rf and n in PENDING_FUNCTIONAL]
        lines += ["### 2.2", "| RNF | Presupuesto | Medido | Res. |", "| --- | --- | --- | --- |"]
        lines += [f"| RNF-022-{n:02d} (`{file}`) | x | y | ok |" for n in NONFUNCTIONAL]
        lines += ["### 2.3", "| Criterio | Res. | Dónde |", "| --- | --- | --- |"]
        lines += [f"| CE-022-{n:02d} | ok | `{file}` |" for n in CRITERIA if n != 9]
        lines += ["| CE-022-09 | pendiente (T50) | el ensayo |", "", "## 3. Lo que se ejecutó", "- **A-1 · uno**"]
        return "\n".join(lines) + "\n"

    def test_a_complete_matrix_passes(self) -> None:
        """Una matriz con los 31 requisitos, los 9 criterios (el último, pendiente) y los 6 no funcionales, con un fichero que los cita y la clase que dice, no da ningún problema."""
        self.assertEqual(problems(self.matrix(), self.root), [])

    def test_a_missing_row_a_missing_file_a_missing_class_and_an_undefined_finding_are_noticed(self) -> None:
        """Una fila que falta, un fichero que no existe, una clase que no está, un hallazgo sin definir y un marcador sin rellenar salen cada uno en su lista."""
        self.assertTrue(any("RF-022-07: sin fila" in item for item in problems(self.matrix(skip_rf=7), self.root)))
        self.assertTrue(any("no existe" in item for item in problems(self.matrix(file="tests/fake/no_existe.py"), self.root)))
        self.assertTrue(any("la clase NoExisteTest" in item for item in problems(self.matrix(klass="NoExisteTest"), self.root)))
        self.assertTrue(any("B-9: hallazgo citado y no definido" in item for item in problems(self.matrix(finding="véase B-9"), self.root)))
        self.assertTrue(any("@@" in item for item in problems(self.matrix(finding="@@COMPLETO@@"), self.root)))

    def test_a_file_that_does_not_cite_the_requirement_is_noticed(self) -> None:
        """Si el fichero citado no contiene el identificador de la fila, la fila lo dice: una matriz que apunta a un fichero que no prueba lo que dice no pasa."""
        (self.root / self.FILE).write_text("class FakeTest:\n    pass\n", encoding="utf-8")
        listed = problems(self.matrix(), self.root)
        self.assertTrue(any("RF-022-01: ninguno de los ficheros citados lo cita" in item for item in listed), listed[:3])

    def test_a_pending_requirement_must_say_so_and_cites_no_file(self) -> None:
        """Un requisito pendiente hasta su tarea pasa con una fila que lo dice y sin ficheros, y se nota si la fila no dice que está pendiente (control positivo con uno de mentira: desde la T65 no
        queda ninguno)."""
        identifier = "RF-022-07"
        with mock.patch.object(sys.modules[__name__], "PENDING_FUNCTIONAL", {7}):
            self.assertEqual(problems(self.matrix(), self.root), [])
            broken = self.matrix().replace(f"| {identifier} | pendiente (T65) | pendiente |", f"| {identifier} | nada | nada |")
            self.assertTrue(any(f"{identifier}: sin ficheros y sin decir que está pendiente" in item for item in problems(broken, self.root)))
        self.assertEqual(PENDING_FUNCTIONAL, set(), "la matriz de verdad no tiene ningún requisito pendiente")

    def test_the_parser_reads_rows_and_sections(self) -> None:
        """``section`` corta entre encabezados, ``rows`` salta la cabecera y los guiones y ``row_for`` no confunde un identificador con otro que empieza igual."""
        text = "### 2.1\n| RF | A |\n| --- | --- |\n| RF-022-10 x | `a` |\n### 2.2\n| RNF | A |\n"
        table = rows(section(text, "### 2.1", "### 2.2"))
        self.assertEqual(len(table), 1)
        self.assertIsNone(row_for(table, "RF-022-1"))
        self.assertIsNotNone(row_for(table, "RF-022-10"))
        self.assertEqual(section("nada", "### 2.1", None), "")


if __name__ == "__main__":
    unittest.main()
