# JARVIS Android (prévia de voz local e acessibilidade)

> Estado, decisões de atualização e histórico de testes/falhas: [docs/CONTINUIDADE-JARVIS-ANDROID.md](../docs/CONTINUIDADE-JARVIS-ANDROID.md).

Este projeto é o próprio JARVIS dentro de uma WebView — **não é um app auxiliar**. A partir da versão em desenvolvimento 0.105.22, o APK também empacota o runtime Python, a API e a interface, podendo iniciar o servidor local no próprio processo/dispositivo, sem instalar Termux nem clonar o repositório. Também pode continuar conectando a um servidor externo escolhido pelo dono e acrescenta uma ponte nativa de voz.

### Fonte única da versão

`package.json` é a fonte canônica. O backend lê essa versão; `npm run build:embutido` grava a mesma no `web-dist/versao.json`; o Gradle lê o `package.json` e deriva `versionName` (`<versão>-auto-update`) e `versionCode` (`major × 1.000.000 + minor × 1.000 + patch`). `package-lock.json` é o espelho gerado pelo npm. Ao lançar uma versão, atualize o campo `version` do `package.json`, sincronize o lockfile e regenere a interface embutida e o manifesto.

### Duas edições para compatibilidade (0.105.23, experimentais)

A próxima release deve conter duas APKs assinadas, com o mesmo `applicationId` e chave:

- **Completa (`jarvis-android.apk`):** serviço de Acessibilidade opcional, backend Python local e ferramentas de diagnóstico. Um banco pode bloquear apps que tenham um serviço de Acessibilidade habilitado ou pode manter sua própria lista de bloqueio.
- **Compatível (`jarvis-android-banksafe.apk`):** remove do manifesto o serviço de Acessibilidade, leitura ampla de apps/uso, instalação/remoção de apps e servidor local em segundo plano. Ela conecta apenas a um backend externo; perde as automações de tela e modo local. O atualizador automático fica desligado nesta edição para não substituir a edição compatível pela completa.

São **duas variantes do mesmo pacote, não dois apps instaláveis lado a lado**: instalar uma sobre a outra substitui a variante e mantém os dados do app quando o Android aceita a atualização assinada. Na edição completa, o serviço observa eventos de mudança de janela para tentar reconhecer apps financeiros pelo nome/pacote. Quando reconhece um, encerra a sessão, para o servidor local e pede ao Android para desligar o Serviço de Acessibilidade. **Ao sair do banco, a reativação não é automática:** o Android não permite que o app se reabilite; ao voltar ao JARVIS, ele informa o que aconteceu e oferece abrir Configurações para reativá-lo manualmente. A classificação por nomes pode errar ou deixar apps de fora; não é uma lista completa/verificada de bancos. Isso não oculta o JARVIS: bancos ainda podem bloquear o nome/pacote por política própria, e nenhuma APK consegue forçá-los a aceitar. Se o banco continuar bloqueando mesmo com a edição compatível, não tente contornar o controle; use o canal oficial do banco e desinstale o JARVIS se o banco exigir.

### Servidor integrado no APK (0.105.22, ainda experimental)

