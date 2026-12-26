@echo off
setlocal
cd /d "%~dp0"

rem Simple local PDF translation web page (no Gradio). Runs on port 7861.
rem ASCII-only on purpose: cmd.exe parses .bat with the OEM/ANSI codepage.

set PY=.venv\Scripts\pythonw.exe
if not exist "%PY%" set PY=pythonw.exe

rem ---- already listening? then only open the page, do NOT start a 2nd instance
powershell -NoProfile -Command "if (Get-NetTCPConnection -LocalPort 7861 -State Listen -ErrorAction SilentlyContinue) { exit 3 } else { exit 0 }"
if "%errorlevel%"=="3" goto open_page

start "" "%PY%" web_simple.py

:open_page
powershell -NoProfile -Command "$i=0; while($i -lt 30){ if (Get-NetTCPConnection -LocalPort 7861 -State Listen -ErrorAction SilentlyContinue) { $e1='C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'; $e2='C:\Program Files\Microsoft\Edge\Application\msedge.exe'; $e=$null; if (Test-Path $e1) { $e=$e1 } elseif (Test-Path $e2) { $e=$e2 }; if ($e) { Start-Process $e 'http://localhost:7861' } else { Start-Process 'http://localhost:7861' }; exit 0 }; Start-Sleep -Seconds 2; $i++ }; Write-Host 'Not ready. Open http://localhost:7861 by hand.'"
exit /b 0
