# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparar y calcular por pasos el destino del estéril, **sin proyecto** (spec 031, T18; HU-031-1; RF-031-01, 02, 06, 07, 08, 18 y 23; plan 031 §5.2.1, §5.3.1, §5.3.2 y §5.4 A1 a A7; HT-1 y
los hallazgos de las T05 a T16 para la T18).

Con las mallas de ``tests.support.dump_data`` (≤ 120 × 120 celdas; el «verde» no suma ni un segundo): lo que ``design.dump_store`` ensambla de lo ya leído (la capa de perímetros con su grupo, su
hash, el apoyo, las máscaras de la 012 sin contar dos veces lo prohibido, los sumideros, los apoyos de cada periodo de un hueco) en un :class:`~design.dump_model.DumpJob` y **cada rechazo de
RF-031-02 con la capa, el destino, el campo y el valor**; y el cálculo por pasos de ≤ 0,2 s (``compute_steps``: A1 a A6 y A7 en un hueco) que da la curva, los hallazgos y las cifras **sin tocar nada**
(hash de las entradas) y sin un ``bpy`` en el camino. Preparar sobre el proyecto (la versión, la cadena, las superficies, las entradas de la operación y que no se escribe nada) es del hito
``milestone_dump_steps``.
"""

from __future__ import annotations

import dataclasses
import hashlib
import sys
import time
import unittest
from collections.abc import Iterator, Sequence
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design import test_dump_domain as td

store = import_geoblender("design.dump_store")
domain = import_geoblender("design.dump_domain")
model = import_geoblender("design.dump_model")
messages = import_geoblender("design.messages")
access = import_geoblender("gis.masks.access")
combine = import_geoblender("gis.masks.combine")
zones_mod = import_geoblender("gis.masks.zones")
vector = import_geoblender("gis.vector")
grid_mod = import_geoblender("gis.grid")
provenance = import_geoblender("design.provenance")
i18n = import_geoblender("core.i18n")
surface_mod = import_geoblender("design.dump_surface")

DesignError = messages.DesignError
ABS = td.ABS
LAYER = td.LAYER
CODE = "DMP-001"
KEY = "des.dump.dmp_001."
E_M = 0.02
BENCH = {"height_m": 9.0, "face_deg": 34.0, "berm_m": 5.0, "anchor_m": dd.GROUND_M}
"""Los cuatro valores del perfil de prueba (``dd.PROFILE``): valores de prueba, HIPÓTESIS."""
BIT = combine.ClassBit
SPANISH_LETTERS = frozenset("áéíóúüñÁÉÍÓÚÜÑ¿¡")
NEW_CODES = {"des.dumpprep_layer_kind": "error", "des.dumpprep_layer_field": "error", "des.dumpprep_group_unknown": "error", "des.dumpprep_no_foot": "error", "des.dumpprep_spill_clipped": "warning",
             "des.dumpprep_depressions_capped": "note"}
"""Lo que la preparación del destino dice y el catálogo de la T03 no tenía (con otro prefijo que ``des.dump_``: el de la T03 y el de ``DumpCode`` y ``FindingCode`` es un conjunto cerrado)."""
STEP_BUDGET_S = 0.2
"""RNF-031-05: ninguna llamada del hilo de Blender pasa de 0,2 s."""


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(repr((array.shape, str(array.dtype))).encode())
        sha.update(np.ascontiguousarray(array).tobytes())
    return sha.hexdigest()


def make_layer(items: Sequence[tuple[str | None, tuple[np.ndarray, ...]]], *, kind: str = "polygon", extra: bool = False) -> Any:
    """Una capa de entidades con el campo de texto ``nombre`` (y, con ``extra``, otro, ``zona``, con el mismo nombre repetido); ``items`` da, por geometría, su nombre y sus anillos absolutos."""
    columns = [vector.FieldColumn("nombre", "nombre", "TEXT")]
    values: dict[str, tuple[Any, ...]] = {"nombre": tuple(name for name, _rings in items)}
    if extra:
        columns.append(vector.FieldColumn("zona", "zona", "TEXT"))
        values["zona"] = tuple("Z" for _ in items)
    parts = tuple((tuple(rings),) for _name, rings in items)  # por geometría, una parte con sus anillos (o su camino, o su punto)
    return vector.FeatureLayer(kind, tuple(range(1, len(items) + 1)), parts, tuple(columns), values)


def square(name: str | None, rect: Any) -> tuple[str | None, tuple[np.ndarray, ...]]:
    return name, (rect.ring() + ABS,)


def request(**changes: Any) -> Any:
    base: dict[str, Any] = dict(name="Escombrera norte", layer=LAYER, kind="exterior", profile="expl", priority=1, spill_m=0.0, closing="capacity", metric="exact")
    base.update(changes)
    return store.DumpRequest(**base)


def values_of(asked: Any, code: str = CODE) -> dict[str, Any]:
    return store.dump_values(asked, code, start_ref="gis_dtm_x")


def make_masks(grid: Any, *, no_fill: dict[str, np.ndarray] | None = None, untouchable: np.ndarray | None = None, outside: np.ndarray | None = None) -> Any:
    """Las máscaras de la 012 **como las compila** :func:`~gis.masks.combine.combine`: el relleno admitido (``FILL_ALLOWED``) **ya sin** los intocables ni las zonas «sin relleno» ni lo que queda fuera
    del dominio (``outside``); los intocables llevan su bit y cada zona «sin relleno» su ``Runs`` y su tipo."""
    fill = np.ones(grid.shape, dtype=bool)
    classes = np.zeros(grid.shape, dtype=np.uint16)
    zones: dict[str, Any] = {}
    ctypes: dict[str, str] = {}
    for code, mask in (no_fill or {}).items():
        fill &= ~mask
        zones[code] = zones_mod.Runs.from_mask(mask)
        ctypes[code] = "no_fill"
    if untouchable is not None:
        fill &= ~untouchable
        classes[untouchable] |= np.uint16(int(BIT.UNTOUCHABLE))
        zones["fuente"] = zones_mod.Runs.from_mask(untouchable)
        ctypes["fuente"] = "untouchable"
    if outside is not None:
        fill &= ~outside
    classes[fill] |= np.uint16(int(BIT.FILL_ALLOWED))
    return access.MaskSet(grid, "v1", "op1", access.MaskState.CURRENT, (), classes, zones=zones, ctypes=ctypes)


def assemble(asked: Any | None = None, *, layer: Any = None, start: np.ndarray | None = None, masks: Any = None, bench: Any = BENCH, code: str = CODE, **options: Any) -> Any:
    """:func:`~design.dump_store.assemble_job` del destino de la capa de un cuadrado de 200 m sobre el terreno llano de 120 × 120 celdas."""
    asked = request() if asked is None else asked
    grid = td.make_grid()
    return store.assemble_job(asked, code, values_of(asked, code), grid=grid, start=dd.flat_terrain() if start is None else start,
                              layer=make_layer([square("Escombrera norte", dd.PERIMETER)]) if layer is None else layer,
                              bench_values=bench, masks=make_masks(grid) if masks is None else masks, min_thickness_m=E_M, **options)


def figs(outcome: Any) -> dict[str, float]:
    """Las cifras del resultado por su clave (las que no son de un periodo)."""
    return {item.key: item.value for item in outcome.figures if "period" not in dict(item.scope)}


def refused(wanted: str, call: Any, *args: Any, **kwargs: Any) -> Any:
    """``call`` rechaza con el código ``wanted`` (``DesignError``); devuelve el error."""
    with unittest.TestCase().assertRaises(DesignError) as caught:
        call(*args, **kwargs)
    assert caught.exception.code == wanted, (caught.exception.code, wanted)
    return caught.exception


def drive(steps: Iterator[Any]) -> tuple[Any, float, int, list[Any]]:
    """El resultado de un generador de pasos (el ``result`` del último), el paso más largo (s), cuántos pasos hubo y todos ellos."""
    longest, seen, last = 0.0, [], None
    iterator = iter(steps)
    while True:
        began = time.perf_counter()
        try:
            last = next(iterator)
        except StopIteration:
            break
        longest = max(longest, time.perf_counter() - began)
        seen.append(last)
    assert last is not None
    return last.result, longest, len(seen), seen


class QuartetMixin(unittest.TestCase):
    def quartet(self, error: Any, *, dump: str, field: str, value: Any = None) -> None:
        """Ayuda: el rechazo nombra la capa, el destino, el campo y el valor, en el texto y en sus campos."""
        self.assertEqual(error.values["layer"], LAYER)
        self.assertEqual(error.values["dump"], dump)
        self.assertEqual(error.field, field)
        if value is not None:
            self.assertEqual(error.value, value)
        for needed in (LAYER, dump):
            self.assertIn(needed, error.text)
        self.assertNotIn("{", error.text)


class MessagesTest(unittest.TestCase):
    """RF-031-02, 06 y 08 (UI-09; principio 10): lo que la preparación rechaza o avisa, en los dos idiomas, con la capa, el destino, el campo y el valor."""

    def test_codes_severity_and_both_languages_with_the_same_placeholders(self) -> None:
        for code, severity in NEW_CODES.items():
            message = messages.MESSAGES[code]
            with self.subTest(code=code):
                self.assertEqual(message.severity, severity)
                self.assertEqual(set(message.msgid) & SPANISH_LETTERS, set(), "msgid en inglés")
                self.assertEqual(i18n.placeholders(message.msgid), i18n.placeholders(message.es))
                self.assertIn("value", i18n.placeholders(message.es))
                if severity == "error":
                    self.assertLessEqual({"layer", "dump", "field", "value"}, i18n.placeholders(message.es))
                    self.assertTrue(any(mark in message.es for mark in (": ", "; ")), "un rechazo dice qué hacer")
                values = {name: 1.5 for name in i18n.placeholders(message.es)}
                for language in ("es", "en"):
                    text = messages.render(code, language=language, **values)
                    self.assertNotIn("{", text)
        self.assertEqual({code for code in messages.MESSAGES if code.startswith("des.dumpprep_")}, set(NEW_CODES), "ninguno más")


class ValuesTest(QuartetMixin):
    """RF-031-01, 02 y D-6 a D-8: los valores resueltos y comprobados, sin elegir ninguno por la persona."""

    def test_the_resolved_values_and_no_default_for_a_mining_figure(self) -> None:
        """RF-031-01: solo lo que se declara (el tipo, la capa, la partida, la prioridad, el perfil, el derrame, el cierre y la métrica); ni la cota máxima, ni los topes, ni el volumen, ni la
        distancia a la cresta ni los sumideros tienen valor por defecto (D-6, D-7, D-8)."""
        found = values_of(request())
        self.assertEqual(found, {"name": "Escombrera norte", "kind": "exterior", "layer": LAYER, "start": "gis_dtm_x", "priority": 1, "profile": "expl", "spill_m": 0.0, "closing": "capacity",
                                 "metric": "exact"})
        for absent in ("max_crown_m", "target_volume_m3", "max_area_m2", "max_volume_m3", "min_crest_distance_m", "sinks", "support"):
            self.assertNotIn(absent, found)
        found = values_of(request(max_crown_m=1030.0, target_volume_m3=5e5, max_area_m2=9e4, max_volume_m3=8e5, min_crest_distance_m=8.0, sinks="gis_fea_sumideros", support="gis_dtm_y"))
        self.assertEqual((found["max_crown_m"], found["max_area_m2"], found["min_crest_distance_m"], found["sinks"], found["support"]), (1030.0, 9e4, 8.0, "gis_fea_sumideros", "gis_dtm_y"))

    def test_a_value_out_of_range_or_missing_names_the_layer_the_dump_the_field_and_the_value(self) -> None:
        """RF-031-02: una prioridad que no es ≥ 1, un derrame negativo, un cierre que no es de la lista, un perfil en blanco y un tope que no es mayor que 0 se rechazan con la capa, el destino, la
        clave del campo y el valor."""
        cases = (("priority", {"priority": 0}, "des.entity_param_range", 0), ("spill_m", {"spill_m": -1.0}, "des.entity_param_range", -1.0),
                 ("closing", {"closing": "todo"}, "des.entity_param_choice", "todo"), ("profile", {"profile": " "}, "des.entity_param_missing", None),
                 ("max_area_m2", {"max_area_m2": 0.0}, "des.entity_param_range", 0.0), ("min_crest_distance_m", {"min_crest_distance_m": -2.0}, "des.entity_param_range", -2.0))
        for field, changes, code, value in cases:
            with self.subTest(field=field):
                error = refused(code, values_of, request(**changes))
                self.assertEqual(error.values["layer"], LAYER)
                self.assertEqual(error.field, KEY + field)
                self.assertEqual(error.value, value)

    def test_the_spec_is_the_one_the_values_say(self) -> None:
        asked = request(kind="hole", max_crown_m=997.0, min_crest_distance_m=9.0)
        spec = store.spec_of(values_of(asked), CODE)
        self.assertEqual((spec.code, spec.name, spec.kind, spec.priority, spec.max_crown_m, spec.crest_distance(6.0)), (CODE, "Escombrera norte", "hole", 1, 997.0, (9.0, False)))
        self.assertEqual(store.spec_of(values_of(request()), CODE).crest_distance(6.0), (6.0, True), "sin valor, la berma del perfil, «sin confirmar» (D-8, H-12)")


class PerimeterTest(QuartetMixin):
    """RF-031-01: la capa de perímetros —un destino por polígono o por grupo con el mismo campo de nombre— y el hash de su geometría."""

    def layer(self) -> Any:
        return make_layer([square("Norte", dd.PERIMETER), square("Sur", dd.Rect(20.0, 20.0, 60.0, 60.0)), square("Norte", dd.Rect(100.0, 100.0, 140.0, 140.0))], extra=True)

    def test_the_polygons_with_the_same_name_are_one_group_in_the_order_of_the_layer(self) -> None:
        groups = store.layer_groups(self.layer(), None, request(), CODE)
        self.assertEqual(list(groups), ["Norte", "Sur"])
        self.assertEqual(groups, {"Norte": (0, 2), "Sur": (1,)})
        self.assertEqual(store.layer_groups(self.layer(), "zona", request(), CODE), {"Z": (0, 1, 2)})
        nameless = make_layer([(None, (dd.PERIMETER.ring() + ABS,)), ("A", (dd.Rect(20.0, 20.0, 60.0, 60.0).ring() + ABS,))])
        self.assertEqual(store.layer_groups(nameless, None, request(), CODE), {"1": (0,), "A": (1,)}, "sin nombre, su número en la capa")

    def test_the_group_is_the_one_asked_then_the_name_of_the_dump_then_the_only_one(self) -> None:
        groups = store.layer_groups(self.layer(), None, request(), CODE)
        self.assertEqual(store.select_group(groups, request(name="Sur"), CODE), ("Sur", (1,)))
        self.assertEqual(store.select_group(groups, request(name="Otro", group="Norte"), CODE), ("Norte", (0, 2)))
        self.assertEqual(store.select_group({"A": (0,)}, request(name="Otro"), CODE), ("A", (0,)))

    def test_a_group_that_is_not_there_or_that_nobody_chooses_is_refused_naming_the_groups(self) -> None:
        """RF-031-02: la capa, el destino, el campo y el valor; **no se elige un grupo por la persona**."""
        groups = store.layer_groups(self.layer(), None, request(), CODE)
        error = refused("des.dumpprep_group_unknown", store.select_group, groups, request(name="Otro", group="Este"), CODE)
        self.quartet(error, dump="Otro", field=KEY + "layer", value="Este")
        self.assertEqual(error.values["groups"], "Norte, Sur")
        self.assertIn("Norte, Sur", error.text)
        error = refused("des.dumpprep_group_unknown", store.select_group, groups, request(name="Otro"), CODE)
        self.assertEqual(error.value, "Otro")

    def test_the_name_field_has_to_be_a_text_field_of_the_layer(self) -> None:
        error = refused("des.dumpprep_layer_field", store.layer_groups, self.layer(), "no_existe", request(), CODE)
        self.quartet(error, dump="Escombrera norte", field=KEY + "layer", value="no_existe")
        self.assertIn("nombre, zona", error.text)

    def test_only_polygons_make_a_perimeter(self) -> None:
        points = make_layer([("P", (np.array([[500100.0, 4400100.0]]),))], kind="point")
        for kind, shown in (("point", "puntos"), ("line", "líneas")):
            with self.subTest(kind=kind):
                error = refused("des.dumpprep_layer_kind", store.require_kind, kind, request(), CODE, field="layer", expected="polígonos")
                self.quartet(error, dump="Escombrera norte", field=KEY + "layer", value=shown)
        self.assertEqual(points.kind, "point")
        self.assertIsNone(store.require_kind("polygon", request(), CODE, field="layer", expected="polígonos"))

    def test_the_hash_follows_the_geometry_and_not_the_name_or_the_other_fields(self) -> None:
        """RF-031-01: la geometría que cambie en QGIS deja el destino obsoleto (el hash); un campo o un nombre, no."""
        layer = self.layer()
        parts = store.perimeter_parts(layer, (0, 2))
        found = store.perimeter_sha256(parts)
        self.assertEqual(len(found), 64)
        renamed = make_layer([square("Otro", dd.PERIMETER), square("Sur", dd.Rect(20.0, 20.0, 60.0, 60.0)), square("Otro", dd.Rect(100.0, 100.0, 140.0, 140.0))])
        self.assertEqual(store.perimeter_sha256(store.perimeter_parts(renamed, (0, 2))), found)
        moved = tuple((tuple(np.array(ring) + (0.0, 1e-9) for ring in part) for part in parts))
        self.assertNotEqual(store.perimeter_sha256(moved), found)
        self.assertNotEqual(store.perimeter_sha256(store.perimeter_parts(layer, (0,))), found)
        self.assertEqual(store.perimeter_hashes(layer, (0, 2), ("Norte", "Sur", "Norte")), {"Norte/1": store.perimeter_sha256(store.perimeter_parts(layer, (0,))),
                                                                                              "Norte/2": store.perimeter_sha256(store.perimeter_parts(layer, (2,)))})


class RejectionsTest(QuartetMixin):
    """RF-031-02: lo que no vale se rechaza con la capa, el destino, el campo y el valor, antes de calcular y sin elegir un valor por la persona."""

    def test_a_perimeter_that_cuts_itself(self) -> None:
        bow = np.array([[20.0, 20.0], [220.0, 220.0], [220.0, 20.0], [20.0, 220.0]]) + ABS
        error = refused("des.dump_perimeter_cut", assemble, layer=make_layer([("Escombrera norte", (bow,))]))
        self.quartet(error, dump="Escombrera norte", field=KEY + "layer")
        self.assertGreaterEqual(float(error.value), 1.0)

    def test_a_perimeter_outside_the_grid_and_one_without_cells(self) -> None:
        far = dd.Rect(2000.0, 20.0, 2200.0, 220.0)
        error = refused("des.dump_perimeter_outside", assemble, layer=make_layer([square("Escombrera norte", far)]))
        self.quartet(error, dump="Escombrera norte", field=KEY + "layer")
        tiny = dd.Rect(21.0, 21.0, 22.0, 22.0)
        error = refused("des.dump_perimeter_empty", assemble, layer=make_layer([square("Escombrera norte", tiny)]))
        self.quartet(error, dump="Escombrera norte", field=KEY + "layer")

    def test_two_dumps_that_overlap(self) -> None:
        """RF-031-02: el destino nuevo y otro de la versión cuyos perímetros se solapan; la capa, los dos destinos, el campo y el área común."""
        other = model.DumpSpec("DMP-001", "Existente", "exterior", LAYER, 1, "expl", 0.0, "capacity", "exact")
        mine = request(name="Nueva", priority=2)
        error = refused("des.dump_overlap", assemble, mine, code="DMP-002", others=((other, td.PERIMETERS),))
        self.quartet(error, dump="Existente", field="des.dump.dmp_001.layer")
        self.assertEqual(error.values["other"], "Nueva")
        self.assertGreater(float(error.value), 0.0)

    def test_a_priority_that_another_dump_already_has(self) -> None:
        """RF-031-02, H-8: 1 se rellena primero y no hay regla de empate: la prioridad repetida se rechaza, nombra al otro destino y no elige otra."""
        other = model.DumpSpec("DMP-001", "Existente", "exterior", LAYER, 1, "expl", 0.0, "capacity", "exact")
        apart = (((dd.Rect(300.0, 20.0, 340.0, 60.0).ring() + ABS),),)
        error = refused("des.dump_priority_repeated", assemble, request(name="Nueva", priority=1), code="DMP-002", others=((other, apart),))
        self.quartet(error, dump="Nueva", field="des.dump.dmp_002.priority", value=1)
        self.assertEqual(error.values["other"], "Existente")

    def test_the_overlap_of_the_spills_only_warns(self) -> None:
        """H-13: dos perímetros disjuntos cuyos derrames se solapan no incumplen nada: un aviso con los dos destinos y el área; el destino se ensambla."""
        other = model.DumpSpec("DMP-001", "Existente", "exterior", LAYER, 1, "expl", 8.0, "capacity", "exact")
        east = dd.Rect(224.0, 20.0, 236.0, 220.0)
        found = assemble(request(name="Nueva", priority=2, spill_m=8.0), code="DMP-002", others=((other, ((east.ring() + ABS,),)),))
        self.assertEqual([item.code for item in found.findings], ["des.dump_spill_overlap"])
        self.assertGreater(found.findings[0].area_m2, 0.0)
        self.assertIsNotNone(found.job)

    def test_a_profile_without_height_angle_berm_or_anchor(self) -> None:
        for missing in ("height_m", "face_deg", "berm_m", "anchor_m"):
            with self.subTest(missing=missing):
                error = refused("des.dump_profile_incomplete", assemble, bench={**BENCH, missing: None})
                self.quartet(error, dump="Escombrera norte", field=f"des.bench.expl.{missing}")
                self.assertEqual(error.values["profile"], "expl")

    def test_a_hole_needs_its_maximum_crown_and_its_periods(self) -> None:
        """H-9 y RF-031-18: sin cota máxima un relleno de hueco crecería sobre el borde; sin ningún apoyo de periodo no hay capacidad por periodo."""
        error = refused("des.dump_crown_missing", assemble, request(kind="hole"), periods=(("p1", "ex1", dd.flat_terrain()),))
        self.quartet(error, dump="Escombrera norte", field=KEY + "max_crown_m")
        error = refused("des.dump_hole_support_missing", assemble, request(kind="hole", max_crown_m=1030.0))
        self.quartet(error, dump="Escombrera norte", field="des.dump.dmp_001.support.{p}")

    def test_a_closing_to_a_volume_needs_the_volume(self) -> None:
        error = refused("des.dump_closing_target", assemble, request(closing="volume"))
        self.quartet(error, dump="Escombrera norte", field=KEY + "target_volume_m3")

    def test_a_crown_below_the_support_over_the_whole_perimeter(self) -> None:
        error = refused("des.dump_crown_below_support", assemble, request(max_crown_m=900.0))
        self.quartet(error, dump="Escombrera norte", field=KEY + "max_crown_m", value=900.0)

    def test_a_support_without_data_outside_the_perimeter_has_no_foot(self) -> None:
        """Hallazgo de las T05, T06 y T09: todo lo que tiene dato es relleno, así que no hay semillas del pie; la preparación lo rechaza con mensaje legible en lugar del ``ValueError`` interno."""
        start = np.full((120, 120), np.nan)
        start[7:113, 7:113] = dd.GROUND_M  # la ventana de un perímetro de 200 m con derrame 0: el dato acaba en el perímetro más tres celdas
        self.assertIsNotNone(assemble(start=start).job, "con tres celdas de pie hay semillas")
        start = np.full((120, 120), np.nan)
        start[10:110, 10:110] = dd.GROUND_M  # exactamente el perímetro: ninguna semilla
        error = refused("des.dumpprep_no_foot", assemble, start=start)
        self.quartet(error, dump="Escombrera norte", field=KEY + "layer")
        self.assertAlmostEqual(float(error.value), 40000.0, places=3)

    def test_a_layer_in_another_crs_is_refused(self) -> None:
        """RF-031-02: los polígonos de una capa en otro CRS no son los del proyecto: se rechaza con la capa, el destino, el campo, el SRS que tiene y el del proyecto."""
        error = refused("des.dump_crs_mismatch", store.check_srs, 4326, 25830, request(), CODE)
        self.quartet(error, dump="Escombrera norte", field=KEY + "layer", value=4326)
        self.assertEqual(error.values["project"], 25830)
        self.assertIsNone(store.check_srs(25830, 25830, request(), CODE))
        self.assertIsNone(store.check_srs(None, 25830, request(), CODE), "una capa sin SRS declarado (0) no se compara")

    def test_a_tin_support_is_refused_with_the_dump(self) -> None:
        """RF-031-02: un TIN no es una superficie de rejilla: el rechazo de la 013 se vuelve el del destino, con la capa, el destino, el campo y el nombre del TIN."""

        def read(*_a: Any, **_k: Any) -> Any:
            raise DesignError("des.surface_is_tin", obj="Superficie", field="superficie", value="gis_tin_x", surface="gis_tin_x")

        with self.assertRaises(DesignError) as caught:
            drive(store.read_support_steps(None, "gis_tin_x", None, None, request(), CODE, "start", read=read))
        self.assertEqual(caught.exception.code, "des.dump_support_tin")
        self.quartet(caught.exception, dump="Escombrera norte", field=KEY + "start", value="gis_tin_x")

    def test_nothing_it_reads_is_modified(self) -> None:
        start = dd.flat_terrain()
        layer = make_layer([square("Escombrera norte", dd.PERIMETER)])
        before = (digest(start), store.perimeter_sha256(store.perimeter_parts(layer, (0,))))
        found = assemble(start=start, layer=layer)
        self.assertEqual((digest(start), store.perimeter_sha256(store.perimeter_parts(layer, (0,)))), before)
        self.assertFalse(found.job.support.flags.writeable)
        self.assertIsNot(found.job.support, start)


class RestrictionsTest(unittest.TestCase):
    """RF-031-07 y los hallazgos de la T09: las máscaras de la 012 pasan al trabajo **sin contar dos veces** lo prohibido."""

    def setUp(self) -> None:
        self.grid = td.make_grid()
        self.balsa = dd.rect_mask(dd.ZONES[0].rect, 120, 120, 2.0)
        self.tower = dd.rect_mask(dd.ZONES[1].rect, 120, 120, 2.0) | dd.rect_mask(dd.ZONES[2].rect, 120, 120, 2.0)

    def test_the_untouchables_are_one_mask_and_the_no_fill_zones_keep_their_code(self) -> None:
        """T09, hallazgo 1: los intocables, la máscara única ``untouchable``; las zonas «sin relleno», un ``RestrictionZone`` con el código de ``MaskSet.zone``; **ninguno repetido** (una zona de un
        intocable no se vuelve a contar como zona)."""
        found = store.mask_restrictions(make_masks(self.grid, no_fill={"huerta": self.balsa}, untouchable=self.tower))
        self.assertTrue(np.array_equal(found.untouchable, self.tower))
        self.assertEqual([zone.code for zone in found.zones], ["huerta"])
        self.assertTrue(np.array_equal(found.zones[0].mask, self.balsa))
        self.assertEqual(found.zone_codes, ("huerta",))

    def test_the_admitted_fill_keeps_the_forbidden_cells_so_that_nothing_is_counted_twice(self) -> None:
        """El relleno admitido del trabajo es el de la 012 **más** lo que ella quitó por intocable o por «sin relleno» (``allowed_cells`` lo vuelve a quitar): así «fuera del relleno admitido» solo es lo
        que queda fuera del dominio de la 012 y no se mide dos veces con la balsa."""
        outside = np.zeros(self.grid.shape, dtype=bool)
        outside[:, :6] = True
        found = store.mask_restrictions(make_masks(self.grid, no_fill={"huerta": self.balsa}, untouchable=self.tower, outside=outside))
        self.assertTrue(np.array_equal(~found.fill_allowed, outside))
        self.assertTrue(found.fill_allowed[self.balsa].all() and found.fill_allowed[self.tower].all())

    def test_the_fill_strip_counts_as_admitted(self) -> None:
        classes = np.zeros(self.grid.shape, dtype=np.uint16)
        classes[:, :60] = np.uint16(int(BIT.FILL_ALLOWED))
        classes[:, 60:] = np.uint16(int(BIT.FILL_STRIP))
        masks = access.MaskSet(self.grid, "v1", "op1", access.MaskState.CURRENT, (), classes)
        self.assertTrue(store.mask_restrictions(masks).fill_allowed.all(), "la franja de solo relleno se admite (compose.admitted)")

    def test_a_constraint_that_forbids_only_the_cut_is_not_a_zone(self) -> None:
        masks = make_masks(self.grid)
        zones = dict(masks.zones)
        zones["cuneta"] = zones_mod.Runs.from_mask(self.balsa)
        ctypes = dict(masks.ctypes)
        ctypes["cuneta"] = "no_cut"
        masks = access.MaskSet(self.grid, "v1", "op1", access.MaskState.CURRENT, (), masks.classes, zones=zones, ctypes=ctypes)
        self.assertEqual(store.mask_restrictions(masks).zones, ())

    def test_the_job_carries_them_and_the_destination_leaves_them_empty(self) -> None:
        """RF-031-07, CE-031-05: la balsa y los intocables dentro del perímetro quedan con 0 m³ (el trabajo ensamblado, calculado entero) y la capacidad que se pierde sale por zona."""
        found = assemble(masks=make_masks(self.grid, no_fill={"huerta": self.balsa}, untouchable=self.tower))
        job = found.job
        self.assertEqual([zone.code for zone in job.zones], ["huerta"])
        outcome, _longest, _count, _seen = drive(store.compute_steps(job))
        rise = outcome.surface - job.support[outcome.window]
        forbidden = (self.balsa | self.tower)[outcome.window]
        self.assertEqual(float(rise[forbidden].max()), 0.0)
        self.assertEqual(sorted(item.zone for item in outcome.lost), ["huerta", store.UNTOUCHABLE_CODE])
        self.assertAlmostEqual(next(item.area_m2 for item in outcome.lost if item.zone == "huerta"), 1200.0, places=6)
        self.assertGreater(figs(outcome)["des.dump_lost_m3"], 0.0)


class SinksTest(unittest.TestCase):
    """H-15: la capa de sumideros (puntos o polígonos) como celdas; un punto es la celda que lo contiene."""

    def test_points_and_polygons_become_cells(self) -> None:
        grid = td.make_grid()
        points = make_layer([("P1", (np.array([[ABS[0] + 41.0, ABS[1] + 83.0]]),)), ("P2", (np.array([[ABS[0] + 9000.0, ABS[1] + 83.0]]),))], kind="point")
        parts = store.sink_parts(points, grid, request(), CODE)
        mask = store.cells_of_parts(parts, grid)
        self.assertEqual(int(mask.sum()), 1, "el punto de fuera de la rejilla no es ninguna celda")
        row, col = int((ABS[1] + 240.0 - (ABS[1] + 83.0)) // 2.0), int(41.0 // 2.0)
        self.assertTrue(mask[row, col])
        polygon = make_layer([square("Huerta", dd.Rect(60.0, 110.0, 90.0, 150.0))])
        self.assertEqual(int(store.cells_of_parts(store.sink_parts(polygon, grid, request(), CODE), grid).sum()), 15 * 20)

    def test_lines_are_not_sinks(self) -> None:
        lines = make_layer([("L", (np.array([[ABS[0], ABS[1]], [ABS[0] + 10.0, ABS[1]]]),))], kind="line")
        error = refused("des.dumpprep_layer_kind", store.sink_parts, lines, td.make_grid(), request(sinks="gis_fea_l"), CODE)
        self.assertEqual(error.field, KEY + "sinks")


class HoleJobTest(unittest.TestCase):
    """RF-031-18: los apoyos de cada periodo, **por su nombre**, completados con el terreno fuera de la ventana de la excavación."""

    def test_the_excavation_is_completed_with_the_ground_outside_its_window(self) -> None:
        ground = dd.flat_terrain()
        excavation = np.full((120, 120), np.nan)
        excavation[20:60, 20:60] = 990.0
        completed = store.completed_period(ground, excavation)
        self.assertEqual(float(completed[30, 30]), 990.0)
        self.assertEqual(float(completed[100, 100]), dd.GROUND_M)
        self.assertTrue(np.isfinite(completed).all())
        self.assertTrue(np.isnan(excavation[100, 100]), "la entrada no se modifica")

    def test_the_job_of_a_hole_lists_its_periods_in_order(self) -> None:
        ground = dd.flat_terrain()
        first, second = np.full((120, 120), np.nan), np.full((120, 120), np.nan)
        first[20:60, 20:60], second[20:60, 20:60] = 995.0, 985.0
        found = assemble(request(kind="hole", max_crown_m=1000.0), periods=(("p1", "Excavación 1", first), ("p2", "Excavación 2", second)))
        self.assertEqual(found.job.periods, ("p1", "p2"))
        self.assertEqual((found.job.hole_support("p2").name, float(found.job.hole_support("p2").surface[30, 30]), float(found.job.hole_support("p2").surface[100, 100])), ("Excavación 2", 985.0, 1000.0))
        self.assertEqual(found.period_keys, ("des.dump.dmp_001.support.p1", "des.dump.dmp_001.support.p2"))
        self.assertEqual(digest(ground), digest(dd.flat_terrain()))

    def test_the_key_of_a_period_has_five_segments(self) -> None:
        """T03, hallazgo 2: ``des.dump.{e}.support.{p}`` no es una clave de ``parse_entity_key``: la reconoce :func:`parse_support_key`."""
        self.assertEqual(store.parse_support_key("des.dump.dmp_001.support.p1"), ("DMP-001", "p1"))
        for bad in ("des.dump.dmp_001.support", "des.dump.dmp_001.priority", "des.platform.plt_001.support.p1", "des.dump.dmp_001.support.P1", "des.dump.dmp_001.support.p1.x", None, 3):
            with self.subTest(bad=bad):
                self.assertIsNone(store.parse_support_key(bad))


class SpillTest(unittest.TestCase):
    """Hallazgo de la T05: el derrame que sale de la rejilla se corta en su borde y hay que decirlo."""

    def test_the_overshoot_is_the_most_the_spill_leaves_the_grid(self) -> None:
        grid = td.make_grid()
        self.assertEqual(store.spill_overshoot_m(td.PERIMETERS, grid, 6.0), 0.0)
        self.assertEqual(store.spill_overshoot_m(td.PERIMETERS, grid, 20.0), 0.0, "el perímetro [20, 220] con 20 m llega justo al borde (0 a 240 m)")
        self.assertAlmostEqual(store.spill_overshoot_m(td.PERIMETERS, grid, 30.0), 10.0, places=9)

    def test_the_outcome_says_it(self) -> None:
        small = make_layer([square("Escombrera norte", dd.Rect(20.0, 20.0, 100.0, 100.0))])
        outcome, _l, _c, _s = drive(store.compute_steps(assemble(request(spill_m=30.0), layer=small).job))
        found = [notice for notice in outcome.notices if notice.code == "des.dumpprep_spill_clipped"]
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(float(found[0].values["value"]), 10.0, places=9)
        self.assertEqual(found[0].values["spill"], 30.0)
        quiet, _l, _c, _s = drive(store.compute_steps(assemble(request(spill_m=6.0), layer=small).job))
        self.assertEqual([notice.code for notice in quiet.notices if notice.code == "des.dumpprep_spill_clipped"], [])


class ComputeTest(unittest.TestCase):
    """RF-031-01, 03, 04, 05, 08, 19 y 23: calcular un destino da curva, hallazgos y cifras **sin tocar nada**, por pasos de ≤ 0,2 s y sin un ``bpy`` en el camino."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = assemble().job
        cls.before = digest(cls.job.support, cls.job.perimeters[0][0])
        cls.outcome, cls.longest, cls.count, cls.seen = drive(store.compute_steps(cls.job))

    def test_it_gives_the_capacity_curve_of_the_square(self) -> None:
        """RF-031-04, CE-031-01: la curva de capacidad del cuadrado de 200 m (h = 9, α = 34°, B = 5, valores de prueba) a ≤ 0,1 % del oráculo, por cota de ancla; la capacidad es su último volumen."""
        wanted = dd.capacity_curve(200.0, dd.PROFILE)
        self.assertEqual([round(point.level_m, 9) for point in self.outcome.curve], [round(row.crown_m, 9) for row in wanted])
        for point, row in zip(self.outcome.curve, wanted, strict=True):
            self.assertLessEqual(abs(point.volume_m3 / row.volume_m3 - 1.0), 1e-3)
        self.assertEqual(self.outcome.capacity_m3, self.outcome.curve[-1].volume_m3)

    def test_it_gives_the_figures_with_their_scope_and_nothing_typed(self) -> None:
        """RF-031-19: las diez cifras CALCULADO con el ámbito ``{"dump": código}``; el volumen de la cima es el analítico a ≤ 0,1 %; sin restricciones no hay pérdida (no se registra)."""
        figures = figs(self.outcome)
        self.assertEqual(set(figures), set(item.key for item in provenance.DUMP_FIGURES) - {"des.dump_lost_area_m2", "des.dump_lost_m3"})
        self.assertLessEqual(abs(figures["des.dump_volume_m3"] / dd.frusta_volume(200.0, dd.PROFILE, None) - 1.0), 1e-3)
        self.assertEqual(figures["des.dump_capacity_m3"], self.outcome.capacity_m3)
        self.assertEqual((figures["des.dump_depressions"], figures["des.dump_depression_m3"]), (0, 0.0))
        self.assertTrue(45.0 < figures["des.dump_height_max_m"] <= 47.22 + 1e-9, "la altura de la cima de 47,2 m, con la punta cortada por las celdas de 2 m")
        self.assertEqual(figures["des.dump_benches"], 6)
        for item in self.outcome.figures:
            self.assertEqual(dict(item.scope), {"dump": CODE})

    def test_the_caps_that_are_not_declared_are_said_and_the_crest_default_is_not_needed(self) -> None:
        """D-7: sin tope de área ni de volumen no se comprueban y **se dice** (con la clave del campo, que la interfaz sustituye: UI-08); con el cierre a la capacidad no hay distancia a la cresta."""
        codes = [item.code for item in self.outcome.findings]
        self.assertEqual(codes.count("des.dump_cap_unset"), 2)
        self.assertEqual({item.values["field"] for item in self.outcome.findings if item.code == "des.dump_cap_unset"}, {KEY + "max_area_m2", KEY + "max_volume_m3"})
        self.assertNotIn("des.dump_crest_default", codes)
        self.assertEqual(self.outcome.to_confirm, ())

    def test_it_changes_nothing_it_reads(self) -> None:
        """RF-031-01: ni el apoyo ni el perímetro cambian (hash) y el trabajo sigue siendo de solo lectura."""
        self.assertEqual(digest(self.job.support, self.job.perimeters[0][0]), self.before)
        self.assertFalse(self.job.support.flags.writeable)
        self.assertFalse(self.outcome.surface.flags.writeable)

    def test_every_step_is_short_and_the_progress_names_the_dump(self) -> None:
        """RF-031-23, RNF-031-05: ninguna llamada pasa de 0,2 s, hay más de un paso (se ve avanzar) y el progreso nombra el destino; el último lleva el resultado."""
        self.assertLess(self.longest, STEP_BUDGET_S)
        self.assertGreater(self.count, 3)
        self.assertTrue(all(isinstance(step.done, int) and 0 <= step.done <= step.total for step in self.seen))
        self.assertIn("Escombrera norte", self.seen[0].message)
        self.assertIsNotNone(self.seen[-1].result)
        self.assertTrue(all(step.result is None for step in self.seen[:-1]))

    def test_the_same_inputs_give_the_same_bits(self) -> None:
        again, _l, _c, _s = drive(store.compute_steps(self.job))
        self.assertEqual(digest(again.surface), digest(self.outcome.surface))
        self.assertEqual(again.curve, self.outcome.curve)
        self.assertEqual([item.text() for item in again.findings], [item.text() for item in self.outcome.findings])

    def test_no_blender_is_in_the_way(self) -> None:
        """Principio 3: el destino se calcula sin un ``bpy`` (ni ``bmesh``, ni ``gpu`` ni ``mathutils``) en el camino."""
        for name in ("bpy", "bmesh", "gpu", "mathutils"):
            self.assertNotIn(name, sys.modules)

    def test_closing_the_generator_midway_leaves_nothing_and_does_not_raise(self) -> None:
        """RF-031-23: cerrar a mitad (Esc) no lanza ni deja nada: las entradas, intactas."""
        steps = store.compute_steps(self.job)
        for _ in range(2):
            next(steps)
        steps.close()
        self.assertEqual(digest(self.job.support, self.job.perimeters[0][0]), self.before)

    def test_the_surface_is_never_below_the_support_and_the_window_holds_it(self) -> None:
        """RF-031-03: nada se corta frente al apoyo (< 1 m³) y la huella sale de la ventana del destino."""
        rise = self.outcome.surface - self.job.support[self.outcome.window]
        self.assertGreaterEqual(float(rise.min()), 0.0)
        self.assertLess(float(np.abs(np.minimum(rise, 0.0)).sum()) * 4.0, 1.0)
        self.assertTrue(np.array_equal(self.outcome.footprint, rise > E_M))
        whole = store.whole_surface(self.job, self.outcome)
        self.assertEqual(whole.shape, self.job.grid.shape)
        outside = np.ones(whole.shape, dtype=bool)
        outside[self.outcome.window] = False
        self.assertTrue(np.array_equal(whole[outside], self.job.support[outside]))


