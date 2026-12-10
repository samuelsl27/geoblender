# SPDX-License-Identifier: GPL-3.0-or-later
"""El registro del diseño en Blender (spec 013, T21; HU-013-1 a HU-013-6; RF-013-33; plan 013
§5.1, §5.2.4, §5.3.3, D-30; ADR-0025 §2, ADR-0027; principio 8).

- ADR-0025 §2, ADR-0027: habilitar registra en ``core`` lo que declara la 013: sus dos
  definiciones de parámetros del proyecto (tolerancia de cara y umbral de aviso de magnitud), sus
  seis familias (los cinco valores de un perfil de banco y el talud impuesto de un sector), sus
  tres tipos de operación (``des.envelope`` y ``des.stepped_design``, de la versión; la edición de
  los perfiles, del proyecto) y sus quince cifras; y lo de la 014 (T05; RF-014-29): sus siete
  parámetros, sus cinco tipos de operación de la versión (repetibles; reproducibles salvo el
  ajuste) y sus quince cifras, con sus cinco órdenes reales de la entrada «014» (entregada desde
  la T58); y lo de la 015 (T04; RF-015-02): las 19 familias de parámetros de una plataforma, sus tres
  tipos de operación de la versión (repetibles y reproducibles: ``des.platform``,
  ``des.declare_constraints`` y ``des.entity_layer``, con la orden «Plataforma…» de la entrada de R-36,
  real desde la T15 y sin entregar hasta la T31) y sus catorce cifras; ``bl/ops/des.py`` lo quita y lo
  vuelve a poner con los mismos objetos y deja lo que otro registró antes con las mismas claves.
- El contrato de registro de la 008 (RF-008-26, RF-009-05, RF-009-11): cada tipo con su versión
  1.0, su ámbito, sus órdenes en el catálogo y, los dos que se repiten, su recálculo (por la cola
  de ``des``), su reproducción (la de ``design.reproduce``, al usarla) y la tolerancia de sus
  cifras; sus textos, en español.
- RF-013-33: las órdenes de Diseño que escriben (las bases :class:`DesignCommand` y
  :class:`DesignCommandAware`) están activas con un proyecto en escritura y la versión activa
  editable o sin versión activa, y desactivadas con su motivo sin proyecto, en solo lectura o con
  la versión activa SUPERADO.
- D-14, RF-013-31: el cálculo abierto (sin registrar) se descarta al cambiar de proyecto y al
  desactivar Geoblender: no deja temporales.
- Principio 8: deshabilitar no deja clases, ``WindowManager.geoblender_design`` ni
  ``geoblender_design_preview``, temporizadores, parámetros, familias, operaciones ni cifras de
  la 013, y la huella entera de Blender vuelve a la del principio de la sesión.

Rejillas mínimas y un solo proyecto por prueba que lo necesita (RNF-001-01). Se ejecuta con
``tools/run_blender_tests.py``.
"""

import dataclasses
import importlib
import sys
import unittest
from collections.abc import Callable, Iterator
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import draw
from tests.support.trees import temp_folder

ENTRY = "013"
ENTRY_TITLE = ("Envelopes and benching", "Envolventes y escalonado")
COUNTS = {"parámetros": 16, "familias": 213, "operaciones": 32, "grupos": 0, "cifras": 150, "trabajos": 2}  # la 032 (T17) añade «des.draw_pit_guide»; la 028 (T15), el desfase, las curvas y su trabajo; (T18), las roturas y su trabajo; (T20), los seis filtros de las roturas
"""Lo de ``des`` en ``core``: 2 + 7 definiciones (013 y 014), 6 + 21 + 69 + 49 familias (013, 015, 016 y 017; la 20.ª de la 015,
``discarded``, es de la T25 y la 21.ª, ``stockpile``, de la T21 de la 016; las 69 de la 016 son las de sus cuatro tipos: 25 + 13 + 14 + 17;
las 49 de la 017, las de la pista, la accesibilidad y el perfil de pista: 26 + 8 + 15), 3 + 5 + 3 + 5 + 4 tipos de
operación (013, 014, 015, 016 y 017; la 016, con el de la detección del proyecto, T04; la 017, con la edición de los perfiles de pista, de
proyecto) y 15 + 15 + 14 + 22 + 32 cifras (T04 de la 015; T03 de la 016; T03 de la 017: 23 de la pista y 9 de la accesibilidad).
La 018 (T03): 183 familias = 153 menos las 8 de la corta de la T02 más 23 + 3 + 4 + 8 (la corta, sus valores por sector, la roseta y la rampa); 26 tipos con los tres de la corta, la edición de rosetas y la de rampas; 21 cifras de la corta.
La 031 (T02 y T03): 203 familias = 183 más las 19 de un destino del estéril (``des.dump.{e}.*``: los 8 de la T02 y 11 de la T03) y la del apoyo por periodo (``des.dump.{e}.support.{p}``); 28 tipos con ``des.dump`` y ``des.dump_stage``; 14 cifras (10 del destino y 4 de su estado por periodo).
La 031 (T50): 29 tipos con ``des.dump_layer`` (las capas de los destinos para QGIS: se repite y no se reproduce); sin familias ni cifras nuevas.
La 028 (T15): 10 parámetros con ``des.contours.index_offset_m``, 31 tipos con ``des.design_contours`` (de versión, se repite por su trabajo y no se
reproduce) y su tipo de trabajo, ``des_design_contours`` (``design.jobs``).
La 028 (T18): 32 tipos con ``des.breaklines`` (de versión, se repite por su trabajo y no se reproduce) y su tipo de trabajo, ``des_breaklines``.
La 028 (T20): 16 parámetros con los seis filtros de las líneas de rotura (``des.breaklines.*``, HIPÓTESIS; D-5).
La 032 (T02): 213 familias = 203 más las 10 de la rampa por guía en ``des.pitramp.{q}.*`` (DIFF-018q); sin tipos ni cifras nuevos.
La 032 (T13): 150 cifras = 133 más las 17 de cada rampa por guía (``des.pit_guide_*``, RF-032-19 y 20); sin familias ni tipos nuevos."""
OURS = ("des.", "des_")  # las claves de la 013 en los registros de core
VERSION_TYPES = ("des.envelope", "des.stepped_design")
PROFILES_TYPE = "des.edit_bench_profiles"
QUARRY_TYPES = ("des.excavation_area", "des.quarry", "des.edge_transition", "des.fill_only",
                "des.refit")
"""Los cinco tipos de la 014 (T05): de la versión y repetibles."""
ENTITY_TYPES = ("des.platform", "des.declare_constraints", "des.entity_layer")
"""Los tres tipos de la 015 (T04): de la versión y repetibles; se reproducen los dos primeros (la capa de entidades, T30,
es una vista regenerable)."""
SUPPORTED_TYPES = ("des.stockpile_detect", "des.stockpile_detect_project", "des.stockpile_removal", "des.buttress",
                   "des.body")
"""Los cinco tipos de la 016 (T03 y T04): repetibles y reproducibles, sin comportamiento todavía; cuatro de la versión y
la detección de acopios **del proyecto** (T04, D-15: el mismo algoritmo con otro ámbito)."""
PROJECT_TYPES_016 = ("des.stockpile_detect_project",)
"""Los tipos de la 016 que son de ``project`` (el resto, de ``version``)."""
COMMANDS_016: dict[str, str] = {"des.stockpile_detect": "geoblender.des_detect_stockpiles",
                                "des.stockpile_detect_project": "geoblender.des_detect_stockpiles",
                                "des.stockpile_removal": "geoblender.des_remove_stockpile",
                                "des.buttress": "geoblender.des_add_buttress",
                                "des.body": "geoblender.des_create_body"}
