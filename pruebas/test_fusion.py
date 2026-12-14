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
        bcn_pdf.fusionar(xml, pdf)[0]
        menores = xml["partes"][2]["partes"][0]
        self.assertEqual([m["texto"] for m in menores["modificaciones"]], ["LEY 19968"])

    def test_transitorio_distinto_dentro_de_una_ley(self):
        xml = norma(ley("Código Civil", art("Art. 76", "del código")),
                    ley("Ley 16.271", art("Art. 76", "derogado")))
        pdf = norma(ley("Código Civil", art("Art. 76", "del código")),
                    ley("Ley 16.271", art("Art. 76", "derogado", ["LEY 19903"], transitorio=True)))
        self.assertEqual(bcn_pdf.fusionar(xml, pdf)[0], [])
        self.assertEqual(len(xml["partes"][1]["partes"][0]["modificaciones"]), 1)

    def test_avisa_si_el_texto_no_se_parece(self):
        xml = norma(art("Art. 5", "uno dos tres cuatro"))
        pdf = norma(art("Art. 5", "otra cosa muy distinta", ["Ley 1"]))
        self.assertEqual(len(bcn_pdf.fusionar(xml, pdf)[0]), 1)

    def test_orden_aunque_los_primeros_no_tengan_notas(self):
        xml = norma(art("Art. 1792", "primero"), art("Art. 1792", "segundo"))
        pdf = norma(art("Art. 1792", "primero"), art("Art. 1792", "segundo", ["L. 19.335"]))
        bcn_pdf.fusionar(xml, pdf)[0]
        self.assertEqual(xml["partes"][0]["modificaciones"], [])
        self.assertEqual(len(xml["partes"][1]["modificaciones"]), 1)


class PruebaRuidoDelMargen(unittest.TestCase):
    """El XML de BCN intercala las anotaciones del margen en el texto del artículo
    («L. 9.400 Eldecreto…»); la fusión debe quedarse con el texto limpio del PDF."""

    def test_ruido_en_el_texto_usa_el_pdf(self):
        xml = norma(art("Art. 6", "L. 9.400 Eldecreto supremo que manda promulgar una ley."))
        pdf = norma(art("Art. 6", "El decreto supremo que manda promulgar una ley.", ["L. 9.400"]))
        sin_par, auditoria = bcn_pdf.fusionar(xml, pdf)
        self.assertEqual(sin_par, [])
        self.assertEqual(xml["partes"][0]["parrafos"], ["El decreto supremo que manda promulgar una ley."])
        self.assertEqual(auditoria[0][2:4], ("ruido del margen", "texto del PDF"))

    def test_derogado_con_anotacion(self):
        x = art("Art. 29", "Derogado. L. 19.585 Art. 1º, Nº 2")
        p = art("Art. 29", "", ["L. 19.585 Art. 1º, Nº 2"])
        p["parrafos"], p["derogado"] = [], True
        self.assertEqual(bcn_pdf.comparar_texto(x, p)[0], "derogado")

    def test_xml_cortado(self):
        x = art("Art. 2183", "El comodatario es obligado según")
        p = art("Art. 2183", "El comodatario es obligado según las reglas generales.")
        self.assertEqual(bcn_pdf.comparar_texto(x, p)[0], "xml cortado")

    def test_pdf_con_subtitulo_pegado_conserva_el_xml(self):
        xml = norma(art("Art. 58", "Las personas se dividen en naturales."))
        pdf = norma(art("Art. 58", "Las personas se dividen en naturales. 2. Nombre de las personas"))
        auditoria = bcn_pdf.fusionar(xml, pdf)[1]
        self.assertEqual(xml["partes"][0]["parrafos"], ["Las personas se dividen en naturales."])
        self.assertEqual(auditoria[0][2:4], ("pdf distinto", "texto del XML"))

    def test_igual_no_va_a_la_auditoria(self):
        xml = norma(art("Art. 1", "La ley es una declaración"))
        pdf = norma(art("Art. 1", "La  ley es una\ndeclaración"))
        self.assertEqual(bcn_pdf.fusionar(xml, pdf)[1], [])

    def test_division_con_anotacion_en_el_nombre(self):
        x = bcn_pdf.nueva_parte("otro", "§ 3.")
        x["titulo"] = "§ 3. Excepciones relativas a la profesión u oficio de la mujer"
        x["parrafos"] = ["Excepciones relativas a la profesión u L. 19.335", "oficio de la mujer Art. 28, Nº 8"]
        p = bcn_pdf.nueva_parte("otro", "§ 3.")
        p["titulo"] = x["titulo"]
        p["modificaciones"] = [{"texto": "L. 19.335 Art. 28, Nº 8", "norma": "L. 19.335",
                                "detalle": "Art. 28, Nº 8", "diario_oficial": None}]
        xml, pdf = norma(x), norma(p)
        auditoria = bcn_pdf.fusionar(xml, pdf)[1]
        self.assertEqual(x["parrafos"], [])
        self.assertEqual(x["modificaciones"][0]["norma"], "L. 19.335")
        self.assertEqual(auditoria[0][3], "nombre de la división")

    def test_rotulo_bis_en_mayusculas(self):
        m = bcn_xml.RE_ROTULO.match("ARTICULO 14° BIS.- Derogado.")
        self.assertEqual(m.group("rotulo"), "ARTICULO 14° BIS")
        m = bcn_xml.RE_ROTULO.match("ARTICULO 2° TRANSITORIO.- Los impuestos")
        self.assertEqual(m.group("rotulo"), "ARTICULO 2° TRANSITORIO")

    def test_derogado_con_numero_antiguo(self):
        import json_a_pdf
        p = art("Art. 139", "(148). Derogado.")
        p["derogado"] = True
        h = json_a_pdf.html_articulo(p, 0)
        self.assertIn('(148). <span class="etiqueta">Derogado</span>', h)

    def test_planilla(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "a.csv")
            bcn_pdf.guardar_auditoria([("", "Art. 6", "ruido del margen", "texto del PDF", "l.9.400", "")], ruta)
            with open(ruta, encoding="utf-8-sig") as f:
                lineas = f.read().splitlines()
        self.assertTrue(lineas[0].startswith("ley;articulo;diferencia"))
        self.assertIn("(norma principal);Art. 6;ruido del margen", lineas[1])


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
