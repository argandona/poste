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


    def test_el_tripode_sin_la_cuadrilla_de_inaccesible(self):
        from ..reporte_emergencia import sin_cuadrilla
        self.assertEqual(
            sin_cuadrilla('Instalación de tripode e instalación de escalera '
                          'embonable con cuadrilla de inaccesible'),
            'Instalación de tripode e instalación de escalera embonable')
        self.assertEqual(sin_cuadrilla('Empalme NYY'), 'Empalme NYY')

    # ── Cajas de texto del plano ────────────────────────────────────────────

    def caja(self, texto, y=0, x=0):
        return {'assetId': 'comentario', 'codigo': texto, 'x': x, 'y': y}

    def test_la_caja_de_texto_va_en_los_trabajos_realizados(self):
        d = self.reporte([self.caja('Se cambió el empalme   quemado'), VEREDA])
        self.assertEqual(d['trabajos'][0], 'Se cambió el empalme quemado')
        self.assertTrue(any('vereda' in t for t in d['trabajos']))

    def test_varias_cajas_de_arriba_abajo(self):
        d = self.reporte([self.caja('Segundo', y=300),
                          self.caja('Primero', y=10)])
        self.assertEqual(d['trabajos'][:2], ['Primero', 'Segundo'])

    def test_el_motivo_del_viaje_indebido_no_se_repite(self):
        d = self.reporte([indebido('Cliente ausente'),
                          self.caja('Cliente ausente')])
        self.assertEqual(d['trabajos'], ['Viaje indebido: Cliente ausente'])

    def test_otra_caja_en_el_viaje_indebido_si_va(self):
        d = self.reporte([indebido('Cliente ausente'),
                          self.caja('Cliente ausente'),
                          self.caja('Se dejó aviso')])
        self.assertEqual(d['trabajos'], ['Viaje indebido: Cliente ausente',
                                         'Se dejó aviso'])

    def test_la_caja_vacia_no_suma_renglon(self):
        d = self.reporte([self.caja('   ')])
        self.assertEqual(d['trabajos'], [])

    def test_un_texto_largo_se_parte_y_numera_una_vez(self):
        from ..reporte_emergencia import _renglones_de_trabajo
        renglones = _renglones_de_trabajo(['palabra ' * 80, 'corto & <b>'])
        self.assertGreater(len(renglones), 2)
        self.assertEqual(renglones[0][0], 1)
        self.assertEqual(renglones[1][0], '')
        self.assertEqual(renglones[-1], (2, 'corto &amp; &lt;b&gt;'))

    def test_el_pdf_sale_con_un_comentario_largo(self):
        from ..reporte_emergencia import generar_pdf_emergencia
        d = self.reporte([self.caja('Se cambió el empalme. ' * 25)])
        self.assertTrue(generar_pdf_emergencia(d).startswith(b'%PDF'))


class CuadernoDeEmergenciaTests(SimpleTestCase):
    """Lo que va al comienzo del cuaderno de obra de una emergencia."""

    def lineas(self, plano, postes=(), incidencia='INC123456789'):
        from ..reporte_emergencia import lineas_de_emergencia
        sst = SST(codigo='3917129', incidencia=incidencia)
        return lineas_de_emergencia(Liquidado(
            elementos_plano=list(plano), postes=list(postes)), sst)

    def test_inc_poste_suministro_y_las_cuatro_horas(self):
        plano = [
            {'tipo': 'atencion', 'ejecutado': True, 'horas': {
                'asignacion': '08:00', 'llegada': '08:30', 'inicio': '08:40',
                'servicio': '09:10', 'termino': '09:20', 'retirada': '09:30'}},
            {'assetId': 'poste_existente', 'codigo': 'P-123'},
            {'assetId': 'suministro', 'codigo': '456789'},
        ]
        lineas = self.lineas(plano)
        self.assertEqual(lineas[1:5], [
            'INC: INC123456789',
            'Poste: P-123',
            'Suministro: 456789',
            'H. asignación: 08:00 · H. inicio: 08:40 · '
            'Puesta en servicio: 09:10 · H. retirada: 09:30',
        ])

    def test_sin_poste_ni_suministro_ni_horas_no_van(self):
        lineas = self.lineas([], incidencia='')
        self.assertEqual(len(lineas), 1)  # solo la frase

    def test_sin_cuadro_sum_va_el_suministro_de_la_sst(self):
        lineas = self.lineas([], postes=['P-7788'], incidencia='')
        self.assertEqual(lineas[1], 'Suministro: P-7788')

    def test_solo_las_horas_que_hay(self):
        plano = [{'tipo': 'atencion', 'ejecutado': True,
                  'horas': {'asignacion': '07:15', 'retirada': '10:00'}}]
        lineas = self.lineas(plano, incidencia='')
        self.assertEqual(lineas[1], 'H. asignación: 07:15 · H. retirada: 10:00')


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

    def test_arma_el_tipo_con_sus_partidas(self):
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
        # El cambio de subida AP o SP (2026-12-28): va en el tipo principal.
        self.assertEqual(
            tipo.partidas.get(mano_de_obra__partida='*070900')
            .mano_de_obra.precio, Decimal('834.40'))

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


class ConectoresEnAereaTest(TestCase):

    def test_la_aerea_sin_los_conectores_de_la_subterranea(self):
        from ..management.commands.configurar_emergencia_aerea import (
            CATALOGO, MATERIAL_DE_CAJA)
        from ..management.commands.configurar_emergencia_subterranea import (
            CONECTORES, EMPALMES)
        for m in CONECTORES:
            if m not in MATERIAL_DE_CAJA:
                self.assertNotIn(m, CATALOGO['materiales'])
        for m in ('5111215', '5111218', '5111221'):
            self.assertIn(m, CATALOGO['materiales'])
            self.assertNotIn(m, EMPALMES)


class ConfigurarEmergenciaOtrosTest(TestCase):

    def test_otros_en_las_dos_emergencias_con_la_070900(self):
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
        # Su única partida, la *070900, a mano.
        self.assertEqual(
            list(tipo.partidas.values_list('mano_de_obra__partida', flat=True)),
            ['*070900'])
        from ..models import ManoDeObra
        reposicion = ManoDeObra.objects.get(partida='*070900')
        self.assertEqual(reposicion.precio, Decimal('834.40'))
        self.assertEqual(reposicion.descripcion,
                         'Reposición de cable de comunicación SE Aérea')


class ConfigurarEmergenciaSimpleTest(TestCase):
    """Revisar la caja o cambiar un ITM: por horas (2026-12-28)."""

    def test_crea_la_actividad_de_encargado_con_la_076100(self):
        from ..management.commands.configurar_emergencia_simple import (
            ACTIVIDAD, TIPO)
        from ..reporte_emergencia import es_emergencia
        call_command('configurar_emergencia_simple', stdout=StringIO())
        call_command('configurar_emergencia_simple', stdout=StringIO())
        actividad = Actividad.objects.get(nombre=ACTIVIDAD)
        self.assertTrue(actividad.de_encargado)
        self.assertTrue(es_emergencia(SST(codigo='1', actividad=actividad)))
        tipo = TipoTrabajo.objects.get(nombre=TIPO)
        self.assertEqual(
            actividad.tipos_trabajo.filter(tipo_trabajo=tipo).count(), 1)
        self.assertFalse(tipo.materiales.exists())
        self.assertEqual(
            list(tipo.partidas.values_list('mano_de_obra__partida', flat=True)),
            ['*076100'])
