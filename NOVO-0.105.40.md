# Candidata Android 0.105.40 — manter conversa em foco sobre janelas transitórias

## Evidência original do vídeo do Drive

Arquivo `Screen_Recording_20261222_014634_JARVIS.mp4` (50,312 s; 79.765.902 bytes), gravado com a interface exibindo JARVIS **0.105.39**.

- A tela mostra que a captura nativa pediu `CAMCORDER` e reconhecimento offline; o Android não informou a rota física. A interface diz que o serviço ainda não reporta fala, e o medidor visual fica baixo. Isso **não prova ausência de áudio** nem que o ASR recebeu a frase com qualidade.
- O YouTube aparece em primeiro plano; a cortina de notificações mostra a notificação do JARVIS “Conversa ativa”, “Ouvindo pelo CAMCORDER · reconhecimento offline no serviço foreground”. Isso confirma que o serviço foreground se apresenta ativo, não que tenha transcrito comandos.
- Ao voltar à interface, aparece “O app em foco mudou; a conversa por voz foi encerrada e nenhum rascunho foi enviado.” O trecho visível não comprova que um pedido de mídia tenha sido reconhecido enquanto o YouTube estava aberto. O vídeo não permite determinar se a causa foi nível/rota de áudio, ASR ou encerramento por evento de foco.

## Alteração candidata

- A checagem de foco da Acessibilidade agora ignora pacotes transitórios conhecidos de System UI/cortina de notificações, controladores de permissão e teclados Android comuns. A hipótese testável é que uma janela temporária estava sendo tratada como troca real de app e encerrando a conversa.
- Continuam encerrando a sessão outros apps reais diferentes do destino. Não alterei a entrada `MediaRecorder.AudioSource.CAMCORDER`, o reconhecedor nem o fluxo de confirmação de abertura.
- A alteração é uma tentativa delimitada, **não prova correção** do ASR nem da captura em segundo plano; precisa do teste físico do usuário.

## Validação local

- `npm run test:web`: 661 testes em 31 arquivos.
- Contratos Android + interfaces embutida/web: 57 testes passaram.
- `npm run build:embutido`: 169 arquivos, 2,14 MB; maior chunk JS 494.845 bytes (<500.000).
- `npm audit --omit=dev`: zero vulnerabilidades; `git diff --check` passou.
- CI Android Debug/Release unsigned passou no [run 50978258346](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50978258346); publicação assinada, validação de versão/identidade/certificado e atualização do canal estável passaram no [run 50978650044](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50978650044). Release: [0.105.40](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.40-auto-update).

## Reteste físico recebido — 0.105.40 ainda não resolveu

Arquivo `Screen_Recording_20261222_112348_JARVIS.mp4` (44,723 s; 56.220.088 bytes). A tela confirma JARVIS **0.105.40**. O cartão de captura mostra atividade reportada e a UI diz que um pedido parcial para abrir YouTube ReVanced foi reconhecido; o YouTube aparece em primeiro plano. Após solicitação do usuário para verificar o áudio, extraí a faixa e executei o Whisper base int8 local (não o ASR do app). Em janelas entre 16 e 28 s, a transcrição aproximada é “abrir música” e “abrir música e ir em música”; a faixa mistura a voz do usuário com o áudio do vídeo do YouTube, então não tratar como frase exata. Não há resposta/transcrição visível do JARVIS para esse trecho no chat mostrado. No fim, ao voltar à tela inicial do Android, surge “O app em foco mudou; a conversa por voz foi encerrada e nenhum rascunho foi enviado.” O usuário confirma que a atualização ainda não resolveu a voz ao vivo. O áudio demonstra indício mais forte de comando falado com YouTube em foco, mas não isola se falhou captura CAMCORDER, reconhecimento no aparelho ou despacho do resultado.

A leitura do código confirma que `conferirAppAlvo()` ainda encerra a sessão quando o pacote em foco não é o JARVIS nem o app-alvo escolhido; no caso de conversa também pede ao `JarvisListeningService` para parar. A mudança 0.105.40 só ignora janelas transitórias, não altera essa regra de troca de app real. Isso explica o toast ao voltar para a tela inicial; **não prova**, por si só, que essa condição causou a ausência de transcrição enquanto YouTube estava aberto. O teste de usuário é negativo para a meta geral; a causa exata da falha de reconhecimento em YouTube continua sem isolamento.

## Referência externa revisada — OpenUltron

O repositório [OpenUltron](https://github.com/codeWithNitish01/OpenUltron) é primariamente um assistente desktop Windows/PC; seu app Android é declarado experimental e testado somente em emulador Android 14, sem teste em telefone real ([README Android](https://github.com/codeWithNitish01/OpenUltron/blob/main/android/README.md)). O plugin `VoicePlugin.kt` cria `SpeechRecognizer` usando a `Activity` e reconhece uma frase por chamada; não contém captura contínua em serviço foreground nem mantém sessão de microfone em background. Portanto não é uma correção diretamente reaproveitável para a prioridade do JARVIS. Pode servir como referência de interface/integração Tauri, mas não substitui investigar o serviço foreground `CAMCORDER` e a regra de foco do JARVIS.

## Próximo passo de diagnóstico

Não declarar 0.105.40 corrigida nem trocar CAMCORDER por MIC. Separar duas questões no próximo experimento: (1) se o serviço `CAMCORDER` continua ativo e entrega texto enquanto YouTube/ReVanced está em primeiro plano; (2) se sair do app-alvo para Home deve ou não encerrar a conversa (hoje o código encerra intencionalmente). Registrar resultado físico antes de alterar esse contrato; não implementar mudança de foco presumindo causa da falha de reconhecimento.
- Detalhes e decisão de priorizar o comportamento ao vivo estão no [`Palácio da Memória`](docs/PALACIO_DE_MEMORIA.md).
