# SPDX-License-Identifier: GPL-3.0-or-later
"""Qué deja la 022 en el «verde» y qué en el paso «hito» (spec 022, T21; RNF-022-07; plan 022 §7.1, §7.4 y §7.5).

La comprobación de cada tarea (``tools/check.py``) tiene que costar poco (RNF-001-01) y la 022 prometió ≈ +10 s (plan 022 §7.4, P-15): las pruebas de la 022 que montan rejillas de 400.000 celdas,
un proyecto en la rejilla de 2 m o pasan de 1 s son ``milestone_*.py`` (el «verde» no los descubre y los ejecuta el paso «hito» de ``--completo``; la publicación lo pide siempre). Estas pruebas
guardan el trato, como las de la 018 (``test_milestone_coverage_018.py``, que no se toca): **cada requisito de la 022 tiene al menos una prueba en el «verde» que corre y comprueba algo** (E-6 de
la 016: una prueba omitida de forma incondicional o sin ninguna aserción no cuenta) y lo que lleva cada hito **lo cita** (y cita requisitos que existen).

**Este guardián crece con la 022.** En la T21 (el H1, sin proyecto) solo están hechos los requisitos del motor de fases y de avances; los de las cifras, las órdenes, las capas, el CSV y la
interfaz llegan con sus tareas (T22 a T44). Los que aún no tienen tarea hecha están en :data:`PENDING`, **con la tarea que los cierra**, y no se les exige prueba. La regla que lo mantiene
honesto: **un requisito de :data:`PENDING` que ya tiene prueba en el «verde» se quita de ahí** (la prueba ``test_a_pending_requirement_that_already_has_a_test_is_removed`` lo exige), de modo que el
guardián solo se estrecha; estuvo vacío desde la T39 y la spec 0.4 añadió el RF-022-31, que cierra la T65 (lo que cierra el H3 en pantalla no es un RF de este guardián).

**Lo que la T63 movió al hito** (B-2, DIFF-022g; plan 022 §7.4, errata del 28/11/2026; :class:`MovedToMilestoneTest`): las clases con proyecto más pesadas de la 022 (``test_advance_reproduce``, ``test_advance_create``,
``test_advance_export``, ``test_advance_tonnage_op``, ``test_phases_check``, ``test_advance_steps``, ``test_phases_topology``, ``test_advance_prepare`` y ``test_advance_card``: ≈ 124 s de módulos a solas) pasaron a
``milestone_*.py`` para que el «verde» de la 022 no pase de ≈ +15 s. Este guardián **cuenta solo lo que corre en el «verde»** (``green_tests``), así que lo movido no cuenta como cobertura rápida: lo que **no necesita
proyecto** de cada fichero se quedó en su ``test_X.py`` (``PureTest``, ``FindingTest``, ``PureRenderTest``, ``MessagesTest``; y en las de las fases, todo lo que no es la batería o las rejillas de 400.000 celdas) y sigue
citando sus requisitos. Y una clase movida no vuelve al «verde», se descubre con el patrón del hito y no pierde la cita de ningún requisito (``MOVED``).

**El guardián de rendimiento** (T45, :class:`PerformanceCoverageTest`; P-15): cada RNF-022-01 a RNF-022-06 lo cita el docstring de una prueba que corre y comprueba algo de ``tests/rendimiento`` (las
``test_*.py`` y, en ``tests/rendimiento/blender``, las ``perf_*.py``, que son las que ejecuta el paso «rendimiento» de ``tools/check.py --rendimiento``: nunca el «verde», que no debe cargar con ellas),
y los presupuestos de esas pruebas son **los de la spec** (5 s, 60 s y 120 s, 1 s, 2 s, 10 s, 25 MiB, 0,2 s, 1,5 GB, 0,5 s y 5 ms): relajar uno para que una medida pase rompe esta prueba, y cambiar
una cifra de la spec es un diff de la spec, no un retoque de la prueba.
"""

import ast
import fnmatch
import re
import tempfile
import unittest
from collections.abc import Iterable
from pathlib import Path

from tests.support import res_perf
from tests.support.repo import ROOT
from tests.unit.design import test_milestone_coverage as green015
from tests.unit.design.test_milestone_coverage_016 import running_tests

