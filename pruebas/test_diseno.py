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

    def test_articulos_sin_break_after_avoid(self):
        # «break-after: avoid» en los párrafos de un artículo encadena artículos cortos y
        # WeasyPrint deja huecos al final de la página (Código Civil, págs. 302, 308, 315...).
        # Con el Código Civil real: 49 páginas con hueco antes, 13 después (todas antes de
        # un Título o § que no debe quedar solo al pie). orphans/widows ya evitan líneas sueltas.
        with open(os.path.join(RAIZ, "estilos.css"), encoding="utf-8") as f:
            css = f.read()
        for regla in re.findall(r"([^{}]+)\{[^}]*break-after:\s*avoid", css):
            self.assertNotIn(".articulo", regla, regla.strip())


if __name__ == "__main__":
    unittest.main()
