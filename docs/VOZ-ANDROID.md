# Voz Android: fonte CAMCORDER e reconhecimento local

## Achado da pesquisa

O Android define `MediaRecorder.AudioSource.CAMCORDER` como fonte de microfone ajustada para gravação de vídeo e com a mesma orientação da câmera, quando disponível. O campo é uma **fonte/preset de áudio**, não um nome portátil para um microfone físico. A câmera do fabricante ainda pode escolher um ou mais sensores pela política do HAL. O MP4 guarda a faixa codificada, não o ID do microfone nem o preset que foi pedido; por isso não dá para reconstruir a rota exata da câmera frontal só a partir do arquivo.

Para a versão web, `facingMode: "user"` seleciona a câmera de vídeo; a API padrão não oferece um parâmetro para definir `AudioSource.CAMCORDER`. O JARVIS web atual usa `SpeechRecognition`, que não aceita um `MediaStream` próprio.

## Implementação nesta prévia

O wrapper Android do próprio JARVIS abre `AudioRecord` com `CAMCORDER`, consulta a rota e os microfones ativos que o fabricante publica e envia PCM por um pipe em memória a `SpeechRecognizer.createOnDeviceSpeechRecognizer`. Assim se tenta combinar a fonte ajustada para vídeo com o serviço local do Android, sem abrir a câmera e sem criar arquivo de áudio. A UI de fala manual usa essa ponte quando está dentro do wrapper. No navegador comum, o comportamento existente permanece.

O wrapper não chama `createSpeechRecognizer` (serviço genérico), não baixa modelo, não ativa o microfone do navegador e não faz fallback para a nuvem. Se o serviço local ou o modelo `pt-BR` não estiver pronto, mostra uma falha em vez de mudar de rota. A escuta contínua por palavra de ativação está desabilitada dentro do wrapper nesta primeira etapa; ela continua disponível no navegador comum conforme o comportamento anterior.

Os vídeos de validação no Galaxy A34 mostraram o serviço exibindo uma transcrição parcial (por exemplo, “Boa noite, Jarvis”) e depois encerrando com erro antes do resultado final. A interface agora aproveita a última transcrição parcial nesse caso, envia a frase uma vez e não a descarta só porque o serviço falhou ao finalizar. O botão manual de voz também marca a entrada como falada para que a resposta do JARVIS seja lida em voz alta; mensagens digitadas continuam seguindo a preferência “Responder por voz”.

## O que os dados do aparelho devem confirmar

A prévia informa separadamente:

- a fonte pedida (`CAMCORDER`);
- o dispositivo de entrada roteado, quando exposto;
- a lista de microfones ativos, quando exposta;
- o nível de pico PCM observado;
- o resultado (ou erro) do reconhecedor on-device.

Esses itens não equivalem a uma prova de inteligibilidade. Além disso, o serviço Android pode ignorar `RecognizerIntent.EXTRA_AUDIO_SOURCE`; nesse caso ele pode abrir seu próprio microfone. Uma transcrição obtida não basta para dizer que o preset `CAMCORDER` foi consumido: será preciso comparar o áudio/resultado no aparelho, conferir o relatório de rota e confirmar em um teste com o serviço local disponível.

## Privacidade, escopo e bloqueios

- Não solicita `CAMERA`, não captura imagem, não salva gravação e não transfere PCM pela rede.
- A permissão de microfone é solicitada somente após o toque no botão do JARVIS.
- O texto transcrito retorna à interface e o callback de voz atual o envia ao servidor JARVIS configurado. O áudio não sai do aparelho; o texto sim, e respostas/skills podem depender da internet.
- O APK de depuração foi compilado pelo GitHub Actions. Uma primeira APK foi instalada no Galaxy A34 e o usuário confirmou a conexão à interface do PC. Os vídeos mostram transcrições parciais seguidas por erro do serviço Android; a correção web que preserva o parcial e solicita resposta falada ainda não foi retestada no telefone. A instalação da APK mais recente com ícone personalizado não foi confirmada, e os vídeos não provam que o serviço consumiu fisicamente a rota `CAMCORDER`.