ALL_REQUIREMENTS = range(1, 32)
"""Los RF-022-01 a RF-022-31 de la spec (0.4: el 31, «Traer las pistas al avance siguiente…», es nuevo)."""
PENDING: dict[int, str] = {}
"""Los requisitos cuya tarea aún no está hecha, con el porqué: no se les exige prueba en el «verde» (se quitan al tener una, ``RF-022-nn``). **Ninguno desde la T65** (el RF-022-31, «Traer las pistas
al avance siguiente…», la orden nueva de la spec 0.4, DIFF-022c, ya tiene sus pruebas)."""
REQUIREMENTS = [number for number in ALL_REQUIREMENTS if number not in PENDING]
"""Los RF-022-nn a los que se exige una prueba rápida en el «verde»."""
CITATION = re.compile(r"\bRF-022-(\d\d)\b")


def cited_requirements(paths: Iterable[Path]) -> set[int]:
    """Los números de ``RF-022-nn`` que cita el docstring de alguna prueba de ``paths`` que corre y comprueba algo (:func:`running_tests` de la 016: sin una omisión incondicional y con al
    menos una aserción)."""
    cited: set[int] = set()
    for path in paths:
        if "RF-022-" not in path.read_text(encoding="utf-8"):
            continue
        for docstring in running_tests(path).values():
            cited.update(int(number) for number in CITATION.findall(docstring))
    return cited


def missing_requirements(paths: Iterable[Path]) -> list[str]:
    """Los ``RF-022-nn`` exigidos (:data:`REQUIREMENTS`) que no cita el docstring de ninguna prueba de ``paths`` que corre y comprueba algo."""
    cited = cited_requirements(paths)
    return [f"RF-022-{number:02d}" for number in REQUIREMENTS if number not in cited]


EVERY_RF = ", ".join(f"RF-022-{number:02d}" for number in ALL_REQUIREMENTS)


def green_tests() -> list[Path]:
    return [path for path in green015._files("test*.py")
            if path != Path(__file__).resolve()]  # este fichero cita los 30 requisitos en sus docstrings: no es una prueba de ninguno


