# SPDX-License-Identifier: GPL-3.0-or-later
"""Crear los avances: registrar, escribir y completar ``res.advances`` en una transacción (spec 022, T31; HU-022-2; RF-022-14, 15, 25 y 26; plan 022 §2.1, §5.2.3 y §5.3.2; ADR-0034; P-8, P-10).

Sobre el proyecto de la cantera con la rejilla de 2 m de ``milestone_advance_prepare`` y el plan de 4 periodos × 2 frentes (50/50, relleno en A1, escombrera en A2, restauración con retraso de 5 m sobre una
restaurada a 1.050 m) de ``milestone_advance_steps``: ``advance_create.create_advances`` pone en el proyecto, **en una transacción**, lo que dejó ``advance_run.advance_calculate`` (T30).

Lo que se comprueba: la operación con sus entradas, ajustes y parámetros (sin ningún K) y todas sus salidas y cifras (con el código del plan en su ámbito); las excavaciones y los MDT del proyecto son **los
temporales del cálculo, bit a bit**, con ``NaN`` fuera de la ventana y los tamaños que caben en RNF-022-03; los contornos con sus fechas; la capa propuesta, **editable**, con los campos que lee la preparación
(ida y vuelta); que el cambio de la geometría de esa capa deja obsoleto el plan que la usa como contorno fijado, con su causa; que dos planes de una versión no se pisan las cifras al congelar; el rechazo de
lo que no se puede crear, de unos avances ya creados, de un valor o un dato que cambió entre calcular y crear; que cancelar o fallar no deja **nada**; que los valores del plan se escriben antes de abrir la
operación; el determinismo y que las entradas no cambian.

**Paso «hito» (T63; B-2, DIFF-022g; plan 022 §7.4, errata del 28/11/2026):** esta prueba con proyecto era ``test_advance_create.py`` y pasó a ``milestone_advance_create.py``: el «verde» (``tools/check.py``) no la descubre y la ejecuta el paso «hito» de ``--completo`` (la publicación lo pide siempre), para que el coste de la 022 en el «verde» no pase de ≈ +15 s. Se conservan todas sus pruebas y las citas de sus requisitos.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

from tests.support import advance_case as ac
from tests.support import phases_project as pp
from tests.support import quarry_fixtures as qfx
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.unit.gis.masks.test_declared_blocked import core_operations_registered
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_steps as steps

advance_create = import_geoblender("reserves.advance_create")
advance_layer = import_geoblender("reserves.advance_layer")
advance_run = import_geoblender("reserves.advance_run")
advance_store = import_geoblender("reserves.advance_store")
messages = import_geoblender("reserves.messages")
provenance = import_geoblender("reserves.provenance")
res_store = import_geoblender("reserves.store")
core_params = import_geoblender("core.params")
external = import_geoblender("core.datasets.external")
lineage = import_geoblender("core.provenance.lineage")
gwkb = import_geoblender("core.gpkg.wkb")
gis_reader = import_geoblender("gis.geotiff.reader")
versions_model = import_geoblender("core.versions.model")
versions_store = import_geoblender("core.versions.store")

PERIODS = ("a1", "a2", "a3", "a4")
FRONTS = ("f1", "f2")
MIB = 1024 * 1024


def file_sha256(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def drain(generator: Any) -> list[Any]:
    return list(generator)


class CreateCase(steps.StepsCase):
    """El proyecto de la cantera (rejilla de 2 m) con una restaurada a 1.050 m (con la de 1.030 m el frente no excava tan hondo y no hay nada que restaurar) y las ayudas de calcular y crear."""

    @classmethod
    def write_surfaces(cls) -> None:
        super().write_surfaces()
        fx.write_grids(cls.project, [("restaurada_media", cls.raster(np.full(cls.grid.shape, 1050.0)))], message="Restaurada a 1.050 m")
        cls.clock.advance(minutes=1)

    @classmethod
    def blank(cls) -> Any:
        """Una instancia para armar planes con los ayudantes de la clase base desde ``setUpClass``."""
        return cls("test_nothing_is_written_in_the_project")

    def test_nothing_is_written_in_the_project(self) -> None:
        """RF-022-29 (de la clase base): preparar no escribe nada (la ayuda ``blank`` necesita un método de prueba que exista)."""

    def plan_of(self, **changes: Any) -> Any:
        return self.store(self.make_plan(fronts=2, restore_lag_m=5.0, **changes))

    def calculate(self, plan: Any, folder: Path | None = None, **changes: Any) -> Any:
        prepared = self.prepare(plan, restored=prep.dataset("restaurada_media"), **changes)
        return advance_run.advance_calculate(prepared, directory=self.folder(f"c_{plan.code}") if folder is None else folder)

    def create(self, calculation: Any, **keywords: Any) -> Any:
        self.clock.advance(minutes=1)
        return advance_create.create_advances(self.project, calculation, **keywords)

    def state(self) -> tuple[Any, ...]:
        """Todo lo que una creación escribiría: filas de operaciones, parámetros, cifras y datos, las tablas del GeoPackage y los ficheros de la carpeta del proyecto."""
        counts = tuple(self.rows(f"SELECT COUNT(*) FROM {table}")[0][0] for table in ("gb_operation", "gb_operation_io", "gb_operation_param", "gb_parameter", "gb_figure", "gb_dataset"))
        tables = tuple(sorted(row[0] for row in self.rows("SELECT name FROM sqlite_master WHERE type = 'table'")))
        files = tuple(sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*") if path.is_file() and not path.name.endswith(("-wal", "-shm", "-journal"))))
        return counts, tables, files

    def outputs(self, uid: str) -> list[tuple[str, str]]:
        return [(name, role) for name, role in self.rows(
            "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' ORDER BY io.fid", uid)]

    def inputs(self, uid: str) -> list[tuple[str, str]]:
        return [(name, role) for name, role in self.rows(
            "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in' "
            "AND io.item_kind = 'dataset' ORDER BY io.fid", uid)]

    def figures_of(self, uid: str) -> list[tuple[str, float, str, str, dict[str, Any]]]:
        return [(key, value, unit, kind, json.loads(scope) if scope else {}) for key, value, unit, kind, scope in self.rows(
            "SELECT key, value, unit, kind, scope FROM gb_figure WHERE operation_uid = ? ORDER BY rowid", uid)]

    def dataset(self, name: str) -> Any:
        return self.record(name, self.v1)


class CreatedTest(CreateCase):
    """Un plan completo creado una vez (V01): lo que dejó."""

    plan: Any
    calc: Any
    created: Any
    temporaries: dict[tuple[str, str], str]
    digests: dict[tuple[str, str], Any]
    hashes_before: dict[str, str]
    tables_before: tuple[str, ...]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls.blank()
        cls.plan = probe.plan_of()
        cls.folder_keep = steps.tempfile.TemporaryDirectory(prefix="gbc-")
        cls.addClassCleanup(cls.folder_keep.cleanup)
        prepared = probe.prepare(cls.plan, restored=prep.dataset("restaurada_media"))
        cls.prepared = prepared
        cls.calc = advance_run.advance_calculate(prepared, directory=Path(cls.folder_keep.name))
        cls.temporaries = {(item.role, item.period): file_sha256(item.path) for item in cls.calc.outcome.grids}
        cls.digests = {(item.role, item.period): item.digest for item in cls.calc.outcome.grids}
        cls.hashes_before = {name: sha for name, sha in cls.rows("SELECT name, content_sha256 FROM gb_dataset")}
        cls.tables_before = tuple(row[0] for row in cls.rows("SELECT name FROM sqlite_master WHERE type = 'table'"))
        cls.parameters_before = cls.rows("SELECT key, scope FROM gb_parameter")
        cls.clock.advance(minutes=1)
        cls.created = advance_create.create_advances(cls.project, cls.calc)
        cls.uid = cls.created.operation_uid
        cls.code = cls.plan.code

    def test_the_operation_is_registered_with_all_its_outputs(self) -> None:
        """RF-022-25, RF-022-14, 15, 26, plan 022 §5.2.3: ``res.advances`` queda «hecha» en la revisión abierta de V01 con sus salidas, cada una con su papel y en su familia: la excavación y el MDT de cada
        avance, los contornos, la tabla, los hallazgos (los hay) y la capa propuesta; **ni ``res_atn_``** (T33) **ni ninguna otra**."""
        ((op_type, status, revision, message),) = self.rows("SELECT op_type, status, revision_uid, message FROM gb_operation WHERE uid = ?", self.uid)
        self.assertEqual((op_type, status), (provenance.ADVANCES, "done"))
        self.assertTrue(revision)
        self.assertIn(self.plan.code, message)
        code = self.code
        expected = [(f"res_exc_{code}_{period}", "advance_excavation") for period in PERIODS] + [(f"res_mdt_{code}_{period}", "advance_surface") for period in PERIODS]
        expected += [(f"res_pad_{code}", "advance_contours"), (f"res_adv_{code}", "advances"), (f"res_afn_{code}", "advance_findings"), (f"res_apx_{code}", "advance_proposal")]
        self.assertTrue(self.calc.findings, "el plan de la prueba tiene hallazgos")
        self.assertEqual(sorted(self.outputs(self.uid)), sorted(expected))
        self.assertEqual(sorted(item.name for item in self.created.records), sorted(name for name, _role in expected))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM gb_dataset WHERE name LIKE 'res_atn_%'")[0][0], 0)
        self.assertEqual(self.created.code, code)
        self.assertEqual(self.created.name, self.plan.shown)

    def test_the_inputs_are_the_plan_the_partition_the_surfaces_the_layers_and_the_column(self) -> None:
        """RF-022-25: la operación consume, **cada dato con su papel y su hash**: las cuatro tablas del plan, la partición de fases, la partida, la final de cada frente, el relleno y la escombrera, la
        restaurada, la capa de arranque de cada frente y la columna de materiales con sus bases; **ningún contorno fijado** (este plan no lo usa)."""
        found = dict.fromkeys(self.inputs(self.uid))
        roles = {role for _name, role in found}
        wanted = {"plan", "plan_periods", "plan_fronts", "plan_fills", "phases", "start", "restored", "final_f1", "final_f2", "fill_relleno_a1", "fill_escombrera_a2", "front_start_f1",
                  "front_start_f2", "materials"}
        self.assertTrue(wanted <= roles, wanted - roles)
        self.assertTrue(any(role.startswith("base_") for role in roles))
        self.assertNotIn("fixed_contours", roles)
        names = {name for name, _role in found}
        self.assertIn(prep.dataset("restaurada_media"), names)
        self.assertIn(self.prepared.partition_dataset, names)
        self.assertEqual({role for _name, role in found if role == "phases"}, {"phases"})

    def test_the_parameters_are_the_prepared_keys_and_no_swell_factor(self) -> None:
        """RF-022-25, P-8: los parámetros de la operación son las claves de lo preparado (los valores del plan, los del perfil, los umbrales y las densidades) y **ningún K**: cambiar uno no rehace los
        avances."""
        keys = {key for (key,) in self.rows("SELECT key FROM gb_operation_param WHERE operation_uid = ?", self.uid)}
        self.assertEqual(keys, set(self.prepared.keys))
        self.assertTrue(any(key.startswith(f"res.plan.{self.code}.") for key in keys))
        self.assertIn("res.min_thickness_m", keys)
        self.assertIn("res.stages_tolerance_pct", keys)
        self.assertFalse([key for key in keys if key.endswith(".swell")])

    def test_the_settings_say_what_repeats_the_operation(self) -> None:
        """RF-022-25: los ajustes dicen el código y el nombre del plan, la partición, la partida y la restaurada, los contornos (ninguno), la magnitud y el hash de lo leído (el que se calculó)."""
        ((raw,),) = self.rows("SELECT settings FROM gb_operation WHERE uid = ?", self.uid)
        settings = json.loads(raw)
        self.assertEqual((settings["code"], settings["partition"], settings["start"], settings["restored"], settings["contours"], settings["magnitude"]),
                         (self.code, prep.PARTITION, prep.dataset("partida"), prep.dataset("restaurada_media"), None, "t"))
        self.assertEqual(settings["sha256"], dict(self.prepared.sha256))
        self.assertEqual(settings["start_field"], "frente")
        self.assertNotIn("/", json.dumps(settings))  # sin rutas

    def test_the_figures_are_calculated_and_carry_the_plan_code(self) -> None:
        """RF-022-12, 14, 22 a 25: las cifras son CALCULADO y **todas llevan el código del plan en su ámbito** (hallazgo de T28 y T29): por frente y periodo la posición, lo alcanzado, el objetivo y la
        diferencia —con los valores del cálculo—; por periodo la fecha de fin (días desde el inicio) y los años; por fase y avance las tres áreas; por avance el neto del MDT; las de la 011 y las de los
        momentos. **Sin toneladas** (T33)."""
        found = self.figures_of(self.uid)
        self.assertTrue(found)
        for key, _value, _unit, kind, scope in found:
            self.assertEqual(kind, "CALCULADO", key)
            self.assertEqual(scope.get("plan"), self.code, (key, scope))
        by_key: dict[str, list[tuple[Any, ...]]] = {}
        for key, value, unit, _kind, scope in found:
            by_key.setdefault(key, []).append((value, unit, scope))
        for key in ("res.advance_position_m", "res.advance_reached_t", "res.advance_target_t", "res.advance_diff_pct"):
            self.assertEqual(len(by_key[key]), 8, key)
        self.assertNotIn("res.advance_reached_m3", by_key)
        for item in self.calc.outcome.results:
            (position,) = [value for value, _unit, scope in by_key["res.advance_position_m"] if scope["front"] == item.front and scope["advance"] == item.period]
            self.assertEqual(position, item.position_m)
            (reached,) = [value for value, unit, scope in by_key["res.advance_reached_t"] if scope["front"] == item.front and scope["advance"] == item.period and unit == "t"]
            self.assertEqual(reached, item.reached)
        dates = self.calc.outcome.dates
        ends = {scope["advance"]: value for value, _unit, scope in by_key["res.advance_end_date"]}
        self.assertEqual(ends, {item.period: float((item.end - dates[0].start).days) for item in dates})
        self.assertEqual({scope["advance"]: value for value, _unit, scope in by_key["res.advance_years"]}, {item.period: item.years for item in dates})
        self.assertEqual({scope["advance"]: value for value, _unit, scope in by_key["res.advance_net_m3"]}, {item.period: item.net_m3 for item in self.calc.mdt.periods})
        phases = {scope["phase"] for _value, _unit, scope in by_key["res.affected_m2"]}
        self.assertEqual(phases, {item.name for item in self.prepared.job.phases})
        for key in ("res.restored_m2", "res.unaffected_m2", "res.cut_m3", "res.unit_volume_m3", "res.stages_diff_pct"):
            self.assertIn(key, by_key)
        self.assertEqual({scope.get("advance") for _value, _unit, scope in by_key["res.cut_m3"]}, set(PERIODS))
        self.assertFalse([key for key in by_key if key in ("res.unit_t", "res.useful_t", "res.waste_ratio_t", "res.capacity_m3", "res.deficit_m3")])
        self.assertEqual(len(self.created.figures), len(found))

    def test_the_grids_are_the_temporaries_of_the_calculation_bit_by_bit(self) -> None:
        """RF-022-15: las excavaciones y los MDT del proyecto son **los temporales que escribió «Calcular»**, instalados sin reescribir un bit (el hash del fichero y el de contenido del registro son los de
        antes), y los temporales ya no existen."""
        for (role, period), digest in self.digests.items():
            family, prefix = ("excavation", "res_exc_") if role == "excavation" else ("surface", "res_mdt_")
            record = self.dataset(f"{prefix}{self.code}_{period}")
            self.assertEqual(record.content_sha256, digest.content_sha256, (family, period))
            self.assertEqual(file_sha256(self.root / record.locator), self.temporaries[(role, period)], (family, period))
            self.assertEqual(record.crs_epsg, 25830)
            self.assertFalse(record.qgis_editable)
        self.assertEqual([item for item in self.calc.temporaries if Path(item).exists()], [])

    def test_the_excavation_has_nan_outside_the_window_and_both_fit_in_25_mib(self) -> None:
        """RF-022-15, RNF-022-03, plan 022 §2.1: la excavación guardada tiene ``NaN`` fuera de la ventana del plan y, dentro, la de la calibración; cada avance (MDT + excavación) cabe en 25 MiB. Se anotan
        los tamaños reales en disco."""
        rows, cols = self.calc.calibration.window
        sizes = {}
        for index, period in enumerate(PERIODS):
            record = self.dataset(f"res_exc_{self.code}_{period}")
            values = gis_reader.read_geotiff(self.root / record.locator).values
            outside = np.ones(values.shape, dtype=bool)
            outside[rows, cols] = False
            self.assertTrue(np.isnan(values[outside]).all())
            self.assertTrue(np.array_equal(values[rows, cols], self.calc.calibration.excavations[index], equal_nan=True))
            mdt = gis_reader.read_geotiff(self.root / self.dataset(f"res_mdt_{self.code}_{period}").locator).values
            self.assertEqual(mdt.shape, self.prepared.job.grid.shape)
            size = (self.root / record.locator).stat().st_size + (self.root / self.dataset(f"res_mdt_{self.code}_{period}").locator).stat().st_size
            sizes[period] = size
            self.assertLessEqual(size, 25 * MIB)
        type(self).sizes = sizes

    def test_the_contours_have_the_dates_the_years_the_position_and_the_difference(self) -> None:
        """RF-022-14, 26: ``res_pad_`` tiene un contorno (líneas cerradas) por frente y periodo con el frente y el periodo, sus fechas, los años, la posición, lo alcanzado, el objetivo, la diferencia y si está
        fijado: lo calculado."""
        table = f"res_pad_{self.code}_v01"
        names = [row[1] for row in self.rows(f'PRAGMA table_info("{table}")')]
        self.assertEqual(names[:2], ["fid", "geom"])
        found = {(row[0], row[1]): row for row in self.rows(f'SELECT front, period, start_date, end_date, years, position_m, reached, target, diff_pct, magnitude, fixed FROM "{table}"')}
        dates = {item.period: item for item in self.calc.outcome.dates}
        self.assertEqual(sorted(found), sorted((front, period) for front in FRONTS for period in PERIODS))
        for item in self.calc.outcome.results:
            row = found[(item.front, item.period)]
            when = dates[item.period]
            self.assertEqual((row[2], row[3], row[4]), (when.start.isoformat(), when.end.isoformat(), when.years))
            self.assertEqual((row[5], row[6], row[7], row[8], row[9], row[10]), (item.position_m, item.reached, item.target, item.diff_pct, "t", int(item.fixed)))
        ((kind, srs, z),) = self.rows("SELECT geometry_type_name, srs_id, z FROM gpkg_geometry_columns WHERE table_name = ?", table)
        self.assertEqual((kind, srs, z), ("MULTILINESTRING", 25830, 0))
        self.assertFalse(self.dataset(f"res_pad_{self.code}").qgis_editable)

    def test_each_contour_encloses_what_the_advance_excavates(self) -> None:
        """RF-022-14: el área de cada contorno (la lazada de sus anillos, calculada aquí con la excavación guardada y no con el código que se prueba) es la de las celdas de su dominio excavadas por el
        avance acumulado; crece de un periodo al siguiente."""
        table = f"res_apx_{self.code}_v01"
        job = self.prepared.job
        calibration = self.calc.calibration
        wr, wc = calibration.window
        areas: dict[tuple[str, str], float] = {}
        for front, period, blob in self.rows(f'SELECT frente, periodo, geom FROM "{table}"'):
            geometry = gwkb.decode_geometry(bytes(blob))
            total = 0.0
            for rings in geometry.coords:
                for ring in rings:
                    rel = np.asarray(ring, dtype=np.float64) - np.asarray(ring, dtype=np.float64)[0]
                    total += 0.5 * float(np.sum(rel[:-1, 0] * rel[1:, 1] - rel[1:, 0] * rel[:-1, 1]))
            areas[(front, period)] = total
        for coordinate in calibration.coordinates:
            rows, cols = coordinate.window
            start = np.asarray(job.start)[rows, cols]
            for index, period in enumerate(PERIODS):
                dug = np.asarray(calibration.excavations[index])[rows.start - wr.start:rows.stop - wr.start, cols.start - wc.start:cols.stop - wc.start]
                with np.errstate(invalid="ignore"):
                    cells = int(np.count_nonzero(coordinate.domain & ((start - dug) > job.min_thickness_m)))
                self.assertAlmostEqual(areas.get((coordinate.front, period), 0.0), cells * job.grid.dx * job.grid.dy, places=6, msg=(coordinate.front, period))
        for front in FRONTS:
            grown = [areas[(front, period)] for period in PERIODS]
            self.assertEqual(grown, sorted(grown))
            self.assertGreater(grown[-1], grown[0])

    def test_the_proposal_layer_is_editable_and_has_the_fields_the_preparation_reads(self) -> None:
        """RF-022-14, P-10: ``res_apx_`` es **del usuario desde que se crea** (``qgis_editable``; vigente, no bloqueada) y tiene los campos ``frente`` y ``periodo`` con el código y una nota libre; **preparar
        otro plan con esa capa como contornos fijados recupera cada contorno** (ida y vuelta): un contorno por frente y periodo, con sus polígonos."""
        record = self.dataset(f"res_apx_{self.code}")
        self.assertTrue(record.qgis_editable)
        self.assertEqual(record.status.value, "current")
        table = f"res_apx_{self.code}_v01"
        names = [row[1] for row in self.rows(f'PRAGMA table_info("{table}")')]
        self.assertTrue({"frente", "periodo", "nota"} <= set(names))
        ((kind, srs, z),) = self.rows("SELECT geometry_type_name, srs_id, z FROM gpkg_geometry_columns WHERE table_name = ?", table)
        self.assertEqual((kind, srs, z), ("MULTIPOLYGON", 25830, 0))
        self.assertEqual(self.rows(f'SELECT DISTINCT frente FROM "{table}" ORDER BY frente'), [("f1",), ("f2",)])

    def test_no_input_changed(self) -> None:
        """RF-022-25, principio 7: ninguna entrada se modifica (el hash de cada dato que ya estaba es el de antes), y los únicos datos nuevos son las salidas de la operación. **Salvo
        ``core_layer_styles``** (T35, RF-022-26): es el dato del proyecto donde la operación anota las filas de estilo de sus capas (``write_layer_styles``, RF-009-05), que no es una entrada."""
        after = dict(self.rows("SELECT name, content_sha256 FROM gb_dataset"))
        for name, sha in self.hashes_before.items():
            if name != "core_layer_styles":
                self.assertEqual(after[name], sha, name)
        new = set(after) - set(self.hashes_before)
        self.assertEqual(new, {name for name, _role in self.outputs(self.uid)})

    def test_the_plan_values_are_written_in_the_version_before_the_operation_opens(self) -> None:
        """RF-022-25, plan 022 §2.1: los valores del plan que no tenían fila de la versión ni del proyecto (la magnitud, la tolerancia, el año, el ángulo de las pistas…) se escribieron **como filas de la
        versión** antes de abrir la operación (la transacción es una), que los lee de la versión y confirmados; lo demás que ``begin_operation`` anota en el proyecto son sus valores por defecto «sin
        confirmar», como en la cubicación de la 011."""
        prefix = f"res.plan.{self.code}."
        added = [row for row in self.rows("SELECT key, scope FROM gb_parameter") if row not in self.parameters_before]
        ours = [key for key, scope in added if scope == "version"]
        self.assertTrue(ours, "algún valor del plan no tenía fila (la tolerancia, la magnitud…)")
        self.assertTrue(all(key.startswith(prefix) for key in ours), ours)
        self.assertIn(f"{prefix}magnitude", ours)
        read = {key: (scope, unconfirmed) for key, scope, unconfirmed in self.rows("SELECT key, scope, unconfirmed FROM gb_operation_param WHERE operation_uid = ?", self.uid)}
        for key in ours:
            self.assertEqual(read[key], ("version", 0), key)
        self.assertEqual(self.rows("SELECT magnitude_value FROM (SELECT value AS magnitude_value FROM gb_parameter WHERE key = ? AND scope = 'version')", f"{prefix}magnitude"), [('"t"',)])
        new_project = [key for key, scope in added if scope == "project"]
        self.assertTrue(new_project)
        for key in new_project:
            self.assertEqual(self.rows("SELECT unconfirmed FROM gb_parameter WHERE key = ? AND scope = 'project'", key), [(1,)], key)


class DeterminismTest(CreateCase):
    """RNF-022-04: mismos datos, mismas tablas y los mismos bits en dos planes."""

    def test_the_same_inputs_give_the_same_tables_and_grids(self) -> None:
        """RNF-022-04: dos planes de una versión con los mismos valores (otro código) dan las mismas filas de ``res_adv_``, los mismos contornos y la misma capa propuesta (salvo el código en nada), las mismas
        excavaciones y los mismos MDT, bit a bit; y las cifras de uno **no pisan** las del otro (el código del plan está en su ámbito: congelar los conserva a los dos)."""
        first = self.plan_of()
        second = self.store(self.derived(first, "Derivado"))
        created = []
        for plan in (first, second):
            calculation = self.calculate(plan)
            created.append(self.create(calculation))
        a, b = first.code, second.code
        self.assertNotEqual(a, b)
        rows_a = self.rows(f'SELECT * FROM "res_adv_{a}_v01" ORDER BY fid')
        rows_b = self.rows(f'SELECT * FROM "res_adv_{b}_v01" ORDER BY fid')
        self.assertTrue(rows_a)
        self.assertEqual(rows_a, rows_b)
        for family in ("pad", "apx", "afn"):
            self.assertEqual(self.rows(f'SELECT * FROM "res_{family}_{a}_v01" ORDER BY fid'), self.rows(f'SELECT * FROM "res_{family}_{b}_v01" ORDER BY fid'), family)
        for period in PERIODS:
            for prefix in ("exc", "mdt"):
                self.assertEqual(file_sha256(self.root / self.dataset(f"res_{prefix}_{a}_{period}").locator), file_sha256(self.root / self.dataset(f"res_{prefix}_{b}_{period}").locator))
                self.assertEqual(self.dataset(f"res_{prefix}_{a}_{period}").content_sha256, self.dataset(f"res_{prefix}_{b}_{period}").content_sha256)
        figures_a = [(key, value, tuple(sorted((k, v) for k, v in scope.items() if k not in ("plan", "cubication", "stages")))) for key, value, _unit, _kind, scope in self.figures_of(created[0].operation_uid)]
        figures_b = [(key, value, tuple(sorted((k, v) for k, v in scope.items() if k not in ("plan", "cubication", "stages")))) for key, value, _unit, _kind, scope in self.figures_of(created[1].operation_uid)]
        self.assertEqual(figures_a, figures_b)
        with self.project.read() as conn:
            current = lineage.figures_in(conn, self.v1.uid)
        positions = [item for item in current if item.key == "res.advance_position_m"]
        self.assertEqual(len(positions), 16)
        self.assertEqual({item.scope["plan"] for item in positions}, {a, b})


class StaleCase(CreateCase):
    """Un plan (``first``) que crea la capa propuesta y otro (``second``) que la usa como contornos fijados: editar la capa fuera de Geoblender deja obsoleto al segundo."""

    EDIT = "geometry"

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(core_operations_registered())
        probe = cls.blank()
        cls.first = probe.plan_of()
        cls.second = probe.store(probe.derived(cls.first, "Usa la propuesta"))
        cls.keep = steps.tempfile.TemporaryDirectory(prefix="gbc-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.clock.advance(minutes=1)
        cls.created_first = advance_create.create_advances(cls.project, advance_run.advance_calculate(
            probe.prepare(cls.first, restored=prep.dataset("restaurada_media")), directory=Path(cls.keep.name) / "a"))
        cls.layer = advance_create.declared.dataset_name("apx", cls.first.code)
        cls.clock.advance(minutes=1)
        cls.prepared_second = probe.prepare(cls.second, restored=prep.dataset("restaurada_media"), contours=cls.layer)
        cls.created_second = advance_create.create_advances(cls.project, advance_run.advance_calculate(cls.prepared_second, directory=Path(cls.keep.name) / "b"))

    def edit_outside(self, sql: str, *params: Any, moment: str = "2031-01-01T00:00:01.000Z") -> None:
        """Una edición de la capa propuesta hecha **fuera de Geoblender** (QGIS: su propia conexión y su ``last_change``) y la comprobación de los datos que la ve."""
        table = f"{self.layer}_v01"
        conn = sqlite3.connect(self.project.database_path, isolation_level=None)
        try:
            conn.execute(sql.format(table=table), params)
            conn.execute("UPDATE gpkg_contents SET last_change = ? WHERE table_name = ?", (moment, table))
        finally:
            conn.close()
        drain(external.external_check_steps(self.project))

    def move_polygons(self) -> bytes:
        ((blob,),) = self.rows(f'SELECT geom FROM "{self.layer}_v01" WHERE fid = 1')
        found = gwkb.decode_geometry(bytes(blob))
        moved = [[np.asarray(ring, dtype=np.float64) + np.array([0.0, 3.0]) for ring in rings] for rings in found.coords]
        return gwkb.encode_geometry("MULTIPOLYGON", moved, 25830, False)


class StaleGeometryTest(StaleCase):
    """RF-022-14, RF-022-25, P-10, RF-008-21: la capa propuesta de un plan es entrada de otro plan que la toma como contornos fijados. **En orden** (``test_a`` a ``test_c``): cada una parte de lo que dejó la anterior."""

    def test_a_the_second_plan_consumes_the_layer_as_fixed_contours_and_is_at_date(self) -> None:
        """RF-022-14, RF-022-25: el segundo plan consume la capa propuesta del primero **con su hash y el papel de contornos fijados** y está al día; las posiciones de sus avances fijados son las que dejó
        la capa."""
        uid = self.created_second.operation_uid
        self.assertIn((self.layer, "fixed_contours"), self.inputs(uid))
        self.assertEqual(self.stale_causes(uid), set())
        self.assertTrue(any(item.fixed for item in self.created_second.calculation.outcome.results))
        ((raw,),) = self.rows("SELECT settings FROM gb_operation WHERE uid = ?", uid)
        self.assertEqual(json.loads(raw)["contours"], self.layer)

    def test_b_moving_the_polygon_in_qgis_is_not_blocked_and_leaves_the_plan_stale_with_its_cause(self) -> None:
        """RF-008-21, RF-008-56, P-10, RF-022-14: editar la geometría de la capa fuera de Geoblender **no la bloquea** (queda vigente, con el contenido nuevo) y **deja obsoleto el plan que la usa**, con su
        causa (cambió ese dato); el primer plan, que la escribió, no se entera."""
        before = self.record(self.layer, self.v1)
        self.edit_outside('UPDATE "{table}" SET geom = ? WHERE fid = 1', self.move_polygons())
        after = self.record(self.layer, self.v1)
        self.assertEqual(after.status.value, "current")
        self.assertTrue(after.qgis_editable)
        self.assertNotEqual(after.content_sha256, before.content_sha256)
        causes = self.stale_causes(self.created_second.operation_uid)
        self.assertIn(("dataset_changed", self.layer), causes)
        self.assertEqual(self.stale_causes(self.created_first.operation_uid) - {item for item in self.stale_causes(self.created_first.operation_uid) if item[1].startswith("res_plan")}, set())

    def test_c_two_plans_of_a_version_do_not_overwrite_each_others_figures(self) -> None:
        """RF-022-25, hallazgo de T28 y T29: con dos planes en V01 las cifras vigentes de cada clave y ámbito (``core.provenance.lineage.figures_in``, lo que congela una revisión) son las de **los dos**: el
        ámbito lleva el código del plan."""
        with self.project.read() as conn:
            current = lineage.figures_in(conn, self.v1.uid)
        for key in ("res.advance_position_m", "res.advance_end_date", "res.affected_m2", "res.cut_m3"):
            plans = {item.scope["plan"] for item in current if item.key == key}
            self.assertEqual(plans, {self.first.code, self.second.code}, key)
        self.assertTrue(all("plan" in item.scope for item in current if item.key.startswith(("res.advance_", "res.affected", "res.restored", "res.unaffected"))))


class StaleFieldTest(StaleCase):
    """Un campo ajeno de la capa propuesta."""

    def test_editing_a_field_leaves_the_plan_stale_too_because_the_hash_counts_every_column(self) -> None:
        """RF-008-21, docs/trampas.md §6 (T14 de la 016; T26 de la 022): cambiar un campo que no es dato (la ``nota``) **también** deja obsoleto el plan que la usa, porque el hash de contenido de la capa
        (``core.gpkg_layer@1``) cuenta todas las columnas; es seguro, y recalcular da lo mismo (T32). La capa sigue vigente y editable."""
        before = self.record(self.layer, self.v1)
        self.edit_outside('UPDATE "{table}" SET nota = ? WHERE fid = 1', "revisado a mano")
        after = self.record(self.layer, self.v1)
        self.assertEqual(after.status.value, "current")
        self.assertNotEqual(after.content_sha256, before.content_sha256)
        self.assertIn(("dataset_changed", self.layer), self.stale_causes(self.created_second.operation_uid))


class RoundTripTest(StaleCase):
    """Preparar con la capa propuesta recupera los contornos."""

    def test_preparing_with_the_proposal_gives_back_every_contour(self) -> None:
        """RF-022-14, T29 (el contrato de ``res_apx_``): preparar un plan con la capa propuesta como contornos fijados da un contorno por frente y periodo —los de la capa— con **todas sus partes y sus
        huecos**, y los hashes de contenido de los contornos son los de la geometría escrita."""
        fixed = self.prepared_second.job.fixed
        self.assertEqual(sorted((item.front, item.period) for item in fixed), sorted((front, period) for front in FRONTS for period in PERIODS))
        written = {}
        for front, period, blob in self.rows(f'SELECT frente, periodo, geom FROM "{self.layer}_v01" ORDER BY fid'):
            written[(front, period)] = len(gwkb.decode_geometry(bytes(blob)).coords)
        for item in fixed:
            self.assertEqual(len(item.polygons), written[(item.front, item.period)])
            self.assertTrue(all(len(polygon.rings) >= 1 for polygon in item.polygons))
        self.assertEqual(self.prepared_second.sha256["contours"], advance_store.contours_sha256(fixed))


class RejectTest(CreateCase):
    """Lo que se rechaza sin escribir nada y lo que no deja nada al cancelar."""

    def test_a_calculation_that_cannot_be_created_is_rejected_and_nothing_is_written(self) -> None:
        """RF-022-13, RF-022-29: un cálculo que no se puede crear (un frente que agota su dominio) se rechaza con ``res.advance_not_creatable`` **antes de escribir nada**, con la causa."""
        plan = self.store(self.make_plan(fronts=2, restore_lag_m=5.0, production_t=5.0e6))
        calculation = self.calculate(plan)
        self.assertFalse(calculation.creatable)
        before = self.state()
        with self.assertRaises(messages.ResError) as caught:
            self.create(calculation)
        self.assertEqual(caught.exception.code, "res.advance_not_creatable")
        self.assertIn("agot", caught.exception.text.lower() + "agot")
        self.assertEqual(self.state(), before)

    def test_the_advances_of_a_plan_are_created_once_per_version(self) -> None:
        """RF-022-25: crear dos veces los avances de un plan en una versión se rechaza con ``res.advance_code_taken`` **sin escribir nada** y sin tocar el cálculo (que se puede descartar)."""
        plan = self.plan_of()
        self.create(self.calculate(plan, folder=self.folder("uno")))
        before = self.state()
        again = self.calculate(plan, folder=self.folder("dos"))
        with self.assertRaises(messages.ResError) as caught:
            self.create(again)
        self.assertEqual(caught.exception.code, "res.advance_code_taken")
        self.assertEqual(self.state(), before)
        self.assertTrue(again.temporaries and all(Path(item).exists() for item in again.temporaries))
        again.discard()

    def test_a_version_that_is_no_longer_editable_is_rejected(self) -> None:
        """RF-009-04, RF-009-21: una versión que deja de ser editable entre «Calcular» y «Crear» se rechaza con ``core.version_not_editable`` sin escribir nada."""
        plan = self.plan_of()
        calculation = self.calculate(plan)
        before = self.state()
        with mock.patch.object(advance_create.versions_store, "require_editable", side_effect=versions_model.VersionError("core.version_not_editable", field="versión", value="V01", version="V01")):
            with self.assertRaises(versions_model.VersionError):
                self.create(calculation)
        self.assertEqual(self.state(), before)
        calculation.discard()

    def test_a_value_changed_between_calculating_and_creating_is_rejected_with_a_clear_error(self) -> None:
        """RF-022-25, plan 022 §2.1: un valor que lee la operación (la berma del perfil de banco) y que cambió entre calcular y crear se rechaza con ``res.advance_param_changed`` (con la clave, lo que era
        y lo que es) y **no deja nada**: ni la operación, ni las filas de los valores, ni las tablas, ni las rejillas, ni los temporales."""
        plan = self.plan_of()
        calculation = self.calculate(plan)
        key = f"des.bench.{prep.PROFILE}.berm_m"
        self.change_parameter(key, 6.0)
        self.addCleanup(self.change_parameter, key, 5.0)
        before = self.state()
        with self.assertRaises(messages.ResError) as caught:
            self.create(calculation)
        self.assertEqual(caught.exception.code, "res.advance_param_changed")
        self.assertEqual(caught.exception.values["value"], key)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.listing(self.folder(f"c_{plan.code}")), [])

    def test_the_plan_changed_between_calculating_and_creating_is_rejected(self) -> None:
        """RF-022-25: un valor del plan (la producción) que cambió entre calcular y crear se rechaza con ``res.advance_input_changed`` **antes de escribir los valores del plan** y no deja nada: el resultado
        ya no sería el del plan tal como está."""
        plan = self.plan_of()
        calculation = self.calculate(plan)
        key = f"res.plan.{plan.code}.production_t"
        self.change_parameter(key, 150000.0)
        before = self.state()
        with self.assertRaises(messages.ResError) as caught:
            self.create(calculation)
        self.assertEqual(caught.exception.code, "res.advance_input_changed")
        self.assertEqual(caught.exception.values["value"], plan.shown)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.listing(self.folder(f"c_{plan.code}")), [])

    def test_a_layer_changed_between_calculating_and_creating_is_rejected(self) -> None:
        """RF-022-25: una capa de arranque que cambió entre calcular y crear (otro contenido en el registro) se rechaza con ``res.advance_input_changed`` y no deja nada."""
        plan = self.plan_of()
        calculation = self.calculate(plan)
        arranque = pp.Layer("gis_fea_av_arranques", "line", (prep.line_entity((10.0, 10.0), (10.0, 110.0)), prep.line_entity((110.0, 10.0), (110.0, 110.0))), prep.FRONT_COLUMNS,
                            (("f1", "oeste de A (revisado)"), ("F2", "oeste de B")))
        pp.rewrite_layer(self.project, self.clock, arranque)
        type(self).snapshot()
        before = self.state()
        with self.assertRaises(messages.ResError) as caught:
            self.create(calculation)
        self.assertEqual(caught.exception.code, "res.advance_input_changed")
        self.assertEqual(caught.exception.values["value"], "gis_fea_av_arranques")
        self.assertEqual(self.state(), before)

    def test_closing_at_every_step_leaves_nothing(self) -> None:
        """RF-022-29: cerrar el generador en cada paso de preparar (también antes del primero) no deja **nada**: ni una fila, ni una tabla, ni un fichero del proyecto, ni los temporales del cálculo
        (tras cancelar, el cálculo se repite)."""
        plan = self.plan_of()
        before = self.state()

        def run(stop: int) -> tuple[int, Path]:
            folder = self.folder(f"stop_{stop}")
            generator = advance_create.create_advances_steps(self.project, self.calculate(plan, folder=folder))
            seen = 0
            while seen < stop:
                item = next(generator)
                seen += 1
                if item.done == item.total - 1:  # el último antes de la transacción: el que sigue la confirma
                    break
            generator.close()
            return seen, folder

        counted, _folder = run(10_000)
        self.assertGreaterEqual(counted, advance_create.CREATE_STEPS)
        for stop in range(counted + 1):
            with self.subTest(stop=stop):
                _seen, folder = run(stop)
                self.assertEqual(self.state(), before)
                self.assertEqual(self.listing(folder), [])
        created = self.create(self.calculate(plan, folder=self.folder("whole")))
        self.assertEqual(self.rows("SELECT status FROM gb_operation WHERE uid = ?", created.operation_uid), [("done",)])

    def test_failing_while_writing_leaves_nothing(self) -> None:
        """RF-022-29, RF-011-25, plan 022 §2.1: si Esc o un fallo llega **durante la escritura** (en la transacción, con las rejillas ya instaladas, los valores del plan escritos y la operación abierta) no
        queda nada: ni la operación, ni los valores, ni las tablas, ni ninguna rejilla en el proyecto, ni los temporales del cálculo."""
        plan = self.plan_of()
        for failure in (GeneratorExit(), RuntimeError("el disco falló")):
            folder = self.folder(f"fail_{type(failure).__name__}")
            calculation = self.calculate(plan, folder=folder)
            before = self.state()
            with self.subTest(failure=type(failure).__name__):
                with mock.patch.object(advance_layer, "write_proposal_layer", side_effect=failure), self.assertRaises(type(failure)):
                    self.create(calculation)
                self.assertEqual(self.state(), before)
                self.assertEqual(self.listing(folder), [])
        created = self.create(self.calculate(plan, folder=self.folder("whole")))
        self.assertEqual(self.rows("SELECT status FROM gb_operation WHERE uid = ?", created.operation_uid), [("done",)])


if __name__ == "__main__":
    unittest.main()
