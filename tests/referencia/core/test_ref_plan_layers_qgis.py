# SPDX-License-Identifier: GPL-3.0-or-later
"""Las capas de las fases y de los avances frente a QGIS 4.2 (spec 022, T35; HU-022-5; RF-022-26, RF-022-14, RF-008-56; plan 022 §5.2.3 y §7.1; UI-31; P-10; la gemela de ``test_ref_pit_layer_qgis``).

Caso de referencia: V01 con **una partición de fases** (con un hallazgo) y, en otro proyecto, **un plan de avances** (4 periodos × 2 frentes), con las capas de verdad que escribe «Crear» y su estilo en la misma
transacción. La referencia externa es QGIS 4.2 (``GEOBLENDER_QGIS_DIR``): PyQGIS sin interfaz, con su GDAL y un perfil temporal, sobre una **copia** del GeoPackage del proyecto (QGIS puede pasar a WAL lo que
abre: ``docs/trampas.md`` §6):

- **Se abren con su estilo** (RF-022-26): cada capa es válida, está en el CRS del proyecto (EPSG:25830) y tiene el renderizador por reglas del estilo por defecto de ``layer_styles``; **cada entidad cae en una sola
  regla** (la de su fase, su periodo o su gravedad), con el rótulo de leyenda de la regla (UI-31: color **y** rótulo) y el **rótulo del mapa** activo con el campo o la expresión del estilo (la expresión se valida).
- **Las salidas no se editan a mano, la propuesta sí** (RF-008-56, RF-022-14, P-10): QGIS da por de solo lectura **todos** los campos de las capas de salida y enseña su nota; en la propuesta (``res_apx_``) **ninguno**,
  y QGIS **edita** su geometría y su nota y las guarda (en la copia), con lo que la capa sigue siendo válida.

Sin QGIS (sin la variable, o sin su GDAL) las clases se omiten con «[ENTORNO] qgis», que ``tools/check.py`` cuenta como «VERDE CON OMISIONES»; la T35 no se cierra sin una ejecución con QGIS anotada.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, ClassVar

from tests.support import qgis
from tests.support.core_fixtures import project_tmp
from tests.support.resources import requires
from tests.unit.reserves import milestone_advance_create as ac_create
from tests.unit.reserves import test_plan_layers as pl

INSPECT_SCRIPT = r"""
import json
import sqlite3
import sys

from osgeo import gdal
from qgis.core import QgsExpression, QgsExpressionContext, QgsLayerNotesUtils, QgsVectorLayer, QgsGeometry

gdal.UseExceptions()
gpkg, names, edit = sys.argv[1], json.loads(sys.argv[2]), sys.argv[3]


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
    return labels or ["ELSE"]


found = {"layers": {}}
for name in names:
    layer = QgsVectorLayer(f"{gpkg}|layername={name}", name, "ogr")
    info = {"valid": layer.isValid(), "features": layer.featureCount(), "wkb": int(plain(layer.wkbType())), "crs": layer.crs().authid()}
    renderer = layer.renderer()
    info["renderer"] = renderer.type()
    rules = renderer.rootRule().children() if renderer.type() == "RuleRenderer" else []
    info["rules"] = [[rule.label(), rule.filterExpression(), rule.symbol().color().name()] for rule in rules]
    labeling = layer.labeling()
    info["labels_enabled"] = layer.labelsEnabled()
    if labeling is not None:
        settings = labeling.settings()
        expression = QgsExpression(settings.fieldName) if settings.isExpression else None
        info["labeling"] = {"field": settings.fieldName, "is_expression": settings.isExpression, "placement": int(plain(settings.placement)),
                            "expression_ok": None if expression is None else not expression.hasParserError()}
    else:
        info["labeling"] = None
    config = layer.editFormConfig()
    info["fields"] = [field.name() for field in layer.fields()]
    info["read_only"] = [config.readOnly(index) for index in range(layer.fields().count())]
    info["notes"] = QgsLayerNotesUtils.layerNotes(layer)
    info["matches"] = [matching(layer, feature) for feature in layer.getFeatures()] if rules else []
    info["geometries_valid"] = all(feature.geometry().isGeosValid() for feature in layer.getFeatures() if feature.hasGeometry())
    found["layers"][name] = info

