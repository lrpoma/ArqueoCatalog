from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from apps.nucleo.views import Inicio
from apps.portal.views import Acceso, salir

urlpatterns = [
    path("", Inicio.as_view(), name="inicio"),
    path("acceso/", Acceso.as_view(), name="acceso"),
    path("salir/", salir, name="salir"),
    # Un solo login: el del admin de Django redirige al formulario común (conserva ?next=).
    path("admin/login/", RedirectView.as_view(pattern_name="acceso", query_string=True)),
    path("admin/", admin.site.urls),
    path("portal/", include("apps.portal.urls")),
    path("api/v1/", include("apps.nucleo.urls")),
    path("api/v1/", include("apps.usuarios.urls")),
    path("api/v1/", include("apps.catalogos.urls")),
    path("api/v1/", include("apps.yacimientos.urls")),
    path("api/v1/", include("apps.piezas.urls")),
]
