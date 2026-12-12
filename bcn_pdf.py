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
  python bcn_pdf.py --archivo Ley-18010.pdf       lee un PDF que tengas en otra parte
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
import json
import os
import re
import sys
import unicodedata

from bcn_xml import (AVISO, FUENTE_CITA, MODELO, ORDINALES, RE_ROTULO, URL_NORMA,
                     huella, limpio, recorrer)

try:
    import pdfplumber
except ImportError:  # se avisa recién al leer un PDF, para que --help funcione igual
    pdfplumber = None

RE_DESCARTE = [re.compile(r, re.I) for r in LINEAS_DESCARTADAS]

# Ficha del comienzo del PDF: «Tipo Norma :Ley 18010», «Id Norma :29438», ...
CAMPOS_FICHA = ["Tipo Norma", "Fecha Publicación", "Fecha Promulgación", "Organismo",
                "Título", "Tipo Versión", "Inicio Vigencia", "Fin Vigencia", "Id Norma",
                "URL"]
RE_FICHA = re.compile(r"^(?P<campo>%s)\s*:\s*(?P<valor>.*)$"
                      % "|".join(re.escape(c) for c in CAMPOS_FICHA))

# «NOTA:», «NOTA 2.-», «NOTA 1:», «NOTA N° 3.-» (en mayúsculas, al inicio del párrafo)
RE_NOTA = re.compile(r"^(?P<rotulo>NOTA(?:\s+(?:N[°º]\s*)?\d+)?\s*(?:\.\s*-|:|\.|-|–)?)(?:\s+(?P<resto>.*))?$",
                     re.S)
# Llamado a nota en el margen («NOTA», «NOTA 1»): marca dónde aplica la nota, no es un cambio.
RE_LLAMADO_NOTA = re.compile(r"^NOTA(?:\s+\d+)?\.?$")

# Divisiones: «TITULO I», «Título preliminar», «CAPITULO II», «Párrafo 1°», «§ 2.», «LIBRO PRIMERO»
NUMERO_DIV = r"(?:[IVXLCDM]+|\d+\s*[°º]?|(?i:" + ORDINALES + r"|preliminar))\b\.?"
RE_DIVISION = re.compile(
    r"^(?P<rotulo>(?P<tipo>LIBRO|Libro|T[IÍ]TULO|T[íi]tulo|CAP[IÍ]TULO|Cap[íi]tulo|P[AÁ]RRAFO|P[áa]rrafo|"
    r"SECCI[OÓ]N|Secci[óo]n|§)\s*" + NUMERO_DIV + r")\s*(?:[.\-–—:]+\s*)?(?P<resto>.*)$", re.S)
RE_TRANSITORIAS = re.compile(r"^(?:DISPOSICI[OÓ]N(?:ES)?|ART[IÍ]CULOS?|NORMAS?)\s+TRANSITORI[OA]S?\b"
                             r"|^(?:Disposici[óo]n(?:es)?|Art[íi]culos?|Normas?)\s+transitori[oa]s?\b")
RANGO = {"libro": 0, "titulo": 1, "capitulo": 2, "parrafo": 3, "seccion": 4, "otro": 1}
TIPO_DIV = {"libro": "libro", "titulo": "titulo", "título": "titulo", "capitulo": "capitulo",
            "capítulo": "capitulo", "parrafo": "parrafo", "párrafo": "parrafo",
            "seccion": "seccion", "sección": "seccion", "§": "parrafo"}

# Comienzo de la fórmula de promulgación, después del último artículo
RE_PROMULGACION = re.compile(r"^(?:Y por cuanto|Por cuanto|Habi[ée]ndose cumplido|Reg[íi]strese|"
                             r"T[óo]mese raz[óo]n|An[óo]tese|Comun[íi]quese|Publ[íi]quese)", re.I)

