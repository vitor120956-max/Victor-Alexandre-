# JARVIS Android 0.105.62 — retries nativos serializados e diagnóstico fiel ao no-match

## Motivação observada no relatório físico da 0.105.61

- No teste pós-abertura do ReVanced, CAMCORDER entregou PCM (310 intervalos, nenhum zero) e o ASR chamou `onBeginningOfSpeech` e devolveu vários parciais (até 21 caracteres), mas terminou em `resultado_final_vazio`/`no-match` em tentativas repetidas. A transcrição ficou vazia na callback JS; não houve roteamento nem pedido à Acessibilidade. A Acessibilidade estava conectada. O Android não informou a rota física.
- O resumo automático declarou incorretamente que o texto chegou ao callback/conversa porque tratava qualquer evento `web_callback` como sucesso; também poderia tratar apenas nível/parcial recebido na ponte como entrega de resultado final. Um relatório anterior mostrou outra contradição: PCM medido junto de resumo “sem amostras”.
- O relatório prova que houve PCM e eventos parciais na cadeia e que não se observou resultado final encaminhado/roteamento nesta tentativa. O texto parcial não pode ser comparado ao comando porque o diário não armazena transcrições; não identifica por que o ASR terminou em `no-match`, nem qual rota física foi usada.

## Alterações

- CAMCORDER permanece obrigatório: mesma `AudioRecord` CAMCORDER, PCM mono 16 kHz em pipe local e ASR offline; nenhuma troca para MIC/outra fonte, áudio salvo ou fallback online.
- Na conversa contextual com app externo, o serviço foreground passa a ser o único controlador de captura/retry. O WebView conecta um listener ao serviço já iniciado, não envia `RECOGNITION_START` a cada tentativa. Em `no-match`/timeout recuperável, a ligação JS permanece anexada para receber a próxima tentativa autogerida pelo serviço, evitando retries concorrentes da UI e do foreground. O intervalo de 350 ms do serviço é retomada heurística, não confirmação de que o ASR liberou o recurso.
- Parciais continuam sem envio por padrão. A camada preserva o parcial só localmente, marca-o como não enviado e limpa a referência ao começar a próxima tentativa. Somente os caminhos estreitos já existentes — confirmação de abertura explícita ou comando de mídia que passe pela allowlist — podem recuperar um parcial; ações externas continuam sem execução cega.
- A análise do diário agora diferencia amostras PCM observadas de marcador de início ausente (inclusive quando o diário começa no meio da sessão); distingue `resultado_final_vazio`/`no-match`/`falha_sem_transcricao` de callbacks positivos; exige entrega do evento final para alegar entrega à WebView; não confunde pedido de ação com resultado concluído.

## Segurança e limites

- Sem texto de fala, áudio, tela ou conteúdo de app na trilha. Apenas códigos/contagens/etapas e metadados locais existentes; relatório continua opt-in, privado, limitado a 300 eventos/24 h e copiado pelo usuário.
- O defeito observável no relatório anterior está antes do roteamento: nenhum final foi entregue. Isso não revela a causa interna do reconhecedor. A versão 0.105.62 ainda precisa de teste físico; não declarar o `no-match` resolvido com base em CI/build/publicação.

## Validação local, CI e publicação

- `npm run test:web`: 665 testes em 33 arquivos passaram. `npm run build:embutido`: TypeScript e 1.753 módulos passaram; 118 chunks, 179 arquivos, 2,21 MB (maior JS 499.295 bytes).
- `.venv/bin/python -m pytest server/tests/test_android_contratos.py server/tests/test_regras_do_projeto.py -q` passou: 30 contratos Android e regra do histórico. `python scripts/gerar-manifesto.py --conferir`, `git diff --cached --check` e `git diff --check` passaram.
- Build Android CI [52329336193](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52329336193) passou `testFullDebugUnitTest` e variantes Full/BankSafe Debug + Release unsigned. Publicação assinada [52330027582](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52330027582) passou verificação de assinatura, identidade/versão, continuidade do certificado, publicação e atualização de `android-latest`.
- PR [#39](https://github.com/vitor120956-max/Victor-Alexandre-/pull/39) mesclado em `57647b6587fd4b3978022eb7618f63d80fb76d30`. Release [android-v0.105.62-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.62-auto-update), `versionCode=105062`; Full 51.420.583 bytes, BankSafe 51.420.311 bytes e `android-update.json` 244 bytes. APKs não baixados ao sandbox, portanto sem hashes locais.
## Reteste físico na 0.105.62 — resultado misto; voz contextual ainda falha

- Relatório fornecido pelo usuário (timestamp impresso: 2026-12-28 15:59 UTC): JARVIS 0.105.62, 59 intervalos PCM, nenhum em zero, pico máximo 43,1%; serviço terminou desligado; Acessibilidade habilitada/conectada; rota física não informada. ASR recebeu callbacks de início/fim de fala e parciais de até 22 caracteres, mas as tentativas registradas terminaram em `resultado_final_vazio`/`no-match`.
- Há duas fases que o resumo automático juntou: após falhas sem resultado final, surgiram callbacks `pedido_abertura_recuperado` e `confirmacao_recuperada_parcial`, seguidos por `abertura_app | aberto` para `youtube-revanced`, pedido/início da conversa contextual e sessão de Acessibilidade solicitada. Assim, houve recuperação de parcial por fluxo allowlisted e abertura do app; não concluir “nenhum roteamento/ação”. O diário omite o texto, portanto não prova semanticamente o que foi dito nem que o parcial recuperado era a frase pretendida.
- Após a abertura e início da conversa contextual, as novas tentativas voltaram a terminar em `no-match`; não consta resultado final de um comando pós-abertura nem evento de ação da Acessibilidade dentro do ReVanced. Logo, este relatório confirma que a falha de reconhecimento pós-abertura ainda ocorre, não que uma intenção pós-abertura foi classificada/roteada incorretamente. A ausência de etapa de Acessibilidade é compatível com não haver comando final encaminhado nessa fase.
- O diário registra `stop` duas vezes e `recognition_cancel`; o motivo/origem não fica demonstrado. A rota física e a causa interna do ASR seguem desconhecidas. Nenhuma gravação ou conexão remota foi feita.
- **Conclusão:** a 0.105.62 demonstrou a cadeia de recuperação/abertura do app neste teste, mas não corrigiu o `no-match` da conversa contextual. Não declarar reconhecimento contínuo ou execução pós-abertura resolvidos. Melhorar o resumo automático para relatar separadamente abertura recuperada e falha de ASR após abertura, sem atribuir ausência de ação à Acessibilidade.
