@echo off
rem =====================================================
rem  Deja la PWA de las vendedoras en linea en ESTA PC
rem  (la PC principal), con las ventanas a la vista.
rem  Doble clic. Pide permiso de administrador porque
rem  instala Node y abre el puerto 8443 en el firewall.
rem   1. Crea el certificado HTTPS de la tienda (mkcert).
rem   2. Compila la PWA (pwa\dist).
rem   3. Reinicia el supervisor con el codigo nuevo.
rem  Despues la actualizacion normal la mantiene sola.
rem  actualizar_pc_principal.bat lo llama solo cuando hace
rem  falta (sinpausa); tambien se puede correr con doble clic.
rem =====================================================
setlocal

net session >nul 2>&1
if errorlevel 1 (
    echo Pidiendo permiso de administrador...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -ArgumentList '%~1' -Verb RunAs -Wait"
    exit /b 0
)

cd /d "%~dp0.."
set PY=.venv\Scripts\python.exe
cd ..

echo.
echo === 1/3 Certificado HTTPS y firewall ===
"pos_uniformes\%PY%" -m pos_uniformes.scripts.pwa_vendedora_tienda --certificados
if errorlevel 1 goto :error

echo.
echo === 2/3 Compilando la PWA (la primera vez tarda unos minutos) ===
"pos_uniformes\%PY%" -m pos_uniformes.scripts.pwa_vendedora_tienda --compilar --forzar
if errorlevel 1 goto :error

echo.
echo === 3/3 Reiniciando el supervisor con el codigo nuevo ===
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*pos_uniformes.scripts.supervisor*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
timeout /t 3 /nobreak >nul
wscript.exe "%~dp0correr_oculto.vbs" supervisor.bat --reiniciar
echo Esperando a que levante (30 s)...
timeout /t 30 /nobreak >nul
powershell -NoProfile -Command "try { [System.Net.ServicePointManager]::ServerCertificateValidationCallback = {$true}; $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 10 https://127.0.0.1:8443/health; Write-Host ('  HTTPS 8443: ' + $r.StatusCode) -ForegroundColor Green } catch { Write-Host '  HTTPS 8443 todavia no contesta; revisa logs\supervisor.log en un minuto.' -ForegroundColor Yellow }"

echo.
echo ============================================
"pos_uniformes\%PY%" -m pos_uniformes.scripts.pwa_vendedora_tienda --marcar
echo  LISTO. En cada iPhone (una sola vez):
echo   1. Safari: http://IP-DE-ESTA-PC:8000/certificado
echo   2. Ajustes: instalar el perfil y activar la confianza
echo   3. Abrir https://IP-DE-ESTA-PC:8443 y Agregar a inicio
echo ============================================
if /I not "%~1"=="sinpausa" pause
exit /b 0

:error
echo.
echo *** ALGO FALLO - toma foto de esta ventana y de pos_uniformes\logs\pwa_*.log ***
pause
exit /b 1
