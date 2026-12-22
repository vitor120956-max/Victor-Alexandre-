# Candidata Android 0.105.41 — recuperar comando de mídia em parcial de silêncio/no-match

## Base no reteste físico com áudio

- O usuário confirmou que falou o comando. No vídeo `Screen_Recording_20261222_112348_JARVIS.mp4`, a UI mostra JARVIS 0.105.40 e YouTube em primeiro plano. A faixa extraída, transcrita localmente com Whisper base int8, sugere “abrir música” por volta de 16–28 s (há áudio misturado do próprio YouTube; não tratar a transcrição como literal nem como resultado do reconhecedor Android). Não aparece a fala/resposta correspondente no chat.
- A revisão encontrou uma hipótese direta no código de recuperação: o hook já classifica `recognizer-6` (silêncio) e `recognizer-7` (no-match) como recuperáveis, mas `parcialPodeExecutarComandoMidia()` só aceitava parcial após `capture-timeout` ou `recognizer-timeout`. Assim, um reconhecedor que entregasse o parcial “abrir música” e terminasse com um dos erros Android 6/7 descartaria esse comando. Isto não está confirmado como a causa do aparelho, mas corresponde ao caminho de perda que o vídeo sugere.

## Alteração delimitada

- Em 0.105.41, a recuperação de parcial de mídia também é permitida para erros recuperáveis de silêncio/no-match (`recognizer-6`, `recognizer-7`, `no-match`, `no-speech`), além dos dois timeouts existentes.
- O parcial ainda precisa coincidir com a allowlist explícita de comandos de mídia; “abrir música” está incluído. Frases genéricas, abertura de WhatsApp, erro terminal e `recognizer-8` (reconhecedor ocupado) continuam não sendo executados. O fluxo só está habilitado na conversa Android em fase de mídia.
- O feedback de estado agora indica recuperação após silêncio/no-match ou timeout. `MediaRecorder.AudioSource.CAMCORDER`, captura foreground, idioma offline, allowlist de app e confirmação de abertura não mudaram.
- É uma hipótese candidata a validar fisicamente, não prova de correção. O objetivo segue sendo reconhecer/encaminhar voz ao vivo enquanto YouTube/ReVanced está em primeiro plano.

## Teste físico da 0.105.41

Pelo atualizador estável do JARVIS, instalar 0.105.41 e repetir com YouTube/ReVanced já aberto por voz. Dizer uma vez “abrir música”; aguardar até aparecer a próxima mensagem/ação sem sair do YouTube. Anotar o que aparece no chat e se a tela muda. Em uma tentativa separada, testar “tocar música”. Só depois de registrar esses resultados, verificar a cortina de notificações e o retorno à tela inicial (o comportamento ao sair do app-alvo é um sinal distinto). Não usar o medidor como prova de transcrição; não trocar CAMCORDER por MIC.

## Validação local (concluída)

- `npm run test:web`: 661 testes em 31 arquivos.
- `.venv/bin/python -m pytest server/tests/test_android_contratos.py -q`: 19 testes.
- `npm run build:embutido`: 169 arquivos, 2,14 MB; maior chunk JS 494.856 bytes (<500.000).
- `npm audit --omit=dev`: zero vulnerabilidades; `git diff --check` passou.
- CI Android: build de APK debug passou em [run 51088141658](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51088141658), incluindo as variantes debug e release não assinadas.
- Publicação assinada: passou em [run 51088617716](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51088617716). As duas APKs foram validadas quanto ao pacote/versão e à continuidade do certificado antes da publicação: [versão completa](https://github.com/vitor120956-max/Victor-Alexandre-/releases/download/android-v0.105.41-auto-update/jarvis-android.apk) e [BankSafe](https://github.com/vitor120956-max/Victor-Alexandre-/releases/download/android-v0.105.41-auto-update/jarvis-android-banksafe.apk). Isso valida build e assinatura, não a instalação nem o reconhecimento de voz no aparelho.
- Instalação e reteste físico do dono: pendentes.

Histórico e evidências: [`docs/PALACIO_DE_MEMORIA.md`](docs/PALACIO_DE_MEMORIA.md), [`docs/REGISTRO_APKS.md`](docs/REGISTRO_APKS.md).
