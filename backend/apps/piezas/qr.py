from io import BytesIO

import qrcode
from qrcode.constants import ERROR_CORRECT_M


def generar_qr_png(url):
    """PNG (bytes) con el QR de `url`. Lo usan la API y el portal web."""
    imagen = qrcode.make(url, error_correction=ERROR_CORRECT_M, box_size=10, border=2)
    salida = BytesIO()
    imagen.save(salida)
    return salida.getvalue()
