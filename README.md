# ArqueoCatalog

Sistema web-móvil para catalogar, dar trazabilidad y gestionar hallazgos arqueológicos (UMSA · Ingeniería de Sistemas).
Detalle completo en `Propuesta_ArqueoCatalog_v4.md` y reglas de trabajo en `CLAUDE.md`.

## Estructura

```
backend/   Django 5 + DRF (apps: usuarios, catalogos, yacimientos, piezas, nucleo)
app/       Expo / React Native (Android)
docker-compose.yml           PostgreSQL 16 + backend (desarrollo y plan B local)
docker-compose.dokploy.yml   Compose de producción para Dokploy
scripts/                     respaldo.sh y restaurar.sh (pg_dump + fotos)
docs/                        DESPLIEGUE.md (Dokploy 0.31.3) y FUENTES_DATOS.md
.env.example
```

## Puesta en marcha (backend)

```bash
cp .env.example .env        # y cambiar SECRET_KEY y POSTGRES_PASSWORD
docker compose up --build -d
docker compose exec backend python manage.py cargar_datos_ejemplo   # catálogos y usuarios de ejemplo
# o: docker compose exec backend python manage.py createsuperuser
```

- Login web (único): http://localhost:8000/acceso/ (usuarios de ejemplo: `admin` / `investigador`)
- Panel admin: http://localhost:8000/admin/ (solo rol Administrador; su login redirige al de arriba)
- Portal web: http://localhost:8000/portal/ (consulta de solo lectura para Investigador y Administrador)
- Salud: http://localhost:8000/api/v1/health/

### Login único y portal web

`/acceso/` es el único formulario de entrada (Enter envía). Según el rol, lleva a cada usuario a su destino:
**Administrador → `/admin/`**, **Investigador → `/portal/`**. Si venía de otra página (`?next=`) vuelve a ella,
salvo que un investigador intente entrar a `/admin/` (exige `is_staff`, que solo tiene el administrador).
Los intentos fallidos se limitan a 10 por minuto y por IP, y no se registran en `LogAcceso`.

El portal (`apps/portal`) refleja la app móvil: resumen, yacimientos y capas, piezas con búsqueda y filtros, fotos,
QR, historial, catálogos y perfil. Aplica las mismas reglas de visibilidad que la API (`activo=True`) y también permite
**escribir**, con los mismos permisos que la API:

| Acción | Investigador | Administrador |
|---|---|---|
| Crear y editar yacimientos, capas y piezas | Sí | Sí |
| Subir fotos (se reducen en el navegador y el servidor quita el EXIF y crea la miniatura) | Sí | Sí |
| Desactivar (`activo=False`, con confirmación) | No (403) | Sí |

Los cambios de una pieza hechos desde la web quedan en el historial con el usuario de la sesión (lo registran las
señales, no las vistas). Los catálogos e instituciones se siguen editando solo en `/admin/`.

## Calidad

```bash
docker compose exec backend pytest
docker compose exec backend ruff check .
cd app && npx eslint .
```

Migraciones nuevas (los archivos quedan en el host):

```bash
docker compose run --rm --no-deps --entrypoint "" -v ./backend:/app backend python manage.py makemigrations
```

## App (APK)

Se desarrolla probando directamente con el `.apk` (build `preview` de EAS), sin Expo Go.

```bash
cd app && npm install
npm i -g eas-cli && eas login          # una sola vez (cuenta gratuita de expo.dev)
eas init                               # una sola vez: enlaza el proyecto con tu cuenta
eas build -p android --profile preview # genera el .apk (descargar e instalar en el celular)
```

- La URL del API se fija **al compilar**: `eas.json` → `build.preview.env.EXPO_PUBLIC_API_URL`
  (hoy `http://192.168.1.14:8001/api/v1`). Si cambia la IP de la PC, actualizarla ahí, agregarla a
  `ALLOWED_HOSTS` en `.env` y volver a compilar.
- El celular debe estar en la misma WiFi que la PC y el firewall debe permitir el puerto del backend.
- `app.config.js` habilita tráfico HTTP (`usesCleartextTraffic`) solo si `EXPO_PUBLIC_API_URL` no es `https://`;
  el perfil `production` de `eas.json` apunta al dominio del despliegue (hoy `https://arqueocatalog.lrpoma.site/api/v1`).
- Alternativa local sin cola de EAS: `eas build -p android --profile preview --local` (requiere JDK 17 y Android SDK).

## API (Sprint 2)

Base `/api/v1/`, `Authorization: Bearer <access>` salvo login y ficha pública.

| Endpoint | Notas |
|---|---|
| `POST /auth/login/`, `POST /auth/refresh/`, `GET /auth/me/` | Login devuelve `access`, `refresh` y `usuario`; limitado a 10/min |
| `/yacimientos/`, `/yacimientos/{id}/capas/`, `/piezas/` | CRUD paginado; búsqueda `?search=`, filtros `periodo_cultural`, `estado`, `tipo_pieza`, `etiqueta`, `capa`, `yacimiento`, `publica` |
| `GET /piezas/{id}/historial/` | Solo lectura; lo llenan las señales |
| `GET /catalogos/{periodos,tipos,etiquetas}/` | Solo lectura, sin paginar (alimentan selectores) |

`DELETE` desactiva (`activo=False`) y solo lo permite el rol Administrador.

Una pieza solo es visible si ella, su capa y su yacimiento están activos. Al desactivar un yacimiento o una capa, sus
piezas dejan de mostrarse en la app, el QR, `/media/` y la ficha pública (404 en la API; 403 «Ficha restringida» en la
ficha), sin modificar ni borrar nada; al reactivarlo desde el panel admin vuelven a verse.

### Fotos, QR y ficha pública (Sprint 3)

| Endpoint | Notas |
|---|---|
| `GET/POST /piezas/{id}/fotos/` | POST multipart con el campo `archivo` (JPEG/PNG/WebP, máx. 5 MB). Se re-codifica a JPEG **sin EXIF/GPS**, se limita a 2048 px y se genera miniatura. La primera foto queda como principal |
| `GET /media/{foto_id}/` | Entrega la imagen con control de visibilidad: personal autenticado ve cualquier foto de una pieza activa; anónimos solo si la pieza es pública; si no, 404. `?miniatura=1` para la miniatura |
| `GET /piezas/{id}/qr/` | PNG del QR que apunta a `/api/v1/public/piezas/{codigo}/` (el host sale de la petición) |
| `GET /public/piezas/{codigo}/` | Ficha pública web: 200 si es pública, 403 «Ficha restringida» si no, 404 si no existe |


### Despliegue, respaldos y descarga del `.apk` (Sprint 4)

| Endpoint | Notas |
|---|---|
| `GET /app/descargar.apk` | Anónimo; entrega `/app/media/app/arqueocatalog.apk` (volumen `media`); 404 si aún no se subió |

- Despliegue paso a paso en Dokploy + Cloudflare Tunnel: [`docs/DESPLIEGUE.md`](docs/DESPLIEGUE.md).
- Datos para llenar el sistema (20 fuentes con licencias): [`docs/FUENTES_DATOS.md`](docs/FUENTES_DATOS.md).
- Variables de producción nuevas: `PUBLIC_BASE_URL` (URL https para QR y fotos) e `IP_CLIENTE_HEADER`
  (p. ej. `CF-Connecting-IP`, IP real para el log de accesos y el throttling).
- Respaldo local: `./scripts/respaldo.sh [destino]` (pg_dump + fotos); restauración: `./scripts/restaurar.sh <db.dump> <media.tar.gz>`.
