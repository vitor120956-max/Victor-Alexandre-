# JARVIS Android (prévia de voz local e acessibilidade)

> Estado, decisões de atualização e histórico de testes/falhas: [docs/CONTINUIDADE-JARVIS-ANDROID.md](../docs/CONTINUIDADE-JARVIS-ANDROID.md).

Este projeto é o próprio JARVIS dentro de uma WebView — **não é um app auxiliar**. A release estável atual é 0.105.8; a branch prepara a interface celular autônoma e o acesso manual ao Drive. O botão **Servidor** mantém a conexão opcional com o PC. O Android agora tem uma ponte Storage Access Framework para copiar/recuperar snapshots cifrados numa pasta Drive escolhida por você; isso não é OAuth direto, sync contínua nem acesso ao restante do Drive. Ações gerais sobre arquivos continuam no backend do PC.

## Cópia cifrada no Google Drive (modo celular autônomo)

A interface do APK usa o seletor oficial de pastas do Android. No app, abra **Configurações → Google Drive** e escolha **Criar JARVIS-SYNC-TEST**: selecione uma pasta pai no Google Drive; o JARVIS cria ou reutiliza `JARVIS-SYNC-TEST` nela. Como alternativa, escolha uma pasta existente. O JARVIS guarda somente a permissão SAF do local escolhido; não recebe senha, código 2FA, access token ou refresh token. Para completar o vínculo, no PC autorize a mesma conta pelo fluxo OAuth local e escolha a pasta criada (ou crie/reutilize uma pasta com esse nome na raiz do Meu Drive).

- **Enviar cópia cifrada** grava `jarvis-shared-data.enc` com estado do workspace cifrado no navegador via AES-256-GCM/PBKDF2; confirma antes de substituir a cópia existente.
- **Restaurar do Drive** exige a mesma frase-senha e confirmação antes de substituir o estado local.
- Limite de 5 MiB de dados por cópia; operação manual, sem mesclagem, resolução de conflito ou sync em segundo plano. Faça uma cópia local antes de restaurar.
- No Android e no PC, selecione a mesma conta e pasta. A escolha no Android pode ser revogada nas Configurações do sistema/fornecedor de arquivos.
- O cofre OAuth do PC pode ser copiado cifrado separadamente pelo PC; o APK não consegue usar esse refresh token como credencial Android. A ponte nativa limita os nomes de arquivo permitidos e só lê/escreve os dois artefatos cifrados nessa pasta.
- Ainda falta validar a seleção, envio e restauração com uma conta Google real no aparelho. A integração não acessa/organiza os demais arquivos do Drive.

## O que a prévia faz

- solicita `AudioRecord` com `MediaRecorder.AudioSource.CAMCORDER`;
- transmite PCM mono, 16 kHz, em um pipe apenas em memória para `SpeechRecognizer.createOnDeviceSpeechRecognizer`;
- pede português do Brasil e resultados parciais;
- mostra no JARVIS a rota/microfones que o Android conseguir informar;
- fala as respostas do JARVIS pelo `TextToSpeech` nativo do Android e o teste **Testar a voz** usa a mesma saída; esta ponte de saída não captura nem reconhece áudio, e o volume físico continua sob controle do dono;
- fora do wrapper, Chrome e Edge continuam usando `speechSynthesis` do navegador;
- não solicita permissão de câmera, não grava vídeo/arquivo de áudio e não envia áudio a um endpoint de rede;
- não recorre ao reconhecedor web/nuvem se o serviço local de entrada não estiver disponível.

### Leitura, interação e transcrição para Drive (prévia 0.105.5)

O botão **Tela** abre a explicação da permissão especial do Android. Se você habilitar o Serviço de Acessibilidade nas Configurações, o JARVIS oferece uma sessão manual de até cinco minutos, com um painel flutuante. Depois que você usa um controle pela primeira vez, ela fica vinculada a um único app; mudar de app ou voltar ao JARVIS encerra a sessão e apaga o texto temporário.

