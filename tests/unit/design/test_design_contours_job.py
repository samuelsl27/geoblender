# SPDX-License-Identifier: GPL-3.0-or-later
"""El trabajo de las curvas de diseño, sin Blender (spec 028, T15; RF-028-15, RF-028-24; plan 028 §5.3 «Trabajos»; ARQ-11).

``design.jobs`` declara el tipo ``des_design_contours`` (un ``WorkerInfo`` con su estimador y su función ``run``) y
``workers/des_design_contours.py`` lo envuelve. Aquí, con el ``WorkerContext`` de la 004 en el hilo:

- la superficie copiada a ``in/`` (una rejilla GeoTIFF) y los parámetros de la petición dan en ``out/contours.npz`` las curvas del
  cálculo directo (``design.design_contours.design_contours``) **bit a bit**, con su huella; el resumen dice cuántas;
- cancelar a mitad del cálculo, o con todo escrito justo antes de terminar, para el trabajo (``JobCancelled``) y deja ``out/`` vacía;
- una petición que no vale es ``request_invalid`` y no deja nada.

Datos inventados: el plano inclinado de ``test_design_contours`` (de 296,3 a 333,8 m, celdas de 2 m).
"""

from __future__ import annotations

import dataclasses
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR
from tests.unit.design import test_design_contours as cases

design_contours = import_geoblender("design.design_contours")
design_jobs = import_geoblender("design.jobs")
gis_jobs = import_geoblender("gis.jobs")
writer = import_geoblender("gis.geotiff.writer")
catalog = import_geoblender("jobs.catalog")
protocol = import_geoblender("jobs.protocol")
job_paths = import_geoblender("jobs.paths")
worker_api = import_geoblender("jobs.worker_api")
job_messages = import_geoblender("jobs.messages")
i18n = import_geoblender("core.i18n")

RULES = {"interval_m": 1.0, "index_every_m": 5.0, "index_offset_m": -0.25, "simplify_m": 0.0, "min_length_m": 0.0}


class DesignContoursJobTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.base = Path(tempfile.mkdtemp(prefix="gb-t15u-"))
        cls.addClassCleanup(shutil.rmtree, cls.base, True)
        cls.raster = cases.plane()
        cls.surface = cls.base / "superficie.tif"
        writer.write_geotiff(cls.raster, cls.surface, profile="project")

    def params(self, **changes: object) -> dict:
        return {"name": "Plano", "crs": gis_jobs.crs_json(cases.CRS), "vertical": gis_jobs.vertical_json(cases.VERTICAL),
                "base_m": 0.0, **RULES, "count": self.raster.values.size, **changes}

    def prepare(self, params: dict) -> object:
        request = protocol.new_request(design_jobs.DESIGN_CONTOURS, label="Prueba", owner="des", params=params,
                                       operation_uid="op-prueba", environment="blender", timeout_s=600.0,
                                       grace_s=design_jobs.CANCEL_GRACE_S)
        folder = job_paths.job_dir(self.base / "jobs", request.job_uid).create()
        copied = {design_jobs.INPUT_SURFACE: folder.copy_input(self.surface, design_jobs.INPUT_SURFACE)}
        protocol.write_request(folder, dataclasses.replace(request, inputs=copied))
        return folder

    def context(self, folder: object, *, sink: object = None, cancel: threading.Event | None = None) -> object:
        return worker_api.WorkerContext(protocol.read_request(folder), folder, sink or worker_api.QueueSink(), cancel_event=cancel)

    def test_worker_info_and_its_wrapper(self) -> None:
        """RF-028-24 (plan 004 §5.3.1): un tipo, en el entorno de Blender y automático, con su ``run`` de ``design/jobs.py``, su nombre
        visible traducido, su envoltorio ``workers/des_design_contours.py`` y su estimación por celdas (sin ``count``, ninguna)."""
        info = design_jobs.WORKER_INFOS[0]
        self.assertEqual(design_jobs.WORKER_NAMES, (design_jobs.DESIGN_CONTOURS, design_jobs.DESIGN_BREAKLINES))  # y las roturas (T18)
        self.assertIs(design_jobs.WORKER_INFOS_BY_NAME[info.name], info)
        self.assertIsInstance(info, catalog.WorkerInfo)
        self.assertEqual((info.name, info.environment, info.policy), ("des_design_contours", "blender", "auto"))
        self.assertTrue(i18n.load_messages().get(info.label_msgid))
        self.assertTrue((EXTENSION_DIR / "workers" / f"{info.name}.py").is_file())
        self.assertTrue(callable(import_geoblender(f"workers.{info.name}").main))
        self.assertIsNone(info.estimate_s({}))
        self.assertAlmostEqual(info.estimate_s({"count": 1_000_000}), 1_000_000 * design_jobs.CELL_S)

    def test_contours_in_out_bit_for_bit(self) -> None:
        """RF-028-15: las curvas de ``out/contours.npz`` son las del cálculo directo bit a bit, con su huella; el resumen las cuenta."""
        folder = self.prepare(self.params())
        ctx = self.context(folder)
        summary = import_geoblender("workers.des_design_contours").main(ctx)
        (ref,) = ctx.outputs
        self.assertEqual((ref.path, ref.role), (design_jobs.OUT_CONTOURS.relative, design_jobs.OUT_CONTOURS.role))
        found = gis_jobs.read_contours(folder.path / ref.path)
        expected = design_contours.design_contours(self.raster, **RULES)
        self.assertGreater(len(expected), 0)
        self.assertEqual(len(found), len(expected))
        for got, want in zip(found, expected, strict=True):
            self.assertEqual((got.elevation, got.is_index, got.closed), (want.elevation, want.is_index, want.closed))
            self.assertEqual(got.xyz.tobytes(), want.xyz.tobytes())
        self.assertEqual((summary["contours"], summary["index"]), (len(expected), sum(1 for line in expected if line.is_index)))

    def test_cancel_midway_or_at_the_end_leaves_out_empty(self) -> None:
        """RF-028-24: cancelar a mitad del cálculo o con todo escrito (el último aviso, 100 %) para el trabajo y deja ``out/`` vacía."""
        for threshold in (0.5, 1.0):
            with self.subTest(cancelar_en=threshold):
                cancel = threading.Event()
                seen: list[float] = []

                class Sink:
                    def send(self, event: object, cancel=cancel, seen=seen, threshold=threshold) -> None:
                        if event.type == "progress":
                            seen.append(event.frac)
                            if event.frac >= threshold:
                                cancel.set()

                folder = self.prepare(self.params())
                ctx = self.context(folder, sink=Sink(), cancel=cancel)
                with (mock.patch.object(worker_api, "PROGRESS_INTERVAL_S", 0.0), self.assertRaises(worker_api.JobCancelled)):
                    import_geoblender("workers.des_design_contours").main(ctx)
                self.assertTrue(cancel.is_set())
                self.assertEqual(list(folder.outputs_dir.iterdir()), [])
                self.assertGreater(len(seen), 2)

    def test_a_bad_request_is_explained(self) -> None:
        """RF-004-12: una regla que no es un número o un CRS que falta son ``request_invalid``, sin nada en ``out/``."""
        for changes in ({"interval_m": "uno"}, {"crs": None}):
            with self.subTest(**{key: repr(value) for key, value in changes.items()}):
                folder = self.prepare(self.params(**changes))
                with self.assertRaises(job_messages.JobError) as caught:
                    design_jobs.run_design_contours(self.context(folder))
                self.assertEqual(caught.exception.code, "request_invalid")
                self.assertEqual(list(folder.outputs_dir.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
