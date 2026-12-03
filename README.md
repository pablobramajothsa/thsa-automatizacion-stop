# Automatización STOP (THSA)

Reemplazo en Python del **StopServer** (Delphi). Baja los cupos del sistema **STOP** de la
SSTA, los cruza con los egresos de **Algoritmo** (Oracle), consulta las **Cartas de Porte
Electrónicas** en AFIP (WSAA + WSCPE) y guarda todo en la base MySQL **`logistica`**, la misma
que usaba el sistema anterior (las tablas no cambian).

Etapas:

1. **Servicio de sincronización** (`stop_sync`), reemplazo del StopServer. ✅
2. **App web** (`stop_web`): visor de cupos (reemplazo de CyTT) y carga de "turnos sin CTG"
   (reemplazo de StopClient), con la estructura de las apps de TH. ✅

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
.venv\Scripts\python -m stop_web        # y abrir http://localhost:8090 desde el mismo servidor
.venv\Scripts\python -m stop_sync probar
```

La configuración se carga en la pantalla **Parámetros** de la app web (ver
[Configuración](#configuración)); no hace falta editar el `.env` a mano. `probar` verifica por
separado MySQL, Oracle, STOP, AFIP WSCPE y el ticket del WSAA.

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

En el servidor de testing (`192.168.16.39`) se instala todo (app web, servicio, Oracle
Instant Client) con `deploy\instalar_todo.ps1`: ver
[docs/INSTALACION_SERVIDOR.md](docs/INSTALACION_SERVIDOR.md). A mano:

```powershell
nssm install StopSync "C:\ruta\.venv\Scripts\python.exe" "-m stop_sync servicio"
nssm set StopSync AppDirectory "C:\ruta"
nssm set StopSync AppStopMethodConsole 15000
nssm start StopSync
```

> **Importante al migrar:** no correr el StopServer viejo y este servicio a la vez sobre la
> misma base. Además, AFIP entrega un solo ticket WSAA vigente por certificado: si el viejo
> acaba de pedir uno, este va a recibir `coe.alreadyAuthenticated` hasta que venza (≤ 12 h).

## App web: cupos y turnos sin CTG

```powershell
.venv\Scripts\python -m stop_web        # http://<servidor>:8090
```

* **Ingreso** con los usuarios de `logistica.users` (los mismos de CyTT). Las contraseñas están
  cifradas con el algoritmo del sistema anterior; hace falta la *clave de cifrado de
  contraseñas* en Parámetros (la constante `CRYPT_KEY` de
  `Source/STOP/Client/Data/DataModule.pas`). Cada usuario puede cambiar su contraseña desde el
  pie del menú.
* **Cupos y pedidos**: todos los cupos de `logistica.stop` con color y nombre de estado,
  filtro por estado, grano, fecha del turno y "solo sin contrato", búsqueda (turno, CTG, CP,
  entidades), orden por columna, agrupado (contrato, grano, comprador, corredor, procedencia,
  destino, productor, estado, usuario) y refresco automático cada 60 s, como CyTT.
* **Turnos sin CTG**: pegar los códigos de turno, elegir especie, fecha (desde hoy) y las
  entidades (código o búsqueda por nombre/CUIT, también con F3), y guardarlos en
  `logistica.stopPending`. Lista de pendientes con búsqueda y borrado de los seleccionados.
  Queda registrado el nombre del usuario que los cargó.

Como servicio de Windows, igual que el sincronizador:

```powershell
nssm install StopWeb "C:\ruta\.venv\Scripts\python.exe" "-m stop_web"
nssm set StopWeb AppDirectory "C:\ruta"
nssm start StopWeb
```

Logs en `logs/stop_web.log`. La sesión dura `WEB_SESION_HORAS` (12 h); después de 5 intentos
fallidos un usuario queda bloqueado 5 minutos. La cookie de sesión se firma con
`WEB_CLAVE_SESION` o, si está vacía, con una clave al azar que se genera una vez y se guarda en
`data/web_clave_sesion.txt`.

## Configuración

Todo se carga desde la pantalla **Parámetros** de la app web, que lo guarda en el `.env` de la
carpeta del proyecto (ver [`.env.example`](.env.example) para el detalle de cada valor).

* **Primera vez:** mientras falte la base o la clave de cifrado, Parámetros se abre **sin
  usuario, solo desde el mismo servidor** (`http://localhost:8090`). Desde otra PC la app avisa
  que todavía no está configurada.
* **Después:** solo administradores logueados. `WEB_ADMINS` es la lista de usuarios (separados
  por coma); si está vacía, cualquier usuario que entre desde el mismo servidor.
* **Claves** (contraseñas, API key, clave de cifrado): nunca se muestran ni se loguean;
  aparecen como *Configurada* y se reemplazan escribiendo una nueva. Vacío = no se cambia.
* **Sin reiniciar:** el servicio y la app releen el `.env` cuando cambia (el servicio, antes de
  cada vuelta; con `AUTO_UPDATE=false` queda en pausa). Los marcados *Requiere reiniciar*
  (puerto, dirección, cookie segura, duración de sesión, Oracle client, nivel de log) se
  aplican al reiniciar los servicios.
* **Probar conexión** por grupo (MySQL, Oracle, STOP, AFIP) y **subir el certificado .pfx**
  de AFIP, que queda en `data/certificados/`.
* Si un valor está definido también como **variable de entorno** (por ejemplo con
  `nssm set ... AppEnvironmentExtra`), ese manda sobre el `.env`; la pantalla lo avisa.
* Un `.env` con un valor inválido (editado a mano) se ignora y se sigue con el anterior.

Las más importantes:

| Variable | Para qué |
|---|---|
| `MYSQL_*` | Base `logistica`. |
| `ORACLE_DSN`, `ORACLE_USER`, `ORACLE_PASSWORD`, `ORACLE_CLIENT_LIB_DIR` | Algoritmo. |
| `STOP_API_KEY`, `STOP_BASE_URL` | API de STOP. |
| `AFIP_ENTORNO`, `AFIP_CUIT_REPRESENTADA`, `AFIP_CERTIFICADO_PFX`, `AFIP_CERTIFICADO_PASSWORD` | WSAA/WSCPE. |
| `HORA_INICIO`, `HORA_FIN`, `INTERVALO_MINUTOS`, `AUTO_UPDATE` | Planificación. |
| `FECHA_VACIA` | `delphi` (1899-12-30, como antes) o `null`. |
| `USUARIOS_CLAVE_CIFRADO`, `WEB_ADMINS` | Ingreso a la app web y quién administra Parámetros. |
| `WEB_HOST`, `WEB_PORT`, `WEB_CLAVE_SESION`, `WEB_COOKIE_SEGURA` | Servidor web. |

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
  sql/mysql|oracle/  consultas (mismos nombres que en el sistema anterior; Web*.sql = app web)
stop_web/
  app.py             API (FastAPI) + sesión + archivos estáticos
  repositorio.py     consultas de la app web
  cifrado.py         cifrado de contraseñas compatible con el sistema anterior
  static/            frontend (estructura de apps TH, sin paso de build)
tests/
docs/
```
