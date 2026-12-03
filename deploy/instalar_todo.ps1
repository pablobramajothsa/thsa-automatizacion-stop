<#
.SYNOPSIS
    Instala Cupos STOP (app web + servicio de sincronizacion) en un servidor Windows.

.DESCRIPTION
    Copiar este archivo al servidor (por ejemplo a C:\instaladores) y ejecutar en una
    consola de PowerShell abierta COMO ADMINISTRADOR:

        powershell -ExecutionPolicy Bypass -File C:\instaladores\instalar_todo.ps1

    Hace, saltando lo que ya este hecho (se puede ejecutar varias veces):
      1. Instala Python 3.13, Git, NSSM, Visual C++ Redistributable y Oracle Instant
         Client 19 (Algoritmo es Oracle 11g: python-oracledb necesita el modo thick).
      2. Clona el repositorio en -Carpeta (o hace git pull si ya existe).
      3. Permisos: la carpeta queda solo para administradores y la cuenta de los servicios
         (el .env tiene claves). Crea un .env minimo: AUTO_UPDATE=false (la sincronizacion
         arranca en pausa), la carpeta del Instant Client y el puerto.
      4. Crea .venv, instala requirements.txt y prueba que carga el cliente Oracle.
      5. Crea los servicios StopWeb (python -m stop_web) y StopSync
         (python -m stop_sync servicio) con NSSM y abre el puerto en el firewall.
      6. Arranca los servicios y verifica que la app web responde.

    El resto de la configuracion (bases, STOP, AFIP, clave de cifrado...) se carga despues
    en la pantalla Parametros: abrir http://localhost:<puerto> EN ESTE SERVIDOR.

    Con -Simular solo muestra que haria, sin instalar ni cambiar nada.
    Mensajes sin acentos a proposito: PowerShell 5.1 lee los .ps1 sin BOM como ANSI.
#>
[CmdletBinding()]
param(
    [string]$Carpeta = "C:\apps\thsa-automatizacion-stop",
    [string]$Repo = "https://github.com/pablobramajothsa/thsa-automatizacion-stop.git",
    [int]$Puerto = 8090,
    [ValidateSet("LocalService", "LocalSystem")]
    [string]$Cuenta = "LocalService",
    [switch]$Simular
)

$ErrorActionPreference = "Continue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = "SilentlyContinue"

$Descargas = "C:\instaladores"
$PythonUrl = "https://www.python.org/ftp/python/3.13.7/python-3.13.7-amd64.exe"
$NssmUrl = "https://nssm.cc/release/nssm-2.24.zip"
$NssmExe = "C:\nssm\nssm.exe"
$VcUrl = "https://aka.ms/vs/17/release/vc_redist.x64.exe"
$OracleUrl = "https://download.oracle.com/otn_software/nt/instantclient/1927000/instantclient-basic-windows.x64-19.27.0.0.0dbru.zip"
$OracleBase = "C:\oracle"
$OracleDir = "C:\oracle\instantclient_19_27"
$Servicios = @(
    @{ Nombre = "StopWeb"; Args = "-m stop_web"; Log = "stop_web_consola.log"; Parada = "10000"
       Titulo = "Cupos STOP - app web"
       Descripcion = "Visor de cupos, turnos sin CTG y Parametros. Puerto $Puerto." },
    @{ Nombre = "StopSync"; Args = "-m stop_sync servicio"; Log = "stop_sync_consola.log"; Parada = "15000"
       Titulo = "Cupos STOP - sincronizacion"
       Descripcion = "Sincroniza STOP, Algoritmo y AFIP CPE en la base logistica (reemplazo del StopServer)." }
)
$SID_ADMIN = "*S-1-5-32-544"
$SID_SYSTEM = "*S-1-5-18"
$SID_LOCALSERVICE = "*S-1-5-19"

function Paso([string]$t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Cyan }
function Ok([string]$t) { Write-Host "    [OK] $t" -ForegroundColor Green }
function Info([string]$t) { Write-Host "    $t" }
function Aviso([string]$t) { Write-Host "    [AVISO] $t" -ForegroundColor Yellow }
function Falla([string]$t) {
    Write-Host "    [ERROR] $t" -ForegroundColor Red
    Write-Host ""
    Write-Host "La instalacion se detuvo. Corregir lo indicado y volver a ejecutar este script." -ForegroundColor Red
    exit 1
}

function Actualizar-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
        [Environment]::GetEnvironmentVariable("Path", "User")
}

