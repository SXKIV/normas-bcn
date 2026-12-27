# -*- coding: utf-8 -*-
"""
XML de BCN  ->  JSON intermedio (modelo norma-bcn/1, ver modelo.md)

Qué hace:
  1. Baja el XML oficial de una norma desde Ley Chile (o usa uno que ya tengas).
  2. Lo convierte al JSON intermedio: títulos, artículos, transitorios, derogados,
     con los incisos ya unidos (sin los cortes a 60 caracteres).
  3. Revisa que no se haya perdido texto y muestra un resumen.

Uso (en la Terminal, desde esta carpeta):
  python bcn_xml.py 29438                         baja la Ley 18.010 con la API y la convierte
  python bcn_xml.py 29438 --rehacer               vuelve a bajarla aunque ya esté guardada
  python bcn_xml.py 29438 --antiguo               usa la dirección antigua (obtxml), sin clave
  python bcn_xml.py 29438 --api                   fuerza la API nueva aunque USAR_DIRECCION_ANTIGUA = True
  (Por defecto USAR_DIRECCION_ANTIGUA = False: se usa la API nueva con la clave de .env.)
  python bcn_xml.py --archivo datos/xml/29438.xml usa un XML que ya tienes (no gasta consultas)

Antes de usar la API: crea un archivo llamado .env en esta carpeta con una sola línea:
  LEYCHILE_API_KEY=tu-clave-aquí
(.gitignore impide que ese archivo se suba a GitHub. Nunca pongas la clave en este código.)

Resultado: datos/json/<idNorma>.json  (el XML bajado queda en datos/xml/)
Solo usa la librería estándar de Python: no hay que instalar nada.
"""

# ============================================================
#  ZONA EDITABLE
# ============================================================

# API nueva de Ley Chile (documentación: https://www.bcn.cl/leychile/api/docs).
# La clave va en la dirección, en el parámetro "secret".
URL_API = "https://www.bcn.cl/leychile/api/v1/servicio/7/"
PARAMETRO_NORMA = "idNorma"       # nombre del parámetro de /servicio/7/ para la norma
# Dirección antigua, sin clave (puede dejar de funcionar en cualquier momento)
URL_ANTIGUA = "https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma={id}"
# Por defecto se usa la API nueva con la clave de .env (False).
# Si la API falla o no hay clave, cambia a True o usa --antiguo.
USAR_DIRECCION_ANTIGUA = False

URL_NORMA = "https://www.bcn.cl/leychile/navegar?idNorma={id}"
CARPETA_XML = "datos/xml"
CARPETA_JSON = "datos/json"
CARPETA_IMG = "datos/img"     # imágenes que trae la norma (tablas), por id de norma
ARCHIVO_CONSUMO = "datos/consumo.json"   # cuenta las consultas a la API
LIMITE_DIARIO = 450               # BCN permite 500 cada 24 horas; dejamos margen
SEGUNDOS_ENTRE_CONSULTAS = 2      # para no cargar el servicio

# Atribución exigida por las condiciones de uso (sección 9)
FUENTE_CITA = "Ley Chile – Biblioteca del Congreso Nacional"
AVISO = ("Texto no oficial, preparado para estudio; no constituye interpretación ni "
         "pronunciamiento de la Biblioteca del Congreso Nacional. La versión oficial "
         "está en www.leychile.cl")

# ============================================================
#  DE AQUÍ HACIA ABAJO NO SE TOCA
# ============================================================

import argparse
import base64
import binascii
import collections
import datetime
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

MODELO = "norma-bcn/1"

# tipoParte de BCN -> tipo normalizado del modelo
TIPOS = {
    "libro": "libro", "título": "titulo", "titulo": "titulo",
    "capítulo": "capitulo", "capitulo": "capitulo",
    "párrafo": "parrafo", "parrafo": "parrafo",
    "sección": "seccion", "seccion": "seccion",
    "artículo": "articulo", "articulo": "articulo",
    "artículo transitorio": "articulo", "articulo transitorio": "articulo",
    # Constitución: «PRIMERA.- …», «VIGÉSIMO NOVENA. …» (el grupo que las contiene
    # también viene como «Disposición Transitoria»; ese queda como división, ver abajo).
    "disposición transitoria": "articulo", "disposicion transitoria": "articulo",
}

