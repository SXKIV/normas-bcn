"""Prueba sin red de bcn_pdf.py con el PDF de prueba (notas y anotaciones inventadas).

Correr desde la raíz del repo:
    python -m unittest discover pruebas
"""

import contextlib
import copy
import io
import os
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import bcn_pdf  # noqa: E402
import bcn_xml  # noqa: E402

PDF = os.path.join(RAIZ, "pruebas", "ley18010_muestra.pdf")
XML = os.path.join(RAIZ, "pruebas", "ley18010_muestra.xml")


def articulos(datos):
    return [p for p in bcn_xml.recorrer(datos["partes"]) if p["tipo"] == "articulo"]


@unittest.skipIf(bcn_pdf.pdfplumber is None, "falta pdfplumber")
class PruebaBcnPdf(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.datos, cls.inf = bcn_pdf.convertir(PDF, "29438")
        with contextlib.redirect_stdout(io.StringIO()):
            cls.problemas = bcn_pdf.revisar(cls.datos, cls.inf)
        cls.xml, _, _ = bcn_xml.convertir(XML, "29438")

    def test_revision_ok(self):
        self.assertEqual(self.problemas, 0)

    def test_ficha(self):
        n = self.datos["norma"]
        self.assertEqual((n["id_norma"], n["tipo"], n["numero"]), ("29438", "Ley", "18010"))
        self.assertEqual(n["fecha_publicacion"], "1981-06-27")
        self.assertEqual(n["fecha_version"], "2024-05-30")

    def test_mismo_texto_que_el_xml(self):
        self.assertEqual([p["parrafos"] for p in articulos(self.datos)],
                         [p["parrafos"] for p in articulos(self.xml)])
        self.assertEqual(self.datos["encabezado"], self.xml["encabezado"])
        self.assertEqual(self.datos["promulgacion"], self.xml["promulgacion"])

    def test_transitorios(self):
        self.assertEqual([p["transitorio"] for p in articulos(self.datos)], [False] * 6 + [True] * 2)

    def test_nota(self):
        art2 = articulos(self.datos)[1]
        self.assertEqual([n["rotulo"] for n in art2["notas"]], ["NOTA 1.-"])
        self.assertTrue(art2["notas"][0]["parrafos"][0].startswith("Texto de prueba"))

    def test_modificaciones(self):
        art5 = articulos(self.datos)[4]
        self.assertEqual([m["texto"] for m in art5["modificaciones"]],
                         ["LEY 99999 Art. 2 D.O. 01.02.2003", "Ley 99998 Art. único D.O. 15.03.2010"])
        self.assertEqual(art5["modificaciones"][1]["norma"], "Ley 99998")
        self.assertEqual(art5["modificaciones"][1]["detalle"], "Art. único")
        self.assertEqual(art5["modificaciones"][1]["diario_oficial"], "2010-03-15")

    def test_fusion(self):
        xml = copy.deepcopy(self.xml)
        self.assertEqual(bcn_pdf.fusionar(xml, self.datos), [])
        self.assertEqual(xml["fuente"]["tipo"], "xml+pdf")
        arts = articulos(xml)
        self.assertEqual(len(arts[1]["notas"]), 1)
        self.assertEqual(len(arts[4]["modificaciones"]), 2)


if __name__ == "__main__":
    unittest.main()
