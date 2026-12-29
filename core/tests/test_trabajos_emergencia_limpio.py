"""Los trabajos realizados de la emergencia sin renglones repetidos (pedido
del usuario, 2026-12-18)."""
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from ..cuaderno_obra import Item, Liquidado, generar_pdf_cuaderno
from ..reporte_emergencia import (ROTOMARTILLO, _lineas_de_trabajo,
                                  datos_de_la_atencion, datos_del_reporte,
                                  generar_pdf_emergencia)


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

    def rotomartillo(self, horas, tramo, ejecutado=True):
        return _lineas_de_trabajo(liquidado(
            ('*010010', 'ALQUILER POR HORA DE MARTILLO DEMOLEDOR', horas),
            ('*010011', 'ALQUILER POR HORA DE GRUPO ELECTROGENO', horas),
            plano=[{'tipo': 'atencion', 'ejecutado': ejecutado,
                    'rotomartillo': tramo}]))

    def test_el_rotomartillo_dice_de_que_hora_a_que_hora(self):
        for horas, tramo, texto in [
                (0.5, ['09:00', '09:30'], 'de 09:00 a 09:30 (0.5 h)'),
                (2.33, ['9:00', '11:20'], 'de 09:00 a 11:20 (2.33 h)'),
                (1.25, ['23:30', '00:45'], 'de 23:30 a 00:45 (1.25 h)')]:
            self.assertEqual(self.rotomartillo(horas, tramo),
                             [f'{ROTOMARTILLO} {texto}'])

    def test_sin_horario_o_si_no_cuadra_solo_van_las_horas(self):
        for tramo in (None, [], ['09:00'], ['09:00', None], ['x', '09:30'],
                      ['25:00', '25:30'], ['09:00', '11:00']):
            self.assertEqual(self.rotomartillo(0.5, tramo),
                             [f'{ROTOMARTILLO} (0.5 h)'])

    def test_el_tramo_de_matriz_dice_sus_fases_y_metros(self):
        partida = ('*070203', 'Cambio de Cable Subterraneo de BT', 1.5)
        for fases, texto in [
                (1, 'Se cambió 1 fase de la matriz NYY 3-1x10: 1.5 m'),
                (2, 'Se cambiaron 2 fases de la matriz NYY 3-1x10: 1.5 m'),
                (None, 'Se cambió un tramo de la matriz NYY 3-1x10: 1.5 m')]:
            cable = {'tipo': 'cable', 'estado': 'P', 'metros': 1.5,
                     'descripcion': 'NYY 3-1x10', 'fases': fases}
            self.assertEqual(
                _lineas_de_trabajo(liquidado(partida, plano=[cable])), [texto])
            # Sin cobrarse no se dice.
            self.assertEqual(_lineas_de_trabajo(liquidado(plano=[cable])), [])
        # Sin el tramo en el plano, la partida no se pierde.
        self.assertEqual(_lineas_de_trabajo(liquidado(partida)),
                         ['Cambio de Cable Subterraneo de BT (1.5)'])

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


class SuministrosDelReporteTests(SimpleTestCase):
    """La casilla SUMINISTRO lleva los SUM del plano (2026-12-28)."""

    def setUp(self):
        self.sst = SimpleNamespace(
            codigo='1234567', sst='', incidencia='', fecha_ejecucion=None,
            hora_ejecucion=None, distrito='SURCO')

    def datos(self, *sums):
        liq = liquidado(plano=[{'assetId': 'suministro', 'codigo': n}
                               for n in sums])
        liq.postes = ['111']
        return datos_del_reporte(self.sst, liq), liq

    def test_van_los_dos_intervenidos_y_el_cuaderno_dice_lo_mismo(self):
        d, liq = self.datos('222', '333')
        self.assertEqual(d['suministro'], '222, 333')
        self.assertIn('Suministro: 222, 333',
                      datos_de_la_atencion(self.sst, liq))
        self.assertTrue(generar_pdf_emergencia(d).startswith(b'%PDF'))

    def test_sin_sum_en_el_plano_va_el_de_la_sst(self):
        self.assertEqual(self.datos()[0]['suministro'], '111')


class DistritoLargoTests(SimpleTestCase):
    def test_el_distrito_largo_no_rompe_el_pdf(self):
        pdf = generar_pdf_cuaderno({
            'numero': '000001', 'sst': '1234567', 'direccion': 'x',
            'distrito': 'VILLA MARIA DEL TRIUNFO', 'fecha': '', 'hora': '',
            'encargado': 'Jhon Contreras'}, ['Línea'])
        self.assertTrue(pdf.startswith(b'%PDF'))


class PartidasDeMatrizTests(TestCase):
    def test_quedan_en_la_subterranea_con_su_precio_y_su_cable(self):
        from ..models import Actividad, ManoDeObra, Material, TipoTrabajo
        Actividad.objects.get_or_create(
            nombre='Conexiones subterraneas por emergencia')
        for _ in range(2):
            call_command('configurar_emergencia_subterranea', stdout=StringIO())
        tipo = TipoTrabajo.objects.get(nombre='Conexiones subterraneas emergencia')
        for partida, precio in (('*070203', '92.71'), ('*070204', '139.07')):
            mo = ManoDeObra.objects.get(partida=partida)
            self.assertEqual(mo.precio, Decimal(precio))
            self.assertTrue(mo.tipos_trabajo.filter(tipo_trabajo=tipo).exists())
        self.assertTrue(Material.objects.filter(matricula='5031173').exists())
