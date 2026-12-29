"""Reporte de campo para trabajos de emergencia, con el logo de Encossa.

Calca el formato de Tecsur que pasó el usuario ("Reporte de emergencia.pdf",
2026-12-11): encabezado con la SST y las horas, los trabajos realizados, los
materiales instalados, los cables con sus extremos, las casillas de cierre, el
recuadro del croquis y las firmas.

Se llena con lo que ya está en el sistema: la SST, lo liquidado (partidas y
material), los paños de vereda del plano y el IPC de la SST. En el recuadro
del croquis va el plano dibujado: la app lo manda como imagen, porque el
servidor solo guarda sus elementos y no sabe pintarlos. Lo que todavía no
se registra en la app (INC, SED, llave, FNL,
los números de los extremos del cable, el vale) sale en blanco para llenarlo a
mano.

Está partido en dos, como el cuaderno: `datos_del_reporte` arma lo que va en
cada casilla sin dibujar nada, y `generar_pdf_emergencia` lo pinta.
"""
import io
import re
from xml.sax.saxutils import escape
from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import simpleSplit
from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

from . import atencion_emergencia as atencion
from .cuaderno_obra import FRASE_CUADERNO, normalizar, numero
from .rubricas import rubrica_de
from .incidencias import es_provisional
from .reporte_veredas import descuento_del_pano

# Solo ENCOSSA, sin la leyenda de contratista: como los demás formatos
# (pedido del usuario, 2026-12-17).
LOGO = Path(__file__).resolve().parent / 'data' / 'logo_encossa_sin_leyenda.png'
ANCHO = A4[0] - 2.4 * cm

# Los renglones de trabajos y materiales: los que se usan y uno libre, y
# nunca menos de RENGLONES_MINIMOS. Antes eran 13 fijos y el croquis se
# quedaba con poco espacio (pedido del usuario, 2026-12-17: el plano tiene
# que verse más grande).
RENGLONES_MINIMOS = 3


def _renglones(usados):
    return max(RENGLONES_MINIMOS, usados + 1)
# El alto de cada renglón: con esto el formato entra en una sola hoja, como
# el papel.
RENGLON = 0.4 * cm

# El recuadro del croquis, donde va el plano.
ALTO_CROQUIS = 5.3 * cm
MARGEN_CROQUIS = 0.1 * cm
# Lo menos que se achica el croquis para que las firmas entren en la hoja.
MINIMO_CROQUIS = 2.5 * cm
# Más que esto no es la foto de un plano.
MAX_BYTES_PLANO = 15 * 1024 * 1024

TRIPODE = '*076400'

# Partidas que no van como renglón en los trabajos realizados (pedido del
# usuario, 2026-12-18): la acometida subterránea ya la cuentan las conexiones
# y los pisos, el «Se reparó ...» de cada paño con sus medidas.
SIN_RENGLON = {'*070804', '*073800', '*073801', '*073802', '*073803'}
# El alquiler del martillo demoledor y del grupo electrógeno: en su lugar va
# una sola frase.
EQUIPOS_DE_ROTURA = {'*010010', '*010011'}
# El tramo cambiado de la matriz: va con sus fases y metros, del plano.
CAMBIO_DE_MATRIZ = {'*070203', '*070204'}
TRAMO_DE_MATRIZ = 'P'
ROTOMARTILLO = 'Se utilizó rotomartillo y grupo electrógeno'

_base = ParagraphStyle('base', fontName='Helvetica', fontSize=7.5, leading=9)
_neg = ParagraphStyle('neg', parent=_base, fontName='Helvetica-Bold')
_cen = ParagraphStyle('cen', parent=_base, alignment=1)
_cen_neg = ParagraphStyle('cenneg', parent=_neg, alignment=1)
# La descripción del material, un poco más chica: así la del catálogo entra
# en un renglón.
_descripcion_material = ParagraphStyle('descmat', parent=_base, fontSize=6.5,
                                       leading=7.8)
_titulo = ParagraphStyle('tit', parent=_base, fontName='Times-Roman',
                         fontSize=15, leading=18, alignment=1)
