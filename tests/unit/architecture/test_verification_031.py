# SPDX-License-Identifier: GPL-3.0-or-later
"""La matriz de la verificación única de la 031 frente al código (spec 031, T37; ``flujo.md`` §10; la forma de ``test_verification_022.py``).

``specs/031-des-escombreras-y-balance/verificacion.md`` dice, requisito a requisito, qué prueba lo cubre y con qué resultado. Estas pruebas la guardan para que no se pudra (como el guardián de
cobertura, ``test_milestone_coverage_031.py``, guarda que cada requisito lo cite una prueba que corre): **la matriz nombra los 24 requisitos funcionales, los 8 criterios de finalización y los 5
requisitos no funcionales; cada fila cita pruebas que existen o dice que está «sin ejecutar», «abierto» o «pendiente» y por qué; cada fichero de prueba que cita existe y cita ese requisito (o ese
criterio); cada clase de prueba que cita está definida en uno de los ficheros de su fila; cada hallazgo que la matriz referencia está definido en su sección de hallazgos; cada hallazgo «a corregir» o
«a decidir» aparece en la convergencia propuesta; el criterio de las personas (CE-031-08) dice que está abierto; y no queda ningún marcador sin rellenar.** El texto de la matriz es de una persona
(o de un agente) y su resultado («✔», «hueco»…) no se comprueba aquí: lo que se comprueba es que no cita lo que no existe.

Este fichero **no cita ningún requisito en el docstring de una prueba**: el guardián de cobertura cuenta esos docstrings y los suyos serían una cobertura de mentira. Sin la carpeta de la
documentación, las comprobaciones sobre el documento real se omiten (recurso ``docs``); los controles positivos del analizador, no.
"""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from tests.support import docs
from tests.support.repo import ROOT

MATRIX_RELPATH = "specs/031-des-escombreras-y-balance/verificacion.md"
FUNCTIONAL = range(1, 25)
CRITERIA = range(1, 9)
NONFUNCTIONAL = range(1, 6)
MUST_BE_OPEN_CRITERIA = frozenset({8})
"""Los criterios que no tienen prueba automática y lo dicen (CE-031-08: el ensayo de una persona de IMGA, del H3 en pantalla): su fila dice «sin ejecutar», «abierto» o «pendiente»."""
OPEN_WORDS = ("sin ejecutar", "abierto", "pendiente")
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
    """La fila cuya primera celda empieza por ``prefix`` (``RF-031-07``…), o ``None``."""
    for cells in table:
        if cells and re.match(re.escape(prefix) + r"(?!\d)", cells[0]):
            return cells
    return None


def says_open(cells: list[str]) -> bool:
    """Si la fila dice que lo suyo está «sin ejecutar», «abierto» o «pendiente»."""
    joined = " ".join(cells).lower()
    return any(word in joined for word in OPEN_WORDS)


def problems(text: str, root: Path = ROOT) -> list[str]:
    """Todo lo que la matriz de ``text`` dice mal: requisitos sin fila, filas sin prueba y sin decir que están abiertas, ficheros o clases que no existen, requisitos que el fichero citado no cita,
    hallazgos sin definir o ausentes de la convergencia y marcadores sin rellenar."""
    found: list[str] = []
    functional = rows(section(text, "### 2.1", "### 2.2"))
    nonfunctional = rows(section(text, "### 2.2", "### 2.3"))
    criteria = rows(section(text, "### 2.3", "\n## 3."))
    for number in FUNCTIONAL:
        found.extend(_requirement(f"RF-031-{number:02d}", functional, "§2.1", root, must_be_open=False))
    for number in NONFUNCTIONAL:
        found.extend(_requirement(f"RNF-031-{number:02d}", nonfunctional, "§2.2", root, must_be_open=False))
    for number in CRITERIA:
        found.extend(_requirement(f"CE-031-{number:02d}", criteria, "§2.3", root, must_be_open=number in MUST_BE_OPEN_CRITERIA))
    for path in sorted(set(FILE_TOKEN.findall(text))):
        if not (root / path).is_file():
            found.append(f"{path}: el fichero de prueba citado no existe")
    defined = set(FINDING_DEFINITION.findall(text))
    referenced = set(FINDING_REFERENCE.findall(text))
    found.extend(f"{identifier}: hallazgo citado y no definido en §5" for identifier in sorted(referenced - defined))
    convergence = section(text, "## 6. Convergencia propuesta", "\n## 7.")
    for identifier in sorted(defined):
        if identifier[0] in "AB" and identifier not in convergence:
            found.append(f"{identifier}: hallazgo a corregir o a decidir que la convergencia propuesta (§6) no menciona")
    if "@@" in text:
        found.append("quedan marcadores «@@» sin rellenar")
    return found


