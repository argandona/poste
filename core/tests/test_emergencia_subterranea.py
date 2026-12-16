from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from core.models import Actividad, Material, TipoTrabajo
from core.management.commands.configurar_emergencia_subterranea import (
    ACTIVIDAD, CATALOGO, TIPO)


class ConfigurarEmergenciaSubterraneaTest(TestCase):
    def test_sin_los_empalmes_aereos(self):
        from ..management.commands.configurar_emergencia_subterranea import (
            EMPALMES)
        for m in ('5111215', '5111218', '5111221'):
            self.assertNotIn(m, EMPALMES)

    def test_lleva_la_cinta_y_los_empalmes_y_conectores_que_sirven(self):
        for matricula, descripcion in [
            ('5114702', 'CINTA SENALIZADORA AMARILLA P.CABLES SUBTERRANEOS'),
            ('5111262', 'EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR '
                        'AUTOFUNDENTE P.CABLE SECO 35-95 / 6-35MM2 B.T.'),
            ('5411070', 'CONECTOR DE DERIVACION DE COBRE ESTANADO TP.CUNA '
                        'P.CONDUCTOR DE COBRE 70 / 16MM2'),
            ('5112876', 'CONECTOR MECANICO EN DERIVACION DE ALEACION DE '
                        'ALUMINIO P.CABLES DE ALUMINIO 240-300/70-300MM2'),
        ]:
            Material.objects.get_or_create(
                matricula=matricula,
                defaults={'descripcion': descripcion, 'precio': 1})
        call_command('configurar_emergencia_subterranea', stdout=StringIO())
        tipo = TipoTrabajo.objects.get(nombre=TIPO)
        materiales = set(tipo.materiales.values_list('material__matricula',
                                                     flat=True))
        self.assertTrue({'5114702', '5111262', '5411070'} <= materiales)
        self.assertNotIn('5112876', materiales)
        # Los de la lista que faltaban se crean; los piercing no van.
        self.assertTrue(Material.objects.filter(matricula='5411032').exists())
        self.assertTrue({'5411032', '5111563', '5131920'} <= materiales)
        self.assertFalse({'5411514', '5411524', '5411528'} & materiales)

    def test_arma_el_tipo_con_sus_partidas_y_el_n2xy(self):
        call_command('configurar_emergencia_subterranea', stdout=StringIO())
        call_command('configurar_emergencia_subterranea', stdout=StringIO())
        actividad = Actividad.objects.get(nombre=ACTIVIDAD)
        tipo = TipoTrabajo.objects.get(nombre=TIPO)
        self.assertTrue(
            actividad.tipos_trabajo.filter(tipo_trabajo=tipo).exists())
        partidas = set(tipo.partidas.values_list('mano_de_obra__partida',
                                                 flat=True))
        self.assertEqual(partidas, set(CATALOGO['mano_de_obra']))
        self.assertTrue(
            set(CATALOGO['materiales']) <=
            set(tipo.materiales.values_list('material__matricula', flat=True)))
        self.assertEqual(
            str(Material.objects.get(matricula='5031177').precio), '51.54')
