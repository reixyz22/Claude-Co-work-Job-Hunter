@echo off
REM Runs one unattended /sweep in a workspace and logs it. The scheduled task calls this.
REM   run-sweep.bat "C:\Users\you\jobhunter"
REM With no argument it uses the current folder.
setlocal
set "WS=%~1"
if "%WS%"=="" set "WS=%CD%"
cd /d "%WS%" || exit /b 1
if not exist logs mkdir logs
for /f %%d in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd"') do set "D=%%d"
set "LOG=logs\sweep-%D%.log"
echo ==== sweep started %D% %TIME% in %WS% ==== >> "%LOG%"
REM /sweep verifies postings in Chrome (Claude in Chrome); start it and give the extension time to connect.
tasklist /fi "imagename eq chrome.exe" | find /i "chrome.exe" >nul || (start "" chrome & timeout /t 20 /nobreak >nul)
call claude -p "Run the sweep skill (/sweep) end to end, following .claude/skills/sweep/SKILL.md. This is an unattended scheduled run: nobody is watching, so never stop to ask a question; make the reasonable call and say which call you made in the brief." --chrome >> "%LOG%" 2>&1
echo ==== sweep finished %TIME%, exit code %ERRORLEVEL% ==== >> "%LOG%"
