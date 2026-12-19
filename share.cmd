@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -u share.py
if errorlevel 1 pause
