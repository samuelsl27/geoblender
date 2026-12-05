# SPDX-License-Identifier: GPL-3.0-or-later
"""La procedencia en Blender (spec 008; plan 008 §5.1, §5.3.2, §5.3.4, §5.4.6, §5.4.13 y §5.5;
ADR-0025).

- Textos (T44): al registrar, :func:`register` instala en ``core.i18n`` los mensajes de la
  procedencia y de los parámetros (``CATALOG_ES`` de ``core.provenance.messages`` y de
  ``core.params``: los rechazos y avisos de la spec §8, los nombres visibles de las operaciones
  de ``core``, el estado de una entrada, las marcas de una cifra…), para que la interfaz los
  muestre con ``core.i18n.tr`` en el idioma de Geoblender. Sus órdenes tienen ya su
  ``bl_idname`` en el catálogo de la 003 (entrada ``008``): mientras no llegue aquí su clase
  real, la interfaz registra la provisional, que dice «Disponible en 008 · …».
- Carpetas de solo lectura (T45; RF-008-15; S-3 del plan; ADR-0025 §9): :func:`read_only_dirs`
  las da como están ahora (la variable ``GEOBLENDER_READ_ONLY_DIRS`` más la preferencia
  ``core.read_only_folders``), para pasarlas a ``core`` (``check_write_target``, crear, abrir,
  copiar y publicar). Si la lista está vacía (o lleva entradas que no son rutas completas),
  :func:`warn_read_only_dirs` lo avisa **una vez por sesión** (en los avisos del panel del
  proyecto y en el registro técnico): lo llama un temporizador justo después de registrar
  (en el registro aún no se pueden leer las preferencias); el diagnóstico de la instalación
  lo dice siempre (``bl.ui.help``).
- Declaraciones de ``core`` (T46; ADR-0025 §2, plan §5.3.4): :func:`register` registra lo que
  ``core`` declara para la procedencia —sus operaciones (``CORE_OPERATIONS``), el importador de
  las capas de un GeoPackage (:data:`CORE_IMPORTERS`), sus lectores de contenido
  (``CONTENT_READERS``) y el parámetro del límite de los originales (``core_defs``)— y
  :func:`unregister` quita lo que registró. Nada de eso lee el disco; el importador se carga al
  usarlo (registrar no carga ``core.provenance.importer``).
- La sesión de la procedencia (T46; RF-008-58, RF-008-09; RNF-008-12; plan §5.4.6):
  :data:`SESSION` (:class:`ProvenanceSession`) escucha los cambios de proyecto de la sesión
  (``bl.scene.project_session.add_listener``). Al abrir un proyecto con la procedencia (esquema
  2 o posterior, también en solo lectura) **no comprueba nada** —el proyecto queda usable como
  en la 002 (RNF-002-02)—: carga ``core.provenance.checks`` y, en un proyecto grande, hace una
  recolección completa del GC de Python (T65: ninguna de las dos cabe en un tic de 20 ms, y
  así no caen en uno), deja todo pendiente para la puerta (``CheckState``) y un temporizador
  **persistente** (:func:`check_tick`, cada :data:`TICK_S` s) que un tic después empieza la
  comprobación de apertura (``core.provenance.checks.open_check_steps``) y la avanza un paso
  por tic, de :data:`STEP_BUDGET_S` s como mucho, con su progreso para la barra de estado
  («Comprobando el proyecto… 42 %»). Al terminar queda su informe
  (:attr:`ProvenanceSession.report`, el de la sesión en solo lectura) y sus avisos en los de la
  sesión; el de una revisión congelada alterada (spec 009, T26; RF-009-09), además, como aviso
  grave en el registro de Blender (:func:`altered_texts`, ``bl.ops.jobs.report_later`` como
  error), también en solo lectura; si la puerta pidió hashes que no entraron, se hacen después
  (``hash_requests_steps``), igual que los que pida más tarde
  (:meth:`ProvenanceSession.request_hashes`). Un proyecto sin la procedencia (esquema 1 sin
  migrar, o uno posterior del que solo se lee la cabecera) no arranca nada:
  :meth:`ProvenanceSession.unavailable` da el motivo que muestran los paneles. Cerrar o abrir
  otro proyecto, y desactivar Geoblender, paran la comprobación y cancelan lo pendiente.
- El trabajo de hash (T47; RF-008-09, RNF-008-11; plan §5.3.3): :func:`register` registra el
  tipo de trabajo ``core_content_hash`` (``jobs.content_hash.WORKER_INFO``) y da a la sesión
  :data:`HASH_JOBS`, con el que la comprobación manda el hash de las fuentes externas grandes
  al lanzador de la sesión (con el monitor de los trabajos, que lo sigue en la barra de
  estado), con las rutas de la fuente en la línea de órdenes; :func:`unregister` lo quita.

- Ayudas para los módulos (T48; plan §5.3.4 «Calcular», «Exportar» y «Mostrar», §5.4.7):
  :class:`ProvenanceAwareOperator`, la base de sus operadores, junto con ``bpy.types.Operator``:

  - :func:`ensure_ready`, la puerta antes de operar (``core.provenance.gate.can_run`` con lo
    pendiente de la sesión): con lo aún sin comprobar, espera (y pide los hashes,
    :meth:`ProvenanceSession.request_hashes`); con una entrada cambiada sin decidir aguas
    arriba, se niega y, lanzada desde la interfaz, abre su diálogo (:func:`open_input_dialog`,
    la orden :data:`RESOLVE_INPUT`: Actualizar, Mantener la copia, Cancelar; RF-008-10,
    RF-008-61); con lo que falta, está bloqueado o dañado, se niega con su motivo;
  - ``begin`` (``begin_operation`` tras la puerta: «en curso», RF-008-51) y :func:`launch_job`,
    que lanza con el monitor de los trabajos el trabajo de la 004 de esa operación (con su
    ``operation_uid``); al terminar, el módulo la incorpora con :func:`ingest_job_result`
    (``jobs.ingest.job_outcome`` → ``ingest_job`` → ``JobRunner.mark_ingested``; RF-008-20).
    Un trabajo que no termina bien deja la operación cancelada o fallida con el motivo de la
    004. Hasta incorporarla, la lista de trabajos (:func:`job_note`) y la procedencia la dicen
    «pendiente de incorporar» (RF-008-23); si la 004 borra la carpeta de su trabajo antes
    (descartarlo, limpiar o la purga), :func:`on_jobs_removed` la deja «no incorporada» con
    el motivo (:data:`NOT_INGESTED_REASONS`). Lo pendiente de incorporar es de esta sesión de
    Blender (el equipo que lanzó el trabajo): las operaciones que quedan «en curso» al
    cerrarla se registran «interrumpidas» al abrir el proyecto en escritura otra sesión.
    (Spec 006, T57; RF-004-07, RF-006-28) Un trabajo que terminó bien y cuya operación quedó
    fallida o cancelada al incorporarlo (:func:`ingest_job_result` o, cuando la termina el
    módulo, :func:`release_job`) lo dice: su aviso en la barra de estado, «Operación
    fallida/cancelada» y el principio del motivo en lugar de «Terminado», y el motivo entero
    en el registro de Blender, como error o aviso (``bl.ops.jobs.report_later``), salvo que
    lo informe quien llama (:func:`caller_reports`);
  - :func:`check_write_target`: antes de escribir un entregable, la guarda de ``core`` con el
    proyecto de la sesión y :func:`read_only_dirs` (RF-008-15).

- Parámetros del proyecto (T50; RF-008-02, RF-008-03, RF-008-06, RF-008-59; plan §5.3.2):
  ``geoblender.core_show_parameters`` lee la lista (``bl.ui.provenance.fill_parameters``) y
  abre ``GEOBLENDER_PT_core_parameters``, también en solo lectura;
  ``geoblender.core_set_parameter`` (Cambiar, un diálogo) y
  ``geoblender.core_confirm_parameter`` (Confirmar) escriben con ``core.params.ParameterStore``
  en una transacción del proyecto y no están disponibles sin proyecto, sin la procedencia o en
  solo lectura (lo dicen). Cambiar rechaza con los textos de ``core.params`` (spec §8) y sin
  escribir nada; el valor se teclea como **texto** («35 %») y lo convierte
  ``core.params.parse_value`` a la unidad declarada: nunca pasa por una propiedad flotante.
  Desde el aviso de divergencia (``from_figure_uid``), el diálogo sale relleno con la cifra
  calculada y su operación, y el parámetro solo pasa a CALCULADO cuando la persona lo acepta
  (S-1). Lo que no se toca en el diálogo ni se pasa desde un guion no cambia. Spec 009 (T20;
  RF-009-29): de un parámetro que su módulo admite por versión, con una versión activa,
  Cambiar pregunta el ámbito (``scope``: el proyecto o solo la versión activa,
  :func:`scope_choice`); con la activa no editable, solo el del proyecto.

- La versión activa en las órdenes de los módulos (spec 009, T20; RF-009-05, RF-009-04,
  RF-009-21): :class:`ProvenanceAwareOperator` registra las de un tipo de versión en la revisión
  abierta de la versión activa; sin ella, pide elegir o crear una (:func:`open_version_dialog`,
  la ventana :data:`CHOOSE_VERSION_PANEL`); con una SUPERADO o DESCARTADO, «Versión no editable»
  (:func:`version_unavailable`). Los textos de las versiones, con :func:`error_text`.

- Registro de entradas (T51; RF-008-16, RF-008-13, RF-008-09, RF-008-21; plan §5.3.2):
  ``geoblender.core_show_inputs`` lee la lista (``bl.ui.provenance.fill_inputs``) y abre
  ``GEOBLENDER_PT_core_inputs``, también en solo lectura; ``geoblender.core_check_inputs``
  («Comprobar cambios en las entradas») pide a la sesión
  (:meth:`ProvenanceSession.check_inputs`) el hash de todas las entradas activas, la
  comprobación de los datos del proyecto y la huella de cada fichero de las instantáneas
  (spec 009, T14 y T26; ``core.provenance.checks.full_check_steps``), en
  segundo plano con el temporizador de la comprobación (tras la que esté en marcha), y no está
  disponible en solo lectura. Lo que no se guarda de una entrada (plan D7) lo sabe la sesión
  (:meth:`ProvenanceSession.input_state`): «comprobando» mientras una comprobación la tiene
  pendiente y «no localizable» si la última que la miró no encontró su fuente.

- Decidir sobre una entrada, descartarla y editarla (T52; RF-008-10, RF-008-11, RF-008-12,
  RF-008-55, RF-008-61; D-11; plan §5.3.2 y §5.4.8): ``geoblender.core_resolve_input`` es el
  diálogo de una entrada cambiada (el que abre la puerta, :func:`open_input_dialog`, y el
  registro de entradas): el aviso de la spec §8, Actualizar o Mantener la copia y el motivo;
  cancelarlo no cambia nada. Mantener la copia es ``core.inputs.keep_copy``; Actualizar,
  ``core.provenance.importer.reimport_input`` (el importador del módulo de la entrada, con sus
  ajustes registrados): si el importador los vuelve a pedir (``SettingsNeeded``), desde la
  interfaz se abre otra vez el diálogo con ellos (su colección ``settings``) y, desde un
  guion, se dice. ``geoblender.core_discard_input`` (con motivo, ``core.inputs.discard``) y
  ``geoblender.core_edit_input`` (nombre lógico y entrega, ``core.inputs.edit_delivery``)
  son también diálogos. Las tres escriben en una transacción del proyecto, no están
  disponibles en solo lectura y, al terminar, ponen al día los indicadores y el registro de
  entradas sin esperar al tic.

- Recalcular lo obsoleto (T53; RF-008-26, RF-008-25, RF-008-58; plan §5.3.2 y §5.4.4):
  ``geoblender.core_recompute_stale`` es un modal con un temporizador de la ventana que avanza
  ``core.provenance.recompute.recompute_settled_steps`` (spec 015, T51: ``recompute_steps`` las
  veces que haga falta, **volviendo a planificar** entre pasadas, hasta que no queda nada que
  recalcular: una cadena de entidades que protegen, con su ciclo, se recorre de una vez y no
  una unidad por pulsación) una unidad por evento (o una espera a su
  trabajo de la 004), con el progreso en la barra de estado («Recalculando lo obsoleto: 1 de
  2… Esc: cancelar»); Esc para al acabar la unidad en curso (lo hecho queda). Su ámbito
  (``scope``): todo (``ALL``, Proyecto ▸ Control), lo que depende de un cambio (``CAUSE``, con
  el uid de lo que cambió en ``subject_uid``) o un elemento (``ITEM``, el uid de un dato o de
  una operación: el botón Recalcular de cada fila del panel de lo obsoleto). No empieza
  mientras se comprueba el proyecto (RF-008-58) ni con otro en marcha, ni en solo lectura; al
  terminar dice cuántas operaciones recalculó y por qué no las demás, y pone al día los
  indicadores sin esperar al tic.

- Lo que no se puede usar, dar por buena, capas sin registrar y cancelar (T54; RF-008-56,
  RF-008-57, RF-008-27, RF-008-62, RF-008-58; plan §5.3.2, §5.4.4 y §5.4.9):
  ``geoblender.core_resolve_dataset`` es el diálogo de un dato bloqueado por una edición
  externa, que falta o dañado (el aviso y lo que se ofrece, ``core.datasets.external``):
  Aceptar la edición (con motivo), Recalcular (el mismo modal que «Recalcular lo obsoleto»,
  :class:`_RecomputeModal`, con ``core.provenance.recompute.recompute_dataset_steps``: repite
  la última operación de Geoblender que lo escribió) o Reimportar (el importador de su
  entrada, con motivo); de uno dañado, solo Reimportar. ``geoblender.core_accept_review`` («Dar
  por buena…», con motivo; ``accept_review``) es el de una operación que espera revisión a
  mano, y ``geoblender.core_resolve_unregistered`` el de una capa o tabla del proyecto creada
  desde QGIS (Registrar como entrada, con ``core.import_layer``) o algo sin registrar que se
  ignora (con motivo opcional). Las tres escriben en el proyecto y no están en solo lectura.
  ``geoblender.core_cancel_checks`` para la comprobación del proyecto en marcha
  (:meth:`ProvenanceSession.cancel`; el botón del campo «Comprobando el proyecto…»).

- Grafo de operaciones y procedencia (T55; RF-008-29, RF-008-31; plan §5.3.2):
  ``geoblender.core_show_lineage`` lee la procedencia de ``item_uid`` (una cifra, un dato o una
  operación; vacío, la de la búsqueda del panel) con ``bl.ui.provenance.search_lineage`` y abre
  ``GEOBLENDER_PT_core_lineage``, también en solo lectura; lo que no está en el proyecto, el
  panel lo dice con lo que contiene el texto, y un guion sin ventana lo recibe como error.

- Ctrl+Z (T57; RF-008-32; plan §5.4.11): cada cambio que estas órdenes registran en el
  proyecto —un parámetro (Cambiar, Confirmar), una decisión sobre una entrada (Actualizar,
  Mantener la copia, Descartar, Editar, Reimportar, Registrar como entrada) o una operación
  hecha (Dar por buena, lo recalculado y, con :class:`ProvenanceAwareOperator`, la de un
  módulo, :func:`settle_operations`, o su trabajo al incorporarlo)— se apunta en el diario de
  Ctrl+Z de la sesión (``bl.scene.undo_watch.record``, :attr:`ProvenanceSession.journal`), que
  sella las escenas con su número sin empujar un paso de deshacer; deshacer y rehacer lo
  avisan en la barra de estado sin deshacer nada de lo registrado. Aceptar la edición de un
  dato e Ignorar algo sin registrar no son ninguna de las tres clases del diario y no se
  apuntan.

- Lo que un módulo hace con sus parámetros y tras recalcular (spec 015, T39 y T43): un módulo registra
  una comprobación del cambio de **sus** parámetros antes de escribirlo (:func:`register_parameter_check`: las reglas
  entre entidades de la 015), lo que lanza **tras** escribirlo (:func:`register_parameter_after`: lo que sigue a cambiar
  una entidad, por pasos y con Esc en un operador suyo) y lo que pone al día **al terminar** «Recalcular lo obsoleto»
  (:func:`register_recompute_after`: sus pasos corren en el mismo modal antes de decir lo que pasó, y no si se canceló;
  **Esc vale también mientras corren** —se cierra el paso en curso, no corre lo que falta y el resultado dice que se
  canceló—, T49: hasta entonces se ignoraba y la capa de entidades se escribía entera tras Esc). Y, de la spec 017 (T29c), lo que
  **añade** al cambio antes de escribirlo (:func:`register_parameter_adjust`: la pista deja suya la cota que la persona da a mano) y
  que su comprobación valga también con el cambio **del proyecto** (``register_parameter_check(…, project_scope=True)``, T49: un valor del
  perfil de pista que el proyecto da a las versiones que no tienen el suyo se comprueba antes de escribirlo; las reglas de las entidades
  son de una versión y no cambian).

``core.i18n`` no tiene cómo quitar traducciones: :func:`unregister` las deja (como los
trabajos de la 004), y volver a registrar las instala otra vez sin cambiar nada.

En ``blender -b`` los temporizadores no se ejecutan: las pruebas llaman a :func:`check_tick`.
"""

from __future__ import annotations

import datetime as dt
import functools
import gc
import json
import logging
import os
import re
import sqlite3
import textwrap
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

import bpy
from bpy.props import CollectionProperty, EnumProperty, StringProperty

from ...core import i18n, params
from ...core import inputs as core_inputs
from ...core.inputs import check as input_check
from ...core.content import readers as content_readers
from ...core.content.builtin import CONTENT_READERS, GPKG_LAYER
from ...core.errors import GeoblenderError
from ...core.i18n import tr
from ...core.inputs.guard import check_write_target as guard_write_target
from ...core.inputs.guard import read_only_warnings
from ...core.params import core_defs
from ...core.params.store import DEFAULT_SOURCE_PREFIX, shown_value
from ...core.paths import ReadOnlyDirs
from ...core.project.migrations import m0002
from ...core.provenance import contract, messages
from ...core.provenance.undo import UndoKind
from ...core.timeutil import parse_utc
from ...core.versions.model import VersionError
from ...core.versions.model import render as version_render
from ...jobs import catalog as job_catalog
from ...jobs import content_hash
from ...jobs.protocol import new_request
from .. import ADDON_PACKAGE
from ..props.core import read_only_dirs_of
from ..props.provenance import GEOBLENDER_PG_core_import_setting
from ..scene import project_session, undo_watch
from ..scene import versions as scene_versions
from ..ui import jobs as job_list
from ..ui import labels, statusbar
from ..ui.commands import catalog, described, text, with_note
from ..ui.version_panels import CHOOSE_PANEL
from . import jobs as jobs_ops

if TYPE_CHECKING:
    from pathlib import Path

    from ...core.datasets.model import DatasetSpec
    from ...core.project.model import Progress
    from ...core.project.session import Project
    from ...core.provenance.checks import OpenCheckOutcome
    from ...core.provenance.contract import ReimportRequest
    from ...core.provenance.figures import FigureSpec
    from ...core.provenance.gate import BlockReason, CheckState, Ready
    from ...core.provenance.operations import IngestOutcome, IngestWriter, OperationHandle
    from ...core.provenance.undo import UndoJournal
    from ...jobs.protocol import JobRequest
    from ...jobs.runner import JobHandle, JobResult, JobRunner, JobSnapshot

LOGGER = logging.getLogger("geoblender.bl.ops")

TICK_S = 0.05
"""Cada cuánto avanza el temporizador de la comprobación (plan §5.4.6), en segundos."""

STEP_BUDGET_S = 0.020
"""Lo que dura como mucho cada paso de la comprobación (RNF-008-12: la interfaz responde en
≤ 0,1 s mientras corre)."""

PROVENANCE_SCHEMA = m0002.MIGRATION.to_version
"""El primer esquema del proyecto con la procedencia: el de la migración 1 → 2."""

ALTERED_REPORT = "ERROR"
"""Cómo va al registro de Blender el aviso grave de una revisión alterada (spec 009, T26;
RF-009-09: «aviso grave»): como error, que Blender enseña además en una ventana emergente."""

_OPEN = "open"  # la comprobación de apertura (los ocho pasos)
_REQUESTS = "requests"  # los hashes que pidió la puerta (pasos 7 y 8)
_FULL = "full"  # «Comprobar cambios en las entradas»: todas por su hash, y los datos (T51)

