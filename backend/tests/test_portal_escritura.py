import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.piezas.models import Fotografia, HistorialPieza, Pieza
from apps.yacimientos.models import CapaEstratigrafica, Yacimiento
from tests.factories import (
    CapaFactory,
    EtiquetaFactory,
    PeriodoFactory,
    PiezaFactory,
    TipoPiezaFactory,
    UsuarioFactory,
    YacimientoFactory,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def inv(client):
    usuario = UsuarioFactory(rol="investigador", username="ana")
    client.force_login(usuario)
    return usuario


@pytest.fixture
def adm(client):
    usuario = UsuarioFactory(rol="administrador", username="jefe")
    client.force_login(usuario)
    return usuario


def datos_yacimiento(**cambios):
    datos = {
        "nombre": "Akapana",
        "latitud": "-16.5545",
        "longitud": "-68,6736",  # coma decimal, como en la app
        "periodo_cultural": PeriodoFactory().id,
        "estado": "en_excavacion",
        "descripcion": "",
    }
    datos.update(cambios)
    return datos


def datos_pieza(procedencia, **cambios):
    datos = {
        "nombre": "Vaso kero",
        "tipo_pieza": TipoPiezaFactory().id,
        "periodo_cultural": PeriodoFactory().id,
        "etiqueta": "",
        "yacimiento": procedencia.yacimiento_id,
        "capa": procedencia.id,
        "material": "Arcilla",
        "descripcion": "",
    }
    datos.update(cambios)
    return datos


def jpeg_con_exif():
    imagen = Image.new("RGB", (3000, 2000), "blue")
    exif = Image.Exif()
    exif[0x010F] = "CamaraDePrueba"
    buffer = io.BytesIO()
    imagen.save(buffer, "JPEG", exif=exif)
    return buffer.getvalue()


# --- Acceso ------------------------------------------------------------------------------------

def test_anonimo_es_enviado_al_login(client):
    for ruta in ("portal:yacimiento-nuevo", "portal:pieza-nueva"):
        r = client.get(reverse(ruta))
        assert r.status_code == 302 and r.url.startswith(reverse("acceso"))
    r = client.post(reverse("portal:pieza-nueva"), {})
    assert r.status_code == 302 and Pieza.objects.count() == 0


def test_pantallas_de_formulario_abren(client, inv):
    capa = CapaFactory()
    pieza = PiezaFactory()
    for nombre, args in [
        ("portal:yacimiento-nuevo", []),
        ("portal:yacimiento-editar", [capa.yacimiento_id]),
        ("portal:capa-nueva", [capa.yacimiento_id]),
        ("portal:capa-editar", [capa.yacimiento_id, capa.id]),
        ("portal:pieza-nueva", []),
        ("portal:pieza-editar", [pieza.id]),
    ]:
        r = client.get(reverse(nombre, args=args))
        assert r.status_code == 200, nombre
        assert 'type="submit"' in r.content.decode()  # Enter envía el formulario


# --- Yacimientos -------------------------------------------------------------------------------


def test_investigador_crea_yacimiento(client, inv):
    r = client.post(reverse("portal:yacimiento-nuevo"), datos_yacimiento())
    y = Yacimiento.objects.get(nombre="Akapana")
    assert r.status_code == 302 and r.url == reverse("portal:yacimiento", args=[y.id])
    assert y.investigador_responsable == inv
    assert y.longitud == -68.6736 and y.latitud == -16.5545 and y.activo


@pytest.mark.parametrize(
    "cambios,campo",
    [
        ({"nombre": ""}, "nombre"),
        ({"latitud": "91"}, "latitud"),
        ({"longitud": "-181"}, "longitud"),
        ({"latitud": "abc"}, "latitud"),
        ({"periodo_cultural": ""}, "periodo_cultural"),
    ],
)
def test_yacimiento_valida_campos(client, inv, cambios, campo):
    r = client.post(reverse("portal:yacimiento-nuevo"), datos_yacimiento(**cambios))
    assert r.status_code == 200
    assert campo in r.context["form"].errors
    assert Yacimiento.objects.count() == 0


def test_editar_yacimiento_conserva_responsable(client, inv):
    otro = UsuarioFactory()
    y = YacimientoFactory(nombre="Viejo", investigador_responsable=otro)
    r = client.post(
        reverse("portal:yacimiento-editar", args=[y.id]), datos_yacimiento(nombre="Nuevo")
    )
    y.refresh_from_db()
    assert r.status_code == 302 and y.nombre == "Nuevo"
    assert y.investigador_responsable == otro


def test_yacimiento_inactivo_no_se_edita(client, inv):
    y = YacimientoFactory(activo=False)
    assert client.get(reverse("portal:yacimiento-editar", args=[y.id])).status_code == 404


# --- Capas -------------------------------------------------------------------------------------


def test_crear_capa(client, inv):
    y = YacimientoFactory()
    r = client.post(
        reverse("portal:capa-nueva", args=[y.id]),
        {
            "codigo": "C-01",
            "profundidad_desde": "0,0",
            "profundidad_hasta": "0.5",
            "descripcion": "",
        },
    )
    capa = CapaEstratigrafica.objects.get(yacimiento=y, codigo="C-01")
    assert r.status_code == 302 and r.url == reverse("portal:capa", args=[y.id, capa.id])
    assert capa.profundidad_hasta == 0.5


def test_capa_codigo_repetido_y_profundidad_invalida(client, inv):
    existente = CapaFactory(codigo="C-01")
    url = reverse("portal:capa-nueva", args=[existente.yacimiento_id])
    r = client.post(url, {"codigo": "C-01", "profundidad_desde": "0", "profundidad_hasta": "1"})
    assert r.status_code == 200 and "codigo" in r.context["form"].errors
    r = client.post(url, {"codigo": "C-02", "profundidad_desde": "2", "profundidad_hasta": "1"})
    assert r.status_code == 200 and "profundidad_hasta" in r.context["form"].errors
    r = client.post(url, {"codigo": "C-03", "profundidad_desde": "-1", "profundidad_hasta": "1"})
    assert r.status_code == 200 and "profundidad_desde" in r.context["form"].errors
    assert CapaEstratigrafica.objects.filter(yacimiento=existente.yacimiento).count() == 1


def test_editar_capa_puede_conservar_su_codigo(client, inv):
    capa = CapaFactory(codigo="C-01")
    r = client.post(
        reverse("portal:capa-editar", args=[capa.yacimiento_id, capa.id]),
        {"codigo": "C-01", "profundidad_desde": "0", "profundidad_hasta": "3", "descripcion": "x"},
    )
    capa.refresh_from_db()
    assert r.status_code == 302 and capa.profundidad_hasta == 3 and capa.descripcion == "x"


# --- Piezas ------------------------------------------------------------------------------------


def test_crear_pieza_asigna_codigo_y_usuario(client, inv):
    capa = CapaFactory()
    r = client.post(reverse("portal:pieza-nueva"), datos_pieza(capa))
    pieza = Pieza.objects.get(nombre="Vaso kero")
    assert r.status_code == 302 and r.url == reverse("portal:pieza", args=[pieza.id])
    assert pieza.codigo.startswith("ARQ-") and pieza.usuario_registro == inv
    assert pieza.capa == capa and pieza.etiqueta is None and pieza.activo


def test_nueva_pieza_desde_la_capa_llega_con_procedencia(client, inv):
    capa = CapaFactory()
    r = client.get(reverse("portal:pieza-nueva"), {"capa": capa.id})
    form = r.context["form"]
    assert form.initial["capa"] == capa.id and form.initial["yacimiento"] == capa.yacimiento_id
    # Un valor inválido no rompe la pantalla.
    assert client.get(reverse("portal:pieza-nueva"), {"capa": "zzz"}).status_code == 200


def test_pieza_valida_campos_y_procedencia(client, inv):
    capa = CapaFactory()
    otra = CapaFactory()  # de otro yacimiento
    r = client.post(reverse("portal:pieza-nueva"), datos_pieza(capa, nombre="", tipo_pieza=""))
    assert {"nombre", "tipo_pieza"} <= set(r.context["form"].errors)
    r = client.post(reverse("portal:pieza-nueva"), datos_pieza(capa, capa=otra.id))
    assert "capa" in r.context["form"].errors
    assert Pieza.objects.count() == 0


def test_pieza_no_acepta_capa_o_yacimiento_inactivos(client, inv):
    capa = CapaFactory(activo=False)
    r = client.post(reverse("portal:pieza-nueva"), datos_pieza(capa))
    assert r.status_code == 200 and Pieza.objects.count() == 0


def test_editar_pieza_registra_historial_con_el_usuario(client, inv):
    pieza = PiezaFactory(nombre="Vaso", publica=False)
    etiqueta = EtiquetaFactory()
    datos = datos_pieza(pieza.capa, nombre="Vaso kero", etiqueta=etiqueta.id, publica="on")
    datos["tipo_pieza"] = pieza.tipo_pieza_id
    datos["periodo_cultural"] = pieza.periodo_cultural_id
    r = client.post(reverse("portal:pieza-editar", args=[pieza.id]), datos)
    pieza.refresh_from_db()
    assert r.status_code == 302 and pieza.nombre == "Vaso kero" and pieza.publica
    assert pieza.usuario_registro != inv  # no cambia el autor original
    cambios = {h.campo_modificado: h for h in HistorialPieza.objects.filter(pieza=pieza)}
    assert {"nombre", "etiqueta", "publica"} <= set(cambios)
    assert all(h.usuario == inv for h in cambios.values())
    assert cambios["publica"].valor_anterior == "No" and cambios["publica"].valor_nuevo == "Sí"


def test_mover_pieza_de_capa_queda_en_el_historial(client, inv):
    pieza = PiezaFactory()
    destino = CapaFactory()
    datos = datos_pieza(destino, nombre=pieza.nombre)
    datos["tipo_pieza"], datos["periodo_cultural"] = pieza.tipo_pieza_id, pieza.periodo_cultural_id
    client.post(reverse("portal:pieza-editar", args=[pieza.id]), datos)
    assert HistorialPieza.objects.filter(pieza=pieza, campo_modificado="capa").exists()


def test_pieza_oculta_no_se_edita(client, inv):
    pieza = PiezaFactory(activo=False)
    assert client.get(reverse("portal:pieza-editar", args=[pieza.id])).status_code == 404


# --- Desactivar (solo administrador) -----------------------------------------------------------


def test_investigador_no_puede_desactivar(client, inv):
    pieza = PiezaFactory()
    capa = pieza.capa
    y = capa.yacimiento
    for nombre, args in [
        ("portal:pieza-desactivar", [pieza.id]),
        ("portal:capa-desactivar", [y.id, capa.id]),
        ("portal:yacimiento-desactivar", [y.id]),
    ]:
        assert client.post(reverse(nombre, args=args)).status_code == 403
    pieza.refresh_from_db()
    capa.refresh_from_db()
    y.refresh_from_db()
    assert pieza.activo and capa.activo and y.activo


def test_botones_de_desactivar_solo_para_el_administrador(client, inv):
    pieza = PiezaFactory()
    assert "Desactivar pieza" not in client.get(
        reverse("portal:pieza", args=[pieza.id])
    ).content.decode()


def test_desactivar_exige_post(client, adm):
    pieza = PiezaFactory()
    assert client.get(reverse("portal:pieza-desactivar", args=[pieza.id])).status_code == 405


def test_administrador_desactiva_pieza_y_queda_historial(client, adm):
    pieza = PiezaFactory()
    r = client.post(reverse("portal:pieza-desactivar", args=[pieza.id]))
    pieza.refresh_from_db()
    assert r.status_code == 302 and not pieza.activo
    assert Pieza.objects.filter(pk=pieza.pk).exists()  # eliminación lógica, no física
    h = HistorialPieza.objects.get(pieza=pieza, campo_modificado="activo")
    assert h.usuario == adm and h.valor_nuevo == "No"
    assert client.get(reverse("portal:pieza", args=[pieza.id])).status_code == 404


def test_administrador_desactiva_capa_y_yacimiento(client, adm):
    pieza = PiezaFactory()
    capa, y = pieza.capa, pieza.capa.yacimiento
    r = client.post(reverse("portal:capa-desactivar", args=[y.id, capa.id]))
    assert r.status_code == 302 and r.url == reverse("portal:yacimiento", args=[y.id])
    capa.refresh_from_db()
    assert not capa.activo
    assert client.get(reverse("portal:pieza", args=[pieza.id])).status_code == 404  # oculta
    r = client.post(reverse("portal:yacimiento-desactivar", args=[y.id]))
    y.refresh_from_db()
    assert r.status_code == 302 and not y.activo
    assert Yacimiento.objects.filter(pk=y.pk).exists()


def test_mensaje_de_confirmacion_se_muestra(client, inv):
    r = client.post(reverse("portal:yacimiento-nuevo"), datos_yacimiento(), follow=True)
    assert "Yacimiento creado" in r.content.decode()


# --- Fotos -------------------------------------------------------------------------------------


def subir(client, pieza, contenido, nombre="foto.jpg", tipo="image/jpeg"):
    return client.post(
        reverse("portal:pieza-foto", args=[pieza.id]),
        {"archivo": SimpleUploadedFile(nombre, contenido, content_type=tipo)},
        follow=True,
    )


def test_subir_foto_quita_exif_y_crea_miniatura(client, inv, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    pieza = PiezaFactory()
    r = subir(client, pieza, jpeg_con_exif())
    assert "Fotografía subida" in r.content.decode()
    foto = Fotografia.objects.get(pieza=pieza)
    assert foto.principal and foto.miniatura
    with Image.open(foto.archivo) as guardada:
        assert not guardada.getexif() and max(guardada.size) <= 2048
    # La segunda foto no es principal.
    subir(client, pieza, jpeg_con_exif())
    assert Fotografia.objects.filter(pieza=pieza, principal=True).count() == 1
    assert Fotografia.objects.filter(pieza=pieza).count() == 2


def test_foto_invalida_se_rechaza(client, inv, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    pieza = PiezaFactory()
    r = subir(client, pieza, b"no soy una imagen")
    assert "No se pudo subir la foto" in r.content.decode()
    r = subir(client, pieza, b"GIF89a" + b"\x00" * 20, "a.gif", "image/gif")
    assert "No se pudo subir la foto" in r.content.decode()
    r = subir(client, pieza, b"\xff\xd8" + b"0" * (5 * 1024 * 1024 + 1))
    assert "No se pudo subir la foto" in r.content.decode()
    assert Fotografia.objects.count() == 0


def test_foto_en_pieza_oculta_da_404(client, inv):
    pieza = PiezaFactory(activo=False)
    r = client.post(reverse("portal:pieza-foto", args=[pieza.id]), {})
    assert r.status_code == 404


def test_foto_solo_por_post(client, inv):
    pieza = PiezaFactory()
    assert client.get(reverse("portal:pieza-foto", args=[pieza.id])).status_code == 405
