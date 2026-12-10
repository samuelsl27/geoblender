# SPDX-License-Identifier: GPL-3.0-or-later
"""Tipo de trabajo ``des_breaklines`` en un proceso aparte (spec 028, T18; RF-028-16, RF-028-24; plan 028 §5.3 «Trabajos»): las líneas
de rotura de una superficie de diseño.

Envoltorio de ``design.jobs.run_breaklines``, la misma función que ejecuta el hilo dentro de Blender (``WorkerInfo.run``). Mira la
cancelación antes de importar ``design`` (importarlo cuesta unas décimas). No importa ``bl`` ni ``core.project`` (ARQ-11): lo que leen las
fuentes llega en la petición y en ``in/`` y el resultado queda en ``out/``; lo escribe en el proyecto el hilo de Blender.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def main(ctx: Any) -> Mapping[str, Any]:
    """El trabajo en proceso aparte (véase el módulo)."""
    ctx.check_cancelled()
    from ..design import jobs

    return jobs.run_breaklines(ctx)


__all__ = ["main"]