# "Artículo 1°-", "Artículo 5º.-", "Artículo 6° bis.-", "Art. 1.º",
# "Artículo 1° transitorio.-", "ARTICULO UNICO.-"
ORDINALES = (r"[úu]nico|primero|segundo|tercero|cuarto|quinto|sexto|s[ée]ptimo|octavo|"
             r"noveno|d[ée]cimo|und[ée]cimo|duod[ée]cimo|final")
# «DISPOSICIONES TRANSITORIAS (Arts 1-17)», «ARTICULOS TRANSITORIOS»: nombre de un grupo
RE_ENCABEZADO_TRANSITORIAS = re.compile(
    r"^(?:DISPOSICI[OÓ]N(?:ES)?|ART[IÍ]CULOS?|NORMAS?)\s+TRANSITORI[OA]S?\b[^.]{0,40}$", re.I)

RE_ROTULO = re.compile(
    # «Art. 2.», y en el Código Penal también «ART. 2.», «ART.72.», «Art 318.»
    r"^(?P<rotulo>(?:(?:Art[íi]culo|ART[ÍI]CULO)\s+|(?:Art|ART)(?:\.\s*|\s+))"
    r"(?:(?:\d+(?:-\d+)?(?:\s*\.?\s*[°º])?|(?i:" + ORDINALES + r")\b)"
    r"(?:\s+(?i:bis|ter|qu[áa]ter|quinquies|sexies|septies|octies|nonies|decies)\b"
    r"|\s+[A-Z](?=\s*[.\-–—]))?"
    r"(?:\s+(?i:transitorio))?"
    # «Artículo transitorio.-» (sin número, cuando es el único)
    r"|(?:transitorio|TRANSITORIO)(?=\s*[.\-–—])))"
    r"\s*(?:[.:\-–—]+\s*)?(?P<resto>.*)$",
    re.S)

# Rótulo de una «Disposición Transitoria»: el ordinal en mayúsculas al comienzo
# («PRIMERA.-», «DECIMOPRIMERA.-», «VIGÉSIMO NOVENA.», «QUINCUAGÉSIMA PRIMERA.»).
_ORDINAL_MAYUS = (r"(?:[ÚU]NIC|PRIMER|SEGUND|TERCER|CUART|QUINT|SEXT|S[ÉE]PTIM|SETIM|OCTAV|NOVEN|"
                  r"D[ÉE]CIM|UND[ÉE]CIM|DUOD[ÉE]CIM|VIG[ÉE]SIM|TRIG[ÉE]SIM|CUADRAG[ÉE]SIM|"
                  r"QUINCUAG[ÉE]SIM|SEXAG[ÉE]SIM)[A-ZÁÉÍÓÚÑ]*")
RE_ROTULO_DISPOSICION = re.compile(
    r"^(?P<rotulo>" + _ORDINAL_MAYUS + r"(?:\s+" + _ORDINAL_MAYUS + r")?)\s*[.\-–—]+\s*(?P<resto>.*)$",
    re.S)


# Nombre de esa otra ley: «… sistematizado de la Ley sobre Registro Civil.» -> «Ley sobre Registro Civil»
RE_NOMBRE_REFUNDIDO = re.compile(r"\b(?:sistematizado,?|Apru[ée]base el siguiente texto)\s+(?:del|de\s+la|de)\s+"
                                 r"(?P<nombre>.+?)[.:]?$", re.I | re.S)


def nombre_ley_anexa(texto):
    """Nombre de la ley que fija un artículo «Fíjase el siguiente texto refundido…»,
    tal como lo dice ese artículo (con la primera letra en mayúscula)."""
    m = RE_NOMBRE_REFUNDIDO.search(texto or "")
    if not m:
        return None
    nombre = limpio(m.group("nombre"))
    return nombre[:1].upper() + nombre[1:]

