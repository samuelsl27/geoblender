# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que se importa en pasos antes del primer cálculo de una pista (spec 017, RNF-017-06; spec 031, T53).

RNF-017-06: lo que hace Geoblender en cada llamada del hilo de Blender mientras calcula, ≤ 0,2 s. El primer «Calcular» de una sesión importaba el cálculo entero en la llamada que lo lanzaba
(``from ...design import steps``: más de 0,2 s de CPU). Ahora las tres órdenes de la 017 que calculan lo importan por pasos (``design.loading``): la lista
``loading.CALCULATION_MODULES`` va en orden de dependencias para que **cada paso importe un módulo y no más**. Este guardián, sin Blender y sobre el árbol sintáctico, comprueba que la lista es
justo lo que arrastra ``design.steps`` y no carga habilitar, que está en ese orden y que ninguna de las tres órdenes vuelve a importar ``design.steps`` de golpe. Si un módulo nuevo entra en lo que
arrastra ``design.steps``, el mensaje del fallo trae la lista corregida. Lo que hacen los pasos, en ``tests/unit/design/test_loading.py``; lo que tarda de verdad,
``tests/blender/milestone_road_steps.py``.
"""

from __future__ import annotations

import ast
import unittest
from collections.abc import Collection, Mapping, Sequence

from geoblender.design import loading
from tests.support.repo import tools_on_path
from tests.unit.architecture import test_lazy_registration as lazy

tools_on_path()

from gbtools.findings import format_findings  # noqa: E402

# La misma parte que las demás pruebas que pasan las reglas por la extensión: así la analizan una sola vez (spec 006, T47).
PART_AFFINITY = "reglas-extension"

TARGET = "design.steps"
ROAD_ORDERS = ("GEOBLENDER_OT_des_create_road", "GEOBLENDER_OT_des_road_access", "GEOBLENDER_OT_des_propose_road")


def pending(edges: Mapping[str, Collection[str]], enabled: Collection[str], target: str = TARGET) -> set[str]:
    """Lo que importar ``target`` importa además de lo que ya cargó habilitar (``enabled``)."""
    return set(lazy.reachable(edges, [target])) - set(enabled)


def in_order(edges: Mapping[str, Collection[str]], wanted: Collection[str]) -> list[str]:
    """``wanted`` con cada módulo detrás de los que importa (en profundidad, los hijos por su nombre)."""
    order: list[str] = []
    seen: set[str] = set()

    def visit(name: str) -> None:
        if name in seen:
            return
        seen.add(name)
        for child in sorted(edges.get(name, ())):
            if child in wanted:
                visit(child)
        order.append(name)

    for name in sorted(wanted):
        visit(name)
    return order


def too_early(edges: Mapping[str, Collection[str]], listed: Sequence[str], wanted: Collection[str]) -> list[str]:
    """Una línea por módulo de ``listed`` que importa otro de ``wanted`` que aún no ha pasado: su paso importaría los dos."""
    done: set[str] = set()
    found: list[str] = []
    for name in listed:
        found.extend(f"{name} importa {child}, que va después" for child in sorted(edges.get(name, ())) if child in wanted and child != name and child not in done)
        done.add(name)
    return found


def whole_imports(tree: ast.Module, class_name: str) -> list[int]:
    """Las líneas de la clase ``class_name`` que importan ``design.steps`` de golpe."""
    found = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return sorted(node.lineno for node in ast.walk(found)
                  if isinstance(node, ast.ImportFrom) and node.module == "design" and any(alias.name == "steps" for alias in node.names))


def loads_in_steps(tree: ast.Module, class_name: str) -> bool:
    """Si la clase ``class_name`` llama a ``calculation_steps``."""
    found = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "calculation_steps" for node in ast.walk(found))


class CalculationLoadingTest(unittest.TestCase):
    def graph(self) -> tuple[dict[str, set[str]], set[str]]:
        modules, findings = lazy.extension_modules()
        self.assertEqual(findings, [], "\n" + format_findings(findings))
        edges, _lines = lazy.imports._import_graph(modules)
        return edges, set(lazy.loaded_by_registering(modules))

    def test_the_list_is_what_design_steps_drags_in_after_enabling(self) -> None:
        """RNF-017-06 (spec 017), spec 031 T53: la lista de lo que se importa en pasos es **justo** lo que importar ``design.steps`` añade a lo que cargó habilitar, sin repetidos: nada queda para
        la llamada que importa ``design.steps`` al final."""
        edges, enabled = self.graph()
        wanted = pending(edges, enabled)
        listed = list(loading.CALCULATION_MODULES)
        hint = "\nCALCULATION_MODULES de design/loading.py debería ser:\n" + " ".join(f'"{name}",' for name in in_order(edges, wanted))
        self.assertEqual(sorted(wanted - set(listed)), [], "faltan" + hint)
        self.assertEqual(sorted(set(listed) - wanted), [], "sobran" + hint)
        self.assertEqual(len(listed), len(set(listed)), "repetidos" + hint)

    def test_each_step_of_the_list_imports_one_module(self) -> None:
        """RNF-017-06 (spec 017), spec 031 T53: cada módulo de la lista va **detrás** de los que importa, así que su paso lo importa a él y no arrastra otro; el último es ``design.steps``."""
        edges, enabled = self.graph()
        wanted = pending(edges, enabled)
        hint = "\nCALCULATION_MODULES de design/loading.py debería ser:\n" + " ".join(f'"{name}",' for name in in_order(edges, wanted))
        self.assertEqual(too_early(edges, loading.CALCULATION_MODULES, wanted), [], hint)
        self.assertEqual(loading.CALCULATION_MODULES[-1], TARGET)

    def test_the_road_orders_do_not_import_the_calculation_at_once(self) -> None:
        """RNF-017-06 (spec 017), spec 031 T53: «Pista…», «Accesibilidad de las pistas…» y «Proponer el trazado…» no importan ``design.steps`` en la llamada que las lanza: lo cargan en pasos
        (``design.loading.calculation_steps``)."""
        modules, _findings = lazy.extension_modules()
        tree = next(module for module in modules if module.name == "bl.ops.des").tree
        for order in ROAD_ORDERS:
            with self.subTest(orden=order):
                self.assertEqual(whole_imports(tree, order), [])
                self.assertTrue(loads_in_steps(tree, order))

    def test_it_finds_a_module_out_of_order_and_an_import_at_once(self) -> None:
        """RNF-017-06, el control positivo: un módulo delante de lo que importa se encuentra, el orden corregido no; y un ``from ...design import steps`` dentro de una orden, también."""
        edges = {"design.steps": {"design.b"}, "design.b": {"design.a"}, "design.a": set()}
        wanted = pending(edges, set())
        self.assertEqual(too_early(edges, ("design.b", "design.a", "design.steps"), wanted), ["design.b importa design.a, que va después"])
        self.assertEqual(in_order(edges, wanted), ["design.a", "design.b", "design.steps"])
        self.assertEqual(too_early(edges, in_order(edges, wanted), wanted), [])
        source = "class Order:\n    def execute(self):\n        from ...design import steps as found\n        return found.run()\n"
        self.assertEqual(whole_imports(ast.parse(source), "Order"), [3])
        self.assertFalse(loads_in_steps(ast.parse(source), "Order"))


if __name__ == "__main__":
    unittest.main()