No código atual desta branch, ao escolher **Servidor → Iniciar neste app**, o JARVIS inicia o backend embutido no Android, limitado a `127.0.0.1:8000` na Release estável (`127.0.0.1:18000` no build Debug/Test, para evitar colisão), e só marca a instalação integrada como pronta depois que `/api/auth/status` confirma o token privado desta instalação. Uma porta TCP aberta por outro processo não é suficiente para identificar o servidor. A WebView recebe o cookie HttpOnly depois dessa validação; se a sessão não for configurada, o app não abre a tela que pede o segredo do Termux. A correção do gate está na release estável 0.105.25; a 0.105.26 adicionou diagnóstico nativo categorizado e retry sem afrouxar a autenticação. A 0.105.27 deixou o reconhecedor offline gerenciar a entrada diretamente. A 0.105.28 restaura a captura explícita `CAMCORDER`, conforme a orientação do usuário de que esse é o trajeto que funciona, e mantém PCM local/offline e a escuta contínua. A 0.105.29 permite que um parcial reconhecido como pedido permitido para abrir app gere apenas a etapa de confirmação, sem abrir nada automaticamente. A 0.105.30 amplia as formas reconhecidas de pedir ReVanced, mantém a escuta inicial após cada comando normal e não descarta uma nova ordem dita durante uma confirmação pendente; o prazo da confirmação foi ampliado para 30 segundos. A 0.105.31 também encaminha respostas curtas explícitas (“sim”, “pode”, “não” etc.) quando o serviço offline encerra com erro recuperável após uma transcrição parcial, apenas no contexto de confirmação de app; outros parciais continuam sem envio. A release 0.105.32 acrescenta controle global de mudo e retries persistentes. A 0.105.33 publicada conversa em turnos depois de abrir WhatsApp/YouTube/ReVanced, inicia serviço foreground de microfone, mantém CAMCORDER na NativeVoiceBridge, tenta interromper o TTS ao detectar parcial e usa Acessibilidade apenas para ações contextuais verificadas. No WhatsApp, localiza resultado único e compara o título do chat, insere rascunho só em campo vazio e aguarda um “sim” falado exato antes de validar texto/chat/botão e acionar enviar. No YouTube, busca e controla apenas elementos acessíveis; clique não comprova reprodução. Build/teste web passam, mas o build Android requer CI (Java ausente neste ambiente); não há validação física. A captura continua na Activity/WebView e pode parar se Android destruir a Activity; não afirmar persistência após remoção da tarefa/processo. O teste identificou que `JARVIS (teste)` e Release compartilhavam a porta 8000 com tokens separados; remover a variante Test liberou o servidor integrado estável. Nesta branch, Debug/Test passa a usar 18000 enquanto Release mantém 8000; o build Debug passou no CI run 50700774196. Uma notificação persistente informa quando o serviço está ativo; tocar nela retorna ao app e a ação **Parar servidor** encerra o processo local. O servidor não fica exposto à rede Wi-Fi. Parar o app pelo sistema ou usar **Forçar parada** encerra o backend. A primeira inicialização pode levar alguns segundos.

O backend e a interface web são empacotados no APK; o diretório gravável de dados fica dentro do armazenamento privado do JARVIS e persiste entre atualizações normais. O APK ficará maior e a extração inicial usará armazenamento adicional. A execução contínua consome bateria, principalmente ao usar IA/rede; integrar o servidor remove o app Termux, mas não elimina o custo de executar o backend. Dependências Python nativas, permissões e funções que dependem de Windows/PC podem não funcionar no Android. O cofre criptográfico e a escrita de secrets no GitHub Actions ficam indisponíveis nesta compilação Android porque dependem de bibliotecas criptográficas nativas não empacotadas; no PC continuam sem alteração. As ferramentas Python de análise visual de layout de jogo (Pillow), OCR de arquivos (Pillow/Tesseract), leitura/criação de PPTX e criação de PDF (ReportLab) também não vêm neste pacote Android; leitura de PDF por texto continua via pypdf. Exceção estreita: o fluxo assistido do formulário Google Cloud usa OCR nativo bundled do ML Kit só no aparelho, em até duas capturas pontuais espaçadas e temporárias em memória; elas não são escritas em arquivo nem enviadas à rede. O toque visual é restrito ao valor OCR validado; o OCR não aciona Criar, e a automação só continua com um campo editável único e nome conferido. Esta compilação continua experimental até teste real confirmar o formulário/árvore Chrome, criação e atualização.

## O que a prévia faz

- usa `AudioRecord` com `MediaRecorder.AudioSource.CAMCORDER` e envia PCM em memória ao `SpeechRecognizer.createOnDeviceSpeechRecognizer`;
- pede português do Brasil, prefere modo offline e solicita resultados parciais;
- mostra atividade de áudio reportada pelo reconhecedor e distingue isso de uma transcrição; a rota física pode não ser exposta pelo serviço;
- não solicita permissão de câmera, não grava vídeo/arquivo de áudio e não envia áudio a um endpoint de rede;
- não recorre ao reconhecedor web/nuvem se o serviço local não estiver disponível.

