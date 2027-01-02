# Inventário do catálogo de skills do JARVIS

> Gerado do registro ativo em `server/skill_registry.py` — 393 skills. Atualize com `python scripts/gerar-inventario-skills.py`; confira sem gravar com `python scripts/gerar-inventario-skills.py --check`.
>
> Este inventário descreve capacidades declaradas, não garante que integrações externas, permissões do sistema ou hardware estejam disponíveis. `sideEffects`, `requiresConfirmation` e `dryRunSupported` são metadados do catálogo; leia a confirmação e o escopo antes de qualquer ação. Skills que não declaram efeitos colaterais ainda podem consultar rede, SO ou arquivos. Não execute todas indiscriminadamente.

## Resumo

- Categorias: **64**.
- Com efeitos colaterais declarados: **99**.
- Exigem confirmação declarada: **98**.
- Suportam modo de simulação (`dry_run`): **80**.
- A cobertura automatizada exercita contratos e fluxos selecionados; não significa que cada uma das skills foi executada contra serviços reais, dispositivos ou dados do usuário.

## Catálogo

### Agenda (5)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `agenda.concluir` | Concluir compromisso | Marca um compromisso como feito, por id curto ou por parte do título. Sai da lista padrão sem ser apagado. | Sim | Sim | Não |
| `agenda.marcar` | Marcar compromisso | Grava um compromisso com data interpretada sem modelo e devolve por extenso o que entendeu (“terça-feira, 27/10/2026 às 14:00”). Se a data não for reconhecível, recusa em vez de adivinhar. Fica em `agenda.json`, sem conta e sem nuvem. | Sim | Sim | Não |
| `agenda.lembretes` | O que está vencendo | Lista o que já passou e o que chega dentro da janela pedida (30 min por padrão), usando o aviso que cada compromisso declarou. Só lê — quem mostra na tela é a interface, enquanto ela estiver aberta. | Não declarados | Não | Não |
| `agenda.remover` | Remover compromisso | Apaga um compromisso da agenda, por id ou parte do título. Não mexe em mais nada. | Sim | Sim | Não |
| `agenda.listar` | Ver a agenda | Lista os compromissos em ordem de data, marca o que já passou de prazo e diz qual é o próximo. Filtra por janela de dias (`dias=7` para a semana). | Não declarados | Não | Não |

### Armazenamento (6)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `armazenamento.drive-app` | Abrir ou fechar o Drive | Fecha o app do Google Drive (para a sincronização, mas derruba a unidade `G:`) ou abre de novo. No Windows o app não aceita pausa por linha de comando — fechar é o único caminho sem clique. `estado` só informa se ele está rodando. | Sim | Sim | Sim |
| `armazenamento.drive-copiar` | Configurar o Drive | Copia biblioteca e repositórios para `JARVIS-DADOS` dentro do Drive, confere arquivo por arquivo e grava `JARVIS_BIBLIOTECA` e `JARVIS_REPOS` no `.env`. Não apaga nada e não leva o histórico do agente. Com `modo=desfazer`, só tira as linhas do `.env`. | Sim | Sim | Sim |
| `armazenamento.drive` | Drive como espaço de fora | Mostra onde estão os livros e os repositórios, se já estão no Google Drive, o que o `.env` aponta e quanto espaço há — sem copiar nada. | Não declarados | Não | Não |
| `armazenamento.drive-banda` | Limitar a banda do Drive | Grava `BandwidthRxKBPS` e `BandwidthTxKBPS` em `HKCU\Software\Google\DriveFS` — o ajuste que o próprio app do Drive lê — e confere lendo de volta. Vale quando o app reiniciar. `0` remove o limite. | Sim | Sim | Sim |
| `armazenamento.status` | Onde ficam os dados | Mostra a raiz em uso, se veio de `JARVIS_DADOS`, o tamanho de cada área e o espaço livre do disco — o retrato antes de mover qualquer coisa. | Não declarados | Não | Não |
| `armazenamento.planejar` | Plano para mudar de disco | Compara a pasta atual com o destino e publica os cinco passos exatos, incluindo o `robocopy` e a linha do `.env`. Não copia, não move, não apaga. | Não declarados | Não | Não |

### Arquivos (5)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `files.write` | Gravar arquivo | Cria um documento na área isolada, com simulação e confirmação. | Sim | Sim | Sim |
| `files.import` | Importar do computador | Copia PDFs, Office e textos da pasta de downloads do usuário para a área isolada, com token de host, lista fechada de formatos e teto por arquivo e por lote. Não move, não apaga e não executa nada. | Sim | Sim | Sim |
| `files.read` | Ler arquivo | Lê um documento de texto permitido da área isolada. | Não declarados | Não | Não |
| `files.list` | Listar arquivos | Lista os documentos da área isolada, sem acessar outras pastas. | Não declarados | Não | Não |
| `files.organize` | Organizar arquivos por tipo | Planeja e move arquivos para subpastas por categoria, sem excluir ou sobrescrever. | Sim | Sim | Sim |

### Atualização (4)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `atualizacao.aplicar` | Aplicar e reiniciar | Copia o palco conferido por cima do projeto, guardando cada arquivo substituído em `storage/atualizacao/backup-<data>/`. Exige confirmação e um palco sem falhas. Depois de aplicar, a API precisa reiniciar — o código novo está no disco, mas o processo em memória continua o antigo. | Sim | Sim | Não |
| `atualizacao.preparar` | Baixar só o que mudou | Baixa cada arquivo alterado (não o zip inteiro) para `storage/atualizacao/<versão>/`, conferindo o sha256 de cada um contra o manifesto. Arquivo que não confere é recusado — nada é aplicado. Numa versão típica são poucos arquivos e centenas de KB em vez de 3,5 MB. | Sim | Sim | Não |
| `atualizacao.verificar` | Checar atualização (só o manifesto) | Baixa **apenas o `manifest.json`** (~135 KB no snapshot atual) do GitHub, calcula o sha256 dos arquivos locais e diz o que mudou — arquivo por arquivo, com tamanho. Em vez de comparar versão por número, compara conteúdo: dois arquivos iguais não voltam. Não baixa o código e não altera nada; grava só a data da checagem em `storage/atualizacao/estado.json`. | Não declarados | Não | Não |
| `atualizacao.estado` | Há versão nova? | Lê o registro da última checagem e do último palco: sua versão, a versão remota vista, quantos arquivos faltavam e quais pacotes já estão baixados e conferidos em `storage/atualizacao/`. Não acessa a rede — para checar agora, `atualizacao.verificar`. | Não declarados | Não | Não |

### Ações (15)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `celular.abrir-app` | Abrir um app no celular | Abre um app que **já está instalado** no aparelho, pela lista de pacotes do Android (`monkey -p`). Só inicia o app: não instala, não altera e não pede conta. Exige `JARVIS_ACOES=1`, `JARVIS_HOST_CELULAR=1` e confirmação; o nome do pacote passa por validação antes de virar comando. | Sim | Sim | Sim |
| `navegador.abrir` | Abrir uma aba de verdade | Abre o endereço no navegador padrão do sistema. Só http/https, sem usuário e senha embutidos. Sem confirmação, devolve o plano; com confirmação e `JARVIS_ACOES=1`, abre a aba. | Sim | Sim | Sim |
| `google.oauth_conectar` | Configurar e conectar Google Workspace | Se faltar Client ID, no PC usa Chrome controlado para preparar o projeto e cliente OAuth. No APK integrado, sem projeto_id, cria um projeto com projeto_nome pelo Console após confirmação e deixa o Google gerar o ID; login/MFA ficam manuais. No Termux, usa o Console assistido. Habilitar APIs Workspace e criar OAuth Desktop Client permanecem manuais no Android; o Client ID público é salvo, depois o JARVIS abre consentimento PKCE e callback loopback. Solicita acesso amplo a Drive, Gmail, Calendar, Docs, Sheets e Slides, inclusive escrita e exclusão. No APK integrado, exige confirmação explícita na própria skill; no PC/Termux, exige `JARVIS_ACOES=1` além da confirmação. Aprovação Google, login e MFA são sempre humanos. Não lê/exporta cookies nem OAuth do Arena. | Sim | Sim | Sim |
| `arquivo.converter` | Converter arquivo de verdade | Converte pela tabela fechada (md→pdf/docx/html, docx→pdf/md, html→pdf, png↔jpg, wav→mp3, mp4→mp3, mov→mp4) usando pandoc, LibreOffice, ImageMagick e ffmpeg. Sem a ferramenta, diz o que instalar. Nada de shell: argumentos montados aqui, saída dentro da área do JARVIS. | Sim | Sim | Sim |
| `google.evento` | Criar evento no Google Agenda | Cria o evento no calendário principal com título, início e fim em ISO 8601. Confirmação obrigatória e token OAuth. Devolve o link do evento. | Sim | Sim | Sim |
| `diagrama.dot` | Desenhar DOT em SVG | Roda o Graphviz (`dot -Tsvg`) quando ele está instalado e grava o SVG. Sem o Graphviz, diz o que instalar. | Sim | Sim | Sim |
| `diagrama.mermaid` | Desenhar Mermaid em SVG | Lê `flowchart`/`graph` do Mermaid (nós com rótulo e setas) e **desenha** o SVG com um renderizador próprio, sem navegador e sem `mmdc`. Recusa os outros tipos de diagrama com a lista do que entende, em vez de desenhar pela metade. | Sim | Sim | Sim |
| `email.enviar` | Enviar e-mail de verdade | Manda o e-mail pelo SMTP configurado no `.env` (Gmail: senha de app). Sem `confirmed`, devolve o plano com destinatários, assunto e anexos — e nada sai. Com confirmação e `JARVIS_ACOES=1`, envia com TLS e devolve o resultado. A senha nunca aparece na resposta nem no erro. Anexo só de dentro da área do JARVIS, até 25 MB cada. | Sim | Sim | Sim |
| `google.email` | Enviar pelo Gmail | Usa a API do Gmail com o token OAuth de `JARVIS_GOOGLE_TOKEN` para mandar a mensagem. Sem o token, diz onde gerar e com quais escopos. Confirmação obrigatória; o ID da mensagem volta no resultado. | Sim | Sim | Sim |
| `google.planilha` | Escrever no Google Sheets | Acrescenta linhas numa planilha (até 500 por vez) com o token OAuth. Confirmação obrigatória. Devolve quantas linhas foram atualizadas. | Sim | Sim | Sim |
| `celular.fechar-app` | Fechar um app no celular | Força a parada de um app pelo nome do pacote (`am force-stop`). O aviso é dito antes: fechar descarta o que não estava salvo dentro do app. Exige `JARVIS_ACOES=1`, `JARVIS_HOST_CELULAR=1` e confirmação. | Sim | Sim | Sim |
| `celular.instalar-apk` | Instalar um APK no celular | Instala por `adb install -r` um `.apk` que já está dentro da área do JARVIS. Só `.apk` (o `.ipa` de iPhone não roda no Android), com confirmação e `JARVIS_ACOES=1`. Se o Android recusar, a resposta diz a causa: “Instalar apps desconhecidos” desligado, arquitetura diferente ou assinatura incompatível. | Sim | Sim | Sim |
| `google.listar` | Listar Drive ou Gmail | Lista arquivos do Google Drive (ou mensagens do Gmail, com `pasta` igual a `gmail`) pelo token OAuth. Só leitura: nada é baixado, movido ou apagado. | Não declarados | Não | Não |
| `acoes.estado` | O que o JARVIS pode fazer agora | Diz, sem tocar em nada, o que está ligado e configurado nesta máquina: a trava JARVIS_ACOES, SMTP, token do Google, token do GitHub, embeddings e cada ferramenta externa (pandoc, LibreOffice, ffmpeg, ImageMagick, Graphviz, jadx, apktool, Node, yt-dlp). É o primeiro lugar a olhar quando uma ação responde “falta X”. | Não declarados | Não | Não |
| `google.oauth_desconectar` | Revogar Google Drive do JARVIS | Revoga no endpoint oficial do Google e apaga o refresh token local. Mantém apenas o Client ID público; no APK integrado exige confirmação explícita, e no PC/Termux exige também `JARVIS_ACOES=1`. | Sim | Sim | Sim |

### Backup (4)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `backup.criar` | Criar backup | Compacta os dados num `.zip` com data no nome, grava o SHA-256 ao lado, confere o arquivo logo depois de escrever e recusa acima do teto de tamanho. Backup que não abre não é backup. | Sim | Sim | Sim |
| `backup.listar` | Listar backups | Mostra os `.zip` já criados, com data e tamanho, na pasta escolhida. | Não declarados | Não | Não |
| `backup.planejar` | Planejar backup | Diz o que entraria na cópia (`storage/` sem `.venv`, `node_modules`, `.git` e sem a própria pasta de backups), quanto pesa, o que foi ignorado e se o destino tem espaço. Avisa quando o destino está no mesmo disco dos dados. Não copia nada. | Não declarados | Não | Não |
| `backup.restaurar` | Restaurar backup | Extrai um backup numa pasta **nova e vazia**, recusando caminho que escape da pasta. Nunca sobrescreve o que está em uso. | Sim | Sim | Sim |

### Biblioteca (10)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `biblioteca.buscar` | Buscar na biblioteca | Procura por assunto nas seções de todas as fontes com BM25 e devolve trecho real, seção, página e cobertura do pedido. | Não declarados | Não | Não |
| `biblioteca.correlacoes` | Correlações entre fontes | Mostra termos presentes em duas ou mais fontes e, com um termo, os vizinhos que aparecem junto nas seções — a correlação é medida, não inventada. | Não declarados | Não | Não |
| `biblioteca.ocr` | Estado do OCR | Diz se existe motor de OCR instalado (Tesseract, `winocr` ou RapidOCR), com os idiomas e o comando de instalação. Sem motor, a importação de imagem e de PDF escaneado é recusada com esta explicação. | Não declarados | Não | Não |
| `biblioteca.exportar` | Exportar a fonte em .md | Grava a fonte em `storage/biblioteca/exportadas/<slug>.md` com a ficha (sumário, termos, números, citações) e, opcionalmente, o texto completo com marcação de seção e página. Serve para levar embora ou abrir no Obsidian. | Sim | Sim | Não |
| `biblioteca.digest` | Ficha da fonte | Monta um `SKILL.md` determinístico com sumário, termos mais frequentes, números citados e passagens para conferir, toda linha referenciada à seção ou página. | Sim | Sim | Não |
| `biblioteca.video` | Importar legenda de vídeo | Baixa a legenda já publicada do YouTube, preserva timestamps e registra idioma/procedência numa fonte pesquisável da biblioteca. Requer confirmação porque grava; não faz ASR se captions não existirem. | Sim | Sim | Não |
| `biblioteca.importar` | Importar para a biblioteca | Lê um PDF, EPUB, DOCX, TXT, MD, RST, legenda VTT/SRT ou imagem (foto, print, PNG, JPG, TIF) e grava em seções pesquisáveis em `storage/biblioteca`, com página e título. PDF escaneado ou digitalizado passa pelo OCR quando não sai texto. Não move o original, não usa modelo e não resume. | Sim | Sim | Não |
| `biblioteca.listar` | Listar a biblioteca | Mostra as fontes importadas com tipo, seções, tamanho e data. | Não declarados | Não | Não |
| `biblioteca.remover` | Remover da biblioteca | Apaga as seções gravadas da fonte e tira do índice; o arquivo original não é tocado. | Sim | Sim | Não |
| `biblioteca.sumario` | Índice da fonte | Mostra o índice de uma fonte já importada: cada seção com ordem, página, tamanho, a primeira frase e os cinco termos mais frequentes. É o mapa do livro, sem resumo inventado. | Não declarados | Não | Não |

