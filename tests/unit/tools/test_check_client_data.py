# SPDX-License-Identifier: GPL-3.0-or-later
"""El guardián de los datos de clientes (``tools/check_client_data.py``, paso «clientes» de
``tools/check.py``; constitución, principio 7: en el código no entran datos de clientes).

La lista de lo prohibido vive en la documentación privada. Aquí **todos los patrones son
inventados**: ninguno es de un expediente.
"""

from __future__ import annotations

import contextlib
import dataclasses
import gzip
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.support import gitrepo, resources
from tests.support.repo import tools_on_path

tools_on_path()

import check  # noqa: E402
import check_client_data  # noqa: E402
from gbtools import blender, client_data  # noqa: E402

WORD = "yacimientoinventado"
FIGURE = "4242424"
PATTERNS = {
    "version": 1,
    "patrones": [
        {"id": "P-NOMBRE", "regex": "(?i)" + WORD, "pistas": [WORD]},
        {"id": "P-CIFRA", "regex": r"(?<!\d)4[ .]?242[ .]?424(?!\d)", "pistas": ["424"]},
        {"id": "P-SIN-PISTA", "regex": r"\bclaveinventada_\d+\b"},
    ],
    "excepciones": [],
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def approvals(*items: tuple[str, bytes]) -> str:
    """La lista de aprobados (JSON) con la ruta y la huella de cada (ruta, contenido)."""
    rows = [{"ruta": path, "sha256": sha256(data), "motivo": "dato inventado de la prueba"} for path, data in items]
    return json.dumps({"version": 1, "ficheros": rows})


def with_approved(rules: client_data.Rules, *items: tuple[str, bytes]) -> client_data.Rules:
    return dataclasses.replace(rules, approved=client_data.parse_approved(approvals(*items)))


class RulesTest(unittest.TestCase):
    def test_a_list_is_read_with_its_patterns(self) -> None:
        """Principio 7: la lista da sus patrones con su identificador."""
        rules = client_data.parse_rules(json.dumps(PATTERNS))
        self.assertEqual([item.ident for item in rules.patterns], ["P-NOMBRE", "P-CIFRA", "P-SIN-PISTA"])

    def test_a_bad_list_is_a_problem_and_never_an_empty_guard(self) -> None:
        """Principio 7: una lista ilegible, vacía o con un patrón que no se compila no deja el guardián sin patrones: es un fallo."""
        bad = (
            "no es json",
            "[]",
            json.dumps({"version": 1, "patrones": []}),
            json.dumps({"version": 2, "patrones": PATTERNS["patrones"]}),
            json.dumps({"version": 1, "patrones": [{"id": "A", "regex": "("}]}),
            json.dumps({"version": 1, "patrones": [{"id": "A"}]}),
            json.dumps({"version": 1, "patrones": [{"id": "A", "regex": "x"}, {"id": "A", "regex": "y"}]}),
            json.dumps({"version": 1, "patrones": [{"id": "A", "regex": "x*"}]}),
            json.dumps({"version": 1, "patrones": [{"id": "A", "regex": "x", "pistas": []}]}),
        )
        for text in bad:
            with self.subTest(text=text), self.assertRaises(client_data.ListProblem):
                client_data.parse_rules(text)

    def test_the_problem_of_a_bad_pattern_does_not_repeat_it(self) -> None:
        """Principio 7: el mensaje de una lista mala no repite el patrón, que es lo prohibido."""
        text = json.dumps({"version": 1, "patrones": [{"id": "A", "regex": WORD + "("}]})
        with self.assertRaises(client_data.ListProblem) as caught:
            client_data.parse_rules(text)
        self.assertNotIn(WORD, str(caught.exception))


class ScanTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.rules = client_data.parse_rules(json.dumps(PATTERNS))

    def write(self, relpath: str, data: bytes) -> str:
        target = self.root / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return relpath

    def scan(self, *files: str, rules=None) -> list[str]:
        return [str(hit) for hit in client_data.scan(self.root, rules or self.rules, files)]

    def approved(self, *files: str, rules=None) -> client_data.Rules:
        """Las reglas con ``files`` aprobados tal como están ahora."""
        return with_approved(rules or self.rules, *((name, (self.root / name).read_bytes()) for name in files))

    def test_a_clean_tree_has_no_hits(self) -> None:
        """Principio 7 (control negativo): lo que no está en la lista no cuenta."""
        name = self.write("a.py", b"# yacimiento a secas, 424242 y claveinventada sin numero\n")
        self.assertEqual(self.scan(name), [])

    def test_a_hit_says_the_file_the_line_and_the_identifier_only(self) -> None:
        """Principio 7 (control positivo): fichero, línea e identificador, sin reproducir el valor."""
        name = self.write("dir/a.py", f"uno\ndos {WORD.upper()}\ntres 4.242.424 y claveinventada_7\n".encode())
        found = self.scan(name)
        self.assertEqual(found, ["dir/a.py:2: [P-NOMBRE]", "dir/a.py:3: [P-CIFRA]", "dir/a.py:3: [P-SIN-PISTA]"])
        self.assertNotIn(WORD, "\n".join(found).casefold())
        self.assertNotIn("242", "\n".join(found))

    def test_a_path_with_a_prohibited_name_is_a_hit_and_is_masked(self) -> None:
        """Principio 7: los nombres de carpetas y ficheros también; la ruta se escribe tapada."""
        name = self.write(f"tests/{WORD}/x_{FIGURE}.py", b"nada\n")
        found = self.scan(name)
        self.assertEqual(found, ["tests/***/x_***.py (en la ruta): [P-NOMBRE]", "tests/***/x_***.py (en la ruta): [P-CIFRA]"])

    def test_a_hit_in_the_content_of_a_masked_path_does_not_show_the_path(self) -> None:
        """Principio 7: la ruta de un hallazgo de contenido también va tapada."""
        name = self.write(f"{WORD}.txt", f"{WORD}\n".encode())
        self.assertNotIn(WORD, "\n".join(self.scan(name)))

    def test_binaries_and_compressed_contents_are_searched(self) -> None:
        """Principio 7: un binario, un gzip y los miembros de un zip se buscan; también en UTF-16."""
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("dentro.txt", f"x {WORD} y")
        names = (
            self.write("a.bin", b"\x00\x01" + WORD.encode() + b"\x00"),
            self.write("b.blend", gzip.compress(b"\x00" * 64 + WORD.encode())),
            self.write("c.zip", packed.getvalue()),
            self.write("d.bin", b"\x00\x00" + WORD.encode("utf-16-le") + b"\x00\x00"),
        )
        for name in names:
            with self.subTest(name=name):
                found = self.scan(name, rules=self.approved(name))  # aprobado: lo de dentro se busca igual
                self.assertEqual([item.split(": ")[-1] for item in found], ["[P-NOMBRE]"])

    def test_what_cannot_be_read_must_be_reviewed_also_inside_a_zip(self) -> None:
        """Principio 7: un zstd (que no se puede leer), suelto o dentro de un zip, hace fallar mientras el fichero no esté revisado con su sha256."""
        opaque = client_data.ZSTD_MAGIC + b"contenido que no se puede leer"
        inner, outer = io.BytesIO(), io.BytesIO()
        with zipfile.ZipFile(inner, "w") as archive:
            archive.writestr("escena.blend", opaque)
        with zipfile.ZipFile(outer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("dentro/otro.zip", inner.getvalue())
        names = (self.write("a.blend", opaque), self.write("b.zip", inner.getvalue()), self.write("c.zip", outer.getvalue()))
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(self.scan(name, rules=self.approved(name)), [f"{name} (en la ruta): [{client_data.UNREVIEWED}]"])
                reviewed = sha256((self.root / name).read_bytes())
                for value in (reviewed, ["0" * 64, reviewed]):  # una huella, o la de cada versión revisada
                    rules = client_data.parse_rules(json.dumps({**PATTERNS, "revisados": {name: value}}))
                    self.assertEqual(self.scan(name, rules=self.approved(name, rules=rules)), [])
                changed = client_data.parse_rules(json.dumps({**PATTERNS, "revisados": {name: "0" * 64}}))
                self.assertEqual(len(self.scan(name, rules=self.approved(name, rules=changed))), 1)

    def test_an_exception_silences_one_pattern_in_one_path(self) -> None:
        """Principio 7: una excepción de la lista calla un patrón en una ruta, y solo ahí."""
        rules = client_data.parse_rules(json.dumps({**PATTERNS, "excepciones": [{"id": "P-NOMBRE", "ruta": "a.py", "motivo": "x"}]}))
        first = self.write("a.py", f"{WORD} {FIGURE}\n".encode())
        second = self.write("b.py", f"{WORD}\n".encode())
        self.assertEqual(self.scan(first, second, rules=rules), ["a.py:1: [P-CIFRA]", "b.py:1: [P-NOMBRE]"])


class ReviewableTest(unittest.TestCase):
    """Lo que no se puede revisar como texto (binarios y formatos de datos) solo entra si
    está, con su ruta y su sha256, en la lista de aprobados de la documentación."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.rules = client_data.parse_rules(json.dumps(PATTERNS))

    def found(self, relpath: str, data: bytes, rules=None) -> list[str]:
        target = self.root / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return [hit.ident for hit in client_data.scan(self.root, rules or self.rules, [relpath])]

    def test_source_files_in_text_need_no_approval(self) -> None:
        """Principio 7 (control negativo): el código fuente en texto UTF-8 no necesita aprobación."""
        names = ("a/b.py", "x.md", "d/c.toml", "assets/i.svg", "tools/x.ps1", "p/y.cmd", "z.bat", "LICENSE",
                 "a/b/LICENSE", ".gitignore", ".gitattributes", ".editorconfig", *(f"tools/githooks/{n}" for n in client_data.HOOK_NAMES))
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(self.found(name, "texto con eñes\n\f\tmás\r\n".encode()), [])

    def test_data_formats_need_approval_even_when_they_are_text(self) -> None:
        """Principio 7: un formato de datos, una imagen, un documento, un tipo desconocido o un fichero sin extensión que no es de los conocidos no entra sin aprobar, aunque sea texto."""
        names = ("a.csv", "a.tsv", "a.xyz", "a.asc", "a.prj", "a.dxf", "a.json", "a.geojson", "a.sql", "a.txt", "a.kml", "a.gpkg", "a.tif",
                 "a.pdf", "a.xlsx", "a.png", "a.blend", "a.zip", "a.str", "a.formato_nuevo", "datos", "d/pre-push", "B.CSV", "a.py.bak")
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(self.found(name, b"1;2;3\n"), [client_data.UNAPPROVED])

    def test_a_source_name_does_not_hide_binary_or_encoded_content(self) -> None:
        """Principio 7: con nombre de fuente, lo binario (un nulo, un byte de control, no UTF-8) o un bloque codificado incrustado tampoco entra sin aprobar."""
        cases = {
            "nulo.py": b"x = 1\n\x00\n",
            "control.md": b"x\x01y\n",
            "latin.toml": "a = \"ñ\"\n".encode("latin-1"),
            "bloque.py": b"D = '" + b"QUJD" * 100 + b"'\n",
            "incrustada.svg": b"<image href='data:image/png" + b";base64," + b"QUJD" * 8 + b"'/>\n",
        }
        for name, data in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.found(name, data), [client_data.UNAPPROVED])
        self.assertEqual(self.found("corto.py", b"H = '" + b"0123456789abcdef" * 4 + b"'\n"), [])

    def test_the_approval_is_of_one_path_and_one_content(self) -> None:
        """Principio 7: la aprobación es de una ruta con un sha256: otra ruta u otro contenido vuelven a pedirla, y la misma ruta admite las huellas de varias versiones."""
        first, second = b"1;2\n", b"1;3\n"
        rules = with_approved(self.rules, ("a.csv", first))
        self.assertEqual(self.found("a.csv", first, rules), [])
        self.assertEqual(self.found("a.csv", second, rules), [client_data.UNAPPROVED])
        self.assertEqual(self.found("b.csv", first, rules), [client_data.UNAPPROVED])
        both = with_approved(self.rules, ("a.csv", first), ("a.csv", second))
        self.assertEqual(self.found("a.csv", second, both), [])

    def test_an_exception_never_silences_the_approval_and_approval_never_silences_a_pattern(self) -> None:
        """Principio 7: una excepción de patrones no sustituye a la aprobación, y aprobar un fichero no calla lo prohibido que lleve dentro."""
        listed = {**PATTERNS, "excepciones": [{"id": client_data.UNAPPROVED, "ruta": "a.csv", "motivo": "x"}]}
        self.assertEqual(self.found("a.csv", b"1\n", client_data.parse_rules(json.dumps(listed))), [client_data.UNAPPROVED])
        data = WORD.encode() + b"\n"
        self.assertEqual(self.found("a.csv", data, with_approved(self.rules, ("a.csv", data))), ["P-NOMBRE"])

    def test_a_bad_list_of_approved_files_is_a_problem(self) -> None:
        """Principio 7: la lista de aprobados mal formada es un fallo, no una lista vacía ni una que lo apruebe todo; cada fila lleva ruta, sha256 de 64 cifras y motivo escrito."""
        row = {"ruta": "a.csv", "sha256": "0" * 64, "motivo": "x"}
        bad = ("no es json", "[]", "{}", json.dumps({"version": 2, "ficheros": []}), json.dumps({"version": 1}),
               json.dumps({"version": 1, "ficheros": [{**row, "motivo": ""}]}), json.dumps({"version": 1, "ficheros": [{**row, "motivo": "<rellenar>"}]}),
               json.dumps({"version": 1, "ficheros": [{**row, "sha256": "0" * 63}]}), json.dumps({"version": 1, "ficheros": [{**row, "ruta": ""}]}),
               json.dumps({"version": 1, "ficheros": [{"ruta": "a.csv", "sha256": "0" * 64}]}), json.dumps({"version": 1, "ficheros": ["a.csv"]}))
        for text in bad:
            with self.subTest(text=text), self.assertRaises(client_data.ListProblem):
                client_data.parse_approved(text)
        self.assertEqual(client_data.parse_approved(json.dumps({"version": 1, "ficheros": []})), frozenset())

    def test_loading_needs_both_lists(self) -> None:
        """Principio 7: sin la lista de aprobados en la documentación (aunque esté la de patrones), no se puede comprobar."""
        patterns = self.root / client_data.LIST_RELPATH
        patterns.parent.mkdir(parents=True)
        patterns.write_text(json.dumps(PATTERNS), encoding="utf-8")
        with self.assertRaises(client_data.ListProblem) as caught:
            client_data.load(self.root)
        self.assertIn(client_data.APPROVED_RELPATH, str(caught.exception))
        (self.root / client_data.APPROVED_RELPATH).write_text(approvals(("a.csv", b"1\n")), encoding="utf-8")
        self.assertEqual(client_data.load(self.root).approved, {("a.csv", sha256(b"1\n"))})


class UserPathTest(unittest.TestCase):
    """La ruta de una carpeta de usuario dentro de un binario o de un fichero de datos delata la cuenta del equipo
    que lo generó: se detecta sin depender de la lista, y ni la aprobación ni una excepción la callan."""

    def setUp(self) -> None:
        self.rules = client_data.parse_rules(json.dumps(PATTERNS))

    def found(self, relpath: str, data: bytes) -> list[str]:
        rules = with_approved(self.rules, (relpath, data))
        return [hit.ident for hit in client_data.check_content(relpath, data, rules)]

    def test_a_user_folder_in_a_binary_is_a_hit_even_if_approved(self) -> None:
        """Principio 7: la carpeta de un usuario de Windows, de macOS o de Linux en un binario (en ocho o
        dieciséis bits, o comprimida con gzip o en un zip) es un hallazgo aunque el fichero esté aprobado."""
        profile = "C:\\" + "Users\\persona.inventada\\Documentos"
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:
            archive.writestr("dentro.bin", b"\x00" + profile.encode())
        cases = {
            "a.blend": b"BLENDER\x00\x00" + profile.encode() + b"\x00",
            "b.blend": b"BLENDER\x00" + profile.encode("utf-16-le"),
            "c.gpkg": gzip.compress(b"\x00" + profile.replace("\\", "/").encode()),
            "d.zip": packed.getvalue(),
            "e.bin": b"\x00 /" + b"home/persona.inventada/datos",
            "f.bin": b"\x00 /" + b"Users/persona.inventada/datos",
        }
        for name, data in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.found(name, data), [client_data.USER_PATH])

    def test_system_folders_addresses_and_source_files_are_not_a_hit(self) -> None:
        """Principio 7 (control negativo): las carpetas del sistema y las comunes, una dirección web y un
        fichero fuente (que se revisa leyéndolo) no son la carpeta de un usuario."""
        cases = {
            "a.blend": b"BLENDER\x00C:\\WINDOWS\\Fonts\\\x00C:\\" + b"Users\\Public\\Documents\x00",
            "b.bin": b"\x00https://example.org/" + b"users/alguien/ y api/" + b"home/otro/",
            "c.py": ("RUTA = r'C:\\" + "Users\\persona.inventada'\n").encode(),
        }
        for name, data in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.found(name, data), [])


class SearchTextTest(unittest.TestCase):
    """``search_text``: la búsqueda en un texto cualquiera con el nombre de su origen (lo que
    se va a publicar y no es un fichero: un diff, el mensaje de un commit, el nombre de una
    rama)."""

    def setUp(self) -> None:
        self.rules = client_data.parse_rules(json.dumps(PATTERNS))

    def found(self, text: str, source: str) -> list[str]:
        return [str(hit) for hit in client_data.search_text(text, source, self.rules)]

    def test_any_text_gives_its_source_its_line_and_the_identifier(self) -> None:
        """Principio 7: un diff, un mensaje de commit y el nombre de una rama dan su origen, la línea (desde 1) y el patrón, sin el valor."""
        cases = (
            ("diff", f"--- a/x\n+++ b/x\n+valor {WORD}\n", ["diff:3: [P-NOMBRE]"]),
            ("mensaje del commit 1a2b3c", f"asunto\n\ncuerpo con {FIGURE} y claveinventada_1", ["mensaje del commit 1a2b3c:3: [P-CIFRA]", "mensaje del commit 1a2b3c:3: [P-SIN-PISTA]"]),
            ("nombre de rama", f"feat/{WORD}", ["nombre de rama:1: [P-NOMBRE]"]),
            ("nada", "un texto limpio", []),
        )
        for source, text, wanted in cases:
            with self.subTest(source=source):
                self.assertEqual(self.found(text, source), wanted)

    def test_a_source_with_a_prohibited_text_is_masked_and_repeats_count_once(self) -> None:
        """Principio 7: si el nombre del origen lleva lo prohibido, sale tapado; dos veces en una línea es un hallazgo."""
        self.assertEqual(self.found(f"{WORD} y {WORD}", f"rama {WORD}"), ["rama ***:1: [P-NOMBRE]"])


class CheckStepTest(unittest.TestCase):
    """El paso «clientes» de ``tools/check.py`` falla cerrado y no se puede desactivar."""

    def context(self, root: Path, *, complete: bool) -> check.Context:
        install = blender.BlenderInstall(exe=root / "blender.exe", python=root / "python.exe", version=(5, 2, 1))
        return check.Context(root=root, install=install, profile=root, environ={}, complete=complete)

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "code"
        self.root.mkdir()  # sin documentación: ni en la carpeta madre ni en la variable
        self.step = next(item for item in check.STEPS if item.name == check.CLIENT_STEP)

    def test_it_is_a_mandatory_step_of_the_table_with_no_option(self) -> None:
        """Principio 7: «clientes» es un paso obligatorio de la comprobación: no depende de ninguna opción."""
        self.assertIsNone(self.step.option)
        self.assertIn(self.step, check.select_steps(check.STEPS, frozenset()))

    def test_without_documentation_the_task_check_skips_it_and_says_it_loud(self) -> None:
        """Principio 7: en la comprobación de cada tarea, sin documentación, se omite y el resumen lo avisa antes del resultado."""
        reason = self.step.omit(self.context(self.root, complete=False))
        self.assertIn("SIN COMPROBAR", reason)
        skipped = check.StepResult(check.CLIENT_STEP, check.STATUS_SKIPPED, 0.0)
        self.assertIn("NO SE HAN BUSCADO DATOS DE CLIENTES", check.client_warning([skipped]))
        self.assertIsNone(check.client_warning([check.StepResult(check.CLIENT_STEP, check.STATUS_OK, 0.0)]))

    def test_the_complete_check_never_skips_it(self) -> None:
        """Principio 7: con --completo no se omite: sin documentación la orden va sin carpeta, y falla."""
        context = self.context(self.root, complete=True)
        self.assertIsNone(self.step.omit(context))
        (run,) = self.step.runs(context)
        self.assertTrue(run.command[-1].replace("\\", "/").endswith(check.CLIENT_RELPATH), run.command)


@resources.requires(gitrepo.GIT, gitrepo.GIT_HINT)
class CommandTest(unittest.TestCase):
    """``tools/check_client_data.py``: los ficheros versionados (y los nuevos sin ignorar) frente a la lista de la documentación."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        base = Path(folder.name)
        self.code = base / "code"
        self.docs = base / "docs-root"
        self.code.mkdir()
        (self.docs / "docs" / "bancos").mkdir(parents=True)
        (self.docs / "docs" / "constitution.md").write_text("x\n", encoding="utf-8")
        environ = gitrepo.isolated_env(None, base)
        self.environ = environ

        def git(*args: str) -> None:
            result = blender.run([gitrepo.GIT, *args], env=environ, cwd=self.code, timeout=gitrepo.GIT_TIMEOUT_S)
            self.assertEqual(result.returncode, 0, result.stderr)

        self.git = git
        self.git("init", "-q")
        (self.code / ".gitignore").write_text("ignorado.txt\n", encoding="utf-8")
        self.list = self.docs / client_data.LIST_RELPATH
        self.approved_list = self.docs / client_data.APPROVED_RELPATH
        self.approved_list.write_text(approvals(), encoding="utf-8")

    def run_command(self) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = check_client_data.main([str(self.docs)], root=self.code, environ=self.environ)
        return code, out.getvalue()

    def test_clean_tracked_files_pass_and_ignored_ones_do_not_count(self) -> None:
        """Principio 7: con el árbol limpio, 0; lo que git ignora no se mira."""
        self.list.write_text(json.dumps(PATTERNS), encoding="utf-8")
        (self.code / "a.py").write_text("nada\n", encoding="utf-8")
        (self.code / "ignorado.txt").write_text(WORD, encoding="utf-8")
        self.git("add", "-A")
        code, output = self.run_command()
        self.assertEqual(code, 0, output)
        self.assertIn("correcto", output)

    def test_tracked_and_new_files_with_a_pattern_fail_without_showing_it(self) -> None:
        """Principio 7: un fichero versionado o nuevo con un patrón hace fallar (1), sin reproducir el valor."""
        self.list.write_text(json.dumps(PATTERNS), encoding="utf-8")
        (self.code / "a.py").write_text(f"{WORD}\n", encoding="utf-8")
        self.git("add", "-A")
        (self.code / "nuevo.py").write_text(f"x {FIGURE}\n", encoding="utf-8")
        code, output = self.run_command()
        self.assertEqual(code, 1, output)
        self.assertIn("a.py:1: [P-NOMBRE]", output)
        self.assertIn("nuevo.py:1: [P-CIFRA]", output)
        self.assertNotIn(WORD, output)
        self.assertNotIn(FIGURE, output)

    def test_a_missing_or_bad_list_in_the_documentation_fails(self) -> None:
        """Principio 7: con documentación pero sin lista, o con una mala, falla: no queda en verde sin mirar."""
        self.assertEqual(self.run_command()[0], 1)
        self.list.write_text("{}", encoding="utf-8")
        self.assertEqual(self.run_command()[0], 1)

    def run_without_folder(self, environ: dict[str, str]) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = check_client_data.main([], root=self.code, environ=environ)
        return code, out.getvalue()

    def test_without_documentation_it_fails_closed(self) -> None:
        """Principio 7: sin documentación, el guardián falla (1): sin comprobar no hay verde."""
        code, output = self.run_without_folder(self.environ)
        self.assertEqual(code, 1, output)
        self.assertIn("sin comprobar es un fallo", output)

    def test_without_the_folder_argument_it_finds_the_documentation(self) -> None:
        """Principio 7: sin la carpeta en la orden, la busca (GEOBLENDER_DOCS_DIR o la carpeta madre)."""
        self.list.write_text(json.dumps(PATTERNS), encoding="utf-8")
        (self.code / "a.py").write_text(f"{WORD}\n", encoding="utf-8")
        code, output = self.run_without_folder({**self.environ, "GEOBLENDER_DOCS_DIR": str(self.docs)})
        self.assertEqual(code, 1, output)
        self.assertIn("a.py:1: [P-NOMBRE]", output)

    def test_an_unapproved_data_file_fails_and_says_how_to_approve_it(self) -> None:
        """Principio 7: un fichero de datos sin aprobar hace fallar y la salida da su ruta y su sha256 para que, tras revisarlo, se apruebe; aprobado, pasa."""
        self.list.write_text(json.dumps(PATTERNS), encoding="utf-8")
        data = b"1;2;3\n"
        (self.code / "datos.csv").write_bytes(data)
        code, output = self.run_command()
        self.assertEqual(code, 1, output)
        self.assertIn(f"datos.csv (en la ruta): [{client_data.UNAPPROVED}]", output)
        self.assertIn(client_data.APPROVED_RELPATH, output)
        self.assertIn(sha256(data), output)
        self.approved_list.write_text(approvals(("datos.csv", data)), encoding="utf-8")
        code, output = self.run_command()
        self.assertEqual(code, 0, output)

    def test_a_masked_path_is_not_offered_for_approval(self) -> None:
        """Principio 7: si la ruta del fichero lleva lo prohibido, no se ofrece aprobarlo (ni se escribe la ruta): hay que quitarlo."""
        self.list.write_text(json.dumps(PATTERNS), encoding="utf-8")
        (self.code / f"{WORD}.csv").write_bytes(b"1\n")
        code, output = self.run_command()
        self.assertEqual(code, 1, output)
        self.assertNotIn(WORD, output)
        self.assertNotIn(sha256(b"1\n"), output)

    def test_a_missing_list_of_approved_files_fails(self) -> None:
        """Principio 7: sin la lista de aprobados, el guardián falla aunque no haya ningún fichero de datos."""
        self.list.write_text(json.dumps(PATTERNS), encoding="utf-8")
        self.approved_list.unlink()
        self.assertEqual(self.run_command()[0], 1)

    def test_any_option_is_a_usage_error(self) -> None:
        """Principio 7: no hay opciones: ninguna lo desactiva."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            for args in (["--sin-comprobar"], [str(self.docs), "x"]):
                self.assertEqual(check_client_data.main(args, root=self.code), 2)

    def test_the_tools_hold_no_pattern_of_the_list(self) -> None:
        """Principio 7: el guardián no lleva ningún patrón: los lee de la documentación."""
        root = Path(client_data.__file__).resolve().parent
        for path in (root / "client_data.py", root.parent / "check_client_data.py"):
            with self.subTest(path=path.name):
                self.assertNotIn("(?i)", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
