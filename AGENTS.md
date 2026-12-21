# Memória de trabalho do repositório

Antes de alterar o JARVIS, leia [`docs/PALACIO_DE_MEMORIA.md`](docs/PALACIO_DE_MEMORIA.md). Ele registra decisões duráveis, regressões conhecidas e os limites de escopo; não use o histórico recente como substituto desse registro.

## Regras de trabalho

- Não afirme que microfone, reconhecimento ou transcrição funcionam sem teste confirmado em aparelho real.
- Para captura nativa, verifique o ciclo de vida completo: a sessão anterior precisa estar efetivamente encerrada antes de iniciar outra. Um atraso fixo não prova isso.
- Preserve a distinção entre captura ativa, aguardando retry, transcrição parcial/final e falha. A UI deve refletir eventos reais, não mascarar falhas com “Estou ouvindo”.
- Não altere envio de mensagem por voz, dupla confirmação ou edição de rascunho ao trabalhar na captura da tela inicial.
- Rode os testes web e o build embutido; confira `git diff --check`. Para mudanças, valide o APK Android Debug via GitHub Actions.
- Nunca inclua `.env`, tokens, credenciais ou segredo de instalação em commits, artefatos ou memória.
- Trabalhe somente na branch ativa da sessão.
