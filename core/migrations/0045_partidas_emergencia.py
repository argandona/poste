"""Las partidas de mano de obra de las emergencias, con los precios de la
relación que pasó el usuario el 2026-12-11.

Son distintas de las de obra: la emergencia tiene su propia reparación de
acometida, de vereda y de pistas. Se crean si no existen; si alguna ya está,
no se le toca el precio, que pudo corregirse en Configuración. Van con ámbito
SST: salen del plano, que es uno solo por SST.
"""
from decimal import Decimal

from django.db import migrations

PARTIDAS = {
    "*010010": ("ALQUILER POR HORA DE MARTILLO DEMOLEDOR DE HASTA 68 JOULES- "
                "INCLUYE TRASLADO Y GG", "11.67"),
    "*010011": ("ALQUILER POR HORA DE GRUPO ELECTROGENO DE 5 HP - INCLUYE "
                "COMBUSTIBLE, TRASLADO Y GG", "12.25"),
    "*070802": ("Reparación de Acometidas Aéreas", "417.20"),
    "*070804": ("Reparación de Acometidas Subterraneas", "556.27"),
    "*073800": ("Reparación de Pisos Especiales Emergencia", "188.17"),
    "*073801": ("Reparacion de Pistas de Asfalto Emergencia", "231.96"),
    "*073802": ("Reparacion de Pistas de Concreto Emergencia", "238.01"),
    "*073803": ("Reparacion de Veredas Emergencia", "157.99"),
    "*076100": ("Atención de Emergencias en Media Tensión", "190.20"),
    "*076400": ("Instalación de tripode e instalación de escalera embonable "
                "con cuadrilla de inaccesible", "74.15"),
}


def crear(apps, schema_editor):
    ManoDeObra = apps.get_model("core", "ManoDeObra")
    for partida, (descripcion, precio) in PARTIDAS.items():
        ManoDeObra.objects.get_or_create(
            partida=partida,
            defaults={"descripcion": descripcion, "precio": Decimal(precio),
                      "ambito": "sst"})


def deshacer(apps, schema_editor):
    """Borra solo las que nadie liquidó ni puso en un tipo de trabajo."""
    ManoDeObra = apps.get_model("core", "ManoDeObra")
    for mo in ManoDeObra.objects.filter(partida__in=PARTIDAS):
        if not (mo.liquidaciones.exists() or mo.suministros.exists()
                or mo.tipos_trabajo.exists()):
            mo.delete()


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0044_actividades_conexiones_emergencia"),
    ]

    operations = [
        migrations.RunPython(crear, deshacer),
    ]
