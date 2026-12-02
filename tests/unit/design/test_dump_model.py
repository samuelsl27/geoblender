# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos del destino del estéril: ``DumpSpec``, ``DumpJob``, ``StageJob`` y lo que da el cálculo (spec 031, T04; HU-031-1, HU-031-2; RF-031-01, 02, 06, 09, 15, 17, 18, 24; plan 031 §5.1, §5.2.2,
§5.3.1 y §5.4 A1 a A13; ADR-0035; HT-1).

Sin proyecto: dataclasses **congeladas** y con tipo; la validación al construir es de tipos y de forma (los rangos y los rechazos con su capa, su destino, su campo y su valor son de
``design.dump_domain.validate``, T05: un destino con prioridad 0, un hueco sin cota máxima o un cierre a un volumen sin volumen **se construye**); ningún valor por defecto; los parámetros
como clave y valor (``values`` y ``from_values``); los códigos de error y de aviso son los de ``design.messages``; la confirmación de un tope (RF-031-06) con su quién, su cuándo y su motivo; un
trabajo (``DumpJob`` y ``StageJob``) sin nada del proyecto y con los arrays de solo lectura.
"""

from __future__ import annotations

import dataclasses
import unittest
from collections.abc import Mapping
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender

model = import_geoblender("design.dump_model")
params = import_geoblender("design.params")
messages = import_geoblender("design.messages")
design_model = import_geoblender("design.model")
grid_mod = import_geoblender("gis.grid")
preview = import_geoblender("design.preview")


def make_grid(rows: int = dd.FLAT_ROWS, cols: int = dd.FLAT_COLS) -> Any:
    return grid_mod.Grid(500000.0, 4400000.0 + rows * dd.CELL_M, dd.CELL_M, dd.CELL_M, cols, rows)


def make_profile(code: str = "expl") -> Any:
    return design_model.BenchProfile(code, "PERFIL_ESCOMBRERA", dd.PROFILE.h_m, dd.PROFILE.face_deg, dd.PROFILE.berm_m, dd.PROFILE.anchor_m)


def make_spec(code: str = "DMP-001", **changes: Any) -> Any:
    base: dict[str, Any] = dict(name="Escombrera norte", kind="exterior", layer="perimetros", priority=1, profile="expl", spill_m=0.0, closing="capacity", metric="exact")
    base.update(changes)
    return model.DumpSpec(code, **base)


def square(x0: float = 500020.0, y0: float = 4400020.0, side: float = 200.0) -> tuple[tuple[np.ndarray, ...], ...]:
    ring = np.array([[x0, y0], [x0 + side, y0], [x0 + side, y0 + side], [x0, y0 + side]], dtype=np.float64)
    return ((ring,),)


def make_job(spec: Any = None, **changes: Any) -> Any:
    grid = make_grid()
    spec = make_spec() if spec is None else spec
    shape = grid.shape
    base: dict[str, Any] = dict(spec=spec, grid=grid, support=np.full(shape, dd.GROUND_M), profile=make_profile(), perimeters=square(),
                                fill_allowed=np.ones(shape, dtype=bool), untouchable=np.zeros(shape, dtype=bool))
    base.update(changes)
    return model.DumpJob(**base)


class SpecTest(unittest.TestCase):
    """RF-031-01: lo que la persona declara de un destino; solo tipos y listas cerradas, ningún valor por defecto."""

    def test_a_dump_is_a_frozen_value_with_no_default_for_the_mining_figures(self) -> None:
        """RF-031-01, D-6, D-7, D-8: lo obligatorio se da y lo demás es ``None`` (sin valor por defecto); el destino es inmutable y su tipo y su cierre son los enumerados."""
        spec = make_spec()
        self.assertEqual((spec.code, spec.name, spec.kind, spec.closing, spec.metric, spec.priority, spec.spill_m), ("DMP-001", "Escombrera norte", "exterior", "capacity", "exact", 1, 0.0))
        self.assertIs(spec.kind, model.DumpKind.EXTERIOR)
        self.assertIs(spec.closing, model.DumpClosing.CAPACITY)
        for attr in ("max_crown_m", "target_volume_m3", "max_area_m2", "max_volume_m3", "min_crest_distance_m", "sinks", "start", "support"):
            self.assertIsNone(getattr(spec, attr), attr)
        self.assertFalse(spec.is_hole)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            spec.priority = 2  # type: ignore[misc]
        with self.assertRaises(TypeError):
            model.DumpSpec("DMP-001")  # type: ignore[call-arg]
        self.assertTrue(make_spec(kind="hole", max_crown_m=997.0).is_hole)

    def test_the_closed_lists_are_those_of_the_parameters(self) -> None:
        """RF-031-01: los textos de ``kind``, ``closing`` y ``metric`` son los de las listas cerradas del parámetro (``design.params``)."""
        by_name = {item.pattern: item for item in params.DUMP_FAMILIES}
        self.assertEqual({item.value for item in model.DumpKind}, set(by_name["des.dump.{e}.kind"].template.choices))
        self.assertEqual({item.value for item in model.DumpClosing}, set(by_name["des.dump.{e}.closing"].template.choices))
        self.assertEqual(set(model.METRICS), set(by_name["des.dump.{e}.metric"].template.choices))
        self.assertEqual(tuple(item.value for item in model.DumpClosing), params.DUMP_CLOSINGS)

    def test_types_are_checked_and_ranges_are_left_to_the_validation(self) -> None:
        """RF-031-02 (T05): un tipo que no es el suyo es un error del programa (``TypeError``) y un texto fuera de su lista, ``ValueError``; **un valor inválido de la persona se construye**
        (prioridad 0 o negativa, un hueco sin cota máxima, un cierre a un volumen sin volumen, un derrame negativo) para que lo rechace ``dump_domain.validate`` con la capa, el destino, el campo
        y el valor, sin elegir otro por ella."""
        for changes, kind in (({"priority": True}, TypeError), ({"priority": 1.5}, TypeError), ({"priority": "1"}, TypeError), ({"spill_m": "10"}, TypeError), ({"name": 7}, TypeError),
                              ({"kind": "interior"}, ValueError), ({"closing": "never"}, ValueError), ({"metric": "manhattan"}, ValueError), ({"name": "  "}, ValueError),
                              ({"layer": ""}, ValueError), ({"profile": " "}, ValueError), ({"max_crown_m": float("nan")}, ValueError), ({"spill_m": float("inf")}, ValueError),
                              ({"max_area_m2": "5"}, TypeError)):
            with self.subTest(changes=changes), self.assertRaises(kind):
                make_spec(**changes)
        for changes in ({"priority": 0}, {"priority": -3}, {"spill_m": -1.0}, {"kind": "hole"}, {"closing": "volume"}, {"max_volume_m3": 0.0}, {"min_crest_distance_m": -2.0}):
            with self.subTest(changes=changes):
                make_spec(**changes)  # se construye: lo rechaza quien valida
        for code in ("PLT-001", "dmp-001", "DMP1", ""):
            with self.subTest(code=code), self.assertRaises(ValueError):
                make_spec(code)
        with self.assertRaises(TypeError):
            make_spec(None)

    def test_the_minimum_crest_distance_is_the_berm_when_it_is_not_set(self) -> None:
        """RF-031-05, D-8, H-12: sin valor, la distancia mínima a la cresta es la berma del perfil y se dice que lo es («sin confirmar»); con valor, el suyo."""
        self.assertEqual(make_spec().crest_distance(6.0), (6.0, True))
        self.assertEqual(make_spec(min_crest_distance_m=9.0).crest_distance(6.0), (9.0, False))

    def test_values_and_from_values_round_trip_through_the_parameter_keys(self) -> None:
        """RF-031-01, ADR-0027: ``values`` da cada valor por su clave ``des.dump.dmp_001.<valor>`` (la de ``design.params.entity_key``), con ``None`` si no se declaró, y ``from_values`` lo
        vuelve a leer igual; lo que falta y es obligatorio es un error del programa."""
        spec = make_spec("DMP-007", kind="hole", priority=3, spill_m=12.0, closing="volume", target_volume_m3=150000.0, max_crown_m=997.0, max_area_m2=500000.0, sinks="balsas", support="Excavación P2")
        found = spec.values()
        self.assertEqual(found["des.dump.dmp_007.priority"], 3)
        self.assertEqual(found["des.dump.dmp_007.kind"], "hole")
        self.assertIs(type(found["des.dump.dmp_007.kind"]), str)
        self.assertEqual(found["des.dump.dmp_007.target_volume_m3"], 150000.0)
        self.assertIsNone(found["des.dump.dmp_007.max_volume_m3"])
        for key in found:
            self.assertTrue(key.startswith("des.dump.dmp_007."), key)
            self.assertIn(key.rpartition(".")[2], {item.value for item in params.DumpParam})
        self.assertEqual(model.DumpSpec.from_values("DMP-007", found), spec)
        with self.assertRaises(TypeError):
            model.DumpSpec.from_values("DMP-007", {key: value for key, value in found.items() if not key.endswith(".priority")})
        self.assertEqual(model.DumpSpec.from_values("DMP-007", {**found, "des.dump.dmp_007.max_crown_m": None}).max_crown_m, None)


def make_confirmation(**changes: Any) -> Any:
    base: dict[str, Any] = dict(dump="DMP-001", cap="volume_m3", value=700000.0, reason="La escombrera crece por el valle", decided_by="Samuel (IMGA)", decided_on="2026-11-29T10:00:00+00:00")
    base.update(changes)
    return model.DumpConfirmation(**base)


class ConfirmationTest(unittest.TestCase):
    """RF-031-06: lo que una persona confirmó de un tope superado, con su quién, su cuándo y su motivo (como ``RampConfirmation`` de la 018)."""

    def make(self, **changes: Any) -> Any:
        return make_confirmation(**changes)

    def test_a_confirmation_needs_who_when_and_why(self) -> None:
        """RF-031-06: sin decisor, fecha o motivo no se anota una confirmación; el valor es un número finito positivo y el tope, uno de los tres que confirman (área, volumen, relleno fuera)."""
        item = self.make()
        self.assertEqual((item.dump, item.cap, item.value, item.finding), ("DMP-001", "volume_m3", 700000.0, model.FindingCode.CAP_VOLUME))
        self.assertEqual({self.make(cap=cap).finding for cap in ("area_m2", "volume_m3", "outside_m2")}, set(model.CONFIRMABLE))
        for changes, kind in (({"reason": " "}, ValueError), ({"decided_by": ""}, ValueError), ({"decided_on": " "}, ValueError), ({"value": 0.0}, ValueError), ({"value": -5.0}, ValueError),
                              ({"value": float("inf")}, ValueError), ({"cap": "height"}, ValueError), ({"dump": "PLT-001"}, ValueError), ({"reason": None}, TypeError), ({"value": "7"}, TypeError)):
            with self.subTest(changes=changes), self.assertRaises(kind):
                self.make(**changes)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            item.value = 1.0  # type: ignore[misc]

    def test_a_recalculation_reuses_it_only_if_the_figure_does_not_pass_the_confirmed_one(self) -> None:
        """RF-031-06: un recálculo la reutiliza si la cifra nueva no pasa de la confirmada más la tolerancia; si pasa, vuelve a pedirla."""
        item = self.make()
        self.assertTrue(item.covers(699999.0) and item.covers(700000.0))
        self.assertFalse(item.covers(700000.5))
        self.assertTrue(item.covers(700000.5, 1.0))
        with self.assertRaises(ValueError):
            item.covers(1.0, -1.0)

    def test_settings_round_trip(self) -> None:
        """RF-031-06: lo que se anota en los ajustes de la operación (JSON) vuelve a ser la misma confirmación; a unos ajustes sin un campo se les dice cuál falta."""
        item = self.make()
        settings = item.settings()
        self.assertEqual(set(settings), {"dump", "cap", "value", "reason", "decided_by", "decided_on"})
        self.assertEqual(model.DumpConfirmation.from_settings(settings), item)
        del settings["reason"]
        with self.assertRaisesRegex(ValueError, "reason"):
            model.DumpConfirmation.from_settings(settings)


class CodesTest(unittest.TestCase):
    """Los códigos de error y de aviso son los de ``design.messages`` (su valor **es** el código)."""

    def test_the_rejections_are_the_errors_of_the_dump_in_the_catalog(self) -> None:
        """RF-031-02, 05, 17, 18: ``DumpCode`` es, uno por uno, un ``des.dump_*`` de gravedad error del catálogo; y todo error ``des.dump_*`` del catálogo está en él."""
        errors = {code for code, message in messages.MESSAGES.items() if code.startswith("des.dump_") and message.severity == "error"}
        self.assertEqual({item.value for item in model.DumpCode}, errors)
        self.assertEqual(len(errors), 19)
        for item in model.DumpCode:
            self.assertEqual(messages.MESSAGES[item.value].severity, "error")

    def test_the_findings_are_the_warnings_of_the_dump_in_the_catalog(self) -> None:
        """RF-031-06, 07, 08, 24: ``FindingCode`` es, uno por uno, un ``des.dump_*`` de gravedad aviso del catálogo; y todo aviso ``des.dump_*`` del catálogo está en él."""
        warnings = {code for code, message in messages.MESSAGES.items() if code.startswith("des.dump_") and message.severity == "warning"}
        self.assertEqual({item.value for item in model.FindingCode}, warnings)
        self.assertEqual(len(warnings), 10)
        self.assertEqual(set(model.CONFIRMABLE), {model.FindingCode.CAP_AREA, model.FindingCode.CAP_VOLUME, model.FindingCode.OUTSIDE_FILL})


class ResultsTest(unittest.TestCase):
    """Lo que da el cálculo: la curva, las depresiones, lo que quitan las zonas y los hallazgos."""

    def test_a_capacity_point_is_finite_and_non_negative(self) -> None:
        """RF-031-04 (A3): un punto de la curva lleva cota, volumen, área, altura y bancos; el volumen, el área y la altura ≥ 0; la cota puede ser negativa; ningún NaN ni infinito."""
        point = model.CapacityPoint(1027.0, 554807.67, 40000.0, 27.0, 3)
        self.assertEqual((point.level_m, point.volume_m3, point.benches, point.period), (1027.0, 554807.67, 3, ""))
        self.assertEqual(model.CapacityPoint(-5.0, 0.0, 0.0, 0.0, 0, "p1").period, "p1")
        for args in ((float("nan"), 1.0, 1.0, 1.0, 1), (1.0, -1.0, 1.0, 1.0, 1), (1.0, 1.0, -1.0, 1.0, 1), (1.0, 1.0, 1.0, float("inf"), 1), (1.0, 1.0, 1.0, 1.0, -1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                model.CapacityPoint(*args)
        with self.assertRaises(TypeError):
            model.CapacityPoint(1.0, 1.0, 1.0, 1.0, 1.5)  # type: ignore[arg-type]

    def test_the_capacity_is_the_last_volume_of_the_curve_and_zero_before_excavating(self) -> None:
        """RF-031-04, RF-031-18, H-7: la capacidad es el volumen del último punto; la de un periodo, la del último de ese periodo (**al final del periodo**); sin puntos, 0 (un hueco antes de excavar)."""
        curve = (model.CapacityPoint(1010.0, 100.0, 10.0, 10.0, 1), model.CapacityPoint(1020.0, 250.0, 20.0, 20.0, 2))
        self.assertEqual(model.capacity_of(curve), 250.0)
        self.assertEqual(model.capacity_of(()), 0.0)
        hole = (model.CapacityPoint(990.0, 10.0, 1.0, 1.0, 1, "p1"), model.CapacityPoint(997.0, 40.0, 3.0, 7.0, 2, "p1"), model.CapacityPoint(997.0, 90.0, 5.0, 7.0, 2, "p2"))
        self.assertEqual((model.capacity_of(hole, "p1"), model.capacity_of(hole, "p2")), (40.0, 90.0))
        with self.assertRaises(ValueError):
            model.capacity_of(hole, "p3")
        self.assertEqual(model.capacity_of((), "p1"), 0.0)

    def test_a_depression_and_a_lost_zone_carry_their_place(self) -> None:
        """RF-031-07, RF-031-08 (A5, A6; H-14): una depresión lleva área > 0, volumen, cota de desborde y su lugar (la celda más baja y el centroide); lo que quita una zona, el área, las dos capacidades
        perdidas (sola y marginal, que **no suman**) y el lugar."""
        depression = model.Depression(1900.0, 1900.0, 3.6, 1008.0, (500100.0, 4400100.0), (500101.0, 4400102.0))
        self.assertEqual((depression.area_m2, depression.spill_level_m), (1900.0, 1008.0))
        lost = model.LostByZone("huerta", 1200.0, 168294.0, 56093.0, (500100.0, 4400100.0), (500110.0, 4400120.0))
        self.assertEqual((lost.zone, lost.alone_m3, lost.marginal_m3), ("huerta", 168294.0, 56093.0))
        for args in ((0.0, 1.0, 1.0, 1.0, (0.0, 0.0), (0.0, 0.0)), (1.0, -1.0, 1.0, 1.0, (0.0, 0.0), (0.0, 0.0)), (1.0, 1.0, 1.0, float("nan"), (0.0, 0.0), (0.0, 0.0)),
                     (1.0, 1.0, 1.0, 1.0, (0.0,), (0.0, 0.0))):
            with self.subTest(args=args), self.assertRaises((ValueError, TypeError)):
                model.Depression(*args)
        for args in (("", 1.0, 1.0, 1.0, (0.0, 0.0), (0.0, 0.0)), ("z", -1.0, 1.0, 1.0, (0.0, 0.0), (0.0, 0.0)), ("z", 1.0, 1.0, 1.0, (float("nan"), 0.0), (0.0, 0.0))):
            with self.subTest(args=args), self.assertRaises(ValueError):
                model.LostByZone(*args)

    def test_a_finding_is_a_warning_with_its_place_and_never_corrects_anything(self) -> None:
        """RF-031-06, 08, 24: un hallazgo es un aviso ``des.dump_*`` (nunca un error ni una nota ni un código de otro módulo), con el destino, el lugar y las cifras que tenga; los tres topes piden la
        confirmación de una persona; su texto sale en los dos idiomas."""
        finding = model.DumpFinding(model.FindingCode.CAP_VOLUME, "DMP-001", place=(500100.0, 4400100.0), volume_m3=700000.0, value=700000.0, limit=500000.0,
                                    values={"dump": "Escombrera norte", "value": 700000.0, "limit": 500000.0, "place": "X 500100, Y 4400100"})
        self.assertEqual((finding.severity, finding.needs_confirmation, finding.period), ("warning", True, ""))
        self.assertIn("Escombrera norte", finding.text())
        self.assertIn("Escombrera norte", finding.text("en"))
        self.assertFalse(model.DumpFinding(model.FindingCode.DEPRESSION, "DMP-001").needs_confirmation)
        with self.assertRaises(TypeError):
            finding.values["dump"] = "otro"  # type: ignore[index]
        for code in ("des.dump_perimeter_cut", "des.dump_hole_capacity_end", "des.pit_empty", "res.balance_deficit", "nada"):
            with self.subTest(code=code), self.assertRaises(ValueError):
                model.DumpFinding(code, "DMP-001")
        with self.assertRaises(ValueError):
            model.DumpFinding(model.FindingCode.DEPRESSION, "PLT-001")
        with self.assertRaises(TypeError):
            model.DumpFinding(model.FindingCode.DEPRESSION, "DMP-001", place=(1.0, 2.0, 3.0))  # type: ignore[arg-type]

    def test_an_outcome_holds_the_window_with_read_only_arrays_and_the_capacity(self) -> None:
        """RF-031-03, 04, 06 (A2 a A6): el resultado lleva la ventana de trabajo, la superficie y la huella en ella (de solo lectura y de su forma), la curva, las depresiones, lo que quitan las zonas y
        los hallazgos; su capacidad es la del último punto y los hallazgos que piden confirmación se separan."""
        window = (slice(5, 15), slice(6, 18))
        curve = (model.CapacityPoint(1010.0, 100.0, 10.0, 10.0, 1), model.CapacityPoint(1020.0, 250.0, 20.0, 20.0, 2))
        capped = model.DumpFinding(model.FindingCode.CAP_AREA, "DMP-001")
        other = model.DumpFinding(model.FindingCode.CREST_DEFAULT, "DMP-001")
        surface = np.full((10, 12), 1000.0)
        outcome = model.DumpOutcome("DMP-001", window, surface, surface > 0, curve=curve, findings=(other, capped), notices=(preview.Notice("des.dump_stage_empty", {"dump": "A", "period": "p1"}),))
        self.assertEqual(outcome.capacity_m3, 250.0)
        self.assertEqual(outcome.to_confirm, (capped,))
        self.assertFalse(outcome.surface.flags.writeable or outcome.footprint.flags.writeable)
        self.assertEqual((outcome.surface.shape, outcome.window), ((10, 12), window))
        with self.assertRaises(ValueError):
            model.DumpOutcome("DMP-001", window, np.zeros((9, 12)), np.zeros((10, 12), dtype=bool))
        with self.assertRaises(ValueError):
            model.DumpOutcome("DMP-001", (slice(5, 5), slice(0, 3)), np.zeros((0, 3)), np.zeros((0, 3), dtype=bool))
        with self.assertRaises(TypeError):
            model.DumpOutcome("DMP-001", window, surface, surface > 0, curve=(1.0,))  # type: ignore[arg-type]


class JobTest(unittest.TestCase):
    """``DumpJob``: todo lo leído y nada del proyecto."""

    def test_a_job_holds_read_only_arrays_of_the_whole_grid_and_nothing_of_the_project(self) -> None:
        """RF-031-01, RF-031-07 (plan 031 §5.3.1): el trabajo lleva la rejilla, el apoyo, el perfil, el perímetro, las máscaras y las zonas como arrays **de la rejilla entera y de solo lectura**, y
        ningún campo de proyecto, ruta o versión; el array de quien lo entrega no cambia de banderas."""
        support = np.full(make_grid().shape, dd.GROUND_M)
        zone = model.RestrictionZone("huerta", dd.rect_mask(dd.Rect(40.0, 40.0, 70.0, 80.0), dd.FLAT_ROWS, dd.FLAT_COLS, dd.CELL_M))
        job = make_job(support=support, zones=(zone,), min_thickness_m=0.02)
        self.assertEqual((job.code, job.periods, job.min_thickness_m), ("DMP-001", (), 0.02))
        for name in ("support", "fill_allowed", "untouchable"):
            self.assertFalse(getattr(job, name).flags.writeable, name)
            self.assertEqual(getattr(job, name).shape, job.grid.shape)
        self.assertTrue(support.flags.writeable)
        self.assertFalse(job.zones[0].mask.flags.writeable)
        self.assertEqual(len(job.perimeters), 1)
        self.assertFalse(job.perimeters[0][0].flags.writeable)
        forbidden = {"project", "conn", "path", "version", "operation"}
        self.assertFalse(forbidden & {item.name for item in dataclasses.fields(job)})
        with self.assertRaises(dataclasses.FrozenInstanceError):
            job.min_thickness_m = 1.0  # type: ignore[misc]

    def test_what_does_not_fit_is_a_programming_error(self) -> None:
        """RF-031-01: la preparación ya rechazó con la capa, el destino, el campo y el valor; aquí un array de otra forma, un perfil que no es el de la spec, un tipo que no es el suyo, una zona repetida o
        un perímetro vacío son ``TypeError`` o ``ValueError``."""
        grid = make_grid()
        small = np.zeros((3, 3))
        cases: list[tuple[str, dict[str, Any], type[Exception]]] = [
            ("apoyo de otra forma", {"support": small}, ValueError),
            ("máscara de otra forma", {"fill_allowed": np.ones((3, 3), dtype=bool)}, ValueError),
            ("perfil de otro código", {"profile": make_profile("otro")}, ValueError),
            ("perfil que no es un perfil", {"profile": "expl"}, TypeError),
            ("rejilla que no es una rejilla", {"grid": (1, 2)}, TypeError),
            ("spec que no es una spec", {"spec": {"code": "DMP-001"}}, TypeError),
            ("zonas repetidas", {"zones": (model.RestrictionZone("z", np.zeros(grid.shape, dtype=bool)), model.RestrictionZone("z", np.zeros(grid.shape, dtype=bool)))}, ValueError),
            ("zona de otra forma", {"zones": (model.RestrictionZone("z", np.zeros((3, 3), dtype=bool)),)}, ValueError),
            ("sin perímetro", {"perimeters": ()}, ValueError),
            ("espesor mínimo negativo", {"min_thickness_m": -0.1}, ValueError),
            ("zona que no es una zona", {"zones": ("z",)}, TypeError),
        ]
        for label, changes, kind in cases:
            with self.subTest(label), self.assertRaises(kind):
                make_job(**changes)
        with self.assertRaises(ValueError):
            model.RestrictionZone("z", np.zeros(grid.shape, dtype=np.uint8))
        with self.assertRaises(ValueError):
            model.RestrictionZone(" ", np.zeros(grid.shape, dtype=bool))

    def test_a_hole_carries_the_support_of_each_period_and_an_outside_dump_does_not(self) -> None:
        """RF-031-18, D-11: un relleno de hueco lleva el apoyo de cada periodo, en su orden y sin repetir, de la forma de la rejilla; una escombrera exterior no lleva apoyos por periodo."""
        grid = make_grid()
        supports = tuple(model.PeriodSurface(period, np.full(grid.shape, 1000.0 - depth), f"Excavación {period}") for period, depth in (("p1", 10.0), ("p2", 20.0)))
        hole = make_job(make_spec(kind="hole", max_crown_m=997.0), hole_supports=supports)
        self.assertEqual(hole.periods, ("p1", "p2"))
        self.assertEqual(hole.hole_support("p2").name, "Excavación p2")
        self.assertFalse(hole.hole_support("p1").surface.flags.writeable)
        with self.assertRaises(KeyError):
            hole.hole_support("p3")
        with self.assertRaises(ValueError):
            make_job(make_spec(kind="hole", max_crown_m=997.0))  # sin apoyos
        with self.assertRaises(ValueError):
            make_job(hole_supports=supports)  # un exterior no los lleva
        with self.assertRaises(ValueError):
            make_job(make_spec(kind="hole"), hole_supports=(supports[0], supports[0]))
        with self.assertRaises(ValueError):
            make_job(make_spec(kind="hole"), hole_supports=(model.PeriodSurface("p1", np.zeros((3, 3))),))
        with self.assertRaises(ValueError):
            model.PeriodSurface("p1", np.zeros(4))
        with self.assertRaises(ValueError):
            model.PeriodSurface(" ", np.zeros((3, 3)))

    def test_the_confirmations_belong_to_the_dump_and_are_found_by_cap(self) -> None:
        """RF-031-06: las confirmaciones del trabajo son del destino y de un tope cada una; se buscan por tope."""
        confirm = make_confirmation(cap="area_m2", value=60000.0)
        job = make_job(confirmations=(confirm,))
        self.assertIs(job.confirmation("area_m2"), confirm)
        self.assertIsNone(job.confirmation("volume_m3"))
        with self.assertRaises(ValueError):
            make_job(confirmations=(make_confirmation(dump="DMP-002"),))
        with self.assertRaises(ValueError):
            make_job(confirmations=(confirm, confirm))

    def test_sinks_are_polygons_or_nothing(self) -> None:
        """RF-031-08, H-15: los sumideros son partes de polígonos o ``None`` (sin ellos, solo desagua el borde del dato)."""
        self.assertIsNone(make_job().sinks)
        found = make_job(sinks=square(500100.0, 4400100.0, 20.0)).sinks
        self.assertEqual(found[0][0].shape, (4, 2))
        with self.assertRaises(ValueError):
            make_job(sinks=())


class StageTest(unittest.TestCase):
    """RF-031-17, RF-031-18, RF-031-24: el estado de los destinos al final de los periodos."""

    def jobs(self) -> tuple[Any, Any]:
        return make_job(make_spec("DMP-001")), make_job(make_spec("DMP-002", name="Escombrera sur", priority=2))

    def test_a_row_asks_with_three_fields_and_the_calculation_completes_it(self) -> None:
        """RF-031-17 (A13): el balance pide con el destino, el periodo y el volumen acumulado; el cálculo la completa con el ancla, el desplazamiento δ, el área, la altura máxima y la coronación; un
        destino sin nada colocado no da superficie y no los lleva."""
        asked = model.StageRow("DMP-001", "p2", 150000.0)
        self.assertEqual((asked.done, asked.key), (False, ("DMP-001", "p2")))
        self.assertTrue(all(getattr(asked, attr) is None for attr in model.STAGE_OUTPUTS))
        done = dataclasses.replace(asked, anchor_m=1030.0, shift_m=4.5, area_m2=52000.0, height_max_m=25.0, crown_m=1025.0)
        self.assertTrue(done.done)
        self.assertEqual(model.StageRow("DMP-001", "p1", 0.0).volume_m3, 0.0)
        for args in (("PLT-001", "p1", 1.0), ("DMP-001", " ", 1.0), ("DMP-001", "p1", -1.0), ("DMP-001", "p1", float("nan"))):
            with self.subTest(args=args), self.assertRaises(ValueError):
                model.StageRow(*args)
        with self.assertRaises(ValueError):
            model.StageRow("DMP-001", "p1", 1.0, shift_m=-1.0)
        with self.assertRaises(TypeError):
            model.StageRow("DMP-001", "p1", "5")  # type: ignore[arg-type]

    def test_a_stage_job_holds_the_dumps_the_rows_of_the_balance_and_the_excavations(self) -> None:
        """RF-031-17, RF-031-24 (plan 031 §5.3.1): el trabajo lleva los destinos (de la misma rejilla), las filas del balance (``bl`` las pasa: ``design`` no importa ``reserves``), los periodos en su
        orden y, si hay un plan de la 022, la excavación de cada periodo; los periodos posteriores a uno se piden por su orden."""
        first, second = self.jobs()
        grid = first.grid
        rows = (model.StageRow("DMP-001", "p1", 100000.0), model.StageRow("DMP-001", "p2", 180000.0), model.StageRow("DMP-002", "p2", 20000.0))
        excavations = (model.PeriodSurface("p2", np.full(grid.shape, 990.0)), model.PeriodSurface("p3", np.full(grid.shape, 980.0)))
        job = model.StageJob((first, second), rows, ("p1", "p2", "p3"), excavations)
        self.assertEqual((job.grid, job.dump("DMP-002").spec.name, job.later_periods("p1"), job.later_periods("p3")), (grid, "Escombrera sur", ("p2", "p3"), ()))
        self.assertEqual(job.excavations[0].surface.shape, grid.shape)
        self.assertEqual(model.StageJob((first,), (), ("p1",)).excavations, ())  # sin plan de la 022 no hay excavaciones: nada que comprobar
        with self.assertRaises(KeyError):
            job.dump("DMP-009")
        with self.assertRaises(ValueError):
            job.later_periods("p9")

    def test_what_does_not_fit_is_a_programming_error(self) -> None:
        """RF-031-17: una fila de un destino o de un periodo que no están, una fila o un destino repetido, un estado sin destinos, destinos de otra rejilla y una excavación de otra forma o de un periodo
        que no está son errores del programa."""
        first, second = self.jobs()
        other_grid = grid_mod.Grid(500000.0, 4400000.0 + 90 * dd.CELL_M, dd.CELL_M, dd.CELL_M, 90, 90)
        shape = other_grid.shape
        elsewhere = make_job(make_spec("DMP-003", priority=3), grid=other_grid, support=np.full(shape, dd.GROUND_M), fill_allowed=np.ones(shape, dtype=bool), untouchable=np.zeros(shape, dtype=bool))
        row = model.StageRow("DMP-001", "p1", 1.0)
        cases: list[tuple[str, tuple[Any, ...], type[Exception]]] = [
            ("fila de un destino que no está", ((first,), (model.StageRow("DMP-002", "p1", 1.0),), ("p1",)), ValueError),
            ("fila de un periodo que no está", ((first,), (model.StageRow("DMP-001", "p9", 1.0),), ("p1",)), ValueError),
            ("fila repetida", ((first,), (row, row), ("p1",)), ValueError),
            ("destino repetido", ((first, first), (), ("p1",)), ValueError),
            ("sin destinos", ((), (), ("p1",)), ValueError),
            ("periodo repetido", ((first,), (), ("p1", "p1")), ValueError),
            ("destinos de otra rejilla", ((first, elsewhere), (), ("p1",)), ValueError),
            ("excavación de un periodo que no está", ((first,), (), ("p1",), (model.PeriodSurface("p9", np.zeros(first.grid.shape)),)), ValueError),
            ("excavación de otra forma", ((first,), (), ("p1",), (model.PeriodSurface("p1", np.zeros((3, 3))),)), ValueError),
            ("destino que no es un trabajo", (("DMP-001",), (), ("p1",)), TypeError),
            ("fila que no es una fila", ((first,), ("DMP-001/p1",), ("p1",)), TypeError),
        ]
        for label, args, kind in cases:
            with self.subTest(label), self.assertRaises(kind):
                model.StageJob(*args)
        del second

    def test_an_outcome_finds_its_rows_and_keeps_findings_that_never_declare_anything(self) -> None:
        """RF-031-17, RF-031-24, D-4: el resultado lleva las filas completas, las rejillas escritas (con su ventana), los hallazgos (un destino que pisa el corte de un periodo posterior: solo un aviso) y
        las cifras; no repite una fila ni una rejilla."""
        done = model.StageRow("DMP-001", "p2", 150000.0, 1030.0, 4.5, 52000.0, 25.0, 1025.0)
        digest = import_geoblender("core.content.encoder").ContentDigest("a" * 64, "b" * 64, "gbch/1", "gis.geotiff@1")
        grid = model.StageGrid("DMP-001", "p2", (slice(2, 40), slice(3, 50)), "des_dst_dmp_001_p2.tif", digest)
        finding = model.DumpFinding(model.FindingCode.STAGE_OVER_CUT, "DMP-001", "p1", (500100.0, 4400100.0), 900.0, 4500.0)
        outcome = model.StageOutcome((done,), (grid,), (finding,))
        self.assertIs(outcome.row("DMP-001", "p2"), done)
        self.assertEqual((outcome.findings[0].period, outcome.findings[0].volume_m3), ("p1", 4500.0))
        self.assertEqual(str(grid.path), "des_dst_dmp_001_p2.tif")
        with self.assertRaises(KeyError):
            outcome.row("DMP-001", "p1")
        with self.assertRaises(ValueError):
            model.StageOutcome((done, done))
        with self.assertRaises(ValueError):
            model.StageOutcome((done,), (grid, grid))
        with self.assertRaises(ValueError):
            model.StageGrid("DMP-001", "p2", (slice(5, 5), slice(0, 2)), "x.tif", digest)
        with self.assertRaises(TypeError):
            model.StageOutcome((done,), findings=("aviso",))  # type: ignore[arg-type]


class ArchitectureTest(unittest.TestCase):
    """El módulo es de dominio: no importa ``reserves``, ``bl`` ni ``bpy`` (lo comprueba ``test_dump_architecture_031``)."""

    def test_the_module_exports_what_it_defines(self) -> None:
        """HT-1: todo lo que nombran el plan (§5.1 y §5.3.1) y las notas de ``tasks.md`` está en ``__all__`` y cada nombre existe."""
        needed = {"DumpSpec", "DumpKind", "CapacityPoint", "DumpFinding", "Depression", "LostByZone", "StageRow", "DumpConfirmation", "DumpJob", "StageJob", "StageOutcome", "DumpCode"}
        self.assertLessEqual(needed, set(model.__all__))
        for name in model.__all__:
            self.assertTrue(hasattr(model, name), name)
        self.assertEqual(len(model.__all__), len(set(model.__all__)))
        shown: Mapping[str, Any] = {name: getattr(model, name) for name in model.__all__ if dataclasses.is_dataclass(getattr(model, name))}
        for name, item in shown.items():
            self.assertTrue(item.__dataclass_params__.frozen, f"{name} es inmutable")  # type: ignore[attr-defined]


if __name__ == "__main__":
    unittest.main()
