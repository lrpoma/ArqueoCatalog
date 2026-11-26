"""Decoradores de acceso del portal web (los permisos reales viven en el backend, no en la UI)."""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.nucleo.permisos import ROLES_DE_CAMPO
from apps.usuarios.models import Usuario


def _con_sesion(vista):
    @wraps(vista)
    def envuelta(request, *args, **kwargs):
        usuario = request.user
        if not usuario.is_authenticated:
            return redirect_to_login(request.get_full_path(), reverse("acceso"))
        if not (usuario.is_active and usuario.rol in ROLES_DE_CAMPO):
            raise PermissionDenied
        return vista(request, *args, **kwargs)

    return envuelta


def personal(vista):
    """Consulta: solo GET, para administrador o investigador con sesión."""
    return require_http_methods(["GET", "HEAD"])(_con_sesion(vista))


def personal_escritura(vista):
    """Formularios: GET para mostrarlos y POST para guardarlos."""
    return require_http_methods(["GET", "HEAD", "POST"])(_con_sesion(vista))


def accion_post(vista):
    """Acciones sin pantalla propia (subir foto, desactivar): solo POST."""
    return require_http_methods(["POST"])(_con_sesion(vista))


def solo_administrador(vista):
    """DELETE lógico: solo el rol Administrador, igual que en la API."""

    @wraps(vista)
    def envuelta(request, *args, **kwargs):
        if request.user.rol != Usuario.Rol.ADMINISTRADOR:
            raise PermissionDenied
        return vista(request, *args, **kwargs)

    return envuelta