- **Ler tela** consulta os textos/descrições que o app expõe à árvore de acessibilidade e os mostra no painel temporário; se houver uma voz `pt` instalada que não exija rede, pode lê-los em voz alta. Não há `MediaProjection`, OCR, captura de pixels, print ou gravação de vídeo.
- **Histórico** pede uma confirmação antes de percorrer a conversa aberta; só lê o conteúdo acessível do app escolhido, limitado à sessão de cinco minutos, 80 telas e 20.000 caracteres. O título da barra superior é apenas uma sugestão para você conferir. Não acessa a base de dados do app nem outros chats. Se atingir o limite, o painel avisa que a transcrição pode estar incompleta.
- **Pausar**, **Próximo** e **Ações** usam controles acessíveis; o próximo conteúdo usa um gesto vertical explícito. Se não houver um rótulo único acessível, o JARVIS não clica.
- Comandos de voz no painel usam `SpeechRecognizer.createOnDeviceSpeechRecognizer`. A disponibilidade depende do modelo offline instalado. Sem ele, os botões continuam; não há fallback para reconhecimento online.
- Para redigir, o comando por voz mostra o destinatário/título e o texto exato; o rascunho só é inserido após você tocar em **Inserir rascunho**. Envio/publicação pede uma segunda confirmação individual, valida de novo o app, o título e o texto, e só aciona um botão de envio acessível único.
- **Salvar transcrição no Drive** aparece depois da leitura e exige uma segunda confirmação. Só então o texto acessível selecionado é enviado pela rede local ao servidor JARVIS do PC e escrito em `Google Drive/Meu Drive/Conversas` (a detecção usa a pasta do Drive para computador ou `JARVIS_DRIVE` no `.env`). O app Android não recebe senha do Google nem cria compartilhamentos; o arquivo herda as permissões da pasta. A sincronização para a nuvem depende do Google Drive para computador estar conectado e online. Se o endereço do servidor usar HTTP, esse trecho na rede local não é criptografado; use apenas um Wi-Fi confiável.
- A gravação é um arquivo `.txt` por pedido, sem varrer chats ou salvar em segundo plano. O servidor não envia o texto a uma IA. Linhas com rótulos óbvios de senha/PIN/CVV/código e números de cartão válidos detectáveis são ocultados por uma heurística de melhor esforço; ela pode falhar. Revise a transcrição e as permissões da pasta antes de confirmar. Informações bancárias não secretas podem permanecer no arquivo bruto.
- Após 30 dias, o JARVIS mostra um lembrete **quando você abrir o app**; não cria notificação em segundo plano nem apaga arquivos. O lembrete pode ser adiado sete dias ou marcado como revisado. A extração de nomes/telefones/datas/fatos e a gravação individual desses itens como perfil ainda não estão implementadas; esta etapa apenas salva a transcrição confirmada.

**Ativação e uso:** no app, toque em **Tela → Abrir Configurações**, habilite o serviço JARVIS na lista de acessibilidade e aceite o aviso do Android. Ao voltar, a sessão começa; o microfone para comandos de voz é opcional. Abra o app e a conversa desejados e use o painel flutuante. Para ditar um rascunho, toque em **Falar** e diga “escrever mensagem” seguido apenas do texto; o JARVIS mostra o título e o texto antes de inserir. Depois, precisa de outra confirmação explícita para acionar **Enviar**. “Próximo” faz um gesto para cima; “Pausar” só funciona se houver um controle de pausa acessível.

Para gravar no Drive, o Google Drive para computador precisa estar conectado à sua conta no PC, com autenticação em duas etapas habilitada, e a pasta `Meu Drive` precisa estar disponível para sincronização. O JARVIS cria `Conversas` dentro da pasta detectada; se não encontrar, configure `JARVIS_DRIVE` no `.env`. A gravação herda as permissões da pasta: confirme no Google Drive que ela não está compartilhada com outras pessoas. A autenticação de dois fatores protege a conta, mas não substitui a conferência das permissões de compartilhamento.

