# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que dibuja la vista previa del balance de tierras, sin dibujar (spec 031, T27; HU-031-3; RF-031-21, RF-031-15, RF-031-16, RF-031-10; UI-12, UI-31; plan 031 §5.5; HT-2).

``reserves.balance_preview`` es la función de dominio pura que reordena la ``BalanceTable`` de un plan para la leyenda de la vista previa: por periodo, **lo colocado y el déficit**, y por destino lo colocado
hasta el último periodo. **No calcula nada de minería** (todo lo dejó ``reserves.balance_place.balance``) **ni importa nada de** ``design`` (la lista cerrada ``reserves → design`` no se amplía). Los
oráculos son los **a mano** de CE-031-04 (``tests.support.dump_data``): tres periodos con una unidad de K = 1,2 (50.000, 100.000 y 30.000 m³ in situ) y tres destinos D1 (prioridad 1, 100.000 m³), D2 (2,
60.000) y D3 (3, 200.000, que abre en P3):

- P1 coloca 60.000 m³ en D1 y cabe; P2 coloca 100.000 (D1 40.000 y D2 60.000) y **sobran 20.000**, el déficit del periodo y el acumulado, con el K máximo 160.000/150.000 = 1,0667; P3 coloca 56.000 en D3 (36.000
  suyos y los 20.000 de arrastre) y el déficit acumulado vuelve a 0;
- al final, D1 lleva 100.000 de 100.000, D2 60.000 de 60.000 y D3 56.000 de 200.000 (le quedan 144.000);
- **sin K** de una unidad (RF-031-10) no hay déficit, ni K máximo, ni nada colocado: la leyenda lo dice y no se supone ninguno.
"""

from __future__ import annotations

import ast
import unittest
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR
from tests.unit.reserves.test_balance_table import single, table_of

preview = import_geoblender("reserves.balance_preview")

NAMES = {"P1": "Año 1", "P2": "Año 2", "P3": "Año 3"}
DUMPS = {"DMP-001": "Escombrera norte", "DMP-002": "Escombrera sur", "DMP-003": "Relleno del hueco"}
"""El código de los destinos de ``dump_data`` (D1, D2 y D3 en sus docstrings) y el nombre que les da la persona."""
K_TOLERANCE = 1e-6


def found_of() -> Any:
    table = table_of(dd.ce031_04(), names=NAMES)
    return preview.balance_preview(table, period_names=NAMES, dump_names=DUMPS, name="Balance del plan")


class PeriodsTest(unittest.TestCase):
    """RF-031-21, RF-031-15, RF-031-16: por periodo, lo colocado y el déficit."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.found = found_of()

    def test_a_each_period_has_what_was_placed_and_the_deficit_by_hand(self) -> None:
        """RF-031-16, CE-031-04: P1 coloca 60.000 y cabe; P2 coloca 100.000, **no cabe**: 20.000 m³ de déficit (el del periodo y el acumulado) y el K máximo del periodo 1,0667; P3 coloca 56.000 y el déficit
        acumulado vuelve a 0 (D3 abre): cabe. Cada periodo con su nombre, en el orden del plan."""
        rows = {item.period: item for item in self.found.periods}
        self.assertEqual([item.name for item in self.found.periods], ["Año 1", "Año 2", "Año 3"])
        self.assertEqual([item.placed_m3 for item in self.found.periods], [60_000.0, 100_000.0, 56_000.0])
        self.assertEqual([item.deficit_m3 for item in self.found.periods], [0.0, 20_000.0, 0.0])
        self.assertEqual([item.added_m3 for item in self.found.periods], [0.0, 20_000.0, 0.0])
        self.assertEqual([item.fits for item in self.found.periods], [True, False, True])
        self.assertLessEqual(abs(rows["P2"].kmax - 160_000.0 / 150_000.0), K_TOLERANCE)
        self.assertLessEqual(abs(rows["P3"].kmax - 2.0), K_TOLERANCE)

    def test_b_the_first_period_that_does_not_fit_is_said(self) -> None:
        """RF-031-16 (aviso temprano): ``first_deficit`` es el primer periodo con déficit (P2: «Año 2», sin esperar al final) y ``complete`` dice que el balance tiene todos sus K."""
        self.assertEqual(self.found.first_deficit, "P2")
        self.assertTrue(self.found.complete)
        self.assertEqual(self.found.name, "Balance del plan")

    def test_c_the_total_of_each_dump_is_what_it_got_by_the_last_period(self) -> None:
        """RF-031-21: por destino, lo colocado hasta el último periodo, su capacidad y lo que le queda: D1 100.000 de 100.000 (0 libres), D2 60.000 de 60.000, D3 56.000 de 200.000 (144.000 libres),
        por orden de prioridad y con su nombre."""
        totals = self.found.dumps
        self.assertEqual([(item.dump, item.name, item.priority) for item in totals], [("DMP-001", "Escombrera norte", 1), ("DMP-002", "Escombrera sur", 2), ("DMP-003", "Relleno del hueco", 3)])
        self.assertEqual([(item.placed_m3, item.capacity_m3, item.free_m3) for item in totals], [(100_000.0, 100_000.0, 0.0), (60_000.0, 60_000.0, 0.0), (56_000.0, 200_000.0, 144_000.0)])
        self.assertEqual(self.found.total("DMP-003").placed_m3, 56_000.0)
        with self.assertRaises(KeyError):
            self.found.total("DMP-009")

    def test_d_without_a_period_name_it_says_the_code_of_the_period_and_without_a_dump_name_its_code(self) -> None:
        """UI-08: sin nombres, el código del periodo de la tabla (el que le dio la persona al declararlo) y el del destino; nunca un texto inventado."""
        table = table_of(dd.ce031_04())
        bare = preview.balance_preview(table)
        self.assertEqual([item.name for item in bare.periods], ["P1", "P2", "P3"])
        self.assertEqual([item.name for item in bare.dumps], ["DMP-001", "DMP-002", "DMP-003"])


