# JARVIS Android 0.105.60 — resposta de presença e diagnóstico Google Cloud

## Mudanças

- A pergunta direta “JARVIS, você está funcionando?” agora recebe uma resposta curta de presença e não pode ser capturada pela skill de depuração sem fio.
- O diagnóstico do fluxo Google Cloud registra etapas localmente, mantém snapshot privado limitado a 24 KB/24 h e oferece relatório local separado do polling; senhas, MFA, tokens e cookies não são registrados.
- A interface acompanha progresso em texto. A narração por voz e o fluxo Google Cloud em aparelho real ainda precisam de validação supervisionada.
- `web-dist` foi recompilado na versão 0.105.60 para acompanhar o APK integrado.

## Validação

- Teste de regressão do roteamento e `server/tests/test_agente_local.py` passaram localmente; build web/embutido e demais testes focados aprovados.
- JUnit/build Android desta versão aguardam o CI antes de publicação assinada.
- Nenhum projeto Google Cloud ou OAuth foi criado/confirmado por esta atualização.
