# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que habilitar Geoblender no importa desde la spec 031 (T52; RNF-001-03 de la spec 001: habilitar ≤ 0,57 s).

Lo comparten el guardián sin Blender, sobre el árbol sintáctico (``tests/unit/architecture/test_lazy_registration.py``), y el que habilita de verdad dentro de Blender
(``tests/blender/test_lazy_registration_t52.py``). Solo biblioteca estándar.
"""

DEFERRED_T52: tuple[str, ...] = (
    # El plan de avances de la 022 y el del balance de la 031: los modelos (``@dataclass``) y sus almacenes. Los pide quien abre un diálogo de sus filas o
    # calcula; las órdenes (``bl.ops.res_plan_edit`` y ``bl.ops.res_balance``) los importan al usarlos.
    "reserves.balance_model", "reserves.balance_plan_store", "reserves.plan_model", "reserves.plan_store",
    # El recorrido del grafo de la procedencia y la obsolescencia de la 008: los pide quien termina, ingiere o recalcula una operación, no habilitar
    # (``core.provenance.operations`` y ``reserves.volumes`` los importan al usarlos).
    "core.provenance.graph", "core.provenance.stale",
    # El almacén, la validación y los datos de la vista de los sondeos de la 005 (y lo que solo ellos arrastran): los pide la primera orden de sondeos o la
    # primera lectura de un proyecto que los tiene; ``drillholes.jobs`` no (el registro declara con él el tipo de trabajo).
    "drillholes.store", "drillholes.validate", "drillholes.view_data", "drillholes.build_base", "drillholes.report", "drillholes.conventions",
    "drillholes.ports",
    # El cálculo de la cubicación de la 011 (su núcleo, los polígonos de los dominios, la cobertura y las tablas por etapas): las declaraciones
    # (``reserves.provenance``) lo importan al usarlo; los papeles ``start`` y ``final`` viven en ``reserves.surfaces``.
    "reserves.volumes", "reserves.kernel", "reserves.polygons", "reserves.stages", "reserves.coverage", "gis.polygons", "gis.coverage",
)