### Conversa de voz enquanto outro app está aberto — candidata 0.105.47

Depois de confirmar a abertura de YouTube/ReVanced ou WhatsApp, a conversa fica limitada ao app aprovado. O microfone continua em serviço foreground explícito e usa CAMCORDER + reconhecimento offline. **Enquanto o TTS do JARVIS fala, o serviço pausa a captura e a retoma ao terminar/interromper a fala**, para não interpretar a resposta do próprio JARVIS como nova ordem. O painel do JARVIS também aguarda a fala terminar antes de iniciar uma nova tentativa. A notificação mostra “JARVIS falando · microfone pausado” e depois “Retomando a escuta”; isso informa estado do serviço, não prova que a frase foi reconhecida.

O indicador verde de microfone no Android significa que algum app está usando o microfone naquele instante; toque nele para ver qual app. O serviço do JARVIS pode permanecer ativo quando a tela dele fica em segundo plano para conversar dentro do app aprovado. **Encerrar conversa** na notificação desliga a sessão. A partir da 0.105.47, sair do JARVIS pelo botão Voltar na tela principal ou remover JARVIS da tela de Recentes encerra a captura e a sessão contextual; apenas mudar para o app aprovado/Home não remove a tarefa e mantém a conversa disponível. Se o indicador verde persistir após o encerramento, toque nele para identificar qual app ainda usa o microfone.

**Teste físico sugerido (Galaxy A34):** no chat do JARVIS, diga “abrir YouTube ReVanced”, confirme com “sim, pode” e espere o app abrir e a pergunta do JARVIS terminar. Confira a notificação mudando de microfone pausado para escuta CAMCORDER. Com ReVanced ainda em primeiro plano, diga “Jarvis, você está aí?”; a resposta local esperada é “Estou, senhor. Às suas ordens.”. Depois teste uma pergunta geral em ambas as posições do nome, por exemplo “Jarvis, você entendeu o que eu pedi?” e “Você entendeu o que eu pedi, Jarvis?”; essas perguntas seguem para o chat/IA e devem receber resposta falada sem trazer a tela do JARVIS para frente. Por fim, teste “colocar [nome da música]”: espere uma confirmação falada do resultado da busca/ação ou uma explicação falada quando não conseguir concluir. Na candidata 0.105.81, se o ASR terminar por silêncio/no-match/timeout sem transcrição final, um parcial completo da allowlist de mídia pode seguir ao fluxo contextual — busca por música/vídeo, controle permitido ou ordinal “primeira/segunda opção” — somente na fase Mídia do YouTube/ReVanced. A escolha ordinal deve reler a busca atual sem reenviá-la. Perguntas gerais e conversa WhatsApp continuam fora dessa recuperação; o parcial não é registrado como resultado final ASR. Se o comando de mídia ultrapassar o limite de espera, o JARVIS deve avisar em vez de deixar a tentativa sem resposta. Observe a notificação durante a resposta: o microfone deve pausar enquanto o JARVIS fala e retomar depois. Para encerrar a sessão, use **Encerrar conversa** na notificação. Registre as frases, os estados mostrados e se houve resposta falada; app aberto ou medidor de áudio não provam reconhecimento. Esta candidata ainda precisa ser validada fisicamente.


### Leitura, interação e transcrição para Drive (prévia 0.105.5)

O botão **Tela** abre a explicação da permissão especial do Android. Se você habilitar o Serviço de Acessibilidade nas Configurações, o JARVIS oferece uma sessão manual de até cinco minutos, com um painel flutuante. Depois que você usa um controle pela primeira vez, ela fica vinculada a um único app; mudar de app ou voltar ao JARVIS encerra a sessão e apaga o texto temporário.

