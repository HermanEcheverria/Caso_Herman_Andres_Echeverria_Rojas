# Genera el ZIP de la ULTIMA VERSION (ultimo commit) para la entrega.
# Uso:  .\empaquetar.ps1        -> ..\<repo>_<fecha>.zip
$ErrorActionPreference = 'Stop'
$repo  = Split-Path -Leaf (git rev-parse --show-toplevel)
$fecha = Get-Date -Format 'yyyyMMdd_HHmm'
$zip   = Join-Path (Split-Path (Get-Location)) "${repo}_$fecha.zip"

$pendiente = git status --porcelain
if ($pendiente) {
    Write-Host "OJO: hay cambios sin commit (no entran al ZIP):" -ForegroundColor Yellow
    $pendiente
    $r = Read-Host "Hacer commit de todo ahora? (s/n)"
    if ($r -eq 's') {
        $m = Read-Host "Mensaje del commit"
        git add -A; git commit -m $m
        if (git remote) { git push }
    }
}

git archive --format=zip --prefix="$repo/" -o $zip HEAD
Write-Host "ZIP listo: $zip" -ForegroundColor Green
Write-Host ("Commit: " + (git log -1 --format='%h %s'))
