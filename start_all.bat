@echo off
rem Run from an Anaconda Prompt with (pop) active.  start_all.bat  = software BENCH-01 ;  start_all.bat esp = real ESP32
set BENCH=
if /i "%1"=="esp" set BENCH=--no-bench
start "POP server" cmd /k "set ENABLE_FAULT_INJECTION=1&& uvicorn server.main:app --host 0.0.0.0 --port 8000"
timeout /t 6 /nobreak >nul
start "POP gateways" cmd /k "python gateway\run_all.py %BENCH%"
timeout /t 8 /nobreak >nul
start http://127.0.0.1:8000/?console=1
