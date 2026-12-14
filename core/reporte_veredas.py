"""Reporte de veredas: cada paño reparado, con su SST, la fecha y las medidas.

Lo pidió el usuario el 2026-12-12. Junta los paños de dos lados, que son los
dos lugares donde la app los guarda:
- los rectángulos de vereda del plano de la SST (con su espesor, y en
  Calidad de producto también piso, grass, asfalto, pista y afirmado);
- los paños que se miden al liquidar el reforzamiento de poste
  (`LiquidacionSuministro.medidas['panos']`).

Una fila por paño, con el área como fórmula para que se pueda corregir una
medida en el Excel y el total se rehaga.
"""
import io
from decimal import Decimal

from django.db.models import Q
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# Lo que dice cada paño del plano.
_DEL_PLANO = {
    'vereda': 'Vereda', 'afirmado': 'Solo afirmado',
    'locetas': 'Piso especial', 'grass': 'Grass',
    'asfalto': 'Asfalto', 'pista': 'Pista',
}

# Los paños medidos al liquidar: clave -> (qué es, espesor en cm).
_MEDIDOS = {
    'vereda_10': ('Vereda', 10), 'vereda_15': ('Vereda', 15),
    'vereda_20': ('Vereda', 20), 'pista': ('Pista', None),
    'asfalto': ('Asfalto', None), 'piso_especial': ('Piso especial', None),
    'grass': ('Grass', None),
}

COLUMNAS = [
    ('SST', 12), ('Fecha', 11), ('Actividad', 34), ('Distrito', 18),
    ('Ejecutó', 24), ('Paño', 14), ('Espesor (cm)', 12), ('Largo (m)', 10),
    ('Ancho (m)', 10), ('Área (m²)', 10),
]


def _num(valor):
    try:
        return float(Decimal(str(valor)))
    except Exception:
        return 0.0


def panos_de_la_sst(elementos_plano, liquidaciones):
    """Los paños de una SST: los del plano primero, después los medidos al
    liquidar. Cada uno es (paño, espesor, largo, ancho). Se saltan los que no
    tienen medida: sin largo y ancho no hay vereda que reportar."""
    panos = []
    for e in elementos_plano or []:
        if e.get('tipo') != 'vereda':
            continue
        largo, ancho = _num(e.get('largo')), _num(e.get('ancho'))
        if largo <= 0 or ancho <= 0:
            continue
        que = _DEL_PLANO.get(e.get('pano') or 'vereda', 'Vereda')
        espesor = e.get('espesor') if que == 'Vereda' else None
        panos.append((que, _num(espesor) if espesor else None, largo, ancho))
    for liq in liquidaciones:
        for clave, filas in ((liq.medidas or {}).get('panos') or {}).items():
            que, espesor = _MEDIDOS.get(clave, (clave.replace('_', ' ').capitalize(), None))
            for fila in filas if isinstance(filas, list) else []:
                if not (isinstance(fila, (list, tuple)) and len(fila) >= 2):
                    continue
                largo, ancho = _num(fila[0]), _num(fila[1])
                if largo > 0 and ancho > 0:
                    panos.append((que, espesor, largo, ancho))
    return panos


def reunir_veredas(ssts):
    """Las filas del reporte para estas SST, en orden de fecha y SST."""
    from .models import LiquidacionSuministro, PlanoSST

    filas = []
    for sst in ssts:
        codigo = sst.codigo or sst.sst
        filtro = Q(suministro__sst_suministros__sst=sst)
        if codigo:
            filtro |= Q(sst_externo=codigo)
        liquidaciones = list(LiquidacionSuministro.objects.filter(filtro)
                             .select_related('usuario').distinct()
                             .order_by('id_liquidacion'))
        plano = (PlanoSST.objects.filter(empresa_id=sst.empresa_id,
                                         sst_codigo=codigo).first()
                 if codigo else None)
        panos = panos_de_la_sst(plano.elementos if plano else [], liquidaciones)
        if not panos:
            continue
        quien = liquidaciones[-1].usuario.nombre if liquidaciones else ''
        for que, espesor, largo, ancho in panos:
            filas.append({
                'sst': codigo, 'fecha': sst.fecha_ejecucion,
                'actividad': sst.actividad.nombre if sst.actividad_id else '',
                'distrito': sst.distrito, 'ejecuto': quien, 'pano': que,
                'espesor': espesor, 'largo': largo, 'ancho': ancho,
            })
    return filas


def generar_excel_veredas(filas, titulo):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Veredas'
    delgada = Side(style='thin', color='999999')
    borde = Border(left=delgada, right=delgada, top=delgada, bottom=delgada)

    ws['A1'] = 'REPORTE DE VEREDAS'
    ws['A1'].font = Font(bold=True, size=13)
    ws['A2'] = titulo
    ws['A2'].font = Font(italic=True, color='555555')

    cab = 4
    for col, (nombre, ancho) in enumerate(COLUMNAS, start=1):
        celda = ws.cell(row=cab, column=col, value=nombre)
        celda.font = Font(bold=True, color='FFFFFF')
        celda.fill = PatternFill('solid', fgColor='1F4E78')
        celda.alignment = Alignment(horizontal='center', vertical='center',
                                    wrap_text=True)
        celda.border = borde
        ws.column_dimensions[get_column_letter(col)].width = ancho

    fila = cab
    for f in filas:
        fila += 1
        valores = [f['sst'], f['fecha'], f['actividad'], f['distrito'],
                   f['ejecuto'], f['pano'], f['espesor'], f['largo'],
                   f['ancho'], f'=H{fila}*I{fila}']
        for col, valor in enumerate(valores, start=1):
            celda = ws.cell(row=fila, column=col, value=valor)
            celda.border = borde
        ws.cell(row=fila, column=2).number_format = 'DD/MM/YYYY'
        for col in (8, 9, 10):
            ws.cell(row=fila, column=col).number_format = '0.00'

    total = fila + 1
    ws.cell(row=total, column=9, value='Total m²').font = Font(bold=True)
    celda = ws.cell(row=total, column=10,
                    value=f'=SUM(J{cab + 1}:J{fila})' if filas else 0)
    celda.font = Font(bold=True)
    celda.number_format = '0.00'

    ws.freeze_panes = ws.cell(row=cab + 1, column=1)
    if filas:
        ws.auto_filter.ref = f'A{cab}:{get_column_letter(len(COLUMNAS))}{fila}'

    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue()
