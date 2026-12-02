# SPDX-License-Identifier: GPL-3.0-or-later
"""Qué deja la 031 en el «verde» y qué en el paso «hito» (spec 031, T17; HT-7; plan 031 §7.1, §7.4 y §7.5; la forma de ``test_milestone_coverage_022.py``).

La comprobación de cada tarea (``tools/check.py``) tiene que costar poco (RNF-001-01) y la 031 prometió ≈ +12 s (plan 031 §7.4, P-15): lo que monta una rejilla de varios millones de celdas, un proyecto en la
rejilla de 2 m o pasa de 1 s es ``milestone_*.py`` (el «verde» no lo descubre y lo ejecuta el paso «hito» de ``--completo``; la publicación lo pide siempre). Este guardián guarda el trato:
**cada requisito de la 031 tiene al menos una prueba en el «verde» que corre y comprueba algo** (E-6 de la 016: una prueba omitida de forma incondicional o sin ninguna aserción no cuenta) y lo
que lleva cada hito **lo cita** (y cita requisitos y criterios de finalización que existen).

**Qué cuenta como prueba de un requisito.** Una prueba cuenta para los ``RF-031-nn`` que cita **el docstring de su método o el de su clase** (la 031 cita en las dos partes; la 022 solo en el
método) y **no cuentan los ficheros estructurales** (:data:`STRUCTURAL`): los de los tipos, los parámetros, las listas cerradas y el registro de las tareas T02 a T04 (``test_dump_model``,
``test_dump_params``, ``test_dump_registration``, ``test_balance_model``, ``test_balance_params``, ``test_balance_registration`` y ``test_dump_architecture_031``) citan casi todos los RF porque
declaran sus tipos y sus cifras, y con ellos un requisito cuyo algoritmo todavía no existe parecería cubierto. Un requisito está cubierto cuando una prueba **de comportamiento** lo cita.

**Este guardián crece con la 031** (como el de la 022). En la T17 (el H1, sin Blender y sin proyecto) están hechos el destino y el balance del dominio; las órdenes de proyecto, las salidas y la
interfaz llegan con sus tareas (T18 a T32). Los que aún no tienen tarea hecha están en :data:`PENDING`, **con la tarea que los cierra**, y no se les exige prueba. La regla que lo mantiene honesto:
**un requisito de :data:`PENDING` que ya tiene prueba de comportamiento en el «verde» se quita de ahí** (``test_a_pending_requirement_that_already_has_a_test_is_removed`` lo exige), de modo que
el guardián solo se estrecha: **cada tarea quita el suyo**. La T24 (el H2) exige además el hito de Blender (``tests/blender/milestone_dump_h2.py``) y que no cite lo pendiente (``test_the_h2_of_the_031_exists_and_cites_the_requirements_it_proves_in_blender``); la T33 añade el de rendimiento (:class:`PerformanceCoverageTest`, P-15): cada RNF-031-01 a RNF-031-05 lo cita el docstring de una prueba que corre y comprueba algo de ``tests/rendimiento`` (las
``test_*.py`` y, en ``tests/rendimiento/blender``, las ``perf_*.py``, que son las que ejecuta el paso «rendimiento» de ``tools/check.py --rendimiento``: nunca el «verde»), los presupuestos de esas
pruebas son **los de la spec** (30 s y 60 s, 15 s, 2 s, 10 s, 0,2 s y 2 s: relajar uno para que una medida pase rompe el guardián) y **ninguna prueba del «verde» monta un destino a escala ni llama a
los guiones de medida a escala** (el «verde» no pasa de 1 s por prueba: lo de millones de celdas o con un proyecto de escala es ``tests/rendimiento`` o un ``milestone_*``); la T36 deja ``PENDING`` vacío y la T37
lo confirma.
"""

import ast
import fnmatch
import re
import tempfile
import unittest
from collections.abc import Iterable
from pathlib import Path

from tests.support.repo import ROOT
from tests.unit.architecture.test_milestone_coverage_022 import module_constants, performance_files
from tests.unit.design import test_milestone_coverage as green015
from tests.unit.design.test_milestone_coverage_016 import running_tests