"""La orden de cada uno (las definitivas de la T35: se conservan los nombres del catálogo, ``des_add_buttress``, y la
«Unidad por espesor sobre su apoyo…» pasa a ser ``des_create_body``). **Todas están en el catálogo** desde la T35 (la entrada 016, entregada),
cada una con su clase real."""
ROAD_TYPES = ("des.road", "des.road_access", "des.road_propose", "des.road_layer")
PIT_TYPES = ("des.pit", "des.pit_expand", "des.pit_layer")  # la 018 (T02 y T03)
PIT_PROVISIONAL: set[str] = set()
"""Las órdenes provisionales del catálogo que lanzan los tipos de la corta (018): las sustituyen las tareas de la fase G."""
PIT_REAL = {"geoblender.des_create_pit", "geoblender.des_expand_bench", "geoblender.des_edit_pit_rose", "geoblender.des_edit_pit_ramp", "geoblender.des_pit_skyline"}
"""«Nueva corta…» (018, T31), «Expandir banco…» (T32b), «Roseta de taludes…» y «Rampa…» (018, T32) y «Línea de cielo…» (T33): ya con su clase real (``bl.ops.des_pit``; sus pruebas son ``milestone_pit_ops.py`` y ``test_pit_edit_ops.py``); su entrada, R-35, la entrega la T35."""
DUMP_TYPES = ("des.dump", "des.dump_stage", "des.dump_layer")  # la 031 (T02 y T50)
GUIDE_SAVE = "geoblender.des_save_pit_guide"
CONTOUR_TYPES = ("des.design_contours", "des.breaklines")  # la 028 (T15 y T18): las curvas y las roturas del diseño, de la versión, repetibles y no reproducibles
CONTOUR_COMMAND = "geoblender.gis_export_breaklines"
"""La orden que lanza las curvas de diseño (028): «Curvas y líneas de rotura del diseño…», provisional en el catálogo hasta la T23."""
"""La orden que lanza la guía dibujada en la vista (032, T17; ``des.draw_pit_guide``): «Guardar la guía dibujada…», interna de la entrada 032."""
DUMP_REAL = {"geoblender.des_design_waste_dump", "geoblender.des_stage_dumps"}
"""Las órdenes que lanzan los dos tipos de la 031: «Escombrera por tongadas…» y «Estado de los destinos…», ya en el catálogo con su clase real (T28; ``bl.ops.des_dump``, que prueba ``test_dump_catalog.py``); su cuerpo llega con las T29 y T31."""
PIT_PROJECT_TYPES = ("des.edit_pit_roses", "des.edit_pit_ramps", "des.draw_pit_guide")  # la edición de las rosetas y de las rampas: de proyecto (T03); la guía dibujada (032, T17)
"""Los cuatro tipos de la 017 (T03 y T26): de la versión y repetibles; los tres primeros, reproducibles (sin comportamiento todavía el último, «Proponer el trazado»); **la capa de ejes de pistas
(``des.road_layer``, T26-a) no se reproduce**: incluye el estado de cada pista, que deduce el grafo (como la capa de entidades)."""
ROAD_PROFILES_TYPE = "des.edit_road_profiles"
"""La edición de los perfiles de pista (T03): de proyecto y sin repetición, como la de los perfiles de banco."""
COMMANDS_017: dict[str, str] = {"des.road": "geoblender.des_create_road", "des.road_access": "geoblender.des_road_access",
                                "des.road_propose": "geoblender.des_propose_road", "des.road_layer": "geoblender.des_create_road",
                                "des.edit_road_profiles": "geoblender.des_edit_road_profile"}
"""La orden de cada uno (plan 017 §5.3.3). **Todas están en el catálogo** desde la T33b (la entrada 017, entregada, con su casa en Diseño ▸ Pistas y entidades: sustituyen a las
tres provisionales de R-40, D-20), cada una con su clase real. «Exportar pista…» (T33 (a)) no es de ningún tipo de operación (exportar no lo es: H-9), así que no está en ``COMMANDS_017``."""
PLATFORM_COMMAND = "geoblender.des_create_platform"
"""La orden de los tres: la «Plataforma…» de la entrada 015 (T15: la clave definitiva, que sustituyó a
``des_draw_platform``). Tiene su clase real; la entrada la entrega la T31."""
ENTRY_015 = "015"
REPRODUCED = {"des.envelope": "reproduce_envelope", "des.stepped_design": "reproduce_design",
              "des.excavation_area": "reproduce_excavation_area",
              "des.quarry": "reproduce_quarry",
              "des.edge_transition": "reproduce_edge_transition",
              "des.fill_only": "reproduce_fill_only",
              "des.platform": "reproduce_platform",
              "des.declare_constraints": "reproduce_declare_constraints",
              "des.stockpile_detect": "reproduce_stockpile_detect",
              "des.stockpile_detect_project": "reproduce_stockpile_detect",
              "des.stockpile_removal": "reproduce_stockpile_removal",
              "des.buttress": "reproduce_buttress", "des.body": "reproduce_body",
              "des.road": "reproduce_road", "des.road_access": "reproduce_road_access",
              "des.road_propose": "reproduce_road_propose", "des.pit": "reproduce_pit",
              "des.pit_expand": "reproduce_pit_expand", "des.dump": "reproduce_dump", "des.dump_stage": "reproduce_dump_stage"}
"""Los tipos que se reproducen y su función de ``design.reproduce`` (el ajuste de la 014 y la capa de entidades de
la 015, T30, no se reproducen; los cinco de la 016 y los tres de la 017, sí)."""
ENTRY_014 = "014"
COMMANDS_014: frozenset[str] = frozenset({"geoblender.des_create_limit_from_perimeter",
                                          "geoblender.des_design_quarry",
                                          "geoblender.des_create_transitions",
                                          "geoblender.des_design_fill_only",
                                          "geoblender.des_refit_to_limit"})
"""Las órdenes de la 014 (T05: de R-34 a la entrada «014»; T20 a T33, su clase real; T58, la
entrada entregada: ya no salen en gris en sus menús)."""
ENTRY_014_TITLE = ("Quarry with two surfaces", "Cantera con dos superficies")
MENUS_014 = {"GEOBLENDER_MT_ui_design": ("geoblender.des_create_limit_from_perimeter",
                                         "geoblender.des_design_quarry",
                                         "geoblender.des_refit_to_limit",
                                         "geoblender.des_design_fill_only"),
             "GEOBLENDER_MT_ui_reclamation": ("geoblender.des_create_transitions",)}
"""Sus menús (BS §8.7, Diseño ▸ Cantera, y §8.8, Restauración ▸ Superficie final) y las que
dibuja cada uno, en su orden."""
WM_PROPERTY = "geoblender_design"
PREVIEW_PROPERTY = "geoblender_design_preview"
PREVIEW_NAME = "Preview of seeds, domains and constraints"
PREVIEW_ABOUT = "Show the seeds, domains and constraints before computing"
GROUP = "GEOBLENDER_PG_des_panels"
ENTITY_PANEL = "GEOBLENDER_PT_des_entity"
CLASSES_017 = ("GEOBLENDER_OT_des_edit_road_profile", "GEOBLENDER_OT_des_save_road_profile", "GEOBLENDER_OT_des_create_road", "GEOBLENDER_OT_des_road_access", "GEOBLENDER_OT_des_propose_road",
               "GEOBLENDER_OT_des_export_road")
"""Las seis órdenes de la 017 que tienen su clase real (T29, T29b, T30 y T33 (a): «Perfil de pista…» y la interna que lo guarda, «Pista…», «Accesibilidad de las pistas…», «Proponer el trazado…» y «Exportar pista…»)."""
CLASSES_017_UI = ("GEOBLENDER_PG_des_road_profile", "GEOBLENDER_UL_des_road_profiles", "GEOBLENDER_PT_des_road_profiles")
"""El grupo de propiedades, la lista y la ventana de los perfiles de pista (T29). Un grupo de propiedades no es un atributo de ``bpy.types``: se mira por su clase."""
STATUS_MSGID = "Recomputing «{name}»… {percent} %"
STATUS = "Recalculando «{name}»… {percent} %"
DROPPED = "cancelada durante la operación: se desactivó Geoblender antes de empezar"
DELIVERED: frozenset[str] = frozenset({"geoblender.des_edit_bench_profiles",
                                       "geoblender.des_edit_design_sectors",
                                       "geoblender.des_compute_envelope",
                                       "geoblender.des_toggle_preview"})
