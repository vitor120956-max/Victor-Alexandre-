# JARVIS Android 0.105.66 — confirmar envio da pesquisa e aceitar variações de comando

## Problema observado no reteste 0.105.65

O usuário pediu busca por “300 no sete de J Vila”. A captura de tela mostra esse texto no campo do YouTube ReVanced e o teclado aberto com a tecla de pesquisa (lupa) visível. Isso confirma o texto preenchido, não o envio. O relatório local registra `ACTION_SET_TEXT` aceito e `busca_enviada`, mas esse evento antigo apenas refletia o retorno de uma ação Android, não uma transição observada da interface. Depois, zero resultados acessíveis foram encontrados e nenhuma opção foi selecionada.

O relatório também separa ASR e execução: T04/T06 terminaram com resultado final vazio/no-match, embora um parcial tenha sido encaminhado por rota allowlisted e chegado à Acessibilidade; T07/T08 receberam erro do reconhecedor 7; T09 encerrou por mudança do app e fim da conversa. PCM não-zero foi observado; rota física não informada; nenhum texto de fala, áudio, árvore/tela ou termo é preservado no diário. Não há prova de faixa selecionada nem reprodução.

## Alterações da candidata 0.105.66

- Busca por IME: tenta botão semântico único do app, depois botão semântico de busca/ir na janela do teclado; `ACTION_IME_ENTER` continua como fallback. Sem clique por coordenadas.
- Não confunde retorno “ação aceita” com busca submetida. Só marca envio observado quando uma ação foi aceita, o teclado IME estava visível e depois fechou; sem essa transição, informa que não confirmou e não prossegue para selecionar resultado.
- Parser cobre `colcar`/`colque`, “300 no set(e) de J Vila”, artista isolado, “outras músicas”, pedidos de vídeo e “só o artista” em português; não remove o termo pesquisável.
- Inclui testes unitários para as frases exemplificadas e contratos Python para a confirmação observável e o caminho sem coordenadas.
- Mantém CAMCORDER obrigatório; nada de gravação/transcrição/fonte alternativa. Sem correspondência acessível, não seleciona genericamente. Busca submetida, resultado selecionado e player observável permanecem evidências distintas.

## Validação e publicação

- Candidata 0.105.66; build embutido passou (1.753 módulos, 118 chunks, 179 arquivos/2,21 MB; maior JS 499.295 bytes); testes web: 665/33 arquivos.
- Python focado (`test_android_contratos.py` + `test_regras_do_projeto.py`): 37 passaram. Manifesto gerado e conferido em 1.143 arquivos; `git diff --check` limpo.
- Testes Android/JUnit e compilação Android dependem do CI (sandbox sem Java); reteste físico não ocorreu.
- **Não publicada e não testada fisicamente ainda.** Não tratar mudança local como solução confirmada. Após CI, integração e publicação assinada, atualizar pelo aviso normal do JARVIS; não usar ADB, pareamento ou APK debug.

## Reteste após publicação

Com ReVanced em foco, pedir cada caso se aplicável: “colocar 300 no sete de J Vila”, “colcar 300 no set de J Vila”, “música de J Vila”, “outras músicas do J Vila”, “vídeo do J Vila” ou “só o artista J Vila”. Conferir separadamente texto do campo, fechamento do teclado/envio, resultados, opção selecionada e controle Pausar do player. Se o teclado continuar aberto ou não houver resultado acessível, JARVIS deve parar sem clique. A fala “pula/troca” deve tentar a próxima opção da mesma busca, se acessível. Não declarar playback sem sinal observável do player; copiar o diagnóstico opt-in no app sem gravar ou transcrever áudio.
