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
# Accesos viejos: "POS Uniformes" y "Actualizar POS", tambien sus copias
# ("POS Uniformes - copia", "... - Acceso directo") y los del Escritorio de
# todos los usuarios (Public), que es donde suelen quedar los que no se iban.
$escritorios = @($desktop, [Environment]::GetFolderPath("CommonDesktopDirectory")) | Where-Object { $_ } | Select-Object -Unique
$viejos = @(foreach ($e in $escritorios) {
    Get-ChildItem -LiteralPath $e -Filter "*.lnk" -ErrorAction SilentlyContinue |
        Where-Object { ($_.BaseName -like "POS Uniformes*") -or ($_.BaseName -like "Actualizar POS*") } |
        ForEach-Object { $_.FullName }
})

# Solo los accesos que abren ESTE repo cuentan como "nuestros": su destino (o
# sus argumentos, si abren python o cmd) esta dentro de la carpeta del POS, o
# es uno de nuestros .bat. Un acceso que apunte a otra cosa no se toca.
function Es-Nuestro($ruta) {
    if (-not (Test-Path -LiteralPath $ruta)) { return $false }
    $l = $shell.CreateShortcut($ruta)
    $t = "$($l.TargetPath)"
    $a = "$($l.Arguments)"
    if (($t -like "*\scripts\abrir_pos.bat") -or ($t -like "*\scripts\actualizar_pc_principal.bat")) { return $true }
    if ($t -like "*\POSUniformes-*.exe") { return $true }               # el POS empaquetado (build de Windows)
    if ($t -like "$repo\*") { return $true }
    return ($a -like "*$repo\*")
}

# El kiosko en ESTA misma PC: "Kiosko MAXIMODA" en el Escritorio (Dany, 02/12:
# "oficina maximoda no me crea el acceso directo de satelite en la pc
# principal"). Va antes del -SoloSiExiste: no depende del acceso de la oficina.
# Si el lanzador del kiosko no esta instalado aqui, se copia de lo publicado
# (C:\pos_updates), igual que instalar_kiosko_aqui.bat. Solo se crea si falta:
# el lanzador corrige su icono al abrir.
try {
    $kioskoDir = "C:\PresupuestosSatelite"
    $kioskoBat = Join-Path $kioskoDir "lanzador_satelite.bat"
    $publicado = "C:\pos_updates"
    $pubBat = Join-Path $publicado "lanzador_satelite.bat"
    $pubPs1 = Join-Path $publicado "lanzador_satelite.ps1"
    if (-not (Test-Path $kioskoBat) -and (Test-Path $pubBat) -and (Test-Path $pubPs1)) {
        New-Item -ItemType Directory -Force -Path $kioskoDir | Out-Null
        Copy-Item -LiteralPath $pubBat -Destination $kioskoDir -Force
        Copy-Item -LiteralPath $pubPs1 -Destination $kioskoDir -Force
        Write-Host "Lanzador del kiosko instalado en $kioskoDir"
    }
    $kiosko = Join-Path $desktop "Kiosko MAXIMODA.lnk"
    if ((Test-Path $kioskoBat) -and -not (Test-Path $kiosko)) {
        $lk = $shell.CreateShortcut($kiosko)
        $lk.TargetPath = $kioskoBat
        $lk.WorkingDirectory = $kioskoDir
        $lk.Description = "Abre el kiosko MAXIMODA (se actualiza solo)"
        $iconoK = Join-Path $repo "assets\kiosko_maximoda.ico"
        if (Test-Path $iconoK) { $lk.IconLocation = "$iconoK,0" }
        $lk.Save()
        Write-Host "Acceso al dia en el Escritorio: Kiosko MAXIMODA"
    }
} catch {
    Write-Host "No se pudo revisar el acceso del kiosko: $($_.Exception.Message)"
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

# Limpieza: los accesos viejos se retiran si son de este repo (Dany, 02/12:
# "no borraron los anteriores"). Uno que apunte a otra cosa no se toca.
foreach ($v in $viejos) {
    if (Es-Nuestro $v) {
        Remove-Item -LiteralPath $v -Force -ErrorAction SilentlyContinue
        if (Test-Path -LiteralPath $v) {
            Write-Host "No se pudo quitar (falta permiso de administrador): $v"
        } else {
            Write-Host "Retirado el acceso viejo: $([System.IO.Path]::GetFileNameWithoutExtension($v))"
        }
    } else {
        Write-Host "Se deja (no abre este POS): $v"
    }
}
