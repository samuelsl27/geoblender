# SPDX-License-Identifier: GPL-3.0-or-later
"""Las toneladas de los avances: el peso, el esponjado, el estéril × K, la capacidad y el déficit y las relaciones por periodo y acumulado (spec 022, T25; HU-022-5; RF-022-20, RF-022-22; plan 022
§5.2.3, §5.4 A11 y A12, §5.7 P-8 y P-12; ADR-0034; CE-022-05, CE-022-06). Es **el cálculo** de la operación ``res.advance_tonnage`` (la operación llega en la T33).

**La segunda de las dos operaciones encadenadas** (ADR-0034, como ``res.tonnage`` de la 011 con D-16): ``res.advances`` calibra y cubica (:func:`~reserves.advance_figures.cubicate`: volúmenes in situ
por avance × fase × banco × unidad, **sin densidad ni K**) y esta función solo **pesa**: parte de esas filas (:func:`volume_rows`; las mismas que guarda ``res_adv_``) y de la columna de materiales con
sus densidades y sus K (versión → proyecto, como la 011), **sin releer ninguna superficie**. Cambiar un K cambia solo lo de aquí (el esponjado, el estéril × K y el déficit): ni la posición de un
frente, ni un volumen, ni una excavación se rehacen (P-8).

**Ni una línea de cálculo propia**: el peso y el esponjado de cada avance y de cada acumulado son los de la 011 **bit a bit** (:func:`~reserves.volumes.tonnage_outputs`: ``tonnage.tonnage`` y
``table.tonnage_rows``: in situ ``V·ρ`` y ``V·K``; suelto ``V·ρ/K`` y sin esponjar otra vez; una compuesta se reparte por sus porcentajes; sin ρ o sin K el volumen sin toneladas o sin esponjado, la nota
y el aviso ``res.density_missing``, nunca un valor supuesto) y la capacidad y el déficit, los de :func:`~reserves.advance_figures.capacity_report` (**una sola función**, la del resumen de «Calcular»).

**Qué da** (:class:`AdvanceTonnage`), por periodo (:class:`TonnageTable`, ``periods``) y **acumulado** hasta cada periodo (``cumulative_tables``: la suma de los volúmenes de los periodos,
:func:`~reserves.advance_figures.cumulate`, pesada con la 011), por fase, banco, unidad y componente:

- las filas de la 011 (``outputs``: volumen, in situ, esponjado, toneladas, total, lo útil y lo estéril en m³ y t y las relaciones estéril/útil en m³/m³ y t/t —sin material útil, «sin material útil»—)
  con el avance y el frente (P-11; el avance de un acumulado va marcado, :func:`cumulative_label`);
- el **estéril × K** (m³) de cada fase y banco (``waste_swollen_m3``: lo esponjado de lo estéril in situ más lo suelto tal cual, el criterio de ``capacity_report``; el total de cada tabla es **su**
  número, el de la capacidad), y en cada periodo la **capacidad** de lo declarado (``capacity_m3``) y el **déficit** ``máx(0, esponjado acumulado − capacidad)`` (``deficit_m3``);
- los hallazgos de capacidad (``findings``: ``res.advance_capacity_deficit`` o ``res.advance_no_capacity``; **avisos, nunca errores ni impiden crear**) y los avisos de lo que falta (``warnings``: el de la
  011 por cada densidad, y por cada K de un estéril que no se ha esponjado, sin repetir);
- las cifras (:meth:`AdvanceTonnage.figures`) CALCULADO con ámbito de avance (``advance``; el acumulado, ``until``) y, según la cifra, fase (``phase``, o ``outside``), banco, unidad y componente, con las
  claves de la 011 (``res.unit_t``, ``res.unit_swell_m3``, ``res.useful_t``, ``res.waste_ratio_m3``…) y las del plan (``res.waste_swollen_m3``, ``res.capacity_m3``, ``res.deficit_m3``).

Pura y sin proyecto; por pasos de ≤ 0,05 s y cancelable (no se escribe nada: cerrar el generador no deja nada); mismas entradas, mismos bits; las entradas solo se leen. Nivel 10.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Generator, Hashable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from ..core.params import ResolvedParam
from ..core.project.model import Progress
from ..core.provenance.figures import FigureSpec
from .advance_figures import ALL_FRONTS, NO_FRONT, AdvanceFigures, AdvanceRow, CapacityReport, FillCapacity, capacity_report, cumulate, waste_figures
from .materials import MaterialColumn, Role
from .plan_model import AdvanceFinding
from .table import Quantity, Row
from .tonnage import ALL_DOMAINS, NO_SWELL, OUTSIDE_DOMAINS, MissingParameter, TonnageResult, TonnageRow
from .volumes import OUTSIDE_SCOPE, STEP_BUDGET_S, Notice, TonnageOutputs, paced, step_budget, tonnage_work

__all__ = [
    "ACCUMULATED",
    "TONNAGE_QUANTITIES",
    "AdvanceTonnage",
    "TonnageTable",
    "advance_tonnage",
    "advance_tonnage_steps",
    "cumulative_label",
    "volume_rows",
]

ACCUMULATED = "Σ"
"""Lo que se antepone al código de un periodo en el avance de las filas de su acumulado (``Σa2``): ``res_atn_`` guarda las filas de cada periodo y las de cada acumulado en la misma tabla."""
TONNAGE_QUANTITIES: Mapping[str, Quantity] = MappingProxyType({item.name: item for item in (
    Quantity("waste_swollen_m3", "m3", "res.waste_swollen_m3", "Swollen waste volume"),
    Quantity("capacity_m3", "m3", "res.capacity_m3", "Capacity of the fill and the dump"),
    Quantity("deficit_m3", "m3", "res.deficit_m3", "Deficit of the fill and the dump"),
)})
"""Los datos que esta operación añade a los de la 011 (:class:`AdvanceRow` con una ``Row`` de ese dato; la 011 no cambia): el estéril × K de cada fase y banco y, en cada periodo, la capacidad y el
déficit (dominio «*»)."""

_PHASE = "advance_tonnage"
_VOLUME = "volume_m3"


def cumulative_label(period: str) -> str:
    """El avance de las filas del acumulado hasta el periodo ``period`` (``Σ`` y su código): lo que distingue, en ``res_atn_``, el acumulado del periodo."""
    return f"{ACCUMULATED}{period}"


# --- Lo que da ------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class TonnageTable:
    """Las toneladas de un periodo (``advance``: su código) o de su acumulado (``cumulative``): el cálculo de la 011 (``outputs``, **el mismo bit a bit**), sus ``rows`` (las de ``outputs`` con el avance y
    el frente —el avance de un acumulado, :func:`cumulative_label`—, seguidas del estéril × K de cada fase y banco y, en un periodo, de su capacidad y su déficit) y el ``waste_swollen_m3`` total (el
    esponjado del estéril: el de :class:`~reserves.advance_figures.PeriodCapacity`, del periodo o acumulado)."""

    advance: str
    rows: tuple[AdvanceRow, ...]
    outputs: TonnageOutputs
    waste_swollen_m3: float
    cumulative: bool = False

    @property
    def tonnage_rows(self) -> tuple[AdvanceRow, ...]:
        """Solo las filas de la 011 (``outputs.rows``: lo que guarda ``res.tonnage``) con el avance y el frente."""
        return self.rows[:len(self.outputs.rows)]

    def total(self, quantity: str) -> float:
        """El dato ``quantity`` del total (todos los dominios, todos los bancos, todas las unidades); :class:`KeyError` si la tabla no lo tiene o no tiene valor."""
        for entry in self.rows:
            row = entry.row
            if row.quantity == quantity and row.domain == ALL_DOMAINS and row.bench is None and row.unit is None and row.component is None and row.value is not None:
                return row.value
        raise KeyError(f"la tabla de toneladas «{self.advance}» no tiene el total «{quantity}»")


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceTonnage:
    """El resultado de :func:`advance_tonnage`: el plan (``plan``), la tabla de cada periodo (``periods``, en el orden de la entrada) y la de cada acumulado (``cumulative_tables``, una por periodo),
    el informe de capacidad (``capacity``: :class:`~reserves.advance_figures.CapacityReport`, el de ``capacity_report``) y los ``warnings`` (los de la 011 por cada densidad y por cada K que falta,
    sin repetir)."""

    plan: str
    periods: tuple[TonnageTable, ...]
    cumulative_tables: tuple[TonnageTable, ...]
    capacity: CapacityReport
    warnings: tuple[Notice, ...] = ()

    @property
    def findings(self) -> tuple[AdvanceFinding, ...]:
        """Los avisos de capacidad (hallazgos: nunca errores ni impiden crear)."""
        return self.capacity.findings

    def table(self, period: str) -> TonnageTable:
        """Las toneladas del periodo ``period`` (su código); :class:`KeyError` si no está."""
        for item in self.periods:
            if item.advance == period:
                return item
        raise KeyError(f"el plan «{self.plan}» no tiene las toneladas del avance «{period}»")

    def until(self, period: str) -> TonnageTable:
        """Las toneladas acumuladas hasta el periodo ``period`` (incluido); :class:`KeyError` si no está."""
        for item in self.cumulative_tables:
            if item.advance == period:
                return item
        raise KeyError(f"el plan «{self.plan}» no tiene las toneladas acumuladas hasta el avance «{period}»")

    def rows(self) -> tuple[AdvanceRow, ...]:
        """Todas las filas (``res_atn_``): las de cada periodo y, después, las de cada acumulado, en su orden."""
        return tuple(entry for item in (*self.periods, *self.cumulative_tables) for entry in item.rows)

    def figures(self) -> tuple[FigureSpec, ...]:
        """Las cifras CALCULADO de todas las tablas, en su orden: las de la 011 con el ámbito de avance (``advance``; en un acumulado, ``until``) en lugar de la cubicación y ``phase`` en lugar de
        ``domain``, y las del plan (``res.waste_swollen_m3`` de cada fase y total, ``res.capacity_m3`` y ``res.deficit_m3`` de cada periodo). Todas finitas."""
        found: list[FigureSpec] = []
        for item in (*self.periods, *self.cumulative_tables):
            head = "until" if item.cumulative else "advance"
            for spec in item.outputs.figures:
                inner: dict[str, str | int | float] = {head: item.advance}
                for key, value in spec.scope.items():
                    if key != "cubication":
                        inner["phase" if key == "domain" else key] = value
                found.append(FigureSpec(spec.key, spec.value, spec.unit, scope=inner))
            for entry in item.rows[len(item.outputs.rows):]:
                row = entry.row
                quantity = TONNAGE_QUANTITIES[row.quantity]
                if row.value is None or quantity.figure is None:
                    continue
                scope: dict[str, str | int | float] = {head: item.advance}
                if row.bench is not None:
                    if row.domain != ALL_DOMAINS or row.bench_z0 is None or row.bench_z1 is None:
                        continue  # como la 011: solo la rodaja entera de todos los dominios
                    scope["bench"] = float(row.bench_z0)
                elif row.domain == OUTSIDE_DOMAINS:
                    scope["outside"] = OUTSIDE_SCOPE
                elif row.domain != ALL_DOMAINS:
                    scope["phase"] = row.domain
                found.append(FigureSpec(quantity.figure, row.value, quantity.unit, scope=scope))
        return tuple(found)


# --- De los avances a las toneladas -----------------------------------------------------------------------------------------------


def volume_rows(figures: AdvanceFigures) -> dict[str, tuple[AdvanceRow, ...]]:
    """Las filas de volumen de cada periodo de ``figures`` (el resultado de :func:`~reserves.advance_figures.cubicate`: las de ``res_adv_``), por código de periodo y en el orden del plan: lo que lee
    :func:`advance_tonnage`."""
    if not isinstance(figures, AdvanceFigures):
        raise TypeError(f"los volúmenes son los de unas AdvanceFigures, no {figures!r}")
    return {item.advance: item.rows for item in figures.tables}


def _checked(volumes: Mapping[str, Sequence[AdvanceRow]]) -> dict[str, tuple[AdvanceRow, ...]]:
    """Las filas de ``volumes`` comprobadas: el periodo es un texto con contenido y cada fila, un :class:`AdvanceRow` de ese avance."""
    found: dict[str, tuple[AdvanceRow, ...]] = {}
    for code, rows in volumes.items():
        if not isinstance(code, str) or not code.strip():
            raise ValueError(f"el periodo de unos volúmenes es un texto con contenido, no {code!r}")
        entries = tuple(rows)
        for entry in entries:
            if not isinstance(entry, AdvanceRow):
                raise TypeError(f"un volumen es un AdvanceRow, no {entry!r}")
            if entry.advance != code:
                raise ValueError(f"la fila del avance «{entry.advance}» está entre las del periodo «{code}»")
        found[code] = entries
    return found


def _by_role(volumes: Mapping[str, tuple[AdvanceRow, ...]], column: MaterialColumn) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """Los m³ in situ de cada unidad de cada periodo (la fila del total «*» de toda la columna), repartidos por papel para ``capacity_report``: las estériles y, con las útiles, las compuestas (que
    ``capacity_report`` reparte por sus componentes; en una sola de las dos listas, para no sumarla dos veces)."""
    waste: dict[str, dict[str, float]] = {}
    useful: dict[str, dict[str, float]] = {}
    for code, rows in volumes.items():
        found_waste: dict[str, float] = {}
        found_useful: dict[str, float] = {}
        for entry in rows:
            row = entry.row
            if row.quantity != _VOLUME or row.domain != ALL_DOMAINS or row.bench is not None or row.unit is None or row.component is not None or row.value is None:
                continue
            if row.unit not in column.codes:
                raise ValueError(f"«{row.unit}» no es una unidad de la columna de materiales (periodo «{code}»)")
            (found_waste if column.unit(row.unit).role == Role.WASTE else found_useful)[row.unit] = row.value
        waste[code], useful[code] = found_waste, found_useful
    return waste, useful


def _front_of(domain: str, fronts: Mapping[str, str]) -> str:
    if domain == ALL_DOMAINS:
        return ALL_FRONTS
    if domain == OUTSIDE_DOMAINS:
        return NO_FRONT
    return fronts.get(domain, NO_FRONT)


def _weigh(rows: Sequence[Row], column: MaterialColumn, params: Mapping[str, ResolvedParam | float | None], name: str,
           message: str) -> Generator[str, None, TonnageOutputs]:
    """La 011 (``tonnage_work``: ``tonnage.tonnage`` y ``table.tonnage_parts``) de los m³ por unidad de ``rows``, una unidad de trabajo por paso."""
    work = tonnage_work(rows, column, params, name=name)
    while True:
        try:
            next(work)
        except StopIteration as stop:
            return stop.value  # type: ignore[no-any-return]
        yield message


def _swollen_rows(result: TonnageResult, column: MaterialColumn, label: str, fronts: Mapping[str, str], total: float) -> tuple[tuple[AdvanceRow, ...], bool]:
    """El estéril × K de cada fase y banco (dominio y rodaja de los totales de la 011): ``waste_figures`` (el criterio de ``capacity_report``) de sus hojas; el total «*» de todas las rodajas lleva
    ``total`` (el número de ``capacity_report``). La nota «sin K» si a un estéril con volumen le falta (el valor es entonces el estéril sin esponjar de ese elemento). Devuelve las filas y si
    faltaba algún K."""
    leaves: dict[tuple[str, Hashable], list[TonnageRow]] = defaultdict(list)
    for item in result.rows:
        if item.role is not None:
            leaves[(item.domain, item.bench)].append(item)
    found: list[AdvanceRow] = []
    lacking = False
    for group in result.groups:
        absent: dict[tuple[str, str | None, str], MissingParameter] = {}
        _, swollen = waste_figures(leaves[(group.domain, group.bench)], column, absent)
        whole = group.domain == ALL_DOMAINS and group.bench is None
        low, high = (None, None) if group.bench is None else group.bench  # type: ignore[misc]
        row = Row(group.domain, low, high, None, None, "waste_swollen_m3", total if whole else swollen, TONNAGE_QUANTITIES["waste_swollen_m3"].unit, NO_SWELL if absent else None)
        found.append(AdvanceRow(label, _front_of(group.domain, fronts), row))
        lacking = lacking or bool(absent)
    return tuple(found), lacking


def _table_work(code: str, entries: Sequence[AdvanceRow], column: MaterialColumn, params: Mapping[str, ResolvedParam | float | None], swollen: float, capacity: tuple[float, float] | None,
                *, cumulative: bool) -> Generator[str, None, TonnageTable]:
    """La tabla de toneladas de un periodo o de su acumulado (``entries``: sus filas de volumen)."""
    label = cumulative_label(code) if cumulative else code
    fronts = {entry.row.domain: entry.front for entry in entries if entry.row.domain not in (ALL_DOMAINS, OUTSIDE_DOMAINS)}
    shown = f"Toneladas acumuladas hasta «{code}»…" if cumulative else f"Toneladas del avance «{code}»…"
    outputs = yield from _weigh([entry.row for entry in entries], column, params, code, shown)
    rows = [AdvanceRow(label, _front_of(item.domain, fronts), item) for item in outputs.rows]
    extra, _ = _swollen_rows(outputs.result, column, label, fronts, swollen)
    rows.extend(extra)
    if capacity is not None:
        for quantity, value in zip(("capacity_m3", "deficit_m3"), capacity, strict=True):
            rows.append(AdvanceRow(label, ALL_FRONTS, Row(ALL_DOMAINS, None, None, None, None, quantity, value, TONNAGE_QUANTITIES[quantity].unit)))
    return TonnageTable(code, tuple(rows), outputs, swollen, cumulative)


def _warnings(tables: Iterable[TonnageTable], report: CapacityReport) -> tuple[Notice, ...]:
    """Los avisos de lo que falta, sin repetir: los de la 011 de cada tabla y, después, los K de los estériles que no se esponjaron (``capacity_report``), cada uno por su clave."""
    found: dict[tuple[str, str], Notice] = {}
    for item in tables:
        for notice in item.outputs.warnings:
            found.setdefault((notice.code, str(notice.values.get("value"))), notice)
    for missing in report.missing:
        notice = Notice("res.density_missing", {"unit": missing.shown, "value": missing.key})
        found.setdefault((notice.code, missing.key), notice)
    return tuple(found.values())


def _work(volumes: Mapping[str, tuple[AdvanceRow, ...]], column: MaterialColumn, params: Mapping[str, ResolvedParam | float | None], report: CapacityReport,
          plan: str) -> Generator[str, None, AdvanceTonnage]:
    codes = list(volumes)
    periods: list[TonnageTable] = []
    for code in codes:
        item = report.period(code)
        periods.append((yield from _table_work(code, volumes[code], column, params, item.waste_swollen_m3, (item.capacity_m3, item.deficit_m3), cumulative=False)))
    cumulative: list[TonnageTable] = []
    for number, code in enumerate(codes):
        rows = cumulate([volumes[before] for before in codes[:number + 1]], code)
        cumulative.append((yield from _table_work(code, rows, column, params, report.period(code).cum_waste_swollen_m3, None, cumulative=True)))
    return AdvanceTonnage(plan, tuple(periods), tuple(cumulative), report, _warnings((*periods, *cumulative), report))


def _progress(work: Generator[str, None, AdvanceTonnage], budget_s: float) -> Iterator[Progress]:
    """Las unidades de ``work`` en pasos de ``budget_s`` como mucho; el último lleva el resultado."""
    steps = paced(work, budget_s)
    done = 0
    try:
        while True:
            try:
                message = next(steps)
            except StopIteration as stop:
                result = stop.value
                break
            done += 1
            yield Progress(_PHASE, done, done + 1, message)
    finally:
        steps.close()
    yield Progress(_PHASE, done + 1, done + 1, "Toneladas de los avances calculadas", result=result)


def advance_tonnage_steps(volumes: Mapping[str, Sequence[AdvanceRow]], column: MaterialColumn, params: Mapping[str, ResolvedParam | float | None], capacity: Iterable[FillCapacity] = (), *,
                          plan: str = "", period_names: Mapping[str, str] | None = None, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de pesar los avances (véase el módulo; RF-022-20, RF-022-22, A11 y A12), de ``budget_s`` como mucho cada uno y cancelables (no se escribe nada); el último lleva el
    :class:`AdvanceTonnage` en ``result``.

    ``volumes``: por código de periodo (**en el orden del plan**) las filas de volumen de ``res.advances`` (:func:`volume_rows`; ninguna fila de otro avance). ``column`` y ``params``: la columna de
    materiales y sus valores por clave (densidad, K y porcentajes: un número, el ``ResolvedParam`` de la operación o ``None``; versión → proyecto, como ``tonnage.tonnage``). ``capacity``: la capacidad
    de lo declarado de cada periodo (:func:`~reserves.advance_figures.fill_capacities`). ``plan`` (el código) y ``period_names`` (código → nombre, para el texto de los avisos) son opcionales.

    Errores del programa **al llamar**, sin hacer nada: :class:`TypeError` y :class:`ValueError` (una fila que no es de un avance, una unidad que no es de la columna, un relleno de un periodo que no
    hay o repetido, un volumen negativo o no finito, un presupuesto no positivo) y los rechazos de la 011 que ``capacity_report`` comparte (``res.percent_sum``, un parámetro que no es un número finito)."""
    budget = step_budget(budget_s)
    if not isinstance(column, MaterialColumn):
        raise TypeError(f"la columna es una MaterialColumn, no {column!r}")
    checked = _checked(volumes)
    waste, useful = _by_role(checked, column)
    # la capacidad y el déficit (una sola función, unos ms) se calculan al llamar: así sus rechazos, y los de la 011 que comparte, llegan antes de empezar
    report = capacity_report(waste, column, params, tuple(capacity), useful_in_situ_by_unit=useful, period_names=dict(period_names or {}))
    return _progress(_work(checked, column, params, report, plan), budget)


def advance_tonnage(volumes: Mapping[str, Sequence[AdvanceRow]], column: MaterialColumn, params: Mapping[str, ResolvedParam | float | None], capacity: Iterable[FillCapacity] = (), *,
                    plan: str = "", period_names: Mapping[str, str] | None = None) -> AdvanceTonnage:
    """:func:`advance_tonnage_steps` de una vez: el :class:`AdvanceTonnage`. Mismos rechazos."""
    last: Progress | None = None
    for last in advance_tonnage_steps(volumes, column, params, capacity, plan=plan, period_names=period_names):
        pass
    if last is None or not isinstance(last.result, AdvanceTonnage):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("las toneladas de los avances no dieron resultado")
    return last.result
