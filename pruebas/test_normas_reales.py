"""Pruebas con normas reales de tu computador: compara cada norma que tenga referencia
en datos/referencia/ con el resultado actual (ver pruebas/normas_reales.py).

En GitHub no hay normas reales, así que estas pruebas se saltan ahí.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import normas_reales  # noqa: E402

IDS = normas_reales.normas_con_referencia()


@unittest.skipUnless(IDS, "no hay normas con referencia en datos/referencia/ "
                          "(python pruebas/normas_reales.py fijar <id>)")
class PruebaNormasReales(unittest.TestCase):

    def test_igual_a_la_referencia(self):
        for id_norma in IDS:
            with self.subTest(norma=id_norma):
                difs = normas_reales.diferencias(id_norma)
                self.assertFalse(difs, "\n".join(
                    ["La norma %s cambió respecto de su referencia:" % id_norma] + difs +
                    ["Si el cambio es correcto: python pruebas/normas_reales.py fijar %s" % id_norma]))

    def test_revision_ok(self):
        for id_norma in IDS:
            resumen = normas_reales.leer_referencia(id_norma)["resumen"]
            for modo in ("xml", "pdf"):
                if modo in resumen:
                    with self.subTest(norma=id_norma, modo=modo):
                        self.assertEqual(resumen[modo]["revision"], 0,
                                         "la revisión de texto perdido no dio OK")


if __name__ == "__main__":
    unittest.main()
