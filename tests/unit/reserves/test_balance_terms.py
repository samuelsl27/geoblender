# SPDX-License-Identifier: GPL-3.0-or-later
"""Los términos del balance de tierras (spec 031, T12; HU-031-2; RF-031-09, 10, 19; plan 031 §5.4 A8, H-4, H-5, H-21; ADR-0035; RF-011-16, 17, 21).

``reserves.balance_terms.terms`` da, por periodo, el estéril in situ de cada unidad estéril de la columna (de una cubicación por unidades o de un periodo del plan de avances), el K con que se
esponja (resuelto versión → proyecto, anotando cuál), el estéril esponjado **con el motor de la 011** (``reserves.tonnage.tonnage``, el de ``res.tonnage``: bit a bit; una unidad **suelta** no se
esponja), los excedentes y la re-excavación declarados y lo que colocan las demás entidades de relleno; **sin K, sin esponjado ni diferencia** y nunca un K supuesto. Las cuentas son a mano con los
casos de ``tests.support.dump_data`` (CE-031-03 y sus variantes) y la ecuación con 40 casos aleatorios a ≤ 10⁻⁹ relativo.

- CE-031-03: 187.500 = 100.000·1,20 + 50.000·1,35 más S 10.000 = 197.500 disponible; 150.000 + R 4.000 = 154.000; O 7.500 en el primero;
- una unidad **suelta** suma su volumen tal cual; una unidad **sin K** (con volumen) deja el periodo sin esponjado ni diferencia, con la unidad y el parámetro que faltan;
- la compuesta reparte por sus porcentajes y solo cuenta su componente estéril; un útil en el estéril, una unidad que no es de la columna o un periodo que no es del plan son errores del programa;
- los ajustes sin declarar no cuentan y lo dicen; lo que coloca una entidad sin periodo cuenta solo en el total del plan y lo dice; los usos asignan cada entidad a un periodo;
- la **lista cerrada de cifras de relleno** (H-5) contra los módulos de la 013 a la 016: cada cifra existe en su operación y cada prefijo es el de su tipo de entidad.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import unittest
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender

terms_module = import_geoblender("reserves.balance_terms")
model = import_geoblender("reserves.balance_model")
materials = import_geoblender("reserves.materials")
params_module = import_geoblender("reserves.params")
tonnage = import_geoblender("reserves.tonnage")
table = import_geoblender("reserves.table")
volumes = import_geoblender("reserves.volumes")
surfaces = import_geoblender("reserves.surfaces")
messages = import_geoblender("reserves.messages")
core_params = import_geoblender("core.params")
design_provenance = import_geoblender("design.provenance")
design_entities = import_geoblender("design.entities")

REL = 1e-9
SWELL_PLAIN = {"u1": 1.20, "u2": 1.35}


def _ref(name: str) -> Any:
    return surfaces.SurfaceRef(dataset=name)


def make_column() -> Any:
    """Una columna válida: dos estériles in situ (u1, u2), un acopio suelto (u3), una compuesta (caliza útil y arcilla estéril), un útil y, la última, sin base."""
    return materials.MaterialColumn((
        materials.Unit("u1", "Estéril 1", "natural", "waste", "in_situ", _ref("a")),
        materials.Unit("u2", "Estéril 2", "natural", "waste", "in_situ", _ref("a")),
        materials.Unit("u3", "Acopio", "anthropic", "waste", "loose", _ref("a"), _ref("espesor")),
        materials.Unit("capa", "Capa útil", "compound", None, "in_situ", _ref("a"),
                       components=(materials.Component("caliza", "Caliza", "useful"), materials.Component("arcilla", "Arcilla", "waste"))),
        materials.Unit("util", "Útil", "natural", "useful", "in_situ", _ref("a")),
        materials.Unit("muro", "Muro", "natural", "waste", "in_situ", None),
    ))


def plain_params(**changes: Any) -> dict[str, Any]:
    found: dict[str, Any] = {params_module.swell_key(code): value for code, value in SWELL_PLAIN.items()}
    found.update({params_module.percent_key("capa", "caliza"): 60.0, params_module.percent_key("capa", "arcilla"): 40.0})  # la 011 pide los porcentajes de toda compuesta de la columna
    found.update(changes)
    return found


def volumes_of(case: Any) -> list[Any]:
    """Los ``PeriodVolumes`` de un caso de ``dump_data``: por periodo, el in situ de cada unidad (la suelta, tal cual)."""
    return [model.PeriodVolumes(name, {unit.code: unit.in_situ_m3[index] for unit in case.units}) for index, name in enumerate(case.periods)]


def case_inputs(case: Any) -> dict[str, Any]:
    """Lo que ``terms`` lee de un caso: periodos, volúmenes, columna y parámetros (K de cada unidad no suelta con K) y los ajustes declarados."""
    column = case_column(case)
    found = {params_module.swell_key(unit.code): unit.swell for unit in case.units if unit.swell is not None and not unit.loose}
    adjustments = [model.Adjustment(name, case.surplus_m3[index], case.re_excavation_m3[index]) for index, name in enumerate(case.periods)]
    return dict(periods=case.periods, volumes=volumes_of(case), column=column, params=found, adjustments=adjustments)


def case_column(case: Any) -> Any:
    """La columna de un caso: una unidad por cada una (suelta: acopio antrópico) y, la última, un útil sin base."""
    units = []
    for unit in case.units:
        if unit.loose:
            units.append(materials.Unit(unit.code, unit.code, "anthropic", "waste", "loose", _ref("a"), _ref("espesor")))
        else:
            units.append(materials.Unit(unit.code, unit.code, "natural", "waste", "in_situ", _ref("a")))
    units.append(materials.Unit("fin", "Fin", "natural", "useful", "in_situ", None))
    return materials.MaterialColumn(tuple(units))


def others_of(case: Any) -> list[Any]:
    """Lo que colocan las demás entidades de un caso: una plataforma por periodo con relleno (``PLT-00n``), asignada a su periodo."""
    found = []
    for index, name in enumerate(case.periods):
        if case.other_fills_m3[index] > 0.0:
            found.append(model.OtherFill(f"PLT-{index + 1:03d}", case.other_fills_m3[index], name, "des.plat_fill_m3"))
    return found


def run_case(case: Any) -> Any:
    return terms_module.terms(others=others_of(case), **case_inputs(case))


def close(test: unittest.TestCase, found: float, expected: float, rel: float = REL) -> None:
    test.assertLessEqual(abs(found - expected), rel * max(abs(expected), 1.0), f"{found!r} no es {expected!r}")


class Ce031Test(unittest.TestCase):
    """CE-031-03 (RF-031-09): los términos de cada periodo, a mano."""

    def setUp(self) -> None:
        self.result = run_case(dd.ce031_03())

    def test_the_terms_of_each_period_by_hand(self) -> None:
        """P1: 100.000·1,20 + 50.000·1,35 = 187.500 esponjado; + S 10.000 + R 0 = 197.500 disponible; O 7.500. P2: 80.000·1,20 + 40.000·1,35 = 150.000; + R 4.000 = 154.000; O 0."""
        p1, p2 = self.result.terms.periods
        self.assertEqual((p1.period, p2.period), ("P1", "P2"))
        close(self, p1.insitu_m3, 150000.0)
        close(self, p1.swollen_m3, 187500.0)
        close(self, p1.available_m3, 197500.0)
        close(self, p1.other_fill_m3, 7500.0)
        close(self, p2.insitu_m3, 120000.0)
        close(self, p2.swollen_m3, 150000.0)
        close(self, p2.available_m3, 154000.0)
        self.assertEqual((p1.surplus_m3, p1.reexcavation_m3, p2.surplus_m3, p2.reexcavation_m3), (10000.0, 0.0, 0.0, 4000.0))
        self.assertEqual((p2.other_fill_m3, p1.adjust_missing, p2.adjust_missing), (0.0, (), ()))
        self.assertEqual(self.result.terms.unassigned, ())

    def test_each_unit_has_its_volume_its_k_and_its_swollen_volume(self) -> None:
        """RF-031-09: el estéril in situ por unidad, su K y el esponjado (V·K), en el orden de la columna."""
        p1 = self.result.terms.period("P1")
        self.assertEqual([unit.unit for unit in p1.units], ["u1", "u2"])
        u1, u2 = p1.units
        self.assertEqual((u1.insitu_m3, u1.k, u1.loose, u1.missing), (100000.0, 1.20, False, False))
        self.assertEqual((u2.insitu_m3, u2.k), (50000.0, 1.35))
        close(self, u1.swollen_m3, 100000.0 * 1.20)
        close(self, u2.swollen_m3, 50000.0 * 1.35)

    def test_nothing_is_missing_and_the_findings_are_the_notes_of_where_each_k_comes_from(self) -> None:
        """Con K en las dos unidades no falta ningún parámetro ni hay avisos; con ``k_origin`` (versión o proyecto), una nota por unidad (RF-011-21)."""
        self.assertEqual((self.result.missing, self.result.findings), ((), ()))
        origin = {params_module.swell_key("u1"): "version", params_module.swell_key("u2"): "project"}
        case = dd.ce031_03()
        found = terms_module.terms(others=others_of(case), k_origin=origin, period_names={"P1": "Primero"}, **case_inputs(case))
        self.assertEqual([(item.code, item.values["unit"]) for item in found.findings], [("res.balance_k_from_version", "u1"), ("res.balance_k_from_project", "u2")])
        self.assertEqual([item.severity for item in found.findings], ["note", "note"])
        self.assertEqual([(unit.unit, unit.k_source) for unit in found.terms.period("P2").units], [("u1", "version"), ("u2", "project")])
        self.assertIn("la versión activa", found.findings[0].text("es"))
        self.assertIn("del proyecto", found.findings[1].text("es"))

    def test_the_k_of_a_resolved_parameter_says_whether_it_is_the_versions_or_the_projects(self) -> None:
        """RF-011-21: un ``ResolvedParam`` (lo que anota la operación) lleva su ámbito: ese es el origen del K, sin otro dato."""

        def resolved(key: str, value: float, scope: str) -> Any:
            return core_params.ResolvedParam(parameter_uid="p", key=key, scope=scope, scope_uid="", rev=1, value=value, value_json=str(value), unit="-", kind="HIPÓTESIS", unconfirmed=False,
                                             value_sha256="0" * 64)

        case = dd.ce031_03()
        found = case_inputs(case)
        found["params"] = {params_module.swell_key("u1"): resolved(params_module.swell_key("u1"), 1.20, "version"), params_module.swell_key("u2"): resolved(params_module.swell_key("u2"), 1.35, "project")}
        result = terms_module.terms(others=others_of(case), **found)
        self.assertEqual([(unit.unit, unit.k, unit.k_source) for unit in result.terms.period("P1").units], [("u1", 1.20, "version"), ("u2", 1.35, "project")])
        close(self, result.terms.period("P1").swollen_m3, 187500.0)

    def test_the_difference_closes_the_equation_by_construction(self) -> None:
        """RF-031-09: ``Diferencia = Disponible − Colocado`` con ``Colocado = Σ destinos + O``: en P1, 197.500 − (150.000 + 40.000 + 7.500) = 0; en P2, 154.000 − 154.000 = 0 (a mano, CE-031-03)."""
        p1, p2 = self.result.terms.periods
        close(self, terms_module.difference(p1, 190000.0), 0.0)
        close(self, terms_module.difference(p2, 154000.0), 0.0)
        close(self, terms_module.difference(p2, 150000.0), 4000.0)
        close(self, terms_module.difference(p2, 160000.0), -6000.0)


class RandomEquationTest(unittest.TestCase):
    """RF-031-09, RNF-031-03: la ecuación con datos aleatorios, a ≤ 10⁻⁹ relativo, y los términos contra el cálculo a mano."""

    def test_forty_random_cases_match_the_hand_balance_and_close_the_equation(self) -> None:
        """40 casos de ``dump_data.random_case`` (con unidades sueltas, cierres, S, R y O): el esponjado, lo disponible y la diferencia coinciden con ``hand_place`` y
        ``Disponible + arrastre = Colocado + O + arrastre − falta`` cuadra a ≤ 10⁻⁹."""
        for seed in range(40):
            case = dd.random_case(seed, 1 + seed % 6, 3 + seed % 5, 2 + seed % 4)
            hand = dd.hand_place(case)
            found = run_case(case)
            carry = 0.0
            for index, name in enumerate(case.periods):
                with self.subTest(seed=seed, period=name):
                    term = found.terms.period(name)
                    expected = hand.periods[index]
                    close(self, term.swollen_m3, expected.swollen_m3 + expected.loose_m3)
                    close(self, term.available_m3, expected.available_m3)
                    close(self, term.other_fill_m3, expected.other_m3)
                    placed = math.fsum(expected.placed_m3)
                    close(self, terms_module.difference(term, placed), expected.difference_m3)
                    residual = terms_module.equation_residual(term, placed, carry, expected.carry_m3, expected.shortage_m3)
                    self.assertLessEqual(abs(residual), REL * max(1.0, term.available_m3))
                    carry = expected.carry_m3

    def test_the_residual_of_a_wrong_placement_is_not_zero(self) -> None:
        """Control positivo: un colocado que no es el de la cuenta deja un residuo que se ve."""
        term = run_case(dd.ce031_03()).terms.period("P1")
        self.assertGreater(abs(terms_module.equation_residual(term, 100.0, 0.0, 0.0)), 1000.0)
        close(self, terms_module.equation_residual(term, 190000.0, 0.0, 0.0), 0.0)


class LooseTest(unittest.TestCase):
    """RF-031-09 (H-4): una unidad suelta no se esponja y cuenta tal cual."""

    def test_a_loose_unit_adds_its_volume_as_it_is(self) -> None:
        """CE-031-03 más u3 suelta (10.000 y 5.000): P1 disponible 197.500 + 10.000; P2 154.000 + 5.000; sin K, sin esponjar y sin aviso de que falta el K."""
        case = dd.ce031_03_with_loose()
        found = run_case(case)
        p1, p2 = found.terms.periods
        loose = p1.units[-1]
        self.assertEqual((loose.unit, loose.loose, loose.k, loose.insitu_m3, loose.swollen_m3, loose.missing, loose.k_source), ("u3", True, None, 10000.0, 10000.0, False, ""))
        close(self, p1.swollen_m3, 187500.0 + 10000.0)
        close(self, p1.available_m3, 197500.0 + 10000.0)
        close(self, p2.available_m3, 154000.0 + 5000.0)
        self.assertEqual((found.missing, found.findings), ((), ()))

    def test_a_loose_unit_with_a_k_in_the_parameters_is_still_not_swollen(self) -> None:
        """Lo suelto ya está esponjado: aunque la 011 tenga un K para pesarlo, el balance no lo multiplica."""
        case = dd.ce031_03_with_loose()
        found = case_inputs(case)
        found["params"] = {**found["params"], params_module.swell_key("u3"): 1.3}
        result = terms_module.terms(others=others_of(case), **found)
        loose = result.terms.period("P1").units[-1]
        self.assertEqual((loose.k, loose.swollen_m3, loose.insitu_m3, loose.missing), (None, 10000.0, 10000.0, False))
        self.assertEqual(result.missing, ())


class MissingKTest(unittest.TestCase):
    """RF-031-10 (RF-011-17): sin K, sin esponjado ni diferencia, con la unidad y el parámetro que faltan, y nunca un K supuesto."""

    def setUp(self) -> None:
        self.case = dd.ce031_03_without_k()
        self.result = run_case(self.case)

    def test_the_period_has_no_swollen_volume_available_or_difference(self) -> None:
        self.assertEqual(dd.hand_missing_k(self.case), ("u2",))
        for term in self.result.terms.periods:
            with self.subTest(period=term.period):
                self.assertIsNone(term.swollen_m3)
                self.assertIsNone(term.available_m3)
                self.assertIsNone(terms_module.difference(term, 100.0))
                self.assertIsNone(terms_module.equation_residual(term, 100.0, 0.0, 0.0))
                self.assertEqual(term.missing_units, ("u2",))
                u1, u2 = term.units
                self.assertIsNotNone(u1.swollen_m3)
                self.assertEqual((u2.k, u2.swollen_m3, u2.missing), (None, None, True))
        close(self, self.result.terms.period("P1").units[0].swollen_m3, 120000.0)

    def test_no_k_is_assumed(self) -> None:
        """Ni 1,0 ni el de otra unidad: el K ausente queda ``None`` y el volumen in situ, tal cual está."""
        u2 = self.result.terms.period("P2").units[1]
        self.assertEqual((u2.k, u2.insitu_m3, u2.k_source), (None, 40000.0, ""))

    def test_the_unit_and_the_parameter_that_are_missing_are_told_once_with_their_volume(self) -> None:
        """Una sola vez por unidad: la unidad, el parámetro por su nombre (no su clave) y el volumen in situ que se queda sin esponjar (50.000 + 40.000)."""
        (item,) = self.result.missing
        self.assertEqual((item.unit, item.component, item.key, item.shown), ("u2", None, "res.unit.u2.swell", "u2"))
        (finding,) = self.result.findings
        self.assertEqual((finding.code, finding.severity, finding.dump, finding.period), ("res.balance_k_missing", "warning", "", ""))
        self.assertAlmostEqual(finding.value, 90000.0, delta=1e-6)
        text = finding.text("es")
        for needed in ("«u2»", "90 000", "Esponjado (K)", "sin estéril esponjado", "ni diferencia", "no se supone ningún K"):
            self.assertIn(needed, text.replace(" ", " ").replace(" ", " "))
        self.assertNotIn("res.unit", text)
        self.assertIn("Swell (K)", finding.text("en"))

    def test_a_unit_without_volume_does_not_need_its_k(self) -> None:
        """Un elemento sin volumen no necesita parámetros (011): u2 con 0 m³ y sin K no avisa y se esponja a 0."""
        case = dataclasses.replace(dd.ce031_03_without_k(), units=(dd.ce031_03().units[0], dataclasses.replace(dd.ce031_03_without_k().units[1], in_situ_m3=(0.0, 0.0))))
        result = run_case(case)
        self.assertEqual((result.missing, result.findings), ((), ()))
        close(self, result.terms.period("P1").swollen_m3, 120000.0)

    def test_the_k_missing_in_one_period_only_leaves_the_others_with_their_figures(self) -> None:
        """Si u2 solo tiene volumen en P2, P1 se esponja y P2 sale sin esponjado: la falta es del periodo en que hay volumen."""
        case = dataclasses.replace(dd.ce031_03_without_k(), units=(dd.ce031_03().units[0], dataclasses.replace(dd.ce031_03_without_k().units[1], in_situ_m3=(0.0, 40000.0))))
        result = run_case(case)
        close(self, result.terms.period("P1").available_m3, 100000.0 * 1.20 + 10000.0)
        self.assertIsNone(result.terms.period("P2").available_m3)
        (finding,) = result.findings
        self.assertAlmostEqual(finding.value, 40000.0, delta=1e-6)


class MotorTest(unittest.TestCase):
    """RF-031-09: el esponjado es el de la 011, ni una línea de cálculo propia: bit a bit con ``res.tonnage``."""

    def test_the_swollen_volumes_are_bit_for_bit_those_of_res_tonnage(self) -> None:
        """El mismo volumen y los mismos parámetros por ``volumes.tonnage_outputs`` (la operación ``res.tonnage``) dan las mismas filas de esponjado: ``==``, sin tolerancia."""
        case = dd.random_case(7, 4, 6, 3)
        inputs = case_inputs(case)
        found = terms_module.terms(others=(), **inputs)
        for period in inputs["volumes"]:
            rows = [table.Row("*", None, None, code, None, "volume_m3", value, "m3") for code, value in period.units.items()]
            outputs = volumes.tonnage_outputs(rows, inputs["column"], inputs["params"], name="x")
            by_unit = {row.unit: row for row in outputs.result.rows}
            for unit in found.terms.period(period.period).units:
                with self.subTest(period=period.period, unit=unit.unit):
                    row = by_unit[unit.unit]
                    expected = row.volume_m3 if unit.loose else row.swell_m3
                    self.assertEqual(unit.swollen_m3, expected)

    def test_a_compound_unit_counts_only_its_waste_component_by_its_percentages(self) -> None:
        """RF-011-15: la compuesta reparte su volumen por los porcentajes de sus componentes (60 % caliza útil, 40 % arcilla estéril) y solo la arcilla cuenta: 100.000 · 0,40 = 40.000 in situ ·
        K 1,25 = 50.000 esponjados; su K es el del componente (``res.unit.capa.arcilla.swell``) y su nombre dice la unidad y el componente."""
        found = terms_module.terms(
            ("P1",), [model.PeriodVolumes("P1", {"capa": 100000.0, "u1": 1000.0})], make_column(),
            plain_params(**{params_module.percent_key("capa", "caliza"): 60.0, params_module.percent_key("capa", "arcilla"): 40.0, params_module.swell_key("capa", "arcilla"): 1.25}),
            k_origin={params_module.swell_key("capa", "arcilla"): "version"})
        term = found.terms.period("P1")
        self.assertEqual([unit.unit for unit in term.units], ["u1", "capa.arcilla"])
        clay = term.units[1]
        close(self, clay.insitu_m3, 40000.0)
        close(self, clay.swollen_m3, 50000.0)
        self.assertEqual((clay.k, clay.k_source), (1.25, "version"))
        close(self, term.available_m3, 1000.0 * 1.20 + 50000.0)
        self.assertEqual(found.findings[0].values["unit"], "Capa útil ▸ Arcilla")

    def test_a_compound_without_the_k_of_its_waste_component_is_missing_that_component(self) -> None:
        found = terms_module.terms(
            ("P1",), [model.PeriodVolumes("P1", {"capa": 100000.0})], make_column(),
            plain_params(**{params_module.percent_key("capa", "caliza"): 60.0, params_module.percent_key("capa", "arcilla"): 40.0}))
        (item,) = found.missing
        self.assertEqual((item.unit, item.component, item.key, item.shown), ("capa", "arcilla", "res.unit.capa.arcilla.swell", "Capa útil ▸ Arcilla"))
        self.assertIsNone(found.terms.period("P1").available_m3)

    def test_the_percentages_that_do_not_add_up_are_refused_as_in_the_011(self) -> None:
        """``res.percent_sum``: no se calcula nada (la 011)."""
        with self.assertRaises(messages.ResError) as raised:
            terms_module.terms(("P1",), [model.PeriodVolumes("P1", {"capa": 1000.0})], make_column(),
                               plain_params(**{params_module.percent_key("capa", "caliza"): 70.0, params_module.percent_key("capa", "arcilla"): 40.0}))
        self.assertEqual(raised.exception.code, "res.percent_sum")


class InputsTest(unittest.TestCase):
    """Lo que son errores del programa y que las entradas no cambian."""

    def run_terms(self, vols: list[Any], periods: tuple[str, ...] = ("P1", "P2"), **extra: Any) -> Any:
        return terms_module.terms(periods, vols, make_column(), plain_params(), **extra)

    def test_a_useful_unit_is_not_waste(self) -> None:
        with self.assertRaisesRegex(ValueError, "útil"):
            self.run_terms([model.PeriodVolumes("P1", {"util": 10.0})])

    def test_a_unit_that_is_not_in_the_column_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "columna de materiales"):
            self.run_terms([model.PeriodVolumes("P1", {"fantasma": 10.0})])

    def test_the_volumes_of_a_period_that_is_not_in_the_plan_are_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "P9"):
            self.run_terms([model.PeriodVolumes("P9", {"u1": 10.0})])

    def test_a_period_repeated_or_empty_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "una sola vez"):
            self.run_terms([], periods=("P1", "P1"))
        with self.assertRaisesRegex(ValueError, "periodo"):
            self.run_terms([], periods=())

    def test_a_period_without_volumes_has_no_waste_and_is_not_missing(self) -> None:
        """Un periodo sin estéril es legítimo (la 011 lo da como ``{}``): disponible 0, no un error ni un aviso."""
        found = self.run_terms([model.PeriodVolumes("P1", {"u1": 10.0})])
        term = found.terms.period("P2")
        self.assertEqual((term.units, term.swollen_m3, term.available_m3), ((), 0.0, 0.0))

    def test_the_inputs_are_not_changed_and_the_same_inputs_give_the_same_bits(self) -> None:
        case = dd.random_case(3, 3, 5, 2)
        inputs = case_inputs(case)
        before = repr((inputs["volumes"], dict(inputs["params"]), inputs["adjustments"]))
        first = terms_module.terms(others=others_of(case), **inputs)
        second = terms_module.terms(others=others_of(case), **inputs)
        self.assertEqual(first, second)
        self.assertEqual(before, repr((inputs["volumes"], dict(inputs["params"]), inputs["adjustments"])))
        self.assertEqual(hashlib.sha256(repr(first).encode()).hexdigest(), hashlib.sha256(repr(second).encode()).hexdigest())


class AdjustmentsTest(unittest.TestCase):
    """RF-031-09 (H-21): los excedentes y la re-excavación declarados; lo que no se declara no cuenta y se dice."""

    def run_with(self, adjustments: list[Any], **extra: Any) -> Any:
        return terms_module.terms(("P1", "P2"), [model.PeriodVolumes("P1", {"u1": 1000.0}), model.PeriodVolumes("P2", {"u1": 2000.0})], make_column(), plain_params(), adjustments=adjustments, **extra)

    def test_a_period_that_does_not_declare_adjustments_counts_zero_and_says_nothing(self) -> None:
        found = self.run_with([])
        self.assertEqual([(t.surplus_m3, t.reexcavation_m3, t.adjust_missing) for t in found.terms.periods], [(0.0, 0.0, ())] * 2)
        self.assertEqual(found.findings, ())

    def test_a_declared_value_adds_and_a_missing_one_does_not_count_and_says_so(self) -> None:
        """P2 declara los excedentes (4.000) y no la re-excavación: suma lo declarado, no cuenta lo otro y avisa por periodo (con su nombre) y por parámetro (por su nombre)."""
        found = self.run_with([model.Adjustment("P2", 4000.0, None)], period_names={"P2": "Segundo"})
        term = found.terms.period("P2")
        self.assertEqual((term.surplus_m3, term.reexcavation_m3, term.adjust_missing), (4000.0, 0.0, ("reexcavation_m3",)))
        close(self, term.available_m3, 2000.0 * 1.20 + 4000.0)
        (finding,) = found.findings
        self.assertEqual((finding.code, finding.severity, finding.period), ("res.balance_adjust_missing", "warning", "P2"))
        text = finding.text("es")
        self.assertIn("«Segundo»", text)
        self.assertIn("re-excavación", text)
        self.assertNotIn("reexcavation_m3", text)
        self.assertIn("re-excavation", finding.text("en"))

    def test_both_missing_say_both(self) -> None:
        found = self.run_with([model.Adjustment("P1")])
        self.assertEqual(found.terms.period("P1").adjust_missing, ("surplus_m3", "reexcavation_m3"))
        self.assertEqual(len(found.findings), 2)

    def test_the_adjustments_of_a_period_that_is_not_in_the_plan_or_repeated_are_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "P9"):
            self.run_with([model.Adjustment("P9", 1.0, 1.0)])
        with self.assertRaisesRegex(ValueError, "P1"):
            self.run_with([model.Adjustment("P1", 1.0, 1.0), model.Adjustment("P1", 2.0, 2.0)])


class OtherFillTest(unittest.TestCase):
    """RF-031-09 (H-5): lo que colocan las demás entidades de relleno, por su periodo; sin periodo, solo en el total del plan."""

    def run_with(self, others: list[Any]) -> Any:
        return terms_module.terms(("P1", "P2"), [model.PeriodVolumes("P1", {"u1": 1000.0}), model.PeriodVolumes("P2", {"u1": 2000.0})], make_column(), plain_params(), others=others)

    def test_each_entity_counts_in_its_period(self) -> None:
        found = self.run_with([model.OtherFill("PLT-001", 300.0, "P1", "des.plat_fill_m3"), model.OtherFill("PLT-001", 20.0, "P1", "des.edge_fill_m3"),
                               model.OtherFill("BTR-001", 700.0, "P2", "des.btr_volume_m3")])
        p1, p2 = found.terms.periods
        close(self, p1.other_fill_m3, 320.0)
        close(self, p2.other_fill_m3, 700.0)
        self.assertEqual([item.entity for item in p1.others], ["PLT-001", "PLT-001"])
        self.assertEqual((found.terms.unassigned, found.terms.unassigned_m3, found.findings), ((), 0.0, ()))
        close(self, terms_module.total_other_fill_m3(found.terms), 1020.0)

    def test_an_entity_without_a_period_counts_only_in_the_total_of_the_plan_and_says_so(self) -> None:
        """H-5: sin periodo no resta de ningún periodo, cuenta en el total del plan y avisa con la entidad y el volumen."""
        found = self.run_with([model.OtherFill("PLT-002", 30000.0, "", "des.plat_fill_m3")])
        self.assertEqual([item.other_fill_m3 for item in found.terms.periods], [0.0, 0.0])
        self.assertEqual([(item.entity, item.volume_m3) for item in found.terms.unassigned], [("PLT-002", 30000.0)])
        close(self, terms_module.total_other_fill_m3(found.terms), 30000.0)
        (finding,) = found.findings
        self.assertEqual((finding.code, finding.severity), ("res.balance_other_fill_no_period", "warning"))
        for needed in ("«PLT-002»", "total del plan"):
            self.assertIn(needed, finding.text("es"))

    def test_a_fill_of_a_period_that_is_not_in_the_plan_or_of_a_figure_that_is_not_in_the_list_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "P9"):
            self.run_with([model.OtherFill("PLT-001", 1.0, "P9", "des.plat_fill_m3")])
        with self.assertRaisesRegex(ValueError, "des.cut_m3"):
            self.run_with([model.OtherFill("PLT-001", 1.0, "P1", "des.cut_m3")])
        with self.assertRaisesRegex(ValueError, "BTR"):
            self.run_with([model.OtherFill("BTR-001", 1.0, "P1", "des.plat_fill_m3")])

    def test_a_fill_with_no_figure_is_counted_as_it_comes(self) -> None:
        """Un ``OtherFill`` sin la cifra de donde sale (``figure`` vacía) no se comprueba contra la lista: lo da quien lo leyó."""
        found = self.run_with([model.OtherFill("PLT-001", 5.0, "P1")])
        close(self, found.terms.period("P1").other_fill_m3, 5.0)


class UsesTest(unittest.TestCase):
    """RF-031-15 (H-5): ``res_balplan_use`` asigna cada entidad a un periodo; ``assign_uses`` lo aplica a lo que se leyó."""

    FILLS = (model.OtherFill("PLT-001", 300.0, "", "des.plat_fill_m3"), model.OtherFill("PLT-001", 20.0, "", "des.edge_fill_m3"), model.OtherFill("BTR-001", 700.0, "", "des.btr_volume_m3"),
             model.OtherFill("BDY-001", 50.0, "", "des.bdy_volume_m3"))

    def test_each_use_gives_its_period_to_all_the_figures_of_the_entity(self) -> None:
        found = terms_module.assign_uses("plan_a", self.FILLS, (model.FillUse("PLT-001", "P1"), model.FillUse("BTR-001", "P2")))
        self.assertEqual([(item.entity, item.period, item.volume_m3, item.figure) for item in found],
                         [("PLT-001", "P1", 300.0, "des.plat_fill_m3"), ("PLT-001", "P1", 20.0, "des.edge_fill_m3"), ("BTR-001", "P2", 700.0, "des.btr_volume_m3"),
                          ("BDY-001", "", 50.0, "des.bdy_volume_m3")])

    def test_an_entity_with_a_use_without_period_or_without_a_use_stays_without_period(self) -> None:
        found = terms_module.assign_uses("plan_a", self.FILLS, (model.FillUse("PLT-001"),))
        self.assertEqual({item.entity: item.period for item in found}, {"PLT-001": "", "BTR-001": "", "BDY-001": ""})

    def test_a_use_of_an_entity_that_has_no_fill_figure_is_refused_with_the_list(self) -> None:
        """``res.balance_other_fill_unknown``: la entidad, las cifras que cuenta el balance (por su nombre) y nada se calcula."""
        with self.assertRaises(messages.ResError) as raised:
            terms_module.assign_uses("plan_a", self.FILLS, (model.FillUse("PLT-009", "P1"),))
        self.assertEqual(raised.exception.code, "res.balance_other_fill_unknown")
        text = raised.exception.text
        for needed in ("«plan_a»", "«PLT-009»", "Relleno de la huella de una plataforma"):
            self.assertIn(needed, text)
        self.assertNotIn("des.plat_fill_m3", text)

    def test_the_inputs_are_not_changed(self) -> None:
        before = repr(self.FILLS)
        terms_module.assign_uses("plan_a", self.FILLS, (model.FillUse("PLT-001", "P1"),))
        self.assertEqual(before, repr(self.FILLS))


class FillFiguresTest(unittest.TestCase):
    """RF-031-09 (H-5): la lista cerrada de cifras de relleno, contra los módulos de la 013 a la 016."""

    def test_every_figure_exists_in_its_operation_and_every_prefix_is_that_of_its_entity_type(self) -> None:
        """Cada cifra de la lista es una ``FigureDef`` de las cifras de su tipo de operación de ``design.provenance`` (en volumen, m³) y, si es de una entidad, el prefijo es el de su tipo."""
        operations = {item.op_type: item for item in (*design_provenance.OPERATION_TYPES, *design_provenance.QUARRY_OPERATION_TYPES, *design_provenance.ENTITY_OPERATION_TYPES,
                                                      *design_provenance.SUPPORTED_OPERATION_TYPES)}
        self.assertGreaterEqual(len(terms_module.FILL_FIGURES), 5)
        for item in terms_module.FILL_FIGURES:
            with self.subTest(figure=item.key):
                for op_type in item.op_types:
                    self.assertIn(op_type, operations)
                    # el «solo relleno» (014) deja las cifras del escalonado de la 013 (``DESIGN_FIGURES``, «ya registradas»): son de ese tipo y no del suyo
                    figures = {figure.key: figure for figure in (operations[op_type].figures if item.kind else design_provenance.DESIGN_FIGURES)}
                    self.assertIn(item.key, figures)
                    self.assertEqual(figures[item.key].unit, "m3")
                if item.kind:
                    kind = design_entities.EntityKind(item.kind)
                    self.assertEqual(item.prefix, kind.prefix)
                    self.assertEqual(item.op_types, (design_entities.entity_type(kind).op_type,))
                else:
                    self.assertEqual(item.prefix, "")

    def test_the_list_is_the_one_the_spec_names_and_nothing_else(self) -> None:
        """La lista cerrada (RF-031-09, H-5): ``des.fill_m3`` (el diseño de la 013 y el «solo relleno» de la 014), ``des.plat_fill_m3`` y ``des.edge_fill_m3`` (la plataforma, 015),
        ``des.btr_volume_m3`` (el contrafuerte) y ``des.bdy_volume_m3`` (el cuerpo apoyado, 016). Las pistas (017) y las cortas (018) no son «relleno» de RF-031-09 y no están."""
        self.assertEqual({item.key for item in terms_module.FILL_FIGURES},
                         {"des.fill_m3", "des.plat_fill_m3", "des.edge_fill_m3", "des.btr_volume_m3", "des.bdy_volume_m3"})
        self.assertEqual(terms_module.fill_figures("platform"), ("des.plat_fill_m3", "des.edge_fill_m3"))
        self.assertEqual(terms_module.fill_figures("buttress"), ("des.btr_volume_m3",))
        self.assertEqual(terms_module.fill_figures("body"), ("des.bdy_volume_m3",))
        for kind in ("road", "pit", "dump", "stockpile", "removal", "access"):
            self.assertEqual(terms_module.fill_figures(kind), ())
        self.assertTrue(terms_module.is_fill_figure("des.btr_volume_m3"))
        self.assertFalse(terms_module.is_fill_figure("des.road_fill_m3"))

    def test_a_design_fill_has_no_entity_code_so_it_cannot_be_a_fill_of_an_entity(self) -> None:
        """``des.fill_m3`` es de un diseño con nombre (``des.stepped_design`` y ``des.fill_only``), no de una entidad con código: está en la lista y ``fill_figures`` no la da por tipo de entidad
        (hallazgo de la T12: el modelo de la T04 pide un código de entidad en cada ``OtherFill``)."""
        item = next(item for item in terms_module.FILL_FIGURES if item.key == "des.fill_m3")
        self.assertEqual((item.kind, item.prefix, item.op_types), ("", "", ("des.stepped_design", "des.fill_only")))
        self.assertFalse(item.by_entity)
        self.assertTrue(all(figure.by_entity for figure in terms_module.FILL_FIGURES if figure.key != "des.fill_m3"))

    def test_the_names_of_the_figures_are_told_without_internal_keys(self) -> None:
        """UI-08: cada cifra se nombra para una persona, en español y en inglés."""
        for item in terms_module.FILL_FIGURES:
            with self.subTest(figure=item.key):
                self.assertNotIn("des.", item.name_es)
                self.assertNotIn("des.", item.name_en)
                self.assertTrue(item.name_es.strip() and item.name_en.strip())


if __name__ == "__main__":
    unittest.main()