CHECKING = "checking"
"""El estado de una entrada que una comprobación de la sesión tiene pendiente (no se guarda,
plan D7; RF-008-16)."""
UNREACHABLE = "unreachable"
"""El estado de una entrada cuya fuente no encontró la última comprobación de la sesión que la
miró: «no localizable» (no se guarda, plan D7; RF-008-13)."""


class _State:
    """Estado de la sesión (no se guarda en el ``.blend``)."""

    def __init__(self) -> None:
        self.read_only_checked = False  # ya se miró (y, si tocaba, se avisó) en esta sesión
        self.undo: list[Callable[[], object]] = []  # cómo quitar lo que se registró
        self.jobs: dict[str, _PendingJob] = {}  # job_uid → operación pendiente de incorporar
        self.recomputing = False  # «Recalcular lo obsoleto» en marcha (uno a la vez)
        # Lo empezado con ProvenanceAwareOperator.begin que aún no ha terminado (uid → handle):
        # al quedar hecho, se apunta en el diario de Ctrl+Z (T57).
        self.begun: dict[str, OperationHandle] = {}
        # Dentro de caller_reports(): quien llama informa él del final de la operación (spec
        # 006, T57), que no se repite en el registro de Blender.
        self.caller_reports = 0


_STATE = _State()


# Carpetas de solo lectura -----------------------------------------------------------------


def _core_preferences() -> Any:
    """El grupo ``core`` de las preferencias de la extensión, o ``None`` si aún no están (una
    habilitación sin ``default_set``, o durante el registro)."""
    addon = bpy.context.preferences.addons.get(ADDON_PACKAGE)
    return getattr(getattr(addon, "preferences", None), "core", None)


def read_only_dirs() -> ReadOnlyDirs:
    """Las carpetas de solo lectura de ahora (RF-008-15): las de la variable
    ``GEOBLENDER_READ_ONLY_DIRS`` más las de la preferencia ``core.read_only_folders``, leídas en
    cada llamada (una preferencia cambiada vale en la orden siguiente)."""
    return read_only_dirs_of(_core_preferences())


def warn_read_only_dirs() -> None:
    """Una vez por sesión (S-3): si no hay ninguna carpeta de solo lectura, o alguna entrada no
    es una ruta completa, deja cada aviso en los de la sesión (``project_session.notify``: el
    panel del proyecto y el registro técnico). Las siguientes llamadas no hacen nada. Es el
    temporizador de :func:`register` (sin repetición: devuelve ``None``)."""
    if _STATE.read_only_checked:
        return None
    _STATE.read_only_checked = True
    for text in read_only_warnings(read_only_dirs(), i18n.language()):
        project_session.notify(text)
    return None


def forget_read_only_warning() -> None:
    """Olvida que ya se miró en esta sesión (al desregistrar; y en las pruebas)."""
    _STATE.read_only_checked = False


# La sesión de la procedencia --------------------------------------------------------------