# Anotación al margen: «Ley 20715 / Art. 1 Nº 1 a) / D.O. 13.12.2013»
RE_DIARIO = re.compile(r"\bD\.\s?O\.\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\b")
RE_NORMA_MOD = re.compile(
    r"^(?:LEY|Ley|DL|D\.L\.|DFL|D\.F\.L\.|DTO|Dto\.|DS|D\.S\.|Decreto|DECRETO|"
    r"Resoluci[óo]n|RESOLUCI[OÓ]N|Auto Acordado|AUTO ACORDADO)\b")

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
    __slots__ = ("pagina", "x0", "x1", "top", "bottom", "texto", "alto")

    def __init__(self, pagina, palabras):
        palabras = sorted(palabras, key=lambda w: w["x0"])
        self.pagina = pagina
        self.x0 = palabras[0]["x0"]
        self.x1 = max(w["x1"] for w in palabras)
        self.top = min(w["top"] for w in palabras)
        self.bottom = max(w["bottom"] for w in palabras)
        self.alto = self.bottom - self.top
        self.texto = limpio(" ".join(w["text"] for w in palabras))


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


def leer_pdf(ruta):
    if pdfplumber is None:
        raise SystemExit("Falta pdfplumber. Instálalo con:  pip install pdfplumber")
    paginas = []
    with pdfplumber.open(ruta) as pdf:
        for i, pag in enumerate(pdf.pages, 1):
            palabras = pag.extract_words(keep_blank_chars=False, use_text_flow=False)
            paginas.append({"numero": i, "ancho": pag.width, "palabras": palabras})

    # 1) Quitar pie/encabezado de cada página (líneas completas que calzan con LINEAS_DESCARTADAS)
    for p in paginas:
        quitar = set()
        for l in agrupar_lineas(p["numero"], p["palabras"]):
            if any(r.search(l.texto) for r in RE_DESCARTE):
                quitar.update(id(w) for w in p["palabras"] if l.top - 1 <= w["top"] <= l.bottom)
        p["palabras"] = [w for w in p["palabras"] if id(w) not in quitar]

    # 2) Ficha del inicio (página 1): ocupa todo el ancho, se lee antes de separar el margen
    ficha, crudo_ficha = {}, []
    if paginas:
        p = paginas[0]
        campo = None
        usadas = set()
        for l in agrupar_lineas(1, p["palabras"]):
            m = RE_FICHA.match(l.texto)
            if m:
                campo = m.group("campo")
                ficha[campo] = m.group("valor").strip()
            elif campo == "Título" and ficha.get("Título") and not ficha.get("Tipo Versión") and l.texto.isupper():
                ficha[campo] = limpio(ficha[campo] + " " + l.texto)   # título en varias líneas
            elif ficha:
                break
            else:
                continue
            crudo_ficha.append(l.texto)
            usadas.update(id(w) for w in p["palabras"] if l.top - 1 <= w["top"] <= l.bottom)
        p["palabras"] = [w for w in p["palabras"] if id(w) not in usadas]

    # 3) Separar columna principal y margen
    limite = buscar_margen(paginas)
    texto, margen = [], []
    for p in paginas:
        izq = [w for w in p["palabras"] if limite is None or w["x0"] < limite]
        der = [w for w in p["palabras"] if limite is not None and w["x0"] >= limite]
        texto.extend(agrupar_lineas(p["numero"], izq))
        margen.extend(agrupar_lineas(p["numero"], der))
    return ficha, crudo_ficha, texto, margen, limite


# ---------- columna principal: líneas -> párrafos ----------

