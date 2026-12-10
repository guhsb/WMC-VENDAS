@echo off
chcp 65001 >nul
set "PYW=C:\Users\fisca\AppData\Local\Python\pythoncore-3.15-64\pythonw.exe"
set "PY=C:\Users\fisca\AppData\Local\Python\pythoncore-3.15-64\python.exe"
if exist "%PYW%" (
  start "" "%PYW%" "%~dp0rodar.pyw"
) else (
  py "%~dp0rodar.pyw"
)
