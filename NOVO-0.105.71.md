# Android 0.105.71 — retentar última busca e não negar lista visual

## Relato do reteste físico da 0.105.70

- O usuário relata que a pesquisa exibiu uma lista de músicas; depois observou outro acionamento da pesquisa e uma lista do YouTube. O JARVIS respondeu que não havia lista. Ao falar “pesquisar novamente”, não recebeu resposta.
- O relatório opt-in da sessão não foi anexado. Portanto não inferir se houve um segundo toque para abrir/submeter busca, candidato inadequado, resultado visível fora da árvore de Acessibilidade, silêncio/no-match do ASR ou interrupção do serviço. Nenhuma seleção ou reprodução está confirmada.

## Correções candidatas

- Comandos explícitos “pesquisar novamente”, “buscar novamente”, “pesquisar de novo”, “repetir busca” e variantes: repetir a consulta anterior em memória, em vez de pesquisar a palavra “novamente”. Sem busca anterior, dar resposta explícita pedindo o nome.
- Se a árvore não expuser correspondências, explicar que JARVIS não conseguiu identificar a lista pela Acessibilidade — sem afirmar que a lista não existe. Não enviar outra busca nem clicar outro controle nessa falha.
- JUnit cobre roteamento e classificação das frases de repetição; teste web protege recuperação do parcial explícito “pesquisar novamente”; contrato Python protege a mensagem de falha observacional.

## Validação e pendências

- `npm run test:web`: 665 testes / 33 arquivos passaram.
- Python focado Android + regras: 39 passaram.
- `npm run build:embutido`: 1.753 módulos, 119 chunks/180 arquivos, 2,21 MB; maior JS 492.777 bytes; `git diff --check` passou.
- Build Android debug + `testFullDebugUnitTest` passaram na CI [52395186427](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52395186427). A 0.105.70 continua como versão publicada enquanto .71 não for assinada/publicada e retestada fisicamente.
- Para separar toque/submit, enumeração de resultados e resposta falada, solicitar o diário opt-in da mesma tentativa (eventos e timestamps apenas; não guarda ASR nem títulos): no chat do app Android, tocar **Iniciar diagnóstico**, reproduzir uma única tentativa, voltar e tocar **Copiar relatório**. O relatório inclui `busca_envio_observado`, `resultados_visiveis_N`, `toque_aceito`, `selecao_nao_confirmada`, `escolha_resultado_solicitada`, códigos de roteamento/ASR e término/reinício do serviço. Sem esses eventos, não atribuir a falha a uma camada específica.
- Ainda falta reteste físico da .71, confirmando sem mistura: busca submetida, pergunta ordinal audível, comando “coloque a primeira opção” roteado, opção indicada acionada sem nova confirmação e playback só se houver evidência observável.
