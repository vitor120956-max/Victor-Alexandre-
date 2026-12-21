# JARVIS Android 0.105.28

- Restaura explicitamente `MediaRecorder.AudioSource.CAMCORDER` para a captura de voz da tela inicial, conforme a orientação do usuário de que este é o trajeto que funciona no aparelho.
- Encaminha PCM em memória ao reconhecedor offline nativo do Android; não grava arquivos de áudio nem envia áudio à rede, e não troca para reconhecimento web/nuvem.
- Mantém a escuta/retry contínuos enquanto o usuário não desligar a captura; ausência de sinal ou silêncio não desliga a sessão. Um comando só é executado após transcrição final.
- A interface e o diagnóstico identificam a fonte pedida como CAMCORDER. A rota física reportada pelo Android pode não estar disponível; medidor de áudio não prova transcrição.
- Publicada como release estável `android-v0.105.28-auto-update` no run [50724208242](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50724208242), com assinatura e continuidade de certificado verificadas; `android-latest` foi atualizado. Build/testes automatizados passaram, mas isso não substitui o teste de reconhecimento no Galaxy A34. Não declarar a transcrição funcional até confirmação física.