function Descargar([string]$url, [string]$destino) {
    New-Item -ItemType Directory -Force $Descargas | Out-Null
    if (Test-Path $destino) { Info "Ya descargado: $destino"; return }
    Info "Descargando $url"
    try { Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $destino -ErrorAction Stop }
    catch {
        Remove-Item $destino -Force -ErrorAction SilentlyContinue
        Falla ("No se pudo descargar ($($_.Exception.Message)). Si el servidor no tiene internet, " +
            "bajar el archivo en otra PC y copiarlo a $destino")
    }
}

function Buscar-Python {
    foreach ($p in @("C:\Program Files\Python313\python.exe", "C:\Program Files\Python312\python.exe",
            "C:\Program Files\Python311\python.exe")) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

function Tiene-VcRedist {
    $k = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" -ErrorAction SilentlyContinue
    return ($k -and $k.Installed -eq 1)
}

function Escuchando([int]$p) {
    return Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue | Select-Object -First 1
}

Write-Host "Instalacion de Cupos STOP (app web + sincronizacion)" -ForegroundColor Cyan
Write-Host "  Carpeta: $Carpeta   Puerto: $Puerto   Cuenta: $Cuenta"
if ($Simular) { Write-Host "  MODO SIMULACION: no se instala ni se modifica nada" -ForegroundColor Yellow }

$esAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $esAdmin -and -not $Simular) { Falla "Abrir PowerShell con 'Ejecutar como administrador'" }

# --- 1. Programas ---------------------------------------------------------------------

Paso "1/6 Programas necesarios"
Actualizar-Path

$python = Buscar-Python
if ($python) { Ok "Python: $python" }
elseif ($Simular) { Info "Se instalaria Python 3.13 (para todos los usuarios)" }
else {
    Descargar $PythonUrl "$Descargas\python-3.13.7-amd64.exe"
    Info "Instalando Python 3.13 (1-2 minutos)..."
    $p = Start-Process "$Descargas\python-3.13.7-amd64.exe" -Wait -PassThru `
        -ArgumentList "/quiet InstallAllUsers=1 PrependPath=1 Include_launcher=1 Include_test=0"
    Actualizar-Path
    $python = Buscar-Python
    if (-not $python) { Falla "La instalacion de Python fallo (codigo $($p.ExitCode))" }
    Ok "Python instalado: $python"
}

$git = Get-Command git -ErrorAction SilentlyContinue
if ($git) { Ok "Git: $($git.Source)" }
elseif ($Simular) { Info "Se instalaria Git (ultima version de Git for Windows)" }
else {
    try {
        $rel = Invoke-RestMethod "https://api.github.com/repos/git-for-windows/git/releases/latest" -ErrorAction Stop
        $asset = $rel.assets | Where-Object name -match '^Git-[\d.]+-64-bit\.exe$' | Select-Object -First 1
    } catch { Falla "No se pudo consultar la ultima version de Git: $($_.Exception.Message)" }
    Descargar $asset.browser_download_url "$Descargas\$($asset.name)"
    Info "Instalando Git..."
    $p = Start-Process "$Descargas\$($asset.name)" -Wait -PassThru `
        -ArgumentList "/VERYSILENT /NORESTART /NOCANCEL /SP- /SUPPRESSMSGBOXES"
    Actualizar-Path
    $git = Get-Command git -ErrorAction SilentlyContinue
    if (-not $git) { Falla "La instalacion de Git fallo (codigo $($p.ExitCode))" }
    Ok "Git instalado: $($git.Source)"
}

if (Test-Path $NssmExe) { Ok "NSSM: $NssmExe" }
elseif ($Simular) { Info "Se instalaria NSSM 2.24 en $NssmExe" }
else {
    Descargar $NssmUrl "$Descargas\nssm-2.24.zip"
    Expand-Archive "$Descargas\nssm-2.24.zip" "$Descargas\nssm" -Force
    New-Item -ItemType Directory -Force (Split-Path $NssmExe) | Out-Null
    Copy-Item "$Descargas\nssm\nssm-2.24\win64\nssm.exe" $NssmExe -Force
    if (-not (Test-Path $NssmExe)) { Falla "No se pudo copiar nssm.exe" }
    Ok "NSSM instalado: $NssmExe"
}

