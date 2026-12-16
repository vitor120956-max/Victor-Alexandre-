@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo   JARVIS - atualizar para a ultima versao
echo.
echo   Antes de continuar: feche a janela da API (o X dela). Arquivo
echo   aberto pela API pode nao ser copiado.
echo.
pause
echo.

if exist ".git\" goto comgit
goto semgit

REM ===========================================================================
REM  Com Git: atualiza pelo repositorio, sem tocar em arquivo seu
REM ===========================================================================
:comgit
where git >nul 2>nul
if errorlevel 1 goto semgit

set RAMO=arena/cb946edc-victor-alexandre
set SUJO=
for /f "delims=" %%i in ('git status --porcelain 2^>nul') do set SUJO=1
if defined SUJO goto sujo

for /f "delims=" %%i in ('git rev-parse --abbrev-ref HEAD') do set ATUAL=%%i
echo   Ramo atual: %ATUAL%

echo   Buscando novidades no GitHub...
git fetch origin %RAMO%
if errorlevel 1 goto sointernet

if /i "%ATUAL%"=="%RAMO%" goto jaoneramo
echo   Trocando para %RAMO% ...
git checkout %RAMO% 2>nul
if errorlevel 1 git checkout -b %RAMO% origin/%RAMO%
if errorlevel 1 goto falhou

:jaoneramo
for /f "delims=" %%i in ('git rev-parse --short HEAD') do set ANTES=%%i
echo   Versao local: %ANTES%

git merge --ff-only FETCH_HEAD
if errorlevel 1 goto divergiu

for /f "delims=" %%i in ('git rev-parse --short HEAD') do set DEPOIS=%%i
echo.
echo   Agora: %DEPOIS%
if /i "%ANTES%"=="%DEPOIS%" goto semnovidade

echo.
echo   O que entrou:
git log --oneline %ANTES%..%DEPOIS%
echo.
git diff --name-only %ANTES% %DEPOIS% | findstr /i "requirements" >nul
if not errorlevel 1 echo   ATENCAO: as dependencias Python mudaram - veja o fim desta tela.
goto terminou

REM ===========================================================================
REM  Sem Git (instalado pelo zip). 0.75.0: primeiro tenta o caminho DELTA, que
REM  baixa so o manifest.json (56 KB) e so os arquivos que mudaram. Se falhar por
REM  qualquer motivo (rede, .venv ausente, arquivo estranho), cai no zip inteiro
REM  abaixo - que continua sendo o plano B, nao o unico plano.
REM ===========================================================================
:semgit
echo   Esta pasta nao e um repositorio Git (instalacao pelo zip).
echo.
if not exist ".venv\Scripts\python.exe" goto delta_indisponivel
echo   [delta] Vendo o que mudou (baixa so o manifesto, uns 56 KB)...
".venv\Scripts\python.exe" -m server.atualizacao --verificar
if errorlevel 3 goto ja_atualizado
if errorlevel 1 goto delta_falhou
echo.
echo   [delta] Baixando so os arquivos alterados...
".venv\Scripts\python.exe" -m server.atualizacao --preparar
if errorlevel 3 goto ja_atualizado
if errorlevel 1 goto delta_falhou
echo.
echo   [delta] Aplicando (com backup do que for substituido)...
".venv\Scripts\python.exe" -m server.atualizacao --aplicar --sim --reiniciar
if errorlevel 5 goto delta_reinicio_falhou
if errorlevel 1 goto delta_falhou
set JARVIS_REINICIOU=1
echo.
echo   [delta] Pronto, sem zip e sem copiar a pasta inteira.
goto copiou

:delta_indisponivel
echo   [delta] Sem .venv nesta pasta: vou pelo zip inteiro.
goto zip_inteiro

:ja_atualizado
set JARVIS_SEM_ATUALIZACAO=1
echo.
echo   Ja esta na ultima versao. Nada a baixar, nada a copiar.
goto checar_dist

:delta_reinicio_falhou
set JARVIS_REINICIO_FALHOU=1
echo.
echo   [delta] Os arquivos foram aplicados, mas a API nao iniciou. Nao vou repetir pelo zip.
goto copiou

:delta_falhou
echo.
echo   [delta] Nao deu. Vou pelo zip inteiro - e o mesmo resultado, so mais lento.
echo.

:zip_inteiro
echo   Vou baixar a versao atual do GitHub e copiar por cima.
echo.
echo   Ficam intocados: .env, storage, .venv e node_modules.
echo.
set JARVIS_DESTINO=%CD%
if exist "%~dp0atualizar-baixar.ps1" goto com_progresso
goto sem_progresso

REM ===========================================================================
REM  Com o auxiliar: porcentagem, MB, velocidade e tempo que falta
REM ===========================================================================
:com_progresso
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0atualizar-baixar.ps1" -Destino "%CD%"
if errorlevel 1 goto zipfalhou
goto copiou

