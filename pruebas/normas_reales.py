# -*- coding: utf-8 -*-
"""
Pruebas con normas reales, en tu computador (los archivos de BCN no se suben al repo).

Para cada norma que tengas en datos/xml/<id>.xml y/o datos/pdf/<id>.pdf, corre los tres
modos (solo XML, solo PDF y XML+PDF) y compara el resultado con una «referencia»: una
copia del resultado que revisaste y diste por bueno, guardada en datos/referencia/<id>/.

Uso:
  python pruebas/normas_reales.py fijar 29438        guarda el resultado actual como referencia
  python pruebas/normas_reales.py fijar              (todas las normas que tengas)
  python pruebas/normas_reales.py ver 29438          compara con la referencia y muestra diferencias

La prueba automática (pruebas/test_normas_reales.py, dentro de
`python -m unittest discover pruebas`) hace lo mismo que «ver» para cada norma con
referencia y falla si algo cambió. Cuando un cambio sea a propósito, revísalo y vuelve a
«fijar» esa norma.
"""

import contextlib
import copy
import io
import json
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import bcn_pdf  # noqa: E402
import bcn_xml  # noqa: E402

CARPETA_XML = os.path.join(RAIZ, "datos", "xml")
CARPETA_PDF = os.path.join(RAIZ, "datos", "pdf")
CARPETA_REFERENCIA = os.path.join(RAIZ, "datos", "referencia")
MODOS = ("xml", "pdf", "xml+pdf")


def normas_disponibles():
    ids = set()
    for carpeta, ext in ((CARPETA_XML, ".xml"), (CARPETA_PDF, ".pdf")):
        if os.path.isdir(carpeta):
            ids.update(f[:-len(ext)] for f in os.listdir(carpeta) if f.endswith(ext))
    return sorted(ids, key=lambda s: (len(s), s))


def normas_con_referencia():
    if not os.path.isdir(CARPETA_REFERENCIA):
        return []
    return sorted((d for d in os.listdir(CARPETA_REFERENCIA)
                   if os.path.exists(os.path.join(CARPETA_REFERENCIA, d, "resumen.json"))),
                  key=lambda s: (len(s), s))


def _estable(datos):
    """Quita lo que cambia sin que cambie la norma (día de descarga, ruta del archivo)."""
    datos = copy.deepcopy(datos)
    fuente = datos.get("fuente", {})
    fuente.pop("obtenido", None)
    for k in ("archivo", "archivo_pdf"):
        if k in fuente:
            fuente[k] = os.path.basename(fuente[k])
    return datos


def _contar(datos):
    todas = list(bcn_xml.recorrer(datos["partes"]))
    arts = [p for p in todas if p["tipo"] == "articulo"]
    return {
        "divisiones": sum(p["tipo"] != "articulo" for p in todas),
        "articulos": sum(not p["transitorio"] for p in arts),
        "transitorios": sum(p["transitorio"] for p in arts),
        "derogados": sum(p["derogado"] for p in arts),
        "notas": len(datos.get("notas") or []) + sum(len(p["notas"]) for p in todas),
        "anotaciones": sum(len(p["modificaciones"]) for p in todas),
        "version": datos["norma"].get("fecha_version"),
    }


def procesar(id_norma):
    """Corre los modos que se puedan con los archivos que hay. Devuelve
    {"resumen": {...}, "xml": datos, "pdf": datos, "xml+pdf": datos} (solo los modos posibles)."""
    ruta_xml = os.path.join(CARPETA_XML, id_norma + ".xml")
    ruta_pdf = os.path.join(CARPETA_PDF, id_norma + ".pdf")
    salida, resumen = {}, {"id_norma": id_norma}
    xml = pdf = None
    with contextlib.redirect_stdout(io.StringIO()):
        if os.path.exists(ruta_xml):
            xml, h_in, h_out = bcn_xml.convertir(ruta_xml, id_norma)
            resumen["xml"] = dict(_contar(xml), revision=bcn_xml.revisar(xml, h_in, h_out))
            salida["xml"] = xml
        if os.path.exists(ruta_pdf) and bcn_pdf.pdfplumber is not None:
            pdf, inf = bcn_pdf.convertir(ruta_pdf, id_norma)
            resumen["pdf"] = dict(_contar(pdf), revision=bcn_pdf.revisar(pdf, inf))
            salida["pdf"] = pdf
    if xml is not None and pdf is not None:
        junto = copy.deepcopy(xml)
        sin_par, auditoria = bcn_pdf.fusionar(junto, pdf)
        resumen["xml+pdf"] = dict(_contar(junto), sin_par=sin_par,
                                  diferencias_texto=sorted({f[2] for f in auditoria}),
                                  articulos_con_diferencias=len(auditoria),
                                  veredicto=junto["fuente"]["verificacion"]["veredicto"])
        salida["xml+pdf"] = junto
    salida = {k: _estable(v) for k, v in salida.items()}
    salida["resumen"] = resumen
    return salida


