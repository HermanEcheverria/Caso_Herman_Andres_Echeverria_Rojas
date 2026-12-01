# Arranca todo el proyecto con un solo comando (Windows):
#   1. Docker: PostgreSQL, portal, worker http (Novex, Batres) y Adminer
#   2. Abre el portal en el navegador
#   3. Worker de navegador (PedidosYa, GNC, Farmacosto): abre Google Chrome con el perfil
#      del proyecto y atiende los escaneos que se lancen desde el portal.
# Uso:  powershell -ExecutionPolicy Bypass -File .\iniciar.ps1      (deje esta ventana abierta)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

$puerto = 8000
$linea = Select-String -Path .env -Pattern '^APP_PORT=(\d+)' | Select-Object -First 1
if ($linea) { $puerto = $linea.Matches[0].Groups[1].Value }

Write-Host "[1/3] Levantando Docker (portal, PostgreSQL, worker http)..." -ForegroundColor Cyan
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { throw "docker compose fallo: revise que Docker Desktop este abierto" }

Write-Host "[2/3] Esperando el portal en http://localhost:$puerto ..." -ForegroundColor Cyan
for ($i = 0; $i -lt 60; $i++) {
    try { Invoke-WebRequest "http://127.0.0.1:$puerto/salud" -UseBasicParsing -TimeoutSec 2 | Out-Null; break }
    catch { Start-Sleep 2 }
}
Start-Process "http://localhost:$puerto"

Write-Host "[3/3] Worker de navegador (PedidosYa, GNC, Farmacosto)..." -ForegroundColor Cyan
if (-not (Test-Path .venv)) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install -q -r requirements-navegador.txt
Write-Host "Listo. Lance los escaneos desde el portal (Configuracion > Escanear ahora)." -ForegroundColor Green
Write-Host "Deje esta ventana abierta; si un sitio pide verificacion, completela en la ventana de Chrome." -ForegroundColor Green
& .\.venv\Scripts\python.exe -m recolectores.worker --tipo navegador
