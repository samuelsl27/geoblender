# SPDX-License-Identifier: GPL-3.0-or-later
"""La rampa por guía de un avance **en el proyecto** (spec 032, T31; HU-032-5; RF-032-02, RF-032-21, RF-032-22 con la DIFF-022j —RF-022-11, RF-022-12 y RF-022-15—).

Como las de una corta (spec 032, T14 y T19), una rampa de un avance es **la misma definición** (la fila de ``des_pit_ramp`` y sus valores ``des.pitramp.{q}.*``); el plan nombra por
avance los códigos de las suyas (``res.plan.{p}.ramps.{f}.{i}``, un valor de la versión que la operación lee **siempre**: sin rampas, la fila vacía que escribe «Crear»), la capa de su
guía es una **entrada** de ``res.advances`` (papel ``advance_guide``) y sus valores y los de su perfil de pista, **parámetros** suyos.

Lo puro (``Plan`` con sus rampas por avance; ``design.pit_guide_front.read_front_ramps`` y sus rechazos) y, sobre el proyecto de la cantera de ``milestone_advance_create`` (rejilla de
2 m, dos frentes 50/50, cuatro periodos; sin rellenos ni restauración, para que el MDT del avance sea su excavación), **en orden**:

- un plan creado con una rampa en el frente F1 del primer avance la graba en la excavación y en el MDT de ese avance (cada celda de la banda a su rasante), con la capa de la guía
  como entrada, sus claves como parámetros, sus cifras con el ámbito ``{"plan", "front", "advance", "ramp"}`` y lo alcanzado del avance con su desmonte de más (y el aviso de la
  tolerancia, que la rampa de prueba excede);
- **añadir** la rampa a un avance de unos avances ya creados (el valor del plan) los deja obsoletos con esa causa; recalcular la graba; **cambiarla** (un valor de su definición o la
  capa de su guía) los deja obsoletos con su causa; **quitarla** también, y recalcular da lo mismo que el plan sin ella;
- lo congelado se reproduce sin proyecto, con la rampa, bit a bit;
- los rechazos al preparar (una rampa que no es del proyecto o que no es por guía) no escriben nada;
- (spec 032, T21; RF-022-31 con la DIFF-022j) «Traer las pistas al avance siguiente…» trae la rampa de un avance al mismo frente del siguiente (una definición nueva, con su guía y sus
  valores) y **recalcular la calcula sobre el avance siguiente**.
- (spec 032, T33) traída **sin mover la guía a mano** (``reserves.advance_carry_guide``), su guía copiada va a la cara del avance siguiente y recalcular la calcula allí, aunque el
  frente avance más que el desvío y la rampa del primero cruce el mismo tramo de cara.
- (spec 032, T32; RF-032-23) «Crear» escribe **la capa de las rampas del plan** (``res_arl_``: el eje y la banda de cada una, con la rasante en la Z) con el estilo por tipo de las capas de
  cortas, de solo lectura; sin rampas, no la escribe; y (RF-032-21, 22) **quitar la rampa de un avance** por su nombre (``reserves.advance_ramps``), sin el panel de parámetros, deja los
  avances obsoletos con su causa y anota quién, la fuente y el motivo; la que ya no es de ese avance se rechaza sin escribir nada.

Valores de prueba inventados (HIPÓTESIS): una rampa al 10 % de 1.076 a 1.085 m en «ampliar», con una pista de 8 m de sección.
"""

from __future__ import annotations

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import phases_project as pp
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.unit.design.milestone_road_profiles_operation import declaration as road_declaration
from tests.unit.design.milestone_road_profiles_operation import new as new_road_profile
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_reproduce as reproduce_tests

advance_carry = import_geoblender("reserves.advance_carry")
advance_layer = import_geoblender("reserves.advance_layer")
advance_ramps = import_geoblender("reserves.advance_ramps")
plan_state = import_geoblender("reserves.plan_state")
plan_styles = import_geoblender("reserves.plan_styles")
res_messages = import_geoblender("reserves.messages")
cstyles = import_geoblender("core.constraints.styles")
advance_create = import_geoblender("reserves.advance_create")
plan_store = import_geoblender("reserves.plan_store")
road_carry = import_geoblender("design.road_carry")
advance_run = import_geoblender("reserves.advance_run")
model = import_geoblender("reserves.plan_model")
params = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
design_params = import_geoblender("design.params")
design_provenance = import_geoblender("design.provenance")
design_messages = import_geoblender("design.messages")
front_module = import_geoblender("design.pit_guide_front")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
pit_rose = import_geoblender("design.pit_rose")
road_profiles = import_geoblender("design.road_profiles")
core_params = import_geoblender("core.params")
freeze = import_geoblender("core.versions.freeze")
reproduce = import_geoblender("core.versions.reproduce")
figures_mod = import_geoblender("core.provenance.figures")
gis_reader = import_geoblender("gis.geotiff.reader")
gis_store = import_geoblender("gis.store")
vector = import_geoblender("gis.vector")

PARAMETER = reproduce_tests.PARAMETER
DATASET = reproduce_tests.DATASET
drain = reproduce_tests.drain
GUIDES = "gis_fea_av_guias"
"""La capa de líneas de las guías de las rampas de los avances."""
ROAD = "PISTA RAMPA"
X_GUIDE = 24.3
"""La x local de la guía (m): el eje a media subida, sobre la cara general por los pies del frente F1 al final de A1 (cresta a 31,05 m del arranque, z_ref 1.103 m), más el margen y
el semiancho hacia la roca."""
START, TOP = 1076.0, 1085.0
CARRY_TOP = 1080.0
"""La cota tope de la rampa que se trae al avance siguiente (m, inventada): una rampa corta, en la mitad sur de la cara de F1 en A1, para que la traída quepa en la mitad norte de la de A2
sin pisar lo que excavó la de A1 (la cara de A2 se lee de su excavación, que sigue llevando lo excavado por la rampa de A1)."""
CARRY_SOUTH = (15.0, 60.0)
"""Las y locales (m) de la guía de la rampa que se trae, en A1."""
CARRY_NORTH = (62.0, 104.0)
"""Las y locales (m) de su guía copiada, que la persona lleva a la cara de A2."""
CARRY_DEVIATION_M = 10.0
"""El desvío máximo de la rampa que se trae (m, inventado): la cara de A2 no es la de A1 desplazada lo que avanzó el frente."""
GUIDE_KEYS = ("type", "gradient_pct", "road_profile", "guide", "levels", "deviation_m", "margin_m", "mode", "hump_m")


