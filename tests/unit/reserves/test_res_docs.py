# SPDX-License-Identifier: GPL-3.0-or-later
"""La cubicación frente a su documentación (spec 011, T31; plan 011 §5.1, §5.2 y §5.3; ADR-0027,
«Obliga a»).

Como la topografía (``tests/unit/gis/test_gis_docs.py``) y los sondeos
(``tests/unit/drillholes/test_dh_docs.py``), el código manda y la documentación lo describe;
estas pruebas avisan de que se separan:

- ``docs/arquitectura/modulos/res.md``: lo que nombra de ``reserves`` en su API existe en el
  código y la API nombra cada módulo del paquete; «Operaciones, datos y parámetros» nombra cada
  tipo de operación de ``reserves.provenance``, cada familia de datos (``res_vol_``…), cada
  parámetro de ``reserves.params`` (también la altura de banco, que no se registra) y cada
  familia de parámetros (ADR-0027);
- ``docs/arquitectura/datos/formato-proyecto.md``: §3.11, el SQL de la columna de materiales y
  de las tablas de una cubicación, de sus toneladas y de sus momentos, una vez cada una en un
  bloque ``sql``, igual que lo crea el código salvo los comentarios, los espacios y las comillas
  (las de una cubicación, con un nombre de ejemplo: ``res_vol_<nombre>_<vNN>``); §4.2, el nombre
  de la rejilla de diferencias, y §3.3, cada familia de parámetros; y cada clave ``'res.…'`` de
  sus ejemplos existe en la cubicación (T39);
- y, de la 016 (su T38), la ficha ``res.md`` dice la base de los acopios como entrada de la verificación de la 012
  (``reserves.compliance.lowest_base`` y la selección de ``reserves.compliance_store``, que ``test_constraints_docs``
  comprueba nombre a nombre): automática, con lo que no usa y su causa, el corte de terreno y el de acopios, y lo que guarda;
- y, de la 017 (su T35), la ficha ``res.md`` dice las **tres respuestas** de una zona «requiere acceso» (cumple, no cumple, sin comprobar)
  con la accesibilidad de las pistas como entrada de la verificación (RF-012-21, 22 y 24 con el DIFF-017): ya no dice «sin comprobar (R-40)».

- y, de la 022 (su T46; plan 022 §5.1, §5.2 y §5.6; ADR-0034), la ficha ``res.md`` dice la API de las fases y los avances **entera** (cada nombre de ``__all__`` de los
  módulos ``phases_*``, ``plan_*`` y ``advance_*``), lo que hace cada tipo de operación nuevo y con qué órdenes, sus cifras y sus parámetros (``PLAN_FIGURES``,
  ``PLAN_DEFINITIONS`` y ``PLAN_FAMILIES``, y ``VERIFY_*``, que van aparte de ``FIGURES``, ``DEFINITIONS`` y ``FAMILIES``), sus datos, de qué módulos de ``design``
  depende y lo que mide; y ``formato-proyecto.md`` dice sus tablas, sus capas, sus rejillas y sus parámetros, con el SQL que crea el código.

Sin la carpeta de la documentación, se omiten (recurso ``docs``).
"""

from __future__ import annotations

import inspect
import pkgutil
import re
import sqlite3
import unittest
from contextlib import closing

from tests.support import bank_figures
from tests.support import docs
from tests.support.bs_tables import backticked, section
from tests.support.package import import_geoblender
from tests.support.repo import ROOT

reserves = import_geoblender("reserves")
gpkg_base = import_geoblender("core.gpkg.base")
materials = import_geoblender("reserves.materials")
params = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
store = import_geoblender("reserves.store")
compliance_store = import_geoblender("reserves.compliance_store")
compliance = import_geoblender("reserves.compliance")
design_provenance = import_geoblender("design.provenance")
plan_store = import_geoblender("reserves.plan_store")
advance_figures = import_geoblender("reserves.advance_figures")

RES_RELPATH = "docs/arquitectura/modulos/res.md"
FORMAT_RELPATH = "docs/arquitectura/datos/formato-proyecto.md"


def one_line(text: str) -> str:
    """``text`` con cada salto de línea y sangría reducidos a un espacio, para buscar una frase que el documento parte en dos renglones."""
    return re.sub(r"\s+", " ", text)


