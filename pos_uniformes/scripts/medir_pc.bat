@echo off
rem =====================================================
rem  Medidor MAXIMODA: que tan rapido corre el programa
rem  en ESTA PC (la Mac es mucho mas rapida y engana).
rem
rem  SOLO LEE: mide la maquina, el disco, la red hasta la
rem  caja y las lecturas de Venta rapida y de membresia.
rem  La base se abre de solo lectura: no escribe nada.
rem
rem  El reporte queda en pos_uniformes\reportes\mediciones\
rem  y junta ahi lo que dejaron los kioskos (medir_kiosko.bat).
rem  Al final pregunta si se lo manda a Claude.
rem
rem  Uso: scripts\medir_pc.bat
rem =====================================================
setlocal
cd /d "%~dp0..\.."

rem Acentos bien guardados en el reporte (ver revisar_stock_negativo.bat).
chcp 65001 >nul
set PYTHONIOENCODING=utf-8

"%~dp0..\.venv\Scripts\python.exe" -m pos_uniformes.scripts.medir_pc %*
if errorlevel 1 (
    echo.
    echo *** El medidor no pudo terminar. Copia lo de arriba y mandalo. ***
    pause
    exit /b 1
)

echo.
set /p MANDAR=Se lo mando a Claude? (s/n):
if /i "%MANDAR%"=="s" call "%~dp0enviar_reporte.bat"

pause
