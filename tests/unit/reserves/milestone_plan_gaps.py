# SPDX-License-Identifier: GPL-3.0-or-later
"""Las tres pruebas con proyecto que faltaban a la 022 (spec 022, T55; verificación única, hallazgo A-7; RF-022-25 y RF-022-27; RF-011-07, RF-011-20 y RF-011-24; RF-008-15; RF-009-07 y RF-009-11;
plan 022 §5.1, §5.2.3 y §5.3.2; ADR-0034; D-11 y D-29 de la 011), como prueba de **hito**: ``check.py --completo`` la ejecuta (el «verde» ya tiene las pruebas sin proyecto o con un frente de una sola
fase de las mismas funciones; el coste de estas, con proyecto, no cabe en el presupuesto del «verde», B-2).

Sobre el proyecto de la cantera de ``milestone_advance_prepare`` (rejilla de 2 m, V01 con su partición de fases A, B y C de 100 m cada una, en repetición):

- **Las filas de un frente con varias fases** (:class:`ManyPhasesFrontTest`, RF-022-27, RF-022-22): un plan de **un frente cuyo dominio es A y B** (la cantera de las pruebas de la T36 tenía una fase
  por frente) avanza de A a B (en el primer periodo todo sale de A y en el último, de B). Las filas de ``res_adv_`` y ``res_atn_`` llevan el frente en las dos fases, C y fuera de los dominios no
  tienen frente; las sumas por frente de los datos tipo informe son **la suma de A y B** (derivadas, con su nota) y la relación estéril/útil del frente se calcula con esas sumas; y en el CSV el
  resumen por etapa trae el frente con su fila de resumen y una fila (y sus litologías) por cada una de sus fases.
- **El destino sobre una entrada registrada** (:class:`RegisteredEntryTest`, RF-022-27, RF-022-26, RF-022-07, RF-008-15): el CSV del plan, el CSV de los vértices y el GeoTIFF de un avance se rechazan,
  **nombrando la entrada o su carpeta y sin escribir nada**, en la carpeta de la fuente de una entrada registrada (fuera del proyecto) y sobre el propio fichero de una entrada que está dentro del
  proyecto (aunque sea con ``overwrite``); lo demás se escribe y la entrada queda como estaba.
- **Una cubicación hecha con una partición** (:class:`CubicationByPhaseTest`, RF-022-25, RF-022-28, RF-011-07, RF-011-20, RF-009-07): la cubicación «por fase y banco» de la 011 con las fases de una
  partición como dominios consume la partición por su dato; si la partición se recalcula con otra geometría la cubicación queda obsoleta con **la partición** por causa, «Recalcular lo obsoleto» la
  repite con las fases nuevas (las cifras de ``volume_steps`` con la geometría nueva) y, congelada la revisión, **reproducirla** da las cifras por fase y banco de entonces **bit a bit** con las fases
  congeladas, sin escribir nada.
"""

from __future__ import annotations

import dataclasses
import math
import os
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tests.support import plan_data as pdata
from tests.support import phases_project as pp
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered as contract_registered
from tests.support.provenance_readers import registered as readers_registered
from tests.support.versions_fixtures import change_counter, files
from tests.unit.gis.masks.test_declared_blocked import core_operations_registered
from tests.unit.reserves import milestone_advance_export as export_tests
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_reproduce as reproduce_tests
from tests.unit.reserves import milestone_advance_tonnage_op as op
from tests.unit.reserves import test_advance_tonnage as tt
from tests.unit.reserves import test_export as delivery_tests

advance_export = import_geoblender("reserves.advance_export")
advance_layer = import_geoblender("reserves.advance_layer")
advance_run = import_geoblender("reserves.advance_run")
phases_layer = import_geoblender("reserves.phases_layer")
polygons = import_geoblender("reserves.polygons")
provenance = import_geoblender("reserves.provenance")
res_table = import_geoblender("reserves.table")
slices_mod = import_geoblender("reserves.slices")
res_store = import_geoblender("reserves.store")
surfaces = import_geoblender("reserves.surfaces")
volumes = import_geoblender("reserves.volumes")
core_ops = import_geoblender("core.provenance.operations")
core_paths = import_geoblender("core.paths")
core_recompute = import_geoblender("core.provenance.recompute")
figures_mod = import_geoblender("core.provenance.figures")
freeze = import_geoblender("core.versions.freeze")
reproduce = import_geoblender("core.versions.reproduce")
hashing = import_geoblender("core.hashing")
inputs = import_geoblender("core.inputs")
input_registry = import_geoblender("core.inputs.registry")
content = import_geoblender("core.content")

