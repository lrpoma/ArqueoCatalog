"""Altas, ediciones y desactivaciones desde el portal web (equivalente a las pantallas de la app).

Los permisos se aplican aquí, en el servidor: el investigador crea y edita; solo el administrador
desactiva (eliminación lógica, `activo=False`). El historial de piezas lo llenan las señales con
el usuario de la sesión (`UsuarioActualMiddleware`); estas vistas nunca lo escriben.
"""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from apps.piezas.models import Pieza
from apps.piezas.servicios import guardar_fotografia
from apps.yacimientos.models import CapaEstratigrafica, Yacimiento

from .forms import CapaForm, FotoForm, PiezaForm, YacimientoForm
from .permisos import accion_post, personal_escritura, solo_administrador
from .views import entero


def _datos(request):
    """Datos del POST para enlazar el formulario; `None` al abrir la pantalla."""
    return request.POST if request.method == "POST" else None


def _pantalla(request, form, *, titulo, migas, cancelar, boton="Guardar", ayuda="", clase=""):
    return render(
        request,
        "portal/formulario.html",
        {
            "form": form,
            "titulo": titulo,
            "migas": migas,
            "cancelar": cancelar,
            "boton": boton,
            "ayuda": ayuda,
            "clase": clase,
        },
    )


# --- Yacimientos -------------------------------------------------------------------------------


@personal_escritura
def yacimiento_form(request, pk=None):
    obj = get_object_or_404(Yacimiento, pk=pk, activo=True) if pk else None
    form = YacimientoForm(_datos(request), instance=obj)
    if request.method == "POST" and form.is_valid():
        yacimiento = form.save(commit=False)
        if obj is None:
            yacimiento.investigador_responsable = request.user
        yacimiento.save()
        mensaje = "Yacimiento guardado." if obj else "Yacimiento creado. Ya puedes agregar capas."
        messages.success(request, mensaje)
        return redirect("portal:yacimiento", yacimiento.pk)
    lista = ("Yacimientos", reverse("portal:yacimientos"))
    if obj:
        migas = [lista, (obj.nombre, reverse("portal:yacimiento", args=[obj.pk])), ("Editar", None)]
        cancelar = reverse("portal:yacimiento", args=[obj.pk])
    else:
        migas, cancelar = [lista, ("Nuevo", None)], reverse("portal:yacimientos")
    return _pantalla(
        request,
        form,
        titulo="Editar yacimiento" if obj else "Nuevo yacimiento",
        migas=migas,
        cancelar=cancelar,
        ayuda="Formulario mínimo; la gestión completa está en el panel de administración.",
    )


@accion_post
@solo_administrador
def yacimiento_desactivar(request, pk):
    yacimiento = get_object_or_404(Yacimiento, pk=pk, activo=True)
    yacimiento.activo = False
    yacimiento.save()
    messages.success(
        request, f"«{yacimiento.nombre}» se desactivó. Sus capas y piezas dejan de mostrarse."
    )
    return redirect("portal:yacimientos")


# --- Capas -------------------------------------------------------------------------------------


@personal_escritura
def capa_form(request, yacimiento_pk, pk=None):
    yacimiento = get_object_or_404(Yacimiento, pk=yacimiento_pk, activo=True)
    obj = (
        get_object_or_404(CapaEstratigrafica, pk=pk, yacimiento=yacimiento, activo=True)
        if pk
        else None
    )
    form = CapaForm(_datos(request), instance=obj, yacimiento=yacimiento)
    if request.method == "POST" and form.is_valid():
        capa = form.save(commit=False)
        capa.yacimiento = yacimiento
        capa.save()
        messages.success(request, "Capa guardada." if obj else "Capa creada.")
        return redirect("portal:capa", yacimiento.pk, capa.pk)
    migas = [
        ("Yacimientos", reverse("portal:yacimientos")),
        (yacimiento.nombre, reverse("portal:yacimiento", args=[yacimiento.pk])),
    ]
    if obj:
        migas += [
            (f"Capa {obj.codigo}", reverse("portal:capa", args=[yacimiento.pk, obj.pk])),
            ("Editar", None),
        ]
        cancelar = reverse("portal:capa", args=[yacimiento.pk, obj.pk])
    else:
        migas.append(("Nueva capa", None))
        cancelar = reverse("portal:yacimiento", args=[yacimiento.pk])
    return _pantalla(
        request,
        form,
        titulo="Editar capa" if obj else "Nueva capa",
        migas=migas,
        cancelar=cancelar,
        ayuda=f"Yacimiento: {yacimiento.nombre}",
    )


