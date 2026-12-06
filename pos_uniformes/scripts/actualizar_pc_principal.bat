@echo off
rem =====================================================
rem  Actualiza el POS en la PC principal (todo en uno):
rem  git pull + migraciones + build + publicar a kioskos
rem  Uso: scripts\actualizar_pc_principal.bat
rem =====================================================
setlocal
cd /d "%~dp0.."

rem Auto-log: todo lo que salga en pantalla queda tambien en
rem reportes\ultimo_update.log (para mandarlo con enviar_reporte.bat)
if not exist reportes mkdir reportes
if not defined POS_UPDATE_LOGGING (
    set POS_UPDATE_LOGGING=1
    rem Solo estetica: letras cian sobre negro, no cambia ningun paso.
    color 0B
    rem Portada animada en arte ASCII antes de empezar: scripts\portada_animada.py
    rem Va aqui, fuera del log, porque necesita la consola. Si falla, sigue.
    .venv\Scripts\python.exe scripts\portada_animada.py 2>nul
    call "%~f0" 2>&1 | powershell -NoProfile -Command "$input | Tee-Object -FilePath 'reportes\ultimo_update.log'"
    exit /b %ERRORLEVEL%
)

rem Portada en arte ASCII (solo se ve; ver scripts\banner_actualizacion.txt)
type scripts\banner_actualizacion.txt
echo.
echo   [i] sesion del %date% %time%
echo.
echo   root@maximoda:~# [1/3] trayendo lo nuevo del repositorio
echo.
rem Commit de antes, solo para listar despues que llego (no cambia nada).
set ANTES=
for /f %%h in ('git rev-parse HEAD 2^>nul') do set ANTES=%%h
git pull
if errorlevel 1 goto :error
echo.
if defined ANTES (
    echo   [+] lo que trae esta actualizacion:
    git --no-pager log --no-merges -n 25 --format="       > %%s" %ANTES%..HEAD
)

echo.
echo   root@maximoda:~# [2/3] build, respaldo, migraciones y publicacion
echo.
rem El orden y la vuelta atras viven en scripts\actualizar.py: primero el build
rem (sin publicar), luego respaldo + migraciones, y al final se publica a los
rem kioskos. Si algo falla antes de publicar, la base no se toca y el codigo
rem regresa a lo que corren los kioskos. Avisa por Telegram como termino.
call scripts\actualizar_seguro.bat
if errorlevel 1 goto :error

echo.
echo   root@maximoda:~# [3/3] tareas y servicios al dia
echo.
call scripts\postactualizacion.bat --pasos-unicos

rem PWA de vendedoras: la primera vez (o si le falta algo) se instala sola.
rem Pide permiso de administrador UNA vez (Node, certificado, firewall 8443).
pushd "%~dp0..\.."
"%~dp0..\.venv\Scripts\python.exe" -m pos_uniformes.scripts.pwa_vendedora_tienda --falta
if errorlevel 1 (
    echo   [i] instalando la PWA de vendedoras - acepta el permiso de administrador
    call "%~dp0instalar_pwa_vendedora.bat" sinpausa
)
popd

echo.
echo   +======================================================================+
echo   ^|                                                                      ^|
echo   ^|      _     ___  ____  _____  ___                                     ^|
echo   ^|     ^| ^|   ^|_ _^|/ ___^|^|_   _^|/ _ \    [OK] sistema al dia.            ^|
echo   ^|     ^| ^|    ^| ^| \___ \  ^| ^| ^| ^| ^| ^|                                   ^|
echo   ^|     ^| ^|___ ^| ^|  ___) ^| ^| ^| ^| ^|_^| ^|   [^>] version en los kioskos:     ^|
echo   ^|     ^|_____^|___^|^|____/  ^|_^|  \___/                                    ^|
echo   ^|                                                                      ^|
echo   +======================================================================+
if exist C:\pos_updates\PresupuestosSatelite\VERSION.txt (
    type C:\pos_updates\PresupuestosSatelite\VERSION.txt
) else (
    echo  (no se encontro C:\pos_updates - revisa el share)
)
echo.
pause
exit /b 0

:error
echo.
echo   +!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!+
echo   !                                                                      !
echo   !   [ERROR] ALGO FALLO - arriba dice que paso y como quedo todo.       !
echo   !                                                                      !
echo   !   Tambien llego por Telegram; el detalle esta en                     !
echo   !   reportes\ultimo_update.log                                         !
echo   !                                                                      !
echo   +!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!+
pause
exit /b 1