NO_READ_ONLY = core_paths.ReadOnlyDirs.from_sources(None, [])
PERIODS = ("a1", "a2", "a3", "a4")
FRONT = "f1"
KEYS = ("res.total_t", "res.useful_m3", "res.waste_m3", "res.useful_t", "res.waste_t", "res.waste_swollen_m3")
"""Las cifras que suman: las que el CSV y los datos tipo informe dan por frente."""
FOLDER_CODE = "core.write_target_source_folder"
SOURCE_CODE = "core.write_target_source"


# --- Un frente de dos fases -----------------------------------------------------------------------------------------------------------------------


class ManyPhasesCase(op.TonnageCase):
    """El proyecto de la cantera con **un** plan de un solo frente que avanza por A y por B (700.000 t por periodo contra las 1.845.000 t de A: cruza a B en el segundo periodo), con sus avances y
    sus toneladas encadenadas, y las ayudas de leer lo registrado."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.content_readers())
        probe = cls.blank()
        base = probe.make_plan(fronts=1, restore_lag_m=5.0, production_t=700000.0)
        cls.plan = probe.store(probe.derived(base, "Un frente de dos fases", fronts=(dataclasses.replace(base.fronts[0], domain=("A", "B")),)))
        cls.code = cls.plan.code
        cls.keep = tempfile.TemporaryDirectory(prefix="gbm-")
        cls.addClassCleanup(cls.keep.cleanup)
        calculation = advance_run.advance_calculate(probe.prepare(cls.plan, restored=prep.dataset("restaurada_media")), directory=Path(cls.keep.name))
        cls.clock.advance(minutes=1)
        cls.result = op.drain(op.tonnage_op.create_with_tonnage_steps(cls.project, calculation))
        cls.exports = cls.root / "exports"
        cls.exports.mkdir(exist_ok=True)

    def plan_export(self, **keywords: Any) -> Any:
        return advance_export.plan_export(self.project, self.code, version=keywords.pop("version", self.v1.code), **keywords)

    def write(self, export: Any, target: Path, **keywords: Any) -> Path:
        return advance_export.write_plan_csv(export, target, project=self.project, read_only=keywords.pop("read_only", NO_READ_ONLY), **keywords)

    def total(self, rows: tuple[Any, ...], advance: str, phase: str, quantity: str = "total_t") -> float:
        """El valor sin rodaja de ``quantity`` en la fila de la fase ``phase`` (el nombre de la fase, ``*`` o ``""``) del periodo ``advance`` (``Σ…``: el acumulado)."""
        (found,) = [entry.row.value for entry in rows if entry.advance == advance and entry.row.domain == phase and entry.row.quantity == quantity and entry.row.bench_z0 is None
                    and entry.row.unit is None and entry.row.component is None]
        return float(found)


class ManyPhasesFrontTest(ManyPhasesCase):
    """RF-022-27, RF-022-22 (D-11, P-11): un frente cuyo dominio tiene varias fases, con proyecto."""

    def test_a_the_rows_of_both_phases_carry_the_front_and_the_plan_goes_from_one_phase_to_the_other(self) -> None:
        """RF-022-22, RF-022-27, P-11: los avances y las toneladas se crearon (sin fallo); en ``res_adv_`` y ``res_atn_`` las filas de **las dos fases** del dominio llevan el frente (``f1``) y las de
        C y de fuera de los dominios no lo llevan («—»); el plan **avanza de A a B**: en el primer periodo todo el material es de A y en el último, de B, y en el acumulado, A llega a lo que cabe
        en A (1.845.000 t) y B, a lo que le falta; en cada periodo y acumulado las fases (más C y lo de fuera) suman el total y el único frente lo es todo."""
        self.assertIsNone(self.result.failure)
        for found in (self.adv_rows(self.code), self.atn_rows(self.code)):
            fronts = {(entry.row.domain, entry.front) for entry in found if entry.row.domain not in ("*",) and not entry.advance.startswith("Σ")}
            self.assertEqual(fronts, {("A", FRONT), ("B", FRONT), ("C", "—"), ("", "—")})
        rows = self.atn_rows(self.code)
        self.assertGreater(self.total(rows, "a1", "A"), 0.0)
        self.assertEqual(self.total(rows, "a1", "B"), 0.0, "el primer periodo sale todo de A")
        self.assertGreater(self.total(rows, "a2", "A"), 0.0)
        self.assertGreater(self.total(rows, "a2", "B"), 0.0, "el segundo periodo cruza de A a B")
        self.assertEqual(self.total(rows, "a4", "A"), 0.0, "el último periodo sale todo de B")
        self.assertGreater(self.total(rows, "a4", "B"), 0.0)
        tt.close(self, self.total(rows, "Σa3", "A"), 1845000.0, what="lo que cabe en A (la cuenta a mano de la cantera)")
        for stage in (*PERIODS, *(f"Σ{code}" for code in PERIODS)):
            by_phase = math.fsum(self.total(rows, stage, name) for name in ("A", "B", "C", ""))
            tt.close(self, by_phase, self.total(rows, stage, "*"), what=f"las fases suman el total de {stage}")
            self.assertEqual({entry.front for entry in rows if entry.advance == stage and entry.row.domain == "*"}, {"*"})

    def test_b_the_front_sums_are_the_sum_of_its_two_phases_and_the_ratio_is_recomputed_with_them(self) -> None:
        """RF-022-27 (D-11: por frente además del total y por fase): en los datos tipo informe, el total, lo útil, el estéril y el estéril × K **del frente** son, en cada periodo y acumulado, la suma
        exacta (``math.fsum``) de **sus dos fases** (A y B, no de una), derivados y con su nota; la relación estéril/útil del frente se calcula con esas sumas (no es la media de las de sus fases),
        y como el frente es el único, sus sumas son las del total del plan."""
        data = self.plan_export().report
        rows = self.atn_rows(self.code)
        for stage in (*({"advance": code} for code in PERIODS), *({"until": code} for code in PERIODS)):
            for key in KEYS:
                with self.subTest(stage=stage, key=key):
                    (front,) = [item for item in data.select(key, front=FRONT, **stage) if "phase" not in item.scope]
                    parts = [item for item in data.select(key, front=FRONT, **stage) if "phase" in item.scope]
                    self.assertEqual(sorted(item.scope["phase"] for item in parts), ["A", "B"])
                    self.assertEqual(front.origin, "derived")
                    self.assertTrue(front.notes)
                    self.assertEqual(front.value, math.fsum(item.value for item in parts))
                    (total,) = data.select(key, phase=None, front=None, outside=None, **stage)
                    tt.close(self, front.value, total.value, what="el único frente es todo el plan")
            for ratio, waste, useful in (("res.waste_ratio_m3", "res.waste_m3", "res.useful_m3"), ("res.waste_ratio_t", "res.waste_t", "res.useful_t")):
                (found,) = [item for item in data.select(ratio, front=FRONT, **stage) if "phase" not in item.scope]
                (w,) = [item for item in data.select(waste, front=FRONT, **stage) if "phase" not in item.scope]
                (u,) = [item for item in data.select(useful, front=FRONT, **stage) if "phase" not in item.scope]
                self.assertEqual(found.value, w.value / u.value)
                parts = [item.value for item in data.select(ratio, front=FRONT, **stage) if "phase" in item.scope and item.value is not None]
                if len(parts) == 2 and parts[0] != parts[1]:
                    self.assertNotEqual(found.value, math.fsum(parts) / 2, "no es la media de las relaciones de sus fases")
        first = {item.scope["phase"]: item.value for item in data.select("res.total_t", front=FRONT, advance="a1") if "phase" in item.scope}
        self.assertEqual(first["B"], 0.0)
        self.assertEqual(first["A"], self.total(rows, "a1", "A"))

    def test_c_the_annex_of_the_csv_has_the_front_with_a_row_for_each_of_its_phases(self) -> None:
        """RF-022-27, D-11: el resumen por etapa del CSV trae, por etapa y acumulado, la fila de resumen del frente («Todas las fases», su suma y su nota de derivada) y **una fila de resumen y las de sus
        litologías por cada una de sus fases (A y B)**, aparte del total, de C («Sin frente») y de fuera de los dominios; el total del frente es la suma de las dos filas de sus fases y cada fila de fase
        es la de la tabla de toneladas (exacta)."""
        _head, sections = export_tests.read_csv(advance_export.csv_bytes(self.plan_export()))
        titles, lines = sections[export_tests.ANNEX]
        wide = [dict(zip(titles, line, strict=True)) for line in lines]
        summaries = [item for item in wide if not item["Litología"]]
        self.assertEqual(len(summaries), 8 * 6, "ocho etapas por seis ámbitos: el total, el frente, A, B, C y fuera de los dominios")
        by_front = [(item["Frente"], item["Fase"]) for item in summaries if item["Etapa"] == summaries[0]["Etapa"] and item["Acumulado"] == "no"]
        self.assertEqual(by_front, [("Todos", "Todas"), ("F1", "Todas"), ("F1", "A"), ("F1", "B"), ("Sin frente", "C"), ("Sin frente", "Fuera de los dominios")])
        rows = self.atn_rows(self.code)
        names = {number: period.name for number, period in enumerate(self.plan.periods)}
        for number, code in enumerate(PERIODS):
            for cumulative, prefix in (("no", ""), ("sí", "Σ")):
                stage = f"{prefix}{code}"
                found = {(item["Frente"], item["Fase"]): item for item in summaries if item["Etapa"] == names[number] and item["Acumulado"] == cumulative}
                front, first, second = found[("F1", "Todas")], found[("F1", "A")], found[("F1", "B")]
                self.assertEqual(_number(first["Total (t)"]), self.total(rows, stage, "A"))
                self.assertEqual(_number(second["Total (t)"]), self.total(rows, stage, "B"))
                tt.close(self, _number(front["Total (t)"]), self.total(rows, stage, "A") + self.total(rows, stage, "B"), what=f"el total del frente en {stage}")
                self.assertIn("suma de las fases del frente", front["Nota"])
                self.assertNotIn("suma de las fases del frente", first["Nota"])
        for phase in ("A", "B"):
            kinds = [item for item in wide if item["Litología"] and item["Frente"] == "F1" and item["Fase"] == phase]
            self.assertEqual(len(kinds), 8 * len({item["Litología"] for item in kinds}), f"las litologías de la fase {phase}, en cada etapa y acumulado")
            self.assertTrue(kinds)
        self.assertFalse([item for item in wide if item["Litología"] and item["Frente"] == "F1" and item["Fase"] == "Todas"], "el frente no repite las litologías de sus fases")


def _number(text: str) -> float | None:
    return export_tests._number(text)


# --- El destino sobre una entrada registrada ------------------------------------------------------------------------------------------------------


class RegisteredEntryTest(ManyPhasesCase):
    """RF-022-27, RF-022-26, RF-022-07, RF-008-15, RF-008-14: lo que escribe R-50 (el CSV del plan, el CSV de los vértices y el GeoTIFF de un avance) nunca sobre una entrada registrada ni en su carpeta."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(readers_registered(delivery_tests.SOURCE))
        cls.enterClassContext(contract_registered(delivery_tests.IMPORT))
        cls.deliveries = cls.root.parent.parent / "entregas_plan"
        cls.deliveries.mkdir(exist_ok=True)
        cls.outside_file = cls.deliveries / "plano.pdf"
        cls.inside_file = cls.exports / "entrega_dentro.csv"
        cls.register_delivery(cls.outside_file, "Entrega fuera")
        cls.register_delivery(cls.inside_file, "Entrega dentro")

    @classmethod
    def register_delivery(cls, path: Path, name: str) -> None:
        """Registra ``path`` (un documento nuevo) como la entrada ``name`` del proyecto, con su importación de prueba completada en la misma transacción (como la prueba de la 011)."""
        path.write_bytes(b"%PDF-1.4 entrega de prueba " + name.encode("utf-8") + b"\n")
        found = path.stat()
        data_sha = hashing.sha256_file(path)
        declarations = inputs.input_declarations(delivery_tests.NOT_APPLICABLE, delivery_tests.NOT_APPLICABLE, {})
        digest = content.ContentDigest(data_sha, content.content_sha256("document", declarations, data_sha), content.NORMALIZER, delivery_tests.SOURCE.id)
        spec = inputs.InputSpec(name, "document", "res", delivery_tests.SOURCE.id, files=[input_registry.locate_source(path, cls.project, cls.project.userdata)],
                                file_prints=[inputs.SourcePrint(data_sha, size=found.st_size, mtime_ns=found.st_mtime_ns)], digest=digest, crs_h=delivery_tests.NOT_APPLICABLE,
                                crs_v=delivery_tests.NOT_APPLICABLE)
        cls.clock.advance(minutes=1)
        handle = core_ops.begin_operation(cls.project, delivery_tests.IMPORT.op_type, settings={}, executor="blender")
        with cls.project.write_transaction() as conn:
            input_registry.register_input(conn, cls.project, spec, operation_uid=handle.uid)
            handle.complete(conn)

    def partition(self) -> Any:
        record = self.record(PHASES, self.v1)
        with self.project.read() as conn:
            return phases_layer.read_partition(conn, record.locator)

    def attempts(self, target: Path, *, overwrite: bool = False) -> dict[str, Callable[[], Any]]:
        """Los tres entregables de R-50 apuntando a ``target`` (con su extensión: ``.csv`` o ``.tif``)."""
        partition = self.partition()
        return {
            "plan": lambda: self.write(self.plan_export(), target.with_suffix(".csv"), overwrite=overwrite),
            "vertices": lambda: phases_layer.write_vertex_csv(partition, target.with_suffix(".csv"), project=self.project, read_only=NO_READ_ONLY, overwrite=overwrite),
            "mdt": lambda: advance_layer.export_advance_surface(self.project, self.code, "a1", target.with_suffix(".tif"), version=self.v1.uid, read_only=NO_READ_ONLY, overwrite=overwrite),
        }

    def state(self) -> tuple[Any, ...]:
        """Lo que no debe cambiar: la huella de los ficheros del proyecto y de la carpeta de la entrega, los hashes registrados y las filas de operaciones, cifras y datos."""
        return (files(self.root, skip=(), skip_dirs=("cache",)), change_counter(self.root), pp.project_digest(self.deliveries), self.rows("SELECT name, content_sha256 FROM gb_dataset ORDER BY name"),
                [self.rows(f"SELECT COUNT(*) FROM {table}")[0][0] for table in ("gb_operation", "gb_figure", "gb_dataset", "gb_input")])

    def test_a_nothing_is_written_in_the_folder_of_an_entry_outside_the_project(self) -> None:
        """RF-008-15, RF-022-27, RF-022-26, RF-022-07: el CSV del plan, el de los vértices y el GeoTIFF de un avance, apuntando a la carpeta de la fuente de una entrada registrada (fuera del proyecto),
        se rechazan con ``core.write_target_source_folder`` **nombrando la entrada y la carpeta**, antes de escribir: ni el fichero ni su temporal, la carpeta de la entrega y el proyecto, igual (huella)."""
        before = self.state()
        listing = sorted(os.listdir(self.deliveries))
        for name, attempt in self.attempts(self.deliveries / "salida").items():
            with self.subTest(entregable=name), self.assertRaises(Exception) as caught:
                attempt()
            self.assertEqual(getattr(caught.exception, "code", None), FOLDER_CODE)
            text = str(caught.exception)
            self.assertIn("Entrega fuera", text)
            self.assertIn(self.deliveries.name, text)
        self.assertEqual(sorted(os.listdir(self.deliveries)), listing)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.outside_file.read_bytes(), b"%PDF-1.4 entrega de prueba Entrega fuera\n")

    def test_b_the_own_file_of_an_entry_inside_the_project_is_never_written_over_not_even_with_overwrite(self) -> None:
        """RF-008-15, RF-022-27, RF-022-26, RF-022-07: el fichero de una entrada que está **dentro** del proyecto (en ``exports/``) no se sustituye ni con ``overwrite``: se rechaza con
        ``core.write_target_source`` nombrando la entrada y su fichero y sigue con los mismos bytes; con otro nombre, en el mismo sitio, sí se escribe (la guarda no cierra la carpeta)."""
        before = self.state()
        original = self.inside_file.read_bytes()
        for name, attempt in self.attempts(self.inside_file, overwrite=True).items():
            if name == "mdt":  # el fichero de la entrada es un CSV: el GeoTIFF se prueba contra su propia entrada (test_c)
                continue
            with self.subTest(entregable=name), self.assertRaises(Exception) as caught:
                attempt()
            self.assertEqual(getattr(caught.exception, "code", None), SOURCE_CODE)
            self.assertIn("Entrega dentro", str(caught.exception))
            self.assertIn(self.inside_file.name, str(caught.exception))
            self.assertEqual(self.inside_file.read_bytes(), original)
        self.assertEqual(self.state(), before)

    def test_c_the_geotiff_of_an_advance_is_not_written_over_an_entry_inside_the_project_either(self) -> None:
        """RF-008-15, RF-022-26: lo mismo para el GeoTIFF: una entrada registrada cuyo fichero es ``exports/entrega_mdt.tif`` no se sustituye ni con ``overwrite``."""
        target = self.exports / "entrega_mdt.tif"
        self.register_delivery(target, "Entrega del MDT")
        original = target.read_bytes()
        before = self.state()
        with self.assertRaises(Exception) as caught:
            advance_layer.export_advance_surface(self.project, self.code, "a1", target, version=self.v1.uid, read_only=NO_READ_ONLY, overwrite=True)
        self.assertEqual(getattr(caught.exception, "code", None), SOURCE_CODE)
        self.assertIn("Entrega del MDT", str(caught.exception))
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(self.state(), before)

    def test_d_anything_else_is_written_and_the_entries_stay_as_they_were(self) -> None:
        """RF-008-15, RF-008-14: lo que no apunta a una entrada ni a su carpeta se escribe (``exports/`` con otro nombre) y las dos entradas conservan su fichero, su hash y su registro."""
        entries = self.rows("SELECT name, status FROM gb_input ORDER BY name")
        hashes = {path: hashing.sha256_file(path) for path in (self.outside_file, self.inside_file)}
        for name in ("plan", "vertices", "mdt"):
            with self.subTest(entregable=name):
                written = self.attempts(self.exports / f"libre_{name}")[name]()
                self.assertTrue(Path(written).is_file())
                self.assertFalse(Path(written).with_name(Path(written).name + ".tmp").exists())
        self.assertEqual(self.rows("SELECT name, status FROM gb_input ORDER BY name"), entries)
        self.assertEqual({path: hashing.sha256_file(path) for path in hashes}, hashes)


