# JARVIS Android 0.105.85 — abrir a faixa sem 10 ciclos de espera, sem confundir duração com título e com confirmação real de áudio em segundo plano

## O que os dois testes da 0.105.84 provaram

Relatório 1 (14:41–14:42, `colocar 300 no 7`):
- Busca digitada e enviada (`set_text_aceito` #232, `busca_envio_observado` #236), lista reconhecida por estrutura (#242 `lista_musicas_reconhecida_por_estrutura`), **clique aceito** (#316 `toque_aceito`).
- **Problema 1 (título errado):** `titulos_midia` registrou `1. 2 minutos e 49 segundos` — a duração falada do vídeo foi tratada como título da faixa.
- **Problema 2 (demora):** entre `busca_envio_observado` (14:41:38,9) e `toque_aceito` (14:41:45,9) passaram ~7 s. O código releu a lista **10 vezes** de 600 ms antes de clicar, quando a intenção era uma única releitura.
- **Problema 3 (falsa falha):** depois do clique, `player_fora_da_arvore_acessivel` → `selecao_nao_confirmada_sem_player` → `acao_midia | falhou`, mesmo com o vídeo abrindo. O player do ReVanced toca em segundo plano e não expõe `Pausar` na árvore do app nem na janela de sistema quando a aba de notificações está fechada.

Relatório 2 (14:43–14:45, `7 dos casados`):
- Duas opções reais na lista (`Set dos Casados - MC Kevin, Davi, Hariel, Don Juan, Kapela, Marks, G15, Ryan SP, Gaab (GR6 Explode)` e a versão `LEGENDA FUNK`), mas os títulos anunciados foram `11 minutos e 20 segundos` e `10 minutos e 44 segundos` — de novo a duração.
- `resultados_visiveis_1` (#241 com 1 card) → `toque_aceito` no primeiro teste; no segundo a lista tinha 2 opções e o fluxo parou no anúncio de escolha (relatório termina em `Estado atual: Falando`).
- Confirmado pela usuária: no teste do `300 no 7` **o vídeo abriu sozinho** (ponto positivo) e demorou um pouco.

## Mudanças nesta candidata (só o fluxo de abrir a faixa automaticamente)

1. **Uma releitura, não dez:** `selecionarResultadoDaBusca` só repete a espera do candidato único quando `tentativa == 0`. O clique deixa de esperar ~6 s extras; a janela real passa a ser ~1 s de releitura + verificação.
2. **Duração falada não é título:** `MediaResultChoice.isDurationLabel` agora reconhece `2:49`, `11 minutos e 20 segundos`, `1 hora e 5 minutos`, `4 minutes 12 seconds`. Como `isVideoTitleCandidate` já rejeita duração, o título do card passa a ser buscado na subárvore/ancestral (`MAX_NOS_TITULO = 120`, profundidade 10), em vez de aceitar a duração do card.
3. **Confirmação honesta de reprodução em segundo plano:** novo `audioDeMidiaAtivo()` (`AudioManager.isMusicActive()`), com estado capturado **antes** do clique (`midiaAtivaAntesDoClique`). O áudio só confirma reprodução se **começar depois deste toque** (`reproducao_confirmada_por_audio_em_segundo_plano`). Nada é inferido de `toque_aceito`.
4. **Abertura reconhecida sem inventar áudio:** se não houver `Pausar` nem áudio novo, mas a busca saiu da tela e a página do vídeo abriu (botões `Curtir`/`Compartilhar`/`Inscrever-se`/`Salvar`/`Comentários`), registra `pagina_video_aberta_sem_player_acessivel` e responde que a página abriu **sem afirmar que o áudio começou**.
5. Preservados: lista dinâmica por estrutura, ordinais sobre a lista viva, teclado/sugestões fora, rejeição de eco/sugestão/campo editável, sem coordenadas, sem reenvio de busca.

## Validação local

- `npm run test:web`: 712/712 (34 arquivos).
- `npm run build:embutido`: ok.
- Contratos Android: **44/44** (`python3` + `importlib`), incluindo `test_confirmacao_de_reproducao_em_segundo_plano_usa_audio_observavel_e_nao_toque`, `test_releitura_unica_antes_do_clique_evita_atraso_de_dez_ciclos` e `test_duracao_falada_nao_e_tratada_como_titulo_de_musica`.
- JUnit `MediaSearchQueryTest` atualizado com as strings reais dos relatórios (`2 minutos e 49 segundos`, `10 minutos e 44 segundos`, título real do Set dos Casados).
- CI [52773872029](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52773872029) falhou só no JUnit (`recognizesVideoListStructureRegardlessOfQueryText`): a regex nova não aceitava duração falada separada por espaço (`4 minutes 12 seconds`). Corrigido em `5f49409`; CI [52774592272](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52774592272) passou com `Build debug APK` e simulador instrumentado Android 14 no head `5f49409`.
- Release assinada [android-v0.105.85-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.85-auto-update), versionCode 105085, workflow [52775336217](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52775336217), com metadados, assinatura, continuidade de certificado e `android-latest` validados. Full 51.543.795 bytes; BankSafe 51.543.219 bytes.

## O que ainda não está provado

- Que o card do ReVanced exponha o título na subárvore do botão clicável. Se não expuser, o candidato é descartado — por isso a verificação por áudio/página do vídeo foi adicionada: ela confirma o resultado real mesmo sem o título perfeito.
- A causa raiz do ASR final vazio/erro 7 continua aberta (o parcial recuperável segue sendo o caminho que faz a busca ser digitada).
- Não declarar corrigido antes do reteste físico com **duas músicas** diferentes: o esperado é abrir em ~2 s, anunciar títulos reais e o JARVIS dizer que a reprodução começou (áudio em segundo plano) em vez de "não vi player".