# Anotación al margen suelta («L. 9.382», «L. 19.585», «Ley 20630»)
# Artículo derogado que conserva su numeración antigua: «(148). Derogado.»
RE_DEROGADO_CON_NUMERO = re.compile(r"\(\d+\)\.?\s*DEROGADO[.\-\s]*", re.I)

RE_ANOTACION_SUELTA = re.compile(r"^(?:L\.|LEY|Ley|D\.L\.|DL|D\.F\.L\.|DFL)\s*(?:N[°º]\s*)?\d[\d.]*$")

# Rótulo de una división: «TITULO I», «Título preliminar», «CAPITULO II», «Párrafo 1°»,
# «§ 2.», «LIBRO PRIMERO», «TITULO IV BIS», «Título XXII-A». Lo que sigue es su nombre.
NUMERO_DIV = (r"(?:(?:[IVXLCDM]+(?:-[A-Z](?![A-Za-z]))?|(?i:" + ORDINALES + r"|preliminar))\b"
              r"|\d+(?:\s*[°º])?)"
              r"(?:\s+(?:bis|BIS|Bis|ter|TER|Ter|qu[áa]ter|QU[ÁA]TER)\b)?\.?")
RE_DIVISION = re.compile(
    r"^(?P<rotulo>(?P<tipo>LIBRO|Libro|T[IÍ]TULO|T[íi]tulo|CAP[IÍ]TULO|Cap[íi]tulo|P[AÁ]RRAFO|P[áa]rrafo|"
    r"SECCI[OÓ]N|Secci[óo]n|§)\s*" + NUMERO_DIV + r")\s*(?:[.\-–—:]+\s*)?(?P<resto>.*)$", re.S)

# ---------- descarga ----------

def leer_clave():
    """La clave se lee de la variable de entorno LEYCHILE_API_KEY o del archivo .env.
    Nunca se escribe en el código ni se muestra en pantalla."""
    clave = os.environ.get("LEYCHILE_API_KEY", "").strip()
    if not clave and os.path.exists(".env"):
        with open(".env", encoding="utf-8") as f:
            for linea in f:
                if linea.strip().startswith("LEYCHILE_API_KEY="):
                    clave = linea.split("=", 1)[1].strip().strip('"').strip("'")
    if not clave:
        raise SystemExit(
            "No encontré tu API Key.\n"
            "Crea un archivo llamado .env en esta carpeta con la línea:\n"
            "  LEYCHILE_API_KEY=tu-clave\n"
            "(o usa --archivo con un XML que ya tengas, o --antiguo)")
    return clave


def tapar(texto, clave):
    """Reemplaza la clave por **** en cualquier mensaje, por si BCN la repite."""
    return texto.replace(clave, "****") if clave else texto


def registrar_consulta():
    """Cuenta las consultas a la API en una ventana de 24 horas que parte con la
    primera (así cuenta BCN). Se detiene antes del límite."""
    os.makedirs(os.path.dirname(ARCHIVO_CONSUMO), exist_ok=True)
    ahora = time.time()
    estado = {"inicio": ahora, "consultas": 0}
    if os.path.exists(ARCHIVO_CONSUMO):
        with open(ARCHIVO_CONSUMO, encoding="utf-8") as f:
            estado = json.load(f)
        if ahora - estado.get("inicio", 0) >= 24 * 3600:
            estado = {"inicio": ahora, "consultas": 0}
    if estado["consultas"] >= LIMITE_DIARIO:
        horas = (estado["inicio"] + 24 * 3600 - ahora) / 3600
        raise SystemExit("Llegaste a %d consultas en estas 24 horas. Podrás seguir en %.1f horas."
                         % (estado["consultas"], horas))
    estado["consultas"] += 1
    with open(ARCHIVO_CONSUMO, "w", encoding="utf-8") as f:
        json.dump(estado, f)
    return estado["consultas"]