# --- Una cubicación hecha con una partición -------------------------------------------------------------------------------------------------------


NAME = "Por fase y banco"
START = surfaces.SurfaceRef(dataset=prep.dataset("partida"), label="Partida")
FINAL = surfaces.SurfaceRef(dataset=prep.dataset("final"), label="Final")
PHASES = f"res_phs_{prep.PARTITION}"
DRAWN = "gis_fea_av_fases"


def _last(steps: Any) -> Any:
    return reproduce_tests.drain(steps)


class CubicationByPhaseTest(prep.PrepareCase):
    """RF-022-25, RF-022-28, RF-011-07, RF-011-20, RF-009-07, RF-009-11 (T41 e, A-7): «Por unidad, fase y banco…» de la 011 con las fases de la partición como dominios, recalculada y reproducida.
    **En orden** (``test_a`` a ``test_c``): cada una parte de lo que dejó la anterior."""

    @classmethod
    def recompute_functions(cls) -> Any:
        return {provenance.VOLUME: reproduce_tests.recompute_function, provenance.PHASES: reproduce_tests.recompute_function}

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(core_operations_registered())
        cls.enterClassContext(fx.content_readers())
        cls.slices = slices_mod.Slices(9.0, 1004.0, None)
        cls.domains = res_store.load_domain_layer(cls.project, PHASES, "name", version_uid=cls.v1.uid)
        cls.request = volumes.VolumeRequest(NAME, START, FINAL, domains=cls.domains, slices=cls.slices)
        cls.clock.advance(minutes=1)
        handle = core_ops.begin_operation(cls.project, provenance.VOLUME, executor="blender", version=cls.v1.uid, settings=provenance.volume_settings(cls.request),
                                          inputs=provenance.volume_inputs(cls.request), params=provenance.volume_params(cls.request))
        _last(res_store.volume_run(cls.project, handle, cls.request))
        cls.volume = str(handle.uid)
        cls.first = cls.figures_of(cls.volume)

    @classmethod
    def figures_of(cls, uid: str) -> dict[tuple[str, str], float]:
        return {(key, scope): value for key, scope, value in cls.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", uid)}

    def operation(self, uid: str) -> dict[str, Any]:
        columns = ("op_type", "status", "revision_uid", "supersedes_uid", "superseded_by")
        (row,) = self.rows(f"SELECT {', '.join(columns)} FROM gb_operation WHERE uid = ?", uid)
        return dict(zip(columns, row, strict=True))

    def stale(self) -> dict[str, set[tuple[str, str]]]:
        """Las operaciones obsoletas sin sustituir (la caché ``gb_stale`` de la 008) con sus causas: su clase y lo que cambió por su nombre."""
        found: dict[str, set[tuple[str, str]]] = {}
        for uid, cause, subject in self.rows("SELECT s.item_uid, s.cause_kind, s.subject_uid FROM gb_stale AS s JOIN gb_operation AS o ON o.uid = s.item_uid "
                                             "WHERE s.item_kind = 'operation' AND o.superseded_by IS NULL"):
            named = self.rows("SELECT key FROM gb_parameter WHERE uid = ? UNION ALL SELECT name FROM gb_dataset WHERE uid = ?", subject, subject)
            found.setdefault(uid, set()).add((cause, subject if not named else named[0][0]))
        return found

    def domain_cut(self, figures: dict[tuple[str, str], float], phase: str) -> float:
        scope = figures_mod.scope_json({"cubication": NAME, "domain": phase})
        return figures[("res.cut_m3", scope)]

    def oracle(self, boxes: dict[str, tuple[float, float, float, float]]) -> dict[tuple[str, str], float]:
        """Lo que da ``volume_steps`` con las fases ``boxes`` (nombre → caja local, escritas aquí y no leídas del proyecto), en la rejilla y con las superficies del proyecto."""
        layer = volumes.DomainLayer(PHASES, "name", tuple(polygons.Polygon(number, name, (pp.closed(prep.local(pdata.rect_ring(*box))),)) for number, (name, box) in enumerate(boxes.items(), start=1)))
        request = volumes.VolumeRequest(NAME, START, FINAL, domains=layer, slices=self.slices)
        sources = res_store.project_sources(self.project, request, version_uid=self.v1.uid)
        result = _last(volumes.volume_steps(request, sources))
        return {(item.key, figures_mod.scope_json(item.scope)): item.value for item in result.figures}

    def test_a_the_cubication_by_phase_and_bench_is_made_with_the_partition_as_domains(self) -> None:
        """RF-022-28, RF-011-07, P-13: la cubicación con las fases de la partición como dominios (el dato ``res_phs_`` con el papel ``domains``) se hizo con ``volume_steps`` y sus cifras: por fase (A, B y
        C: 100 m × 100 m × 80 m = 800.000 m³ cada una), por banco de 12 m de cada fase (en la tabla), fuera de las fases y el total, que es la suma de las fases y de lo de fuera (≤ 10⁻⁶); la partición es lo que consumió."""
        self.assertEqual(self.operation(self.volume)["status"], "done")
        roles = dict(self.rows("SELECT role, item_uid FROM gb_operation_io WHERE operation_uid = ? AND direction = 'in'", self.volume))
        self.assertEqual(roles[provenance.DOMAINS_ROLE], self.record(PHASES, self.v1).uid)
        cuts = {name: self.domain_cut(self.first, name) for name in ("A", "B", "C")}
        for name, value in cuts.items():
            self.assertAlmostEqual(value, 100.0 * 100.0 * 80.0, delta=1e-3, msg=name)
        whole = self.first[("res.cut_m3", figures_mod.scope_json({"cubication": NAME}))]
        outside = self.first[("res.cut_m3", figures_mod.scope_json({"cubication": NAME, "outside": volumes.OUTSIDE_SCOPE}))]
        self.assertGreater(outside, 0.0, "la rejilla es más grande que las fases")
        self.assertAlmostEqual(sum(cuts.values()) + outside, whole, delta=whole * 1e-6)
        with self.project.read() as conn:
            table = res_table.read_rows(conn, self.record(provenance.dataset_name(provenance.VOLUMES, NAME), self.v1).locator)
        benches = [row for row in table if row.domain == "A" and row.quantity == "cut_m3" and row.bench_z0 is not None]
        self.assertEqual(len(benches), 10, "una rodaja por banco de 9 m anclado en 1.004 m entre 1.020 y 1.100 m: de 1.013 a 1.103")
        self.assertAlmostEqual(sum(row.value for row in benches), cuts["A"], delta=cuts["A"] * 1e-6)

    def test_b_changing_the_partition_leaves_the_cubication_stale_with_it_as_the_cause_and_recomputing_redoes_it(self) -> None:
        """RF-022-25, RF-011-20, RF-008-24, RF-008-26: congelada V01.r1, mover el límite entre A y B (A: 90 m en vez de 100 y B: 110) y recalcular la partición deja la cubicación obsoleta con **la partición**
        por causa; «Recalcular lo obsoleto» la rehace en la revisión abierta, sustituyendo a la anterior, con las fases nuevas (una sola operación de cada tipo, la partición primero): las cifras son
        las de ``volume_steps`` con la geometría nueva escrita a mano (A baja y B sube un 10 %, a 10⁻⁶), el total no cambia y la cubicación de V01.r1 conserva las cifras de antes."""
        self.clock.advance(minutes=1)
        type(self).frozen = str(_last(freeze.freeze_steps(self.project, self.v1.uid, reason="Entrega de la cubicación por fases")).frozen.uid)
        open_revision = self.operation(self.volume)["revision_uid"]
        type(self).partition_op = next(uid for (uid,) in self.rows("SELECT uid FROM gb_operation WHERE op_type = ? AND superseded_by IS NULL", provenance.PHASES))
        moved = self.moved_layer()
        self.clock.advance(minutes=1)
        pp.rewrite_layer(self.project, self.clock, moved)
        stale = self.stale()
        self.assertEqual(stale[self.partition_op], {("dataset_changed", DRAWN)})
        self.clock.advance(minutes=1)
        outcome = _last(core_recompute.recompute_steps(self.project))
        self.assertEqual([result.status for result in outcome.results], [core_recompute.UnitStatus.DONE] * len(outcome.results), [result.reason for result in outcome.results])
        redone = [str(uid) for result in outcome.results for uid in result.operations]
        kinds = [self.operation(uid)["op_type"] for uid in redone]
        self.assertEqual(kinds, [provenance.PHASES, provenance.VOLUME], "la partición primero y, como cambió su dato, la cubicación después")
        volume = redone[1]
        state = self.operation(volume)
        self.assertEqual((state["status"], state["supersedes_uid"]), ("done", self.volume))
        self.assertNotEqual(state["revision_uid"], self.operation(self.volume)["revision_uid"], "la nueva es de la revisión abierta; la anterior, de la congelada")
        self.assertEqual(self.stale(), {})
        now = self.figures_of(volume)
        wanted = self.oracle({"A": (10.0, 10.0, 100.0, 110.0), "B": (100.0, 10.0, 210.0, 110.0), "C": (210.0, 10.0, 310.0, 110.0)})
        for key in set(wanted) | set(now):
            if key[0] != "res.cut_m3":
                continue
            self.assertAlmostEqual(now[key], wanted[key], delta=max(1e-6, abs(wanted[key]) * 1e-6), msg=key)
        self.assertAlmostEqual(self.domain_cut(now, "A"), 0.9 * self.domain_cut(self.first, "A"), delta=1e-3)
        self.assertAlmostEqual(self.domain_cut(now, "B"), 1.1 * self.domain_cut(self.first, "B"), delta=1e-3)
        self.assertEqual(self.domain_cut(now, "C"), self.domain_cut(self.first, "C"))
        self.assertEqual(self.figures_of(self.volume), self.first, "las cifras de la cubicación de V01.r1 no cambian")
        self.assertNotEqual(open_revision, None)
        type(self).redone = volume

    def test_c_reproducing_the_frozen_revision_gives_the_figures_by_phase_and_bench_of_then_bit_by_bit(self) -> None:
        """RF-022-25, RF-009-07, RF-009-11, RF-008-24: reproducir V01.r1 **sin proyecto** (con las fases congeladas, no con las de hoy, que ya son otras) da de la cubicación el mismo hash de su tabla y
        **las mismas cifras por fase y por banco bit a bit** (la tolerancia del tipo, 10⁻⁹), de la partición su capa igual, sin escribir nada y sin ``no reproducible``."""
        before = (files(self.root, skip=(), skip_dirs=("cache",)), change_counter(self.root), self.rows("SELECT uid, status FROM gb_operation ORDER BY rowid"))
        report = _last(reproduce.reproduce_steps(self.project, self.frozen))
        self.assertEqual((files(self.root, skip=(), skip_dirs=("cache",)), change_counter(self.root), self.rows("SELECT uid, status FROM gb_operation ORDER BY rowid")), before)
        self.assertEqual(report.not_reproducible, ())
        self.assertEqual([(check.role, check.same) for check in report.outputs if check.operation_uid == self.volume], [("volumes", True)])
        found = {(check.key, figures_mod.scope_json(check.scope)): check.reproduced for check in report.figures if check.operation_uid == self.volume}
        self.assertEqual(found, self.first, "las cifras por fase y banco de V01.r1, bit a bit")
        self.assertNotEqual(self.domain_cut(found, "A"), self.domain_cut(self.figures_of(self.redone), "A"), "no son las de hoy: son las de las fases congeladas")
        self.assertTrue(all(check.same for check in report.outputs if check.operation_uid == self.partition_op))
        self.assertTrue(all(check.tolerance == provenance.FIGURE_TOLERANCE for check in report.figures))
        self.assertTrue(report.matches)

    # --- Lo que cambia ----------------------------------------------------------------------------------------------------------------

    def moved_layer(self) -> Any:
        """La capa dibujada de las fases con el límite entre A y B en x = 100 (A de 10 a 100 y B de 100 a 210); los campos de área, con los valores nuevos."""
        layer = pp.Layer(DRAWN, "polygon", (prep.rect_entity(10.0, 10.0, 100.0, 110.0), prep.rect_entity(100.0, 10.0, 210.0, 110.0), prep.rect_entity(210.0, 10.0, 310.0, 110.0)),
                         prep.PHASE_COLUMNS, (("A", 1, "explotación", 1, 0, 9000.0), ("B", 2, "explotación", 1, 0, 11000.0), ("C", 3, "explotación", 0, 0, 10000.0)))
        return layer


if __name__ == "__main__":
    unittest.main()
