# Palácio de memória do JARVIS

Registro operacional compartilhado: o agente que mantém este repositório lê este arquivo antes de mexer no código; o JARVIS também recebe a regra de voz como memória recuperável no app. Atualize este registro quando um teste real confirmar uma mudança ou quando uma decisão de escopo mudar. Não transforme hipótese em fato.

## Sala da voz — captura na tela inicial

### Fatos confirmados no repositório

- O botão verde da tela inicial usa `src/hooks/useSpeechInput.ts`; a interface e os estados de captura ficam em `src/components/CommandCenter.tsx`.
- O caminho Android nativo passa por `android/app/src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java`.
- O commit `47e51ce7da6d1490f043ea4628e237ca97c89bc5` mantém a captura visualmente ativa entre tentativas após silêncio, reconhecedor ocupado ou erro recuperável. O build Android desse commit passou no run [50646925532](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50646925532).
- Build e testes aprovados comprovam compilação e testes automatizados, **não** comprovam que o aparelho esteja captando ou transcrevendo fala.
- No último relato conhecido, o usuário disse que o botão ainda não funcionava apesar de mostrar “Estou ouvindo”. Portanto, a falha funcional continua aberta até confirmação em aparelho real.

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

### Publicação da versão estável atual — estado e salvaguardas

- O usuário autorizou explicitamente publicar a versão mais recente; autorização não está pendente.
- A preparação local mira o `package.json` atual (`0.105.24`), com versão Android estável `0.105.24-auto-update`, `versionCode` calculado pelo mesmo esquema do Gradle e tag `android-v0.105.24-auto-update`. Preparação não significa release publicada.
- `.github/workflows/release-android-apk.yml` recebeu uma rota manual com confirmação `PUBLICAR`, mantém a rota de tag existente e usa versão/identidade do Gradle derivadas de `package.json`. Antes de publicação deve validar package/version em ambas variantes e igualdade do certificado de assinatura com o APK completo da release indicada em `android-latest`; qualquer falha interrompe o fluxo antes do upload.
- A execução requer os secrets de assinatura já configurados no GitHub Actions. `gh secret list` respondeu HTTP 403, sem revelar ou editar secrets. O run autorizado deve servir de verificação segura: falha na ausência dos secrets ou incompatibilidade do certificado não pode ser contornada com uma assinatura nova.
- Os runs 50654530870 e 50654838686 aceitaram os secrets, compilaram ambas APKs Release assinadas e passaram a validação de identidade/versão. Ambos falharam na checagem de continuidade antes de gerar manifesto/publicar. A leitura dos logs completos falhou com EOF; a causa ainda não está confirmada. O segundo run ficou nessa etapa por cerca de dois segundos.
- Uma possibilidade a verificar (não fato confirmado) é que `apksigner` não estivesse no PATH; `apkanalyzer` foi encontrado no passo anterior. O workflow agora invoca `$ANDROID_HOME/build-tools/35.0.0/apksigner` explicitamente e emite anotações seguras com causa/download ou fingerprints SHA-256. Nenhuma release nova foi publicada; não remover a proteção nem publicar assinatura divergente.
- Build Debug dos commits `a613b9ac435ebbf11c79617b83ce73d6a9aaa7d0` e `c2c810fb40870407f07ed1f3f08fe18b96e84c86` passou nos runs 50654527573 e 50654836977. ZIPs e alterações detalhados estão em `docs/REGISTRO_APKS.md`. São alterações do workflow/documentação, sem mudança de código funcional do app.
- Decisão de instalação: `JARVIS (teste)` usa o sufixo `.test`, estável não o substitui nem importa seus dados. Orientar instalar a estável sem remover a de teste; só considerar remoção depois de verificar a estável e resolver dados. Exportação disponível atualmente não tem restauração pela interface.

### Atualização automática segura que já existe

- O pedido para não baixar APK manualmente e atualizar ao abrir já tem uma implementação: `MainActivity.java` linhas 640–644 e 887–901 chamam `AppUpdater.verificarAoAbrir()` no `onResume`.
- `AppUpdater.java` linhas 45–110 consulta o manifesto HTTPS de `android-latest`, compara pacote e `versionCode` e valida a tag/versão/SHA-256. Linhas 142–156 perguntam se deve baixar; linhas 188–245 baixam, validam integridade, pacote, versão e assinatura; depois entregam a instalação ao instalador Android. O Android ainda exige confirmação de instalação.
- No momento desta verificação há uma release pública com `jarvis-android.apk` (`android-v0.105.22-auto-update`) e o manifesto `android-update.json` no canal `android-latest`.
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