def _requirement(identifier: str, table: list[list[str]], where: str, root: Path, *, must_be_open: bool) -> list[str]:
    """Los problemas de la fila de ``identifier``: existe, cita pruebas (o dice que está abierta) y, si debe estar abierta, lo dice."""
    cells = row_for(table, identifier)
    if cells is None:
        return [f"{identifier}: sin fila en la matriz ({where})"]
    found = _check_row(identifier, cells, root)
    if must_be_open and not says_open(cells):
        found.append(f"{identifier}: sin prueba automática y sin decir que está sin ejecutar, abierto o pendiente")
    return found


def _check_row(identifier: str, cells: list[str], root: Path) -> list[str]:
    """Los problemas de una fila: cita algún fichero (o dice que está abierta), alguno de ellos cita el identificador y cada clase está definida en alguno de sus ficheros."""
    found: list[str] = []
    joined = " ".join(cells)
    paths = sorted(set(FILE_TOKEN.findall(joined)))
    if not paths:
        return [] if says_open(cells) else [f"{identifier}: la fila no cita ninguna prueba y no dice que está sin ejecutar, abierta o pendiente"]
    texts = {}
    for path in paths:
        file = root / path
        if file.is_file():
            texts[path] = file.read_text(encoding="utf-8")
    if not any(identifier in body for body in texts.values()):
        found.append(f"{identifier}: ninguno de los ficheros citados lo cita")
    for name in sorted(set(CLASS_TOKEN.findall(joined))):
        if not any(re.search(rf"^class {name}\b", body, re.MULTILINE) for body in texts.values()):
            found.append(f"{identifier}: la clase {name} no está definida en los ficheros de su fila")
    return found


