# -*- coding: utf-8 -*-
"""
Arma pruebas/ley18010_muestra.pdf: un PDF de PRUEBA que imita la disposición del PDF
de Ley Chile (ficha al inicio, texto en una columna con incisos en sangría, anotaciones
en el margen derecho, «NOTA n.-» después del artículo, pie de página).

El texto de los artículos sale de pruebas/ley18010_muestra.xml. Las notas y anotaciones
son INVENTADAS para probar (citan una «Ley 99999» que no existe y dicen «texto de
prueba»): no son las de BCN. Para el trabajo real usa el PDF bajado de Ley Chile.

Uso:  python pruebas/armar_muestra_pdf.py      (necesita: pip install reportlab)
"""
import os
import sys
import textwrap

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from bcn_xml import convertir, recorrer

ANCHO, ALTO = letter
X_TEXTO, X_MARGEN = 60, 440
INTERLINEA, ARRIBA, ABAJO = 12, 60, 70

# Anotaciones de prueba: rótulo del artículo -> líneas del margen
ANOTACIONES = {
    "Artículo 1°": [["Ley 99999", "Art. 1 Nº 1 a)", "D.O. 01.02.2003"]],
    "Artículo 2°": [["NOTA 1"]],
    "Artículo 5º": [["LEY 99999", "Art. 2", "D.O. 01.02.2003"], ["Ley 99998", "Art. único", "D.O. 15.03.2010"]],
    "Artículo 4°": [["Ley 99999", "Art. 3", "D.O. 01.02.2003"]],
}
NOTAS = {
    "Artículo 2°": ["NOTA 1.-", "Texto de prueba de una nota, que no es una nota real de BCN y que "
                    "ocupa más de una línea para probar que se unen bien los cortes."],
}


class Pdf:
    def __init__(self, ruta):
        self.c = canvas.Canvas(ruta, pagesize=letter)
        self.pagina = 0
        self.nueva_pagina()

    def pie(self):
        self.c.setFont("Helvetica", 7)
        self.c.drawString(X_TEXTO, 40, "Biblioteca del Congreso Nacional de Chile - www.leychile.cl - "
                          "documento generado el 12-Dic-2026")
        self.c.drawRightString(ANCHO - 50, 40, "página %d de N" % self.pagina)

    def nueva_pagina(self):
        if self.pagina:
            self.pie()
            self.c.showPage()
        self.pagina += 1
        self.y = ALTO - ARRIBA

    def linea(self, texto, sangria=False, margen=None):
        if self.y < ABAJO:
            self.nueva_pagina()
        self.c.setFont("Courier", 9)
        self.c.drawString(X_TEXTO + (18 if sangria else 0), self.y, texto)
        if margen:
            self.c.setFont("Helvetica", 7)
            y = self.y
            for bloque in margen:
                for m in bloque:
                    self.c.drawString(X_MARGEN, y, m)
                    y -= 9
                y -= 4
        self.y -= INTERLINEA

    def parrafo(self, texto, margen=None, ancho=60):
        lineas = textwrap.wrap(texto, ancho)
        for i, l in enumerate(lineas):
            self.linea(l, sangria=(i == 0), margen=margen if i == 0 else None)

    def blanco(self):
        self.y -= INTERLINEA


def main():
    datos, _, _ = convertir(os.path.join(AQUI, "ley18010_muestra.xml"))
    ruta = os.path.join(AQUI, "ley18010_muestra.pdf")
    pdf = Pdf(ruta)
    n = datos["norma"]
    c = pdf.c
    c.setFont("Helvetica", 9)
    ficha = [("Tipo Norma", "%s %s" % (n["tipo"], n["numero"])),
             ("Fecha Publicación", "27-06-1981"), ("Fecha Promulgación", "23-06-1981"),
             ("Organismo", n["organismos"][0]),
             ("Título", "ESTABLECE NORMAS PARA LAS OPERACIONES DE CREDITO Y OTRAS"),
             (None, "OBLIGACIONES DE DINERO QUE INDICA"),
             ("Tipo Versión", "Última Versión De : 30-05-2024"), ("Inicio Vigencia", "30-05-2024"),
             ("Id Norma", "29438"), ("URL", "https://www.bcn.cl/leychile/N?i=29438&f=2024-05-30&p=")]
    for campo, valor in ficha:
        if campo:
            c.drawString(X_TEXTO, pdf.y, campo)
            c.drawString(X_TEXTO + 95, pdf.y, ":" + valor)
        else:
            c.drawString(X_TEXTO + 98, pdf.y, valor)
        pdf.y -= 12
    pdf.blanco()
    for p in datos["encabezado"]:
        pdf.parrafo(p)
    pdf.blanco()
    transitorios = False
    for p in recorrer(datos["partes"]):
        if p["tipo"] != "articulo":
            pdf.blanco()
            pdf.linea(p["rotulo"], sangria=True)
            if p["titulo"]:
                pdf.linea(p["titulo"], sangria=True)
            pdf.blanco()
            continue
        if p["transitorio"] and not transitorios:
            transitorios = True
            pdf.blanco()
            pdf.linea("Disposiciones transitorias", sangria=True)
            pdf.blanco()
        rotulo = p["rotulo"].replace(" transitorio", "")
        primero = "%s.- %s" % (rotulo, p["parrafos"][0]) if p["parrafos"] else "%s.- Derogado." % rotulo
        pdf.parrafo(primero, margen=ANOTACIONES.get(p["rotulo"]) if not p["transitorio"] else None)
        for t in p["parrafos"][1:]:
            pdf.parrafo(t)
        if p["rotulo"] in NOTAS and not p["transitorio"]:
            pdf.blanco()
            rot, texto = NOTAS[p["rotulo"]]
            pdf.linea(rot, sangria=True)
            pdf.parrafo(texto)
        pdf.blanco()
    for t in datos["promulgacion"]:
        pdf.parrafo(t)
    pdf.pie()
    c.save()
    print("listo:", ruta)


if __name__ == "__main__":
    main()
