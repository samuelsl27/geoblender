# SPDX-License-Identifier: GPL-3.0-or-later
"""La capa propuesta del propio plan como capa de contornos fijados: solo valen los contornos editados (spec 022, T58; HU-022-2; RF-022-14; P-10; hallazgo H3-3 del H3 en pantalla).

«Avances por periodo…» deja poner como **Capa de contornos fijados** la propuesta (``res_apx_<plan>``) del propio plan, que trae un polígono para **todos** los avances. Antes de T58 todos pasaban
a «fijado a mano» (en el H3, A1 de F1 daba 24,00 m en vez de 27,44 m), aunque la persona no hubiera tocado ninguno. Ahora, con la propia propuesta, solo se fijan los avances cuyo polígono ya no
es el que escribió «Crear» (se compara con ``res_pad_``, la geometría exacta: editar la ``nota`` no fija nada) y **los demás los sigue calculando la calibración**; la propuesta de **otro** plan sigue
siendo una capa de polígonos como cualquier otra (cada uno es un avance fijado: es lo que la persona eligió; ``milestone_advance_create.RoundTripTest``).

Sobre el proyecto de la cantera de ``milestone_advance_create`` (rejilla de 2 m, dos frentes 50/50, cuatro periodos). **En orden** (``test_a`` a ``test_d``): la tercera edita la capa por SQL, como QGIS.
"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import Any

import numpy as np

from tests.support.package import import_geoblender
from tests.unit.gis.masks.test_declared_blocked import core_operations_registered
from tests.unit.reserves import milestone_advance_create as create_tests
from tests.unit.reserves import milestone_advance_prepare as prep

advance_create = import_geoblender("reserves.advance_create")
advance_fronts = import_geoblender("reserves.advance_fronts")
advance_run = import_geoblender("reserves.advance_run")
advance_store = import_geoblender("reserves.advance_store")
external = import_geoblender("core.datasets.external")
gwkb = import_geoblender("core.gpkg.wkb")

PERIODS = create_tests.PERIODS
FRONTS = create_tests.FRONTS


class OwnProposalTest(create_tests.CreateCase):
    """RF-022-14, H3-3: con la propia propuesta como capa de contornos fijados, solo cuentan los editados."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(core_operations_registered())
        probe = cls.blank()
        cls.first = probe.plan_of()
        cls.keep = tempfile.TemporaryDirectory(prefix="gbp-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.clock.advance(minutes=1)
        cls.created = advance_create.create_advances(
            cls.project, advance_run.advance_calculate(probe.prepare(cls.first, restored=prep.dataset("restaurada_media")), directory=Path(cls.keep.name) / "a"))
        cls.layer = advance_create.declared.dataset_name("apx", cls.first.code)

    def prepared(self) -> Any:
        """Preparar el propio plan con su propuesta como capa de contornos fijados (en una versión donde ya están creados sus avances: preparar no escribe nada)."""
        return self.prepare(self.first, restored=prep.dataset("restaurada_media"), contours=self.layer)

    def edit_outside(self, sql: str, *params: Any) -> None:
        """Una edición de la propuesta hecha **fuera de Geoblender** (QGIS: su propia conexión y su ``last_change``)."""
        table = f"{self.layer}_v01"
        conn = sqlite3.connect(self.project.database_path, isolation_level=None)
        try:
            conn.execute(sql.format(table=table), params)
            conn.execute("UPDATE gpkg_contents SET last_change = ? WHERE table_name = ?", ("2031-01-01T00:00:01.000Z", table))
        finally:
            conn.close()
        list(external.external_check_steps(self.project))

    def test_a_the_unedited_proposal_fixes_nothing_and_calibrates_like_without_it(self) -> None:
        """RF-022-14, H3-3: la propuesta sin editar no fija ningún avance: el trabajo no trae contornos fijados y calibra **exactamente** igual que sin capa (las mismas posiciones, bit a bit)."""
        with_layer = self.prepared()
        without = self.prepare(self.first, restored=prep.dataset("restaurada_media"))
        self.assertEqual(with_layer.job.fixed, ())
        one, other = advance_fronts.calibrate_plan(with_layer.job), advance_fronts.calibrate_plan(without.job)
        self.assertEqual([(item.front, item.period, item.position_m.hex(), item.fixed) for item in one.results],
                         [(item.front, item.period, item.position_m.hex(), item.fixed) for item in other.results])
        self.assertFalse(any(item.fixed for item in one.results))

    def test_b_editing_the_note_fixes_nothing(self) -> None:
        """RF-022-14, P-10: editar un campo (la ``nota``) no fija nada: solo cuenta la geometría."""
        self.edit_outside('UPDATE "{table}" SET nota = ? WHERE fid = 1', "revisado a mano")
        self.assertEqual(self.prepared().job.fixed, ())

    def test_c_only_the_edited_polygon_is_fixed(self) -> None:
        """RF-022-14, H3-3: moviendo en la capa el polígono de **un** frente y periodo, solo ese avance queda fijado (con todas sus partes); los demás de la capa los sigue calculando la
        calibración, y el avance fijado da fijado y los demás no."""
        ((front, period, blob),) = self.rows(f'SELECT frente, periodo, geom FROM "{self.layer}_v01" WHERE fid = 1')
        found = gwkb.decode_geometry(bytes(blob))
        moved = [[np.asarray(ring, dtype=np.float64) + np.array([0.0, 3.0]) for ring in rings] for rings in found.coords]
        self.edit_outside('UPDATE "{table}" SET geom = ? WHERE fid = 1', gwkb.encode_geometry("MULTIPOLYGON", moved, 25830, False))
        prepared = self.prepared()
        self.assertEqual([(item.front, item.period) for item in prepared.job.fixed], [(front, period)])
        self.assertEqual(len(prepared.job.fixed[0].polygons), len(found.coords))
        calibration = advance_fronts.calibrate_plan(prepared.job)
        self.assertEqual({(item.front, item.period) for item in calibration.results if item.fixed}, {(front, period)})
        self.assertEqual(len(calibration.results), len(FRONTS) * len(PERIODS))

    def test_d_the_proposal_of_another_plan_still_fixes_every_polygon(self) -> None:
        """RF-022-14, T29: la propuesta de **otro** plan no tiene su ``res_pad_`` como referencia de este: cada polígono es un avance fijado (el contrato de ``res_apx_`` de la T29), edite o no."""
        other = self.store(self.derived(self.first, "Usa la propuesta de otro"))
        found = self.prepare(other, restored=prep.dataset("restaurada_media"), contours=self.layer)
        self.assertEqual(sorted((item.front, item.period) for item in found.job.fixed), sorted((front, period) for front in FRONTS for period in PERIODS))


if __name__ == "__main__":
    unittest.main()
