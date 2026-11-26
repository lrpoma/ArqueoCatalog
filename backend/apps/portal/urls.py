from django.urls import path

from . import views
from . import views_escritura as escritura

app_name = "portal"

urlpatterns = [
    path("", views.resumen, name="resumen"),
    path("yacimientos/", views.yacimientos, name="yacimientos"),
    path("yacimientos/nuevo/", escritura.yacimiento_form, name="yacimiento-nuevo"),
    path("yacimientos/<int:pk>/", views.yacimiento, name="yacimiento"),
    path("yacimientos/<int:pk>/editar/", escritura.yacimiento_form, name="yacimiento-editar"),
    path(
        "yacimientos/<int:pk>/desactivar/",
        escritura.yacimiento_desactivar,
        name="yacimiento-desactivar",
    ),
    path("yacimientos/<int:yacimiento_pk>/capas/nueva/", escritura.capa_form, name="capa-nueva"),
    path("yacimientos/<int:yacimiento_pk>/capas/<int:pk>/", views.capa, name="capa"),
    path(
        "yacimientos/<int:yacimiento_pk>/capas/<int:pk>/editar/",
        escritura.capa_form,
        name="capa-editar",
    ),
    path(
        "yacimientos/<int:yacimiento_pk>/capas/<int:pk>/desactivar/",
        escritura.capa_desactivar,
        name="capa-desactivar",
    ),
    path("piezas/", views.piezas, name="piezas"),
    path("piezas/nueva/", escritura.pieza_form, name="pieza-nueva"),
    path("piezas/<int:pk>/", views.pieza, name="pieza"),
    path("piezas/<int:pk>/editar/", escritura.pieza_form, name="pieza-editar"),
    path("piezas/<int:pk>/desactivar/", escritura.pieza_desactivar, name="pieza-desactivar"),
    path("piezas/<int:pk>/fotos/", escritura.pieza_foto, name="pieza-foto"),
    path("piezas/<int:pk>/historial/", views.pieza_historial, name="historial"),
    path("piezas/<int:pk>/qr/", views.pieza_qr, name="qr"),
    path("catalogos/", views.catalogos, name="catalogos"),
    path("perfil/", views.perfil, name="perfil"),
]
