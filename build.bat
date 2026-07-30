@echo off
setlocal
cd /d "%~dp0"
python scripts\build_release.py
exit /b %errorlevel%
