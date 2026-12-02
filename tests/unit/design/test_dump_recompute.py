# SPDX-License-Identifier: GPL-3.0-or-later
"""Recalcular y reproducir el destino del estéril, **sin proyecto** (spec 031, T20; HU-031-1; RF-031-01 y 06; RF-015-02, 15 y 16; RF-009-11; plan 031 §5.2.3 y §5.3.2).

Lo puro de ``design.dump_store`` que repite una operación hecha: la **petición** que salta de los ajustes y de los parámetros de la entidad (la inversa de ``dump_settings`` y ``dump_values``, con el
orden de los periodos de un relleno de hueco), la comprobación de que los parámetros que anotó la operación al empezar son los que leyó el cálculo (``des.input_changed``), **el trabajo de lo
congelado** (``frozen_job``: el mismo ``DumpJob`` que ensambla la preparación, sin proyecto) y el enganche de ``store.recompute_run`` y de ``design.reproduce`` (el estado por periodo sigue sin cálculo:
es de la T23). Sobre el proyecto (recalcular, la cascada, congelar y reproducir bit a bit) es del hito ``milestone_dump_recompute``. Esta prueba **no** cita RF-031-13: lo cubre el hito (y el balance,
la T22).
"""

from __future__ import annotations

import dataclasses
import types
import unittest
from typing import Any
from unittest import mock

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design import test_dump_domain as td
from tests.unit.design.test_dump_prepare import BENCH, CODE, E_M, KEY, LAYER, assemble, make_layer, make_masks, request, square, values_of

store = import_geoblender("design.dump_store")
design_store = import_geoblender("design.store")
design_reproduce = import_geoblender("design.reproduce")
dump_model = import_geoblender("design.dump_model")
messages = import_geoblender("design.messages")
model = import_geoblender("design.model")
params = import_geoblender("design.params")
provenance = import_geoblender("design.provenance")
recompute_mod = import_geoblender("core.provenance.recompute")
versions_reproduce = import_geoblender("core.versions.reproduce")

DesignError = messages.DesignError
START = "gis_dtm_x"
GROUP = "Escombrera norte"


def settings_of(asked: Any, group: str = GROUP) -> dict[str, Any]:
    return store.dump_settings(asked, CODE, group)


def flat(asked: Any, *, start: str = START, periods: tuple[tuple[str, str], ...] = (), thickness: float = E_M) -> dict[str, Any]:
    """Los parámetros congelados de la operación de ``asked`` (clave completa → valor): los de la entidad, los cinco del perfil y el espesor mínimo, y el apoyo de cada periodo."""
    found: dict[str, Any] = {params.entity_key(CODE, key): value for key, value in store.dump_values(asked, CODE, start_ref=start).items()}
    for key, value in BENCH.items():
        found[params.bench_key(asked.profile, model.BenchParam(key))] = value
    found[params.VERIFY_MIN_THICKNESS] = thickness
    for period, name in periods:
        found[params.dump_support_key(CODE, period)] = name
    return found


