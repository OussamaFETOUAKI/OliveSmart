@echo off
setlocal
set "chrome=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%chrome%" set "chrome=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not exist "%chrome%" set "chrome=%LocalAppData%\Google\Chrome\Application\chrome.exe"
if not exist "%chrome%" (
    echo Google Chrome introuvable.
    pause
    exit /b 1
)
start "" "%chrome%" --new-window "http://127.0.0.1:8500/ui/dc1/services" "http://127.0.0.1:9090/targets" "http://127.0.0.1:3000/d/olivesmart-operations/olivesmart-supervision" "http://127.0.0.1:9000/dashboard?id=olivesmart" "http://127.0.0.1:8086/job/OliveSmart/"
