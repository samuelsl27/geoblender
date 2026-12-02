# SPDX-License-Identifier: GPL-3.0-or-later
"""Las magnitudes con su formato único (spec 019, T06; RF-019-17; UI-07).

Cada magnitud (longitud, superficie, volumen, porcentaje, ángulo, coordenada) se escribe siempre igual en campos,
etiquetas, tablas y mensajes: unidad y decimales fijos, coma decimal y espacio fino de miles en español (punto y
coma de miles en inglés). El número lo da :func:`~.i18n.format_number`, el formateador que ya usaba el resto del
código, así que reunirlo aquí no cambia ningún resultado visible. :func:`parse` es tolerante (Postel): admite coma
o punto decimal, espacios y puntos o comas de miles, y la unidad opcional.

Todo es ``float`` de 64 bits: una coordenada absoluta no pasa nunca por float32 (principio 6). Dominio puro.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from types import MappingProxyType

from .errors import GeoblenderError
from .i18n import THIN_SPACE, format_number, language as active_language, tr

__all__ = ["MAGNITUDES", "Magnitude", "TypedNumberError", "format", "format_position", "parse", "parse_typed"]


@dataclass(frozen=True)
class Magnitude:
    """El formato de una magnitud: ``decimals`` decimales fijos y su ``unit`` (puede ir vacía)."""

    name: str
    decimals: int
    unit: str


MAGNITUDES = MappingProxyType({m.name: m for m in (
    Magnitude("length", 2, "m"),
    Magnitude("area", 2, "m²"),
    Magnitude("volume", 1, "m³"),
    Magnitude("percent", 1, "%"),
    Magnitude("angle", 1, "°"),
    Magnitude("coordinate", 2, "m"),
)})
"""El catálogo, por nombre. Las cifras son el formato vigente del código (``des_pit``: 2 decimales con miles;
``format_xyz``: 2 decimales)."""

_ES = str.maketrans({",": THIN_SPACE, ".": ","})
_SPACES = re.compile(r"[\s   ]+")
_NUMBER = re.compile(r"[+-]?(?:\d+|\d+[.,]\d*|[.,]\d+)")


def _get(name: str) -> Magnitude:
    found = MAGNITUDES.get(name)
    if found is None:
        raise GeoblenderError("core.magnitude_unknown",
                              tr("the magnitude must be one of: {names}", names=", ".join(MAGNITUDES)),
                              obj=tr("Magnitude"), field=tr("Name"), value=name)
    return found


def format(name: str, value: float, *, language: str | None = None) -> str:  # noqa: A001
    """``value`` como se escribe la magnitud ``name``: número con sus decimales fijos y la unidad
    (``1 234,50 m²``). ``language``: ``"es"`` o ``"en"``; por defecto, el activo."""
    magnitude = _get(name)
    lang = language or active_language()
    number = float(value)
    if lang == "en":
        text = f"{number:,.{magnitude.decimals}f}"
        if text.startswith("-") and float(text.replace(",", "")) == 0:
            text = text[1:]
    else:
        text = (format_number(number, magnitude.decimals) if active_language() == "es"
                else f"{number:,.{magnitude.decimals}f}".translate(_ES))
        if text.startswith("-") and float(text.replace(THIN_SPACE, "").replace(",", ".")) == 0:
            text = text[1:]
    return f"{text} {magnitude.unit}" if magnitude.unit else text


def format_position(x: float, y: float, z: float, *, language: str | None = None) -> str:
    """Una posición absoluta como ``X 421 663,57 m  Y 4 655 158,46 m  Z 947,15 m``: cada eje con el formato de la
    magnitud ``coordinate`` (float64; nunca pasa por float32)."""
    return "  ".join(f"{axis} {format('coordinate', value, language=language)}"
                     for axis, value in zip("XYZ", (x, y, z), strict=True))


def parse(name: str, text: str) -> float:
    """El valor de ``text`` (``1.234,5``, ``1234.5``, ``1 234,5``…), con la unidad de la magnitud opcional.
    ``GeoblenderError`` con objeto, campo y valor si no es un número."""
    magnitude = _get(name)
    raw = _SPACES.sub("", str(text))
    if magnitude.unit and raw.endswith(magnitude.unit):
        raw = raw[:-len(magnitude.unit)]
    sign = ""
    if raw[:1] in "+-" and raw[:1]:
        sign, raw = raw[0], raw[1:]
    value = _read(raw)
    if value is None:
        raise GeoblenderError("core.magnitude_invalid",
                              tr("it is not a number (for example 1 234,5 or 1234.5)"),
                              obj=tr("Magnitude"), field=tr("Value"), value=text)
    return -value if sign == "-" else value


def _read(raw: str) -> float | None:
    """La parte sin signo ni unidad como ``float``, o ``None``. Con los dos separadores, el último es el decimal y
    el otro, de miles; con uno repetido, es de miles; con uno solo, es el decimal."""
    if not raw or not re.fullmatch(r"[\d.,]+", raw) or not re.search(r"\d", raw):
        return None
    last = max(raw.rfind("."), raw.rfind(","))
    if last < 0:
        return float(raw)
    decimal = raw[last]
    other = "," if decimal == "." else "."
    head, fraction = raw[:last], raw[last + 1:]
    if decimal in head:
        return None if other in raw else float(raw.replace(decimal, ""))
    return float(f"{head.replace(other, '') or '0'}.{fraction or '0'}")


class TypedNumberError(ValueError):
    """Lo tecleado no es un número que se pueda leer: ``reason`` es ``"number"`` (no es un número o repite la marca decimal) o ``"grouping"`` (los miles no agrupan de tres: «12.34,5»)."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