def armar_parrafos(lineas):
    """Un párrafo nuevo empieza con sangría o después de un espacio vertical mayor
    que el normal. Cada párrafo guarda sus líneas para ubicar las anotaciones."""
    por_pagina = collections.defaultdict(list)
    for l in lineas:
        por_pagina[l.pagina].append(l)
    izquierda, interlinea = {}, {}
    for pag, ls in por_pagina.items():
        xs = sorted(l.x0 for l in ls)
        izquierda[pag] = collections.Counter(round(x) for x in xs).most_common(1)[0][0]
        saltos = [b.top - a.top for a, b in zip(ls, ls[1:]) if b.top > a.top]
        interlinea[pag] = sorted(saltos)[len(saltos) // 2] if saltos else 12
    parrafos, actual, anterior = [], [], None
    for l in lineas:
        sangria = l.x0 - izquierda[l.pagina] > 3
        separado = (anterior is not None and anterior.pagina == l.pagina
                    and l.top - anterior.top > interlinea[l.pagina] * 1.45)
        if actual and (sangria or separado):
            parrafos.append(actual)
            actual = []
        actual.append(l)
        anterior = l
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
    dueno = {}           # id(Linea) -> parte (o None si es encabezado/promulgación)
    sueltas = []         # notas que no se pudieron ubicar en una parte

    def agregar(parte):
        (pila[-1][1]["partes"] if pila else raiz).append(parte)

    for par in parrafos:
        t = par["texto"]
        es_art = RE_ROTULO.match(t)
        es_div = RE_DIVISION.match(t) if len(t) < 250 else None
        es_trans = RE_TRANSITORIAS.match(t) if len(t) < 120 else None
        es_nota = RE_NOTA.match(t)
        actual = None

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
            nota = {"rotulo": limpio(es_nota.group("rotulo")), "parrafos": []}
            if es_nota.group("resto"):
                nota["parrafos"].append(limpio(es_nota.group("resto")))
            sueltas.append(nota)
        elif es_trans and not es_art:
            transitorios = True
            div = nueva_parte("otro", t, transitorio=True, tipo_bcn=t)
            pila = [(RANGO["otro"], div)]
            raiz.append(div)
            articulo = nota = esperando_titulo = None
            actual = div
        elif es_div and not es_art:
            tipo = TIPO_DIV.get(plano(es_div.group("tipo")), "otro")
            div = nueva_parte(tipo, limpio(es_div.group("rotulo")), limpio(es_div.group("resto")) or None,
                              transitorio=transitorios, tipo_bcn=es_div.group("tipo"))
            div["nombre"] = limpio(es_div.group("rotulo")[len(es_div.group("tipo")):]) or None
            rango = RANGO[tipo]
            while pila and pila[-1][0] >= rango and pila[-1][1]["tipo"] != "otro":
                pila.pop()
            agregar(div)
            pila.append((rango, div))
            articulo = nota = None
            esperando_titulo = div if not div["titulo"] else None
            actual = div
        elif es_art:
            rotulo = limpio(es_art.group("rotulo"))
            trans = transitorios or "transitorio" in rotulo.lower()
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
        elif nota is not None:
            nota["parrafos"].append(t)
            actual = articulo or (pila[-1][1] if pila else None)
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
        for l in par["lineas"]:
            dueno[id(l)] = actual

    # Artículos derogados: «Derogado.» / «DEROGADO» como único texto
    quitados = []        # ese texto no queda en el JSON; se guarda para la revisión
    for p in recorrer(raiz):
        if p["tipo"] == "articulo" and len(p["parrafos"]) == 1 and \
                re.fullmatch(r"DEROGADO[.\-\s]*", p["parrafos"][0], re.I):
            p["derogado"] = True
            quitados.append(p["parrafos"][0])
            p["parrafos"] = []
    return encabezado, raiz, promulgacion, dueno, sueltas + [{"rotulo": "", "parrafos": quitados}]


# ---------- margen: líneas -> anotaciones ----------

def armar_anotaciones(margen):
    """Junta las líneas del margen en anotaciones. Una anotación termina en la línea
    con «D.O. dd.mm.aaaa»; un salto vertical grande también la corta."""
    anotaciones, actual, anterior = [], [], None
    llamados = []

    def cerrar():
        if actual:
            anotaciones.append(actual[:])
            actual.clear()

    for l in margen:
        if anterior is not None and (l.pagina != anterior.pagina or l.top - anterior.bottom > anterior.alto * 1.6):
            cerrar()
        if RE_LLAMADO_NOTA.match(l.texto):
            cerrar()
            llamados.append(l)
        else:
            actual.append(l)
            if RE_DIARIO.search(l.texto):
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
        # norma y detalle solo si hay una línea de norma, otra de detalle y la de D.O.
        if m and len(ls) >= 3 and RE_NORMA_MOD.match(ls[0].texto) and not RE_DIARIO.search(ls[0].texto):
            ultima = ls[-1].texto
            if RE_DIARIO.match(ultima):
                mod["norma"] = ls[0].texto
                mod["detalle"] = limpio(" ".join(l.texto for l in ls[1:-1]))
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

def convertir(ruta_pdf, id_norma=None):
    ficha, crudo_ficha, texto, margen, limite = leer_pdf(ruta_pdf)
    parrafos = armar_parrafos(texto)
    encabezado, partes, promulgacion, dueno, sueltas = estructurar(parrafos)

    texto_por_pagina = collections.defaultdict(list)
    for l in texto:
        texto_por_pagina[l.pagina].append(l)
    anotaciones, llamados = armar_anotaciones(margen)
    sin_lugar = []
    ultima_parte = None
    for primera, mod in anotaciones:
        l = ubicar(primera, texto_por_pagina)
        parte = dueno.get(id(l)) if l is not None else None
        if parte is None and l is not None and l.pagina > 1 and not texto_por_pagina.get(l.pagina):
            parte = ultima_parte
        if parte is None:
            sin_lugar.append(mod)
        else:
            parte["modificaciones"].append(mod)
            ultima_parte = parte

    id_norma = ficha.get("Id Norma") or id_norma
    tipo_num = ficha.get("Tipo Norma") or ""
    m = re.match(r"^(.*?)\s+([\d.\-]+[A-Z]?)$", tipo_num)
    version = ficha.get("Tipo Versión") or ""
    mv = re.search(r"De\s*:\s*(\S+)", version)
    organismo = ficha.get("Organismo")
    norma = {
        "id_norma": id_norma,
        "tipo": m.group(1) if m else (tipo_num or None),
        "numero": m.group(2) if m else None,
        "titulo": ficha.get("Título"),
        "organismos": [o.strip() for o in organismo.split(";")] if organismo else [],
        "materias": [],
        "fecha_publicacion": fecha_iso(ficha.get("Fecha Publicación")),
        "fecha_promulgacion": fecha_iso(ficha.get("Fecha Promulgación")),
        "fecha_version": fecha_iso(mv.group(1)) if mv else None,
        "derogada": bool(ficha.get("Fin Vigencia")) and "derog" in plano(version),
        "url": URL_NORMA.format(id=id_norma) if id_norma else None,
    }
    datos = {
        "modelo": MODELO,
        "norma": norma,
        "encabezado": encabezado,
        "partes": partes,
        "promulgacion": promulgacion,
        "fuente": {
            "cita": FUENTE_CITA,
            "tipo": "pdf",
            "archivo": ruta_pdf.replace(os.sep, "/"),
            "obtenido": datetime.date.fromtimestamp(os.path.getmtime(ruta_pdf)).isoformat(),
            "aviso": AVISO,
        },
    }
    informe = {
        "limite_margen": limite,
        "h_texto_in": huella(l.texto for l in texto),
        "h_texto_out": huella(textos_de_salida(datos, sueltas)),
        "h_margen_in": huella(l.texto for l in margen),
        "h_margen_out": huella([mod["texto"] for _, mod in anotaciones] + [l.texto for l in llamados]),
        "sueltas": sueltas,
        "sin_lugar": sin_lugar,
        "llamados": len(llamados),
    }
    return datos, informe


def textos_de_salida(datos, sueltas):
    yield from datos["encabezado"]
    yield from datos["promulgacion"]
    for p in recorrer(datos["partes"]):
        yield p["rotulo"] or ""
        if p["titulo"]:
            yield p["titulo"]
        yield from p["parrafos"]
        for n in p["notas"]:
            yield n["rotulo"]
            yield from n["parrafos"]
    for n in sueltas:
        yield n["rotulo"]
        yield from n["parrafos"]


# ---------- fusión con el JSON del XML ----------

def clave(p):
    """«Artículo 6° bis» -> «6 bis»; «Art. 1.º» -> «1»; «ARTICULO UNICO» -> «unico»."""
    r = plano(p.get("rotulo") or "")
    r = re.sub(r"^(articulo|art\.)\s*", "", r)
    r = r.replace("transitorio", "")
    r = re.sub(r"[°º.\-–—:]", " ", r)
    return " ".join(r.split())


def fusionar(xml, pdf):
    """Copia notas y modificaciones del PDF a los artículos y divisiones del JSON del XML.
    Empareja por rótulo (y por si es transitorio), en orden. Devuelve lo que no calzó."""
    def indice(datos):
        idx = collections.defaultdict(list)
        for p in recorrer(datos["partes"]):
            grupo = "articulo" if p["tipo"] == "articulo" else "division"
            idx[(grupo, clave(p), p["transitorio"])].append(p)
        return idx
    destino = indice(xml)
    for lista in destino.values():
        for p in lista:
            p["notas"], p["modificaciones"] = [], []
    usados = collections.Counter()
    sin_par = []
    for p in recorrer(pdf["partes"]):
        if not p["notas"] and not p["modificaciones"]:
            continue
        grupo = "articulo" if p["tipo"] == "articulo" else "division"
        k = (grupo, clave(p), p["transitorio"])
        candidatos = destino.get(k, [])
        if not candidatos:
            # el PDF y el XML pueden no coincidir en qué es transitorio: probar el otro
            otro = destino.get((grupo, clave(p), not p["transitorio"]), [])
            if len(otro) == 1:
                candidatos, k = otro, (grupo, clave(p), not p["transitorio"])
        if usados[k] < len(candidatos):
            par = candidatos[usados[k]]
            usados[k] += 1
            par["notas"] = p["notas"]
            par["modificaciones"] = p["modificaciones"]
        else:
            sin_par.append(p["rotulo"])
    xml["fuente"]["tipo"] = "xml+pdf"
    xml["fuente"]["archivo_pdf"] = pdf["fuente"]["archivo"]
    return sin_par


# ---------- revisión ----------

def revisar(datos, inf):
    todas = list(recorrer(datos["partes"]))
    arts = [p for p in todas if p["tipo"] == "articulo"]
    perm = [p for p in arts if not p["transitorio"]]
    trans = [p for p in arts if p["transitorio"]]
    der = [p for p in arts if p["derogado"]]
    divs = [p for p in todas if p["tipo"] != "articulo"]
    n_notas = sum(len(p["notas"]) for p in todas)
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
    for nota in inf["sueltas"]:
        if not nota["rotulo"]:
            continue   # texto «Derogado.» quitado de los artículos derogados
        print("  ! %s aparece antes del primer artículo: no tiene dónde ir" % nota["rotulo"]); problemas += 1
    for mod in inf["sin_lugar"]:
        print("  ! Anotación al margen fuera de un artículo o división: %s" % mod["texto"]); problemas += 1
    for nombre, a, b in (("texto", "h_texto_in", "h_texto_out"), ("margen", "h_margen_in", "h_margen_out")):
        falta = inf[a] - inf[b]
        if falta:
            print("  ! Se perdieron %d caracteres del %s: %s"
                  % (sum(falta.values()), nombre, dict(falta.most_common(10))))
            problemas += 1
    print("  revisión: %s" % ("OK" if not problemas else "%d problema(s), ver arriba" % problemas))
    return problemas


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
    datos, inf = convertir(ruta, a.id_norma)
    id_norma = datos["norma"]["id_norma"] or a.id_norma
    if not id_norma:
        raise SystemExit("El PDF no trae «Id Norma»: indica el idNorma (python bcn_pdf.py 29438 --archivo ...)")
    if a.id_norma and datos["norma"]["id_norma"] and a.id_norma != datos["norma"]["id_norma"]:
        print("  ! Ojo: pediste %s pero el PDF dice Id Norma %s" % (a.id_norma, datos["norma"]["id_norma"]))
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
            sin_par = fusionar(xml, datos)
            guardar(xml, ruta_xml)
            print("  notas y anotaciones agregadas a", ruta_xml)
            for r in sin_par:
                print("  ! %s (del PDF) no calzó con ninguna parte del XML" % r)
            problemas += len(sin_par)
    sys.exit(1 if problemas else 0)


if __name__ == "__main__":
    main()
