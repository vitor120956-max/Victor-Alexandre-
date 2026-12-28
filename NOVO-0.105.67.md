# Android 0.105.67 — aceitar pedidos naturais e abrir busca por alvo semântico

## Evidência do reteste 0.105.66

O usuário observou que parecia precisar dizer “Jarvis, colocar música 300 no sete de J Vila” e quer comandos naturais como “tocar J Vila”, “tocar 300 no set” ou pedido de vídeo. O relatório `b89ce361`, app 0.105.66, não guarda transcrições; não é possível confirmar qual frase foi falada. Ele mostra que T17 terminou com final ASR vazio, um parcial foi encaminhado pela allowlist, chegou a `intent_buscar_midia` e então falhou antes de preencher a busca: `campos_encontrados_0`, `editaveis_visiveis_0`, zero botões com rótulo exato Buscar/Pesquisar/Search e `botao_busca_nao_encontrado`. Não houve resultado, seleção ou reprodução. T15/T16 também tiveram final vazio; T18 foi interrompida por `target_app_changed`/`chat_end`.

Isso localiza a falha observada depois do roteamento ao comando de mídia — na descoberta da busca acessível — e não prova que os exemplos de comando foram rejeitados. O código já tratava `tocar <consulta>` como comando, mas a allowlist parcial e o localizador de busca tinham cobertura estreita.

## Alterações candidatas

- Expandir allowlist de parciais recuperáveis para formas explícitas: `tocar/toca/toque`, `colocar/coloca/coloque`, variantes ASR `colcar/colque`, `assistir/ver vídeo`, `música de`, `vídeo de/do` e outras músicas. Incluídas construções `coloca pra tocar`/`colocar pra tocar` para pedidos de gêneros e nomes de sets, como “tocar mega funk”, “tocar o set dos casados” e “coloca pra tocar mega funk”. Mantém intenção explícita; um nome isolado não dispara busca em conversa comum.
- Final classifier de mídia reconhece essas formas sem exigir a palavra JARVIS, somente dentro da conversa YouTube já validada.
- Descoberta do botão de abrir/enviar busca aceita um conjunto controlado de rótulos e IDs de recurso semanticamente inequívocos. Continua exigindo alvo único, visível, clicável, habilitado e não editável; ambiguidade/ausência para sem ação. Nenhum toque por coordenadas.
- JUnit/TypeScript/Python regression tests para os exemplos e segurança; busca mantém como consulta exata “mega funk”/“set dos casados” depois de remover a forma de comando.
- CAMCORDER obrigatório e inalterado; sem captura de áudio, transcript, tela ou consulta no diário. Seleção e playback continuam sendo evidências separadas.

## Validação/publicação

- Candidata 0.105.67; build embutido e 665 testes web/33 arquivos passaram.
- Python focado (`test_android_contratos.py` + `test_regras_do_projeto.py`): 37 passaram. Manifesto 1.144 arquivos gerado/conferido; `git diff --check` passou. Build local indisponível sem Java; build debug e `testFullDebugUnitTest` passaram na CI do PR #49 (run 52361722663). O JUnit exigiu priorizar os prefixos compostos antes de `coloca/colocar`; ajuste aplicado e validado. Reteste físico e publicação ainda pendentes.
- Não publicada nem retestada fisicamente. A 0.105.66 segue como versão estável até CI, integração e publicação assinada.