class ProvenanceSession:
    """La procedencia del proyecto de la sesión en Blender (plan §5.1 y §5.4.6): el monitor de
    la comprobación de apertura y de los hashes que pide la puerta, con lo que aún no se ha
    comprobado (:attr:`pending`, el ``CheckState`` del proyecto que usa la puerta), su progreso
    y su informe. Lo avanza :func:`check_tick` desde un temporizador, en el hilo de Blender (sin
    hilos propios, ARQ-19)."""

    def __init__(self) -> None:
        self.hash_jobs: Any = None
        """Los trabajos de hash de las fuentes externas grandes (``checks.HashJobs``: los de
        :data:`HASH_JOBS` mientras Geoblender está registrado); ``None``: todo en el hilo, por
        trozos."""
        self._project: Project | None = None
        self._pending: CheckState | None = None
        self._next: str | None = None  # lo que empieza en el próximo tic
        self._kind: str | None = None  # lo que está en marcha
        self._steps: Iterator[Progress] | None = None
        self._asked: frozenset[tuple[str, str]] = frozenset()  # lo pedido al empezar
        self._progress: Progress | None = None
        self._report: OpenCheckOutcome | None = None
        self._full_wanted = False  # «Comprobar» pedido con otra comprobación en marcha
        self._unreachable: set[str] = set()  # entradas no localizables en la última que las vio

    # Lo que se ve -------------------------------------------------------------------------

    @property
    def project(self) -> Project | None:
        """El proyecto que sigue (el de la sesión), o ``None``."""
        return self._project

    @property
    def pending(self) -> CheckState:
        """Lo que la comprobación de apertura aún no ha comprobado y los hashes pedidos
        (``core.provenance.gate.CheckState``), para la puerta. Si hay una comprobación prevista
        que aún no ha empezado, todo está pendiente."""
        if self._pending is None:
            from ...core.provenance.gate import CheckState  # al usarlo: registrar no lo carga

            self._pending = CheckState()
            if self._next == _OPEN:
                self._pending.start()
        return self._pending

    @property
    def running(self) -> bool:
        """Si hay una comprobación en marcha o prevista para el próximo tic."""
        return self._next is not None or self._steps is not None

    @property
    def progress(self) -> Progress | None:
        """El último paso dado (``core.project.model.Progress``), o ``None`` si aún no ha
        empezado ninguno."""
        return self._progress

    @property
    def percent(self) -> int:
        """El progreso del último paso, en % entero (0 sin pasos)."""
        step = self._progress
        if step is None or step.total <= 0:
            return 0
        return min(100, max(0, step.done * 100 // step.total))

    @property
    def journal(self) -> UndoJournal:
        """El diario de Ctrl+Z de la sesión (``bl.scene.undo_watch.JOURNAL``; RF-008-32): lo
        registrado en esta sesión de Blender, de este proyecto o de otro; no se olvida al
        cambiar de proyecto."""
        return undo_watch.JOURNAL

    @property
    def report(self) -> OpenCheckOutcome | None:
        """El informe de la última comprobación de apertura terminada del proyecto
        (``core.provenance.checks.OpenCheckOutcome``; en solo lectura, lo detectado sin
        registrar), o ``None``."""
        return self._report

    def unavailable(self) -> str | None:
        """Por qué el proyecto de la sesión no tiene procedencia (lo que dicen los paneles y
        las órdenes de la 008), en el idioma de Geoblender, o ``None`` si la tiene: sin
        proyecto, «Abra un proyecto»; uno del esquema 1 sin migrar, que hay que migrarlo; uno
        del que solo se lee la cabecera, su motivo de solo lectura."""
        project = self._project
        if project is None or project.closed:
            return tr("Open a project")
        if project.header_only:
            return read_only_text(project)
        if project.schema_version < PROVENANCE_SCHEMA:
            return tr("Schema {schema} project: migrate the project to use provenance",
                      schema=project.schema_version)
        return None

    def status_text(self) -> str | None:
        """«Comprobando el proyecto… 42 %» mientras hay una comprobación en marcha o prevista;
        si no, ``None``."""
        if not self.running:
            return None
        return tr("Checking the project… {percent} %", percent=self.percent)

    def _full_planned(self) -> bool:
        """Si «Comprobar cambios en las entradas» está en marcha o prevista."""
        return self._full_wanted or _FULL in (self._kind, self._next)

    def input_state(self, uid: str) -> str | None:
        """Lo que la sesión sabe ahora de la entrada activa ``uid`` y no se guarda (plan D7;
        RF-008-16, RF-008-13): :data:`CHECKING` mientras una comprobación la tiene pendiente
        (la de apertura hasta mirarla, la de un hash que pidió la puerta o «Comprobar cambios
        en las entradas», que las mira todas); si no, :data:`UNREACHABLE` si la última
        comprobación que la miró no encontró su fuente; si no, ``None`` (su estado
        registrado)."""
        if self.running:
            if self._full_planned():
                return CHECKING
            pending = self.pending
            if pending.is_pending("input", uid) or pending.awaiting("input", uid):
                return CHECKING
        return UNREACHABLE if uid in self._unreachable else None

    # Lo que la cambia ---------------------------------------------------------------------

    def on_project_changed(self, project: Project | None) -> None:
        """La sesión pasó a tener ``project`` (o ninguno): para lo que hubiera del anterior,
        lo olvida y, si el nuevo tiene la procedencia, deja todo pendiente y la comprobación
        de apertura para el próximo tic, sin comprobar nada (RNF-002-02 no cambia); antes la
        prepara (:func:`_prepare_checks`), en lo que tarda abrir y no en un tic."""
        if project is self._project:
            return
        self.reset()
        self._project = project
        if project is not None and self.unavailable() is None:
            _prepare_checks(project)
            self._next = _OPEN
            _schedule()

    def request_hashes(self) -> bool:
        """Los hashes que pidió la puerta (``pending.requests``) se harán: con una comprobación
        en marcha, al terminarla; si no, empiezan en el próximo tic. Dice si hay algo que
        hacer."""
        if self.running:
            return True
        if self.unavailable() is not None or not self.pending.requests:
            return False
        self._next, self._progress = _REQUESTS, None
        _schedule()
        return True

    def check_inputs(self) -> bool:
        """«Comprobar cambios en las entradas» (RF-008-09, RF-008-21; plan §5.3.2 y §5.4.2):
        el hash de todas las entradas activas, el prefiltro y el hash de lo que salte en los
        datos del proyecto y la huella de cada fichero de las instantáneas (spec 009)
        (``core.provenance.checks.full_check_steps``), en segundo plano: un
        paso por tic, con las fuentes externas grandes en los trabajos de hash. Empieza en el
        próximo tic o, con otra comprobación en marcha, al terminarla; pedirla otra vez antes
        no la repite. Dice si se hará (falso sin proyecto, sin la procedencia o en solo
        lectura)."""
        if write_unavailable() is not None:
            return False
        if self._full_planned():
            return True
        if self.running:
            self._full_wanted = True
            return True
        self._next, self._progress = _FULL, None
        _schedule()
        return True

    def cancel(self) -> None:
        """Para la comprobación en marcha o prevista (lo que tenía en trabajos se cancela y no
        se registra nada) y la puerta deja de esperarla; lo pedido sigue pedido."""
        steps, self._steps = self._steps, None
        busy = self._next is not None or steps is not None or self._full_wanted
        self._next = None
        self._kind = None
        self._full_wanted = False
        if steps is not None:
            _close(steps)
        if self._pending is not None:
            self._pending.finish()
        _retire()
        if busy:
            statusbar.redraw()

    def reset(self) -> None:
        """:meth:`cancel` y olvida el proyecto, lo pendiente, el progreso y el informe."""
        self.cancel()
        self._project = None
        self._pending = None
        self._asked = frozenset()
        self._progress = None
        self._report = None
        self._unreachable = set()

    # El temporizador ----------------------------------------------------------------------

    def tick(self) -> float | None:
        """Un paso (≤ :data:`STEP_BUDGET_S` s): empieza lo previsto o avanza lo que está en
        marcha. Devuelve :data:`TICK_S` mientras queda algo; si no, retira el temporizador y
        devuelve ``None``. Si la comprobación falla, se para y lo avisa."""
        shown = self.percent
        try:
            if self._steps is None:
                if self._next is None:
                    _retire()
                    return None
                self._kind, self._next = self._next, None
                self._steps = self._start(self._kind)
            step = next(self._steps)
        except StopIteration:
            self._steps = None
            self._kind = None
            self._queue_full()
        except Exception as exc:  # noqa: BLE001 - un temporizador que falla no tumba Blender
            self._fail(exc)
            return None
        else:
            self._progress = step
            if _outcome_of(step) is not None:
                self._finish(step.result)
        if self.percent != shown or not self.running:
            statusbar.redraw()
        if self.running:
            return TICK_S
        _retire()
        return None

    def _start(self, kind: str) -> Iterator[Progress]:
        from ...core.provenance import checks  # al usarlo (ya cargado: _prepare_checks)

        project = self._project
        pending = self.pending
        if kind == _OPEN:
            self._asked = frozenset()
            return checks.open_check_steps(project, write=project.writable, pending=pending,
                                           jobs=self.hash_jobs, budget_s=STEP_BUDGET_S)
        self._asked = _keys(pending.requests)
        if kind == _FULL:
            return checks.full_check_steps(project, pending=pending, jobs=self.hash_jobs,
                                           budget_s=STEP_BUDGET_S)
        return checks.hash_requests_steps(project, pending, jobs=self.hash_jobs,
                                          budget_s=STEP_BUDGET_S)

    def _finish(self, outcome: OpenCheckOutcome) -> None:
        steps, self._steps = self._steps, None
        if steps is not None:
            _close(steps)
        kind, self._kind = self._kind, None
        if kind == _OPEN:
            self._report = outcome
        self._remember(outcome)
        chosen = i18n.language()
        for text in outcome.texts(chosen):
            project_session.notify(text)
        for text in altered_texts(outcome, chosen):  # el aviso grave (spec 009, T26)
            jobs_ops.report_later(ALTERED_REPORT, text)
        if kind == _FULL:
            project_session.notify(tr(
                "Check finished: {inputs} inputs and {datasets} datasets checked",
                inputs=len(outcome.inputs), datasets=len(outcome.checked_datasets)))
        self._queue_full()
        if self._next is None and _keys(self.pending.requests) - self._asked:
            self._next = _REQUESTS  # lo que la puerta pidió mientras tanto
            self._progress = None

    def _queue_full(self) -> None:
        """«Comprobar cambios en las entradas» pedida durante otra comprobación: ahora."""
        if self._full_wanted and self._next is None:
            self._full_wanted = False
            self._next, self._progress = _FULL, None

    def _remember(self, outcome: OpenCheckOutcome) -> None:
        """Lo que la comprobación vio de cada entrada que miró y no se guarda (plan D7): si
        encontró su fuente o no (RF-008-13)."""
        for finding in outcome.inputs:
            if finding.verdict == UNREACHABLE:
                self._unreachable.add(finding.input_uid)
            else:
                self._unreachable.discard(finding.input_uid)

    def _fail(self, exc: BaseException) -> None:
        steps, self._steps = self._steps, None
        self._next = None
        self._kind = None
        self._full_wanted = False
        if steps is not None:
            _close(steps)
        if self._pending is not None:
            self._pending.finish()
        _retire()
        LOGGER.error("La comprobación del proyecto se ha parado", exc_info=exc)
        project_session.notify(tr("The project check stopped: {error}",
                                  error=str(exc) or type(exc).__name__))
        statusbar.redraw()


def _prepare_checks(project: Project) -> None:
    """Lo que la comprobación de apertura necesita antes de su primer tic, al recibir la sesión
    ``project`` con la procedencia (la carga diferida de la sesión; T65, RNF-008-12): carga
    ``core.provenance.checks`` (al usarlo, nunca al registrar: en frío son unos 40 ms, que
    irían en un tic de 20 ms) y, si su comprobación guardará muchos objetos entre tics
    (``checks.holds_many_objects``: un proyecto grande), hace una recolección completa del GC
    de Python (unos 30–50 ms con el montón de Blender, que no se pueden partir): así la que
    acabarían provocando esos objetos no cae en uno de sus tics. Todo va en lo que tarda abrir
    (RNF-002-02: ≤ 0,5 s hasta que es usable)."""
    from ...core.provenance import checks  # se carga aquí, no en el primer tic

    if checks.holds_many_objects(project):
        gc.collect()


def altered_texts(outcome: OpenCheckOutcome, language: str) -> list[str]:
    """Los avisos graves de una comprobación en ``language`` (spec 009, T26; RF-009-09; plan A8,
    §5.5): el de cada revisión congelada que encontró alterada, con lo que no coincide («La
    revisión V10.r2 está alterada: 2 ficheros no coinciden con lo congelado (…). No se usará ni
    se reproducirá»), si pasa a alterada o cambia lo que no coincide
    (``core.versions.check.SnapshotFinding.text``): en escritura, la vez que se registra; en
    solo lectura, que no la registra, cada vez que se abre. La que vuelve a coincidir no es
    grave: va solo a los avisos del proyecto."""
    return [text for item in outcome.snapshots if item.altered and (text := item.text(language))]


def _outcome_of(step: Progress) -> object | None:
    """El resultado del último paso (el ``OpenCheckOutcome``), o ``None`` en los demás."""
    from ...core.provenance.checks import OpenCheckOutcome

    return step.result if isinstance(step.result, OpenCheckOutcome) else None


def _keys(items: Iterable[Any]) -> frozenset[tuple[str, str]]:
    return frozenset((str(item.item_kind), item.uid) for item in items)


def _close(steps: Iterator[Progress]) -> None:
    """Cierra un generador de pasos (cancela sus trabajos; la puerta deja de esperarlo)."""
    try:
        steps.close()  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - parar no tumba Blender: va al registro técnico
        LOGGER.exception("Falló al parar la comprobación del proyecto")


SESSION = ProvenanceSession()
"""La sesión de la procedencia de este Blender."""


def check_tick() -> float | None:
    """La función del temporizador: :meth:`ProvenanceSession.tick` de :data:`SESSION`."""
    return SESSION.tick()


def on_project_changed(project: Project | None) -> None:
    """Lo que se apunta en ``project_session``: :meth:`ProvenanceSession.on_project_changed`."""
    SESSION.on_project_changed(project)


def _schedule() -> None:
    """Pone el temporizador (persistente: sigue si se abre otro ``.blend``) si no está."""
    if not bpy.app.timers.is_registered(check_tick):
        bpy.app.timers.register(check_tick, first_interval=TICK_S, persistent=True)


def _retire() -> None:
    if bpy.app.timers.is_registered(check_tick):
        bpy.app.timers.unregister(check_tick)


# Declaraciones de ``core`` -----------------------------------------------------------------


def _reimport_layer(request: ReimportRequest) -> Any:
    """El importador de ``core.gpkg_layer`` (``core.provenance.importer.reimport_layer``),
    cargado al usarlo."""
    from ...core.provenance.importer import reimport_layer

    return reimport_layer(request)


CORE_IMPORTERS: tuple[contract.ImporterDef, ...] = (
    contract.ImporterDef(GPKG_LAYER.reader_id, _reimport_layer),
)
"""El importador de ``core`` que se registra: el de ``core.provenance.importer.CORE_IMPORTERS``
(el mismo lector y la misma función), sin cargar el importador al registrar."""


# El trabajo de hash -----------------------------------------------------------------------


def _session_runner() -> JobRunner | None:
    """El lanzador de trabajos de la sesión (``bl.ops.jobs``), si lo hay y admite trabajos."""
    runner = jobs_ops.MONITOR.runner
    if runner is None or runner.closed:
        return None
    return runner


def _monitor_submit(runner: JobRunner, request: JobRequest,
                    paths: Mapping[str, Path]) -> JobHandle:
    """Lanza un trabajo de hash con el monitor de los trabajos (que lo sigue en la barra de
    estado); ``runner`` es su lanzador."""
    return jobs_ops.MONITOR.submit(request, paths=paths)


HASH_JOBS = content_hash.ContentHashJobs(_session_runner, submit=_monitor_submit)
"""Los trabajos de hash de la sesión (T47; RF-008-09, RNF-008-11, plan §5.3.3): el trabajo
``core_content_hash`` con el lanzador de la sesión, con la ruta de la fuente en la línea de
órdenes. Es el ``hash_jobs`` de :data:`SESSION` mientras Geoblender está registrado."""


def _register_declarations() -> None:
    """Registra lo que ``core`` declara y aún no está registrado, y apunta cómo quitarlo."""
    undo = _STATE.undo
    missing = [defn for defn in core_defs.DEFINITIONS if defn.key not in params.DEFINITIONS]
    if missing:
        params.register_definitions(missing)
        undo.append(lambda: params.unregister_definitions("core"))
    for defn in contract.CORE_OPERATIONS:
        if defn.op_type not in contract.OPERATIONS:
            contract.register_operation(defn)
            undo.append(_unregister_if(contract.OPERATIONS, defn.op_type, defn,
                                       contract.unregister_operation))
    for importer in CORE_IMPORTERS:
        if importer.reader_id not in contract.IMPORTERS:
            contract.register_importer(importer)
            undo.append(_unregister_if(contract.IMPORTERS, importer.reader_id, importer,
                                       contract.unregister_importer))
    for reader in CONTENT_READERS:
        if reader.id not in content_readers.READERS:
            content_readers.register_reader(reader)
            undo.append(_unregister_if(content_readers.READERS, reader.id, reader,
                                       content_readers.unregister_reader))
    info = content_hash.WORKER_INFO
    if info.name not in job_catalog.WORKERS:
        job_catalog.register_worker(info)
        undo.append(_unregister_if(job_catalog.WORKERS, info.name, info,
                                   job_catalog.unregister_worker))


def _unregister_if(view: Any, key: str, item: object,
                   remove: Callable[[str], int]) -> Callable[[], None]:
    def undo() -> None:
        if view.get(key) is item:  # si otro lo cambió, es suyo
            remove(key)

    return undo


def _unregister_declarations() -> None:
    """Quita lo que registró :func:`_register_declarations`, en orden inverso."""
    while _STATE.undo:
        _STATE.undo.pop()()


# Ayudas para los módulos (T48) ------------------------------------------------------------

RESOLVE_INPUT = "geoblender.core_resolve_input"
"""La orden del diálogo de una entrada cambiada (RF-008-10; plan §5.3.2): Actualizar, Mantener
la copia y Cancelar, con el ``input_uid`` de la entrada."""

NOT_INGESTED_REASONS: Mapping[str, str] = MappingProxyType({
    jobs_ops.REMOVED_DISCARDED: "se descartó su trabajo «{job}» en la lista de trabajos sin "
                                "incorporarlo",
    jobs_ops.REMOVED_CLEANED: "se borró la carpeta de su trabajo «{job}» al limpiar los "
                              "trabajos terminados sin incorporarlo",
    jobs_ops.REMOVED_PURGED: "se borró la carpeta de su trabajo «{job}» por antigüedad sin "
                             "incorporarlo",
})
"""El motivo que queda en el proyecto (en español, como los demás motivos guardados) de una
operación cuyo trabajo se borró sin incorporarlo, según por qué se borró (RF-008-23)."""

RELEASE_WAIT_S = 0.1
"""Lo que espera como mucho :func:`ingest_job_result` a que acabe el hilo de un trabajo en hilo
que ya terminó, para darlo por incorporado (``JobRunner.mark_ingested`` no lo hace mientras
su hilo sigue vivo)."""

_SUCCEEDED = "succeeded"  # el final de un trabajo que terminó bien (jobs.records)

type Report = Callable[[set[str], str], object]
"""Cómo se dicen las cosas: ``Operator.report`` (tipo y texto)."""


@dataclass(frozen=True, slots=True)
class _PendingJob:
    """Un trabajo lanzado con :func:`launch_job` cuya operación aún no se ha incorporado."""

    handle: OperationHandle
    label: str
    on_finish: Callable[[JobResult], object] | None


def _notify(_kind: set[str], text: str) -> None:
    """Sin operador, lo que se dice va a los avisos de la sesión."""
    project_session.notify(text)


def error_text(exc: BaseException) -> str:
    """El texto de un error para el usuario en el idioma de Geoblender: el de la procedencia,
    el de un parámetro o el de una versión (spec 009), en su idioma; el de otro error de
    Geoblender, su mensaje (en español)."""
    if isinstance(exc, messages.ProvenanceError):
        return messages.render(exc.code, language=i18n.language(), **exc.values)
    if isinstance(exc, params.ParamError):
        language = i18n.language()
        if language == "es":
            return exc.text
        return params.render(exc.code, language=language, **exc.values)
    if isinstance(exc, VersionError):
        return version_render(exc.code, language=i18n.language(), **exc.values)
    if isinstance(exc, GeoblenderError):
        in_language = getattr(exc, "text_in", None)  # un error que lleva su texto en cada idioma (el del diseño)
        if not callable(in_language):
            return exc.message
        from ..ui.des_panels import readable_field  # al usarlo: bl.ui importa bl.ops

        language = i18n.language()
        field = readable_field(getattr(exc, "values", {}).get("field"), language)  # el campo por su nombre, no por su clave (UI-08; spec 032, T38)
        return str(in_language(language)) if field is None else str(in_language(language, field=field))
    return str(exc) or type(exc).__name__


def write_unavailable() -> str | None:
    """Por qué no se puede lanzar ahora una operación registrada (lo que dice el ``poll`` de
    :class:`ProvenanceAwareOperator`), en el idioma de Geoblender, o ``None`` si se puede: sin
    proyecto, sin la procedencia o en solo lectura, con su motivo."""
    reason = SESSION.unavailable()
    if reason is not None:
        return reason
    project = SESSION.project
    if project is not None and not project.writable:
        return read_only_text(project)
    return None


def read_only_text(project: Project) -> str:
    """«Proyecto en solo lectura: <motivo>», en el idioma de Geoblender: el motivo de
    ``core.project`` sin el «Solo lectura: » con que empieza, que el texto ya dice (T71)."""
    from ...core.provenance.operations import READ_ONLY_PREFIX  # al usarlo: no al registrar

    reason = str(project.status.message).removeprefix(READ_ONLY_PREFIX)
    return tr("Read-only project: {reason}", reason=reason)


# La versión activa (spec 009, T20) ---------------------------------------------------------

CHOOSE_VERSION_PANEL = CHOOSE_PANEL
"""La ventana que pide elegir o crear una versión (``bl.ui.version_panels``; RF-009-05)."""


def requires_version(op_type: str) -> bool:
    """Si ``op_type`` es un tipo de operación de versión (``OperationDef.scope``; RF-009-05):
    se registra en la revisión abierta de la versión activa. Uno sin registrar, no."""
    definition = contract.OPERATIONS.get(op_type)
    return definition is not None and definition.scope == params.VERSION_SCOPE


def version_unavailable(op_type: str) -> str | None:
    """«Versión no editable» (RF-009-21): si ``op_type`` es de versión y la versión activa es
    SUPERADO o DESCARTADO, el texto de RF-009-04 en el idioma de Geoblender («V01 está en estado
    SUPERADO: cree una versión nueva a partir de ella»); si no, ``None``. Sin versión activa,
    ``None``: la orden sigue disponible y, al lanzarla, pide una (:func:`open_version_dialog`).
    Con lo ya leído de las versiones (``bl.scene.versions``): no lee el proyecto."""
    if not requires_version(op_type):
        return None
    return scene_versions.not_editable_text()


def version_required_text() -> str:
    """«Esta orden es de una versión: elija la versión activa o cree una (Proyecto ▸
    Versiones)», en el idioma de Geoblender (RF-009-05; ``core.version_required``)."""
    return version_render("core.version_required", language=i18n.language())


def open_version_dialog() -> set[str]:
    """Abre la ventana que pide elegir o crear una versión (:data:`CHOOSE_VERSION_PANEL`;
    RF-009-05); si no se puede abrir (sin ventana), lo deja en el registro técnico y devuelve
    ``{"CANCELLED"}``."""
    try:
        return set(_call_panel(CHOOSE_VERSION_PANEL))
    except RuntimeError:
        LOGGER.warning("No se pudo abrir la ventana que pide la versión activa", exc_info=True)
        return {"CANCELLED"}


def ensure_ready(op_type: str, inputs: Sequence[Any] = (), *, report: Report | None = None,
                 dialog: bool = False, version: str | None = None) -> Ready | None:
    """La puerta antes de empezar una operación de tipo ``op_type`` que consume ``inputs``
    (``core.provenance.operations.Use``) en el proyecto de la sesión, con lo que su
    comprobación de apertura aún no ha comprobado (RF-008-10, RF-008-21, RF-008-56 a 58; plan
    §5.3.4 «Calcular» y §5.4.5), y la versión activa ``version`` (uid; spec 009, RF-009-05,
    plan A3: lo que consume una de un tipo de versión, en el ámbito de su versión, como lo
    registrará ``begin_operation``; :meth:`ProvenanceAwareOperator.begin` pasa la de la
    sesión). Devuelve el ``Ready`` de la puerta (sus avisos ya dichos, y lo que consume que
    está obsoleto) si se puede ejecutar; si no, dice por qué con ``report``
    (``Operator.report``; sin él, en los avisos de la sesión) y devuelve ``None``:

    - sin proyecto, sin la procedencia o en solo lectura: su motivo;
    - con algo aún sin comprobar o un hash largo pedido: «Comprobando el proyecto…: espere a
      que termine» (aviso), y lo pedido se hace (:meth:`ProvenanceSession.request_hashes`);
    - con una entrada cambiada sin decidir aguas arriba (RF-008-10) y ``dialog`` (la orden se
      lanzó desde la interfaz), abre su diálogo (:func:`open_input_dialog`) y lo dice como
      aviso; sin ``dialog`` (un guion), como error, igual que lo que falta, está bloqueado o
      dañado."""
    say = _notify if report is None else report
    unavailable = write_unavailable()
    if unavailable is not None:
        say({"ERROR"}, unavailable)
        return None
    from ...core.provenance import gate  # al usarlo: registrar no lo carga

    language = i18n.language()
    try:
        result = gate.can_run(SESSION.project, op_type, inputs, pending=SESSION.pending,
                              version=version)
    except GeoblenderError as exc:
        say({"ERROR"}, error_text(exc))
        return None
    if isinstance(result, gate.Pending):
        SESSION.request_hashes()
        say({"WARNING"}, result.text(language))
        return None
    if isinstance(result, gate.Blocked):
        changed = [reason for reason in result.reasons
                   if reason.kind is gate.BlockKind.INPUT_CHANGED]
        opened = bool(dialog and changed)
        if opened:
            open_input_dialog(changed[0])
        say({"WARNING"} if opened else {"ERROR"}, result.text(language))
        return None
    for notice in result.notices:
        say({"WARNING"}, notice.text(language))
    return result


def open_input_dialog(reason: BlockReason) -> set[str]:
    """Abre el diálogo de la entrada cambiada de ``reason`` (RF-008-10, RF-008-61; plan
    §5.3.2): la orden :data:`RESOLVE_INPUT` con su ``input_uid`` (Actualizar, Mantener la copia
    y Cancelar; T52). Si no se puede abrir, lo deja en el registro técnico y devuelve
    ``{"CANCELLED"}``."""
    group, name = RESOLVE_INPUT.split(".")
    try:
        operator = getattr(getattr(bpy.ops, group), name)
        values: dict[str, Any] = {}
        if "input_uid" in operator.get_rna_type().properties.keys():
            values["input_uid"] = reason.uid or ""
        return set(operator("INVOKE_DEFAULT", **values))
    except (RuntimeError, KeyError, AttributeError, TypeError):
        LOGGER.warning("No se pudo abrir el diálogo de la entrada cambiada «%s»", reason.name,
                       exc_info=True)
        return {"CANCELLED"}


def check_write_target(path: str | os.PathLike[str]) -> None:
    """Rechaza (``ProvenanceError``, sin escribir nada) que un módulo escriba en ``path`` un
    entregable o cualquier fichero fuera de lo que gestiona el proyecto, si es o está dentro de
    una carpeta de solo lectura (:func:`read_only_dirs`, las de ahora), de la carpeta de la
    fuente de una entrada del proyecto de la sesión que está fuera de él o es el fichero de una
    fuente que está dentro (RF-008-15; ``core.inputs.guard.check_write_target``)."""
    project = SESSION.project
    if project is not None and (project.closed or project.header_only):
        project = None  # no se puede leer: cuentan solo las carpetas de solo lectura
    guard_write_target(path, project=project, read_only=read_only_dirs())


def pending_ingests() -> dict[str, str]:
    """Los trabajos lanzados en esta sesión con :func:`launch_job` cuya operación aún no se ha
    incorporado: su ``job_uid`` y el uid de su operación."""
    return {job_uid: entry.handle.uid for job_uid, entry in _STATE.jobs.items()}


def job_note(snapshot: JobSnapshot) -> str | None:
    """La nota de un trabajo en la lista de trabajos (``bl.ui.jobs.set_note_provider``;
    RF-008-23): «pendiente de incorporar» si su operación aún no se ha incorporado; si no,
    ``None``."""
    if snapshot.job_uid not in _STATE.jobs:
        return None
    return messages.render("core.result_pending", language=i18n.language())


def launch_job(handle: OperationHandle, worker: str, *, label: str,
               params: Mapping[str, Any] | None = None, paths: Mapping[str, Path] | None = None,
               on_finish: Callable[[JobResult], object] | None = None,
               inputs: Mapping[str, Path] | None = None, site_override: Path | None = None,
               arrays: Mapping[str, Any] | None = None, **request: Any) -> JobHandle:
    """Lanza el trabajo de la 004 de la operación ``handle`` («en curso» desde
    ``begin_operation``; RF-008-51, RF-008-20; plan §5.3.4 «Calcular») con el monitor de los
    trabajos, que lo sigue en la barra de estado: tipo ``worker``, nombre visible ``label``,
    ``params``, las rutas absolutas ``paths`` (en la línea de órdenes, nunca en la petición) y
    lo demás de ``jobs.protocol.new_request`` (``request``), con el ``operation_uid`` de la
    operación, el proyecto y su módulo como dueño. ``inputs`` (spec 006, T28): los ficheros
    del proyecto que lee, por nombre, que se copian a ``in/`` de su carpeta antes de lanzarlo
    (``JobDir.copy_input``; la petición lleva su ruta relativa, ARQ-11); ``arrays`` (spec 006,
    T35): los arrays de numpy que calcula el módulo, por nombre, que se escriben en ``in/``
    tal cual, sin copia ni huellas (``JobDir.write_array``; lo que lee un TIN de 300.000
    puntos, en centésimas en vez de décimas del hilo de Blender, RNF-006-09);
    ``site_override``: la carpeta ``site`` de su intérprete (las ruedas de la extensión, plan
    004 §5.3.3). Al terminar, en el hilo de Blender, llama a ``on_finish`` con su
    ``JobResult``: ahí (o después) el módulo la incorpora con
    :func:`ingest_job_result`; si el trabajo no terminó bien y no la incorporó, la operación
    queda cancelada o fallida con el motivo de la 004. Hasta incorporarla, «pendiente de
    incorporar» (:func:`job_note`). Si no se puede lanzar, la operación queda fallida con el
    motivo y el error sigue: :class:`RuntimeError` sin lanzador de trabajos, ``JobError`` con
    una petición o una entrada que no valen y :class:`ValueError` con una ruta que no vale."""
    from ...core.provenance.operations import failure_reason

    try:
        runner = jobs_ops.MONITOR.runner
        if runner is None or runner.closed:
            raise RuntimeError("no hay lanzador de trabajos: Geoblender aún no ha preparado la "
                               "carpeta de los trabajos")
        job_request = new_request(worker, label=label, owner=handle.definition.module,
                                  params=params, project_uid=handle.project_uid,
                                  operation_uid=handle.uid, **request)
        finished = functools.partial(_job_finished, job_request.job_uid)
        job: Any = job_request
        if inputs or arrays:
            job = _prepare_inputs(runner, job_request, inputs or {}, arrays)
        job = jobs_ops.MONITOR.submit(job, on_finish=finished, paths=paths,
                                      site_override=site_override)
    except Exception as exc:
        try:
            handle.fail(failure_reason(exc))
        except Exception:  # noqa: BLE001 - el error que sigue es el de lanzarlo
            LOGGER.warning("La operación «%s» (%s) sigue «en curso»: no se pudo dejar fallida",
                           handle.op_type, handle.uid, exc_info=True)
        raise
    _STATE.jobs[job.job_uid] = _PendingJob(handle, label, on_finish)
    return job


def submit_job(worker: str, *, label: str, owner: str, params: Mapping[str, Any] | None = None,
               arrays: Mapping[str, Any] | None = None,
               on_finish: Callable[[JobResult], object] | None = None,
               **request: Any) -> JobHandle:
    """Lanza con el monitor de los trabajos (que lo sigue en la barra de estado) un trabajo de
    la 004 que **no es de ninguna operación** (spec 005, T29: los arrays de la vista de los
    sondeos, que no escriben en el proyecto ni registran nada): tipo ``worker``, nombre visible
    ``label``, dueño ``owner`` (su módulo), ``params``, los arrays de numpy ``arrays``
    escritos en su ``in/`` (como en :func:`launch_job`) y lo demás de
    ``jobs.protocol.new_request`` (``request``). Al terminar, en el hilo de Blender, llama a
    ``on_finish`` con su ``JobResult``. Quien lo lanza lee sus resultados y lo da por
    incorporado (:func:`release_job`). :class:`RuntimeError` sin lanzador de trabajos;
    ``JobError`` con una petición que no vale."""
    runner = _session_runner()
    if runner is None:
        raise RuntimeError("no hay lanzador de trabajos: Geoblender aún no ha preparado la "
                           "carpeta de los trabajos")
    job_request = new_request(worker, label=label, owner=owner, params=params, **request)
    job: Any = job_request
    if arrays:
        job = _prepare_inputs(runner, job_request, {}, arrays)
    return jobs_ops.MONITOR.submit(job, on_finish=on_finish)


def _prepare_inputs(runner: JobRunner, request: JobRequest, inputs: Mapping[str, Path],
                    arrays: Mapping[str, Any] | None = None) -> Any:
    """La carpeta del trabajo de ``request`` (``JobRunner.prepare``) con ``inputs`` copiados a
    su ``in/`` (``JobDir.copy_input``, con su huella), ``arrays`` escritos en él
    (``JobDir.write_array``) y su petición con sus rutas relativas (releída tras ``prepare``,
    que fija su entorno y su tiempo máximo). Si algo falla, el error sigue y no queda la
    carpeta."""
    import dataclasses
    import shutil

    from ...jobs.protocol import read_request, write_request

    folder = runner.prepare(request)
    try:
        prepared = read_request(folder)
        copied = {name: folder.copy_input(path, name, job=request.label)
                  for name, path in inputs.items()}
        copied.update((name, folder.write_array(name, array))
                      for name, array in (arrays or {}).items())
        write_request(folder, dataclasses.replace(prepared,
                                                  inputs={**dict(prepared.inputs), **copied}))
    except BaseException:
        shutil.rmtree(folder.path, ignore_errors=True)
        raise
    return folder


def _job_finished(job_uid: str, result: JobResult) -> None:
    """El aviso de fin de un trabajo de :func:`launch_job` (en el sondeo del monitor, en el
    hilo de Blender): el ``on_finish`` del módulo y, si el trabajo no terminó bien y la
    operación sigue sin incorporar, :func:`ingest_job_result`, que la deja cancelada o fallida
    con el motivo de la 004."""
    entry = _STATE.jobs.get(job_uid)
    if entry is None:
        return
    try:
        if entry.on_finish is not None:
            entry.on_finish(result)
    finally:
        if job_uid in _STATE.jobs and result.state != _SUCCEEDED:
            ingest_job_result(entry.handle, result)


def ingest_job_result(
    handle: OperationHandle,
    result: JobResult,
    outputs: Sequence[DatasetSpec] | IngestWriter = (),
    *,
    figures: Sequence[FigureSpec] = (),
    software: Mapping[str, str] | None = None,
    message: str | None = None,
) -> IngestOutcome:
    """Incorpora a su operación ``handle`` el trabajo de la 004 que terminó con ``result``
    (RF-008-20, RF-008-23; plan §5.4.7): su final y la procedencia técnica de su
    ``state.json`` (``jobs.ingest.job_outcome``) → ``core.provenance.operations.ingest_job``
    con ``outputs`` (las salidas ya guardadas o la función que escribe los resultados del
    módulo en la transacción y las devuelve), ``figures``, ``software`` y ``message`` → el
    lanzador lo da por incorporado (``mark_ingested``: se borran sus entradas y sus
    resultados). Devuelve el ``IngestOutcome`` (hecha, y obsoleta si algo de lo que consumió
    cambió mientras se calculaba; o cancelada o fallida con el motivo de la 004); hecha, la
    apunta en el diario de Ctrl+Z (``bl.scene.undo_watch``; RF-008-32). Si la incorporación
    falla, el error sigue: la operación queda fallida y el trabajo, con sus resultados, sin
    incorporar; en solo lectura o con el proyecto cerrado, sigue «pendiente de
    incorporar»."""
    from ...core.provenance.operations import ingest_job
    from ...jobs.ingest import job_outcome

    outcome = job_outcome(result, result.job_dir)
    try:
        ingested = ingest_job(handle.project, handle, outcome, outputs, figures=figures,
                              software=software, message=message)
    except BaseException:
        if not _still_pending(handle):
            _STATE.jobs.pop(result.job_uid, None)
        raise
    _STATE.jobs.pop(result.job_uid, None)
    _release(result.job_uid)
    _STATE.begun.pop(handle.uid, None)
    if ingested.ingested:  # hecha: Ctrl+Z no la deshace (RF-008-32)
        undo_watch.record(UndoKind.OPERATION, handle.op_type)
    elif result.state == _SUCCEEDED:  # el trabajo terminó bien y la operación, no (T57)
        _tell_ending(result.job_uid, str(ingested.status), ingested.reason)
    return ingested


def release_job(job_uid: str) -> None:
    """Da por incorporado el trabajo ``job_uid`` de :func:`launch_job` cuya operación ya
    terminó el módulo sin incorporarlo (spec 006, T28: una importación que reutiliza su entrada
    queda «cancelada» con el aviso, RF-008-54, o la persona cancela la que esperaba su
    decisión): deja de estar «pendiente de incorporar» y el lanzador lo da por incorporado
    (``mark_ingested``: se borran sus entradas y sus resultados). Si su operación quedó
    fallida o cancelada (un TIN con roturas que se cruzan, una entrada ya registrada), lo dice
    (:func:`_tell_ending`; spec 006, T57)."""
    entry = _STATE.jobs.pop(job_uid, None)
    _release(job_uid)
    if entry is not None:
        _tell_state(job_uid, entry.handle)


ENDING_REPORTS: Mapping[str, str] = MappingProxyType({"failed": "ERROR",
                                                       "cancelled": "WARNING"})
"""Cómo va al registro de Blender el motivo de una operación que no se hizo al incorporar su
trabajo (spec 006, T57): fallida, como error; cancelada, como aviso."""


def _tell_state(job_uid: str, handle: OperationHandle) -> None:
    """Lee cómo quedó la operación ``handle`` del trabajo ``job_uid`` que se acaba de soltar
    y, si quedó fallida o cancelada, lo dice (:func:`_tell_ending`). Si no se puede leer (el
    proyecto cerrado, la red), solo queda en el registro técnico."""
    from ...core.provenance.operations import operation_state

    try:
        state = operation_state(handle.project, handle.uid)
    except (GeoblenderError, sqlite3.Error, OSError, ValueError):
        LOGGER.warning("No se pudo leer cómo quedó la operación «%s» (%s)", handle.op_type,
                       handle.uid, exc_info=True)
        return
    if state is not None:
        _tell_ending(job_uid, str(state.status), state.reason)


def _tell_ending(job_uid: str, status: str, reason: str | None) -> None:
    """Un trabajo que terminó bien cuya operación quedó ``status`` con ``reason`` al
    incorporarlo (spec 006, T57; RF-004-07, RF-006-28): si quedó fallida o cancelada, su
    aviso en la barra de estado lo dice con el principio del motivo, no «Terminado»
    (``JobMonitor.end_operation``), y el motivo entero va al registro de Blender como error o
    como aviso (``report_later``, :data:`ENDING_REPORTS`), salvo dentro de
    :func:`caller_reports`; si no (hecha, en curso), nada."""
    kind = ENDING_REPORTS.get(status)
    if kind is None:
        return
    text = (reason or "").strip() or status
    jobs_ops.MONITOR.end_operation(job_uid, status, text)
    if not _STATE.caller_reports:
        jobs_ops.report_later(kind, text)


@contextmanager
def caller_reports() -> Iterator[None]:
    """Lo que acaba dentro lo informa quien llama (un operador, con ``Operator.report``): el
    final de una operación que no se hizo se dice en la barra de estado, pero no se repite en
    el registro de Blender (spec 006, T57)."""
    _STATE.caller_reports += 1
    try:
        yield
    finally:
        _STATE.caller_reports -= 1


def _still_pending(handle: OperationHandle) -> bool:
    """Si la operación sigue «pendiente de incorporar» en el proyecto (si no se puede leer,
    se da por pendiente)."""
    from ...core.provenance.lineage import ResultState, result_state

    try:
        return result_state(handle.project, handle.uid).state is ResultState.PENDING
    except Exception:  # noqa: BLE001 - sin poder leerlo, sigue pendiente
        return True


def _release(job_uid: str) -> None:
    """El lanzador da el trabajo por incorporado (``JobRunner.mark_ingested``), esperando
    como mucho :data:`RELEASE_WAIT_S` a que acabe su hilo; si no puede, lo deja en el registro
    técnico (el trabajo queda en la lista, con sus resultados)."""
    runner = jobs_ops.MONITOR.runner
    if runner is None or runner.closed:
        return
    deadline = time.monotonic() + RELEASE_WAIT_S
    while True:
        try:
            runner.mark_ingested(job_uid)
            return
        except ValueError:
            if time.monotonic() >= deadline:
                LOGGER.warning("El trabajo %s no se pudo dar por incorporado", job_uid,
                               exc_info=True)
                return
            time.sleep(0.002)
        except OSError:
            LOGGER.warning("El trabajo %s no se pudo dar por incorporado", job_uid,
                           exc_info=True)
            return


def on_jobs_removed(job_uids: tuple[str, ...], why: str) -> None:
    """Lo que se apunta en ``bl.ops.jobs`` (RF-008-23; plan §5.4.7): de cada trabajo de esta
    sesión cuya carpeta se borró sin incorporar su operación (``why``: descartarlo en la
    lista, limpiar o la purga por antigüedad), la operación pasa a «no incorporada» con el
    motivo (:data:`NOT_INGESTED_REASONS`). Si no se puede (solo lectura, proyecto cerrado),
    sigue «en curso» y queda en el registro técnico."""
    from ...core.provenance.operations import mark_not_ingested

    template = NOT_INGESTED_REASONS.get(why, NOT_INGESTED_REASONS[jobs_ops.REMOVED_CLEANED])
    for job_uid in job_uids:
        entry = _STATE.jobs.pop(job_uid, None)
        if entry is None:
            continue
        handle = entry.handle
        try:
            mark_not_ingested(handle.project, handle.uid, template.format(job=entry.label))
        except Exception:  # noqa: BLE001 - la limpieza de los trabajos sigue
            LOGGER.warning("La operación «%s» (%s) sigue «en curso»: no se pudo dejar «no "
                           "incorporada»", handle.op_type, handle.uid, exc_info=True)


def settle_operations() -> None:
    """Lo empezado con :meth:`ProvenanceAwareOperator.begin` que ya terminó (RF-008-32; plan
    §5.4.11): cada operación hecha se apunta en el diario de Ctrl+Z
    (``bl.scene.undo_watch.record``, que sella las escenas), en el orden en que empezó, y se
    olvida, como las que terminaron de otro modo; las que siguen «en curso» (un modal, un trabajo
    aún sin incorporar) esperan. La base lo llama al volver de cada ``execute`` y cada ``modal``
    de la orden de un módulo, antes de que Blender empuje su paso de deshacer: ese paso lleva ya
    su número. Si no se puede leer el proyecto (cerrado, la red), las olvida y lo deja en el
    registro técnico."""
    begun = _STATE.begun
    if not begun:
        return
    from ...core.provenance.operations import OperationStatus, operation_statuses

    projects: dict[int, list[OperationHandle]] = {}
    for handle in begun.values():
        projects.setdefault(id(handle.project), []).append(handle)
    for handles in projects.values():
        project = handles[0].project
        statuses: Mapping[str, OperationStatus] = {}
        try:
            if not project.closed:
                statuses = operation_statuses(project, [handle.uid for handle in handles])
        except (GeoblenderError, sqlite3.Error, OSError):
            LOGGER.warning("No se pudo leer el estado de las operaciones empezadas en «%s»",
                           project.name, exc_info=True)
        for handle in handles:
            status = statuses.get(handle.uid)
            if status is OperationStatus.RUNNING:
                continue
            begun.pop(handle.uid, None)
            if status is OperationStatus.DONE:
                undo_watch.record(UndoKind.OPERATION, handle.op_type)


def _settled_execute(method: Callable[[Any, Any], set[str]]) -> Callable[[Any, Any], set[str]]:
    """``execute`` de la orden de un módulo y, al volver, :func:`settle_operations` (con dos
    argumentos explícitos: Blender cuenta los de cada función de un operador)."""

    @functools.wraps(method)
    def execute(self: Any, context: Any) -> set[str]:
        try:
            return method(self, context)
        finally:
            settle_operations()

    return execute


def _settled_modal(
    method: Callable[[Any, Any, Any], set[str]],
) -> Callable[[Any, Any, Any], set[str]]:
    """``modal`` de la orden de un módulo y, al volver, :func:`settle_operations`."""

    @functools.wraps(method)
    def modal(self: Any, context: Any, event: Any) -> set[str]:
        try:
            return method(self, context, event)
        finally:
            settle_operations()

    return modal


class ProvenanceAwareOperator:
    """La base de los operadores de los módulos que lanzan una operación registrada (plan
    §5.3.4 «Calcular», «Exportar» y «Mostrar»; RF-008-10, RF-008-15, RF-008-20, RF-008-23,
    RF-008-51, RF-008-61), junto con ``bpy.types.Operator``::

        class GEOBLENDER_OT_gis_resample(ProvenanceAwareOperator, bpy.types.Operator): ...

    Declara :attr:`provenance_op_type`, el tipo de su ``OperationDef`` (cuyo ``commands``
    lleva su ``bl_idname``), y, si consume algo, :meth:`provenance_inputs`. Da:

    - ``poll``: sin proyecto, sin la procedencia o en solo lectura, no está disponible y dice
      por qué (:func:`write_unavailable`);
    - ``description``: la suya con su estado de comando (RF-008-61; ``bl.ui.provenance``): el
      aviso de la entrada cambiada de la que depende y «Obsoleto: cambió …» de sus
      resultados; en los menús, la orden lleva además la insignia ⚠ (``bl.ui.drawing``);
    - ``invoke`` (desde la interfaz) → ``execute``: la puerta abrirá el diálogo de una entrada
      cambiada; un ``invoke`` propio llama a ``super().invoke`` o pone antes
      ``self.provenance_dialog = True``;
    - :meth:`begin` (la puerta y ``begin_operation``; :meth:`begin_each`, varias de una vez,
      spec 005, T55), :meth:`launch_job` (su trabajo de la
      004, que el módulo incorpora con :func:`ingest_job_result`) y :meth:`check_write_target`
      (antes de escribir un entregable); cada una dice lo que impide seguir con
      ``Operator.report`` y devuelve ``None`` o falso;
    - Ctrl+Z (RF-008-32): su ``execute`` y su ``modal`` quedan envueltos al definir la clase
      (``__init_subclass__``) y, al volver, apuntan en el diario de Ctrl+Z la operación que
      :meth:`begin` empezó y quedó hecha (:func:`settle_operations`; la de un trabajo, al
      incorporarla), antes del paso de deshacer de Blender;
    - la versión activa (spec 009, T20; RF-009-05, RF-009-04, RF-009-21; plan A3, A11): una orden
      de un tipo de **versión** se registra en la revisión abierta de la versión activa de la
      sesión (:meth:`begin` la pasa a la puerta y a ``begin_operation``, T32; a uno de proyecto
      no le cambia nada).
      Sin versión activa, lanzada desde la interfaz abre la ventana que pide elegir o crear una
      (:func:`open_version_dialog`) y no hace nada más; desde un guion, se niega con su texto.
      Con la activa SUPERADO o DESCARTADO, «Versión no editable»: su ``poll`` y su descripción
      dicen el texto de RF-009-04 y los menús la dibujan desactivada (``bl.ui.provenance``,
      ``commands.register_check`` de las órdenes que declaran los tipos de versión).

    Los operadores no calculan (ARQ): validan, llaman al dominio y presentan el resultado."""

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Envuelve el ``execute`` y el ``modal`` que define la orden del módulo para que, al
        volver, apunten en el diario de Ctrl+Z lo hecho (:func:`settle_operations`)."""
        super().__init_subclass__(**kwargs)
        for name, settled in (("execute", _settled_execute), ("modal", _settled_modal)):
            method = cls.__dict__.get(name)
            if callable(method):
                setattr(cls, name, settled(method))

    # Sin anotaciones: Blender toma las de la clase por propiedades del operador.
    provenance_op_type = ""
    """El tipo de la operación que lanza (``gis.resample``)."""

    provenance_dialog = False
    """Si se lanzó desde la interfaz (``invoke``): la puerta abre el diálogo de una entrada
    cambiada; desde un guion, solo lo dice."""

    @classmethod
    def poll(cls, context: Any) -> bool:
        reason = write_unavailable() or version_unavailable(cls.provenance_op_type)
        if reason is not None:
            cls.poll_message_set(reason)  # type: ignore[attr-defined]
            return False
        return True

    @classmethod
    def description(cls, context: Any, properties: Any) -> str:
        """Su descripción emergente con su estado de comando (RF-008-61; BS §7.3) y, con la
        versión activa no editable, el porqué (RF-009-21)."""
        about = described(context, cls.bl_idname,  # type: ignore[attr-defined]
                          getattr(cls, "bl_description", ""))
        note = version_unavailable(cls.provenance_op_type)
        return about if note is None else with_note(about, note)

    def provenance_inputs(self, context: Any) -> Sequence[Any]:
        """Lo que consume la operación (``Use``): por defecto, nada."""
        return ()

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Desde la interfaz: sin versión activa, una orden de un tipo de versión abre la
        ventana que pide elegir o crear una y no hace nada más (RF-009-05); si no, ``execute``
        (la puerta abrirá el diálogo de una entrada cambiada)."""
        self.provenance_dialog = True
        if requires_version(self.provenance_op_type) and \
                scene_versions.active_version() is None:
            open_version_dialog()
            return {"CANCELLED"}
        return self.execute(context)  # type: ignore[attr-defined]

    def _version_refusal(self) -> str | None:
        """Lo que impide empezar una operación de su tipo por la versión activa (RF-009-05,
        RF-009-04): de un tipo de versión sin versión activa, :func:`version_required_text` (y,
        lanzada desde la interfaz, abre :func:`open_version_dialog`); con una SUPERADO o
        DESCARTADO, «Versión no editable»; si nada, ``None``."""
        op_type = self.provenance_op_type
        if not requires_version(op_type):
            return None
        if scene_versions.active_version() is None:
            if self.provenance_dialog:
                open_version_dialog()
            return version_required_text()
        return version_unavailable(op_type)

    def begin(self, context: Any, *, settings: Mapping[str, Any] | None = None,
              params: Sequence[str] = (), executor: str = "blender",
              group_uid: str | None = None,
              supersedes: str | None = None, op_type: str | None = None,
              inputs: Sequence[Any] | None = None) -> OperationHandle | None:
        """La puerta (:func:`ensure_ready`, con el diálogo si se lanzó desde la interfaz) y, si
        se puede, la operación «en curso» (``begin_operation`` con ``settings``, lo de
        :meth:`provenance_inputs`, los parámetros ``params`` y ``executor``: ``blender``, o
        ``job_thread``/``job_process`` para un trabajo, que al incorporarla dice dónde corrió
        de verdad), con la versión activa de la sesión (spec 009: una de un tipo de versión,
        en su revisión abierta). Con ``op_type`` (y lo que consume, ``inputs``), una operación
        de otro tipo que la orden encadena a la suya (spec 011, D-16: las toneladas tras la
        cubicación). ``None`` si no se puede (ya dicho)."""
        refusal = self._version_refusal()
        if refusal is not None:
            self.report({"ERROR"}, refusal)  # type: ignore[attr-defined]
            return None
        op_type = self.provenance_op_type if op_type is None else op_type
        inputs = tuple(self.provenance_inputs(context) if inputs is None else inputs)
        version = scene_versions.active_version()
        ready = ensure_ready(op_type, inputs,
                             report=self.report,  # type: ignore[attr-defined]
                             dialog=self.provenance_dialog, version=version)
        if ready is None:
            return None
        from ...core.provenance.operations import begin_operation

        try:
            handle = begin_operation(SESSION.project, op_type,
                                     settings=dict(settings or {}), inputs=list(inputs),
                                     params=list(params), executor=executor,
                                     group_uid=group_uid, supersedes=supersedes,
                                     version=version)
        except GeoblenderError as exc:
            self.report({"ERROR"}, error_text(exc))  # type: ignore[attr-defined]
            return None
        _STATE.begun[handle.uid] = handle  # hecha, al diario de Ctrl+Z (settle_operations)
        return handle

    def begin_each(self, context: Any, settings: Sequence[Mapping[str, Any]], *,
                   params: Sequence[str] = (), executor: str = "blender",
                   group_uid: str | None = None) -> list[OperationHandle] | None:
        """:meth:`begin` de varias operaciones de su tipo, una por cada uno de los
        ``settings`` (spec 005, T55; RNF-005-06: una orden que lee varios ficheros): la puerta
        **una vez** y todas «en curso» en una sola transacción
        (``core.provenance.operations.begin_operations``), en su orden y cada una como con
        :meth:`begin`. ``None`` si no se puede empezar ninguna (ya dicho): si una no se
        puede, ninguna."""
        refusal = self._version_refusal()
        if refusal is not None:
            self.report({"ERROR"}, refusal)  # type: ignore[attr-defined]
            return None
        inputs = tuple(self.provenance_inputs(context))
        version = scene_versions.active_version()
        ready = ensure_ready(self.provenance_op_type, inputs,
                             report=self.report,  # type: ignore[attr-defined]
                             dialog=self.provenance_dialog, version=version)
        if ready is None:
            return None
        from ...core.provenance.operations import begin_operations

        try:
            handles = begin_operations(SESSION.project, self.provenance_op_type,
                                       settings=[dict(item) for item in settings],
                                       inputs=list(inputs), params=list(params),
                                       executor=executor, group_uid=group_uid,
                                       version=version)
        except GeoblenderError as exc:
            self.report({"ERROR"}, error_text(exc))  # type: ignore[attr-defined]
            return None
        for handle in handles:  # hechas, al diario de Ctrl+Z (settle_operations)
            _STATE.begun[handle.uid] = handle
        return handles

    def launch_job(self, handle: OperationHandle, worker: str, *, label: str,
                   params: Mapping[str, Any] | None = None,
                   paths: Mapping[str, Path] | None = None,
                   on_finish: Callable[[JobResult], object] | None = None,
                   inputs: Mapping[str, Path] | None = None,
                   site_override: Path | None = None,
                   arrays: Mapping[str, Any] | None = None,
                   **request: Any) -> JobHandle | None:
        """:func:`launch_job`; si no se puede lanzar (la operación queda fallida), lo dice y
        devuelve ``None``."""
        try:
            return launch_job(handle, worker, label=label, params=params, paths=paths,
                              on_finish=on_finish, inputs=inputs, site_override=site_override,
                              arrays=arrays, **request)
        except RuntimeError:
            self.report({"ERROR"},  # type: ignore[attr-defined]
                        tr("Geoblender has not prepared the jobs folder yet"))
        except (GeoblenderError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))  # type: ignore[attr-defined]
        return None

    def check_write_target(self, path: str | os.PathLike[str]) -> bool:
        """:func:`check_write_target`: si no se puede escribir en ``path``, lo dice (nombrando
        la carpeta o la entrada) y devuelve falso."""
        try:
            check_write_target(path)
        except GeoblenderError as exc:
            self.report({"ERROR"}, error_text(exc))  # type: ignore[attr-defined]
            return False
        return True


# Parámetros del proyecto (T50) ------------------------------------------------------------

TRANSLATION_CONTEXT = "Geoblender"
SET_PARAMETER = "geoblender.core_set_parameter"
SET_PARAMETER_WIDTH = 520
_HIDDEN = {"HIDDEN", "SKIP_SAVE"}  # las pone quien la lanza (la fila, el aviso)
_FIELD = {"SKIP_SAVE"}  # las rellena el diálogo: nunca las de la vez anterior

KIND_ITEMS = [
    ("MEDIDO", "MEASURED", ""),
    ("CALCULADO", "CALCULATED", ""),
    ("ADOPTADO", "ADOPTED", ""),
    ("HIPOTESIS", "ASSUMPTION", ""),
]
"""Los tipos de un parámetro (identificador = nombre de ``ParamKind``). CALCULADO a mano se
rechaza con el texto de la spec §8: solo se adopta una cifra (``from_figure_uid``)."""

SOURCE_KIND_ITEMS = [
    ("DOCUMENT", "Document", ""),
    ("STANDARD", "Standard", ""),
    ("PERSON", "Person", ""),
    ("OPERATION", "Operation", ""),
    ("ALGORITHM", "Algorithm", ""),
]
"""Las clases de origen (identificador = nombre de ``SourceKind``)."""

PARAMETER_SCOPE_ITEMS = [
    ("PROJECT", "The project", ""),
    ("VERSION", "Only the active version", ""),
]
"""Para quién es el cambio de un parámetro que su módulo admite por versión, con una versión
activa (spec 009, RF-009-29; D-19): el proyecto (vale en las versiones sin valor propio) o solo
la versión activa."""


@dataclass(frozen=True)
class ScopeChoice:
    """Lo que pregunta Cambiar parámetro… de un parámetro de versión con una versión activa
    (spec 009, RF-009-29): su uid, su código y, si es SUPERADO o DESCARTADO, por qué no se
    puede elegir (el texto de RF-009-04; ``None`` si es editable)."""

    version_uid: str
    code: str
    refusal: str | None = None


def scope_choice(key: str) -> ScopeChoice | None:
    """Si Cambiar parámetro… de ``key`` pregunta el ámbito (RF-009-29, D-19): su módulo lo
    admite por versión y hay una versión activa; si no (o el parámetro es de un módulo que no
    está cargado), ``None``: solo el del proyecto. Con lo ya leído: no lee el proyecto."""
    definition = params.definition(key)  # la registrada o la de su familia (ADR-0027)
    shown = scene_versions.active()
    if definition is None or definition.scope != params.VERSION_SCOPE or shown is None:
        return None
    return ScopeChoice(shown.uid, shown.code, scene_versions.not_editable_text())


class _DateText(ValueError):
    """Una fecha de la decisión que no es DD/MM/AAAA (ni una hora UTC de un guion)."""


def _call_panel(name: str) -> set[str]:
    """Abre la ventana emergente ``name`` con ``wm.call_panel``; sigue abierta aunque el
    ratón salga de ella (``keep_open``), hasta pulsar fuera o Esc."""
    return bpy.ops.wm.call_panel(name=name, keep_open=True)


def typed_value(value: Any, language: str) -> str:
    """Un valor registrado como se teclea en el diálogo, en la unidad del parámetro y sin ella
    («1,15», «0,35», «[5; 15]», «sí»; «» sin valor), para que el mismo texto se lea igual: sin
    separador de miles («500000»; en inglés, la coma de miles no se lee: T71)."""
    if value is None:
        return ""
    if isinstance(value, tuple):
        separator = "; " if language == "es" else ", "
        return "[" + separator.join(params.format_value(item, language, grouped=False)
                                    for item in value) + "]"
    return params.format_value(value, language, grouped=False)


def _decision_date(typed: str) -> dt.date | str | None:
    """La fecha de la decisión tecleada: un día DD/MM/AAAA (o, desde un guion, una hora UTC
    ISO 8601); vacía, ahora (``None``). :class:`_DateText` si no es ninguna de las dos."""
    shown = typed.strip()
    if not shown:
        return None
    try:
        return dt.datetime.strptime(shown, "%d/%m/%Y").date()
    except ValueError:
        pass
    try:
        parse_utc(shown)
    except ValueError:
        raise _DateText(shown) from None
    return shown


def _parameters_written() -> None:
    """Tras escribir un parámetro: la lista y el historial del panel y los indicadores de la
    barra de estado (lo que dependía de él puede quedar obsoleto), sin esperar al tic."""
    from ..ui import provenance as ui  # al usarlo (ARQ-08)

    try:
        ui.fill_parameters()
    except (GeoblenderError, sqlite3.Error, OSError):
        LOGGER.warning("No se pudo volver a leer la lista de parámetros", exc_info=True)
    if ui.refresh(force=True):
        ui.redraw()


def _write_poll(cls: type) -> bool:
    """El ``poll`` de las órdenes que escriben en el proyecto: dice por qué no se puede."""
    reason = write_unavailable()
    if reason is not None:
        cls.poll_message_set(reason)  # type: ignore[attr-defined]
        return False
    return True


# --- Las reglas de un módulo al cambiar sus parámetros (spec 015, T39) -------------------------

type ParameterCheck = Callable[[Any, str, Any, str], None]
"""Lo que un módulo registra para vigilar el cambio de **sus** parámetros con «Cambiar parámetro…»:
``check(proyecto, clave, valor, uid de la versión)``, que lanza un error de Geoblender (con su texto en el idioma de
la persona: :func:`error_text`) si el ``valor`` nuevo rompe una regla que el tipo y el rango de la definición no
pueden decir (las reglas **entre** entidades de la 015: nombre único, una entidad por superficie, sin ciclos, no
proteger en «en corte y relleno»), y **solo lee**: se llama antes de abrir la transacción que escribe. **Con el cambio del proyecto
(sin versión) solo se llama a la que se registró con ``project_scope=True``** (spec 017, T49), y entonces el último argumento es
``None``: puede venirle ``None`` aunque aquí se anote ``str``."""
_PARAMETER_CHECKS: dict[str, ParameterCheck] = {}
_PROJECT_SCOPE_CHECKS: set[str] = set()
"""Los principios de ``_PARAMETER_CHECKS`` cuya comprobación **también** se llama con el cambio del proyecto (sin versión): lo que un valor del
proyecto causa en las versiones que lo heredan no se puede decir sin ellas, pero **una parte de la regla no las necesita** (spec 017, T49)."""


def register_parameter_check(prefix: str, check: ParameterCheck, *, project_scope: bool = False) -> None:
    """Registra ``check`` para las claves de parámetro que empiezan por ``prefix`` (``des.platform.``); el que había
    con ese principio, si lo había, se sustituye (idempotente). Con ``project_scope`` (**opcional**, falso por defecto: las
    reglas de las entidades de la 015 y la 016 son de una versión), la comprobación se llama también cuando el cambio es **del
    proyecto** (sin versión: ``version_uid`` es ``None``) y es **ella** quien decide qué comprobar sin una versión (spec 017, T49:
    el rango de un valor del perfil de pista y sus reglas cruzadas con los valores del proyecto)."""
    _PARAMETER_CHECKS[prefix] = check
    if project_scope:
        _PROJECT_SCOPE_CHECKS.add(prefix)
    else:
        _PROJECT_SCOPE_CHECKS.discard(prefix)


def unregister_parameter_check(prefix: str, check: ParameterCheck) -> None:
    """Quita la comprobación de ``prefix`` si es ``check`` (lo que otro registró después es suyo), y con ella su ``project_scope``; idempotente."""
    if _PARAMETER_CHECKS.get(prefix) is check:
        del _PARAMETER_CHECKS[prefix]
        _PROJECT_SCOPE_CHECKS.discard(prefix)


def check_parameter_change(project: Any, key: str, value: Any, version_uid: str | None) -> None:
    """Las comprobaciones registradas (:func:`register_parameter_check`) del cambio del valor de ``key`` a ``value`` en
    la versión ``version_uid`` (``None``: el cambio es del proyecto, sin versión: **solo** se aplican las registradas con
    ``project_scope=True``, con ``None`` por versión; las demás, las reglas de las entidades, son de una versión y no se
    aplican). Lo que rechazan, lo lanzan; no escribe nada."""
    for prefix, check in tuple(_PARAMETER_CHECKS.items()):
        if key.startswith(prefix) and (version_uid is not None or prefix in _PROJECT_SCOPE_CHECKS):
            check(project, key, value, version_uid)  # type: ignore[arg-type]


# --- Lo que un módulo añade al cambio de sus parámetros (spec 017, T29c) ----------------------

type ParameterAdjust = Callable[[Any, str, Any, dict[str, Any], str], dict[str, Any]]
"""Lo que un módulo registra para **completar** el cambio de **sus** parámetros con «Cambiar parámetro…»:
``adjust(proyecto, clave, fila, cambios, uid de la versión)`` da los ``cambios`` (lo que va a ``ParameterStore.change``: el
valor, el tipo, el origen, el decisor y el motivo, solo lo que cambia) con lo que añade el módulo (la 017: quien da a mano
la cota de una pista que había derivado el algoritmo la deja suya) y ``fila`` es la que se cambia. **Solo lee**: se llama
antes de abrir la transacción que escribe, tras las comprobaciones (:func:`register_parameter_check`)."""
_PARAMETER_ADJUSTS: dict[str, ParameterAdjust] = {}


def register_parameter_adjust(prefix: str, adjust: ParameterAdjust) -> None:
    """Registra ``adjust`` para las claves de parámetro que empiezan por ``prefix`` (``des.road.``); el que había con
    ese principio, si lo había, se sustituye (idempotente)."""
    _PARAMETER_ADJUSTS[prefix] = adjust


def unregister_parameter_adjust(prefix: str, adjust: ParameterAdjust) -> None:
    """Quita lo registrado para ``prefix`` si es ``adjust`` (lo que otro registró después es suyo); idempotente."""
    if _PARAMETER_ADJUSTS.get(prefix) is adjust:
        del _PARAMETER_ADJUSTS[prefix]


def adjust_parameter_changes(project: Any, key: str, record: Any, changes: dict[str, Any],
                             version_uid: str | None) -> dict[str, Any]:
    """Los ``changes`` del cambio de ``key`` (la ``record`` que se cambia) con lo que añaden los módulos
    (:func:`register_parameter_adjust`) en la versión ``version_uid`` (``None``: el cambio es del proyecto, sin
    versión: ninguno se aplica). Sin nada registrado para la clave, los mismos ``changes``."""
    if version_uid is None:
        return changes
    for prefix, adjust in tuple(_PARAMETER_ADJUSTS.items()):
        if key.startswith(prefix):
            changes = adjust(project, key, record, changes, version_uid)
    return changes


# --- Lo que un módulo avisa antes de aceptar el cambio de sus parámetros (spec 031, T32) -------


@dataclass(frozen=True, slots=True)
class ParameterNotice:
    """Lo que un módulo avisa **antes de aceptar** el cambio de uno de sus parámetros con «Cambiar parámetro…» (spec 031, T32; RF-031-14; la 011 avisa de que un K cierra el balance de tierras): las ``lines``, ya
    en el idioma de la persona (una por aviso: el diálogo las enseña en alerta, sobre el motivo) y, si el cambio no se puede registrar sin un motivo, ``check_reason(motivo)``, que lanza un error de Geoblender
    (con su texto: :func:`error_text`) si el motivo no vale. Nada se escribe antes de aceptar."""

    lines: tuple[str, ...]
    check_reason: Callable[[str], None] | None = None

    def require_reason(self, reason: str) -> None:
        """Lanza el error de ``check_reason`` si ``reason`` no vale; sin comprobación (un aviso que solo informa), no pide nada."""
        if self.check_reason is not None:
            self.check_reason(reason)


type ParameterNoticer = Callable[[Any, str, Any, str | None], ParameterNotice | None]
"""Lo que un módulo registra para avisar del cambio de **sus** parámetros: ``notice(proyecto, clave, valor, uid de la versión)`` da el :class:`ParameterNotice` (o ``None`` si no hay nada que avisar) del cambio de
``clave`` al ``valor`` ya leído, en la versión ``version_uid`` (``None``: el cambio es del proyecto, sin versión). **Solo lee**: se llama al dibujar el diálogo y, otra vez, antes de abrir la transacción que escribe."""
_PARAMETER_NOTICES: dict[str, ParameterNoticer] = {}


def register_parameter_notice(prefix: str, notice: ParameterNoticer) -> None:
    """Registra ``notice`` para las claves de parámetro que empiezan por ``prefix`` (``res.unit.``); el que había con ese principio, si lo había, se sustituye (idempotente)."""
    _PARAMETER_NOTICES[prefix] = notice


def unregister_parameter_notice(prefix: str, notice: ParameterNoticer) -> None:
    """Quita el aviso de ``prefix`` si es ``notice`` (lo que otro registró después es suyo); idempotente."""
    if _PARAMETER_NOTICES.get(prefix) is notice:
        del _PARAMETER_NOTICES[prefix]


def has_parameter_notice(key: str) -> bool:
    """Si algún módulo avisa del cambio de ``key`` (sin leer nada: el diálogo no calcula lo que nadie va a avisar)."""
    return any(key.startswith(prefix) for prefix in _PARAMETER_NOTICES)


def parameter_notice(project: Any, key: str, value: Any, version_uid: str | None) -> ParameterNotice | None:
    """El aviso registrado (:func:`register_parameter_notice`) del cambio de ``key`` al ``value`` en la versión ``version_uid`` (``None``: del proyecto), o ``None``. Solo lee."""
    for prefix, notice in tuple(_PARAMETER_NOTICES.items()):
        if key.startswith(prefix):
            found = notice(project, key, value, version_uid)
            if found is not None:
                return found
    return None


def cached_parameter_notice(owner: Any, signature: Any, compute: Callable[[], ParameterNotice | None]) -> ParameterNotice | None:
    """``compute()`` para un diálogo (``owner``, la orden que lo dibuja) **una vez por** ``signature`` (lo que cambia el aviso: la clave, el valor tecleado, el ámbito): Blender redibuja el diálogo con cada
    movimiento del ratón y leer el balance cada vez sería lento (UI-14). Un fallo al leer no rompe el diálogo: se anota y no hay aviso (la orden lo repite al aceptar y dice el error si es de verdad)."""
    held = getattr(owner, "_notice_held", None)
    if held is not None and held[0] == signature:
        return held[1]  # type: ignore[no-any-return]
    try:
        found = compute()
    except (GeoblenderError, sqlite3.Error, OSError, ValueError):
        LOGGER.warning("No se pudo calcular el aviso del cambio de un parámetro", exc_info=True)
        found = None
    owner._notice_held = (signature, found)  # noqa: SLF001 - el diálogo es de quien lo dibuja
    return found


def draw_notice(layout: Any, notice: ParameterNotice, dialog_width_px: float) -> None:
    """Las ``lines`` de ``notice`` en alerta (ámbar), cada una partida al ancho del diálogo (una etiqueta de Blender no parte el texto, lo corta con «…»: UI-28)."""
    for line in notice.lines:
        column = layout.column(align=True)
        column.alert = True
        for index, part in enumerate(labels.wrapped(line, labels.dialog_width(dialog_width_px), icon=True)):
            column.label(text=part, icon="ERROR" if index == 0 else "BLANK1", translate=False)


# --- Lo que un módulo hace tras cambiar sus parámetros y tras recalcular (spec 015, T43) -------

type ParameterAfter = Callable[[Any, str, str], None]
"""Lo que un módulo registra para ponerse al día **tras** «Cambiar parámetro…» de **sus** parámetros de una versión:
``after(proyecto, clave, uid de la versión)``, ya escrito el cambio (la 015: lo que sigue a cambiar una entidad, que
declara sus restricciones, recompila las máscaras y pone al día la capa). Lo que tarde lo hace por pasos con Esc, en un
operador suyo: aquí no se espera. Un error suyo no deshace el cambio (queda en el registro técnico)."""
_PARAMETER_AFTERS: dict[str, ParameterAfter] = {}


def register_parameter_after(prefix: str, after: ParameterAfter) -> None:
    """Registra ``after`` para las claves de parámetro que empiezan por ``prefix`` (``des.platform.``); el que había con
    ese principio, si lo había, se sustituye (idempotente)."""
    _PARAMETER_AFTERS[prefix] = after


def unregister_parameter_after(prefix: str, after: ParameterAfter) -> None:
    """Quita lo registrado para ``prefix`` si es ``after`` (lo que otro registró después es suyo); idempotente."""
    if _PARAMETER_AFTERS.get(prefix) is after:
        del _PARAMETER_AFTERS[prefix]


def parameter_changed(project: Any, key: str, version_uid: str | None) -> None:
    """Lo registrado (:func:`register_parameter_after`) tras haber escrito el cambio de ``key`` en la versión
    ``version_uid`` (``None``: el cambio es del proyecto, sin versión: ninguno se aplica). Un fallo de lo suyo se anota y
    no cambia lo escrito."""
    if version_uid is None:
        return
    for prefix, after in tuple(_PARAMETER_AFTERS.items()):
        if key.startswith(prefix):
            try:
                after(project, key, version_uid)
            except Exception:  # noqa: BLE001 - el cambio ya está escrito: lo de después no lo deshace
                LOGGER.warning("No se pudo lanzar lo que sigue al cambio de «%s»", key, exc_info=True)


type RecomputeAfter = Callable[[Any], Iterator[Progress] | None]
"""Lo que un módulo registra para ponerse al día **al terminar** «Recalcular lo obsoleto»: ``after(proyecto)`` da
sus pasos (``Progress``), que el modal avanza con el avance y Esc antes de decir lo que pasó, o ``None`` si no hay nada
que hacer (la 015: la capa de entidades que ``des`` rehace por el grafo sin pasar por lo que sigue a una orden de
entidades, que se queda atrasada si la salida de una entidad no cambió, RF-008-26). Solo lee y escribe lo suyo."""
_RECOMPUTE_AFTERS: list[RecomputeAfter] = []


def register_recompute_after(after: RecomputeAfter) -> None:
    """Registra ``after`` (idempotente)."""
    if after not in _RECOMPUTE_AFTERS:
        _RECOMPUTE_AFTERS.append(after)


def unregister_recompute_after(after: RecomputeAfter) -> None:
    """Quita ``after``; idempotente."""
    if after in _RECOMPUTE_AFTERS:
        _RECOMPUTE_AFTERS.remove(after)


def _with_afters(project: Any, steps: Iterator[Progress],
                 cancelled: Callable[[], bool] | None = None) -> Iterator[Progress]:
    """Los pasos ``steps`` de «Recalcular lo obsoleto» y, **antes de su último paso** (el del resultado), los de lo
    registrado con :func:`register_recompute_after`, salvo si se canceló (Esc: lo demás sigue obsoleto y no se hace
    más). Un fallo de lo registrado se anota y no impide el resultado; cerrar el generador cierra ``steps``.

    **Esc también vale mientras corre lo registrado** (spec 015, T49; RF-015-29, RNF-015-05; hasta entonces se ignoraba y
    acababa lo registrado entero tras Esc): ``cancelled()`` (la bandera de Esc del modal, que se pone antes de reanudar los
    pasos) se mira tras cada paso de lo registrado y antes de empezar cada uno; con Esc se **cierra** el que está en curso
    (cada uno es una operación y una transacción: nada a medias), no corre lo que falta y el último paso lleva el mismo
    resultado **cancelado**: lo recalculado queda y lo que no se hizo se pone al día con la próxima orden de su módulo."""
    from ...core.project.model import Progress
    from ...core.provenance.recompute import RecomputeOutcome

    held = None
    with _closing(steps):
        for step in steps:
            if isinstance(step.result, RecomputeOutcome):
                held = step
                break
            yield step
    if held is None:
        return
    if not held.result.cancelled:
        stopped = False
        for after in tuple(_RECOMPUTE_AFTERS):
            if cancelled is not None and cancelled():  # Esc entre dos: la siguiente no empieza
                stopped = True
                break
            try:
                extra = after(project)
                if extra is not None:
                    with _closing(extra):
                        for step in extra:
                            yield Progress(step.phase, step.done, step.total, step.message)
                            if cancelled is not None and cancelled():  # Esc: se cierra el paso en curso, sin nada a medias
                                stopped = True
                                break
            except (GeoblenderError, sqlite3.Error, OSError):
                LOGGER.warning("No se pudo terminar lo que sigue a «Recalcular lo obsoleto»", exc_info=True)
            if stopped:
                break
        if stopped:
            held = Progress(held.phase, held.done, held.total, "Recalcular lo obsoleto: cancelado.",
                            replace(held.result, cancelled=True))
    yield held


@contextmanager
def _closing(steps: Iterator[Progress]) -> Iterator[Iterator[Progress]]:
    """``steps`` y, al salir, su ``close()`` si lo tiene (un generador lo tiene; un iterador cualquiera, no)."""
    try:
        yield steps
    finally:
        close = getattr(steps, "close", None)
        if callable(close):
            close()


class GEOBLENDER_OT_core_show_parameters(bpy.types.Operator):
    """Parameters with their type, provenance and history"""

    bl_idname = "geoblender.core_show_parameters"
    bl_label = "Project parameters…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        reason = SESSION.unavailable()
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    def invoke(self, context: Any, event: Any) -> set[str]:
        return self.execute(context)

    def execute(self, context: Any) -> set[str]:
        from ..ui import provenance as ui  # al usarlo (ARQ-08)

        try:
            ui.fill_parameters()
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        if getattr(context, "window", None) is None:
            return {"FINISHED"}  # desde un guion sin ventana: las filas, sin la ventana
        return _call_panel(ui.PARAMETERS_PANEL)


class GEOBLENDER_OT_core_set_parameter(bpy.types.Operator):
    """Change the value, type, source or decider of a project parameter, with a reason"""

    # Spec 009 (T20; RF-009-29, RF-009-04, RF-009-21; plan A3 y §5.5): de un parámetro que su
    # módulo admite por versión, con una versión activa, el diálogo pregunta «¿Para el proyecto
    # o solo para V02?» (``scope``: PROJECT o VERSION) y registra el cambio en ese ámbito, con
    # su historial, sin tocar el otro ni el de otra versión; con la activa SUPERADO o
    # DESCARTADO, «Solo V01» desactivada con el texto de RF-009-04 (por un guion, rechazada con
    # él). Sin versión activa, o de un parámetro del proyecto, como en la 008: el del proyecto.

    bl_idname = SET_PARAMETER
    bl_label = "Change parameter…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    key: StringProperty(name="Parameter", options=_HIDDEN)  # type: ignore[valid-type]
    value: StringProperty(  # type: ignore[valid-type]
        name="Value",
        description="Value as typed, with its unit if it is not the parameter's («35 %»)",
        options=_FIELD,
    )
    unit: StringProperty(  # type: ignore[valid-type]
        name="Unit",
        description="Unit of the typed value when it does not say one (empty: the parameter's)",
        options=_HIDDEN,
    )
    kind: EnumProperty(  # type: ignore[valid-type]
        name="Type",
        description="Type of the value: measured, calculated (only by adopting a figure), "
                    "adopted or hypothesis",
        items=KIND_ITEMS, default="ADOPTADO", options=_FIELD,
    )
    source: StringProperty(  # type: ignore[valid-type]
        name="Source",
        description="Document, standard, person, operation or algorithm the value comes from",
        options=_FIELD,
    )
    source_kind: EnumProperty(  # type: ignore[valid-type]
        name="Source type", items=SOURCE_KIND_ITEMS, default="DOCUMENT", options=_FIELD,
    )
    decided_by: StringProperty(  # type: ignore[valid-type]
        name="Decided by",
        description="Who decided the value (the owner, a laboratory, a person)",
        options=_FIELD,
    )
    decided_at: StringProperty(  # type: ignore[valid-type]
        name="Decision date", description="Day of the decision, DD/MM/YYYY (empty: now)",
        options=_FIELD,
    )
    reason: StringProperty(  # type: ignore[valid-type]
        name="Reason", description="Why the parameter changes (recorded in its history)",
        options=_FIELD,
    )
    from_figure_uid: StringProperty(  # type: ignore[valid-type]
        name="Figure", description="Calculated figure that is adopted as the value of the "
                                   "parameter",
        options=_HIDDEN,
    )
    scope: EnumProperty(  # type: ignore[valid-type]
        name="Scope",
        description="Whether the change is for the project or only for the active version (a "
                    "parameter that its module admits by version)",
        items=PARAMETER_SCOPE_ITEMS, default="PROJECT", options=_FIELD,
    )

    @classmethod
    def poll(cls, context: Any) -> bool:
        return _write_poll(cls)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Rellena el diálogo con lo registrado (o, desde el aviso de divergencia, con la cifra
        calculada y su operación) y lo abre: nada cambia hasta que la persona lo acepta. De un
        parámetro de versión con una versión activa (RF-009-29), propone el ámbito de lo que
        vale en ella: la versión si ya tiene valor propio (con él) y, si no, el proyecto; con
        la activa no editable, el proyecto."""
        project = SESSION.project
        language = i18n.language()
        choice = scope_choice(self.key)
        try:
            with project.read() as conn:
                store = params.ParameterStore(project)
                record = store.get(self.key, conn=conn)
                if record is None:
                    raise params.ParamError("core.param_not_registered", key=self.key)
                own = None if choice is None else store.get(
                    self.key, version=choice.version_uid, conn=conn)
                warning = None
                if self.from_figure_uid:
                    from ...core.provenance.figures import parameter_divergence

                    warning = parameter_divergence(conn, record.uid)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        if choice is None or choice.refusal is not None:
            self.scope = "PROJECT"
        elif not self.properties.is_property_set("scope"):
            self.scope = "PROJECT" if own is None else "VERSION"
        if self.scope == "VERSION" and own is not None:
            record = own
        user = project.session.user_host
        if self.from_figure_uid:
            if warning is None or warning.figure_uid != self.from_figure_uid:
                self.report({"WARNING"}, tr("The calculated figure no longer differs from "
                                            "«{key}»: there is nothing to adopt", key=self.key))
                return {"CANCELLED"}
            self.value = shown_value(warning.value, warning.unit, language)  # solo se muestra
            self.kind = params.ParamKind.CALCULADO.name
            self.decided_by = user
            self._divergence = warning.render(language)
        else:
            self.value = typed_value(record.value, language)
            self.kind = record.kind.name
            default = record.source.startswith(DEFAULT_SOURCE_PREFIX)
            self.source = "" if default else record.source
            self.source_kind = record.source_kind.name
            self.decided_by = user if record.decided_by == params.DEFAULT_DECIDER \
                else record.decided_by
        self.decided_at = ""
        return context.window_manager.invoke_props_dialog(
            self, width=SET_PARAMETER_WIDTH, translate=False,
            title=text(catalog().commands[SET_PARAMETER].label))

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.label(text=self.key, translate=False)
        choice = scope_choice(self.key)
        if choice is not None:  # «¿Para el proyecto o solo para V02?» (RF-009-29)
            layout.label(text=tr("For the project or only for {version}?",
                                 version=choice.code), translate=False)
            row = layout.row(align=True)
            # Sin separar etiqueta y valor: con ella, Blender lleva el texto de ``prop_enum`` a
            # una etiqueta a la izquierda y deja el botón vacío (T36, hallazgo de la H3).
            row.use_property_split = False
            row.prop_enum(self, "scope", "PROJECT", text=tr("The project"), translate=False)
            only = row.row(align=True)
            only.enabled = choice.refusal is None  # «Versión no editable» (RF-009-21)
            only.prop_enum(self, "scope", "VERSION", text=tr("Only {version}",
                                                             version=choice.code),
                           translate=False)
            if choice.refusal is not None:
                refused = layout.row()
                refused.alert = True
                refused.label(text=choice.refusal, icon="ERROR", translate=False)
        if self.from_figure_uid:
            note = layout.row()
            note.alert = True
            note.label(text=getattr(self, "_divergence", ""), icon="ERROR", translate=False)
            layout.label(text=tr("Calculated value: {value} [CAL]", value=self.value),
                         translate=False)
        else:
            layout.prop(self, "value", text=tr("Value"), translate=False)
            layout.prop(self, "kind", text=tr("Type"), translate=False)
            layout.prop(self, "source", text=tr("Source"), translate=False)
            layout.prop(self, "source_kind", text=tr("Source type"), translate=False)
        layout.prop(self, "decided_by", text=tr("Decided by"), translate=False)
        layout.prop(self, "decided_at", text=tr("Decision date"), translate=False)
        notice = self._notice()
        if notice is not None:  # lo que avisa el módulo del parámetro (spec 031, T32: el K que cierra el balance), antes del motivo y de aceptar
            draw_notice(layout, notice, SET_PARAMETER_WIDTH)
        layout.prop(self, "reason", text=tr("Reason"), translate=False)

    def _notice(self) -> ParameterNotice | None:
        """El aviso del módulo del cambio que propone el diálogo (:func:`register_parameter_notice`), una vez por valor tecleado y ámbito (:func:`cached_parameter_notice`); ``None`` si nadie avisa de este
        parámetro, no hay proyecto o versión que lo diga, lo tecleado no es un valor o es el que ya tiene. Solo lee."""
        project = SESSION.project
        typed = self.value.strip()
        if self.from_figure_uid or project is None or not typed or not has_parameter_notice(self.key):
            return None
        version = scene_versions.active() if self.scope == "VERSION" else None

        def compute() -> ParameterNotice | None:
            defn = params.definition(self.key)
            if defn is None:
                return None
            value = params.parse_value(defn, typed, self.unit.strip() or None, decimal="," if i18n.language() == "es" else ".")
            return parameter_notice(project, self.key, value, None if version is None else version.uid)

        return cached_parameter_notice(self, (self.key, typed, self.scope, i18n.language()), compute)

    def _changes(self, record: Any, language: str) -> dict[str, Any]:
        """Lo que cambia respecto de ``record``: solo lo que se puso (el diálogo, o quien la
        llama) y es distinto; el motivo siempre (``core.params`` lo exige)."""
        given = self.properties.is_property_set
        changes: dict[str, Any] = {"reason": self.reason}
        if self.from_figure_uid:
            changes["from_figure"] = self.from_figure_uid  # su valor, su unidad, CALCULADO
        else:
            typed = self.value.strip()
            if given("value") and typed != typed_value(record.value, language):
                defn = params.definition(record.key)
                if defn is None:
                    raise params.ParamError("core.param_undefined", key=record.key)
                changes["value"] = params.parse_value(
                    defn, typed, self.unit.strip() or None,
                    decimal="," if language == "es" else ".")
            if given("kind") and params.ParamKind[self.kind] is not record.kind:
                changes["kind"] = params.ParamKind[self.kind]
        for name in ("source", "decided_by"):
            typed = getattr(self, name).strip()
            if given(name) and typed != getattr(record, name):
                changes[name] = typed
        if given("source_kind") and params.SourceKind[self.source_kind] is not \
                record.source_kind:
            changes["source_kind"] = params.SourceKind[self.source_kind]
        moment = _decision_date(self.decided_at)
        if moment is not None:
            changes["decided_at"] = moment
        return changes

    def execute(self, context: Any) -> set[str]:
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        project = SESSION.project
        store = params.ParameterStore(project)
        version = None
        if self.scope == "VERSION":  # solo la versión activa (RF-009-29)
            version = scene_versions.active()
            if version is None:
                self.report({"ERROR"}, tr("Choose the active version first: Project ▸ "
                                          "Versions ▸ Active version"))
                return {"CANCELLED"}
        try:
            record = store.get(self.key)
            if record is None:
                raise params.ParamError("core.param_not_registered", key=self.key)
            if version is not None:  # sin valor propio, se crea a partir del del proyecto
                record = store.get(self.key, version=version.uid) or record
            changes = self._changes(record, i18n.language())
            if "value" in changes:  # las reglas entre entidades de un módulo, antes de abrir la transacción (T39)
                check_parameter_change(project, self.key, changes["value"],
                                       None if version is None else version.uid)
                notice = parameter_notice(project, self.key, changes["value"],  # lo que avisa el módulo: sin el motivo que pide, no se escribe nada (spec 031, T32)
                                          None if version is None else version.uid)
                if notice is not None:
                    notice.require_reason(self.reason)
            changes = adjust_parameter_changes(project, self.key, record, changes,  # lo que añade el módulo (T29c)
                                               None if version is None else version.uid)
            with project.write_transaction() as conn:
                changed = store.change(conn, self.key, **changes,
                                       version=None if version is None else version.uid)
        except _DateText as exc:
            self.report({"ERROR"}, tr("Decision date «{value}»: write it as DD/MM/YYYY",
                                      value=str(exc)))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        undo_watch.record(UndoKind.PARAMETER, changed.key)  # Ctrl+Z no lo deshace
        _parameters_written()
        from ..ui.provenance import badge

        shown = shown_value(changed.value, changed.unit, i18n.language())
        if version is None:
            self.report({"INFO"}, tr("Parameter «{key}» = {value} {kind}", key=changed.key,
                                     value=shown, kind=badge(changed.kind)))
        else:
            self.report({"INFO"}, tr("Parameter «{key}» = {value} {kind} in {version}",
                                     key=changed.key, value=shown, kind=badge(changed.kind),
                                     version=version.code))
        parameter_changed(project, changed.key, None if version is None else version.uid)  # lo que sigue (T43)
        return {"FINISHED"}


class GEOBLENDER_OT_core_confirm_parameter(bpy.types.Operator):
    """Confirm a parameter marked «unconfirmed» or «review»"""

    bl_idname = "geoblender.core_confirm_parameter"
    bl_label = "Confirm parameter"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    key: StringProperty(name="Parameter", options=_HIDDEN)  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: Any) -> bool:
        return _write_poll(cls)

    def execute(self, context: Any) -> set[str]:
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        project = SESSION.project
        try:
            with project.write_transaction() as conn:
                record = params.ParameterStore(project).confirm(conn, self.key)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        undo_watch.record(UndoKind.PARAMETER, record.key)
        _parameters_written()
        self.report({"INFO"}, tr("Parameter «{key}» confirmed", key=record.key))
        return {"FINISHED"}


# Registro de entradas (T51) ---------------------------------------------------------------

CHECK_INPUTS = "geoblender.core_check_inputs"


class GEOBLENDER_OT_core_show_inputs(bpy.types.Operator):
    """Registered inputs with their content hash"""

    bl_idname = "geoblender.core_show_inputs"
    bl_label = "Input register…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        reason = SESSION.unavailable()
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    def invoke(self, context: Any, event: Any) -> set[str]:
        return self.execute(context)

    def execute(self, context: Any) -> set[str]:
        from ..ui import provenance as ui  # al usarlo (ARQ-08)

        try:
            ui.fill_inputs()
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        if getattr(context, "window", None) is None:
            return {"FINISHED"}  # desde un guion sin ventana: las filas, sin la ventana
        return _call_panel(ui.INPUTS_PANEL)


class GEOBLENDER_OT_core_check_inputs(bpy.types.Operator):
    """Compare the content hash of every input and check the project data and the snapshot
    fingerprints too"""

    bl_idname = CHECK_INPUTS
    bl_label = "Check changes in the inputs"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        return _write_poll(cls)

    def execute(self, context: Any) -> set[str]:
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        SESSION.check_inputs()
        statusbar.redraw()
        self.report({"INFO"}, tr("Checking the inputs and the project data…"))
        return {"FINISHED"}


# Decidir sobre una entrada, descartarla y editarla (T52) ----------------------------------

DISCARD_INPUT = "geoblender.core_discard_input"
EDIT_INPUT = "geoblender.core_edit_input"
INPUT_DIALOG_WIDTH = 560
NOTICE_CHARS = 88
"""El aviso del diálogo de una entrada, en líneas de como mucho tantos caracteres (una etiqueta
de Blender no parte el texto)."""

DECISION_ITEMS = [
    ("UPDATE", "Update", "Reimport the input from its source as a new input that replaces it"),
    ("KEEP", "Keep the copy",
     "Keep using the copy already imported: no more warnings until the source changes again"),
]
"""Las dos decisiones sobre una entrada cambiada (RF-008-11, RF-008-12); cancelar el diálogo es
la tercera (no cambia nada)."""

_UPDATABLE = frozenset({core_inputs.InputStatus.CHANGED, core_inputs.InputStatus.KEPT})
_ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


class _SettingMissing(ValueError):
    """Un ajuste que pidió el importador se dejó vacío (su clave)."""


def _interactive(context: Any) -> bool:
    """Si la orden corre con una ventana en la que se puede abrir un diálogo (no en
    ``blender -b``)."""
    return getattr(context, "window", None) is not None and not bpy.app.background


def _input_record(conn: sqlite3.Connection, project: Project, key: str) -> Any:
    """La entrada ``key`` (uid o nombre lógico de una activa); si no está,
    ``ProvenanceError`` (``core.input_unknown``)."""
    record = core_inputs.get(conn, key)
    if record is None:
        raise messages.ProvenanceError("core.input_unknown", input=key, project=project.name)
    return record


def _status_text(status: str, language: str) -> str:
    """El estado de una entrada como se lee («cambiada · se mantiene la copia»)."""
    return messages.render(f"core.input_status_{status}", language=language)


def _input_notice(project: Project, conn: sqlite3.Connection, record: Any,
                  language: str) -> tuple[str, bool]:
    """Lo que dice el diálogo de la entrada ``record`` y si se encuentra su fuente: de una
    cambiada, el aviso de la spec §8 (RF-008-10: su registro, lo que depende de ella ahora y la
    fecha de su fuente); si no, su estado; y, si su fuente no está, que no es localizable
    (RF-008-13: no se puede actualizar). Solo lee (el tamaño y la fecha de sus ficheros)."""
    found = True
    probe = None
    if record.status in _UPDATABLE:
        probe = input_check.probe_input(project, record,
                                        tables=input_check.table_changes(conn))
        found = probe.missing is None
    if record.status is core_inputs.InputStatus.CHANGED:
        finding = core_inputs.InputFinding(
            input_uid=record.uid, name=record.name, verdict=core_inputs.Verdict.CHANGED,
            before=record.status, status=record.status, registered_at=record.registered_at,
            registered_sha256=record.content_sha256, previous_seen=record.seen_sha256,
            reader=record.reader, content_sha256=record.seen_sha256,
            observed=() if probe is None else probe.observed,
            source_date=None if probe is None else probe.source_date,
            dependents=core_inputs.dependents(conn, record),
        )
        shown = finding.render(language) or ""
    else:
        shown = tr("Input «{name}»: {status}", name=record.name,
                   status=_status_text(record.status, language))
    if probe is not None and not found:
        shown += " " + messages.render("core.input_unreachable", language=language,
                                       name=record.name, file=probe.missing)
    return shown, found


def _inputs_written() -> None:
    """Tras decidir sobre una entrada (o editarla): los recuentos de la barra de estado («⚠ n
    entradas», «! n obsoletos») y las filas del registro de entradas, sin esperar al tic."""
    from ..ui import provenance as ui  # al usarlo (ARQ-08)

    if ui.refresh(force=True):
        ui.redraw()


def _choices_text(choices: str, key: str) -> str:
    """Los valores que admite el ajuste ``key`` según ``choices`` (JSON, clave → lista), como
    se leen («a», «b»); "" si no se saben."""
    try:
        found = json.loads(choices) if choices else {}
    except ValueError:
        return ""
    values = found.get(key) if isinstance(found, dict) else None
    if not isinstance(values, list):
        return ""
    return ", ".join(f"«{value}»" for value in values)


def _settings(items: Iterable[Any]) -> dict[str, str]:
    """Los ajustes que se indicaron en el diálogo, por su clave (``name``);
    :class:`_SettingMissing` si uno quedó vacío."""
    given: dict[str, str] = {}
    for item in items:
        value = item.value.strip()
        if not value:
            raise _SettingMissing(item.name)
        given[item.name] = value
    return given


def _ask_settings(input_uid: str, reason: str, needed: contract.SettingsNeeded) -> None:
    """Abre otra vez el diálogo de la entrada ``input_uid`` (Actualizar, con ``reason``) con
    los ajustes que vuelve a pedir su importador (RF-008-11; spec §8, «Actualizar con una
    columna que el cliente renombró»), para que la persona los indique: el valor ya escrito si
    solo admite uno. Si no se puede abrir, queda en el registro técnico."""
    items = []
    choices: dict[str, list[str]] = {}
    for key in needed.needed:
        values = [str(value) for value in needed.choices.get(key, ())]
        items.append({"name": key, "value": values[0] if len(values) == 1 else ""})
        if values:
            choices[key] = values
    group, name = RESOLVE_INPUT.split(".")
    try:
        getattr(getattr(bpy.ops, group), name)("INVOKE_DEFAULT", input_uid=input_uid,
                                               decision="UPDATE", reason=reason,
                                               settings=items,
                                               choices=json.dumps(choices, ensure_ascii=False))
    except (RuntimeError, TypeError):
        LOGGER.warning("No se pudo volver a abrir el diálogo de la entrada %s", input_uid,
                       exc_info=True)


def _delivery_day(typed: str) -> dt.date | None:
    """La fecha de entrega tecleada: un día DD/MM/AAAA (o, desde un guion, AAAA-MM-DD);
    vacía, sin fecha (``None``). :class:`_DateText` si no es un día."""
    shown = typed.strip()
    if not shown:
        return None
    try:
        return dt.datetime.strptime(shown, "%d/%m/%Y").date()
    except ValueError:
        pass
    if _ISO_DAY.fullmatch(shown):
        try:
            return dt.date.fromisoformat(shown)
        except ValueError:
            pass
    raise _DateText(shown)


def _shown_day(day: str | None) -> str:
    """Una fecha de entrega guardada («2026-10-03») como se teclea («03/10/2026»); "" sin
    fecha."""
    if not day:
        return ""
    return dt.date.fromisoformat(day).strftime("%d/%m/%Y")


def _sentence(text_: str) -> str:
    """Un mensaje de ``core`` que empieza en minúscula, como frase."""
    return text_[:1].upper() + text_[1:]


def _dialog(operator: Any, context: Any, idname: str) -> set[str]:
    """Abre el diálogo de ``operator`` con el nombre de su orden del catálogo."""
    return context.window_manager.invoke_props_dialog(
        operator, width=INPUT_DIALOG_WIDTH, translate=False,
        title=text(catalog().commands[idname].label))


class GEOBLENDER_OT_core_resolve_input(bpy.types.Operator):
    """Update the input from its source, keep the copy already imported or cancel"""

    bl_idname = RESOLVE_INPUT
    bl_label = "Decide on a changed input…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    input_uid: StringProperty(  # type: ignore[valid-type]
        name="Input", description="Uid or logical name of the input", options=_HIDDEN,
    )
    decision: EnumProperty(  # type: ignore[valid-type]
        name="Decision", description="Update the input or keep the copy already imported",
        items=DECISION_ITEMS, default="UPDATE", options=_FIELD,
    )
    reason: StringProperty(  # type: ignore[valid-type]
        name="Reason", description="Why the input is updated (required) or its copy kept",
        options=_FIELD,
    )
    settings: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_core_import_setting, name="Import settings",
        description="Import settings that the importer asks for again", options=_HIDDEN,
    )
    choices: StringProperty(  # type: ignore[valid-type]
        name="Values", description="Values that each import setting admits (JSON)",
        options=_HIDDEN,
    )

    @classmethod
    def poll(cls, context: Any) -> bool:
        return _write_poll(cls)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Abre el diálogo con el aviso de la entrada (RF-008-10) y la decisión que la permite
        su estado (la que pasó quien la lanza, o Actualizar si se puede): nada cambia hasta que
        la persona lo acepta."""
        project = SESSION.project
        try:
            with project.read() as conn:
                record = _input_record(conn, project, self.input_uid)
                notice, found = _input_notice(project, conn, record, i18n.language())
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        self._notice = notice
        self._can_update = record.status in _UPDATABLE and found
        self._can_keep = record.status is core_inputs.InputStatus.CHANGED
        if not self.properties.is_property_set("decision"):
            self.decision = "KEEP" if self._can_keep and not self._can_update else "UPDATE"
        return _dialog(self, context, RESOLVE_INPUT)

    def draw(self, context: Any) -> None:
        layout = self.layout
        language = i18n.language()
        for line in textwrap.wrap(getattr(self, "_notice", ""), NOTICE_CHARS,
                                  break_long_words=False, break_on_hyphens=False):
            layout.label(text=line, translate=False)
        if len(self.settings):
            layout.separator()
            layout.label(text=tr("Import settings that the importer asks for again"),
                         translate=False)
            for item in self.settings:
                layout.prop(item, "value", text=item.name, translate=False)
                values = _choices_text(self.choices, item.name)
                if values:
                    layout.label(text=tr("Values: {values}", values=values), translate=False)
        row = layout.row(align=True)
        for value, code, allowed in (
            ("UPDATE", "core.choice_update", getattr(self, "_can_update", True)),
            ("KEEP", "core.choice_keep", getattr(self, "_can_keep", True)),
        ):
            sub = row.row(align=True)
            sub.enabled = allowed
            sub.prop_enum(self, "decision", value, text=messages.render(code, language=language),
                          translate=False)
        layout.prop(self, "reason", text=tr("Reason"), translate=False)

    def execute(self, context: Any) -> set[str]:
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        if not self.properties.is_property_set("decision"):
            self.report({"WARNING"}, tr("Choose whether to update the input or keep its copy: "
                                        "nothing changed"))
            return {"CANCELLED"}
        project = SESSION.project
        language = i18n.language()
        record = None
        try:
            if self.decision == "KEEP":
                with project.write_transaction() as conn:
                    record = _input_record(conn, project, self.input_uid)
                    record = core_inputs.keep_copy(conn, project, record.uid,
                                                   reason=self.reason.strip() or None)
                done = tr("Input «{name}»: {status}", name=record.name,
                          status=_status_text(record.status, language))
            else:
                given = _settings(self.settings)
                with project.read() as conn:
                    record = _input_record(conn, project, self.input_uid)
                if record.status is core_inputs.InputStatus.CURRENT:
                    raise messages.ProvenanceError("core.input_not_changed", name=record.name)
                from ...core.provenance.importer import reimport_input  # al usarlo

                reimport_input(project, record.uid, self.reason, settings=given or None)
                done = tr("Input «{name}» updated: what depended on the previous one is stale",
                          name=record.name)
        except contract.SettingsNeeded as exc:
            if not _interactive(context):
                self.report({"ERROR"}, error_text(exc))
                return {"CANCELLED"}
            self.report({"WARNING"}, error_text(exc))
            _ask_settings(record.uid, self.reason, exc)
            return {"CANCELLED"}
        except _SettingMissing as exc:
            self.report({"ERROR"}, tr("Indicate the import setting «{key}»", key=str(exc)))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        undo_watch.record(UndoKind.INPUT, record.name)  # Ctrl+Z no la deshace
        _inputs_written()
        self.report({"INFO"}, done)
        return {"FINISHED"}


class GEOBLENDER_OT_core_discard_input(bpy.types.Operator):
    """Discard an input imported by mistake, with a reason: nothing is deleted"""

    bl_idname = DISCARD_INPUT
    bl_label = "Discard input…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    input_uid: StringProperty(  # type: ignore[valid-type]
        name="Input", description="Uid or logical name of the input", options=_HIDDEN,
    )
    reason: StringProperty(  # type: ignore[valid-type]
        name="Reason", description="Why the input is discarded (required)", options=_FIELD,
    )

    @classmethod
    def poll(cls, context: Any) -> bool:
        return _write_poll(cls)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Abre el diálogo con la entrada, su estado y el motivo: nada cambia hasta que la
        persona lo acepta."""
        project = SESSION.project
        try:
            with project.read() as conn:
                record = _input_record(conn, project, self.input_uid)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        self._notice = tr("Input «{name}»: {status}", name=record.name,
                          status=_status_text(record.status, i18n.language()))
        return _dialog(self, context, DISCARD_INPUT)

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.label(text=getattr(self, "_notice", ""), translate=False)
        status = _status_text(core_inputs.InputStatus.DISCARDED, i18n.language())
        layout.label(text=tr("Nothing is deleted: the input stays in the register as "
                             "«{status}»", status=status), translate=False)
        layout.prop(self, "reason", text=tr("Reason"), translate=False)

    def execute(self, context: Any) -> set[str]:
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        project = SESSION.project
        try:
            with project.write_transaction() as conn:
                record = _input_record(conn, project, self.input_uid)
                record = core_inputs.discard(conn, project, record.uid, self.reason)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        undo_watch.record(UndoKind.INPUT, record.name)
        _inputs_written()
        self.report({"INFO"}, tr("Input «{name}»: {status}", name=record.name,
                                 status=_status_text(record.status, i18n.language())))
        return {"FINISHED"}


class GEOBLENDER_OT_core_edit_input(bpy.types.Operator):
    """Logical name and delivery data of an input; its content does not change"""

    bl_idname = EDIT_INPUT
    bl_label = "Edit input…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    input_uid: StringProperty(  # type: ignore[valid-type]
        name="Input", description="Uid or logical name of the input", options=_HIDDEN,
    )
    name: StringProperty(  # type: ignore[valid-type]
        name="Name", description="Logical name of the input", options=_FIELD,
    )
    received_at: StringProperty(  # type: ignore[valid-type]
        name="Delivered on", description="Delivery day, DD/MM/YYYY (empty: no date)",
        options=_FIELD,
    )
    received_from: StringProperty(  # type: ignore[valid-type]
        name="Delivered by", description="Who delivered the input (empty: nobody recorded)",
        options=_FIELD,
    )

    @classmethod
    def poll(cls, context: Any) -> bool:
        return _write_poll(cls)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Abre el diálogo relleno con el nombre y la entrega registrados (lo que no pasó
        quien la lanza): nada cambia hasta que la persona lo acepta."""
        project = SESSION.project
        try:
            with project.read() as conn:
                record = _input_record(conn, project, self.input_uid)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        given = self.properties.is_property_set
        if not given("name"):
            self.name = record.name
        if not given("received_at"):
            self.received_at = _shown_day(record.received_at)
        if not given("received_from"):
            self.received_from = record.received_from or ""
        return _dialog(self, context, EDIT_INPUT)

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "name", text=tr("Name"), translate=False)
        layout.prop(self, "received_at", text=tr("Delivered on"), translate=False)
        layout.prop(self, "received_from", text=tr("Delivered by"), translate=False)
        layout.label(text=tr("Only the name and the delivery change: its files, its content "
                             "and what was imported stay the same"), translate=False)

    def execute(self, context: Any) -> set[str]:
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        project = SESSION.project
        given = self.properties.is_property_set
        changes: dict[str, Any] = {}
        try:
            if given("name"):
                changes["name"] = core_inputs.check_name(self.name.strip())
            if given("received_at"):
                changes["received_at"] = _delivery_day(self.received_at)
            if given("received_from"):
                changes["received_from"] = self.received_from.strip() or None
            with project.write_transaction() as conn:
                before = _input_record(conn, project, self.input_uid)
                record = core_inputs.edit_delivery(conn, project, before.uid, **changes)
        except _DateText as exc:
            self.report({"ERROR"}, tr("Delivery date «{value}»: write it as DD/MM/YYYY",
                                      value=str(exc)))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        except (TypeError, ValueError) as exc:
            self.report({"ERROR"}, _sentence(str(exc)))
            return {"CANCELLED"}
        if record == before:
            self.report({"INFO"}, tr("Input «{name}»: nothing to change", name=record.name))
            return {"FINISHED"}
        undo_watch.record(UndoKind.INPUT, record.name)
        _inputs_written()
        self.report({"INFO"}, tr("Input «{name}» edited", name=record.name))
        return {"FINISHED"}


