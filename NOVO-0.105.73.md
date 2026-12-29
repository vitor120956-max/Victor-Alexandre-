# JARVIS Android 0.105.73 — reavaliar escolha ordinal após clique não confirmado

## O que o diagnóstico mostrou

No relatório da versão estável 0.105.72, o fluxo de recuperação de fala parcial está allowlisted e chegou à Acessibilidade: houve `comando_midia_recuperado_parcial`, validação de alvo e intenção de mídia. A busca foi submetida, a árvore encontrou um resultado acessível (“sete dos casados”) e `ACTION_CLICK` foi aceito. Isso não confirmou seleção nem reprodução: depois a tela ainda expunha busca/sugestões ou não mostrava o controle Pausar (`selecao_nao_confirmada`).

Na fala seguinte, “coloque a primeira opção”, o parcial explícito também foi recuperado e encaminhado. A ação terminou em falha antes de uma nova leitura/clique: como havia apenas um resultado, não existia uma pergunta ordinal pendente; o executor rejeitava qualquer ordinal sem esse estado pendente. Portanto, a recuperação allowlisted funcionou; a lacuna estava na reavaliação ordinal sem uma pergunta pendente e no curto período de confirmação da transição.

## Mudanças

- Uma escolha ordinal explícita sem pergunta pendente agora pode reavaliar a consulta ativa somente se ela tiver sido atualizada nos últimos 90 segundos. A Acessibilidade relê a árvore atual, ordena os resultados acessíveis que correspondem àquela consulta e valida o índice antes de clicar. Não envia nova pesquisa. Consulta ausente/antiga, árvore indisponível ou ordinal fora da lista falha sem toque; nunca troca por outro item.
- A escolha ordinal pendente mantém o fluxo anterior; mudança/rolagem da lista continua permitindo aplicar a escolha já dada aos resultados visíveis atuais da mesma consulta.
- “Próxima opção” consulta os resultados atuais diretamente, sem submeter outra busca.
- Após um clique aceito, o JARVIS agora aguarda por até cerca de 5 segundos, relendo a interface em intervalos curtos. Não repete o clique durante essa espera. Só confirma quando a busca/teclado/sugestões deixam de estar visíveis e há controle de Pausar; se falhar, diferencia “a busca continua visível” de “não encontrei confirmação acessível do player”.
- A recuperação parcial continua restrita aos comandos explícitos da allowlist; o evento parcial não é tratado como resultado final ASR. O sucesso da ação continua dependendo da validação da Acessibilidade, não da transcrição parcial nem do retorno de `ACTION_CLICK`.

## Validação e limites

- Local: `npm run test:web` passou 680 testes/34 arquivos; Python Android/inventário/regras passou 41; `npm run build:embutido` passou (1.756 módulos, 121 chunks, 182 arquivos/2,22 MB; maior JS 485.852 bytes); manifesto 1.161 arquivos e `git diff --check` passaram. O sandbox não tem Java/JDK.
- Android CI/JUnit/builds Full/BankSafe [52423408373](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52423408373) passou, incluindo o novo teste JUnit de validade da consulta. PR [#56](https://github.com/vitor120956-max/Victor-Alexandre-/pull/56) mesclada em `cb713f131bd79471433417140b84e5c47a7aa0f8`.
- Release estável assinada [android-v0.105.73-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.73-auto-update), versionCode `105073`, publicada pelo workflow [52423870434](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52423870434). Build, identidade/versão, continuidade do certificado e atualização do canal `android-latest` passaram. Full 51.517.727 bytes; BankSafe 51.516.983 bytes.
- A build e os contratos não simulam a árvore real do YouTube ReVanced nem provam reprodução no aparelho. Retestar pelo canal estável: buscar um título, falar “coloque a primeira opção” após clique não confirmado e observar se a tela sai da busca e mostra o player. Se não houver candidato identificável, nenhum resultado será tocado. Não distribuir nem instalar APK debug/“JARVIS (teste)”.
