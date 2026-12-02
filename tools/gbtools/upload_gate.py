# SPDX-License-Identifier: GPL-3.0-or-later
"""La puerta de las subidas del código y lo que hacen sus ganchos de git (constitución,
principio 7: en el código no entran datos de clientes).

**Subir** es una acción con un solo camino: :func:`inspect` pregunta al remoto qué tiene y
escanea todo lo que saldría (``gbtools.upload_scan``); :func:`authorize` lo repite y, solo
si no hay ningún hallazgo y la confirmación nombra el commit que se va a subir, escribe en
``.git`` una autorización **de un solo uso**, atada a ese commit, a lo que el remoto tiene y
a su dirección, que caduca. El gancho «pre-push» (:func:`check_push`) la gasta en el primer
intento, rechaza toda referencia que no sea ``refs/heads/main`` y los borrados, y vuelve a
escanear. ``tools/publish.py`` es quien la usa; una subida excepcional (una raíz nueva,
forzada con ``--force-with-lease``) llama a las mismas funciones desde un guion aparte.

Los ganchos «commit-msg» y «pre-commit» miran el mensaje (:func:`check_message`) y lo
preparado (:func:`check_staged`). Todos **fallan cerrados**: sin las listas de la
documentación no pasa nada.

**La instalación** (:func:`install_hooks`, ``tools/install_hooks.py``) escribe en
``.git/geoblender-hooks`` un enlace por gancho, que llama al versionado de
``tools/githooks`` y falla si no está (una rama anterior a los ganchos no los salta), y
apunta ``core.hooksPath`` a esa carpeta y ``geoblender.python`` al Python con que se
instala. :func:`hooks_problem` dice si siguen así.

Los límites: ``git push --no-verify``, otra configuración dada en la orden (``-c``),
``git send-pack``, la web o la API de GitHub, otro clon sin instalarlos o escribir a mano la
autorización saltan los ganchos o parte de ellos; solo los evita no hacerlo.

Solo biblioteca estándar y git.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from . import client_data, git, layout, repo, upload_scan
from .upload_scan import MAIN_REF, RefUpdate

HOOKS_FOLDER = "geoblender-hooks"  # dentro de .git
AUTH_NAME = "geoblender-subida-autorizada.json"  # dentro de .git
AUTH_VERSION = 1
AUTH_MAX_AGE_S = 600.0
AUTH_CLOCK_SLACK_S = 60.0
PYTHON_KEY = "geoblender.python"
HOOK_RUNNER = "tools/githook.py"
INSTALL_HINT = "ejecute tools/install_hooks.py con el Python de Blender"
MIN_CONFIRM = 7
CONFIRM_SHOWN = 12
ZERO = "0" * 40
SUMMARY_LIMIT = 200
ONLY_PUBLISH = (
    "toda subida la hace tools/publish.py, y solo cuando Samuel la pide, después de ver lo "
    "que sale"
)
_CONFIRM = re.compile(r"[0-9a-f]+")

_STUB = """#!/bin/sh
# Lo escribe tools/install_hooks.py de Geoblender. Llama al gancho versionado y falla
# cerrado si no está: una rama anterior a los ganchos no los salta.
top=$(git rev-parse --show-toplevel) || exit 1
hook="$top/{hooks}/{name}"
if [ ! -f "$hook" ]; then
    echo "BLOQUEADO: no está el gancho {hooks}/{name} (¿una rama anterior a los ganchos?)" >&2
    exit 1
