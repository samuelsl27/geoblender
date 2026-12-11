# SPDX-License-Identifier: GPL-3.0-or-later
"""El proyecto sintético del hito H2 de las curvas y las roturas (spec 028, T25; HU-028-3; RF-028-15, RF-028-16, RF-028-20, RF-028-22; E4).

:func:`build` deja en una carpeta un proyecto **completo y cerrado**, listo para abrirlo en Blender con el perfil de desarrollo: el del H1 de los
perfiles (``tests.support.profile_h1_project``: la ventana de 400 × 400 m con celdas de 2 m en EPSG:25830 + EPSG:5782, de (699 700; 4 399 700) a
(700 100; 4 400 100), V01 y V02) con dos cambios y una cantera:

- **la corta** de la 018 en V01 (``des.pit``, «Corta del perfil», superficie ``des_psf_corta_del_perfil``): el mismo fondo circular de 50 m, ahora
  a **158,3 m** (:data:`FLOOR_M`, también el ancla de ``BANCO_EXPLOTACION``: 8 m, 65°, 7 m), cinco bancos hasta el terreno llano a 198 m y
  **una rampa en espiral** (:data:`RAMP_NAME`: 8 %, antihoraria, desde el fondo, con el perfil de pista :data:`ROAD_PROFILE`, Rmín 7 m): pies
  a 158,3 + 8·k m, ninguno en un múltiplo de 5;
- **los dos avances** de la 022 (A1 y A2, ``res_mdt_h1_a1`` y ``_a2``) hacia esa corta, como en el H1;
- **la cantera de la 014** calculada en V01 («Cantera del recorrido», :data:`QUARRY_NAME`) sobre la ladera de la cantera (``gis_dtm_cantera``):
  la **final** (``des_fin_cantera_del_recorrido``) con ``BANCO_FINAL`` (6 m) y ``BANCO_EXPLOTACION`` (8 m) en el sector 2, anclados a
  158,3 m (ninguna berma en un múltiplo de 5); la **explotación** (``des_exp_cantera_del_recorrido``) con ``BANCO_EXPLOTACION`` anclado «al fondo
  de cada muro» de la capa :data:`QUARRY_FLOORS`, con fondos a **160,0 y 202,9 m** (:data:`QUARRY_FLOOR_LEVELS`): la familia de 160 + 8·k da
  bermas llanas a cota redonda cada 40 m (160, 200, 240…: CE-028-05) y la otra, no.

Todo inventado (valores de prueba, ninguno del producto ni de un expediente). Se construye **sin Blender**, con el Python de Blender y las
ayudas de las pruebas::

    python -B -c "from tests.support.profile_h2_project import build; build(r'<carpeta>')"

desde la raíz del código, con ``PYTHONPATH`` en ``.deps\\site``. :func:`build` crea ``<carpeta>/proyectos/<nombre>.gbproj`` (la carpeta no
debe tener ya ese proyecto) y devuelve su ruta; tarda unos segundos. Al abrirlo, la versión activa ha de ser V01 para ver la corta, la
cantera y los MDT de los avances.
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from tests.support import constraints_fixtures as cfx
from tests.support import quarry_fixtures as qfx
from tests.support.package import import_geoblender
from tests.support.profile_h1_project import BY, Built, H1ProjectCase, build_case
from tests.support.provenance_contract import registered

access = import_geoblender("gis.masks.access")
core_params = import_geoblender("core.params")
design_params = import_geoblender("design.params")
design_provenance = import_geoblender("design.provenance")
model = import_geoblender("design.model")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
pit_rose = import_geoblender("design.pit_rose")
road_profiles = import_geoblender("design.road_profiles")
steps = import_geoblender("design.steps")

REASON = "Proyecto del recorrido del hito H2 de las curvas y las roturas (028)"
SOURCE = "Valores sintéticos de prueba"
FLOOR_M = 158.3
"""El fondo de la corta y el ancla de los dos perfiles (inventado; ninguna berma de 6 u 8 m sobre él cae en un múltiplo de 5)."""
ROAD_PROFILE = "PISTA SIETE"
ROAD_VALUES = {"vehicle_width_m": 3.25, "lane_factor": 3.0, "shoulder_m": 0.25, "berm_m": 1.25, "max_gradient_pct": 10.0, "station_step_m": 1.0,
               "max_mean_gradient_pct": 10.0, "curve_radius_m": 16.0, "min_radius_m": 7.0, "cut_angle_deg": 53.0, "fill_angle_deg": 31.0,
               "reach_m": 48.0, "class": "Pista de transporte"}
"""El perfil de pista de la rampa (el de prueba de la 017 con Rmín 7 m; inventado)."""
RAMP_NAME = "Espiral del recorrido"
RAMP_VALUES = {"type": "spiral", "sense": "ccw", "start": "fondo", "gradient_pct": 8.0, "road_profile": "pista_siete", "transition_m": 0.0}
QUARRY_NAME = "Cantera del recorrido"
QUARRY_FLOORS = "gis_fea_h2_fondos"
QUARRY_FLOOR_LEVELS = (160.0, 202.9)
"""Las cotas de los dos fondos de la explotación (inventadas), en las cajas de ``quarry_fixtures.FLOORS``: la primera, redonda (CE-028-05)."""
EXPL, REST = qfx.EXPLOITATION_PROFILE, qfx.FINAL_PROFILE
FINAL = design_provenance.dataset_name(design_provenance.FINAL_GRID, QUARRY_NAME)
EXPLOITATION = design_provenance.dataset_name(design_provenance.EXPLOITATION_GRID, QUARRY_NAME)


def quarry_request() -> object:
    """La cantera del recorrido: la final con ``BANCO_FINAL`` y ``BANCO_EXPLOTACION`` en el sector 2, ancladas a su perfil; la explotación
    con ``BANCO_EXPLOTACION`` «al fondo de cada muro» de :data:`QUARRY_FLOORS`."""
    return model.QuarryRequest(
        name=QUARRY_NAME, start=qfx.START_DATASET, final=model.QuarrySide(REST.code, {"sector_2": EXPL.code}),
        exploitation=model.QuarrySide(EXPL.code, anchor="nearest_floor"), floors=model.LayerField(QUARRY_FLOORS, "cota"))


class H2ProjectCase(H1ProjectCase):
    """El proyecto de :func:`build`, como clase de pruebas: lo de :class:`~tests.support.profile_h1_project.H1ProjectCase` con la corta a
    :data:`FLOOR_M` y su rampa en espiral, y la cantera de la 014 (``cls.quarry_surfaces``: la final y la explotación; ``cls.quarry``, su
    cálculo)."""

    FLOOR_M: ClassVar[float] = FLOOR_M
    quarry_surfaces: ClassVar[tuple[str, ...]]
    quarry: ClassVar[object]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.create_quarry()

    @classmethod
    def pit_ramps(cls) -> tuple[str, ...]:
        """El perfil de pista y la espiral de la corta, en el proyecto, con su origen (como los deja «Pistas…» y «Rampas…» de la 018)."""
        by_hand = {"source": SOURCE, "decided_by": BY, "reason": REASON}
        cls.clock.advance(minutes=1)
        road_profiles.edit_road_profiles(cls.project, (road_profiles.ProfileEdit(name=ROAD_PROFILE, values=dict(ROAD_VALUES)),),
                                         road_profiles.ProfileDeclaration(**by_hand))
        cls.clock.advance(minutes=1)
        created = pit_ramp_def.edit_pit_ramps(cls.project, [pit_ramp_def.RampEdit(name=RAMP_NAME, values=dict(RAMP_VALUES))],
                                              pit_rose.Declaration(**by_hand)).created
        cls.clock.advance(minutes=1)
        return (created[0],)

    @classmethod
    def create_quarry(cls) -> None:
        """``BANCO_FINAL`` anclado a :data:`FLOOR_M`, la capa de fondos y la cantera calculada y creada en V01."""
        from tests.unit.design import test_quarry_store as tqs

        cls.enterClassContext(registered(*(item for item in tqs.definitions() if not _registered(item))))
        for param in ("height_m", "face_deg", "berm_m", "anchor_m", "mesh_factor"):
            value = FLOOR_M if param == "anchor_m" else getattr(REST, param)
            tqs.declare(cls.project, cls.clock, design_params.bench_key(REST.code, param), value)
        floors = tuple(((cfx.rectangle(*item.box),),) for item in qfx.FLOORS)
        qfx.write_feature_layer(cls.project, cls.clock, qfx.LayerData(
            QUARRY_FLOORS, "polygon", floors, tuple(f"Fondo {level}" for level in QUARRY_FLOOR_LEVELS), {"cota": QUARRY_FLOOR_LEVELS}))
        masks = access.load_masks(cls.project, cls.v1.uid)
        cls.clock.advance(minutes=1)
        cls.quarry = tqs.drive(steps.quarry_run(cls.project, quarry_request(), version=cls.v1.uid, masks=masks)).result
        cls.quarry.create()
        cls.clock.advance(minutes=1)
        cls.quarry_surfaces = (FINAL, EXPLOITATION)


def _registered(item: object) -> bool:
    """Si el tipo de operación o la cifra ``item`` ya está registrado (lo registró el H1 para la corta)."""
    contract = import_geoblender("core.provenance.contract")
    op_type = getattr(item, "op_type", None)
    if op_type is not None:
        return op_type in contract.OPERATIONS
    return getattr(item, "key", None) in contract.FIGURES


def build(folder: str | Path) -> Built:
    """Construye el proyecto (véase el módulo) en ``folder/proyectos/<nombre>.gbproj``, cerrado, y lo devuelve. ``FileExistsError`` si ya
    está."""
    built = build_case(folder, H2ProjectCase)
    print(f"Proyecto del H2: {built.root} (corta {built.pit} con rampa, fondo a {FLOOR_M} m; cantera {', '.join(built.quarry)}; "
          f"avances {', '.join(built.advances)}; terreno {built.terrain}; activa {built.versions[0]})")
    return built