ALL_REQUIREMENTS = range(1, 25)
"""Los RF-031-01 a RF-031-24 de la spec (0.3: el 24 es nuevo, DIFF-031)."""
PENDING: dict[int, str] = {}
"""Los requisitos cuya tarea aún no está hecha, con el porqué: no se les exige prueba en el «verde» (se quitan al tener una de comportamiento, ``RF-031-nn``). Los esperados en la T17: el 13, el 17 y
del 21 al 24 (los cerraron la T22, el 13; la T18, el 23; y la T23, el 17 y el 24); el 21 lo cerró la T27 (la vista previa) y **el 22 la T31** (las órdenes del menú Restauración ▸ Rellenos y escombreras con su
diálogo y su motivo de desactivación, hechas de la T28 a la T31): **ya no queda ninguno**."""
REQUIREMENTS = [number for number in ALL_REQUIREMENTS if number not in PENDING]
"""Los RF-031-nn a los que se exige una prueba rápida en el «verde»."""
STRUCTURAL = frozenset({"test_dump_model.py", "test_dump_params.py", "test_dump_registration.py", "test_balance_model.py", "test_balance_params.py", "test_balance_registration.py",
                        "test_dump_architecture_031.py"})
"""Los ficheros de prueba de los tipos, los parámetros, las listas cerradas y el registro (T02 a T04): citan casi todos los RF y **no cuentan** como prueba de ninguno."""
CITATION = re.compile(r"\bRF-031-(\d\d)\b")
CRITERION = re.compile(r"\bCE-031-(\d\d)\b")
CRITERIA = range(1, 9)
"""Los CE-031-01 a CE-031-08 de la spec."""
DESIGN = ROOT / "tests" / "unit" / "design"
RESERVES = ROOT / "tests" / "unit" / "reserves"
H1_DESIGN = DESIGN / "milestone_dump_h1.py"
H1_RESERVES = RESERVES / "milestone_balance_h1.py"
H2 = ROOT / "tests" / "blender" / "milestone_dump_h2.py"
H2_REQUIREMENTS = frozenset({1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 23, 24})
"""Los RF-031-nn que prueba el H2 (T24): lo del destino (01 a 08 y 18), el balance (09, 11 a 16 y 19), la cascada y la reproducción (13), el estado por periodo (17) y su hallazgo (24), la capa de entidades (20) y la cancelación (23)."""


def behaviour_tests(path: Path) -> dict[str, str]:
    """``{"Clase.prueba": docstring de la prueba + docstring de la clase}`` de lo que ``path`` ejecuta y comprueba (:func:`running_tests` de la 016: sin una omisión incondicional y con una aserción), o
    nada si es un fichero estructural (:data:`STRUCTURAL`)."""
    if path.name in STRUCTURAL:
        return {}
    classes = {node.name: ast.get_docstring(node) or "" for node in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(node, ast.ClassDef)}
    return {name: f"{docstring}\n{classes.get(name.split('.')[0], '')}" for name, docstring in running_tests(path).items()}


def cited_requirements(paths: Iterable[Path]) -> set[int]:
    """Los números de ``RF-031-nn`` que cita el docstring (de la prueba o de su clase) de alguna prueba de comportamiento de ``paths`` que corre y comprueba algo."""
    cited: set[int] = set()
    for path in paths:
        if "RF-031-" not in path.read_text(encoding="utf-8"):
            continue
        for docstring in behaviour_tests(path).values():
            cited.update(int(number) for number in CITATION.findall(docstring))
    return cited


def missing_requirements(paths: Iterable[Path]) -> list[str]:
    """Los ``RF-031-nn`` exigidos (:data:`REQUIREMENTS`) que no cita ninguna prueba de comportamiento de ``paths`` que corre y comprueba algo."""
    cited = cited_requirements(paths)
    return [f"RF-031-{number:02d}" for number in REQUIREMENTS if number not in cited]


EVERY_RF = ", ".join(f"RF-031-{number:02d}" for number in ALL_REQUIREMENTS)


def green_tests() -> list[Path]:
    return [path for path in green015._files("test*.py")
            if path != Path(__file__).resolve()]  # este fichero cita los 24 requisitos en sus docstrings: no es una prueba de ninguno


