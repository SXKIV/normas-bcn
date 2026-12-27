"""Prueba sin red de casos que aparecieron con el Código Civil (172986) y la
Constitución (242302) leídos solo desde el PDF. Los párrafos se arman a mano."""

import os
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import bcn_pdf  # noqa: E402
import bcn_xml  # noqa: E402


def parrafos(*textos):
    """Cada texto es un párrafo; «\\n» separa sus líneas."""
    return [{"texto": " ".join(t.split("\n")), "lineas": [object() for _ in t.split("\n")]}
            for t in textos]


def armar(*textos):
    _, _, raiz, _, _, _ = bcn_pdf.estructurar(parrafos(*textos))
    return raiz


class PruebaNormasLargas(unittest.TestCase):

    def test_parrafo_con_signo(self):
        raiz = armar("TITULO PRELIMINAR", "§ 1. De la ley", "Art. 1º. La ley es...",
                     "§ 2. Promulgación de la ley", "Art. 6º. La ley no obliga...")
        tit = raiz[0]
        self.assertEqual([p["tipo"] for p in tit["partes"]], ["parrafo", "parrafo"])

    def test_ley_anexa_del_dfl(self):
        raiz = armar("Artículo 2º.- Fíjase el siguiente texto refundido, coordinado y sistematizado del Código Civil.",
                     "Título I", "DE LAS PERSONAS", "Art. 54. Las personas son...",
                     "ARTICULO 3º: Fíjase el siguiente texto refundido, coordinado y sistematizado de la Ley sobre Registro Civil.",
                     "Título I", "DISPOSICIONES GENERALES", "Artículo 1.º Las inscripciones...",
                     "ARTICULOS TRANSITORIOS", "Artículo primero. Mientras...",
                     "ARTICULO 5º Derógase la ley Nº 17.999.")
        self.assertEqual([p["rotulo"] for p in raiz],
                         ["Artículo 2º", "Código Civil", "ARTICULO 3º", "Ley sobre Registro Civil", "ARTICULO 5º"])
        registro = raiz[3]
        self.assertEqual(registro["tipo_bcn"], bcn_pdf.LEY_ANEXA)
        self.assertEqual([p["rotulo"] for p in registro["partes"]], ["Título I", "ARTICULOS TRANSITORIOS"])
        self.assertFalse(registro["partes"][0]["transitorio"])
        self.assertFalse(raiz[-1]["transitorio"])

    def test_ley_anexa_en_el_html(self):
        import json_a_pdf
        raiz = armar("ARTICULO 3º: Fíjase el siguiente texto refundido, coordinado y sistematizado de la Ley sobre Registro Civil.",
                     "Título I", "DISPOSICIONES GENERALES", "Artículo 1.º Las inscripciones...")
        json_a_pdf._contador[0] = 0
        cuerpo = json_a_pdf.html_partes(raiz)
        json_a_pdf._contador[0] = 0
        indice = json_a_pdf.html_indice(raiz, True)
        self.assertIn('<h2 class="ley-nombre">Ley sobre Registro Civil</h2>', cuerpo)
        self.assertIn('class="i-div i-ley"', indice)

    def test_disposiciones_transitorias(self):
        raiz = armar("DISPOSICIONES TRANSITORIAS", "PRIMERA.- Mientras se dictan...",
                     "VIGÉSIMO NOVENA. Reglas especiales.", "DECIMOCTAVA.- Las modificaciones...")
        arts = [p for p in bcn_xml.recorrer(raiz) if p["tipo"] == "articulo"]
        self.assertEqual([a["rotulo"] for a in arts], ["PRIMERA", "VIGÉSIMO NOVENA", "DECIMOCTAVA"])
        self.assertTrue(all(a["transitorio"] for a in arts))

    def test_subtitulo_sin_numero(self):
        raiz = armar("CAPITULO IV", "GOBIERNO", "Presidente de la República",
                     "Artículo 24.- El gobierno...", "Ministros de Estado",
                     "Artículo 33.- Los Ministros...", "Composición y generación de la Cámara de Diputados y\ndel Senado",
                     "Artículo 47.- La Cámara...")
        cap = raiz[0]
        self.assertEqual([p["rotulo"] for p in cap["partes"]],
                         ["Presidente de la República", "Ministros de Estado",
                          "Composición y generación de la Cámara de Diputados y del Senado"])
        self.assertEqual(cap["partes"][1]["partes"][0]["rotulo"], "Artículo 33")

    def test_titulo_en_dos_lineas(self):
        raiz = armar("LIBRO SEGUNDO", "DE LOS BIENES, Y DE SU DOMINIO, POSESION, USO", "Y GOCE",
                     "Título I", "DE LAS VARIAS CLASES DE BIENES", "Art. 565. Los bienes...")
        self.assertEqual(raiz[0]["titulo"], "DE LOS BIENES, Y DE SU DOMINIO, POSESION, USO Y GOCE")
        self.assertEqual(raiz[0]["partes"][0]["rotulo"], "Título I")

    def test_rotulo_de_division(self):
        # Ley sobre Impuesto a la Renta (6368): «PARRAFO 6° De las…», «TITULO IV BIS»
        casos = {"PARRAFO 6° De las normas relativas a la": ("PARRAFO 6°", "De las normas relativas a la"),
                 "Párrafo 1°": ("Párrafo 1°", ""),
                 "TITULO IV BIS": ("TITULO IV BIS", ""),
                 "TITULO IV BIS Ley 21591": ("TITULO IV BIS", "Ley 21591"),
                 "Título XXII-A": ("Título XXII-A", ""),
                 "TITULO I DE LAS PERSONAS": ("TITULO I", "DE LAS PERSONAS")}
        for texto, (rotulo, resto) in casos.items():
            m = bcn_xml.RE_DIVISION.match(texto)
            self.assertEqual((m.group("rotulo"), m.group("resto")), (rotulo, resto), texto)

    def test_titulo_bis_no_se_confunde(self):
        raiz = armar("TITULO IV", "DEL IMPUESTO", "Artículo 58.- Se aplicará...",
                     "TITULO IV BIS", "DEL IMPUESTO ESPECIAL", "Artículo 64 bis.- Establécese...")
        self.assertEqual([(p["rotulo"], bcn_pdf.clave(p)) for p in raiz],
                         [("TITULO IV", "titulo iv"), ("TITULO IV BIS", "titulo iv bis")])

    def test_ley_renta(self):
        # DL 824: «Apruébase el siguiente texto…», artículos «ARTICULO 2°» propios de la ley
        # y «PRIMERA CATEGORIA» / «De las rentas…» agrupando Párrafos.
        raiz = armar("ARTICULO 1°.- Apruébase el siguiente texto de la Ley sobre Impuesto a la Renta.",
                     "TITULO I", "Normas Generales", "ARTICULO 1°.- Establécese...", "ARTICULO 2°.- Para...",
                     "TITULO II", "Del impuesto cedular por categorías", "ARTICULO 19°.- Las normas...",
                     "PRIMERA CATEGORIA", "De las rentas del capital y de las empresas\ncomerciales, industriales",
                     "Párrafo 1°", "De los contribuyentes", "ARTICULO 20°.- Establécese...",
                     "Párrafo 2°", "De los pequeños contribuyentes", "ARTICULO 22°.- Los...",
                     "SEGUNDA CATEGORIA", "De las rentas del trabajo", "PARRAFO 1°", "De la materia",
                     "ARTICULO 42°.- Se aplicará...")
        self.assertEqual([p["rotulo"] for p in raiz], ["ARTICULO 1°", "Ley sobre Impuesto a la Renta"])
        titulo2 = raiz[1]["partes"][1]
        cats = [p for p in titulo2["partes"] if p["tipo"] == "otro"]
        self.assertEqual([(c["rotulo"], c["titulo"]) for c in cats],
                         [("PRIMERA CATEGORIA", "De las rentas del capital y de las empresas comerciales, industriales"),
                          ("SEGUNDA CATEGORIA", "De las rentas del trabajo")])
        self.assertEqual([p["rotulo"] for p in cats[0]["partes"]], ["Párrafo 1°", "Párrafo 2°"])

    def test_articulo_transitorio_sin_numero(self):
        m = bcn_xml.RE_ROTULO.match("Artículo transitorio.- Se entenderá...")
        self.assertEqual(m.group("rotulo"), "Artículo transitorio")

    def test_anotaciones_con_fecha_en_otra_linea(self):
        L = type("L", (), {})
        lineas = []
        for i, t in enumerate(["LEY N° 20.050 Art.", "1° N° 33 D.O.", "26.08.2005",
                               "CPR Art. 58° D.O.", "24.10.1980", "L. 9.909, Art. 9º"]):
            l = L(); l.texto, l.pagina, l.top, l.bottom, l.alto = t, 1, i * 11, i * 11 + 9, 9
            lineas.append(l)
        mods = [m for _, m in bcn_pdf.armar_anotaciones(lineas)[0]]
        self.assertEqual([(m["norma"], m["detalle"], m["diario_oficial"]) for m in mods],
                         [("LEY N° 20.050", "Art. 1° N° 33", "2005-08-26"),
                          ("CPR", "Art. 58°", "1980-10-24"),
                          ("L. 9.909", "Art. 9º", None)])


