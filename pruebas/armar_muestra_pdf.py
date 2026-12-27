# -*- coding: utf-8 -*-
"""
Arma pruebas/ley18010_muestra.pdf: un PDF de PRUEBA que imita la disposición del PDF
de Ley Chile (encabezado «Ley 18010» en cada página, ficha en Helvetica, texto en Courier
10 con incisos en sangría, anotaciones en Courier en el margen derecho apiladas desde la
última línea del inciso, «NOTA n.-» después del artículo, pie de página).

El texto de los artículos sale de pruebas/ley18010_muestra.xml. Las notas y anotaciones
son INVENTADAS para probar (citan leyes 99997 a 99999, que no existen, y dicen «texto de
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
X_TEXTO, X_MARGEN = 73.5, 457.5
INTERLINEA, ARRIBA, ABAJO = 11, 82, 80

# Anotaciones de prueba: (rótulo del artículo, n° de inciso) -> anotaciones (listas de líneas)
ANOTACIONES = {
    ("Artículo 1°", 0): [["Ley 99999", "Art. 1 Nº 1 a)", "D.O. 01.02.2003"]],
    ("Artículo 2°", 2): [["NOTA 2.-"]],   # llamado a la nota que va después del art. 3
    ("Artículo 3°", 0): [["LEY 99997", "ART SEGUNDO", "VII, a)"], ["Ley 99999", "Art. 1 Nº 2", "D.O. 01.02.2003"]],
    ("Artículo 4°", None): [["LEY 99997", "ART SEGUNDO", "VII, b)", "VER NOTA 2.-"]],
    ("Artículo 5º", 0): [["LEY 99999", "Art. 2", "D.O.01.02.2003"]],
    ("Artículo 5º", 3): [["Ley 99998", "Art. único", "D.O. 15.03.2010"]],
}
NOTA_ENCABEZADO = ("  NOTA 1.-", "Texto de prueba de una nota del encabezado, que no es una nota real de BCN.")
NOTA_ART2 = ("NOTA: 2.-", "Texto de prueba de una nota, que no es una nota real de BCN y que "
             "ocupa más de una línea para probar que se unen bien los cortes.")


class Pdf:
    def __init__(self, ruta):
        self.c = canvas.Canvas(ruta, pagesize=letter)
        self.c.setTitle("Ley 18010")
        self.pagina = 0
        self.nueva_pagina()

    def bordes(self):
        self.c.setFont("Helvetica", 8)
        self.c.drawString(505, ALTO - 22, "Ley 18010")
        self.c.setFont("Helvetica", 9)
        self.c.drawString(105, 27, "Biblioteca del Congreso Nacional de Chile - www.leychile.cl - "
                          "documento generado el 12-Dic-2026")
        self.c.setFont("Helvetica", 7)
        self.c.drawString(510, 27, "página %d de N" % self.pagina)

    def nueva_pagina(self):
        if self.pagina:
            self.c.showPage()
        self.pagina += 1
        self.bordes()
        self.y = ALTO - ARRIBA
        self.y_margen = self.y

    def linea(self, texto, sangria=0):
        if self.y < ABAJO:
            self.nueva_pagina()
        self.c.setFont("Courier", 10)
        self.c.drawString(X_TEXTO + 6 * sangria, self.y, texto)
        self.y -= INTERLINEA
        return self.y + INTERLINEA

    def margen(self, anotaciones, y):
        """Apila las anotaciones desde la altura y, debajo de las anteriores."""
        y = min(y, self.y_margen)
        self.c.setFont("Courier", 10)
        for a in anotaciones:
            for m in a:
                self.c.drawString(X_MARGEN, y, m)
                y -= INTERLINEA
        self.y_margen = y

    def parrafo(self, texto, sangria=4, margen=None, ancho=56):
        y = None
        for i, l in enumerate(textwrap.wrap(texto, ancho, initial_indent=" " * sangria)):
            y = self.linea(l.strip(), sangria if i == 0 else 0)
        if margen:
            self.margen(margen, y)   # junto a la última línea del inciso

    def blanco(self, n=2):
        self.y -= INTERLINEA * n


def main():
    datos, _, _ = convertir(os.path.join(AQUI, "ley18010_muestra.xml"))
    ruta = os.path.join(AQUI, "ley18010_muestra.pdf")
    pdf = Pdf(ruta)
    c = pdf.c
    # ficha
    c.setFont("Helvetica-Bold", 20)
    c.drawString(70, ALTO - 95, "Ley 18010")
    c.setFont("Helvetica", 10)
    c.drawString(70, ALTO - 110, "ESTABLECE NORMAS PARA LAS OPERACIONES DE CREDITO Y OTRAS")
    c.drawString(70, ALTO - 122, "OBLIGACIONES DE DINERO QUE INDICA")
    c.drawString(70, ALTO - 140, "MINISTERIO DE HACIENDA")
    c.setFont("Helvetica", 9)
    c.drawString(70, ALTO - 164, "Publicación: 27-JUN-1981 | Promulgación: 23-JUN-1981")
    c.setFont("Helvetica", 8)
    c.drawString(70, ALTO - 177, "Versión: Última Versión De : 30-MAY-2024")
    c.drawString(70, ALTO - 189, "Ultima Modificación: 30-MAY-2024 Ley 99999")
    c.drawString(70, ALTO - 201, "Url Corta: https://bcn.cl/ejemplo")
    pdf.y = ALTO - 240
    for i, p in enumerate(datos["encabezado"]):
        y = pdf.linea(p[:60], 2) if i == 0 else None
        if i == 0:
            pdf.margen([["NOTA 1.-"]], y)
        else:
            pdf.parrafo(p, sangria=1)
    pdf.blanco()
    pdf.linea(NOTA_ENCABEZADO[0])
    pdf.parrafo(NOTA_ENCABEZADO[1], sangria=1)
    pdf.blanco()
    transitorios = False
    for p in recorrer(datos["partes"]):
        if p["tipo"] != "articulo":
            pdf.blanco()
            pdf.linea(p["rotulo"], 7)
            if p["titulo"]:
                pdf.linea(p["titulo"], 7)
            pdf.blanco()
            continue
        if p["transitorio"] and not transitorios:
            transitorios = True
            pdf.linea("ARTICULOS TRANSITORIOS", 4)
            pdf.blanco()
        rotulo = p["rotulo"].replace(" transitorio", "")
        clave = p["rotulo"] if not p["transitorio"] else None
        incisos = p["parrafos"] or ["DEROGADO.-"]
        for k, t in enumerate(incisos):
            texto = "%s- %s" % (rotulo, t) if k == 0 else t
            pdf.parrafo(texto, margen=ANOTACIONES.get((clave, k if p["parrafos"] else None)))
        if clave == "Artículo 3°":
            pdf.linea(NOTA_ART2[0])
            pdf.parrafo(NOTA_ART2[1])
        pdf.blanco()
    for t in datos["promulgacion"]:
        pdf.parrafo(t)
    c.save()
    print("listo:", ruta)


if __name__ == "__main__":
    main()