def descargar(id_norma, rehacer=False, antiguo=False):
    os.makedirs(CARPETA_XML, exist_ok=True)
    ruta = os.path.join(CARPETA_XML, "%s.xml" % id_norma)
    if os.path.exists(ruta) and not rehacer:
        print("Ya estaba guardado (no se gasta una consulta):", ruta)
        return ruta
    clave = None
    if antiguo:
        url = URL_ANTIGUA.format(id=id_norma)
        print("Bajando (dirección antigua)", url)
    else:
        clave = leer_clave()
        url = URL_API + "?" + urllib.parse.urlencode({PARAMETRO_NORMA: id_norma, "secret": clave})
        n = registrar_consulta()
        print("Bajando norma %s con la API (consulta %d de %d en estas 24 h)" % (id_norma, n, LIMITE_DIARIO))
        time.sleep(SEGUNDOS_ENTRE_CONSULTAS)
    pedido = urllib.request.Request(url, headers={"User-Agent": "normas-bcn/0.2 (estudio)"})
    try:
        with urllib.request.urlopen(pedido, timeout=60) as r:
            datos = r.read()
    except urllib.error.HTTPError as e:
        cuerpo = tapar(e.read()[:300].decode("utf-8", "replace"), clave)
        pista = {401: "la clave no fue aceptada (¿está bien copiada en .env?)",
                 403: "la clave no tiene permiso para este servicio",
                 429: "se superó el límite de consultas de BCN"}.get(e.code, "")
        raise SystemExit("BCN respondió con error %d %s\n%s" % (e.code, pista, cuerpo))
    except urllib.error.URLError as e:
        raise SystemExit("No pude conectarme a BCN: %s" % tapar(str(e.reason), clave))
    if b"<Norma" not in datos[:3000]:
        muestra = tapar(datos[:300].decode("utf-8", "replace"), clave)
        raise SystemExit("BCN no devolvió un XML de norma. ¿Está bien el idNorma %s?\n"
                         "Lo que respondió empieza así:\n%s" % (id_norma, muestra))
    with open(ruta, "wb") as f:
        f.write(datos)
    return ruta


# ---------- utilidades de texto ----------

def limpio(s):
    """Une espacios (incluido el espacio duro &#160;) y recorta."""
    return " ".join((s or "").split())


def unir_parrafos(texto):
    """BCN corta cada línea a ~60 caracteres. Un inciso nuevo empieza con
    sangría (una línea que comienza con espacios) o después de una línea en blanco;
    las demás líneas son continuación del inciso anterior."""
    parrafos, actual = [], []
    for linea in (texto or "").replace("\r", "").split("\n"):
        if not linea.strip():
            if actual:
                parrafos.append(actual)
            actual = []
        elif linea[:1].isspace() and actual:
            parrafos.append(actual)
            actual = [linea]
        else:
            actual.append(linea)
    if actual:
        parrafos.append(actual)
    salida = []
    for p in parrafos:
        # palabra cortada con guion al final de línea: "operacio-\nnes" -> "operaciones"
        unido = ""
        for linea in p:
            linea = linea.strip()
            if unido.endswith("-") and len(unido) > 1 and unido[-2].isalpha() and linea[:1].islower():
                unido = unido[:-1] + linea
            else:
                unido = (unido + " " + linea).strip()
        salida.append(limpio(unido))
    return [p for p in salida if p]


def huella(textos):
    """Letras y números (sin espacios ni puntuación) para comparar entrada y salida."""
    c = collections.Counter()
    for t in textos:
        for ch in unicodedata.normalize("NFC", t or ""):
            if ch.isalnum():
                c[ch] += 1
    return c


def hijo(el, nombre):
    return el.find("{*}" + nombre)


def texto_de(el, nombre):
    h = hijo(el, nombre)
    return h.text if h is not None and h.text else ""


