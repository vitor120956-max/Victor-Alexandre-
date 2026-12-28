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
- Build/CI Android, integração e assinatura: pendentes no momento desta nota.
- Teste em telefone: não executado nesta candidata. A release assinada 0.105.63 continua sendo a última versão comprovadamente publicada.

## Reteste controlado após uma futura publicação real

Somente depois de CI e workflow de assinatura/publicação bem-sucedidos, instale a nova versão pelo atualizador normal do JARVIS e confirme a versão no relatório. Sem ADB, pareamento ou gravação. Ative o diagnóstico opt-in, abra uma conversa normal no YouTube ReVanced com Acessibilidade conectada, use um pedido curto e específico com título e artista e aguarde. Observe separadamente se a busca abriu, se o texto foi enviado, se resultados apareceram e se uma faixa começou; não confirme reprodução só porque a barra abriu. Se ficar ambíguo, não peça ao JARVIS para escolher uma faixa. Copie o relatório local pelo botão do app e compartilhe; apague-o depois se desejado. Informe a rota física do microfone apenas se o Android a mostrar. Desative a conversa ao final.
