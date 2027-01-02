# JARVIS Android 0.105.92 — ler a lista de resultados de verdade e tocar a primeira opção

## O que a usuária relatou (0.105.91, relatório 04:40 + prints 01:39/01:40)

1. “Pediu uma música, pausei, pedi outra e ele falou que não havia encontrado a aba de pesquisa.”
2. “Não era para ele falar isso”: **“Já enviei a pesquisa e reli a tela antes de responder. Ainda não consegui localizar os resultados pela Acessibilidade…”**
3. “E ele não apertou na primeira música que aparece automaticamente.”
4. “Então não deu para testar o novo fluxo” (o de recomendação não chegou a rodar porque a música não tocou).

## O que o relatório mostrou (e o código confirma)

- A busca **foi enviada**: `campos_encontrados_1` → `set_text_aceito` → `acao_submissao_aceita` → **`busca_envio_observado`** (teclado fechou). Ou seja, o campo de busca **foi encontrado** — o problema não é “aba de pesquisa”.
- Depois disso, **`resultados_visiveis_0` treze vezes** em ~7 s, numa tela que os seus prints mostram cheia de resultados (“Set dos Casados” com “179 mi de visualizações”, “SET DOS CASADOS (SPEED UP + GRAVE)” etc.).
- O coletor estrutural parava em **`MAX_NOS = 600`** nós e exigia que o **texto do título** passasse em `isVideoTitleCandidate` **no próprio card clicável**. Na lista do ReVanced isso falha: a varredura esgota antes dos cards e/ou o primeiro texto do card é um rótulo de ação (“Menu de ações”, recusado na 0.105.90). Resultado: 0 candidatos, nada é tocado.

## O que mudou na 0.105.92

### 1. Varredura da lista ampliada e com diagnóstico
- `MAX_NOS_RESULTADOS = 4000` e `MAX_PROFUNDIDADE_RESULTADOS = 60` só para a coleta de resultados (a busca continua em 600, que já bastava).
- `ancestralClicavelDoResultado(...)`: sobe do texto de metadados até o card clicável e valida o título ali; recusa continua valendo para “Menu de ações”.
- Contadores no journal: `estrutura_sem_resultados_metadados_N_sem_clicavel_N_clicavel_sem_titulo_N_nos_N` — agora o relatório diz **onde** a leitura parou.

### 2. Título é o mais longo, não o primeiro
- `coletarMelhorTitulo(...)` escolhe o texto válido **mais longo** do card (o título real), em vez do primeiro rótulo curto de interface. Isso também melhora o anúncio das opções ordinais.

### 3. Tocar a primeira opção, sem perguntar
- Pedido explícito de mídia (“coloca/toca &lt;nome&gt;”) passa a autorizar a escolha automática: `buscarEIniciarMusica(..., true)`.
- Lista reconhecida por estrutura também dispensa a pergunta: `shouldAskBeforeClick(n, escolhaExplicita || selecaoAutomaticaAutorizada || listaEstrutural)`.
- A lista viva continua valendo para “segunda opção”/“terceira opção”, e o sucesso confirmado continua **silencioso**.

### 4. Falha com frase curta
- Saiu o texto técnico “Já enviei a pesquisa e reli a tela…”. Agora: **“Não consegui abrir a música agora, senhor.”**; o detalhe fica no journal (`resultados_visiveis_0`, `estrutura_sem_resultados_*`, `opcao_solicitada_indisponivel_*`).

## Validação

- Web 717/717; `tsc` limpo; `build:embutido` ok (0.105.92 no `web-dist`).
- Contratos Android + `test_midia_silenciosa_e_retomada.py` (novo caso `test_lista_de_resultados_e_lida_na_tela_cheia_e_toca_a_primeira_opcao`) — 62 verdes.
- CI [53250052827](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/53250052827): `Build debug APK (Android 13+)` (JUnit) e `Instrumented media simulator` passaram em `6a76d05`.
- Release assinada [android-v0.105.92-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.92-auto-update), versionCode 105092, workflow [53250414515](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/53250414515). Full 51.571.699 bytes; BankSafe 51.571.019 bytes; `android-update.json` 244 bytes.

## Limite honesto

Ainda **não há confirmação física**. O relatório provou que a busca é enviada e que a leitura da lista retornava 0; a correção ataca os dois pontos verificáveis (limite de nós e exigência de título no card). Se voltar a falhar, o novo journal dirá se a árvore foi lida (`_nos_4000`) ou se os cards existiam sem título legível (`_clicavel_sem_titulo_N`).

## Reteste sugerido

1. Confirmar **0.105.92** no relatório (ligado).
2. Abrir o YouTube pelo JARVIS e dizer “coloca Mix 7 dos casados”.
3. Esperado: busca, toque no **primeiro** resultado e **silêncio** quando o áudio começar.
4. Se não tocar, o relatório mostrará `estrutura_sem_resultados_*` — com esses números eu sei se o problema é árvore, título ou clique.
5. Só depois testar o fluxo de recomendação (“qual música você me recomenda hoje?” → “sim”).