def texto_e_imagenes(el, nombre):
    """Texto de <Texto> y las imágenes que BCN incrusta en él como <aem:ArchivoBinario>
    (la «TABLA DEMOSTRATIVA» del art. 56 del Código Penal es una imagen JPEG). Devuelve el
    texto completo, también el que viene después de la imagen, y una lista de
    (texto anterior, nombre, tipo, bytes)."""
    h = hijo(el, nombre)
    if h is None:
        return "", []
    trozos, imagenes = [h.text or ""], []
    for c in h:
        if c.tag.endswith("ArchivoBinario"):
            datos = c.findtext("{*}DataCodificada") or ""
            try:
                contenido = base64.b64decode("".join(datos.split()), validate=True)
            except (binascii.Error, ValueError):
                contenido = b""
            if contenido:
                imagenes.append(("".join(trozos), limpio(c.findtext("{*}Nombre") or "") or None,
                                 limpio(c.findtext("{*}TipoContenido") or "") or None, contenido))
        trozos.append(c.tail or "")
    return "".join(trozos), imagenes


def guardar_imagen(id_norma, nombre, contenido):
    """Guarda la imagen en datos/img/<id>/ y devuelve la ruta (con «/»)."""
    nombre = re.sub(r"[^\w.\-]", "_", os.path.basename(nombre))
    carpeta = os.path.join(CARPETA_IMG, str(id_norma or "sin_id"))
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, nombre)
    with open(ruta, "wb") as f:
        f.write(contenido)
    return ruta.replace(os.sep, "/")


def ubicar_imagenes(parte, imagenes, id_norma):
    """Pone en parte["imagenes"] cada imagen, después del párrafo con que termina el texto
    anterior a ella (o al final, si ese párrafo no está)."""
    for k, (antes, nombre, tipo, contenido) in enumerate(imagenes, 1):
        previos = unir_parrafos(antes)
        pos = len(parte["parrafos"])
        if previos:
            for i in range(len(parte["parrafos"]) - 1, -1, -1):
                if parte["parrafos"][i].endswith(previos[-1]) or previos[-1].endswith(parte["parrafos"][i]):
                    pos = i + 1
                    break
        else:
            pos = 0
        nombre = nombre or "imagen-%s-%d.jpg" % (parte.get("id_parte") or "x", k)
        parte.setdefault("imagenes", []).append({
            "archivo": guardar_imagen(id_norma, nombre, contenido),
            "nombre": nombre,
            "tipo": tipo,
            "despues_del_parrafo": pos,
        })


def es_si(valor, si):
    return (valor or "").strip().lower() == si


# ---------- conversión ----------