fi
exec sh "$hook" "$@"
"""


class GuardProblem(Exception):
    """No se puede subir (o no se puede saber si se puede): el motivo y, si hay, la lista
    de hallazgos."""

    def __init__(self, message: str, lines: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.lines = list(lines)


def now() -> float:
    return time.time()


def _git(
    root: Path, args: Sequence[str], environ: Mapping[str, str] | None = None,
    accept: tuple[int, ...] = (0,),
) -> subprocess.CompletedProcess[str]:
    command = [git.GIT, *args]
    try:
        result = subprocess.run(
            command, cwd=root, env=git.git_env(environ), stdin=subprocess.DEVNULL,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=git.GIT_TIMEOUT_S, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GuardProblem(f"no se pudo ejecutar «git {args[0]}»: {exc}") from exc
    if result.returncode not in accept:
        raise GuardProblem(
            f"«git {args[0]}» terminó con el código {result.returncode}: {result.stderr.strip()}"
        )
    return result


def _config(root: Path, key: str, environ: Mapping[str, str] | None) -> str:
    return _git(root, ["config", "--get", key], environ, accept=(0, 1)).stdout.strip()


def common_dir(root: Path, environ: Mapping[str, str] | None = None) -> Path:
    """La carpeta ``.git`` del repositorio (la común, en un *worktree*)."""
    out = _git(root, ["rev-parse", "--git-common-dir"], environ).stdout.strip()
    folder = Path(out)
    return (folder if folder.is_absolute() else Path(root) / folder).resolve()


# La instalación.
def stub_text(name: str) -> str:
    return _STUB.format(hooks=client_data.HOOKS_RELPATH, name=name)


def install_hooks(root: Path, python: Path, environ: Mapping[str, str] | None = None) -> Path:
    """Instala los ganchos en el repositorio ``root`` y devuelve la carpeta de los
    enlaces. ``python``: el que los ejecutará (el de Blender)."""
    folder = common_dir(root, environ) / HOOKS_FOLDER
    folder.mkdir(exist_ok=True)
    for name in client_data.HOOK_NAMES:
        target = folder / name
        target.write_bytes(stub_text(name).encode("utf-8"))
        target.chmod(0o755)
    _git(root, ["config", "core.hooksPath", folder.as_posix()], environ)
    _git(root, ["config", PYTHON_KEY, Path(python).as_posix()], environ)
    return folder


def hooks_problem(root: Path, environ: Mapping[str, str] | None = None) -> str | None:
    """Por qué los ganchos no están activos en ``root``, o ``None`` si lo están."""
    folder = common_dir(root, environ) / HOOKS_FOLDER
    configured = _config(root, "core.hooksPath", environ)
    if not configured:
        return f"core.hooksPath no está definido: {INSTALL_HINT}"
    path = Path(configured)
    if not path.is_absolute():
        path = Path(root) / path
    if os.path.normcase(os.path.realpath(path)) != os.path.normcase(os.path.realpath(folder)):
        return f"core.hooksPath apunta a «{configured}» y no a los ganchos instalados: {INSTALL_HINT}"
    for name in client_data.HOOK_NAMES:
        try:
            stub = (folder / name).read_bytes()
        except OSError:
            stub = b""
        if stub != stub_text(name).encode("utf-8"):
            return f"el enlace instalado del gancho {name} falta o está cambiado: {INSTALL_HINT}"
        versioned = Path(root) / client_data.HOOKS_RELPATH / name
        try:
            text = versioned.read_bytes()
        except OSError:
            return f"falta el gancho {client_data.HOOKS_RELPATH}/{name} (¿una rama anterior a los ganchos?)"
        if not text.startswith(b"#!/bin/sh\n") or b"\r" in text:
            return f"el gancho {client_data.HOOKS_RELPATH}/{name} no es un guion de sh con finales LF"
    if not (Path(root) / HOOK_RUNNER).is_file():
        return f"falta {HOOK_RUNNER}, que ejecuta los ganchos"
    python = _config(root, PYTHON_KEY, environ)
    if not python or not Path(python).is_file():
        return f"el Python de los ganchos ({PYTHON_KEY}) no está: {INSTALL_HINT}"
    return None


# Las listas.
def load_rules(docs: Path) -> client_data.Rules:
    """Las dos listas de la documentación ``docs``; :class:`GuardProblem` si no es la
    documentación o no se pueden leer: sin ellas no se comprueba, y no pasa nada."""
    try:
        return client_data.load(repo.docs_root(Path(docs)))
    except (client_data.ListProblem, repo.DocsProblem) as exc:
        raise GuardProblem(f"no se puede comprobar, y sin comprobar no pasa nada: {exc}") from exc


# La subida.
@dataclass(frozen=True)
class Upload:
    """Lo que saldría al subir ``ref``: a dónde, de qué commit a cuál y con qué."""

    remote: str
    url: str
    ref: str
    sha: str
    remote_sha: str  # ZERO: el remoto no tiene la referencia
    fast_forward: bool
    outgoing: upload_scan.Outgoing
    hits: tuple[client_data.Hit, ...]

    @property
    def nothing(self) -> bool:
        return self.sha == self.remote_sha

    @property
    def confirm_hint(self) -> str:
        return self.sha[:CONFIRM_SHOWN]

    def summary(self, limit: int = SUMMARY_LIMIT) -> list[str]:
        """Las líneas que se enseñan antes de subir."""
        before = "(no existe)" if upload_scan.is_zero(self.remote_sha) else self.remote_sha[:12]
        files = self.outgoing.files()
        added = sum(1 for status, _path in files if status.startswith("A"))
        deleted = sum(1 for status, _path in files if status.endswith("D"))
        count = len(self.outgoing.commits)
        lines = [
            "Lo que saldría de este PC:",
            f"  remoto      {self.remote} = {self.url}",
            f"  referencia  {self.ref}: {before} -> {self.sha[:12]}",
        ]
        if not self.fast_forward:
            lines.append(
                "  ATENCIÓN: no es un avance normal: haría falta una subida forzada y el "
                "remoto dejaría de tener su historia actual"
            )
        lines.append(f"  commits     {count} commit{'' if count == 1 else 's'}")
        lines += _limited(
            [f"    {commit.sha[:7]}  {commit.subject}" for commit in self.outgoing.commits], limit
        )
        lines.append(
            f"  ficheros    {len(files)} ({added} nuevos, {len(files) - added - deleted} "
            f"cambiados, {deleted} borrados)"
        )
        lines += _limited([f"    {status:<3}  {path}"[:240] for status, path in files], limit)
        data = self.outgoing.data_files()
        lines.append(f"  binarios y datos que salen (aprobados): {len(data)}")
        lines += _limited([f"    {path}" for path in data], limit)
        if len(files) > limit or count > limit:
            span = self.sha if upload_scan.is_zero(self.remote_sha) else f"{self.remote_sha}..{self.sha}"
            lines.append(f"  la lista entera: git log --stat {span}")
        return lines


def _limited(lines: list[str], limit: int) -> list[str]:
    if len(lines) <= limit:
        return lines
    return [*lines[:limit], f"    … y {len(lines) - limit} más"]


def push_url(root: Path, remote: str, environ: Mapping[str, str] | None = None) -> str:
    """La dirección a la que ``git push`` mandaría (una sola)."""
    out = _git(root, ["remote", "get-url", "--push", "--all", remote], environ).stdout.split("\n")
    urls = [line.strip() for line in out if line.strip()]
    if len(urls) != 1:
        raise GuardProblem(f"«{remote}» tiene {len(urls)} direcciones de subida: tiene que tener una")
    return urls[0]


def remote_ref_sha(root: Path, url: str, ref: str, environ: Mapping[str, str] | None = None) -> str:
    """El commit que el remoto tiene ahora en ``ref`` (``ZERO`` si no la tiene),
    preguntándoselo (``git ls-remote``)."""
    try:
        out = _git(root, ["ls-remote", "--", url, ref], environ).stdout
    except GuardProblem as exc:
        raise GuardProblem(f"no se pudo preguntar al remoto qué tiene: {exc}") from exc
    for line in out.splitlines():
        sha, _tab, name = line.partition("\t")
        if name.strip() == ref:
            return sha.strip()
    return ZERO


def inspect(
    root: Path,
    docs: Path,
    remote: str = git.REMOTE,
    ref: str = MAIN_REF,
    environ: Mapping[str, str] | None = None,
    processes: int | None = None,
) -> Upload:
    """Lo que saldría al subir ``ref`` de ``root`` a ``remote``, escaneado con las listas
    de ``docs``. No sube ni escribe nada."""
    rules = load_rules(docs)
    url = push_url(root, remote, environ)
    sha = _git(root, ["rev-parse", "--verify", f"{ref}^{{commit}}"], environ).stdout.strip()
    there = remote_ref_sha(root, url, ref, environ)
    try:
        outgoing, hits = upload_scan.scan(
            root, [RefUpdate(ref, sha, ref, there)], rules, environ=environ, processes=processes
        )
    except upload_scan.ScanProblem as exc:
        raise GuardProblem(f"no se pudo escanear lo que saldría: {exc}") from exc
    forward = upload_scan.is_zero(there)
    if not forward:
        result = _git(root, ["merge-base", "--is-ancestor", there, sha], environ, accept=(0, 1, 128))
        forward = result.returncode == 0
    return Upload(remote, url, ref, sha, there, forward, outgoing, tuple(hits))


def confirms(confirm: str | None, sha: str) -> bool:
    """Si ``confirm`` nombra ``sha``: al menos ``MIN_CONFIRM`` cifras de su principio."""
    value = (confirm or "").strip().lower()
    return len(value) >= MIN_CONFIRM and _CONFIRM.fullmatch(value) is not None and sha.startswith(value)


def authorize(
    root: Path,
    docs: Path,
    confirm: str,
    *,
    remote: str = git.REMOTE,
    expected: Upload | None = None,
    environ: Mapping[str, str] | None = None,
    clock: Callable[[], float] = now,
) -> Upload:
    """Vuelve a preguntar y a escanear y, solo si todo está bien, escribe la autorización
    de un solo uso para **la siguiente** subida de ``main``. Exige: los ganchos activos,
    algo que subir, ningún hallazgo, que ``confirm`` nombre el commit y, con
    ``expected`` (lo que se enseñó), que sea eso mismo. No sube nada."""
    problem = hooks_problem(root, environ)
    if problem is not None:
        raise GuardProblem(f"los ganchos no están activos: {problem}")
    revoke(root, environ)
    upload = inspect(root, docs, remote, environ=environ)
    if upload.hits:
        raise GuardProblem(
            f"{len(upload.hits)} hallazgos en lo que saldría", [str(hit) for hit in upload.hits]
        )
    if upload.nothing:
        raise GuardProblem("no hay nada que subir")
    if not confirms(confirm, upload.sha):
        raise GuardProblem(f"la confirmación no nombra el commit que se subiría ({upload.confirm_hint})")
    if expected is not None and (expected.sha, expected.remote_sha, expected.url) != (
        upload.sha, upload.remote_sha, upload.url
    ):
        raise GuardProblem("lo que saldría ya no es lo que se enseñó: revíselo y confírmelo otra vez")
    data = {
        "version": AUTH_VERSION, "ref": upload.ref, "sha": upload.sha,
        "remote_sha": upload.remote_sha, "url": upload.url, "created": clock(),
    }
    target = common_dir(root, environ) / AUTH_NAME
    temporary = target.with_name(f"{target.name}.tmp")
    temporary.write_bytes(json.dumps(data, indent=1).encode("utf-8"))
    os.replace(temporary, target)
    return upload


def revoke(root: Path, environ: Mapping[str, str] | None = None) -> None:
    """Borra la autorización que quede."""
    (common_dir(root, environ) / AUTH_NAME).unlink(missing_ok=True)


def consume(root: Path, environ: Mapping[str, str] | None = None) -> Mapping[str, object] | None:
    """La autorización que haya, borrándola: se gasta se use o no."""
    path = common_dir(root, environ) / AUTH_NAME
    try:
        text = path.read_bytes()
    except OSError:
        return None
    path.unlink()  # si no se puede borrar, el error bloquea la subida
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, Mapping) else None


# Los ganchos.
def parse_push_lines(text: str) -> list[RefUpdate]:
    """Las líneas que git da a «pre-push»: ``<ref local> <sha> <ref remota> <sha>``."""
    updates = []
    for line in text.splitlines():
        if not line.strip():
            continue
        fields = line.rsplit(" ", 3)
        if len(fields) != 4:
            raise GuardProblem("git dio a «pre-push» una línea que no se entiende")
        updates.append(RefUpdate(*fields))
    return updates


def _authorization_problem(
    data: Mapping[str, object] | None, update: RefUpdate, url: str, moment: float
) -> str | None:
    if data is None or data.get("version") != AUTH_VERSION:
        return f"no hay autorización para esta subida: {ONLY_PUBLISH}"
    wanted = (update.remote_ref, update.local_sha, update.remote_sha, url)
    if (data.get("ref"), data.get("sha"), data.get("remote_sha"), data.get("url")) != wanted:
        return (
            "la autorización es de otra subida (otro commit, otro remoto o el remoto ha "
            f"cambiado): {ONLY_PUBLISH}"
        )
    created = data.get("created")
    if not isinstance(created, int | float) or not -AUTH_CLOCK_SLACK_S <= moment - created <= AUTH_MAX_AGE_S:
        return f"la autorización está caducada: {ONLY_PUBLISH}"
    return None


def check_push(
    root: Path,
    url: str,
    text: str,
    *,
    environ: Mapping[str, str] | None = None,
    clock: Callable[[], float] = now,
) -> list[str]:
    """Lo que hace «pre-push»: ``url`` es la dirección que da git y ``text`` su entrada.
    Devuelve los motivos para bloquear (ninguno: se deja pasar). La documentación es la
    carpeta que contiene al código, sin variables que la cambien."""
    data = consume(root, environ)
    updates = parse_push_lines(text)
    if not updates:
        return []
    for update in updates:
        if upload_scan.is_zero(update.local_sha):
            return ["no se borra nada en el remoto"]
        if update.local_ref != MAIN_REF or update.remote_ref != MAIN_REF:
            return [
                f"solo se sube {MAIN_REF} a {MAIN_REF}: ni otras ramas (las archivo/* y feat/* "
                "no salen nunca de este PC), ni etiquetas, ni otro nombre"
            ]
    if len(updates) != 1:
        return ["se sube una sola referencia"]
    problem = _authorization_problem(data, updates[0], url, clock())
    if problem is not None:
        return [problem]
    rules = load_rules(Path(root).resolve().parent)
    _outgoing, hits = upload_scan.scan(root, updates, rules, environ=environ)
    if hits:
        return [f"{len(hits)} hallazgos en lo que saldría:", *(f"  {hit}" for hit in hits)]
    return []


def _hook_rules(root: Path, environ: Mapping[str, str]) -> client_data.Rules:
    """Las listas de los ganchos de commit: las de la carpeta que contiene al código, y
    solo si no es la documentación (un *worktree*, otra disposición), las de
    ``GEOBLENDER_DOCS_DIR``: una variable no cambia las listas de la carpeta del proyecto."""
    parent = Path(root).resolve().parent
    found = parent if (parent / layout.DOCS_MARKER).is_file() else repo.find_docs(root, environ)
    if found is None:
        raise GuardProblem(
            "no se encuentra la documentación (la carpeta madre o GEOBLENDER_DOCS_DIR), "
            "donde está la lista de lo prohibido: sin comprobar no pasa nada"
        )
    return load_rules(found)


def check_message(root: Path, message: Path, environ: Mapping[str, str]) -> list[str]:
    """Lo que hace «commit-msg»: busca en el fichero del mensaje, entero (también en las
    líneas que git comenta: con ``-m`` se quedan en el mensaje)."""
    rules = _hook_rules(root, environ)
    data = Path(message).read_bytes()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return [str(hit) for hit in client_data.search_text(text, "mensaje del commit", rules)]


def check_staged(root: Path, environ: Mapping[str, str]) -> list[str]:
    """Lo que hace «pre-commit»: las rutas y el contenido de lo preparado en el índice con
    que git va a confirmar (``GIT_INDEX_FILE``)."""
    rules = _hook_rules(root, environ)
    try:
        staged = upload_scan.collect_staged(root, environ)
        return [str(hit) for hit in upload_scan.search(staged, rules)]
    except upload_scan.ScanProblem as exc:
        raise GuardProblem(f"no se pudo leer lo preparado: {exc}") from exc


class Gate:
    """La puerta, para ``tools/publish.py`` (sus pruebas la sustituyen). ``environ`` (el
    de git; por defecto, el del proceso) solo lo cambian las pruebas."""

    def __init__(self, code_root: Path, docs: Path, environ: Mapping[str, str] | None = None) -> None:
        self.code = Path(code_root)
        self.docs = Path(docs)
        self.environ = environ

    def hooks_problem(self) -> str | None:
        return hooks_problem(self.code, self.environ)

    def inspect(self) -> Upload:
        return inspect(self.code, self.docs, environ=self.environ)

    def authorize(self, confirm: str, expected: Upload) -> Upload:
        return authorize(self.code, self.docs, confirm, expected=expected, environ=self.environ)

    def revoke(self) -> None:
        revoke(self.code, self.environ)