O Serviço de Acessibilidade é uma permissão ampla no nível do Android. Embora a implementação limite o uso à sessão, o próprio sistema mantém a permissão ativa em Configurações até você desligá-la. Alguns APKs instalados manualmente podem exigir que você permita **Configurações restritas** na página de informações do JARVIS antes de habilitar o serviço. Alguns apps não expõem seus textos/botões; nesses casos, a função pode não operar. A prévia ainda precisa ser testada fisicamente no Galaxy A34 5G.

No modo conectado ao PC, o texto reconhecido pelo botão de microfone segue para o servidor configurado; o áudio não. No modo celular local, a transcrição e as conversas ficam no armazenamento local do app. O texto lido pelo Serviço de Acessibilidade fica no aparelho, exceto quando você confirma **Salvar transcrição no Drive** — função antiga que depende do servidor do PC. A interface empacotada também oferece cópia cifrada manual do workspace pela pasta Drive escolhida; não oferece sincronização automática nem gestão geral de arquivos.

## Limites que ainda precisam de teste no aparelho

`CAMCORDER` é o preset Android para captação de áudio de vídeo, não um ID universal chamado “microfone frontal”. O HAL/fabricante ainda escolhe o microfone físico. A interface exibe `getRoutedDevice()` e `getActiveMicrophones()` quando publicados pelo aparelho, mas isso não prova, por si só, que o serviço de reconhecimento consumiu o pipe injetado: o Android permite que um serviço ignore `EXTRA_AUDIO_SOURCE`. O resultado precisa ser validado no telefone.

A versão é deliberadamente **manual**: o dono toca no microfone com o JARVIS aberto e fala um comando. A orelha de ativação contínua fica bloqueada neste wrapper para não usar o reconhecedor web; tela bloqueada/segundo plano não fazem parte desta etapa.

O serviço local do Android precisa estar disponível e ter modelo `pt-BR` instalado. O app não baixa modelo nem troca para um serviço online. Se o aparelho/serviço não aceitar a entrada PCM injetada, a prévia informa erro — não afirma que o áudio foi ouvido.

## Baixar o APK sem instalar ferramentas no PC

A compilação de teste pode rodar no GitHub Actions, sem instalar Android Studio, JDK ou SDK no seu computador. Abra o workflow **Build JARVIS Android APK**, entre na execução concluída com sucesso e baixe o artefato `jarvis-android-debug-apk`. Extraia o ZIP para obter `app-debug.apk`; o artefato expira após 30 dias. Ele é somente para teste e usa a assinatura de depuração da execução; **não o use como atualização por cima**. Para uso e atualizações futuras, use a APK assinada da GitHub Release.

O run [49472029050](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/49472029050) compilou `assembleDebug` e `assembleRelease` com sucesso e publicou `jarvis-android-debug-apk` (artefato `16846533655`, válido por 30 dias). O APK novo não foi baixado para este ambiente. A versão 0.105.6 acrescenta `TextToSpeech` nativo e mantém `speechSynthesis` no Chrome/Edge; a saída ainda precisa de teste físico no Galaxy A34. As capturas recentes confirmaram conversa por texto, não reconhecimento de fala, e mostraram que a WebView não tem voz. O dispositivo alvo precisa ser Android 13 (API 33) ou superior.

## Atualizar pelo próprio app

Ao abrir, o app consulta o manifesto público do canal de atualização nas GitHub Releases. Se houver um `versionCode` maior, ele pergunta se você quer baixar. Depois de **Sim**, verifica o SHA-256, o pacote, a versão e a assinatura do APK; se tudo confere, abre o instalador do Android. O sistema ainda mostra **Instalar** e exige que você confirme. O JARVIS não instala silenciosamente. A primeira consulta exige internet; se GitHub estiver indisponível, o app continua abrindo normalmente. O canal já oferece atualizações pela release assinada publicada.

A instalação por cima exige o mesmo `applicationId`, a mesma chave de assinatura e um `versionCode` maior. A APK de depuração atual não tem chave persistente. Para migrar da versão de depuração para a release assinada, é necessária **uma última instalação limpa**: remova a versão de depuração e instale a APK da release. Isso apaga preferências locais, inclusive o endereço do servidor; anote-o antes. Depois da migração, as releases com a chave permanente poderão atualizar por cima sem desinstalar.

