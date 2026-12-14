"""Prueba sin red de la fusión PDF + XML en un DFL con leyes anexas que repiten
números de artículo (Código Civil, 172986)."""

import os
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import bcn_pdf  # noqa: E402
import bcn_xml  # noqa: E402


def art(rotulo, texto, mods=(), transitorio=False):
    p = bcn_pdf.nueva_parte("articulo", rotulo, transitorio=transitorio)
    p["parrafos"] = [texto]
    p["modificaciones"] = [{"texto": m, "norma": m, "detalle": None, "diario_oficial": None} for m in mods]
    return p


def ley(nombre, *partes, tipo_bcn="Texto refundido"):
    p = bcn_pdf.nueva_parte("otro", nombre, tipo_bcn=tipo_bcn)
    p["partes"] = list(partes)
    return p


def norma(*partes):
    return {"partes": list(partes), "notas": [], "fuente": {"tipo": "xml", "archivo": "x"}}


class PruebaFusion(unittest.TestCase):

    def test_faltante_no_corre_a_las_otras_leyes(self):
        # En el XML falta el «Art. 26» de la Ley de Registro Civil (quedó sin rótulo)
        xml = norma(ley("Código Civil", art("Art. 26", "texto del código")),
                    ley("Ley sobre Registro Civil", art("Artículo 26 (DEL ART. 3)", "Pasados tres días")),
                    ley("Ley de Menores", art("Art. 26", "texto de menores")))
        pdf = norma(ley("Código Civil", art("Art. 26", "texto del código", ["L. 19.221"])),
                    ley("Ley sobre Registro Civil", art("Art. 26", "Pasados tres días", ["L. 9.382"])),
                    ley("Ley de Menores", art("Art. 26", "texto de menores", ["LEY 19968"])))
        bcn_pdf.fusionar(xml, pdf)
        menores = xml["partes"][2]["partes"][0]
        self.assertEqual([m["texto"] for m in menores["modificaciones"]], ["LEY 19968"])

    def test_transitorio_distinto_dentro_de_una_ley(self):
        xml = norma(ley("Código Civil", art("Art. 76", "del código")),
                    ley("Ley 16.271", art("Art. 76", "derogado")))
        pdf = norma(ley("Código Civil", art("Art. 76", "del código")),
                    ley("Ley 16.271", art("Art. 76", "derogado", ["LEY 19903"], transitorio=True)))
        self.assertEqual(bcn_pdf.fusionar(xml, pdf), [])
        self.assertEqual(len(xml["partes"][1]["partes"][0]["modificaciones"]), 1)

    def test_avisa_si_el_texto_no_se_parece(self):
        xml = norma(art("Art. 5", "uno dos tres cuatro"))
        pdf = norma(art("Art. 5", "otra cosa muy distinta", ["Ley 1"]))
        self.assertEqual(len(bcn_pdf.fusionar(xml, pdf)), 1)

    def test_orden_aunque_los_primeros_no_tengan_notas(self):
        xml = norma(art("Art. 1792", "primero"), art("Art. 1792", "segundo"))
        pdf = norma(art("Art. 1792", "primero"), art("Art. 1792", "segundo", ["L. 19.335"]))
        bcn_pdf.fusionar(xml, pdf)
        self.assertEqual(xml["partes"][0]["modificaciones"], [])
        self.assertEqual(len(xml["partes"][1]["modificaciones"]), 1)


XML = """<?xml version="1.0" encoding="UTF-8"?>
<Norma xmlns="http://www.leychile.cl/esquemas" normaId="1" fechaVersion="2222-02-02" derogado="no derogado">
 <Identificador><TiposNumeros><TipoNumero><Tipo>DFL</Tipo><Numero>1</Numero></TipoNumero></TiposNumeros></Identificador>
 <Metadatos><TituloNorma>Muestra</TituloNorma></Metadatos>
 <EstructurasFuncionales>
  <EstructuraFuncional transitorio="no transitorio" tipoParte="Artículo" fechaVersion="2019-01-30" derogado="no derogado" idParte="1">
   <Texto>                                                  L. 9.382
     Art. 26. Pasados tres días después de la defunción,      Art. 6.º
no se podrá proceder a la inscripción sin decreto judicial.</Texto>
   <Metadatos><NombreParte presente="si">26 (DEL ART. 3)</NombreParte></Metadatos>
  </EstructuraFuncional>
 </EstructurasFuncionales>
</Norma>
"""


class PruebaXmlAnotacionAntesDelRotulo(unittest.TestCase):

    def test_rotulo_y_version(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, "m.xml")
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(XML)
            datos, h_in, h_out = bcn_xml.convertir(ruta, "1")
        a = datos["partes"][0]
        self.assertEqual(a["rotulo"], "Art. 26")
        self.assertEqual([m["texto"] for m in a["modificaciones"]], ["L. 9.382"])
        self.assertTrue(a["parrafos"][0].startswith("Pasados tres días"))
        self.assertEqual(datos["norma"]["fecha_version"], "2019-01-30")
        self.assertEqual(h_in - h_out, type(h_in)())   # no se perdió texto

    def test_rotulo_con_guion(self):
        self.assertEqual(bcn_xml.RE_ROTULO.match("Art. 1792-1. En las").group("rotulo"), "Art. 1792-1")


if __name__ == "__main__":
    unittest.main()
