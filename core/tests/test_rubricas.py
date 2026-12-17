"""Rúbrica de Jhon Contreras: solo en las SST que él liquida."""
from datetime import date

from django.test import SimpleTestCase

from ..cuaderno_obra import Liquidado
from ..models import SST
from ..reporte_emergencia import datos_del_reporte
from ..rubricas import rubrica_de


class RubricasTests(SimpleTestCase):

    def test_jhon_contreras_tiene_su_rubrica(self):
        ruta = rubrica_de(' JContreras@encossa.com ')
        self.assertIsNotNone(ruta)
        self.assertTrue(ruta.exists())

    def test_los_demas_no(self):
        self.assertIsNone(rubrica_de('otro@encossa.com'))
        self.assertIsNone(rubrica_de(''))
        self.assertIsNone(rubrica_de(None))

    def test_el_reporte_la_lleva_solo_si_liquido_el(self):
        sst = SST(codigo='3917129', fecha_ejecucion=date(2026, 12, 17))
        suyo = datos_del_reporte(sst, Liquidado(
            capataz='Jhon Contreras', capataz_email='jcontreras@encossa.com'))
        otro = datos_del_reporte(sst, Liquidado(
            capataz='Otro', capataz_email='otro@encossa.com'))
        self.assertIsNotNone(suyo['rubrica'])
        self.assertIsNone(otro['rubrica'])
