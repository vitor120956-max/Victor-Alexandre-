# GitHub App própria do JARVIS

Este fluxo permite que o JARVIS administre **Actions Secrets** por uma GitHub App criada pelo dono. Não depende da sessão GitHub do Arena nem de `gh auth`; nenhum token pessoal é pedido. A instalação, a chave e os valores dos secrets são controlados pelo dono.

> **Estado desta implementação:** código, interface e testes estão prontos. Nenhuma App foi criada/instalada e nenhum secret foi escrito. O dono ainda precisa criar a App no GitHub e informar o App ID e o PEM **na tela local do JARVIS**. Não cole credenciais no chat.

## Permissões mínimas

A App e a instalação devem ter apenas:

- **Metadata: read** (permissão implícita/necessária para identificar repositórios);
- **Secrets: read and write** em repositórios.

Não ative `Contents`, `Actions`, `Workflows`, issues, webhooks ou qualquer outra permissão. O JARVIS solicita ao GitHub tokens temporários explicitamente reduzidos a `Secrets: write`; não lê conteúdo do repositório nem valores dos secrets. A API de secrets do GitHub só devolve nomes e datas, nunca o valor em texto claro.

## Criar e instalar a App

Faça os passos no GitHub com sua própria sessão. A URL de criação é <https://github.com/settings/apps/new>.

1. Crie a GitHub App na conta `vitor120956-max` (por exemplo, nome `JARVIS Secrets`) e escolha **Only on this account** para restringir onde pode ser instalada.
2. Use a URL deste repositório como Homepage. Deixe o webhook desativado e não assine eventos.
3. Em **Repository permissions**, escolha somente `Secrets: Read and write`. Mantenha Metadata no padrão somente leitura.
4. Salve a App. Na página dela, escolha **Install App** e instale em **All repositories** da conta `vitor120956-max`.
5. Em **Private keys**, gere uma chave PEM. O arquivo deve ser RSA em PEM; não o envie por e-mail, chat, Git, issue ou formulário externo.
6. No computador que executa o JARVIS, abra **Configurações → GitHub App do JARVIS**. Informe App ID, PEM e uma frase-senha forte (mínimo de 12 caracteres, recomendável maior); repita-a e crie o cofre cifrado. A chave privada é enviada somente à API local desse computador.
7. Clique **Verificar App e instalações**. A tela deve mostrar a permissão Secrets e a seleção `todos os repositórios`. Se houver mais de uma instalação, escolha a conta correspondente.

Se a GitHub App aparecer com permissão ausente, edite suas permissões na página do GitHub e aprove a atualização da instalação antes de testar novamente. Não conceda outras permissões para corrigir um erro de Secrets.

## Cofre local e senha

Por padrão, o ciphertext fica em:

```text
<JARVIS_DADOS>/github-app/github-app-vault.enc
```

`JARVIS_GITHUB_VAULT_PATH` no `.env` pode apontar para outro local. O diretório recebe permissão restrita quando o sistema operacional oferece suporte; o arquivo é gravado atomicamente com modo `0600` em POSIX. O cofre usa AES-256-GCM e Scrypt (`N=32768, r=8, p=1`). A frase-senha não é salva. Após reiniciar a API, o cofre fica bloqueado e precisa ser desbloqueado novamente na tela.

O cofre protege o arquivo contra leitura em repouso sem a senha. **Não** protege contra administrador/root do computador, malware com acesso à sessão ou uma API/instalação já comprometida: enquanto desbloqueado, a identidade da App existe em memória para assinar JWTs. Bloqueie-o quando terminar de administrar secrets. O JARVIS não tem como recuperar a senha esquecida; o backup cifrado também precisa dela.

## Administrar secrets

A tela lista instalações, repositórios, e somente nomes e datas de secrets. Para criar/atualizar um secret, digite o valor na tela local. O fluxo tem duas etapas:

1. confirmação para enviar o valor ao JARVIS local, para cifragem;
2. confirmação final informando o nome e repositório.

Até a segunda confirmação não há escrita no GitHub. O servidor exige um identificador aleatório de uso único, com validade de dois minutos; bloquear o cofre descarta as operações pendentes. A confirmação final é necessária **para cada** criação, atualização ou remoção. Se cancelar, nenhum pedido de escrita é enviado.

Os valores `ANDROID_KEYSTORE_BASE64` e `ANDROID_KEYSTORE_PASSWORD` estão bloqueados para todos os repositórios exceto:

```text
vitor120956-max/Victor-Alexandre-
```

Essa trava implementa o escopo de configuração inicial escolhido. Não há valor de keystore, App ou secret embutido no código; configurar exige que o dono forneça os valores localmente e confirme cada alteração. A interface nunca mostra o valor de um secret que já existe.

## Backup e restauração

**Baixar backup criptografado** transfere uma cópia local do próprio arquivo cifrado (`jarvis-github-vault.enc`). Ela não contém a senha; armazene a senha separadamente. **Restaurar arquivo criptografado** pede a senha e uma confirmação explícita porque substitui o cofre atual. Um arquivo adulterado, incompatível ou com senha errada é recusado.

O envio por Gmail **não foi implementado nem executado**. Nenhum e-mail é criado ou enviado automaticamente. Se for solicitado futuramente, deverá haver pedido explícito e confirmação; a senha de abertura nunca deve acompanhar o arquivo no mesmo e-mail.

## Proteções técnicas

- Rotas `/api/github/*` restritas ao próprio computador e à mesma origem.
- O servidor exige que a App pertença a `vitor120956-max`, filtra as instalações para essa conta e rejeita IDs de instalação de outras contas.
- JWT da App `RS256`, de vida curta; tokens de instalação ficam só em memória e expiram pelo GitHub.
- Token pedido com escopo somente `Secrets: write`; Metadata continua leitura.
- Valor usa `SealedBox` (libsodium) com a chave pública do repositório antes de enviar `PUT` ao GitHub.
- Corpo do secret não é incluído em resposta, mensagem de erro ou log da aplicação. Erros do GitHub são reduzidos a mensagens sem cabeçalhos, tokens ou payload.
- Só existe rota para listar nomes, não valores; a UI nunca os exibe.
- Repositório Android de assinatura inicial validado novamente no servidor, também para remoção.
- Arquivo cifrado, chaves PEM e dados de credencial ficam fora do Git; os testes usam chaves sintéticas e um dublê da API, sem rede e sem credenciais reais.

## Limites atuais

- O dono ainda precisa criar/instalar a App e fornecer App ID, PEM e secrets iniciais localmente. Essas ações não foram feitas nesta entrega.
- Gmail não participa do fluxo de backup nesta implementação. O modo disponível é baixar/restaurar arquivo criptografado local.
- Sem senha do cofre não há recuperação. Gere outra chave privada no GitHub se a antiga for perdida/comprometida, revogue a antiga na página da App e atualize o cofre local.
- A implementação administra secrets de **repositório**. Não cria secrets de organização, environment, codespaces ou variáveis de Actions.
