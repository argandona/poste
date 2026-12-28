"""Crea la actividad "Atencion simple por emergencia" y su tipo de trabajo.

La pidió el usuario el 2026-12-28: a veces solo se revisa la caja del
suministro, se cambia un ITM o algo así. Se cobra por horas: la *076100 de la
llegada a la retirada, que la app calcula con las horas del plano. No tiene
catálogo de material: se busca en el camión, como en las otras emergencias.

Es de encargado, como las conexiones por emergencia. La *076100 la crea la
migración 0045. Es idempotente: lo corre el despliegue.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import Actividad, ActividadTipoTrabajo, TipoTrabajo

from .configurar_cabria import Command as ConfigurarCabria

ACTIVIDAD = "Atencion simple por emergencia"
TIPO = "Atencion simple emergencia"
CATALOGO = {"materiales": {}, "mano_de_obra": {"*076100": 0}}


class Command(BaseCommand):
    help = f"Arma la actividad «{ACTIVIDAD}» y su tipo «{TIPO}»."

    @transaction.atomic
    def handle(self, *args, **options):
        actividad, nueva = Actividad.objects.get_or_create(
            nombre=ACTIVIDAD, defaults={"de_encargado": True})
        if nueva:
            self.stdout.write(f"Actividad creada: «{ACTIVIDAD}».")
        elif not actividad.de_encargado:
            actividad.de_encargado = True
            actividad.save(update_fields=["de_encargado"])
        tipo, _ = TipoTrabajo.objects.get_or_create(nombre=TIPO)
        ConfigurarCabria(stdout=self.stdout, stderr=self.stderr)._catalogo(
            tipo, CATALOGO)
        ActividadTipoTrabajo.objects.get_or_create(
            actividad=actividad, tipo_trabajo=tipo)
