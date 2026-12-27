# -*- coding: utf-8 -*-
"""
JSON intermedio (norma-bcn/1)  ->  HTML  ->  PDF limpio

Qué hace:
  1. Lee datos/json/<idNorma>.json (lo crea bcn_xml.py).
  2. Arma un HTML con portada, índice, títulos destacados y artículos en una columna.
  3. Lo convierte a PDF con WeasyPrint (índice con números de página, marcadores,
     encabezado con el Título vigente y pie con número de página).

Uso:
  python json_a_pdf.py datos/json/29438.json
  python json_a_pdf.py datos/json/29438.json --motor chrome   (sin WeasyPrint; índice sin n° de página)
  python json_a_pdf.py datos/json/29438.json --motor html     (solo el HTML, para revisar en el navegador)

Resultado: salida/<tipo>_<numero>.html y .pdf
El diseño está en estilos.css: colores, tipografía, márgenes y tamaño de página se cambian ahí.
"""

# ============================================================
#  ZONA EDITABLE
# ============================================================

CARPETA_SALIDA = "salida"
TAMANO_PAGINA = "letter"          # "letter" (Carta) o "A4"
TITULOS_EN_PAGINA_NUEVA = False   # True: cada Título empieza en una página nueva
ARTICULOS_EN_INDICE = "auto"      # True, False o "auto" (solo si hay 150 artículos o menos)
MOSTRAR_DEROGADOS = True          # False: los artículos derogados no se muestran

# ============================================================
#  DE AQUÍ HACIA ABAJO NO SE TOCA
# ============================================================

import argparse
import base64
import datetime
import html
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
RE_LITERAL = re.compile(r"^(?:[a-zñ]|\d{1,2}|[ivxl]{1,5}|[A-Z])[\)\.]\s|^\d{1,2}\.-\s|^[-–•]\s")
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


RE_SOLO_DEROGADO = re.compile(r"\(?\s*DEROGAD[OA]S?\s*\)?\.?", re.I)


def e(s):
    return html.escape(s or "", quote=True)


def fecha_larga(iso):
    try:
        d = datetime.date.fromisoformat(iso)
        if d.year >= 2200:
            # BCN usa fechas como 2222-02-02 como marca especial, no como fecha real
            return "sin fecha informada por BCN (marca %s)" % iso
        return "%d de %s de %d" % (d.day, MESES[d.month - 1], d.year)
    except (TypeError, ValueError):
        return iso or "—"


def html_verificacion(fuente):
    """Línea de la portada con el veredicto del modo XML+PDF (vacía en los otros modos)."""
    v = fuente.get("verificacion")
    if not v:
        return ""
    if v["veredicto"] == "coinciden":
        texto = "El XML y el PDF de Ley Chile coinciden (última modificación: %s)" % fecha_larga(
            v.get("version_xml"))
    elif v["veredicto"] == "revisar":
        texto = "Misma versión en el XML y el PDF de Ley Chile; %d diferencia(s) por revisar" % len(v["motivos"])
    else:
        texto = "El XML y el PDF de Ley Chile no son la misma versión"
    return '<dt>Verificación</dt><dd class="verificacion %s">%s</dd>' % (
        v["veredicto"].replace(" ", "-"), e(texto))


def ancla(p, i):
    return "p-%s" % (p.get("id_parte") or "x%d" % i)


def contar_articulos(partes):
    n = 0
    for p in partes:
        n += p["tipo"] == "articulo"
        n += contar_articulos(p["partes"])
    return n


def agrupar_transitorios(partes):
    """Si los artículos transitorios vienen sueltos al final (sin un Título que los
    contenga), los agrupa bajo una división «Disposiciones transitorias»."""
    salida, grupo = [], None
    for p in partes:
        if p["tipo"] == "articulo" and p["transitorio"]:
            if grupo is None:
                grupo = {"tipo": "otro", "tipo_bcn": "", "id_parte": "transitorios",
                         "rotulo": "Disposiciones transitorias", "titulo": None,
                         "transitorio": True, "derogado": False, "parrafos": [],
                         "notas": [], "modificaciones": [], "partes": []}
                salida.append(grupo)
            grupo["partes"].append(p)
        else:
            grupo = None
            salida.append(p)
    return salida


