# JARVIS Android 0.105.91 — busca depois de você pausar, com o player em segundo plano

## O que a usuária relatou (0.105.89/0.105.90, no próprioo YouTube ReVanced)

1. Pediu uma música; ela tocou. **A usuária pausou** (não foi o JARVIS).
2. Pediu outra música e o JARVIS respondeu que **não havia encontrado a aba de pesquisa**.
3. Correção dela: “o JARVIS ainda não está reconhecendo o player, pois o **player só aparece se eu sair do ReVanced** — ele pode tocar em segundo plano. Quem pausou fui eu.”

## Causa encontrada no código

- `pesquisarMusica(...)` só sabia procurar o **campo de busca já visível** ou um botão único de busca. Na tela do vídeo não existe nem um, nem outro, então ele desistia com “Não encontrei um campo de busca acessível”.
- A detecção de player olhava apenas a árvore do app alvo. Como o ReVanced toca em segundo plano, os controles (`Pausar`/`Reproduzir`) ficam na **janela de mídia do sistema**, fora dessa árvore — por isso “não reconhecia o player”.

## O que mudou

### 1. Reconhecer o player em segundo plano
- Novo `controleDeMidiaNaJanelaDeNotificacao()`: procura `Pausar`, `Pause`, `Reproduzir`, `Play`, `Retomar`, `Resume` na janela `TYPE_SYSTEM` (barra de mídia), tanto tocando quanto **pausado**.
- `telaDoPlayerVisivel()` agora considera, nesta ordem: controle na janela do sistema (journal `player_em_segundo_plano_reconhecido`), página de vídeo, e só então os rótulos dentro do app.

### 2. Sair do player para reabrir a busca
- `tentarSairDoPlayerParaBusca(voltas)`: quando não há campo nem botão de busca e o player existe, o JARVIS usa **ação global `GLOBAL_ACTION_BACK`** (nenhuma coordenada, nenhum gesto), espera 900 ms e refaz a busca na tela anterior — no máximo **2 vezes**.
- Só faz isso na conversa do YouTube (`appDaConversa` = `youtube`) e com sessão ativa.
- Nada é digitado quando o alvo está errado; se as duas voltas não resolverem, a fala honesta agora é: “Não encontrei a busca do YouTube nesta tela, nem depois de voltar do player. Abra a busca e repita o pedido; nada foi digitado.”
- Journals: `volta_do_player_para_busca_aceita|recusada|falhou`.

### 3. Silêncio e candidatos (mantidos da 0.105.90)
- Sucesso confirmado continua **silencioso**; “Menu de ações” e página de canal continuam recusados.

## Validação

- Web 717/717; `build:embutido` ok (0.105.91 no `web-dist`); contratos Android + `test_midia_silenciosa_e_retomada.py` verdes (inclui o novo caso `test_busca_funciona_depois_de_pausar_no_player`).
- CI [53248039894](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/53248039894): `Build debug APK (Android 13+)` (JUnit) e `Instrumented media simulator` passaram em `b431c33`.
- Release assinada [android-v0.105.91-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.91-auto-update), versionCode 105091, workflow [53248374963](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/53248374963). Full 51.570.247 bytes; BankSafe 51.569.287 bytes; `android-update.json` 244 bytes.

## Limite honesto

Não há medição física desta candidata. A hipótese implementada é: a tela do vídeo (pausada ou tocando) não expõe busca, e a barra de mídia do sistema é o único sinal acessível do player. Se o ReVanced mostrar outra estrutura, o journal dirá exatamente qual etapa falhou (`campos_encontrados_0`, `botoes_semanticos_busca_0`, `volta_do_player_para_busca_*`).

## Reteste sugerido

1. Conferir **0.105.91** no relatório (ligado).
2. Pedir uma música, deixar tocar, **pausar você mesma** e pedir outra música — deve buscar e tocar sem dizer que não achou a busca.
3. Repetir sem pausar (tocando em segundo plano) e pedir outra.
4. Se falhar, o relatório deve mostrar `player_em_segundo_plano_reconhecido` e `volta_do_player_para_busca_aceita` (ou o motivo da recusa).