### Carreira (8)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `carreira.bullets` | Auditar bullets do currículo | Pontua cada conquista por abertura, métrica, voz passiva, clichê e tamanho, e devolve o padrão de reescrita sem inventar conteúdo. | Não declarados | Não | Não |
| `carreira.ats` | Checar compatibilidade ATS | Lints de payload e placar de 100 pontos sobre o HTML, com nota A–F, cobertura de palavras e nada reescrito. | Não declarados | Não | Não |
| `carreira.candidatar` | Enviar a candidatura | Monta a carta com `career.draft_letter` — e **só envia se a própria checagem disser que está pronta**, sem placeholder e com número de fonte. Vai por SMTP com o CV anexo, e o `falta` aparece antes de qualquer tentativa. Formulário web e ATS continuam manuais. | Sim | Sim | Sim |
| `carreira.funil` | Ler o funil de candidaturas | Lê tabela, TSV ou CSV e calcula conversão, coortes mensais, candidaturas paradas e status ilegíveis, com os limites da amostra declarados. | Não declarados | Não | Não |
| `carreira.entrevista` | Planejar entrevista | Transforma os requisitos em perguntas por tipo, cruza com o banco de histórias STAR, aponta lacunas e separa perguntas para a empresa de sinais a esclarecer. | Não declarados | Não | Não |
| `carreira.carta` | Rascunhar carta de apresentação | Exige vaga, currículo e pesquisa; monta 3–4 parágrafos só com conquistas verificáveis e confere clichê, tamanho, número inventado e marcador. | Não declarados | Não | Não |
| `carreira.regras` | Regras da triagem | Mostra bandas, dimensões, níveis de evidência, faixas de nota, estados do funil, pesos do ATS, tipos de empresa e sinais usados pelas skills. | Não declarados | Não | Não |
| `carreira.triagem` | Triar vaga com evidência | Nota 1–5 a partir de cinco dimensões, com bandas de importância, níveis de evidência, tetos declarados, regras duras do perfil e legitimidade do anúncio. | Não declarados | Não | Não |

### Casa (1)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `casa.rede` | Quem está na minha rede | Lista os aparelhos na rede local com IP, MAC, **fabricante** e tipo (Samsung, Apple, PC, TV, câmera, lâmpada smart) — tudo por leitura, **sem senha do roteador**. Compara com a lista de aparelhos seus e aponta os que sobram, sem acusar MAC aleatório (privacidade do iOS/Android) como intruso. Também devolve, sem rodeio, o que a senha do roteador compraria e o que não: ver aparelho desligado, trocar canal, bloquear. Não guarda senha de roteador. | Não declarados | Não | Não |

### Catálogo (4)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `catalogo.carregar` | Carregar catálogo de skills | Lê a planilha CSV de habilidades de terceiros (`skill`, `repo_url`, `vendor`, `category`), tira duplicata e guarda em `storage/catalogo.json` com resumo por categoria e fornecedor. Só grava o índice — não baixa habilidade nenhuma. | Sim | Sim | Sim |
| `catalogo.topico` | Catálogo de um tópico do GitHub | Lê os repositórios de um tópico do GitHub (ex.: `agent-skills`), encontra os `SKILL.md` de cada um e soma tudo ao catálogo local. Uma leva de 12 repositórios gasta 13 dos 60 pedidos por hora do GitHub público. | Sim | Sim | Sim |
| `catalogo.importar` | Importar do catálogo | Escolhe linhas do catálogo e traz o `SKILL.md` de cada uma, achando o caminho pela árvore do repositório. Até 10 por chamada (limite do GitHub sem token: 60 pedidos/hora); o que falhar volta com o motivo. | Sim | Sim | Sim |
| `catalogo.listar` | Listar catálogo | Filtra o catálogo carregado por fornecedor, categoria, palavra ou faixa de rank. Só lê o índice local. | Não declarados | Não | Não |

### Celular (21)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `celular.preparar` | Baixar adb e scrcpy | Baixa o platform-tools do Google e o scrcpy do GitHub para `ferramentas/`, confere o SHA-256 de cada arquivo e extrai recusando caminho que escape da pasta. Não executa nada depois de extrair. | Sim | Sim | Sim |
| `celular.fora-da-rede` | Celular fora da mesma rede (túnel) | Mantém a conexão com o celular quando ele **não está no mesmo Wi-Fi do PC** (4G, outra rede): o túnel do Tailscale dá um IP fixo aos dois e o `adb` conversa por dentro dele. `diagnosticar` (padrão, só leitura) diz se o túnel está instalado e conectado neste PC, lista os aparelhos da rede do túnel e escreve só os passos que faltam. `conectar` roda o `adb connect` no IP do túnel com a porta da Depuração sem fio que o dono leu na tela do celular, e só responde conectado quando o aparelho aparece como `device`. O JARVIS não instala o túnel (precisa da conta do dono e de permissão de administrador) nem adivinha a porta. O `adb` por túnel com o celular em 4G não foi rodado no aparelho do dono: a resposta leva esse limite. | Sim | Sim | Sim |
| `celular.sem-fio` | Depuração por Wi-Fi (sem cabo) | Faz o `adb` falar com o celular por Wi-Fi, das duas formas que existem: **`adb tcpip 5555`** (precisa do cabo uma vez; cai quando o aparelho reinicia) e **Depuração sem fio do Android 11+** (pareamento com código de seis dígitos, sem cabo em momento nenhum). Ações: `listar` (quem está na rede e quem o adb alcança, com o `serial` pronto para escolher), `estado` (retrato de quem está por cabo e por rede), `ligar`, `parear`, `conectar`, `desconectar`, `explicar`, `chamar_pelo_celular` (liga o túnel `adb reverse`: o celular abre o JARVIS em `localhost` e **o microfone funciona**, porque o navegador trata localhost como contexto seguro). Na Depuração por Wi-Fi o Android **sorteia a porta** e a anuncia por mDNS: varrer a 5555 não acha o aparelho, o anúncio acha. Não adivinha IP nem porta: os valores vêm do anúncio do aparelho ou da tela do celular, e chutar significa conectar no aparelho errado da casa. Ligar o modo rede exige `confirmado: true` — muda o `adbd` do aparelho. | Sim | Sim | Não |
| `celular.rede` | Dispositivos na rede local (quem está no Wi-Fi) | Se o aparelho está conectado no Wi-Fi de casa, responde se dá para entrar nele e acessar pela rede sem cabo: varre a rede local (só leitura) e mostra o IP, o MAC, o nome e as portas abertas de cada dispositivo, marcando o que tem prefixo Samsung e o que tem a 5555 do adb sem fio. Diz sem rodeio que o Wi-Fi não substitui o cabo — o Android não abre porta nenhuma sem Depuração USB já ligada (ou sem `adb tcpip 5555` feito antes pelo cabo) — e que derrubar o Wi-Fi para o aparelho reconectar, ou cair a rede e voltar, não dá acesso a ele. | Não declarados | Não | Não |
| `celular.status` | Estado do celular | Mede o aparelho de verdade: roda `adb devices -l` (só leitura), diz se está autorizado, com depuração desligada ou sem cabo, e consulta a USB do Windows quando o adb não vê nada. Traz também onde estão `adb` e `scrcpy`. Nada é alterado no aparelho. | Não declarados | Não | Não |
| `celular.jogo` | Jogo no celular: reconhecer e adaptar os controles | Reconhece o app que está na frente da tela do celular e adapta os controles a ele: cada tecla do PC que o dono escolher vira um toque no botão do jogo. `reconhecer` (padrão, só leitura) diz qual app está na tela e se já há controles para ele; `listar` mostra os jogos ensinados. `aprender` espera o dono tocar (e segurar um segundo) no botão do jogo e lê onde o dedo encostou; `salvar` liga aquele ponto a uma tecla; `esquecer` apaga uma tecla ou o jogo inteiro. `ligar` abre a conexão de toque e, no Windows, o gancho que ouve o teclado do PC — enquanto o jogo estiver na tela do celular, as teclas aprendidas viram toque; `desligar` devolve o teclado ao normal. `tocar` dá um toque de teste numa tecla. O JARVIS não adivinha o nome do jogo (reconhece o pacote do app) nem inventa ponto: se o aparelho não publicar o toque, a captura falha e a tela tem o ajuste manual. O gancho de teclado só existe no Windows; fora dele, as teclas funcionam com a página do JARVIS em foco. O toque no aparelho e o gancho no Windows foram testados com dublês, não no aparelho do dono. | Sim | Sim | Sim |
| `celular.mapeamento` | Mapeamento de teclas (teste do toque) | O primeiro tijolo do mapeamento de teclas para jogar: abre uma segunda conexão de controle com o `scrcpy-server` do aparelho (`video=false`, só controle) e **injeta um arrasto curto** no meio da tela (com a bolinha branca do toque, que é restaurada depois), conferindo se o servidor continua de pé. É o que o scrcpy faz com o clique do mouse, só que por conexão própria. **Não** é o mapeamento pronto: ler as teclas do PC e o mapa de cada jogo vêm depois que este teste passar no aparelho. O formato do toque foi conferido na fonte do scrcpy 5.0.1; em outra versão, ele recusa em vez de adivinhar. `explicar` não toca em nada. | Sim | Sim | Sim |
| `celular.audio` | Microfone e áudio do celular | Investiga o áudio do aparelho pelo `adb shell dumpsys audio` (só leitura) e diz o que encontra, sem chutar. Serve para o caso que o dono descreveu: **a ligação funciona, mas o Chrome e a nota de voz do WhatsApp não gravam**. Ligação e gravação usam perfis de áudio diferentes no Android, e dois defeitos explicam essa diferença: (1) o áudio preso em **modo de chamada** por um assistente de voz que segurou o microfone; (2) **fone fantasma** — o sistema achando que há headset/USB-C/Bluetooth plugado e mandando a gravação para um microfone que não existe (fiapo no conector faz isso). Quando os dois estão limpos, a resposta diz isso com todas as letras e aponta para permissão de app e para o Gravador de Voz da Samsung (o teste que separa app de aparelho). Não conserta o aparelho: mede e diz o próximo passo honesto. | Não declarados | Não | Não |
| `celular.eventos` | O que passou na USB (histórico do Windows) | Lê o log de eventos do Windows (canal System, sem precisar de administrador) e mostra o que o sistema registrou de USB/PnP nos últimos minutos — inclusive um aparelho que apareceu por menos de um segundo, que a vigia de 2 s pode não pegar. Diz se algum evento cita Samsung, VID_04E8 ou Android, e o que isso significa: com mau contato no conector, o aparelho pisca e some. | Não declarados | Não | Não |
| `celular.varredura` | Passar o JARVIS por todo o celular (um comando) | Junta numa passada só o que estava espalhado em três abas: o que o aparelho é (anatomia), o que está errado (scanner, com a medida) e o mapa de pastas e partições que o Android publica sem root. Diz também, de uma vez, o que **não** dá sem root — /data/data, /data/system, partição de boot e memória de outro app — para ninguém prometer acesso total. Só leitura: não copia arquivo (isso é celular.puxar, com confirmação), não instala, não abre tela e não usa root. Falha parcial não derruba o relatório: a leitura que não respondeu entra em 'leituras que não responderam' com o motivo. | Não declarados | Não | Não |
| `celular.otg` | PC como teclado e mouse do celular (sem OTG) | Para quando o toque da tela morreu: o PC envia teclas e cliques pelo cabo USB com `scrcpy --otg`, e voce opera o Android sem encostar no vidro. Nao precisa de adaptador OTG nem de mouse. Traz os passos (destravar digitando o PIN, 7 toques em Numero da versao, ligar a Depuracao USB), os atalhos que o Android entende (Tab, setas, Enter, Esc) e o aviso do driver libusb no Windows. So leitura: nada e executado. | Não declarados | Não | Não |
| `celular.plano` | Plano para destravar o celular sem tela | Mede o aparelho com `adb devices` e monta o caminho exato para o estado encontrado — inclusive quando a Depuração USB nunca foi ligada. Traz os comandos, a sequência de teclas do `scrcpy --otg`, o TalkBack, a tela de teste e o limite do flash sem Desbloqueio OEM. | Não declarados | Não | Não |
| `celular.puxar` | Resgatar fotos e documentos do celular | Copia por `adb pull` as pastas de mídia permitidas (DCIM, Pictures, Download, Documents, Movies, Music, WhatsApp, Telegram) para dentro da raiz de dados. Não lê `/data`, não copia chave de aplicativo e não apaga nada no aparelho. | Sim | Sim | Sim |
| `celular.diagnostico` | Scanner do celular: o que está errado e o que fazer | Mede o aparelho por adb (só leitura) e transforma a leitura em achados: armazenamento cheio, pouca memória livre, bateria gasta (capacidade de fábrica pelo `charge_full`/`charge_full_design`), aquecimento com throttling, patch de segurança antigo, app travando no logcat, build de teste e root. Cada achado traz a medida, a causa provável, o passo a passo que a pessoa executa e o limite — e as otimizações dizem quando o ganho não foi medido. Com o relato do dono (tela que trava, frame lento, tela que se mexe sozinha, só parar ao apagar a tela), cruza o relato com a medida e devolve as suspeitas em ordem, cada uma com o teste mais barato. Não desinstala, não limpa cache, não muda ajuste e não reinicia: quem mexe é você, na tela do aparelho. | Não declarados | Não | Não |
| `celular.orientacao` | Tela do celular: vertical ou horizontal | Gira a **tela do aparelho** de verdade (`cmd window user-rotation lock 0\|1`, com o par `accelerometer_rotation`/`user_rotation` em Android antigo) e a janela do espelho acompanha — inclusive com o espelho já aberto. `auto` devolve a rotação automática do celular. É o mesmo que o atalho `Alt+R` do scrcpy faz, sem precisar decorar atalho. Não é o `--orientation` do scrcpy, que só deita a imagem no PC e deixa o conteúdo de lado. App que só funciona em uma posição (jogo travado em retrato) aparece deitado dentro da tela girada: não é erro. | Sim | Sim | Sim |
| `celular.cartao` | Tirar as fotos do celular pelo cartao microSD (sem conector) | Para quando o conector do celular perdeu os pinos de dados — testado em todos os angulos e com cabos que passam dados em outro aparelho, e o Windows nao ve nada. Nao ha driver que conserte pino, e sem dados na USB nao existe `scrcpy`, `adb` nem MTP. A saida de graca: o cartao microSD sai do aparelho, entra no leitor e as fotos vem para o PC com `resgatar-cartao.bat` (mostra o que vai copiar antes, progresso com velocidade e tempo restante, e pula o que ja existe). O cartao e tratado como somente leitura. Diz o limite sem rodeio: o que estava na memoria interna so sai com o conector funcionando. | Não declarados | Não | Não |
| `celular.acesso` | Usar o JARVIS no celular | Diz se o celular alcança o JARVIS e qual endereço digitar — nunca `127.0.0.1`, que no celular aponta para o próprio celular. Explica o bloqueio do microfone: em `http://` numa rede o navegador **não entrega áudio** (exige HTTPS ou localhost), e um APK que abra a mesma página herda a mesma regra. | Não declarados | Não | Sim |
| `estudo.tela-pc` | Ver a tela do PC no celular | O **vice-versa** do espelhamento: o `scrcpy` mostra o Android no PC, mas não o contrário. Esta skill captura a tela do PC e serve a imagem ao navegador do celular, com o token do host (tela do PC mostra senha e extrato — link aberto não é opção). É foto sob demanda, não vídeo em tempo real. Guarda só a última, sempre com o mesmo nome. | Sim | Não | Sim |
| `celular.espelhar` | Ver o celular na tela do PC | Abre o `scrcpy`: a tela do celular vira uma janela do Windows, com mouse e teclado do PC — funciona mesmo com o painel quebrado, desde que a depuração já esteja autorizada. Depois de aberto, o JARVIS **vigia o console**: se a conexão cair, ele reconecta e reabre sozinho com as mesmas opções; se a imagem quebrar, ele fecha a janela ruim e reabre mais leve. `celular.status` traz a saúde do espelho (`espelho`: aberto, saúde, quadros por segundo, quadros pulados, reaberturas). Exige `JARVIS_HOST_CELULAR=1` e confirmação. | Sim | Sim | Sim |
| `celular.formatar` | Zerar o celular pelos botoes (sem tela e sem cabo) | Para quando o toque morreu e a porta USB perdeu os dados: o unico caminho que sobra e o recovery de fabrica, que se opera com Volume e Power. Entrega o roteiro passo a passo (desligar, Volume Cima + Home + Power, wipe data/factory reset, Yes, Reboot) com pausa em cada etapa e o que fazer se os tres botoes nao entrarem. Antes de tudo, a pergunta que decide: a senha da conta Google que esta no aparelho, porque depois do reset o Android exige a mesma conta (FRP) e sem ela o celular para na tela de conta nem com a tela consertada. Diz sem rodeio o que o reset NAO resolve: o toque, os dados da USB e o fato de o J7 Prime nao ter DeX (DeX exige USB-C com video, do S8 em diante). Nada e executado: quem aperta os botoes e a mao. | Sim | Sim | Não |
| `celular.controle` | “100% de acesso”: até onde o JARVIS chega | Responde o pedido de acesso total em cinco degraus, com o que cada um ganha, exige e custa: 1) cabo + Depuração USB (o que já funciona), 2) ADB pela rede, 3) root, 4) flash de sistema, 5) explorar falha de segurança. Mede o degrau atual do aparelho e diz: o JARVIS vai até o 2, e não faz 3, 4 nem 5 — porque a mesma porta que lê a sua conversa lê a senha do seu banco. Nada é executado. | Não declarados | Não | Não |