def milestone_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class MilestoneCoverage031Test(unittest.TestCase):
    def test_every_requirement_done_so_far_has_a_test_in_the_green(self) -> None:
        """RF-031-01 a RF-031-24 (salvo los de PENDING): cada requisito de la 031 cuya tarea está hecha lo cita el docstring de al menos una prueba **de comportamiento** que descubre el «verde» (``test*.py`` de
        ``tests/unit``, ``tests/blender`` y ``tests/referencia``, sin los ficheros estructurales) y **que corre y comprueba algo**: lo que pasó a ``milestone_*.py`` no deja un requisito sin prueba rápida."""
        self.assertEqual(missing_requirements(green_tests()), [], "requisitos de la 031 sin ninguna prueba de comportamiento en el «verde»")

    def test_a_pending_requirement_that_already_has_a_test_is_removed(self) -> None:
        """RF-031-13, RF-031-17, RF-031-20 a RF-031-24: lo pendiente solo disminuye: un requisito de PENDING que ya cita una prueba de comportamiento del «verde» que corre y comprueba algo se quita de
        la lista (si no, el guardián dejaría de exigirlo y una prueba que se borre después no se notaría); cada tarea quita el suyo."""
        covered = sorted(number for number in cited_requirements(green_tests()) if number in PENDING)
        self.assertEqual(covered, [], "quita estos requisitos de PENDING en tests/unit/architecture/test_milestone_coverage_031.py: " + ", ".join(f"RF-031-{n:02d}" for n in covered))

    def test_the_pending_list_names_only_requirements_that_exist_and_the_task_that_closes_them(self) -> None:
        """RF-031-13, RF-031-17, RF-031-20 a RF-031-24: PENDING solo nombra RF-031-01 a RF-031-24, cada uno con el texto de su requisito y la tarea que lo cierra (``Tnn``), y los exigidos más los pendientes
        son los 24; lo pendiente sale de lo que dejó la T17 (el 13, el 17 y del 21 al 24; la T18 quita el 23)."""
        self.assertTrue(set(PENDING) <= set(ALL_REQUIREMENTS))
        for number, reason in PENDING.items():
            self.assertTrue(reason.startswith(f"RF-031-{number:02d} "), reason)
            self.assertRegex(reason, r"\bT\d\d\b")
        self.assertEqual(sorted(REQUIREMENTS + list(PENDING)), list(ALL_REQUIREMENTS))
        self.assertTrue(REQUIREMENTS, "el guardián no exige nada")
        self.assertEqual(set(PENDING) - {13, 17, 20, 21, 22, 23, 24}, set(), "lo pendiente solo sale de lo que la T17 dejó: las órdenes de proyecto, las salidas y la interfaz (cada tarea quita el suyo: la T18, el 23)")

    def test_the_structural_tests_do_not_count_and_they_exist(self) -> None:
        """RF-031-01 a RF-031-24: los ficheros estructurales (tipos, parámetros, listas cerradas y registro, T02 a T04) existen y no cuentan como cobertura de ningún requisito (lo que cita solo uno de ellos sigue
        sin prueba de comportamiento)."""
        found = {path.name for path in green015._files("test*.py")}
        self.assertEqual(sorted(STRUCTURAL - found), [], "ficheros estructurales que no existen")
        structural = [path for path in green015._files("test*.py") if path.name in STRUCTURAL]
        self.assertTrue(structural)
        self.assertTrue(all(not behaviour_tests(path) for path in structural))
        self.assertTrue(any("RF-031-" in path.read_text(encoding="utf-8") for path in structural), "los estructurales citan requisitos y por eso se excluyen")

    def test_the_milestones_of_the_031_cite_requirements_and_criteria_that_exist(self) -> None:
        """RF-031-01 a RF-031-24, CE-031-01 a CE-031-08: cada ``milestone_*.py`` que cita la 031 cita solo requisitos y criterios que existen (``RF-031-01`` a ``RF-031-24`` y ``CE-031-01`` a ``CE-031-08``): un
        número de más es un error de copia y dejaría el hito sin lo que de verdad prueba; y cada uno tiene pruebas."""
        milestones = [path for path in green015._files("milestone_*.py") if "RF-031-" in milestone_text(path)]
        self.assertTrue(milestones, "ningún hito cita la 031")
        for path in milestones:
            with self.subTest(hito=path.relative_to(ROOT).as_posix()):
                text = milestone_text(path)
                self.assertEqual(sorted(int(number) for number in CITATION.findall(text) if int(number) not in ALL_REQUIREMENTS), [], "requisitos que la spec no tiene")
                self.assertEqual(sorted(int(number) for number in CRITERION.findall(text) if int(number) not in CRITERIA), [], "criterios que la spec no tiene")
                self.assertTrue(running_tests(path), "el hito no tiene pruebas que corran y comprueben algo")

    def test_the_h1_of_the_031_exists_and_cites_the_requirements_and_criteria_it_proves(self) -> None:
        """RF-031-01 a RF-031-12, RF-031-14 a RF-031-16, RF-031-18, RF-031-19, CE-031-01 a CE-031-05 (T17): el hito H1 (``milestone_dump_h1.py`` del destino y ``milestone_balance_h1.py`` del balance, sin
        Blender y sin proyecto) existe, lo ejecuta el paso «hito» (no el «verde»), cita los requisitos del destino (RF-031-01 a 08 y 18) y del balance (RF-031-09 a 12, 14 a 16 y 19) y los criterios CE-031-01
        a CE-031-05, y **ninguno de los pendientes** (las órdenes, las capas, la vista y la interfaz: T18 a T32)."""
        for path in (H1_DESIGN, H1_RESERVES):
            self.assertTrue(path.is_file(), f"falta el hito H1 {path.name}")
            self.assertTrue(fnmatch.fnmatch(path.name, "milestone_*.py") and not fnmatch.fnmatch(path.name, "test*.py"), "el hito debe casar el patrón del paso «hito» y no el del «verde»")
        design_cited = {int(number) for number in CITATION.findall(milestone_text(H1_DESIGN))}
        reserves_cited = {int(number) for number in CITATION.findall(milestone_text(H1_RESERVES))}
        self.assertTrue({1, 2, 3, 4, 5, 6, 7, 8, 18} <= design_cited, sorted(design_cited))
        self.assertTrue({9, 10, 11, 12, 14, 15, 16, 19} <= reserves_cited, sorted(reserves_cited))
        self.assertEqual(sorted((design_cited | reserves_cited) & set(PENDING)), [], "el H1 no prueba lo que sigue pendiente")
        criteria = {int(number) for number in CRITERION.findall(milestone_text(H1_DESIGN) + milestone_text(H1_RESERVES))}
        self.assertTrue({1, 2, 3, 4, 5} <= criteria, sorted(criteria))
        for path in (H1_DESIGN, H1_RESERVES):
            self.assertIn("Lo que este hito no cubre", milestone_text(path), "el hito dice en su docstring lo que no cubre (CE-031-06 a CE-031-08 y lo del proyecto)")
        self.assertTrue(running_tests(H1_DESIGN) and running_tests(H1_RESERVES), "los hitos H1 tienen pruebas que corren y comprueban algo")

    def test_the_h2_of_the_031_exists_and_cites_the_requirements_it_proves_in_blender(self) -> None:
        """RF-031-01 a RF-031-09, RF-031-11 a RF-031-20, RF-031-23, RF-031-24, CE-031-01 a CE-031-05 (T24): el hito H2 (``tests/blender/milestone_dump_h2.py``: E1 a E5 de punta a punta en ``blender -b``,
        con la extensión habilitada, un proyecto en disco y las órdenes de proyecto reales) existe, lo ejecuta el paso «hito» (no el «verde»), cita los requisitos que prueba (:data:`H2_REQUIREMENTS`) y los criterios
        CE-031-01 a CE-031-05, **ninguno de los pendientes** (la vista previa y las órdenes del menú: T27 y T28 a T31) y dice en su docstring lo que no cubre."""
        self.assertTrue(H2.is_file(), "falta el hito H2 de la 031")
        self.assertTrue(fnmatch.fnmatch(H2.name, "milestone_*.py") and not fnmatch.fnmatch(H2.name, "test*.py"), "el hito debe casar el patrón del paso «hito» y no el del «verde»")
        self.assertTrue(H2 in green015._files("milestone_*.py") and H2 not in green015._files("test*.py"))
        cited = {int(number) for number in CITATION.findall(milestone_text(H2))}
        self.assertTrue(H2_REQUIREMENTS <= cited, sorted(H2_REQUIREMENTS - cited))
        self.assertEqual(sorted(cited & set(PENDING)), [], "el H2 no prueba lo que sigue pendiente")
        criteria = {int(number) for number in CRITERION.findall(milestone_text(H2))}
        self.assertTrue({1, 2, 3, 4, 5} <= criteria, sorted(criteria))
        self.assertIn("Lo que este hito no cubre", milestone_text(H2))
        self.assertTrue(running_tests(H2), "el H2 tiene pruebas que corren y comprueban algo")
        self.assertIn("MILESTONE_BLENDER_FOLDER", (ROOT / "tools" / "check.py").read_text(encoding="utf-8"), "el paso «hito» ejecuta los hitos de tests/blender")

    def test_the_milestone_step_runs_the_h1_files_and_the_green_does_not(self) -> None:
        """RF-031-01 a RF-031-12: el paso «hito» de ``tools/check.py`` busca ``milestone_*.py`` en ``tests/unit`` (donde están los dos H1), y el «verde» no los descubre: si el patrón o la carpeta cambiaran,
        el H1 dejaría de ejecutarse sin que nadie lo note."""
        discovery = (ROOT / "tools" / "gbtools" / "discovery.py").read_text(encoding="utf-8")
        check = (ROOT / "tools" / "check.py").read_text(encoding="utf-8")
        self.assertIn('MILESTONE_PATTERN = "milestone_*.py"', discovery)
        self.assertIn('MILESTONE_UNIT_FOLDER = "tests/unit"', check)
        self.assertIn("MILESTONE_PATTERN", check.split("def _milestone", 1)[1].split("def _performance", 1)[0])
        for path in (H1_DESIGN, H1_RESERVES):
            self.assertIn(path.parent, (DESIGN, RESERVES))
            self.assertFalse(path in green015._files("test*.py"), f"el «verde» descubriría {path.name}")
            self.assertTrue(path in green015._files("milestone_*.py"), f"{path.name} no es un hito que descubra el paso «hito»")


