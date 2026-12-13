# Continuidade do JARVIS Android

**Registro técnico para retomar o trabalho sem depender do histórico do chat.** Não guardar senhas, tokens, keystore, dados de usuário ou capturas de tela neste documento.

## Estado atual

- Repositório: `vitor120956-max/Victor-Alexandre-` (público).
- Branch ativa: `arena/cb946edc-victor-alexandre`.
- HEAD conhecido ao criar esta nota: `2ff0ef9` (`Document Android project continuity and updater decisions`), após `71ea1d7` (`Fix stale catalog counts and regression index`) e `d99eeee` (`Add explicit Android conversation archive flow`). Todos foram enviados para a branch. Confirmar `git status` e `HEAD` antes de continuar.
- Não há PR, merge nem deploy no Vercel.
- Android: `applicationId com.vitoralexandre.jarvis`, `minSdk 33`, `targetSdk 35`, `versionCode 3`, `versionName 0.105.5-drive-memory-preview`.
- O workflow `.github/workflows/build-android-apk.yml` ainda compila `assembleDebug`; não configura nem preserva uma chave de assinatura. Não existe release GitHub no momento.

## Funções já implementadas

### Sessão Android de Acessibilidade

O JARVIS Android é o próprio app, não um app auxiliar. A leitura/interação é iniciada manualmente pelo dono, tem limite de cinco minutos, encerra ao sair do app escolhido e não captura pixels, screenshots ou vídeo. O app só pode ler os textos e controles que o aplicativo aberto expõe à árvore de Acessibilidade.

O fluxo de histórico parte de uma conversa aberta e escolhida pelo usuário. Limita a leitura a 80 telas e 20.000 caracteres, não consulta banco de dados, anexos, conversas ocultas, outros chats ou contatos em segundo plano. O título visível é uma sugestão para conferir.

### Arquivo de conversa no Drive sincronizado

- O Android exige pedido e confirmação explícitos antes de enviar a transcrição ao servidor local.
- O servidor grava um `.txt` em `Conversas`, dentro da pasta local sincronizada pelo Google Drive; não usa OAuth no APK, não cria compartilhamentos e não envia o texto a uma IA.
- O nome segue `conversa_<slug-do-título>_<UUID-completo>.txt`.
- Há repetição idempotente por `requestId`, limite de 20.000 caracteres e lembrete de revisão após 30 dias. O lembrete não apaga arquivos.
- O arquivo herda as permissões da pasta no Drive. HTTP na rede local não criptografa o texto; a interface e o README recomendam Wi-Fi confiável.
- Decisão confirmada pelo dono: manter a máscara heurística atual. Linhas com rótulos explícitos de credenciais e números de cartão que passam no teste de Luhn são ocultados no arquivo; a heurística pode falhar. Telefone e informações bancárias não secretas podem permanecer. O teste comprova que a linha marcada e o cartão de exemplo são ocultados, enquanto telefone e agência/conta permanecem.
- A extração de nomes, telefones, datas, fatos e dados bancários para perfil não está implementada; itens futuros exigem confirmação individual. Senhas, PINs, CVV e códigos de acesso não devem ser tratados como memórias sugeridas.

## Validação já feita

- `./.venv/bin/python -m pytest server/tests -q`: passou integralmente após corrigir as expectativas de catálogo e os documentos de regressão. Permaneceram apenas avisos de depreciação de Starlette/httpx e Pillow.
- Testes focados de gravação/rota, catálogo, manifesto, selo de versão e índice de regressão: 32 passaram.
- `scripts/gerar-manifesto.py --conferir`: manifesto sincronizado com 846 arquivos.
- `py_compile`, análise sintática dos dois arquivos Java com `javalang` e parse dos XMLs passaram. A análise Java não substitui build Android.
- GitHub Actions executou com sucesso o build Android e o upload do artefato no run [49127737735](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49127737735), para o commit `d99eeee`. O commit posterior `71ea1d7` altera documentação/testes/contagens, não o código Android.
- O APK do Actions não foi baixado para o workspace: a transferência do armazenamento de artefatos terminou em EOF. O artefato `jarvis-android-debug-apk` permanece acessível pela página do run.
- Ainda não houve validação física da gravação no Galaxy A34 5G com Android 16 nem confirmação de instalação da APK mais recente.

## Falhas encontradas e resolução

