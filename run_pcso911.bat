@echo off
rem Starts PCSO911 from this folder with its own .venv, so a desktop shortcut
rem works without opening PowerShell and changing directory first.
rem
rem Run it signed in as the Windows account that owns the PCSO911 secrets.
rem Credential Manager is per user, so any other account gets "Credential
rem Manager has no PCSO911/..." and main.py exits.

rem %~dp0 is this file's own folder, wherever the repo was cloned.
cd /d "%~dp0"

".venv\Scripts\python.exe" main.py

rem Keeps the window open after main.py ends, so an error message can be
rem read instead of the window closing on it.
echo.
echo PCSO911 has stopped. Read any message above, then press a key to close this window.
pause >nul