RES_NAME = re.compile(r"^reserves(?:\.[A-Za-z_]\w*)+$")
SQL_FENCE = re.compile(r"^```sql\n(.*?)^```", re.MULTILINE | re.DOTALL)
COMMENT = re.compile(r"--[^\n]*")
RES_KEY = re.compile(r"'(res\.[\w.{}]+)'")
CREATE = re.compile(r"^\s*CREATE\s+TABLE\s+\"?(res_\w+)\"?", re.IGNORECASE)
# Las tablas de res, por su comienzo: la columna del proyecto y las tres de una cubicación.
TABLE_PREFIXES = ("res_materials", "res_vol_", "res_ton_", "res_stg_")


def resolves(dotted: str) -> bool:
    """``reserves.<módulo>[.<nombre>…]`` existe en el código."""
    parts = dotted.split(".")
    for cut in range(len(parts), 0, -1):
        try:
            obj = import_geoblender(".".join(parts[:cut]))
        except ModuleNotFoundError:
            continue
        for name in parts[cut:]:
            if not hasattr(obj, name):
                return False
            obj = getattr(obj, name)
        return True
    return False


def normalized(sql: str) -> str:
    """El SQL de una sentencia sin comentarios, sin comillas dobles y con los espacios reducidos
    (ninguno junto a paréntesis y comas)."""
    text = COMMENT.sub(" ", sql).replace('"', "")
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*([(),])\s*", r"\1", text)
    return text.strip().rstrip(";").strip()


def documented_tables(document: str) -> dict[str, list[str]]:
    """Las sentencias ``CREATE TABLE res_…`` de los bloques ``sql`` del documento,
    normalizadas, por nombre."""
    found: dict[str, list[str]] = {}
    for block in SQL_FENCE.findall(document):
        for statement in COMMENT.sub(" ", block).split(";"):
            match = CREATE.match(statement)
            if match is not None:
                found.setdefault(match.group(1), []).append(normalized(statement))
    return found


def code_table(name: str) -> str:
    """El SQL con que el código crea la tabla ``name`` de ``res`` (normalizado)."""
    with closing(sqlite3.connect(":memory:")) as conn:
        gpkg_base.create_structure(conn)
        if name == materials.TABLE:
            conn.execute(materials.CREATE_TABLE)
        else:
            columns = (store.STAGE_TABLE_COLUMNS if name.startswith("res_stg_")
                       else store.TABLE_COLUMNS)
            gpkg_base.create_attribute_table(conn, name, columns, name)
        (sql,) = conn.execute("SELECT sql FROM sqlite_master WHERE name = ?", (name,)).fetchone()
    return normalized(str(sql))