### Ciência (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `ciencia.regras` | Catálogo de ciência | Publica benchmarks de efeito, critérios do ICH M10, fórmulas de poder, LOD e LOQ, diretrizes por tipo de estudo, itens de desenho e reprodutibilidade e a lista do que ficou de fora. | Não declarados | Não | Não |
| `ciencia.manuscrito` | Completude do manuscrito | Confere seções IMRaD, itens da diretriz do tipo de estudo (CONSORT, STROBE, STARD, PRISMA, ARRIVE) e afirmações que excedem o desenho; declara que completude não é qualidade. | Não declarados | Não | Não |
| `ciencia.desenho` | Desenho do estudo | Lê os métodos e cobra os itens que decidem validade: randomização, sigilo da alocação, cegamento, controle concorrente, unidade de inferência, desfecho primário, justificativa amostral e pré-registro; aponta pseudorreplicação. | Não declarados | Não | Não |
| `ciencia.amostra` | Dimensionar estudo | Calcula amostra e poder para duas proporções ou duas médias, com razão de alocação, correção de Bonferroni, efeito de desenho por cluster e inflação por perda; recusa poder abaixo de 80% e efeito de convenção pequena. | Não declarados | Não | Não |
| `ciencia.estatistica` | Relato estatístico | Confere o parágrafo de resultados: p exato, p = 0 inexistente, estatística sem graus de liberdade, efeito e intervalo ausentes, n, percentual com amostra pequena, equivalência sem margem e intervalo invertido. | Não declarados | Não | Não |
| `ciencia.reprodutibilidade` | Reprodutibilidade do material | Confere dado, código, versões, semente, ambiente, registro, identificadores e licença no relato; aponta acesso apenas sob solicitação e restrição sem motivo declarado. | Não declarados | Não | Não |
| `ciencia.validacao` | Validação de método analítico | Calcula recuperação e RSD por nível, separa repetibilidade de precisão intermediária, ajusta R², LOD e LOQ pela curva e compara com o critério do ICH M10 da modalidade ou com o limite informado. | Não declarados | Não | Não |

### Conectores (4)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `conectores.whatsapp-link` | Abrir conversa do WhatsApp | Monta o link da conversa no WhatsApp Web com o texto já no campo (o 55 do Brasil entra sozinho). Não envia: quem aperta Enter é você. É o máximo sem API paga. | Não declarados | Não | Não |
| `conectores.estado` | Estado dos conectores | Diz o que está ligado: caixa de e-mail por IMAP (somente leitura), Gmail pela sessão do navegador e WhatsApp. Para cada um, o nível e o que falta — sem prometer o que não existe. | Não declarados | Não | Não |
| `conectores.whatsapp-ler` | Ler conversa exportada | Lê o `.txt` que o próprio WhatsApp exporta (Conversa → ⋮ → Mais → Exportar conversa) e devolve quem falou, quando e o quê. É o único jeito honesto de o JARVIS ler mensagens sem violar os termos do WhatsApp. | Não declarados | Não | Não |
| `conectores.email-triar` | Triar a caixa ao vivo | Entra na sua caixa por IMAP em modo **somente leitura** (`EXAMINE`, `BODY.PEEK`), lê assunto, remetente e data dos e-mails recentes e aplica as mesmas regras determinísticas do correio: intimação 100, fatura 85, governo 75, segurança 70. Nada é marcado como lido, apagado ou enviado. | Não declarados | Não | Não |

### Confiança (8)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `confianca.instalacao` | Caminho de instalação | Lê a receita e aponta versão flutuante, download que executa, sudo, gancho de instalação, clone sem tag, host fora de registro conhecido, instalação global e material depreciado. | Não declarados | Não | Não |
| `confianca.regras` | Catálogo de confiança | Publica hosts aceitos, vocabulário de ferramentas e capacidades, os quinze padrões de risco com peso, os quatro níveis, as afirmações que exigem prova, as dez regras do índice e o que ficou de fora. | Não declarados | Não | Não |
| `confianca.duplicata` | Duplicata e clone | Compara as entradas do índice por nome, distância de edição, sufixo de clone e descrição: aponta nome repetido, link repetido, nome parecido, variação de teste ao lado do original e descrição idêntica em skills diferentes. | Não declarados | Não | Não |
| `confianca.ficha` | Ficha da skill | Lê o SKILL.md e devolve a ficha normalizada: nome em kebab-case, descrição com gatilho, licença, versão, autoria, ferramentas, variáveis de ambiente e binários; aponta o que falta para a skill ser instalável e roteável. | Não declarados | Não | Não |
| `confianca.permissao` | Permissão declarada e usada | Compara as ferramentas que a ficha concede com as capacidades que o corpo indica usar: execução, leitura, escrita, rede, navegador, mensagem e agendamento; aponta capacidade usada sem declaração, permissão ociosa e escopo total. | Não declarados | Não | Não |
| `confianca.risco` | Risco da skill | Varre comando destrutivo, download que executa, leitura de credencial, envio para fora, injeção de instrução, ofuscação, desligamento de proteção, privilégio, persistência e segredo em claro; nota o risco de 0 a 100 e recusa promessa de oficial, auditoria, obrigação e milagre sem prova. | Não declarados | Não | Não |
| `confianca.pacote` | Varredura estática de pacote | Varre recursivamente arquivos textuais de uma pasta local de skill atrás de riscos e mostra hash e caminho de cada arquivo; não executa código, não segue links simbólicos nem abre credenciais. | Não declarados | Não | Não |
| `confianca.indice` | Índice de skills | Confere um índice em Markdown contra as regras do próprio repositório de origem: host canônico, descrição de até dez palavras, formato da linha, duplicata, nome em kebab-case, link válido, escopo declarado e contagem por categoria. | Não declarados | Não | Não |

### Conserto (3)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `conserto.dossie` | O dossiê para corrigir de primeira | Junta o erro, o trecho do código com número de linha, a docstring que diz para que o módulo serve, o teste existente e as guardas do projeto num texto único. É o que faz a correção sair em uma tentativa em vez de dez — para você, para mim ou para um modelo. Só lê e monta texto. | Não declarados | Não | Não |
| `conserto.diagnosticar` | Onde quebrou e por quê | Lê o último erro interno do diário (`storage/erros.jsonl`) — ou um traceback que você cole — e diz o arquivo, a linha, a função, o trecho do código em volta, a causa classificada por regra (permissão, arquivo ausente, chave ausente, codificação, rede, timeout…) e se aquele módulo tem teste. Não escreve nada e não chama modelo: é leitura pura sobre o erro que já aconteceu. | Não declarados | Não | Não |
| `conserto.propor` | Propor o patch do erro | Pede a um modelo (o mesmo provedor de `JARVIS_AI_API_KEY`) um diff unificado a partir do dossiê, e devolve o diff já passando pela régua do `evoluir.*`: o diff aplica, qual o risco e quais guardas ele viola. Não escreve nada no código — quem ensaia é `evoluir.ensaiar` (numa cópia, rodando a suíte real) e quem aplica é `evoluir.promover`, com token. Sem chave, recusa em vez de inventar correção. | Sim | Sim | Não |

### Contexto (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `contexto.regras` | Catálogo de contexto | Publica dialetos, fórmulas de imagem e mídia, precedência da reserva, agrupamento em turnos, escalada de stub, marcadores, limites de texto e mensagens e o que ficou de fora. | Não declarados | Não | Não |
| `contexto.corte` | Corte do histórico | Agrupa a conversa em turnos atômicos, preserva sistema e últimos turnos e remove do começo até caber na sala; nunca parte um turno de ferramenta e marca o bloco removido com o convite ao resumo. | Não declarados | Não | Não |
| `contexto.tokens` | Estimativa de tokens | Mede a conversa com estimativa lexical e as fórmulas de imagem por dialeto (Anthropic, OpenAI, Google, Ollama) e de áudio/vídeo por segundo; aponta anexo em base64, imagem sem dimensão, mídia sem duração e mensagem acima de 20 mil tokens. | Não declarados | Não | Não |
| `contexto.higiene` | Higiene do histórico | Valida o que o provedor exige: remove resultado de ferramenta sem chamada, injeta marcador para chamada sem resultado, garante que a primeira mensagem seja do usuário e aponta id repetido, ferramenta sem id e mensagem vazia. | Não declarados | Não | Não |
| `contexto.orcamento` | Orçamento da janela | Divide a janela entre prompt e resposta com a precedência da reserva (explícita, assistente, teto do modelo só no Anthropic), aplica o piso de 20% da entrada e a margem, e diz se a conversa cabe com a pressão em relação ao limiar de compactação. | Não declarados | Não | Não |
| `contexto.resumo` | Resumo de retenção | Prepara a memória que substitui o trecho cortado: estuba saídas de ferramenta acima do limiar, troca anexo por marcador e lista decisão, número, caminho e pendência que precisam sobreviver, dentro do orçamento do resumo. | Não declarados | Não | Não |
| `contexto.uso` | Uso e custo | Ancora o contexto a partir de entrada, saída e total (com o prompt inicial do Gemini), calcula custo por milhão e o custo repetido em hops, e aponta total menor que a entrada, cache acima da entrada e janela ultrapassada. | Não declarados | Não | Não |

### Continuidade (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `continuidade.regras` | Catálogo de continuidade | Publica os arquivos do plano, os dois formatos de status, os seis eventos, os cinco guardas do portão, o orçamento da injeção, as doze regras e os limites. | Não declarados | Não | Não |
| `continuidade.fases` | Fases do plano | Lê `### Phase` nos dois formatos de status, conta por formato como o portão conta, e aponta fase sem status, status duplicado, critério aberto em fase concluída e ordem quebrada. | Não declarados | Não | Não |
| `continuidade.injecao` | Injeção por turno | Monta o bloco reinjetado com as seções prioritárias e a fase ativa, corta no orçamento em linha inteira, normaliza o relógio para o prefixo ficar estável e devolve o hash do plano. | Não declarados | Não | Não |
| `continuidade.livro` | Livro de execução | Valida o `ledger-<agente>.jsonl`: JSON por linha, seis eventos, tick inteiro e crescente, resumo de até 200 caracteres sem quebra, agente sanitizado, lacuna e ordem. | Não declarados | Não | Não |
| `continuidade.medico` | Médico do diretório | Diagnostica o conjunto de planos: arquivo obrigatório faltando, plano sem livro ou atestação, título duplicado, plano ativo inexistente e ambiguidade quando dois planos têm fase aberta. | Não declarados | Não | Não |
| `continuidade.portao` | Portão de conclusão | Aplica os cinco guardas do bloqueio de parada — opt-in `gate`, fase em andamento, parada não forçada, teto de bloqueios e avanço do livro — e devolve `block` ou `allow` com o guarda que decidiu. | Não declarados | Não | Não |
| `continuidade.retomada` | Retomada após /clear | Cruza plano, progresso e achados, aponta divergência de status entre as duas fontes, registra sem data e fase sem registro, e responde as cinco perguntas de reboot. | Não declarados | Não | Não |

### Conversa (6)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `conversa.manter` | Como a conversa não morre | Seis princípios (pergunta aberta com a sua parte, escuta ativa, ritmo, assunto que rende, encerrar no alto, próximo passo), um exemplo de resposta ruim × boa e, se você colar a mensagem, o que nela pesa: tamanho, número de perguntas, cobrança. Não adivinha o que ela pensa. | Não declarados | Não | Não |
| `conversa.convidar` | Como chamar para sair | Estrutura do convite (o que é, quando, por que com ela, saída fácil), exemplos concretos, o que não fazer e como receber um não. Se você disser o programa que pensou, ele entra no convite. | Não declarados | Não | Não |
| `conversa.abrir` | Como começar uma conversa | Aberturas por contexto (app, festa, academia, trabalho, rua, curso) com o princípio de cada uma e o que evitar. Não é script de sedução: é sobre o mundo primeiro, e sobre aceitar que a conversa pode não ir adiante. Se você contar o interesse em comum, ele vira uma abertura específica. | Não declarados | Não | Não |
| `conversa.limites` | O que o JARVIS não escreve | A lista explícita do que ele recusa (neg, insistir depois do não, chantagem emocional, personagem falso, técnicas de confundir, vigiar) com o motivo de cada um — e o que funciona no lugar. | Não declarados | Não | Não |
| `conversa.revisar` | Revisar a mensagem antes de mandar | Olha a sua mensagem: tamanho, quantas perguntas, cobrança, pressão, elogio ao corpo antes da hora, maiúsculas, emojis. Devolve problemas e sugestões — e o lembrete de que ele não sabe o que ela vai responder. Não reescreve por você. | Não declarados | Não | Não |
| `conversa.ler` | Sinais de interesse e de desconforto | Lista os sinais dos dois lados, a regra que vale mais que todos (sinal é ambíguo, palavra não é), o que é consentimento e o que fazer se ela sumir. Não é detector de sentimento. | Não declarados | Não | Não |

