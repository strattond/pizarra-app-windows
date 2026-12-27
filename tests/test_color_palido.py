"""Color de las equipaciones cuando el sol deja casi blanca la de un equipo (analytics/pipeline.py, kit_pareja)."""
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analytics.pipeline import kit_hex, kit_pareja, kits_iguales  # noqa: E402


def lab(*x):
    return cv2.cvtColor(np.uint8([[x]]), cv2.COLOR_LAB2BGR)[0, 0].astype(float)


BLANCA, AMARILLA = lab(252, 128, 128), lab(239, 122, 153)      # medidas en un partido entero, amarillo contra blanco


class Palido(unittest.TestCase):
    def test_por_separado_se_confundian(self):
        self.assertTrue(kits_iguales(dict(A=kit_hex(AMARILLA), B=kit_hex(BLANCA))))

    def test_el_amarillo_conserva_su_tono_en_cualquier_orden(self):
        for a, b, k in ((AMARILLA, BLANCA, 0), (BLANCA, AMARILLA, 1)):
            out = kit_pareja(a, b)
            self.assertFalse(kits_iguales(dict(zip("AB", out))))
            r, g, az = (int(out[k][i:i + 2], 16) for i in (1, 3, 5))
            self.assertGreater(min(r, g) - az, 80)             # amarillo
            self.assertEqual(out[1 - k], kit_hex(BLANCA))

    def test_dos_blancas_siguen_iguales(self):
        crema = lab(245, 128, 134)
        self.assertEqual(kit_pareja(crema, BLANCA), [kit_hex(crema), kit_hex(BLANCA)])

    def test_los_colores_distintos_no_cambian(self):
        rojo, azul = lab(120, 180, 160), lab(80, 140, 80)
        self.assertEqual(kit_pareja(rojo, azul), [kit_hex(rojo), kit_hex(azul)])
        self.assertEqual(kit_pareja(rojo, AMARILLA), [kit_hex(rojo), kit_hex(AMARILLA)])   # solo se toca si chocan

    def test_kits_iguales_sin_datos(self):
        self.assertFalse(kits_iguales(None)); self.assertFalse(kits_iguales({}))


if __name__ == "__main__":
    unittest.main()
