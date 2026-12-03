# SPDX-License-Identifier: GPL-3.0-or-later
"""La guía de una rampa por guía **dibujada en la vista** y guardada como capa del proyecto (spec 032, T17; HU-032-1; RF-032-24, D-9; plan 032
§5.3.3 y S-3).

«Dibujar la guía en la vista…» (``bl.ops.des_pit_guide``) recoge los vértices con clics sobre la superficie y marca los de las revueltas; al
acabar, :func:`save_drawn_guide` la guarda con el nombre que da la persona en la operación **de proyecto** :data:`DRAW_PIT_GUIDE`
(``des.draw_pit_guide``, sin repetición): una capa de líneas ``gis_fea_<nombre>`` con **la misma forma que una capa importada** (una línea,
número 1, con su nombre en el campo ``nombre`` y los números de sus revueltas en ``revueltas``; ``gis.store.ResultWriter.drawn_features``), de
modo que el diálogo de la rampa la ofrece en su lista de capas de líneas y la corta la lee como cualquier otra (``gis.store.load_features``).

Antes de escribir nada se mira todo (:func:`check_drawn_guide`): el nombre (con letras o cifras y sin otra capa con él), al menos dos vértices
distintos (a más de ``pit_guide.REPEAT_M``), sin cortarse a sí misma, y cada revuelta en un vértice interior (de 2 al penúltimo). Lo que no vale
se rechaza con :class:`~.messages.DesignError` nombrando la guía, lo que falla y qué hacer (UI-09), y no se escribe nada. Las coordenadas son
absolutas en float64 (regla 4): las pone ``bl`` a partir de la vista.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..core.provenance.operations import OperationProject, begin_operation
from ..gis.messages import GisError
from ..gis.provenance import FEATURES, dataset_name, dataset_slug
from ..gis.store import ResultWriter, StoreProject, list_gis_datasets
from ..gis.vector import FeatureLayer, FieldColumn
from .messages import DesignError
from .pit_guide import REPEAT_M
from .provenance import DRAW_PIT_GUIDE
from .road_store import _first_crossing

__all__ = [
    "DRAW_PIT_GUIDE",
    "LINE_FID",
    "NAME_COLUMN",
    "SWITCHBACKS_COLUMN",
    "DrawnGuide",
    "check_drawn_guide",
    "drawn_layer",
    "save_drawn_guide",
    "switchback_text",
]

LINE_FID = 1
"""El número de la línea de la guía en su capa (la única)."""
NAME_COLUMN = "nombre"
"""El campo con el nombre de la línea (el que lee la corta para elegirla por su nombre, como en una capa importada)."""
SWITCHBACKS_COLUMN = "revueltas"
"""El campo con los números de los vértices marcados como revuelta («4 7»; vacío sin ninguna): se ve en QGIS; la rampa los lleva en su valor
``switchbacks``, que el diálogo rellena con ellos."""
_FIELD = "Capa de la guía"
"""El campo de los rechazos: el nombre de la capa que se da al guardar."""


@dataclass(frozen=True, slots=True)
class DrawnGuide:
    """La guía dibujada ya guardada: el dato de su capa (``layer``: ``gis_fea_<nombre>``, el que eligen el diálogo y la rampa), el nombre que le
    dio la persona (``name``: también el de su línea), sus vértices, los números de las revueltas y la operación que la escribió."""

    layer: str
    name: str
    vertices: int
    switchbacks: tuple[int, ...]
    operation_uid: str


def switchback_text(switchbacks: Sequence[int]) -> str:
    """Los números de las revueltas como se teclean en el diálogo de la rampa («4 7»; vacío sin ninguna)."""
    return " ".join(str(int(number)) for number in sorted(set(switchbacks)))


def _points(points: object) -> np.ndarray:
    found = np.asarray(points, dtype=np.float64)
    if found.ndim != 2 or found.shape[1] < 2 or not np.isfinite(found[:, :2]).all():
        raise ValueError(f"los vértices de una guía dibujada son puntos (k, 2) o (k, 3) finitos, no {found.shape}")
    return np.array(found[:, :2], dtype=np.float64)


def _distinct(points: np.ndarray) -> int:
    """Cuántos vértices quedan quitando cada uno que está a ≤ :data:`~.pit_guide.REPEAT_M` del anterior que se queda."""
    kept = 0
    last: np.ndarray | None = None
    for point in points:
        if last is None or float(np.hypot(*(point - last))) > REPEAT_M:
            kept += 1
            last = point
    return kept


def check_drawn_guide(name: str, points: object, switchbacks: Sequence[int] = ()) -> np.ndarray:
    """Comprueba la guía dibujada ``points`` (absolutas, ``(k, 2)`` o ``(k, 3)``: solo cuentan X e Y) con las revueltas ``switchbacks`` (números
    de vértice, desde 1) antes de guardarla con el nombre ``name``, sin leer el proyecto, y devuelve sus puntos en planta ``(k, 2)``.
    :class:`~.messages.DesignError`: ``des.pit_guide_draw_name`` sin letras ni cifras, ``des.pit_guide_draw_short`` con menos de dos vértices
    distintos, ``des.pit_guide_draw_crosses`` si se corta a sí misma y ``des.pit_guide_draw_switchback`` con una revuelta que no está en un
    vértice interior."""
    shown = str(name).strip()
    try:
        dataset_slug(shown)
    except GisError:
        raise DesignError("des.pit_guide_draw_name", obj="Guía dibujada", field=_FIELD, value=shown) from None
    found = _points(points)
    distinct = _distinct(found)
    if distinct < 2:
        raise DesignError("des.pit_guide_draw_short", obj=f"Guía dibujada «{shown}»", field=_FIELD, value=shown, vertices=distinct,
                          tolerance=REPEAT_M)
    crossing = _first_crossing(found)
    if crossing is not None:
        raise DesignError("des.pit_guide_draw_crosses", obj=f"Guía dibujada «{shown}»", field=_FIELD, value=shown,
                          x=round(float(crossing[0]), 2), y=round(float(crossing[1]), 2))
    last = len(found)
    for number in sorted(set(int(item) for item in switchbacks)):
        if not 1 < number < last:
            raise DesignError("des.pit_guide_draw_switchback", obj=f"Guía dibujada «{shown}»", field=_FIELD, value=number, last=last - 1)
    return found


def drawn_layer(name: str, points: np.ndarray, switchbacks: Sequence[int] = ()) -> FeatureLayer:
    """La capa de una sola línea (:data:`LINE_FID`) con los puntos ``points`` (en planta, absolutos), su nombre y sus revueltas."""
    columns = (FieldColumn(NAME_COLUMN, NAME_COLUMN, "TEXT"), FieldColumn(SWITCHBACKS_COLUMN, SWITCHBACKS_COLUMN, "TEXT"))
    values = {NAME_COLUMN: (str(name).strip(),), SWITCHBACKS_COLUMN: (switchback_text(switchbacks),)}
    return FeatureLayer("line", (LINE_FID,), (((np.array(points, dtype=np.float64),),),), columns, values)


def save_drawn_guide(project: OperationProject, name: str, points: object, switchbacks: Sequence[int] = ()) -> DrawnGuide:
    """Guarda la guía dibujada ``points`` como la capa de líneas ``name`` del proyecto en la operación :data:`DRAW_PIT_GUIDE` (de proyecto;
    una transacción) y devuelve lo guardado. Se mira todo antes de registrar nada (:func:`check_drawn_guide` y que el proyecto no tenga ya una
    capa con ese nombre: ``des.pit_guide_draw_taken``); lo que falla después deja la operación fallida y nada escrito."""
    found = check_drawn_guide(name, points, switchbacks)
    shown = str(name).strip()
    dataset = dataset_name(FEATURES, shown)
    store_project: StoreProject = project  # type: ignore[assignment]
    taken = {record.name for record in list_gis_datasets(store_project)}
    if dataset in taken:
        raise DesignError("des.pit_guide_draw_taken", obj=f"Guía dibujada «{shown}»", field=_FIELD, value=shown, layer=dataset)
    marks = tuple(sorted(set(int(item) for item in switchbacks)))
    handle = begin_operation(project, DRAW_PIT_GUIDE, settings={"name": shown, "vertices": len(found), "switchbacks": list(marks)},
                             executor="blender")
    with ResultWriter(store_project, handle) as out:
        out.drawn_features(shown, drawn_layer(shown, found, marks))
        out.commit(message=f"Guía dibujada en la vista «{shown}»: {len(found)} vértices, {len(marks)} revueltas")
    return DrawnGuide(dataset, shown, len(found), marks, handle.uid)
