"""Los trabajos realizados de la emergencia sin renglones repetidos (pedido
del usuario, 2026-12-18)."""
from decimal import Decimal

from django.test import SimpleTestCase

from ..cuaderno_obra import Item, Liquidado, generar_pdf_cuaderno
from ..reporte_emergencia import ROTOMARTILLO, _lineas_de_trabajo


def liquidado(*partidas, plano=()):
    return Liquidado(
        partidas=[Item(c, d, Decimal(str(n))) for c, d, n in partidas],
        elementos_plano=list(plano))


class TrabajosTests(SimpleTestCase):
    def test_martillo_y_grupo_son_una_sola_frase(self):
        lineas = _lineas_de_trabajo(liquidado(
            ('*010010', 'ALQUILER POR HORA DE MARTILLO DEMOLEDOR', 1.5),
            ('*010011', 'ALQUILER POR HORA DE GRUPO ELECTROGENO', 1.5)))
        self.assertEqual(lineas, [f'{ROTOMARTILLO} (1.5 h)'])
        self.assertEqual(ROTOMARTILLO,
                         'Se utilizó rotomartillo y grupo electrógeno')

    def test_vereda_y_acometida_subterranea_no_van_como_partida(self):
        plano = [{'tipo': 'vereda', 'pano': 'vereda', 'largo': 1.24,
                  'ancho': 1}]
        lineas = _lineas_de_trabajo(liquidado(
            ('*073803', 'Reparacion de Veredas Emergencia', 1.24),
            ('*070804', 'Reparación de Acometidas Subterraneas', 1),
            ('*076400', 'Uso de tripode', 1), plano=plano))
        self.assertNotIn('Reparacion de Veredas Emergencia (1.24)', lineas)
        self.assertFalse(any('Acometidas Subterraneas' in l for l in lineas))
        self.assertTrue(any(l.startswith('Se reparó vereda: 1.24 x 1')
                            for l in lineas))
        self.assertIn('Uso de tripode (1)', lineas)


class DistritoLargoTests(SimpleTestCase):
    def test_el_distrito_largo_no_rompe_el_pdf(self):
        pdf = generar_pdf_cuaderno({
            'numero': '000001', 'sst': '1234567', 'direccion': 'x',
            'distrito': 'VILLA MARIA DEL TRIUNFO', 'fecha': '', 'hora': '',
            'encargado': 'Jhon Contreras'}, ['Línea'])
        self.assertTrue(pdf.startswith(b'%PDF'))
