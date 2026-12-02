# SPDX-License-Identifier: GPL-3.0-or-later
"""Exportar las cifras de un plan: el CSV del resumen por etapa y los datos tipo informe (spec 022, T36; HU-022-5; RF-022-27; RF-011-24; RF-008-15, RF-008-30 y RF-008-31; plan 022 §5.1 y §5.2.3;
D-11 y D-29 de la 011).

Sobre el proyecto de la cantera de ``milestone_advance_tonnage_op`` (rejilla de 2 m, V01 con su partición, **dos** planes de 4 periodos × 2 frentes con relleno en A1 y escombrera en A2, cada uno con sus
avances y sus toneladas encadenadas). Exportar **no es una operación** (D-29): se lee de lo registrado, también con el proyecto en solo lectura. Lo que se comprueba:

- **Los datos tipo informe** (``PlanReportData``): cada valor es una fila de ``res_adv_`` o ``res_atn_`` o una cifra de la base de datos (ninguna a mano) con su clave, su ámbito, su valor float64
  **exacto**, su unidad, su tipo, sus marcas y su procedencia; lo único que no sale de ahí son las sumas y las relaciones por frente, el balance y los años acumulados, que dicen que son derivadas.
- **El CSV** para Excel en español (BOM, «;», CRLF, coma decimal): la cabecera, las tablas del resumen por etapa (litología, V, V esponjado, peso, total, estéril, útil, años, relleno, balance, E/U) por
  fase y por frente además del total y con el acumulado, las posiciones y fechas de fin, las áreas a dos estados y las cifras una a una con su tipo y sus marcas.
- **El destino** (como la 011), con el proyecto en solo lectura, por pasos y sin dejar nada a medias; **dos planes** de una versión por separado; determinista.

**Paso «hito» (T63; B-2, DIFF-022g; plan 022 §7.4, errata del 28/11/2026):** esta prueba con proyecto era ``test_advance_export.py`` y pasó a ``milestone_advance_export.py``: el «verde» (``tools/check.py``) no la descubre y la ejecuta el paso «hito» de ``--completo`` (la publicación lo pide siempre), para que el coste de la 022 en el «verde» no pase de ≈ +15 s. Se conservan todas sus pruebas y las citas de sus requisitos. Lo que no necesita proyecto (PureTest (sin proyecto)) se quedó en ``test_advance_export.py``, en el «verde».
"""

from __future__ import annotations

import codecs
import csv
import dataclasses
import datetime
import io
import math
import os
import re
import unittest
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from unittest import mock

from tests.support import plan_data as pdata
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_tonnage_op as op
from tests.unit.reserves import test_advance_tonnage as tt

advance_export = import_geoblender("reserves.advance_export")
advance_figures = import_geoblender("reserves.advance_figures")
advance_run = import_geoblender("reserves.advance_run")
advance_tonnage = import_geoblender("reserves.advance_tonnage")
export_011 = import_geoblender("reserves.export")
params = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
res_messages = import_geoblender("reserves.messages")
res_table = import_geoblender("reserves.table")
core_paths = import_geoblender("core.paths")
core_units = import_geoblender("core.units")
timeutil = import_geoblender("core.timeutil")
session_mod = import_geoblender("core.project.session")
gis_messages = import_geoblender("gis.messages")

NO_READ_ONLY = core_paths.ReadOnlyDirs.from_sources(None, [])
HYPOTHESIS = "depende de una hipótesis"
UNCONFIRMED = "depende de un valor sin confirmar"
STALE = "obsoleta"
MARKS = (HYPOTHESIS, UNCONFIRMED)
NUMBER = re.compile(r"-?\d+(,\d+)?")
"""Un número del CSV: coma decimal, sin separador de miles ni exponente."""
PERIODS = ("a1", "a2", "a3", "a4")
ANNEX = "Resumen por etapa"
ADVANCES = "Avances por frente"
AREAS = "Superficies a dos estados por fase"
FIGURES = "Cifras del plan"
ANNEX_HEADER = ["Etapa", "Fecha de fin", "Acumulado", "Frente", "Fase", "Litología", "Componente", "Nombre", "V (m³ in situ)", "V esponjado (m³)", "Peso (t)", "Total (t)", "Estéril (m³ in situ)",
                "Estéril (t)", "Útil (m³ in situ)", "Útil (t)", "Años", "Relleno: capacidad (m³)", "Estéril × K (m³)", "Balance (m³)", "E/U (m³/m³)", "E/U (t/t)", "Tipo", "Marcas", "Nota"]
ADVANCES_HEADER = ["Etapa", "Frente", "Fecha de fin", "Años", "Posición (m)", "Alcanzado", "Objetivo", "Unidad del objetivo", "Diferencia con el objetivo (%)", "Tipo", "Marcas"]
AREAS_HEADER = ["Etapa", "Fase", "Afectada (m²)", "Afectada (ha)", "Restaurada (m²)", "Restaurada (ha)", "No afectada (m²)", "No afectada (ha)", "Superficie de la fase (m²)", "Tipo", "Marcas"]
FIGURES_HEADER = ["Origen", "Operación", "Revisión", "Clave del dato", "Dato", "Etapa", "Hasta la etapa", "Frente", "Fase", "Cota inferior de la rodaja (m)", "Cota superior de la rodaja (m)", "Unidad",
                  "Componente", "Otro ámbito", "Valor", "Unidad de medida", "Tipo", "Marcas", "Nota"]
TOTAL_KEYS = ("total_t", "useful_m3", "waste_m3", "useful_t", "waste_t")


def _number(text: str) -> float | None:
    return None if text == "" else float(text.replace(",", "."))


def _local(moment: str) -> str:
    return timeutil.parse_utc(moment).astimezone().strftime("%d/%m/%Y %H:%M")


def read_csv(data: bytes) -> tuple[dict[str, list[list[str]]], dict[str, tuple[list[str], list[list[str]]]]]:
    """La cabecera (primera celda → el resto de cada fila con ella) y las secciones (título → títulos de sus columnas y sus filas): se separan por las filas vacías."""
    lines = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), delimiter=";"))
    blocks: list[list[list[str]]] = [[]]
    for line in lines:
        if line:
            blocks[-1].append(line)
        else:
            blocks.append([])
    head: dict[str, list[list[str]]] = {}
    for line in blocks[0]:
        head.setdefault(line[0], []).append(line[1:])
    return head, {block[0][0]: (block[1], block[2:]) for block in blocks[1:] if block}


def hand_key(quantity: str) -> str:
    """La clave del dato de una fila de las tablas **a mano**: la de su cifra o, si no la tiene, su nombre en la tabla."""
    for found in (res_table.QUANTITIES, advance_figures.AREA_QUANTITIES, advance_tonnage.TONNAGE_QUANTITIES):
        if quantity in found:
            return found[quantity].figure or quantity
    return "res.advance_net_m3" if quantity == "mdt_net_m3" else quantity