if edit:
    layer = QgsVectorLayer(f"{gpkg}|layername={edit}", edit, "ogr")
    result = {"started": layer.startEditing()}
    feature = next(layer.getFeatures())
    before = feature.geometry().area()
    moved = QgsGeometry(feature.geometry())
    moved.translate(0.0, 5.0)
    result["geometry"] = layer.changeGeometry(feature.id(), moved)
    result["note"] = layer.changeAttributeValue(feature.id(), layer.fields().indexOf("nota"), "corregido en QGIS")
    result["committed"] = layer.commitChanges()
    again = QgsVectorLayer(f"{gpkg}|layername={edit}", edit, "ogr")
    changed = next(again.getFeatures())
    result["valid"] = again.isValid()
    result["area_same"] = abs(changed.geometry().area() - before) < 1e-6
    result["note_value"] = changed["nota"]
    result["moved"] = abs(changed.geometry().boundingBox().yMinimum() - feature.geometry().boundingBox().yMinimum() - 5.0) < 1e-6
    found["edit"] = result
print("RESULT" + json.dumps(found))
"""
"""El guion de PyQGIS: el GeoPackage (una copia), las capas a mirar y la capa editable que se edita (o ``""``); en la salida, lo que ve QGIS de cada capa (validez, CRS, reglas con su color, rótulo del mapa, campos de
solo lectura, nota, la regla que cumple cada entidad) y lo que pasa al editar la geometría y una nota de la propuesta."""


class _Base:
    """Lo común: copiar el GeoPackage, mirar con QGIS y leer lo que ve."""

    seen: ClassVar[dict[str, Any]]
    tables: ClassVar[tuple[str, ...]]
    editable: ClassVar[str] = ""

    @classmethod
    def look(cls, database: Path) -> None:
        with qgis.PyqgisProcess(INSPECT_SCRIPT) as started:  # QGIS arranca (≈ 1 s) mientras se copia el proyecto
            out = cls.enterClassContext(project_tmp("gb-rpl-"))  # type: ignore[attr-defined]
            copy = out / "copia"
            copy.mkdir()
            target = copy / "project.gpkg"
            shutil.copyfile(database, target)
            result = started.finish(str(target), json.dumps(list(cls.tables)), cls.editable)
        if result.returncode != 0:
            raise RuntimeError(f"PyQGIS no abrió las capas: {qgis.output_of(result)}")
        (line,) = [text for text in result.stdout.splitlines() if text.startswith("RESULT")]
        cls.seen = json.loads(line.removeprefix("RESULT"))

    def layer(self, name: str) -> dict[str, Any]:
        info = self.seen["layers"][name]
        self.assertTrue(info["valid"], name)  # type: ignore[attr-defined]
        self.assertEqual(info["crs"], "EPSG:25830", name)  # type: ignore[attr-defined]
        return info  # type: ignore[no-any-return]


def _without_tests(cls: type) -> type:
    """``cls`` sin sus pruebas heredadas (solo se usa su montaje): las sustituye por ``None``, que el cargador no recoge."""
    return type(cls.__name__ + "Setup", (cls,), {name: None for name in dir(cls) if name.startswith("test")})


@requires(qgis.QGIS, qgis.QGIS_HINT)
class QgisPhaseLayersReferenceTest(_Base, _without_tests(pl.PhaseLayersTest)):  # type: ignore[misc]
    """V01 con una partición de fases y sus tres capas de verdad, vistas con QGIS."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.tables = tuple(f"res_{family}_{cls.code}_v01" for family in ("phs", "pvx", "pfn"))
        cls.look(cls.project.database_path)

    def test_a_the_layers_open_with_the_rule_of_each_phase_and_the_label_on_the_map(self) -> None:
        """RF-022-26, UI-31: ``res_phs_`` se abre en QGIS con **una regla por fase** (más «otra fase»), con el nombre como rótulo de leyenda; cada fase cae en **una** sola regla, la suya, y el rótulo del
        mapa está activo con el campo ``name``; ``res_pvx_`` y ``res_pfn_`` caen en su regla (vértice; aviso) con su rótulo (``number``; ``code``)."""
        info = self.layer(f"res_phs_{self.code}_v01")
        names = [row[0] for row in self.seen["layers"][f"res_phs_{self.code}_v01"]["rules"]][:-1]
        self.assertEqual(info["renderer"], "RuleRenderer")
        self.assertEqual(info["wkb"], 6)  # MultiPolygon
        self.assertEqual(sorted(match[0] for match in info["matches"]), sorted(names))
        self.assertEqual(len({rule[2] for rule in info["rules"]}), len(info["rules"]))
        self.assertTrue(info["labels_enabled"])
        self.assertEqual((info["labeling"]["field"], info["labeling"]["is_expression"]), ("name", False))
        vertices = self.layer(f"res_pvx_{self.code}_v01")
        self.assertTrue(all(match == ["Vértice de fase"] for match in vertices["matches"]))
        self.assertEqual(vertices["labeling"]["field"], "number")
        findings = self.layer(f"res_pfn_{self.code}_v01")
        self.assertTrue(findings["features"] > 0 and all(match == ["Aviso"] for match in findings["matches"]))
        self.assertEqual(findings["labeling"]["field"], "code")

    def test_b_every_field_is_read_only_and_the_note_says_it_is_regenerated(self) -> None:
        """RF-008-56, RF-022-26: QGIS da por de solo lectura **todos** los campos (``fid`` y las columnas) de las tres capas y enseña su nota; las geometrías son válidas; y los datos no son editables a
        mano (``qgis_editable`` falso)."""
        for table in self.tables:
            info = self.layer(table)
            self.assertTrue(all(info["read_only"]), (table, dict(zip(info["fields"], info["read_only"], strict=True))))
            self.assertIn("no se edita a mano", info["notes"])
            self.assertTrue(info["geometries_valid"], table)
        with self.project.read() as conn:
            self.assertEqual(conn.execute("SELECT DISTINCT qgis_editable FROM gb_dataset WHERE name LIKE ?", (f"res_p%_{self.code}",)).fetchall(), [(0,)])