@accion_post
@solo_administrador
def capa_desactivar(request, yacimiento_pk, pk):
    capa = get_object_or_404(
        CapaEstratigrafica,
        pk=pk,
        yacimiento_id=yacimiento_pk,
        activo=True,
        yacimiento__activo=True,
    )
    capa.activo = False
    capa.save()
    messages.success(request, f"La capa {capa.codigo} se desactivó. Sus piezas dejan de mostrarse.")
    return redirect("portal:yacimiento", yacimiento_pk)


# --- Piezas ------------------------------------------------------------------------------------


@personal_escritura
def pieza_form(request, pk=None):
    obj = get_object_or_404(Pieza.objects.visibles(), pk=pk) if pk else None
    inicial = {}
    if obj is None:
        # Desde una capa: «Nueva pieza» llega con la procedencia ya elegida.
        capa = (
            CapaEstratigrafica.objects.filter(
                pk=entero(request.GET.get("capa")) or 0, activo=True, yacimiento__activo=True
            )
            .select_related("yacimiento")
            .first()
        )
        if capa:
            inicial = {"capa": capa.pk, "yacimiento": capa.yacimiento_id}
    form = PiezaForm(_datos(request), instance=obj, initial=inicial)
    if request.method == "POST" and form.is_valid():
        pieza = form.save(commit=False)
        if obj is None:
            pieza.usuario_registro = request.user
        pieza.save()  # las señales registran el historial con el usuario de la sesión
        messages.success(
            request,
            "Pieza guardada." if obj else "Pieza creada. Ahora puedes agregarle fotografías.",
        )
        return redirect("portal:pieza", pieza.pk)
    lista = ("Piezas", reverse("portal:piezas"))
    if obj:
        migas = [lista, (obj.codigo, reverse("portal:pieza", args=[obj.pk])), ("Editar", None)]
        cancelar = reverse("portal:pieza", args=[obj.pk])
    else:
        migas, cancelar = [lista, ("Nueva", None)], reverse("portal:piezas")
    return _pantalla(
        request,
        form,
        titulo="Editar pieza" if obj else "Nueva pieza",
        migas=migas,
        cancelar=cancelar,
        ayuda=(
            "El código (ARQ-AÑO-NNNN) se asigna solo al guardar. "
            "Los cambios de tipo, periodo, etiqueta, capa y estado quedan en el historial."
            if obj
            else "El código (ARQ-AÑO-NNNN) se asigna solo al guardar."
        ),
        clase="con-cascada",
    )


@accion_post
@solo_administrador
def pieza_desactivar(request, pk):
    pieza = get_object_or_404(Pieza.objects.visibles(), pk=pk)
    pieza.activo = False
    pieza.save()
    messages.success(
        request, f"{pieza.codigo} se desactivó: ya no se muestra en la app ni en la ficha pública."
    )
    return redirect("portal:capa", pieza.capa.yacimiento_id, pieza.capa_id)


@accion_post
def pieza_foto(request, pk):
    pieza = get_object_or_404(Pieza.objects.visibles(), pk=pk)
    form = FotoForm(request.POST, request.FILES)
    if form.is_valid():
        guardar_fotografia(pieza, form.foto, form.miniatura)
        messages.success(request, "Fotografía subida.")
    else:
        mensaje = " ".join(error for lista in form.errors.values() for error in lista)
        messages.error(request, f"No se pudo subir la foto. {mensaje}")
    return redirect("portal:pieza", pieza.pk)
