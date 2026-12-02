# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas del propio arnés que pesan demasiado para cada tarea: las que lanzan Blender
entero (``blender.exe``) y las de los ganchos de git de verdad (``test_upload_hooks.py``,
que arrancan el Python de Blender en cada gancho).

Las ejecuta el paso «arnés» de ``tools/check.py --completo`` (spec 001 0.6, RF-001-06; D-9
de la spec 002): prueban ``tools/`` y ``tests/support/``, no la extensión. La comprobación
de cada tarea va sin ellas (RNF-001-01, ≤ 48 s) y ``tools/publish.py`` las pide siempre.
"""
