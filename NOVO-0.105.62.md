# JARVIS Android 0.105.62 — retries nativos serializados e diagnóstico fiel ao no-match

## Motivação observada no relatório físico da 0.105.61

- No teste pós-abertura do ReVanced, CAMCORDER entregou PCM (310 intervalos, nenhum zero) e o ASR chamou `onBeginningOfSpeech` e devolveu vários parciais (até 21 caracteres), mas terminou em `resultado_final_vazio`/`no-match` em tentativas repetidas. A transcrição ficou vazia na callback JS; não houve roteamento nem pedido à Acessibilidade. A Acessibilidade estava conectada. O Android não informou a rota física.
- O resumo automático declarou incorretamente que o texto chegou ao callback/conversa porque tratava qualquer evento `web_callback` como sucesso; também poderia tratar apenas nível/parcial recebido na ponte como entrega de resultado final. Um relatório anterior mostrou outra contradição: PCM medido junto de resumo “sem amostras”.

## Alterações

- CAMCORDER permanece obrigatório: mesma `AudioRecord` CAMCORDER, PCM mono 16 kHz em pipe local e ASR offline; nenhuma troca para MIC/outra fonte, áudio salvo ou fallback online.
- Na conversa contextual com app externo, o serviço foreground passa a ser o único controlador de captura/retry. O WebView conecta um listener ao serviço já iniciado, não envia `RECOGNITION_START` a cada tentativa. Em `no-match`/timeout recuperável, a ligação JS permanece anexada para receber a próxima tentativa autogerida pelo serviço, evitando retries concorrentes da UI e do foreground.
- Parciais continuam sem envio por padrão. A camada preserva o parcial só localmente, marca-o como não enviado e limpa a referência ao começar a próxima tentativa. Somente os caminhos estreitos já existentes — confirmação de abertura explícita ou comando de mídia que passe pela allowlist — podem recuperar um parcial; ações externas continuam sem execução cega.
- A análise do diário agora diferencia amostras PCM observadas de marcador de início ausente; distingue `resultado_final_vazio`/`no-match`/`falha_sem_transcricao` de callbacks positivos; exige entrega do evento final para alegar entrega à WebView; não confunde pedido de ação com resultado concluído.

## Segurança e limites

- Sem texto de fala, áudio, tela ou conteúdo de app na trilha. Apenas códigos/contagens/etapas e metadados locais existentes; relatório continua opt-in, privado, limitado a 300 eventos/24 h e copiado pelo usuário.
- O relatório físico prova a falha na finalização/entrega do ASR nesta tentativa, não a causa interna do modelo offline. A rota de microfone específica não pôde ser identificada pelo Android. Teste físico após esta candidata ainda será necessário; não declarar correção funcional só por CI.

## Validação e publicação

- Testes web e contratos Android foram executados localmente; resultado final a atualizar após o build.
- JUnit/compilação Android e publicação assinada aguardam CI. Esta nota será completada com PR, runs, tag, assets e limites físicos após a publicação.
