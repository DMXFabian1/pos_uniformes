@echo off
rem =====================================================
rem  Medidor MAXIMODA en un KIOSKO (que no tiene Python).
rem
rem  Abre el mismo programa del kiosko en modo --medir:
rem  no abre la venta, solo mide esta PC (maquina, disco,
rem  red, lecturas de Venta rapida y membresia) y SOLO LEE.
rem  Tarda como un minuto. Al final abre el reporte en el
rem  Bloc de notas y deja una copia en la PC principal
rem  (C:\pos_updates\mediciones), que medir_pc.bat junta.
rem
rem  Se puede correr con el kiosko abierto.
rem  Uso: doble clic aqui, o desde \\<principal>\pos_updates
rem =====================================================
setlocal
set APPDIR=%LOCALAPPDATA%\PresupuestosSatelite\app
set EXE=
for %%f in ("%APPDIR%\PresupuestosSatelite*.exe") do set EXE=%%f
if not defined EXE (
    echo No encontre el programa del kiosko en %APPDIR%.
    echo Abre el kiosko una vez con su acceso directo y vuelve a intentar.
    pause
    exit /b 1
)
echo Midiendo esta PC con %EXE% ...
echo (sale una ventanita; al terminar se abre el reporte)
start "" "%EXE%" --medir
exit /b 0
