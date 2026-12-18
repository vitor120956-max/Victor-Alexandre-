# JARVIS Android 0.105.18

- Adiciona **verificação local heurística** de apps instalados: informa origem conhecida/desconhecida, permissões sensíveis declaradas e apps com acessibilidade ou administração do dispositivo ativos.
- O inventário não é enviado pela rede. Alertas são sinais para revisão, não detecção confirmada de malware/mineração.
- Permite pedir revisão por voz com `desinstalar [nome do app]`; mostra nome, pacote, instalador e permissões antes de aceitar `confirmar desinstalação de [nome]` por voz. O Android ainda mostra sua própria confirmação; o JARVIS não remove apps em silêncio.
- Android continua isolando dados privados entre apps; o módulo não acessa esses dados, não inspeciona processos em execução e não substitui Play Protect.
- Inclui a permissão `QUERY_ALL_PACKAGES` para inventário local e `REQUEST_DELETE_PACKAGES` para abrir o desinstalador oficial do Android.
- Incrementa `versionCode` para 14 e `versionName` para `0.105.18-auto-update`.
