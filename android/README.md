# JARVIS Android (prévia de voz nativa)

Este projeto é o próprio JARVIS dentro de uma WebView — **não é um app auxiliar**. Ele abre a interface/API do servidor JARVIS indicado pelo dono e acrescenta uma ponte nativa de voz para o botão de microfone.

## O que a prévia faz

- solicita `AudioRecord` com `MediaRecorder.AudioSource.CAMCORDER`;
- transmite PCM mono, 16 kHz, em um pipe apenas em memória para `SpeechRecognizer.createOnDeviceSpeechRecognizer`;
- pede português do Brasil e resultados parciais;
- mostra no JARVIS a rota/microfones que o Android conseguir informar;
- não solicita permissão de câmera, não grava vídeo/arquivo de áudio e não envia áudio a um endpoint de rede;
- não recorre ao reconhecedor web/nuvem se o serviço local não estiver disponível.

O texto reconhecido volta à interface; no fluxo atual do JARVIS, o callback de voz já envia esse texto ao servidor configurado. O áudio fica local, mas o texto não: ele segue pela rede até o backend, e a resposta/IA pode depender da internet. Assim, esta prévia busca manter **o reconhecimento local/offline**, não promete que o assistente inteiro funcione sem rede.

## Limites que ainda precisam de teste no aparelho

`CAMCORDER` é o preset Android para captação de áudio de vídeo, não um ID universal chamado “microfone frontal”. O HAL/fabricante ainda escolhe o microfone físico. A interface exibe `getRoutedDevice()` e `getActiveMicrophones()` quando publicados pelo aparelho, mas isso não prova, por si só, que o serviço de reconhecimento consumiu o pipe injetado: o Android permite que um serviço ignore `EXTRA_AUDIO_SOURCE`. O resultado precisa ser validado no telefone.

A versão é deliberadamente **manual**: o dono toca no microfone com o JARVIS aberto e fala um comando. A orelha de ativação contínua fica bloqueada neste wrapper para não usar o reconhecedor web; tela bloqueada/segundo plano não fazem parte desta etapa.

O serviço local do Android precisa estar disponível e ter modelo `pt-BR` instalado. O app não baixa modelo nem troca para um serviço online. Se o aparelho/serviço não aceitar a entrada PCM injetada, a prévia informa erro — não afirma que o áudio foi ouvido.

## Baixar o APK sem instalar ferramentas no PC

A compilação pode rodar no GitHub Actions, sem instalar Android Studio, JDK ou SDK no seu computador. Abra o workflow **Build JARVIS Android APK**, entre na execução concluída com sucesso e baixe o artefato `jarvis-android-debug-apk`. Extraia o ZIP para obter `app-debug.apk`; o artefato expira após 30 dias. É um APK de depuração para teste, não uma versão assinada para distribuição.

O APK de depuração foi compilado remotamente. Uma primeira APK foi instalada e aberta no Galaxy A34 5G conectado ao servidor local do PC. Os vídeos de validação mostram transcrições parciais — como “Boa noite, Jarvis” — seguidas por erro do serviço local antes do resultado final. A interface foi ajustada para aproveitar esse texto e enviar a resposta do JARVIS por voz; essa correção ainda precisa ser retestada no aparelho. A instalação da APK mais recente com o ícone personalizado também ainda não foi confirmada. O dispositivo alvo precisa ser Android 13 (API 33) ou superior.

## Construir no PC (opcional)

Se preferir compilar localmente, os requisitos são Android Studio com JDK 17 e Android SDK 35. No PC:

```text
android\gradlew.bat assembleDebug
```

No Linux/macOS:

```sh
cd android && ./gradlew assembleDebug
```

Uma compilação local geraria o APK em `android/app/build/outputs/apk/debug/app-debug.apk`; o APK deste projeto não é incluído no repositório nem instalado automaticamente. O build foi feito remotamente no GitHub Actions, sem Android SDK no PC. O usuário instalou uma primeira APK manualmente; a APK mais recente com ícone personalizado ainda não foi confirmada instalada.

## Primeiro uso

1. Inicie o servidor JARVIS no PC e deixe o celular na mesma rede local. O servidor precisa escutar na interface da rede (não só em `127.0.0.1`), e o firewall do PC deve permitir a porta usada.
2. Abra o app e informe o endereço do PC, por exemplo `http://192.168.1.20:8000` — não use `localhost`, que no celular aponta para o próprio aparelho. Para HTTP, o app aceita somente endereços de rede local; HTTPS também é aceito.
3. Toque no microfone e conceda a permissão de áudio do Android.
4. Fale uma frase curta em português e confira a transcrição e o estado `CAMCORDER` na tela.

A permissão `CAMERA` não está declarada. O app só solicita `RECORD_AUDIO` quando o botão de voz é tocado.

## Verificar que a transcrição é local

Para validar o modo offline sem confundir reconhecimento com resposta da IA, mantenha o servidor do JARVIS acessível pela rede local e bloqueie a saída para a internet; fale uma frase curta. A captura e a transcrição devem funcionar no aparelho. O JARVIS pode enviar o texto ao backend local, mas uma skill/IA que dependa de serviço remoto pode falhar. Isso ainda não prova que o serviço de reconhecimento consumiu o pipe CAMCORDER. Não é necessário compartilhar gravação: o app não salva o áudio.
