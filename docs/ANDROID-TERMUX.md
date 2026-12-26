# Alternativa Termux para o JARVIS Android

> A partir da versão integrada 0.105.22, o caminho recomendado é **Servidor → Iniciar neste app**, que embute Python/backend no APK e usa `127.0.0.1:8000`. Este documento agora cobre apenas a alternativa Termux para diagnóstico ou quando a compilação integrada não funcionar.

## O que esta configuração faz

O Termux é um app separado que executa o backend Python do repositório (`server/`, iniciado por `iniciar.py`) no mesmo aparelho. O APK integrado não exige Termux; esta alternativa usa uma porta própria para não conflitar com o servidor embutido.

Com o backend rodando no Termux, conecte manualmente em `http://127.0.0.1:8001` pela tela **Servidor → Conectar**. O endereço de loopback aponta para o telefone — não para o PC. Para voltar ao servidor integrado, escolha **Servidor → Iniciar neste app**.

## Estado e limites

- **Experimental e ainda não validado no Galaxy A34.** O backend tem código e dependências com pressupostos de PC/Linux. Algumas skills de Windows, ADB, captura de tela e integrações do host não funcionarão no Android.
- Nesta alternativa, o Termux é iniciado separadamente pelo usuário e escuta em `127.0.0.1:8001`. O JARVIS não inicia o Termux nem inicia o backend Termux no boot; a integração do APK é um serviço separado.
- O servidor escuta somente `127.0.0.1`, portanto esta configuração não o expõe ao Wi-Fi. Não mude para `0.0.0.0` neste uso local.
- `scripts/termux-start.sh` exige um segredo aleatório próprio da instalação em todas as rotas `/api/*` (exceto o status de autenticação e o login) e também fecha `/docs` e `/openapi.json`. O segredo persistente fica em `storage/installation-token.txt`, com permissão restrita; o launcher o mostra no terminal ao iniciar. No APK integrado, ele fica no armazenamento privado do app e a sessão HttpOnly é instalada pela camada nativa. Na tela conectada ao Termux, informe o segredo mostrado no terminal; a sessão expira em 12 horas. Acesso por loopback, sozinho, não autentica.
- O launcher de produção também desativa o preenchimento automático do token de host no loopback. Para operações de host que ainda estejam habilitadas, a autorização própria da operação continua necessária; segredo de instalação não substitui confirmação de ação.
- Para revogar sessões do Termux, pare o servidor, apague `storage/installation-token.txt` e reinicie: um segredo novo será criado e mostrado no terminal. No APK integrado, apagar os dados privados do app também gera uma instalação nova.
- O estado criado pelo backend fica na pasta `storage/` do clone no Termux, salvo configuração diferente. **Isso não sincroniza automaticamente com o Google Drive.** O uso de Drive para computador descrito em `docs/GOOGLE-DRIVE.md` é uma integração do PC; montar uma pasta do Drive ou autenticar a API do Drive no Android é outro trabalho.
- As consultas que dependem de provedores externos ainda precisam de internet. Não coloque tokens de API dentro da URL do servidor.
- Android pode suspender ou encerrar o Termux. Para a sessão atual, mantenha o Termux em primeiro plano e evite otimização de bateria para o Termux. A permissão de notificações do JARVIS é independente; se o Termux oferecer uma notificação persistente de serviço, ela pertence ao Termux.

## OAuth Google Workspace no Termux

O launcher `scripts/termux-start.sh` sinaliza `JARVIS_TERMUX=1` e aponta para o `termux-open-url` do host. Com um Client ID Desktop já existente, a skill `google.oauth_conectar` grava o ID localmente quando informado no parâmetro `client_id`, abre o consentimento Google no navegador Android e aguarda o callback loopback no backend Termux. O refresh token permanece no `.env`/armazenamento local do clone.

Se ainda não existe Client ID, a skill abre a página de criação OAuth do projeto no navegador Android, mas o Termux não possui o Chrome CDP usado para automatizar a interface do Cloud Console no PC. No Console, habilite as APIs Workspace solicitadas, crie um cliente do tipo Desktop e passe somente o **Client ID público** para a skill; nunca passe Client Secret, access token ou refresh token. A página de consentimento e a aprovação dos escopos continuam visíveis.

Este caminho Termux foi validado com testes simulados; ainda não foi testado em um Galaxy/Termux real. Em especial, confirme que `/data/data/com.termux/files/usr/bin/termux-open-url` existe e que o navegador Android retorna a `127.0.0.1` do próprio telefone. Se o comando estiver ausente, instale `termux-tools` no Termux. Se o retorno loopback falhar, não exponha o backend na rede: use o fluxo de consentimento no Chrome do PC.

## OAuth Google Workspace no servidor integrado do APK

O servidor iniciado por **Servidor → Iniciar neste app** é outro runtime: backend Python embutido no APK, em `127.0.0.1:8000` (não é Termux e não usa `proot-distro`). O backend pede à `MainActivity` ativa do APK para abrir URLs HTTPS somente em `accounts.google.com` ou `console.cloud.google.com`; a Activity lança o navegador Android por `ACTION_VIEW`. O consentimento usa PKCE e callback loopback no mesmo telefone. Não passa pela ponte JavaScript/WebView e não usa Chrome CDP.

