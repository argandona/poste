"""Los colores con que se reconocen los conectores de cuña reforzados CU-CU
(UDC), del «cuadro de conectores por colores» que dio el usuario (2026-12-31).

La app los muestra en sus listas (`lib/core/colores_conectores.dart`: la tabla
va igual en los dos lados). Aquí se agregan solo al escribir los documentos: la
descripción del catálogo no se toca.
"""
from xml.sax.saxutils import escape

COLORES = {
    '5411050': ('Gris', 'Gris'),
    '5411052': ('Verde', 'Verde'),
    '5411054': ('Rojo', 'Rojo'),
    '5411056': ('Azul', 'Azul'),
    '5411058': ('Amarillo', 'Amarillo'),
    '5411060': ('Blanco', 'Azul'),
    '5411062': ('Blanco', 'Rojo'),
    '5411063': ('Blanco', 'Verde'),
    '5411064': ('Lila', 'Lila'),
    '5411066': ('Naranja', 'Naranja'),
    '5411068': ('Marrón', 'Marrón'),
    '5411070': ('Blanco', 'Blanco'),
    '5411072': ('Lila', 'Azul'),
    '5411074': ('Naranja', 'Azul'),
    '5411076': ('Marrón', 'Azul'),
    '5411078': ('Blanco', 'Azul'),
}

# Para leerse sobre papel blanco: el amarillo va oscuro y el blanco, en negro.
TINTAS = {
    'Amarillo': 'A67C00',
    'Azul': '0B3D91',
    'Blanco': '000000',
    'Gris': '6E6E6E',
    'Lila': 'A000C8',
    'Marrón': '8B4513',
    'Naranja': 'D35400',
    'Rojo': 'D00000',
    'Verde': '008A00',
}


def colores_de(matricula):
    return COLORES.get(str(matricula or '').strip(), ())


def para_pdf(matricula, descripcion):
    """La descripción para un Paragraph, ya escapada, con sus colores."""
    texto = escape(str(descripcion or ''))
    colores = colores_de(matricula)
    if not colores:
        return texto
    return f'{texto} <b>' + '-'.join(
        f'<font color="#{TINTAS[c]}">{c}</font>' for c in colores) + '</b>'


def para_excel(matricula, descripcion, fuente):
    """La descripción para una celda, con sus colores. `fuente` es la de la
    celda: lo escrito en color sigue con su letra y su tamaño."""
    colores = colores_de(matricula)
    if not colores:
        return descripcion
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont

    def tinta(color=None):
        return InlineFont(rFont=fuente.name, sz=fuente.sz, b=True, color=color)

    partes = [f'{descripcion or ""}  ']
    for i, c in enumerate(colores):
        if i:
            partes.append(TextBlock(tinta(), '-'))
        partes.append(TextBlock(tinta(TINTAS[c]), c))
    return CellRichText(*partes)
