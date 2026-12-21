# JARVIS Android 0.105.30

- Mantém `MediaRecorder.AudioSource.CAMCORDER`, PCM em memória e reconhecimento offline. Silêncio não encerra a escuta.
- Reconhece variações comuns para YouTube ReVanced: “abrir ReVanced”, “abrir revanched”, “já abrir ReVanced”, “já abriu”, “abri”, “abre” e “abra”, com ou sem “YouTube”, preservando a allowlist e a confirmação explícita antes de abrir.
- A escuta da tela inicial agora rearma após cada comando comum e resposta, espera o processamento/TTS e não disputa o microfone com a confirmação do ChatPanel. Ao voltar ao JARVIS, retoma a escuta; não rearma a captura enquanto a página está em segundo plano.
- Uma ordem diferente durante uma confirmação de abertura cancela/substitui o pedido anterior e é tratada como novo comando, em vez de ser rejeitada como resposta inválida. O prazo explícito para confirmar ou recusar passa de 10 para 30 segundos; silêncio mantém novas tentativas dentro desse prazo.
- A gravação `Screen_Recording_20261221_021610_JARVIS.mp4` mostra o pedido “Posso abrir o YouTube ReVanced?” e a expiração em 10 segundos, enquanto a captura ainda se preparava. O vídeo também mostra a ordem reconhecida em fragmentos, mas não valida as correções desta versão.
- Testes, build e publicação assinada serão registrados após confirmação dos workflows e do canal estável. Ainda falta reteste físico no Galaxy A34; não declarar a voz funcional sem o comando seguinte ser aceito e o app abrir apenas após “sim”.