_numero = ParagraphStyle('num', parent=_neg, fontName='Times-Bold',
                         fontSize=11, leading=13, alignment=2,
                         textColor=colors.HexColor('#C0392B'))


def es_emergencia(sst):
    """Si la SST es de una actividad de emergencia (las conexiones aéreas y
    subterráneas por emergencia)."""
    return bool(sst.actividad_id
                and 'emergencia' in normalizar(sst.actividad.nombre))


def unidad_del_material(descripcion):
    """La unidad que lleva el material en el formato. El catálogo de
    materiales no la guarda: el cable va por metro, la cinta por rollo y lo
    demás por unidad, como vienen impresas en el papel."""
    texto = normalizar(descripcion)
    if texto.startswith('cable') or ' cable ' in f' {texto} ':
        return 'M'
    if 'cinta' in texto:
        return 'RO'
    return 'UN'


def es_cable(descripcion):
    return unidad_del_material(descripcion) == 'M'


_PANOS = {
    'vereda': 'vereda', 'afirmado': 'afirmado', 'locetas': 'piso especial',
    'grass': 'grass', 'asfalto': 'asfalto', 'pista': 'pista',
}


def _de_hora_a_hora(elementos, horas):
    """' de 09:00 a 09:30', para que en TECSUR vean qué horas se consideran
    (pedido del usuario, 2026-12-29). Vacío si no se anotaron o si no son las
    que se cobran: no se escribe un horario que no cuadre con las horas."""
    tramo = atencion.horas_del_rotomartillo(elementos)
    if tramo is None or abs(tramo[2] - horas) > Decimal('0.01'):
        return ''
    return f' de {tramo[0]} a {tramo[1]}'


def _cambios_de_matriz(elementos):
    """'Se cambió 1 fase de la matriz NYY 3-1x10: 1 m', por cada tramo de
    matriz cambiado del plano (pedido del usuario, 2026-12-29)."""
    lineas = []
    for e in elementos or []:
        if not (isinstance(e, dict) and e.get('tipo') == 'cable'
                and e.get('estado') == TRAMO_DE_MATRIZ):
            continue
        metros = Decimal(str(e.get('metros') or 0))
        if metros <= 0:
            continue
        fases = int(e.get('fases') or 0)
        que = {0: 'Se cambió un tramo', 1: 'Se cambió 1 fase'}.get(
            fases, f'Se cambiaron {fases} fases')
        cable = str(e.get('descripcion') or '').strip()
        lineas.append(f'{que} de la matriz {cable}'.strip()
                      + f': {numero(metros)} m')
    return lineas


def _lineas_de_trabajo(liquidado):
    """Lo que se hizo, renglón por renglón: cada partida cobrada con su
    cantidad, cada paño del plano con sus medidas y lo escrito al liquidar."""
    lineas = []
    elementos = liquidado.elementos_plano
    m = atencion.motivo(elementos)
    if m == atencion.INDEBIDO:
        texto = atencion.comentario(elementos)
        lineas.append(f'Viaje indebido: {texto}' if texto else 'Viaje indebido')
    elif m == atencion.DERIVADO:
        lineas.append('Se avanzó el trabajo y se derivó a una cuadrilla mayor')
    lineas.extend(comentarios_del_plano(elementos))
    # El martillo y el grupo van juntos (el grupo mueve el martillo): un solo
    # renglón con el tiempo, en el lugar de la primera de las dos.
    horas = max((p.cantidad for p in liquidado.partidas
                 if p.codigo in EQUIPOS_DE_ROTURA), default=0)
    rotomartillo = False
    # Solo si se cobró; sin el tramo en el plano, va la partida como las demás.
    matriz = (_cambios_de_matriz(elementos)
              if any(p.codigo in CAMBIO_DE_MATRIZ for p in liquidado.partidas)
              else [])
    lineas.extend(matriz)
    for p in liquidado.partidas:
        if p.codigo in SIN_RENGLON:
            continue
        if matriz and p.codigo in CAMBIO_DE_MATRIZ:
            continue
        if p.codigo in EQUIPOS_DE_ROTURA:
            if not rotomartillo:
                lineas.append(f'{ROTOMARTILLO}{_de_hora_a_hora(elementos, horas)}'
                              f' ({numero(horas)} h)')
                rotomartillo = True
            continue
        lineas.append(f'{sin_cuadrilla(p.descripcion)} ({numero(p.cantidad)})')
    for pano in liquidado.plano('vereda'):
        largo = Decimal(str(pano.get('largo') or 0))
        ancho = Decimal(str(pano.get('ancho') or 0))
        if largo <= 0 or ancho <= 0:
            continue
        que = _PANOS.get(pano.get('pano') or 'vereda', 'vereda')
        espesor = pano.get('espesor')
        de = f' de {numero(Decimal(str(espesor)))} cm' if espesor and que == 'vereda' else ''
        # Lo que el paño tiene dentro (postes, tapas, muretes) no se repara.
        descuento = Decimal(str(descuento_del_pano(pano)))
        area = max(largo * ancho - descuento, Decimal('0'))
        menos = f' - {numero(descuento)}' if descuento > 0 else ''
        lineas.append(f'Se reparó {que}{de}: {numero(largo)} x {numero(ancho)}'
                      f'{menos} = {numero(area)} m²')
    lineas.extend(liquidado.conexiones)
    return lineas


