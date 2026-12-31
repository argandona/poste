"""Los conectores de cuña salen con sus colores en los documentos (pedido del
usuario, 2026-12-31), sin tocar la descripción del catálogo."""
import io
from datetime import date
from decimal import Decimal as D
from unittest import mock

from django.test import SimpleTestCase
from openpyxl import load_workbook
from reportlab.platypus import Paragraph

from ..colores_conectores import COLORES, TINTAS, colores_de, para_pdf
from ..cuaderno_obra import Item, Liquidado
from ..excel_liquidacion import generar_excel_liquidacion
from ..models import (SST, DetalleInventario, DetallePedido, Inventario,
                      Material, Pedido, StockCamion)
from ..reporte_emergencia import datos_del_reporte, generar_pdf_emergencia
from .base import BaseAPITestCase


def por_colores(celda):
    """{color: tinta} de lo escrito con color en una celda."""
    return {str(p.text): p.font.color.rgb[-6:] for p in celda.value
            if not isinstance(p, str) and p.font.color}


class DocumentosTests(SimpleTestCase):

    def test_la_tabla(self):
        self.assertEqual(len(COLORES), 16)
        self.assertEqual({c for par in COLORES.values() for c in par}, set(TINTAS))
        self.assertEqual(colores_de('5411070'), ('Blanco', 'Blanco'))

    def test_para_pdf_escapa_y_deja_igual_lo_demas(self):
        self.assertEqual(para_pdf('5114702', 'CINTA <A&B>'), 'CINTA &lt;A&amp;B&gt;')
        self.assertEqual(Paragraph(para_pdf('5411062', 'CONECTOR')).getPlainText(),
                         'CONECTOR Blanco-Rojo')

    def test_el_excel_en_la_fila_de_la_plantilla_y_en_la_agregada(self):
        contenido = generar_excel_liquidacion(
            {'sst': 'SST-1'},
            [Item('5411056', 'CONECTOR', D(3), D(1)),
             Item('5411068', 'CONECTOR 70/10', D(2), D(1))], [])
        ws = load_workbook(io.BytesIO(contenido), rich_text=True)['MATERIAL']
        fila = {str(ws.cell(r, 1).value): ws.cell(r, 3) for r in range(14, 171)}
        self.assertEqual(str(fila['5411056'].value),
                         'CONEC.CUÑA.TP.UDC.REF.CU.10/6-10MM2   16/1.5-4MM2  Azul-Azul')
        self.assertEqual(por_colores(fila['5411056']), {'Azul': TINTAS['Azul']})
        self.assertEqual(str(fila['5411068'].value), 'CONECTOR 70/10  Marrón-Marrón')

    def test_el_reporte_de_emergencia(self):
        d = datos_del_reporte(
            SST(codigo='3917129', distrito='SURCO', fecha_ejecucion=date(2026, 12, 31)),
            Liquidado(materiales=[Item('5411078', 'CONECTOR 70/1,5', D(3))],
                      actividad='x'))
        with mock.patch('core.reporte_emergencia.para_pdf', wraps=para_pdf) as usado:
            pdf = generar_pdf_emergencia(d)
        usado.assert_called_with('5411078', 'CONECTOR 70/1,5')
        self.assertTrue(pdf.startswith(b'%PDF'))


class ConCamionTests(BaseAPITestCase):

    def setUp(self):
        super().setUp()
        self.conector = Material.objects.create(
            matricula='5411060', descripcion='CONECTOR 70/35', precio=1)
        StockCamion.objects.create(camion=self.camion, material=self.conector,
                                   cantidad=5)
        self.auth(self.encargado)

    def test_la_matriz_del_saldo(self):
        r = self.client.get('/api/stock-camion/matriz/', {'camion': self.camion.pk})
        self.assertEqual(r.status_code, 200)
        celda = load_workbook(io.BytesIO(r.content), rich_text=True).worksheets[0]['B7']
        self.assertEqual(str(celda.value), 'CONECTOR 70/35  Blanco-Azul')
        self.assertEqual(por_colores(celda)['Azul'], TINTAS['Azul'])

    def test_la_hoja_de_movimientos(self):
        pedido = Pedido.objects.create(
            camion=self.camion, usuario=self.capataz, estado='aprobado',
            fecha_aprobacion=date.today())
        DetallePedido.objects.create(pedido=pedido, material=self.conector,
                                     cantidad_solicitada=5, cantidad_aprobada=5)
        r = self.client.get('/api/stock-camion/matriz/', {'camion': self.camion.pk})
        celda = load_workbook(io.BytesIO(r.content),
                              rich_text=True)['Movimientos']['F2']
        self.assertEqual(str(celda.value), 'CONECTOR 70/35  Blanco-Azul')

    def test_el_acta_de_inventario(self):
        inv = Inventario.objects.create(camion=self.camion, usuario=self.encargado,
                                        mes=12, anio=2026, estado='cerrado')
        DetalleInventario.objects.create(
            inventario=inv, material=self.conector, cantidad_teorica=5,
            cantidad_fisica=5, diferencia=0)
        with mock.patch('core.pdf_inventario.para_pdf', wraps=para_pdf) as usado:
            r = self.client.get(f'/api/inventarios/{inv.pk}/descargar_pdf/')
        self.assertEqual(r.status_code, 200)
        usado.assert_called_with('5411060', 'CONECTOR 70/35')
        self.conector.refresh_from_db()
        self.assertEqual(self.conector.descripcion, 'CONECTOR 70/35')