def guide_values(feature: str, **changes: Any) -> dict[str, Any]:
    """Los valores de una rampa por guía de prueba por la línea ``feature`` de :data:`GUIDES`."""
    base: dict[str, Any] = {"type": "guide", "gradient_pct": 10.0, "road_profile": "pista_rampa", "guide": {"layer": GUIDES, "feature": feature},
                            "levels": {"start": START, "top": TOP}, "deviation_m": 5.0, "margin_m": 0.5, "mode": "widen", "hump_m": 0.0}
    base.update(changes)
    return base


def guide_lines(shift: float = 0.0) -> Any:
    """La capa de las guías: una línea norte-sur por cada rampa de prueba (todas iguales menos la de la que se trae a mano, más corta: cada una es de un avance de un plan distinto)."""
    line = prep.line_entity((X_GUIDE + shift, 15.0), (X_GUIDE + shift, 105.0))
    short = prep.line_entity(*((X_GUIDE + shift, y) for y in CARRY_SOUTH))
    names = ("guía creada", "guía añadida", "guía congelada", "guía rechazada", "guía traída", "guía desplazada")
    return pp.Layer(GUIDES, "line", tuple(short if name == "guía traída" else line for name in names), (("nombre", "TEXT"),), tuple((name,) for name in names))


# --- Lo puro ------------------------------------------------------------------------------------------------------------------------


def plan_with(**ramps: Any) -> Any:
    periods = (model.Period("a1", "A1", "years", years=1.0), model.Period("a2", "A2", "years", years=1.0))
    front = model.Front("f1", "F1", ("A",), "azimuth", 90.0, None, "p", "final", "arranque", {"a1": 100.0, "a2": 100.0}, ramps)
    return model.Plan("cantera", "Cantera", start_date="2027-01-01", production_t=1000.0, periods=periods, fronts=(front,))


class PlanRampsTest(unittest.TestCase):
    """RF-032-22, RF-032-02: las rampas por guía de cada avance son un valor del plan."""

    def test_the_ramps_of_an_advance_round_trip_through_their_key(self) -> None:
        """RF-032-22 (DIFF-022j): ``Plan.values`` da por frente y periodo ``res.plan.{p}.ramps.{f}.{i}`` (los códigos separados por comas; sin rampas, ``None``) y ``from_values`` las
        vuelve a leer; la clave casa con una sola familia de ``reserves.params``, que admite el texto."""
        plan = plan_with(a1=("rampa_a", "rampa_b"))
        values = plan.values()
        self.assertEqual(values[params.ramps_key("cantera", "f1", "a1")], "rampa_a, rampa_b")
        self.assertIsNone(values[params.ramps_key("cantera", "f1", "a2")])
        for key in (params.ramps_key("cantera", "f1", "a1"), params.ramps_key("cantera", "f1", "a2")):
            self.assertEqual(len([family for family in (*params.FAMILIES, *params.PLAN_FAMILIES) if family.match(key) is not None]), 1)
        self.assertEqual(params.check_value(params.ramps_key("cantera", "f1", "a1"), "rampa_a, rampa_b"), "rampa_a, rampa_b")
        again = model.Plan.from_values("cantera", "Cantera", [(item.code, item.name) for item in plan.periods], [(item.code, item.name, item.domain) for item in plan.fronts],
                                       [], values)
        self.assertEqual(again, plan)
        self.assertEqual(again.front("f1").ramps_in("a1"), ("rampa_a", "rampa_b"))
        self.assertEqual(again.front("f1").ramps_in("a2"), ())
        self.assertEqual(model.ramp_codes(" rampa_a,, rampa_b , rampa_a"), ("rampa_a", "rampa_b"))
        self.assertEqual(model.ramp_codes(None), ())
        with self.assertRaises(TypeError):
            model.ramp_codes(3)

    def test_removing_a_period_takes_its_ramps_and_a_ramp_is_of_one_advance(self) -> None:
        """RF-032-22: quitar un periodo quita sus rampas; unas rampas de un periodo que el plan no tiene y una rampa en dos avances del plan son problemas de su estructura
        (``res.plan_ramp_period_unknown``, ``res.plan_ramp_repeated``)."""
        plan = plan_with(a1=("rampa_a",), a2=("rampa_b",))
        self.assertEqual(dict(plan.without_period("a2").front("f1").ramps), {"a1": ("rampa_a",)})
        self.assertEqual(plan.problems(), ())
        codes = [problem.code for problem in plan_with(a1=("rampa_a",), a2=("rampa_a",)).problems()]
        self.assertEqual(codes, ["res.plan_ramp_repeated"])
        unknown = plan.with_front(dataclasses.replace(plan.front("f1"), ramps={"a9": ("rampa_c",)}))
        self.assertEqual([problem.code for problem in unknown.problems()], ["res.plan_ramp_period_unknown"])
        self.assertIn("rampas por guía", unknown.problems()[0].text("es"))