if (Tiene-VcRedist) { Ok "Visual C++ Redistributable x64" }
elseif ($Simular) { Info "Se instalaria Visual C++ Redistributable x64 (lo necesita el Instant Client)" }
else {
    Descargar $VcUrl "$Descargas\vc_redist.x64.exe"
    Info "Instalando Visual C++ Redistributable..."
    $p = Start-Process "$Descargas\vc_redist.x64.exe" -Wait -PassThru -ArgumentList "/install /quiet /norestart"
    if (-not (Tiene-VcRedist)) { Falla "La instalacion de Visual C++ Redistributable fallo (codigo $($p.ExitCode))" }
    Ok "Visual C++ Redistributable instalado"
}

if (Test-Path (Join-Path $OracleDir "oci.dll")) { Ok "Oracle Instant Client: $OracleDir" }
elseif ($Simular) { Info "Se instalaria Oracle Instant Client 19.27 (Basic x64) en $OracleDir" }
else {
    Descargar $OracleUrl "$Descargas\instantclient-basic-19.27.zip"
    Info "Descomprimiendo Oracle Instant Client..."
    New-Item -ItemType Directory -Force $OracleBase | Out-Null
    Expand-Archive "$Descargas\instantclient-basic-19.27.zip" $OracleBase -Force
    if (-not (Test-Path (Join-Path $OracleDir "oci.dll"))) { Falla "No se encontro oci.dll en $OracleDir" }
    Ok "Oracle Instant Client instalado: $OracleDir"
}
if (-not $Simular) {
    # Carpeta propia de configuracion de red: la app la usa siempre (TNS_ADMIN de otros
    # clientes Oracle del servidor no se toma). Ahi puede ir un tnsnames.ora si hace falta.
    New-Item -ItemType Directory -Force (Join-Path $OracleDir "network\admin") | Out-Null
}

# --- 2. Codigo ------------------------------------------------------------------------

Paso "2/6 Codigo"
foreach ($s in $Servicios) {
    $svc = Get-Service -Name $s.Nombre -ErrorAction SilentlyContinue
    if ($svc -and $svc.Status -ne "Stopped") {
        if ($Simular) { Info "Se detendria el servicio $($s.Nombre) para actualizarlo" }
        else { Info "Deteniendo $($s.Nombre)..."; & $NssmExe stop $s.Nombre | Out-Null }
    }
}
if (Test-Path (Join-Path $Carpeta ".git")) {
    if ($Simular) { Info "Se haria git pull en $Carpeta" }
    else {
        Push-Location $Carpeta
        git pull --ff-only
        $rc = $LASTEXITCODE
        Pop-Location
        if ($rc -ne 0) { Falla "git pull fallo en $Carpeta (revisar 'git status')" }
        Ok "Repositorio actualizado en $Carpeta"
    }
} elseif ((Test-Path $Carpeta) -and (Get-ChildItem $Carpeta -Force | Select-Object -First 1)) {
    Falla "$Carpeta existe y no esta vacia, pero no es un repositorio git. Usar otra con -Carpeta"
} elseif ($Simular) {
    Info "Se clonaria $Repo en $Carpeta"
} else {
    Info "Clonando $Repo"
    New-Item -ItemType Directory -Force (Split-Path $Carpeta) | Out-Null
    git clone $Repo $Carpeta
    if ($LASTEXITCODE -ne 0) { Falla "git clone fallo (acceso a internet / GitHub)" }
    Ok "Repositorio clonado en $Carpeta"
}

# --- 3. Permisos y .env ------------------------------------------------------------------

Paso "3/6 Permisos y configuracion (.env)"
$envFile = Join-Path $Carpeta ".env"
$dirData = Join-Path $Carpeta "data"
$dirLogs = Join-Path $Carpeta "logs"
if ($Simular) {
    Info "La carpeta quedaria solo para Administradores, SYSTEM y la cuenta de los servicios"
    Info "La cuenta $Cuenta podria escribir el .env (pantalla Parametros), data\ y logs\"
} else {
    New-Item -ItemType Directory -Force $dirData, $dirLogs | Out-Null
    # Sin herencia: el .env, data\ (certificado de AFIP, ticket) y logs\ no los lee cualquier usuario.
    icacls $Carpeta /inheritance:r /grant:r "${SID_ADMIN}:(OI)(CI)F" "${SID_SYSTEM}:(OI)(CI)F" /Q | Out-Null
    if ($LASTEXITCODE -ne 0) { Falla "No se pudieron ajustar los permisos de $Carpeta" }
    if ($Cuenta -eq "LocalService") {
        # Lectura del codigo; en la raiz, crear y reemplazar archivos (el .env se escribe
        # con un .env.tmp y un reemplazo atomico); data\ y logs\ con escritura.
        icacls $Carpeta /grant "${SID_LOCALSERVICE}:(OI)(CI)RX" /Q | Out-Null
        icacls $Carpeta /grant "${SID_LOCALSERVICE}:(M)" /Q | Out-Null
        icacls $Carpeta /grant "${SID_LOCALSERVICE}:(OI)(NP)(IO)M" /Q | Out-Null
        icacls $dirData /grant "${SID_LOCALSERVICE}:(OI)(CI)M" /Q | Out-Null
        icacls $dirLogs /grant "${SID_LOCALSERVICE}:(OI)(CI)M" /Q | Out-Null
    }
    Ok "Permisos: Administradores, SYSTEM y $Cuenta"
}

