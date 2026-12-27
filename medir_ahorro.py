# -*- coding: utf-8 -*-
"""
Mide el ahorro real de papel y tinta: PDF de Ley Chile (BCN)  vs  PDF limpio de esta herramienta.

Qué hace, por cada norma:
  1. Toma el PDF oficial de Ley Chile en datos/pdf/<id>.pdf (el mismo que usa bcn_pdf.py).
  2. Arma el PDF limpio con json_a_pdf.py: usa datos/json/<id>.json si existe (XML o XML+PDF);
     si no, lee el PDF con bcn_pdf.py (solo PDF). Queda en salida/ahorro/<id>_limpio.pdf.
  3. Cuenta las planas de los dos PDF y mide la tinta de cada plana: la dibuja en escala de
     grises y calcula su oscuridad media (0 = blanca, 1 = toda negra).
  4. Convierte el resultado a hojas, resmas, kilos de papel, cartuchos y pesos (impresora propia
     o precio por plana, como en CRISOL UC), con los
     supuestos de ahorro_supuestos.json, y proyecta a todos los estudiantes de Derecho.

Uso:
  python medir_ahorro.py                 mide todas las normas que tengan datos/pdf/<id>.pdf
  python medir_ahorro.py 242302 172986   solo esas normas
  python medir_ahorro.py --rehacer       vuelve a armar los PDF limpios aunque ya existan
  python medir_ahorro.py --fuente fuentes/RymanEco-Regular.otf
                                         mide el PDF limpio con otra fuente (queda en salida/ahorro/<fuente>/)

Resultado: salida/ahorro/ahorro.csv (Excel), salida/ahorro/ahorro.json (para la web)
y salida/ahorro/paginas.csv (cada plana medida). El método está en ahorro.md.
No usa la API de BCN (no gasta consultas).
"""

import argparse
import csv
import datetime
import json
import math
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
CARPETA_PDF = os.path.join("datos", "pdf")
CARPETA_JSON = os.path.join("datos", "json")
CARPETA_AHORRO = os.path.join("salida", "ahorro")
SUPUESTOS = os.path.join(AQUI, "ahorro_supuestos.json")


# ---------------------------------------------------------------- medición

def medir_pdf(ruta, dpi=100, umbral=128):
    """Devuelve una lista con una fila por plana: ancho y alto (pt), cobertura y píxeles negros."""
    import pypdfium2 as pdfium  # viene con pdfplumber

    doc = pdfium.PdfDocument(ruta)
    filas = []
    try:
        for i in range(len(doc)):
            pagina = doc[i]
            ancho, alto = pagina.get_size()
            img = pagina.render(scale=dpi / 72.0, grayscale=True).to_pil().convert("L")
            hist = img.histogram()
            total = sum(hist)
            oscuridad = sum((255 - v) * n for v, n in enumerate(hist)) / (255.0 * total)
            negros = sum(hist[:umbral]) / float(total)
            filas.append({"plana": i + 1, "ancho_pt": round(ancho, 1), "alto_pt": round(alto, 1),
                          "cobertura": oscuridad, "pixeles_negros": negros})
            pagina.close()
    finally:
        doc.close()
    return filas


def resumir(filas):
    n = len(filas)
    suma = sum(f["cobertura"] for f in filas)
    return {
        "planas": n,
        "cobertura_media": suma / n if n else 0.0,
        "pixeles_negros_media": sum(f["pixeles_negros"] for f in filas) / n if n else 0.0,
        # tinta total expresada en "planas completamente negras"
        "tinta_planas_negras": suma,
        "tamano_pt": "%gx%g" % (filas[0]["ancho_pt"], filas[0]["alto_pt"]) if n else "",
    }


# ---------------------------------------------------------------- PDF limpio