### Correio (5)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `correio.gmail-busca` | Busca pronta no Gmail | Monta o link de uma busca do Gmail já filtrada (faturas, intimações, governo, segurança ou não lidos importantes). O filtro roda no seu navegador logado — nada é lido pelo JARVIS e nenhuma chave é pedida. | Não declarados | Não | Não |
| `correio.arquivos` | Correio exportado | Lista os `.eml` e `.mbox` disponíveis em `storage/correio` (ou na pasta downloads) — o que você exportou do Gmail. Só lê nome, formato e tamanho. | Não declarados | Não | Não |
| `correio.padroes` | Meu jeito de escrever | Mede só as mensagens enviadas: saudação, fecho, assinatura, tamanho médio, uso de lista. Serve de base para o rascunho sair no seu estilo. | Não declarados | Não | Não |
| `correio.rascunho` | Rascunhar e-mail no seu estilo | Escreve um e-mail novo copiando o seu padrão (saudação, fecho, assinatura) e os pontos que você ditar. Devolve texto para revisar — não envia nada e não fala com o Gmail. | Não declarados | Não | Não |
| `correio.triar` | Triar e-mail por importância | Lê os e-mails exportados e classifica por regra determinística: intimação/processo, fatura/boleto (com vencimento), governo, segurança, pessoal e newsletter. Ordena por prioridade. Não conecta no Gmail. | Não declarados | Não | Não |

### Cultura (4)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `cultura.baixar` | Baixar livro do Gutenberg | Puxa o `.txt` de uma obra em domínio público, tira o cabeçalho legal do Gutenberg e guarda na biblioteca local — de onde `biblioteca.buscar` e `biblioteca.resumir` já leem. | Sim | Sim | Sim |
| `cultura.buscar` | Buscar livro livre | Procura livro por título ou autor no Project Gutenberg (via Gutendex) ou na Open Library, sem chave, e devolve o endereço do texto completo quando ele existe. | Não declarados | Não | Não |
| `cultura.fontes` | Fontes de livros livres | Mostra onde baixar livro completo e gratuito — Gutenberg, Standard Ebooks, Open Library, Wikisource, Domínio Público, LibriVox e DOAB — com o que cada um tem, a licença e o que precisa (quase sempre nada). | Não declarados | Não | Não |
| `cultura.persona` | Persona de escrita a partir de um livro | Mede o estilo de um livro da biblioteca — tamanho de frase, diálogo, pontuação, vocabulário — e monta um cartão de escrita com regras e limites. Não imita o autor nem inventa citação. | Sim | Sim | Sim |

### Curadoria (6)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `curadoria.catalogo` | Agrupar catálogo | Lê o CSV, valida categoria e subcategoria contra a configuração, encontra órfãs, vazias e nunca checadas, e devolve a árvore na ordem editorial. | Não declarados | Não | Não |
| `curadoria.higiene` | Auditar higiene da lista | Confere ID único, link válido, duplicata, data de inclusão, checagem antiga, estagnação sem justificativa e o estilo de cada descrição. | Não declarados | Não | Não |
| `curadoria.regras` | Catálogo de curadoria | Mostra o schema de 12 colunas, as categorias de exemplo, as regras de elegibilidade, estilo e licença, as proteções e o checklist de higiene. | Não declarados | Não | Não |
| `curadoria.ticker` | Comparar estrelas | Compara dois snapshots `dono/repo,estrelas`, aplica as proteções contra imitação de produto e cópia de código-fonte, e ordena por variação. | Não declarados | Não | Não |
| `curadoria.readme` | Gerar README do catálogo | Deriva o README do CSV: sumário com âncoras do GitHub, seções na ordem da configuração, uma linha por recurso e rodapé com a data. Nada é editado à mão. | Não declarados | Não | Não |
| `curadoria.entrada` | Validar entrada de catálogo | Checa os seis campos, a URL, a categoria, a elegibilidade (14 dias com atividade ou 100 estrelas), a licença e o estilo da descrição, e devolve a linha CSV com ID opaco. | Não declarados | Não | Não |

### Dados (1)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `data.calculate` | Calculadora Python | Resolve expressões por uma árvore sintática segura, sem executar código. | Não declarados | Não | Não |

### Diagramas (14)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `editorial.entrega` | Aplicar contrato de entrega | Verifica SVG acessível, viewBox do preset, min-width, rolagem local, impressão, rampa tipográfica e movimento opcional. | Não declarados | Não | Não |
| `diagram.library` | Catálogo de diagramas | Mostra os dez tipos com orçamento, os vocabulários de nó, relação e preset, os formatos e os limites do IR. | Não declarados | Não | Não |
| `editorial.catalogo` | Catálogo editorial | Mostra os 45 tipos com orçamento, os nove padrões, os doze papéis de cor, os presets, as rampas e as seis regras de conector. | Não declarados | Não | Não |
| `diagram.legend` | Compor legenda e preset | Lista as quatro variantes de relação, os quatro presets com contraste medido e aponta legenda oculta ou movimento em excesso. | Não declarados | Não | Não |
| `editorial.conector` | Conferir regras de conector | Mede as seis regras obrigatórias na geometria declarada: ortogonal, folga de rótulo, sobreposição, leque, trânsito e máscara. | Não declarados | Não | Não |
| `diagram.render` | Desenhar o diagrama | Gera HTML autocontido com SVG inline, SVG puro ou exporta Mermaid, texto e DOT — sem navegador e sem runtime. | Não declarados | Não | Não |
| `diagram.type` | Escolher o tipo de diagrama | Lê o pedido, pontua os dez tipos por sinal e devolve a escolha, os concorrentes e um esqueleto JSON para colar. | Não declarados | Não | Não |
| `editorial.tipo` | Escolher tipo e padrão editoriais | Lê o pedido, pontua os 45 tipos e os nove padrões semânticos, fixa orçamento, preset e rampa e devolve o plano antes de desenhar. | Não declarados | Não | Não |
| `editorial.lint` | Lint editorial do arquivo | Aplica os doze anti-padrões ao HTML ou SVG: sombra, raio grande, mono total, rótulo sem máscara, diagonal e acento em excesso. | Não declarados | Não | Não |
| `diagram.layout` | Medir o layout | Posiciona os nós de forma determinística e mede cruzamentos, colisões, folga de rótulo, leque e largura de canvas. | Não declarados | Não | Não |
| `editorial.importar` | Redesenhar com recibo | Lê draw.io, Mermaid ou Excalidraw, aplica a escada de degradação e devolve o recibo de fidelidade com os quatro discos de saída. | Não declarados | Não | Não |
| `editorial.marca` | Resolver marca em papéis | Converte os tokens da marca em papéis semânticos e mede o contraste WCAG de cada um, propondo o menor ajuste que passa. | Não declarados | Não | Não |
| `diagram.delivery` | Rodar o contrato de entrega | Executa os gates validar, entregar e checar em ordem, para no primeiro erro e declara o que não foi verificado. | Não declarados | Não | Não |
| `diagram.spec` | Validar a especificação | Confere título, ids, pontas, hierarquia, datas e orçamentos do IR e devolve achados em quatro partes com o IR normalizado. | Não declarados | Não | Não |

### Direção de arte (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `taste.copy` | Auditar deck de copy | Mede título, apoio, corpo, ações e navegação, e aponta formas proibidas, micro-tipografia e texto de exemplo. | Não declarados | Não | Não |
| `taste.argument` | Auditar o argumento | Confere afirmações e provas seção a seção, o orçamento do título, a ação principal e o vocabulário de catálogo. | Não declarados | Não | Não |
| `taste.library` | Biblioteca de direção | Mostra direções, setores, tons, papéis de seção, dimensões do júri, tetos e ondas de tells usados pelas skills. | Não declarados | Não | Não |
| `taste.judge` | Calcular júri ponderado | Pondera design 40, usabilidade 30, criatividade 20 e conteúdo 10, aplica os tetos declarados e devolve a banda, a perda e a ordem de correção. | Não declarados | Não | Não |
| `taste.tells` | Confrontar com o registro de tells | Reconhece motivos datados em três ondas (2023, 2024–2025, 2026) e devolve a onda dominante, a contramedida e o registro completo. | Não declarados | Não | Não |
| `taste.direction` | Sortear direção de arte | Sorteia três direções determinísticas por setor, tom e ativos e entrega a ficha da escolhida com seções, paleta, tipo, armadilhas e redesenhos justificados. | Não declarados | Não | Não |
| `taste.lint` | Varrer regras caseiras | Aplica 29 regras lexicais de gosto a HTML ou CSS, com isenções para código, tabelas, formulários e data-ui, em modo página ou app. | Não declarados | Não | Não |

### Documentos (3)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `document.create` | Criar documento | Cria DOCX, XLSX, PPTX ou PDF localmente, com simulação e confirmação. | Sim | Sim | Sim |
| `document.read` | Ler documento Office ou PDF | Extrai texto de DOCX, XLSX, PPTX e PDF confinados, com limites de expansão. | Não declarados | Não | Não |
| `pdf.merge` | Mesclar PDFs | Combina de 2 a 10 PDFs da área isolada em um novo documento confirmado. | Sim | Sim | Sim |

### Engenharia (8)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `engineering.webvitals` | Avaliar Core Web Vitals | Classifica LCP, INP e CLS informados e distingue laboratório de dados de campo. | Não declarados | Não | Não |
| `engineering.release` | Avaliar gate de release | Bloqueia checklists incompletos e organiza evidências sem executar deploy ou verificações. | Não declarados | Não | Não |
| `engineering.adr` | Criar ADR | Documenta contexto, decisão, alternativas e consequências em Markdown para revisão. | Não declarados | Não | Não |
| `engineering.spec` | Criar especificação | Organiza objetivo, requisitos, aceite e limites em um rascunho que exige aprovação humana. | Não declarados | Não | Não |
| `engineering.threat-model` | Criar modelo de ameaças | Aplica STRIDE às fronteiras declaradas e gera casos de abuso para revisão. | Não declarados | Não | Não |
| `engineering.tests` | Desenhar matriz de testes | Transforma critérios em casos unitários, negativos, integração e regressão; não executa testes. | Não declarados | Não | Não |
| `engineering.plan` | Planejar fatias verticais | Ordena tarefas e dependências, detecta ciclos e inclui checkpoints sem executar comandos. | Não declarados | Não | Não |
| `engineering.review` | Revisar código estaticamente | Encontra padrões conhecidos com linha e severidade, sem executar código ou declarar aprovação. | Não declarados | Não | Não |

### Engenharia enxuta (5)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `lean.ladder` | Aplicar a escada lean | Classifica o menor caminho declarado (reuso, plataforma, dependência, uma linha, mínimo) e cobra evidência por degrau. | Não declarados | Não | Não |
| `lean.audit` | Auditar código lean | Varre uma pasta de código sem executar nada e ordena achados por correção, teste, duplicação e superfície morta. | Não declarados | Não | Não |
| `lean.debt` | Levantar dívida de atalhos | Coleta marcadores shortcut:/ponytail: e sinaliza os que não declaram quando revisar. | Não declarados | Não | Não |
| `lean.review` | Revisar mudança lean | Lê diff ou trecho e aponta risco, teste ausente, duplicação e reimplementação de plataforma, com correção e risco de ignorar. | Não declarados | Não | Não |
| `lean.testar` | Rodar a suíte de verdade | Roda `pytest` (rápido ou completo) ou `npm test` numa pasta dentro da área do JARVIS, com tempo limite e saída cortada. Devolve código de saída, se passou e as últimas linhas. Sem `confirmed`, só mostra o comando. | Sim | Sim | Sim |

### Engenharia reversa (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `reverse.javascript` | Analisar JavaScript/Electron | Mapeia módulos, imports, rotas, IPC e fronteiras Electron por análise estática, sem executar código. | Não declarados | Não | Não |
| `reverse.compare` | Comparar artefatos | Compara identidade, seções, entradas, imports e strings sem alegar equivalência comportamental. | Não declarados | Não | Não |
| `reverse.descompilar` | Descompilar APK de verdade | Roda `jadx` (código Java) ou `apktool` (recursos e smali) sobre um artefato da área reversa e grava o resultado numa pasta dela. Nada é executado. Sem a ferramenta instalada, diz onde baixar em vez de falhar calado. | Sim | Sim | Sim |
| `reverse.strings` | Extrair strings | Localiza strings ASCII e UTF-16LE com offsets, sem interpretar ou executar o artefato. | Não declarados | Não | Não |
| `reverse.inspect` | Inspecionar artefato | Identifica formato, SHA-256, entropia e contagens estruturais sem executar o arquivo. | Não declarados | Não | Não |
| `reverse.layout` | Ler layout binário | Lista seções, segmentos, entradas e imports de ELF, PE, Mach-O, ZIP/APK/ASAR, WASM e PDF. | Não declarados | Não | Não |
| `reverse.entropy` | Medir entropia por blocos | Calcula entropia e classifica regiões comprimidas ou cifradas sem descompactar nada. | Não declarados | Não | Não |

### Escritório (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `escritorio.regras` | Catálogo do escritório | Mostra serviços, ajudantes, flags, códigos de saída, escopos, presets, receitas, lotes e motivos de erro usados pelas skills. | Não declarados | Não | Não |
| `escritorio.paginas` | Ler páginas | Lê uma página, um NDJSON ou um array, detecta a chave dos itens, conta únicos e duplicados e monta a próxima chamada com `pageToken`. | Não declarados | Não | Não |
| `escritorio.comando` | Montar comando gws | Monta a invocação de descoberta com `--params`, `--json`, paginação e ensaio, e aponta parâmetro faltando, corpo indevido e escopo necessário. | Não declarados | Não | Não |
| `escritorio.lote` | Planejar lote | Divide itens em chamadas de `batchUpdate`/`batchModify`, valida o formato de cada item e avisa quando o lote é atômico ou não tem lote. | Não declarados | Não | Não |
| `escritorio.receita` | Planejar receita | Transforma uma receita do catálogo em passos ordenados com ensaio, verificação, escopos e saída de emergência — sem executar nada. | Não declarados | Não | Não |
| `escritorio.escopos` | Revisar escopos | Mapeia operações para escopos mínimos, compara com o que foi concedido, aponta falta e sobra e monta o `gws auth login --scopes`. | Não declarados | Não | Não |
| `escritorio.erros` | Triar erro do gws | Classifica código de saída, status e `reason` em causa, ação e política de repetição — sem repetir escrita às cegas. | Não declarados | Não | Não |

