# Historial de cambios

Todos los cambios relevantes de Geoblender se anotan aquí, escritos para quien lo usa.

Formato basado en [Keep a Changelog 1.1.0](https://keepachangelog.com/es-ES/1.1.0/).
Versionado según [SemVer 2.0.0](https://semver.org/lang/es/); la versión vive en
`geoblender/blender_manifest.toml`. Mientras la versión sea 0.y.z, cualquier cosa puede
cambiar.

## [Sin publicar]

Geoblender 0.1.0 ya se instala (spec 001), crea y abre proyectos con su sistema de
referencia y su origen local (spec 002), tiene su interfaz (spec 003), ejecuta los cálculos
largos en segundo plano, con un motor de cálculo opcional (spec 004), registra la procedencia
de los parámetros, las entradas, las operaciones y las cifras del proyecto (spec 008) y tiene
su primera función minera, la topografía base: MDT, rejilla de cálculo de paso exacto, TIN,
curvas de nivel y su intercambio con QGIS (spec 006); la segunda, los sondeos: importar tablas y
bases de RecMin, validarlos, calcular sus trazas y verlos en 3D (spec 005). Y la vista de Blender
se pone al día desde el proyecto: marca lo que ya no está al día, lo vuelve a cargar con F5,
ofrece abrir el proyecto de una vista y enseña la ficha del objeto activo, el inventario del
proyecto y las cifras de la selección (spec 010). Y el proyecto tiene versiones con su estado y
sus revisiones, que se congelan en instantáneas que no cambian y se pueden reproducir meses
después, y las decisiones de la propiedad (spec 009). Y cubica: entre dos superficies, por fase,
banco y unidad, con el escombro en su sitio y cada material pesado según su estado, con sus
cifras de la versión (spec 011). Y sabe dónde no se puede cortar ni rellenar: declara el límite
legal y el perímetro de actuación, guarda las restricciones tipadas que también se editan en QGIS,
busca lo intocable por sector, lo compila todo a máscaras sobre la rejilla del proyecto y verifica
en m³ por recinto cualquier superficie de diseño (spec 012). Y calcula el diseño de rejilla:
envolventes de pendiente acotada hacia arriba y hacia abajo de unas semillas, perfiles de banco
con nombre, y el escalonado en corte y en relleno, anclado a cotas absolutas, con la berma de cada
sector, el recorte final y las cotas reales de las bermas, todo visto antes de calcular y
confirmado antes de escribirse (spec 013). Y diseña la cantera completa: el recinto excavable de las
restricciones con las semillas en su coronación, los fondos por polígonos, los corredores, las zonas
a conservar, la superficie final y la de explotación con su orden y su clasificación en desdoblado y
relleno, la transición del borde con el terreno no afectado, el diseño «solo relleno» y el ajuste a
un límite nuevo (spec 014, en curso; sus órdenes ya están disponibles en sus menús). Y pone sobre ella
las entidades de diseño: la plataforma, que se aplica en cadena sobre una superficie, declara lo que
prohíbe a los demás operadores y dice en qué se apoya (spec 015, hecha a falta de verla en pantalla). Y
detecta los acopios de un levantamiento con su plano de base, su huella y su volumen, los retira con lo que se les
apoyaba a la vista, hace el contrafuerte con el pie libre en lo que se admite y los cuerpos apoyados por espesor, y
la verificación de los límites distingue el corte de terreno del de acopios (spec 016, cerrada el 20/11/2026 y vista
en pantalla con eventos simulados, sin ratón real). Y traza pistas y rampas con su perfil, su ruta de mínimo coste con 16 rumbos, su eje con
curvas, su rasante acotada y su sección grabada, y dice a dónde se llega a pie y qué bermas, plataformas y zonas «requiere acceso» quedan
comunicadas, que la verificación de los límites ya comprueba (spec 017, cerrada el 22/11/2026 y vista en pantalla con eventos simulados, sin ratón real). Y saca
los bancos de una corta como polilíneas con cota, desde un fondo o desde un límite, con una roseta de taludes, rampas en espiral y en zig-zag, la línea de cielo y la
superficie de la corta (spec 018, cerrada el 25/11/2026; abierto: el contraste con un caso privado, que no concluyó, y la cifra de un ingeniero de IMGA). Y reparte el
estéril: escombreras por tongadas con su curva de capacidad, y un balance de tierras por periodo con el K máximo con el que todavía cabe y el aviso de lo que no cabe (spec 031, cerrada el 30/11/2026; abierto: la cifra de un ingeniero de IMGA, lo que no se pudo contrastar con casos privados y parte de la comprobación en pantalla). Y la corta lleva **rampas por guía**: una guía en planta, el eje apoyado en la cara, revueltas, rellanos y apartaderos, la rampa insertada en los bancos en desmonte o sobre lo que se deja, con sus cifras, también en cada avance de un plan (spec 032, hecha a falta de su verificación, de verla en pantalla y de su cierre; abierto: el contraste con un caso privado, que pide una rampa con dos modos). Y saca **perfiles** de varias superficies a lo largo de cualquier línea y en serie, vistos en su propio plano y guardados como datos, y las **curvas y líneas de rotura** de los diseños a la cota real de cada berma, por capas para QGIS (spec 028, verificada y vista en pantalla, a falta del cierre de Samuel; abierto: el DXF, que espera a la spec 023, el contraste con un caso privado y la cifra de un ingeniero de IMGA). Lo de
la spec 002 está comprobado también con QGIS 4.2 sin su interfaz (PyQGIS) y en la red con un
solo equipo; falta con dos equipos a la vez, y que IMGA acepte esas pruebas de QGIS y, en lugar
de la del panel del proyecto, las de la interfaz de la spec 003. Lo de la spec 003 está
comprobado en una pantalla de 1920 × 1080
con Windows al 125 %, salvo algunas teclas en modo Blender, la lista de F3 en los dos modos, la
barra T de Blender, la fila 1, el clic derecho, Mayús+Alt+B y la chincheta, la fila 2 en
edición, dos idiomas de entrada, la plantilla instalada en el Blender de cada uno, la revisión
de los iconos y la lectura de la barra con tres ingenieros. Lo de la spec 004 está comprobado en
esa misma pantalla, con el motor de cálculo instalado desde un almacén de ruedas en el disco
del equipo; falta el almacén del NAS de IMGA. Lo de la spec 008 está comprobado con Blender
5.2.1 sin su interfaz, con datos sintéticos (también el volumen de un proyecto grande), con el
GDAL de QGIS 4.2 y con QGIS 4.2 sin su interfaz (PyQGIS: una capa del proyecto editada y lo
importado protegido), migrando un proyecto creado con la spec 002, en la pantalla de referencia
(paneles, diálogos, barra de estado y Ctrl+Z) y en `Z:` con un proyecto entero el 10/10/2026;
faltan con QGIS con su interfaz y la demostración de sus cuatro escenarios con un ingeniero. Lo de la spec 006 está
comprobado con Blender 5.2.1 sin su interfaz, con datos sintéticos y casos de referencia
analíticos (también de un proyecto grande), con el GDAL de QGIS 4.2 y con QGIS 4.2 sin su
interfaz (PyQGIS), y en la pantalla de referencia el 12 y el 14/10/2026 (del MDT a la vista, el
TIN con roturas, las curvas con maestras, los niveles de detalle, la interfaz y la procedencia);
faltan que un ingeniero de IMGA haga sin ayuda el recorrido completo hasta QGIS (CE-006-04) y la
comparación con un MDT privado (CE-006-05), que se ejecuta a petición. Lo de la spec 005
está comprobado con Blender 5.2.1 sin su interfaz, con datos sintéticos (también del tamaño de una
campaña de 2 000 sondeos) y casos de referencia analíticos, con bases de RecMin sintéticas de los
dos formatos, con el GDAL de QGIS 4.2 y con QGIS 4.2 (sin su interfaz y, la vista 3D, con ella),
y en la pantalla de referencia el 15/10/2026 (la importación, la base de RecMin, la vista y la
procedencia; lo que salió se corrigió después, con sus pruebas); faltan que un ingeniero de IMGA
importe la base de ejemplo y la vea en 3D sin ayuda (CE-005-04), la comparación con una base real
de RecMin (CE-005-05), que se ejecuta a petición, y los puestos de IMGA con el motor de Access. Lo
de la spec 010 está comprobado con Blender 5.2.1 sin su interfaz, con datos sintéticos (también
con el volumen de un proyecto grande: 20 000 datos en el proyecto y 200 en la vista) y en `Z:`, y
el recorrido del MDT y los sondeos, con las órdenes reales, y en la pantalla de referencia el
18/10/2026 sin ratón; falta, con el ratón, Esc a mitad de F5, «Ahora no», recuperar la última
sesión y los paneles a 1920 px. Lo de la spec 009 está comprobado con Blender 5.2.1 sin su
interfaz, con las órdenes reales y un proyecto sintético (sus dos escenarios de principio a fin),
con QGIS 4.2 sin su interfaz y en `Z:`; falta verlo en la pantalla de referencia (el control de
la versión activa, el avance de congelar, los colores del Outliner, el renombrado y los
diálogos). Lo de la spec 011 está comprobado con Blender 5.2.1 sin su interfaz, con las órdenes
reales y un proyecto sintético (sus cinco escenarios de principio a fin, dos veces, con las mismas
cifras), con casos de referencia analíticos, con datos de un proyecto grande y en `Z:`,
y en la pantalla de referencia el 24/10/2026 con la escala 1,0 (los diálogos, el avance y Esc, la
rejilla de diferencias en la vista y el panel; lo que salió se corrigió después, con sus
pruebas); faltan la pantalla con la escala 1,25, el CSV abierto en Excel y el GeoTIFF en QGIS,
que un ingeniero de IMGA entregue sin ayuda la cubicación de un levantamiento y la comparación
con un caso privado, que se ejecuta a petición. Lo de la spec 012 está comprobado con
Blender 5.2.1 sin su interfaz, con las órdenes reales y un proyecto sintético (sus cinco
escenarios de principio a fin, en dos procesos, con las mismas cifras), con casos de referencia
calculados a mano (los recuentos de celdas, las zonas, el perímetro, el redibujado y las
versiones) y con datos del tamaño de un proyecto grande (500 restricciones, varios millones de celdas y
diez capas de 10.000 entidades) en disco local, y pasó su verificación única (01/11/2026), cuyos
hallazgos ya están corregidos; faltan verlo en la pantalla de referencia, la capa de restricciones
editada en QGIS 4.2, las medidas en `Z:`, la comparación con un caso privado, que se
ejecuta a petición (CE-012-08), que un ingeniero de IMGA declare los límites y las restricciones de
un GeoPackage sintético, busque los intocables de un sector y verifique un diseño en menos de 15
minutos y sin ayuda (CE-012-09). Con varios límites legales, la zona, la cifra y la banda hacia
dentro de cada uno son las suyas y no las de la unión (el hallazgo F-1 de esa verificación, decidido
por Samuel el 01/11/2026 y corregido). Las llamadas de «Recalcular lo obsoleto» tardan de 0,40 a
0,55 s, más que los 0,2 s de las demás (el contrato de la spec 008). Lo de la spec 013 está
comprobado con Blender 5.2.1 sin su interfaz, con las órdenes reales y un proyecto sintético (sus
escenarios E1 a E5 de principio a fin: semillas, vista previa, envolvente, escalonado en corte y en
relleno, confirmar, congelar, reproducir y exportar), con casos de referencia calculados a mano (el
cono de un punto, el punto fijo, el escalonado de referencia, la berma de 14,46 m, el recorte
final, las máscaras, la corta circular de 1.308.944 m³) y con datos de un proyecto grande
(una rejilla de varios millones de celdas, 20 sectores, 10 perfiles y 500 restricciones) en disco
local, y pasó su verificación única (04/11/2026), cuyos hallazgos ya están corregidos (la marca de la
búsqueda pendiente sale también junto a las cifras); faltan verlo en la pantalla
de referencia (los colores de la vista previa, los diálogos, el avance y Esc, la barra N «Diseño»),
el GeoTIFF abierto en QGIS 4.2, las medidas en `Z:`, la comparación con un caso privado,
que se ejecuta a petición (CE-013-10), y que un ingeniero de IMGA defina una semilla, elija un
perfil y un sector con talud impuesto, revise la vista previa y confirme una superficie de diseño en
menos de 15 minutos y sin ayuda (CE-013-11). Lo de la spec 014 está comprobado con Blender 5.2.1 sin
su interfaz, con las órdenes reales y proyectos sintéticos (las dos superficies con los dos órdenes,
su clasificación y «explotación hasta la final», la transición, «solo relleno», la comprobación al
compilar las máscaras, el ajuste y la exportación), con casos de referencia calculados a mano
(CE-014-01 a CE-014-08: las semillas en toda la ladera, la zona a conservar, el corredor de 200 m,
100 diseños con los dos órdenes cuadrados con la cubicación, la zona de 2 ha sin explotar, el escalón
creado junto a un escarpe, el tendido junto a un intocable y el ajuste con la cara de cada perfil) y con datos del
tamaño de un proyecto grande (varios millones de celdas y 20 sectores) en disco local, y pasó su
verificación única (13/11/2026), cuyos hallazgos ya están corregidos (los que pedían una decisión,
con la que tomó Samuel ese día); faltan verlo en la pantalla de referencia, el GeoTIFF abierto en
QGIS 4.2 con su ventana, las medidas en `Z:`, la comparación con un caso privado
(CE-014-09) y que un ingeniero de IMGA diseñe una cantera con dos superficies, revise la
clasificación y la cree en menos de 20 minutos (CE-014-10).

### Añadido

- **Perfiles, curvas y líneas de rotura** (spec 028, R-31 y R-61; **verificada y vista en pantalla con el ratón real, pendiente del cierre de Samuel**; guía de uso: `docs/usuario/perfiles-curvas-y-roturas.md`). Los dos entregables que más se repiten en un proyecto después de las cifras, los perfiles y las curvas con sus líneas de rotura, salen ya de Geoblender, sin capturas, sin proyecciones que los deformen y sin un guion a medida.
  **Perfil de superficies** (Topografía ▸ Perfiles, Mayús+Alt+P) pide las superficies —cada una por su nombre, con su versión y su estado; propuestas, el terreno y las de la versión activa— y abre la disposición **«Geoblender · Diseño y perfil»**: en la planta, cada clic añade un vértice de la traza (Retroceso quita el último; `L` toma la línea de una capa del proyecto que está bajo el ratón) y el **alzado**, en su propia área, se dibuja al momento **en el plano del perfil**: la abscisa es la distancia real a lo largo de la traza, también en una traza oblicua, nunca proyectada sobre el Este o el Norte. Cada superficie lleva su trazo, su color y su rótulo, con la leyenda, las abscisas y las cotas en m con dos decimales y coma, y los tramos sin dato como huecos, sin unir. Con el ratón sobre el alzado se leen la abscisa, X, Y y la cota de cada superficie, con su marca en la planta; el cursor y su marca nunca entran en lo guardado ni en lo exportado. Mientras se dibuja **no se escribe nada**: el perfil es «provisional (sin guardar)» hasta que **Intro** abre «Guardar perfil de superficies…». Se guarda **como datos, no como imagen** —la traza, las superficies con su hash de contenido y las estaciones con su abscisa, X, Y y cotas en float64, CALCULADO—, en el proyecto o, si alguna superficie es de una versión, en ella. Si cambia una superficie o la capa de la traza, el perfil queda **obsoleto** con su causa y «Recalcular lo obsoleto» lo rehace; **Abrir perfil…** abre cualquiera guardado tal como se guardó, y su ficha, «Abrir en el alzado». Esc, conmutar a Blender (Ctrl+F10) u otro proyecto quitan la traza y el alzado sin dejar nada.
  **En el alzado** (con la herramienta y con un perfil abierto): **`V`** recorre la exageración vertical —H = V al abrir, ×2, ×5, ×10 y «ajustada», la mayor de la serie 1, 2, 5 × 10ⁿ con la que el perfil cabe entero—, siempre rotulada con la que se dibuja y **solo en la vista** (lo guardado y el CSV son 1:1); si con la elegida no cabe en alto, se encuadra en el medio de sus cotas y **Mayús+rueda o Ctrl+rueda** sobre el alzado lo desplaza. **`A`** (o **Área entre dos superficies del perfil…**) da el área de una superficie por encima y por debajo de otra, en m², CALCULADO, sin escribir nada; los tramos sin dato no cuentan. A la escala 1,5556 el área del alzado crece hasta un alto útil mínimo, el eje de cotas lleva siempre dos rótulos y la leyenda y la lectura del cursor no tapan las líneas.
  **Serie de perfiles…**: con una línea de una capa del proyecto como eje, la abscisa inicial, el paso y los semianchos a la izquierda y a la derecha, un transversal en cada abscisa, **perpendicular al eje** (±0,01°), de izquierda a derecha mirando en su sentido, con su nombre por el PK («P-0+050») y, si se marca, el **longitudinal**. Antes de crearla dice cuántos perfiles saldrán, dónde se guardan y los pares de transversales que se cortan en una curva cerrada del eje, **sin recortar ni mover ninguno**; un paso mayor que el eje se rechaza con su valor. Al crearla se abre su primer perfil con dato y **Av Pág** y **Re Pág** pasan al siguiente y al anterior («2 de 12»), con la exageración elegida. Propone el primer nombre libre; con el de una serie guardada pide «Sustituir lo guardado» y dice cuántos perfiles se pierden; sin capas de líneas en el proyecto sale en gris con su motivo.
  **Exportar perfiles…** escribe el CSV de un perfil o de una serie guardados: una fila por estación con el perfil, la abscisa, X, Y y la cota de cada superficie (m, coma decimal; un hueco, la celda vacía), con una cabecera que da el proyecto, el CRS, la referencia vertical y cada superficie con su versión, su estado y su hash; UTF-8 con BOM y «;», como el de la cubicación. Reabierto, da las cotas guardadas bit a bit. El fichero propuesto sigue a lo elegido (uno escrito a mano no se toca). No escribe en el proyecto y vale en solo lectura.
  **Curvas y líneas de rotura del diseño…** (Proyecto ▸ Intercambio ▸ Exportar ▸ Terreno y SIG, y también en Diseño ▸ Exportar y en Topografía ▸ Exportar): de una superficie de diseño de la versión activa —una corta, una cantera, una escombrera, el MDT de un avance— escribe un GeoPackage con **una capa por tipo** (curvas, maestras, cabezas y pies de banco, bordes de rampa, bordes de excavación y de relleno, contornos de plataforma), con Z, el CRS del proyecto, sus campos (superficie, versión, cota, altura de banco, banco, longitud, pendiente) y un estilo de QGIS con el nombre y el color del **catálogo de capas** (`CURVAS_1M`, `CURVAS_5M_MAESTRAS`, `ROTURA_CABEZA`, `ROTURA_PIE`, `ROTURA_RAMPA`, `ROTURA_BORDE_EXCAVACION`, `ROTURA_BORDE_RELLENO` y `ROTURA_BORDE_PLATAFORMA`, en ACI; el mismo que usará el DXF de la spec 023), que QGIS 4.2 abre sin editar y con las coordenadas iguales bit a bit a las del proyecto.
  - **Las curvas** son las de la topografía (la equidistancia y las maestras de sus parámetros: 1 y 5 m), con un cambio para los diseños: cada **maestra se traza 0,25 m por debajo de su cota y conserva Z = su cota** (`des.contours.index_offset_m`, ADOPTADO «sin confirmar»), porque sobre una berma llana justo a una cota redonda la curva trazada a la cota exacta deambula por la berma. En una corta de prueba con bermas a cotas redondas, la longitud de las maestras que va por lo llano pasa del **45,9 %** sin desfase al **0,003 %**. Las curvas del terreno no cambian (su desfase sigue en 0).
  - **Las cabezas y los pies salen a la cota real de cada berma** (±1 mm) del escalonado registrado —las polilíneas de una corta, la rejilla de cotas de berma del escalonado o el de una cantera—, **sin suponer nunca bermas en múltiplos de ninguna cota**, cada uno con su tipo, cota, altura de banco, banco y longitud. Las rampas de la corta (también las por guía) y las pistas dan sus dos bordes **de cota variable**, con su pendiente, nunca a la cota de una berma. Una superficie sin escalonado registrado (un terreno importado) no da cabeza ni pie: se dice por qué y qué superficies lo tienen, y se exportan las curvas y los bordes; nunca se deducen bermas de las curvas. Los **bordes** de excavación y de relleno son las líneas, de cota variable, donde el diseño se separa del terreno, cerradas también donde pasa de desmonte a terraplén; los contornos de plataforma, los de las plataformas de la versión.
  - **Filtros** (seis parámetros de la versión, HIPÓTESIS): la rotura a 1,5 m como mucho de una celda de berma y a 2,5 m de una cara de más de 25°, de 6 m o más, con cuatro vértices como poco, simplificada a 0,35 m; el aviso dice cuántas descartó y por qué.
  - **El MDT de un avance** da las roturas del escalonado de la superficie de la que sale su frente, recortadas con el área avanzada y sin astillas; la descripción de cada capa dice de dónde salen. Sin un escalonado del que salgan, solo curvas y bordes.
  - Lo que falta o está obsoleto se calcula **en segundo plano**, con su avance y Esc (cancelado, nada), y se exporta al terminar; antes dice qué se calculará, cuánto tardará y cuántas capas saldrán, y nombra las que no se escribirán por no tener líneas. Las curvas y las roturas quedan en la versión como datos con su procedencia (`des_dcn_` y `des_dbk_`).
  **Verificación:** con Blender 5.2.1 sin su interfaz y datos inventados: un plano inclinado (las cotas del perfil a ≤ 10⁻⁹ m de las analíticas, también en una traza oblicua y a 4,4 Mm al norte), el cono de referencia de la topografía (≤ 0,01 m para radios de 20 m o más; la abscisa medida en el alzado es la longitud real), una serie cada 50 m (perpendiculares a ±0,01° y CSV reabierto bit a bit), cortas y canteras con bermas fuera de los múltiplos de 5 (cada rotura a su cota bit a bit y ninguna en un múltiplo donde no hay berma), maestras sobre bermas redondas (≤ 0,5 %) y el área entre dos superficies (≤ 10⁻⁶ relativo); las capas en QGIS 4.2 sin su interfaz (PyQGIS); la comprobación completa, en verde. **En pantalla con el ratón real** (11/12/2026), los cuatro escenarios sobre la copia de un caso privado, a las escalas 1,0, 1,25 y 1,5556 e ida y vuelta a Blender; sus nueve hallazgos se corrigieron y se volvieron a ver en pantalla con eventos simulados. **Medido** (PC de referencia, Python de Blender; presupuestos de la spec entre paréntesis): el perfil de 5 rejillas de varios millones de celdas sobre una traza de 2 km, **0,27 s** con la primera lectura (1 s); cada actualización del alzado, **74 ms** como mucho (0,2 s); una serie de 60 perfiles, **0,02 s** (5 s); las curvas de 1 m de varios millones de celdas, **1,1 s** (15 s); las roturas de una corta de 20 bancos, **1,4 s** (10 s); 50.000 líneas a GeoPackage, **1,8 s** en disco local y **2,9 s** en la red (15 y 30 s); **184 MB** de pico como mucho (1,5 GB); y **+0,4 s** en la comprobación de cada tarea (3 s). Sin dependencias nuevas.
  **Lo que no hace, y queda abierto:** el **DXF** de los perfiles y de las curvas y roturas espera a la escritura de la spec 023 (en los diálogos, en gris con «DXF: disponible con la spec 023»); el **contraste con un caso privado** no se cumple en la longitud total de las roturas, con la diferencia explicada (la referencia tiene las bermas con pendiente de drenaje, que el escalonado no toma por bermas), y su parte de las bermas fuera de las cotas de anclaje queda abierta porque el caso no trae los datos que las definen; falta la cifra de **una persona de IMGA** (la serie de un frente y su CSV en menos de 5 minutos); no se vieron en pantalla la rueda sobre el alzado, el fichero que sigue a la serie elegida, una serie obsoleta a 1,5556 ni «Serie de perfiles…» en gris sin capas de líneas. Se exporta un perfil o una serie cada vez; las roturas de un avance y el GeoPackage de las roturas se hacen en el hilo de Blender, sin avance; la pestaña «Geoblender · Diseño y perfil» queda en la interfaz de Blender si la herramienta la añadió. Fuera: sondeos, sólidos y bloques cortados por el perfil (R-16), el plano a escala (spec 029) y las roturas de los llanos fuera de una cota de anclaje.

- **Rampa de la corta por guía** (spec 032, R-35 y R-40; **hecha a falta de su verificación única, de verla en pantalla con el ratón real y de su cierre**; guía de uso: §14 de `docs/usuario/corta-por-bancos.md`). La espiral y el zig-zag de la corta piden pies regulares y casi nunca caben en una corta real: la rampa por guía es un **tercer tipo de rampa** de la corta, **«Por guía»**, que hace lo que hace el ingeniero. En **Diseño ▸ Corta por bancos ▸ Rampa por guía…** (o **Añadir rampa por guía…** en la ficha de la corta), usted elige una **guía** en planta —una línea de una capa del proyecto, o la que dibuja en la vista con **Dibujar la guía en la vista…** (clic por vértice, `R` para una revuelta, Intro para guardarla como capa, Esc sin dejar nada)— y fija la cota de arranque (el fondo o una cota) y la tope, la pendiente de diseño, el perfil de pista y el **modo**: **«Ampliar»** (la rampa se excava en la cara y los bancos de encima retroceden) o **«Dentro»** (va sobre material que se deja y no se excava nada fuera de la corta sin rampa). Ninguno de sus valores tiene valor por defecto; el desvío máximo es HIPÓTESIS. La rampa se añade a la corta, que queda obsoleta hasta «Recalcular lo obsoleto»; puede haber varias por corta, con la espiral y el zig-zag.
  **El eje se apoya en la cara**: el borde de la banda del lado del hueco (en «Dentro», el de la roca) va a la curva de nivel de la **cara general** de la corta sin rampa (la que une los pies, o las crestas, sin el escalón de las bermas) a la cota de su rasante, con un **margen**, sin apartarse de la guía más que el **desvío máximo**; donde la curva de nivel tiene esquinas y tramos cortos en los que no caben las curvas del radio mínimo, el eje **se suaviza** dentro del desvío. Las curvas son las de las pistas (el radio nunca baja del mínimo) y la rasante lleva **rellanos** intermedios (por cota o por abscisa), el **rellano final** con su largo y su ancho, **apartaderos** del lado de la cara y, opcionales, **acuerdos verticales** con su Kv. Las **revueltas** se marcan en un vértice de la guía, con su radio interior, su sobreancho y su pendiente: su radio de eje es el interior más media banda más el sobreancho; en un giro de casi 180° la revuelta es una **bombilla** (el arco principal y dos contracurvas del radio mínimo); y en «Ampliar», si su vértice queda fuera de la banda apoyada del lado de la roca, el eje va por la guía y la revuelta **se excava detrás de la cara**. En «Ampliar», la guía puede salir de la corta sin rampa si queda dentro del **corte admitido** (el límite legal y el perímetro de actuación, sin intocables; en un avance, dentro de la corta final). **Cada revuelta acorta el eje**: la guía debe dar longitud de sobra.
  La rampa se **inserta en los bancos** como una berma inclinada: cada berma que cruza queda entera y **entronca** con ella a su cota, ninguna cara pasa de su ángulo y el **caballón** del lado del hueco se rebaja a la rasante en la distancia que se diga. Se **rechaza** sin escribir nada, con la rampa, el campo, el valor, el lugar y qué hacer, lo que no cabe (el desvío, el radio, la tangente o la isla de una revuelta, un rellano o un apartadero fuera de sitio, la guía corta para su rasante, la banda fuera del corte admitido o sobre un intocable o una zona sin rampa, dos rampas que se tocan); y son **hallazgos** la calzada en terraplén (más de 0,5 m sobre su apoyo, HIPÓTESIS) y la berma que queda más estrecha que la del perfil. Da **17 cifras** CALCULADO por rampa (longitudes del eje, de la rampa y de los rellanos, cotas, pendiente media y máxima, radio mínimo, revueltas, rellanos y apartaderos, desvío y retranqueo de la coronación mayores, desmonte de más, lo que se deja, el caballón y el terraplén), los volúmenes por banco, y el volumen de la corta con las rampas es el de sin ellas más el desmonte de más y el caballón, menos lo que se deja y el terraplén, a ≤ 10⁻⁹. Con **vista previa** (la guía discontinua antes de calcular; el eje rotulado cada 50 m, la banda, rellanos, revueltas, lo retranqueado y el terraplén al calcular), progreso por rampa y Esc, y las capas de QGIS (`des_pit_<vNN>` con el eje, la banda, las revueltas y los rellanos, con su estilo). Cambiar la guía en QGIS deja la corta obsoleta con su causa; recalcular da lo mismo que una rampa nueva, y se reproduce sin el proyecto.
  **Por avance** (con la spec 022): «Rampa por guía…» ofrece también los avances de un plan; la rampa se inserta en el frente de ese avance y se graba en su MDT, con sus cifras, sus hallazgos y la capa `res_arl_<plan>_<vNN>`; el frente no se recalibra, pero su desmonte de más cuenta en lo alcanzado y, si lo saca de la tolerancia, se avisa. **Traer las pistas al avance siguiente…** ofrece también las rampas por guía (una copia con su guía en una capa nueva, movida hacia la roca lo que avanzó la cara) y **Quitar una rampa de un avance…** (Planificación ▸ Avance y producción) la quita sin borrar su definición. La accesibilidad de las pistas llega por ella del fondo a la coronación (comprobado en dos avances sintéticos).
  **Verificación:** con Blender 5.2.1 sin su interfaz y datos inventados: los cinco casos de referencia (el eje sobre un fondo poligonal sin lados rectos, a ≤ 1 mm de la construcción a mano, con cada berma que entronca; la guía desplazada dentro y fuera del desvío; una revuelta, un rellano y un apartadero; el terraplén y la banda fuera del límite; el modo «Dentro» sin excavar fuera, con lo que deja a ≤ 0,1 %) de principio a fin y contrastados con un cálculo independiente; las órdenes reales sin pantalla (dibujar la guía, calcular, mover la guía con el GDAL de QGIS y recalcular, «Dentro», Esc, conmutar, reproducir); las capas en QGIS 4.2 sin su interfaz; y dos avances sintéticos con la rampa traída. **Medido** (PC de referencia): una rampa de 1.342 m con 2 revueltas y 3 rellanos en una corta de 12 bancos y 2,3 millones de celdas añade **2,9 s** (≤ 10 s); la llamada más larga del hilo, 0,11 s (≤ 0,2 s), y Esc, 0,11 s; la vista previa de la guía, 0,32 s (≤ 0,4 s). Con el volumen esperado de la spec (4 rampas, 8 revueltas y 60 bancos), las rampas añaden 31,7 s y la llamada más larga llega a 0,23 s (el reparto del volumen por bancos de la corta, dentro del margen del 25 %). Sin dependencias nuevas.
  **Lo que no hace, y queda abierto:** una rampa por guía tiene **un solo modo**; la que arranca sobre roca que deja en el fondo (como «Dentro») y sigue por la cara excavando (como «Ampliar») no se puede hacer, y por eso **no se cumple el contraste con un caso privado** (decisión de Samuel del 04/12/2026: se cierra con él abierto); el **modo por tramos** queda propuesto, sin fecha. Tampoco propone la guía, ni cruza rampas, ni hace peralte o drenaje, ni comprueba la norma. Falta verla en pantalla con el ratón real, su verificación única y la cifra de una persona de IMGA.

- **Escombreras, rellenos y balance de tierras** (spec 031, R-39; **cerrada por Samuel el 30/11/2026** (spec 0.4), con lo abierto anotado en «Abierto al cierre», abajo; verificada y vista en varias pasadas en pantalla con el ratón y el teclado reales, no entera; ADR-0035; guía de uso: `docs/usuario/escombreras-y-balance.md`). En **Restauración ▸ Rellenos y escombreras**:
  **Escombrera por tongadas…** crea un **destino del estéril** —una escombrera exterior o el relleno de un hueco— dentro de un perímetro (los polígonos de una capa, que no se modifica nunca), con su **prioridad** («1 se rellena primero», sin regla de empate), su perfil de banco, su **derrame** y sus topes de área y de volumen, **sin valor por defecto** (hipótesis que declara quien proyecta;
  la única propuesta, la distancia mínima del último banco a la cresta, es la berma del perfil y se enseña «sin confirmar»). Se construye por **tongadas ascendentes con la berma primero, ancladas a cotas absolutas**, y da su **curva de capacidad** (volumen, área, altura y bancos con la coronación en cada cota), la capacidad que le **quitan las restricciones** (una balsa «sin relleno», un intocable, lo que queda fuera del relleno admitido: ahí no se rellena nunca, y se dice el área y los m³ que se pierden) y las **depresiones cerradas que crea** (con su volumen, su cota de desborde y su lugar; **no añade desagües ni corrige la superficie**).
  Se cierra a su **capacidad máxima** o **a un volumen** (el último banco parcial **solo en el interior**, a la berma de la cresta, a ≤ 0,1 %; un volumen que ningún banco puede dar se rechaza con los dos alcanzables más próximos). Un destino que pasa un tope **no se crea sin su confirmación** con el motivo. Con **Vista previa** (dura lo que dure la ventana: el primer gesto sobre la vista la cierra y la quita), el coste en segundos antes de calcular, progreso por destino y Esc, y **nada escrito hasta «Crear destino»**.
  **Gestor de rellenos…** abre el panel **«Rellenos y escombreras»** de la barra N (pestaña «Planificación»): los destinos, los **periodos** de un **plan del balance** (cada uno con su fuente de estéril —una cubicación por unidades de la 011 o un plan de avances de la 022—, los destinos abiertos en él, los excedentes y la re-excavación como hipótesis sin valor por defecto y lo que colocan otras entidades de relleno) y la caja «Balance».
  **Balance de tierras…** (que sustituye a la orden provisional del mismo nombre, también en Volumetría ▸ Materiales y balance) calcula, **por periodo y acumulado**, el estéril in situ por unidad con **el K de la 011** (sin K propio ni factor de compactación; sin K, el balance lo dice y no supone ninguno), el estéril esponjado, lo **colocado en cada destino por prioridad** con arrastre (nunca más que su capacidad; en un relleno de hueco, la del hueco ya excavado al final del periodo), el **déficit o la holgura**, la **capacidad cerrada sin usar** (aparte) y el **K máximo admisible** con el que todavía cabe (a ≤ 10⁻⁶ del cálculo a mano; puede salir menor que 1; en pantalla y en los avisos se escribe **truncado a la baja** a dos decimales —1,0593 se lee 1,05—, para que nunca se enseñe como el K con el que todavía cabe uno con el que no cabe, y la cifra y el CSV quedan enteros). Avisa **en el periodo en que no cabe**, una vez, con el déficit acumulado, los destinos llenos y el K máximo, sin esperar al final y sin impedir crear el balance; la ecuación cuadra a ≤ 10⁻⁹ relativo. **Exportar el balance…** da el CSV de la 011 (UTF-8 con BOM, `;` y coma decimal).
  **Estado de los destinos…** da, a petición, la **superficie de cada destino al final de cada periodo** (el cierre a un volumen sobre su apoyo, a ≤ 0,1 % del volumen que el balance le colocó), con «sin dato» fuera de su ventana (≈ 1 MB cada una), y avisa del destino que cubre en un periodo celdas que corta la excavación de un periodo posterior del plan de la 022, **sin declarar restricciones ni cambiar la excavación**.
  **Cerrar al volumen del balance…**: el balance **propone** el volumen que coloca en un destino y **una persona lo adopta**, con su motivo (obligatorio) y quién decide, como parámetro ADOPTADO con su historial; un cálculo nunca cambia el cierre de un destino.
  **El aviso del K.** Si un cambio de K o de un porcentaje de la 011 —en «Cambiar parámetro…», «Aplicar a todas» o «Porcentajes…»— **cerraría el balance** (de déficit a cabe) o lo abriría, Geoblender lo dice **antes de aceptar** con el valor anterior, el nuevo y el efecto en m³, y **no registra el cambio sin un motivo**; al recalcular, el balance dice si una hipótesis lo cerró. **Cambiar un K, la cubicación, un destino o un periodo** deja el balance obsoleto con su causa en palabras;
  «Recalcular lo obsoleto» lo rehace y **asienta el ciclo con la 022** (un relleno de hueco lee la excavación que el plan de avances lee de él) sin quitar nada del plan. Cada cifra es CALCULADO con su unidad y su procedencia (10 por destino, 4 por estado y 13 por balance) y se guarda con el **código** del destino o del balance en su ámbito. La **ficha** del destino enseña su sitio en el balance, «obsoleto» con su causa, la hipótesis que lo cerró y todos sus hallazgos con «Ir a»; la **capa de entidades** de QGIS lleva su tipo, su prioridad y su capacidad, sin editar (comprobado con QGIS 4.2 sin ventana).
  **Cómo se dice.** Cada periodo sale **por el nombre que se le dio** (el resumen, los avisos y los rechazos de los estados, la capacidad por periodo de un relleno de hueco, el texto de los hallazgos en QGIS y la causa de obsolescencia por un excedente); «Quitar» un periodo o un plan solo dice que un balance queda obsoleto **si lo hay**; dos destinos que se solapan se rechazan nombrando **las capas de los dos**; y el coste anunciado de los estados es una estimación ajustada a lo medido (1,5 s fijos y 0,08 s por estado).
  **Medido** (PC de referencia, Python de Blender, varios millones de celdas; presupuestos de la spec entre paréntesis): un destino de 50 ha con 20 tongadas, **4,7 s** con una zona y **14,4 s** con diez (30 s; en `Z:` 13,8 s frente a 60 s); cerrar a un volumen, **0,04 s** (15 s); el balance de 10 destinos × 20 periodos, **0,32 s** (2 s); la comprobación de depresiones, **3,8 s** (10 s); cada llamada del hilo ≪ 0,2 s y Esc ≤ 0,12 s (con la interfaz abierta, al calcular el balance de 10 destinos × 20 periodos, ninguna llamada de más de 0,074 s). **Salvo la primera orden de la sesión**, que carga su cálculo al usarla: con la extensión recién instalada, el diálogo del balance tarda ≈ 1,26 s la primera vez y lo que lee el de la escombrera, ≈ 0,47 s (≈ 0,28 y ≈ 0,18 s con el código ya compilado). Un destino de 50 ha guarda ≈ 14,5 MiB y cada estado ≈ 1 MiB.
  **Lo que no hace** (se dice, no se esconde): **el relleno mínimo de un talud** queda fuera de la 031 (decisión de Samuel, 29/11/2026) y su orden sigue provisional; el aviso de «no cabe» sale al calcular el balance y también **al proponer los avances de la 022**, pero esto último solo con un plan del balance **ya declarado con los avances creados** (la primera propuesta de un plan de avances nuevo no lo da); el relleno de un diseño con nombre (el escalonado en relleno de la 013 y el «solo relleno» de la 014) no entra en el balance; la capacidad que quitan las restricciones se da por destino y no por cada periodo de un relleno de hueco; la hipótesis que cierra el balance se guarda solo como texto; sin una cubicación por unidades o sin ninguna unidad estéril, el balance se rechaza con su causa; y los hallazgos sin un sitio en el mapa (un tope sin declarar) salen en el resumen, en la ficha y en la tabla del destino. Descartar un destino **avisa antes** de los balances que leen su curva y de los planes que lo abren, y la causa de obsolescencia nombra el destino por su nombre. **En QGIS**, además de la capa de entidades: Geoblender escribe solo una **capa de puntos de los hallazgos** (depresiones creadas, capacidad que quita una zona, topes superados, lo que pisa un corte posterior; con un color y un rótulo por clase y sus cifras con separador de miles) y una **tabla de los estados** de los destinos por periodo, de solo lectura; se ponen al día al crear, cambiar o descartar un destino, al crear un estado y con «Recalcular lo obsoleto».
  **Abierto al cierre, sin ocultarlo:** la cifra de una persona de IMGA (CE-031-08: dos destinos y tres periodos en menos de 20 minutos); el contraste con casos privados se hizo solo en parte y el resto queda sin ejecutar; en pantalla no se recorrió entero el relleno por prioridades sin tocar lo protegido, ni la vista previa del balance por periodos, ni Esc a mitad de un cálculo con el teclado real, ni parte de las escalas y del inglés; las capas no se han visto en QGIS con ventana; **habilitar Geoblender cumple los 0,57 s de mediana sin margen**; y quedan detalles conocidos: «Cerrar al volumen del balance…» puede proponer un destino en el que no se coloca nada, el resumen de los estados escribe «1 superficies de 1 destinos en 1 periodos», los apoyos por periodo de un relleno de hueco se teclean por su código, «Cálculo descartado» no se ve al cerrar la ventana con Esc, la capa de entidades no distingue escombrera exterior de relleno de hueco y algunos textos de Blender salen en inglés.
  **Una excepción menor al principio 9**, aprobada por Samuel el 29/11/2026: el *priority-flood* de las depresiones es un bucle por celda (por pasos de 0,05 s, cancelable; 0,6 µs por celda).

- **Fases y avances** (spec 022, R-50; **cerrada por Samuel el 28/11/2026** («Cerrar ya»; spec 0.5), con lo abierto anotado en «Abierto al cierre», abajo; vista tres veces en pantalla con el ratón y el teclado reales y con un ensayo cronometrado; guía de uso: `docs/usuario/fases-y-avances.md`). En **Planificación ▸ Fases**:
  **Definir fases…** parte el recinto (el perímetro de actuación dentro del límite legal, o una capa de polígonos) en una **partición única, sin huecos, solapes ni astillas**, desde unas marcas (polígonos, puntos o líneas de una capa, que no se modifica) con unas reglas que se guardan como datos de la versión
  —dilatación, prioridad, extensión hasta el límite, la fase «resto», ancho y área mínimos, simplificación—, sin valor por defecto y nunca coordenadas escritas; la suma de las áreas es la del recinto a ≤ 10⁻⁹ y lo que no se puede asignar sin decidir (lo no asignado, una astilla) sale como hallazgo y no se crea la partición.
  **Comprobar fases…** da, sin tocar la capa, cada hueco, solape, astilla, polígono no válido y área desfasada de unas fases dibujadas fuera (QGIS, CAD) y **Reparar fases…** escribe una partición nueva sin modificar la de entrada, con lo que gana o pierde cada fase. Las fronteras se **simplifican con topología** (cada frontera común, una vez: sin huecos ni solapes nuevos) y
  **Vértices replanteables de las fases…** da los vértices numerados por fase, el vértice común con un solo número, a 2 decimales, en una tabla, un CSV y una capa de puntos. En **Avance y producción**, **Plan de avances…** abre el panel con los periodos («por duración», «por objetivo» o «el resto»), los frentes con su reparto, los rellenos y escombreras por periodo, la producción y la restauración, y
  **Avances por periodo…** calcula la **posición de cada frente en cada periodo** para que cada uno dé su producción: la excavación de un frente es la **escalera de su perfil de banco** (013), con las bermas en las cotas de la corta, y se calibra con el mismo motor de la cubicación hasta el 0,5 % del objetivo del periodo (ADOPTADO «sin confirmar»). Con uno o varios frentes, por azimut o por distancia por el recinto, con la restauración
  progresiva a un retraso del frente y la **topografía (MDT) de cada avance** compuesta —partida, excavación, relleno, escombrera y restauración, cada paso anotado— sobre la que se graban las pistas de la 017. Un contorno corregido a mano en QGIS (la capa propuesta, la única editable) se respeta y recalibra los siguientes. Da las **cifras por fase, avance, banco y material** (cubicando entre las excavaciones: Σ avances = directa a ≤ 10⁻⁹),
  el cuadro «a dos estados» (afectada sin restaurar, restaurada, no afectada), las toneladas, el estéril × K y **el aviso de que la escombrera no cabe, con su déficit, antes de crear**, y los **hallazgos** (excavación fuera de lugar, paredes verticales, bermas estrechas, bancos sin berma comunicada, revueltas sobre un relleno) con su «Ir a», que **nunca corrige**. Todo con tipo y procedencia, como operaciones de versión: cambiar la
  producción, una regla o una superficie deja obsoletos las fechas, los avances y sus cifras con su causa, se recalculan con «Recalcular lo obsoleto» y lo congelado en una revisión no cambia. Las capas llegan a QGIS (`res_phs_`, `res_pvx_`, `res_pfn_`, `res_pad_`, `res_afn_` y la propuesta editable `res_apx_`), el MDT y la excavación de cada avance, a GeoTIFF, y **Exportar el plan…** da el CSV de las cifras por etapa que Excel abre en español.
  Cálculo con progreso por periodo y frente y Esc, sin dejar nada a medias. **Medido** (PC de referencia, Python de Blender 5.2): 20 fases sobre 40 ha, 1,3 a 1,4 s (≤ 5 s); el plan de 4 periodos × 2 frentes, 8 unidades y 30 bancos sobre varios millones de celdas, **20,5 s** en disco local y 21,8 s en `Z:` (≤ 60 s y ≤ 120 s), con el progreso cada décima de segundo y Esc en 0,2 s como mucho; el MDT de un avance, 0,7 s y 17 MiB; la llamada más larga, 88 a 104 ms (≤ 0,2 s); el pico de memoria, 522 MB.
  **No se cumple** una de las cifras de la spec: la tabla de cifras con la cuenta literal de 18.000 combinaciones de fase, avance, banco y material (88.603 filas presentadas) abre en 1,3 s y no en 0,5 s (filtrar y redibujar cumplen); Samuel fijó el techo en 2 s para esa cuenta (spec 0.4) y se cumple. **Lo que no hace todavía:** una berma de menos de tres celdas de ancho no se comprueba como estrecha; el talud del frente por material
  (spec 025: hasta entonces, un perfil por frente), diseñar la escombrera y el balance (R-39), animar la evolución (R-54), las reservas vendibles (R-51), el modelo de bloques y exportar a RecMin quedan fuera. Sin dependencias nuevas.
  **Abierto al cierre, sin ocultarlo:** la cifra de una persona de IMGA para definir las fases y tres avances sin ayuda en menos de 45 minutos (CE-022-09; el único ensayo, de 12 min 07 s, lo hizo quien escribió la spec); parte de lo que se compara con casos privados (CE-022-07 y CE-022-08); la corrección a mano de un contorno en QGIS con ventana (las entradas «Proyecto › QGIS» siguen desactivadas hasta R-73); el relieve de relleno, escombrera y pista en 3D visto en perspectiva; el tiempo de «Traer las pistas al avance siguiente…» con varias pistas sobre varios millones de celdas; los textos en inglés de las descripciones de las órdenes y «Cancel», y los nombres internos del indicador de obsoletos, de otras partes del programa; las pruebas intermitentes con la máquina cargada; y el coste de la comprobación de cada tarea, aceptado en ≈ +20 s. Un avance no tiene menú «Avance ▾», y «aditivo» del ADR-0034 se lee con espesor mínimo 0.

- **Traer las pistas al avance siguiente…** (spec 022, tarea T65; RF-022-31 y RF-022-17; decisiones B-6 y D-20, DIFF-022c; UI-04, UI-12, UI-16, UI-18, UI-19, UI-24; en **Planificación ▸ Avance y producción**, tras «Avances por periodo…»): **recrea dentro de la misma versión** las pistas de la 017 que parten del MDT de un avance, y sus ramales, sobre el MDT del avance siguiente del mismo plan. «Traer las entidades de…» de la 015 sigue siendo entre versiones y no cambia. El diálogo pide el plan y el periodo de listas con el nombre de la persona, enseña una casilla por pista y **dice antes de escribir** lo que se creará (las pistas nuevas con su nombre y el MDT siguiente, copia de la definición sin resultados; las originales no cambian), que se calculan a continuación con las reglas de las pistas (hasta unos 15 s por cada 2 millones de celdas de su ventana, RNF-017-04) y **lo que quedará obsoleto** (la pista nueva, con el MDT por causa, cuando se recalcule el avance siguiente; ahora, nada). Cada pista nueva tiene su propio código y nombre («Pista (A2)»), su partida es el MDT siguiente y cada ramal parte de la pista nueva de la que partía su original; de cada superficie parte una sola entidad, así que **si el MDT siguiente ya es la partida de otra, no se trae esa pista ni lo que parte de ella y se dice cuál la ocupa**; el último periodo del plan y un plan sin avances en la versión se rechazan nombrando el plan y el periodo. Las calcula **en orden de dependencia, con progreso en la barra de estado y Esc**: la que no cabe en el MDT siguiente (fuera de la rejilla o sin dato, pendiente o radio que no cumplen su perfil, o que pide confirmar la pendiente media o la calzada) **queda creada sin calcular, con la causa y el lugar que da la 017, y también lo que parte de ella**, sin ajustar nunca su traza; Esc deja completas las ya calculadas y dice cuáles quedan sin calcular y cómo calcularlas («Calcular…» del menú Entidad ▾). Escribe en la versión, así que pide el proyecto en escritura, la versión activa editable y unos avances creados en ella, y si no, queda desactivada con su motivo. Por dentro: `design.road_carry` (la copia y el cálculo, que no saben de planes: el par de superficies se lo da `reserves.advance_carry`, así que la lista cerrada de `design` que importa `reserves` no cambia, S-5). Comprobado con una pista real de la 017 (se trae del A1 al A2 en la misma versión, queda grabada en él y recalcular el A2 la deja obsoleta con su causa) y con la orden en Blender (diálogo, resumen, Esc y rechazos); **por ver con el ratón** (el diálogo a 1,0, 1,25 y 1,5556 y Esc con el ratón real: T61). Pruebas: 13 unitarias de `design` y 2 de `reserves` en el «verde», 5 de hito con la pista real y 7 de Blender en el paso «hito» (el «verde» no cambia: 9.094 → 9.109 unitarias y 1.366 → 1.367 de Blender; `check.py` en verde en 124 s).
- **La interfaz de Geoblender, revisada y rediseñada** (spec 019, R-81; **cerrada por Samuel el 26/11/2026**, con lo abierto anotado en «Abierto al cierre», abajo; vista dos veces en pantalla con eventos simulados y sin ratón real). En modo Geoblender, Propiedades enseña solo lo de Geoblender: «Aspecto» (rótulo, color, transparencia y visibilidad, y el resto según el tipo, sin los ajustes de material de Blender) y la ficha del elemento con su procedencia; los paneles de Blender, la barra de reproducción (salvo en «Fases») y las pestañas de render ya no se ven, y «Blender ▾», «Ajustes de Blender…» y el conmutador (por ventana) dan el acceso a lo de siempre. El aspecto se guarda en el proyecto, sobrevive a recalcular y refrescar, y se ve en el mismo gesto. Los avisos caducan a los 15 s, la vista previa no tapa la vista, y pruebas nuevas vigilan las claves internas, los formatos, los diálogos que no caben, las etiquetas cortadas y el contraste.
  **Abierto al cierre, sin ocultarlo:** la cifra de una persona de IMGA para encontrar y cambiar el color en menos de 20 s y para la captura sin ruido (la hizo un agente: 4 gestos, 0 desplazamientos); el ratón real, el hover y el arrastre no se vieron; el tema claro y oscuro y los 57 colores propios bajo 3:1, las listas base de lo existente (claves, formatos, 10 diálogos, etiquetas) y que «Nueva corta…» y «Pista…» desbordan a 1,5556, de la spec 020; el «Cancel» en inglés es del botón de Blender, la barra N conserva «Animation», «Ajustes de Blender» abre el «Layout» entero y el globo «Report: Error» de Blender no caduca; Ctrl+Z no deshace un aspecto ya guardado (lo avisa 10 s); el truco de `ctypes` que reparte las áreas puede romperse con otra versión de Blender; habilitar la extensión tarda 0,57 s, a ras de su techo.
- **El aspecto de los elementos se guarda en el proyecto** (spec 019, tarea T03). El proyecto pasa al esquema 4: una tabla nueva, `gb_appearance`, guarda lo que alguien cambie del aspecto de un elemento (color, transparencia, visibilidad, rótulo…); el predefinido no se guarda y «restablecer» borra la fila. No es una operación ni una cifra: no crea versión ni marca nada como obsoleto. Un proyecto del esquema 3 se migra al abrirlo, con copia previa completa (`…respaldo-esquema-3`) y sin tocar ningún dato; un Geoblender anterior lo abre en solo lectura con el aviso de versión más moderna. Todavía no hay panel para cambiarlo (siguientes tareas).
- **El aspecto de varios elementos a la vez** (spec 019, tarea T04). El dominio sabe mostrar el aspecto común de una selección: el valor si todos coinciden, «varios valores» donde difieren y, con tipos distintos, solo la visibilidad y la transparencia; y la regla de la leyenda por campo: mientras un elemento esté coloreado por una leyenda, manda ella (el panel la nombra y no deja editar el color) y el color guardado vuelve al quitarla. Sin panel todavía (siguientes tareas).
- **El aspecto de un elemento se aplica a su objeto** (spec 019, tarea T07). Cada objeto de Geoblender lleva ahora su aspecto (`Object.geoblender.look`: color, transparencia, visibilidad, rótulo y, según el tipo, malla visible y etiquetas) y cambiarlo se ve en el acto: el color y la transparencia pasan al color del objeto y a un material de visualización, la visibilidad oculta o muestra, y no cambia la geometría, la procedencia ni el proyecto. Un tipo solo ofrece lo que sabe aplicar (el grosor de línea y el tamaño de punto aún no, porque las superposiciones no los leen por objeto). Todavía no se guarda ni hay panel (tareas T08 y T10).
- **El aspecto se guarda en el proyecto, se restablece y manda tras deshacer** (spec 019, tarea T08). Cambiar el aspecto de un elemento se aplica en el acto a su objeto y se escribe en la tabla `gb_appearance` 0,5 s después del último cambio, en una sola transacción y solo lo que se cambió (arrastrar un selector de color no escribe cien veces; los valores por defecto del espejo no pisan lo guardado); al guardar el `.blend`, abrir otro o cerrar el proyecto se escribe lo pendiente, y un proyecto en solo lectura lo dice una vez y deja el aspecto solo en el fichero. `geoblender.ui_appearance_reset` (propiedad, elemento o selección) borra las filas, devuelve el predefinido y dice «Restablecido: <propiedad> de «<nombre>»»; `geoblender.ui_appearance_flush` escribe lo pendiente ya. Tras deshacer o rehacer manda la tabla (R-5). Solo escribe `gb_appearance`: ni versión ni operación ni dato. Sin cambio en ninguna cifra.
- **La ficha del elemento tiene su panel en Propiedades** (spec 019, tarea T09). Con un elemento activo, Propiedades ▸ Objeto enseña «Elemento de Geoblender» con dos cajas: «Ficha» (nombre, tipo, versión, estado, si está al día en la vista, la operación que escribió su contenido, sus coordenadas absolutas como texto y las líneas de su módulo) y «Procedencia» (entradas, derivados y cifras con su tipo: medido, calculado, adoptado o hipótesis; «Sin procedencia aún» si no tiene ninguna). La barra lateral de la Vista 3D ya no repite la ficha: queda una línea con el nombre y el botón «Mostrar la ficha del elemento» (`geoblender.ui_show_element`), que lleva a ella. No escribe nada en el proyecto ni cambia ninguna cifra. Hasta que el filtro de paneles de Blender (T15) lo quite, el panel va tras los de Blender.
- **El aspecto del elemento, en el panel «Aspecto»** (spec 019, tarea T10). Propiedades ▸ Objeto enseña, bajo la ficha, «Aspecto» con lo frecuente (rótulo, color, transparencia y visibilidad) y, plegado en «Más aspecto», el grosor de línea, el tamaño de punto, las etiquetas y la malla visible, solo los que tiene el tipo del elemento. Cada valor lleva «predefinido» si nadie lo cambió, o un botón que vuelve a él; «Restablecer el aspecto» devuelve todo. El cambio se ve en el mismo gesto. El rótulo pasa a ser lo que ve el Outliner (el nombre del objeto, generado con el rótulo en lugar del título) y **no** cambia el nombre estable del dato ni su identidad. Solo se escribe la tabla de aspecto del proyecto. Límite: un color aún sin cambiar se enseña con el color gris del espejo, no con el que pinta el cargador, hasta que T14 ponga el espejo al día al cargar.
- **Sin elemento activo y objeto ajeno** (spec 019, tarea T11). Sin elemento del proyecto activo, Propiedades ▸ Escena enseña «Estado del proyecto»: nombre, EPSG, versión activa y las acciones que sirven (nueva versión, cerrar), o «No hay ningún proyecto abierto» con crear y abrir; cerrar el proyecto con un elemento seleccionado vuelve a ese estado. Con una cámara, una luz o una malla que no es de Geoblender, Propiedades ▸ Objeto dice «No pertenece al proyecto» y enseña su tipo de Blender, nombre, visibilidad y color, sin escribir nada en el proyecto.
- **Varios elementos seleccionados** (spec 019, tarea T12). Con varios elementos del proyecto seleccionados, Propiedades ▸ Objeto enseña «3 elementos» (o «3 elementos de 2 tipos») en lugar de la ficha, y el aspecto marca «varios valores» donde difieren; cambiar un valor del elemento activo se copia a todos los seleccionados (con tipos distintos, solo transparencia y visibilidad; el rótulo no se copia) en el mismo paso de deshacer y en una sola transacción de escritura. «Restablecer» actúa sobre toda la selección.
- **Leyenda por campo** (spec 019, tarea T13). Si el proveedor de la Leyenda del tipo del elemento (sondeos, rejillas por clase) tiene un campo activo, el aspecto dice «Coloreado por <leyenda>» con el nombre de la persona, sin código, y no ofrece el color; la transparencia y la visibilidad siguen editables. El color guardado no se pierde: al quitar la leyenda, el panel vuelve a ofrecerlo. Con varios elementos, manda la leyenda de cualquiera de ellos.
- **Ctrl+Z ya no calla con el aspecto guardado** (spec 019, tarea T14c; decisión D-Z1, opción A). Pasados 0,5 s desde un cambio de aspecto ya está escrito en el proyecto, y Ctrl+Z no lo deshace (manda lo guardado, R-5): ahora la barra de estado lo dice 10 s, una sola vez aunque se hayan revertido varios elementos: «El aspecto ya está guardado en el proyecto: Ctrl+Z no lo deshace. Cámbielo de nuevo o use «Restablecer» para volver al predefinido». No escribe nada en el proyecto; antes de los 0,5 s Ctrl+Z sí deshace y no avisa.
- **Ida y vuelta del aspecto con el proyecto** (spec 019, tarea T14). Al cargar o refrescar una vista y al abrir el proyecto, lo guardado en `gb_appearance` se aplica a los objetos (manda la tabla), en el mismo gesto y sin crear versión, operación ni marca de obsoleto; el aspecto cambiado persiste al guardar, cerrar y abrir, y sigue tras Refrescar y al volver a cargar el dato. Con el proyecto en solo lectura el cambio queda solo en el espejo del `.blend` y el panel de aspecto lo dice («Aspecto guardado solo en este fichero: el proyecto está en solo lectura»). El diálogo de abrir un proyecto del esquema anterior dice, antes de migrar, a qué esquema se migra, la copia previa y que un Geoblender anterior no podrá abrirlo. Prueba de hito `tests/blender/milestone_ui_h1.py`.
- **El panel de aspecto con una selección grande, 6 veces más rápido** (spec 019, tarea T14b, hito H1; RNF-019-01). Con 50 elementos seleccionados de valores distintos, dibujar el panel de aspecto (la mezcla de la selección, «varios valores») costaba 2,55 ms por redibujo; ahora cuesta 0,41 ms (el límite es 0,5 ms). Los módulos del dominio del aspecto se arman una vez, lo que se ofrece por tipo y los valores ya validados se recuerdan, y la mezcla recorre cada elemento una sola vez. No cambia ningún valor ni lo que se guarda. Medida: `tests/rendimiento/blender/perf_ui_mix.py`.
- **Propiedades solo con lo de Geoblender en modo Geoblender** (spec 019, tarea T15; RF-019-03 y 04). Mientras una ventana esté en modo Geoblender, los paneles nativos del editor de Propiedades (Transformación, Relaciones, Visibilidad…) dejan de dibujarse en esa ventana; en una ventana de Blender (o en «Ajustes de Blender») siguen todos. Es un parche reversible: al conmutar a Blender con la última ventana, o al desactivar Geoblender, cada panel vuelve idéntico, con su orden y su estado; no cambia el tema, el idioma, las preferencias ni ningún dato. Si una versión de Blender cambia esos paneles, no se filtra nada y se dice una vez en el registro. Cuesta unos 0,2 ms por redibujo (límite 1 ms). Sin cambio en ninguna cifra.
- **El grosor de línea y el tamaño de punto del aspecto se ven** (spec 019, tarea T07b). Una superposición nueva dibuja las aristas de las líneas de rotura, las curvas, el contorno, las intenciones y las restricciones con el grosor guardado en su aspecto, y los puntos con el tamaño guardado; las curvas maestras lo multiplican (3 px de siempre con el predefinido). Solo dibuja lo que tiene un valor guardado: sin él la vista queda como estaba, y el alambre de Blender (1 px) solo se puede engrosar, no afinar. Los sondeos no ofrecen tamaño de punto (no dibujan puntos). Cada fotograma mira solo los objetos con valor guardado: coste medido 0,000 ms con 2000 objetos sin valores.
- **Las magnitudes con su formato único** (spec 019, tarea T06). El dominio reúne el formato de longitud, superficie, volumen, porcentaje, ángulo y coordenada (unidad y decimales fijos, coma decimal y espacio fino de miles en español) y sabe leerlo de vuelta con tolerancia (`1.234,5`, `1234.5`, `1 234,5`). Parte del formateador que ya existía: no cambia nada de lo que se ve. Aún no se aplica a las pantallas (tarea T25).
- **La cola de avisos con caducidad** (spec 019, tarea T05). El dominio sabe llevar los avisos de la barra de estado: cada uno vive 15 s, se retira al cumplirse el plazo o al cancelar, cambiar de proyecto o de versión, conmutar a Blender o cambiar la selección, y uno repetido se cuenta una vez y renueva su plazo. El tiempo se le pasa de fuera, sin leer el reloj. Sin campo en la barra todavía (tarea T22).
- **La interfaz de Geoblender ya no tiene barra de reproducción ni pestañas de Blender** (spec 019, tarea T16). Las disposiciones de Geoblender se generan ahora sin la línea de tiempo (solo «Fases» conserva su hoja de claves, con los marcadores) y, con ellas, Propiedades enseña solo la pestaña «Objeto» y abre en ella; la Vista 3D colorea por objeto, en sólido y en malla, y el Outliner oculta cámaras y luces. Todo es **por espacio de trabajo de Geoblender**: el «Layout» de Blender y lo del usuario no se tocan. La disposición principal pasa a Vista 3D con el Outliner encima de Propiedades, a la derecha (antes, el Outliner iba a la izquierda), y cada espacio lleva su revisión (`geoblender_layout_rev` = 2). Los ficheros ya guardados no cambian solos.
- **Lista de áreas decididas** (spec 019, tarea T17). Cada área, región o cabecera que se ve en modo Geoblender (barra superior, barra de estado, Outliner, Propiedades, Vista 3D con su barra T, su barra N y sus gizmos, hoja de cálculo y hoja de claves) queda como «de Geoblender», «sustituida», «oculta» o «de Blender, con su motivo», como datos del código y en un documento para que la revise Samuel. No cambia lo que se ve.
- **«Actualizar la disposición»** (spec 019, tarea T18). Al conmutar a Geoblender con un fichero cuyas disposiciones son de una revisión anterior (`geoblender_layout_rev` menor que la de la extensión; sin la clave, la 1), la barra de estado avisa una vez por fichero «La disposición de este fichero es anterior…» y **no cambia nada sola**. La orden `geoblender.ui_update_layout` (Disposición ▾ y Herramientas ▸ Disposición ▸) pide confirmación diciendo cuáles se renuevan y que las anteriores no se borran, y añade una copia nueva de cada una desde los recursos (con el sufijo `.001` de Blender); las anteriores se conservan intactas, con su nombre. Sin nada anterior, la orden sale desactivada con su causa.
- **«Ajustes de Blender»** (spec 019, tarea T19; RF-019-03). `geoblender.ui_blender_settings` (Herramientas ▾ ▸ «Ajustes de Blender…» y un botón al pie del panel del elemento) abre una ventana nueva (`wm.window_new`) que, en el ciclo siguiente (`window.workspace` es diferido y cambiarlo cierra las ventanas emergentes), pasa a un espacio de trabajo no marcado («Layout»), donde el editor de Propiedades es el nativo y completo; la ventana original no cambia y al cerrarla no queda nada. Sin ventana nueva (sin interfaz), lo dice y no cambia nada.
- **«Blender ▾» en la Vista 3D** (spec 019, tarea T20; RF-019-05). En modo Geoblender y en modo Objeto, los menús nativos de la cabecera (View, Select, Add, Object) se agrupan en un solo menú «Blender ▾», con la fila de Geoblender al lado; en modo Edición, o en un espacio de Blender, la cabecera es la de siempre. Los menús de Blender siguen el idioma de Blender, no el de Geoblender (el menú lo dice). Al desactivar Geoblender o dejar el último espacio suyo, la cabecera vuelve exactamente a la de Blender; la búsqueda F3 sigue encontrando los menús.
- **Conmutar ida y vuelta, con lo nuevo** (spec 019, tarea T21; RF-019-04, RNF-019-04, R-12). Sin cambios de comportamiento: `tests/blender/test_ui_switch_roundtrip.py` fija que, con dos ventanas en modos distintos, pasar una a Blender y volver deja áreas, pestañas, cabeceras y `poll` idénticos (el filtro de paneles y «Blender ▾» se retiran con la última ventana de Geoblender y vuelven con la primera), en menos de 2 s y sin tocar tema, idioma ni preferencias; con otra ventana aún en Geoblender, el filtro sigue para ella; y tras desactivar la extensión no queda ninguna clase `GEOBLENDER_*` y cada `poll` y `draw_collapsible` es el mismo objeto de antes.
- **Los avisos de la barra de estado caducan** (spec 019, tarea T22; RF-019-18). Lo que una orden de Geoblender escribe por `report` (el Info de Blender lo recibe como siempre) queda también en la cola de avisos, y el campo «aviso» de la barra de estado minera (en los dos modos, plegado cuando falta sitio) muestra el último vivo. Se retira a los 15 s (10 s el aviso de Ctrl+Z y el de la disposición anterior, que antes tenían su propio temporizador), al cambiar la selección o el objeto activo, al cancelar una orden sin haber informado de nada, al cambiar de proyecto o de versión y al conmutar a la interfaz de Blender; el temporizador de 1 s solo vive mientras hay avisos. El informe de Blender (la línea de la barra y el globo emergente «Report») no se controla. Nuevo `bl/ui/notices.py` y `bl/reporting.py`; el campo `provenance_undo` de la 008 pasa a ser el campo `notice`. Sin RF cambiados.
- **La vista previa no tapa la vista** (spec 019, tarea T23; RF-019-19). El texto de la vista previa de una corta, una pista, una plataforma o las semillas ocupa como mucho el 40 % del ancho, arriba a la izquierda y a la derecha de la barra de herramientas, y solo por encima del centro de la vista 3D (a 1920 × 1001 y a las escalas 1,0, 1,25 y 1,5556); lo que no cabe se pliega en «… y N líneas más (el informe de la orden las lleva)». Los diálogos de pista, accesibilidad y corta dicen una vez «HIPÓTESIS: sin valor por defecto, lo elige usted» en lugar de repetirlo bajo cada campo. Sin RF cambiados.
- **La prueba de claves internas** (spec 019, tarea T24; RF-019-16). Una prueba recorre los textos del catálogo de idioma y del de comandos, en español y en inglés, y falla ante un código de mensaje (`des.…`), un código de entidad (`PIT-001`), el nombre estable de un dato, un marcador sin rellenar o una ruta de módulo. Control positivo con cadenas sembradas y armadas en ejecución con el *layout* falso. Nace `tests/data/ui_baseline.toml` (`[strings]`, 8 entradas de lo existente; solo baja, la vacía la spec 020). Sin RF cambiados.
- **La prueba de formatos** (spec 019, tarea T25; RF-019-17, UI-07). Una prueba recorre los textos del catálogo de idioma y del de comandos, en español y en inglés, y el código de `bl/`: la marca decimal del idioma (coma o punto), la unidad separada por un espacio, los decimales fijos de cada magnitud y ningún número formateado a mano; con control positivo y una lista base (`[formats]` de `tests/data/ui_baseline.toml`, 10 entradas) que solo puede bajar. La posición de la ficha del elemento sale ahora de `core.magnitudes.format_position` (cada eje con unidad: «X 421 663,57 m  Y … m  Z … m»). Sin cifras cambiadas.
- **Una prueba mide que cada diálogo cabe en la ventana** (spec 019, tarea T26). Un modelo de alturas compartido (25 px por campo, 20 por etiqueta, 30 por botón, 10 por caja y 100 de título y botones) dibuja los 91 diálogos de órdenes con el diseño falso y comprueba que caben en 1920 × 1001 a las escalas 1,0, 1,25 y 1,5556; los 10 que hoy no caben (restricciones, cortas, pistas, acopios y las ayudas de atajos, alias y glosario) están en la lista base `[dialogs]`, que solo baja, para la spec 020. Es una prueba: no cambia nada que se vea ni ninguna cifra.
- **Una prueba mide que ninguna etiqueta de un diálogo se corta con «…»** (spec 019, tarea T27). Mide cada etiqueta de los diálogos de órdenes, dibujados con el diseño falso a las escalas 1,0, 1,25 y 1,5556 y en español y en inglés, con el ancho de la fuente de la interfaz frente al ancho que deja el diálogo; las 5 que hoy se cortarían (coordenadas, calcular una entidad, entorno de cálculo, diagnóstico y «Acerca de», cada una en los dos idiomas: 10 entradas) están en la lista base `[labels]`, que solo baja, para la spec 020. Es una prueba: no cambia nada que se vea ni ninguna cifra.
- **El contraste y la paleta para daltónicos de los colores propios se miden** (spec 019, tarea T28). `core.appearance.contrast` trae la fórmula de WCAG (sin dependencias) y una simulación de protanopía, deuteranopía y tritanopía; `tests/unit/test_ui_contrast.py` comprueba que el predefinido de cada tipo, de cada subtipo y las leyendas llegan a 3:1 con el fondo de la vista del tema oscuro y del claro de Blender (lo que hoy no llega, que son los colores que ya pintan los cargadores, queda en `[contrast]` de la lista base, 57 entradas, y solo baja), que el texto sobre ellos llega a 4,5:1, que la paleta de Okabe e Ito se distingue con los tres daltonismos y que cada tipo con color tiene nombre y color propio. No cambia ningún color ni cifra.
- **El rendimiento del modo Geoblender y del aspecto se mide con su techo** (spec 019, tarea T29). `tests/rendimiento/blender/perf_ui_h2.py` mide el panel de aspecto con 50 elementos (RNF-019-01), el exceso del filtro de paneles en el redibujo de la ventana (RNF-019-02), cambiar color y transparencia con 100 objetos (RNF-019-03) y conmutar a Blender y volver con el estado idéntico (RNF-019-04), con un control que falla con un `time.sleep`. Solo pruebas: no cambia ningún comportamiento ni cifra.
- **La documentación de la interfaz se pone al día** (spec 019, tarea T30). Los documentos de la interfaz dicen ya lo que hay: Propiedades con la ficha y el aspecto del elemento y sin paneles de Blender, «Blender ▾», «Ajustes de Blender…», sin barra de reproducción salvo «Fases», el reparto con el Outliner y Propiedades a la derecha (decisión a revisar), la revisión de la disposición y el esquema 4 del proyecto; las reglas de interfaz con el nombre de su prueba; cuatro trampas nuevas; y la guía de uso de la interfaz (§9). Una prueba (`tests/unit/test_ui_docs.py`) avisa si el código y esa documentación se separan. Sin cambios de código ni de ninguna cifra.
- **La ficha del elemento ya no enseña claves internas y el hito H2 de la interfaz** (spec 019, tarea T31). La ficha de un dato (y el inventario y las cifras de la selección) escribe su nombre como se lee —«Rejilla 01», no `gis_dtm_rejilla_01`—, la operación con su nombre y «algoritmo 1.0» en lugar de su código (`gis.resample 1.0`) y no enseña el papel de un derivado (`project_grid`). Nace `tests/blender/milestone_ui_h2.py` (el panel y el aspecto de punta a punta, el modo Geoblender sin línea de tiempo salvo «Fases» ni pestañas ni paneles nativos, «Ajustes de Blender» y «Blender ▾», conmutar ida y vuelta con el estado idéntico, las reglas con sus listas base —que no crecen—, RNF-019-03 y la existencia de las mediciones). Se corrigen tres cosas de las pruebas: el descubrimiento de diálogos contaba clases viejas sin registrar de un habilitar anterior (sus etiquetas salían en español bajo «en:» según cuándo las recogía el recolector: `test_ui_labels_cut` intermitente), y cuatro pruebas de hito esperaban el tipo «HIPÓTESIS» bajo cada campo cuando la T23 lo dice una vez. Sin RF ni cifras cambiados.
- **Corta por bancos** (spec 018, R-35; cerrada por Samuel el 25/11/2026, con la spec en su 0.14 y lo abierto anotado en «Abierto al cierre», abajo; vista en pantalla con eventos simulados y un ensayo
  de un agente, sin la cifra de una persona de IMGA). Hasta ahora Geoblender diseñaba en la rejilla: daba la envolvente y el escalonado, pero no las líneas de cada banco. Lo que se hace con un programa minero es otra cosa: se parte de
  una línea de fondo, o de la cresta de un límite legal, se da una altura de banco, un ángulo de cara y una berma, y salen los bancos uno a uno, como polilíneas con su cota, con las rampas que los comunican
  y dónde cada banco sale al terreno. Eso es lo que se entrega a perforación y voladura y lo que se contrasta con la propiedad. Ahora está en `Diseño ▸ Corta por bancos`: `Nueva corta…`,
  `Expandir banco…`, `Rampa…`, `Roseta de taludes…`, `Línea de cielo…` y `Superficie y sólido…`.
  - **Dos modos.** **Ascendente**: desde uno o más fondos, cada uno a su cota, los bancos suben hacia fuera hasta salir al terreno (o hasta la cota de coronación que se dé).
    **Descendente**: desde uno o más límites, cuya cresta sigue al terreno o está a una cota, los bancos bajan hacia dentro hasta el primer criterio de parada que se cumpla: el ancho mínimo del
    fondo, la cota de fondo o el número máximo de bancos (los tres sin valor por defecto; se pide al menos uno). El primer banco de una descendente sobre un terreno inclinado tiene altura variable.
  - **Roseta de taludes y sectores.** El ángulo de cara y la berma cambian con el azimut de la cara (la dirección hacia la que baja la pared; no es el rumbo geológico) y con el sector de diseño, sin
    huecos entre ellos. La roseta es una tabla con nombre de rangos de azimut sin huecos ni solapes, y el avance y el talud general de cada rango salen de ella. Con **bancos dobles** la berma se deja
    cada *n* bancos. El desfase nunca empina una cara más de lo que permiten sus tolerancias y, si no se puede verificar, la corta se rechaza diciendo el banco, el lugar y el defecto.
  - **Rampas en espiral y en zig-zag**, definidas una vez y reutilizables: tipo, sentido, punto de inicio, pendiente de diseño, perfil de pista, transición y, en el zig-zag, radio de giro y plataforma de
    retorno. Siguen las reglas de las pistas de la 017: el radio no baja del mínimo del perfil, la pendiente se avisa con su banco y su lugar, y si la **pendiente media pasa del máximo del perfil la corta no se
    crea sin una confirmación expresa y un motivo**, que queda registrado con quién y cuándo. Una rampa que no cabe se rechaza diciendo por qué y proponiendo otro tipo, otro sentido u otro inicio, sin
    cambiarlos.
  - **La línea de cielo, la superficie y los hallazgos.** La corta da su línea de cielo (donde sale al terreno) con su distancia al límite legal y al perímetro de actuación, su superficie en la rejilla del
    proyecto (la oficial; el TIN y el sólido de excavación son vistas que se crean a petición, con un aviso antes de pasar de 300.000 triángulos), 21 cifras con su tipo y su procedencia, el volumen por banco
    y una lista de **hallazgos** con su lugar (una berma menor que la pedida, una cresta fuera del perímetro, un fondo estrecho, una rampa que no cumple…) que nunca se corrigen por su cuenta. Se contrasta con el
    escalonado de la 013 y se avisa si la ascendente lo supera en más de una altura de banco.
  - **Edición asistida.** `Expandir banco…` propone el banco siguiente de una línea sin escribir nada y, al confirmar, lo deja como una capa de líneas con Z que se edita en QGIS; esas líneas, u otras con Z,
    se pueden **fijar** como banco: la corta las usa tal cual y completa los demás. Nunca se mueve una línea suya.
  - **Entidad de diseño.** La corta se aplica en cadena (de cada superficie parte una) y no declara restricciones: su zona se excava, no se protege. No mueve nada fuera del perímetro de actuación ni donde las
    máscaras lo impiden. Cambiar un perfil, una roseta, una rampa o el límite la deja obsoleta con su causa y con ella lo que parte de ella; se puede reproducir meses después, sin el proyecto, bit a bit.
    En QGIS salen dos capas por versión que no se editan a mano (las polilíneas y las líneas de cielo) y la capa de «Expandir banco…», que sí.
  - **Cifras con su tipo.** Ninguna cifra minera tiene valor por defecto. Las **cuatro tolerancias del desfase** (el arco, la simplificación, el radio de cierre y la ventana del azimut) y el radio de
    giro y la plataforma mínima del zig-zag son **HIPÓTESIS** sin valor por defecto: las confirma una persona. Solo tienen valor por defecto los bancos por berma (1) y la esquina (redondeada).
  - **«Nueva corta…» más clara** (tras el ensayo en pantalla del 25/11/2026). «Campo del nombre» y «Campo de cota» son listas con los campos de la capa elegida (los de texto y los
    numéricos), no texto libre; «Más opciones» tiene su explicación en español; la pestaña «Proyecto» de la barra lateral parte en líneas lo que no cabe (el CRS, el modo, la ventana de
    trabajo) y, en solo lectura, dice en rojo qué es. La guía explica cómo abrir un proyecto, los dos campos y las tolerancias del desfase con sus valores de partida (los de las pruebas,
    siguen siendo HIPÓTESIS sin valor por defecto). El botón «Cancelar» del diálogo es el de Blender y sale en el idioma de Blender.
  - **«Nueva corta…» avisa de la superficie de partida** Si la partida por defecto es una entidad (la última de la cadena: una corta anterior), el diálogo lo dice con su nombre bajo
    «Superficie de partida» y cómo elegir el terreno en la lista; y el rechazo de un fondo que no queda por debajo de la superficie de partida (antes «no queda por debajo del terreno») dice cuál es esa
    superficie y qué hacer. Sigue siendo la partida por defecto la última de la cadena; no cambia ninguna cifra minera.
  - **Un «Calcular» fallido de «Nueva corta…» ya no obliga a rellenarlo todo**: al volver a abrir el diálogo recupera lo escrito (una sola vez, en memoria, sin guardar nada en el proyecto; no
    con otro proyecto u otra versión ni tras un cálculo que sale bien). Y el mensaje de un valor sin dar o fuera de rango dice el **nombre** del valor («Tolerancia de los arcos del desfase»), no
    su clave interna, y, si es una tolerancia del desfase, dónde está («Más opciones») y que la guía da valores de partida.
  - **«Expandir banco…» se elige de listas**: la línea de partida, el banco y la parte se ofrecen en listas leídas de la capa (cada línea con su banco, su tipo, su parte y su cota) en lugar de pedirlas
    como texto libre, con una propuesta (el primer banco, su tipo y la parte 0); con una línea elegida no se pide banco, tipo ni parte. La guía explica qué poner en «Parte» (la 0, la primera).
  - **«Línea de cielo…» responde y las ventanas de rosetas y rampas caben**: al pulsar Mostrar se abre una ventana con el informe de la línea de cielo (antes solo salía unos segundos en la barra de
    estado); si la corta no sale a superficie, lo dice. «Roseta de taludes…» y «Rampa…» enseñan la elegida en pocas líneas, con sus valores derivados y sus parámetros plegados en «Detalles», y dicen
    en su primera línea que se cierran con Esc o con un clic fuera (son ventanas emergentes de Blender, sin botón de cerrar).
  - **Lo que no hace todavía:** no parte de la concha óptima (R-49) ni diseña la corta de forma automática (R-55); no admite polígonos con huecos; no mezcla bancos por berma distintos entre sectores; la rampa de la
    descendente no se calcula con bancos dobles, con varios límites con rampa ni sobre el primer banco de altura variable; una rampa se ha medido sobre 20 bancos en espiral y 5 en zig-zag. Esta guía
    y lo anterior se han comprobado sin pantalla y con eventos simulados. Guía de uso: `docs/usuario/corta-por-bancos.md`.
  - **Abierto al cierre (25/11/2026):** el contraste con un caso privado se ejecutó y **no concluyó**; la cifra de un ingeniero de IMGA para el
    ensayo (el ensayo simulado de un agente tardó ≈ 21 min) está pendiente; no se vieron en pantalla el hover y el arrastre con la vista previa, las flechas de la roseta ni el texto de progreso con Esc;
    el botón «Cancel» de los diálogos sale en el idioma de Blender; en los errores de la plataforma, la pista, el acopio, la retirada, el contrafuerte y el cuerpo siguen viéndose claves internas;
    las ventanas de roseta y rampa se cierran con Esc, sin botón; el desfase con distancias de 0,5 a 12 m y un cuello estrecho tiene un límite conocido (8 de 80 casos); la superficie cumple su plazo hasta
    ≈ 115.000 puntos; y la comprobación completa del código cuesta ≈ +27 s más. Samuel debe revisar los cambios de criterio que pidió: el del desfase, el del contraste ascendente, el del espejo
    del NAS y el de habilitar Geoblender en ≤ 0,57 s.

- **Pistas y rampas** (spec 017, R-40; cerrada el 22/11/2026: verificada y vista en pantalla con eventos simulados, sin ratón real, a falta de
  contrastarla con el banco privado). Con el marco de la 015 (la cadena, lo que declara cada
  entidad, lo que se le apoya), Geoblender traza ahora la pista, la rampa y su accesibilidad. Guía de uso: `docs/usuario/pistas-y-rampas.md` de la
  documentación. Menú **Diseño ▸ Pistas y entidades**, con los cinco primeros puestos **Pista…**, **Proponer el trazado…**, **Accesibilidad de las
  pistas…**, **Perfil de pista…** y **Exportar pista…**: salen en gris con su motivo si el proyecto es de solo lectura o la versión activa está
  superada (**Exportar pista…** no, que no escribe en el proyecto), y sin versión activa piden una al lanzarlas. Como en las demás, hasta
  **Crear** no se escribe nada, todo va por pasos y **Esc** cancela sin dejar nada a medias.
  - **Perfil de pista…**: un perfil con nombre y **quince valores** (el vehículo de diseño, el factor de calzada, el arcén, el caballón, la
    pendiente máxima de diseño y la media máxima, el paso de la rasante, el radio y el radio mínimo, los ángulos de desmonte y de terraplén, el
    alcance, la clase normativa, el factor de malla y la métrica), cada uno con su fuente y quién lo decidió. Se enseñan también la calzada, la
    sección, su semianchura y la longitud mínima para salvar un desnivel, que se derivan y no se editan. Un perfil incompleto o con un valor fuera
    de rango se rechaza con el perfil, el campo y el valor, sin escribir nada, y «Cambiar parámetro…» de un valor del perfil rechaza lo mismo, también si el cambio es para el proyecto (con los valores del proyecto del perfil).
  - **Pista…**, en **tres modos**: **Trazar**, de un origen a un destino (un punto, una plataforma o una cota dentro de una zona, que es la
    **rampa**; el origen puede ser un punto del eje de otra pista, y así sale un ramal); **Sobre un eje**, con una línea dibujada a la que se
    ajustan las curvas y se da la rasante; y **Eje 3D**, con una línea con su Z (una línea de rotura o la propuesta de «Proponer el trazado…»),
    cuya Z es la rasante: se comprueba y se graba, pero **la línea no se corrige**. La ruta se busca con **16 rumbos** y la pendiente acotada; el eje tiene **curvas circulares con un radio mínimo**, la rasante es **acotada** por
    la pendiente de diseño, y la sección —calzada, arcén y caballón— se **graba** con un ángulo de desmonte hacia arriba y otro de terraplén
    hacia abajo, solo donde las máscaras lo admiten y sin pisar nunca un intocable ni una exclusión. Se traza sobre la superficie de explotación
    y **después de los rellenos**: si la partida es la superficie final restaurada, avisa de que no llega al fondo y de la cota que sí alcanza, y
    avisa del relleno que la pista no tiene en cuenta. Tiene una vista previa antes de calcular, calcula sin escribir nada y enseña la longitud, las
    cotas, las pendientes, el radio mínimo, la desviación máxima del eje, el corte y el relleno de la sección y del borde, y el neto, en líneas
    distintas, y cada aviso con su lugar (también la afección a las zonas «preferible no afectar», de cualquier peso). **Una pendiente media por encima de la del perfil no
    se crea sin su confirmación expresa y un motivo**, que queda registrado con quién y cuándo; tampoco una calzada que no queda
    en su rasante por lo que las máscaras o la altura máxima no dejan mover, y se confirma sin motivo. Se rechaza, antes de buscar, una cota de
    inicio o de fin que no cabe en la altura máxima de desmonte y terraplén, un origen y un destino en el mismo nodo de la malla y un paso de cota
    demasiado pequeño, y se avisa de la memoria de un presupuesto de estados de más del doble del de por defecto. Sin ruta, dice por qué: el origen no es
    alcanzable, el pasillo no contiene ninguna ruta o se agotó el presupuesto de estados (que **no significa que no haya ruta**: se reduce la
    holgura del pasillo o se sube el presupuesto); **el pasillo es una holgura y no un ancho**.
  - **Proponer el trazado…**: la ruta y la rasante de «Trazar» sin la sección ni el grabado, como una capa de líneas con Z que se edita en QGIS
    y sirve luego de eje a una pista. No cambia ninguna superficie ni es una entidad, y su aviso de la pendiente media no pide confirmar. Tiene su
    vista previa, que dibuja el eje con su rasante tras calcular.
  - **Accesibilidad de las pistas…**: a dónde llega una persona a pie desde unos puntos de entrada sobre una superficie del proyecto o de la
    versión, con una pendiente máxima transitable, un ancho mínimo y un área mínima de berma. Da las cotas mínima y máxima alcanzables (también
    sobre la superficie final de una cantera, también con la última de la cadena) y qué tramos de berma, qué plataformas y qué zonas
    «requiere acceso» quedan comunicados, con las que no, primero, con su lugar, su distancia y su diferencia de cota y un botón **Ir a**. La
    verificación de los límites (012) lee este resultado y da a cada zona «requiere acceso» tres respuestas: «cumple», «no cumple» o «sin comprobar».
  - **Exportar pista…**: la superficie de una pista y lo que alcanza una accesibilidad a GeoTIFF, y la rasante de una pista a CSV (abscisa, x, y,
    cota del terreno, cota de la rasante y pendiente), sin escribir nada en el proyecto.
  - **La vista y QGIS**: la pista y la accesibilidad son objetos de la Vista 3D con su ficha en la barra N (los estados al día, obsoleta con su
    causa, descartada, apoyo retirado y sin calcular); QGIS 4.2 abre una **capa de ejes de pistas** con su estilo por clase, que no se edita a
    mano, y la propuesta del trazado, que sí.
  - **Cifras y su tipo.** **Ninguna cifra de la propiedad se da por defecto**. **Los ocho parámetros de la ruta son HIPÓTESIS** sin valor por
    defecto (la malla, el paso de cota, la altura máxima de desmonte y terraplén, el peso del movimiento de tierras, la penalización de giro, la
    holgura del pasillo y las tolerancias de simplificación y de llegada): los declara quien traza la pista y lo que sale con ellos lleva la
    marca. **Los tres umbrales de la accesibilidad son HIPÓTESIS** sin valor por defecto. El presupuesto de 5.000.000 de estados de la búsqueda es
    ADOPTADO «sin confirmar». Los valores del perfil son ADOPTADO, con la fuente que dé quien los declara,
    y ninguno tiene valor por defecto salvo el factor de malla (1,0) y la métrica (exacta).
  - **Lo que cambia del marco de las entidades**: una pista no declara restricciones (su zona se corta y se rellena a la vez); «Calcular…» ofrece
    también las pistas traídas de otra versión (el ramal, después de su pista), con el campo de nombres por defecto de su capa, y «Calcular…» lo avisa
    cuando la capa tiene más de un campo de texto; «Cambiar parámetro…» renombra una pista sin dejarla obsoleta y
    una cota que da la persona no se vuelve a derivar al recalcular; una pista no puede apoyarse en una que ya se apoya en ella (se rechaza, con el
    recorrido del ciclo, también si lo declara a mano en «Cambiar parámetro…»), y un ramal cuyo origen deja de estar en el eje de su pista deja de apoyarse en ella; la accesibilidad no se trae a otra versión (se vuelve a calcular). **Las tres
    órdenes provisionales** que había en ese grupo, la herramienta «Pista», «Ruta 3D con pendiente máxima…» y «Grabar las pistas en la
    superficie», **desaparecen** del menú: la pista graba al crearse y su ruta sale de **Pista…** y de **Proponer el trazado…**.
  - **Lo que no hace todavía**: **se vio en pantalla** (22/11/2026, con eventos simulados y sin ratón real), pero no la verificación de los
    límites con una accesibilidad, la edición de la propuesta del trazado en QGIS, las listas de tramos de berma de uno de los escenarios, el aviso
    de que una pista no llega al fondo, el objeto de la accesibilidad en la barra N ni el texto de progreso de Esc, y el ensayo de los 20 minutos con
    las manos de una persona queda sin medir; no se contrastó con los datos de un caso privado (esas comparaciones quedan sin ejecutar con ellos). **La rasante de «mínimo movimiento» por programación lineal no está
    hecha**, ni las curvas verticales, ni las rampas vectoriales (espiral y zig-zag) ni el comprobador de pistas de la ITC. La ruta de 1,5 km tarda
    hasta 63 s en una ladera empinada con 60 m de holgura; grabar 2 km con el eje en diagonal tarda 16,75 s, que cumple el límite de la spec de 15 s
    por cada 2 millones de celdas de la ventana (unos 18 s ahí). Al traer una pista a
    otra versión, el perfil de la pista no viaja con ella (hay que declararlo allí), ni el campo de los nombres de su capa, y la accesibilidad no se trae.
    Una pista hecha antes de un relleno no lo tiene en cuenta hasta que se rehace sobre su superficie: «Recalcular lo obsoleto» la pone al día, pero
    no le cambia la partida. En QGIS, las versiones de la 016 conservan su estilo de 18 reglas y en ellas las pistas salen como «Otra entidad».

- **Acopios, contrafuerte y cuerpos apoyados** (spec 016, R-36, segunda spec; cerrada el 20/11/2026: verificada sin pantalla y vista
  en pantalla con eventos simulados, sin ratón real). Con el marco de la 015
  (la cadena, lo que declara cada entidad, lo que se le apoya), Geoblender hace ahora los acopios, el
  contrafuerte y los cuerpos apoyados. Guía de uso:
  `docs/usuario/acopios-y-contrafuertes.md` de la documentación. Menú **Diseño ▸ Pistas y entidades ▸ Entidades ▸ Acopio (detectar,
  retirar)…, Contrafuerte… y Cuerpo apoyado…** (este último sale de Geología, donde era la «Unidad por espesor sobre su apoyo…»):
  disponibles con un proyecto en escritura y una versión activa que se puede editar (la detección sobre una superficie del proyecto, también
  sin versión activa) y en gris con su motivo en los demás casos. Como en las demás, hasta **Crear** no se escribe nada, todo va por pasos y
  **Esc** cancela sin dejar nada a medias.
  - **Detectar acopios…** (en **Acopio (detectar, retirar)…**): con una capa de polígonos con una marca por acopio (con su `margen`, su
    `material` y su `base`, si la capa los tiene), da en **una sola operación**, por cada marca, su **plano de base** (ajustado al terreno
    llano que la rodea), su **huella**, su **volumen sobre la base** y su espesor máximo, con los avisos: la huella llega al borde de la
    marca, hay más de una zona, la corona tiene poco terreno llano, el plano se limitó por inclinado, el plano y la huella no se
    estabilizan, y las celdas que dos acopios comparten, repartidas entre los dos. **La marca ha de rodear el pie del montón**: con una
    marca dentro del pie de un acopio alto el plano sale torcido (1,64 m de error en la base de un acopio de 12 m). Con **Buscar
    candidatos sin marca** lista los montones que pasan la altura y el área, y **ninguno sin filtrar**; cada uno se **convierte en acopio
    o se descarta con un motivo**, y al repetir la detección conserva su decisión si su huella casi no cambió. **Dos marcas solapadas se
    rechazan, solo ellas dos**, y las demás se detectan. El **azimut** del plano es el de la máxima pendiente hacia donde sube. La **vista
    previa** dibuja las marcas con su margen antes de calcular. La detección es **del proyecto** si parte de una superficie del proyecto (el terreno o un
    levantamiento), y de la versión si parte de una de la versión. Cambiar un umbral, o la capa de marcas en QGIS (también su margen o su
    material, no solo su geometría), deja obsoleta la detección. Un montón que toca el borde de la rejilla no sale como candidato.
  - **Lo que deja la detección**: la **base** y el **espesor** de los acopios de cada material, el **terreno sin acopios** y la superficie
    con que se detectó, solo en las huellas, que se ven en la vista y se exportan a GeoTIFF; y una **capa en QGIS con una fila por
    acopio**. La **cubicación (011)** toma cada material como una unidad antrópica con su base y su espesor y la pesa con la densidad
    suelta: se añade en **Materiales y densidades…**, eligiendo la base y el espesor por su nombre (no hay un botón que las añada) y
    **comprobando su estado**: una unidad antrópica nueva nace «Suelto» (un acopio no está in situ) y, si la deja en «In situ», el acopio se pesa de más sin ningún aviso, así que revise el estado de cada unidad de acopio. Su volumen es el de la detección y no da
    toneladas propias.
  - **Retirar un acopio…**: baja la huella hasta su base, unida al terreno por una **transición** con el ángulo que se declare (sin valor
    por defecto), dentro de los límites aunque su corte no esté admitido (bajar un acopio no es cortar terreno); da lo retirado, lo que se
    le apoyaba, la transición y lo que los límites no dejan retirar. **Antes de calcular** enseña **una sola lista de todo lo que se le
    apoya** (un relleno, un contrafuerte, la superficie de otra versión) y **no lo retira sin su confirmación**; lo que se apoyaba queda
    en «apoyo retirado» —también si la detección es del proyecto, que es lo normal, y si el relleno se hizo antes que la detección— y
    «Recalcular lo obsoleto» no lo rehace hasta que se decida. **Lo que no se puede retirar avisa** (por ejemplo, un acopio cortado por el
    perímetro de actuación) con su volumen y su lugar. **Las celdas de la huella sin dato también avisan**, en la retirada y en el
    contrafuerte (no se retiran ni suben, no cuentan en el volumen y no impiden crear): el resumen dice cuántas son, su área y dónde
    está la primera. La **pared** que quede donde los límites no dejan retirar se mide siempre y,
    si la hubiera, se avisa con su altura, su inclinación y su lugar y no se crea sin confirmar (con más de 45° y 3 m, además con un
    motivo que queda registrado); con la transición que usa, ninguna cara creada pasa del ángulo, así que no salta en el uso normal. Con
    **Como plataforma**, deja la huella entera en el plano de su base y crea con ella una **plataforma**, con su eje
    de borde a borde, su borde y sus comprobaciones (no mide la pared de la retirada: la cara del borde de la plataforma es un aviso de
    la plataforma). No se retira un acopio cuya detección está obsoleta; si el contrafuerte que protege dejó obsoleta la detección,
    primero hay que pulsar «Recalcular lo obsoleto».
  - **Contrafuerte…**: un relleno al pie de un talud desde una **zona de coronación** (una capa de polígonos), con un perfil de banco, una
    cota de coronación **que ha de ser la de un ancla del perfil** (si no, se rechaza con la cota del ancla más próxima) y, si se quiere, un
    alcance. **El pie no se recorta a la zona dibujada**: llega donde caiga dentro de lo admitido, **también en las zonas de solo
    restauración**, y **no corta nada**. Si el borde de lo admitido le quita parte del pie, el resumen avisa con el área, el volumen y el
    salto creado (es el único aviso del salto del borde: uno genérico saltaría en casi todo contrafuerte). Avisa también de la zona que
    la rejilla recorta y de lo que sube hasta el borde de la rejilla o a celdas sin dato, y del orden con la otra superficie de una
    cantera. La superficie en que **se apoya** es solo una dependencia: no cambia el cálculo, que parte de su partida. **Declara «sin corte» sobre su zona de coronación** (con su resguardo, obligatorio) para todos los operadores, y se ve en
    «Ver restricciones y límites».
  - **Cuerpo apoyado…**: un volumen desde sus **espesores** (en puntos, en polígonos o en las líneas 3D con el espesor en su Z), «sobre una
    base» o «bajo un techo» (el escombro existente), **sin espesores negativos**: se interpola el espesor, nunca la cota de la base. Las
    celdas a más de la **distancia máxima** de un dato (obligatoria, sin valor por defecto) se avisan con su área, su volumen y su lugar; los
    datos fuera de la huella se ignoran con aviso. **La M de las líneas 3D no se admite** (la importación de capas no la guarda): se
    rechaza. Las líneas 3D han de ser líneas de rotura del proyecto. Un cuerpo «sobre una base» que termina en un escalón en el borde
    de su huella lo dice con un renglón informativo. Con «espesor cero en el borde» el cero se promedia con el dato de las celdas de
    borde. Un cuerpo con secciones muy separadas avisa de que tardará más de lo previsto (8 secciones a 200 m en 100 ha tardan 12 s).
  - **Cifras y su tipo.** Los umbrales de la detección son ADOPTADO «sin confirmar» (margen 10 m; corona de
    1 a 3 m; pendiente de corona 12°; área llana mínima 10 m²; residuo máximo 1 m; 4 y 6 vueltas; candidatos desde 2 m de altura, de 150 a
    20.000 m²). **La inclinación máxima del plano de base (4°) y el cuantil de apoyo (0,6) son
    HIPÓTESIS**: el volumen de un acopio con el plano limitado lleva esa marca.
    **El diámetro de apertura de los candidatos (31 m) es HIPÓTESIS.** Los 45° y 3 m de la pared que pide un motivo
    son ADOPTADO «sin confirmar». El ángulo de transición de la retirada, la cota de coronación y la
    distancia máxima de un cuerpo **no tienen valor por defecto**: los declara quien los usa.
  - **Lo que cambia del marco de las entidades de la 015**: «Cambiar parámetro…» vale para los cinco tipos de entidad (rechaza un nombre
    vacío o repetido y un resguardo que falta, sin escribir nada, y al instante pone al día lo que declara; no admite «proteger» en
    una retirada, un cuerpo ni una detección); la capa de entidades de QGIS se pone al día tras «Recalcular lo obsoleto» con cualquier
    entidad; traer las entidades de otra versión re-apunta la superficie conocida de un cuerpo (y avisa si la referida no se trae).
  - **Lo que no hace todavía**: se vio en pantalla (20/11/2026, con eventos simulados y sin ratón real), pero no la ventana
    «Materiales y densidades…» con el ratón, los botones de candidatos de la barra N, la barra N de la retirada, del contrafuerte y del
    cuerpo, ni la capa de entidades en QGIS con ventana; un cuerpo con secciones muy separadas
    pasa de los 10 s que pedía la spec (avisa antes; la spec lo admite con el aviso); la pared no salta con la transición del plan y
    «como plataforma» no la mide; «Calcular…» solo ofrece plataformas y pistas, así que lo traído de otra versión de los demás tipos queda sin
    calcular; la retirada y el contrafuerte toleran las celdas sin dato de su huella (una excepción escrita de la spec: se dejan como
    están y no cuentan en el volumen) y las avisan con su lugar; y una verificación
    hecha con una detección obsoleta no queda obsoleta sola al recalcularla (hay que verificar otra vez). Lo que vio la pantalla y no se
    arregló: «Recalcular lo obsoleto» no rehace nada mientras una unidad espera una decisión, y su contador de obsoletos sube en cada
    intento fallido junto a una plataforma protegida; dos textos repiten una palabra; el título del objeto de la detección dice «NO AL
    DÍA» hasta recargarlo; y la leyenda de la vista previa queda debajo del diálogo.

- **Entidades de diseño paramétricas** (spec 015, R-36, hecha a falta de verla en pantalla). Lo que se pone encima de una cantera
  (la plataforma de la planta, una balsa, un acopio) es una **entidad de diseño**: se aplica **en cadena** sobre una
  superficie, **declara lo que prohíbe** a los demás operadores y **dice en qué se apoya**; la
  primera es la **plataforma** (los acopios, el contrafuerte y los cuerpos apoyados usarán el mismo
  marco en la spec 016). Guía de uso: `docs/usuario/entidades-de-diseno.md` de la documentación. Menú
  **Diseño ▸ Pistas y entidades ▸ Entidades ▸ Plataforma…** y menú contextual **Entidad ▾** (con una
  entidad seleccionada): disponibles con un proyecto en escritura y una versión activa que se puede
  editar, y en gris con su motivo en los demás casos.
  - **Plataforma…**: un eje con su ancho (una capa de líneas) o un polígono (con su eje enlazado o, sin
    él, su eje principal, con aviso), con la cota inicial y la pendiente de su rasante, que el diálogo
    propone de la capa y deja corregir. En el modo **en corte** (el de por defecto) baja el terreno
    hasta la rasante dentro de su huella y **no sube nunca**; en
    **en corte y relleno**, también lo sube donde se admite el relleno. Su **borde** la une con el
    terreno con su ángulo y su alcance (obligatorio: sin tope, en una ladera empinada el talud
    cortaría toda la ladera), solo donde las máscaras de las restricciones lo admiten, y avisa de las
    paredes más empinadas, de lo que queda por debajo de la rasante, de lo que no mueve por una
    restricción de otra entidad y del salto creado. Un perfil que sube en contra del sentido de la
    rasante no se crea sin confirmación expresa. **Calcular** enseña el resumen sin escribir nada,
    con lo que quedará obsoleto al crearla; el botón **Vista previa** dibuja antes de calcular la
    huella, el eje con su flecha, las cotas de los extremos, lo que se le apoya y lo que declarará; y
    solo **Crear** registra, en una transacción. Un valor sin valor por defecto que falta, una
    geometría que se corta a sí misma o falta dato en la huella se rechazan nombrando la capa, la
    entidad, el campo y el valor. Tras su verificación (15/11/2026): el factor de malla del borde es de 0
    a 1, como el de la envolvente (con más de 1, toda la pared salía como una pared de más); un eje enlazado
    que discurre sobre el contorno del polígono se rechaza, y su abscisa 0 es donde la línea entra en el
    polígono, que es lo que dicen ahora la vista previa y el diálogo; el borde **no avisa la pared que el
    terreno ya tenía** en esa celda, porque no la crea; y la barra N enseña «En corte» y «Euclídea exacta»
    en vez de «cut» y «exact». **Si la geometría sale de la rejilla del proyecto**, la plataforma se calcula
    con la parte de dentro y el resumen, la vista previa y el informe dicen cuántos m² de huella quedan fuera
    y dónde está la primera (antes se calculaba recortada y sin aviso: un eje de 80 m pegado al borde daba la
    mitad de la huella); no se rechaza. **Calcular** con las máscaras obsoletas las compila antes, como
    operación propia que no se deshace con Esc una vez terminada.
  - **Lo que declara**: con **Proteger** y un resguardo, la huella de la plataforma es una zona
    **sin relleno** para **todos** los operadores, por las máscaras de la 012 (un «solo relleno» y otra plataforma que la solapa rellenan 0 m³ en ella y la verificación da
    «cumple»). En «Ver restricciones y límites» la restricción lleva su entidad («Plataforma P1
    (declarada)») y no se cambia desde ahí: se cambia en la entidad. Si se edita en QGIS, se
    bloquea y las máscaras no se compilan hasta aceptar la edición con un motivo. Tras la verificación:
    si Esc o un fallo cortan lo que sigue a «Crear» antes de la primera declaración de una versión, las
    máscaras salen obsoletas con su causa y la próxima plataforma o **Compilar las máscaras** declara y
    compila antes (antes, una plataforma «en corte y relleno» sobre su huella rellenaba 420 m³ sin ningún aviso); cambiar el resguardo de una plataforma que protege deja al día la
    entidad, las máscaras y la capa con «Recalcular lo obsoleto» sin repetirlo (antes, tres veces); editar en QGIS
    la tabla de la propia entidad (su huella) bloquea la declaración y las máscaras con un error que nombra la
    entidad (antes, la zona pasaba de 1.653 a 133 celdas sin avisar); aceptar con un motivo la edición de la
    tabla de lo declarado limpia lo que esperaba a esa edición sin deshacer lo aceptado; y la restricción de
    un proyecto con el código de una declarada se rechaza con un texto que dice que la declara una entidad.
  - **La cadena y lo que se apoya**: de cada superficie parte una sola entidad; **insertar antes o
    después** de otra rehace el orden y deja obsoletas las siguientes con su causa. Una operación
    que rellena sobre la huella de una entidad **se apoya en ella** (al crearla y también al
    recalcularla, aunque la entidad apareciera después); **Lo que se apoya en ella**
    enseña la lista única (con los m³), **Descartar…** no borra nada y deja lo apoyado en
    «apoyo retirado» (fuera de «Recalcular lo obsoleto» hasta que se rehaga, se descarte o se dé por
    bueno con **Soltar el apoyo…** y un motivo), y **Traer las entidades de…** copia sus definiciones
    de otra versión «sin calcular». Tras la verificación: **Calcular…** (menú **Entidad ▾**) calcula las
    entidades que quedan sin calcular, traídas o heredadas, con los parámetros que ya tienen y sin escribir
    ninguno, y se detecta de nuevo aquello que se les apoya (antes no se podían calcular desde la interfaz:
    «Plataforma…» las tomaba por nuevas y chocaba con su nombre o su partida); «Cambiar parámetro…» rechaza
    lo que crear rechazaría (un nombre repetido o vacío, una partida que otra entidad ya usa o en ciclo, un
    apoyo en ciclo y proteger en el modo «en corte y relleno»), nombrando la entidad, el campo y el valor, e
    insertar antes de una entidad ya no ofrece como apoyo lo que sería un ciclo; una entidad descartada
    **no vuelve** al plan de «Recalcular lo obsoleto» ni falla cada vez que se recalcula, y lo que se apoyaba en ella se
    rechaza diciendo que espera una decisión; y un «solo relleno» creado antes que la plataforma sobre la que
    rellena gana su dependencia al recalcularlo (antes solo la ganaba al crearse).
  - **Cambiar una entidad** deja obsoleta la plataforma y, en cascada, todo lo que depende de ella;
    **Recalcular lo obsoleto** lo rehace en orden de dependencia, y **una sola pulsación** de «Recalcular lo
    obsoleto» recorre toda la cadena (al verlo en pantalla, el 18/11/2026, con cuatro plataformas encadenadas y
    la cota de la primera cambiada, cada pulsación rehacía una sola y había que pulsar de nuevo hasta que no
    quedara nada obsoleto): la orden vuelve a planificar sola mientras quede algo que rehacer, con su avance y
    Esc como siempre, sin rehacer lo apoyado en una entidad descartada y sin repetir lo que ya no se puede
    rehacer, con un tope contra los bucles que avisa si se alcanza. El resumen de «Calcular» y lo que dice la orden
    al terminar nombran **la capa de entidades de V01** y **las restricciones declaradas de V01** (antes, el
    identificador interno de su tipo, «des.entity_layer»). **Congelar** pide verificar la
    última superficie de cada cadena (las intermedias se verifican a petición; si la cadena parte de la
    superficie de una cantera de la 014, también esa: nunca pide de menos, decisión de Samuel del
    15/11/2026), y la revisión congelada no cambia y se reproduce.
  - **En la vista y en QGIS**: la barra N **Entidad** enseña el estado con su causa, los parámetros
    con su origen, lo que declara, la cadena, en qué se apoya y lo que se le apoya y las cifras; la
    capa de entidades (`des_enl_<vNN>`) abre en QGIS con un estilo por tipo y por estado, y la
    superficie de cada entidad se exporta a GeoTIFF. El estado que dice la capa es el del registro: se pone
    al día también tras cambiar un parámetro, al dar por bueno un apoyo y al terminar «Recalcular lo
    obsoleto»; si Esc o un fallo cortan lo que sigue a una orden antes de la capa, queda marcada y se pone al
    día con la próxima orden de entidades. **Esc vale también mientras «Recalcular lo obsoleto» pone al día
    la capa** (acaba en ese momento y la capa queda marcada).
  - **Cambios en la spec 012** (0.3 y 0.4): la compilación de las máscaras consume también las
    restricciones que declaran las entidades (RF-012-29) y unas máscaras se dan por obsoletas si
    llega una declarada que no consumieron;
    una entidad que protege queda obsoleta al crearse y «Recalcular lo obsoleto» le quita la marca
    si su resultado no cambia, para lo cual las máscaras que solo están obsoletas por ese ciclo se
    entregan como al día: es la excepción de RF-012-17 que aprobó Samuel el 15/11/2026.
  - **Medido** (varios millones de celdas, en disco local): una plataforma de 10 ha, de «Calcular» a
    «Crear», en 1,5 s; recalcular una plataforma de 1 ha lee 8 de 98 teselas de la superficie y de
    las máscaras (de 0,25 a 0,11 s de CPU en el núcleo; la peor llamada del hilo de Blender, de 0,09 a
    0,13 s); recalcular una cadena de 20 plataformas, en unos 24 s; lo que se apoya en una
    entidad, con 200 entidades, en 0,02 s. Un eje digitalizado con muchos vértices ya no bloquea Blender:
    el de 1,8 km con 400 vértices tardaba 8 s de una sola llamada, sin progreso ni Esc, y ahora, 0,1 s en
    pasos de pocos milisegundos que se cancelan (con 2.000 vértices, de 44 s a 0,3 s); la huella y las
    cotas son las mismas, bit a bit. Cada entidad guarda su superficie en la rejilla entera:
    unos 16 MiB (con ruido en las cotas) y unos 0,3 GiB con 20 entidades; el tope (RNF-015-09), de 17 MiB
    por entidad, lo decidió Samuel el 15/11/2026. Activar la vista previa con 200 entidades tarda 0,77 s,
    y Esc en «Recalcular lo obsoleto» acaba en menos de 0,2 s.
  - Lo de la spec 015 está comprobado con Blender 5.2.1 sin su interfaz, con las órdenes reales y
    proyectos sintéticos, con casos de referencia calculados a mano (CE-015-01 a CE-015-05 y
    CE-015-07) y con datos de un proyecto grande y cadenas de 20 entidades, y pasó su verificación
    única (15/11/2026, cinco verificadores independientes con sus propios cálculos a mano y pruebas de
    mutación: 46 hallazgos, ya corregidos o decididos); faltan verlo en
    pantalla (el diálogo, la vista previa, la barra N, el menú «Entidad ▾»), la capa abierta en QGIS
    4.2 con su ventana y que un ingeniero de IMGA cree una plataforma, la
    proteja y vea lo que queda obsoleto al cambiarla en menos de 20 minutos (CE-015-06). Aún no hay
    objeto en la escena para una plataforma sin calcular; «Recalcular lo obsoleto» no ve lo que Esc dejó a
    medias tras «Crear» (la próxima operación que use las máscaras o **Compilar las máscaras** lo hace); el
    enlace de un polígono con su eje no pasa a la versión que trae o hereda la
    entidad; y declarar que algo se apoya en una entidad solo se puede por parámetro o por la API (decisiones
    de Samuel, 15/11/2026: para la spec 016 o después).
- **Cantera con dos superficies** (spec 014, en curso). Con las envolventes y el escalonado se hace
  una corta; esta spec hace la cantera completa de un proyecto. Guía de uso:
  `docs/usuario/cantera-con-dos-superficies.md` de la documentación. Menú **Diseño ▸ Cantera**
  (Límite desde el perímetro…, Cantera con dos superficies…, Ajustar el diseño a un límite nuevo…,
  Solo relleno…) y **Restauración ▸ Superficie final ▸ Transiciones con el terreno no afectado…**: sus
  órdenes están **disponibles en sus menús**, como las de la spec 013 (con un proyecto en escritura y
  una versión activa que se puede editar), desde que se entregó su entrada del catálogo, antes de
  verla en pantalla.
  - **Límite desde el perímetro…**: el recinto excavable de la versión activa, el corte admitido por
    sus máscaras (perímetro ∩ límite legal, menos intocables, exclusiones, el resguardo hacia dentro
    y las zonas sin corte) con dato de terreno, con su área en m². Vacío, se rechaza diciendo el área
    de cada parte que lo vacía, una frase por parte (también en inglés: antes, en inglés, las partes
    salían en español).
  - **Cantera con dos superficies…**: la superficie final y la de explotación en una sola orden, cada
    una con sus semillas, su perfil base y el de cada sector, su ancla y el *chamfer* 5×5 (la
    euclídea exacta, que se ofrecía y se rechazaba siempre, ya no se ofrece, y pedirla desde un guion
    se rechaza antes de leer nada nombrando la cantera y la superficie). Un botón **Vista previa** en
    su diálogo enseña, sin calcular ni escribir nada, el recinto, la coronación, las zonas a sostener,
    los fondos, las zonas a conservar y los corredores con su leyenda (antes solo se activaba desde un
    guion). Las semillas «Coronación y zonas a sostener» siembran el terreno solo en el anillo que
    rodea el recinto (3 celdas, Adoptado «sin confirmar») y en los intocables y las zonas sin corte;
    con las de la 013, las que caen fuera se avisan por grupos con su área y su centro **antes de
    calcular**, en una ventana que pide confirmarlas («Calcular con ellas»; desde un guion,
    `confirm_outside=True`), sin escribir nada hasta entonces (su verificación encontró que el aviso
    salía después de calcular). Las **cotas de fondo** se dan con una capa de polígonos (un fondo es
    un suelo; dos que se solapan o una cota imposible se rechazan nombrando la capa, el polígono, el
    campo y el valor); los **corredores**, con una capa de líneas, su ancho y una cota o una rasante,
    con los extremos planos (un eje de 200 m mide 199 m, no 220), también cuando el primer o el último
    tramo es más corto que medio ancho (su verificación encontró que ese extremo salía redondo: el eje
    de 200 m digitalizado en dos tramos, de 198 y 2 m, daba 4.118 celdas en lugar de 4.000), con su
    cota en las del terreno ± 1.000 m como un fondo (antes, un corredor a 5.000 m anulaba la corta sin
    avisar) y, si queda por encima del terreno, en el aviso de los fondos sobre el terreno; una **zona
    a conservar** tiene su techo de conservación, con su talud (sin valor por defecto), y no se excava
    ni se entierra (si un diseño moviera algo en ella, es un error del diseño, con el volumen y el
    centro de cada parte, y no se crea nunca); y el ancla **«Al fondo de cada muro»** pone las bermas
    de cada muro a la cota de su fondo más k bancos (con un corredor con rasante, siguen su rampa). El
    **orden del diseño** («Primero la superficie final», por defecto, o «Primero la superficie de
    explotación») sube la explotación o baja la final, y nunca se crean unas superficies sin
    `final ≤ explotación ≤ terreno` a 1 mm, tampoco al ajustar las dos a un límite nuevo (abajo). Las
    celdas que cambió la regla (en el resumen, en el informe de la cantera y en la nota del ajuste)
    se cuentan con esa misma tolerancia, las que cambian más de 1 mm: antes contaban también las que
    cambiaban por el ruido del cálculo (en una sonda de su verificación, 4.806 de 7.146 celdas, por
    menos de 4·10⁻¹³ m); en las pruebas, la cantera de prueba pasa de 76.571 a 76.570 celdas, el
    ajuste de prueba de 140 a 84 y algunos de los 100 diseños de referencia, de 328 a 327 o de 234
    a 230. Cada superficie se compara con la misma de la cantera del mismo nombre de la revisión congelada más
    reciente (el aviso de magnitud de la spec 013); sin ella, una sola nota con el nombre de la
    cantera (antes, dos notas que no comparaban nada). La diferencia se **clasifica** en
    desdoblado, relleno de restauración (en una capa de zonas) y sin diferencia (el espesor mínimo de
    la verificación), con sus m³ y ha por sector, iguales a los de la cubicación sobre las mismas
    rejillas. Si la explotación no llega a la final en zonas de más de 1 m de desdoblado sobre terreno
    sin explotar y de más de 0,2 ha (una zona de justo el área mínima no se avisa, cualquiera que sea
    la cifra tecleada en ha), **se avisa** con cada zona, y **«Explotación hasta la final»**
    (en todas las zonas avisadas o en las de una capa) la baja con los bancos de su perfil hasta la
    cota de su ancla inmediatamente por encima de la final y dice cuánto pasa del desdoblado a la
    explotación. **Ninguna celda de la zona queda por debajo de su cota de ancla** (RF-014-18): donde la cota cambia de un banco al siguiente, la cara de su perfil baja
    desde la cota de arriba (la de cada celda del recinto, también fuera de la zona) y la transición
    con el resto de la explotación sube desde lo que queda en la zona. Antes, la cara subía desde la
    cota de abajo y se comía las celdas de arriba. En las pruebas, lo que pasa a la explotación baja en la cantera de la historia
    de Blender (E4) de 3.828,6 a 1.380,5 m³ y en la de las vistas de 90,5 a 2,9 m³; los casos a mano (la zona de 2 ha:
    190.000 y 185.000 m³) no cambian, y calcularlo tarda 0,65 s en lugar de 0,37 s en varios millones
    de celdas. Lo que aún queda dentro de las zonas tratadas (menos de una altura de banco: la
    cota de ancla inmediatamente por encima de la final deja allí el terreno sin explotar) se avisa
    con un aviso propio que lo dice y ya no vuelve a recomendar el modo (lo decidió Samuel el
    13/11/2026; su verificación encontró que el aviso se repetía tal cual); fuera de ellas, como
    siempre. Si una de las dos superficies no mueve ninguna celda más del espesor mínimo, se avisa
    nombrándola («La superficie de explotación de «…» no mueve…»), medido sobre la superficie que se
    crea: en su demostración en pantalla, el resumen de «Explotación hasta la final» decía «El
    diseño no mueve ninguna celda…» (el escalonado de un lado, antes del modo) aunque la
    explotación excavaba 491.006 m³. Se niega a calcular con un sector del recinto sin búsqueda de
    intocables vigente.
  - **Transiciones con el terreno no afectado…**: une una superficie de diseño (la seleccionada) con el
    terreno del borde de lo que mueve, sin paredes más empinadas que el ángulo de transición (sin
    valor por defecto), y mide el **salto creado** de cada pareja del borde como el salto con el diseño
    menos el que ya tenía el terreno: un escarpe natural no cuenta. Si menos del 99 % de las parejas
    queda por debajo de 1 m, avisa con sus tramos, sin bloquear. El salto creado no lo mide solo la
    transición: el resumen de la cantera (de cada una de sus dos superficies), de **Solo relleno…**
    y del ajuste a un límite nuevo (de cada superficie ajustada) lo mide igual, en el mismo borde, y
    avisa nombrando la superficie (lo decidió Samuel el 13/11/2026; su verificación encontró que
    solo lo medía la transición); por eso esas tres operaciones anotan también el salto y el
    porcentaje admitidos entre sus parámetros, y cambiarlos las deja obsoletas. Ninguna cifra
    cambia. El resumen de cada orden enseña los 10 primeros tramos de cada aviso y «… y N tramos más
    (en el informe)», que los guarda todos (en su demostración en pantalla, con 204 tramos el botón
    «Crear» quedaba fuera de la ventana); el ajuste, que no guarda informe, los enseña todos. La
    transición **solo acerca la superficie al terreno**: cada celda queda entre su cota de diseño y la del terreno, así que no
    convierte un corte en relleno ni un relleno en corte, no ahonda un corte ni sube un relleno, y no
    rellena donde las restricciones solo admiten el corte. Su verificación lo encontró junto a un
    escarpe previo más empinado que el ángulo: la primera versión subía por encima del terreno una
    corta a su pie (en el caso del escalón creado junto al escarpe, 1.000 celdas, hasta 2,56 m y
    1.300,8 m³ de relleno que el diseño no tenía) y ahondaba lo alto (en la cantera de prueba, el
    salto creado de la superficie final pasaba de 0,63 a 2,56 m); ahora esas celdas se quedan en el
    terreno o en el diseño (en la cantera de prueba, el salto creado queda en 0,61 m, frente a los
    0,63 m de la final sin transición) y en el caso del escarpe las parejas del borde de la
    superficie nueva son 308 en lugar de 520.
  - **Solo relleno…**: escalona en relleno una envolvente de la versión sin cortar nunca, con el pie
    dentro del relleno admitido (sin pasar el límite) y las **láminas de agua** de una capa como
    terreno de partida, solo en memoria; un diseño que cortaría 1 m³ o más, o movería algo en un
    intocable, se rechaza nombrándolo. La lámina solo es la partida del relleno (lo decidió Samuel
    el 13/11/2026): donde el relleno no sube de su cota (la balsa que no se rellena), fuera del
    relleno admitido y en los intocables, la superficie queda en el terreno registrado; cada lámina
    que cae fuera del relleno admitido o en un intocable se avisa con sus celdas y su área; y las
    cifras del diseño (el terraplén, el área con movimiento…) se miden frente al terreno registrado,
    como la cubicación de la misma superficie, así que el relleno que cubre una lámina de agua cuenta con
    el agua de debajo. Su verificación encontró que la superficie se quedaba con la cota de la lámina en
    esas celdas: una lámina fuera del relleno admitido o sobre un intocable dejaba relleno allí sin
    rechazarse (ahora, 0 m³ y el aviso) y las celdas sin relleno quedaban a la cota de la lámina (ahora,
    en el terreno). Por lo mismo cambian las cifras de terraplén de los diseños con lámina.
  - **Un límite nuevo**: **Compilar las máscaras** comprueba después, por pasos y con Esc, cada
    superficie de esta spec de la versión y dice el volumen y el área que el límite vigente deja fuera
    (también en la barra N de esa superficie); **Ajustar el diseño a un límite nuevo…** las ofrece
    marcadas y las ajusta con **la cara de su propio perfil** (la de la explotación y la de la final, no la
    misma para las dos), con los m³ de cada una; pedir otro ángulo se rechaza, y si el límite no corta
    una superficie su ajuste es de 0 m³ y lo dice. La cara y el factor de malla son los que anotó la
    operación que diseñó la superficie, no los del perfil de hoy, y el ajuste los anota en sus
    ajustes: su verificación encontró que, cambiada la cara del perfil de explotación después de crear
    la cantera, el ajuste daba otro volumen que el de la cara anotada. Ninguna cifra de prueba
    cambia. Si se ajustan juntas las dos superficies de una cantera, después se les aplica la regla
    de orden de la cantera y se comprueba `final ≤ explotación ≤ terreno` antes de crear, con una nota
    de las celdas que cambió más de 1 mm, que no sale si no cambió ninguna (antes, «cambia en 0
    celdas»; los m³ de ajuste de cada una siguen siendo los de su cara); ajustar solo
    una avisa si la final queda por encima de la explotación (lo decidió Samuel el 13/11/2026; su
    verificación encontró que ajustarlas por separado dejaba la final hasta 20,72 m por encima). El
    resumen del ajuste avisa también de que el diseño del que sale está obsoleto y de que
    «Recalcular lo obsoleto» lo rehace con el límite vigente y sustituye al ajuste (lo decidió Samuel
    el 13/11/2026), y cerrar el proyecto mientras la ventana del ajuste comprueba las superficies ya
    no la vuelve a abrir. Ninguna cifra registrada cambia.
  - **Confirmar antes de escribir**: las cinco órdenes calculan por pasos, con el avance en la barra
    de estado y Esc, y enseñan su resumen; solo **Crear** lo registra, en una transacción. Cerrar el
    proyecto mientras calculan no deja nada, tampoco justo cuando acaban: el cálculo se descarta con
    sus rejillas temporales y lo dicen («Se cerró el proyecto mientras se calculaba…»). Su
    verificación encontró que, cerrado el proyecto en el último paso, el cálculo quedaba abierto
    pidiendo **Crear**, con sus temporales en la carpeta del proyecto cerrado; **Envolventes y
    escalonado…** (spec 013) hacía lo mismo y se corrige igual. Ninguna cifra cambia. Son cinco
    operaciones de la versión activa con sus entradas, sus parámetros y sus cifras con tipo y
    procedencia (con el nombre de la operación, la superficie y el sector como ámbito): quedan
    obsoletas con su causa si cambia una capa, un perfil o las máscaras, se recalculan con
    «Recalcular lo obsoleto», se congelan con su revisión (las superficies, como superficies de diseño
    para la verificación por recinto) y se reproducen, salvo el ajuste, que existe por un límite que
    cambió.
  - **Ver y exportar**: el recinto, las dos superficies, sus envolventes, la clasificación (con un
    color por clase sobre la superficie final), la transición y la superficie ajustada se cargan como
    objetos de tipo **Diseño**, con su ficha en la barra N (las cifras de una superficie dicen
    «cantera, explotación» en español: antes, «exploitation», el valor que se guarda); las listas
    de superficies de los diálogos ya no ofrecen las rejillas de códigos (la clasificación, el
    recinto, la rejilla de clases de las máscaras), que no son cotas (antes, la de las semillas
    proponía la primera la clasificación); **Exportar rejilla a GeoTIFF…** las
    exporta todas, y la clasificación y el recinto con su código por clase y su leyenda en los
    metadatos, con los nombres de la vista y de la barra N («relleno de restauración», «recinto
    excavable»; antes, «relleno» y «recinto de excavación»).
  - **Textos**: los mensajes que cuentan algo (zonas, partes, grupos de semillas, tramos, parejas,
    celdas, polígonos y líneas) tienen su singular, también en el resumen de cada orden, en sus
    líneas («la regla de orden cambió 1 celda», también las de la transición, el ajuste, las láminas,
    el recinto y las bermas) y en la vista previa («en 1 zona»; antes el resumen decía «en 1 zonas»
    y «1 celdas»); **Transiciones con el terreno no afectado…** lleva en su menú el «…» de las
    órdenes que abren un diálogo, y los avisos del salto creado la nombran así; el aviso de una
    superficie fuera del límite vigente acaba en «Ajustar el diseño a un límite nuevo…» (antes, con
    un punto de más); y la vista previa dice cuántas
    líneas tiene la capa de corredores («1 línea»; antes, un número suelto); el campo de la
    pendiente de un corredor con rasante se llama **Campo de pendiente de la rasante**; los rechazos
    de «Solo relleno…» dicen «revise la envolvente, su perfil y su dominio» (no hay semillas que
    revisar); el de una superficie que no es de diseño nombra todas las que valen (también una
    transición, un diseño «solo relleno» y una ajustada); el de la cota de un corredor dice
    «corredor N»; y se quita un mensaje de una capa en otro CRS que nada lanzaba (las capas del
    proyecto ya están en su CRS).
  - **Parámetros nuevos**, de versión: el anillo de coronación (3 celdas), el desdoblado que se avisa
    (1 m) y su área mínima (0,2 ha), el salto creado admitido (1 m) y su porcentaje (99 %), todos
    Adoptado «sin confirmar», y el ángulo de transición y el talud de conservación, **sin valor por
    defecto**: los declara una persona con su origen.
  - **Rendimiento**, medido en el PC de referencia con varios millones de celdas y 20 sectores, en disco
    local, en su verificación única y tras su convergencia: las dos superficies, 7,2 s (≤ 20 s; 7,3 s
    con el salto creado de las dos), con 511 MiB de pico; el salto creado, 0,03 s; la transición,
    1,5 s; el ajuste de una superficie, de 2,0 a 2,1 s, y de las dos en una orden, de 3,72 a 3,95 s
    (≤ 5 s); cada llamada, de 94 a 156 ms de CPU (≤ 0,2 s); Esc, ≤ 0,12 s. `tools/check.py` sigue
    por debajo de 48 s con el equipo en reposo (mediana 47,3 s en la verificación única, +3,0 s por
    la 014; de 45,6 a 47,6 s en la convergencia), y pasa de ellos con otros programas cargando el
    equipo.
  - **Sin dependencias nuevas**: las componentes conexas y la distancia euclídea exacta con la cota
    del más próximo son código propio sobre el numpy de Blender. Una corrección de un texto: la
    descripción de «Límite desde el perímetro…» decía «Retranqueo y talud final desde el perímetro
    hasta el fondo», que no es lo que hace; ahora dice «Recinto excavable de la versión: el corte
    admitido por sus máscaras».
  - **Lo que hoy no hace**, tras su verificación única: la capa de láminas del diálogo de la cantera
    no se usa (las láminas son de «Solo relleno…»); una sola zona a conservar por diseño; y un
    corredor que pisa un fondo se rechaza.

- **Envolventes y escalonado** (spec 013). Antes de excavar un hueco, tender un frente o rellenar
  un talud hay que poder decir, con cifras, hasta dónde llega un talud y cómo se convierte en
  bancos. Guía de uso: `docs/usuario/envolventes-y-escalonado.md` de la documentación.
  Menú **Diseño ▸ Parámetros** (Perfiles de banco…, Sectores de diseño…, Vista previa de semillas,
  dominios y restricciones) y **Diseño ▸ Cantera ▸ Envolventes y escalonado…**: sus órdenes dejan
  de estar en gris (el resto de Cantera, de la spec 014, sigue en gris hasta que esta se cierre).
  - **Perfiles de banco…**: un perfil tiene un nombre (`BANCO_8_65_5`) y un código que no cambia, y
    su altura, la inclinación máxima de su cara, su berma mínima, su cota de anclaje y su factor de
    malla son parámetros con tipo, origen, decisor e historial, **por versión**: **ninguno tiene
    valor por defecto** (salvo el factor de malla, 1,0 «sin confirmar»), porque un perfil por
    defecto sería una cifra inventada. La ventana enseña de cada uno su avance y su talud general
    (`BANCO_8_65_5`: 8,73 m y 42,50°; `FINAL_4_32_5`: 11,40 m y 19,33°) y lo marca «no resuelto
    por la rejilla» en rojo, con un triángulo, si su cara o su berma es más estrecha que una celda.
    Un perfil sin nombre, con el de otro o con un valor sin declarar o fuera de rango se rechaza
    nombrando el perfil, el campo y el valor.
  - **Sectores de diseño…**: los sectores de la búsqueda de intocables (o el perímetro, si no hay
    capa de sectores) con su área, el estado de su búsqueda y el **talud general máximo** que
    impone la propiedad, con su origen y su decisor, por sector y por versión: cambiarlo en una no
    lo cambia en las demás. Declarar los sectores de nuevo conserva los valores de los que
    mantienen su código y lista, sin borrarlos, los de los que ya no existen.
  - **Vista previa de semillas, dominios y restricciones**: antes de calcular, y sin escribir nada
    en el proyecto, dibuja las semillas coloreadas por cota, el dominio de trabajo, los sectores
    (en ámbar si su búsqueda está pendiente) y las zonas de las restricciones con su leyenda, y
    resume sus magnitudes, con el aviso de las celdas de semilla fuera del dominio: el error de las
    semillas en toda la ladera se ve antes de calcular. Se quita al conmutar a la interfaz de
    Blender.
  - **Envolventes y escalonado…**: la envolvente descendente (la menor que no queda por debajo de
    las semillas: el hueco más profundo bajo unas coronaciones) o ascendente (la mayor que no
    queda por encima: un hueco que sube desde un fondo), de las semillas que se elijan (una
    superficie en una zona, una cota fija o una rejilla de cotas), con una pendiente constante o
    la de cada sector, un factor de malla, un alcance máximo y el dominio acotado a unos sectores
    o a una capa. **Dos métricas y ninguna más**: el *chamfer* 5×5, con un error de distancia de
    ±1,4 %, y la euclídea exacta, solo con pendiente constante; el 3×3, que alarga la distancia hasta un 8,2 %, no existe. Cada ejecución comprueba que la envolvente converge y no pasa de la
    pendiente, y si no, no entrega nada. Se **niega a calcular** en un sector sin búsqueda de
    intocables vigente, con otra rejilla, CRS o datum, sin semillas con cota o con el dominio
    vacío, nombrando el objeto, el campo y el valor, y sin registrar nada.
  - **Escalonar**: la envolvente se convierte en bancos y bermas **anclados a cotas absolutas**,
    z₀ + n·h, que nada mueve después: en **corte** (la cara primero, queda por encima) o en
    **relleno** (la berma primero, queda por debajo). Un sector con talud general máximo impuesto
    tiene la berma de la fórmula (14,18 m con `FINAL_4_32_5` y 11°, no los 5 m del resto) y no la
    deducida de la pendiente local; entre sectores se regulariza la envolvente, para que no queden
    paredes, y al final se recorta la inclinación a la cara del perfil, sin dejar el corte por
    debajo del terreno. La **superficie de diseño** se compone con el terreno solo donde las
    máscaras de la 012 admiten corte o relleno, y se verifica por recinto con 0 m³ fuera de lo
    admitido. Salen también la rejilla de las **cotas reales de las bermas** y su tabla por
    sector, perfil y cota (sin suponer múltiplos de nada), y un informe con el desmonte y el
    terraplén, el área con movimiento, la inclinación p90, p99 y máxima con su lugar, el salto en el
    borde de lo prohibido y los avisos (movimiento en el borde de la rejilla, inclinación pasada de
    la cara, desmonte o terraplén muy superior al de la revisión congelada anterior y, si una
    envolvente de pendiente constante más empinada que el talud de un sector se regulariza y baja,
    cuántas celdas y cuántos metros como máximo, sin cambiar la envolvente ni el escalonado).
  - **Confirmar antes de escribir**: «Calcular» va por pasos, con el avance en la barra de estado y
    Esc, y enseña el resumen con sus avisos; solo **Crear** lo registra, todo en una transacción, y
    Cancelar, Esc o cerrar la ventana no dejan nada. Son dos operaciones de la versión activa, con
    sus cifras con tipo y procedencia y el nombre de la operación como ámbito (dos envolventes de
    la misma versión no se pisan): quedan obsoletas con su causa si cambia una entrada (una
    restricción, un sector, una búsqueda, un perfil o un talud), se recalculan con «Recalcular lo
    obsoleto», se congelan con su revisión y se reproducen. Al congelar, el diálogo lista también
    cada superficie de diseño sin verificación al día, como las de la 012.
  - **Ver y exportar**: la envolvente, la superficie de diseño y las cotas de berma se cargan en
    la vista como objetos de tipo **Diseño**; la barra N «Diseño» enseña su estado, sus
    parámetros, las semillas y el dominio, las restricciones aplicadas y sus cifras, y, una por
    sector y en rojo con un triángulo, la marca de búsqueda de intocables pendiente si un sector
    que tocó el cálculo ha perdido su búsqueda (bajo su estado y como primera fila de sus cifras: es del estado de ahora y
    no se escribe en el proyecto, así que el informe y las cifras guardados no cambian); su botón
    **Exportar rejilla a GeoTIFF…** escribe el GeoTIFF que QGIS abre georreferenciado (Float32,
    −9999 como «sin dato»).
  - **Rendimiento**, medido en el PC de referencia con una rejilla de varios millones de celdas, en
    disco local y con el equipo cargado por otros programas: el *chamfer*, 0,13 s; con 20 sectores,
    0,52 s; la euclídea exacta, de 3,1 s a 9,9 s (la cifra de la exacta, ≤ 6 s con semillas de
    contorno y ≤ 30 s con una zona maciza, la aprobó Samuel); el cálculo completo con diez perfiles,
    4,9 s; 436 MiB de pico; activar la vista previa con 100.000 semillas, 20 sectores y 500
    restricciones, de 0,80 a 0,98 s y cada redibujo, de 0,4 a 0,6 ms; la llamada más larga, 125 ms
    (≤ 0,2 s), y la transacción final, de 40 a 59 ms. `tools/check.py` pasa de 41,6 s a unos 44–46 s en reposo:
    IMGA sube su límite de 45 a 48 s (spec 001, versión 0.12, y spec 007, versión 0.8).
  - **Sin dependencias nuevas**: los dos algoritmos son código propio sobre el numpy de Blender
    (la transformada de distancia separable no resuelve la euclídea con semillas de cotas
    distintas; `docs/trampas.md`). Una corrección de un texto: el aviso de un sector pendiente en
    la vista previa dice en inglés «Find untouchable elements by sector…», como la orden. Otra:
    si se cierra el proyecto a mitad de un cálculo del diseño, el mensaje dice «Se cerró el
    proyecto mientras se calculaba «Hoyo»: no ha quedado nada a medias» y no que se cubicaba (el de
    la cubicación no cambia).
  - **El resumen de la vista previa ya no queda bajo la barra de herramientas**: empieza a la
    derecha de ella cuando se superpone a la Vista 3D (con sus textos y cifras como antes) y no
    pierde las primeras letras de cada línea; lo vio el H3 en la pantalla de referencia.
  - **La leyenda de las semillas de la vista previa dice el color que se ve**: con todas las
    semillas a la misma cota (una superficie plana) enseña una sola fila, «Semillas a 650,0 m», con
    el verde con que se pintan, y no dos filas iguales en azul y en rojo; con varias cotas, las
    dos de siempre. Ningún cálculo ni cifra cambia; lo vio el H3 en la pantalla de referencia.
  - **«Verificar un diseño por recinto…» y «Entre dos superficies…» proponen la superficie de
    diseño que se ha seleccionado**: antes no reconocían el objeto de tipo Diseño y caían en «la
    primera y la segunda de la lista» (de partida las bermas, de final la envolvente). Ahora, con la
    superficie de diseño seleccionada (la envolvente y las bermas no cuentan), la final marcada es
    ella y la partida, la de «Superficie de partida» de su ficha (si sigue en la lista); con otra
    superficie seleccionada o con dos diseños se ordenan como siempre, de partida la de mayor cota
    media. El nombre que propone la verificación («Verificación de des_srf_hueco») sigue a las
    finales que se marcan después en la ventana, y uno tecleado no se toca. Ningún cálculo ni cifra
    cambia; lo vio el H3 con ratón y teclado reales.

- **Límites legales y restricciones** (spec 012). Antes de diseñar hay que saber dónde no se puede
  cortar ni rellenar, y después hay que poder demostrarlo en m³. Guía de uso:
  `docs/usuario/limites-y-restricciones.md` de la documentación. Menú **Diseño ▸ Límites y
  restricciones** (sus órdenes dejan de estar en gris; «Cuadrículas mineras…» sigue «Disponible en
  R-32»: es de una segunda spec).
  - **Límites…**: el límite legal (la concesión o la autorización; varios se unen) y el perímetro de
    actuación, de capas de polígonos del proyecto, con su motivo, su decisor, su fecha y el
    resguardo hacia dentro del límite legal. El informe da el área de cada uno en m² y en ha, la de
    su intersección y la **franja de solo relleno** (el perímetro que queda fuera de la concesión)
    parte a parte, con su área y las coordenadas de su centro, y «Ir a» la encuadra.
  - **Restricciones…**: una capa tipada con **once tipos** —límite legal, perímetro de actuación,
    intocable, exclusión, sin corte, solo relleno, solo restauración, banda de resguardo, sin
    relleno, preferible no afectar y requiere acceso—, de polígonos, líneas o puntos, con resguardo,
    peso, motivo, decisor y fecha. **Desde una capa…** crea las de todas sus entidades (un tipo
    para todas o el campo que lo da, con su correspondencia de valores) e informa de las creadas y
    de las rechazadas, con la entidad y el motivo; la capa de origen no se toca. Cada restricción
    tiene un código que no cambia. Los **resguardos, el peso y «activa» no tienen valor por defecto**
    (una distancia de seguridad por defecto acabaría en un plano) y valen **por versión**: la
    propiedad puede liberar o endurecer una zona en una versión sin redibujarla. Una restricción
    **incompleta** (sin motivo ni decisor, como las que se dibujan en QGIS, o sin un resguardo) o
    **no válida** (que se corta a sí misma, sin área, una línea o un punto sin resguardo) **bloquea
    la compilación** con la lista de todas; **Completar…** la arregla.
  - **Editar en QGIS 4.2**: las tres capas (polígonos, líneas y puntos) están en el GeoPackage del
    proyecto con **un estilo por tipo** y el tipo como **lista de valores en español**. Lo que se
    dibuja, se cambia o se redibuja en QGIS se anota como edición fuera de Geoblender y deja
    obsoletas las máscaras y las verificaciones, con la causa.
  - **Compilar las máscaras**: las restricciones activas de la versión pasan a la rejilla del
    proyecto con una sola regla, la del lado seguro: una celda está **dentro de una zona** si alguna
    parte de su área queda a menos del resguardo, y **dentro de un límite** solo si toda su área
    queda dentro. Salen el **dominio por defecto** (perímetro ∩ límite legal − intocables −
    exclusiones, con sus resguardos), el corte y el relleno admitidos, la franja, las zonas y una
    rejilla de clases; las prohibiciones **siempre se suman** (ninguna prioridad devuelve un
    movimiento que otra restricción prohíbe) y se informa de dónde no cabe ningún movimiento y por
    qué restricciones. Al compilar de nuevo, **el área ganada y perdida** de cada restricción que
    cambió (redibujar el perímetro en QGIS se ve). Son datos de la versión: se congelan
    con su revisión y se reproducen. Con 500 restricciones de 100.000 vértices en una rejilla de 2,8
    millones de celdas, unos 3 s, por pasos y con Esc. **Exportar las máscaras…** escribe la rejilla
    de clases como GeoTIFF con su leyenda en español, que QGIS carga solo.
  - **Buscar elementos intocables por sector…**: los sectores de una capa de polígonos (o el
    perímetro entero), hasta diez capas de infraestructuras y una distancia de búsqueda (25 m,
    «sin confirmar»). Lista cada entidad a esa distancia con sus atributos, para **convertirla en
    intocable** (con su resguardo y su motivo) o **descartarla con un motivo**; **cerrar la
    búsqueda** deja constancia de qué se revisó, quién y cuándo, y la búsqueda **vuelve a pendiente**
    si cambia el sector o una capa consultada: las máscaras, la verificación y el diálogo de congelar
    lo dicen («Búsqueda de elementos intocables pendiente en: Sector 2»). Un sector con diez capas
    de 10.000 entidades, en 1 s.
  - **Intenciones del cliente…**: las marcas del cliente, con su papel (proteger, rellenar, explotar a
    una cota, conservar como está, plataforma, talud a tratar), su fecha y su documento de origen,
    se guardan aparte y **no cambian ninguna máscara ni verificación**; **Convertir en
    restricción…** crea una restricción enlazada a la intención, que no cambia. En la vista, en
    violeta, con un estilo que ninguna restricción usa.
  - **Ver restricciones y límites** (el **control 30** y el menú): sobre la Vista 3D, el contorno de
    cada restricción con un color por tipo, su nombre, su zona rayada, el dominio, la franja y una
    leyenda, sin escribir en el proyecto; se quita al conmutar a Blender. Activarla, menos de 1 s.
    La **barra N ▸ Restricción** enseña la seleccionada: tipo, resguardos y peso con su tipo y su
    ámbito, motivo, decisor, fecha, decisión de la propiedad, estado y las cifras de su última
    verificación.
  - **Verificar un diseño por recinto…** (también en Cubicación ▸ Control de cifras): una o hasta
    diez superficies finales —**también una importada de fuera**— frente a la de partida dan, por
    recinto (cada restricción, «Fuera del perímetro de actuación» y «Fuera del límite legal»), el
    **corte y el relleno en m³** y el área con movimiento, con el veredicto: «no cumple» con una
    sola celda que corta o rellena donde no se puede (0 m³ de tolerancia, por encima del espesor
    mínimo de verificación de 0,02 m), la afección sin juicio de una «preferible no afectar» y «sin
    comprobar» en «requiere acceso». Cada **grupo de celdas** que incumple sale con su recinto, su
    área, su volumen, su espesor máximo y su centro (**Ir a**), y la **rejilla de incumplimientos**
    se carga en la vista y se abre en QGIS. Tres finales en todos los recintos, de 3 a 4,2 s; Esc
    no deja nada a medias.
  - **Versiones y procedencia**: compilar y verificar son operaciones de la versión, con sus cifras
    con tipo y procedencia; quedan obsoletas al cambiar una restricción, un sector, una búsqueda, una
    superficie o un parámetro, se recalculan con «Recalcular lo obsoleto», se congelan con su
    revisión y se reproducen con las mismas cifras. **Congelar** una revisión lista los hallazgos de
    las verificaciones (recintos que no cumplen, verificaciones obsoletas o con la búsqueda
    pendiente, superficies de diseño sin verificar) y pide aceptarlos con un motivo, que queda en la
    revisión: no se bloquea, pero no pasa sin que nadie lo vea. El formato del proyecto no cambia
    (sigue el 3): las tablas `core_constraint_polygon`, `core_constraint_line`, `core_constraint_point`,
    `core_intention`, `core_sector`, `core_untouchable_search` y `core_untouchable_hit`, el estilo en
    `layer_styles`, las máscaras (`gis_msk_…`, `gis_mskz_…`, `gis_mskr_…`, `gis_mskp_…`,
    `gis_mskg_…`) y las verificaciones (`res_chk_…`, `res_chkg_…`, `rasters/res_chkv_…`) se crean al
    usarse.
  - **Importar capas con el papel «Entidades»** (Topografía ▸ Importar ▸ Capas vectoriales…):
    puntos, líneas o polígonos con todos sus campos, llevados al sistema del proyecto, de donde
    salen las restricciones, las infraestructuras que se buscan, las marcas del cliente y los
    sectores. Una capa que mezcla geometrías se importa en dos.
  - **Tras la verificación única** (01/11/2026), sin cambiar ninguna cifra de los casos de
    referencia: habilitar Geoblender vuelve a tardar 0,45 s (las órdenes de la spec 012 importan su
    cálculo al usarlo); una zona alineada con la rejilla ya no gana un anillo de celdas por el
    redondeo de las coordenadas de un UTM (la tolerancia de la celda sale de las coordenadas de la
    rejilla: 1 µm con nortes de 4,4 millones de metros); una restricción mucho mayor que la rejilla
    (50 km con celdas de 1 m) se compila en 0,15 s y no en 88 s; la **decisión de la propiedad** se
    enlaza a una restricción en «Desde una capa…» y en «Completar…», y «Convertir en restricción…»
    hereda la de la intención; una capa sin entidades lo dice, sin la lista vacía de rechazadas; y
    la superposición de polígonos que se tocan en una esquina ya no escribe un aviso en la consola.
    Las llamadas de «Recalcular lo obsoleto» tardan de 0,40 a 0,55 s, y la transacción final de
    compilar y verificar pasa de los 0,2 s de las demás (hasta 0,5-0,6 s).
  - **Varios límites legales** (el hallazgo F-1 de la verificación única, decidido por Samuel el
    01/11/2026): **la zona, la cifra y la banda hacia dentro de cada límite legal son las suyas**,
    no las de la unión. Dos concesiones contiguas de 900 m² dan 900 m² cada una (antes, 1.800 m²
    cada una), la suma de las zonas es el límite legal, y un corte de 2 m³ en la banda se cuenta y
    se lista **una vez**: un solo recinto, un solo grupo y una sola línea al congelar (antes salía
    en el recinto de cada concesión). Cada celda de la banda va a un solo límite (la que está en
    dos concesiones que se solapan, a la primera por código). El dominio, el corte y el relleno
    admitidos, la franja y la rejilla de clases siguen formándose con la unión, y manda el mayor
    resguardo hacia dentro, en todo el contorno. Con un solo límite legal, las mismas cifras que
    antes. La compilación sube a la versión 1.1 de su algoritmo: lo compilado con la anterior (y las
    verificaciones que lo usaron) queda obsoleto y «Recalcular lo obsoleto» lo rehace.
  - **Tras ver la spec en pantalla** (01/11/2026, a 1920 px con la escala 1,0, con ratón y
    teclado): la barra N y la ventana de Restricciones enseñan el valor de cada parámetro («V01:
    8 m [ADO]»), con su nombre y «Cambiar…» en líneas propias, sin cortes ni valores escondidos; y
    la línea de cada grupo de la verificación y de cada parte de la franja del informe de límites
    se lee entera, con «Ir a» en su propia fila. Ninguna cifra cambia.

- **Cubicación entre superficies** (spec 011). El número que se entrega —la cubicación mensual de
  una cantera, la de un proyecto o un plan de labores— sale de un solo cálculo, con tipo y
  procedencia. Guía de uso: `docs/usuario/cubicacion.md` de la documentación.
  - **Cubicar entre dos superficies…** (menú Cubicación, el control 28 y **Mayús+Alt+M**): con dos
    superficies seleccionadas, las propone (de partida, la más alta; «Invertir» las cambia) e Intro
    cubica. Da desmonte, terraplén y neto (m³) y el área con dato, sin dato y sin movimiento (m²),
    celda a celda con el **área real de celda**, opcionalmente dentro de un ámbito (con la fracción
    exacta de cada celda; un ámbito con polígonos que se solapan, que se cortan a sí mismos o sin
    área se rechaza con la lista antes de cubicar, para no contar nada dos veces). Superficies: rejillas del proyecto o de la versión activa, las congeladas
    en la revisión de la que parte o una cota constante; **ninguna se remuestrea**: dos que no
    están en la misma rejilla, sistema o datum vertical se rechazan nombrando la diferencia y la
    orden que lo arregla. El espesor mínimo es un umbral (0 m por defecto). La pirámide de
    referencia da su volumen con error ≤ 0,1 % con celdas de 2, 1 y 0,5 m. Dos superficies de 2,8
    millones de celdas, en menos de 1 s (en `Z:`, unos 1,1 s).
  - **Diferencia entre superficies…**: la rejilla final − partida como dato de la versión, en la
    vista sobre la superficie final, en rojos (desmonte), azules (terraplén) y gris (sin
    movimiento); su menú «Diferencia ▾» la exporta a GeoTIFF para el cliente y QGIS.
  - **Por unidad, fase y banco…**: por las fases o zonas de una capa importada con el papel nuevo
    **«Dominios»** (cada polígono, con la fracción exacta de cada celda; los que se solapan o no
    valen se rechazan con la lista y el área de cada solape), por **bancos** anclados a cotas
    absolutas (o una lista de cotas) y por las **unidades** de la columna de materiales, todo en
    un solo cálculo que cuadra con el total. Con 8 unidades, 20 fases y 30 bancos, unos 4–5 s.
  - **Materiales y densidades…**: la columna del proyecto de arriba abajo (natural, antrópica con
    su rejilla de espesores, compuesta con sus componentes y porcentajes), útil o estéril, in situ
    o suelto. **El escombro va en su sitio**: presente donde su espesor pasa de **un único umbral**
    (0,30 m), con su volumen desde su base hacia arriba, y las unidades de debajo cortadas en esa
    base; nunca se descuenta en proporción. Las densidades, los K y los porcentajes son parámetros
    con tipo e historial, **sin valor por defecto**; el K y los porcentajes, también solo para una
    versión.
  - **Toneladas y relaciones**: lo in situ, V · densidad (y su volumen esponjado, V · K); lo
    suelto (un acopio), **V · densidad / K**. Lo que no tiene densidad sale sin toneladas, con su
    aviso, y la cubicación sin total de toneladas: nada se supone. Relaciones estéril/útil en
    m³/m³ y en t/t, en total y por fase, y la intrínseca de las compuestas (**Ratios…**).
  - **Por momentos de extracción…**: la suma de unas cubicaciones (explotación, desdoblado,
    stock…) frente a la directa, en m³ y en %, con aviso por encima de la tolerancia (1 %); ninguna
    cifra se ajusta. Su tabla (momento × unidad, la suma y la diferencia) está en el panel y en el
    CSV, con la columna «Momento».
  - **El panel** (N ▸ Proyecto ▸ Cubicaciones, y la misma tabla en una ventana al terminar de
    cubicar, por unidades o por momentos, o con Ratios…): las cubicaciones de la versión activa con su revisión («V03.r1 en curso», «V03 vigente: r1»), la
    tabla filtrable por fase, banco y unidad, cada valor con su unidad, su tipo y sus marcas, los
    parámetros usados y el factor combinado (la escala de la proyección por la de la elevación y
    su efecto en %, informado y no aplicado: los volúmenes son «de cuadrícula»). Las cifras se ven
    con los decimales de su unidad (91 451 m³; 1,57 m³/m³).
  - **Exportar CSV…**: para Excel en español (UTF-8 con BOM para las tildes, «;» y coma decimal), con una cabecera de
    procedencia (proyecto, versión, revisión, superficies con su hash, parámetros con su tipo,
    fecha y versión de Geoblender) y una fila por valor, con el **valor completo**.
  - **Son las primeras operaciones de versión**: sus cifras son de la versión activa, quedan
    obsoletas cuando cambia lo que usaron (un K cambiado solo rehace las toneladas y el in situ de
    lo suelto, no los m³ de la cubicación), se
    recalculan con «Recalcular lo obsoleto», se congelan con su revisión y se reproducen con las
    mismas cifras. Sin versión activa se pide una; con la versión SUPERADO o en solo lectura, las
    órdenes salen desactivadas con su motivo. Esc a mitad no deja nada. El formato del proyecto no
    cambia (sigue el 3): sus tablas (`res_materials`, `res_vol_…`, `res_ton_…`, `res_stg_…`) y su
    rejilla (`rasters/res_dif_…`) se crean al usarse.

- **Versiones, revisiones e instantáneas** (spec 009). El proyecto guarda alternativas de diseño
  con identidad propia, sin que cambiar de estado rompa nada. La topografía y los sondeos son del proyecto, comunes a todas las versiones; las
  primeras operaciones de versión son las de la cubicación (spec 011), y el diseño vendrá después.
  Las versiones se crean, cambian de estado, se anotan las decisiones de la propiedad y sus
  revisiones se congelan con lo que tengan. Guía de uso: `docs/usuario/versiones.md` de la documentación.
  - **Versiones con su estado** (Proyecto ▸ Versiones, el control 8 del acceso rápido y el menú
    «Versión ▾» de la colección de una versión): Nueva versión… (rasgo, título, motivo, de cuál
    parte y el encargo) le da el código siguiente (V01, V02…, que no cambia nunca), en BORRADOR y
    con su revisión r1 abierta; Cambiar estado… solo ofrece lo que se puede (a VIGENTE, con una
    revisión congelada, y la VIGENTE anterior pasa a SUPERADO en el mismo paso; a DESCARTADO, con
    motivo). **Cambiar de estado no toca ningún fichero** salvo la base del proyecto, su diario y
    la cabecera, y QGIS sigue abriendo todas las capas, también las de las instantáneas (unos
    0,01 s en disco local y 0,07 s en `Z:`). Una versión SUPERADO o DESCARTADO no cambia: sus
    órdenes dicen «V09 está en estado SUPERADO: cree una versión nueva a partir de ella». Nada se
    borra.
  - **La versión activa** es de cada sesión: el control 8 la dice con el color de su estado
    («● V10.r2»; VIGENTE verde, BORRADOR ámbar, SUPERADO gris, DESCARTADO marrón) y la barra de
    estado, «V10.r2 VIGENTE». Cambiarla no escribe en el proyecto (se puede en solo lectura, para
    consultar); al abrir, la de la vista, la de este equipo o la VIGENTE.
  - **Partir de otra versión** hereda sus parámetros de versión («Heredado de V10.r2») y lo
    congelado en su última revisión, como entrada posible; **nunca sus resultados ni sus cifras**.
  - **Nueva revisión…** congela la revisión abierta y abre la siguiente, con su motivo: copia a
    una instantánea (`snapshots/V10.r2/`, en GeoPackage, GeoTIFF y npz) lo que la versión produjo
    y lo derivado o editable a mano de aguas arriba, comprobando cada copia, sin copiar otra vez
    lo que ya está en otra instantánea (se referencia), y anota sin copiarlo lo inmutable del
    proyecto (lo importado y los originales, los parámetros, las operaciones y las cifras). No
    congela con una entrada cambiada sin decidir ni con una operación de la versión en curso; si
    hay resultados obsoletos, operaciones que esperan revisión a mano o entradas no localizables,
    los lista y hay que aceptarlos (quedan anotados). Con su avance en la barra de estado y Esc,
    que no deja nada a medias; tampoco un cierre de Blender (lo copiado se aparta a `orphans/`).
    **Desactivar Geoblender a mitad** la cancela como Esc, igual que Reproducir…, Cargar en la
    vista, Refrescar, la copia local y la publicación: sin nada a medias, sin el avance en la
    barra de estado y sin nada que apartar al volver a activarlo.
    Congelar 1 GB en disco local, unos 24 s; **5 GB en `Z:`, unos 3 min**. Una revisión que no
    cambia nada hace crecer el proyecto menos de 1 MB (con 2 000 elementos).
  - **Lo vigente** de una versión es lo de su última revisión congelada; lo de la abierta, «en
    curso». Lo de una versión SUPERADO o DESCARTADO ya no se marca obsoleto ni se cuenta en
    «! n obsoletos», pero **dice el estado que tenía al congelarse** en Elemento activo y en el
    inventario («VIGENTE · OBSOLETO AL CONGELARSE, ACEPTADO», «A REVISAR A MANO AL CONGELARSE»,
    «NO REPRODUCIBLE»), y cada cifra vigente o congelada de la ficha, el suyo debajo («obsoleta
    al congelarse, aceptada»); lo «en curso», el estado de hoy.
  - **Instantáneas comprobadas**: al abrir el proyecto (dentro de su comprobación, en segundo
    plano: 200 revisiones en 0,12 s, y en `Z:`, en 2,5–2,9 s) y con «Comprobar cambios en las
    entradas». Un fichero que falta o que cambió deja **solo esa revisión «alterada»**, con un
    aviso grave que la nombra a ella y al fichero: no se usa ni se reproduce, y el proyecto sigue
    en escritura. Las fechas no cuentan: una copia de seguridad restaurada no avisa.
  - **Reproducir la versión desde sus entradas congeladas**: vuelve a calcular en la caché, sin
    tocar el proyecto, cada operación de la última revisión congelada con sus entradas y sus
    parámetros congelados, y dice qué resultados (por su hash de contenido) y qué cifras coinciden
    y, en los que no, la causa probable (otra versión del algoritmo, de Geoblender o de una
    biblioteca). Con su avance y Esc.
  - **Encargos y decisiones de la propiedad** (Proyecto ▸ Control ▸ Procedencia y registro):
    quién decide, cuándo, qué y su documento o una referencia en texto, enlazada a los parámetros
    y las versiones que afecta; se ve junto a cada parámetro en Parámetros del proyecto y en el
    control 8. No se cambian ni se borran.
  - **Parámetros por versión**: en los que su módulo lo admite, Cambiar parámetro… pregunta «¿Para
    el proyecto o solo para V11?», y el panel dice los dos valores («V11: 1,25 [HIP] · proyecto:
    1,36 [ADO]»).
  - **En la vista**, un dato de una versión va en la colección de su versión, «V10 · Definitiva
    [VIGENTE] r2», con el color de su estado, que cambia solo al cambiar de estado (una versión
    SUPERADO no se oculta). **Renombrar en el Outliner** la colección de una versión, o el objeto
    de cualquier dato del proyecto, guarda el texto como su título y vuelve a generar el nombre
    con él, sin cambiar ninguna ruta. El inventario y Elemento activo enseñan las versiones, sus
    revisiones y las cifras vigentes y «en curso» de cada dato de versión.

- **Vistas regenerables** (spec 010). Lo que se ve en Blender es una vista del proyecto, nunca
  su fuente: se pone al día desde el proyecto, sin escribir nada en él (también en solo
  lectura) y sin borrar ningún objeto.
  - **La vista marca en vivo lo que no está al día.** En menos de 1 s tras cualquier cambio en
    el proyecto (un recálculo, un parámetro, una entrada actualizada o descartada, otra sesión
    que escribe) o un Ctrl+Z que devuelve un objeto a una carga anterior, los objetos y su
    colección cambian de nombre sin volver a cargarse: «MDT mdt_norte [VIGENTE · NO AL DÍA]»
    (muestra un contenido anterior), «[VIGENTE · OBSOLETO]», «[SIN RESPALDO]» (su dato ya no
    está en el proyecto o se descartó) o «[FALTA]». Lo que hacía solo la vista de los sondeos,
    ahora en todo dato cargado. Mientras haya algo así, el control 7 del acceso rápido
    («Refrescar») sale resaltado y su descripción dice cuántos («3 datos de la vista no están
    al día»). Los objetos del usuario y los de «99 Trabajo» no se tocan nunca.
  - **Refrescar las vistas desde el proyecto** (F5, Proyecto ▸ Refrescar…, el control 7):
    vuelve a cargar por pasos, con su avance en la barra de estado y Esc, solo lo que no está
    al día (también lo cargado con otro origen local) y, en lugar de lo importado de una
    entrada actualizada, lo importado de la nueva; lo demás no se toca (con el MDT y los
    sondeos en la vista, tras recalcular el MDT, solo el MDT). Cancelado, la vista queda como
    estaba; al terminar, «Vista al día: 1 dato vuelto a cargar, 2 sin respaldo en el proyecto,
    197 al día»; Ctrl+Z deshace la recarga. Un dato obsoleto no se recarga (su contenido no
    cambió): primero Recalcular lo obsoleto. Antes, F5 decía «Disponible en R-07».
  - **Al abrir el proyecto** (o otra vista suya con él abierto), lo que no está al día se marca
    sin volver a cargarlo y se dice una vez («3 datos de la vista no están al día: Refrescar
    (F5)»), y la superposición de los sondeos al día (etiquetas, leyendas y marcas) se rehace
    en segundo plano, sin volver a cargarlos. Abrir tarda lo mismo con la vista que sin ella.
  - **Abrir el proyecto de una vista.** Al abrir con doble clic una vista sin su proyecto, además
    del aviso de siempre, un diálogo ofrece «Abrir el proyecto de esta vista»: lo busca donde lo
    guardó la vista y, si no está, entre los proyectos recientes del equipo por su identidad, y
    lo abre con sus reglas de siempre (cerrojo, solo lectura, migración). «Ahora no» no abre
    nada, y el panel Proyecto mantiene el botón. Si no lo encuentra, dice dónde se esperaba y
    con qué identidad, y «Localizar el proyecto…» solo acepta ese proyecto. No se ofrece en un
    guion sin interfaz, al recuperar una sesión o un autoguardado, ni en una vista dentro de una
    copia de respaldo del proyecto (`.anterior`, `.respaldo-esquema-N`, `.publicando`).
  - **N ▸ Proyecto ▸ Elemento activo**: del dato del objeto activo, leído del proyecto, su tipo,
    su estado, si está al día en la vista, su versión (spec 009; «—», lo del proyecto), la
    operación que escribió su contenido (con su fecha y la versión de Geoblender), sus entradas
    con su hash, sus derivados con «obsoleto» y sus cifras con su unidad y su tipo; Procedencia
    abre su cadena entera.
  - **N ▸ Proyecto ▸ Inventario**: lo registrado en el proyecto, cargado o no (entradas y
    datos), con su estado, sus marcas (obsoleto, entrada cambiada) y si está en la escena;
    filtros por tipo, estado (los vivos, por defecto), versión, presencia en la escena y texto
    (sin distinguir mayúsculas ni tildes), como mucho 500 filas a la vez («… y 19 500 más: afine
    el filtro»), y Cargar en la vista, Descargar y Procedencia de la fila elegida (desactivadas
    con su motivo si no se puede). Al cargar o descargar (desde el inventario, el menú o un
    guion), sus filas se ponen al día sin volver a leer el proyecto.
  - **Cifras de la selección** (control 29; Herramientas ▸ Consulta): las cifras registradas de
    los datos de los objetos seleccionados, con su insignia de tipo, su unidad y sus marcas
    («depende de una hipótesis», «obsoleta»), como las de una rejilla de diferencias de la
    cubicación (spec 011). No mide nada; sin cifras registradas en lo seleccionado, dice «Sin
    cifras registradas». Cada objeto guarda además, en texto de solo
    lectura, las cifras de su dato, puestas al día al cargarlo y en cada Refrescar; ningún
    cálculo las lee.
  - Medido con Blender 5.2.1 en el PC de referencia: Refrescar una vista con 200 datos de los
    que cambiaron 10 (uno, una malla de 1 millón de vértices), 1,3 s (≤ 5 s), con el avance cada
    0,13 s como mucho y Esc en 0,12 s; el inventario de un proyecto de 20 000 datos se abre y se
    filtra en 0,08 s como mucho (≤ 0,5 s; en `Z:`, 0,07 s); la marca de 200 datos que quedan
    obsoletos a la vez, al día en 0,63 s (≤ 1 s), sin que ningún paso pase de 20 ms; en `Z:` se
    midió sin cambios y con 10 de 200 no al día: ningún paso pasa de 20 ms (15,3 ms el más largo).

- **Sondeos** (spec 005). La rama geológica empieza: bocas, desviaciones, litología y análisis en
  el proyecto, validados, con su traza 3D y visibles en Blender y en QGIS, sin tocar nunca las
  fuentes y sin suponer ningún convenio. Las órdenes están en el menú **Sondeos** (Importar, Base
  de datos, Validar y desviar, Ver) y en la pestaña **«Sondeos»** de la barra lateral de la Vista
  3D (N); sin proyecto abierto salen desactivadas y dicen el paso previo. La barra superior no
  cambia.
  - **Importar tablas** (Sondeos ▸ Importar ▸ Sondeos…, o un `.xlsx` en «Importar un
    fichero…»; un CSV o un TXT ahí abre el importador de puntos de la topografía): bocas,
    desviaciones, litología, análisis (en columnas por elemento o en filas) y catálogos de
    litologías y elementos, todos los ficheros de una vez, en CSV, TXT o XLSX (una tabla por
    hoja). Un asistente propone el papel de cada tabla por el nombre del fichero o de la hoja
    («bocas», «collars», «desviaciones»…) o, si no lo dice, por sus columnas (una tabla que no
    reconoce queda «No se importa»), y el campo de cada columna por su nombre habitual en
    español o en inglés; y enseña sus 20 primeras filas tal como se van a leer. **Se declara
    siempre**, y nunca se supone: el sistema de referencia y el datum vertical de las bocas (el
    datum empieza «Sin declarar»; una altura elipsoidal de un GNSS se lleva al datum del
    proyecto con el geoide del IGN), la referencia del azimut (cuadrícula, geográfico, o
    magnético con su declinación) y el convenio de la inclinación de las desviaciones y de la
    orientación en boca (negativa o positiva hacia abajo, o desde la vertical), la unidad de
    cada elemento (g/t, ppm, ppb o %), el formato de las fechas de una tabla que las trae, los
    valores sin dato («−99;ND») y si un negativo es «bajo el límite»; mientras falte algo,
    «Importar» está desactivado y dice qué falta. El separador, el decimal, la codificación
    (UTF-8, Windows-1252, Latin-1 o DOS) y la cabecera son ajustes de lectura. Un valor
    vacío o sin dato queda sin dato; «<0,01», como 0,01 con la marca «bajo el límite» y su texto;
    «>x», con la marca «sobre el límite»; uno que no es un número, o con el otro separador
    decimal, se rechaza con su fila, su sondeo, su tramo, su campo y su valor. Las leyes se
    convierten de forma exacta a la unidad de su catálogo, con el valor y la unidad del
    laboratorio conservados. Un XLSX da lo mismo que su CSV. Un fichero o una hoja sin filas
    (solo la cabecera) no se importa: la importación falla diciendo cuál y que no tiene filas.
  - **Importación pendiente** (N ▸ Sondeos): antes de escribir nada, los códigos nuevos (darlos de
    alta; las litologías, con un color propio distinto de los demás) y los sondeos que el
    proyecto ya tiene en alguna tabla que trae la fuente (sustituir sus registros o conservarlos:
    nunca se mezclan dos importaciones en una tabla de un sondeo), con Aplicar y Descartar. Si no
    hay nada que decidir, se aplica sola. El informe de cada tabla (leídos, importados, rechazados
    con su motivo y sustituidos) queda en el proyecto. Cancelar o fallar a mitad no deja nada.
  - **Bases de RecMin** (Sondeos ▸ Importar ▸ Base de sondeos RecMin…, o un `.mdb` en
    «Importar un fichero…»): una base de RecMin Free o Pro (MDB o ACCDB, formatos Jet 4 y ACE,
    esquemas 11 y 12) **en solo lectura**: se lee una copia con el motor de Access del equipo
    en un proceso aparte, con su avance y cancelable, y junto a la base no aparece ningún
    fichero. Entran sin pérdida las bocas, las desviaciones,
    todas sus tablas de litología y de muestras (de columnas por elemento a un valor por tramo),
    los catálogos (litologías con su color, densidad y orden; elementos; sectores, grupos y
    zonas), las intersecciones y los cortes: los valores en precisión simple, por su decimal más
    corto (0,1, no 0,100000001490116), y el identificador de RecMin y los campos sin equivalente,
    conservados. Una base abierta en RecMin (con su `.laccdb` al lado) o de otra versión de
    esquema se lee solo si se confirma; sin un motor que lea su formato, se dice el formato y qué
    instalar (o exportar desde RecMin a CSV), con el motivo entero en una ventana emergente, y no
    se importa nada.
  - **La base y su validación.** Lo importado de cada fuente se guarda tal cual, en lo que se
    declaró, y no cambia nunca; tras cada importación se monta con todo ello la base del proyecto
    y se valida. En la base, las bocas en el sistema de referencia y el datum del proyecto, con
    una transformación de precisión conocida (de ED50 a ETRS89 con la rejilla del IGN, y su
    precisión en el informe); el azimut del norte de cuadrícula, con la declinación y la
    convergencia de cada boca (lo medido queda en cada estación), y la inclinación, negativa
    hacia abajo. **Validar la base de sondeos**: 27 comprobaciones (nombres repetidos, coordenadas
    o profundidad que faltan, estaciones repetidas o fuera del sondeo, tramos mal, solapes,
    códigos fuera de catálogo, huecos, cambios bruscos de dirección, bocas lejos del MDT del
    proyecto o fuera de la ventana de trabajo, unidades distintas, valores ≤ 0 sin marca…), cada
    una con su código (DH-E o DH-W), su alcance y un mensaje que dice qué corregir; un error
    excluye solo lo que fija su alcance (el sondeo, o esa tabla de ese sondeo), y lo demás sigue.
    Con el MDT del proyecto, la diferencia de cada boca con él (su cota menos la del MDT, en m)
    se ve en una fila por boca: el aviso, si pasa de la tolerancia; si no, «Información»; y
    «Sin evaluar», si la boca queda fuera del MDT.
    La lista, con filtros por nivel y código, en N ▸ Sondeos ▸ Validación; **Exportar el informe
    de validación…**, a un CSV para Excel en español (punto y coma, coma decimal y tildes).
  - **Trazas** (Calcular trazas…): por mínima curvatura (o tangente, o tangente equilibrada), de
    todos los sondeos o solo de los de traza obsoleta; la posición de cualquier profundidad, sobre
    el mismo arco y a menos de 1 mm a 500 m de la solución analítica. Si cambian la boca, las
    desviaciones, la referencia del azimut o la declinación de un sondeo, su traza queda obsoleta
    y la vista lo marca en ese sondeo; el método es el de cada cálculo: con otro, o con otros
    parámetros de las trazas, se recalculan todas. **Referencia de azimut y declinación…**
    corrige la de una importación, con su motivo, sin tocar lo medido, y deja obsoletas solo las
    trazas de sus sondeos.
  - **Vista 3D**: tubos coloreados por la litología del esquema elegido con los colores del
    catálogo (gris donde no hay dato), barras de leyes de un elemento con 5 clases por quintiles
    (o las propias) y una clase «< LD», etiquetas «S-12 (160,00 m)» con la profundidad en el
    fondo si se pide, leyenda, y un aspa roja con su código en un sondeo excluido; todo sin
    perder precisión (≤ 0,5 mm de la traza). El radio del tubo cambia en vivo; el esquema, el
    elemento o las clases recargan la vista por pasos (N ▸ Sondeos ▸ Representación).
  - **Valores bajo el límite de detección…**: la regla con que se sustituyen en los cálculos
    posteriores (por defecto, la mitad del límite, ADOPTADO), como parámetro del proyecto con su
    historial; nunca cambia un valor guardado.
  - **QGIS 4.2** abre las bocas (puntos con cota) y las trazas (líneas 3D) en el sistema de
    referencia del proyecto y lo demás como tablas, con los nombres de las columnas en español,
    sin avisos; nada se edita desde QGIS (una boca movida allí bloquea la base hasta aceptar la
    edición con un motivo o recalcularla).
  - **Procedencia** (spec 008): una entrada por fichero (por hoja; la base de RecMin, una) con su
    hash de contenido y su original guardado; importar otra vez lo mismo no lo duplica; un
    fichero cambiado fuera de Geoblender se decide (Actualizar · Mantener la copia · Cancelar), y
    Recalcular lo obsoleto rehace la base, la validación y las trazas. Los 8 parámetros de los
    sondeos (las tolerancias de la validación, el cambio de dirección máximo, la diferencia con
    el MDT, el paso de las trazas y la regla bajo el límite), ADOPTADO «sin confirmar».
  - Medido en el PC de referencia con una campaña de 2 000 sondeos, 20 000 estaciones, 50 000
    tramos y 500 000 análisis: importar sus seis CSV de principio a fin, 29,5–30,0 s (≤ 30 s);
    desde una base de RecMin, 32,5 s (cancelar, 0,11 s, sin dejar ningún proceso); validar,
    0,3 s; las trazas y 100 000 posiciones, 0,05 s; la vista, 1,4 s; el hash de una base de
    RecMin de 100 MB, 22 s. La interfaz no se para más de unos 0,15 s en ningún paso con el
    proyecto en el disco del equipo; con el proyecto en la red, lo que hace Geoblender en cada
    paso no pasa de unos 0,18 s, y las esperas del servidor al guardar y al enviar lo escrito
    (vistas de hasta 0,5 s) se miden aparte, sin límite (lo decidió IMGA: spec 005, 0.5).

- **Topografía base** (spec 006). La primera función minera: el terreno con el que se diseña y
  se cubica, exacto, en el sistema de referencia del proyecto y con su procedencia. Las órdenes
  están en el menú **Topografía** (Importar, Superficies, Analizar y Exportar) y en **Proyecto ▸
  Intercambio** (Importar un fichero…, Cargar en la vista…, Descargar de la vista); sin proyecto
  abierto salen desactivadas y dicen el paso previo («Primero abra un proyecto (Proyecto ▸
  Proyecto ▸ Abrir proyecto…)»), y en solo lectura, el motivo. La barra superior no cambia.
  - **Importar un MDT** (Topografía ▸ Importar ▸ MDT ráster…): GeoTIFF de una banda (sin
    compresión, DEFLATE, LZW o PackBits; cotas en coma flotante o enteras; TIFF o BigTIFF),
    ESRI ASCII Grid con su `.prj` y XYZ en malla regular. Se guarda en el proyecto en su rejilla
    de origen, cada cota igual a la del fichero y las celdas sin dato como sin dato; el informe
    dice la rejilla, la codificación y cuántas celdas tienen dato. **El sistema de referencia y
    el datum vertical son obligatorios**: si el fichero no los declara, se declaran en el
    diálogo (el datum empieza «Sin declarar»; «El del proyecto» lo propone, pero hay que
    elegirlo) y nunca se supone el del proyecto. Se rechaza, diciendo el fichero, lo que tiene y
    qué hacer, sin importar nada: compresión JPEG, ZSTD o LERC («Guárdelo en QGIS con
    compresión DEFLATE o LZW…»), varias bandas, georreferencia girada, escala u offset de
    valores, más de 100 millones de celdas (recortarlo en QGIS) o un XYZ que no forma una malla.
    Un GeoTIFF *PixelIsPoint* se desplaza medio paso, con aviso. Avisa si el MDT sale de la
    ventana de trabajo (se importa entero; la rejilla del proyecto solo cubre la ventana) o si
    alguna celda queda a más de 8 km del origen local, con el error estimado en mm.
  - **Otro sistema de referencia u otro datum**: se transforma al del proyecto con una
    transformación de precisión conocida que no depende de la configuración de PROJ ni de GDAL
    del equipo ni de internet, y el informe dice cuál y su precisión: de **ED50 a ETRS89 con la
    rejilla del IGN** `es_ign_SPED2ETV2` (0,2 m; comprobado en el vértice REGENTE 55901, a
    0,009 m de su reseña) y de **alturas elipsoidales ETRS89 a altitudes con el geoide del IGN**
    (0,05 m; también en Canarias). Sin una transformación de precisión conocida, no se importa,
    y se nombran los dos sistemas. Si la mediana de la diferencia con un MDT del proyecto está
    entre 40 y 60 m (posibles alturas elipsoidales de un GNSS o un dron sin geoide), se avisa
    con la mediana y la importación espera a que la persona la confirme.
  - **Rejilla de cálculo de paso exacto** (Topografía ▸ Superficies ▸ Rejilla de proyecto desde
    un MDT…): el MDT en la rejilla del proyecto (su paso, de 0,5 a 5 m; 1,000 m por defecto,
    alineada a metros enteros), con el área real de cada celda en todo cálculo de áreas y
    volúmenes. Por defecto, **media ponderada por área** si las celdas del MDT no son mayores
    que las del proyecto (un MDT de dron de 0,5 m a 1 m: conserva el volumen) e **interpolación
    bilineal** si lo son (un MDT05 del IGN de 5 m a 1 m, sin escalones de 5 m); el informe dice
    el método. Una celda que el MDT no cubre del todo queda sin dato: nunca se rellena con
    ningún valor. Un ráster ya alineado con el paso del proyecto sale idéntico. Desde ED50, se
    reproyecta en segundo plano.
  - **Puntos y líneas de rotura** (Topografía ▸ Importar ▸ Puntos y líneas de rotura…): un CSV,
    TXT o XYZ de levantamiento con su asistente (codificación UTF-8, Windows-1252, Latin-1 o DOS;
    separador; coma o punto decimal; cabecera; y el papel de cada columna: punto, X, Y, Z, código
    y línea, con una vista previa de las primeras filas). Las coordenadas se guardan tal cual,
    en doble precisión; el informe da las filas leídas, las rechazadas (con su número y el
    motivo) y los duplicados. Las roturas, duras (son aristas del TIN) o blandas (solo aportan
    sus puntos); una rotura sin cota o de un solo punto se rechaza. Del fichero se guarda una
    copia en el proyecto. **Capas vectoriales** (Importar ▸ Capas vectoriales…): una capa de un
    GeoPackage, también uno que QGIS tiene abierto (se lee una copia), como puntos, líneas de
    rotura, curvas de nivel (con su campo de cota o la Z de sus vértices) o contorno y huecos;
    las geometrías curvas se rechazan y los valores M se descartan con aviso.
  - **TIN** (Topografía ▸ Superficies ▸ TIN desde puntos y líneas de rotura…): triangulación de
    Delaunay restringida en la que cada rotura dura es una sucesión de aristas, con los vértices
    en sus coordenadas exactas y todos los triángulos con la normal hacia arriba; con contorno,
    huecos y lado máximo opcionales. Si dos puntos coinciden en planta, dos roturas se cruzan o
    una pasa por un punto con cotas que difieren más de 0,01 m, no se crea el TIN y se lista cada
    conflicto con sus nombres, su posición y sus dos cotas («las líneas de rotura «PIE_3» y
    «CAB_2» se cruzan en (700 020,000; 4 400 020,000) con cotas 805,000 m y 825,000 m»); para
    los puntos que coinciden se elige media, mínima, máxima, el primero o cancelar, y las roturas
    se corrigen en su fuente. Dos roturas que se cruzan a la misma cota comparten el vértice. Un
    levantamiento de hasta unos 350 000 puntos lo triangula Blender al momento (si tarda más de
    1 s, la barra de estado lo avisa antes: «Triangulando 300 000 puntos (unos 1,9 s)…», la
    única pausa de la interfaz, aprobada por IMGA); uno mayor, en segundo plano, más despacio.
    **Desde curvas de nivel** (TIN desde curvas de nivel…): añade puntos entre curvas vecinas
    donde quedan triángulos planos, hasta menos del 1 % (en el caso de referencia, del 19,3 % al
    0 %), y dice el porcentaje antes y después y los puntos añadidos; una cima o un fondo sin
    punto acotado queda plano, y se dice. **MDT ⇄ TIN…** convierte una rejilla en TIN y al
    revés con las mismas cotas.
  - **Curvas de nivel** (Topografía ▸ Analizar ▸ Curvas de nivel…): de una rejilla o de un TIN,
    3D con la Z igual a su cota y marcadas como maestras o no, con equidistancia, cota base,
    maestras cada n m (por defecto, 1 m y maestras cada 5 m), desfase de las maestras,
    simplificación y longitud mínima. Solo quedan abiertas en el borde de la superficie o de sus
    huecos, sus vértices están sobre la superficie (a 1 mm como mucho) y en una silla no se
    cruzan ni se tocan, también con un punto de la rejilla justo a la cota de una curva (pasan
    a 2 cm de él). En la vista, las maestras se dibujan con un trazo más grueso.
  - **Validar la superficie** (Topografía ▸ Superficies): el área y el % sin dato, cada hueco
    interior con su área, las celdas fuera de la ventana de trabajo, las cotas fuera del rango
    plausible (−500 a 5 000 m: un −9999 que nadie declaró como sin dato) y, en un TIN, el % de
    triángulos planos, el lado máximo y los degenerados.
  - **Verlo en Blender** (Proyecto ▸ Intercambio ▸ Cargar en la vista… y Descargar de la vista):
    rejillas, TIN, puntos, roturas y curvas, en la colección «Datos base / Topografía» con su
    estado y su fecha, sin perder precisión (de vuelta a coordenadas reales, 0,24 mm de error a
    8 km del origen); el objeto «Ancla del proyecto» lleva las esquinas de la ventana de
    trabajo, el recorte de la vista se ajusta a lo cargado y, con el cursor 3D sobre un
    vértice, la barra de estado da sus coordenadas reales. Una malla con caras hacia abajo o
    cuyo volumen no cuadra con el de la rejilla no se muestra como superficie. Una rejilla de
    menos de 2 m se puede ver con versiones de 2 y 5 m para la vista general («Nivel de
    detalle»), sin tocar la de cálculo. La carga va por pasos, con su avance en la barra de
    estado, y Esc la cancela sin dejar nada a medias; descargar quita los objetos y no toca el
    proyecto. **Importar un fichero…** (o soltarlo sobre la Vista 3D) abre el importador que
    corresponde a su extensión (`.tif`, `.asc`, `.xyz`, `.csv`, `.txt`, `.gpkg`).
  - **Entregables y QGIS** (Topografía ▸ Exportar): **Superficie o rejilla a GeoTIFF…** escribe
    un GeoTIFF float32 con sin dato −9999, compresión sin pérdida y el sistema de referencia del
    proyecto (cada cota, la del proyecto redondeada a float32: menos de 0,12 mm por debajo de
    4 096 m); **Capas a GeoPackage…**, puntos, roturas, el TIN como triángulos, curvas (con
    `elevation` e `is_index`) y contornos, con Z, coordenadas idénticas a las del proyecto y un
    **estilo por defecto de QGIS para las curvas** que dibuja las maestras más gruesas (0,5 mm
    frente a 0,25 mm). QGIS 4.2 abre sin avisos de sistema de referencia las rejillas del
    proyecto (`rasters/`) y los entregables, con la misma cota en cada celda. Nunca se escribe
    sobre una fuente, en su carpeta o en una carpeta de solo lectura (se nombra), ni sobre un
    fichero que ya existe sin confirmarlo; uno abierto en QGIS da error sin dejar un fichero a
    medias. Dentro del proyecto, solo en `exports/`.
  - **Transformar coordenadas** (Proyecto ▸ Georreferencia ▸ Transformar coordenadas…): puntos
    tecleados entre dos sistemas del catálogo (ED50 → ETRS89, de un huso a otro), con 1 mm, la
    transformación y su precisión, el factor de escala y la convergencia de cuadrícula. Si otra
    extensión de Blender trae otra versión de pyproj, las transformaciones se desactivan con un
    mensaje que dice las dos versiones, y el resto de Geoblender sigue funcionando.
  - **Procedencia** (spec 008): cada importación registra su entrada con su hash de contenido y
    los sistemas de referencia declarados, y cada operación sus parámetros, el triangulador, la
    versión de su algoritmo y el hash de sus resultados. Los 17 parámetros de la topografía
    (tolerancias de duplicados, fracción mínima cubierta, umbral de triángulos planos, los de
    las curvas, el límite de celdas…) salen en Parámetros del proyecto como ADOPTADO «sin
    confirmar» hasta que alguien los confirma; un valor tecleado en un diálogo vale para esa
    orden y no cambia el parámetro. Importar otra vez lo mismo no lo duplica; si un levantamiento
    cambia fuera de Geoblender, el TIN que depende de él espera a que se decida (Actualizar ·
    Mantener la copia · Cancelar), y al actualizarlo el TIN y sus curvas quedan obsoletos y
    **Recalcular lo obsoleto** los rehace.
  - **Sin parar la interfaz**: lo que tarda (importar, remuestrear, triangular, curvas, validar,
    exportar) va en segundo plano, con su avance en la barra de estado y su cancelación, y lo
    que vuelve al proyecto se incorpora por pasos («Incorporando «…» al proyecto… n %»).
    Cancelar o fallar a mitad no deja nada escrito en el proyecto.
  - **Casos de referencia** (los cálculos son exactos celda a celda): la corta circular de
    1 308 944,006 m³ con celdas de 1 m, a +0,0005 % como mucho (≤ 0,01 %; con 4 m, ≤ 0,025 %);
    un prisma de 10 m sobre celdas de 1,000417 × 1,000500 m, 10 009 168,75 m³ exactos (suponer
    1 m² por celda habría dado −0,09 %); remuestrear a la rejilla del
    proyecto conserva el volumen de la zona cubierta (error 0); las curvas de un cono de
    referencia, a 0,006 m del círculo teórico (≤ 0,01 m).
  - Medido en el PC de referencia con datos de un proyecto grande: importar un MDT de varios
    millones de celdas tarda 5,8 s con DEFLATE y 14,3 s con LZW (0,11 GB más de memoria); su
    rejilla de 1 m (varios millones de celdas), 2,2 s, y desde ED50, 26,5 s; un TIN de 300 000 puntos y
    10 000 tramos de rotura, 4,4 s (el triangulador propio, 20 000 puntos en 0,35 s); las curvas
    de 1 m de esa rejilla con 150 m de desnivel (2 235 curvas), 2,0 s; cargarla en la vista,
    3,0 s, y su versión de 5 m, 0,45 s; exportarla a GeoTIFF, 0,26 s, y 50 000 polilíneas con
    1,5 M de vértices a GeoPackage, 1,4 s; el hash de contenido de un MDT de 100 M celdas, 6,4 s
    en segundo plano. La interfaz nunca pasa más de 0,5 s sin refrescar el avance, salvo la
    triangulación de Blender avisada antes.
- **Procedencia: parámetros, entradas, operaciones y cifras** (spec 008). Geoblender anota en
  el proyecto de dónde sale cada resultado: de qué entradas, con qué parámetros (y de qué tipo),
  con qué operación y con qué versión del programa, y avisa de lo que deja de valer cuando algo
  cambia. La topografía (spec 006) ya registra así sus entradas, sus operaciones y sus
  resultados, y los sondeos (spec 005), también. Las órdenes están en **Proyecto ▸ Control**.
  - **Parámetros del proyecto…**: cada parámetro que mueve cifras, con su valor y su unidad
    (como las cifras, con el separador de miles: 500 000 t/año, también en los avisos), su
    tipo (MEDIDO, CALCULADO, ADOPTADO o HIPÓTESIS, con las insignias [MED], [CAL], [ADO] y
    [HIP], esta con un icono ámbar, también en el historial y en la procedencia; el rojo queda
    para los errores y los cambios), su origen (documento, norma, persona, operación o
    algoritmo), quién lo decidió y cuándo; se filtran por módulo, tipo y marca, y el
    seleccionado enseña su historial entero, que nunca se reescribe: una hipótesis que pasa a
    adoptada sigue constando como hipótesis en sus entradas anteriores. **Cambiar parámetro…**
    pide siempre el motivo y rechaza, diciendo la clave, el valor, la unidad y el rango, un
    valor fuera de rango, vacío, NaN o en una unidad que no se convierte; un valor en otra
    unidad de la misma magnitud se convierte (35 % en un parámetro en fracción se guarda 0,35;
    también t y kt, o m² y ha). Un valor por defecto de Geoblender queda «sin confirmar» hasta
    que una persona lo confirma o lo cambia, y las cifras que dependen de él lo dicen; si otra
    versión de Geoblender cambia la definición de un parámetro (su unidad, su rango o su valor
    por defecto), queda «revisar», sin tocar su valor.
  - **Un cálculo nunca cambia un parámetro**: si una operación calcula un valor distinto del que
    fijó una persona (un K de esponjamiento), lo guarda como cifra CALCULADO y avisa de la
    diferencia; adoptarlo lo decide una persona («Usar el valor calculado…»).
  - **Registro de entradas…**: cada fuente importada (uno o varios ficheros, o una capa), con su
    estado (vigente, cambiada, cambiada · se mantiene la copia, no localizable, sustituida o
    descartada), su tipo, la fecha de entrega y quién la entregó, los sistemas de referencia
    horizontal y vertical declarados al importarla, su hash de contenido y si se guarda su
    original. El hash de contenido no cambia si QGIS solo abre y guarda un GeoPackage o si se
    renumeran sus entidades, y cambia con cualquier coordenada, cota, píxel, atributo, fila o
    sistema de referencia declarado.
  - **Una entrada que cambió bloquea lo que depende de ella.** Al abrir el proyecto, antes de
    cada operación y con **Comprobar cambios en las entradas**, Geoblender compara cada fuente
    con lo registrado y, si su contenido cambió, lo dice con lo que depende de ella («La entrada
    «Lindero_v1» ha cambiado desde su registro (…). Dependen de ella: 3 datos, 5 operaciones y
    12 cifras») y no ejecuta nada que la use hasta que se decide: **Actualizar** (se reimporta
    como una entrada nueva, y lo que dependía de la anterior queda obsoleto), **Mantener la
    copia** (se sigue con lo importado y no se vuelve a avisar hasta otro cambio) o Cancelar.
    Al abrir y antes de operar se miran primero el tamaño y la fecha de sus ficheros: una fuente
    sustituida por otra del mismo tamaño y con la fecha conservada (copiada con robocopy o
    sacada de un zip) solo la ve Comprobar cambios en las entradas, que calcula siempre el hash.
    Una fuente que no se encuentra queda «no localizable» y se sigue con lo importado.
  - **Lo recibido no se pierde ni se toca.** Lo importado de cada entrada queda en el proyecto
    tal cual, también al actualizarla o descartarla (**Descartar entrada…**, con motivo, no
    borra nada); de las fuentes tabulares y de los documentos (CSV, XLSX, bases de RecMin, PDF)
    se guarda además una copia del original, con su huella, en `originals/` dentro del proyecto,
    hasta 200 MB por entrada (parámetro `core.original_copy_limit`). Volver a importar el mismo
    contenido con los mismos ajustes no duplica la entrada. Geoblender nunca escribe junto a
    una fuente (tampoco un `-wal`, un `-shm` o un `.ldb`), y rechaza, nombrándola, una
    exportación sobre una fuente, en su carpeta o en una carpeta de solo lectura.
  - **Carpetas de solo lectura** (las de los expedientes de clientes), en las preferencias de
    Geoblender y en la variable de IMGA `GEOBLENDER_READ_ONLY_DIRS`: un proyecto dentro de una
    se abre en solo lectura, sin cerrojo y sin migrarlo, y en ellas no se crea un proyecto, ni
    se saca o se publica una copia local, ni se exporta. Si no hay ninguna, Geoblender avisa;
    Ayuda ▸ Diagnóstico de la instalación las muestra.
  - **Lo obsoleto.** Cambiar el valor de un parámetro (no solo su tipo), actualizar o descartar
    una entrada, editar un dato fuera de Geoblender, que falte uno o actualizar a un Geoblender
    que cambia el algoritmo de una operación dejan obsoleto exactamente lo que depende del
    cambio, con su causa («Obsoleto: cambió Producción»); las operaciones acopladas (las que
    siempre van juntas) quedan obsoletas juntas. La barra de estado dice «! n obsoletos» y el
    control 7 del acceso rápido, «Refrescar · obsoletos (n)» (n cuenta los datos obsoletos, los
    cálculos obsoletos que solo dejan cifras, como un área, y lo que espera revisión a mano): al
    pulsarlos se ve la lista, con la causa, el módulo y Recalcular en cada resultado.
    **Recalcular lo obsoleto** lo repite en orden, como operaciones nuevas, con su avance en la
    barra de estado y Esc para cancelar (lo ya recalculado queda); nunca se recalcula nada
    solo. Si un recálculo da el mismo contenido,
    lo que dependía solo de él deja de estar obsoleto sin recalcularse. Lo que no se repite solo
    (una edición a mano) queda «revisar a mano» hasta que se rehace o se da por bueno con un
    motivo (**Dar por buena…**). Un equipo con un Geoblender anterior no recalcula lo calculado
    con un algoritmo más nuevo: «Calculado con gis.resample 1.1: actualice Geoblender».
  - **Ediciones fuera de Geoblender.** Una capa del proyecto editada en QGIS se detecta al
    abrir, antes de usarla y a petición, queda registrada como edición externa y deja obsoleto
    lo que depende de ella; si su módulo no la declara editable a mano, queda bloqueada hasta
    aceptar la edición con un motivo, recalcularla o reimportarla. Lo importado no se puede
    editar (QGIS no lo guarda) y, si aun así cambia, queda dañado y solo se reimporta. Un dato
    que falta (un fichero borrado, una capa eliminada) se marca y se ofrece recalcularlo o
    reimportarlo. Los restos de una operación interrumpida se apartan a `orphans/`, dentro del
    proyecto, sin borrar nada; las capas creadas desde QGIS en la base del proyecto se pueden
    registrar como entrada o ignorar, y nada se mueve.
  - **Al abrir un proyecto**, queda listo para trabajar igual de rápido que antes, y las
    comprobaciones (entradas, ediciones externas, lo que falta, operaciones interrumpidas,
    restos y versiones de los algoritmos y de los parámetros) siguen en segundo plano, con
    «Comprobando el proyecto… n %» en la barra de estado y un botón para cancelarlas; una orden
    que dependa de algo aún sin comprobar no se ejecuta y pide esperar a que termine. En solo
    lectura se ve lo detectado y no se escribe nada: se registra al abrirlo en escritura.
  - **De dónde sale una cifra** (Proyecto ▸ Control ▸ Procedencia y registro ▸ **Grafo de
    operaciones y procedencia…**): se busca una cifra o un dato por su nombre, su clave o su
    uid, y se ve la cadena entera hasta sus entradas, con cada operación (quién, cuándo, en qué
    equipo y con qué versión), sus parámetros (valor, unidad, tipo y «sin confirmar») y el
    estado de cada eslabón. Cada cifra lleva su unidad, su tipo y las marcas «depende de una
    hipótesis», «depende de un valor sin confirmar» y «obsoleta», y ninguna cifra de un cálculo
    se escribe en el nombre de un objeto, de una colección o de un fichero.
  - **Ctrl+Z** deshace la escena, no lo registrado en el proyecto, y lo dice en la barra de
    estado («Ctrl+Z no deshace la operación «…»: sigue en el proyecto»).
  - Las órdenes que dependen de una entrada cambiada salen con ⚠ (al ejecutarlas, se decide
    sobre la entrada), y las que tienen resultados obsoletos dicen la causa en su descripción,
    con «Recalcular lo obsoleto» resaltado. Los avisos de la barra de estado se ven en modo
    Geoblender y en modo Blender. Si no caben (una escala de la interfaz grande en una pantalla
    de 1920 px), primero desaparecen el encaje y el recorte y después se pliegan, de derecha a
    izquierda, el trabajo en segundo plano (sin su último mensaje y con una barra corta que
    solo dice el %) y los avisos («⚠ 1», «! 3», solo el % de la comprobación), con sus botones
    de cancelar a la vista.
  - Medido con Blender 5.2.1 en el PC de referencia, con un proyecto sintético de 100 entradas,
    300 parámetros, 10 000 operaciones y 20 000 datos: queda listo para trabajar en 0,1 s como
    mucho; mientras se comprueba, la interfaz responde en menos de 0,02 s, y buscar las
    ediciones externas y lo que falta tarda 0,77 s (2,8 s con el proyecto en `Z:`); comprobar
    100 entradas por tamaño y fecha, 0,03 s (0,19 s con las fuentes en `Z:`); saber qué deja
    obsoleto un cambio, 0,34 s; la procedencia de una cifra, 0,4 s; los avisos de la barra de
    estado están al día en menos de 0,7 s. El hash de contenido de un MDT de varios millones de celdas tarda 0,5 s, el de 100 000 polígonos 1,6 s y el de 500 000 filas 3,6 s; el de una rejilla
    de 100 M celdas, 4,6 s en segundo plano, y se cancela al instante. El de una capa de 2 M
    polígonos (0,9 GB) tarda 37 s en segundo plano, y el de un GeoPackage de 1 GB en `Z:`,
    48 s, con su avance también mientras cuenta las entidades y mientras cierra el hash; se
    cancela en cualquier momento en menos de 0,5 s.
- **Trabajos en segundo plano y motor de cálculo** (spec 004). Los cálculos largos se
  ejecutan aparte, sin congelar Blender: mientras avanzan se puede girar la vista, abrir menús
  y seguir trabajando. Todavía ningún cálculo minero los usa (llegarán con GemPy, la
  estimación y la programación lineal); para probarlos, **Herramientas ▸ Trabajos ▸
  Autodiagnóstico ▸** lanza una suma de prueba de unos 10 s o un producto de matrices con el
  motor de cálculo (o el intérprete externo) o con el numpy de Blender.
  - **En la barra de estado**, en modo Geoblender y también en modo Blender: cuántos trabajos
    hay en marcha, el nombre y el % del más antiguo (se actualiza cada cuarto de segundo) y su
    último mensaje, con un botón para ver la lista y otro para cancelarlo. Al acabar, durante
    10 s, su nombre, cómo terminó («Terminado», «Fallido», «Cancelado», «Tiempo agotado» o
    «Interrumpido») y su duración en s; si no terminó bien, el motivo en español, nunca una
    traza de Python.
  - **Trabajos en segundo plano** (Herramientas ▸ Trabajos, o el botón de la barra de estado):
    la lista de los trabajos de la sesión y de los que quedaron en su carpeta, cada uno con su
    estado, avance, duración, el intérprete que lo ejecutó (Python, numpy y su BLAS) y su
    último mensaje, y los botones Cancelar, Registro (abre su `job.log`) y Descartar; arriba,
    lo que ocupa la carpeta de los trabajos y el estado del motor de cálculo.
  - **Cancelar** detiene un trabajo en menos de 1 s (se exige como mucho 2 s); uno que no
    atiende la petición se termina a la fuerza al acabar su plazo de gracia (5 s) y consta
    «cancelado (forzado)». Cada trabajo tiene un tiempo máximo (una hora si su tipo no fija
    otro). Como mucho van 2 trabajos a la vez en proceso aparte (de 1 a 4, en las
    preferencias) y uno corto dentro de Blender; los demás esperan «En cola», por orden de
    llegada.
  - **Un cálculo nunca toca el proyecto**: no recibe su ruta, trabaja en su propia carpeta y
    devuelve ficheros que se comprueban con su huella (sha256) antes de darlo por
    «Terminado». Si falla, se cuelga o se pasa de tiempo, Blender sigue como estaba. Las
    carpetas de los trabajos van en la caché del proyecto (en el disco del equipo si el
    proyecto está en la red o en solo lectura, y en los datos de Geoblender del equipo si no hay
    proyecto abierto) y las de los terminados se borran a los 7 días
    al abrir el proyecto (se cambia en las preferencias) o con **Limpiar trabajos
    terminados…** (con «Borrar» y «Cancelar» en el idioma de Geoblender), que dice los MB
    liberados; nunca las de un trabajo en cola o en curso.
  - **Cerrar Blender o desactivar Geoblender** con trabajos en marcha los detiene sin dejar
    ningún `python.exe` (medido: 0,2 s; se exige como mucho 3 s); al volver, la lista los
    muestra «Interrumpido». 100 trabajos seguidos (bien, fallidos, cancelados y agotados) no
    dejan ningún proceso ni hacen crecer más de 2 MB la memoria del proceso que los lanza.
  - **Motor de cálculo** (Herramientas ▸ Trabajos ▸ Motor de cálculo…): un numpy aparte
    (2.5.3, de PyPI, con OpenBLAS) para los cálculos pesados, que multiplica dos matrices de
    2000 × 2000 en **0,04 s, frente a unos 25 s con el numpy de Blender**. **Solo se instala
    si se acepta**, en un diálogo que dice de dónde (el almacén de ruedas de IMGA o PyPI), qué
    paquetes, con qué versión y licencia, cuánto ocupa (12,6 MB de descarga y 53,9 MB en
    disco) y en qué carpeta, con «Instalar» y «Cancelar» en el idioma de Geoblender;
    habilitar Geoblender no lo crea. Desde un almacén de ruedas local se instala y se verifica
    en unos 6 s, sin internet; desde PyPI necesita «Permitir acceso en línea» de Blender y, si
    está desactivado, no se conecta y explica las dos salidas. Cada paquete se comprueba con su
    huella, y una instalación cortada o cancelada no deja nada. La verificación comprueba las
    versiones, que numpy sale del motor y no de Blender y que usa la BLAS optimizada, y mide el
    producto: «Listo · numpy 2.5.3 · BLAS scipy-openblas · 2000 × 2000 en 0,040 s». Desde la
    misma ventana se verifica, se repara o se quita (con «Quitar» y «Cancelar»); con otra
    versión de Geoblender se ofrece actualizarlo, y el anterior se borra al terminar si
    ningún trabajo lo está usando; si
    alguno lo usa (también desde otra sesión de Blender), se borra después, cuando ya no se
    usa, al terminar el siguiente cálculo con el motor o al abrir Geoblender. Si un
    cálculo lo necesita y falta, se ofrece instalarlo con el mismo diálogo; si el que hay es de
    otra versión de Geoblender, el cálculo dice cuál está instalado y cuál hace falta («El
    motor de cálculo instalado (…) no es el que necesita esta versión de Geoblender (…):
    actualícelo.») y se ofrece actualizarlo. Su estado sale
    también en Ayuda ▸ Diagnóstico de la instalación, con el intérprete externo si hay uno.
  - **Intérprete externo, para desarrollo** (Herramientas ▸ Trabajos): un Python 3.13 con numpy
    (por ejemplo, el de un entorno de GemPy) en lugar del motor, para probar versiones nuevas de
    las librerías sin reinstalarlo. Se comprueba antes de guardarlo y, si no sirve, se rechaza
    diciendo por qué («es Python 3.14.2, no 3.13»); la lista y el registro de cada trabajo
    dicen cuándo se usó. Autodiagnóstico ▸ Producto de matrices con el motor de cálculo lo
    prueba con su numpy.
  - Lanzar un trabajo devuelve el control en 0,014 s y su primer aviso llega a los 0,15 s
    (también con el motor de cálculo); con 4 trabajos en curso que informan 100 veces por
    segundo, seguirlos cuesta a Blender unos 0,5 ms (2,2 ms como mucho) cada cuarto de segundo,
    y un avance llega a la barra de estado en menos de 0,25 s (medido con Blender 5.2.1).
- **Interfaz de Geoblender** (spec 003). Un conmutador **[GB|B]** al principio de la barra
  superior (o **Ctrl+F10**) pasa cada ventana de la interfaz de Blender a la de Geoblender y
  vuelve, sin recargar el fichero ni tocar las preferencias de Blender. En modo Geoblender, la
  barra tiene Disposición ▾, los menús de Blender plegados (≡), los **11 menús del trabajo**
  en su orden (de Proyecto a Planos, cada uno con su «Paso n de 11»), Herramientas, Ayuda y
  el acceso rápido del proyecto; en modo Blender, la barra de Blender entera con un menú
  «Geoblender ▾» delante. Están **todos los comandos del producto** (unos 390), también los que
  aún no existen: salen en gris y dicen «Disponible en …» (la spec o la entrada del roadmap que
  los traerá); si se pulsan, lo dicen y no hacen nada. La búsqueda de Blender (**F3**) los
  encuentra en los dos modos, también «Conmutar Geoblender ⇄ Blender». Si la ventana es
  estrecha, los títulos pasan a iconos, solo los que no caben: en una pantalla de 1920 px
  se leen todos con la escala de Windows al 100 % y los 11 del trabajo con la del 125 %
  (Herramientas y Ayuda, en icono). Desactivar Geoblender deja Blender como estaba.
  - **Acceso rápido de cada Vista 3D** (24 controles que se pliegan si no caben), **vistas
    mineras** (planta, secciones N-S y E-O, isométricas; menú circular Mayús+Alt+V),
    **encuadrar la ventana de trabajo**, **vistas guardadas** (Ctrl+Mayús+F5…F8 y
    Ctrl+F5…F8) y el recorte **«Banda de la vista»**: oculta lo que queda a más de ±5 m del
    plano que pasa por el cursor 3D (Alt+0 lo quita).
  - **Disposiciones** (Sección y planta, Datos, Diseño y perfil, Fases), el **menú del tipo
    del objeto activo** en la fila 1, en el clic derecho y con Mayús+Alt+B, y la **barra de
    estado minera** con el proyecto, su EPSG y las coordenadas reales del cursor 3D.
  - **Línea de comandos (F10)**: encuentra cualquier comando por su nombre en español o en
    inglés, sus alias (también los de Datamine), los términos de RecMin o su entrada («R-38»)
    y lo ejecuta en la vista. La lista dice dónde está cada uno, por qué coincidió si no es
    por su nombre («Nueva polilínea — ns») y, si aún no existe, «Disponible en …»; sin
    escribir nada, enseña los comandos más usados.
  - **Idioma**: español por defecto, sea cual sea el de Blender; Ayuda ▸ Idioma de Geoblender
    ▸ English lo cambia sin reiniciar (las descripciones de las preferencias, al reiniciar).
  - **Ayuda**: hoja de atajos, alias y glosario (con versión imprimible), diagnóstico de la
    instalación, «Acerca de» y Reparar la interfaz. **49 atajos**, ninguno de los que usa
    Blender en la Vista 3D, y **58 iconos propios** (CC0) con su icono de Blender de reserva.
  - **Plantilla de aplicación y lanzador**: `tools/install_app_template.py` instala la
    plantilla «Geoblender» y deja `Geoblender.cmd` en el escritorio, que abre Blender en modo
    Geoblender sobre una escena vacía en metros, con su imagen de bienvenida y sin cambiar la
    configuración del Blender normal. Con un fichero (`Geoblender.cmd fichero.blend`), lo
    abre tal como se guardó, en su espacio de trabajo.
  - La barra superior cuesta 0,03 ms por dibujo, el registro de la interfaz 18 ms y un cambio
    de idioma unos 10 ms (medido con Blender 5.2.1). Redibujar la ventana entera cuesta unos
    0,6 ms más en modo Geoblender que en modo Blender (a 1920 × 1080). Para no pasar de ahí,
    el espacio «Geoblender» se abre con la barra lateral de la Vista 3D cerrada: la pestaña
    «Proyecto» sale con **N**.

- **Proyectos de Geoblender** (spec 002). Un proyecto es una carpeta `<Nombre>.gbproj` que
  se copia, se archiva y se publica entera: su base de datos (`project.gpkg`, un GeoPackage
  que QGIS abre directamente) es la fuente de verdad, y los ficheros de Blender son vistas
  que se guardan en `scenes/` con rutas relativas, sin los datos de la interfaz de Blender
  y con la salida de render en la carpeta de la vista (también con Ctrl+S): no llevan
  ninguna ruta del equipo ni el nombre de usuario. Al abrir una, Blender conserva su
  interfaz, muestra la primera escena y avisa «Library file, loading empty scene»: los
  datos se cargan igual. En la pestaña **«Proyecto»** de la Vista 3D (tecla N) se ven
  siempre el nombre, el modo (escritura, red, copia local o solo
  lectura, con su motivo), los sistemas de referencia, el origen local, la ventana de
  trabajo y el paso de rejilla, con los botones del proyecto.
  - **Nuevo proyecto…**: nombre, carpeta, sistema de referencia horizontal (por defecto
    ETRS89 / UTM zona 30N, EPSG:25830) y vertical (por defecto altitudes de Alicante,
    EPSG:5782, o una referencia local con su descripción), ventana de trabajo (coordenadas
    con coma o punto decimal), paso de rejilla (de 0,5 a 5 m) y Z0. Una ventana fuera del
    ámbito de su sistema de referencia, pero a 3° de longitud o menos de su huso UTM (como
    Tours en EPSG:25830, al este del meridiano 0°), se
    admite con un aviso de cuánto se sale del huso y de la deformación de escala (en
    Tours, +577 ppm: 0,58 m por km). Se rechaza con el campo y el valor una ventana con X
    e Y intercambiadas, más allá de ese huso extendido o vacía, un nombre que Windows no
    admite y una carpeta tan larga que Blender no podría usar las rutas del
    proyecto (más de 259 caracteres: se dice la ruta y el límite); nunca queda una carpeta a
    medias. El sistema de referencia nunca se supone: el diálogo lo propone y, si falta, no
    se crea el proyecto. Los sistemas de referencia salen de
    un catálogo propio de 25 (EPSG, de IOGP) que no depende del PROJ del equipo.
  - **Origen local (GeoOrigin)** en metros enteros, múltiplo de 100 m cerca del centro de la
    ventana: Blender trabaja en coordenadas locales y las reales vuelven con un error
    máximo de 0,244 mm a 8 km del origen (medido con un millón de puntos; el límite es
    0,5 mm). Si la ventana se aleja más de 8 km del origen, se avisa con las esquinas y el
    error estimado.
    **Ventana de trabajo…** cambia la ventana, el paso y el origen con un motivo
    obligatorio (y el mismo aviso del huso extendido): no toca ninguna coordenada guardada
    y marca las vistas como desfasadas; deshacer (Ctrl+Z) no deshace el cambio y las deja
    desfasadas.
  - **Abrir proyecto…**, **Abrir reciente** (los 10 últimos de cada equipo, guardados en el
    equipo y no en el proyecto), **Guardar** y **Cerrar proyecto**. Al abrir se comprueba que
    la cabecera y la base de datos coinciden en identidad, sistema de referencia y origen; si
    no, no se abre y se muestran los dos valores. Una anotación hecha a mano en la cabecera
    (`manifest.json`) con una clave que no es de su formato no impide abrirlo: se avisa de
    ella y se conserva cada vez que Geoblender reescribe la cabecera, salvo si lleva una ruta
    absoluta, que se descarta (el aviso lo dice). Un fichero de Blender con otra
    georreferencia avisa y no se usa.
  - **Un solo escritor.** Quien abre un proyecto que otra persona tiene abierto lo ve en
    solo lectura con su equipo, usuario y hora, y en solo lectura no se escribe nada en la
    carpeta del proyecto. Un cerrojo que lleva más de 30 min sin renovarse (se cambia en las
    preferencias) se puede forzar desde **Cerrojo del proyecto…**, siempre con confirmación;
    quien lo perdió pasa a solo lectura con aviso en su siguiente comprobación (cada 5 min).
    Si una escritura falla por el disco o la red, el proyecto pasa a solo lectura con el
    motivo y suelta su cerrojo (o lo suelta al cerrar, si en ese momento no había red), así
    que otro equipo puede abrirlo en escritura sin esperar a que caduque. Si al cambiar la
    ventana de trabajo no se puede escribir la cabecera, manda la base de datos: el origen
    nuevo queda guardado y la cabecera se regenera al volver a abrir el proyecto.
  - **En la red (`Z:`)** se trabaja directamente, con la caché en el disco local del equipo.
    Para cálculos pesados, **Trabajar en copia local…** reserva el original y lo copia al
    disco local comprobando que la copia es idéntica, y **Publicar en la red…** sustituye el
    original por la copia y conserva el anterior como `<Nombre>.gbproj.anterior`. Si alguien
    forzó la reserva o QGIS tiene abierto el original, no se publica a medias: el original y
    la copia quedan como estaban, se explica qué hacer y se puede reintentar. Las copias
    muestran su progreso y se cancelan con Esc.
  - **QGIS.** El GeoPackage del proyecto pasa la validación de GDAL y QGIS 4.2 lo abre sin
    avisos; las tablas internas de Geoblender se ven, pero la base de datos rechaza
    cualquier cambio en ellas. Si QGIS deja la base en modo WAL (lo hace al editar un
    GeoPackage en disco local), Geoblender la devuelve al diario clásico al abrirla, sin
    perder datos y con aviso; si QGIS la tiene abierta, el proyecto se abre en solo lectura
    pidiendo que se cierre QGIS.
  - **Versiones del formato.** Un proyecto de una versión anterior se migra, si se acepta,
    con una copia previa completa junto al original; uno de una versión más moderna de
    Geoblender se abre en solo lectura indicando qué versión hace falta.
  - **Rendimiento** medido en el PC de referencia: crear, abrir o cerrar un proyecto tarda
    menos de 0,02 s en disco local y menos de 0,06 s en `Z:`; la copia local, la publicación
    y la copia previa de un proyecto de 1 GiB, entre 14 y 21 s, con el progreso al día y
    cancelables en menos de 0,1 s.
- Geoblender 0.1.0 instalable, todavía sin funciones, y la comprobación completa del
  repositorio (spec 001). La extensión se instala desde *Preferencias › Extensiones › Instalar
  desde disco* con el zip que genera `tools/build.py`, y se habilita y se desinstala sin dejar
  rastro en Blender. `tools/check.py` dice si el código está en verde: ejecuta todas las
  pruebas, también dentro de Blender, y comprueba por máquina las reglas de la constitución
  (capas, librerías, licencias, origen local en enteros, nombres y codificación de los ficheros).
  No da por buena una prueba que no llega a ejecutarse (un fichero que no se carga, una omisión
  sin un recurso que la justifique, un fallo marcado como esperado), ni una extensión que deja
  rastro en Blender al deshabilitarse, ni una comprobación que escribe en el repositorio.
- Herramientas de desarrollo (spec 001):
  - instalación de la versión del repositorio en un perfil de Blender aislado
    (`tools/dev_install.py`);
  - empaquetado del zip con prueba de instalación y desinstalación (`tools/build.py`);
  - descarga de las dependencias fijadas con su hash (`tools/fetch_wheels.py`);
  - comparaciones con casos privados, que se leen a petición y en solo lectura
    (`tools/bench_banks.py`).
- Licencia GPL-3.0-or-later (`LICENSE`) para el código y CC0-1.0 para los activos propios.
- Instrucciones para agentes de IA: `AGENTS.md` en la raíz y en `geoblender/`, con un
  `CLAUDE.md` junto a cada uno que los importa.
- `.editorconfig` y `.gitattributes`: UTF-8 sin BOM y finales LF.
- Comprobación de la documentación del proyecto, `tools/check_docs.py`, y la opción
  `--documentacion` de `tools/check.py` (spec 007).
- Publicación, `tools/publish.py` (spec 007): sube el código a GitHub sin forzar y deja el
  NAS igual que la carpeta del proyecto, solo si los dos repositorios están limpios y las
  dos comprobaciones en verde. El espejo nunca borra ni pisa lo que alguien haya dejado en
  el NAS: si algo cambió allí desde el último espejo, se para, lo lista y explica cómo
  traerlo al PC. Opciones `--solo-espejo` y `--rehacer-estado`.
- Herramientas del motor de cálculo (spec 004), con el Python de Blender:
  - `tools/lock_runtime.py` completa el lock del motor, `geoblender/jobs/runtime_lock.toml`:
    para la versión fijada de cada paquete, su rueda con su huella y su tamaño (los que publica
    PyPI), su licencia (la que declara la rueda) y lo que ocupa instalada;
  - `tools/fetch_runtime_wheels.py` llena el almacén de ruedas del motor (local o del NAS,
    `GEOBLENDER_WHEELHOUSE`) y solo deja las ruedas cuya huella es la del lock;
  - `tools/make_runtime.py` crea el motor de cálculo de pruebas en `.deps/runtime/`, desde el
    almacén o desde PyPI, con el mismo código que la instalación del producto.

  Con ese motor, `tools/check.py` ejecuta otra vez las pruebas unitarias de los paquetes de
  dominio con su numpy (paso «motor», a la vez que las pruebas de Blender); sin él, termina
  «VERDE CON OMISIONES» y dice cómo crearlo. `tools/check.py --rendimiento` mide además los
  trabajos en segundo plano: `tests/rendimiento/test_jobs_rendimiento.py` (lanzamiento, primer
  aviso, producto 2000 × 2000, instalación del motor, longitud de sus rutas y 100 trabajos
  seguidos) y, dentro de Blender, `tests/rendimiento/blender/perf_jobs_monitor.py` (el
  seguimiento en la barra de estado).
- `tools/check.py --rendimiento` mide también la procedencia con el volumen de un proyecto
  grande (spec 008): `tests/rendimiento/core/test_provenance_perf.py` (registrar una operación,
  lo obsoleto, la procedencia de una cifra, comprobar las entradas y los datos al abrir y el
  hash de contenido, también de las fuentes grandes) y, dentro de Blender,
  `tests/rendimiento/blender/perf_provenance_ui.py` (los avisos de la barra de estado, los
  paneles de parámetros y de entradas, y la interfaz mientras se comprueba el proyecto). Con
  `GEOBLENDER_NET_TEST_DIR`, algunas se miden también en esa carpeta de la red.
- `tools/check.py --rendimiento` mide también la topografía (spec 006) con datos generados del
  proyecto grande: `tests/rendimiento/gis/test_perf_gis.py` y `test_perf_gis_hash.py`
  (importar un MDT, la rejilla del proyecto, también desde ED50, el triangulador propio, las
  curvas, las exportaciones, la memoria y el hash de un MDT de 100 M celdas) y, dentro de
  Blender, `tests/rendimiento/blender/perf_gis.py` (el TIN de 300 000 puntos, importar un
  levantamiento y un MDT, cargar en la vista y la interfaz sin pararse). `tools/check.py
  --banco` compara, con `GEOBLENDER_BANK_A_DIR`, la rejilla exacta con la de un caso privado sobre su
  MDT, en solo lectura (`tests/banco/a/test_gis_grid_area.py`).
- `tools/check.py --rendimiento` mide también los sondeos (spec 005) con una campaña generada de
  2 000 sondeos: `tests/rendimiento/test_dh_perf.py` (importarla desde CSV de principio a fin,
  validarla y sus trazas), `tests/rendimiento/test_dh_mdb_perf.py` (importarla desde una base de
  RecMin y cancelar, con el motor de Access) y `tests/rendimiento/dh/test_perf_dh_hash.py` (el
  hash de una base de RecMin de 100 MB, también con la copia y el trabajo en la red).
  `tools/check.py --banco` compara, con `GEOBLENDER_RECMIN_BANK_DIR`, la importación de una base
  real de RecMin con una lectura directa con el motor de Access de 64 bits (los recuentos por
  tabla, la suma de cada elemento, el hash de contenido y la carpeta intacta), en solo lectura y
  sobre una copia (`tests/banco/recmin/`).
- `tools/check.py --rendimiento` mide también las versiones (spec 009):
  `tests/rendimiento/core/test_versions_perf.py` (cambiar de estado con la lista de ficheros y
  sus huellas, congelar 1 GB con su avance y Esc, comprobar 200 revisiones congeladas y lo que
  crece el proyecto con 1 000 y 2 000 elementos) y, con `GEOBLENDER_NET_TEST_DIR`, en la red:
  cambiar de estado, comprobar las 200 revisiones y congelar 5 GB (unos 10 min y 10 GB en la red,
  que se borran), con las esperas de la red medidas aparte de lo que hace Geoblender en cada
  llamada (`tests/support/netwaits.py`). Con la red, sus pruebas de Python tardan unos 37 min:
  cada orden de `--rendimiento` y de `--banco` tiene ahora 2 h para terminar (las demás, 30 min
  como antes); antes se paraba a los 30 min sin dar ninguna medida.

### Cambiado

- **Una cantera de la spec 014 da sus líneas de rotura** (spec 028, RF-028-16 y 17; la cantera no cambia ni sus cifras). La cantera no guarda la rejilla de cotas de berma que usan las roturas: «Curvas y líneas de rotura del diseño…» la calcula **al vuelo** con el escalonado que registró su operación (el perfil de banco de cada sector de su lado y su ancla, también «al fondo de cada muro»), sin guardarla, y cada cabeza y cada pie salen a la cota real de su berma. En una cantera de prueba con anclas a 158,3 y 202,9 m, la rejilla calculada es bit a bit la que midió la cantera y ninguna rotura se aparta de su cota. Un cambio de perfil o de la superficie de partida deja las roturas obsoletas. Una superficie importada, sin escalonado, sigue sin dar cabeza ni pie.
- **Los menús de Topografía y de Diseño** (spec 028; sin cambio de órdenes existentes). Topografía ▸ Perfiles gana **Abrir perfil…** y **Área entre dos superficies del perfil…**, y sus cuatro órdenes dejan de salir como «disponibles más adelante»; Topografía ▸ Exportar ofrece **Curvas y líneas de rotura del diseño…** tras «Capas a GeoPackage…», y Diseño gana un último grupo, **Exportar**, con la misma orden (una sola orden con tres accesos). En el alzado del perfil, `V`, `A`, Re Pág y Av Pág (sin modificadores) y Mayús+rueda o Ctrl+rueda (solo con el ratón sobre el alzado) son de Geoblender; fuera de él y con otros modificadores, pasan a Blender.
- **Lo que la verificación de la spec 028 cambió en sus propias líneas** (casos inventados, nunca publicados; no cambia ninguna cota ni ningún tipo, banco o altura). (1) **Las cabezas y los pies de la rejilla de bermas se alisan:** trazados por celdas seguían la escalera de las celdas en los tramos oblicuos y curvos y salían un 5 a 7 % más largos que la línea real; ahora cada uno se alisa a lo largo de sí mismo (una media móvil de 4 celdas), sin apartar ningún vértice más de media diagonal de celda. En una berma de borde recto a 30° la longitud pasa de **1,072–1,074** veces la analítica a **1,003–1,004**, y en una circular de 40 m de radio, de **1,054–1,057** a **1,002–1,003**; un fondo de 3 × 3 celdas sale con las esquinas redondeadas (**10,83 → 9,23 m** de contorno). Un borde a lo largo de las celdas no cambia. Los umbrales de los filtros no se tocaron. (2) **Los bordes de excavación y de relleno se cierran:** donde el desmonte toca el terraplén sin terreno en medio, el tramo de paso no se dibujaba (se contaba como descartado) y cada borde quedaba abierto; ahora sale en los dos, con los mismos vértices: en una explanada de prueba mitad en desmonte y mitad en terraplén, un anillo cerrado de **78,83 m** por zona, con **19,0 m** en común, a 0,30 m de la línea en que el diseño corta el terreno.
- **«Rampa…» de la corta por bancos tiene un tercer tipo, «Por guía»** (spec 032, con el DIFF-018q a la spec 018, su 0.15): la rampa por guía de la spec 032. La espiral y el zig-zag no cambian: las mismas reglas, los mismos valores y las mismas cifras.
- **Una corta lee siempre la lista de sus rampas** (spec 032, decisión de su H2 a RF-032-02; cambia la corta de la spec 018, no sus cifras). La corta escribe al crearse la fila de sus rampas en la versión, **sin valor** si no tiene ninguna, y su cálculo la lee siempre: añadir la primera rampa (por guía, en espiral o en zig-zag) a una corta creada sin rampas la deja **obsoleta** con esa causa, y «Recalcular lo obsoleto» la rehace con ella. Antes no la dejaba obsoleta y el recálculo no la rehacía. **En un proyecto anterior**, una corta calculada sin rampas no queda obsoleta al añadirle la primera hasta que se recalcule por otra causa: recalcúlela una vez.
- **El frente de un avance admite rampas por guía, y «Traer las pistas al avance siguiente…» las ofrece** (spec 032, con el DIFF-022j a la spec 022, su 0.6). El plan de avances gana un valor por frente y periodo con las rampas de cada avance (que el cálculo lee siempre) y la capa `res_arl_<plan>_<vNN>`, solo si hay rampas. Un plan sin rampas da los mismos avances, MDT y cifras que antes. **En unos avances creados antes de este cambio**, añadir la primera rampa a un avance no los deja obsoletos hasta otro recálculo: recalcúlelos una vez. Con una rampa, lo alcanzado del avance cuenta su desmonte de más (el frente no se recalibra) y, si lo saca de la tolerancia de calibración, sale un aviso nuevo.
- **La tabla de las rampas de una corta y su capa de QGIS ganan lo de la rampa por guía** (spec 032; sin tabla nueva ni cambio del esquema del proyecto). La tabla de rampas por estaciones gana tres columnas al final (los semianchos de cada lado, `left_m` y `right_m`, y el tramo con nombre, `stretch`), vacías en las rampas en espiral y en zig-zag; las tablas escritas antes se leen igual. La capa `des_pit_<vNN>` gana tres tipos de línea (la banda, la revuelta y el rellano) y su estilo pasa de 12 a 21 reglas; las líneas de antes no cambian.
- **El aviso de añadir una rampa por guía dice si la corta o los avances quedaron obsoletos de verdad** (spec 032, RF-032-02; sin cambio de cálculos). En un proyecto anterior, una corta o unos avances calculados antes de leer sus rampas no quedan obsoletos al añadirles una, y el aviso prometía «Recalcular lo obsoleto», que responde «No hay nada que recalcular». Ahora el aviso mira el estado real: si siguen al día dice que no llevan la rampa y que «Recalcular lo obsoleto» no los rehace; si aún no están calculados, que la llevarán al calcularlos; si quedan obsoletos, lo de siempre.
- **La revuelta en bombilla del caso de prueba de una cara plana cambia con la revuelta excavada detrás de la cara** (spec 032, 0.7; caso inventado, nunca publicado). Su vértice de la guía queda a 5,27 m del eje apoyado, del lado de la roca: fuera de la banda apoyada. Con la regla de la 0.7, la revuelta cuyo vértice queda fuera de la banda del lado de la roca se excava detrás de la cara y su eje va por la guía, así que el eje entero de ese caso va por la guía: el giro pasa de **173,38° a 173,56°**, la tangente de 69,30 m a **71,22 m** y el eje de 290,56 m a **286,56 m**. Sigue siendo una bombilla igual a la construcción a mano sobre sus tramos a 10⁻⁹ m y la rasante llega a la cota tope; los cinco casos de referencia de la spec 032 no cambian.
- **La sección del CSV del plan de avances se titula «Resumen por etapa»** (sin cambio de cálculos, de valores por defecto ni de umbrales). Además, `tools/check.py` tiene un paso «clientes» que comprueba que en el código no entran datos de terceros.
- **Habilitar Geoblender vuelve a tardar menos de 0,57 s de mediana** (spec 031, tarea T52; RNF-001-03; sin cambio de comportamiento ni de cifras; el presupuesto no se toca). En el PC de referencia, diez pasadas intercaladas de la prueba: **0,549 s** (0,539 a 0,579) frente a 0,612 s antes (0,594 a 0,624) y 0,582 s en la 022 publicada. **El margen es corto:** de 25 pasadas con el código nuevo, 6 quedaron por encima de 0,57 s (la peor, 0,579 s). Se deja para el primer uso lo que no hace falta para activar la extensión: el plan de avances y el del balance, el cálculo de la cubicación, el almacén y la validación de los sondeos y el recorrido de la procedencia. **El primer uso tarda un poco más:** con el programa ya compilado, abrir el primer proyecto y abrir «Balance de tierras…» por primera vez suman unos 0,02 a 0,03 s cada uno; justo tras instalar, cuando además se compila, entre 0,08 y 0,17 s en el primer proyecto o el primer diálogo de la sesión. Samuel lo dio por bueno el 30/11/2026 con ese margen anotado; ganar margen queda para más adelante.
- **La documentación de las escombreras y el balance de tierras queda al día** (spec 031, tarea T34; sin cambio de comportamiento ni de cifras). Se anotan en las fichas de `des` y de `res`, en el formato del proyecto (las familias `dcc`, `dfn`, `dst`, `dsr` y `bal`, la estructura `res_balplan*` y los parámetros de un destino y del balance), en la barra superior, en los paneles contextuales, en el glosario (Destino del estéril, Capacidad de un destino, Estado de un destino, K máximo admisible y Capacidad cerrada sin usar), en la lista de trampas (el relleno que cierra una vaguada crea la charca aguas arriba, la envolvente única, el cierre que adopta una persona, la declaración de la versión al editar el plan del balance, el plan que ensucia a los demás, la tabla fuera de una operación, la primera orden de la sesión y el techo de habilitar) y en la guía `docs/usuario/escombreras-y-balance.md`. **Coste de `check.py`:** al documentarlo (tarea T34), el «verde» con la 031 salía en ≈ 127 a 130 s con `PYTHON_CPU_COUNT=6`, sin diferencia medible con el de antes (3 pasadas seguidas en reposo, T33), frente al ≈ +12 s que el plan daba por techo; durante las correcciones posteriores salió entre ≈ 123 y 161 s, con la carga del equipo variable y sin comparación A/B. Las pruebas de escala están en el paso «hito» y en `--rendimiento`. **Habilitar Geoblender** había quedado entonces en ≈ 0,61 a 0,62 s, por encima del techo de 0,57 s de RNF-001-03 (que solo mide `--rendimiento`); la tarea T52 lo devolvió por debajo en la mediana (la entrada anterior).

- **«Comprobar fases…» se puede usar con el proyecto en solo lectura y con una versión que ya no se edita, y «Exportar el plan…» avisa con su causa de que el plan está obsoleto** (spec 022, tarea T56; RF-022-27 y RF-022-28; decisiones B-3 y N-1 de la verificación única, DIFF-022f y DIFF-022i; UI-09, UI-13, UI-25; no cambia ninguna cifra minera). (1) Las tres órdenes que solo leen o exportan —**«Comprobar fases…», «Vértices replanteables de las fases…» y «Exportar el plan…»**— salen **activas también con el proyecto en solo lectura y con la versión activa no editable** (como las exportaciones de la cubicación); «Comprobar fases…» no escribe nunca, así que da sus hallazgos sin tocar el proyecto ni la capa; como no puede reparar, su ventana de resultado solo ofrece «Cerrar la comprobación» y, si había algo que reparar, dice por qué no abre «Reparar fases…» (esa sí escribe una partición). Las órdenes que escriben («Definir fases…», «Reparar fases…», «Plan de avances…», «Avances por periodo…», «Cubicar por fase y banco» y «Volver a pedir las toneladas…») siguen desactivadas con su motivo. (2) **Con el plan obsoleto** (cambió una producción, un K, una densidad…), «Exportar el plan…» **lo dice antes de escribir** —en el selector de ficheros, como aviso de la orden y en el último informe de la barra de estado: «El plan «Plan pl01» está obsoleto: cambió …; el CSV lleva las cifras vigentes de la última vez que se calcularon»— y **exporta igualmente**; el CSV lleva en su cabecera la fila «Estado del plan; Obsoleto; <causa>» (con el plan al día no hay tal fila ni aviso, y ninguna columna de las secciones cambia: ya decían «obsoleta» en sus marcas). Sale con nombres legibles, en español y en inglés, y sin claves internas.
- **La comprobación de cada tarea cuesta unos 34 s más con las fases y los avances** (spec 022): de unos 109 s a unos 143 s con `PYTHON_CPU_COUNT=6`, con 1.068 pruebas más (el plan prometió +10 s). Medido en un A/B de tres pares alternados; es un techo medido y propuesto a Samuel, como el de la 018. Las pruebas pesadas con un proyecto de varios millones de celdas son solo del paso `--rendimiento` y del «hito».
- **Las clases pesadas de las fases y los avances pasan al paso «hito» y la comprobación de cada tarea baja de ≈ +34 s a ≈ +20 s sobre la base anterior a la 022** (spec 022, tarea T63; RNF-022-07; decisión B-2 de la verificación única, DIFF-022g, errata del plan §7.4; no cambia ninguna cifra ni ninguna prueba: solo cuándo corren). Las clases con proyecto (o con rejillas de 400.000 celdas) de nueve ficheros de `tests/unit/reserves` —`test_advance_reproduce`, `test_advance_create`, `test_advance_export`, `test_advance_tonnage_op`, `test_advance_steps`, `test_advance_prepare` y `test_advance_card` (enteros, salvo lo que no necesita proyecto: `PureTest`, `FindingTest`, `PureRenderTest` y `MessagesTest`, que se quedan en su `test_X.py`), y `test_phases_check` y `test_phases_topology` (solo `FalseGapsTest` y la batería aleatoria, las fronteras irregulares y las 20 fases sobre 40 ha)— son ahora `milestone_*.py`: `tools/check.py` no las descubre y las ejecuta el paso «hito» de `--completo` (la publicación lo pide siempre). Se conservan las 184 pruebas (9.269 unitarias del «verde» y 1.420 de hito antes; 9.089 y 1.604 después, con las 4 del guardián nuevo) y la cita de cada requisito; un guardián nuevo (`MovedToMilestoneTest`) falla si una clase movida vuelve al «verde», si deja de descubrirla el paso «hito» o si pierde la cita de un requisito. **Medido** (A/B de tres pares alternados con `PYTHON_CPU_COUNT=6`, sobre el árbol anterior a la 022): +24,0, +12,4 y +19,6 s (de 105–120 s a 125–144 s), mediana **+19,6 s**; el árbol anterior a esta tarea costaba ≈ +34 s. **No se alcanza el ≈ +15 s** declarado en el plan: queda ≈ 5 s por encima; el siguiente corte, si Samuel lo quiere, son `test_plan_names` (10 s), `test_phases_reproduce` (6,6 s), `test_advance_accessibility` (5,5 s) y `test_advance_figures` (4,3 s).
- **La tabla de 18.000 combinaciones se comprueba con el presupuesto de la spec 0.4** (spec 022, tarea T64; RNF-022-04 y CE-022-08; DIFF-022e; no cambia ninguna cifra minera ni el código de la extensión: solo lo que exigen las pruebas). **La tabla**: con las 18.000 combinaciones (≈ 88.600 filas presentadas) abrir la ventana es **≤ 2 s** (era una cifra medida con margen, `KNOWN_OPENING_LIMIT_S`; ahora es el presupuesto de la spec, `OPENING_BUDGET_S`), filtrar ≤ 0,5 s y redibujar ≤ 5 ms; la prueba falla si alguno pasa (con 2,1 s al abrir, falla) y el guardián de presupuestos de rendimiento (`BUDGETS`) lo recoge. **Medido** en el PC de referencia (carga ajena del 26 % al empezar): abrir 1,27–1,31 s, filtrar ≤ 0,047 s y redibujo 0,23 ms (máximo 1,07 ms), con 88.603 filas presentadas. Lo que no se puede ejecutar sin los datos privados queda omitido con su motivo. La comprobación de cada tarea queda en 132 s (9.094 pruebas unitarias; antes 9.089).
- **La documentación de las fases y los avances queda al día con la spec 0.4, y la comprobación de cada tarea se acepta en ≈ +20 s** (spec 022, tarea T66; sin cambio de comportamiento ni de cifras). Se anotan en la ficha de `res`, en la de `des`, en la guía de uso, en el menú Planificación y en la ficha de la fase y el avance: la orden «Traer las pistas al avance siguiente…» frente a «Traer las entidades de…» (esta, entre versiones; aquella, dentro de la misma versión), el presupuesto de la tabla (abrir ≤ 2 s con ≈ 88.600 filas, filtrar ≤ 0,5 s, redibujar ≤ 5 ms), lo que se puede lanzar en solo lectura, el aviso de un plan obsoleto al exportar, que **un avance no tiene menú «Avance ▾»** (limitación aceptada) y que, con un espesor mínimo mayor que 0, la suma de los avances sale menor que la cubicación directa de la fase (con espesor mínimo 0 es igual a ≤ 10⁻⁹; «aditivo» del ADR-0034 se lee con espesor mínimo 0). **Coste de `check.py`:** el ≈ +15 s declarado no se alcanzó (≈ +20 s medido en la T63, entre +12 y +24 s): se acepta ≈ +20 s como techo medido, como el de la 018 (decisión menor de la sesión principal, revisable); el corte siguiente, de ≈ −4 s, queda anotado y no se hace. Quedan abiertos, sin tocarlos, dos plazos intermitentes (`test_advance_moments.NoThresholdTest` y `test_ui_native_filter`) y tres hallazgos de «Traer las pistas al avance siguiente…» (la causa de una pista que no cabe sale con la clave del parámetro; una capa de puntos que ya no existe lanza un `ValueError` que no se trata; y no se midió el tiempo de la orden entera).
- **El espejo del NAS nunca copia las carpetas de datos privados** (spec 007, DIFF-007a): las carpetas que el proyecto declara como privadas (copias locales, ignoradas por git) quedan excluidas del espejo, como `dist/` y `.deps/`: no se copian, no se comparan ni cuentan como cambio del NAS, y si ya hubiera una copia en el destino no se toca (el informe la nombra; la borra a mano quien publica). Una carpeta con el mismo nombre en cualquier otro sitio sí se refleja.
- **La comprobación de cada tarea cuesta unos 27 s más con la corta por bancos** (spec 018): de unos 105 s a unos 131 s, con 708 pruebas más. Samuel aceptó el 24/11/2026 ese coste medido como el nuevo techo
  en lugar de los 3 s que se permitían a las specs anteriores; no se mueve ni se borra ninguna prueba. Lo que sí queda fuera de esa comprobación son las pruebas pesadas con un proyecto de 2 m, que van al paso
  «hito» de `--completo`, como en las specs 016 y 017.
- **Una unidad antrópica nueva nace «Suelto»** (spec 011, ventana de Cubicación ▸ Materiales y densidades…; decidido con la spec 016): al
  elegir la clase «Antrópica» (el acopio, el escombro) en una unidad de la columna, su estado pasa a «Suelto», porque un acopio no está in situ
  y se pesa con V·ρ/K, no con V·ρ. Antes toda unidad nacía «In situ» y, si no se cambiaba a mano, el acopio salía más pesado sin
  ningún aviso. Solo se cambia si la unidad estaba en «In situ» (se puede volver a elegir «In situ») y no cambia ninguna otra
  clase, ni las columnas y unidades que ya están guardadas, ni ningún resultado de la cubicación.
- **Verificación por recinto** (spec 012, versión 0.6; hecho con la spec 017): a una zona «requiere acceso» ya no se le da siempre «sin
  comprobar». Ahora da **las tres respuestas**, según la **accesibilidad al día hecha sobre cada final** que se verifica: «cumple» si alguna la
  comunica, «no cumple» si ninguna la comunica (en alerta: hace que la final no cumpla, pero no tiene celdas que incumplan, así que no da grupos
  ni marca la rejilla de incumplimientos) y «sin comprobar» si esa final no tiene ninguna accesibilidad al día. La orden dice qué accesibilidad
  usa de cada final, y una accesibilidad obsoleta o hecha sobre otra superficie no se usa y la ventana lo dice con su causa. La accesibilidad es
  una entrada de la verificación: cambiarla **deja obsoleta la verificación**. **Sin zonas «requiere acceso» o sin accesibilidades, la
  verificación da exactamente lo de siempre.**
- **La comprobación de cada tarea deja fuera las pruebas pesadas de la spec 017** (RNF-017-09): las clases con proyecto de 2 m de la pista, de la
  accesibilidad y de sus órdenes, y los módulos de Blender más pesados pasan a ficheros `milestone_*.py`, sin cambiar una aserción; los ejecuta el
  paso «hito» de `--completo` (que la publicación pide siempre) y cada requisito de la 017 sigue teniendo en el «verde» al menos una prueba (lo
  guarda `tests/unit/design/test_milestone_coverage_017.py`). La 017 cuesta unos 2,4 s más en el «verde» (se le permitían 3 s), sobre los 48 s de
  RNF-001-01 que ya se pasaban antes de esta spec.
- **Verificación por recinto** (spec 012, versión 0.5; hecho con la spec 016): cuando hay una **detección de acopios hecha sobre la
  superficie de partida**, la verificación **no cuenta como cortar terreno** lo que baja de un acopio hasta su base, y da aparte el **corte de
  terreno** y el **corte de acopios** (en las zonas sin corte, de solo relleno, de solo restauración, la banda de resguardo y la banda hacia
  dentro de un límite legal; fuera del límite legal, los intocables, las exclusiones, fuera del perímetro, el relleno y la afección cuentan
  todo el movimiento). Antes, retirar un acopio en una zona sin corte daba «no cumple» y pedía aceptación con motivo al congelar cada
  revisión. La base es **automática** —las detecciones al día hechas sobre la partida; con varias, la menor— y **la ventana de «Verificar un
  diseño por recinto…» dice qué base usa o por qué no** (obsoleta, o hecha sobre otra superficie: entonces todo el corte cuenta); la tabla por
  recinto lleva «Corte de terreno (m³)» y «Corte de acopios (m³)» y el veredicto es el de terreno; una celda por debajo de la base sigue
  siendo «no cumple». Cada base es una entrada de la verificación: cambiar la detección la deja obsoleta. **Sin acopios detectados, la
  verificación da exactamente lo de siempre.**
- **La comprobación de cada tarea deja fuera las pruebas pesadas de la spec 016** (RNF-016-06): las clases con proyecto de 2 m de la
  detección, la retirada, el contrafuerte y el cuerpo, y los módulos de Blender más pesados pasan a ficheros `milestone_*.py`, sin cambiar una
  aserción; los ejecuta el paso «hito» de `--completo` (que la publicación pide siempre) y cada requisito de la 016 sigue teniendo en el
  «verde» al menos una prueba (lo guarda `tests/unit/design/test_milestone_coverage_016.py`). La 016 cuesta unos 3 s más en el «verde», que sigue
  sobre los 48 s de RNF-001-01 desde antes de esta spec.
- **La comprobación de cada tarea deja fuera las pruebas pesadas de la spec 015** (RNF-015-07; plan
  015 §7.4): las clases con proyecto que repiten un escenario por variante (la cascada de lo
  declarado, descartar y soltar, traer, insertar, la capa de entidades, congelar, la edición de la
  tabla de lo declarado…) y los módulos de Blender «Entidad ▾» más pesados pasan a ficheros `milestone_*.py`, sin
  cambiar una aserción: `tools/check.py` no los descubre y los ejecuta el paso nuevo «hito» de
  `--completo`, que la publicación pide siempre (y el resumen lo dice sin la opción). Cada requisito
  de la 015 sigue teniendo en el «verde» al menos una prueba (lo guarda
  `tests/unit/design/test_milestone_coverage.py`) y la regla TST-02 admite ese nombre en
  `tests/unit` y `tests/blender`. `--completo` tarda unos 20 s más.
- **Límites y restricciones** (spec 012, versiones 0.3 y 0.4; hechos con la spec 015): la compilación de
  las máscaras consume también las restricciones que declaran las entidades de diseño, que son de la
  versión y no de las tres capas del proyecto (RF-012-29), y una declarada que llega después de compilar
  deja obsoletas las máscaras (antes, el grafo no lo habría visto y los operadores habrían diseñado sin su
  prohibición). Las máscaras que solo están obsoletas por el ciclo de una entidad que protege (la entidad
  consume las máscaras, que consumen lo que ella declara) se entregan como al día, excepción de RF-012-17
  que aprobó Samuel el 15/11/2026; cualquier otra causa las sigue dejando obsoletas (cada una de las cuatro
  tiene ahora su prueba: tres de las cuatro mutaciones de esa comprobación sobrevivían a las pruebas). También
  una versión **sin** tabla de declaradas con una entidad que protege deja las máscaras obsoletas hasta que se
  declara, y **Compilar las máscaras** y todo operador de diseño declaran antes de compilar. Sin entidades que
  declaren, todo es como antes.
- **Procedencia** (spec 008, hecho con la spec 015; cambios aditivos y revisables): una operación en curso puede
  anotar al terminar las entradas que solo conoce entonces (el apoyo que se detecta al recalcular); lo que se
  descartó por completo no vuelve al plan de «Recalcular lo obsoleto» (sigue obsoleto como historia); una
  operación puede ofrecer «darla por buena» sin lo que consumió, y su rechazo dice que espera esa decisión; y
  dar por buena una operación de una versión, también al aceptar la edición de una de sus tablas, no deshace
  lo aceptado; y «Recalcular lo obsoleto» recorre el plan de una vez, volviendo a planificar entre una operación
  y otra, cuando lo recalculado vuelve a quedar obsoleto por un ciclo entre operaciones (hasta que no queda nada
  que se pueda rehacer, se cancela con Esc o llega a un tope que avisa), en vez de rehacer una sola por pulsación.
  Nada cambia sin entidades de diseño.
- **Formato del proyecto, versión 3** (spec 009): la base del proyecto lleva las tablas de las
  versiones, las revisiones y las decisiones de la propiedad (QGIS las ve y no las puede cambiar,
  como las demás internas), y el proyecto, cuando se congela una revisión, la carpeta
  `snapshots/`. Un proyecto del formato 2 se migra al abrirlo, si se acepta, con una copia
  completa previa (`<Nombre>.gbproj.respaldo-esquema-2`), sin cambiar ningún dato; sin migrar, se
  abre en solo lectura. Un Geoblender anterior abre un proyecto migrado en solo lectura, y uno
  que ya tiene alguna versión, **solo con su cabecera** (nombre, sistemas de referencia, origen y
  la lista de revisiones congeladas), para que no presente como vigentes las cifras de una versión
  que no lo es: hay que actualizarlo.
- **Formato del proyecto, versión 2** (spec 008): la base del proyecto lleva las tablas de la
  procedencia (QGIS las ve y no las puede cambiar, como las demás internas), y el proyecto,
  cuando hacen falta, dos carpetas nuevas: `originals/` (los originales de las entradas) y
  `orphans/` (los restos apartados). Un proyecto creado antes se migra al abrirlo, si se
  acepta, con una copia completa previa junto al original
  (`<Nombre>.gbproj.respaldo-esquema-1`), y queda sin parámetros, entradas ni operaciones; sin
  migrar, se abre en solo lectura. Un Geoblender anterior abre un proyecto migrado en solo
  lectura, diciendo qué versión hace falta.
- El código vive en su propio repositorio (spec 007), con la extensión en `geoblender/`; la
  documentación del proyecto, interna de IMGA, queda en otro que no se publica. Las
  herramientas encuentran la raíz del código por el manifiesto y `tools/check.py`, y la
  comprobación completa ya no necesita la documentación al lado: en el PC de referencia, con
  el código en su disco local, con las pruebas de la publicación (`--completo`) tarda unos
  62 s.
- `tools/check.py` reparte las pruebas unitarias en 16 procesos y las de Blender en 5
  Blender que se ejecutan a la vez dentro de su paso (los pasos siguen uno tras otro), sin
  quitar ni acortar ninguna. Desde la spec 004, el reparto sigue lo que tardó cada módulo de
  pruebas en la comprobación anterior (guardado fuera del repositorio, en
  `%TEMP%\geoblender-tiempos\`; la primera vez, por número de pruebas). La comprobación de
  cada tarea pasó de unos 55 s a unos 25 s en el PC de referencia; con las pruebas de la
  spec 004 y su paso «motor» llegó a unos 40 s, y con más procesos (spec 006) volvió a unos
  30 s; con las pruebas de la 006 y de la 008 juntas, y más procesos en el paso «motor»,
  llegó a unos 40 s, y con 16 procesos de pruebas unitarias tarda unos 38 s. Ahora las
  reglas leen y analizan cada fichero una sola vez por proceso, las pruebas que las pasan por
  el repositorio van juntas en el mismo proceso y el paso «motor» reparte sus procesos (16
  como mucho, antes 19) por lo que tarda cada carpeta, y tarda unos 35 s; las reglas dan los
  mismos incumplimientos que antes. Cada prueba se
  ejecuta en una sola parte, y si las partes no suman las pruebas que hay, el paso falla.
  Una prueba con un presupuesto de milisegundos mide otra vez mientras la máquina está
  cargada, sin cambiar el presupuesto. Con las pruebas de la topografía (spec 006) y de la
  procedencia (spec 008) completas llegó a unos 50 s; ahora tarda unos 37 s, con las mismas
  pruebas y alguna más: dentro de Blender, las clases de pruebas que no prueban el registro
  ya no vuelven a importar la extensión cada vez que la habilitan (la registran otra vez
  sobre los módulos ya cargados, como al desactivarla y activarla en las preferencias); los
  6 Blender (antes 5) comparten una copia de la extensión que la comprobación prepara y
  compila mientras corren las pruebas unitarias; y cada proceso de pruebas unitarias, con
  las duraciones guardadas, solo importa sus módulos de prueba (antes, todos), y dice
  cuántos módulos tiene de cuántos hay. Las pruebas que miden cuánto tarda en pararse un
  trabajo, en devolver «ocupado» una escritura o en vencer un tiempo máximo miden otra vez
  mientras la máquina está cargada, también sin cambiar sus plazos. Con las últimas pruebas
  de la topografía volvió a unos 40 s (44 s con otros programas abiertos en el equipo); ahora
  tarda unos 37 s (con esos programas abiertos) con las mismas pruebas y alguna más: los
  procesos de cada paso se reparten los módulos según acaban, de una cola que comparten, y
  no por lo que tardaron la vez anterior, así que acaban casi a la vez; los casos de
  referencia también van en 6 procesos (de 2,0 a 0,9 s); las de Blender, en 7 Blender; la
  prueba que inicia la GPU (tras ella, abrir un `.blend` tarda 25 veces más en ese Blender)
  va la última de su proceso; las clases que prueban el registro devuelven al terminar los
  módulos de la extensión que tenían cargados las demás, que ya no la importan otra vez; y
  cada proceso de pruebas unitarias ya no analiza todos los ficheros de prueba para saber
  cuáles van juntos (0,6 s menos cada uno). Tres pruebas que dependían del orden (lo que
  dejaban registrado otras en el mismo proceso, o una cancelación que la carga no dejaba
  medir) ya no dependen de él. Con las pruebas de la importación de los sondeos (spec 005)
  llegó a unos 42 s; ahora tarda unos 37,5 s con las mismas pruebas y alguna más: las órdenes
  de Python leen el código compilado de una carpeta de la temporal del sistema
  (`%TEMP%\geoblender-pyc\`, al día al empezar la comprobación; lo del repositorio,
  validado por el hash de cada fuente) en vez de compilarlo cada una; las bases de RecMin
  sintéticas se crean una vez y se copian a cada prueba que las necesita
  (`%TEMP%\geoblender-datos\`); las pruebas unitarias van en 18 procesos (antes 16); y la
  prueba de Blender que va la última de su proceso ya no espera al final de la cola, que
  dejaba a su Blender casi 1 s detrás de los demás. Con las últimas pruebas de los sondeos
  volvió a unos 42 s, limitada por los procesadores del equipo; ahora la comprobación de
  cada tarea ya no ejecuta el paso «motor» (las mismas pruebas unitarias de los paquetes
  de dominio, otra vez con el numpy del motor de cálculo): lo ejecuta `--completo`, que la
  publicación pide siempre (spec 004, versión 0.4), y el resumen lo dice. Tarda unos 34 s
  (con `--completo`, unos 97 s). Las pruebas que copiaban entradas a la carpeta de un
  trabajo ya no dejan una carpeta en `%TEMP%` cada vez (las entradas son de solo lectura y
  no se borraban). Con las pruebas de las vistas regenerables (spec 010), unos 38 s. Con las de
  las versiones (spec 009), unos 4 s más con el equipo en el mismo estado: ahora las pruebas de
  referencia, la comprobación de las licencias y la de los iconos se ejecutan a la vez que las de
  Blender (spec 001, versión 0.8), y el resumen las sigue diciendo en su orden, cada una con su
  duración; y crear un proyecto escribe una imagen de su base hecha una vez por proceso (de 17,5
  a 12,7 ms), con el mismo esquema. IMGA sube su límite de 40 a 45 s (spec 001, versión 0.9, y
  spec 007, versión 0.6): unos 41 s en reposo y unos 47 s con otros programas abiertos en el
  equipo.
- Solo un `tools/check.py` a la vez en el equipo (spec 006): si hay otro en marcha (de la
  misma carpeta, de un *worktree* o de otra sesión), el nuevo dice a cuál espera (su pid y su
  carpeta) y empieza cuando termina; su tiempo se cuenta desde entonces. Antes los dos se
  estorbaban: tardaban más y las pruebas que miden tiempos fallaban. Si una comprobación se
  cierra de golpe, la siguiente no queda esperando ni hay que borrar nada a mano.
  `tools/publish.py` espera igual.
- **Cubicación de la topografía con celdas de 4 m** (spec 006, versión 0.4, por decisión de
  IMGA): el caso de referencia del volumen entre dos superficies (una corta circular de
  1 308 944,006 m³) admite con celdas de 4 m un error de hasta el 0,025 % (antes, el 0,02 %)
  en cualquier posición de la corta respecto a la rejilla. Con el eje de la corta sobre un
  nodo de la rejilla da +0,0202 %, que antes quedaba fuera de la prueba y ahora se comprueba.
  El cálculo no cambia: es exacto celda a celda, y la diferencia viene de muestrear la corta
  con una rejilla gruesa. Con celdas de 2, 1 y 0,5 m sigue el 0,01 %.
- **Una orden que no se hace ya no dice «Terminado»** (trabajos en segundo plano, spec 004; por
  la 006): si el cálculo termina bien pero su operación no se hace al incorporarla al proyecto
  (un TIN con roturas que se cruzan, una entrada que ya estaba registrada), la línea del trabajo
  en la barra de estado dice durante 10 s «Operación fallida» (con el icono de error) u
  «Operación cancelada», su duración y el principio del motivo, y el motivo entero llega al
  registro de Blender (Info) como error, con su ventana emergente, o como aviso. Antes decía
  «Terminado» y el motivo solo quedaba en los avisos del panel Proyecto, cortado a su anchura.
- **Los ajustes de cada operación en su procedencia** (spec 008; por la 006): en Grafo de
  operaciones y procedencia, debajo de cada operación sale una fila con los ajustes de su orden,
  con su nombre y su unidad («Ajustes: Equidistancia = 2 m · Cota base = 0 m»; «Puntos que
  coinciden = Preguntar»), antes de sus parámetros; nunca un nombre de fichero ni una ruta.
  Antes solo se veían los parámetros, y no con qué equidistancia se habían hecho unas curvas.
- **El hash de contenido de una tabla, unas cuatro veces más deprisa** (spec 008; por la 005):
  las filas de una tabla se hashean por columnas y, las de una tabla que se acaba de calcular,
  sin guardarlas antes en una base temporal. Los hashes son los mismos, bit a bit (los de los
  vectores de referencia y los de los proyectos ya creados). Las 500 000 filas de los
  análisis de una campaña de 2 000 sondeos, de 7,9 s a 1,7 s.
- **La interfaz ya no se para al terminar un trabajo ni al importar una campaña grande**
  (spec 004 y 008; por la 005): la comprobación de los resultados de un trabajo en segundo
  plano (su huella) se hace en otro hilo, y el trabajo sigue «En curso» hasta que acaba; la
  rejilla con que se valida y lo leído al aplicar una importación los copia su trabajo; lo que
  se envía a un trabajo va por partes; los trabajos de una importación se sueltan de uno en
  uno; los indicadores de la procedencia no leen el proyecto mientras Geoblender escribe en
  él, y, con el proyecto en la red, cada paso de una escritura envía lo suyo al servidor en
  vez de dejarlo todo para el final; las operaciones de una orden de importación con varios
  ficheros se empiezan de una vez, y la vista lee solo su esquema y su elemento. Con una campaña
  de 2 000 sondeos y 500 000 análisis, ninguna espera de la interfaz pasa de 0,14 s en disco
  local (antes, hasta 1,2 s), ni de 0,16 s en la red en cuatro recorridos (antes, hasta 1,9 s;
  una vez se vio una espera del servidor de 0,39 s).
- **El hash de contenido de una base de RecMin grande avisa siempre de su avance** (spec 008;
  por la 005): el trabajo de hash de una fuente que se copia antes de leerla (una base de
  Access) avisa de su avance mientras la copia y comprueba su huella, y se puede cancelar en
  ese momento; las tablas de una base de RecMin se convierten y se hashean por trozos. Con una
  base de 101 MB (2 000 sondeos y 875 000 muestras de 20 elementos), 22 s, con un aviso cada
  0,24 s como mucho (antes, la copia pasaba 1,9 s sin avisar y la tabla de muestras, 4,4 s), y
  cancelar la para en 0,12 s sin dejar ningún proceso vivo. Los hashes son los mismos.

- **Las fases y los avances escriben los m² con dos decimales y los m³ con uno, en todas partes** (spec 022, tarea T53; RF-022-04, RF-022-22; hallazgo A-4 de la verificación única; UI-07). Había dos formatos: sin decimales en las fichas, el panel y los resúmenes (un hueco de 6,40 m² salía «6 m²») y con dos en los hallazgos. Ahora es el de `core.magnitudes` (los m² con dos decimales, los m³ con uno, la hectárea con dos) y el de la cubicación para lo demás; el aviso de capacidad ya no lleva los decimales de la cifra exacta («déficit de 33 538,1 m³»). Los m³ de la propia cubicación (spec 011) siguen sin decimales en sus ventanas. Ninguna cifra guardada cambia: solo cómo se escribe.
- **Un número grande tecleado en el plan de avances admite el punto de miles** (spec 022, tarea T53; hallazgo A-4): en la producción, el objetivo de un periodo y el área mínima de las fases, «250.000» son 250 000 (antes se leía 250) y «1.234,5», mil doscientos treinta y cuatro y medio; «250.5» y «0.125» siguen siendo decimales y un agrupado mal hecho («12.34,5») se rechaza diciéndolo. Los campos de diseño se leen como siempre.

### Corregido

- **«Capas a GeoPackage…» exporta también las líneas del diseño de la versión activa, con su estilo** (spec 028, RF-028-22; corrige la orden de la spec 006, que solo ofrecía puntos, líneas de rotura, TIN, curvas y contornos de la topografía y no encontraba las polilíneas de una corta). Tras lo de la topografía, que no cambia, ofrece lo de la versión activa con alguna línea: las **polilíneas** y las **líneas de cielo** de las cortas (con las rampas por guía), los **ejes de las pistas**, las **curvas** y las **líneas de rotura** del diseño, los **perímetros de escombreras y rellenos**, los **contornos de las fases** y **de los avances** y las **rampas por guía de los avances**, cada capa con su nombre visible y su versión, nunca la clave interna. Se exportan con Z, el CRS del proyecto y las coordenadas iguales bit a bit, cada una con el nombre de su tabla (`des_pit_v01`) y **con el estilo** con que QGIS la abre desde el proyecto (las cortas, con sus 21 reglas); QGIS 4.2 las abre sin editar. El GeoPackage admite ahora capas de multilíneas (los contornos de los avances). Exportar sigue sin escribir en la versión.

- **«Crear estado» crea el estado desde su ventana** (spec 031, tarea T54; RF-031-17; no cambia ningún resultado ni ninguna cifra). En «Estado de los destinos…», pulsar «Crear estado» daba «el estado «…» ya se creó o se descartó» y no registraba nada: al pulsar el botón del pie, Blender ejecuta la orden y **después** cierra la ventana como si se cancelara, antes de que la creación diera su primer paso, y ese cierre soltaba el cálculo. Ahora el cierre que sigue a «Crear estado» no toca el cálculo que se está creando; «Descartar el cálculo», Esc y cerrar la ventana sin crear lo siguen soltando, y Esc o un fallo mientras se crea no dejan nada. «Crear balance» sí creaba (su cálculo está en memoria), pero ese mismo cierre soltaba el cálculo, vaciaba los avisos de la barra de estado y pedía decir «no se ha escrito nada» mientras escribía: ya no, y el error de un «Crear balance» rechazado al pulsarlo se queda en la barra de estado.
- **El primer «Calcular» de una pista ya no retiene Blender de golpe** (spec 031, tarea T53; RNF-017-06 de la spec 017: ≤ 0,2 s por llamada; no cambia ningún resultado ni ninguna cifra). La primera vez de una sesión, «Calcular» de «Pista…», «Accesibilidad de las pistas…» y «Proponer el trazado…» importaba el cálculo en la llamada que lanzaba la orden. En el PC de referencia, esa llamada gastaba **0,30 a 0,31 s de CPU** recién instalada la extensión (0,25 a 0,30 s en la prueba suelta y 0,23 s en `check.py --completo`) y **0,08 s** con el código ya compilado. Ahora el cálculo se importa **en los primeros pasos del propio cálculo**, con su avance y con Esc: la llamada que lo lanza gasta ≤ 0,02 s y la más larga de «Calcular», 0,03 a 0,08 s. Activar Geoblender no carga nada nuevo. No cubre lo que se lee la primera vez que se abre el diálogo (sigue en 0,25 a 0,28 s de CPU con el código compilado y 0,66 a 0,80 s sin él: aún no está calculando) ni las demás órdenes que calculan (plataformas, cortas, escombreras…), que importan como antes.
- **El MDT de cada avance se ofrece como superficie de partida de las pistas, las rampas y las plataformas, «Traer las pistas…» nombra lo que queda sin calcular y las pistas traídas no acumulan sufijos** (spec 022, tarea T67; RF-022-17 y RF-022-31; hallazgos N-6, N-4, N-5 y N-8 de la pasada en pantalla de la T61; UI-04, UI-08, UI-09, UI-34; no cambia ninguna cifra minera). (1) **N-6**: la lista «Superficie de partida» de «Pista…» y de las demás entidades de diseño **no ofrecía el MDT de ningún avance** (``res_mdt_<plan>_<periodo>``): ``reserves.surfaces.surface_choices`` no da los datos de ``res`` (para no ofrecer a la cubicación de la 011 sus rejillas de diferencias) y el diálogo usaba solo esa lista, así que una pista sobre el MDT de un avance solo se podía grabar por la API y «Traer las pistas al avance siguiente…» no tenía qué traer. Ahora la lista de partida añade, **después de las superficies de siempre**, el MDT de cada avance vigente de la versión activa con su nombre de persona («MDT de «A1» de «Plan de la cantera»», nunca la clave; ``reserves.plan_names.advance_surfaces``, que solo lee); el de un plan que el proyecto ya no tiene se dice con el rótulo genérico del plan. **La lista de la cubicación de la 011 no cambia** (ni ``surface_choices`` ni ``res_panels.surface_items``) y el diálogo no propone un MDT por defecto cuando hay terreno. Con una pista real de la 017: elegirlo en el diálogo la calcula y la graba en el MDT, y «Traer las pistas…» la trae al del avance siguiente. (2) **N-4**: Esc en el primer evento de «Traer y calcular» decía «sin calcular (): calcúlelas con…» con la lista vacía (el informe esperaba las pistas solo cuando el cálculo daba su primer paso); ahora el informe las lleva desde que se escriben y el mensaje **nombra las que quedan sin calcular**; si ya estaban todas calculadas, lo dice sin paréntesis vacíos, y si Esc llegara antes de escribir nada, «Cancelado: no se ha traído nada». (3) **N-5**: la pista traída a otro avance se llamaba «Pista del avance 1 (A2) (A3)» (el sufijo se acumulaba); ahora es el periodo de destino sobre el nombre base («Pista del avance 1 (A3)»), con un número si el nombre ya está ocupado (``design.road_carry`` admite ``source_label``). (4) **N-8**: en «Cargar en la vista…» y en el informe de la orden una partición llamada «Partición 1» salía como «Partición Partición 1»; el tipo no se repite cuando el título ya empieza con él. *Verificación:* pruebas escritas antes y vistas fallar (``test_plan_names``, ``test_road_carry``, ``milestone_plan_road_start``, ``milestone_plan_carry_op``, ``test_plan_views``); **por ver en pantalla (T61):** la lista de «Pista…» con el MDT de cada avance a 1,0, 1,25 y 1,5556 y en los dos idiomas, grabar una pista en él con el ratón y «Traer las pistas…» de punta a punta, y Esc con el ratón real.
- **«Avances por periodo…» dice por su nombre y de una vez lo que falta, el panel del plan cuenta lo que falta de verdad para calcular, el diálogo del frente enseña su código y avisa de la capa de arranque, y las listas de superficies no ofrecen la rejilla de máscara de códigos** (spec 022, tarea T68; RF-022-08, 10, 11 y 16; hallazgos E-1 a E-4 del ensayo cronometrado de CE-022-09; UI-03, UI-04, UI-08, UI-09, UI-13, UI-34; no cambia ninguna cifra minera ni el comportamiento aprobado). (1) **E-2**: «Vista previa» y «Calcular» decían «El plan «X» no tiene valor para «res.plan.x.restore_lag_m»…» (**una clave interna**) cuando el plan no declaraba la restauración, y uno por intento. Ahora el rechazo (`res.advance_param_missing`) dice **una sola vez todo lo que falta** con el nombre de cada valor (el rótulo de la caja «Producción y restauración» del panel; el nombre que dio la persona al periodo, al frente y al perfil) y **dónde se escribe** («Planificación ▸ Plan de avances… ▸ Producción y restauración ▸ Restauración…», «Periodos ▸ Editar…», «Frentes ▸ Editar…», «Diseño ▸ Perfiles de banco…», «Parámetros»), en español y en inglés, sin clave alguna (`reserves.plan_lacking`; el valor del error sigue siendo la primera clave, para el registro). Pide los valores que la preparación exige: lo de `Plan.missing()`, **con superficie restaurada el retraso y el ángulo** (D-7), los cuatro valores del perfil de banco de cada frente y los parámetros del cálculo sin valor por defecto; el radio de revuelta no (sin él se calcula: solo no se comprueban las curvas de las pistas). **El aviso del panel del plan** (antes «aún faltan 2 valores», sin nombrarlos y sin contar los de la restauración) cuenta y **nombra** lo que falta para calcular y, en otro aviso, lo que pide una superficie restaurada; cuando el panel no avisa, calcular no falla por un valor ausente. (2) **E-3**: con un frente recién creado («Frente 1», código `frente_1`) y una capa de arranque cuyo campo «frente» vale «f1» y «f2», el rechazo decía «no tiene línea ni punto de arranque (gis_fea_av_arranques (frente)). Elíjale un elemento…» y no había dónde elegirlo. Ahora (`res.advance_start_value`, nuevo) dice **el valor que debe tener el campo** (el código del frente; también vale su nombre), los valores que la capa tiene y qué hacer (escribirlo en la capa o ponerle al frente el nombre que la capa ya tiene: el código no cambia), con la capa por su nombre; `res.advance_start_missing` dice la capa por su nombre y dónde elegir otra. **El diálogo del frente enseña su código** («Código: frente_1») y, al elegir la capa de arranque, **avisa una vez, antes de calcular**, si tiene un campo «frente» y ningún elemento vale el código ni el nombre; la ficha del frente en el panel también lo dice. (3) **E-1**: la lista «Perfil de banco» del diálogo del frente, sin ningún perfil, dice visible «No hay perfiles de banco: créelos en Diseño ▸ Perfiles de banco…». (4) **E-4**: las listas de superficie final y de relleno o escombrera del plan, y la de partida y la restaurada de «Avances por periodo…», **no ofrecen** la rejilla de máscara de códigos de las restricciones (`gis_msk_…`). Para que el código quepa en el diálogo del frente (UI-01: a 1,5556 medía 650 px con todo desplegado), el texto del azimut pasa a una sola línea («Azimut: hacia donde avanza la excavación, en horario desde el norte de cuadrícula»). *Verificación:* pruebas escritas antes y vistas fallar (`test_plan_lacking`, `test_plan_params`, `test_advance_restoration`, `test_advance_calibrate`, `test_advance_fronts`, `milestone_advance_prepare`, `test_plan_panel` y `test_plan_advances_op`); **por ver en pantalla (la sesión principal):** el diálogo del frente con su código y los avisos a 1,0, 1,25 y 1,5556 y en los dos idiomas, y los mensajes de «Vista previa» y «Calcular» con el plan del ensayo.
- **Lo que salió del H3 de las fases y los avances con el ratón y el teclado reales: lo cargado se nombra como lo llamó la persona, la vista previa se ve, los diálogos recuerdan lo tecleado y los rótulos no se pisan** (spec 022, tarea T62; RF-022-01, RF-022-10, RF-022-13, RF-022-18, RF-022-19 y RF-022-30; hallazgos M-1 a M-7 del H3 con ratón; UI-03, UI-04, UI-08, UI-09, UI-11, UI-12, UI-16, UI-25, UI-30; no cambia ninguna cifra minera). (1) **M-1**: la barra de estado decía «Cargado en la vista: res_phs_phs_001 · V01» y «res_mdt_pl01_a4 · V01, res_pad_pl01 · V01»; ahora dice «Partición Fases 1 · V01», «Avance Plan de la cantera · V01» o «Superficie MDT de «Año 1» de «Plan de la cantera» · V01» (también el avance de «Cargando «…» en la vista…» durante la carga), y la lista de «Cargar en la vista…» llama a la partición «Partición Fases 1 · V01 [VIGENTE]» y no «Fase Fases 1» (cada objeto sigue siendo una fase de ella). (2) **M-2**: con la vista previa de «Definir fases…» abierta desde el diálogo no se podía acercar la vista y no se veía nada del recinto ni de las marcas; ahora la vista se **acerca a lo que enseña la primera vez** (el recinto, las marcas y, calculadas, las fases; en los avances, los arranques, los dominios y los contornos) y, al quitar la vista previa (Cancelar, Esc o crear), **vuelve a como estaba**, salvo que usted la haya movido entretanto. (3) **M-3**: «Definir fases…», «Comprobar fases…» y «Reparar fases…» **recuerdan lo tecleado** (la capa, los cinco campos, el recinto, las reglas y el nombre) al volver a abrirse tras cancelar, si la capa y los campos se siguen ofreciendo; solo en memoria de la sesión (no se guarda en el proyecto): se olvida al crear la partición, al cambiar de proyecto y al desactivar Geoblender. (4) **M-4**: «Avances por periodo…» proponía la partición más antigua si había un objeto de fase suyo activo, aunque el plan pidiera una fase que no tenía; ahora propone **la más reciente que tiene todas las fases que piden los frentes del plan** (la del objeto activo, si las tiene todas) y, si la elegida no tiene alguna fase del dominio de un frente, **lo dice en el propio diálogo antes de «Calcular»** («Faltan en la partición «Fases 1»: «A» (frente «F1»). Elija otra partición o corrija el dominio de los frentes en el plan.»). (5) **M-5**: el aviso «Todavía no se ha escrito nada: «Crear fases» escribe 4 fases…» se quedaba en la barra de estado tras «Cancel»; ahora se quita al cancelar el diálogo y la ventana de crear (también en «Avances por periodo…»). (6) **M-6**: los rótulos de una fase y de un contorno que caían en el mismo sitio («Resto» y «A1 · F2») ya no se pisan: el que estorba se **desplaza** unas alturas de texto hacia abajo o hacia arriba hasta un sitio libre (antes se saltaba uno). (7) **M-7**: el trazo de cada fase y de cada avance lleva debajo un **borde oscuro** (1,5 px a cada lado, negro al 65 %) para que su color pastel se lea sobre el gris claro de un MDT visto desde arriba. **Home** (Encuadrar todo) es de Blender y no se cambia: encuadra toda la escena, también el MDT a cientos de metros sobre los contornos; el encuadre propio es el de «Cargar en la vista…» y Mayús+Alt+Inicio. Lo que solo se ve en pantalla (el aspecto del borde y de los rótulos desplazados, la vista que se acerca y vuelve) lo confirma el H3 repetido (T62 → T61).
- **Las fases y los avances se ven en la vista 3D: con su color, con su nombre dentro de ellos, encuadrados, y el MDT de cada avance se puede cargar** (spec 022, tarea T60; RF-022-17, RF-022-18, RF-022-19 y RF-022-30; hallazgos H3-4 y H3-5 del H3 en pantalla; UI-25, UI-28, UI-30, UI-31; no cambia ninguna cifra minera). (1) **El color**: las fases y los contornos de los avances se dibujaban en negro sobre el gris del fondo (en la vista sólida Blender dibuja el alambre con el color del tema y no con el del objeto): ahora se dibujan siempre con el color de su orden o de su periodo, de 2,5 px —el grosor predefinido del aspecto— y delante de lo demás (las fases están a la cota del origen del proyecto, bajo el terreno); lo que guarde la persona en el aspecto (color, grosor) manda. (2) **El nombre**: salían todos los nombres unos sobre otros en el origen de la escena; ahora cada fase y cada avance lleva su rótulo (el nombre de la fase; el periodo y el frente de un avance) **dentro de su geometría**, en blanco sobre un fondo oscuro con un cuadro de su color (más de 4,5:1 sobre el fondo de los dos temas) y sin solaparse con otro. (3) **«Cargar en la vista…» encuadra** lo cargado de las fases, los avances y su MDT; lo demás no mueve la vista. (4) **El MDT y la excavación de cada avance** (`res_mdt_…` y `res_exc_…`, el producto de HU-022-3) salían de la lista de «Cargar en la vista…» y no se veía el relleno, la escombrera ni la pista: ahora salen, uno por periodo y con el nombre que dio la persona («Superficie MDT de «Año 1» de «Plan de la cantera» · V01 [VIGENTE]»), y se cargan como una superficie más del diseño. (5) **Tras «Crear fases» y «Crear avances»** el informe dice dónde cargar lo escrito (**Proyecto ▸ Intercambio ▸ Cargar en la vista…**): crear no carga nada por su cuenta. (6) **En la vista previa de los avances y de las fases**, el rótulo de un hallazgo era una línea de más de 600 px que cruzaba la vista: ahora es corto (hasta 48 caracteres, con «…» si se cortó; el texto completo sigue en el resumen y en la ventana de hallazgos), y el nombre de cada fase se escribe dentro de la fase y no en la media de sus vértices (que en una fase en «U» o con un hueco cae fuera). **Cambia lo que se ve**: los objetos de las fases y los avances ya no llevan `show_name` de Blender; su rótulo es de la superposición (se apaga con las superposiciones de la vista).
- **Las fases y los avances se nombran como los nombró la persona, y la ficha de una fase lista solo sus cifras, con su formato** (spec 022, tarea T57; RF-022-03, RF-022-30; hallazgos H3-1 y H3-7 del H3 en pantalla; UI-07, UI-08, UI-34). En el recorrido en pantalla se veían claves internas: la vista previa de las fases decía «Vista previa de «phs_001»», el rechazo de «Avances por periodo…» «la partición «phs_001» no tiene la fase», los objetos de la vista «Fase phs_001 · V01 [VIGENTE] · F1» (Outliner, título de la vista y rótulo) y la lista de «Cargar en la vista…» «Fase phs_001», el título de la ficha «Phs 001» o «Pl01» y sus entradas («res_plan», «Period», «Front», «Fill», «res_materials», «Base u1»), y la leyenda «Sobre la superficie «gis_dtm_partida»» (y la lista de superficies de «Cubicar por fase y banco» «des_psf_…»). **Ahora sale el nombre que dio la persona** («Fases de la ampliación», «Plan de la cantera»), o, sin él, «Partición 1» y «Plan de avances 1», nunca el código (`reserves.plan_names`; `core.views.titles`, el lector de títulos de los datos de cada módulo, que usan la ficha, el nombre propio de lo que carga la vista y la lista de «Cargar en la vista…»; las superficies, con su nombre legible). **Y la ficha de una fase o un avance** ya no lista las cifras de toda la operación de su dato (las de todas las fases, con «343,370646041247 m» y «27,44084052812602 m», y el código de la partición): da **las suyas**, con el formato de cada magnitud (`reserves.plan_format`), igual que «Cifras de la selección»; y el campo de la producción se escribe con el separador de miles («100 000», que el campo lee igual, como el «100 000 t/año» del panel). No cambia ninguna cifra, el formato de lo guardado ni los textos largos de `res_pfn_` y `res_afn_` (siguen guardados en español). Límites: el inventario del proyecto y la procedencia (008) siguen listando los nombres estables de los datos, y las leyendas de las vistas previas de las demás specs conservan los suyos.
- **Un contorno propuesto de los avances, sin editar, vuelto a fijar da el mismo avance** (spec 022, tarea T58; RF-022-14; hallazgo H3-3 del H3 en pantalla; **cambia cifras** de los avances fijados a mano). Poner `res_apx_<plan>` sin tocar como «Capa de contornos fijados» fijaba **todos** los avances y daba otra posición (A1 de F1: 24,00 m en vez de 27,44 m, −77,5 % de lo pedido; en la prueba sintética, −72,7 %). Eran tres cosas: (1) **los lados del dominio contaban como un borde** del área: el polígono que escribe «Crear» está recortado al dominio y la escalera casi no excavaba cerca de sus lados; ahora solo cuenta el borde del área dentro del dominio (lo que queda fuera de él y lo que nunca se excava no son borde); (2) **la escalera se medía como si su cresta estuviera en el borde del polígono**, y el borde es donde la cara **corta el terreno**, por detrás de la cresta (con el terreno 10 m por debajo de la cota de referencia, 3,25 m): ahora la escalera se mide desde ese borde y la posición que se da es la de la cresta; (3) **con la propuesta del propio plan solo se fijan los avances editados** (los demás los sigue calculando la calibración; se compara con `res_pad_`, así que editar la nota no fija nada); la propuesta de otro plan o cualquier otra capa de polígonos sigue fijando todos los suyos. **Antes y después**, en el caso sintético de cuatro periodos: la diferencia con el objetivo de un avance vuelto a fijar pasaba de entre −72,7 % y −84,5 % a un máximo de ±1,5 % del periodo, que es lo que permite la rejilla (el polígono es de celdas enteras: la posición se aparta como mucho media celda, 0,25 m con celdas de 0,5 m); con terreno inclinado (hasta 15 %), ≤ 4 %. **Cambia, para quien ya fijó contornos a mano:** un polígono editado da ahora una posición del frente de ≈ 3 m más (con 10 m entre el terreno y la cota de referencia) y excava lo que dice ese borde; los avances fijados que ya tenga, recalcúlelos.
- **El panel «Plan de avances» cabe en la ventana, los textos largos se parten y las listas ofrecen solo lo que vale** (spec 022, tarea T59; RF-022-19 y RF-022-28 de interfaz, HU-022-1 y HU-022-2; hallazgos H3-2, H3-6 y H3-8 del H3 en pantalla; UI-01, UI-04, UI-28, UI-31). (1) **El panel «Plan de avances»** medía unos 985 px, tapaba la barra superior y obligaba a girar la rueda para llegar a «Rellenos y escombreras» y a «Producción y restauración»: ahora los **periodos, los frentes, los rellenos y las cifras** son cuatro secciones plegables, **solo una abierta** (abrir una cierra las otras; por defecto, la de los periodos), con su cabecera de siempre, cuántas filas tiene y «incompleto» dicho con texto si a alguna le falta algo; el reparto de un frente sale en una línea, la nota que explica los tipos de las cifras va con las cifras y «Origen de los valores» pasa dentro de «Producción y restauración»; lo que falta para calcular sigue siempre a la vista. Medido con el modelo de alturas, cualquiera de ellas abierta cabe bajo las barras a 1,0, 1,25 y 1,5556 (antes, 1.180 px). (2) **La ventana de «Hallazgos del plan…»**, abierta desde el resumen de un cálculo o desde el panel, se abre contra el borde derecho de la ventana de Blender (el puntero se mueve un instante y vuelve) para no tapar la que ya estaba. (3) **Textos cortados con «…»**: «Campo «cuenta para la producción»» pasa a «Campo «cuenta en producción»», «Campo del frente de las capas de arranque» a «Campo del frente (arranques)», «Simplification of the boundaries (m)» a «Boundary simplification (m)» (en inglés), y la línea «Espesor mínimo: 0 m [ADO] sin confirmar (se cambia en Proyecto ▸ Control ▸ Parámetros del proyecto…)» de «Cubicar por fase y banco» (y de las otras cubicaciones y de la verificación por recinto) se parte al ancho del diálogo. (4) **Las listas**: «Comprobar fases…» y «Reparar fases…» ofrecían como «Capa de fases dibujadas» capas de puntos y de líneas (Blender no daba a la lista la clase de la orden: ahora la reconoce por su identificador y solo ofrece polígonos), y los campos de prioridad, «cuenta en producción» y «es el resto» ofrecían campos de texto: ahora solo numéricos (el nombre y el papel, de texto). **Cambia lo ofrecido**: un campo de texto con «sí» o «no» ya no se elige para «cuenta» ni «es el resto» (el dominio, `reserves.phases_store`, sigue entendiéndolo si se le pide por su API; el diálogo y sus órdenes ya no lo ofrecen).
- **Los mensajes de las fases y los avances salen en el idioma de Geoblender y sin «?»** (spec 022, tarea T53; RF-022-02 a 05, RF-022-30; hallazgos A-2 y A-6 de la verificación única; UI-08, UI-34). Una entidad de marcas que no vale o un contorno fijado que no es de un frente decían «el campo «?»»; una regla tecleada distinta de la guardada se rechazaba solo en español y con la clave del parámetro (ahora, con el rótulo del campo del diálogo y en los dos idiomas); los rechazos de la cubicación (`ResError`) salían siempre en español aunque Geoblender estuviera en inglés; la ficha de una fase o de un avance enseñaba el texto de los hallazgos guardado en español (ahora, el tipo, de quién es y lo que mide en el idioma de Geoblender, como la ventana de hallazgos; la capa para QGIS sigue en español); y la ficha genérica de una cifra de las fases ya no enseña el código de la partición («phs_01»).
- **Las toneladas de los avances se pueden volver a pedir** (spec 022, tarea T54; RF-022-20, RF-022-25; hallazgo A-8 de la verificación única). Si las toneladas encadenadas a «Crear avances» fallaban o se cancelaban los avances quedaban hechos y el aviso decía «pida de nuevo las toneladas» sin que hubiera con qué: la única salida era «Recalcular lo obsoleto», que no sirve si no hay nada obsoleto. Ahora hay una orden, **Planificación ▸ Avance y producción ▸ Volver a pedir las toneladas…**, que vuelve a pesar los avances ya creados (toneladas, esponjado, estéril × K, capacidad y déficit, con las densidades y los K de hoy), sustituye a las toneladas que tiene el plan y **no toca la geometría de los avances** (no prepara, ni calibra, ni cubica). Un diálogo corto con el plan dice antes lo que hace; corre por pasos con el avance en la barra de estado y Esc (que deja las toneladas como estaban) y al acabar dice cada aviso de capacidad. Está desactivada, con su motivo, sin proyecto en escritura, con la versión no editable o sin avances creados en la versión. El aviso de «faltan las toneladas» dice ahora dónde pedirlas, con el camino del menú. Ninguna cifra cambia.
- **Se avisa de la berma que no se puede comprobar** (spec 022, tarea T54; RF-022-19; hallazgo A-5). La comprobación de bermas estrechas no se hace si la berma del perfil mide menos de tres celdas (con celdas de 2 m, una berma de 5 m: aunque un relleno la cortara no salía nada, y no se decía). Ahora el cálculo de los avances da **un aviso por frente**, «La berma de 5,00 m del perfil del frente «F1» mide menos de 3 celdas (de 2,00 m): no se ha podido comprobar su anchura en los avances. Use celdas de 1,66 m o menos para comprobarla», no uno por banco ni por periodo, y no impide crear. Ninguna cifra cambia.
- **El diálogo de un frente dice que no hay fases antes de «Guardar»** (spec 022, tarea T54; RF-022-10; hallazgo A-8; UI-13). En una versión sin partición de fases, la lista de fases del diálogo de un frente salía vacía sin decir por qué y el rechazo llegaba al guardar. Ahora el diálogo avisa, con el camino de «Definir fases…», y guardar sin ninguna se rechaza con la misma causa.
- **«Reparar fases…» lanzada desde un guion no enseña la clave de la regla** (spec 022, tarea T54; RF-022-02, RF-022-05; hallazgo A-8; UI-08). El rechazo «la regla cambió entre calcular y crear» nombraba el parámetro (`res.phases.phs_001.min_width_m`); ahora dice el rótulo del campo del diálogo («Ancho mínimo (m)»), en los dos idiomas.
- **Los avances avisan de los bancos sin berma comunicada y de las curvas de revuelta sobre relleno** (spec 022, tarea T51; RF-022-21; hallazgo A-1 de la verificación única). Las comprobaciones de la accesibilidad de las pistas existían como funciones y el cálculo de los avances no las pedía, así que con pistas sobre el MDT de un avance ningún avance daba «banco sin berma comunicada» ni «curva sobre relleno». Ahora, si el MDT de un avance tiene **pistas al día y su accesibilidad al día** (hecha sobre «el MDT del avance con pistas»), «Calcular» y el recálculo dan, como hallazgos de ese avance, cada banco sin ningún tramo de berma comunicado y cada curva de radio no mayor que el de revuelta del plan cuya sección queda sobre un relleno o una escombrera del avance o de uno anterior. Sin pistas o sin accesibilidad no hay nada que comprobar. **No se guardan con los avances** (las pistas se apoyan en el MDT que la operación escribe, así que no pueden ser entradas suyas ni se reproducen). Sin cambio en ninguna cifra ni en el rendimiento de los avances sin pistas (la ruta de varios millones de celdas: 20,8 s con y sin esta tarea; con accesibilidad en los cuatro periodos, +0,3 s en las comprobaciones).
- **El aspecto pendiente no se pierde al cambiar el rótulo** (spec 019, tarea T33). Cambiar el rótulo renombra el objeto y la escritura diferida, que buscaba el objeto por su nombre, descartaba sin aviso el color o la transparencia anotados en los 0,5 s anteriores. Ahora lo pendiente se guarda por el identificador del dato y el objeto se busca al escribir.
- **El rótulo no se pierde al marcar la vista obsoleta o al día** (spec 019, tarea T34). Al cambiar un parámetro (la pista, el TIN o el sólido quedaban obsoletos) y recalcular, el Outliner volvía al título original aunque el rótulo seguía guardado. El nombre que Geoblender genera al marcar el estado de un objeto ahora parte del rótulo que le dio la persona. Sin cambio en ninguna cifra, versión ni obsoleto.
- **Vaciar el rótulo devuelve el nombre generado** (spec 019, tarea T36; RF-019-07). Borrar a mano el rótulo del panel «Aspecto» devuelve al Outliner el nombre que genera Geoblender, igual que «Restablecer». Y la lista de áreas decididas dice que el plegado de los menús nativos de la Vista 3D ya está hecho. Sin cambio en ninguna cifra.
- **El aspecto, a la vista; el Outliner, más alto** (spec 019, tarea T38; H3). En Propiedades ▸ Objeto, «Aspecto» va ahora primero y la ficha del elemento (con «Procedencia»), debajo y plegada al empezar; así el aspecto se ve sin desplazar. El Outliner de las disposiciones de Geoblender pasa de ≈ 174 a ≈ 280 px de alto (a 1001 px de ventana) y Propiedades ocupa el resto. Los espacios ya guardados no cambian solos: la revisión de la disposición sube a 3 y Geoblender avisa una vez; «Actualizar la disposición» crea los nuevos. No cambia ningún dato, RF ni cifra.
- **Las etiquetas del panel de aspecto ya no se cortan con «…» a 1,25 y 1,5556** (spec 019, tarea T39; H3, F-9). En Propiedades ▸ Objeto, «Transparencia» salía «Trans…» y «varios valores», «varios valo…» porque la propiedad y su texto de estado («predefinido», «varios valores») compartían una fila en un panel estrecho. Ahora se mide lo que necesita cada uno con la fuente de la interfaz: si caben en una fila, la comparten en proporción a lo que necesitan; si no, el estado va en una línea propia debajo y, en una propiedad cambiada, el botón de volver al predefinido lleva texto («Volver al predefinido»). A 1,0 se ve como antes. Sin cambiar cifras ni requisitos.
- **Conmutar una ventana ya no arrastra a la otra** (spec 019, tarea T40; H3, M11). Con una ventana en Geoblender y otra en Blender (Layout), Ctrl+F10 ida y vuelta en la primera dejaba también la segunda en Geoblender, porque Blender no admite el mismo espacio de trabajo en dos ventanas. Ahora cada ventana conmuta solo ella: no elige un espacio que use otra; si hay otro de Blender libre, va a ese, y si no queda ninguno, se anexa una copia. No cambia ninguna cifra.
- **Detalles menores del H3 de la interfaz** (spec 019, tarea T41): la ficha del elemento muestra el rótulo que le pusiste como nombre (como el Outliner) y el nombre de origen debajo, como dato secundario; la barra lateral dice «No hay ningún objeto activo» cuando no lo hay; tras «Cerrar proyecto» con un elemento del proyecto activo, la pestaña Objeto de Propiedades dice que no hay proyecto y ofrece crear o abrir uno, en vez de quedar vacía; y «Ajustes de Blender…» explica por qué no se abre (los espacios de Blender están en uso en otras ventanas o marcados como de Geoblender) y qué hacer. Sin cambios en cifras ni en el proyecto.
- **Los avisos del panel Proyecto ya no se cortan y caducan** (spec 019, tarea T42; H3b-1). En la barra N ▸ Proyecto, un aviso largo (p. ej. «No hay ninguna operación registrada del tipo …») salía cortado con «…» en medio; ahora se parte en las líneas que caben a cualquier escala y se retira solo a los 15 s, como los de la barra de estado (sigue en el registro técnico). Lo mismo para «No hay ningún proyecto abierto» en una barra estrecha.
- **Conmutar, copias y ajustes de Blender** (spec 019, tareas T43 a T47; H3b-2 a H3b-6). El modo Geoblender/Blender es por ventana: Ctrl+F10 solo conmuta la ventana donde se pulsa. La copia «Geoblender.001» que anexa la vuelta cuando otra ventana usa el principal se retira, con sus pantallas, cuando nadie la usa (solo lo que anexó el conmutador). La fila de cada propiedad del panel «Aspecto» no cambia de alto ni de sitio al cambiar el valor. «Ajustes de Blender…» repetida avisa de que la ventana ya está abierta en vez de abrir otra. El aviso de la disposición anterior lo dice con palabras, sin «▾ ▸». Sin cambiar cifras ni requisitos.
- **El desfase de las bancadas de la corta ya no rechaza con aviso anillos con distancias distintas y un cuello estrecho** (spec 018, T09d, DIFF-018k, pedido por Samuel el 24/11/2026; cambia un criterio de verificación, no una cifra minera): la comprobación del desfase exigía a cada punto estar a la distancia de cada arista también por el lado interior de esa arista, y un anillo con dos distancias (la roseta) y un cuello más estrecho que la mayor salía «no verificado» sin que le faltase nada. Ahora cuenta solo el lado hacia el que se desplaza la polilínea; una arista que queda más cerca de lo debido por ese lado se sigue rechazando con el banco, el lugar y el defecto. 120 de 120 anillos de prueba con dos distancias de roseta (antes, varios se rechazaban) y 80 de 80 con distancias de 6 a 11 m salen verificados. Queda un límite conocido: con distancias de 0,5 a 12 m en el mismo anillo y un cuello, 8 de 80 se rechazan (con aviso, nunca en silencio). El tiempo no cambia (la corta de 40 bancos, 6,3 s antes y después).

- **Los detalles bajos del H3 de la corta por bancos** (spec 018, T40e; hallazgos H3-5 a H3-8 y una observación; no cambian ninguna cifra minera ni ningún requisito): «Expandir banco…» ya no enseña
  en rojo «Inclinación de la cara 60,00° (perfil: 60,00°)» cuando no hay desviación que se vea (el desfase la deja a una millonésima de grado; lo mismo con la berma); «Línea de cielo…» y «Superficie y
  sólido…» piden la corta en una **lista** de las cortas calculadas de la versión (con la del objeto seleccionado ya elegida) y no en un campo de texto vacío; el objeto del TIN y el del sólido se
  llaman como la corta («TIN de la corta Corta E1 · V01») y no con el nombre de su dato («corta_e1»); el rechazo de un banco fijado escribe las coordenadas con el formato de las demás cifras
  («x = 700185,7, y = 4400290»), no con punto en español; en la vista previa, el nombre de la flecha de la roseta que mira al oeste termina en su punta y ya no se salta por pisar al de la que mira
  al este; y la vista previa de antes de calcular dice «inicios de rampa en un punto: 0, rampas que parten de la línea de un banco (el fondo es el banco 0): 1» cuando la rampa parte del fondo, en vez
  de «inicios de rampa: 0».
- **Un banco fijado que coincide con la cresta del banco vecino se rechaza con el banco, el lugar y qué hacer** (spec 018, T40b; hallazgo H3-1): «Nueva corta…» con la capa de «Expandir banco…» de la propia
  corta como banco fijado pasaba la comprobación de cortes (la línea coincidía, sin cortarla) y fallaba al calcular la superficie con «las aristas obligatorias … se cruzan», sin banco ni lugar.
  Ahora un banco fijado a menos de 1 mm de la cresta o del pie vecinos no deja sitio (RF-018-24) y se rechaza con los dos bancos, el lugar y la forma de arreglarlo (separarlo al menos la berma o fijar otro
  banco); la línea del usuario no se mueve. No cambia ninguna cifra minera.
- **«Cambiar parámetro…» de una roseta de taludes, de una definición de rampa y de un valor por sector de una corta pasa por las reglas de crearlos** (spec 018, T41; hallazgo F-1): se escribían
  con la sola comprobación de tipo y rango. Ahora una roseta sin huecos ni solapes de azimut (con todos sus valores), la pendiente de una rampa dentro de la máxima del perfil de pista
  elegido (`g ≤ pd`) y, por sector, el perfil de la misma altura y ancla que el base, el mismo número de bancos por berma y una roseta que existe, se comprueban **antes de escribir** y
  sin escribir nada, nombrando la roseta, la rampa o la corta, el campo y el valor. Con el ámbito proyecto también en la roseta y la rampa. Como consecuencia, un azimut de una roseta
  ya no se mueve de uno en uno con «Cambiar parámetro…» (cada paso dejaría un hueco o un solape).
- Las cifras de una pista **ya no llevan ruido de coma flotante**: una pista cuya rasante sigue el terreno a la última cifra enseñaba en la barra N «Relleno de la
  sección = 3,41e-13 m³», «Mayor altura de terraplén = 1,42e-14 m» y «Volumen neto = −3,41e-13 m³», que se leen como un fallo; ahora el corte y el relleno de
  la sección y del borde, el neto, las alturas máximas y la pared valen **0** cuando están por debajo de la exactitud de esas cifras (10⁻⁹ m, m² y m³) y, si no,
  son la suma exacta de lo que mueve la pista: la misma que da la cubicación entre la partida y la pista. Solo cambia en las cifras de la pista (cómo se escribe
  cualquier otra cifra del proyecto no cambia). Además, «Pista…» en «Sobre un eje» y en «Eje 3D» con la **Línea de la capa** vacía lo dice el propio diálogo
  («Escriba el nombre o el número (fid) de la línea de la capa que es el eje de la pista»), en su idioma, y no el error del cálculo con la clave interna del
  campo. Y ya se leen enteros, sin «…» en medio, los nombres de los campos que se cortaban a 1920 px (el de la altura máxima de desmonte y terraplén, el del peso
  del movimiento de tierras y el del área mínima de un tramo de berma, ahora más cortos y con la misma descripción), las filas de las listas de la accesibilidad
  (el texto en su fila y el botón **Ir a** debajo) y la frase de «Descartar…» que dice qué pasa con lo que se apoyaba (partida en dos líneas, con el mismo texto).
  Ninguna cifra ni ningún cálculo cambian (spec 017; lo vio el H3, hallazgos H3-2, H3-5 y H3-7).
- El aviso de que la calzada de una pista **pasa de la altura máxima de desmonte y terraplén** dice ahora «el desmonte o el terraplén de alguna celda de la calzada» y no
  «del eje»: es lo que mide el grabado (la altura de cada celda de la calzada, que en una ladera llega a ser mayor que la del eje, y solo en «Trazar»). El cálculo no cambia
  (spec 017).
- El diálogo de «Calcular» de «Pista…», de «Proponer el trazado…» y de «Accesibilidad de las pistas…» **cabe en la ventana y «Crear» (o «Confirmar y
  crear») se ve sin bajar el diálogo**, también con muchos avisos: de cada tipo de aviso enseña **hasta 3** y una línea en ámbar «… y 22 avisos como éste
  (en el informe)» con los que faltan (una rampa de 13 curvas daba un aviso de radio por vértice, y con los de la calzada y los de las restricciones el
  resumen pasaba de la ventana de 1001 px), y el resumen no pasa de **32 filas**: quedan las cifras, la confirmación, las alertas y, si hay sitio, las
  notas, y una línea dice cuántas líneas faltan; en la accesibilidad se descuentan las filas de sus tres listas. El informe de la operación que se guarda
  al crear lleva **todos** los avisos (de cada curva, su vértice, su radio y su lugar) y el informe de la orden lleva el resumen entero; el botón sigue
  diciendo cuántos avisos hay de verdad. Y con la **pendiente media por encima de pm** el diálogo tiene **un solo aviso** —la media, el límite, los
  tramos más empinados con su abscisa y su lugar y que el botón que crea la pista la confirma—, no el de la confirmación y, aparte, el de los tramos;
  lo mismo en «Proponer el trazado…» (que solo avisa) y con la calzada fuera de su rasante cuando es un solo grupo de celdas. La plataforma, los
  acopios y el contrafuerte no cambian. Solo cambia lo que se enseña: ninguna cifra ni ningún cálculo cambian (spec 017; lo vio el H3, hallazgos H3-4 y
  H3-6; sin verlo todavía en pantalla).
- La vista previa de una pista, de una plataforma, de las marcas de una detección de acopios y de un contrafuerte **dibuja sobre su superficie de
  partida**, también cuando es la que deja otra entidad (la de una plataforma, la de otra pista…), y su leyenda dice cuál es («Sobre la superficie
  «des_psf_p1»»); si no se puede leer, dibuja sobre la rejilla más reciente del proyecto y **la leyenda lo dice** («No se pudo leer la superficie
  de partida «…»: se usa la rejilla más reciente»). Antes, con una partida de ese tipo dibujaba sobre la última rejilla del proyecto y la leyenda
  nombraba otra superficie que el texto de arriba; lo mismo valía para las vistas previas de las envolventes y de la cantera, que ahora dibujan sobre
  la superficie que se elige aunque no sea una rejilla del proyecto. Y los nombres de la rasante de una pista (el origen, el destino y cada tramo,
  con su cota y su pendiente) **ya no se escriben unos sobre otros** al alejar la vista: se escriben primero el origen, el destino y el tramo más
  empinado, y los demás aparecen al acercarse. Solo cambia lo que se ve: ninguna cifra ni ningún cálculo cambian (spec 017; lo vio el H3, hallazgos
  H3-1 y H3-3).
- En la vista, el objeto de una entidad de diseño (la plataforma de la 015, la pista de la 017 y, por prudencia, la detección de acopios de la 016)
  cuya cota cambia sin cambiar su huella ya se marca «no al día», y **Refrescar** lo regenera con la cota nueva. Antes, si solo cambiaba la cota
  de una plataforma o de una pista y se recalculaba, la vista no lo marcaba «no al día» ni Refrescar lo regeneraba: había que volver a cargarlo con
  **Cargar en la vista** para ver la cota nueva. Lo que ya estaba cargado antes de esta versión no se compara hasta que se vuelve a cargar. Solo
  cambia lo que se ve: ninguna cifra ni ningún dato del proyecto cambian (spec 010; lo encontró la spec 017).
- Un cálculo en segundo plano cuyo Blender muere justo cuando avisa de su avance termina como
  «padre perdido» (código 4, con su motivo en el registro del trabajo), igual que el que lo
  descubre al vigilar su entrada; antes, de vez en cuando, salía con una excepción no capturada
  (código 1) en el registro. En los dos casos termina en menos de 5 s (spec 004).
- En Diseño ▸ Parámetros ▸ Sectores de diseño…, «Declarar de nuevo desde una capa…» deja en la
  misma ventana, sin cerrarla, los sectores nuevos, el talud que vuelve a su sector, «Parámetros
  sin sector» con los valores de los sectores que ya no existen y lo que dice la declaración
  («Sectores declarados: …»); antes la ventana seguía enseñando los sectores de antes hasta
  cerrarla y abrirla otra vez. Ningún cálculo ni cifra cambia (spec 013).
- En Diseño ▸ «Envolventes y escalonado…», la «Superficie» de las semillas y la «Superficie de
  partida» del escalonado proponen el terreno: el MDT o el TIN seleccionado en la vista; con una
  superficie de diseño seleccionada, la de partida con que se hizo; sin selección, la primera
  superficie de la lista que no es una envolvente, unas bermas ni una superficie de diseño. Antes
  proponían la primera de la lista, que con un diseño en el proyecto era la rejilla de sus bermas.
  La lista sigue ofreciéndolas todas y ningún cálculo ni cifra cambia (spec 013).
- En Diseño ▸ «Vista previa de semillas, dominios y restricciones», la «Superficie» de las semillas
  propone el terreno, como «Envolventes y escalonado…»; antes proponía la primera de la lista, que
  con un diseño en el proyecto era la rejilla de sus bermas. La lista sigue ofreciéndolas todas y
  ningún cálculo ni cifra cambia (spec 013).
- En Diseño ▸ Parámetros ▸ Sectores de diseño…, «Parámetros sin sector» ya no lista el valor por
  defecto sin valor que el proyecto registra cuando una operación lee el talud de un sector («— ·
  valor por defecto de Geoblender»): no hay nada que declarar de nuevo. Los valores que decidió una
  persona se siguen listando y nada se borra. Ningún cálculo ni cifra cambia (spec 013).
