# Automatización STOP (THSA)

Reemplazo en Python del **StopServer** (Delphi). Baja los cupos del sistema **STOP** de la
SSTA, los cruza con los egresos de **Algoritmo** (Oracle), consulta las **Cartas de Porte
Electrónicas** en AFIP (WSAA + WSCPE) y guarda todo en la base MySQL **`logistica`**, la misma
que usaba el sistema anterior (las tablas no cambian).

Etapas:

1. **Servicio de sincronización** (este repositorio, `stop_sync`). ✅
2. Visor de cupos (reemplazo de CyTT) y carga de "turnos sin CTG" (reemplazo de StopClient)
   como app web. Pendiente.

Qué hacía cada programa viejo, las diferencias y los errores corregidos:
[`docs/ANALISIS_SISTEMA_ANTERIOR.md`](docs/ANALISIS_SISTEMA_ANTERIOR.md).

## Requisitos

* Python 3.11+ (probado con 3.13).
* Acceso a MySQL `logistica`, al Oracle de Algoritmo, a `www.ssta.gob.ar` y a AFIP.
* **Oracle Instant Client** (Algoritmo es Oracle 11g: python-oracledb necesita el modo thick).
* El certificado `.pfx` de AFIP habilitado para el servicio `wscpe` (fuera del repo).

## Instalación

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env    # completar usuarios, contraseñas, API key y certificado
.venv\Scripts\python -m stop_sync probar
```

`probar` verifica por separado MySQL, Oracle, STOP, AFIP WSCPE y el ticket del WSAA.

## Uso

```powershell
.venv\Scripts\python -m stop_sync servicio     # ciclo automático (07:00-22:00 cada 20 min)
.venv\Scripts\python -m stop_sync ciclo        # un ciclo completo ahora
.venv\Scripts\python -m stop_sync --help       # todos los comandos
```

| Comando | Botón del StopServer |
|---|---|
| `turnos` | Update Turns (turnos + egresos + CPE) |
| `turnos-simples` | Update Simple Turns |
| `especies`, `terminales`, `provincias`, `localidades` | Species / Terminals / States / Counties |
| `entidades`, `contratos` | Update Entities / Update Contracts |
| `cpe-pendientes` | Get Pending CPS |
| `cpe-egresos` | Get Pending CPS Alg |
| `cpe-archivo RUTA` | Update CPEs From File |
| `cpe CTG [CTG ...]` | (nuevo) consulta CTG puntuales |

Logs en `logs/stop_sync.log` (uno por día, 60 días). Estado del planificador y ticket de AFIP
en `data/` (no se versionan).

### Como servicio de Windows (NSSM)

```powershell
nssm install StopSync "C:\ruta\.venv\Scripts\python.exe" "-m stop_sync servicio"
nssm set StopSync AppDirectory "C:\ruta"
nssm set StopSync AppStopMethodConsole 15000
nssm start StopSync
```

> **Importante al migrar:** no correr el StopServer viejo y este servicio a la vez sobre la
> misma base. Además, AFIP entrega un solo ticket WSAA vigente por certificado: si el viejo
> acaba de pedir uno, este va a recibir `coe.alreadyAuthenticated` hasta que venza (≤ 12 h).

## Configuración

Todo en `.env` (ver [`.env.example`](.env.example)). Las más importantes:

| Variable | Para qué |
|---|---|
| `MYSQL_*` | Base `logistica`. |
| `ORACLE_DSN`, `ORACLE_USER`, `ORACLE_PASSWORD`, `ORACLE_CLIENT_LIB_DIR` | Algoritmo. |
| `STOP_API_KEY`, `STOP_BASE_URL` | API de STOP. |
| `AFIP_ENTORNO`, `AFIP_CUIT_REPRESENTADA`, `AFIP_CERTIFICADO_PFX`, `AFIP_CERTIFICADO_PASSWORD` | WSAA/WSCPE. |
| `HORA_INICIO`, `HORA_FIN`, `INTERVALO_MINUTOS`, `AUTO_UPDATE` | Planificación. |
| `FECHA_VACIA` | `delphi` (1899-12-30, como antes) o `null`. |

## Desarrollo

```powershell
.venv\Scripts\python -m pytest            # tests (no necesitan bases ni servicios)
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
```

Estructura:

```
stop_sync/
  cli.py             comandos
  planificador.py    horario e intervalo del servicio
  sincronizador.py   tareas (turnos, egresos, entidades, contratos, CPE)
  stop/              cliente REST de STOP y modelos
  afip/              WSAA (LoginCms), WSCPE y conversión de la CPE
  db/                MySQL, Oracle y carga segura de SQL
  sql/mysql|oracle/  consultas (mismos nombres que en el sistema anterior)
tests/
docs/
```