_TYPED_CHARS = re.compile(r"[\d.,]+")


def parse_typed(text: str, *, thousands: bool = False, language: str | None = None) -> float:
    """Un número tecleado en un campo de texto (los diálogos), ``float`` finito de 64 bits; ``TypedNumberError`` (un ``ValueError``) si no se puede leer. Los espacios se ignoran.

    Sin ``thousands`` (la lectura de siempre de los campos de diseño): coma o punto decimal, **sin separador de miles** («250.000» son 250) y lo que ``float`` admite.

    Con ``thousands`` (las magnitudes grandes: toneladas, m³, m²; spec 022, T53): en español, la **coma es el decimal y el punto agrupa de tres** («250.000» son 250 000, «1.234.567», «1.234,5»); en
    inglés, al revés. Las reglas, sin adivinar: (1) con los dos signos, el último es el decimal, aparece una vez y el otro agrupa de tres cifras («1.234,56», «1,234.56»); (2) un signo repetido
    de agrupar solo vale si agrupa de tres («1.234.567»; «1.234.5» se rechaza); el repetido de decimal se rechaza; (3) **un solo punto (en español) con exactamente tres cifras detrás y de una a
    tres delante, la primera distinta de cero, agrupa** («250.000», «1.500»); con otro número de cifras o con un cero delante es el decimal que la persona escribió («250.5», «0.125»: no hay grupo
    posible); (4) la coma única (en español) es siempre el decimal («250,000» son 250). Sin dígitos, con letras o con un exponente se rechaza."""
    raw = _SPACES.sub("", str(text))
    if not thousands:
        try:
            plain = float(raw.replace(",", "."))
        except ValueError:
            plain = math.nan
        if not math.isfinite(plain):
            raise TypedNumberError("it is not a number", "number")
        return plain
    english = (language or active_language()) == "en"
    group, decimal = (",", ".") if english else (".", ",")
    sign = -1.0 if raw[:1] == "-" else 1.0
    if raw[:1] in ("+", "-"):
        raw = raw[1:]
    if _TYPED_CHARS.fullmatch(raw) is None or re.search(r"\d", raw) is None:
        raise TypedNumberError("it is not a number", "number")
    return sign * _read_typed(raw, group, decimal)


def _grouped(head: str, group: str) -> float:
    """``head`` (``1.234.567``) como entero si agrupa de tres con ``group``; ``TypedNumberError`` ``grouping`` si no."""
    if re.fullmatch(rf"\d{{1,3}}(?:{re.escape(group)}\d{{3}})+", head) is None:
        raise TypedNumberError("invalid grouping of thousands: groups of three digits are expected", "grouping")
    return float(head.replace(group, ""))


def _decimal(head: str, fraction: str) -> float:
    if not fraction.isdigit() or (head and not head.isdigit()):
        raise TypedNumberError("it is not a number", "number")
    return float(f"{head or '0'}.{fraction}")


def _read_typed(raw: str, group: str, decimal: str) -> float:
    """Lee ``raw`` (solo cifras y los dos signos) con las reglas de :func:`parse_typed`."""
    if group in raw and decimal in raw:
        last = max(raw.rfind(group), raw.rfind(decimal))
        mark = raw[last]
        other = group if mark == decimal else decimal
        head, fraction = raw[:last], raw[last + 1:]
        if raw.count(mark) != 1 or other not in head or not fraction.isdigit():
            raise TypedNumberError("it is not a number", "number")
        return float(f"{int(_grouped(head, other))}.{fraction}")
    if group not in raw and decimal not in raw:
        return float(raw)
    mark = group if group in raw else decimal
    if raw.count(mark) > 1:
        if mark == decimal:
            raise TypedNumberError("it is not a number", "number")
        return _grouped(raw, group)
    head, fraction = raw.split(mark)
    if mark == group and re.fullmatch(r"[1-9]\d{0,2}", head) and len(fraction) == 3 and fraction.isdigit():
        return float(head + fraction)
    return _decimal(head, fraction)

