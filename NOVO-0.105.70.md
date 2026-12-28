# Android 0.105.70 — perguntar qual resultado antes de clicar

## Reteste do APK 0.105.69

- Relatório local: app 0.105.69-auto-update, Android API 36. CAMCORDER abriu AudioRecord mono 16 kHz/ASR offline; 56 janelas PCM na sessão, pico máximo 71%, nenhuma zero. Android não informou rota física e listou zero microfones ativos; não inferir qual microfone físico forneceu áudio.
- T01/T02 no fluxo inicial terminaram em final ASR vazio/no-match, mas parciais allowlisted avançaram pelas etapas de confirmação e abriram YouTube ReVanced. T03 pós-abertura também terminou no-match; o conteúdo de todos os parciais/fala está omitido, então não afirmar qual frase foi reconhecida nem que o ASR teve resultado final.
- Em T03, um parcial chegou à intenção de mídia. A árvore inicialmente não tinha campo; foi encontrado um botão semântico único de abrir busca, depois apareceu um campo. `ACTION_SET_TEXT` foi aceito, IME_ENTER foi aceito e, desta vez, `busca_envio_observado` confirmou fechamento do teclado. A busca retornou quatro controles acessíveis (`resultados_visiveis_4`).
- Código da 0.105.69 escolheu automaticamente o índice zero mesmo com quatro correspondências; `ACTION_CLICK` retornou aceito, mas `selecao_nao_confirmada` ocorreu porque busca/sugestões continuavam ou o player não expôs Pausar. Portanto a busca foi submetida e a árvore encontrou quatro candidatos; nenhum evento confirma a faixa correta, seleção real ou reprodução. O clique API não é confirmação.
- T04 registra a falha de seleção e não faz novo submit da busca. T05 captura parcial/níveis, mas o serviço termina por `target_app_changed` e `chat_end`. Não há indicação de tentativa de playback confirmado.

## Mudança 0.105.70

- Se houver mais de um resultado acessível, JARVIS não clica em nenhum por conta própria. Fala quantos resultados encontrou e pergunta qual opção o usuário quer, sugerindo respostas ordinais naturais (“coloque a primeira opção”, segunda, terceira ou quarta). Não pede confirmação sim/não depois dessa escolha.
- A escolha ordinal é roteada como comando de mídia mesmo se o ASR terminar no-match, mas só é aceita enquanto existir uma lista pendente da conversa ReVanced atual. A lista expira em 90 segundos e fica apenas em memória; guardar apenas assinatura efêmera de rótulo/ID/posição para confirmar que os mesmos resultados e a mesma ordem continuam na tela. Nenhum título/texto de tela vai ao diário.
- Depois de uma escolha explícita, o JARVIS relê os resultados, compara a assinatura e clica somente no índice solicitado. Se a lista mudou, a escolha expirou ou índice não existe, falha sem clique. Não reabre a busca nem manda o usuário selecionar manualmente. O gate independente de IME/sugestões ausentes + controle Pausar continua exigido para confirmar reprodução; se não for observado, informa que não confirmou e não toca outro item automaticamente.
- Uma busca com exatamente um resultado acessível pode continuar com seleção automática daquele único candidato, sempre sujeita ao gate posterior. `pula/troca` após escolha confirmada continua representando pedido explícito de próximo resultado da mesma busca. CAMCORDER obrigatório e inalterado; sem fallback e PC fora do escopo.

## Validação e entrega

- Regressões: teste puro Android de múltiplos resultados/ordinais; contratos estáticos para pergunta antes de clique, snapshots temporários e roteamento de resposta; teste web de recuperação parcial apenas para frases ordinais explícitas, incluindo “coloque a primeira opção”.
- `npm run test:web`: 665 testes em 33 arquivos; Python focado Android + regras: 39 testes; build embutido: 1.753 módulos, 119 chunks/180 arquivos, 2,21 MB; maior JS 492.777 bytes; `git diff --check` passou.
- Build Android debug + `testFullDebugUnitTest` passaram na CI [52387914756](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52387914756), incluindo “coloque a primeira opção” e recuperação de fala parcial. O primeiro run da implementação base falhou por expectativa errada no teste: `requestedIndex` interpreta o ordinal nu, enquanto `isSelectionCommand` corretamente o rejeita sem instrução/contexto explícito. A asserção foi ajustada e os runs seguintes passaram.
- PR #54 aberta: https://github.com/vitor120956-max/Victor-Alexandre-/pull/54. Não há reteste físico de 0.105.70 ainda. Provar separadamente busca submetida, opção escolhida e reprodução iniciada.