# Recalcular lo obsoleto (T53) -------------------------------------------------------------

RECOMPUTE_STALE = "geoblender.core_recompute_stale"
RECOMPUTE_TIMER_S = 0.05
"""Cada cuánto avanza el modal de «Recalcular lo obsoleto»: una unidad (o una espera a su
trabajo) por evento del temporizador."""

SCOPE_ITEMS = [
    ("ALL", "All the stale results", "Everything stale in the project"),
    ("CAUSE", "What depends on a change",
     "The stale results caused by a change: the uid of what changed is the subject"),
    ("ITEM", "One result",
     "A stale result and what it needs upstream: its uid is the subject"),
]
"""Los ámbitos de «Recalcular lo obsoleto» (RF-008-26; plan §5.3.2): todo, lo que depende de un
cambio (``subject_uid``: lo que cambió, el sujeto de la causa: un dato, un parámetro, una
entrada, un tipo de operación o una ejecución de grupo) o un elemento (``subject_uid``: el uid
de un dato o de una operación)."""


class _NothingToDo(ValueError):
    """Nada obsoleto depende del sujeto de «lo que depende de un cambio» (su uid)."""


def _cause_scope(project: Project, subject: str) -> Any:
    """La causa de «lo que depende de un cambio» de ``subject`` (``core.provenance.graph.Cause``)
    según la caché de lo obsoleto. Si un mismo sujeto tiene varias clases de causa (un dato que
    cambió y además falta), la primera en el orden de ``CauseKind``: con un dato que falta, está
    bloqueado o dañado, nada que dependa de él se recalcula. :class:`_NothingToDo` si ninguna
    operación obsoleta tiene una causa de ``subject``."""
    from ...core.provenance.graph import Cause, CauseKind
    from ...core.provenance.stale import cached_rows

    with project.read() as conn:
        kinds = {row.cause_kind for row in cached_rows(conn)
                 if row.item_kind == "operation" and row.subject_uid == subject}
    for kind in CauseKind:
        if kind in kinds:
            return Cause(kind, subject)
    raise _NothingToDo(subject)


