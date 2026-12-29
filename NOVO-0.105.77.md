# JARVIS Android 0.105.77 — recuperar confirmação falada de abertura

## Motivo

Na 0.105.76, o pedido falado para abrir YouTube ReVanced podia terminar com um parcial ASR seguido de `no-match`/timeout. A versão removeu a recuperação específica que entregava esse pedido à pergunta de confirmação e também a resposta curta falada. Isso regrediu um fluxo que o Palácio da Memória registra como já funcional. Não é necessário vídeo para esclarecer o requisito: pedido por voz → pergunta falada pelo JARVIS → confirmação falada → abertura somente após confirmação.

## Correções

- Reintroduzir a recuperação parcial apenas para pedidos que a allowlist Android identifica como abertura de app. O parcial cria um pedido pendente e a pergunta; não abre app.
- Durante a janela de confirmação pendente, recuperar respostas curtas conhecidas (incluindo “sim”, “sim, pode” e “pode”) e cancelamentos. Continua exigida uma pendência válida; frases ambíguas, comandos genéricos, falhas fatais e reconhecedor ocupado não são tratados como autorização.
- Normalizar pontuação interna para que a vírgula em “sim, pode” não impeça a confirmação. Nenhum app é aberto sem a resposta afirmativa explícita.
- O caminho já existente para entrada falada encaminha a pergunta pelo TTS. A captura de confirmação aguarda o término do TTS antes de iniciar a próxima escuta.

## Validação e limites

- `npm run test:web`: 683 testes/34 arquivos passaram.
- `npm run build`: TypeScript e build web passaram; 121 chunks, maior chunk 485.916 bytes.
- CI Android para a correção: build debug e simulador instrumentado passaram no run [52563009399](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52563009399).
- A CI simulada não comprova microfone, TTS nem ASR físico. A release assinada foi publicada como [android-v0.105.77-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.77-auto-update), versionCode `105077`, no workflow [52570369482](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52570369482). Identidade/versão, continuidade do certificado e atualização do canal `android-latest` passaram. Full 51.525.987 bytes; BankSafe 51.525.435 bytes; manifesto 244 bytes, digest `49ed76991183b021494b8f9d7a60532f0a68fba7ac61fafce9748b153e3e5b31`, idêntico nas releases versionada/estável.
- Reteste do usuário pendente pelo canal estável; não instalar APK debug nem afirmar que o fluxo físico está corrigido antes desse teste.