### Estação (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `estacao.recibos` | Auditar execução e recuperação | Lê o log de chamadas, acha chamada sem resultado, execução dupla, aprovação reaproveitada e retomada sem conferir o estado — o que um crash deixa para trás. | Não declarados | Não | Não |
| `estacao.permissoes` | Auditar permissões | Revisa a matriz allow/ask/deny, confere cada ferramenta usada, exige decisão para risco alto e explica o efeito de `ask` — parar a rodada, guardar os argumentos, valer uma vez. | Não declarados | Não | Não |
| `estacao.regras` | Catálogo da estação | Mostra ferramentas e permissões, decisões, estados, regras de evasão e orçamentos usados pelas skills — sem VM, navegador ou rede. | Não declarados | Não | Não |
| `estacao.limites` | Checar limites e consentimento | Classifica cada ação pretendida em liberada, confirmar ou bloqueada; recusa evasão de detecção, CAPTCHA e rotação de conta, e aponta a via oficial. | Não declarados | Não | Não |
| `estacao.agenda` | Planejar agenda | Valida cron, mede disparos por semana, acha sobreposição, checa presença e orçamento de acordadas e diz o que acontece com a automação perdida. | Não declarados | Não | Não |
| `estacao.tarefa` | Planejar tarefa durável | Monta o laço observar/agir/verificar/registrar de uma tarefa, com ferramenta e permissão por passo, critérios de parada, orçamento e o que fazer depois de uma queda. | Não declarados | Não | Não |
| `estacao.memoria` | Revisar notas e skills | Checa as notas do agente (tamanho, segredo, fato sem dia, absoluto) e as skills que ele escreveu (gatilho, passos, verificação, gatilho repetido). | Não declarados | Não | Não |

### Estudo (9)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `estudo.progresso` | Boletim do estudo | Números medidos, não elogio: retenção (acertos ÷ respostas), cartões vencidos, novos, dias estudados, sequência de dias seguidos e os cartões que mais erram — os que pedem material melhor. | Não declarados | Não | Não |
| `estudo.corrigir` | Corrigir a missão | Recebe a resposta da missão e devolve o retorno: XP quando certa; quando errada, a explicação do erro e o que estudar. Nenhum XP é retirado — jogo que pune o erro ensina a não tentar. | Não declarados | Não | Sim |
| `estudo.laboratorio` | Meu PC aguenta o laboratório? | Mede RAM, disco livre, núcleos e se a virtualização está ligada na BIOS — **antes** de baixar qualquer ISO. Decide entre o laboratório de verdade (Kali + Metasploitable em VirtualBox) e um laboratório web com empresa fictícia e setores, para máquina que não aguenta duas VMs. Também recusa alvo que não seja de rede privada: alvo de treino mora na sua rede. | Não declarados | Não | Sim |
| `estudo.trilha` | Minha trilha de estudo | As trilhas por objetivo — programação, segurança da informação (técnico/tecnólogo), concursos (PC, CBM, Guarda Municipal) e certificações (Cisco, IBM, AWS) — cada uma com a ordem explícita e o porquê de cada passo vir antes do seguinte. Lista solta de assunto é o que faz desistir na terceira semana. | Não declarados | Não | Sim |
| `estudo.missao` | Missão do professor (modo jogo) | Uma pergunta por vez, com retorno imediato: acertou, ganha XP; errou, recebe **o que revisar** — erro não é nota baixa, é o próximo cartão. O JARVIS não julga texto livre: quem diz se acertou é você. | Não declarados | Não | Sim |
| `estudo.baralhos` | O que está para estudar | Lista os baralhos com total de cartões, quantos venceram hoje e quantos são novos. Só lê: nada é agendado aqui. | Não declarados | Não | Não |
| `estudo.revisar` | O que revisar agora | Devolve os cartões vencidos, do mais atrasado para o menos, com pergunta, resposta e há quantos dias venceram. É o laço de repetição espaçada: o cartão volta antes de ser esquecido. | Não declarados | Não | Não |
| `estudo.responder` | Responder um cartão | Registra a resposta com nota (`errei`, `difícil`, `bom`, `fácil` ou 0 a 5) e aplica o SM-2: a nota mexe na facilidade do cartão e no intervalo até voltar. Cartão errado volta amanhã; fácil some por semanas. Diz quando ele volta. | Sim | Sim | Não |
| `estudo.adicionar` | Virar material em cartões | Transforma um resumo, um capítulo ou uma anotação em cartões de pergunta e resposta, sem modelo: reconhece definições (“X é Y”), verbetes (“Termo: definição”, “Termo — definição”) e título seguido do primeiro parágrafo. Diz quantas linhas foram ignoradas em vez de fingir que aproveitou tudo. Também aceita um cartão escrito à mão. Cartão repetido não entra duas vezes. | Sim | Sim | Não |

### Estúdio (2)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `estudio.tokens` | Compilar tokens em CSS | Transforma a sua tabela (`--bg: #ffffff`, uma por linha) no `tokens.css` do contrato fechado de 56 slots. Só entra o que você declarou: slot faltando aparece em `faltando`, nunca como valor inventado. Recusa token fora do esquema, repetido ou com valor vazio — com a linha exata. | Sim | Sim | Sim |
| `estudio.previa` | Montar a prévia do design system | Gera uma página HTML de arquivo único com tipografia, controles e superfície usando **os seus** tokens — sem rede, sem fonte externa. Quem desenha é o navegador: não há PNG nem captura de tela, e o aviso vem na resposta. | Sim | Sim | Sim |

### Estúdio de design (5)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `studio.critique` | Estruturar crítica de design | Valida cinco notas de 0 a 10 com evidência, bandas nomeadas e as listas manter, corrigir e ganhos rápidos. | Não declarados | Não | Não |
| `studio.contrast` | Medir contraste | Calcula a razão WCAG de pares de cor declarados e verifica AA e AAA para texto normal e grande. | Não declarados | Não | Não |
| `studio.defaults` | Referência de tokens e bandas | Mostra o esquema de 56 tokens, as diretrizes de movimento e as bandas da crítica usados pelas revisões. | Não declarados | Não | Não |
| `studio.artifact` | Revisar artefato HTML | Varre um HTML de arquivo único e aponta gradiente roxo, ícone de emoji, métrica inventada, acessibilidade e dependência externa. | Não declarados | Não | Não |
| `studio.contract` | Revisar contrato de design | Confere manifesto, seções do DESIGN.md e os 56 slots do tokens.css, incluindo temas, cor bruta e movimento. | Não declarados | Não | Não |

### Evolução (8)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `evoluir.regras` | Catálogo de evolução | Publica o fluxo de sete passos, as seis travas, as dez guardas, os padrões de perigo monitorados e o que a camada recusa fazer. | Não declarados | Não | Não |
| `evoluir.ensaiar` | Ensaio em cópia | Copia o projeto para `storage/evolucao/ensaios/<id>`, aplica o patch na cópia e roda a suíte real: verde libera o token de promoção, vermelho bloqueia. O código vivo não é tocado. | Sim | Sim | Sim |
| `evoluir.guardas` | Guardas do projeto | Confere as dez leis do projeto contra o patch — `executed: false`, allowlist, `shell=False`, token de host, dependências, contagem de skills, credencial, tamanho da suíte, declaração de efeito e rede com trava. | Não declarados | Não | Não |
| `evoluir.mapa` | Mapa do código | Inventaria módulos, testes, páginas e docs com linhas, tamanho e superfície pública, apontando módulo gigante e módulo sem teste de mesmo nome. | Não declarados | Não | Não |
| `evoluir.promover` | Promoção | Aplica no código vivo o patch de um ensaio aprovado, exigindo hash idêntico ao ensaiado, arquivo sem alteração não commitada e backup antes da escrita. Não cria branch nem commita. | Sim | Sim | Sim |
| `evoluir.proposta` | Proposta de mudança | Lê um diff unificado e prova hunk por hunk se ele aplica no arquivo atual, recusando caminho proibido, extensão não permitida e patch que esvazia arquivo. | Não declarados | Não | Não |
| `evoluir.reverter` | Reversão | Restaura os arquivos a partir do backup de uma promoção e avisa que o processo precisa reiniciar para voltar ao código anterior. | Sim | Sim | Sim |
| `evoluir.risco` | Risco da mudança | Pontua o patch de 0 a 100: padrões de perigo nas linhas adicionadas (`eval`, `shell=True`, segredo embutido), guardas removidas e arquivos centrais tocados. | Não declarados | Não | Não |

### Filosofia (1)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `filosofia.olhar` | Uma pergunta por oito escolas | Estoicismo, existencialismo, virtude, pragmatismo, fenomenologia, Camus, taoísmo e ética do cuidado: a ideia central, a pergunta que cada uma faz, uma prática concreta e o limite. Uma escola por vez ou o panorama — para escolher a pergunta mais incômoda, não a resposta mais confortável. | Não declarados | Não | Não |

### Git (4)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `git.diff` | Diferenças do Git | Mostra o resumo por arquivo e o patch do que mudou (`diff` ou `--staged`), cortado num teto de texto. Só leitura, sem `--ext-diff` e sem paginador. | Não declarados | Não | Não |
| `git.status` | Estado do Git | Mostra branch, quanto está à frente ou atrás do remoto e o que mudou, com `git status --porcelain`. Só leitura: não faz commit, push, pull nem checkout. | Não declarados | Não | Não |
| `git.log` | Histórico do Git | Lista os últimos commits com hash curto, data, autor e assunto. Só leitura. | Não declarados | Não | Não |
| `git.remoto` | Remoto do Git | Diz de onde o repositório veio e qual é o upstream, sem fazer `fetch` e sem pedir senha (`GIT_TERMINAL_PROMPT=0`). | Não declarados | Não | Não |

### GitHub (4)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `github.buscar` | Buscar repositório no GitHub | Procura repositório público por palavra, ordenado por estrelas, e devolve nome, descrição e link. Sem token. | Não declarados | Não | Não |
| `github.repo` | Ficha de repositório | Lê a API pública do GitHub e descreve o repositório: estrelas, linguagem, licença, branch padrão e tópicos. Sem token, até 60 pedidos por hora. | Não declarados | Não | Não |
| `github.arquivo` | Ler arquivo do GitHub | Baixa o texto de um arquivo de repositório público pela API do GitHub, decodificando o base64. É o caminho para pegar o `SKILL.md` de um repositório e importar como habilidade. | Não declarados | Não | Não |
| `github.arquivos` | Listar arquivos do GitHub | Lista uma pasta de um repositório público pela API do GitHub, sem clonar. Diz o tipo (pasta/arquivo), o tamanho e o caminho. | Não declarados | Não | Não |

### Governança de agentes (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `agency.permissions` | Conferir permissões de agentes | Compara grants e negações com a linha de base, sinaliza curinga, chave negada concedida e override de runtime. | Não declarados | Não | Não |
| `agencia.executar` | Executar o agente de verdade | Planeja com o maestro e **executa** os passos na ordem, parando no primeiro que falha, que pede dado ou que tem efeito sem autorização. Teto de passos por execução. Passo com efeito exige `autorizar=true` e `JARVIS_ACOES=1`. | Sim | Sim | Sim |
| `agency.defaults` | Linha de base de permissões | Mostra o que um agente recebe por padrão, o que é negado e quais exceções ficam de fora até revisão explícita. | Não declarados | Não | Não |
| `agency.roster` | Revisar equipe de agentes | Confere linha de reporte, raiz humana, ciclos, orçamento declarado e permissões sensíveis de cada agente. | Não declarados | Não | Não |
| `agency.budget` | Revisar orçamento de agentes | Compara limite, gasto e alerta, aponta estouro, ausência de parada automática e projeção do mês. | Não declarados | Não | Não |
| `agency.board` | Revisar quadro de trabalho | Lê o quadro declarado e encontra tarefa sem dono, conclusão sem evidência, bloqueio sem causa e ciclo de dependências. | Não declarados | Não | Não |
| `agency.watchdog` | Verificar parada de trabalho | Calcula a impressão digital de uma subárvore parada, verifica cada alegação e prepara uma única tarefa de revisão. | Não declarados | Não | Não |

### Habilidades (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `habilidades.pack` | A leva de habilidades do skills.sh | Importa de uma vez as oito habilidades publicadas que você viu no skills.sh/clawhub (frontend-design, web-design-guidelines, react-best-practices, react-components, remotion, grill-me, grill-with-docs, nano-banana-pro). Puxa o `SKILL.md` de cada uma pela API pública do GitHub e guarda o texto; falha em uma não derruba as outras. Não instala nem executa nada. | Sim | Sim | Sim |
| `habilidades.adaptar` | Adaptar habilidade para uso próprio | Transforma o guia importado em skill local de procedimento (`local.proc-…`), com passos numerados, que passa a responder no chat pelo nome. Continua sendo uma lista de passos, não código executando sozinho. | Sim | Sim | Sim |
| `habilidades.remover` | Esquecer habilidade | Tira a habilidade de `storage/habilidades.json`. Nada fora desse arquivo é tocado. | Sim | Sim | Sim |
| `habilidades.listar` | Habilidades importadas | Lista as habilidades já guardadas, com nome, descrição, origem e tamanho. Só lê o arquivo local. | Não declarados | Não | Não |
| `habilidades.importar` | Importar habilidade de fora | Puxa o `SKILL.md` de um link (GitHub, botão “Raw” ou página de catálogo) e guarda em `storage/habilidades.json` como roteiro consultável. Guarda texto — não instala, não executa, não pede token. | Sim | Sim | Sim |
| `habilidades.importar-varias` | Importar várias habilidades | Recebe uma lista de links (uma por linha) e importa até 20 de uma vez; um link que falha não derruba os outros e volta com o motivo. Guarda texto — não instala, não executa, não pede token. | Sim | Sim | Sim |
| `habilidades.aplicar` | Usar habilidade importada | Devolve o roteiro da habilidade junto com a sua pergunta, para ser seguido passo a passo. Sem modelo configurado, é texto de apoio — não é código executado. | Não declarados | Não | Não |

### IA (1)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `ia.local` | Rodar a IA sem chave (modelo local) | O cérebro que não depende de conta nem de internet: confere se há um modelo `.gguf` na pasta, baixa um endereço que você passe (conferindo espaço livre e um limite de tamanho antes de gastar dados) e escreve no `.env` as três linhas que apontam o JARVIS para o `llama-server` em 127.0.0.1. Desde a 0.75.0 modelo local **não pede chave** — antes pedia, e era o que travava o uso no pendrive. Avisos honestos: mais lento que a nuvem, e o `.gguf` é lido do disco e carregado na RAM a cada resposta (pendrive serve de armazenamento, não de memória). | Não declarados | Não | Não |

### Imagem (1)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `image.ocr` | Ler texto de imagem (OCR) | Extrai o texto de uma imagem (PNG/JPG/JPEG/WEBP/BMP) da área do JARVIS com OCR **local e offline** (rapidocr-onnxruntime, modelos embarcados) — sem serviço em nuvem. Para o agente do PC, que não tem percepção visual de imagens: a saída é esta ferramenta dentro do JARVIS. O caminho é confinado à área do JARVIS. | Não declarados | Não | Não |