def convertir_parte(el, entrada, id_norma=None):
    tipo_bcn = limpio(el.get("tipoParte"))
    tipo = TIPOS.get(tipo_bcn.lower(), "otro")
    meta = hijo(el, "Metadatos")
    nombre = limpio(texto_de(meta, "NombreParte")) if meta is not None else ""
    titulo_meta = ""
    if meta is not None:
        tp = hijo(meta, "TituloParte")
        if tp is not None and es_si(tp.get("presente"), "si"):
            titulo_meta = limpio(tp.text)
    texto, imagenes = texto_e_imagenes(el, "Texto")
    entrada.append(texto)
    sub = hijo(el, "EstructurasFuncionales")
    hijos = sub.findall("{*}EstructuraFuncional") if sub is not None else []
    re_rotulo = RE_ROTULO_DISPOSICION if "disposici" in tipo_bcn.lower() else RE_ROTULO
    if tipo == "articulo" and hijos and not re_rotulo.match(limpio(texto)):
        # BCN marca a veces como «Artículo Transitorio» el grupo que contiene a los
        # transitorios (texto «ARTICULOS TRANSITORIOS», con los artículos adentro):
        # es una división, no un artículo.
        tipo = "otro"

    parte = {
        "tipo": tipo,
        "tipo_bcn": tipo_bcn,
        "id_parte": el.get("idParte"),
        "nombre": nombre or None,
        "rotulo": None,
        "titulo": None,
        "transitorio": es_si(el.get("transitorio"), "transitorio"),
        "derogado": es_si(el.get("derogado"), "derogado"),
        "fecha_version": el.get("fechaVersion"),
        "parrafos": [],
        "notas": [],
        "modificaciones": [],
        "partes": [],
    }

    if tipo == "articulo":
        parrafos = unir_parrafos(texto)
        # Anotación al margen que BCN dejó como primera línea, antes del rótulo
        # («L. 9.382» / «Art. 26. Pasados tres días…»): va a `modificaciones`.
        if (len(parrafos) > 1 and not re_rotulo.match(parrafos[0]) and re_rotulo.match(parrafos[1])
                and RE_ANOTACION_SUELTA.match(parrafos[0])):
            parte["modificaciones"].append({"texto": parrafos[0], "norma": parrafos[0],
                                            "detalle": None, "diario_oficial": None})
            parrafos = parrafos[1:]
        # Encabezado de grupo que BCN dejó dentro del primer transitorio
        # («DISPOSICIONES TRANSITORIAS (Arts 1-17)» / «ARTICULO 1° TRANSITORIO.- ...»):
        # se saca y después agrupar_encabezados() arma con él una división.
        if (len(parrafos) > 1 and RE_ENCABEZADO_TRANSITORIAS.match(parrafos[0])
                and re_rotulo.match(parrafos[1])):
            parte["_grupo"] = parrafos[0]
            parrafos = parrafos[1:]
        if parrafos:
            m = re_rotulo.match(parrafos[0])
            if m:
                parte["rotulo"] = limpio(m.group("rotulo"))
                resto = limpio(m.group("resto"))
                parrafos = ([resto] if resto else []) + parrafos[1:]
        if not parte["rotulo"]:
            # «21 (DEL ART. 3)»: BCN agrega a qué artículo del DFL pertenece; no es parte del rótulo
            nombre = re.sub(r"\s*\(DEL ART[ÍI]?(?:CULO)?\.?\s*\d+\)\s*$", "", nombre, flags=re.I)
            if re_rotulo is RE_ROTULO_DISPOSICION and nombre:
                parte["rotulo"] = nombre   # «CUADRAGÉSIMA PRIMERA», como las demás
            else:
                base = "Artículo"
                parte["rotulo"] = limpio("%s %s%s" % (base, nombre, " transitorio" if parte["transitorio"] else ""))
        if parte["derogado"] and parrafos and re.fullmatch(r"DEROGADO[.\-\s]*", parrafos[0], re.I):
            parrafos = []
        elif len(parrafos) == 1 and RE_DEROGADO_CON_NUMERO.fullmatch(parrafos[0]):
            parte["derogado"] = True
        parte["parrafos"] = parrafos
    else:
        # División (Título, Capítulo...): primera línea = rótulo ("TITULO I"),
        # luego el título; si queda más texto, va como párrafos.
        lineas = [limpio(l) for l in (texto or "").split("\n") if l.strip()]
        if lineas:
            # «PARRAFO 6° De las normas relativas a la» / «TITULO IV BIS Ley 21591»: el rótulo
            # es solo el tipo y el número; lo demás de esa línea sigue como nombre o texto.
            m = RE_DIVISION.match(lineas[0])
            if m and limpio(m.group("resto")):
                parte["rotulo"] = limpio(m.group("rotulo"))
                lineas = [limpio(m.group("resto"))] + lineas[1:]
            else:
                parte["rotulo"] = lineas[0]
                lineas = lineas[1:]
        titulo = titulo_meta
        if not titulo and lineas:
            titulo = lineas[0]
        if titulo and lineas and limpio(" ".join(lineas)).startswith(titulo):
            resto = limpio(" ".join(lineas))[len(titulo):].strip()
            lineas = [resto] if resto else []
        parte["titulo"] = titulo or None
        parte["parrafos"] = [l for l in lineas if l]
        if not parte["rotulo"]:
            parte["rotulo"] = limpio("%s %s" % (tipo_bcn, nombre))

    if imagenes:
        ubicar_imagenes(parte, imagenes, id_norma)
    for h in hijos:
        parte["partes"].append(convertir_parte(h, entrada, id_norma))
    # «Artículo 3º.- Fíjase el siguiente texto refundido … de la Ley sobre Registro Civil»
    # trae adentro esa ley como «Doble Articulado»: se rotula con el nombre de la ley.
    if tipo == "articulo" and parte["parrafos"]:
        nombre_ley = nombre_ley_anexa(parte["parrafos"][0])
        for h in parte["partes"]:
            if nombre_ley and h["tipo_bcn"].lower() == "doble articulado":
                h["rotulo"] = nombre_ley
    return parte


