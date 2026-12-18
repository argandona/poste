"""
Reporte de emergencia (PDF con el logo de Encossa) y reporte de veredas
(Excel con la SST, la fecha y las medidas de cada paño). Pedidos del
2026-12-12.
"""
import io
from datetime import date, time
from decimal import Decimal

from django.test import SimpleTestCase
from openpyxl import load_workbook

from ..cuaderno_obra import Item, Liquidado
from ..models import (
    Actividad, ConsumoMaterialSuministro, CuadernoObra, LiquidacionPartida,
    LiquidacionSuministro, ManoDeObra, Material, PlanoSST, Rol, SST,
    SSTSuministro, Suministro, TipoTrabajo, Usuario,
)
from ..reporte_emergencia import datos_del_reporte, unidad_del_material
from ..reporte_veredas import panos_de_la_sst
from .base import BaseAPITestCase


class UnidadDelMaterialTests(SimpleTestCase):

    def test_el_cable_va_por_metro(self):
        self.assertEqual(unidad_del_material(
            'CABLE DE ENERGIA BIPOLAR TIPO N2XY 2 - 1 X 6MM2 0,6 / 1KV'), 'M')

    def test_la_cinta_por_rollo(self):
        self.assertEqual(unidad_del_material('CINTA AISLANTE 3/4"'), 'RO')

    def test_lo_demas_por_unidad(self):
        self.assertEqual(unidad_del_material('CONECTOR BIMETALICO'), 'UN')


class PanosDeLaSstTests(SimpleTestCase):

    def test_del_plano_con_su_espesor(self):
        panos = panos_de_la_sst(
            [{'tipo': 'vereda', 'largo': 1, 'ancho': 1.2, 'espesor': 10},
             {'tipo': 'vereda', 'largo': 2, 'ancho': 1, 'pano': 'asfalto'},
             {'tipo': 'cable', 'metros': 4}], [])
        self.assertEqual(panos, [('Vereda', 10.0, 1.0, 1.2, 0.0),
                                 ('Asfalto', None, 2.0, 1.0, 0.0)])

    def test_el_pano_de_emergencia_descuenta_lo_que_tiene_dentro(self):
        panos = panos_de_la_sst(
            [{'tipo': 'vereda', 'largo': 2, 'ancho': 1.5, 'espesor': 0,
              'descuentos': {'poste_concreto': 2, 'tapa_agua': 1}}], [])
        self.assertEqual(panos, [('Vereda', None, 2.0, 1.5, 0.18)])

    def test_sin_medidas_no_se_reporta(self):
        self.assertEqual(panos_de_la_sst(
            [{'tipo': 'vereda', 'largo': 0, 'ancho': 1}], []), [])

    def test_los_medidos_al_liquidar(self):
        liq = LiquidacionSuministro(medidas={'panos': {
            'vereda_20': [[1.5, 1]], 'grass': [[2, 2]]}})
        self.assertEqual(panos_de_la_sst([], [liq]),
                         [('Vereda', 20, 1.5, 1.0, 0.0),
                          ('Grass', None, 2.0, 2.0, 0.0)])


class DatosDelReporteTests(SimpleTestCase):

    def test_el_pano_resta_lo_que_tiene_dentro(self):
        sst = SST(codigo='3917129', distrito='SURCO')
        d = datos_del_reporte(sst, Liquidado(
            elementos_plano=[{'tipo': 'vereda', 'largo': 2, 'ancho': 1.5,
                              'espesor': 0,
                              'descuentos': {'poste_concreto': 2,
                                             'tapa_agua': 1}}],
            actividad='Conexiones subterraneas por emergencia'))
        self.assertIn('Se reparó vereda: 2 x 1.5 - 0.18 = 2.82 m²',
                      d['trabajos'])

    def test_llena_trabajos_materiales_y_cables(self):
        sst = SST(codigo='3917129', distrito='SURCO',
                  fecha_ejecucion=date(2026, 12, 10), hora_ejecucion=time(8, 5))
        d = datos_del_reporte(sst, Liquidado(
            materiales=[Item('5031165', 'CABLE DE ENERGIA BIPOLAR TIPO N2XY 2 - 1 X 6MM2',
                             Decimal('4'))],
            partidas=[Item('*070804', 'Reparación de Acometidas Subterraneas',
                           Decimal('1')),
                      Item('*076400', 'Instalación de tripode', Decimal('1'))],
            elementos_plano=[{'tipo': 'vereda', 'largo': 1, 'ancho': 1.2,
                              'espesor': 10}],
            postes=['1234567'], capataz='Encargado Uno',
            actividad='Conexiones subterraneas por emergencia'),
            numero_reporte='000007', ipc='15', unidad='ABC-123')
        self.assertEqual(d['fecha'], '10/12/2026')
        self.assertEqual(d['h_inicio'], '08:05')
        self.assertEqual(d['suministro'], '1234567')
        # La acometida subterránea ya no va como renglón (2026-12-18).
        self.assertNotIn('Reparación de Acometidas Subterraneas (1)', d['trabajos'])
        self.assertIn('Se reparó vereda de 10 cm: 1 x 1.2 = 1.2 m²', d['trabajos'])
        self.assertEqual(d['materiales'][0]['unidad'], 'M')
        self.assertEqual([c['matricula'] for c in d['cables']], ['5031165'])
        self.assertEqual(d['tripode'], 'SI')


