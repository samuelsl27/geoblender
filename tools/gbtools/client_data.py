# SPDX-License-Identifier: GPL-3.0-or-later
"""El guardián de los datos de clientes en el código (constitución, principio 7: en el
código no entran datos de clientes).

**La lista de lo prohibido no está aquí ni en ningún fichero del código**: vive en la
documentación privada (:data:`LIST_RELPATH`, dentro de la carpeta que encuentra
``gbtools.repo.find_docs``). Es un JSON::

    {"version": 1,
     "patrones": [{"id": "…", "regex": "…", "pistas": ["…"]}, …],
     "excepciones": [{"id": "…", "ruta": "…", "motivo": "…"}, …],
     "revisados": {"ruta/de/un/fichero.blend": "<sha256>" (o una lista de ellos), …}}

- ``regex``: una expresión de Python que se busca en el texto de cada fichero y en su ruta.
- ``pistas`` (opcional): textos en minúsculas; la expresión solo se prueba en los trozos del
  texto a menos de :data:`WINDOW` caracteres de donde aparece alguno (sin distinguir
  mayúsculas). Sin ellas, se prueba en todo el texto. Sirven para que la búsqueda sea
  rápida: **cada coincidencia posible de la expresión ha de contener una y caber en ese
  trozo**. Conviene que sean largas y poco frecuentes.
- ``excepciones``: un patrón que se admite en una ruta, con su motivo.
- ``revisados``: los ficheros que llevan algo comprimido que el guardián no puede leer
  (zstd: la biblioteca de Python 3.13 no lo descomprime), ellos mismos o un miembro de un zip
  a cualquier nivel, y que una persona revisó, con el sha256 del fichero revisado.

**Lo que no se puede revisar como texto no entra sin aprobar** (:func:`review_problem`):
solo son fuente, y se revisan leyéndolos, los ficheros de :data:`SOURCE_SUFFIXES` y los de
nombre :data:`SOURCE_NAMES` (y los ganchos de :data:`HOOKS_RELPATH`) que además son texto
UTF-8 sin nulos ni bytes de control y sin un bloque codificado incrustado. Todo lo demás
—lo binario, los formatos de datos aunque sean texto, las imágenes, los documentos, los
comprimidos y cualquier tipo que no esté en esas listas— tiene que estar, con su ruta y su
sha256, en la lista de aprobados de la documentación (:data:`APPROVED_RELPATH`)::

    {"version": 1, "ficheros": [{"ruta": "…", "sha256": "…", "motivo": "…"}, …]}

La misma ruta puede estar con varias huellas (las de sus versiones). Aprobar un fichero no
calla ningún patrón: su ruta y su contenido se buscan igual. Ninguna excepción sustituye
a la aprobación.

:func:`scan` mira los ficheros que se le dan (:func:`tracked_files`: los versionados y los
nuevos que git no ignora): su ruta y su contenido; de un binario, sus bytes como Latin-1 y,
si tiene ceros, también sin ellos (UTF-16); un gzip, descomprimido; y cada miembro de un
zip. Además, sin depender de la lista, un binario o un fichero de datos que guarde la carpeta
de un usuario de un equipo (:data:`USER_PATH`) es siempre un hallazgo. Un hallazgo dice el fichero, la línea y el identificador del patrón, **nunca el texto
que casó**, y en las rutas lo que casa se escribe tapado (:func:`mask`): la salida puede
quedar en un registro.

La búsqueda en un texto cualquiera con el nombre de su origen es :func:`search_text`;
:func:`scan` la usa para la ruta y el contenido de cada fichero.

Solo biblioteca estándar.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
import zipfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from . import blender

LIST_RELPATH = "docs/bancos/patrones-prohibidos.json"
LIST_VERSION = 1
APPROVED_RELPATH = "docs/bancos/ficheros-aprobados.json"
APPROVED_VERSION = 1
MASK = "***"
GZIP_MAGIC = b"\x1f\x8b"
ZIP_MAGIC = b"PK\x03\x04"
ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
GIT_TIMEOUT_S = 60.0
UNREVIEWED = "COMPRIMIDO-SIN-REVISAR"
"""El identificador de un fichero comprimido que no se puede leer y no está revisado."""
UNAPPROVED = "FICHERO-SIN-APROBAR"
"""El identificador de un fichero que no se puede revisar como texto y no está aprobado."""
USER_PATH = "RUTA-DE-USUARIO"
"""El identificador de un binario o fichero de datos que guarda la carpeta de un usuario de un equipo."""
# La carpeta de un usuario de Windows (con su unidad), de macOS o de Linux; no las comunes
# (Public, Default, All Users, Shared) ni la de una dirección web (precedida de un nombre).
_USER_FOLDER = re.compile(
    r"(?:[a-z]:(?:\\{1,2}|/(?!/))(?:users|documents and settings)[\\/]{1,2}"
    r"(?!(?:public|default|all users)(?![a-z0-9]))[^\\/\x00-\x1f\"<>|*?:]{1,64}"
    r"|(?<![\w.:/\\-])/(?:home|users)/(?!shared/)[a-z_][\w.\-]{0,63}/)",
    re.IGNORECASE,
)
SOURCE_SUFFIXES = frozenset({".py", ".md", ".toml", ".svg", ".cmd", ".ps1", ".bat"})
"""Las extensiones de los ficheros fuente. La lista es de lo que se admite sin aprobación,
no de lo que se prohíbe: un tipo nuevo la pide por defecto."""
SOURCE_NAMES = frozenset({"LICENSE", ".editorconfig", ".gitattributes", ".gitignore"})
HOOKS_RELPATH = "tools/githooks"
HOOK_NAMES: tuple[str, ...] = ("commit-msg", "pre-commit", "pre-push")
_CONTROL = re.compile(rb"[\x00-\x08\x0b\x0e-\x1f]")  # sin \t, \n, \f (las licencias) ni \r
# Un bloque codificado incrustado en un fuente: una tirada larga de base64 (o de
# hexadecimal) o una dirección «data:» en base64. El código no tiene ninguna.
_ENCODED = re.compile(rb"[A-Za-z0-9+/]{300}|data:[\w.+/\-]{0,80};base64[,][A-Za-z0-9+/]{16}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
WINDOW = 200
"""Cuántos caracteres a cada lado de una pista se miran."""
PARALLEL_FILES = 300
"""Con más ficheros que estos, :func:`scan` los reparte entre procesos."""
MAX_PROCESSES = 8


class ListProblem(Exception):
    """La lista de lo prohibido falta o no tiene su forma (el mensaje no repite ningún
    patrón)."""


@dataclass(frozen=True)
class Pattern:
    ident: str
    regex: re.Pattern[str]
    hints: tuple[str, ...] = ()

    def spans(self, lowered: str, found: dict[str, tuple[int, ...]]) -> list[list[int]]:
        """Los trozos ``[desde, hasta]`` de un texto (en minúsculas, ``lowered``) en que
        probar la expresión: los que rodean a cada pista (:data:`WINDOW`), unidos si se
        tocan; todo el texto sin pistas. ``found`` recuerda dónde está cada una."""
        if not self.hints:
            return [[0, len(lowered)]]
        places: list[tuple[int, int]] = []
        for hint in self.hints:
            positions = found.get(hint)
            if positions is None:
                positions = found[hint] = tuple(_positions(lowered, hint))
            places.extend((at - WINDOW, at + len(hint) + WINDOW) for at in positions)
        merged: list[list[int]] = []
        for first, last in sorted(places):
            if merged and first <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], last)
            else:
                merged.append([max(first, 0), last])
        return merged


@dataclass(frozen=True)
class Rules:
    patterns: tuple[Pattern, ...]
    exceptions: frozenset[tuple[str, str]] = frozenset()  # (id, ruta)
    reviewed: frozenset[tuple[str, str]] = frozenset()  # (ruta, sha256)
    approved: frozenset[tuple[str, str]] = frozenset()  # (ruta, sha256)


@dataclass(frozen=True, order=True)
class Hit:
    path: str  # ya tapada
    line: int  # 0: en la ruta
    ident: str

    def __str__(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else f"{self.path} (en la ruta)"
        return f"{where}: [{self.ident}]"


def parse_rules(text: str) -> Rules:
    """La lista del JSON ``text``; :class:`ListProblem` si no tiene su forma. Una lista
    sin patrones es un problema: el guardián nunca queda en verde sin mirar."""
    try:
        data = json.loads(text)
    except ValueError:
        raise ListProblem("la lista no es un JSON") from None
    if not isinstance(data, Mapping) or data.get("version") != LIST_VERSION:
        raise ListProblem(f"la lista no es un objeto con «version»: {LIST_VERSION}")
    rows = data.get("patrones")
    if not isinstance(rows, list) or not rows:
        raise ListProblem("la lista no tiene «patrones»")
    patterns: list[Pattern] = []
    seen: set[str] = set()
    for number, row in enumerate(rows, 1):
        what = f"el patrón número {number} de la lista"
        if not isinstance(row, Mapping):
            raise ListProblem(f"{what} no es un objeto")
        ident, source = row.get("id"), row.get("regex")
        if not isinstance(ident, str) or not ident or ident in seen:
            raise ListProblem(f"{what} no tiene un «id» propio")
        seen.add(ident)
        if not isinstance(source, str) or not source:
            raise ListProblem(f"{what} ({ident}) no tiene «regex»")
        try:
            regex = re.compile(source)
        except re.error:
            raise ListProblem(f"{what} ({ident}): su «regex» no se compila") from None
        if regex.search("") is not None:
            raise ListProblem(f"{what} ({ident}): su «regex» casa con el texto vacío")
        hints = row.get("pistas")
        if hints is not None and (
            not isinstance(hints, list) or not hints
            or not all(isinstance(item, str) and item and item == item.lower() for item in hints)
        ):
            raise ListProblem(f"{what} ({ident}): «pistas» no es una lista de textos en minúsculas")
        patterns.append(Pattern(ident, regex, tuple(hints or ())))
    exceptions: set[tuple[str, str]] = set()
    for row in data.get("excepciones", []):
        if not isinstance(row, Mapping) or not all(
            isinstance(row.get(key), str) and row.get(key) for key in ("id", "ruta", "motivo")
        ):
            raise ListProblem("una excepción de la lista no tiene «id», «ruta» y «motivo»")
        exceptions.add((row["id"], row["ruta"]))
    reviewed: set[tuple[str, str]] = set()
    rows_reviewed = data.get("revisados", {})
    if not isinstance(rows_reviewed, Mapping):
        raise ListProblem("«revisados» no es un objeto de rutas y sha256")
    for key, value in rows_reviewed.items():
        values = value if isinstance(value, list) else [value]
        if not isinstance(key, str) or not values or not all(isinstance(item, str) for item in values):
            raise ListProblem("«revisados» no es un objeto de rutas y sha256")
        reviewed.update((key, item) for item in values)
    return Rules(tuple(patterns), frozenset(exceptions), frozenset(reviewed))


def parse_approved(text: str) -> frozenset[tuple[str, str]]:
    """Los pares (ruta, sha256) de la lista de aprobados (JSON); :class:`ListProblem` si no
    tiene su forma. Cada fila lleva su motivo escrito (no el hueco «<…>» que propone el
    guardián). Una lista sin filas vale: no aprueba nada."""
    try:
        data = json.loads(text)
    except ValueError:
        raise ListProblem("la lista de aprobados no es un JSON") from None
    if not isinstance(data, Mapping) or data.get("version") != APPROVED_VERSION:
        raise ListProblem(f"la lista de aprobados no es un objeto con «version»: {APPROVED_VERSION}")
    rows = data.get("ficheros")
    if not isinstance(rows, list):
        raise ListProblem("la lista de aprobados no tiene «ficheros»")
    found: set[tuple[str, str]] = set()
    for number, row in enumerate(rows, 1):
        values = [row.get(key) for key in ("ruta", "sha256", "motivo")] if isinstance(row, Mapping) else []
        if len(values) != 3 or not all(isinstance(item, str) and item.strip() for item in values):
            raise ListProblem(f"la fila {number} de la lista de aprobados no tiene «ruta», «sha256» y «motivo»")
        path, digest, reason = values
        if not _SHA256.fullmatch(digest):
            raise ListProblem(f"la fila {number} de la lista de aprobados: «sha256» no son 64 cifras hexadecimales")
        if reason.lstrip().startswith("<"):
            raise ListProblem(f"la fila {number} de la lista de aprobados no tiene su motivo escrito")
        found.add((path, digest))
    return frozenset(found)


def _read_list(docs: Path, relpath: str, what: str) -> str:
    try:
        return (Path(docs) / relpath).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise ListProblem(f"la documentación no tiene {what} ({relpath}) en UTF-8") from None


def load(docs: Path) -> Rules:
    """Las dos listas de la documentación ``docs`` (la de lo prohibido y la de ficheros
    aprobados); :class:`ListProblem` si falta alguna o está mal."""
    rules = parse_rules(_read_list(docs, LIST_RELPATH, "la lista de lo prohibido"))
    approved = parse_approved(_read_list(docs, APPROVED_RELPATH, "la lista de ficheros aprobados"))
    return replace(rules, approved=approved)


def tracked_files(
    root: Path,
    environ: Mapping[str, str] | None = None,
    runner: Callable[..., object] = blender.run,
) -> list[str]:
    """Los ficheros de ``root`` que git versiona y los nuevos que no ignora (para verlos
    antes del commit), los que existen, en orden."""
    command = ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others",
               "--exclude-standard"]
    result = runner(command, env=environ, timeout=GIT_TIMEOUT_S)
    if result.returncode != 0:
        raise OSError(f"git ls-files terminó con {result.returncode}: {result.stderr.strip()}")
    names = sorted({name for name in result.stdout.split("\0") if name})
    return [name for name in names if (Path(root) / name).is_file()]


def _positions(text: str, hint: str) -> Iterator[int]:
    at = text.find(hint)
    while at >= 0:
        yield at
        at = text.find(hint, at + 1)


def mask(text: str, rules: Rules) -> str:
    """``text`` con todo lo que casa con algún patrón sustituido por :data:`MASK`."""
    for pattern in rules.patterns:
        text = pattern.regex.sub(MASK, text)
    return text


def _decoded(data: bytes) -> Iterator[str]:
    """Los textos en que se busca dentro de unos bytes sin comprimir."""
    if b"\x00" not in data:
        try:
            yield data.decode("utf-8")
            return
        except UnicodeDecodeError:
            pass
        yield data.decode("latin-1")
        return
    yield data.decode("latin-1")
    yield data.replace(b"\x00", b"").decode("latin-1")


def contents(data: bytes) -> Iterator[str]:
    """Los textos en que se busca dentro de un fichero (descomprimido si es un gzip o un
    zip, con sus miembros)."""
    if data.startswith(GZIP_MAGIC):
        try:
            data = gzip.decompress(data)
        except (OSError, EOFError):
            pass
    elif data.startswith(ZIP_MAGIC):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                for info in archive.infolist():
                    yield info.filename
                    yield from contents(archive.read(info))
        except zipfile.BadZipFile:
            pass
    yield from _decoded(data)


def unreadable(data: bytes) -> bool:
    """Si ``data`` es algo comprimido que no se puede leer, o un gzip o un zip que lo lleva
    dentro (a cualquier nivel)."""
    if data.startswith(ZSTD_MAGIC):
        return True
    if data.startswith(GZIP_MAGIC):
        try:
            return unreadable(gzip.decompress(data))
        except (OSError, EOFError):
            return True
    if data.startswith(ZIP_MAGIC):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                return any(unreadable(archive.read(info)) for info in archive.infolist())
        except zipfile.BadZipFile:
            return True
    return False


def _search(text: str, rules: Rules) -> Iterator[tuple[int, str]]:
    """Los pares (línea, identificador) de los patrones que casan en ``text``."""
    lowered = text.lower()
    aligned = len(lowered) == len(text)  # si no, las posiciones no valen: todo el texto
    found: dict[str, tuple[int, ...]] = {}
    for pattern in rules.patterns:
        spans = pattern.spans(lowered, found)
        if spans and not aligned:
            spans = [[0, len(text)]]
        line, position = 1, 0
        for first, last in spans:
            for match in pattern.regex.finditer(text, first, min(last, len(text))):
                line += text.count("\n", position, match.start())
                position = match.start()
                yield line, pattern.ident


def _excepted(ident: str, source: str, rules: Rules) -> bool:
    return (ident, source) in rules.exceptions


def search_text(text: str, source: str, rules: Rules) -> list[Hit]:
    """Los hallazgos en un texto cualquiera, ``text``, que viene de ``source``: la ruta de un
    fichero o el nombre que diga de dónde es (un diff, el mensaje de un commit, el nombre de
    una rama…). Da la línea de cada uno, desde 1, y su identificador, sin repetir y por
    línea; ``source`` sale tapado. Las excepciones de la lista valen cuando ``source`` es su
    ruta. Es la búsqueda que usa :func:`scan`; sirve también para comprobar lo que se va a
    publicar y no está en un fichero (para el nombre de algo, páselo como texto)."""
    order = {pattern.ident: number for number, pattern in enumerate(rules.patterns)}
    found = {item for item in _search(text, rules) if not _excepted(item[1], source, rules)}
    shown = mask(source, rules) if found else source
    return [
        Hit(shown, line, ident)
        for line, ident in sorted(found, key=lambda item: (item[0], order[item[1]]))
    ]


def fingerprint(data: bytes) -> str:
    """La huella con que se aprueba y se revisa un contenido: su sha256."""
    return hashlib.sha256(data).hexdigest()


def review_problem(relpath: str, data: bytes) -> str | None:
    """Por qué el fichero ``relpath`` con el contenido ``data`` no se puede revisar como
    texto (y pide aprobación), o ``None`` si es un fuente."""
    name = relpath.rsplit("/", 1)[-1]
    hook = relpath in {f"{HOOKS_RELPATH}/{item}" for item in HOOK_NAMES}
    if not (hook or name in SOURCE_NAMES or PurePosixPath(name).suffix.lower() in SOURCE_SUFFIXES):
        return "no es un tipo de fichero fuente"
    if _CONTROL.search(data):
        return "tiene contenido binario"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return "no es texto UTF-8"
    if _ENCODED.search(data):
        return "lleva incrustado un bloque codificado"
    return None


def holds_user_folder(data: bytes) -> bool:
    """Si ``data`` (o lo que lleva comprimido con gzip o en un zip) guarda la carpeta de un
    usuario de un equipo."""
    return any(_USER_FOLDER.search(text) for text in contents(data))


def check_content(relpath: str, data: bytes, rules: Rules) -> list[Hit]:
    """Los hallazgos de un fichero que se llama ``relpath`` y contiene ``data`` (del árbol,
    del índice o de un commit): su ruta, su contenido, lo comprimido sin revisar y lo que
    pide aprobación sin tenerla. Sin repetir, la ruta primero (línea 0) y después por
    línea; la ruta sale tapada."""
    order = {pattern.ident: number for number, pattern in enumerate(rules.patterns)}
    # La ruta, con sus carpetas: un hallazgo en ella es el de la línea 0.
    found = {(0, hit.ident) for hit in search_text(relpath, relpath, rules)}
    for text in contents(data):
        found.update((hit.line, hit.ident) for hit in search_text(text, relpath, rules))
    digest = fingerprint(data)
    reviewable = review_problem(relpath, data) is None
    if not reviewable:  # ni la aprobación ni una excepción la callan
        if holds_user_folder(data):
            found.add((0, USER_PATH))
    if unreadable(data) and (relpath, digest) not in rules.reviewed:
        if not _excepted(UNREVIEWED, relpath, rules):
            found.add((0, UNREVIEWED))
    if (relpath, digest) not in rules.approved and not reviewable:
        found.add((0, UNAPPROVED))  # ninguna excepción la calla
    shown = mask(relpath, rules) if found else relpath
    return [
        Hit(shown, line, ident)
        for line, ident in sorted(found, key=lambda item: (item[0], order.get(item[1], -1), item[1]))
    ]


def _scan_files(root: str, rules: Rules, files: Sequence[str]) -> list[list[Hit]]:
    """Los hallazgos de cada fichero de ``files``, en su orden."""
    return [check_content(relpath, (Path(root) / relpath).read_bytes(), rules) for relpath in files]


def _check_items(rules: Rules, items: Sequence[tuple[str, bytes]]) -> list[list[Hit]]:
    return [check_content(relpath, data, rules) for relpath, data in items]


def process_count(files: int) -> int:
    """Entre cuántos procesos se reparte la búsqueda de ``files`` ficheros."""
    return 1 if files <= PARALLEL_FILES else min(MAX_PROCESSES, os.process_cpu_count() or 1)


def _split(sizes: Sequence[int], processes: int) -> list[list[int]]:
    """Los índices de ``sizes`` en grupos de peso parecido, con los más grandes primero."""
    groups: list[list[int]] = [[] for _ in range(processes * 4)]
    loads = [0] * len(groups)
    for index in sorted(range(len(sizes)), key=lambda item: -sizes[item]):
        lightest = loads.index(min(loads))
        groups[lightest].append(index)
        loads[lightest] += sizes[index] + 2048
    return [group for group in groups if group]


def check_contents(
    items: Sequence[tuple[str, bytes]], rules: Rules, processes: int | None = None
) -> list[list[Hit]]:
    """:func:`check_content` de cada (ruta, contenido) de ``items``, en su orden; con
    muchos, repartidos entre procesos como :func:`scan`."""
    items = list(items)
    processes = process_count(len(items)) if processes is None else processes
    if processes <= 1:
        return _check_items(rules, items)
    results: list[list[Hit]] = [[] for _ in items]
    with ProcessPoolExecutor(processes) as pool:
        groups = _split([len(data) for _path, data in items], processes)
        jobs = [(group, pool.submit(_check_items, rules, [items[i] for i in group])) for group in groups]
        for group, job in jobs:
            for index, found in zip(group, job.result(), strict=True):
                results[index] = found
    return results


def scan(root: Path, rules: Rules, files: Sequence[str], processes: int | None = None) -> list[Hit]:
    """Los hallazgos en las rutas y el contenido de ``files`` (relativas a ``root``), sin
    repetir y en el orden de los ficheros (en cada uno, la ruta y después por línea). Con
    más de :data:`PARALLEL_FILES` ficheros se reparten entre ``processes`` procesos (por
    defecto, los del equipo hasta :data:`MAX_PROCESSES`), con los más grandes primero."""
    files = list(files)
    if processes is None:
        processes = process_count(len(files))
    if processes <= 1:
        return [hit for found in _scan_files(str(root), rules, files) for hit in found]
    sizes = [(Path(root) / name).stat().st_size for name in files]
    by_file: dict[str, list[Hit]] = {}
    with ProcessPoolExecutor(processes) as pool:
        groups = [[files[i] for i in group] for group in _split(sizes, processes)]
        jobs = [(group, pool.submit(_scan_files, str(root), rules, group)) for group in groups]
        for group, job in jobs:
            by_file.update(zip(group, job.result(), strict=True))
    return [hit for name in files for hit in by_file[name]]
