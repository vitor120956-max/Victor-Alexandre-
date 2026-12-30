# JARVIS Android 0.105.76 — ASR final obrigatório e preflight de Acessibilidade

## Motivação

No diagnóstico da 0.105.75, o serviço de Acessibilidade estava desligado/desconectado e o ASR devolveu parciais coerentes, mas final vazio/no-match. A rota de recuperação encaminhou parciais como comandos de mídia; a sessão também mostrou callbacks/ações repetidos. Isso não provou que resultado algum foi selecionado ou reproduzido.

## Alterações candidatas

- Exigir texto final não vazio do ASR antes de comandos, confirmação de abertura de app ou controle de mídia. Parciais ficam apenas em tela/diagnóstico enquanto o serviço tenta novamente.
- Verificar Acessibilidade habilitada e conectada antes de agir. Em falha, não executar, informar Configurações → Acessibilidade e oferecer botão para abrir as configurações.
- Ignorar callbacks terminais repetidos, IDs de ação repetidos e reenvios de uma mesma requisição de mídia.
- Expandir o simulador instrumentado de microfone/PCM/ASR/TTS/tela com final vazio/no-match, “Editar sugestão”, árvore de Acessibilidade Android lida/acionada pelo `UiAutomation` instrumentado em todas as janelas ativas (incluindo a janela principal quando o IME está em primeiro plano), seleção ordinal e confirmação separada por controle Pausar.

## Validação e publicação

- Validação local: `npm run test:web` (677 testes), `npm run build`, 38 testes de contrato Python direcionados e `git diff --check` passaram.
- O build Android e o emulador instrumentado precisam passar no GitHub Actions; este ambiente local não tem Java. A release assinada 0.105.76 ainda aguarda essa validação e publicação.
- A simulação é cobertura de código/UI, não comprova microfone físico, transcrição ao vivo ou reprodução no YouTube/ReVanced. Retestar no aparelho pelo canal estável continua obrigatório. Não instalar APK debug nem afirmar seleção/playback sem evidência do player.
