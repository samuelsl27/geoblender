# SPDX-License-Identifier: GPL-3.0-or-later
"""El escaneo de lo que se subiría (``gbtools.upload_scan``; constitución, principio 7: en
el código no entran datos de clientes, y lo que sale del PC es también el historial).

Mira cada commit que el remoto no tiene: el contenido entero de cada fichero añadido o
cambiado, su ruta, los mensajes y los autores, y los nombres de referencias y etiquetas.
**Todos los patrones son inventados.** Los historiales se escriben con ``git fast-import``
(un solo proceso) en repositorios temporales, con la configuración de git aislada.
"""

from __future__ import annotations

import dataclasses
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support import gitrepo, resources
from tests.support.repo import tools_on_path

tools_on_path()

from gbtools import client_data, upload_scan  # noqa: E402

WORD = "yacimientoinventado"
FIGURE = "4242424"
RULES = client_data.parse_rules(json.dumps({"version": 1, "patrones": [
    {"id": "P-NOMBRE", "regex": "(?i)" + WORD, "pistas": [WORD]},
    {"id": "P-CIFRA", "regex": r"(?<!\d)4[ .]?242[ .]?424(?!\d)", "pistas": ["424"]},
]}))
MAIN = upload_scan.MAIN_REF
ZERO = "0" * 40
WHO = "Persona Inventada <persona@geoblender.invalid>"


class History:
    """Un repositorio temporal con el historial que se escribe con ``git fast-import``."""

    def __init__(self, test: unittest.TestCase) -> None:
        folder = tempfile.TemporaryDirectory(prefix="gb-subida-", ignore_cleanup_errors=True)
        test.addCleanup(folder.cleanup)
        base = Path(folder.name).resolve()
        self.root = base / "repo"
        self.root.mkdir()
        self.env = gitrepo.isolated_env(None, base)
        self.marks = base / "marcas"
        self.stream: list[bytes] = []
        self.count = 0
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str, data: bytes | None = None) -> str:
        result = subprocess.run(["git", *args], cwd=self.root, env=self.env, input=data,
                                capture_output=True, timeout=gitrepo.GIT_TIMEOUT_S)
        if result.returncode != 0:
            raise AssertionError(f"git {' '.join(args)}: {result.stderr.decode('utf-8', 'replace')}")
        return result.stdout.decode("utf-8", "replace")

    @staticmethod
    def _data(data: bytes) -> bytes:
        return b"data %d\n%s\n" % (len(data), data)

    def commit(self, files: dict[str, bytes | str | None] | None = None, *, message: str = "chore: cambio",
               ref: str = MAIN, parent: int | None = None, merge: int | None = None, root: bool = False,
               author: str = WHO, committer: str = WHO, modes: dict[str, str] | None = None) -> int:
        """Apunta un commit y devuelve su marca. ``files``: ruta → contenido (``None``: se
        borra). Sin ``parent`` sigue la rama; con ``root``, empieza una historia nueva."""
        self.count += 1
        mark = self.count
        if root:
            self.stream.append(b"reset %s\n" % ref.encode())
        part = [b"commit %s\n" % ref.encode(), b"mark :%d\n" % mark,
                f"author {author} {1000 + mark} +0000\n".encode(), f"committer {committer} 4242424 +0000\n".encode(),
                self._data(message.encode("utf-8"))]
        if parent is not None:
            part.append(b"from :%d\n" % parent)
        if merge is not None:
            part.append(b"merge :%d\n" % merge)
        for path, content in (files or {}).items():
            if content is None:
                part.append(f"D {path}\n".encode())
                continue
            mode = (modes or {}).get(path, "100644")
            if mode == "160000":
                part.append(f"M {mode} {content} {path}\n".encode())
                continue
            data = content.encode("utf-8") if isinstance(content, str) else content
            part.extend((f"M {mode} inline {path}\n".encode(), self._data(data)))
        self.stream.append(b"".join(part) + b"\n")
        return mark

    def tag(self, name: str, mark: int, message: str = "etiqueta", tagger: str = WHO) -> None:
        self.stream.append(b"tag %s\nfrom :%d\n" % (name.encode(), mark)
                           + f"tagger {tagger} 1000 +0000\n".encode() + self._data(message.encode("utf-8")))

    def write(self) -> dict[int, str]:
        """Escribe lo apuntado y devuelve el commit de cada marca."""
        args = ["fast-import", "--quiet", "--force", f"--export-marks={self.marks}"]
        if self.marks.exists():
            args.append(f"--import-marks={self.marks}")
        self.git(*args, data=b"".join(self.stream))
        self.stream.clear()
        rows = (line.split() for line in self.marks.read_text(encoding="ascii").splitlines())
        return {int(mark[1:]): sha for mark, sha in rows}


