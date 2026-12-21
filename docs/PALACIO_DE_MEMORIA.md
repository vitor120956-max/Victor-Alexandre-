# Palácio de memória do JARVIS

Registro operacional compartilhado: o agente que mantém este repositório lê este arquivo antes de mexer no código; o JARVIS também recebe a regra de voz como memória recuperável no app. Atualize este registro quando um teste real confirmar uma mudança ou quando uma decisão de escopo mudar. Não transforme hipótese em fato.

## Sala da voz — captura na tela inicial

### Fatos confirmados no repositório

- O botão verde da tela inicial usa `src/hooks/useSpeechInput.ts`; a interface e os estados de captura ficam em `src/components/CommandCenter.tsx`.
- O caminho Android nativo passa por `android/app/src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java`.
- O commit `47e51ce7da6d1490f043ea4628e237ca97c89bc5` mantém a captura visualmente ativa entre tentativas após silêncio, reconhecedor ocupado ou erro recuperável. O build Android desse commit passou no run [50646925532](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50646925532).
- Build e testes aprovados comprovam compilação e testes automatizados, **não** comprovam que o aparelho esteja captando ou transcrevendo fala.
- **Novo teste físico relatado em 2026-12-20, 21:25:** o usuário informou que a tela inicial continua “escutando” e não aceita o comando. Nas capturas `Screenshot_20261220_212508_JARVIS.jpg` e `Screenshot_20261220_212511_JARVIS.jpg`, a UI mostra sessão de captação ativa, `CAMCORDER` solicitado, reconhecimento offline no aparelho e “Android não informou a rota física”. O medidor está vazio ou mostra barras curtas abaixo do limiar atual de 2%; não há transcrição parcial/final visível. Isso confirma falha funcional, mas não identifica se o gargalo é rota, nível de entrada, serviço offline ou pipe PCM.
- **Prevenção/diagnóstico em desenvolvimento nesta branch:** a captura nativa termina com erro explícito se não detectar pico PCM de 2% em 12 s; a UI descreve o caso como sinal baixo/ausente, em vez de prometer que está ouvindo. Não muda a fonte CAMCORDER, não introduz serviço de nuvem e não submete qualquer texto. Testes automatizados, build Android Debug e validação física ainda são necessários; não marcar como resolvido até confirmar entrada e transcrição no aparelho.

### Trilha histórica — comparar antes de mexer

- `NOVO-0.103.1.md` descreve a rota do reconhecimento do navegador e declara que ela não foi testada no Galaxy A34. Não é prova de que o microfone tenha funcionado ali.
- `NOVO-0.105.1.md` documenta vídeos em que a transcrição parcial (“Boa noite, Jarvis”) apareceu antes do erro do reconhecedor. Esse é o último indício registrado de texto chegando à interface; não confirma resultado final ou envio.
- `0.105.24` mantém a cadeia Android nativa CAMCORDER → PCM → reconhecedor offline, mas acrescenta estado e retry na tela inicial (`CommandCenter.tsx`, linhas 16–65 e 77–119 naquele commit). O retry não deve ser confundido com a captura em si.
- Caminho que deve ser preservado enquanto se investiga: `CommandCenter` → `useSpeechInput` → `NativeVoiceBridge` → `AudioRecord`/pipe → `SpeechRecognizer` → parcial/final/erro → callback da interface. Compare esse caminho com as versões antigas antes de trocar de reconhecedor ou fonte de áudio.
- O commit `3409a73` moveu a liberação local para antes da emissão do resultado/erro (`NativeVoiceBridge.java`, linhas 545–546 e 597–603 naquele commit). Isso evita iniciar o retry antes do cleanup local, mas não é um acknowledgement explícito do serviço Android de que terminou.
- Histórico detalhado de APKs, runs, ZIPs e linhas de fonte: [`docs/REGISTRO_APKS.md`](REGISTRO_APKS.md). Cada build Android futura deve anexar um `APK_CHANGELOG.md` no ZIP com o intervalo desde o último APK aprovado.

### Invariantes — não quebrar ao tentar corrigir