def css_fuente(ruta_fuente):
    """CSS que reemplaza todas las fuentes del diseño por la del archivo indicado."""
    url = "file:///" + os.path.abspath(ruta_fuente).replace(os.sep, "/").lstrip("/")
    return ('<style>@font-face { font-family: "Medicion"; src: url("%s"); }\n'
            ':root { --serif: "Medicion"; --sans: "Medicion"; }\n'
            'html, .p-nombre, .p-datos, .indice, .indice h2, .p-tipo, .aviso { font-family: "Medicion"; }'
            '</style>\n' % url)


def armar_limpio(id_norma, ruta_pdf_bcn, rehacer=False, fuente=None, carpeta=CARPETA_AHORRO):
    """Arma <carpeta>/<id>_limpio.pdf con json_a_pdf.py. Devuelve (ruta, JSON usado).
    Con fuente (ruta a un .ttf/.otf), todo el texto usa esa fuente en vez de la de estilos.css."""
    sys.path.insert(0, AQUI)
    import json_a_pdf

    destino = os.path.join(carpeta, "%s_limpio.pdf" % id_norma)
    ruta_json = os.path.join(CARPETA_JSON, "%s.json" % id_norma)
    datos = None
    if os.path.exists(ruta_json):
        with open(ruta_json, encoding="utf-8") as f:
            datos = json.load(f)
    if datos is None or datos.get("modelo") != "norma-bcn/1":
        import bcn_pdf
        datos, _ = bcn_pdf.convertir(ruta_pdf_bcn, id_norma)
    origen = [r for r in (ruta_json, ruta_pdf_bcn, fuente, os.path.join(AQUI, "estilos.css"),
                          os.path.join(AQUI, "json_a_pdf.py")) if r and os.path.exists(r)]
    al_dia = os.path.exists(destino) and all(os.path.getmtime(destino) >= os.path.getmtime(r) for r in origen)
    if al_dia and not rehacer:
        return destino, datos
    os.makedirs(carpeta, exist_ok=True)
    # El HTML va en salida/ (como lo deja json_a_pdf.py) para que encuentre ../fuentes/
    os.makedirs(json_a_pdf.CARPETA_SALIDA, exist_ok=True)
    ruta_html = os.path.join(json_a_pdf.CARPETA_SALIDA, "ahorro_%s.html" % id_norma)
    html = json_a_pdf.armar_html(datos)
    if fuente:
        html = html.replace("</head>", css_fuente(fuente) + "</head>", 1)
    with open(ruta_html, "w", encoding="utf-8") as f:
        f.write(html)
    json_a_pdf.pdf_weasyprint(ruta_html, destino)
    return destino, datos


# ---------------------------------------------------------------- conversión

def hojas(planas, doble_faz):
    return int(math.ceil(planas / 2.0)) if doble_faz else planas


def convertir(bcn, limpio, sup):
    """Pasa planas y tinta a hojas, papel, cartuchos y pesos. bcn y limpio vienen de resumir()."""
    doble = sup["doble_faz"]["valor"]
    papel = sup["papel"]
    iso = sup["cobertura_iso"]["valor"]
    kg_hoja = papel["gramaje_g_m2"] * papel["ancho_m"] * papel["alto_m"] / 1000.0
    clp_hoja = papel["precio_resma_clp"] / float(papel["hojas_por_resma"])
    r = {}
    for nombre, m in (("bcn", bcn), ("limpio", limpio)):
        h = hojas(m["planas"], doble)
        paginas_iso = m["tinta_planas_negras"] / iso
        r[nombre] = {
            "planas": m["planas"],
            "hojas": h,
            "resmas": h / float(papel["hojas_por_resma"]),
            "papel_kg": h * kg_hoja,
            "papel_clp": h * clp_hoja,
            "cobertura_media_pct": 100 * m["cobertura_media"],
            "paginas_iso": paginas_iso,
            "cartuchos": [{"nombre": c["nombre"],
                           "unidades": paginas_iso / c["rendimiento_paginas"],
                           "clp": paginas_iso / c["rendimiento_paginas"] * c["precio_clp"]}
                          for c in sup["cartuchos"]],
            "por_plana": [{"nombre": c["nombre"], "clp": m["planas"] * c["clp_por_plana"]}
                          for c in sup.get("precio_por_plana", [])],
        }
    b, l = r["bcn"], r["limpio"]

    def pct(a, z):
        return 100.0 * (a - z) / a if a else 0.0

    r["ahorro"] = {
        "planas": b["planas"] - l["planas"],
        "planas_pct": pct(b["planas"], l["planas"]),
        "hojas": b["hojas"] - l["hojas"],
        "papel_kg": b["papel_kg"] - l["papel_kg"],
        "papel_clp": b["papel_clp"] - l["papel_clp"],
        "tinta_pct": pct(b["paginas_iso"], l["paginas_iso"]),
        "cartuchos": [{"nombre": cb["nombre"],
                       "unidades": cb["unidades"] - cl["unidades"],
                       "clp": cb["clp"] - cl["clp"]}
                      for cb, cl in zip(b["cartuchos"], l["cartuchos"])],
        "por_plana": [{"nombre": cb["nombre"], "clp": cb["clp"] - cl["clp"]}
                      for cb, cl in zip(b["por_plana"], l["por_plana"])],
    }
    return r


