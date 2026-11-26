import io

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.piezas.models import Fotografia
from apps.usuarios.models import LogAcceso
from tests.factories import (
    CapaFactory,
    PiezaFactory,
    UsuarioFactory,
    YacimientoFactory,
)

pytestmark = pytest.mark.django_db

CLAVE = "clave-de-prueba-123"


@pytest.fixture
def investigador_web(client):
    usuario = UsuarioFactory(rol="investigador", username="ana")
    usuario.set_password(CLAVE)
    usuario.save()
    return usuario


@pytest.fixture
def admin_web():
    usuario = UsuarioFactory(rol="administrador", username="jefe")
    usuario.set_password(CLAVE)
    usuario.save()
    return usuario


@pytest.fixture
def sesion_investigador(client, investigador_web):
    client.force_login(investigador_web)
    return client


def entrar(client, usuario, clave=CLAVE, **extra):
    return client.post(reverse("acceso"), {"username": usuario, "password": clave, **extra})


# --- Login único por rol -----------------------------------------------------------------------


def test_pagina_de_acceso(client):
    r = client.get(reverse("acceso"))
    assert r.status_code == 200
    html = r.content.decode()
    # Un <form> con botón de envío: Enter funciona en los campos.
    assert 'type="submit"' in html and 'name="username"' in html and 'name="password"' in html


def test_investigador_va_al_portal(client, investigador_web):
    r = entrar(client, "ana")
    assert r.status_code == 302 and r.url == reverse("portal:resumen")


def test_administrador_va_al_panel_admin(client, admin_web):
    r = entrar(client, "jefe")
    assert r.status_code == 302 and r.url == reverse("admin:index")


def test_credenciales_incorrectas(client, investigador_web):
    r = entrar(client, "ana", "otra-clave")
    assert r.status_code == 200
    assert "Usuario o contraseña incorrectos" in r.content.decode()
    assert LogAcceso.objects.count() == 0  # los fallidos no se registran


def test_login_correcto_registra_acceso(client, investigador_web):
    entrar(client, "ana")
    assert LogAcceso.objects.filter(usuario=investigador_web).count() == 1


def test_usuario_inactivo_no_entra(client, investigador_web):
    investigador_web.is_active = False
    investigador_web.save()
    r = entrar(client, "ana")
    assert r.status_code == 200 and LogAcceso.objects.count() == 0


def test_next_valido_se_respeta(client, investigador_web):
    r = entrar(client, "ana", next=reverse("portal:piezas"))
    assert r.url == reverse("portal:piezas")


def test_next_externo_se_ignora(client, investigador_web):
    r = entrar(client, "ana", next="https://malicioso.example/")
    assert r.url == reverse("portal:resumen")


def test_investigador_con_next_admin_no_hace_bucle(client, investigador_web):
    r = entrar(client, "ana", next="/admin/")
    assert r.url == reverse("portal:resumen")


def test_throttling_del_login_web(client, investigador_web):
    cache.clear()
    for _ in range(10):
        assert entrar(client, "ana", "mal").status_code == 200
    r = entrar(client, "ana", CLAVE)  # aun con la clave correcta, mientras dure el bloqueo
    assert r.status_code == 429
    assert "Demasiados intentos" in r.content.decode()


def test_ya_autenticado_en_acceso_va_a_su_destino(sesion_investigador):
    r = sesion_investigador.get(reverse("acceso"))
    assert r.status_code == 302 and r.url == reverse("portal:resumen")


def test_login_del_admin_redirige_al_acceso_comun(client):
    r = client.get("/admin/login/?next=/admin/")
    assert r.status_code == 302
    assert r.url == f"{reverse('acceso')}?next=/admin/"


def test_investigador_no_entra_al_admin(sesion_investigador):
    r = sesion_investigador.get("/admin/")
    assert r.status_code == 302 and r.url.startswith("/admin/login/")
    # …y el login del admin lo devuelve al formulario común, que no lo manda en bucle.
    r = sesion_investigador.get(r.url)
    assert r.status_code == 302 and r.url.startswith(reverse("acceso"))
    r = sesion_investigador.get(r.url)
    assert r.status_code == 302 and r.url == reverse("portal:resumen")


def test_salir_requiere_post_y_cierra_sesion(sesion_investigador):
    assert sesion_investigador.get(reverse("salir")).status_code == 405
    r = sesion_investigador.post(reverse("salir"))
    assert r.status_code == 302 and r.url == reverse("acceso")
    assert sesion_investigador.get(reverse("portal:resumen")).status_code == 302


# --- Portal: acceso y contenido ---------------------------------------------------------------

RUTAS_FIJAS = ["portal:resumen", "portal:yacimientos", "portal:piezas", "portal:catalogos",
               "portal:perfil"]


@pytest.mark.parametrize("nombre", RUTAS_FIJAS)
def test_portal_exige_sesion(client, nombre):
    r = client.get(reverse(nombre))
    assert r.status_code == 302 and r.url.startswith(reverse("acceso"))


@pytest.mark.parametrize("nombre", RUTAS_FIJAS)
def test_portal_responde_a_investigador(sesion_investigador, nombre):
    assert sesion_investigador.get(reverse(nombre)).status_code == 200


