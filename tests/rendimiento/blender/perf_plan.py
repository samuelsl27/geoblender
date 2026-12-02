# SPDX-License-Identifier: GPL-3.0-or-later
"""La tabla de la cubicación por fase, avance, banco y material dentro de Blender (spec 022, T45; RNF-022-04; plan 022 §7.3, ``tests/rendimiento/blender``), con la forma de ``perf_res.py`` (011,
RNF-011-05), de la que reutiliza el proyecto de §2.2, la orden real y los ayudantes de medida.

Se ejecuta con ``tools/check.py --rendimiento`` (o, a mano, con ``tools/run_blender_tests.py -- --carpeta tests/rendimiento/blender --patron "perf_plan.py"``). Imprime su cifra en una línea
«RNF-022-04: …» con el equipo y el espacio libre del disco, y la compara con su presupuesto, sin relajarlo.

**Datos** (``tests/support/res_perf.py``; se generan aquí, no se versionan y se borran al terminar): el proyecto de §2.2 de la 011 (la rejilla de 1.960 × 1.610 celdas de 1 m, la partida, la final,
las bases y los espesores de las unidades como rejillas del proyecto) con los dominios de ``res_perf.domain_rings`` importados con el papel «dominios», la columna de 10 materiales y sus parámetros
sintéticos (HIPÓTESIS; D-8) y **30 bancos**: «Por unidad, fase y banco…» (``geoblender.res_compute_volume_breakdown``) da la tabla de volúmenes por fase y avance, banco y material y sus toneladas,
que es lo que lee «Cubicar por fase y banco» (RF-022-28: la 022 la abre con la última partición).

**Dos lecturas de «tabla de 18.000 filas (10 fases × 6 avances × 30 bancos × 10 materiales)»** (RNF-022-04), porque la tabla de la 011 presenta **≈ 4,9 filas por cada volumen por dominio, banco y
material** (el volumen, las toneladas y sus relaciones: 6.000 volúmenes dan ≈ 30.000 filas):

- :class:`RowsTest`, **18.000 filas**: 12 fases-avance × 30 bancos × 10 materiales = 3.600 volúmenes, ≈ 17.700 filas presentadas.
- :class:`CombinationsTest`, **18.000 combinaciones** (la cuenta literal de la spec): 60 fases-avance (10 × 6) × 30 bancos × 10 materiales = 18.000 volúmenes, ≈ 88.600 filas presentadas.

En las dos: abrir la ventana (la orden, el temporizador que pide su dibujo tras cubicar y pulsarla en la lista) y cada cambio de filtro ≤ 0,5 s; cada redibujo ≤ 5 ms (con un *layout* nulo,
``perf_ui_draw_cost.NullLayout``: se mide el Python de Geoblender). **El presupuesto de abrir con las 18.000 combinaciones (≈ 88.600 filas presentadas) es el de la spec 0.4** (RNF-022-04, DIFF-022e,
decidido por Samuel el 28/11/2026): **≤ 2 s** (:data:`OPENING_BUDGET_S`); filtrar ≤ 0,5 s y redibujar ≤ 5 ms. La prueba de las combinaciones exige los tres con :func:`res_perf.budget_problems`
y **falla** si alguno pasa (p. ej. abrir con 2,1 s); la de las 18.000 filas, una lectura más pequeña, sigue exigiendo ≤ 0,5 s a todo (sin relajar).

En ``blender -b`` no corren ni el bucle de eventos ni los temporizadores: la prueba hace de ventana y de temporizador; ``wm.call_panel`` (que en ``-b`` cierra Blender) se sustituye.
"""

from __future__ import annotations

import functools
import gc
import statistics
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import bpy

from tests.rendimiento.blender import perf_res as base
from tests.rendimiento.blender.perf_ui_draw_cost import NullLayout
from tests.support import blender_ext
from tests.support import res_perf as data
from tests.support.trees import remove_tree

