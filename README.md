# COTA · Control y Observación Técnica Asistida

Sistema de monitoreo de infraestructuras y apoyo al mantenimiento preventivo y predictivo.
Permite inspeccionar exteriores con fotos y videos, documentar daños visibles y comprobar reparaciones.
La priorización se basa en evidencias y tendencias. No calcula una fecha de fallo estructural.

- Sistema desplegado: https://34-238-63-157.sslip.io
- Visor móvil: https://github.com/Juan-JM/COTA-Visor

## Estructura

| Carpeta | Contenido |
|---|---|
| `apps/web` | Interfaz (React y TypeScript) |
| `backend` | API, permisos, trabajos en segundo plano y base de datos (Python y PostgreSQL) |
| `ml` | Detección de daños y pronóstico de riesgo |
| `contracts` | Contratos de intercambio |
| `tools` | Arranque local, respaldo y pruebas |

## Ejecución local

Requiere Python 3.13, Node 22, PostgreSQL 17 y FFmpeg en el PATH.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r ml/requirements.lock
cd apps/web
npm ci
cd ../..
.venv\Scripts\python tools/dev.py
```

No se incluyen pesos de modelos, datos, fotografías ni claves. SAM 3 requiere GPU y sus pesos oficiales.
