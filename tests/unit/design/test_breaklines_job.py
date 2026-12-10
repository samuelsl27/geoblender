# SPDX-License-Identifier: GPL-3.0-or-later
"""El trabajo de las líneas de rotura, sin Blender (spec 028, T18; RF-028-16, RF-028-24; plan 028 §5.3 «Trabajos»; ARQ-11).

``design.jobs`` declara el tipo ``des_breaklines`` y ``workers/des_breaklines.py`` lo envuelve. El hilo de Blender lee lo que usan las
fuentes (``design.breaklines.BreaklineSources``) y ``breakline_job_payload`` lo pone en la petición y en ``in/`` (arrays), sin nada del
proyecto; la superficie y la rejilla de bermas se copian a ``in/``. Aquí, con el ``WorkerContext`` de la 004 en el hilo:

- una corta con su rampa, las terrazas con su rejilla de bermas y una pista sobre ellas dan en ``out/breaklines.npz`` las roturas del
  cálculo directo (``breaklines_from``) **bit a bit**, con lo descartado; lo mismo la rejilla de bermas de una cantera calculada al vuelo;
- cancelar a mitad del cálculo, o con todo escrito justo antes de terminar, para el trabajo y deja ``out/`` vacía;
- una petición que no vale es ``request_invalid`` y no deja nada.

Datos inventados: los de ``test_breaklines_pit``, ``test_breaklines_berms`` y una pista recta sobre las terrazas.
"""

from __future__ import annotations

import dataclasses
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from types import MappingProxyType
from typing import Any
from unittest import mock

import numpy as np

from tests.support import design_fixtures as dfx
from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR
from tests.unit.design import test_breaklines_berms as berm_cases
from tests.unit.design import test_breaklines_edges as edge_cases
from tests.unit.design import test_breaklines_pit as pit_cases

breaklines = import_geoblender("design.breaklines")
design_jobs = import_geoblender("design.jobs")
gis_jobs = import_geoblender("gis.jobs")
writer = import_geoblender("gis.geotiff.writer")
catalog = import_geoblender("jobs.catalog")
protocol = import_geoblender("jobs.protocol")
job_paths = import_geoblender("jobs.paths")
worker_api = import_geoblender("jobs.worker_api")
job_messages = import_geoblender("jobs.messages")
road_layer = import_geoblender("design.road_layer")
i18n = import_geoblender("core.i18n")


def road_over_terraces() -> Any:
    """Una pista recta de 4 m de ancho hacia el este por el medio de las terrazas, subiendo de 1 288 a 1 306 m (inventada)."""
    x = berm_cases.X0 + np.arange(1.0, 31.5, 1.5)
    axis = np.column_stack([x, np.full(len(x), berm_cases.Y0 + 6.0), 1288.0 + 0.6 * (x - x[0])])
    return road_layer.RoadLayerRow(code="RDW-001", name="Pista", class_name="", state="current", profile="", points=axis, width_m=4.0)


def same(test: unittest.TestCase, found: Any, expected: Any) -> None:
    """Las roturas ``found`` son ``expected`` bit a bit, con lo descartado."""
    test.assertGreater(len(expected.lines), 0)
    test.assertEqual(len(found.lines), len(expected.lines))
    for got, want in zip(found.lines, expected.lines, strict=True):
        test.assertEqual((got.kind, got.level_m, got.bench_height_m, got.bench, got.length_m, got.gradient_pct),
                         (want.kind, want.level_m, want.bench_height_m, want.bench, want.length_m, want.gradient_pct))
        test.assertEqual(got.xyz.tobytes(), want.xyz.tobytes())
    test.assertEqual(dict(found.discarded), dict(expected.discarded))


class BreaklinesJobTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.base = Path(tempfile.mkdtemp(prefix="gb-t18u-"))
        cls.addClassCleanup(shutil.rmtree, cls.base, True)
        cls.berms, cls.surface = berm_cases.terraces()
        cls.surface_file, cls.berms_file = cls.base / "superficie.tif", cls.base / "bermas.tif"
        writer.write_geotiff(cls.surface, cls.surface_file, profile="project")
        writer.write_geotiff(cls.berms, cls.berms_file, profile="project")
        cls.sources = breaklines.BreaklineSources(
            ("pit", "berms", "roads"), tuple(pit_cases.pit_rows()), (pit_cases.ramp_sides(),), (road_over_terraces(),), "des_brm_bancos",
            None, MappingProxyType({"pit_not_live": 1}))

    def prepare(self, sources: Any, *, files: dict[str, Path] | None = None, **changes: object) -> Any:
        params, arrays = design_jobs.breakline_job_payload(sources)
        params.update({"name": "des_srf_bancos", "crs": gis_jobs.crs_json(dfx.CRS), "vertical": gis_jobs.vertical_json(dfx.VERTICAL),
                       "count": self.surface.values.size, **changes})
        request = protocol.new_request(design_jobs.DESIGN_BREAKLINES, label="Prueba", owner="des", params=params,
                                       operation_uid="op-prueba", environment="blender", timeout_s=600.0,
                                       grace_s=design_jobs.CANCEL_GRACE_S)
        folder = job_paths.job_dir(self.base / "jobs", request.job_uid).create()
        wanted = {design_jobs.INPUT_SURFACE: self.surface_file, design_jobs.INPUT_BERMS: self.berms_file} if files is None else files
        copied = {name: folder.copy_input(path, name) for name, path in wanted.items()}
        copied.update((name, folder.write_array(name, array)) for name, array in arrays.items())
        protocol.write_request(folder, dataclasses.replace(request, inputs=copied))
        return folder

    def context(self, folder: Any, *, sink: object = None, cancel: threading.Event | None = None) -> Any:
        return worker_api.WorkerContext(protocol.read_request(folder), folder, sink or worker_api.QueueSink(), cancel_event=cancel)

    def run_job(self, folder: Any) -> tuple[Any, dict]:
        ctx = self.context(folder)
        summary = import_geoblender("workers.des_breaklines").main(ctx)
        (ref,) = ctx.outputs
        self.assertEqual((ref.path, ref.role), (design_jobs.OUT_BREAKLINES.relative, design_jobs.OUT_BREAKLINES.role))
        return design_jobs.read_breaklines_npz(folder.path / ref.path), summary

    def test_worker_info_and_its_wrapper(self) -> None:
        """RF-028-24 (plan 004 §5.3.1): el tipo ``des_breaklines``, en el entorno de Blender y automático, con su ``run`` de
        ``design/jobs.py``, su nombre visible traducido, su envoltorio ``workers/des_breaklines.py`` y su estimación por celdas."""
        info = design_jobs.WORKER_INFOS_BY_NAME[design_jobs.DESIGN_BREAKLINES]
        self.assertEqual(design_jobs.WORKER_NAMES, (design_jobs.DESIGN_CONTOURS, design_jobs.DESIGN_BREAKLINES))
        self.assertIsInstance(info, catalog.WorkerInfo)
        self.assertEqual((info.name, info.environment, info.policy, info.run), ("des_breaklines", "blender", "auto", design_jobs.run_breaklines))
        self.assertTrue(i18n.load_messages().get(info.label_msgid))
        self.assertTrue((EXTENSION_DIR / "workers" / f"{info.name}.py").is_file())
        self.assertIsNone(info.estimate_s({}))
        self.assertAlmostEqual(info.estimate_s({"count": 1_000_000}), 1_000_000 * design_jobs.BREAKLINE_CELL_S)

    def test_the_three_sources_in_out_bit_for_bit(self) -> None:
        """RF-028-16: la corta, las bermas y la pista de ``out/breaklines.npz`` son las del cálculo directo bit a bit, en su orden y con lo
        descartado (lo que ya contó el hilo de Blender, sumado); el resumen las cuenta. En la petición no hay nada más que lo leído."""
        folder = self.prepare(self.sources)
        found, summary = self.run_job(folder)
        expected = breaklines.breaklines_from(self.sources, self.surface, self.berms)
        same(self, found, expected)
        self.assertEqual({line.kind for line in found.lines}, {"crest", "toe", "ramp_crest", "ramp_toe"})
        self.assertEqual(found.discarded["pit_not_live"], 1)
        self.assertEqual((summary["lines"], summary["discarded"]), (len(expected.lines), dict(expected.discarded)))

    def test_the_berms_of_a_quarry_on_the_fly(self) -> None:
        """T36 en el trabajo: lo leído de una cantera (``QuarryTerms``: la partida, los sectores y el perfil anotado, aquí bancos de 8 m
        anclados a 1 287,4 m) va en ``in/`` y el trabajo calcula su rejilla de bermas y sus roturas, bit a bit las del cálculo directo; sin
        rejilla de bermas que copiar."""
        surface, start = berm_cases.terrace_design()
        terms = breaklines.QuarryTerms(surface.grid, start, np.zeros(start.shape, dtype=np.intp), (8.0,), (1287.4,), "fixed", None, None, "",
                                       berm_cases.MOVED_M)
        sources = breaklines.BreaklineSources(("berms",), quarry=terms)
        folder = self.prepare(sources, files={design_jobs.INPUT_SURFACE: self.surface_file})
        found, _summary = self.run_job(folder)
        same(self, found, breaklines.breaklines_from(sources, surface))
        self.assertEqual({line.level_m for line in found.lines}, {1287.4, 1295.4})

    def test_the_edges_and_the_platforms_in_out_bit_for_bit(self) -> None:
        """RF-028-18 (T19) en el trabajo: con el terreno copiado a ``in/terrain`` y los contornos de las plataformas como arrays de ``in/``,
        los bordes y los contornos de ``out/`` son los del cálculo directo bit a bit, con lo descartado; sin rejilla de bermas."""
        design, terrain = edge_cases.surfaces(edge_cases.cut_and_fill)
        design_file, terrain_file = self.base / "diseno.tif", self.base / "terreno.tif"
        writer.write_geotiff(design, design_file, profile="project")
        writer.write_geotiff(terrain, terrain_file, profile="project")
        ring = np.array([(10.0, 10.0), (25.0, 10.0), (25.0, 18.0), (10.0, 18.0), (10.0, 10.0)]) + (edge_cases.X0, edge_cases.Y0)
        beyond = np.array([(90.0, 20.0), (110.0, 20.0), (110.0, 30.0), (90.0, 30.0), (90.0, 20.0)]) + (edge_cases.X0, edge_cases.Y0)
        sources = breaklines.BreaklineSources(("edges", "platforms"), discarded=MappingProxyType({"platform_discarded": 1}),
                                              terrain="gis_dtm_terreno", platforms=(ring, beyond))
        folder = self.prepare(sources, files={design_jobs.INPUT_SURFACE: design_file, design_jobs.INPUT_TERRAIN: terrain_file})
        found, _summary = self.run_job(folder)
        same(self, found, breaklines.breaklines_from(sources, design, None, terrain))
        self.assertEqual([line.kind for line in found.lines], ["edge_cut", "edge_fill", "platform", "platform"])
        self.assertEqual(dict(found.discarded), {"platform_discarded": 1, "platform_outside": 1})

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

                folder = self.prepare(self.sources)
                ctx = self.context(folder, sink=Sink(), cancel=cancel)
                with (mock.patch.object(worker_api, "PROGRESS_INTERVAL_S", 0.0), self.assertRaises(worker_api.JobCancelled)):
                    import_geoblender("workers.des_breaklines").main(ctx)
                self.assertTrue(cancel.is_set())
                self.assertEqual(list(folder.outputs_dir.iterdir()), [])
                self.assertGreater(len(seen), 2)

    def test_a_bad_request_is_explained(self) -> None:
        """RF-004-12: un CRS que falta, unas cortas que no casan con sus vértices o una fuente que necesita una rejilla que no está en
        ``in/`` son ``request_invalid``, sin nada en ``out/``."""
        for changes, files in (({"crs": None}, None), ({"pits": [{"code": "PIT-001"}]}, None), ({}, {})):
            with self.subTest(cambios=repr(changes), ficheros=files):
                folder = self.prepare(self.sources, files=files, **changes)
                with self.assertRaises((job_messages.JobError, worker_api.JobFailed)) as caught:
                    design_jobs.run_breaklines(self.context(folder))
                self.assertEqual(caught.exception.code, "request_invalid")
                self.assertEqual(list(folder.outputs_dir.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
