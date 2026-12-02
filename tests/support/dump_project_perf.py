# SPDX-License-Identifier: GPL-3.0-or-later
"""El proyecto de escala de las escombreras (spec 031, T33; plan 031 §7.1 y §7.3; ``tests/rendimiento/des/test_dump_perf.py``): el de la 015 (``entity_perf.scale_project``: 3,2 M celdas de 1 m, V01 y V02,
las máscaras de V01 al día, los diez perfiles de banco, el terreno de la 013 como superficie de partida) con lo que registra ``bl`` para la 031 (las familias de parámetros, los tipos de operación del
destino y de su estado y sus cifras), **una capa de perímetros** con un destino de 50 ha y, si se piden, **zonas «sin relleno»** de la 012 (restricciones declaradas y las máscaras recompiladas).

Solo sintéticos: se generan al pedirlos, no se versionan y los borra quien los escribe; ningún dato de cliente. Va aparte de ``dump_perf`` (que usan pruebas del «verde» y no debe cargar el proyecto).
Python de Blender (su numpy 2.3.4) y biblioteca estándar.

- :func:`scale_project`: el proyecto (``folder`` y ``userdata``: dónde se crea, para el de la red).
- :func:`dump_request`: lo que pide el diálogo de «Escombrera por tongadas…» para el destino de 50 ha (o para uno de la cadena).
- :func:`calculate_and_create`: «Calcular» y «Crear» como la orden (``steps.dump_run`` y ``Calculation.create``), lo que tarda cada parte y lo que deja en disco.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import constraints_project as cp
from tests.support import design_data as ddata
from tests.support import design_perf as dperf
from tests.support import dump_data as dd
from tests.support import dump_perf as dp
from tests.support import entity_perf as ep
from tests.support import stockpile_data as sdata
from tests.support import stockpile_perf as sp
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered

cmodel = import_geoblender("core.constraints.model")
cparams = import_geoblender("core.constraints.params")
core_params = import_geoblender("core.params")
access = import_geoblender("gis.masks.access")
design_model = import_geoblender("design.model")
design_params = import_geoblender("design.params")
dump_store = import_geoblender("design.dump_store")
provenance = import_geoblender("design.provenance")
steps = import_geoblender("design.steps")

LAYER = "gis_fea_destinos_escala"
"""La capa de perímetros del proyecto de escala (campo ``nombre``)."""
PROFILE = ddata.PerfProfile("perfil_expl_perf", dp.PROFILE_H_M, dp.PROFILE_FACE_DEG, dp.PROFILE_BERM_M)
"""El perfil de banco de la escala: 4 m, 36° y berma de 5 m (``perfil_expl_perf``), con el ancla de 158 m: valores de prueba (declarado en el proyecto por :func:`scale_project`)."""
USER = sp.USER
CHAIN_RECTS = (dd.Rect(300.0, 1200.0, 500.0, 1400.0), dd.Rect(1300.0, 1200.0, 1500.0, 1400.0), dd.Rect(300.0, 100.0, 500.0, 300.0))
"""Los perímetros de la cadena de destinos tras el de 50 ha (4 ha cada uno, disjuntos entre sí y del primero)."""


def _never(request: Any) -> Any:
    raise AssertionError("las pruebas de rendimiento de los destinos no reproducen ni recalculan")


def absolute_ring(rect: dd.Rect) -> np.ndarray:
    """El anillo de ``rect`` (m, locales: el oeste y el sur de la rejilla del proyecto son el origen) en coordenadas absolutas float64."""
    grid = dperf.grid()
    origin = np.array([grid.west, grid.north - grid.nrows * grid.dy])
    return np.asarray(rect.ring() + origin, dtype=np.float64)


def closed_ring(rect: dd.Rect) -> np.ndarray:
    """:func:`absolute_ring` cerrado (el último punto igual al primero), como pide una restricción."""
    ring = absolute_ring(rect)
    return np.vstack([ring, ring[:1]])


def perimeters_layer(rects: tuple[dd.Rect, ...], names: tuple[str, ...]) -> Any:
    """La capa de perímetros de ``rects`` (un polígono por destino, ``nombre``)."""
    return sdata.FieldsLayer(LAYER, "polygon", tuple(((absolute_ring(rect),),) for rect in rects), names, {})


def add_zones(data: Any, zones: int) -> None:
    """Declara ``zones`` zonas «sin relleno» de la 012 dentro del destino de 50 ha (:func:`dump_perf.zone_rects`) y recompila las máscaras de V01: la preparación las lee como zonas del destino."""
    rows = []
    values: dict[str, Any] = {}
    for index, rect in enumerate(dp.zone_rects(zones)):
        code = f"zona{index + 1:02d}"
        rows.append(dperf._constraint(1000 + index, code, f"Zona {index + 1}", cmodel.ConstraintType.NO_FILL, closed_ring(rect)))  # noqa: SLF001
        values[cparams.active_key(code)] = True
        values[cparams.buffer_out_key(code)] = 0.0
    cp.edit_constraints(data.project, rows)
    cp.declare(data.project, data.clock, values)
    data.clock.advance(minutes=1)
    for _step in access.ensure_masks_steps(data.project, data.v1.uid):
        pass
    data.clock.advance(minutes=1)


def declare_profile(data: Any) -> None:
    """El perfil de banco :data:`PROFILE` en el proyecto (sus cinco valores, con su origen), como los diez de ``design_perf``."""
    store = core_params.ParameterStore(data.project)
    data.clock.advance(minutes=1)
    with data.project.write_transaction() as conn:
        for param, value in (("height_m", PROFILE.height_m), ("face_deg", PROFILE.face_deg), ("berm_m", PROFILE.berm_m), ("anchor_m", PROFILE.anchor_m), ("mesh_factor", 1.0)):
            kind = "ADOPTADO" if param == "mesh_factor" else "HIPÓTESIS"
            store.create(conn, design_params.bench_key(PROFILE.code, param), value, kind=kind, reason="Perfil sintético de rendimiento de los destinos", **dperf.BY_HAND)
    data.clock.advance(minutes=1)


@contextmanager
def scale_project(*, folder: Path | None = None, userdata: Path | None = None, zones: int = 0) -> Iterator[Any]:
    """El proyecto de escala de las entidades con lo de la 031 y la capa de perímetros (el destino de 50 ha y los de la cadena); con ``zones``, las zonas «sin relleno» declaradas. Al salir lo quita todo."""
    with ExitStack() as stack:
        data = stack.enter_context(ep.scale_project(folder=folder, userdata=userdata))
        core_params.register_families(design_params.DUMP_FAMILIES)
        core_params.register_families(design_params.DUMP_PERIOD_FAMILIES)
        stack.callback(core_params.unregister_families, "des")
        recompute = dict.fromkeys(provenance.DUMP_VERSION_TYPES, _never)
        reproduce = dict.fromkeys(provenance.DUMP_REPRODUCIBLE, _never)
        stack.enter_context(registered(*provenance.dump_operation_defs(recompute, reproduce), *provenance.DUMP_FIGURES, *provenance.DUMP_STAGE_FIGURES))
        declare_profile(data)
        names = ("Destino de escala", *(f"Destino de la cadena {index}" for index in range(1, len(CHAIN_RECTS) + 1)))
        sdata.write_layer(data.project, data.clock, perimeters_layer((dd.SCALE_DUMP, *CHAIN_RECTS), names))
        data.clock.advance(minutes=1)
        if zones:
            add_zones(data, zones)
        yield data


def bench_profile() -> Any:
    """El perfil de la escala como ``BenchProfile`` (el que lee la preparación)."""
    return design_model.BenchProfile(PROFILE.code, PROFILE.code.upper(), PROFILE.height_m, PROFILE.face_deg, PROFILE.berm_m, PROFILE.anchor_m)


def crown_m(levels: int = dp.TONGADAS, zones: int = 0) -> float:
    """La cota máxima de coronación que da ``levels`` tongadas sobre el terreno de la 013 en el destino de 50 ha (sin contar las ``zones`` zonas «sin relleno» para el primer banco)."""
    grid = dperf.grid()
    forbidden = np.zeros(grid.shape, dtype=bool)
    for rect in dp.zone_rects(zones):
        forbidden |= dd.rect_mask(rect, grid.nrows, grid.ncols, grid.dx)
    return dp.crown_for_levels(dperf.terrain(), ((absolute_ring(dd.SCALE_DUMP),),), grid, bench_profile(), levels, forbidden if zones else None)


def dump_request(name: str = "Destino de escala", *, group: str | None = None, closing: str = "capacity", target_m3: float | None = None, max_crown_m: float | None = None, start: str = dperf.START,
                 priority: int = 1, metric: str = "exact") -> Any:
    """Lo que pide el diálogo de «Escombrera por tongadas…»: el destino ``group`` de la capa de perímetros (por defecto, el de 50 ha, ``name``) con el perfil de la escala, sin derrame, desde ``start``."""
    return dump_store.DumpRequest(name, layer=LAYER, kind="exterior", profile=PROFILE.code, priority=priority, spill_m=0.0, closing=closing, metric=metric, group=group or name, name_field="nombre",
                                  start=start, max_crown_m=max_crown_m, target_volume_m3=target_m3)


@dataclass(frozen=True, slots=True)
class Made:
    """Un destino calculado y creado: lo que tardó cada parte (s), lo que creció la base del proyecto y lo que pesan los ficheros nuevos de ``rasters/`` (bytes) y las llamadas de «Calcular»."""

    calculate_s: float
    create_s: float
    db_bytes: int
    raster_bytes: int
    calls: sp.Calls
    calculation: Any
    stored: Any

    @property
    def total_s(self) -> float:
        return self.calculate_s + self.create_s

    @property
    def disk_bytes(self) -> int:
        return self.db_bytes + self.raster_bytes


def calculate_and_create(data: Any, request: Any, *, create: bool = True) -> Made:
    """«Calcular» (``steps.dump_run``, por pasos de 0,05 s) y «Crear» (``Calculation.create``) ``request`` en V01 como lo hace la orden: lo que tardó cada parte, lo que dejó en disco y las llamadas
    de «Calcular». Sin ``create``, solo «Calcular» (el cálculo se descarta: nada se escribe)."""
    before_db = ep.database_bytes(data.project)
    before_files = sp.rasters_bytes(data.project)
    began = time.perf_counter()
    calculation, calls = sp.drain(steps.dump_run(data.project, request, version=data.v1.uid, budget_s=0.05))
    calculated = time.perf_counter()
    stored = None
    created = calculated
    with calculation:
        if create:
            stored = calculation.create(decided_by=USER)
            created = time.perf_counter()
    after = sp.rasters_bytes(data.project)
    new = sum(size for name, size in after.items() if before_files.get(name) != size)
    return Made(calculated - began, created - calculated, ep.database_bytes(data.project) - before_db, new, calls, calculation, stored)