1. Não mostrar “Estou ouvindo” como prova de sinal do microfone ou de transcrição. Diferenciar estado da sessão, nível de áudio, texto parcial/final e espera de retry.
2. Não chamar `start` de novo enquanto a sessão nativa anterior ainda não tiver sido liberada de verdade. **350 ms é apenas uma heurística**, nunca prova de encerramento; usar o evento/acknowledgement de término real.
3. Retry após silêncio, ocupação ou erro recuperável deve parar imediatamente quando o usuário desliga a captura, navega para fora ou quando ocorre cancelamento/falha terminal. Verificar também tentativas já agendadas e eventos tardios da sessão anterior.
4. Não descartar uma transcrição parcial silenciosamente nem enviá-la como se fosse final. Manter a confirmação aberta conforme o fluxo existente.
5. Escopo desta correção: captura e diagnóstico da tela inicial. **Não alterar** envio de mensagem por voz, dupla confirmação nem edição de rascunho.
6. Não contornar a seleção de assistente do sistema nem listas/restrições Samsung.

### Checklist de diagnóstico antes de mudar o retry

- [ ] Seguir no código o `start` → callbacks nativos → `release/stop` → evento de sessão encerrada → próximo `start`; provar a ordem de término, não inferi-la pelo timeout.
- [ ] Verificar que silêncio, `busy`, erro recuperável, cancelamento, sucesso e erro terminal têm transições distintas e limpam timers/refs corretos.
- [ ] Confirmar que evento tardio de uma tentativa antiga não altera a tentativa atual nem agenda outro retry.
- [ ] Exercitar testes automatizados para silêncio/ocupação/cancelamento e confirmar que a captura não fica presa em “ouvindo”.
- [ ] Testar no aparelho: permissão, medidor de áudio, rota/dispositivo, texto parcial e final; registrar Android/modelo, resultado e log diagnóstico sem dados sensíveis.
- [ ] Só marcar a falha resolvida depois que o usuário confirmar a captação/transcrição no aparelho.

## Sala do APK — instalação e atualização de `JARVIS (teste)`

### Observação e diagnóstico

- Screenshot recebido: Android tentou instalar `app-full-debug.apk`, mostrou `JARVIS (teste)` e devolveu apenas “App não instalado”. A imagem não contém o código detalhado de falha do Package Installer.
- Confirmado no projeto: `android/app/build.gradle` configura `applicationIdSuffix '.test'` no tipo `debug` (linhas 87–91) para instalar a variante de teste lado a lado. Esse tipo não define uma chave de assinatura persistente própria; o Gradle usa a debug keystore do runner.
- Hipótese principal, ainda não confirmada no aparelho: cada runner limpo do GitHub Actions gera sua própria debug keystore. Se já existir outro `com.vitoralexandre.jarvis.test` assinado por uma chave diferente, o Android rejeita a atualização com uma mensagem genérica. Build aprovado não verifica a compatibilidade de assinatura.
- A release estável é uma identidade de pacote/assinatura diferente e usa outro segredo PKCS#12. Não copiar a chave release para o build de teste nem colocar qualquer keystore/senha no Git, no APK, em `.env` enviado ou no chat.

### Transição segura

1. **Não desinstalar ainda** se os dados locais do `JARVIS (teste)` forem importantes. O app oferece exportação de WorkspaceBackup (tarefas/notas/conversas/preferências), mas a interface atual não oferece importação/restauração desse backup; exportar guarda uma cópia, não garante que ela possa ser restaurada. Também pode não incluir dados do backend Android ou preferências do sistema.
2. Para confirmar causa com ADB, executar `adb install -r app-full-debug.apk`; `INSTALL_FAILED_UPDATE_INCOMPATIBLE` aponta conflito de assinatura. Sem log detalhado, tratar a causa como provável, não como certa.
3. Implementar e testar uma restauração segura do backup exportado **antes de recomendar desinstalação**, para não deixar o usuário sem caminho para recuperar os dados locais.
4. Gerar uma chave **dedicada e estável para teste** fora do repositório e configurar seus valores apenas como GitHub Actions Secrets, por exemplo `ANDROID_TEST_KEYSTORE_BASE64` e `ANDROID_TEST_KEYSTORE_PASSWORD`. O workflow de Debug deve assinar sempre com essa mesma chave e falhar claramente se ela não estiver configurada, em vez de publicar um APK que não atualiza instalações anteriores.
5. A chave nova não consegue atualizar uma instalação assinada pela chave efêmera antiga. Para uma migração única, é necessário recuperar exatamente a chave antiga (se existir) ou restaurar os dados exportados, desinstalar a variante de teste antiga e instalar a primeira APK assinada pela chave estável. Depois disso, builds com a chave estável podem atualizar por cima.
6. Confirmar no aparelho uma atualização da versão assinada pela chave estável para a seguinte antes de registrar a falha como resolvida.