NONFUNCTIONAL = range(1, 6)
"""Los RNF-031-01 a RNF-031-05 de la spec (§5)."""
RNF_CITATION = re.compile(r"\bRNF-031-(\d\d)\b")
PERFORMANCE_FOLDER = ROOT / "tests" / "rendimiento"
BUDGETS: dict[str, dict[str, float]] = {
    "tests/rendimiento/des/test_dump_perf.py": {"DUMP_BUDGET_S": 30.0, "DUMP_NETWORK_BUDGET_S": 60.0, "CLOSING_BUDGET_S": 15.0, "DEPRESSIONS_BUDGET_S": 10.0, "CALL_BUDGET_S": 0.2, "CANCEL_BUDGET_S": 2.0},
    "tests/rendimiento/res/test_balance_perf.py": {"BALANCE_BUDGET_S": 2.0, "CALL_BUDGET_S": 0.2, "CANCEL_BUDGET_S": 2.0},
    "tests/rendimiento/blender/perf_dump.py": {"CALL_BUDGET_S": 0.2, "ESC_BUDGET_S": 2.0, "DUMP_BUDGET_S": 30.0, "DUMP_NETWORK_BUDGET_S": 60.0},
}
"""Los presupuestos de las pruebas de rendimiento de la 031, **los de la spec** (§5): RNF-031-01 (30 s en disco local y 60 s en ``Z:``), RNF-031-02 (15 s), RNF-031-03 (2 s), RNF-031-04 (10 s) y
RNF-031-05 (0,2 s por llamada y Esc en 2 s)."""
SCALE_ONLY = frozenset({"scale_check", "scale_job", "scale_hole_job", "scale_stage_job", "scale_destination", "scale_project", "dump_project_perf"})
"""Lo que monta el destino de 50 ha sobre la rejilla de escala, el proyecto de escala o la comprobación de depresiones a escala (``tests/support/dump_perf.py`` y ``dump_project_perf.py``, T33): **solo**
``tests/rendimiento`` (y, si hiciera falta, un ``milestone_*``) los usa (P-15: el «verde» no pasa de 1 s por prueba)."""