# La *076400 del catálogo dice "... con cuadrilla de inaccesible": en la
# emergencia la hace el encargado, no esa cuadrilla (pedido del usuario,
# 2026-12-16). En el reporte se quita; el catálogo queda como está.
_CUADRILLA = re.compile(r'\s*con\s+cuadrilla\s+de\s+inaccesible', re.IGNORECASE)


def sin_cuadrilla(descripcion):
    return _CUADRILLA.sub('', str(descripcion or '')).strip()


def comentarios_del_plano(elementos):
    """Lo escrito en las cajas de texto (figura Comentario) del plano, de
    arriba abajo: va en la descripción de los trabajos realizados (pedido del
    usuario, 2026-12-16). El motivo del viaje indebido también es una caja de
    texto, pero ya va en su propio renglón: no se repite."""
    motivo = (atencion.comentario(elementos)
              if atencion.motivo(elementos) == atencion.INDEBIDO else '')
    cajas = [e for e in elementos or []
             if isinstance(e, dict) and e.get('assetId') == 'comentario'
             and str(e.get('codigo') or '').strip()]
    cajas.sort(key=lambda e: (e.get('y') or 0, e.get('x') or 0))
    textos = []
    for e in cajas:
        texto = ' '.join(str(e['codigo']).split())
        if texto and texto != ' '.join(motivo.split()):
            textos.append(texto)
    return textos


def _codigos(elementos, es_de):
    """Los números escritos en las figuras del plano que cumplen `es_de`, sin
    repetir y en el orden en que se dibujaron."""
    vistos = []
    for e in elementos or []:
        if isinstance(e, dict) and es_de(str(e.get('assetId') or '')):
            codigo = ' '.join(str(e.get('codigo') or '').split())
            if codigo and codigo not in vistos:
                vistos.append(codigo)
    return vistos


def suministros_intervenidos(liquidado):
    """Los números de los cuadros «SUM» del plano; sin ellos, el de la SST."""
    return (_codigos(liquidado.elementos_plano, lambda a: a == 'suministro')
            or [p for p in liquidado.postes if p])