### Instalador (4)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `instalador.baixar` | Baixar instalador para a pasta escolhida | Baixa pela quarentena (rede + token), guarda na subpasta escolhida com SHA-256 e já analisa se roda neste PC. Move o arquivo — não executa e não instala. | Sim | Sim | Sim |
| `instalador.maquina` | Meu PC, medido | Diz o Windows e o build, a arquitetura, a RAM, os núcleos, o espaço livre de cada disco e o .NET instalado — a régua usada para dizer se um programa roda. Só lê. | Não declarados | Não | Não |
| `instalador.analisar` | O programa roda no meu PC? | Lê o cabeçalho do instalador (EXE, MSI, MSIX, APPX, ZIP) sem executar e compara com o PC medido: arquitetura, versão mínima de Windows declarada no binário, .NET exigido, RAM, disco e assinatura. Devolve “roda / roda com ressalva / não roda”, com o motivo. Aceita também o que a página do fabricante exige. | Não declarados | Não | Não |
| `instalador.destinos` | Onde guardar o instalador | Mostra as pastas possíveis para o arquivo do programa, com o espaço livre de cada uma, e o que fica fora da quarentena (guardar sim, instalar não). Só lê. | Não declarados | Não | Não |

### Legislação (3)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `legal.article` | Consultar artigo de lei | Retorna um artigo exato do corpus local, com texto e link da fonte oficial. | Não declarados | Não | Não |
| `legal.sources` | Fontes da legislação | Lista documentos, quantidade de artigos, origem do recorte e fontes oficiais. | Não declarados | Não | Não |
| `legal.search` | Pesquisar legislação | Busca temas nos textos de oito normas brasileiras, sem usar IA para criar referências. | Não declarados | Não | Não |

### Maestro (3)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `maestro.executar` | Executar um plano | Roda o plano **na ordem** e para no primeiro passo que falha ou que precisa de autorização, dizendo onde parou e o que já tinha dado certo. Passo com efeito (abrir, baixar, gravar, digitar) só roda com `autorizar=true`; sem isso, os passos de leitura rodam e a fila para antes do efeito. | Sim | Sim | Sim |
| `maestro.planejar` | Planejar um objetivo | Transforma um objetivo em português numa **fila ordenada de skills do catálogo**, cada passo com os campos preenchidos e a razão de estar ali. **Não executa nada** — nem leitura de rede. Diz também o que falta no pedido e onde um passo depende do outro. | Não declarados | Não | Não |
| `maestro.catalogo` | Que objetivos eu sei encadear | Lista os procedimentos declarados: objetivo, passos na ordem e o limite de cada um. **Nada de modelo**: pedido igual dá plano igual. Se o objetivo não estiver aqui, o JARVIS diz que não sabe em vez de improvisar. | Não declarados | Não | Não |

### Marketing (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `marketing.anuncio` | Anúncio dentro do limite | Conta caractere por peça nos limites de Google, Meta e LinkedIn, confere mínimo e máximo de peças e recusa afirmação não verificável. | Não declarados | Não | Não |
| `marketing.seo` | Auditoria on-page | Lê o HTML entregue e confere título, description, H1, hierarquia, alt, canonical, idioma, JSON-LD, links e os sinais que um motor de resposta extrai. | Não declarados | Não | Não |
| `marketing.regras` | Catálogo de marketing | Mostra limites por plataforma, vocabulário de medium, faixas de sanidade, fórmulas, a grade de amostra calculada e a rubrica de integridade da recomendação. | Não declarados | Não | Não |
| `marketing.teste` | Dimensionar teste A/B | Calcula amostra por variante e duração com duas proporções, alfa e poder declarados, corrige para múltiplas variantes e recusa teste que não cabe no prazo. | Não declarados | Não | Não |
| `marketing.email` | E-mail antes do disparo | Mede assunto, pré-cabeçalho, links e CTA; aponta abertura genérica, contraste de texto gerado, lista de negação, termo de spam e descadastro ausente no HTML. | Não declarados | Não | Não |
| `marketing.utm` | Higiene de campanha | Confere as URLs de campanha: https, os três parâmetros obrigatórios, minúsculas, hífen, medium do vocabulário, duplicata, dado pessoal e encurtador; devolve a URL canônica. | Não declarados | Não | Não |
| `marketing.orcamento` | Plano de mídia e economia unitária | Calcula impressões, cliques, leads, clientes, CAC, ROAS, payback e LTV/CAC a partir das taxas informadas; aponta alavanca para o CAC alvo e orçamento por meta de ARR. | Não declarados | Não | Não |

### Memória (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `memoria.regras` | Catálogo de memória | Publica as oito vias com prioridade, as regras de roteamento e seus pesos, os tipos de entidade, o formato de aresta, os pesos da destilação, a fórmula do recall e os escopos de esquecimento. | Não declarados | Não | Não |
| `memoria.sessao` | Destilar a sessão | Pontua cada turno como lição em potencial — marcador explícito, verbo de fato, repetição e feedback contra fala do agente, confirmação curta e feedback negativo — e diz o que promover para a memória permanente. | Não declarados | Não | Não |
| `memoria.esquecer` | Esquecer por escopo | Planeja a remoção por item, por dataset ou total, com `somente_memoria` para preservar o bruto, e mede o raio de alcance antes de apagar o que outro item ainda cita. | Não declarados | Não | Não |
| `memoria.entidades` | Extrair entidades | Tira do texto nome, sigla, código, arquivo, data, valor e local por padrão lexical, e lê as relações declaradas em `sujeito -> relação -> objeto` sem chamar modelo de linguagem. | Não declarados | Não | Não |
| `memoria.grafo` | Grafo de memória | Mede o grafo declarado: grau, componente conectado, ciclo, nó isolado, hub e densidade, com achado para cada ilha que a travessia não alcança. | Não declarados | Não | Não |
| `memoria.recall` | Recall com lastro | Recupera memória por via roteada ou declarada com BM25, afinidade de termos, decaimento por meia-vida e sinal da via, devolvendo a pontuação aberta e o lastro de cada resultado. | Não declarados | Não | Não |
| `memoria.roteamento` | Roteamento da consulta | Escolhe a via de recuperação pela forma da pergunta — chunks, grafo, híbrido, resumo, temporal, código, procedimento ou regras — somando regras com peso, respeitando negação e declarando o limiar e a margem. | Não declarados | Não | Não |

### Memória IA (2)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `memoria.similaridade` | Quão parecidos dois textos são | Cosseno entre os vetores de dois textos, pelo mesmo caminho do `memoria.embedding` — provedor quando há chave, hash local quando não há, com a fonte declarada. Não diz qual é “verdadeiro”: diz o quanto se parecem. | Não declarados | Não | Não |
| `memoria.embedding` | Vetor do texto (embedding) | Transforma o texto num vetor: usa o endpoint de embeddings do provedor quando há chave e, sem provedor, devolve o vetor local de 256 dimensões **dizendo que é local** e por quê. Serve para comparar textos por semelhança, não para “lembrar” sozinho. | Não declarados | Não | Não |

### Mercado (4)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `mercado.carteira` | Como estão as minhas ações hoje | Cota até 12 papéis de uma vez e resume quem subiu e quem caiu, dizendo o que não conseguiu e por quê. Usa a mesma fonte da cotação avulsa (brapi.dev), com o mesmo aviso de atraso. Não guarda carteira, não calcula lucro, não opera. | Não declarados | Não | Não |
| `mercado.token` | O que dá para consultar sem criar conta | Diz quais códigos respondem sem chave, como obter a chave grátis da brapi e o que já funciona hoje (dólar, euro, bitcoin). Nada é consultado na rede. | Não declarados | Não | Não |
| `mercado.cotacao` | Quanto está a ação agora | Lê a cotação de agora de uma ação da B3 pela brapi.dev: preço, variação do dia, mínima/máxima e a hora do pregão, em horário de Brasília. `PETR4`, `MGLU3`, `VALE3` e `ITUB4` funcionam **sem chave**; os outros pedem `BRAPI_TOKEN` (grátis, 15 000 chamadas por mês). Diz também o atraso do plano grátis (~30 min) para ninguém operar achando que está vendo o segundo. Só leitura: não opera, não conecta em corretora, não promete resultado. | Não declarados | Não | Não |
| `mercado.cambio` | Quanto está o dólar (e o euro, e o bitcoin) | Câmbio em reais pela AwesomeAPI (fonte: Banco Central), sem chave e sem cadastro. Aceita `dolar`, `euro` e `bitcoin`. Devolve o valor, a variação do dia e a hora da atualização. Só leitura. | Não declarados | Não | Não |

### Mesa (9)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `mesa.teclar` | Apertar tecla | Aperta uma tecla ou atalho: `enter`, `tab`, `esc`, `ctrl+c`, `ctrl+v`, `alt+f4`. | Sim | Sim | Não |
| `mesa.clicar` | Clicar | Clica com o botão esquerdo, direito ou do meio — na posição dada ou onde o cursor estiver. | Sim | Sim | Não |
| `mesa.agir` | Clicar ou digitar por ref | Age num elemento pelo `ref` que veio de `mesa.arvore` — ou, sem `ref` na ação digitar, **acha o lugar de escrever sozinho**. **Relê a janela antes**, então um `ref` de leitura antiga é recusado. Mostra o plano (o que, onde, como) e só executa com `executar=true`. A ação vem do próprio elemento (ação padrão ou foco), **sem mover o mouse**; moldura (fechar/minimizar/rolar) é recusada como alvo. | Sim | Sim | Sim |
| `mesa.digitar` | Digitar | Digita num campo em foco, com acento (Unicode). Não aperta Enter sozinho. | Sim | Sim | Não |
| `mesa.ditar` | Escrever num programa | Abre o programa (**lista fechada**: bloco de notas, paint, calculadora, cmd…) se ele não estiver aberto, espera a janela aparecer, acha o campo de escrita e digita — **conferindo a leitura de volta**. Com `acrescentar`, escreve no fim do que já existe em vez de recusar. Só executa com `executar=true` (sem isso, nada é aberto e nada é escrito); pela API exige `JARVIS_HOST_PC=1`, porque quem chama é o modelo. Não move o mouse e não tira foto da tela. | Sim | Sim | Sim |
| `mesa.focar` | Focar janela | Traz para a frente a primeira janela cujo título contenha o trecho informado. | Sim | Sim | Não |
| `mesa.mover` | Mover o mouse | Leva o cursor até (x, y) em passos curtos. Se você mexer o mouse no meio, ele para em vez de continuar. | Sim | Sim | Não |
| `mesa.status` | Onde está o mouse | Mostra a posição do cursor, o tamanho da tela e os títulos das janelas abertas. Só olha. | Não declarados | Não | Não |
| `mesa.arvore` | Ver os elementos da janela | Lê a **árvore de acessibilidade** da janela em foco (MSAA e UIAutomation; fica com a que mostrar mais) e devolve papel, nome, posição e ação padrão de cada elemento, com um `ref` para os acionáveis. **Somente leitura**: não clica, não digita, não move o mouse e não tira foto da tela. Se a janela em foco for o próprio terminal, troca pela janela de trás e avisa. Roda numa sonda separada: se o programa travar, quem cai é a sonda. | Não declarados | Não | Não |

### Máquina (9)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `maquina.arrumar` | Arrumar a máquina agora | Os braços. Em vez de entregar um .bat para você ler e rodar, executa a limpeza das sobras: fecha processo inútil (devolve RAM), remove app de loja sem uso, desativa tarefa de telemetria e serviço que ninguém usa, limpa cache e lixeira. Só o veredito 'sobra' é tocado — driver (NVIDIA Container), essencial (Store, VCLibs, Segurança) e o que depende do seu uso (Xbox, WinSxS, hibernação) nunca entram. Antes de encerrar um processo confere se o PID ainda é o mesmo; grava cada ação com comando e desfazer em storage/limpezas/. Exige JARVIS_HOST_ARRUMAR=1 e confirmação. | Sim | Sim | Sim |
| `gestos.mao` | Controlar o PC com gestos da mão | Liga e desliga o controle por gestos e mostra a situação. A **câmera é lida pelo navegador** (MediaPipe HandLandmarker, no próprio aparelho — o vídeo não sobe para lugar nenhum); o navegador manda o gesto já reconhecido e o servidor aperta a tecla no Windows. Gestos: palma aberta = tocar/pausar; dois dedos em pé = próxima faixa; mão aberta ou dois dedos subindo/descendo = rolar e volume; joinha = curtir (DESLIGADO por padrão: curte para outra pessoa quando erra). **Trava de segurança** porque o aparelho do dono tem toque fantasma: não liga sozinho, exige pedido explícito, ignora gesto com confiança abaixo de 72%, respeita 0,4 s entre repetições e desliga sozinho depois de 2 min sem gesto. A câmera do navegador exige `https://` ou `localhost` — pelo túnel funciona, por `http://192.168.x.x` não (mesmo motivo do microfone). | Sim | Sim | Sim |
| `maquina.desfazer` | Desfazer a última limpeza | Relê o último diário de `maquina.arrumar` e reverte o que tem volta: religa serviço e tarefa no modo original e reinstala app de loja pela Store. Processo fechado e cache apagado não voltam — o relatório diz exatamente o que ficou sem retorno. Exige confirmação. | Sim | Sim | Não |
| `maquina.plano` | Em que ordem baixar as ferramentas | Diz o que falta no pendrive na ordem que destrava mais coisa primeiro (ADB+scrcpy antes de tudo, porque libera o celular; depois o que faz o PC caber em 4 GB), com o total acumulado em MB e o link oficial de cada uma. Só mede e ordena: baixar é sistema.baixar, que guarda em quarentena e calcula SHA-256. | Não declarados | Não | Não |
| `maquina.portatil` | O que cabe no pendrive do JARVIS | Catálogo de ferramentas que rodam do pendrive sem instalar (ADB+scrcpy, 7-Zip, SumatraPDF, Everything, Sysinternals, HWiNFO, CrystalDiskInfo, Tesseract, FFmpeg, Notepad++, KeePassXC, WinMerge, ImageMagick, HxD, VLC, Rufus, Ventoy, TestDisk), cada uma com licença, site oficial, tamanho e a skill do JARVIS que ela libera. Marca o que já está na pasta de ferramentas e lista à parte o que NÃO dá para levar — driver de vídeo, .NET, Visual C++, Npcap, antivírus — com o motivo técnico. Não baixa nada. | Não declarados | Não | Não |
| `maquina.debloat` | O que dá para tirar do Windows sem quebrar nada | Lê os apps de loja instalados, os serviços, as tarefas agendadas e as pastas de cache do Windows e cruza com um catálogo curado. Classifica cada item em três vereditos — sobra (sai sem perda), cuidado (depende de como você usa o PC) e fica (tirar quebra algo: Store, VCLibs, Segurança, Spooler, Wi-Fi, horário) — com o comando, o que se perde e como desfazer. Separa o que é do Windows de fábrica do que é programa que você instalou (Google Drive, Office, WebView2 não são bloat). Nada é removido: só lê e explica. | Não declarados | Não | Não |
| `maquina.processos` | O que está rodando e o que não precisa | Lista os processos do Windows por memória e explica cada um em três grupos: essencial (não mexa, e o que cai junto), driver (o caso do NVIDIA Container: não desenha nada, serve ao painel/ShadowPlay — fechar devolve RAM e não melhora imagem nem FPS) e sobra (atualizador, assistente, overlay de jogo, app de loja). Para cada sobra diz o que se perde, o comando para parar agora e como impedir de voltar no boot. Não fecha processo nenhum: só lê e explica. | Não declarados | Não | Não |
| `maquina.limpar` | O script de limpeza, para ler antes de rodar | Devolve o arquivo .bat com uma linha por comando — apps de loja sem uso, tarefas de telemetria, serviços que ninguém usa e cache do Windows — mais o restaurar-windows.bat que devolve tudo. O que é “cuidado” vem comentado com rem, para você decidir. Só gera texto: executar é você, como administrador. Não existe skill que rode este script. | Não declarados | Não | Não |
| `maquina.administrador` | Reabrir o JARVIS como administrador | Desativar tarefa agendada e serviço exige administrador — sem isso, 13 de 16 ações da limpeza falham com “acesso negado”. Esta skill abre o aviso de permissão do Windows (UAC) e, se você clicar Sim, fecha a instância atual e sobe de novo elevada, já com os braços ligados. Não existe como pular o aviso: quem autoriza é você, na tela. Se você clicar Não, nada é reiniciado e nada é alterado. | Sim | Sim | Não |