@docs.requires_docs
class ResModuleDocTest(unittest.TestCase):
    """``modulos/res.md`` nombra la API, las operaciones, los datos y los parámetros que
    existen."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.text = docs.read(RES_RELPATH)

    def test_named_api_exists(self) -> None:
        """RF-011-01 a RF-011-26 (plan 011 §5.1 y §5.3.1): todo lo que la API de la ficha nombra
        de ``reserves`` existe, y la API nombra cada módulo del paquete."""
        api = section(self.text, "## API pública")
        named = {token for token in backticked(api) if RES_NAME.match(token)}
        self.assertGreater(len(named), 40)
        self.assertEqual(sorted(name for name in named if not resolves(name)), [])
        for info in pkgutil.iter_modules(reserves.__path__):
            with self.subTest(module=info.name):
                self.assertTrue(any(name == f"reserves.{info.name}"
                                    or name.startswith(f"reserves.{info.name}.")
                                    for name in named))

    def test_operations_datasets_and_parameters(self) -> None:
        """RF-011-05, RF-011-11, RF-011-20, RF-011-21, RF-011-22 (plan 011 §5.2.1 a §5.2.3;
        ADR-0027): la ficha nombra cada tipo de operación, cada familia de datos, cada parámetro
        y cada familia de parámetros."""
        named = set(backticked(section(self.text, "## Operaciones, datos y parámetros")))
        for declared in provenance.OPERATION_TYPES:
            with self.subTest(operation=declared.op_type):
                self.assertIn(declared.op_type, named)
        for family in provenance.FAMILIES:
            with self.subTest(dataset=family.code):
                self.assertIn(f"res_{family.code}_<nombre>", named)
        self.assertIn(materials.TABLE, named)
        for definition in (*params.DEFINITIONS, params.BENCH_HEIGHT_DEF):
            with self.subTest(parameter=definition.key):
                self.assertIn(definition.key, named)
        for family in params.FAMILIES:
            with self.subTest(family=family.pattern):
                self.assertIn(family.pattern, named)

    def test_the_base_of_the_stockpiles_is_told(self) -> None:
        """RF-012-21, RF-012-22, RF-012-24, RF-012-30, RF-012-31 (spec 012 0.5, diff de la 016; D-a a D-d; P-10; T38): la
        ficha dice la base de los acopios como entrada opcional de la verificación —automática (las detecciones al día hechas
        sobre la partida; con varias, la menor), con lo que no usa y su causa, el corte de terreno y el de acopios, la exención
        por posición y que sin acopios todo es como antes— con los papeles, las filas y la cifra que guarda, y todo eso existe."""
        api = section(self.text, "## API pública")
        for fact in ("`reserves.compliance.lowest_base`", "`reserves.compliance_store.select_bases`",
                     "`reserves.compliance_store.BaseSelection`", "`reserves.compliance_store.StockpileBase`",
                     "`reserves.compliance_store.SkippedDetection`", "`reserves.compliance_store.base_role(k)`",
                     "**Automática** (D-a)", "la **menor**", "**no usa** con su causa", "`Counts.CUT_TERRAIN`",
                     "**corte de terreno**", "**corte de acopios**", "`ZoneTotals.stockpile_cut_m3`",
                     "exención por **posición**, D-b", "la verificación es **la de siempre, bit a bit**",
                     "`stockpile_base_<k>`", "`stockpile_skipped`", "`stockpile_cut_m3`", "`res.check_stockpile_cut_m3`",
                     "`res.freeze_cut_terrain`", "**Limitación conocida**"):
            with self.subTest(fact=fact):
                self.assertIn(fact, api)
        self.assertEqual(compliance_store.base_role(2), "stockpile_base_2")
        self.assertEqual(compliance.Counts.CUT_TERRAIN.value, "cut_terrain")
        self.assertIn("stockpile_cut_m3", {field for field in compliance.ZoneTotals.__dataclass_fields__})
        self.assertIn("res.check_stockpile_cut_m3", {figure.key for figure in provenance.VERIFY_FIGURES})
        for field in ("selection", "start_name", "bases", "skipped"):
            with self.subTest(stored=field):
                self.assertIn(field, compliance_store.StoredVerification.__dataclass_fields__)
        owned = section(self.text, "## Datos que posee")
        for fact in ("`stockpile_base`", "`stockpile_skipped`", "`stockpile_cut_m3`", "`res.check_stockpile_cut_m3`"):
            with self.subTest(owned=fact):
                self.assertIn(fact, owned)
        self.assertIn("**el algoritmo, `reserves.compliance`, no importa `design`**", section(self.text,
                      "## Dependencias permitidas"))

    def test_the_three_answers_of_requires_access_are_told(self) -> None:
        """RF-012-21, RF-012-22, RF-012-24 (spec 012 0.6, el diff de la 017; DIFF-017; A12 de la 017; P-9; T35): la ficha dice que una zona
        «requiere acceso» tiene **tres respuestas** —«cumple» si la accesibilidad al día hecha sobre la final la comunica, «no cumple» si no y
        «sin comprobar» si esa final no tiene ninguna— y no «sin comprobar (R-40)»; que la accesibilidad es de **cada final** y automática, con
        la unión si hay varias, lo que no usa y su causa; que su tabla de zonas es una entrada (``road_access_<k>``) que se congela; lo que
        guarda; y que ``reserves`` importa ``design.access_store`` y no ``design.road_*``; y todo eso existe."""
        api = one_line(section(self.text, "## API pública"))
        for fact in ("**las tres respuestas**", "`reserves.compliance_store.select_access`", "`reserves.compliance_store.AccessSelection`",
                     "`reserves.compliance_store.AccessUse`", "`reserves.compliance_store.SkippedAccess`",
                     "`reserves.compliance_store.access_role(k)`", "`reserves.compliance_store.read_communicated`",
                     "`communicated`", "`Verdict.UNCHECKED`", "`ComplianceRequest.communicated_of`", "`design.access_store.accessibilities_on`",
                     "**alguna** la comunica", "`road_access_<k>`", "`access_used`", "`access_skipped`", "`res.freeze_access`",
                     "no importa `design.road_*`", "**la de siempre, bit a bit**"):
            with self.subTest(fact=fact):
                self.assertIn(fact, api)
        self.assertNotIn("sin comprobar (R-40)", self.text)
        self.assertEqual(compliance_store.access_role(2), "road_access_2")
        self.assertEqual(compliance_store.access_role(1).removesuffix("_1"), design_provenance.ROAD_ACCESS_ROLE)
        self.assertEqual({verdict.value for verdict in compliance.Verdict}, {"complies", "fails", "not_judged", "unchecked"})
        self.assertIn("communicated", compliance.ComplianceRequest.__dataclass_fields__)
        self.assertTrue(hasattr(compliance.ComplianceRequest, "communicated_of"))
        self.assertIn("communicated", inspect.signature(compliance.verdict).parameters)
        self.assertIn("communicated", inspect.signature(compliance.Checker).parameters)
        for field in ("access", "access_skipped", "access_selection"):
            with self.subTest(stored=field):
                self.assertIn(field, compliance_store.StoredVerification.__dataclass_fields__)
        owned = section(self.text, "## Datos que posee")
        for fact in ("`access_used`", "`access_skipped`", "`road_access_<k>`"):
            with self.subTest(owned=fact):
                self.assertIn(fact, owned)
        verification = self.text[self.text.index("**Lo que entrega la spec 012**"):self.text.index("## API pública")]
        self.assertIn("«cumple» si la accesibilidad", one_line(verification))
        self.assertIn("`design.access_store`", one_line(section(self.text, "## Dependencias permitidas")))


@docs.requires_docs
class ProjectFormatDocTest(unittest.TestCase):
    """``formato-proyecto.md`` describe las tablas, la rejilla y los parámetros de ``res``."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.text = docs.read(FORMAT_RELPATH)

    def test_tables_as_in_the_code(self) -> None:
        """RF-011-11, RF-011-22 (plan 011 §5.2.1, D-27): §3.11 tiene una vez el SQL de cada
        tabla de ``res``, el que escribe el código."""
        documented = documented_tables(section(self.text, "### 3.11 Tablas de los módulos"))
        for prefix in TABLE_PREFIXES:
            with self.subTest(table=prefix):
                names = [name for name in documented
                         if name == prefix or (prefix.endswith("_") and name.startswith(prefix))]
                self.assertEqual(len(names), 1, f"{prefix}: {names}")
                (name,) = names
                self.assertEqual(documented[name], [code_table(name)])

    def test_difference_grid_and_parameter_families(self) -> None:
        """RF-011-05, RF-011-11, RF-011-21 (plan 011 §5.2.1, §5.2.2; ADR-0027, «Obliga a»): §4.2
        nombra la rejilla de diferencias de una cubicación y §3.3, cada familia de parámetros."""
        rasters = backticked(section(self.text, "### 4.2 `rasters/` — GeoTIFF"))
        self.assertEqual(provenance.dataset_locator("dif", "Mensual", "V03"),
                         "rasters/res_dif_mensual_v03.tif")
        self.assertIn("res_dif_<nombre>_<vNN>.tif", rasters)
        parameters = set(backticked(section(
            self.text, "### 3.3 `gb_parameter` y `gb_parameter_history` — parámetros tipados")))
        for family in params.FAMILIES:
            with self.subTest(family=family.pattern):
                self.assertIn(family.pattern, parameters)

    def test_res_keys_of_the_examples_exist(self) -> None:
        """RF-011-21, RF-011-22 (plan 011 §5.2.2 y §5.2.3; T39, verificación F-4): cada clave
        ``'res.…'`` de los ejemplos del formato (los comentarios del SQL de ``gb_parameter``,
        ``gb_figure``…) es un parámetro, una familia de parámetros, una cifra o un tipo de
        operación de la cubicación: no una clave que no existe (``'res.swell_factor'``)."""
        known = {definition.key for definition in (*params.DEFINITIONS, params.BENCH_HEIGHT_DEF,
                                                   *params.PLAN_DEFINITIONS)}
        known |= {family.pattern for family in (*params.FAMILIES, *params.PLAN_FAMILIES)}
        known |= {figure.key for figure in (*provenance.FIGURES, *provenance.PLAN_FIGURES,
                                            *provenance.VERIFY_FIGURES)}
        known |= {declared.op_type for declared in provenance.OPERATION_TYPES}
        quoted = set(RES_KEY.findall(self.text))
        self.assertEqual(sorted(quoted - known), [])