def titulo_bonito(rotulo):
    """«TITULO I» -> «Título I» (deja los números romanos en mayúscula)."""
    palabras = []
    for w in (rotulo or "").split():
        if re.fullmatch(r"[IVXLCDM]+|[A-Z]\)?", w) or not w.isupper():
            palabras.append(w)
        else:
            palabras.append(w.capitalize())
    t = " ".join(palabras)
    return t.replace("Titulo", "Título").replace("Capitulo", "Capítulo").replace("Parrafo", "Párrafo")


def titulo_sin_rotulo(p):
    """BCN a veces repite el rótulo al inicio del nombre («TITULO I De las...»).
    Como el rótulo ya se muestra aparte, aquí se quita para que no salga dos veces.
    Solo cambia el PDF: el JSON conserva el texto tal como viene de BCN."""
    titulo, rotulo = p.get("titulo") or "", p.get("rotulo") or ""
    if not rotulo:
        return titulo
    plano = lambda s: unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()
    # «§ 4.De la comprobación…»: si el rótulo termina en punto, puede no haber espacio
    if plano(titulo[:len(rotulo)]) == plano(rotulo) and (not titulo[len(rotulo):len(rotulo) + 1].isalnum()
                                                         or not rotulo[-1].isalnum()):
        titulo = re.sub(r"^[\s.:,;\-–—]+", "", titulo[len(rotulo):])
    return titulo


def comparable(s):
    """Texto sin tildes, mayúsculas, puntuación final ni espacios de más, para comparar."""
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[\s.:,;\-–—]+$", "", " ".join(s.split()))


# ---------- HTML ----------

def html_parrafo(texto, rotulo=None):
    clase = ' class="literal"' if not rotulo and RE_LITERAL.match(texto) else ""
    inicio = '<b class="rotulo">%s.</b> ' % e(rotulo) if rotulo else ""
    return "<p%s>%s%s</p>" % (clase, inicio, e(texto))


def html_nota(nota):
    return ('<aside class="nota"><b>%s</b> %s</aside>'
            % (e(nota.get("rotulo") or "Nota"), " ".join(e(x) for x in nota.get("parrafos", []))))


def html_imagenes(p, desde, hasta=None):
    """Imágenes de la parte (tablas que BCN trae como imagen) cuyo «despues_del_parrafo»
    está entre desde y hasta. Van incrustadas en el HTML, que así queda en un solo archivo."""
    out = []
    for im in p.get("imagenes") or []:
        pos = im.get("despues_del_parrafo", 0)
        if pos < desde or (hasta is not None and pos > hasta):
            continue
        try:
            with open(im["archivo"], "rb") as f:
                datos = base64.b64encode(f.read()).decode("ascii")
        except OSError:
            out.append('<p class="imagen-falta">[Imagen %s: no encontré %s]</p>' % (e(im.get("nombre")), e(im["archivo"])))
            continue
        out.append('<figure class="imagen"><img src="data:%s;base64,%s" alt="%s"></figure>'
                   % (e(im.get("tipo") or "image/jpeg"), datos, e(im.get("nombre") or "imagen")))
    return out


def html_articulo(p, i):
    a = ancla(p, i)
    marca = e(p["rotulo"])
    clases = "articulo" + (" derogado" if p["derogado"] else "")
    out = ['<section class="%s" id="%s" data-marca="%s">' % (clases, a, marca)]
    m = (re.fullmatch(r"(.{0,20}?)[\s.\-–]*DEROGAD[OA][.\-\s]*", p["parrafos"][0], re.I)
         if p["derogado"] and len(p["parrafos"]) == 1 else None)
    if p["derogado"] and not p["parrafos"]:
        out.append('<p><b class="rotulo">%s.</b> <span class="etiqueta">Derogado</span></p>' % e(p["rotulo"]))
    elif m:
        # «(148). Derogado.»: se deja el número antiguo y la etiqueta, como en los demás derogados
        pre = m.group(1).strip()
        out.append('<p><b class="rotulo">%s.</b> %s<span class="etiqueta">Derogado</span></p>'
                   % (e(p["rotulo"]), e(pre + ". ") if pre and not pre.endswith(".") else e(pre + " ") if pre else ""))
    else:
        if not p["parrafos"]:
            out.append('<p><b class="rotulo">%s.</b></p>' % e(p["rotulo"]))
        out.extend(html_imagenes(p, 0, 0))
        for k, t in enumerate(p["parrafos"]):
            out.append(html_parrafo(t, p["rotulo"] if k == 0 else None))
            out.extend(html_imagenes(p, k + 1, k + 1))
    out.extend(html_imagenes(p, len(p["parrafos"]) + 1 if not (p["derogado"] and (m or not p["parrafos"])) else 0))
    for nota in p.get("notas") or []:
        out.append(html_nota(nota))
    if p.get("modificaciones"):
        out.append('<p class="modificaciones">%s</p>'
                   % " · ".join(e(m["texto"]) for m in p["modificaciones"]))
    out.append("</section>")
    return "\n".join(out)


