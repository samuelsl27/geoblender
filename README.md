# Geoblender

Extensión de **Blender 5.2** que lo convierte en un software minero completo: sondeos,
modelado geológico, modelo de bloques, optimización y diseño de cortas y canteras,
cubicación, reservas, fases y planos. La desarrolla IMGA, consultora española de ingeniería
de minas, para su propio trabajo de proyectos de explotación y restauración.

> **Estado: Geoblender 0.1.0 se instala (spec 001), crea y abre proyectos `.gbproj` con su
> sistema de referencia y su origen local (spec 002) y tiene su interfaz: conmutador, barra
> superior con los 13 menús, acceso rápido, vistas mineras, idioma, línea de comandos y
> plantilla de aplicación (spec 003). Ejecuta los cálculos largos en segundo plano, con su
> avance y su cancelación en la barra de estado, y tiene un motor de cálculo opcional que solo
> se instala si se acepta (spec 004). Registra la procedencia de los parámetros, las entradas,
> las operaciones y las cifras del proyecto, y lo que queda obsoleto cuando algo cambia (spec
> 008, probada en Blender sin su interfaz; faltan sus comprobaciones en pantalla). Su primera
> función minera es la **topografía base** (spec 006): importar MDT (GeoTIFF, ASC, XYZ),
> puntos, líneas de rotura y capas de GeoPackage con su sistema de referencia y su datum
> vertical declarados (ED50 → ETRS89 y alturas elipsoidales con las rejillas del IGN), la
> rejilla de cálculo de paso exacto, TIN con líneas de rotura y desde curvas, curvas de nivel
> con maestras, validar una superficie, verla en Blender sin perder precisión y entregar
> GeoTIFF y GeoPackage que QGIS abre directamente, todo con su procedencia. La segunda son los
> **sondeos** (spec 005): importar bocas, desviaciones,
> litología y análisis desde CSV, XLSX o una base de RecMin (en solo lectura), con sus convenios
> declarados, validarlos, calcular sus trazas y verlos en 3D con litología y leyes, también en
> QGIS. Además, la vista de Blender se pone al día desde el proyecto (spec 010) y el proyecto
> tiene versiones con su estado y revisiones congeladas que se pueden reproducir (spec 009). Y
> cubica entre dos superficies, por fase, banco y unidad, con el escombro en su sitio y cada
> material pesado según su estado, y entrega el CSV (spec 011). Y sabe dónde no se puede cortar ni
> rellenar: declara el límite legal y el perímetro de actuación, guarda las restricciones tipadas
> (también editables en QGIS), busca lo intocable por sector, lo compila todo a máscaras sobre la
> rejilla del proyecto y verifica en m³ por recinto cualquier superficie de diseño (spec 012;
> en `main`, sin publicar, a falta de su comprobación en pantalla). Y saca los bancos de una
> corta como polilíneas con cota, con roseta de taludes, rampas en espiral y en zig-zag, línea de cielo
> y superficie de la corta (spec 018, cerrada el 25/11/2026; abierto: su contraste con el banco
> privado, que no concluyó, y la cifra de un ingeniero de IMGA).
> Y revisa la interfaz: en modo Geoblender, Propiedades enseña el aspecto (color, transparencia,
> visibilidad y rótulo) y la ficha del elemento seleccionado, sin los paneles de Blender ni la barra de
> reproducción, y el aspecto se guarda en el proyecto (spec 019, cerrada el 26/11/2026; abierto: la cifra
> de una persona de IMGA, el ratón real, el tema claro y oscuro y la limpieza de lo existente, en la 020).
> Y parte el recinto en fases sin huecos ni solapes, calcula hasta dónde llega la excavación de cada frente en cada
> periodo para que dé su producción y compone la topografía de cada avance, con sus cifras, sus avisos y sus tablas
> (spec 022, cerrada el 28/11/2026; abierto: la cifra de una persona de IMGA, lo que no se contrastó con
> casos privados y la corrección a mano de un contorno en QGIS).
> Y reparte el estéril: escombreras por tongadas con su curva de capacidad y un balance de tierras por periodo con el
> K máximo con el que todavía cabe y el aviso de lo que no cabe (spec 031, cerrada el 30/11/2026; abierto: la cifra de una
> persona de IMGA, lo que no se pudo contrastar con casos privados y parte de la
> comprobación en pantalla).
> La 002, la 003, la 004, la 006 y la 005 están comprobadas con Blender 5.2.1 (la
> interfaz, los trabajos, la topografía y los sondeos, en la pantalla de referencia de IMGA), y
> la 002, la 006 y la 005 también con QGIS 4.2 sin su interfaz (PyQGIS); la 002, en la red con
> un equipo. Faltan comprobaciones de personas: dos equipos a la vez, que IMGA acepte las de
> QGIS sin interfaz y las de la interfaz en lugar de la del panel del proyecto, algunas teclas y
> menús, los iconos, la lectura de la barra, el almacén de ruedas del motor en el NAS, un
> ingeniero de IMGA que haga sin ayuda el recorrido de la topografía hasta QGIS y su
> comparación con un MDT privado, y, de los sondeos, el recorrido de un ingeniero, la
> comparación con una base real de RecMin y los puestos con el motor de Access.** Se habilita y
> se desinstala sin dejar rastro, y `tools/check.py` comprueba todo el código.

