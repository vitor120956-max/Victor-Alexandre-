# 0.105.5 — leitura de código e pull requests seguros

A GitHub App do JARVIS agora inclui automação de código, além do cofre de Actions Secrets. A tela lista branches e arquivos, lê texto UTF-8, permite preparar arquivos novos ou atualizados e mostra conteúdo original/proposto antes da confirmação. Atualizações exigem SHA da versão lida; se arquivo ou branch base mudar, a proposta é recusada em vez de sobrescrever silenciosamente.

Cada proposta limita-se a 10 arquivos, 256 KB por arquivo e 1 MB no total. Caminhos de credenciais, chaves privadas, arquivos de assinatura Android, conteúdo binário e byte NUL são recusados. Depois de uma confirmação individual, o JARVIS cria uma branch `jarvis/pr-*`, um commit e um pull request em rascunho. Não altera a branch base, não faz merge, não apaga arquivos e não administra PRs existentes. Workflows/verificações configurados no GitHub ainda podem iniciar; o painel informa isso antes da confirmação.

A App requer Metadata: read e permissões de repositório Secrets, Contents, Pull requests e Workflows. Os tokens são limitados por chamada: leitura de código, listagem de secrets, escrita de secrets e criação de PR recebem escopos separados; Workflows: write só é solicitado para mudanças em `.github/workflows/*`. As restrições iniciais dos secrets Android permanecem inalteradas.

Testes automatizados com chaves sintéticas e dublê da API verificam permissões, SHA/concorrência, bloqueio de caminhos, ausência de escrita antes da confirmação, criação de branch/commit/PR draft e que a branch base não é alterada. Os testes não usam rede nem credenciais reais. A App ainda precisa ser criada/instalada pelo dono; não houve chamada autenticada ao GitHub, secret, branch, commit ou PR real.

**Validação:** `npm test` passou com **542 testes web** e **5.257 testes Python** (`8 skipped`); `npm run build:embutido` passou e o manifesto confere **859 arquivos**. Permanecem apenas os avisos conhecidos de bundle acima de 500 kB, depreciação do `TestClient` com `httpx` e `Image.getdata`. Nenhum teste fez conexão autenticada ao GitHub.
