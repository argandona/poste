"""Arma el tipo de trabajo "Otros emergencia" en las dos actividades de
emergencia (pedido del 2026-12-16).

Es opcional: el encargado lo marca cuando usó algo del camión que no está en
el tipo principal. No tiene catálogo propio: en la app su material es el
resto del stock del camión, con un buscador. Tampoco lleva partidas. El
servidor ya acepta cualquier material con stock en el camión de quien
liquida.

No es el tipo "Otros" de cabria subterráneo, que tiene sus partidas: los
nombres de tipo son únicos en todo el sistema. Es idempotente: lo corre el
despliegue.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import Actividad, ActividadTipoTrabajo, TipoTrabajo

from .configurar_cabria import Command as ConfigurarCabria

ACTIVIDADES = [
    "Conexiones subterraneas por emergencia",
    "Conexiones aereas por emergencia",
]
TIPO = "Otros emergencia"
CATALOGO = {"materiales": {}, "mano_de_obra": {}}


class Command(BaseCommand):
    help = f"Arma «{TIPO}» en las actividades de emergencia."

    @transaction.atomic
    def handle(self, *args, **options):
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
