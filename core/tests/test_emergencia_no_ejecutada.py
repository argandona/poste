"""Emergencia no ejecutada: viaje indebido o derivado a cuadrilla mayor
(pedido del 2026-12-16)."""
from datetime import date
from decimal import Decimal

from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from ..atencion_emergencia import (horas_del_reporte, lo_que_cuenta, motivo,
                                   se_ejecuto)
from ..cuaderno_obra import Liquidado
from ..models import (SST, Actividad, Material, StockCamion, TipoTrabajo,
                      Usuario)
from ..reporte_emergencia import datos_del_reporte
from ..reporte_veredas import panos_de_la_sst
from .base import BaseAPITestCase

VEREDA = {'tipo': 'vereda', 'largo': 2, 'ancho': 1, 'espesor': 10}
HORAS = {'asignacion': '08:00', 'llegada': '08:40', 'inicio': '08:50',
         'servicio': '', 'termino': '09:30', 'retirada': '09:45'}


def indebido(comentario='No había corte'):
    return {'tipo': 'atencion', 'ejecutado': False, 'motivo': 'indebido',
            'comentario': comentario, 'horas': HORAS}


DERIVADO = {'tipo': 'atencion', 'ejecutado': False, 'motivo': 'derivado',
            'horas': HORAS}


class AtencionDelPlanoTests(SimpleTestCase):

    def test_sin_respuesta_cuenta_como_ejecutado(self):
        self.assertTrue(se_ejecuto([VEREDA]))
        self.assertIsNone(motivo([VEREDA]))
        self.assertEqual(lo_que_cuenta([VEREDA]), [VEREDA])

    def test_ejecutado_deja_todo(self):
        plano = [VEREDA, {'tipo': 'atencion', 'ejecutado': True}]
        self.assertTrue(se_ejecuto(plano))
        self.assertEqual(lo_que_cuenta(plano), plano)

    def test_no_ejecutado_no_reporta_los_panos(self):
        for a in (indebido(), DERIVADO):
            plano = [VEREDA, a]
            self.assertFalse(se_ejecuto(plano))
            self.assertEqual(lo_que_cuenta(plano), [a])
        self.assertEqual(motivo([indebido()]), 'indebido')
        self.assertEqual(motivo([DERIVADO]), 'derivado')

    def test_las_horas_y_las_de_antes_del_motivo(self):
        self.assertEqual(horas_del_reporte([DERIVADO])['llegada'], '08:40')
        viejo = {'tipo': 'atencion', 'ejecutado': False,
                 'inicio': '10:00', 'fin': '11:00'}
        h = horas_del_reporte([viejo])
        self.assertEqual((h['inicio'], h['termino']), ('10:00', '11:00'))
        self.assertEqual(horas_del_reporte([])['retirada'], '')

    def test_reporte_de_veredas_sin_los_panos_no_ejecutados(self):
        self.assertEqual(panos_de_la_sst(lo_que_cuenta([VEREDA, DERIVADO]), []),
                         [])


class ReporteDeCampoTests(SimpleTestCase):

    def reporte(self, plano):
        sst = SST(codigo='3917129', distrito='SURCO',
                  fecha_ejecucion=date(2026, 12, 16))
        return datos_del_reporte(sst, Liquidado(
            elementos_plano=lo_que_cuenta(plano),
            actividad='Conexiones subterraneas por emergencia'))

    def test_viaje_indebido_con_su_motivo_y_las_horas(self):
        d = self.reporte([indebido('Cliente ausente'), VEREDA])
        self.assertEqual(d['trabajos'][0], 'Viaje indebido: Cliente ausente')
        self.assertFalse(any('vereda' in t for t in d['trabajos']))
        self.assertEqual((d['h_asignacion'], d['h_llegada'], d['h_inicio'],
                          d['h_termino'], d['h_retirada']),
                         ('08:00', '08:40', '08:50', '09:30', '09:45'))

    def test_derivado_lo_dice_y_no_reporta_paños(self):
        d = self.reporte([DERIVADO, VEREDA])
        self.assertEqual(d['trabajos'][0],
                         'Se avanzó el trabajo y se derivó a una cuadrilla mayor')
        self.assertFalse(any('vereda' in t for t in d['trabajos']))