class MatrixTest(unittest.TestCase):
    """La matriz real de la 031."""

    @classmethod
    def setUpClass(cls) -> None:
        if not docs.docs_available():
            raise unittest.SkipTest("[ENTORNO] sin la carpeta de la documentación (recurso docs)")
        cls.text = docs.with_current_names(docs.read(MATRIX_RELPATH))

    def test_the_matrix_names_every_requirement_and_cites_tests_that_exist(self) -> None:
        """La verificación única nombra los 24 requisitos funcionales, los 8 criterios y los 5 no funcionales, cada fila cita pruebas que existen y que citan lo que prueban (o dice que está abierta),
        y cada clase y cada hallazgo que menciona existen."""
        self.assertEqual(problems(self.text), [])

    def test_the_matrix_has_the_sections_the_task_asks_for(self) -> None:
        """La verificación única trae la matriz, los criterios, lo ejecutado, los hitos, los hallazgos clasificados (a corregir, a decidir y aceptados), la convergencia propuesta y lo que no se pudo
        ejecutar."""
        for heading in ("## 1. Resultado en una página", "### 2.1", "### 2.2", "### 2.3", "## 3. Lo que se ejecutó", "## 4. Hitos", "## 5. Hallazgos",
                        "**(a) Fallos o huecos de código", "**(b) Requieren una decisión", "**(c) Limitaciones aceptadas", "## 6. Convergencia propuesta", "## 7. Lo que no se pudo ejecutar"):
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
        ids = [f"RF-031-{n:02d}" for n in FUNCTIONAL] + [f"CE-031-{n:02d}" for n in CRITERIA] + [f"RNF-031-{n:02d}" for n in NONFUNCTIONAL]
        (self.root / self.FILE).write_text("# " + " ".join(ids) + "\n\n\nclass FakeTest:\n    pass\n", encoding="utf-8")

    def matrix(self, *, skip_rf: int | None = None, file: str = FILE, klass: str = "FakeTest", finding: str = "", open_rf: int | None = None, ce8: str = "sin ejecutar (T38) | el ensayo",
               convergence: str = "- **A-1** y **B-1**") -> str:
        """Una matriz mínima y completa que cita el fichero de mentira (que contiene todos los identificadores y la clase ``FakeTest``)."""
        lines = ["### 2.1", "| RF | Pruebas | Res. | Nota |", "| --- | --- | --- | --- |"]
        for n in FUNCTIONAL:
            if n == skip_rf:
                continue
            if n == open_rf:
                lines.append(f"| RF-031-{n:02d} | nada | nada | {finding} |")
            else:
                lines.append(f"| RF-031-{n:02d} | `{file}` (`{klass}`) | ok | {finding} |")
        lines += ["### 2.2", "| RNF | Presupuesto | Medido | Res. |", "| --- | --- | --- | --- |"]
        lines += [f"| RNF-031-{n:02d} (`{file}`) | x | y | ok |" for n in NONFUNCTIONAL]
        lines += ["### 2.3", "| Criterio | Res. | Dónde |", "| --- | --- | --- |"]
        lines += [f"| CE-031-{n:02d} | ok | `{file}` |" for n in CRITERIA if n != 8]
        lines += [f"| CE-031-08 | {ce8} |", "", "## 3. Lo que se ejecutó", "- **A-1 · uno**", "- **B-1 · dos**", "- **C-1 · tres**", "", "## 6. Convergencia propuesta", convergence, "", "## 7. Lo que no se pudo ejecutar"]
        return "\n".join(lines) + "\n"

    def test_a_complete_matrix_passes(self) -> None:
        """Una matriz con los 24 requisitos, los 8 criterios (el último, sin ejecutar) y los 5 no funcionales, con un fichero que los cita y la clase que dice, no da ningún problema."""
        self.assertEqual(problems(self.matrix(), self.root), [])

    def test_a_missing_row_a_missing_file_a_missing_class_and_an_undefined_finding_are_noticed(self) -> None:
        """Una fila que falta, un fichero que no existe, una clase que no está, un hallazgo sin definir y un marcador sin rellenar salen cada uno en su lista."""
        self.assertTrue(any("RF-031-07: sin fila" in item for item in problems(self.matrix(skip_rf=7), self.root)))
        self.assertTrue(any("no existe" in item for item in problems(self.matrix(file="tests/fake/no_existe.py"), self.root)))
        self.assertTrue(any("la clase NoExisteTest" in item for item in problems(self.matrix(klass="NoExisteTest"), self.root)))
        self.assertTrue(any("B-9: hallazgo citado y no definido" in item for item in problems(self.matrix(finding="véase B-9"), self.root)))
        self.assertTrue(any("@@" in item for item in problems(self.matrix(finding="@@COMPLETO@@"), self.root)))

    def test_a_file_that_does_not_cite_the_requirement_is_noticed(self) -> None:
        """Si el fichero citado no contiene el identificador de la fila, la fila lo dice: una matriz que apunta a un fichero que no prueba lo que dice no pasa."""
        (self.root / self.FILE).write_text("class FakeTest:\n    pass\n", encoding="utf-8")
        listed = problems(self.matrix(), self.root)
        self.assertTrue(any("RF-031-01: ninguno de los ficheros citados lo cita" in item for item in listed), listed[:3])

    def test_a_row_without_a_test_must_say_it_is_open(self) -> None:
        """Una fila sin ninguna prueba solo pasa si dice «sin ejecutar», «abierto» o «pendiente»; sin decirlo, se nota; y el criterio de las personas tiene que decirlo siempre."""
        listed = problems(self.matrix(open_rf=7), self.root)
        self.assertTrue(any("RF-031-07: la fila no cita ninguna prueba" in item for item in listed), listed[:3])
        said = self.matrix(open_rf=7).replace("| RF-031-07 | nada | nada |", "| RF-031-07 | abierto: sin datos | abierto |")
        self.assertEqual(problems(said, self.root), [])
        silent = self.matrix(ce8=f"ok | `{self.FILE}`")
        self.assertTrue(any("CE-031-08: sin prueba automática y sin decir" in item for item in problems(silent, self.root)))

    def test_a_finding_to_fix_or_to_decide_must_be_in_the_convergence(self) -> None:
        """Un hallazgo «a corregir» (A) o «a decidir» (B) que la convergencia propuesta no menciona se nota; uno aceptado (C) no hace falta que esté."""
        listed = problems(self.matrix(convergence="- nada"), self.root)
        self.assertTrue(any("A-1: hallazgo a corregir o a decidir" in item for item in listed), listed)
        self.assertTrue(any("B-1: hallazgo a corregir o a decidir" in item for item in listed), listed)
        self.assertFalse(any("C-1" in item for item in listed), listed)

    def test_the_parser_reads_rows_and_sections(self) -> None:
        """``section`` corta entre encabezados, ``rows`` salta la cabecera y los guiones y ``row_for`` no confunde un identificador con otro que empieza igual."""
        text = "### 2.1\n| RF | A |\n| --- | --- |\n| RF-031-10 x | `a` |\n### 2.2\n| RNF | A |\n"
        table = rows(section(text, "### 2.1", "### 2.2"))
        self.assertEqual(len(table), 1)
        self.assertIsNone(row_for(table, "RF-031-1"))
        self.assertIsNotNone(row_for(table, "RF-031-10"))
        self.assertEqual(section("nada", "### 2.1", None), "")


if __name__ == "__main__":
    unittest.main()