BENCHES = data.BENCHES
MATERIALS = data.UNITS_TABLE
PANEL_BUDGET_S = base.PANEL_BUDGET_S  # 0,5 s: abrir y filtrar
REDRAW_BUDGET_S = base.REDRAW_BUDGET_S  # 5 ms: cada redibujo
OPENING_BUDGET_S = 2.0
"""RNF-022-04 (0.4, DIFF-022e): abrir la ventana con las 18.000 combinaciones (≈ 88.600 filas presentadas) ≤ 2 s. Es el presupuesto de la spec, no una cifra medida con margen."""
OPENINGS = base.OPENINGS
DRAWS = base.DRAWS
MACHINE = base.MACHINE
number = base.number
ms = base.ms
count = base.count
report = base.report


def setUpModule() -> None:
    blender_ext.release()
    blender_ext.load_file()
    blender_ext.enable()
    i18n = base._module("core.i18n")
    unittest.addModuleCleanup(i18n.set_language, i18n.language())
    i18n.set_language("es")


def tearDownModule() -> None:
    blender_ext.load_file()
    blender_ext.release()


class TableCase(base._ResCase):
    """La mezcla de las dos lecturas: el proyecto de §2.2 con ``COLUMNS`` × ``GRID_ROWS`` dominios en disco local (se construye al empezar la clase, unos 20 s, y se borra al acabar)."""

    COLUMNS = 0
    GRID_ROWS = 0
    TABLE = "Tabla del plan"
    OTHER = "Sin repartos"
    folder: Path
    built: base.Built
    table_rows: tuple[int, int]

    @classmethod
    def domains(cls) -> int:
        return cls.COLUMNS * cls.GRID_ROWS

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-022-t45-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        cls.addClassCleanup(lambda: base._module("bl.scene.project_session").close())
        rings = functools.partial(data.domain_rings, cls.COLUMNS, cls.GRID_ROWS)
        with mock.patch.object(data, "domain_rings", rings):
            cls.built = base.build(cls.folder / "proyectos", cls.folder / "fuentes", data.labels(data.UNITS_TABLE))
        project = cls.ps.current()
        base.use_column(project, data.UNITS_TABLE)
        cls.panels.refresh_choices(project, cls.built.version_uid)
        start, final = base._grid_name(data.START), base._grid_name(data.FINAL)
        assert bpy.ops.geoblender.res_compute_volume_breakdown(
            name=cls.TABLE, start=start, final=final, domains_layer=cls.built.domains, domains_field=data.FIELD, bench_height=number(cls.built.bench_m, 1),
            bench_anchor=number(base.ANCHOR_M, 0), by_units=True) == {"FINISHED"}
        assert bpy.ops.geoblender.res_compute_volume_between_surfaces(name=cls.OTHER, start=start, final=final, difference_grid=False) == {"FINISHED"}
        cls.table_rows = (base.table_rows("res_vol_tabla_del_plan"), base.table_rows("res_ton_tabla_del_plan"))

    def choose(self, name: str) -> float:
        """Pulsa ``name`` en la lista de la ventana (``cubication_index``); lo que tardó."""
        view = self.panels.view()
        index = [item.name for item in view.cubications].index(name)
        took, _ = base._timed(lambda: setattr(view, "cubication_index", index))
        self.assertEqual(view.rows_of, name)
        return took

    def measure(self) -> tuple[dict[str, list[float]], list[float], str]:
        """Abrir la ventana de las tres maneras, cada cambio de filtro y los redibujos: los tiempos por manera, los de los redibujos y la línea de cifras (sin el presupuesto)."""
        panels = self.panels
        view = panels.view()
        table = base._module("reserves.table")
        times: dict[str, list[float]] = {}
        for _ in range(OPENINGS):
            gc.collect()
            took, result = base._timed(lambda: bpy.ops.geoblender.res_show_volumetrics("EXEC_DEFAULT", cubication=self.TABLE))
            self.assertEqual(result, {"FINISHED"})
            times.setdefault("abrir la ventana (la orden)", []).append(took)
        self.call_panel.assert_called_with(panels.VOLUMETRICS_PANEL)
        self.assertEqual(view.rows_of, self.TABLE)
        shown = panels._VOLUMETRICS.table
        combos = {(row[0], row[1], row[2]) for row in shown.rows if row[3] == "volume_m3" and row[2] is not None and row[1] is not None
                  and row[0] not in (table.ALL_DOMAINS, table.OUTSIDE_DOMAINS)}
        self.assertEqual(len(combos), self.domains() * BENCHES * MATERIALS)
        for _ in range(OPENINGS):  # tras cubicar: la orden lo deja elegido y la ventana lo lee
            panels.show_later(self.TABLE)
            gc.collect()
            took, interval = base._timed(panels.volumetrics_tick)
            self.assertIsNone(interval)
            self.assertEqual(view.rows_of, self.TABLE)
            times.setdefault("abrirla tras cubicar (su temporizador)", []).append(took)
        for _ in range(OPENINGS):  # pulsarla en la lista, viniendo de otra
            self.choose(self.OTHER)
            gc.collect()
            times.setdefault("pulsarla en la lista", []).append(self.choose(self.TABLE))
        filters = (("una fase y avance", "domain_filter", "D3"), ("un banco", "bench_filter", "B10"), ("un material", "unit_filter", "U4"),
                   ("cualquier fase y avance", "domain_filter", panels.FILTER_ANY), ("cualquier banco", "bench_filter", panels.FILTER_ANY),
                   ("cualquier material", "unit_filter", panels.FILTER_ANY), ("las relaciones", "quantities", "RATIOS"), ("todos los datos", "quantities", "ALL"))
        for label, prop, value in filters:
            gc.collect()
            took, _ = base._timed(lambda prop=prop, value=value: setattr(view, prop, value))
            times[f"filtrar por {label}"] = [took]
        passed = len(view.rows) + view.rows_more
        self.assertEqual(len(view.rows), panels.ROWS_SHOWN)
        self.assertGreater(view.rows_more, 0)
        self.assertEqual(len(panels.domain_filter_items(view, None)), 2 + self.domains() + 1)
        self.assertEqual(len(panels.bench_filter_items(view, None)), 2 + BENCHES)
        self.assertEqual(len(panels.unit_filter_items(view, None)), 2 + MATERIALS)
        self.assertFalse(panels.volumetrics_is_old(self.ps.current(), self.built.version_uid))
        layout = NullLayout()
        rows_list = panels.GEOBLENDER_UL_res_rows
        cubications_list = panels.GEOBLENDER_UL_res_cubications
        visible = [view.rows[index] for index in range(panels.TABLE_ROWS)]
        listed = [view.cubications[index] for index in range(min(panels.CUBICATION_ROWS, len(view.cubications)))]
        context = bpy.context

        def redraw() -> None:
            panels.draw_volumetrics(layout, context, popover=True)
            for row in visible:
                rows_list.draw_item(None, context, layout, view, row, 0, view, "row_index")
            for item in listed:
                cubications_list.draw_item(None, context, layout, view, item, 0, view, "cubication_index")

        draws = [base._timed(redraw)[0] for _ in range(DRAWS)]
        self.assertFalse(bpy.app.timers.is_registered(panels.volumetrics_tick))
        text = (f"la ventana de la cubicación con la tabla de {self.domains()} fases-avance × {BENCHES} bancos × {MATERIALS} materiales ({count(len(combos))} volúmenes por fase y avance, banco y "
                f"material; {count(len(shown.rows))} filas presentadas de {count(self.table_rows[0])} + {count(self.table_rows[1])} de sus tablas; con «cualquiera» en los tres filtros, "
                f"{count(passed)} filas, de las que se presentan {count(panels.ROWS_SHOWN)}; {MACHINE}): "
                + ", ".join(f"{label} {number(max(found))} s" + (f" (mediana {number(statistics.median(found))} de {len(found)})" if len(found) > 1 else "") for label, found in times.items())
                + f"; redibujar el panel con {panels.TABLE_ROWS} filas de la tabla y {len(listed)} de la lista, {DRAWS} veces: mediana {ms(statistics.median(draws), 3)} ms, máximo "
                f"{ms(max(draws), 3)} ms (presupuesto {ms(REDRAW_BUDGET_S, 0)} ms); {base.free_space(self.built.root)}")
        return times, draws, text