Este repositorio contiene **solo el código**. La documentación del proyecto (constitución,
proceso de trabajo, decisiones de arquitectura, specs y trampas conocidas) es interna de IMGA
y se guarda en otro repositorio, que no se publica (ADR-0023).

---

## Qué hará

Un único programa con una barra superior por temas, en el orden habitual del trabajo, y un
conmutador para pasar en caliente de la interfaz de Geoblender a la de Blender y volver. La
interfaz está en español por defecto.

Dos ramas de trabajo sobre unos cimientos comunes (proyecto, georreferencia, interfaz y
trabajos en segundo plano):

- **geológica**: sondeos, secciones y sólidos, modelado implícito (GemPy), modelo de bloques
  y estimación;
- **diseño**: topografía y SIG, límites y restricciones, diseño de cantera o corta y
  restauración, cubicación, rellenos, escombreras y pistas.

Se unen en la optimización de la corta, las fases, las reservas y los planos a escala con
cajetín. Las coordenadas reales se guardan en doble precisión, con un origen local para
Blender; cada cifra lleva su tipo y su procedencia; el proyecto es una carpeta abierta
(GeoPackage legible en QGIS, DuckDB y GeoTIFF), y los datos de partida nunca se modifican.

## Instalación

Requisitos: Windows de 64 bits y **Blender 5.2 LTS**.

1. Genere el zip con `tools/build.py` (queda en `dist/`). Necesita en `geoblender/wheels/` las
   ruedas fijadas en `tools/wheels.toml` (pyproj y certifi, para las transformaciones de
   coordenadas de la topografía), que deja ahí `tools/fetch_wheels.py`.
2. En Blender: *Preferencias › Extensiones › Instalar desde disco* y elija ese zip.

Desactivar la extensión deja Blender como estaba. Con la extensión instalada,
`tools/install_app_template.py` instala la **plantilla de aplicación «Geoblender»** y deja en
el escritorio el lanzador `Geoblender.cmd`, que abre Blender ya en modo Geoblender sin
cambiar la configuración del Blender normal (`--desinstalar` lo quita).

El **motor de cálculo** (un numpy con OpenBLAS para los cálculos pesados, fuera del Python de
Blender) es opcional y solo se instala con consentimiento explícito, desde *Herramientas ▸
Trabajos ▸ Motor de cálculo…*: desde un almacén de ruedas (una carpeta local o del NAS, que
llena `tools/fetch_runtime_wheels.py`), sin internet, o desde PyPI, con «Permitir acceso en
línea» de Blender activado. Va a los datos de usuario de la extensión (`runtime/`).

## Contenido

