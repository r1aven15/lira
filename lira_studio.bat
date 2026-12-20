@echo off
chcp 65001 >nul
cd /d "%~dp0"
python lira_studio.py
if errorlevel 1 pause
