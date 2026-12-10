# SPDX-License-Identifier: GPL-3.0-or-later
"""Releer el CSV de perfiles (spec 028, T07; RF-028-12; CE-028-03), **independiente del producto** (no importa nada de ``geoblender``).

Lo que exige al fichero, y que comprueba al leerlo: UTF-8 con su BOM, «;» de separador y filas acabadas en CRLF (el convenio del CSV
de la cubicación de la 011); la cabecera (una fila por dato, la primera celda dice cuál) hasta una fila vacía; después, los títulos
(«Perfil», «Abscisa (m)», «X (m)», «Y (m)» y una «Cota de «<superficie>» (m)» por superficie) y una fila por estación. Cada número, con
**coma decimal**, sin punto, sin separador de miles ni exponente; una celda vacía en una cota es un hueco (NaN).

:func:`parse` devuelve la cabecera, los títulos y, por perfil en su orden, la abscisa, X, Y y las cotas ``(superficies, estaciones)``
como float64, para compararlos bit a bit con lo guardado.
"""

from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass, field

import numpy as np

BOM = b"\xef\xbb\xbf"
FIXED_TITLES = ("Perfil", "Abscisa (m)", "X (m)", "Y (m)")
SURFACE_TITLE = re.compile(r"Cota de «(.+)» \(m\)")
NUMBER = re.compile(r"-?\d+(,\d+)?")
"""Un número tal como lo escribe el CSV: dígitos, una coma decimal opcional, sin exponente ni separador de miles."""


@dataclass
class ParsedSection:
    """Un perfil del CSV: su nombre y, por estación, la abscisa, X, Y y la cota de cada superficie (NaN en un hueco)."""

    name: str
    s: list[float] = field(default_factory=list)
    x: list[float] = field(default_factory=list)
    y: list[float] = field(default_factory=list)
    z: list[list[float]] = field(default_factory=list)

    def arrays(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        z = np.asarray(self.z, dtype=np.float64).reshape(len(self.s), -1).T.copy()
        return (np.asarray(self.s, dtype=np.float64), np.asarray(self.x, dtype=np.float64),
                np.asarray(self.y, dtype=np.float64), z)


@dataclass
class ParsedCsv:
    header: list[list[str]]
    titles: list[str]
    surfaces: list[str]
    sections: list[ParsedSection]


def number(cell: str) -> float:
    """El float64 de una celda con coma decimal; vacía, NaN. ``ValueError`` si no tiene la forma del CSV."""
    if cell == "":
        return math.nan
    if NUMBER.fullmatch(cell) is None:
        raise ValueError(f"«{cell}» no es un número del CSV (coma decimal, sin exponente ni separador de miles)")
    return float(cell.replace(",", "."))


def parse(data: bytes) -> ParsedCsv:
    """El CSV ``data`` leído (véase el módulo). ``ValueError`` si no sigue el convenio."""
    if not data.startswith(BOM):
        raise ValueError("el CSV no empieza con el BOM de UTF-8")
    if b"\n" in data.replace(b"\r\n", b""):
        raise ValueError("una fila no acaba en CRLF")
    text = data.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=";"))
    blank = rows.index([])
    header, titles, body = rows[:blank], rows[blank + 1], rows[blank + 2:]
    if tuple(titles[:4]) != FIXED_TITLES:
        raise ValueError(f"títulos inesperados: {titles}")
    surfaces = []
    for title in titles[4:]:
        match = SURFACE_TITLE.fullmatch(title)
        if match is None:
            raise ValueError(f"«{title}» no es el título de una cota")
        surfaces.append(match.group(1))
    sections: list[ParsedSection] = []
    for row in body:
        if len(row) != len(titles):
            raise ValueError(f"fila de {len(row)} celdas y {len(titles)} títulos: {row}")
        if not sections or sections[-1].name != row[0]:
            sections.append(ParsedSection(row[0]))
        section = sections[-1]
        section.s.append(number(row[1]))
        section.x.append(number(row[2]))
        section.y.append(number(row[3]))
        section.z.append([number(cell) for cell in row[4:]])
    return ParsedCsv(header, titles, surfaces, sections)