class RequestTest(unittest.TestCase):
    """RF-031-01, RF-015-02: la petición que repite el recálculo es la que creó la operación (los ajustes y los parámetros de la entidad dicen todo lo que hace falta)."""

    def test_the_request_is_the_inverse_of_the_settings_and_the_values(self) -> None:
        """RF-031-01: con todo lo opcional declarado, ``dump_request`` da la petición de la que salieron los ajustes y los valores (con el grupo y el campo de los nombres de los ajustes)."""
        asked = request(closing="volume", target_volume_m3=1.0e5, max_crown_m=1030.0, max_area_m2=9.0e4, max_volume_m3=2.0e6, min_crest_distance_m=7.0, sinks="gis_fea_s", support="gis_dtm_apoyo",
                        name_field="nombre", group=GROUP)
        again = store.dump_request(settings_of(asked), values_of(asked))
        self.assertEqual(again, dataclasses.replace(asked, start="gis_dtm_x"))
        bare = request()
        self.assertEqual(store.dump_request(settings_of(bare), values_of(bare)), dataclasses.replace(bare, start="gis_dtm_x", group=GROUP))

    def test_what_is_not_declared_stays_without_value(self) -> None:
        """RF-031-01, D-6 a D-8: lo que la persona no declaró (cota máxima, topes, volumen, distancia a la cresta, sumideros) no sale con un valor por defecto de la petición repetida."""
        again = store.dump_request(settings_of(request()), values_of(request()))
        for field in ("max_crown_m", "target_volume_m3", "max_area_m2", "max_volume_m3", "min_crest_distance_m", "sinks", "support"):
            self.assertIsNone(getattr(again, field), field)
        self.assertEqual(again.period_supports, ())

    def test_a_hole_keeps_the_order_of_its_periods_whatever_the_order_of_the_rows(self) -> None:
        """RF-031-18: los periodos de un relleno de hueco salen **en el orden en que se declararon** (el último es la excavación final), no en el de las filas de los parámetros ni el alfabético."""
        periods = (("mar", "gis_exc_marzo"), ("ene", "gis_exc_enero"), ("feb", "gis_exc_febrero"))
        asked = request(kind="hole", max_crown_m=1000.0, period_supports=periods)
        settings = settings_of(asked)
        self.assertEqual(settings["periods"], ["mar", "ene", "feb"])
        rows = {"feb": "gis_exc_febrero", "ene": "gis_exc_enero", "mar": "gis_exc_marzo"}
        self.assertEqual(store.period_supports_in(settings, rows), periods)
        self.assertEqual(store.dump_request(settings, values_of(asked), store.period_supports_in(settings, rows)).period_supports, periods)

    def test_the_settings_of_an_exterior_dump_do_not_change(self) -> None:
        """RF-031-01: un destino exterior no anota periodos: los ajustes son los de siempre (nombre, código y los campos de su capa)."""
        self.assertEqual(settings_of(request()), {"name": "Escombrera norte", "code": CODE, "fields": {"name_field": None, "group": GROUP}})

    def test_a_period_row_without_its_period_in_the_settings_is_still_read(self) -> None:
        """RF-031-18: unos ajustes sin la lista de periodos (los de antes de la T20) dan los periodos de las filas, por su orden de llegada."""
        settings = {"name": "x", "code": CODE, "fields": {"name_field": None, "group": GROUP}}
        self.assertEqual(store.period_supports_in(settings, {"b": "gis_b", "a": "gis_a"}), (("b", "gis_b"), ("a", "gis_a")))

    def test_a_listed_period_without_its_row_is_refused(self) -> None:
        """RF-031-18: un periodo de los ajustes sin la fila de su apoyo es un error del programa (la entidad perdió un parámetro): no se inventa su superficie."""
        with self.assertRaises(ValueError) as caught:
            store.period_supports_in({"periods": ["p1", "p2"]}, {"p1": "gis_a"})
        self.assertIn("p2", str(caught.exception))


class RecordedTest(unittest.TestCase):
    """RF-013-17, D-14, RF-015-02: los parámetros que anotó la operación al empezar son los que leyó el cálculo."""

    @staticmethod
    def prepared(asked: Any | None = None) -> Any:
        found = request() if asked is None else asked
        return types.SimpleNamespace(code=CODE, values=values_of(found), period_rows=(), min_thickness_m=E_M, job=types.SimpleNamespace(profile=types.SimpleNamespace(
            code=found.profile, height_m=BENCH["height_m"], face_deg=BENCH["face_deg"], berm_m=BENCH["berm_m"], anchor_m=BENCH["anchor_m"], mesh_factor=1.0)))

    @staticmethod
    def handle(**rows: Any) -> Any:
        return types.SimpleNamespace(params=tuple(types.SimpleNamespace(key=key, value=value) for key, value in rows.items()))

    def test_the_same_parameters_pass_and_a_changed_one_is_refused_with_its_key(self) -> None:
        prepared = self.prepared()
        good = {KEY + "priority": 1, KEY + "spill_m": 0.0, params.VERIFY_MIN_THICKNESS: E_M, params.bench_key("expl", model.BenchParam.HEIGHT): BENCH["height_m"]}
        store._check_recorded(self.handle(**good), prepared)  # noqa: SLF001
        for key, value in ((KEY + "spill_m", 5.0), (params.VERIFY_MIN_THICKNESS, 0.5), (params.bench_key("expl", model.BenchParam.FACE), 55.0)):
            with self.subTest(key=key):
                with self.assertRaises(DesignError) as caught:
                    store._check_recorded(self.handle(**{**good, key: value}), prepared)  # noqa: SLF001
                self.assertEqual((caught.exception.code, caught.exception.value), ("des.input_changed", key))

    def test_the_support_of_a_period_is_checked_too(self) -> None:
        asked = request(kind="hole", max_crown_m=1000.0, period_supports=(("p1", "gis_exc_1"),))
        prepared = self.prepared(asked)
        prepared.period_rows = ((params.dump_support_key(CODE, "p1"), "p1", "gis_exc_1"),)
        store._check_recorded(self.handle(**{params.dump_support_key(CODE, "p1"): "gis_exc_1"}), prepared)  # noqa: SLF001
        with self.assertRaises(DesignError):
            store._check_recorded(self.handle(**{params.dump_support_key(CODE, "p1"): "gis_exc_otra"}), prepared)  # noqa: SLF001

    def test_a_recorded_parameter_the_calculation_does_not_read_is_not_compared(self) -> None:
        """Un parámetro que anotó la operación y el cálculo no lee (el nombre) no se compara: renombrar no obliga a repetir."""
        store._check_recorded(self.handle(**{KEY + "name": "Otro nombre"}), self.prepared())  # noqa: SLF001