class _RecomputeModal:
    """El modal de un recálculo (T53; T54): avanza unos pasos de ``core.provenance.recompute``
    una unidad (o una espera a su trabajo de la 004) por evento de un temporizador de la
    ventana, con el progreso en la barra de estado, y Esc para al acabar la unidad en curso
    (lo hecho queda); al terminar dice lo que pasó y pone al día los indicadores. Uno a la vez
    en la sesión, y no mientras se comprueba el proyecto (RF-008-58). Sin anotaciones de clase:
    Blender las tomaría por propiedades del operador."""

    def _can_start(self, context: Any) -> bool:
        """Si se puede empezar un recálculo ahora (si no, lo dice): con una ventana (espera a
        los trabajos de la 004, que sigue el monitor de los trabajos en el bucle de Blender),
        sin otro en marcha y sin una comprobación del proyecto en marcha."""
        if getattr(context, "window", None) is None:
            self.report({"ERROR"},  # type: ignore[attr-defined]
                        tr("Recompute the stale results from a Blender window"))
            return False
        if _STATE.recomputing:
            self.report({"WARNING"},  # type: ignore[attr-defined]
                        tr("Already recomputing the stale results"))
            return False
        if SESSION.running:  # RF-008-58: nada sin comprobar antes
            self.report({"WARNING"},  # type: ignore[attr-defined]
                        tr("Checking the project: recompute when the check finishes"))
            return False
        return True

    def _start_modal(self, context: Any, steps: Iterator[Progress]) -> set[str]:
        """Empieza a avanzar ``steps`` en el modal (``RUNNING_MODAL``)."""
        self._steps = steps
        self.progress_log = []
        self.report_log = []
        self.result = None
        self._owner = True
        _STATE.recomputing = True
        manager = context.window_manager
        self._timer = manager.event_timer_add(RECOMPUTE_TIMER_S, window=context.window)
        manager.modal_handler_add(self)
        manager.progress_begin(0, 100)
        return {"RUNNING_MODAL"}

    def _progress_text(self, step: Progress) -> str:
        """El progreso de la barra de estado."""
        return tr("Recomputing the stale results: {done} of {total}… Esc: cancel",
                  done=step.done, total=step.total)

    def modal(self, context: Any, event: Any) -> set[str]:
        """Un paso por evento del temporizador; Esc para al acabar la unidad en curso: lo ya
        recalculado queda (cada operación es completa) y lo demás sigue obsoleto."""
        if getattr(self, "_steps", None) is None:
            return {"CANCELLED"}
        if event.type == "ESC" and event.value == "PRESS":
            self._cancel = True
            return self._advance(context)
        if event.type != "TIMER":
            return {"PASS_THROUGH"}
        return self._advance(context)

    def cancel(self, context: Any) -> None:
        """Blender para el modal (se abre otro ``.blend``, se cierra la ventana) o se cancela
        el diálogo antes de empezar: cerrar los pasos deja lo hecho."""
        self._cancel = True
        self._cleanup(context)

    def _advance(self, context: Any) -> set[str]:
        from ...core.provenance.recompute import RecomputeOutcome

        try:
            step = next(self._steps)  # type: ignore[arg-type]
        except StopIteration:
            step = None
        except Exception as exc:  # noqa: BLE001 - un módulo que falla no tumba Blender
            LOGGER.error("«Recalcular lo obsoleto» se ha parado", exc_info=exc)
            self._cleanup(context)
            _inputs_written()
            self._report({"ERROR"}, tr("The recompute stopped: {error}",
                                       error=error_text(exc)))
            return {"CANCELLED"}
        if step is not None and isinstance(step.result, RecomputeOutcome):
            return self._finish(context, step.result)
        if step is None:
            self._cleanup(context)
            return {"CANCELLED"}
        self._show(context, step)
        return {"RUNNING_MODAL"}

    def _show(self, context: Any, step: Progress) -> None:
        shown = self._progress_text(step)
        self.progress_log.append(shown)
        if getattr(self, "_timer", None) is None:
            return
        percent = step.done * 100 // step.total if step.total else 0
        context.window_manager.progress_update(max(0, min(100, percent)))
        workspace = getattr(context, "workspace", None)
        if workspace is not None:
            workspace.status_text_set(shown)

    def _report(self, kind: set[str], text_: str) -> None:
        self.report(kind, text_)
        self.report_log.append(text_)

    def _cleanup(self, context: Any) -> None:
        steps, self._steps = getattr(self, "_steps", None), None
        if steps is not None:
            steps.close()  # type: ignore[attr-defined]
        if getattr(self, "_owner", False):  # solo el recálculo que se empezó aquí
            _STATE.recomputing = False
            self._owner = False
        timer, self._timer = getattr(self, "_timer", None), None
        if timer is not None:
            manager = context.window_manager
            manager.event_timer_remove(timer)
            manager.progress_end()
            workspace = getattr(context, "workspace", None)
            if workspace is not None:
                workspace.status_text_set(None)

    def _finish(self, context: Any, outcome: Any) -> set[str]:
        """Lo que pasó (RF-008-26): cuántas operaciones se recalcularon, las unidades que no
        y lo que se dejó fuera, con su motivo; los indicadores, al día sin esperar al tic."""
        from ...core.provenance.recompute import UnitStatus

        self._steps = None  # terminado: nada que cerrar
        self._cleanup(context)
        self.result = outcome
        for result in outcome.results:  # lo recalculado: Ctrl+Z no lo deshace (RF-008-32)
            if result.status is UnitStatus.DONE:
                for op_type in result.unit.op_types:
                    undo_watch.record(UndoKind.OPERATION, op_type)
        _inputs_written()
        language = i18n.language()
        done = sum(len(result.operations) for result in outcome.results
                   if result.status is UnitStatus.DONE)
        if outcome.cancelled:
            self._report({"INFO"}, tr("Recompute cancelled: operations recomputed, {done}; "
                                      "the rest is still stale", done=done))
        elif outcome.results:
            self._report({"INFO"}, tr("Operations recomputed: {done}", done=done))
        elif not outcome.remaining.skipped:
            self._report({"INFO"}, tr("Nothing to recompute"))
        for result in outcome.results:
            if result.status is not UnitStatus.DONE:
                self._report({"WARNING"}, result.text(language=language) or "")
        if outcome.limit_reached:  # T51: el tope de pasadas contra los bucles; lo obsoleto lo recalcula la orden siguiente
            self._report({"WARNING"}, tr("Recompute stopped after {passes} passes: what is still stale does not "
                                         "settle; check what changed it", passes=outcome.passes))
        for skipped in outcome.remaining.skipped:
            self._report({"WARNING"}, skipped.text(language=language))
        return {"CANCELLED"} if outcome.cancelled else {"FINISHED"}