class MilestoneCoverage022Test(unittest.TestCase):
    def test_every_requirement_done_so_far_has_a_test_in_the_green(self) -> None:
        """RNF-022-07, RF-022-01 a RF-022-30 (salvo los de PENDING): cada requisito de la 022 cuya tarea está hecha lo cita el docstring de al menos una prueba que descubre el «verde» (``test*.py`` de
        ``tests/unit``, ``tests/blender`` y ``tests/referencia``) **y que corre y comprueba algo**: lo que pasó a ``milestone_*.py`` no deja un requisito sin prueba rápida."""
        self.assertEqual(missing_requirements(green_tests()), [], "requisitos de la 022 sin ninguna prueba en el «verde»")

    def test_a_pending_requirement_that_already_has_a_test_is_removed(self) -> None:
        """RNF-022-07: lo pendiente solo disminuye: un requisito de PENDING que ya cita una prueba del «verde» que corre y comprueba algo se quita de la lista (si no, el guardián dejaría de exigirlo
        y una prueba que se borre después no se notaría)."""
        covered = sorted(number for number in cited_requirements(green_tests()) if number in PENDING)
        self.assertEqual(covered, [], "quita estos requisitos de PENDING en tests/unit/architecture/test_milestone_coverage_022.py: " + ", ".join(f"RF-022-{n:02d}" for n in covered))

    def test_the_pending_list_names_only_requirements_that_exist_and_the_task_that_closes_them(self) -> None:
        """RNF-022-07: PENDING solo nombra RF-022-01 a RF-022-31, cada uno con el texto de su requisito y la tarea que lo cierra, y los exigidos más los pendientes son los 31."""
        self.assertTrue(set(PENDING) <= set(ALL_REQUIREMENTS))
        for number, reason in PENDING.items():
            self.assertTrue(reason.startswith(f"RF-022-{number:02d} "), reason)
            self.assertRegex(reason, r"\bT\d\d\b")
        self.assertEqual(sorted(REQUIREMENTS + list(PENDING)), list(ALL_REQUIREMENTS))
        self.assertTrue(REQUIREMENTS, "el guardián no exige nada")

    def test_the_milestones_of_the_022_cite_their_requirements(self) -> None:
        """RNF-022-07: cada ``milestone_*.py`` que cita la 022 cita solo requisitos que existen (``RF-022-01`` a ``RF-022-31``): un número de más es un error de copia y dejaría el hito sin el
        requisito que de verdad prueba; y el H1 (``milestone_plan_h1.py``) existe y cita los del motor de fases y de avances."""
        milestones = [path for path in green015._files("milestone_*.py") if "RF-022-" in path.read_text(encoding="utf-8")]
        self.assertTrue(milestones, "ningún hito cita la 022")
        for path in milestones:
            with self.subTest(hito=path.relative_to(ROOT).as_posix()):
                text = path.read_text(encoding="utf-8")
                unknown = sorted(int(number) for number in CITATION.findall(text) if int(number) not in ALL_REQUIREMENTS)
                self.assertEqual(unknown, [], "requisitos que la spec no tiene")
        h1 = ROOT / "tests" / "unit" / "reserves" / "milestone_plan_h1.py"
        self.assertTrue(h1.is_file(), "falta el hito H1 de la 022")
        cited = {int(number) for number in CITATION.findall(h1.read_text(encoding="utf-8"))}
        self.assertTrue({1, 4, 6, 7, 11, 12, 15, 16, 18, 19, 20, 21} <= cited, sorted(cited))

    def test_the_h2_of_the_022_exists_and_cites_the_requirements_it_proves_in_blender(self) -> None:
        """RNF-022-07, RF-022-01 a RF-022-25 y RF-022-29 (T34): el hito H2 (``tests/blender/milestone_plan_h2.py``: E1 a E6 en ``blender -b`` con un proyecto, las funciones del dominio y lo que registra
        la extensión) existe y cita los requisitos de las fases (RF-022-01 a 07), de los avances (RF-022-08 a 12, 14 a 17, 19 y 20), de sus cifras y su procedencia (RF-022-22, RF-022-23 y
        RF-022-25: recalcular, congelar y reproducir) y de la cancelación (RF-022-29); **ninguno de los pendientes** (capas, CSV, menú y fichas: RF-022-26 a 28 y 30, de las tareas T35 a T39)."""
        h2 = ROOT / "tests" / "blender" / "milestone_plan_h2.py"
        self.assertTrue(h2.is_file(), "falta el hito H2 de la 022")
        cited = {int(number) for number in CITATION.findall(h2.read_text(encoding="utf-8"))}
        self.assertTrue({1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 19, 20, 22, 23, 25, 29} <= cited, sorted(cited))
        self.assertEqual(sorted(cited & set(PENDING)), [], "el H2 no prueba lo que sigue pendiente")


RESERVES = ROOT / "tests" / "unit" / "reserves"
MOVED: dict[str, tuple[tuple[str, ...], frozenset[int], frozenset[int]]] = {
    "advance_reproduce": (("RecomputeTest", "EveryInputTest", "FixTest", "FreezeTest"), frozenset({9, 13, 14, 25}), frozenset({14, 20, 25})),
    "advance_create": (("CreatedTest", "DeterminismTest", "RejectTest", "RoundTripTest", "StaleFieldTest", "StaleGeometryTest"), frozenset({12, 13, 14, 15, 25, 26, 29}), frozenset()),
    "advance_export": (("ReportDataTest", "CsvTest", "GuardTest", "PlansTest", "StaleTest"), frozenset({12, 20, 23, 25, 27}), frozenset({27})),
    "advance_tonnage_op": (("FlowTest", "TwoPlansTest", "CancelTest", "AskAgainTest"), frozenset({20, 22, 25, 29}), frozenset({20, 22, 25})),
    "phases_check": (("FalseGapsTest",), frozenset(), frozenset({5})),
    "advance_steps": (("CalculateTest", "CloseTest", "RejectionTest"), frozenset({10, 12, 13, 15, 18, 19, 20, 24, 29}), frozenset({18})),
    "phases_topology": (("RuggedBoundariesTest", "RandomBatteryTest", "TwentyPhasesTest"), frozenset(), frozenset({6})),
    "advance_prepare": (("PrepareTest", "FineGridTest", "LooseUnitTest", "NoColumnTest", "NoDensityTest"), frozenset({8, 10, 12, 13, 14, 16, 22, 25}), frozenset()),
    "advance_card": (("PhaseCardTest", "AdvanceCardTest", "NoCalculationTest", "StaleCardTest"), frozenset({7, 12, 14, 17, 25, 30}), frozenset({14, 17, 30})),
}
"""Lo que la T63 movió al paso «hito» (B-2, DIFF-022g): por cada ``test_X.py`` de ``tests/unit/reserves``, las clases con proyecto (o de rejillas de 400.000 celdas) que pasaron a ``milestone_X.py``, los RF-022-nn que
sigue citando el hito y los que cita lo que se quedó en ``test_X.py`` (vacío si el fichero se fue entero)."""
MILESTONE_FOLDER = "tests/unit"
MILESTONE_PATTERN = "milestone_*.py"
GREEN_PATTERN = "test*.py"