class FrozenJobTest(unittest.TestCase):
    """RF-009-11, RF-031-01: el trabajo de lo congelado es el de la preparación (el mismo ensamblado, sin proyecto)."""

    @staticmethod
    def same(first: Any, second: Any) -> None:
        for name in ("spec", "profile", "grid", "min_thickness_m", "confirmations"):
            assert repr(getattr(first, name)) == repr(getattr(second, name)), name
        for name in ("support", "fill_allowed", "untouchable"):
            assert np.array_equal(getattr(first, name), getattr(second, name), equal_nan=getattr(first, name).dtype.kind == "f"), name
        assert len(first.perimeters) == len(second.perimeters)
        for one, other in zip(first.perimeters, second.perimeters, strict=True):
            assert all(np.array_equal(a, b) for a, b in zip(one, other, strict=True))
        assert [(zone.code, bool(np.array_equal(zone.mask, other.mask))) for zone, other in zip(first.zones, second.zones, strict=True)] == [(zone.code, True) for zone in first.zones]
        assert [(item.period, item.name) for item in first.hole_supports] == [(item.period, item.name) for item in second.hole_supports]

    def test_an_exterior_dump_gives_the_job_of_the_preparation(self) -> None:
        grid = td.make_grid()
        masks = make_masks(grid, no_fill={"huerta": td.zone_mask(dd.Rect(80.0, 80.0, 110.0, 110.0))}, untouchable=td.zone_mask(dd.Rect(30.0, 30.0, 50.0, 50.0)))
        layer = make_layer([square("Escombrera norte", dd.PERIMETER), square("Sur", dd.Rect(300.0, 300.0, 320.0, 320.0))])
        asked = request(max_crown_m=1030.0, max_area_m2=9.0e4)
        made = assemble(asked, layer=layer, masks=masks)
        found = store.frozen_job(settings_of(asked, GROUP), flat(asked), grid=grid, start=dd.flat_terrain(), layer=layer, masks=masks)
        self.same(found.job, made.job)
        self.assertEqual(found.hashes, made.hashes)
        self.assertEqual((found.group, found.window), (made.group, made.window))

    def test_the_sinks_the_confirmations_and_a_hole_with_its_periods_come_from_what_was_frozen(self) -> None:
        grid = td.make_grid()
        masks = make_masks(grid)
        first, second = dd.flat_terrain(), dd.flat_terrain() - 5.0
        sinks = make_layer([("Salida", (square("Salida", dd.Rect(10.0, 10.0, 14.0, 14.0))[1][0],))])
        asked = request(kind="hole", max_crown_m=1000.0, sinks="gis_fea_s", period_supports=(("p2", "Excavación 2"), ("p1", "Excavación 1")))
        settings = {**settings_of(asked), store.CAPS_CONFIRMED: [dump_model.DumpConfirmation(CODE, "area_m2", 1.0, "x", "Samuel (IMGA)", "2026-11-29T10:00:00Z").settings()]}
        made = assemble(asked, masks=masks, sinks=sinks, periods=(("p2", "Excavación 2", second), ("p1", "Excavación 1", first)), confirmations=store.confirmed_in(settings))
        found = store.frozen_job(settings, flat(asked, periods=(("p1", "Excavación 1"), ("p2", "Excavación 2"))), grid=grid, start=dd.flat_terrain(), layer=make_layer([square("Escombrera norte", dd.PERIMETER)]),
                                 masks=masks, sinks=sinks, periods={"Excavación 1": first, "Excavación 2": second})
        self.same(found.job, made.job)
        self.assertEqual([(item.period, item.name) for item in found.job.hole_supports], [("p2", "Excavación 2"), ("p1", "Excavación 1")])
        self.assertEqual(found.job.confirmations, store.confirmed_in(settings))
        self.assertEqual(len(found.job.confirmations), 1)
        self.assertIsNotNone(found.job.sinks)

    def test_a_missing_value_is_the_error_of_the_program_not_a_default(self) -> None:
        """RF-031-02: lo congelado sin un valor que la operación leyó (el espesor mínimo) no se completa con uno por defecto: error claro."""
        asked = request()
        values = flat(asked)
        del values[params.VERIFY_MIN_THICKNESS]
        with self.assertRaises((KeyError, ValueError)):
            store.frozen_job(settings_of(asked), values, grid=td.make_grid(), start=dd.flat_terrain(), layer=make_layer([square("Escombrera norte", dd.PERIMETER)]), masks=make_masks(td.make_grid()))


