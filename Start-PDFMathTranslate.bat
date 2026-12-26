@echo off
setlocal
cd /d "%~dp0"

rem PDFMathTranslate launcher.
rem ASCII-only on purpose: cmd.exe reads .bat with the OEM/ANSI codepage,
rem so non-ASCII text or non-ASCII filenames can break parsing.

set APP=build\pdf2zh.exe

rem ---- 1) already running? then only open the page, do NOT start a 2nd instance
powershell -NoProfile -Command "if (Get-Process pdf2zh -ErrorAction SilentlyContinue) { exit 3 }"
if "%errorlevel%"=="3" goto open_page

rem ---- 2) pick what to start
if exist "%APP%" goto run_app
if exist ".venv\Scripts\pythonw.exe" goto run_venv
echo [ERROR] Neither build\pdf2zh.exe nor .venv exists.
echo Open the deployment manual in this folder to rebuild the environment.
pause
exit /b 1

:run_app
start "" "%APP%" -i -s google
goto open_page

:run_venv
start "" ".venv\Scripts\pythonw.exe" -m pdf2zh.pdf2zh -i -s google

:open_page
echo Waiting for the web UI (first launch 3-5 minutes)...
rem Always open the page in Edge: the system default browser association on
rem this machine is broken (points to a QQ Browser that is not installed),
rem and old non-Chromium browsers cannot run this Gradio UI at all.
powershell -NoProfile -Command "$i=0; while($i -lt 72){ try { Invoke-WebRequest 'http://localhost:7860' -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop | Out-Null; $e1='C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'; $e2='C:\Program Files\Microsoft\Edge\Application\msedge.exe'; $e=$null; if (Test-Path $e1) { $e=$e1 } elseif (Test-Path $e2) { $e=$e2 }; if ($e) { Start-Process $e 'http://localhost:7860' } else { Start-Process 'http://localhost:7860' }; exit 0 } catch { Start-Sleep -Seconds 5; $i++ } }; Write-Host 'Not ready yet. Open http://localhost:7860 in Microsoft Edge by hand.'"
exit /b 0