def defined_classes(path: Path) -> set[str]:
    """Los nombres de las clases de nivel de módulo de ``path`` (sin ejecutarlo)."""
    return {node.name for node in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(node, ast.ClassDef)}


class MovedToMilestoneTest(unittest.TestCase):
    """RNF-022-07 (T63; B-2, DIFF-022g): las clases pesadas de la 022 están en el paso «hito», no en el «verde», y no pierden pruebas ni requisitos."""

    def test_the_heavy_classes_are_in_a_milestone_file_that_the_milestone_step_finds_and_the_green_does_not(self) -> None:
        """RNF-022-07: cada clase pesada que movió la T63 la define un ``milestone_X.py`` de ``tests/unit/reserves`` (que casa el patrón del paso «hito» y no el del «verde») y **no** su ``test_X.py``: ni
        vuelve al «verde» ni corre dos veces."""
        for name, (heavy, _, _) in MOVED.items():
            with self.subTest(fichero=name):
                milestone = RESERVES / f"milestone_{name}.py"
                green = RESERVES / f"test_{name}.py"
                self.assertTrue(milestone.is_file(), f"falta {milestone.name}")
                self.assertTrue(fnmatch.fnmatch(milestone.name, MILESTONE_PATTERN), "no casa el patrón del paso «hito»")
                self.assertFalse(fnmatch.fnmatch(milestone.name, GREEN_PATTERN), "el «verde» lo descubriría")
                self.assertEqual(sorted(set(heavy) - defined_classes(milestone)), [], f"clases pesadas que {milestone.name} no define")
                if green.is_file():
                    self.assertTrue(fnmatch.fnmatch(green.name, GREEN_PATTERN))
                    self.assertEqual(sorted(set(heavy) & defined_classes(green)), [], f"clases pesadas que han vuelto a {green.name}, en el «verde»")

    def test_the_milestone_step_discovers_them_from_tests_unit_with_that_pattern(self) -> None:
        """RNF-022-07: el paso «hito» de ``tools/check.py`` busca ``milestone_*.py`` en ``tests/unit`` (y en ``tests/blender``), así que los ficheros movidos corren con ``--completo``; si el patrón o la carpeta
        cambian, lo movido dejaría de ejecutarse sin que nadie lo note."""
        discovery = (ROOT / "tools" / "gbtools" / "discovery.py").read_text(encoding="utf-8")
        check = (ROOT / "tools" / "check.py").read_text(encoding="utf-8")
        self.assertIn(f'MILESTONE_PATTERN = "{MILESTONE_PATTERN}"', discovery)
        self.assertIn(f'MILESTONE_UNIT_FOLDER = "{MILESTONE_FOLDER}"', check)
        self.assertIn("MILESTONE_PATTERN", check.split("def _milestone", 1)[1].split("def _performance", 1)[0])

    def test_what_moved_keeps_the_requirements_it_cited(self) -> None:
        """RNF-022-07, RF-022-01 a RF-022-30: el ``milestone_X.py`` de lo movido sigue citando (en una prueba que corre y comprueba algo) los RF-022-nn que citaba, y lo que se quedó en el «verde» cita los suyos:
        mover no hace perder la cita de ningún requisito."""
        for name, (_, in_milestone, in_green) in MOVED.items():
            with self.subTest(fichero=name):
                self.assertTrue(in_milestone <= cited_requirements([RESERVES / f"milestone_{name}.py"]), "el hito perdió una cita")
                if in_green:
                    green = RESERVES / f"test_{name}.py"
                    self.assertTrue(green.is_file(), f"falta {green.name}: lo que no necesita proyecto se queda en el «verde»")
                    self.assertTrue(in_green <= cited_requirements([green]), "el «verde» perdió una cita")
                    self.assertIn(green, green_tests())

    def test_every_requirement_that_a_moved_file_cited_still_has_a_fast_test(self) -> None:
        """RNF-022-07, RF-022-01 a RF-022-30: cada requisito que citaba un fichero movido sigue teniendo una prueba que corre en el «verde» (``green_tests``: ni los ``milestone_*.py`` cuentan): la cobertura rápida
        no se apoya en lo que se movió."""
        cited_by_moved = set().union(*(milestone | green for _, milestone, green in MOVED.values()))
        self.assertEqual(sorted(number for number in cited_by_moved if number in REQUIREMENTS and number not in cited_requirements(green_tests())), [])


