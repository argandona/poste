from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from core.models import Actividad, Material, TipoTrabajo
from core.management.commands.configurar_emergencia_subterranea import (
    ACTIVIDAD, CATALOGO, TIPO)


class ConfigurarEmergenciaSubterraneaTest(TestCase):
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
        self.assertEqual(
            set(tipo.materiales.values_list('material__matricula', flat=True)),
            set(CATALOGO['materiales']))
        self.assertEqual(
            str(Material.objects.get(matricula='5031177').precio), '51.54')
