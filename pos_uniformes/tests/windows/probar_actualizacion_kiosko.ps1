# Prueba de punta a punta de la actualizacion del kiosko, en un Windows de
# verdad y con carpetas falsas (la corre GitHub en cada PR que toca el
# lanzador o la publicacion; tambien se puede correr a mano en cualquier PC
# con Windows: no toca C:\pos_updates ni el kiosko instalado).
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tests\windows\probar_actualizacion_kiosko.ps1
#
# Que hace: arma builds falsas (un .exe, archivos grandes que no cambian y
# uno chico que si), las publica con el publicar_satelite.ps1 real a una
# carpeta compartida de prueba, y corre el lanzador_satelite.ps1 real con
# LOCALAPPDATA apuntando a otra carpeta. Revisa:
#   - que de la red solo baje lo que cambio;
#   - que una copia que no cuadra con la lista de huellas no se use;
#   - que cierre la app abierta antes de cambiar de carpeta;
#   - que una carpeta ocupada no deje al kiosko a medias;
#   - que un apagon a medio cambio se arregle solo al abrir;
#   - que siga entendiendo lo publicado por una PC principal sin lista.

param([string]$Raiz = "")

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$scripts = (Resolve-Path (Join-Path $PSScriptRoot "..\..\scripts")).Path
if (-not $Raiz) {
    $base = $env:RUNNER_TEMP
    if (-not $base) { $base = [System.IO.Path]::GetTempPath() }
    $Raiz = Join-Path $base "kiosko_prueba"
}
if (Test-Path $Raiz) { Remove-Item $Raiz -Recurse -Force }
New-Item -ItemType Directory -Path $Raiz | Out-Null
$Raiz = (Resolve-Path $Raiz).Path
Set-Location $Raiz

$updates = Join-Path $Raiz "pos_updates"
$publicado = Join-Path $updates "PresupuestosSatelite"
$dist = Join-Path $Raiz "dist"
$kiosko = Join-Path $Raiz "kiosko"
$localApp = Join-Path $Raiz "localappdata"
$appDir = Join-Path $localApp "PresupuestosSatelite\app"
$prepDir = "$appDir.prep"
$viejaDir = "$appDir.vieja"
foreach ($d in @($updates, $dist, $kiosko, $localApp)) { New-Item -ItemType Directory -Path $d | Out-Null }

$fallas = New-Object System.Collections.Generic.List[string]
function Revisar($ok, $que) {
    if ($ok) {
        Write-Host "   ok     $que" -ForegroundColor Green
    } else {
        Write-Host "   FALLA  $que" -ForegroundColor Red
        $fallas.Add($que)
    }
}
function Titulo($t) {
    Write-Host ""
    Write-Host "=== $t ===" -ForegroundColor Cyan
}

# --- La carpeta compartida de prueba ----------------------------------------
# El lanzador arma la ruta como \\<servidor>\pos_updates\PresupuestosSatelite.
$compartida = $false
try {
    New-SmbShare -Name "pos_updates" -Path $updates -FullAccess "Everyone" -ErrorAction Stop | Out-Null
    $compartida = $true
    $servidor = "localhost"
} catch {
    # Sin permiso para compartir: el recurso administrativo C$ da la misma ruta.
    $servidor = "localhost\" + (Split-Path $updates).Replace(":", "$")
}
Write-Host "Carpeta compartida de prueba: \\$servidor\pos_updates"
if (-not (Test-Path "\\$servidor\pos_updates")) {
    Write-Host "*** No se alcanza \\$servidor\pos_updates: no se puede probar. ***" -ForegroundColor Red
    exit 1
}