NONFUNCTIONAL = range(1, 7)
"""Los RNF-022-01 a RNF-022-06 de la spec (§5)."""
RNF_CITATION = re.compile(r"\bRNF-022-(\d\d)\b")
PERFORMANCE_FOLDER = ROOT / "tests" / "rendimiento"
MIB = 1024**2
BUDGETS: dict[str, dict[str, float]] = {
    "tests/rendimiento/res/test_plan_perf.py": {
        "PHASES_BUDGET_S": 5.0, "LOCAL_BUDGET_S": 60.0, "NET_BUDGET_S": 120.0, "PROGRESS_GAP_S": 1.0, "CANCEL_BUDGET_S": 2.0, "ADVANCE_BUDGET_S": 10.0, "DISK_BUDGET_BYTES": 25 * MIB,
        "CALL_BUDGET_S": 0.2, "MEMORY_BUDGET_BYTES": int(1.5 * 1024**3), "VERTICES_LIMIT": 50_000.0},
    "tests/rendimiento/blender/perf_res.py": {"PANEL_BUDGET_S": 0.5, "REDRAW_BUDGET_S": 0.005},
    "tests/rendimiento/blender/perf_plan.py": {"OPENING_BUDGET_S": 2.0},
}
"""Los presupuestos de las pruebas de rendimiento de la 022, **los de la spec** (§5): RNF-022-01 (5 s, ≤ 50.000 vértices), RNF-022-02 (60 s en disco local, 120 s en ``Z:``, progreso cada 1 s, Esc
en 2 s), RNF-022-03 (10 s y 25 MiB por avance), RNF-022-05 (0,2 s por llamada), RNF-022-06 (1,5 GB) y RNF-022-04 (0.4, DIFF-022e: abrir la ventana con ≈ 88.600 filas ≤ 2 s en ``perf_plan.py``; filtrar
≤ 0,5 s y redibujo ≤ 5 ms, los de ``perf_res.py`` de la 011, que ``perf_plan.py`` reutiliza)."""


def performance_files() -> list[Path]:
    """Lo que ejecuta el paso «rendimiento» de ``tools/check.py``: las ``test_*.py`` de ``tests/rendimiento`` y las ``perf_*.py`` de ``tests/rendimiento/blender``."""
    found = []
    for path in sorted(PERFORMANCE_FOLDER.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        if path.parent.name == "blender" and path.name.startswith("perf_") or path.parent.name != "blender" and path.name.startswith("test_"):
            found.append(path)
    return found


def missing_budgets(paths: Iterable[Path]) -> list[str]:
    """Los ``RNF-022-nn`` (:data:`NONFUNCTIONAL`) que no cita el docstring de ninguna prueba de ``paths`` que corre y comprueba algo."""
    cited: set[int] = set()
    for path in paths:
        if "RNF-022-" not in path.read_text(encoding="utf-8"):
            continue
        for docstring in running_tests(path).values():
            cited.update(int(number) for number in RNF_CITATION.findall(docstring))
    return [f"RNF-022-{number:02d}" for number in NONFUNCTIONAL if number not in cited]


def module_constants(path: Path) -> dict[str, float]:
    """Las constantes numéricas de nivel de módulo de ``path`` (``NOMBRE = 5.0``, ``25 * pp.MIB``, ``int(1.5 * 1024**3)``), sin importarlo: ``pp.MIB`` vale 1 MiB."""
    def value(node: ast.expr) -> float | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return float(node.value)
        if isinstance(node, ast.Attribute) and node.attr == "MIB":
            return float(MIB)
        if isinstance(node, ast.BinOp):
            left, right = value(node.left), value(node.right)
            if left is None or right is None:
                return None
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Pow):
                return left**right
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "int" and len(node.args) == 1:
            inner = value(node.args[0])
            return None if inner is None else float(int(inner))
        return None

    found: dict[str, float] = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            number = value(node.value)
            if number is not None:
                found[node.targets[0].id] = number
    return found


