# Análisis del sistema anterior (Delphi, Avatar Systems, 2019-2021)

El sistema anterior está en `Source/STOP` (fuente) y `STOP/` (instalación del servidor).
**Ninguna de las dos carpetas se versiona**: el fuente tiene secretos escritos en el código y
`STOP/Auth` tiene los certificados y la clave privada de AFIP.

## Componentes

| Programa | Qué hace | Reemplazo |
|---|---|---|
| **StopServer** (`Source/STOP/Server`) | Servicio con ventana: cada 20 min (07:00-22:00) baja los cupos de STOP, los cruza con los egresos de Algoritmo, copia entidades y contratos y consulta las CPE en AFIP. Todo queda en MySQL `logistica`. | `stop_sync` (este proyecto) |
| **CyTT** (`Source/STOP/Client`) | Visor de cupos ("Cupos y Pedidos"): login contra `logistica.users`, lista con colores por estado, filtro y agrupado; refresca cada 60 s. | `stop_web` (app web) |
| **StopClient / "Turnos sin CTG"** (`Source/STOP/Pending`) | Carga manual de cupos que todavía no tienen CTG en `logistica.stopPending` (especie, comprador, corredor, entregador, vendedor, fecha) y borrado de pendientes. | `stop_web` (app web) |
| `Tools/Password` | Utilidad para encriptar contraseñas del .ini. | No hace falta (`.env`) |

Las unidades `CPESoap.pas` y `WSCPE.pas` (cliente de AFIP) estaban en `..\..\Repository\CPE`,
**fuera** de la carpeta entregada; el cliente WSCPE se rehízo desde el WSDL vigente de AFIP.

## Fuentes de datos

* **STOP / SSTA** — `https://www.ssta.gob.ar/turnos/v1.1.0` (REST/JSON). Token con
  `GET /auths/{apikey}`, vigencia 2 min. Recursos: `especies`, `terminales`, `provincias`,
  `localidades`, `misturnosactivos/{token}/{desde}/{hasta}`, `misturnosactivossimple/...`.
* **Algoritmo** — Oracle (alias TNS `BASE`), esquema `SYSADMIN`: `ENTIDADES` (tipo 3),
  `CONTRATOS` (tipo V), `EGRESOS_PLANTAS`, `CARTAS_DE_PORTE`, `PROCEDENCIAS_DESTINOS`.
* **AFIP** — WSAA (`ClienteLoginCms_CS.exe` + `Conseguir.bat`, servicio `wscpe`) y WSCPE.
* **MySQL `logistica`** (192.168.16.14) — destino de todo. Tablas que escribe: `stop`,
  `stopSimple`, `ownStatus`, `species`, `terminals`, `states`, `counties`, `entities`,
  `contracts`, `discharge`, `cpe`, `stopRequest`, `stopResponse`. Lee además `stopPending`
  (la carga el StopClient) y `williamsDischarge_v9` (la carga otro proceso).

## Ciclo automático (TimerTimer de StopServer)

1. `UpdateTurns`: pide `misturnosactivos` de hoy-2 a hoy+5; borra de `stop` los cupos que ya
   no vienen (los descargados recién a los 7 días); inserta/actualiza el resto; agrega los
   ids de `stopPending`; trae de Algoritmo los egresos de esos cupos/CTG y de los cupos
   descargados que siguen en la base; consulta en AFIP las CPE de los CTG de los cupos;
   ejecuta `UpdatePendingCpes`.
2. `UpdateEntities` y `UpdateContracts` desde Algoritmo.
3. `UpdatePendingCpes` (otra vez): CTG de cartas de porte sin descargar (60 días), CTG de
   `stop`/`williamsDischarge_v9` sin CPE y CTG de egresos de los últimos 60 días.

## Diferencias intencionales del reemplazo

Errores del sistema anterior que **se corrigieron** (los datos que se guardan pueden diferir):

