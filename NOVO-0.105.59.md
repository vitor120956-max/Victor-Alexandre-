# JARVIS Android 0.105.59 — tentativas limitadas e isolamento da automação Google

## Mudanças

- Cada execução da criação assistida do projeto Google Cloud recebe uma sessão própria. Cancelamento, nova sessão e desconexão invalidam timers, callbacks de screenshot/OCR e gestos atrasados; uma nova execução é recusada enquanto outra estiver ativa.
- O acompanhamento tem apenas um timer pendente por sessão. `ACTION_SET_TEXT` tem limite de três tentativas e só permite avançar após readback exatamente igual ao nome solicitado.
- O toque em “Criar” não é repetido quando o Android não confirma o resultado; o fluxo para em estado de erro para evitar duplicatas. O OCR permanece local, temporário em RAM e limitado à identificação/toque no valor do campo — nunca aciona “Criar”. Login, MFA e consentimento continuam humanos.
- O gerador de release do manifesto inclui somente caminhos do índice Git, falha fechado fora de um checkout e exclui `.private`, ZIPs não distribuídos e symlinks. O arquivo público `public/browser-handoff.zip` permanece como exceção explícita.

## Validação e publicação

- `npm run build:embutido` passou: 1.753 módulos, 118 chunks, maior chunk 496.329 bytes, 179 arquivos/2,20 MB.
- `npm run test:web` passou: 665 testes em 33 arquivos.
- Os testes Python focados de atualização/manifesto e contratos Android passaram antes da preparação da versão; repetir após regenerar o manifesto para 0.105.59.
- A compilação Android/JUnit não pôde ser executada localmente porque o ambiente não tem `java`; CI Android com JUnit, Debug e Release unsigned continua obrigatório antes de mesclar/publicar.
- Release assinada 0.105.59 ainda não publicada. Só iniciar a workflow assinada depois de CI aprovado e após a versão estar em `main`.

## Limites de aparelho e conta

- Sem reteste no aparelho nesta sessão; não há confirmação de que um projeto Cloud foi criado ou OAuth conectado. O comportamento real da tela/Chrome permanece por validar em reteste assistido.
- Não solicitar Project ID nem orientar clique manual em “Criar”. Confirmar que a automação está parada e inspecionar o estado atual da tela antes de retestar; manter Acessibilidade desligada durante a atualização e reativá-la apenas para reteste assistido.
- OCR não envia nem armazena capturas. Não houve uso de Google Lens nem de serviço OCR remoto.
- Patch não rastreado preservado: `review-8780f80-fe995d5.patch`.