| Ruta | Qué hay |
| --- | --- |
| `geoblender/` | La extensión (id `geoblender`): lo único que se empaqueta |
| `tools/` | Herramientas de desarrollo, solo con la biblioteca estándar |
| `tests/` | Pruebas unitarias, dentro de Blender, del propio arnés (`tests/arnes`, con `--completo`), de referencia, de rendimiento y de los bancos privados; las pesadas de una spec, junto a las demás pero llamadas `milestone_*.py`, solo las ejecuta `--completo` |
| `assets/` | Fuentes SVG de los iconos y de la imagen de bienvenida (CC0); sus PNG los genera `tools/build_icons.py` |
| `packaging/` | Plantilla de aplicación «Geoblender» (con sus ficheros generados) y lanzador `Geoblender.cmd`; no se empaquetan en la extensión |
| `LICENSE`, `LICENSES/`, `REUSE.toml` | Licencia del código y licencias de los activos y de los datos de terceros |
| `dist/`, `.deps/` | Salidas locales (el zip, las ruedas extraídas para las pruebas y el motor de cálculo de pruebas, `.deps/runtime/`); no se versionan |

## Documentación

Para desarrollar hace falta la documentación interna de IMGA: manda sobre el código y dice
cómo se trabaja. Se coloca como **carpeta madre** de este repositorio (el código, en su
subcarpeta `Geoblender`) o se indica con la variable `GEOBLENDER_DOCS_DIR`. Las
herramientas la encuentran así, y `tools/check_docs.py` la comprueba.

Se trabaja con *Spec-Driven Development*: ninguna funcionalidad sin una especificación
aprobada por una persona de IMGA, y ninguna tarea sin una prueba que falle primero. Los
agentes de IA leen [`AGENTS.md`](AGENTS.md), que les remite a la documentación.

## Órdenes de desarrollo

Desde la raíz de este repositorio, en PowerShell y siempre con el Python de Blender:

```powershell
$PY = "C:\Program Files\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe"
& $PY -B tools/check.py          # la definición de «verde» (≤ 48 s, sin el paso «motor»)
& $PY -B tools/check.py --completo  # además, los pasos «motor», «arnés» y «hito» (unos 210 s)
& $PY -B tools/check_docs.py     # comprobación de la documentación
& $PY -B tools/dev_install.py    # instala la extensión en un perfil de Blender aislado
& $PY -B tools/build.py          # valida el manifiesto y genera el zip en dist/
& $PY -B tools/fetch_wheels.py   # descarga las ruedas fijadas (lo hace una persona)
& $PY -B tools/lock_runtime.py   # rellena el lock del motor de cálculo desde PyPI (una persona)
& $PY -B tools/fetch_runtime_wheels.py  # deja en el almacén las ruedas del motor (una persona)
& $PY -B tools/make_runtime.py   # crea el motor de cálculo de pruebas en .deps/runtime/
& $PY -B tools/gen_crs_catalog.py  # regenera el catálogo de CRS (GEOBLENDER_PROJ_BIN)
& $PY -B tools/build_icons.py    # SVG de assets/icons → PNG de los iconos (--check: solo compara)
& $PY -B tools/make_app_template.py     # genera los ficheros de la plantilla de aplicación
& $PY -B tools/install_app_template.py  # instala la plantilla y el lanzador (--desinstalar)
& $PY -B tools/install_hooks.py  # ganchos de git, una vez por clon (--comprobar)
& $PY -B tools/publish.py        # sube a GitHub y refleja en el NAS (solo quien publica)
```