class PerformanceCoverageTest(unittest.TestCase):
    """El guardián de rendimiento de la 022 (T45): cada RNF tiene su prueba, la ejecuta el paso «rendimiento» y sus presupuestos son los de la spec."""

    def test_every_nonfunctional_requirement_has_a_performance_test_that_runs(self) -> None:
        """RNF-022-01, RNF-022-02, RNF-022-03, RNF-022-04, RNF-022-05, RNF-022-06: cada RNF-022-01 a RNF-022-06 lo cita el docstring de al menos una prueba de ``tests/rendimiento`` (``test_*.py``,
        y en ``tests/rendimiento/blender`` las ``perf_*.py``) **que corre y comprueba algo** (E-6 de la 016: sin una omisión incondicional y con una aserción)."""
        files = performance_files()
        self.assertIn(PERFORMANCE_FOLDER / "res" / "test_plan_perf.py", files)
        self.assertIn(PERFORMANCE_FOLDER / "blender" / "perf_plan.py", files)
        self.assertEqual(missing_budgets(files), [], "requisitos no funcionales de la 022 sin ninguna prueba de rendimiento")

    def test_the_performance_step_of_check_runs_those_files_and_the_green_does_not(self) -> None:
        """RNF-022-01, RNF-022-02, RNF-022-03, RNF-022-04, RNF-022-05, RNF-022-06: el paso «rendimiento» de ``tools/check.py`` descubre ``test_*.py`` en ``tests/rendimiento`` y ``perf_*.py`` en
        ``tests/rendimiento/blender`` (lo que usa la 022), y ninguna de ellas está en las carpetas del «verde» (``tests/unit``, ``tests/blender``, ``tests/referencia``): las pruebas pesadas no
        cargan con el «verde» (P-15)."""
        text = (ROOT / "tools" / "check.py").read_text(encoding="utf-8")
        self.assertIn('ctx.unittest("tests/rendimiento", pattern="test_*.py"', text)
        self.assertIn('ctx.blender_tests("tests/rendimiento/blender", pattern="perf_*.py"', text)
        for path in performance_files():
            relative = path.relative_to(ROOT).as_posix()
            self.assertFalse(any(relative.startswith(folder + "/") for folder in green015.VERDE_FOLDERS), relative)

    def test_the_budgets_of_the_performance_tests_are_those_of_the_spec(self) -> None:
        """RNF-022-01, RNF-022-02, RNF-022-03, RNF-022-04, RNF-022-05, RNF-022-06: los presupuestos de las pruebas de rendimiento son los de la spec (:data:`BUDGETS`): ninguno se relaja para que
        pase una medida (5 s; 60 s y 120 s, 1 s y 2 s; 10 s y 25 MiB; 0,5 s y 5 ms; 0,2 s; 1,5 GB)."""
        for relative, expected in BUDGETS.items():
            with self.subTest(fichero=relative):
                found = module_constants(ROOT / relative)
                for name, value in expected.items():
                    self.assertEqual(found.get(name), value, f"{name} de {relative}")
        plan = (PERFORMANCE_FOLDER / "blender" / "perf_plan.py").read_text(encoding="utf-8")
        self.assertIn("PANEL_BUDGET_S = base.PANEL_BUDGET_S", plan)
        self.assertIn("REDRAW_BUDGET_S = base.REDRAW_BUDGET_S", plan)
        self.assertNotIn("KNOWN_OPENING_LIMIT_S", plan, "abrir ya no tiene un «límite conocido»: tiene el presupuesto de la spec (DIFF-022e)")
        self.assertIn("budget_problems(", plan)

    def test_opening_the_table_with_the_combinations_is_over_budget_at_two_point_one_seconds(self) -> None:
        """RNF-022-04 (DIFF-022e): con las 18.000 combinaciones (≈ 88.600 filas presentadas) abrir la ventana ≤ 2 s, filtrar ≤ 0,5 s y redibujar ≤ 5 ms: 2,1 s al abrir falla (y solo eso), 2,0 s pasa, y
        un filtro de 0,6 s o un redibujo de 6 ms también fallan; la función es la que usa ``perf_plan.py`` (los controles positivos del presupuesto)."""
        opening = module_constants(PERFORMANCE_FOLDER / "blender" / "perf_plan.py")["OPENING_BUDGET_S"]
        base = module_constants(PERFORMANCE_FOLDER / "blender" / "perf_res.py")
        budgets = {"abrir": opening, "filtrar": base["PANEL_BUDGET_S"], "redibujar": base["REDRAW_BUDGET_S"]}
        self.assertEqual(budgets, {"abrir": 2.0, "filtrar": 0.5, "redibujar": 0.005})
        self.assertEqual(res_perf.budget_problems({"abrir": 2.1, "filtrar": 0.1, "redibujar": 0.001}, budgets), ["abrir"])
        self.assertEqual(res_perf.budget_problems({"abrir": 2.0, "filtrar": 0.5, "redibujar": 0.005}, budgets), [])
        self.assertEqual(res_perf.budget_problems({"abrir": 1.4, "filtrar": 0.6, "redibujar": 0.006}, budgets), ["filtrar", "redibujar"])
        self.assertEqual(res_perf.budget_problems({"abrir": 1.4}, budgets), ["filtrar", "redibujar"], "lo que no se midió no cumple")

    def test_the_budget_guardian_notices_a_missing_requirement_and_a_relaxed_budget(self) -> None:
        """RNF-022-01, RNF-022-06: sin una prueba que cite RNF-022-06 el guardián lo echa en falta, y una constante cambiada no coincide con la de la spec (los controles positivos de las dos
        comprobaciones anteriores)."""
        folder = tempfile.TemporaryDirectory(prefix="gb-guardian-")
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "test_fake_perf.py"
        path.write_text("# SPDX-License-Identifier: GPL-3.0-or-later\nimport unittest\n\nCALL_BUDGET_S = 0.25\n\n\nclass FakeTest(unittest.TestCase):\n"
                        '    def test_a(self) -> None:\n        """RNF-022-01, RNF-022-02."""\n        self.assertTrue(True)\n', encoding="utf-8")
        self.assertEqual(missing_budgets([path]), ["RNF-022-03", "RNF-022-04", "RNF-022-05", "RNF-022-06"])
        self.assertNotEqual(module_constants(path)["CALL_BUDGET_S"], BUDGETS["tests/rendimiento/res/test_plan_perf.py"]["CALL_BUDGET_S"])