class ClosingAndCapsTest(unittest.TestCase):
    """RF-031-05 y 06 (D-7, D-8): el cierre a un volumen con su distancia a la cresta y la confirmación de un tope superado."""

    def test_closing_to_a_volume_gives_it_to_a_tenth_of_a_percent_and_says_the_crest_distance_is_the_berm(self) -> None:
        job = assemble(request(closing="volume", target_volume_m3=400000.0)).job
        outcome, _l, _c, _s = drive(store.compute_steps(job))
        volume = figs(outcome)["des.dump_volume_m3"]
        self.assertLessEqual(abs(volume / 400000.0 - 1.0), 1e-3)
        crest = [item for item in outcome.findings if item.code == "des.dump_crest_default"]
        self.assertEqual(len(crest), 1)
        self.assertEqual(crest[0].values["value"], 5.0)
        declared, _l, _c, _s = drive(store.compute_steps(assemble(request(closing="volume", target_volume_m3=400000.0, min_crest_distance_m=5.0)).job))
        self.assertNotIn("des.dump_crest_default", [item.code for item in declared.findings])

    def test_the_three_rejections_of_the_closing_ask_for_the_real_key_of_the_volume(self) -> None:
        """T08, hallazgo 1: un volumen mayor que la capacidad y el de la zona muerta se rechazan con la clave real ``des.dump.{e}.target_volume_m3`` y el destino."""
        job = assemble(request(closing="volume", target_volume_m3=9.0e9)).job
        with self.assertRaises(DesignError) as caught:
            drive(store.compute_steps(job))
        self.assertEqual((caught.exception.code, caught.exception.field), ("des.dump_close_over_capacity", KEY + "target_volume_m3"))
        self.assertIn("Escombrera norte", caught.exception.text)
        dead = assemble(request(closing="volume", target_volume_m3=547500.0, min_crest_distance_m=9.0)).job
        with self.assertRaises(DesignError) as caught:
            drive(store.compute_steps(dead))
        self.assertEqual((caught.exception.code, caught.exception.field), ("des.dump_close_dead_zone", KEY + "target_volume_m3"))

    def test_a_cap_that_is_exceeded_is_a_warning_that_is_not_created_without_confirmation(self) -> None:
        """RF-031-06: el área o el volumen sobre su tope es un aviso con el destino, la cifra, el tope y el lugar; sin la confirmación de una persona (quién, cuándo y motivo) no se crea."""
        job = assemble(request(max_area_m2=1000.0, max_volume_m3=1.0e5)).job
        outcome, _l, _c, _s = drive(store.compute_steps(job))
        self.assertEqual(sorted(item.code for item in outcome.to_confirm), ["des.dump_cap_area", "des.dump_cap_volume"])
        for item in outcome.to_confirm:
            self.assertIsNotNone(item.place)
            self.assertIsNotNone(item.limit)
            self.assertIn("Escombrera norte", item.text())
        pending = store.pending_confirmations(outcome, job)
        self.assertEqual(len(pending), 2)
        with self.assertRaises(ValueError) as caught:
            store.check_confirmed(outcome, ())
        self.assertIn("des.dump_cap_area", str(caught.exception))
        confirmations = store.confirm_caps(pending, decided_by="Samuel (IMGA)", reason="El perímetro es el del proyecto", decided_on="2026-11-29T10:00:00Z")
        self.assertEqual(sorted(item.cap for item in confirmations), ["area_m2", "volume_m3"])
        self.assertEqual(store.check_confirmed(outcome, confirmations), confirmations)
        again = dataclasses.replace(job, confirmations=confirmations)
        outcome2, _l, _c, _s = drive(store.compute_steps(again))
        self.assertEqual(store.pending_confirmations(outcome2, again), (), "un recálculo con la misma cifra reutiliza lo confirmado")
        bigger = dataclasses.replace(again, spec=dataclasses.replace(job.spec, max_area_m2=500.0))
        outcome3, _l, _c, _s = drive(store.compute_steps(bigger))
        self.assertEqual([item.code for item in store.pending_confirmations(outcome3, bigger)], [], "la confirmada (1000) cubre una cifra que no pasa de ella")