def test_portal_responde_a_administrador(client, admin_web):
    client.force_login(admin_web)
    for nombre in RUTAS_FIJAS:
        assert client.get(reverse(nombre)).status_code == 200


def test_portal_solo_lectura(sesion_investigador):
    r = sesion_investigador.post(reverse("portal:piezas"), {"nombre": "x"})
    assert r.status_code == 405


def test_detalles_de_yacimiento_capa_y_pieza(sesion_investigador):
    pieza = PiezaFactory(nombre="Vaso kero", descripcion="Decorado")
    capa = pieza.capa
    r = sesion_investigador.get(reverse("portal:yacimiento", args=[capa.yacimiento_id]))
    assert r.status_code == 200 and capa.codigo in r.content.decode()
    r = sesion_investigador.get(reverse("portal:capa", args=[capa.yacimiento_id, capa.id]))
    assert r.status_code == 200 and "Vaso kero" in r.content.decode()
    r = sesion_investigador.get(reverse("portal:pieza", args=[pieza.id]))
    html = r.content.decode()
    assert r.status_code == 200 and pieza.codigo in html and "Decorado" in html
    assert r.status_code == 200
    assert sesion_investigador.get(reverse("portal:historial", args=[pieza.id])).status_code == 200


def test_capa_de_otro_yacimiento_da_404(sesion_investigador):
    capa = CapaFactory()
    otro = YacimientoFactory()
    r = sesion_investigador.get(reverse("portal:capa", args=[otro.id, capa.id]))
    assert r.status_code == 404


def test_busqueda_y_filtros_de_piezas(sesion_investigador):
    PiezaFactory(nombre="Vaso kero", publica=True)
    PiezaFactory(nombre="Punta lítica", publica=False)
    url = reverse("portal:piezas")
    html = sesion_investigador.get(url, {"q": "kero"}).content.decode()
    assert "Vaso kero" in html and "Punta lítica" not in html
    html = sesion_investigador.get(url, {"visibilidad": "restringida"}).content.decode()
    assert "Punta lítica" in html and "Vaso kero" not in html
    # Valores inválidos no rompen la página.
    assert sesion_investigador.get(url, {"tipo": "abc", "page": "zzz"}).status_code == 200


def test_eliminacion_logica_oculta_en_el_portal(sesion_investigador):
    pieza = PiezaFactory(nombre="Oculta")
    inactiva = PiezaFactory(nombre="Baja", activo=False)
    yac_inactivo = YacimientoFactory(activo=False)
    html = sesion_investigador.get(reverse("portal:piezas")).content.decode()
    assert "Oculta" in html and "Baja" not in html
    assert sesion_investigador.get(reverse("portal:pieza", args=[inactiva.id])).status_code == 404
    assert (
        sesion_investigador.get(reverse("portal:yacimiento", args=[yac_inactivo.id])).status_code
        == 404
    )
    assert pieza.activo


def test_pieza_con_capa_desactivada_no_es_visible(sesion_investigador):
    pieza = PiezaFactory()
    pieza.capa.activo = False
    pieza.capa.save()
    assert sesion_investigador.get(reverse("portal:pieza", args=[pieza.id])).status_code == 404


def test_qr_png(sesion_investigador):
    pieza = PiezaFactory()
    r = sesion_investigador.get(reverse("portal:qr", args=[pieza.id]))
    assert r.status_code == 200 and r["Content-Type"] == "image/png"
    assert r.content.startswith(b"\x89PNG")
    r = sesion_investigador.get(reverse("portal:qr", args=[pieza.id]), {"descargar": "1"})
    assert "attachment" in r["Content-Disposition"]


def test_qr_usa_el_dominio_publico(sesion_investigador, settings):
    settings.PUBLIC_BASE_URL = "https://arqueocatalog.lrpoma.site"
    pieza = PiezaFactory()
    r = sesion_investigador.get(reverse("portal:pieza", args=[pieza.id]))
    assert f"https://arqueocatalog.lrpoma.site/api/v1/public/piezas/{pieza.codigo}/" in (
        r.content.decode()
    )


def _jpeg():
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), "red").save(buffer, "JPEG")
    return buffer.getvalue()


def test_fotos_se_ven_con_la_sesion_del_portal(client, investigador_web, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    pieza = PiezaFactory(publica=False)
    foto = Fotografia.objects.create(
        pieza=pieza, archivo=SimpleUploadedFile("a.jpg", _jpeg()), principal=True
    )
    url = reverse("media-foto", args=[foto.id])
    assert client.get(url).status_code == 404  # anónimo y pieza no pública
    client.force_login(investigador_web)
    assert client.get(url).status_code == 200


def test_inicio_muestra_login_y_no_el_apk_si_no_existe(client, settings, tmp_path):
    settings.APK_PATH = tmp_path / "no-existe.apk"
    html = client.get("/").content.decode()
    assert reverse("acceso") in html and "descargar.apk" not in html


def test_inicio_ofrece_la_app_si_el_apk_existe(client, settings, tmp_path):
    apk = tmp_path / "app.apk"
    apk.write_bytes(b"PK")
    settings.APK_PATH = apk
    assert "descargar.apk" in client.get("/").content.decode()
