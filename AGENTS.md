# AGENTS.md — Geoblender (código)

Extensión de **Blender 5.2 LTS** (Python 3.13, Windows x64) que convierte Blender en un
software minero; la desarrolla IMGA con Spec-Driven Development. Este repositorio tiene solo
el código: la extensión (`geoblender/`), `tools/` y `tests/`.

## Antes de nada: la documentación

La constitución, el proceso, los ADR, las specs, las reglas completas de los agentes y las
trampas conocidas **no están aquí**. Están en la carpeta madre de este repositorio o, si está
definida, en la carpeta de `$env:GEOBLENDER_DOCS_DIR`. Antes de cualquier tarea, lee allí
`AGENTS.md` (la guía completa), `docs/constitution.md` (manda sobre todo lo demás) y la spec
de la tarea. **Si no tienes esa guía en tu contexto, léela entera ahora**: abrir el código no
la carga sola. Si no encuentras la documentación, para y pídela. No escribas su ruta aquí.
Dentro de la extensión manda además `geoblender/AGENTS.md`.

## Órdenes

Desde la raíz de este repositorio, en PowerShell, siempre con el Python de Blender:
```powershell
$PY = "C:\Program Files\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe"
& $PY -B tools/check.py          # el «verde»; --completo (al publicar), --rendimiento, --banco, --documentacion
$env:PYTHONPATH = "$PWD\.deps\site"; & $PY -B -s -X utf8 -m unittest discover -s tests/unit -t .  # solo unitarias, para iterar
& $PY -B tools/check_docs.py     # la documentación (carpeta madre o GEOBLENDER_DOCS_DIR)
& $PY -B tools/dev_install.py    # perfil aislado; --abrir, --desinstalar
& $PY -B tools/build.py          # manifiesto y zip en dist/; --probar-instalacion
& $PY -B tools/fetch_wheels.py   # ruedas fijadas (lo ejecuta una persona)
& $PY -B tools/install_hooks.py  # ganchos de git, una vez por clon (--comprobar)
& $PY -B tools/publish.py        # subir: solo cuando Samuel lo pide (abajo)
```

Si no pudiste ejecutar una orden, dilo: no simules su resultado. Blender, en pruebas, siempre
con `--python-exit-code 1` y un perfil temporal, nunca con el perfil real del usuario.

## Verificación obligatoria al terminar

1. `tools/check.py` en verde con el Python de Blender; lo que no se pudo ejecutar, se dice.
2. La tarea marcada en el `tasks.md` de su spec, en la documentación, con su *Verificación*.
3. Un commit por tarea: Conventional Commits en español, con los trailers `Spec:`, `Tarea:`
   y `Requisitos:`.

## Lo que no admite espera

- **Datos de clientes, nunca:** ni nombres de terceros (clientes, proyectos, concesiones,
  personas), coordenadas o cifras de expedientes (ni redondeadas o reescaladas), cuentas de
  trabajos reales o rutas de sus ficheros; tampoco en pruebas, comentarios, textos, README,
  CHANGELOG, commits, ramas o etiquetas. Los ejemplos se inventan desde cero. Ante la duda,
  es confidencial: pregunta. La regla entera, `docs/sdd/confidencialidad.md` de la documentación.
  Tampoco entra nada de la documentación ni ninguna ruta del NAS o de la carpeta del proyecto.
- **Nada se sube si Samuel no lo pide, cada vez**, y solo con `tools/publish.py`: sin
  `--confirmo` enseña lo que saldría; enséñaselo y, con su sí, repite con el hash. Nunca
  `git push` a mano, `--no-verify` ni la web de GitHub. Si para con código 3 (`CAMBIOS EN EL
  DESTINO`), no la fuerces: enseña la lista. `--rehacer-estado`, solo si lo pide.
- Si un gancho o el paso «clientes» bloquea, quita el dato; no lo rodees. Un binario o un
  fichero de datos nuevo o cambiado pide aprobación en la documentación. Los agentes no aprueban
  specs ni integran en `main` sin que una persona de IMGA lo pida o sin ser la sesión principal
  (`docs/decisiones-pendientes.md` §12.1).
- Toda interfaz sigue `docs/sdd/diseno-de-interfaz.md` de la documentación: léelo antes de la
  tarea con pantalla y pasa su checklist (sin claves internas, textos cortados ni patrones engañosos).
- Sin `__pycache__` (`-B`); UTF-8 sin BOM y LF; SPDX en cada `.py`; ningún enlace simbólico.
