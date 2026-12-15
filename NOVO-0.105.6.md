# 0.105.6 — fala nativa no app Android

A WebView do app Android não oferecia uma voz utilizável pelo navegador. Agora o wrapper expõe uma ponte **separada** de saída com `TextToSpeech` do Android: o botão **Testar a voz** e as respostas quando **Responder por voz** está ligado passam por ela. Se a página estiver em um Chrome/Edge comum, continua usando `speechSynthesis`.

A fala é dividida em trechos curtos, aguarda os callbacks nativos, aplica a velocidade configurada e identifica erro de mecanismo/idioma ou ausência de início. O manifesto Android consulta o serviço TTS instalado. Essa mudança não altera a entrada pelo microfone: `NativeVoiceBridge`, `CAMCORDER` e reconhecimento continuam separados, sem inferir reconhecimento das mensagens digitadas nas capturas.

O APK Android passa a `versionCode 5` / `versionName 0.105.7-auto-update`. A instalação de depuração é para teste, não para atualização por cima de um APK assinado.

**Validação local:** `npm run build:embutido` passou; a suíte Vitest completa passou com **551 testes**, e a suíte Pytest completa passou com **5.305 testes** (`8 skipped`). `scripts/gerar-manifesto.py --conferir` confere 868 arquivos na árvore preparada para o commit. O build manteve o aviso de bundle acima de 500 kB; Pytest mostrou apenas as depreciações conhecidas do `TestClient` com `httpx` e de `Image.getdata`.

**Build remoto:** o run [49472029050](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49472029050) passou em `assembleDebug` e `assembleRelease` e publicou o artefato `jarvis-android-debug-apk` (ID `16846533655`, válido por 30 dias). O APK não foi baixado para este ambiente e continua sendo uma compilação de depuração, não uma release assinada.

**Ainda pendente:** teste físico de **Testar a voz** seguido por uma resposta normal. A saída nativa ainda não foi ouvida em aparelho; antes do teste, o servidor/interface do PC também precisa estar na versão 0.105.6.
