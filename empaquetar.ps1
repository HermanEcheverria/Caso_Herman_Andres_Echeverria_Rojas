# Genera el ZIP de la ULTIMA VERSION: exactamente el ultimo commit publicado en GitHub.
# Uso:  .\empaquetar.ps1   ->  ..\<repo>_<commit>.zip  e imprime el identificador del commit
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Leaf (git rev-parse --show-toplevel)

if (git status --porcelain) {
    Write-Host "Hay cambios sin commit; haga commit y push antes de empaquetar:" -ForegroundColor Yellow
    git status --short
    exit 1
}
git fetch -q origin
$local = git rev-parse HEAD
$remoto = git rev-parse '@{u}'
if ($local -ne $remoto) {
    Write-Host "El commit local no coincide con GitHub; ejecute git push primero." -ForegroundColor Yellow
    exit 1
}

$corto = git rev-parse --short HEAD
$zip = Join-Path (Split-Path (Get-Location)) "${repo}_$corto.zip"
git archive --format=zip --prefix="$repo/" -o $zip HEAD
Write-Host "ZIP listo:  $zip" -ForegroundColor Green
Write-Host "Commit:     $local"
Write-Host ("Mensaje:    " + (git log -1 --format='%s'))
