"""Arma el tipo de trabajo "Otros emergencia" en las dos actividades de
emergencia (pedido del 2026-12-16).

Es opcional: el encargado lo marca cuando usó algo del camión que no está en
el tipo principal. No tiene catálogo propio: en la app su material es el
resto del stock del camión, con un buscador. Su única partida es la *070900
(reposición de cable de comunicación SE aérea, a mano; 2026-12-17). El
servidor ya acepta cualquier material con stock en el camión de quien
liquida.

No es el tipo "Otros" de cabria subterráneo, que tiene sus partidas: los
nombres de tipo son únicos en todo el sistema. Es idempotente: lo corre el
despliegue.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import (Actividad, ActividadTipoTrabajo, ManoDeObra,
                         TipoTrabajo)

from .configurar_cabria import Command as ConfigurarCabria

ACTIVIDADES = [
    "Conexiones subterraneas por emergencia",
    "Conexiones aereas por emergencia",
]
TIPO = "Otros emergencia"
# Partidas que no estaban en el sistema: se crean con su precio y, si ya
# existen, no se tocan (la pasó el usuario el 2026-12-17).
PARTIDAS_NUEVAS = {
    "*070900": ("Reposición de cable de comunicación SE Aérea", "834.40"),
}
CATALOGO = {"materiales": {},
            "mano_de_obra": {codigo: 0 for codigo in PARTIDAS_NUEVAS}}


class Command(BaseCommand):
    help = f"Arma «{TIPO}» en las actividades de emergencia."

    @transaction.atomic
    def handle(self, *args, **options):
        for partida, (descripcion, precio) in PARTIDAS_NUEVAS.items():
            _, nueva = ManoDeObra.objects.get_or_create(
                partida=partida,
                defaults={"descripcion": descripcion,
                          "precio": Decimal(precio)})
            if nueva:
                self.stdout.write(f"  Partida creada a {precio}: {partida}")
        tipo, creado = TipoTrabajo.objects.get_or_create(nombre=TIPO)
        if creado:
            self.stdout.write(f"  Tipo de trabajo creado: «{TIPO}».")
        ConfigurarCabria(stdout=self.stdout, stderr=self.stderr)._catalogo(
            tipo, CATALOGO)
        for nombre in ACTIVIDADES:
            actividad = Actividad.objects.filter(nombre=nombre).first()
            if actividad is None:
                self.stdout.write(f"{nombre}: no existe; se omite.")
                continue
            _, vinculado = ActividadTipoTrabajo.objects.get_or_create(
                actividad=actividad, tipo_trabajo=tipo)
            if vinculado:
                self.stdout.write(f"  + {TIPO} en {nombre}")