def agrupar_encabezados(partes):
    """Un artículo marcado con `_grupo` (ver convertir_parte) abre una división con ese
    nombre, que recibe a ese artículo y a los transitorios que le siguen."""
    salida, grupo = [], None
    for p in partes:
        p["partes"] = agrupar_encabezados(p["partes"])
        nombre = p.pop("_grupo", None)
        if nombre:
            grupo = {"tipo": "otro", "tipo_bcn": "", "id_parte": None, "nombre": None,
                     "rotulo": nombre, "titulo": None, "transitorio": True, "derogado": False,
                     "fecha_version": None, "parrafos": [], "notas": [], "modificaciones": [],
                     "partes": []}
            salida.append(grupo)
        if grupo is not None and p["tipo"] == "articulo" and p["transitorio"]:
            grupo["partes"].append(p)
        else:
            grupo = None
            salida.append(p)
    return salida


def textos_de_salida(partes):
    for p in partes:
        if p["tipo"] == "articulo":
            # el rótulo construido (sin texto en la fuente) no cuenta
            # («Derogado.» que se quitó del texto: la fuente lo trae en mayúsculas o no)
            yield p["rotulo"] if not p["derogado"] else p["rotulo"] + " DEROGADO Derogado"
        else:
            yield p["rotulo"]
            if p["titulo"] and p["titulo"] != p["rotulo"] and p["titulo"] not in (p["parrafos"] or []):
                yield p["titulo"]
        for t in p["parrafos"]:
            yield t
        for m in p.get("modificaciones") or []:
            yield m["texto"]
        yield from textos_de_salida(p["partes"])


def convertir(ruta_xml, id_norma=None):
    raiz = ET.parse(ruta_xml).getroot()
    if not raiz.tag.endswith("Norma"):
        raise SystemExit("%s no parece un XML de norma de BCN" % ruta_xml)
    ident = hijo(raiz, "Identificador")
    meta = hijo(raiz, "Metadatos")
    tn = ident.find("{*}TiposNumeros/{*}TipoNumero") if ident is not None else None
    id_norma = raiz.get("normaId") or id_norma

    norma = {
        "id_norma": id_norma,
        "tipo": limpio(texto_de(tn, "Tipo")) if tn is not None else None,
        "numero": limpio(texto_de(tn, "Numero")) if tn is not None else None,
        "titulo": limpio(texto_de(meta, "TituloNorma")) if meta is not None else None,
        "organismos": [limpio(o.text) for o in ident.findall("{*}Organismos/{*}Organismo")] if ident is not None else [],
        "materias": [limpio(m.text) for m in meta.findall("{*}Materias/{*}Materia")] if meta is not None else [],
        "fecha_publicacion": ident.get("fechaPublicacion") if ident is not None else None,
        "fecha_promulgacion": ident.get("fechaPromulgacion") if ident is not None else None,
        "fecha_version": raiz.get("fechaVersion"),
        "derogada": es_si(raiz.get("derogado"), "derogado"),
        "url": URL_NORMA.format(id=id_norma),
    }

    entrada = []
    enc = hijo(raiz, "Encabezado")
    encabezado = unir_parrafos(texto_de(enc, "Texto")) if enc is not None else []
    if enc is not None:
        entrada.append(texto_de(enc, "Texto"))

    partes = []
    ef = hijo(raiz, "EstructurasFuncionales")
    if ef is not None:
        for el in ef.findall("{*}EstructuraFuncional"):
            partes.append(convertir_parte(el, entrada, id_norma))
    partes = agrupar_encabezados(partes)

    prom = hijo(raiz, "Promulgacion")
    promulgacion = unir_parrafos(texto_de(prom, "Texto")) if prom is not None else []
    if prom is not None:
        entrada.append(texto_de(prom, "Texto"))

    datos = {
        "modelo": MODELO,
        "norma": norma,
        "encabezado": encabezado,
        "notas": [],          # el XML no trae notas; las agrega bcn_pdf.py
        "partes": partes,
        "promulgacion": promulgacion,
        "fuente": {
            "cita": FUENTE_CITA,
            "tipo": "xml",
            "archivo": ruta_xml.replace(os.sep, "/"),
            "obtenido": datetime.date.fromtimestamp(os.path.getmtime(ruta_xml)).isoformat(),
            "aviso": AVISO,
        },
    }
    # BCN marca a veces la versión vigente con la fecha de relleno «2222-02-02»: en ese caso
    # la versión es la última modificación que trae el propio XML (la más nueva de sus partes).
    if (norma["fecha_version"] or "").startswith("2222"):
        fechas = [p["fecha_version"] for p in recorrer(partes)
                  if p["fecha_version"] and not p["fecha_version"].startswith("2222")]
        norma["fecha_version"] = max(fechas) if fechas else None
    salida = list(textos_de_salida(partes)) + encabezado + promulgacion
    return datos, huella(entrada), huella(salida)