"""Las cuatro órdenes de Diseño de la 013 (T22 a T25 les dieron su clase real; la T26 las pasó de
R-33 a la entrada «013»)."""
INTERNAL: frozenset[str] = frozenset({"geoblender.des_save_bench_profile",
                                      "geoblender.des_set_sector_slope",
                                      "geoblender.des_export_design_grid",
                                      "geoblender.des_declare_sectors"})
"""Las órdenes internas de sus ventanas (T22, T23, T28 y T44): sin menú, también de la entrada «013»."""
REASON = "Prueba del registro del diseño"
NOT_EDITABLE = "V02 está en estado SUPERADO: cree una versión nueva a partir de ella"


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class _Modules:
    """Los módulos de la extensión que mira la prueba (los de la habilitación en curso)."""

    def __init__(self) -> None:
        self.des_ops = _module("bl.ops.des")
        self.queue = _module("bl.ops.incorporation")
        self.params = _module("core.params")
        self.contract = _module("core.provenance.contract")
        self.provenance = _module("design.provenance")
        self.profiles = _module("design.profiles")
        self.des_params = _module("design.params")
        self.commands = _module("bl.ui.commands")
        self.i18n = _module("core.i18n")
        self.job_catalog = _module("jobs.catalog")

    def registries(self) -> dict[str, dict[str, Any]]:
        """Los registros de ``core`` que amplía la 013, por nombre (copias)."""
        return {
            "parámetros": dict(self.params.DEFINITIONS),
            "familias": dict(self.params.FAMILIES),
            "operaciones": dict(self.contract.OPERATIONS),
            "grupos": dict(self.contract.GROUPS),
            "cifras": dict(self.contract.FIGURES),
            "trabajos": dict(self.job_catalog.WORKERS),
        }

    def ours(self) -> dict[str, list[str]]:
        return {name: sorted(key for key in found if key.startswith(OURS))
                for name, found in self.registries().items()}


class FakeCalculation:
    """Un cálculo abierto de mentira: se descarta una vez y deja de estar abierto."""

    def __init__(self) -> None:
        self.open = True
        self.discarded = 0

    def discard(self) -> None:
        self.discarded += 1
        self.open = False