def update(sha: str, remote_sha: str = ZERO, local: str = MAIN, remote: str = MAIN) -> upload_scan.RefUpdate:
    return upload_scan.RefUpdate(local, sha, remote, remote_sha)


@resources.requires(gitrepo.GIT, gitrepo.GIT_HINT)
class ScanOutgoingTest(unittest.TestCase):
    def setUp(self) -> None:
        self.history = History(self)

    def scan(self, *updates: upload_scan.RefUpdate, rules: client_data.Rules = RULES) -> list[str]:
        _outgoing, hits = upload_scan.scan(self.history.root, updates, rules, environ=self.history.env)
        return [str(hit) for hit in hits]

    def test_a_new_root_commit_is_scanned_whole(self) -> None:
        """Principio 7: de un commit raíz que el remoto no tiene se mira todo: contenido, rutas y mensaje; también si el remoto tiene otra historia (la subida de una raíz nueva)."""
        old = self.history.commit({"viejo.md": "limpio\n"})
        new = self.history.commit({"a.md": f"x\n{WORD}\n", f"d/{WORD}.py": "limpio\n"}, root=True,
                                  ref="refs/heads/raiz", message=f"feat: inicial\n\ncuenta {FIGURE}")
        shas = self.history.write()
        short = shas[new][:7]
        found = self.scan(update(shas[new], shas[old]))
        self.assertCountEqual(found, [f"mensaje del commit {short}:3: [P-CIFRA]", f"commit {short}: a.md:2: [P-NOMBRE]",
                                      f"commit {short}: d/***.py (en la ruta): [P-NOMBRE]"])
        outgoing = upload_scan.collect(self.history.root, [update(shas[new], shas[old])], environ=self.history.env)
        self.assertEqual([commit.sha for commit in outgoing.commits], [shas[new]])
        self.assertEqual(len(outgoing.changes), 2)

    def test_what_the_remote_has_is_not_scanned_again(self) -> None:
        """Principio 7 (control negativo): lo que ya está en el remoto no cuenta; solo los commits nuevos y lo que cambian."""
        base = self.history.commit({"antiguo.md": f"{WORD}\n"}, message=f"ya subido: {WORD}")
        tip = self.history.commit({"nuevo.md": "limpio\n"})
        shas = self.history.write()
        self.assertEqual(self.scan(update(shas[tip], shas[base])), [])

    def test_without_the_remote_commit_here_everything_is_scanned(self) -> None:
        """Principio 7: si el commit del remoto no está en el repositorio, no se descuenta nada: se mira toda la historia (fallar de más)."""
        self.history.commit({"antiguo.md": f"{WORD}\n"})
        tip = self.history.commit({"nuevo.md": "limpio\n"})
        shas = self.history.write()
        self.assertEqual(len(self.scan(update(shas[tip], "9" * 40))), 1)

    def test_a_file_that_a_later_commit_removes_or_cleans_is_caught(self) -> None:
        """Principio 7: lo que un commit intermedio añade y otro quita después también se sube: se encuentra por su contenido y por su ruta."""
        base = self.history.commit({"a.md": "limpio\n"})
        dirty = self.history.commit({"a.md": f"{WORD}\n", f"{WORD}.md": "limpio\n"})
        clean = self.history.commit({"a.md": "limpio otra vez\n", f"{WORD}.md": None})
        shas = self.history.write()
        short = shas[dirty][:7]
        self.assertCountEqual(self.scan(update(shas[clean], shas[base])),
                              [f"commit {short}: a.md:1: [P-NOMBRE]", f"commit {short}: ***.md (en la ruta): [P-NOMBRE]"])

    def test_an_unapproved_data_file_of_an_intermediate_commit_is_caught(self) -> None:
        """Principio 7: un binario o un fichero de datos de un commit intermedio pide su aprobación aunque la punta ya no lo tenga."""
        base = self.history.commit({"a.md": "limpio\n"})
        added = self.history.commit({"datos.csv": "1;2\n", "i.png": b"\x89PNG\x00"})
        tip = self.history.commit({"datos.csv": None, "i.png": None})
        shas = self.history.write()
        short, updates = shas[added][:7], update(shas[tip], shas[base])
        self.assertCountEqual(self.scan(updates), [f"commit {short}: datos.csv (en la ruta): [{client_data.UNAPPROVED}]",
                                                   f"commit {short}: i.png (en la ruta): [{client_data.UNAPPROVED}]"])
        approved = frozenset({("datos.csv", client_data.fingerprint(b"1;2\n")), ("i.png", client_data.fingerprint(b"\x89PNG\x00"))})
        self.assertEqual(self.scan(updates, rules=dataclasses.replace(RULES, approved=approved)), [])

    def test_a_new_name_for_the_same_content_is_scanned(self) -> None:
        """Principio 7: renombrar a un nombre prohibido, sin cambiar el contenido, se encuentra por la ruta."""
        base = self.history.commit({"a.md": "limpio\n"})
        tip = self.history.commit({"a.md": None, f"{WORD}.md": "limpio\n"})
        shas = self.history.write()
        self.assertEqual(self.scan(update(shas[tip], shas[base])), [f"commit {shas[tip][:7]}: ***.md (en la ruta): [P-NOMBRE]"])

    def test_the_content_that_only_a_merge_adds_is_scanned(self) -> None:
        """Principio 7: lo que solo aparece en una fusión (ni en un padre ni en otro) también se mira."""
        base = self.history.commit({"a.md": "limpio\n"})
        side = self.history.commit({"b.md": "limpio\n"}, ref="refs/heads/lado", parent=base)
        other = self.history.commit({"c.md": "limpio\n"}, parent=base)
        merged = self.history.commit({"b.md": "limpio\n", "fusion.md": f"{WORD}\n"}, parent=other, merge=side)
        shas = self.history.write()
        self.assertEqual(self.scan(update(shas[merged], shas[base])), [f"commit {shas[merged][:7]}: fusion.md:1: [P-NOMBRE]"])

    def test_messages_authors_and_committers_are_scanned_but_not_dates_or_hashes(self) -> None:
        """Principio 7: el mensaje, el autor y quien confirma se miran; las fechas y los identificadores de git no (el guardián de la prueba casa con la fecha que llevan todos los commits)."""
        base = self.history.commit({"a.md": "limpio\n"})
        one = self.history.commit({"a.md": "1\n"}, author=f"{WORD.title()} <x@geoblender.invalid>")
        two = self.history.commit({"a.md": "2\n"}, committer=f"Alguien <{WORD}@geoblender.invalid>")
        three = self.history.commit({"a.md": "3\n"}, message="docs: nada\n\n" + WORD)
        shas = self.history.write()
        self.assertEqual(self.scan(update(shas[three], shas[base])),
                         [f"autor del commit {shas[one][:7]}:1: [P-NOMBRE]", f"autor del commit {shas[two][:7]}:2: [P-NOMBRE]",
                          f"mensaje del commit {shas[three][:7]}:3: [P-NOMBRE]"])

    def test_ref_names_are_scanned_also_when_nothing_new_goes_with_them(self) -> None:
        """Principio 7: el nombre de la rama de origen y el de la del remoto se miran, aunque no lleven commits nuevos o sean un borrado."""
        base = self.history.commit({"a.md": "limpio\n"})
        shas = self.history.write()
        found = self.scan(update(shas[base], shas[base], local=f"refs/heads/{WORD}"),
                          update(ZERO, shas[base], local="(delete)", remote=f"refs/heads/x-{FIGURE}"))
        self.assertEqual(found, ["nombre de referencia:1: [P-NOMBRE]", "nombre de referencia:1: [P-CIFRA]"])

    def test_annotated_tags_give_their_name_message_and_tagger(self) -> None:
        """Principio 7: de una etiqueta anotada se miran su nombre, su mensaje y quien la pone, además de los commits que trae."""
        base = self.history.commit({"a.md": "limpio\n"})
        tip = self.history.commit({"b.md": "limpio\n"})
        self.history.tag(f"v1-{WORD}", tip, message=f"versión {FIGURE}", tagger=f"{WORD} <t@geoblender.invalid>")
        shas = self.history.write()
        tag = self.history.git("rev-parse", f"refs/tags/v1-{WORD}").strip()
        found = self.scan(update(tag, ZERO, local="refs/tags/v1", remote="refs/tags/v1"), rules=RULES)
        self.assertTrue(all(item.startswith(f"etiqueta {tag[:7]}:") for item in found), found)
        self.assertEqual(sorted(item.rsplit(" ", 1)[1] for item in found), ["[P-CIFRA]", "[P-NOMBRE]", "[P-NOMBRE]"])
        outgoing = upload_scan.collect(self.history.root, [update(tag, shas[base])], environ=self.history.env)
        self.assertEqual([commit.sha for commit in outgoing.commits], [shas[tip]])

    def test_replace_refs_do_not_hide_what_goes_out(self) -> None:
        """Principio 7: un ``git replace`` que enseña otro commit limpio no engaña al escaneo: se mira el objeto que de verdad se sube."""
        base = self.history.commit({"a.md": "limpio\n"})
        dirty = self.history.commit({"a.md": f"{WORD}\n"})
        clean = self.history.commit({"a.md": "limpio\n"}, ref="refs/heads/otra", parent=base)
        shas = self.history.write()
        self.history.git("replace", shas[dirty], shas[clean])
        self.assertEqual(len(self.scan(update(shas[dirty], shas[base]))), 1)

    def test_links_and_submodules_cannot_be_reviewed(self) -> None:
        """Principio 7: un enlace simbólico o un submódulo en lo que se sube es un hallazgo: no se puede revisar."""
        base = self.history.commit({"a.md": "limpio\n"})
        tip = self.history.commit({"l.md": "a.md", "sub": "1" * 40}, modes={"l.md": "120000", "sub": "160000"})
        shas = self.history.write()
        short = shas[tip][:7]
        self.assertEqual(self.scan(update(shas[tip], shas[base])),
                         [f"commit {short}: l.md (en la ruta): [{upload_scan.UNREVIEWABLE}]",
                          f"commit {short}: sub (en la ruta): [{upload_scan.UNREVIEWABLE}]"])

    def test_what_cannot_be_walked_is_a_problem_and_not_a_pass(self) -> None:
        """Principio 7: si no se puede recorrer lo que se sube (un objeto que no existe, una referencia a un fichero, un historial recortado o injertado), el escaneo falla: no queda en verde."""
        tip = self.history.commit({"a.md": "limpio\n"})
        shas = self.history.write()
        blob = self.history.git("rev-parse", f"{shas[tip]}:a.md").strip()
        for sha in ("9" * 40, blob):
            with self.subTest(sha=sha[:4]), self.assertRaises(upload_scan.ScanProblem):
                self.scan(update(sha))
        for relpath in ("shallow", "info/grafts"):
            path = self.history.root / ".git" / relpath
            path.parent.mkdir(exist_ok=True)
            path.write_text(f"{shas[tip]}\n", encoding="ascii")
            with self.subTest(fichero=relpath), self.assertRaises(upload_scan.ScanProblem):
                self.scan(update(shas[tip]))
            path.unlink()

    def test_the_summary_of_what_goes_out(self) -> None:
        """Principio 7: lo que se enseña antes de subir: los commits con su asunto, los ficheros con lo que les pasa y cuáles son binarios o de datos."""
        base = self.history.commit({"a.md": "uno\n", "fuera.py": "x = 1\n"})
        self.history.commit({"b.csv": "1\n", "a.md": "dos\n"}, message="feat: dato\n\ncuerpo")
        tip = self.history.commit({"fuera.py": None, "b.csv": "2\n"}, message="chore: quitar")
        shas = self.history.write()
        outgoing = upload_scan.collect(self.history.root, [update(shas[tip], shas[base])], environ=self.history.env)
        self.assertEqual([commit.subject for commit in outgoing.commits], ["feat: dato", "chore: quitar"])
        self.assertEqual(outgoing.files(), [("M", "a.md"), ("A", "b.csv"), ("D", "fuera.py")])
        self.assertEqual(outgoing.data_files(), ["b.csv"])


if __name__ == "__main__":
    unittest.main()
