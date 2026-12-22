# Candidata Android 0.105.40 — manter conversa em foco sobre janelas transitórias

## Evidência do vídeo do Drive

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
- **Pendente:** CI Android, build assinado/publicação e teste físico.

## Teste físico pedido ao usuário

Abrir YouTube/ReVanced pelo JARVIS, falar um comando de mídia com o app em primeiro plano; incluir um teste abrindo/fechando a cortina de notificações sem sair do app-alvo. Anotar se o comando aparece/é tratado, se a notificação de escuta continua ativa e se o JARVIS encerra a sessão. Para separar captura e ASR, observar também o status/medidor ao falar perto do microfone.
- Detalhes e decisão de priorizar o comportamento ao vivo estão no [`Palácio da Memória`](docs/PALACIO_DE_MEMORIA.md).
