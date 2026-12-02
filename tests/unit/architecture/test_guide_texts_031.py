# SPDX-License-Identifier: GPL-3.0-or-later
"""Los textos de la guía de la 031 frente al catálogo (spec 031, T42; hallazgo A-4 de la verificación; principio 10; definición de hecho §3.7).

Como las guías de la 013 a la 022 (``tests/unit/design/test_pit_docs.py``, ``test_design_docs.py``, ``tests/unit/test_ui_docs.py``), la guía de uso
``docs/usuario/escombreras-y-balance.md`` dice **lo que el programa dice**: todo texto suyo entre «» sale del catálogo de lo que el código puede mostrar
(el de la interfaz, el de ``design``, el de ``reserves``, el de las órdenes, el de los límites, el de la procedencia y las etiquetas de las familias de datos de
las dos) o es un ejemplo o un término que esta prueba lista en :data:`GUIDE_EXAMPLES`. Cada ejemplo de la lista sigue en la guía y no está en el catálogo
(si estuviera, sobra). Lo que cambia de un uso a otro (nombres, cifras, versiones, estados) se compara como en las demás guías (``test_design_docs.pattern``).

Los controles positivos (sin la documentación): la misma regla da por buenos mensajes reales de la 031 escritos con otros nombres y otras cifras, **rechaza** un texto
inventado, una palabra cambiada y la frase de otro mensaje, y la guía con una frase falsa añadida **falla** nombrándola. Sin la carpeta de la documentación, las
pruebas sobre la guía se omiten (recurso ``docs``).
"""

from __future__ import annotations

import functools
import re
import unittest

from tests.support import docs
from tests.support.package import import_geoblender
from tests.unit.design.test_design_docs import QuoteIndex, pattern, quotes

i18n = import_geoblender("core.i18n")
catalog = import_geoblender("core.catalog")
dmessages = import_geoblender("design.messages")
dprov = import_geoblender("design.provenance")
rmessages = import_geoblender("reserves.messages")
rprov = import_geoblender("reserves.provenance")
cmessages = import_geoblender("core.constraints.messages")
pmessages = import_geoblender("core.provenance.messages")

GUIDE_RELPATH = "docs/usuario/escombreras-y-balance.md"

# De lo que la guía pone entre «», lo que no está en el catálogo: un ejemplo, un nombre de dato o un término que la propia guía explica. La prueba exige que
# siga en la guía y que no haya ninguno más.
GUIDE_EXAMPLES: tuple[str, ...] = (
    # La marca que cierra la cabecera de una sección del panel con algo por declarar; el catálogo la escribe «{text} · incompleto» y la regla compara enteros los textos cortos.
    "incompleto",
    # El texto de una orden provisional en el menú; el catálogo lo escribe «Disponible en {entry}» (la entrada y su título) y la regla compara enteros los textos cortos.
    "Disponible en …",
)


def catalog_texts() -> list[str]:
    """Todo texto en español que el código de la 031 y de lo que usa puede mostrar."""
    texts = list(i18n.load_messages().values())
    texts += [message.es for message in dmessages.CATALOG]
    texts += [message.es for message in rmessages.CATALOG]
    texts += [message.es for message in cmessages.CATALOG]
    texts += [message.es for message in pmessages.MESSAGES.values()]
    texts += list(pmessages.LABELS.values())
    texts += list(catalog.load().translations().values())
    texts += [family.label for family in dprov.FAMILIES]
    texts += [family.label for family in rprov.FAMILIES]
    return texts


@functools.cache
def quote_index() -> QuoteIndex:
    """El índice de los textos del catálogo, una sola vez por proceso (solo lectura)."""
    return QuoteIndex(catalog_texts())


def in_catalog(quote: str) -> bool:
    """``quote`` sale del catálogo: por la regla de las guías (``QuoteIndex.has``) o es **un texto entero** del catálogo con su «…» (una etiqueta como «K…» o «Porcentajes…»: la regla
    parte las citas por el «…» y compara enteros los textos cortos, así que una etiqueta corta que lleva el suyo no la encontraría)."""
    index = quote_index()
    return index.has(quote) or pattern(quote).strip(" .") in index.whole


def unknown_quotes(text: str, examples: tuple[str, ...] = GUIDE_EXAMPLES) -> list[str]:
    """Los textos de ``text`` entre «» que ni son del catálogo ni son uno de ``examples``, sin repetirse y ordenados."""
    return sorted({quote for quote in quotes(text) if quote not in examples and not in_catalog(quote)})