REM ===========================================================================
REM  Sem o auxiliar (arquivo apagado): baixa pela barra do proprio PowerShell
REM ===========================================================================
:sem_progresso
echo   AVISO: atualizar-baixar.ps1 nao esta nesta pasta.
echo   A barra de progresso aqui e a do Windows, mais lenta.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $z=$env:TEMP+'\jarvis-novo.zip'; $d=$env:TEMP+'\jarvis-novo'; Write-Host '  baixando...' -NoNewline; Invoke-WebRequest -Uri 'https://codeload.github.com/vitor120956-max/Victor-Alexandre-/zip/refs/heads/arena/cb946edc-victor-alexandre' -OutFile $z; if(Test-Path $d){Remove-Item $d -Recurse -Force}; Expand-Archive -LiteralPath $z -DestinationPath $d -Force; $r=(Get-ChildItem -LiteralPath $d -Directory | Select-Object -First 1).FullName; Write-Host '  copiando...' -NoNewline; robocopy $r $env:JARVIS_DESTINO /E /XF .env /XD .venv storage node_modules .git /NFL /NDL /NJH /NJS; if($LASTEXITCODE -ge 8){exit 1}else{exit 0}"
if errorlevel 1 goto zipfalhou

:copiou
echo.
echo   Copia concluida.
goto checar_dist

:checar_dist
echo.
echo   Versao instalada nesta pasta agora:
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "from server import atualizacao; print('    ' + atualizacao.VERSAO)" 2>nul
) else (
  py -3 -c "from server import atualizacao; print('    ' + atualizacao.VERSAO)" 2>nul
)
if not exist "dist\index.html" goto checar_req
echo.
echo   Existe uma pasta dist\ de um build antigo. Desde a 0.79.1 a API
echo   escolhe a interface de maior versao carimbada, entao isso nao deve
echo   esconder mais a tela nova. Se quiser limpar: rmdir /s /q dist
goto checar_req

:checar_req
echo.
echo   Se esta for a primeira vez que voce atualiza depois de varias versoes,
echo   as dependencias Python podem ter mudado. Se a API reclamar de modulo,
echo   rode:
echo     .venv\Scripts\python -m pip install -r requirements.txt
goto terminou

:terminou
echo.
echo   A versao aparece em http://127.0.0.1:8000/api/health
echo.
echo   Se depois de subir a tela continuar velha ou faltar algum cartao,
echo   rode o conferir-versao.bat: ele diz qual versao esta no disco, qual a
echo   API responde e o que fazer. E nao e preciso reinstalar nada.
echo.
if defined JARVIS_SEM_ATUALIZACAO goto status_sem_atualizacao
if defined JARVIS_REINICIOU goto status_reiniciado
if defined JARVIS_REINICIO_FALHOU goto status_reinicio_falhou
echo   Arquivos copiados. Esta rota nao iniciou a API automaticamente.
echo   Rode iniciar-jarvis.bat para abrir a versao instalada.
goto status_final
:status_sem_atualizacao
echo   Nenhuma atualizacao foi necessaria; nao tentei reiniciar a API.
goto status_final
:status_reiniciado
echo   O comando para iniciar a API foi aberto com a versao atualizada.
goto status_final
:status_reinicio_falhou
echo   A atualizacao esta no disco, mas a API nao iniciou.
echo   Corrija a falha informada acima e rode iniciar-jarvis.bat.
:status_final
echo   Se a tela do navegador ficar velha, um F5 resolve.
echo.
echo   Se a API nao tiver voltado:
echo     1^) rode iniciar-jarvis.bat (ele sobe de novo)
echo     2^) se a interface ainda pedir token, rode ligar-celular.bat uma vez:
echo        ele liga o modo dono e o token deixa de ser pedido nesta maquina
echo     3^) rode:  iniciar-jarvis.bat   (cria o .venv e instala o que faltar)
echo        se o seu ja esta pronto, o mesmo atalho sobe: .venv\Scripts\python iniciar.py
echo        nao precisa de Node nem de npm install para usar o JARVIS.
echo     4^) abra http://127.0.0.1:8000/api/health e confira version e skills
echo.
echo   Se aparecer alguma variavel nova em .env.example, copie a linha
echo   para o seu .env - o arquivo de exemplo nunca sobrescreve o seu.
echo.
pause
exit /b 0

:semnovidade
echo.
echo   Ja estava na ultima versao. Nada a fazer.
echo.
pause
exit /b 0

:sujo
echo.
echo   Ha arquivo alterado nesta pasta - nao vou mexer em nada por cima.
echo.
git status --short
echo.
echo   Se as mudancas nao importam:
echo     git checkout -- .
echo   Se importam, copie esses arquivos para outro lugar e rode de novo.
echo.
pause
exit /b 1

:divergiu
echo.
echo   O historico local nao casa com o do GitHub (alguem commitou aqui).
echo   Nada foi perdido. Rode a mao para ver o que houve:
echo     git status
echo     git log --oneline -5
echo.
pause
exit /b 1

:sointernet
echo.
echo   Nao consegui falar com o GitHub. Confira a internet e tente de novo.
echo.
pause
exit /b 1

:zipfalhou
echo.
echo   O download ou a copia falhou. Se a mensagem citar TLS ou conexao,
echo   tente de novo; se persistir, baixe o zip no navegador:
echo     https://codeload.github.com/vitor120956-max/Victor-Alexandre-/zip/refs/heads/arena/cb946edc-victor-alexandre
echo   e descompacte por cima desta pasta, mantendo .env, storage e .venv.
echo.
pause
exit /b 1

:falhou
echo.
echo   Nao consegui trocar de ramo. Rode "git status" e veja o que aparece.
echo.
pause
exit /b 1
