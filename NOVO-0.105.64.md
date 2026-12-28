# Android 0.105.64 — diagnóstico da busca de mídia após o reteste 0.105.63

## Contexto e escopo

O diário físico da 0.105.63 mostra PCM, parciais ASR e final vazio/no-match em T05. Uma recuperação allowlisted de parcial avançou até `entrada_midia`; `comando_midia_recebido` e `intent_buscar_midia` confirmam chegada à Acessibilidade. A automação registrou `campos_encontrados_0` e falha da ação. O usuário relata que a barra de busca do YouTube ReVanced abriu e que o fluxo parou diante de opções de música. Isso confirma avanço até uma interface de busca, mas não demonstra que uma faixa foi selecionada nem que começou a tocar. O diário não mostra `busca_enviada`, contagem de resultados ou toque; a diferença entre observação e eventos permanece sem causa determinada.

## Inspeção do fluxo atual

`JarvisAccessibilityService.pesquisarMusica` só considera um campo se a árvore de Acessibilidade o expõe como visível, habilitado, editável, não sensível a senha e semanticamente associado à busca por hint, descrição ou ID de recurso. A abertura da busca usa botões visíveis com rótulo conhecido e único. Isso é deliberadamente fail-closed: não preenche um campo arbitrário nem toca em sugestões ou faixas ambíguas. Se a UI desenha uma barra sem expor o campo semanticamente, o caminho atual não tem base segura para enviar texto; o log antigo não discriminava “não existe editável” de “editável sem semântica reconhecível”.

## Alterações candidatas

- Mudar a fase local para `acao_midia` ao receber comando e ao começar pesquisa; não depender da antiga fase de confirmação para classificar busca/resultados.
- Registrar apenas contagens allowlisted de controles editáveis visíveis, botões de Busca/Search, resultados correspondentes e resultado de ações semânticas. Nenhum rótulo, valor digitado, título, transcrição, áudio ou conteúdo da tela entra no diário.
- Distinguir botão ausente/ambíguo/recusado, campo de busca semântico encontrado, busca enviada e contagem de resultados visíveis, mantendo proibição de toque cego ou de seleção automática quando não há correspondência única.
- Corrigir o resumo para não dizer “sem pedido à Acessibilidade” se existe evento de pedido, mesmo quando a fase antiga está marcada como `confirmacao`; explicar separadamente que parcial recuperado não é final ASR.
- Tornar cancelamento tardio da ponte/WebView inofensivo: não iniciar um foreground service já encerrado; não permitir que cleanup da WebView interrompa uma conversa que pertence ao serviço.
- Preservar CAMCORDER; nenhuma fonte de captura alternativa ou fallback de rede introduzido.

## Privacidade e status de validação

O diário segue opt-in local, com máximo de 300 eventos/24 h. Não grava nem transcreve áudio; não armazena tela, rótulos, títulos, valores nem mensagens. A instrumentação melhora a evidência da próxima tentativa, mas não garante que o ReVanced exponha um campo acessível e não constitui correção física confirmada.

- Testes locais: ver `docs/TESTES.md` e `server/tests/test_android_contratos.py` (contratos estáticos, não substituem build nativo).
- Android CI: [52338963020](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52338963020) passou build Android. PR [#42](https://github.com/vitor120956-max/Victor-Alexandre-/pull/42) mesclado em `a730416e8c70698a5ad79ecc1771642b2055d0ac`.
- Publicação assinada: workflow [52339503443](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52339503443) passou secrets, build assinado, identidade, certificado, release e atualização do canal estável. APKs publicados em [android-v0.105.64-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.64-auto-update), versionCode 105064: Full 51.443.583 bytes; BankSafe 51.443.023 bytes. O canal `android-latest` foi atualizado. Não baixei APK para calcular SHA local.
- Teste em telefone: ainda não executado na 0.105.64. A publicação confirma build/assinatura/canal, não correção funcional.

## Reteste controlado agora que a publicação está disponível

1. No JARVIS já instalado, aceite o aviso normal de atualização, confirme a instalação do Android e confira no relatório a versão 0.105.64. Não use ADB, pareamento, APK Debug nem instalação manual.
2. Ative o diagnóstico opt-in; inicie conversa com YouTube ReVanced em foco e Acessibilidade conectada; use uma busca curta e específica por título + artista.
3. Observe e anote separadamente: barra aberta; campo semanticamente acessível; busca enviada; resultados acessíveis/quantidade; faixa escolhida; estado de reprodução. A barra abrir não prova envio, e toque não prova playback. Se a seleção for ambígua, não peça ao JARVIS que escolha; selecione manualmente se quiser continuar.
4. Copie o relatório pelo botão do app e compartilhe-o; apague-o depois se desejar. Não grave nem transcreva áudio. Informe a rota física do microfone apenas se o Android a exibir. Desative a conversa ao final.
