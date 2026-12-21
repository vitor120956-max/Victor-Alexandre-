# JARVIS Android 0.105.29

- Mantém `MediaRecorder.AudioSource.CAMCORDER`, PCM em memória e reconhecimento offline; não troca para MIC nem envia áudio à rede.
- A gravação de tela do usuário confirmou que o reconhecedor recebe atividade e mostra fragmentos como “Já abriu YouTube ReVanced”, mas não conclui o resultado final. Isso explicava a ordem não chegar ao fluxo de comando.
- Se uma tentativa termina com erro recuperável e o parcial corresponde a um app Android permitido, o JARVIS passa a usar esse texto somente para abrir o fluxo de confirmação. O aplicativo não é aberto até o usuário confirmar. Parciais de outras frases continuam sem execução e a escuta mantém o retry após silêncio.
- A normalização entende a variante de reconhecimento “já abriu” como “abrir” somente no início da frase; destinos continuam limitados à allowlist Android.
- Build/testes automatizados e publicação assinada serão registrados aqui após confirmação dos workflows, release versionada e canal estável. Isso não substitui o teste físico no Galaxy A34; ainda não declarar a transcrição funcional.
