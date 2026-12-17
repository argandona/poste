"""Rúbricas de quienes liquidan: una imagen con su firma que va sobre la raya
de los formatos (cuaderno de obra, cuaderno de reforzamiento y reporte de
emergencia), solo en las SST que esa persona liquidó.

La primera la pidió el usuario el 2026-12-17 para Jhon Contreras. Para sumar
otra: poner el PNG (fondo transparente) en core/data/rubricas/ y su correo
aquí.
"""
from pathlib import Path

CARPETA = Path(__file__).resolve().parent / 'data' / 'rubricas'

RUBRICAS = {
    'jcontreras@encossa.com': 'jcontreras.png',
}


def rubrica_de(email):
    """La imagen de la rúbrica de ese usuario, o None si no tiene."""
    archivo = RUBRICAS.get((email or '').strip().lower())
    if not archivo:
        return None
    ruta = CARPETA / archivo
    return ruta if ruta.exists() else None


def medidas(ruta, ancho_max, alto_max):
    """Ancho y alto para dibujarla sin deformarla dentro de ese espacio."""
    from PIL import Image
    with Image.open(ruta) as im:
        w, h = im.size
    escala = min(ancho_max / w, alto_max / h)
    return w * escala, h * escala
