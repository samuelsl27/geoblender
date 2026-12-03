# SPDX-License-Identifier: GPL-3.0-or-later
"""La rampa por guía de un avance frente a QGIS 4.2 (spec 032, T32; HU-032-5; RF-032-16, RF-032-22, RF-032-23; RF-008-56; UI-31; la gemela de ``test_ref_pit_layer_qgis`` de la T18).

Caso de referencia: el proyecto de la cantera de ``tests.unit.reserves.test_advance_guide_store`` (``CreatedTest``) con un plan **creado** con una rampa por guía en el frente F1 del primer
avance: «Crear» escribe la capa de sus rampas (``res_arl_<plan>_v01``: el eje y el anillo de la banda) y la de sus hallazgos (``res_afn_<plan>_v01``), cada una con su estilo por defecto en
la misma transacción. En la **copia** del GeoPackage se añade, con la escritura y el estilo de ``reserves.advance_layer`` y ``reserves.plan_styles``, la capa de hallazgos de **un avance con una
rampa en terraplén** (``res_afn_relleno_v99``): las filas que da el cálculo de ``RampFindingsTest`` (una rampa en «dentro» en un avance que avanza menos que su banda, con su hallazgo
``res.advance_ramp_fill``). La referencia externa es QGIS 4.2 (``GEOBLENDER_QGIS_DIR``): PyQGIS sin interfaz, con su GDAL y un perfil temporal, sobre esa copia (``docs/trampas.md`` §6):

- **la capa de las rampas se abre con el estilo por tipo de las capas de cortas** (RF-032-23, UI-31): ``LineStringZ`` válidas en el CRS del proyecto, el renderizador por reglas del estilo por
  defecto con «Rampa», «Banda de rampa», «Revuelta», «Rellano» y «Otro tipo» (los nombres de la T18), cada línea en **una** regla, la de su tipo; el rótulo del mapa, una expresión que QGIS
  valida; todos sus campos de solo lectura y su nota (RF-008-56);
- **el hallazgo de la rampa en terraplén** (RF-032-16, RF-032-22) se abre con el estilo de los hallazgos de los avances: un punto en su lugar, en la regla «Aviso», de solo lectura.

Sin QGIS (sin la variable, o sin su GDAL) la clase se omite con «[ENTORNO] qgis», que ``tools/check.py`` cuenta como «VERDE CON OMISIONES»; la T32 no se cierra sin una ejecución con QGIS anotada.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, ClassVar

from tests.referencia.core.test_ref_plan_layers_qgis import INSPECT_SCRIPT, _without_tests
from tests.referencia.core.test_ref_road_layer_qgis import LINESTRING_Z
from tests.support import qgis
from tests.support.core_fixtures import project_tmp
from tests.support.package import import_geoblender
from tests.support.resources import requires
from tests.unit.reserves import test_advance_guide as guide_tests
from tests.unit.reserves import test_advance_guide_store as store_tests

advance_layer = import_geoblender("reserves.advance_layer")
plan_styles = import_geoblender("reserves.plan_styles")
cstyles = import_geoblender("core.constraints.styles")
gpkg = import_geoblender("core.gpkg")
fronts = import_geoblender("reserves.advance_fronts")

FILL_TABLE = "res_afn_relleno_v99"
"""La capa de hallazgos de prueba, en la copia: la de un avance con una rampa en terraplén."""
KIND_LABELS = {kind: cstyles.PIT_KIND_COLORS[kind][0] for kind in plan_styles.RAMP_KINDS}
"""El nombre de la regla de cada tipo de línea de una rampa (los de las capas de cortas)."""
POINT = 1


def fill_findings() -> tuple[Any, ...]:
    """Las filas de ``res_afn_`` del cálculo de la rampa en terraplén de ``RampFindingsTest`` (todos los hallazgos del plan, también el de la rampa)."""
    case = guide_tests.case_data.make_case(magnitude="m3", production=100000.0, tolerance_pct=0.01, years=guide_tests.FILL_YEARS)
    plain = fronts.calibrate_plan(case.job)
    advanced = plain.results[1].position_m - plain.results[0].position_m
    job = guide_tests.with_guides(case, ("f1", "a2", guide_tests.front_ramp("r2", mode="inside", x=guide_tests.INSIDE_X + advanced)))
    return advance_layer.finding_rows(fronts.calibrate_plan(job).findings)


@requires(qgis.QGIS, qgis.QGIS_HINT)
class QgisAdvanceRampLayersReferenceTest(_without_tests(store_tests.CreatedTest)):  # type: ignore[misc]
    """El plan creado con una rampa por guía y, en la copia, los hallazgos de una rampa en terraplén, vistos con QGIS (véase el módulo)."""

    seen: ClassVar[dict[str, Any]]
    fill_rows: ClassVar[tuple[Any, ...]]

    @classmethod
    def setUpClass(cls) -> None:
        started = cls.enterClassContext(qgis.PyqgisProcess(INSPECT_SCRIPT))  # QGIS arranca (≈ 1 s) mientras se prepara el proyecto
        super().setUpClass()
        cls.ramps = f"res_arl_{cls.plan.code}_v01"
        cls.findings = f"res_afn_{cls.plan.code}_v01"
        out = cls.enterClassContext(project_tmp("gb-rar-"))
        copy = out / "copia"
        copy.mkdir()
        target = copy / "project.gpkg"
        shutil.copyfile(cls.project.database_path, target)
        cls.write_fill_layer(target)
        result = started.finish(str(target), json.dumps([cls.ramps, cls.findings, FILL_TABLE]), "")
        if result.returncode != 0:
            raise RuntimeError(f"PyQGIS no abrió las capas: {qgis.output_of(result)}")
        (line,) = [text for text in result.stdout.splitlines() if text.startswith("RESULT")]
        cls.seen = json.loads(line.removeprefix("RESULT"))

    @classmethod
    def write_fill_layer(cls, path: Path) -> None:
        """La capa de hallazgos de la rampa en terraplén en ``path`` (la copia), con la escritura de ``reserves.advance_layer`` y el estilo de ``reserves.plan_styles``."""
        cls.fill_rows = fill_findings()
        db = gpkg.GpkgConnection.open_write(path)
        try:
            with db.transaction() as conn:
                advance_layer.write_finding_layer(conn, FILL_TABLE, cls.fill_rows, srs_id=cls.project.record.crs_epsg, label="relleno V99")
                row = plan_styles.style_for(conn, FILL_TABLE)
                assert row is not None
                conn.execute(f'INSERT INTO "{cstyles.STYLES_TABLE}" (f_table_catalog, f_table_schema, f_table_name, f_geometry_column, styleName, styleQML, styleSLD, useAsDefault, '
                             "description, owner) VALUES ('', '', ?, 'geom', ?, ?, '', 1, ?, '')", (FILL_TABLE, row.name, row.qml, row.description))
        finally:
            db.close()

    def layer(self, name: str) -> dict[str, Any]:
        info = self.seen["layers"][name]
        self.assertTrue(info["valid"], name)
        self.assertEqual(info["crs"], "EPSG:25830", name)
        return info  # type: ignore[no-any-return]

    def test_a_the_layer_of_the_ramps_opens_with_the_style_by_kind_of_the_pit_layers(self) -> None:
        """RF-032-23, UI-31: ``res_arl_`` se abre como ``LineStringZ`` válidas con el renderizador por reglas de su estilo por defecto: «Rampa», «Banda de rampa», «Revuelta», «Rellano» y «Otro
        tipo», cada una con su color; el eje cae en «Rampa» y la banda en «Banda de rampa» (cada línea en una sola regla); el rótulo del mapa es una expresión que QGIS valida."""
        info = self.layer(self.ramps)
        self.assertEqual((info["renderer"], info["wkb"], info["features"]), ("RuleRenderer", LINESTRING_Z, 2))
        labels = [rule[0] for rule in info["rules"]]
        self.assertEqual(labels, [*KIND_LABELS.values(), "Otro tipo"])
        self.assertEqual(len({rule[2] for rule in info["rules"]}), len(info["rules"]))
        self.assertEqual(info["matches"], [[KIND_LABELS["ramp"]], [KIND_LABELS["band"]]])
        self.assertTrue(info["labels_enabled"])
        self.assertTrue(info["labeling"]["is_expression"] and info["labeling"]["expression_ok"])
        self.assertTrue(info["geometries_valid"])

    def test_b_the_outputs_are_read_only_with_their_note(self) -> None:
        """RF-008-56: QGIS da por de solo lectura **todos** los campos de ``res_arl_`` y de ``res_afn_`` y enseña su nota (no se edita a mano)."""
        for table in (self.ramps, self.findings, FILL_TABLE):
            with self.subTest(capa=table):
                info = self.layer(table)
                self.assertTrue(all(info["read_only"]), dict(zip(info["fields"], info["read_only"], strict=True)))
                self.assertIn("no se edita a mano", info["notes"])

    def test_c_the_ramp_on_fill_gives_its_finding_in_the_warning_rule(self) -> None:
        """RF-032-16, RF-032-22: la rampa en terraplén da su hallazgo (``res.advance_ramp_fill``, con su longitud y su volumen) y QGIS lo abre como un punto en su lugar, en la regla «Aviso»
        del estilo de los hallazgos de los avances; los hallazgos del plan creado, también en su regla."""
        (fill,) = [row for row in self.fill_rows if row.code == "res.advance_ramp_fill"]
        self.assertGreater(fill.volume_m3, 100.0)
        self.assertGreater(fill.length_m, 10.0)
        info = self.layer(FILL_TABLE)
        self.assertEqual((info["wkb"], info["features"]), (POINT, len(self.fill_rows)))
        self.assertEqual(info["matches"], [["Aviso"]] * len(self.fill_rows))
        self.assertEqual(info["labeling"]["field"], "code")
        created = self.layer(self.findings)
        self.assertTrue(created["features"] > 0 and all(match == ["Aviso"] for match in created["matches"]))


if __name__ == "__main__":
    import unittest

    unittest.main()
