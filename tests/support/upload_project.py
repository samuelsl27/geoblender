# SPDX-License-Identifier: GPL-3.0-or-later
"""Una carpeta del proyecto de prueba para la puerta de las subidas y los ganchos de git:
la documentación, con sus dos listas de patrones **inventados**, y dentro el código con una
copia de los ganchos y de lo que ejecutan, más un remoto desnudo; todo en ``%TEMP%`` y con
la configuración de git aislada. Nunca se toca un remoto de verdad.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import gitrepo
from tests.support.repo import ROOT, tools_on_path

tools_on_path()

from gbtools import blender, client_data, layout, upload_gate  # noqa: E402

WORD = "yacimientoinventado"
PATTERNS = {"version": 1, "patrones": [{"id": "P-NOMBRE", "regex": "(?i)" + WORD, "pistas": [WORD]}]}
MAIN = "refs/heads/main"
# Lo que los ganchos ejecutan, copiado en el código de prueba.
HOOK_FILES: tuple[str, ...] = (
    "tools/githook.py",
    *(f"{client_data.HOOKS_RELPATH}/{name}" for name in client_data.HOOK_NAMES),
    *(f"tools/gbtools/{name}.py" for name in
      ("__init__", "blender", "client_data", "git", "ignore", "layout", "repo", "upload_gate", "upload_scan")),
)


class Project:
    """La carpeta del proyecto de prueba, con sus ganchos instalados."""

    def __init__(self, test: unittest.TestCase) -> None:
        folder = tempfile.TemporaryDirectory(prefix="gb-puerta-", ignore_cleanup_errors=True)
        test.addCleanup(folder.cleanup)
        self.test = test
        self.base = Path(folder.name).resolve()
        self.env = gitrepo.isolated_env(None, self.base)
        (self.base / gitrepo.GLOBAL_CONFIG).write_bytes(b"")
        self.docs = self.base / "proyecto"
        self.code = self.docs / layout.CODE_DIR_IN_DOCS
        self.remote = self.base / "remoto.git"
        self.lists = self.docs / "docs" / "bancos"
        self.lists.mkdir(parents=True)
        (self.docs / layout.DOCS_MARKER).write_text("x\n", encoding="utf-8")
        (self.docs / client_data.LIST_RELPATH).write_text(json.dumps(PATTERNS), encoding="utf-8")
        (self.docs / client_data.APPROVED_RELPATH).write_text('{"version": 1, "ficheros": []}', encoding="utf-8")
        for relpath in HOOK_FILES:
            target = self.code / relpath
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relpath, target)
        (self.code / ".gitignore").write_bytes(b"__pycache__/\n")
        self.git("init", "-q", "--bare", "-b", "main", str(self.remote), cwd=self.base)
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        # El primer commit, sin ganchos todavía: la copia de las herramientas no es lo que se prueba.
        self.git("commit", "-q", "-m", "chore: inicial")
        self.git("remote", "add", "origin", self.remote.as_posix())
        upload_gate.install_hooks(self.code, Path(sys.executable), environ=self.env)

    def run(self, *args: str, cwd: Path | None = None):
        return blender.run([gitrepo.GIT, *args], env=self.env, cwd=cwd or self.code, timeout=gitrepo.GIT_TIMEOUT_S)

    def git(self, *args: str, cwd: Path | None = None) -> str:
        result = self.run(*args, cwd=cwd)
        self.test.assertEqual(result.returncode, 0, f"git {' '.join(args)}:\n{result.stdout}{result.stderr}")
        return result.stdout.strip()

    def write(self, relpath: str, text: str) -> None:
        target = self.code / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))

    def commit(self, relpath: str, text: str, message: str = "chore: cambio"):
        """``git add`` y ``git commit`` con sus ganchos; el resultado del commit."""
        self.write(relpath, text)
        self.git("add", "--", relpath)
        return self.run("commit", "-q", "-m", message)

    def commit_without_hooks(self, message: str, parent: str | None = "HEAD", ref: str = MAIN) -> str:
        """Un commit del índice escrito con órdenes de fontanería, que no pasan ganchos: así
        se prepara una historia sucia."""
        tree = self.git("write-tree")
        parents = [] if parent is None else ["-p", self.git("rev-parse", parent)]
        sha = self.git("commit-tree", tree, *parents, "-m", message)
        self.git("update-ref", ref, sha)
        return sha

    def head(self, ref: str = MAIN) -> str:
        return self.git("rev-parse", ref)

    def remote_refs(self) -> dict[str, str]:
        out = self.run("show-ref", cwd=self.remote).stdout
        return {name: sha for sha, name in (line.split(" ", 1) for line in out.splitlines())}

    def inspect(self) -> upload_gate.Upload:
        return upload_gate.inspect(self.code, self.docs, environ=self.env)

    def authorize(self, confirm: str | None = None, **kwargs: object) -> upload_gate.Upload:
        confirm = self.head()[:12] if confirm is None else confirm
        return upload_gate.authorize(self.code, self.docs, confirm, environ=self.env, **kwargs)

    def push(self, *args: str):
        return self.run("push", "--porcelain", *(args or ("origin", f"{MAIN}:{MAIN}")))

    @property
    def authorization(self) -> Path:
        return self.code / ".git" / upload_gate.AUTH_NAME