function Invoke-Guion($guion, [string[]]$argumentos) {
    $out = Join-Path $Raiz "salida.txt"
    $err = Join-Path $Raiz "errores.txt"
    $lista = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$guion`"")
    foreach ($a in $argumentos) { if ($a -like "-*") { $lista += $a } else { $lista += "`"$a`"" } }
    $p = Start-Process powershell.exe -ArgumentList $lista -NoNewWindow -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err
    $null = $p.Handle   # sin esto, PowerShell 5.1 pierde el codigo de salida
    $p.WaitForExit()
    $texto = [System.IO.File]::ReadAllText($out)
    $errores = [System.IO.File]::ReadAllText($err)
    foreach ($l in ($texto -split "`r?`n|`r")) { if ($l.Trim()) { Write-Host "      | $l" -ForegroundColor DarkGray } }
    foreach ($l in ($errores -split "`r?`n")) { if ($l.Trim()) { Write-Host "      ! $l" -ForegroundColor DarkYellow } }
    return @{ codigo = $p.ExitCode; texto = $texto }
}

function Publicar($dir) {
    $env:POS_UNIFORMES_UPDATES_DIR = $updates
    try {
        $r = Invoke-Guion (Join-Path $scripts "publicar_satelite.ps1") @("-BundleDir", $dir)
    } finally {
        Remove-Item Env:\POS_UNIFORMES_UPDATES_DIR -ErrorAction SilentlyContinue
    }
    Revisar ($r.codigo -eq 0) "la PC principal publico $(Split-Path $dir -Leaf)"
    return $r.texto
}

function Abrir-Kiosko {
    $antes = $env:LOCALAPPDATA
    $env:LOCALAPPDATA = $localApp
    try {
        $r = Invoke-Guion (Join-Path $kiosko "lanzador_satelite.ps1") @()
    } finally {
        $env:LOCALAPPDATA = $antes
    }
    return $r.texto
}

# --- Builds falsas ------------------------------------------------------------
# Como PyInstaller: cada build escribe TODO de nuevo (fecha nueva) aunque el
# contenido salga igual.
$exeFuente = Join-Path $env:SystemRoot "System32\PING.EXE"
$grandes = @()
$azar = New-Object System.Random 2026
for ($i = 1; $i -le 3; $i++) {
    $b = New-Object byte[] (8MB)
    $azar.NextBytes($b)
    $grandes += ,$b
}

function Nueva-Build($version, [switch]$SinLista) {
    Start-Sleep -Seconds 2
    $dir = Join-Path $dist "PresupuestosSatelite-$version"
    if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
    New-Item -ItemType Directory -Path (Join-Path $dir "_internal") | Out-Null
    [System.IO.File]::WriteAllBytes((Join-Path $dir "PresupuestosSatelite.exe"), [System.IO.File]::ReadAllBytes($exeFuente))
    [System.IO.File]::WriteAllText((Join-Path $dir "pos_uniformes.env"), "POS_UNIFORMES_SERVER_HOST=$servidor`r`n")
    for ($i = 1; $i -le 3; $i++) {
        [System.IO.File]::WriteAllBytes((Join-Path $dir "_internal\grande$i.bin"), $grandes[$i - 1])
    }
    [System.IO.File]::WriteAllText((Join-Path $dir "_internal\cambia.txt"), "contenido de la $version")
    # Un nombre con "n" con tilde, como assets\qr_icons\mo<n~>o.png del kiosko de
    # verdad: la lista va en UTF-8 y el lanzador debe leerla asi (02/12).
    [System.IO.File]::WriteAllText((Join-Path $dir ("_internal\mo" + [char]0x00F1 + "o.png")), "icono")
    [System.IO.File]::WriteAllText((Join-Path $dir "VERSION.txt"), $version)
    return $dir
}

function Version-De($dir) {
    $f = Join-Path $dir "VERSION.txt"
    if (Test-Path $f) { return ([System.IO.File]::ReadAllText($f)).Trim() }
    return ""
}

