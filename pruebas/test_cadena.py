"""Prueba sin red de la cadena completa, tal como la corre una persona:

    bcn_xml.py --archivo  ->  bcn_pdf.py --archivo  ->  json_a_pdf.py --motor html

Usa las muestras de pruebas/ y una carpeta temporal (no toca datos/ ni salida/).
Correr desde la raíz del repo:
    python -m unittest discover pruebas
"""

import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import bcn_pdf  # noqa: E402
import bcn_xml  # noqa: E402

XML = os.path.join(RAIZ, "pruebas", "ley18010_muestra.xml")
PDF = os.path.join(RAIZ, "pruebas", "ley18010_muestra.pdf")


def correr(carpeta, script, *args):
    r = subprocess.run([sys.executable, os.path.join(RAIZ, script)] + list(args), cwd=carpeta,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    return r.returncode, r.stdout + r.stderr


@unittest.skipIf(bcn_pdf.pdfplumber is None, "falta pdfplumber")
class PruebaCadena(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.carpeta = tempfile.mkdtemp(prefix="normas-bcn-")
        cls.salidas = []
        for script, args in (("bcn_xml.py", ["--archivo", XML]),
                             ("bcn_pdf.py", ["29438", "--archivo", PDF]),
                             ("json_a_pdf.py", ["datos/json/29438.json", "--motor", "html"])):
            cls.salidas.append((script,) + correr(cls.carpeta, script, *args))
        ruta = os.path.join(cls.carpeta, "datos", "json", "29438.json")
        cls.datos = json.load(open(ruta, encoding="utf-8")) if os.path.exists(ruta) else None
        ruta = os.path.join(cls.carpeta, "salida", "Ley_18010.html")
        cls.html = open(ruta, encoding="utf-8").read() if os.path.exists(ruta) else ""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.carpeta, ignore_errors=True)

    def test_los_tres_pasos_terminan_bien(self):
        for script, codigo, salida in self.salidas:
            with self.subTest(script=script):
                self.assertEqual(codigo, 0, salida)
        self.assertIn("revisión: OK", self.salidas[0][2])
        self.assertIn("revisión: OK", self.salidas[1][2])

    def test_json_fusionado(self):
        self.assertEqual(self.datos["fuente"]["tipo"], "xml+pdf")
        self.assertEqual(len(self.datos["notas"]), 1)

    def test_html_trae_todo_el_texto(self):
        texto = html.unescape(self.html)
        for p in bcn_xml.recorrer(self.datos["partes"]):
            if p["tipo"] == "articulo":
                self.assertIn(p["rotulo"], texto)
            for t in p["parrafos"]:
                self.assertIn(t, texto)
            for n in p["notas"]:
                self.assertIn(n["rotulo"], texto)
            for m in p["modificaciones"]:
                self.assertIn(m["texto"], texto)
        for t in self.datos["encabezado"] + self.datos["promulgacion"]:
            self.assertIn(t, texto)
        self.assertIn(self.datos["notas"][0]["parrafos"][0], texto)

    def test_veredicto(self):
        self.assertIn("Verificación XML + PDF: OK", self.salidas[1][2])
        self.assertEqual(self.datos["fuente"]["verificacion"]["veredicto"], "coinciden")
        self.assertIn("El XML y el PDF de Ley Chile coinciden", self.html)


if __name__ == "__main__":
    unittest.main()
