@echo off
chcp 65001 >nul
cd /d "%~dp0"
title JARVIS - iniciar com o Windows
echo.
echo   JARVIS - abrir sozinho quando o Windows ligar
echo   Versao deste arquivo: 0.105.101
echo.
echo   Isto cria um atalho JARVIS na pasta Inicializar do Windows:
echo   toda vez que voce entrar no Windows, o JARVIS abre sozinho
echo   (minimizado) e passa a se atualizar sozinho, sem voce
echo   apertar .bat nenhum. Pc desligado nao abre nada: isto
echo   vale para quando o Windows entra (PC ligado ou acordado).
echo.
echo   Para desfazer: rode automatico-windows-desligar.bat
echo.
pause
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ws=New-Object -ComObject WScript.Shell; $pasta=[Environment]::GetFolderPath('Startup'); $lnk=Join-Path $pasta 'JARVIS.lnk'; $s=$ws.CreateShortcut($lnk); $s.TargetPath=Join-Path $PWD 'iniciar-jarvis.bat'; $s.WorkingDirectory=$PWD; $s.WindowStyle=7; $s.Description='JARVIS - abre sozinho e se atualiza sozinho'; $s.Save(); Write-Host ('   Atalho criado: '+$lnk)"
if errorlevel 1 goto falhou
echo.
echo   Pronto. Na proxima entrada no Windows o JARVIS abre sozinho.
echo   Se ele ja estiver aberto agora, nada muda.
goto fim
:falhou
echo.
echo   Nao consegui criar o atalho. Copie a mensagem acima e mande.
:fim
echo.
pause