| Orden | Opciones |
| --- | --- |
| `tools/check.py` | `--completo` (añade las pruebas unitarias de los paquetes de dominio con el motor de cálculo de pruebas, el paso «motor», las del arnés que lanzan Blender entero, `tests/arnes`, y las pruebas de hito, `milestone_*.py` de `tests/unit` y de `tests/blender`, el paso «hito»: la publicación las pide siempre), `--rendimiento` (requisitos de rendimiento, también dentro de Blender), `--banco` (bancos privados) y `--documentacion` (añade la comprobación de la documentación; sin ella, «omitido») |
| `tools/check_docs.py` | `CARPETA` (la documentación, si no es la carpeta madre ni la de `GEOBLENDER_DOCS_DIR`) |
| `tools/dev_install.py` | `--perfil CARPETA`, `--abrir` (Blender con interfaz) y `--desinstalar` |
| `tools/build.py` | `--probar-instalacion` (instala el zip en un perfil limpio y lo desinstala) |
| `tools/fetch_wheels.py` | `--desde CARPETA` (almacén de ruedas, sin red) |
| `tools/lock_runtime.py` | `--desde CARPETA` (almacén con las ruedas del lock; los metadatos siempre salen de la API JSON de PyPI) |
| `tools/fetch_runtime_wheels.py` | `--wheelhouse CARPETA` (el almacén; si no, el de `GEOBLENDER_WHEELHOUSE`, que tiene que existir). Solo deja una rueda si su huella es la del lock |
| `tools/make_runtime.py` | `--wheelhouse CARPETA` (sin red; sin ninguna opción, el de `GEOBLENDER_WHEELHOUSE`) o `--pypi`. Usa la misma cadena que el producto: instalar, verificar y adoptar |
| `tools/gen_crs_catalog.py` | `--comprobar` (genera en memoria y compara con el catálogo guardado, sin escribir) |
| `tools/build_icons.py` | `--check` (fuentes, PNG y manifiesto al día, sin Blender), `--fuentes CARPETA` y `--salida CARPETA` |
| `tools/make_app_template.py` | `--salida CARPETA` (por defecto, `packaging/app_template/Geoblender/`) |
| `tools/install_app_template.py` | `--perfil CARPETA` (un perfil de Blender como el de `BLENDER_USER_RESOURCES`; por defecto, el del usuario), `--lanzador CARPETA` (por defecto, el escritorio) y `--desinstalar` |
| `tools/install_hooks.py` | `--comprobar` (solo dice si los ganchos están activos) |
| `tools/publish.py` | `--confirmo HASH` (sube: el hash corto que la orden enseñó), `--destino CARPETA` (si no, `GEOBLENDER_NAS_ESPEJO`), `--solo-espejo` (sin comprobar el código ni subirlo) y `--rehacer-estado` (ver abajo) |

`tools/check.py` ejecuta las pruebas, también dentro de Blender, y comprueba por máquina las
reglas de arquitectura, licencias y codificación. Termina en `VERDE`, en `VERDE CON
OMISIONES (n)` si falta un recurso opcional (con la orden que lo instala) o en `NO VERDE`.
Su paso «clientes» (`tools/check_client_data.py`) comprueba que en los ficheros versionados,
con sus rutas, no entra ningún dato de un cliente: la lista de lo prohibido está en la
documentación y el código no la lleva. Además, todo fichero que no se puede revisar como texto
(imágenes, rejillas, tablas y demás datos, comprimidos y cualquier tipo que no sea código
fuente) tiene que estar aprobado, con su ruta y su sha256, en otra lista de la documentación;
si no, el paso falla y propone la fila que falta. Con `--completo` (lo que pide la
publicación), sin la documentación o sin esas listas es un fallo; en la comprobación de cada
tarea, sin documentación se omite y el resumen lo avisa. No se puede desactivar.

## Ganchos de git