Sem Client ID e sem `projeto_id`, a skill Android integrada cria um projeto novo com `projeto_nome` (padrão `JARVIS Workspace`) por uma automação estreita de Acessibilidade no formulário do Cloud Console; o Google gera o Project ID e o JARVIS lê o valor visível. A automação só é iniciada após a confirmação da skill, só atua na página de criação, só preenche o nome e clica em um botão **Criar** único reconhecido; não toca em login, senha ou MFA. Se o Serviço de Acessibilidade do JARVIS estiver desligado ou o formulário não for identificado sem ambiguidade, a ação para sem criar. Depois do projeto, habilitar APIs Workspace e criar OAuth Client Desktop ainda são etapas manuais no Console; forneça apenas o Client ID público à skill. Com ID de cliente existente, o JARVIS salva-o localmente e inicia consentimento PKCE. O refresh token permanece no armazenamento local protegido do backend.

Esta automação foi incluída na release assinada JARVIS Android 0.105.52; o build confirmou identidade da APK e continuidade do certificado. Ainda precisa de teste físico do formulário Google no aparelho; nenhuma conta Google real foi usada nesta implementação. Não instale Proot nem rode `scripts/termux-update.sh` para atualizar o servidor integrado.

## Preparação — Termux e Debian

O método recomendado para este backend é Debian em `proot-distro`, em vez de tentar compilar todas as dependências Python diretamente para Android. Isso não requer root nem desbloqueio do bootloader.

1. Instale/abra Termux de uma fonte oficial mantida pelo projeto (F-Droid ou GitHub; não misture APKs de fontes diferentes).
2. No shell do Termux, instale o ambiente Linux:

   ```sh
   pkg update -y
   pkg install proot-distro git -y
   proot-distro install debian
   proot-distro login debian
   ```

3. Já dentro do Debian, instale o Git e clone o servidor do GitHub:

   ```sh
   apt update
   apt install -y git
   git clone --depth 1 --branch arena/2d0bf311-victor-alexandre https://github.com/vitor120956-max/Victor-Alexandre-.git ~/JARVIS
   cd ~/JARVIS
   bash scripts/termux-install.sh
   ```

   O instalador mostra uma confirmação antes de instalar as dependências e verifica se o backend importa. A instalação pode falhar ou consumir bastante armazenamento/rede; não ignore erros nem instale binários aleatórios. O suporte completo ainda precisa ser ensaiado no dispositivo. O branch acima é o branch de trabalho atual; depois que estas alterações forem incorporadas a `main`, use `--branch main`.

4. Para puxar alterações publicadas no mesmo branch, pare primeiro o servidor e rode:

   ```sh
   cd ~/JARVIS
   bash scripts/termux-update.sh
   ```

   O atualizador só aceita `git pull --ff-only` e para se houver alterações locais, para não descartá-las. Depois inicie o backend novamente:

   ```sh
   bash scripts/termux-start.sh
   ```

   Deixe essa sessão aberta. A mensagem do Uvicorn deve mostrar `127.0.0.1:8001`. Para encerrar, use `Ctrl+C`.

5. No APK integrado, escolha **SERVIDOR → Conectar**, informe `http://127.0.0.1:8001` para usar o backend Termux; **Iniciar neste app** volta ao backend embutido em `8000`. Se a tela mostrar `192.168...`, esse é um IP de outro aparelho e não serve como loopback deste telefone.

## Recuperação depois de desinstalar

A desinstalação apaga preferências privadas do Android, inclusive qualquer URL personalizada. O servidor integrado está no APK; após reinstalar, inicie-o em **Iniciar neste app**. O Termux e o clone Git são dados separados e não são apagados por remover o JARVIS. Para usar Termux novamente, inicie o script e conecte em `http://127.0.0.1:8001`.

## Diagnóstico

- `ERR_CONNECTION_ABORTED` ou página indisponível em `127.0.0.1:8001`: confira se o comando de início está rodando no Termux/Debian e se o Uvicorn não encerrou com erro.
- Se o APK mostra **Servidor neste app** mas a WebView pede segredo do Termux, não digite o segredo: o APK integrado deve validar seu próprio token privado e criar a sessão automaticamente. A porta `8000` aberta, sozinha, não prova qual processo respondeu; a correção publicada na 0.105.25 valida `/api/auth/status` antes de carregar a WebView. O primeiro teste no Galaxy A34 falhou no gate de prontidão; o diagnóstico e a remoção do app `JARVIS (teste)` mostraram conflito na porta 8000 entre as variantes, que têm tokens diferentes. Após remover Test, o servidor estável voltou. A 0.105.27 mantém essa autenticação e separa Debug/Test na porta 18000 e Release na 8000. A 0.105.28 preserva a entrada `CAMCORDER` solicitada explicitamente para voz e a escuta contínua, sem interromper por silêncio; o reconhecimento no aparelho ainda precisa ser confirmado fisicamente.
- A porta integrada `8000` não valida a instalação: confira a notificação do servidor e o aviso do app; feche outro backend que possa ocupar a porta e tente **Iniciar neste app**. O diagnóstico no aparelho continua necessário se persistir.
- Para o Termux, conecte manualmente ao endereço `http://127.0.0.1:8001`; **Iniciar neste app** sempre seleciona o backend embutido.
- Falha em `pip install`: guarde o texto do erro; não é possível concluir compatibilidade Termux apenas porque o APK compilou.
- Não aparecem memórias/arquivos que estavam no PC/Drive: são dados distintos. O backend do telefone tem seu próprio `storage/`; a sincronização/migração precisa ser configurada e testada separadamente.