class GuardianTest(unittest.TestCase):
    """RNF-022-07, RF-022-01 a RF-022-30 (E-6 de la 016): el guardián no se burla con una prueba que no corre o que no comprueba nada: ficheros de mentira con las burlas más a mano."""

    def fake(self, body: str) -> Path:
        """Un ``test_fake.py`` de mentira con ``body`` tras su cabecera, en una carpeta temporal que se borra al acabar."""
        folder = tempfile.TemporaryDirectory(prefix="gb-guardian-")
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "test_fake.py"
        path.write_text("# SPDX-License-Identifier: GPL-3.0-or-later\nimport unittest\n\n\n" + body, encoding="utf-8")
        return path

    def test_an_empty_test_that_cites_every_requirement_does_not_cover_any(self) -> None:
        """RNF-022-07, RF-022-01 a RF-022-30: una prueba **vacía** (sin ninguna aserción) cuyo docstring cita los 30 requisitos no cubre ninguno: faltan todos los exigidos."""
        path = self.fake(f'class EmptyTest(unittest.TestCase):\n    def test_empty(self) -> None:\n        """{EVERY_RF}."""\n        pass\n')
        self.assertEqual(missing_requirements([path]), [f"RF-022-{number:02d}" for number in REQUIREMENTS])

    def test_a_test_that_is_always_skipped_does_not_cover_any_even_with_assertions(self) -> None:
        """RNF-022-07, RF-022-01 a RF-022-30: una prueba omitida de forma incondicional (``skip``, ``skipIf(True)``, ``skipUnless(False)``, ``expectedFailure``, ella o su clase) no cubre ningún
        requisito aunque tenga aserciones."""
        body = (f'@unittest.skip("sí")\nclass SkippedClassTest(unittest.TestCase):\n    def test_a(self) -> None:\n        """{EVERY_RF}."""\n'
                f'        self.assertTrue(True)\n\n\n'
                f'class SkippedTest(unittest.TestCase):\n'
                f'    @unittest.skip("sí")\n    def test_a(self) -> None:\n        """{EVERY_RF}."""\n        self.assertTrue(True)\n\n'
                f'    @unittest.skipIf(True, "sí")\n    def test_b(self) -> None:\n        """{EVERY_RF}."""\n        self.assertTrue(True)\n\n'
                f'    @unittest.skipUnless(False, "sí")\n    def test_c(self) -> None:\n        """{EVERY_RF}."""\n        self.assertTrue(True)\n\n'
                f'    @unittest.expectedFailure\n    def test_d(self) -> None:\n        """{EVERY_RF}."""\n        self.assertTrue(False)\n')
        self.assertEqual(missing_requirements([self.fake(body)]), [f"RF-022-{number:02d}" for number in REQUIREMENTS])

    def test_a_test_that_runs_and_asserts_covers_what_it_cites_and_only_that(self) -> None:
        """RNF-022-07, RF-022-01 a RF-022-30: una prueba con una aserción de cualquier forma (``assert``, ``self.assert…``, ``with self.assertRaises``, ``np.testing.assert_…``, ``self.fail``) y las
        omisiones **condicionales** de entorno cubren lo que citan, y nada más; un ayudante que no es prueba y una prueba sin aserción propia que llama a un ayudante no cuentan."""
        body = ('class RealTest(unittest.TestCase):\n'
                '    def test_a(self) -> None:\n        """RF-022-01."""\n        assert 1 + 1 == 2\n\n'
                '    def test_b(self) -> None:\n        """RF-022-02."""\n        self.assertEqual(1, 1)\n\n'
                '    def test_c(self) -> None:\n        """RF-022-03."""\n        with self.assertRaises(ValueError):\n            int("x")\n\n'
                '    def test_d(self) -> None:\n        """RF-022-04."""\n        np.testing.assert_array_equal(1, 1)\n\n'
                '    def test_e(self) -> None:\n        """RF-022-05."""\n        if False:\n            self.fail("nunca")\n\n'
                '    @unittest.skipUnless(HAS_THE_THING, "[ENTORNO] falta")\n    def test_f(self) -> None:\n        """RF-022-06."""\n'
                '        self.assertTrue(True)\n\n'
                '    def test_h(self) -> None:\n        """RF-022-08."""\n        self.helper()\n\n'
                '    def helper(self) -> None:\n        """RF-022-09."""\n        self.assertTrue(True)\n')
        found = missing_requirements([self.fake(body)])
        self.assertEqual(found, [f"RF-022-{number:02d}" for number in REQUIREMENTS if number >= 7],
                         "RF-022-08 solo lo cita una prueba sin aserción propia (llama a un ayudante); RF-022-09, un ayudante que no es prueba")

    def test_a_pending_requirement_is_not_asked_for_and_the_rest_still_are(self) -> None:
        """RNF-022-07: citar o no citar un requisito pendiente (el primero de PENDING; el 22 mientras no quede ninguno) no cambia lo que falta; el resto se sigue exigiendo (una prueba que solo
        cita el pendiente no cubre el 01)."""
        pending = min(PENDING, default=22)
        body = ('class OnlyPendingTest(unittest.TestCase):\n'
                f'    def test_a(self) -> None:\n        """RF-022-{pending:02d}."""\n        self.assertTrue(True)\n')
        found = missing_requirements([self.fake(body)])
        self.assertNotIn(f"RF-022-{pending:02d}", found)
        self.assertIn("RF-022-01", found)
        self.assertEqual(len(found), len(REQUIREMENTS) - (0 if PENDING else 1),
                         "sin pendientes (T39: ya no queda ninguno), el que se cita es uno de los exigidos y queda cubierto: faltan los otros")

    def test_the_real_tests_of_the_repository_are_found_by_the_same_rule(self) -> None:
        """RNF-022-07, RF-022-12: lo que mira el guardián en el repositorio es lo que corre: ``running_tests`` de una prueba real (``test_advance_calibrate``) da sus métodos y no cuenta lo que no es
        de prueba."""
        found = running_tests(ROOT / "tests" / "unit" / "reserves" / "test_advance_calibrate.py")
        self.assertTrue(found)
        self.assertTrue(all(name.split(".")[1].startswith("test") for name in found))
        self.assertTrue(any("RF-022-12" in docstring for docstring in found.values()))


if __name__ == "__main__":
    unittest.main()
