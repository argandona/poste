"""El cambio de un tramo de la matriz en las conexiones subterráneas por
emergencia, por metro, con los precios que pasó el usuario el 2026-12-29.

Como en la 0045: se crean si no existen; si ya están, no se les toca el
precio. Van con ámbito SST: salen del plano.
"""
from decimal import Decimal

from django.db import migrations

PARTIDAS = {
    "*070203": ("Cambio de Cable Subterraneo de BT hasta 70 mm2", "92.71"),
    "*070204": ("Cambio de Cable Subterraneo de BT mayores a 70 mm2",
                "139.07"),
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
        ("core", "0046_incidencia_de_la_sst"),
    ]

    operations = [
        migrations.RunPython(crear, deshacer),
    ]