def datos_de_la_atencion(sst, liquidado):
    """La INC, el poste y el suministro (si los hay) y las horas de
    asignación, inicio, puesta en servicio y retirada: van al comienzo del
    cuaderno de obra de la emergencia (pedido del usuario, 2026-12-17)."""
    elementos = liquidado.elementos_plano
    lineas = []
    if sst.incidencia:
        lineas.append(f'INC: {sst.incidencia}')
    postes = _codigos(elementos, lambda a: a.startswith('poste'))
    if postes:
        lineas.append(f'Poste: {", ".join(postes)}')
    # Los mismos de la casilla SUMINISTRO del reporte.
    suministros = suministros_intervenidos(liquidado)
    if suministros:
        lineas.append(f'Suministro: {", ".join(suministros)}')
    horas = atencion.horas_del_reporte(elementos)
    if not horas['inicio'] and sst.hora_ejecucion:
        horas['inicio'] = sst.hora_ejecucion.strftime('%H:%M')
    partes = [f'{nombre}: {horas[clave]}' for clave, nombre in (
        ('asignacion', 'H. asignación'), ('inicio', 'H. inicio'),
        ('servicio', 'Puesta en servicio'), ('retirada', 'H. retirada'))
        if horas[clave]]
    if partes:
        lineas.append(' · '.join(partes))
    return lineas


def lineas_de_emergencia(liquidado, sst=None):
    """El cuerpo del cuaderno de obra de una emergencia: la frase de siempre,
    los datos de la atención y el mismo resumen de trabajos realizados del
    reporte de campo (pedido del usuario, 2026-12-16), no la redacción de
    cabria."""
    datos = datos_de_la_atencion(sst, liquidado) if sst is not None else []
    return [FRASE_CUADERNO] + datos + _lineas_de_trabajo(liquidado)


def datos_del_reporte(sst, liquidado, numero_reporte='', ipc='', unidad=''):
    """Lo que va en cada casilla. `liquidado` es lo que junta
    `cuaderno_obra.reunir`; `ipc` el número del IPC de la SST y `unidad` la
    placa del camión de quien liquidó."""
    materiales = [{
        'matricula': m.codigo,
        'descripcion': m.descripcion,
        'unidad': unidad_del_material(m.descripcion),
        'cantidad': numero(m.cantidad),
    } for m in liquidado.materiales]
    horas = atencion.horas_del_reporte(liquidado.elementos_plano)
    if not horas['inicio'] and sst.hora_ejecucion:
        horas['inicio'] = sst.hora_ejecucion.strftime('%H:%M')
    return {
        'numero': numero_reporte,
        # Sin SST todavía, el código es el provisional de la incidencia: la
        # casilla SST queda en blanco y la INC va en la suya.
        'sst': '' if es_provisional(sst.codigo) else (sst.codigo or sst.sst),
        'inc': sst.incidencia,
        'fecha': (sst.fecha_ejecucion.strftime('%d/%m/%Y')
                  if sst.fecha_ejecucion else ''),
        'descripcion': liquidado.actividad,
        'direccion': sst.distrito,
        'suministro': ', '.join(suministros_intervenidos(liquidado)),
        'h_inicio': horas['inicio'],
        'h_asignacion': horas['asignacion'],
        'h_llegada': horas['llegada'],
        'h_servicio': horas['servicio'],
        'h_termino': horas['termino'],
        'h_retirada': horas['retirada'],
        'trabajos': _lineas_de_trabajo(liquidado),
        'materiales': materiales,
        'cables': [m for m in materiales if m['unidad'] == 'M'],
        'ipc': ipc,
        'tripode': 'SI' if liquidado.partida(TRIPODE) > 0 else '',
        'capataz': liquidado.capataz,
        'rubrica': rubrica_de(liquidado.capataz_email),
        'unidad': unidad,
    }


# ── PDF ──────────────────────────────────────────────────────────────────────
def _p(texto, estilo=_base):
    return Paragraph(str(texto or ''), estilo)


def _grilla(t, extra=()):
    t.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 1.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
        ('LEFTPADDING', (0, 0), (-1, -1), 2),
        ('RIGHTPADDING', (0, 0), (-1, -1), 2),
        *extra,
    ]))
    return t


def _cabecera(d):
    logo = (Image(str(LOGO), width=4 * cm, height=4 * cm * 71 / 244)
            if LOGO.exists() else '')
    t = Table([[logo, _p('REPORTE DE CAMPO PARA TRABAJOS DE EMERGENCIA', _titulo),
                _p(f'N° {d["numero"]}', _numero)]],
              colWidths=[4.3 * cm, ANCHO - 7.3 * cm, 3 * cm])
    t.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE')]))
    return t