def missing_budgets(paths: Iterable[Path]) -> list[str]:
    """Los ``RNF-031-nn`` (:data:`NONFUNCTIONAL`) que no cita el docstring de ninguna prueba de ``paths`` que corre y comprueba algo."""
    cited: set[int] = set()
    for path in paths:
        if "RNF-031-" not in path.read_text(encoding="utf-8"):
            continue
        for docstring in running_tests(path).values():
            cited.update(int(number) for number in RNF_CITATION.findall(docstring))
    return [f"RNF-031-{number:02d}" for number in NONFUNCTIONAL if number not in cited]


def scale_users(paths: Iterable[Path]) -> list[str]:
    """Los ficheros de ``paths`` que nombran algo de :data:`SCALE_ONLY` (un nombre, un atributo o un ``import``): lo que montaría el destino a escala."""
    found: list[str] = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        if not any(name in text for name in SCALE_ONLY):  # sin el nombre en el texto no hay nada que mirar: el AST de ~600 ficheros costaba ≈ 4 s del «verde»
            continue
        names: set[str] = set()
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Name):
                names.add(node.id)
            elif isinstance(node, ast.Attribute):
                names.add(node.attr)
            elif isinstance(node, ast.alias):
                names.update(node.name.split("."))
        if names & SCALE_ONLY:
            found.append(path.name)
    return found


