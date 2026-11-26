"""Portal web para el personal (investigador y administrador): login, consulta y filtros.

Aplica las mismas reglas de visibilidad que la API: yacimientos y capas activos y piezas
`visibles()`. Las altas, ediciones y desactivaciones viven en `views_escritura.py`.
"""

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView, LogoutView
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Count, F, Prefetch, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from apps.catalogos.models import Etiqueta, PeriodoCultural, TipoPieza
from apps.nucleo.permisos import ROLES_DE_CAMPO
from apps.nucleo.red import ip_del_cliente, url_absoluta
from apps.piezas.models import Fotografia, Pieza
from apps.piezas.qr import generar_qr_png
from apps.usuarios.models import Institucion, Usuario
from apps.yacimientos.models import CapaEstratigrafica, Yacimiento

from .permisos import personal

# --- Acceso -------------------------------------------------------------------------------------

INTENTOS_FALLIDOS_MAX = 10  # por minuto y por IP, igual que el login de la API
VENTANA_SEGUNDOS = 60


def destino_por_rol(usuario):
    """Administrador → panel de administración; investigador → portal."""
    if usuario.rol == Usuario.Rol.ADMINISTRADOR:
        return reverse("admin:index")
    return reverse("portal:resumen")


def _clave_intentos(request):
    return f"acceso-fallidos:{ip_del_cliente(request) or 'desconocida'}"