# Ley anexa de un DFL («Artículo 3º.- Fíjase el siguiente texto refundido … de la Ley sobre
# Registro Civil»): desde el PDF viene como «Texto refundido», desde el XML como «Doble Articulado».
LEYES_ANEXAS = {"texto refundido", "doble articulado"}


def es_ley_anexa(p):
    return p["tipo"] != "articulo" and (p.get("tipo_bcn") or "").lower() in LEYES_ANEXAS


def aplanar(partes):
    """Las partes de un artículo (una ley anexa del XML) van después del artículo, al
    mismo nivel, igual que llegan desde el PDF. Índice y cuerpo recorren lo mismo."""
    for p in partes:
        if p["tipo"] == "articulo" and p["partes"]:
            yield dict(p, partes=[])
            for h in aplanar(p["partes"]):
                yield h
        else:
            yield p


def html_ley_anexa(p, i, nivel):
    out = ['<section class="ley-anexa" id="%s">' % ancla(p, i),
           '<h2 class="ley-nombre">%s</h2>' % e(p["rotulo"])]
    for t in p["parrafos"]:
        out.append(html_parrafo(t))
    out.append(html_partes(p["partes"], nivel))   # sus Títulos se ven como los del Código
    out.append("</section>")
    return "\n".join(out)


def html_division(p, i, nivel):
    if es_ley_anexa(p):
        return html_ley_anexa(p, i, nivel)
    h = "h%d" % min(nivel, 4)
    a = ancla(p, i)
    out = ['<section class="division nivel-%d%s" id="%s">'
           % (nivel, " pagina-nueva" if TITULOS_EN_PAGINA_NUEVA and nivel == 2 else "", a)]
    titulo = titulo_sin_rotulo(p)
    parrafos = p["parrafos"]
    # «(DEROGADO)» como único texto de la división: en Ley Chile va junto al nombre
    # («DISPOSICIONES TRANSITORIAS (DEROGADO)»), no como párrafo aparte
    if titulo and len(parrafos) == 1 and RE_SOLO_DEROGADO.fullmatch(parrafos[0].strip()):
        titulo, parrafos = "%s %s" % (titulo, parrafos[0].strip()), []
    out.append('<%s><span class="div-rotulo">%s</span> %s</%s>'
               % (h, e(titulo_bonito(p["rotulo"])),
                  '<span class="div-titulo">%s</span>' % e(titulo) if titulo else "", h))
    # BCN suele repetir el nombre de la división en los primeros párrafos (a veces cortado
    # en 2 o 3 líneas). Si esas líneas, juntas, son idénticas al nombre, no se muestran.
    repetidos = {comparable(p.get("titulo")), comparable(titulo_sin_rotulo(p)),
                 comparable("%s %s" % (p.get("rotulo") or "", titulo_sin_rotulo(p)))} - {""}
    saltar = next((n for n in (1, 2, 3)
                   if comparable(" ".join(parrafos[:n])) in repetidos and len(parrafos) >= n), 0)
    for t in parrafos[saltar:]:
        out.append(html_parrafo(t))
    out.extend(html_imagenes(p, 0))
    out.append(html_partes(p["partes"], nivel + 1))
    out.append("</section>")
    return "\n".join(out)


_contador = [0]


