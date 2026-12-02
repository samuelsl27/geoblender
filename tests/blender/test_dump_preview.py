# SPDX-License-Identifier: GPL-3.0-or-later
"""La vista previa de los destinos del estéril y del balance de tierras en la Vista 3D (spec 031, T27; HU-031-1, HU-031-3; RF-031-21, RF-015-26; plan 031 §5.5; UI-08, UI-11, UI-12, UI-16, UI-17, UI-31; principio 8;
HT-2; comprobación manual en la T38).

La vista previa (``bl.draw.dump``, como ``bl.draw.plan`` y ``bl.draw.entity``) es un manejador de dibujo **sin objetos ni escritura**: lo que dibuja se prueba en sus lotes (sin ``gpu``:
``docs/trampas.md`` §3), sus nombres y su leyenda. Lo que dibuja lo arman ``design.dump_preview`` y ``reserves.balance_preview`` (dominio puro, con sus pruebas aparte: aquí entra a mano, como los datos de
``reserves.plan_preview`` en ``test_plan_preview.py``) y este módulo solo arma los lotes.

- RF-031-21 (a): **los perímetros** con el color del orden de su prioridad y su rótulo «nombre · prioridad n» (UI-31: el color no va solo);
- RF-031-21 (b): **lo que quitan las restricciones**: sus rayas, su rótulo con los m² sin relleno y, calculado, la capacidad que quitan si fueran la única; **las depresiones** con su marca y su rótulo;
- RF-031-21 (c): **por periodo, lo colocado y el déficit** en la leyenda: «cabe» o «no cabe: déficit … · K máximo …», o «sin K», **con su texto** además del color, y en cada perímetro lo colocado de su capacidad;
- UI-08 (d): ningún código ni clave a la vista, en español y en inglés;
- UI-12 (e): la leyenda cabe **en una esquina** a 1,0, 1,25 y 1,5556: ningún redibujo la deja pasar del centro de la vista, por muchas filas que tenga;
- RF-015-26, UI-11, UI-16, UI-17 (f): activarla pone los manejadores y el temporizador, la construye por pasos y **se quita** con su control (cancelar), al cambiar de proyecto o de versión y al conmutar a la
  interfaz de Blender; **no escribe en el proyecto ni crea nada en la escena**; quita las demás vistas previas;
- Principio 8 (z): desactivar Geoblender con ella activa lo quita todo.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import statistics
import time
import unittest
from collections.abc import Generator
from contextlib import ExitStack
from dataclasses import replace
from types import SimpleNamespace
from typing import Any
from unittest import mock

import bpy
import numpy as np

from tests.support import blender_ext
from tests.support.blender_ext import module_name

WEST, SOUTH, GROUND_M = 700_000, 4_400_000, 100
ORIGIN = SimpleNamespace(x0=WEST, y0=SOUTH, z0=GROUND_M)
VERSION = SimpleNamespace(uid="uid-v01", code="V01")
MAX_PUMPS = 2_000
REGION = (1920.0, 1001.0)
SCALES = (1.0, 1.25, 1.5556)
REDRAW_BUDGET_S = 0.005
BUILD_BUDGET_S = 1.0


def _module(name: str) -> Any:
    return importlib.import_module(f"{module_name()}.{name}")


def _no_ground(*_args: Any, **_kwargs: Any) -> Generator[None, None, None]:
    return None
    yield  # noqa: B901 - lo hace un generador


class DumpPreviewTest(unittest.TestCase):
    """La extensión habilitada una vez; la vista previa se prueba con datos de ``design.dump_preview`` y ``reserves.balance_preview`` hechos a mano y la superficie de partida sustituida."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        for name, module in (("dump", "bl.draw.dump"), ("plan", "bl.draw.plan"), ("entity", "bl.draw.entity"), ("constraints", "bl.draw.constraints"), ("dp", "design.dump_preview"),
                             ("bp", "reserves.balance_preview"), ("switcher", "bl.ui.switcher"), ("ps", "bl.scene.project_session"), ("scene_versions", "bl.scene.versions"), ("i18n", "core.i18n"),
                             ("design_draw", "bl.draw.design"), ("draw", "bl.draw"), ("phase_views", "bl.scene.phase_views"), ("dh_overlay", "bl.draw.dh_overlay")):
            setattr(cls, name, _module(module))
        cls.addClassCleanup(cls.dump.disable)

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def tearDown(self) -> None:
        if self.dump.enabled():
            self.dump.disable()

    # --- Datos --------------------------------------------------------------------------------

    @staticmethod
    def absolute(x: float, y: float) -> tuple[float, float]:
        return (WEST + x, SOUTH + y)

    def ring(self, x: float, y: float, width: float, height: float) -> np.ndarray:
        return np.array([self.absolute(x, y), self.absolute(x + width, y), self.absolute(x + width, y + height), self.absolute(x, y + height)])

    def perimeter(self, number: int, *, kind: str = "exterior") -> Any:
        """El destino ``number`` (0, 1, ...): 60 × 60 m a lo largo del eje x, con la prioridad ``number + 1`` y su color por su orden."""
        x = 10.0 + 80.0 * number
        return self.dp.PreviewDump(code=f"DMP-{number + 1:03d}", name=("Escombrera sur", "Escombrera norte", "Relleno del hueco", "Cuarta", "Quinta")[number], kind=kind, priority=number + 1, rank=number,
                                   rings=(self.ring(x, 10.0, 60.0, 60.0),), area_m2=3_600.0, anchor=self.absolute(x + 30.0, 40.0))

    def hatch(self, count: int = 3, x: float = 20.0) -> np.ndarray:
        rows = [(self.absolute(x, 20.0 + 4.0 * row), self.absolute(x + 20.0, 20.0 + 4.0 * row)) for row in range(count)]
        return np.array(rows, dtype=np.float64)

    def lost(self, dump: int = 0, *, area: float = 400.0, alone: float | None = None, hatch: int = 3) -> Any:
        return self.dp.PreviewLost(dump=f"DMP-{dump + 1:03d}", dump_name=self.perimeter(dump).name, zone="huerta", name="Huerta de decantación", area_m2=area, hatch=self.hatch(hatch),
                                   anchor=self.absolute(30.0, 24.0), alone_m3=alone, marginal_m3=None if alone is None else alone / 2.0)

    def depression(self, dump: int = 0) -> Any:
        return self.dp.PreviewDepression(dump=f"DMP-{dump + 1:03d}", dump_name=self.perimeter(dump).name, area_m2=120.0, volume_m3=250.0, depth_m=2.5, place=self.absolute(40.0, 50.0))

    def dumps(self, *, count: int = 2, lost: tuple[Any, ...] = (), depressions: tuple[Any, ...] = (), total: int | None = None, calculated: bool = False) -> Any:
        return self.dp.DumpsPreview(dumps=tuple(self.perimeter(number) for number in range(count)), lost=lost, depressions=depressions,
                                    depressions_total=len(depressions) if total is None else total, calculated=calculated, cell_m=2.0)

    def period(self, number: int, placed: float, deficit: float | None, fits: bool | None, kmax: float | None = None) -> Any:
        return self.bp.PreviewPeriodRow(period=f"P{number + 1}", name=f"Año {number + 1}", placed_m3=placed, added_m3=deficit, deficit_m3=deficit, kmax=kmax, fits=fits)

    def balance(self, *, deficit: bool = True, periods: int = 3, no_k: bool = False) -> Any:
        """El CE-031-04 a mano: P1 coloca 60.000 y cabe; P2 coloca 100.000 y no cabe (20.000 de déficit, K máximo 1,0667); P3 coloca 56.000 y cabe."""
        if no_k:
            rows = tuple(self.period(number, 0.0, None, None) for number in range(periods))
        elif deficit:
            rows = (self.period(0, 60_000.0, 0.0, True, 1.2), self.period(1, 100_000.0, 20_000.0, False, 160_000.0 / 150_000.0), self.period(2, 56_000.0, 0.0, True, 2.0))
        else:
            rows = tuple(self.period(number, 10_000.0, 0.0, True, 2.0) for number in range(periods))
        totals = () if no_k else (self.bp.PreviewDumpTotal("DMP-001", "Escombrera sur", 1, 100_000.0, 100_000.0, 0.0), self.bp.PreviewDumpTotal("DMP-002", "Escombrera norte", 2, 60_000.0, 56_000.0, 4_000.0))
        first = next((item.period for item in rows if item.fits is False), "")
        return self.bp.BalancePreview(name="Balance del plan", periods=rows, dumps=totals, complete=not no_k, first_deficit=first)

    def request(self, ask: Any, *, version: Any = VERSION, language: str = "es") -> Any:
        return self.dump.Request(SimpleNamespace(origin=ORIGIN), None if version is None else version.uid, "" if version is None else version.code, ask, language, ())

    def ask(self, *, with_balance: bool = False, jobs: bool = True, version: Any = VERSION) -> Any:
        balance = SimpleNamespace(table=object(), periods={"P1": "Año 1", "P2": "Año 2", "P3": "Año 3"}, name="Balance del plan") if with_balance else None
        return self.dump.DumpAsk(jobs=(object(),) if jobs else (), balance=balance, version=version, surface="terreno", dump_names={"DMP-001": "Escombrera sur", "DMP-002": "Escombrera norte"})

    @staticmethod
    def _steps_of(found: Any) -> Generator[None, None, Any]:
        yield
        return found

    def patched(self, found: Any, balance: Any = None) -> ExitStack:
        stack = ExitStack()
        stack.enter_context(mock.patch.object(self.ps, "current", return_value=SimpleNamespace(origin=ORIGIN)))
        stack.enter_context(mock.patch.object(self.scene_versions, "active", return_value=VERSION))
        stack.enter_context(mock.patch.object(self.dp, "dumps_preview_steps", side_effect=lambda *_a, **_k: self._steps_of(found)))
        stack.enter_context(mock.patch.object(self.bp, "balance_preview", return_value=balance))
        stack.enter_context(mock.patch.object(self.constraints, "ground_steps", side_effect=_no_ground))
        return stack

    def build(self, found: Any, balance: Any = None, *, ask: Any = None, **options: Any) -> Any:
        with self.patched(found, balance):
            work = self.dump.build_steps(self.request(ask or self.ask(with_balance=balance is not None, jobs=found is not None), **options))
            while True:
                try:
                    next(work)
                except StopIteration as done:
                    return done.value

    @staticmethod
    def batch(built: Any, key: str) -> Any:
        return next((batch for batch in built.lines.batches if batch.key == key), None)

    @staticmethod
    def local(batch: Any) -> np.ndarray:
        return batch.positions.astype(np.float64) + [ORIGIN.x0, ORIGIN.y0, ORIGIN.z0]

    @staticmethod
    def hexed(color: tuple[float, ...]) -> str:
        return "#{:02x}{:02x}{:02x}".format(*(round(part * 255.0) for part in color[:3]))

    def legend(self, built: Any) -> list[str]:
        return [row.text for row in built.lines.legend]

    def number(self, value: float, decimals: int = 0) -> str:
        return self.i18n.format_number(value, decimals)

    # --- (a) los perímetros con su prioridad ---------------------------------------------------------

    def test_a_the_perimeters_are_drawn_with_the_colour_of_their_priority_and_their_name_and_priority(self) -> None:
        """RF-031-21, UI-31 (M5): un lote por color: el perímetro del destino de prioridad 1 con el primer color de la paleta de órdenes y el de prioridad 2 con el segundo (4 lados cada uno); los
        rótulos dicen **nombre y prioridad** (el color no va solo); la leyenda lleva una fila por destino **con su tipo y su área** y el color de su perímetro; el resumen dice que 1 se rellena primero y que
        la vista previa no escribe."""
        dump = self.dump
        built = self.build(self.dumps())
        self.assertEqual([batch.key for batch in built.lines.batches], [dump.perimeter_key(0), dump.perimeter_key(1)])
        for rank in (0, 1):
            batch = self.batch(built, dump.perimeter_key(rank))
            self.assertEqual(batch.segments, 4)
            self.assertEqual(self.hexed(batch.color), self.hexed(self.phase_views.color_of(rank)))
        first = self.local(self.batch(built, dump.perimeter_key(0)))
        np.testing.assert_allclose(first[0], (WEST + 10.0, SOUTH + 10.0, GROUND_M), atol=1e-4)
        names = [label.text for label in built.lines.labels]
        self.assertEqual(names, ["«Escombrera sur» · prioridad 1", "«Escombrera norte» · prioridad 2"])
        legend = self.legend(built)
        self.assertEqual(legend[0], "Vista previa de los destinos · V01")
        self.assertEqual(legend[1], f"«Escombrera sur» · prioridad 1 · Escombrera exterior · {self.number(3_600.0)} m²")
        self.assertEqual([row.color for row in built.lines.legend[1:3]], [self.hexed(self.phase_views.color_of(0)), self.hexed(self.phase_views.color_of(1))])
        self.assertEqual(legend[-1], "A la cota del GeoOrigin")
        self.assertIn("1 se rellena primero", built.summary[0][0])
        self.assertIn("No escribe nada en el proyecto", built.summary[0][0])
        self.assertEqual([alert for _text, alert in built.summary], [False])

    def test_a2_a_hole_fill_says_so_and_more_dumps_than_colours_start_again(self) -> None:
        """RF-031-21, UI-31: un relleno de hueco dice su tipo en la leyenda; con más destinos que colores se vuelve al primero **pero cada fila lleva su nombre y su prioridad** (el color no es la única señal)."""
        many = self.dp.DumpsPreview(dumps=tuple(replace(self.perimeter(number % 5), code=f"DMP-{number + 1:03d}", name=f"Destino {number + 1}", priority=number + 1, rank=number,
                                                        kind="hole" if number == 1 else "exterior") for number in range(10)), lost=(), depressions=(), depressions_total=0, calculated=False, cell_m=2.0)
        built = self.build(many)
        legend = self.legend(built)
        self.assertIn(f"«Destino 2» · prioridad 2 · Relleno de hueco · {self.number(3_600.0)} m²", legend)
        self.assertEqual(self.dump.perimeter_key(0), self.dump.perimeter_key(len(self.phase_views.PALETTE)))
        self.assertEqual(len({row.text for row in built.lines.legend}), len(built.lines.legend), "cada fila se distingue por su texto")

    # --- (b) lo que quitan las restricciones y las depresiones --------------------------------------

    def test_b_the_restrictions_are_hatched_and_named_with_their_area_before_and_with_their_capacity_after_calculating(self) -> None:
        """RF-031-21, RF-031-07 (M5): las rayas de lo que quitan las restricciones son un lote aparte (3 tramos de 20 m), con el rótulo «zona · m² sin relleno» y, **tras calcular**, la capacidad que quita si
        fuera la única; una zona solo en el derrame dice «sin relleno en el derrame»; la leyenda cuenta las zonas con su color y el resumen las nombra."""
        dump = self.dump
        before = self.build(self.dumps(lost=(self.lost(),)))
        hatch = self.batch(before, dump.LOST)
        self.assertEqual(hatch.segments, 3)
        self.assertEqual(self.hexed(hatch.color), self.hexed(dump.LOST_COLOR))
        self.assertEqual(hatch.width_px, self.constraints.HATCH_PX)
        np.testing.assert_allclose(self.local(hatch)[:2], [(WEST + 20.0, SOUTH + 20.0, GROUND_M), (WEST + 40.0, SOUTH + 20.0, GROUND_M)], atol=1e-4)
        self.assertIn(f"«Huerta de decantación» · {self.number(400.0)} m² sin relleno", [label.text for label in before.lines.labels])
        self.assertIn("Sin relleno por restricciones (1): rayado", self.legend(before))
        self.assertIn("1 restricción le quita relleno a los perímetros (rayado)", [text for text, _alert in before.summary])
        after = self.build(self.dumps(lost=(self.lost(alone=120_000.0),), calculated=True))
        self.assertIn(f"«Huerta de decantación» · {self.number(400.0)} m² sin relleno · {self.number(120_000.0)} m³ de capacidad si fuera la única", [label.text for label in after.lines.labels])
        spill = self.build(self.dumps(lost=(self.lost(area=0.0),)))
        self.assertIn("«Huerta de decantación» · sin relleno en el derrame", [label.text for label in spill.lines.labels])

    def test_b2_each_depression_is_marked_and_named_and_the_summary_warns_that_nothing_is_corrected(self) -> None:
        """RF-031-08, RF-031-21 (M5): cada depresión es una cruz en su lugar (2 tramos con el brazo de 3 celdas de 2 m = 6 m, hacia el este y el norte) con el rótulo de su volumen y su profundidad; la
        leyenda las cuenta (y, con más de las marcadas, cuántas son y que se marcan las mayores); el resumen las pone **en alerta** y dice que no se corrige nada (un hallazgo)."""
        dump = self.dump
        built = self.build(self.dumps(depressions=(self.depression(),), calculated=True))
        cross = self.batch(built, dump.DEPRESSION)
        self.assertEqual(cross.segments, 2)
        points = self.local(cross)
        np.testing.assert_allclose(points[:2], [(WEST + 34.0, SOUTH + 50.0, GROUND_M), (WEST + 46.0, SOUTH + 50.0, GROUND_M)], atol=1e-4)
        self.assertIn(f"Depresión en «Escombrera sur»: {self.number(250.0)} m³, {self.number(2.5, 2)} m de profundidad", [label.text for label in built.lines.labels])
        self.assertIn("Depresiones cerradas creadas (1)", self.legend(built))
        self.assertEqual([(text.startswith("El relleno crea 1 depresión cerrada: no se corrige nada"), alert) for text, alert in built.summary if "depresión cerrada" in text], [(True, True)])
        capped = self.build(self.dumps(depressions=tuple(self.depression() for _ in range(10)), total=14, calculated=True))
        self.assertIn("Depresiones cerradas creadas (14); se marcan las 10 mayores", self.legend(capped))

    # --- (c) el balance: lo colocado y el déficit por periodo ------------------------------------------

    def test_c_every_period_says_what_was_placed_and_whether_it_fits_with_its_text_and_not_only_its_colour(self) -> None:
        """RF-031-21, RF-031-16, UI-31 (M4, M5): una fila por periodo con lo colocado y **«cabe» o «no cabe: déficit … · K máximo …»** (a mano, CE-031-04: P2 coloca 100.000 y le sobran 20.000, K
        máximo 160.000/150.000 = 1,0667, escrito «1,06», truncado a la baja: T48), con el color verde o rojo **además** del texto; el resumen avisa en alerta de que no cabe en P2 con su déficit acumulado; cada perímetro dice lo colocado
        de su capacidad."""
        built = self.build(self.dumps(), self.balance())
        rows = {row.text: row.color for row in built.lines.legend}
        fits, no_fit = f"«Año 1» · colocado {self.number(60_000.0)} m³ · cabe", f"«Año 2» · colocado {self.number(100_000.0)} m³ · no cabe: déficit {self.number(20_000.0)} m³ · K máximo {self.number(1.06, 2)}"
        self.assertEqual(rows[fits], self.hexed(self.dump.FITS_COLOR))
        self.assertEqual(rows[no_fit], self.hexed(self.dump.DEFICIT_COLOR))
        self.assertEqual(rows[f"«Año 3» · colocado {self.number(56_000.0)} m³ · cabe"], self.hexed(self.dump.FITS_COLOR))
        self.assertIn(f"El estéril no cabe en «Año 2»: déficit acumulado de {self.number(20_000.0)} m³", [text for text, _alert in built.summary])
        self.assertEqual([alert for text, alert in built.summary if text.startswith("El estéril no cabe")], [True])
        names = [label.text for label in built.lines.labels]
        self.assertIn(f"«Escombrera sur» · prioridad 1 · colocado {self.number(100_000.0)} de {self.number(100_000.0)} m³", names)
        self.assertIn(f"«Escombrera norte» · prioridad 2 · colocado {self.number(56_000.0)} de {self.number(60_000.0)} m³", names)

    def test_c2_a_balance_that_fits_says_so_and_one_without_k_does_not_say_it_fits(self) -> None:
        """RF-031-10, RF-031-21: un balance que cabe lo dice en el resumen; sin K de una unidad **no se enseña ningún «cabe»** ni déficit: cada periodo dice «sin K: no se coloca nada» y el resumen avisa
        en alerta de que falta un K y no se supone ninguno."""
        fits = self.build(self.dumps(), self.balance(deficit=False))
        self.assertIn("El estéril cabe en los destinos", [text for text, _alert in fits.summary])
        self.assertFalse(any("no cabe" in text for text in self.legend(fits)))
        missing = self.build(self.dumps(), self.balance(no_k=True))
        legend = self.legend(missing)
        self.assertEqual([text for text in legend if "sin K" in text], [f"«Año {number}» · sin K: no se coloca nada" for number in (1, 2, 3)])
        self.assertFalse(any(" cabe" in text for text in legend))
        self.assertIn(("El balance no da déficit: falta algún K y no se supone ninguno", True), missing.summary)
        self.assertTrue(all(row.color is None for row in missing.lines.legend if "sin K" in row.text), "sin dato no hay color de «cabe» ni de «no cabe»")

    def test_c3_the_balance_alone_has_a_legend_and_a_summary_and_draws_nothing_in_the_view(self) -> None:
        """RF-031-21: el balance sin destinos que dibujar (el diálogo de «Balance de tierras…» no tiene los perímetros) da la leyenda por periodo y su resumen, sin lotes ni nombres ni superficie."""
        built = self.build(None, self.balance(), ask=self.ask(with_balance=True, jobs=False))
        self.assertEqual((built.lines.batches, built.lines.labels), ((), ()))
        legend = self.legend(built)
        self.assertEqual(legend[0], "Vista previa de los destinos · V01")
        self.assertEqual(len(legend), 4)
        self.assertTrue(built.summary[0][0].startswith("Vista previa del balance de tierras «Balance del plan» en V01"))

    def test_c4_a_preview_is_of_the_dumps_or_of_the_balance_and_of_at_least_one(self) -> None:
        """Una vista previa es de los destinos o de su balance (o de los dos), no de ninguno."""
        with self.assertRaises(ValueError):
            self.dump.DumpAsk()
        self.assertEqual(self.dump.DumpAsk(jobs=[object()]).jobs[0].__class__, object)
        self.assertEqual(self.dump.DumpAsk(balance=object()).jobs, ())

    def test_c5_it_is_made_from_the_prepared_dumps_with_their_version_and_surface(self) -> None:
        """T29: ``DumpAsk.of_prepared`` toma de lo preparado (``PreparedDump``) los trabajos, la versión y la superficie de partida."""
        prepared = [SimpleNamespace(job="uno", version=VERSION, start_surface="gis_dtm_partida"), SimpleNamespace(job="dos", version=VERSION, start_surface="otra")]
        ask = self.dump.DumpAsk.of_prepared(prepared, {"X": 1}, zone_names={"huerta": "Huerta"})
        self.assertEqual((ask.jobs, ask.version_uid, ask.version_code, ask.surface, dict(ask.outcomes), dict(ask.zone_names)), (("uno", "dos"), "uid-v01", "V01", "gis_dtm_partida", {"X": 1}, {"huerta": "Huerta"}))

    # --- (d) ninguna clave a la vista ------------------------------------------------------------------

    def test_d_no_code_or_key_is_shown_in_spanish_or_in_english(self) -> None:
        """UI-08: lo que se escribe (nombres, leyenda y resumen) en español y en inglés **no lleva ningún código** de destino, de mensaje (``des.…``, ``res.…``) ni de periodo; sale el nombre de la persona."""
        found = self.dumps(lost=(self.lost(alone=1_000.0),), depressions=(self.depression(),), calculated=True)
        for language in ("es", "en"):
            with self.subTest(language=language):
                self.i18n.set_language(language)
                built = self.build(found, self.balance(), language=language)
                texts = [*(label.text for label in built.lines.labels), *self.legend(built), *(text for text, _alert in built.summary)]
                self.assertGreater(len(texts), 15)
                for text in texts:
                    self.assertNotRegex(text, r"\b[A-Z]{3}-\d{3}\b", text)
                    self.assertNotRegex(text, r"\b(?:des|res|core)\.[a-z_]+", text)
                    self.assertNotRegex(text, r"\{[a-z_]+\}", text)
                self.assertTrue(any("Escombrera sur" in text for text in texts))
        self.assertIn("«Año 2» · placed", " ".join(texts))

    # --- (e) UI-12: la leyenda en su esquina ----------------------------------------------------------------

    def test_e_the_legend_fits_in_its_corner_and_never_reaches_the_centre_of_the_view(self) -> None:
        """UI-12 (M5): con 30 filas, la leyenda se corta para que su borde alto quede **por debajo del centro de la vista** a las tres escalas efectivas (1,0, 1,25 y 1,5556) y acaba con una fila «… y N
        más»; el título se conserva; con pocas filas no se toca."""
        overlay = self.dh_overlay
        rows = (overlay.LegendRow("Título"), *(overlay.LegendRow(f"Fila {number}", "#8cd3ff") for number in range(30)))
        for scale in SCALES:
            with self.subTest(scale=scale):
                fitted = self.dump.fit_legend(rows, REGION, scale)
                self.assertLess(len(fitted), len(rows))
                self.assertEqual(fitted[0].text, "Título")
                self.assertTrue(fitted[-1].text.startswith("… y "), fitted[-1].text)
                height = (overlay.MARGIN_PX + len(fitted) * overlay.ROW_PX + overlay.PAD_PX) * scale
                self.assertLessEqual(height, REGION[1] / 2.0 + 1e-9, "el borde alto de la leyenda queda por debajo del centro")
                self.assertGreaterEqual(len(fitted), 4)
        few = rows[:5]
        self.assertIs(self.dump.fit_legend(few, REGION, 1.0), few)

    def test_e2_three_dumps_and_eight_periods_fit_without_cutting_anything(self) -> None:
        """UI-12, UI-31: con 3 destinos, las restricciones, las depresiones y 8 periodos la leyenda **no se corta** a ninguna de las tres escalas en 1920 × 1001 (cabe en su esquina)."""
        rows = tuple(self.period(number, 10_000.0, 0.0, True, 2.0) for number in range(8))
        balance = replace(self.balance(), periods=rows)
        built = self.build(self.dumps(count=3, lost=(self.lost(),), depressions=(self.depression(),), calculated=True), balance)
        for scale in SCALES:
            fitted = self.dump.fit_legend(built.lines.legend, REGION, scale)
            self.assertEqual(len(fitted), len(built.lines.legend), f"a {scale} se cortaría la leyenda: {len(built.lines.legend)} filas")

    def test_e3_the_summary_and_the_legend_are_anchored_to_the_corners_below_the_centre(self) -> None:
        """UI-12: de lo que se pinta (``screen_items``), la leyenda va abajo a la derecha y el resumen arriba a la izquierda y ninguno de los dos fondos pasa del centro de la región por el lado que no es suyo."""
        built = self.build(self.dumps(count=3, lost=(self.lost(),), depressions=(self.depression(),), calculated=True), self.balance())
        matrix = np.eye(4)
        items = self.design_draw.screen_items(built, matrix, REGION, measure=lambda text: 8.0 * len(text), scale=1.0)
        boxes = [item for item in items if item.__class__.__name__ == "Box"]
        self.assertGreater(len(boxes), 3)
        panels = [box for box in boxes if tuple(box.color) == tuple(self.dh_overlay.PANEL)]
        legend_panel = min(panels, key=lambda box: box.y0)
        self.assertGreaterEqual(legend_panel.x1, REGION[0] - 2.0 * self.dh_overlay.MARGIN_PX, "la leyenda va a la derecha")
        self.assertLessEqual(legend_panel.y1, REGION[1] / 2.0, "la leyenda no pasa del centro")
        summary_panel = max(panels, key=lambda box: box.y0)
        self.assertLessEqual(summary_panel.x0, 2.0 * self.dh_overlay.MARGIN_PX, "el resumen va a la izquierda")
        self.assertGreaterEqual(summary_panel.y0, REGION[1] / 2.0 - 1e-9, "el resumen no pasa del centro")

    # --- (f) activar y quitar -----------------------------------------------------------------------------

    def pump(self) -> Any:
        for _ in range(MAX_PUMPS):
            if self.dump.tick() is None:
                return self.dump.built()
        self.fail("la construcción no acaba")

    def test_f_it_is_registered_built_by_steps_and_removed_by_every_way_out(self) -> None:
        """RF-015-26, UI-11, UI-16, UI-17 (M5): ``enable`` pone los manejadores de dibujo y el temporizador y la construye por pasos (``tick``); se quita **con su control** (cancelar, cerrar el
        diálogo), **al cambiar de proyecto**, **al cambiar de versión** y **al conmutar a la interfaz de Blender** (volver no la pone sola); lo que se construía a mitad se cierra y el temporizador se
        detiene; **no escribe en el proyecto ni crea ningún objeto en la escena** (el proyecto de la prueba no tiene ni conexión: tocarlo falla)."""
        dump, switcher = self.dump, self.switcher
        before_fingerprint = blender_ext.state_fingerprint()
        scene = (len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.curves), len(bpy.data.collections))
        found = self.dumps(lost=(self.lost(),), depressions=(self.depression(),), calculated=True)
        with self.patched(found, self.balance()):
            dump.enable(self.ask(with_balance=True))
            self.assertTrue(dump.enabled() and dump.drawing() and dump.building())
            self.assertTrue(bpy.app.timers.is_registered(dump.tick))
            self.assertIs(dump.current().version, VERSION)
            built = self.pump()
            self.assertIs(dump.preview().dumps, found)
            self.assertFalse(dump.building())
            self.assertEqual(len(built.lines.batches), 4)
            dump.replace(self.ask(with_balance=False))  # el diálogo cambia lo que se prepara: se rehace
            self.assertTrue(dump.building())
            dump.disable()  # cancelar a mitad: lo que se construía se cierra y el temporizador se va
            self.assertFalse(dump.enabled() or dump.drawing() or dump.building())
            self.assertIsNone(dump.built())
            self.assertFalse(bpy.app.timers.is_registered(dump.tick))
            self.assertNotIn(dump.disable, switcher.blender_hooks())
            dump.enable(self.ask())  # conmutar a la interfaz de Blender: ida y vuelta
            self.pump()
            window = bpy.context.window_manager.windows[0]
            self.addCleanup(switcher.forget)
            with mock.patch.object(switcher, "_marked", return_value={window.workspace.name}):
                self.assertTrue(switcher.toggle(window, "BLENDER").workspace)
            self.assertFalse(dump.enabled() or dump.drawing() or dump.building())
            other_space = next(space.name for space in bpy.data.workspaces if space.name != window.workspace.name)
            with mock.patch.object(switcher, "_marked", return_value={other_space}):
                self.assertEqual(switcher.toggle(window, "GEOBLENDER").workspace, other_space)
            self.assertFalse(dump.enabled(), "volver no la pone sola")
            dump.enable(self.ask())  # cerrar el proyecto
            self.pump()
            dump.on_project_changed(None)
            self.assertFalse(dump.enabled() or dump.drawing())
            dump.enable(self.ask())  # abrir otro proyecto
            dump.on_project_changed(SimpleNamespace(origin=ORIGIN))
            self.assertFalse(dump.enabled() or dump.drawing())
            dump.enable(self.ask())  # cambiar de versión
            self.pump()
            with mock.patch.object(self.scene_versions, "active", return_value=SimpleNamespace(uid="uid-v02", code="V02")):
                dump.on_version_changed()
            self.assertFalse(dump.enabled() or dump.drawing() or dump.building())
        diff = blender_ext.fingerprint_diff(before_fingerprint, blender_ext.state_fingerprint())
        mine = [line for line in diff if line.startswith(("draw_handlers", "handlers", "timers")) and "switcher" not in line]
        self.assertEqual(mine, [], diff)
        self.assertEqual((len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.curves), len(bpy.data.collections)), scene, "no crea nada en la escena")

    @staticmethod
    def fake_view() -> Any:
        """Una Vista 3D de mentira (la de ``blender -b`` no tiene región): lo que lee y escribe ``bl.ui.views.frame_box``."""
        import mathutils

        rv3d = SimpleNamespace(view_location=mathutils.Vector((10.0, 20.0, 30.0)), view_distance=77.0, view_perspective="PERSP")
        space = SimpleNamespace(lens=50.0, clip_start=0.5, clip_end=2000.0)
        area = SimpleNamespace(tag_redraw=lambda: None, type="VIEW_3D")
        return SimpleNamespace(window=object(), area=area, region=SimpleNamespace(width=1920, height=1001), rv3d=rv3d, space=space)

    def test_g_activating_the_preview_frames_the_view_once_on_what_it_draws_and_gives_it_back_on_cancelling(self) -> None:
        """UI-12, UI-16 (M5): con la vista previa abierta desde un diálogo modal la persona no puede acercar la vista; al activarla, la Vista 3D se **encuadra una vez** en lo que dibuja (la caja de los
        perímetros, en locales respecto al GeoOrigin: de x = 10 a 150 m y de y = 10 a 70 m, centro (80, 40)) cuando acaba de construirse; rehacerla al cambiar un campo **no vuelve a encuadrar**; y al
        quitarla (cancelar, Esc, crear) la vista **vuelve a como estaba**, salvo que la persona la haya movido entretanto."""
        views_ui = _module("bl.ui.views")
        view = self.fake_view()
        before = (tuple(view.rv3d.view_location), view.rv3d.view_distance, view.space.clip_start, view.space.clip_end)
        with self.patched(self.dumps()), mock.patch.object(views_ui, "target_view3d", return_value=view):
            self.dump.enable(self.ask())
            self.assertEqual(tuple(view.rv3d.view_location), before[0], "hasta que acaba de construirse, la vista no se mueve")
            self.pump()
            location = tuple(float(c) for c in view.rv3d.view_location)
            self.assertAlmostEqual(location[0], 80.0, delta=1e-3)
            self.assertAlmostEqual(location[1], 40.0, delta=1e-3)
            self.assertNotEqual(view.rv3d.view_distance, 77.0, "se acercó a lo dibujado")
            applied = (tuple(view.rv3d.view_location), view.rv3d.view_distance)
            self.dump.replace(self.ask())  # un campo del diálogo cambió: se rehace
            self.pump()
            self.assertEqual((tuple(view.rv3d.view_location), view.rv3d.view_distance), applied, "una sola vez")
            self.dump.disable()
            self.assertEqual((tuple(view.rv3d.view_location), view.rv3d.view_distance, view.space.clip_start, view.space.clip_end), before, "cancelar deja la vista como estaba")
            self.dump.enable(self.ask())
            self.pump()
            view.rv3d.view_location = type(view.rv3d.view_location)((1.0, 2.0, 3.0))  # la persona orbita o se desplaza
            self.dump.disable()
            self.assertEqual(tuple(view.rv3d.view_location), (1.0, 2.0, 3.0), "lo que la persona movió, no se le deshace")

    def test_g2_without_a_view_or_without_perimeters_activating_the_preview_changes_nothing(self) -> None:
        """UI-12: sin Vista 3D (un guion, ``blender -b``) o con la vista previa del balance solo (sin perímetros que dibujar), activarla no cambia ninguna vista ni da error."""
        views_ui = _module("bl.ui.views")
        view = self.fake_view()
        with self.patched(self.dumps()), mock.patch.object(views_ui, "target_view3d", return_value=None), mock.patch.object(views_ui, "frame_box") as frame:
            self.dump.enable(self.ask())
            self.pump()
            self.dump.disable()
        frame.assert_not_called()
        with self.patched(None, self.balance()), mock.patch.object(views_ui, "target_view3d", return_value=view), mock.patch.object(views_ui, "frame_box") as frame:
            self.dump.enable(self.ask(with_balance=True, jobs=False))
            self.pump()
            self.dump.disable()
        frame.assert_not_called()

    def test_f2_it_takes_the_place_of_the_other_previews_and_asks_for_a_project(self) -> None:
        """Comparte el resumen y la esquina de la leyenda con las demás vistas previas: activarla quita la de diseño, la de una entidad y la del plan; sin proyecto abierto es un error del programa."""
        dump = self.dump
        with self.patched(self.dumps()):
            with mock.patch.object(self.ps, "current", return_value=None), self.assertRaises(RuntimeError):
                dump.enable(self.ask())
            with mock.patch.object(self.entity, "disable") as entity_off, mock.patch.object(self.design_draw, "disable") as design_off, mock.patch.object(self.plan, "disable") as plan_off:
                dump.enable(self.ask())
        for off in (entity_off, design_off, plan_off):
            off.assert_called_once_with()

    def test_f3_a_failure_while_building_says_so_and_removes_it(self) -> None:
        """UI-09, UI-11: si falla un paso (la versión ya no está…) avisa con el motivo y la quita; nunca una traza por fotograma."""
        dump = self.dump

        def broken(*_args: Any, **_kwargs: Any) -> Any:
            raise OSError("el disco se ha ido")
            yield  # noqa: B901
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(self.ps, "current", return_value=SimpleNamespace(origin=ORIGIN)))
            stack.enter_context(mock.patch.object(self.scene_versions, "active", return_value=VERSION))
            stack.enter_context(mock.patch.object(self.dp, "dumps_preview_steps", side_effect=broken))
            stack.enter_context(mock.patch.object(self.constraints, "ground_steps", side_effect=_no_ground))
            told = stack.enter_context(mock.patch.object(self.ps, "notify"))
            dump.enable(self.ask())
            self.pump()
        self.assertFalse(dump.enabled())
        self.assertTrue(told.called)
        self.assertIn("la vista previa de los destinos", told.call_args.args[0].lower())

    def test_f4_without_the_version_it_only_says_so(self) -> None:
        """UI-13: sin versión activa no dibuja nada y lo dice (la leyenda y el aviso del resumen, en alerta)."""
        built = self.build(self.dumps(), ask=self.ask(version=None), version=None)
        self.assertEqual((built.lines.batches, built.lines.labels), ((), ()))
        self.assertEqual(self.legend(built), ["Vista previa de los destinos", "Sin versión activa: no hay nada que previsualizar"])
        self.assertEqual([alert for _text, alert in built.summary], [True])

    def test_z_disabling_geoblender_with_the_preview_on_leaves_nothing(self) -> None:
        """Principio 8: con la vista previa de los destinos activa, desactivar Geoblender quita los manejadores, los ganchos, el temporizador y los lotes (``bl.draw.unregister`` la quita aunque su módulo
        se importara al usarla)."""
        dump = self.dump
        self.assertEqual(self.draw.DUMP_MODULE, f"{self.draw.__name__}.dump")
        with self.patched(self.dumps(lost=(self.lost(),)), self.balance()):
            dump.enable(self.ask(with_balance=True))
            self.pump()
            self.assertTrue(dump.drawing())
            blender_ext.release()
        self.assertFalse(dump.enabled() or dump.drawing() or dump.building())
        self.assertIsNone(dump.built())
        self.assertEqual(blender_ext.fingerprint_diff(blender_ext.session_baseline(), blender_ext.state_fingerprint()), [])

    # --- (h) el coste ---------------------------------------------------------------------------------------

    def test_h_the_cost_of_preparing_the_batch_and_of_each_redraw(self) -> None:
        """RF-031-21, UI-10, UI-12 (M5): preparar el lote de 3 destinos con 3 zonas de 4.000 rayas cada una y 10 depresiones ≤ 1 s (mediana de 5; con ningún paso de más de 0,1 s) y cada redibujo
        (los nombres colocados sobre la pantalla, la leyenda y los lotes, con ``gpu`` sustituido: solo el Python de Geoblender; la GPU de verdad es del H3) ≤ 5 ms (mediana y percentil 95); las cifras
        se anotan en la salida."""
        lost = tuple(replace(self.lost(number, hatch=1), zone=f"z{number}", hatch=np.array([(self.absolute(0.0, 0.5 * row), self.absolute(60.0, 0.5 * row)) for row in range(4_000)], dtype=np.float64))
                     for number in range(3))
        found = self.dumps(count=3, lost=lost, depressions=tuple(self.depression() for _ in range(10)), calculated=True)
        walls, longest, built = [], [], None
        for _ in range(6):  # la primera, en frío, no cuenta para la mediana
            started, worst, ticks = time.perf_counter(), 0.0, 0
            with self.patched(found, self.balance()):
                work = self.dump.build_steps(self.request(self.ask(with_balance=True)))
                while True:
                    mark = time.perf_counter()
                    try:
                        next(work)
                        ticks += 1
                    except StopIteration as done:
                        built = done.value
                        break
                    worst = max(worst, time.perf_counter() - mark)
            walls.append(time.perf_counter() - started + 0.005 * ticks)
            longest.append(worst)
        cold, walls, longest = walls[0], walls[1:], longest[1:]
        wall = statistics.median(walls)
        segments = sum(batch.segments for batch in built.lines.batches)
        self.assertGreaterEqual(segments, 12_000)
        print(f"\nRNF-031 (vista previa de los destinos): preparar el lote de 3 destinos con 12.000 rayas y 10 depresiones ({len(built.lines.batches)} lotes, {segments} segmentos, "
              f"{len(built.lines.labels)} nombres): mediana de 5 {wall:.3f} s (la peor {max(walls):.3f} s; en frío {cold:.3f} s); el paso más largo {max(longest) * 1000:.3f} ms frente a 1 s y 100 ms")
        self.assertLessEqual(wall, BUILD_BUDGET_S)
        self.assertLessEqual(max(longest), 0.1)
        from mathutils import Matrix

        gpu = mock.MagicMock()
        gpu.state.depth_test_get.return_value = "NONE"
        half = 900.0
        sx, sy = 1.0 / half, REGION[0] / (REGION[1] * half)
        matrix = np.array([[sx, 0.0, 0.0, -500.0 * sx], [0.0, sy, 0.0, -400.0 * sy], [0.0, 0.0, -0.001, 0.0], [0.0, 0.0, 0.0, 1.0]])
        view = {"view_matrix": Matrix.Identity(4), "projection_matrix": Matrix.Identity(4), "perspective": True, "view_distance": 100.0, "viewport_size": REGION, "pixel_size": 1.0}
        redraws, items = [], []
        with mock.patch.object(self.constraints, "gpu", gpu), mock.patch.object(self.constraints, "batch_for_shader") as lots:
            for index in range(120):
                started = time.perf_counter()
                drawn = self.constraints.draw_lines(built.lines, **view)
                fitted = replace(built, lines=replace(built.lines, legend=self.dump.fit_legend(built.lines.legend, REGION, 1.0)))
                items = self.design_draw.screen_items(fitted, matrix, REGION, measure=lambda text: 8.0 * len(text), scale=1.0)
                if index >= 20:
                    redraws.append(time.perf_counter() - started)
            self.assertEqual((drawn, lots.call_count), (len(built.lines.batches),) * 2)
        percentile = sorted(redraws)[int(0.95 * len(redraws))]
        print(f"RNF-031 (vista previa de los destinos): cada redibujo ({len(built.lines.batches)} lotes, {len(items)} elementos en pantalla; región de 1.920 × 1.001 px): mediana "
              f"{statistics.median(redraws) * 1000:.3f} ms, p95 {percentile * 1000:.3f} ms, la peor {max(redraws) * 1000:.3f} ms frente a 5 ms")
        self.assertGreaterEqual(len(items), 5, "el redibujo no coloca ningún elemento en pantalla: no mide nada")
        self.assertLessEqual(statistics.median(redraws), REDRAW_BUDGET_S)
        self.assertLessEqual(percentile, REDRAW_BUDGET_S)


if __name__ == "__main__":
    unittest.main()