function App-Completa($version) {
    # La app tiene la version pedida y cada archivo cuadra con su lista.
    if ((Version-De $appDir) -ne $version) { return $false }
    $cambia = Join-Path $appDir "_internal\cambia.txt"
    if (-not (Test-Path $cambia)) { return $false }
    if ([System.IO.File]::ReadAllText($cambia) -ne "contenido de la $version") { return $false }
    $lista = Join-Path $appDir "MANIFIESTO.txt"
    if (-not (Test-Path $lista)) { return $true }
    foreach ($l in [System.IO.File]::ReadAllLines($lista)) {
        if ($l.StartsWith("#")) { continue }
        $p = $l -split "`t"
        $f = Join-Path $appDir $p[2]
        if (-not (Test-Path -LiteralPath $f)) { return $false }
        if ((Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash -ne $p[0]) { return $false }
    }
    return $true
}

function Por-Copiar($origen, $destino) {
    # Lo que robocopy traeria (en seco): nombres de archivo.
    $l = robocopy $origen $destino /MIR /L /XF VERSION.txt /NJH /NJS /NDL /NC /NS /NP /R:0 /W:0
    $nombres = @()
    foreach ($x in $l) { if ($x.Trim()) { $nombres += (Split-Path $x.Trim() -Leaf) } }
    return ,$nombres
}

function Lado-A-Lado($a, $b) { return ((@($a) | Sort-Object) -join ",") -eq ((@($b) | Sort-Object) -join ",") }

Copy-Item (Join-Path $scripts "lanzador_satelite.ps1") $kiosko
Copy-Item (Join-Path $scripts "lanzador_satelite.bat") $kiosko

try {
    # ------------------------------------------------------------------------
    Titulo "1. Kiosko con la version 1 instalada como antes (sin carpeta de preparacion)"
    $null = Publicar (Nueva-Build "v1")
    New-Item -ItemType Directory -Path $appDir -Force | Out-Null
    robocopy $publicado $appDir /MIR /R:1 /W:1 | Out-Null
    $salida = Abrir-Kiosko
    Revisar (App-Completa "v1") "sigue en v1 y completa"
    Revisar (-not ($salida -like "*Trayendo lo que cambio*")) "al dia: no intenta actualizar"

    # ------------------------------------------------------------------------
    Titulo "2. Version 2: solo cambio un archivo chico"
    $fechaAntes = (Get-Item (Join-Path $publicado "_internal\grande1.bin")).LastWriteTimeUtc
    $pub = Publicar (Nueva-Build "v2")
    Revisar ($pub -like "*6 de 7 archivos salieron identicos*") "la PC principal ve 6 de 7 archivos identicos"
    Revisar ((Get-Item (Join-Path $publicado "_internal\grande1.bin")).LastWriteTimeUtc -eq $fechaAntes) "lo identico conserva su fecha publicada"
    $faltan = Por-Copiar $publicado $appDir
    Revisar (Lado-A-Lado $faltan @("cambia.txt", "MANIFIESTO.txt")) "de la red solo falta traer cambia.txt y la lista (faltan: $($faltan -join ', '))"
    $salida = Abrir-Kiosko
    Revisar (App-Completa "v2") "quedo en v2 y completa"
    Revisar ($salida -like "*copiando: cambia.txt*") "la barra muestra el archivo que copia"
    Revisar (-not ($salida -like "*copiando: grande*")) "no volvio a bajar los archivos grandes"
    Revisar ((Version-De $prepDir) -eq "v1") "la v1 se queda como carpeta de preparacion"
    Revisar (-not (Test-Path $viejaDir)) "no queda carpeta .vieja"

    # ------------------------------------------------------------------------
    Titulo "3. Lo publicado no cuadra con la lista de huellas"
    $build3 = Nueva-Build "v3"
    $null = Publicar $build3
    [System.IO.File]::WriteAllText((Join-Path $publicado "_internal\cambia.txt"), "contenido de la vX")
    $salida = Abrir-Kiosko
    Revisar ($salida -like "*No se actualizo*contenido distinto*") "rechaza la copia: contenido distinto"
    Revisar (App-Completa "v2") "el kiosko sigue en v2, completo"
    Revisar (-not (Test-Path $viejaDir)) "no queda carpeta .vieja"
    $null = Publicar $build3
    $salida = Abrir-Kiosko
    Revisar (App-Completa "v3") "al republicar bien, pasa a v3"

    # ------------------------------------------------------------------------
    Titulo "4. La app esta abierta cuando llega la version"
    $null = Publicar (Nueva-Build "v4")
    $app = Start-Process (Join-Path $appDir "PresupuestosSatelite.exe") -ArgumentList @("-n", "600", "127.0.0.1") `
        -WorkingDirectory $appDir -WindowStyle Hidden -PassThru
    Start-Sleep -Seconds 1
    $salida = Abrir-Kiosko
    Revisar ($salida -like "*Cerrando el kiosko*") "cierra la app antes de cambiar"
    Revisar ($app.HasExited) "la app de verdad termino"
    Revisar (App-Completa "v4") "quedo en v4 y completa"
    if (-not $app.HasExited) { $app.Kill() }

    # ------------------------------------------------------------------------
    Titulo "5. Algo tiene abierto un archivo de la app (antivirus, explorador)"
    $null = Publicar (Nueva-Build "v5")
    $candado = [System.IO.File]::Open((Join-Path $appDir "_internal\grande2.bin"), "Open", "Read", "Read")
    try {
        $salida = Abrir-Kiosko
        if ($salida -like "*No se actualizo*") {
            Revisar (App-Completa "v4") "no se pudo cambiar de carpeta: sigue en v4, completo"
            Revisar ((Version-De $prepDir) -eq "v5") "la v5 queda lista y revisada para la proxima"
        } else {
            Revisar (App-Completa "v5") "Windows dejo cambiar de carpeta: v5 completa"
        }
    } finally {
        $candado.Dispose()
    }
    $salida = Abrir-Kiosko
    Revisar (App-Completa "v5") "al soltar el archivo, queda en v5 completa"
    Revisar (-not (Test-Path $viejaDir)) "no queda carpeta .vieja"

    # ------------------------------------------------------------------------
    Titulo "6. Apagon justo entre los dos cambios de carpeta (la nueva ya revisada)"
    $null = Publicar (Nueva-Build "v6")
    robocopy $publicado $prepDir /MIR /R:1 /W:1 | Out-Null
    Rename-Item $appDir (Split-Path $viejaDir -Leaf)
    $salida = Abrir-Kiosko
    Revisar (App-Completa "v6") "al abrir se arregla solo y queda en v6"
    Revisar ((Test-Path $prepDir) -and -not (Test-Path $viejaDir)) "la v5 pasa a ser la carpeta de preparacion"

    # ------------------------------------------------------------------------
    Titulo "7. Apagon a media copia (la nueva SIN revisar) y la app ya movida"
    $null = Publicar (Nueva-Build "v7")
    robocopy $publicado $prepDir /MIR /R:1 /W:1 | Out-Null
    Remove-Item (Join-Path $prepDir "VERSION.txt")
    [System.IO.File]::WriteAllBytes((Join-Path $prepDir "_internal\grande3.bin"), (New-Object byte[] 1000))
    Rename-Item $appDir (Split-Path $viejaDir -Leaf)
    $salida = Abrir-Kiosko
    Revisar (App-Completa "v7") "recupera la v6, termina de copiar, revisa y queda en v7"
    Revisar (-not (Test-Path $viejaDir)) "no queda carpeta .vieja"

    # ------------------------------------------------------------------------
    Titulo "8. Una PC principal de antes (publica sin lista de huellas)"
    $build8 = Nueva-Build "v8"
    robocopy $build8 $publicado /MIR /R:1 /W:1 | Out-Null
    $salida = Abrir-Kiosko
    Revisar (App-Completa "v8") "igual se actualiza a v8"
} finally {
    Get-Process "PresupuestosSatelite*" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    if ($compartida) { Remove-SmbShare -Name "pos_updates" -Force -ErrorAction SilentlyContinue }
    Set-Location $PSScriptRoot
}

Write-Host ""
if ($fallas.Count -gt 0) {
    Write-Host "*** $($fallas.Count) revision(es) fallaron: ***" -ForegroundColor Red
    foreach ($f in $fallas) { Write-Host "   - $f" -ForegroundColor Red }
    exit 1
}
Write-Host "Todo bien: el kiosko se actualiza solo con lo que cambio y nunca queda a medias." -ForegroundColor Green
exit 0
