@echo off
rem =====================================================
rem  Abre el POS principal buscando actualizaciones antes
rem  (mismo espiritu que el lanzador de los kioskos):
rem   - sin actualizaciones: abre al instante
rem   - con actualizaciones: pull + migraciones + build
rem     (publica a kioskos) y luego abre
rem   - si lo que corren los kioskos quedo atras del codigo
rem     (por ejemplo tras un pull a mano), tambien publica
rem   - sin internet o con error: abre la version actual, pero
rem     antes revisa lo publicado (republicar es local y no
rem     necesita internet: si una migracion quedo sin publicar,
rem     los kioskos no abren hasta que se publique)
rem =====================================================
setlocal
cd /d "%~dp0.."

rem Solo estetica: letras cian y la portada en arte ASCII
rem (scripts\banner_actualizacion.txt). No cambia ningun paso.
color 0B
type scripts\banner_actualizacion.txt
echo.
echo   root@maximoda:~# git fetch  ::  buscando actualizaciones
echo.
git fetch origin
if errorlevel 1 (
    echo Sin internet o sin acceso al repositorio - se queda la version actual.
    goto :revisar_publicado
)

rem En que rama esta esta copia y a cual remota mira. Importa porque lo que
rem sigue cuenta lo que falta CONTRA SU RAMA: si la copia esta parada en otra,
rem no le falta nada de esa, y antes salia "Ya estas al dia" — una respuesta
rem correcta a la pregunta equivocada. (02/10: por eso el acceso no bajaba nada.)
set RAMA=
for /f %%b in ('git rev-parse --abbrev-ref HEAD 2^>nul') do set RAMA=%%b
set ARRIBA=
for /f %%u in ('git rev-parse --abbrev-ref --symbolic-full-name @{u} 2^>nul') do set ARRIBA=%%u
if "%ARRIBA%"=="" (
    echo.
    echo *** La rama "%RAMA%" no esta conectada a ninguna rama remota. ***
    echo     Por eso no baja nada. Corre: scripts\revisar_actualizacion.bat
    echo.
    timeout /t 12 >nul
    goto :revisar_publicado
)

rem El centinela: si el conteo falla, NO se asume que estamos al dia.
set BEHIND=?
for /f %%c in ('git rev-list HEAD..@{u} --count 2^>nul') do set BEHIND=%%c
if "%BEHIND%"=="?" (
    echo.
    echo *** No se pudo saber si hay actualizaciones ^(sin internet?^). ***
    echo     Se abre la version actual. Corre: scripts\revisar_actualizacion.bat
    echo.
    timeout /t 10 >nul
    goto :revisar_publicado
)
if "%BEHIND%"=="0" (
    echo Ya estas al dia ^(rama %RAMA%^).
    goto :revisar_publicado
)

rem Solo estetica: portada animada en arte ASCII (scripts\portada_animada.py).
rem Nunca detiene nada: si falla o no hay consola, sigue de largo.
.venv\Scripts\python.exe scripts\portada_animada.py 2>nul
type scripts\banner_actualizacion.txt
echo.
echo   [+] hay %BEHIND% actualizacion(es). esto es lo que trae:
git --no-pager log --no-merges -n 25 --format="       > %%s" HEAD..@{u}
echo.
echo   root@maximoda:~# [1/2] trayendo lo nuevo
echo.
git pull
if errorlevel 1 (
    echo *** Fallo el pull - abriendo la version actual. Manda reporte con enviar_reporte.bat ***
    timeout /t 6 >nul
    goto :launch
)

rem El orden y la vuelta atras viven en scripts\actualizar.py: build (sin
rem publicar), respaldo + migraciones, y al final se publica a los kioskos.
rem Si algo falla antes de publicar, la base no se toca, el codigo regresa a
rem lo que corren los kioskos y el POS abre con eso. Avisa por Telegram.
:build
echo.
echo   root@maximoda:~# [2/2] build, respaldo, migraciones y publicacion
echo   [i] unos minutos; el detalle queda en reportes\ultimo_update.log
echo.
rem Solo estetica: mientras trabaja se ve la portada (en bucle, con el paso
rem actual abajo) y el texto va al log; si falla se ensena el final del log y
rem una tecla muestra el texto en vivo. Los pasos y el codigo de salida son
rem los mismos. (Dany, 01/12: "es donde queria que se viera el arte ascii".)
rem OJO: este bloque va DESPUES del git pull a proposito. Mientras corre, cmd
rem lee este .bat por posicion, y el pull lo puede cambiar: lo de antes del
rem pull no debe crecer ni encogerse, o al volver se leeria desde otro lado.
if not exist reportes mkdir reportes
if exist scripts\portada_animada.py (
    .venv\Scripts\python.exe scripts\portada_animada.py --mientras reportes\ultimo_update.log -- cmd /c scripts\actualizar_seguro.bat --al-abrir
) else (
    call scripts\actualizar_seguro.bat --al-abrir
)
if errorlevel 1 (
    echo *** La actualizacion no quedo - el POS abre con lo de antes. Arriba dice por que. ***
    timeout /t 8 >nul
)
goto :launch

rem ---------------------------------------------------------------
rem  Ya al dia con el repositorio, pero lo que corren los kioskos
rem  puede ser mas viejo: pasa cuando se hizo `git pull` a mano o
rem  cuando una build fallo. Si el commit publicado no es el de
rem  ahora, se vuelve a publicar. (2026-09-22: por eso salio
rem  "Base de datos no lista" en la principal.) Se llega aqui
rem  tambien sin internet: publicar es local, y si la base ya se
rem  migro sin publicar, los kioskos no abren (16-nov-2026).
rem ---------------------------------------------------------------
:revisar_publicado
set UPDATES=%POS_UNIFORMES_UPDATES_DIR%
if "%UPDATES%"=="" set UPDATES=C:\pos_updates
if not exist "%UPDATES%" goto :launch
if not exist "%UPDATES%\PresupuestosSatelite\VERSION.txt" (
    echo No hay nada publicado para los kioskos - publicando...
    goto :build
)
set PUBLICADO=
set /p PUBLICADO=<"%UPDATES%\PresupuestosSatelite\VERSION.txt"
if "%PUBLICADO%"=="" goto :launch
set AHORA=
for /f %%h in ('git rev-parse --short HEAD 2^>nul') do set AHORA=%%h
if "%AHORA%"=="" goto :launch
echo %PUBLICADO% | find /I "%AHORA%" >nul
if errorlevel 1 (
    echo Los kioskos corren %PUBLICADO% y el codigo va en %AHORA% - republicando...
    goto :build
)
echo Los kioskos ya tienen lo de ahora ^(%PUBLICADO%^).

:launch
rem Siempre: si la infraestructura ya esta al dia no toca nada (es barato).
call scripts\postactualizacion.bat
echo.
echo   root@maximoda:~# ./abrir_pos  ::  ACCESO CONCEDIDO
start "" .venv\Scripts\pythonw.exe main.py
exit /b 0
