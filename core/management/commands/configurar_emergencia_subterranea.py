"""Arma el tipo de trabajo de "Conexiones subterraneas por emergencia".

Lo pidió el usuario el 2026-12-14. Todo sale del plano, con las reglas de la
app: la acometida (una *070804 cada una, y sus metros de N2XY como material),
los paños de vereda, piso especial, asfalto y concreto (*073803, *073800,
*073801, *073802, descontado lo que tengan dentro), el martillo y el grupo
electrógeno por horas (*010010, *010011) y, si no se ejecutó el trabajo,
solo el tiempo en el sitio (*076100).

Las partidas las crean las migraciones 0045 y 0047 con sus precios; aquí solo se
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
    # El de los tramos cambiados de una matriz 3-1x10 (2026-12-29). El usuario
    # pasó la matrícula sin precio.
    "5031173": ("CABLE DE ENERGIA TRIPOLAR TIPO N2XY 3 - 1 X 10MM2 0,6 / 1KV",
                Decimal("1.00")),
    "5031175": ("CABLE DE ENERGIA TRIPOLAR TIPO N2XY 3 - 1 X 16MM2 0,6 / 1KV",
                Decimal("23.36")),
    "5031177": ("CABLE DE ENERGIA TRIPOLAR TIPO N2XY 3 - 1 X 35MM2 0,6 / 1KV",
                Decimal("51.54")),
    "5031178": ("CABLE DE ENERGIA TRIPOLAR TIPO N2XY 3 - 1 X 70MM2 0,6 / 1KV",
                Decimal("97.17")),
    "5031179": ("CABLE TRIPOLAR N2XY 3 - 1 X 120MM2 0,6 / 1KV",
                Decimal("171.86")),
}

# Cinta señalizadora de cables subterráneos: 2 m por acometida, sugerido en
# la app. La crea configurar_calidad_producto, que corre antes.
CINTA = "5114702"

# Los empalmes y conectores de las listas que pasó el usuario el 2026-12-14
# (sin los conectores de perforación o piercing), con la etiqueta de
# marcación de empalmes. Los que falten en el catálogo nacen a
# PRECIO_DE_PASO: la lista no trae precio. La app muestra solo los que sirven
# para la sección de la red y de la acometida, leyendo el rango de la
# descripción.
PRECIO_DE_PASO = Decimal("1.00")

CONECTORES = {
    "5411014": "CONECTOR CUÑA.TP.MINIW.CU.35/10MM2",
    "5411018": "CONECTOR CUÑA.TP.MINIW.CU.70/10MM2",
    "5411030": "CONECTOR DERIV.TP.CUÑA MINIW. AA 70/CU 25 MM2.",
    "5411032": "CONECTOR CUÑA.TP.MINIW.CU.16/16MM2",
    "5411042": "CONEC. CUÑA. TP. MINIW. CU. 120/1.5-6MM2",
    "5411043": "CONEC. CUÑA TP. MINIW. CU. 120/10MM2",
    "5411046": "CONEC. CUÑA TP. MINIW. CU. 120/35MM2",
    "5411048": "CONEC. CUÑA TP. MINIW. CU. 120/70MM2",
    "5411050": "CONECTOR DE DERIVACION DE COBRE ESTAÑADO TP.CUÑA P.CONDUCTOR DE COBRE 25 - 35 / 16 - 25MM2",
    "5411052": "CONECTOR DE DERIVACION DE COBRE ESTAÑADO TP.CUÑA P.CONDUCTOR DE COBRE 16 - 25 / 10 - 16MM2",
    "5411054": "CONECTOR DE DERIVACION DE COBRE ESTAÑADO TP.CUÑA P.CONDUCTOR DE COBRE 16 - 25 / 1,5 - 10MM2",
    "5411056": "CONECTOR DE DERIVACION DE COBRE ESTAÑADO TP.CUÑA P.CONDUCTOR DE COBRE 10 - 16 / 1,5 - 10MM2",
    "5411058": "CONECTOR DE DERIVACION DE COBRE ESTAÑADO TP.CUÑA P.CONDUCTOR DE COBRE 6 - 10 / 1,5 - 4MM2",
    "5411060": "CONECTOR CUÑA TP UDC. REF. CU.70/35MM2",
    "5411062": "CONEC.CUÑA.TP.UDC.REF.CU.35/35MM2 70/25MM2",
    "5411063": "CONECTOR DE DERIVACION DE COBRE ESTAÑADO TP.CUÑA P.CONDUCTOR DE COBRE 70 / 70MM2",
    "5411064": "CONEC.CUÑA.TP.UDC.REF.CU.35/6-10MM2",
    "5411068": "CONECTOR DE DERIVACION DE COBRE ESTAÑADO TP.CUÑA P.CONDUCTOR DE COBRE 70 / 10MM2",
    "5411070": "CONECTOR DE DERIVACION DE COBRE ESTAÑADO TP.CUÑA P.CONDUCTOR DE COBRE 70 / 16MM2",
    "5411072": "CONECTOR DE DERIVACION DE COBRE ESTAÑADO TP.CUÑA P.CONDUCTOR DE COBRE 35 / 1,5 - 2,5MM2",
    "5411076": "CONECTOR DE DERIVACION DE COBRE ESTAÑADO TP.CUÑA P.CONDUCTOR DE COBRE 70 / 2,5-4-6MM2",
    "5411078": "CONECTOR DE DERIVACION DE COBRE ESTAÑADO TP.CUÑA P.CONDUCTOR DE COBRE 70 / 1,5 MM2",
    "5411132": "CONECTOR DE DERIVACION A COMPRESION TIPO G P.CONDUCTOR DE COBRE 16-35 / 16-35MM2 P.RED AEREA",
    "5411162": "CONECTOR BIMETALICO DE DERIVACION A COMPRESION TIPO H P.CONDUCTOR 16-35/16-35MM2 P.RED AEREA.",
    "5411164": "CONECTOR BIMETALICO DE DERIVACION A COMPRESION TIPO H P.CONDUCTOR 35-50 / 16-35MM2 P.RED AEREA",
    "5411166": "CONECTOR BIMETALICO DE DERIVACION A COMPRESION TIPO H P.CONDUCTOR 70 / 16-35MM2 P.RED AEREA",
    "5411168": "CONECTOR BIMETALICO DE DERIVACION A COMPRESION TIPO H P.CONDUCTOR 70 / 50-70MM2 P.RED AEREA",
    "5411172": "CONECTOR BIMETALICO DE DERIVACION A COMPRESION TIPO H P.CONDUCTOR 120-185/16-70MM2 P.RED AEREA",
    "5411176": "CONECTOR BIMETALICO DE DERIVACION A COMPRESION TIPO H P.CONDUCTOR 120-185 / 120-185MM2 P.RED AEREA",
}

# 5111215, 5111218 y 5111221 son empalmes aéreos (lo dijo el usuario,
# 2026-12-16): van en las conexiones aéreas, no aquí. Al sacarlos de la
# lista, el deploy los quita del catálogo de este tipo.
EMPALMES = {
    "5111102": "EMPALME DERECHO - DERIVACION SIMETRICO UNIPOLAR AUTOFUNDENTE P.CABLE SECO DE COBRE 6-16 / 6-16MM2 BT",
    "5111122": "EMPALME DERECHO - DERIVACION SIMETRICO UNIPOLAR AUTOFUNDENTE P.CABLE SECO DE COBRE 35 / 6-35MM2 B.T.",
    "5111138": "EMPALME DERECHO - DERIVACION SIMETRICO UNIPOLAR AUTOFUNDENTE P.CABLE SECO DE COBRE 70 / 6-70MM2 B.T.",
    "5111146": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR AUTOFUNDENTE P.CABLE SECO COBRE 120-185/10-185MM2 BT",
    "5111154": "EMPALME DERECHO - DERIVACION SIMETRICO UNIPOLAR AUTOFUNDENTE P.CABLE SECO DE COBRE 300/10-300MM2 BT",
    "5111180": "EMPALME TERMOCONTRAIBLE UNIPOLAR DERECHO/DERIVACION P. CABLE SECO DE COBRE B.T. 6-16/6-16 MM2.",
    "5111182": "EMPALME TERMOCONTRAIBLE UNIPOLAR DERECHO/DERIVACION P. CABLE SECO DE COBRE B.T. 35/6-35 MM2.",
    "5111184": "EMPALME TERMOCONTRAIBLE UNIPOLAR DERECHO/DERIVACION P. CABLE SECO DE COBRE B.T. 70/6-70 MM2.",
    "5111222": "EMPALME DERECHO DERIVACION UNIPOLAR AUTOFUNDENTE P.CABLE SECO 16-185 / 16-120MM2 CONEX. TRIFASICA BT",
    "5111250": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR TERMOCONTRAIBLE P.CABLE DE ALUMINIO 6-95/6-35MM2 B.T.",
    "5111251": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR TERMOCONTRAIBLE P.CABLE DE ALUMINIO 120-500/6-35MM2 BT",
    "5111252": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR TERMOCONTRAIBLE P.CABLE ALUMINIO 70-185/70-185MM2 B.T.",
    "5111253": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR TERMOCONTRAIBLE P.CABLE ALUMINIO 240-300/70-300MM2 B.T",
    "5111254": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR TERMOCONTRAIBLE P.CABLE DE ALUMINIO 500/70-500MM2 B.T.",
    "5111261": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR AUTOFUNDENTE P.CABLE DE ALUMINIO 35/6-35MM2 B.T.",
    "5111262": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR AUTOFUNDENTE P.CABLE DE ALUMINIO 35-95/6-35MM2 B.T.",
    "5111265": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR AUTOFUNDENTE P.CABLE DE ALUMINIO 120-185/70-185MM2 B.T",
    "5111267": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR AUTOFUNDENTE P.CABLE DE ALUMINIO 240-300/70-300MM2 B.T",
    "5111268": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR AUTOFUNDENTE P.CABLE DE ALUMINIO 500/6-35MM2 B.T.",
    "5111269": "EMPALME DERECHO DERIVACION SIMETRICO UNIPOLAR AUTOFUNDENTE P.CABLE DE ALUMINIO 500/70-120MM2 B.T.",
    "5111563": "EMPALME DERECHO DERIVACION ASIMETRICO AUTOFUNDENTE P.CABLE NKY / CABLE SECO DE COBRE 35/6-35MM2 BT",
    "5111564": "EMPALME DERECHO DERIVACION ASIMETRICO TERMOCONTRAIBLE P.CABLE NKY / CABLE SECO COBRE 35 / 6-35MM2 BT",
    "5111569": "EMPALME DERECHO DERIVACION ASIMETRICO AUTOFUNDENTE P.CABLE NKY / CABLE SECO DE COBRE 70/6-70MM2 BT",
    "5111579": "EMPALME DERECHO DERIVACION ASIMETRICO AUTOFUNDENTE P.CABLE NKY / SECO COBRE 120-185/10-185MM2 BT",
    "5111583": "EMPALME DERECHO DERIVACION ASIMETRICO AUTOFUNDENTE P.CABLE NKY / CABLE SECO COBRE 300/10-300MM2 BT",
    "5111587": "EMPALME DERECHO DERIVACION ASIMETRICO AUTOFUNDENTE P.CABLE NKY / CABLE SECO DE COBRE 6-16/6-16MM2 BT",
    "5111607": "EMPALME DERECHO DERIVACION ASIMETRICO TRIPOLAR AUTOFUNDENTE P.CABLE NKY / SECO AL 35-70/6-35MM2",
    "5111608": "EMPALME DERECHO DERIVACION ASIMETRICO TRIPOLAR AUTOFUNDENTE P.CABLE NKY / SECO AL 70/70-95MM2",
    "5111609": "EMPALME DERECHO DERIVACION ASIMETRICO TRIPOLAR AUTOFUNDENTE P.CABLE NKY / SECO AL 120-185/6-35MM2",
    "5111611": "EMPALME DERECHO DERIVACION ASIMETRICO TRIPOLAR AUTOFUNDENTE P.CABLE NKY / SECO AL 240-300/6-35MM2",
    "5111612": "EMPALME DERECHO DERIVACION ASIMETRICO TRIPOLAR AUTOFUNDENTE P.CABLE NKY / SECO AL 240-300/70-300MM2",
    "5131920": "ETIQUETAS MARCACION EMPALMES SUBTERRANEOS 85X50MM.",
}

CATALOGO = {
    "materiales": {matricula: 0 for matricula in MATERIALES},
    "mano_de_obra": {codigo: 0 for codigo in [
        "*070804",  # acometida subterránea = una por acometida del plano
        "*070203",  # tramo de matriz cambiado, hasta 70 mm² = metros
        "*070204",  # tramo de matriz cambiado, de más de 70 mm² = metros
        "*073803",  # vereda = m² de sus paños, menos descuentos
        "*073800",  # piso especial o grass = m² de sus paños
        "*073801",  # pista de asfalto = m² de sus paños
        "*073802",  # pista de concreto = m² de sus paños
        "*010010",  # martillo demoledor = horas
        "*010011",  # grupo electrógeno = horas
        "*076400",  # trípode y escalera = 1 si se usó (se pregunta, 2026-12-17)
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
        for matricula, descripcion in {**EMPALMES, **CONECTORES}.items():
            _, nuevo = Material.objects.get_or_create(
                matricula=matricula,
                defaults={"descripcion": descripcion,
                          "precio": PRECIO_DE_PASO})
            if nuevo:
                self.stdout.write(
                    f"  Material creado a {PRECIO_DE_PASO}: {matricula}")
        tipo, creado = TipoTrabajo.objects.get_or_create(nombre=TIPO)
        if creado:
            self.stdout.write(f"  Tipo de trabajo creado: «{TIPO}».")
        catalogo = {
            "materiales": {
                **CATALOGO["materiales"],
                CINTA: 0,
                **{m: 0 for m in EMPALMES},
                **{m: 0 for m in CONECTORES},
            },
            "mano_de_obra": CATALOGO["mano_de_obra"],
        }
        ConfigurarCabria(stdout=self.stdout, stderr=self.stderr)._catalogo(
            tipo, catalogo)
        _, vinculado = ActividadTipoTrabajo.objects.get_or_create(
            actividad=actividad, tipo_trabajo=tipo)
        if vinculado:
            self.stdout.write(f"  + {TIPO}")
