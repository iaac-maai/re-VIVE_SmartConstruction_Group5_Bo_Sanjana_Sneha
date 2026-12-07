@echo off
rem Record pen strokes. Double-click, type a name, draw, press Ctrl+C to stop.
cd /d "%~dp0"
set "PY=C:\HRC-HTCVIVE-PORTABLE\python\venv\Scripts\python.exe"
set "PYTHONIOENCODING=utf-8"
set "NAME=%~1"
if "%NAME%"=="" set /p NAME=Name for this recording (e.g. cornice curl 01): 
set "LAYER=%~2"
if "%LAYER%"=="" set LAYER=EXISTING
echo.
echo Recording "%NAME%"  (layer %LAYER%).  Draw on the board.  Press Ctrl+C when finished.
echo.
"%PY%" record.py --board board.json --label "%NAME%" --layer %LAYER%
echo.
set /p PUSH=Add to the database and push to GitHub now? [y/N] 
if /i "%PUSH%"=="y" "%PY%" publish.py
pause