def hand_scope(code: str, entry: Any) -> dict[str, Any]:
    """El ámbito de una fila de ``res_adv_`` o ``res_atn_`` **a mano** (véase el módulo): el plan, el avance o el ``until`` del acumulado, el frente si lo tiene, la fase o «fuera», la rodaja y la unidad."""
    row = entry.row
    scope: dict[str, Any] = {"plan": code}
    if entry.advance.startswith("Σ"):
        scope["until"] = entry.advance.removeprefix("Σ")
    else:
        scope["advance"] = entry.advance
    if entry.front not in ("*", "—"):
        scope["front"] = entry.front
    if row.domain == "":
        scope["outside"] = "Fuera de los dominios"
    elif row.domain != "*":
        scope["phase"] = row.domain
    for name, value in (("bench_z0", row.bench_z0), ("bench_z1", row.bench_z1), ("unit", row.unit), ("component", row.component)):
        if value is not None:
            scope[name] = value
    return scope


class ExportCase(op.TonnageCase):
    """Dos planes con sus avances y sus toneladas, creados una vez, y las ayudas de leer lo registrado."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.content_readers())
        probe = cls.blank()
        cls.plan_one = probe.plan_of()
        cls.plan_two = probe.store(probe.derived(cls.plan_one, "Segundo plan", production_t=80000.0))
        cls.keep = op.create_tests.steps.tempfile.TemporaryDirectory(prefix="gbe-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.results = {}
        for label, plan in (("a", cls.plan_one), ("b", cls.plan_two)):
            calculation = advance_run.advance_calculate(probe.prepare(plan, restored=prep.dataset("restaurada_media")), directory=Path(cls.keep.name) / label)
            cls.clock.advance(minutes=1)
            cls.results[plan.code] = (calculation, op.drain(op.tonnage_op.create_with_tonnage_steps(cls.project, calculation)))
        cls.code = cls.plan_one.code
        cls.exports = cls.root / "exports"
        cls.exports.mkdir(exist_ok=True)

    def plan_export(self, code: str | None = None, **keywords: Any) -> Any:
        return advance_export.plan_export(self.project, self.code if code is None else code, version=keywords.pop("version", self.v1.code), **keywords)

    def write(self, export: Any, target: Path, **keywords: Any) -> Path:
        return advance_export.write_plan_csv(export, target, project=self.project, read_only=keywords.pop("read_only", NO_READ_ONLY), **keywords)

    def uids(self, code: str | None = None) -> tuple[str, str]:
        """Las operaciones de los avances y de las toneladas del plan: sus uid."""
        _calculation, result = self.results[self.code if code is None else code]
        return result.created.operation_uid, result.tonnage.operation_uid

    def hand_values(self, code: str) -> list[tuple[Any, ...]]:
        """Lo que dan las tablas de ``code`` a mano: (clave, ámbito, valor, unidad, notas, operación) por fila, las de los avances y después las de las toneladas, sin las de volumen de las toneladas
        que repiten las de los avances."""
        advances, tonnage = self.uids(code)
        found: list[tuple[Any, ...]] = []
        seen = set()
        for rows, uid in ((self.adv_rows(code), advances), (self.atn_rows(code), tonnage)):
            for entry in rows:
                row = entry.row
                key, scope = hand_key(row.quantity), hand_scope(code, entry)
                identity = (key, tuple(sorted(scope.items())))
                if uid == tonnage and row.quantity == "volume_m3" and identity in seen:
                    continue
                seen.add(identity)
                found.append((key, scope, row.value, row.unit_code, row.notes, uid))
        return found

    def stored_figures(self, code: str) -> list[tuple[Any, ...]]:
        """Las cifras de las dos operaciones del plan en la base de datos (clave, ámbito, valor, unidad, tipo, operación), en su orden."""
        found = []
        for uid in self.uids(code):
            found += [(key, scope, value, unit, kind, uid) for key, value, unit, kind, scope in self.figures_of(uid)]
        return found

    def table_of(self, rows: list[Any]) -> dict[tuple[str, str, str, str | None, str | None, str], float | None]:
        """(avance, frente, dominio, unidad, componente, dato) → valor de las filas sin rodaja de ``rows``."""
        return {(item.advance, item.front, item.row.domain, item.row.unit, item.row.component, item.row.quantity): item.row.value for item in rows if item.row.bench_z0 is None and item.row.bench_z1 is None}


class ReportDataTest(ExportCase):
    """RF-022-27, RF-008-30, RF-008-31: los datos tipo informe enlazados a sus cifras. **En orden** (``test_a`` a ``test_g``): las últimas cambian el proyecto y lo dejan como estaba."""

    def test_a_every_value_is_a_row_of_the_tables_or_a_figure_of_the_project_exact_and_typed(self) -> None:
        """RF-022-27: los datos tipo informe son, **en su orden**, las filas de ``res_adv_`` y de ``res_atn_`` (sin las de volumen que repiten las de los avances) y las cifras de la base de datos
        que las tablas no recogen, cada una con su clave (la de su cifra o el nombre de su dato), su ámbito, su valor float64 **exacto** (ninguno redondeado ni tecleado), su unidad de ``core.units``, su
        tipo (CALCULADO), sus marcas de hoy y su procedencia (la operación y su revisión); lo que no se puede dar es ``None`` con su nota."""
        export = self.plan_export()
        data = export.report
        advances, tonnage = self.uids()
        tables = [item for item in data.values if item.origin == "table"]
        wanted = self.hand_values(self.code)
        self.assertEqual([(item.key, dict(item.scope), item.value, item.unit, item.notes, item.operation) for item in tables], [(k, s, v, u, n, o) for k, s, v, u, n, o in wanted])
        covered = {item.key for item in tables}
        figures = [item for item in data.values if item.origin == "figure"]
        self.assertEqual([(item.key, dict(item.scope), item.value, item.unit, item.kind, item.operation) for item in figures],
                         [(k, s, v, u, kind, o) for k, s, v, u, kind, o in self.stored_figures(self.code) if k not in covered])
        keys = {item.key for item in figures}
        self.assertTrue({"res.advance_position_m", "res.advance_end_date", "res.advance_years", "res.advance_diff_pct", "res.advance_target_t", "res.advance_reached_t"} <= keys)
        by_key = {item.key for item in tables}
        for key, _scope, value, _unit, _kind, _uid in self.stored_figures(self.code):  # ninguna cifra de lo recogido se pierde: su valor está entre los de su dato
            if key in covered:
                self.assertIn(value, [item.value for item in tables if item.key == key], key)
        self.assertIn("res.unit_t", by_key)
        self.assertIn("in_situ_m3", by_key)
        revision = {uid: self.operation(uid)["revision_uid"] for uid in (advances, tonnage)}
        self.assertEqual(len(set(revision.values())), 1)
        for item in data.values:
            with self.subTest(key=item.key, scope=dict(item.scope)):
                self.assertTrue(item.value is None or (type(item.value) is float and math.isfinite(item.value)))
                if item.value is None:
                    self.assertTrue(item.notes)
                self.assertIn(item.unit, core_units.UNITS)
                self.assertEqual(item.kind, "CALCULADO")
                self.assertEqual(item.marks, MARKS)
                self.assertIn(item.operation, (advances, tonnage))
                self.assertEqual(item.revision, "V01.r1")
                self.assertTrue(item.label)
                self.assertIn(item.origin, ("table", "figure", "derived"))
        self.assertTrue([item for item in data.values if item.value is None], "las relaciones sin material útil no tienen valor y lo dicen")
        self.assertEqual({item.operation for item in data.values if item.origin == "table" and item.key.startswith("res.cut")}, {advances})
        self.assertEqual({item.operation for item in data.values if item.key == "res.unit_t"}, {tonnage})

    def test_b_the_values_are_found_by_key_and_scope_and_read_with_the_decimals_of_ui_07(self) -> None:
        """RF-022-27, UI-07: ``select`` da los valores de una clave con un ámbito (para los planos y los informes: sin teclear nada) y ``text`` los presenta con los decimales de su unidad
        (``reserves.table.DECIMALS``: m³ y t sin decimales, las relaciones con dos, las hectáreas con dos) y la coma del idioma; el valor, sin redondear."""
        data = self.plan_export().report
        (total,) = data.select("res.total_t", advance="a2", plan=self.code, phase=None, front=None, outside=None, unit=None)
        wanted = {(item.advance, item.front, item.row.domain, item.row.unit, item.row.component, item.row.quantity): item.row.value for item in self.atn_rows(self.code)
                  if item.row.bench_z0 is None and item.row.bench_z1 is None}
        self.assertEqual(total.value, wanted[("a2", "*", "*", None, None, "total_t")])
        self.assertEqual(total.text(), res_table.quantity_text(total.value, "t"))
        self.assertNotEqual(total.text(), repr(total.value))
        (ratio,) = data.select("res.waste_ratio_m3", advance="a2", plan=self.code, phase=None, front=None, outside=None)
        self.assertEqual(ratio.text(), res_table.quantity_text(ratio.value, "m3/m3"))
        (position,) = data.select("res.advance_position_m", advance="a1", front="f1")
        self.assertEqual(position.text(), res_table.quantity_text(position.value, "m"))
        (years,) = data.select("res.advance_years", advance="a1")
        self.assertEqual(years.text(), f"1,00 {core_units.symbol('yr')}")
        self.assertEqual(data.select("res.no_such_figure"), ())
        self.assertEqual(len(data.select("res.advance_position_m")), 8)

    def test_c_by_front_and_by_phase_add_up_to_the_total_and_the_derived_say_so(self) -> None:
        """RF-022-27 (D-11: por fase y por frente además del total): en cada periodo y en cada acumulado, las fases (más lo que no es de ninguna fase) suman el total y los frentes (más lo que no es de
        ninguno) también, para los m³ y las toneladas de lo útil y lo estéril y el estéril × K; las sumas por frente y la relación estéril/útil de cada frente (calculada con sus sumas) son **derivadas**
        y lo dicen en su nota; sin material útil, sin valor y con su nota."""
        data = self.plan_export().report
        derived = [item for item in data.values if item.origin == "derived"]
        self.assertTrue(derived)
        for stage in (*({"advance": code} for code in PERIODS), *({"until": code} for code in PERIODS)):
            for key in ("res.total_t", "res.useful_m3", "res.waste_m3", "res.useful_t", "res.waste_t", "res.waste_swollen_m3"):
                with self.subTest(stage=stage, key=key):
                    (total,) = data.select(key, phase=None, front=None, outside=None, **stage)
                    phases = [item for item in data.select(key, **stage) if "phase" in item.scope or "outside" in item.scope]
                    self.assertEqual(len(phases), 4, "A, B, C y fuera de los dominios")
                    tt.close(self, math.fsum(item.value for item in phases), total.value, what="las fases")
                    fronts = [item for item in data.select(key, **stage) if "front" in item.scope and "phase" not in item.scope]
                    unfronted = [item for item in phases if "front" not in item.scope]
                    self.assertEqual({item.scope["front"] for item in fronts}, {"f1", "f2"})
                    self.assertEqual({item.origin for item in fronts}, {"derived"})
                    self.assertTrue(all(item.notes for item in fronts))
                    tt.close(self, math.fsum(item.value for item in (*fronts, *unfronted)), total.value, what="los frentes")
            (front,) = [item for item in data.select("res.waste_ratio_m3", front="f1", **stage) if "phase" not in item.scope]
            (useful,) = [item for item in data.select("res.useful_m3", front="f1", **stage) if "phase" not in item.scope]
            (waste,) = [item for item in data.select("res.waste_m3", front="f1", **stage) if "phase" not in item.scope]
            self.assertEqual(front.value, waste.value / useful.value)
        (empty,) = [item for item in data.select("res.waste_ratio_m3", advance="a1", phase="C")]
        self.assertIsNone(empty.value)
        self.assertEqual(empty.notes, ("res.note_no_useful",))

    def test_d_the_balance_is_the_capacity_less_the_swollen_waste_and_the_deficit_is_known(self) -> None:
        """RF-022-27, RF-022-20 (D-11: balance): el balance de cada periodo es la capacidad de lo declarado menos el estéril × K acumulado (m³; **negativo = déficit**); el déficit conocido de las
        pruebas de T33 (el de ``res.deficit_m3``, a mano: Σ estéril × K − capacidad) es su opuesto donde lo hay; los años acumulados son la suma de los de los periodos."""
        data = self.plan_export().report
        swell = {item.code: item.swell for item in pdata.COLUMN}
        swollen = self.swollen_by_hand(self.code, swell)
        capacity = self.capacity_by_hand()
        cumulative = 0.0
        for number, period in enumerate(PERIODS, start=1):
            cumulative += swollen[period]
            (balance,) = data.select("balance_m3", advance=period)
            self.assertEqual(balance.origin, "derived")
            self.assertEqual(balance.unit, "m3")
            tt.close(self, balance.value, capacity[period] - cumulative, what=f"balance de {period}")
            (deficit,) = data.select("res.deficit_m3", advance=period)
            (stored,) = data.select("res.capacity_m3", advance=period)
            self.assertEqual(balance.value, stored.value - data.select("res.waste_swollen_m3", until=period, phase=None, front=None, outside=None)[0].value)
            self.assertEqual(max(0.0, -balance.value), deficit.value)
            (years,) = data.select("res.advance_years", until=period)
            self.assertEqual((years.origin, years.value), ("derived", float(number)))
        self.assertLess(data.select("balance_m3", advance="a2")[0].value, 0.0, "el segundo periodo tiene déficit")
        tt.close(self, -data.select("balance_m3", advance="a2")[0].value, swollen["a1"] + swollen["a2"] - capacity["a2"], what="el déficit del segundo periodo, a mano")
        # A mano: con los dos frentes a 29,1335 m del arranque al acabar A2, la escalera y las unidades de ``plan_data`` celda a celda (10.000 m² por frente, las de arriba se cortan antes) dan
        # 24.902,77 m³ de estéril esponjado por frente: 2 × 24.902,77 − 16.000 de la escombrera = 33.805,54 m³.
        self.assertAlmostEqual(-data.select("balance_m3", advance="a2")[0].value, 33805.54, delta=1.0)


class CsvTest(ExportCase):
    """RF-022-27, RF-011-24: el CSV que Excel en español abre, con las columnas del resumen por etapa."""

    def test_e_the_csv_is_for_excel_in_spanish_with_the_header_of_the_plan(self) -> None:
        """RF-022-27, RF-011-24, D-11: UTF-8 con BOM, «;», CRLF y los números con coma decimal sin separador de miles ni exponente; la cabecera dice el plan, el proyecto, la versión y la revisión, las
        dos operaciones (revisión, fecha y Geoblender), las superficies con el nombre y el hash de contenido que consumieron, los parámetros con su valor, su unidad, su tipo y su ámbito (producción,
        tolerancia, retraso, ángulo, años…), la fecha de la exportación y la versión de Geoblender; sigue el resumen por etapa y las demás secciones, cada una con sus títulos."""
        export = self.plan_export()
        target = self.exports / export.default_name
        self.assertEqual(export.default_name, f"{self.code}_V01.r1.csv")
        self.assertEqual(self.write(export, target), target)
        data = target.read_bytes()
        self.assertTrue(data.startswith(codecs.BOM_UTF8))
        self.assertEqual(data, advance_export.csv_bytes(export))
        self.assertNotIn(b"\r\r", data)
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        head, sections = read_csv(data)
        self.assertEqual(head["Plan de avances"], [[self.plan_one.shown, self.code]])
        self.assertEqual(head["Proyecto"], [[self.project.name]])
        self.assertEqual(head["Versión"], [[self.v1.label, "BORRADOR"]])
        self.assertEqual(head["Revisión"], [["V01.r1", "abierta"]])
        advances, tonnage = self.uids()
        done = {uid: (finished, version) for uid, finished, version in self.rows("SELECT uid, finished_at, geoblender_version FROM gb_operation WHERE uid IN (?, ?)", advances, tonnage)}
        self.assertEqual(head["Operación"], [[label, "V01.r1", _local(done[uid][0]), done[uid][1]] for label, uid in (("Avances por periodo", advances), ("Toneladas de los avances", tonnage))])
        entries = {line[0]: line[1:] for line in head["Entrada"]}
        used = {role: (name, sha) for role, name, sha in self.rows("SELECT io.role, d.name, io.content_sha256 FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid "
                                                                   "WHERE io.operation_uid = ? AND io.direction = 'in' AND io.item_kind = 'dataset'", advances)}
        self.assertEqual(entries["Superficie de partida"], list(used["start"]))
        self.assertEqual(entries["Superficie restaurada"], list(used["restored"]))
        self.assertEqual(entries["Superficie final del frente F1"], list(used["final_f1"]))
        self.assertEqual(entries["Columna de materiales"], list(used["materials"]))
        self.assertEqual(entries["Fases"], list(used["phases"]))
        self.assertEqual(entries["Relleno o escombrera declarados «Relleno del hueco»"], list(self.rows(
            "SELECT d.name, io.content_sha256 FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.role = 'fill_relleno_a1'", tonnage)[0]))
        parameters = {line[1]: line for line in head["Parámetro"]}
        production = parameters[f"res.plan.{self.code}.production_t"]
        self.assertEqual((production[1], production[2], production[4], production[6]), (f"res.plan.{self.code}.production_t", "100000", "HIPÓTESIS", "V01"))
        self.assertEqual(parameters[f"res.plan.{self.code}.tolerance_pct"][4], "ADOPTADO")
        self.assertEqual(parameters[f"res.plan.{self.code}.start_date"][2], "2027-01-01")
        self.assertIn(f"res.plan.{self.code}.restore_lag_m", parameters)
        self.assertIn(f"res.plan.{self.code}.restore_angle_deg", parameters)
        self.assertIn(params.swell_key(pdata.COLUMN[0].code), parameters)
        self.assertEqual(head["Fecha de la exportación"], [[_local(timeutil.format_utc(self.clock.now()))]])
        self.assertEqual(head["Versión de Geoblender"], [[self.project.session.geoblender_version]])
        self.assertEqual(list(sections), [ANNEX, ADVANCES, AREAS, FIGURES])
        self.assertEqual([sections[name][0] for name in sections], [ANNEX_HEADER, ADVANCES_HEADER, AREAS_HEADER, FIGURES_HEADER])
        number_cells = 0
        for _name, (_titles, rows) in sections.items():
            for line in rows:
                self.assertEqual(len(line), len(_titles))
                for cell in line:
                    if cell and re.fullmatch(r"-?[\d.,]+(e[-+]?\d+)?", cell) and (cell.count(",") + cell.count(".")):
                        number_cells += 1
                        self.assertIsNotNone(NUMBER.fullmatch(cell), f"coma decimal, sin separador de miles ni exponente: {cell}")
        self.assertGreater(number_cells, 1000)

    def test_e2_an_up_to_date_plan_has_no_state_row_and_no_cause(self) -> None:
        """RF-022-27, DIFF-022i: un plan **al día** no avisa: su cabecera no tiene causa (``stale`` vacío), el CSV no lleva la fila «Estado del plan» (el formato de las demás no cambia) y
        ``stale_cause`` da ``""`` en los dos idiomas."""
        export = self.plan_export()
        self.assertEqual(export.header.stale, "")
        head, _sections = read_csv(advance_export.csv_bytes(export))
        self.assertNotIn(advance_export.STATE_ROW, head)
        for language in ("es", "en"):
            self.assertEqual(advance_export.stale_cause(self.project, self.code, version=self.v1.code, language=language), "")

    def test_f_the_annex_iii_has_its_columns_by_stage_with_the_cumulative_and_by_phase_and_front(self) -> None:
        """RF-022-27, D-11: por etapa (cada periodo y su acumulado) y por ámbito (el total, cada frente con sus fases, lo que no es de ningún frente y fuera de los dominios): una fila de resumen
        con el total, el estéril, lo útil, los años, el relleno (capacidad), el estéril × K, el balance y la relación E/U, y una fila por litología (y componente) con su V, su V esponjado y su peso;
        cada valor es **el de la tabla de toneladas** (exacto) y cada fila lleva su tipo, sus marcas y su nota."""
        export = self.plan_export()
        head, sections = read_csv(advance_export.csv_bytes(export))
        titles, rows = sections[ANNEX]
        wide = [dict(zip(titles, line, strict=True)) for line in rows]
        atn = self.atn_rows(self.code)
        table = self.table_of(atn)
        stage_names = {code: self.plan_one.periods[number].name for number, code in enumerate(PERIODS)}
        front_names = {"*": "Todos", "—": "Sin frente", "f1": "F1", "f2": "F2"}
        domain_names = {"*": "Todas", "": "Fuera de los dominios"}
        names = {unit.code: unit.name for unit in self.column().units}
        found = {}
        for item in wide:
            key = (item["Etapa"], item["Acumulado"], item["Frente"], item["Fase"], item["Litología"], item["Componente"])
            self.assertNotIn(key, found, "una fila por etapa, ámbito y litología")
            found[key] = item
            self.assertEqual(item["Tipo"], "CALCULADO")
            self.assertTrue(item["Marcas"].startswith(HYPOTHESIS))
        lithologies = [entry for entry in atn if entry.row.quantity == "in_situ_m3" and entry.row.bench_z0 is None and entry.row.bench_z1 is None]
        self.assertEqual(sum(1 for item in wide if item["Litología"]), len(lithologies))
        for entry in lithologies:
            row = entry.row
            label = entry.advance.removeprefix("Σ")
            key = (stage_names[label], "sí" if entry.advance.startswith("Σ") else "no", front_names.get(entry.front, entry.front), domain_names.get(row.domain, row.domain), row.unit, row.component or "")
            item = found[key]
            self.assertEqual(item["Nombre"], names[row.unit])
            self.assertEqual(_number(item["V (m³ in situ)"]), row.value)
            self.assertEqual(_number(item["V esponjado (m³)"]), table[(entry.advance, entry.front, row.domain, row.unit, row.component, "swell_m3")])
            self.assertEqual(_number(item["Peso (t)"]), table[(entry.advance, entry.front, row.domain, row.unit, row.component, "mass_t")])
        summaries = [item for item in wide if not item["Litología"]]
        self.assertEqual(len(summaries), 8 * 7, "ocho etapas por siete ámbitos")
        by_front: dict[tuple[str, str], Any] = {}
        for entry in atn:
            row = entry.row
            if row.quantity != "total_t" or row.bench_z0 is not None or row.bench_z1 is not None or row.domain == "*":
                continue
            label = entry.advance.removeprefix("Σ")
            item = found[(stage_names[label], "sí" if entry.advance.startswith("Σ") else "no", front_names[entry.front], domain_names.get(row.domain, row.domain), "", "")]
            by_front[(entry.advance, row.domain)] = item
            self.assertEqual(_number(item["Total (t)"]), row.value)
            for column, quantity in (("Estéril (m³ in situ)", "waste_m3"), ("Estéril (t)", "waste_t"), ("Útil (m³ in situ)", "useful_m3"), ("Útil (t)", "useful_t"),
                                     ("E/U (m³/m³)", "waste_ratio_m3"), ("E/U (t/t)", "waste_ratio_t"), ("Estéril × K (m³)", "waste_swollen_m3")):
                self.assertEqual(_number(item[column]), table[(entry.advance, entry.front, row.domain, None, None, quantity)], (column, entry.advance, row.domain))
        for stage in (*PERIODS, *(f"Σ{code}" for code in PERIODS)):  # el total, con los años, el relleno y el balance
            label = stage.removeprefix("Σ")
            item = found[(stage_names[label], "sí" if stage.startswith("Σ") else "no", "Todos", "Todas", "", "")]
            self.assertEqual(_number(item["Total (t)"]), table[(stage, "*", "*", None, None, "total_t")])
            self.assertEqual(_number(item["Estéril × K (m³)"]), table[(stage, "*", "*", None, None, "waste_swollen_m3")])
            self.assertEqual(_number(item["E/U (m³/m³)"]), table[(stage, "*", "*", None, None, "waste_ratio_m3")])
            self.assertEqual(_number(item["Años"]), float(PERIODS.index(label) + 1 if stage.startswith("Σ") else 1))
            if stage.startswith("Σ"):
                self.assertEqual((item["Relleno: capacidad (m³)"], item["Balance (m³)"]), ("", ""))
            else:
                self.assertEqual(_number(item["Relleno: capacidad (m³)"]), table[(stage, "*", "*", None, None, "capacity_m3")])
                swollen = table[(f"Σ{stage}", "*", "*", None, None, "waste_swollen_m3")]
                tt.close(self, _number(item["Balance (m³)"]), table[(stage, "*", "*", None, None, "capacity_m3")] - swollen, what=f"balance de {stage}")
                self.assertEqual(_number(item["Balance (m³)"]) < 0.0, table[(stage, "*", "*", None, None, "deficit_m3")] > 0.0)
        no_useful = found[(stage_names["a1"], "no", "Sin frente", "C", "", "")]
        self.assertEqual((no_useful["E/U (m³/m³)"], no_useful["Nota"]), ("", res_messages.render("res.note_no_useful", language="es")))
        derived = found[(stage_names["a2"], "no", "F1", "Todas", "", "")]
        self.assertIn("suma de las fases del frente", derived["Nota"])
        self.assertEqual(_number(derived["Total (t)"]), table[("a2", "f1", "A", None, None, "total_t")])
        start = datetime.date.fromisoformat("2027-01-01")
        days = {scope["advance"]: value for key, value, _unit, _kind, scope in self.figures_of(self.uids()[0]) if key == "res.advance_end_date"}
        self.assertEqual({found[(stage_names[code], "no", "Todos", "Todas", "", "")]["Fecha de fin"] for code in PERIODS}, {(start + datetime.timedelta(days=days[code])).isoformat() for code in PERIODS})
        self.assertEqual({found[(stage_names[code], "sí", "Todos", "Todas", "", "")]["Fecha de fin"] for code in PERIODS}, {(start + datetime.timedelta(days=days[code])).isoformat() for code in PERIODS})
        self.assertEqual(len(by_front), 8 * 4)

    def test_g_the_positions_dates_and_areas_are_the_figures_of_the_plan(self) -> None:
        """RF-022-27, RF-022-12, RF-022-23: las posiciones de cada frente (m), lo alcanzado y el objetivo con su diferencia (%), las fechas de fin (AAAA-MM-DD: el inicio del plan más los días de
        ``res.advance_end_date``) y los años de cada periodo, y las áreas a dos estados por fase (m² exactos y las mismas en hectáreas) son las cifras y las filas de la base de datos."""
        export = self.plan_export()
        _head, sections = read_csv(advance_export.csv_bytes(export))
        advances, _tonnage = self.uids()
        figures = {(key, scope.get("front"), scope["advance"]): value for key, value, _unit, _kind, scope in self.figures_of(advances) if "advance" in scope}
        start = datetime.date.fromisoformat("2027-01-01")
        titles, rows = sections[ADVANCES]
        found = [dict(zip(titles, line, strict=True)) for line in rows]
        self.assertEqual(len(found), 8)
        for item in found:
            period = item["Etapa"].lower()
            front = item["Frente"].lower()
            self.assertEqual(_number(item["Posición (m)"]), figures[("res.advance_position_m", front, period)])
            self.assertEqual(_number(item["Alcanzado"]), figures[("res.advance_reached_t", front, period)])
            self.assertEqual(_number(item["Objetivo"]), figures[("res.advance_target_t", front, period)])
            self.assertEqual(item["Unidad del objetivo"], "t")
            self.assertEqual(_number(item["Diferencia con el objetivo (%)"]), figures[("res.advance_diff_pct", front, period)])
            self.assertEqual(item["Fecha de fin"], (start + datetime.timedelta(days=figures[("res.advance_end_date", None, period)])).isoformat())
            self.assertEqual(_number(item["Años"]), figures[("res.advance_years", None, period)])
            self.assertEqual((item["Tipo"], item["Marcas"]), ("CALCULADO", " · ".join(MARKS)))
        titles, rows = sections[AREAS]
        areas = [dict(zip(titles, line, strict=True)) for line in rows]
        stored = {(entry.advance, entry.row.domain, entry.row.quantity): entry.row.value for entry in self.adv_rows(self.code)}
        self.assertEqual(len(areas), 4 * 4, "cuatro periodos por A, B, C y el total")
        for item in areas:
            period = item["Etapa"].lower()
            domain = {"Todas": "*"}.get(item["Fase"], item["Fase"])
            for column, quantity in (("Afectada", "affected_m2"), ("Restaurada", "restored_m2"), ("No afectada", "unaffected_m2")):
                value = stored[(period, domain, quantity)]
                self.assertEqual(_number(item[f"{column} (m²)"]), value)
                self.assertEqual(_number(item[f"{column} (ha)"]), value / 10000.0)
            if domain != "*":
                self.assertEqual(_number(item["Superficie de la fase (m²)"]), stored[(period, domain, "phase_area_m2")])
                tt.close(self, _number(item["Afectada (m²)"]) + _number(item["Restaurada (m²)"]) + _number(item["No afectada (m²)"]), _number(item["Superficie de la fase (m²)"]), what="a dos estados")

    def test_h_the_figures_section_is_every_value_with_its_type_unit_marks_and_provenance(self) -> None:
        """RF-022-27, RF-008-30, RF-008-31: la sección de cifras trae **todos** los valores de los datos tipo informe, uno por fila y en su orden, con su clave, su nombre en español, su ámbito, su valor
        exacto (coma decimal; vacío si no se puede dar, con su nota), la unidad, el tipo CALCULADO, sus marcas, la operación y su revisión; las cifras salen de la base de datos y de ninguna otra parte."""
        export = self.plan_export()
        _head, sections = read_csv(advance_export.csv_bytes(export))
        titles, rows = sections[FIGURES]
        lines = [dict(zip(titles, line, strict=True)) for line in rows]
        values = export.report.values
        self.assertEqual(len(lines), len(values))
        origins = {"table": "tabla", "figure": "cifra", "derived": "derivada"}
        advances, tonnage = self.uids()
        labels = {advances: "Avances por periodo", tonnage: "Toneladas de los avances"}
        for line, item in zip(lines, values, strict=True):
            with self.subTest(key=item.key, scope=dict(item.scope)):
                self.assertEqual(line["Origen"], origins[item.origin])
                self.assertEqual((line["Operación"], line["Revisión"]), (labels[item.operation], "V01.r1"))
                self.assertEqual(line["Clave del dato"], item.key)
                self.assertEqual(line["Dato"], item.label)
                self.assertEqual(_number(line["Valor"]), item.value)
                self.assertEqual(line["Unidad de medida"], core_units.symbol(item.unit))
                self.assertEqual((line["Tipo"], line["Marcas"]), ("CALCULADO", " · ".join(item.marks)))
                self.assertEqual(line["Etapa"], str(item.scope.get("advance", "")))
                self.assertEqual(line["Hasta la etapa"], str(item.scope.get("until", "")))
                self.assertEqual(line["Frente"], str(item.scope.get("front", "")))
                self.assertEqual(line["Fase"], str(item.scope.get("phase", item.scope.get("outside", ""))))
                self.assertEqual(line["Unidad"], str(item.scope.get("unit", "")))
                if item.value is None:
                    self.assertTrue(line["Nota"])
        numbers = [_number(line["Valor"]) for line in lines if line["Valor"]]
        self.assertGreater(len(numbers), 5000)
        mine = [line for line in lines if line["Origen"] == "tabla" and line["Clave del dato"] == "res.unit_t"]
        self.assertEqual([_number(line["Valor"]) for line in mine], [entry.row.value for entry in self.atn_rows(self.code) if entry.row.quantity == "mass_t"])


class GuardTest(ExportCase):
    """RF-022-27, RF-008-15, D-29: dónde se escribe, con el proyecto en solo lectura, por pasos y sin cambiar nada."""

    def test_i_never_over_an_input_nor_inside_the_project_and_over_a_file_only_with_overwrite(self) -> None:
        """RF-022-27, RF-008-15 (D-29, como la 011): se rechaza en la carpeta de la fuente de una entrada o en una de solo lectura, dentro del proyecto fuera de ``exports/`` y con otra extensión;
        ningún rechazo escribe nada (ni el temporal); sobre un fichero que existe, solo con ``overwrite``."""
        export = self.plan_export()
        dossiers = self.root.parent.parent / "expedientes_plan"
        dossiers.mkdir(exist_ok=True)
        read_only = core_paths.ReadOnlyDirs.from_sources(str(dossiers), [])
        refused = (
            (dossiers / "plan.csv", "core.write_target_read_only"),
            (self.root / "rasters" / "plan.csv", "gis.export_inside_project"),
            (self.exports / "plan.txt", "gis.export_extension_invalid"),
        )
        for target, code in refused:
            with self.subTest(code=code), self.assertRaises(Exception) as caught:
                self.write(export, target, read_only=read_only)
            self.assertEqual(getattr(caught.exception, "code", None), code)
            self.assertFalse(target.exists())
            self.assertFalse(target.with_name(target.name + ".tmp").exists())
        self.assertEqual(os.listdir(dossiers), [])
        existing = self.exports / "existente.csv"
        existing.write_bytes(b"anterior")
        with self.assertRaises(gis_messages.GisError) as caught:
            self.write(export, existing)
        self.assertEqual(caught.exception.code, "gis.export_target_exists")
        self.assertEqual(existing.read_bytes(), b"anterior")
        self.write(export, existing, overwrite=True)
        self.assertEqual(existing.read_bytes(), advance_export.csv_bytes(export))
        with self.assertRaises(TypeError):
            advance_export.write_plan_csv(object(), self.exports / "x.csv", project=self.project, read_only=NO_READ_ONLY)

    def test_j_nothing_of_the_project_is_written_over_nor_changed_and_a_read_only_project_exports_outside_it(self) -> None:
        """RF-022-27, RF-008-15, D-29: exportar **no es una operación**: ni una fila de operación, de cifra o de dato, ni un hash de contenido ni un fichero del proyecto cambian; con el proyecto
        abierto en solo lectura el CSV se escribe fuera de él (dentro, ``res.export_read_only_project``) y con una versión que ya no se edita también."""
        before = (self.rows("SELECT name, content_sha256 FROM gb_dataset ORDER BY name"), [self.rows(f"SELECT COUNT(*) FROM {table}")[0][0] for table in ("gb_operation", "gb_figure", "gb_dataset")],
                  sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*") if path.is_file() and path.parent != self.exports))
        outside = self.root.parent.parent / "fuera_plan"
        outside.mkdir(exist_ok=True)
        with mock.patch.object(session_mod.Project, "writable", new_callable=mock.PropertyMock, return_value=False):
            export = self.plan_export()
            with self.assertRaises(res_messages.ResError) as caught:
                self.write(export, self.exports / "solo_lectura.csv")
            self.assertEqual(caught.exception.code, "res.export_read_only_project")
            self.assertFalse((self.exports / "solo_lectura.csv").exists())
            written = self.write(export, outside / "plan.csv")
        self.assertEqual(written.read_bytes(), advance_export.csv_bytes(export))
        self.write(self.plan_export(), self.exports / "plan_a.csv", overwrite=True)
        after = (self.rows("SELECT name, content_sha256 FROM gb_dataset ORDER BY name"), [self.rows(f"SELECT COUNT(*) FROM {table}")[0][0] for table in ("gb_operation", "gb_figure", "gb_dataset")],
                 sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*") if path.is_file() and path.parent != self.exports))
        self.assertEqual(after, before)
        with mock.patch.object(session_mod.Project, "writable", new_callable=mock.PropertyMock, return_value=False):
            self.assertEqual(self.write(self.plan_export(), outside / "otra.csv").read_bytes(), advance_export.csv_bytes(self.plan_export()))

    def test_k_the_csv_is_written_by_steps_and_cancelling_leaves_nothing_half_written(self) -> None:
        """RF-022-27, RNF-022-05 (como la 011): se escribe por pasos con su avance de 0 a 1 y cerrarlos a mitad (Esc) no deja ni el destino ni su temporal; el destino anterior, si lo había,
        queda intacto; los rechazos del destino llegan **al llamar**, antes de empezar."""
        export = self.plan_export()
        target = self.exports / "por_pasos.csv"
        steps = advance_export.write_plan_csv_steps(export, target, project=self.project, read_only=NO_READ_ONLY)
        self.assertEqual(next(steps), 0.0)
        steps.close()
        self.assertFalse(target.exists())
        self.assertFalse(target.with_name(target.name + ".tmp").exists())
        seen = list(advance_export.write_plan_csv_steps(export, target, project=self.project, read_only=NO_READ_ONLY))
        self.assertEqual((seen[0], seen[-1]), (0.0, 1.0))
        self.assertEqual(seen, sorted(seen))
        self.assertEqual(target.read_bytes(), advance_export.csv_bytes(export))
        before = target.read_bytes()
        steps = advance_export.write_plan_csv_steps(export, target, project=self.project, read_only=NO_READ_ONLY, overwrite=True)
        next(steps)
        steps.close()
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual([path.name for path in self.exports.iterdir() if ".tmp" in path.name], [])
        with self.assertRaises(gis_messages.GisError) as caught:
            advance_export.write_plan_csv_steps(export, target, project=self.project, read_only=NO_READ_ONLY)
        self.assertEqual(caught.exception.code, "gis.export_target_exists")


class PlansTest(ExportCase):
    """RF-022-27: dos planes en una versión, lo que no hay y la repetición."""

    def test_l_two_plans_of_a_version_are_exported_apart(self) -> None:
        """RF-022-27: cada plan de la versión se exporta por separado (sus tablas, sus cifras, su nombre de fichero): ningún valor de uno aparece en el otro y la cabecera dice cuál es."""
        one, two = self.plan_export(self.plan_one.code), self.plan_export(self.plan_two.code)
        self.assertNotEqual(one.default_name, two.default_name)
        for export, plan in ((one, self.plan_one), (two, self.plan_two)):
            self.assertEqual({item.scope["plan"] for item in export.report.values}, {plan.code})
            self.assertEqual(export.header.plan, plan.code)
            self.assertEqual(export.header.name, plan.shown)
            head, _sections = read_csv(advance_export.csv_bytes(export))
            self.assertEqual(head["Plan de avances"], [[plan.shown, plan.code]])
        self.assertNotEqual([item.value for item in one.report.values if item.key == "res.unit_t"], [item.value for item in two.report.values if item.key == "res.unit_t"])
        advances, tonnage = self.uids(self.plan_two.code)
        self.assertEqual({item.operation for item in two.report.values}, {advances, tonnage})
        (target,) = (self.exports / two.default_name,)
        self.write(two, target)
        self.assertNotIn(self.plan_one.shown.encode(), target.read_bytes())

    def test_m_what_the_version_does_not_have_is_rejected_without_writing_anything(self) -> None:
        """RF-022-27: un plan que la versión no tiene, o una versión que no existe, se rechaza con su código antes de escribir nada; un idioma o un plan que no son de Geoblender, ``TypeError`` o
        ``ValueError``."""
        files = sorted(self.exports.iterdir())
        with self.assertRaises(res_messages.ResError) as caught:
            self.plan_export("no_existe")
        self.assertEqual(caught.exception.code, "res.advance_grid_unknown")
        self.assertIn("no_existe", str(caught.exception))
        with self.assertRaises(Exception) as caught:
            self.plan_export(version="V99")
        self.assertEqual(getattr(caught.exception, "code", None), "core.version_unknown")
        with self.assertRaises(TypeError):
            self.plan_export("")
        with self.assertRaises(ValueError):
            self.plan_export(language="fr")
        self.assertEqual(sorted(self.exports.iterdir()), files)

    def test_n_exporting_twice_gives_the_same_bytes_but_for_the_date_and_the_data_are_those_of_the_database(self) -> None:
        """RF-022-27 (determinismo, RF-009-11): con las mismas entradas los datos tipo informe son iguales y los bytes del CSV también; con otra fecha de exportación solo cambia esa fila."""
        first, second = self.plan_export(), self.plan_export()
        self.assertEqual(first, second)
        self.assertEqual(advance_export.csv_bytes(first), advance_export.csv_bytes(second))
        self.clock.advance(minutes=5)
        later = self.plan_export()
        self.assertEqual(later.report, first.report)
        one, other = advance_export.csv_bytes(first).split(b"\r\n"), advance_export.csv_bytes(later).split(b"\r\n")
        self.assertEqual(len(one), len(other))
        different = [number for number, (left, right) in enumerate(zip(one, other, strict=True)) if left != right]
        self.assertEqual(len(different), 1)
        self.assertTrue(one[different[0]].decode("utf-8-sig").startswith("Fecha de la exportación"))
        self.assertNotEqual(dataclasses.replace(first.header, exported_at="x"), first.header)

    def test_o_the_values_in_english_have_the_marks_and_the_operations_in_that_language(self) -> None:
        """RF-022-27 (como el panel de la 011): con el idioma de Geoblender, las marcas y el nombre de las operaciones salen en él; el CSV, siempre en español."""
        english = self.plan_export(language="en")
        spanish = self.plan_export()
        self.assertEqual(english.report.values[0].marks, ("depends on a hypothesis", "depends on an unconfirmed value"))
        self.assertEqual(spanish.report.values[0].marks, MARKS)
        self.assertEqual(english.header.operations[0].label, "Advances by period")
        self.assertEqual([item.value for item in english.report.values], [item.value for item in spanish.report.values])


class StaleTest(ExportCase):
    """RF-008-31: una cifra obsoleta lo dice. **Al final** (cambia el proyecto y lo deja como estaba)."""

    def test_z_a_stale_figure_says_so_only_where_it_depends_on_the_change_and_recomputing_clears_it(self) -> None:
        """RF-022-27, RF-008-31: cambiar un K deja obsoleta **solo** la operación de las toneladas y sus valores lo dicen en sus marcas («obsoleta»), junto a la hipótesis; los de los avances,
        no; la fila del CSV y la sección de cifras lo repiten y, al recalcular, desaparece."""
        unit = op.WASTE_UNIT
        key = params.swell_key(unit.code)
        self.change_parameter(key, unit.swell + 0.2)
        try:
            advances, tonnage = self.uids()
            export = self.plan_export()
            for item in export.report.values:
                with self.subTest(key=item.key, scope=dict(item.scope)):
                    if item.operation == tonnage:
                        self.assertEqual(item.marks, (*MARKS, STALE))
                    else:
                        self.assertEqual(item.marks, MARKS)
            self.assertTrue([item for item in export.report.values if item.operation == tonnage])
            self.assertEqual([operation.marks for operation in export.header.operations], [MARKS, (*MARKS, STALE)])
            _head, sections = read_csv(advance_export.csv_bytes(export))
            self.assertTrue(all(line[-2].endswith(STALE) for line in sections[FIGURES][1] if line[1] == "Toneladas de los avances"))
            titles, rows = sections[ANNEX]
            self.assertTrue(all(dict(zip(titles, line, strict=True))["Marcas"].endswith(STALE) for line in rows))
            _ = advances
        finally:
            self.change_parameter(key, unit.swell)
            self.recompute_all()
        for item in self.plan_export().report.values:
            self.assertEqual(item.marks, MARKS)

    def test_z2_an_obsolete_plan_gives_its_cause_without_the_stale_label_and_the_csv_says_it_in_a_row(self) -> None:
        """RF-022-27, RF-022-25, DIFF-022i: con el plan obsoleto (cambia un K: queda obsoleta la operación de las toneladas), ``stale_cause`` da **la causa** («cambió Esponjamiento…») sin el rótulo
        «Obsoleto: » y en el idioma pedido (nombres legibles, nunca la clave del parámetro); la cabecera del CSV lleva la fila «Estado del plan; Obsoleto; <causa>» y las demás filas, el formato de
        siempre; al recalcular, la causa y la fila desaparecen. La causa es la misma si solo está obsoleta la de las toneladas y se da **una vez**."""
        unit = op.WASTE_UNIT
        key = params.swell_key(unit.code)
        parameter_label = import_geoblender("core.params.model").parameter_label
        self.change_parameter(key, unit.swell + 0.2)
        try:
            cause = advance_export.stale_cause(self.project, self.code, version=self.v1.code)
            self.assertTrue(cause.startswith("cambió "), cause)
            self.assertIn(parameter_label(key, "es"), cause)
            self.assertNotIn("Obsoleto", cause)
            self.assertNotIn(key, cause, "nombre legible, no la clave interna")
            self.assertEqual(cause.count(parameter_label(key, "es")), 1, "una vez cada causa")
            in_english = advance_export.stale_cause(self.project, self.code, version=self.v1.code, language="en")
            self.assertIn(parameter_label(key, "en"), in_english)
            self.assertNotIn("Stale", in_english)
            self.assertNotEqual(in_english, cause)
            export = self.plan_export()
            self.assertEqual(export.header.stale, cause)
            head, sections = read_csv(advance_export.csv_bytes(export))
            self.assertEqual(head[advance_export.STATE_ROW], [["Obsoleto", cause]])
            self.assertEqual(list(sections), [ANNEX, ADVANCES, AREAS, FIGURES], "las secciones, las de siempre")
            self.assertEqual(self.plan_export(language="en").header.stale, in_english)
        finally:
            self.change_parameter(key, unit.swell)
            self.recompute_all()
        self.assertEqual(advance_export.stale_cause(self.project, self.code, version=self.v1.code), "")
        self.assertNotIn(advance_export.STATE_ROW, read_csv(advance_export.csv_bytes(self.plan_export()))[0])


if __name__ == "__main__":
    unittest.main()
