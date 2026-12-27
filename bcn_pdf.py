# -*- coding: utf-8 -*-
"""
PDF de Ley Chile  ->  JSON intermedio (modelo norma-bcn/1, ver modelo.md)

Qué hace:
  1. Lee el PDF que entrega Ley Chile para una norma (botón «Descargar» / «Imprimir»,
     con notas). El texto va en la columna principal y las anotaciones de cambios
     («Ley 20715 Art. 1 Nº 1 a) D.O. 13.12.2013») en el margen derecho.
  2. Lo convierte al JSON intermedio con divisiones, artículos, sus «NOTA n.-»
     (campo `notas`) y sus anotaciones al margen (campo `modificaciones`).
  3. Si ya existe el JSON hecho desde el XML (bcn_xml.py), le agrega las notas y
     anotaciones del PDF a cada artículo: el texto sigue saliendo del XML.
  4. Revisa que no se haya perdido texto y muestra un resumen.

Uso (en la Terminal, desde esta carpeta):
  python bcn_pdf.py 29438                         lee datos/pdf/29438.pdf
  python bcn_pdf.py 29438 --archivo Ley.pdf       lee un PDF que tengas en otra parte
  python bcn_pdf.py 29438 --solo-pdf              no toca el JSON del XML

El PDF se baja a mano desde www.bcn.cl/leychile (la norma, botón de descarga en PDF,
con notas) y se guarda como datos/pdf/<idNorma>.pdf. Leerlo no gasta consultas de la API.

Resultado:
  datos/json/<idNorma>.pdf.json   la norma leída solo desde el PDF
  datos/json/<idNorma>.json       si existía (del XML), queda con las notas y anotaciones
                                  del PDF y fuente "xml+pdf". Si vuelves a correr
                                  bcn_xml.py, corre después bcn_pdf.py otra vez.

Necesita pdfplumber:  pip install pdfplumber
"""

# ============================================================
#  ZONA EDITABLE
# ============================================================

CARPETA_PDF = "datos/pdf"
CARPETA_JSON = "datos/json"

# Dónde empieza la columna de anotaciones al margen, como fracción del ancho de la
# página (por ejemplo 0.68). None = la herramienta la busca sola (el espacio vacío
# más ancho entre el texto y las anotaciones).
MARGEN_DESDE = None

# Líneas que se descartan en todas las páginas (pie y encabezado que agrega Ley Chile).
LINEAS_DESCARTADAS = [
    r"^Biblioteca del Congreso Nacional",
    r"www\.leychile\.cl\s*-\s*documento generado",
    r"^p[áa]gina\s+\d+\s+de\s+\d+$",
    r"^\d+\s*/\s*\d+$",
]

# ============================================================
#  DE AQUÍ HACIA ABAJO NO SE TOCA
# ============================================================

import argparse
import collections
import datetime
import difflib
import json
import os
import re
import sys
import unicodedata

from bcn_xml import (AVISO, RE_DEROGADO_CON_NUMERO, FUENTE_CITA, MODELO, ORDINALES, RE_DIVISION, RE_ROTULO, RE_ROTULO_DISPOSICION,
                     URL_NORMA, guardar_imagen, huella, limpio, nombre_ley_anexa, recorrer)

try:
    import pdfplumber
except ImportError:  # se avisa recién al leer un PDF, para que --help funcione igual
    pdfplumber = None

RE_DESCARTE = [re.compile(r, re.I) for r in LINEAS_DESCARTADAS]

# Ficha del comienzo del PDF (en Helvetica, antes del texto en Courier):
#   Ley 18010 / título / organismo / «Publicación: 27-JUN-1981 | Promulgación: 23-JUN-1981» /
#   «Versión: Última Versión De : 04-JUN-2025» / «Ultima Modificación: ...» / «Url Corta: ...»
#   (otras descargas dicen «Fecha Publicación», «Fecha Promulgación», «Tipo Versión»)
RE_CAMPO_FICHA = re.compile(r"^(?P<campo>[A-ZÁÉÍÓÚ][\wáéíóúñ ]{2,30}?)\s*:\s*(?P<valor>.*)$")
FUENTE_TEXTO = "Courier"   # tipografía del texto de la norma

# «NOTA:», «NOTA 2.-», «NOTA: 2.-», «NOTA 1:», «NOTA N° 3.-» (en mayúsculas, al inicio del párrafo)
RE_NOTA = re.compile(r"^(?P<rotulo>NOTA(?:\s*:?\s*(?:N[°º]\s*)?\d+)?\s*(?:\.\s*-|:|\.|-|–)?)"
                     r"(?:\s+(?P<resto>.*))?$", re.S)
# Llamado a nota en el margen («NOTA 1.-», «VER NOTA 2.-»): marca dónde aplica la nota, no es un cambio.
RE_LLAMADO_NOTA = re.compile(r"^(?:VER\s+)?NOTA(?:\s*:?\s*\d+)?\s*(?:\.\s*-|\.|:)?$")

# Divisiones: «TITULO I», «Título preliminar», «CAPITULO II», «Párrafo 1°», «§ 2.», «LIBRO PRIMERO»
RE_TRANSITORIAS = re.compile(r"^(?:DISPOSICI[OÓ]N(?:ES)?|ART[IÍ]CULOS?|NORMAS?)\s+TRANSITORI[OA]S?\b"
                             r"|^(?:Disposici[óo]n(?:es)?|Art[íi]culos?|Normas?)\s+transitori[oa]s?\b")
RANGO = {"libro": 0, "titulo": 1, "capitulo": 2, "parrafo": 3, "seccion": 4, "otro": 1,
         "encabezado": 2.5, "subtitulo": 5}

# Artículo de un DFL que fija el texto de otra ley («ARTICULO 3º: Fíjase el siguiente texto
# refundido, coordinado y sistematizado de la Ley sobre Registro Civil»). Lo que sigue es
# otra ley: sus divisiones van en la raíz y sus transitorios no siguen a los anteriores.
LEY_ANEXA = "Texto refundido"   # tipo_bcn de la división que contiene una ley anexa
RE_TEXTO_REFUNDIDO = re.compile(r"^[:.\-–—\s]*(?:F[íi]jase|Apru[ée]base) el siguiente texto\b", re.I)

# Subtítulo sin número dentro de un Capítulo («Ministros de Estado», «Gobierno y
# Administración Regional»): párrafo corto de una o dos líneas, sin punto final, justo
# antes de un artículo o una división.
RE_SUBTITULO = re.compile(r"^(?!.*DEROGAD)[A-ZÁÉÍÓÚÑ][^.;:,]{2,120}$")
# … o numerado con romanos: «IV. Reglas relativas a la edad» (Código Civil, arts. 497 y ss.)
RE_SUBTITULO_ROMANO = re.compile(r"^[IVX]{1,5}\.\s+[A-ZÁÉÍÓÚÑ][^.;:]{2,120}$")
# … o en mayúsculas con punto final: «PENAS QUE LLEVAN CONSIGO OTRAS ACCESORIAS.» (Código Penal)
RE_SUBTITULO_MAYUS = re.compile(r"^(?!.*(?:DEROGAD|SUPRIMID))[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑÜ ,]{2,120}\.$")


class CoincidenciaEn:
    """Grupos de una coincidencia hallada en una copia corregida del texto, leídos del texto
    original (la corrección cambia letra por letra, así que las posiciones son las mismas)."""
    def __init__(self, m, texto):
        self.m, self.texto = m, texto

    def group(self, nombre):
        return self.texto[self.m.start(nombre):self.m.end(nombre)]


def buscar_division(t):
    """RE_DIVISION, aceptando un cero por una O en el número: «TÍTULO CUART0.» (Código Penal)."""
    m = RE_DIVISION.match(t)
    if m:
        return m
    corregido = re.sub(r"(?<=[A-ZÁÉÍÓÚ])0(?=\W|$)", "O", t)
    m = RE_DIVISION.match(corregido) if corregido != t else None
    return CoincidenciaEn(m, t) if m else None