class RowsTest(TableCase):
    """RNF-022-04, lectura de **18.000 filas**: 12 fases-avance × 30 bancos × 10 materiales (≈ 17.700 filas presentadas)."""

    COLUMNS = 4
    GRID_ROWS = 3

    def test_panel_with_eighteen_thousand_rows(self) -> None:
        """RNF-022-04 (RF-022-28; RF-011-23): la ventana de la cubicación con una tabla de ≈ 18.000 filas (12 fases-avance × 30 bancos × 10 materiales y sus toneladas): abrirla (la orden de la
        ventana, el temporizador que pide su dibujo tras cubicar y pulsarla en la lista) y cada cambio de filtro (fase, banco, material, «cualquiera», las relaciones y vuelta al total) ≤ 0,5 s;
        cada redibujo (el panel con la fila elegida y las filas visibles de sus dos listas) ≤ 5 ms."""
        times, draws, text = self.measure()
        report(f"RNF-022-04: con {count(self.table_rows[0] + self.table_rows[1])} filas guardadas, {text} (presupuesto {number(PANEL_BUDGET_S, 1)} s)")
        self.assertLessEqual(max(max(found) for found in times.values()), PANEL_BUDGET_S)
        self.assertLessEqual(max(draws), REDRAW_BUDGET_S)


