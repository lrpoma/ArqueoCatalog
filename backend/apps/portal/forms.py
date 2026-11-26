"""Formularios del portal. Reproducen las reglas de validación de la API y de la app móvil."""

from django import forms
from rest_framework.exceptions import ValidationError as ErrorDRF

from apps.piezas.imagenes import procesar_fotografia
from apps.piezas.models import Pieza
from apps.yacimientos.models import CapaEstratigrafica, Yacimiento


class CampoDecimal(forms.FloatField):
    """Número con coma o punto decimal (como en la app móvil)."""

    widget = forms.TextInput

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.widget.attrs.setdefault("inputmode", "decimal")
        self.widget.attrs.setdefault("autocomplete", "off")

    def to_python(self, value):
        if isinstance(value, str):
            value = value.strip().replace(",", ".")
        return super().to_python(value)


class FormularioPortal:
    """Clases CSS comunes para que los campos hereden el estilo del sitio."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            widget = campo.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = "casilla"
            elif isinstance(widget, forms.Select):
                widget.attrs["class"] = "selector"
            elif isinstance(widget, forms.FileInput):
                widget.attrs["class"] = "entrada"
            else:
                widget.attrs["class"] = "entrada"


class YacimientoForm(FormularioPortal, forms.ModelForm):
    latitud = CampoDecimal(
        min_value=-90, max_value=90, label="Latitud", help_text="Entre -90 y 90 (ej. -16.5545)."
    )
    longitud = CampoDecimal(
        min_value=-180,
        max_value=180,
        label="Longitud",
        help_text="Entre -180 y 180 (ej. -68.6736).",
    )

    class Meta:
        model = Yacimiento
        fields = (
            "nombre",
            "latitud",
            "longitud",
            "periodo_cultural",
            "estado",
            "descripcion",
        )
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["periodo_cultural"].empty_label = "Selecciona el periodo…"


class CapaForm(FormularioPortal, forms.ModelForm):
    profundidad_desde = CampoDecimal(
        min_value=0, label="Profundidad desde (m)", help_text="Metros, 0 o más (ej. 0.0)."
    )
    profundidad_hasta = CampoDecimal(
        min_value=0,
        label="Profundidad hasta (m)",
        help_text="Metros; igual o mayor que la inicial.",
    )

    class Meta:
        model = CapaEstratigrafica
        fields = ("codigo", "profundidad_desde", "profundidad_hasta", "descripcion")
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, yacimiento, **kwargs):
        super().__init__(*args, **kwargs)
        self.yacimiento = yacimiento
        self.fields["codigo"].help_text = "Identificador dentro del yacimiento (ej. C-01)."

    def clean_codigo(self):
        codigo = self.cleaned_data["codigo"]
        repetidas = CapaEstratigrafica.objects.filter(yacimiento=self.yacimiento, codigo=codigo)
        if self.instance.pk:
            repetidas = repetidas.exclude(pk=self.instance.pk)
        if repetidas.exists():
            raise forms.ValidationError("Ya existe una capa con este código en el yacimiento.")
        return codigo

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get("profundidad_desde"), datos.get("profundidad_hasta")
        if desde is not None and hasta is not None and hasta < desde:
            self.add_error(
                "profundidad_hasta", "Debe ser mayor o igual a la profundidad inicial."
            )
        return datos


class SelectCapa(forms.Select):
    """Marca cada capa con su yacimiento para que el navegador filtre la lista."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opcion = super().create_option(name, value, label, selected, index, subindex, attrs)
        instancia = getattr(value, "instance", None)
        if instancia is not None:
            opcion["attrs"]["data-yacimiento"] = instancia.yacimiento_id
        return opcion


class PiezaForm(FormularioPortal, forms.ModelForm):
    """La pieza guarda solo la capa; el yacimiento se elige primero y se valida contra ella."""

    yacimiento = forms.ModelChoiceField(
        queryset=Yacimiento.objects.none(), label="Yacimiento", empty_label="Selecciona…"
    )

    field_order = [
        "nombre",
        "tipo_pieza",
        "periodo_cultural",
        "etiqueta",
        "yacimiento",
        "capa",
        "material",
        "descripcion",
        "publica",
    ]

    class Meta:
        model = Pieza
        fields = (
            "nombre",
            "tipo_pieza",
            "periodo_cultural",
            "etiqueta",
            "capa",
            "material",
            "descripcion",
            "publica",
        )
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 4}),
            "capa": SelectCapa,
        }
        labels = {"publica": "Ficha pública"}
        help_texts = {
            "publica": "Si se marca, cualquiera que escanee el QR podrá ver la ficha.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["yacimiento"].queryset = Yacimiento.objects.filter(activo=True)
        capas = CapaEstratigrafica.objects.filter(
            activo=True, yacimiento__activo=True
        ).select_related("yacimiento")
        campo_capa = self.fields["capa"]
        campo_capa.queryset = capas.order_by("yacimiento__nombre", "profundidad_desde", "codigo")
        campo_capa.label = "Capa estratigráfica"
        campo_capa.empty_label = "Selecciona…"
        campo_capa.label_from_instance = lambda c: f"Capa {c.codigo} · {c.yacimiento.nombre}"
        self.fields["periodo_cultural"].empty_label = "Selecciona…"
        self.fields["tipo_pieza"].empty_label = "Selecciona…"
        self.fields["etiqueta"].empty_label = "Sin etiqueta"
        if self.instance.pk:
            self.initial.setdefault("yacimiento", self.instance.capa.yacimiento_id)

    def clean(self):
        datos = super().clean()
        yacimiento, capa = datos.get("yacimiento"), datos.get("capa")
        if yacimiento and capa and capa.yacimiento_id != yacimiento.id:
            self.add_error("capa", "La capa no pertenece al yacimiento elegido.")
        return datos


class FotoForm(forms.Form):
    """Valida con las mismas reglas que la API: tipo, tamaño, sin EXIF y con miniatura."""

    archivo = forms.FileField(label="Fotografía")

    def clean_archivo(self):
        archivo = self.cleaned_data["archivo"]
        try:
            self.foto, self.miniatura = procesar_fotografia(archivo)
        except ErrorDRF as error:
            detalle = error.detail.get("archivo", "El archivo no es una imagen válida.")
            if isinstance(detalle, list):
                detalle = detalle[0]
            raise forms.ValidationError(str(detalle)) from None
        return archivo
