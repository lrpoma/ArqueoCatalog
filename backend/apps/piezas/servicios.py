from django.db import transaction

from .models import Fotografia


def guardar_fotografia(pieza, foto, miniatura):
    """Crea la fotografía; la primera de la pieza queda como principal.

    `foto` y `miniatura` salen de `imagenes.procesar_fotografia`. Lo usan la API y el portal web.
    """
    with transaction.atomic():
        es_primera = not pieza.fotografias.select_for_update().exists()
        return Fotografia.objects.create(
            pieza=pieza, archivo=foto, miniatura=miniatura, principal=es_primera
        )