def html_partes(partes, nivel=2):
    out = []
    for p in aplanar(partes):
        _contador[0] += 1
        if p["tipo"] == "articulo":
            if p["derogado"] and not MOSTRAR_DEROGADOS:
                continue
            out.append(html_articulo(p, _contador[0]))
        else:
            out.append(html_division(p, _contador[0], nivel))
    return "\n".join(out)


def rotulo_bonito(rotulo):
    """«ARTICULO 1°» -> «Artículo 1°» (solo para el índice; el cuerpo conserva el texto de BCN)."""
    return re.sub(r"^ART[ÍI]CULO\b", "Artículo", rotulo or "")


def html_indice(partes, con_articulos, nivel=0):
    """Los artículos seguidos van en una lista «i-arts» (en 3 columnas) y las divisiones
    hijas (p. ej. los Párrafos de un Título) en una lista «i-divs», a lo ancho y con sus
    propios artículos. Así una división nunca queda metida en una columna de artículos."""
    grupos = []   # [clase, [items]] en el orden de la norma
    for p in aplanar(partes):
        _contador[0] += 1
        a = ancla(p, _contador[0])
        if p["tipo"] == "articulo":
            if not con_articulos or (p["derogado"] and not MOSTRAR_DEROGADOS):
                continue
            clase = "i-arts"
            item = ('<li class="i-art%s"><a href="#%s">%s</a></li>'
                    % (" i-derogado" if p["derogado"] else "", a, e(rotulo_bonito(p["rotulo"]))))
        elif es_ley_anexa(p):
            clase = "i-divs"
            item = ('<li class="i-div i-ley"><a href="#%s">%s</a>%s</li>'
                    % (a, e(p["rotulo"]), html_indice(p["partes"], con_articulos, nivel + 1)))
        else:
            clase = "i-divs"
            texto = e(titulo_bonito(p["rotulo"]))
            if titulo_sin_rotulo(p):
                texto += ' <span class="i-titulo">%s</span>' % e(titulo_sin_rotulo(p))
            item = ('<li class="i-div"><a href="#%s">%s</a>%s</li>'
                    % (a, texto, html_indice(p["partes"], con_articulos, nivel + 1)))
        if not grupos or grupos[-1][0] != clase:
            grupos.append([clase, []])
        grupos[-1][1].append(item)
    return "".join('<ul class="%s">%s</ul>' % (c, "".join(i)) for c, i in grupos)


def armar_html(datos):
    n = datos["norma"]
    partes = agrupar_transitorios(datos["partes"])
    con_art = ARTICULOS_EN_INDICE
    if con_art == "auto":
        con_art = contar_articulos(partes) <= 150
    nombre_corto = "%s %s" % (n.get("tipo") or "", n.get("numero") or "")
    if (n.get("tipo") or "").lower() == "ley" and (n.get("numero") or "").isdigit():
        num = n["numero"]
        nombre_corto = "Ley N° %s" % (num[:-3] + "." + num[-3:] if len(num) > 3 else num)

    _contador[0] = 0
    indice = html_indice(partes, con_art)
    _contador[0] = 0
    cuerpo = html_partes(partes)

    with open(os.path.join(AQUI, "estilos.css"), encoding="utf-8") as f:
        css = f.read().replace("__TAMANO__", TAMANO_PAGINA)

    fuente = datos.get("fuente", {})
    return """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{nombre} — {titulo}</title>
<meta name="author" content="Biblioteca del Congreso Nacional de Chile (texto); edición de estudio">
<style>
{css}
</style>
</head>
<body>
<header class="portada">
  <p class="p-tipo">{organismos}</p>
  <h1><span class="p-nombre">{nombre}</span><span class="p-titulo">{titulo}</span></h1>
  <dl class="p-datos">
    <dt>Publicación</dt><dd>{publicacion}</dd>
    <dt>Promulgación</dt><dd>{promulgacion}</dd>
    <dt>Versión</dt><dd>{version}</dd>
    <dt>Fuente</dt><dd>{fcita}<br><a href="{url}">{url}</a></dd>
    <dt>Obtenido</dt><dd>{fobtenido}</dd>
    {verificacion}
  </dl>
  <p class="aviso">{aviso}</p>
</header>
<nav class="indice"><h2 class="sin-marca">Índice</h2>{indice}</nav>
<main>
<section class="encabezado">{encabezado}</section>
{cuerpo}
<section class="promulgacion">{promulgacion_txt}</section>
</main>
<footer class="colofon">Fuente: {fcita}. Texto obtenido el {fobtenido} ({ftipo}, {farchivo}). Contenidos complementarios de BCN bajo licencia CC BY-NC-ND 4.0. {aviso}</footer>
</body>
</html>
""".format(
        css=css, nombre=e(nombre_corto), titulo=e((n.get("titulo") or "").capitalize()),
        organismos=e(", ".join(n.get("organismos") or [])),
        publicacion=fecha_larga(n.get("fecha_publicacion")),
        promulgacion=fecha_larga(n.get("fecha_promulgacion")),
        version=fecha_larga(n.get("fecha_version")), url=e(n.get("url")),
        aviso=e(fuente.get("aviso")), indice=indice, cuerpo=cuerpo,
        encabezado="\n".join([html_parrafo(t) for t in datos.get("encabezado") or []]
                              + [html_nota(n) for n in datos.get("notas") or []]),
        promulgacion_txt="\n".join(html_parrafo(t) for t in datos.get("promulgacion") or []),
        fcita=e(fuente.get("cita") or "Ley Chile – Biblioteca del Congreso Nacional"),
        ftipo=e((fuente.get("tipo") or "").upper()), farchivo=e(os.path.basename(fuente.get("archivo") or "")),
        fobtenido=fecha_larga(fuente.get("obtenido")), verificacion=html_verificacion(fuente))