def _encabezado(d):
    n = _neg
    filas = [
        [_p('SST', n), _p(d['sst']), _p('INC', n), _p(d['inc']), _p('FECHA', n), _p(d['fecha']),
         _p('H. ASIGN.', n), _p(d.get('h_asignacion')), _p('H. TERMINO', n), _p(d.get('h_termino'))],
        [_p('DESCRIPCIÓN', n), _p(d['descripcion']), '', '', '', '',
         _p('H. LLEGADA', n), _p(d.get('h_llegada')), _p('H. RETIRADA', n), _p(d.get('h_retirada'))],
        [_p('DIRECCIÓN', n), _p(d['direccion']), '', '', '', '',
         _p('H. INICIO', n), _p(d['h_inicio']), _p('PEDIDO MAT.', n), ''],
        [_p('SED', n), '', _p('LLAVE', n), _p('Ap', n), _p('SUMINISTRO', n),
         _p(d['suministro']), _p('P. EN SERV.', n), _p(d.get('h_servicio')), _p('LLEG. MAT.', n), ''],
    ]
    anchos = [2.2, 2.6, 1.3, 1.9, 1.9, 2.6, 1.9, 1.2, 1.9, 1.1]
    escala = ANCHO / (sum(anchos) * cm)
    return _grilla(Table(filas, colWidths=[a * cm * escala for a in anchos]), [
        ('SPAN', (1, 1), (5, 1)),
        ('SPAN', (1, 2), (5, 2)),
    ])


def _renglones_de_trabajo(lineas):
    """Cada texto partido en renglones que entren en la casilla, con su número
    solo en el primero: el renglón tiene alto fijo y un comentario largo se
    saldría de la grilla."""
    ancho = ANCHO - 0.9 * cm - 8
    renglones = []
    for i, texto in enumerate(lineas, start=1):
        partes = simpleSplit(str(texto), _base.fontName, _base.fontSize,
                             ancho) or ['']
        for k, parte in enumerate(partes):
            renglones.append((i if k == 0 else '', escape(parte)))
    return renglones


def _trabajos(d):
    renglones = _renglones_de_trabajo(d['trabajos'])
    siguiente = len(d['trabajos']) + 1
    total = _renglones(len(renglones))
    while len(renglones) < total:
        renglones.append((siguiente, ''))
        siguiente += 1
    filas = [[_p('IT', _cen_neg), _p('DESCRIPCIÓN DE LOS TRABAJOS REALIZADOS', _cen_neg)]]
    filas += [[_p(i), _p(texto)] for i, texto in renglones]
    return _grilla(Table(filas, colWidths=[0.9 * cm, ANCHO - 0.9 * cm],
                         rowHeights=RENGLON))


def _materiales(d):
    items = list(d['materiales'])
    items += [None] * (_renglones(len(items)) - len(items))
    filas = [[_p('IT', _cen_neg), _p('MATRÍCULA', _cen_neg),
              _p('DESCRIPCIÓN DE LOS MATERIALES INSTALADOS', _cen_neg),
              _p('UN', _cen_neg), _p('CANT.', _cen_neg)]]
    # La descripción del catálogo es larga: su columna se lleva todo lo que
    # sobra y, si aun así no entra, el renglón crece para que quepa entera
    # (pedido del usuario, 2026-12-17).
    anchos = [0.8 * cm, 1.9 * cm, None, 0.9 * cm, 1.3 * cm]
    anchos[2] = ANCHO - sum(a for a in anchos if a)
    altos = [None]
    for i, m in enumerate(items, start=1):
        if m is None:
            filas.append([_p(i), '', '', '', ''])
            altos.append(RENGLON)
        else:
            descripcion = escape(str(m['descripcion']))
            filas.append([_p(i), _p(m['matricula']),
                          _p(descripcion, _descripcion_material),
                          _p(m['unidad'], _cen), _p(m['cantidad'], _cen)])
            lineas = len(simpleSplit(
                str(m['descripcion']), _descripcion_material.fontName,
                _descripcion_material.fontSize, anchos[2] - 4)) or 1
            altos.append(max(RENGLON,
                             lineas * _descripcion_material.leading + 3))
    return _grilla(Table(filas, colWidths=anchos, rowHeights=altos))