def sumar(normas):
    """Suma los resultados de varias normas (la 'canasta' de un estudiante)."""
    claves = ("planas", "hojas", "resmas", "papel_kg", "papel_clp", "paginas_iso")
    tot = {}
    for lado in ("bcn", "limpio"):
        tot[lado] = {k: sum(n[lado][k] for n in normas) for k in claves}
        tot[lado]["cartuchos"] = [
            {"nombre": c["nombre"],
             "unidades": sum(n[lado]["cartuchos"][i]["unidades"] for n in normas),
             "clp": sum(n[lado]["cartuchos"][i]["clp"] for n in normas)}
            for i, c in enumerate(normas[0][lado]["cartuchos"])] if normas else []
        tot[lado]["por_plana"] = [
            {"nombre": c["nombre"], "clp": sum(n[lado]["por_plana"][i]["clp"] for n in normas)}
            for i, c in enumerate(normas[0][lado]["por_plana"])] if normas else []
    b, l = tot["bcn"], tot["limpio"]
    tot["ahorro"] = {
        "planas": b["planas"] - l["planas"],
        "planas_pct": 100.0 * (b["planas"] - l["planas"]) / b["planas"] if b["planas"] else 0.0,
        "hojas": b["hojas"] - l["hojas"],
        "papel_kg": b["papel_kg"] - l["papel_kg"],
        "papel_clp": b["papel_clp"] - l["papel_clp"],
        "tinta_pct": 100.0 * (b["paginas_iso"] - l["paginas_iso"]) / b["paginas_iso"] if b["paginas_iso"] else 0.0,
        "cartuchos": [{"nombre": cb["nombre"], "unidades": cb["unidades"] - cl["unidades"],
                       "clp": cb["clp"] - cl["clp"]} for cb, cl in zip(b["cartuchos"], l["cartuchos"])],
        "por_plana": [{"nombre": cb["nombre"], "clp": cb["clp"] - cl["clp"]}
                      for cb, cl in zip(b["por_plana"], l["por_plana"])],
    }
    return tot


def escalar(tot, factor):
    """Multiplica un total por un número de estudiantes (los porcentajes no cambian)."""
    def esc(d):
        out = {}
        for k, v in d.items():
            if k.endswith("_pct") or k == "nombre":
                out[k] = v
            elif isinstance(v, list):
                out[k] = [esc(x) for x in v]
            elif isinstance(v, dict):
                out[k] = esc(v)
            else:
                out[k] = v * factor
        return out
    return esc(tot)


# ---------------------------------------------------------------- salida

def redondear(x, dec=2):
    if isinstance(x, float):
        return round(x, dec)
    if isinstance(x, dict):
        return {k: redondear(v, dec) for k, v in x.items()}
    if isinstance(x, list):
        return [redondear(v, dec) for v in x]
    return x


