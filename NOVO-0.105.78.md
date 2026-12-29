# JARVIS Android 0.105.78 — encaminhar parcial allowlisted do pedido inicial

## Sintoma e comparação histórica

Após atualizar para 0.105.77, o usuário relatou que falou o pedido de abrir o YouTube ReVanced e viu indicação de que a fala foi reconhecida, mas o texto não chegou ao chat; o JARVIS não respondeu e o app não abriu. Não há relatório opt-in desta tentativa.

A comparação do código histórico achou a regressão: `b6a832a`/0.105.29 trouxe recuperação parcial estreita para pedido allowlisted de abertura; a 0.105.31 acrescentou recuperação da confirmação curta e teve relato positivo no Palácio. A preparação 0.105.76 (`388f0a3`) removeu esses callbacks e fez `resolverTranscricaoNativa` ignorar o parcial. A correção 0.105.77 restaurou os predicados, mas `concluir` ainda entregava a eles o resultado final-only, que ficava vazio quando existia somente parcial. Assim, a fala podia aparecer como provisória na UI e mesmo assim não alcançar o gate nem o chat.

## Correção candidata

- Manter resultado ASR final separado, sem transformar qualquer parcial em comando.
- Depois apenas de erro recuperável que não seja `recognizer-8`, expor o parcial como candidato temporário aos gates allowlisted já existentes.
- Só pedido de abertura explicitamente allowlisted chega ao chat/pergunta; confirmação curta continua exigindo pendência ativa. Texto genérico, erro fatal e BUSY não são enviados como comando.
- Não abrir app antes da confirmação falada; a abertura e qualquer ação posterior continuam sujeitas às validações Android existentes.

## Validação local

- Testes dirigidos de `vozAndroid`, `comandoAndroid` e `confirmacao`: 133 passaram. Suíte web completa: 684 testes/34 arquivos passaram.
- `npm run build:embutido`: TypeScript/Vite passaram, 121 chunks (maior JS 485.916 bytes), 182 arquivos/2,22 MB. Manifesto delta atualizado/conferido para 1.173 arquivos; `git diff --check` passou.
- Ainda validar CI Android, assinatura e continuidade do certificado. Build/simulador não provam microfone, ASR ou TTS físicos. Reteste final pelo canal estável permanece necessário; nenhum APK debug deve ser enviado.