| Tema | Antes | Ahora |
|---|---|---|
| `IsCpeNeeded.sql` | `IN ('CN', 'AN' 'RE', 'DE')`: sin coma, MySQL concatena `'ANRE'`, así que las CPE anuladas y rechazadas se volvían a pedir a AFIP en cada ciclo. | Con coma. |
| `InsertTurn.sql` | En el `ON DUPLICATE KEY UPDATE` el parámetro se llamaba `:transporRepresentativeCuit` (typo): al actualizar un cupo, el CUIT del intermediario del flete quedaba en NULL. | Nombre correcto. |
| Números con decimales de STOP | `pesoNetoEstimado: 31560.00`, `kmRecorrer: 320.00` no pasaban `TryStrToInt` y quedaban en 0. | Se convierten (31560, 320). |
| Turnos simples | Leía `cp`, campo que STOP no envía: la carta de porte quedaba en 0. | Lee `cartaPorte`. |
| Egresos de cupos descargados | `GROUP_CONCAT` se trunca a 1024 caracteres: solo se consultaba una parte de los cupos. | Se consultan todos, en tandas de 900 (límite de Oracle: 1000 por `IN`). |
| SQL armado con `Format` | Los ids de STOP se pegaban como texto en el SQL (inyección SQL posible) y el `INSERT` de pendientes del StopClient también. | Siempre binds. |
| CPE pedidas dos veces | `UpdatePendingCpes` corría dos veces por ciclo y un mismo CTG se podía consultar varias veces. | Una vez por ciclo; cada CTG una sola vez. |
| Un contrato con código no numérico | `StrToInt` cortaba la copia de todos los contratos. | Se omite ese contrato y se loguea. |
| Una tarea que falla | La excepción cortaba el resto del ciclo. | Cada tarea es independiente. |
| Registro de pedidos a STOP | Guardaba la API key y el token completos en `stopRequest`. | Enmascarados (`****1234`); la URL sin token. |
| Commit | Cada 1 segundo, por timer. | Al terminar cada tarea (y cada CPE). |

Se **mantiene igual**:

* Las tablas, columnas y SQL de `logistica` (el visor y otros sistemas siguen funcionando).
* Las fechas que no vienen se guardan como `1899-12-30 00:00:00` (la fecha 0 de Delphi), que
  es lo que dejaba MyDAC. Configurable con `FECHA_VACIA=null`. **A verificar** contra los
  datos actuales de `logistica.stop` antes de pasar a producción.
* Horario, intervalo y ventana de días.
* Los CTG sin CPE en AFIP se reintentan en cada ciclo (como antes).

## Cambios por la versión actual del WSDL de AFIP

* `esSolicitanteCampo` ya no existe: se guarda `False`.
* Ferroviaria: `nroPrecinto` es una lista (se guarda separada por comas);
  `fechaHoraPartidaTren` y `cuitTransportistaTramo2` van a `fechaHoraPartida` y
  `cuitTransportista2`.
* La CPE se consulta por `nroCTG`: primero `consultarCPEAutomotor` y, si AFIP no la
  encuentra, `consultarCPEFerroviaria`.

## App web (reemplazo de CyTT y StopClient)

| Tema | Antes | Ahora |
|---|---|---|
| Login | CyTT: `logistica.users` con la contraseña cifrada (StringCrypt). StopClient: sin login, usaba el usuario de Windows. | Los dos con el login de `logistica.users` (mismo cifrado, clave en el `.env`). En `stopPending.user` se guarda el nombre del usuario logueado. |
| Cupos sin usuario | `INNER JOIN users`: un cupo con `stop.user` sin usuario no se veía. | `LEFT JOIN`: se ven todos. |
| Búsqueda y filtro | En CyTT el cuadro "Buscar" y el filtro por fecha no estaban implementados. | Búsqueda, filtro por estado, grano, fecha del turno y sin contrato. |
| Colores | Color por estado, más oscuro si no tenía contrato. | Color y nombre del estado; "Sin contrato" escrito en la columna. |
| Carga de pendientes | `INSERT` armado con `Format` (inyección SQL) y `DELETE ... IN (%s)` pegado. | Binds; se valida especie, fecha (desde hoy) y que las entidades existan. |
| Separadores de turnos | Renglones, puntos y comas. | También espacios, tabs y punto y coma; se descartan repetidos y códigos con caracteres raros. |
| "Cambiar contraseña", "Detalles", "Historial", "Establecer contrato" | Estaban en el menú de CyTT pero sin implementar. | Solo "Cambiar contraseña". |

## SQL del anterior que no se portaron (no se usaban)

`InsertCTG.sql`, `IsCtgNeeded.sql` (CTG viejo, reemplazado por CPE), `InsertAddendum.sql` y
`ObtainTurnContract.sql`. `stop_addendum` y `stop.user` los completa otro proceso (probablemente
triggers de MySQL a partir de `stopPending`); falta confirmarlo en la base.

## Secretos encontrados en el sistema anterior

Hay que **rotarlos** si el fuente circuló:

* API key de STOP escrita en `DataHandling.pas` (`SaveSettings`) y en `Server/Doc`.
* Contraseña de una casilla de correo en `Pending/StopClient.dpr`.
* Contraseña del certificado en `STOP/Auth/passwordCertificado.txt`.
* Usuario/contraseña de MySQL y Oracle en `StopServer.ini` / `DataHandling.dfm` (ofuscados,
  no cifrados).
