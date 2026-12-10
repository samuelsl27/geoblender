# SPDX-License-Identifier: GPL-3.0-or-later
"""La ficha de un perfil guardado en el panel del elemento (spec 028, T11; HU-028-1; RF-028-05, RF-028-06, RF-028-09; UI-07, UI-08,
UI-13, UI-25, UI-36; ADR-0032).

La traza de un perfil guardado (``gis_prf_<nombre>_trace``) se carga en la vista como un objeto ``PROFILE`` (``bl.scene.gis_views``).
:func:`install` pone (``bl.ui.view_panels.register_object_lines``) :func:`profile_lines`, lo que la ficha del elemento activo dice de ese
objeto además de lo de cualquier dato: el nombre del perfil y si es del proyecto o de una versión, **cada superficie con su versión (o la
revisión de la que se tomó) y su estado al calcularlo**, el paso de muestreo, la longitud (de una serie, cuántos perfiles), si está
**obsoleto con su causa** (RF-028-06) y el botón «Abrir en el alzado» (``geoblender.gis_open_profile``, ``bl.ui.card.ROW_OPEN``).
:func:`uninstall` lo quita. Las líneas se leen al leer la ficha (``view_panels.read_card``), no al dibujar; **nada se calcula ni se
escribe**: es lo guardado. ``gis.profile_store`` se importa al leer (habilitar no lo carga).
"""

from __future__ import annotations

from typing import Any

from ...core.i18n import tr
from . import view_panels
from .card import ROW_OPEN
from .view_panels import ROW_FIELD, CardLine

__all__ = ["KIND", "ROW_OPEN", "install", "profile_lines", "uninstall"]

KIND = "PROFILE"
"""El tipo (``Object.geoblender.kind``) del objeto de la traza de un perfil guardado."""


def _status(status: str) -> str:
    return {"current": tr("current"), "frozen": tr("frozen"), "stale": tr("stale")}.get(status, status)


def profile_lines(project: Any, obj: Any) -> list[CardLine]:
    """Las líneas más de la ficha de un objeto ``PROFILE`` (la traza de un perfil guardado): ninguna si el objeto no dice qué dato muestra
    o el proyecto ya no tiene el perfil. Solo lee."""
    from ...core import i18n, magnitudes
    from ...core.versions import read as versions_read
    from ...gis import profile_store  # al usarlo: registrar no lo carga

    uid = str(getattr(getattr(obj, "geoblender", None), "dataset_uid", "") or "")
    stored = profile_store.read_profile_of(project, uid) if uid else None
    if stored is None:
        return []
    stale = profile_store.profile_stale_text(project, stored.name, version_uid=stored.version_uid, language=i18n.language())
    with project.read() as conn:
        codes: dict[str, str] = {}

        def code(version_uid: str) -> str:
            if version_uid not in codes:
                found = versions_read.version(conn, version_uid)
                codes[version_uid] = version_uid if found is None else str(found.code)
            return codes[version_uid]

        def revision(surface: Any) -> str:
            if surface.revision:
                found = versions_read.revision(conn, surface.revision)
                if found is not None:
                    return str(found.label(code(found.version_uid)))
            return code(surface.version_uid) if surface.version_uid else tr("Of the project")

        where = tr("of the version {version}", version=code(stored.version_uid)) if stored.version_uid else tr("of the project")
        surfaces = [CardLine(ROW_FIELD, tr("Surface «{name}»: {version} · {status}", name=surface.surface, version=revision(surface),
                                           status=_status(surface.status))) for surface in stored.surfaces]
    title = (tr("Profile «{name}»", name=stored.name) if stored.kind == profile_store.KIND_PROFILE
             else tr("Profile series «{name}»", name=stored.name))
    lines = [CardLine(ROW_FIELD, f"{title} {where}"), *surfaces,
             CardLine(ROW_FIELD, tr("Sampling step: {value}", value=magnitudes.format("length", float(stored.settings["step_m"]))))]
    if stored.kind == profile_store.KIND_PROFILE:
        stations = stored.sections[0].profile.stations.s if stored.sections else ()
        length = float(stations[-1]) if len(stations) else 0.0
        lines.append(CardLine(ROW_FIELD, tr("Length: {value}", value=magnitudes.format("length", length))))
    else:
        count = len(stored.sections)
        lines.append(CardLine(ROW_FIELD, tr("1 profile") if count == 1 else tr("{count} profiles", count=count)))
    lines.append(CardLine(ROW_FIELD, stale, alert=True) if stale else CardLine(ROW_FIELD, tr("Up to date")))
    lines.append(CardLine(ROW_OPEN, tr("Open in the elevation"), uid=f"{stored.name};{stored.version_uid}"))
    return lines


def install() -> None:
    """Pone las líneas más de la ficha de los objetos ``PROFILE``; idempotente."""
    view_panels.register_object_lines(KIND, profile_lines)


def uninstall() -> None:
    """Quita lo que puso :func:`install`; idempotente."""
    view_panels.unregister_object_lines(KIND, profile_lines)
