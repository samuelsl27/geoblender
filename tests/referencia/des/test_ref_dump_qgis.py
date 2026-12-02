# SPDX-License-Identifier: GPL-3.0-or-later
"""La capa de entidades con un destino del estéril y las capas de hallazgos y de estados frente a QGIS 4.2 (spec 031, T25; HU-031-1, HU-031-2; RF-031-20, RF-031-08, RF-015-27, RF-008-56; plan 031 §5.1 y §7.1;
UI-31; la gemela de ``tests.referencia.core.test_ref_declared_qgis``; T50: las dos capas las escribe ``des.dump_layer``).

Caso de referencia: V01 con **un destino de verdad** («Escombrera norte», ``DMP-001``, con un tope de área superado y confirmado: un hallazgo con lugar) creado con la operación de la 031 y, tras
«Crear», **lo que sigue a la orden** (``entity_store.after_entity_change``): **la capa de entidades de verdad** (``des_enl_v01``, la que escribe ``des.entity_layer``) y las dos de ``des.dump_layer``
(``des_dfl_v01`` y ``des_dsl_v01``), con sus estilos en ``layer_styles``. La referencia externa es QGIS 4.2 (``GEOBLENDER_QGIS_DIR``): PyQGIS sin interfaz, con su GDAL y un perfil temporal, sobre una
**copia** del GeoPackage del proyecto (QGIS puede pasar a WAL lo que abre: ``docs/trampas.md`` §6); en la copia, la tabla de estados se reescribe con filas de prueba (su estilo ya está: aquí no hay un balance):

- **La capa de entidades se abre sin editar y con su tipo, su prioridad y su capacidad** (RF-031-20): válida, en el CRS del proyecto, con el estilo por defecto de ``layer_styles`` (su regla «Escombrera»),
  **todos** sus campos de solo lectura (también los dos de la 031) y su nota; el destino tiene el tipo ``dump``, **la prioridad** que se le dio y **la capacidad** de su curva (la de la cifra de la operación), los
  mismos valores que la tabla, y su huella es un polígono válido cuya área es la de la operación.
- **La capa de hallazgos** (RF-031-08): se abre en QGIS como una capa de **puntos** en el CRS del proyecto con su estilo (una regla por clase, con su **rótulo**: el color no va solo, UI-31, y el destino como
  rótulo del mapa), sus campos **todos** de solo lectura y su nota; cada hallazgo cae en **una** sola regla y está donde dice la tabla de hallazgos del destino.
- **La tabla de estados** se abre como una tabla (sin geometría) con sus campos y sus valores, **todos de solo lectura** y con su nota (T50).

Sin QGIS (sin la variable, o sin su GDAL) la clase se omite con «[ENTORNO] qgis», que ``tools/check.py`` cuenta como «VERDE CON OMISIONES»."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, ClassVar

from tests.support import qgis
from tests.support.core_fixtures import project_tmp
from tests.support.package import import_geoblender
from tests.support.resources import requires
from tests.support.provenance_contract import registered
from tests.unit.design import milestone_dump_create as base
from tests.unit.design.milestone_dump_steps import CODE, USER, DumpPrepareCase, request

cstyles = import_geoblender("core.constraints.styles")
dump_layer = import_geoblender("design.dump_layer")
dump_store = import_geoblender("design.dump_store")
entity_layer = import_geoblender("design.entity_layer")
entity_store = import_geoblender("design.entity_store")
gpkg = import_geoblender("core.gpkg")
store = import_geoblender("design.store")
provenance = import_geoblender("design.provenance")

LAYER = "des_enl_v01"
FINDINGS = "des_dfl_v01"
STATES = "des_dsl_v01"
POLYGON = 6
POINT = 1
STATE_ROWS = (
    dump_layer.StateRow("DMP-001", "p1", 1000.0, 999.5, 1010.0, 0.0, 400.0, 10.0, 1010.0, stage="Estado A"),
    dump_layer.StateRow("DMP-001", "p2", 2000.0, 1999.0, 1020.0, 1.5, 600.0, 20.0, 1020.0, stage="Estado A"),
)


def never(request_: Any) -> Any:
    raise AssertionError("aquí no se recalcula")

INSPECT_SCRIPT = r"""
import json
import sys

