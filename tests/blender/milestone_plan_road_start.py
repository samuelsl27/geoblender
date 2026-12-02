# SPDX-License-Identifier: GPL-3.0-or-later
"""El MDT de cada avance, como superficie de partida de las entidades de diseño, desde el diálogo (spec 022, T67; HU-022-3; RF-022-17, RF-022-31; ADR-0034; UI-04, UI-08, UI-34; H3-N6; comprobación manual en la
T61).

La lista «Superficie de partida» de «Pista…» y de las demás entidades de la 015 a la 018 (``des_panels.platform_start_items``) **no ofrecía los MDT de los avances** (``res_mdt_<plan>_<periodo>``):
``reserves.surfaces.surface_choices`` no ofrece los datos de ``res`` (para no dar a la cubicación de la 011 sus propias rejillas de diferencias) y el diálogo usaba solo esa lista. Sin ella, una persona no podía grabar una
pista en el MDT de un avance desde el diálogo (solo por la API) y «Traer las pistas al avance siguiente…» no tenía qué traer.

Sobre el proyecto real (``blender -b``) de ``test_plan_advances_op`` (que esta clase **hereda sin repetir sus pruebas**: V01 activa, la partición ``av01``, la columna de materiales, las superficies y los planes
``pl01`` a ``pl04`` de dos periodos y dos frentes) con los avances de ``pl01`` creados, la capa de puntos de las pistas (del origen al destino de una pista llana, fuera de lo excavado) y el perfil de las pruebas
(**solo para pruebas**):

- (a) **la lista de partida de las entidades** ofrece el MDT de cada avance de la versión activa con el nombre de su periodo y su plan («MDT de «A1» de «Plan pl01»»), sin claves internas, en los dos idiomas, **después
  de las plataformas y de las superficies de siempre**, y sin las excavaciones; también la ofrecen las de apoyo; **sin avances creados** (otra versión) no sale ninguna;
- (b) **lo que ve la cubicación de la 011 no cambia**: ni ``reserves.surfaces.surface_choices`` ni su lista (``res_panels.surface_items``) ofrecen un MDT de avance; el diálogo de «Pista…» **no propone** un MDT por
  defecto cuando hay terreno;
- (c) **elegirlo y calcular una pista funciona**: con ``start = res_mdt_pl01_a1`` (el identificador de la lista) «Pista…» calcula y crea una pista real de la 017 que parte del MDT por su nombre y queda grabada en él;
  **y «Traer las pistas al avance siguiente…» la trae al MDT del avance siguiente**, que parte de ahí.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender import milestone_plan_h2 as h2
from tests.blender import test_plan_advances_op as advances_op
from tests.support import ui_strings as us
from tests.support.blender_ext import module_name
from tests.support.fake_layout import operator_self

ROAD = "geoblender.des_create_road"
CARRY = "geoblender.res_carry_roads"
POINTS = "gis_fea_h2_pistas"
ROUTE = {"mesh": "8", "level_step": "0,36", "max_cut_fill": "11", "lambda_weight": "0,8", "turn": "8", "margin": "48", "simplify": "8", "arrival_tol": "0,36"}
"""Los parámetros de la ruta de las pruebas tecleados como los teclea una persona (solo pruebas)."""
FIRST = "Pista del avance 1"


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class RoadStartOpTest(advances_op.AdvancesOpTest):
    """El proyecto de ``AdvancesOpTest`` (su ``setUpClass`` y sus ayudas; **sus pruebas no se repiten**) con los avances de ``pl01`` y lo mínimo de la pista, para toda la clase (en el orden de sus letras)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.write_layer(POINTS, "point", (h2.point_entity(100.0, 200.0), h2.point_entity(300.0, 200.0)), (("nombre", "TEXT"),), (("Origen rampa",), ("Destino rampa",)))
        for name, module in (("cmodel", "core.constraints.model"), ("cstore", "core.constraints.store"), ("cprov", "core.constraints.provenance"), ("access", "gis.masks.access")):
            setattr(cls, name, _module(module))
        for step in ("declare_constraints", "declare_sectors", "compile_masks"):  # lo que piden las máscaras de las pistas de la 017: el límite legal, el perímetro, los sectores y su compilación
            getattr(h2.PlanH2Test, step).__func__(cls)
        cls.set_active(cls.v01)
        profiles = _module("design.road_profiles")
        declared = profiles.ProfileDeclaration(h2.SOURCE, h2.PERSON, advances_op.REASON, version=cls.v01.code)
        profiles.edit_road_profiles(cls.project, (profiles.ProfileEdit(name="PISTA_PRINCIPAL", values=h2.ROAD_PROFILE_VALUES),), declared)

    # --- Ayudas ----------------------------------------------------------------------------------------------------

    @property
    def panels(self) -> Any:
        return _module("bl.ui.des_panels")

    def refresh(self) -> None:
        """Lo que hace «Pista…» al invocarse: las listas del proyecto y de la versión activa."""
        self.panels.refresh_choices(self.project)
        self.panels.refresh_platform_choices(self.project)
        self.panels.refresh_road_choices(self.project)

    def offered(self) -> dict[str, str]:
        """La lista de partida de las entidades (identificador → lo que dice)."""
        return {identifier: label for identifier, label, _about in self.panels.platform_start_items(None, None)}

    def road_form(self, **values: Any) -> dict[str, Any]:
        """Lo pedido en el diálogo para la pista «trazar» del origen al destino de ``POINTS``, a la cota de la superficie de partida (llana, a 1.100 m: 1.096,5 m de calzada) y con la ruta de referencia."""
        return {"name": FIRST, "mode": "TRACE", "layer": POINTS, "origin_point": "Origen rampa", "destination_point": "Destino rampa", "profile": "pista_principal",
                "start_level": "1096,5", "end_level": "1096,5", **ROUTE, "in_steps": False, **values}

    # --- a: la lista de partida ----------------------------------------------------------------------------------

    def test_a_the_start_list_of_the_entities_offers_the_mdt_of_each_advance_with_its_name(self) -> None:
        """RF-022-17, UI-04, UI-08, UI-34 (H3-N6): sin avances creados, la lista de partida no ofrece ningún MDT de avance; **con los de ``pl01`` creados, ofrece el de cada periodo con el nombre del periodo
        y del plan** («MDT de «A1» de «Plan pl01»»), en los dos idiomas, sin claves internas, después de las superficies de siempre (el terreno y la final) y **sin las excavaciones** ni lo de otra versión;
        también la de apoyo; y es la lista de las demás entidades (la misma que usa «Plataforma…»)."""
        self.refresh()
        before = self.offered()
        self.assertEqual([name for name in before if name.startswith("res_")], [], "sin avances creados no hay ningún MDT de avance")
        self.calculate("pl01")
        self.assertEqual(self.create(), {"FINISHED"})
        self.assertEqual(self.advance_codes(), ("pl01",))
        self.refresh()
        listed = self.offered()
        self.assertEqual([name for name in listed if name.startswith("res_")], ["res_mdt_pl01_a1", "res_mdt_pl01_a2"], "el MDT de cada periodo, sin la excavación")
        self.assertEqual([listed[name] for name in ("res_mdt_pl01_a1", "res_mdt_pl01_a2")], ["MDT de «A1» de «Plan pl01»", "MDT de «A2» de «Plan pl01»"])
        self.assertEqual({name: label for name, label in listed.items() if not name.startswith("res_")}, before, "lo de siempre no cambia")
        names = list(listed)
        self.assertEqual(names[-2:], ["res_mdt_pl01_a1", "res_mdt_pl01_a2"], "después de las superficies de siempre: lo que se propone por defecto no cambia")
        supports = {identifier for identifier, _label, _about in self.panels.platform_support_items(None, None)}
        self.assertLessEqual({"res_mdt_pl01_a1", "res_mdt_pl01_a2"}, supports, "también como apoyo")
        for label in (listed["res_mdt_pl01_a1"], listed["res_mdt_pl01_a2"]):
            self.assertEqual(us.violations(label), [], label)
            self.assertNotIn("res_mdt", label)
        self.i18n.set_language("en")
        self.refresh()
        self.assertEqual(self.offered()["res_mdt_pl01_a1"], "MDT of «A1» of «Plan pl01»")
        self.i18n.set_language("es")
        self.refresh()
        self.set_active(self.v02)
        try:
            self.refresh()
            self.assertEqual([name for name in self.offered() if name.startswith("res_")], [], "los avances son de una versión: en otra no hay MDT que ofrecer")
        finally:
            self.set_active(self.v01)
            self.refresh()

    # --- b: lo que ve la cubicación no cambia --------------------------------------------------------------------

    def test_b_the_cubication_does_not_see_the_mdt_of_the_advances_and_the_road_does_not_propose_one(self) -> None:
        """RF-022-17, RF-011-02 (la lista de la cubicación no cambia), H3-N6: ``reserves.surfaces.surface_choices`` y la lista de ``res_panels.surface_items`` **siguen sin ofrecer** el MDT ni la excavación de un
        avance (la 011 no cubica sus propias rejillas); y el diálogo de «Pista…» propone como partida un terreno, no el MDT de un avance, cuando lo hay."""
        offered = [choice.name for choice in self.surfaces.surface_choices(self.project, version_uid=self.v01.uid)]
        self.assertEqual([name for name in offered if name.startswith("res_")], [])
        listed = [identifier for identifier, _label, _about in _module("bl.ui.res_panels").surface_items(None, None)]
        self.assertEqual([name for name in listed if name.startswith("res_")], [])
        self.refresh()
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], selected_objects=(), window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        cls = self.cls_of(ROAD)
        proposal = operator_self(cls, report=lambda kind, text: None, properties=SimpleNamespace(is_property_set=lambda name: False), name="", layer="", profile="", start="", mode="TRACE",
                                 confirm=False, in_steps=False, code="")
        self.assertEqual(cls.invoke(proposal, context, None), {"RUNNING_MODAL"})
        self.assertTrue(proposal.start, "propone una partida")
        self.assertFalse(proposal.start.startswith("res_"), proposal.start)

    # --- c: elegirlo y calcular una pista ------------------------------------------------------------------------

    def test_c_choosing_the_mdt_in_the_dialog_calculates_a_real_road_and_it_is_brought_to_the_next_advance(self) -> None:
        """RF-022-17, RF-022-31, ADR-0034, RF-015-04: con ``start = res_mdt_pl01_a1`` —el identificador que ofrece la lista— «Pista…» **calcula y crea una pista real de la 017** que parte del MDT del avance por su
        nombre (``RDW-001`` en V01, ``CURRENT``) y queda grabada en él; y «Traer las pistas al avance siguiente…» la trae al MDT del avance siguiente, donde la pista nueva parte de ``res_mdt_pl01_a2``."""
        self.refresh()
        self.assertIn("res_mdt_pl01_a1", self.offered())
        self.assertEqual(bpy.ops.geoblender.des_create_road("EXEC_DEFAULT", **self.road_form(start="res_mdt_pl01_a1")), {"FINISHED"}, "Calcular")
        self.assertEqual(bpy.ops.geoblender.des_create_road("EXEC_DEFAULT", confirm=True, in_steps=False), {"FINISHED"}, "Crear")
        listed = {entry.record.name: entry for entry in _module("design.entities").registry(self.project, self.v01.uid)}
        road = listed[FIRST]
        self.assertEqual((road.record.start, str(road.record.state)), ("res_mdt_pl01_a1", "current"))
        self.assertNotEqual(self.advance_tail("a1"), "res_mdt_pl01_a1", "el MDT con pistas del avance es ahora la superficie de la pista")
        told: list[tuple[set[str], str]] = []
        fake = operator_self(self.cls_of(CARRY), report=lambda level, text: told.append((level, text)), properties=SimpleNamespace(is_property_set=lambda name: False), plan="pl01", period="a1",
                             in_steps=False, rows=[])
        self.assertEqual(self.cls_of(CARRY).execute(fake, bpy.context), {"FINISHED"})
        carried = {entry.record.name: entry for entry in _module("design.entities").registry(self.project, self.v01.uid)}
        self.assertEqual((carried[f"{FIRST} (A2)"].record.start, str(carried[f"{FIRST} (A2)"].record.state)), ("res_mdt_pl01_a2", "current"), "la pista traída parte del MDT siguiente: " + str(told))
        self.assertEqual((carried[FIRST].record.start, str(carried[FIRST].record.state)), ("res_mdt_pl01_a1", "current"), "la original no cambia")

    def advance_tail(self, period: str) -> str:
        return str(_module("reserves.advance_recompute").advance_tail(self.project, self.v01.uid, "pl01", period))


# Las pruebas que hereda de ``AdvancesOpTest`` se ocultan: aquí solo se quiere su proyecto y sus ayudas.
for _name in [item for item in dir(advances_op.AdvancesOpTest) if item.startswith("test_")]:
    setattr(RoadStartOpTest, _name, None)
del _name


if __name__ == "__main__":
    import unittest

    unittest.main()
