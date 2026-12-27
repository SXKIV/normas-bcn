"""Pruebas sin red de medir_ahorro.py (medición de tinta y conversión a hojas, cartuchos y pesos)."""

import json
import os
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import medir_ahorro  # noqa: E402

with open(os.path.join(RAIZ, "ahorro_supuestos.json"), encoding="utf-8") as f:
    SUP = json.load(f)


def medida(planas, cobertura):
    return {"planas": planas, "cobertura_media": cobertura, "pixeles_negros_media": cobertura,
            "tinta_planas_negras": planas * cobertura, "tamano_pt": "612x792"}


class PruebaAhorro(unittest.TestCase):

    def test_mide_la_muestra(self):
        filas = medir_ahorro.medir_pdf(os.path.join(RAIZ, "pruebas", "ley18010_muestra.pdf"), dpi=50)
        self.assertGreater(len(filas), 0)
        for f in filas:
            # una página de texto entinta poco, pero algo
            self.assertGreater(f["cobertura"], 0.001)
            self.assertLess(f["cobertura"], 0.30)

    def test_conversion(self):
        r = medir_ahorro.convertir(medida(100, 0.06), medida(80, 0.05), SUP)
        self.assertEqual(r["ahorro"]["planas"], 20)
        self.assertAlmostEqual(r["ahorro"]["planas_pct"], 20.0)
        hojas_bcn = 50 if SUP["doble_faz"]["valor"] else 100
        self.assertEqual(r["bcn"]["hojas"], hojas_bcn)
        # tinta: 100*0.06 = 6 planas negras vs 80*0.05 = 4  ->  33,3 % menos
        self.assertAlmostEqual(r["ahorro"]["tinta_pct"], 100 / 3.0, places=6)
        iso = SUP["cobertura_iso"]["valor"]
        self.assertAlmostEqual(r["bcn"]["paginas_iso"], 6 / iso)
        c = SUP["cartuchos"][0]
        self.assertAlmostEqual(r["ahorro"]["cartuchos"][0]["clp"], 2 / iso / c["rendimiento_paginas"] * c["precio_clp"])

    def test_precio_por_plana(self):
        r = medir_ahorro.convertir(medida(100, 0.06), medida(80, 0.05), SUP)
        for c, a in zip(SUP["precio_por_plana"], r["ahorro"]["por_plana"]):
            self.assertEqual(a["clp"], 20 * c["clp_por_plana"])

    def test_planas_impares_en_doble_faz(self):
        self.assertEqual(medir_ahorro.hojas(5, True), 3)
        self.assertEqual(medir_ahorro.hojas(5, False), 5)

    def test_canasta_y_proyeccion(self):
        a = medir_ahorro.convertir(medida(100, 0.06), medida(80, 0.05), SUP)
        b = medir_ahorro.convertir(medida(300, 0.05), medida(200, 0.05), SUP)
        tot = medir_ahorro.sumar([a, b])
        self.assertEqual(tot["ahorro"]["planas"], 120)
        self.assertAlmostEqual(tot["ahorro"]["planas_pct"], 30.0)
        todos = medir_ahorro.escalar(tot, 1000)
        self.assertEqual(todos["ahorro"]["planas"], 120000)
        self.assertAlmostEqual(todos["ahorro"]["planas_pct"], 30.0)


if __name__ == "__main__":
    unittest.main()
