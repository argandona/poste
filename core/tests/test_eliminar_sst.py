"""Eliminar una SST entera (pedido del usuario, 2026-12-17): una emergencia
mal cargada se va con su INC, sus puntos, lo liquidado y el plano; el
material vuelve al camión y queda el acta."""
from datetime import date

from ..models import (
    Actividad, ConsumoMaterialSuministro, CorreccionLiquidacion,
    CuadernoObra, LiquidacionPartida, LiquidacionSuministro, ManoDeObra,
    PlanoSST, Rol, SST, SSTEncargado, SSTSuministro, StockCamion, Suministro,
    TipoTrabajo, Usuario,
)
from .base import BaseAPITestCase


class EliminarSSTTests(BaseAPITestCase):

    def setUp(self):
        super().setUp()
        Rol.objects.get_or_create(
            id_rol=Rol.COORDINADOR, defaults={"descripcion": "Coordinador"})
        self.coordinador = Usuario.objects.create(
            nombre="Coordinador Uno", rol_id=Rol.COORDINADOR,
            empresa=self.empresa, email="coord@tecsur.pe", clave="x")
        actividad, _ = Actividad.objects.get_or_create(
            nombre="Conexiones aereas por emergencia")
        self.sst = SST.objects.create(
            sst="", codigo="INC123456789",
            incidencia="123456789", empresa=self.empresa, distrito="SURCO",
            actividad=actividad, fecha_ejecucion=date.today())
        self.poste = Suministro.objects.create(numero_suministro="P-1")
        SSTSuministro.objects.create(sst=self.sst, suministro=self.poste,
                                     asignado_a=self.capataz)
        SSTEncargado.objects.create(sst=self.sst, usuario=self.capataz)
        PlanoSST.objects.create(empresa=self.empresa,
                                sst_codigo=self.sst.codigo, elementos=[],
                                usuario=self.capataz)
        CuadernoObra.objects.create(empresa=self.empresa,
                                    sst_codigo=self.sst.codigo, numero=7)
        tipo, _ = TipoTrabajo.objects.get_or_create(
            nombre="Conexiones aereas emergencia")
        partida, _ = ManoDeObra.objects.get_or_create(
            partida="*070802",
            defaults={"descripcion": "Acometida", "precio": "10"})
        self.liq = LiquidacionSuministro.objects.create(
            suministro=self.poste, sst_externo=self.sst.codigo,
            usuario=self.capataz, tipo_trabajo=tipo)
        LiquidacionPartida.objects.create(
            liquidacion=self.liq, mano_de_obra=partida, cantidad=1)

    def eliminar(self, como=None):
        self.auth(como or self.coordinador)
        return self.client.post("/api/ssts/eliminar/",
                                {"id_sst": self.sst.pk}, format="json")

    def test_se_va_entera_con_su_inc_y_su_plano(self):
        r = self.eliminar()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["liquidaciones_borradas"], 1)
        self.assertFalse(SST.objects.filter(pk=self.sst.pk).exists())
        self.assertFalse(SSTSuministro.objects.exists())
        self.assertFalse(SSTEncargado.objects.exists())
        self.assertFalse(LiquidacionSuministro.objects.exists())
        self.assertFalse(PlanoSST.objects.exists())
        self.assertFalse(CuadernoObra.objects.exists())
        self.assertFalse(Suministro.objects.filter(pk=self.poste.pk).exists())

    def test_queda_el_acta(self):
        self.eliminar()
        acta = CorreccionLiquidacion.objects.get()
        self.assertIn("Se eliminó la SST INC123456789", acta.cambios)

    def test_el_material_vuelve_al_camion(self):
        stock = StockCamion.objects.create(
            camion=self.camion, material=self.material_a, cantidad=10)
        ConsumoMaterialSuministro.objects.create(
            liquidacion=self.liq, suministro=self.poste,
            material=self.material_a, usuario=self.capataz, cantidad=4)
        self.eliminar()
        stock.refresh_from_db()
        self.assertEqual(str(stock.cantidad), "14.00")

    def test_la_misma_inc_se_puede_volver_a_cargar(self):
        self.eliminar()
        self.assertFalse(SST.objects.filter(incidencia="123456789").exists())

    def test_tambien_por_codigo(self):
        self.auth(self.coordinador)
        r = self.client.post("/api/ssts/eliminar/",
                             {"sst_codigo": "INC123456789"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertFalse(SST.objects.filter(pk=self.sst.pk).exists())

    def test_una_que_no_existe(self):
        self.auth(self.coordinador)
        r = self.client.post("/api/ssts/eliminar/",
                             {"sst_codigo": "NOEXISTE"}, format="json")
        self.assertEqual(r.status_code, 404)

    def test_el_capataz_no_puede(self):
        r = self.eliminar(como=self.capataz)
        self.assertEqual(r.status_code, 403)
        self.assertTrue(SST.objects.filter(pk=self.sst.pk).exists())

    def test_con_ipc_no_se_borra(self):
        from unittest import mock
        with mock.patch("core.models.IPCSST.objects") as ipc:
            ipc.filter.return_value.exists.return_value = True
            r = self.eliminar()
        self.assertEqual(r.status_code, 400)
        self.assertIn("IPC", r.data["detail"])
        self.assertTrue(SST.objects.filter(pk=self.sst.pk).exists())