if (Test-Path $envFile) {
    Ok ".env ya existe: no se modifica (se edita desde la pantalla Parametros)"
    if (-not (Select-String -Path $envFile -Pattern '^ORACLE_CLIENT_LIB_DIR=.+' -Quiet)) {
        Aviso "El .env no tiene ORACLE_CLIENT_LIB_DIR: cargar $OracleDir en Parametros > Algoritmo (Oracle)"
    }
} elseif ($Simular) {
    Info "Se crearia .env con AUTO_UPDATE=false, ORACLE_CLIENT_LIB_DIR=$OracleDir y WEB_PORT=$Puerto"
} else {
    $lineas = @(
        "# Generado por deploy\instalar_todo.ps1 el $(Get-Date -Format 'dd/MM/yyyy HH:mm').",
        "# El resto se carga en la pantalla Parametros: abrir http://localhost:$Puerto en este servidor.",
        "# La sincronizacion arranca en pausa: activarla en Parametros > Servicio de sincronizacion.",
        "AUTO_UPDATE=false",
        "ORACLE_CLIENT_LIB_DIR='$OracleDir'",
        "WEB_PORT=$Puerto"
    )
    [IO.File]::WriteAllLines($envFile, [string[]]$lineas, (New-Object Text.UTF8Encoding($false)))
    Ok ".env creado (sincronizacion en pausa, Instant Client, puerto $Puerto)"
}

# --- 4. Entorno de Python -------------------------------------------------------------

Paso "4/6 Entorno de Python"
$venvPy = Join-Path $Carpeta ".venv\Scripts\python.exe"
if ($Simular) {
    Info "Se crearia .venv e instalaria requirements.txt"
} else {
    if (-not (Test-Path $venvPy)) {
        & $python -m venv (Join-Path $Carpeta ".venv")
        if ($LASTEXITCODE -ne 0) { Falla "No se pudo crear .venv" }
    }
    & $venvPy -m pip install --disable-pip-version-check -q --upgrade pip | Out-Null
    & $venvPy -m pip install --disable-pip-version-check -q -r (Join-Path $Carpeta "requirements.txt")
    if ($LASTEXITCODE -ne 0) { Falla "Fallo pip install -r requirements.txt" }
    # La cuenta del servicio no puede escribir los .pyc: se compilan ahora.
    & $venvPy -m compileall -q (Join-Path $Carpeta "stop_sync") (Join-Path $Carpeta "stop_web") | Out-Null
    Ok "Dependencias instaladas"
    $version = & $venvPy -c "import oracledb, sys; oracledb.init_oracle_client(lib_dir=sys.argv[1]); print('.'.join(map(str, oracledb.clientversion())))" $OracleDir 2>&1
    if ($LASTEXITCODE -ne 0) { Falla "python-oracledb no pudo cargar el Instant Client: $version" }
    Ok "Cliente Oracle (modo thick): $version"
}

# --- 5. Servicios y firewall ------------------------------------------------------------

Paso "5/6 Servicios de Windows"
$ocupado = Escuchando $Puerto
if ($ocupado) {
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($ocupado.OwningProcess)"
    if ("$($proc.CommandLine)" -notmatch 'stop_web') {
        Falla "El puerto $Puerto lo usa otra aplicacion ($($proc.Name), PID $($proc.ProcessId)). Usar -Puerto <otro>"
    }
    if ($Simular) { Info "Hay otra instancia de la app web en el puerto ${Puerto}: se detendria" }
    else {
        Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
        Aviso "Habia otra instancia de la app web en el puerto ${Puerto}: se detuvo"
    }
}