### Publicação da versão estável atual — concluída

- O usuário autorizou a publicação mais recente. Foi publicada a versão Android `0.105.24-auto-update`, code 105024, tag `android-v0.105.24-auto-update`, release pública não-prerelease: https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.24-auto-update.
- Run [50655211209](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50655211209) passou integralmente: assinatura/compilação Release, validação de package/version nas duas variantes, continuidade do certificado com a APK estável anterior, geração do manifesto e publicação da release e do canal `android-latest`.
- APK completa: `jarvis-android.apk`, SHA-256 `8507b31ec6e160b0071d6744b3fa3c16b221e0541f24210afbc47a1fdf41a8b3`. Variante BankSafe: `jarvis-android-banksafe.apk`, SHA-256 `a1aef9a669063519c6da1b9da5a3124492ceed72d46c82ce869a9c2523f371c7`. Manifesto publicado nos dois canais, 244 bytes, SHA-256 `b1c9a445a35eac2ceed85c465ccc15a1c3e5fee2e000ffca43ec307f19ff3e1e`; valores gerados pelo workflow: package `com.vitoralexandre.jarvis`, code 105024, version `0.105.24-auto-update`, tag acima, hash da APK completa.
- O gate de continuidade impediu os dois primeiros runs (50654530870, 50654838686) de publicar; ao invocar explicitamente `$ANDROID_HOME/build-tools/35.0.0/apksigner`, o run final concluiu as verificações. A hipótese de PATH da ferramenta foi consistente com o resultado, porém os logs dos dois runs falhos não puderam ser baixados (EOF), então a causa específica permanece inferência, não fato confirmado.
- Commits publicados na branch `arena/2d0bf311-victor-alexandre`: `a613b9a`, `c2c810f`, `a41ea05`, `fdb71be`. PR #4 permanece aberto. As builds Debug passaram; a build do commit `fdb71be` é run [50655586260](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50655586260), ZIP [17377963406](https://api.github.com/repos/vitor120956-max/Victor-Alexandre-/actions/artifacts/17377963406/zip). Runs/ZIPs anteriores e escopo estão em `docs/REGISTRO_APKS.md`.
- Instalação segura: usuário está com `JARVIS (teste)` (`.test`). Não desinstalar antes de instalar e verificar a estável; os pacotes são distintos e podem coexistir. Dados do teste não migram automaticamente. A interface atual exporta backup, mas não oferece restauração; não prometer recuperação.

### Correção publicada — o sintoma foi observado na estável 0.105.24

