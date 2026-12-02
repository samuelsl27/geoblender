# SPDX-License-Identifier: GPL-3.0-or-later
"""La causa de obsolescencia con nombres de persona y sin códigos (spec 031, T41; hallazgo A-3 de la verificación; UI-08; RF-008-61).

La 008 dice por qué una operación está obsoleta («cambió Cierre del destino · dmp_002», «cambió «res_plan_period»»). Esa frase sale con **datos internos**: el código de una entidad dentro del rótulo de su
parámetro y el nombre de una tabla. ``reserves.cause_text`` la lee **sin cambiar lo que se guarda** (la causa del grafo es la misma) y la presenta con lo que la persona escribió:

- (a) **el rótulo de un parámetro de una entidad lleva su nombre** («Cierre del destino · Relleno oeste») y no su código; un código que no se conoce, o que solo se parece, queda como está;
- (b) **los datos del plan de avances y de la cubicación** salen por lo que son («periodos del plan de avances», «columna de materiales», «toneladas de la cubicación»…), en los dos idiomas, y nunca con
  la clave de una tabla (``res_…``); lo que no se reconoce queda tal cual;
- (c) **el nombre de la cubicación o del plan** sale del proyecto (los ajustes de la operación que escribió el dato), no del nombre de su tabla; sin él, el de siempre;
- (d) **los destinos de un balance** salen de los ajustes de su operación (``dumps``: código → nombre);
- (e) quien muestra la causa de un balance, de un plan de avances o de su ficha la pasa por ahí (el CSV, el aviso al exportar, la ficha del destino y la del plan).

Sin Blender ni proyecto real (las pruebas con proyecto, en ``tests/blender/milestone_balance_dialogs.py``, ``tests/blender/milestone_dump_h2.py`` y ``tests/unit/reserves/milestone_readable_cause.py``).
"""

from __future__ import annotations

import json
import sqlite3
import unittest
from unittest import mock

from tests.support.package import import_geoblender

cause_text = import_geoblender("reserves.cause_text")
balance_card = import_geoblender("reserves.balance_card")
balance_export = import_geoblender("reserves.balance_export")
advance_export = import_geoblender("reserves.advance_export")
advance_card = import_geoblender("reserves.advance_card")

OPERATION = "op-1"
ENTITIES = {"dmp_002": "Relleno oeste", "dmp_001": "Escombrera A"}


def _project(**datasets: dict[str, object]) -> sqlite3.Connection:
    """Una base con las operaciones y los datos que dicen sus nombres: ``datasets`` es ``{nombre del dato: ajustes de la operación que lo escribió}``; la operación ``op-1`` es un balance con dos destinos."""
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE gb_operation (uid TEXT, settings TEXT, message TEXT)")
    conn.execute("CREATE TABLE gb_dataset (fid INTEGER PRIMARY KEY, uid TEXT, name TEXT, locator TEXT, status TEXT, version_uid TEXT, operation_uid TEXT)")
    conn.execute("INSERT INTO gb_operation VALUES (?, ?, '')", (OPERATION, json.dumps({"code": "plan_a", "name": "Plan A", "dumps": {"DMP-002": "Relleno oeste", "DMP-001": "Escombrera A"}})))
    for position, (name, settings) in enumerate(datasets.items()):
        conn.execute("INSERT INTO gb_operation VALUES (?, ?, '')", (f"w{position}", json.dumps(settings)))
        conn.execute("INSERT INTO gb_dataset (uid, name, locator, status, version_uid, operation_uid) VALUES (?, ?, ?, 'current', 'v', ?)", (f"d{position}", name, name, f"w{position}"))
    return conn