1. Build inicial de acessibilidade, commit `b2eede6`, falhou no run `49064259709`; ajuste de inicialização em `66ba3d1` passou no run `49064318237`; bump de `versionCode` em `3687afc` passou no run `49064447187`.
2. Uma execução completa anterior do pytest reportou 24 falhas: testes esperavam 381 skills, embora a API listasse 382; `manifest.json` estava desatualizado; os selos dos `.bat` diziam 0.105.0, enquanto `package.json` dizia 0.105.3; e a tabela `docs/TESTES.md` não citava regressões de 0.105.1–0.105.3. Isso foi corrigido em `71ea1d7`, incluindo o validador de testes para aceitar arquivos Vitest `.test.ts`; a suíte completa passou depois.
3. `gh workflow run` manual foi recusado com HTTP 403; o push do commit Android havia acionado um build automático que passou.
4. `gh run download` do artefato terminou em EOF ao acessar o host do armazenamento do GitHub Actions. O run e o upload foram concluídos; só a cópia para o sandbox falhou.
5. A consulta `gh secret list` também retornou HTTP 403. A integração GitHub atual permite `git push`, mas não permite administrar/listar Actions Secrets.

## Novo pedido: atualizações in-place do APK

O dono pediu que, ao abrir o app, o JARVIS verifique se há versão nova, pergunte se quer atualizar e, após “Sim”, abra o instalador Android para confirmar “Instalar”. Ele aceita que o instalador do sistema mostre a confirmação; não deve haver instalação silenciosa.

Decisões autorizadas pelo dono:

- Usar GitHub Releases públicos como fonte do APK.
- Gerar uma chave Android permanente e guardá-la em GitHub Actions Secrets, sem colocá-la no Git.
- Aceitar uma última migração com instalação limpa para mudar da assinatura atual para uma assinatura estável. Essa migração pode apagar preferências locais, inclusive o endereço do servidor; avisar antes e não fingir que a APK atual pode ser atualizada por cima.
- Depois da migração, usar o mesmo `applicationId`, a mesma assinatura permanente e um `versionCode` sempre crescente. O Android só aceita atualização in-place com identidade e assinatura compatíveis; o instalador do sistema ainda pede confirmação.

Estado/bloqueios desta etapa:

- O verificador, downloader, validação SHA-256, diálogo de atualização, instalador e pipeline de Releases ainda não foram implementados.
- A API atual recusou acesso a Actions Secrets com 403. Não pedir ao dono senha, token ou código de autenticação no chat. Para armazenar a chave conforme autorizado, o dono precisa reconectar GitHub no Arena com permissões para administrar secrets de Actions; depois confirmar `gh secret list`/`gh secret set` funciona. Se isso não puder ser habilitado, preparar o workflow e instruções para o dono configurar os secrets na interface do GitHub, sem solicitar valores em chat.
- A release pública ainda não existe. O primeiro APK assinado estável deve incrementar o `versionCode` e trazer um manifesto de atualização (versão, URL do APK e SHA-256). O app deve validar HTTPS, pacote, versão e hash antes de abrir o Package Installer.

## Vercel e registro persistente

O dono pediu para guardar o histórico do projeto no Vercel para continuidade. A integração Vercel disponível nesta sessão só oferece operações de projetos, domínios, variáveis, deployments e atividade — não oferece notas/documentos/arquivos. A instrução permanente desta branch também proíbe deploy no Vercel. Portanto, não criar deployment nem guardar dados em variável de ambiente como substituto de documentação. Este arquivo, no repositório Git, é o registro persistente desta trilha; para continuá-la, ler esta nota e `android/README.md`, verificar a branch e o estado do Git.

## Restrições para continuação

- Trabalhar apenas em `arena/cb946edc-victor-alexandre`; commits e pushes nessa branch estão autorizados. Não abrir PR, fazer merge nem deploy no Vercel.
- Não exigir Android Studio, JDK ou SDK local no PC do dono; usar CI remota.
- Não recomendar app auxiliar, root ou ADB.
- Não solicitar senha, token, código de 2FA ou credenciais do Google pelo chat.
- Não pedir prints/gravações nem transcrição manual. Se o dono compartilhar captura, recomendar ocultar identificadores pessoais.
- Não testar com credenciais reais; usar dados sintéticos para verificar máscaras.
