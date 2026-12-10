@echo off
chcp 65001 >nul
rem Atualiza os dados do WMC Vendas (vendedores, clientes, produtos, listas, promocoes).
set "PY=C:\Users\fisca\AppData\Local\Python\pythoncore-3.15-64\python.exe"
if not exist "%PY%" set "PY=py"
"%PY%" "%~dp0atualizar_dados.py"
if /i not "%1"=="agendado" pause
