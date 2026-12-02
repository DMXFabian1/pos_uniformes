# Lanzador del satelite con AUTO-ACTUALIZACION por red (sin USB).
#
# Como funciona: al abrirlo, compara la version instalada en este kiosko
# contra la publicada por la PC principal en \\<servidor>\pos_updates.
# Si hay version nueva la copia (la app aun no corre, asi que nada esta
# bloqueado) y arranca el exe local. Si la PC principal esta apagada,
# simplemente arranca la version que ya tiene - nunca deja al kiosko tirado.
#
# Instalacion en un kiosko (UNA sola vez):
#   1. Copiar lanzador_satelite.bat y lanzador_satelite.ps1 desde
#      \\<servidor>\pos_updates a una carpeta local (p.ej. C:\PresupuestosSatelite).
#   2. Crear acceso directo al .bat en el Escritorio (y/o en la carpeta de
#      Inicio para que abra solo al prender la PC).
#   Despues de eso, las actualizaciones llegan solas.
#
# La ULTIMA linea de este archivo es su marca de fin: lanzador_satelite.bat
# revisa la de inicio (linea 1) y la de fin antes de abrirlo. No borrarlas.

$ErrorActionPreference = "SilentlyContinue"

# El servidor se lee del .env de la app instalada (misma fuente que usa la
# app); 192.168.0.10 solo como default de primera instalacion.
$serverHost = "192.168.0.10"
$appDir = Join-Path $env:LOCALAPPDATA "PresupuestosSatelite\app"
# --- Actualizar sin quedar a medias y copiando solo lo que cambio -----------
# (Dany, 02/12: "que sea sumamente seguro y eficiente".)
#   - Lo nuevo se copia a una carpeta APARTE ($prepDir), nunca encima de la que
#     usa el kiosko. Esa carpeta es la version anterior: robocopy solo trae lo
#     que cambio (la PC principal publica lo identico con su fecha de antes).
#   - Se revisa archivo por archivo contra MANIFIESTO.txt (tamano y SHA256) de
#     ESA version. Si algo no cuadra, no se toca la app: se reintenta despues.
#   - Solo entonces se cambian las carpetas, con dos renombres en el mismo
#     disco. Si se va la luz entre los dos, al arrancar se arregla solo (abajo).
$prepDir = "$appDir.prep"
$viejaDir = "$appDir.vieja"
$hoja = Split-Path $appDir -Leaf
Set-Location $PSScriptRoot   # nada de este proceso debe tener abierta la carpeta de la app

# Arreglo de un cambio de carpetas interrumpido: falta la app, pero quedo la
# nueva (verificada: tiene VERSION.txt) o la vieja.
if (-not (Test-Path $appDir)) {
    if (Test-Path (Join-Path $prepDir "VERSION.txt")) {
        Rename-Item $prepDir $hoja -ErrorAction SilentlyContinue
    } elseif (Test-Path $viejaDir) {
        Rename-Item $viejaDir $hoja -ErrorAction SilentlyContinue
    }
}
# Lo que sobre de la vez pasada se recicla como carpeta de preparacion.
if ((Test-Path $appDir) -and (Test-Path $viejaDir)) {
    if (Test-Path $prepDir) { Remove-Item $viejaDir -Recurse -Force -ErrorAction SilentlyContinue }
    else { Rename-Item $viejaDir (Split-Path $prepDir -Leaf) -ErrorAction SilentlyContinue }
}
# (Va ANTES de leer el .env: tras un apagon a medio cambio la carpeta de la
# app no existe, y sin este arreglo se usaria el servidor por defecto.)

$envFile = Join-Path $appDir "pos_uniformes.env"
if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile) {
        if ($line -match '^\s*POS_UNIFORMES_SERVER_HOST\s*=\s*(.+)$') {
            $serverHost = $Matches[1].Trim()
        }
    }
}
$share = "\\$serverHost\pos_updates\PresupuestosSatelite"
$updatesRoot = "\\$serverHost\pos_updates"

# Autenticarse al share en CADA arranque: Windows 11 bloquea el acceso como
# invitado y la credencial guardada con /persistent no siempre se reconecta
# a tiempo tras reiniciar. Si ya hay sesion, el error se ignora.
net use "\\$serverHost\pos_updates" pos2026 /user:kiosko /persistent:no 2>$null | Out-Null

