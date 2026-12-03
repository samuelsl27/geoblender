# SPDX-License-Identifier: GPL-3.0-or-later
"""La guía de una rampa por guía traída al avance siguiente, llevada a su cara (spec 032, T33; HU-032-5; RF-032-04 y RF-032-22; RF-022-31 con la DIFF-022j de la 022).

«Traer las pistas al avance siguiente…» copia la guía de cada rampa por guía de un avance en una capa nueva (``design.road_carry.carry_ramps``); la cara del avance siguiente
está más allá (lo que avanzó el frente) y, con la guía donde estaba, la rampa traída casi nunca cabe en su desvío. :func:`guide_mover` da lo que ``carry_ramps`` llama con cada
guía (``move``): **cada vértice se mueve por su normal hacia la roca la distancia horizontal entre la cara general del frente en el avance de origen y la del siguiente, a la
cota de la rasante en ese vértice** (``design.pit_guide_front.carried_guide_steps``), con las superficies **del último cálculo del plan**:

- la operación ``res.advances`` viva del plan en la versión (la del dato ``res_adv_<plan>``) da **sus ajustes** (lo que repite un recálculo: ``advance_recompute.request_of_settings``
  y los avances fijados a mano) y **las posiciones** de cada frente en cada periodo (sus cifras ``res.advance_position_m``);
- con lo vivo de la versión (``advance_store.prepare_advances``) se rehace la excavación del frente **sin rampas por guía** al final de los dos avances (el kernel del frente,
  ``advance_calibrate.KernelEvaluator``, asentando cada periodo en su posición o en su contorno fijado), que es la que da la cara general de cada uno: la que se guarda
  (``res_exc_``) lleva las rampas, y la de la propia rampa del avance de origen quebraría su cara donde está la guía;
- **sin cálculo del plan en la versión, sin la posición de alguno de esos avances, si lo leído ya no se puede preparar o si la guía de la original ya no se lee en su avance**
  (lo rechazará el recálculo, con su lugar), la guía se copia como está y ``carry_ramps`` lo avisa (como antes de la T33): la persona la lleva a mano.

Prepara una sola vez, al llamarla la primera vez, y rehace la excavación de cada frente una vez. Solo lee: nada se escribe. Python puro con numpy (nivel 10).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

import numpy as np

from ..core.errors import GeoblenderError
from ..core.versions import read as versions_read
from ..gis.store import StoreProject
from . import advance_store
from . import provenance as declared
from .advance_calibrate import KernelEvaluator
from .advance_carry import PeriodPair
from .advance_recompute import fixed_from_settings, request_of_settings
from .plan_model import AdvanceJob, FixedAdvance, Plan

__all__ = ["SPAN_EXTRA_M", "GuideMover", "guide_mover"]

SPAN_EXTRA_M = 20.0
"""Lo que se busca la cara del avance siguiente más allá de lo que avanzó el frente entre los dos (m)."""
_POSITION = "res.advance_position_m"


def _drain(steps: Any) -> Any:
    try:
        while True:
            next(steps)
    except StopIteration as stop:
        return stop.value


class GuideMover:
    """Lo que ``design.road_carry.carry_ramps`` llama con la guía de cada rampa que trae (``move(front, code, line)``: el código del frente, el de la rampa en el
    avance de origen y los vértices de su guía tal como están): la ``design.pit_guide_front.CarriedGuide``, movida o tal como está (véase el módulo)."""

    def __init__(self, project: StoreProject, version: str, pair: PeriodPair) -> None:
        self._project = project
        self._version = version
        self._pair = pair
        self._job: AdvanceJob | None = None
        self._positions: dict[tuple[str, str], float] = {}
        self._ready = False
        self._fronts: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, float] | None] = {}

    def _prepare(self) -> None:
        """La operación viva del plan, sus posiciones y lo vivo de la versión, una vez; sin ellas, ``_job`` queda ``None`` (la guía se copia como está)."""
        if self._ready:
            return
        self._ready = True
        project, pair = self._project, self._pair
        name = declared.dataset_name(declared.ADVANCE_TABLE, pair.plan)
        with project.read() as conn:
            version = versions_read.version(conn, self._version)
            if version is None:
                return
            row = conn.execute("SELECT operation_uid FROM gb_dataset WHERE name = ? AND status = 'current' AND version_uid = ?", (name, version.uid)).fetchone()
            if row is None:
                return
            operation = str(row[0])
            raw = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (operation,)).fetchone()
            figures = conn.execute("SELECT scope, value FROM gb_figure WHERE operation_uid = ? AND key = ?", (operation, _POSITION)).fetchall()
        settings = json.loads(raw[0]) if raw is not None and raw[0] else {}
        if not isinstance(settings, Mapping):
            return
        for scope, value in figures:
            found = json.loads(scope) if isinstance(scope, str) else scope
            if isinstance(found, Mapping) and value is not None:
                self._positions[str(found.get("front")), str(found.get("advance"))] = float(value)
        uid = version.uid
        try:
            asked = request_of_settings(settings)

            def by_hand(plan: Plan) -> tuple[FixedAdvance, ...]:
                return (*fixed_from_settings(settings, plan), *advance_store.edited_contours(project, uid, asked.plan, plan))

            prepared = advance_store.prepare_advances(project, asked, version=uid, point_scale=settings.get("point_scale"), hand_fixed=by_hand)
        except (GeoblenderError, ValueError):
            return
        self._job = prepared.job

    def _front(self, front: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, float] | None:
        """La excavación del frente ``front`` sin rampas por guía al final del avance de origen y del siguiente (la rejilla entera: la partida fuera de su ventana), su
        dominio y lo que avanzó entre los dos (m); ``None`` sin posición de alguno de los periodos hasta el siguiente."""
        if front in self._fronts:
            return self._fronts[front]
        job, pair = self._job, self._pair
        assert job is not None
        self._fronts[front] = None
        try:
            evaluator = KernelEvaluator(job, front)
        except GeoblenderError:
            return None
        if evaluator.empty:
            return None
        found: dict[str, np.ndarray] = {}
        for period in job.plan.periods:
            position = self._positions.get((front, period.code))
            if period.code not in evaluator.fixed_periods and position is None:
                return None
            try:
                _drain(evaluator.fixed_steps(period.code) if period.code in evaluator.fixed_periods else evaluator.settle_steps(position))
            except GeoblenderError:
                return None
            if period.code in (pair.period, pair.next_period):
                whole = np.array(job.start, dtype=np.float64)
                whole[evaluator.window] = evaluator.excavation
                found[period.code] = whole
            if period.code == pair.next_period:
                break
        if set(found) != {pair.period, pair.next_period}:
            return None
        domain = np.zeros(job.grid.shape, dtype=bool)
        domain[evaluator.window] = evaluator.domain
        here, there = self._positions.get((front, pair.period)), self._positions.get((front, pair.next_period))
        span = abs(there - here) if here is not None and there is not None else float(np.hypot(*job.grid.shape) * max(job.grid.dx, job.grid.dy))
        self._fronts[front] = (found[pair.period], found[pair.next_period], domain, span)
        return self._fronts[front]

    def __call__(self, front: str, code: str, line: np.ndarray) -> Any:
        from ..design.pit_guide_front import CarriedGuide, carried_guide_steps  # al usarlo: traer sin rampas no carga la cadena de la 032

        self._prepare()
        job, pair = self._job, self._pair
        if job is None:
            return CarriedGuide.kept(line)
        ramp = next((item.ramp for item in job.ramps if item.front == front and item.period == pair.period and item.ramp.ramp.code == code), None)
        faces = self._front(front) if ramp is not None else None
        if ramp is None or faces is None:
            return CarriedGuide.kept(line)
        source, target, domain, span = faces
        given = job.front_input(front)
        profile = given.profile
        try:
            return _drain(carried_guide_steps(ramp, line, job.grid, source=source, target=target, ground=job.start, final=given.final, domain=domain, height_m=profile.height_m,
                                              face_deg=profile.face_deg, berm_m=profile.berm_m, anchor_m=profile.anchor_m, span_m=span + SPAN_EXTRA_M))
        except GeoblenderError:  # la guía de la original ya no se lee en su avance (la rechazará el recálculo, con su lugar): se copia como está
            return CarriedGuide.kept(line)


def guide_mover(project: StoreProject, version: str, pair: PeriodPair) -> Callable[[str, str, np.ndarray], Any]:
    """Lo que ``design.road_carry.carry_ramps`` llama (``move``) para llevar la guía copiada de cada rampa del par ``pair`` (``advance_carry.carry_pair``) a la cara del avance
    siguiente en la versión ``version`` (uid o código): un :class:`GuideMover` (véase el módulo). No lee nada hasta que se llama."""
    return GuideMover(project, version, pair)
