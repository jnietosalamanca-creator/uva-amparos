"""Pruebas del paso 4 (unittest, sin librerías nuevas).

    python -m unittest prueba_citas -v
"""
import unittest

from paso4_validar import cita_literal, errores_de_valores

TEXTO = ("En consecuencia, con apoyo en el artículo 63, fracción IV,\nde la Ley de Amparo, se decreta el\n"
         "sobreseimiento ante la inexistencia del acto reclamado.")
CITA = "se decreta el sobreseimiento ante la inexistencia del acto reclamado"


class Citas(unittest.TestCase):
    def test_cita_literal_pasa(self):
        self.assertTrue(cita_literal(CITA, TEXTO))

    def test_otros_saltos_de_linea_pasa(self):
        self.assertTrue(cita_literal("se decreta\n\nel   sobreseimiento ante\tla inexistencia\r\ndel acto reclamado", TEXTO))

    def test_una_palabra_cambiada_falla(self):
        self.assertFalse(cita_literal(CITA.replace("inexistencia", "existencia del"), TEXTO))
        self.assertFalse(cita_literal(CITA.replace("decreta", "declara"), TEXTO))


class Valores(unittest.TestCase):
    FILA = {"tema": "ORDEN_APREHENSION", "sentido": "desecha", "efectos": "", "causal": "INEXISTENCIA"}

    def test_desecha_con_inexistencia_falla(self):
        self.assertIn("desecha con INEXISTENCIA", errores_de_valores(self.FILA))

    def test_desecha_con_causal_del_61_pasa(self):
        self.assertEqual(errores_de_valores({**self.FILA, "causal": "EXTEMPORANEA"}), [])


if __name__ == "__main__":
    unittest.main()
