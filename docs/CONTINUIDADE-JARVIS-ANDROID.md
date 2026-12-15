# Continuidade do JARVIS Android

**Registro técnico para retomar o trabalho sem depender do histórico do chat.** Não guardar senhas, tokens, keystore, dados de usuário ou capturas de tela neste documento.

## Estado atual

- Repositório: `vitor120956-max/Victor-Alexandre-` (público).
- Branch ativa: `arena/cb946edc-victor-alexandre`.
- HEAD ao iniciar a implementação do atualizador: `30c1c82` (`Link Android continuity notes from README`), após `2ff0ef9`, `71ea1d7` e `d99eeee`. Confirmar branch, `HEAD` e `git status` antes de continuar.
- Não há PR, merge nem deploy no Vercel.
- Android depois da implementação da saída nativa: `applicationId com.vitoralexandre.jarvis`, `minSdk 33`, `targetSdk 35`, `versionCode 8`, `versionName 0.105.10-auto-update` em preparação. A release estável publicada continua sendo `versionCode 6` / `0.105.8-auto-update` até validação da nova versão. A interface empacotada usa o bundle `web-dist` versão `0.105.6`.
- O workflow `.github/workflows/build-android-apk.yml` continua gerando APK de depuração apenas para CI; ele não deve ser usado para atualização por cima. O workflow `.github/workflows/release-android-apk.yml` publica releases assinadas para tags `android-v<versionName>`. A release estável `android-v0.105.8-auto-update` foi publicada com sucesso no run [49563680971](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49563680971), após corrigir a seleção do alias PKCS#12. Ela contém `jarvis-android.apk` (5.041.816 bytes) e `android-update.json`; a release está no endereço https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.8-auto-update. O canal `android-latest` também foi atualizado. O dono confirmou que o APK funciona no aparelho conectado ao servidor do PC; a voz atual é a voz feminina padrão que ele descreveu como “Alexa”. A seleção de uma voz masculina disponível e a ativação por “Jarvis”/“Ok, Jarvis” em segundo plano com interrupção durante a fala ainda não foram implementadas.
- Nova decisão aprovada pelo dono: três modos — celular autônomo com sync seletivo no Drive; celular→PC para ações Windows; PC→celular para notas/lembretes, alerta/toque, abertura de app/página e ações acessíveis como volume, rolagem, dividir/alternar apps e ações em apps (curtir, abrir comentários, salvar por meios oficiais e compartilhar). As ações que publicam/enviam/compartilham exigem confirmação no Android; respeitar bloqueios e limites de Acessibilidade/Android, sem automação invisível ou bypass de DRM. Escopo, limites e critérios em [`ANDROID-AUTONOMO-E-PC-COMPANHEIRO.md`](ANDROID-AUTONOMO-E-PC-COMPANHEIRO.md).
- Primeira etapa em andamento: preparar a interface web dentro do APK via `WebViewAssetLoader` e um task Gradle que copia só `index.html`, favicon e `web-dist/assets` para `build/generated` (não versionar saída Android gerada). Instalação nova começa em modo celular; instalação existente com servidor salvo permanece no modo PC para não interromper o uso. Alternar de PC para celular avisa que o `localStorage` é de outra origem e não migra os dados automaticamente. A interface local evita polling da API e mantém estado local; API Python, IA, Drive direto e ações remotas ainda não migraram. O build debug/unsigned passou no run [49571299280](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49571299280). A prévia assinada `android-preview-v0.105.9-auto-update` passou no run [49571962757](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49571962757), usa a mesma chave permanente, não altera `android-latest` e pode atualizar 0.105.8 por cima. O dono confirmou smoke test físico sem PC; isso valida carregamento da interface, não persistência após reinício, sync Drive nem funções que dependem do backend. A 0.105.10 (`versionCode 8`) ajusta o rótulo de conexão para identificar “Modo celular · local” em vez de “Modo navegador”. O build debug passou no run [49574171123](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49574171123) e a prévia assinada foi publicada com sucesso no run [49574553238](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49574553238), em https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-preview-v0.105.10-auto-update; não altera `android-latest`. O rótulo corrigido ainda não foi confirmado fisicamente. O workflow `preview-android-apk.yml` publica prévias assinadas sem atualizar o canal estável.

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

### Entrada e saída de voz (0.105.6)