if __name__ == "__main__":
    unittest.main()


class PruebaSeccionNumerada(unittest.TestCase):
    """Código Civil: la Ley 21.334 agregó «2. Nombre de las personas» (sin «§») entre el
    art. 58 y el 58 bis; su anotación al margen es de ese subtítulo, no del art. 58."""

    def test_subtitulo_numerado_es_division(self):
        raiz = armar("§ 1. División de las personas", "Art. 58. Las personas se dividen, además, en domiciliadas y transeúntes.",
                     "2. Nombre de las personas", "Artículo 58 bis.- Nombre es el conjunto de palabras...")
        self.assertEqual([p["rotulo"] for p in raiz], ["§ 1.", "2. Nombre de las personas"])
        self.assertEqual(raiz[1]["tipo"], "parrafo")
        self.assertEqual([p["rotulo"] for p in raiz[1]["partes"]], ["Artículo 58 bis"])

    def test_literal_numerado_no_es_division(self):
        # dentro de un artículo, «2. Los que...» seguido de más texto (no de un artículo)
        raiz = armar("Art. 10. Son incapaces:", "1. Los dementes", "2. Los impúberes",
                     "Art. 11. Texto.")
        self.assertEqual([p["rotulo"] for p in raiz], ["Art. 10", "Art. 11"])


