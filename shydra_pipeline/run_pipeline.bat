@echo off
REM Dipanggil oleh Task Scheduler (tiap jam). Bisa juga dijalankan manual.
REM Semua log normal ada di logs\pipeline.log (ditulis oleh run_pipeline.py).
REM File logs\scheduler_error.log hanya berisi error yang terjadi SEBELUM
REM logging Python siap (misalnya paket belum terpasang atau path python salah).
cd /d "%~dp0"
if not exist logs mkdir logs
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" run_pipeline.py > nul 2>> "logs\scheduler_error.log"
exit /b %ERRORLEVEL%