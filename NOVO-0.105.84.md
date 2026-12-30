# JARVIS Android 0.105.84 — player na aba de notificações e leitura mais leve/segura

## Evidência física da 0.105.83

A usuária testou duas músicas diferentes:

1. **Primeiro teste (correção da usuária):** **ela quem tocou manualmente** em *Zé Neto e Cristiano – Cadeira Cativa (Vocês e Deus)* só para mostrar onde o player fica; o JARVIS **não** abriu a faixa automaticamente. O print da aba de notificações (11:09) mostra a faixa em reprodução (`00:02 / 02:44`) ao sair do app, pois o ReVanced toca em segundo plano. O JARVIS falou que não viu player/mídia e que não ia pesquisar de novo: `controlePausarVisivel()` só lia a árvore do ReVanced em primeiro plano, onde `Pausar` não aparece — o controle fica no mini-player da notificação.
2. **Segundo teste (JARVIS fechou):** ao tentar de novo, apareceu o diálogo do Android “Limpar cache para JARVIS? JARVIS fechou porque este app tem um bug…”, e o vídeo não abriu. **Causa não confirmada sem logcat/relatório**; hipótese: a varredura estrutural nova fazia muitas leituras de nós na thread principal e podia travar/estourar exceção quando a árvore mudava.

## Mudanças nesta candidata

- **Player também na aba de notificações:** `controlePausarVisivel` passa a procurar `Pausar/Pause` primeiro na árvore do app-alvo e, se não encontrar, na janela `TYPE_SYSTEM` (janela de sistema, onde pode aparecer o mini-player da notificação), somente leitura, sem toque por coordenadas e sem expandir a aba automaticamente. Se a aba não estiver aberta, continua sem declarar reprodução; registra `player_fora_da_arvore_acessivel` para separar “saiu da busca” de “player não visto”.
- **Varredura estrutural mais leve e à prova de árvore mutável:** `MAX_NOS_TITULO = 60` e profundidade máxima 8 na busca de título dentro do card (antes até 600 nós por consulta); `tituloDoResultado` devolve direto o rótulo do próprio nó quando já é título válido; a subida ao ancestral clicável consulta sugestões antes de ler a subárvore; `try/catch` em `coletarResultadosEstruturais`, `tituloDoResultado` e `encontrarTituloEmSubarvore` impede que um nó invalidado derrube o serviço de Acessibilidade.
- **Preservados:** reconhecimento estrutural da lista de músicas (opção 1/2 por título+metadados, sem casar com o termo digitado), guardas de entrada da busca/eco da consulta, ordinais contra a lista viva, sem reenvio de busca e sem coordenadas.
- **Teste:** novo contrato `test_confirmacao_de_player_inclui_aba_de_notificacoes_e_limita_varredura`.

## Validação, publicação e limite

- **Passou localmente:** 712/712 testes web, `npm run build:embutido`, 41 contratos Android, `git diff --check`, manifesto.
- **CI [52769329795](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52769329795):** passou `testFullDebugUnitTest` + builds debug/unsigned release e simulador instrumentado Android 14. Um run anterior [52768365277](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52768365277) apontou erro de compilação (`TYPE_NOTIFICATION_SHADE` não existe em `AccessibilityWindowInfo`), corrigido para `TYPE_SYSTEM` no commit `122d7b1`.
- **Publicação estável assinada:** [android-v0.105.84-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.84-auto-update), versionCode 105084, workflow [52770079850](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52770079850); metadados, assinatura e continuidade de certificado validados, `android-latest` atualizado. Full 51.525.471 bytes; BankSafe 51.524.667 bytes.
- **Importante:** **não limpar o cache do JARVIS** — isso apaga o diagnóstico local e o histórico da sessão. Se o fechamento repetir, enviar o relatório opt-in e o trecho de `logcat` do Android do instante do fechamento; sem isso a causa do crash permanece aberta. Só considerar corrigido após a usuária confirmar, na versão identificada, música abrindo, opção reconhecida e player confirmado (com a aba de notificações aberta se o `Pausar` só aparecer ali).