def nombre_norma(datos, id_norma):
    """Nombre corto para la tabla y título, sacados del JSON."""
    n = datos.get("norma") or {}
    return "%s %s" % (n.get("tipo") or "Norma", n.get("numero") or id_norma), n.get("titulo")


def guardar_csv(resultados, ruta):
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        cab = ["id_norma", "norma", "fuente_json",
               "planas_bcn", "planas_limpio", "ahorro_planas", "ahorro_planas_pct",
               "hojas_bcn", "hojas_limpio", "ahorro_hojas",
               "cobertura_bcn_pct", "cobertura_limpio_pct",
               "tinta_bcn_paginas_iso", "tinta_limpio_paginas_iso", "ahorro_tinta_pct",
               "ahorro_papel_kg", "ahorro_papel_clp"]
        cartuchos = [c["nombre"] for c in resultados[0]["ahorro"]["cartuchos"]] if resultados else []
        cab += ["ahorro_clp " + c for c in cartuchos]
        cab += ["ahorro_clp " + c["nombre"] for c in (resultados[0]["ahorro"]["por_plana"] if resultados else [])]
        w.writerow(cab)
        for r in resultados:
            b, l, a = r["bcn"], r["limpio"], r["ahorro"]
            fila = [r["id_norma"], r["norma"], r["fuente_json"],
                    b["planas"], l["planas"], a["planas"], "%.1f" % a["planas_pct"],
                    b["hojas"], l["hojas"], a["hojas"],
                    "%.2f" % b["cobertura_media_pct"], "%.2f" % l["cobertura_media_pct"],
                    "%.0f" % b["paginas_iso"], "%.0f" % l["paginas_iso"], "%.1f" % a["tinta_pct"],
                    "%.2f" % a["papel_kg"], "%.0f" % a["papel_clp"]]
            fila += ["%.0f" % c["clp"] for c in a["cartuchos"]]
            fila += ["%.0f" % c["clp"] for c in a["por_plana"]]
            w.writerow(fila)


