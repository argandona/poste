"""Dos actividades nuevas de los encargados: las conexiones por emergencia,
aéreas y subterráneas.

Por ahora solo el nombre: los tipos de trabajo, materiales y partidas se les
cuelgan después. Van con `de_encargado` porque las ejecutan los encargados, y
eso la app no lo puede marcar al crear una actividad. Si ya existen, solo se
asegura la marca; al deshacer se borran solo si nadie las usó.
"""
from django.db import migrations

NOMBRES = [
    "Conexiones aereas por emergencia",
    "Conexiones subterraneas por emergencia",
]


def crear(apps, schema_editor):
    Actividad = apps.get_model("core", "Actividad")
    for nombre in NOMBRES:
        actividad, _ = Actividad.objects.get_or_create(
            nombre=nombre, defaults={"de_encargado": True})
        if not actividad.de_encargado:
            actividad.de_encargado = True
            actividad.save(update_fields=["de_encargado"])


def deshacer(apps, schema_editor):
    Actividad = apps.get_model("core", "Actividad")
    for actividad in Actividad.objects.filter(nombre__in=NOMBRES):
        if not actividad.ssts.exists() and not actividad.tipos_trabajo.exists():
            actividad.delete()


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0043_avisos_salida_camion"),
    ]

    operations = [
        migrations.RunPython(crear, deshacer),
    ]
