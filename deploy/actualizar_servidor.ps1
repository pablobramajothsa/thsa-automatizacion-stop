<#
.SYNOPSIS
    Actualiza Cupos STOP en el servidor a la ultima version de GitHub.

.DESCRIPTION
    En una consola de PowerShell COMO ADMINISTRADOR:

        powershell -ExecutionPolicy Bypass -File C:\apps\thsa-automatizacion-stop\deploy\actualizar_servidor.ps1

    Detiene StopWeb y StopSync, hace git pull, actualiza las dependencias, vuelve a
    arrancar los servicios y verifica la app web. No toca el .env, data\ ni la
    configuracion de los servicios (para eso, volver a ejecutar deploy\instalar_todo.ps1).
#>
[CmdletBinding()]
param(
    [int]$Puerto = 8090,
    [string]$Nssm = "C:\nssm\nssm.exe"
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"

function Paso([string]$t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Cyan }
function Ok([string]$t) { Write-Host "    [OK] $t" -ForegroundColor Green }
function Falla([string]$t) { Write-Host "    [ERROR] $t" -ForegroundColor Red; exit 1 }

if (-not (Test-Path $Nssm)) { Falla "No se encontro nssm.exe (indicar -Nssm <ruta>)" }
if (-not (Test-Path $VenvPy)) { Falla "No existe .venv: ejecutar primero deploy\instalar_todo.ps1" }
foreach ($n in "StopWeb", "StopSync") {
    if (-not (Get-Service -Name $n -ErrorAction SilentlyContinue)) {
        Falla "No existe el servicio ${n}: ejecutar primero deploy\instalar_todo.ps1"
    }
}

Paso "Deteniendo los servicios"
foreach ($n in "StopWeb", "StopSync") { & $Nssm stop $n | Out-Null }
Ok "StopWeb y StopSync detenidos"

Paso "Bajando la ultima version"
Push-Location $Root
git pull --ff-only
$rc = $LASTEXITCODE
Pop-Location
if ($rc -ne 0) { Falla "git pull fallo (revisar 'git status' en $Root). Los servicios quedaron detenidos." }
Ok (git -C $Root log -1 --format="%h %s")

Paso "Instalando dependencias"
& $VenvPy -m pip install --disable-pip-version-check -q -r (Join-Path $Root "requirements.txt")
if ($LASTEXITCODE -ne 0) { Falla "Fallo pip install. Los servicios quedaron detenidos." }
& $VenvPy -m compileall -q (Join-Path $Root "stop_sync") (Join-Path $Root "stop_web") | Out-Null
Ok "Dependencias al dia"

Paso "Arrancando y verificando"
foreach ($n in "StopWeb", "StopSync") { & $Nssm start $n | Out-Null }
$estado = $null
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    try { $estado = Invoke-RestMethod -Uri "http://127.0.0.1:$Puerto/api/estado" -TimeoutSec 5 -ErrorAction Stop; break }
    catch { }
}
if (-not $estado) { Falla "La app web no respondio en 60 s. Ver $Root\logs\stop_web_consola.log" }
Ok "App web respondiendo (version $($estado.version))"
Ok "StopSync: $((Get-Service StopSync).Status)"
