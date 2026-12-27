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


XML_TRANSITORIOS = """<?xml version="1.0" encoding="UTF-8"?>
<Norma xmlns="http://www.leychile.cl/esquemas" normaId="1" fechaVersion="2024-01-01" derogado="no derogado">
  <EstructurasFuncionales>
    <EstructuraFuncional transitorio="transitorio" tipoParte="Art&#237;culo Transitorio" idParte="10" derogado="no derogado">
      <Texto>    ARTICULOS TRANSITORIOS  </Texto>
      <Metadatos><NombreParte presente="no">&#160;</NombreParte>
        <TituloParte presente="si">ARTICULOS TRANSITORIOS</TituloParte></Metadatos>
      <EstructurasFuncionales>
        <EstructuraFuncional transitorio="transitorio" tipoParte="Art&#237;culo" idParte="11" derogado="no derogado">
          <Texto>    Art&#237;culo 1&#176; transitorio.- Texto de prueba uno.</Texto>
          <Metadatos><NombreParte presente="si">1</NombreParte></Metadatos>
        </EstructuraFuncional>
        <EstructuraFuncional transitorio="transitorio" tipoParte="Art&#237;culo" idParte="12" derogado="no derogado">
          <Texto>    Art&#237;culo 2&#176;.- Texto de prueba dos.</Texto>
          <Metadatos><NombreParte presente="si">2</NombreParte></Metadatos>
        </EstructuraFuncional>
      </EstructurasFuncionales>
    </EstructuraFuncional>
  </EstructurasFuncionales>
</Norma>
"""


class PruebaGrupoTransitorios(unittest.TestCase):
    """Así viene la Ley 18.010 real: los transitorios dentro de un «Artículo Transitorio»
    cuyo texto es solo «ARTICULOS TRANSITORIOS»."""

    def test_grupo_es_division(self):
        import tempfile
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, "1.xml")
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(XML_TRANSITORIOS)
            datos, h_in, h_out = bcn_xml.convertir(ruta, "1")
        grupo = datos["partes"][0]
        self.assertEqual(grupo["tipo"], "otro")
        self.assertEqual(grupo["rotulo"], "ARTICULOS TRANSITORIOS")
        self.assertEqual([p["rotulo"] for p in grupo["partes"]], ["Artículo 1° transitorio", "Artículo 2°"])
        self.assertTrue(all(p["transitorio"] for p in grupo["partes"]))
        self.assertFalse(h_in - h_out)


XML_ENCABEZADO_EN_ARTICULO = """<?xml version="1.0" encoding="UTF-8"?>
<Norma xmlns="http://www.leychile.cl/esquemas" normaId="2" fechaVersion="2024-01-01" derogado="no derogado">
  <EstructurasFuncionales>
    <EstructuraFuncional transitorio="no transitorio" tipoParte="Art&#237;culo" idParte="20" derogado="no derogado">
      <Texto>    ARTICULO 1&#176;.- Texto de prueba permanente.</Texto>
      <Metadatos><NombreParte presente="si">1</NombreParte></Metadatos>
    </EstructuraFuncional>
    <EstructuraFuncional transitorio="transitorio" tipoParte="Art&#237;culo" idParte="21" derogado="no derogado">
      <Texto>    DISPOSICIONES TRANSITORIAS (Arts 1-2)
    ARTICULO 1&#176; TRANSITORIO.- Texto de prueba uno.</Texto>
      <Metadatos><NombreParte presente="si">1</NombreParte></Metadatos>
    </EstructuraFuncional>
    <EstructuraFuncional transitorio="transitorio" tipoParte="Art&#237;culo" idParte="22" derogado="no derogado">
      <Texto>    ARTICULO 2&#176; TRANSITORIO.- Texto de prueba dos.</Texto>
      <Metadatos><NombreParte presente="si">2</NombreParte></Metadatos>
    </EstructuraFuncional>
  </EstructurasFuncionales>
</Norma>
"""


