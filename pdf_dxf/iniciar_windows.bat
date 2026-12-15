@echo off
setlocal
cd /d "%~dp0"
echo === PDF a CAD (DXF) ===
where py >nul 2>nul
if errorlevel 1 (
    echo Necesitas Python 3.11 o 3.12 y el lanzador py en PATH.
    pause
    exit /b 1
)
if not exist .venv\Scripts\python.exe (
    py -3.11 -m venv .venv
    if errorlevel 1 py -m venv .venv
)
if not exist .venv\Scripts\python.exe (
    echo No se ha podido crear el entorno virtual.
    pause
    exit /b 1
)
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Error instalando dependencias. Verifica tu conexion a Internet.
    pause
    exit /b 1
)
python -m streamlit run app.py
pause
