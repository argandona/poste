"""Las emergencias empiezan con una incidencia (INC) que genera otra área; la
SST llega después. Lo pidió el usuario el 2026-12-14.

La obra se asigna con la INC y, mientras no haya SST, lleva un código
provisional `INC<número>`. Cuando llega la SST, `renombrar_sst` le pone el
número verdadero y lo cambia en todo lo que cuelga del código de la SST
(plano, plano proyectado, cuaderno, liquidaciones, correcciones, IPC y
conducción), así es una sola obra de principio a fin.

Una incidencia es una sola SST: el número es único por empresa.
"""
import re

from django.db import transaction
from django.db.models import Q

from .errores import ErrorNegocio

PREFIJO = 'INC'


def normalizar_incidencia(texto):
    """Solo los dígitos: 'Inc:190172997' y ' 190172997 ' son lo mismo."""
    return re.sub(r'\D', '', texto or '')


def codigo_provisional(incidencia):
    return f'{PREFIJO}{incidencia}'


def es_provisional(codigo):
    """Si el código de la SST es el provisional de una incidencia."""
    return bool(re.fullmatch(rf'{PREFIJO}\d+', codigo or ''))


def renombrar_sst(sst, nuevo):
    """Le pone a la SST su código verdadero y lo cambia en todo lo que la
    nombra por código. No deja usar un código que ya tiene otra SST de la
    empresa: serían dos obras para el mismo número."""
    from .models import (SST, ConduccionSST, CorreccionLiquidacion,
                         CuadernoObra, IPCSST, LiquidacionSuministro,
                         PlanoProyecto, PlanoSST)

    nuevo = (nuevo or '').strip().upper()
    viejo = sst.codigo
    if not nuevo:
        raise ErrorNegocio('Escribe el número de la SST.')
    if len(nuevo) > 20:
        raise ErrorNegocio('El número de la SST es muy largo.')
    if es_provisional(nuevo):
        raise ErrorNegocio('Escribe el número de la SST, no el de la incidencia.')
    if nuevo == viejo:
        return sst
    if SST.objects.filter(empresa_id=sst.empresa_id, codigo=nuevo).exclude(
            pk=sst.pk).exists():
        raise ErrorNegocio(f'La SST {nuevo} ya existe: no se puede usar para '
                           'esta incidencia.')
    for modelo in (PlanoSST, PlanoProyecto, CuadernoObra):
        if modelo.objects.filter(empresa_id=sst.empresa_id,
                                 sst_codigo=nuevo).exists():
            raise ErrorNegocio(f'Ya hay datos guardados con la SST {nuevo}.')

    with transaction.atomic():
        de_la_sst = (Q(suministro__sst_suministros__sst=sst)
                     | Q(usuario__empresa_id=sst.empresa_id))
        LiquidacionSuministro.objects.filter(
            pk__in=LiquidacionSuministro.objects.filter(
                de_la_sst, sst_externo=viejo).values('pk')
        ).update(sst_externo=nuevo)
        CorreccionLiquidacion.objects.filter(
            pk__in=CorreccionLiquidacion.objects.filter(
                de_la_sst, sst_externo=viejo).values('pk')
        ).update(sst_externo=nuevo)
        for modelo in (PlanoSST, PlanoProyecto, CuadernoObra):
            modelo.objects.filter(empresa_id=sst.empresa_id,
                                  sst_codigo=viejo).update(sst_codigo=nuevo)
        IPCSST.objects.filter(sst=sst).update(codigo=nuevo)
        ConduccionSST.objects.filter(sst=sst).update(codigo=nuevo)
        sst.codigo = nuevo
        sst.save(update_fields=['codigo'])
    return sst