class GEOBLENDER_OT_core_recompute_stale(_RecomputeModal, bpy.types.Operator):
    """Recompute the results whose inputs changed"""

    bl_idname = RECOMPUTE_STALE
    bl_label = "Recompute the stale results"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    scope: EnumProperty(  # type: ignore[valid-type]
        name="Scope",
        description="What is recomputed: everything, what depends on a change or one result",
        items=SCOPE_ITEMS, default="ALL", options=_HIDDEN,
    )
    subject_uid: StringProperty(  # type: ignore[valid-type]
        name="Subject", description="Uid of what changed (CAUSE) or of the result (ITEM)",
        options=_HIDDEN,
    )

    @classmethod
    def poll(cls, context: Any) -> bool:
        return _write_poll(cls)

    def _scope(self, project: Project) -> Any:
        """El ámbito de ``core.provenance.recompute`` de lo que se pidió."""
        from ...core.provenance.recompute import SCOPE_ALL

        if self.scope == "ALL":
            return SCOPE_ALL
        subject = self.subject_uid.strip()
        if not subject:
            raise _NothingToDo("")
        if self.scope == "CAUSE":
            return _cause_scope(project, subject)
        return subject

    def execute(self, context: Any) -> set[str]:
        """Empieza el recálculo (``core.provenance.recompute.recompute_steps``) y lo avanza en
        el modal, con un temporizador de la ventana (sin ventana no se puede: espera a los
        trabajos de la 004, que sigue el monitor de los trabajos en el bucle de Blender)."""
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        if not self._can_start(context):
            return {"CANCELLED"}
        from ...core.provenance.recompute import recompute_settled_steps

        project = SESSION.project
        self._cancel = False
        try:
            steps = _with_afters(project, recompute_settled_steps(  # de una vez (T51); lo que un módulo pone al día al terminar (T43), con Esc (T49)
                project, scope=self._scope(project), cancelled=lambda: self._cancel),
                cancelled=lambda: self._cancel)
        except _NothingToDo as exc:
            if not str(exc):
                self.report({"ERROR"}, tr("Indicate what to recompute: the uid of what changed "
                                          "or of a result"))
                return {"CANCELLED"}
            self.report({"INFO"}, tr("Nothing stale depends on «{subject}»", subject=str(exc)))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        except (TypeError, ValueError) as exc:
            self.report({"ERROR"}, _sentence(str(exc)))
            return {"CANCELLED"}
        return self._start_modal(context, steps)


