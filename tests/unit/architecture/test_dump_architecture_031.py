# SPDX-License-Identifier: GPL-3.0-or-later
"""La lista cerrada de ``reserves → design`` **no se amplía** con la 031 (spec 031, T02; HU-031-1, HU-031-2; RF-031-09, RF-031-13; plan 031 §2.1, §3 (principios 3 y 4), §5.1, §5.7 P-2 y §7.1;
ADR-0035; ADR-0004; ADR-0034).

El balance de tierras (``reserves/balance_*``) necesita la capacidad de los destinos, que calcula ``design``, y ``des.dump_stage`` necesita el volumen colocado, que calcula ``reserves``. El
ADR-0035 lo resuelve **sin ampliar** lo que ``reserves`` importa de ``design`` (la lista de la 022, ``test_reserves_design_imports``): la capacidad es **un dato** que ``res.balance`` lee por su papel
(``dump_capacity``) y los nombres de los papeles son constantes de ``design.provenance``; ``des.dump_stage`` recibe de ``bl`` las filas del balance. Esta prueba lo deja escrito con tres
cierres, cada uno con su control positivo (lo que prohíbe lo ve):

1. **La lista de la 022, ni una más.** ``reserves`` importa de ``design`` exactamente los ocho módulos de la 022 (``access_store``, ``stockpile_store``, ``provenance``, ``advance_surface``,
   ``advance_distance``, ``advance_check``, ``morphology`` y ``grids``) y, de ``design.entities``, solo ``chain_tail_surfaces``: **ningún módulo de la 031** (``dump_*``, ``hydrology``).
2. **Los módulos del balance, solo las constantes de ``design.provenance``.** ``reserves/balance_*.py`` no importa de ``design`` otra cosa que nombres de ``design.provenance`` (P-2): ni siquiera
   los módulos permitidos a la 022 (``morphology``, ``grids``…): el balance no hace geometría.
3. **El destino no importa ``reserves`` ni ``bl``.** ``design/dump_*.py`` y ``design/hydrology.py`` son dominio puro: Python, numpy y los paquetes de menor nivel (``core``, ``jobs`` y ``gis``);
   ni ``reserves``, ``bl``, ``bpy``, ``adapters``, ``workers`` ni una librería externa que no sea numpy. Los módulos de la 031 que aún no existen entran en la comprobación cuando los crea su tarea
   (T04 y siguientes).

Las tareas T10, T12 y T21 mantienen esta prueba en verde.
"""

from __future__ import annotations

import ast
import unittest

from tests.support.repo import EXTENSION_DIR
from tests.unit.architecture.test_design_package import problems_of
from tests.unit.architecture.test_reserves_design_imports import ALLOWED_MODULES, ALLOWED_NAMES, design_imports, forbidden

RESERVES_DIR = EXTENSION_DIR / "reserves"
DESIGN_DIR = EXTENSION_DIR / "design"
LIST_OF_THE_022 = frozenset({"access_store", "stockpile_store", "provenance", "advance_surface", "advance_distance", "advance_check", "morphology", "grids"})
"""Los módulos de ``design`` que ``reserves`` puede importar: **los de la 022 y ninguno más**. Está escrita aquí, aparte de la prueba de la 022, para que ampliar aquella lista rompa esta."""
LIST_OF_THE_032 = frozenset({"pit_guide_insert", "pit_guide_front"})
"""Lo que la spec 032 (T20; plan 032 S-5) añade a esa lista: la rampa por guía en el frente de un avance. Escrita también aquí, aparte: ampliar más la lista rompe esta prueba."""
LIST_OF_THE_028 = frozenset({"breaklines"})
"""Lo que la spec 028 (T24; plan 028 §5.1, A9; D-16) añade a esa lista: las roturas de la superficie de la que sale el frente de un avance. Escrita también aquí, aparte."""
ALLOWED_HERE = LIST_OF_THE_022 | LIST_OF_THE_032 | LIST_OF_THE_028
"""Los módulos de ``design`` que ``reserves`` puede importar: los de la 022, los de la 032 y el de la 028, y ninguno de la 031."""
NAMES_OF_THE_022 = {"entities": frozenset({"chain_tail_surfaces"})}
"""De los demás módulos de ``design``, solo estos nombres."""
FORBIDDEN_FOR_THE_BALANCE = ("dump_model", "dump_domain", "dump_surface", "dump_hole", "dump_store", "dump_stage_store", "dump_layer", "dump_card", "hydrology")
"""Los módulos de ``design`` de la 031 (plan 031 §5.1): ``reserves`` no importa ninguno."""


