from django import template

register = template.Library()

CAMPOS = {
    "nombre": "Nombre",
    "descripcion": "Descripción",
    "tipo_pieza": "Tipo de pieza",
    "material": "Material",
    "periodo_cultural": "Periodo cultural",
    "etiqueta": "Etiqueta",
    "capa": "Capa",
    "publica": "Ficha pública",
    "activo": "Activa",
}


@register.filter
def campo_legible(campo):
    return CAMPOS.get(campo, campo)


@register.filter
def metros(valor):
    """0.4 → «0,4 m»; 2.0 → «2 m»."""
    try:
        texto = f"{float(valor):.2f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return ""
    return f"{texto.replace('.', ',')} m"


@register.simple_tag(takes_context=True)
def url_pagina(context, numero):
    """Query string de la página `numero` conservando búsqueda y filtros."""
    parametros = context["request"].GET.copy()
    parametros["page"] = numero
    return "?" + parametros.urlencode()


@register.filter
def anio(valor):
    """-1500 → «1500 a. C.»; 200 → «200 d. C.»."""
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return ""
    return f"{-numero} a. C." if numero < 0 else f"{numero} d. C."
