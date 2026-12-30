# JARVIS Android 0.105.88 — perguntar o que ouvir, responder recomendação e abrir playlist por nome no aleatório

## O que a usuária pediu

1. Ao abrir o YouTube, o JARVIS perguntar **qual música ou vídeo** ela quer ouvir/ver.
2. Poder falar “**qual a melhor música de Marília Mendonça?**” ou “**qual música você me recomenda para hoje?**” e receber resposta de IA, não uma busca errada.
3. Poder dizer “**colocar/entrar na playlist 0.1 no modo aleatório**” ou o nome da playlist.

## O que entrou nesta versão

- **Pergunta de abertura mais útil:** “Qual música ou vídeo deseja ouvir agora? Também posso abrir uma playlist, se preferir. Se quiser uma sugestão, pergunte: qual música você me recomenda para hoje?”
- **Recomendação vai para a IA:** perguntas com `qual`, `que`, `você`, `me recomenda`, `queria saber` continuam indo ao chat e **não** são tratadas como nome de faixa (`recommendationQuestionsAreNotTreatedAsSongNames`).
- **Playlist por nome, com aleatório:** novo reconhecimento `isPlaylistRequest` / `playlistName` / `playlistShuffle` e fluxo `iniciarPlaylist` → encontra o item **pelo nome** na tela, abre `Biblioteca`/`Você` uma única vez se necessário, toca no item e então aciona `Aleatório`/`Shuffle` (quando pedido) ou `Reproduzir tudo` **por rótulo**, sem coordenadas. A confirmação usa `Pausar` ou áudio novo (`playlist_reproducao_confirmada_pelo_player|pelo_audio`); se nada confirmar, o JARVIS diz que abriu mas não confirmou.
- Nome e modo ficam registrados como `playlist_pedido_recebido`, `playlist_aberta_por_nome`, `playlist_reproducao_acionada`, `playlist_nao_encontrada`; qualquer exceção interna é convertida em resposta falada (`falha_interna_recuperada_playlist*`).

## Validação

- 712/712 testes web; `npm run build:embutido` ok; **50/50** contratos Android, incluindo `test_playlist_por_nome_e_modo_aleatorio_sem_coordenadas`.
- JUnit: `parsesPlaylistRequestsByNameAndShuffle`, `recommendationQuestionsAreNotTreatedAsSongNames`.
- CI [52788326171](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52788326171): build + JUnit + simulador Android 14.
- Release assinada [android-v0.105.88-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.88-auto-update), versionCode 105088, workflow [52789112326](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52789112326). Full 51.564.215 bytes; BankSafe 51.562.959 bytes.

## Limite honesto

A playlist é a parte **não comprovada fisicamente**: o fluxo supõe que o ReVanced exponha o nome da playlist como nó clicável e os botões `Aleatório`/`Reproduzir tudo` na página da playlist. Se o seu aparelho mostrar outra estrutura, o JARVIS admitirá “não encontrei a playlist …” em vez de tocar em algo aleatório.

## Reteste sugerido

1. Confirmar **0.105.88** no relatório (ligado!).
2. Abrir YouTube pelo JARVIS e ouvir a nova pergunta.
3. Perguntar “qual a melhor música de Marília Mendonça?” → deve responder como conversa.
4. “Tocar a playlist 0.1 no modo aleatório” → enviar o relatório com os eventos `playlist_*` e um print da tela de Biblioteca/playlists, para eu ajustar a busca do nome se precisar.
