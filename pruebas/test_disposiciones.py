"""Prueba sin red: las «Disposiciones Transitorias» de la Constitución (tipoParte
«Disposición Transitoria», rótulo «PRIMERA.-») se leen como artículos transitorios."""

import os
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import bcn_xml  # noqa: E402

XML = """<?xml version="1.0" encoding="UTF-8"?>
<Norma xmlns="http://www.leychile.cl/esquemas" normaId="1" fechaVersion="2026-01-01" derogado="no derogado">
 <Identificador><TiposNumeros><TipoNumero><Tipo>Decreto</Tipo><Numero>100</Numero></TipoNumero></TiposNumeros></Identificador>
 <Metadatos><TituloNorma>Muestra</TituloNorma></Metadatos>
 <EstructurasFuncionales>
  <EstructuraFuncional transitorio="transitorio" tipoParte="Disposición Transitoria" derogado="no derogado" idParte="10">
   <Texto>DISPOSICIONES TRANSITORIAS</Texto>
   <Metadatos><NombreParte presente="no"> </NombreParte><TituloParte presente="si">DISPOSICIONES TRANSITORIAS</TituloParte></Metadatos>
   <EstructurasFuncionales>
    <EstructuraFuncional transitorio="transitorio" tipoParte="Disposición Transitoria" derogado="no derogado" idParte="11">
     <Texto>PRIMERA.- Mientras se dictan las leyes, rigen las actuales.</Texto>
     <Metadatos><NombreParte presente="si">PRIMERA</NombreParte></Metadatos>
    </EstructuraFuncional>
    <EstructuraFuncional transitorio="transitorio" tipoParte="Disposición Transitoria" derogado="no derogado" idParte="12">
     <Texto>VIGÉSIMO NOVENA. Reglas especiales para la elección.</Texto>
     <Metadatos><NombreParte presente="si">VIGÉSIMO NOVENA</NombreParte></Metadatos>
    </EstructuraFuncional>
   </EstructurasFuncionales>
  </EstructuraFuncional>
 </EstructurasFuncionales>
</Norma>
"""


class PruebaDisposicionesTransitorias(unittest.TestCase):

    def test_disposiciones(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, "muestra.xml")
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(XML)
            datos, _, _ = bcn_xml.convertir(ruta, "1")
        grupo = datos["partes"][0]
        self.assertEqual(grupo["tipo"], "otro")
        arts = [p for p in bcn_xml.recorrer(datos["partes"]) if p["tipo"] == "articulo"]
        self.assertEqual([a["rotulo"] for a in arts], ["PRIMERA", "VIGÉSIMO NOVENA"])
        self.assertTrue(all(a["transitorio"] for a in arts))
        self.assertEqual(arts[1]["parrafos"], ["Reglas especiales para la elección."])


XML_PARRAFO = XML.replace(
    """<EstructuraFuncional transitorio="transitorio" tipoParte="Disposición Transitoria" derogado="no derogado" idParte="10">
   <Texto>DISPOSICIONES TRANSITORIAS</Texto>""",
    """<EstructuraFuncional transitorio="no transitorio" tipoParte="Párrafo" derogado="no derogado" idParte="10">
   <Texto>PARRAFO 6° De las normas relativas a la
tributación de los grupos empresariales</Texto>""")


class PruebaRotuloDivisionXml(unittest.TestCase):

    def test_rotulo_solo_tipo_y_numero(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, "muestra.xml")
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(XML_PARRAFO)
            datos, h_in, h_out = bcn_xml.convertir(ruta, "1")
        self.assertEqual(datos["partes"][0]["rotulo"], "PARRAFO 6°")


if __name__ == "__main__":
    unittest.main()
