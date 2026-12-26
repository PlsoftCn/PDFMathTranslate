@echo off
setlocal
cd /d "%~dp0"

rem Drag a PDF file onto this .bat icon and it will be translated.
rem Keep this file ASCII-only (cmd reads .bat in the OEM codepage).
rem Engine: google (Bing is blocked with HTTP 403 in mainland network).

if "%~1"=="" (
  echo Drag one PDF file onto this icon. Nothing to do.
  pause
  exit /b 1
)
if not exist "build\pdf2zh.exe" (
  echo [ERROR] build\pdf2zh.exe not found. Rebuild the environment first.
  pause
  exit /b 1
)

set "OUTFOLDER=%~dp1translated"
echo Input : %~1
echo Output: %OUTFOLDER%
echo Translating, please wait (first run is slow)...
if not exist "%OUTFOLDER%" mkdir "%OUTFOLDER%"
"build\pdf2zh.exe" "%~1" -s google -lo zh -o "%OUTFOLDER%"

echo.
echo Exit code: %errorlevel%
if exist "%OUTFOLDER%" start "" "%OUTFOLDER%"
pause