class WithoutKTest(unittest.TestCase):
    """RF-031-10: sin K de una unidad con volumen, nada de déficit ni de K máximo."""

    def test_a_a_balance_without_k_gives_no_deficit_no_kmax_and_nothing_placed(self) -> None:
        """RF-031-10: una unidad sin K (``None``) deja la tabla **sin déficit ni K máximo** (``None``) y sin nada colocado; la vista previa lo conserva tal cual (``fits`` ``None``, ``complete`` falso): nunca
        se supone un K ni se dibuja un 0 que parezca un balance que cabe."""
        table = table_of(single(2, (1000.0, 2000.0), None, 5000.0), k=None)
        found = preview.balance_preview(table)
        self.assertFalse(found.complete)
        self.assertEqual([(item.deficit_m3, item.added_m3, item.kmax, item.fits, item.placed_m3) for item in found.periods], [(None, None, None, None, 0.0)] * 2)
        self.assertEqual(found.first_deficit, "")
        self.assertEqual(found.dumps, ())


class ToleranceTest(unittest.TestCase):
    """El balance que cabe no enseña un déficit de coma flotante."""

    def test_a_a_residue_of_floating_point_is_not_a_deficit(self) -> None:
        """RF-031-15: un arrastre de 3e-12 m³ (el resto de una suma de coma flotante) no es un déficit: ``fits`` es verdadero; uno de 0,5 m³ sí lo es (es lo que se escribe, 1 m³ al redondear)."""
        table = table_of(single(1, (1000.0,), 1.0, 1000.0))
        self.assertTrue(preview.balance_preview(table).periods[0].fits)
        tight = table_of(single(1, (1000.5,), 1.0, 1000.0))
        self.assertFalse(preview.balance_preview(tight).periods[0].fits)
        self.assertAlmostEqual(preview.balance_preview(tight).periods[0].deficit_m3, 0.5, places=9)
        self.assertTrue(preview.fits(3e-12, 1000.0))
        self.assertFalse(preview.fits(0.5, 1000.0))


class PurityTest(unittest.TestCase):
    """La lista cerrada ``reserves → design`` no se amplía, y el módulo no escribe ni importa ``bl``."""

    def test_a_the_module_imports_nothing_of_design_nor_bl(self) -> None:
        """RF-031-21 (P-2, ADR-0035): ``reserves/balance_preview.py`` no importa nada de ``design`` (los módulos ``reserves/balance_*`` solo leen constantes de ``design.provenance``: ni eso hace falta aquí)
        ni de ``bl``, ``bpy`` o ``adapters``."""
        source = (EXTENSION_DIR / "reserves" / "balance_preview.py").read_text(encoding="utf-8")
        found: list[str] = []
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.ImportFrom):
                names = [(node.module or "").split(".")[0], *(alias.name for alias in node.names)]
            elif isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            else:
                continue
            found.extend(name for name in names if name in {"design", "bl", "bpy", "adapters", "workers", "mathutils", "gpu"})
        self.assertEqual(found, [])

    def test_b_the_table_does_not_change(self) -> None:
        """Solo lee: la tabla que se le da es la misma (sus filas y sus colocaciones, inmutables) antes y después."""
        table = table_of(dd.ce031_04(), names=NAMES)
        rows, placements = tuple(table.rows), tuple(table.placements)
        preview.balance_preview(table, period_names=NAMES, dump_names=DUMPS)
        self.assertEqual((tuple(table.rows), tuple(table.placements)), (rows, placements))


if __name__ == "__main__":
    unittest.main()
