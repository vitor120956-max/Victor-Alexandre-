# Candidata Android 0.105.41 — recuperar comando de mídia em parcial de silêncio/no-match

## Base no reteste físico com áudio

- O usuário confirmou que falou o comando. No vídeo `Screen_Recording_20261222_112348_JARVIS.mp4`, a UI mostra JARVIS 0.105.40 e YouTube em primeiro plano. A faixa extraída, transcrita localmente com Whisper base int8, sugere “abrir música” por volta de 16–28 s (há áudio misturado do próprio YouTube; não tratar a transcrição como literal nem como resultado do reconhecedor Android). Não aparece a fala/resposta correspondente no chat.
- A revisão encontrou uma hipótese direta no código de recuperação: o hook já classifica `recognizer-6` (silêncio) e `recognizer-7` (no-match) como recuperáveis, mas `parcialPodeExecutarComandoMidia()` só aceitava parcial após `capture-timeout` ou `recognizer-timeout`. Assim, um reconhecedor que entregasse o parcial “abrir música” e terminasse com um dos erros Android 6/7 descartaria esse comando. Isto não está confirmado como a causa do aparelho, mas corresponde ao caminho de perda que o vídeo sugere.

## Alteração delimitada

- Em 0.105.41, a recuperação de parcial de mídia também é permitida para erros recuperáveis de silêncio/no-match (`recognizer-6`, `recognizer-7`, `no-match`, `no-speech`), além dos dois timeouts existentes.
- O parcial ainda precisa coincidir com a allowlist explícita de comandos de mídia; “abrir música” está incluído. Frases genéricas, abertura de WhatsApp, erro terminal e `recognizer-8` (reconhecedor ocupado) continuam não sendo executados. O fluxo só está habilitado na conversa Android em fase de mídia.
- O feedback de estado agora indica recuperação após silêncio/no-match ou timeout. `MediaRecorder.AudioSource.CAMCORDER`, captura foreground, idioma offline, allowlist de app e confirmação de abertura não mudaram.
- É uma hipótese candidata a validar fisicamente, não prova de correção. O objetivo segue sendo reconhecer/encaminhar voz ao vivo enquanto YouTube/ReVanced está em primeiro plano.

## Protocolo físico planejado antes do vídeo enviado

O vídeo recebido já mostra 0.105.41 instalada. O protocolo abaixo foi escrito antes dessa evidência; a fala exata e o resultado do comando de mídia ainda precisam ser confirmados pelo dono.

Pelo atualizador estável do JARVIS, instalar 0.105.41 e repetir com YouTube/ReVanced já aberto por voz. Dizer uma vez “abrir música”; aguardar até aparecer a próxima mensagem/ação sem sair do YouTube. Anotar o que aparece no chat e se a tela muda. Em uma tentativa separada, testar “tocar música”. Só depois de registrar esses resultados, verificar a cortina de notificações e o retorno à tela inicial (o comportamento ao sair do app-alvo é um sinal distinto). Não usar o medidor como prova de transcrição; não trocar CAMCORDER por MIC.

## Evidência do vídeo recebido após a publicação

Arquivo `Screen_Recording_20261223_131645_JARVIS.mp4` (38,1 s; 40.928.017 bytes), inspecionado com quadros e faixa de áudio:

- A interface mostra **0.105.41**. Em JARVIS aparece o estado: “Captação nativa — Pedido parcial de abertura reconhecido; aguardando sua confirmação antes de abrir o app.”
- Depois, o YouTube fica em primeiro plano; o indicador verde de microfone do Android permanece visível. Isto é evidência de captura/abertura de app, mas não confirma qual evento Android encerrou o reconhecedor.
- Nos quadros finais não aparece busca, player ou resposta do JARVIS; o YouTube continua na página inicial/feed (há uma transição para tela branca no fim). Portanto, o vídeo não demonstra que o comando de música foi processado.
- A transcrição exploratória local da faixa misturada com áudio do próprio YouTube sugere “abrir YouTube ReVanced” no começo e “colocar música” mais tarde, mas não é literal nem confiável o bastante para fixar as frases ou atribuí-las ao dono. Precisamos confirmar a fala exata e se o YouTube foi aberto pelo JARVIS ou já estava aberto.
- Esta evidência não reproduz diretamente o caso de recuperação de parcial **de mídia** após silêncio/no-match: a mensagem visível é sobre abertura de app. Não confirma nem refuta a hipótese específica de `recognizer-6`/`recognizer-7`.

## Complemento após correção do dono — busca e reprodução de faixa

O dono esclareceu que **a música não chegou a tocar** e que, ao pedir uma faixa específica, espera que o JARVIS pesquise no YouTube ReVanced e inicie a música — não apenas abra o aplicativo ou deixe a tela de busca aberta. A transcrição do áudio continua incerta; não registramos palavras exatas como fato.

Implementado em `JarvisAccessibilityService.java`:

- Pedidos de faixa agora acionam a busca acessível; se necessário, abrem a pesquisa, aguardam o campo e submetem o termo.
- Depois da busca, o serviço aguarda os resultados e toca somente quando encontra um único controle acessível cujo rótulo corresponda ao título pedido. Zero ou múltiplas correspondências não disparam toque; o JARVIS explica o motivo e não escolhe uma faixa arbitrária.
- Após o toque, procura o controle “Pausar” como indício visual de reprodução. Se não conseguir verificar, informa que selecionou o resultado, mas não afirma que a música começou.
- A checagem continua limitada ao app em foco e ao gate existente de confirmação do ReVanced. Não há toque por coordenadas nem repetição automática em outro resultado.

Contrato automatizado focado: `.venv/bin/python -m pytest server/tests/test_android_contratos.py -q` passou (20 testes); `npm run test:web` passou (661 testes / 31 arquivos); o parser Java aceitou a sintaxe alterada; `git diff --check` passou. O parser não substitui compilação Android: esta alteração ainda **não foi compilada no Android nem retestada fisicamente**; o build local depende de JDK e não há JDK instalado neste ambiente. Portanto, não afirmar que o dono já ouviu a faixa tocar; confirmar com novo APK e teste no aparelho depois do build remoto.

## Validação da publicação 0.105.41 (histórica)

- `npm run test:web`: 661 testes em 31 arquivos.
- `.venv/bin/python -m pytest server/tests/test_android_contratos.py -q`: 19 testes.
- `npm run build:embutido`: 169 arquivos, 2,14 MB; maior chunk JS 494.856 bytes (<500.000).
- `npm audit --omit=dev`: zero vulnerabilidades; `git diff --check` passou.
- CI Android: build de APK debug passou em [run 51088141658](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51088141658), incluindo as variantes debug e release não assinadas.
- Publicação assinada: passou em [run 51088617716](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51088617716). As duas APKs foram validadas quanto ao pacote/versão e à continuidade do certificado antes da publicação: [versão completa](https://github.com/vitor120956-max/Victor-Alexandre-/releases/download/android-v0.105.41-auto-update/jarvis-android.apk) e [BankSafe](https://github.com/vitor120956-max/Victor-Alexandre-/releases/download/android-v0.105.41-auto-update/jarvis-android-banksafe.apk). Isso valida build e assinatura, não a instalação nem o reconhecimento de voz no aparelho.
- Instalação e reteste físico do dono: pendentes.

Histórico e evidências: [`docs/PALACIO_DE_MEMORIA.md`](docs/PALACIO_DE_MEMORIA.md), [`docs/REGISTRO_APKS.md`](docs/REGISTRO_APKS.md).
