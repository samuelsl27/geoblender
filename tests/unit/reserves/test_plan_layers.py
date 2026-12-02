# SPDX-License-Identifier: GPL-3.0-or-later
"""Las capas de GeoPackage de las fases y de los avances para QGIS y el GeoTIFF a petición (spec 022, T35; HU-022-5; RF-022-14 y RF-022-26; RF-008-56, RF-008-21, RF-008-62, RF-009-05;
plan 022 §5.2.3 y §5.3; ADR-0034; UI-31; D-29 de la 011).

Sobre el proyecto de la cantera de ``tests.support.quarry_fixtures`` (rejilla de 2 m): **las fases** (``PhaseLayersTest``: una partición con sus cinco marcas, el recinto de 200 m × 200 m y una marca
fuera, que da un hallazgo) y **los avances** (``AdvanceLayersTest``: el plan de 4 periodos × 2 frentes de ``milestone_advance_create``). Lo que se comprueba:

- **El estilo por tipo y la leyenda** (RF-022-26, UI-31): cada capa que escribe «Crear» trae su estilo por defecto en ``layer_styles``, escrito en la misma transacción y sin que el dato del proyecto
  ``core_layer_styles`` parezca editado fuera de Geoblender (RF-009-05, RF-008-21, RF-008-62): un renderizador por reglas con **color y rótulo** por fase (``res_phs_``), por periodo con sus fechas
  (``res_pad_``, ``res_apx_``) y por gravedad (``res_pfn_``, ``res_afn_``), los vértices con su número (``res_pvx_``) y el rótulo del mapa (el campo o la expresión que lo escribe); el QML parsea.
- **Las salidas no se editan a mano, la propuesta sí** (RF-008-56, RF-022-14, P-10): en el estilo, **todos** los campos de las capas de salida son de solo lectura y los de la propuesta no; y un cambio
  hecho fuera de Geoblender **bloquea** una salida y a la propuesta la deja vigente (el cambio de su geometría lo detecta el hash).
- **El GeoTIFF de cada MDT y de cada excavación, a petición** (RF-022-26, RF-006-24, D-29): como la exportación de la 011, no es una operación; la guarda del destino, el progreso por pasos, la cancelación
  que no deja un fichero a medias y el proyecto en solo lectura.
- **Georreferenciadas** en el CRS del proyecto, con el área y el perímetro de la geometría como campos (RF-022-26).
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

from tests.support import design_fixtures as dfx
from tests.support import phases_project as pp
from tests.support import plan_data as pdata
from tests.support import quarry_fixtures as qfx
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.unit.gis.masks.test_declared_blocked import core_operations_registered
from tests.unit.reserves import milestone_advance_create as ac_create
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import test_phases_create as pc

phases_store = import_geoblender("reserves.phases_store")
advance_create = import_geoblender("reserves.advance_create")
advance_layer = import_geoblender("reserves.advance_layer")
advance_run = import_geoblender("reserves.advance_run")
plan_styles = import_geoblender("reserves.plan_styles")
params = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
res_messages = import_geoblender("reserves.messages")
core_params = import_geoblender("core.params")
cstyles = import_geoblender("core.constraints.styles")
contract = import_geoblender("core.provenance.contract")
operations = import_geoblender("core.provenance.operations")
datasets = import_geoblender("core.datasets.model")
external = import_geoblender("core.datasets.external")
orphans = import_geoblender("core.datasets.orphans")
paths = import_geoblender("core.paths")
session_mod = import_geoblender("core.project.session")
gis_messages = import_geoblender("gis.messages")
gis_reader = import_geoblender("gis.geotiff.reader")
gis_writer = import_geoblender("gis.geotiff.writer")

NO_READ_ONLY = paths.ReadOnlyDirs.from_sources(None, [])
FIELD = re.compile(r'"([a-z_]+)"')


def parsed(qml: str) -> ET.Element:
    """El documento QML (sin su ``DOCTYPE``) como un árbol: parsea o la prueba falla."""
    return ET.fromstring(qml.split("\n", 1)[1])


def symbol_color(root: ET.Element, name: str) -> str:
    """El color (``r,g,b``, sin su opacidad) de relleno (``color``) o de trazo (``line_color``) del símbolo ``name`` del renderizador."""
    for symbol in root.iter("symbol"):
        if symbol.get("name") == name:
            options = {option.get("name"): option.get("value") for option in symbol.iter("Option") if option.get("name")}
            return ",".join(str(options.get("line_color") or options.get("color")).split(",")[:3])
    raise AssertionError(f"no hay el símbolo {name}")


class StyleMixin:
    """Lo que las dos clases leen de ``layer_styles``."""

    query: Any
    project: Any

    def style_rows(self, table: str) -> list[tuple[Any, ...]]:
        return [tuple(row) for row in self.query("SELECT styleName, styleQML, description, useAsDefault, f_geometry_column FROM layer_styles WHERE f_table_name = ?", table)]

    def style_of(self, table: str) -> ET.Element:
        """El QML por defecto de ``table`` (una sola fila, con su geometría ``geom``), parseado."""
        rows = self.style_rows(table)
        assert len(rows) == 1, (table, [row[0] for row in rows])
        assert rows[0][3] == 1 and rows[0][4] == "geom", rows[0][3:]
        return parsed(rows[0][1])

    def rules_of(self, root: ET.Element) -> list[tuple[str, str, str]]:
        """Las reglas del renderizador: (rótulo, filtro, símbolo)."""
        (renderer,) = root.iter("renderer-v2")
        assert renderer.get("type") == "RuleRenderer"
        return [(str(rule.get("label")), str(rule.get("filter")), str(rule.get("symbol"))) for rule in renderer.iter("rule") if rule.get("symbol") is not None]

    def fields_of(self, table: str) -> list[str]:
        """Los campos de la capa (sus columnas menos la geometría)."""
        return [str(row[1]) for row in self.query(f'PRAGMA table_info("{table}")') if row[1] != "geom"]

    def read_only_fields(self, root: ET.Element) -> dict[str, str]:
        found: dict[str, str] = {}
        for editable in root.iter("editable"):
            found.update({str(field.get("name")): str(field.get("editable")) for field in editable.iter("field")})
        return found

    def labeling(self, root: ET.Element) -> tuple[str, str]:
        """(el campo o la expresión que rotula, ``isExpression``) de la capa."""
        (style,) = root.iter("text-style")
        return str(style.get("fieldName")), str(style.get("isExpression"))


class PhaseLayersTest(StyleMixin, qfx.QuarryProjectCase):
    """Una partición con sus tres capas (``res_phs_``, ``res_pvx_`` y ``res_pfn_``) y su estilo."""

    STEP_M = qfx.COARSE_STEP_M
    ENCLOSURE = "gis_fea_recinto_l"
    MARKS = "gis_fea_marcas_l"
    serial = 0
    code: str
    names: list[str]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.res_registered())
        core_params.register_definitions(params.PLAN_DEFINITIONS)
        core_params.register_families(params.PLAN_FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "res")
        cls.enterClassContext(pc.registered_figures())
        cls.enterClassContext(core_operations_registered())
        pp.write_layer(cls.project, cls.clock, pp.Layer(cls.ENCLOSURE, "polygon", (pc.polygon_entity(pdata.enclosure_200()),), (("nombre", "TEXT"),), (("Recinto",),)))
        items = pc.five_polygons() + [(pc.polygon_entity(pdata.rect_ring(1000.0, 1000.0, 1040.0, 1040.0)), "Lejos", 6, "acopio", 1, 0, 0.0)]
        pp.write_layer(cls.project, cls.clock, pc.marks_layer(cls.MARKS, items))
        cls.code, calculation, _created = cls.made()
        cls.names = [line.name for line in calculation.phases]

    @classmethod
    def made(cls) -> tuple[str, Any, Any]:
        """Una partición nueva en V01 (con una marca fuera del recinto: un aviso, que no impide crear): su código, el cálculo y lo creado."""
        cls.serial += 1
        code = f"l{cls.serial:02d}"
        parameters = core_params.ParameterStore(cls.project)
        cls.clock.advance(minutes=1)
        with cls.project.write_transaction() as conn:
            for name, value in pc.RULES.items():
                parameters.create(conn, params.phase_key(code, name), value, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason="Prueba de las capas", version=cls.v1.code)
        prepared = phases_store.prepare_phases(cls.project, pc.request_of(code, layer=cls.MARKS, enclosure_layer=cls.ENCLOSURE), version=cls.v1.code)
        calculation = phases_store.calculate(prepared)
        cls.clock.advance(minutes=1)
        return code, calculation, phases_store.create_phases(cls.project, calculation)

    def check(self) -> None:
        """La comprobación de los datos que repasa lo que se editó fuera de Geoblender (como el temporizador de ``bl``)."""
        ac_create.drain(external.external_check_steps(self.project))

    def test_each_layer_has_its_default_style_written_with_the_operation(self) -> None:
        """RF-022-26, UI-31, RF-009-05: las tres capas de la partición (``res_phs_``, ``res_pvx_`` y ``res_pfn_``, esta porque hay un hallazgo) traen **una** fila por defecto en ``layer_styles``
        (su columna de geometría ``geom``, con el nombre de estilo propio) escrita por la operación, sin ``fid`` de más, y el QML parsea con un renderizador por reglas y las categorías de simbología,
        rótulos, formularios y notas."""
        for family, name in (("phs", plan_styles.PHASES_STYLE_NAME), ("pvx", plan_styles.VERTICES_STYLE_NAME), ("pfn", plan_styles.PHASE_FINDINGS_STYLE_NAME)):
            table = f"res_{family}_{self.code}_v01"
            rows = self.style_rows(table)
            self.assertEqual([row[0] for row in rows], [name], table)
            self.assertLessEqual(len(name), 30)
            root = parsed(rows[0][1])
            self.assertEqual(root.get("styleCategories"), "Symbology|Labeling|Forms|Notes", table)
            self.assertTrue(self.rules_of(root), table)

    def test_the_phase_layer_has_a_colour_and_a_label_per_phase_and_writes_its_name_on_the_map(self) -> None:
        """RF-022-26, UI-31: ``res_phs_`` se abre con **una regla por fase, en su orden**, cuyo **rótulo de leyenda** es el nombre de la fase y cuyo **color** es distinto en cada una, más la de lo
        que no es de ninguna; cada regla filtra por el campo ``name``; y el rótulo del mapa es el campo ``name``."""
        root = self.style_of(f"res_phs_{self.code}_v01")
        rules = self.rules_of(root)
        names = [row[0] for row in self.query(f'SELECT name FROM "res_phs_{self.code}_v01" ORDER BY fid')]
        self.assertEqual(names, [name for name in self.names if name != "Lejos"])
        self.assertEqual([label for label, _filter, _symbol in rules[:-1]], names)
        self.assertEqual(rules[-1][1], "ELSE")
        for (_label, condition, _symbol), name in zip(rules[:-1], names, strict=True):
            self.assertEqual(FIELD.findall(condition), ["name"])
            self.assertIn(f"'{name}'", condition)
        colours = [symbol_color(root, symbol) for _label, _condition, symbol in rules]
        self.assertEqual(len(set(colours)), len(colours), colours)
        self.assertEqual(self.labeling(root), ("name", "0"))

    def test_the_vertex_layer_is_one_rule_with_its_label_and_writes_the_global_number(self) -> None:
        """RF-022-26, UI-31: ``res_pvx_`` se abre con una regla («Vértice de fase») con su color y su rótulo y el rótulo del mapa es el **número global** del vértice."""
        root = self.style_of(f"res_pvx_{self.code}_v01")
        rules = self.rules_of(root)
        self.assertEqual([label for label, _filter, _symbol in rules], [plan_styles.VERTEX_LABEL])
        self.assertEqual(self.labeling(root), ("number", "0"))

    def test_the_findings_layer_has_an_error_and_a_warning_rule_and_writes_the_code(self) -> None:
        """RF-022-26, UI-31: ``res_pfn_`` se abre con una regla por gravedad —«Error» y «Aviso», cada una con su color— y otra para lo demás, y el rótulo del mapa es el código del hallazgo."""
        table = f"res_pfn_{self.code}_v01"
        self.assertEqual(self.query(f'SELECT DISTINCT severity FROM "{table}"'), [("warning",)])
        root = self.style_of(table)
        rules = self.rules_of(root)
        self.assertEqual([label for label, _filter, _symbol in rules[:2]], [plan_styles.ERROR_LABEL, plan_styles.WARNING_LABEL])
        self.assertEqual(len({symbol_color(root, symbol) for _label, _filter, symbol in rules}), len(rules))
        self.assertEqual(self.labeling(root), ("code", "0"))

    def test_every_field_of_the_outputs_is_read_only_and_the_note_says_so(self) -> None:
        """RF-008-56, RF-022-26: en el estilo de las tres capas **todos** los campos (``fid`` y las columnas) llevan ``editable="0"`` —QGIS los da por de solo lectura— y la nota de la capa dice que
        la regenera Geoblender y que no se edita a mano."""
        for family in ("phs", "pvx", "pfn"):
            table = f"res_{family}_{self.code}_v01"
            root = self.style_of(table)
            self.assertEqual(self.read_only_fields(root), dict.fromkeys(["fid", *self.fields_of(table)[1:]], "0"), table)
            (notes,) = root.iter("userNotes")
            self.assertIn("no se edita a mano", str(notes.get("value")), table)

    def test_the_layers_are_in_the_project_crs_and_the_phases_carry_area_and_perimeter(self) -> None:
        """RF-022-26, RF-022-07: las tres capas están en el CRS del proyecto (EPSG:25830, en ``gpkg_geometry_columns``) y la de fases lleva el **área y el perímetro de su geometría** como campos."""
        for family in ("phs", "pvx", "pfn"):
            table = f"res_{family}_{self.code}_v01"
            self.assertEqual(self.query("SELECT srs_id FROM gpkg_geometry_columns WHERE table_name = ?", table), [(25830,)], table)
        self.assertTrue({"area_m2", "perimeter_m", "name"} <= set(self.fields_of(f"res_phs_{self.code}_v01")))

    def test_a_writing_the_styles_leaves_the_project_without_an_external_edit_or_an_unregistered_table(self) -> None:
        """RF-009-05, RF-008-21, RF-008-62: tras crear la partición, la comprobación de los datos no registra ninguna edición externa (ni de ``layer_styles`` ni de una capa), no deja nada bloqueado
        ni sin registrar, y las tres capas siguen vigentes y no editables a mano."""
        before = self.query("SELECT COUNT(*) FROM gb_operation WHERE op_type LIKE 'core.external_edit%'")
        self.check()
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_operation WHERE op_type LIKE 'core.external_edit%'"), before)
        for family in ("phs", "pvx", "pfn"):
            record = self.record(f"res_{family}_{self.code}", self.v1)
            self.assertEqual((record.status, record.qgis_editable), (datasets.DatasetStatus.CURRENT, False), family)
        with self.project.read() as conn:
            self.assertEqual(external.unusable(conn), ())
            self.assertEqual(orphans.unregistered_tables(conn), ())

    def test_y_a_style_of_the_person_is_kept_and_one_of_geoblender_is_rewritten_without_touching_the_data(self) -> None:
        """RF-022-26, RF-009-05: ``write_layer_styles`` **respeta** el estilo por defecto que guardó una persona desde QGIS (otro nombre) y **rehace** el que escribió Geoblender si ya no es el que daría
        hoy; en los dos casos el hash de contenido de las capas es el mismo (el estilo no es dato de la capa) y la comprobación de los datos no ve ninguna edición."""
        code, _calculation, _created = self.made()
        table = f"res_phs_{code}_v01"
        hashes = {row[0]: row[1] for row in self.query("SELECT name, content_sha256 FROM gb_dataset WHERE name LIKE ?", f"res_p%_{code}")}
        self.assertEqual(len(hashes), 3)
        row = plan_styles.style_for(self.project_conn(), table)
        stale = cstyles.StyleRow(row.name, row.description, row.qml.replace("<userNotes", "<!-- viejo --><userNotes", 1))
        self.assertEqual(self.write_styles({table: stale}), (table,))
        self.assertEqual(self.style_rows(table)[0][1], stale.qml)
        self.assertEqual(self.write_styles({table: row}), (table,))
        self.assertEqual(self.style_rows(table)[0][1], row.qml)
        self.assertEqual(self.write_styles({table: row}), ())
        with self.project.write_transaction() as conn:
            conn.execute("UPDATE layer_styles SET styleName = 'Mi estilo' WHERE f_table_name = ?", (table,))
        self.assertEqual(self.write_styles({table: stale}), ())
        self.assertEqual(self.style_rows(table)[0][:2], ("Mi estilo", row.qml))
        self.assertEqual({row[0]: row[1] for row in self.query("SELECT name, content_sha256 FROM gb_dataset WHERE name LIKE ?", f"res_p%_{code}")}, hashes)

    def project_conn(self) -> Any:
        """Una conexión de lectura a la que ``style_for`` lee el contenido de una capa (se cierra con el proyecto)."""
        import sqlite3 as _sqlite3

        conn = _sqlite3.connect(f"file:{self.project.database_path}?mode=ro", uri=True)
        self.addCleanup(conn.close)
        return conn

    def write_styles(self, styles: Any) -> tuple[str, ...]:
        """``write_layer_styles`` dentro de una operación de versión de prueba en curso (el dato ``core_layer_styles`` se anota con ella)."""
        self.clock.advance(minutes=1)
        with registered(contract.OperationDef(dfx.LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False)):
            handle = operations.begin_operation(self.project, dfx.LAYERS_TYPE, settings={}, executor="blender", version=self.v1.uid)
            with self.project.write_transaction() as conn:
                written = cstyles.write_layer_styles(conn, self.project, styles, operation_uid=handle.uid)
                handle.complete(conn, message="Prueba de los estilos")
        return written

    def test_z_an_edit_outside_geoblender_blocks_an_output_layer(self) -> None:
        """RF-008-56, RF-022-26: lo que se cambia fuera de Geoblender en una capa de salida (QGIS: su conexión y su ``last_change``) la **bloquea** tras la comprobación de los datos, con las demás
        intactas: no son editables a mano."""
        code, _calculation, _created = self.made()
        table = f"res_phs_{code}_v01"
        conn = sqlite3.connect(self.project.database_path, isolation_level=None)
        try:
            conn.execute(f'UPDATE "{table}" SET name = ? WHERE fid = 1', ("Retocada en QGIS",))
            conn.execute("UPDATE gpkg_contents SET last_change = ? WHERE table_name = ?", ("2031-01-01T00:00:01.000Z", table))
        finally:
            conn.close()
        self.check()
        self.assertEqual(self.record(f"res_phs_{code}", self.v1).status, datasets.DatasetStatus.BLOCKED)
        self.assertEqual(self.record(f"res_pvx_{code}", self.v1).status, datasets.DatasetStatus.CURRENT)


class AdvanceLayersTest(StyleMixin, ac_create.CreateCase):
    """El plan de 4 periodos × 2 frentes creado una vez (V01): sus capas con su estilo y los GeoTIFF a petición."""

    plan: Any
    calc: Any
    created: Any
    code: str
    uid: str

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(core_operations_registered())
        probe = cls.blank()
        cls.plan = probe.plan_of()
        cls.keep = tempfile.TemporaryDirectory(prefix="gbl-")
        cls.addClassCleanup(cls.keep.cleanup)
        prepared = probe.prepare(cls.plan, restored=prep.dataset("restaurada_media"))
        cls.calc = advance_run.advance_calculate(prepared, directory=Path(cls.keep.name))
        cls.clock.advance(minutes=1)
        cls.created = advance_create.create_advances(cls.project, cls.calc)
        cls.uid = cls.created.operation_uid
        cls.code = cls.plan.code
        cls.exports = cls.root / "exports"
        cls.exports.mkdir(exist_ok=True)

    def check(self) -> None:
        ac_create.drain(external.external_check_steps(self.project))

    def edit_outside(self, table: str, sql: str, *params_: Any, moment: str) -> None:
        """Una edición de ``table`` hecha fuera de Geoblender (QGIS: su propia conexión y su ``last_change``)."""
        conn = sqlite3.connect(self.project.database_path, isolation_level=None)
        try:
            conn.execute(sql.format(table=table), params_)
            conn.execute("UPDATE gpkg_contents SET last_change = ? WHERE table_name = ?", (moment, table))
        finally:
            conn.close()

    # --- El estilo ---------------------------------------------------------------------------------------------------------

    def test_each_layer_has_its_default_style_written_with_the_operation(self) -> None:
        """RF-022-26, UI-31, RF-009-05: los contornos (``res_pad_``), los hallazgos (``res_afn_``) y la propuesta (``res_apx_``) traen **una** fila por defecto en ``layer_styles`` con su nombre propio
        y su QML parsea con un renderizador por reglas y las categorías de simbología, rótulos, formularios y notas; la comprobación de los datos no ve ninguna edición externa."""
        for family, name in (("pad", plan_styles.CONTOURS_STYLE_NAME), ("afn", plan_styles.ADVANCE_FINDINGS_STYLE_NAME), ("apx", plan_styles.PROPOSAL_STYLE_NAME)):
            table = f"res_{family}_{self.code}_v01"
            self.assertEqual([row[0] for row in self.style_rows(table)], [name], table)
            root = self.style_of(table)
            self.assertEqual(root.get("styleCategories"), "Symbology|Labeling|Forms|Notes", table)
            self.assertTrue(self.rules_of(root), table)
        before = self.query("SELECT COUNT(*) FROM gb_operation WHERE op_type LIKE 'core.external_edit%'")
        self.check()
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_operation WHERE op_type LIKE 'core.external_edit%'"), before)
        with self.project.read() as conn:
            self.assertEqual(external.unusable(conn), ())
            self.assertEqual(orphans.unregistered_tables(conn), ())

    def test_the_contours_have_a_colour_and_a_label_with_the_dates_per_period(self) -> None:
        """RF-022-14, RF-022-26, UI-31: ``res_pad_`` se abre con **una regla por periodo, en el orden de sus fechas**, cuyo **rótulo de leyenda** es el nombre del periodo con su **fecha de fin**
        y cuyo **color** es distinto en cada una; cada regla filtra por el campo ``period``; y el rótulo del mapa es una expresión con el frente, el periodo y la fecha."""
        table = f"res_pad_{self.code}_v01"
        root = self.style_of(table)
        rules = self.rules_of(root)
        dates = {period: (name, end) for period, name, end in self.query(f'SELECT period, period_name, end_date FROM "{table}"')}
        order = [period for period, _end in sorted(((period, end) for period, (_name, end) in dates.items()), key=lambda item: item[1])]
        self.assertEqual(order, list(ac_create.PERIODS))
        for (label, condition, _symbol), period in zip(rules[:-1], order, strict=True):
            self.assertEqual(FIELD.findall(condition), ["period"])
            self.assertIn(f"'{period}'", condition)
            self.assertIn(dates[period][0], label)
            self.assertIn(dates[period][1], label)
        colours = [symbol_color(root, symbol) for _label, _condition, symbol in rules]
        self.assertEqual(len(set(colours)), len(colours), colours)
        field, is_expression = self.labeling(root)
        self.assertEqual(is_expression, "1")
        self.assertTrue({"front_name", "period_name", "end_date"} <= set(FIELD.findall(field)), field)

    def test_the_proposal_has_the_same_colours_per_period_and_writes_front_and_period(self) -> None:
        """RF-022-14, RF-022-26, UI-31: ``res_apx_`` se abre con **una regla por periodo** (los de la capa, con los rótulos de leyenda y los colores de los contornos) y el rótulo del mapa lleva el frente
        y el periodo."""
        proposal = self.style_of(f"res_apx_{self.code}_v01")
        contours = self.style_of(f"res_pad_{self.code}_v01")
        left, right = self.rules_of(proposal), self.rules_of(contours)
        self.assertEqual([label for label, _f, _s in left], [label for label, _f, _s in right])
        self.assertEqual([symbol_color(proposal, symbol) for _l, _f, symbol in left], [symbol_color(contours, symbol) for _l, _f, symbol in right])
        field, is_expression = self.labeling(proposal)
        self.assertEqual(is_expression, "1")
        self.assertTrue({"front_name", "period_name"} <= set(FIELD.findall(field)), field)

    def test_the_findings_layer_has_an_error_and_a_warning_rule(self) -> None:
        """RF-022-26, UI-31: ``res_afn_`` se abre con una regla por gravedad —«Error» y «Aviso»—, cada una con su color, y el rótulo del mapa es el código del hallazgo."""
        root = self.style_of(f"res_afn_{self.code}_v01")
        rules = self.rules_of(root)
        self.assertEqual([label for label, _f, _s in rules[:2]], [plan_styles.ERROR_LABEL, plan_styles.WARNING_LABEL])
        self.assertEqual(len({symbol_color(root, symbol) for _l, _f, symbol in rules}), len(rules))
        self.assertEqual(self.labeling(root), ("code", "0"))

    def test_the_outputs_are_read_only_in_the_style_and_the_proposal_is_not(self) -> None:
        """RF-008-56, RF-022-14, P-10: en el estilo de los contornos y de los hallazgos **todos** los campos son de solo lectura (``editable="0"``) con su nota; en el de la propuesta **ninguno** lo es
        (``frente``, ``periodo`` y ``nota`` se corrigen a mano) y su nota dice que es editable y que cambiar su geometría deja obsoleto lo que la usa."""
        for family in ("pad", "afn"):
            table = f"res_{family}_{self.code}_v01"
            root = self.style_of(table)
            self.assertEqual(self.read_only_fields(root), dict.fromkeys(["fid", *self.fields_of(table)[1:]], "0"), table)
            (notes,) = root.iter("userNotes")
            self.assertIn("no se edita a mano", str(notes.get("value")), table)
        root = self.style_of(f"res_apx_{self.code}_v01")
        self.assertEqual(self.read_only_fields(root), {})
        (notes,) = root.iter("userNotes")
        self.assertIn("editable", str(notes.get("value")))
        self.assertIn("obsoleto", str(notes.get("value")))

    def test_the_layers_are_in_the_project_crs(self) -> None:
        """RF-022-26: los contornos, los hallazgos y la propuesta están en el CRS del proyecto (EPSG:25830) en ``gpkg_geometry_columns`` y en su dato."""
        for family in ("pad", "afn", "apx"):
            record = self.dataset(f"res_{family}_{self.code}")
            self.assertEqual(record.crs_epsg, 25830, family)
            self.assertEqual(self.rows("SELECT srs_id FROM gpkg_geometry_columns WHERE table_name = ?", record.locator), [(25830,)], family)

    # --- El GeoTIFF a petición ---------------------------------------------------------------------------------------------

    def export(self, name: str, *, kind: str = "surface", period: str = "a2", **keywords: Any) -> Path:
        target = self.exports / name
        keywords.setdefault("read_only", NO_READ_ONLY)
        return advance_layer.export_advance_surface(self.project, self.code, period, target, version=self.v1.uid, kind=kind, **keywords)

    def stored(self, kind: str, period: str) -> Any:
        family = {"surface": "mdt", "excavation": "exc"}[kind]
        return gis_reader.read_geotiff(self.root.joinpath(*self.dataset(f"res_{family}_{self.code}_{period}").locator.split("/")))

    def test_the_mdt_of_an_advance_is_exported_as_a_deliverable_that_matches_the_project(self) -> None:
        """RF-022-26, RF-006-24, D-29: el MDT de un avance se exporta a GeoTIFF del perfil ``deliverable`` de la 006 (Float32 con −9999) y el lector de la 006 lo lee: cada celda es el float32 de
        la registrada (sin dato donde no la hay), la misma rejilla, el mismo CRS y la misma referencia vertical; no se registra nada (no es una operación)."""
        before = self.rows("SELECT COUNT(*) FROM gb_operation")
        written = self.export("mdt_a2.tif")
        self.assertEqual(written, self.exports / "mdt_a2.tif")
        stored = self.stored("surface", "a2")
        found = gis_reader.read_geotiff(written)
        finite = np.isfinite(stored.values)
        expected = np.where(finite, stored.values.astype(np.float32), np.nan).astype(np.float64)
        self.assertTrue(((found.values == expected) | (np.isnan(found.values) & np.isnan(expected))).all())
        self.assertGreater(int(finite.sum()), 0)
        self.assertEqual((found.source_dtype, found.nodata_value), ("float32", -9999.0))
        self.assertTrue(found.grid.same_geometry(stored.grid))
        self.assertEqual(found.declared_crs.epsg, 25830)
        self.assertEqual(found.declared_vertical.epsg, stored.declared_vertical.epsg)
        self.assertLessEqual(float(np.nanmax(np.abs(found.values - stored.values))), 0.5 * np.spacing(np.float32(np.nanmax(np.abs(stored.values)))))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM gb_operation"), before)

    def test_the_project_profile_is_exact_and_the_metadata_names_the_advance(self) -> None:
        """RF-022-26, RF-006-24: con el perfil ``project`` el GeoTIFF es Float64 y **exactamente** la rejilla registrada; los metadatos dicen la unidad, qué es, el dato, la versión, el plan y el
        avance."""
        written = self.export("mdt_a3_exacto.tif", period="a3", profile="project")
        stored = self.stored("surface", "a3")
        found = gis_reader.read_geotiff(written)
        self.assertEqual(found.source_dtype, "float64")
        self.assertTrue(np.array_equal(found.values, stored.values, equal_nan=True))
        meta = advance_layer.export_metadata(self.code, "a3", "surface", "V01")
        self.assertEqual(meta["UNIDAD"], "m")
        self.assertEqual(meta["DATO"], f"res_mdt_{self.code}_a3")
        self.assertEqual((meta["VERSION"], meta["PLAN"], meta["AVANCE"]), ("V01", self.code, "a3"))
        self.assertIn("MDT", meta["TIPO"])
        self.assertTrue(all(value.isascii() or key == "TIPO" for key, value in meta.items()))
        self.assertNotIn("&", "".join(meta.values()))

    def test_the_excavation_of_an_advance_is_exported_too_with_no_data_outside_the_window(self) -> None:
        """RF-022-26: «si se pide», la excavación de un avance se exporta igual (``kind="excavation"``): sin dato (−9999 en el entregable) fuera de la ventana del plan, y dentro, el float32 de la registrada."""
        written = self.export("exc_a1.tif", kind="excavation", period="a1")
        stored = self.stored("excavation", "a1")
        found = gis_reader.read_geotiff(written)
        self.assertTrue(np.isnan(stored.values).any() and np.isfinite(stored.values).any())
        finite = np.isfinite(stored.values)
        self.assertTrue(np.array_equal(np.isnan(found.values), ~finite))
        self.assertTrue(np.array_equal(found.values[finite], stored.values[finite].astype(np.float32).astype(np.float64)))

    def test_the_destination_is_guarded_before_anything_is_written(self) -> None:
        """RF-022-26, RF-008-15 (D-29): el destino se rechaza **antes de escribir nada**: una extensión que no es de un GeoTIFF, dentro del proyecto fuera de ``exports/``, una carpeta de solo lectura,
        y un fichero que ya existe solo se sobrescribe con ``overwrite``; ningún rechazo deja el fichero ni su temporal."""
        dossiers = self.root.parent.parent / "expedientes_l"
        dossiers.mkdir(exist_ok=True)
        read_only = paths.ReadOnlyDirs.from_sources(str(dossiers), [])
        refused = (
            (self.exports / "mdt.txt", "gis.export_extension_invalid", NO_READ_ONLY),
            (self.root / "rasters" / "mdt.tif", "gis.export_inside_project", NO_READ_ONLY),
            (dossiers / "mdt.tif", "core.write_target_read_only", read_only),
        )
        for target, code, guard in refused:
            with self.subTest(code=code), self.assertRaises(Exception) as caught:
                advance_layer.export_advance_surface(self.project, self.code, "a1", target, version=self.v1.uid, read_only=guard)
            self.assertEqual(getattr(caught.exception, "code", None), code)
            self.assertFalse(target.exists())
            self.assertFalse(target.with_name(target.name + ".tmp").exists())
        self.assertEqual(os.listdir(dossiers), [])
        existing = self.exports / "existente.tif"
        existing.write_bytes(b"anterior")
        with self.assertRaises(gis_messages.GisError) as caught:
            self.export("existente.tif", period="a1")
        self.assertEqual(caught.exception.code, "gis.export_target_exists")
        self.assertEqual(existing.read_bytes(), b"anterior")
        self.export("existente.tif", period="a1", overwrite=True)
        self.assertNotEqual(existing.read_bytes(), b"anterior")

    def test_an_advance_or_a_kind_that_is_not_there_is_rejected_without_writing(self) -> None:
        """RF-022-26: un plan o un avance que la versión no tiene, o una versión que no tiene el plan (V02), se rechaza con ``res.advance_grid_unknown`` nombrando el avance y la versión, sin escribir; una
        clase que no es ``surface`` ni ``excavation``, o un perfil que no existe, es un error del programa."""
        for plan, period, version in (("nada", "a1", self.v1.uid), (self.code, "a9", self.v1.uid), (self.code, "a1", self.v2.uid)):
            target = self.exports / f"no_{plan}_{period}.tif"
            with self.subTest(plan=plan, period=period, version=version), self.assertRaises(res_messages.ResError) as caught:
                advance_layer.export_advance_surface(self.project, plan, period, target, version=version, read_only=NO_READ_ONLY)
            self.assertEqual(caught.exception.code, "res.advance_grid_unknown")
            self.assertFalse(target.exists())
        with self.assertRaises(ValueError):
            self.export("x.tif", kind="otra")
        with self.assertRaises(ValueError):
            self.export("x.tif", profile="otro")

    def test_the_export_goes_by_steps_with_progress_and_cancelling_leaves_nothing_half_written(self) -> None:
        """RF-022-26, RNF-022-05 (como la 011): el GeoTIFF se escribe **por pasos** (el primero lee la rejilla y cada uno de los siguientes escribe una tesela, con su avance de 0 a 1) y cerrar los pasos a
        mitad (Esc) no deja ni el destino ni su temporal; y el destino anterior, si lo había, queda intacto."""
        target = self.exports / "por_pasos.tif"
        with mock.patch.object(gis_writer, "TILE_SIZE", 64):
            steps = advance_layer.export_advance_surface_steps(self.project, self.code, "a2", target, version=self.v1.uid, read_only=NO_READ_ONLY)
            seen = [next(steps) for _ in range(4)]
            self.assertEqual(seen[0], 0.0)
            self.assertEqual(seen, sorted(seen))
            self.assertTrue(all(0.0 <= value < 1.0 for value in seen))
            steps.close()
            self.assertFalse(target.exists())
            self.assertFalse(target.with_name(target.name + ".tmp").exists())
            whole = list(advance_layer.export_advance_surface_steps(self.project, self.code, "a2", target, version=self.v1.uid, read_only=NO_READ_ONLY))
        self.assertGreater(len(whole), 4)
        self.assertEqual(whole[-1], 1.0)
        self.assertTrue(target.is_file())
        before = target.read_bytes()
        with mock.patch.object(gis_writer, "TILE_SIZE", 64):
            steps = advance_layer.export_advance_surface_steps(self.project, self.code, "a2", target, version=self.v1.uid, read_only=NO_READ_ONLY, overwrite=True)
            next(steps)
            next(steps)
            steps.close()
        self.assertEqual(target.read_bytes(), before)
        self.assertFalse(target.with_name(target.name + ".tmp").exists())

    def test_exporting_with_the_project_read_only_works_outside_it_and_nothing_changes(self) -> None:
        """RF-022-26, D-29: con el proyecto abierto en solo lectura el GeoTIFF se exporta fuera de él (dentro, ``res.export_read_only_project``) y **ningún dato del proyecto cambia**: ni un hash de
        contenido ni un fichero de su carpeta."""
        outside = self.root.parent.parent / "fuera_l"
        outside.mkdir(exist_ok=True)
        hashes = self.rows("SELECT name, content_sha256 FROM gb_dataset ORDER BY name")
        files = sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*") if path.is_file() and path.parent != self.exports)
        with mock.patch.object(session_mod.Project, "writable", new_callable=mock.PropertyMock, return_value=False):
            with self.assertRaises(res_messages.ResError) as caught:
                self.export("solo_lectura.tif")
            self.assertEqual(caught.exception.code, "res.export_read_only_project")
            self.assertFalse((self.exports / "solo_lectura.tif").exists())
            written = advance_layer.export_advance_surface(self.project, self.code, "a4", outside / "mdt_a4.tif", version=self.v1.uid, read_only=NO_READ_ONLY)
        self.assertTrue(written.is_file())
        self.assertEqual(self.rows("SELECT name, content_sha256 FROM gb_dataset ORDER BY name"), hashes)
        self.assertEqual(sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*") if path.is_file() and path.parent != self.exports), files)

    # --- Lo que se edita fuera (al final: cambia el proyecto) ---------------------------------------------------------------

    def test_z_an_edit_outside_geoblender_blocks_the_contours_and_leaves_the_proposal_current(self) -> None:
        """RF-008-56, RF-022-14, P-10: lo que se cambia fuera de Geoblender en los **contornos** (salida, no editable a mano) los **bloquea** tras la comprobación de los datos; lo que se cambia en la
        **propuesta** (la geometría de un polígono) la deja vigente y editable, con el contenido nuevo: su cambio lo detecta el hash."""
        pad = self.dataset(f"res_pad_{self.code}")
        proposal_before = self.dataset(f"res_apx_{self.code}")
        self.edit_outside(f"res_pad_{self.code}_v01", 'UPDATE "{table}" SET front_name = ? WHERE fid = 1', "Retocado", moment="2031-01-01T00:00:01.000Z")
        ((blob,),) = self.rows(f'SELECT geom FROM "res_apx_{self.code}_v01" WHERE fid = 1')
        wkb = import_geoblender("core.gpkg.wkb")
        found = wkb.decode_geometry(bytes(blob))
        moved = wkb.encode_geometry("MULTIPOLYGON", [[np.asarray(ring, dtype=np.float64) + np.array([0.0, 3.0]) for ring in rings] for rings in found.coords], 25830, False)
        self.edit_outside(f"res_apx_{self.code}_v01", 'UPDATE "{table}" SET geom = ? WHERE fid = 1', moved, moment="2031-01-01T00:00:02.000Z")
        self.check()
        self.assertEqual(self.dataset(f"res_pad_{self.code}").status, datasets.DatasetStatus.BLOCKED)
        self.assertEqual(pad.status, datasets.DatasetStatus.CURRENT)
        after = self.dataset(f"res_apx_{self.code}")
        self.assertEqual((after.status, after.qgis_editable), (datasets.DatasetStatus.CURRENT, True))
        self.assertNotEqual(after.content_sha256, proposal_before.content_sha256)


if __name__ == "__main__":
    unittest.main()