def _cables(d):
    cables = list(d['cables']) or [None]
    filas = [
        [_p('IT', _cen_neg), _p('MATRÍCULA', _cen_neg), _p('CABLES INSTALADOS', _cen_neg),
         _p('EXTREMO 1', _cen_neg), '', _p('EXTREMO 2', _cen_neg), '',
         _p('UN', _cen_neg), _p('CANT.', _cen_neg)],
        ['', '', '', _p('NÚMERO (m)', _cen_neg), _p('RETAZO (cm)', _cen_neg),
         _p('NÚMERO (m)', _cen_neg), _p('RETAZO (cm)', _cen_neg), '', ''],
    ]
    for i, c in enumerate(cables, start=1):
        if c is None:
            filas.append([_p(i), '', '', '', '', '', '', _p('M', _cen), ''])
        else:
            filas.append([_p(i), _p(c['matricula']),
                          _p(escape(str(c['descripcion'])), _descripcion_material),
                          '', '', '', '', _p('M', _cen), _p(c['cantidad'], _cen)])
    # La descripción del cable con más ancho y la letra chica, como en los
    # materiales: si no, cada cable ocupa tres renglones y las firmas se van
    # a otra hoja.
    return _grilla(Table(filas, colWidths=[
        0.8 * cm, 1.9 * cm, ANCHO - 11.9 * cm, 1.7 * cm, 1.7 * cm, 1.7 * cm,
        1.7 * cm, 0.9 * cm, 1.5 * cm]), [
        ('SPAN', (3, 0), (4, 0)), ('SPAN', (5, 0), (6, 0)),
        ('SPAN', (0, 0), (0, 1)), ('SPAN', (1, 0), (1, 1)),
        ('SPAN', (2, 0), (2, 1)), ('SPAN', (7, 0), (7, 1)),
        ('SPAN', (8, 0), (8, 1)),
    ])


def _cierre(d):
    """Las casillas sueltas de abajo: vale, IPC, fotos, trípode, postes y si
    el trabajo quedó definitivo o provisional (eso se marca a mano)."""
    n = _neg
    filas = [
        [_p('VALE RECUPERO', n), '', _p('IPC', n), _p(d['ipc']),
         _p('TRIPODE', n), _p(d['tripode'], _cen), _p('TRABAJO DEFINIT.', n), _p('SI', _cen)],
        [_p('BOLETA VEREDA', n), '', _p('N° FOTOS', n), '',
         _p('POSTES', n), '', _p('TRABAJO PROVIS.', n), _p('NO', _cen)],
    ]
    anchos = [2.4, 2.2, 1.8, 2.2, 1.7, 2.2, 2.8, 1.5]
    escala = ANCHO / (sum(anchos) * cm)
    return _grilla(Table(filas, colWidths=[a * cm * escala for a in anchos]))


def imagen_del_plano(datos):
    """La imagen del plano que mandó la app, lista para el PDF, o None si
    no llegó o no es una imagen: el reporte sale igual, con el recuadro en
    blanco para dibujarlo a mano."""
    if not datos or len(datos) > MAX_BYTES_PLANO:
        return None
    from PIL import Image as Imagen
    try:
        with Imagen.open(io.BytesIO(datos)) as im:
            im.verify()
            tamano = im.size
        return datos, tamano
    except Exception:
        return None


def _croquis(plano, alto_croquis=ALTO_CROQUIS):
    """El plano dentro del recuadro, lo más grande que entre sin
    deformarse, centrado."""
    if plano is None:
        return ''
    datos, (ancho, alto) = plano
    caja_ancho = ANCHO - 2 * MARGEN_CROQUIS
    caja_alto = alto_croquis - 2 * MARGEN_CROQUIS
    escala = min(caja_ancho / ancho, caja_alto / alto)
    return Image(io.BytesIO(datos), width=ancho * escala,
                 height=alto * escala)