# --- Archivos del lanzador: escritura que no puede quedar a medias ---------
# 2026-11-13: el Kiosko Principal se apago mientras el lanzador se copiaba a
# si mismo y al prender el .ps1 estaba lleno de ceros. Desde entonces NADA se
# escribe directo sobre un archivo bueno:
#   1. se copia a "<nombre>.nuevo" en la MISMA carpeta y se fuerza a disco;
#   2. se valida (no vacio, mismo tamano que el origen, su marca de inicio y,
#      el .ps1, su marca de fin y que PowerShell lo pueda leer sin errores);
#   3. solo entonces se pone en su lugar con [System.IO.File]::Replace.
# Replace (ReplaceFile de Windows) cambia el archivo en una sola operacion del
# sistema de archivos: si se va la luz queda el viejo o el nuevo, nunca uno a
# medias. Move-Item -Force en PowerShell 5.1 BORRA el destino y luego mueve:
# un apagon entre los dos pasos deja al kiosko sin lanzador.
$archivosLanzador = @("lanzador_satelite.ps1", "lanzador_satelite.bat", "reparar_satelite.bat")
$marcaFinPs1 = "# Fin del lanzador del satelite"
# Los .bat tambien llevan marca de fin en su ULTIMA linea: uno cortado empieza
# con "@echo off" pero le faltan etiquetas (cmd truena con "no se encuentra la
# etiqueta") y nadie revisa al .bat antes de abrirlo.
$marcasFinBat = @{
    "lanzador_satelite.bat" = "rem Fin del lanzador del satelite"
    "reparar_satelite.bat" = "rem Fin del reparador del satelite"
}

function Test-ArchivoLanzador($ruta, $nombre) {
    # $nombre es el nombre logico (lanzador_satelite.ps1, ...): decide la marca.
    $ErrorActionPreference = "Stop"
    try {
        if (-not (Test-Path -LiteralPath $ruta)) { return $false }
        $bytes = [System.IO.File]::ReadAllBytes($ruta)
        if ($bytes.Length -eq 0) { return $false }
        $texto = [System.Text.Encoding]::ASCII.GetString($bytes)
        $ordinal = [System.StringComparison]::Ordinal
        if ($nombre -like "*.ps1") {
            if (-not $texto.StartsWith("# Lanzador del satelite", $ordinal)) { return $false }
            if (-not $texto.TrimEnd().EndsWith($marcaFinPs1, $ordinal)) { return $false }
            $tokens = $null
            $errores = $null
            [void][System.Management.Automation.Language.Parser]::ParseInput($texto, [ref]$tokens, [ref]$errores)
            if ($errores -and ($errores.Count -gt 0)) { return $false }
        } else {
            if (-not $texto.StartsWith("@echo off", $ordinal)) { return $false }
            $finBat = $marcasFinBat[$nombre]
            if (-not $finBat) { return $false }
            # TrimEnd no quita ceros: un .bat con ceros al final tampoco pasa.
            $ultima = ($texto.TrimEnd().Split("`n"))[-1]
            if (-not $ultima.StartsWith($finBat, $ordinal)) { return $false }
        }
        return $true
    } catch {
        return $false
    }
}

