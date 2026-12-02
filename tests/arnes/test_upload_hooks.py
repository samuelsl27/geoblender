# SPDX-License-Identifier: GPL-3.0-or-later
"""Los ganchos de git **de verdad**, caso a caso (constitución, principio 7: en el código
no entran datos de clientes). Las ejecuta ``tools/check.py --completo`` (paso «arnés»),
que la publicación exige: cada gancho arranca un Python y pesan demasiado para cada tarea.
Su lógica y una prueba de humo están en ``tests/unit/tools/test_upload_gate.py``.

Todo en una carpeta del proyecto de prueba y un remoto desnudo local
(``tests.support.upload_project``): nunca se toca un remoto de verdad.
"""

from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path

from tests.support import gitrepo, mirror, resources
from tests.support.repo import tools_on_path
from tests.support.upload_project import MAIN, WORD, Project

tools_on_path()

import publish  # noqa: E402
from gbtools import blender, client_data, layout, upload_gate  # noqa: E402


class ProjectTest(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Project(self)

    def assertBlocked(self, result, *texts: str) -> str:
        output = f"{result.stdout}{result.stderr}"
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("BLOQUEADO", output)
        for text in texts:
            self.assertIn(text, output)
        self.assertNotIn(WORD, output.replace(str(self.project.base), ""))
        return output


@resources.requires(gitrepo.GIT, gitrepo.GIT_HINT)
class CommitHooksTest(ProjectTest):
    def test_the_message_and_the_staged_files_are_checked(self) -> None:
        """Principio 7: «commit-msg» mira el mensaje y «pre-commit», los nombres y el contenido preparados, también lo que pide aprobación; lo limpio pasa."""
        project = self.project
        start = project.head()
        self.assertEqual(project.commit("a.md", "limpio\n").returncode, 0)
        clean = project.head()
        self.assertNotEqual(clean, start)
        self.assertBlocked(project.commit("b.md", "limpio\n", f"docs: sobre {WORD}"), "mensaje del commit:1: [P-NOMBRE]")
        project.git("reset", "-q", "--hard")
        for relpath, text, wanted in (
            ("c.md", f"x\n{WORD}\n", "c.md:2: [P-NOMBRE]"),
            (f"{WORD}.md", "limpio\n", "***.md (en la ruta): [P-NOMBRE]"),
            ("d.csv", "1;2\n", f"d.csv (en la ruta): [{client_data.UNAPPROVED}]"),
        ):
            with self.subTest(relpath=relpath):
                self.assertBlocked(project.commit(relpath, text), wanted)
                self.assertEqual(project.head(), clean)
                project.git("reset", "-q", "--hard")

    def test_a_partial_commit_is_checked_by_what_it_really_commits(self) -> None:
        """Principio 7: en un commit de unas rutas, «pre-commit» mira el índice con el que git confirma: ni deja pasar el contenido nuevo de la ruta ni mira lo preparado que se queda fuera."""
        project = self.project
        self.assertEqual(project.commit("a.md", "uno\n").returncode, 0)
        project.write("otro.md", f"{WORD}\n")
        project.git("add", "--", "otro.md")
        project.write("a.md", "dos\n")
        result = project.run("commit", "-q", "-m", "docs: dos", "--", "a.md")
        self.assertEqual(result.returncode, 0, result.stderr)
        project.write("a.md", f"{WORD}\n")  # sin preparar
        self.assertBlocked(project.run("commit", "-q", "-m", "docs: tres", "--", "a.md"), "a.md:1: [P-NOMBRE]")

    def test_without_the_lists_nothing_is_committed(self) -> None:
        """Principio 7: sin la lista de lo prohibido o la de aprobados, los ganchos fallan cerrados."""
        project = self.project
        for relpath in (client_data.LIST_RELPATH, client_data.APPROVED_RELPATH):
            path = project.docs / relpath
            saved = path.read_bytes()
            for broken in (None, b"{}"):
                with self.subTest(lista=relpath, rota=broken):
                    if broken is None:
                        path.unlink()
                    else:
                        path.write_bytes(broken)
                    self.assertBlocked(project.commit("a.md", f"{broken}\n"))
                    path.write_bytes(saved)

    def test_a_branch_older_than_the_hooks_is_blocked(self) -> None:
        """Principio 7: en una rama sin ``tools/githooks`` (anterior a los ganchos), git no los salta: el enlace instalado en ``.git`` falla cerrado, y tampoco deja subir."""
        project = self.project
        empty = project.git("hash-object", "-t", "tree", "-w", "--stdin")
        old = project.git("commit-tree", empty, "-m", "chore: antigua")
        project.git("update-ref", "refs/heads/archivo/vieja", old)
        project.git("checkout", "-q", "archivo/vieja")
        self.assertFalse((project.code / "tools" / "githooks").exists())
        self.assertBlocked(project.commit("a.md", "limpio\n"))
        self.assertBlocked(project.push("origin", "refs/heads/archivo/vieja"))
        self.assertEqual(project.remote_refs(), {})


@resources.requires(gitrepo.GIT, gitrepo.GIT_HINT)
class PushHookTest(ProjectTest):
    def test_only_an_authorized_push_of_main_goes_out_and_only_once(self) -> None:
        """Principio 7: sin autorización «pre-push» bloquea; con la de ``authorize`` sube ``main`` una vez, y la autorización se gasta."""
        project = self.project
        self.assertBlocked(project.push(), "tools/publish.py")
        self.assertEqual(project.remote_refs(), {})
        upload = project.authorize()
        self.assertEqual((upload.sha, upload.ref, upload.fast_forward), (project.head(), MAIN, True))
        self.assertTrue(project.authorization.is_file())
        result = project.push()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(project.remote_refs(), {MAIN: project.head()})
        self.assertFalse(project.authorization.exists())
        self.assertEqual(project.commit("a.md", "limpio\n").returncode, 0)
        self.assertBlocked(project.push(), "autorización")

    def test_other_refs_and_deletions_are_rejected_even_with_an_authorization(self) -> None:
        """Principio 7: con git de verdad, ninguna referencia que no sea ``main`` sale (ni ramas ``archivo/*`` o ``feat/*``, ni etiquetas, ni ``main`` con otro nombre), ni se borra nada en el remoto."""
        project = self.project
        project.authorize()
        self.assertEqual(project.push().returncode, 0)
        before = project.remote_refs()
        self.assertEqual(project.commit("a.md", "limpio\n").returncode, 0)
        project.git("branch", "archivo/guardada")
        project.git("branch", "feat/otra")
        project.git("tag", "-a", "v9", "-m", "x")
        cases = (
            ("origin", "refs/heads/archivo/guardada"),
            ("origin", "refs/heads/feat/otra"),
            ("origin", "refs/heads/archivo/guardada:refs/heads/main"),
            ("origin", f"{MAIN}:refs/heads/copia"),
            ("origin", "refs/tags/v9"),
            ("origin", f"{MAIN}:{MAIN}", "refs/heads/feat/otra"),
            ("--all", "origin"),
            ("--follow-tags", "origin", f"{MAIN}:{MAIN}"),
            ("origin", f":{MAIN}"),
        )
        for args in cases:
            with self.subTest(args=args):
                project.authorize()
                self.assertBlocked(project.push(*args))
                self.assertEqual(project.remote_refs(), before)
                self.assertFalse(project.authorization.exists())

    def test_the_one_forced_push_of_a_new_root_goes_through_the_same_door(self) -> None:
        """Principio 7: la subida forzada de una raíz nueva (una sola, con ``--force-with-lease``) pasa por la misma puerta: ``authorize`` mira el commit raíz entero y la autoriza sin ninguna opción de forzado en la publicación."""
        project = self.project
        project.authorize()
        self.assertEqual(project.push().returncode, 0)
        old = project.head()
        root = project.commit_without_hooks("chore: historial nuevo", parent=None)
        upload = project.inspect()
        self.assertEqual((upload.fast_forward, upload.remote_sha, upload.sha), (False, old, root))
        self.assertEqual([commit.sha for commit in upload.outgoing.commits], [root])
        lease = f"--force-with-lease={MAIN}:{upload.remote_sha}"
        self.assertBlocked(project.push(lease, "origin", f"{MAIN}:{MAIN}"))
        self.assertEqual(project.remote_refs(), {MAIN: old})
        project.authorize(expected=upload)
        result = project.push(lease, "origin", f"{MAIN}:{MAIN}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(project.remote_refs(), {MAIN: root})
        self.assertFalse(project.authorization.exists())


@resources.requires(gitrepo.GIT, gitrepo.GIT_HINT)
class PublicationTest(ProjectTest):
    """``publish.main`` entero con la puerta de verdad, los ganchos de verdad y un remoto
    desnudo local; solo las comprobaciones (``check.py``) son simuladas."""

    def setUp(self) -> None:
        super().setUp()
        project = self.project
        (project.docs / ".gitignore").write_bytes(f"/{layout.CODE_DIR_IN_DOCS}/\n".encode())
        project.git("init", "-q", "-b", "main", cwd=project.docs)
        project.git("add", "-A", cwd=project.docs)
        project.git("commit", "-q", "-m", "docs: inicial", cwd=project.docs)
        project.write(layout.MANIFEST_RELPATH, 'blender_version_min = "5.2.0"\n')
        project.git("add", "-A")
        self.assertEqual(project.run("commit", "-q", "-m", "chore: manifiesto").returncode, 0)
        self.dest, self.profile = project.base / "destino", project.base / "perfil"
        self.dest.mkdir()
        mirror.write_photo(self.profile, self.dest, files={})

    def publish(self, *args: str) -> tuple[int, str]:
        project = self.project
        python = Path(sys.executable)
        install = blender.BlenderInstall(exe=python, python=python, version=(5, 2, 1))

        def git_runner(cmd: Sequence[str], *, env: Mapping[str, str] | None = None, cwd: Path | None = None,
                       timeout: float | None = None) -> subprocess.CompletedProcess[str]:
            return blender.run(cmd, env=project.env, cwd=cwd, timeout=timeout)

        def checks(cmd: Sequence[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(list(cmd), 0, "RESULTADO: VERDE (prueba)\n", "")

        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = publish.main(
                ["--destino", str(self.dest), *args], root=project.code,
                environ={"LOCALAPPDATA": str(self.profile)}, git_runner=git_runner, runner=checks,
                locate=lambda _minimum: install,
                gate=lambda root, docs: upload_gate.Gate(root, docs, environ=project.env),
            )
        return code, out.getvalue()

    def test_the_summary_first_and_the_push_only_with_its_hash(self) -> None:
        """Principio 7: sin confirmar, enseña lo que saldría y no sube ni refleja; con el hash que enseñó, sube ``main`` pasando por el gancho de verdad y refleja; la autorización no se queda."""
        project = self.project
        code, output = self.publish()
        self.assertEqual(code, publish.EXIT_UNCONFIRMED, output)
        self.assertIn(f"{publish.OPTION_CONFIRM} {project.head()[:12]}", output)
        self.assertEqual(project.remote_refs(), {})
        self.assertEqual(list(self.dest.iterdir()), [])
        code, output = self.publish(publish.OPTION_CONFIRM, project.head()[:12])
        self.assertEqual(code, 0, output)
        self.assertEqual(project.remote_refs(), {MAIN: project.head()})
        self.assertTrue((self.dest / layout.DOCS_MARKER).is_file())
        self.assertFalse(project.authorization.exists())


if __name__ == "__main__":
    unittest.main()