from osgeo import gdal
from qgis.core import QgsExpression, QgsExpressionContext, QgsLayerNotesUtils, QgsVectorLayer

gdal.UseExceptions()
gpkg, names = sys.argv[1], json.loads(sys.argv[2])


def plain(value):
    return getattr(value, "value", value)


def matching(layer, feature):
    context = QgsExpressionContext()
    context.setFields(layer.fields())
    context.setFeature(feature)
    labels = []
    for rule in layer.renderer().rootRule().children():
        if rule.filterExpression() == "ELSE":
            continue
        expression = QgsExpression(rule.filterExpression())
        expression.prepare(context)
        if expression.evaluate(context):
            labels.append(rule.label())
    return labels


found = {"layers": {}}
for name in names:
    layer = QgsVectorLayer(f"{gpkg}|layername={name}", name, "ogr")
    info = {"valid": layer.isValid(), "features": layer.featureCount(), "wkb": int(plain(layer.wkbType())), "crs": layer.crs().authid()}
    renderer = layer.renderer()
    info["renderer"] = None if renderer is None else renderer.type()
    rules = renderer.rootRule().children() if renderer is not None and renderer.type() == "RuleRenderer" else []
    info["rules"] = [[rule.label(), rule.filterExpression(), rule.symbol().color().name()] for rule in rules]
    labeling = layer.labeling()
    info["labeling"] = None if labeling is None else labeling.settings().fieldName
    config = layer.editFormConfig()
    info["fields"] = [field.name() for field in layer.fields()]
    info["read_only"] = [config.readOnly(index) for index in range(layer.fields().count())]
    info["notes"] = QgsLayerNotesUtils.layerNotes(layer)
    info["layer_read_only"] = layer.readOnly()
    rows = []
    for feature in layer.getFeatures():
        geometry = feature.geometry()
        rows.append({"attributes": {field: (None if value is None or str(value) == "NULL" else str(value)) for field, value in zip(info["fields"], feature.attributes())},
                     "rules": matching(layer, feature) if rules else [],
                     "valid": geometry.isGeosValid() if feature.hasGeometry() else None,
                     "area": geometry.area() if feature.hasGeometry() else None,
                     "point": [geometry.asPoint().x(), geometry.asPoint().y()] if feature.hasGeometry() and info["wkb"] == 1 else None})
    info["rows"] = rows
    found["layers"][name] = info