class FormularioAcceso(AuthenticationForm):
    error_messages = {
        "invalid_login": "Usuario o contraseña incorrectos. Revisa mayúsculas y espacios.",
        "inactive": "Esta cuenta está desactivada. Consulta al administrador.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        usuario, clave = self.fields["username"], self.fields["password"]
        usuario.label, clave.label = "Usuario", "Contraseña"
        usuario.widget.attrs.update(
            autofocus=True, autocomplete="username", autocapitalize="none", spellcheck="false"
        )
        clave.widget.attrs.update(autocomplete="current-password")

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.rol not in ROLES_DE_CAMPO:
            raise forms.ValidationError(self.error_messages["invalid_login"], code="invalid_login")


class Acceso(LoginView):
    """Un solo formulario de entrada. Enter envía (es un <form> con botón de envío)."""

    template_name = "portal/acceso.html"
    authentication_form = FormularioAcceso
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        if cache.get(_clave_intentos(request), 0) >= INTENTOS_FALLIDOS_MAX:
            contexto = self.get_context_data(form=self.get_form_class()(request=request))
            contexto["limitado"] = True
            return self.render_to_response(contexto, status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        clave = _clave_intentos(self.request)
        cache.add(clave, 0, VENTANA_SEGUNDOS)
        try:
            cache.incr(clave)
        except ValueError:  # expiró entre add e incr
            cache.set(clave, 1, VENTANA_SEGUNDOS)
        return super().form_invalid(form)

    def get_success_url(self):
        usuario = self.request.user
        siguiente = self.get_redirect_url()  # ya validada contra open redirect
        # /admin/ exige is_staff; si el investigador venía de ahí, no lo mandamos a un bucle.
        if siguiente and (usuario.is_staff or not siguiente.startswith("/admin/")):
            return siguiente
        return destino_por_rol(usuario)


salir = LogoutView.as_view(next_page="acceso")


# --- Protección y utilidades -----------------------------------------------------------------


def entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def paginar(request, queryset, por_pagina=12):
    return Paginator(queryset, por_pagina).get_page(request.GET.get("page"))


def piezas_visibles():
    """Mismo conjunto que ve la app: pieza, capa y yacimiento activos, con sus fotos."""
    return (
        Pieza.objects.visibles()
        .select_related("tipo_pieza", "periodo_cultural", "etiqueta", "capa__yacimiento")
        .prefetch_related(
            Prefetch("fotografias", queryset=Fotografia.objects.order_by("-principal", "id"))
        )
    )


def barras(filas):
    """[{nombre, n, pct}] para gráficos de barras CSS (el mayor ocupa el 100 %)."""
    filas = list(filas)
    maximo = max((f["n"] for f in filas), default=1)
    return [
        {"nombre": f["rotulo"], "n": f["n"], "pct": round(100 * f["n"] / maximo)}
        for f in filas
    ]


def apk_disponible():
    return settings.APK_PATH.is_file()


# --- Páginas ---------------------------------------------------------------------------------


@personal
def resumen(request):
    piezas = Pieza.objects.visibles()
    contexto = {
        "seccion": "resumen",
        "total_yacimientos": Yacimiento.objects.filter(activo=True).count(),
        "total_capas": CapaEstratigrafica.objects.filter(
            activo=True, yacimiento__activo=True
        ).count(),
        "total_piezas": piezas.count(),
        "total_publicas": piezas.filter(publica=True).count(),
        "recientes": piezas_visibles()[:6],
        "por_periodo": barras(
            piezas.values(rotulo=F("periodo_cultural__nombre"))
            .annotate(n=Count("id"))
            .order_by("-n")
        ),
        "por_tipo": barras(
            piezas.values(rotulo=F("tipo_pieza__nombre")).annotate(n=Count("id")).order_by("-n")
        ),
    }
    return render(request, "portal/resumen.html", contexto)


@personal
def yacimientos(request):
    q = request.GET.get("q", "").strip()
    periodo, estado = entero(request.GET.get("periodo")), request.GET.get("estado", "")
    consulta = (
        Yacimiento.objects.filter(activo=True)
        .select_related("periodo_cultural")
        .annotate(
            n_capas=Count("capas", filter=Q(capas__activo=True), distinct=True),
            n_piezas=Count(
                "capas__piezas",
                filter=Q(capas__activo=True, capas__piezas__activo=True),
                distinct=True,
            ),
        )
        .order_by("nombre")
    )
    if q:
        consulta = consulta.filter(Q(nombre__icontains=q) | Q(descripcion__icontains=q))
    if periodo:
        consulta = consulta.filter(periodo_cultural_id=periodo)
    if estado in Yacimiento.Estado.values:
        consulta = consulta.filter(estado=estado)
    return render(
        request,
        "portal/yacimientos.html",
        {
            "seccion": "yacimientos",
            "pagina": paginar(request, consulta),
            "q": q,
            "sel_periodo": periodo,
            "sel_estado": estado,
            "periodos": PeriodoCultural.objects.all(),
            "estados": Yacimiento.Estado.choices,
            "hay_filtros": bool(q or periodo or estado),
        },
    )


@personal
def yacimiento(request, pk):
    obj = get_object_or_404(
        Yacimiento.objects.select_related("periodo_cultural", "investigador_responsable"),
        pk=pk,
        activo=True,
    )
    capas = (
        obj.capas.filter(activo=True)
        .annotate(n_piezas=Count("piezas", filter=Q(piezas__activo=True)))
        .order_by("profundidad_desde", "codigo")
    )
    return render(
        request,
        "portal/yacimiento.html",
        {
            "seccion": "yacimientos",
            "y": obj,
            "capas": capas,
            "total_piezas": sum(c.n_piezas for c in capas),
        },
    )


@personal
def capa(request, yacimiento_pk, pk):
    obj = get_object_or_404(
        CapaEstratigrafica.objects.select_related("yacimiento__periodo_cultural"),
        pk=pk,
        yacimiento_id=yacimiento_pk,
        activo=True,
        yacimiento__activo=True,
    )
    return render(
        request,
        "portal/capa.html",
        {
            "seccion": "yacimientos",
            "capa": obj,
            "pagina": paginar(request, piezas_visibles().filter(capa=obj)),
        },
    )


@personal
def piezas(request):
    q = request.GET.get("q", "").strip()
    sel = {
        "tipo": entero(request.GET.get("tipo")),
        "periodo": entero(request.GET.get("periodo")),
        "etiqueta": entero(request.GET.get("etiqueta")),
        "yacimiento": entero(request.GET.get("yacimiento")),
        "visibilidad": request.GET.get("visibilidad", ""),
    }
    consulta = piezas_visibles()
    if q:
        consulta = consulta.filter(
            Q(codigo__icontains=q)
            | Q(nombre__icontains=q)
            | Q(descripcion__icontains=q)
            | Q(material__icontains=q)
        )
    if sel["tipo"]:
        consulta = consulta.filter(tipo_pieza_id=sel["tipo"])
    if sel["periodo"]:
        consulta = consulta.filter(periodo_cultural_id=sel["periodo"])
    if sel["etiqueta"]:
        consulta = consulta.filter(etiqueta_id=sel["etiqueta"])
    if sel["yacimiento"]:
        consulta = consulta.filter(capa__yacimiento_id=sel["yacimiento"])
    if sel["visibilidad"] in ("publica", "restringida"):
        consulta = consulta.filter(publica=sel["visibilidad"] == "publica")
    return render(
        request,
        "portal/piezas.html",
        {
            "seccion": "piezas",
            "pagina": paginar(request, consulta),
            "q": q,
            "sel": sel,
            "tipos": TipoPieza.objects.all(),
            "periodos": PeriodoCultural.objects.all(),
            "etiquetas": Etiqueta.objects.all(),
            "yacimientos": Yacimiento.objects.filter(activo=True),
            "hay_filtros": bool(q or any(sel.values())),
        },
    )


@personal
def pieza(request, pk):
    obj = get_object_or_404(piezas_visibles(), pk=pk)
    return render(
        request,
        "portal/pieza.html",
        {
            "seccion": "piezas",
            "p": obj,
            "fotos": list(obj.fotografias.all()),
            "cambios": obj.historial.select_related("usuario")[:5],
            "total_cambios": obj.historial.count(),
            "url_ficha": url_absoluta(request, reverse("ficha-publica", args=[obj.codigo])),
        },
    )


@personal
def pieza_historial(request, pk):
    obj = get_object_or_404(piezas_visibles(), pk=pk)
    cambios = obj.historial.select_related("usuario")
    return render(
        request,
        "portal/historial.html",
        {"seccion": "piezas", "p": obj, "pagina": paginar(request, cambios, 20)},
    )


@personal
def pieza_qr(request, pk):
    """PNG del QR (lo genera el backend, igual que para la app)."""
    obj = get_object_or_404(Pieza.objects.visibles(), pk=pk)
    url = url_absoluta(request, reverse("ficha-publica", args=[obj.codigo]))
    respuesta = HttpResponse(generar_qr_png(url), content_type="image/png")
    if request.GET.get("descargar"):
        respuesta["Content-Disposition"] = f'attachment; filename="{obj.codigo}-qr.png"'
    return respuesta


@personal
def catalogos(request):
    en_uso = Q(
        piezas__activo=True, piezas__capa__activo=True, piezas__capa__yacimiento__activo=True
    )
    contar = Count("piezas", filter=en_uso)
    return render(
        request,
        "portal/catalogos.html",
        {
            "seccion": "catalogos",
            "periodos": PeriodoCultural.objects.annotate(n=contar),
            "tipos": TipoPieza.objects.annotate(n=contar),
            "etiquetas": Etiqueta.objects.annotate(n=contar),
            "instituciones": Institucion.objects.annotate(
                n=Count("usuarios", filter=Q(usuarios__is_active=True))
            ),
        },
    )


@personal
def perfil(request):
    return render(
        request,
        "portal/perfil.html",
        {"seccion": "perfil", "apk_disponible": apk_disponible()},
    )
