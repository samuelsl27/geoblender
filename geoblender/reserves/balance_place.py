# SPDX-License-Identifier: GPL-3.0-or-later
"""Colocar el estéril por prioridad, con arrastre (spec 031, T13; HU-031-2, HU-031-3; RF-031-11, 19; plan 031 §5.4 A9, H-6, H-8; ADR-0035; S-3).

**Qué es.** El cálculo de A9, **sin proyecto**: de los términos del balance (:class:`~reserves.balance_model.Terms`, T12), la capacidad de cada destino (:class:`~reserves.balance_model.DumpCapacity`,
un dato por su papel: ``reserves`` no importa nada de ``design``, P-2) y los destinos abiertos en cada periodo (:class:`~reserves.balance_model.Opening`) da la colocación
(:class:`~reserves.balance_model.Placement`). Es el módulo donde T14 (el K máximo admisible, por bisección sobre la colocación de A9) y T15 (la tabla por periodo y acumulado y el aviso) siguen.

- **Por periodo**, con ``Arrastre_{p−1}`` lo que no cupo antes: ``a_colocar = Disponible_p + Arrastre_{p−1} − O_p``. Si sale negativo, **falta material** para las demás entidades
  (``missing_m3``): no es un déficit de capacidad y el arrastre que sigue es 0 (el aviso es de T15).
- **Por prioridad creciente** (1 se rellena primero; **sin regla de empate**: una prioridad repetida es un error del programa, H-8), en los destinos **abiertos en el periodo**, cada uno hasta su
  capacidad **libre** ``máx(0, capacidad_{d,p} − colocado antes)`` (la de la curva; en un hueco, la del periodo, que puede bajar de un periodo a otro) antes de pasar al siguiente. **Nunca se coloca
  en un destino más que su capacidad libre**; lo que sobra es el arrastre y **el déficit acumulado** (RF-031-11). Un destino abierto en un periodo, cerrado en el siguiente y abierto otra vez
  conserva lo que le queda.
- **Lo que se da** por destino y periodo: la capacidad, la libre antes y al final, lo colocado y lo acumulado (:class:`~reserves.balance_model.DumpPlacement`); por periodo, los destinos llenos y,
  en orden de prioridad, la **capacidad por prioridad** (:func:`capacity_by_priority`).
- **La capacidad cerrada sin usar** (``res.bal_stranded_m3``, H-6, S-3): lo que le queda a un destino **tras el último periodo en que está abierto**, si ese periodo no es el último del plan
  (no se puede usar después). Va **aparte**: no es déficit (el déficit es el arrastre) y, sin cierres anticipados, la colocación con arrastre coincide con la comparación literal de RF-031-16.
- **Sin K no se coloca**: un periodo sin esponjado (``available_m3`` ``None``, RF-031-10) no tiene qué colocar y **nunca se supone un K**; ``place`` lo rechaza con ``ValueError`` (quien prepara el
  balance mira antes los avisos de K de :mod:`reserves.balance_terms`).

- **El K máximo admisible** (T14; RF-031-12; A10, H-4): :func:`max_admissible_k` da, hasta un periodo ``p``, **el mayor multiplicador común de todo lo estéril in situ hasta ``p``** (lo suelto no se
  esponja y cuenta tal cual) con el que el arrastre hasta ``p`` es 0. El arrastre es monótono en K: se resuelve por **bisección sobre la misma colocación de A9** (``_simulate``: ≈ 35 evaluaciones, hasta
  10⁻⁹ de K) y, **sin destinos cerrados**, coincide con la forma cerrada ``K = (Cap − sueltas − S − R + O)/V_in``; con ellos, la capacidad que cierra sin usar no cuenta (H-6) y la forma cerrada **no vale**. Da
  además, con los K vigentes, **la holgura o el déficit** (m³ y % de la capacidad de los destinos abiertos en el periodo). Puede salir **menor que 1** (ni sin esponjar cabe) y se da tal cual, sin recortar al
  rango de un K físico, con su aviso (:meth:`KMax.finding`); sin estéril que esponjar (``no_swell``) o sin que quepa ni con K = 0 (``never_fits``) **no hay K máximo** y nunca se inventa uno.

- **La tabla por periodo y acumulada y el aviso** (T15; RF-031-15, 16, 19; A11): :func:`balance` da la :class:`~reserves.balance_model.BalanceTable` de un plan. **Por periodo y acumulado hasta él** (dos filas
  por periodo, la del periodo y la acumulada): el estéril in situ, el esponjado, los excedentes, la re-excavación y lo que colocan las demás entidades, lo colocado, la capacidad libre al final, la
  diferencia, el déficit, la holgura y el K máximo; lo colocado por destino y periodo; la capacidad cerrada sin usar; y los hallazgos. **En cuanto el arrastre de un periodo es > 0 avisa** (``res.balance_deficit``:
  el periodo, el déficit acumulado, los destinos llenos y el K máximo de ese periodo, o que no lo hay y por qué: ``KMax.limit``), sin esperar al final del plan y sin impedir crear. Es **una sola tabla de salida**: no sabe de dónde vienen los periodos
  (declarados o del plan de avances de la 022, P-11); solo ve los términos.

Python puro (nivel 9); las entradas solo se leen; mismas entradas, mismos bits.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import NamedTuple

from .balance_model import BalanceFinding, BalanceRow, BalanceTable, DumpCapacity, DumpPlacement, FindingCode, NoteCode, Opening, PeriodPlacement, PeriodTerms, Placement, Stranded, Terms, k_text
from .balance_terms import difference
from .messages import Fixed, Named

__all__ = [
    "KMAX_STATES",
    "KMax",
    "PriorityCapacity",
    "balance",
    "capacity_by_priority",
    "max_admissible_k",
    "max_admissible_k_by_period",
    "place",
]

KMAX_STATES: tuple[str, ...] = ("bounded", "no_swell", "never_fits")
"""Qué dice el K máximo admisible de un periodo (A10): ``bounded`` (hay un K máximo), ``no_swell`` (no hay estéril in situ que esponjar hasta el periodo: ningún K cambia nada) y ``never_fits``
(ni con K = 0 cabe: lo suelto, los excedentes y la re-excavación ya pasan de lo que admiten los destinos); en los dos últimos ``kmax`` es ``None``."""

_EPS = 1e-9
_CARRY_TOL_M3 = 1e-9
"""Lo que se tolera de arrastre (m³) para decir que el estéril «cabe» (A10): el redondeo de la suma, nada más."""
_K_RESOLUTION = 1e-9
"""La resolución de la bisección (A10): el intervalo de K se cierra hasta 10⁻⁹ (relativo a K si K > 1)."""
_MAX_DOUBLINGS = 400


class PriorityCapacity(NamedTuple):
    """La capacidad de un destino en su sitio en el orden de prioridad (RF-031-11): la ``priority``, el ``dump``, su capacidad (``capacity_m3``) y la libre al final del periodo (``free_m3``)."""

    priority: int
    dump: str
    capacity_m3: float
    free_m3: float


def capacity_by_priority(period: PeriodPlacement) -> tuple[PriorityCapacity, ...]:
    """La capacidad por prioridad de un periodo (RF-031-11): de cada destino abierto en él, por prioridad creciente, su capacidad y la libre al final."""
    return tuple(PriorityCapacity(item.priority, item.dump, item.capacity_m3, item.free_after_m3) for item in sorted(period.dumps, key=lambda item: item.priority))


def _capacities(capacities: Iterable[DumpCapacity]) -> dict[str, DumpCapacity]:
    """Los destinos por su código, **por prioridad creciente**; :class:`ValueError` si uno se repite o dos tienen la misma prioridad (no hay regla de empate, H-8)."""
    found: dict[str, DumpCapacity] = {}
    priorities: dict[int, str] = {}
    for item in capacities:
        if not isinstance(item, DumpCapacity):
            raise TypeError(f"la capacidad de un destino es un DumpCapacity, no {item!r}")
        if item.dump in found:
            raise ValueError(f"la capacidad del destino «{item.dump}» aparece más de una vez")
        if item.priority in priorities:
            raise ValueError(f"los destinos «{priorities[item.priority]}» y «{item.dump}» tienen la misma prioridad ({item.priority}): no hay regla de empate (H-8)")
        found[item.dump] = item
        priorities[item.priority] = item.dump
    return dict(sorted(found.items(), key=lambda pair: pair[1].priority))


def _openings(openings: Iterable[Opening], codes: Sequence[str], capacities: Mapping[str, DumpCapacity]) -> dict[str, set[str]]:
    """Los destinos abiertos en cada periodo; :class:`ValueError` si una apertura es de un periodo o un destino que no está, o se repite, o un hueco no trae su capacidad en ese periodo."""
    found: dict[str, set[str]] = {code: set() for code in codes}
    for item in openings:
        if not isinstance(item, Opening):
            raise TypeError(f"una apertura es un Opening, no {item!r}")
        if item.period not in found:
            raise ValueError(f"el destino «{item.dump}» se abre en el periodo «{item.period}», que no es de los términos ({', '.join(codes)})")
        if item.dump not in capacities:
            raise ValueError(f"el destino «{item.dump}» se abre en el periodo «{item.period}» y no tiene capacidad (DumpCapacity)")
        if item.dump in found[item.period]:
            raise ValueError(f"el destino «{item.dump}» se abre dos veces en el periodo «{item.period}»")
        if capacities[item.dump].is_hole and item.period not in capacities[item.dump].by_period:
            raise ValueError(f"el relleno de hueco «{item.dump}» está abierto en «{item.period}» y su capacidad no trae ese periodo")
        found[item.period].add(item.dump)
    return found


def _simulate(codes: Sequence[str], available: Sequence[float], other: Sequence[float], capacities: Mapping[str, DumpCapacity], opened: Mapping[str, set[str]]) -> Placement:
    """El bucle de A9 sobre cantidades: por periodo, ``available`` y ``other`` (m³), los ``capacities`` por prioridad creciente y los destinos ``opened`` en cada periodo."""
    cumulative = dict.fromkeys(capacities, 0.0)
    carry = 0.0
    items: list[PeriodPlacement] = []
    free_at: dict[str, tuple[int, float]] = {}  # destino → (índice del último periodo en que estuvo abierto, su capacidad libre al final)
    for index, code in enumerate(codes):
        need = math.fsum((available[index], carry, -other[index]))
        to_place = max(need, 0.0)
        missing = max(-need, 0.0)
        remaining = to_place
        placements: list[DumpPlacement] = []
        for dump, capacity in capacities.items():
            if dump not in opened[code]:
                continue
            size = capacity.capacity_at(code)
            free_before = max(size - cumulative[dump], 0.0)
            take = min(remaining, free_before)
            remaining -= take
            free_after = free_before - take
            cumulative[dump] += take
            placements.append(DumpPlacement(dump, code, capacity.priority, size, free_before, take, free_after, cumulative[dump]))
            free_at[dump] = (index, free_after)
        full = tuple(item.dump for item in placements if item.free_after_m3 <= _EPS * max(1.0, item.capacity_m3))
        items.append(PeriodPlacement(code, available[index], other[index], carry, to_place, math.fsum(item.placed_m3 for item in placements), remaining, missing, tuple(placements), full))
        carry = remaining
    last = len(codes) - 1
    stranded = tuple(Stranded(dump, codes[index], free) for dump, (index, free) in ((dump, free_at[dump]) for dump in capacities if dump in free_at) if index < last and free > 0.0)
    return Placement(tuple(items), stranded)


def _context(terms: Terms, capacities: Iterable[DumpCapacity], openings: Iterable[Opening]) -> tuple[tuple[str, ...], dict[str, DumpCapacity], dict[str, set[str]]]:
    """Lo que comparten :func:`place` y :func:`max_admissible_k`: los códigos de los periodos, las capacidades por prioridad creciente y los destinos abiertos en cada periodo (con todas sus comprobaciones)."""
    if not isinstance(terms, Terms):
        raise TypeError(f"los términos de una colocación son un Terms, no {terms!r}")
    codes = tuple(item.period for item in terms.periods)
    ordered = _capacities(capacities)
    return codes, ordered, _openings(openings, codes, ordered)


def place(terms: Terms, capacities: Iterable[DumpCapacity], openings: Iterable[Opening]) -> Placement:
    """Coloca el estéril de ``terms`` por prioridad con arrastre (RF-031-11; A9): lo que dice el módulo, periodo a periodo y **en el orden de los términos**.

    ``capacities``: la capacidad de cada destino (:class:`~reserves.balance_model.DumpCapacity`; la prioridad de cada uno, distinta: 1 se rellena primero); ``openings``: qué destino está abierto en
    qué periodo (:class:`~reserves.balance_model.Opening`; un destino sin ninguna apertura no recibe nada). Un destino puede estar abierto en periodos no contiguos.

    Errores del programa (:class:`ValueError`; la preparación rechazó antes con su causa): un periodo sin esponjado (falta un K, RF-031-10), una prioridad o un destino repetidos, una apertura de un
    periodo o un destino que no está, o un relleno de hueco abierto en un periodo del que no trae su capacidad. :class:`TypeError` si un valor no es de su tipo. Las entradas solo se leen."""
    codes, ordered, opened = _context(terms, capacities, openings)
    lacking = [item.period for item in terms.periods if item.available_m3 is None]
    if lacking:
        raise ValueError(f"los periodos {', '.join(lacking)} no tienen estéril esponjado (falta un K): no se coloca nada sin esponjado y nunca se supone un K (RF-031-10)")
    available = [item.available_m3 or 0.0 for item in terms.periods]
    other = [item.other_fill_m3 for item in terms.periods]
    return _simulate(codes, available, other, ordered, opened)


# --- El K máximo admisible (A10) ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class KMax:
    """El K máximo admisible hasta un periodo y lo que dice con el K vigente (RF-031-12; A10): el ``period`` (su código), el ``state`` (:data:`KMAX_STATES`) y, solo si es ``bounded``, el ``kmax``: **el mayor
    multiplicador común de todo lo estéril in situ hasta el periodo con el que el arrastre es 0** (puede ser menor que 1 y se da tal cual). Con los K vigentes: la capacidad de los destinos abiertos en el
    periodo (``capacity_m3``), la holgura (``slack_m3``: su capacidad libre al final; 0 si hay déficit) o el déficit (``deficit_m3``: el arrastre acumulado del periodo; 0 si cabe) y cuántas
    colocaciones se evaluaron (``evaluations``, la de los K vigentes incluida). Los porcentajes son de ``capacity_m3`` (``None`` sin capacidad)."""

    period: str
    state: str
    kmax: float | None
    capacity_m3: float
    slack_m3: float
    deficit_m3: float
    evaluations: int

    def __post_init__(self) -> None:
        if not isinstance(self.period, str) or not self.period:
            raise TypeError(f"el periodo de un K máximo es un texto, no {self.period!r}")
        if self.state not in KMAX_STATES:
            raise ValueError(f"el estado de un K máximo es uno de {', '.join(KMAX_STATES)}, no {self.state!r}")
        if (self.kmax is not None) != (self.state == "bounded"):
            raise ValueError(f"el K máximo del periodo «{self.period}» ({self.kmax!r}) no es el de un estado «{self.state}»: solo «bounded» lleva K máximo")
        for attr in ("kmax", "capacity_m3", "slack_m3", "deficit_m3"):
            value = getattr(self, attr)
            if value is None and attr == "kmax":
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0.0:
                raise ValueError(f"«{attr}» del K máximo del periodo «{self.period}» es un número finito ≥ 0, no {value!r}")
        if self.slack_m3 > 0.0 and self.deficit_m3 > 0.0:
            raise ValueError(f"el periodo «{self.period}» no puede tener a la vez holgura y déficit")

    @property
    def below_one(self) -> bool:
        """Si el K máximo es **menor que 1**: ni sin esponjar cabe (RF-031-12); se da tal cual."""
        return self.kmax is not None and self.kmax < 1.0

    @property
    def slack_pct(self) -> float | None:
        """La holgura en % de la capacidad de los destinos abiertos en el periodo (``None`` sin capacidad)."""
        return None if self.capacity_m3 <= 0.0 else 100.0 * self.slack_m3 / self.capacity_m3

    @property
    def deficit_pct(self) -> float | None:
        """El déficit en % de la capacidad de los destinos abiertos en el periodo (``None`` sin capacidad; puede pasar de 100)."""
        return None if self.capacity_m3 <= 0.0 else 100.0 * self.deficit_m3 / self.capacity_m3

    def limit(self) -> Named:
        """La frase que dice el K máximo del periodo en los dos idiomas, para el aviso de déficit (``{limit}`` de ``res.balance_deficit``; T16): con K máximo, el K **con el que todavía cabe**; sin él,
        que **no lo hay y por qué** («ninguno»), sin «con el que todavía cabe», que se leía mal: ni con K = 0 cabe (lo suelto, los excedentes y la re-excavación ya pasan de la capacidad) o no hay estéril
        in situ que esponjar (ningún K cambia el resultado). Sin punto final."""
        if self.kmax is not None:
            value = k_text(self.kmax)
            return Named(f"K máximo admisible del periodo: {value.shown('es')} (con el que todavía cabe)", f"Maximum admissible K of the period: {value.shown('en')} (with which it still fits)")
        if self.state == "no_swell":
            return Named("K máximo admisible del periodo: ninguno, porque no hay estéril in situ que esponjar (ningún K cambia el resultado)",
                         "Maximum admissible K of the period: none, because there is no in-situ waste to swell (no K changes the result)")
        return Named("K máximo admisible del periodo: ninguno, porque ni con K = 0 cabe (lo suelto, los excedentes y la re-excavación ya pasan de la capacidad)",
                     "Maximum admissible K of the period: none, because it does not fit even with K = 0 (the loose waste, the surpluses and the re-excavation already exceed the capacity)")

    def finding(self, shown: str = "") -> BalanceFinding | None:
        """El aviso ``res.balance_kmax_below_one`` (con el periodo por su nombre ``shown``, o su código) si el K máximo es menor que 1; ``None`` si no."""
        if not self.below_one or self.kmax is None:
            return None
        value = k_text(self.kmax)
        return BalanceFinding(FindingCode.KMAX_BELOW_ONE, self.period, value=value, values={"period": shown or self.period, "value": value})


def _kmax_at(terms: Terms, codes: Sequence[str], capacities: Mapping[str, DumpCapacity], opened: Mapping[str, set[str]], index: int) -> KMax:
    """El K máximo admisible hasta el periodo de índice ``index`` (A10)."""
    upto = terms.periods[: index + 1]
    lacking = [item.period for item in upto if item.available_m3 is None]
    if lacking:
        raise ValueError(f"los periodos {', '.join(lacking)} no tienen estéril esponjado (falta un K): no hay K máximo sin esponjado y nunca se supone un K (RF-031-10)")
    names = codes[: index + 1]
    other = [item.other_fill_m3 for item in upto]
    in_situ = [math.fsum(unit.insitu_m3 for unit in item.units if not unit.loose) for item in upto]
    fixed = [math.fsum((math.fsum(unit.insitu_m3 for unit in item.units if unit.loose), item.surplus_m3, item.reexcavation_m3)) for item in upto]
    evaluations = 0

    def carry_with(k: float) -> float:
        nonlocal evaluations
        evaluations += 1
        available = [math.fsum((k * in_situ[i], fixed[i])) for i in range(len(names))]
        return _simulate(names, available, other, capacities, opened).periods[-1].carry_out_m3

    current = _simulate(names, [item.available_m3 or 0.0 for item in upto], other, capacities, opened).periods[-1]
    evaluations += 1
    capacity = math.fsum(item.capacity_m3 for item in current.dumps)
    slack = math.fsum(item.free_after_m3 for item in current.dumps) if current.carry_out_m3 <= 0.0 else 0.0

    def given(state: str, kmax: float | None) -> KMax:
        return KMax(names[-1], state, kmax, capacity, slack, current.carry_out_m3, evaluations)

    if carry_with(0.0) > _CARRY_TOL_M3:
        return given("never_fits", None)
    if math.fsum(in_situ) <= 0.0:
        return given("no_swell", None)
    low, high = 0.0, 1.0
    for _ in range(_MAX_DOUBLINGS):  # el intervalo [low, high] con low que cabe y high que no
        if carry_with(high) > _CARRY_TOL_M3:
            break
        low, high = high, 2.0 * high
    else:
        raise ValueError(f"el K máximo del periodo «{names[-1]}» no está acotado: el estéril in situ no pasa de la capacidad con ningún K")
    while high - low > _K_RESOLUTION * max(1.0, high):
        middle = 0.5 * (low + high)
        if carry_with(middle) > _CARRY_TOL_M3:
            high = middle
        else:
            low = middle
    return given("bounded", low)


def max_admissible_k(terms: Terms, capacities: Iterable[DumpCapacity], openings: Iterable[Opening], period: str | None = None) -> KMax:
    """El K máximo admisible **hasta el periodo** ``period`` (su código; el último si no se da) y la holgura o el déficit con el K vigente (RF-031-12; A10): el mayor multiplicador común de todo lo
    estéril in situ hasta él con el que el arrastre de :func:`place` es 0, por **bisección** (la forma cerrada no vale con destinos cerrados, H-6). Mira solo los periodos hasta ``period``.

    Errores del programa (:class:`ValueError`): un periodo hasta ``period`` sin esponjado (falta un K: nunca se supone), un periodo que no es de los términos y lo mismo que :func:`place`
    (prioridades, destinos y aperturas repetidos o desconocidos). :class:`TypeError` si un valor no es de su tipo. Las entradas solo se leen."""
    codes, ordered, opened = _context(terms, capacities, openings)
    if not codes:
        raise ValueError("los términos no tienen ningún periodo: no hay K máximo")
    if period is None:
        index = len(codes) - 1
    elif period in codes:
        index = codes.index(period)
    else:
        raise ValueError(f"el periodo «{period}» no es de los términos ({', '.join(codes)})")
    return _kmax_at(terms, codes, ordered, opened, index)


def max_admissible_k_by_period(terms: Terms, capacities: Iterable[DumpCapacity], openings: Iterable[Opening]) -> tuple[KMax, ...]:
    """El K máximo admisible de **cada** periodo, en el orden de los términos (:func:`max_admissible_k` hasta cada uno), de una vez: lo que lleva la tabla por periodo (T15). Con un periodo sin
    esponjado, :class:`ValueError` (quien prepara la tabla mira antes los avisos de K)."""
    codes, ordered, opened = _context(terms, capacities, openings)
    return tuple(_kmax_at(terms, codes, ordered, opened, index) for index in range(len(codes)))


# --- Por periodo y acumulado, y el aviso (A11) --------------------------------------------------------------------------------------


_NONE_NAMED = Named("ninguno", "none")
"""Lo que se escribe donde no hay un valor que dar (ningún destino lleno, ningún K máximo): el catálogo no tiene mensaje propio para ello (T15)."""


def _full_names(placement: PeriodPlacement, names: Mapping[str, str]) -> str | Named:
    """Los destinos llenos de un periodo por su nombre, sin los que no tienen capacidad (un hueco aún sin excavar no está «lleno»: no hay nada que llenar); «ninguno» si no queda ninguno."""
    found = [names[item.dump] for item in placement.dumps if item.dump in placement.full and item.capacity_m3 > 0.0]
    return ", ".join(found) if found else _NONE_NAMED


def _findings(terms: Terms, placement: Placement, kmaxes: Sequence[KMax], names: Mapping[str, str], dump_names: Mapping[str, str]) -> tuple[BalanceFinding, ...]:
    """Los hallazgos de la tabla (A11), por periodo y en el orden del plan: lo que piden de más las demás entidades (``res.balance_missing_fill``), **el déficit en cuanto el arrastre es > 0**
    (``res.balance_deficit``) y el K máximo menor que 1 (``res.balance_kmax_below_one``); después, la capacidad cerrada sin usar y, al final del plan, la holgura con el K vigente si cabe."""
    found: list[BalanceFinding] = []
    for term, period, kmax in zip(terms.periods, placement.periods, kmaxes, strict=True):
        shown = names.get(term.period) or term.period
        if period.missing_m3 > _CARRY_TOL_M3:
            fill, available, missing = (Fixed(value, 1) for value in (period.other_fill_m3, math.fsum((period.available_m3, period.carry_in_m3)), period.missing_m3))
            found.append(BalanceFinding(FindingCode.MISSING_FILL, term.period, value=missing, values={"period": shown, "fill": fill, "available": available, "value": missing}))
        if period.carry_out_m3 > _CARRY_TOL_M3:
            deficit = Fixed(period.carry_out_m3, 1)
            limit: Fixed | Named = k_text(kmax.kmax) if kmax.kmax is not None else _NONE_NAMED
            found.append(BalanceFinding(FindingCode.DEFICIT, term.period, value=deficit,
                                        values={"period": shown, "value": deficit, "dumps": _full_names(period, dump_names), "kmax": limit, "limit": kmax.limit()}))
        below = kmax.finding(shown)
        if below is not None:
            found.append(below)
    for item in placement.stranded:
        volume = Fixed(item.volume_m3, 1)
        found.append(BalanceFinding(FindingCode.STRANDED, item.period, item.dump, value=volume,
                                    values={"dump": dump_names[item.dump], "period": names.get(item.period) or item.period, "value": volume}))
    final = kmaxes[-1]
    if placement.periods[-1].carry_out_m3 <= _CARRY_TOL_M3 and final.slack_pct is not None:
        value, percent = Fixed(final.slack_m3, 1), Fixed(final.slack_pct, 1)
        limit = k_text(final.kmax) if final.kmax is not None else _NONE_NAMED
        found.append(BalanceFinding(NoteCode.SLACK, terms.periods[-1].period, value=value, values={"value": value, "percent": percent, "kmax": limit}))
    return tuple(found)


def _row(term: PeriodTerms, placed: float, free: float, diff: float | None, deficit: float | None, kmax: KMax | None) -> BalanceRow:
    """La fila del periodo de ``term``; ``kmax`` da la holgura y el K máximo (``None`` sin K)."""
    slack = (None, None, None) if kmax is None else (kmax.slack_m3, kmax.slack_pct, kmax.kmax)
    return BalanceRow(term.period, False, term.insitu_m3, term.surplus_m3, term.reexcavation_m3, term.other_fill_m3, placed, free, term.swollen_m3, diff, deficit, *slack)


def _row_until(upto: Sequence[PeriodTerms], placed: Sequence[float], free: float, carry: float | None, kmax: KMax | None) -> BalanceRow:
    """La fila acumulada hasta el último de ``upto``: las sumas de los términos y de lo colocado, ``free`` la capacidad libre, ``carry`` el arrastre al final del periodo (el déficit acumulado; ``None``
    si falta algún K) y la holgura y el K máximo de ``kmax``."""
    last = upto[-1]
    swollen = None if any(item.swollen_m3 is None for item in upto) else math.fsum(item.swollen_m3 or 0.0 for item in upto)
    placed_total = math.fsum(placed)
    other = math.fsum(item.other_fill_m3 for item in upto)
    diff = None if carry is None else math.fsum((math.fsum(item.available_m3 or 0.0 for item in upto), -placed_total, -other))
    slack = (None, None, None) if kmax is None else (kmax.slack_m3, kmax.slack_pct, kmax.kmax)
    return BalanceRow(last.period, True, math.fsum(item.insitu_m3 for item in upto), math.fsum(item.surplus_m3 for item in upto), math.fsum(item.reexcavation_m3 for item in upto), other,
                      placed_total, free, swollen, diff, carry, *slack)


def balance(terms: Terms, capacities: Iterable[DumpCapacity], openings: Iterable[Opening], *, period_names: Mapping[str, str] | None = None,
            kmaxes: Sequence[KMax] | None = None) -> BalanceTable:
    """La tabla del balance por periodo y acumulado, con el aviso de déficit (RF-031-15, 16, 19; A11): de los ``terms`` (T12), la capacidad de cada destino y los destinos abiertos en cada periodo, lo que
    dice el módulo. ``period_names`` (opcional): el nombre de cada periodo por su código para el texto de un aviso; los destinos, por el suyo (:class:`~reserves.balance_model.DumpCapacity`).
    ``kmaxes`` (opcional; spec 031, T21): el K máximo de **cada** periodo ya calculado, uno por periodo y en su orden (:func:`max_admissible_k` hasta cada uno), para que quien calcula **por pasos** (``reserves.balance_store``:
    RNF-031-05, ningún paso pasa de 0,2 s con 10 destinos × 20 periodos) lo haga un periodo cada vez; la tabla es **la misma, bit a bit**, que sin ellos.

    **Dos filas por periodo, en este orden** (``rows``: la del periodo y la acumulada hasta él):

    - la **fila del periodo**: lo suyo (in situ, esponjado, excedentes, re-excavación, lo que colocan las demás entidades, lo colocado en los destinos), la capacidad libre al final de los destinos
      abiertos en él, la diferencia (disponible − colocado − O: es el cambio del arrastre, con signo), **el déficit del periodo** (lo que el periodo suma al arrastre, ≥ 0), y la holgura (m³ y % de la
      capacidad de los destinos abiertos en él) y el K máximo, que son siempre «hasta el periodo» (A10);
    - la **fila acumulada**: las mismas cantidades sumadas hasta el periodo, la capacidad libre al final de **todos** los destinos abiertos hasta él (los que cerraron con espacio incluyen su capacidad
      cerrada sin usar), la diferencia acumulada, **el déficit acumulado** (el arrastre al final del periodo: lo que no cupo) y la misma holgura y el mismo K máximo.

    Lo que colocan las entidades **sin periodo** no está en las filas (cuenta solo en el total del plan: ``Terms.unassigned``). **Sin K** de una unidad con volumen (``available_m3`` ``None`` en
    algún periodo) la tabla sale **sin esponjado de ese periodo ni diferencia, déficit, holgura o K máximo** (``None``), no se coloca nada (``placed_m3`` 0 y todo el hueco libre, sin lo colocado por destino
    ni cerrado sin usar) y no hay hallazgos de colocación: nunca se supone un K (RF-031-10; el aviso de K que falta es de :func:`~reserves.balance_terms.terms`).

    Los **hallazgos** (``findings``, avisos y notas, nunca errores: no impiden crear): por periodo, ``res.balance_missing_fill`` (las demás entidades piden más de lo disponible: es «falta», no déficit),
    **``res.balance_deficit`` en cuanto el arrastre del periodo es > 0** (con el periodo, el déficit acumulado, los destinos llenos y el K máximo del periodo; otro por cada periodo en que sigue habiendo) y
    ``res.balance_kmax_below_one``; después ``res.balance_stranded`` por destino y, si el plan cabe, la nota ``res.balance_slack`` del último periodo. Donde no hay valor que dar (ningún destino lleno, ningún
    K máximo) se escribe «ninguno».

    Errores del programa (:class:`ValueError`, :class:`TypeError`): los de :func:`place` salvo el del K que falta, que aquí no es un error. Las entradas solo se leen; mismas entradas, mismos bits."""
    codes, ordered, opened = _context(terms, capacities, openings)
    if period_names is not None and not isinstance(period_names, Mapping):
        raise TypeError(f"los nombres de los periodos son un diccionario, no {period_names!r}")
    names = dict(period_names or {})
    if not codes:
        return BalanceTable(())
    complete = all(item.available_m3 is not None for item in terms.periods)
    placement: Placement | None = None
    limits: tuple[KMax, ...] = ()
    if complete:
        placement = _simulate(codes, [item.available_m3 or 0.0 for item in terms.periods], [item.other_fill_m3 for item in terms.periods], ordered, opened)
        if kmaxes is None:
            limits = tuple(_kmax_at(terms, codes, ordered, opened, index) for index in range(len(codes)))
        elif tuple(item.period for item in kmaxes) != tuple(codes):
            raise ValueError(f"los K máximos son de los periodos {[item.period for item in kmaxes]} y los términos tienen {list(codes)}: uno por periodo y en su orden")
        else:
            limits = tuple(kmaxes)
    rows: list[BalanceRow] = []
    placed_so_far: list[float] = []
    for index, term in enumerate(terms.periods):
        upto = terms.periods[: index + 1]
        if placement is not None:
            period = placement.periods[index]
            free = math.fsum(item.free_after_m3 for item in period.dumps)
            closed = math.fsum(item.volume_m3 for item in placement.stranded if codes.index(item.period) < index)
            placed_so_far.append(period.placed_m3)
            rows.append(_row(term, period.placed_m3, free, difference(term, period.placed_m3), max(period.carry_out_m3 - period.carry_in_m3, 0.0), limits[index]))
            rows.append(_row_until(upto, placed_so_far, math.fsum((free, closed)), period.carry_out_m3, limits[index]))
        else:
            free = math.fsum(capacity.capacity_at(term.period) for dump, capacity in ordered.items() if dump in opened[term.period])
            placed_so_far.append(0.0)
            rows.append(_row(term, 0.0, free, None, None, None))
            rows.append(_row_until(upto, placed_so_far, free, None, None))
    if placement is None:
        return BalanceTable(tuple(rows))
    placements = tuple(item for period in placement.periods for item in period.dumps)
    dump_names = {code: item.name for code, item in ordered.items()}
    return BalanceTable(tuple(rows), placements, placement.stranded, _findings(terms, placement, limits, names, dump_names))