print("RESULT" + json.dumps(found))
"""
"""El guion de PyQGIS: el GeoPackage (una copia) y las capas a mirar; en la salida, lo que ve QGIS de cada capa (validez, CRS, geometría, reglas con su color, rótulo del mapa, campos y cuáles son de solo
lectura, nota, y de cada fila sus atributos, las reglas que cumple, su geometría y su lugar)."""


@requires(qgis.QGIS, qgis.QGIS_HINT)
class QgisDumpReferenceTest(base.CreateCase):
    """V01 con un destino creado, su capa de entidades de verdad y las capas de hallazgos y de estados, vistas con QGIS (véase el módulo)."""

    seen: ClassVar[dict[str, Any]]
    outcome: ClassVar[Any]
    stored: ClassVar[Any]
    findings: ClassVar[tuple[Any, ...]]
    entity_row: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        started = cls.enterClassContext(qgis.PyqgisProcess(INSPECT_SCRIPT))  # QGIS arranca (≈ 1 s) mientras se prepara el proyecto
        super().setUpClass()
        cls.enterClassContext(registered(provenance.operation_def(provenance.DUMP_LAYER, never)))
        asked = request(max_area_m2=1000.0)
        first = DumpPrepareCase.prepare(cls, asked)
        confirmations = dump_store.confirm_caps(dump_store.pending_confirmations(dump_store.compute(first.job), first.job), decided_by=USER, reason="El perímetro es el del proyecto",
                                                decided_on="2026-11-29T10:00:00Z")
        prepared = DumpPrepareCase.prepare(cls, asked, confirmations=confirmations)
        cls.clock.advance(minutes=1)
        cls.outcome = dump_store.compute(prepared.job)
        with store.DesignWriter(cls.project, provenance.DUMP, asked.name, version=cls.v1.uid) as writer:
            cls.stored = dump_store.create_dump(cls.project, writer, prepared, cls.outcome, decided_by=USER)
        cls.clock.advance(minutes=1)
        for _step in entity_store.after_entity_change(cls.project, cls.v1.uid):
            pass
        with cls.project.read() as read:
            cls.entity_row = {item.code: item for item in entity_layer.read_entity_layer(read, LAYER)}[CODE]
        out = cls.enterClassContext(project_tmp("gb-dq31-"))
        copy = out / "copia"
        copy.mkdir()
        target = copy / "project.gpkg"
        shutil.copyfile(cls.project.database_path, target)
        cls.findings = cls.write_layers(target)
        result = started.finish(str(target), json.dumps([LAYER, FINDINGS, STATES]))
        if result.returncode != 0:
            raise RuntimeError(f"PyQGIS no abrió las capas: {qgis.output_of(result)}")
        (line,) = [text for text in result.stdout.splitlines() if text.startswith("RESULT")]
        cls.seen = json.loads(line.removeprefix("RESULT"))

    @classmethod
    def write_layers(cls, path: Path) -> tuple[Any, ...]:
        """En la copia ``path``: la tabla de estados reescrita con las filas de prueba (el estilo que dejó la operación se conserva); devuelve los hallazgos con lugar de la capa que escribió la operación."""
        db = gpkg.GpkgConnection.open_write(path)
        try:
            with db.transaction() as conn:
                found = dump_layer.read_findings_layer(conn, FINDINGS)
                dump_layer.write_states_table(conn, STATES, STATE_ROWS)
        finally:
            db.close()
        return found

    def layer(self, name: str) -> dict[str, Any]:
        info = self.seen["layers"][name]
        self.assertTrue(info["valid"], name)
        return info  # type: ignore[no-any-return]

    def test_a_the_entity_layer_opens_without_editing_with_the_type_the_priority_and_the_capacity(self) -> None:
        """RF-031-20: ``des_enl_v01`` se abre en QGIS válida y en el CRS del proyecto, con su estilo por defecto (el destino cae en **una** regla, «Escombrera»), **todos** sus campos de solo lectura (también
        la prioridad y la capacidad) y su nota; el destino lleva el tipo ``dump``, **la prioridad** que se le dio (1) y **la capacidad** de la curva, los mismos valores que la tabla, con su huella como polígono."""
        info = self.layer(LAYER)
        self.assertEqual((info["renderer"], info["crs"], info["wkb"], info["features"]), ("RuleRenderer", "EPSG:25830", POLYGON, 1))
        self.assertEqual(info["fields"], ["fid", *entity_layer.COLUMN_NAMES])
        self.assertIn("priority", info["fields"])
        self.assertIn("capacity_m3", info["fields"])
        self.assertTrue(all(info["read_only"]), dict(zip(info["fields"], info["read_only"], strict=True)))
        self.assertIn("no se edita a mano", info["notes"])
        self.assertFalse(info["layer_read_only"], "la marca de capa no viaja en el estilo (RF-008-56 la protege)")
        (row,) = info["rows"]
        self.assertEqual(row["rules"], ["Escombrera"])
        shown = row["attributes"]
        self.assertEqual((shown["code"], shown["name"], shown["kind"], shown["state"]), (CODE, self.entity_row.name, "dump", "current"))
        self.assertEqual(int(shown["priority"]), 1)
        self.assertEqual(int(shown["priority"]), self.entity_row.priority)
        self.assertEqual(float(shown["capacity_m3"]), self.entity_row.capacity_m3)
        self.assertEqual(self.entity_row.capacity_m3, self.outcome.capacity_m3)
        self.assertGreater(float(shown["capacity_m3"]), 0.0)
        self.assertEqual(float(shown["area_m2"]), self.entity_row.area_m2)
        self.assertTrue(row["valid"])
        self.assertAlmostEqual(row["area"], self.entity_row.area_m2, delta=1e-6 * self.entity_row.area_m2)

    def test_b_the_style_of_the_entity_layer_has_the_dump_with_its_own_colour(self) -> None:
        """El estilo conoce el tipo ``dump`` (nueve tipos y «otra entidad», cada uno en sus tres reglas) con su color de ``ENTITY_KINDS``, distinto del de «otra entidad»."""
        info = self.layer(LAYER)
        by_label = {label: color for label, _condition, color in info["rules"]}
        self.assertEqual(len(by_label), 30)
        red, green, blue = cstyles.ENTITY_KINDS["dump"][1]
        self.assertEqual(by_label["Escombrera"], f"#{red:02x}{green:02x}{blue:02x}")
        self.assertNotEqual(by_label["Escombrera"], by_label[cstyles.ENTITY_OTHER_LABEL])

    def test_c_the_findings_layer_opens_as_points_with_a_rule_and_a_label_per_class_and_read_only_fields(self) -> None:
        """RF-031-08, RF-008-56, UI-31: la capa de hallazgos es de puntos en el CRS del proyecto, con una regla por clase **con su rótulo** y un color distinto cada una, el destino como rótulo del mapa, **todos**
        sus campos de solo lectura y su nota; cada hallazgo (el tope de área superado) cae en **una** regla y está donde dice la tabla de hallazgos del destino."""
        info = self.layer(FINDINGS)
        self.assertEqual((info["renderer"], info["crs"], info["wkb"], info["labeling"]), ("RuleRenderer", "EPSG:25830", POINT, "dump"))
        labels = [rule[0] for rule in info["rules"]]
        self.assertEqual(labels, [label for label, _rgb in dump_layer.FINDING_KINDS.values()] + ["Otro hallazgo"])
        self.assertEqual(len({rule[2] for rule in info["rules"]}), len(labels))
        self.assertEqual(info["fields"], ["fid", *dump_layer.FINDINGS_COLUMN_NAMES])
        self.assertTrue(all(info["read_only"]), dict(zip(info["fields"], info["read_only"], strict=True)))
        self.assertIn("no se edita a mano", info["notes"])
        self.assertEqual(info["features"], len(self.findings))
        self.assertTrue(self.findings, "el destino tiene al menos un hallazgo con lugar (el tope de área confirmado)")
        placed = {(item.code, item.x, item.y) for item in self.findings}
        for row in info["rows"]:
            self.assertEqual(len(row["rules"]), 1, row["attributes"])
            self.assertEqual(row["rules"], [dump_layer.FINDING_KINDS[row["attributes"]["kind"]][0]] if row["attributes"]["kind"] in dump_layer.FINDING_KINDS else ["Otro hallazgo"])
            self.assertEqual(row["attributes"]["dump"], CODE)
            self.assertIn((row["attributes"]["code"], *row["point"]), placed)
            self.assertIn(self.entity_row.name, row["attributes"]["text"])
        self.assertIn("des.dump_cap_area", [row["attributes"]["code"] for row in info["rows"]])

    def test_d_the_states_table_opens_as_a_table_with_its_values(self) -> None:
        """RF-031-20, RF-008-56: la tabla de estados se abre en QGIS como una tabla (sin geometría), con sus campos y los valores que se escribieron, **todos de solo lectura** y con su nota."""
        info = self.layer(STATES)
        self.assertEqual(info["features"], len(STATE_ROWS))
        self.assertEqual(info["fields"], ["fid", *dump_layer.STATES_COLUMN_NAMES])
        self.assertTrue(all(info["read_only"]), dict(zip(info["fields"], info["read_only"], strict=True)))
        self.assertIn("no se edita a mano", info["notes"])
        for row, expected in zip(info["rows"], STATE_ROWS, strict=True):
            shown = row["attributes"]
            self.assertEqual((shown["dump"], shown["period"]), (expected.dump, expected.period))
            self.assertEqual(shown["stage"], expected.stage)
            for name in dump_layer.STATES_COLUMN_NAMES[2:]:
                if name != "stage":
                    self.assertEqual(float(shown[name]), getattr(expected, name), name)


if __name__ == "__main__":
    import unittest

    unittest.main()