# ---------- revisión ----------

def recorrer(partes):
    for p in partes:
        yield p
        yield from recorrer(p["partes"])


def revisar(datos, h_entrada, h_salida):
    todas = list(recorrer(datos["partes"]))
    arts = [p for p in todas if p["tipo"] == "articulo"]
    perm = [p for p in arts if not p["transitorio"]]
    trans = [p for p in arts if p["transitorio"]]
    der = [p for p in arts if p["derogado"]]
    divs = [p for p in todas if p["tipo"] != "articulo"]
    n = datos["norma"]
    print()
    print("%s %s — %s" % (n["tipo"], n["numero"], (n["titulo"] or "")[:70]))
    print("  versión: %s" % n["fecha_version"])
    print("  divisiones: %d   artículos: %d permanentes + %d transitorios   derogados: %d"
          % (len(divs), len(perm), len(trans), len(der)))
    problemas = 0
    for p in arts:
        if not p["parrafos"] and not p["derogado"]:
            print("  ! %s no tiene texto" % p["rotulo"]); problemas += 1
        if p["parrafos"] and RE_ROTULO.match(p["parrafos"][0]):
            print("  ! %s: el primer inciso todavía empieza con el rótulo" % p["rotulo"]); problemas += 1
    falta = h_entrada - h_salida
    sobra = h_salida - h_entrada
    if falta:
        print("  ! Se perdieron %d caracteres: %s" % (sum(falta.values()), dict(falta.most_common(10))))
        problemas += 1
    if sobra:
        # solo informa: los rótulos armados sin texto en la fuente suman algunas letras
        print("  · Caracteres que no estaban en la fuente (rótulos armados): %d" % sum(sobra.values()))
    print("  revisión: %s" % ("OK" if not problemas else "%d problema(s), ver arriba" % problemas))
    return problemas


def main():
    ap = argparse.ArgumentParser(description="XML de BCN -> JSON intermedio")
    ap.add_argument("id_norma", nargs="?", help="idNorma de Ley Chile (ej.: 29438)")
    ap.add_argument("--archivo", help="usar un XML local en vez de bajarlo")
    ap.add_argument("--rehacer", action="store_true", help="volver a bajar el XML")
    ap.add_argument("--antiguo", action="store_true", help="usar la dirección antigua obtxml, sin clave")
    ap.add_argument("--api", action="store_true", help="usar la API nueva con clave aunque USAR_DIRECCION_ANTIGUA sea True")
    a = ap.parse_args()
    antiguo = a.antiguo or (USAR_DIRECCION_ANTIGUA and not a.api)
    if not a.id_norma and not a.archivo:
        ap.error("indica un idNorma o --archivo")
    ruta = a.archivo or descargar(a.id_norma, a.rehacer, antiguo)
    datos, h_in, h_out = convertir(ruta, a.id_norma)
    os.makedirs(CARPETA_JSON, exist_ok=True)
    destino = os.path.join(CARPETA_JSON, "%s.json" % datos["norma"]["id_norma"])
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    problemas = revisar(datos, h_in, h_out)
    print("  guardado en", destino)
    sys.exit(1 if problemas else 0)


if __name__ == "__main__":
    main()
