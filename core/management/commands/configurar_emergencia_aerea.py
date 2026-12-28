"""Arma el tipo de trabajo de "Conexiones aereas por emergencia".

Lo pidió el usuario el 2026-12-16. Si no se ejecutó el trabajo: viaje
indebido (la *076100 de la asignación a la retirada, sin material) o derivado
a una cuadrilla mayor (la *076100 de la llegada a la retirada y el material
que se usó, elegido del camión). Las horas salen del plano, con las reglas de
la app.

Si se ejecutó, sale de lo que se responde en el plano (2026-12-28): una
*070802 por poste intervenido, una *076400 por poste con trípode, una *070900
por cada subida de AP o SP cambiada, el cable concéntrico de la acometida
instalada por sus metros, sus terminales (4 en monofásica, 6 en trifásica),
la pasta conductora (0.02 por acometida) y una caja 6933194 por cada caja de
distribución dibujada. Lo demás de la caja (fleje, hebilla, conectores,
empalmes, corona) es el material de las conexiones de cabria y se escribe a
mano.

Las partidas las crea la migración 0045 con sus precios; aquí solo se
cuelgan del tipo. El concéntrico, los terminales y la pasta que falten en el
catálogo nacen a PRECIO_DE_PASO (la lista no trae precio); los que ya están
se dejan como están. Es idempotente: lo corre el despliegue.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import (Actividad, ActividadTipoTrabajo, ManoDeObra,
                         Material, TipoTrabajo)

from .configurar_cabria import Command as ConfigurarCabria
from .configurar_emergencia_otros import PARTIDAS_NUEVAS

ACTIVIDAD = "Conexiones aereas por emergencia"
TIPO = "Conexiones aereas emergencia"

PRECIO_DE_PASO = Decimal("1.00")

# La acometida aérea, de la lista que pasó el usuario el 2026-12-16.
MATERIALES_NUEVOS = {
    "5022072": "CABLE CONCENTRICO BIPOLAR DE ALUMINIO 10 MM2 P.ACOMETIDA "
               "MONOFASICA EN RED BAJA TENSION",
    "5022073": "CABLE CONCENTRICO BIPOLAR DE ALUMINIO 16 MM2 P.ACOMETIDA "
               "MONOFASICA EN RED BAJA TENSION",
    "5022074": "CABLE CONCENTRICO TRIPOLAR DE ALUMINIO 10MM2 P.ACOMETIDA "
               "MONOFASICA EN RED BAJA TENSION",
    "5022075": "CABLE CONCENTRICO TRIPOLAR DE ALUMINIO 16MM2 P.ACOMETIDA "
               "MONOFASICA EN RED BAJA TENSION",
    "5112950": "CONECTOR TERMINAL A COMPRESION BIMETALICO P.CABLE "
               "CONCENTRICO DE ALUMINIO 10MM2",
    "5112951": "CONECTOR TERMINAL A COMPRESION BIMETALICO P.CABLE "
               "CONCENTRICO DE ALUMINIO 16MM2",
    "2144121": "PASTA CONDUCTORA SINTETICA P.CONEXIONES ELECTRICAS EN "
               "ENVASE 8 OZ, RESISTENTE A ALTAS TEMPERATURAS",
}

# La caja de distribución y lo que va con ella, como en las conexiones de
# cabria (configurar_cabria, que corre antes), y los templadores.
MATERIAL_DE_CAJA = [
    "6933194",  # caja de derivación y acometida  (= cajas del plano)
    "6941188",  # abrazadera tipo corona
    "5023720",  # cable CAAI-S 3x16
    "1014213",  # fleje de acero inoxidable
    "1014308",  # grapa o hebilla para el fleje
    "5411524",  # conector piercing
    "5411050",  # conector cuña 25-35 / 16-25
    "5411052",  # conector cuña 16/16, 25/10
    "5411070",  # conector cuña 70/16
    "5111215",  # empalme para un conector
    "5111218",  # empalme para dos conectores
    "5111221",  # empalme para tres conectores
]
TEMPLADORES = [
    "5484220",  # templador de acometida
    "5484222",  # templador de acometida trifásica
]

CATALOGO = {
    "materiales": {m: 0 for m in [
        # Sin los conectores de la subterránea: el usuario pidió volver a
        # como estaba (2026-12-17); los que el camión tenga salen en «Otros
        # emergencia». El deploy los quita del catálogo de este tipo.
        *MATERIALES_NUEVOS, *MATERIAL_DE_CAJA, *TEMPLADORES]},
    "mano_de_obra": {codigo: 0 for codigo in [
        "*070802",  # acometida aérea = una por poste intervenido
        "*076400",  # trípode y escalera = postes donde se usó
        "*070900",  # cable de comunicación = subidas de AP o SP cambiadas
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
        for matricula, descripcion in MATERIALES_NUEVOS.items():
            _, nuevo = Material.objects.get_or_create(
                matricula=matricula,
                defaults={"descripcion": descripcion,
                          "precio": PRECIO_DE_PASO})
            if nuevo:
                self.stdout.write(
                    f"  Material creado a {PRECIO_DE_PASO}: {matricula}")
        # La *070900 también la usa «Otros emergencia», que corre después.
        for partida, (descripcion, precio) in PARTIDAS_NUEVAS.items():
            ManoDeObra.objects.get_or_create(
                partida=partida,
                defaults={"descripcion": descripcion,
                          "precio": Decimal(precio)})
        tipo, creado = TipoTrabajo.objects.get_or_create(nombre=TIPO)
        if creado:
            self.stdout.write(f"  Tipo de trabajo creado: «{TIPO}».")
        ConfigurarCabria(stdout=self.stdout, stderr=self.stderr)._catalogo(
            tipo, CATALOGO)
        _, vinculado = ActividadTipoTrabajo.objects.get_or_create(
            actividad=actividad, tipo_trabajo=tipo)
        if vinculado:
            self.stdout.write(f"  + {TIPO}")