class QuoteControlTest(unittest.TestCase):
    """Los controles positivos: la regla muerde con el catálogo de la 031 (sin la documentación)."""

    FALSE_SENTENCE = "El balance reparte el estéril entre los destinos por orden alfabético y nunca avisa"

    def test_a_a_real_message_of_the_031_passes_with_other_names_and_figures(self) -> None:
        """Principio 10: un mensaje de ``reserves`` de la 031 escrito con otro nombre y otras cifras pasa, entero y por partes; el catálogo de ``reserves`` está en el índice."""
        self.assertGreater(len(rmessages.CATALOG), 150)
        shown = rmessages.render("res.balance_deficit", period="Año 7", value="9 999,9", dumps="«Relleno oeste»", limit="«Con un K de 0,91 todavía cabe»")
        self.assertTrue(quote_index().has(shown), shown)
        self.assertTrue(quote_index().has("En el periodo «Marzo» el estéril esponjado no cabe: déficit acumulado de 10 549,1 m³, destinos llenos: «Escombrera sur»"))

    def test_b_an_invented_text_a_changed_word_or_the_sentence_of_another_message_fails(self) -> None:
        """Principio 10: una frase inventada, una palabra cambiada y la frase de otro mensaje no pasan."""
        index = quote_index()
        self.assertFalse(index.has(self.FALSE_SENTENCE))
        self.assertFalse(index.has("En el periodo «Marzo» el estéril esponjado sí cabe: déficit acumulado de 10 549,1 m³, destinos llenos: «Escombrera sur»"))
        self.assertFalse(index.has("Capa «Perímetros»: dos destinos se solapan por completo y se borra el menor"))

    def test_c_a_guide_with_a_false_sentence_added_fails_naming_it(self) -> None:
        """T42: la guía (aquí, un trozo) con una frase falsa entre «» **falla** y la nombra; con solo textos del catálogo, no falla."""
        good = "Si no cabe sale «Capa «Perímetros», destino «Relleno A»: su «perímetro» se corta a sí mismo …»."
        self.assertEqual(unknown_quotes("Se ve así: «Abra un proyecto» y " + good, ()), [])
        self.assertEqual(unknown_quotes(f"{good} También dice «{self.FALSE_SENTENCE}».", ()), [self.FALSE_SENTENCE])

    def test_d_an_unbalanced_quote_is_an_error_of_the_document(self) -> None:
        """Un « sin su » (o al revés) en la guía es un error del documento, no un texto de menos."""
        with self.assertRaises(ValueError):
            unknown_quotes("«Abra un proyecto", ())
        with self.assertRaises(ValueError):
            unknown_quotes("Abra un proyecto»", ())

    def test_f_a_short_label_with_its_ellipsis_passes_whole_and_not_with_something_more(self) -> None:
        """Las etiquetas cortas con su «…» («K…», «Porcentajes…») pasan enteras; con otra cosa pegada, o sin ser el texto, no; y un término corto que no es del catálogo, tampoco."""
        for label in ("K…", "Porcentajes…", "Cambiar…"):
            with self.subTest(label=label):
                self.assertEqual(unknown_quotes(f"«{label}»", ()), [])
        for wrong in ("K… y algo más", "Porcentajes de nada…", "Zona muerta…"):
            with self.subTest(wrong=wrong):
                self.assertEqual(unknown_quotes(f"«{wrong}»", ()), [wrong])

    def test_e_the_sources_of_the_catalog_are_not_empty(self) -> None:
        """Cada fuente del catálogo aporta textos (un índice vacío daría todo por falso, y uno de más, por bueno)."""
        self.assertGreater(len(catalog_texts()), 1500)
        self.assertTrue(all(isinstance(text, str) and text for text in catalog_texts()))
        self.assertIsNone(re.search(r"\bT\d{2}\b", " ".join(text for text in GUIDE_EXAMPLES)))


@docs.requires_docs
class GuideTextsTest(unittest.TestCase):
    """La guía de la 031 dice lo que el catálogo dice."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.guide = docs.read(GUIDE_RELPATH)

    def test_every_quoted_text_is_in_the_catalog_or_is_a_listed_example(self) -> None:
        """Principio 10 (T42): todo texto de la guía entre «» sale del catálogo o está en :data:`GUIDE_EXAMPLES`; y todo lo de la lista sigue en la guía."""
        found = quotes(self.guide)
        self.assertGreater(len(found), 40)
        self.assertEqual(unknown_quotes(self.guide), [],
                         "textos de la guía que el catálogo no dice (cámbielos en la guía, o en el código si es él el que está mal)")
        self.assertEqual(sorted(set(GUIDE_EXAMPLES) - set(found)), [], "ejemplos que la guía ya no cita: quítelos de GUIDE_EXAMPLES")

    def test_every_listed_example_is_not_in_the_catalog(self) -> None:
        """Un ejemplo de :data:`GUIDE_EXAMPLES` que sí está en el catálogo sobra."""
        for example in GUIDE_EXAMPLES:
            with self.subTest(example=example):
                self.assertFalse(in_catalog(example))


if __name__ == "__main__":
    unittest.main()
