"""Prueba sin red: convierte la muestra de la Ley 18.010 y revisa el resultado.

Correr desde la raíz del repo:
    python -m unittest discover pruebas
"""

import contextlib
import io
import os
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import bcn_xml  # noqa: E402

MUESTRA = os.path.join(RAIZ, "pruebas", "ley18010_muestra.xml")


class PruebaLey18010(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.datos, h_in, h_out = bcn_xml.convertir(MUESTRA, "29438")
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            cls.problemas = bcn_xml.revisar(cls.datos, h_in, h_out)
        cls.informe = salida.getvalue()

    def test_revision_ok(self):
        self.assertEqual(self.problemas, 0, self.informe)
        self.assertIn("revisión: OK", self.informe)

    def test_cuenta_articulos(self):
        arts = [p for p in bcn_xml.recorrer(self.datos["partes"]) if p["tipo"] == "articulo"]
        permanentes = [p for p in arts if not p["transitorio"]]
        transitorios = [p for p in arts if p["transitorio"]]
        self.assertEqual(len(permanentes), 6)
        self.assertEqual(len(transitorios), 2)
        self.assertIn("artículos: 6 permanentes + 2 transitorios", self.informe)

    def test_norma(self):
        n = self.datos["norma"]
        self.assertEqual(n["tipo"], "Ley")
        self.assertEqual(n["numero"], "18010")
        self.assertEqual(self.datos["modelo"], bcn_xml.MODELO)


if __name__ == "__main__":
    unittest.main()
