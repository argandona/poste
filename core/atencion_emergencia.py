"""Lo que se respondió antes de dibujar el plano de una emergencia.

La app lo guarda dentro del plano de la SST como un elemento más, con
`tipo: 'atencion'`: si se ejecutó el trabajo y, si no, por qué y las horas
del reporte de campo. Lo pidió el usuario el 2026-12-16:

- **Viaje indebido**: no se hizo nada. Se cobra la *076100 de la hora de
  asignación a la de retirada, sin material, y el motivo va en el plano.
- **Derivado a cuadrilla mayor**: se avanzó y se pasó el trabajo a otra
  cuadrilla. Se cobra la *076100 de la llegada a la retirada y el material
  que se usó, que se elige del camión: el plano se dibuja, pero no se cobra
  ni se reporta como reparado.

En los dos casos lo dibujado en el plano no es trabajo terminado: los paños
de vereda no se reportan como reparados.
"""
import re
from decimal import Decimal

INDEBIDO = 'indebido'
DERIVADO = 'derivado'

# Las horas del reporte de campo, en el orden del papel.
HORAS = ('asignacion', 'llegada', 'inicio', 'servicio', 'termino', 'retirada')


def atencion_del_plano(elementos):
    """La respuesta guardada en el plano, o None si no se preguntó."""
    for e in elementos or []:
        if isinstance(e, dict) and e.get('tipo') == 'atencion':
            return e
    return None


def se_ejecuto(elementos):
    """Si el trabajo se ejecutó. Sin respuesta cuenta como ejecutado: así
    siguen igual los planos dibujados antes de que se preguntara."""
    a = atencion_del_plano(elementos)
    return a is None or a.get('ejecutado') is not False


def motivo(elementos):
    """'indebido', 'derivado' o None (ejecutado, o respondido antes de que se
    preguntara el motivo)."""
    a = atencion_del_plano(elementos)
    if a is None or a.get('ejecutado') is not False:
        return None
    m = a.get('motivo')
    return m if m in (INDEBIDO, DERIVADO) else None


def horas_del_reporte(elementos):
    """Las horas del reporte de campo, 'HH:mm' o '' si no se anotó."""
    a = atencion_del_plano(elementos) or {}
    horas = a.get('horas') if isinstance(a.get('horas'), dict) else {}
    out = {h: str(horas.get(h) or '') for h in HORAS}
    # Las respuestas de antes del motivo traían solo inicio y fin.
    if not any(out.values()) and a.get('ejecutado') is False:
        out['inicio'] = str(a.get('inicio') or '')
        out['termino'] = str(a.get('fin') or '')
    return out


def horas_del_rotomartillo(elementos):
    """De qué hora a qué hora se usó el rotomartillo, ('09:00', '09:30') y las
    horas que suman, como las cuenta la app; None si no se anotaron las dos."""
    a = atencion_del_plano(elementos) or {}
    tramo = a.get('rotomartillo')
    if a.get('ejecutado') is False or not isinstance(tramo, list) \
            or len(tramo) < 2:
        return None
    minutos = []
    for h in tramo[:2]:
        m = re.fullmatch(r'(\d{1,2}):(\d{2})', str(h or '').strip())
        if not m or int(m[1]) > 23 or int(m[2]) > 59:
            return None
        minutos.append(int(m[1]) * 60 + int(m[2]))
    # Pasada la medianoche, el fin es del día siguiente.
    dura = (minutos[1] - minutos[0]) % (24 * 60)
    desde, hasta = (f'{m // 60:02d}:{m % 60:02d}' for m in minutos)
    return desde, hasta, Decimal(dura) / 60


def comentario(elementos):
    """El motivo escrito del viaje indebido, o ''."""
    a = atencion_del_plano(elementos) or {}
    return str(a.get('comentario') or '').strip()


def lo_que_cuenta(elementos):
    """Los elementos del plano que valen como trabajo hecho: si no se ejecutó,
    los paños de vereda no se repararon."""
    elementos = list(elementos or [])
    if se_ejecuto(elementos):
        return elementos
    return [e for e in elementos
            if not (isinstance(e, dict) and e.get('tipo') == 'vereda')]
