# SPDX-License-Identifier: GPL-3.0-or-later
"""El destino del estéril en la escena y su ficha de la barra N, sin proyecto (spec 031, T26; HU-031-1, HU-031-2; RF-031-07, RF-031-08, RF-031-14, RF-031-18, RF-031-19, RF-031-20; RF-015-25; UI-08,
UI-09, UI-13, UI-25, UI-31, UI-36; plan 031 §5.5).

Un destino es una **entidad de diseño** (``des.dump``, ``DMP-001``): su objeto en la vista es el de las demás (``DESIGN_ENTITY``, ``bl.scene.entity_views``: el cargador de ``des_epr_``), con **su
color** y su tipo en el catálogo del aspecto, y su ficha de la barra N «Entidad» y «Elemento activo» lleva, además de lo de cualquier entidad (estado con su causa, parámetros con su insignia, cadena,
lo que se apoya, cifras), **lo propio del destino** (``bl.ui.dump_card``), leído de lo guardado (``design.dump_card`` y ``reserves.balance_card``). Lo de con proyecto (un destino real, su balance,
«obsoleto» de verdad y la hipótesis) es del H2 (``tests/blender/milestone_dump_h2.py``, prueba ``r``); aquí, en el «verde», con lo que lee el dominio puesto a mano:

- RF-031-20 (a): el objeto de un destino tiene su color en la vista (no el gris de «otro»), distinto del de cada tipo de entidad, y el catálogo del aspecto lo conoce.
- RF-031-01, RF-031-19 (b): la ficha enseña tipo, **prioridad («1 se rellena primero»)**, cierre, cifras **con su tipo (CALCULADO)** y marcas (ADOPTADO/HIPÓTESIS, «sin confirmar»), en español y en inglés,
  con un formato por magnitud y sin llaves ni claves internas (UI-08).
- RF-031-18 (c): un relleno de hueco da su capacidad **por periodo** y dice que **la capacidad de un hueco cuenta al final del periodo**.
- RF-031-07, RF-031-08 (d): lo que las restricciones quitan, las depresiones creadas **y su causa** (una zona rodeada de relleno), y que no se añade ningún desagüe.
- RF-031-08, RF-031-24 (e): **los hallazgos con su «Ir a»** (cada uno en su lugar y en alerta), el que no tiene lugar sin botón, la lista larga cortada, sin hallazgos lo dice.
- RF-031-13, RF-031-14, UI-25 (f): el sitio del destino en el balance: lo colocado y lo libre, el déficit o que cabe y el K máximo, **«obsoleto» con su causa** y **la hipótesis que cierra el balance** con
  su motivo; sin balance, lo dice con qué hacer (UI-13); sin informe, no inventa cifras.
- RF-015-25 (g): ``_type_lines`` reparte el tipo ``dump`` a su ficha y un destino sin calcular no tiene ninguna; el dibujo de la barra N pone el botón «Ir a» solo en las filas con lugar.
- Principio 8 (z): desactivar Geoblender deja Blender como estaba.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import re
import unittest
from types import ModuleType, SimpleNamespace
from unittest import mock

import bpy

from tests.support import blender_ext
from tests.support.fake_layout import FakeLayout


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{blender_ext.module_name()}.{name}")


NEW_MSGIDS = (
    "The project has no report of this dump", "Exterior waste dump", "Fill of a pit", "Type «{kind}» · priority {priority} (1 is filled first)", "Closing: at a volume of {volume} m³",
    "Closing: at the maximum capacity", "Volume {volume} m³ · area {area} m² · maximum height {height} m · benches: {benches}", "Capacity by period", "Period «{period}»: {capacity} m³",
    "Capacity {capacity} m³ · crown level {crown} m", "Capacity {capacity} m³", "The restrictions take {area} m² of the perimeter and {capacity} m³ of capacity",
    "No restriction takes anything from the perimeter", "The fill creates no closed depression", "The fill creates 1 closed depression of {volume} m³",
    "The fill creates {count} closed depressions of {volume} m³ in all",
    "The zones inside the perimeter that are not filled ({zones}) are surrounded by fill: that is the probable cause of the depressions. Geoblender adds no drain and does not correct the "
    "surface: check the profile, the support or the sinks",
    "No balance of this version includes this dump: «Earth balance…» lays out where the waste goes", "Earth balance «{name}»", "Out of date: {cause}",
    "In this balance: placed {placed} m³ of {capacity} m³ · free {free} m³", "The balance gives no deficit: a K is missing, and none is assumed",
    "Deficit of the balance: {deficit} m³ (the waste does not fit in the dumps)", "The waste fits in the dumps", "Maximum admissible K: {kmax} (with which it still fits)",
    "A hypothesis moved this balance (as recorded when it was recalculated):", "… and {more} more findings (the whole list is in the findings of the dump)", "At the maximum capacity", "At a volume")
"""Los textos que añade la ficha del destino (``messages.toml``)."""
WEST, NORTH = 700_000.0, 4_400_100.0
KEY = re.compile(r"\b(?:des|res|gis|core)\.[a-z_]+(?:\.[A-Za-z0-9_-]+)*\b")


class DumpCardTest(unittest.TestCase):
    """La extensión habilitada una vez; lo que lee el dominio, puesto a mano (sin proyecto)."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.panels = _module("bl.ui.des_panels")
        cls.dump_card_ui = _module("bl.ui.dump_card")
        cls.dump_card = _module("design.dump_card")
        cls.balance_card = _module("reserves.balance_card")
        cls.preview = _module("design.preview")
        cls.entities = _module("design.entities")
        cls.entity_views = _module("bl.scene.entity_views")
        cls.catalog = _module("core.appearance.catalog")
        cls.props = _module("bl.props.core")
        cls.i18n = _module("core.i18n")
        cls.constraint_panels = _module("bl.ui.constraint_panels")

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())

    # --- Lo que lee el dominio, puesto a mano --------------------------------------------------------

    def finding(self, code: str, at: tuple[float, float] | None, **values: object) -> object:
        area, volume = values.pop("area_m2", None), values.pop("volume_m3", None)  # los campos del hallazgo; ``value`` es también un marcador de su texto
        return self.dump_card.FindingFact(code, "", values.get("value"), None, area, volume, at, {"dump": "Escombrera B", **values})

    def facts(self, **changes: object) -> object:
        """Lo guardado de un destino exterior con una zona dentro del perímetro, una depresión y un tope sin declarar."""
        values: dict[str, object] = {
            "figures": {"volume_m3": 676125.8, "area_m2": 40000.0, "height_max_m": 31.5, "benches": 4.0, "capacity_m3": 700000.0, "crown_m": 1031.5, "lost_area_m2": 1744.0, "lost_m3": 5200.5,
                        "depressions": 1.0, "depression_m3": 27334.0},
            "capacities": (),
            "findings": (self.finding("des.dump_lost_zone", (WEST + 130.5, NORTH + 200.5), area_m2=1744.0, volume_m3=5200.5, value=1744.0, zone="Huerta", place="x", alone=9000.0,
                                      marginal=5200.5),
                         self.finding("des.dump_depression", (WEST + 150.0, NORTH + 210.0), area_m2=1600.0, volume_m3=27334.0, value=27334.0, area=1600.0, spill_level=1007.55, place="y"),
                         self.finding("des.dump_cap_unset", None, field="des.dump.dmp_002.max_area_m2")),
            "notices": ()}
        values.update(changes)
        return self.dump_card.DumpFacts(**values)

    def param(self, value: object, kind: str = "ADOPTADO", *, unconfirmed: bool = False) -> object:
        return SimpleNamespace(value=value, kind=kind, unconfirmed=unconfirmed)

    def stored(self, **changes: object) -> dict:
        found = {"kind": self.param("exterior"), "priority": self.param(2), "closing": self.param("capacity")}
        found.update(changes)
        return found

    def balance(self, **changes: object) -> object:
        values: dict[str, object] = {"code": "plan_a", "name": "Plan A", "operation_uid": "op", "stale_cause": "", "priority": 2, "capacity_m3": 700000.0, "placed_m3": 650000.5, "free_m3": 49999.5,
                                     "deficit_m3": 0.0, "k_max": 1.19, "hypotheses": ()}
        values.update(changes)
        return self.balance_card.DumpBalance(**values)

    def dump_lines(self, language: str, facts: object | None, *, balances: tuple = (), stored: dict | None = None, version: object | None = None, name: str = "Escombrera B") -> list:
        """Las líneas de la barra N de un destino con ``facts`` y ``balances`` puestos a mano."""
        self.i18n.set_language(language)
        entry = SimpleNamespace(operation_uid="op", record=SimpleNamespace(state="current", code="DMP-002", name=name, kind="dump"))
        version = SimpleNamespace(uid="v1", code="V01") if version is None else version
        with (mock.patch.object(self.dump_card, "read_dump_facts", return_value=facts), mock.patch.object(self.balance_card, "read_dump_balances", return_value=balances),
              mock.patch.object(self.balance_card, "dump_period_names", return_value={})):  # sin plan del balance, cada periodo por su código (T51)
            return self.dump_card_ui.dump_card_lines(None, None, version, entry, self.stored() if stored is None else stored)

    def texts(self, lines: list) -> list[str]:
        return [line.text for line in lines]

    def n(self, value: float, decimals: int) -> str:
        return self.i18n.format_number(value, decimals)

    # --- a: la escena ------------------------------------------------------------------------------

    def test_a_the_dump_has_its_own_color_and_its_type_is_in_the_appearance_catalog(self) -> None:
        """RF-031-20 (a): el objeto de un destino tiene su color en la vista (no el gris de «otro»), distinto del de cada tipo de entidad; el catálogo del aspecto lo conoce con el mismo color; y
        la descripción del tipo ``DESIGN_ENTITY`` nombra el destino del estéril y está traducida."""
        colors = self.entity_views.COLORS
        self.assertIn("dump", colors)
        self.assertNotEqual(colors["dump"], self.entity_views.OTHER_COLOR)
        self.assertEqual(len({tuple(value) for value in colors.values()}), len(colors), "cada tipo de entidad, su color")
        self.assertIn("dump", self.catalog.ENTITY_SUBKINDS)
        self.assertEqual(self.catalog.defaults_for("DESIGN_ENTITY", "dump").get("color"), self.catalog.ENTITY_SUBKINDS["dump"])
        self.assertNotEqual(self.catalog.ENTITY_SUBKINDS["dump"], self.catalog.ENTITY_SUBKINDS["other"])
        description = next(item[2] for item in self.props.OBJECT_KINDS if item[0] == "DESIGN_ENTITY")
        self.assertIn("waste dump", description)
        self.assertEqual(self.i18n.untranslated([description]), [])
        self.assertEqual(self.i18n.untranslated(list(NEW_MSGIDS)), [], "todos los textos de la ficha del destino están traducidos")
        self.i18n.set_language("es")  # UI-08: las listas cerradas de sus parámetros se enseñan con su nombre, no con la clave del programa
        self.assertEqual([self.panels._choice_label(param, value) for param, value in (("closing", "capacity"), ("closing", "volume"), ("kind", "exterior"), ("kind", "hole"))],
                         ["A la capacidad máxima", "A un volumen", "Escombrera exterior", "Relleno de hueco"])

    # --- b: la identidad, el cierre y las cifras ------------------------------------------------------

    def test_b_the_card_says_the_type_priority_closing_and_figures_in_both_languages(self) -> None:
        """RF-031-01, RF-031-19, UI-03, UI-07 (b): tipo, **prioridad con «1 se rellena primero»**, cierre y las cifras CALCULADO (volumen, área, altura máxima, bancos y capacidad con la cota de
        coronación), cada magnitud con su formato y su unidad; los parámetros llevan su insignia y «sin confirmar»; en español y en inglés, sin llaves sin sustituir."""
        spanish = self.texts(self.dump_lines("es", self.facts(), stored=self.stored(priority=self.param(2, "HIPÓTESIS", unconfirmed=True))))
        self.assertEqual(spanish[0], "Destino del estéril")
        self.assertEqual(spanish[1], "Tipo «Escombrera exterior» · prioridad 2 (1 se rellena primero) [HIP] sin confirmar")
        self.assertEqual(spanish[2], "Cierre: a la capacidad máxima [ADO]")
        self.assertEqual(spanish[3], f"Volumen {self.n(676125.8, 0)} m³ · área {self.n(40000.0, 0)} m² · altura máxima {self.n(31.5, 2)} m · bancos: 4 [CAL]")
        self.assertEqual(spanish[4], f"Capacidad {self.n(700000.0, 0)} m³ · cota de coronación {self.n(1031.5, 2)} m [CAL]")
        closing = self.texts(self.dump_lines("es", self.facts(), stored=self.stored(closing=self.param("volume"), target_volume_m3=self.param(650000.0))))
        self.assertEqual(closing[2], f"Cierre: a un volumen de {self.n(650000.0, 0)} m³ [ADO]")
        english = self.texts(self.dump_lines("en", self.facts()))
        self.assertEqual(english[1], "Type «Exterior waste dump» · priority 2 (1 is filled first) [ADO]")
        self.assertEqual(english[2], "Closing: at the maximum capacity [ADO]")
        self.assertEqual(english[3], "Volume 676,125.8 m³ · area 40,000 m² · maximum height 31.50 m · benches: 4 [CAL]".replace("676,125.8", self.n(676125.8, 0)))
        for shown in (*spanish, *english):
            self.assertNotIn("{", shown)

    def test_b_b_without_a_report_it_says_so_and_invents_nothing(self) -> None:
        """RF-015-25 (b): sin informe en el proyecto lo dice y no inventa cifras; una figura que falta se enseña como «no enseñada», no como 0."""
        missing = self.dump_lines("es", None)
        self.assertEqual(self.texts(missing), ["Destino del estéril", "El proyecto no tiene el informe de este destino"])
        self.assertEqual(missing[-1].kind, self.panels.ROW_NONE)
        bare = self.texts(self.dump_lines("es", self.facts(figures={}, findings=())))
        self.assertTrue(any(text.startswith("Volumen ") and "0 m³" not in text.split("·")[0] for text in bare), bare)

    # --- c: un relleno de hueco ----------------------------------------------------------------------

    def test_c_a_hole_gives_its_capacity_by_period_and_says_it_counts_at_the_end(self) -> None:
        """RF-031-18 (c): un relleno de hueco da **la capacidad de cada periodo** (cero antes de excavar) y dice que la capacidad de un hueco cuenta al final del periodo, **una vez**, también cuando el
        cálculo ya guardó la nota."""
        figures = {key: value for key, value in self.facts().figures.items() if key not in ("capacity_m3", "crown_m")}
        end = self.preview.Notice("des.dump_hole_capacity_end", {"dump": "Relleno"})
        for notices in ((), (end,)):
            with self.subTest(stored_note=bool(notices)):
                lines = self.dump_lines("es", self.facts(figures=figures, capacities=(("feb", 0.0), ("ene", 82000.0)), notices=notices, findings=()), stored=self.stored(kind=self.param("hole")),
                                        name="Relleno")
                text = self.texts(lines)
                self.assertIn("Capacidad por periodo", text)
                self.assertIn("Periodo «feb»: 0 m³ [CAL]", text)
                self.assertIn(f"Periodo «ene»: {self.n(82000.0, 0)} m³ [CAL]", text)
                self.assertEqual([line for line in text if "cuenta al final del periodo" in line],
                                 ["La capacidad de «Relleno» cuenta al final del periodo: solo la del hueco ya excavado hasta él, donde la excavación no sigue."])
                self.assertIn("Tipo «Relleno de hueco» · prioridad 2 (1 se rellena primero) [ADO]", text)
        self.assertIn("The capacity of «Relleno» counts at the end of the period: only that of the pit already excavated up to it, where the excavation does not go on.",
                      self.texts(self.dump_lines("en", self.facts(figures=figures, capacities=(("feb", 0.0),), findings=()), stored=self.stored(kind=self.param("hole")), name="Relleno")))

    # --- d: restricciones y depresiones ----------------------------------------------------------------

    def test_d_the_restrictions_and_the_depressions_come_with_their_cause(self) -> None:
        """RF-031-07, RF-031-08 (d): lo que las restricciones quitan al perímetro y a la capacidad; las depresiones creadas, en alerta, **con su causa** cuando hay una zona rodeada de relleno
        (y que no se añade ningún desagüe); sin depresiones ni zonas, lo dice; una sola depresión en singular."""
        lines = self.dump_lines("es", self.facts())
        text = self.texts(lines)
        self.assertIn(f"Las restricciones le quitan {self.n(1744.0, 0)} m² de perímetro y {self.n(5200.5, 0)} m³ de capacidad [CAL]", text)
        depression = next(line for line in lines if line.text.startswith("El relleno crea 1 depresión cerrada"))
        self.assertEqual((depression.text, depression.alert), (f"El relleno crea 1 depresión cerrada de {self.n(27334.0, 0)} m³ [CAL]", True))
        cause = next(line for line in lines if "causa probable" in line.text)
        self.assertTrue(cause.alert)
        self.assertIn("«Huerta»", cause.text)
        self.assertIn("no añade ningún desagüe ni corrige la superficie", cause.text)
        two = self.texts(self.dump_lines("es", self.facts(figures={**self.facts().figures, "depressions": 2.0, "depression_m3": 30000.0})))
        self.assertIn(f"El relleno crea 2 depresiones cerradas, {self.n(30000.0, 0)} m³ en total [CAL]", two)
        clean_figures = {key: value for key, value in self.facts().figures.items() if key not in ("lost_area_m2", "lost_m3")} | {"depressions": 0.0, "depression_m3": 0.0}
        clean = self.dump_lines("es", self.facts(figures=clean_figures, findings=()))
        self.assertIn("Ninguna restricción le quita nada del perímetro", self.texts(clean))
        self.assertIn("El relleno no crea ninguna depresión cerrada", self.texts(clean))
        self.assertFalse(any("causa probable" in line.text for line in clean))
        only_zone = self.texts(self.dump_lines("es", self.facts(findings=(self.facts().findings[0],), figures={**self.facts().figures, "depressions": 0.0})))
        self.assertFalse(any("causa probable" in item for item in only_zone), "una zona sin depresión no tiene causa que decir")
        english = self.texts(self.dump_lines("en", self.facts()))
        self.assertTrue(any(item.startswith("The zones inside the perimeter that are not filled («Huerta»)") for item in english))

    # --- e: los hallazgos ---------------------------------------------------------------------------

    def test_e_findings_are_listed_in_alert_each_with_its_go_to(self) -> None:
        """RF-031-08, RF-031-07, UI-08 (e): la lista de hallazgos lleva su título con cuántos son, **cada uno en alerta y con su «Ir a»** (``ROW_PLACE``: el lugar y el radio de ``place_of``), el que
        no es de un sitio sin botón; un tope sin declarar dice el **nombre** de su parámetro, nunca su clave; sin hallazgos lo dice; una lista larga se corta a ``LIST_LIMIT``."""
        lines = self.dump_lines("es", self.facts())
        text = self.texts(lines)
        at = text.index("Hallazgos (3)")
        found = lines[at + 1:at + 4]
        self.assertEqual([line.kind for line in found], [self.panels.ROW_PLACE, self.panels.ROW_PLACE, self.panels.ROW_FIELD])
        self.assertTrue(all(line.alert for line in found))
        self.assertEqual(found[0].uid, ";".join(self.constraint_panels.place_of(WEST + 130.5, NORTH + 200.5, 1744.0)))
        self.assertEqual(found[1].uid, ";".join(self.constraint_panels.place_of(WEST + 150.0, NORTH + 210.0, 1600.0)))
        self.assertIn("«Huerta»", found[0].text)
        self.assertIn("depresión cerrada", found[1].text)
        self.assertIn("Tope del área que mueve el destino", found[2].text)
        for shown in text:
            self.assertIsNone(KEY.search(shown), f"una clave interna a la vista (UI-08): {shown}")
        clean = self.dump_lines("es", self.facts(findings=()))
        self.assertEqual([(line.kind, line.text) for line in clean if line.text.startswith(("Hallazgos", "Sin hallazgos"))],
                         [(self.panels.ROW_HEADING, "Hallazgos (0)"), (self.panels.ROW_NONE, "Sin hallazgos: todo lo medido está dentro de sus límites")])
        limit = self.panels.LIST_LIMIT
        many = self.dump_lines("es", self.facts(findings=tuple(self.finding("des.dump_depression", (WEST + number, NORTH), area_m2=10.0, volume_m3=1.0, value=1.0, area=10.0, spill_level=1.0, place="z")
                                                               for number in range(limit + 5))))
        self.assertEqual(len([line for line in many if line.kind == self.panels.ROW_PLACE]), limit)
        self.assertIn("… y 5 hallazgos más (la lista entera está en los hallazgos del destino)", self.texts(many))

    # --- f: el balance --------------------------------------------------------------------------------

    def test_f_the_place_in_the_balance_with_its_state_and_the_hypothesis(self) -> None:
        """RF-031-13, RF-031-14, UI-25, UI-13 (f): por balance, su nombre, lo colocado y lo libre, que el estéril cabe y el K máximo con el que todavía cabe (o el déficit, en alerta); **«obsoleto» con su
        causa** en alerta y **la hipótesis que cerró el balance** con su motivo; sin un balance que lo incluya, lo dice con qué hacer; sin K, no supone ninguno."""
        text = self.texts(self.dump_lines("es", self.facts(), balances=(self.balance(),)))
        at = text.index("Balance de tierras «Plan A»")
        self.assertEqual(text[at + 1], "Al día")
        self.assertEqual(text[at + 2], f"En este balance: colocado {self.n(650000.5, 0)} m³ de {self.n(700000.0, 0)} m³ · libre {self.n(49999.5, 0)} m³ [CAL]")
        self.assertEqual(text[at + 3], "El estéril cabe en los destinos [CAL]")
        self.assertEqual(text[at + 4], f"K máximo admisible: {self.n(1.19, 2)} (con el que todavía cabe) [CAL]")
        stale = self.dump_lines("es", self.facts(), balances=(self.balance(stale_cause="el K de «Estéril 1» cambió"),))
        line = next(item for item in stale if item.text.startswith("Obsoleto:"))
        self.assertEqual((line.text, line.alert), ("Obsoleto: el K de «Estéril 1» cambió", True))
        short = self.dump_lines("es", self.facts(), balances=(self.balance(deficit_m3=12000.5, hypotheses=("Una hipótesis está cerrando el balance: K pasó de 1,35 a 1,2.", "Motivo del cambio de «K»: ensayo (ADOPTADO, Samuel)."),),))
        deficit = next(item for item in short if item.text.startswith("Déficit del balance"))
        self.assertEqual((deficit.text, deficit.alert), (f"Déficit del balance: {self.n(12000.5, 0)} m³ (el estéril no cabe en los destinos) [CAL]", True))
        shown = self.texts(short)
        at = shown.index("Una hipótesis movió este balance (según consta al recalcularlo):")
        self.assertEqual(shown[at + 1:at + 3], ["Una hipótesis está cerrando el balance: K pasó de 1,35 a 1,2.", "Motivo del cambio de «K»: ensayo (ADOPTADO, Samuel)."])
        self.assertTrue(all(item.alert for item in short[at:at + 3]))
        nok = self.texts(self.dump_lines("es", self.facts(), balances=(self.balance(deficit_m3=None, k_max=None),)))
        self.assertIn("El balance no da déficit: falta algún K y no se supone ninguno", nok)
        self.assertFalse(any("K máximo admisible" in item for item in nok))
        none = self.dump_lines("es", self.facts())
        self.assertEqual([(item.kind, item.text) for item in none if item.text.startswith("Ningún balance")],
                         [(self.panels.ROW_NONE, "Ningún balance de esta versión incluye este destino: «Balance de tierras…» reparte adónde va el estéril")])
        english = self.texts(self.dump_lines("en", self.facts(), balances=(self.balance(stale_cause="a K changed"),)))
        self.assertIn("Earth balance «Plan A»", english)
        self.assertIn("Out of date: a K changed", english)
        self.assertIn("Maximum admissible K: 1.19 (with which it still fits) [CAL]", english)

    # --- g: el reparto por tipo y el dibujo -------------------------------------------------------------

    def test_g_the_type_lines_dispatch_a_dump_and_an_uncalculated_one_has_none(self) -> None:
        """RF-015-25 (g): ``_type_lines`` reparte un destino a su ficha y uno sin calcular (sin operación) no tiene ninguna; su estado con su causa es el de cualquier entidad."""
        self.i18n.set_language("es")
        entry = SimpleNamespace(operation_uid="op", record=SimpleNamespace(state="current", code="DMP-002", name="Escombrera B", kind="dump"))
        with (mock.patch.object(self.dump_card, "read_dump_facts", return_value=self.facts()), mock.patch.object(self.balance_card, "read_dump_balances", return_value=())):
            lines = self.panels._type_lines(None, None, SimpleNamespace(uid="v1", code="V01"), entry, self.stored())
        self.assertEqual(lines[0].text, "Destino del estéril")
        fresh = SimpleNamespace(operation_uid=None, record=SimpleNamespace(state="uncalculated", code="DMP-003", name="Otra", kind="dump"))
        self.assertEqual(self.panels._type_lines(None, None, SimpleNamespace(uid="v1"), fresh, {}), [])
        stale = SimpleNamespace(record=SimpleNamespace(state="stale", code="DMP-002"))
        with mock.patch.object(self.entities, "stale_reason", return_value="El perímetro de «Escombrera B» cambió"):
            line = self.panels._entity_state_line(None, None, SimpleNamespace(uid="v1"), stale)
        self.assertEqual((line.text, line.alert), ("El perímetro de «Escombrera B» cambió", True))

    def test_g_b_each_finding_with_a_place_draws_its_go_to_button(self) -> None:
        """RF-031-08 (g): en la barra N cada fila de hallazgo con lugar dibuja su texto y **su botón «Ir a»** (``geoblender.core_go_to_place``) con la ``x``, la ``y`` y el radio de su lugar; el
        hallazgo sin lugar y las cifras no lo dibujan; los hallazgos, en alerta."""
        lines = self.dump_lines("es", self.facts())
        shown = SimpleNamespace(item_uid="u1", item_found=True, item_title="Destino «Escombrera B» (DMP-002)",
                                item=[SimpleNamespace(kind=line.kind, name=line.text, alert=line.alert, uid=line.uid) for line in lines])
        layout = FakeLayout()
        self.assertTrue(self.panels._draw_item(layout, shown, "u1", 400.0))
        buttons = layout.of_kind("operator")
        with_place = [line for line in lines if line.kind == self.panels.ROW_PLACE]
        self.assertEqual(len(with_place), 2)
        self.assertEqual({button.target for button in buttons}, {self.constraint_panels.GO_TO_PLACE})
        self.assertEqual([(button.properties.x, button.properties.y, button.properties.radius) for button in buttons], [tuple(line.uid.split(";")) for line in with_place])
        self.assertTrue(any(item.alert and "depresión cerrada" in item.text for item in layout.of_kind("label")))

    # --- z: el registro ---------------------------------------------------------------------------------

    def test_z_disabling_geoblender_leaves_blender_as_it_was(self) -> None:
        """Principio 8 (``geoblender/AGENTS.md``, Registro): con la ficha del destino, desactivar Geoblender deja la huella entera de Blender como la del principio de la sesión."""
        self.addCleanup(blender_ext.enable)
        blender_ext.disable()
        self.assertEqual(blender_ext.fingerprint_diff(blender_ext.session_baseline(), blender_ext.state_fingerprint()), [])


if __name__ == "__main__":
    unittest.main()