class DesignRegisteredTest(unittest.TestCase):
    """Con la extensión habilitada (sin importarla otra vez: ``blender_ext.release``)."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.m = _Modules()
        cls.cat = cls.m.commands.catalog()

    @classmethod
    def tearDownClass(cls) -> None:
        blender_ext.release()

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.m.i18n.set_language, self.m.i18n.language())
        self.m.i18n.set_language("es")

    # --- Ayudas -------------------------------------------------------------------------------

    def assertSameRegistries(self, got: dict[str, dict[str, Any]],  # noqa: N802 - unittest
                             expected: dict[str, dict[str, Any]]) -> None:
        """Las mismas claves en cada registro y, en cada una, el mismo objeto."""
        self.assertEqual({name: sorted(found) for name, found in got.items()},
                         {name: sorted(found) for name, found in expected.items()})
        for name, found in got.items():
            for key, item in found.items():
                self.assertIs(item, expected[name][key], f"{name}: {key}")

    def register_others(self) -> list[tuple[str, str, Any]]:
        """Lo que «otro» registra en ``core`` con claves de la 013 antes de registrarla: objetos
        distintos de los suyos. Devuelve (registro, clave, objeto)."""
        m = self.m
        definition = dataclasses.replace(m.des_params.DEFINITIONS[0])
        family = dataclasses.replace(m.des_params.FAMILIES[0])
        operation = dataclasses.replace(m.profiles.OPERATIONS[0])
        figure = dataclasses.replace(m.provenance.FIGURES[0])
        m.params.register_definitions([definition])
        m.params.register_families([family])
        m.contract.register_operation(operation)
        m.contract.register_figure(figure)
        return [("parámetros", definition.key, definition), ("familias", family.pattern, family),
                ("operaciones", operation.op_type, operation), ("cifras", figure.key, figure)]

    def forget_others(self, others: list[tuple[str, str, Any]]) -> Callable[[], None]:
        """Con la 013 quitada, quita lo de «otro» y la vuelve a registrar."""
        m = self.m
        removers = {"parámetros": lambda key: m.params.unregister_definitions("des"),
                    "familias": lambda key: m.params.unregister_families("des"),
                    "operaciones": m.contract.unregister_operation,
                    "cifras": m.contract.unregister_figure}

        def forget() -> None:
            m.des_ops.unregister()
            for name, key, _item in others:
                removers[name](key)
            m.des_ops.register()

        return forget

    def project(self) -> tuple[Any, Any, Any]:
        """Un proyecto nuevo en escritura (fuera de la sesión) con V01 y V02; el proyecto y las
        dos versiones."""
        folder = temp_folder(self, "gb-d21-")
        (folder / "proyectos").mkdir()
        session = _module("bl.scene.project_session")
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(
            window=(700_000.0, 4_400_000.0, 700_024.0, 4_400_024.0), grid_step_m=1.0))
        project = core_project.create_project(folder / "proyectos", settings, session.session(),
                                              session.userdata()).project
        self.addCleanup(project.close)
        store = _module("core.versions.store")
        with project.write_transaction() as conn:
            v01, _revision = store.create_version(conn, project, feature="definitiva",
                                                  title="Definitiva", reason=REASON)
            v02, _revision = store.create_version(conn, project, feature="alternativa",
                                                  title="Alternativa", reason=REASON)
        project.refresh_header()
        return project, v01, v02

    def attach(self, project: Any) -> None:
        """El proyecto como el de la sesión, con su comprobación de apertura hecha (sin
        temporizadores en ``blender -b``)."""
        session = _module("bl.scene.project_session")
        provenance = _module("bl.ops.core_provenance")
        session.attach(project)
        self.addCleanup(session.close)
        for _ in range(2000):
            if provenance.check_tick() is None:
                break

    @staticmethod
    def set_active(version: Any) -> None:
        assert bpy.ops.geoblender.core_set_active_version(
            version_uid="" if version is None else version.uid) == {"FINISHED"}

    def commands_014(self) -> dict[str, tuple[bool, bool]]:
        """Las cinco órdenes de la 014 como las dibujan sus menús (:data:`MENUS_014`, sin
        interfaz: ``tests.support.fake_layout``), en su orden: si se dibujan habilitadas y si el
        ``poll`` de Blender (``bpy.ops``) deja lanzarlas ahora (T58)."""
        found: dict[str, tuple[bool, bool]] = {}
        for menu, idnames in MENUS_014.items():
            items = [item for item in draw(getattr(bpy.types, menu), bpy.context).items
                     if item.target in COMMANDS_014]
            self.assertEqual([item.target for item in items], list(idnames), menu)
            for item in items:
                operator = getattr(bpy.ops.geoblender, item.target.removeprefix("geoblender."))
                found[item.target] = (item.enabled and item.active, operator.poll())
        return found

    # --- Pruebas ------------------------------------------------------------------------------

    def test_a_register_and_unregister_leave_core_as_it_was(self) -> None:
        """ADR-0025 §2, ADR-0027, principio 8 (RF-013-33; RF-015-02): habilitada, la 013 tiene en
        ``core`` sus 2 definiciones de parámetros, sus 6 familias, sus 3 tipos de operación y sus 15
        cifras (ningún grupo acoplado) y, con la 014 y la 015, sus 7 parámetros, sus 20 familias de
        una plataforma, sus 8 tipos de operación y sus 29 cifras. ``bl/ops/des.py`` lo quita todo
        (dos veces: nada más cambia) y lo vuelve a poner (dos veces) con los mismos objetos. Con lo
        que «otro» registró antes con las mismas claves, registrar pone solo lo que falta (lo de
        otro se queda) y desregistrar deja los registros exactamente como estaban."""
        m = self.m
        enabled = m.registries()
        ours = m.ours()
        self.assertEqual({name: len(keys) for name, keys in ours.items()}, COUNTS)
        self.assertEqual(ours["familias"], sorted(
            family.pattern for family in (*m.des_params.FAMILIES, *m.des_params.ENTITY_FAMILIES,
                                          *m.des_params.SUPPORTED_FAMILIES, *m.des_params.ROAD_FAMILIES,
                                          *m.des_params.ACCESS_FAMILIES, *m.des_params.PIT_FAMILIES, *m.des_params.PIT_SECTOR_FAMILIES, *m.des_params.ROSE_FAMILIES, *m.des_params.PITRAMP_FAMILIES, *m.des_params.DUMP_FAMILIES, *m.des_params.DUMP_PERIOD_FAMILIES, *m.des_params.ROAD_PROFILE_FAMILIES)))
        bare = {name: {key: item for key, item in found.items() if not key.startswith(OURS)}
                for name, found in enabled.items()}
        others: list[tuple[str, str, Any]] = []
        self.addCleanup(lambda: self.forget_others(others)())
        declaring = _module("gis.masks.declaring")
        core_prov = _module("bl.ops.core_provenance")
        checks, afters = core_prov._PARAMETER_CHECKS, core_prov._PARAMETER_AFTERS  # noqa: SLF001
        after_recompute = core_prov._RECOMPUTE_AFTERS  # noqa: SLF001
        self.assertIs(declaring.current(), m.des_ops.DECLARATION_HOOK)  # el gancho de la declaración (T38)
        adjusts, road_prefix = core_prov._PARAMETER_ADJUSTS, m.des_ops.ROAD_PARAMETER_PREFIX  # noqa: SLF001
        self.assertIs(checks.get(m.des_ops.PARAMETER_PREFIX), m.des_ops._check_entity_parameter)  # noqa: SLF001  (T39)
        self.assertIs(afters.get(m.des_ops.PARAMETER_PREFIX), m.des_ops._after_entity_parameter)  # noqa: SLF001  (T43)
        self.assertIs(adjusts.get(road_prefix), m.des_ops._adjust_entity_parameter)  # noqa: SLF001  (017, T29c: la cota que da la persona)
        for prefix in m.des_ops.PARAMETER_PREFIXES:  # los de cada tipo de entidad, también los de la pista y la accesibilidad (017)
            self.assertIs(checks.get(prefix), m.des_ops._check_entity_parameter, prefix)  # noqa: SLF001
        for prefix in m.des_ops.PIT_VALUE_PARAMETER_PREFIXES:  # la roseta y la rampa, con las reglas de crearlas y con el ámbito proyecto (018, T41; F-1)
            self.assertIs(checks.get(prefix), m.des_ops._check_pit_value_parameter, prefix)  # noqa: SLF001
            self.assertIn(prefix, core_prov._PROJECT_SCOPE_CHECKS, prefix)  # noqa: SLF001
        self.assertIn(m.des_ops._layers_after_recompute, after_recompute)  # noqa: SLF001  (T43)
        for _ in range(2):
            m.des_ops.unregister()
            self.assertSameRegistries(m.registries(), bare)
            self.assertIsNone(declaring.current())
            self.assertNotIn(m.des_ops.PARAMETER_PREFIX, checks, "desregistrar quita la comprobación de «Cambiar…» (T39)")
            self.assertNotIn(m.des_ops.PARAMETER_PREFIX, afters, "…y lo que sigue a cambiarlo (T43)")
            self.assertNotIn(road_prefix, adjusts, "…y el ajuste de la cota de una pista (017, T29c; T32)")
            for prefix in m.des_ops.PARAMETER_PREFIXES:
                self.assertNotIn(prefix, checks, prefix)
                self.assertNotIn(prefix, afters, prefix)
            for prefix in m.des_ops.PIT_VALUE_PARAMETER_PREFIXES:
                self.assertNotIn(prefix, checks, prefix)
                self.assertNotIn(prefix, core_prov._PROJECT_SCOPE_CHECKS, prefix)  # noqa: SLF001
            self.assertNotIn(m.des_ops._layers_after_recompute, after_recompute,  # noqa: SLF001
                             "…y lo que sigue a «Recalcular lo obsoleto» (T43)")
        for _ in range(2):
            m.des_ops.register()
            self.assertSameRegistries(m.registries(), enabled)
            self.assertIs(declaring.current(), m.des_ops.DECLARATION_HOOK)
            self.assertIs(checks.get(m.des_ops.PARAMETER_PREFIX), m.des_ops._check_entity_parameter)  # noqa: SLF001
            self.assertIs(afters.get(m.des_ops.PARAMETER_PREFIX), m.des_ops._after_entity_parameter)  # noqa: SLF001
            self.assertIs(adjusts.get(road_prefix), m.des_ops._adjust_entity_parameter)  # noqa: SLF001
            self.assertEqual(after_recompute.count(m.des_ops._layers_after_recompute), 1)  # noqa: SLF001
            for prefix in m.des_ops.PARAMETER_PREFIXES:
                self.assertIs(checks.get(prefix), m.des_ops._check_entity_parameter, prefix)  # noqa: SLF001
            for prefix in m.des_ops.PIT_VALUE_PARAMETER_PREFIXES:
                self.assertIs(checks.get(prefix), m.des_ops._check_pit_value_parameter, prefix)  # noqa: SLF001

        m.des_ops.unregister()
        others.extend(self.register_others())
        before = m.registries()
        m.des_ops.register()
        after = m.registries()
        self.assertEqual(m.ours(), ours)
        for name, key, item in others:
            with self.subTest(de_otro=f"{name}: {key}"):
                self.assertIs(after[name][key], item)
        m.des_ops.unregister()
        self.assertSameRegistries(m.registries(), before)

    def test_b_operation_types_follow_the_contract_of_008(self) -> None:
        """RF-013-17, RF-013-31, RF-008-26, RF-009-05, RF-009-11, RF-015-02 (contrato de ADR-0025;
        plan §5.2.3, D-26, D-30; los tres tipos de la 015, de la versión, repetibles y
        reproducibles, con la orden «Plataforma» aún sin entregar, T04): los tipos de ``des``,
        versión 1.0, sin grupo; los dos de la
        envolvente y el escalonado, de la versión, repetibles, con el recálculo de
        ``bl/ops/des.py``, la reproducción de ``design.reproduce`` (al usarla) y la tolerancia de
        sus cifras (10⁻⁹), y la edición de los perfiles, del proyecto y sin repetición. Lo
        registrado son las declaraciones del módulo, construidas una vez; sus cifras, las de
        ``design.provenance``; los textos de todo ello, en español. Las cuatro órdenes de
        Diseño y las dos internas de sus ventanas son clases reales (no provisionales) de la
        entrada «013», que entrega sus comandos (RF-013-33, D-31)."""
        m = self.m
        des_ops = m.des_ops
        declared = m.provenance
        session = _module("bl.ops.core_provenance")
        # La reproducción de design.reproduce, sustituida: se importa al usarla (y arrastra la
        # cadena de versiones y de máscaras, que esta prueba no necesita).
        reproduce = SimpleNamespace(**{name: None for name in set(REPRODUCED.values())})
        self.enterContext(mock.patch.dict(sys.modules,
                                          {f"{module_name()}.design.reproduce": reproduce}))
        self.enterContext(mock.patch.object(_module("design"), "reproduce", reproduce,
                                            create=True))
        found = {op_type: defn for op_type, defn in m.contract.OPERATIONS.items()
                 if defn.module == "des"}
        self.assertEqual(sorted(found), sorted((*VERSION_TYPES, PROFILES_TYPE, *QUARRY_TYPES,
                                                *ENTITY_TYPES, *SUPPORTED_TYPES, *ROAD_TYPES, *PIT_TYPES, *PIT_PROJECT_TYPES, ROAD_PROFILES_TYPE, *DUMP_TYPES, *CONTOUR_TYPES)))
        self.assertEqual(sorted(des_ops.RECOMPUTE), sorted(declared.REPRODUCIBLE))
        self.assertEqual(sorted(des_ops.REPRODUCE), sorted(declared.REPRODUCIBLE))
        self.assertEqual(sorted(des_ops.QUARRY_RECOMPUTE), sorted(QUARRY_TYPES))
        self.assertEqual(sorted(des_ops.QUARRY_REPRODUCE), sorted(QUARRY_TYPES[:4]))
        self.assertEqual(sorted(des_ops.ENTITY_RECOMPUTE), sorted(ENTITY_TYPES))
        self.assertEqual(sorted(des_ops.ENTITY_REPRODUCE), sorted(ENTITY_TYPES[:2]))
        self.assertEqual(sorted(des_ops.SUPPORTED_RECOMPUTE), sorted(SUPPORTED_TYPES))  # los cinco de la 016 (T03, T04)
        self.assertEqual(sorted(des_ops.SUPPORTED_REPRODUCE), sorted(SUPPORTED_TYPES))
        self.assertEqual(sorted(des_ops.ROAD_RECOMPUTE), sorted(ROAD_TYPES))  # los cuatro de la 017 (T03 y T26)
        self.assertEqual(sorted(des_ops.ROAD_REPRODUCE), sorted(ROAD_TYPES[:3]))  # la capa de ejes no se reproduce
        self.assertEqual(sorted(des_ops.PIT_RECOMPUTE), sorted(PIT_TYPES))  # la corta de la 018 (T02)
        self.assertEqual(sorted(des_ops.PIT_REPRODUCE), ["des.pit", "des.pit_expand"])
        self.assertEqual(sorted(des_ops.DUMP_RECOMPUTE), sorted(DUMP_TYPES))  # el destino y su estado, de la 031 (T02)
        self.assertEqual(sorted(des_ops.DUMP_REPRODUCE), sorted(DUMP_TYPES[:2]))  # las capas de los destinos no se reproducen (T50)
        self.assertEqual(sorted(des_ops.CONTOUR_RECOMPUTE), ["des.design_contours"])  # las curvas de diseño (028, T15): relanza su trabajo
        self.assertEqual(sorted(des_ops.BREAKLINE_RECOMPUTE), ["des.breaklines"])  # las líneas de rotura (028, T18): relanza su trabajo
        recomputed = {**des_ops.RECOMPUTE, **des_ops.QUARRY_RECOMPUTE, **des_ops.ENTITY_RECOMPUTE,
                      **des_ops.SUPPORTED_RECOMPUTE, **des_ops.ROAD_RECOMPUTE, **des_ops.PIT_RECOMPUTE, **des_ops.DUMP_RECOMPUTE, **des_ops.CONTOUR_RECOMPUTE,
                      **des_ops.BREAKLINE_RECOMPUTE}
        reproduced = {**des_ops.REPRODUCE, **des_ops.QUARRY_REPRODUCE, **des_ops.ENTITY_REPRODUCE,
                      **des_ops.SUPPORTED_REPRODUCE, **des_ops.ROAD_REPRODUCE, **des_ops.PIT_REPRODUCE, **des_ops.DUMP_REPRODUCE}
        self.assertEqual(sorted(defn.op_type for defn in des_ops.OPERATION_DEFS),
                         sorted(found))
        for defn in des_ops.OPERATION_DEFS:
            op_type = defn.op_type
            with self.subTest(operación=op_type):
                self.assertIs(found[op_type], defn)
                repeats = op_type in (*VERSION_TYPES, *QUARRY_TYPES, *ENTITY_TYPES, *SUPPORTED_TYPES, *ROAD_TYPES, *PIT_TYPES, *DUMP_TYPES, *CONTOUR_TYPES)
                self.assertEqual((defn.version, defn.group, defn.repeatable),
                                 ("1.0", None, repeats))
                is_version = repeats and op_type not in PROJECT_TYPES_016  # la detección del proyecto es de proyecto (T04)
                self.assertEqual(defn.scope, "version" if is_version else "project")
                self.assertEqual(session.requires_version(op_type), is_version)
                self.assertTrue(defn.commands)  # los de la 031 también (T28: «Estado de los destinos…» entra en el catálogo)
                for idname in defn.commands:
                    self.assertIn(idname, self.cat.commands)
                self.assertIs(defn.recompute, recomputed.get(op_type))
                self.assertIs(defn.reproduce, reproduced.get(op_type))
                self.assertEqual(callable(defn.recompute), repeats)
                self.assertEqual(callable(defn.reproduce), op_type in REPRODUCED)
                self.assertEqual(defn.figure_tolerance,
                                 declared.FIGURE_TOLERANCE if op_type in REPRODUCED else None)
                if op_type in REPRODUCED:  # la de design.reproduce, al usarla
                    with mock.patch.object(reproduce, REPRODUCED[op_type],
                                           return_value="pasos") as function:
                        self.assertEqual(defn.reproduce("petición"), "pasos")
                    function.assert_called_once_with("petición")
        self.assertEqual({op_type: defn.commands[0] for op_type, defn in found.items()
                          if op_type in SUPPORTED_TYPES}, COMMANDS_016)
        self.assertEqual({op_type: defn.commands[0] for op_type, defn in found.items()
                          if op_type in (*ROAD_TYPES, ROAD_PROFILES_TYPE)}, COMMANDS_017)
        for figure in (*declared.FIGURES, *declared.QUARRY_FIGURES, *declared.ENTITY_FIGURES,
                       *declared.SUPPORTED_FIGURES, *declared.ROAD_FIGURES, *declared.ACCESS_FIGURES, *declared.PIT_FIGURES, *declared.PIT_GUIDE_FIGURES):
            self.assertIs(m.contract.FIGURES[figure.key], figure)
        for definition in (*m.des_params.DEFINITIONS, *m.des_params.QUARRY_DEFINITIONS, *m.des_params.CONTOUR_DEFINITIONS,
                           *m.des_params.BREAKLINE_DEFINITIONS):
            self.assertIs(m.params.DEFINITIONS[definition.key], definition)
        for family in (*m.des_params.FAMILIES, *m.des_params.ENTITY_FAMILIES, *m.des_params.SUPPORTED_FAMILIES,
                       *m.des_params.ROAD_FAMILIES, *m.des_params.ACCESS_FAMILIES, *m.des_params.PIT_FAMILIES, *m.des_params.PIT_SECTOR_FAMILIES, *m.des_params.ROSE_FAMILIES, *m.des_params.PITRAMP_FAMILIES, *m.des_params.DUMP_FAMILIES, *m.des_params.DUMP_PERIOD_FAMILIES, *m.des_params.ROAD_PROFILE_FAMILIES):
            self.assertIs(m.params.FAMILIES[family.pattern], family)
        msgids = {defn.label_msgid for defn in des_ops.OPERATION_DEFS}
        msgids |= {setting.label_msgid for defn in des_ops.OPERATION_DEFS
                   for setting in defn.settings}
        msgids |= {label for defn in des_ops.OPERATION_DEFS for setting in defn.settings
                   for _value, label in setting.choices or ()}
        msgids |= {figure.label_msgid for figure in (*declared.FIGURES, *declared.QUARRY_FIGURES,
                                                     *declared.ENTITY_FIGURES, *declared.SUPPORTED_FIGURES,
                                                     *declared.ROAD_FIGURES, *declared.ACCESS_FIGURES, *declared.PIT_FIGURES, *declared.PIT_GUIDE_FIGURES)}
        msgids |= {defn.label_msgid for defn in (*m.des_params.DEFINITIONS,
                                                 *m.des_params.QUARRY_DEFINITIONS, *m.des_params.CONTOUR_DEFINITIONS,
                                                 *m.des_params.BREAKLINE_DEFINITIONS)}
        msgids |= {family.template.label_msgid
                   for family in (*m.des_params.FAMILIES, *m.des_params.ENTITY_FAMILIES,
                                  *m.des_params.SUPPORTED_FAMILIES, *m.des_params.ROAD_FAMILIES,
                                  *m.des_params.ACCESS_FAMILIES, *m.des_params.PIT_FAMILIES, *m.des_params.PIT_SECTOR_FAMILIES, *m.des_params.ROSE_FAMILIES, *m.des_params.PITRAMP_FAMILIES, *m.des_params.DUMP_FAMILIES, *m.des_params.DUMP_PERIOD_FAMILIES, *m.des_params.ROAD_PROFILE_FAMILIES)}
        self.assertNotIn(None, msgids)
        self.assertEqual(m.i18n.untranslated(msgids), [])
        catalog = _module("design.messages").CATALOG_ES  # los mensajes con código, instalados
        self.assertEqual(m.i18n.untranslated(sorted(catalog)), [])
        self.assertEqual({msgid: m.i18n.translate("es", msgid) for msgid in catalog}, dict(catalog))
        self.assertEqual(m.i18n.untranslated([STATUS_MSGID]), [])
        self.assertEqual(m.i18n.untranslated([PREVIEW_NAME, PREVIEW_ABOUT]), [])

        launched: dict[str, list[str]] = {}  # «Envolventes y escalonado…» lanza dos (D-30)
        for defn in des_ops.OPERATION_DEFS:
            for idname in defn.commands:
                launched.setdefault(idname, []).append(defn.op_type)
        self.assertEqual(sorted(launched), sorted({"geoblender.des_compute_envelope",
                                                   "geoblender.des_edit_bench_profiles",
                                                   PLATFORM_COMMAND, *COMMANDS_014,
                                                   *COMMANDS_016.values(), *COMMANDS_017.values(), "geoblender.des_create_pit", "geoblender.des_expand_bench",
                                               "geoblender.des_pit_skyline", "geoblender.des_edit_pit_rose", "geoblender.des_edit_pit_ramp",
                                                   *DUMP_REAL, GUIDE_SAVE, CONTOUR_COMMAND}))  # las provisionales de la corta (018, T02 y T03), las del destino (031, T28) y la que guarda la guía dibujada (032, T17)
        self.assertEqual(launched["geoblender.des_compute_envelope"], list(VERSION_TYPES))
        self.assertEqual(launched[PLATFORM_COMMAND], list(ENTITY_TYPES))  # RF-015-02 (T04)
        by_command: dict[str, list[str]] = {}
        for op_type, idname in COMMANDS_016.items():  # una orden por tipo de la 016 (T03); sus clases, la T35
            by_command.setdefault(idname, []).append(op_type)
        for idname, op_types in by_command.items():  # la de la detección lanza sus dos tipos, uno por ámbito (T04, D-15)
            self.assertEqual(launched[idname], op_types)
        platform = self.cat.commands[PLATFORM_COMMAND]  # de la entrada 015, entregada (T31)
        self.assertEqual((platform.entry, platform.module), (ENTRY_015, "des"))
        self.assertTrue(self.cat.entries[ENTRY_015].delivered)
        platform_class = m.commands.registered_class(PLATFORM_COMMAND)  # T15: su clase real
        self.assertIn(platform_class, des_ops.classes)
        self.assertFalse(m.commands.is_provisional(platform_class))
        self.assertTrue(m.commands.is_available(PLATFORM_COMMAND))  # la entrada la entrega la T31
        self.assertNotIn("geoblender.des_draw_platform", self.cat.commands)  # la clave marcador, sustituida
        by_road_command: dict[str, list[str]] = {}
        for op_type, idname in COMMANDS_017.items():  # una orden por tipo de la 017 (T03); «Pista…» lanza también la capa de ejes de pistas (T26, como «Plataforma…» la de entidades)
            by_road_command.setdefault(idname, []).append(op_type)
        self.assertEqual({idname: launched[idname] for idname in COMMANDS_017.values()}, by_road_command)
        for idname in sorted(set(launched) - COMMANDS_014 - {PLATFORM_COMMAND} - set(COMMANDS_016.values())
                             - set(COMMANDS_017.values()) - PIT_PROVISIONAL - PIT_REAL - DUMP_REAL - {GUIDE_SAVE, CONTOUR_COMMAND}):  # las provisionales de la corta (018, T02 y T03), las del destino (031, T28) y la de la 032
            with self.subTest(orden=idname):
                self.assertIn(idname, DELIVERED)
        self.assertEqual(sorted(launched[CONTOUR_COMMAND]), sorted(CONTOUR_TYPES))  # las curvas y las roturas del diseño (028, T15 y T18); la orden, provisional hasta la T23
        self.assertEqual(launched[GUIDE_SAVE], ["des.draw_pit_guide"])  # la guía dibujada en la vista (032, T17): una interna de la entrada 032
        self.assertEqual((self.cat.commands[GUIDE_SAVE].entry, self.cat.commands[GUIDE_SAVE].kind), ("032", "internal"))
        entry_014 = self.cat.entries[ENTRY_014]  # la T58 la entrega, antes del H3
        self.assertEqual((entry_014.title, entry_014.title_es, entry_014.delivered),
                         (*ENTRY_014_TITLE, True))
        for idname in sorted(COMMANDS_014):
            with self.subTest(orden=idname):
                self.assertEqual(len(launched[idname]), 1)
                self.assertEqual(self.cat.commands[idname].entry, ENTRY_014)
                cls = m.commands.registered_class(idname)
                self.assertIn(cls, des_ops.classes)
                self.assertFalse(m.commands.is_provisional(cls))
                self.assertFalse(m.commands.is_undelivered(cls))
                self.assertTrue(m.commands.is_available(idname))  # ya no «Disponible en 014»
        entry = self.cat.entries[ENTRY]
        self.assertEqual((entry.title, entry.title_es, entry.delivered), (*ENTRY_TITLE, True))
        for idname in sorted(DELIVERED | INTERNAL):
            with self.subTest(orden=idname):
                cls = m.commands.registered_class(idname)
                self.assertIn(cls, des_ops.classes)
                self.assertFalse(m.commands.is_provisional(cls))
                self.assertFalse(m.commands.is_undelivered(cls))
                self.assertEqual(self.cat.commands[idname].entry, ENTRY)
                self.assertTrue(m.commands.is_available(idname))  # ya no «Disponible en R-33»
        self.assertTrue(m.commands.is_available("GEOBLENDER_MT_des_context_design"))

    def test_c_recompute_goes_through_the_queue_of_des(self) -> None:
        """D-19, RF-013-17, RF-008-24, RF-008-26 (plan §5.3.2): el recálculo de una envolvente o
        de un escalonado empieza la operación nueva con ``design.store.recompute_run`` y deja
        sus pasos en la cola de ``des`` (``des_tick``: un paso por llamada, con su avance en la
        barra de estado); unos pasos que fallan dejan «fallida» la operación y sigue la
        siguiente; desregistrar cierra lo que espera como Esc (la operación, cancelada, sin dar
        ni un paso)."""
        m = self.m
        des_ops = m.des_ops
        progress = _module("core.project.model").Progress
        log: list[str] = []
        failed: list[tuple[str, str]] = []
        cancelled: list[str] = []

        def handle(uid: str, name: str, op_type: str) -> Any:
            return SimpleNamespace(
                uid=uid, op_type=op_type, settings={"name": name},
                fail=lambda reason: failed.append((uid, reason)), cancel=cancelled.append)

        def steps(name: str, *, fail: bool = False) -> Iterator[Any]:
            try:
                log.append(f"{name} 1")
                yield progress("envelope", 1, 2, "…")
                if fail:
                    raise RuntimeError("fallo inyectado")
                log.append(f"{name} 2")
                yield progress("store", 2, 2, "…", SimpleNamespace(handle=None))
            finally:
                log.append(f"{name} cerrado")

        made = {"Fallo": (handle("op-1", "Fallo", "des.envelope"), steps("a", fail=True)),
                "Octubre": (handle("op-2", "Octubre", "des.stepped_design"), steps("b"))}
        calls: list[str] = []

        def recompute_run(request: Any) -> Any:
            calls.append(request.op_type)
            return made[request.name]

        store = SimpleNamespace(recompute_run=recompute_run)
        self.enterContext(mock.patch.dict(sys.modules, {f"{module_name()}.design.store": store}))
        self.enterContext(mock.patch.object(_module("design"), "store", store, create=True))
        self.addCleanup(des_ops.register)
        self.addCleanup(des_ops.unregister)
        with mock.patch.object(m.queue, "status_text") as status:
            first = des_ops.recompute_envelope(SimpleNamespace(op_type="des.envelope",
                                                               name="Fallo"))
            second = des_ops.recompute_design(SimpleNamespace(op_type="des.stepped_design",
                                                              name="Octubre"))
            self.assertEqual((first.uid, second.uid), ("op-1", "op-2"))
            self.assertEqual(calls, ["des.envelope", "des.stepped_design"])
            self.assertTrue(bpy.app.timers.is_registered(des_ops.des_tick))
            self.assertEqual(des_ops.pending_runs(), ["op-1", "op-2"])
            with self.assertLogs("geoblender.bl.ops", "ERROR"):
                while des_ops.des_tick() is not None:
                    pass
            self.assertEqual(log, ["a 1", "a cerrado", "b 1", "b 2", "b cerrado"])
            self.assertEqual([uid for uid, _reason in failed], ["op-1"])
            self.assertIn("RuntimeError: fallo inyectado", failed[0][1])
            shown = [call.args[0] for call in status.call_args_list]
            self.assertIn(STATUS.format(name="Octubre", percent=50), shown)
            self.assertIsNone(shown[-1])
            self.assertEqual(des_ops.pending_runs(), [])
            log.clear()
            made["Noviembre"] = (handle("op-3", "Noviembre", "des.envelope"), steps("c"))
            des_ops.recompute_envelope(SimpleNamespace(op_type="des.envelope", name="Noviembre"))
            des_ops.des_tick()
            made["Diciembre"] = (handle("op-4", "Diciembre", "des.envelope"), steps("d"))
            des_ops.recompute_envelope(SimpleNamespace(op_type="des.envelope", name="Diciembre"))
            des_ops.unregister()
        self.assertEqual(log, ["c 1", "c cerrado"])  # la empezada la cancelan sus pasos
        self.assertEqual(cancelled, [DROPPED])  # la que no empezó queda cancelada
        self.assertEqual([uid for uid, _reason in failed], ["op-1"])
        self.assertEqual(des_ops.pending_runs(), [])
        self.assertFalse(bpy.app.timers.is_registered(des_ops.des_tick))

    def test_d_commands_are_available_with_a_writable_project_and_an_editable_version(
            self) -> None:
        """RF-013-33: las órdenes de Diseño que escriben (``DesignCommandAware``) están activas con
        un proyecto en escritura y la versión activa editable o sin versión activa (la orden que
        calcula la pide al lanzarla); y desactivadas, con su motivo en el idioma de Geoblender,
        sin proyecto («Abra un proyecto»), en solo lectura («Proyecto en solo lectura: …») o con
        la versión activa SUPERADO («V02 está en estado SUPERADO: …»), que también dice su
        descripción. RF-014-29 (T58): las cinco órdenes de la 014, entregada, se lanzan desde sus
        menús (Diseño ▸ Cantera y Restauración ▸ Superficie final) igual que las de la 013:
        habilitadas y con su ``poll`` con V01 activa; desactivadas con V02 SUPERADO; sin
        proyecto, su ``poll`` no las deja lanzar."""
        des_ops = self.m.des_ops
        messages: list[str] = []
        ordered = [idname for idnames in MENUS_014.values() for idname in idnames]

        class Base:
            """Lo que da ``ProvenanceAwareOperator`` a la descripción de una orden."""

            @classmethod
            def description(cls, context: Any, properties: Any) -> str:
                return "Una orden de prueba"

        class Probe(des_ops.DesignCommandAware, Base):
            """Una orden de prueba."""

            @classmethod
            def poll_message_set(cls, text: str) -> None:
                messages.append(text)

        def poll() -> bool:
            messages.clear()
            return bool(Probe.poll(bpy.context))

        project, v01, v02 = self.project()
        self.assertEqual(des_ops.design_unavailable(), "Abra un proyecto")
        self.assertFalse(poll())
        self.assertEqual(messages, ["Abra un proyecto"])
        self.assertEqual({poll_014 for _drawn, poll_014 in self.commands_014().values()}, {False})
        self.attach(project)
        self.set_active(None)  # sin versión activa: sigue disponible, la orden la pide
        self.assertIsNone(des_ops.design_unavailable())
        self.assertTrue(poll())
        self.assertEqual(messages, [])
        self.set_active(v01)
        self.addCleanup(self.set_active, None)
        self.assertTrue(poll())
        self.assertEqual(Probe.description(bpy.context, SimpleNamespace()), "Una orden de prueba")
        self.assertEqual(self.commands_014(), dict.fromkeys(ordered, (True, True)))

        ps = _module("bl.scene.project_session")
        provenance = _module("bl.ops.core_provenance")
        with mock.patch.object(provenance.SESSION, "_project", None):
            self.assertFalse(poll())
            self.assertEqual(messages, ["Abra un proyecto"])
        with mock.patch.object(project, "_status", project.status):
            project.set_read_only(_module("core.project").ReadOnlyCode.REQUESTED, "prueba")
            reason = des_ops.design_unavailable()
            self.assertTrue(reason.startswith("Proyecto en solo lectura: "), reason)
            self.assertFalse(poll())
            self.assertEqual(messages, [reason])
        self.assertTrue(poll())

        with project.write_transaction() as conn:  # V02 VIGENTE y después SUPERADO
            conn.execute("UPDATE gb_version SET status = 'VIGENTE' WHERE uid = ?", (v02.uid,))
            conn.execute("UPDATE gb_version SET status = 'SUPERADO', reason_closed = ? "
                         "WHERE uid = ?", (REASON, v02.uid))
        self.set_active(v02)
        self.assertEqual(des_ops.design_unavailable(), NOT_EDITABLE)
        self.assertFalse(poll())
        self.assertEqual(messages, [NOT_EDITABLE])
        self.assertEqual(Probe.description(bpy.context, SimpleNamespace()),
                         f"Una orden de prueba\n{NOT_EDITABLE}")
        self.assertEqual(self.commands_014(), dict.fromkeys(ordered, (False, False)))
        self.set_active(v01)
        self.assertTrue(poll())
        self.assertIsNotNone(ps.current())

    def test_e_the_open_calculation_is_discarded_with_the_project_and_with_geoblender(
            self) -> None:
        """RF-013-31, D-14 (plan §5.3.2; T17): el cálculo abierto —hecho y sin registrar, con sus
        rejillas en temporales— es de la sesión: uno nuevo descarta el anterior; ya creado o
        descartado, deja de estar abierto; al cambiar de proyecto (cerrarlo o abrir otro) se
        descarta, y al desactivar Geoblender también. No deja temporales."""
        m = self.m
        des_ops = m.des_ops
        ps = _module("bl.scene.project_session")
        self.assertIn(des_ops.project_changed, ps.listeners())
        self.assertIsNone(des_ops.calculation())
        first, second = FakeCalculation(), FakeCalculation()
        des_ops.hold_calculation(first)
        self.assertIs(des_ops.calculation(), first)
        des_ops.hold_calculation(second)
        self.assertEqual((first.discarded, second.discarded), (1, 0))
        self.assertIs(des_ops.calculation(), second)
        second.open = False  # «Crear» la registró: ya no hay nada que descartar
        self.assertIsNone(des_ops.calculation())
        self.assertEqual(second.discarded, 0)

        project, _v01, _v02 = self.project()
        third = FakeCalculation()
        des_ops.hold_calculation(third)
        self.attach(project)  # otro proyecto: lo abierto era del anterior
        self.assertEqual(third.discarded, 1)
        self.assertIsNone(des_ops.calculation())
        fourth = FakeCalculation()
        des_ops.hold_calculation(fourth)
        ps.close()
        self.assertEqual(fourth.discarded, 1)
        self.assertIsNone(des_ops.calculation())

        fifth = FakeCalculation()
        des_ops.hold_calculation(fifth)
        des_ops.unregister()
        self.addCleanup(des_ops.register)
        self.assertEqual(fifth.discarded, 1)
        self.assertNotIn(des_ops.project_changed, ps.listeners())
        self.assertIsNone(des_ops.calculation())

    def test_z_disable_leaves_nothing_of_the_design(self) -> None:
        """Principio 8, RF-013-33 (``geoblender/AGENTS.md``, Registro; plan §2.1): habilitada, la
        013 tiene sus declaraciones en ``core``, ``WindowManager.geoblender_design`` (un puntero a
        su grupo) y ``geoblender_design_preview`` (un booleano que no se guarda, ``SKIP_SAVE``, y
        empieza apagado); deshabilitarla, con unos pasos esperando en su cola sin haber empezado
        y un cálculo abierto, deja su operación cancelada (no «en curso») sin dar ningún paso, el
        cálculo descartado y no deja ninguna clase, propiedad, temporizador, parámetro, familia,
        operación ni cifra de la 013 (ni, de la 015, el cargador de la tabla de la entidad, la barra N
        «Entidad» y las líneas más de «Elemento activo» de su tipo: T28, RF-015-25), y la huella entera
        de Blender (clases, propiedades, manejadores, temporizadores, traducciones…) vuelve a la del
        principio de la sesión."""
        m = self.m
        props = _module("bl.props.des")
        self.assertTrue(all(cls.is_registered for cls in props.classes))
        rna = bpy.types.WindowManager.bl_rna.properties[WM_PROPERTY]
        self.assertEqual((rna.type, rna.fixed_type.identifier), ("POINTER", GROUP))
        self.assertIsInstance(getattr(bpy.context.window_manager, WM_PROPERTY),
                              props.GEOBLENDER_PG_des_panels)
        # Lo de la 015 en la vista (T28; RF-015-25): el cargador de la tabla de la entidad, el panel de la barra N «Entidad»
        # y las líneas más de «Elemento activo» del tipo ``DESIGN_ENTITY``.
        views, view_panels = _module("bl.scene.views"), _module("bl.ui.view_panels")
        self.assertEqual(views.loader_for("des_epr_carga").kind, "DESIGN_ENTITY")
        self.assertTrue(getattr(bpy.types, ENTITY_PANEL).is_registered)
        self.assertIn("DESIGN_ENTITY", view_panels._OBJECT_LINES)  # noqa: SLF001
        preview = bpy.types.WindowManager.bl_rna.properties[PREVIEW_PROPERTY]
        self.assertEqual(preview.type, "BOOLEAN")
        self.assertTrue(preview.is_skip_save)
        self.assertIs(getattr(bpy.context.window_manager, PREVIEW_PROPERTY), False)
        self.assertEqual({name: len(keys) for name, keys in m.ours().items()}, COUNTS)
        # Lo de la 017 (T29 a T31c; T32: registrar y desregistrar simétricos): las órdenes del perfil, de la pista y de la accesibilidad, la lista y la ventana de los perfiles de pista, su grupo de propiedades
        # y las de la vista (la lista, el elegido y el último resultado), el cargador de lo alcanzable, el ajuste de las cotas de una pista y la propiedad que anota los datos compañeros de un objeto.
        design_group = bpy.types.WindowManager.bl_rna.properties[WM_PROPERTY].fixed_type.properties
        object_property = _module("bl.props.core").OBJECT_PROPERTY
        classes_017 = {found.__name__: found for module in ("bl.ops.des", "bl.props.des", "bl.ui.des_panels") for found in _module(module).classes if found.__name__ in (*CLASSES_017, *CLASSES_017_UI)}
        self.assertEqual(sorted(classes_017), sorted((*CLASSES_017, *CLASSES_017_UI)), "las clases de la 017 (T29 a T31c), en las listas de sus módulos")
        for found, cls in classes_017.items():
            self.assertTrue(cls.is_registered, found)
        self.assertTrue({"road_profiles", "road_profile_index", "road_profile_report"} <= set(design_group.keys()))
        object_group = bpy.types.Object.bl_rna.properties[object_property].fixed_type.properties
        self.assertIn("companions", object_group.keys(), "el objeto anota sus datos compañeros (T31c)")
        self.assertIsNotNone(views.loader_for("des_acc_pozo_1"), "lo alcanzable de una accesibilidad tiene su cargador (T31)")
        self.assertIn(_module("bl.ops.des").ROAD_PARAMETER_PREFIX, _module("bl.ops.core_provenance")._PARAMETER_ADJUSTS)  # noqa: SLF001
        self.assertTrue(set(CLASSES_017) <= {cls.__name__ for cls in m.des_ops.classes}, "las clases de las tres órdenes, en las de ``bl/ops/des.py``")
        closed: list[str] = []
        cancelled: list[str] = []

        def steps() -> Iterator[Any]:
            try:
                yield _module("core.project.model").Progress("envelope", 1, 2, "…")
            finally:
                closed.append("cerrado")

        waiting = SimpleNamespace(uid="op-9", op_type="des.envelope", settings={"name": "X"},
                                  fail=lambda reason: None, cancel=cancelled.append)
        m.des_ops.queue_steps(waiting, steps())
        self.assertTrue(bpy.app.timers.is_registered(m.des_ops.des_tick))
        held = FakeCalculation()
        m.des_ops.hold_calculation(held)

        declaring = _module("gis.masks.declaring")
        core_prov = _module("bl.ops.core_provenance")
        checks, afters = core_prov._PARAMETER_CHECKS, core_prov._PARAMETER_AFTERS  # noqa: SLF001
        after_recompute, layers = core_prov._RECOMPUTE_AFTERS, m.des_ops._layers_after_recompute  # noqa: SLF001
        prefix = m.des_ops.PARAMETER_PREFIX
        self.assertIs(declaring.current(), m.des_ops.DECLARATION_HOOK)
        self.assertIn(prefix, checks)
        self.assertIn(prefix, afters)
        self.assertIn(layers, after_recompute)
        self.addCleanup(blender_ext.enable)  # las demás pruebas de la clase, habilitada
        blender_ext.disable()
        self.assertIsNone(declaring.current(), "deshabilitar quita el gancho de la declaración (T38)")
        self.assertNotIn(prefix, checks, "…y la comprobación de «Cambiar parámetro…» (T39)")
        self.assertNotIn(prefix, afters, "…y lo que sigue a cambiarlo (T43)")
        self.assertNotIn(layers, after_recompute, "…y lo que sigue a «Recalcular lo obsoleto» (T43)")
        self.assertEqual([cls.__name__ for cls in props.classes if cls.is_registered], [])
        self.assertEqual([name for name in dir(bpy.types)
                          if name.startswith("GEOBLENDER_") and "_des_" in name], [])
        self.assertFalse(hasattr(bpy.types.WindowManager, WM_PROPERTY))
        self.assertFalse(hasattr(bpy.types.WindowManager, PREVIEW_PROPERTY))
        self.assertIsNone(getattr(bpy.types, ENTITY_PANEL, None))
        self.assertEqual([found for found, cls in classes_017.items() if cls.is_registered or getattr(bpy.types, found, None) is not None], [], "las clases de la 017, quitadas (T32)")
        self.assertFalse(hasattr(bpy.types.Object, object_property), "…y la propiedad del objeto, con su ``companions`` (T31c)")
        self.assertIsNone(views.loader_for("des_acc_pozo_1"), "…y el cargador de lo alcanzable (T31)")
        self.assertNotIn(_module("bl.ops.des").ROAD_PARAMETER_PREFIX, _module("bl.ops.core_provenance")._PARAMETER_ADJUSTS)  # noqa: SLF001
        self.assertEqual(_module("bl.ui.des_panels").access_sections(), [], "…y las listas de la accesibilidad, vaciadas")
        self.assertIsNone(views.loader_for("des_epr_carga"))
        self.assertNotIn("DESIGN_ENTITY", view_panels._OBJECT_LINES)  # noqa: SLF001
        self.assertEqual(m.ours(), {name: [] for name in COUNTS})
        self.assertEqual(m.des_ops.pending_runs(), [])
        self.assertEqual(closed, [])  # nunca empezó: cerrarlo no da ningún paso
        self.assertEqual(cancelled, [DROPPED])
        self.assertEqual(held.discarded, 1)
        self.assertFalse(bpy.app.timers.is_registered(m.des_ops.des_tick))
        self.assertEqual(blender_ext.fingerprint_diff(blender_ext.session_baseline(),
                                                      blender_ext.state_fingerprint()), [])


if __name__ == "__main__":
    unittest.main()
