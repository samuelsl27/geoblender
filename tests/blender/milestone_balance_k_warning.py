# SPDX-License-Identifier: GPL-3.0-or-later
"""El aviso del K y de los porcentajes que cierran el balance, en Blender, con un proyecto y un balance de verdad (spec 031, T32; HU-031-2; RF-031-13, RF-031-14; HT-1; plan 031 §5.4 A12 (B), P-13, H-22; UI-09,
UI-15, UI-25; comprobación manual en la T38).

Los diálogos del K («Cambiar parámetro…» de la 008, el de «K…»), de «Aplicar a todas» y de «Porcentajes…» (``bl/ops/core_provenance.py`` y ``bl/ops/res.py``) **leen el balance vigente de la versión** (preparado
con lo vivo), llaman a ``reserves.balance_guard.closing_effect`` con los valores que quedarían y, si el cambio **cierra o abre el balance**, lo enseñan antes de aceptar con el valor anterior, el nuevo y el efecto
en m³; **sin motivo no se escribe nada** y con él el cambio queda con su motivo en el historial de la 008. Lo que no necesita un proyecto (el texto, los tres diálogos con un hallazgo de mentira, lo que
miden) está en ``test_balance_k_warning``, en el «verde».

El proyecto es el del hito H2 de los destinos (``milestone_dump_h2.py``) con **una escombrera** de capacidad ``C`` (la de su curva), la columna de materiales (dos estériles, una compuesta de caliza útil y arcilla
estéril, un útil), una cubicación por unidades de **un periodo** y su plan, y el balance creado (la hipótesis no mira el estado del balance sino lo vivo). Con ``x``, ``y`` y ``z`` m³ in situ de ``u1``, ``u2`` y
de la compuesta, el estéril esponjado del periodo es ``x·K1 + y·K2 + z·p·Kc`` (``p``, el porcentaje de la arcilla) y el déficit es lo que pasa de ``C``: las cuentas **a mano** de cada prueba. Cada una
fija **en el proyecto** los valores de partida que necesita (``set_params``) y las pruebas, en el orden de sus letras:

- (a) un K que cierra el balance enseña el aviso antes de aceptar, con el valor anterior, el nuevo y el efecto (lo que sobraba); uno que no lo cierra, nada; leer no escribe nada y no se vuelve a leer el balance
  mientras no cambia lo tecleado (UI-14);
- (b) sin motivo (vacío o en blanco) **no se escribe nada** y el error dice el parámetro, los valores y el efecto; con motivo el cambio se registra, queda con su motivo en el historial y el balance, obsoleto (RF-031-13);
- (c) un K que no cierra el balance no avisa ni pide más que lo de siempre (el motivo de la 008);
- (d) «Aplicar a todas» enseña el aviso de lo que daría a las demás unidades y, sin motivo, no escribe nada; con él cambia el K y deja el historial;
- (e) «Porcentajes…» lo mismo con los porcentajes de una compuesta; unos que no suman 100 se rechazan como siempre, sin leer el balance;
- (f) el ámbito: un cambio **del proyecto** no avisa si la versión tiene su propio valor (el de la versión manda) y uno **de la versión** sí; en una versión sin balance, nada;
- (g) un balance que hoy no se puede evaluar (una curva obsoleta) no impide cambiar un K.

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import time
import unittest
from types import SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender import milestone_dump_h2 as h2
from tests.support import blender_ext
from tests.support.fake_layout import draw, operator_self

BALANCE = "res_compute_balance"
SET_PARAMETER, APPLY, PERCENTAGES = "geoblender.core_set_parameter", "geoblender.res_apply_swell", "geoblender.res_set_percentages"
CODE, PERIOD = "plan_a", "ene"
PLAN_NAME = f"Plan {CODE}"
K1, K2, KC = "res.unit.u1.swell", "res.unit.u2.swell", "res.unit.capa.arcilla.swell"
P_CALIZA, P_ARCILLA = "res.unit.capa.caliza.percent", "res.unit.capa.arcilla.percent"
SHARES = (0.5, 0.2, 0.5)
"""Lo que la prueba pone de cada estéril in situ **en proporción a la capacidad** del destino: ``x = 0,5·C`` de ``u1``, ``y = 0,2·C`` de ``u2`` y ``z = 0,5·C`` de la compuesta."""
BASE = {K1: 1.30, K2: 1.00, KC: 1.00, P_CALIZA: 60.0, P_ARCILLA: 40.0}
"""Los valores de partida: esponjado ``0,5·1,30 + 0,2·1,00 + 0,5·0,40·1,00 = 1,05·C`` (sobra el 5 % de ``C``)."""
HYPOTHESIS = "no se registra sin un motivo"
REASON = "Se ha medido el esponjado con el ensayo de la campaña de otoño"
FORBIDDEN = ("res.unit", "res.balance", "res_", "_m3", "DMP-", "balplan", "geoblender.", "{", "?")


class KWarningOpsTest(unittest.TestCase):
    """El proyecto del hito H2 de los destinos con una escombrera, la columna de materiales, una cubicación, el plan y el balance, para toda la clase."""

    @classmethod
    def setUpClass(cls) -> None:
        h2.DumpH2Test.setUpClass.__func__(cls)  # type: ignore[attr-defined]
        cls.commands = h2._module("bl.ui.commands")
        cls.panels = h2._module("bl.ui.dump_panels")
        cls.des_panels = h2._module("bl.ui.des_panels")
        cls.res_balance = h2._module("bl.ops.res_balance")
        cls.des_dump = h2._module("bl.ops.des_dump")
        cls.dump_card = h2._module("design.dump_card")
        cls.balance_card = h2._module("reserves.balance_card")
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}
        cls.build_balance()

    @classmethod
    def build_balance(cls) -> None:
        """La escombrera, la columna, la cubicación, el plan y el balance (con el déficit de partida)."""
        helper = cls()  # las ayudas del hito H2 son de instancia
        cls.des_panels.refresh_choices(cls.project)
        cls.des_panels.refresh_platform_choices(cls.project)
        cls.panels.refresh_choices(cls.project)
        form = {"name": h2.NAME_A, "kind": "exterior", "layer": h2.D1_LAYER, "name_field": "nombre", "profile": h2.PROFILE, "priority": 1, "start": cls.terrain["llano_a"], "spill": "0", "closing": "capacity",
                "metric": "exact", "in_steps": False}
        with mock.patch.object(cls.des_dump, "_call_panel", return_value={"FINISHED"}):  # ``wm.call_panel`` no se puede en ``blender -b``
            assert bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", **form) == {"FINISHED"}
            assert bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", confirm=True, in_steps=False) == {"FINISHED"}
        with cls.project.read() as conn:
            facts = cls.dump_card.read_dump_facts(conn, helper.operation_uid(h2.FIRST))
        cls.capacity = float(facts.figures["capacity_m3"])
        cls.write_materials()
        cls.volumes = {unit: round(share * cls.capacity, 1) for unit, share in zip(("u1", "u2", "capa"), SHARES, strict=True)}
        helper.write_cubication(h2.SOURCES[PERIOD], cls.volumes)
        helper.make_plan(CODE, (PERIOD,), ((PERIOD, h2.FIRST),), h2.SHOWN, h2.SOURCES)
        cls.panels.refresh_fills(cls.project)
        assert bpy.ops.geoblender.res_compute_balance("EXEC_DEFAULT", plan=CODE, in_steps=False) == {"FINISHED"}
        assert bpy.ops.geoblender.res_compute_balance("EXEC_DEFAULT", confirm=True, in_steps=False) == {"FINISHED"}

    @classmethod
    def write_materials(cls) -> None:
        """La columna (``u1`` y ``u2`` estériles, la compuesta ``capa`` de caliza útil y arcilla estéril, ``fin`` útil) con los K y los porcentajes de partida como parámetros del proyecto (HIPÓTESIS)."""
        materials, ref = cls.materials, lambda name: cls.rsurfaces.SurfaceRef(dataset=f"base_{name}")  # noqa: E731
        units = [materials.Unit("u1", "u1", "natural", "waste", "in_situ", ref("u1")), materials.Unit("u2", "u2", "natural", "waste", "in_situ", ref("u2")),
                 materials.Unit("capa", "Capa útil", "compound", None, "in_situ", ref("capa"), components=(materials.Component("caliza", "Caliza", "useful"), materials.Component("arcilla", "Arcilla", "waste"))),
                 materials.Unit("fin", "Fin", "natural", "useful", "in_situ", None)]
        with cls.project.write_transaction() as conn:
            store = cls.core_params.ParameterStore(cls.project)
            for key, value in BASE.items():
                store.create(conn, key, value, kind="HIPÓTESIS", reason=h2.REASON, **h2.BY_HAND)
        handle = cls.operations.begin_operation(cls.project, cls.rprov.EDIT_MATERIALS, settings={"units": len(units)}, executor="blender")
        cls.res_store.save_materials(cls.project, handle, materials.MaterialColumn(tuple(units)))

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        patcher = mock.patch.object(self.des_dump, "_call_panel", return_value={"FINISHED"})  # ``wm.call_panel`` no se puede en ``blender -b``
        patcher.start()
        self.addCleanup(patcher.stop)

    # --- Ayudas -------------------------------------------------------------------------------

    def set_params(self, values: dict[str, float], *, version: Any = None) -> None:
        """Fija en el proyecto (o en la versión) los valores de partida de una prueba, como los dejaría una persona con motivo."""
        store = self.core_params.ParameterStore(self.project)
        with self.project.write_transaction() as conn:
            for key, value in values.items():
                try:
                    store.change(conn, key, value=value, reason=h2.REASON, version=None if version is None else version.uid)
                except self.core_params.ParamError as exc:
                    if exc.code != "core.param_unchanged":
                        raise

    def value(self, key: str, version: Any = None) -> float:
        record = self.core_params.ParameterStore(self.project).get(key, version=None if version is None else version.uid)
        assert record is not None
        return float(record.value)

    def history_reasons(self, key: str) -> list[str | None]:
        return [item.reason for item in self.core_params.ParameterStore(self.project).history(key)]

    def database(self) -> tuple[Any, ...]:
        """Lo que se vería en el proyecto (operaciones, datos y parámetros con su historial)."""
        return (self.rows("SELECT uid, status FROM gb_operation ORDER BY rowid"), self.rows("SELECT uid, status, content_sha256 FROM gb_dataset ORDER BY rowid"),
                self.rows("SELECT key, scope, value FROM gb_parameter ORDER BY rowid"), self.rows("SELECT parameter_uid, rev, reason FROM gb_parameter_history ORDER BY rowid"))

    def swollen(self, k1: float, k2: float, kc: float, arcilla: float) -> float:
        """El estéril esponjado del periodo a mano: ``x·K1 + y·K2 + z·p·Kc`` (``p`` en tanto por uno)."""
        return self.volumes["u1"] * k1 + self.volumes["u2"] * k2 + self.volumes["capa"] * arcilla / 100.0 * kc

    def deficit(self, k1: float, k2: float, kc: float, arcilla: float) -> float:
        return max(0.0, self.swollen(k1, k2, kc, arcilla) - self.capacity)

    def amount(self, value: float) -> str:
        return str(self.i18n.format_number(value, 1))

    def alerts(self, shown: Any) -> list[str]:
        return [item.text for item in shown.items if item.kind == "label" and item.alert and item.text]

    def parameter_dialog(self, key: str, value: str, **values: Any) -> Any:
        """El «Cambiar parámetro…» del K ``key`` con el valor tecleado, dibujado con el proyecto de verdad (el que abre ``core_set_parameter``)."""
        cls = self.commands.registered_class(SET_PARAMETER)
        shown = {"key": key, "value": value, "unit": "", "kind": "HIPOTESIS", "source": "", "source_kind": "DOCUMENT", "decided_by": h2.PERSON, "decided_at": "", "reason": "", "from_figure_uid": "",
                 "scope": "PROJECT"}
        return cls, operator_self(cls, **{**shown, **values})

    def refused(self, call: Any, text: str, **values: Any) -> None:
        """La orden se niega diciendo ``text`` y **no escribe nada** (un error de informe sale de ``bpy.ops`` como excepción)."""
        before = self.database()
        with self.assertRaises(RuntimeError) as caught:
            call(**values)
        self.assertIn(text, str(caught.exception))
        self.assertEqual(self.database(), before, "lo que se rechaza no escribe nada")

    # --- a: el diálogo del K ----------------------------------------------------------------------

    def test_a_a_k_that_closes_the_balance_shows_the_notice_before_accepting_with_the_old_value_the_new_one_and_the_effect(self) -> None:
        """RF-031-14, UI-15, UI-25 (T32): con el balance de un periodo que sobra el 5 % de la capacidad (K1 = 1,30), el «Cambiar parámetro…» del K de ``u1`` con el valor 1,15 (esponjado 0,975·C: **cabe**) enseña el
        aviso **antes de aceptar**, en alerta, con el balance, el parámetro por su nombre, 1,3, 1,15 y **el efecto: lo que sobraba (la cuenta a mano)**; con 1,25 (1,025·C: sigue sobrando) **no avisa**; dibujar no
        escribe nada y el balance no se vuelve a leer mientras no cambia lo tecleado (UI-14)."""
        self.set_params(BASE)
        before = self.database()
        wanted = self.deficit(1.30, 1.00, 1.00, 40.0)
        self.assertGreater(wanted, 0.0)
        self.assertAlmostEqual(wanted, 0.05 * self.capacity, delta=1e-3 * self.capacity)
        self.assertEqual(self.deficit(1.15, 1.00, 1.00, 40.0), 0.0)
        cls, owner = self.parameter_dialog(K1, "1,15")
        with mock.patch.object(self.res_ops, "balance_hypotheses", wraps=self.res_ops.balance_hypotheses) as lookup:
            started = time.perf_counter()
            cls.draw(owner, bpy.context)
            spent = time.perf_counter() - started
            print(f"T32: leer el balance de una escombrera y evaluar el K al dibujar el diálogo: {spent * 1000:.1f} ms")
            self.assertLess(spent, 1.0, "dibujar el diálogo lee el balance una vez: ≪ 1 s con un balance (la medida, en T33)")
            alerts = self.alerts(owner.layout)
            text = " ".join(alerts)
            self.assertTrue(alerts, "el aviso está")
            for needed in (PLAN_NAME, "u1", "1,3", "1,15", self.amount(wanted), "m³", "de déficit a cierre", "Una hipótesis cerraría"):
                self.assertIn(needed, text)
            for forbidden in FORBIDDEN:
                self.assertNotIn(forbidden, text, f"UI-08: «{text}»")
            prop = [index for index, item in enumerate(owner.layout.items) if item.kind == "prop" and item.target == "reason"]
            self.assertLess([index for index, item in enumerate(owner.layout.items) if item.alert and item.kind == "label"][0], prop[0], "antes del motivo")
            cls.draw(owner, bpy.context)
            cls.draw(owner, bpy.context)
            self.assertEqual(lookup.call_count, 1, "el mismo valor no vuelve a leer el balance (UI-14)")
            owner.value = "1,25"
            owner.layout = type(owner.layout)()
            cls.draw(owner, bpy.context)
            self.assertEqual(self.alerts(owner.layout), [], "1,25 no cierra el balance: sin aviso")
            self.assertEqual(lookup.call_count, 2)
        self.assertEqual(self.database(), before, "dibujar el diálogo no escribe nada")
        self.assertEqual(self.value(K1), 1.30)

    # --- b: sin motivo no se escribe nada; con motivo, el historial -------------------------------

    def test_b_without_a_reason_nothing_is_written_and_with_one_it_stays_in_the_history_and_the_balance_is_stale(self) -> None:
        """RF-031-13, RF-031-14, H-22 (T32): aceptar el K que cierra el balance **sin motivo** (vacío o en blanco) se rechaza diciendo el parámetro, 1,3, 1,15 y el efecto, y **no cambia nada** (ni el valor ni
        el historial ni una operación); con motivo se registra (1,15, con su motivo en el historial de la 008) y el balance queda **obsoleto con su causa**."""
        self.set_params(BASE)
        wanted = self.deficit(1.30, 1.00, 1.00, 40.0)
        for blank in ("", "   "):
            with self.subTest(motivo=repr(blank)):
                self.refused(bpy.ops.geoblender.core_set_parameter, HYPOTHESIS, key=K1, value="1,15", reason=blank)
                self.assertEqual(self.value(K1), 1.30)
        with self.assertRaises(RuntimeError) as caught:
            bpy.ops.geoblender.core_set_parameter(key=K1, value="1,15", reason="")
        text = str(caught.exception)
        for needed in ("u1", "1,3", "1,15", self.amount(wanted)):
            self.assertIn(needed, text)
        reasons = self.history_reasons(K1)
        self.assertEqual(bpy.ops.geoblender.core_set_parameter(key=K1, value="1,15", reason=REASON), {"FINISHED"})
        self.assertEqual(self.value(K1), 1.15)
        self.assertEqual(self.history_reasons(K1), [*reasons, REASON], "el motivo consta en la procedencia (H-22)")
        with self.project.read() as conn:
            balance = self.balance_card.read_plan_balance(conn, self.v01.uid, CODE)
        self.assertIsNotNone(balance)
        self.assertTrue(balance.stale_cause, "el K deja obsoleto el balance con su causa (RF-031-13)")

    # --- c: lo que no cierra no avisa ---------------------------------------------------------------

    def test_c_a_k_that_does_not_close_the_balance_asks_nothing_more_than_the_reason_of_the_008(self) -> None:
        """RF-031-14 (T32): un K que no cruza el cierre (1,30 → 1,25: sigue sobrando) no avisa ni pide más que lo de siempre: sin motivo, el error de la 008 (el de siempre, **no** el del aviso) y no
        cambia nada; con motivo, se registra."""
        self.set_params(BASE)
        self.assertGreater(self.deficit(1.25, 1.00, 1.00, 40.0), 0.0)
        before = self.database()
        with self.assertRaises(RuntimeError) as caught:
            bpy.ops.geoblender.core_set_parameter(key=K1, value="1,25", reason="")
        self.assertNotIn(HYPOTHESIS, str(caught.exception), "no es el aviso de la hipótesis")
        self.assertEqual(self.database(), before)
        self.assertEqual(bpy.ops.geoblender.core_set_parameter(key=K1, value="1,25", reason=REASON), {"FINISHED"})
        self.assertEqual(self.value(K1), 1.25)
        self.set_params({K1: 1.30})
        before = self.database()
        density = "res.unit.u1.density"  # la densidad no es una hipótesis del balance
        cls, owner = self.parameter_dialog(density, "1,9")
        with mock.patch.object(self.res_ops, "balance_hypotheses") as lookup:
            cls.draw(owner, bpy.context)
        self.assertEqual(lookup.call_count, 0, "una densidad no mira el balance")
        self.assertEqual(self.alerts(owner.layout), [])
        self.assertEqual(self.database(), before)

    # --- d: «Aplicar a todas» -----------------------------------------------------------------------

    def test_d_apply_to_all_shows_the_notice_of_the_k_it_gives_the_other_units_and_without_a_reason_writes_nothing(self) -> None:
        """RF-031-14, UI-15 (T32): con K1 = 1,10, K2 = 1,40 y el de la arcilla 1,10 el estéril esponjado es ``0,5·1,10 + 0,2·1,40 + 0,5·0,4·1,10 = 1,05·C``; «Aplicar a todas» el K de ``u1`` pone K2 = 1,10
        (0,99·C: **cabe**) y enseña **un solo aviso** (el de ``u2``, con 1,4, 1,1 y lo que sobraba) antes de aceptar; sin motivo no escribe nada; con él cambia el K y deja el motivo en el historial."""
        self.set_params({K1: 1.10, K2: 1.40, KC: 1.10, P_CALIZA: 60.0, P_ARCILLA: 40.0})
        wanted = self.deficit(1.10, 1.40, 1.10, 40.0)
        self.assertGreater(wanted, 0.0)
        self.assertEqual(self.deficit(1.10, 1.10, 1.10, 40.0), 0.0)
        cls = self.commands.registered_class(APPLY)
        owner = operator_self(cls, unit="u1", component="", scope="PROJECT", reason="", _shown="1,1")
        cls.draw(owner, bpy.context)
        alerts = self.alerts(owner.layout)
        text = " ".join(alerts)
        self.assertTrue(alerts)
        for needed in (PLAN_NAME, "u2", "1,4", "1,1", self.amount(wanted), "Una hipótesis cerraría"):
            self.assertIn(needed, text)
        self.assertNotIn("Capa útil", text, "el K de la arcilla no cambia: un solo parámetro se avisa")
        self.refused(bpy.ops.geoblender.res_apply_swell, HYPOTHESIS, unit="u1", component="", scope="PROJECT", reason="")
        self.assertEqual(self.value(K2), 1.40)
        reasons = self.history_reasons(K2)
        self.assertEqual(bpy.ops.geoblender.res_apply_swell(unit="u1", component="", scope="PROJECT", reason=REASON), {"FINISHED"})
        self.assertEqual(self.value(K2), 1.10)
        self.assertEqual(self.history_reasons(K2), [*reasons, REASON])

    # --- e: «Porcentajes…» --------------------------------------------------------------------------

    def test_e_the_percentages_dialog_shows_the_notice_of_the_shares_and_without_a_reason_writes_nothing(self) -> None:
        """RF-031-14, RF-011-15, UI-15 (T32): con K1 = K2 = 1,00 y K de la arcilla 1,20 y la arcilla al 60 % el esponjado es ``0,5 + 0,2 + 0,5·0,6·1,20 = 1,06·C`` (sobra); «Porcentajes…» con la arcilla al 40 %
        (0,94·C: **cabe**) enseña el aviso del componente **estéril** (la arcilla, 60 % → 40 %) antes de aceptar; sin motivo no escribe nada; con él cambia los dos porcentajes; unos que no suman 100 se rechazan
        como siempre (sin avisar)."""
        self.set_params({K1: 1.00, K2: 1.00, KC: 1.20, P_CALIZA: 40.0, P_ARCILLA: 60.0})
        wanted = self.deficit(1.00, 1.00, 1.20, 60.0)
        self.assertGreater(wanted, 0.0)
        self.assertEqual(self.deficit(1.00, 1.00, 1.20, 40.0), 0.0)
        cls = self.commands.registered_class(PERCENTAGES)
        shares = [SimpleNamespace(code="caliza", name="Caliza", value="60"), SimpleNamespace(code="arcilla", name="Arcilla", value="40")]
        base = {"unit": "capa", "values": shares, "kind": "ADOPTADO", "source": "Informe de geología", "source_kind": "DOCUMENT", "decided_by": h2.PERSON, "reason": "", "scope": "PROJECT", "_shown": "Capa útil"}
        shown = draw(cls, bpy.context, **base)
        alerts = self.alerts(shown)
        text = " ".join(alerts)
        self.assertTrue(alerts)
        for needed in (PLAN_NAME, "Capa útil ▸ Arcilla", "60 %", "40 %", self.amount(wanted), "Una hipótesis cerraría"):
            self.assertIn(needed, text)
        with mock.patch.object(self.res_ops, "balance_hypotheses") as lookup:
            incomplete = [SimpleNamespace(code="caliza", name="Caliza", value="70"), SimpleNamespace(code="arcilla", name="Arcilla", value="40")]
            self.assertEqual(self.alerts(draw(cls, bpy.context, **{**base, "values": incomplete})), [], "unos porcentajes que no suman 100 no se avisan")
        self.assertEqual(lookup.call_count, 0, "…ni se mira el balance")
        given = {"unit": "capa", "kind": "ADOPTADO", "source": "Informe de geología", "source_kind": "DOCUMENT", "decided_by": h2.PERSON, "scope": "PROJECT"}
        values = [{"code": "caliza", "name": "Caliza", "value": "60"}, {"code": "arcilla", "name": "Arcilla", "value": "40"}]
        self.refused(bpy.ops.geoblender.res_set_percentages, HYPOTHESIS, values=values, reason="", **given)
        self.assertEqual((self.value(P_CALIZA), self.value(P_ARCILLA)), (40.0, 60.0))
        self.refused(bpy.ops.geoblender.res_set_percentages, "suman 110,00 %", values=[{"code": "caliza", "name": "Caliza", "value": "70"}, {"code": "arcilla", "name": "Arcilla", "value": "40"}],
                     reason=REASON, **given)
        self.assertEqual(bpy.ops.geoblender.res_set_percentages(values=values, reason=REASON, **given), {"FINISHED"})
        self.assertEqual((self.value(P_CALIZA), self.value(P_ARCILLA)), (60.0, 40.0))
        self.assertEqual(self.history_reasons(P_ARCILLA)[-1], REASON)

    # --- f: el ámbito ---------------------------------------------------------------------------------

    def test_f_the_scope_decides_whether_the_balance_of_the_version_changes(self) -> None:
        """RF-031-14, RF-009-29 (T32): un cambio **del proyecto** no cierra el balance de una versión que tiene su **propio** K (manda el de la versión): sin aviso; el cambio **de la versión** sí; y en una
        versión **sin balance** nada avisa. La versión activa se restaura."""
        self.set_params(BASE)
        self.set_params({K1: 1.30}, version=self.v01)  # V01 tiene su propio K
        try:
            cls, owner = self.parameter_dialog(K1, "1,15", scope="PROJECT")
            cls.draw(owner, bpy.context)
            self.assertEqual(self.alerts(owner.layout), [], "el del proyecto no pesa en V01: tiene el suyo")
            cls, owner = self.parameter_dialog(K1, "1,15", scope="VERSION")
            cls.draw(owner, bpy.context)
            self.assertTrue(self.alerts(owner.layout), "el de la versión sí")
            self.refused(bpy.ops.geoblender.core_set_parameter, HYPOTHESIS, key=K1, value="1,15", reason="", scope="VERSION")
            assert bpy.ops.geoblender.core_set_active_version(version_uid=self.v02.uid) == {"FINISHED"}
            cls, owner = self.parameter_dialog(K1, "1,15", scope="PROJECT")
            cls.draw(owner, bpy.context)
            self.assertEqual(self.alerts(owner.layout), [], "V02 no tiene balance")
        finally:
            assert bpy.ops.geoblender.core_set_active_version(version_uid=self.v01.uid) == {"FINISHED"}

    # --- g: lo que hoy no se puede evaluar -------------------------------------------------------------

    def test_g_a_balance_that_cannot_be_evaluated_today_does_not_stop_a_change_of_k(self) -> None:
        """RF-031-14 (T32): un balance que hoy no se puede preparar (la curva de su destino, obsoleta) **no se evalúa**: no avisa y **no impide** cambiar el K (el recálculo, A, lo dirá); el error del dominio no
        sale en el diálogo."""
        self.set_params(BASE)
        with mock.patch.object(h2._module("reserves.balance_store"), "prepare_balance", side_effect=h2._module("reserves.messages").ResError("res.balance_curve_missing", obj="Balance", field="destino", value="x",
                                                                                                                                                  balance="x", dump="x")):
            cls, owner = self.parameter_dialog(K1, "1,15")
            cls.draw(owner, bpy.context)
            self.assertEqual(self.alerts(owner.layout), [])
            self.assertEqual(bpy.ops.geoblender.core_set_parameter(key=K1, value="1,15", reason=REASON), {"FINISHED"})
        self.assertEqual(self.value(K1), 1.15)


for _name, _value in vars(h2.DumpH2Test).items():  # el proyecto y las ayudas del hito H2, sin sus pruebas (que no se repiten)
    if not _name.startswith(("test_", "__")) and _name not in vars(KWarningOpsTest) and _name not in ("setUp", "_abc_impl"):
        setattr(KWarningOpsTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