class EntityNameTest(unittest.TestCase):
    def test_a_the_label_of_a_parameter_of_an_entity_carries_its_name_and_not_its_code(self) -> None:
        """UI-08 (a, T41; A-3): «cambió Cierre del destino · dmp_002» sale «cambió Cierre del destino · Relleno oeste», en español y en inglés, y también cuando hay varias causas; un código que no se conoce o que solo
        empieza igual (``dmp_0021``) queda como está; el nombre se pone tal cual (sin que una barra o un dólar lo cambien) y sin ``entities`` el texto es el de siempre."""
        cases = {
            "cambió Cierre del destino · dmp_002": ("es", "cambió Cierre del destino · Relleno oeste"),
            "changed Closing of the dump · dmp_002": ("en", "changed Closing of the dump · Relleno oeste"),
            "cambió Cierre del destino · dmp_002; cambió Prioridad · dmp_001": ("es", "cambió Cierre del destino · Relleno oeste; cambió Prioridad · Escombrera A"),
            "cambió Cierre del destino · dmp_009": ("es", "cambió Cierre del destino · dmp_009"),
            "cambió Cierre del destino · dmp_0021": ("es", "cambió Cierre del destino · dmp_0021"),
        }
        for text, (language, wanted) in cases.items():
            with self.subTest(text=text):
                self.assertEqual(cause_text.readable_cause(text, language, entities=ENTITIES), wanted)
        self.assertEqual(cause_text.readable_cause("cambió Cierre del destino · dmp_002", "es"), "cambió Cierre del destino · dmp_002", "sin nombres, como siempre")
        odd = cause_text.readable_cause("cambió Cierre del destino · dmp_002", "es", entities={"dmp_002": r"Relleno \1 $x"})
        self.assertEqual(odd, r"cambió Cierre del destino · Relleno \1 $x")

    def test_d_the_dumps_of_a_balance_are_read_from_the_settings_of_its_operation(self) -> None:
        """RF-031-13, UI-08 (d, T41): los destinos de la operación de un balance (``dumps``: ``DMP-002`` → «Relleno oeste») salen por el segmento con que los nombra un parámetro (``dmp_002``); una operación sin ellos,
        sin ajustes o que no existe, ninguno."""
        conn = _project()
        self.assertEqual(cause_text.entities_of(conn, OPERATION), {"dmp_002": "Relleno oeste", "dmp_001": "Escombrera A"})
        self.assertEqual(cause_text.entities_of(conn, "no-existe"), {})
        conn.execute("UPDATE gb_operation SET settings = 'no es json' WHERE uid = ?", (OPERATION,))
        self.assertEqual(cause_text.entities_of(conn, OPERATION), {})
        conn.execute("UPDATE gb_operation SET settings = ? WHERE uid = ?", (json.dumps({"code": "x"}), OPERATION))
        self.assertEqual(cause_text.entities_of(conn, OPERATION), {})


class DataNameTest(unittest.TestCase):
    def test_b_the_data_of_the_advances_plan_and_of_the_cubication_are_named_for_what_they_are(self) -> None:
        """UI-08 (b, T41; A-3): los datos que leen el plan de avances y la cubicación salen por lo que son, en los dos idiomas, y **nunca con su clave** (``res_…``); lo que no reconoce queda como está."""
        cases = {
            "cambió «res_plan»": ("cambió «plan de avances»", "cambió «advances plan»"),
            "cambió «res_plan_period»": ("cambió «periodos del plan de avances»", "cambió «periods of the advances plan»"),
            "cambió «res_plan_front»": ("cambió «frentes del plan de avances»", "cambió «fronts of the advances plan»"),
            "cambió «res_plan_fill»": ("cambió «rellenos del plan de avances»", "cambió «fills of the advances plan»"),
            "cambió «res_materials»": ("cambió «columna de materiales»", "cambió «materials column»"),
            "cambió «res_vol_cubicacion_feb»": ("cambió «cubicación cubicacion feb»", "cambió «cubication cubicacion feb»"),
            "cambió «res_ton_cubicacion_feb»": ("cambió «toneladas de la cubicación cubicacion feb»", "cambió «tonnage of the cubication cubicacion feb»"),
            "cambió «res_stg_momentos»": ("cambió «cubicación por momentos momentos»", "cambió «cubication by stages momentos»"),
            "cambió «res_phs_fases_1»": ("cambió «fases fases 1»", "cambió «phases fases 1»"),
            "cambió «res_adv_pl01»": ("cambió «avances pl01»", "cambió «advances pl01»"),
            "cambió «res_atn_pl01»": ("cambió «toneladas de los avances pl01»", "cambió «tonnage of the advances pl01»"),
            "cambió «res_exc_pl01_1»": ("cambió «excavación del avance pl01 1»", "cambió «excavation of the advance pl01 1»"),
            "cambió «res_mdt_pl01_1»": ("cambió «MDT del avance pl01 1»", "cambió «DTM of the advance pl01 1»"),
            "cambió «res_bal_plan_a»": ("cambió «balance plan a»", "cambió «balance plan a»"),
            "cambió «des_dcc_dmp_001»": ("cambió «capacidad de un destino»", "cambió «capacity of a dump»"),
            "cambió «un_dato_raro»": ("cambió «un_dato_raro»", "cambió «un_dato_raro»"),
        }
        for text, (es, en) in cases.items():
            with self.subTest(text=text):
                self.assertEqual(cause_text.readable_cause(text, "es"), es)
                self.assertEqual(cause_text.readable_cause(text, "en"), en)
        for language in ("es", "en"):
            found = cause_text.readable_cause("cambió «res_plan_period», «res_plan_fill», «res_materials», «res_vol_a», «res_adv_b» y «res_exc_b_2»", language)
            self.assertNotIn("res_", found)

    def test_c_the_name_of_a_cubication_or_a_plan_comes_from_the_project(self) -> None:
        """UI-08 (c, T41): con el nombre que la persona dio a la cubicación o al plan (los ajustes de la operación que escribió el dato), la causa dice **cubicación «Cubicación feb»** y no el nombre de su tabla;
        sin ese nombre (el dato no está, o su operación no lo guardó), el de siempre."""
        conn = _project(res_vol_cubicacion_feb={"name": "Cubicación feb"}, res_adv_pl01={"code": "pl01", "name": "Plan pl01"}, res_ton_sin={"otra": 1}, res_vol_vacio={"name": "  "})
        names = cause_text.names_in(conn, "cambió «res_vol_cubicacion_feb» y «res_adv_pl01»; «res_ton_sin», «res_vol_vacio» y «res_vol_no_esta»")
        self.assertEqual(names, {"res_vol_cubicacion_feb": "Cubicación feb", "res_adv_pl01": "Plan pl01"})
        self.assertEqual(cause_text.readable_cause("cambió «res_vol_cubicacion_feb»", "es", names=names), "cambió cubicación «Cubicación feb»")
        self.assertEqual(cause_text.readable_cause("changed «res_adv_pl01»", "en", names=names), "changed advances «Plan pl01»")
        self.assertEqual(cause_text.readable_cause("cambió «res_ton_sin»", "es", names=names), "cambió «toneladas de la cubicación sin»")
        self.assertEqual(cause_text.names_in(conn, "cambió Esponjado (K) de «Estéril 1»"), {}, "lo que no es un dato interno no se busca")

    def test_f_the_cause_of_an_operation_is_read_without_its_label_and_with_the_names(self) -> None:
        """UI-08 (e, T41): ``operation_cause`` da la causa del grafo **sin** el rótulo «Obsoleto: » y con los destinos del balance y los datos por su nombre; ``operation_text`` la da con el rótulo; al día, ``""`` y
        ``None``; lo que guarda la 008 no cambia (la prueba sustituye solo la lectura del grafo)."""
        conn = _project(res_vol_cubicacion_feb={"name": "Cubicación feb"})
        raw = "Obsoleto: cambió «res_vol_cubicacion_feb»; cambió Cierre del destino · dmp_002"
        with mock.patch.object(cause_text, "item_text", return_value=raw):
            self.assertEqual(cause_text.operation_cause(conn, OPERATION, "es"), "cambió cubicación «Cubicación feb»; cambió Cierre del destino · Relleno oeste")
            self.assertEqual(cause_text.operation_text(conn, OPERATION, "es"), "Obsoleto: cambió cubicación «Cubicación feb»; cambió Cierre del destino · Relleno oeste")
        with mock.patch.object(cause_text, "item_text", return_value=None):
            self.assertEqual(cause_text.operation_cause(conn, OPERATION, "es"), "")
            self.assertIsNone(cause_text.operation_text(conn, OPERATION, "es"))
        self.assertEqual(cause_text.operation_cause(conn, "", "es"), "", "sin operación, sin causa")


