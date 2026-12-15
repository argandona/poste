"""Las emergencias se asignan con la incidencia y la SST se completa después.

Pedido del 2026-12-14: la INC llega primero, la genera otra área; la SST se
genera después. La obra es una sola de principio a fin: lo que se guardó con
el código provisional pasa a la SST verdadera.
"""
from ..incidencias import (codigo_provisional, es_provisional,
                           normalizar_incidencia)
from ..models import (Actividad, LiquidacionSuministro, PlanoSST, Rol, SST,
                      SSTEncargado, TipoTrabajo, Usuario)
from .base import BaseAPITestCase


class IncidenciasTests(BaseAPITestCase):

    def setUp(self):
        super().setUp()
        rol_coordinador = Rol.objects.create(
            id_rol=Rol.COORDINADOR, descripcion="Coordinador")
        rol_encargado = Rol.objects.create(
            id_rol=Rol.ENCARGADO, descripcion="Encargado")
        self.coordinador = Usuario.objects.create(
            nombre="Coordinador Uno", rol=rol_coordinador,
            empresa=self.empresa, email="coordinador@tecsur.pe", clave="x")
        self.de_obra = Usuario.objects.create(
            nombre="Encargado de Obra", rol=rol_encargado,
            empresa=self.empresa, email="obra@encossa.com", clave="x")
        self.actividad = Actividad.objects.get(
            nombre="Conexiones subterraneas por emergencia")

    def asignar(self, **datos):
        self.auth(self.coordinador)
        cuerpo = {'numero_suministro': '1234567', 'usuario': self.de_obra.pk,
                  'actividad': self.actividad.pk, **datos}
        return self.client.post('/api/ssts/asignar_manual/', cuerpo,
                                format='json')

    def completar(self, quien, codigo, nuevo):
        self.auth(quien)
        return self.client.post('/api/ssts/completar_sst/',
                                {'sst_codigo': codigo, 'nuevo': nuevo},
                                format='json')

    def test_la_incidencia_se_lee_con_o_sin_rotulo(self):
        self.assertEqual(normalizar_incidencia('Inc:190172997'), '190172997')
        self.assertEqual(codigo_provisional('190172997'), 'INC190172997')
        self.assertTrue(es_provisional('INC190172997'))
        self.assertFalse(es_provisional('3917129'))

    def test_se_asigna_solo_con_la_incidencia(self):
        r = self.asignar(incidencia='Inc:190172997')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['sst'], 'INC190172997')
        sst = SST.objects.get(incidencia='190172997')
        self.assertEqual(sst.codigo, 'INC190172997')
        self.assertTrue(SSTEncargado.objects.filter(
            sst=sst, usuario=self.de_obra).exists())

    def test_con_las_dos_queda_la_sst_y_su_incidencia(self):
        r = self.asignar(incidencia='190172997', sst_codigo='3917129')
        self.assertEqual(r.status_code, 200, r.data)
        sst = SST.objects.get(codigo='3917129')
        self.assertEqual(sst.incidencia, '190172997')

    def test_sin_sst_ni_incidencia_no_se_asigna(self):
        r = self.asignar()
        self.assertEqual(r.status_code, 400)

    def test_el_encargado_completa_la_sst_y_se_lleva_todo(self):
        self.asignar(incidencia='190172997')
        PlanoSST.objects.create(empresa=self.empresa, sst_codigo='INC190172997',
                                usuario=self.de_obra, elementos=[])
        tipo = TipoTrabajo.objects.create(nombre='Tipo de prueba')
        liq = LiquidacionSuministro.objects.create(
            sst_externo='INC190172997', suministro_externo='1234567',
            usuario=self.de_obra, tipo_trabajo=tipo)

        r = self.completar(self.de_obra, 'INC190172997', '3917129')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['sst'], '3917129')
        self.assertTrue(PlanoSST.objects.filter(sst_codigo='3917129').exists())
        liq.refresh_from_db()
        self.assertEqual(liq.sst_externo, '3917129')
        self.assertEqual(SST.objects.get(incidencia='190172997').codigo,
                         '3917129')

    def test_asignar_otra_vez_con_la_sst_la_completa(self):
        self.asignar(incidencia='190172997')
        r = self.asignar(incidencia='190172997', sst_codigo='3917129')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(SST.objects.filter(incidencia='190172997').count(), 1)
        self.assertEqual(SST.objects.get(incidencia='190172997').codigo,
                         '3917129')

    def test_no_se_usa_una_sst_que_ya_existe(self):
        self.asignar(incidencia='190172997')
        SST.objects.create(empresa=self.empresa, codigo='3917129',
                           distrito='SURCO')
        r = self.completar(self.coordinador, 'INC190172997', '3917129')
        self.assertEqual(r.status_code, 400)
        self.assertIn('ya existe', str(r.data['detail']))

    def test_otro_encargado_no_la_completa(self):
        self.asignar(incidencia='190172997')
        otro = Usuario.objects.create(
            nombre="Otro Encargado", rol=self.de_obra.rol,
            empresa=self.empresa, email="otro@encossa.com", clave="x")
        r = self.completar(otro, 'INC190172997', '3917129')
        self.assertEqual(r.status_code, 403)

    def test_una_incidencia_es_una_sola_sst(self):
        self.asignar(incidencia='190172997', sst_codigo='3917129')
        r = self.asignar(incidencia='190172997', sst_codigo='3917130')
        self.assertEqual(r.status_code, 400)

    def test_el_reporte_lleva_la_inc_y_la_sst_en_blanco_si_falta(self):
        from ..cuaderno_obra import Liquidado
        from ..reporte_emergencia import datos_del_reporte
        sst = SST(codigo='INC190172997', incidencia='190172997',
                  distrito='SURCO')
        d = datos_del_reporte(sst, Liquidado())
        self.assertEqual((d['sst'], d['inc']), ('', '190172997'))
        sst.codigo = '3917129'
        d = datos_del_reporte(sst, Liquidado())
        self.assertEqual((d['sst'], d['inc']), ('3917129', '190172997'))
