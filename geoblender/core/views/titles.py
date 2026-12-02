# SPDX-License-Identifier: GPL-3.0-or-later
"""Los títulos de los datos en la interfaz (spec 022, T57; H3-1; UI-08): quién da el nombre legible de un dato de un módulo.

El nombre estable de un dato (``res_phs_phs_001``) es del programa; lo que ve la persona es **el nombre que le dio** (la partición «Fases de la ampliación»). Un módulo pone su **lector de títulos**
(:func:`register_title_reader`: dado el proyecto, una conexión de lectura, el uid de la versión del dato y su nombre estable, su título o ``""``) y :func:`lookup` lo consulta. **Este módulo no importa nada
pesado** (lo importa ``bl`` al habilitar el módulo; la ficha y las listas, al usarlo) y no lee el proyecto por su cuenta. Python puro (ADR-0004).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

__all__ = ["TitleReader", "lookup", "register_title_reader", "unregister_title_reader"]

TitleReader = Callable[[Any, sqlite3.Connection, str, str], str]
"""Lo que declara un módulo del **título** de sus datos: dado el proyecto, una conexión de lectura, el uid de la versión del dato (``''``: del proyecto) y su nombre estable, el nombre que le dio la
persona; ``""``: no es suyo o no se sabe. Solo lee."""
_READERS: dict[str, TitleReader] = {}


def register_title_reader(prefix: str, reader: TitleReader) -> None:
    """Pone quien da el título de los datos cuyo nombre empieza por ``prefix`` (``res_``); si ya había uno para ese comienzo, lo sustituye. Lo registra ``bl`` al habilitar el módulo y lo quita al
    deshabilitarlo (:func:`unregister_title_reader`)."""
    if not isinstance(prefix, str) or not prefix:
        raise ValueError(f"un lector de títulos se registra por el comienzo de un nombre, no {prefix!r}")
    _READERS[prefix] = reader


def unregister_title_reader(prefix: str, reader: TitleReader | None = None) -> None:
    """Quita el lector de títulos de ``prefix`` (si se dice ``reader``, solo si sigue siendo ese); sin él, nada."""
    if reader is None or _READERS.get(prefix) is reader:
        _READERS.pop(prefix, None)


def readers() -> dict[str, TitleReader]:
    """Los lectores registrados, por comienzo de nombre (una copia)."""
    return dict(_READERS)


def lookup(project: Any, conn: sqlite3.Connection, version_uid: str, name: str) -> str:
    """El título que dan los lectores registrados al dato ``name`` de la versión ``version_uid``; ``""`` si ninguno lo da. Solo lee; un lector que falla no tumba la ficha."""
    for prefix, reader in tuple(_READERS.items()):
        if name.startswith(prefix):
            try:
                found = reader(project, conn, version_uid, name)
            except (sqlite3.Error, ValueError, KeyError, OSError):
                found = ""
            if found:
                return found
    return ""