- **Ler tela** consulta os textos/descrições que o app expõe à árvore de acessibilidade e os mostra no painel temporário; se houver uma voz `pt` instalada que não exija rede, pode lê-los em voz alta. Não há `MediaProjection`, OCR, captura de pixels, print ou gravação de vídeo.
- **Histórico** pede uma confirmação antes de percorrer a conversa aberta; só lê o conteúdo acessível do app escolhido, limitado à sessão de cinco minutos, 80 telas e 20.000 caracteres. O título da barra superior é apenas uma sugestão para você conferir. Não acessa a base de dados do app nem outros chats. Se atingir o limite, o painel avisa que a transcrição pode estar incompleta.
- **Pausar**, **Próximo** e **Ações** usam controles acessíveis; o próximo conteúdo usa um gesto vertical explícito. Se não houver um rótulo único acessível, o JARVIS não clica.
- Comandos de voz no painel usam `AudioRecord` com a fonte `CAMCORDER` e `SpeechRecognizer.createOnDeviceSpeechRecognizer`. A disponibilidade depende do modelo offline instalado. Sem ele, os botões continuam; não há fallback para reconhecimento online.
- Para redigir, o comando por voz mostra o destinatário/título e o texto exato; o rascunho só é inserido após você tocar em **Inserir rascunho**. Envio/publicação pede uma segunda confirmação individual, valida de novo o app, o título e o texto, e só aciona um botão de envio acessível único.
- **Salvar transcrição no Drive** aparece depois da leitura e exige uma segunda confirmação. Só então o texto acessível selecionado é enviado pela rede local ao servidor JARVIS do PC e escrito em `Google Drive/Meu Drive/Conversas` (a detecção usa a pasta do Drive para computador ou `JARVIS_DRIVE` no `.env`). O app Android não recebe senha do Google nem cria compartilhamentos; o arquivo herda as permissões da pasta. A sincronização para a nuvem depende do Google Drive para computador estar conectado e online. Se o endereço do servidor usar HTTP, esse trecho na rede local não é criptografado; use apenas um Wi-Fi confiável.
- A gravação é um arquivo `.txt` por pedido, sem varrer chats ou salvar em segundo plano. O servidor não envia o texto a uma IA. Linhas com rótulos óbvios de senha/PIN/CVV/código e números de cartão válidos detectáveis são ocultados por uma heurística de melhor esforço; ela pode falhar. Revise a transcrição e as permissões da pasta antes de confirmar. Informações bancárias não secretas podem permanecer no arquivo bruto.
- Após 30 dias, o JARVIS mostra um lembrete **quando você abrir o app**; não cria notificação em segundo plano nem apaga arquivos. O lembrete pode ser adiado sete dias ou marcado como revisado. A extração de nomes/telefones/datas/fatos e a gravação individual desses itens como perfil ainda não estão implementadas; esta etapa apenas salva a transcrição confirmada.

**Ativação e uso:** no app, toque em **Tela → Abrir Configurações**, habilite o serviço JARVIS na lista de acessibilidade e aceite o aviso do Android. Ao voltar, a sessão começa; o microfone para comandos de voz é opcional. Abra o app e a conversa desejados e use o painel flutuante. Para ditar um rascunho, toque em **Falar** e diga “escrever mensagem” seguido apenas do texto; o JARVIS mostra o título e o texto antes de inserir. Depois, precisa de outra confirmação explícita para acionar **Enviar**. “Próximo” faz um gesto para cima; “Pausar” só funciona se houver um controle de pausa acessível.

Para gravar no Drive, o Google Drive para computador precisa estar conectado à sua conta no PC, com autenticação em duas etapas habilitada, e a pasta `Meu Drive` precisa estar disponível para sincronização. O JARVIS cria `Conversas` dentro da pasta detectada; se não encontrar, configure `JARVIS_DRIVE` no `.env`. A gravação herda as permissões da pasta: confirme no Google Drive que ela não está compartilhada com outras pessoas. A autenticação de dois fatores protege a conta, mas não substitui a conferência das permissões de compartilhamento.

O Serviço de Acessibilidade é uma permissão ampla no nível do Android. Embora a implementação limite o uso à sessão, o próprio sistema mantém a permissão ativa em Configurações até você desligá-la. Alguns APKs instalados manualmente podem exigir que você permita **Configurações restritas** na página de informações do JARVIS antes de habilitar o serviço. Alguns apps não expõem seus textos/botões; nesses casos, a função pode não operar. A prévia ainda precisa ser testada fisicamente no Galaxy A34 5G.