class WiringTest(unittest.TestCase):
    def test_e_what_shows_a_cause_goes_through_the_readable_text(self) -> None:
        """UI-08 (e, T41; A-3): la causa del balance (la ficha del destino, el diálogo y el CSV), la del plan de avances (su ficha y el aviso y la fila del CSV) salen **por ``cause_text``**: con los destinos y los
        datos por su nombre, y ninguna con la clave de una tabla ni el código de un destino."""
        conn = _project(res_vol_cubicacion_feb={"name": "Cubicación feb"})
        raw = "Obsoleto: cambió «res_plan_period»; cambió «res_vol_cubicacion_feb»; cambió Cierre del destino · dmp_002"
        wanted = "cambió «periodos del plan de avances»; cambió cubicación «Cubicación feb»; cambió Cierre del destino · Relleno oeste"
        with mock.patch.object(cause_text, "item_text", return_value=raw), mock.patch.object(advance_card, "item_causes", return_value=[object()]):
            self.assertEqual(balance_card._stale_cause(conn, OPERATION, "es"), wanted)
            self.assertEqual(balance_export._stale_cause(conn, OPERATION, "es"), wanted)
            self.assertEqual(advance_export._stale_cause(conn, [OPERATION, OPERATION, ""], "es"), wanted, "una vez cada causa")
            self.assertEqual(advance_card._stale(conn, OPERATION), raw.replace("«res_plan_period»", "«periodos del plan de avances»").replace("«res_vol_cubicacion_feb»", "cubicación «Cubicación feb»")
                             .replace("· dmp_002", "· Relleno oeste"))
        self.assertIs(balance_card.readable_cause, cause_text.readable_cause, "la 031 sigue ofreciendo la misma función")


if __name__ == "__main__":
    unittest.main()
