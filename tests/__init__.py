# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de Geoblender (ADR-0015).

Niveles: ``unit`` (Python de Blender, fuera de Blender y sin ``bpy``), ``blender`` (dentro
de Blender), ``referencia`` (casos con resultado conocido), ``rendimiento`` (RNF con cifra)
y ``banco`` (bancos privados, solo a petición). ``support`` reúne los ayudantes comunes.

Al importar las pruebas, también sin ``tools/check.py``, el destino del espejo del NAS que
tenga quien las ejecuta pierde su nombre (``gbtools.blender.neutralize_nas``): ninguna
prueba puede tomarlo como destino.
"""

import os as _os

from tests.support.repo import tools_on_path as _tools_on_path

_tools_on_path()

from gbtools.blender import neutralize_nas as _neutralize_nas  # noqa: E402

_neutralize_nas(_os.environ)