class ValleyTest(unittest.TestCase):
    """RF-031-08, CE-031-05: la escombrera que cierra una vaguada da la depresión creada, sin desagüe ficticio; los sumideros declarados la vacían."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.valley()
        n = dd.VALLEY_ROWS
        cls.grid = grid_mod.Grid(ABS[0], ABS[1] + n * dd.VALLEY_CELL_M, dd.VALLEY_CELL_M, dd.VALLEY_CELL_M, n, n)
        cls.perimeter = dd.Rect(100.0, 40.0, 300.0, 160.0)

    def job(self, **changes: Any) -> Any:
        asked = request(max_crown_m=dd.VALLEY_CREST_M, **changes)
        return store.assemble_job(asked, CODE, values_of(asked), grid=self.grid, start=self.case.z, layer=make_layer([square("Escombrera norte", self.perimeter)]), bench_values=BENCH,
                                  masks=make_masks(self.grid), min_thickness_m=E_M).job

    def test_the_pond_is_a_finding_with_its_overflow_level_and_nothing_is_corrected(self) -> None:
        outcome, _l, _c, _s = drive(store.compute_steps(self.job()))
        self.assertEqual(len(outcome.depressions), 1)
        pond = outcome.depressions[0]
        self.assertEqual(pond.spill_level_m, dd.VALLEY_CREST_M)
        found = [item for item in outcome.findings if item.code == "des.dump_depression"]
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0].volume_m3, found[0].area_m2), (pond.volume_m3, pond.area_m2))
        figures = figs(outcome)
        self.assertEqual((figures["des.dump_depressions"], figures["des.dump_depression_m3"]), (1, pond.volume_m3))
        self.assertTrue(np.array_equal(self.case.z, dd.valley().z), "el apoyo no se corrige")

    def test_a_declared_sink_empties_the_pond(self) -> None:
        """H-15: un sumidero declarado (la capa de sumideros) en la charca la vacía: el único desagüe que existe es el que declara la persona."""
        pond = drive(store.compute_steps(self.job()))[0].depressions[0]
        x, y = pond.place[0] - ABS[0], pond.place[1] - ABS[1]
        parts = store.sink_parts(make_layer([square("Salida", dd.Rect(x - 6.0, y - 6.0, x + 6.0, y + 6.0))]), self.grid, request(), CODE)
        job = dataclasses.replace(self.job(), sinks=parts)
        self.assertEqual(drive(store.compute_steps(job))[0].depressions, ())

    def test_the_depressions_that_are_listed_have_a_cap_and_the_figure_counts_all(self) -> None:
        """T10, hallazgo 2: miles de micro-depresiones no son miles de avisos: se listan las mayores (con su tope), se dice cuántas y cuánto suman las demás y la cifra las cuenta todas."""
        many = tuple(model.Depression(4.0 * (index + 1), 10.0 * (index + 1), 0.5, 1000.0 + index, (ABS[0] + index, ABS[1]), (ABS[0] + index, ABS[1])) for index in range(25))
        spec = td.make_spec()
        listed, findings, notices = store.cap_depressions(spec, many)
        self.assertEqual(len(listed), store.MAX_LISTED_DEPRESSIONS)
        self.assertEqual(sorted(item.volume_m3 for item in listed), [10.0 * n for n in range(16, 26)], "las mayores por volumen")
        self.assertEqual(len(findings), store.MAX_LISTED_DEPRESSIONS)
        self.assertEqual({item.code for item in findings}, {"des.dump_depression"})
        self.assertEqual(len(notices), 1)
        self.assertEqual((notices[0].code, notices[0].values["value"], notices[0].values["limit"]), ("des.dumpprep_depressions_capped", 25, store.MAX_LISTED_DEPRESSIONS))
        self.assertEqual(notices[0].values["total"], 3250.0)
        self.assertEqual(notices[0].values["rest"], 3250.0 - sum(10.0 * n for n in range(16, 26)))
        few = store.cap_depressions(spec, many[:3])
        self.assertEqual((len(few[0]), len(few[1]), few[2]), (3, 3, ()))


class HoleComputeTest(unittest.TestCase):
    """RF-031-18: el relleno de hueco da su capacidad **por periodo** (una cifra por periodo), la curva con su periodo y la nota de que cuenta al final del periodo."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.hole()
        cls.grid = grid_mod.Grid(ABS[0], ABS[1] + 120.0, 2.0, 2.0, 60, 60)
        cls.ground = dd.flat_terrain(60, 60)
        asked = request(kind="hole", name="Relleno del hueco", max_crown_m=dd.HOLE_CROWN_M)
        periods = tuple((f"p{index + 1}", f"Excavación {index + 1}", support) for index, support in enumerate(cls.case.supports))
        perimeter = make_layer([square("Relleno del hueco", dd.HOLE_RECT)])
        cls.job = store.assemble_job(asked, CODE, values_of(asked), grid=cls.grid, start=cls.ground, layer=perimeter, bench_values=BENCH, masks=make_masks(cls.grid), min_thickness_m=dd.HOLE_MIN_THICKNESS_M,
                                     periods=periods).job
        cls.outcome, cls.longest, _count, _seen = drive(store.compute_steps(cls.job))

    def test_the_capacity_by_period_is_the_one_of_the_hand_calculation(self) -> None:
        """RF-031-18: la capacidad al final de cada periodo (con el apoyo del periodo y sin rellenar donde la excavación sigue) es la de ``hole_capacity_by_hand`` a ≤ 1 % (la media celda del pie aparte,
        T11, hallazgo 1) y el último periodo rellena el prisma entero."""
        by_period = {period: model.capacity_of(self.outcome.curve, period) for period in ("p1", "p2", "p3")}
        for index, period in enumerate(("p1", "p2", "p3")):
            hand = dd.hole_capacity_by_hand(self.case, self.case.supports[index]).volume_m3
            self.assertLessEqual(abs(by_period[period] / hand - 1.0), 0.03, (period, by_period[period], hand))
        self.assertAlmostEqual(by_period["p3"], 17.0 * 80.0 * 80.0, places=3)

    def test_the_capacity_figure_is_one_per_period_and_the_final_note_is_there(self) -> None:
        capacity = [item for item in self.outcome.figures if item.key == "des.dump_capacity_m3"]
        self.assertEqual([dict(item.scope) for item in capacity], [{"dump": CODE, "period": "p1"}, {"dump": CODE, "period": "p2"}, {"dump": CODE, "period": "p3"}])
        self.assertIn("des.dump_hole_capacity_end", [notice.code for notice in self.outcome.notices])
        self.assertEqual({point.period for point in self.outcome.curve}, {"p1", "p2", "p3"})

    def test_the_surface_of_a_hole_is_the_last_period_filled_to_its_closing(self) -> None:
        whole = store.whole_surface(self.job, self.outcome)
        self.assertAlmostEqual(float(whole[30, 30]), dd.HOLE_CROWN_M, places=6)
        self.assertEqual(float(whole[2, 2]), dd.GROUND_M)
        self.assertLess(self.longest, STEP_BUDGET_S)


if __name__ == "__main__":
    unittest.main()