- O usuário confirmou que abriu a **versão estável 0.105.24**, escolheu **Iniciar neste app** e permaneceu na mesma tela. Repetir essa tentativa não resolveu; não pedir que repita como se fosse novo.
- Screenshots: barra nativa mostra **“Servidor neste app”**, enquanto a WebView mostra **“Acesso a esta instalação”** e campo para segredo Termux. Não há token visível; nunca pedir nem compartilhar segredo.
- `InstallationAuthGate.tsx` abre o formulário quando `/api/auth/status` informa `required=true` e `authenticated=false`. Código anterior do `MainActivity` rotulava o servidor como integrado apenas por uma conexão TCP à porta 8000, sem provar que o processo naquela porta era o backend desta instalação. Isso é uma lacuna confirmada; não prova que foi a causa real neste telefone.
- Correção em `MainActivity.java`, publicada na 0.105.25: antes de exibir **Servidor neste app** ou carregar a WebView, consultar `/api/auth/status` com o token privado no header `X-Jarvis-Installation-Token` e exigir `required && authenticated`; confirmar que o cookie HttpOnly `jarvis_install` foi armazenado. Se autenticação/cookie falhar, não carregar a página que pede o segredo do Termux e mostrar orientação segura. O segredo nunca é logado.
- Adicionados contratos estáticos Android e teste que confirma o header nativo autenticando `/api/auth/status`. A suíte completa `server/tests` passou após corrigir o selo do `.bat` e regenerar o manifesto. Os 618 testes web também passaram. Permanecem apenas avisos de depreciação de Starlette/Pillow. O build Android Debug/unsigned release do patch passou no GitHub Actions run [50665636510](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50665636510); ainda falta instalar/testar no aparelho, pois build não prova comportamento físico.
- `package.json`, `package-lock.json` e `web-dist/versao.json` estão em `0.105.26` (versionCode 105026). A release estável assinada [0.105.26](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.26-auto-update) foi publicada no run [50675429700](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50675429700); o canal `android-latest` foi atualizado e a continuidade da assinatura foi aprovada. Não limpar armazenamento nem informar segredo. A 0.105.25 falhou e a primeira tentativa na 0.105.26 mostrou `token_recusado`; após remover `JARVIS (teste)`, o usuário abriu a estável e o servidor voltou, identificando o conflito de porta registrado abaixo.
- **Teste físico negativo — 2026-12-20:** depois de atualizar da 0.105.24 para 0.105.25, o JARVIS abriu com área WebView preta e estado nativo `Servidor iniciando…`; depois de nova tentativa, mostrou `Servidor local não validado` e toast: “A porta local não confirmou a sessão privada deste JARVIS. Não informe o segredo do Termux…”. Capturas recebidas: `/tmp/arena-coding-uploads/Screenshot_20261220_162139_JARVIS.jpg` e `/tmp/arena-coding-uploads/Screenshot_20261220_165926_JARVIS.jpg`. Usuário confirmou que tem Termux instalado, mas não o usa, e esclareceu que não viu uma notificação persistente; recebeu apenas o aviso/toast mostrado na captura. Isso **descarta o uso deliberado do Termux**, mas não prova que a porta 8000 esteja livre. Fato confirmado no primeiro teste: o gate `/api/auth/status` não confirmou a identidade/sessão em até 45 s, então corretamente bloqueou a WebView. Naquele momento, a causa era desconhecida; o teste posterior ao remover `JARVIS (teste)` identificou conflito entre variantes na porta 8000, detalhado abaixo. Revisado o alinhamento do caminho nativo e Python para `storage/installation-token.txt`; coincide no código. `server.app` importou em um venv Linux com o conjunto exato de dependências do Gradle Android, mas isso não reproduz Chaquopy nem confirma a execução no aparelho. Diagnóstico nativo publicado na 0.105.26 em `MainActivity.java`: classifica sem segredo falhas de conexão, timeout, HTTP, autenticação desabilitada, token recusado e resposta inválida; tenta novamente durante a janela de 45 s mesmo se o arquivo do token ainda estiver sendo criado; mostra diálogo com categoria e opção de retry. Não enfraquece autenticação nem carrega WebView em falha. Candidata no commit `dadf723dce3835bd71580d7435e5b48297f32ef4`: 19 testes direcionados Android/auth/versão/manifesto passaram, `npm run test:web` passou com 618 testes e `npm run build:embutido` passou; build Android Debug passou no run [50675162574](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50675162574). Release assinada [0.105.26](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.26-auto-update) foi publicada no run [50675429700](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50675429700), incluindo atualização do canal `android-latest`. A primeira tentativa física da 0.105.26 mostrou categoria `token_recusado`; a remoção de `JARVIS (teste)` fez o servidor estável voltar, conforme relato do usuário abaixo. Não pedir para digitar token, não limpar armazenamento, não desinstalar.

