"""Prueba sin red del índice: una división con artículos sueltos y Párrafos adentro
(así viene el Título IV del DL 2.695) no debe meter los Párrafos en la grilla de artículos.

Correr desde la raíz del repo:
    python -m unittest discover pruebas
"""

import os
import re
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import json_a_pdf  # noqa: E402


def parte(tipo, rotulo, titulo=None, partes=(), id_parte=None):
    return {"tipo": tipo, "tipo_bcn": "", "id_parte": id_parte or rotulo, "rotulo": rotulo,
            "titulo": titulo, "transitorio": False, "derogado": False, "parrafos": ["x"],
            "notas": [], "modificaciones": [], "partes": list(partes)}


def art(n):
    return parte("articulo", "ARTICULO %d°" % n, id_parte="a%d" % n)


TITULO_IV = parte("titulo", "TITULO IV", "TITULO IV Del Ejercicio de Derechos por Terceros", [
    art(18),
    parte("parrafo", "Párrafo 1°", "Párrafo 1º De la oposición", [art(19), art(20)]),
    parte("parrafo", "Párrafo 2°", "Párrafo 2º De las acciones de dominio", [art(26)]),
])


class PruebaIndice(unittest.TestCase):

    def setUp(self):
        json_a_pdf._contador[0] = 0
        self.html = json_a_pdf.html_indice([TITULO_IV], True)

    def test_parrafos_fuera_de_la_grilla(self):
        # dentro de una lista de artículos no puede haber una división
        for lista in re.findall(r'<ul class="i-arts">(.*?)</ul>', self.html):
            self.assertNotIn("i-div", lista)
        self.assertEqual(self.html.count('class="i-arts"'), 3)   # art. 18, párrafo 1° y párrafo 2°

    def test_orden_y_rotulos(self):
        textos = [t.strip() for t in re.findall(r'<a href="#[^"]+">([^<]+)', self.html)]
        self.assertEqual(textos, ["Título IV", "Artículo 18°", "Párrafo 1°", "Artículo 19°",
                                  "Artículo 20°", "Párrafo 2°", "Artículo 26°"])

    def test_anclas_coinciden_con_el_cuerpo(self):
        json_a_pdf._contador[0] = 0
        cuerpo = json_a_pdf.html_partes([TITULO_IV])
        for a in re.findall(r'href="#([^"]+)"', self.html):
            self.assertIn('id="%s"' % a, cuerpo)


if __name__ == "__main__":
    unittest.main()