PLAN_PREFIXES = ("advance_", "phases_", "plan_")
PLAN_FAMILY_CODES = ("phs", "pvx", "pfn", "exc", "mdt", "pad", "adv", "afn", "apx", "atn", "arl")
PLAN_TABLES = ("res_plan", "res_plan_period", "res_plan_front", "res_plan_fill")
OPERATION_ORDERS = {
    provenance.PHASES: ("res_define_phases", "res_check_phases", "res_repair_phases", "res_report_phase_vertices"),
    provenance.EDIT_PLAN: ("res_edit_stages", "res_edit_plan_period", "res_edit_plan_front"),
    provenance.ADVANCES: ("res_compute_advances", "res_export_plan_csv"),
    provenance.ADVANCE_TONNAGE: ("res_compute_advances",),
}


def plan_modules() -> list[str]:
    """Los módulos de ``reserves`` de la spec 022 (fases, plan y avances), por nombre."""
    return sorted(info.name for info in pkgutil.iter_modules(reserves.__path__) if info.name.startswith(PLAN_PREFIXES))


def table_row(text: str, key: str) -> str:
    """La fila de una tabla de la ficha cuya primera celda nombra ``key`` entre comillas invertidas."""
    for line in text.splitlines():
        if line.startswith("| `" + key + "`") or line.startswith("| `" + key + " "):
            return line
    raise AssertionError(f"no hay fila para {key}")