function Restore-Huerfano($tmp, $destino, $nombre) {
    # ReplaceFile puede fallar DESPUES de quitar el archivo viejo
    # (ERROR_UNABLE_TO_MOVE_REPLACEMENT 1176/1177, p.ej. el antivirus abrio el
    # .nuevo): el destino ya no existe y el .nuevo validado es la UNICA copia.
    # Entonces se pone en su lugar en vez de borrarlo.
    if (Test-Path -LiteralPath $destino) { return $false }
    if (-not (Test-ArchivoLanzador $tmp $nombre)) { return $false }
    for ($intento = 1; $intento -le 5; $intento++) {
        try {
            [System.IO.File]::Move($tmp, $destino)
            return $true
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    return $false
}

function Copy-Seguro($origen, $destino, $nombre) {
    # Deja $destino igual a $origen sin pasar nunca por un archivo a medias.
    $ErrorActionPreference = "Stop"
    $tmp = "$destino.nuevo"
    try {
        if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
        $entrada = [System.IO.File]::OpenRead($origen)
        try {
            $salida = New-Object System.IO.FileStream($tmp, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
            try {
                $entrada.CopyTo($salida)
                $salida.Flush($true)   # a disco de verdad ANTES de cambiar el nombre
            } finally {
                $salida.Dispose()
            }
        } finally {
            $entrada.Dispose()
        }
        if ((Get-Item -LiteralPath $tmp).Length -ne (Get-Item -LiteralPath $origen).Length) { throw "tamano distinto" }
        if (-not (Test-ArchivoLanzador $tmp $nombre)) { throw "no paso la validacion" }
        if (Test-Path -LiteralPath $destino) {
            # [NullString]::Value: con $null PowerShell mandaria "" y Replace falla.
            [System.IO.File]::Replace($tmp, $destino, [NullString]::Value)
        } else {
            [System.IO.File]::Move($tmp, $destino)
        }
        return $true
    } catch {
        if (Restore-Huerfano $tmp $destino $nombre) { return $true }
        # Sin destino, un .nuevo valido no se borra: el proximo arranque lo
        # pone en su lugar (ver la limpieza de abajo).
        if ((Test-Path -LiteralPath $destino) -or -not (Test-ArchivoLanzador $tmp $nombre)) {
            Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
        }
        return $false
    }
}

function Test-MismoArchivo($a, $b) {
    if (-not (Test-Path -LiteralPath $a) -or -not (Test-Path -LiteralPath $b)) { return $false }
    if ((Get-Item -LiteralPath $a).Length -ne (Get-Item -LiteralPath $b).Length) { return $false }
    return ((Get-FileHash -LiteralPath $a).Hash -eq (Get-FileHash -LiteralPath $b).Hash)
}

function Update-ArchivosLanzador($origenDir) {
    # Trae del share los archivos del lanzador que cambiaron (aplica en el
    # SIGUIENTE arranque). Si no cambio nada, no escribe nada.
    foreach ($f in $archivosLanzador) {
        $origen = Join-Path $origenDir $f
        $destino = Join-Path $PSScriptRoot $f
        if (-not (Test-Path -LiteralPath $origen)) { continue }
        if (Test-MismoArchivo $origen $destino) { continue }
        # Lo publicado a medias (o roto) no se copia: el kiosko se queda con el suyo.
        if (-not (Test-ArchivoLanzador $origen $f)) { continue }
        if (Copy-Seguro $origen $destino $f) {
            Write-Host "Lanzador actualizado: $f"
        } else {
            Write-Host "(No se pudo actualizar $f; se intenta en el proximo arranque)"
        }
    }
}

function Save-RespaldoLanzador {
    # Copia buena local para lanzador_satelite.bat y reparar_satelite.bat:
    # si el .ps1 se dana, lo restauran de aqui aunque la PC principal no este.
    foreach ($f in @("lanzador_satelite.ps1", "lanzador_satelite.bat")) {
        $actual = Join-Path $PSScriptRoot $f
        $respaldo = "$actual.respaldo"
        if (-not (Test-ArchivoLanzador $actual $f)) { continue }
        if (Test-MismoArchivo $actual $respaldo) { continue }
        [void](Copy-Seguro $actual $respaldo $f)
    }
}

# Restos de una copia interrumpida (apagon): se borran. Solo si el archivo
# de verdad ya no existe (Replace fallo a medias) y el .nuevo es valido, el
# .nuevo se pone en su lugar.
foreach ($f in $archivosLanzador) {
    $viejo = Join-Path $PSScriptRoot $f
    if (-not (Restore-Huerfano "$viejo.nuevo" $viejo $f)) {
        Remove-Item -LiteralPath "$viejo.nuevo" -Force -ErrorAction SilentlyContinue
    }
    if (-not (Restore-Huerfano "$viejo.respaldo.nuevo" "$viejo.respaldo" $f)) {
        Remove-Item -LiteralPath "$viejo.respaldo.nuevo" -Force -ErrorAction SilentlyContinue
    }
}

function Get-VersionDe($dir) {
    $file = Join-Path $dir "VERSION.txt"
    if (Test-Path $file) { (Get-Content $file -Raw).Trim() } else { "" }
}


function Close-AppSatelite {
    # Cierra la app (y su servidor de impresion, que es el mismo .exe) y
    # ESPERA a que de verdad termine: antes se esperaban 3 s fijos y Windows
    # aun tenia ocupado algun .dll (ERROR 32 de robocopy, 01/12).
    $viva = Get-Process "PresupuestosSatelite*" -ErrorAction SilentlyContinue
    if (-not $viva) { return $true }
    Write-Host "  Cerrando el kiosko abierto para poder actualizar..."
    $viva | Stop-Process -Force -ErrorAction SilentlyContinue
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 500
        if (-not (Get-Process "PresupuestosSatelite*" -ErrorAction SilentlyContinue)) {
            Start-Sleep -Milliseconds 700   # que Windows suelte los archivos
            return $true
        }
    }
    return $false
}

# --- La pantalla mientras se actualiza (Dany, 02/12: "podemos mejorar esta
# vista"). Letras de bloque, tres pasos numerados y barras llenas. Este
# archivo es ASCII a proposito (PowerShell 5.1 lo lee como ANSI): los
# bloques y acentos se arman en tiempo de ejecucion con [char].
$script:BLQ = [string][char]0x2588   # bloque lleno
$script:VAC = [string][char]0x2591   # bloque claro (lo que falta)
$script:LIN = [string][char]0x2500   # linea
$script:OK  = [string][char]0x221A   # palomita (esta en las fuentes de consola)
$script:PUN = [string][char]0x00B7   # punto medio
$script:o_ = [string][char]0x00F3
$script:a_ = [string][char]0x00E1

function Format-Version($v) {
    # "2026.12.02+1a1b0211" -> "2 dic - 1a1b0211" (lo mismo que muestra el kiosko).
    if ("$v" -match '^(\d{4})\.(\d{2})\.(\d{2})\+(\w+)') {
        $meses = @("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
        $mes = $meses[[int]$Matches[2] - 1]
        return "$([int]$Matches[3]) $mes $script:PUN $($Matches[4].Substring(0, [Math]::Min(8, $Matches[4].Length)))"
    }
    if ("$v") { return "$v" } else { return "(sin version)" }
}

# Dibujo de la tienda en pixeles: un digito hexadecimal por pixel = numero de
# [ConsoleColor]. Dos filas de pixeles caben en un renglon con medio bloque
# (letra = pixel de arriba, fondo = el de abajo). 78 x 32 pixeles = 78 x 16.
# Del 1 al 25 de diciembre sale de noche y con nieve.
# --- ESCENA (la escribe scripts/arte_kiosko.py; no editar a mano) ---
$script:ESCENA_NORMAL = @(
    "999999999999999999999999999999999FFFFFFF99999999999999999999999999999999999999",
    "99999FFF999999999999999999999999FFFFFFFFF99999999999999999999999999999E9999999",
    "999FFFFFFF999999999999999999999FFFFFFFFFFF999999999999999999999999E9999999E999",
    "99FFFFFFFFF999999999999999999999FFFFFFFFF9999999999999999999999999999666999999",
    "9FFFFFFFFFFF999999999999999999997777777779999999999999999999999999996EEE699999",
    "99FFFFFFFFF999998888888888888888888888888888888888888888888888899996EEEEE69999",
    "99777777777999998888888888888888888888888888888888888888888888899E96EEEEE69E99",
    "99B999B999B999B99777555555555555555555555555555555555555555777B999B6EEEEE6B999",
    "B999B9222229B999B7775DFDDDFDDFDDFDFDFFFDFDDDFDFFFDFFDDDFDD577799B9996EEE6999B9",
    "99B99AAAA22299B997775DFFDFFDFDFDFDFDDFDDFFDFFDFDFDFDFDFDFD5777B999B9966699B999",
    "9BBBAAAAA2222BBB97775DFDFDFDFFFDDFDDDFDDFDFDFDFDFDFDFDFFFD5777BB9BEB9BBB9BEB9B",
    "BB9AAAAAAAA2229BB7775DFDDDFDFDFDFDFDDFDDFDDDFDFDFDFDFDFDFD57779BBB9BBBEBBB9BBB",
    "9B2AAAAAAAA2222B97775DFDDDFDFDFDFDFDFFFDFDDDFDFFFDFFDDFDFD5777BB9BBB9BBB9BBB9B",
    "BB2A2AAAAAAAA22BB777555555555555555555555555555555555555555777BBBBBBBBBBBBBBBB",
    "BB22AAAAAAAAAA2BBFDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDDBBBBBBBBBBBBBBBB",
    "BB222AAAAAAAAA2BBFDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDDBBBBBBBBBBBBBBBB",
    "BB2222222AAAAA2BB7DD7FF7DD7FF7DD7FF7DD7FF7DD7FF7DD7FF7DD7FF7DDBBBBBBBBBBBBBBBB",
    "BBB2222222AAA2BBB777777777777777777777777777777888888888888777BBBBBBBBBBBBBBBB",
    "BBBB222222222BBBB778888888888888888888888888887866666666668777BBBBBBBBBBBBBBBB",
    "BBBBB2222222BBBBB878333333333333333333BB3333387863333333368877BBEEEEEEEEEEEEEE",
    "BBBBBB22222BBBBBB778388888888888888888888888387863333333368777BB66666666666666",
    "BBBBBBB866BBBBBBB778333338333333338333338B33387863333333368777BB6B116B116B1111",
    "BBBBBBB866BBBBBBB7783FFF1F1FFF311111222AFA22287863333333368777BB61116111611111",
    "BBBBBBB866BBBBBBB77837FFF1FFF73111112822A228287863333333368777BB61116111611111",
    "BBBBBBB860BBBBBBB778333FF1FF3319191928222228287866666666668777BB66666666666611",
    "BBBBBBB866BBBBBBB788333FFFFD3319191928222228288866FCCF6E668787BB00000000000000",
    "BBBBBBB866BBBBBBB778333FFFFF3319191928222228287866FFFF66668777BBC666666666666F",
    "BBBBBBB866BBBBBBB778666666666666666666666666687866666666668777BB66666666666666",
    "BBBBBBB866BBBBBBB778888888888888888888888888887866666666668777BB66000666600066",
    "777777777777777777777777777777777777777777777777777777777777777777070777707077",
    "888888888888888888888888888888888888888888888888888888888888888888000888800088",
    "00EEEE0000EEEE0000EEEE0000EEEE0000EEEE0000EEEE0000EEEE0000EEEE0000EEEE0000EEEE"
)
$script:ESCENA_NAVIDAD = @(
    "000000000000000000000000000000000E00000000000000F000000000000000000000F0000000",
    "00000000000000000000000000E0000000000000000000000000000000F000000F000000000000",
    "000FF00000000000000000000000000000000000000000000E0000000000000000000000000000",
    "000000000000000000000F000000000000000F000000000000000000000000000000000000000F",
    "00000000000000E0FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF00000FF00000000",
    "00000000F00F00008888888888888888888888888888888888888888888888800000F000000000",
    "00000000000000008888FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF88880000FFF00000000",
    "005000500050005007775555555555555555555555555F5555555555555777500050FF00005000",
    "50F050FFFFF0500057775DFDDDFDDFDDFDFDFFFDFDDDFDFFFDFFDDDFDD5777F05000FFFFF00050",
    "00500FAAA22F005007775DFFDFFDFDFDFDFDDFDDFFDFFDFDFDFDFDFDFD577750005000F0005000",
    "0555FAEAA222F55507775DFDFDFDFFFDDFDDDFDDFDFDFDFDFDFDFDFFFD577755F555055505F505",
    "550FAAAAAAE22F0557775DFDDDFDFDFDFDFDDFDDFDDDFDFDFDFDFDFDFD57770555055F05550555",
    "05FAAAAAAAA222F507775DFDDDFDFDFDFDFDFFFDFDDDFDFFFDFFDDFDFD57775505550555055E05",
    "552A2AAAAAAAA225577755555F5555555555555555555555555555555557775555555555555555",
    "5522ACAAABAAAA255FDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDD5555555555555555",
    "55222AAAAAAAAA255FDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDDDFFFDD5555555555555555",
    "552222222AAACA2557DD7FF7DD7FF7DD7FF7DD7FF7DD7FF7DD7FF7DD7FF7DD5555555555555555",
    "5552E222D2AAA2555C7E7A7B7D7C7E7A7B7D7C7E7A7B7D7C8E8A8B8D8C8E7A5555555555555555",
    "5555222222222555577888888888888888888888888888786666666666877755FFFFFFFFFFFFFF",
    "55555222222255555878333333333333333333BB333338786332222336887755EEEEEEEEEEEEEE",
    "F55555222225555557783888888888888888888888883878633222233687775566666666666666",
    "55555558665555555778333338333333338333338B33387863223322368777556B116B116B1111",
    "555555586655F55557783FFF1F1FFF311111222AFA222878633222233687775561116111611111",
    "5555555866555555577837FFF1FFF73111112822A22828786332CC233687775561116111611111",
    "55555558605555555778333FF1FF33191919282222282878666C66C66687775566666666666611",
    "55555558665555555788333FFFFD3319191928222228288866FCCF6E6687875500000000000000",
    "55555558665555555778333FFFFF3319191928222228287866FFFF6666877755C666666666666F",
    "555555586655555557786666666666666666666666666878666666666687775566666666666666",
    "555555586655555557788888888888888888888888888878666666666687775566000666600066",
    "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF070FFFF070FF",
    "888888888888888888888888888888888888888888888888888888888888888888000888800088",
    "00EEEE0000EEEE0000EEEE0000EEEE0000EEEE0000EEEE0000EEEE0000EEEE0000EEEE0000EEEE"
)
# --- FIN ESCENA ---

$script:ARRIBA = [string][char]0x2580   # medio bloque de arriba

function Write-Escena($filas) {
    for ($r = 0; $r + 1 -lt $filas.Count; $r += 2) {
        $arriba = $filas[$r]
        $abajo = $filas[$r + 1]
        Write-Host " " -NoNewline
        $x = 0
        while ($x -lt $arriba.Length) {
            # Un solo Write-Host por tramo del mismo par de colores (es mas rapido).
            $a = $arriba[$x]
            $b = $abajo[$x]
            $n = 1
            while (($x + $n) -lt $arriba.Length -and $arriba[$x + $n] -eq $a -and $abajo[$x + $n] -eq $b) { $n++ }
            $ca = [System.ConsoleColor][Convert]::ToInt32("$a", 16)
            $cb = [System.ConsoleColor][Convert]::ToInt32("$b", 16)
            if ($a -eq $b) {
                Write-Host (" " * $n) -NoNewline -BackgroundColor $ca
            } else {
                Write-Host ($script:ARRIBA * $n) -NoNewline -ForegroundColor $ca -BackgroundColor $cb
            }
            $x += $n
        }
        Write-Host ""
    }
}

function Show-Portada($de, $a) {
    # Solo estetica: el kiosko no tiene Python; el dibujo viene hecho (arriba).
    try { Clear-Host } catch {}
    $hoy = Get-Date
    $escena = $script:ESCENA_NORMAL
    if ($hoy.Month -eq 12 -and $hoy.Day -le 25) { $escena = $script:ESCENA_NAVIDAD }
    try { Write-Escena $escena } catch {}
    Write-Host ""
    Write-Host "   KIOSKO MAXIMODA  $script:PUN  actualizando a la versi$($script:o_)n nueva" -ForegroundColor White
    Write-Host "   Ten$($script:a_)a " -NoNewline -ForegroundColor DarkGray
    Write-Host "$(Format-Version $de)" -NoNewline -ForegroundColor DarkGray
    Write-Host "   >   " -NoNewline -ForegroundColor DarkGray
    Write-Host "Nueva $(Format-Version $a)" -ForegroundColor Green
    Write-Host "   No cierres esta ventana. El kiosko se abre solo al terminar." -ForegroundColor Yellow
}

function Show-Paso($n, $texto) {
    # Encabezado de cada paso: " 1/3  Trayendo lo que cambio de la PC principal"
    Write-Host ""
    Write-Host "   $n/3  " -NoNewline -ForegroundColor Magenta
    Write-Host $texto -ForegroundColor White
}

function Show-Barra($texto, $hecho, $total) {
    $ancho = 34
    $f = 0
    if ($total -gt 0) { $f = [Math]::Min(1.0, $hecho / $total) }
    $llenos = [int]($f * $ancho)
    $barra = ($script:BLQ * $llenos) + ($script:VAC * ($ancho - $llenos))
    # Del detalle ("copiando: _internal\PyQt6\Qt6Core.dll") solo el nombre.
    $detalle = "$texto"
    if ($detalle -match '^(\w+): (.+)$') { $detalle = "$($Matches[1]): $(Split-Path $Matches[2] -Leaf)" }
    if ($f -ge 1.0) { $detalle = "$script:OK $detalle" }
    $linea = "        {0} {1,3}%  {2}" -f $barra, [int]($f * 100), $detalle
    if ($linea.Length -gt 78) { $linea = $linea.Substring(0, 78) }
    $color = "Cyan"
    if ($f -ge 1.0) { $color = "Green" }
    Write-Host ("`r" + $linea.PadRight(79)) -NoNewline -ForegroundColor $color
}

function Read-Manifiesto($dir) {
    # MANIFIESTO.txt: "# version <v>" y luego "<SHA256><TAB><bytes><TAB><ruta>".
    $ruta = Join-Path $dir "MANIFIESTO.txt"
    if (-not (Test-Path $ruta)) { return $null }
    $m = @{ version = ""; archivos = @() }
    # La PC principal la escribe en UTF-8 (WriteAllLines). Get-Content sin
    # -Encoding la lee como ANSI en PowerShell 5.1 y un nombre con acento o
    # "n" con tilde (qr_icons\mo<n~>o.png) no cuadraba: "falta ..." y el
    # kiosko nunca se actualizaba (Dany, 02/12).
    foreach ($l in [System.IO.File]::ReadAllLines($ruta, [System.Text.Encoding]::UTF8)) {
        if ($l -like "# version *") { $m.version = $l.Substring(10).Trim(); continue }
        $p = $l -split "`t"
        if ($p.Count -eq 3) { $m.archivos += ,@($p[0], [int64]$p[1], $p[2]) }
    }
    return $m
}

function Test-CopiaCompleta($dir, $version, $share) {
    # Devuelve "" si todo cuadra, o por que no.
    $m = Read-Manifiesto $dir
    if (-not $m) {
        # Lo publico una PC principal de antes del manifiesto: se revisa como
        # antes, que el programa pese lo mismo que el publicado.
        $exeRemoto = Get-ChildItem $share -Filter "*.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $exeRemoto) { return "no hay programa publicado" }
        $exeLocal = Join-Path $dir $exeRemoto.Name
        if (-not (Test-Path $exeLocal)) { return "falta el programa" }
        if ((Get-Item $exeLocal).Length -ne $exeRemoto.Length) { return "el programa quedo incompleto" }
        return ""
    }
    if ($m.version -ne $version) { return "la lista es de otra version (se esta publicando?)" }
    if ($m.archivos.Count -eq 0) { return "la lista viene vacia" }
    $total = ($m.archivos | ForEach-Object { $_[1] } | Measure-Object -Sum).Sum
    $hecho = 0
    $nombres = @{}
    $malos = @()
    foreach ($a in $m.archivos) {
        $nombres[$a[2].ToLower()] = $true
        $f = Join-Path $dir $a[2]
        Show-Barra "revisando: $($a[2])" $hecho $total
        # Lo que no cuadra se borra de la preparacion (nunca de la app): asi
        # robocopy lo vuelve a traer aunque tenga la misma fecha y tamano.
        if (-not (Test-Path -LiteralPath $f)) { $malos += "falta $($a[2])"; continue }
        if ((Get-Item -LiteralPath $f).Length -ne $a[1]) {
            Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue
            $malos += "tamano distinto: $($a[2])"; continue
        }
        if ((Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash -ne $a[0]) {
            Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue
            $malos += "contenido distinto: $($a[2])"; continue
        }
        $hecho += $a[1]
    }
    if ($malos.Count -gt 0) {
        Write-Host ""
        return $malos[0]
    }
    # Y nada de mas (robocopy /MIR ya lo asegura; esto es por si acaso).
    $base = (Resolve-Path $dir).Path.TrimEnd('\') + '\'
    foreach ($f in Get-ChildItem -LiteralPath $dir -Recurse -File) {
        $rel = $f.FullName.Substring($base.Length)
        if ($rel -eq "MANIFIESTO.txt" -or $rel -eq "VERSION.txt") { continue }
        if (-not $nombres.ContainsKey($rel.ToLower())) { return "archivo de mas: $rel" }
    }
    Show-Barra "todo revisado" 1 1
    Write-Host ""
    return ""
}

function Copy-ConAvance($origen, $destino) {
    # robocopy con barra: primero cuenta en seco (/L) cuanto falta, luego copia.
    $opc = @("/MIR", "/R:5", "/W:2", "/NDL", "/NJH", "/NJS", "/NP", "/BYTES", "/XF", "VERSION.txt")
    $porCopiar = 0
    $lista = robocopy $origen $destino @opc /L
    # Con /NDL /NJH /NJS /BYTES cada renglon de archivo es "<clase> <bytes> <ruta>";
    # la clase cambia con el idioma de Windows ("New File", "Mas reciente"...),
    # asi que no se lee: basta con que no empiece con numero (los errores
    # empiezan con la fecha).
    foreach ($l in $lista) { if ($l -match '^\s*[^\d\s][^\t]*\t+\s*(\d+)\t+(\S.*)$') { $porCopiar += [int64]$Matches[1] } }
    $copiado = 0
    robocopy $origen $destino @opc | ForEach-Object {
        if ($_ -match '^\s*[^\d\s][^\t]*\t+\s*(\d+)\t+(\S.*)$') {
            $copiado += [int64]$Matches[1]
            Show-Barra ("copiando: " + (Split-Path $Matches[2].Trim() -Leaf)) $copiado $porCopiar
        } elseif ($_ -match 'ERROR') {
            Write-Host ""
            Write-Host "   $_" -ForegroundColor Yellow
        }
    }
    $codigo = $LASTEXITCODE
    Show-Barra "copia terminada" 1 1
    Write-Host ""
    return $codigo
}

$versionLocal = Get-VersionDe $appDir
$versionRemota = ""
if (Test-Path $share) { $versionRemota = Get-VersionDe $share }

if ($versionRemota -and ($versionRemota -ne $versionLocal)) {
    Show-Portada $versionLocal $versionRemota
    # La carpeta de preparacion arranca de lo que ya hay en este kiosko (copia
    # local, rapida) para que de la red solo venga lo que cambio.
    Remove-Item (Join-Path $prepDir "VERSION.txt") -Force -ErrorAction SilentlyContinue
    if (-not (Test-Path $prepDir) -and (Test-Path $appDir)) {
        Write-Host "   Preparando (solo la primera vez, copia local)..." -ForegroundColor DarkGray
        robocopy $appDir $prepDir /MIR /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XF VERSION.txt | Out-Null
    }
    Show-Paso 1 "Trayendo lo que cambio de la PC principal"
    # Si algo no cuadra (copia danada en el camino) se intenta una vez mas: lo
    # que no cuadro ya se borro, asi que solo viaja eso.
    $motivo = ""
    for ($intento = 1; $intento -le 2; $intento++) {
        if ($intento -gt 1) { Show-Paso 1 "Volviendo a traer lo que no cuadro ($motivo)" }
        $codigo = Copy-ConAvance $share $prepDir
        $motivo = ""
        if ($codigo -ge 8) { $motivo = "robocopy no pudo copiar todo (codigo $codigo)" }
        if (-not $motivo) {
            Show-Paso 2 "Revisando cada archivo contra la lista de la PC principal"
            $motivo = Test-CopiaCompleta $prepDir $versionRemota $share
        }
        if (-not $motivo) { break }
    }
    if (-not $motivo) {
        # VERSION.txt al final: es la marca de "esta carpeta esta completa y revisada".
        Copy-Item (Join-Path $share "VERSION.txt") (Join-Path $prepDir "VERSION.txt") -Force -ErrorAction SilentlyContinue
        if ((Get-VersionDe $prepDir) -ne $versionRemota) { $motivo = "no se pudo escribir la version" }
    }
    if (-not $motivo) {
        Show-Paso 3 "Cambiando a la versi$($script:o_)n nueva"
        # El cambio de carpetas: la app (y su servidor de impresion) cerrados de verdad.
        if (-not (Close-AppSatelite)) { $motivo = "el kiosko no se dejo cerrar" }
    }
    if (-not $motivo) {
        $cambio = $false
        try {
            if (Test-Path $appDir) { Rename-Item $appDir (Split-Path $viejaDir -Leaf) -ErrorAction Stop }
            try {
                Rename-Item $prepDir $hoja -ErrorAction Stop
                $cambio = $true
            } catch {
                if (Test-Path $viejaDir) { Rename-Item $viejaDir $hoja -ErrorAction SilentlyContinue }
                throw
            }
        } catch {
            $motivo = "algo tiene abierta la carpeta del kiosko ($($_.Exception.Message))"
        }
        if ($cambio) {
            # La version de antes se queda como preparacion para la proxima vez.
            Rename-Item $viejaDir (Split-Path $prepDir -Leaf) -ErrorAction SilentlyContinue
            Write-Host ""
            Write-Host "        $script:OK Listo" -ForegroundColor Green
            Write-Host ""
            Write-Host "   Actualizado a $(Format-Version $versionRemota). Abriendo el kiosko..." -ForegroundColor Green
            Start-Sleep -Seconds 2
        }
    }
    if ($motivo) {
        Write-Host ""
        Write-Host "   *** No se actualizo: $motivo. ***" -ForegroundColor Yellow
        Write-Host "   El kiosko abre con su version de siempre y lo vuelve a intentar al abrir de nuevo."
        Write-Host "   Si se repite: revisa la red o el antivirus de este kiosko."
        Start-Sleep -Seconds 5
    }
}

$exe = Get-ChildItem $appDir -Filter "*.exe" -ErrorAction SilentlyContinue |
    Select-Object -First 1

# Red de seguridad: si el programa local no pesa lo mismo que el del servidor
# quedo a medias (copia interrumpida, antivirus). Se copia de nuevo aunque la
# version diga que esta al dia; si no, arranca y truena con el error de PKG.
if ($exe -and (Test-Path $share)) {
    $exeRemoto = Get-ChildItem $share -Filter "*.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($exeRemoto -and ($exeRemoto.Name -eq $exe.Name) -and ($exeRemoto.Length -ne $exe.Length)) {
        Write-Host "El programa quedo incompleto; copiandolo de nuevo..."
        Get-Process "PresupuestosSatelite*" -ErrorAction SilentlyContinue | Stop-Process -Force
        Start-Sleep -Seconds 2
        Copy-Item $exeRemoto.FullName $exe.FullName -Force -ErrorAction SilentlyContinue
        $exe = Get-ChildItem $appDir -Filter "*.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    }
}

# Acceso directo en el Escritorio: "Kiosko MAXIMODA" con su icono. Se revisa
# en CADA arranque (es barato) y se corrige si falta, si apunta a otro lado o
# si su icono no es el bueno: antes se creaba solo la primera vez, con el
# icono del exe, y si el exe aun no estaba quedaba en blanco para siempre.
# El acceso viejo "Presupuestos Satelite" se quita solo si abre este mismo
# kiosko (Dany, 02/12: "genuinamente ya es un kiosko"; y "no borraron los
# anteriores": ver abajo).
try {
    $desktop = [Environment]::GetFolderPath("Desktop")
    if ($desktop) {
        $lnkPath = Join-Path $desktop "Kiosko MAXIMODA.lnk"
        $destinoBat = Join-Path $PSScriptRoot "lanzador_satelite.bat"
        $icono = Join-Path $appDir "kiosko_maximoda.ico"
        $iconLoc = ""
        if (Test-Path $icono) { $iconLoc = "$icono,0" } elseif ($exe) { $iconLoc = "$($exe.FullName),0" }
        $shell = New-Object -ComObject WScript.Shell
        $rehacer = -not (Test-Path $lnkPath)
        if (-not $rehacer) {
            $actual = $shell.CreateShortcut($lnkPath)
            $rehacer = ($actual.TargetPath -ne $destinoBat) -or ($iconLoc -and ($actual.IconLocation -ne $iconLoc))
        }
        if ($rehacer) {
            $lnk = $shell.CreateShortcut($lnkPath)
            $lnk.TargetPath = $destinoBat
            $lnk.WorkingDirectory = $PSScriptRoot
            $lnk.Description = "Abre el kiosko MAXIMODA (se actualiza solo)"
            if ($iconLoc) { $lnk.IconLocation = $iconLoc }
            $lnk.Save()
            Write-Host "Acceso directo al dia en el Escritorio: Kiosko MAXIMODA"
        }
        # Los viejos: "Presupuestos Satelite" (con o sin acento, y sus copias) en este Escritorio
        # y en el de todos los usuarios. setup_satelite.ps1 los hacia apuntando
        # directo al .exe, por eso antes no se iban. Se quitan solo si abren
        # este kiosko: el lanzador, el exe PresupuestosSatelite o algo dentro
        # de la carpeta de la app.
        if (Test-Path $lnkPath) {
            $escritorios = @($desktop, [Environment]::GetFolderPath("CommonDesktopDirectory")) | Where-Object { $_ } | Select-Object -Unique
            foreach ($e in $escritorios) {
                Get-ChildItem -LiteralPath $e -Filter "Presupuestos Sat*.lnk" -ErrorAction SilentlyContinue | ForEach-Object {
                    $t = "$($shell.CreateShortcut($_.FullName).TargetPath)"
                    $esNuestro = ($t -like "*lanzador_satelite.bat") -or ($t -like "*PresupuestosSatelite*.exe") -or ($t -like "*\PresupuestosSatelite\*")
                    if ($esNuestro) { Remove-Item -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue }
                }
            }
        }
    }
} catch {
    # Sin acceso directo no pasa nada: la app abre igual.
}

$arranco = $false
if ($exe) {
    $proceso = Start-Process $exe.FullName -WorkingDirectory $appDir -PassThru
    if ($proceso) { $arranco = $true }
}

# Este lanzador llego hasta abrir la app: es una copia buena. Se respalda
# ANTES de refrescarlo del share, para que el respaldo sea el que si funciono.
if ($arranco) { Save-RespaldoLanzador }

# El lanzador tambien se refresca a si mismo desde el share (aplica en el
# SIGUIENTE arranque): instalar mejoras del lanzador ya no requiere USB.
# Va despues de abrir la app: el kiosko no espera por esto.
if (Test-Path $share) { Update-ArchivosLanzador $updatesRoot }

if (-not $exe) {
    Write-Host ""
    Write-Host "No hay app instalada en este kiosko y no se alcanzo la PC principal."
    Write-Host "Enciende la PC principal (o revisa la red) y vuelve a abrir este acceso."
    Read-Host "Enter para cerrar"
}
# Fin del lanzador del satelite
