@echo off
chcp 65001 >nul
cd /d "%~dp0"
title JARVIS - iniciar
setlocal enabledelayedexpansion
REM Bracos ligados: o JARVIS pode ARRUMAR esta maquina quando voce mandar
REM (maquina.arrumar / arrumar-pc.bat). Ele continua sem tocar em driver,
REM essencial nem no que depende do seu uso. Desligue com JARVIS_HOST_ARRUMAR=0
REM no .env se preferir so diagnostico.
if not defined JARVIS_HOST_ARRUMAR set JARVIS_HOST_ARRUMAR=1
REM Celular ligado (0.95.14): sem isto, "descobre o celular na rede" respondia
REM "esta desligado" e mandava o dono digitar `set` no prompt. O padrao e
REM ligado; para desligar, JARVIS_HOST_CELULAR=0 no .env.
REM 0.105.91 - padrao LIGADO mesmo com .env (chaves): so desliga quem
REM escreveu a linha no .env. Antes era "if not exist .env" e o PC do
REM dono (com .env so de chaves) subia com os bracos desligados.
if not defined JARVIS_HOST_CELULAR set JARVIS_HOST_CELULAR=1
if exist ".env" findstr /B /L /C:"JARVIS_HOST_CELULAR=" ".env" >nul 2>nul && set JARVIS_HOST_CELULAR=
REM PC ligado (0.99.22): sem isto, pedir pelo celular "abre o bloco de notas" respondia
REM "a camada do PC esta desligada". O dono pediu confianca na rede de casa: quem
REM alcanca a API na mesma rede pode abrir programa, com confirmacao em cada pedido.
REM Para desligar, JARVIS_HOST_PC=0 no .env.
if not defined JARVIS_HOST_PC set JARVIS_HOST_PC=1
if exist ".env" findstr /B /L /C:"JARVIS_HOST_PC=" ".env" >nul 2>nul && set JARVIS_HOST_PC=

echo.
echo   JARVIS - iniciar
echo   ----------------------------------------------------------------
echo   Esta janela faz o que falta e diz o que esta fazendo:
echo     1. cria o ambiente Python (.venv), se ainda nao existir
echo     2. instala as bibliotecas, se faltarem
echo     3. se atualiza sozinho (so o que mudou) antes de subir
echo     4. sobe a API com a interface e abre o navegador
echo.
echo   Nao precisa de Node, nem de npm install, nem de Git.
echo.

if not exist "iniciar.py" goto pastel_errada

REM ------------------------------------------------------------------ 1. Python
if exist ".venv\Scripts\python.exe" goto tem_venv

set PYCMD=
py -3 --version >nul 2>nul
if not errorlevel 1 set PYCMD=py -3
if not defined PYCMD (
  python --version >nul 2>nul
  if not errorlevel 1 set PYCMD=python
)
if not defined PYCMD goto sem_python

echo   [1/4] Criando o ambiente Python em .venv (uma vez so, cerca de 1 minuto)...
%PYCMD% -m venv .venv
if not exist ".venv\Scripts\python.exe" goto venv_falhou
echo         pronto.
goto tem_venv

:sem_python
echo.
echo   Nao achei o Python 3 nesta maquina.
echo   Instale o Python 3.11 ou mais novo em https://www.python.org/downloads/windows/
echo   Na primeira tela do instalador, marque "Add python.exe to PATH".
echo   Depois rode este arquivo de novo.
echo.
pause
exit /b 1

:venv_falhou
echo.
echo   A criacao do .venv falhou. Copie as mensagens acima e mande para mim.
echo.
pause
exit /b 1

REM ---------------------------------------------------------- 2. Bibliotecas
:tem_venv
".venv\Scripts\python.exe" -c "import uvicorn, fastapi, dotenv" >nul 2>nul
if not errorlevel 1 goto tem_bibliotecas

echo   [2/4] Instalando as bibliotecas Python (so na primeira vez).
echo         O pip mostra o progresso abaixo. Pode levar de 2 a 5 minutos.
echo.
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto pip_falhou
echo.
echo         bibliotecas prontas.
goto tem_bibliotecas

:pip_falhou
echo.
echo   A instalacao parou. Duas causas comuns:
echo     - sem internet: conecte e rode de novo;
echo     - mensagem citando "Microsoft Visual C++ 14.0": veja o fim de
echo       docs\PENDRIVE.md, secao "Sem compilador no Windows".
echo.
pause
exit /b 1

REM ---------------------------------------------------------------- 3. Subir
:tem_bibliotecas
if exist "web-dist\index.html" goto tem_interface
if exist "dist\index.html" goto tem_interface
echo   [aviso] Nao achei a interface compilada (web-dist\index.html).
echo           A API sobe, mas a tela nao. Rode atualizar.bat para trazer
echo           a pasta web-dist de novo.
echo.