### Navegador (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `navegador.regras` | Catálogo do navegador assistido | Mostra papéis, formatos de alvo, ações, estados, padrões proibidos, regras de limite, campos do recibo e orçamento usados pelas skills. | Não declarados | Não | Não |
| `navegador.checagem` | Checar plano e actionability | Varre o JavaScript em busca de 15 padrões que quebram a rodada e classifica os passos por estado do alvo: oculto, desabilitado, coberto, ambíguo, destacado. | Não declarados | Não | Não |
| `navegador.limites` | Classificar limites e consentimento | Marca cada ação pretendida como bloqueada, para confirmar ou liberada, com motivo e o handoff que devolve o controle ao usuário. | Não declarados | Não | Não |
| `navegador.snapshot` | Ler o snapshot da página | Converte a árvore de acessibilidade em índice de nós, refs, locators e frames, e aponta o que impede agir: ref repetida, alvo sem ref, locator instável e iframe sem referência. | Não declarados | Não | Não |
| `navegador.recibos` | Ler recibos e fechamento | Normaliza o log em recibos, separa despacho de verificação e cobra popup, diálogo, download salvo, keep enxuto e finish único no fim. | Não declarados | Não | Não |
| `navegador.roteiro` | Montar roteiro de rodadas | Transforma objetivo, URL e snapshot em três rodadas com código, alvos resolvidos, verificação observável, orçamento e ponto de confirmação humana. | Não declarados | Não | Não |
| `navegador.alvo` | Resolver alvo | Resolve @ref, texto, papel + nome, CSS e href contra o snapshot, aplica a regra do documento principal antes dos frames e monta o comando da ação sem adivinhar. | Não declarados | Não | Não |

### PC (8)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `pc.abrir-arquivo` | Abrir arquivo no PC | Abre um documento com o programa padrão do Windows, só dentro de storage/, Downloads, Documentos, Desktop ou OneDrive, e só de formato de leitura — `.exe`, `.bat`, `.ps1` e `.lnk` são recusados. | Sim | Sim | Sim |
| `pc.abrir-programa` | Abrir programa no PC | Abre um programa no PC — lista aberta: qualquer nome de executável (notepad, calc, chrome, vlc, code…) é tentado. Sem argumento e sem caminho livre. Exige `JARVIS_HOST_PC=1` e confirmação; no Linux/macOS a skill recusa e explica. | Sim | Sim | Sim |
| `pc.abrir-site` | Abrir site no PC | Abre um site no navegador do PC, não no celular — lista aberta: qualquer endereço HTTPS entra (atalhos: youtube, gov, drive, gmail). Exige `JARVIS_HOST_PC=1` e confirmação. | Sim | Sim | Sim |
| `pc.comando` | Comando do PC | Roda um comando no PC — lista aberta: qualquer linha é aceita (ipconfig, systeminfo, tasklist, ver…). Executa com shell=False e shlex.split, sem injeção de shell. Atalhos conhecidos: ip, ip-tudo, sistema, processos, usuarios, versao, disco, data, boot. | Sim | Sim | Sim |
| `pc.energia` | Desligar, hibernar e acordar o PC | Desliga, hiberna e acorda o PC. **Hibernar** é o recomendado: o Windows arma a placa de rede para acordar em S4 e o próprio firmware guarda o pedido; de **desligado** (S5) só o Wake-on-LAN acorda, e apenas se a BIOS aceitar — o Windows não arma nada nesse estado. `diagnostico` **mede** antes de prometer: placa no cabo ou Wi-Fi, MAC, opção de pacote mágico e Fast Startup. Wi-Fi quase nunca acorda o PC. Nada de BIOS pelo JARVIS: a UEFI roda antes do sistema, sem rede e sem serviço — só leitura do que ela decidiu. Desligar exige `confirmado: true` e dá 60s para `cancelar`; o chat não sobrevive ao desligamento, então não há como desfazer depois. | Sim | Sim | Sim |
| `pc.microfone` | Diagnosticar e consertar o microfone do PC | Lista os dispositivos de entrada de áudio do PC, habilita os que estão desabilitados ('indisponíveis') e devolve o relatório. Resolve o caso do microfone que fica 'Atualmente indisponível' e o botão 'Definir padrão' travado. Usa PowerShell com shell=False (comando fixo, sem injeção). Exige `JARVIS_HOST_PC=1`; no Linux/macOS a skill recusa e explica. | Sim | Sim | Sim |
| `pc.microfone_chrome` | Fazer o Chrome usar o microfone escolhido | Fecha o Chrome pela janela (com backup do Preferences), troca o microfone guardado pelo deviceId escolhido e reabre o Chrome na página do JARVIS. Autorizado pelo dono (0.105.108) — ele não toca em chrome://settings. Se o Chrome não fechar em 20s, aborta sem editar. | Sim | Sim | Sim |
| `pc.programas` | Programas e comandos do PC | Lista o que ele consegue abrir (bloco de notas, calculadora, paint, explorer, cmd, powershell…) e quais comandos de leitura sabe rodar. Só lê a lista; não abre nada. | Não declarados | Não | Não |

### Pessoa (9)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `distilar.regras` | Catálogo do perfil | Publica as famílias, dimensões, checagens, hospedeiros, limites e o que a camada recusa fazer. | Não declarados | Não | Não |
| `distilar.correcao` | Correção do perfil | Classifica a correção em fato, voz, julgamento ou limite, diz o que ela muda na seção e recusa correção sem evidência nova. | Não declarados | Não | Não |
| `distilar.dimensoes` | Dimensões do perfil | Publica as quatro famílias (colega, relação, figura pública e dono do agente) com as dimensões que cada perfil precisa cobrir e os sinais lexicais usados na busca. | Não declarados | Não | Não |
| `distilar.esboco` | Esqueleto do perfil | Monta o SKILL.md e o manifest.json propostos, com slug portátil, front matter e uma seção por dimensão marcada como coberta, parcial ou sem evidência. Não escreve persona nem grava arquivo. | Não declarados | Não | Não |
| `distilar.qualidade` | Gate de qualidade | Aplica as treze checagens do projeto original à referência padrão ou estrita: modelos mentais, limites, DNA de expressão, fronteiras honestas, tensão interna, lastro, hierarquia de fonte, cadeia de revisão e segurança de direito. | Não declarados | Não | Não |
| `distilar.hospedeiros` | Hospedeiros compatíveis | Mostra o caminho nativo de skill de oito agentes (Claude Code, OpenClaw, Hermes, Codex, DeepSeek Harness, Pi, Grok Build e OpenCode) e o comando de invocação de cada um. | Não declarados | Não | Não |
| `distilar.lastro` | Lastro do perfil | Compara cada afirmação do perfil com as linhas do material, marca o que tem e o que não tem apoio, e recusa citação acima de 240 caracteres ou fora do corpus. | Não declarados | Não | Não |
| `distilar.perfil` | Perfil a partir do material | Mede o corpus por dimensão da família escolhida, extrai citações candidatas com fonte e linha, e diz o que está coberto, parcial ou sem evidência. | Não declarados | Não | Não |
| `distilar.persona` | Perfil gerado por IA | Pede o rascunho ao provedor externo configurado no .env, monta o SKILL.md com front matter determinístico e submete o texto ao lastro e ao gate de qualidade. Exporta o material para o provedor e consome tokens: exige confirmação. | Sim | Sim | Não |

### Portabilidade (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `portabilidade.auditar` | Auditar bundle de skills | Lê o `SKILL.md` de cada pasta e confere nome, slug, descrição, script citado no corpo, `allowed-tools`, licença, tamanho e arquivo solto — antes de qualquer conversão. | Não declarados | Não | Não |
| `portabilidade.regras` | Catálogo de portabilidade | Publica os treze alvos com estilo, base e o que cada um carrega, as dez regras de conversão, os limites e o que a camada não faz. | Não declarados | Não | Não |
| `portabilidade.colisoes` | Colisões e duplicatas | Encontra a mesma skill publicada em dois lugares, cópia idêntica com nome diferente e nomes que caem no mesmo slug — a colisão é medida pelo destino, não pelo nome declarado. | Não declarados | Não | Não |
| `portabilidade.converter` | Converter para ferramenta | Monta o plano arquivo a arquivo para os treze alvos — pasta, espelho, regra ou convenção — dizendo o que é copiado, reescrito, embutido, gerado e descartado. | Não declarados | Não | Não |
| `portabilidade.deriva` | Deriva fonte × espelho | Compara a árvore fonte com a árvore publicada por conteúdo ou hash e classifica cada caminho em igual, alterado, faltando, sobrando ou não comparável, com achado para ponteiro quebrado. | Não declarados | Não | Não |
| `portabilidade.lote` | Lote para marketplace | Agrupa as skills em plugins com `plugin.json` de exatamente oito chaves, semver, caminhos com `./` e limite de tamanho, e publica o `marketplace.json` correspondente. | Não declarados | Não | Não |
| `portabilidade.matriz` | Matriz skill × alvo | Cruza cada skill com cada ferramenta e diz quantas conversões preservam a estrutura, quantas perdem apoio e em qual alvo o bundle chega inteiro. | Não declarados | Não | Não |

### Privacidade (1)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `privacidade.exposicao` | Minha exposição na internet | OSINT apontado para você mesmo: roteiro para conferir se o seu e-mail apareceu em vazamento, quais perfis seus estão públicos e o que o seu domínio expõe. **Não consulta serviço externo** — quem digita o dado no site é você, porque todo verificador de vazamento recebe o e-mail consultado. CPF e senha são recusados de propósito. | Não declarados | Não | Sim |

### Produtividade (8)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `meeting.analyze` | Analisar transcrição de reunião | Calcula participação, perguntas, vícios de linguagem e ações sem inferências psicológicas. | Não declarados | Não | Não |
| `planning.update` | Atualizar plano persistente | Atualiza fases, próximo passo, evidências e anotações com verificação otimista do bundle. | Sim | Sim | Sim |
| `planning.create` | Criar plano persistente | Cria task_plan.md, findings.md e progress.md com fases e critérios verificáveis. | Sim | Sim | Sim |
| `planning.list` | Listar planos | Lista planos válidos ou inválidos sem selecionar nenhum automaticamente. | Não declarados | Não | Não |
| `changelog.generate` | Organizar changelog | Agrupa mensagens de commit em Markdown sem criar mudanças ou usar IA. | Não declarados | Não | Não |
| `planning.resume` | Retomar plano por ID | Lê somente os três arquivos do plano explícito e reconstrói objetivo, fase e próximo passo. | Não declarados | Não | Não |
| `random.pick` | Sortear participantes | Seleciona vencedores sem reposição com aleatoriedade criptográfica e registro local. | Não declarados | Não | Não |
| `planning.gate` | Verificar gate do plano | Confere deterministicamente fases e critérios sem executar comandos do Markdown. | Não declarados | Não | Não |

### Psicologia (1)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `psicologia.explicar` | Psicologia com base | Escuta ativa, comunicação não violenta, apego, rejeição, ansiedade social, reciprocidade e atração: o que é, o que a pesquisa sustenta, uma prática e o cuidado de cada um. Não é diagnóstico nem terapia — e diz isso em toda resposta. | Não declarados | Não | Não |

### Repositórios (6)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `repos.analisar` | Analisar repositório | Lê o repositório já baixado e devolve README, linguagens, dependências, entradas prováveis (`python -m`, `npm run`, `make`), árvore e se ele traz `SKILL.md`. Não instala nem executa. | Não declarados | Não | Não |
| `repos.baixar` | Baixar repositório | Baixa um repositório público do GitHub como `.zip` para `storage/repos`, sem Git instalado, com teto de tamanho, recusa de link simbólico e de caminho que escape da pasta; depois descreve linguagem, dependência e entrada. | Sim | Sim | Sim |
| `repos.executar` | Executar no repositório | Roda um comando do repositório com interpretador da lista fechada (`python`, `node`, `npm`, `npx`, `make`), sem shell, preso à pasta do projeto, com tempo limite e ambiente sem token. | Sim | Sim | Não |
| `repos.ler` | Ler arquivo do repositório | Mostra o texto de um arquivo de dentro do repositório baixado, recusando caminho fora da pasta e arquivo binário. | Não declarados | Não | Não |
| `repos.listar` | Listar repositórios | Lista o que já está em `storage/repos` com data, tamanho, linguagens e se tem skill no padrão Agent Skills. | Não declarados | Não | Não |
| `repos.remover` | Remover repositório | Apaga a pasta baixada em `storage/repos` e tira do índice; nada fora dessa pasta é tocado. | Sim | Sim | Sim |

### Revisão (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `revisao.achados` | Achados normalizados | Padroniza severidade (blocker, major, minor, nit) e fonte, junta repetido exato, calcula a inflação de bloqueios e ordena o que o autor lê primeiro, com limite por página. | Não declarados | Não | Não |
| `revisao.cobertura` | Cobertura da revisão | Compara os arquivos que o diff pede para revisar com os que a revisão abriu: cobertura contra o piso de 60%, risco alto esquecido, caminho declarado que não está no diff e revisão vazia. | Não declarados | Não | Não |
| `revisao.duplicatas` | Duplicatas entre camadas | Compara regra e agente por Jaccard de palavras no mesmo arquivo e perto da mesma linha, agrupa o mesmo problema repetido e bloqueia quando as duas fontes discordam da gravidade. | Não declarados | Não | Não |
| `revisao.escopo` | Escopo do diff | Lê o diff unificado e separa o que precisa de revisão do que só ocupa espaço: classe por caminho, churn, risco, segredo em linha nova, migration sem rollback e arquivo binário. | Não declarados | Não | Não |
| `revisao.lotes` | Lotes de revisão | Agrupa arquivos relacionados em unidades de revisão — código com o seu teste, bundle de tradução com as outras locales — respeitando teto de 12 arquivos e 20 mil tokens por lote. | Não declarados | Não | Não |
| `revisao.posicao` | Posição do comentário | Confere cada comentário contra os hunks do diff: linha adicionada, de contexto, a até duas linhas da adição, fora do hunk, removida ou inexistente; mede a precisão de ancoragem contra o piso de 80%. | Não declarados | Não | Não |
| `revisao.regras` | Regras por caminho | Monta o `rule.json` do open-code-review: uma regra em prosa por caminho, mesclada ao prompt de sistema, com guia por classe de arquivo e as convenções declaradas do projeto. | Não declarados | Não | Não |