O canal público usa o asset `android-update.json` da release `android-latest`; cada release versionada usa a tag `android-v<versionName>` e contém `jarvis-android.apk` e o hash SHA-256. A release assinada atual é [0.105.8-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.8-auto-update), `versionCode 6`. O workflow de release assina o APK com uma chave PKCS#12 carregada somente de GitHub Actions Secrets (`ANDROID_KEYSTORE_BASE64` e `ANDROID_KEYSTORE_PASSWORD`); o build seleciona automaticamente o único alias que contém uma chave privada. O arquivo da chave nunca deve entrar no Git. Não publique uma nova chave nem altere a existente: isso impediria o Android de aceitar atualizações por cima.

O app solicita a permissão Android de **instalar apps desconhecidos** apenas quando você pede uma atualização e o Android exigir. Após autorizá-la, volte ao JARVIS; ele reabre a APK no instalador do sistema.

## Construir no PC (opcional)

Se preferir compilar localmente, os requisitos são Android Studio com JDK 17 e Android SDK 35. No PC:

```text
android\gradlew.bat assembleDebug
```

No Linux/macOS:

```sh
cd android && ./gradlew assembleDebug
```

Uma compilação local geraria o APK em `android/app/build/outputs/apk/debug/app-debug.apk`; o APK deste projeto não é incluído no repositório nem instalado automaticamente. O build foi feito remotamente no GitHub Actions, sem Android SDK no PC. O usuário instalou uma primeira APK manualmente; a APK mais recente com ícone personalizado ainda não foi confirmada instalada.

## Primeiro uso

1. A partir da versão de desenvolvimento 0.105.10, uma instalação nova abre por padrão a interface empacotada no APK, sem exigir que o PC esteja ligado. Uma instalação existente que já tenha um servidor salvo continua no modo PC para preservar o comportamento e os dados antigos. Ao trocar para celular, o app avisa que o armazenamento WebView é separado: tarefas, notas, conversas e preferências não são copiados automaticamente e ainda não sincronizam diretamente com o Drive.
2. Para usar as funções Python do PC, toque em **Servidor**, informe o IP/porta do PC (por exemplo, `http://192.168.15.8:8000`) e mantenha ambos na mesma rede. Não use `localhost`, que no celular aponta para o próprio aparelho. Para HTTP, o app aceita somente endereços de rede local; HTTPS também é aceito. A interface remota do PC substitui a local enquanto conectado.
3. Toque no microfone e conceda a permissão de áudio do Android.
4. Fale uma frase curta em português e confira a transcrição e o estado `CAMCORDER` na tela.

A prévia assinada 0.105.9 passou no GitHub Actions e o dono confirmou que ela abre em modo celular sem o PC. A 0.105.10, com o rótulo corrigido para **Modo celular · local**, também compilou e está em [android-preview-v0.105.10-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-preview-v0.105.10-auto-update); falta confirmar esse rótulo no aparelho. O teste atual confirma abertura do bundle, não persistência após reinício nem recursos dependentes de API Python, IA externa, Drive ou execução no PC. Prévias não alteram `android-latest`; só depois de validar esses comportamentos decidiremos uma release estável.

A permissão `CAMERA` não está declarada. `RECORD_AUDIO` é solicitada quando você usa o microfone da interface ou escolhe habilitar comandos de voz na sessão de Acessibilidade. Se não quiser conceder, a sessão continua com os botões de toque; não é preciso microfone para ler a tela, avançar, pausar ou encerrar.

## Verificar que a transcrição é local

Para validar o modo offline sem confundir reconhecimento com resposta da IA, mantenha o servidor do JARVIS acessível pela rede local e bloqueie a saída para a internet; fale uma frase curta. A captura e a transcrição devem funcionar no aparelho. O JARVIS pode enviar o texto ao backend local, mas uma skill/IA que dependa de serviço remoto pode falhar. Isso ainda não prova que o serviço de reconhecimento consumiu o pipe CAMCORDER. Não é necessário compartilhar gravação: o app não salva o áudio.