class PruebaEncabezadoDentroDelArticulo(unittest.TestCase):
    """Así viene el DL 824 (6368): «DISPOSICIONES TRANSITORIAS (Arts 1-17)» va dentro del
    texto del artículo 1° transitorio."""

    def test_encabezado_pasa_a_division(self):
        import tempfile
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, "2.xml")
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(XML_ENCABEZADO_EN_ARTICULO)
            datos, h_in, h_out = bcn_xml.convertir(ruta, "2")
        self.assertEqual([p["rotulo"] for p in datos["partes"]],
                         ["ARTICULO 1°", "DISPOSICIONES TRANSITORIAS (Arts 1-2)"])
        grupo = datos["partes"][1]
        self.assertEqual(grupo["tipo"], "otro")
        self.assertEqual([p["rotulo"] for p in grupo["partes"]],
                         ["ARTICULO 1° TRANSITORIO", "ARTICULO 2° TRANSITORIO"])
        self.assertEqual(grupo["partes"][0]["parrafos"], ["Texto de prueba uno."])
        self.assertFalse(h_in - h_out)
        self.assertFalse(any("_grupo" in p for p in bcn_xml.recorrer(datos["partes"])))


XML_CON_IMAGEN = """<?xml version="1.0" encoding="UTF-8"?>
<Norma xmlns="http://www.leychile.cl/esquemas" normaId="3" fechaVersion="2024-01-01" derogado="no derogado">
  <EstructurasFuncionales>
    <EstructuraFuncional transitorio="no transitorio" tipoParte="Art&#237;culo" idParte="30" derogado="no derogado">
      <Texto>
     ART. 56.

     Las penas divisibles constan de tres grados, cuya extensi&#243;n se determina en la
siguiente:

     TABLA DEMOSTRATIVA

  <aem:ArchivoBinario xmlns:aem="http://valida.aem.gob.cl"
SchemaVersion="1.0"><aem:Nombre>Art56 (prueba).jpeg</aem:Nombre><aem:TipoContenido>image/jpeg</aem:TipoContenido><aem:DataCodificada>/9j/
2Q==</aem:DataCodificada></aem:ArchivoBinario>

     Texto que sigue despu&#233;s de la tabla.
</Texto>
      <Metadatos><NombreParte presente="si">56</NombreParte></Metadatos>
    </EstructuraFuncional>
  </EstructurasFuncionales>
</Norma>
"""


class PruebaImagenEnElTexto(unittest.TestCase):
    """Así viene el art. 56 del Código Penal (1984): la tabla es una imagen JPEG dentro de
    <Texto>, y puede haber texto después de ella (art. 104 del DL 824)."""

    def test_imagen_y_texto_que_sigue(self):
        import tempfile
        import json_a_pdf
        antes = os.getcwd()
        with tempfile.TemporaryDirectory() as carpeta:
            os.chdir(carpeta)
            try:
                with open("3.xml", "w", encoding="utf-8") as f:
                    f.write(XML_CON_IMAGEN)
                datos, h_in, h_out = bcn_xml.convertir("3.xml", "3")
                art = datos["partes"][0]
                self.assertEqual(art["rotulo"], "ART. 56")
                self.assertEqual(art["parrafos"][1:], ["TABLA DEMOSTRATIVA", "Texto que sigue después de la tabla."])
                self.assertEqual(art["imagenes"], [{"archivo": "datos/img/3/Art56__prueba_.jpeg",
                                                    "nombre": "Art56 (prueba).jpeg", "tipo": "image/jpeg",
                                                    "despues_del_parrafo": 2}])
                with open(art["imagenes"][0]["archivo"], "rb") as f:
                    self.assertEqual(f.read(), b"\xff\xd8\xff\xd9")
                self.assertFalse(h_in - h_out)
                html = json_a_pdf.html_articulo(art, 0)
            finally:
                os.chdir(antes)
        # la imagen va entre «TABLA DEMOSTRATIVA» y el texto que sigue, incrustada
        self.assertLess(html.index("TABLA DEMOSTRATIVA"), html.index('<figure class="imagen">'))
        self.assertLess(html.index('<figure class="imagen">'), html.index("Texto que sigue"))
        self.assertIn("data:image/jpeg;base64,/9j/2Q==", html)
