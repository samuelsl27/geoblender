# SPDX-License-Identifier: GPL-3.0-or-later
"""Las cifras esperadas y la forma de un banco privado, leídas de la documentación (spec 031, T55; todos los bancos desde la limpieza del 30/11/2026).

En el repositorio de código no entran datos de clientes. Las cifras esperadas de una comparación con un banco (volúmenes, K, holguras, déficit y objetivos) y lo que describe el contenido de sus ficheros (claves, nombres de
zonas, polígonos o elementos y las expresiones que leen su prosa) **no van en el código**: cada comparación las lee de ``<FOLDER>/<banco>/<criterio>.json`` de la documentación privada, que se localiza con el recurso
``docs`` (:mod:`tests.support.docs`; ninguna ruta se escribe). Sin la documentación, o sin ese fichero, la comparación **se omite con su motivo** y **no cuenta como verde**.

El fichero es un objeto JSON con ``criterio`` (el CE que contrasta), ``origen``, ``esperado`` (las cifras), ``forma`` (cómo se lee el banco) y, si hace falta, ``notas``.
"""

from __future__ import annotations

import json
import math
import re
import unittest
from collections.abc import Mapping
from typing import Any

from tests.support import docs, resources
from tests.support.bank_folder import BankShapeError

FOLDER = "docs/bancos"
"""La carpeta, dentro de la documentación, de los ficheros de las cifras esperadas y la forma de los bancos: ``<FOLDER>/<banco>/<criterio>.json``."""


def relpath(bank_name: str, criterion: str) -> str:
    """El fichero privado del banco ``bank_name`` para el criterio ``criterion``, relativo a la documentación."""
    return f"{FOLDER}/{bank_name}/{criterion}.json"


def figures(bank_name: str, criterion: str) -> Mapping[str, Any]:
    """El fichero privado del banco ``bank_name`` para el criterio ``criterion``. :class:`unittest.SkipTest` sin la documentación o sin el fichero (con el motivo, ``OMITIDO: <banco>: …``) y
    :class:`~tests.support.bank_folder.BankShapeError` si no es un JSON con su forma o es de otro criterio."""
    why = f"OMITIDO: {bank_name}: las cifras esperadas de {criterion} están en la documentación privada y no se han podido leer"
    if not resources.is_available(docs.DOCS):
        raise unittest.SkipTest(f"{why}: sin la documentación ({docs.DOCS_HINT})")
    try:
        text = docs.read(relpath(bank_name, criterion))
    except OSError:
        raise unittest.SkipTest(f"{why}: la documentación no tiene el fichero del banco en {FOLDER}") from None
    try:
        found = json.loads(text)
    except ValueError:
        raise BankShapeError(f"el fichero de las cifras de {criterion} no es un JSON") from None
    if not isinstance(found, Mapping) or found.get("criterio") != criterion:
        raise BankShapeError(f"el fichero de las cifras no es el de {criterion}")
    section(found, "esperado")
    section(found, "forma")
    return found


def section(table: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    """El objeto ``table[key]``; :class:`BankShapeError` si no está o no es un objeto."""
    found = table.get(key)
    if not isinstance(found, Mapping):
        raise BankShapeError(f"el fichero de las cifras no trae «{key}»")
    return found


def number(table: Mapping[str, Any], key: str) -> float:
    """El número positivo y finito ``table[key]``; :class:`BankShapeError` si no lo es."""
    found = table.get(key)
    if isinstance(found, bool) or not isinstance(found, (int, float)) or not math.isfinite(found) or found <= 0:
        raise BankShapeError(f"el fichero de las cifras: «{key}» no es un número positivo")
    return float(found)


def text(table: Mapping[str, Any], key: str) -> str:
    """El texto no vacío ``table[key]``; :class:`BankShapeError` si no lo es."""
    found = table.get(key)
    if not isinstance(found, str) or not found.strip():
        raise BankShapeError(f"el fichero de las cifras: «{key}» no es un texto")
    return found


def texts(table: Mapping[str, Any], key: str) -> tuple[str, ...]:
    """La lista no vacía de textos ``table[key]``; :class:`BankShapeError` si no lo es."""
    found = table.get(key)
    if not isinstance(found, list) or not found or not all(isinstance(item, str) and item.strip() for item in found):
        raise BankShapeError(f"el fichero de las cifras: «{key}» no es una lista de textos")
    return tuple(found)


def pattern(table: Mapping[str, Any], key: str, *groups: str) -> re.Pattern[str]:
    """La expresión regular ``table[key]`` con los grupos con nombre ``groups`` (o, sin nombres pedidos, la que sea); :class:`BankShapeError` si no se compila o le falta un grupo."""
    try:
        found = re.compile(text(table, key))
    except re.error:
        raise BankShapeError(f"el fichero de las cifras: «{key}» no es una expresión regular") from None
    missing = [name for name in groups if name not in found.groupindex]
    if missing:
        raise BankShapeError(f"el fichero de las cifras: a «{key}» le faltan grupos: {', '.join(missing)}")
    return found
