# Android 0.105.69 — atualizar a árvore antes de enviar a busca

## Diagnóstico do reteste 0.105.68

- Relatório local do aparelho: app `0.105.68-auto-update`, Android API 36, CAMCORDER obrigatório preservado, Acessibilidade habilitada/conectada. Serviço de escuta estava desligado quando o relatório foi gerado. PCM teve 132 intervalos, pico máximo 60,2%, nenhum intervalo zerado; rota física desconhecida e microfones ativos listados=0. Isso não permite identificar qual microfone físico forneceu os dados.
- T07: uma confirmação recuperada por parcial abriu `youtube-revanced` e solicitou sessão de Acessibilidade. T08–T10 tiveram finais vazios/no-match apesar de parciais. O diário não armazena a fala: não inferir a transcrição literal, nem que o wake word foi ou não pronunciado. Em T09, um parcial allowlisted chegou à rota de mídia.
- T09 encontrou campo único, `ACTION_FOCUS` foi recusado, `ACTION_SET_TEXT` foi aceito e uma ação IME de busca também retornou aceita. Ainda assim, a UI não apresentou transição observável de submissão, então a busca falhou corretamente e nenhum resultado foi selecionado. Na tentativa subsequente, T10, campo e botão semântico não foram identificados; a ação parou sem coordenadas. T11 terminou por `target_app_changed`.
- Não há evento que confirme faixa selecionada ou início de reprodução. O PCM não teve períodos zerados; portanto, o relatório não sustenta atribuir esta falha específica à ausência de sinal do microfone. A rota física permanece desconhecida.

## Mudança candidata

- Após `ACTION_SET_TEXT`, aguardar 300 ms para a UI processar a alteração, obter uma árvore de Acessibilidade nova e reidentificar um único botão semântico de busca. Só então tentar o botão da tela; se ausente/recusado, tentar tecla de busca/ir semântica do IME e por fim `ACTION_IME_ENTER` no único campo que ainda for identificável.
- O fallback continua sem gestos/coordenadas. O encerramento do teclado continua apenas condição observável para confirmar submissão, não confirmação de resultados, seleção ou playback. Se a árvore estiver ausente/ambígua ou não houver transição, o fluxo falha fechado e não seleciona nada.
- Código anterior amostrava a janela do teclado antes de `ACTION_FOCUS` e `ACTION_SET_TEXT`. O relatório não informa se o IME estava aberto nesse instante; portanto não é possível provar que isso causou o no-submit. A candidata amostra o estado inicial imediatamente antes da submissão, depois da atualização do campo, evitando confundir uma mudança durante o foco/preenchimento com o fechamento causado pelo envio.
- A etapa allowlisted de parcial não foi ampliada nesta correção: o relatório prova encaminhamento em T09, mas não transcrição exata. O filtro de resultado da 0.105.68 continua protegendo contra sugestões/histórico; esta alteração visa a submissão da busca, que foi a primeira etapa comprovadamente falha.
- CAMCORDER segue obrigatório, sem fallback para MIC/PC, áudio gravado ou ASR em nuvem. Escopo apenas Android.

## Testes e limites

- Regressão estática nova em `server/tests/test_android_contratos.py` garante a espera e releitura da árvore após preencher o campo, submissão com árvore atual, caminhos semânticos e ausência de gestos por coordenadas.
- `npm run test:web`: 665 testes em 33 arquivos passaram. `.venv/bin/python -m pytest server/tests/test_android_contratos.py server/tests/test_regras_do_projeto.py -q`: 38 passaram. `npm run build:embutido`: 1.753 módulos, 118 chunks/179 arquivos, 2,21 MB; maior JS 499.688 bytes. `git diff --check` passou; manifesto de atualização com 1.147 arquivos conferido.
- Java/JDK não está instalado no sandbox (`java: not found`), portanto o build Android/JUnit local não rodou. Build debug Android 13+ e JUnit passaram na CI do PR #52: [run 52378438428](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52378438428). PR [#52](https://github.com/vitor120956-max/Victor-Alexandre-/pull/52) foi mesclado em `b0d5e7bfcdab00a6fa46d33762b33cc8e6c43b35`.
- Release assinada [android-v0.105.69-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.69-auto-update) publicada pelo workflow [52378979618](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52378979618): versionCode 105069, Full 51.454.467 bytes, BankSafe 51.453.763 bytes. Identidade/versão e continuidade da assinatura passaram; manifesto do `android-latest` atualizado. A publicação confirma artefatos e assinatura, não teste no aparelho.
- Ainda não há reteste físico da 0.105.69. Não afirmar que busca foi submetida, resultado escolhido ou reprodução iniciada até obter eventos distintos no aparelho. O próximo diagnóstico deve separar busca enviada, resultado correto selecionado e playback iniciado.
