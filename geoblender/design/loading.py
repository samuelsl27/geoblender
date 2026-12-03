# SPDX-License-Identifier: GPL-3.0-or-later
"""Importar el cálculo del diseño **en pasos** antes de lanzarlo (spec 017, RNF-017-06 y RF-017-30; spec 031, T53).

Habilitar Geoblender no importa el cálculo (RNF-001-03 de la spec 001): lo importa la primera orden que calcula. Con ``from ...design import steps`` entraban de golpe, en la llamada que
lanzaba «Calcular», los módulos que faltaran de lo que arrastra ``design.steps`` (el almacén de cada clase de entidad): en la primera pista de una sesión, más de 0,2 s de CPU, el techo de
RNF-017-06 por llamada del hilo de Blender. Aquí son pasos del mismo cálculo, con su avance y Esc: el modal los agrupa con su presupuesto como los demás.

:func:`calculation_steps` importa los módulos de :data:`CALCULATION_MODULES` **uno por unidad** y los agrupa con el presupuesto de la orden como el resto de los pasos
(``gis.masks.compile.pace_units``): cada paso importa los que caben (con todo ya importado, un solo paso) y, con el reloj de mentira de las pruebas de Esc, uno por paso y siempre los mismos, estén
ya importados o no. La lista va **en orden de dependencias** (cada módulo, detrás de los que importa al cargarse): así cada unidad importa uno y no arrastra otro.
``tests/unit/architecture/test_calculation_loading.py`` comprueba sobre el árbol sintáctico que es justo lo que arrastra ``design.steps`` además de lo que carga habilitar, y en ese orden; si falta o
sobra un módulo, su fallo trae la lista corregida.

No activa nada ni cambia ningún resultado: solo cuándo se importa. Python puro (nivel 8); se importa al usarlo y de aquí no cuelga ningún módulo del cálculo.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterator
from contextlib import closing
from importlib import import_module
from types import ModuleType

from ..core.project.model import Progress

__all__ = ["CALCULATION_MODULES", "LOADING_PHASE", "calculation_steps"]

LOADING_PHASE = "load_calculation"
"""La fase de los pasos que importan el cálculo."""

CALCULATION_MODULES: tuple[str, ...] = (
    "core.provenance.graph", "core.provenance.recompute", "core.provenance.stale", "design.surfaces", "gis.coverage", "gis.polygons",
    "gis.masks.zones", "gis.masks.combine", "gis.masks.overlay", "gis.masks.compile", "core.versions.check", "core.provenance.lineage",
    "core.versions.freeze", "core.versions.copy", "core.versions.reproduce", "gis.masks.store", "gis.masks.access", "design.zones", "design.seeds",
    "design.grids", "design.entities", "design.compose", "design.entity_layer", "design.reduction", "design.envelopes", "design.benching",
    "design.berms", "design.preview", "design.report", "design.sectors", "design.pipeline", "design.edges", "design.quarry", "design.platform",
    "design.fronts", "design.refit", "design.store", "design.entity_store", "design.morphology", "design.supported_requests", "design.road_model",
    "design.road_access", "design.road_profiles", "design.stockpiles", "design.access_store", "design.supported_edge", "design.thickness",
    "design.buttress", "design.dump_model", "design.dump_domain", "design.dump_surface", "design.dump_hole", "design.hydrology",
    "design.dump_store", "design.pit_rose", "design.pit_ramp_def", "design.pit_model", "design.road_axis", "design.road_gradient",
    "design.pit_ramp", "design.pit_bench_ramp", "gis.offset", "design.pit_offset", "design.pit_sky", "design.pit_band", "design.pit_surface",
    "design.pit_report", "design.road_section", "design.pit_bench", "design.pit_lines", "design.pit_layer", "design.pit_check013",
    "design.road_engrave", "design.road_layer", "design.road_net", "design.road_route", "design.road_store", "design.pit_guide", "design.pit_guide_insert",
    "design.pit_guide_axis", "design.pit_guide_report", "design.pit_guide_store", "design.pit_store",
    "design.pit_expand", "design.removal", "design.stockpile_store", "design.supported_store", "design.steps",
)
"""Lo que importar ``design.steps`` añade a lo que carga habilitar Geoblender, cada módulo detrás de los que importa (el último, ``design.steps``)."""


def calculation_steps(run: Callable[[ModuleType], Iterator[Progress]], *, budget_s: float) -> Iterator[Progress]:
    """Los pasos de un cálculo del diseño con su importación delante: los de importar :data:`CALCULATION_MODULES` (de ``budget_s`` como mucho cada uno; el último, con todo importado) y,
    detrás, los de ``run(design.steps)``. ``run`` se llama al avanzar tras el último de la carga, así que lo que rechace el cálculo sale entonces; cerrar los pasos antes (Esc) no lo llama y no deja
    nada (lo ya importado se queda)."""
    from ..gis.masks.compile import pace_units  # al avanzar: arrastra seis módulos de la lista

    total, done = len(CALCULATION_MODULES), 0

    def units() -> Generator[None, None, None]:
        nonlocal done
        for name in CALCULATION_MODULES:
            import_module(f"..{name}", __package__)
            done += 1
            yield

    with closing(pace_units(units(), budget_s)) as paced:
        for _step in paced:
            yield Progress(LOADING_PHASE, done, total, "Cargando el cálculo…")
    yield Progress(LOADING_PHASE, total, total, "Cálculo cargado")
    from . import steps

    yield from run(steps)