@requires(qgis.QGIS, qgis.QGIS_HINT)
class QgisAdvanceLayersReferenceTest(_Base, _without_tests(pl.AdvanceLayersTest)):  # type: ignore[misc]
    """V01 con un plan de avances y sus capas de verdad, vistas y editadas con QGIS."""

    editable = "apx"

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.tables = tuple(f"res_{family}_{cls.code}_v01" for family in ("pad", "afn", "apx"))
        cls.editable = f"res_apx_{cls.code}_v01"
        cls.look(cls.project.database_path)

    def test_a_the_contours_and_the_proposal_open_with_a_colour_and_a_label_per_period(self) -> None:
        """RF-022-14, RF-022-26, UI-31: ``res_pad_`` y ``res_apx_`` se abren con **una regla por periodo** (más «otro periodo»), con su nombre y su fecha en el rótulo de leyenda y un color distinto; cada
        contorno cae en **una** regla, la de su periodo (dos frentes por periodo); el rótulo del mapa es una expresión que QGIS valida (frente, periodo y fecha); ``res_afn_`` cae en su regla de gravedad."""
        for family, geometry in (("pad", 5), ("apx", 6)):
            info = self.layer(f"res_{family}_{self.code}_v01")
            labels = [rule[0] for rule in info["rules"]]
            self.assertEqual((info["renderer"], len(labels), info["wkb"]), ("RuleRenderer", len(ac_create.PERIODS) + 1, geometry))
            self.assertTrue(all("hasta 20" in label for label in labels[:-1]), labels)
            self.assertEqual(len({rule[2] for rule in info["rules"]}), len(info["rules"]))
            self.assertEqual(len(info["matches"]), len(ac_create.PERIODS) * len(ac_create.FRONTS))
            self.assertTrue(all(len(match) == 1 and match[0] in labels[:-1] for match in info["matches"]))
            self.assertEqual({label: sum(match == [label] for match in info["matches"]) for label in labels[:-1]}, dict.fromkeys(labels[:-1], len(ac_create.FRONTS)))
            self.assertTrue(info["labels_enabled"])
            self.assertTrue(info["labeling"]["is_expression"] and info["labeling"]["expression_ok"])
            self.assertTrue(info["geometries_valid"], family)
        findings = self.layer(f"res_afn_{self.code}_v01")
        self.assertTrue(findings["features"] > 0 and all(match[0] in ("Error", "Aviso") for match in findings["matches"]))

    def test_b_the_outputs_are_read_only_and_the_proposal_is_editable_in_qgis(self) -> None:
        """RF-008-56, RF-022-14, P-10: QGIS da por de solo lectura **todos** los campos de ``res_pad_`` y ``res_afn_`` con su nota, y **ninguno** de ``res_apx_``, cuya nota dice que es editable; y QGIS
        **edita** la propuesta: abre la edición, mueve un polígono y corrige su nota, y lo guarda (en la copia) sin romper la capa."""
        for family in ("pad", "afn"):
            info = self.layer(f"res_{family}_{self.code}_v01")
            self.assertTrue(all(info["read_only"]), family)
            self.assertIn("no se edita a mano", info["notes"])
        proposal = self.layer(f"res_apx_{self.code}_v01")
        self.assertFalse(any(proposal["read_only"][proposal["fields"].index(name)] for name in ("frente", "periodo", "nota")), proposal["read_only"])
        self.assertIn("editable", proposal["notes"])
        edit = self.seen["edit"]
        self.assertEqual((edit["started"], edit["geometry"], edit["note"], edit["committed"], edit["valid"]), (True, True, True, True, True), edit)
        self.assertTrue(edit["area_same"] and edit["moved"])
        self.assertEqual(edit["note_value"], "corregido en QGIS")


if __name__ == "__main__":
    import unittest

    unittest.main()