# Lo que no se puede usar, dar por buena, capas sin registrar y cancelar (T54) ----------------

RESOLVE_DATASET = "geoblender.core_resolve_dataset"
ACCEPT_REVIEW = "geoblender.core_accept_review"
RESOLVE_UNREGISTERED = "geoblender.core_resolve_unregistered"
CANCEL_CHECKS = "geoblender.core_cancel_checks"

OFFER_ITEMS = [
    ("ACCEPT", "Accept the edit", "Accept the external edit with a reason: the dataset can be "
                                  "used again"),
    ("RECOMPUTE", "Recompute", "Repeat the operation of Geoblender that wrote the dataset"),
    ("REIMPORT", "Reimport", "Reimport its input from the source as a new input that "
                             "replaces it"),
]
"""Lo que se ofrece para un dato bloqueado, que falta o dañado (identificador = nombre de
``core.datasets.Offer``; RF-008-56, RF-008-57)."""

UNREGISTERED_KIND_ITEMS = [
    ("TABLE", "Layer or table", "A layer or table of the project database"),
    ("FILE", "File", "A file of the project data folders"),
]
"""Lo que hay sin registrar (identificador = nombre de ``core.datasets.ForeignKind``)."""

UNREGISTERED_DECISION_ITEMS = [
    ("REGISTER", "Register as input", "Register the layer as a new input of the project"),
    ("IGNORE", "Ignore", "Stop warning about it: nothing of it is moved or changed"),
]
"""Las dos decisiones sobre algo sin registrar (RF-008-62)."""


