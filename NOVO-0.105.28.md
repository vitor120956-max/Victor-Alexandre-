# JARVIS Android 0.105.28

- Restaura explicitamente `MediaRecorder.AudioSource.CAMCORDER` para a captura de voz da tela inicial, conforme a orientação do usuário de que este é o trajeto que funciona no aparelho.
- Encaminha PCM em memória ao reconhecedor offline nativo do Android; não grava arquivos de áudio nem envia áudio à rede, e não troca para reconhecimento web/nuvem.
- Mantém a escuta/retry contínuos enquanto o usuário não desligar a captura; ausência de sinal ou silêncio não desliga a sessão. Um comando só é executado após transcrição final.
- A interface e o diagnóstico identificam a fonte pedida como CAMCORDER. A rota física reportada pelo Android pode não estar disponível; medidor de áudio não prova transcrição.
- Publicação autorizada pela solicitação permanente do usuário para lançar cada correção. O build/teste automatizado precisa passar; isso não substitui o teste de reconhecimento no Galaxy A34. Não declarar a voz funcional até confirmação física.