def balance_problems(source: str) -> list[tuple[int, str]]:
    """Lo que un módulo ``reserves/balance_*.py`` importa de ``design`` y no puede (P-2): ``(línea, qué)`` de todo lo que no es un nombre de ``design.provenance`` —las constantes de los papeles—
    ni ``design.provenance`` entero (``from ..design import provenance``)."""
    found: list[tuple[int, str]] = []
    for line, module, name in design_imports(source):
        if not module:
            found.append((line, "el paquete design entero"))
        elif module != "provenance":
            found.append((line, f"design.{module}" + (f".{name}" if name else "")))
    return found


def reserves_imports_of_design(path_source: str) -> list[tuple[int, str]]:
    """Lo que ``reserves`` no puede importar de ``design`` con la lista de la 022 (y la de la 032) de aquí (no la de la prueba de la 022)."""
    found: list[tuple[int, str]] = []
    for line, module, name in design_imports(path_source):
        if not module:
            found.append((line, "el paquete design entero"))
        elif name:
            if module not in ALLOWED_HERE and name not in NAMES_OF_THE_022.get(module, frozenset()):
                found.append((line, f"design.{module}.{name}"))
        elif module not in ALLOWED_HERE:
            found.append((line, f"design.{module}"))
    return found


def dump_domain_problems(source: str) -> list[tuple[int, str]]:
    """Lo que ``design/dump_*`` y ``design/hydrology`` no pueden importar: lo de cualquier módulo de ``design`` (``problems_of``) y, con nombre, ``reserves``, ``bl`` y ``bpy`` (también
    ``mathutils``, ``bmesh`` y ``gpu``) aunque estén dentro de una función."""
    found = list(problems_of(source))
    for node in ast.walk(ast.parse(source)):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name.partition(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            head = (node.module or "").partition(".")[0]
            names = [head] if head else [alias.name for alias in node.names]
        found.extend((node.lineno, name) for name in names if name in {"reserves", "bl", "bpy", "mathutils", "bmesh", "gpu"} and (node.lineno, name) not in found)
    return sorted(found)


class ListOfTheReservesIsNotExtendedTest(unittest.TestCase):
    def test_the_list_is_the_one_of_the_022(self) -> None:
        """RF-031-09 (P-2, ADR-0035): la lista de ``reserves → design`` de la prueba de la 022 es **exactamente** la de la 022 con lo que añade la 032 (S-5: ``pit_guide_insert`` y
        ``pit_guide_front``, RF-032-22) y la 028 (``breaklines``, T24, RF-028-16), sin un módulo de la 031: ni ``dump_*`` ni ``hydrology``."""
        self.assertEqual(ALLOWED_MODULES, ALLOWED_HERE)
        self.assertEqual(ALLOWED_NAMES, NAMES_OF_THE_022)
        self.assertEqual(len(LIST_OF_THE_022), 8)
        self.assertEqual(len(ALLOWED_HERE), 11)
        self.assertFalse(ALLOWED_HERE & set(FORBIDDEN_FOR_THE_BALANCE))

    def test_no_module_of_reserves_imports_anything_of_the_031_from_design(self) -> None:
        """RF-031-09, RF-031-13 (P-2): ningún módulo de ``geoblender/reserves/`` importa de ``design`` algo fuera de la lista de la 022 (con la de aquí, escrita aparte), y ninguno importa un módulo
        de la 031 (``dump_*``, ``hydrology``)."""
        paths = sorted(RESERVES_DIR.rglob("*.py"))
        self.assertGreater(len(paths), 10)
        found: list[str] = []
        for path in paths:
            source = path.read_text(encoding="utf-8")
            where = path.relative_to(EXTENSION_DIR).as_posix()
            found.extend(f"{where}:{line}: importa {what}" for line, what in reserves_imports_of_design(source))
            found.extend(f"{where}:{line}: importa {what}" for line, what in forbidden(source))
            found.extend(f"{where}:{line}: importa {module}" for line, module, _name in design_imports(source) if module in FORBIDDEN_FOR_THE_BALANCE)
        self.assertEqual(found, [])

    def test_the_check_sees_what_it_forbids(self) -> None:
        """Control positivo (la lista no se amplía): un import falso de ``design.dump_surface`` (o de cualquier otro módulo de la 031, por módulo, por nombre, dentro de una función o con el
        paquete entero) desde un módulo de ``reserves/balance_*`` **se detecta**, y no se detecta lo de la 022."""
        bad = (
            "from ..design.dump_surface import capacity_curve_steps\n"  # 1
            "from ..design import dump_store\n"  # 2
            "from ..design import hydrology\n"  # 3
            "from ..design.dump_model import CapacityPoint\n"  # 4
            "from ..design.dump_stage_store import stage_steps\n"  # 5
            "from .. import design\n"  # 6: el paquete entero
            "def f():\n"
            "    from ..design.dump_hole import hole_curves_steps\n"  # 8: dentro de una función
            "    import design.dump_domain\n"  # 9: el import absoluto
        )
        self.assertEqual([line for line, _what in reserves_imports_of_design(bad)], [1, 2, 3, 4, 5, 6, 8, 9])
        self.assertEqual([line for line, _what in forbidden(bad)], [1, 2, 3, 4, 5, 6, 8, 9])
        self.assertEqual(reserves_imports_of_design(bad)[0], (1, "design.dump_surface.capacity_curve_steps"))
        good = (
            "from ..design import access_store, stockpile_store\n"
            "from ..design.entities import chain_tail_surfaces\n"
            "from ..design.provenance import DUMP_CAPACITY_ROLE, BALANCE_ROLE\n"
            "from ..design.advance_surface import excavation\n"
            "from ..design.morphology import dilate\n"
            "from ..design.grids import label_components\n"
            "from ..core import units\nfrom . import volumes\nimport json\n"
        )
        self.assertEqual(reserves_imports_of_design(good), [])
        self.assertEqual(forbidden(good), [])
        self.assertEqual(reserves_imports_of_design("from ..design.entities import registry\nfrom ..design.compose import cut\n"), [(1, "design.entities.registry"), (2, "design.compose.cut")])


class TheBalanceReadsOnlyTheConstantsOfProvenanceTest(unittest.TestCase):
    def test_the_balance_modules_import_only_names_of_design_provenance(self) -> None:
        """RF-031-09 (P-2, ADR-0035): ``reserves/balance_*.py`` importa de ``design`` **solo** ``design.provenance`` (los nombres de los papeles); ni los módulos permitidos a la 022
        (``morphology``, ``grids``…) ni nada de ``design.entities``. Hoy no existe ninguno (los crean T04, T12 a T16 y T21 a T23): la prueba cubre los que aparezcan."""
        found: list[str] = []
        for path in sorted(RESERVES_DIR.glob("balance_*.py")):
            where = path.relative_to(EXTENSION_DIR).as_posix()
            found.extend(f"{where}:{line}: importa {what}" for line, what in balance_problems(path.read_text(encoding="utf-8")))
        self.assertEqual(found, [])

    def test_the_check_sees_what_it_forbids(self) -> None:
        """Control positivo: la comprobación ve un import falso de ``design.dump_surface`` desde un módulo ``reserves/balance_*`` (y de cualquier otro módulo de ``design``, también los permitidos
        a la 022 y ``design.entities``, y el paquete entero, dentro de una función o absoluto) y deja pasar las constantes de ``design.provenance`` por nombre o por módulo."""
        bad = (
            "from ..design.dump_surface import capacity_curve_steps\n"  # 1: la geometría del destino
            "from ..design.morphology import dilate\n"  # 2: permitido a la 022, no al balance
            "from ..design.entities import chain_tail_surfaces\n"  # 3
            "from ..design import grids\n"  # 4
            "from .. import design\n"  # 5
            "def f():\n"
            "    from ..design.hydrology import priority_flood_steps\n"  # 7
            "    import design.advance_surface\n"  # 8
        )
        self.assertEqual([line for line, _what in balance_problems(bad)], [1, 2, 3, 4, 5, 7, 8])
        self.assertEqual(balance_problems(bad)[0], (1, "design.dump_surface.capacity_curve_steps"))
        self.assertEqual(balance_problems(bad)[4], (5, "el paquete design entero"))
        good = (
            "from ..design.provenance import DUMP_CAPACITY_ROLE, BALANCE_ROLE\n"
            "from ..design import provenance\n"
            "from ..core import units\nfrom . import balance_model\nimport math\n"
            "def f():\n"
            "    from ..design.provenance import DUMP_STAGE_TABLE_ROLE\n"
        )
        self.assertEqual(balance_problems(good), [])
        self.assertEqual(len(design_imports(good)), 4)


class TheDumpDoesNotKnowTheBalanceTest(unittest.TestCase):
    def test_design_dump_modules_import_neither_reserves_nor_bl_nor_bpy(self) -> None:
        """Principios 3 y 4, ADR-0004 (RF-031-13): ``design/dump_*.py`` y ``design/hydrology.py`` son dominio puro: ni ``reserves`` ni ``bl`` ni ``bpy`` ni ``adapters``, ``workers``… ni una
        librería externa que no sea numpy. Los que aún no existen entran en la comprobación cuando los crea su tarea."""
        paths = sorted({*DESIGN_DIR.glob("dump_*.py"), *DESIGN_DIR.glob("hydrology.py")})
        found: list[str] = []
        for path in paths:
            where = path.relative_to(EXTENSION_DIR).as_posix()
            found.extend(f"{where}:{line}: importa {name}" for line, name in dump_domain_problems(path.read_text(encoding="utf-8")))
        self.assertEqual(found, [])

    def test_the_modules_the_031_touches_in_design_stay_clean(self) -> None:
        """Principios 3 y 4: los módulos de ``design`` que la 031 toca (los tipos, los papeles, los parámetros, los mensajes, el almacén y la reproducción) siguen sin importar ``reserves``,
        ``bl`` ni ``bpy``."""
        names = ("entities.py", "entity_store.py", "entity_layer.py", "provenance.py", "params.py", "messages.py", "store.py", "reproduce.py")
        found: list[str] = []
        for name in names:
            path = DESIGN_DIR / name
            self.assertTrue(path.is_file(), name)
            found.extend(f"design/{name}:{line}: importa {what}" for line, what in dump_domain_problems(path.read_text(encoding="utf-8")))
        self.assertEqual(found, [])

    def test_the_check_sees_what_it_forbids(self) -> None:
        """Control positivo: ve ``reserves``, ``bl``, ``bpy``, ``mathutils`` y una librería externa que no es numpy en cualquiera de sus formas, también dentro de una función, y deja pasar lo
        permitido (numpy, ``core``, ``gis``, ``jobs`` y el propio ``design``)."""
        bad = (
            "from ..reserves import balance_place\n"  # 1
            "from .. import bl\n"  # 2
            "import bpy\n"  # 3
            "from mathutils import Vector\n"  # 4
            "import scipy.ndimage\n"  # 5
            "def f():\n"
            "    from ..bl.ops import res\n"  # 7
            "    from ..reserves.provenance import FIGURES\n"  # 8
        )
        self.assertEqual([line for line, _what in dump_domain_problems(bad)], [1, 2, 3, 4, 5, 7, 8])
        good = (
            "from __future__ import annotations\nimport math\nimport numpy as np\nfrom dataclasses import dataclass\n"
            "from . import dump_model\nfrom .morphology import dilate\nfrom ..core import units\nfrom ..gis.grid import Grid\nfrom ..jobs import catalog\n"
        )
        self.assertEqual(dump_domain_problems(good), [])


if __name__ == "__main__":
    unittest.main()
