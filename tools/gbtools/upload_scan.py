# SPDX-License-Identifier: GPL-3.0-or-later
"""El escaneo de **todo lo que una subida llevaría** (constitución, principio 7: en el
código no entran datos de clientes).

El guardián (``gbtools.client_data``) mira el árbol de ahora; una subida lleva además la
historia. :func:`scan` recibe las referencias que se actualizarían (:class:`RefUpdate`, las
cuatro que git da a un gancho «pre-push») y mira:

- cada commit que el remoto no tiene (los alcanzables desde lo que se sube y no desde lo
  que el remoto dice tener; si ese commit no está aquí, o el remoto no tiene la
  referencia, no se descuenta nada: un commit raíz nuevo se mira entero);
- el contenido entero de cada fichero que alguno de ellos añade o cambia, frente a cada
  uno de sus padres, y su ruta, con la misma comprobación que el árbol
  (``client_data.check_content``): también la aprobación de lo binario y de los datos, en
  los commits intermedios;
- los mensajes, los autores, quienes confirman y las demás cabeceras de texto de esos
  commits (no sus identificadores ni sus fechas);
- el nombre de cada referencia y, de una etiqueta anotada, su nombre, quién la pone y su
  mensaje;
- los enlaces simbólicos y los submódulos son un hallazgo: no se pueden revisar.

Lee los objetos de verdad (``GIT_NO_REPLACE_OBJECTS``). Si algo no se puede recorrer (un
objeto que falta, una referencia a algo que no es un commit, un historial recortado o con
injertos, git que falla), lanza :class:`ScanProblem`: sin haber mirado, no hay verde.

Solo biblioteca estándar y git.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from . import client_data, git

MAIN_REF = "refs/heads/main"
UNREVIEWABLE = "ENLACE-O-SUBMODULO"
"""El identificador de un enlace simbólico o un submódulo en lo que se sube."""
LINK_MODES = ("120000", "160000")
SUBMODULE_MODE = "160000"
_HASH_HEADERS = ("tree", "parent", "object", "type")  # identificadores, no texto de nadie
_PEOPLE_HEADERS = ("author", "committer", "tagger")


class ScanProblem(Exception):
    """Lo que se sube no se puede recorrer entero: el mensaje dice por qué."""


def is_zero(sha: str) -> bool:
    """Si ``sha`` es el identificador vacío de git (una referencia que no existe)."""
    return bool(sha) and set(sha) == {"0"}


@dataclass(frozen=True)
class RefUpdate:
    """Una referencia que se actualizaría: la de aquí y su commit (ceros: se borra la del
    remoto), la del remoto y lo que el remoto tiene ahora en ella (ceros: no existe)."""

    local_ref: str
    local_sha: str
    remote_ref: str
    remote_sha: str


@dataclass(frozen=True)
class Commit:
    sha: str
    subject: str
    raw: bytes


@dataclass(frozen=True)
class Change:
    commit: str
    status: str  # A, M, D o T
    mode: str  # el nuevo (el viejo, si se borra)
    blob: str  # el nuevo
    path: str


@dataclass(frozen=True)
class Outgoing:
    """Lo que una subida llevaría."""

    updates: tuple[RefUpdate, ...]
    commits: tuple[Commit, ...]  # de más antiguo a más nuevo
    changes: tuple[Change, ...]
    tags: tuple[tuple[str, bytes], ...] = ()  # (sha, objeto) de las etiquetas anotadas
    blobs: Mapping[str, bytes] = field(default_factory=dict)  # de lo añadido o cambiado

    def files(self) -> list[tuple[str, str]]:
        """Cada fichero que cambia, una vez, con lo que le pasa (A nuevo, M cambiado, D
        borrado; un fichero nuevo que luego cambia sigue siendo nuevo, y uno que se añade y
        se borra, «A+D»), en orden de ruta."""
        found: dict[str, str] = {}
        for change in self.changes:
            before = found.get(change.path)
            if before is None:
                found[change.path] = change.status
            elif change.status == "D":
                found[change.path] = "A+D" if before.startswith("A") else "D"
            elif not before.startswith("A"):
                found[change.path] = "M"
            else:
                found[change.path] = "A"
        return [(found[path], path) for path in sorted(found)]

    def data_files(self) -> list[str]:
        """Las rutas añadidas o cambiadas que no se pueden revisar como texto (binarios y
        datos, aprobados o no)."""
        found = {
            change.path
            for change in self.changes
            if change.status != "D" and change.blob in self.blobs
            and client_data.review_problem(change.path, self.blobs[change.blob]) is not None
        }
        return sorted(found)


class _Repo:
    """Las órdenes de git, en bytes, sobre un repositorio."""

    def __init__(self, root: Path, environ: Mapping[str, str] | None, index: str | None = None) -> None:
        self.root = Path(root)
        self.env = git.git_env(environ)
        self.env["GIT_NO_REPLACE_OBJECTS"] = "1"
        if index:
            self.env["GIT_INDEX_FILE"] = index

    def run(self, args: Sequence[str], data: bytes | None = None, accept: tuple[int, ...] = (0,)) -> bytes:
        command = [git.GIT, *args]
        try:
            result = subprocess.run(
                command, cwd=self.root, env=self.env, input=data if data is not None else b"",
                capture_output=True, timeout=git.GIT_TIMEOUT_S, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ScanProblem(f"no se pudo ejecutar «{' '.join(command[:3])}…»: {exc}") from exc
        if result.returncode not in accept:
            raise ScanProblem(
                f"«{' '.join(command[:3])}…» terminó con el código {result.returncode}: "
                f"{result.stderr.decode('utf-8', 'replace').strip()}"
            )
        return result.stdout

    def objects(self, names: Sequence[str]) -> dict[str, tuple[str, bytes]]:
        """``{nombre: (tipo, contenido)}`` con ``git cat-file --batch``; un objeto que
        falta es un :class:`ScanProblem`."""
        if not names:
            return {}
        out = self.run(["cat-file", "--batch"], "".join(f"{name}\n" for name in names).encode("ascii"))
        found: dict[str, tuple[str, bytes]] = {}
        position = 0
        for name in names:
            end = out.index(b"\n", position)
            header = out[position:end].split()
            if len(header) != 3:
                raise ScanProblem(f"el objeto {name[:12]} no está en el repositorio")
            size = int(header[2])
            found[name] = (header[1].decode("ascii"), out[end + 1 : end + 1 + size])
            position = end + 1 + size + 1
        return found

    def changes(self, args: Sequence[str], data: bytes | None = None, commit: str = "") -> list[Change]:
        """Los cambios de un listado «raw» con ``-z`` (``diff-tree``, ``diff-index``); en
        el de ``diff-tree --stdin``, cada grupo va tras el identificador de su commit."""
        tokens = iter(self.run(args, data).split(b"\0"))
        found: list[Change] = []
        for token in tokens:
            if token.startswith(b":"):
                old_mode, new_mode, _old, new, status = token[1:].decode("ascii").split()
                path = next(tokens).decode("utf-8", "replace")
                letter = status[0]
                mode = old_mode if letter == "D" else new_mode
                found.append(Change(commit, letter, mode, new, path))
            elif token.strip():
                commit = token.split()[0].decode("ascii")
        return found

    def blobs(self, changes: Sequence[Change]) -> dict[str, bytes]:
        """El contenido de lo que ``changes`` añade o cambia."""
        wanted = sorted({c.blob for c in changes if c.status != "D" and c.mode != SUBMODULE_MODE})
        return {sha: data for sha, (_kind, data) in self.objects(wanted).items()}

    def has_commit(self, sha: str) -> bool:
        out = self.run(["cat-file", "--batch-check"], f"{sha}^{{commit}}\n".encode("ascii"))
        return out.split()[1:2] == [b"commit"]


def _text(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _split_object(raw: bytes) -> tuple[list[tuple[str, str]], str]:
    """Las cabeceras (con sus líneas de continuación) y el mensaje de un commit o una
    etiqueta."""
    head, _separator, message = _text(raw).partition("\n\n")
    headers: list[tuple[str, str]] = []
    for line in head.split("\n"):
        if line.startswith(" ") and headers:
            key, value = headers[-1]
            headers[-1] = (key, f"{value}\n{line[1:]}")
        else:
            key, _space, value = line.partition(" ")
            headers.append((key, value))
    return headers, message


def _person(value: str) -> str:
    """«Nombre <correo>», sin la fecha."""
    end = value.rfind(">")
    return value[: end + 1] if end >= 0 else value


def _object_texts(sha: str, raw: bytes, tag: bool) -> list[tuple[str, str]]:
    """Los textos de un commit o de una etiqueta, cada uno con el nombre de su origen."""
    headers, message = _split_object(raw)
    short = sha[:7]
    people, others = [], []
    for key, value in headers:
        if key in _PEOPLE_HEADERS:
            people.append(_person(value))
        elif key not in _HASH_HEADERS:
            # «mergetag» lleva una etiqueta entera: fuera su identificador y las fechas.
            kept = [_person(line) if line.startswith("tagger ") else line
                    for line in value.split("\n") if not line.startswith("object ")]
            others.append(f"{key} " + "\n".join(kept))
    if tag:
        return [(f"etiqueta {short}", "\n".join([*others, *people, message]))]
    return [
        (f"autor del commit {short}", "\n".join(people)),
        (f"otras cabeceras del commit {short}", "\n".join(others)),
        (f"mensaje del commit {short}", message),
    ]


def _check_layout(repo: _Repo) -> None:
    """Un historial recortado (shallow) o con injertos enseña menos de lo que hay."""
    out = repo.run(["rev-parse", "--git-common-dir"]).decode("utf-8", "replace").strip()
    folder = Path(out) if os.path.isabs(out) else repo.root / out
    for relpath, what in (("shallow", "está recortado (shallow)"), ("info/grafts", "tiene injertos (info/grafts)")):
        if (folder / relpath).exists():
            raise ScanProblem(f"el historial {what}: no se puede saber todo lo que se subiría")


def _tips(repo: _Repo, updates: Sequence[RefUpdate]) -> tuple[list[str], list[tuple[str, bytes]]]:
    """Los commits de lo que se sube y las etiquetas anotadas por las que se llega."""
    tips: list[str] = []
    tags: list[tuple[str, bytes]] = []
    for item in updates:
        if is_zero(item.local_sha):
            continue
        sha = item.local_sha
        for _depth in range(10):
            kind, raw = repo.objects([sha])[sha]
            if kind != "tag":
                break
            tags.append((sha, raw))
            sha = next((value for key, value in _split_object(raw)[0] if key == "object"), "")
        if kind != "commit":
            raise ScanProblem(f"«{item.remote_ref[:12]}…» no lleva a un commit: no se puede revisar")
        tips.append(sha)
    return tips, tags


def collect(
    root: Path, updates: Sequence[RefUpdate], environ: Mapping[str, str] | None = None
) -> Outgoing:
    """Lo que llevaría la subida de ``updates`` desde el repositorio ``root``."""
    repo = _Repo(root, environ)
    _check_layout(repo)
    tips, tags = _tips(repo, updates)
    if not tips:
        return Outgoing(tuple(updates), (), (), tuple(tags))
    known = sorted({
        item.remote_sha for item in updates
        if not is_zero(item.remote_sha) and repo.has_commit(item.remote_sha)
    })
    revisions = repo.run(["rev-list", "--reverse", "--topo-order", *tips, "--not", *known, "--"])
    shas = revisions.decode("ascii").split()
    raws = repo.objects(shas)
    commits = tuple(
        Commit(sha, _split_object(raws[sha][1])[1].strip().split("\n")[0], raws[sha][1]) for sha in shas
    )
    changes = repo.changes(
        ["diff-tree", "--stdin", "--root", "-r", "-m", "-z", "--no-renames", "--full-index"],
        "".join(f"{sha}\n" for sha in shas).encode("ascii"),
    ) if shas else []
    return Outgoing(tuple(updates), commits, tuple(changes), tuple(tags), repo.blobs(changes))


def collect_staged(root: Path, environ: Mapping[str, str]) -> Outgoing:
    """Lo preparado frente al último commit (o a nada, sin commits), en el índice de
    ``GIT_INDEX_FILE`` de ``environ`` si lo trae (el que git da a «pre-commit»)."""
    repo = _Repo(root, environ, index=environ.get("GIT_INDEX_FILE"))
    head = repo.run(["rev-parse", "--verify", "--quiet", "HEAD^{commit}"], accept=(0, 1)).strip()
    base = head.decode("ascii") or repo.run(["hash-object", "-t", "tree", "--stdin"]).decode("ascii").strip()
    changes = repo.changes(["diff-index", "--cached", "-r", "-z", "--no-renames", "--full-index", base])
    return Outgoing((), (), tuple(changes), (), repo.blobs(changes))


def _where(commit: str, path: str) -> str:
    return f"commit {commit[:7]}: {path}" if commit else path


def search(outgoing: Outgoing, rules: client_data.Rules, processes: int | None = None) -> list[client_data.Hit]:
    """Los hallazgos en ``outgoing``, sin el texto que casó y con las rutas y los nombres
    tapados: referencias, etiquetas, commits y, después, ficheros (cada pareja de ruta y
    contenido, una vez, con el primer commit que la lleva)."""
    hits: list[client_data.Hit] = []
    names = [name for item in outgoing.updates for name in (item.local_ref, item.remote_ref)]
    for name in dict.fromkeys(names):
        hits.extend(client_data.search_text(name, "nombre de referencia", rules))
    for sha, raw in outgoing.tags:
        for source, text in _object_texts(sha, raw, tag=True):
            hits.extend(client_data.search_text(text, source, rules))
    for commit in outgoing.commits:
        for source, text in _object_texts(commit.sha, commit.raw, tag=False):
            hits.extend(client_data.search_text(text, source, rules))
    seen: set[tuple[str, str]] = set()
    items: list[tuple[str, bytes]] = []
    owners: list[str] = []
    for change in outgoing.changes:
        if change.status == "D" or (change.path, change.blob) in seen:
            continue
        seen.add((change.path, change.blob))
        if change.mode in LINK_MODES:
            shown = client_data.mask(change.path, rules)
            hits.append(client_data.Hit(_where(change.commit, shown), 0, UNREVIEWABLE))
            if change.mode == SUBMODULE_MODE:
                continue
            found = client_data.search_text(_text(outgoing.blobs[change.blob]), change.path, rules)
            hits.extend(client_data.Hit(_where(change.commit, h.path), h.line, h.ident) for h in found)
            continue
        items.append((change.path, outgoing.blobs[change.blob]))
        owners.append(change.commit)
    for owner, found in zip(owners, client_data.check_contents(items, rules, processes), strict=True):
        hits.extend(client_data.Hit(_where(owner, hit.path), hit.line, hit.ident) for hit in found)
    return list(dict.fromkeys(hits))


def scan(
    root: Path,
    updates: Sequence[RefUpdate],
    rules: client_data.Rules,
    *,
    environ: Mapping[str, str] | None = None,
    processes: int | None = None,
) -> tuple[Outgoing, list[client_data.Hit]]:
    """:func:`collect` y :func:`search`."""
    outgoing = collect(root, updates, environ)
    return outgoing, search(outgoing, rules, processes)