- `NativeVoiceBridge` continua sendo a ponte de **entrada** (`AudioRecord`/`CAMCORDER` e `SpeechRecognizer`). O texto das capturas recentes foi digitado; não é evidência de reconhecimento.
- `NativeSpeechOutput` acrescenta uma ponte separada, `jarvisAndroidTts`, para `TextToSpeech` nativo do Android, com idioma `pt-BR` e eventos de início/fim/erro. O manifesto declara a consulta ao serviço TTS; nenhuma permissão de microfone nova é usada para falar.
- `AppContext` escolhe essa ponte no wrapper Android para o botão de teste e para respostas normais; fora do wrapper mantém `speechSynthesis` para navegadores compatíveis. O teste aguarda os callbacks e emite falha se o mecanismo não iniciar/aceitar português.
- A captura do usuário mostrou conversas por texto e a mensagem “Este navegador não tem voz”; não há teste físico novo da síntese. O run [49472029050](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49472029050) compilou debug/release com sucesso e publicou `jarvis-android-debug-apk` (artefato `16846533655`, válido por 30 dias); o APK não foi baixado para este ambiente. Próximo teste: atualizar/reiniciar o servidor do PC para a interface 0.105.6, instalar o APK do run, informar novamente o endereço do servidor se solicitado, abrir **Configurações → Voz e respostas → Testar a voz**, e só então ativar **Responder por voz** para testar uma resposta do chat. Isso valida apenas a saída; a entrada CAMCORDER continua sendo uma trilha separada.

## Validação já feita

- `./.venv/bin/python -m pytest server/tests -q`: passou integralmente após corrigir as expectativas de catálogo e os documentos de regressão. Permaneceram apenas avisos de depreciação de Starlette/httpx e Pillow.
- Testes focados de gravação/rota, catálogo, manifesto, selo de versão e índice de regressão: 32 passaram.
- `scripts/gerar-manifesto.py --conferir`: manifesto sincronizado com 850 arquivos no checkpoint mais recente.
- `py_compile` do backend, análise sintática dos três arquivos Java do app com `javalang`, parse dos XMLs Android, YAML e blocos shell dos dois workflows passaram. A análise Java não substitui build Android.
- A geração do manifesto de release foi simulada com APK sintética: pacote, `versionCode`, `versionName`, tag e SHA-256 saíram coerentes. O workflow de release assinado ainda não executou.
- O run [49132851078](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49132851078) passou: compilou `assembleDebug` e `assembleRelease` sem chave, e enviou o artefato de depuração. O APK de release desse teste é **sem assinatura estável** e não foi publicado.
- Também passou o build de depuração no run [49132697704](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49132697704), após habilitar a geração de `BuildConfig`.
- O download do artefato do Actions para o sandbox já falhou antes com EOF; não tentei baixar de novo. O APK continua acessível pela página do run.
- O fluxo novo ainda não foi testado num aparelho. Também não houve validação física recente no Galaxy A34 5G nem confirmação de instalação da APK mais recente.

## Falhas encontradas e resolução

1. Build inicial de acessibilidade, commit `b2eede6`, falhou no run `49064259709`; ajuste de inicialização em `66ba3d1` passou no run `49064318237`; bump de `versionCode` em `3687afc` passou no run `49064447187`.
2. Uma execução completa anterior do pytest reportou 24 falhas: testes esperavam 381 skills, embora a API listasse 382; `manifest.json` estava desatualizado; os selos dos `.bat` diziam 0.105.0, enquanto `package.json` dizia 0.105.3; e a tabela `docs/TESTES.md` não citava regressões de 0.105.1–0.105.3. Isso foi corrigido em `71ea1d7`, incluindo o validador de testes para aceitar arquivos Vitest `.test.ts`; a suíte completa passou depois.
3. `gh workflow run` manual foi recusado com HTTP 403; o push do commit Android havia acionado um build automático que passou.
4. `gh run download` do artefato terminou em EOF ao acessar o host do armazenamento do GitHub Actions. O run e o upload foram concluídos; só a cópia para o sandbox falhou.
5. A consulta `gh secret list` também retornou HTTP 403. A integração GitHub atual permite `git push`, mas não permite administrar/listar Actions Secrets.
6. O primeiro build do atualizador falhou nos runs `49132415032` e `49132586117`: `BuildConfig` não estava sendo gerado para o app e o compilador reportou referências ausentes em `AppUpdater.java`. Foi ativado `buildFeatures.buildConfig`; o run `49132697704` passou. O run `49132851078` também compilou as variantes debug e release sem assinatura, e enviou o artefato de depuração.
7. A tentativa inicial de release assinada no run `49561362523` falhou no `assembleRelease`: `No key with alias 'jarvis-release' found in keystore .../jarvis-release.p12`. Era incompatibilidade do alias fixo, não evidência de senha incorreta. A correção detecta exatamente uma entrada `PrivateKeyEntry` no PKCS#12 e define esse alias no Gradle. A nova tentativa foi concluída com sucesso no run [49563680971](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49563680971): APK assinada publicada na release `android-v0.105.8-auto-update`, com `versionCode 6` / `versionName 0.105.8-auto-update`, e canal `android-latest` atualizado. A tag `android-v0.105.7-auto-update` permanece histórica e não deve ser reutilizada. Ainda não houve instalação/teste físico.

