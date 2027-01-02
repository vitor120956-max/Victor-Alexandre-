# JARVIS Android 0.105.94 — álbum/playlist/trilha é contêiner: tocar a primeira faixa

## O que os prints de 02:43 mostraram

1. “menos é mais” caiu na **página do canal** (Grupo Menos É Mais, 5,83 mi de inscritos). O primeiro card dali é a playlist **“TRILHA - Parte 1 (Ao Vivo)”** — “Playlist · Atualizado há 4 dias”.
2. O JARVIS abriu a trilha e **parou nela**: “Álbum · 9 vídeos · 67.380 visualizações”, “Reproduzir tudo”, e as faixas abaixo (“Cadê a Localização” 2:58, “Brinda Aê” 2:53, “Gilete no Box” 3:13…).

O erro não foi abrir a trilha. Foi **parar nela**: a tela já tinha as faixas com os mesmos metadados de visualizações que o fluxo sabe ler.

## Decisão sua (02:47)

- Ao abrir álbum/playlist/trilha → **tocar a primeira faixa da lista**, sempre.
- Se a trilha não der faixa acionável → **sair dela, rolar para baixo e tocar a primeira opção abaixo do álbum/playlist/trilha**.

## O que mudou

1. **Detecção de contêiner** (`paginaDeConteinerVisivel`): botão “Reproduzir tudo”/“Play all” **ou** linha “Álbum/Playlist/Trilha + N vídeos/faixas”. Card de vídeo e card de canal não disparam.
2. **Descida para a primeira faixa** (`tocarPrimeiraOpcaoDeLista`): relê a lista pela estrutura, ordena por posição na tela e clica na primeira. O cabeçalho do álbum (“Álbum · 9 vídeos · 67.380 visualizações”) é descartado — ele também tem “visualizações” e seria o primeiro candidato.
3. **Saída com rolagem** (`sairDoConteinerETocarOpcaoAbaixo` → `procurarOpcaoAbaixoDoConteiner`): BACK, relê, ignora o próprio contêiner, toca a primeira opção abaixo; se nada aparecer, rola **uma vez** com `ACTION_SCROLL_FORWARD` (ação de acessibilidade, sem gesto por coordenada) e tenta de novo.
4. **“Reproduzir tudo” não é mais acionado automaticamente** — é rótulo de ação e você escolheu a primeira faixa. O método ficou só como utilidade e o contrato antigo foi atualizado.
5. **Profundidade máxima de 2 descidas** por busca: resultado → trilha → faixa. Nunca vira navegação sem fim.
6. Falha só depois de esgotar: “Não consegui abrir a música agora, senhor.”

## Validação

- Novo JUnit `recognizesAlbumPlaylistAndTrilhaAsContainerLines` (“Álbum · 9 vídeos · 67.380 visualizações” = contêiner; “Playlist · Atualizado há 4 dias” e faixa comum = não).
- Novo contrato Python `test_album_playlist_ou_trilha_aberta_toca_a_primeira_faixa_da_lista` (descida, saída, rolagem por acessibilidade, sem “Reproduzir tudo” automático).
- 65 contratos Android verdes; build embutido 0.105.94; web 717/717; `tsc` limpo.
- CI [53256615130](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/53256615130): `Build debug APK (Android 13+)` (JUnit) e `Instrumented media simulator` passaram em `082dd3f`.
- Release assinada [android-v0.105.94-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.94-auto-update), versionCode 105094, workflow [53256976433](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/53256976433). Full 51.574.131 bytes; BankSafe 51.573.287 bytes; `android-update.json` 244 bytes.

## Limite honesto

Os prints provam a tela e o ponto de parada, não o toque na faixa. Se ainda não tocar, o próximo dado útil é `conteiner_de_midia_aberto_nivel_N`, `conteiner_primeira_faixa_aceita/recusada`, `conteiner_saida_aceita` e `conteiner_opcao_abaixo_aceita`.

## Reteste

1. “Abrir YouTube ReVanced” → “sim pode” → “coloca menos é mais”.
2. Esperado: abre a playlist → toca **Cadê a Localização** (primeira faixa) → **silêncio** quando o áudio começar.
3. Se abrir a trilha e não tocar: o JARVIS sai, rola e toca o vídeo abaixo dela.