# ---------- PDF ----------

def pdf_weasyprint(ruta_html, ruta_pdf):
    try:
        import weasyprint
    except ImportError:
        raise SystemExit("Falta WeasyPrint. Instálalo con:  pip install weasyprint\n"
                         "(o prueba con --motor chrome, que no muestra n° de página en el índice)")
    try:
        weasyprint.HTML(filename=ruta_html).write_pdf(ruta_pdf)
    except PermissionError:
        raise SystemExit("No pude guardar %s: probablemente está abierto en otro programa.\n"
                         "Ciérralo y vuelve a correr el comando." % ruta_pdf)


def pdf_chrome(ruta_html, ruta_pdf):
    chrome = next((shutil.which(c) for c in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge")
                   if shutil.which(c)), None)
    if not chrome:
        # En Windows, Chrome y Edge suelen no estar en el PATH: se buscan en sus carpetas habituales.
        candidatos = [os.path.join(os.environ.get(v, ""), r)
                      for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
                      for r in (r"Google\Chrome\Application\chrome.exe",
                                r"Microsoft\Edge\Application\msedge.exe")]
        chrome = next((c for c in candidatos if os.path.isfile(c)), None)
    if not chrome:
        raise SystemExit("No encontré Chrome/Chromium/Edge en el PATH.")
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer",
                    "--generate-pdf-document-outline", "--print-to-pdf=" + os.path.abspath(ruta_pdf),
                    "file://" + os.path.abspath(ruta_html)], check=True, capture_output=True)


def main():
    ap = argparse.ArgumentParser(description="JSON intermedio -> PDF")
    ap.add_argument("json")
    ap.add_argument("--motor", choices=["weasyprint", "chrome", "html"], default="weasyprint")
    a = ap.parse_args()
    with open(a.json, encoding="utf-8") as f:
        datos = json.load(f)
    if datos.get("modelo") != "norma-bcn/1":
        raise SystemExit("%s no usa el modelo norma-bcn/1" % a.json)
    n = datos["norma"]
    base = re.sub(r"[^\w.-]+", "_", "%s_%s" % (n.get("tipo") or "norma", n.get("numero") or n.get("id_norma")))
    os.makedirs(CARPETA_SALIDA, exist_ok=True)
    ruta_html = os.path.join(CARPETA_SALIDA, base + ".html")
    with open(ruta_html, "w", encoding="utf-8") as f:
        f.write(armar_html(datos))
    print("HTML:", ruta_html)
    if a.motor == "html":
        return
    ruta_pdf = os.path.join(CARPETA_SALIDA, base + ".pdf")
    (pdf_weasyprint if a.motor == "weasyprint" else pdf_chrome)(ruta_html, ruta_pdf)
    print("PDF: ", ruta_pdf)


if __name__ == "__main__":
    main()
