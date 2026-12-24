# JARVIS Android 0.105.38 — Whisper local para transcrever MP4

## Objetivo

Substituir a dependência do `SpeechRecognizer` instalado no Android ao transcrever arquivos. O JARVIS usa o Whisper base int8 em ONNX/WASM no Web Worker do próprio app. O áudio do usuário fica no aparelho; somente o modelo de aproximadamente 76 MiB e o runtime versionado são obtidos pela internet na primeira execução. O modelo é verificado por SHA-256 e guardado no Cache Storage; o runtime do CDN é versionado e fica sujeito ao cache HTTP do WebView.

## O que mudou

- O seletor Android continua nativo. `MediaExtractor`/`MediaCodec` decodifica AAC/MP4 para PCM mono 16 kHz e manda o PCM à WebView em blocos locais de 256 KiB; a interface recompõe o stream e passa o buffer ao Whisper no Web Worker.
- Whisper base int8 é fixado em `tempest-whisper-base@1.0.0`; arquivos do modelo têm tamanhos e SHA-256 fixados em `src/lib/transcricaoWhisper.ts`. O runtime ONNX Web fica fixado em 1.31.1 via CDN; somente pesos/runtime são baixados, nunca o áudio.
- O modelo é adquirido/cacheado na primeira transcrição; novas transcrições podem rodar offline se os caches do WebView permanecerem. A interface informa o download da primeira vez.
- Os cabeçalhos COOP/COEP são ativados apenas para o WebView identificado pelo user-agent nativo (ou loopback do APK integrado), para permitir WASM multithread sem mudar a política dos usuários web normais.
- `web-dist` continua pequeno (2,14 MB; 169 arquivos); ONNX WASM não é empacotado no Git/APK. Isso evita adicionar ~70 MiB de arquivos duplicados ao bundle.

## Teste do MP4 fornecido (modelo local; não é teste físico do APK)

O vídeo `Screen_Recording_20261221_174010_YouTube ReVanced.mp4` foi convertido localmente para mono 16 kHz. O modelo Whisper base int8 executado em ONNX Runtime WASM reconheceu fala no áudio; em trechos de 20 s:

- 0–20 s: “Abrei o YouTube e Revança-te. Posso abrir o YouTube e Revança-te? Pode. Certo, senhor. YouTube e Revança-te aberto. Boa coisa. Toca a música.”
- 20–40 s: “e a música já diz botar música botar música colocar música”
- 40–46,464 s: “Acha que a gente vai fazer.”

A transcrição é automática e contém erros (“Revança-te”/“Abrei”); ainda assim, reconhece explicitamente “botar música” e “colocar música” na gravação. Execução local, áudio mantido no sandbox; tempo de inferência dos trechos ~14 s no CPU deste ambiente. Isto confirma que o modelo local consegue extrair texto relevante do MP4, não que o pipeline integrado do Android já foi executado.

## Validação e estado

- `npm run test:web`: 653 testes/31 arquivos.
- Contratos Android mais testes da interface embutida: 55 passaram.
- `npm run build:embutido`: 169 arquivos, 2,14 MB; maior JS 493.269 bytes, abaixo do teto de 500.000.
- `npm audit`: zero vulnerabilidades.
- **Pendente antes da publicação:** CI Android Debug/Release unsigned e workflow de APK assinada/canal estável.
- **Pendente mesmo após publicação:** validar no telefone o download/verificação dos pesos, carregamento do runtime CDN, MediaExtractor PCM → Worker → transcrição e resultado no chat. O sandbox não tem Android/adb/emulador.
- A voz ao vivo em segundo plano continua sendo uma falha separada; não foi alterada nem declarada corrigida. Preservar `MediaRecorder.AudioSource.CAMCORDER`.