def fijar(id_norma):
    res = procesar(id_norma)
    carpeta = os.path.join(CARPETA_REFERENCIA, id_norma)
    os.makedirs(carpeta, exist_ok=True)
    for nombre, datos in res.items():
        with open(os.path.join(carpeta, nombre + ".json"), "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=1)
    return res["resumen"]


def leer_referencia(id_norma):
    carpeta = os.path.join(CARPETA_REFERENCIA, id_norma)
    ref = {}
    for nombre in ("resumen",) + MODOS:
        ruta = os.path.join(carpeta, nombre + ".json")
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as f:
                ref[nombre] = json.load(f)
    return ref


def _partes_por_rotulo(datos):
    return [(p.get("rotulo"), p) for p in bcn_xml.recorrer(datos["partes"])]


def diferencias(id_norma, maximo=15):
    """Compara el resultado actual con la referencia. Devuelve una lista de textos
    legibles (vacía si todo es igual)."""
    ref = leer_referencia(id_norma)
    act = procesar(id_norma)
    difs = []
    for modo in MODOS:
        if (modo in ref) != (modo in act):
            difs.append("%s: %s" % (modo, "falta el archivo de entrada" if modo in ref else "no hay referencia (vuelve a fijar)"))
            continue
        if modo not in ref or ref[modo] == act[modo]:
            continue
        r, a = ref[modo], act[modo]
        for k in ("norma", "encabezado", "notas", "promulgacion", "fuente"):
            if r.get(k) != a.get(k):
                difs.append("%s: cambió «%s»" % (modo, k))
        pr, pa = _partes_por_rotulo(r), _partes_por_rotulo(a)
        if [x for x, _ in pr] != [x for x, _ in pa]:
            solo_r = [x for x, _ in pr if x not in {y for y, _ in pa}]
            solo_a = [x for x, _ in pa if x not in {y for y, _ in pr}]
            difs.append("%s: cambió la estructura (antes %d partes, ahora %d; ya no están: %s; nuevas: %s)"
                        % (modo, len(pr), len(pa), solo_r[:5], solo_a[:5]))
        else:
            for (rot, p), (_, q) in zip(pr, pa):
                for campo in ("parrafos", "notas", "modificaciones", "titulo", "derogado", "transitorio"):
                    if p.get(campo) != q.get(campo):
                        difs.append("%s: %s cambió en «%s»" % (modo, rot, campo))
    if ref.get("resumen") != act["resumen"]:
        for modo in MODOS:
            a, b = ref.get("resumen", {}).get(modo), act["resumen"].get(modo)
            if a != b:
                cambios = {k: (a.get(k) if a else None, b.get(k) if b else None)
                           for k in set(a or {}) | set(b or {}) if (a or {}).get(k) != (b or {}).get(k)}
                difs.append("%s: resumen %s" % (modo, {k: "%s → %s" % v for k, v in cambios.items()}))
    if len(difs) > maximo:
        difs = difs[:maximo] + ["... y %d diferencias más" % (len(difs) - maximo)]
    return difs


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("fijar", "ver"):
        print(__doc__)
        sys.exit(2)
    accion, ids = sys.argv[1], sys.argv[2:]
    if not ids:
        ids = normas_disponibles() if accion == "fijar" else normas_con_referencia()
    if not ids:
        print("No hay normas en datos/xml ni datos/pdf" if accion == "fijar" else "No hay referencias: usa «fijar»")
    for id_norma in ids:
        if accion == "fijar":
            r = fijar(id_norma)
            print("%s: referencia guardada en datos/referencia/%s/" % (id_norma, id_norma))
            for modo in MODOS:
                if modo in r:
                    print("   %-8s %s" % (modo, r[modo]))
        else:
            difs = diferencias(id_norma)
            print("%s: %s" % (id_norma, "igual a la referencia" if not difs else "%d diferencia(s)" % len(difs)))
            for d in difs:
                print("   ", d)


if __name__ == "__main__":
    main()
