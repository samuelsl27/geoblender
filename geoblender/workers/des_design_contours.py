# SPDX-License-Identifier: GPL-3.0-or-later
"""Tipo de trabajo ``des_design_contours`` en un proceso aparte (spec 028, T15; RF-028-15, RF-028-24; plan 028 §5.3 «Trabajos»): las
curvas de nivel de una superficie de diseño.

Envoltorio de ``design.jobs.run_design_contours``, la misma función que ejecuta el hilo dentro de Blender (``WorkerInfo.run``). Mira la
cancelación antes de importar ``design`` (importarlo cuesta unas décimas). No importa ``bl`` ni ``core.project`` (ARQ-11): la superficie
llega copiada a ``in/`` y el resultado queda en ``out/``; lo escribe en el proyecto el hilo de Blender.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def main(ctx: Any) -> Mapping[str, Any]:
    """El trabajo en proceso aparte (véase el módulo)."""
    ctx.check_cancelled()
    from ..design import jobs

    return jobs.run_design_contours(ctx)


__all__ = ["main"]