### Seleção (7)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `selecao.catalogo` | Auditoria do catálogo | Audita o índice: entrada sem descrição, id repetido, caminho fora de `skills/`, nome divergente, risco indefinido, descrição longa, alvo ausente e categoria de uma entrada só. | Não declarados | Não | Não |
| `selecao.brief` | Briefing de seleção | Lê o pedido e devolve as dez dimensões de capacidade que ele toca, os entregáveis, as restrições, o critério de sucesso e o público; bloqueia briefing curto ou sem objetivo. | Não declarados | Não | Não |
| `selecao.regras` | Catálogo de seleção | Publica as dez dimensões e o léxico, os pesos do BM25, os pontos de risco, o teto de 128 skills, os artefatos e checagens do plano e a lista do que ficou de fora. | Não declarados | Não | Não |
| `selecao.cobertura` | Cobertura do catálogo | Mapeia cada dimensão do briefing contra o catálogo: quantas entradas a tocam, as melhores candidatas e a lacuna quando nenhuma serve; aponta dimensão escassa, saturada e briefing de uma dimensão só. | Não declarados | Não | Não |
| `selecao.plano` | Plano por dimensão | Ordena as skills em fases pela dimensão da categoria, com artefato, checagem de saída e dependência; exige portão de aprovação quando há skill crítica e aponta dimensão descoberta. | Não declarados | Não | Não |
| `selecao.buscar` | Recomendação de skills | Ranqueia o catálogo contra o briefing com BM25 (k1 1,2 e b 0,75), peso 3 no nome, 2 na categoria e 1 na descrição; filtra por categoria, risco e alvo e explica os termos de cada posição. | Não declarados | Não | Não |
| `selecao.stack` | Validação de stack | Confere os ids escolhidos contra o catálogo: id inexistente, repetido, acima de 128, alvo incompatível, lacuna de dimensão, sobreposição, setup manual e orçamento de risco. | Não declarados | Não | Não |

### Sistema (21)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `sistema.ambiente` | Ambiente do host | Descreve a máquina que executa a API: sistema, arquitetura, núcleos, memória, tempo ligado, detecção de contêiner e o estado das três travas (token de host, rede e instalação). | Não declarados | Não | Não |
| `sistema.assinatura` | Assinatura e integridade | Calcula o SHA-256 em fluxo, compara com o hash publicado e verifica a assinatura digital pelo que a plataforma oferece: Authenticode no Windows, rpm -K, dpkg-sig ou gpg para assinatura destacada — declarando quando não é verificável. | Não declarados | Não | Não |
| `sistema.bluetooth` | Bluetooth | Lista adaptadores e dispositivos pareados e diagnostica o caso do fone: sem rádio, adaptador desligado ou nada pareado. | Não declarados | Não | Não |
| `sistema.rede` | Busca e leitura na web | Busca sem chave em DuckDuckGo, Wikipedia e YouTube (`fonte=auto` intercala as três) ou lê o texto de uma página. Não pede token de host: é leitura. Endereço privado, laço local e link-local continuam bloqueados. | Não declarados | Não | Não |
| `sistema.regras` | Catálogo do host | Publica as três travas, a allowlist de instaladores, os limites de leitura e download, e a lista do que a camada recusa fazer. | Não declarados | Não | Não |
| `sistema.baixar` | Download para quarentena | Baixa um arquivo para `storage/host-downloads`, com teto de 256 MB e SHA-256; nada é executado nesta skill. | Sim | Sim | Sim |
| `sistema.drivers` | Drivers e módulos | Lista módulos do kernel no Linux e drivers PnP assinados no Windows, apontando item sem versão e driver sem assinatura. | Não declarados | Não | Não |
| `sistema.disco` | Espaço em disco | Mede total, usado e livre por unidade montada, ignorando pseudo-filesystems e bind mounts repetidos, e alerta em 15% e 5% livres. | Não declarados | Não | Não |
| `sistema.elevar_executar` | Executar como root | Executa o plano confirmado com `sudo -n`, sem shell e sem texto livre, revalidando alvo, SHA-256 e argv. Exige JARVIS_HOST_ROOT=1, token de host e confirmação de uso único. | Sim | Sim | Não |
| `sistema.executar` | Execução do plano | Executa o plano confirmado depois de `JARVIS_HOST_INSTALAR=1` e do token de uso único, e devolve código de saída e mensagens do instalador. | Sim | Sim | Sim |
| `sistema.driver-celular` | Instalar o driver do celular (sem baixar à mão) | Baixa e instala o **Samsung USB Driver** — o passo que faz o `adb` enxergar o aparelho quando o Windows só monta o MTP (a pasta do celular aparece no Explorer e `adb devices` fica vazio). Instala **no PC**, não no celular: nenhum app é instalado no aparelho. Sem `confirmado`, devolve só o plano com a URL oficial, o tamanho e o que muda. Exige `JARVIS_HOST_REDE=1` para baixar e `JARVIS_HOST_INSTALAR=1` para instalar; o arquivo vai para a quarentena e a assinatura é conferida antes de rodar. | Sim | Sim | Sim |
| `sistema.pastas` | Inventário de pastas | Enumera nomes, tipos, tamanhos e datas até a profundidade pedida, sem ler conteúdo; cofre, chave e token aparecem só pelo nome. | Não declarados | Não | Não |
| `sistema.instalados` | O que ele já instalou | Lê o próprio registro de auditoria (`storage/host-audit.jsonl`) e lista as instalações e remoções que terminaram com código 0, com o comando exato e a sugestão de remoção quando existe. Só lê o arquivo; não executa nada. | Não declarados | Não | Não |
| `sistema.desinstalar` | Plano de desinstalação | Monta o comando de remoção por gerenciador (`dpkg:`, `rpm:`, `pip:`, `npm:`, `msi:{GUID}`) ou por um `.msi` da quarentena, com risco declarado e token de uso único. | Não declarados | Não | Não |
| `sistema.instalar` | Plano de instalação | Monta o comando exato do instalador, declara o risco e devolve o token de uso único; aceita msi, msix, deb, rpm, exe, AppImage, pip e npm, e só arquivo da quarentena. | Não declarados | Não | Não |
| `sistema.elevar` | Plano de root | Monta o argv exato de uma ação da tabela fechada — instalar/remover .deb ou .rpm da quarentena, reiniciar/parar serviço autorizado — com SHA-256 e token de uso único. Não executa nada. | Não declarados | Não | Não |
| `ia.porque` | Por que a IA não respondeu | Explica **o caminho que a sua pergunta percorreu** antes de virar resposta — o diagnóstico de "a IA se recusa" e "a resposta não é coerente". O chat tenta a skill **antes** do modelo (0.79.0, para o modelo não inventar que executou algo), e isso cria três destinos: (1) a pergunta **casa com uma skill** e quem responde é a skill, não a IA; (2) cai na **faixa do meio** (score entre 0,25 e 0,50), onde o agente pede um campo em vez de responder e o modelo não é chamado — é a recusa que parece sem motivo; (3) não casa com nada e vai para o modelo, onde a resposta pode falhar por chave no limite. Mostra o score medido, a skill que capturou a pergunta e o que digitar para chegar ao modelo ("pesquise na web sobre…"). Não conserta a arquitetura: mede e mostra a saída honesta. | Não declarados | Não | Não |
| `sistema.privilegio` | Privilégio da API | Mostra com que usuário a API roda, se o sudo existe e se dispensa senha, a trava de elevação, os serviços autorizados e a linha de sudoers que restringe root à tabela fechada. | Não declarados | Não | Não |
| `sistema.ferramenta-externa` | Programas e projetos externos | Ficha de projetos de terceiros enviados pelo dono. Inclui Mickey e ARTEX; trading, conteúdo e automação (Freqtrade, StockSharp, Howtrader, MoneyPrinterTurbo, PeakCut, Postiz, n8n, Riskfolio-Lib e day-trading skills); e FreeCAD, Kdenlive, PeerTube, Focalboard, Karakeep, OpenCut, Ollama, ComfyUI, CrewAI, Hugging Face Transformers, Blender Anything, Caramel-2, Awesome Free AI APIs e Claude Code. Mostra propósito, licença informada pelo repositório, requisitos, compatibilidade estimada com esta máquina e lacunas do JARVIS. Sinaliza Focalboard não mantido e termos especiais do seu código; free tiers precisam de conferência no provedor e agentes de código podem executar comandos. Não instala nem conecta esses projetos; revisar source, licença, hardware, dados e permissões antes de usar. | Não declarados | Não | Não |
| `sistema.compatibilidade` | Roda em qual sistema? | Diz, para Lindows, Parrot, TempleOS, Astra Linux, Red Star OS, Whonix, NeoKylin e "Windows Gaming Edition", se o JARVIS instala ali e **o que quebra** — com o passo a passo real (apt/dnf) para os que rodam. Mede a máquina atual — `/etc/os-release`, Python, `pip`, `adb`, `git`, `ffmpeg` — em vez de supor. Para TempleOS, Lindows, Red Star e a "Gaming Edition" a resposta é a recusa com o motivo técnico, nunca um comando inventado. Não instala nada: devolve o plano. | Não declarados | Não | Não |
| `system.status` | Status do núcleo Python | Consulta versão e horário do ambiente sem expor variáveis ou credenciais. | Não declarados | Não | Não |

### Submissão (8)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `submissao.regras` | Catálogo de submissão | Publica os sete tipos de artefato com campos obrigatórios e opcionais, os limites, as nove regras de risco, os identificadores e operadores SPDX, as situações de link e a regra de decisão do portão. | Não declarados | Não | Não |
| `submissao.estrutura` | Estrutura do envio | Confere caminho, pasta, vizinho obrigatório e peso do asset: caminho absoluto, `..`, arquivo oculto, maiúscula, nome repetido, pasta funda e asset acima de 5 MB. | Não declarados | Não | Não |
| `submissao.ficha` | Ficha do artefato | Lê o front matter — ou o `plugin.json` — e confere os campos que o catálogo exige por tipo: nome em minúscula com hífen, descrição entre 10 e 1.024 caracteres, `applyTo` de instrução, versão semver, autor e tags do plugin. | Não declarados | Não | Não |
| `submissao.licenca` | Licença SPDX | Faz o parse da expressão SPDX (`AND`, `OR`, `WITH`, parênteses, `+`, `LicenseRef-`), reconhece identificador e exceção, sugere o identificador canônico de alias como `GPLv3` e avisa sobre copyleft na política permissiva. | Não declarados | Não | Não |
| `submissao.links` | Links e referências | Confere link relativo, âncora de título pela regra de slug do GitHub, caixa do caminho, caminho absoluto, link que escapa da pasta, `http://` e texto genérico, além de asset empacotado sem referência. | Não declarados | Não | Não |
| `submissao.gate` | Portão de submissão | Roda ficha, estrutura, risco, licença e links sobre o bundle do PR e decide o estado: `requires-submitter-fixes` com qualquer bloqueio, `awaiting-review` sem conteúdo, `ready-for-review` sem bloqueio — com o rótulo a aplicar e o a remover. | Não declarados | Não | Não |
| `submissao.publicar` | Publicar pull request | Cria a branch, comita os arquivos de texto e abre o PR no GitHub com o token de `JARVIS_GITHUB_TOKEN` (fine-grained, Contents + Pull requests). Confirmação obrigatória. Binário não passa por aqui: é com o `git`. | Sim | Sim | Sim |
| `submissao.risco` | Risco do texto | Varre o conteúdo linha a linha atrás de guardrail desligado, shell remoto, execução com consentimento automático, versão flutuante, comando destrutivo, sudo, caminho absoluto e segredo — com o segredo mascarado no parecer. | Não declarados | Não | Não |

### Texto (2)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `text.analyze` | Analisar texto | Conta palavras, caracteres, frases, tempo de leitura e termos frequentes. | Não declarados | Não | Não |
| `text.transform` | Transformar texto | Converte maiúsculas, minúsculas, formato de título ou slug para URLs. | Não declarados | Não | Não |

### Vídeo (5)

| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |
|---|---|---|---|---|---|
| `video.analisar` | Analisar interação e IA pessoal em vídeo | Lê captions públicas de YouTube e plataformas permitidas sem gravar arquivo; usa yt-dlp opcional só para legendas, nunca mídia/cookies/login. Entrega trechos com timestamps para analisar como a pessoa orienta a IA e como o assistente é composto. Informa idioma e limites; sem captions, não inventa transcrição nem roda ASR. | Não declarados | Não | Não |
| `video.watch` | Assistir vídeo (/watch rápido) | Atalho rápido e captions-first para vídeos públicos de YouTube, TikTok, Vimeo, X, Instagram, Facebook ou Twitch: usa primeiro as captions nativas; se necessário, yt-dlp coleta somente legendas. Não baixa mídia, usa cookies ou login; não inspeciona imagens nem faz ASR. | Não declarados | Não | Não |
| `video.drive_dividir` | Baixar do Drive e dividir vídeo | Recebe o ID ou o nome exato de um vídeo do Google Drive, localiza apenas uma correspondência, baixa esse arquivo autorizado e divide em duas partes MP4. Requer OAuth de leitura do Drive, JARVIS_ACOES=1 e confirmação. Limite 512 MiB; preserva o vídeo baixado e não sobrescreve arquivos. Desktop: corte exato com FFmpeg; Android: remux nativo em quadro-chave próximo ao meio, limitado aos codecs compatíveis com MediaMuxer. | Sim | Sim | Sim |
| `video.baixar` | Baixar mídia autorizada | Baixa um único arquivo de vídeo ou áudio de YouTube, TikTok, Vimeo, X, Instagram, Facebook ou Twitch ao qual a conta do usuário tenha direito de acesso, para `videos/` na área do JARVIS (limite 512 MiB), com confirmação obrigatória. Opcionalmente lê cookies da sessão Chrome/Chromium/Edge/Firefox/Brave/Opera/Vivaldi no host, sem pedir ou guardar senha; entre na conta no navegador do host antes. Não contorna DRM, paywall nem bloqueios. Requer rede e yt-dlp instalado (dependência do JARVIS ou `sistema.instalar` com `pip:yt-dlp`, sob as travas do host). | Sim | Sim | Sim |
| `video.dividir` | Dividir vídeo em duas partes | Editor local: divide um vídeo da área do JARVIS em duas partes MP4 ao lado do original, que nunca é sobrescrito. Desktop: FFmpeg reencoda no meio exato. Android integrado: APIs MediaExtractor/MediaMuxer cortam no quadro-chave mais próximo do meio, sem binário FFmpeg; pode haver diferença de duração e somente codecs compatíveis com o muxer Android são aceitos. Pré-visualiza duração e nomes; exige confirmação e JARVIS_ACOES=1. Limite 512 MiB. | Sim | Sim | Sim |