foreach ($s in $Servicios) {
    $n = $s.Nombre
    if ($Simular) { Info "Se crearia o actualizaria el servicio $n ($($s.Args))"; continue }
    if (-not (Get-Service -Name $n -ErrorAction SilentlyContinue)) {
        & $NssmExe install $n $venvPy | Out-Null
        if ($LASTEXITCODE -ne 0) { Falla "nssm install $n fallo" }
    } else {
        & $NssmExe set $n Application $venvPy | Out-Null
    }
    $config = @(
        @("AppParameters", $s.Args),
        @("AppDirectory", $Carpeta),
        @("DisplayName", $s.Titulo),
        @("Description", $s.Descripcion),
        @("Start", "SERVICE_AUTO_START"),
        @("AppStdout", (Join-Path $dirLogs $s.Log)),
        @("AppStderr", (Join-Path $dirLogs $s.Log)),
        @("AppRotateFiles", "1"),
        @("AppRotateOnline", "1"),
        @("AppRotateBytes", "10485760"),
        @("AppExit", "Default", "Restart"),
        @("AppRestartDelay", "10000"),
        @("AppStopMethodConsole", $s.Parada),
        @("AppEnvironmentExtra", "PYTHONIOENCODING=utf-8")
    )
    foreach ($c in $config) {
        & $NssmExe set $n @c | Out-Null
        if ($LASTEXITCODE -ne 0) { Falla "nssm set $n $($c[0]) fallo" }
    }
    if ($Cuenta -eq "LocalService") {
        # '""': PowerShell 5.1 descarta los argumentos vacios; asi nssm recibe la clave vacia.
        & $NssmExe set $n ObjectName "NT AUTHORITY\LocalService" '""' | Out-Null
    } else {
        & $NssmExe set $n ObjectName "LocalSystem" | Out-Null
    }
    if ($LASTEXITCODE -ne 0) { Falla "No se pudo asignar la cuenta $Cuenta a $n" }
    Ok "Servicio $n ($($s.Titulo))"
}

$regla = "Cupos STOP (TCP $Puerto)"
if (Get-NetFirewallRule -DisplayName $regla -ErrorAction SilentlyContinue) { Ok "Firewall: la regla '$regla' ya existe" }
elseif ($Simular) { Info "Se abriria el puerto $Puerto en el firewall (perfiles Dominio y Privado)" }
else {
    New-NetFirewallRule -DisplayName $regla -Direction Inbound -Protocol TCP -LocalPort $Puerto `
        -Action Allow -Profile Domain, Private -ErrorAction Stop | Out-Null
    Ok "Firewall: regla '$regla' creada (perfiles Dominio y Privado)"
}

# --- 6. Arranque ----------------------------------------------------------------------

Paso "6/6 Arranque y verificacion"
if ($Simular) {
    Info "Se arrancarian StopWeb y StopSync y se verificaria http://127.0.0.1:$Puerto/api/estado"
    Write-Host ""
    Write-Host "Simulacion terminada. Para instalar, ejecutar sin -Simular." -ForegroundColor Green
    exit 0
}
foreach ($s in $Servicios) { & $NssmExe start $s.Nombre | Out-Null }
$estado = $null
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    try { $estado = Invoke-RestMethod -Uri "http://127.0.0.1:$Puerto/api/estado" -TimeoutSec 5 -ErrorAction Stop; break }
    catch { }
}
if (-not $estado) { Falla "La app web no respondio en 60 s. Ver $dirLogs\stop_web_consola.log y 'Get-Service StopWeb'" }
Ok "App web respondiendo (version $($estado.version))"
$sync = Get-Service StopSync
if ($sync.Status -eq "Running") { Ok "StopSync corriendo (en pausa hasta activar la sincronizacion)" }
else { Aviso "StopSync quedo en estado $($sync.Status). Ver $dirLogs\stop_sync_consola.log" }

Write-Host ""
Write-Host "Instalacion terminada." -ForegroundColor Green
if (-not $estado.configurado) {
    Write-Host ""
    Write-Host "  FALTA CONFIGURAR: abrir en ESTE servidor  http://localhost:$Puerto" -ForegroundColor Yellow
    Write-Host "  (sin usuario mientras no este configurada) y cargar al menos la base logistica"
    Write-Host "  y la clave de cifrado de contrasenas. Despues, el resto con usuario administrador."
}
Write-Host "  Desde la red: http://$($env:COMPUTERNAME):$Puerto"
Write-Host "  Logs:         $dirLogs"
Write-Host "  Actualizar:   powershell -ExecutionPolicy Bypass -File $Carpeta\deploy\actualizar_servidor.ps1"
