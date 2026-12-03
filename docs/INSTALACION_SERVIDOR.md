# Instalación en el servidor de testing

| Dato | Valor |
|---|---|
| Servidor | `192.168.16.39` (`TH-SRV-PPRD.THSA.LOCAL`), Windows |
| Puerto de la app web | **8090** (el 8000-8002 son de otras apps) |
| URL | `http://192.168.16.39:8090` |
| Carpeta | `C:\apps\thsa-automatizacion-stop` |
| Servicios de Windows (NSSM) | `StopWeb` (app web) y `StopSync` (sincronización), arranque automático, cuenta `LocalService` |
| Logs | `C:\apps\thsa-automatizacion-stop\logs\` |

La instalación la hace un **administrador del servidor por Escritorio Remoto** (desde otro
equipo WinRM da "Acceso denegado").

## Instalación en un paso

1. Copiar [`deploy\instalar_todo.ps1`](../deploy/instalar_todo.ps1) al servidor (por
   Escritorio Remoto se puede copiar y pegar el archivo), por ejemplo a
   `C:\instaladores\instalar_todo.ps1`.
2. Abrir PowerShell con **Ejecutar como administrador** y ejecutar (primero, si se quiere,
   con `-Simular` para ver qué haría sin tocar nada):

   ```powershell
   powershell -ExecutionPolicy Bypass -File C:\instaladores\instalar_todo.ps1
   ```

El script, salteando lo que ya esté hecho:

1. instala Python 3.13, Git, NSSM, el Visual C++ Redistributable y **Oracle Instant Client
   19** en `C:\oracle\instantclient_19_27` (Algoritmo es Oracle 11g: hace falta el modo
   thick y los clientes 21/23 ya no conectan a 11g);
2. clona el repositorio (es público, no pide login) o hace `git pull`;
3. deja la carpeta solo para Administradores, SYSTEM y la cuenta de los servicios (el
   `.env` y `data\` tienen claves y el certificado de AFIP) y crea un `.env` mínimo:
   `AUTO_UPDATE=false`, `ORACLE_CLIENT_LIB_DIR` y `WEB_PORT`;
4. crea `.venv`, instala `requirements.txt` y prueba que python-oracledb carga el cliente;
5. crea los servicios `StopWeb` y `StopSync` y abre el puerto 8090 en el firewall
   (perfiles Dominio y Privado);
6. arranca los servicios y comprueba `http://127.0.0.1:8090/api/estado`.

Opciones: `-Puerto`, `-Carpeta`, `-Cuenta LocalSystem` (si `LocalService` tuviera
problemas de permisos), `-Simular`.

## Configurar

En el **mismo servidor** (por Escritorio Remoto) abrir `http://localhost:8090`. Mientras
falte configurar, la pantalla **Parámetros** se abre sin usuario. Cargar:

1. **Acceso a la app:** clave de cifrado de contraseñas y los administradores (`WEB_ADMINS`).
2. **Base logística (MySQL)** → *Probar conexión* → **Guardar parámetros**.

Con eso la app queda configurada: ingresar con un usuario de logística administrador y
completar **Algoritmo (Oracle)**, **STOP** y **AFIP** (con *Subir certificado* para el
`.pfx`), probando cada grupo. Desde las otras PC: `http://192.168.16.39:8090`.

> **La sincronización arranca en pausa** (`AUTO_UPDATE=false`). Antes de activarla en
> *Parámetros → Servicio de sincronización*, confirmar contra qué base apunta y que el
> StopServer viejo no esté sincronizando la misma base. Además AFIP da un solo ticket WSAA
> vigente por certificado: si el viejo usa el mismo, este recibe
> `coe.alreadyAuthenticated` hasta que venza (≤ 12 h).

Los parámetros marcados *Requiere reiniciar* se aplican con:

```powershell
C:\nssm\nssm.exe restart StopWeb; C:\nssm\nssm.exe restart StopSync
```

## Operación

| Tarea | Comando (PowerShell como administrador) |
|---|---|
| Estado | `Get-Service StopWeb, StopSync` |
| Reiniciar | `C:\nssm\nssm.exe restart StopWeb` / `StopSync` |
| Ver logs | `Get-Content C:\apps\thsa-automatizacion-stop\logs\stop_sync.log -Tail 50 -Wait` |
| Probar conexiones | `cd C:\apps\thsa-automatizacion-stop; .venv\Scripts\python -m stop_sync probar` |
| Actualizar | `powershell -ExecutionPolicy Bypass -File C:\apps\thsa-automatizacion-stop\deploy\actualizar_servidor.ps1` |
| Desinstalar | `C:\nssm\nssm.exe remove StopWeb confirm`, ídem `StopSync`, y `Remove-NetFirewallRule -DisplayName "Cupos STOP (TCP 8090)"` |

`actualizar_servidor.ps1` detiene los servicios, hace `git pull`, actualiza las
dependencias, los vuelve a arrancar y verifica la app. No toca el `.env` ni `data\`.

## Problemas frecuentes

| Síntoma | Causa probable |
|---|---|
| Desde otra PC dice "todavía no está configurada" | Falta cargar Parámetros desde el mismo servidor (`http://localhost:8090`). |
| Desde otra PC no conecta, en el servidor sí | Firewall: la regla abre solo los perfiles Dominio y Privado. |
| `DPI-1047` / `DPI-1050` al probar Oracle | Falta el Instant Client 19 o `ORACLE_CLIENT_LIB_DIR` apunta a otro cliente. |
| Un servicio arranca y se detiene | Ver `logs\stop_web_consola.log` / `stop_sync_consola.log`. Si es de permisos, reinstalar con `-Cuenta LocalSystem`. |
| Parámetros no guarda ("Permission denied") | La cuenta del servicio no puede escribir el `.env`: volver a ejecutar `instalar_todo.ps1` (reaplica los permisos). |