Una vez en cada clon, `tools/install_hooks.py` activa los ganchos de `tools/githooks`:
`commit-msg` y `pre-commit` buscan lo prohibido en el mensaje y en lo preparado, y
`pre-push` solo deja salir `main`, sin borrados, con la autorización de un solo uso que da
`tools/publish.py` y tras volver a escanear todo lo que saldría. Sin las listas de la
documentación bloquean, también en una rama anterior a los ganchos. `git` permite saltarlos
(`--no-verify`, entre otras formas): no se hace.
Sin `--completo` (la comprobación de cada tarea, en ≤ 48 s; con `--completo`, unos 210 s)
no ejecuta las pruebas del propio arnés que lanzan Blender entero, ni el paso «motor», ni
las pruebas de hito (`milestone_*.py`: lo que pesa de una spec, que el «verde» no descubre), y
lo dice antes del resultado. Solo se ejecuta un
`tools/check.py` a la vez en el equipo, sea de la carpeta que sea (de este repositorio o de
un *worktree*): dos a la vez compiten por los procesadores, tardan más y las pruebas que miden
tiempos fallan. El cerrojo es `%LOCALAPPDATA%\Geoblender\check.lock`, que el sistema suelta
aunque la comprobación se cierre de golpe (no hay que borrarlo); si otra lo tiene, la nueva
escribe `ESPERANDO: …` con su pid y su carpeta y espera, y su tiempo se cuenta desde que
empieza de verdad. `tools/publish.py` espera igual. Los pasos van uno
tras otro, pero las pruebas unitarias se reparten en 18 procesos (`tools/unittest_part.py`),
los casos de referencia en 6 y las de Blender en 7 Blender (`tools/run_blender_tests.py
--parte i/n`) que se ejecutan a la vez, sin pasar del número de procesadores; cada prueba, en
uno solo. El reparto usa la duración de cada módulo de pruebas en la comprobación anterior,
que se guarda en `%TEMP%\geoblender-tiempos\` (un fichero por carpeta del código); sin ella,
la primera vez o si se borra, es por número de pruebas. Con esas duraciones, los procesos de
cada paso se reparten los módulos según acaban (`--cola`, una carpeta que comparten en la
temporal de la comprobación): cada uno empieza por uno de los que más tardan y, al acabarlo,
toma el siguiente que ninguno ha tomado; los de pruebas unitarias no importan los ficheros
de los demás. Cada proceso dice al terminar `PARTE i de n: m de M módulos` (o, sin
duraciones, antes de empezar, `PARTE i de n: r de T pruebas`). Los
módulos de pruebas con la misma `PART_AFFINITY` (los que pasan las reglas por todo el
repositorio, y los que las pasan por la extensión) van al mismo proceso: las reglas leen y
analizan cada fichero una sola vez por proceso, y así lo comparten. Los Blender comparten una
copia de la extensión que `tools/check.py` prepara y compila mientras corren las pruebas
unitarias (en `copia\` de su carpeta temporal; `run_blender_tests.py --copia`); si no puede,
lo avisa y cada uno hace la suya. Dentro de Blender, las clases de pruebas que no prueban el
registro dejan la extensión deshabilitada con sus módulos cargados al terminar
(`tests.support.blender_ext.release`), y la siguiente la vuelve a registrar sin importarla de
nuevo; las que lo prueban parten de cero y, al terminar, devuelven esos módulos
(`blender_ext.fresh`). Un módulo de pruebas de Blender que deja el proceso más lento para
los que vienen detrás (el que inicia la GPU) declara `RUN_LAST = True` y se ejecuta el
último de su Blender, que después no toma más módulos; en la cola no va al final, sino
donde lo que queda detrás ocupa a los demás Blender mientras tanto. Las órdenes de Python
de la comprobación van con `-B` (nada compilado junto a las fuentes) y leen el código
compilado de la extensión, las pruebas, las herramientas y la biblioteca de Python de
`%TEMP%\geoblender-pyc\` (una carpeta por carpeta del código, que la comprobación pone al
día al empezar, en otro hilo, y que se borra sola cuando su carpeta del código ya no
existe; lo del repositorio se valida por el hash de cada fuente, así que una fuente cambiada
nunca usa lo compilado antes). Las bases de RecMin sintéticas de las pruebas se crean una
vez por guion y motor en `%TEMP%\geoblender-datos\` (se comprueba la huella de cada una
antes de copiarla, y la que nadie usa en 30 días se borra); las pruebas de su guion las
crean cada vez.
Con `--completo`, si existe el motor de cálculo de pruebas
(`tools/make_runtime.py`), el paso «motor» ejecuta otra vez las pruebas unitarias de los
paquetes de dominio con su numpy, a la vez que las de Blender (spec 004, RF-004-28), en 16
procesos como mucho repartidos entre las carpetas por lo que tardaron (6 por carpeta la
primera vez); sin él, se omite con `[ENTORNO] runtime` y el resultado es `VERDE CON
OMISIONES`. La comprobación de cada tarea no lo ejecuta (spec 004, versión 0.4): son las
mismas pruebas que ya pasan con el numpy de Blender, y con él no cabía en 40 s.

## Variables de entorno

Todas son opcionales y empiezan por `GEOBLENDER_`. La primera la lee Geoblender en cada
equipo; las demás, las herramientas de desarrollo y las pruebas.

| Variable | Para qué |
| --- | --- |
| `GEOBLENDER_READ_ONLY_DIRS` | Carpetas en las que Geoblender nunca escribe (las de los expedientes de clientes), separadas por «;»: cada una, una ruta completa con su unidad (`X:\…`) o de red (`\\servidor\…`); una unidad de red y su ruta de red son la misma carpeta, y no se distinguen mayúsculas. La define IMGA en cada equipo, y cada persona puede añadir las suyas en las preferencias de Geoblender («Carpetas de solo lectura»), donde se ven también las de la variable. Un proyecto dentro de una de ellas se abre en solo lectura, sin cerrojo y sin migrarlo; en ellas no se crea un proyecto, ni se saca o se publica una copia local, ni escribe ninguna exportación. Si ni la variable ni las preferencias declaran ninguna, Geoblender avisa una vez por sesión y en Ayuda ▸ Diagnóstico de la instalación (spec 008) |
| `GEOBLENDER_DOCS_DIR` | Carpeta de la documentación, si no es la carpeta madre de este repositorio |
| `GEOBLENDER_NAS_ESPEJO` | Carpeta del NAS donde se refleja la carpeta del proyecto; solo la define quien publica. Las órdenes que lanzan las herramientas y las pruebas la reciben como `GEOBLENDER_NAS_VIGILADO`, que nada usa como destino: no se define a mano |
| `GEOBLENDER_BLENDER` | Ruta a `blender.exe` o a su carpeta, si Blender 5.2 no está en la ruta por defecto (también para el lanzador `Geoblender.cmd`) |
| `GEOBLENDER_DEV_PROFILE` | Perfil aislado de desarrollo; por defecto, `%LOCALAPPDATA%\Geoblender\dev\blender-5.2`. Nunca en una unidad de red |
| `GEOBLENDER_WHEELHOUSE` | Almacén de ruedas del que `tools/fetch_wheels.py` (y `tools/lock_runtime.py`) copian sin descargarlas, que `tools/fetch_runtime_wheels.py` llena con las del motor de cálculo y del que `tools/make_runtime.py` instala el motor de pruebas. En Geoblender, el almacén se elige en las preferencias («Carpeta del almacén de ruedas») |
| `GEOBLENDER_BANK_A_DIR` | Banco privado A: la carpeta de sus datos, en solo lectura y solo con `--banco` (comparaciones de la topografía, la cubicación, las restricciones, el diseño y la planificación frente a un caso privado) |
| `GEOBLENDER_RECMIN_BANK_DIR` | Banco privado de RecMin: la carpeta de la base real de sondeos, solo lectura y solo con `--banco` (su importación frente a una lectura directa con el motor de Access de 64 bits, que lo necesita: recuentos por tabla, suma por elemento, hash de contenido y carpeta intacta, spec 005) |
| `GEOBLENDER_BANK_B_DIR` | Banco privado B: la carpeta de sus datos, en solo lectura y solo con `--banco` (comparaciones de la planificación de avances y de las escombreras y el balance frente a un caso privado) |
| `GEOBLENDER_QGIS_DIR` | Instalación de QGIS 4.2 (la carpeta con `bin\ogrinfo.exe`) para las pruebas de compatibilidad con su GDAL (`ogrinfo`, `gdalinfo`, `validate_gpkg.py` y el Python de QGIS con `osgeo`): el GeoPackage del proyecto, los GeoTIFF y los entregables de la topografía (la misma georreferencia y las mismas cotas) y las ediciones como las de QGIS de la procedencia; y para las que preguntan a QGIS con PyQGIS sin interfaz (Qt `offscreen` y un perfil temporal, sin tocar el QGIS abierto de la persona), como que carga el estilo por defecto de las curvas de nivel y dibuja las maestras más gruesas. Sin ella se omiten con `[ENTORNO] qgis` |
| `GEOBLENDER_NET_TEST_DIR` | Carpeta de red para las comprobaciones manuales; nunca en la carpeta de expedientes de clientes |
| `GEOBLENDER_PROJ_BIN` | Carpeta con `projinfo` y `cs2cs`, para regenerar el catálogo de CRS |
| `GEOBLENDER_TEST_RUNTIME_SITE` | Otra ubicación del motor de cálculo de pruebas (su carpeta `site`), en lugar del de `.deps/runtime/` |
| `GEOBLENDER_CHECK_LOCK` | Otro fichero para el cerrojo de `tools/check.py`, en lugar de `%LOCALAPPDATA%\Geoblender\check.lock` (las pruebas lo usan en una carpeta temporal). `GEOBLENDER_CHECK_LOCK_HELD` la pone `tools/check.py` en sus órdenes: no se define a mano |

Las rutas a datos privados solo llegan por variables: nunca se escriben en el código
ni se copian al repositorio, y se leen en solo lectura.

## Quién publica, y cómo

Una sola persona de IMGA sube el código a GitHub (repositorio privado) y refleja la carpeta
del proyecto (la documentación, con este repositorio dentro) en el NAS, siempre con
`tools/publish.py` (spec 007). Las demás trabajan en ramas y le entregan su trabajo. Nunca
`git push` a mano ni fusiones en la web de GitHub. **Se sube solo cuando la persona
responsable lo pide, cada vez, y después de ver lo que va a salir.**

`tools/publish.py` se niega (sin subir ni copiar nada) si los ganchos no están activos, si
este repositorio no está en la carpeta `Geoblender` de la documentación, si alguno de los dos
árboles no está limpio o en una rama, si el destino no vale (la carpeta del proyecto, la raíz
de una unidad, la carpeta de expedientes de clientes…) o si la configuración de git lleva
credenciales. Para subir, solo desde `main`, pregunta a `origin` qué tiene y escanea **todo lo
que saldría** (cada commit que falta allí, con el contenido de lo que añade o cambia aunque
otro lo quite después, rutas, mensajes, autores y nombres); falla sin las listas de la
documentación, sin respuesta del remoto, con un hallazgo o si no es un avance (nunca fuerza).
Enseña el remoto, los commits, los ficheros y los binarios y, **sin `--confirmo` con el hash
corto que acaba de enseñar, termina con el código 4 sin hacer nada**. Con la confirmación,
ejecuta `tools/check.py --completo` y `tools/check_docs.py`, vuelve a escanear, sube `main`
sin etiquetas ni otras referencias y hace el espejo: copia solo lo que cambió y comprueba el
resultado. `--solo-espejo` (el NAS, sin subir) no pide confirmación.

El espejo no copia nunca las carpetas de datos privados que declara el proyecto (solo en el PC), ni `dist/` y
`.deps/` de la raíz de cada repositorio, `__pycache__/`, `*.pyc` y similares; si el NAS ya tuviera una
copia de una de ellas, no la toca y el informe la nombra (se borra a mano).

El espejo **avisa y no borra**: guarda en `%LOCALAPPDATA%\Geoblender\espejo` el estado del
último espejo de cada destino y, si desde entonces alguien creó, cambió o borró algo en el
NAS, para con el código 3 (`CAMBIOS EN EL DESTINO`), lo lista y dice cómo traerlo al PC; no
copia ni borra nada. `--rehacer-estado` toma el NAS como está solo si nada se pierde (por
ejemplo, tras un `git status` lanzado allí, si el PC tiene todos sus commits).

Códigos: 0 publicado, 1 árboles, ganchos, escaneo, comprobaciones, subida o espejo, 2 uso,
estructura, destino o credenciales, 3 cambios en el destino, 4 sin confirmar (se enseñó lo
que saldría y no se hizo nada).

## Licencia

El código es software libre bajo la **GNU GPL v3.0 o posterior** (`GPL-3.0-or-later`), con
el texto en [`LICENSE`](LICENSE). Los activos propios se publican como **CC0-1.0**, y las
dependencias tienen licencias compatibles con la GPLv3. Los cambios, en
[`CHANGELOG.md`](CHANGELOG.md).
