"""Arma el tipo de trabajo de "Conexiones aereas por emergencia".

Lo pidió el usuario el 2026-12-16, por ahora solo para cuando no se ejecutó
el trabajo: viaje indebido (la *076100 de la asignación a la retirada, sin
material) o derivado a una cuadrilla mayor (la *076100 de la llegada a la
retirada y el material que se usó, elegido del camión). Las horas salen del
plano, con las reglas de la app.

La *070802 (acometida aérea) y la *076400 (trípode y escalera) van en el
tipo para escribirlas a mano si se ejecutó, hasta que se arme esa parte. No
lleva material de catálogo todavía.

Las partidas las crea la migración 0045 con sus precios; aquí solo se
cuelgan del tipo. Es idempotente: lo corre el despliegue.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import Actividad, ActividadTipoTrabajo, TipoTrabajo

from .configurar_cabria import Command as ConfigurarCabria

ACTIVIDAD = "Conexiones aereas por emergencia"
TIPO = "Conexiones aereas emergencia"

CATALOGO = {
    "materiales": {},
    "mano_de_obra": {codigo: 0 for codigo in [
        "*070802",  # acometida aérea, a mano si se ejecutó
        "*076400",  # trípode y escalera, a mano si se ejecutó
        "*076100",  # no se ejecutó: horas del reporte
    ]},
}


class Command(BaseCommand):
    help = f"Arma «{TIPO}» en la actividad {ACTIVIDAD}."

    @transaction.atomic
    def handle(self, *args, **options):
        actividad = Actividad.objects.filter(nombre=ACTIVIDAD).first()
        if actividad is None:
            self.stdout.write(f"{ACTIVIDAD}: no existe; se omite.")
            return
        tipo, creado = TipoTrabajo.objects.get_or_create(nombre=TIPO)
        if creado:
            self.stdout.write(f"  Tipo de trabajo creado: «{TIPO}».")
        ConfigurarCabria(stdout=self.stdout, stderr=self.stderr)._catalogo(
            tipo, CATALOGO)
        _, vinculado = ActividadTipoTrabajo.objects.get_or_create(
            actividad=actividad, tipo_trabajo=tipo)
        if vinculado:
            self.stdout.write(f"  + {TIPO}")
