@echo off
cd /d "%~dp0"
title Steam-Download-Overlay - dieses Fenster waehrend des Streams offen lassen
rem Nur eintragen, falls Steam nicht automatisch gefunden wird. Beispiel: set "STEAM=D:\Games\Steam"
set "STEAM="
set "PYCMD=python"
where py >nul 2>nul && set "PYCMD=py -3"
if defined STEAM (
  %PYCMD% server.py --steam "%STEAM%"
) else (
  %PYCMD% server.py
)
echo.
echo Das Overlay wurde beendet. Steht oben eine Fehlermeldung? Dann hilft die LIESMICH.txt weiter.
pause