class CombinationsTest(TableCase):
    """RNF-022-04, lectura de **18.000 combinaciones**: 60 fases-avance (10 × 6) × 30 bancos × 10 materiales (≈ 88.600 filas presentadas)."""

    COLUMNS = 10
    GRID_ROWS = 6

    def test_panel_with_eighteen_thousand_combinations(self) -> None:
        """RNF-022-04 (DIFF-022e; RF-022-28; RF-011-23): la ventana de la cubicación con 18.000 volúmenes por fase y avance (10 fases × 6 avances), banco y material (≈ 88.600 filas presentadas):
        abrirla ≤ 2 s (:data:`OPENING_BUDGET_S`), cada cambio de filtro ≤ 0,5 s y cada redibujo ≤ 5 ms; falla si alguno pasa de su presupuesto."""
        times, draws, text = self.measure()
        openings = {label: found for label, found in times.items() if label.startswith(("abrir", "pulsar"))}
        filters = {label: found for label, found in times.items() if label not in openings}
        opening = max(max(found) for found in openings.values())
        filtering = max(max(found) for found in filters.values())
        measured = {"abrir": opening, "filtrar": filtering, "redibujar": max(draws)}
        budgets = {"abrir": OPENING_BUDGET_S, "filtrar": PANEL_BUDGET_S, "redibujar": REDRAW_BUDGET_S}
        problems = data.budget_problems(measured, budgets)
        report(f"RNF-022-04: con las 18.000 combinaciones y {count(self.table_rows[0] + self.table_rows[1])} filas guardadas, {text} (presupuestos de la spec 0.4: abrir {number(OPENING_BUDGET_S, 1)} s, "
               f"filtrar {number(PANEL_BUDGET_S, 1)} s, redibujar {ms(REDRAW_BUDGET_S, 0)} ms; lo más lento: abrir {number(opening)} s, filtrar {number(filtering)} s, redibujar {ms(max(draws), 3)} ms; "
               + ("cumple los tres)" if not problems else f"NO cumple: {', '.join(problems)})"))
        self.assertEqual(problems, [], "la ventana con 18.000 combinaciones pasa de su presupuesto (RNF-022-04)")


if __name__ == "__main__":
    unittest.main()