def _nota_y_croquis(plano=None, alto_croquis=ALTO_CROQUIS):
    nota = _p('<b>NOTA:</b><br/>ADJUNTAR TODAS LAS GUÍAS DE REMISIÓN DEL MATERIAL '
              'PROPORCIONADO POR TECSUR Y LUZ DEL SUR<br/>LAS FOTOS SON '
              'OBLIGATORIAS EN TODOS LOS CASOS (ANTES, DURANTE Y DESPUÉS).',
              ParagraphStyle('nota', parent=_neg, fontSize=6.5, leading=8))
    t = Table([[nota], [_croquis(plano, alto_croquis)]], colWidths=[ANCHO],
              rowHeights=[None, alto_croquis])
    t.setStyle(TableStyle([('BOX', (0, 0), (-1, -1), 0.5, colors.black),
                           ('LINEBELOW', (0, 0), (-1, 0), 0.5, colors.black),
                           ('ALIGN', (0, 1), (0, 1), 'CENTER'),
                           ('VALIGN', (0, 1), (0, 1), 'MIDDLE'),
                           ('TOPPADDING', (0, 1), (0, 1), 0),
                           ('BOTTOMPADDING', (0, 1), (0, 1), 0)]))
    return t


def _firmas(d):
    nombres = ['', '', d['capataz'], '', d['unidad']]
    rotulos = ['TCO TECSUR', 'LIQUIDADOR', 'CAPATAZ', 'CUADRILLA', 'UNIDAD']
    anchos = [3.7, 3.7, 3.7, 3, 2.1]
    escala = ANCHO / (sum(anchos) * cm)
    arriba = [_p(x, _cen) for x in nombres]
    # La rúbrica de quien liquidó, si tiene, encima de su nombre.
    if d.get('rubrica'):
        from .rubricas import medidas
        ancho, alto = medidas(d['rubrica'], anchos[2] * cm * escala - 8,
                              0.75 * cm)
        arriba[2] = [Image(str(d['rubrica']), width=ancho, height=alto),
                     arriba[2]]
    t = Table([arriba, [_p(x, _cen) for x in rotulos]],
              colWidths=[a * cm * escala for a in anchos],
              rowHeights=[1.1 * cm, None])
    t.setStyle(TableStyle([
        ('GRID', (0, 1), (-1, 1), 0.5, colors.black),
        ('VALIGN', (0, 0), (-1, 0), 'BOTTOM'),
    ]))
    return t


def generar_pdf_emergencia(d, plano=None):
    """El PDF del reporte. `plano`, la imagen de `imagen_del_plano`, va en
    el recuadro del croquis; sin ella el recuadro sale en blanco."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=1.2 * cm,
                            rightMargin=1.2 * cm, topMargin=0.9 * cm,
                            bottomMargin=0.9 * cm,
                            title=f'Reporte de emergencia SST {d["sst"]}')
    hueco = Spacer(1, 0.18 * cm)
    antes = [
        _cabecera(d), hueco, _encabezado(d), hueco, _trabajos(d), hueco,
        _materiales(d), hueco, _cables(d), hueco, _cierre(d), hueco,
    ]
    firmas = _firmas(d)
    # El croquis se lleva todo lo que quede de la hoja: el plano se ve más
    # grande (pedido del usuario, 2026-12-17) y las firmas no se van a otra
    # hoja cuando hay muchos materiales o cables. Nunca menos de
    # MINIMO_CROQUIS.
    libre = doc.height - sum(
        f.wrap(doc.width, doc.height)[1] for f in [*antes, hueco, firmas])
    # 12 pt del relleno del marco de la página y un poco de holgura.
    libre -= _nota_y_croquis(None, 0).wrap(doc.width, doc.height)[1] + 16
    alto_croquis = max(MINIMO_CROQUIS, libre)
    doc.build([*antes, _nota_y_croquis(plano, alto_croquis), hueco, firmas])
    return buffer.getvalue()