class WiringTest(unittest.TestCase):
    """RF-008-26, RF-009-11: ``recompute_run`` repite ``des.dump`` y ``design.reproduce`` lo reproduce; el estado por periodo sigue sin cálculo (T23)."""

    def test_recompute_run_hands_a_dump_to_its_own_recompute(self) -> None:
        with mock.patch.object(store, "recompute_dump", return_value=("handle", "steps")) as called:
            with mock.patch.object(design_store, "_refuse_retired_support"):
                request_ = recompute_mod.RecomputeRequest(object(), "uid", provenance.DUMP, {}, (), (), version="uid-v1")
                self.assertEqual(design_store.recompute_run(request_, budget_s=0.1), ("handle", "steps"))
        called.assert_called_once()
        self.assertIs(called.call_args.args[0], request_)
        self.assertEqual(called.call_args.kwargs["budget_s"], 0.1)

    def test_the_stage_is_recomputed_by_its_own_function_and_checks_its_settings_before_touching_the_project(self) -> None:
        """RF-031-17, RF-008-26 (T23): ``recompute_run`` de ``des.dump_stage`` es el de ``dump_stage_store.recompute_stage`` (nunca el de un escalonado) y comprueba unos ajustes que no son los de su tipo
        (``ValueError``) **antes de tocar el proyecto**; lo que da por bueno un apoyo retirado no es suyo (no deja una superficie en la que apoyar nada)."""
        request_ = recompute_mod.RecomputeRequest(object(), "uid", provenance.DUMP_STAGE, {}, (), ())
        with self.assertRaises(ValueError):
            design_store.recompute_run(request_)
        with mock.patch.object(import_geoblender("design.dump_stage_store"), "recompute_stage", return_value=("handle", "steps")) as called:
            self.assertEqual(design_store.recompute_run(request_, budget_s=0.1), ("handle", "steps"))
        self.assertEqual(called.call_args.kwargs["budget_s"], 0.1)
        with self.assertRaises(ValueError):
            design_store.recompute_run(request_, released=(provenance.ReleasedSupport("PLT-001", "motivo", "yo", "2026-11-29"),))

    def test_recompute_dump_checks_what_it_is_given(self) -> None:
        with self.assertRaises(TypeError):
            store.recompute_dump("petición")
        with self.assertRaises(ValueError):
            store.recompute_dump(recompute_mod.RecomputeRequest(object(), "uid", "des.quarry", {}, (), ()))

    def test_reproduce_dump_checks_the_request(self) -> None:
        with self.assertRaises(TypeError):
            design_reproduce.reproduce_dump("petición")
        with self.assertRaises(ValueError):
            design_reproduce.reproduce_dump(versions_reproduce.ReproduceRequest("des.quarry", {}, (), {}, ".", None))

    def test_the_two_types_of_the_031_are_registered_to_be_reproduced(self) -> None:
        self.assertIn(provenance.DUMP, provenance.DUMP_REPRODUCIBLE)


if __name__ == "__main__":
    unittest.main()
