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
if not exist ".env" if not defined JARVIS_HOST_CELULAR set JARVIS_HOST_CELULAR=1
REM PC ligado (0.99.22): sem isto, pedir pelo celular "abre o bloco de notas" respondia
REM "a camada do PC esta desligada". O dono pediu confianca na rede de casa: quem
REM alcanca a API na mesma rede pode abrir programa, com confirmacao em cada pedido.
REM Para desligar, JARVIS_HOST_PC=0 no .env.
if not exist ".env" if not defined JARVIS_HOST_PC set JARVIS_HOST_PC=1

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
REM 0.105.75 - fora a base de atualizacao para main no AMBIENTE. O .env pode
REM ter JARVIS_ATUALIZACAO_URL apontando para a branch antiga, e o updater
REM velho (0.105.16) no neutraliza (no tem a correo do _base()): o delta
REM baixa a branch antiga, o sha256 no bate com o manifesto de main, e o PC
REM cai no zip inteiro toda vez. O load_dotenv no sobrescreve varivel j
REM definida no ambiente, ento a varivel deste .bat GANHA do .env: o
REM updater (velho ou novo) usa main, o delta confere, e o zip no  preciso.
set JARVIS_ATUALIZACAO_URL=https://raw.githubusercontent.com/vitor120956-max/Victor-Alexandre-/main
REM 0.105.71 - o PC do dono tinha JARVIS_ATUALIZACAO_URL apontando para a
REM branch antiga arena/cb946edc-victor-alexandre. Sem isso, a varredura delta
REM do --auto servia a 0.105.16 (branch antiga), falhava nos sha256 e caia no
REM zip inteiro. Antes de varreduzir, tira do .env essa linha (se ela tem a
REM branch arquivada): o updater passa a usar main sozinho - nem depende do
REM server/atualizacao.py local estar corrigido. So toca nessa linha; o resto
REM do .env (chaves, storage, .env do Drive) fica intocado.
REM 0.105.72 - O auto_ligado() em server/atualizacao.py le o .env DIRETAMENTE
REM do arquivo, e o .env TEM PRIORIDADE sobre a variavel de ambiente que este
REM .bat define. Assim, mesmo fazendo `set JARVIS_AUTO_ATUALIZAR=1` aqui, se o
REM .env tiver JARVIS_AUTO_ATUALIZAR=0, o updater e desligado e nada e
REM aplicado antes de subir (o dono viu a pagina abrir na versao antiga).
REM Este bloco tambem forca JARVIS_AUTO_ATUALIZAR=1 no .env: se a linha
REM existir com valor 0/nao/false/off, vira 1; se nao existir, e adicionada.
REM O resto do .env fica intocado.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = Join-Path $PWD '.env'; if (Test-Path $p) { $l = [System.IO.File]::ReadAllLines($p); $m = $false; $a = $false; $n = @(); foreach ($linha in $l) { $stale = ($linha -match '^[ \t]*JARVIS_ATUALIZACAO_URL[ \t]*=') -and ($linha -match 'arena/cb946edc-victor-alexandre'); $auto = $linha -match '^[ \t]*JARVIS_AUTO_ATUALIZAR[ \t]*='; if ($stale) { $m = $true } elseif ($auto) { $a = $true; $v = ($linha -split '=',2)[1].Trim().Trim('\"').Trim(\"'\").ToLower(); if ($v -ne '1') { $n += 'JARVIS_AUTO_ATUALIZAR=1' } else { $n += $linha } } else { $n += $linha } }; if (-not $a) { $n += 'JARVIS_AUTO_ATUALIZAR=1' }; if ($m -or $a -or ($l.Count -ne $n.Count)) { [System.IO.File]::WriteAllLines($p, $n) }; if ($m) { Write-Output '   [.env] retirei a URL da branch antiga; o updater usa main.' }; if ($a -and ($l -ne $n)) { Write-Output '   [.env] forcei JARVIS_AUTO_ATUALIZAR=1 para o updater rodar.' } elseif (-not $a) { Write-Output '   [.env] adicionei JARVIS_AUTO_ATUALIZAR=1 para o updater rodar.' } }"
echo   [3/4] Procurando versao nova (so o que mudou)...
REM 0.105.76 - o raw.githubusercontent.com pode estar bloqueado nesta rede
REM (000). Se estiver, o --auto trava: o updater tenta o raw para cada um
REM dos arquivos do delta com timeout longo (68 x 30s = mais de 30 minutos,
REM parece travado). Sondamos o raw com um teto curto (8s). Se bloqueado,
REM verifica se o updater tem a sonda interna (usar_api_direto): se sim,
REM roda o --auto (delta via API, sem trava); senao, vai para o zip.
set ROTA=
for /f "delims=" %%i in ('powershell -NoProfile -ExecutionPolicy Bypass -Command "$ok=$true; try { $r=Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/vitor120956-max/Victor-Alexandre-/main/package.json' -TimeoutSec 8 -Method Head } catch { $ok=$false }; if($ok){ Write-Output 'RAW_OK' } else { Write-Output 'RAW_BLOCKED' }"') do set ROTA=%%i
if "%ROTA%"=="RAW_BLOCKED" goto verifica_updater
goto rodar_auto


:deps_mudaram
echo.
echo   As dependencias mudaram. Instalando o que falta (uma vez)...
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
echo   pronto.
goto subir


:verifica_updater
REM 0.105.76 - raw bloqueado. Se o updater tem a sonda interna (string
REM "usar_api_direto" em server/atualizacao.py), ele usa a API diretamente:
REM roda o --auto (delta, sem trava). Senao (updater velho 0.105.16),
REM vai para o zip inteiro.
findstr /c:"usar_api_direto" "server\atualizacao.py" >nul 2>nul
if not errorlevel 1 goto rodar_auto
goto auto_falhou

:rodar_auto
REM 0.105.72 - O --forcar s existe no updater novo (server/atualizacao.py com
REM o flag). Se o updater local for velho (0.105.16), argparse rejeita o
REM --forcar e o --auto nem roda. Detecta pelo findstr: se o arquivo tem a
REM string "--forcar", passa; senao, passa s o --auto.
set FORCAR=
findstr /c:"--forcar" "server\atualizacao.py" >nul 2>nul
if not errorlevel 1 set FORCAR=--forcar
".venv\Scripts\python.exe" -m server.atualizacao --auto %FORCAR%
set AUTO=%errorlevel%
REM Marca que a checagem ja foi feita aqui: o iniciar.py nao repete (sem baixar 2x).
set JARVIS_AUTO_FEITO=1
if "%AUTO%"=="4" goto deps_mudaram
if "%AUTO%"=="1" goto auto_falhou
REM 0.105.74 - o --auto pode devolver 0 tanto quando atualizou (sem deps),
REM quando ja era a ultima, quanto quando FALHOU (delta recusado por sha256).
REM Antes, o .bat confiava s no code e, com updater velho (que devolve 0
REM mesmo na falha), nao fazia o plano B do zip. Agora, se o code for 0,
REM pergunta ao --verificar: 0 = ha versao nova disponivel. Se ha, o --auto
REM nao atualizou de verdade -> cai no zip. 3 = ja ultima; 5 = fonte mais
REM antiga (nao faz zip, que poderia trazer versao velha).
".venv\Scripts\python.exe" -m server.atualizacao --verificar >nul 2>nul
set VERIF=%errorlevel%
if "%VERIF%"=="0" goto auto_falhou
goto subir
:auto_falhou
REM 0.105.74 - o delta do updater falhou (sha256 que no bate, rota servindo
REM contedo diferente). Se s seguisse para subir, o PC ficava na verso
REM velha. Faz o **zip inteiro** pelo codeload (o mesmo plano B do
REM atualizar.bat), que  contedo autoconsistente e no depende do manifesto.
REM A copia preserva .env, .venv, storage, node_modules e .git do dono.
echo.
echo   [3/4] Delta recusado. Vou pelo zip inteiro (plano B)...
set JARVIS_DESTINO=%CD%
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $z=$env:TEMP+'\jarvis-novo.zip'; $d=$env:TEMP+'\jarvis-novo'; $url='https://codeload.github.com/vitor120956-max/Victor-Alexandre-/zip/refs/heads/main'; if(Test-Path $d){Remove-Item $d -Recurse -Force}; if(Test-Path $z){Remove-Item $z -Force}; Write-Host '  baixando...' -NoNewline; if(Get-Command curl.exe -ErrorAction SilentlyContinue){ & curl.exe -L --progress-bar --max-time 900 -o $z $url; $rc=$LASTEXITCODE } else { Invoke-WebRequest -Uri $url -OutFile $z; $rc=0 }; Write-Host ''; if($rc -ne 0){ Write-Host '  timeout ou erro no download'; exit 1 }; if(-not (Test-Path $z) -or (Get-Item $z).Length -lt 1000){ Write-Host '  download falhou'; exit 1 }; Write-Host '  extraindo...'; Expand-Archive -LiteralPath $z -DestinationPath $d -Force; $r=(Get-ChildItem -LiteralPath $d -Directory | Select-Object -First 1).FullName; Write-Host '  copiando...' -NoNewline; $sw=[System.Diagnostics.Stopwatch]::StartNew(); robocopy $r $env:JARVIS_DESTINO /E /XF .env /XD .venv storage node_modules .git /NFL /NDL /NJH /NJS /R:0 /W:0; $rc=$LASTEXITCODE; $sw.Stop(); Write-Host ''; if($rc -ge 8){ Write-Host ('  robocopy falhou (exit '+$rc+')'); exit 1 } else { Write-Host ('  copiado em '+[int]$sw.Elapsed.TotalSeconds+'s'); exit 0 }"
if errorlevel 1 goto auto_zip_falhou
echo   zip aplicado.
goto subir

:auto_zip_falhou
echo.
echo   A atualizacao automatica nao terminou, nem o zip inteiro.
echo   Sigo com a versao atual. Para tentar de novo na mao: rode atualizar.bat.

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