:tem_interface
REM 0.78.0: o JARVIS se atualiza SOZINHO aqui, antes de subir.
REM O momento e o segredo: ainda nao existe processo na memoria, entao copiar
REM arquivo e seguro. Se qualquer passo falhar (sem internet, hash estranho,
REM palco incompleto), ele sobe na versao atual e diz o motivo - nunca trava.
REM Desligar: coloque JARVIS_AUTO_ATUALIZAR=0 no .env.
set JARVIS_ATUALIZACAO=1
set JARVIS_AUTO_ATUALIZAR=1
REM 0.105.71 - o PC do dono tinha JARVIS_ATUALIZACAO_URL apontando para a
REM branch antiga arena/cb946edc-victor-alexandre. Sem isso, a varredura delta
REM do --auto servia a 0.105.16 (branch antiga), falhava nos sha256 e caia no
REM zip inteiro. Antes de varreduzir, tira do .env essa linha (se ela tem a
REM branch arquivada): o updater passa a usar main sozinho - nem depende do
REM server/atualizacao.py local estar corrigido. So toca nessa linha; o resto
REM do .env (chaves, storage, .env do Drive) fica intocado.
REM 0.105.90 - vale para qualquer branch de sessao arena/<...> deste repo,
REM nao so a cb946edc: branch de sessao arquivada nunca e a fonte.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = Join-Path $PWD '.env'; if (Test-Path $p) { $l = [System.IO.File]::ReadAllLines($p); $m = $false; $n = @(); foreach ($linha in $l) { if ($linha -match '^\s*JARVIS_ATUALIZACAO_URL\s*=' -and $linha -match '/arena/' -and $linha -match 'Victor-Alexandre-') { $m = $true } else { $n += $linha } }; if ($m) { [System.IO.File]::WriteAllLines($p, $n); Write-Output '   [.env] retirei a URL da branch antiga; o updater usa main.' } }"
echo   [3/4] Procurando versao nova (so o que mudou)...
".venv\Scripts\python.exe" -m server.atualizacao --auto
set AUTO=%errorlevel%
REM Marca que a checagem ja foi feita aqui: o iniciar.py nao repete (sem baixar 2x).
set JARVIS_AUTO_FEITO=1
if "%AUTO%"=="4" goto deps_mudaram
if "%AUTO%"=="1" goto auto_falhou
goto subir

:deps_mudaram
echo.
echo   As dependencias mudaram. Instalando o que falta (uma vez)...
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
echo   pronto.
goto subir

:auto_falhou
echo.
echo   A atualizacao automatica nao terminou. Sigo com a versao atual.
echo   Para tentar de novo na mao: feche esta janela e rode atualizar.bat.

:subir
echo.
echo   [4/4] Subindo o JARVIS. O navegador abre sozinho quando a API responder.
echo         Na proxima vez ele se atualiza sozinho antes de subir.
echo         Para parar: feche esta janela no X.
echo         O endereco para abrir no CELULAR aparece aqui embaixo (o IP do PC).
echo.
:subir_loop
REM 0.105.83 - bootstrap: o server velho (sem watchdog) pode estar na porta 8000.
REM Sem matar ele, o server novo nao sobe (porta ocupada) e o navegador atinge o
REM antigo, que nunca se reinicia. Libera a porta antes de subir o novo.
powershell -NoProfile -Command "try { $c = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction Stop; foreach ($x in $c) { Stop-Process -Id $x.OwningProcess -Force -ErrorAction SilentlyContinue } } catch {}"
timeout /t 2 /nobreak >nul
start "" /min powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "for($i=0;$i -lt 120;$i++){ try { $r=Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 2; if($r.StatusCode -eq 200){ Start-Process cmd -ArgumentList '/c','start','','http://localhost:8000'; break } } catch {}; Start-Sleep -Milliseconds 500 }"

REM 0.99.22 - escuta na rede: o dono usa o JARVIS pelo celular (o PC nao tem
REM microfone). Em 127.0.0.1 o telefone nao consegue abrir a pagina.
".venv\Scripts\python.exe" iniciar.py --host 0.0.0.0
set CODIGO=%errorlevel%
echo.
REM 0.105.82 - o server reiniciou sozinho (codigo 42) por aplicacao de
REM update. Re-lanca de novo com o codigo novo, sem o dono fechar nada.
if "%CODIGO%"=="42" (
    echo   [JARVIS] Atualizacao aplicada - reiniciando com o codigo novo...
    echo.
    goto subir_loop
)
if not "%CODIGO%"=="0" goto saiu_com_erro
echo   A janela do JARVIS foi fechada.
echo.
pause
exit /b 0

:saiu_com_erro
echo   O JARVIS parou com codigo %CODIGO%. Leia a mensagem acima.
echo   Se falar de porta ocupada, o proprio texto mostra a porta seguinte.
echo.
pause
exit /b %CODIGO%

:pastel_errada
echo.
echo   Este arquivo precisa ficar dentro da pasta do JARVIS, ao lado do iniciar.py.
echo   Pasta atual: %CD%
echo.
pause
exit /b 1
