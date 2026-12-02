# SPDX-License-Identifier: GPL-3.0-or-later
"""La puerta de las subidas (``gbtools.upload_gate``) y la lógica de los ganchos de git
(constitución, principio 7: en el código no entran datos de clientes).

La lógica de los ganchos se llama en el mismo proceso, sobre repositorios de verdad
(``tests.support.upload_project``), con una sola prueba de humo que los dispara de verdad
con git. La batería con ganchos reales, referencia a referencia, está en
``tests/arnes/test_upload_hooks.py`` (``tools/check.py --completo``, que la publicación
exige).
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

from tests.support import gitrepo, resources
from tests.support.repo import tools_on_path
from tests.support.upload_project import MAIN, WORD, Project

tools_on_path()

import githook  # noqa: E402
from gbtools import client_data, layout, upload_gate  # noqa: E402


class ConfirmTest(unittest.TestCase):
    def test_the_confirmation_names_the_hash_of_what_goes_out(self) -> None:
        """Principio 7: la confirmación es el hash de lo que se sube, al menos 7 cifras de su principio."""
        sha = "1a2b3c4d5e6f" + "0" * 28
        for good in (sha, sha[:7], sha[:12].upper(), f" {sha[:12]} "):
            with self.subTest(good=good):
                self.assertTrue(upload_gate.confirms(good, sha))
        for bad in (None, "", sha[:6], sha[1:9], "si", "x" * 12, sha + "0", "HEAD", "main"):
            with self.subTest(bad=bad):
                self.assertFalse(upload_gate.confirms(bad, sha))


@resources.requires(gitrepo.GIT, gitrepo.GIT_HINT)
class SmokeTest(unittest.TestCase):
    def test_the_three_hooks_really_run_from_git(self) -> None:
        """Principio 7: instalados, git ejecuta de verdad los tres ganchos: bloquea el mensaje y lo preparado con lo prohibido y la subida sin autorización; con ella, sube ``main`` una vez."""
        project = Project(self)
        for result in (project.commit("a.md", "limpio\n", f"docs: {WORD}"), project.commit("a.md", f"{WORD}\n"), project.push()):
            output = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn("BLOQUEADO", output)
            self.assertNotIn(WORD, output)
        project.git("reset", "-q", "--hard")
        self.assertEqual(project.commit("a.md", "limpio\n").returncode, 0)
        project.authorize()
        result = project.push()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(project.remote_refs(), {MAIN: project.head()})
        self.assertFalse(project.authorization.exists())


@resources.requires(gitrepo.GIT, gitrepo.GIT_HINT)
class GateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Project(self)
        self.url = self.project.remote.as_posix()

    def blocks(self, text: str, url: str | None = None, clock=upload_gate.now) -> str:
        """Los motivos de «pre-push» para la entrada ``text`` (tiene que haberlos)."""
        found = upload_gate.check_push(self.project.code, url or self.url, text, environ=self.project.env, clock=clock)
        self.assertTrue(found, text)
        self.assertFalse(self.project.authorization.exists(), "el intento gasta la autorización")
        return "\n".join(found)

    def line(self, sha: str | None = None, remote_sha: str = upload_gate.ZERO, local: str = MAIN, remote: str = MAIN) -> str:
        return f"{local} {sha or self.project.head()} {remote} {remote_sha}\n"

    def grant(self, created: float | None = None) -> None:
        """Escribe a mano una autorización válida como la de ``authorize`` (sin preguntar ni
        escanear): para las pruebas que solo miran lo que hace «pre-push» con ella."""
        data = {"version": upload_gate.AUTH_VERSION, "ref": MAIN, "sha": self.project.head(), "remote_sha": upload_gate.ZERO,
                "url": self.url, "created": upload_gate.now() if created is None else created}
        self.project.authorization.write_text(json.dumps(data), encoding="utf-8")

    def hook(self, *args: str, stdin: str | None = None) -> tuple[int, str]:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = githook.main(list(args), root=self.project.code, environ=self.project.env, stdin=stdin)
        return code, err.getvalue()

    def test_pre_push_passes_only_what_was_authorized_and_only_once(self) -> None:
        """Principio 7: «pre-push» deja pasar exactamente lo autorizado y una vez; sin autorización dice que sube tools/publish.py."""
        self.assertIn("tools/publish.py", self.blocks(self.line()))
        self.project.authorize()
        self.assertEqual(upload_gate.check_push(self.project.code, self.url, self.line(), environ=self.project.env), [])
        self.assertIn("autorización", self.blocks(self.line()))
        self.assertEqual(upload_gate.check_push(self.project.code, self.url, "", environ=self.project.env), [])

    def test_pre_push_rejects_every_other_ref_and_deletions(self) -> None:
        """Principio 7: ni otra rama, ni una etiqueta, ni ``main`` con otro nombre o desde otra referencia, ni dos referencias, ni un borrado; aunque haya autorización."""
        sha = self.project.head()
        for text in (
            self.line(local="refs/heads/archivo/x", remote="refs/heads/archivo/x"),
            self.line(local="refs/heads/feat/x"),
            self.line(local="HEAD"),
            self.line(local=sha),
            self.line(remote="refs/heads/copia"),
            self.line(local="refs/tags/v1", remote="refs/tags/v1"),
            self.line() + self.line(local="refs/heads/feat/x", remote="refs/heads/feat/x"),
            self.line() + self.line(),
            f"(delete) {upload_gate.ZERO} {MAIN} {sha}\n",
            "una línea rara\n",
        ):
            with self.subTest(text=text):
                self.grant()
                with contextlib.suppress(upload_gate.GuardProblem):
                    self.blocks(text)
                self.assertFalse(self.project.authorization.exists())

    def test_the_authorization_is_bound_to_what_was_shown_and_expires(self) -> None:
        """Principio 7: la autorización es de un commit, un remoto y lo que el remoto tenía, y caduca."""
        sha = self.project.head()
        for text, url, clock in (
            (self.line(sha="1" * 40), None, upload_gate.now),
            (self.line(remote_sha=sha), None, upload_gate.now),
            (self.line(), "https://github.invalid/otro.git", upload_gate.now),
            (self.line(), None, lambda: upload_gate.now() + upload_gate.AUTH_MAX_AGE_S + 5),
            (self.line(), None, lambda: upload_gate.now() - upload_gate.AUTH_CLOCK_SLACK_S - 5),
        ):
            with self.subTest(text=text, url=url):
                self.grant()
                self.assertIn("autorización", self.blocks(text, url, clock))
        for broken in (b"no es json", b"[]", b'{"version": 99}'):
            with self.subTest(broken=broken):
                self.project.authorization.write_bytes(broken)
                self.assertIn("autorización", self.blocks(self.line()))

    def test_authorize_refuses_what_it_should(self) -> None:
        """Principio 7: no se autoriza con otra confirmación, sin los ganchos activos ni si lo que saldría ya no es lo enseñado; y una autorización anterior se borra al intentarlo."""
        project = self.project
        shown = project.inspect()
        project.authorize()
        for confirm in ("", "1234567", project.head()[:6]):
            with self.subTest(confirm=confirm), self.assertRaises(upload_gate.GuardProblem):
                project.authorize(confirm)
            self.assertFalse(project.authorization.exists())
        project.write("a.md", "limpio\n")
        project.git("add", "-A")
        project.commit_without_hooks("docs: otro")
        with self.assertRaises(upload_gate.GuardProblem) as caught:
            project.authorize(expected=shown)
        self.assertIn("ya no es lo que se enseñó", str(caught.exception))
        project.git("config", "--unset", "core.hooksPath")
        with self.assertRaises(upload_gate.GuardProblem) as caught:
            project.authorize()
        self.assertIn("ganchos", str(caught.exception))
        self.assertFalse(project.authorization.exists())

    def test_a_dirty_commit_in_the_middle_blocks_the_authorization_and_the_hook(self) -> None:
        """Principio 7: un commit intermedio con lo prohibido, aunque la punta esté limpia, no se autoriza; y con una autorización escrita a mano, «pre-push» lo encuentra igual."""
        project = self.project
        project.write("sucio.md", f"{WORD}\n")
        project.git("add", "-A")
        project.commit_without_hooks("chore: uno")
        project.git("rm", "-q", "--", "sucio.md")
        tip = project.commit_without_hooks("chore: dos")
        upload = project.inspect()
        self.assertEqual([hit.ident for hit in upload.hits], ["P-NOMBRE"])
        with self.assertRaises(upload_gate.GuardProblem) as caught:
            project.authorize()
        self.assertNotIn(WORD, "\n".join([str(caught.exception), *caught.exception.lines]))
        forged = {"version": upload_gate.AUTH_VERSION, "ref": MAIN, "sha": tip, "remote_sha": upload.remote_sha,
                  "url": upload.url, "created": upload_gate.now()}
        project.authorization.write_text(json.dumps(forged), encoding="utf-8")
        self.assertIn("sucio.md:1: [P-NOMBRE]", self.blocks(self.line(tip)))

    def test_pre_push_needs_the_lists_of_the_folder_that_holds_the_code(self) -> None:
        """Principio 7: sin la lista, «pre-push» bloquea aunque haya autorización, y solo vale la documentación que contiene al código, no la de una variable."""
        project = self.project
        project.authorize()
        elsewhere = project.base / "otra-documentacion"
        (elsewhere / "docs" / "bancos").mkdir(parents=True)
        for relpath in (layout.DOCS_MARKER, client_data.LIST_RELPATH, client_data.APPROVED_RELPATH):
            (elsewhere / relpath).write_bytes((project.docs / relpath).read_bytes())
        (project.docs / client_data.LIST_RELPATH).unlink()
        project.env[layout.ENV_DOCS_DIR] = str(elsewhere)
        code, output = self.hook("pre-push", "origin", self.url, stdin=self.line())
        self.assertEqual(code, 1, output)
        self.assertIn(client_data.LIST_RELPATH, output)

    def test_a_variable_cannot_swap_the_lists_of_the_commit_hooks(self) -> None:
        """Principio 7: si la carpeta que contiene al código es la documentación, los ganchos de commit usan sus listas aunque ``GEOBLENDER_DOCS_DIR`` apunte a otras más flojas."""
        project = self.project
        loose = project.base / "listas-flojas"
        (loose / "docs" / "bancos").mkdir(parents=True)
        (loose / layout.DOCS_MARKER).write_text("x\n", encoding="utf-8")
        weak = {"version": 1, "patrones": [{"id": "P-NADA", "regex": "no-casa-con-nada"}]}
        (loose / client_data.LIST_RELPATH).write_text(json.dumps(weak), encoding="utf-8")
        (loose / client_data.APPROVED_RELPATH).write_bytes((project.docs / client_data.APPROVED_RELPATH).read_bytes())
        project.env[layout.ENV_DOCS_DIR] = str(loose)
        message = project.base / "mensaje.txt"
        message.write_text(f"docs: {WORD}\n", encoding="utf-8")
        project.write("a.md", f"{WORD}\n")
        project.git("add", "-A")
        for args in (("commit-msg", str(message)), ("pre-commit",)):
            with self.subTest(args=args[0]):
                self.assertEqual(self.hook(*args)[0], 1)

    def test_commit_msg_and_pre_commit_check_the_message_and_what_is_staged(self) -> None:
        """Principio 7: «commit-msg» mira el mensaje entero (también las líneas comentadas) y «pre-commit», los nombres y el contenido preparados y lo que pide aprobación; sin la lista, o con cualquier error, bloquean."""
        project = self.project
        message = project.base / "mensaje.txt"
        message.write_text(f"docs: nota\n\n# ------------------------ >8 ------------------------\n# {WORD}\n", encoding="utf-8")
        code, output = self.hook("commit-msg", str(message))
        self.assertEqual(code, 1, output)
        self.assertIn("mensaje del commit:4: [P-NOMBRE]", output)
        self.assertNotIn(WORD, output)
        self.assertEqual(self.hook("pre-commit"), (0, ""))
        project.write("c.md", f"x\n{WORD}\n")
        project.write(f"{WORD}.md", "limpio\n")
        project.write("d.csv", "1;2\n")
        self.assertEqual(self.hook("pre-commit"), (0, ""), "lo que no está preparado no cuenta")
        project.git("add", "-A")
        code, output = self.hook("pre-commit")
        self.assertEqual(code, 1, output)
        for wanted in ("c.md:2: [P-NOMBRE]", "***.md (en la ruta): [P-NOMBRE]", f"d.csv (en la ruta): [{client_data.UNAPPROVED}]"):
            self.assertIn(wanted, output)
        self.assertNotIn(WORD, output)
        for args in (("commit-msg", str(project.base / "no-hay")), ("otro-gancho",), ()):
            with self.subTest(args=args):
                self.assertEqual(self.hook(*args)[0], 1)
        (project.docs / client_data.APPROVED_RELPATH).unlink()
        project.git("reset", "-q")
        self.assertEqual(self.hook("pre-commit")[0], 1)

    def test_hooks_problem_says_when_they_are_not_active(self) -> None:
        """Principio 7: se sabe si los ganchos están activos: sin ``core.hooksPath``, con otra carpeta, con un enlace cambiado, sin un gancho versionado, con finales CRLF o sin el Python, no lo están."""
        project = self.project

        def problem() -> str | None:
            return upload_gate.hooks_problem(project.code, environ=project.env)

        self.assertIsNone(problem())
        configured = project.git("config", "--get", "core.hooksPath")
        for value in (None, "tools/githooks"):
            with self.subTest(hooksPath=value):
                if value is None:
                    project.git("config", "--unset", "core.hooksPath")
                else:
                    project.git("config", "core.hooksPath", value)
                self.assertIn("core.hooksPath", problem() or "")
                project.git("config", "core.hooksPath", configured)
        stub = project.code / ".git" / upload_gate.HOOKS_FOLDER / "pre-push"
        versioned = project.code / client_data.HOOKS_RELPATH / "pre-push"
        for path in (stub, versioned):
            saved = path.read_bytes()
            for broken in (b"#!/bin/sh\nexit 0\n" if path == stub else saved.replace(b"\n", b"\r\n"), None):
                with self.subTest(fichero=path.parent.name, roto=broken is not None):
                    if broken is None:
                        path.unlink()
                    else:
                        path.write_bytes(broken)
                    self.assertIn("pre-push", problem() or "")
                    path.write_bytes(saved)
        project.git("config", upload_gate.PYTHON_KEY, "C:/no/hay/python.exe")
        self.assertIn("Python", problem() or "")
        upload_gate.install_hooks(project.code, Path(sys.executable), environ=project.env)
        self.assertIsNone(problem())

    def test_the_summary_names_the_remote_the_commits_and_the_files(self) -> None:
        """Principio 7: lo que se enseña antes de subir dice el remoto, de qué commit a cuál, los commits, los ficheros y los binarios; una subida que no es un avance lo dice."""
        project = self.project
        old = project.head()
        project.git("push", "-q", "--no-verify", "origin", f"{MAIN}:{MAIN}")  # el remoto de prueba ya tiene el primero
        project.write("a.md", "limpio\n")
        project.git("add", "-A")
        project.commit_without_hooks("docs: nota")
        upload = project.inspect()
        text = "\n".join(upload.summary())
        for fact in (self.url, old[:7], upload.sha[:7], "docs: nota", "A    a.md", "1 commit", "(aprobados): 0"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)
        self.assertEqual((upload.confirm_hint, upload.fast_forward, upload.remote_sha), (upload.sha[:12], True, old))
        project.commit_without_hooks("chore: historial nuevo", parent=None)
        upload = project.inspect()
        self.assertFalse(upload.fast_forward)
        self.assertIn("forzada", "\n".join(upload.summary()))
        self.assertEqual({status for status, _path in upload.outgoing.files()}, {"A"})

    def test_nothing_to_push_and_an_unreachable_remote(self) -> None:
        """Principio 7: sin nada que subir no se autoriza; y si no se puede preguntar al remoto qué tiene, no se puede saber lo que saldría: es un fallo."""
        project = self.project
        project.git("push", "-q", "--no-verify", "origin", f"{MAIN}:{MAIN}")
        self.assertTrue(project.inspect().nothing)
        with self.assertRaises(upload_gate.GuardProblem):
            project.authorize()
        project.git("remote", "set-url", "origin", (project.base / "no-hay.git").as_posix())
        with self.assertRaises(upload_gate.GuardProblem):
            project.inspect()


if __name__ == "__main__":
    unittest.main()
