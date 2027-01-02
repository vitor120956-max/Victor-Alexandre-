@echo off
chcp 65001 >nul
cd /d "%~dp0"
title JARVIS - nao abrir com o Windows
echo.
echo   JARVIS - tirar da abertura automatica
echo   Versao deste arquivo: 0.105.100
echo.
pause
powershell -NoProfile -ExecutionPolicy Bypass -Command "$lnk=Join-Path ([Environment]::GetFolderPath('Startup')) 'JARVIS.lnk'; if(Test-Path $lnk){ Remove-Item $lnk -Force; Write-Host '   Atalho removido.' } else { Write-Host '   Nao havia atalho para remover.' }"
echo.
echo   Pronto. O JARVIS aberto agora continua aberto e se
echo   atualizando sozinho; ele so nao abre mais sozinho no login.
echo.
pause
