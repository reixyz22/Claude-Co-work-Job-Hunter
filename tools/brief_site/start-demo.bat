@echo off
rem Booth demo: fresh fictional data in db\demo.db, dashboard on http://127.0.0.1:8787
cd /d "%~dp0"
py ..\..\db\demo_seed.py
py serve.py --db ..\..\db\demo.db --no-build