@docs.requires_docs
class PhasesAndAdvancesCardTest(unittest.TestCase):
    """``modulos/res.md`` dice las fases y los avances de la 022 como son en el código (T46)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.text = docs.read(RES_RELPATH)

    def test_every_public_name_of_the_022_modules_is_in_the_api(self) -> None:
        """RF-022-01 a RF-022-30 (plan 022 §5.1 y §5.3.1): cada nombre del ``__all__`` de cada módulo de las fases, el plan y los avances está en la API de la ficha
        como ``reserves.<módulo>.<nombre>``, y no falta ningún módulo."""
        api = section(self.text, "## API pública")
        named = {re.sub(r"\(.*$", "", token) for token in backticked(api)}
        modules = plan_modules()
        self.assertGreater(len(modules), 25)
        missing = []
        for name in modules:
            module = import_geoblender(f"reserves.{name}")
            self.assertTrue(hasattr(module, "__all__"), name)
            missing += [f"reserves.{name}.{symbol}" for symbol in module.__all__ if f"reserves.{name}.{symbol}" not in named]
        self.assertEqual(missing, [])

    def test_operations_of_the_022_say_what_they_do(self) -> None:
        """RF-022-25, RF-022-28 (plan 022 §5.2.3 y §5.3.3): ni una fila de operación de la 022 dice que no tiene comportamiento ni «ninguna aún»; cada una nombra sus órdenes,
        y la lista de lo que no tiene comportamiento está vacía."""
        operations = section(self.text, "## Operaciones, datos y parámetros")
        self.assertEqual(sorted(set(provenance.WITHOUT_BEHAVIOR) & {"res.phases", "res.advances", "res.advance_tonnage"}), [])  # ninguno de la 022 (``res.balance``, de la 031, lo fue de la T02 a la T22)
        for op_type, orders in OPERATION_ORDERS.items():
            row = table_row(operations, op_type)
            with self.subTest(operation=op_type):
                self.assertNotIn("sin comportamiento", row)
                self.assertNotIn("ninguna aún", row)
                for order in orders:
                    self.assertIn(order, row)
        self.assertNotIn("sin comportamiento", operations)

    def test_figures_and_parameters_of_the_022_are_named(self) -> None:
        """RF-022-02, 06, 08 a 12, 16, 21, 22, 23, 25 (plan 022 §5.2.2 y §5.2.3; ADR-0027): la ficha nombra cada cifra, cada parámetro del proyecto y cada familia de
        parámetros que la 022 declara aparte (``PLAN_*``) y los de la verificación de la 012 (``VERIFY_*``)."""
        named = set(backticked(section(self.text, "## Operaciones, datos y parámetros")))
        for figure in (*provenance.PLAN_FIGURES, *provenance.VERIFY_FIGURES):
            with self.subTest(figure=figure.key):
                self.assertIn(figure.key, named)
        for definition in (*params.PLAN_DEFINITIONS, *provenance.VERIFY_DEFINITIONS):
            with self.subTest(parameter=definition.key):
                self.assertIn(definition.key, named)
        for family in params.PLAN_FAMILIES:
            with self.subTest(family=family.pattern):
                self.assertIn(family.pattern, named)
        self.assertEqual(len(provenance.PLAN_FIGURES), 20)
        self.assertEqual(len(params.PLAN_FAMILIES), 27)  # las 26 de la 022 y las rampas por guía de un avance (spec 032, T31)

    def test_data_dependencies_and_measures_of_the_022_are_told(self) -> None:
        """RF-022-25, 26; RNF-022-01 a 06 (plan 022 §2, §5.2.3, §7.3; ADR-0034; T45): los datos que posee (sin el ``res_phase`` previsto), de qué ``design`` depende, lo que
        entrega, lo que mide (con las cifras de T45) y lo que no hace todavía, y que la guía de uso existe."""
        owned = section(self.text, "## Datos que posee")
        self.assertNotIn("res_phase`", owned)
        for code in PLAN_FAMILY_CODES:
            with self.subTest(owned=code):
                self.assertIn(f"res_{code}_<nombre>", owned)
        for table in PLAN_TABLES:
            with self.subTest(owned=table):
                self.assertIn(f"`{table}`", owned)
        depends = one_line(section(self.text, "## Dependencias permitidas"))
        for module in ("advance_surface", "advance_distance", "advance_check", "morphology", "grids"):
            with self.subTest(depends=module):
                self.assertIn(f"`design.{module}`", depends)
        self.assertIn("`test_reserves_design_imports`", depends)
        responsibility = one_line(section(self.text, "## Responsabilidad"))
        for fact in ("**Lo que entrega la spec 022**", "`docs/usuario/fases-y-avances.md`", "ADR-0034", "**escalera rígida**", "`res.phases`", "`res.advances`",
                     "`res.advance_tonnage`", "**una sola superficie de fases**", "**Lo que mide**", "RNF-022-02", "20,5 s", "RNF-022-04", "88.603",
                     "**Lo que no hace todavía**", "berma de menos de tres celdas"):
            with self.subTest(fact=fact):
                self.assertIn(fact, responsibility)
        self.assertNotIn("**fases**: partición exacta", responsibility)
        self.assertGreater(len(docs.read("docs/usuario/fases-y-avances.md")), 5000)
        specs = one_line(section(self.text, "## Specs y entradas del roadmap"))
        self.assertIn("022-res-fases-y-avances (R-50", specs)


@docs.requires_docs
class PhasesAndAdvancesFormatTest(unittest.TestCase):
    """``formato-proyecto.md`` describe lo que la 022 escribe en el proyecto, con el SQL del código (T46)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.text = docs.read(FORMAT_RELPATH)

    def test_tables_as_in_the_code(self) -> None:
        """RF-022-08, 10, 22, 25, 26 (plan 022 §5.2.2 y §5.2.3): §3.11 tiene una vez el SQL de cada tabla de estructura del plan y de las cifras de los avances, el que
        escribe el código."""
        documented = documented_tables(section(self.text, "### 3.11 Tablas de los módulos"))
        for table in PLAN_TABLES:
            with self.subTest(table=table):
                self.assertEqual(documented.get(table), [normalized(plan_store._DDL[table])])
        columns = tuple(store._column_def(column.sql, column.name) for column in advance_figures.ADVANCE_COLUMNS)
        for prefix in ("res_adv_", "res_atn_"):
            names = [name for name in documented if name.startswith(prefix)]
            with self.subTest(table=prefix):
                self.assertEqual(len(names), 1, f"{prefix}: {names}")
                with closing(sqlite3.connect(":memory:")) as conn:
                    gpkg_base.create_structure(conn)
                    gpkg_base.create_attribute_table(conn, names[0], columns, names[0])
                    (sql,) = conn.execute("SELECT sql FROM sqlite_master WHERE name = ?", (names[0],)).fetchone()
                self.assertEqual(documented[names[0]], [normalized(str(sql))])

    def test_layers_grids_and_parameters(self) -> None:
        """RF-022-14, 26 (plan 022 §5.2.3; P-10): §3.11 nombra cada capa vectorial con sus columnas y dice que solo la propuesta se edita en QGIS; §4.2, las dos rejillas por
        avance; y §3.3, las familias de la 022."""
        tables = section(self.text, "### 3.11 Tablas de los módulos")
        phases_layer = import_geoblender("reserves.phases_layer")
        advance_layer = import_geoblender("reserves.advance_layer")
        for code, columns in (("phs", phases_layer.PHASE_COLUMNS), ("pvx", phases_layer.VERTEX_COLUMNS), ("pfn", phases_layer.FINDING_COLUMNS),
                              ("pad", advance_layer.CONTOUR_COLUMNS), ("apx", advance_layer.PROPOSAL_COLUMNS), ("afn", advance_layer.FINDING_COLUMNS),
                              ("arl", advance_layer.RAMP_COLUMNS)):
            with self.subTest(layer=code):
                self.assertIn(f"res_{code}_<nombre>_<vNN>", tables)
                for column in columns:
                    self.assertIn(f"`{column.name}`", tables)
        self.assertIn("la **única editable en QGIS**", one_line(tables))
        rasters = backticked(section(self.text, "### 4.2 `rasters/` — GeoTIFF"))
        self.assertEqual(provenance.dataset_locator("mdt", "plan_uno_2", "V03"), "rasters/res_mdt_plan_uno_2_v03.tif")
        self.assertEqual(provenance.dataset_locator("exc", "plan_uno_2", "V03"), "rasters/res_exc_plan_uno_2_v03.tif")
        self.assertIn("res_mdt_<nombre>_<k>_<vNN>.tif", rasters)
        self.assertIn("res_exc_<nombre>_<k>_<vNN>.tif", rasters)
        parameters = set(backticked(section(self.text, "### 3.3 `gb_parameter` y `gb_parameter_history` — parámetros tipados")))
        for family in params.PLAN_FAMILIES:
            with self.subTest(family=family.pattern):
                self.assertIn(family.pattern, parameters)
        for definition in params.PLAN_DEFINITIONS:
            self.assertIn(definition.key, parameters)