TIPO_DIV = {"libro": "libro", "titulo": "titulo", "título": "titulo", "capitulo": "capitulo",
            "capítulo": "capitulo", "parrafo": "parrafo", "párrafo": "parrafo",
            "seccion": "seccion", "sección": "seccion", "§": "parrafo"}

# Comienzo de la fórmula de promulgación, después del último artículo
RE_PROMULGACION = re.compile(r"^(?:Y por cuanto|Por cuanto|Habi[ée]ndose cumplido|Reg[íi]strese|"
                             r"T[óo]mese raz[óo]n|An[óo]tese|Comun[íi]quese|Publ[íi]quese|Lo que transcribo)"
                             # firmas de la Junta de Gobierno: «JOSE T. MERINO CASTRO, Almirante, ...»
                             r"|^[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ. ]{8,},\s+[A-ZÁÉÍÓÚ][a-záéíóúñ]")

# Anotación al margen: «Ley 20715 / Art. 1 Nº 1 a) / D.O. 13.12.2013»
RE_DIARIO = re.compile(r"\bD\.\s?O\.\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\b")
RE_NORMA_MOD = re.compile(
    r"^(?:LEY|Ley|L\.|DL|D\.L\.|DFL|D\.F\.L\.|DTO|Dto\.|DS|D\.S\.|Decreto|DECRETO|CPR|"
    r"Resoluci[óo]n|RESOLUCI[OÓ]N|Auto Acordado|AUTO ACORDADO)(?:\b|(?<=\.))")
# Norma y detalle dentro del texto de la anotación, aunque vengan en la misma línea
# («LEY N° 20.050 Art. / 1° N° 33 D.O. / 26.08.2005», «L. 19.585 / Art. 1º, Nº 30»)
RE_NORMA_DETALLE = re.compile(
    r"^(?P<norma>(?:LEY|Ley|L\.|DL|D\.L\.|DFL|D\.F\.L\.|DTO|Dto\.|DS|D\.S\.|Decreto|DECRETO)"
    r"\s*(?:N[°º]\s*)?\d[\d.\-]*(?:/\d+)?|CPR)(?:\s*,?\s+(?P<detalle>.+?))?\s*(?:D\.\s?O\..*)?$")

MESES = {m: i + 1 for i, m in enumerate(
    "ene feb mar abr may jun jul ago sep oct nov dic".split())}


# ---------- utilidades ----------

def plano(s):
    """Sin tildes ni mayúsculas, para comparar."""
    return unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()


def fecha_iso(texto):
    """«27-06-1981», «27.06.1981» o «27-JUN-1981» -> «1981-06-27» (o None si no se entiende)."""
    texto = (texto or "").strip()
    m = re.match(r"^(\d{1,2})[-./](\d{1,2})[-./](\d{4})", texto)
    if m:
        d, mes, a = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = re.match(r"^(\d{1,2})[-./ ]([A-Za-z]{3})[A-Za-z]*[-./ ](\d{4})", texto)
        if not m or plano(m.group(2)) not in MESES:
            return None
        d, mes, a = int(m.group(1)), MESES[plano(m.group(2))], int(m.group(3))
    try:
        return datetime.date(a, mes, d).isoformat()
    except ValueError:
        return None


def unir_lineas(lineas):
    """Une las líneas de un párrafo; repara palabras cortadas con guion al final de línea."""
    unido = ""
    for t in lineas:
        t = t.strip()
        if unido.endswith("-") and len(unido) > 1 and unido[-2].isalpha() and t[:1].islower():
            unido = unido[:-1] + t
        else:
            unido = (unido + " " + t).strip()
    return limpio(unido)


# ---------- lectura del PDF: palabras -> líneas, separando el margen ----------

class Linea:
    __slots__ = ("pagina", "x0", "x1", "top", "bottom", "texto", "alto", "imagen")

    def __init__(self, pagina, palabras):
        palabras = sorted(palabras, key=lambda w: w["x0"])
        self.pagina = pagina
        self.x0 = palabras[0]["x0"]
        self.x1 = max(w["x1"] for w in palabras)
        self.top = min(w["top"] for w in palabras)
        self.bottom = max(w["bottom"] for w in palabras)
        self.alto = self.bottom - self.top
        self.texto = limpio(" ".join(w["text"] for w in palabras))
        self.imagen = None   # imagen que viene justo debajo de esta línea (ver leer_pdf)


def agrupar_lineas(pagina, palabras):
    """Junta palabras con casi el mismo alto en una línea."""
    lineas, actual, ref = [], [], None
    for w in sorted(palabras, key=lambda w: (round(w["top"]), w["x0"])):
        if actual and abs(w["top"] - ref) > max(2.0, (w["bottom"] - w["top"]) * 0.45):
            lineas.append(Linea(pagina, actual))
            actual = []
        if not actual:
            ref = w["top"]
        actual.append(w)
    if actual:
        lineas.append(Linea(pagina, actual))
    return sorted(lineas, key=lambda l: (l.top, l.x0))