O texto reconhecido pelo botão de microfone da interface volta ao JARVIS; no fluxo atual, esse texto segue para o servidor configurado. O áudio fica local, mas a transcrição não: ela segue pela rede até o backend, e a resposta/IA pode depender da internet. O texto lido pelo Serviço de Acessibilidade fica no aparelho, exceto quando você confirma **Salvar transcrição no Drive**: nesse caso ele segue pela rede local ao servidor do PC e é escrito na pasta sincronizada do Drive; não é enviado ao provedor de IA. Assim, a prévia busca manter **o reconhecimento local/offline**, não promete que o assistente inteiro funcione sem rede.

## Limites que ainda precisam de teste no aparelho

A captura do comando abre explicitamente `AudioRecord` com `MediaRecorder.AudioSource.CAMCORDER`, a rota que o usuário informou que funciona no aparelho, e envia PCM apenas por um pipe em memória ao `SpeechRecognizer.createOnDeviceSpeechRecognizer`. Não cria arquivo de áudio nem envia áudio à rede. O diagnóstico tenta informar a rota física e os microfones ativos, mas o Android/fabricante pode não expor esses dados ou ainda escolher o microfone físico. O medidor vem das amostras do `AudioRecord`; atividade de áudio não prova que a frase foi transcrita. Silêncio não encerra a captura por um timer de ausência de sinal. Essa alteração precisa ser retestada no Galaxy A34.

A versão é deliberadamente **manual**: o dono toca no microfone com o JARVIS aberto e fala um comando. A orelha de ativação contínua fica bloqueada neste wrapper para não usar o reconhecedor web; tela bloqueada/segundo plano não fazem parte desta etapa.

O serviço local do Android precisa estar disponível e ter modelo `pt-BR` instalado. O app não baixa modelo nem troca para um serviço online. Pausas/silêncio não encerram a intenção de escuta: erros recuperáveis e timeouts reiniciam o reconhecedor enquanto você mantiver a captura ativa. O JARVIS só envia um comando quando recebe texto final; se não houver transcrição, nada é executado. Esse caminho precisa ser validado no Galaxy A34.

## Baixar o APK sem instalar ferramentas no PC

A compilação de teste pode rodar no GitHub Actions, sem instalar Android Studio, JDK ou SDK no seu computador. Abra o workflow **Build JARVIS Android APK**, entre na execução concluída com sucesso e baixe o artefato `jarvis-android-debug-apk`. Extraia o ZIP para obter `app-debug.apk`; o artefato expira após 30 dias. Ele é somente para teste e usa a assinatura de depuração da execução; **não o use como atualização por cima**. Para uso e atualizações futuras, use a APK assinada da GitHub Release.

O APK de depuração foi compilado remotamente. Uma primeira APK foi instalada e aberta no Galaxy A34 5G conectado ao servidor local do PC. Os vídeos de validação mostram transcrições parciais — como “Boa noite, Jarvis” — seguidas por erro do serviço local antes do resultado final. A interface foi ajustada para aproveitar esse texto e enviar a resposta do JARVIS por voz; essa correção ainda precisa ser retestada no aparelho. A instalação da APK mais recente com o ícone personalizado também ainda não foi confirmada. O dispositivo alvo precisa ser Android 13 (API 33) ou superior.

## Atualizar pelo próprio app

Ao abrir, o app consulta o manifesto público do canal de atualização nas GitHub Releases. Se houver um `versionCode` maior, ele pergunta se você quer baixar. Depois de **Sim**, verifica o SHA-256, o pacote, a versão e a assinatura do APK; se tudo confere, abre o instalador do Android. O sistema ainda mostra **Instalar** e exige que você confirme. O JARVIS não instala silenciosamente. A primeira consulta exige internet; se GitHub estiver indisponível, o app continua abrindo normalmente. O canal só poderá oferecer atualizações depois que a primeira release estável for publicada.

A instalação por cima exige o mesmo `applicationId`, a mesma chave de assinatura e um `versionCode` maior. A APK de depuração atual não tem chave persistente. Para migrar para a primeira release assinada, será necessária **uma última instalação limpa**: remova a versão de depuração e instale a APK da release. Isso apaga preferências locais, inclusive o endereço do servidor; anote-o antes. Depois da migração, as releases com a chave permanente poderão atualizar por cima sem desinstalar.

