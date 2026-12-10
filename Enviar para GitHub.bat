@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "DESTINO=%USERPROFILE%\OneDrive - CABLE BOX ELETRONICA LTDA\Documentos\GitHub\WMC-VENDAS"
if not exist "%DESTINO%\.git" (
  echo Nao achei o repositorio em: %DESTINO%
  echo Crie o guhsb/WMC-VENDAS no GitHub e clone pelo GitHub Desktop nessa pasta.
  pause
  exit /b 1
)
echo Copiando o programa para %DESTINO% ...
echo (dados, senhas/acessos, testes e docs NAO vao para o GitHub)
robocopy "%~dp0." "%DESTINO%" /MIR /XD .git dist build __pycache__ dados testes docs acessos instalar /XF controle.json *.pyc *.log /NFL /NDL /NJH /NJS /NP
if errorlevel 8 (
  echo Deu erro ao copiar. Tire um print e mande para o Claude.
  pause
  exit /b 1
)
rem controle.json (o interruptor) so vai na primeira vez; depois edite direto no site do GitHub
if not exist "%DESTINO%\controle.json" copy "%~dp0controle.json" "%DESTINO%\controle.json" >nul
echo.
echo Pronto. Agora no GitHub Desktop: repositorio WMC-VENDAS, escreva um resumo,
echo clique em "Commit to main" e depois em "Push origin".
pause
