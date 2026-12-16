# GitHub App própria do JARVIS — secrets, código e pull requests

A integração usa uma GitHub App criada pelo dono. Não depende da sessão GitHub do Arena nem de `gh auth`, e não pede token pessoal. O escopo combina a gestão de Actions Secrets com leitura de branches/arquivos e propostas de código por pull request em rascunho.

> **Estado:** endpoints, interface e testes locais estão implementados. Nenhuma App foi criada ou instalada; não houve chamada autenticada ao GitHub, alteração de secret, commit, branch ou PR real. A App ainda precisa ser criada/configurada pelo dono. Não cole credenciais no chat.

## Permissões da App

Em **Repository permissions**, configure somente estas permissões:

| Permissão | Nível na App/instalação | Uso |
|---|---|---|
| Metadata | Read-only (obrigatória) | Identificar conta, instalação e repositórios |
| Contents | Read and write | Ler branches/arquivos e criar blobs, árvore, commit e branch propostos |
| Workflows | Read and write | Necessária somente quando a proposta altera `.github/workflows/*` |
| Pull requests | Read and write | Abrir o pull request em rascunho |
| Secrets | Read and write | Listar nomes/datas e preparar alterações de secrets |

Não habilite `Actions`, administração, issues, webhooks, permissões de organização/conta/empresa ou qualquer outra permissão. O servidor recusa uma App com permissões extras ou níveis diferentes.

Cada token de instalação é pedido com o **menor escopo da chamada**: `Contents: read` para listar branches/arquivos e ler conteúdo; `Secrets: read` para listar secrets; `Secrets: write` para alterá-los; e `Contents: write` + `Pull requests: write` para criar o commit/PR. `Workflows: write` só é acrescentado ao token se algum arquivo proposto estiver em `.github/workflows/`. Tokens com escopos diferentes não são confundidos no cache. O endpoint de verificação da App solicita somente `Metadata: read`.

## Criar e instalar a App

Faça os passos no GitHub com sua própria sessão. A URL de criação é <https://github.com/settings/apps/new>.

1. Crie uma GitHub App na conta `vitor120956-max` com um nome único e escolha **Only on this account**. O nome `@JARVIS Secrets` é reservado pelo GitHub; não use `@`.
2. Use a URL deste repositório como Homepage. Deixe o webhook desativado e não assine eventos.
3. Em **Repository permissions**, selecione exatamente a tabela acima. Mantenha Metadata somente leitura.
4. Salve a App. Em **Install App**, instale em **All repositories** da conta `vitor120956-max`.
5. Em **Private keys**, gere uma chave RSA PEM. Não a envie por e-mail, chat, Git, issue ou formulário externo.
6. No computador que executa o JARVIS, abra **Configurações → GitHub App do JARVIS**. Informe App ID, PEM e uma frase-senha local com pelo menos 6 caracteres (uma frase maior é mais segura); repita-a e crie o cofre cifrado. A chave privada é enviada somente à API local.
7. Clique **Verificar App e instalações**. A tela mostra as permissões e a seleção `todos os repositórios`. Escolha a instalação da conta permitida.

Se o GitHub pedir aprovação da atualização das permissões, aprove-a na página da instalação. Não conceda permissões adicionais para contornar um erro.

## Cofre local e senha

Por padrão, o ciphertext fica em:

```text
<JARVIS_DADOS>/github-app/github-app-vault.enc
```

`JARVIS_GITHUB_VAULT_PATH` no `.env` pode apontar para outro local. O diretório recebe permissão restrita quando o sistema operacional oferece suporte; o arquivo é gravado atomicamente com modo `0600` em POSIX. O cofre usa AES-256-GCM e Scrypt (`N=32768, r=8, p=1`). A frase-senha não é salva. Após reiniciar a API, o cofre fica bloqueado e precisa ser desbloqueado novamente.

O cofre protege o arquivo em repouso sem a senha. **Não** protege contra administrador/root do computador, malware com acesso à sessão ou uma API/instalação já comprometida: enquanto desbloqueado, a identidade da App existe em memória para assinar JWTs. Bloqueie-o quando terminar. A senha esquecida não pode ser recuperada; o backup cifrado também precisa dela.

## Actions Secrets

