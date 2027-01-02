# JARVIS Android 0.105.93 — aceitar o card pela prova de metadados (o elo que faltava)

## Sua pergunta

“Ele falou que não conseguiu abrir a música, mas a gente já não havia consertado essa parte de abrir música?”

**Resposta:** consertamos partes diferentes em cada rodada, e cada relatório revelou o elo seguinte. Não é a mesma falha voltando:

| Elo | Antes | Provado por |
|---|---|---|
| Abrir a busca | falhava em telas sem campo | `busca_envio_observado` (0.105.91/0.105.92) — **corrigido** |
| Reconhecer o player | só a árvore do app | `player_em_segundo_plano_reconhecido` — **corrigido** |
| Varredura da lista | parava em 600 nós | relatório de 04:40: `resultados_visiveis_0` sem diagnóstico — **corrigido na 0.105.92** |
| Aceitar o card | título tinha de passar no filtro | relatório de 05:18: `metadados_3 … sem_clicavel_0 … clicavel_sem_titulo_3` — **corrigido agora** |

Sem os contadores que adicionei na 0.105.92, eu não teria como ver esse quarto elo: o relatório anterior só dizia “0 resultados”. Agora ele disse “3 cards encontrados, 3 clicáveis, 3 títulos recusados”.

## Causa exata (relatório 05:18, 0.105.92)

```
estrutura_sem_resultados_metadados_3_sem_clicavel_0_clicavel_sem_titulo_3_nos_49
```

- **3** nós com metadados de vídeo (“179 mi de visualizações · há 5 anos”) → a lista **foi** lida.
- **0** cards sem ancestral clicável → o clique era possível.
- **3** cards recusados porque `isVideoTitleCandidate` não aceitou o título encontrado (o título do ReVanced traz emoji, “|”, sufixos).
- Resultado: 0 candidatos → “Não consegui abrir a música agora, senhor.”

## O que mudou na 0.105.93

1. **O card com metadados de visualizações é aceito** — a linha “visualizações” já é a assinatura estrutural de vídeo (canal usa “inscritos”, sugestão usa “Editar sugestão”, ação usa “Menu de ações”). A ordem agora é:
   - título válido → aceita;
   - sem título válido, mas com texto legível que não é rótulo de ação → aceita (contado em `clicavel_sem_titulo`);
   - sem texto → aceita mesmo assim.
2. **Título de reserva** (`textoDeTituloDoCard`): o texto legível mais longo do card, descartando metadados, duração, sugestão e rótulos de navegação. É o que permite falar “Tocando ‘Set dos Casados - MC Kevin…’”.
3. Mantidos: toque automático na **primeira opção** para pedido explícito, silêncio no sucesso confirmado e fala curta em falha.

## Validação

- Web 717/717; `tsc` limpo; `build:embutido` ok (0.105.93 no `web-dist`).
- Contratos Android + `test_midia_silenciosa_e_retomada.py` (novo `test_card_com_metadados_de_video_e_aceito_mesmo_sem_titulo_no_filtro`) — 63 verdes.
- CI [53253644345](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/53253644345): `Build debug APK (Android 13+)` (JUnit) e `Instrumented media simulator` passaram em `4bb9e28`.
- Release assinada [android-v0.105.93-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.93-auto-update), versionCode 105093, workflow [53254026031](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/53254026031). Full 51.572.735 bytes; BankSafe 51.571.763 bytes; `android-update.json` 244 bytes.

## Limite honesto

O relatório de 05:18 foi o primeiro com contadores; ele provou que a lista é lida e que o problema era o filtro de título. A correção é uma inferência direta desse dado, mas **ainda não tem confirmação física**. Se o toque não abrir o vídeo, o próximo dado útil é `opcao_solicitada_indisponivel_*`, `resultados_visiveis_N` e a fala “Não consegui abrir a música agora”.

## Reteste

1. Confirmar **0.105.93** no relatório (ligado).
2. “Abrir YouTube ReVanced” → “sim pode” → “coloca 7 dos casados”.
3. Esperado: busca, **toque no primeiro card** e **silêncio** quando o áudio começar.
4. Só depois testar a recomendação (“qual música você me recomenda hoje?” → “sim”).