- **Seguimento físico da 0.105.26 — 2026-12-20 21:16:** a captura `/tmp/arena-coding-uploads/Screenshot_20261220_211635_JARVIS.jpg` mostra o novo diálogo: “Um backend respondeu, mas não reconheceu a sessão privada desta instalação.” O rótulo vem do caso HTTP 200 com `required=true` e `authenticated=false` em `/api/auth/status`: um backend JARVIS respondeu, mas não aceitou o token desta instalação. Não pediu nem expôs segredo.
- **Causa identificada por teste do usuário:** o usuário informou que desinstalou `JARVIS (teste)`, abriu a instalação estável em uso e “ele voltou” (o servidor/app voltou a funcionar). As duas variantes têm application IDs/diretórios privados distintos, portanto tokens distintos, mas ambas usavam `127.0.0.1:8000`. O serviço da variante Test podia responder nessa porta com seu próprio token; a estável o identificava como outro backend e bloqueava a WebView. A remoção da variante Test encerrou o processo concorrente e liberou a porta, consistente com o retorno do app. Isso confirma com alta confiança conflito de porta entre Test e estável, não segredo Termux. Prevenção implementada e validada no CI: Debug/Test usa `127.0.0.1:18000`, Release estável mantém `127.0.0.1:8000`; o serviço Android passa a porta explicitamente ao bootstrap Python. O teste de contrato passou; build Android Debug passou no run [50700774196](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50700774196). A stable 0.105.26 não precisa de nova instalação para continuar funcionando; o app Test só deve ser reinstalado depois de obter essa build Debug corrigida.

### Atualização automática segura que já existe

- O pedido para não baixar APK manualmente e atualizar ao abrir já tem uma implementação: `MainActivity.java` linhas 640–644 e 887–901 chamam `AppUpdater.verificarAoAbrir()` no `onResume`.
- `AppUpdater.java` linhas 45–110 consulta o manifesto HTTPS de `android-latest`, compara pacote e `versionCode` e valida a tag/versão/SHA-256. Linhas 142–156 perguntam se deve baixar; linhas 188–245 baixam, validam integridade, pacote, versão e assinatura; depois entregam a instalação ao instalador Android. O Android ainda exige confirmação de instalação.
- A release pública atual é `android-v0.105.26-auto-update` com `jarvis-android.apk`; o manifesto `android-update.json` no canal `android-latest` foi atualizado e aponta para ela. Release: https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.26-auto-update.
- Isso mantém o app/dados ao atualizar **se** pacote e assinatura forem iguais. Não é auto-modificação silenciosa; a substituição do APK continua sob controle do Android.
- O `app-full-debug.apk` mostrado no screenshot não é o canal de atualização: Gradle adiciona `.test` ao `applicationId` (build.gradle linha 90), enquanto a release estável usa `com.vitoralexandre.jarvis`. Portanto a instalação `JARVIS (teste)` não recebe esse manifesto/atualização e builds Debug de CI podem ter assinaturas diferentes.
- Caminho recomendado para parar de baixar APK manualmente: usar a instalação estável assinada; depois disso o próprio app verifica ao abrir, pede autorização para baixar e abre o instalador do sistema. A transição de `JARVIS (teste)` para a versão estável troca a identidade do pacote; não preserva automaticamente os dados do teste. Se os dados forem importantes, implementar/testar restauração antes de desinstalar ou migrar.
- Atualizar apenas HTML/JS pode ser feito separadamente, mas seria outro mecanismo de distribuição de código e não substitui a atualização do Android nativo. Não adicionar esse mecanismo agora: o APK updater já cobre o caso pedido com validação de pacote, assinatura e hash.

### Regra de registro contínuo

Toda mudança, build, diagnóstico, hipótese não confirmada e resultado de teste que afete este projeto deve ser anotado neste Palácio ou em [`docs/REGISTRO_APKS.md`](REGISTRO_APKS.md), com commit/run, caminhos e linhas quando houver código. Nunca registrar valores de segredos.

## Limites de memória do app

- Notas do usuário ficam em `localStorage` (`jarvis:notes:v1`); não são automaticamente compartilhadas entre navegador, instalação Android ou sessões do agente.
- A memória de projeto abaixo é adicionada uma única vez às notas existentes, sem substituir ou apagar notas do usuário. Pode ser removida pelo usuário depois da migração.
- Notas só são enviadas à IA externa se a opção existente de compartilhamento de contexto estiver habilitada. Não incluir segredos ou dados privados nesta memória.

## Como atualizar este palácio

Acrescente apenas fatos úteis em sessões futuras: problema observado, causa confirmada, correção/commit, validações e o que ainda falta. Se o aparelho confirmar que funciona, atualize o estado aberto acima e anote as condições do teste. Se uma regressão reaparecer, registre o sintoma e o teste que a impede — não apenas a aparência desejada.
