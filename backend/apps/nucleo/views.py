from django.conf import settings
from django.db import connection
from django.http import FileResponse, Http404, JsonResponse
from django.views.generic import TemplateView


def health(request):
    """Estado del servicio, incluida la conexión a la base de datos."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"estado": "ok"})


def descargar_apk(request):
    """Instalador de la app (anónimo). 404 si aún no se subió el archivo al volumen."""
    ruta = settings.APK_PATH
    if not ruta.is_file():
        raise Http404("El instalador aún no está disponible.")
    return FileResponse(
        ruta.open("rb"),
        as_attachment=True,
        filename="ArqueoCatalog.apk",
        content_type="application/vnd.android.package-archive",
    )


class Inicio(TemplateView):
    """Portada pública: presenta el sistema y lleva al login o a la descarga de la app."""

    template_name = "nucleo/inicio.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["apk_disponible"] = settings.APK_PATH.is_file()
        return contexto