class PruebaCodigoPenal(unittest.TestCase):
    """Formas que aparecieron con el PDF del Código Penal (1984)."""

    def test_rotulos_en_mayusculas_y_sin_espacio(self):
        raiz = armar("§ I.", "De los delitos.", "ARTÍCULO 1.", "Es delito...", "ART. 2.", "Las acciones...",
                     "ART.72.", "Cuando el delito...", "Art 318.", "El que pusiere...", "ART 485.", "Serán castigados...")
        self.assertEqual([p["rotulo"] for p in raiz[0]["partes"]],
                         ["ARTÍCULO 1", "ART. 2", "ART.72", "Art 318", "ART 485"])

    def test_subtitulo_en_mayusculas_con_punto(self):
        raiz = armar("§ 5.", "De las penas.", "ART. 26.", "La duración...",
                     "PENAS QUE LLEVAN CONSIGO OTRAS ACCESORIAS.", "ART. 27.", "Las penas de presidio...",
                     "INCISO SUPRIMIDO.", "ART. 28.", "Las penas...")
        par = raiz[0]
        self.assertEqual([p["rotulo"] for p in par["partes"]],
                         ["ART. 26", "PENAS QUE LLEVAN CONSIGO OTRAS ACCESORIAS."])
        sub = par["partes"][1]
        self.assertEqual([p["rotulo"] for p in sub["partes"]], ["ART. 27", "ART. 28"])
        self.assertEqual(sub["partes"][0]["parrafos"], ["Las penas de presidio...", "INCISO SUPRIMIDO."])

    def test_titulo_con_cero_por_o(self):
        # el PDF dice «CUART0» con cero: se reconoce, pero el rótulo queda como viene
        raiz = armar("TÍTULO TERCERO.", "DE LAS PENAS.", "ART. 89.", "Texto.",
                     "TÍTULO CUART0.", "DE LAS PENAS EN QUE INCURREN LOS QUE QUEBRANTAN LAS SENTENCIAS.",
                     "ART. 90.", "Texto.")
        self.assertEqual([(p["tipo"], p["rotulo"]) for p in raiz],
                         [("titulo", "TÍTULO TERCERO."), ("titulo", "TÍTULO CUART0.")])

    def test_seccion_numerada_bis(self):
        raiz = armar("§ 1.", "De los delitos.", "ART. 268 bis.", "El que diere falsa alarma...",
                     "1 bis. Atentados y amenazas contra fiscales del Ministerio\nPúblico y defensores penales públicos",
                     "ART. 268 ter.-", "El que atentare...")
        self.assertEqual([(p["tipo"], p["rotulo"]) for p in raiz][-1],
                         ("parrafo", "1 bis. Atentados y amenazas contra fiscales del Ministerio Público y defensores penales públicos"))
        self.assertEqual([p["rotulo"] for p in raiz[-1]["partes"]], ["ART. 268 ter"])

    def test_tabla_como_imagen(self):
        # «TABLA DEMOSTRATIVA» con la imagen debajo no es un subtítulo: es del artículo
        class Linea:
            imagen = None
        pars = parrafos("§ 1.", "De las penas.", "ART. 56.", "Las penas divisibles... en la siguiente:",
                        "TABLA DEMOSTRATIVA", "ART. 57.", "Cada grado...")
        pars[4]["lineas"] = [Linea()]
        pars[4]["lineas"][0].imagen = {"pagina": 25, "contenido": b"\xff\xd8\xff\xd9"}
        _, _, raiz, _, _, _ = bcn_pdf.estructurar(pars)
        art56 = raiz[0]["partes"][0]
        self.assertEqual([p["rotulo"] for p in raiz[0]["partes"]], ["ART. 56", "ART. 57"])
        self.assertEqual(art56["parrafos"][-1], "TABLA DEMOSTRATIVA")
        self.assertEqual(art56["imagenes"][0]["despues_del_parrafo"], 2)
