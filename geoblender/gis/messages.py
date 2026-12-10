# SPDX-License-Identifier: GPL-3.0-or-later
"""Mensajes de topografía (spec 006; plan 006 §5.1 y §5.5; constitución, principio 10).

Cada error o aviso que ``gis`` puede mostrar tiene un **código** estable en inglés con el
prefijo ``gis.`` (``"gis.step_invalid"``), un ``msgid`` en inglés (también su versión
inglesa) y su texto en español, con marcadores de ``str.format`` (``{file}``) con nombre en
inglés, los mismos en los dos. El texto nombra el objeto, el campo y el valor, y dice qué
hacer (los ejemplos del plan §5.5 salen tal cual); el marcador ``{value}`` es siempre el
valor que se rechaza o se avisa (el ``value`` de :class:`GisError`).

- :class:`Message`: un mensaje del catálogo (``severity``: ``"error"`` o ``"warning"``);
  :data:`CATALOG`, todos; :data:`MESSAGES`, por código.
- :data:`CATALOG_ES`: ``msgid`` → español, para ``core.i18n.install`` al registrar.
- :func:`render`: el texto de un código con sus valores, en español o en inglés
  (:func:`format_value`, cada valor).
- :class:`GisError`: el error para el usuario, con código, ``msgid``, valores (JSON),
  objeto, campo y valor (un ``GeoblenderError``).

Las coordenadas y las cotas de un mensaje llegan ya escritas como texto
(``core.i18n.format_number`` y ``format_xyz``: coma decimal y espacio fino de miles); los
demás números, como números, y :func:`render` los escribe en el formato del idioma. Las
tareas siguientes de la 006 añaden aquí los códigos que necesiten.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from ..core.errors import GeoblenderError
from ..core.i18n import LANGUAGES

type JsonScalar = str | int | float | bool | None

MISSING_VALUE = "?"
"""Lo que se ve en lugar de un valor que falta (nunca el marcador ``{…}``)."""

SEVERITIES = ("error", "warning")


@dataclass(frozen=True, slots=True)
class Message:
    """Un mensaje del catálogo: código ``gis.*``, ``msgid`` en inglés, texto en español y
    gravedad (``"error"``: se lanza como :class:`GisError`; ``"warning"``: se informa y,
    si la spec lo pide, se confirma)."""

    code: str
    msgid: str
    es: str
    severity: str = "error"


CATALOG: tuple[Message, ...] = (
    # Rejilla y volumen (RF-006-01 a RF-006-03) ------------------------------------------
    Message(
        "gis.step_invalid",
        "Grid step {value} m is not valid: it must be a multiple of 0.5 m between 0.5 and "
        "5 m.",
        "El paso de rejilla {value} m no es válido: debe ser múltiplo de 0,5 m entre 0,5 y "
        "5 m.",
    ),
    Message(
        "gis.window_not_aligned",
        "Edge {edge} = {value} m of the work window is not a multiple of {unit} m, the "
        "alignment unit of grid step {step} m: change the project's work window so that it "
        "is aligned again.",
        "El borde {edge} = {value} m de la ventana de trabajo no es múltiplo de {unit} m, la "
        "unidad de alineación del paso de rejilla {step} m: cambie la ventana de trabajo del "
        "proyecto para que se vuelva a alinear.",
    ),
    Message(
        "gis.grid_mismatch",
        "Surfaces «{upper}» and «{lower}» are not on the same grid ({detail}): bring both "
        "to the project grid first.",
        "Las superficies «{upper}» y «{lower}» no están en la misma rejilla ({detail}): "
        "llévelas antes a la rejilla del proyecto.",
    ),
    # Remuestreo (RF-006-11, RF-006-30) -------------------------------------------------
    Message(
        "gis.classes_not_integer",
        "Class grid «{source}»: {value} is not a whole-number class code. Elevations are "
        "resampled with the area-weighted mean or the bilinear interpolation.",
        "Rejilla de clases «{source}»: {value} no es un código de clase entero. Las cotas se "
        "remuestrean con la media ponderada por área o con la interpolación bilineal.",
    ),
    # CRS y datum vertical (RF-006-04 a RF-006-07, RF-006-31) ----------------------------
    Message(
        "gis.crs_undeclared",
        "«{source}» does not declare its horizontal CRS: declare it before importing it "
        "(the project's is not assumed).",
        "«{source}» no declara su CRS horizontal: declárelo antes de importarlo (no se "
        "supone el del proyecto).",
    ),
    Message(
        "gis.vertical_undeclared",
        "«{source}» does not declare its vertical datum: declare it before importing it "
        "(the project's is not assumed).",
        "«{source}» no declara su datum vertical: declárelo antes de importarlo (no se "
        "supone el del proyecto).",
    ),
    Message(
        "gis.transform_unknown_accuracy",
        "There is no transformation of known accuracy from {source_crs} to {target_crs}: "
        "«{source}» has not been imported.",
        "No hay una transformación de precisión conocida de {source_crs} a {target_crs}: "
        "«{source}» no se ha importado.",
    ),
    Message(
        "gis.coordinates_unknown_accuracy",
        "There is no transformation of known accuracy from {source_crs} to {target_crs}: "
        "the coordinates have not been transformed.",
        "No hay una transformación de precisión conocida de {source_crs} a {target_crs}: "
        "las coordenadas no se han transformado.",
    ),
    Message(
        "gis.crs_catalog_mismatch",
        "The definition of {crs} in the coordinate transformation library differs from "
        "the one in Geoblender's catalog: transformations are disabled.",
        "La definición de {crs} en la biblioteca de transformación de coordenadas difiere "
        "de la del catálogo de Geoblender: las transformaciones quedan desactivadas.",
    ),
    Message(
        "gis.crs_service_version",
        "Coordinate transformations are disabled: Blender loaded pyproj {found} and "
        "Geoblender needs {expected} (another extension may have brought its own). The "
        "rest of Geoblender works normally.",
        "Las transformaciones de coordenadas están desactivadas: Blender cargó pyproj "
        "{found} y Geoblender necesita {expected} (otra extensión puede haber traído la "
        "suya). El resto de Geoblender funciona con normalidad.",
    ),
    Message(
        "gis.crs_service_broken",
        "Coordinate transformations are disabled: {detail}. The rest of Geoblender works "
        "normally.",
        "Las transformaciones de coordenadas están desactivadas: {detail}. El resto de "
        "Geoblender funciona con normalidad.",
    ),
    # Importar un MDT (RF-006-08, RF-006-09) ---------------------------------------------
    Message(
        "gis.tiff_compression_unsupported",
        "DTM «{file}»: compression {name} (code {value}) is not supported. Save it in "
        "QGIS with DEFLATE or LZW compression and import it again.",
        "MDT «{file}»: compresión {name} (código {value}) no admitida. Guárdelo en QGIS "
        "con compresión DEFLATE o LZW y vuelva a importarlo.",
    ),
    Message(
        "gis.raster_dtype_unsupported",
        "DTM «{file}»: data type {value} is not supported (integers of 8 to 32 bits and "
        "floats of 32 and 64 bits are). Convert it to Float32 in QGIS and import it "
        "again.",
        "MDT «{file}»: el tipo de dato {value} no se admite (sí los enteros de 8 a 32 bits "
        "y los flotantes de 32 y 64 bits). Conviértalo a Float32 en QGIS y vuelva a "
        "importarlo.",
    ),
    Message(
        "gis.raster_bands_unsupported",
        "DTM «{file}»: it has {value} bands and only single-band rasters are imported. "
        "Save the elevation band alone in QGIS and import it again.",
        "MDT «{file}»: tiene {value} bandas y solo se importan rásteres de una banda. "
        "Guarde en QGIS solo la banda de cotas y vuelva a importarlo.",
    ),
    Message(
        "gis.raster_rotated",
        "DTM «{file}»: its georeferencing is rotated or sheared ({value}). Warp it in QGIS "
        "to a north-up grid and import it again.",
        "MDT «{file}»: su georreferencia está girada o cizallada ({value}). Remuestréelo "
        "en QGIS a una rejilla orientada al norte y vuelva a importarlo.",
    ),
    Message(
        "gis.raster_scale_offset",
        "DTM «{file}»: its values have scale {scale} and offset {offset}. Save the real "
        "elevations in QGIS, without scale or offset, and import it again.",
        "MDT «{file}»: sus valores tienen escala {scale} y offset {offset}. Guarde en QGIS "
        "las cotas reales, sin escala ni offset, y vuelva a importarlo.",
    ),
    Message(
        "gis.raster_too_large",
        "DTM «{file}»: it has {value} cells and the limit is {limit}. Clip it in QGIS to "
        "the work area and import it again.",
        "MDT «{file}»: tiene {value} celdas y el límite es {limit}. Recórtelo en QGIS a la "
        "zona de trabajo y vuelva a importarlo.",
    ),
    Message(
        "gis.raster_empty",
        "DTM «{file}»: it has no cell with data.",
        "MDT «{file}»: no tiene ninguna celda con dato.",
    ),
    Message(
        "gis.raster_not_georeferenced",
        "DTM «{file}»: it has no georeferencing (ModelPixelScale and ModelTiepoint, or "
        "ModelTransformation). Georeference it in QGIS and import it again.",
        "MDT «{file}»: no tiene georreferencia (ModelPixelScale y ModelTiepoint, o "
        "ModelTransformation). Georreferéncielo en QGIS y vuelva a importarlo.",
    ),
    Message(
        "gis.raster_crs_unsupported",
        "DTM «{file}»: its CRS {value} is not in Geoblender's catalog (projected CRS in "
        "metres). Reproject it in QGIS to a CRS of the catalog (e.g. EPSG:25830) and import "
        "it again.",
        "MDT «{file}»: su CRS {value} no está en el catálogo de Geoblender (CRS proyectados "
        "en metros). Reproyéctelo en QGIS a un CRS del catálogo (p. ej. EPSG:25830) y "
        "vuelva a importarlo.",
    ),
    Message(
        "gis.raster_vertical_unsupported",
        "DTM «{file}»: its vertical CRS {value} is not in Geoblender's catalog. Convert its "
        "elevations in QGIS to a vertical datum of the catalog (e.g. EPSG:5782, Alicante "
        "height) and import it again.",
        "MDT «{file}»: su CRS vertical {value} no está en el catálogo de Geoblender. "
        "Convierta sus cotas en QGIS a un datum vertical del catálogo (p. ej. EPSG:5782, "
        "altitud de Alicante) y vuelva a importarlo.",
    ),
    Message(
        "gis.tiff_invalid",
        "DTM «{file}»: it is not a GeoTIFF that can be read ({detail}). Open it in QGIS, "
        "save it as GeoTIFF and import it again.",
        "MDT «{file}»: no es un GeoTIFF que se pueda leer ({detail}). Ábralo en QGIS, "
        "guárdelo como GeoTIFF y vuelva a importarlo.",
    ),
    Message(
        "gis.tiff_feature_unsupported",
        "DTM «{file}»: {feature} = {value} is not supported. Save it in QGIS as a "
        "single-band GeoTIFF, north-up and in metres, with DEFLATE or LZW compression, and "
        "import it again.",
        "MDT «{file}»: {feature} = {value} no se admite. Guárdelo en QGIS como GeoTIFF de "
        "una banda, orientado al norte y en metros, con compresión DEFLATE o LZW, y vuelva "
        "a importarlo.",
    ),
    Message(
        "gis.tiff_block_corrupt",
        "DTM «{file}»: block {block} of {blocks} is damaged ({detail}). Save it again in "
        "QGIS and import it again.",
        "MDT «{file}»: el bloque {block} de {blocks} está dañado ({detail}). Vuelva a "
        "guardarlo en QGIS y a importarlo.",
    ),
    Message(
        "gis.crs_user_defined",
        "DTM «{file}» defines its CRS with its own parameters, without an EPSG code: "
        "declare its CRS when importing it.",
        "El MDT «{file}» define su CRS con parámetros propios, sin código EPSG: declare su "
        "CRS al importarlo.",
        "warning",
    ),
    Message(
        "gis.asc_header_invalid",
        "DTM «{file}»: its ESRI ASCII Grid header is not valid ({detail}). Correct it "
        "(ncols, nrows, xllcorner or xllcenter, yllcorner or yllcenter, cellsize or dx and "
        "dy, and NODATA_value if there is one) or save it again from QGIS, and import it "
        "again.",
        "MDT «{file}»: su cabecera de ESRI ASCII Grid no es válida ({detail}). Corríjala "
        "(ncols, nrows, xllcorner o xllcenter, yllcorner o yllcenter, cellsize o dx y dy, y "
        "NODATA_value si lo hay) o vuelva a guardarlo desde QGIS, y vuelva a importarlo.",
    ),
    Message(
        "gis.asc_value_count",
        "DTM «{file}»: it has {value} values and its header asks for {expected} (ncols "
        "{ncols} × nrows {nrows}). Check that the file is complete, export it again and "
        "import it again.",
        "MDT «{file}»: tiene {value} valores y su cabecera pide {expected} (ncols {ncols} × "
        "nrows {nrows}). Compruebe que el fichero está completo, vuelva a exportarlo y a "
        "importarlo.",
    ),
    Message(
        "gis.asc_value_invalid",
        "DTM «{file}», row {row}, column {column} from the north-west corner: «{value}» is "
        "not a number. Correct that value (with a decimal point) or export the file again, "
        "and import it again.",
        "MDT «{file}», fila {row}, columna {column} desde la esquina noroeste: «{value}» no "
        "es un número. Corrija ese valor (con punto decimal) o vuelva a exportar el fichero, "
        "y vuelva a importarlo.",
    ),
    Message(
        "gis.prj_unidentified",
        "The CRS declared by «{prj}» has not been recognised in Geoblender's catalog: "
        "declare the CRS of «{file}» when importing it.",
        "El CRS que declara «{prj}» no se ha reconocido en el catálogo de Geoblender: "
        "declare el CRS de «{file}» al importarlo.",
        "warning",
    ),
    Message(
        "gis.xyz_not_grid",
        "File «{file}» is not a regular grid ({detail}). Import it as points (Topography "
        "▸ Import ▸ Points and breaklines…).",
        "El fichero «{file}» no es una malla regular ({detail}). Impórtelo como puntos "
        "(Topografía ▸ Importar ▸ Puntos y líneas de rotura…).",
    ),
    Message(
        "gis.xyz_line_invalid",
        "DTM «{file}», line {line}: {detail}. Correct it (X, Y and Z on each line, with the "
        "chosen separator and decimal mark) or export the file again, and import it again.",
        "MDT «{file}», línea {line}: {detail}. Corríjala (X, Y y Z en cada línea, con el "
        "separador y el decimal elegidos) o vuelva a exportar el fichero, y vuelva a "
        "importarlo.",
    ),
    Message(
        "gis.pixel_is_point",
        "DTM «{file}» declares PixelIsPoint: its grid has been moved half a cell so that "
        "each cell is an area.",
        "El MDT «{file}» declara PixelIsPoint: su rejilla se ha desplazado medio paso para "
        "que cada celda sea un área.",
        "warning",
    ),
    Message(
        "gis.ellipsoidal_suspected",
        "The median difference with DTM «{dtm}» is {median} m: the elevations may be "
        "ellipsoidal heights (GNSS or drone without geoid). Continue?",
        "La mediana de la diferencia con el MDT «{dtm}» es de {median} m: las cotas pueden "
        "ser alturas elipsoidales (GNSS o dron sin geoide). ¿Continuar?",
        "warning",
    ),
    # Puntos, líneas y capas (RF-006-12) -------------------------------------------------
    Message(
        "gis.value_not_number",
        "Points «{file}», row {row}, column {column} («{header}»): «{value}» is not a "
        "number.",
        "Puntos «{file}», fila {row}, columna {column} («{header}»): «{value}» no es un "
        "número.",
    ),
    Message(
        "gis.value_empty",
        "Points «{file}», row {row}, column {column} («{header}»): it is empty.",
        "Puntos «{file}», fila {row}, columna {column} («{header}»): está vacía.",
    ),
    Message(
        "gis.row_columns",
        "Points «{file}», row {row}: it has {value} columns and {expected} are expected. "
        "Check the separator and the decimal mark chosen.",
        "Puntos «{file}», fila {row}: tiene {value} columnas y se esperan {expected}. "
        "Compruebe el separador y el decimal elegidos.",
    ),
    Message(
        "gis.breakline_no_elevation",
        "Points «{file}», row {row}: this vertex of line «{line}» has no elevation (Z); a "
        "breakline without elevation is not accepted, so the whole line is rejected.",
        "Puntos «{file}», fila {row}: este vértice de la línea «{line}» no tiene cota (Z); "
        "no se acepta una línea de rotura sin cota, así que se rechaza la línea entera.",
    ),
    Message(
        "gis.line_rejected",
        "Points «{file}», row {row}: line «{line}» is rejected whole because its row "
        "{bad_row} is not valid. Correct that row and import the file again.",
        "Puntos «{file}», fila {row}: se rechaza entera la línea «{line}» porque su fila "
        "{bad_row} no es válida. Corrija esa fila y vuelva a importar el fichero.",
    ),
    Message(
        "gis.line_single_point",
        "Points «{file}», row {row}: line «{line}» has a single point; a line needs at "
        "least two.",
        "Puntos «{file}», fila {row}: la línea «{line}» tiene un solo punto; una línea "
        "necesita al menos dos.",
    ),
    Message(
        "gis.m_discarded",
        "Layer «{layer}»: its M values have been discarded.",
        "Capa «{layer}»: se han descartado sus valores M.",
        "warning",
    ),
    Message(
        "gis.gpkg_unreadable",
        "GeoPackage «{file}» cannot be read: {detail}.",
        "No se puede leer el GeoPackage «{file}»: {detail}.",
    ),
    Message(
        "gis.layer_not_found",
        "«{file}» has no feature layer «{value}»: choose one of its layers.",
        "«{file}» no tiene ninguna capa vectorial «{value}»: elija una de sus capas.",
    ),
    Message(
        "gis.layer_geometry_unsupported",
        "Layer «{layer}» of «{file}»: geometry type {value} is not supported (points, lines "
        "and polygons, single or multi-part, 2D or with Z, are). Convert it in QGIS (e.g. "
        "curves with Segmentize) and import it again.",
        "Capa «{layer}» de «{file}»: el tipo de geometría {value} no se admite (sí los "
        "puntos, las líneas y los polígonos, simples o múltiples, 2D o con Z). Conviértala "
        "en QGIS (p. ej. las curvas con Segmentar) y vuelva a importarla.",
    ),
    Message(
        "gis.layer_crs_unsupported",
        "Layer «{layer}» of «{file}»: its CRS {value} is not in Geoblender's catalog "
        "(projected CRS in metres). Reproject it in QGIS to a CRS of the catalog (e.g. "
        "EPSG:25830) and import it again.",
        "Capa «{layer}» de «{file}»: su CRS {value} no está en el catálogo de Geoblender "
        "(CRS proyectados en metros). Reproyéctela en QGIS a un CRS del catálogo (p. ej. "
        "EPSG:25830) y vuelva a importarla.",
    ),
    Message(
        "gis.layer_crs_undeclared",
        "Layer «{layer}» of «{file}» has no EPSG CRS ({value}): declare its CRS when "
        "importing it.",
        "La capa «{layer}» de «{file}» no tiene un CRS EPSG ({value}): declare su CRS al "
        "importarla.",
        "warning",
    ),
    Message(
        "gis.features_without_geometry",
        "Layer «{layer}» of «{file}»: {value} features without geometry (empty or null) have "
        "been skipped.",
        "Capa «{layer}» de «{file}»: se han omitido {value} entidades sin geometría (vacías "
        "o nulas).",
        "warning",
    ),
    Message(
        "gis.feature_geometry_invalid",
        "Layer «{layer}» of «{file}», feature {row}: its geometry cannot be read ({detail}).",
        "Capa «{layer}» de «{file}», entidad {row}: su geometría no se puede leer "
        "({detail}).",
    ),
    Message(
        "gis.feature_srs_mismatch",
        "Layer «{layer}» of «{file}», feature {row}: its geometry declares SRS {value} and "
        "the layer {expected}.",
        "Capa «{layer}» de «{file}», entidad {row}: su geometría declara el SRS {value} y la "
        "capa, el {expected}.",
    ),
    Message(
        "gis.feature_role_mismatch",
        "Layer «{layer}», feature {row}: it is a {value} and only {expected} are imported as "
        "{role}.",
        "Capa «{layer}», entidad {row}: es un {value} y como {role} solo se importan "
        "{expected}.",
    ),
    Message(  # spec 011, T18 (D-32): los atributos de una capa de dominios
        "gis.domain_field_skipped",
        "Layer «{layer}»: field «{value}» ({kind}) is not imported: a domain layer keeps its "
        "text, integer and real fields.",
        "Capa «{layer}»: el campo «{value}» ({kind}) no se importa: una capa de dominios "
        "guarda sus campos de texto, enteros y reales.",
        "warning",
    ),
    Message(  # spec 012, T07 (D-27): los atributos de una capa de entidades
        "gis.feature_field_skipped",
        "Layer «{layer}»: field «{value}» ({kind}) is not imported: a features layer keeps its "
        "text, integer and real fields.",
        "Capa «{layer}»: el campo «{value}» ({kind}) no se importa: una capa de entidades "
        "guarda sus campos de texto, enteros y reales.",
        "warning",
    ),
    Message(
        "gis.feature_without_z",
        "Layer «{layer}», feature {row}: it has no elevation (Z) and a geometry without "
        "elevation is not accepted as {role}.",
        "Capa «{layer}», entidad {row}: no tiene cota (Z) y no se acepta como {role} una "
        "geometría sin cota.",
    ),
    # TIN (RF-006-13, RF-006-14) ---------------------------------------------------------
    Message(
        "gis.breaklines_cross",
        "TIN «{tin}»: breaklines «{first}» and «{second}» cross at ({position}) with "
        "elevations {first_z} m and {second_z} m.",
        "TIN «{tin}»: las líneas de rotura «{first}» y «{second}» se cruzan en "
        "({position}) con cotas {first_z} m y {second_z} m.",
    ),
    Message(
        "gis.breaklines_overlap",
        "TIN «{tin}»: breaklines «{first}» and «{second}» overlap at ({position}) with "
        "elevations {first_z} m and {second_z} m.",
        "TIN «{tin}»: las líneas de rotura «{first}» y «{second}» se solapan en "
        "({position}) con cotas {first_z} m y {second_z} m.",
    ),
    Message(
        "gis.point_on_breakline",
        "TIN «{tin}»: point «{first}» lies on breakline «{second}» at ({position}) with "
        "elevations {first_z} m and {second_z} m.",
        "TIN «{tin}»: el punto «{first}» está sobre la línea de rotura «{second}» en "
        "({position}) con cotas {first_z} m y {second_z} m.",
    ),
    Message(
        "gis.points_conflict",
        "TIN «{tin}»: points «{first}» and «{second}» coincide in plan at ({position}) with "
        "elevations {first_z} m and {second_z} m.",
        "TIN «{tin}»: los puntos «{first}» y «{second}» coinciden en planta en "
        "({position}) con cotas {first_z} m y {second_z} m.",
    ),
    Message(
        "gis.duplicate_conflicts",
        "TIN «{tin}»: {value} pairs of points coincide in plan within {tol_xy} m with "
        "elevations that differ by more than {tol_z} m. Choose how to resolve them: mean, "
        "minimum, maximum, first or cancel.",
        "TIN «{tin}»: {value} parejas de puntos coinciden en planta a ≤ {tol_xy} m con cotas "
        "que difieren más de {tol_z} m. Elija cómo resolverlas: media, mínima, máxima, "
        "primero o cancelar.",
    ),
    Message(
        "gis.duplicates_cancelled",
        "TIN «{tin}» has not been created: {value} pairs of points coincide in plan with "
        "different elevations and you chose to cancel.",
        "No se ha creado el TIN «{tin}»: {value} parejas de puntos coinciden en planta con "
        "cotas distintas y se eligió cancelar.",
    ),
    Message(
        "gis.constraint_conflicts",
        "TIN «{tin}» has not been created: {value} conflicts between breaklines and points "
        "within {tol_xy} m with elevations that differ by more than {tol_z} m. Correct the "
        "lines in their source or choose how to resolve the points, and create it again.",
        "No se ha creado el TIN «{tin}»: {value} conflictos entre líneas de rotura y puntos "
        "a ≤ {tol_xy} m con cotas que difieren más de {tol_z} m. Corrija las líneas en su "
        "fuente o elija cómo resolver los puntos, y vuelva a crearlo.",
    ),
    Message(
        "gis.triangulation_contract",
        "Triangulator {name} did not fulfil its contract: {detail}.",
        "El triangulador {name} no cumplió su contrato: {detail}.",
    ),
    Message(
        "gis.triangulation_input",
        "Triangulator {name} cannot triangulate this data: {detail}.",
        "El triangulador {name} no puede triangular estos datos: {detail}.",
    ),
    # TIN: filtros y fichero (RF-006-13, RF-006-15) ---------------------------------------
    Message(
        "gis.tin_max_edge_invalid",
        "TIN «{tin}»: maximum side length {value} m is not valid: it must be a number of "
        "metres greater than 0.",
        "TIN «{tin}»: el lado máximo {value} m no es válido: debe ser un número de metros "
        "mayor que 0.",
    ),
    Message(
        "gis.tin_empty",
        "TIN «{tin}»: the boundary, the holes and the maximum side length exclude all its "
        "{value} triangles. Check them and create it again.",
        "TIN «{tin}»: el contorno, los huecos y el lado máximo excluyen sus {value} "
        "triángulos. Revíselos y vuelva a crearlo.",
    ),
    Message(
        "gis.grid_tin_empty",
        "TIN «{tin}»: none of the {value} cells with data of the grid forms a triangle (it "
        "takes three of the four cells of a 2 × 2 square). Check the grid's no data.",
        "TIN «{tin}»: ninguna de las {value} celdas con dato de la rejilla forma un triángulo "
        "(hacen falta tres de las cuatro celdas de un cuadro de 2 × 2). Revise el sin dato de "
        "la rejilla.",
    ),
    Message(
        "gis.tin_file_invalid",
        "TIN file «{file}» cannot be read: {detail}. Create the TIN again from its data.",
        "El fichero de TIN «{file}» no se puede leer: {detail}. Vuelva a crear el TIN desde "
        "sus datos.",
    ),
    # TIN desde curvas (RF-006-16, D-6) ---------------------------------------------------
    Message(
        "gis.flat_regions_unresolved",
        "TIN «{tin}»: closed flat areas with no neighbouring elevation remain flat: {value} "
        "({area} m²). They are summits or pits without a spot height, or bays of a contour "
        "at the edge of the TIN: add their spot heights or a boundary and create it again "
        "if they must not stay flat.",
        "TIN «{tin}»: quedan planas zonas cerradas sin cota vecina: {value} ({area} m²). "
        "Son cimas o fondos sin punto acotado, o entrantes de una curva en el borde del "
        "TIN: añada sus puntos acotados o un contorno y vuelva a crearlo si no deben quedar "
        "planas.",
        "warning",
    ),
    # Curvas de nivel (RF-006-18) -------------------------------------------------------
    Message(
        "gis.contours_base_invalid",
        "Contours of «{surface}»: base elevation «{value}» is not a number of metres.",
        "Curvas de «{surface}»: la cota base «{value}» no es un número de metros.",
    ),
    Message(
        "gis.contours_too_many",
        "Contours of «{surface}»: an interval of {interval} m between {low} and {high} m "
        "gives {value} levels, more than {limit}: choose a larger interval.",
        "Curvas de «{surface}»: una equidistancia de {interval} m entre {low} y {high} m da "
        "{value} cotas, más de {limit}: elija una equidistancia mayor.",
    ),
    # Malla de una superficie en la vista (RF-006-21) -----------------------------------
    Message(
        "gis.mesh_invalid",
        "The mesh of «{surface}» is not valid and is not shown as a project surface: "
        "{value} of its {faces} faces face down or are degenerate (the surface has "
        "{reference_faces}) and its volume above {base} m differs from that of the surface "
        "by {difference} m³ ({tolerance} m³ is allowed). Load it into the view again.",
        "La malla de «{surface}» no es válida y no se muestra como superficie del proyecto: "
        "{value} de sus {faces} caras tienen la normal hacia abajo o son degeneradas (la "
        "superficie tiene {reference_faces}) y su volumen sobre la cota {base} m difiere del "
        "de la superficie en {difference} m³ (se admiten {tolerance} m³). Vuelva a cargarla "
        "en la vista.",
    ),
    # Exportar sobre una entrada, en su carpeta o en una de solo lectura (RF-006-10): lo
    # rechaza core.inputs.check_write_target con sus mensajes (RF-008-15; plan §5.6.6).
    # Escribir un GeoTIFF (RF-006-08, RF-006-24) -----------------------------------------
    Message(
        "gis.export_nodata_collision",
        "GeoTIFF «{file}»: {count} cells have an elevation that in float32 is −9999, the "
        "no-data value of GeoTIFF deliverables (the first one, {value} m, in row {row} and "
        "column {column} from the north-west corner). Correct those elevations and export "
        "it again.",
        "GeoTIFF «{file}»: {count} celdas tienen una cota que en float32 es −9999, el sin "
        "dato de los GeoTIFF entregables (la primera, {value} m, en la fila {row} y la "
        "columna {column} desde la esquina noroeste). Corrija esas cotas y vuelva a "
        "exportarlo.",
    ),
    Message(
        "gis.export_value_out_of_range",
        "GeoTIFF «{file}»: {count} cells have an elevation that does not fit in float32, the "
        "type of GeoTIFF deliverables (the first one, {value} m, in row {row} and column "
        "{column} from the north-west corner). Correct those elevations and export it "
        "again.",
        "GeoTIFF «{file}»: {count} celdas tienen una cota que no cabe en float32, el tipo de "
        "los GeoTIFF entregables (la primera, {value} m, en la fila {row} y la columna "
        "{column} desde la esquina noroeste). Corrija esas cotas y vuelva a exportarlo.",
    ),
    Message(
        "gis.raster_target_locked",
        "«{file}» cannot be replaced: another program has it open (e.g. QGIS). Remove the "
        "layer in QGIS or close that program and try again; the previous file is intact.",
        "No se puede sustituir «{file}»: otro programa lo tiene abierto (p. ej. QGIS). "
        "Quite la capa en QGIS o cierre ese programa y vuelva a intentarlo; el fichero "
        "anterior sigue intacto.",
    ),
    Message(
        "gis.raster_write_failed",
        "«{file}» could not be written ({detail}): check that the folder exists, that there "
        "is free space and that you may write in it; no half-written file is left.",
        "No se ha podido escribir «{file}» ({detail}): compruebe que la carpeta existe, que "
        "queda espacio y que tiene permiso de escritura; no ha quedado ningún fichero a "
        "medias.",
    ),
    # Procedencia (plan §5.6.3, T41) -------------------------------------------------------
    Message(
        "gis.dataset_name_invalid",
        "The name «{value}» cannot name a dataset: write at least one letter or digit.",
        "El nombre «{value}» no sirve para nombrar un dato: escriba al menos una letra o una "
        "cifra.",
    ),
    # Resultados en el proyecto (plan §5.6.4 y §5.6.5, T42) ----------------------------------
    Message(
        "gis.output_target_taken",
        "«{value}» is already in the project and does not belong to the dataset «{name}» (a "
        "leftover of an interrupted operation or a layer of another program): give the "
        "result another name; nothing has been written.",
        "Ya hay «{value}» en el proyecto y no es del dato «{name}» (un resto de una operación "
        "interrumpida o una capa de otro programa): dé otro nombre al resultado; no se ha "
        "escrito nada.",
    ),
    Message(
        "gis.output_copy_mismatch",
        "The copy of «{file}» in the project does not match the fingerprint of the job "
        "({detail}): nothing has been written; run the operation again.",
        "La copia de «{file}» en el proyecto no coincide con la huella del trabajo ({detail}): "
        "no se ha escrito nada; repita la operación.",
    ),
    Message(
        "gis.dataset_unknown",
        "There is no topography dataset «{value}» in the project.",
        "No hay ningún dato de topografía «{value}» en el proyecto.",
    ),
    Message(
        "gis.dataset_file_missing",
        "The file «{file}» of the dataset «{name}» is missing from the project: compute it or "
        "import it again.",
        "Falta en el proyecto el fichero «{file}» del dato «{name}»: vuelva a calcularlo o a "
        "importarlo.",
    ),
    # La vista (RF-006-19, principio 6, T27) ------------------------------------------------
    Message(
        "gis.view_references_mismatch",
        "«{name}»: it is in {value} and the project in {expected}, and the view does not "
        "transform coordinates: show what was computed from it in the project references "
        "(the resampled grid, the TIN).",
        "«{name}»: está en {value} y el proyecto en {expected}, y la vista no transforma "
        "coordenadas: muestre lo calculado a partir de él en las referencias del proyecto (la "
        "rejilla remuestreada, el TIN).",
    ),
    # Las órdenes de un MDT (T28; RF-006-04, RF-006-09; plan §5.3.5) ------------------------
    Message(
        "gis.dtm_format_unsupported",
        "DTM «{file}»: the extension «{value}» is not a supported format (GeoTIFF .tif or "
        ".tiff, ESRI ASCII Grid .asc or regular-grid XYZ .xyz).",
        "MDT «{file}»: la extensión «{value}» no es de un formato admitido (GeoTIFF .tif o "
        ".tiff, ESRI ASCII Grid .asc o XYZ en malla .xyz).",
    ),
    Message(
        "gis.crs_text_invalid",
        "«{value}» is not a horizontal CRS of Geoblender's catalog: write its EPSG code, such "
        "as EPSG:25830, or leave it empty to use the one the file declares.",
        "«{value}» no es un CRS horizontal del catálogo de Geoblender: escriba su código EPSG, "
        "como EPSG:25830, o déjelo vacío para usar el que declara el fichero.",
    ),
    # Puntos, capas y TIN (T29; RF-006-12, RF-006-13, RF-006-17; plan §5.3.5) --------------
    Message(
        "gis.survey_empty",
        "«{name}»: nothing could be imported from «{file}» ({rejected} rows or features "
        "rejected). Check the columns, the separator and the decimal mark, or the layer and "
        "its role.",
        "«{name}»: no se ha podido importar nada de «{file}» ({rejected} filas o entidades "
        "rechazadas). Compruebe las columnas, el separador y el decimal, o la capa y su papel.",
    ),
    Message(
        "gis.tin_project_closed",
        "TIN «{tin}»: the project «{value}» is no longer open; create the TIN again.",
        "TIN «{tin}»: el proyecto «{value}» ya no está abierto; vuelva a crear el TIN.",
    ),
    Message(
        "gis.surface_references_mismatch",
        "«{name}»: it is in {value} and the project in {expected}: bring it first to the "
        "project grid (Project grid from a DTM…) and convert that one.",
        "«{name}»: está en {value} y el proyecto en {expected}: llévelo antes a la rejilla del "
        "proyecto (Rejilla de proyecto desde un MDT…) y convierta esa.",
    ),
    # Exportar (RF-006-24, RF-006-25; plan §5.6.6; T31) -----------------------------------
    Message(
        "gis.export_target_exists",
        "«{file}» already exists: confirm that it is replaced or choose another name; nothing "
        "has been written.",
        "Ya existe «{file}»: confirme que se sustituye o elija otro nombre; no se ha escrito "
        "nada.",
    ),
    Message(
        "gis.export_inside_project",
        "«{file}» is inside the project «{project}» but not in its exports folder: export to "
        "exports/ or outside the project; nothing has been written.",
        "«{file}» está dentro del proyecto «{project}» pero no en su carpeta de entregables: "
        "exporte a exports/ o fuera del proyecto; no se ha escrito nada.",
    ),
    Message(
        "gis.export_references_mismatch",
        "«{name}»: it is in {value} and the project in {expected}, and a deliverable goes in "
        "the project references: export what was computed from it (the resampled grid, the "
        "TIN, its contour lines); nothing has been written.",
        "«{name}»: está en {value} y el proyecto en {expected}, y un entregable va en las "
        "referencias del proyecto: exporte lo calculado a partir de él (la rejilla "
        "remuestreada, el TIN, sus curvas); no se ha escrito nada.",
    ),
    Message(
        "gis.export_extension_invalid",
        "«{file}»: a {format} deliverable has the extension {expected}, not «{value}»; nothing "
        "has been written.",
        "«{file}»: un entregable {format} lleva la extensión {expected}, no «{value}»; no se ha "
        "escrito nada.",
    ),
    # Perfiles (spec 028: RF-028-02 y RF-028-03) ---------------------------------------
    Message(
        "gis.profile_trace_too_few_vertices",
        "Layer «{layer}», line {row}: the trace has {value} distinct vertex(es) and a profile "
        "needs at least two in different places; no profile has been created.",
        "Capa «{layer}», línea {row}: la traza tiene {value} vértice(s) distinto(s) y un perfil "
        "necesita al menos dos en sitios distintos; no se ha creado el perfil.",
    ),
    Message(
        "gis.profile_trace_repeated_vertex",
        "Layer «{layer}», line {row}: vertex {value} ({xy}) repeats the previous one; remove "
        "the repeated vertex and ask for the profile again.",
        "Capa «{layer}», línea {row}: el vértice {value} ({xy}) repite el anterior; quite el "
        "vértice repetido y vuelva a pedir el perfil.",
    ),
    Message(
        "gis.profile_trace_outside_window",
        "Layer «{layer}», line {row}: the trace ({value}) lies entirely outside the work "
        "window ({window}); choose a line inside it.",
        "Capa «{layer}», línea {row}: la traza ({value}) queda entera fuera de la ventana de "
        "trabajo ({window}); elija una línea dentro de ella.",
    ),
    Message(
        "gis.profile_crs_mismatch",
        "Surfaces «{first}» and «{name}» are not in the same CRS or datum ({detail}): a "
        "profile does not mix them; choose surfaces in the project's references.",
        "Las superficies «{first}» y «{name}» no están en el mismo CRS o datum ({detail}): un "
        "perfil no las mezcla; elija superficies en las referencias del proyecto.",
    ),
    Message(
        "gis.profile_surface_crs_undeclared",
        "Surface «{name}» does not declare its CRS or its vertical datum: the project's is not "
        "assumed; compute or import it again.",
        "La superficie «{name}» no declara su CRS o su datum vertical: no se supone el del "
        "proyecto; vuelva a calcularla o a importarla.",
    ),
    # Serie de perfiles desde un eje (spec 028: RF-028-08) ------------------------------
    Message(
        "gis.profile_series_step_too_long",
        "Profile series: the step {value} m is longer than the axis ({length} m); choose a "
        "step of {length} m or less; no series has been created.",
        "Serie de perfiles: el paso {value} m es mayor que la longitud del eje ({length} m); "
        "elija un paso de {length} m o menor; no se ha creado la serie.",
    ),
    Message(
        "gis.profile_series_start_outside_axis",
        "Profile series: the start chainage {value} m is outside the axis (0 to {length} m); "
        "choose one inside it; no series has been created.",
        "Serie de perfiles: la abscisa inicial {value} m queda fuera del eje (de 0 a {length} "
        "m); elija una dentro de él; no se ha creado la serie.",
    ),
    Message(
        "gis.profile_series_crossings",
        "Profile series: cross sections {value} cross within their half-width (a tight curve "
        "of the axis); none has been trimmed or moved: shorten the half-widths or lengthen "
        "the step if they must not touch.",
        "Serie de perfiles: los transversales {value} se cortan dentro de su semiancho (una "
        "curva cerrada del eje); no se ha recortado ni movido ninguno: acorte los semianchos "
        "o alargue el paso si no deben tocarse.",
        "warning",
    ),
    # Área entre dos superficies de un perfil (spec 028: RF-028-14) ---------------------
    Message(
        "gis.profile_area_same_surface",
        "Area between surfaces: «{value}» has been chosen twice; choose two different "
        "surfaces of the profile.",
        "Área entre superficies: se ha elegido dos veces «{value}»; elija dos superficies "
        "distintas del perfil.",
    ),
    Message(
        "gis.profile_area_surface_missing",
        "Area between surfaces: the profile has no surface number {value}; its surfaces "
        "are {surfaces}; choose one of them.",
        "Área entre superficies: el perfil no tiene la superficie número {value}; sus "
        "superficies son {surfaces}; elija una de ellas.",
    ),
    # El almacén de los perfiles (spec 028, T06: RF-028-05 y RF-028-06) -----------------
    Message(
        "gis.profile_unknown",
        "There is no saved profile «{value}» in {scope}; save it first.",
        "No hay ningún perfil guardado «{value}» en {scope}; guárdelo antes.",
    ),
    # La vista de un perfil guardado (spec 028, T11: RF-028-09) --------------------------
    Message(
        "gis.profile_table_not_viewable",
        "«{value}» is a table of a saved profile: load its traces in the view (the data that ends in «_trace»).",
        "«{value}» es una tabla de un perfil guardado: cargue en la vista sus trazas (el dato que acaba en «_trace»).",
    ),
    Message(
        "gis.export_read_only_project",
        "The project «{project}» is open read-only: export «{value}» outside the project; "
        "nothing has been written.",
        "El proyecto «{project}» está abierto en solo lectura: exporte «{value}» fuera del "
        "proyecto; no se ha escrito nada.",
    ),
    Message(
        "gis.profile_trace_feature_unusable",
        "Layer «{layer}»: element {value} is not a single line ({found}); choose a line of the "
        "layer as the trace.",
        "Capa «{layer}»: el elemento {value} no es una línea sola ({found}); elija una línea de "
        "la capa como traza.",
    ),
    # Los de un parámetro (gis/params.py) los da core.params (core.param_*; plan §5.6.1).
)

MESSAGES: Mapping[str, Message] = MappingProxyType({m.code: m for m in CATALOG})
"""El catálogo por código (solo lectura)."""

CATALOG_ES: Mapping[str, str] = MappingProxyType({m.msgid: m.es for m in CATALOG})
"""``msgid`` → texto en español, para ``core.i18n.install`` (solo lectura)."""


def lookup(code: str) -> Message:
    """El mensaje de ``code``; :class:`ValueError` si no está en el catálogo (un error del
    programa: todo mensaje de ``gis`` tiene aquí su texto en español)."""
    message = MESSAGES.get(code)
    if message is None:
        raise ValueError(
            f"el código de mensaje «{code}» no está en el catálogo de topografía "
            "(gis/messages.py)"
        )
    return message


def render(code: str, /, *, language: str = "es", **values: object) -> str:
    """El texto de ``code`` con ``values`` en sus marcadores, en ``language`` (``"es"`` o
    ``"en"``, el ``msgid``). El marcador sin valor queda :data:`MISSING_VALUE`; los valores
    que sobran se ignoran. Los decimales salen con coma en español y con punto en inglés."""
    if language not in LANGUAGES:
        raise ValueError(f"el idioma «{language}» no es de Geoblender: {', '.join(LANGUAGES)}")
    message = lookup(code)
    template = message.es if language == "es" else message.msgid
    shown = _Shown({name: format_value(value, language) for name, value in values.items()})
    return template.format_map(shown)


def json_value(value: object) -> JsonScalar:
    """``value`` como se guarda en el registro (JSON): los escalares tal cual y lo demás
    (una ``Path``, una tupla) como texto."""
    if value is None or isinstance(value, str | int | float | bool):
        return value
    return str(value)


class GisError(GeoblenderError):
    """Error de topografía para el usuario: ``code`` del catálogo, ``msgid``, ``values``
    (JSON, para el registro y para mostrarlo en otro idioma con :func:`render`), el
    objeto, el campo y el valor (``GeoblenderError``) y ``text`` en español, que es también
    ``str(error)`` y ``message``. El valor es también el marcador ``{value}`` del texto.
    Un código de aviso no es un error: :class:`ValueError`."""

    def __init__(
        self,
        code: str,
        /,
        *,
        obj: str,
        field: str,
        value: object = None,
        **values: object,
    ) -> None:
        message = lookup(code)
        if message.severity != "error":
            raise ValueError(f"«{code}» es un aviso, no un error: se informa, no se lanza")
        shown = {"value": value, **values}
        self.msgid = message.msgid
        self.values: dict[str, JsonScalar] = {k: json_value(v) for k, v in shown.items()}
        self.text = render(code, **shown)
        super().__init__(code, self.text, obj=obj, field=field, value=value,
                         context=self.values)
        self.args = (self.text,)


class _Shown(dict[str, str]):
    """Valores ya presentados; el que falta se ve como :data:`MISSING_VALUE`."""

    def __missing__(self, key: str) -> str:
        return MISSING_VALUE


def format_value(value: object, language: str = "es") -> str:
    """Un valor como lo lee una persona en ``language``: un decimal con coma en español
    (``0.25`` → ``0,25``) y sin decimales si es entero (``2.0`` → ``2``); un booleano, «sí»
    o «no»; ``None``, :data:`MISSING_VALUE`; lo demás, su texto."""
    if value is None:
        return MISSING_VALUE
    if isinstance(value, bool):
        if language == "es":
            return "sí" if value else "no"
        return "yes" if value else "no"
    if isinstance(value, float):
        text = str(int(value)) if value.is_integer() else repr(value)
        return text.replace(".", ",") if language == "es" else text
    return str(value)