class PerformanceCoverageTest(unittest.TestCase):
    """El guardián de rendimiento de la 031 (T33; P-15): cada RNF tiene su prueba, la ejecuta el paso «rendimiento», sus presupuestos son los de la spec y el «verde» no monta nada a escala."""

    def test_every_nonfunctional_requirement_has_a_performance_test_that_runs(self) -> None:
        """RNF-031-01, RNF-031-02, RNF-031-03, RNF-031-04, RNF-031-05: cada RNF-031-01 a RNF-031-05 lo cita el docstring de al menos una prueba de ``tests/rendimiento`` (``test_*.py``, y en
        ``tests/rendimiento/blender`` las ``perf_*.py``) **que corre y comprueba algo** (E-6 de la 016: sin una omisión incondicional y con una aserción)."""
        files = performance_files()
        for wanted in (("des", "test_dump_perf.py"), ("res", "test_balance_perf.py"), ("blender", "perf_dump.py")):
            self.assertIn(PERFORMANCE_FOLDER.joinpath(*wanted), files)
        self.assertEqual(missing_budgets(files), [], "requisitos no funcionales de la 031 sin ninguna prueba de rendimiento")

    def test_the_performance_step_of_check_runs_those_files_and_the_green_does_not(self) -> None:
        """RNF-031-01, RNF-031-02, RNF-031-03, RNF-031-04, RNF-031-05: el paso «rendimiento» de ``tools/check.py`` descubre ``test_*.py`` en ``tests/rendimiento`` y ``perf_*.py`` en
        ``tests/rendimiento/blender`` (lo que usa la 031), y ninguna de ellas está en las carpetas del «verde» (``tests/unit``, ``tests/blender``, ``tests/referencia``): las pruebas pesadas no
        cargan con el «verde» (P-15)."""
        text = (ROOT / "tools" / "check.py").read_text(encoding="utf-8")
        self.assertIn('ctx.unittest("tests/rendimiento", pattern="test_*.py"', text)
        self.assertIn('ctx.blender_tests("tests/rendimiento/blender", pattern="perf_*.py"', text)
        for path in performance_files():
            relative = path.relative_to(ROOT).as_posix()
            self.assertFalse(any(relative.startswith(folder + "/") for folder in green015.VERDE_FOLDERS), relative)

    def test_the_budgets_of_the_performance_tests_are_those_of_the_spec(self) -> None:
        """RNF-031-01, RNF-031-02, RNF-031-03, RNF-031-04, RNF-031-05: los presupuestos de las pruebas de rendimiento son los de la spec (:data:`BUDGETS`): ninguno se relaja para que pase una medida
        (30 s en disco local y 60 s en ``Z:``; 15 s; 2 s; 10 s; 0,2 s por llamada y 2 s de Esc); cambiar una cifra de la spec es un diff de la spec, no un retoque de la prueba."""
        for relative, expected in BUDGETS.items():
            with self.subTest(fichero=relative):
                found = module_constants(ROOT / relative)
                for name, value in expected.items():
                    self.assertEqual(found.get(name), value, f"{name} de {relative}")

    def test_the_green_does_not_mount_a_dump_at_scale(self) -> None:
        """RNF-031-01, RNF-031-02, RNF-031-04, RNF-031-05 (P-15): ninguna prueba del «verde» (``test*.py`` de ``tests/unit``, ``tests/blender`` y ``tests/referencia``) monta el destino de 50 ha sobre
        la rejilla de escala, el proyecto de escala ni la comprobación de depresiones a escala (:data:`SCALE_ONLY`): eso es de ``tests/rendimiento`` o de un ``milestone_*``; el guardián no se cita a sí mismo."""
        green = [path for path in green_tests() if path.name != "test_milestone_coverage_031.py"]
        self.assertTrue(green)
        self.assertEqual(scale_users(green), [], "pruebas del «verde» que montan un destino a escala: pásalas a tests/rendimiento o a un milestone_*")

    def test_the_guardian_notices_a_missing_requirement_a_relaxed_budget_and_a_scale_user(self) -> None:
        """RNF-031-01, RNF-031-05: sin una prueba que cite RNF-031-05 el guardián lo echa en falta, una constante cambiada no coincide con la de la spec y un fichero que llama a ``scale_job`` se
        detecta (los controles positivos de las comprobaciones anteriores)."""
        folder = tempfile.TemporaryDirectory(prefix="gb-guardian-")
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "test_fake_perf.py"
        path.write_text("# SPDX-License-Identifier: GPL-3.0-or-later\nimport unittest\n\nCALL_BUDGET_S = 0.25\n\n\nclass FakeTest(unittest.TestCase):\n"
                        '    def test_a(self) -> None:\n        """RNF-031-01, RNF-031-02."""\n        self.assertTrue(dump_perf.scale_job(1))\n', encoding="utf-8")
        self.assertEqual(missing_budgets([path]), ["RNF-031-03", "RNF-031-04", "RNF-031-05"])
        self.assertNotEqual(module_constants(path)["CALL_BUDGET_S"], BUDGETS["tests/rendimiento/des/test_dump_perf.py"]["CALL_BUDGET_S"])
        self.assertEqual(scale_users([path]), ["test_fake_perf.py"])