def main():
    ap = argparse.ArgumentParser(description="Mide el ahorro de papel y tinta: PDF de Ley Chile vs PDF limpio")
    ap.add_argument("ids", nargs="*", help="idNorma a medir (por defecto, todos los de datos/pdf/)")
    ap.add_argument("--rehacer", action="store_true", help="volver a armar los PDF limpios")
    ap.add_argument("--supuestos", default=SUPUESTOS)
    ap.add_argument("--salida", help="carpeta de resultados (por defecto salida/ahorro o salida/ahorro/<fuente>)")
    ap.add_argument("--fuente", help="medir el PDF limpio con otra fuente (.ttf u .otf), por ejemplo Ryman Eco")
    a = ap.parse_args()
    if a.fuente and not os.path.exists(a.fuente):
        raise SystemExit("No encuentro la fuente %s" % a.fuente)
    if not a.salida:
        a.salida = CARPETA_AHORRO
        if a.fuente:
            a.salida = os.path.join(CARPETA_AHORRO, os.path.splitext(os.path.basename(a.fuente))[0])

    with open(a.supuestos, encoding="utf-8") as f:
        sup = json.load(f)
    dpi = sup["medicion"]["dpi"]
    umbral = sup["medicion"]["umbral_negro"]

    ids = a.ids
    if not ids and os.path.isdir(CARPETA_PDF):
        ids = sorted(os.path.splitext(n)[0] for n in os.listdir(CARPETA_PDF) if n.lower().endswith(".pdf"))
    if not ids:
        raise SystemExit("No hay PDF en %s. Baja cada norma desde Ley Chile (PDF con notas) y "
                         "guárdala como datos/pdf/<idNorma>.pdf" % CARPETA_PDF)
    os.makedirs(a.salida, exist_ok=True)

    resultados, por_plana = [], []
    for id_norma in ids:
        ruta_bcn = os.path.join(CARPETA_PDF, "%s.pdf" % id_norma)
        if not os.path.exists(ruta_bcn):
            print("  ! falta %s: la salto" % ruta_bcn)
            continue
        ruta_limpio, datos = armar_limpio(id_norma, ruta_bcn, a.rehacer, a.fuente, a.salida)
        fuente = (datos.get("fuente") or {}).get("tipo") or "?"
        nombre, titulo = nombre_norma(datos, id_norma)
        filas_b = medir_pdf(ruta_bcn, dpi, umbral)
        filas_l = medir_pdf(ruta_limpio, dpi, umbral)
        for lado, filas in (("bcn", filas_b), ("limpio", filas_l)):
            for fl in filas:
                por_plana.append([id_norma, lado, fl["plana"], fl["ancho_pt"], fl["alto_pt"],
                                  "%.5f" % fl["cobertura"], "%.5f" % fl["pixeles_negros"]])
        mb, ml = resumir(filas_b), resumir(filas_l)
        r = convertir(mb, ml, sup)
        r.update({"id_norma": id_norma, "norma": nombre, "titulo": titulo, "fuente_json": fuente,
                  "tamano_bcn_pt": mb["tamano_pt"], "tamano_limpio_pt": ml["tamano_pt"],
                  "pixeles_negros_bcn_pct": 100 * mb["pixeles_negros_media"],
                  "pixeles_negros_limpio_pct": 100 * ml["pixeles_negros_media"]})
        resultados.append(r)
        print("%-22s planas %5d -> %5d (ahorro %.1f%%)   ahorro de tinta %.1f%%   [%s]" % (
            nombre, mb["planas"], ml["planas"], r["ahorro"]["planas_pct"], r["ahorro"]["tinta_pct"], fuente))

    if not resultados:
        raise SystemExit("No se midió ninguna norma.")
    canasta = sumar(resultados)
    estudiantes = sup["estudiantes_derecho"]["valor"]
    salida = {
        "generado": datetime.date.today().isoformat(),
        "metodo": "ahorro.md",
        "fuente_tipografica": os.path.basename(a.fuente) if a.fuente else "estilos.css (Source Serif 4 y Source Sans 3)",
        "supuestos": sup,
        "normas": redondear(resultados),
        "canasta": {
            "descripcion": "Un estudiante imprime una vez cada norma medida",
            "normas": [r["id_norma"] for r in resultados],
            "por_estudiante": redondear(canasta),
            "estudiantes": estudiantes,
            "todos_los_estudiantes": redondear(escalar(canasta, estudiantes)),
        },
    }
    with open(os.path.join(a.salida, "ahorro.json"), "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, indent=2)
    guardar_csv(resultados, os.path.join(a.salida, "ahorro.csv"))
    with open(os.path.join(a.salida, "paginas.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["id_norma", "pdf", "plana", "ancho_pt", "alto_pt", "cobertura", "pixeles_negros"])
        w.writerows(por_plana)

    a_ = canasta["ahorro"]
    t = escalar(canasta, estudiantes)["ahorro"]
    print()
    print("Canasta (%d normas): ahorro de %d planas (%.1f%%) y %.1f%% de tinta" % (
        len(resultados), a_["planas"], a_["planas_pct"], a_["tinta_pct"]))
    print("Si %s estudiantes la imprimen una vez, se ahorran: %s hojas, %.1f t de papel, $%s en papel" % (
        "{:,}".format(estudiantes).replace(",", "."), "{:,.0f}".format(t["hojas"]).replace(",", "."),
        t["papel_kg"] / 1000, "{:,.0f}".format(t["papel_clp"]).replace(",", ".")))
    for c in t["cartuchos"]:
        print("   %s: %s cartuchos, $%s" % (c["nombre"], "{:,.0f}".format(c["unidades"]).replace(",", "."),
                                           "{:,.0f}".format(c["clp"]).replace(",", ".")))
    for c in t["por_plana"]:
        print("   %s: $%s" % (c["nombre"], "{:,.0f}".format(c["clp"]).replace(",", ".")))
    print("Resultados en", a.salida)


if __name__ == "__main__":
    main()
