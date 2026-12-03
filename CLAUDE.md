# CLAUDE.md

Reemplazo en Python del StopServer (Delphi): sincroniza cupos de **STOP/SSTA**, egresos y
maestros de **Algoritmo (Oracle 11g)** y **CPE de AFIP (WSAA + WSCPE)** en la base MySQL
**`logistica`** (`stop_sync`). Además, `stop_web` reemplaza al visor CyTT y al StopClient
(FastAPI + frontend estático con la estructura de apps TH, skill `estructura-frontend-th`).
Idioma del proyecto: español (código, comentarios, docs, tests).
Documentación: `README.md`, `docs/ANALISIS_SISTEMA_ANTERIOR.md`.

## Comandos

```powershell
.venv\Scripts\python -m pytest                # tests (no necesitan bases ni servicios)
.venv\Scripts\ruff check .                    # lint
.venv\Scripts\ruff format --check .           # formato (line-length 100)
.venv\Scripts\python -m stop_sync --help      # comandos (probar, ciclo, servicio, turnos...)
.venv\Scripts\python -m stop_web             # app web (puerto WEB_PORT, 8090)
```

En Bash (Git Bash) usar `./.venv/Scripts/python.exe` y exportar `PYTHONIOENCODING=utf-8`
(la ruta del proyecto tiene acentos y la consola es cp1252).

## Reglas (no romper)

- **Nunca** armar SQL pegando valores. Binds con nombre (`:x`); listas para `IN` como
  `{nombre}` en el .sql, expandidas por `db/sql.py` (`expandir_listas`). Oracle: tandas de 900.
- Las tablas de `logistica` **no cambian**: las leen el visor y otros sistemas. Mantener los
  nombres de columnas/parámetros; `tests/test_sql.py` verifica que cada .sql reciba
  exactamente los parámetros que arma el código.
- No loguear ni guardar secretos (`SecretStr` en `Settings`). En `stopRequest` la API key y el
  token van enmascarados.
- Un CTG que falla en AFIP se loguea y se sigue; un `WsaaError` (certificado/ticket) corta la
  tarea. Una tarea que falla no corta el ciclo.
- `Source/` y `STOP/` son el sistema anterior: **no se versionan ni se copian** (tienen
  secretos y claves privadas). Leerlos solo como referencia y sin copiar valores.

## Lo no obvio

- Oracle 11g no soporta el modo thin: `oracledb.init_oracle_client` (modo thick).
- Fechas que no vienen: `FECHA_VACIA=delphi` guarda 1899-12-30 como el sistema anterior.
- Fechas de AFIP vienen con zona; se guardan en hora argentina sin zona (`afip/cpe.py`).
- El ticket del WSAA se cachea en `data/ta_wscpe_<entorno>.json`; AFIP no da otro mientras
  haya uno vigente para el mismo certificado.
- WSCPE: se consulta por `nroCTG`, automotor y si no, ferroviaria.
- Login web: `logistica.users.password` está cifrada con el StringCrypt de Delphi
  (`stop_web/cifrado.py`); la clave va en `USUARIOS_CLAVE_CIFRADO`, nunca en el código.
- Frontend sin build: `stop_web/static/` (vanilla JS). CSP `default-src 'self'`: nada de
  scripts inline ni recursos externos. Probar la UI sin base con un `Repositorio` sobre una
  base falsa (ver `tests/test_web.py`).
- Parámetros (`stop_sync/parametros.py` + `stop_web/parametros_api.py`): la pantalla escribe
  el `.env` (sin `${`, sin saltos de línea; conserva comentarios). `ConfigViva` lo relee al
  cambiar; un parámetro nuevo de `Settings` va también en `PARAMETROS`. Sin configurar, solo
  localhost sin login (`stop_web/acceso.py`, chequea también el Host); después, `WEB_ADMINS`.
- Archivos que no se versionan: `.env`, `data/`, `logs/`, `*.pfx`, `Source/`, `STOP/`.
