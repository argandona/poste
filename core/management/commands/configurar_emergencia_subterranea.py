"""Arma el tipo de trabajo de "Conexiones subterraneas por emergencia".

Lo pidió el usuario el 2026-12-14. Todo sale del plano, con las reglas de la
app: la acometida (una *070804 cada una, y sus metros de N2XY como material),
los paños de vereda, piso especial, asfalto y concreto (*073803, *073800,
*073801, *073802, descontado lo que tengan dentro), el martillo y el grupo
electrógeno por horas (*010010, *010011) y, si no se ejecutó el trabajo,
solo el tiempo en el sitio (*076100).

Las partidas las crea la migración 0045 con sus precios; aquí solo se
cuelgan del tipo. El N2XY que falte en el catálogo nace con su costo IND;
el que ya está se deja como está. Es idempotente: lo corre el despliegue.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import (Actividad, ActividadTipoTrabajo, Material,
                         TipoTrabajo)

from .configurar_cabria import Command as ConfigurarCabria

ACTIVIDAD = "Conexiones subterraneas por emergencia"
TIPO = "Conexiones subterraneas emergencia"

# El N2XY de las acometidas, con el costo IND de la lista que pasó el
# usuario el 2026-12-14. El precio solo se usa para crear el que falte: el
# que ya está en el catálogo se deja como está.
MATERIALES = {
    "5031165": ("CABLE DE ENERGIA BIPOLAR TIPO N2XY 2 - 1 X 6MM2 0,6 / 1KV",
                Decimal("6.55")),
    "5031172": ("CABLE DE ENERGIA TRIPOLAR TIPO N2XY 3 - 1 X 6MM2 0,6 / 1KV",
                Decimal("10.18")),
    "5031175": ("CABLE DE ENERGIA TRIPOLAR TIPO N2XY 3 - 1 X 16MM2 0,6 / 1KV",
                Decimal("23.36")),
    "5031177": ("CABLE DE ENERGIA TRIPOLAR TIPO N2XY 3 - 1 X 35MM2 0,6 / 1KV",
                Decimal("51.54")),
    "5031178": ("CABLE DE ENERGIA TRIPOLAR TIPO N2XY 3 - 1 X 70MM2 0,6 / 1KV",
                Decimal("97.17")),
    "5031179": ("CABLE TRIPOLAR N2XY 3 - 1 X 120MM2 0,6 / 1KV",
                Decimal("171.86")),
}

CATALOGO = {
    "materiales": {matricula: 0 for matricula in MATERIALES},
    "mano_de_obra": {codigo: 0 for codigo in [
        "*070804",  # acometida subterránea = una por acometida del plano
        "*073803",  # vereda = m² de sus paños, menos descuentos
        "*073800",  # piso especial o grass = m² de sus paños
        "*073801",  # pista de asfalto = m² de sus paños
        "*073802",  # pista de concreto = m² de sus paños
        "*010010",  # martillo demoledor = horas
        "*010011",  # grupo electrógeno = horas
        "*076100",  # no se ejecutó: horas en el sitio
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
        for matricula, (descripcion, precio) in MATERIALES.items():
            _, nuevo = Material.objects.get_or_create(
                matricula=matricula,
                defaults={"descripcion": descripcion, "precio": precio})
            if nuevo:
                self.stdout.write(f"  Material creado a {precio}: {matricula}")
        tipo, creado = TipoTrabajo.objects.get_or_create(nombre=TIPO)
        if creado:
            self.stdout.write(f"  Tipo de trabajo creado: «{TIPO}».")
        ConfigurarCabria(stdout=self.stdout, stderr=self.stderr)._catalogo(
            tipo, CATALOGO)
        _, vinculado = ActividadTipoTrabajo.objects.get_or_create(
            actividad=actividad, tipo_trabajo=tipo)
        if vinculado:
            self.stdout.write(f"  + {TIPO}")
