# SPDX-License-Identifier: GPL-3.0-or-later
"""Las listas de superficies del perfil y de la serie sobre el proyecto del H1 (spec 028, T33; HU-028-1 y 2; RF-028-02, RF-028-23; UI-03,
UI-04, UI-06/08, UI-21, UI-28).

El proyecto del recorrido en pantalla del H1 (``tests.support.profile_h1_project``: el terreno llano y otros diez MDT del proyecto, la corta de
la 018 en V01 con la máscara de sus restricciones y dos avances de la 022) se construye con **la otra copia** del paquete, la de las pruebas
sin Blender, y lo abre la extensión, con V01 activa. En ``blender -b`` se sustituyen solo la disposición «Diseño y perfil» y su segunda área;
lo demás es de verdad. Es lo que el H1 vio mal en pantalla (T13, hallazgo 1):

- ninguna clave interna (``gis_dtm_…``, ``des_psf_…``, ``res_mdt_…``) ni la máscara (``gis_msk``) en las listas de «Perfil de superficies» y de
  «Serie de perfiles…»;
- marcadas de partida solo las de V01 (la corta y los MDT de los dos avances) y el terreno del que parten, no las 15;
- ninguna etiqueta ni casilla cortada (``label_px`` ≤ el ancho del diálogo) a 1,0, 1,25 y 1,5556, en español y en inglés;
- (T35) «Serie de perfiles…» como se abre (el eje en L de la capa, paso de 20 m, semianchos de 25 m) y con el longitudinal, **con el aviso
  de los cruces**, cabe entera a 1,0, 1,25 y 1,5556, dibujada a cada escala (medía 670 px con el aviso en tres líneas).
- (T40) la misma serie con el nombre de una ya guardada (el aviso de sustituir y su casilla) cabe también a las tres escalas, en español y
  en inglés (medía 710 px: 1.104 a 1,5556).

Tarda unos segundos (construir el proyecto): paso «hito». Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, ClassVar
from unittest import mock

import bpy

from tests.blender.test_ui_dialogs import _defaults
from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support.blender_ext import module_name
from tests.support.fake_layout import FakeLayout, operator_self
from tests.support.trees import remove_tree

DRAW, SERIES = "geoblender.gis_draw_profile", "geoblender.gis_create_profile_series"
INTERNAL = ("gis_", "des_", "res_")
MASK = "gis_msk"
PROPOSED = {"Corta llano", "Corta del perfil", "MDT de «A1» de «Avance hacia la corta»", "MDT de «A2» de «Avance hacia la corta»"}
"""Lo marcado de partida con V01 activa: el terreno del que parten la corta y los avances, la corta y los MDT de los dos avances."""


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class FakeRows(list):
    def add(self) -> SimpleNamespace:
        row = SimpleNamespace(name="", label="", detail="", use=False)
        self.append(row)
        return row

    def clear(self) -> None:
        del self[:]


class ProfileListsH1Test(unittest.TestCase):
    """La extensión habilitada y el proyecto del H1 abierto por ella, con V01 activa, para toda la clase."""

    built: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        from tests.support import profile_h1_project as h1  # la otra copia del paquete: solo para construirlo

        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        folder = Path(tempfile.mkdtemp(prefix="gb-t33-"))
        cls.addClassCleanup(remove_tree, folder)
        cls.built = h1.build(folder)
        cls.ps = _module("bl.scene.project_session")
        cls.session = _module("bl.ops.core_provenance")
        cls.tool = _module("bl.ops.gis_profile")
        cls.commands = _module("bl.ui.commands")
        cls.labels = _module("bl.ui.labels")
        cls.i18n = _module("core.i18n")
        cls.project = _module("core.project.open").open_project(cls.built.root, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        with cls.project.read() as conn:
            cls.v1 = _module("core.versions.read").version(conn, cls.built.versions[0])
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        _module("bl.scene.versions").set_active(bpy.context, cls.project, cls.v1.uid, remember=False)

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.reports: list[tuple[str, str]] = []
        self.context = SimpleNamespace(scene=bpy.context.scene, workspace=None, window=None, window_manager=SimpleNamespace(
            modal_handler_add=lambda op: None, invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"}))
        for patcher in (mock.patch.object(self.tool, "open_layout", return_value=("Geoblender · Diseño y perfil", "Principal")),
                        mock.patch.object(self.tool, "elevation_area", return_value=None), mock.patch.object(self.tool, "restore_layout")):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.tool.close_all)

    def opened(self, idname: str) -> Any:
        """La orden ``idname`` con su diálogo abierto (``invoke``) y su lista llena."""
        cls = self.commands.registered_class(idname)
        fake = operator_self(cls, **{**_defaults(cls), "report": lambda kind, text: self.reports.append((next(iter(kind)), text)),
                                     "bl_idname": cls.bl_idname, "surfaces": FakeRows()})
        self.assertEqual(fake._cls.invoke(fake, self.context, None), {"RUNNING_MODAL"}, self.reports)
        return fake

    def drawn(self, fake: Any) -> FakeLayout:
        fake.layout = FakeLayout()
        fake._cls.draw(fake, self.context)
        return fake.layout

    def test_a_names_for_people_no_mask_and_the_version_and_terrain_proposed(self) -> None:
        """RF-028-02, UI-04, UI-06/08: las dos listas, con los 14 nombres para una persona (sin la máscara ni ninguna clave interna, también en
        lo dibujado) y marcadas solo las de V01 y el terreno."""
        for idname in (DRAW, SERIES):
            with self.subTest(orden=idname):
                fake = self.opened(idname)
                labels = [row.label for row in fake.surfaces]
                self.assertEqual(len(labels), 14, labels)
                self.assertFalse([label for label in labels if label.startswith(INTERNAL) or MASK in label], labels)
                self.assertEqual(len(set(labels)), len(labels))
                self.assertEqual({row.label for row in fake.surfaces if row.use}, PROPOSED)
                texts = self.drawn(fake).texts()
                self.assertFalse([text for text in texts if text.startswith(INTERNAL) or MASK in text], texts)

    def test_b_nothing_is_cut_at_any_scale_in_spanish_or_english(self) -> None:
        """UI-01, UI-21, UI-28: las etiquetas y las casillas de las dos listas caben (``label_px`` ≤ el ancho del diálogo) a 1,0, 1,25 y 1,5556,
        en español y en inglés, también con «Otras superficies» desplegada; con ella plegada (como se abren), los diálogos caben en 1920 × 1001
        (la serie, con semianchos que no se cortan: el aviso de los cruces lo mide ``test_gis_profile_menus``)."""
        width = self.labels.dialog_width(self.tool.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            fakes = {idname: self.opened(idname) for idname in (DRAW, SERIES)}
            fakes[SERIES].left_m = fakes[SERIES].right_m = "10"
            for idname, fake in fakes.items():
                layout = self.drawn(fake)
                self.assertEqual(dh.misfits(dh.height(layout), self.tool.DIALOG_WIDTH), [], f"{idname}: {dh.height(layout)} px")
                self.assertIn("Otras superficies (10)" if language == "es" else "Other surfaces (10)", layout.texts())
                fake.show_other_surfaces = True
            for scale in dh.SCALES:
                with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    layouts = {idname: self.drawn(fake) for idname, fake in fakes.items()}
                for idname, layout in layouts.items():
                    for item in layout.items:
                        checkbox = item.kind == "prop" and item.target == "use"
                        if (item.kind != "label" and not checkbox) or not item.text:
                            continue
                        with self.subTest(idioma=language, escala=scale, orden=idname, texto=item.text[:50]):
                            self.assertLessEqual(self.labels.label_px(item.text, icon=checkbox or item.icon != "NONE", scale=scale), width)
                    self.assertEqual(len([item for item in layout.items if item.kind == "prop" and item.target == "use"]), 14, idname)


    def test_c_the_series_with_its_crossings_fits_at_every_scale(self) -> None:
        """UI-01, UI-28 (T35; añadido por la sesión principal): la serie del H1 como se abre (el eje en L, cada 20 m, semianchos de 25 m) y con
        el longitudinal avisa de los cruces en una línea (plegable, con el detalle dentro) y cabe en 1920 × 1001 dibujada a 1,0, 1,25 y 1,5556,
        en español y en inglés; el aviso, entero."""
        width = self.labels.dialog_width(self.tool.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            fake = self.opened(SERIES)
            fake.longitudinal = True
            for scale in dh.SCALES:
                with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    layout = self.drawn(fake)
                warning = [item for item in layout.items if item.target == "show_crossings"]
                height = dh.height(layout)
                with self.subTest(idioma=language, escala=scale):
                    self.assertEqual(len(warning), 1, layout.texts())
                    self.assertTrue(warning[0].alert)
                    self.assertLessEqual(self.labels.label_px(warning[0].text, icon=True, scale=scale), width)
                    self.assertTrue(dh.fit(height, self.tool.DIALOG_WIDTH, scale).fits, f"{height} px × {scale}")
                print(f"[MEDIDA] serie del H1 con el aviso de los cruces, {language} a {scale}: {height} px ({height * scale:.0f} px en pantalla)")

    def test_d_the_series_with_a_saved_name_fits_at_every_scale(self) -> None:
        """UI-01, UI-02, UI-15, UI-28 (T40; sale de la verificación única): la serie del H1 de la prueba (c) con el nombre de una serie ya
        guardada en V01 (el aviso de lo que se pierde y la casilla de sustituir, de la T35) medía 710 px y no cabía a 1,5556. Sin marcar y
        marcada la casilla, cabe en 1920 × 1001 dibujada a 1,0, 1,25 y 1,5556, en español y en inglés; lo que se pierde sigue a la vista, en
        rojo, la casilla aparte y sin marcar de partida, y ninguna etiqueta ni casilla se corta (``label_px``)."""
        width = self.labels.dialog_width(self.tool.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            fake = self.opened(SERIES)
            fake.longitudinal = True
            saved = SimpleNamespace(name=fake.series_name, kind="series", version_uid=self.v1.uid, version_code="V01",
                                    sections=tuple((index, f"P-0+{index * 20:03d}") for index in range(6)))
            with mock.patch.object(self.tool._CHOICES, "saved", (saved,)):
                for replace in (False, True):
                    fake.replace = replace
                    for scale in dh.SCALES:
                        with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                            layout = self.drawn(fake)
                        height = dh.height(layout)
                        texts = " ".join(layout.texts())
                        with self.subTest(idioma=language, sustituir=replace, escala=scale):
                            boxes = [item for item in layout.items if item.target == "replace"]
                            self.assertEqual(len(boxes), 1, layout.texts())
                            self.assertIn("6 perfiles" if language == "es" else "6 profiles", texts)
                            self.assertTrue([item for item in layout.items if item.alert and item.kind == "label"], layout.texts())
                            self.assertTrue(dh.fit(height, self.tool.DIALOG_WIDTH, scale).fits, f"{height} px × {scale}")
                            for item in layout.items:
                                checkbox = item.kind == "prop" and item.target in ("use", "replace")
                                if (item.kind != "label" and not checkbox) or not item.text:
                                    continue
                                self.assertLessEqual(self.labels.label_px(item.text, icon=checkbox or item.icon != "NONE", scale=scale), width,
                                                     item.text)
                        print(f"[MEDIDA] serie del H1 con un nombre guardado (sustituir: {replace}), {language} a {scale}: {height} px "
                              f"({height * scale:.0f} px en pantalla)")


if __name__ == "__main__":
    unittest.main()
