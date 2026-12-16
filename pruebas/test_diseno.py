"""Pruebas sin red del diseño (json_a_pdf.py y estilos.css)."""

import os
import re
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import json_a_pdf  # noqa: E402


def parte(tipo, rotulo, titulo=None, parrafos=(), partes=()):
    return {"tipo": tipo, "tipo_bcn": "", "id_parte": rotulo, "rotulo": rotulo, "titulo": titulo,
            "transitorio": False, "derogado": False, "parrafos": list(parrafos),
            "notas": [], "modificaciones": [], "partes": list(partes)}


class PruebaDiseno(unittest.TestCase):

    def test_derogado_va_en_el_nombre_de_la_division(self):
        # Código Civil, Ley 16.271, Capítulo IV: «DISPOSICIONES TRANSITORIAS (DEROGADO)»
        cap = parte("capitulo", "Capítulo IV", "DISPOSICIONES TRANSITORIAS", ["(DEROGADO)"],
                    [parte("articulo", "Art. 76", parrafos=["DEROGADO"])])
        json_a_pdf._contador[0] = 0
        html = json_a_pdf.html_division(cap, 1, 2)
        self.assertIn('<span class="div-titulo">DISPOSICIONES TRANSITORIAS (DEROGADO)</span>', html)
        self.assertNotIn("<p>(DEROGADO)</p>", html)

    def test_division_con_texto_normal_no_cambia(self):
        div = parte("titulo", "TITULO I", "De las personas", ["Texto de la división."])
        json_a_pdf._contador[0] = 0
        html = json_a_pdf.html_division(div, 1, 2)
        self.assertIn('<span class="div-titulo">De las personas</span>', html)
        self.assertIn("Texto de la división.", html)

    def test_sin_cadenas_de_break_after_avoid(self):
        # Si el primer párrafo de un artículo es también el último, «break-after: avoid»
        # se pega al artículo siguiente y encadena artículos cortos: WeasyPrint deja
        # media página en blanco (Código Civil, págs. 302, 308, 319...).
        with open(os.path.join(RAIZ, "estilos.css"), encoding="utf-8") as f:
            css = f.read()
        for regla in re.findall(r"([^{}]+)\{[^}]*break-after:\s*avoid", css):
            if ".articulo" in regla:
                self.assertIn(":not(:last-child)", regla, regla.strip())


if __name__ == "__main__":
    unittest.main()
