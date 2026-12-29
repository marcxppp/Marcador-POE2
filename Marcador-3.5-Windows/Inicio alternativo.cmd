@echo off
setlocal
cd /d "%~dp0"
if not exist "Iniciar.pyw" goto falta
where pythonw.exe >nul 2>nul
if not errorlevel 1 (
    start "" /b pythonw.exe -B "Iniciar.pyw"
    exit /b 0
)
where pyw.exe >nul 2>nul
if not errorlevel 1 (
    start "" /b pyw.exe -3 -B "Iniciar.pyw"
    exit /b 0
)
echo Comprueba que tienes Python 3.9 o posterior con Tcl/Tk.
pause
exit /b 1

:falta
echo Extrae el ZIP completo en una carpeta nueva. Conserva la carpeta marcador.
pause
exit /b 1
