# Deja EL acceso directo del Escritorio de la oficina (antes "POS Uniformes"):
#   "Oficina MAXIMODA" -> busca actualizaciones y abre el POS (abrir_pos.bat)
# Correr una vez con: scripts\crear_accesos_principal.bat
# Con -SoloSiExiste (lo usa postactualizacion en cada actualizacion) solo
# corrige el nombre y el icono donde ya habia acceso; no crea uno nuevo.
# (Dany, 02/12: "POS Uniformes era la principal, pero ahora paso a ser mi
# oficina". Solo cambia lo visible: carpetas y archivos siguen igual.)
param([switch]$SoloSiExiste)

$repo = Split-Path -Parent $PSScriptRoot
$desktop = [Environment]::GetFolderPath("Desktop")
if (-not $desktop) { exit 0 }
$shell = New-Object -ComObject WScript.Shell
$icono = Join-Path $repo "assets\oficina_maximoda.ico"
if (-not (Test-Path $icono)) { $icono = Join-Path $repo "assets\app_icon.ico" }
$destino = Join-Path $repo "scripts\abrir_pos.bat"
$nuevo = Join-Path $desktop "Oficina MAXIMODA.lnk"
$viejos = @("POS Uniformes.lnk", "Actualizar POS.lnk") | ForEach-Object { Join-Path $desktop $_ }

# Solo los accesos que abren ESTE repo cuentan como "nuestros".
function Es-Nuestro($ruta) {
    if (-not (Test-Path $ruta)) { return $false }
    $t = $shell.CreateShortcut($ruta).TargetPath
    return ($t -like "*\scripts\abrir_pos.bat") -or ($t -like "*\scripts\actualizar_pc_principal.bat")
}

$habia = (Test-Path $nuevo) -or (@($viejos | Where-Object { Es-Nuestro $_ }).Count -gt 0)
if ($SoloSiExiste -and -not $habia) { exit 0 }

$iconLoc = "$icono,0"
$rehacer = -not (Test-Path $nuevo)
if (-not $rehacer) {
    $actual = $shell.CreateShortcut($nuevo)
    $rehacer = ($actual.TargetPath -ne $destino) -or ($actual.IconLocation -ne $iconLoc)
}
if ($rehacer) {
    $lnk = $shell.CreateShortcut($nuevo)
    $lnk.TargetPath = $destino
    $lnk.WorkingDirectory = $repo
    $lnk.Description = "Busca actualizaciones y abre el POS"
    $lnk.IconLocation = $iconLoc
    $lnk.Save()
    Write-Host "Acceso al dia en el Escritorio: Oficina MAXIMODA"
}

# Limpieza: los accesos viejos ("POS Uniformes", "Actualizar POS") se retiran
# si son de este repo. Uno que apunte a otra cosa no se toca.
foreach ($v in $viejos) {
    if (Es-Nuestro $v) {
        Remove-Item $v -Force
        Write-Host "Retirado el acceso viejo: $([System.IO.Path]::GetFileNameWithoutExtension($v))"
    }
}
