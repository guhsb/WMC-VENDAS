@echo off
chcp 65001 >nul
cd /d "%~dp0"
python conferir.py %*
if errorlevel 1 (
  py conferir.py %*
)