def _resolution(conn: sqlite3.Connection, key: str) -> Any:
    """Lo que no se puede usar del dato ``key`` (uid o nombre de un dato vivo):
    ``core.datasets.external.Unusable``, o ``None`` si se puede usar.
    ``ValidationError`` (``core.dataset_unknown``) si no está."""
    from ...core.datasets import external

    external.offers(conn, key)  # core.dataset_unknown si no está
    found = external.unusable(conn, key)
    return found[0] if found else None


class GEOBLENDER_OT_core_resolve_dataset(_RecomputeModal, bpy.types.Operator):
    """Accept the external edit, recompute or reimport a dataset that cannot be used"""

    bl_idname = RESOLVE_DATASET
    bl_label = "Decide on a dataset edited outside…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    dataset_uid: StringProperty(  # type: ignore[valid-type]
        name="Dataset", description="Uid or name of the dataset", options=_HIDDEN,
    )
    decision: EnumProperty(  # type: ignore[valid-type]
        name="Decision", description="Accept the edit, recompute or reimport the dataset",
        items=OFFER_ITEMS, default="ACCEPT", options=_FIELD,
    )
    reason: StringProperty(  # type: ignore[valid-type]
        name="Reason",
        description="Why the edit is accepted or the dataset reimported (required)",
        options=_FIELD,
    )

    @classmethod
    def poll(cls, context: Any) -> bool:
        return _write_poll(cls)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Abre el diálogo con el aviso del dato y lo que se ofrece para resolverlo (elegida
        la que pasó quien la lanza, o la primera): nada cambia hasta que la persona lo
        acepta."""
        project = SESSION.project
        language = i18n.language()
        try:
            with project.read() as conn:
                found = _resolution(conn, self.dataset_uid)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        if found is None:
            self._notice = tr("Dataset «{name}» can be used: there is nothing to resolve",
                              name=self.dataset_uid)
            self._offers = ()
        else:
            self._notice = found.text(language)
            self._offers = tuple(offer.name for offer in found.offers)
        if not self.properties.is_property_set("decision") and self._offers:
            self.decision = self._offers[0]
        return _dialog(self, context, RESOLVE_DATASET)

    def draw(self, context: Any) -> None:
        from ...core.datasets.external import Offer, offer_label

        layout = self.layout
        language = i18n.language()
        for line in textwrap.wrap(getattr(self, "_notice", ""), NOTICE_CHARS,
                                  break_long_words=False, break_on_hyphens=False):
            layout.label(text=line, translate=False)
        offered = getattr(self, "_offers", tuple(offer.name for offer in Offer))
        row = layout.row(align=True)
        for offer in Offer:
            sub = row.row(align=True)
            sub.enabled = offer.name in offered
            sub.prop_enum(self, "decision", offer.name, text=offer_label(offer, language),
                          translate=False)
        layout.prop(self, "reason", text=tr("Reason"), translate=False)

    def _progress_text(self, step: Progress) -> str:
        return tr("Recomputing «{name}»… Esc: cancel", name=getattr(self, "_name", ""))

    def execute(self, context: Any) -> set[str]:
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        if not self.properties.is_property_set("decision"):
            self.report({"WARNING"}, tr("Choose whether to accept the edit, recompute or "
                                        "reimport the dataset: nothing changed"))
            return {"CANCELLED"}
        if self.decision == "RECOMPUTE":
            return self._recompute(context)
        from ...core.datasets import external

        project = SESSION.project
        language = i18n.language()
        try:
            if self.decision == "ACCEPT":
                with project.write_transaction() as conn:
                    record = external.accept_edit(conn, project, self.dataset_uid, self.reason)
                done = messages.render("core.edit_accepted", language=language,
                                       name=record.name, reason=self.reason.strip())
            else:
                done = self._reimport(project)
        except contract.SettingsNeeded as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, TypeError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        _inputs_written()
        self.report({"INFO"}, done)
        return {"FINISHED"}

    def _recompute(self, context: Any) -> set[str]:
        """Recalcular (``core.provenance.recompute.recompute_dataset_steps``) en el modal."""
        if not self._can_start(context):
            return {"CANCELLED"}
        from ...core.provenance.recompute import recompute_dataset_steps

        project = SESSION.project
        self._cancel = False
        try:
            with project.read() as conn:
                found = _resolution(conn, self.dataset_uid)
            self._name = self.dataset_uid if found is None else found.record.name
            steps = recompute_dataset_steps(project, self.dataset_uid,
                                            cancelled=lambda: self._cancel)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        return self._start_modal(context, steps)

    def _reimport(self, project: Project) -> str:
        """Reimportar: la entrada de lo importado (o cuya importación lo escribió), con el
        importador de su módulo, como una entrada nueva que la sustituye (RF-008-11)."""
        from ...core.provenance.importer import reimport_input  # al usarlo

        with project.read() as conn:
            found = _resolution(conn, self.dataset_uid)
            if found is None or found.input_uid is None:
                name = self.dataset_uid if found is None else found.record.name
                raise messages.ProvenanceError("core.reimport_dataset_not_offered", name=name)
            entry = _input_record(conn, project, found.input_uid)
        reimport_input(project, entry.uid, self.reason)
        undo_watch.record(UndoKind.INPUT, entry.name)  # Ctrl+Z no la deshace
        return tr("Input «{name}» updated: what depended on the previous one is stale",
                  name=entry.name)


class GEOBLENDER_OT_core_accept_review(bpy.types.Operator):
    """Accept as good, with a reason, an operation that awaits review by hand"""

    bl_idname = ACCEPT_REVIEW
    bl_label = "Accept as good…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    operation_uid: StringProperty(  # type: ignore[valid-type]
        name="Operation", description="Uid of the operation that awaits review by hand",
        options=_HIDDEN,
    )
    reason: StringProperty(  # type: ignore[valid-type]
        name="Reason", description="Why the operation is accepted as good (required)",
        options=_FIELD,
    )

    @classmethod
    def poll(cls, context: Any) -> bool:
        return _write_poll(cls)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Abre el diálogo con la operación, por qué espera revisión a mano y el motivo: nada
        cambia hasta que la persona lo acepta."""
        from ...core.provenance.stale import review_item

        project = SESSION.project
        try:
            with project.read() as conn:
                found = review_item(conn, self.operation_uid, language=i18n.language())
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        if found is None:
            self._notice = tr("Operation «{name}» does not await review by hand: there is "
                              "nothing to accept as good", name=self.operation_uid)
        else:
            defn = contract.OPERATIONS.get(found.op_type)
            shown = text(defn.label_msgid) if defn is not None and defn.label_msgid \
                else found.op_type
            self._notice = tr("Operation «{name}» ({op_type}) awaits review by hand: {cause}",
                              name=shown, op_type=found.op_type, cause=found.text)
        return _dialog(self, context, ACCEPT_REVIEW)

    def draw(self, context: Any) -> None:
        layout = self.layout
        for line in textwrap.wrap(getattr(self, "_notice", ""), NOTICE_CHARS,
                                  break_long_words=False, break_on_hyphens=False):
            layout.label(text=line, translate=False)
        layout.prop(self, "reason", text=tr("Reason"), translate=False)

    def execute(self, context: Any) -> set[str]:
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        from ...core.provenance.recompute import accept_review

        try:
            accept_review(SESSION.project, self.operation_uid, self.reason)
        except (GeoblenderError, sqlite3.Error, OSError, TypeError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        undo_watch.record(UndoKind.OPERATION, contract.ACCEPT_REVIEW)  # la que la sustituye
        _inputs_written()
        self.report({"INFO"}, tr("Operation accepted as good: what depends on it can be "
                                 "recomputed"))
        return {"FINISHED"}


class GEOBLENDER_OT_core_resolve_unregistered(bpy.types.Operator):
    """Register as an input a layer created in the project, or ignore it"""

    bl_idname = RESOLVE_UNREGISTERED
    bl_label = "Unregistered layer or file…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    kind: EnumProperty(  # type: ignore[valid-type]
        name="Kind", description="A layer or table of the project, or a file",
        items=UNREGISTERED_KIND_ITEMS, default="TABLE", options=_HIDDEN,
    )
    name: StringProperty(  # type: ignore[valid-type]
        name="Name",
        description="Name of the layer or table, or path of the file in the project",
        options=_HIDDEN,
    )
    decision: EnumProperty(  # type: ignore[valid-type]
        name="Decision", description="Register the layer as an input or ignore it",
        items=UNREGISTERED_DECISION_ITEMS, default="REGISTER", options=_FIELD,
    )
    reason: StringProperty(  # type: ignore[valid-type]
        name="Reason", description="Why it is ignored (optional)", options=_FIELD,
    )

    @classmethod
    def poll(cls, context: Any) -> bool:
        return _write_poll(cls)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Abre el diálogo con el aviso de lo que hay sin registrar y las dos decisiones
        (registrar, solo una capa o una tabla de ``gpkg_contents``): nada cambia hasta que la
        persona lo acepta."""
        from ...core.datasets.orphans import unregistered_tables

        project = SESSION.project
        language = i18n.language()
        listed = f"«{self.name}»"
        registrable = False
        if self.kind == "TABLE":
            try:
                with project.read() as conn:
                    registrable = any(item.registrable and item.name == self.name
                                      for item in unregistered_tables(conn))
            except (GeoblenderError, sqlite3.Error, OSError) as exc:
                self.report({"ERROR"}, error_text(exc))
                return {"CANCELLED"}
            self._notice = messages.render("core.unregistered_tables", language=language,
                                           tables=listed)
        else:
            self._notice = messages.render("core.foreign_files", language=language,
                                           files=listed)
        self._can_register = registrable
        if not self.properties.is_property_set("decision"):
            self.decision = "REGISTER" if registrable else "IGNORE"
        return _dialog(self, context, RESOLVE_UNREGISTERED)

    def draw(self, context: Any) -> None:
        layout = self.layout
        for line in textwrap.wrap(getattr(self, "_notice", ""), NOTICE_CHARS,
                                  break_long_words=False, break_on_hyphens=False):
            layout.label(text=line, translate=False)
        row = layout.row(align=True)
        for value, shown, allowed in (
            ("REGISTER", tr("Register as input"), getattr(self, "_can_register", True)),
            ("IGNORE", tr("Ignore"), True),
        ):
            sub = row.row(align=True)
            sub.enabled = allowed
            sub.prop_enum(self, "decision", value, text=shown, translate=False)
        layout.prop(self, "reason", text=tr("Reason"), translate=False)

    def execute(self, context: Any) -> set[str]:
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        project = SESSION.project
        language = i18n.language()
        name = self.name.strip()
        try:
            if self.decision == "REGISTER":
                if self.kind != "TABLE":
                    self.report({"ERROR"}, tr("«{name}» is a file: only layers and tables are "
                                              "registered as inputs", name=name))
                    return {"CANCELLED"}
                from ...core.provenance.importer import import_layer  # al usarlo

                imported = import_layer(project, name)
                done = imported.text(language)
                undo_watch.record(UndoKind.INPUT, imported.input.name)  # Ctrl+Z no la deshace
            else:
                from ...core.datasets.orphans import ignore

                with project.write_transaction() as conn:
                    ignore(conn, project, self.kind.lower(), name, self.reason.strip() or None)
                done = tr("«{name}» ignored: it is no longer warned about", name=name)
        except contract.SettingsNeeded as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, TypeError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        from ..ui import provenance as ui  # al usarlo (ARQ-08)

        try:
            ui.fill_inputs()
        except (GeoblenderError, sqlite3.Error, OSError):
            LOGGER.warning("No se pudo volver a leer el registro de entradas", exc_info=True)
        _inputs_written()
        self.report({"INFO"}, done)
        return {"FINISHED"}


class GEOBLENDER_OT_core_cancel_checks(bpy.types.Operator):
    """Stop the project checks and the hashes in progress"""

    bl_idname = CANCEL_CHECKS
    bl_label = "Cancel the checks"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        reason = SESSION.unavailable()
        if reason is None and not SESSION.running:
            reason = tr("No project check in progress")
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    def execute(self, context: Any) -> set[str]:
        """Para la comprobación en marcha o prevista (``ProvenanceSession.cancel``: cierra sus
        pasos, lo que tenía en trabajos de hash se cancela y no se registra nada; la puerta
        deja de esperarla)."""
        if not SESSION.running:
            self.report({"INFO"}, tr("No project check in progress"))
            return {"CANCELLED"}
        SESSION.cancel()
        self.report({"INFO"}, tr("Project checks cancelled: what was not checked is checked "
                                 "before using it"))
        return {"FINISHED"}


# Grafo de operaciones y procedencia (T55) ---------------------------------------------------

SHOW_LINEAGE = "geoblender.core_show_lineage"


class GEOBLENDER_OT_core_show_lineage(bpy.types.Operator):
    """What each result comes from and what depends on it"""

    bl_idname = SHOW_LINEAGE
    bl_label = "Operation graph and provenance…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    item_uid: StringProperty(  # type: ignore[valid-type]
        name="Figure or dataset",
        description="Uid of the figure, the dataset or the operation, or name of a dataset; "
                    "empty: the last one asked for",
        default="", options=_HIDDEN,
    )

    @classmethod
    def poll(cls, context: Any) -> bool:
        reason = SESSION.unavailable()
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    def invoke(self, context: Any, event: Any) -> set[str]:
        return self.execute(context)

    def execute(self, context: Any) -> set[str]:
        """Lee la procedencia de ``item_uid`` (vacío: la de la búsqueda del panel, otra vez)
        y abre el panel, que, si no está en el proyecto, dice por qué y lo que contiene el
        texto; desde un guion (sin ventana o en ``blender -b``), eso es un error. Solo lee:
        también en solo lectura."""
        from ..ui import provenance as ui  # al usarlo (ARQ-08)

        wanted = self.item_uid.strip() or None
        try:
            found = ui.search_lineage(wanted)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        if wanted is not None and not found and not _interactive(context):
            self.report({"ERROR"}, ui.lineage_error())
            return {"CANCELLED"}
        if getattr(context, "window", None) is None:
            return {"FINISHED"}  # desde un guion sin ventana: las filas, sin la ventana
        return _call_panel(ui.LINEAGE_PANEL)


classes: tuple[type, ...] = (
    GEOBLENDER_OT_core_show_parameters,
    GEOBLENDER_OT_core_set_parameter,
    GEOBLENDER_OT_core_confirm_parameter,
    GEOBLENDER_OT_core_show_inputs,
    GEOBLENDER_OT_core_check_inputs,
    GEOBLENDER_OT_core_resolve_input,
    GEOBLENDER_OT_core_discard_input,
    GEOBLENDER_OT_core_edit_input,
    GEOBLENDER_OT_core_recompute_stale,
    GEOBLENDER_OT_core_resolve_dataset,
    GEOBLENDER_OT_core_accept_review,
    GEOBLENDER_OT_core_resolve_unregistered,
    GEOBLENDER_OT_core_cancel_checks,
    GEOBLENDER_OT_core_show_lineage,
)
"""Los operadores reales de la 008: ya todas sus órdenes (T50 a T55)."""


# Registro ---------------------------------------------------------------------------------


def register() -> None:
    """Instala los textos de la procedencia, de los parámetros y del trabajo de hash en
    ``core.i18n``, registra las declaraciones de ``core`` (con el tipo de trabajo
    ``core_content_hash``), da a la sesión sus trabajos de hash (:data:`HASH_JOBS`), la apunta
    a los cambios de proyecto, escucha las carpetas de trabajos borradas
    (:func:`on_jobs_removed`), pone la nota de la lista de trabajos (:func:`job_note`) y el
    temporizador del aviso de las carpetas de solo lectura (persistente, para que no lo quite
    abrir otro ``.blend`` antes de que se dispare); idempotente."""
    i18n.install(messages.CATALOG_ES)
    i18n.install(params.CATALOG_ES)
    i18n.install(content_hash.CATALOG_ES)
    try:
        _register_declarations()
    except BaseException:
        _unregister_declarations()
        raise
    SESSION.hash_jobs = HASH_JOBS
    project_session.add_listener(on_project_changed)
    SESSION.on_project_changed(project_session.current())
    jobs_ops.add_removal_listener(on_jobs_removed)
    job_list.set_note_provider(job_note)
    forget_read_only_warning()
    if not bpy.app.timers.is_registered(warn_read_only_dirs):
        bpy.app.timers.register(warn_read_only_dirs, first_interval=0.0, persistent=True)


def unregister() -> None:
    """Deja de escuchar los cambios de proyecto y las carpetas de trabajos borradas, quita la
    nota de la lista de trabajos y olvida lo pendiente de incorporar y lo empezado (sus
    operaciones siguen «en curso»: el lanzador ya interrumpió sus trabajos), para la
    comprobación en marcha (quita su temporizador y cancela lo pendiente) y olvida el
    proyecto, quita el temporizador del aviso
    (si aún no se disparó) y olvida que se avisó (la sesión siguiente avisa otra vez), quita
    los trabajos de hash de la sesión y las declaraciones de ``core`` que registró; las
    traducciones instaladas se quedan; idempotente."""
    project_session.remove_listener(on_project_changed)
    jobs_ops.remove_removal_listener(on_jobs_removed)
    if job_list.note_provider() is job_note:
        job_list.set_note_provider(None)
    _STATE.jobs.clear()
    _STATE.begun.clear()
    _STATE.recomputing = False
    SESSION.reset()
    SESSION.hash_jobs = None
    if bpy.app.timers.is_registered(warn_read_only_dirs):
        bpy.app.timers.unregister(warn_read_only_dirs)
    forget_read_only_warning()
    _unregister_declarations()
