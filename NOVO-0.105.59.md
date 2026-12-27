# JARVIS Android 0.105.59 — tentativas limitadas e isolamento da automação Google

## Mudanças

- Cada execução da criação assistida do projeto Google Cloud recebe uma sessão própria. Cancelamento, nova sessão e desconexão invalidam timers, callbacks de screenshot/OCR e gestos atrasados; uma nova execução é recusada enquanto outra estiver ativa.
- O acompanhamento tem apenas um timer pendente por sessão. `ACTION_SET_TEXT` tem limite de três tentativas e só permite avançar após readback exatamente igual ao nome solicitado.
- O toque em “Criar” não é repetido quando o Android não confirma o resultado; o fluxo para em estado de erro para evitar duplicatas. O OCR permanece local, temporário em RAM e limitado à identificação/toque no valor do campo — nunca aciona “Criar”. Login, MFA e consentimento continuam humanos.
- O gerador de release do manifesto inclui somente caminhos do índice Git, falha fechado fora de um checkout e exclui `.private`, ZIPs não distribuídos e symlinks. O arquivo público `public/browser-handoff.zip` permanece como exceção explícita.

## Validação e publicação

- `npm run build:embutido` passou: 1.753 módulos, 118 chunks, maior chunk 496.329 bytes, 179 arquivos/2,20 MB. `npm run test:web` passou: 665 testes em 33 arquivos. Os testes Python focados de atualização/manifesto e contratos Android passaram após regenerar o manifesto; `scripts/gerar-manifesto.py --conferir`, consistência dos metadados de versão e `git diff --check` também passaram.
- CI Android [52046232239](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52046232239) passou `testFullDebugUnitTest` e builds Full/BankSafe Debug + Release unsigned. PR [#34](https://github.com/vitor120956-max/Victor-Alexandre-/pull/34) foi mesclado em `main` no commit `54dd0e6478d14e86a6de87a6c009604accc2e9ab`.
- Publicação assinada concluída pela workflow [52046582632](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52046582632): secrets de assinatura presentes; build das duas variantes, metadados/package/versionCode, continuidade de certificado e atualização do canal passaram. Release estável [android-v0.105.59-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.59-auto-update). Assets: Full 51.378.415 bytes; BankSafe 51.377.943 bytes; manifesto 244 bytes. O conteúdo binário não foi baixado para este sandbox, portanto não registrei hashes locais.
- A compilação JUnit Android local não iniciou porque este ambiente não tem `java`; a aprovação da lógica Java veio do JUnit/build no CI, não de execução local.

## Limites de aparelho e conta

- Após a publicação, o usuário confirmou que o navegador/Console abriu e a Acessibilidade estava ligada, mas o formulário permaneceu igual e nada foi criado. Mensagem exata: “Nem a árvore de Acessibilidade nem o OCR local localizaram um campo Nome do projeto seguro. Parei sem digitar nem clicar.” O alvo seguro do campo não foi localizado; projeto Cloud e OAuth não confirmados.
- Não solicitar Project ID nem orientar clique manual em “Criar”. Manter a automação parada e Acessibilidade desligada até identificar o status; só retestar de forma assistida após inspecionar o estado atual da tela.
- OCR não envia nem armazena capturas. Não houve uso de Google Lens nem de serviço OCR remoto.
- Patch não rastreado preservado: `review-8780f80-fe995d5.patch`.
