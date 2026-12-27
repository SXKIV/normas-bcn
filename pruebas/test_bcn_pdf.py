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

    def test_notas(self):
        # «NOTA 1.-» del encabezado va al nivel superior; «NOTA: 2.-» (sin sangría) en el art. 3
        self.assertEqual([n["rotulo"] for n in self.datos["notas"]], ["NOTA 1.-"])
        art3 = articulos(self.datos)[2]
        self.assertEqual([n["rotulo"] for n in art3["notas"]], ["NOTA: 2.-"])
        self.assertTrue(art3["notas"][0]["parrafos"][0].startswith("Texto de prueba"))
        self.assertEqual(self.inf["llamados"], 3)   # «NOTA 1.-», «NOTA 2.-», «VER NOTA 2.-»

    def test_anotacion_sin_diario_oficial(self):
        art3 = articulos(self.datos)[2]
        self.assertEqual([m["texto"] for m in art3["modificaciones"]],
                         ["LEY 99997 ART SEGUNDO VII, a)", "Ley 99999 Art. 1 Nº 2 D.O. 01.02.2003"])
        self.assertEqual(art3["modificaciones"][0]["detalle"], "ART SEGUNDO VII, a)")
        self.assertIsNone(art3["modificaciones"][0]["diario_oficial"])

    def test_modificaciones(self):
        art5 = articulos(self.datos)[4]
        self.assertEqual([m["texto"] for m in art5["modificaciones"]],
                         ["LEY 99999 Art. 2 D.O.01.02.2003", "Ley 99998 Art. único D.O. 15.03.2010"])
        self.assertEqual(art5["modificaciones"][1]["norma"], "Ley 99998")
        self.assertEqual(art5["modificaciones"][1]["detalle"], "Art. único")
        self.assertEqual(art5["modificaciones"][1]["diario_oficial"], "2010-03-15")

    def test_fusion(self):
        xml = copy.deepcopy(self.xml)
        self.assertEqual(bcn_pdf.fusionar(xml, self.datos)[0], [])
        self.assertEqual(xml["fuente"]["tipo"], "xml+pdf")
        arts = articulos(xml)
        self.assertEqual(len(xml["notas"]), 1)
        self.assertEqual(len(arts[2]["notas"]), 1)
        self.assertEqual(len(arts[4]["modificaciones"]), 2)

    def test_verificacion_coinciden(self):
        self.assertEqual(self.datos["fuente"]["ultima_modificacion"], "2024-05-30")
        xml = copy.deepcopy(self.xml)
        bcn_pdf.fusionar(xml, self.datos)
        v = xml["fuente"]["verificacion"]
        self.assertEqual(v["veredicto"], "coinciden", v["motivos"])
        self.assertEqual((v["articulos_xml"], v["articulos_pdf"]), (8, 8))

    def test_verificacion_distinta_version(self):
        xml = copy.deepcopy(self.xml)
        xml["norma"]["fecha_version"] = "2013-12-13"
        bcn_pdf.fusionar(xml, self.datos)
        v = xml["fuente"]["verificacion"]
        self.assertEqual(v["veredicto"], "distinta version")
        self.assertIn("2013-12-13", v["motivos"][0])

    def test_verificacion_codigo_sin_numero(self):
        # Código Penal: «Código» en el XML, «Código PENAL» en la ficha del PDF, sin número
        xml, pdf = copy.deepcopy(self.xml), copy.deepcopy(self.datos)
        xml["norma"].update(tipo="Código", numero=None)
        pdf["norma"].update(tipo="Código PENAL", numero=None)
        bcn_pdf.fusionar(xml, pdf)
        self.assertEqual(xml["fuente"]["verificacion"]["veredicto"], "coinciden")
        xml["norma"]["tipo"] = "Decreto Ley"
        bcn_pdf.fusionar(xml, pdf)
        self.assertEqual(xml["fuente"]["verificacion"]["veredicto"], "distinta version")

    def test_verificacion_articulo_sin_par(self):
        # al XML le falta el último artículo: hay que revisar
        xml = copy.deepcopy(self.xml)
        ultimo = [ps for ps in self._listas(xml["partes"]) if any(p["tipo"] == "articulo" for p in ps)][-1]
        quitado = [p for p in ultimo if p["tipo"] == "articulo"][-1]
        ultimo.remove(quitado)
        bcn_pdf.fusionar(xml, self.datos)
        v = xml["fuente"]["verificacion"]
        self.assertEqual(v["veredicto"], "revisar")
        self.assertTrue(any(quitado["rotulo"] in m for m in v["motivos"]), v["motivos"])

    def test_verificacion_texto_distinto(self):
        # un artículo del XML dice otra cosa: no se resuelve solo, hay que revisar
        xml = copy.deepcopy(self.xml)
        articulos(xml)[1]["parrafos"] = ["Texto que no es el de la ley."]
        bcn_pdf.fusionar(xml, self.datos)
        v = xml["fuente"]["verificacion"]
        self.assertEqual(v["veredicto"], "revisar")
        self.assertTrue(any(articulos(xml)[1]["rotulo"] in m for m in v["motivos"]), v["motivos"])

    @classmethod
    def _listas(cls, partes):
        yield partes
        for p in partes:
            yield from cls._listas(p["partes"])


REAL = os.path.join(RAIZ, "datos", "pdf", "29438.pdf")


@unittest.skipIf(bcn_pdf.pdfplumber is None or not os.path.exists(REAL),
                 "falta datos/pdf/29438.pdf (PDF real de la Ley 18.010, bajado de Ley Chile)")
class PruebaLey18010Real(unittest.TestCase):
    """Con el PDF real de Ley Chile (versión del 04-06-2025). No se sube al repo."""

    @classmethod
    def setUpClass(cls):
        cls.datos, cls.inf = bcn_pdf.convertir(REAL, "29438")
        with contextlib.redirect_stdout(io.StringIO()):
            cls.problemas = bcn_pdf.revisar(cls.datos, cls.inf)
        cls.arts = {p["rotulo"]: p for p in articulos(cls.datos)}

    def test_revision_ok(self):
        self.assertEqual(self.problemas, 0)

    def test_conteos(self):
        arts = articulos(self.datos)
        self.assertEqual(sum(not p["transitorio"] for p in arts), 41)
        self.assertEqual(sum(p["transitorio"] for p in arts), 2)
        mods = [m for p in bcn_xml.recorrer(self.datos["partes"]) for m in p["modificaciones"]]
        self.assertEqual(len(mods), 58)

    def test_notas(self):
        self.assertEqual([n["rotulo"] for n in self.datos["notas"]], ["NOTA 1.-"])
        self.assertEqual([n["rotulo"] for n in self.arts["Artículo 3°"]["notas"]], ["NOTA: 2.-"])

    def test_anotaciones_apiladas(self):
        # Ley 21314 art. 9 N° 3 modificó el 6° bis y Ley 19528 art. 3 N° 4 el 8°
        self.assertIn("Ley 21314 Art. 9 N° 3 D.O. 13.04.2021",
                      [m["texto"] for m in self.arts["Artículo 6º bis"]["modificaciones"]])
        self.assertIn("LEY 19528 ART 3 N°4 D.O.04.11.1997",
                      [m["texto"] for m in self.arts["Artículo 8°"]["modificaciones"]])
        # anotación cortada en dos por falta de espacio: «Ley 21314» ... «Art. 9 N° 2 / D.O.»
        self.assertIn("Ley 21314 Art. 9 N° 2 D.O. 13.04.2021",
                      [m["texto"] for m in self.arts["Artículo 6º"]["modificaciones"]])


if __name__ == "__main__":
    unittest.main()