class GuardianTest(unittest.TestCase):
    """RF-031-01 a RF-031-24 (E-6 de la 016): el guardián no se burla con una prueba que no corre, que no comprueba nada o que es estructural: ficheros de mentira con las burlas más a mano."""

    def fake(self, body: str, name: str = "test_fake.py") -> Path:
        """Un fichero de mentira con ``body`` tras su cabecera, en una carpeta temporal que se borra al acabar."""
        folder = tempfile.TemporaryDirectory(prefix="gb-guardian-")
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / name
        path.write_text("# SPDX-License-Identifier: GPL-3.0-or-later\nimport unittest\n\n\n" + body, encoding="utf-8")
        return path

    def test_an_empty_test_that_cites_every_requirement_does_not_cover_any(self) -> None:
        """RF-031-01 a RF-031-24: una prueba **vacía** (sin ninguna aserción) cuyo docstring cita los 24 requisitos no cubre ninguno: faltan todos los exigidos."""
        path = self.fake(f'class EmptyTest(unittest.TestCase):\n    def test_empty(self) -> None:\n        """{EVERY_RF}."""\n        pass\n')
        self.assertEqual(missing_requirements([path]), [f"RF-031-{number:02d}" for number in REQUIREMENTS])

    def test_a_test_that_is_always_skipped_does_not_cover_any_even_with_assertions(self) -> None:
        """RF-031-01 a RF-031-24: una prueba omitida de forma incondicional (``skip``, ``skipIf(True)``, ``skipUnless(False)``, ``expectedFailure``, ella o su clase) no cubre ningún requisito aunque tenga
        aserciones."""
        body = (f'@unittest.skip("sí")\nclass SkippedClassTest(unittest.TestCase):\n    def test_a(self) -> None:\n        """{EVERY_RF}."""\n'
                f'        self.assertTrue(True)\n\n\n'
                f'class SkippedTest(unittest.TestCase):\n'
                f'    @unittest.skip("sí")\n    def test_a(self) -> None:\n        """{EVERY_RF}."""\n        self.assertTrue(True)\n\n'
                f'    @unittest.skipIf(True, "sí")\n    def test_b(self) -> None:\n        """{EVERY_RF}."""\n        self.assertTrue(True)\n\n'
                f'    @unittest.skipUnless(False, "sí")\n    def test_c(self) -> None:\n        """{EVERY_RF}."""\n        self.assertTrue(True)\n\n'
                f'    @unittest.expectedFailure\n    def test_d(self) -> None:\n        """{EVERY_RF}."""\n        self.assertTrue(False)\n')
        self.assertEqual(missing_requirements([self.fake(body)]), [f"RF-031-{number:02d}" for number in REQUIREMENTS])

    def test_a_test_that_runs_and_asserts_covers_what_it_cites_and_only_that(self) -> None:
        """RF-031-01 a RF-031-24: una prueba con una aserción de cualquier forma (``assert``, ``self.assert…``, ``with self.assertRaises``, ``np.testing.assert_…``, ``self.fail``) y las omisiones
        **condicionales** de entorno cubren lo que citan, y nada más; un ayudante que no es prueba y una prueba sin aserción propia que llama a un ayudante no cuentan."""
        body = ('class RealTest(unittest.TestCase):\n'
                '    def test_a(self) -> None:\n        """RF-031-01."""\n        assert 1 + 1 == 2\n\n'
                '    def test_b(self) -> None:\n        """RF-031-02."""\n        self.assertEqual(1, 1)\n\n'
                '    def test_c(self) -> None:\n        """RF-031-03."""\n        with self.assertRaises(ValueError):\n            int("x")\n\n'
                '    def test_d(self) -> None:\n        """RF-031-04."""\n        np.testing.assert_array_equal(1, 1)\n\n'
                '    def test_e(self) -> None:\n        """RF-031-05."""\n        if False:\n            self.fail("nunca")\n\n'
                '    @unittest.skipUnless(HAS_THE_THING, "[ENTORNO] falta")\n    def test_f(self) -> None:\n        """RF-031-06."""\n'
                '        self.assertTrue(True)\n\n'
                '    def test_h(self) -> None:\n        """RF-031-08."""\n        self.helper()\n\n'
                '    def helper(self) -> None:\n        """RF-031-09."""\n        self.assertTrue(True)\n')
        found = missing_requirements([self.fake(body)])
        self.assertEqual(found, [f"RF-031-{number:02d}" for number in REQUIREMENTS if number >= 7],
                         "RF-031-08 solo lo cita una prueba sin aserción propia (llama a un ayudante); RF-031-09, un ayudante que no es prueba")

    def test_the_docstring_of_the_class_counts_for_its_tests_and_a_structural_file_counts_for_nothing(self) -> None:
        """RF-031-01 a RF-031-24: lo que cita el docstring de la **clase** cuenta para sus pruebas que corren y comprueban algo (la 031 cita en la clase y en el método), y un fichero estructural
        (``test_dump_model.py``, ``test_balance_params.py``…) con las mismas pruebas y las mismas citas no cuenta."""
        body = ('class CitedByTheClassTest(unittest.TestCase):\n    """RF-031-03, RF-031-04."""\n\n'
                '    def test_a(self) -> None:\n        self.assertTrue(True)\n\n'
                'class EmptyClassTest(unittest.TestCase):\n    """RF-031-05."""\n\n    def test_b(self) -> None:\n        pass\n')
        self.assertEqual(sorted(cited_requirements([self.fake(body)])), [3, 4], "la clase da sus citas a la prueba que comprueba algo, y una clase de pruebas vacías no cubre nada")
        for name in sorted(STRUCTURAL):
            with self.subTest(fichero=name):
                self.assertEqual(missing_requirements([self.fake(body, name)]), [f"RF-031-{number:02d}" for number in REQUIREMENTS])

    def test_a_pending_requirement_is_not_asked_for_and_the_rest_still_are(self) -> None:
        """RF-031-13: citar o no citar un requisito pendiente (el primero de PENDING; el 13 mientras no quede ninguno) no cambia lo que falta; el resto se sigue exigiendo (una prueba que solo cita el pendiente
        no cubre el 01)."""
        pending = min(PENDING, default=13)
        body = ('class OnlyPendingTest(unittest.TestCase):\n'
                f'    def test_a(self) -> None:\n        """RF-031-{pending:02d}."""\n        self.assertTrue(True)\n')
        found = missing_requirements([self.fake(body)])
        self.assertNotIn(f"RF-031-{pending:02d}", found)
        self.assertIn("RF-031-01", found)
        self.assertEqual(len(found), len(REQUIREMENTS) - (0 if PENDING else 1),
                         "sin pendientes (T36), el que se cita es uno de los exigidos y queda cubierto: faltan los otros")

    def test_the_real_tests_of_the_repository_are_found_by_the_same_rule(self) -> None:
        """RF-031-11: lo que mira el guardián en el repositorio es lo que corre: ``behaviour_tests`` de una prueba real (``test_balance_place``) da sus métodos y la cita de su clase, y no cuenta lo que no
        es de prueba."""
        found = behaviour_tests(RESERVES / "test_balance_place.py")
        self.assertTrue(found)
        self.assertTrue(all(name.split(".")[1].startswith("test") for name in found))
        self.assertTrue(any("RF-031-11" in docstring for docstring in found.values()))
        self.assertEqual(behaviour_tests(DESIGN / "test_dump_model.py"), {})


if __name__ == "__main__":
    unittest.main()