class _Source:
    """Una ``RampSource`` de prueba: los valores por clave, una rampa por guía ``rampa_a`` y una espiral ``espiral``, el perfil ``pista_rampa`` y la capa de las guías."""

    def __init__(self, **changes: Any) -> None:
        given = guide_values("guía 1", **changes)
        self.values_by_key = {design_params.pitramp_key("rampa_a", key): value for key, value in given.items()}
        for key in ("guide", "levels"):  # los de lista, en su texto JSON canónico, como se guardan
            self.values_by_key[design_params.pitramp_key("rampa_a", key)] = json.dumps(given[key], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        self.values_by_key[design_params.pitramp_key("espiral", "type")] = "spiral"
        self.layers = {GUIDES: vector.FeatureLayer("line", (1,), (((prep.local([(0.0, 0.0), (0.0, 10.0)]),),),), (vector.FieldColumn("nombre", "nombre", "TEXT"),),
                                                   {"nombre": ("guía 1",)})}

    def ramp_names(self) -> dict[str, str]:
        return {"rampa_a": "RAMPA A", "espiral": "ESPIRAL"}

    def values(self, keys: Any) -> dict[str, Any]:
        return {key: self.values_by_key.get(key) for key in keys}

    def road_profile(self, code: str) -> Any:
        return road_profiles.RoadProfile("pista_rampa", ROAD, 2.0, 3.0, 0.5, 1.5, 12.0, 5.0, 10.0, 30.0, 15.0, 53.0, 31.0, 48.0, "Pista de transporte") \
            if code == "pista_rampa" else None

    def road_names(self) -> dict[str, str]:
        return {"pista_rampa": ROAD}

    def guide_layer(self, name: str) -> Any:
        if name not in self.layers:
            raise ValueError(name)
        return self.layers[name]


class ReadRampsTest(unittest.TestCase):
    """RF-032-22, RF-032-21: leer la rampa de un avance como las de una corta, con sus claves y su capa."""

    def read(self, codes: Any, source: Any = None) -> Any:
        return front_module.read_front_ramps(codes, source or _Source(), place="Plan «Cantera», frente «F1», periodo «A1»", field="res.plan.cantera.ramps.f1.a1")

    def test_a_guide_ramp_is_read_with_its_keys_and_its_layer(self) -> None:
        """RF-032-22, RF-032-21: la rampa con su definición comprobada, la capa de su guía y su perfil de pista; las claves que se leen son el tipo, la pendiente, el perfil, los suyos
        con valor y los catorce de su perfil de pista (sin la clase normativa): las que dejan obsoleto el plan."""
        found = self.read(("rampa_a",))
        (ramp,) = found.ramps
        self.assertEqual((ramp.ramp.code, ramp.ramp.name, ramp.layer_name, ramp.road.code), ("rampa_a", "RAMPA A", GUIDES, "pista_rampa"))
        self.assertEqual(found.layers, (GUIDES,))
        wanted = {design_params.pitramp_key("rampa_a", key) for key in GUIDE_KEYS}
        wanted |= {design_params.road_profile_key("pista_rampa", param) for param in design_params.RoadProfileParam if param is not design_params.RoadProfileParam.CLASS}
        self.assertEqual(set(found.keys), wanted)
        self.assertEqual(self.read(()).ramps, ())

    def test_what_is_not_a_guide_ramp_of_the_project_is_refused_with_the_advance_and_the_key(self) -> None:
        """RF-032-03, UI-09: un código que no es una definición de rampa, una espiral, un perfil de pista que no está y una capa que no está se rechazan con el avance, el campo y el
        valor."""
        cases = (
            (("no_existe",), _Source(), "des.pit_guide_advance_ramp_unknown", "res.plan.cantera.ramps.f1.a1"),
            (("espiral",), _Source(), "des.pit_guide_advance_ramp_type", "res.plan.cantera.ramps.f1.a1"),
            (("rampa_a",), _Source(road_profile="otra"), "des.pit_guide_advance_road_unknown", "des.pitramp.rampa_a.road_profile"),
            (("rampa_a",), _Source(guide={"layer": "gis_fea_otra", "feature": "guía 1"}), "des.pit_guide_layer_unknown", "des.pitramp.rampa_a.guide"),
        )
        for codes, source, code, field in cases:
            with self.subTest(error=code):
                with self.assertRaises(design_messages.DesignError) as caught:
                    self.read(codes, source)
                self.assertEqual((caught.exception.code, caught.exception.field), (code, field))
                if code != "des.pit_guide_layer_unknown":
                    self.assertIn("Plan «Cantera», frente «F1», periodo «A1»", caught.exception.text)


# --- Con proyecto -------------------------------------------------------------------------------------------------------------------


class _GuideCase(reproduce_tests.AdvancesCase):
    """El proyecto de los avances con el perfil de pista, la capa de las guías y una rampa por guía por plan (``des.edit_pit_ramps``), y las operaciones y las cifras de ``des``
    registradas (lo hace ``bl``)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.keep = tempfile.TemporaryDirectory(prefix="gbg-")
        cls.addClassCleanup(cls.keep.cleanup)
        core_params.register_families((*design_params.ROAD_PROFILE_FAMILIES, *design_params.PITRAMP_FAMILIES))
        cls.enterClassContext(registered(*road_profiles.OPERATIONS, *pit_ramp_def.OPERATIONS, *design_provenance.PIT_GUIDE_FIGURES))
        cls.clock.advance(minutes=1)
        road_profiles.edit_road_profiles(cls.project, (new_road_profile(ROAD, vehicle_width_m=2.0, lane_factor=3.0, shoulder_m=0.5, berm_m=1.5, max_gradient_pct=12.0),),
                                         road_declaration())
        pp.write_layer(cls.project, cls.clock, guide_lines())
        cls.clock.advance(minutes=1)
        edits = [pit_ramp_def.RampEdit(name=name, values=guide_values(feature)) for name, feature in (
            ("RAMPA CREADA", "guía creada"), ("RAMPA AÑADIDA", "guía añadida"), ("RAMPA CONGELADA", "guía congelada"), ("RAMPA DESPLAZADA", "guía desplazada"))]
        edits.append(pit_ramp_def.RampEdit(name="RAMPA TRAÍDA", values=guide_values("guía traída", deviation_m=CARRY_DEVIATION_M,
                                                                                                 levels={"start": START, "top": CARRY_TOP})))
        edits.append(pit_ramp_def.RampEdit(name="ESPIRAL", values={"type": "spiral", "sense": "cw", "start": "fondo", "gradient_pct": 8.0, "road_profile": "pista_rampa",
                                                                   "transition_m": 10.0}))
        pit_ramp_def.edit_pit_ramps(cls.project, edits, pit_rose.Declaration(source="Rampas de prueba", decided_by="Samuel (IMGA)", reason="Spec 032, T31"))
        cls.snapshot()

    def guided_plan(self, ramps: Any = None) -> Any:
        """Un plan de dos frentes sin rellenos ni restauración (el MDT de un avance es su excavación), con ``ramps`` (código de rampa) en F1 y A1, guardado."""
        plan = self.make_plan(fronts=2, fills=False, restore_lag_m=None, restore_angle_deg=None)
        if ramps is not None:
            plan = plan.with_front(dataclasses.replace(plan.front("f1"), ramps={"a1": (ramps,)}))
        return self.store(plan)

    def made_plain(self, plan: Any, label: str) -> Any:
        self.clock.advance(minutes=1)
        prepared = self.prepare(plan, restored=None)
        return advance_create.create_advances(self.project, advance_run.advance_calculate(prepared, directory=Path(self.keep.name) / label))

    def stored(self, name: str) -> np.ndarray:
        return gis_reader.read_geotiff(self.root / self.dataset(name).locator).values

    def ramp_figures(self, uid: str) -> dict[str, tuple[float, dict[str, Any]]]:
        return {key: (value, scope) for key, value, _unit, _kind, scope in self.figures_of(uid) if key.startswith("des.pit_guide_")}

    def assert_ramp_in(self, plan: Any, created: Any, code: str) -> None:
        """La rampa ``code`` en F1/A1 de ``created``: cada celda de su banda a su rasante en la excavación y en el MDT del avance (≤ 10⁻⁹ m)."""
        (item,) = created.calculation.calibration.ramps
        self.assertEqual((item.front, item.period, item.code), ("f1", "a1", code))
        cells = item.ramp.cells
        inside = np.asarray(cells.inside, dtype=bool)
        self.assertGreater(int(inside.sum()), 50)
        for prefix in ("res_exc_", "res_mdt_"):
            stored = self.stored(f"{prefix}{plan.code}_a1")[cells.rows, cells.cols]
            np.testing.assert_allclose(stored[inside], np.asarray(cells.level, dtype=np.float64)[inside], rtol=0.0, atol=1e-9, err_msg=prefix)


class CreatedTest(_GuideCase):
    """RF-032-22, RF-022-15, RF-022-12: unos avances creados con una rampa por guía en un avance."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls.blank()
        cls.plan = probe.guided_plan("rampa_creada")
        cls.plain = probe.store(probe.derived(cls.plan, "Sin rampa", fronts=tuple(dataclasses.replace(front, ramps={}) for front in cls.plan.fronts)))
        cls.created = probe.made_plain(cls.plan, "creada")
        cls.created_plain = probe.made_plain(cls.plain, "sin_rampa")

    def test_a_the_ramp_is_in_the_excavation_and_the_mdt_of_its_advance(self) -> None:
        """RF-032-22, RF-022-15: la rampa del frente F1 en A1 va en la excavación y en el MDT de ese avance (cada celda de la banda, a su rasante) y lo que excava sigue excavado en
        los siguientes; fuera del dominio de F1 nada cambia frente al mismo plan sin ella."""
        self.assert_ramp_in(self.plan, self.created, "rampa_creada")
        for period in ("a1", "a2", "a3", "a4"):
            with self.subTest(periodo=period):
                with_ramp, without = self.stored(f"res_mdt_{self.plan.code}_{period}"), self.stored(f"res_mdt_{self.plain.code}_{period}")
                self.assertTrue(bool(np.all((with_ramp <= without) | (np.isnan(with_ramp) & np.isnan(without)))))
        dug = self.stored(f"res_mdt_{self.plan.code}_a1") < self.stored(f"res_mdt_{self.plain.code}_a1")
        self.assertTrue(bool(dug.any()))
        x, _y = prep.qfx.local_centers(self.created.calculation.prepared.job.grid)
        self.assertFalse(bool((dug & (x > 110.0)).any()), "nada cambia en el dominio de F2")

    def test_b_the_guide_is_an_input_and_its_values_are_parameters(self) -> None:
        """RF-032-21, RF-032-02: la capa de la guía es una entrada de ``res.advances`` (papel ``advance_guide``), el valor de las rampas del avance y los de la rampa y su perfil de pista
        son parámetros suyos, y los ajustes anotan el nombre de la rampa (para reproducir)."""
        uid = self.created.operation_uid
        self.assertIn((GUIDES, provenance.ADVANCE_GUIDE_ROLE), self.inputs(uid))
        self.assertNotIn((GUIDES, provenance.ADVANCE_GUIDE_ROLE), self.inputs(self.created_plain.operation_uid))
        read = {key for (key,) in self.rows("SELECT key FROM gb_operation_param WHERE operation_uid = ?", uid)}
        self.assertIn(params.ramps_key(self.plan.code, "f1", "a1"), read)
        self.assertIn(params.ramps_key(self.plan.code, "f2", "a1"), read)
        self.assertTrue({design_params.pitramp_key("rampa_creada", key) for key in GUIDE_KEYS} <= read)
        self.assertIn(design_params.road_profile_key("pista_rampa", "max_gradient_pct"), read)
        ((raw,),) = self.rows("SELECT settings FROM gb_operation WHERE uid = ?", uid)
        self.assertEqual(json.loads(raw)["ramp_names"], {"rampa_creada": "RAMPA CREADA"})
        self.assertEqual(self.stale_causes(uid), set())

    def test_c_its_figures_are_recorded_by_advance_and_what_is_reached_counts_its_cut(self) -> None:
        """RF-032-19, 20 y 22, RF-022-12: las cifras de la rampa, CALCULADO, con el ámbito ``{"plan", "front", "advance", "ramp"}`` y los valores del cálculo; lo alcanzado del avance
        cuenta su desmonte de más (las posiciones, las del plan sin rampa) y, como lo saca de la tolerancia, sale el aviso del avance en ``res_afn_``."""
        found = self.ramp_figures(self.created.operation_uid)
        (item,) = self.created.calculation.calibration.ramps
        expected = {key: value for key, value in item.values.items() if value is not None}
        self.assertEqual(set(found), set(expected))
        for key, (value, scope) in found.items():
            self.assertEqual(scope, {"plan": self.plan.code, "front": "f1", "advance": "a1", "ramp": "rampa_creada"}, key)
            self.assertAlmostEqual(value, float(expected[key]), delta=1e-12 * max(1.0, abs(float(expected[key]))), msg=key)
        self.assertEqual(self.ramp_figures(self.created_plain.operation_uid), {})
        with_ramp = self.created.calculation.outcome.results
        without = self.created_plain.calculation.outcome.results
        self.assertEqual([(item.front, item.period, item.position_m) for item in with_ramp], [(item.front, item.period, item.position_m) for item in without])
        self.assertGreater(with_ramp[0].reached, without[0].reached)
        self.assertEqual(with_ramp[1].reached, without[1].reached, "F2 no tiene rampa")
        warned = [finding for finding in self.created.calculation.findings if finding.code == "res.advance_ramp_off_target"]
        self.assertEqual({(finding.front, finding.period) for finding in warned}, {("f1", "a1"), ("f1", "a2")})
        self.assertIn("RAMPA CREADA", warned[0].text("es"))


    def test_d_create_writes_the_layer_of_the_ramps_with_the_style_by_kind(self) -> None:
        """RF-032-23, UI-31, RF-008-56: ``res_arl_<plan>_v01`` es una salida de ``res.advances`` con el eje y el anillo de la banda de la rampa (``advance_layer.ramp_rows``, ``LINESTRING`` con
        Z: la cota de cada vértice, la de la rasante), con su estilo por defecto escrito con la operación —una regla por tipo de línea de una rampa por guía con los nombres de las capas de
        cortas y otra para lo demás; el eje rotulado con la rampa y el periodo— y todos sus campos de solo lectura; el plan sin rampas no la tiene."""
        table = f"res_arl_{self.plan.code}_v01"
        record = self.dataset(f"res_arl_{self.plan.code}")
        self.assertIsNotNone(record)
        self.assertEqual(record.locator, table)
        self.assertIn(record.name, {name for name, _role in self.outputs(self.created.operation_uid)})
        self.assertIsNone(self.dataset(f"res_arl_{self.plain.code}"))
        with self.project.read() as conn:
            stored = advance_layer.read_ramp_layer(conn, table)
            ((geometry_type, z),) = conn.execute("SELECT geometry_type_name, z FROM gpkg_geometry_columns WHERE table_name = ?", (table,)).fetchall()
            ((name, qml),) = conn.execute("SELECT styleName, styleQML FROM layer_styles WHERE f_table_name = ? AND useAsDefault = 1", (table,)).fetchall()
        (item,) = self.created.calculation.calibration.ramps
        self.assertEqual((geometry_type, z), ("LINESTRING", 1))
        self.assertEqual([(row.front, row.period, row.ramp, row.ramp_name, row.kind, row.ordinal) for row in stored],
                         [("f1", "a1", "rampa_creada", "RAMPA CREADA", "ramp", 1), ("f1", "a1", "rampa_creada", "RAMPA CREADA", "band", 2)])
        np.testing.assert_array_equal(stored[0].points, item.ramp.path.axis)
        np.testing.assert_array_equal(stored[1].points[0], stored[1].points[-1])
        self.assertEqual(name, plan_styles.RAMPS_STYLE_NAME)
        for kind in plan_styles.RAMP_KINDS:
            self.assertIn(f'label="{cstyles.PIT_KIND_COLORS[kind][0]}"', qml)
        self.assertIn('isExpression="1"', qml)
        self.assertEqual(qml.count('editable="0"'), len(advance_layer.RAMP_COLUMNS) + 1)

    def outputs(self, uid: str) -> set[tuple[str, str]]:
        return {(str(name), str(role)) for name, role in self.rows(
            "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' "
            "AND io.item_kind = 'dataset'", uid)}


class RemoveRampTest(_GuideCase):
    """RF-032-21, RF-032-22, RF-015-16 (spec 032, T32): quitar la rampa de un avance por su nombre, sin el panel de parámetros."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls.blank()
        cls.plan = probe.guided_plan("rampa_creada")
        cls.uid = probe.made_plain(cls.plan, "quitar").operation_uid
        cls.key = params.ramps_key(cls.plan.code, "f1", "a1")

    def test_removing_the_ramp_leaves_the_advances_stale_with_who_and_why(self) -> None:
        """RF-032-22: ``advance_ramps`` da la rampa del avance con el plan, el frente y el periodo por su nombre y la clave de su valor; ``has_advance_ramps`` lo sabe. ``remove_advance_ramp``
        la quita (el valor de la versión, vacío) con la fuente, el decisor y el motivo, deja los avances obsoletos con esa clave por causa (RF-015-16) y la definición de la rampa sigue en el
        proyecto; quitarla otra vez se rechaza sin escribir nada."""
        with self.project.read() as conn:
            found = advance_ramps.advance_ramps(self.project, self.v1.uid, conn=conn)
            self.assertTrue(plan_state.has_advance_ramps(conn, self.v1.uid))
        (ref,) = found
        self.assertEqual((ref.plan, ref.front, ref.period, ref.ramp, ref.key), (self.plan.code, "f1", "a1", "rampa_creada", self.key))
        self.assertEqual(ref.advance_name, f"{self.plan.shown} · F1 · A1")
        self.assertEqual(self.stale_causes(self.uid), set())
        self.clock.advance(minutes=1)
        left = advance_ramps.remove_advance_ramp(self.project, ref, version_uid=self.v1.uid, source="Acta de obra", decided_by="Directora facultativa",
                                                 reason="La rampa pasa al avance siguiente")
        type(self).snapshot()
        self.assertIsNone(left)
        with self.project.read() as conn:
            row = core_params.ParameterStore(self.project).get(self.key, version=self.v1.uid, conn=conn)
            self.assertFalse(plan_state.has_advance_ramps(conn, self.v1.uid))
            self.assertEqual(advance_ramps.advance_ramps(self.project, self.v1.uid, conn=conn), ())
            self.assertIn("rampa_creada", pit_ramp_def.ramp_names(conn))
        self.assertIsNone(row.value)
        self.assertEqual((row.source, row.decided_by, row.reason, str(row.kind)), ("Acta de obra", "Directora facultativa", "La rampa pasa al avance siguiente", "ADOPTADO"))
        self.assertEqual(self.stale_causes(self.uid), {(PARAMETER, self.key)})
        with self.assertRaises(res_messages.ResError) as caught:
            advance_ramps.remove_advance_ramp(self.project, ref, version_uid=self.v1.uid, source="Acta", decided_by="Directora", reason="Otra vez")
        self.assertEqual(caught.exception.code, "res.advance_ramp_not_held")
        self.assertUntouched()
        with self.assertRaises(ValueError):
            advance_ramps.remove_advance_ramp(self.project, ref, version_uid=self.v1.uid, source=" ", decided_by="Directora", reason="Otra vez")


class ChangesTest(_GuideCase):
    """RF-032-02, RF-032-21, RF-015-16: añadir, cambiar y quitar la rampa de un avance de unos avances ya creados. **En orden** (``test_a`` a ``test_d``)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls.blank()
        cls.plan = probe.guided_plan()
        cls.uid = probe.made_plain(cls.plan, "cambios").operation_uid
        cls.key = params.ramps_key(cls.plan.code, "f1", "a1")
        cls.plain_mdt = probe.stored(f"res_mdt_{cls.plan.code}_a1")

    def recompute(self) -> str:
        type(self).uid = self.recompute_by_hand(type(self).uid)
        self.assertEqual(self.stale_operations(), set())
        return type(self).uid

    def test_a_adding_the_ramp_leaves_the_advances_stale_with_its_cause_and_recomputing_records_it(self) -> None:
        """RF-032-02, RF-015-16: la fila de las rampas del avance la escribió «Crear» vacía («ninguna»); añadirle la rampa deja los avances obsoletos **con esa causa** y recalcularlos la
        graba en el MDT del avance con sus cifras y la capa de su guía como entrada."""
        with self.project.read() as conn:
            row = core_params.ParameterStore(self.project).get(self.key, version=self.v1.uid, conn=conn)
        self.assertIsNotNone(row)
        self.assertIsNone(row.value)
        self.assertEqual(advance_ramps.advances_state(self.project, self.v1.uid, self.plan.code), "current")
        self.assertIsNone(advance_ramps.advances_state(self.project, self.v1.uid, "sin_avances"), "un plan sin avances creados")
        self.change_parameter(self.key, "rampa_anadida")
        self.assertEqual(self.stale_causes(self.uid), {(PARAMETER, self.key)})
        self.assertEqual(advance_ramps.advances_state(self.project, self.v1.uid, self.plan.code), "stale", "lo que dice el aviso de añadir la rampa")
        uid = self.recompute()
        self.assertEqual(advance_ramps.advances_state(self.project, self.v1.uid, self.plan.code), "current")
        self.assertIn((GUIDES, provenance.ADVANCE_GUIDE_ROLE), self.inputs(uid))
        found = self.ramp_figures(uid)
        self.assertTrue(found)
        self.assertEqual({scope["ramp"] for _value, scope in found.values()}, {"rampa_anadida"})
        calculation = advance_run.advance_calculate(self.prepare(self.plan_now(), restored=None), directory=self.folder("oracle_a"))
        (item,) = calculation.calibration.ramps
        calculation.discard()
        cells = item.ramp.cells
        inside = np.asarray(cells.inside, dtype=bool)
        stored = self.stored(f"res_mdt_{self.plan.code}_a1")[cells.rows, cells.cols]
        np.testing.assert_allclose(stored[inside], np.asarray(cells.level, dtype=np.float64)[inside], rtol=0.0, atol=1e-9)

    def plan_now(self) -> Any:
        return self.plan.with_front(dataclasses.replace(self.plan.front("f1"), ramps={"a1": ("rampa_anadida",)}))

    def test_b_changing_a_value_of_the_ramp_leaves_the_advances_stale_with_its_cause(self) -> None:
        """RF-032-21: cambiar un valor de la definición de la rampa (el desvío máximo, del proyecto) deja los avances obsoletos con esa causa; recalcular da lo mismo que una rampa nueva
        con ese valor."""
        key = design_params.pitramp_key("rampa_anadida", "deviation_m")
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, key, value=6.0, reason="Se cambia el desvío de la rampa")
        type(self).snapshot()
        self.assertEqual(self.stale_causes(self.uid), {(PARAMETER, key)})
        uid = self.recompute()
        self.assertEqual(self.ramp_figures(uid)["des.pit_guide_z_end_m"][0], TOP)

    def test_c_editing_the_guide_leaves_the_advances_stale_with_its_cause(self) -> None:
        """RF-032-21: editar la capa de la guía (moverla 0,5 m) deja los avances obsoletos con la causa de ese dato; recalcular la lee de nuevo."""
        before = self.ramp_figures(self.uid)["des.pit_guide_deviation_m"][0]
        pp.rewrite_layer(self.project, self.clock, guide_lines(shift=0.5))
        type(self).snapshot()
        self.assertEqual(self.stale_causes(self.uid), {(DATASET, GUIDES)})
        uid = self.recompute()
        self.assertNotEqual(self.ramp_figures(uid)["des.pit_guide_deviation_m"][0], before)

    def test_d_removing_the_ramp_leaves_the_advances_stale_and_recomputing_gives_the_plan_without_it(self) -> None:
        """RF-032-02: quitar la rampa del avance (el valor, vacío) deja los avances obsoletos con esa causa; recalcular da el MDT del plan sin rampas (bit a bit) y ninguna cifra de
        rampa."""
        self.change_parameter(self.key, None)
        self.assertEqual(self.stale_causes(self.uid), {(PARAMETER, self.key)})
        uid = self.recompute()
        self.assertEqual(self.ramp_figures(uid), {})
        self.assertNotIn((GUIDES, provenance.ADVANCE_GUIDE_ROLE), self.inputs(uid))
        np.testing.assert_array_equal(self.stored(f"res_mdt_{self.plan.code}_a1"), self.plain_mdt)


