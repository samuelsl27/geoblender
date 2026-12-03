# SPDX-License-Identifier: GPL-3.0-or-later
"""Traer las pistas de una superficie a otra **de la misma versión** y calcularlas (spec 022, T65; HU-022-3; RF-022-31, RF-022-17; D-20; DIFF-022c; RF-015-18, RF-015-04, RF-017-03, RF-015-16; plan 022
S-5; ADR-0034, ADR-0030).

La spec 022 deja el MDT de cada avance como superficie de partida de las pistas (RF-022-17); cuando el avance siguiente tiene su propio MDT, las pistas del anterior se **recrean** sobre él. «Traer las
entidades de…» de la 015 (:func:`~.entity_store.bring_entities`) no sirve: es **entre versiones** (``des.entity_bring_same`` si el origen es el destino) y deja la partida sin valor. Este módulo es su hermano
**dentro de una versión**, con el **par de superficies** que le da quien llama (la 022 nombra los MDT; ``design`` no sabe de planes ni de avances: **no amplía la lista cerrada** de lo que ``reserves`` importa
de ``design``, S-5) y se importa al usarlo, como las demás órdenes de entidades.

- :func:`candidates` dice qué pistas parten de una superficie y cuáles son sus ramales: **la cadena de pistas** (RF-015-04: de cada superficie parte una sola entidad, y cada ramal parte de la superficie
  que deja la pista anterior, D-16 de la 017) desde la que parte de ella, hasta la primera entidad que no es una pista (una plataforma encima no se trae). Solo lee.
- :func:`plan_carry` dice **sin escribir** lo que traerá :func:`carry_roads` (UI-18): qué pista nueva sale de cada una (su código, su nombre y su partida), lo que no se trae y por qué; lo que **elige** la
  persona se completa con las pistas de las que parten (un ramal sin la pista de la que parte no tendría de dónde partir: ``des.carry_with_predecessor``).
- :func:`carry_roads` **crea las definiciones** en **una** transacción, como ``bring_entities``: por cada pista, **una pista nueva** con su propio código (el siguiente ``RDW-nnn``: todos los de la versión
  están ocupados, también por las originales) y nombre (el de la original con ``label`` entre paréntesis, «Pista (Año 2)»; **traída otra vez, con el suyo en lugar del que ya llevaba** —``source_label``, «Pista (Año 3)», no «Pista (Año 2) (Año 3)»—; si ya está ocupado, con un número), **copia de su definición** —los parámetros
  ``des.road.{e}.*`` con su valor, su tipo, su origen, su decisor y la fecha de su decisión y un historial «Copiada de RDW-001…», la capa y la geometría de origen, el perfil, el origen y el destino y lo que
  declaró apoyar—, **sin resultados ni cifras** (RF-009-01: «sin calcular»). **La partida de la primera es la superficie siguiente** y la de cada ramal, **la de la pista nueva de la que partía su
  original** (su apoyo y su origen en el eje de la anterior siguen el código nuevo); el origen o el destino que apuntan a una entidad que no se trae (una plataforma de la versión) se conservan —la
  entidad sigue en la versión—, y **lo declarado como apoyado** que no se trae se pierde con su aviso (``des.entity_bring_supports_lost``: la plataforma se apoyó en la pista original, no en la nueva).
  **De cada superficie parte una sola entidad** (RF-015-04): si la superficie siguiente ya es la partida de otra, **no se trae esa pista ni lo que parte de ella** y se dice cuál la ocupa
  (``des.carry_start_taken``). No modifica ninguna pista de origen ni ninguna superficie. Rechazos, sin escribir nada: los de :func:`~.store.require_version` (``VersionError``, RF-009-21),
  ``des.carry_same_surface``, ``des.carry_target_missing`` (la superficie siguiente no existe en la versión ni en el proyecto) y ``des.carry_unknown_road``.
- :func:`carry_calculate_steps` **calcula** las pistas nuevas **en orden de dependencia** (D-20: la pista y después su ramal), cada una como «Calcular» y «Crear» de la 017 (``steps.road_run`` con su
  ``code`` y :meth:`~.steps.Calculation.create_steps`: **las reglas de la 017**, sin otra ruta ni otra confirmación), por pasos con el avance y Esc. **La que no cabe** (el origen o el destino cae fuera de la
  rejilla o sin dato, su pendiente o su radio incumplen las reglas de su perfil sobre ese terreno, o pide una confirmación expresa: la pendiente media o la calzada fuera de su rasante) **queda sin
  calcular con la causa y el lugar que da la 017**, y **también lo que parte de ella** (``des.carry_parent_uncalculated``: la causa, «de cuya superficie parte, no se pudo calcular»), sin impedir las demás; **no se ajusta la traza para que quepa**. Un error que no es de Geoblender
  (un fallo del programa) no se traga. **Cerrar los pasos (Esc) deja completas las ya calculadas y sin calcular las demás**: el :class:`CarryReport` (que quien llama conserva) lo dice. Con alguna creada,
  pone al día lo que sigue a toda orden de entidades (:func:`~.entity_store.after_entity_change`, una vez al final: la capa de entidades y la de ejes de pistas).
- **La pista nueva queda obsoleta, con su causa, cuando cambia el MDT del que parte** (RF-015-16, sin regla nueva: el MDT es su superficie de entrada): al recalcular el avance siguiente.

**Las rampas por guía de un avance** (spec 032, T21; RF-032-22; RF-022-31 con la DIFF-022j): la orden ofrece también las del frente del avance de partida, que se traen **al mismo frente
del avance siguiente**. Quien llama (``reserves.advance_carry``: ``design`` no sabe de planes) da, por frente, un :class:`RampSlot` (sus rampas en el avance de partida, la clave del avance
siguiente y las que ese ya tiene). :func:`ramp_candidates` las enumera (solo lee); :func:`plan_ramp_carry` dice **sin escribir** lo que hará :func:`carry_ramps`, que, en **una** transacción
de la operación de proyecto ``des.edit_pit_ramps`` (la de las definiciones de rampa, con su tabla y las capas de las guías copiadas como salidas), crea por cada una **una definición nueva** —una rampa es de un solo avance
(``res.plan_ramp_repeated``): **la copia lleva código nuevo**, el que sale de su nombre como el de toda rampa nueva (``pit_ramp_def.ramp_code``), y su nombre es el de la original con el
avance siguiente entre paréntesis («Rampa oeste (A2)»; traída otra vez, sin acumular los sufijos, y con un número si está ocupado)—, con **sus valores copiados** (cada uno en el ámbito de la
original —el proyecto o la versión— con su tipo, su origen, su decisor y la fecha de su decisión y el motivo «Copiada de la rampa…») y **su guía copiada**: la línea de la original, con
sus vértices tal como están (las revueltas siguen en sus números), en una **capa nueva** del proyecto, «GUÍA <rampa nueva>» (la forma de la que se dibuja en la vista, ``pit_guide_draw``:
editable en QGIS), de modo que la persona la lleva a la cara del avance siguiente sin tocar la guía de la original (una entrada, que no se modifica); y **añade su código** a las rampas del avance siguiente (la clave del plan, tras las que ya tenía, con la persona que trae como decisor). Eso deja
el plan de avances obsoleto con esa causa (RF-015-16): **la rampa traída se calcula sobre el avance siguiente** al recalcularlo («Recalcular lo obsoleto»), con las reglas de la 032 sobre su
frente. No modifica las rampas de origen ni el avance de partida. Rechazos, sin escribir nada: la versión (``require_version``), una rampa pedida que no es del avance de partida
(``des.carry_unknown_ramp``), un código que no es una definición de rampa (``des.pit_guide_advance_ramp_unknown``) o que no es por guía (``des.pit_guide_advance_ramp_type``) y la guía que
no se puede leer (los de ``pit_guide``: la capa o la línea que no están…). **La guía copiada se lleva a la cara del avance siguiente** (spec 032, T33) si quien llama da ``move``
(``reserves.advance_carry_guide.guide_mover``): cada vértice, por su normal hacia la roca, la distancia entre las caras generales del frente en los dos avances a la cota de su rasante,
con las superficies del último cálculo del plan (aviso ``des.carry_guide_moved``, con lo que se movió); sin ellas, o sin ``move``, **está donde la de la original**
(``des.carry_guide_kept``): si la cara del avance siguiente queda más lejos que el desvío máximo, recalcular el plan se rechaza nombrando la rampa (``des.pit_guide_deviation``) hasta
que la persona mueva la guía copiada.

Python puro (nivel 8), con numpy a través del cálculo de la pista. Importa ``design.entity_store``, ``design.road_store`` y ``design.steps``: lo importan las órdenes al usarlo, no ``bl`` al registrarse.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from collections.abc import Callable, Generator, Iterable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np

from ..core.datasets import registry as dataset_registry
from ..core.errors import GeoblenderError
from ..core.params import ParameterStore, ParamKind
from ..core.project.model import Progress
from ..core.provenance.operations import begin_operation
from ..core.versions import read as versions_read
from ..core.versions.model import Version, VersionError
from ..gis.masks.compile import STEP_BUDGET_S
from ..gis.messages import GisError
from ..gis.provenance import FEATURES
from ..gis.provenance import dataset_name as gis_dataset_name
from ..gis.store import ResultWriter, StoreProject, list_gis_datasets, load_features
from ..gis.vector import FeatureLayer
from . import entities, entity_store, pit_guide, pit_ramp_def, provenance, road_store, steps
from .entities import EntityKind, EntityRecord, EntityState
from .messages import DesignError
from .params import PIT_RAMP_GUIDE, PitRampParam, PlatformParam, RoadParam, check_pitramp_value, entity_key, pitramp_key
from .pit_guide_draw import drawn_layer
from .pit_rose import coded_check_names
from .preview import Notice
from .store import require_version

LOGGER = logging.getLogger(__name__)

__all__ = [
    "CARRY",
    "DEPENDENT",
    "TAKEN",
    "Carry",
    "CarryReport",
    "CarryRamp",
    "CarryRoad",
    "Cause",
    "GuideMove",
    "RampCandidate",
    "RampCarry",
    "RampSlot",
    "RoadCandidate",
    "RoadResult",
    "candidates",
    "carry_calculate_steps",
    "carry_ramps",
    "carry_roads",
    "plan_carry",
    "plan_ramp_carry",
    "ramp_candidates",
    "road_calculator",
]

CARRY = "carry"
"""La pista se trae."""
TAKEN = "taken"
"""La pista no se trae: la superficie siguiente ya es la partida de otra entidad."""
DEPENDENT = "dependent"
"""La pista no se trae: parte de la de otra que no se trae."""
_BROUGHT = "Copiada de {label}"
_FOLLOW = "; sus referencias siguen los códigos de las pistas copiadas"
_COPY = "copia"
"""Lo que se pone entre paréntesis tras el nombre de la original si quien llama no da una etiqueta."""
_GUIDE_PREFIX = "GUÍA"
"""Lo que lleva delante el nombre de la capa de la guía copiada de una rampa traída (como el de la que se dibuja en la vista: «GUÍA <rampa>»)."""
_PHASE = "road_carry"
_DONE_PHASE = "road_carried"
_CHAIN_SHARE = 1
"""El peso de lo que sigue a las pistas (poner al día las capas) frente al de cada pista, en el avance."""
_PER_ROAD = 1000
"""El avance de cada pista, en milésimas (el porcentaje de cada pista se reparte entre sus pasos)."""


@dataclass(frozen=True, slots=True)
class RoadCandidate:
    """Una pista que parte de la superficie (o un ramal suyo): su ``code``, su ``name`` y su ``state`` (el deducido del grafo)."""

    code: str
    name: str
    state: EntityState


@dataclass(frozen=True, slots=True)
class CarryRoad:
    """Una pista de la cadena de la superficie de origen y lo que se hace con ella: su código y nombre en origen (``source_code``, ``source_name``), su ``status`` (:data:`CARRY`, :data:`TAKEN` o
    :data:`DEPENDENT`), y, **si se trae**, su código (``code``) y nombre (``name``) nuevos, su partida (``start``: la superficie siguiente o ``entity:<código nuevo>``) y cuántos parámetros se
    copian (``parameters``); si no, ``other`` es el nombre de la entidad que ocupa la superficie (:data:`TAKEN`) o de la pista de la que parte (:data:`DEPENDENT`)."""

    source_code: str
    source_name: str
    status: str
    code: str | None = None
    name: str | None = None
    start: str | None = None
    parameters: int = 0
    other: str | None = None


@dataclass(frozen=True, slots=True)
class Carry:
    """Lo que trae (o traería, ``written`` ``False``) :func:`carry_roads` en la versión ``version`` (su código) de la superficie ``source`` a la ``target``: las pistas de la cadena en su orden
    (``roads``) y los avisos en el orden en que se enseñan (``notices``). ``written``: si se escribió algo (una versión sin pistas que traer, o con la superficie ocupada, no escribe nada)."""

    version: str
    source: str
    target: str
    roads: tuple[CarryRoad, ...]
    notices: tuple[Notice, ...]
    written: bool = False

    @property
    def carried(self) -> tuple[CarryRoad, ...]:
        """Las pistas que se traen, en el orden de la cadena (la pista antes que su ramal)."""
        return tuple(item for item in self.roads if item.status == CARRY)

    @property
    def skipped(self) -> tuple[CarryRoad, ...]:
        """Las pistas de la cadena que no se traen (:data:`TAKEN` o :data:`DEPENDENT`)."""
        return tuple(item for item in self.roads if item.status != CARRY)

    @property
    def parameters(self) -> int:
        """Cuántas filas de parámetros se escriben (o se escribieron)."""
        return sum(item.parameters for item in self.carried)


@dataclass(frozen=True, slots=True)
class Cause:
    """Por qué una pista traída quedó sin calcular: el ``code`` del error o del aviso y su texto en español (``es``) y en inglés (``en``), con el objeto, el campo y el valor que dio quien lo rechazó."""

    code: str
    es: str
    en: str

    def text(self, language: str = "es") -> str:
        """El texto de la causa en ``language`` (``"es"`` o ``"en"``)."""
        return self.en if language == "en" else self.es

    @classmethod
    def of(cls, error: GeoblenderError) -> Cause:
        """La causa que dice un error de Geoblender: el de ``design`` en los dos idiomas; el de otro paquete, su mensaje (en español)."""
        if isinstance(error, DesignError):
            return cls(error.code, error.text_in("es"), error.text_in("en"))
        return cls(str(getattr(error, "code", type(error).__name__)), str(error), str(error))

    @classmethod
    def of_notice(cls, notice: Notice) -> Cause:
        """La causa que dice un aviso del catálogo de ``design``."""
        return cls(notice.code, notice.text("es"), notice.text("en"))


@dataclass(frozen=True, slots=True)
class RoadResult:
    """Lo que pasó con una pista traída al calcularla: su código (``code``) y nombre (``name``) nuevos, si quedó creada (``created``) o **sin calcular** y, entonces, su ``cause``."""

    code: str
    name: str
    created: bool
    cause: Cause | None = None


@dataclass(slots=True, eq=False)
class CarryReport:
    """El informe de :func:`carry_calculate_steps` en la versión ``version``, **que quien llama conserva** (lo va llenando el generador, así que se puede leer también si lo cierra con Esc): lo que pasó con
    cada pista (``roads``, en el orden en que se calcularon o se saltaron), las pistas traídas que se esperaban (``expected``: sus códigos), si se **canceló** (``cancelled``) y lo que hizo al terminar la
    cadena de las entidades (``chain``: un :class:`~.entity_store.EntityChain`; ``None`` si no se puso al día)."""

    version: str
    roads: list[RoadResult] = field(default_factory=list)
    expected: tuple[str, ...] = ()
    cancelled: bool = False
    chain: Any = None

    @property
    def created(self) -> tuple[RoadResult, ...]:
        """Las pistas que quedaron calculadas y creadas."""
        return tuple(item for item in self.roads if item.created)

    @property
    def uncalculated(self) -> tuple[RoadResult, ...]:
        """Las que quedaron sin calcular **con su causa** (no las que se quedaron sin calcular por cancelar: esas están en :attr:`pending`)."""
        return tuple(item for item in self.roads if not item.created)

    @property
    def pending(self) -> tuple[str, ...]:
        """Los códigos de las pistas traídas que **no** están creadas (no cabían, dependían de una que no cabía o se canceló antes de calcularlas)."""
        done = {item.code for item in self.roads if item.created}
        return tuple(code for code in self.expected if code not in done)


# --- La cadena de pistas de una superficie ------------------------------------------------------------------------------------------------------


def _chain(records: Sequence[EntityRecord], source: str) -> tuple[EntityRecord, ...]:
    """La pista viva que parte de la superficie ``source`` y, una tras otra, las pistas que parten de la superficie de la anterior (sus ramales); termina en la primera entidad que no es una pista. Sin
    ninguna que parta de ella, vacía. ``DesignError`` ``des.entity_start_taken`` si dos parten de la misma superficie (``entities.chain_of``)."""
    wanted = (source or "").strip()
    if not wanted:
        return ()
    heads = [item for item in records if item.state is not EntityState.DISCARDED and (item.start or "").strip() == wanted]
    if not heads or heads[0].kind != EntityKind.ROAD:
        return ()
    found: list[EntityRecord] = []
    for item in entities.chain_of(records, heads[0].code):
        if item.kind != EntityKind.ROAD:
            break
        found.append(item)
    return tuple(found)


def candidates(project: StoreProject, version: Version | str, source_surface: str) -> tuple[RoadCandidate, ...]:
    """Las pistas de la versión ``version`` (``Version``, uid o código) que parten de la superficie ``source_surface`` y sus ramales (:func:`_chain`), por el orden de la cadena. Solo lee; vacía si ninguna
    parte de ella. ``VersionError`` (``core.version_unknown``) si la versión no existe."""
    with project.read() as conn:
        found = _version(conn, version)
        listed = entities.registry(project, found.uid, conn=conn)
        return tuple(RoadCandidate(item.code, item.name, EntityState(item.state)) for item in _chain(listed.records, source_surface))


def _version(conn: sqlite3.Connection, version: Version | str) -> Version:
    wanted = version.uid if isinstance(version, Version) else version
    found = versions_read.version(conn, wanted)
    if found is None:
        raise VersionError("core.version_unknown", field="versión", value=wanted, version=wanted)
    return found


# --- Preparar y escribir las definiciones -------------------------------------------------------------------------------------------------------


def _carried_surface(ref: str | None, source: str, target: str, new: dict[str, str]) -> str | None:
    """La superficie ``ref`` (la partida o el apoyo de una pista de origen) como vale en la copia: la superficie de origen pasa a ser la siguiente, ``entity:<código>`` de una pista que se trae pasa a su
    código nuevo y lo demás (una superficie del proyecto, la de una entidad que no se trae: sigue en la versión) se conserva."""
    if ref is None or not ref.strip():
        return None
    code = entities.ref_code(ref)
    if code is not None:
        return entities.surface_ref(new[code]) if code in new else ref
    return target if ref.strip() == source.strip() else ref


def _carried_point(ref: str | None, new: dict[str, str]) -> str | None:
    """El origen o el destino ``ref`` de una pista de origen como vale en la copia: la referencia a una pista que se trae (``RDW-001@100,5``, ``entity:RDW-001``) pasa a su código nuevo (la abscisa se
    queda escrita como estaba); lo demás (el nombre de un punto de la capa, una entidad que sigue en la versión) se conserva."""
    if ref is None or not ref.strip():
        return None
    code = entities.refers_to(ref)
    return entities.with_code(ref, new[code]) if code is not None and code in new else ref


def _surface_exists(conn: sqlite3.Connection, version: Version, name: str) -> bool:
    """Si la superficie ``name`` es un dato vivo de la versión o del proyecto."""
    return dataset_registry.get(conn, name, version_uid=version.uid) is not None or dataset_registry.get(conn, name) is not None


def _carried_name(name: str, label: str | None, source_label: str | None, names: set[str], data: set[str]) -> str:
    """El nombre de la pista traída de la que se llama ``name``: **el nombre base con ``label`` entre paréntesis** («Pista (Año 2)»). Si ``source_label`` (lo que puso entre paréntesis la vez anterior: el periodo de
    que parte) es el final de ``name``, se quita antes, para que traerla otra vez **no acumule los sufijos** («Pista (Año 3)», no «Pista (Año 2) (Año 3)»; H3-N5). Si el nombre ya está ocupado (por otra entidad o por
    su dato de superficie, que es el mismo nombre en ASCII: la regla de ``_identify``), lleva un número («Pista (Año 3) 2»). Lo apunta entre los ocupados."""
    base = name
    ending = f" ({source_label})" if source_label else ""
    if ending and name.endswith(ending) and len(name) > len(ending):
        base = name[:-len(ending)]
    surface = provenance.ENTITY_SURFACE_GRID

    def taken(text: str) -> bool:
        return text in names or provenance.dataset_name(surface, text) in data

    candidate = f"{base} ({label or _COPY})"
    number = 1
    while taken(candidate):
        number += 1
        candidate = f"{base} ({label or _COPY}) {number}"
    names.add(candidate)
    data.add(provenance.dataset_name(surface, candidate))
    return candidate


def _build(project: StoreProject, conn: sqlite3.Connection, found: Version, source: str, target: str, wanted: Iterable[str] | None, label: str | None,
           names_of: Mapping[str, str], source_label: str | None = None) -> tuple[Carry, list[Any], list[EntityRecord]]:
    """Lo que :func:`plan_carry` y :func:`carry_roads` comparten, solo leyendo con ``conn``: la :class:`Carry`, las filas de parámetros que se escribirían (``entity_store._BringRow``) y las pistas de
    origen que se traen, en su orden."""
    shown_source, shown_target = names_of.get(source, source), names_of.get(target, target)
    if source.strip() == target.strip():
        raise DesignError("des.carry_same_surface", obj=f"Versión {found.code}", field="superficie siguiente", value=shown_target, surface=shown_target)
    if not _surface_exists(conn, found, target):
        raise DesignError("des.carry_target_missing", obj=f"Versión {found.code}", field="superficie siguiente", value=shown_target, surface=shown_target, version=found.code)
    listed = entities.registry(project, found.uid, conn=conn)
    chain = _chain(listed.records, source)
    if not chain:
        if wanted is not None and any(True for _ in wanted):
            raise DesignError("des.carry_unknown_road", obj=f"Versión {found.code}", field="pista", value=next(iter(wanted)), entity=next(iter(wanted)), surface=shown_source, version=found.code)
        return Carry(found.code, source, target, (), (Notice("des.carry_nothing", {"surface": shown_source, "version": found.code}),)), [], []
    notices: list[Notice] = []
    chosen = list(chain)
    if wanted is not None:
        asked = list(dict.fromkeys(wanted))
        last = -1
        wanted_codes: set[str] = set()
        for ref in asked:
            known = next((item for item in chain if item.code == ref.strip()), None) or next((item for item in chain if item.name == ref.strip()), None)
            if known is None:
                raise DesignError("des.carry_unknown_road", obj=f"Versión {found.code}", field="pista", value=ref, entity=ref, surface=shown_source, version=found.code)
            last = max(last, chain.index(known))
            wanted_codes.add(known.code)
        chosen = list(chain[:last + 1])  # la cadena no se rompe: un ramal parte de la pista anterior
        for position, item in enumerate(chosen):
            if item.code not in wanted_codes:
                after = next(other for other in chosen[position + 1:] if other.code in wanted_codes)
                notices.append(Notice("des.carry_with_predecessor", {"name": item.name, "other": after.name}))
    occupied = entities.start_conflict(listed.records, target)
    roads: list[CarryRoad] = []
    if occupied is not None:  # de cada superficie parte una sola entidad: ni esa pista ni lo que parte de ella
        head, *rest = chosen
        roads.append(CarryRoad(head.code, head.name, TAKEN, other=occupied.name))
        notices.append(Notice("des.carry_start_taken", {"name": head.name, "surface": shown_target, "other": occupied.name, "version": found.code}))
        previous = head
        for item in rest:
            roads.append(CarryRoad(item.code, item.name, DEPENDENT, other=previous.name))
            notices.append(Notice("des.carry_depends_on_skipped", {"name": item.name, "other": previous.name}))
            previous = item
        return Carry(found.code, source, target, tuple(roads), tuple(notices)), [], []
    taken_codes = [entry.record.code for entry in listed]
    new = entity_store._new_codes([listed.get(item.code) for item in chosen], taken_codes)  # type: ignore[misc]
    names = {entry.record.name for entry in listed}
    data = {provenance.dataset_name(provenance.ENTITY_SURFACE_GRID, name) for name in names}
    store = ParameterStore(project)
    revision = entity_store._revision_label(conn, found)
    records = list(listed.records)
    rows: list[Any] = []
    brought: list[CarryRoad] = []
    lost: list[Notice] = []
    for record in chosen:
        fresh = new[record.code]
        name = _carried_name(record.name, label, source_label, names, data)
        start = _carried_surface(record.start, source, target, new)
        support = _carried_surface(record.support, source, target, new)
        pointed: dict[str, str | None] = {}
        for param in (RoadParam.ORIGIN, RoadParam.DESTINATION):
            original = store.get(entity_key(record.code, param), version=found.uid, conn=conn)
            if original is not None and original.value is not None:
                pointed[param] = _carried_point(str(original.value), new)
        declared = store.get(entity_key(record.code, PlatformParam.SUPPORTS), version=found.uid, conn=conn)
        supports, lost_supports = entity_store._brought_supports(None if declared is None or declared.value is None else str(declared.value), new)
        made = entity_store._entity_rows(
            store, conn, found, record, fresh, f"{record.code} «{record.name}» ({revision}) sobre «{target}»",
            {PlatformParam.NAME: name, PlatformParam.START: start, PlatformParam.SUPPORT: support, PlatformParam.SUPPORTS: supports, **pointed}, brought=_BROUGHT, follow=_FOLLOW)
        rows.extend(made)
        records.append(EntityRecord(fresh, name, record.kind, start, support))
        brought.append(CarryRoad(record.code, record.name, CARRY, fresh, name, start, len(made)))
        if lost_supports:
            lost.append(Notice("des.entity_bring_supports_lost", {"name": name, "entities": ", ".join(f"«{part}»" for part in lost_supports)}))
    entities.check_chain(records)  # la cadena de la versión sigue siendo válida: si no, no se escribe nada
    done = Notice("des.carry_done", {"count": len(brought), "source": shown_source, "target": shown_target, "version": found.code})
    return Carry(found.code, source, target, tuple(brought), (done, *notices, *lost)), rows, list(chosen)


def plan_carry(project: StoreProject, version: Version | str, source_surface: str, target_surface: str, *, codes: Iterable[str] | None = None, label: str | None = None,
               surface_names: Mapping[str, str] | None = None, source_label: str | None = None) -> Carry:
    """Lo que traería :func:`carry_roads` **sin escribir nada** (UI-18: lo que escribe, se enseña antes): las pistas, sus códigos y nombres nuevos y su partida, lo que no se trae y por qué. Los mismos rechazos
    que :func:`carry_roads`."""
    wanted = None if codes is None else ((codes,) if isinstance(codes, str) else tuple(codes))
    found = require_version(project, version.uid if isinstance(version, Version) else version, provenance.ROAD)
    with project.read() as conn:
        built, _rows, _chosen = _build(project, conn, found, source_surface, target_surface, wanted, label, surface_names or {}, source_label)
    return built


def carry_roads(project: StoreProject, version: Version | str, source_surface: str, target_surface: str, *, codes: Iterable[str] | None = None, label: str | None = None,
                surface_names: Mapping[str, str] | None = None, source_label: str | None = None) -> Carry:
    """**Trae a la superficie ``target_surface`` las pistas que parten de ``source_surface``** en la versión editable ``version`` (``Version``, uid o código): las **definiciones**, sin calcular (véase el
    módulo), en **una** transacción. ``codes``: las pistas que se piden, por su código o su nombre (por defecto, toda la cadena: la pista y sus ramales; pedir un ramal trae también las pistas de las que
    parte). ``label``: lo que se pone entre paréntesis tras el nombre de cada una («Año 2»); ``source_label``: lo que ya llevaban entre paréntesis las de origen (el nombre del periodo de que parten), que se quita antes para que el sufijo
    no se acumule («Pista (Año 3)», no «Pista (Año 2) (Año 3)»). ``surface_names``: cómo se **dice** cada superficie en los avisos y rechazos (su
    nombre de dato → el que lee la persona: nunca una clave interna, UI-08; sin él, el nombre del dato). Nada se escribe si no hay nada que traer. Rechazos, sin escribir nada: los de
    :func:`~.store.require_version`, ``des.carry_same_surface``, ``des.carry_target_missing`` y ``des.carry_unknown_road``."""
    wanted = None if codes is None else ((codes,) if isinstance(codes, str) else tuple(codes))
    found = require_version(project, version.uid if isinstance(version, Version) else version, provenance.ROAD)
    store = ParameterStore(project)
    with project.write_transaction() as conn:
        built, rows, chosen = _build(project, conn, found, source_surface, target_surface, wanted, label, surface_names or {}, source_label)
        if not built.carried:
            return built
        for row in rows:
            kind = ParamKind.ADOPTADO if row.record.kind is ParamKind.CALCULADO else row.record.kind
            store.create(conn, row.key, row.value, kind=kind, source=row.record.source, source_kind=row.record.source_kind,  # type: ignore[arg-type]
                         decided_by=row.record.decided_by, decided_at=row.record.decided_at, reason=row.reason, version=found.uid)
        for item in built.carried:  # la fila del proyecto del nombre de la pista, que pide «Cambiar parámetro…» para renombrarla (spec 017, T29c)
            store.ensure_default(conn, entity_key(str(item.code), PlatformParam.NAME), geoblender_version=project.session.geoblender_version)
    return Carry(built.version, built.source, built.target, built.roads, built.notices, written=True)


# --- Calcularlas --------------------------------------------------------------------------------------------------------------------------------


def road_calculator(project: StoreProject, version: str, code: str, *, decided_by: str | None = None, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, None]:
    """**Calcula y crea** la pista sin calcular ``code`` de la versión ``version`` (uid o código) como «Calcular» y «Crear» de la 017, por pasos de ``budget_s`` como mucho: la petición de lo que ya tiene la
    versión (:func:`~.road_store.entity_road_request`), ``steps.road_run`` con su ``code`` y, sin confirmaciones que pida (la pendiente media por encima de pm y la calzada fuera de su rasante exigen la
    confirmación **expresa** de una persona: ``des.road_mean_unconfirmed`` y ``des.road_carriageway_unconfirmed``, sin crear nada), ``Calculation.create_steps``. Los rechazos de la 017 salen **al avanzar**,
    antes de escribir nada. Cerrar los pasos, o un fallo, no dejan nada de esta pista (el cálculo se descarta)."""
    request = road_store.entity_road_request(project, version, code)
    calculation = None
    try:
        for step in steps.road_run(project, request, version=version, code=code, budget_s=budget_s):
            if step.result is not None:
                calculation = step.result
            else:
                yield step
        assert calculation is not None
        calculation.ensure_road_creatable()  # sin la confirmación expresa, no se crea (y no se cierra el cálculo: lo cierra el finally)
        yield from calculation.create_steps(decided_by=decided_by, budget_s=budget_s)
    finally:
        if calculation is not None:
            calculation.discard()  # no hace nada si ya se creó


RoadCalculator = Callable[..., Iterator[Progress]]


def _tail(work: Iterator[Progress], low: int, high: int, total: int, message: str) -> Generator[Progress, None, Any]:
    """Los pasos de lo que sigue a las pistas (``work``: el último con su ``result``) en el tramo ``low`` a ``high`` del avance; devuelve el resultado. No retrocede."""
    shown = low
    with closing(work):  # type: ignore[type-var]
        for step in work:
            if step.result is not None:
                return step.result
            fraction = min(max(step.done / step.total, 0.0), 1.0) if step.total else 0.0
            shown = max(shown, low + int((high - low) * fraction))
            yield Progress(_PHASE, shown, total, message)
    return None


def carry_calculate_steps(project: StoreProject, carried: Carry, *, decided_by: str | None = None, budget_s: float = STEP_BUDGET_S, calculator: RoadCalculator | None = None, chain: bool = True,
                          report: CarryReport | None = None) -> Generator[Progress, None, None]:
    """**Calcula las pistas traídas** de ``carried`` (:func:`carry_roads`) **en orden de dependencia** (la pista y después su ramal) por pasos de ``budget_s`` como mucho, con el avance (``Progress``: ``done`` de
    ``total``, que no retrocede) y Esc; el último ``Progress`` lleva el :class:`CarryReport` en su ``result``. ``calculator``: lo que calcula y crea cada una (por defecto, :func:`road_calculator`, la de la
    017; recibe ``project``, la versión y el código y ``decided_by`` y ``budget_s`` por nombre, y es un generador de ``Progress``). ``chain``: si, con alguna creada, pone al día lo que sigue a toda orden de
    entidades (:func:`~.entity_store.after_entity_change`: la capa de entidades y la de ejes). ``report``: el informe que se llena **a medida que se avanza** (si no se da, uno nuevo): así quien cierra
    los pasos con Esc lo conserva y puede decir qué quedó hecho.

    Un rechazo de Geoblender de una pista (la 017: no cabe, falta un dato, pide confirmar) **no** impide las demás: queda sin calcular con su causa (:class:`Cause`), y también lo que parte de ella
    (``des.carry_parent_uncalculated``: la causa, «de cuya superficie parte, no se pudo calcular»). Cualquier otro error sube. Cerrar los pasos deja completas las ya calculadas y sin calcular las demás (``report.cancelled``)."""
    report = report if report is not None else CarryReport(carried.version)
    calculate: RoadCalculator = calculator if calculator is not None else road_calculator
    roads = carried.carried
    report.expected = tuple(str(item.code) for item in roads)
    total = _PER_ROAD * (len(roads) + _CHAIN_SHARE)
    failed: dict[str, str] = {}
    previous: CarryRoad | None = None
    try:
        for index, road in enumerate(roads):
            code, name = str(road.code), str(road.name)
            base = _PER_ROAD * index
            if previous is not None and str(previous.code) in failed:  # parte de la superficie de la que no se calculó
                cause = Cause.of_notice(Notice("des.carry_parent_uncalculated", {"other": failed[str(previous.code)]}))
                report.roads.append(RoadResult(code, name, False, cause))
                failed[code] = name
                previous = road
                continue
            yield Progress(_PHASE, base, total, f"Calculando la pista «{name}»…")
            work = calculate(project, carried.version, code, decided_by=decided_by, budget_s=budget_s)
            shown = base
            try:
                with closing(work):  # type: ignore[type-var]
                    for step in work:
                        fraction = min(max(step.done / step.total, 0.0), 1.0) if step.total else 0.0
                        shown = max(shown, base + min(_PER_ROAD - 1, int(_PER_ROAD * fraction)))
                        yield Progress(_PHASE, shown, total, f"Calculando la pista «{name}»: {step.message}")
            except GeoblenderError as error:  # no cabe: queda sin calcular con su causa y lo que parte de ella, y se sigue
                LOGGER.info("La pista traída «%s» (%s) queda sin calcular: %s", name, code, error)
                report.roads.append(RoadResult(code, name, False, Cause.of(error)))
                failed[code] = name
            else:
                report.roads.append(RoadResult(code, name, True))
            previous = road
        if chain and report.created:
            report.chain = yield from _tail(entity_store.after_entity_change(project, carried.version, budget_s=budget_s), _PER_ROAD * len(roads), total, total,
                                            "Poniendo al día las capas de entidades y de pistas…")
    except GeneratorExit:  # Esc: lo calculado queda, el resto, sin calcular
        report.cancelled = True
        raise
    yield Progress(_DONE_PHASE, total, total, f"{len(report.created)} de {len(roads)} pistas calculadas sobre «{carried.target}»", result=report)


# --- Las rampas por guía de un avance (spec 032, T21; RF-032-22; RF-022-31 con la DIFF-022j) ------------------------------------------------------


class RampSlot(Protocol):
    """Las rampas por guía de un frente en el avance de partida y adónde se traen (lo da ``reserves.advance_carry.FrontRamps``): el código y el nombre del frente, el avance de partida
    para una persona (``place``), los códigos de sus rampas en él (``codes``), la clave que las nombra (``source_key``), la del mismo frente en el avance siguiente (``key``) y las rampas
    que ese ya tiene (``held``)."""

    @property
    def front(self) -> str: ...

    @property
    def front_name(self) -> str: ...

    @property
    def place(self) -> str: ...

    @property
    def codes(self) -> tuple[str, ...]: ...

    @property
    def source_key(self) -> str: ...

    @property
    def key(self) -> str: ...

    @property
    def held(self) -> tuple[str, ...]: ...


class GuideMove(Protocol):
    """Lo que lleva la guía copiada de una rampa traída a la cara del avance siguiente (spec 032, T33): con el código del frente, el de la rampa en el avance de partida y los
    vértices de su guía tal como están (absolutos, ``(k, 2)``), su ``design.pit_guide_front.CarriedGuide`` (``points``, ``shifts``, ``moved``)."""

    def __call__(self, front: str, code: str, line: np.ndarray) -> Any: ...


@dataclass(frozen=True, slots=True)
class RampCandidate:
    """Una rampa por guía del avance de partida: su ``code``, su ``name`` y su frente (``front``, ``front_name``)."""

    code: str
    name: str
    front: str
    front_name: str


@dataclass(frozen=True, slots=True)
class CarryRamp:
    """Una rampa que se trae: su código y nombre en origen (``source_code``, ``source_name``), su frente (``front``, ``front_name``), su código (``code``) y nombre (``name``) nuevos, la clave
    del avance siguiente a la que se añade (``key``), cuántos valores se copian (``parameters``) y el dato de la capa nueva con la copia de su guía (``guide``)."""

    source_code: str
    source_name: str
    front: str
    front_name: str
    code: str
    name: str
    key: str
    parameters: int = 0
    guide: str | None = None


@dataclass(frozen=True, slots=True)
class RampCarry:
    """Lo que trae (o traería, ``written`` ``False``) :func:`carry_ramps` en la versión ``version`` (su código): las rampas en su orden (``ramps``), los avisos (``notices``) y, si se
    escribió, la operación ``des.edit_pit_ramps`` que lo registró (``operation_uid``)."""

    version: str
    ramps: tuple[CarryRamp, ...]
    notices: tuple[Notice, ...]
    written: bool = False
    operation_uid: str | None = None


@dataclass(frozen=True, slots=True)
class _RampRow:
    """Un valor de la rampa nueva: su clave, la fila de la original (su tipo, su origen, su decisor y su fecha), su valor, su motivo y su ámbito (``version``: el uid, o ``None``, el proyecto)."""

    key: str
    record: Any
    value: object
    reason: str
    version: str | None


def ramp_candidates(project: StoreProject, slots: Sequence[RampSlot]) -> tuple[RampCandidate, ...]:
    """Las rampas por guía de ``slots`` (por frente, en su orden), con su nombre (el código, si no es una definición de rampa del proyecto: lo rechaza :func:`carry_ramps`). Solo lee."""
    if not slots:
        return ()
    with project.read() as conn:
        names = pit_ramp_def.ramp_names(conn)
    return tuple(RampCandidate(code, names.get(code, code), slot.front, slot.front_name) for slot in slots for code in slot.codes)


def _ramp_name(name: str, label: str | None, source_label: str | None, taken: set[str]) -> str:
    """El nombre de la rampa traída de la que se llama ``name``: el nombre base con ``label`` entre paréntesis («Rampa oeste (A2)»), sin el ``source_label`` que ya llevaba (traída otra vez no
    acumula los sufijos) y, si ya lo lleva otra rampa (sin distinguir mayúsculas), con un número. Lo apunta entre los ocupados (``taken``, en minúsculas)."""
    base = name
    ending = f" ({source_label})" if source_label else ""
    if ending and name.endswith(ending) and len(name) > len(ending):
        base = name[:-len(ending)]
    candidate = f"{base} ({label or _COPY})"
    number = 1
    while candidate.casefold() in taken:
        number += 1
        candidate = f"{base} ({label or _COPY}) {number}"
    taken.add(candidate.casefold())
    return candidate


def _ramp_record(store: ParameterStore, conn: sqlite3.Connection, key: str, version: Version) -> tuple[Any, str | None]:
    """La fila de ``key`` que vale en ``version`` y su ámbito: la propia de la versión o, si no tiene, la del proyecto (``None``)."""
    found = store.get(key, version=version.uid, conn=conn)
    if found is not None:
        return found, version.uid
    return store.get(key, conn=conn), None


@dataclass(frozen=True, slots=True)
class _GuideCopy:
    """La copia de la guía de una rampa traída: el nombre de su capa nueva y de su línea (``name``), el de su dato (``dataset``) y la capa de una línea (``layer``)."""

    name: str
    dataset: str
    layer: FeatureLayer


def _guide_line(project: StoreProject, layers: dict[str, FeatureLayer], ramp: str, code: str, layer_name: str, feature: str) -> np.ndarray:
    """Los vértices **tal como están en su capa** (absolutos, ``(k, 2)``; sin quitar los repetidos, para que las revueltas sigan en sus números) de la línea ``feature`` de la capa
    ``layer_name``, la guía de la rampa ``ramp`` (código ``code``). Los rechazos de la guía de la 032 (``des.pit_guide_layer_unknown``, ``_not_lines``, ``_feature_unknown``…). Solo lee."""
    if layer_name not in layers:
        try:
            found = load_features(project, layer_name)
        except (GisError, ValueError):
            found = None
        if not isinstance(found, FeatureLayer):
            raise DesignError("des.pit_guide_layer_unknown", obj=f"Rampa «{ramp}»", field=pitramp_key(code, PitRampParam.GUIDE), value=layer_name, profile=ramp, layer=layer_name)
        layers[layer_name] = found
    layer = layers[layer_name]
    reject = pit_guide._Rejector(ramp, code, layer_name, feature)  # noqa: SLF001  (los rechazos de la guía, los mismos de la 032)
    index, _points, _numbers = pit_guide._line(layer, feature, reject)  # noqa: SLF001
    return np.array(np.asarray(layer.parts[index][0], dtype=np.float64).reshape(-1, 2), dtype=np.float64)


def _guide_name(name: str, taken: set[str]) -> tuple[str, str]:
    """El nombre de la capa de la guía copiada de la rampa ``name`` («GUÍA Rampa oeste (A2)», como la que se dibuja en la vista) y el de su dato; con un número si el dato ya está (``taken``)."""
    base = f"{_GUIDE_PREFIX} {name}"
    candidate, number = base, 1
    while gis_dataset_name(FEATURES, candidate) in taken:
        number += 1
        candidate = f"{base} {number}"
    dataset = gis_dataset_name(FEATURES, candidate)
    taken.add(dataset)
    return candidate, dataset


def _build_ramps(project: StoreProject, conn: sqlite3.Connection, store: ParameterStore, found: Version, slots: Sequence[RampSlot], wanted: Sequence[str] | None,
                 label: str | None, source_label: str | None, move: GuideMove | None = None) -> tuple[RampCarry, list[_RampRow], dict[str, str], list[_GuideCopy]]:
    """Lo que :func:`plan_ramp_carry` y :func:`carry_ramps` comparten, solo leyendo: la :class:`RampCarry`, los valores que se escribirían, el valor nuevo de cada clave del avance siguiente
    que cambia y la copia de cada guía (con ``move``, llevada a la cara del avance siguiente, spec 032, T33)."""
    names = pit_ramp_def.ramp_names(conn)
    listed = [(slot, code) for slot in slots for code in slot.codes]
    chosen = listed
    if wanted is not None:
        picked: set[tuple[str, str]] = set()
        for ref in dict.fromkeys(wanted):
            match = next(((slot.front, code) for slot, code in listed if code == ref.strip()), None) or next(
                ((slot.front, code) for slot, code in listed if names.get(code) == ref.strip()), None)
            if match is None:
                raise DesignError("des.carry_unknown_ramp", obj=f"Versión {found.code}", field="rampa", value=ref, ramp=ref, period=source_label or "—", version=found.code)
            picked.add(match)
        chosen = [(slot, code) for slot, code in listed if (slot.front, code) in picked]
    rows: list[_RampRow] = []
    guides: list[_GuideCopy] = []
    if not chosen:
        return RampCarry(found.code, (), ()), rows, {}, guides
    taken_names = {name.casefold() for name in names.values()}
    taken_codes = set(names)
    taken_layers = {record.name for record in list_gis_datasets(project)}
    layers: dict[str, FeatureLayer] = {}
    revision = entity_store._revision_label(conn, found)
    added: dict[str, list[str]] = {}
    ramps: list[CarryRamp] = []
    notices: list[Notice] = []
    for slot, code in chosen:
        if code not in names:
            raise DesignError("des.pit_guide_advance_ramp_unknown", obj=slot.place, field=slot.source_key, value=code, place=slot.place, ramps=", ".join(names.values()) or "—")
        kind, _scope = _ramp_record(store, conn, pitramp_key(code, PitRampParam.TYPE), found)
        if kind is None or kind.value != PIT_RAMP_GUIDE:
            raise DesignError("des.pit_guide_advance_ramp_type", obj=slot.place, field=slot.source_key, value=code, place=slot.place, ramp=names[code])
        name = _ramp_name(names[code], label, source_label, taken_names)
        fresh = pit_ramp_def.ramp_code(name, taken_codes)
        taken_codes.add(fresh)
        why = f"Copiada de la rampa {code} «{names[code]}» ({revision}) al avance siguiente{f' «{label}»' if label else ''} con «Traer las pistas al avance siguiente…»"
        made = 0
        copied: str | None = None
        for param in PitRampParam:
            record, scope = _ramp_record(store, conn, pitramp_key(code, param), found)
            if record is None or record.value is None:
                continue
            value: object = record.value
            reason = why
            if param is PitRampParam.GUIDE:  # la guía, copiada en una capa suya: se mueve sin tocar la de la original
                ref = json.loads(str(record.value))
                layer_name, feature = str(ref["layer"]), str(ref["feature"])
                line = _guide_line(project, layers, names[code], code, layer_name, feature)
                moved = ""
                if move is not None:  # llevada a la cara del avance siguiente (spec 032, T33)
                    carried = move(slot.front, code, line)
                    if carried.moved:
                        line = np.array(carried.points, dtype=np.float64)
                        low, high = float(np.min(carried.shifts)), float(np.max(carried.shifts))
                        notices.append(Notice("des.carry_guide_moved", {"ramp": name, "low": low, "high": high, "source": source_label or "—", "target": label or "—"}))
                        moved = f", con cada vértice movido hacia la roca entre {low:.3f} y {high:.3f} m (la distancia entre las caras generales del frente en los dos avances a la cota de su rasante)"
                    else:
                        notices.append(Notice("des.carry_guide_kept", {"ramp": name, "target": label or "—"}))
                        moved = ", tal como está (sin las caras del avance siguiente a la cota de la rampa)"
                switchbacks, _where = _ramp_record(store, conn, pitramp_key(code, PitRampParam.SWITCHBACKS), found)
                vertices = () if switchbacks is None or switchbacks.value is None else tuple(json.loads(str(switchbacks.value)).get("vertices", ()))
                shown, dataset = _guide_name(name, taken_layers)
                copied = dataset
                guides.append(_GuideCopy(shown, dataset, drawn_layer(shown, line, vertices)))
                value = check_pitramp_value(name, fresh, PitRampParam.GUIDE, {"layer": dataset, "feature": shown})
                reason = f"{why}; su guía es copia de la línea «{feature}» de la capa «{layer_name}» en la capa nueva «{dataset}»{moved}"
            if record.kind is ParamKind.CALCULADO:
                reason += "; era CALCULADO: se copia su valor, no la cifra"
            rows.append(_RampRow(pitramp_key(fresh, param), record, value, reason, scope))
            made += 1
        added.setdefault(slot.key, list(slot.held)).append(fresh)
        ramps.append(CarryRamp(code, names[code], slot.front, slot.front_name, fresh, name, slot.key, made, copied))
    keys = {key: ", ".join(dict.fromkeys(codes)) for key, codes in added.items()}
    done = Notice("des.carry_ramps_done", {"count": len(ramps), "source": source_label or "—", "target": label or "—", "version": found.code})
    return RampCarry(found.code, tuple(ramps), (done, *notices)), rows, keys, guides


def plan_ramp_carry(project: StoreProject, version: Version | str, slots: Sequence[RampSlot], *, codes: Iterable[str] | None = None, label: str | None = None,
                    source_label: str | None = None) -> RampCarry:
    """Lo que traería :func:`carry_ramps` **sin escribir nada** (UI-18): las rampas nuevas con su código, su nombre y la clave del avance siguiente. Los mismos rechazos."""
    wanted = None if codes is None else ((codes,) if isinstance(codes, str) else tuple(codes))
    found = require_version(project, version.uid if isinstance(version, Version) else version, pit_ramp_def.EDIT_PIT_RAMPS)
    with project.read() as conn:
        built, _rows, _keys, _guides = _build_ramps(project, conn, ParameterStore(project), found, slots, wanted, label, source_label)
    return built


def carry_ramps(project: StoreProject, version: Version | str, slots: Sequence[RampSlot], *, codes: Iterable[str] | None = None, label: str | None = None,
                source_label: str | None = None, decided_by: str | None = None, move: GuideMove | None = None) -> RampCarry:
    """**Trae al avance siguiente las rampas por guía** de ``slots`` en la versión editable ``version`` (véase el módulo), en **una** transacción de la operación ``des.edit_pit_ramps``.
    ``codes``: las rampas que se piden, por su código o su nombre (por defecto, todas; vacío, ninguna); ``label``: el avance siguiente, entre paréntesis tras el nombre de cada una;
    ``source_label``: el avance de partida, que se quita antes si ya lo llevaba; ``decided_by``: quien decide añadirlas al avance siguiente (por defecto, la persona de la sesión); ``move``
    (spec 032, T33; :class:`GuideMove`, lo da ``reserves.advance_carry_guide.guide_mover``): lleva la guía copiada de cada una a la cara del avance siguiente (sin él, se copia como está),
    con el aviso ``des.carry_guide_moved`` o ``des.carry_guide_kept``. Nada se escribe si no hay nada que traer. Lo que falla al escribir lo deshace todo y deja la operación fallida."""
    wanted = None if codes is None else ((codes,) if isinstance(codes, str) else tuple(codes))
    found = require_version(project, version.uid if isinstance(version, Version) else version, pit_ramp_def.EDIT_PIT_RAMPS)
    store = ParameterStore(project)
    with project.read() as conn:
        built, rows, keys, guides = _build_ramps(project, conn, store, found, slots, wanted, label, source_label, move)
    if not built.ramps:
        return built
    who = (decided_by or "").strip() or str(project.session.user_host)
    settings = {"created": [[item.code, item.name] for item in built.ramps], "renamed": [], "completed": [], "version": found.code,
                "copied": {item.code: item.source_code for item in built.ramps}, "guides": [item.dataset for item in guides], "advance": label}
    handle = begin_operation(project, pit_ramp_def.EDIT_PIT_RAMPS, settings=settings, executor="blender")  # type: ignore[arg-type]
    with ResultWriter(project, handle) as out:  # un fallo deja la operación fallida y nada escrito
        for guide in guides:
            out.drawn_features(guide.name, guide.layer)
        out.install()
        with project.write_transaction() as conn:
            specs = out.write(conn)
            pit_ramp_def.create_table(conn)
            for item in built.ramps:
                conn.execute(f"INSERT INTO {pit_ramp_def.TABLE} (uid, code, name, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
                             (uuid.uuid4().hex, item.code, item.name, project.session.user_host, handle.started_at))
            coded_check_names(pit_ramp_def.ramp_names(conn).items(), "des.pit_ramp_name_repeated", "definiciones de rampa")  # nombres únicos (RF-018-04)
            for row in rows:
                kind = ParamKind.ADOPTADO if row.record.kind is ParamKind.CALCULADO else row.record.kind
                store.create(conn, row.key, row.value, kind=kind, source=row.record.source, source_kind=row.record.source_kind, decided_by=row.record.decided_by,  # type: ignore[arg-type]
                             decided_at=row.record.decided_at, reason=row.reason, version=row.version)
            source = f"«Traer las pistas al avance siguiente…» desde el avance «{source_label or '—'}»"
            for key, value in keys.items():
                reason = f"Rampas por guía traídas del avance «{source_label or '—'}»: " + ", ".join(item.code for item in built.ramps if item.key == key)
                if store.get(key, version=found.uid, conn=conn) is None:
                    store.create(conn, key, value, kind=ParamKind.ADOPTADO, source=source, source_kind="person", decided_by=who, reason=reason, version=found.uid)
                else:
                    store.change(conn, key, value=value, kind=ParamKind.ADOPTADO, source=source, source_kind="person", decided_by=who, reason=reason, version=found.uid)
            handle.complete(conn, outputs=(*specs, pit_ramp_def.dataset_spec()),
                            message=f"Rampas por guía traídas al avance siguiente: {len(built.ramps)} definiciones nuevas, copia de las del avance «{source_label or '—'}», con su guía")
    return RampCarry(built.version, built.ramps, built.notices, written=True, operation_uid=handle.uid)