A tela lista somente nomes e datas; o GitHub não devolve os valores existentes. Criar/atualizar um secret exige confirmação local antes de preparar o valor e uma segunda confirmação individual antes de enviar a escrita. Remoções também exigem confirmação individual. A proposta usa identificador aleatório de uso único, validade de dois minutos; bloquear o cofre descarta operações pendentes. Valores não aparecem em respostas, mensagens de erro ou logs.

`ANDROID_KEYSTORE_BASE64` e `ANDROID_KEYSTORE_PASSWORD` permanecem restritos a:

```text
vitor120956-max/Victor-Alexandre-
```

Essa trava é validada no servidor para criação, atualização e remoção. Nenhuma keystore ou secret foi criado nesta entrega.

## Leitura de código e PRs

O painel **Código e pull requests** fica disponível depois de desbloquear o cofre e escolher um repositório da instalação. O fluxo é deliberadamente limitado:

1. O JARVIS lista branches e caminhos; arquivos de texto UTF-8 de até **256 KB** podem ser lidos.
2. O dono prepara até **10 arquivos**, no máximo **256 KB por arquivo** e **1 MB no total**. Arquivos novos podem ser propostos; para atualizar um existente, primeiro é preciso lê-lo.
3. A proposta guarda o SHA do arquivo lido. O servidor compara a versão atual ao SHA antes de preparar e rejeita arquivos ou branch base que tenham mudado; não sobrescreve silenciosamente uma leitura desatualizada.
4. O painel exibe branch base, branch nova, título, descrição e conteúdo original/proposto para revisão. Até a confirmação, nenhuma branch, commit ou PR é gravado no GitHub.
5. Cada proposta pede confirmação individual. Após confirmar, o JARVIS cria um commit em uma branch nova `jarvis/pr-…` e abre um **pull request em rascunho**. Não altera a branch base, não faz merge, não apaga arquivos e não administra branches ou PRs existentes.

Caminhos de credenciais, `.env` (exceto `.env.example`), chaves privadas, arquivos comuns de tokens e arquivos de assinatura Android (`key.properties`, `keystore.properties`, `signing.properties`) são recusados. Binários e conteúdo com byte NUL também são bloqueados. `.github/workflows/*` pode ser lido e proposto, com aviso e permissão específica; **workflows/verificações existentes no GitHub ainda podem iniciar**, inclusive após a abertura de um PR em rascunho.

Se a criação do PR falhar depois de a branch e o commit serem aceitos, eles podem permanecer no GitHub. Confira a branch/PR antes de preparar outra vez; não repita cegamente.

## Backup e restauração

**Baixar backup criptografado** transfere uma cópia local do próprio arquivo cifrado (`jarvis-github-vault.enc`), sem a senha. **Restaurar arquivo criptografado** pede senha e confirmação explícita porque substitui o cofre. Um arquivo adulterado, incompatível ou com senha errada é recusado.

O envio por Gmail **não foi implementado nem executado**. Nenhum e-mail é criado ou enviado automaticamente. Se for solicitado futuramente, deverá haver pedido explícito e confirmação; a senha nunca deve acompanhar o backup no mesmo e-mail.

## Proteções técnicas e limites

- Rotas `/api/github/*` restritas ao próprio computador e à mesma origem. O servidor valida que a App e a instalação pertencem a `vitor120956-max` e confere que cada repositório pertence à instalação.
- JWT `RS256` de vida curta; tokens de instalação ficam só em memória, expiram e são cacheados separadamente por escopo mínimo.
- O valor de um secret é cifrado com `SealedBox` (libsodium) usando a chave pública do repositório antes do `PUT`; não existe endpoint para ler valores.
- Propostas de código recusam caminhos especiais, travessia, arquivos acima do limite, conteúdo não UTF-8, links simbólicos e atualizações sem SHA correspondente.
- Uma confirmação de PR só cria branch, commit e PR draft; não há merge, push na branch base, exclusão de arquivo ou administração geral.
- Arquivo cifrado, PEM e dados de credenciais ficam fora do Git. Os testes usam chaves sintéticas e um dublê da API, sem rede nem credenciais reais.
- O código só implementa secrets de **repositório** e o fluxo de criação/revisão de PR descrito acima. Não cria secrets de organização/environment/Codespaces, não lista/edita PRs existentes e não realiza operações administrativas amplas.
- Gmail não participa do backup. A App ainda não foi criada/instalada; qualquer teste real dependerá da configuração manual e de autorização explícita do dono.