## Novo pedido: atualizações in-place do APK

O dono pediu que, ao abrir o app, o JARVIS verifique se há versão nova, pergunte se quer atualizar e, após “Sim”, abra o instalador Android para confirmar “Instalar”. Ele aceita que o instalador do sistema mostre a confirmação; não deve haver instalação silenciosa.

Decisões autorizadas pelo dono:

- Usar GitHub Releases públicos como fonte do APK.
- Gerar uma chave Android permanente e guardá-la em GitHub Actions Secrets, sem colocá-la no Git.
- Aceitar uma última migração com instalação limpa para mudar da assinatura atual para uma assinatura estável. Essa migração pode apagar preferências locais, inclusive o endereço do servidor; avisar antes e não fingir que a APK atual pode ser atualizada por cima.
- Depois da migração, usar o mesmo `applicationId`, a mesma assinatura permanente e um `versionCode` sempre crescente. O Android só aceita atualização in-place com identidade e assinatura compatíveis; o instalador do sistema ainda pede confirmação.

Implementação atual (release assinada publicada; teste físico ainda pendente):

- `AppUpdater.java` consulta ao abrir o app o manifesto HTTPS fixo `releases/download/android-latest/android-update.json`; se `versionCode` for maior, pergunta antes de baixar.
- O app valida pacote, `versionCode`, tag permitida e SHA-256, confere a assinatura antes de usar `FileProvider` para abrir o instalador Android. Se necessário, pede permissão para instalar apps desconhecidos. O sistema ainda exige o toque em **Instalar**; não há instalação silenciosa.
- `.github/workflows/release-android-apk.yml` gera a APK assinada em tags `android-v<versionName>`, publica APK + manifesto versionado e atualiza a release `android-latest`. O manifesto fixa o pacote, versão, tag e SHA-256; o app constrói a URL do APK a partir da tag validada.
- `build.gradle` configura assinatura PKCS#12 somente quando recebe `ANDROID_KEYSTORE_PATH` e `ANDROID_KEYSTORE_PASSWORD`. Identifica exatamente um alias com entrada de chave privada no keystore e falha de forma explícita se houver zero ou mais de uma; o alias não precisa ser um secret. O workflow usa secrets `ANDROID_KEYSTORE_BASE64` e `ANDROID_KEYSTORE_PASSWORD`; o keystore temporário é apagado ao fim do job. Nenhuma chave deve entrar no Git.
- A primeira release assinada estável existe; o manifesto do canal `android-latest` aponta para ela. A APK de depuração do Actions não deve ser instalada como base para atualizações.
- A API de Actions Secrets continua recusando leitura pelo `gh` com 403. O dono gerou o PKCS#12 localmente e cadastrou `ANDROID_KEYSTORE_BASE64` e `ANDROID_KEYSTORE_PASSWORD` pela interface do GitHub; o workflow confirmou que ambos estão presentes. Não pedir nem registrar esses valores, senha ou códigos de autenticação no chat.
- O dono autorizou GitHub Releases públicas e aceitou uma última instalação limpa para migrar da assinatura de depuração para a chave estável. A migração apaga preferências locais, inclusive endereço do servidor; avisar antes. Depois dela, futuras versões precisam preservar package, assinatura e `versionCode` crescente.

## Vercel e registro persistente

O dono pediu para guardar o histórico do projeto no Vercel para continuidade. A integração Vercel disponível nesta sessão só oferece operações de projetos, domínios, variáveis, deployments e atividade — não oferece notas/documentos/arquivos. A instrução permanente desta branch também proíbe deploy no Vercel. Portanto, não criar deployment nem guardar dados em variável de ambiente como substituto de documentação. Este arquivo, no repositório Git, é o registro persistente desta trilha; para continuá-la, ler esta nota e `android/README.md`, verificar a branch e o estado do Git.

## Restrições para continuação

- Trabalhar apenas em `arena/cb946edc-victor-alexandre`; commits e pushes nessa branch estão autorizados. Não abrir PR, fazer merge nem deploy no Vercel.
- Não exigir Android Studio, JDK ou SDK local no PC do dono; usar CI remota.
- Não recomendar app auxiliar, root ou ADB.
- Não solicitar senha, token, código de 2FA ou credenciais do Google pelo chat.
- Não pedir prints/gravações nem transcrição manual. Se o dono compartilhar captura, recomendar ocultar identificadores pessoais.
- Não testar com credenciais reais; usar dados sintéticos para verificar máscaras.