O canal público usa o asset `android-update.json` da release `android-latest`; cada release versionada é publicada com tag `android-v<versionName>` (por exemplo, `android-v0.105.6-auto-update`) e contém `jarvis-android.apk` e o hash SHA-256. O workflow de release assina o APK com uma chave PKCS#12 carregada somente de GitHub Actions Secrets (`ANDROID_KEYSTORE_BASE64` e `ANDROID_KEYSTORE_PASSWORD`); o arquivo da chave nunca deve entrar no Git. Não publique uma nova chave nem altere a existente depois da primeira release estável: isso impediria o Android de aceitar atualizações por cima.

O app solicita a permissão Android de **instalar apps desconhecidos** apenas quando você pede uma atualização e o Android exigir. Após autorizá-la, volte ao JARVIS; ele reabre a APK no instalador do sistema.

## Construir no PC (opcional)

Para usar um ambiente reproduzível com JDK 17, Android SDK 35 e Python 3.11, abra o repositório no VS Code e use **Dev Containers: Reopen in Container**. As instruções estão em [`docs/ANDROID-DEVCONTAINER.md`](../docs/ANDROID-DEVCONTAINER.md).

Se preferir compilar fora do Dev Container, os requisitos são Android Studio com JDK 17 e Android SDK 35. No PC:

```text
android\gradlew.bat assembleDebug
```

No Linux/macOS:

```sh
cd android && ./gradlew assembleDebug
```

Uma compilação local geraria o APK em `android/app/build/outputs/apk/debug/app-debug.apk`; o APK deste projeto não é incluído no repositório nem instalado automaticamente. O build foi feito remotamente no GitHub Actions, sem Android SDK no PC. O usuário instalou uma primeira APK manualmente; a APK mais recente com ícone personalizado ainda não foi confirmada instalada.

## Primeiro uso

Escolha onde o backend está realmente em execução; o APK é cliente e não inicia o servidor sozinho:

- **No próprio celular (recomendado na versão integrada):** toque **SERVIDOR → Iniciar neste app**. O APK extrai e executa o servidor embutido, sem Termux/Git. O endereço local é `http://127.0.0.1:8000`. Para a alternativa Termux ainda experimental, veja [`docs/ANDROID-TERMUX.md`](../docs/ANDROID-TERMUX.md).
- **No PC:** inicie o servidor no PC, deixe-o na mesma rede e permita a porta no firewall. Informe `http://<IPv4-do-PC>:8000`; o servidor deve escutar na rede, não apenas em `127.0.0.1`.
- **Na nuvem:** informe o domínio HTTPS real do backend. O endereço do GitHub ou uma pasta do Drive não substitui um servidor em execução.

Para HTTP, o app aceita somente loopback ou endereços locais privados; HTTPS também é aceito. A URL personalizada fica nas preferências privadas do app e é apagada ao desinstalar. Se usar um endpoint diferente do Termux, anote-o num lugar seguro antes de remover o app; nunca ponha tokens/senhas na URL.

Depois de conectar, toque no microfone e conceda a permissão de áudio do Android. Fale uma frase curta em português e confira se aparece a transcrição parcial/final do reconhecedor offline; pausas não devem desativar a escuta.

A permissão `CAMERA` não está declarada. `RECORD_AUDIO` é solicitada quando você usa o microfone da interface ou escolhe habilitar comandos de voz na sessão de Acessibilidade. Se não quiser conceder, a sessão continua com os botões de toque; não é preciso microfone para ler a tela, avançar, pausar ou encerrar.

## Verificar que a transcrição é local

Para validar o modo offline sem confundir reconhecimento com resposta da IA, mantenha o servidor do JARVIS acessível pela rede local e bloqueie a saída para a internet; fale uma frase curta. A transcrição deve vir do reconhecedor local. O JARVIS pode enviar o texto ao backend local, mas uma skill/IA que dependa de serviço remoto pode falhar. Não é necessário compartilhar gravação: o app não salva o áudio.