def buscar_margen(paginas):
    """Busca la x donde empieza la columna de anotaciones: el tramo vertical vacío más
    ancho a la derecha del centro de la página (sumando todas las páginas)."""
    ancho = max(p["ancho"] for p in paginas)
    if MARGEN_DESDE:
        return ancho * MARGEN_DESDE
    paso = 2.0
    n = int(ancho / paso) + 1
    cubierto = [0] * n
    total = 0
    for p in paginas:
        for w in p["palabras"]:
            total += 1
            for i in range(int(w["x0"] / paso), min(n, int(w["x1"] / paso) + 1)):
                cubierto[i] += 1
    tolerancia = max(1, total // 500)   # unas pocas palabras sueltas no tapan el hueco
    mejor, inicio = (0, None), None
    desde, hasta = int(n * 0.45), int(n * 0.97)
    for i in range(desde, hasta + 1):
        vacio = i < hasta and cubierto[i] <= tolerancia
        if vacio and inicio is None:
            inicio = i
        elif not vacio and inicio is not None:
            if i - inicio > mejor[0] and i < hasta:  # debe haber texto a la derecha del hueco
                mejor = (i - inicio, (inicio + i) / 2 * paso)
            inicio = None
    if mejor[1] is None or mejor[0] * paso < 8:
        return None   # no hay columna de margen (PDF sin anotaciones)
    return mejor[1]


def leer_ficha(lineas):
    """Ficha de la página 1: primera línea «Ley 18010», luego título y organismo (separados por
    un espacio mayor), luego líneas «Campo: valor» (varias por línea, separadas por «|»)."""
    ficha = {"tipo_numero": None, "titulo": None, "organismos": []}
    if not lineas:
        return ficha
    ficha["tipo_numero"] = lineas[0].texto
    resto = lineas[1:]
    k = next((i for i, l in enumerate(resto) if RE_CAMPO_FICHA.match(l.texto.split("|")[0].strip())), len(resto))
    bloques, actual = [], []
    for i, l in enumerate(resto[:k]):
        if actual and l.top - resto[i - 1].bottom > l.alto * 0.6:
            bloques.append(actual)
            actual = []
        actual.append(l.texto)
    if actual:
        bloques.append(actual)
    if bloques:
        ficha["titulo"] = limpio(" ".join(bloques[0]))
    if len(bloques) > 1:
        ficha["organismos"] = [limpio(t) for b in bloques[1:] for t in b]
    for l in resto[k:]:
        for trozo in l.texto.split("|"):
            m = RE_CAMPO_FICHA.match(trozo.strip())
            if m:
                # «Publicación» y «Fecha Publicación», «Versión» y «Tipo Versión» son lo mismo
                campo = re.sub(r"^(?:fecha|tipo)\s+", "", plano(m.group("campo")).strip())
                ficha[campo] = m.group("valor").strip()
    return ficha


def leer_pdf(ruta):
    if pdfplumber is None:
        raise SystemExit("Falta pdfplumber. Instálalo con:  pip install pdfplumber")
    paginas = []
    with pdfplumber.open(ruta) as pdf:
        titulo_pdf = limpio((pdf.metadata or {}).get("Title") or "")
        for i, pag in enumerate(pdf.pages, 1):
            palabras = pag.extract_words(keep_blank_chars=False, use_text_flow=False, extra_attrs=["fontname"])
            paginas.append({"numero": i, "ancho": pag.width, "alto": pag.height, "palabras": palabras,
                            "imagenes": imagenes_de(pag)})

    # 1) Quitar pie y encabezado de página: las líneas de LINEAS_DESCARTADAS y las que se
    #    repiten iguales arriba o abajo en la mayoría de las páginas («Ley 18010»).
    lineas_pag = {p["numero"]: agrupar_lineas(p["numero"], p["palabras"]) for p in paginas}
    repetidas = collections.Counter()
    for p in paginas:
        for l in lineas_pag[p["numero"]]:
            if l.top < 50 or l.bottom > p["alto"] - 50:
                repetidas[l.texto] += 1
    repetidas = {t for t, n in repetidas.items() if len(paginas) >= 2 and n > len(paginas) / 2}
    if titulo_pdf:
        repetidas.add(titulo_pdf)   # «Ley 18010», arriba a la derecha de cada página
    for p in paginas:
        quitar = set()
        for l in lineas_pag[p["numero"]]:
            borde = l.top < 50 or l.bottom > p["alto"] - 50
            if any(r.search(l.texto) for r in RE_DESCARTE) or (borde and l.texto in repetidas):
                quitar.update(id(w) for w in p["palabras"]
                              if l.top - 1 <= w["top"] <= l.bottom and l.x0 - 1 <= w["x0"] <= l.x1)
        p["palabras"] = [w for w in p["palabras"] if id(w) not in quitar]

    # 2) Ficha del inicio (página 1): lo que está antes de la primera palabra en Courier
    ficha_lineas = []
    if paginas:
        p = paginas[0]
        tops = [w["top"] for w in p["palabras"] if FUENTE_TEXTO.lower() in (w.get("fontname") or "").lower()]
        if tops:
            corte = min(tops) - 1
            ficha_palabras = [w for w in p["palabras"] if w["top"] < corte]
            p["palabras"] = [w for w in p["palabras"] if w["top"] >= corte]
            ficha_lineas = agrupar_lineas(1, ficha_palabras)
    ficha = leer_ficha(ficha_lineas)

    # 3) Separar columna principal y margen
    limite = buscar_margen(paginas)
    texto, margen = [], []
    for p in paginas:
        izq = [w for w in p["palabras"] if limite is None or w["x0"] < limite]
        der = [w for w in p["palabras"] if limite is not None and w["x0"] >= limite]
        texto.extend(agrupar_lineas(p["numero"], izq))
        margen.extend(agrupar_lineas(p["numero"], der))
        # cada imagen va con la última línea de texto que está sobre ella
        for im in p["imagenes"]:
            if limite is not None and im["x0"] >= limite:
                continue
            arriba = [l for l in texto if l.pagina < p["numero"] or (l.pagina == p["numero"] and l.bottom <= im["top"] + 2)]
            if arriba:
                arriba[-1].imagen = im
    return ficha, texto, margen, limite


def imagenes_de(pag):
    """Imágenes grandes dentro de la página (no el logo del encabezado). Ley Chile pone
    algunas tablas como imagen (la «TABLA DEMOSTRATIVA» del art. 56 del Código Penal).
    Si es JPEG (filtro DCTDecode), los bytes del PDF ya son el archivo .jpg."""
    salida = []
    for im in pag.images:
        if im["width"] < 100 or im["top"] < 50 or im["bottom"] > pag.height - 50:
            continue
        filtros = im["stream"].get("Filter")
        filtros = filtros if isinstance(filtros, list) else [filtros]
        es_jpeg = any("DCT" in str(x) for x in filtros)
        try:
            contenido = im["stream"].get_data() if es_jpeg else None
        except Exception:   # flujo dañado: se avisa como imagen sin copiar
            contenido = None
        salida.append({"pagina": pag.page_number, "x0": im["x0"], "top": im["top"],
                       "contenido": contenido if contenido and contenido[:2] == b"\xff\xd8" else None})
    return salida


# ---------- columna principal: líneas -> párrafos ----------

# Subtítulo numerado sin «§» («2. Nombre de las personas», agregado por la Ley 21.334 al
# Código Civil): corto, empieza con mayúscula y no termina en puntuación
# También «1 bis. Atentados y amenazas contra fiscales del Ministerio Público…» (Código Penal)
RE_SECCION_NUMERADA = re.compile(r"^\d{1,2}(?:\.\s+|\s+(?:bis|ter|qu[áa]ter)\.\s+)[A-ZÁÉÍÓÚÑ][^.;:,]{2,100}$")


def armar_parrafos(lineas):
    """Un párrafo nuevo empieza con sangría o después de un espacio vertical mayor
    que el normal. Cada párrafo guarda sus líneas para ubicar las anotaciones."""
    por_pagina = collections.defaultdict(list)
    for l in lineas:
        por_pagina[l.pagina].append(l)
    izquierda, interlinea = {}, {}
    # Margen izquierdo común a todo el documento: en una página llena de
    # «Art. 107. Derogado.» (todas con sangría) la más común sería la sangría.
    general = collections.Counter(round(l.x0) for l in lineas).most_common(1)[0][0] if lineas else 0
    for pag, ls in por_pagina.items():
        xs = sorted(l.x0 for l in ls)
        izquierda[pag] = min(general, collections.Counter(round(x) for x in xs).most_common(1)[0][0])
        saltos = [b.top - a.top for a, b in zip(ls, ls[1:]) if b.top > a.top]
        interlinea[pag] = sorted(saltos)[len(saltos) // 2] if saltos else 12
    # borde derecho del texto: un subtítulo no llega hasta ahí, una línea cortada sí
    bordes = sorted(l.x1 for l in lineas)
    derecha = bordes[int(len(bordes) * 0.9)] if bordes else 0
    izq_min = min(izquierda.values()) if izquierda else 0
    parrafos, actual, anterior = [], [], None
    seccion_previa = False
    for l in lineas:
        sangria = l.x0 - izquierda[l.pagina] > 3
        # Un espacio mayor separa párrafos solo si la línea anterior cerró la frase: Ley
        # Chile deja líneas en blanco a mitad de un inciso para hacer sitio al margen.
        separado = (anterior is not None and anterior.pagina == l.pagina
                    and l.top - anterior.top > interlinea[l.pagina] * 1.45
                    and re.search(r"[.:;]\W*$", anterior.texto))
        # «NOTA: 2.-» puede venir sin sangría: siempre abre párrafo, y lo que sigue también
        nota = RE_LLAMADO_NOTA.match(l.texto) and not l.texto.startswith("VER")
        tras_nota = anterior is not None and RE_LLAMADO_NOTA.match(anterior.texto)
        seccion = (RE_SECCION_NUMERADA.match(l.texto) and l.x1 < derecha - (derecha - izq_min) * 0.25
                   and (anterior is None or re.search(r"[.:;]\W*$", anterior.texto)))
        if actual and (sangria or separado or nota or tras_nota or seccion or seccion_previa):
            parrafos.append(actual)
            actual = []
        actual.append(l)
        anterior = l
        seccion_previa = bool(seccion)
    if actual:
        parrafos.append(actual)
    return [{"texto": unir_lineas([l.texto for l in ls]), "lineas": ls} for ls in parrafos]


def nueva_parte(tipo, rotulo, titulo=None, transitorio=False, tipo_bcn=None):
    return {"tipo": tipo, "tipo_bcn": tipo_bcn, "id_parte": None, "nombre": None,
            "rotulo": rotulo, "titulo": titulo, "transitorio": transitorio, "derogado": False,
            "fecha_version": None, "parrafos": [], "notas": [], "modificaciones": [], "partes": []}


def nombre_de_rotulo(rotulo):
    m = re.match(r"^(?:Art[íi]culo|ART[ÍI]CULO|Art\.)\s+(.*)$", rotulo)
    return limpio(m.group(1).replace("transitorio", "")) if m else None


ENCABEZADO = {"notas": [], "modificaciones": []}   # marca de las líneas del encabezado


def estructurar(parrafos):
    """Recorre los párrafos y arma encabezado, partes (divisiones y artículos con sus
    notas) y promulgación. Devuelve también a qué parte pertenece cada línea."""
    encabezado, promulgacion, raiz = [], [], []
    pila = []            # divisiones abiertas: [(rango, parte)]
    articulo = None      # artículo en curso
    nota = None          # nota en curso
    transitorios = False
    en_promulgacion = False
    esperando_titulo = None
    titulo_abierto = None  # división cuyo título en mayúsculas puede seguir en otra línea
    dueno = {}           # id(Linea) -> parte (o None si es encabezado/promulgación)
    notas_encabezado = []
    grupos_trans = set()  # id() de las divisiones «DISPOSICIONES TRANSITORIAS»
    estilos_ley = set()   # cómo escribe sus artículos la ley anexa en curso («mayus» / «otro»)

    def agregar(parte):
        (pila[-1][1]["partes"] if pila else raiz).append(parte)

    def abre_parte(par):
        t = par["texto"] if par else ""
        return bool(RE_ROTULO.match(t) or (len(t) < 250 and buscar_division(t))
                    or (transitorios and RE_ROTULO_DISPOSICION.match(t)))

    for i, par in enumerate(parrafos):
        t = par["texto"]
        # «TABLA DEMOSTRATIVA» con la tabla (una imagen) debajo: es texto del artículo
        antes_de_imagen = any(getattr(l, "imagen", None) for l in par["lineas"])
        # En la zona de transitorios, «PRIMERA.-», «VIGÉSIMO NOVENA.» también son rótulos
        es_art = RE_ROTULO.match(t) or (transitorios and RE_ROTULO_DISPOSICION.match(t))
        es_div = buscar_division(t) if len(t) < 250 else None
        es_trans = RE_TRANSITORIAS.match(t) if len(t) < 120 else None
        es_nota = RE_NOTA.match(t)
        actual = None
        seguia_titulo, titulo_abierto = titulo_abierto, None

        if en_promulgacion:
            promulgacion.append(t)
        elif es_nota and (articulo or pila):
            nota = {"rotulo": limpio(es_nota.group("rotulo")), "parrafos": []}
            if es_nota.group("resto"):
                nota["parrafos"].append(limpio(es_nota.group("resto")))
            actual = articulo or pila[-1][1]
            actual["notas"].append(nota)
            esperando_titulo = None
        elif es_nota:
            # nota del encabezado (antes de la primera división o artículo)
            nota = {"rotulo": limpio(es_nota.group("rotulo")), "parrafos": []}
            if es_nota.group("resto"):
                nota["parrafos"].append(limpio(es_nota.group("resto")))
            notas_encabezado.append(nota)
            actual = ENCABEZADO
        elif es_trans and not es_art:
            transitorios = True
            div = nueva_parte("otro", t, transitorio=True, tipo_bcn=t)
            # dentro de una ley anexa del DFL, los transitorios son de esa ley
            base = [pila[0]] if pila and pila[0][1]["tipo_bcn"] == LEY_ANEXA else []
            (base[0][1]["partes"] if base else raiz).append(div)
            pila = base + [(RANGO["otro"], div)]
            grupos_trans.add(id(div))
            articulo = nota = esperando_titulo = None
            actual = div
        elif (not es_art and not es_div and articulo is not None and RE_SECCION_NUMERADA.match(t)
              and i + 1 < len(parrafos) and RE_ROTULO.match(parrafos[i + 1]["texto"])
              and not re.match(r"\d{1,2}\.\s", parrafos[i - 1]["texto"])):
            # «2. Nombre de las personas» entre dos artículos: un Párrafo sin «§» (si el
            # párrafo anterior también va numerado, es el último literal de una lista)
            div = nueva_parte("parrafo", t, transitorio=transitorios, tipo_bcn="Párrafo")
            while pila and pila[-1][0] >= RANGO["parrafo"] and id(pila[-1][1]) not in grupos_trans:
                pila.pop()
            agregar(div)
            pila.append((RANGO["parrafo"], div))
            articulo = nota = esperando_titulo = None
            actual = div
        elif es_div and not es_art:
            tipo = TIPO_DIV.get(plano(es_div.group("tipo")) or es_div.group("tipo"), "otro")
            div = nueva_parte(tipo, limpio(es_div.group("rotulo")), limpio(es_div.group("resto")) or None,
                              transitorio=transitorios, tipo_bcn=es_div.group("tipo"))
            div["nombre"] = limpio(es_div.group("rotulo")[len(es_div.group("tipo")):]) or None
            rango = RANGO[tipo]
            while pila and pila[-1][0] >= rango and id(pila[-1][1]) not in grupos_trans:
                pila.pop()
            agregar(div)
            pila.append((rango, div))
            articulo = nota = None
            esperando_titulo = div if not div["titulo"] else None
            actual = div
        elif es_art and RE_TEXTO_REFUNDIDO.match(es_art.group("resto")):
            # «ARTICULO 3º: Fíjase el siguiente texto refundido ... de la Ley sobre Registro
            # Civil»: lo que sigue es otra ley, que empieza en la raíz y sin transitorios.
            articulo = nueva_parte("articulo", limpio(es_art.group("rotulo")), tipo_bcn="Artículo")
            articulo["nombre"] = nombre_de_rotulo(articulo["rotulo"])
            articulo["parrafos"].append(limpio(es_art.group("resto")))
            pila, transitorios = [], False
            raiz.append(articulo)
            # La ley anexa va en una división propia, con el nombre que da el artículo, para
            # que se distinga en el índice y en el cuerpo. Nada la cierra salvo otra igual.
            nombre = nombre_ley_anexa(articulo["parrafos"][0])
            if nombre:
                ley = nueva_parte("otro", nombre, tipo_bcn=LEY_ANEXA)
                estilos_ley.clear()
                raiz.append(ley)
                pila = [(-1, ley)]
            nota = esperando_titulo = None
            actual = articulo
        elif es_art and pila and pila[0][1]["tipo_bcn"] == LEY_ANEXA and \
                es_art.group("rotulo").startswith("ARTICULO ") and \
                (raiz[-2]["rotulo"] or "").startswith("ARTICULO ") and estilos_ley == {"otro"}:
            # «ARTICULO 5º» en mayúsculas, como el que abrió la ley anexa, cuando esa ley
            # escribe sus artículos de otra forma («Art. 5.º»): vuelve al DFL
            articulo = nueva_parte("articulo", limpio(es_art.group("rotulo")), tipo_bcn="Artículo")
            articulo["nombre"] = nombre_de_rotulo(articulo["rotulo"])
            if limpio(es_art.group("resto")):
                articulo["parrafos"].append(limpio(es_art.group("resto")))
            pila, transitorios = [], False
            raiz.append(articulo)
            nota = esperando_titulo = None
            actual = articulo
        elif es_art:
            rotulo = limpio(es_art.group("rotulo"))
            trans = transitorios or "transitorio" in rotulo.lower()
            if pila and pila[0][1]["tipo_bcn"] == LEY_ANEXA:
                estilos_ley.add("mayus" if rotulo.startswith("ARTICULO ") else "otro")
            articulo = nueva_parte("articulo", rotulo, transitorio=trans,
                                   tipo_bcn="Artículo Transitorio" if trans else "Artículo")
            articulo["nombre"] = nombre_de_rotulo(rotulo)
            resto = limpio(es_art.group("resto"))
            if resto:
                articulo["parrafos"].append(resto)
            agregar(articulo)
            nota = esperando_titulo = None
            actual = articulo
        elif esperando_titulo is not None and len(t) < 200:
            esperando_titulo["titulo"] = t
            actual = esperando_titulo
            esperando_titulo = None
            titulo_abierto = actual if t.isupper() else None
        elif (seguia_titulo is not None and len(par["lineas"]) == 1 and t.isupper() and not antes_de_imagen
              and RE_SUBTITULO.match(t) and not abre_parte(par)):
            # «DE LOS BIENES, Y DE SU DOMINIO, POSESION, USO» / «Y GOCE»: el título sigue
            seguia_titulo["titulo"] = limpio(seguia_titulo["titulo"] + " " + t)
            actual = seguia_titulo
        elif (pila and len(par["lineas"]) == 1 and t.isupper() and RE_SUBTITULO.match(t) and not antes_de_imagen
              and i + 2 < len(parrafos) and len(parrafos[i + 1]["lineas"]) <= 3
              and len(parrafos[i + 1]["texto"]) < 200 and not re.search(r"[.;:]$", parrafos[i + 1]["texto"])
              and not abre_parte(parrafos[i + 1]) and abre_parte(parrafos[i + 2])):
            # Encabezado sin número con su nombre debajo («PRIMERA CATEGORIA» / «De las rentas
            # del capital…»): agrupa los Párrafos que siguen, hasta otro igual o un Título.
            while pila and pila[-1][0] >= RANGO["encabezado"] and id(pila[-1][1]) not in grupos_trans:
                pila.pop()
            div = nueva_parte("otro", t, transitorio=transitorios, tipo_bcn="Subtítulo")
            agregar(div)
            pila.append((RANGO["encabezado"], div))
            articulo = nota = None
            esperando_titulo = div
            actual = div
        elif (pila and len(par["lineas"]) <= 2 and not antes_de_imagen
              and (RE_SUBTITULO.match(t) or RE_SUBTITULO_ROMANO.match(t) or RE_SUBTITULO_MAYUS.match(t))
              and not RE_PROMULGACION.match(t)
              and abre_parte(parrafos[i + 1] if i + 1 < len(parrafos) else None)):
            # Subtítulo sin número («Ministros de Estado»): división dentro del Capítulo
            while pila and pila[-1][0] >= RANGO["subtitulo"]:
                pila.pop()
            div = nueva_parte("otro", t, transitorio=transitorios, tipo_bcn="Subtítulo")
            agregar(div)
            pila.append((RANGO["subtitulo"], div))
            articulo = nota = None
            actual = div
        elif nota is not None:
            nota["parrafos"].append(t)
            actual = articulo or (pila[-1][1] if pila else ENCABEZADO)
        elif articulo is not None and RE_PROMULGACION.match(t):
            en_promulgacion = True
            promulgacion.append(t)
        elif articulo is not None:
            articulo["parrafos"].append(t)
            actual = articulo
        elif pila:
            pila[-1][1]["parrafos"].append(t)
            actual = pila[-1][1]
        else:
            encabezado.append(t)
            actual = ENCABEZADO
        for l in par["lineas"]:
            dueno[id(l)] = actual
            im = getattr(l, "imagen", None)
            if im is not None and isinstance(actual, dict) and actual is not ENCABEZADO:
                actual.setdefault("imagenes", []).append(
                    {"_imagen": im, "despues_del_parrafo": len(actual["parrafos"])})

    # Artículos derogados: «Derogado.» / «DEROGADO» como único texto
    quitados = []        # ese texto no queda en el JSON; se guarda para la revisión
    for p in recorrer(raiz):
        if p["tipo"] == "articulo" and len(p["parrafos"]) == 1 and \
                re.fullmatch(r"DEROGADO[.\-\s]*", p["parrafos"][0], re.I):
            p["derogado"] = True
            quitados.append(p["parrafos"][0])
            p["parrafos"] = []
        elif p["tipo"] == "articulo" and len(p["parrafos"]) == 1 and RE_DEROGADO_CON_NUMERO.fullmatch(p["parrafos"][0]):
            p["derogado"] = True   # «(148). Derogado.»: el número antiguo se conserva
    return encabezado, notas_encabezado, raiz, promulgacion, dueno, quitados


# ---------- margen: líneas -> anotaciones ----------

def armar_anotaciones(margen):
    """Junta las líneas del margen en anotaciones. Una anotación termina en la línea
    con «D.O. dd.mm.aaaa», antes de una línea de norma («Ley 20715») o en un salto vertical
    grande. Si queda cortada por el cambio de página, sigue en la página siguiente."""
    anotaciones, actual, anterior = [], [], None
    llamados = []

    def cerrar():
        if actual:
            anotaciones.append(actual[:])
            actual.clear()

    for l in margen:
        if anterior is not None and (l.pagina != anterior.pagina or l.top - anterior.bottom > anterior.alto * 1.6):
            # una anotación sin «D.O.» que quedó cortada (por espacio o por cambio de página)
            # sigue en la próxima línea del margen, salvo que esa empiece otra anotación
            incompleta = actual and RE_NORMA_MOD.match(actual[0].texto) and \
                not RE_DIARIO.search(" ".join(x.texto for x in actual))
            if not (incompleta and not RE_NORMA_MOD.match(l.texto) and not RE_LLAMADO_NOTA.match(l.texto)):
                cerrar()
        if RE_LLAMADO_NOTA.match(l.texto):
            cerrar()
            llamados.append(l)
        elif RE_NORMA_MOD.match(l.texto) and actual and not RE_NORMA_MOD.match(actual[-1].texto):
            # «LEY 18840 / ART SEGUNDO / VII, a)» sin D.O., seguida de «Ley 20715 / ...»
            cerrar()
            actual.append(l)
        else:
            actual.append(l)
            # «D.O.» y la fecha pueden venir en líneas distintas
            if RE_DIARIO.search(" ".join(x.texto for x in actual)):
                cerrar()
        anterior = l
    cerrar()
    salida = []
    for ls in anotaciones:
        texto = limpio(" ".join(l.texto for l in ls))
        mod = {"texto": texto, "norma": None, "detalle": None, "diario_oficial": None}
        m = RE_DIARIO.search(texto)
        if m:
            try:
                mod["diario_oficial"] = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
            except ValueError:
                pass
        # norma y detalle solo si la primera línea es la norma y hay al menos una de detalle;
        # la de D.O., si está, va al final
        nd = RE_NORMA_DETALLE.match(texto)
        if nd and not RE_DIARIO.search(nd.group("detalle") or ""):
            mod["norma"] = limpio(nd.group("norma"))
            mod["detalle"] = limpio(nd.group("detalle")) or None
        salida.append((ls[0], mod))
    return salida, llamados


def ubicar(linea_margen, texto_por_pagina):
    """La línea de la columna principal a la altura de la anotación (o la anterior más cercana)."""
    candidatas = texto_por_pagina.get(linea_margen.pagina, [])
    mejor = None
    for l in candidatas:
        if l.top <= linea_margen.top + max(2.0, l.alto * 0.5):
            mejor = l
        else:
            break
    return mejor or (candidatas[0] if candidatas else None)


# ---------- conversión completa ----------

def guardar_imagenes(partes, id_norma):
    """Guarda en datos/img/<id>/ las imágenes que estructurar() dejó en las partes.
    Las que no son JPEG no se pueden copiar tal cual: se quitan y se cuentan para avisar."""
    sin_copiar = []
    n = 0
    for p in recorrer(partes):
        quedan = []
        for im in p.get("imagenes") or []:
            datos = im.pop("_imagen")
            if not datos["contenido"]:
                sin_copiar.append("%s (página %d)" % (p["rotulo"], datos["pagina"]))
                continue
            n += 1
            nombre = "pdf-p%d-%d.jpg" % (datos["pagina"], n)
            im.update(archivo=guardar_imagen(id_norma, nombre, datos["contenido"]), nombre=nombre,
                      tipo="image/jpeg")
            quedan.append({k: im[k] for k in ("archivo", "nombre", "tipo", "despues_del_parrafo")})
        if quedan:
            p["imagenes"] = quedan
        else:
            p.pop("imagenes", None)
    return sin_copiar


def convertir(ruta_pdf, id_norma=None):
    ficha, texto, margen, limite = leer_pdf(ruta_pdf)
    parrafos = armar_parrafos(texto)
    encabezado, notas_encabezado, partes, promulgacion, dueno, quitados = estructurar(parrafos)
    imagenes_sin_copiar = guardar_imagenes(partes, id_norma)

    texto_por_pagina = collections.defaultdict(list)
    for l in texto:
        texto_por_pagina[l.pagina].append(l)
    anotaciones, llamados = armar_anotaciones(margen)
    # Cada anotación va con la línea de texto que está a la altura de su primera línea. Con el
    # PDF real de la Ley 18.010 esto acierta también cuando Ley Chile apila varias seguidas.
    sin_lugar = []
    for primera, mod in anotaciones:
        l = ubicar(primera, texto_por_pagina)
        parte = dueno.get(id(l)) if l is not None else None
        if parte is None or parte is ENCABEZADO:
            sin_lugar.append(mod)
        else:
            parte["modificaciones"].append(mod)

    tipo_num = ficha["tipo_numero"] or ""
    m = re.match(r"^(.*?)\s+([\d.\-]+[A-Z]?)$", tipo_num)
    mv = re.search(r"De\s*:\s*(\S+)", ficha.get("version") or "")
    norma = {
        "id_norma": id_norma,
        "tipo": m.group(1) if m else (tipo_num or None),
        "numero": m.group(2) if m else None,
        "titulo": ficha["titulo"],
        "organismos": ficha["organismos"],
        "materias": [],
        "fecha_publicacion": fecha_iso(ficha.get("publicacion")),
        "fecha_promulgacion": fecha_iso(ficha.get("promulgacion")),
        "fecha_version": fecha_iso(mv.group(1)) if mv else None,
        "derogada": "derog" in plano(ficha.get("version")),
        "url": URL_NORMA.format(id=id_norma) if id_norma else None,
    }
    datos = {
        "modelo": MODELO,
        "norma": norma,
        "encabezado": encabezado,
        "notas": notas_encabezado,
        "partes": partes,
        "promulgacion": promulgacion,
        "fuente": {
            "cita": FUENTE_CITA,
            "tipo": "pdf",
            "archivo": ruta_pdf.replace(os.sep, "/"),
            # «Ultima Modificación: 30-MAY-2024 Ley 21673»: la fecha que el XML llama fechaVersion
            "ultima_modificacion": fecha_iso(ficha.get("ultima modificacion")),
            "obtenido": datetime.date.fromtimestamp(os.path.getmtime(ruta_pdf)).isoformat(),
            "aviso": AVISO,
        },
    }
    informe = {
        "limite_margen": limite,
        "h_texto_in": huella(l.texto for l in texto),
        "h_texto_out": huella(list(textos_de_salida(datos)) + quitados),
        "h_margen_in": huella(l.texto for l in margen),
        "h_margen_out": huella([mod["texto"] for _, mod in anotaciones] + [l.texto for l in llamados]),
        "sin_lugar": sin_lugar,
        "imagenes_sin_copiar": imagenes_sin_copiar,
        "llamados": len(llamados),
    }
    return datos, informe


def textos_de_salida(datos):
    yield from datos["encabezado"]
    for n in datos["notas"]:
        yield n["rotulo"]
        yield from n["parrafos"]
    yield from datos["promulgacion"]
    for p in recorrer(datos["partes"]):
        yield p["rotulo"] or ""
        if p["titulo"]:
            yield p["titulo"]
        yield from p["parrafos"]
        for n in p["notas"]:
            yield n["rotulo"]
            yield from n["parrafos"]


# ---------- fusión con el JSON del XML ----------

def clave(p):
    """«Artículo 6° bis» -> «6 bis»; «Art. 1.º» -> «1»; «ARTICULO UNICO» -> «unico»."""
    r = plano(p.get("rotulo") or "")
    r = re.sub(r"^(articulo|art\.)\s*", "", r)
    r = r.replace("transitorio", "")
    r = re.sub(r"[°º.\-–—:]", " ", r)
    if p.get("tipo") != "articulo" and not RE_DIVISION.match(p.get("rotulo") or ""):
        # subtítulo sin número: el XML a veces lo corta en la primera línea
        # («Del procedimiento para elaborar una Nueva Constitución»): bastan 6 palabras
        return " ".join(r.split()[:6])
    return " ".join(r.split())


def con_ambito(partes, ambito=""):
    """Recorre las partes junto con la ley anexa que las contiene («Ley sobre Registro
    Civil»; "" para la norma principal). Un DFL como el del Código Civil repite «Art. 26»
    en cada ley: emparejar dentro de cada una evita que un faltante corra a los demás."""
    for p in partes:
        if p["tipo"] != "articulo" and (p.get("tipo_bcn") or "").lower() in ("texto refundido", "doble articulado"):
            yield p, ambito
            for x in con_ambito(p["partes"], plano(p["rotulo"])):
                yield x
        else:
            yield p, ambito
            for x in con_ambito(p["partes"], ambito):
                yield x


def parecidos(a, b):
    """¿Es el mismo artículo? Cuenta cuántas palabras del texto más corto están en el
    otro (el XML a veces trae anotaciones mezcladas o viene cortado). Sin texto, sí."""
    pa, pb = (set(plano(" ".join(x["parrafos"])).split()) for x in (a, b))
    if not pa or not pb:
        return True
    return len(pa & pb) / min(len(pa), len(pb)) >= 0.5


# Qué se hace con el texto de cada artículo al juntar PDF y XML (ver comparar_texto)
USAR_PDF = {"ruido del margen", "derogado", "xml incompleto", "xml cortado"}


def _sin_espacios(s):
    return re.sub(r"\s+", "", plano(s))


def comparar_texto(x, p, margen_vecino=""):
    """Compara el texto de un artículo del XML con el del PDF, letra por letra y sin
    espacios (en el XML las anotaciones del margen quedan intercaladas y a veces cortan
    palabras: «concedid a»). Devuelve (categoría, lo que sobra en el XML, lo que falta):
      igual            mismo texto
      ruido del margen lo que sobra en el XML son las anotaciones del margen («L. 9.400»,
                       «CPR Art. 6° D.O. 24.10.1980»); el texto del PDF está completo
      derogado         el XML dice «Derogado. L. 19.585 Art. 1º, Nº 2»; el PDF, «Derogado»
      xml incompleto   además del ruido, al XML le falta texto que el PDF trae (se corta
                       a mitad de palabra o pierde una línea)
      xml cortado      el XML está limpio pero se corta a mitad de frase («segú»); el PDF sigue
      pdf distinto     el XML está limpio y el PDF trae algo más (p. ej. un subtítulo pegado)
      otra             otra diferencia: revisar a mano"""
    cx = _sin_espacios(" ".join(x["parrafos"]))
    cp = _sin_espacios(" ".join(p["parrafos"]))
    if cx == cp:
        return "igual", "", ""
    # anotaciones del artículo y de sus vecinos (una anotación puede quedar ubicada en el
    # artículo de al lado, según dónde cae en la página)
    margen = collections.Counter(_sin_espacios(" ".join(m["texto"] for m in p["modificaciones"]) + " "
                                               + margen_vecino) + "derogado.")
    ops = difflib.SequenceMatcher(None, cx, cp, autojunk=False).get_opcodes()
    sobra = "".join(cx[i1:i2] for op, i1, i2, j1, j2 in ops if op in ("delete", "replace"))
    falta = "".join(cp[j1:j2] for op, i1, i2, j1, j2 in ops if op in ("insert", "replace"))
    # letras que sobran en el XML y no están en ninguna anotación del margen
    ajenas = sum((collections.Counter(sobra) - margen).values())
    es_margen = sobra and ajenas <= max(3, len(sobra) // 4) and re.search(r"d\.o\.|art|^derogado|^l\.|ley", sobra)
    if p["derogado"] and not p["parrafos"] and cx.startswith("derogado") and len(cx) < 80:
        return "derogado", sobra, falta
    if es_margen and len(falta) <= max(3, len(cp) // 20):
        return "ruido del margen", sobra, falta
    if es_margen:
        return "xml incompleto", sobra, falta
    if not sobra and cp.startswith(cx) and not re.search(r"[.;:]$", cx):
        return "xml cortado", sobra, falta
    if not sobra:
        return "pdf distinto", sobra, falta
    return "otra", sobra, falta


def ruido_en_division(x, p):
    """Si los párrafos de una división del XML son su nombre más anotaciones del margen
    (las que el PDF le pone a esa división), devuelve lo que sobra; si no, \"\"."""
    cx = _sin_espacios(" ".join(x["parrafos"]))
    ct = _sin_espacios(" ".join(filter(None, [x.get("titulo"), p.get("titulo")])))
    margen = collections.Counter(_sin_espacios(" ".join(m["texto"] for m in p["modificaciones"])
                                               + (" (derogado)" if x["derogado"] else "")))
    ops = difflib.SequenceMatcher(None, cx, ct, autojunk=False).get_opcodes()
    sobra = "".join(cx[i1:i2] for op, i1, i2, j1, j2 in ops if op in ("delete", "replace"))
    if sobra and not (collections.Counter(sobra) - margen):
        return sobra
    return ""


def fusionar(xml, pdf):
    """Copia notas y modificaciones del PDF a los artículos y divisiones del JSON del XML.
    Empareja por ley anexa, rótulo y si es transitorio, en orden. Devuelve lo que no calzó."""
    def indice(datos):
        idx = collections.defaultdict(list)
        for p, ambito in con_ambito(datos["partes"]):
            grupo = "articulo" if p["tipo"] == "articulo" else "division"
            idx[(ambito, grupo, clave(p), p["transitorio"])].append(p)
        return idx
    destino = indice(xml)
    for lista in destino.values():
        for p in lista:
            p["notas"], p["modificaciones"] = [], []
    usados = collections.Counter()
    sin_par = []
    emparejados = set()   # artículos del XML que encontraron su par en el PDF
    sin_xml = []          # artículos del PDF que no encontraron par en el XML
    # anotaciones de los artículos vecinos en el PDF, para comparar_texto
    arts_pdf = [p for p in recorrer(pdf["partes"]) if p["tipo"] == "articulo"]
    vecinos = {}
    for n, p in enumerate(arts_pdf):
        vecinos[id(p)] = " ".join(m["texto"] for q in arts_pdf[max(0, n - 1):n + 2] if q is not p
                                  for m in q["modificaciones"])
    auditoria = []   # (ley, rótulo, categoría, acción, solo XML, solo PDF)
    for p, ambito in con_ambito(pdf["partes"]):
        # se recorren todas, también las que no traen nada que copiar: así el n-ésimo
        # «Art. 26» del PDF va con el n-ésimo del XML aunque los anteriores no tengan notas
        grupo = "articulo" if p["tipo"] == "articulo" else "division"
        k = (ambito, grupo, clave(p), p["transitorio"])
        candidatos = destino.get(k, [])
        if not candidatos:
            # el PDF y el XML pueden no coincidir en qué es transitorio: probar el otro
            otro = destino.get((ambito, grupo, clave(p), not p["transitorio"]), [])
            if len(otro) == 1:
                candidatos, k = otro, (ambito, grupo, clave(p), not p["transitorio"])
        if usados[k] >= len(candidatos):
            # el PDF puede dejar dentro de la ley anexa lo que el XML pone en la norma
            # principal (los artículos finales del DL 824 o sus transitorios): se acepta
            # la norma principal solo si queda una única parte libre con ese rótulo
            for mismo_trans in (True, False):
                libres = [kk for kk in destino if kk[1:3] == (grupo, clave(p)) and kk[0] == "" != ambito
                          and (kk[3] == p["transitorio"] or not mismo_trans)
                          and usados[kk] < len(destino[kk])]
                if len(libres) == 1:
                    k = libres[0]
                    candidatos = destino[k]
                    break
        if usados[k] < len(candidatos):
            par = candidatos[usados[k]]
            usados[k] += 1
            emparejados.add(id(par))
            if grupo == "articulo":
                cat, solo_x, solo_p = comparar_texto(par, p, vecinos.get(id(p), ""))
                accion = "texto del XML"
                if cat in USAR_PDF:
                    # el texto del PDF es el mismo de BCN, sin el ruido: se usa ese
                    par["parrafos"] = list(p["parrafos"])
                    par["derogado"] = par["derogado"] or p["derogado"]
                    accion = "texto del PDF"
                    if p.get("imagenes"):   # su lugar se cuenta en los párrafos del PDF
                        par["imagenes"] = p["imagenes"]
                if cat != "igual":
                    auditoria.append((ambito, par["rotulo"], cat, accion, solo_x[:300], solo_p[:300]))
                # tablas que vienen como imagen: el XML y el PDF deben traer las mismas
                ix, ip = len(par.get("imagenes") or []), len(p.get("imagenes") or [])
                if ix != ip:
                    if not ix:
                        par["imagenes"] = p["imagenes"]
                    auditoria.append((ambito, par["rotulo"], "imagenes distintas",
                                      "imágenes del PDF" if not ix else "imágenes del XML",
                                      "%d imagen(es)" % ix, "%d imagen(es)" % ip))
            elif par["parrafos"] and p["modificaciones"]:
                # «Excepciones relativas a la profesión u L. 19.335 / oficio de la mujer Art. 28»:
                # el XML repite el nombre de la división con la anotación del margen adentro
                sobra = ruido_en_division(par, p)
                if sobra:
                    # si la división está derogada, el XML lo dice en el texto: se conserva
                    par["parrafos"] = ["(DEROGADO)"] if "(derogado)" in sobra else []
                    auditoria.append((ambito, par["rotulo"], "ruido del margen", "nombre de la división", sobra, ""))
            if not p["notas"] and not p["modificaciones"]:
                continue
            par["notas"] = p["notas"]
            par["modificaciones"] = p["modificaciones"]
            if grupo == "articulo" and not parecidos(par, p):
                sin_par.append("%s (el texto del PDF no se parece al del XML: revisar)" % p["rotulo"])
        else:
            if grupo == "articulo":
                sin_xml.append(nombre_en_ambito(p["rotulo"], ambito))
            if p["notas"] or p["modificaciones"]:
                sin_par.append(p["rotulo"])
    sin_pdf = [nombre_en_ambito(p["rotulo"], ambito) for p, ambito in con_ambito(xml["partes"])
               if p["tipo"] == "articulo" and id(p) not in emparejados]
    xml["notas"] = pdf["notas"]
    xml["fuente"]["tipo"] = "xml+pdf"
    xml["fuente"]["archivo_pdf"] = pdf["fuente"]["archivo"]
    xml["fuente"]["verificacion"] = verificar(xml, pdf, sin_pdf, sin_xml, auditoria)
    return sin_par, auditoria


def nombre_en_ambito(rotulo, ambito):
    return "%s (%s)" % (rotulo, ambito) if ambito else rotulo


# Diferencias de texto que la fusión resuelve sola (usa el texto del PDF) y las que no
DIFERENCIAS_RESUELTAS = USAR_PDF
VEREDICTOS = {
    "coinciden": "El XML y el PDF son la misma versión y dicen lo mismo",
    "revisar": "Son la misma versión, pero hay diferencias que conviene revisar a mano",
    "distinta version": "El XML y el PDF no son la misma versión de la norma: baja ambos de nuevo",
}


def verificar(xml, pdf, sin_pdf, sin_xml, auditoria):
    """Veredicto del modo XML+PDF: ¿son la misma versión y el mismo texto?
    La fecha de versión del XML (fechaVersion) es la de la última modificación, la misma
    que el PDF trae en «Ultima Modificación» (no en «Última Versión De», que puede ser
    posterior: un cambio que entra en vigencia más adelante)."""
    nx, np_ = xml.get("norma") or {}, pdf.get("norma") or {}
    ultima = (pdf.get("fuente") or {}).get("ultima_modificacion")
    motivos, revisar = [], []
    if nx.get("fecha_version") and ultima and nx["fecha_version"] != ultima:
        motivos.append("versión del XML %s, última modificación según el PDF %s" % (nx["fecha_version"], ultima))
    elif not ultima:
        revisar.append("el PDF no dice la fecha de su última modificación: no se pudo comparar la versión")
    for campo in ("tipo", "numero"):
        a, b = (plano(d.get(campo) or "").replace(".", "").strip() for d in (nx, np_))
        # los códigos no traen número y la ficha del PDF junta tipo y nombre: «Código PENAL»
        # en el PDF, «Código» en el XML. Basta con que uno empiece con el otro.
        if a and b and not (a.startswith(b) or b.startswith(a)):
            motivos.append("%s: «%s» en el XML, «%s» en el PDF" % (campo, nx[campo], np_[campo]))
    if sin_pdf:
        revisar.append("%d artículo(s) del XML sin par en el PDF: %s" % (len(sin_pdf), ", ".join(sin_pdf[:10])))
    if sin_xml:
        revisar.append("%d artículo(s) del PDF sin par en el XML: %s" % (len(sin_xml), ", ".join(sin_xml[:10])))
    for ambito, rotulo, cat, accion, solo_x, solo_p in auditoria:
        if cat not in DIFERENCIAS_RESUELTAS and rotulo:
            # lo que trae de más cada uno, sin espacios (como en la auditoría)
            dif = "; ".join("solo en el %s: «%s»" % (k, v[:60] + ("…" if len(v) > 60 else ""))
                            for k, v in (("XML", solo_x), ("PDF", solo_p)) if v)
            revisar.append("%s: el texto difiere (%s), quedó el %s — %s"
                           % (nombre_en_ambito(rotulo, ambito), cat, accion, dif))
    veredicto = "distinta version" if motivos else "revisar" if revisar else "coinciden"
    arts = lambda d: sum(1 for p in recorrer(d["partes"]) if p["tipo"] == "articulo")
    return {
        "veredicto": veredicto,
        "resumen": VEREDICTOS[veredicto],
        "version_xml": nx.get("fecha_version"),
        "ultima_modificacion_pdf": ultima,
        "articulos_xml": arts(xml),
        "articulos_pdf": arts(pdf),
        "diferencias_resueltas": dict(collections.Counter(
            f[2] for f in auditoria if f[2] in DIFERENCIAS_RESUELTAS).most_common()),
        "motivos": motivos + revisar,
    }


def guardar_auditoria(auditoria, ruta):
    """Una fila por artículo cuyo texto difiere entre XML y PDF (se abre en Excel)."""
    import csv
    with open(ruta, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["ley", "articulo", "diferencia", "se usa", "solo en el XML", "solo en el PDF"])
        for fila in auditoria:
            w.writerow([fila[0] or "(norma principal)"] + list(fila[1:]))


# ---------- revisión ----------

def revisar(datos, inf):
    todas = list(recorrer(datos["partes"]))
    arts = [p for p in todas if p["tipo"] == "articulo"]
    perm = [p for p in arts if not p["transitorio"]]
    trans = [p for p in arts if p["transitorio"]]
    der = [p for p in arts if p["derogado"]]
    divs = [p for p in todas if p["tipo"] != "articulo"]
    n_notas = sum(len(p["notas"]) for p in todas) + len(datos["notas"])
    n_mods = sum(len(p["modificaciones"]) for p in todas)
    n = datos["norma"]
    print()
    print("%s %s — %s  (desde el PDF)" % (n["tipo"], n["numero"], (n["titulo"] or "")[:60]))
    print("  versión: %s" % n["fecha_version"])
    print("  divisiones: %d   artículos: %d permanentes + %d transitorios   derogados: %d"
          % (len(divs), len(perm), len(trans), len(der)))
    print("  notas: %d   anotaciones al margen: %d   llamados a nota en el margen: %d"
          % (n_notas, n_mods, inf["llamados"]))
    if inf["limite_margen"] is None:
        print("  · No encontré columna de anotaciones al margen")
    problemas = 0
    for p in arts:
        if not p["parrafos"] and not p["derogado"]:
            print("  ! %s no tiene texto" % p["rotulo"]); problemas += 1
    n_img = sum(len(p.get("imagenes") or []) for p in todas)
    if n_img:
        print("  imágenes (tablas): %d, guardadas en datos/img/%s/" % (n_img, n["id_norma"]))
    for donde in inf.get("imagenes_sin_copiar", []):
        print("  ! Imagen que no es JPEG, no se pudo copiar: %s" % donde); problemas += 1
    for mod in inf["sin_lugar"]:
        print("  ! Anotación al margen en el encabezado (no tiene dónde ir): %s" % mod["texto"]); problemas += 1
    for nombre, a, b in (("texto", "h_texto_in", "h_texto_out"), ("margen", "h_margen_in", "h_margen_out")):
        falta = inf[a] - inf[b]
        if falta:
            print("  ! Se perdieron %d caracteres del %s: %s"
                  % (sum(falta.values()), nombre, dict(falta.most_common(10))))
            problemas += 1
    print("  revisión: %s" % ("OK" if not problemas else "%d problema(s), ver arriba" % problemas))
    return problemas


def imprimir_veredicto(v):
    marca = {"coinciden": "OK", "revisar": "REVISAR", "distinta version": "NO COINCIDEN"}[v["veredicto"]]
    print()
    print("  Verificación XML + PDF: %s" % marca)
    print("  %s." % v["resumen"])
    print("  versión del XML: %s   última modificación según el PDF: %s"
          % (v["version_xml"], v["ultima_modificacion_pdf"]))
    print("  artículos: %d en el XML, %d en el PDF" % (v["articulos_xml"], v["articulos_pdf"]))
    if v["diferencias_resueltas"]:
        print("  diferencias resueltas con el texto del PDF: %s"
              % ", ".join("%s %d" % c for c in v["diferencias_resueltas"].items()))
    for m in v["motivos"]:
        print("  ! %s" % m)


def guardar(datos, ruta):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)


def main():
    ap = argparse.ArgumentParser(description="PDF de Ley Chile -> JSON intermedio (notas y anotaciones al margen)")
    ap.add_argument("id_norma", nargs="?", help="idNorma de Ley Chile (ej.: 29438); lee datos/pdf/<id>.pdf")
    ap.add_argument("--archivo", help="usar un PDF que está en otra parte")
    ap.add_argument("--solo-pdf", action="store_true", help="no agregar las notas al JSON del XML")
    a = ap.parse_args()
    if not a.id_norma and not a.archivo:
        ap.error("indica un idNorma o --archivo")
    ruta = a.archivo or os.path.join(CARPETA_PDF, "%s.pdf" % a.id_norma)
    if not os.path.exists(ruta):
        raise SystemExit(
            "No encuentro %s.\nBaja el PDF de la norma desde %s (botón de descarga en PDF,\n"
            "con notas) y guárdalo con ese nombre." % (ruta, URL_NORMA.format(id=a.id_norma)))
    if not a.id_norma:
        ap.error("el PDF no trae el idNorma: indícalo (python bcn_pdf.py 29438 --archivo ...)")
    datos, inf = convertir(ruta, a.id_norma)
    id_norma = a.id_norma
    problemas = revisar(datos, inf)
    destino = os.path.join(CARPETA_JSON, "%s.pdf.json" % id_norma)
    guardar(datos, destino)
    print("  guardado en", destino)

    ruta_xml = os.path.join(CARPETA_JSON, "%s.json" % id_norma)
    if not a.solo_pdf and os.path.exists(ruta_xml):
        with open(ruta_xml, encoding="utf-8") as f:
            xml = json.load(f)
        if xml.get("fuente", {}).get("tipo") not in ("xml", "xml+pdf"):
            print("  · %s no viene del XML: no lo toco" % ruta_xml)
        else:
            sin_par, auditoria = fusionar(xml, datos)
            guardar(xml, ruta_xml)
            print("  notas y anotaciones agregadas a", ruta_xml)
            ruta_aud = os.path.join(CARPETA_JSON, "%s.auditoria.csv" % id_norma)
            guardar_auditoria(auditoria, ruta_aud)
            cuenta = collections.Counter(f[2] for f in auditoria)
            print("  texto XML vs PDF: %s" % (", ".join("%s %d" % c for c in cuenta.most_common()) or "igual"))
            print("  detalle por artículo en", ruta_aud)
            for f in auditoria:
                if f[3] == "texto del XML" and f[2] == "otra":
                    print("  ! %s: el texto del XML y el del PDF difieren; quedó el del XML (revisar)" % f[1])
            for r in sin_par:
                print("  ! %s (del PDF) no calzó con ninguna parte del XML" % r)
            problemas += len(sin_par)
            imprimir_veredicto(xml["fuente"]["verificacion"])
            if xml["fuente"]["verificacion"]["veredicto"] == "distinta version":
                problemas += 1
    sys.exit(1 if problemas else 0)


if __name__ == "__main__":
    main()