class FrozenTest(_GuideCase):
    """RF-022-25, RF-009-11 con la rampa por guía: congelar y reproducir sin proyecto."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.content_readers())
        probe = cls.blank()
        cls.plan = probe.guided_plan("rampa_congelada")
        cls.created = probe.made_plain(cls.plan, "congelada")
        cls.original = {(key, scope): value for key, scope, value in cls.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", cls.created.operation_uid)}
        cls.clock.advance(minutes=1)
        cls.revision = str(drain(freeze.freeze_steps(cls.project, cls.v1.uid, reason="Entrega con una rampa por guía")).frozen.uid)
        cls.clock.advance(minutes=1)

    def test_reproducing_gives_the_same_grids_and_figures_with_the_ramp(self) -> None:
        """RF-022-25, RF-009-11, RF-032-22: reproducir la revisión sin proyecto —con la capa de la guía, la definición de la rampa y su perfil de pista congelados— da las mismas
        rejillas (con la rampa) y las mismas cifras, también las de la rampa, bit a bit."""
        report = drain(reproduce.reproduce_steps(self.project, self.revision))
        self.assertEqual(report.not_reproducible, ())
        mine = [check for check in report.outputs if check.operation_uid == self.created.operation_uid]
        self.assertTrue(mine)
        self.assertTrue(all(check.same for check in mine), [(check.role, check.name) for check in mine if not check.same])
        found = {(check.key, figures_mod.scope_json(check.scope)): check.reproduced for check in report.figures if check.operation_uid == self.created.operation_uid}
        self.assertEqual(found, self.original)
        self.assertTrue(any(key.startswith("des.pit_guide_") for key, _scope in found))
        self.assertTrue(report.matches)


class CarryTest(_GuideCase):
    """RF-022-31 con la DIFF-022j, RF-032-22, RF-015-16: «Traer las pistas al avance siguiente…» trae la rampa por guía del frente F1 en A1 al mismo frente en A2 (spec 032, T21)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls.blank()
        cls.plan = probe.guided_plan("rampa_traida")
        cls.created = probe.made_plain(cls.plan, "traer")
        cls.uid = cls.created.operation_uid
        cls.key = params.ramps_key(cls.plan.code, "f1", "a2")

    def test_bringing_the_ramp_copies_it_to_the_next_advance_and_recomputing_calculates_it_there(self) -> None:
        """RF-022-31, RF-032-22, RF-015-16: el par de A1 nombra la rampa de F1 y la clave de F1 en A2; traerla crea una rampa **nueva** (``rampa_traida_a2``, «RAMPA TRAÍDA (A2)»: una rampa es
        de un solo avance) con los mismos valores y **su guía copiada** en una capa suya, la añade a las rampas de F1 en A2 y deja los avances obsoletos **con esa causa**. La persona lleva
        la guía copiada a la cara de A2 (aquí, la desplaza lo que avanzó el frente de A1 a A2 y a la mitad norte de la cara: la de A1 no se toca) y recalcular los avances **calcula la rampa traída sobre el avance
        siguiente**: cada celda de su banda va a su rasante en la excavación y el MDT de A2 (≤ 10⁻⁹ m), más al este que la de A1 (en la cara de A2), y sus cifras salen con
        el ámbito de F1 en A2 y su código; la de A1 sigue en A1, con las suyas."""
        pair = advance_carry.carry_pair(self.project, self.plan.code, "a1", version=self.v1.uid)
        (slot,) = pair.ramps
        self.assertEqual((slot.front, slot.codes, slot.key, slot.held), ("f1", ("rampa_traida",), self.key, ()))
        self.clock.advance(minutes=1)
        carried = road_carry.carry_ramps(self.project, self.v1.uid, pair.ramps, label=pair.next_name, source_label=pair.period_name, decided_by="Samuel (IMGA)")
        type(self).snapshot()
        self.assertEqual([(item.source_code, item.code, item.name) for item in carried.ramps], [("rampa_traida", "rampa_traida_a2", "RAMPA TRAÍDA (A2)")])
        store = core_params.ParameterStore(self.project)
        for name in GUIDE_KEYS:
            if name != "guide":
                self.assertEqual(store.get(design_params.pitramp_key("rampa_traida_a2", name)).value, store.get(design_params.pitramp_key("rampa_traida", name)).value, name)
        (item,) = carried.ramps
        self.assertEqual(json.loads(store.get(design_params.pitramp_key("rampa_traida_a2", "guide")).value), {"layer": item.guide, "feature": "GUÍA RAMPA TRAÍDA (A2)"})
        now = plan_store.read_plan(self.project, self.plan.code, version=self.v1.uid)
        self.assertEqual((now.front("f1").ramps_in("a1"), now.front("f1").ramps_in("a2")), (("rampa_traida",), ("rampa_traida_a2",)))
        self.assertEqual(now.problems(), ())
        self.assertEqual(self.stale_causes(self.uid), {(PARAMETER, self.key)})
        position = {(result.front, result.period): result.position_m for result in self.created.calculation.outcome.results}
        advanced = position[("f1", "a2")] - position[("f1", "a1")]
        self.assertGreater(advanced, 5.0, "la cara de A2 está más lejos de la guía de A1 que el desvío máximo")
        moved = prep.line_entity(*((X_GUIDE + advanced, y) for y in CARRY_NORTH))
        pp.rewrite_layer(self.project, self.clock, pp.Layer(item.guide, "line", (moved,), (("nombre", "TEXT"), ("revueltas", "TEXT")), (("GUÍA RAMPA TRAÍDA (A2)", ""),)))
        type(self).snapshot()
        uid = self.recompute_by_hand(self.uid)
        self.assertEqual(self.stale_operations(), set())
        calculation = advance_run.advance_calculate(self.prepare(now, restored=None), directory=self.folder("oracle_carry"))
        found = {(item.front, item.period, item.code): item for item in calculation.calibration.ramps}
        calculation.discard()
        self.assertEqual(set(found), {("f1", "a1", "rampa_traida"), ("f1", "a2", "rampa_traida_a2")})
        for period, code in (("a1", "rampa_traida"), ("a2", "rampa_traida_a2")):
            with self.subTest(avance=period):
                cells = found[("f1", period, code)].ramp.cells
                inside = np.asarray(cells.inside, dtype=bool)
                self.assertGreater(int(inside.sum()), 50)
                for prefix in ("res_exc_", "res_mdt_"):
                    stored = self.stored(f"{prefix}{self.plan.code}_{period}")[cells.rows, cells.cols]
                    np.testing.assert_allclose(stored[inside], np.asarray(cells.level, dtype=np.float64)[inside], rtol=0.0, atol=1e-9, err_msg=prefix)
        scopes = {(scope["advance"], scope["ramp"]) for _value, scope in self.ramp_figures(uid).values()}
        self.assertEqual(scopes, {("a1", "rampa_traida"), ("a2", "rampa_traida_a2")})
        mdt = self.stored(f"res_mdt_{self.plan.code}_a2")
        columns = []
        for item in (("f1", "a1", "rampa_traida"), ("f1", "a2", "rampa_traida_a2")):
            mask = np.zeros(mdt.shape, dtype=bool)
            cells = found[item].ramp.cells
            mask[cells.rows, cells.cols] = np.asarray(cells.inside, dtype=bool)
            columns.append(np.nonzero(mask)[1])
        a1, a2 = columns
        self.assertGreater(float(np.median(a2)), float(np.median(a1)), "la de A2 va en la cara de A2, más al este que la de A1")


