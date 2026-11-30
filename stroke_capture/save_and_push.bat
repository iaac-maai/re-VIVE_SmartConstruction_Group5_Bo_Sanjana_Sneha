@echo off
rem Add new recordings to the stroke database and push them to GitHub.
cd /d "%~dp0"
"C:\HRC-HTCVIVE-PORTABLE\python\venv\Scripts\python.exe" publish.py %*
if exist data\stroke_viewer.html start "" data\stroke_viewer.html
pause