SPEC_022 = "specs/022-res-fases-y-avances/spec.md"
VERIFICATION_022 = "specs/022-res-fases-y-avances/verificacion.md"
TASKS_022 = "specs/022-res-fases-y-avances/tasks.md"
NEWLINE_QUOTE = chr(10) + "> "  # donde el README parte una frase en dos renglones de una cita


def bank_phrases(key: str) -> tuple[str, ...]:
    """Las frases de los documentos privados que citan datos de un banco: no van en el código, se leen del fichero privado del banco A (``bank_figures``)."""
    found = bank_figures.figures("a", "CE-022-07")
    return bank_figures.texts(bank_figures.section(found, "documentos"), key)


@docs.requires_docs
class PhasesAndAdvancesStateTest(unittest.TestCase):
    """El estado de la 022 (T69, el cierre): **cerrada** por Samuel el 28/11/2026 (spec 0.5), con lo abierto de ``verificacion.md`` §14 dicho sin ocultarlo, y sin «publicada» ni hash
    (los pone la sesión principal tras publicar); la T50 y la T61 quedan sin marcar porque piden el ensayo de una persona de IMGA."""

    def test_agents_says_it_is_closed_not_published(self) -> None:
        """``AGENTS.md``: la 022 está entre las cerradas, con su fecha, **publicada** el 28/11/2026 (código ``082e0328``, la sesión principal) y lo abierto."""
        agents = one_line(docs.read("AGENTS.md"))
        self.assertIn("018, 019 y 022 cerradas", agents)
        self.assertIn("la 022, fases y avances, R-50, **cerrada** por Samuel el 28/11/2026 (spec 0.5) y **publicada** el 28/11/2026 (código `082e0328`); "
                      "abierto: CE-022-07, 08 y 09", agents)

    def test_index_and_roadmap_say_the_state_of_the_spec(self) -> None:
        """Índice de specs y roadmap: la fila de la 022 y la de R-50 dicen **cerrada** el 28/11/2026 (spec 0.5), con lo abierto, y ninguna «sin cerrar», «sin publicar» ni «pendiente la T61»."""
        for relpath, start, closed in (("specs/README.md", "| 022 |", "**Cerrada** (28/11/2026, por Samuel: «Cerrar ya»; spec 0.5)"), ("docs/producto/roadmap.md", "| R-50 |", "**cerrada** por Samuel el 28/11/2026")):
            row = one_line(next(line for line in docs.read(relpath).splitlines() if line.startswith(start)))
            with self.subTest(document=relpath):
                for fact in (closed, "T01 a T68", "la T50 y la T61", "`verificacion.md` §14", "CE-022-09", "CE-022-07", "CE-022-08", "QGIS", "R-73", "≈ +20 s"):
                    self.assertIn(fact, row)
                for stale in ("sin cerrar", "sin publicar", "**pendiente la T61**", "**faltan** el H3", "T01 a T60 y T62 a T66"):
                    self.assertNotIn(stale, row)
        self.assertIn("| **hecha**: la 022 **cerrada** por Samuel el 28/11/2026", docs.read("docs/producto/roadmap.md"))
        close = [line for line in docs.read("docs/producto/roadmap.md").splitlines() if line.startswith("| 2026-11-28 | R-50: Samuel cierra la spec 022")]
        self.assertEqual(len(close), 1)
        for fact in ("spec 0.5", "CE-022-09", "CE-022-07", "CE-022-08", *bank_phrases("cierre_roadmap"), "QGIS", "R-73", "N-7", "H3-9", "E-5", "DIFF-018j", "ADR-0034", "«Avance ▾»"):
            with self.subTest(close=fact):
                self.assertIn(fact, close[0])

    def test_the_other_documents_say_it_is_closed(self) -> None:
        """README de la carpeta del proyecto, ficha ``res.md``, guía y README y CHANGELOG del código: cerrada el 28/11/2026, nunca «publicada» ni «sin cerrar»."""
        guide = one_line(docs.read("docs/usuario/fases-y-avances.md"))
        res = one_line(docs.read(RES_RELPATH))
        readme = one_line(docs.read("README.md"))
        code_readme = one_line((ROOT / "README.md").read_text(encoding="utf-8").replace(NEWLINE_QUOTE, " "))
        changelog = one_line((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertIn("(spec 022, en `main`; cerrada el 28/11/2026)", readme)
        self.assertIn("spec 022, cerrada el 28/11/2026", code_readme)
        self.assertIn("**Estado.** La spec 022 está **cerrada** por Samuel el 28/11/2026", guide)
        self.assertIn("**cerrada** por Samuel el 28/11/2026, spec 0.5", res)
        self.assertIn("(spec 022, R-50; **cerrada por Samuel el 28/11/2026**", changelog)
        for fact in ("**Abierto al cierre, sin ocultarlo:**", "CE-022-09", "CE-022-07 y CE-022-08", "R-73", "≈ +20 s"):
            self.assertIn(fact, changelog)
        for where, text in (("guía", guide), ("res.md", res), ("README", readme), ("README del código", code_readme)):
            for stale in ("**sin publicar ni cerrar**", "implementada en `main` y sin publicar", "T01 a T46, sin publicar", "dos pasadas del H3"):
                self.assertNotIn(stale, text, where)
        self.assertNotIn("implementada en `main` y sin publicar ni cerrar", changelog)

    def test_the_spec_and_the_verification_list_what_is_open(self) -> None:
        """Spec 022 (§10, §10.1 y §13) y ``verificacion.md`` §14: lo abierto al cierre está escrito, sin ocultar nada; el §10 marca CE-022-01 a 06 y deja sin marcar CE-022-07, 08 y 09."""
        spec = one_line(docs.read(SPEC_022))
        ver = one_line(docs.read(VERIFICATION_022))
        tasks = docs.read(TASKS_022)
        self.assertIn("**Estado:** **Cerrada por Samuel el 28/11/2026** («Cerrar ya»", spec)
        self.assertIn("**Versión:** 0.6", spec)  # la 0.6, la DIFF-022j de la spec 032 (su T20): la spec sigue cerrada
        self.assertIn("| 0.6 | 2026-12-03 | **DIFF-022j** (de la spec 032, RF-032-22)", spec)
        self.assertIn("### 10.1 Abierto al cierre", spec)
        self.assertIn("| 0.5 | 2026-11-28 | **Cerrada por Samuel, 28/11/2026, con lo abierto anotado**", spec)
        for number in range(1, 7):
            self.assertIn(f"- [x] **CE-022-0{number}**", spec)
        for number in (7, 8, 9):
            self.assertIn(f"- [ ] **CE-022-0{number}**", spec)
        self.assertNotIn("- [ ] Todos los RF", spec)
        self.assertIn("## 14. Abierto al cierre (28/11/2026)", ver)
        for fact in ("CE-022-09", "12 min 07 s", "No es «un ingeniero de IMGA, sin ayuda»", "CE-022-07", "CE-022-08", *bank_phrases("verificacion_022"), "*Predictor 2*", "superficies de excavación", "R-73",
                     "`qgis-bin.exe`", "M-7", "N-7", "N-9", "N-10", "H3-9", "E-5", "≈ +20 s", "DIFF-018j", "ADR-0034", "B-10", "B-12", "`test_advance_moments.NoThresholdTest", "`test_ui_native_filter`",
                     "`milestone_plan_run.RunTest`", "`road_store._layer`", "`check.py --completo` y `--rendimiento`", "T50 y la T61"):
            with self.subTest(fact=fact):
                self.assertIn(fact, ver)
        for task in ("T50", "T61"):
            line = next(entry for entry in tasks.splitlines() if entry.startswith(f"- [ ] **{task}**"))
            self.assertTrue(line)
        self.assertIn("**Cierre de la spec (28/11/2026), SIN marcar hecha:**", tasks)


if __name__ == "__main__":
    unittest.main()