class CarryMovedTest(_GuideCase):
    """RF-032-22, RF-032-04, RF-022-31 con la DIFF-022j (spec 032, T33): la rampa de F1 en A1 traída a A2 **sin mover la guía a mano**, en un frente que avanza más que el desvío (5 m) y
    con la rampa de A1 cruzando el mismo tramo de cara (la guía, de punta a punta de la cara de F1)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls.blank()
        cls.plan = probe.guided_plan("rampa_desplazada")
        cls.created = probe.made_plain(cls.plan, "desplazada")
        cls.uid = cls.created.operation_uid

    def test_the_brought_ramp_is_calculated_on_the_face_of_the_next_advance(self) -> None:
        """RF-032-22, RF-032-04 (*Hecho cuando* de la T33): traerla con ``reserves.advance_carry_guide.guide_mover`` lleva cada vértice de su guía copiada hacia la roca (al este) lo que
        hay entre las caras generales de F1 en A1 y en A2 a la cota de su rasante —lo que avanzó el frente, con el frente por azimut alineado con la rejilla (≤ 1 mm)—, con el aviso
        ``des.carry_guide_moved``; la guía de la original no cambia. Recalcular **calcula la rampa traída sobre A2**: su eje, dentro del desvío y con radios ≥ Rmín (aquí, recto; asentado en la cara
        de A2 sin rampas por guía, aunque lo que excavó la de A1 siga excavado), y cada celda de su banda a su rasante en la excavación y el MDT de A2 (≤ 10⁻⁹ m)."""
        position = {(result.front, result.period): result.position_m for result in self.created.calculation.outcome.results}
        advanced = position[("f1", "a2")] - position[("f1", "a1")]
        self.assertGreater(advanced, 5.0, "la cara de A2 está más lejos de la guía de A1 que el desvío máximo")
        advance_carry_guide = import_geoblender("reserves.advance_carry_guide")
        pair = advance_carry.carry_pair(self.project, self.plan.code, "a1", version=self.v1.uid)
        self.clock.advance(minutes=1)
        carried = road_carry.carry_ramps(self.project, self.v1.uid, pair.ramps, label=pair.next_name, source_label=pair.period_name, decided_by="Samuel (IMGA)",
                                         move=advance_carry_guide.guide_mover(self.project, self.v1.uid, pair))
        type(self).snapshot()
        (item,) = carried.ramps
        self.assertEqual([notice.code for notice in carried.notices], ["des.carry_ramps_done", "des.carry_guide_moved"])
        copied = vector_line(gis_store.load_features(self.project, item.guide))
        original = vector_line(gis_store.load_features(self.project, GUIDES), "guía desplazada")
        np.testing.assert_allclose(copied[:, 0] - original[:, 0], advanced, rtol=0.0, atol=1e-3)
        np.testing.assert_allclose(copied[:, 1], original[:, 1], rtol=0.0, atol=1e-9)
        self.assertEqual(self.stale_causes(self.uid), {(PARAMETER, params.ramps_key(self.plan.code, "f1", "a2"))})
        self.recompute_by_hand(self.uid)
        self.assertEqual(self.stale_operations(), set())
        now = plan_store.read_plan(self.project, self.plan.code, version=self.v1.uid)
        calculation = advance_run.advance_calculate(self.prepare(now, restored=None), directory=self.folder("oracle_moved"))
        found = {(ramp.period, ramp.code): ramp for ramp in calculation.calibration.ramps}
        (road,) = {guide.ramp.road for guide in calculation.prepared.job.ramps if guide.ramp.ramp.code == item.code}
        calculation.discard()
        brought = found[("a2", item.code)]
        self.assertLessEqual(brought.values["des.pit_guide_deviation_m"], 5.0)
        radius = brought.values["des.pit_guide_radius_min_m"]
        self.assertTrue(radius is None or radius >= road.min_radius_m, f"el radio mínimo del eje ({radius} m), ninguno (recto) o ≥ Rmín")
        cells = brought.ramp.cells
        inside = np.asarray(cells.inside, dtype=bool)
        self.assertGreater(int(inside.sum()), 50)
        for prefix in ("res_exc_", "res_mdt_"):
            stored = self.stored(f"{prefix}{self.plan.code}_a2")[cells.rows, cells.cols]
            np.testing.assert_allclose(stored[inside], np.asarray(cells.level, dtype=np.float64)[inside], rtol=0.0, atol=1e-9, err_msg=prefix)


def vector_line(layer: Any, feature: str | None = None) -> np.ndarray:
    """Los vértices (absolutos, ``(k, 2)``) de la línea ``feature`` (por su nombre) de una capa de líneas; sin nombre, la primera."""
    index = 0 if feature is None else list(layer.values["nombre"]).index(feature)
    return np.asarray(layer.parts[index][0], dtype=np.float64).reshape(-1, 2)


class RejectTest(_GuideCase):
    """RF-032-03, UI-09: lo que el plan nombra y no es una rampa por guía del proyecto se rechaza al preparar, sin escribir nada."""

    def test_a_ramp_that_is_not_of_the_project_or_not_by_guide_is_refused_and_nothing_is_written(self) -> None:
        """RF-032-03: una rampa que el proyecto no tiene (``des.pit_guide_advance_ramp_unknown``) y una espiral (``des.pit_guide_advance_ramp_type``), con el avance y la clave."""
        for code, error in (("no_existe", "des.pit_guide_advance_ramp_unknown"), ("espiral", "des.pit_guide_advance_ramp_type")):
            with self.subTest(rampa=code):
                plan = self.guided_plan(code)
                with self.assertRaises(design_messages.DesignError) as caught:
                    self.prepare(plan, restored=None)
                self.assertEqual((caught.exception.code, caught.exception.field), (error, params.ramps_key(plan.code, "f1", "a1")))
                self.assertIn("frente «F1», periodo «A1»", caught.exception.text)
                self.assertUntouched()


if __name__ == "__main__":
    unittest.main()