class DescargasTests(BaseAPITestCase):

    def setUp(self):
        super().setUp()
        self.emergencia = Actividad.objects.get(
            nombre='Conexiones subterraneas por emergencia')
        self.sst = SST.objects.create(
            sst='3917', codigo='3917129', empresa=self.empresa, distrito='SURCO',
            actividad=self.emergencia, fecha_ejecucion=date(2026, 12, 10),
            hora_ejecucion=time(9, 30))
        self.punto = Suministro.objects.create(numero_suministro='1234567')
        SSTSuministro.objects.create(sst=self.sst, suministro=self.punto)
        self.cable = Material.objects.create(
            matricula='5031165',
            descripcion='CABLE DE ENERGIA BIPOLAR TIPO N2XY 2 - 1 X 6MM2', precio='5')
        PlanoSST.objects.create(
            empresa=self.empresa, sst_codigo='3917129', usuario=self.capataz,
            elementos=[{'tipo': 'vereda', 'largo': 1, 'ancho': 1.2, 'espesor': 10}])

    def liquidar(self, sst=None, punto=None, usuario=None):
        sst, punto = sst or self.sst, punto or self.punto
        liq = LiquidacionSuministro.objects.create(
            suministro=punto, sst_externo=sst.codigo, usuario=usuario or self.capataz,
            tipo_trabajo=TipoTrabajo.objects.get_or_create(nombre='Acometida')[0])
        LiquidacionPartida.objects.create(
            liquidacion=liq, mano_de_obra=ManoDeObra.objects.get(partida='*070804'),
            cantidad=1)
        ConsumoMaterialSuministro.objects.create(
            liquidacion=liq, suministro=punto, material=self.cable,
            usuario=usuario or self.capataz, cantidad=4)
        return liq

    # ── Reporte de emergencia ───────────────────────────────────────────────

    def test_reporte_de_emergencia_en_pdf_con_el_numero_del_cuaderno(self):
        self.liquidar()
        self.auth(self.capataz)
        r = self.client.get('/api/liquidaciones/reporte_emergencia/',
                            {'sst': '3917129'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b'%PDF'))
        self.assertIn('reporte_emergencia_3917129.pdf', r['Content-Disposition'])
        # Comparte número con el cuaderno de obra de la misma SST.
        self.client.get('/api/liquidaciones/cuaderno_obra/', {'sst': '3917129'})
        self.assertEqual(CuadernoObra.objects.filter(sst_codigo='3917129').count(), 1)

    @staticmethod
    def png(ancho=400, alto=200):
        from PIL import Image as Imagen
        salida = io.BytesIO()
        Imagen.new('RGB', (ancho, alto), 'white').save(salida, 'PNG')
        return salida.getvalue()

    @staticmethod
    def imagenes(pdf):
        return pdf.count(b'/Subtype /Image')

    def test_el_plano_que_manda_la_app_va_en_el_croquis(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.liquidar()
        self.auth(self.capataz)
        sin = self.client.get('/api/liquidaciones/reporte_emergencia/',
                              {'sst': '3917129'})
        con = self.client.post(
            '/api/liquidaciones/reporte_emergencia/?sst=3917129',
            {'plano': SimpleUploadedFile('plano.png', self.png(),
                                         content_type='image/png')},
            format='multipart')
        self.assertEqual(con.status_code, 200)
        self.assertTrue(con.content.startswith(b'%PDF'))
        # Una imagen más que sin plano (la otra es el logo).
        self.assertEqual(self.imagenes(con.content),
                         self.imagenes(sin.content) + 1)

    def test_si_no_llega_una_imagen_el_croquis_sale_en_blanco(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.liquidar()
        self.auth(self.capataz)
        sin = self.client.get('/api/liquidaciones/reporte_emergencia/',
                              {'sst': '3917129'})
        r = self.client.post(
            '/api/liquidaciones/reporte_emergencia/?sst=3917129',
            {'plano': SimpleUploadedFile('plano.png', b'no soy un png')},
            format='multipart')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.imagenes(r.content), self.imagenes(sin.content))

    def test_una_sst_que_no_es_de_emergencia_no_lleva_reporte(self):
        self.sst.actividad = Actividad.objects.create(nombre='Cambio de poste')
        self.sst.save()
        self.liquidar()
        self.auth(self.capataz)
        r = self.client.get('/api/liquidaciones/reporte_emergencia/',
                            {'sst': '3917129'})
        self.assertEqual(r.status_code, 400)
        self.assertIsInstance(r.data['detail'], str)

    def test_el_cuaderno_de_la_emergencia_es_el_de_cambio_de_poste(self):
        self.liquidar()
        self.auth(self.capataz)
        r = self.client.get('/api/liquidaciones/cuaderno_obra/', {'sst': '3917129'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b'%PDF'))

    # ── Reporte de veredas ──────────────────────────────────────────────────

    def veredas(self, usuario, **params):
        self.auth(usuario)
        r = self.client.get('/api/liquidaciones/reporte_veredas/', params)
        self.assertEqual(r.status_code, 200, getattr(r, 'data', None))
        ws = load_workbook(io.BytesIO(r.content)).active
        return [[c.value for c in fila] for fila in ws.iter_rows(min_row=5)
                if fila[0].value]

    def test_reporte_de_veredas_con_sst_fecha_y_medidas(self):
        self.liquidar()
        filas = self.veredas(self.capataz, desde='2026-12-01', hasta='2026-12-31')
        self.assertEqual(len(filas), 1)
        (sst, fecha, actividad, distrito, ejecuto, pano, espesor, largo, ancho,
         descuento, area) = filas[0]
        self.assertEqual(sst, '3917129')
        self.assertEqual(fecha.date(), date(2026, 12, 10))
        self.assertEqual((pano, espesor, largo, ancho), ('Vereda', 10, 1, 1.2))
        self.assertEqual(descuento, 0)
        self.assertEqual(area, '=MAX(H5*I5-J5,0)')
        self.assertEqual(ejecuto, 'Capataz Uno')

    def test_fuera_de_las_fechas_no_sale(self):
        self.liquidar()
        self.assertEqual(
            self.veredas(self.capataz, desde='2026-11-01', hasta='2026-11-30'), [])

    def test_quien_liquida_ve_solo_sus_sst_y_el_coordinador_todas(self):
        self.liquidar()
        otro = Usuario.objects.create(
            nombre='Capataz Dos', rol=self.rol_capataz, empresa=self.empresa,
            email='dos@tecsur.pe', clave='x')
        self.assertEqual(
            self.veredas(otro, desde='2026-12-01', hasta='2026-12-31'), [])
        coordinador = Usuario.objects.create(
            nombre='Coordinador', empresa=self.empresa, email='coord@tecsur.pe',
            clave='x', rol=Rol.objects.create(id_rol=Rol.COORDINADOR,
                                              descripcion='Coordinador'))
        self.assertEqual(
            len(self.veredas(coordinador, desde='2026-12-01', hasta='2026-12-31')), 1)

    def test_fecha_mal_escrita(self):
        self.auth(self.capataz)
        r = self.client.get('/api/liquidaciones/reporte_veredas/', {'desde': 'ayer'})
        self.assertEqual(r.status_code, 400)
        self.assertIsInstance(r.data['detail'], str)


class FormatoDelReporteTests(SimpleTestCase):

    def test_el_logo_es_solo_encossa_como_los_demas_formatos(self):
        from ..reporte_emergencia import LOGO
        self.assertEqual(LOGO.name, 'logo_encossa_sin_leyenda.png')
        self.assertTrue(LOGO.exists())

    def test_los_renglones_son_los_usados_y_uno_libre(self):
        """Antes eran 13 fijos y el croquis quedaba chico."""
        from ..reporte_emergencia import RENGLONES_MINIMOS, _renglones
        self.assertEqual(_renglones(0), RENGLONES_MINIMOS)
        self.assertEqual(_renglones(1), RENGLONES_MINIMOS)
        self.assertEqual(_renglones(5), 6)

    def test_con_muchos_materiales_y_cables_sale_en_una_hoja(self):
        import re
        from datetime import date
        from decimal import Decimal as D

        from ..cuaderno_obra import Item, Liquidado
        from ..models import SST
        from ..reporte_emergencia import datos_del_reporte, generar_pdf_emergencia
        empalme = Item('5111215', 'EMPALME DERECHO DERIVACION UNIPOLAR '
                       'AUTOFUNDENTE P.CABLE SECO 6-120 / 1,5-120MM2 EN RED '
                       'AEREA B.T.', D(2))
        cable = Item('5031178', 'CABLE DE ENERGIA TRIPOLAR TIPO N2XY 3 - 1 X '
                     '70MM2 0,6 / 1KV', D(4))
        d = datos_del_reporte(
            SST(codigo='3917129', distrito='SURCO',
                fecha_ejecucion=date(2026, 12, 17)),
            Liquidado(materiales=[empalme] * 6 + [cable] * 5, actividad='x'))
        pdf = generar_pdf_emergencia(d)
        self.assertEqual(len(re.findall(rb'/Type /Page[^s]', pdf)), 1)