class StockDelCamionActivoTests(BaseAPITestCase):

    URL = '/api/stock-camion/del_camion_activo/'

    def test_lo_que_tiene_el_camion_con_saldo(self):
        StockCamion.objects.create(camion=self.camion, material=self.material_a,
                                   cantidad=5)
        StockCamion.objects.create(camion=self.camion, material=self.material_b,
                                   cantidad=0)
        self.auth(self.capataz)
        r = self.client.get(self.URL)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['camion'], 'ABC-123')
        self.assertEqual([i['matricula'] for i in r.data['items']], ['MAT-A'])
        self.assertEqual(float(r.data['items'][0]['cantidad']), 5)

    def test_sin_camion_lista_vacia(self):
        self.auth(self.encargado)
        r = self.client.get(self.URL)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data, {'camion': None, 'items': []})

    def test_el_de_otro_no_sin_permiso(self):
        otro = Usuario.objects.create(
            nombre='Capataz Dos', rol=self.rol_capataz, empresa=self.empresa,
            email='capataz2@tecsur.pe', clave='x')
        self.auth(otro)
        r = self.client.get(self.URL, {'usuario': self.capataz.pk})
        self.assertEqual(r.status_code, 403)


class ConfigurarEmergenciaAereaTest(TestCase):

    def test_arma_el_tipo_con_sus_tres_partidas(self):
        from ..management.commands.configurar_emergencia_aerea import (
            ACTIVIDAD, CATALOGO, MATERIALES_NUEVOS, TIPO)
        call_command('configurar_emergencia_aerea', stdout=StringIO())
        call_command('configurar_emergencia_aerea', stdout=StringIO())
        actividad = Actividad.objects.get(nombre=ACTIVIDAD)
        tipo = TipoTrabajo.objects.get(nombre=TIPO)
        self.assertTrue(
            actividad.tipos_trabajo.filter(tipo_trabajo=tipo).exists())
        self.assertEqual(
            set(tipo.partidas.values_list('mano_de_obra__partida', flat=True)),
            set(CATALOGO['mano_de_obra']))
        # El concéntrico, sus terminales y la pasta nacen a 1.00 y se
        # cuelgan del tipo; lo de la caja, si ya está en el catálogo.
        self.assertTrue(
            set(MATERIALES_NUEVOS) <= set(tipo.materiales.values_list(
                'material__matricula', flat=True)))
        self.assertEqual(
            Material.objects.get(matricula='5022075').precio, Decimal('1.00'))

    def test_no_pisa_el_precio_ni_la_descripcion_de_lo_que_ya_esta(self):
        from ..management.commands.configurar_emergencia_aerea import TIPO
        Material.objects.create(
            matricula='5022072', descripcion='CONCENTRICO 2X10', precio=3)
        caja = Material.objects.create(
            matricula='6933194', descripcion='CAJA', precio=50)
        call_command('configurar_emergencia_aerea', stdout=StringIO())
        m = Material.objects.get(matricula='5022072')
        self.assertEqual((m.descripcion, m.precio),
                         ('CONCENTRICO 2X10', Decimal('3')))
        tipo = TipoTrabajo.objects.get(nombre=TIPO)
        self.assertTrue(tipo.materiales.filter(material=caja).exists())


class ConfigurarEmergenciaOtrosTest(TestCase):

    def test_otros_en_las_dos_emergencias_sin_catalogo(self):
        from ..management.commands.configurar_emergencia_otros import (
            ACTIVIDADES, TIPO)
        call_command('configurar_emergencia_otros', stdout=StringIO())
        call_command('configurar_emergencia_otros', stdout=StringIO())
        tipo = TipoTrabajo.objects.get(nombre=TIPO)
        for nombre in ACTIVIDADES:
            actividad = Actividad.objects.get(nombre=nombre)
            self.assertEqual(
                actividad.tipos_trabajo.filter(tipo_trabajo=tipo).count(), 1)
        self.assertFalse(tipo.materiales.exists())
        self.assertFalse(tipo.partidas.exists())
