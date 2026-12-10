# A árvore da janela: ver os elementos sem tocar (0.82.0)

Etapa 1 do que o [`vercel-labs/agent-desktop`](ANALISE-AGENT-DESKTOP.md) propõe.
O `mesa.py` antigo só via **títulos** de janela e clicava por coordenada que você
ditava — sem saber se acertou. Aqui o JARVIS passa a **ler** o que a janela
publica sobre si mesma.

## O maestro: juntar os degraus num objetivo (0.91.0)

As etapas anteriores deram **olhos** (ler a árvore) e **mãos** (abrir, escrever,
conferir). Faltava a cabeça que decide a ordem — e ela chegou com uma escolha
deliberada: **não usar modelo**.

O motivo é o mesmo desta semana inteira. Um passo errado com confiança custa
mais que um passo a menos. Então o plano não é gerado, é **declarado**:

```python
Procedimento(
    id="consertar-erro",
    precisa=("erro",),
    grupos=(("conserta", "arruma", "diagnostic", "corrig"),),
    passos=(
        Passo(skill="conserto.diagnosticar", campos={"erro": "$erro"}),
        Passo(skill="conserto.dossie",       campos={"erro": "$erro"}),
        Passo(skill="conserto.propor",       campos={"erro": "$erro"}),
    ),
)
```

`precisa` são substrings que precisam aparecer todas; `grupos` são grupos em que
**pelo menos uma** de cada grupo precisa aparecer. É assim que "salva" e
"guarda" viram a mesma intenção sem uma lista de sinônimos solta: o
procedimento exige *um* verbo de pesquisa **e** *um* de gravação.

### Por que grupo, e não uma lista só

"procura passagens e salva no arquivo" só casaria com `("guard",)` se eu
tivesse escrito "salva" dentro da lista — e amanhã "anota" quebraria de novo. O
primeiro teste que escrevi falhou exatamente aqui. Grupo é a forma certa: cada
intenção é uma condição, e todas as condições precisam valer.

### O que o maestro **não** faz, e é de propósito

- não abre shell nem interpreta expressão livre (`$1.__class__` devolve vazio —
  e há teste para isso);
- não escolhe skill por modelo;
- não segue depois de um erro;
- não grava arquivo vazio quando a busca voltou sem nada.

### 0.91.1 — a sonda passou a ler o `.env`

Achado antes do primeiro teste no PC: o `arvore_sonda.py` roda solto no
terminal e **não** carregava o `.env` — só o `server/app.py` carregava. Com
`JARVIS_HOST_REDE=1` no arquivo, a fila parava no passo 1 dizendo "Rede
desligada". Medido no sandbox: antes, mensagem de configuração; depois, falha de
rede de verdade. O mesmo valia para `JARVIS_FILES_ROOT`, que decidiria em qual
pasta o maestro grava.


### 0.91.2 — passo que não leu nada não conta como feito

Olhando a execução de verdade (e não só o plano): `conserto.diagnosticar`
devolvia `{"lido": false, "motivo": "Não há erro no diário…"}` e o maestro
seguia para o dossiê e para a proposta, terminando com "todos os 3 passos
rodaram". Dossiê de erro que ninguém leu.

Agora o passo declara `exigir="lido"`, e o maestro confere **antes** de aceitar
o passo: se voltar falso, a fila para com `nao_confirmado` e a saída da skill no
motivo. Declarado, não adivinhado — skill sem campo de confirmação não tem
`exigir` e nada muda.

Junto: cada passo passou a mostrar `voltou: …` (antes só dizia "feito"), o plano
avisa `só vale se voltar lido=true`, e o `$erro` do conserto corta no
`Traceback` quando você cola o erro junto com a frase.


### 0.91.3 — a primeira execução no PC do dono

Medido no `D:\JARVIS`, em 0.91.2. Três defeitos, os três reais:

| o que apareceu | por que era defeito | correção |
|---|---|---|
| `fonte=colado` sem erro colado, `exceção: :` | o pedido inteiro ia como traceback; a skill dizia `lido: true` e o dossiê saía vazio | `erro_do_pedido` só devolve algo que **pareça** erro; senão vazio, e a skill cai no diário |
| `versão: 0.75.0` no dossiê | `conserto.VERSAO` era a versão em que o módulo nasceu | dossiê usa `atualizacao.VERSAO`; teste recusa o `0.75.0` |
| `3. conserto.propor — feito` sem propor | o provedor falhou dentro da skill, sem exceção | passo declara `exigir="proposto"` |

E a parada ganhou **dica declarada no passo**, para a resposta dizer o que fazer
e não só o que faltou:

```
Parei no passo 1 (conserto.diagnosticar): a skill rodou mas não concluiu (lido=false): …
O que fazer: o diário de erros não tinha nada e o pedido não trouxe erro. Cole o traceback junto com o pedido.
```


### 0.91.4 — traceback numa linha só

Achado ao preparar o comando de teste para o PC, antes de mandar. O
`diagnosticar` procurava o tipo da exceção com `^...$` em modo multilinha, então
um traceback colapsado numa linha (terminal estreito, chat, ou o maestro
montando o texto) não tinha `KeyError` no começo de linha: o dossiê saía com
`exceção: :` e causa `desconhecida`.

Agora, se o começo de linha não achar, a busca fica com a **última** ocorrência
em qualquer posição — num traceback, a exceção é a última coisa escrita. Dois
testes fixam: linha única acha e classifica, várias linhas continua igual.


### 0.91.5 — o dossiê inteiro e a falha da IA com causa

Duas coisas que só aparecem quando a máquina funciona: na primeira execução em
que o diagnóstico **achou** o erro (`IndexError`, `server/app.py` linha 318), o
dossiê saiu cortado em 160 caracteres e a falha do passo 3 saiu como
`AIUnavailable` — o nome da exceção, não a explicação.

- `Passo.mostrar_texto`: o terminal imprime o documento inteiro entre
  marcadores; a API continua resumida. Só o passo que produz documento abre.
- `conserto.propor` passou a usar o `str()` do erro: `AIUnavailable` existe para
  poder ser mostrada sem segredo, e diz se a chave foi recusada, se está no
  limite ou se é rede.


### 0.91.6 — o 400 do provedor

No PC: o dossiê saiu inteiro (missão cumprida) e o passo 3 parou com
`O provedor não respondeu (AIUnavailable): o provedor de IA respondeu com HTTP 400.`

400 não é chave (401) nem cota (429): é pedido recusado. E o motivo que o
provedor mandou estava sendo **descartado** — só dois formatos de corpo eram
lidos (`error.message` e `message`). Formato desconhecido virava mensagem vazia.

- `detalhe_do_corpo` passou a aceitar `detail` e `error` como texto, e a mostrar
  o corpo cru (limpo, cortado) quando nada casa.
- A frase do 400 diz o que fazer e aponta `conferir-ia.py`.
- `conferir-ia.py`: script novo que lista os modelos que **a chave vê**
  (`GET /models`, sem gastar geração) e diz se o nome configurado está lá.

Causa mais provável, e é de graça confirmar: nome de modelo de um provedor com
chave de outro — `llama-3.3-70b-versatile` (Groq) × `meta-llama/llama-3.3-70b-instruct`
(OpenRouter). A chave está boa; o nome é que não existe ali.


### 0.91.7 — a chave com Ctrl+V dentro

O `conferir-ia.py` respondeu antes de qualquer chamada de rede:
`chaves: 1 configurada(s) ['\x16…\x16']` — 4 caracteres, dois deles `\x16`.

`\x16` é o código de controle do **Ctrl+V**. No console do Windows 10
(10.0.14393) o Ctrl+V **não cola**: escreve o caractere. A chave foi gravada
com lixo nas pontas, o provedor respondeu 400, e a investigação ia para o
modelo — lugar errado.

- `sem_controle()` em `server/ai.py`, `server/chaves.py` e `configurar-chave.py`:
  caracteres de controle saem na leitura (preservando `\t\n\r` — tirar a
  quebra de linha cola linhas e a extração pega chave a mais).
- `chaves.suspeitas()`: diz, em português, que a chave não tem cara de chave e
  que o Ctrl+V foi o culpado; `estado()` devolve a lista.
- `conferir-ia.py` para **antes** da rede quando há suspeita.
- `configurar-chave.py` limpa ao digitar e avisa quando removeu algo.

Colar no console antigo: **botão direito do mouse**, não Ctrl+V.


### 0.91.8 — o script passa a dizer onde pegar a chave

Medido no PC: `configurar-chave.py` abria com `Provedor [OpenRouter]:` e nenhuma
palavra sobre onde criar a chave. Quem nunca fez isso fica parado no prompt —
foi exatamente a pergunta do dono. O endereço já estava no catálogo
(`provedores.onde`), só não era impresso.

- `guia_do_provedor()` + `mostrar_guia()`: endereço, passo a passo, aviso do
  botão direito (Ctrl+V não cola no console antigo) e o modelo sugerido.
- O endereço reaparece no prompt da chave, quando a tela já rolou.
- Provedor fora do catálogo não quebra: só não mostra endereço.


### 0.92.1 — “passar esses dois apps/jogo para o iPhone de graça”

> to testando e quero passar esses dois apps/jogo para o iphone de graca

Na tela **Meu jogo** havia dois APKs e nenhuma resposta. O documento
`docs/JOGO-NO-IPHONE.md` já explicava o caminho WebGL — mas explicava para
“um jogo qualquer”, e os dois pacotes do dono **não são jogos**: um é ReVanced
do YouTube (`com.google.android.youtube`) e o outro é microG
(`app.revanced.android.gms`). Mandar os dois “exportarem em WebGL” seria a
frase certa para o pacote errado.

Então o veredito passou a ser **por pacote**, em `jogo.caminho_para_iphone`:

- motor com export web (Unity, Godot, GameMaker, Construct, Cocos, Defold,
  LibGDX) → **sim, de graça**, com o passo a passo do menu daquele motor —
  e o aviso de que quem vai para o iPhone é o export, não o APK;
- Unreal → não: a Epic removeu o HTML5 na 4.24;
- Flutter/React Native → não a partir do APK: só o projeto gera build web;
- Cordova → o conteúdo já é página (`www/`), mas o JARVIS não extrai de APK;
- ReVanced/Vanced → **não existe no iOS**; a resposta entrega o que existe
  (app oficial grátis, bloqueador no Safari, TestFlight instável);
- microG → não há o que instalar no iPhone, e ele nem seria necessário;
- motor desconhecido → não promete: diz que seria chute.

O veredito sai em três lugares: `relatorio.iphone` (JSON), o texto do chat e um
cartão no topo da análise, com **passo a passo**, **custo** e **limite** — e
nunca promete `.ipa` grátis.

Faltava também o caminho de volta: o `.bat` funcionava, mas o dono estava na
tela. A área **Testar no iPhone** aceita o `.zip` da pasta do export, achata o
zip do Unity, cobra o `index.html` e mostra o endereço real do servidor do jogo
(`http://<ip>:8099/`, calculado pelo mesmo código do console).

O dono voltou com a condição que importa: *“não quero que mude nada do app, só
que dê para rodar no iPhone”*. Então o veredito do YouTube passou a trazer o
caminho mais próximo disso — e ele não é exportar nada: é **sideload de um
`.ipa` já pronto** (YTLite/uYou+) com AltStore/Sideloadly e Apple ID comum,
grátis por **7 dias** e renovado pelo PC, ou 1 ano com conta de
desenvolvedor. O relatório diz também o que o JARVIS **não** faz: instalar no
iPhone, gerar `.ipa` e assinar app.

**Defeito achado no caminho:** o texto do relatório de um app que não é jogo
terminava com “o que muda o jogo de verdade — equilíbrio, controles, ritmo”. A
frase é de outro relatório; agora o app tem a sua.

### 0.92.0 — o que era “não faz por decisão” passa a fazer

> adicione essas coisas arrume oq tiver q ser arrumado e adicione filosofia,
> psicólogo, psicologia, como responder uma mulher por msg/presencialmente como
> se comportar dicas e ideias como comecar uma conversa como ir levando a garota
> para q ela queira ou de vontade de ela sair cmg ou q se apaixone por quem eu sou

A 0.91.46 tinha listado doze módulos que liam, mediam ou planejavam e paravam
ali. O dono leu e pediu o efeito. O efeito entrou em duas camadas separadas de
propósito:

**`server/acoes.py`** — a mão. `smtplib` com TLS, REST do Google com token
OAuth, `webbrowser` para abrir aba, conversão por tabela fechada (pandoc,
LibreOffice, ImageMagick, ffmpeg), renderizador **próprio** de Mermaid
`flowchart`/`graph` (sem Puppeteer), Graphviz para DOT, `jadx`/`apktool` para
descompilar, `pytest`/`npm test` preso à pasta, a API do GitHub para PR
(blob → tree → commit → ref → PR, ou PATCH quando a branch já existe), vetores
por provedor ou hash local **declarado**, e o maestro executando plano com teto
de passos. Tudo com `JARVIS_ACOES=1` e confirmação em dois tempos: sem
`confirmed`, a resposta é o **plano**, nunca o efeito.

**`server/conversa.py`** — a parte humana. Oito escolas de filosofia com
pergunta, prática e limite; sete conceitos de psicologia com a base declarada e
o exagero popular ao lado; aberturas por contexto; princípios para a conversa
não morrer; o convite com saída fácil e o “não” tratado como resposta; a revisão
da mensagem (tamanho, perguntas, cobrança, pressão, elogio ao corpo antes da
hora); e a lista de recusas com motivo — neg, insistir depois do não, chantagem,
personagem falso, confundir, vigiar.

A parte do pedido que **não** se entrega é “fazer ela se apaixonar”. Isso não é
técnica honesta, é pressão com nome bonito — e está escrito em
`docs/CONVERSA.md`, na lista `RECUSADOS` e nos testes. Crise e violência são
interceptadas **antes** de qualquer conteúdo: 188 (CVV), 180 e 190.

Os dois defeitos que os testes pegaram antes de virarem rotina: `revisar()`
mandava texto vazio ao detector (violência no rascunho passava calada) e o
parser do Mermaid apagava o rótulo de um nó repetido (`B[Pedido]` na primeira
linha, `B` na segunda). Também caiu um `_NO_MM` que ninguém usava e uma chave
`idea_key` vazia.

No frontend, a aba **Guia de conversa** (`/guia`) junta as oito seções numa
página só, com o catálogo vindo do servidor — as recusas na tela são as mesmas
do código, não um texto de marketing.

### 0.91.46 — “e o que mais o JARVIS não faz?”

> e oq mais o jarvis atualmente ele nao faz?

Pergunta de inventário, não de recurso. A resposta fácil seria listar os
módulos “estáticos” do README — mas essa lista mistura três coisas que não se
misturam: o que **não tem como**, o que **não faz de propósito** e o que **não
faz por falta**. Quem lê “o navegador não abre aba” e “não roda no iPhone” na
mesma lista conclui que o projeto é menor do que é; quem lê “não faz OCR” (como
o README dizia) conclui que é maior do que é.

A lista foi para `docs/NAO-FAZ.md`, em três seções, com o caminho que existe em
cada caso. E — o ponto desta versão — **virou teste**: `test_nao_faz.py`
confere as lacunas (a rota de comparação de APKs continua ausente, `jogo.*` não
existe como skill, `celular.instalar` não existe), confere as decisões (IA sem
visão, sem streaming, host `127.0.0.1`) e confere o “já faz” (OCR de PDF, voz do
navegador, OBB, teto de 2 GB). Fechar uma lacuna quebra o teste de propósito.

O defeito que apareceu no caminho: o README dizia **“PDF não tem OCR”** e o
`server/ocr.py` existe, é usado por `biblioteca.py` e lê PDF escaneado com
Tesseract + `pypdfium2`. A frase estava errada desde que o OCR entrou, e
sobreviveu porque nada a cobrava. Agora o teste reprova se ela voltar.

### 0.91.45 — “pq o obb não é analisado? pode fazer o javis analisar pfv”

> pq o obb mao e analisado? pode fazer o javis analisar pfv

“O OBB não é analisado” estava escrito em três lugares (a tela, a recusa de
tamanho e `docs/ENGENHARIA-REVERSA.md`). Era verdade **pela metade** e servia
mal: o OBB é onde mora quase todo o peso de um jogo — texturas, áudio, vídeo —,
e quem acabou de gerar um build quer saber o que tem dentro dele.

A metade falsa é que o OBB não é um APK: não tem `AndroidManifest.xml`, não tem
DEX, não tem assinatura. As perguntas do APK não se respondem nele. Mas as
perguntas do **OBB** sim, e elas são as que quebram o jogo em silêncio:

1. **o nome** — o Android procura `main.<versionCode>.<pacote>.obb`. O OBB da
   versão 20 com o APK da 14 existe, está do lado do APK, e **não é usado**: o
   jogo procura `main.14.<pacote>.obb`, não acha, e abre sem os dados. Antes,
   ninguém via isso;
2. **o conteúdo**, quando ele abre como ZIP (o caso do OBB gerado pelo Unity):
   quantos arquivos, quanto pesa cada pasta e os dez maiores;
3. **o que não comprime à toa** — 30 MB de JSON/WAV guardados sem compressão
   só engordam o download;
4. **o que não dá para ler** — OBB cifrado com o `jobb` não expõe a lista sem a
   chave, e a resposta é “não dá para listar, e por quê”, nunca uma lista
   inventada.

## Medido no JARVIS de verdade (porta 8151)

| cenário | o que voltou |
|---|---|
| `main.14.com.exemplo.jogo.obb` com o APK v14 | ZIP, **8 arquivos**, **8,6 MB** descompactado, entropia 3,08, maiores arquivos listados, conferência `igual / igual` |
| `main.20...obb` na mesma pasta do APK v14 | **CRÍTICO** “O número do OBB não bate com a versão do APK” — e a frase ensina: *renomeie para `main.14.com.exemplo.jogo.obb`* |
| OBB enviado **antes** do APK | pasta `jogos/com-exemplo-jogo/`, e o APK que chega depois **entra nela** (uma pasta, o par junto) |
| OBB sozinho (sem APK) | relatório `somenteObb: true`, com o bloco do OBB e a saída “envie o APK para eu conferir pacote e versão” |

## O que mudou no código

- `server/obb.py` (novo): `do_nome()` lê `main|patch.<versionCode>.<pacote>.obb`;
  `analisar()` abre como ZIP (só o diretório central), calcula áreas, maiores,
  entropia por amostra (2 MB) e produz achados com o formato do resto do
  projeto; `conferir()` compara com o APK e transforma a divergência em achado.
- `server/jogo.py`: `EXTENSOES_ACEITAS` (APK + `.obb`), `parte_do_obb()` (o OBB
  entra na pasta do APK do mesmo pacote), `parte_do_obb_orfao()` (o APK entra na
  pasta do OBB quando ele chegou primeiro), `relatar_parte()`, `relatar_obb()`,
  `texto_obb()` e o bloco do OBB no texto do APK. Pacote que traz OBB dentro
  (XAPK) ganha achado apontando o envio separado.
- `server/app.py`: a rota de upload aceita `.obb` e decide a pasta pelo pacote;
  antes de transmitir, lê o manifesto do próprio upload para saber se há uma
  pasta de OBB esperando o APK.
- `src/lib/api.ts` + `src/pages/JogoPage.tsx`: o OBB aparece na lista da pasta,
  tem bloco próprio no painel (formato, arquivos, tamanho aberto, selo de
  conferência, achados e maiores arquivos) e a área de arrastar aceita `.obb`.
- `analisar-jogo.py`: listar uma pasta só com OBB estourava `apks[0]` — o `.bat`
  morria antes de mostrar qualquer coisa.

## O que continua verdade

O OBB **cifrado** (por exemplo, gerado com `jobb -k`) não é decifrado: o
relatório diz que não consegue listar e mostra o que consegue (nome, tamanho,
entropia, conferência). Nada é extraído em disco: o ZIP é lido pelo diretório
central, como no resto do projeto.

E o limite do Play não muda por causa disso: são **100 MB de APK + OBB de até
2 GB** (um `main` e um `patch`) no formato antigo, ou AAB com Play Asset
Delivery, com 1,5 GB por asset pack. O JARVIS lê o pacote; publicar é outra
conversa, e o texto diz qual é.

### 0.91.44 — “e se o meu app ou jogo tiver 1 GB ou 500 MB?”

> ta mas e se o meu app ou jogo tiver 1gb ou 500 mb?

A pergunta veio logo depois de a Reversa explicar que o APK grande pertence à
aba “Meu jogo”. Faltava o outro lado da frase: a aba dizia aceitar **600 MB**,
e o dono tem jogo que pode passar de 1 GB. “Aceita até 600 MB” é uma resposta
para um problema que ninguém tem — jogo grande é o normal.

Medido antes de mexer:

| arquivo | teto de 600 MB | teto de 2 GB |
|---|---|---|
| 500 MB (524 MB de APK) | 200 em **3,1 s** | 200 |
| 1 GB (1.101 MB de APK) | **413** “O APK passa de 600 MB” | 200 em **6,8 s**, análise gravada em `jogos/<parte>/` |
| 2,1 GB | 413 | 413 em **8 ms**, zero bytes enviados |

O envio já era em pedaços de 1 MB desde a 0.91.38: o pico de memória do
servidor foi de **83,8 MB para 89,7 MB** num envio de 1 GB. Não era a
transmissão que impedia — era o número, e o disco.

O que mudou:

- `MAXIMO_BYTES` de 600 MB para **2 GB**; a tela anuncia o mesmo valor
  (`LIMITE_TEXTO`) e os dois são presos pelo mesmo teste.
- `MARGEM_DISCO` (500 MB) e `espaco_livre()`: a conta é feita **antes** de
  escrever o primeiro byte e repetida a cada 64 MB — durante o envio o arquivo
  existe duas vezes (temporário do pedido + pasta do jogo). Sem espaço, `507`
  com “o disco tem X livres, preciso de mais 500 MB de folga. Nada foi
  guardado”. Antes, o disco enchia e sobrava erro de sistema em inglês e pasta
  pela metade.
- `rotulo_bytes()`: 2 GB, 600 MB, 1,1 GB — o número que a pessoa lê é o mesmo
  que o servidor cobra.
- Acima de 2 GB, a recusa manda dividir em **main + patch** (até 2 GB cada) ou
  usar **Play Asset Delivery** com o AAB. (Na 0.91.45 o OBB passou a ser
  analisado, então “sem o OBB” deixou de ser conselho.)

O que a medição **não** muda: o Android só instala APK até um certo tamanho e a
Play trabalha com **APK de 100 MB + OBB de até 2 GB cada** (ou AAB com Play
Asset Delivery). Ou seja: 1 GB serve para testar no aparelho; para publicar, o
caminho é dividir o pacote.

### 0.91.43 — “e o engenharia reversa ta funcionando?”

> e o engenharia reversa ta funcionando?

“Deve estar” não é resposta. Então a pergunta virou medição: subi o JARVIS,
mandei quatro arquivos de verdade para a área reversa e apertei os cinco
botões. Nada de opinião sobre o código — o que a tela devolveu:

| botão | arquivo | o que voltou |
|---|---|---|
| Inspecionar | APK de teste | “ZIP / arquivo compactado”, entropia **7,2747**, 4 entradas, 46 strings |
| Layout | APK de teste | as 4 entradas do ZIP, com tamanho comprimido e CRC |
| Strings | APK de teste | achou `lib/arm64-v8a/libunity.so` e `classes.dex` — os dois nomes que identificam o pacote |
| Entropia | APK de teste | 7,2747 no arquivo; blocos sem região cifrada |
| JavaScript | `app.js` com `ipcRenderer` | 1 módulo, fato `electron.ipc-renderer` na **linha 2** |

Para não testar só ZIP: um ELF de verdade (`/bin/ls`) voltou “ELF64
little-endian”, **31 seções** e 2 imports; um PNG voltou com entropia
**7,7625**. Em todas as respostas, `executed: false` e `readOnly: true` — a
Reversa lê, não roda. E `server/tests/test_reverse.py`: 15 testes passando
(agora 16).

Então: **funciona**. O que não funcionava era o que ela fazia quando
**recusava** — e recusar calado é pior que recusar, porque parece que o botão
não respondeu.

Dois defeitos, os dois do tipo que só aparece usando:

1. **APK acima de 25 MB.** Escolher o arquivo no seletor não fazia nada. Nem
   erro, nem “grande demais”, nem envio. O `input` voltava vazio e a tela
   ficava igual. Quem arrastou um APK de verdade (todo APK de jogo passa de
   25 MB) conclui que a Reversa está quebrada — e não está: o teto é 25 MB, e
   o APK do jogo tem a aba “Meu jogo”, com 600 MB.
2. **Pasta com arquivo descartado.** Arrastar uma pasta filtrava o que não
   cabia e ainda anunciava “pasta enviada”, com a contagem dos que sobraram.
   O arquivo grande sumia sem nome e sem motivo.

A correção saiu do componente e virou uma função pura,
`src/lib/artefatos.ts`: `classificarArquivos()` devolve `aceitos`,
`recusados[{nome, motivo, bytes}]` (motivo `grande`, `formato`, `oculto` ou
`vazio`), `totalBytes`, `excedeTotal` e `excedeQuantidade`;
`explicarRecusa()` transforma o motivo em frase — e, no caso do APK grande,
manda para a aba certa com o teto de lá. `resumoDaTriagem()` cita até três
recusados e conta o resto. A tela passou a usar isso nos dois caminhos (o
seletor de arquivo e o arrastar de pasta), e o aviso de sucesso agora fala
**só** dos aceitos. São 14 testes em `artefatos.test.ts`, um por jeito de
sumir calado.

Terceiro ajuste, menor e da mesma família: quem chama a API direto recebia
`413` com a frase “A requisição excede o limite de tamanho.” — sem número e
sem saída. Agora a resposta diz o teto (25 MB), para onde ir (aba “Meu jogo”,
600 MB) e devolve `limitBytes`; o teto de 600 MB do jogo tem a mesma frase, e
as duas estão presas por teste (`test_reverse.py` e `test_jogo.py`).

**O que continua feio, e fica escrito:** mandar 26 MB pela API, no fio, ainda
termina em conexão cortada antes do JSON chegar — o servidor recusa pelo
`content-length` e fecha sem ler o corpo, e o cliente que está escrevendo
recebe *reset*. Pela tela isso não acontece (a triagem barra antes de enviar),
e drenar 26 MB só para recusar seria pior que o sintoma. É limitação
registrada, não promessa de conserto.

### 0.91.42 — “em qual aba ta? e onde eu jogo o apk”

> e eu perguntei pq o unico lugar do jarvis q achei para jogar e analisar o
> arquivo foi na aba reversa

Ele estava certo, e a resposta era incômoda: **não havia aba**. O upload de
APK existia em dois lugares e nenhum era o jogo:

- a **Reversa** aceitava `.apk` como artefato genérico — 25 MB de teto, sem
  manifesto, sem motor, sem “o que melhorar”;
- o `analisar-jogo.bat` fazia a análise certa, **fora da tela**.

Quem procura “onde eu jogo o apk” abre o menu, vê “Reversa” (que aceita
`.apk`) e para ali. O caminho existia, mas não tinha endereço.

| antes | agora |
|---|---|
| só Reversa, 25 MB, sem análise de jogo | aba **Meu jogo**, 600 MB, com a análise inteira |
| arrastar o APK no `.bat` (fora da tela) | arrastar o APK **na aba**, que envia para `jogos/<parte>/` e já analisa |
| relatório só no console | cartões de métrica + achados com severidade, na tela |
| dois APKs soltos na mesma pasta | cada um na pasta dele, com `analise.txt` e `analise.json` ao lado |

Três decisões que valem registro:

1. **A aba fica ao lado da Reversa, no menu.** É o vizinho que o dono já
   conhecia; esconder em “Configurações” ou só no chat repetiria o erro.
2. **A Reversa aponta para lá.** Quem chegar primeiro na Reversa (como ele
   chegou) lê, no topo, que o APK do jogo tem aba própria — e o porquê: 600 MB
   contra 25 MB, e a análise de pacote que a Reversa não faz.
3. **O contrato do relatório virou teste.** O `tsc` reprovou três campos que o
   front declarava errados (`maiores.mb`, `areas` como objeto, `permissoes` como
   string). O teste prende o formato para os dois lados não se afastarem.

### 0.91.41 — dois APKs: separar, analisar e guardar cada um na sua pasta

> ta vou testar com dois apks meus
> nn sao diferentes mas quero usar os dois para teste

Dois pacotes do mesmo jogo, para testar. O que não podia acontecer era o que
estava acontecendo em dois lugares:

1. **o `.bat` entregava só o primeiro.** A chamada era `analisar-jogo.py "%~1"`,
   e o segundo APK era ignorado **em silêncio** — o dono arrastava dois e
   achava que tinha analisado os dois;
2. **os dois caíam soltos na mesma pasta**, e as análises não tinham dono. Com
   dois builds do mesmo jogo, não dava para saber qual relatório era de qual.

Agora cada pacote tem a pasta dele:

    storage/user-files/jogos/
      teste-1/
        teste-1.apk
        analise.txt
        analise.json
      teste-2/
        teste-2.apk
        analise.txt
        analise.json

Três decisões que valem registro:

1. **A análise fica ao lado do APK.** `analise.txt` é o que se lê; `analise.json`
   é o mesmo relatório para a tela. Quem abre a pasta meses depois sabe de qual
   build é aquele texto sem procurar em outro lugar.
2. **Nada se mistura nem se sobrescreve.** O mesmo arquivo arrastado de novo
   reaproveita a pasta (`novo=False`); dois arquivos de mesmo nome viram `jogo/`
   e `jogo-1/`. Nome igual em duas pastas, o chat **pede qual** em vez de
   escolher calado.
3. **O formato antigo continua valendo.** APK solto na raiz de `jogos/`
   (0.91.38–0.91.40) é listado e analisado como antes — atualizar não quebra o
   que já estava guardado.

O `.bat` passou a chamar `%*` (todos os arquivos arrastados), e o `--lista`
mostra `teste-1/ — teste-1.apk — 8,4 MB (analisado)`. A comparação entre dois
pacotes continua existindo (`--comparar`), mas como ferramenta opcional: o dono
disse que os dois são para teste, não antes/depois.

### 0.91.40 — “não dá para baixar no iPhone?”

> entao so da para rodar via web?? nao da para baixar no iphone?

A pergunta tem duas respostas, e misturá-las é o que faz o dono perder tempo:

| o que ele quis dizer | resposta |
|---|---|
| ícone na tela de início, abre em tela cheia | **sim, de graça** — e é o que esta versão faz |
| app `.ipa` instalado | só com conta Apple Developer (US$ 99/ano) + Mac |
| APK instalado | não existe no iOS |

A 0.91.39 servia o export, mas o Safari mostrava a barra de endereço e um
favicon qualquer. Agora a página servida sai com `apple-touch-icon`,
`apple-mobile-web-app-capable` e `manifest`, e o ícone (180 e 512) é
**desenhado no próprio servidor** — sem Pillow, sem arquivo extra no export.

Três decisões que valem registro:

1. **O arquivo do export não é tocado.** As tags entram na resposta HTTP; o
   `index.html` no disco continua igual ao que o motor gerou. Teste compara os
   bytes antes e depois.
2. **A injeção é idempotente.** A marca `data-jarvis-pwa` impede que uma
   página já preparada ganhe as tags duas vezes (e o `count` está no teste).
3. **O ícone foi olhado, não só testado.** O primeiro PNG saiu com três linhas
   atravessando o fundo: a distância era à **reta** da aresta, e o
   prolongamento dela pintava o ícone inteiro. Virou teste de regressão que
   conta pixels fora da marca.

### 0.91.39 — “testar no meu iPhone”: o APK não roda lá

> ta bom e dps q esse apk estiver bom eu quero testar no meu iphone

A resposta fácil seria “sim” e um tutorial de instalar APK no iPhone — que não
existe. O iOS só executa aplicativo assinado pela Apple; nenhum programa
instala um `.apk` num iPhone.

O caminho de graça é outro, e é o mesmo jogo: **exportar em WebGL/HTML5** e
abrir no Safari. Quem faz o export é o motor; o JARVIS faz o que faltava —
transformar a pasta do export em um endereço que o iPhone abre.

| antes | agora |
|---|---|
| “testar no iphone” caía no modelo, que inventava um passo | `jogo_web.py` serve o export no Wi-Fi, e o chat diz o fato primeiro |
| servir um export da Unity “na mão” dá tela preta | `.gz` sai com `Content-Encoding` (sem isso o Safari recebe lixo) |
| zip do Unity vem com pasta dentro | `index.html` é procurado e a pasta é achatada |
| abrir o JARVIS para o iPhone seria abrir a API | servidor separado, outra porta, só arquivos do export |

Três decisões que valem registro:

1. **O fato vem antes do passo.** A primeira linha da resposta é “APK não roda
   em iPhone”, não uma lista de cliques que termina em frustração.
2. **O servidor do jogo não é o JARVIS.** Outro processo, outra porta, nenhuma
   rota da API. `/api/health`, chaves e `.env` dão `404` ali — e há teste
   pedindo cada um deles.
3. **O diagnóstico é a própria janela.** Cada arquivo que o iPhone pede aparece
   com o código; nenhum pedido quer dizer “não chegou no PC” (rede, firewall,
   Wi-Fi de visitante) — não “o jogo está quebrado”.

Limites declarados: sem Mac, sem conta Apple e sem HTTPS, o que não roda é
`SharedArrayBuffer` (export com threads); a App Store continua exigindo Mac +
US$ 99/ano, e isso está escrito em `docs/JOGO-NO-IPHONE.md`.

### 0.91.38 — o APK do jogo: analisar o pacote, não opinar sobre ele

> eu to criando um jogo q ele e apk quero q o jarvis possa analisar meu jogo e
> melhorar ele

“Melhorar o jogo” é pedido grande, e a tentação é responder com conselho de
game design que ninguém mediu. O que dá para fazer sem inventar é ler o
**pacote** e dizer, com base no que está dentro dele, o que está errado e onde
se conserta: manifesto, motor, ABIs, tamanho, assinatura, permissões.

| antes | agora |
|---|---|
| “analisar meu jogo” caía no modelo, que não vê o APK | `server/jogo.py` lê o pacote e devolve achados |
| motor do jogo: adivinhação pela conversa | marca **real** no ZIP: `libunity.so`, `libgodot*.so`, `libUE4.so`, `*.pck`, `assets/bin/Data`… |
| “está grande” sem número | tamanho descompactado, por área (`assets/`, `lib/`, `res/`, dex) e os 10 maiores arquivos |
| conselho genérico | cada achado diz **o que é**, **por que importa**, **como melhorar** e **onde** (motor, build) |

Três decisões que valem registro:

1. **Nada é descompactado no disco.** O APK é lido por dentro do ZIP, em
   memória: 600 MB de teto, 60 mil entradas, manifesto até 4 MB. Análise local,
   sem enviar o arquivo para lugar nenhum — e isso está escrito no relatório.
2. **`classes.dex` não é marca de motor.** A primeira versão reconhecia LibGDX
   por ele; o teste mostrou que **todo** APK tem `classes.dex`, então todo jogo
   virava LibGDX. Marca genérica não identifica nada, e o teste que reprovou
   isso ficou no arquivo.
3. **O manifesto binário é lido de verdade.** Sem `aapt2`, sem Android SDK: o
   AXML é interpretado com `struct` (pool UTF-16, resource map, start
   elements). O molde do teste é montado byte a byte, e o teste exige que a
   string esteja **em UTF-16** — procurar ASCII nos bytes não acharia nada.

O caminho do dono é arrastar o APK no `analisar-jogo.bat`: ele copia para
`storage/user-files/jogos`, sem sobrescrever, e imprime o relatório. Depois,
“analisar jogo <nome>.apk” no chat responde o mesmo texto com o selo
`· ANÁLISE DO JOGO (PC)`.

Limite declarado: **este módulo não mede quadros por segundo nem diversão.**
Ele lê o pacote; diz o que o pacote mostra e o que fazer a respeito.

### 0.91.37 — “que dia é hoje” funcionava; o resto ia para o modelo

A pergunta, logo depois da previsão do tempo:

> e se eu perguntar para o javis q dia e hj proximos feriados quantos dias
> faltam para final de semana hj e quarta quinta...?

Medido no parser: **só** “que dia é hoje” era local. “Quantos dias faltam para o
fim de semana”, “hoje é quinta?” e “próximos feriados” caíam em `unknown` e iam
para o modelo — que não tem relógio. O dia da semana ele pode acertar de
memória; o **Carnaval** ele chuta com a mesma confiança com que acerta o Natal.

| pergunta | antes | agora |
|---|---|---|
| que dia é hoje | local (só a data) | local: data, dia da semana e quanto falta para o sábado |
| quantos dias faltam para o fim de semana | modelo | conta local (`Faltam 3 dias para o sábado (21/11/2026)`) |
| hoje é quinta? | modelo | conta local: confirma ou corrige (“quinta-feira é amanhã”) |
| próximos feriados | modelo | `server/calendario.py`: fixos por lei + móveis pela **Páscoa** |
| quanto falta para o Natal | modelo | o próximo Natal de verdade, com a contagem em dias |

Duas decisões que valem registro:

1. **A Páscoa é calculada, não tabelada.** Meeus/Jones/Butcher, o mesmo
   algoritmo da Igreja e do Excel. Dez anos conferidos no teste (2020–2038).
   Tabela de feriado móvel envelhece; conta, não.
2. **Ponto facultativo é dito como tal.** Carnaval e Corpus Christi não são
   feriado nacional por lei. Chamá-los de feriado seria a mesma classe de erro
   de inventar uma temperatura: parece certo e não é.

O dia da semana e a contagem até o sábado ficam no **front** (`src/lib/
calendario.ts`): não dependem de lei, funcionam com a API fora do ar e respondem
na hora. Os feriados ficam no **servidor**, que é onde a lei muda. Sem a API, o
chat ainda responde o dia de hoje e diz o que falta subir.

### 0.91.36 — “vai chover hoje?” era pergunta para o modelo

Depois de a IA provar que respondeu — *“A IA externa respondeu em 2832 ms
(provedor OpenRouter)”* —, a pergunta seguinte do dono foi sobre o que ele ainda
não tinha:

> deu isso e se eu perguntar como esta a previsao de tempo hj ou se vai chover hj?

A resposta honesta, olhando o código: **ia para o modelo**. E o modelo não vê o
tempo — não tem janela, nem relógio, nem previsão. Ou diz *“não tenho acesso a
dados em tempo real”*, ou **inventa** uma temperatura plausível. Numa tela que
acabou de mostrar `· IA EXTERNA`, as duas respostas parecem igualmente
confiáveis. É o mesmo defeito de “prova”, uma camada abaixo.

Agora a frase vira consulta ao **Open-Meteo** — serviço público, sem chave, sem
cota, dois endereços fixos:

| antes | agora |
|---|---|
| o modelo chutava (ou se esquivava) | `tempo.previsao()`: cidade → coordenadas → agora, hoje e amanhã |
| nada dizia a origem | a resposta termina com *“Fonte: Open-Meteo … quem respondeu foi o serviço de previsão, não o modelo”* e a hora da leitura |
| “vai chover?” era texto solto | **número**: `sim, deve chover — 80% de chance` / `não deve chover — 5%` / `talvez` entre 25% e 49% |
| sem cidade, ficava sem resposta | `JARVIS_CIDADE` no `.env`; vazio, Palhoça |
| rede fora virava silêncio | “não consegui falar com o serviço de previsão … e eu não vou inventar uma” |

O parser ganhou as frases comuns (“vai chover”, “previsão do tempo”, “que tempo
faz”, “guarda-chuva”, “temperatura agora”), com dois cuidados: “de hoje” e
“guarda-chuva” **não** viram cidade, e quem escreve “pesquise a previsão do
tempo” continua indo para a busca na web — a pessoa quer a página, não o número.

E o modelo recebeu uma instrução nova: não estimar tempo, cotação nem placar. O
que escapar do parser ganha um “não tenho esse dado”, não um número falso.

### 0.91.35 — o teste disse “OK” para um modelo que não fala

O console do dono, logo depois do `atualizar.bat` da 0.91.34:

    TESTE DE VERDADE (8 tokens por chave)...
    OK   chave 1: HTTP 200
         motivo: respondeu com raciocínio em vez de texto
         o provedor disse: “o modelo pode gastar o limite pensando e não sobrar resposta”

    Pronto: provedor, modelo e chave estão coerentes.

Três linhas que se contradizem, e todas na mesma tela. A 0.91.33 já tinha
ensinado `_testar_uma_detalhado` a marcar `sem_texto` e `testar_modelo` a
recusar — mas o `chaves.testar()`, que é quem responde ao `--testar` e ao botão
“testar” da tela, continuou aprovando pelo **código HTTP**. O modelo escolhido
na véspera era de raciocínio: gasta os 8 tokens pensando e devolve `content`
vazio. O teste viu 200 e disse “OK”.

E o conserto prometido não consertava: `--corrigir` só agia quando o nome
**não estava** na lista. Com o nome na lista (o caso do mudo), ele não
perguntava nada ao modelo e respondia “estão coerentes” — a mesma frase errada,
agora numa execução que parecia um conserto.

| antes | agora |
|---|---|
| 200 aprova, mesmo sem uma palavra | `ok` exige **texto**; 200 mudo é “a chave vale, o modelo não fala” |
| resumo: “A chave respondeu. O cérebro está de pé.” | “A chave está válida: o modelo respondeu HTTP 200 e não mandou texto… — `conferir-ia.py --corrigir`” |
| modelo de **socorro** com 200 mudo “provava” a chave | o socorro também precisa falar |
| `--corrigir` com o nome na lista: nada testado, “coerentes” | `--corrigir` testa o modelo na hora e, se ele não fala, troca |
| 3 candidatos testados | **6** (no console do dono os 3 primeiros eram dois 429 e o mudo) |
| `.env` trocado e a API em memória com o antigo, sem aviso | “feche a janela da API no X e rode iniciar-jarvis.bat” |

O `--corrigir` também passou a dizer o que aconteceu com cada candidato:
*“respondeu, mas sem texto (gastou o limite pensando) — pulando”* é diferente de
*“não (HTTP 429)”*.

### 0.91.34 — “funcionou?” era a pergunta errada para a tela certa

Em 17/11 o dono abriu o JARVIS em `127.0.0.1:8000`, mandou “oi”, recebeu
*“Olá, Victor. Estou por aqui. Você pode me pedir uma tarefa…”* e perguntou:
**“funcionou?”**.

Não tinha funcionado nada. Aquela frase é a skill local `case 'greeting'` do
`AppContext`: texto fixo, sem chave, sem rede, sem modelo. O “oi” não gastou
cota nenhuma. A tela é que não sabia dizer de onde a resposta veio — e por isso
a primeira prova depois de doze versões de trabalho com chave não provava nada.

Três mudanças, todas de texto, porque o defeito era de texto:

| antes | agora |
|---|---|
| a saudação soava igual ao modelo | a saudação termina “(Essa resposta é local, sem IA… diga “testar ia”.)” |
| não havia prova nenhuma na tela | `testar ia` (e “conferir a ia”, “a ia está funcionando?”, “status da ia”) pede ao modelo `Responda apenas: ok`, **cronometra** e imprime “A IA externa respondeu em N ms (provedor X)” |
| falha virava silêncio | “A IA externa NÃO respondeu: …” + o comando que conserta (`conferir-ia.py --corrigir`); sem backend ou sem chave ele diz isso em vez de fingir |

A resposta do teste sai marcada `· IA EXTERNA` no balão — a mesma marca que só
aparece quando o texto veio de fora, pelo `/api/ai/chat`. E o parser ganhou 13
formas de pedir o teste sem roubar os vizinhos (“status do sistema”, “testar
python”, “testar conexão” continuam indo para onde iam).

“oi” continua respondendo na hora, sem gastar cota, de propósito: mandar toda
saudação ao modelo é pagar por uma frase que o programa já sabe. O que muda é
que agora a resposta **avisa** que é local e ensina o comando que mede o resto.

### 0.91.33 — “respondeu” só vale se veio texto

O console de 17/11 terminou com uma escolha: os dois `gemma` deram **429** e o
terceiro candidato — `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` —
“respondeu”. Respondeu **HTTP 200**, e o teste de 8 tokens aprovou.

O problema é o tipo de modelo. Nome com `reasoning` pensa antes de falar, e o
pensamento ocupa o mesmo limite de tokens. Com o JARVIS pedindo 800 tokens, o
raciocínio pode consumir tudo: volta `finish_reason: length` e `content` vazio.
O usuário abre o JARVIS e recebe *“O provedor retornou uma resposta vazia”* —
longe da causa, de novo.

| antes | agora |
|---|---|
| 200 = aprovado | **200 só aprova com texto** (`choices[0].message.content`); vazio vira “respondeu HTTP 200 sem nenhum texto” e o próximo candidato é testado |
| resposta cortada = “vazia” | `finish_reason: length` → **um** segundo pedido com até 3× o espaço (teto de 4.096) |
| vazio e sem espaço → erro | se veio `reasoning`, é ele que aparece — melhor que “resposta vazia” |
| escolha podia cair em modelo de raciocínio | `escolha_modelo` põe `reasoning`/`thinking` **depois** dos de conversa da mesma faixa; e o `--corrigir` avisa “é um modelo de raciocínio: pode demorar” |

E o `--corrigir` passou a contar os 429: eles não são defeito do modelo, são
limite de pedidos da conta gratuita — e agora a tela diz isso.

### 0.91.32 — duas telas que não diziam o que a pessoa precisava saber

Dois consertos pequenos, os dois nascidos de uma pergunta que o dono fez no
console e que a tela não respondia:

**1. “Tem versão nova?” sem data.** O `atualizar.bat` dizia
`Versão nova: 0.91.29 (a sua é 0.91.28)`. Número não é data: não dava para saber
se aquela resposta era de hoje ou de três dias atrás — e o dono atualizou sem
saber se havia algo mais no ar. O manifesto já trazia `gerado`; agora ele sai na
frase (`publicada em 17/11 09:12 UTC`) e o `verificar()` devolve o campo
`publicado`.

**2. `--corrigir` numa cópia que não o conhece.** O comando foi rodado numa
instalação **0.91.29**, publicada antes de a opção existir, e a resposta foi
`conferir-ia.py: error: unrecognized arguments: --corrigi`. Isso é erro de
ferramenta falando com quem não programa. Agora o script usa
`parse_known_args`, e o que sobrar vira:

    Esta cópia do JARVIS não conhece: --corrigir
    Ela é a 0.91.29 — a opção pode ser de uma versão mais nova.
    Rode o atualizar.bat (ele baixa só o que mudou) e tente de novo.

De quebra, o cabeçalho passou a mostrar a versão (`JARVIS — conferir a IA
(0.91.32)`) e o `--corrigir` passou a consertar também o caso em que o **nome
está na lista mas dá 404** — a lista do provedor demora a tirar o morto, e o
teste de verdade é que prova.

### 0.91.31 — o modelo do `.env` tinha morrido, e o conselho era pior que o erro

O console de 17/11 mostrou a chave funcionando (73 caracteres, gravada) e, três
linhas depois, o problema seguinte:

    modelo: deepseek/deepseek-chat-v3-0324:free
    NÃO  o modelo … NÃO está na lista.
    Use um destes:  deepseek/deepseek-chat-v3-0324 · …-v3.1 · …/deepseek-chat

Os três “use um destes” são **pagos**. Numa conta gratuita, trocar para qualquer
um deles só muda o erro de lugar: sai o 404 e entra o 402. O `difflib` estava
fazendo o que sabia — escolher o nome mais parecido — e o mais parecido era o
vizinho pago.

| antes | agora |
|---|---|
| `difflib` sugere o mais parecido | `server/escolha_modelo.py`: **grátis primeiro**, ferramenta fora (embedding, áudio, imagem), 8b+ na frente de 1.7b, família conhecida, empate por nome |
| o conselho era trocar à mão e rezar | `conferir-ia.py --corrigir`: escolhe, **testa com 8 tokens de verdade** e só então grava |
| gravaria por cima sem cópia | **backup** do `.env` antes (`env.antes-AAAAMMDD-HHMMSS`) |
| nenhum candidato responde → ??? | nada é gravado e a frase diz o que fazer |

A decisão que mais importa: **escolher não é provar**. A lista do provedor diz o
que existe, não o que responde — e um nome recém-morto pode continuar na lista
por um tempo. Por isso o primeiro candidato que responde 200 é o que entra; os
outros dois ficam de reserva.

O `chave-pela-api.bat` passou a terminar com esse comando: criar a chave e
acertar o modelo viraram a mesma ação.

### 0.91.29 — o caminho em que não há página para carregar

O dono perguntou o que qualquer pessoa perguntaria: “esse Chrome é muito lento,
não tem outro jeito?”. Tem. O problema nunca foi o Chrome — foi **precisar de
uma página** para criar uma chave.

O OpenRouter tem a **chave de gestão** (management / provisioning): uma chave
que não conversa com modelo, só cria outras, pelo `POST /api/v1/keys`. Com ela,
criar a chave do JARVIS é um pedido HTTPS e uma resposta — sem janela, sem
carregamento, sem login, sem espera.

| peça | o que faz |
|---|---|
| `server/openrouter_api.py` | `criar_chave`, `listar_chaves`, `chave_de_gestao_vale`; erros do site traduzidos (401/403/429/5xx) com o próximo passo |
| `chave-no-navegador.py --api` | cria a chave pelo `POST` e grava no `.env` (exige `--autorizar`) |
| `chave-no-navegador.py --gestao` | lê a chave de gestão da área de transferência, **confere** e guarda em `JARVIS_OPENROUTER_GESTAO` |
| `chave-pela-api.bat` | um duplo clique: na primeira vez ensina onde criar a chave de gestão; depois, cria a chave em um segundo |
| `chrome-cdp.bat` | **não abre outro Chrome** se a janela do JARVIS já estiver de pé, e abre com as opções que tiram sincronização, extensões e pedidos de segundo plano |

Duas decisões que custaram cuidado:

1. **a chave de gestão é conferida antes de ser gravada.** Ela tem o mesmo
   formato de uma chave comum; guardar a errada só daria erro na vez seguinte.
   Ler a lista de chaves é o teste mais barato que existe — e só a de gestão
   pode fazer isso;
2. **o `POST` não manda `limit` nem `expires_at`.** “Sem limite e sem tempo de
   expiração” é o que se pede **não** mandando nada; mandar `null` seria
   adivinhar o que o site faz com nulo.

O teste não precisa de rede: um OpenRouter falso devolve a chave, o 401, o 403,
o 429, o servidor fora e a resposta sem `key` — e cada um tem de virar a frase
certa, sem gravar nada quando não deu.

### 0.91.28 — lentidão não é recusa; e a primeira vez pede um login

O print de 16/11 11:57 mostrou o caminho novo funcionando até certo ponto: o
`chrome-cdp.bat` abriu o Chrome do JARVIS, achou a porta 9222 — e a aba ficou
num **cartão branco**, com o endereço `openrouter.ai/sign-in?redirect_url=…`.
Duas coisas ao mesmo tempo: a página **demorando** para carregar e a janela
nova **sem conta**.

A 0.91.27 dava 25 s para a página e tratava “Sign In” como fim de linha
(“entre e rode de novo”). As duas coisas estavam erradas:

| antes | agora |
|---|---|
| 25 s e desiste | até **90 s** carregando, com o tempo aparecendo a cada 10 s |
| “Sign In” = pare e recomece | **espera o dono entrar** na janela (até 5 min) e **segue sozinho** quando a página das chaves aparece |
| conexão que cai no meio = erro | reconecta na mesma aba (5 falhas seguidas) e continua |
| aba vazia = “não deu” | diz que a página **não terminou de carregar**, sugere F5 e lembra que a janela já está logada |

O `--espera-carregar` e o `--espera-login` existem para isso, e o teste os usa
para não dormir de verdade.

### 0.91.27 — o fim da loteria: a página responde pelo protocolo do Chrome

O log de 16/11 fechou a conta do caminho antigo. Duas medidas, na mesma tarde:

- o diagnóstico da **0.91.26** ligou o sinal de leitor de tela **antes** da
  primeira leitura, pediu a árvore (`WM_GETOBJECT`, OBJID −4) **três vezes** e
  nas três rodadas “DEPOIS do pedido de árvore” leu **3/3/3/3/2**;
- o `pegar-chave.bat` leu **quatro nomes** — “Keys | Settings | OpenRouter”
  duas vezes e “Restaurar páginas?” duas vezes — e chamou isso de “a página foi
  lida inteira”.

Ou seja: doze versões tentando **ler a tela** de uma janela que o Chrome
publica e despublica quando quer, e um balão do Chrome (“Restaurar páginas?”,
que apareceu porque o `taskkill /F` mata o navegador sem ele salvar a sessão)
entrando na leitura como se fosse o site.

A 0.91.27 para de ler a tela. O Chrome tem uma porta de controle própria, a
mesma que o F12 usa — o **DevTools Protocol**. Por ela, o programa não olha
pixels nem árvore de acessibilidade: ele **pergunta à página** quais são os
botões e recebe a resposta em texto. É determinístico: a mesma página, a mesma
pergunta, a mesma resposta.

| peça | o que faz |
|---|---|
| `server/chrome_cdp.py` | WebSocket mínimo (aperto de mão, quadros mascarados, ping/pong) e `Sessao.chamar/javascript`. Sem biblioteca externa: o JARVIS é instalado por zip, sem internet |
| `chave-no-navegador.py --cdp` | o fluxo inteiro pela página: “New key” → nome → expiração → limite → “Create” → lê a chave → grava no `.env` |
| `_CDP_AJUDA` | a única função injetada na página (`pronta`, `texto`, `clicar`, `select`, `opcoes`, `digitar`, `chave`). Ela não sabe de OpenRouter: recebe uma ordem e devolve o que a página respondeu |
| `chrome-cdp.bat` | abre um Chrome **próprio** do JARVIS (perfil em `perfil-cdp`), com a porta 9222, e já chama o `--cdp`. O Chrome do dono não é fechado |
| `_leitura_boa` | título repetido e o balão “Restaurar páginas?” passam a ser moldura: 4 títulos iguais não são a página |
| `--pegar` | se a porta 9222 está aberta, vai por ela; se não, segue o caminho antigo |

Duas verdades do Chrome que a 0.91.27 respeita:

1. **A porta não abre no Chrome que já estava rodando.** É preciso iniciar o
   Chrome com `--remote-debugging-port=9222`.
2. **Desde o Chrome 136 a porta é ignorada no perfil padrão.** O Chrome passou
   a exigir um `--user-data-dir` que não seja o de sempre — é proteção contra
   roubo de cookie por porta de depuração. Por isso o `chrome-cdp.bat` usa a
   pasta `perfil-cdp`, e por isso a **primeira** vez pede um login nessa janela:
   ela é separada da do dia a dia, e fica guardada para as próximas.

O que fica provado por teste, sem Chrome nenhum:

- o transporte (aperto de mão, quadro mascarado, resposta casada por `id`,
  erro do Chrome virando frase em português);
- o JavaScript injetado, rodando no `node` sobre uma página falsa que tem o
  OpenRouter **e** a moldura do print de 16/11. O clique em “New key” acha o
  botão mesmo com os títulos repetidos na frente, o painel abre, o nome entra,
  a lista de expiração oferece “No expiration”, e a chave só aparece depois do
  “Create”.

### 0.91.26 — a página publicada e despublicada em segundos

O log do dono (16/11) trouxe a prova que faltava, e ela é de duas metades:

    1a rodada:   msaa 85 elementos — diálogo: SIM
    2a rodada:   auto 3 — uia 3 — uia_raw 3 — uia_content 3 — msaa 2

**Mesma janela, mesmo processo, sem nada mudar na tela.** O Chrome liga a
árvore da página quando alguém a pede e a desliga quando para de pedir. Ligar o
sinal de leitor de tela **uma vez** (0.91.26) não segura a página: ela aparece,
o programa lê, e três passos depois está de volta a moldura.

| peça | o que muda |
|---|---|
| `_tomar_o_sinal` | o modo leitor de tela é ligado **antes da primeira leitura**, não na primeira falha; volta ao normal no `finally` |
| `_reler(..., curar=True)` | quando a leitura vem pobre, **toda** leitura do programa pede a árvore de novo (`WM_GETOBJECT`) e relê — é por aqui que passam o preenchimento do painel, o “Create”, a conferência e a cópia |
| `acordar_acessibilidade` | 3 pedidos com pausa (o Chrome leva 1–2 s para ligar o modo completo) e o `LPARAM` com sinal (`-4`), que no Windows de 64 bits era ignorado |
| `FONTES_DE_LEITURA` | a **MSAA** vai primeiro: foi a única que viu o painel aberto (85 elementos, contra 43–58 das vistas da UIAutomation) |
| `chrome-acessibilidade.bat` | espera o Chrome **fechar de verdade** (até 15 s) antes de abrir: reabrir cedo faz o Windows entregar a chamada ao processo antigo, e a opção de acessibilidade é ignorada |
| `--diagnostico` | insiste três rodadas com pedido de árvore e diz em qual delas a página apareceu; se não aparecer em nenhuma, diz o que ainda dá para tentar |

O teste do fluxo inteiro reproduz a sequência: a página existe, **some depois
de seis leituras** e o programa tem de pedir de novo e terminar com a chave no
`.env`. Contra o código da 0.91.26, ele falha — que é o que um teste de
regressão tem de fazer.

### 0.91.26 — o Chrome não estava publicando a página

O `diagnostico-chave.bat` da 0.91.26 respondeu a pergunta, e a resposta não era
nenhuma das que eu vinha tentando:

    auto        :   3 elementos — painel: não
    uia         :   3 elementos — painel: não
    uia_raw     :   3 elementos — painel: não
    uia_content :   3 elementos — painel: não
    msaa        :   2 elementos — painel: não

Com o painel **aberto na tela**. Não era a janela atrás (0.91.22), nem a vista
(0.91.23): o Chrome estava com a **acessibilidade desligada** e não publicava a
página para ninguém.

| peça | o que faz |
|---|---|
| `arvore_windows.ligar_leitor_de_tela` | liga `SPI_SETSCREENREADER` — o mesmo sinal que o NVDA dá ao abrir; é ele que faz o Chrome publicar a página |
| `arvore_windows.acordar_acessibilidade` | o sinal + um `WM_GETOBJECT` na janela e nas filhas (o pedido formal de árvore) |
| `arvore_windows.desligar_leitor_de_tela` | devolve a configuração como estava — o programa não toma o que não é dele |
| `_acordar_a_acessibilidade` | chamado quando a leitura vem pobre; **uma vez por janela**, com aviso em português |
| `--diagnostico` | mostra o estado do modo leitor de tela, mede **antes e depois** de ligar, e lista as **janelas filhas** do Chrome com a contagem de cada uma |
| `chrome-acessibilidade.bat` | último recurso: fecha o Chrome e abre com `--force-renderer-accessibility` |

O teste reproduz o print: um Chrome falso que devolve moldura em **todas** as
fontes até receber o sinal — e o caminho inteiro termina com a chave no `.env`.

O que continua não provado: se o sinal é suficiente no Chrome do dono. Se não
for, o diagnóstico agora diz isso — e a diferença entre “o Chrome não publica
nada” e “eu leio a janela errada” aparece nas linhas das filhas.

### 0.91.26 — o manual da página, e um jeito de medir sem gastar chave

Pedido do dono (16/11): *“eu vou ter que atualizar e testar de novo, você não
consegue testar isso; leia o manual da página de como configurar, onde é o
nome, onde deve clicar, passo a passo”*.

Duas entregas, e a segunda vale mais que a primeira:

| peça | o que é |
|---|---|
| `docs/CHAVE-OPENROUTER.md` | o manual da página, campo por campo, com o que o JARVIS faz em cada ponto |
| `diagnostico-chave.bat` + `--diagnostico` | mede o que **cada leitura** enxerga e escreve o relatório — **sem criar chave e sem clicar em nada** |

O manual foi escrito da documentação oficial (`Creating an API key`,
`Authentication`) e dos prints: a ordem é **Name → Expiration → Credit limit →
(Reset limit every) → Create**, as opções de expiração vão de `1 day` a
`No expiration`, o `Reset limit every` fica em `N/A` com “No limit”, e a chave
aparece **uma vez só**, com o botão `Copy`.

O `--diagnostico` é a resposta ao “você não consegue testar”: ele imprime uma
linha por leitura (`auto`, `uia`, `uia_raw`, `uia_content`, `msaa`) com quantos
elementos cada uma trouxe e **quais campos do painel cada uma vê**, e grava
tudo em `chave-leitura.txt`. Com o painel aberto na tela — que é a situação dos
prints —, o arquivo responde a pergunta que sobrou: **qual vista enxerga o
painel?**

O `chave-leitura.txt` ganhou a linha `painel: SIM — nome, expiração, limite,
criar` (ou `não — nenhum campo do painel nesta leitura`). É o que separa
“a página não tem o painel” de “esta leitura não vê o painel”.

O que **não** se sabe continua sendo o de sempre: se a vista crua resolve no
Chrome do dono. Mas agora dá para descobrir isso sem criar chave nenhuma — um
duplo clique e um arquivo.

### 0.91.23 — o problema não era a janela: era a vista

Print de 16/11, 07:52. O painel **Create API key** aberto, e outra vez

    2. NÃO DEI: … (3 elementos com nome, fonte uia; os primeiros:
    Chrome Legacy Window, Keys | Settings | OpenRouter, Notifications)

A 0.91.22 tinha uma teoria: a janela estava atrás do console e por isso a
leitura caía. Nesse print, a 0.91.22 **fez** o que prometia — trouxe a janela
para a frente, duas vezes — e a leitura continuou pobre. A teoria estava
errada, e a mensagem estava certa em dizer que o defeito era **ver**, não
clicar.

A causa é a **vista** de acessibilidade. A UIAutomation tem três: controle
(o que um teclado alcança), conteúdo e **crua**. Com um modal aberto, o site
esconde a página da tecnologia assistiva — e a vista de controle, que era a
única usada, passa a devolver a moldura. A vista crua continua vendo tudo,
inclusive o painel, porque ela não respeita o que o site marcou como
escondido.

| peça | o que muda |
|---|---|
| `arvore_windows.UIA_VIEWS` | as três vistas (índices 14, 15, 16); `ler_janela` aceita `uia`, `uia_content`, `uia_raw` |
| `_ler_pela_fonte` | a vista crua ganha orçamento maior (profundidade 18, 6.000 nós): o painel é o **último** nó do documento, e com o teto normal seria cortado |
| `_reler` | quando a automática vem pobre, uma fonte extra por chamada, girando entre as quatro; achada a que mostra a página, ela passa a ser a primeira (`_FONTE_PREFERIDA`) |
| `_leitura_boa` (novo) | contagem sozinha não decide: o painel tem 6 nomes e a página recém-criada também; moldura é o que tem “Chrome Legacy Window” no nome |
| `chave-leitura.txt` | mede as cinco leituras (auto, uia, uia_raw, uia_content, msaa), para a próxima falha dizer qual vista vê |

Duas correções menores que vieram do mesmo print:

- **a espera da área de transferência não fica calada**: a cada 20 s uma linha
  diz que ele continua olhando (o dono já apertou Ctrl+C numa espera muda de
  120 s);
- **lista de crédito sem “sem limite”**: ele escolhe o maior valor da lista e
  diz que escolheu, em vez de parar sem criar chave nenhuma.

O que **não** se sabe: se a vista crua é o que resolve no Chrome do dono. O
teste prova o comportamento (com a vista de controle na moldura e a crua na
página, o caminho inteiro termina com a chave no `.env`), não a causa. Se
falhar de novo, o `chave-leitura.txt` agora traz a contagem das cinco leituras
— e a linha com mais nomes é a resposta.

### 0.91.22 — o painel estava na tela e a leitura era da moldura

Print de 15/11, 20:32. Três coisas ao mesmo tempo: o painel **Create API key**
aberto e vazio, o console com o log, e o veredito:

    2. NÃO DEI: a leitura não trouxe o que eu procurava (3 elementos com nome,
    fonte uia; os primeiros: Chrome Legacy Window, Keys | Settings | OpenRouter,
    Notifications).

O clique tinha funcionado. O que falhou foi **ver**: a janela do Chrome estava
atrás do console (o dono foi ler o log), e a leitura passou a trazer só a
moldura. O script leu 3 elementos, chamou de “o painel não abriu” e ainda
escreveu “a página foi lida inteira” — que era falso.

**Leitura pobre não é resposta.** É a mesma regra da 0.91.20, aplicada onde ela
ainda faltava:

| onde | o que passou a acontecer |
|---|---|
| `_acordar_leitura` (novo) | leitura com menos de 8 nomes → traz a janela para a frente, confirma o foco e relê |
| `_esperar_dialogo` | leitura pobre acorda a janela e relê em vez de contar como tentativa; olha a janela vizinha nesse caso também |
| `_esperar_pagina_pronta` | página que “não aparece” pode ser janela atrás — acorda antes de concluir lentidão |
| degrau 2 do `_criar_e_copiar` | a queda depois do clique acorda a janela antes de decidir não repetir |
| desistência | só diz “o clique não abriu o painel” se a leitura era **rica**; se era pobre, diz “não consegui ver a página” e o que fazer |
| `chave-leitura.txt` | linha nova `estado:` com minimizada / com foco / **SEM o foco (o foco está em …)** |

Paciência também subiu: 20 s por degrau de clique (era 12) e o aviso de leitura
caída aparece uma vez, em português.

O que **não** se sabe: se a janela atrás é mesmo a causa. O teste prova o
comportamento — janela que para de publicar é acordada e o painel é lido —, não
a causa no Chrome do dono. Se voltar a falhar, a linha `estado:` no
`chave-leitura.txt` responde isso na primeira tentativa.

### 0.91.21 — a regra dos testes, e um buraco que ela encontrou

Pedido do dono: *“toda vez q corrigir um bug crie um teste de regressao”*.

Antes de escrever a regra, veio a prova de que ela é necessária: o primeiro
teste de ponta a ponta **reprovou o código da 0.91.20**. Com a página lenta, o
`--auto` desistia da criação automática antes de esperar — o
`_levar_ate_as_chaves` devolve a última leitura que fez, e ela podia ser de uma
página em construção. O `_criar_e_copiar`, que espera e relê, era chamado só
quando a página já parecia pronta.

Duas coisas entraram:

| peça | regra |
|---|---|
| espera antes de desistir | sem o botão na leitura, o `--auto` espera a página sossegar e relê fundo **antes** de cair no plano B |
| `docs/TESTES.md` | a regra do projeto, com a tabela versão → teste |
| `test_regras_do_projeto.py` | a regra cobrada por máquina: toda versão com `NOVO-*.md` (a partir da 0.91.13) tem teste listado, e todo teste citado existe |

O teste de ponta a ponta (`test_chave_ponta_a_ponta.py`) roda o `main()` de
verdade contra um Chrome de mentira que **muda de estado quando é clicado**. De
mentira: janelas, árvore, clique, área de transferência, relógio. De verdade:
`chave-no-navegador.py`, `chave_web.py`, `arvore.py` e a escrita do `.env`.
São 19 cenários, um por print do dono — da página lenta ao botão apagado.

Por que a regra precisa ser cobrada por máquina: entre a 0.91.17 e a 0.91.20 o
**mesmo sintoma** (“não criou a chave”) voltou quatro vezes por causas
diferentes. Cada correção desfez um pedaço da anterior sem que ninguém
percebesse — porque o teste da anterior não existia.

### 0.91.20 — o botão estava na tela e a leitura não o trouxe

Print do dono: a página inteira, “New key” visível no canto direito, e a saída

    1. NÃO DEI: o botão de criar não está na árvore desta janela.

O script desistia na **primeira** tentativa, com a leitura que tinha em mãos —
a mesma que acabara de dizer “a página ainda está carregando”. Ou seja: ele
sabia que a leitura era de uma página em construção, e usou essa leitura como
veredito.

O que entrou:

| peça | regra |
|---|---|
| `_achar_elemento` | procura **relendo** por 18 s, com leitura funda, antes de dizer que não existe |
| outras janelas | a cada duas tentativas ele olha as outras janelas do navegador — a página pode ter aberto na vizinha |
| `_esperar_pagina_pronta` | passou a reler **fundo** (era rasa) e, ao cansar, diz quantos elementos vieram |
| desistir com prova | o erro diz quantos elementos a leitura trouxe e os primeiros nomes, e grava `chave-leitura.txt` |
| diagnóstico neutro | “a leitura não trouxe o que eu procurava” — a frase serve para o botão e para o painel |

Duas decisões que valem registro:

- **a leitura que decide é a mesma que clica.** Ter uma leitura rasa para
  decidir “pronto” e uma funda para clicar é o que produzia “o botão não
  existe” com o botão na tela;
- **“não achei” precisa de número.** Sem a contagem e os primeiros nomes, a
  próxima execução falharia igual e ninguém saberia por quê.

### 0.91.19 — o clique acertou o botão, e o nome não foi digitado

Depois da 0.91.18 o painel **abriu** (o clique de mouse resolveu). E o campo
“Name” ficou vazio. O script procurava o campo pelo **nome** — e no painel do
OpenRouter “Name” e a caixa de texto são **dois nós**: o rótulo é texto (papel
41), a caixa é edição (papel 42, ação “escrever”). Ele achava o rótulo,
clicava nele e mandava as teclas para o nada — e seguia dizendo “escrevendo…”.

O que entrou:

| peça | regra |
|---|---|
| `e_campo_de_escrita` | quem recebe texto é quem **aceita escrever** (`escrever`/`digitar`), não o rótulo ao lado |
| `campo_do_nome` | quatro regras: nome do campo → acima da expiração → abaixo do rótulo “Name” → a caixa mais alta do painel |
| filtro por posição | o que está acima do título “Create API key” é a página (a busca “Search by name…”), não o painel |
| `_escrever_no_campo` | três degraus com **conferência**: clique + teclado → foco pela árvore → teclado com a janela na frente |
| `conferido` | relê o valor do campo (MSAA) mesmo no degrau do clique físico — antes ele dizia “digitei” sem saber |
| botão apagado | o “Create” desabilitado é a prova final: não se clica nele, e a mensagem diz **qual** campo faltou |
| reescrita | botão apagado + nome sem confirmação → reescreve o nome do zero, com `Ctrl+A` antes (senão vira “nome nome”) |
| `_botao_de_criar` | “Create” exato, não o título “Create API key” — o título também contém “create” e passava na frente quando o botão estava apagado |

Duas decisões que valem registro:

- **`conferido=None` não é falha.** Campo que não publica valor não prova nada;
  tentar digitar de novo escreveria o nome duas vezes. Quem decide é o botão;
- **botão apagado não se clica.** Clicar num botão desabilitado não gera erro,
  não cria nada e deixa o dono olhando uma tela parada — foi o que aconteceu
  duas vezes.

### 0.91.18 — a ação do elemento devolve sucesso e não faz nada

Depois da 0.91.17 a página passou a ser lida inteira — 43 elementos, o botão
“New key” nela — e **o painel continuou não abrindo**. Duas esperas de 35 s
depois de dois cliques que “deram certo”. O print mostrava a saída exata:

    1. clicando em “New key”…
       ação padrão do elemento

`accDoDefaultAction` devolve `S_OK`. No Chrome, para este botão, ela não faz
nada. O `executar_ref` tentava a ação **antes** do clique físico, e o clique
físico só vinha primeiro com `--mouse` — que o `.bat` não passa. Ou seja: o
`pegar-chave.bat` nunca clicava de verdade.

E havia prova do contrário na própria história: na 0.91.15 o clique saiu como
**“clique físico em 68,317”** e o painel abriu (o print do dono mostrava o
painel na tela; quem falhou ali foi a leitura). Ação do elemento: nada. Clique
de verdade: painel aberto.

O que entrou:

| peça | regra |
|---|---|
| clique físico primeiro | `primeiro_mouse` passou a ser “o mouse está autorizado” (o padrão), não “o dono passou `--mouse`” |
| `_garantir_na_frente` | traz a janela e **confirma** pelo `GetForegroundWindow` — `SetForegroundWindow` pode dizer ok sem trocar nada |
| escada de 3 degraus | clique → clique de novo (o primeiro pode só ativar a janela) → ação do elemento |
| esperas curtas | 12 s, 12 s, 10 s — em vez de 70 s parado depois de um clique que não fez nada |
| relatório com os cliques | `chave-leitura.txt` passa a listar o que cada degrau fez |
| Ctrl+C | sai com “Interrompido com Ctrl+C. Nada foi gravado.”, sem traceback |
| `--pegar` honesto | chave igual à que já está no `.env` deixa de ser anunciada como nova |

Duas decisões que valem registro:

- **clique recusado para a escada.** Se o Windows *recusa* o clique (janela
  coberta, ponto fora), repetir do mesmo jeito não muda a resposta: para ali e
  diz o motivo — a regra da 0.91.10 continua;
- **repetir só com leitura boa.** Um degrau novo só acontece se a página ainda
  se parece com a que tinha o botão (mesma ordem de grandeza de elementos). Sem
  isso, um segundo clique poderia abrir um painel em cima de outro.


### 0.91.17 — a página ainda carregava, e a leitura às vezes volta só a moldura

Duas telas, dois defeitos diferentes — e a leitura era a mesma nos dois:

| tela | o que a leitura trouxe | o que aconteceu |
|---|---|---|
| print 1 | 43 elementos, a página inteira | o clique em “New key” caiu enquanto a página ainda montava; o painel não abriu |
| print 2 | **3 elementos**: “Chrome Legacy Window”, o título da aba, “Notifications” | o painel estava aberto na tela e o script disse que não |

O segundo é o mais instrutivo: **3 nomes é a moldura do Chrome, não a página.**
O Chrome moderno publica o conteúdo pela UIAutomation; a MSAA devolve só a
casca da janela. Quando a escolha automática de fonte caía nessa casca, a
página inteira sumia da leitura — e o script concluía “o painel não apareceu”
com toda a confiança do mundo.

O que entrou:

| peça | regra |
|---|---|
| `LEITURA_POBRE = 8` | abaixo de 8 nomes a leitura não chegou na página |
| `_reler` | leitura pobre é repetida pedindo `uia` e `msaa` na mão; fica a que mostrou mais |
| `_esperar_dialogo` | 35 s (eram 12), com aviso de progresso a cada tentativa |
| `_esperar_pagina_pronta` | antes de clicar: o botão existe **e** duas leituras seguidas trazem os mesmos elementos |
| segunda tentativa | se a página está legível e o painel **não** está, repete o clique uma vez |
| `_gravar_relatorio` | ao falhar, grava `chave-leitura.txt` com as três leituras |
| conferência do passo 3 | leitura que despenca (43 → 3) não vira veredito: quem decide é a cópia |

Três decisões que valem registro:

- **repetir o clique só com prova.** A segunda tentativa exige leitura boa (≥ 8
  nomes) e ausência do painel. Com leitura pobre não se sabe o que está na
  tela — repetir poderia abrir um segundo painel em cima do primeiro;
- **espera com aviso.** Trinta e cinco segundos calados parecem travamento (o
  dono chegou a interromper com Ctrl+C: o `KeyboardInterrupt` aparece no print);
- **cansar é diferente de falhar.** O relatório em arquivo existe porque a tela
  mostra só o veredito; o arquivo mostra o que cada fonte leu.

### 0.91.16 — o diálogo estava na tela e a leitura não o via

O dono rodou a 0.91.15 no PC e mandou o print: **Create API key aberto na
tela**, e a saída dizendo

    NÃO DEI: o diálogo de criação não apareceu na leitura.

O script estava certo sobre o que queria; errado sobre o que lê. Quatro
defeitos, todos medidos nesse mesmo print:

| defeito | o que acontecia | correção |
|---|---|---|
| leitura rasa | `ler_janela(handle, 8, 1500)` — o painel mora no fim do documento, depois do nível 8 | a espera e o preenchimento releem fundo (`PROFUNDA = 14`, `TETO_FUNDO = 3000`) |
| reler pelo **nome** | cada passo escolhia “a janela do chrome”; com duas abertas, podia ler a errada | `_reler(janela)` relê **pelo handle** — o nome é palpite, o handle é identidade |
| uma janela só | se o clique caía na janela A e o painel abria na B, ninguém olhava a B | `_esperar_dialogo` confere as até 3 janelas do navegador |
| falso positivo | “Create Key” estava na lista de títulos do diálogo — e é o **botão**, que existe o tempo todo | título agora é só “Create API key”; o botão ficou de fora |

E duas coisas a mais, porque a mensagem de erro era o problema:

- **o diagnóstico diz o que a leitura viu** — quantos elementos com nome e os
  primeiros nomes, em vez de “não apareceu”. Com o diálogo na tela, a frase
  passa a ser investigável em vez de misteriosa;
- **o teclado é o último degrau do nome**: o diálogo nasce com o cursor dentro
  do “Name”. Se a leitura não der o campo, digitar só acontece com a janela na
  frente e o teclado nela — nunca às cegas.

O que **não** mudou: as escolhas continuam “Never” (ou o maior prazo) e “No
limit”; sem diálogo o passo para; sem chave nada é gravado; o cursor volta
para onde estava.


### 0.91.15 — o diálogo de criação tem três campos (e um botão apagado)

Tela do dono, medida: **Create API key** pede

    Name *          caixa de texto
    Expiration *    “Select expiration” — lista
    Credit limit *  “Choose a credit limit” — lista

com o botão **Create** no rodapé. Preencher só o nome e clicar em Create não
cria nada: o botão está apagado. No Windows isso não gera erro — o clique
“acontece” e nada muda. Era esse o travamento, e o relatório dizia que tinha
dado certo.

O que entrou:

| peça | regra |
|---|---|
| `e_dialogo_de_criacao` | reconhece “Create API key” aberto |
| `melhor_expiracao` | escolhe o **maior prazo**; “Never/Nunca” ganha de tudo |
| `melhor_limite` | escolhe “No limit/Sem limite”; se só há números, não escolhe |
| `nomes_novos` | as opções de uma lista são os nós **que apareceram** entre as duas leituras |
| `_preencher_dialogo` | nome → expiração → limite, cada um dizendo o que escolheu |
| conferência do diálogo | depois do Create, relê: se o diálogo continua aberto, **não criou** |

Três decisões que valem registro:

- **o maior prazo, não o mais curto.** A chave que expira em 90 dias derruba o
  JARVIS três meses depois, e ninguém liga uma coisa à outra;
- **“No limit”** para o crédito: escolher um teto faz a chave parar sozinha no
  meio do mês;
- **sem o diálogo, não segue.** Antes, se o diálogo não abria, o passo seguinte
  achava o “New key” da página e clicava de novo — e o relatório dizia “criei”.

Quando um campo não é preenchido, o script diz qual ficou faltando e manda
completar no navegador e rodar `--pegar`; nada é gravado sem chave.


### 0.91.14 — “ele tem que saber a página e a parte em que ele tá”

Medido nas telas do dono, e o defeito era grave: abrir `openrouter.ai/keys` sem
sessão cai em **“Sign In | OpenRouter”**. Como a marca de “página de chaves”
incluía a palavra `openrouter`, o JARVIS achou que já estava no lugar certo,
parou e pediu um botão “Create Key” que não existia naquela tela.

Três páginas, na mesma janela, na ordem em que aparecem:

| onde estou | como se reconhece | o que fazer |
|---|---|---|
| login | “Sign In”, “log in”, “entrar” no título/texto | clicar no botão **Google** |
| escolha de conta | `accounts.google.com`, “escolha uma conta”, “prosseguir para” | clicar na conta do dono |
| página de chaves | “API keys”, “New key”, “Create key” | criar, copiar, gravar |

Regras novas em `chave_web`: `onde_estou`, `contas_visiveis`, `casar_conta`,
`texto_do_estado`. `MARCAS_DA_PAGINA` perdeu `openrouter` — a palavra que
causou o falso positivo — e ganhou `new key`, que é o botão de verdade.

Detalhes que evitam estrago:

- **conta ambígua não é escolhida no chute**: duas contas e nenhuma dita →
  pergunta (no console) ou para e pede `--conta`. Entrar na conta de outra
  pessoa criaria a chave no lugar errado;
- a conta escolhida fica no `.env` como `JARVIS_CONTA_GOOGLE`;
- depois de clicar, três segundos de pausa antes de clicar de novo — no Google,
  dois cliques no mesmo botão abrem duas janelas de login;
- “o que dá para apertar” vem antes de “o que só está escrito”: o parágrafo
  “Create and manage your API keys.” não pode ganhar do botão “Create”.


### 0.91.13 — a chave nova vale na hora (sem fechar o JARVIS)

O servidor lê o `.env` **uma vez**, no start. Toda chave gravada por fora da
tela — pelo `chave-no-navegador.py`, pelo `.bat`, editando o arquivo — ficava
certa no arquivo e velha na memória: a tela continuava mostrando a anterior até
alguém fechar e abrir. É o mesmo defeito de “tela velha” de versões atrás,
aparecendo por outra porta.

Duas peças:

| peça | o que faz |
|---|---|
| `POST /api/ai/recarregar` | só da própria máquina: recoloca o `.env` no ambiente e manda o cérebro em memória reler. Não reinicia processo. |
| `_avisar_jarvis_aberto()` no script | tenta essa rota após gravar (1,5 s, portas 8000/8001). API desligada não é erro. |

O script passa a dizer qual dos dois casos aconteceu: “o JARVIS que já está
aberto passou a usar esta chave agora” ou “ele vai ler esta chave quando abrir”.


### 0.91.12 — o JARVIS copia sozinho (e espera quando não consegue clicar)

O dono corrigiu o desenho: “ele deve abrir os sites onde estão as chaves para
ele poder copiar e colar na própria pasta”. Abrir e esperar o dono fazer o
resto era meio caminho.

Entrou o `--auto --autorizar`, que é o que o `pegar-chave.bat` chama:

| passo | como |
|---|---|
| 1. abrir | `guia_do_provedor` → o site do provedor que está no `.env` (ou `--provedor`) |
| 2. achar a janela certa | entre várias janelas do Chrome, a da página de chaves; a em foco primeiro |
| 3. criar | Create Key → nome → Create, com o mouse nos botões medidos |
| 4. copiar | Ctrl+A/Ctrl+C no texto da página (não depende de botão) e, se falhar, o botão “Copy” |
| 5. gravar | só a chave, sem questionário (0.91.11) |

Três decisões que sustentam o resto:

- **a foto da área de transferência é tirada antes do primeiro clique.** Sem
  isso, o texto que o próprio “Create” põe na área seria confundido com “o que
  já estava lá” e a chave nova seria recusada por ser igual a si mesma — este
  defeito existiu por uma hora e o dublê pegou;
- **sem botão na árvore, o comando não morre**: ele explica os quatro cliques,
  deixa a página aberta e espera a chave aparecer (90 a 120 segundos), depois
  grava;
- **`Ctrl+C` só é enviado se o teclado estiver na janela do navegador**
  (`arvore_windows.teclado_na_janela`).


### 0.91.11 — o duplo clique (nenhum comando para decorar)

Resposta ao “não entendi, só atualizei”: o caminho existia, mas exigia lembrar
um comando de duas linhas e uma opção. Agora é um arquivo na pasta:
`pegar-chave.bat`.

Ele faz, na ordem: abre `openrouter.ai/keys`; mostra no console os quatro
cliques do site (Create Key → nome → Create → COPIAR); espera; lê a área de
transferência; grava. Se a leitura falhar, oferece tentar de novo sem fechar a
janela — o caso comum de copiar a chave depois de já ter apertado Enter.

Duas correções que vieram junto:

| antes | depois |
|---|---|
| gravar chamava o questionário inteiro (provedor, base, modelo) | com provedor já gravado, troca só a chave e diz o que manteve |
| `--pegar` lendo área vazia só dizia “não deu” | diz para copiar no site e rodar de novo |

O `.bat` é ASCII puro com CRLF, como os outros: o console antigo não desenha
acento e o Bloco de Notas não entende LF.


### 0.91.10 — o mouse no botão (medido antes de clicar, e com freio)

A pergunta do dono — “por que não clica no botão de copiar com o mouse?” — tinha
resposta técnica: até a 0.91.9 o executor só sabia pedir a **ação padrão do
elemento**. Quando a página não declara essa ação, ou quando a leitura veio da
UIAutomation (e a janela não publica MSAA), não havia o que fazer.

O que entrou:

| peça | regra |
|---|---|
| `arvore.dentro_da_janela` | o ponto do clique tem de cair dentro do retângulo da janela — conta pura, testada |
| `arvore_windows.clicar_fisico` | traz a janela para a frente, confere a posição, clica e **devolve o cursor** ao dono |
| `executar_ref(..., mouse=True)` | o clique por coordenada é o último degrau; sem `mouse`, continua só a árvore |
| `chave_web.PADROES_CONFIRMAR` | o botão do diálogo é “Create”, não “Create Key” |
| `chave_web.diagnostico` | diz se o botão tem **posição medida** (“o mouse acerta”) ou só nome |

O `--criar --autorizar` usa o mouse por padrão (foi o pedido); `--sem-mouse`
volta ao comportamento antigo. O `--ver` nunca clica.

Também consertou um erro silencioso: o retorno do clique era descartado, e um
passo que falhava fazia o script culpar o seguinte. Agora o primeiro que não dá
para ali, com o motivo do Windows.


### 0.91.9 — a chave pelo navegador (medir antes de clicar)

Pedido do dono: entrar no site, gerar a chave e salvar sozinho. Duas coisas
precisam ser ditas com clareza:

1. **A chave existente não é legível.** O OpenRouter mostra o valor uma vez, na
   criação, e depois só o prefixo mascarado. Não há o que coletar da página.
2. **Criar uma nova é automatizável em princípio** — clicar, nomear, criar,
   copiar, ler a área de transferência — mas depende de o Chrome publicar esses
   botões na árvore de acessibilidade, e isso **não foi medido**.

Por isso o script novo (`chave-no-navegador.py`) chega em três degraus:

| comando | o que faz | risco |
|---|---|---|
| `--pegar` | lê a área de transferência e grava | nenhum — só lê o que você copiou |
| `--ver` | lê a janela e diz quais botões existem | nenhum — não clica |
| `--criar --autorizar` | clica e cria uma chave nova na conta | cria credencial de verdade |

A regra de achar (normalizar, preferir nome curto, ignorar página errada) mora
em `server/chave_web.py` e é testada sem Windows; o driver fica no script.

O `--pegar` é a peça que resolve o problema real das últimas três versões: a
chave **não passa pelo console**, então não há Ctrl+V para virar `\x16` nem
seleção de mouse para cortar caractere.


## Etapa 3 fechada — do zero ao texto conferido (0.90.0)

Na máquina do usuário, com o Bloco de Notas **fechado**, um comando:

```
.venv\Scripts\python arvore_sonda.py --programa "bloco de notas" --escrever "oi, mundo" --executar
```

```
Abri o Bloco de notas. Feito: digitar 'oi, mundo' em texto em 22,465 (970x69) (conferi: o texto está no campo)

janela:  notepad.exe — Sem título - Bloco de notas
alvo:    @95bc8c3d:e11  texto “”
onde:    22,465 (970x69)
fonte:   msaa   leitura: 95bc8c3d
como:    valor do campo (put_accValue, sem teclado)
abri:    C:\Windows\system32\notepad.exe
conferi: o texto está no campo.
```

A cadeia inteira, medida: **achar o executável → abrir → achar a janela nova →
esperar o campo → escrever → ler de volta e conferir.**

### O que ficou provado, e por qual caminho

| passo | como | confere? |
|---|---|---|
| achar o programa | PATH → System32 → App Paths | caminho impresso |
| abrir | `Popen(caminho)`; sem caminho, ShellExecute | janela do `pid` novo |
| escolher a janela | processo vence título; minimizada por último | sim |
| escrever | `put_accValue` (o 4º degrau) | texto de volta |
| chegar antes | `SetForegroundWindow` | sem mouse |

O caminho vencedor foi o **quarto degrau** — `put_accValue`. Neste Bloco de
Notas o foco não vem (nem no elemento, nem no campo inteiro), então o teclado
nunca seria usado. Foi bom ter os quatro: quem dependesse só de teclado estaria
parado até hoje.

### O que ainda não está provado

- **programas que não publicam o valor do campo.** Se um programa não expõe
  `accValue`, o quarto degrau não existe. Aí resta o `--mouse` (5º degrau) ou
  nada. Cada programa é uma medição, não uma suposição.
- **teclado de verdade.** Neste PC ele nunca chegou a rodar, porque o foco não
  vem. Em outro programa pode ser o caminho natural.
- **escrever no meio de um texto existente.** Ou é acrescentar no fim
  (`--acrescentar`), ou recusa. Editar o meio é outra etapa.

### E o agente escolhe essa skill sozinho

“escreve oi no bloco de notas” empatava em 0,56 com uma skill de memória —
empate é sorteio. As skills passaram a declarar **palavras-chave** (campo
`keywords`), que contam como termo forte na busca do agente local:

| frase | skill escolhida | nota |
|---|---|---|
| escreve oi no bloco de notas | `mesa.ditar` | 1.00 |
| abre o paint e escreve oi | `mesa.ditar` | 0.78 |
| leia a janela do notepad | `mesa.arvore` | 0.67 |
| quais janelas estao abertas | `mesa.status` | 0.75 |

## Depois de abrir, reler — e não trocar a janela nova pela velha (0.89.6)

Com o caminho do executável certo (0.89.5), faltavam dois furos que só
aparecem no momento exato em que o programa nasce:

1. **A lista de janelas ficava velha.** Ela era lida **antes** de abrir o
   programa — quando ele não existia. Depois de abrir, o plano e o retrato do
   erro falavam de uma janela que não era a que acabou de nascer. Agora a lista
   é relida depois da abertura.

2. **A sondagem roubava a janela recém-aberta.** Com mais de uma janela do
   programa, uma leitura em cada decide qual serve. Mas se um Bloco de Notas
   **antigo** também tem campo, ele vencia — e o texto iria para o arquivo
   errado, que pode ser o documento de alguém. A sondagem agora só vale para
   janelas que já existiam: **se eu acabei de abrir, a janela é a que eu abri.**

O teste `test_a_janela_aberta_nao_e_trocada_por_uma_antiga_com_campo` fixa
essa regra: dois Blocos de Notas, um com `relatorio`, outro recém-aberto — o
texto vai para o recém-aberto.

## Nome de gente × nome de arquivo (0.89.5)

O erro seguinte foi:

```
não achei bloco de notas no PATH, em C:\Windows nem no App Paths
([WinError 2] ...: 'bloco de notas')
```

`'bloco de notas'` — com aspas e tudo: **o nome falado usado como nome de
arquivo**. Duas camadas, dois vocabulários:

| camada | recebe | exemplo |
|---|---|---|
| `pc.abrir_programa` (API) | nome de gente | `bloco de notas` |
| `abrir` injetado (sonda) | executável | `notepad.exe` |

A 0.89.4 passou cada um para o lado errado. Não era programa ausente: era
argumento trocado — e a mensagem acusava o PC.

Agora cada camada recebe o que entende, e `abrir_direto` **tolera** o nome
falado (resolve em vez de falhar, porque quem chama nem sempre sabe o que tem
em mãos).

### O diagnóstico passou a responder duas perguntas

```
.venv\Scripts\python arvore_sonda.py --programa "bloco de notas"
```

Se o programa não estiver aberto, ele diz **e** diz se está instalado:

```
  O Bloco de notas (notepad.exe) não está aberto.
  Instalado em: C:\Windows\System32\notepad.exe
```

ou

```
  E não achei notepad.exe no PATH, em %SystemRoot% nem no App Paths —
  o programa pode não estar instalado neste PC.
```

Uma rodada, as duas respostas. Sem precisar adivinhar qual metade falhou.

## “O Windows recusou abrir notepad.exe” — mentira minha (0.89.4)

Depois da 0.89.3 o terminal parou de ser confundido com o Bloco de Notas, e o
erro seguinte foi:

```
NÃO DEU: o Windows recusou abrir notepad.exe: [WinError 2] O sistema não pode
encontrar o arquivo especificado
```

Duas coisas erradas nessa frase:

1. **“o Windows recusou”** — ele não recusou nada. `FileNotFoundError` é
   subclasse de `OSError`, e o `except OSError` genérico veio antes: qualquer
   “não achei o arquivo” era reportado como recusa.
2. **“notepad.exe” sozinho não basta** — `subprocess.Popen(["notepad.exe"])`
   depende do PATH do processo. Neste Windows (10.0.14393) voltou WinError 2.

A correção é `caminho_do_programa`, que procura em três degraus:

| degrau | onde | por quê |
|---|---|---|
| 1 | `shutil.which` | respeita o PATH quando ele está certo |
| 2 | `%SystemRoot%\System32`, `SysWOW64`, raiz | onde o Windows guarda os próprios programas |
| 3 | registro `App Paths` | onde os instaladores registram o que não vai no PATH |

E se nada for achado, `abrir_sem_shell` cai para `os.startfile` — o mesmo
mecanismo do duplo clique (`ShellExecute`), que acha pelo App Paths. Nenhum
shell de verdade é usado: não existe linha digitada nesse caminho.

O plano também passou a mostrar **qual caminho** foi aberto:

```
  abri:    C:\Windows\System32\notepad.exe
```

## O terminal não é o programa (0.89.3)

O diagnóstico da 0.89.2 entregou o culpado na primeira linha:

```
Bloco de notas (notepad.exe) — 1 janela(s):
  C:\Windows\system32\cmd.exe - .venv\Scripts\python arvore_sonda.py
  --programa "bloco de notas"  —  12 elemento(s), sem campo
```

A “janela do Bloco de notas” era **o próprio terminal**. O título do `cmd` é a
linha de comando, e a linha de comando dizia `"bloco de notas"`. O casamento
por título achava o mensageiro e chamava de alvo.

Corrigido em três regras:

1. **processo vence título, sempre** — e o título só é usado quando o processo
   não veio;
2. **terminal nunca casa por título** (`cmd.exe`, `powershell.exe`,
   `conhost.exe`, `wt.exe`… o título deles é o comando);
3. **título só casa inteiro** — igual, começando ou terminando com o rótulo.
   “Como abrir o Bloco de notas” é um artigo, não o programa.

## A pergunta do mouse: três degraus, e o mouse é o último

“Por que ele não usa o mouse para ir na janela e clicar no Bloco de Notas?”

**Para chegar na janela, mouse não é necessário.** `trazer_para_frente` usa
`SetForegroundWindow` + `BringWindowToTop` — com o truque de
`AttachThreadInput` que o Alt+Tab usa por dentro. A janela vem para a frente
sem mover o ponteiro, e isso agora acontece sozinho antes de escrever.

**Para apertar algo, o mouse é o último degrau**, nesta ordem:

| grau | o que faz | precisa de mouse? | confere? |
|---|---|---|---|
| 1 | ação padrão do elemento (`accDoDefaultAction`) | não | não |
| 2 | foco no elemento e teclado (`accSelect`) | não | sim, lê de volta |
| 3 | foco no campo inteiro e teclado | não | sim |
| 4 | `put_accValue` no valor do campo | não | sim |
| 5 | **clique físico no centro medido** (`--mouse`) | **sim** | sim |

O degrau 5 existe desde a 0.89.3, com o nome certo: `clicar_fisico`. Ele só
entra quando pedido (`--mouse`), porque:

- mover o ponteiro mexe na máquina de quem está usando;
- a tela deste PC dá **toque fantasma** — o ponteiro pode ser levado embora
  entre o `mover` e o `clicar`;
- clique errado numa tela que a pessoa está usando pode apagar trabalho.

E a coordenada nunca é inventada: é o **centro da caixa que a leitura mediu**
(`caixa[0] + caixa[2] // 2`). Sem caixa medida, ele não clica — diz que não tem
posição.

## A janela minimizada publica 12 elementos (0.89.2)

Depois da 0.89.1, o usuário viu:

```
NÃO DEU: a janela do Bloco de notas está aberta, mas em 15s ela não publicou
nenhum lugar de escrever. ... 12 de 12 elemento(s) vieram com coordenada
```

Doze elementos, todos de moldura. Esse número tem nome: **janela minimizada**.
Na barra de tarefas o Windows só descreve a moldura — o campo não existe para a
leitura enquanto a janela está recolhida. Some-se a isso um Bloco de Notas
antigo, aberto desde as tentativas anteriores, e o JARVIS tinha duas janelas
do mesmo programa: uma recolhida, uma servindo, e nenhuma informação para
saber qual era qual.

Quatro correções:

1. **`pid` na lista de janelas.** Cada janela passa a dizer de que processo
   veio. Quando o JARVIS abre o programa, ele guarda o `pid` do processo que
   acabou de nascer e só aceita janela daquele `pid` — é a janela que ele
   abriu, não a antiga.
2. **`minimizada` na lista.** `IsIconic` é perguntado direto ao Windows. A
   escolha põe as abertas antes das recolhidas, em vez de pegar a primeira.
3. **Restaurar em vez de pedir clique.** Janela recolhida é restaurada com
   `ShowWindow(SW_RESTORE)` — sem mouse, sem coordenada, sem pedir nada a
   ninguém. Depois disso a leitura acha o campo.
4. **O erro mostra o retrato.** Em vez de “não achei lugar para escrever”, ele
   lista cada janela do programa: título, se está minimizada, quantos elementos
   e se tem campo.

E a sonda ganhou um diagnóstico direto:

```
.venv\Scripts\python arvore_sonda.py --programa "bloco de notas"
```

```
  Bloco de notas (notepad.exe) — 2 janela(s):
    Sem título - Bloco de notas  —  49 elemento(s), tem campo @f14b5235:e11
    velho - Bloco de notas  —  minimizada, 12 elemento(s), sem campo

  1 aceita(m) escrita. Uma delas é a que o JARVIS usa.
```

## A janela que não era a janela (0.89.1)

A primeira tentativa real de `--programa` morreu assim:

```
NÃO DEU: não achei lugar para escrever nesta janela. a janela publicou só
moldura (barra de título, rolagem, botões de janela)... 12 de 12 elemento(s)
vieram com coordenada
```

Não era o Bloco de Notas. Havia **duas janelas `notepad.exe`** vivas — uma que
publica o campo e outra que publica só moldura — e o código pegava a
**primeira da lista**. Depois, para agir, **escolhia de novo** pela regra de
peso, podendo cair na outra. Escolher duas vezes é escolher errado uma vez.

Três correções:

1. **Quem acha, decide.** `ditar` passa o `handle` da janela que achou; a ação
   não escolhe outra. Janela que sumiu no meio vira erro claro, não sorteio.
2. **Várias janelas, uma serve.** Com mais de uma candidata, uma leitura em
   cada uma descobre qual publica campo antes de esperar 15 s na errada. E
   `escrever_na_janela` sem `handle` também tenta as outras janelas do mesmo
   processo antes de desistir.
3. **Esperar o campo, não a janela.** A janela do programa aparece antes de o
   campo existir. Reler até o campo nascer (até 15 s) evita dizer “esta janela
   não aceita escrita” meio segundo antes de ela aceitar.

O erro final agora repete o que a janela respondeu, em vez de só dizer “não
deu”.

## Do zero: abrir, esperar, escrever e conferir (0.89.0)

Até aqui o JARVIS escrevia numa janela **que já estava aberta**. Quem abria o
Bloco de Notas era você — e pedir isso é pedir trabalho a quem pediu que ele
fizesse o trabalho.

A 0.89.0 junta as duas peças que já existiam:

1. `pc.abrir_programa` — lista fechada (bloco de notas, paint, calculadora,
   cmd, powershell…), sem caminho livre;
2. `mesa_agir.escrever_na_janela` — acha o campo, escreve, confere.

E acrescenta o que faltava: **esperar a janela aparecer**. Abrir um programa e
ler a tela no mesmo instante é ler o vazio.

```
.venv\Scripts\python arvore_sonda.py --programa "bloco de notas" --escrever "oi, mundo" --executar
```

```
  Abri o Bloco de notas. Feito: digitar 'oi, mundo' em texto em 476,472 (970x69) (conferi: o texto está no campo)

  janela:  notepad.exe — Sem título - Bloco de notas
  alvo:    @da9f5b32:e11  texto “”
  onde:    476,472 (970x69)
  fonte:   msaa   leitura: da9f5b32
  como:    valor do campo (put_accValue, sem teclado)
  conferi: o texto está no campo.
```

Se o programa já estiver aberto, ele usa a janela que existe e **não abre uma
segunda**. Se a janela não aparecer em 12 segundos, ele diz isso e para — não
fica esperando para sempre diante de uma tela parada.

### O que continua valendo

- **sem `--executar`, nada é aberto e nada é escrito** — abrir programa já é
  agir, e o plano diz o que faria;
- a lista de programas é fechada; o executável vem dela, nunca de um caminho
  digitado;
- **pela API**, `mesa.ditar` exige `JARVIS_HOST_PC=1` (quem chama é o modelo).
  Na sonda, quem autoriza é a linha que a pessoa digitou;
- nada de mouse, nada de foto da tela, e a leitura de volta sempre.

## Escreveu de verdade — pelo terceiro degrau (0.88.0)

Na máquina do usuário, a 0.87.1 escreveu:

```
  Feito: digitar 'oi, mundo' em texto em 378,542 (970x69) (conferi: o texto está no campo)
  como:    valor do campo (put_accValue, sem teclado)
  conferi: o texto está no campo.
```

O `oi, mundo` estava no Bloco de Notas. Mas o caminho vencedor foi o
**terceiro**: `put_accValue`. Nem `accSelect` no elemento, nem no campo inteiro,
deram foco neste Bloco de Notas — e o JARVIS não digitou às cegas: escreveu
direto no valor e **conferiu lendo de volta**.

Isso também explica por que a 0.86.0 falhava: não era o programa recusando
foco, era o índice trocado; mas mesmo com o índice certo o foco não vem neste
controle. Quem depende de teclado teria ficado sem escrever.

### O problema que aparece na segunda vez

`put_accValue` **substitui** o conteúdo. Na primeira vez o campo estava vazio.
Na segunda, ele já tem `oi, mundo` — e escrever por cima apagaria o que já
estava lá.

Antes, o JARVIS recusava: *"o campo já tem texto e eu não sobrescrevo o que não
escrevi"*. Recusar está certo, mas não resolve — a pessoa quer continuar
escrevendo.

Agora ele lê o que existe e escreve `o que existe + o novo`, e diz o que fez:

```
  Feito: digitar ' de novo' em texto em ... (conferi: o texto está no campo)
  como:    valor do campo, acrescentado ao que já havia
```

Isso só acontece com `--acrescentar`. Sem a opção, continua recusando — porque
**acrescentar por conta própria mudaria o significado do que está escrito**, e
isso é decisão de quem escreveu, não minha.

## O foco que nunca foi pedido (0.87.1)

Na primeira tentativa de verdade, a tela do usuário disse:

```
Não foi feito: digitar 'oi, mundo' em texto em 339,298 (970x69) — o elemento
recusou o foco (accSelect). Sem foco, digitar iria para outra janela — parei.
```

O Bloco de Notas não recusou nada. **O índice da vtable estava errado.**
`IAccessible` tem, depois dos métodos de `IDispatch`:

| índice | método |
|---|---|
| 20 | `get_accDefaultAction` |
| **21** | **`accSelect`** |
| 22 | `accLocation` |
| 23 | `accNavigate` |
| **25** | **`accDoDefaultAction`** |
| 27 | `put_accValue` |

A 0.86.0 usava **21** para `accDoDefaultAction` e **23** para `accSelect` — um
a mais, outro a menos. Ou seja: o "pedido de foco" chamava `accNavigate`, que
devolve `S_FALSE`, e o JARVIS contava isso como recusa do programa. Um erro de
diagnóstico apresentado como se fosse do Bloco de Notas.

### E a escrita agora tem três degraus

1. **foco no elemento exato** (`accSelect`) + teclado;
2. **foco no dono** — o campo inteiro, quando o texto é filho simples;
3. **`put_accValue`** — escreve no valor do campo, sem teclado e sem foco.

O teclado só é usado quando o Windows confirma que o foco está **dentro da
janela alvo** (`GetGUIThreadInfo` → `hwndFocus` → sobe pelos pais). Se não
está, ele não digita às cegas: dizer "digitei" e ter digitado noutro programa
seria pior do que não fazer nada.

E depois de digitar, ele **lê o campo de volta** e diz o que viu:

```
  Feito: digitar 'oi, mundo' em texto em 445,577 (970x140) (conferi: o texto está no campo)
```

`put_accValue` substitui o conteúdo, então só é usado quando o campo está
vazio — sobrescrever o que a pessoa escreveu para "dar certo" é destruir
trabalho.

## Escrever sem copiar ref nenhum (0.87.0)

A etapa 2 pediu um `ref`, e o usuário colou o marcador que eu tinha escrito:

```
--ref @SEU_REF_AQUI
```

A recusa funcionou (o ref não existia) — mas o erro era do comando: pedir para
copiar um código de uma saída para a linha seguinte é trabalho que não devia
existir. O JARVIS já sabe apontar onde se escreve.

Agora:

```
.venv\Scripts\python arvore_sonda.py --alvo "notepad.exe" --escrever "oi, mundo"
```

```
  Ação pronta (nada foi feito): digitar 'oi, mundo' em texto em 445,577 (970x140)

  janela:  notepad.exe — Sem título - Bloco de notas
  alvo:    @c7aa400c:e11  texto “”
  onde:    445,577 (970x140)

  repita o comando com --executar para fazer de verdade.
```

E com `--executar`, escreve. O `--ref` continua existindo para quem quer
apontar um elemento específico (clicar num botão, por exemplo) — mas para
escrever, ninguém precisa mais dele.

`mesa.agir` no chat ficou igual: `ref` em branco na ação digitar, e ele acha o
campo.

### O erro agora fala português

O erro do ref saía como `{"erro": "..."}` numa linha só. Quem lê no terminal
não merece JSON sem ter pedido:

```
  NÃO DEU: não achei lugar para escrever nesta janela. a janela publicou só
  moldura... Rode `--provados` para ver quais janelas aceitam escrita.
```

`--json` continua entregando o formato de máquina para quem é máquina.

## Etapa 2: agir por `ref` (0.86.0)

A leitura do Bloco de Notas entregou o alvo:

```
texto  @4ab283d9:e11  em 227,559 (970x140)  (escreve aqui)
Onde escrever: @4ab283d9:e11 em 227,559 (970x140)
```

Com um alvo que tem nome, posição e `ref`, o braço pode existir:

```
.venv\Scripts\python arvore_sonda.py --alvo "notepad.exe" --ref @4ab283d9:e11 --acao digitar --texto "oi"
```

```
  Ação pronta (nada foi feito): digitar 'oi' em texto em 227,559 (970x140)

  janela:  notepad.exe — Sem título - Bloco de notas
  alvo:    @4ab283d9:e11  texto “”
  onde:    227,559 (970x140)
  fonte:   msaa   leitura: 4ab283d9

  repita o comando com --executar para fazer de verdade.
```

Sem `--executar`, **nada é tocado**. Com ele:

```
  Feito: digitar 'oi' em texto em 227,559 (970x140)
  como:    foco + teclado
```

### A regra que manda em tudo: `ref` não sobrevive à leitura

`ref` não é o nome do elemento — é o número dele naquela leitura. A tela muda.
Por isso **todo `agir` relê a janela antes** e procura o ref na leitura nova:

```
o ref @antigo:e12 não existe nesta leitura — ele deve ser de uma leitura
anterior, e a tela já mudou. Refs válidos agora: @4ab283d9:e11, ...
```

Um `ref` velho nunca vira alvo por acaso. É a diferença entre um braço e um
chute.

### Sem mover o mouse

A ação vem do próprio elemento:

| ação | como |
|---|---|
| clicar | `accDoDefaultAction` — a ação que o programa declara |
| sem ação padrão | `accSelect(TAKEFOCUS)` — o mesmo que um clique faria |
| digitar | foco no elemento, depois teclado (Unicode) |
| recusa de foco | **para** e diz; digitar sem foco iria para outra janela |

Isso não é preferência estética: no seu PC a tela não responde a toque e não há
mouse USB. Clicar por coordenada seria o único caminho que não funciona ali.

### O que é recusado, e por quê

| pedido | resposta |
|---|---|
| `ref` de leitura anterior | recusa e lista os refs válidos agora |
| moldura (Fechar, Minimizar, rolagem) | recusa — não é trabalhar no programa |
| digitar em botão | recusa com a ação que o elemento aceita |
| digitar sem texto | recusa |
| agir sem `--executar` | mostra o plano e para |

### No chat

`mesa.agir` faz o mesmo pelo JARVIS, com `executar` explícito e confirmação.
A etapa 2 deixou de ser promessa: é a skill `mesa.agir`.

## Os 26 acionáveis eram moldura (0.85.0)

A leitura do Bloco de Notas, no PC do usuário:

```
notepad.exe — Sem título - Bloco de notas: 49 elemento(s), 26 acionável(is) — fonte: msaa.
  SERVE para agir: 49 elemento(s) de árvore, 26 acionável(is) e 26 com nome ou escrita.
```

26 acionáveis. E olhando a árvore, quais eram: **IME, Minimizar, Maximizar,
Fechar**, os botões das duas barras de rolagem e uma alça. Moldura inteira.

O campo onde se escreve aparecia assim:

```
texto  em 227,559 (970x140)
```

Sem `ref`. A MSAA não dá ação padrão a um campo de texto, e a minha tabela de
papéis acionáveis não incluía `texto`. Ou seja: **o JARVIS não tinha como
digitar no Bloco de Notas**, e a prontidão dizia “dá para agir”.

### Duas contas erradas, uma causa

1. **A prontidão contava botão de janela como ação.** 26 botões de moldura
   passavam no critério “existe acionável com nome”. Agora moldura é
   reconhecida — por papel (barra de título, rolagem, alça, status, indicador)
   e por nome (IME, Minimizar, Maximizar, Fechar, “uma linha acima”…) — e
   **contamina os filhos**: os botões dentro da barra de título são moldura
   mesmo que o papel deles seja “botão”.

2. **O lugar de escrever não era acionável.** Papel `texto` (42) e `documento`
   (15) com caixa na tela passam a receber a ação **digitar** — e portanto um
   `ref`. Só quando a janela deixa: `get_accState` é consultado e
   `STATE_SYSTEM_READONLY` recusa. Um painel de log também é “texto”, e
   prometer escrita ali seria mentira.

A leitura do Bloco de Notas agora sai assim:

```
notepad.exe — Sem título - Bloco de notas: 49 elemento(s), 26 acionável(is) — fonte: msaa.
Todos os acionáveis são moldura (fechar/minimizar/rolagem); o lugar de escrever é @7625b028:e10.

  SERVE para agir: 49 elemento(s) de árvore, 1 onde se escreve — dá para agir por `ref`.
  Onde escrever: @7625b028:e10 em 227,559 (970x140)

  texto  @7625b028:e10  em 227,559 (970x140)  (escreve aqui)
```

E `--provados` diz onde cada janela aceita escrita:

```
  - notepad.exe — Sem título - Bloco de notas — escreve em 227,559
```

## O Chrome acordou (0.84.0)

A medição que virou o quadro, no PC do usuário, dois comandos seguidos sem
tocar em nada:

```
1ª rodada:  chrome.exe   Arena | Benchmar     3     3  nao   nao   uia  1.0
2ª rodada:  chrome.exe   Arena | Benchmar   104   104  sim   SIM   uia  0.9
```

A mesma janela. **3 elementos sem conteúdo** e, no comando seguinte, **104 com
conteúdo**. A diferença não foi código: foi o **Chrome ligando a
acessibilidade** ao perceber que alguém estava lendo.

É o comportamento conhecido dos navegadores: a árvore da página é construída
sob demanda, quando um programa de acessibilidade aparece. A primeira leitura
é o que acende a luz; ela chega antes de a luz acender.

### O erro que isso revelou — e que era meu

Eu li **uma vez** e concluí “não publica”. Era o primeiro estado, não o único.
Foi por isso que encerrei o Chrome na 0.83.0, com toda a convicção e errado.
Uma leitura não é uma medição quando o objeto muda de estado ao ser tocado.

### O que mudou

- `ler_janela` relê **uma vez**, 0,4 s depois, quando a primeira leitura vem
  sem conteúdo. Se a segunda trouxer conteúdo (ou mais elementos), ela vence e
  o resultado diz por quê:

  ```
  A janela só publicou o conteúdo na segunda leitura — é o caso do navegador,
  que liga a acessibilidade quando percebe alguém lendo.
  ```

- Janela que já vem com conteúdo **não paga** a segunda passada.
- `--provados` avisa quais acordaram, para ninguém achar que precisa rodar
  duas vezes:

  ```
  Acordaram na segunda leitura (o navegador liga a acessibilidade quando
  percebe alguém lendo — já vem lido, não precisa repetir):
    - chrome.exe — Arena | Benchmark & Compare the Best AI Mode
  ```

## Onde ele enxerga, e onde para (0.83.1)

Pergunta justa depois do veredito: **“mas ele não está reconhecendo onde fica
cada coisa?”** — sim, para a moldura. E a resposta nunca esteve na tela, o que
é um defeito meu: a posição era medida (`caixa`: x, y, largura, altura) e o
desenho não a mostrava.

Agora mostra:

```
janela “Chrome”  em 0,0 (1200x800)
  botão “Fechar”  @568600ab:e2  em 1180,5 (30x20)
  botão “Minimizar”  @568600ab:e3  em 1140,5 (30x20)
```

E a diferença fica escrita, não deduzida:

| o que | ele sabe? |
|---|---|
| a janela existe, e onde ela está na tela | **sim** — coordenada |
| barra de título, minimizar, fechar, rolagem | **sim** — nome, ação e coordenada |
| o que está **dentro** da página | **não** — o Chrome não publica |

`--provados` ganhou a coluna `posicoes`:

```
  janela aberta                    elementos  posicoes  conteudo  serve?  fonte  seg
  --------------------------------------------------------------------------------------
  chrome.exe     Arena | Benchmar         4         4  nao       nao     uia    1.2
  explorer.exe   Downloads               88        88  sim       SIM     msaa   0.9
```

`posicoes` alto com `conteudo` baixo quer dizer exatamente isto: **ele vê as
peças e onde estão; não vê o que elas são.** Moldura tem posição e não serve
para trabalhar; conteúdo é o que serve.

Isso também corrige uma coisa que eu disse rápido demais. “O Chrome não
publica” é impreciso. O mais provável é que o Chrome só ligue a árvore da
página quando percebe um programa de acessibilidade, e aqui ela tenha ficado
desligada. É ajuste do Chrome, não do JARVIS — e não é algo que eu vá pedir
para você fazer à mão.

## O veredito do Chrome (0.83.0)

A 0.82.6 mediu a janela certa. A resposta:

```
  medindo: chrome.exe — Arena | Benchmark & Compare the Best AI Models - Google Chro
  classe:  Chrome_WidgetWin_1

  janela                            msaa   uia   conteudo  processo
  ------------------------------------------------------------------------
  Chrome_WidgetWin_1                   4     4   nenhum   chrome.exe
    Chrome_RenderWidgetHostHWND        1     1   nenhum   chrome.exe
    Chrome_RenderWidgetHostHWND        1     1   nenhum   chrome.exe

  VEREDITO: 4 elemento(s), nenhum de conteudo (fonte uia).
```

Duas janelas filhas `Chrome_RenderWidgetHostHWND`, **1 elemento cada**, sem
conteúdo. A página não é publicada — nem pela MSAA, nem pela UIAutomation.

**Está encerrado o Chrome neste PC.** Era a promessa, e ela vale: não peço
outra rodada, não mudo a pergunta, não há uma sétima tentativa.

> **Correção (0.84.0):** estava errado. O Chrome publica a página sim — ele
> liga a acessibilidade quando percebe alguém lendo, e a primeira leitura
> pegou o estado antes disso. Ver “O Chrome acordou”, acima. A promessa de não
> insistir continua; o que mudou é que agora não há por que insistir: funciona.

O que isso significa na prática: neste `Windows 10.0.14393`, este Chrome não
expõe o conteúdo da página para um leitor de acessibilidade. O JARVIS não vai
adivinhar o que está na tela — sem foto, sem OCR, sem clique às cegas. Ler o
Chrome **aqui** não é um problema de código meu que mais uma versão resolve.

### O que ficou de aprendizado, e virou código

**1. Número não é resposta.** “47 elementos” manteve a etapa 2 parada por seis
versões, porque os 47 eram moldura. Agora toda leitura termina com a pergunta
que importa:

```
  NAO SERVE para agir: a janela publicou só moldura (barra de título,
  rolagem, botões de janela). Esta é a mesma parede que o Chrome deu neste PC.
```

**2. Não perguntar uma janela por vez.** Seis mensagens suas foram gastas
medindo um programa por vez. Agora existe um comando que mede **todas as
janelas abertas** de uma vez e responde onde dá para trabalhar:

```
.venv\Scripts\python arvore_sonda.py --provados
```

```
  janela aberta                        elementos  conteudo  serve?  fonte  seg
  ------------------------------------------------------------------------------
  notepad.exe        Sem título - B...       31  sim        SIM     uia   0.4
  explorer.exe       Downloads               88  sim        SIM     msaa  0.9
  chrome.exe         Arena | Benchmar...      4  nao        nao     uia   1.2

  2 de 3 janela(s) servem para o JARVIS agir:
    - notepad.exe — Sem título - Bloco de notas
    - explorer.exe — Downloads
```

**3. A ordem da medição importa.** Na 0.82.6 a coluna da MSAA do Chrome saiu
com 4, quando a leitura da 0.82.4 tinha achado 47 na mesma janela — a diferença
era a UIA já ter aberto a janela antes da medição. O diagnóstico agora mede a
MSAA **primeiro**, e o veredito é a leitura de verdade (`ler_janela`), não uma
segunda implementação dela.

**4. A conta da prontidão é explícita.** `arvore.prontidao()` responde com
números: total, acionáveis, com nome, editáveis, e um motivo em português. Ela
recusa moldura mesmo com 600 botões, e aceita o campo do Bloco de Notas, que
não tem nome nenhum — porque é onde se escreve.

## A sexta medição: a tabela mediu o terminal (0.82.6)

A 0.82.5 pediu uma tabela e ela veio assim:

```
  [FALHA] varredura de janelas (1)
  janela                                  msaa  uia   conteudo
  ConsoleWindowClass                         1    12   nenhum
```

`ConsoleWindowClass` é o **terminal**. O comando pedia o Chrome.

**O defeito era meu, não do Chrome.** `diagnostico()` não recebia o handle:
ignorava o `--alvo` e media sempre a janela em foco. A 0.82.3 tinha corrigido
exatamente isso na leitura normal e deixou o diagnóstico de fora — o mesmo erro,
no outro caminho. A tabela que devia decidir a etapa 2 estava olhando para a
janela errada.

### O que mudou

1. **O diagnóstico escolhe como a leitura escolhe.** A sonda usa o mesmo
   `_escolher`/`arvore.escolher_janela` e passa o **handle** para
   `diagnostico(alvo, handle=…)`. Não há segunda escolha para divergir.
2. **A tabela diz qual janela está medindo**, com processo e classe, antes de
   qualquer número:

   ```
   medindo: chrome.exe — Arena | Benchmark...
   classe:  Chrome_WidgetWin_1
   ```

3. **A MSAA também desce as filhas.** A 0.82.5 varria as filhas só na UIA. O
   Chrome publica a página pela MSAA da filha em várias versões; agora
   `varrer_msaa` percorre até 24 filhas, conteúdo primeiro, com a mesma regra
   de `escolher_fonte`.
4. **Há um veredito, e ele é medido como a leitura mede.** A tabela mostra cada
   janela isolada; a leitura agrega. No fim:

   ```
   VEREDITO: a leitura vai funcionar — 812 elemento(s) de conteudo, fonte uia.
   lido de dentro de: Chrome_RenderWidgetHostHWND
   ```
   ou `VEREDITO: 12 elemento(s), nenhum de conteudo (fonte uia).` — sem deixar a
   interpretação para você.
5. **A coluna `processo`** existe para o engano não se repetir: se a linha não
   diz `chrome.exe`, a janela não é o Chrome.

### O critério continua o mesmo

Se, **medindo a janela certa**, a tabela do Chrome disser `nenhum` em todas as
linhas e o veredito não tiver conteúdo, eu encerro a leitura do Chrome neste PC.
Sem nova rodada, sem nova tentativa: sigo com Explorer, Bloco de Notas e
instaladores, que publicam árvore clássica — e a etapa 2 (clique por `ref`) é
medida neles.

## A quinta medição: moldura não é conteúdo (0.82.5)

A 0.82.4 matou a repetição — **600 para 47 elementos**. Mas o número novo
denunciou outra coisa:

```
chrome.exe — Arena | Benchmark...: 47 elemento(s), 26 acionável(is) — fonte: msaa.
a UIAutomation mostrou 4; a MSAA mostrou mais (47).
```

Os 47 eram **todos moldura**: barra de título, barra de rolagem, “alça”.
Nenhum item da página. E a regra “ganha quem mostrou mais” premiava exatamente
a leitura sem conteúdo — 47 pedaços de moldura venciam 4 elementos de página.

Três correções:

### 1. Conteúdo vence moldura

A escolha entre fontes parou de contar elementos e passou a perguntar **o que**
eles são. Papéis de conteúdo — link, texto, item de lista, célula, documento —
valem mais do que qualquer quantidade de botão de janela.

| situação | quem ganha |
|---|---|
| uma tem conteúdo, a outra só moldura | a que tem conteúdo |
| navegador (Chrome, Edge, Firefox…) | UIAutomation, mesmo com menos nós |
| nenhuma tem conteúdo | quem mostrou mais (regra antiga) |

### 2. A página mora numa janela **filha**

A página do Chrome não é um elemento da janela principal: é a janela filha
`Chrome_RenderWidgetHostHWND` — outro processo. Ler só a janela de topo dá a
moldura; é por isso que a UIA “mostrava 4”.

Agora a leitura varre as janelas filhas (até 24), começando pelas classes que
carregam conteúdo, e fica com a que tiver mais nós. O resumo diz de onde veio:

```
(lido de dentro: Chrome_RenderWidgetHostHWND)
```

### 3. O diagnóstico passou a medir isso

`--diagnostico` agora mostra uma tabela por janela e por fonte:

```
  janela                                  msaa  uia   conteudo
  --------------------------------------------------------------
  Chrome_WidgetWin_1                        47     4   nenhum
    Chrome_RenderWidgetHostHWND              0   812   uia
```

Essa tabela é a resposta definitiva. Se a linha indentada mostrar `uia` com
conteúdo, a leitura funciona. Se mostrar `nenhum` em tudo, o Windows 10 do seu
PC não expõe a página — e aí eu paro, em vez de te fazer rodar de novo.

## A quarta medição: a causa raiz (0.82.4)

`--alvo chrome` passou a achar o Chrome. Mas a árvore continuou repetindo — e
agora dava para ver **o quê** repetia:

```
barra de rolagem “Vertical”
  botão “Uma linha acima”
    botão “Uma linha acima”
      botão “Uma página acima”
        botão “Uma linha acima” ...
```

Não era a moldura da janela. Era a **barra de rolagem**. E a causa não era o
Chrome — era uma linha minha:

```python
usar = ponteiro_filho or ponteiro      # <- o defeito
```

A MSAA tem dois tipos de filho:

| tipo | o que é | tem filhos? |
|---|---|---|
| **objeto** (VT_DISPATCH) | um objeto COM de verdade, com ponteiro próprio | sim |
| **simples** (VT_I4) | só um número de identificação dentro do pai | **não** |

Para um filho simples, `get_accChildCount` **no pai** devolve os filhos *do
pai*. Ao reusar o ponteiro do pai, eu pedia ao pai que listasse os próprios
filhos — de novo, e de novo, até acabar o limite. Cada “botão Uma linha acima”
era o mesmo botão, lido repetidamente.

O certo: **elemento simples entra na árvore (nome e papel são lidos dele), mas
não se desce nele.** Uma linha.

Junto com isso, a montagem ganhou a mesma guarda em segundo lugar: mesmo que a
sonda devolva árvore repetida (versão antiga, programa estranho), o `montar`
corta antes de chegar ao chat. E a distinção passou a ser explícita:

- **moldura** (Minimizar, Fechar, IME): o nó é real, entra e para ali;
- **repetição** (o mesmo nó dentro de si mesmo): não é nó novo, **não entra**.

Por fim: navegador (Chrome, Edge, Firefox, VS Code, Slack, Discord…) agora
**sempre** tenta a UIAutomation, mesmo que a MSAA venha grande. No seu PC a
MSAA do Chrome devolveu 600 elementos de barra de rolagem e **zero** da página.

## A terceira medição no seu PC (0.82.3)

A 0.82.2 consertou os índices da UIAutomation — e isso **funcionou**:

```
D:\JARVIS>.venv\Scripts\python arvore_sonda.py --alvo chrome --diagnostico
  [ok  ] CoInitializeEx(MTA)                0x00000000
  [ok  ] CoCreateInstance(IUIAutomation)    0x00000000  objeto criado
  [ok  ] get_ControlViewWalker (índice 14)  0x00000000
  [ok  ] ElementFromHandle (índice 6)       0x00000000
  [ok  ] get_CurrentControlType             0x00000000  tipo=50032
```

E a leitura pela UIA trouxe conteúdo de verdade onde a MSAA trazia a moldura:

```
--alvo chrome: 12 elemento(s), 7 acionável(is) — fonte: uia
  barra de rolagem “Vertical”
    botão “Uma linha acima”  @93d11915:e3
    botão “Uma página acima”  @93d11915:e4
    elevador “Posição”
```

**Mas `--alvo chrome` leu o terminal, não o Chrome.** O motivo está no título
daquela janela:

```
cmd.exe — C:\Windows\system32\cmd.exe - .venv\Scripts\python arvore_sonda.py --alvo chrome
```

A busca procurava **primeiro no título**, e o título do `cmd` é a linha de
comando — que contém a palavra “chrome”. A janela que roda a sonda é a **única**
que sempre carrega o pedido escrito nela. Era o pior lugar possível para
começar a busca.

Agora:

1. a janela que roda a sonda **nunca** é candidata;
2. **processo vence título**: `chrome` casa com `chrome.exe` (nota 0) antes de
   casar com qualquer título que mencione a palavra (nota 3);
3. quando nada casa, a mensagem lista só janelas de programas de verdade.

## A segunda medição no seu PC (0.82.2)

Depois da 0.82.1 você rodou de novo, agora com o Chrome aberto:

```
chrome.exe — Arena | Benchmark...: 600 elemento(s), 596 acionável(is) — fonte: msaa.
botão “IME” → botão “IME” → botão “IME” → ...
botão “Minimizar” → botão “Minimizar” → ...
```

```
D:\JARVIS>.venv\Scripts\python arvore_sonda.py --fonte uia
o foco estava neste terminal; li “Iniciar” (explorer.exe) em vez dele.
a UIAutomation não devolveu árvore para esta janela.
```

Eram **três defeitos meus**, e nenhum do seu PC:

1. **A árvore se repetia dentro de si mesma.** O Chrome expõe a moldura da
   janela *dentro* da janela: cada botão de moldura devolve os cinco botões de
   novo. Sem guarda, os 600 elementos acabaram antes de chegar ao conteúdo da
   página — 596 “botões” que não existem. Agora **moldura é folha** (não se desce
   em Minimizar/Maximizar/Fechar/IME) e **quem repete um ancestral para**.
2. **Os índices da UIAutomation estavam todos +3.** A vtable começa em
   `CompareElements`, mas QueryInterface/AddRef/Release ocupam as posições 0, 1
   e 2 — eu tinha esquecido. Na prática, `ElementFromHandle` chamava
   `GetRootElementBuildCache`. Corrigido e **preso por teste**.
3. **A troca de janela pegou o menu Iniciar.** “Iniciar” é do Windows, não é um
   programa seu. Agora a lista de janelas de sistema (menu Iniciar, barra,
   área de trabalho) fica de fora da escolha.

E o que faltava para não errar de novo em silêncio: `--diagnostico`, que mostra o
retorno de **cada** passo do COM, em hexadecimal.

```
.venv\Scripts\python arvore_sonda.py --diagnostico
```

## A primeira medição no seu PC (0.82.1)

Você rodou isto no `cmd` e recebeu, três vezes:

```
D:\JARVIS>.venv\Scripts\python arvore_sonda.py
cmd.exe — C:\Windows\system32\cmd.exe - ...: 1 elemento(s), 0 acionável(is) — fonte: msaa.
área do cliente “C:\Windows\system32\cmd.exe - ...”
```

**Duas coisas estavam erradas, e nenhuma era o seu PC:**

1. **A sonda leu a si mesma.** O comando roda *dentro* de um `cmd.exe`, e a
   janela em foco era esse `cmd`. Você queria ver o programa aberto **atrás**.
   Agora, quando o foco é o terminal que roda a sonda, ela pega a janela anterior
   e **diz que trocou** (`o foco estava neste terminal; li “...” em vez dele`).
2. **O console não publica botões pela MSAA.** A MSAA é de 1996 e o `cmd` só
   expõe a moldura. O Windows tem uma **segunda** árvore, a **UIAutomation**, que
   é a mesma que o Narrador usa — e é nela que os programas de hoje publicam
   (Bloco de Notas do Windows 11, apps WinUI, boa parte do Chrome).

Por isso a leitura agora **tenta as duas** e fica com a que mostrou mais
elementos. Numa janela rica ela não paga a segunda leitura: o tempo de espera
seria seu.

E quando a árvore vem quase vazia, aparece a **dica** em vez de silêncio — o
resumo diz *por que* e *o que fazer* (trocar de janela, usar `--alvo`).

## O que é a árvore de acessibilidade

Todo programa no Windows é obrigado (por acessibilidade) a dizer quais elementos
tem: “aqui há um botão chamado Salvar, nesta posição, e clicar nele faz X”. É o
mesmo canal que o **Narrador** e o **NVDA** usam.

São **duas** portas para a mesma ideia, e o JARVIS usa as duas:

| fonte | biblioteca | quem publica |
|---|---|---|
| **MSAA** | `oleacc.dll` | programas clássicos (Win32, MFC, VB6, muito do Chrome) |
| **UIAutomation** | `uiautomationcore.dll` | programas atuais (WinUI, WPF, Bloco de Notas novo, Explorer) |

As duas via `ctypes` puro — **sem instalar nada**. E as duas só leem: `get_*`,
`accessLocation`, `GetFirstChildElement`, `GetCurrentPattern` (este último só
para **perguntar** se o elemento aceita ação).

```
janela “Cadastro de cliente”
  painel
    botão “Salvar”              @a1b2c3d4:e3
    botão “Cancelar”            @a1b2c3d4:e4
    texto “Nome completo”
    caixa de seleção “Aceito os termos”  @a1b2c3d4:e6
  barra de ferramentas
    item de menu “Arquivo”      @a1b2c3d4:e8
```

O `ref` (`@a1b2c3d4:e3`) só vai para o que **dá para acionar**, e carrega o id da
leitura: se a tela mudar, o `ref` antigo deixa de valer — é assim que se evita
clicar no botão errado depois de uma atualização da janela.

## Como usar

No chat:

```
vê os elementos da janela
lê a janela do chrome
o que dá para clicar no bloco de notas
```

Ou direto no terminal do PC (não precisa do JARVIS aberto):

```
.venv\Scripts\python arvore_sonda.py
.venv\Scripts\python arvore_sonda.py --janelas
.venv\Scripts\python arvore_sonda.py --alvo chrome --profundidade 8
.venv\Scripts\python arvore_sonda.py --json --limite 200
```

## O que ele garante

| garantia | como |
|---|---|
| **só leitura** | o módulo não tem função de clicar, digitar ou mover — há teste que falha se alguém acrescentar |
| **sem foto da tela** | não usa `screenshot`, não lê pixel, não faz OCR |
| **não derruba a API** | a leitura roda em `arvore_sonda.py`, processo separado, com tempo limite |
| **não trava** | profundidade (máx. 14), total de elementos (máx. 3.000) e tempo (25 s) limitados |
| **não finge** | corte vira `completo: false` com o motivo; papel desconhecido vira `elemento 999`; janela sem árvore vem com aviso |
| **fora do Windows** | recusa com frase clara, em vez de devolver vazio |
| **duas fontes** | MSAA e UIAutomation; quem decide é a que mostrou mais elementos |
| **não lê a si mesma** | se o foco é o terminal que roda a sonda, ela pega a janela de trás e avisa |
| **não entra em laço** | moldura é folha e nó que repete um ancestral para — o Chrome já provou que sem isso a leitura vira 600 botões falsos |
| **não escolhe o Windows** | menu Iniciar, barra de tarefas e área de trabalho ficam fora da lista de janelas |
| **não escolhe a si mesma nem por engano** | a janela que roda a sonda é excluída, e processo vence título — `--alvo chrome` acha o Chrome |
| **não repete o mesmo elemento** | filho “simples” da MSAA não desce (era a causa de 600 botões falsos), e a montagem corta repetição de qualquer origem |
| **navegador vai direto na UIA** | Chrome/Edge/Firefox/VS Code publicam a página pela UIAutomation, não pela MSAA |
| **conteúdo vence moldura** | 47 botões de janela não valem mais do que 3 elementos de página |
| **lê as janelas filhas** | a página do navegador é uma janela filha (`Chrome_RenderWidgetHostHWND`), não um elemento da janela de topo |
| **falha com endereço** | `--diagnostico` mostra o retorno de cada passo do COM, não só “não devolveu” |
| **mede a janela certa** | o diagnóstico recebe o handle já escolhido — `--alvo chrome` não mede mais o terminal |
| **diz se serve para agir** | toda leitura termina com serve/não serve e o motivo; `mesa.arvore` devolve `pronto` |
| **mostra onde fica** | cada elemento sai com `em x,y (largura x altura)`; `--provados` tem a coluna `posicoes` |
| **não desiste na primeira** | janela que responde só moldura é relida uma vez, 0,4 s depois — navegador acorda ao ser lido |
| **não confunde moldura com trabalho** | botão de janela, rolagem e alça ficam de fora da conta de “dá para agir” |
| **sabe onde se escreve** | papel `texto`/`documento` com caixa ganha ação `digitar` e `ref`, salvo se for somente leitura |
| **age por `ref`, com freio** | relê antes de agir; ref antigo, moldura e digitar sem texto são recusados; `--executar` é obrigatório |
| **acha o campo sozinho** | `--escrever "texto"` — sem copiar ref de uma saída para outra |
| **acrescenta sem apagar** | `--acrescentar`: campo com texto ganha o novo no fim, não por cima |
| **abre o programa sozinho** | `--programa "bloco de notas"`: abre se não estiver aberto, espera a janela e escreve |
| **chega na janela sem mouse** | `SetForegroundWindow` antes de agir |
| **mouse como último recurso** | `--mouse`: clique físico no centro medido, só se a ação e o foco falharem |
| **não move o mouse** | a ação vem do elemento (ação padrão / foco), que é o único caminho que funciona na sua tela |
| **mede todas as janelas de uma vez** | `--provados` varre o que está aberto, com teto de 60 s, e diz onde dá para trabalhar |
| **mede na ordem da leitura** | MSAA antes de a UIA tocar na mesma janela; o veredito é a própria `ler_janela` |
| **diz o que mediu** | a tabela abre com processo e classe da janela, e fecha com veredito medido como a leitura mede |
| **varre as filhas nas duas fontes** | MSAA e UIA descem até 24 janelas filhas, conteúdo primeiro |

## O que **não** faz (ainda) e por quê

- **Clicar por `ref`** é a **etapa 2**. Ela só entra depois que você rodar isto no
  seu PC e me disser o que apareceu — porque o que decide é **quais programas
  publicam árvore**. Chrome, WhatsApp Desktop e Explorer se comportam de formas
  diferentes, e prometer clique sem essa medição seria repetir o erro das
  versões anteriores.
- **Ver a tela por imagem.** Se um programa não publica árvore (jogo, instalador
  antigo), o JARVIS não vê. Isso é limite do programa, não do JARVIS — e está
  dito em vez de escondido.

## O teste que você mesmo pode fazer

1. abra **o Bloco de Notas** e clique nele;
2. no terminal do PC:

```
cd /d D:\JARVIS
.venv\Scripts\python arvore_sonda.py
```

3. me diga o que apareceu (ou mande o `--json`).

Para saber **em quais programas** dá para trabalhar, sem tentativa e erro:

```
.venv\Scripts\python arvore_sonda.py --provados
```

Se alguma coisa vier estranha, o primeiro comando é sempre:

```
.venv\Scripts\python arvore_sonda.py --diagnostico
```

Quer comparar as duas fontes na mesma janela? Rode uma vez com `--fonte msaa` e
outra com `--fonte uia`. O número de elementos de cada uma é a resposta crua —
e é ela que eu uso para decidir a etapa 2, não um palpite meu.

Se o Bloco de Notas publicar árvore (deve publicar), a etapa 2 fica viável para
programas clássicos. Depois repetimos com o **Chrome** e com o **WhatsApp** —
esses são os que decidem se vale a pena.

## Detalhe técnico: por que a sonda é um processo separado

A leitura conversa por COM com **código de outra pessoa** (o programa que você
tem aberto). Um aplicativo malcomportado pode travar a chamada ou derrubar o
processo inteiro. Derrubar uma sonda descartável é aceitável; derrubar o JARVIS
no meio de uma conversa não é. É o mesmo princípio do `conferir-versao.bat`: o
diagnóstico não pode ser perigoso.

### 0.92.2 — “anatomia do aparelho”: ler sem mudar

> tem como pedir para uma IA… fazer uma varredura ou uma engenharia reversa —
> não para modificar, mas para entender todos os componentes do dispositivo e
> arquivos, igual a anatomia humana

> ou se eu quiser conectar por exemplo uma tv antiga q pega wifi tipo uma tcl

> Roku TV

O dono colou uma conversa inteira de outro assistente e, no fim, a pergunta que
importava: **o JARVIS consegue?** A resposta virou módulo (`server/anatomia.py`),
rota (`/api/anatomia/*`) e tela (menu **Anatomia**), com três alvos e uma regra
só — **ler não é mexer**.

- **`local`** — CPU, memória, discos, GPU e temperatura, cada número com a
  **fonte** (`/proc`, registro do Windows, `nvidia-smi`, `psutil`,
  `/sys/class/thermal`, WMI). Quando não há sensor, a resposta é “não exposta”
  **com o motivo**, nunca um zero decorativo. No Windows comum, a temperatura
  muitas vezes não existe: o módulo diz isso em vez de fingir.
- **`android`** — `adb` já existia na aba Máquina; aqui ele recebe só `shell`
  de leitura: `getprop`, `dumpsys battery`, `/proc/*`, `df`, `pm list packages`
  e `/sys/class/thermal`. Nada de `install`, `push`, `pull`, `reboot` ou `su` —
  e há teste que varre a lista de comandos para garantir isso.
- **`roku`** — ECP na porta 8060: `/query/device-info`, `/query/apps`,
  `/query/active-app`. **Só GET**: `POST /keypress` mudaria a TV, e o pedido
  era entender, não apertar botão.

Três correções ao que a conversa colada prometia:

1. **“varredura automática ao plugar o cabo”** não existe: a Depuração USB e o
   “Permitir” na tela são consentimento de uma pessoa, uma vez por computador.
2. **temperatura sem root** depende do aparelho; muitos Androids escondem
   `/sys/class/thermal`, e a resposta honesta é dizer que escondeu.
3. **temperatura da TV pela rede** não existe no ECP; quem mostra é a tela de
   engenharia no aparelho. E o firmware do Roku é assinado — binwalk não abre.

Defeito achado no caminho: `dumpsys battery` publica temperatura em **décimos**
de grau, e o primeiro código tratou como milésimos (312 virava 0,3 °C). O teste
fixa 31,2 °C.

Na tela, cada alvo desligado mostra **o que ligar** (a variável e o arquivo),
o botão não fica mudo, e o resultado vem em seções de rótulo/valor com
“o que a leitura não alcança” e “o que o JARVIS não faz” embaixo.

### 0.92.3 — scanner do celular: medir, achar e dizer o que fazer

> vou testar com o meu cll quero ver se consigo melhorar e otimizar e ver uns
> problemas q ele ta apresentando talvez passsando um escaner nele talvez
> consegimos resolver

A 0.92.2 deu olhos: `anatomia.py` descreve o aparelho. Faltava o **juízo** — e
é isso que o dono pediu: “ver uns problemas” e “otimizar”. Então o
`diagnostico_celular.py` pega a mesma leitura de somente-leitura e a transforma
em **achados**.

- **`analisar()`** é função pura: entra a saída crua do `adb`, sai
  `problemas[]` + `otimizacoes[]` + `secoes[]`. Isso permite testar os limiares
  com um SM-A346B sintético, sem aparelho na mesa.
- **Cada achado tem quatro campos e não tem menos:** `medido` (o número e de
  onde veio), `causa`, `o_que_fazer` (o passo que a pessoa executa na tela) e
  `limite` (o que aquilo não resolve).
- **Cada otimização diz se o ganho foi medido.** “Fechar o Instagram libera
  928 MB” é medido; “diminuir a animação deixa mais rápido” é **sensação**, e
  vem marcado assim — porque essa é a frase que a internet de otimização
  vende, e quase nunca é verdade medida.
- **A lista de comandos é auditada na importação** e no teste: nada de
  `install`, `push`, `rm`, `settings put`, `reboot` ou `su`.

Três portas para o mesmo motor: `escanear-celular.bat` (duplo clique, texto no
console e JSON em `storage/diagnosticos/`), o botão **“Passar o scanner”** no
cartão do Android da aba Anatomia, e a skill `celular.diagnostico` no chat.

Defeitos achados na primeira leitura *de verdade* (com um `adb` de teste
servindo um aparelho sintético): vírgula sobrando em “42,8 °C carregando,”; o
texto mandava ver “a lista abaixo” quando a lista estava acima; 11,8% de RAM
aparecia como “12%” e o achado parecia contradição; e `**qual**` de markdown
vazava para o console do Windows.

O limite é declarado no rodapé, sempre: o scanner **não** desinstala, **não**
limpa cache, **não** muda ajuste e **não** reinicia. Quem mexe no aparelho é o
dono, na tela dele — o JARVIS mede e explica.

### 0.92.4 — “a tela trava e se mexe sozinha”: o sintoma vira ordem de suspeita

> as vezes minha tela trava ou ta lenta o frame meio q fica lento do nada ou ele
> comeca a se mexer sozinho so para quando desliga a tela e ligo de volta

O scanner da 0.92.3 media o aparelho. Faltava medir **o que o dono vê** — e esse
relato tem uma assinatura que nenhuma medida isolada entrega.

A cadeia: o controlador de toque entrega evento sem dedo → o Android espera o app
responder (ANR) → a fila de desenho atrasa (quadro travado) → o app reage a
toques fora de hora. **Apagar a tela desliga o controlador e esvazia a fila** —
por isso só o desligar/ligar resolve. Nenhuma outra causa tem esse gesto.

Três leituras novas, todas de leitura:

- `logcat -b system -d` → `ANR in <pacote>` + `Reason:` (o app que não respondeu);
- `dumpsys gfxinfo` → quadros travados por app (o número por trás de “frame lento”);
- `dumpsys input` e `dumpsys window displays` → dispositivo de toque e janela em foco.

E o cruzamento: cinco perguntas (`tela-prende`, `frame-lento`, `se-mexe-sozinho`,
`so-para-apagar-tela`, `esquenta`) somam pontos na matriz `CAUSAS`, e o que o
aparelho mediu soma mais. O resultado é uma **fila de suspeitas** com o teste mais
barato de cada uma.

Duas honestidades no desenho: o Android **não publica** “toque sem dedo” — o
achado de toque fantasma é a leitura da consequência, e o próprio limite diz
“não é diagnóstico fechado”. E a tela marca `medido no aparelho` × `sem medida
no aparelho`, para o relato não virar laudo.

Defeito achado: o parser do `gfxinfo` exigia a linha inicial sem `**`, e o Android
imprime `** com.app/1234`; o pacote nunca era lido e o achado de frame lento
nunca aparecia. O teste com 28% de quadros travados fixa isso.

### 0.92.5 — “100% de acesso ao celular”: os cinco degraus, ditos na cara

> quero e preciso q o jarvis tenha 100 de acesso ao meu celular
> ta ja conectei o cll no pc como faço o jarvis rodar por todo o meu celular

Duas perguntas que parecem uma. A primeira pede um número que **não existe**; a
segunda pede um botão que **existe e faltava**: passar por todo o celular, uma vez,
sem perguntas.

**Os degraus.** `varredura.CONTROLE` guarda os cinco como dado, não como promessa:
1) cabo + Depuração USB (lê tudo o que o Android publica, espelha, manda toque e
tecla, instala/remove, copia mídia); 2) `adb tcpip 5555` (o mesmo sem cabo);
3) root via bootloader + Magisk; 4) flash de ROM/kernel; 5) explorar falha de
segurança. `controle(aparelho=...)` mede em qual o aparelho está e devolve
`degrau_atual`, `degrau_maximo_jarvis = 2`, e para 3/4/5 `jarvis_faz=False` com a
`recusa` escrita. O texto do degrau 3 diz o preço: o desbloqueio **apaga o
aparelho** e quebra OTA, banco e carteira.

**Por que não se promete 100%.** Nem a fabricante entra no aparelho bloqueado:
sandbox por app, memória embaralhada, bootloader que recusa imagem sem assinatura e
verified boot que **detecta** a troca. É a mesma porta que lê a sua conversa que lê
a senha do banco — e por isso a recusa é declarada onde o dono pode discordar dela.

**As mãos do degrau 1.** `acoes.celular_abrir_app` / `celular_fechar_app` /
`celular_instalar_apk`: `monkey`, `am force-stop`, `install -r`, sempre
`adb -s <serial>` e `shell=False`, sempre atrás de `JARVIS_ACOES=1` **e**
`confirmed: true`, pacote validado por regex (o teste manda
`com.whatsapp; rm -rf /` e espera recusa) e só `.apk` de dentro da área do JARVIS.

**A varredura inteira.** `varredura.py` faz 12 leituras em 6 seções (pastas,
partições, memória, processos, sistema/apps, identidade), monta veredito
“Passei por N de 12 leituras…” e escreve relatório em `storage/diagnosticos/`.
`ver-tudo-no-celular.bat` é o duplo clique (`--completo --sem-perguntas`); a rota
`GET /api/anatomia/android/varredura` é a mesma coisa pela tela; a skill
`celular.varredura` é a mesma coisa pelo chat. É **só leitura** — o teste varre a
lista de comandos e recusa `install`, `push`, `rm`, `reboot`, `su`.

**A tela.** Anatomia ganhou o cartão “Até onde o JARVIS chega”, com badge
“degrau N de 5”, o que ganha / o que falta / o que custa, e a lista do que o JARVIS
**não** faz e por quê. Sem aparelho a rota responde **409** com o que ligar.

### 0.92.6 — o primeiro relatório de verdade achou quatro defeitos

> o relatório do `ver-tudo-no-celular.bat` no SM-A346MU (Android 16): “Passei por
> 10 de 12 leituras… Nenhum problema nas áreas que o scanner mede”, com PARTIÇÕES
> vazia na mesma tela que listava as pastas.

A 0.92.5 juntou Anatomia, scanner e mapa de pastas numa passada. O desenho estava
certo e a **junção** estava quebrada. O primeiro aparelho real mostrou o buraco:

**A varredura não media o que o scanner lia.** A lista era escrita à mão, com 12
comandos; o scanner de problemas procura por 19, chave por chave. Faltavam
`getprop`, `dumpsys battery`, `df -k`, `/proc/meminfo`, `logcat`, `gfxinfo`,
`dumpsys input` e mais. O scanner recebia um dicionário sem nada disso, não
achava nada, e escrevia “nenhum problema” — **a mesma frase de um aparelho
saudável**. Ausência de medida virou atestado de saúde, que é o pior defeito
possível num relatório: o que tranquiliza sem ter olhado.

A correção não foi acrescentar os 7 comandos que faltavam (isso voltaria a
divergir na próxima skill): a lista da varredura agora **é derivada** da lista do
scanner — `LEITURAS_DO_SCANNER = diagnostico_celular.COMANDOS` — e o que é só da
varredura (mapa de pastas, `dumpsys meminfo`, apps de fábrica, partições) ficou
num bloco separado e explícito. Um teste compara as duas listas para sempre.

**O teste que deixou passar.** O dicionário de saídas de exemplo dos testes era
menor que a lista de comandos. O teste rodava `montar()` com um `saidas` sem as
chaves do scanner, e “passava” — porque o defeito era exatamente esse. Agora um
teste cobra que **toda** leitura de `COMANDOS` tenha exemplo; se faltar, falha.

**Partição negada virava seção vazia.** No Android 16 o `cat /proc/partitions`
responde `Permission denied`. A seção sumia e parecia falha do JARVIS. Agora ela
existe e diz o motivo, com o mesmo texto que o rodapé já usava para root.

**Dois relatórios de memória, um jogado fora.** A seção `memoria` do scanner era
substituída pela do `dumpsys meminfo`, que não publica `MemAvailable` — o número
que decide se falta RAM. Agora as duas convivem, a do scanner primeiro.

**A mesma negativa três vezes.** `Permission denied` aparecia três vezes, uma por
módulo, cada uma com um prefixo. A dedup passou a ser pelo miolo do erro.

**O título sem o modelo.** O cabeçalho abriu em “Android 16”: o `getprop` inteiro
passa de 60 KB e a linha do modelo cai depois do corte. Agora, quando a chave não
está na leitura, o `adb` é perguntado direto — `getprop ro.product.model` — em vez
de aceitar um título cego.

E a tela: a varredura só existia no console. A aba Anatomia ganhou o botão **“Ver
tudo no aparelho”** e o cartão, com problemas, mapa, limites e o que não dá sem
root. Um leitura que só existe em `.bat` não serve para quem não abre `.bat`.

### 0.92.7 — “podemos usar root temporário?”: três coisas, um nome

> podemos usar root temporario

A pergunta parecia um “sim/não”. Não é: **três** coisas se chamam de root
temporário e só uma é temporária pela porta da frente.

**`adb root`** reinicia o `adbd` como root, dura até o próximo reinício, **não
toca no bootloader e não apaga nada** — é o temporário de verdade. Ele depende de
uma coisa só: o `adbd` aceitar. Num aparelho de fábrica (`ro.debuggable=0`, build
`user`) ele responde `adbd cannot run as root in production builds`; é o aparelho
recusando, não o projeto. **Magisk “sem persistência”** continua sendo root
instalado: exige bootloader destravado, e destravar apaga o aparelho. **`su`
emprestado por N minutos** é temporário para o app, não para o aparelho.

O JARVIS não roda nenhum dos três — root é a linha do projeto. O que o mapa ganha
é registrar **o passivo**: num `userdebug` seria reversível; num aparelho travado
seria apagar tudo. A resposta do cartão é o que o `getprop` diz, não uma tabela
fixa.

**Três defeitos que a pergunta expôs:**

1. **O degrau 2 estava errado desde a 0.92.5.** Ele subia com
   `ro.debuggable == "1"`, que é build de fábrica — não ADB pela rede. O certo é
   `service.adb.tcp.port` (o que `adb tcpip 5555` abre). Um teste antigo cobrava
   a heurística errada; foi reescrito com o motivo no comentário.
2. **O estado do bootloader chegava vazio.** A rota montava as propriedades pelos
   **rótulos da tela** e nunca lia `ro.boot.verifiedbootstate`, então o cartão
   dizia “não destravado” em todo aparelho. Agora a anatomia devolve
   `propriedades` cru, `verifiedbootstate` e `flash.locked` entram em `PROPS`, e
   o fallback existe para quando a propriedade não é publicada.
3. **`NameError` à espera.** O handler de `celular.controle` usava `anatomia_mod`
   sem importar. Nunca disparou porque o caminho não tinha sido exercitado com
   aparelho conectado. Importado.

E a tela ganhou o bloco **“Podemos usar root temporário?”** com as três perguntas
que importam: qual é a situação, precisa destravar, apaga o aparelho.

### 0.92.8 — “sem reiniciar, sem apagar, sem quebrar”: três condições, um caminho

> e n tem como fazer um root temporario sem precisar reiniciar ou apagar ou
> quebrar nada?

A 0.92.7 respondeu “não existe root temporário neste aparelho”. Esta pergunta é
mais fina e obrigou a **separar três condições** que estavam sendo tratadas como
uma só:

| caminho | dura | sem reiniciar | sem apagar | sem quebrar |
|---|---|---|---|---|
| `adb root` | até reiniciar | sim | sim | **sim** |
| sessão de `su` | N minutos | sim | não | não |
| Magisk “sem persistência” | até desinstalar | sim | não | não |

**Um** atende às três. E o motivo de ele falhar aqui é uma propriedade só:
`ro.debuggable=0`. O `adbd` de produção recusa — não é escolha do projeto, é o
fabricante.

O detalhe que faltava: **“sem quebrar” não é o mesmo que “sem apagar”**. Magisk
não reinicia o aparelho e, uma vez instalado, também não apaga mais nada — mas
**quebrou** o `verified boot` quando foi instalado, e isso derrubou OTA, banco,
carteira e DRM de forma permanente. A tabela do cartão mostra as três colunas
separadas justamente para esse caso não se esconder atrás de um “sim” parcial.

E o outro lado da resposta: o que **existe agora** sem poder de root é o
**privilégio de shell do ADB** — a identidade `shell`, que é a mesma que apps
como o Shizuku emprestam. Alcança leitura, instalação, `pm grant`, `settings put`,
congelar app, `scrcpy` e `adb pull`; **não** alcança `/data/data`, `/data/system`,
partições de boot, memória de outro app nem módulo de sistema. O cartão lista as
duas colunas juntas, porque “dá para fazer X” sem “não dá para Y” é mentira por
omissão.

**Defeito achado pelo teste:** um aparelho que **já tem root** respondia “Sim”.
O `root_temporario` ficava `True` por `ro.debuggable`, e a resposta nova dizia que
o passivo era reversível — escondendo que o custo já tinha sido pago. Agora
`atende_as_tres` é `false` nesse caso, e o texto diz que o destravar já aconteceu.

### 0.92.9 — um caminho só: a varredura pergunta o que o dono vê

> posso conetar meu cll no pc para o jarvis escanear ele por completo e ver se
> ele descobre os problemas?

Havia dois scanners e **nenhum fazia tudo**: o `escanear-celular.bat` perguntava
os sintomas e cruzava, mas lia 19 comandos; o `ver-tudo-no-celular.bat` lia 28 e
não perguntava nada. A parte que a 0.92.4 tinha de melhor — a fila de suspeitas,
que transforma “frame lento” em “toque fantasma” — ficava de fora **justamente
no caminho mais fácil**, o do duplo clique.

A união não duplicou lógica: `varrer()` chama `diagnostico_celular.cruzar()`
sobre **as mesmas saídas** que já coletou. Duas tabelas de pesos divergiriam na
primeira mudança; uma função só, não.

Dois defeitos apareceram ao ligar as pontas:

- **o handler descartava o campo.** `celular.varredura` declarava `sintomas` no
  input e não o repassava — quem chamava pelo chat recebia a fila vazia. O teste
  agora confere que o campo existe **e** que o valor chega;
- **seção vazia virava título solto.** “PASTAS QUE O ANDROID PUBLICA” saía
  seguido só da nota, sem item nenhum — parecia leitura perdida. Seção sem item
  sai da lista, e o motivo já está nas limitações.

### 0.93.0 — o relatório de verdade achou quatro mentiras

> o primeiro `ver-tudo-no-celular.bat` rodado num aparelho real (SM-A346M,
> Android 16): 25 de 28 leituras, fila montada, um app travando — e quatro
> informações erradas na mesma tela.

O adb de teste respondia bonito demais. O aparelho de verdade ensinou:

**“«which su»: sem resposta”** aparecia em “leituras que não responderam”. Um
`which` **bem-sucedido em não achar** devolve código 1 e saída vazia — é a
resposta, não a falha. Agora, sem mensagem de erro, a leitura é guardada vazia e o
texto diz “não é alarme, é o normal num aparelho sem root”. Um aparelho saudável
deixou de parecer problemático.

**A tabela de evidências estava morta em três das cinco linhas.**
`EVIDENCIA_MEDIDA` pedia `app-travado`, um id que o `analisar()` **nunca cria**
(quem existe é `app-nao-responde` e `app-travando`). Efeito: toda suspeita saía
“sem medida no aparelho”, mesmo num relatório com 25 leituras boas — o oposto do
que a função existe para fazer. O conserto não é só trocar nomes: um app que
travou no log (`app-travando`) é evidência de **app problemático**, não de toque
fantasma, e vai na linha certa. Um teste compara a tabela com os ids reais.

**O título podia sair truncado.** O `getprop` inteiro passa de 60 KB; se o corte
cai dentro de `[ro.product.model]: [SM-A346`, o parser antigo devolvia `SM-A346`
como se fosse o valor. Linha sem `]` final é descartada e a chave é pedida
sozinha ao `adb`.

**Dois totais de app com rótulos que pareciam o mesmo.** `pm list packages -s`
lista **quais** pacotes são de sistema (440); o total de apps instalados é outro
(55 fora da loja). A seção passou a dizer as duas coisas com nome próprio.

E a mesma negativa aparecia duas vezes porque cada módulo formata o erro de um
jeito — a dedup passou a comparar o miolo e ficar com a que diz qual comando
falhou.

O que o relatório **acertou** também fica registrado: a fila trouxe toque
fantasma em primeiro com o relato certo, o ANR do `com.dti.telefonica` foi achado
no `logcat`, e os estados de bootloader e bateria estavam corretos.

### 0.94.0 — o segundo relatório: medido no log, “sem medida” na fila

> `RXCW400ZV3F-20261122-195132.json`, SM-A346M, Android 16, API 36, 27 de 29
> leituras, 440 pacotes de sistema, bateria 63% carregando, sintomas `1 2 3 4`.
> O `[MEDIA]` do `com.dti.telefonica` saiu no relatório — e a fila disse que nada
> tinha sido medido.

A 0.93.0 tinha consertado a **tabela** de evidências. O relatório seguinte mostrou
que a tabela estava certa e o que chegava nela não: `_cruzar_sintomas` passava
`{"serial", "saidas", "falhas"}` a `cruzar()`, que lê `relatorio["problemas"]`.
Sem `problemas`, toda evidência vira “não achei” — e “não achei” é impresso como
**“sem medida no aparelho”**. Eram dois erros empilhados: um contrato errado e uma
frase que confunde *não medido* com *medido e normal*.

`montar()` guarda a saúde que já calculou (`_saude`) e o cruzamento usa ela: o
scanner roda uma vez, e não há como os dois números divergirem. `_saude` sai do
dicionário antes de imprimir.

O segundo achado é de contagem: **495** é o total de apps do aparelho,
**440** são pacotes de sistema e **55** são os que o dono instalou. Os três
números apareciam com a palavra “instalados”, e a otimização `menos-apps` usava o
de 55 com o rótulo do total. Agora cada um tem nome próprio e a otimização diz
“são 55 apps que você mesmo instalou”.

O terceiro é de repetição: `diagnostico_celular` e `anatomia` escreviam a mesma
limitação térmica com palavras diferentes, e a dedup por miolo — feita na 0.93.0
para o `Permission denied` — não alcançava. Ficou um texto só nos dois módulos,
e a frase “não lê memória por app”, que também era duplicada, ficou só na
anatomia.

`test_varredura.py` vai a **68** casos. O que importa não é a contagem: é que o
teste novo usa o **caminho real** (`montar()` → `_cruzar_sintomas()`), e voltar o
defeito derruba o teste — conferido à mão, não por leitura de código.

### 0.94.1 — o celular entra aqui: `--pacote` e `--refazer`

> *“vamos fazer melhor, vamos fazer você entrar no celular e fazer os testes?”*

Não dá para alcançar o `adb` de outra máquina — o cabo está no PC do dono. Mas o
pedido tinha uma resposta melhor que “não”: **faltava o arquivo**. O relatório
salvo guardava a conclusão (seções, problemas, limitações) e descartava as
respostas cruas do `adb`; por isso cada versão dependia de mais um print.

`--pacote` grava um `.zip` com as leituras cruas **limpas**: serial, IMEI,
operadora, e-mail, telefone e nome de pacote instalado saem; contagem de
pacotes, memória, bateria, `getprop` do modelo e o `FATAL EXCEPTION` ficam. O
`--refazer` roda o mesmo parser sobre o zip e devolve o mesmo relatório sem
aparelho nenhum.

O teste novo compara o refeito com o original campo a campo, e reprovou três
vezes até o pacote ficar fiel: faltava `pm list packages` (440/495/55 viravam
vazio), o `ps` de duas colunas ficava ilegível com os nomes trocados (“fechar
app” desaparecia) e faltavam `thermal` e as falhas da anatomia (o refeito vinha
com menos limitação que o original).

Junto foi embora um vazamento que já existia: a seção de apps listava os 12
primeiros pacotes **na tela e no arquivo** que o dono manda para outra pessoa.
Nome de app não é diagnóstico.

### 0.94.2 — o pacote vale nos dois caminhos

> *“como assim te mandar zip, zip do quê?”*

A pergunta expôs duas coisas. A primeira é que eu tinha escrito “me manda o zip”
sem explicar **o que** é: um arquivo `.zip` de ~7 KB ao lado do relatório, na
pasta `storage\diagnosticos\`, com a resposta crua de cada comando de leitura.
A segunda é um defeito: esse zip só era gerado pela varredura completa
(`ver-tudo-no-celular.bat --pacote`). Quem usa o scanner sozinho
(`escanear-celular.bat --pacote`) via a opção ser aceita e **nada acontecer**.

`diagnosticar()` passou a guardar `_saidas` e `_falhas`, e o `--pacote` do
scanner empacota. O teste novo reprovou duas vezes: a primeira porque o zip
levava a chave `comandos`, e cada item dela é `adb -s RXCW400ZV3F shell …` — o
serial do aparelho viajava como texto. Agora `refazer_de_pacote` remonta
`comandos` vazio, e o teste olha só o que sai de fato no arquivo.

### 0.95.0 — do diagnóstico para o que fazer

> *“tipo você assumir o controle do PC para entrar no celular ou entrar por algum
> código e resolver os problemas”*

O scanner achava a causa e parava. O dono ficava com a frase e o trabalho. Este
módulo (`plano_acao.py`) faz a ponte, e a faz separando **três** listas que
estavam misturadas:

| lista | o que é |
|---|---|
| `jarvis_executa` | o que o JARVIS tem skill para fazer: fechar o app travado, abrir, instalar um APK |
| `voce_faz` | o que exige a sua conta ou a sua escolha, com o menu exato |
| `sem_como` | o que ninguém faz, com o `porque` e o `em_vez_disso` |

A regra: **ação sem medida é chute**. Relatório sem problema devolve plano
vazio e a frase “falta medida” — não uma lista de sugestões genéricas.

O teste central não confere texto, confere **identificador**: ele lê o código do
`diagnostico_celular` e cobra que todo id citado no plano exista lá. Foi assim
que dois erros meus apareceram na hora: eu tinha escrito `bateria-caindo` (o
scanner emite `bateria-gasta`) e lia o campo `detalhe` (o real é `medido`) — e
por isso a ação de fechar o `com.dti.telefonica` não aparecia, mesmo com o nome
do app no relatório.

Nada aqui executa nada. O executor continua sendo `acoes.py`, atrás de
`JARVIS_ACOES=1` **e** `confirmado: true`.

### 0.95.1 — “vai chover amanhã?” e o JARVIS respondeu sobre fechar app

> *“vai chover amanha? … A skill ‘Fechar um app no celular’ recusou o pedido:
> Nome de pacote inválido.”*

O motor local **não** fez isso: `pontuar("vai chover amanha", celular.fechar-app)`
dá **0.00**, e o melhor casamento do pedido inteiro é 0.11 contra um limiar de
0.50. Quem escolheu a ferramenta foi o modelo, e a frase foi como `pacote`. O
defeito de verdade é que **nada barrava** essa passagem, e a mensagem de recusa
era escrita para quem errou o nome de um app — não para quem perguntou sobre
chuva.

Três consertos:

1. **O campo `pacote` agora valida na entrada.** Uma frase com espaço não é nome
   de pacote, e a recusa diz isso: *“parece uma frase inteira. Se o pedido não é
   fechar um app no celular, ele não é para esta skill.”*
2. **O chat não manda mais a frase inteira.** `agente_local` tratava `pacote`
   como texto livre — “fecha o com.dti.telefonica no celular” virava o nome do
   pacote. Agora há um ramo próprio que extrai o nome Android e, quando não há
   nome na frase (“fecha o whatsapp”), **deixa o campo faltando** e pergunta,
   em vez de mandar lixo e deixar a skill recusar.
3. **“Está conectado” ganhou diagnóstico.** O dono viu a pasta “A34” no
   Explorer e o `adb` dizendo que não havia aparelho. `celular.windows_ve()` já
   sabia separar driver de cabo desde a 0.92.x — só não era consultado aqui.
   A mensagem agora separa quatro casos, e o mais provável no caso dele é o
   primeiro: **o Windows vê o MTP e o driver do ADB não está instalado**.

O primeiro teste que escrevi para o validador exigia **dois** pontos no nome e
reprovou `com.whatsapp` — defeito introduzido por mim, pego pelo teste antes do
commit. Um ponto basta.

### 0.95.2 — o driver deixa de ser tarefa do dono, e o updater mede a rota

> *“pq vc nao faz javris instalar para mim”* — e *“quero fazer nada manual”*.

A 0.95.1 tinha dado a mensagem certa: *falta o driver da Samsung, instale*. Certa
e inútil. O JARVIS agora baixa e instala, com três travas:

| trava | o que impede |
|---|---|
| sem `confirmado=True` | só devolve o plano — URL oficial, ~33 MB, e “nada instala no celular” |
| fora do Windows | `SistemaError`: no Linux/macOS o driver é do kernel, `.exe` ali seria teatro |
| fabricante desconhecido | diz que só conhece `samsung`; não inventa URL para Xiaomi |

O caminho confirmado é o mesmo de qualquer instalação do JARVIS: baixa para a
**quarentena** (`storage/host-downloads`), grava o SHA-256, e só então chama
`instalar()`, que confere a assinatura antes de rodar o instalador.

A segunda metade é o updater. Medi na caixa onde trabalho: `raw.githubusercontent.com`
devolve **000** enquanto `github.com` e `codeload` devolvem 200. Se isso acontecer
no PC do dono, “tem versão nova?” morria num `ConnectionError` mudo. A sonda
`rota_funciona()` nunca lança e responde `raw` / `codeload` / `nenhuma` — e
`codeload` respondendo HTML de erro **não** conta como rota boa.

Correção de uma frase minha exagerada: o `atualizar-baixar.ps1` já caía para o
`codeload` desde antes. O que faltava era a mensagem dizer isso — e a sonda medir
em vez de supor.

### 0.95.3 — o driver instala de verdade, e o `.bat` faz sozinho

> *“JARVIS_HOST_REDE=1 / 'não é reconhecido como comando'”* e *“'curl' não é
> reconhecido”* — a tela do dono no Windows 10 build 14393.

Dois fatos daquela tela mandaram o desenho desta versão:

1. **`curl` não existe no Windows dele.** Só entrou de série no 10/1803; o dele é
   o 1607. Comando de terminal não é caminho para o dono.
2. **`JARVIS_HOST_REDE=1` não é comando do Windows** — no `cmd` seria `set`.
   É linha de `.env`, e eu escrevi como se ele soubesse.

E o defeito de verdade, que os testes pegaram: `driver_do_celular` chamava
`instalar()` e considerava instalado. Mas `instalar()` **só monta o plano** e
devolve o token; executar é papel de `executar()`. O dono ficaria com 33 MB
baixados, um plano na tela e o driver não instalado.

A correção é a ordem explícita — `instalar()` → token → `executar(token)` — e a
recusa quando o token não vem.

O caminho do dono passou a ser um arquivo: `instalar-driver-celular.bat`, duplo
clique. Ele grava as duas permissões no `.env` (reaproveitando `ajustar()` do
`configurar-celular.py`, idempotente), chama `escanear-celular.py --driver`, e
termina com o passo seguinte escrito na tela.

> Nota de processo: o `.venv` deste sandbox foi recriado e o `git` voltou a um
> clone de `643b4ca`. Nada se perdeu — a branch foi reancorada em `aa987fa` com
> `git update-ref` e `git read-tree`, sem `reset --hard`.

### 0.95.4 — o celular apareceu sem driver, e o token era teatro

> *“Não consegui instalar o driver: Sem token e este pedido não veio da própria
> máquina.”* — a saída de um `.bat` rodando **na** máquina.

A tela do dono desmentiu duas coisas que eu tinha afirmado:

1. **O `adb` funcionou sem o driver.** A primeira varredura leu o A34 inteiro
   (84,4 GB, 7,3 GB de RAM, ANR de `com.dti.telefonica`). O driver melhoraria o
   nome do dispositivo no Windows, não era pré-requisito.
2. **O instalador da Samsung quer o aparelho plugado.** Eu tinha escrito “com o
   celular desconectado” — é o contrário: ele é da época do Kies e reconhece o
   telefone na USB. `precisa_do_cabo` entrou no `DRIVERS_CONHECIDOS` e o plano
   passou a trazer `antes_de_instalar`.

O defeito que travou o dono: `_exigir()` pedia o **token de host** também quando o
código roda como script local. O token existe para barrar página de site; um
processo do mesmo usuário lê `storage/host-token.txt` de qualquer forma.

A primeira correção que tentei foi abrir `_exigir()` para todo mundo — e **8
testes caíram**, todos prendendo que a API exige token. Eles estavam certos. O
desenho final põe a isenção num parâmetro explícito, `script_local=True`, usado
só pelo caminho do `.bat`; a API nunca o passa. `da_propria_maquina()` responde
se o token pode ser dispensado, e `JARVIS_HOST_EXIGIR_TOKEN_LOCAL=1` devolve a
trava.

E a segunda varredura vazia: `_por_que_nao_apareceu()` consulta o Windows, mas
quando a sonda **não roda** devolvia a frase genérica de cabo e Depuração USB —
palpite disfarçado de diagnóstico. Agora ela diz que não conseguiu perguntar e
nomeia o motivo.

Por fim, `driver_instalado()`: antes de baixar 33 MB, pergunta se a interface ADB
da Samsung já está no Windows. O dono rodou o `.bat` três vezes seguidas.

### 0.95.5 — oito sistemas, três impossíveis, e a skill que diz por quê

> *“coloque no jarvis lindows, parrot OS, templeOS, astra linux, red star os,
> whonix, neokylin e windows gaming edition”*

A resposta fácil seria uma lista de oito nomes na tela. Seria mentira em três
deles, e inútil nos outros cinco. `compatibilidade.py` guarda oito `Sistema` com
família de pacote, veredito e **o que quebra** — e uma regra que os testes
cobram: **sistema sem caminho não recebe comando**.

| veredito | sistemas |
|---|---|
| roda | Parrot, Astra |
| roda, com ressalva | NeoKylin (RPM sem `adb` no repo), Whonix (tudo passa pelo Tor) |
| não roda | Lindows (repositório morto em 2008), Red Star (fechado), TempleOS (sem Python, sem `pip`, sem TLS) |
| não recomendado | “Windows Gaming Edition” (não é da Microsoft) |

Para os que rodam, os comandos saem certos por família — `apt` para Debian,
`dnf` para RPM — e `medir()` lê `/etc/os-release`, Python, `pip`, `adb`, `git` e
`ffmpeg` da máquina atual. Se já está tudo lá, o passo a passo encolhe.

Dois defeitos que os testes acharam: o handler de `sistema.driver-celular` usava
`sistema_mod` **sem importar** desde a 0.95.2 (o teste só lia o schema; agora os
handlers rodam), e o meu primeiro teste de “nome desconhecido” exigia minúscula
numa mensagem que lista os nomes certos.

### 0.95.6 — Mickey, ARTEX, e a porta que não abre no Windows de 2016

> *“adicione mickey.hypedeveloper.com, BaaRai/ARTEX, DevComputaria/ARTEX e
> jiwoochris/artex-global”*

Três dos quatro pedidos são o **mesmo programa**: o ARTEX, uma plataforma
autônoma de pentest com LLM (Go + Next.js, AGPL-3.0, 24 mil estrelas), e duas
cópias/edições dela. O quarto é o **Mickey**: teclado e mouse compartilhados
entre PCs, em Rust, GPL-3.0, com release assinada.

Nenhum dos dois é skill do JARVIS, então não entram em `catalogo.py` (que guarda
`SKILL.md`). Nasceu `ferramentas_fora.py`: ficha de programa de terceiro com
**veredito desta máquina**.

O caso que obrigou o módulo a existir: o ARTEX exige Docker, e o Docker Desktop
**recusa instalar** abaixo do build 19044. O Windows do dono é **14393**. Dizer
“instale o ARTEX” seria mandá-lo bater numa porta fechada — a ficha responde
`roda_aqui: false`, cita os dois números e oferece VM Linux, VirtualBox ou
atualizar o Windows.

E ficou registrada uma reincidência minha: a vírgula faltando no fim de um
`SkillDefinition` derrubou o arquivo **três vezes** (0.95.2, 0.95.5, 0.95.6).
`test_todo_o_registro_de_skills_compila` faz `ast.parse` antes de importar.

### 0.95.7 — “falta o driver” era palpite disfarçado de diagnóstico

> A varredura 1 leu o A34 inteiro. A varredura 4 disse *“o Windows vê um
> aparelho Samsung com nome genérico — é o driver que falta”*.

Driver não se desinstala sozinho, então uma das duas estava errada. `sem_driver_samsung()`
perguntava o **nome**: "USB Composite Device" com VID da Samsung já bastava para
acusar. Só que o mesmo celular aparece três vezes no Windows quando funciona —
`SAMSUNG Android ADB Interface`, `Dispositivo MTP USB` e o `USB Composite Device`
que agrupa os dois. Qualquer nome genérico disparava o alarme.

Entrou `sistema.diagnostico_do_driver()`: pergunta ao Windows e separa três casos
— **tem ADB** (não instale nada; é autorização), **só MTP** (aí sim o driver), e
**sem resposta** ("não consegui confirmar", sem acusar ninguém). A mensagem de
`_por_que_nao_apareceu` passou a usar o veredito em vez do palpite.

Junto, uma correção de privacidade que a própria tela do dono revelou: ele mandou
`RXCW400ZV3F` sem saber que é o serial do aparelho. O relatório em disco guarda
`aparelho-a76ffcbb1f` — SHA-256 truncado, estável para comparar, inútil para
identificar.

### 0.95.8 — não é o driver: `adb devices` soma cabo e rede

> A varredura 4 diz *“o Windows vê MTP e **não vê** a interface ADB — é o driver”*.
> A varredura 5 do mesmo aparelho, no mesmo PC, **leu tudo**.

A contradição se resolveu com uma pergunta que faltava, e ela tem duas partes.

**Parte 1 — “não vejo ADB” tem duas causas, e a ação é oposta.** O driver não estar
no PC (instalar resolve) é diferente de o **aparelho** não oferecer ADB — Depuração
USB desligada ou modo USB em “só carregar” (instalar 33 MB por cima não muda
nada). `sistema.driver_no_pc()` pergunta ao Windows pelo `pnputil /enum-drivers`
**sem precisar do celular conectado**: se o pacote da Samsung está no repositório,
a frase manda desbloquear a tela, religar a Depuração USB, conferir o modo USB e
trocar de porta — e diz, com todas as letras, que instalar de novo não resolve.

**Parte 2 — e a mais provável no caso dele: pode estar na rede.** O `adb devices`
não distingue cabo de rede; o serial de um aparelho em Depuração sem fio é
`IP:porta`. `anatomia.por_rede()` separa os dois pelo formato. Isso explica a
sequência inteira: uma varredura leu tudo (pela rede), a seguinte não viu nada no
cabo, e o driver nunca mudou.

A ordem virou parte do contrato: a pergunta de rede é a **primeira**, porque é a
mais barata e a mais decisiva — no primeiro código ela vinha depois da sonda do
Windows, e o retorno antecipado de “não consegui perguntar” pulava a checagem.

### 0.95.9 — depuração por Wi-Fi: o projeto sabia explicar, não sabia fazer

> *“pq q a gente nao faz depuraçao por wifi ne?”*

Desde a 0.92 o `celular.rede` descrevia as duas formas e dizia “não substitui o
cabo”. Descrever não resolveu nada: o dono passou cinco turnos com o aparelho
aparecendo e sumindo — e o sumiço era exatamente o que o Wi-Fi explica. Nasceu
`sem_fio.py`, que **executa**, nas duas formas que o `adb` tem:

| forma | exige | dura |
|---|---|---|
| `adb tcpip 5555` | cabo **uma vez** | até o aparelho reiniciar |
| Depuração sem fio (Android 11+) | pareamento com código de 6 dígitos | até sair da rede |

A regra do módulo é **não adivinhar**: o IP, a porta de pareamento e o código vêm
da tela do celular. Chutar qualquer um dos três significa conectar no aparelho
errado da casa — e o teste cobra isso (sem IP, `ligar` para e pede; endereço
inválido nem chega ao `adb`; nenhum `connect` às cegas). Ligar o modo rede muda
o `adbd` do aparelho, então exige `confirmado: true`.

> A vírgula faltando no `SkillDefinition` apareceu **quarta vez** (0.95.2, .5,
> .6, agora). O `test_todo_o_registro_de_skills_compila` da 0.95.6 pegou na
> hora — o teste que nasceu da reincidência fez o trabalho dele.

### 0.95.10 — “mas eu não preciso conectar o cabo” — e não precisava

> O print: **Depuração por Wi-Fi: Ativado**, `192.168.15.22:38625`, e
> `pc@DESKTOP-CKOQTOI` em **Dispositivos pareados**.

O pareamento **já existia**. Eu tinha escrito, na 0.95.9, que “o pareamento do
Android 11+ não precisa de cabo” e, no parágrafo seguinte, mandado o caminho do
`tcpip` — que exige. Pior: `plano_ligar()` tratava “sem cabo” como impossível e
devolvia `alternativa: depuracao-sem-fio`, como se a outra forma fosse um
consolo.

Entrou `sem_fio.descobrir()`: `adb mdns services` lista o que o aparelho anuncia
na rede, e o `adb connect` acontece **sem cabo e sem IP digitado**. O
`plano_ligar()` passou a reconhecer o caso pareado (`pode: true, sem_cabo: true`),
e a ação nova é `acao: "descobrir"`.

Detalhe que o teste cobra: serviço anunciado **sem endereço resolvido** é
descartado — mDNS em rede de visitante às vezes anuncia o nome e não resolve, e
transformar isso em `adb connect` daria erro confuso em vez da instrução certa.

## 0.95.11 — o roteador não bloqueia todo mundo, e a senha dele não é o caminho

A pergunta foi direta: *“o roteador bloquea todos? e se eu pegar o usuario e senha
no roteador e passar ate para o caso de eu pedir para q ele melhore minha internet
ou verificar dispositivos indesejaveis”*. Duas respostas, e as duas são de máquina,
não de opinião.

`sem_fio.mdns_funciona()` roda `adb mdns check` antes de dizer qualquer coisa. Se o
mDNS não funciona, ele nomeia as três causas na ordem em que acontecem em casa —
firewall do Windows na porta 5353/UDP (e o detalhe que pega todo mundo: rede
**pública** no Windows bloqueia, rede privada libera), isolamento de clientes do
roteador, rede de visitante — e devolve o caminho que sempre funciona: ler o
endereço na tela do celular e conectar por ele. Se o `adb` é antigo e nem tem o
subcomando, devolve `None`: ferramenta velha não é prova de rede bloqueada.

`casa.py` responde a segunda metade: **dispositivos indesejáveis se veem sem
senha**. `avaliar()` lê a tabela ARP, traduz o OUI em fabricante, chuta o tipo pelo
nome de host e cruza com os aparelhos que o dono declara seus. O contrato do teste
é o que importa: MAC com bit de local-admin (celular com privacidade de Wi-Fi) **não**
é intruso; sem lista de conhecidos o módulo diz que não dá para afirmar, em vez de
acusar. E `sobre_a_senha()` escreve a arquitetura em vez de guardar a senha: `.env`
é texto puro, todas as skills leem e o arquivo vai para o pendrive de backup — por
isso credencial de roteador não entra ali. O que a senha compraria (ver aparelho
desligado, trocar canal, bloquear) está listado junto do que não compraria.

Entraram `casa.rede` (skill 363) e três testes de mDNS. Suíte: **4409 passed**, com
as mesmas 6 falhas de ambiente.

## 0.95.12 — "descobre o celular na rede?" não era um código de seis dígitos

A pergunta era simples: *"eu uso o atualizar.bat e depois peço pro jarvis descobre
o celular na rede?"*. Rodei a frase pelo agente, não pelo ranking, e a resposta
foi esta:

```
Vou usar: codigo=descobre o celular na rede?. Responda "sim, pode" para eu seguir.
```

Três defeitos encadeados, e **nenhum** aparece num teste que só olha o ranking —
que estava certo (`celular.sem-fio`, 0.89):

1. `extrair_parametros` contava os campos de texto **antes** de descartar os que
   têm `default`. Com `codigo`/`ip`/`endereco` sobrando sozinhos na contagem, a
   frase inteira caía no primeiro deles.
2. `codigo` estava em `_CAMPOS_TEXTO` (trecho de código). Em `celular.sem-fio` é
   o código de 6 dígitos do pareamento; em `escritorio.erros`, o código de saída.
   Virou caso próprio, e o valor precisa ter dígito — foi assim que "descobre"
   quase virou código.
3. O enum só casava a palavra exata: `descobre` não escolhia `descobrir`, e a
   ação ficava no padrão. Agora a conjugação escolhe — com uma regra que o
   particípio não passa: **"conectados" descreve estado, "conecta" manda fazer**.

A mensagem de erro também mudou. `Parâmetros inválidos: codigo.` não dizia que o
valor passou de 12 caracteres; agora diz o campo, o motivo e que campo opcional
pode ficar de fora.

## O segundo achado: quem só lê a rede vencia toda frase empatada

Com o extrator consertado, "descobre o celular na rede" passou a cair em
`celular.rede` — a skill que só varre a tabela ARP e **não conecta nada**. A
causa não era a frase: era o desempate. Duas notas em 1.00 eram decididas pelo
id, e `celular.rede` < `celular.sem-fio`. Toda frase curta de celular
("pareia o celular", "status do celular") pedia confirmação para varrer a rede.

Três mudanças, cada uma com teste:

- **sinônimo não conta como termo forte** — "celular" → "aparelho" ajuda a achar,
  mas não pode encher a nota; antes duas palavras já saturavam;
- **bônus de nome exige o nome inteiro** — bastava "rede" no pedido para
  "Dispositivos na rede local (quem está no Wi-Fi)" levar +0.25;
- **o verbo do formulário vale evidência** — quem declara a ação `descobrir`/
  `conectar`/`parear` faz o pedido; skill de retrato não declara ação nenhuma.

10 frases reais ficam presas num teste só, porque essa é a parte que se quebra
em silêncio.

## O terceiro: o `.bat` não ligava o celular

`iniciar-jarvis.bat` ligava `JARVIS_HOST_ARRUMAR`, `JARVIS_HOST_REDE` e não
ligava `JARVIS_HOST_CELULAR`. Com o `.env` copiado do `.env.example`
(`=0`), a frase do dono morreria em "o controle do celular está desligado" — e a
mensagem mandava **digitar `set` no prompt**, que é exatamente o que ele já disse
que não quer fazer. O `.bat` agora liga; o `.env.example` publica `=1`; e as
mensagens apontam o arquivo de duplo clique em vez de um comando.

Suíte: **4419 passed**, com as mesmas 6 falhas de ambiente.

## 0.95.13 — "e agr?"

O print respondeu a pergunta anterior de um jeito que opinião nenhuma responde:

```
- ok: sim
- como: mdns
- serial: 192.168.15.22:42077
- nome: adb-RXCW400ZV3F-nuFm5
- sem_cabo: sim
```

Antes de comemorar, duas coisas no mesmo print: o chat mostrou
`autorizacao=_kf_9G...` na conversa, e a frase "como ta o celular" ia parar em
`celular.abrir-app`.

**O token.** A tela de confirmação listava todos os parâmetros, inclusive o de
autorização. Ele não muda o que vai rodar, e a resposta inteira fica no histórico
do chat — e no print que o dono manda. Saía da tela e do arquivo. Fora.

**A pergunta que viraria ação.** "Como ta o celular" é pergunta de estado. Ia
para `celular.abrir-app` (1.00, empatada com outras três) porque o desempate era
o id. Com o aparelho conectado, aquela skill **abriria um app** — o erro mais
caro deste projeto não é responder errado, é agir quando ninguém mandou.

A causa raiz é a mesma da 0.95.12, com outra roupa: **"celular" está no id das 18
skills de celular**, então vale 1.00 para todas e não distingue nada. A regra que
entrou:

- palavra que **toda a família** tem (o nome da família, no prefixo do id) vale
  pouco e nunca decide — mas conta como assunto, senão a skill some;
- frase-chave declarada pela skill ("como ta o celular", "o que tem no celular")
  casa por conteúdo, não por palavra solta — antes "como" e "ta" são palavras
  vazias e sumiam na tokenização;
- sinônimo em frase de uma palavra vale quase nada ("pareia o celular" dava o
  mesmo tanto a toda skill de celular por causa de "aparelho").

E um erro meu no caminho: a primeira versão chamava de "genérico" tudo que
aparecia na interseção das skills parecidas — e "planilha", que separa "Ler
planilha" de "Exportar planilha", virou genérico. `planilha do mes passado`
deixou de ter resposta. O teste existente pegou na hora; a regra ficou estreita:
genérico é o nome da família, nada além.

12 frases do dono medidas de ponta a ponta, e as que devolvem `nada` são skills
recusando por falta de campo — não roteamento errado.

Suíte: **4423 passed**, com as mesmas 6 falhas de ambiente.

## 0.95.14 — o print que se contradiz: "abri" e, dois minutos depois, "troque o cabo"

A sequência do dono, na mesma janela:

1. "descobre o celular na rede" → `ok: sim, com: mdns, serial: 192.168.15.22:42077`;
2. "espelha a tela do celular" → *"Abri o espelhamento — scrcpy.exe --turn-screen-off"*;
3. "celular.plano" → *"Aparelho em estado offline"* com trocar cabo, testar a porta
   USB, tentar o modo Download às cegas e procurar assistência técnica.

Três afirmações incompatíveis sobre o mesmo aparelho, e a mais cara é a terceira:
mandava o dono gastar dinheiro num aparelho que estava **no Wi-Fi, com a permissão
dada e a conexão feita minutos antes**.

**Por que o plano errou.** `offline` não tinha ramo próprio em `plano()`: caía no
`else`, que é o plano de *"nenhum aparelho aparece no adb"*. Só que `offline` é o
oposto — o adb **vê** o aparelho e a sessão caiu. E a causa mais comum, no Wi-Fi,
é a conexão ter caído, não o cabo ter quebrado. O plano agora pergunta **por onde**
antes de sugerir qualquer coisa: serial com `:` é rede, e a instrução é derrubar
as conexões antigas e descobrir de novo.

**Por que o espelhamento mentiu.** `espelhar()` abria o processo e devolvia
`"aberto": True` sem olhar. Um `scrcpy` que morre no primeiro segundo — porque não
achou aparelho, porque havia **duas** conexões com o mesmo serial (`descobrir`
rodou duas vezes, portas 42077 e 37887) — recebia a mesma resposta de um que
abriu. Agora ele mede antes, fixa o serial com `-s`, e quando há duas conexões
vivas diz o que fazer em vez de deixar o scrcpy falhar em silêncio.

**O que o teste novo varre.** Eram **seis** mensagens no projeto mandando o dono
digitar `set JARVIS_HOST_...=1` no prompt (e duas delas, quebradas por uma edição
minha na 0.95.12, diziam só "Acrescente `set `"). `set` no prompt **não sobrevive**
ao fechar a janela, então a instrução nem funcionava. Todas apontam o `.bat` de
duplo clique, e um teste percorre `server/*.py` para a frase não voltar.

Suíte: **4430 passed**, com as mesmas 6 falhas de ambiente.

## 0.95.15 — o "travou 2 minutos" que não era a atualização

O print: local 0.95.13, remota 0.95.14, **62 arquivos / 2,1 MB**, palco pronto em
`storage\atualizacao\0.95.14`; aí "aplica a atualização" → "sim, pode" → a tela
ficou em **"Procurando a skill certa 02:15 de 120s"** até "Passou do limite de
120 s". O dono cancelou e disse o que queria de verdade: *"fui tentar atualizar o
jarvis sem precisar fechar o servidor"*.

Medido antes de mexer: aplicar os 62 arquivos leva **0,01 s** (backup `True`,
zero recusados); o handler de `atualizacao.aplicar` só copia e responde, sem rede
e sem espera. Então o número na tela não era o servidor trabalhando — eram três
defeitos diferentes se somando:

1. **O rótulo mentia o limite.** `rotuloDoPedido()` só conhecia desfazer/arrumar/
   analisar; qualquer outra frase recebia `LIMITE_PADRAO_S = 120` e o rótulo
   genérico. A skill de baixar declara `timeout_seconds=600` e a de aplicar, 300.
   A tela avisava "passou do limite" enquanto o próprio servidor ainda considerava
   o pedido válido.
2. **As quatro skills de atualização estavam sem palavra-chave.** A frase do dono
   — "atualiza o jarvis sem fechar" — ia para `armazenamento.drive-app`; "atualiza
   o jarvis" ia para `acoes.estado`. Nenhuma das duas atualiza nada. O atalho
   determinístico (`_pedido_direto_de_atualizacao`) já resolvia a maior parte
   disso; o que estava no ranking era o resto.
3. **Não existia reinício sem fechar janela.** `aplicar()` terminava mandando
   "Feche a janela da API no X e rode iniciar-jarvis.bat", e o `atualizar.bat`
   repetia a mesma ordem no fim. `iniciar.py` roda com `reload=False`, então o
   processo em memória continua o antigo até alguém matá-lo — e no Windows é ele
   quem segura os arquivos `.py` abertos durante a cópia.

O que passou a existir:

- **Cópia tolerante.** Cada arquivo tem `try/except OSError` próprio. Um `.py`
  aberto pelo processo não derruba mais a cópia no meio (antes: metade aplicada,
  exceção para fora, nenhum relatório). O caminho entra em `falharam` com o
  motivo, e o resto é aplicado.
- **`reiniciar()`.** Confere pelo `/api/health` que quem responde é o JARVIS, só
  então procura o PID (`netstat -ano`), encerra, espera a porta liberar e sobe
  `iniciar.py --sem-atualizar` desacoplado. Três desfechos são distinguidos: não
  consegui encerrar (diz o motivo e dá o plano B), encerrei e não subi (o pior
  caso — porta livre, nada respondendo — dito com todas as letras), e reiniciado.
- **A skill ganhou `reiniciar: bool`**, e o `atualizar.bat` passou a chamar
  `--aplicar --sim --reiniciar`. O "Pronto. Agora: feche a janela no X" virou
  "a API já foi reiniciada sozinha — não feche janela nenhuma".

Suíte: **4439 passed** (as mesmas 6 falhas de ambiente). `test_atualizacao.py`
fechou em **65**.

## 0.95.16 — o comando que o JARVIS mandava colar e não sabia ler

O print tem três pedidos e três respostas vazias. `celular.sem-fio acao:
"desconectar"` → **"ok: sim, caminho: nenhum"**. Mesma coisa para `"descobrir"`.
E o espelhamento abriu **sem `-s`**, o que a 0.95.14 já tinha "corrigido".

A primeira pergunta era por que o dono digitou naquele formato. Porque **a
mensagem do JARVIS mandava**: `_passo()` listava
`celular.sem-fio  acao: "desconectar"` como o que fazer. E o chat não sabia ler
o próprio comando:

- `_escolher_enum` procurava `" desconectar "` com espaço dos dois lados, mas a
  aspa colada na palavra impedia o casamento — a ação caía no padrão `estado`;
- sem `acao` escolhida, o verbo sobrava e caía em `ip=desconectar`, porque
  `ip` é campo de texto livre sem default. A skill então "desconectava" um
  endereço que não existe e respondia `{"ok": true, "desconectados": []}`.

Ou seja: a instrução era ilegível para quem a emitia, e o resultado parecia
sucesso. Pior que errar é errar dizendo "ok".

O que mudou:

- **Aspas não atrapalham mais o enum.** `re.sub(r'["“”\'‘’]', " ")` antes de comparar.
- **`ip`/`endereco`/`host` só aceitam endereço de verdade** — IPv4 (com porta
  opcional) ou `localhost`. Palavra solta não é endereço.
- **Sinônimo de verbo para o enum** (`_SINONIMOS_DE_ACAO`): "derruba as conexões
  antigas" é `desconectar`, "acha o celular" é `descobrir`. Só vale quando uma
  opção casa — empate continua sem escolha, para não sortear ação com efeito.
- **`porta` e `codigo` não roubam mais pedaços do IP**: `192.168.15.22:37887`
  dava `porta=192.168` e `codigo=37887`.
- **Nenhuma mensagem manda colar comando.** As 4 instruções viraram frases de
  gente ("desconecta o celular do wifi", "descobre o celular de novo"), e um
  teste percorre `server/*.py` para a forma não voltar.

E o `-s` que sumiu: `espelhar()` estava certo desde a 0.95.14, mas o handler da
skill chamava `espelhar(gravar=..., desligar_painel=...)` **sem `rodar`**. Sem
`rodar` a função não mede (`medido = {"aparelhos": None}`), `bons` fica vazio, e
o scrcpy abre sem `-s`. A correção existia e não estava ligada em nada — o teste
novo passa pelo caminho real (registro → handler → função).

De passagem: `conferir-versao.bat` e `teclado-pelo-pc.bat` estavam carimbados
0.95.14 (a 0.95.15 bumpou os canônicos e esqueceu os `.bat`), e o `web-dist` foi
recompilado — o carimbo embutido ainda era 0.95.14, então a correção do rótulo de
atualização de ontem nunca chegou ao navegador do dono.

Suíte: **4452 passed** (6 falhas de ambiente; a 7ª era o carimbo do `web-dist`,
resolvida recompilando).

## 0.95.17 — "ficar conectado" não existe, mas "sumir e não voltar" também não devia

Duas perguntas do dono, na mesma linha de raciocínio: *"como eu tenho que pedir
para o jarvis conectar no meu celular e ficar conectado para eu poder fazer os
testes, como o espelhamento?"* e, logo depois, *"ao trocar de IP, com a tela
apagada não tem como evitar isso?"*

Ele tinha entendido o problema melhor do que eu: **a conexão cai por três
motivos** — reinício do aparelho (o `tcpip` volta ao padrão no boot), troca de IP
(DHCP) e tela apagada (economia de bateria derruba a sessão). A pergunta certa
não era "como ficar conectado", era "dá para evitar?".

### O que não dá

Nada disso se resolve por software do lado do PC. O `adbd` do Android é quem
fecha a sessão; o PC não tem como mantê-la aberta à força. Prometer "vai ficar
conectado" seria mentira — e mentira que só aparece quando ele tenta espelhar e
não funciona. Por isso a resposta agora começa pela verdade (`DURACAO`, em
`sem_fio.py`), em vez de deixar o dono descobrir sozinho.

### O que dá — e estava faltando

**1. O IP não precisa ser digitado.** `conectar()` sem endereço respondia
`"“” não é IP:PORTA"`. O IP muda por DHCP, ele não sabe qual é, e **o endereço
nem precisa existir na conversa**: o `adb` acha o aparelho pareado pelo mDNS
(`adb mdns services`). O programa mandava o dono fazer, à mão, exatamente o que
ele já sabia fazer sozinho. Agora `conectar()` sem endereço chama `descobrir()`;
com endereço digitado continua usando o que foi digitado (há teste para os dois).

**2. Queda não é ordem de derrubar.** "O celular caiu de novo", "o celular
desconectou", "quero deixar o celular sempre conectado" caíam em `sugerir` —
o JARVIS desconversando, sem skill e sem passo. A ação nova `reconectar` atende
as três: se já está conectado, não mexe em nada e diz isso; se caiu, descobre e
volta. E o vocabulário foi separado de propósito — `reconectar` fica com as
palavras de **queda** ("caiu", "desconectou", "ficar conectado"), `desconectar`
com as de **ordem** ("derruba", "desliga"). Se as duas listas se cruzarem, o
JARVIS desliga o aparelho de quem pediu para religar; há teste prendendo as duas
direções.

**3. O espelhamento tenta reconectar antes de desistir.** Antes, com a conexão
caída, ele parava em "não há aparelho". Agora tenta `descobrir()` uma vez (sem
laço — se a rede não responde, insistir só faz esperar), e quando funciona diz
"A conexão tinha caído e eu reconectei sozinho". Quando não funciona, a mensagem
traz o motivo real que o adb devolveu, em vez de engolir.

### O que o dono faz, na prática

`celular.sem-fio acao: "reconectar"` — ou, em português, "reconecta o celular",
"o celular caiu de novo", "quero deixar o celular sempre conectado". Depois disso
o espelhamento já funciona, e o próprio espelhamento se defende se a conexão
tiver caído de novo.

Suíte: **4459 passed** (6 falhas de ambiente).

## 0.95.18 — a tela apagada que apagou o próprio espelhamento

O dono fechou o diagnóstico antes de mim: *"quando pedi para espelhar meu celular
parou e apagou a tela; por consequência da tela apagada o jarvis foi
desconectado"*. Estava certo, e o comando estava no print:

```
scrcpy.exe -s 192.168.15.22:35461 --turn-screen-off
```

`--turn-screen-off` faz duas coisas: apaga o painel do aparelho e mantém a
imagem na janela do PC. **Não** faz a terceira, que era a que faltava: impedir o
aparelho de dormir. Apagar a tela e ficar acordado são flags diferentes, e no
Android dormindo é o Wi-Fi que solta a sessão do `adb` — a janela morre porque
quem morreu foi a conexão. A documentação do scrcpy diz o mesmo em uma linha
("keep the phone awake with `--stay-awake`") e resume o caso Wi-Fi em quatro
palavras: *drops when phones sleep*.

Agora `--stay-awake` entra **sempre**, com ou sem `--turn-screen-off`: dormir
derruba a conexão nos dois casos. E a resposta diz o que o espelhamento passou a
garantir, em vez de pedir ao dono que adivinhe.

### A porta que mudava sozinha

O print tem outra pista que passaria batida: `:35461` às 23:52 e `:45727` às
23:54 — mesmo aparelho, porta diferente, dois minutos de intervalo. Cada
`descobrir` conectava de novo, e o `adb` **acumula** conexões: o aparelho passa a
aparecer em várias entradas, e o scrcpy escolhe uma sem saber qual está viva.
Duas correções:

- se já existe uma sessão `device` por rede, **ela serve** — `descobrir` devolve
  a existente em vez de abrir outra (`como: "ja_conectado"`);
- conexão `offline` do mesmo aparelho é **lixo**: é desconectada antes de
  procurar, senão ocupa entrada e pode ser a escolhida pelo scrcpy.

Suíte: **4472 passed** (6 falhas de ambiente).

## 0.95.19 — "aplicada no disco" e o código velho na memória

O dono aplicou a 0.95.18 às 00:13 — e às 00:20 o espelhamento ainda saiu **sem**
`--stay-awake`, a mesma tela apagando de antes. O comando certo estava no disco e
errado na memória, e a linha do tempo do print prova:

```
00:13  "Atualização 0.95.18 aplicada no disco. 8 arquivo(s) substituído(s)."
       "...para valer: atualizar.bat ou o botão Reiniciar"
00:20  scrcpy ... --turn-screen-off          <-- sem --stay-awake
```

O defeito não é a cópia: é **eu ter tratado reiniciar como um passo do dono**. Ele
já disse que não quer nada manual; a resposta que eu dei ("para valer, rode...")
transfere para ele a decisão de quando o programa passa a valer — e ele, com
razão, aplicou e continuou usando. Pior: o nome da skill é **"Aplicar e
reiniciar"**, e o padrão era não reiniciar.

Agora `reiniciar` é `True` por padrão. Aplicar aplica, reinicia e responde com o
que passou a valer. Quando o reinício não completar, a mensagem diz
**"Isto ainda não está valendo"** e o porquê — em vez de "aplicada", que parece
concluído e não é.

### A raiz que o print repetiu três vezes

O mesmo print tem três frases que foram para a skill errada:
"fecha o com.dti.telefonica no celular" → `armazenamento.drive-app` (o **Drive do
Google**); a skill pediu só `acao=fechar`, o dono confirmou e recebeu "Nome de
pacote inválido". A causa é estrutural: **316 das 363 skills não têm palavra-chave
nenhuma** e competem só por descrição.

Não dá para inventar 316 listas sem inventar erro. O que entrou foi o caso
inequívoco e o teste que o prende: **nome com dois pontos e minúsculas é pacote de
Android** (`com.dti.telefonica`), não app do PC — o extrator reconhece antes do
ranking, e as duas skills ganharam keywords. No caminho, duas keywords que eu
tinha escrito por analogia ("no celular", "do celular") roubaram "o que tem no
celular" e "como ta o celular" — o teste de estado pegou e elas saíram.

Suíte: **4479 passed** (6 falhas de ambiente).

## 0.96.0 — a lista de melhorias, separada em três naturezas

O dono mandou uma lista grande: X-OSINT, skill de professor para aprender a
programar, freeCodeCamp, Frontend Mentor, TryHackMe, VS Code, git+GitHub,
DevTools, Kafka, hack ético com laboratório (VirtualBox + Kali + Metasploitable),
tecnólogo em Segurança da Informação, concursos PC/CBM/Guarda Municipal,
public-apis, Cisco, IBM e AWS.

Antes de escrever skill, a lista foi separada — e é isso que este registro
guarda, porque a separação é a decisão:

- **o que dá para executar** (tem estado, tem medida, tem passo): professor,
  laboratório, VS Code, git, DevTools;
- **o que é só um link**: freeCodeCamp, Frontend Mentor, TryHackMe, public-apis,
  Cisco, IBM, AWS. Sete skills novas para abrir sete sites piorariam exatamente o
  problema que a 0.95.19 mediu (**316 de 363 skills sem palavra-chave**). Entraram
  como `recursos` **dentro** da trilha certa;
- **o que não se faz no escuro**: X-OSINT e "ensinar hack ético".

### X-OSINT virou o oposto de OSINT

Ele respondeu à pergunta escolhendo *"ver a MINHA exposição"* — alvo sou eu. Isso
muda o módulo inteiro, e a diferença é a única que importa aqui:
`privacidade.exposicao` **não consulta serviço externo**. Todo site de "veja se
seu e-mail vazou" recebe o e-mail digitado; consultar por ele seria entregar o
dado a um terceiro para protegê-lo de terceiros. O módulo monta o roteiro, diz o
que olhar, e `consultar()` **recusa CPF e senha** por código — CPF é dado
sensível por lei, e senha não se testa em site nenhum.

### O laboratório mede antes de prometer

Palavras dele: *"antes ele verifica se o PC e os sistemas vão rodar; se não, a
gente sobe um site fake para fazer testes"*. `estudo.laboratorio` mede RAM, disco
livre, núcleos e se o VT-x está ligado na BIOS, e decide entre VM e laboratório
web. Para o PC dele — **7,3 GB de RAM**, medido na varredura — o veredito é
**web**: duas VMs mais Windows não "rodam devagar", congelam. Sem medida, `da` é
`None`; nunca "deve funcionar". E `eh_alvo_de_treino()` recusa qualquer endereço
fora da rede privada.

### O professor é trilha, não aula

Ele pediu *"como um jogo interativo"*. A unidade não é aula, é **missão**:
pergunta, retorno imediato, e erro vira o que revisar — não nota baixa. O motor
de repetição espaçada (SM-2) já existia no `estudo.py`; o que faltava era **o que
estudar e em que ordem**, que é o que a trilha entrega, com o porquê de cada passo
vir antes do seguinte.

### Dois atalhos que roubavam as frases novas

`_RE_PC_CONFIG` pegava *"meu pc aguenta o laboratório?"* pelo "meu pc" e mandava
para `instalador.maquina`. E `missão` é palavra da **família** (as duas skills de
missão a têm): empate em 1.00, desempate alfabético, e o dono pedia exercício e
recebia correção. O segundo só se resolve com atalho determinístico pelo verbo —
pedir (me dá, quero, próxima) × resultado (acertei, errei) —, que é o mesmo
recurso usado em atualização desde a 0.95.15.

Suíte: **4505 passed** (6 falhas de ambiente).

## 0.98.0 — a lista de aparelhos, e o `ok: não` que culpava a rede

O dono pediu a lista de parâmetros da conexão, mandou conectar, e recebeu
`ok: não`. Depois pediu o que resolve o problema de verdade: *"faça ele listar
quais aparelhos estão conectados na rede/roteador para eu poder escolher e mexer
no celular e vice-versa, com a depuração por Wi-Fi ligada, que é o caso do meu
celular"*.

**Por que o `ok: não` mentia.** Nada de permissão, senha ou token. `descobrir`
chama `_servicos_mdns`, que faz `try: adb = _adb() except: return []` — o erro
"o adb não está instalado" era **engolido** e virava lista vazia. A resposta
então era a de rede vazia: confira o pareamento, o firewall, o roteador. Três
caminhos, e o problema era o quarto. Agora, quando o `adb` falta, a resposta diz
`falta: o adb (platform-tools)` e manda para `celular.preparar`.

**A lista de parâmetros que ele recebeu não era a da skill.** `sem_cabo`,
`como`, `serial` e `nome` são campos de retorno; o `Input` tem `acao`, `ip`,
`porta`, `endereco`, `codigo`, `confirmado` — e agora `escolha`.

**A porta não é 5555.** A varredura do `celular.rede` sonda portas fixas e
marca a 5555 como "adb sem fio". Isso vale para `adb tcpip 5555`. Na Depuração
por Wi-Fi o Android **sorteia a porta** (`192.168.15.22:45513`, e outra a cada
pareamento) e a anuncia por mDNS — é por isso que o celular do dono estava na
rede e não aparecia na lista. Quem acha é `adb mdns services`, e é ele que
alimenta a lista nova.

**`reconectar` nunca funcionou.** Ele lia `estado()["aparelhos"]`; a chave real
é `conectados`. `em_rede` era sempre vazia, então com o celular já conectado
ele não dizia "já está" — caía no mDNS e abria outra sessão.

**`acao: listar`.** Duas listas de propósito: `conectados` (o adb já fala com
eles — `pronto: true`, escolher é usar na hora) e `na_rede` (os vizinhos do
roteador: TV, impressora, este PC — para reconhecer o aparelho pelo nome/MAC).
Cada item traz o `serial` que se diz de volta, e o campo `escolha` aceita esse
serial direto: nada de digitar IP que muda a cada DHCP. Aparelho **anunciado**
pelo mDNS vem com `pronto: false` — anunciar não é conectar, e prometer o que
não existe é o erro que esta versão conserta.

**A volta do espelhamento.** `tela_pc.py` captura a tela do PC e serve a imagem
ao navegador do celular — o `scrcpy` mostra o Android no PC, não o contrário.
É foto sob demanda, não vídeo. A rota exige o token do host: o celular não vem
de `127.0.0.1`, então o modo dono não se aplica ali, e a tela do PC mostra
senha, extrato e conversa. **401** sem token, e um teste prova as duas metades
(sem token e com token), porque o 404 de rota inexistente "passava" sem provar
nada.

## 0.99.8 — o JARVIS que procura (e o `confirmado` no lugar errado)

### Primeiro: por que o Conectar falhou de novo

O dono perguntou *"vc o atualizou? pq ainda deu os mesmos problemas"* — e estava
certo em perguntar. O erro era meu e estava na chamada:

```js
executeSkill('celular.sem-fio', { acao: 'conectar', endereco: serial, confirmado: true })
```

O `confirmado` ia **dentro dos parâmetros**. O servidor o lê em argumento
separado (`payload.confirmed`), então recebia `false` e recusava sempre com
`CONFIRMATION_REQUIRED`. Duas versões seguidas com o mesmo defeito, porque eu
testei o servidor (que estava certo) e não a chamada. Medido agora no
`TestClient`: o payload antigo recusa; o novo chega ao `adb`.

### Depois: procurar o dono

Pedido: *"me avise sozinho (te procura de manhã, me cutuca no prazo) e uma tela
de panorama"*.

O que existia era um `setInterval` **dentro do navegador**: aba fechada, nada
acontece. Um assistente que só existe quando chamado é uma tela, não um
assistente.

`server/vigia.py` põe o laço no servidor, de minuto em minuto:

- **estado em disco** (`vigia.json`): reiniciar a API não repete o que já foi
  avisado — um `set` em memória daria o mesmo aviso três vezes numa tarde;
- **fila em disco** (`avisos.json`): quem abre a tela à noite encontra o aviso da
  manhã esperando;
- **"bom dia" uma vez por dia**, entre 7h e 11h — quem liga ao meio-dia não
  recebe o resumo da manhã como se fosse cedo;
- **poda de 7 dias**: sem ela o arquivo cresce para sempre.

A tela **Panorama** mostra o que ele achou e a leitura do dia. As rotas são
`/api/vigia/avisos`, `/avisos/lidos` e `/panorama`.

Suíte: **4609 passed** (8 skipped, 6 falhas de ambiente).

## 0.99.7 — "conectado" que não conectava

O aparelho **apareceu** na lista (`adb-RXCW400ZV3F-nuFml5`,
192.168.15.22:34179). A lista funcionou. O clique em Conectar, não.

**`connected to` não é estar conectado.** O `adb connect` responde
`connected to IP:PORTA` mesmo quando o aparelho fica `offline` em `adb devices`
— o TCP abriu e a autorização não passou. O código tratava a frase como sucesso
e devolvia `ok: True` com `conectados: []`. Na tela: o botão voltava ao normal,
nada conectava, e não havia o que ler. Agora quem decide é o `adb devices`:
`device` é sucesso; `offline`/`unauthorized` é falha com a razão e o que fazer.

**Um teste protegia o defeito.** `test_conectar_sem_porta_usa_5555` exigia
`ok: True` com `aparelhos_conectados` sempre vazio — isto é, exigia que
"connected to" bastasse. Corrigido junto.

**O QR pareou e o JARVIS culpou o diálogo.** O anúncio `_adb-tls-pairing` só
existe enquanto o diálogo do QR está na tela, e o celular o fecha **porque** o
pareamento deu certo. O `pareou` então respondia "confirme que o diálogo está
aberto" — mandando repetir o que já tinha valido. Agora, sem anúncio de
pareamento, ele procura o de **conexão**, conecta e devolve `etapa: conectado`.

**E havia um erro de porta.** O `fechar_pareamento` pegava o primeiro anúncio
mDNS que aparecesse. O de conexão passado ao `adb pair` falha **sempre**, com a
senha certa: o Android usa portas diferentes para parear e para conectar.

Suíte: **4596 passed** (8 skipped, 6 falhas de ambiente).

## 0.99.6 — a tela do celular: QR que não saía e lista que não existia

Duas queixas na mesma tela, e a primeira explica a segunda.

**"nao gerou nenhum qr code".** A aba mostrava, em vermelho, *"Confirme a
gravação antes de executar esta skill"*. `celular.sem-fio` é uma skill só com 11
ações, e estava marcada `requires_confirmation=True` inteira. Gerar QR não grava
nada — mas o botão pedia confirmação de uma gravação que não existe, e o QR
nunca aparecia. Agora a skill declara `acoes_que_confirmam`: `ligar`,
`conectar`, `parear` e `desconectar` pedem; `qrcode`, `listar` e `explicar`
passam direto. A tela e o servidor usam a mesma regra (`precisa_confirmar`).

**"igual à do bluetooth".** O QR era o único caminho, e ele exige ir ao celular
e escanear. A aba agora lista os aparelhos como o Bluetooth do Windows: procurar,
o aparelho aparece com nome e `serial`, e o botão **Conectar** fecha — sem IP e
sem código. O QR continua, recolhido em "o celular não aparece na lista", porque
é exatamente para isso que ele serve.

**Um terceiro, achado no caminho.** Pedir o QR *pelo chat* também falhava:
"qr de pareamento" conjugava com `parear`, e o agente tentava parear de verdade —
que exige código e serviço. Sinônimo específico de QR agora vem antes da
conjugação, porque "qrcode" é o que a frase pede.

Medido no servidor vivo: `qrcode` devolve 200 e um PNG de 921 bytes que é lido
como QR; `conectar` sem confirmação devolve `CONFIRMATION_REQUIRED`.

Suíte: **4590 passed** (8 skipped, 6 falhas de ambiente).

## 0.99.5 — a lista que não chegou (e a que não existia)

O dono rodou "listar aparelhos" e recebeu:

```
ok: sim
- pc: 192.168.15.8
- rede: 192.168.15.0/24
- como_escolher: Diga o `serial` que aparece na lista...
```

Nenhum aparelho — e o convite para dizer um serial que não estava lá.

**Causa 1, exibição.** `formatar_resultado` monta os escalares no fim e pula
string com mais de 160 caracteres. O `resumo` do `sem_fio.listar` tem ~300 e é
ele que explica o que falta; as listas `conectados`/`na_rede` são listas de
dicionário, que aquele laço nem olha. Sobraram `ok`, `pc`, `rede` e
`como_escolher`.

**Causa 2, medição.** O `resumo` que ninguém viu dizia "nenhum aparelho de adb
apareceu". O `listar` roda `adb mdns services`, e veio vazio: o A34 não está
anunciando a Depuração sem fio. Anunciar é coisa que o aparelho **para** de
fazer quando o Wi-Fi dorme ou ele reinicia.

Corrigido: `_formatar_celular` mostra o resumo e o `serial` de cada aparelho, e
não convida a escolher quando não há nada para escolher.

Suíte: **4586 passed** (8 skipped, 6 falhas de ambiente).

## 0.99.4 — a árvore ficou mista e não havia como voltar

Duas mensagens, um dono sem saída:

```
A atualização não veio inteira — seguindo com a versão atual. (o download não fechou)
ImportError: cannot import name 'LeanError' from 'server.lean'
```

A primeira não diz nada: "o download não fechou" é o `or` do `--auto` quando o
palco falha — e `preparar()` voltava **sem** o campo `motivo`, então a lista
`falhas` (que tem arquivo e causa) era descartada. Ele não podia saber o que
quebrou nem tentar de novo só aquilo.

A segunda é o resultado: `skill_registry.py` novo importando `LeanError` de um
`lean.py` velho. A árvore ficou pela metade e o JARVIS não subiu.

**Não existia volta.** O `aplicar()` grava `atualizacao/backup-<carimbo>` antes de
substituir — e nada lia aquilo nunca. Backup que ninguém restaura não é backup.

**O que entrou.**

- `preparar()` devolve `motivo` nominal: `web-dist/assets/index.js: ConnectError
  (e mais 3)`. O terminal passa a dizer o arquivo e a razão.
- `conferir_arvore()`: pergunta ao `ast` se cada `from .X import nome` tem `nome`
  definido em `X`. Não importa o projeto (efeito colateral), e pega o caso exato
  do `LeanError`. Medido: na árvore boa dá `ok`, e com o `lean.py` sem a classe
  acusa `skill_registry.py pede LeanError de lean.py`.
- `desfazer()`: restaura o backup mais novo, só o que o manifesto gerencia.
- `iniciar.py`: depois de atualizar, confere. Árvore que não fecha → volta o
  backup sozinho, antes de a API tentar subir.

Suíte: **4584 passed** (8 skipped, 6 falhas de ambiente do sandbox).

## 0.99.3 — o delta funcionou; o `reiniciar` não existia ainda

O `.bat` do dono mostrou as duas coisas ao mesmo tempo:

```
Versão nova: 0.99.2 (a sua é 0.99.1). 15 arquivo(s), 673 KB — em vez do zip inteiro.
Aplicando (com backup do que for substituído)...
Falhou: NameError: name 'reiniciar' is not defined
```

A **primeira linha era a boa notícia**: o delta da 0.99.1 funcionou — 15 arquivos,
não 726. A segunda era um defeito meu, e o pior tipo: só aparecia no caminho do
`.bat`.

**A causa.** O bloco `if __name__ == "__main__":` estava na linha 999; `def
reiniciar` na 1048. Rodando como módulo
(`python -m server.atualizacao --aplicar --reiniciar`), o Python executa `_cli()`
antes de chegar na definição — e `_cli()` chama `reiniciar()`. Importado, o
módulo carrega inteiro e funciona: por isso nenhum teste meu pegou. O dono usa
**só** o caminho do `.bat`.

**O agravante.** O erro vinha **depois** de os arquivos serem aplicados. Do lado
dele, parecia que a atualização tinha falhado — e tinha, mas na última linha, com
o código novo já no disco. O `.bat` então caiu no zip inteiro: 726 arquivos por
cima de 15 que já estavam certos.

**A régua.** O teste novo roda o módulo **em outro processo** com
`runpy.run_module(..., run_name="__main__")` — a diferença que o teste antigo não
fazia. E uma checagem textual recusa código top-level depois do bloco de entrada,
para o próximo caso não depender de alguém notar. Varri `server/`: é o único
módulo com esse defeito.

Suíte: **4570 passed** (8 skipped, 6 falhas de ambiente do sandbox).

## 0.99.2 — `Permission denied` não era permissão

O dono: *"A skill “Baixar adb e scrcpy” recusou o pedido: [Errno 13] Permission
denied: 'D:\JARVIS\storage\ferramentas\platform-tools\adb.exe'"*.

A leitura óbvia — "a pasta está sem permissão" — é a errada. No Windows, **arquivo
em uso devolve o mesmo erro**, e o `adb.exe` é segurado pelo próprio servidor do
adb (porta 5037) que uma tentativa anterior deixou rodando. A mensagem mandava o
dono para um problema que ele não tinha.

**O segundo caso era pior.** O código abria `open(alvo, "wb")`, que **trunca antes
de escrever**. Uma tentativa interrompida deixava um `adb.exe` pela metade — e a
próxima tentativa falhava igual, para sempre, porque o arquivo já existia
truncado. O erro se repetia sem que nada tivesse mudado.

**Três correções, na ordem em que resolvem.** Escrever ao lado e **trocar**
(`os.replace`): arquivo travado nunca fica pela metade, e original íntegro
sobrevive a falha. Continuar com os outros arquivos mesmo se um falhar. E, se
ainda houver travado, **dizer o que solta**: fechar o JARVIS, `adb kill-server`,
repetir — em vez de devolver o `Errno 13` cru.

**E a pergunta que devia ter vindo antes:** o `adb` que já está no disco
funciona? Baixar 90 MB por cima de uma instalação boa é trabalho que pode falhar
por rede lenta e por arquivo travado. `preparar` agora roda `adb version` — se
responde, não baixa nada. Presença não é funcionamento: `adb.exe` truncado existe
e não roda, e esse conta como quebrado.

Suíte: **4568 passed**.

## 0.99.1 — o updater baixava tudo porque o `raw` estava morto

O dono: *"ta dando erro na atualização, ta demorando muito, ele ta baixando
arquivos todos em vez de só os que foram alterados"*. O manifesto existe
exatamente para isso, então o sintoma apontava para uma rota quebrada — e
estava.

**A medição.** `raw.githubusercontent.com` devolveu **000** (conexão derrubada)
neste ambiente enquanto `api.github.com` respondeu **200** com o mesmo arquivo
(469 bytes, conteúdo idêntico). Não é hipótese: o próprio projeto já registrava
esse bloqueio na sonda de 0.95.14.

**O defeito em duas camadas.** A primeira é a óbvia: `preparar` montava
`{base}/{caminho}` — só `raw`. Quando ele cai, **todo** arquivo falha, e o
`.bat` cai no `codeload`: o zip inteiro, 3,5 MB e ~460 arquivos, para trocar 5.
A segunda é pior e menos visível: `_buscar_manifesto` **também** vinha do `raw`,
então a checagem desistia antes de tentar arquivo nenhum. O sintoma "baixa tudo"
era, na verdade, "não consegue nem comparar".

**A correção.** A API do GitHub entrega arquivo por arquivo com
`Accept: application/vnd.github.raw`, no mesmo endpoint de conteúdo. Ela entra
como plano B em `_buscar_manifesto` e em `preparar` — sempre **antes** do zip.
O `sha256` do manifesto continua sendo a régua: rota alternativa que entrega
outra coisa é recusada igual. Um teste troca o conteúdo da API e confirma que o
arquivo malicioso não passa.

**E a camada do PC.** O dono pediu confiança na rede de casa para o passo
"abrir algo no PC pelo celular". `JARVIS_HOST_PC=1` entrou no
`iniciar-jarvis.bat` (com `=0` no `.env` para desligar). A confirmação continua
em cada pedido: quem alcança a API na rede abre programa, mas não abre sozinho.

Suíte: **4561 passed**.

## 0.99.0 — desligar é software; ligar é firmware

O dono perguntou se dá para ligar e desligar o PC pela BIOS. A resposta começou
por separar três coisas que parecem uma:

**Desligar** é software puro (`shutdown /s`). **Acordar** não pode ser pedido ao
JARVIS: ele roda *dentro* do PC — desligado, ele não existe. A ordem tem de vir
de fora. **A BIOS não tem API**: a UEFI roda antes do sistema, sem rede, sem
serviço, sem porta. Só leitura do que ela decidiu.

**A recomendação técnica que o dono não pediu, mas precisa.** Ele quer ligar a
qualquer momento, e o PC está no cabo — então os dois caminhos existem. Mas eles
não são equivalentes:

- **S4 (hibernar)** — o Windows **arma** a placa de rede e o firmware guarda o
  pedido. Acorda no horário sempre, e por rede na maioria das máquinas.
- **S5 (desligado)** — o Windows **não arma nada**. Só a BIOS pode acordar, e
  isso não é universal entre placas.

Por isso a skill recomenda hibernar. É o caminho que não depende de sorte de
firmware — e a memória volta como estava.

**Medir antes de prometer.** `pc.energia` começa por `diagnostico`: a placa é
cabo ou Wi-Fi, qual é o MAC, a opção de pacote mágico está ligada, e o Fast
Startup está ativo. Wi-Fi quase nunca acorda o PC do S5, e Fast Startup faz
"desligar" hibernar o kernel sem armar a placa — as duas causas nº 1 de "não
funciona". Sem medição, o veredito do WoL é `None`, **nunca `True`**: dizer "eu
ligo para você" sem base deixa o dono com o PC desligado e sem ninguém para
contestar.

**Desligar pede confirmação e dá 60s.** Sem `confirmado`, a ação só devolve o
plano. Depois de desligar não há como desfazer por chat — o chat vai junto.

Suíte: **4557 passed** (6 falhas de ambiente, as mesmas no commit base).

## 0.98.2 — o QR que o Android desenhou, e a armadilha do `WIFI:`

O dono perguntou: *"não tem como o JARVIS gerar o QR code para mim ler e fazer o
pareamento?"* Tem, e é o caminho oficial: o PC sorteia um nome de serviço e uma
senha e publica `WIFI:T:ADB;S:<servico>;P:<senha>;;`. O dono abre **Depuração
sem fio → Parear dispositivo com QR code**, aponta a câmera, e o aparelho **se
anuncia** por mDNS. O `adb pair` então usa o endereço que veio **do anúncio do
celular** — o oposto do defeito da 0.98.0, em que a IA externa inventou um
endereço e o pareamento nunca abriu.

**A armadilha.** O formato começa com `WIFI:` porque é o do Android Studio, mas
a câmera do sistema e o Google Lens leem isso como **"entrar nesta rede"**:
derrubam o Wi-Fi de casa e salvam uma rede falsa com o nome do serviço. O QR só
vale escaneado de dentro do diálogo de pareamento. O aviso viaja **junto** com o
QR em todos os caminhos: separá-lo seria entregar a armadilha.

**Sem dependência nova.** A atualização do projeto roda `pip install` quando
`requirements.txt` muda; se o download falhar, a API não sobe. Um QR de 150
bytes não vale arriscar o programa inteiro, então o encoder é próprio — e
**errou nove vezes**: tabela de blocos, capacidade em bytes × codewords, as duas
cópias do formato, o alinhamento 7x7, a sincronização em `(6,8)`. Nenhum erro
aparecia na tela: um QR errado não avisa, o celular só não lê. Todos foram
achados **comparando com o gabarito** (`qrcode` como referência, `OpenCV`
decodificando o PNG de volta), e é isso que o teste passou a exigir.

**Não no chat.** A aba **Máquina → Celular** mostra o QR. O chat renderiza
texto, e um QR dentro de um bloco de texto não é escaneável — o dono confirmou
que usa o JARVIS no PC e vai para o celular depois, então o QR nasce na tela
grande. O caminho do código de seis dígitos continua valendo para quando ele
estiver no celular.

**A senha.** O pareamento em andamento fica em `storage/celular/` com `0600` e
é apagado assim que pareia. `pareou?` usa o que está guardado: o dono não repete
serviço nem senha. A rota `/api/celular/qr.png` exige o token do host — o QR
carrega a senha, e no celular a requisição não vem de `127.0.0.1`.

Suíte: **4536 passed**, 8 skipped (2 pulados são o encoder comparado à
referência e o PNG decodificado: rodam onde as bibliotecas existem).

## 0.98.1 — a lista que não apareceu, e o pareamento que não abriu

O dono pediu *"lista os aparelhos da rede"*, recebeu `ok: sim` e **nenhum
aparelho**. Três defeitos meus, em ordem de gravidade:

**1. A lista existia e não foi mostrada.** Ela vinha em `conectados`, um array —
e a conversa executou pela **IA externa**, que repassa texto e deixa arrays no
caminho. Ele leu *"Achei aparelho(s) na rede"* e não viu nenhum: um resumo que
anuncia sem mostrar é pior que não listar, porque não há o que escolher. A lista
agora vai **dentro do `resumo`**, linha por linha, e um teste cobra o serial no
texto — não no array.

**2. O tipo do anúncio mDNS era descartado.** O Android publica **duas portas
separadas**: uma para conectar (`_adb-tls-connect`) e outra para parear
(`_adb-tls-pairing`), que só abre enquanto o diálogo do código está na tela. O
código cortava o nome do serviço antes de olhar a marca, então **todo** anúncio
virava "conexao". Resultado: o código de seis dígitos foi gasto numa porta que
não pareia, o `adb pair` falhou e o celular **não mostrou diálogo**. A lista
agora marca `PAREAMENTO` no que é de parear, e o `parear` recusa a porta de
conexão apontando a certa. Um segundo caso cai na mesma proteção: a IA externa
**inventou** o endereço (`192,168,15,22:33871`) a partir da mensagem e o dono
mandou o código nele — endereço que ninguém anuncia é recusado antes de gastar
o código.

**3. O formato do endereço que ele copiou certo foi recusado.** `192,168,15,22`
é como o teclado numérico do Android digita e como a tela mostra. A resposta
mandava "informe IP:PORTA exatamente como aparece" — apontando um formato que
era o dele. Agora a limpeza é automática.

E o pareamento sem `adb` respondia só `motivo`, então o chat respondeu *"código
enviado, aguardando confirmação"* para um envio que **nunca aconteceu** — o
`adb` não está instalado. A resposta agora diz `resultado: nada foi enviado` e
manda para `celular.preparar`.

De quebra: sem aparelho de adb mas **com** vizinho no roteador, a mensagem
mandava conferir o Wi-Fi — que era justamente a parte certa. Agora ela diz que o
Wi-Fi funciona e que o que falta é a Depuração sem fio anunciar.

Suíte: **4521 passed** (6 falhas de ambiente, as mesmas no commit base).
Suíte: **4514 passed** (6 falhas de ambiente, as mesmas no commit base).

## 0.97.0 — o celular como microfone, e o que nenhum APK resolve

As três metas do dono: conectar o JARVIS no celular, fazer ele funcionar por
áudio, e chamá-lo como ao Google (*"ok Google, e aí ele me responde"*). E a
informação que mudou tudo: **o PC dele não tem microfone nem áudio**.

Isso transforma o celular no microfone. Antes de escrever o modo de escuta, três
medidas — duas delas dizendo **não**:

1. **O `.bat` subia só no loopback.** `iniciar-jarvis.bat` chamava `iniciar.py`
   sem `--host`; o uvicorn escutava em `127.0.0.1` e o celular nunca alcançava.
   Isso não é limitação de app: o servidor não aceita conexão de fora. Agora o
   `.bat` chama `--host 0.0.0.0`, e o banner imprime o **IP do PC** — em 0.0.0.0
   ele dizia `127.0.0.1`, que digitado no celular aponta para o próprio celular.
2. **Microfone de navegador exige contexto seguro.** Em `http://192.168.x.x` o
   Chrome deixa `navigator.mediaDevices` como `undefined`. Não aparece "permissão
   negada": o botão não faz nada e o dono conclui que o programa está quebrado.
   `localhost` é a exceção da especificação. O aviso agora é dito na tela, com os
   três caminhos (túnel HTTPS, certificado local, ou testar no próprio PC).
3. **Um APK não contorna o item 2.** Um APK que abra a mesma página herda a mesma
   regra do navegador; um APK com captura nativa é outro programa, com outro
   código de áudio. Dizer isso agora economiza uma semana de tentativa.

### O erro que o próprio módulo pegou

O diagnóstico de rede aprovou `169.254.0.21` — o IP do sandbox — porque o
`ipaddress` marca link-local como `is_private`. Link-local é o que aparece quando
a rede **não** entregou endereço; aprovada, vira uma URL que o celular nunca abre.
`_eh_privado()` passou a exigir `is_private and not is_link_local`, e a URL vazia
acompanha a recusa — não se entrega endereço que não funciona.

### O que continua de pé, e não é código

Entrada de voz (`useSpeechInput`), saída de voz (`speechSynthesis`) e a interface
web já existiam. O que falta é a **palavra de ativação** e o reconexão do
microfone a cada corte do motor — e o bloqueio honesto: com a aba em segundo
plano o navegador suspende o microfone, então "sempre escutando" com o JARVIS
fechado só existe em programa nativo.

Suíte: **4499 passed** (6 falhas de ambiente).

---

## 0.99.9 — quem procura o anúncio é o assistente, não o dono

Dois prints do dono, 02/12/2026. Às 21:08 o celular em **"Pareando
dispositivo..."**, girando. Às 21:09 o PC: *"failed to connect to
192.168.15.22:40911 · Sem pareamento (Android 11+)…"*. O gate de confirmação da
0.99.8 estava vencido — o `adb` foi chamado de verdade, o erro era do `adb`. Mas
a tela do celular girar significa que **o pareamento não fechou**, e o pareamento
não fecha porque o JARVIS não estava procurando.

### O que a documentação do AOSP diz — e o que o código fazia

O QR carrega `WIFI:T:ADB;S:studio-<aleatório>;P:<senha>;;`. Quando o dono escaneia,
**o celular** passa a anunciar um serviço `_adb-tls-pairing._tcp` com o *instance
name* `studio-<aleatório>` — o mesmo que veio no QR. O PC só precisa achá-lo e
rodar `adb pair`. Ou seja: o celular anunciar é responsabilidade dele; **notar
que ele anunciou** é responsabilidade do JARVIS. E o JARVIS não notava: ele
gravava serviço e senha em `pareamento-em-andamento.json` e ficava esperando o
dono digitar *"pareou?"*.

Foi o suficiente para parecer que o QR "não funciona". O dono escaneou, o celular
ficou em "Pareando...", e do lado do PC nada aconteceu — porque nada estava
olhando. Diagnóstico que só existe quando alguém pergunta não é diagnóstico.

### O que passou a existir

`qr_do_pareamento` agora grava também o instante (`gerado_em`) e o estado, e sobe
uma thread só (`_iniciar_vigia_de_pareamento`, com trava e nome
`jarvis-pareamento`). Essa thread roda `vigiar_pareamento`, que a cada segundo:

1. pergunta os serviços mDNS (`adb mdns services`, via `_servicos_mdns`);
2. filtra só `tipo == "pareamento"` — o anúncio de conexão nunca é alvo de `adb pair`;
3. casa pelo **instance name do QR**. Não é preciosismo: numa casa com outros
   aparelhos, o primeiro anúncio pode ser de outra pessoa, e parear nele devolve
   *protocol fault* — erro que parece de software e é de escolha;
4. pareia, conecta pelo anúncio de conexão (`_adb-tls-connect`) e apaga o pendente.

O QR vale **120 s** (`VALIDADE_DO_QR_SEGUNDOS`), o mesmo que o Android dá. Passado
isso, não há anúncio a esperar, e a rota diz *"o QR venceu, gere outro"* em vez de
procurar para sempre. Se em **90 s** (`ESPERA_DO_PAREAMENTO_SEGUNDOS`) nada
aparecer, a desistência aponta **rede**: Firewall do Windows (a rede precisa ser
*privada* para o `adb.exe` receber mDNS na 5353/UDP) ou isolamento de clientes no
roteador — nunca "tente de novo".

`GET /api/celular/pareamento` (`pareamento_pendente`) conta o andamento, e a
`MaquinaPage` pergunta a cada 2 s: *"Esperando você escanear…"*, *"Escaneou —
procurando o anúncio do celular…"*, o relógio do QR, e *"Conectado"* quando fecha.
O texto antigo — *"peça no chat 'pareou?'"* — saiu: era o defeito escrito na
própria instrução.

### O que continua sendo do celular e da rede

Nada aqui faz o celular anunciar. Se o anúncio não sai — ou sai e não chega —,
o problema está no aparelho (depuração sem fio desligada, tela bloqueada) ou no
caminho (firewall, rede de visitante, isolamento). O que o JARVIS garante agora
é que ele **sabe disso em 90 s e diz o que conferir**, em vez de ficar calado.

Suíte: **4616 passed** (6 falhas de ambiente).

---

## 0.99.10 — a conexão que cai, e o fantasma que não é nosso

O dono conectou. Os prints provam: `192.168.15.22:37753` e
`adb-RXCW400ZV3F-nuFml5._adb-tls-connect._tcp`, ambos **CONECTADO**, e o celular
mostrando `pc@DESKTOP-CKOQTOI · Conectados no momento`. O pareamento automático
da 0.99.9 fechou o passo 1 da missão.

Aí vieram duas queixas, e elas não são a mesma coisa.

### A conexão cai quando a tela apaga

Isso não é defeito de software do PC: é o `adbd` do Android encerrando a sessão
sem fio por economia de bateria. O próprio `DURACAO` (`sem_fio.py`) já dizia — a
0.99.7 preferiu a verdade a prometer permanência. O defeito era outro:
**reconectar dependia de o dono pedir**. Ele só descobria a queda no momento em
que precisava espelhar, que é o pior momento possível.

Agora existe o mesmo padrão do pareamento: `vigiar_conexao` roda no servidor
(thread `jarvis-conexao`, ligada em `_estacao_lifespan`), olha a cada **30 s** e,
se caiu, chama `descobrir()` até duas vezes para levantar de novo. O retrato vai
para `celular/conexao.json` e aparece em `GET /api/celular/conexao`; a
`MaquinaPage` mostra *"A conexão tinha caído e eu reliiguei sozinho"* em vez de
deixar o dono achar que o programa quebrou.

Duas regras de bom senso que valem mais que o código:

- **Se está conectado, não mexe.** Reconectar o que já está de pé é como
  reiniciar o roteador quando a internet funciona.
- **Se nunca esteve conectado, fica quieto.** Sem essa trava, quem nunca pareou
  veria "a conexão caiu" sem ter pedido conexão nenhuma — alarme falso é pior que
  silêncio.

Quando não volta, a resposta diz o que fazer: **acender a tela**. Se persistir,
conferir se a Depuração sem fio continua ativa.

### O toque fantasma não é do JARVIS

O celular do dono dá toques sozinho, e só para quando ele apaga e acende a tela.
A suspeita óbvia — alguém está injetando toque — foi verificada e descartada:
não existe `input tap`, `input swipe` nem `motionevent` em nenhum módulo do
servidor. E há teste cobrando isso (`test_o_jarvis_nao_injeta_toque_na_tela`),
porque tocar na tela de alguém sem pedir é outra categoria de coisa — se um dia
alguém adicionar, o teste cai.

O que **é** fato e importa para o projeto: enquanto ele apagar a tela para parar
o fantasma, a conexão vai cair toda vez. A reconexão automática não conserta o
celular; ela faz o celular problemático deixar de interromper o trabalho.

### O erro de processo desta versão

O bump de versão usou `read_text`/`write_text` nos `.bat`. No Python, ler texto
sem `newline=""` traduz CRLF → LF, e gravar mantém LF. Resultado: os três `.bat`
viraram arquivos Unix, e três testes que exigem ASCII+CRLF caíram. Pegos na
suíte, restaurados em binário. **Bump de arquivo Windows agora é feito em
`read_bytes`/`write_bytes`, trocando só os bytes da versão.**

Suíte: **4622 passed** (6 falhas de ambiente).

---

## 0.99.11 — chamar o JARVIS pelo celular (o microfone, não o chat)

Pedido do dono, passo 2 da missão de três: *"bora chamar o JARVIS pelo celular"*.

### O que já funcionava, sem ninguém saber

O chat responde a qualquer aparelho da casa. Medido no `TestClient`: uma requisição
com `Host` e `Origin` de `192.168.15.8:8000` passa pelo `_mesma_origem` (ele
compara a origem com o próprio host, então o celular é "mesma origem") e chega ao
agente. O token só é exigido para **gravar, instalar e executar** — não para
conversar. O `iniciar-jarvis.bat` já sobe em `0.0.0.0`.

Ou seja: **digitar** no celular já funcionava. O que faltava era **falar**.

### Por que falar não funcionava — e não é permissão

Em `http://192.168.15.8:8000`, o Chrome entrega `navigator.mediaDevices` como
`undefined`. Não aparece "permissão negada", não aparece diálogo: o botão de voz
simplesmente não faz nada. É o mesmo fato que o `acesso_celular.py` documenta
desde a 0.97.0, e um APK que abra a mesma página herda a mesma regra.

### A saída que não custa nada

`adb reverse tcp:8000 tcp:8000` faz o `localhost` **do celular** apontar para a
porta do PC. O Chrome do aparelho abre `http://localhost:8000`, a especificação
trata localhost como contexto seguro, e **o microfone funciona** — sem
certificado, sem Tailscale, sem porta aberta no roteador (o tráfego passa pelo
`adb`, que já está pareado).

`tunel_para_o_celular` liga o mapeamento e confere o `--list`: `adb` pode
responder sucesso e não registrar nada em `adbd` velho. `microfone_no_celular`
responde a pergunta do dono separando as duas coisas — digitar funciona pela
rede, falar precisa do túnel — e, quando não dá, oferece a alternativa do
`chrome://flags` deixando claro que é gambiarra.

Na tela: **"Abrir no celular (com voz)"**, com o endereço em destaque e os
passos. Na boca: *"chamar o JARVIS pelo celular"*.

### O detalhe que faz diferença no dia dele

O túnel morre junto com a conexão — e ele apaga a tela toda hora, por causa do
toque fantasma. Sem tratar isso, o dono teria um endereço morto exatamente
quando precisasse. Por isso `religar_se_preciso` **refaz o túnel** ao reconectar
e diz que refez.

### A armadilha de roteamento

`chamar_pelo_celular` tem nome composto, e `_eh_verbo("celular")` responde sim
(termina como infinitivo). Resultado: **qualquer** frase com "celular" virava
essa ação — inclusive *"o celular caiu de novo"*, que é `reconectar`. Seis testes
existentes caíram na hora. Corrigido na raiz: ação de nome composto entra só
pela lista de sinônimos, nunca pela conjugação. Nove testes fixam as duas
direções.

Suíte: **4637 passed** (6 falhas de ambiente).

---

## 0.99.12 — a tela dizia "pode espelhar" e não havia como espelhar

Pergunta do dono: *"como faço o espelhamento e o teste do microfone?"*. A resposta
tinha um constrangimento: **não dava para espelhar pela tela.** A aba Máquina
mostrava o selo *"conectado"* e o texto *"Conectado — pode espelhar a tela"*, mas o
botão não existia. Para espelhar era preciso saber que havia uma skill
`celular.espelhar` e digitá-la no chat — conhecimento que o dono não tem obrigação
de ter, e que a tela não sugeria em lugar nenhum.

Isso é a mesma família de defeito da 0.99.9: a tela prometia um resultado
("pode espelhar") sem dar o caminho. Frase bonita não é função.

### O que passou a existir

**Botão Espelhar** em cada aparelho conectado. Ele manda `confirmed` no **terceiro
argumento** (o erro que custou duas versões na 0.99.8) e trata três desfechos
distintos, medidos no `TestClient`:

1. sem `JARVIS_HOST_CELULAR=1` → *"Operar o celular está desligado. Abra
   ligar-celular.bat e depois iniciar-jarvis.bat"*;
2. com a variável e sem `scrcpy` → *"O `scrcpy` não está instalado"*; nesse caso a
   tela oferece **preparar o celular** (`celular.preparar`), que baixa
   platform-tools e scrcpy com SHA-256 conferido — em vez de mandar o dono rodar
   uma skill interna;
3. tudo instalado → janela aberta, com `resposta` (não `resumo`: o campo lido
   errado teria mostrado "Janela do celular aberta" mesmo em erro).

### O microfone: o diagnóstico estava mentindo

No celular em `http://192.168.15.8:8000`, o `SpeechRecognition` falha com
`not-allowed`. A mensagem existente traduzia isso como **"Permita o uso do
microfone"** — e o dono ia procurar uma permissão que o navegador nunca ofereceu,
porque a página não é contexto seguro. Procurar no lugar errado é pior que não
procurar: parece que ele fez algo errado.

Agora `isSecureContext === false` separa os dois casos e a mensagem diz o que é:
*"O microfone precisa de uma conexão segura... abra o JARVIS pelo
`http://localhost:8000` do túnel"*. E o botão de voz do chat avisa **antes** de
tentar, em vez de deixar o dono bater na parede.

### Como testar, em ordem

1. `ligar-celular.bat` (uma vez — garante `JARVIS_HOST_CELULAR=1` no `.env`);
2. `iniciar-jarvis.bat`;
3. Máquina → Celular → **Procurar** → **Conectar**;
4. **Espelhar** (se faltar ferramenta, a tela oferece baixar);
5. **Abrir no celular (com voz)** → abrir `http://localhost:8000` no Chrome do
   aparelho → tocar no microfone e falar.

Suíte: **4639 passed** (6 falhas de ambiente).

---

## 0.99.13 — o dono pagou 4,8 MB por dois erros meus

O log chegou inteiro, e é o tipo de relato que vale mais que dez testes:

```
[delta] Baixei 26 e falharam 2: o palco não é confiável.
        docs/ARVORE.md: sha256 não confere com o manifesto (e mais 1).
[delta] Nao deu. Vou pelo zip inteiro...
24%  178 de 739 arquivos  4:37   Deseja finalizar o arquivo em lotes (S/N)?
```

Duas falhas independentes. Nenhuma é do PC dele.

### 1. O manifesto estava velho — porque eu o gerei cedo demais

O `manifest.json` da 0.99.12 foi gerado **antes** de eu editar `docs/ARVORE.md` e
`docs/TESTES.md`. Ele publicou o sha256 anterior dos dois arquivos. O delta baixou
tudo, e esses dois não fecharam a conferência — corretamente, porque o hash é a
prova e ele não batia.

O `gerar-manifesto.py --conferir` **já respondia** exatamente essa pergunta
(`manifest.json está velho: N arquivo(s) fora de sincronia`). O problema nunca foi
falta de ferramenta: foi falta de alguém perguntar. Disciplina não é mecanismo.

Agora `test_o_manifesto_publicado_descreve_o_repositorio_de_verdade` pergunta
sozinho, na suíte: compara sha do manifesto com sha do disco e reprova. Nas duas
horas seguintes ele reprovou **duas vezes** comigo — depois de eu editar o `.ps1`
e depois do bump de versão. É a prova de que o buraco era real e que a proteção
funciona.

### 2. A cópia passou por cima do `.bat` que estava rodando

`atualizar-baixar.ps1` copia 739 arquivos para `D:\JARVIS` — inclusive
`atualizar.bat`, que é o arquivo **executando naquele instante**. O `cmd.exe` lê
o `.bat` em pedaços e detecta a alteração; então abre:

> Deseja finalizar o arquivo em lotes (S/N)?

Qualquer resposta é ruim. `S` mata a atualização no meio. `N` mantém o `.bat`
velho, em silêncio. E o dono fica olhando uma pergunta que ele não deveria estar
vendo, com o progresso parado em 24%.

O mais incômodo: o `catch` do próprio script já registrava
*"o próprio .bat em execução não pode ser sobrescrito"* — mas o código tentava
assim mesmo, tratava a falha como caso normal e deixava o Windows perguntar.
Saber e não agir é a pior forma de saber.

Agora `.bat` e `.ps1` **não entram na cópia** (`$porExtensao`), com uma linha na
tela explicando que eles vão na próxima vez — para não parecer falha. São poucos,
pequenos, e o `.bat` já se atualizava na próxima execução de qualquer forma.

### O que isso ensina sobre o resto

O contrato escrito no cabeçalho do script diz *"o que roda em memória não é tocado
até você mandar"*. A cópia violava o contrato em silêncio. Dois testes agora
cobram os dois lados: o manifesto tem de descrever o repositório, e a cópia não
pode tocar no que está rodando.

Suíte: **4642 passed** (6 falhas de ambiente).

---

## 0.99.14 — o túnel foi ligado na porta do `adb`

Três imagens do dono, e todas apontam para o mesmo lugar. O celular em
`localhost:5555` mostrando `ERR_EMPTY_RESPONSE`; o PC dizendo *"Abra no celular:
http://localhost:5555"*; e a lista com dois botões **Espelhar** ao lado de um
aviso *"Há mais de uma conexão com o aparelho"*.

### A porta errada

`CelularSemFioInput` tem um campo `porta` com padrão **5555** — a porta do
`adb tcpip 5555`, que existe ali desde antes deste trabalho. O handler novo fazia:

```python
return sem_fio_mod.microfone_no_celular(porta=data.porta or 8000)
```

`5555 or 8000` é `5555`. O `or` nunca cai no padrão quando o campo já vem com um
valor — e ele **sempre** vem, porque tem default. Então o túnel mapeou
`tcp:5555` para `tcp:5555`, o celular abriu a porta em que o `adbd` atende, e o
navegador recebeu uma resposta vazia. `ERR_EMPTY_RESPONSE` é literalmente isso:
alguém atendeu e não falou nada.

É a armadilha clássica de reaproveitar um campo para outra coisa. `porta` ali
significa "porta do adb"; a do JARVIS é outra. Agora 5555 é lido como "não
disse": vale `PORTA_DO_JARVIS`.

### O mesmo aparelho contado duas vezes

O `adb` listava `192.168.15.22:35469` **e**
`adb-RXCW400ZV3F-nuFml5._adb-tls-connect._tcp` — o mesmo A34, alcançado por IP e
pelo nome mDNS. A tela oferecia Espelhar nos dois, e `espelhar()` recusava os dois
com *"rode desconectar e descobrir — fica uma conexão só"*.

Isso é mandar o dono fazer o que o programa sabe fazer. O `adb devices -l` publica
`model` e `device`, e os dois são iguais nas duas linhas: é o mesmo aparelho. Agora
`espelhar` reconhece e escolhe uma — preferindo `IP:porta`, que sobrevive ao
serviço mDNS cair. Recusar fica só para aparelhos **diferentes** de verdade.

### Reverse velho acumulando

Cada `chamar_pelo_celular` empilhava um mapeamento. Depois de duas versões
testando, o aparelho tinha `tcp:5555` e `tcp:8000` ao mesmo tempo — e a lista que
o dono vê vira ruído. Agora `reverse --remove-all` antes de refazer.

### O padrão que se repete

Nas três, o programa tinha a informação e não a usava: sabia a porta do JARVIS e
usou outra; sabia que era o mesmo aparelho e pediu para o dono decidir; sabia dos
mapeamentos velhos e deixou. O dono pagou com três telas de erro.

Suíte: **4646 passed** (6 falhas de ambiente).

---

## 0.99.15 — a tela não apagou "do nada": fomos nós

O dono: *"abriu mas apagou a tela do nada, e quando desbloqueei o celular ele
fechou o espelhamento"*.

A própria tela do JARVIS entregou o culpado, na resposta do espelhamento:

```
scrcpy.exe -s 192.168.15.22:34333 --turn-screen-off --stay-awake
```

### `--turn-screen-off` é literalmente "apague a tela"

A documentação do scrcpy: *"turn the device screen off while mirroring"*. Não é
efeito colateral, não é bug do aparelho — é a flag fazendo o que promete. Estava
no comando **desde a 0.95.18** e ninguém ligou uma coisa à outra.

E o pior contexto possível: o celular do dono tem **toque fantasma**, e apagar a
tela é exatamente o que ele faz para o fantasma parar. O programa passou a fazer
isso sozinho, sem pedir. Do ponto de vista dele, o celular apagou "do nada".

### Por que a janela fechou ao desbloquear

Apagar a tela derruba a sessão sem fio — o `adbd` encerra por economia. O
`scrcpy` perde o `adb` e fecha a janela. A cadeia é:

```
nós apagamos a tela → adbd encerra a sessão Wi-Fi → scrcpy perde a conexão → janela fecha
```

Ele desbloqueou o celular e a janela sumiu. Coincidência de um segundo, causalidade
direta.

### O `--stay-awake` nunca ajudou ali

A 0.95.18 tentou consertar com `--stay-awake`. A documentação do scrcpy diz, com
todas as letras: *"If the device is not plugged in (i.e. only connected over
TCP/IP), `--stay-awake` has no effect (this is the Android behavior)."*

Ele está em Wi-Fi. A flag não fazia nada — e o comentário no código, escrito por
mim, afirmava que fazia. Corrigir com uma flag inerte é pior que não corrigir:
dá a sensação de que o problema foi tratado.

### O que passou a valer

- **Padrão: não mexer no painel.** Na função (`desligar_painel: bool = False`), no
  modelo da skill e na tela (que mandava `true` explicitamente).
- **Em Wi-Fi:** `--keep-active` (sinaliza atividade ao sistema de tempos em tempos)
  e `settings put global stay_on_while_plugged_in 7` no aparelho — que aceita carga
  sem fio no bitmask e **não exige root**. É o mesmo ajuste que ele ligaria em
  Opções do desenvolvedor → "Manter tela ativa".
- **Por cabo:** `--stay-awake`, que ali funciona de verdade.
- **Se ele pedir a tela apagada**, o programa faz — e diz o preço **antes**.

### Os testes cobravam o defeito

Três testes de `test_celular.py` exigiam `--turn-screen-off` no comando e
`--stay-awake` em Wi-Fi. Eles passavam havia versões, provando o comportamento
errado com selo de aprovação. Um teste que congela a decisão errada é pior que
teste nenhum: ele impede a correção.

Reescritos para o contrato certo, com o motivo no docstring.

Suíte: **4651 passed** (6 falhas de ambiente).

---

## 0.99.16 — "a ligação funciona, o app não grava"

O dono: *"meu áudio do Chrome não funciona, mas quando atendo uma ligação funciona"* — e
depois, corrigindo o meu reflexo: *"meu celular já apresentava esses bugs antes do JARVIS"*.

### O JARVIS não toca no áudio do celular

Verificado antes de opinar: não existe `getUserMedia`, `MediaRecorder` nem captura de áudio em
nenhum arquivo do projeto. O áudio que o programa produz no PC é o de **ler** respostas.

### A ligação que funciona é a pista, não o mistério

| Caminho | Perfil | Pode ser roteado para |
|---|---|---|
| Chamada | `MODE_IN_COMMUNICATION` | microfone principal, com cancelamento de eco |
| Gravação de app | `MODE_NORMAL` / `SOURCE_MIC` | **qualquer entrada** — inclusive uma que não existe |

É por isso que o microfone pode estar perfeito na chamada e mudo no WhatsApp: o perfil de
gravação aceita ser desviado para um **fone fantasma** (fiapo no USB-C, headset que o sistema
acha plugado, Bluetooth). A chamada tem prioridade e não passa por esse desvio.

### A skill `celular.audio`

`adb shell dumpsys audio` — **só leitura** — responde duas perguntas concretas:

- `mode:` diferente de `NORMAL` sem chamada em curso → alguém segurou o microfone em modo de
  chamada (efeito colateral clássico de assistente de voz);
- `Devices:` citando `headset`/`usb`/`bluetooth` → o sistema acha que há fone.

E quando os dois estão limpos, a resposta **diz que estão limpos** e aponta para permissão de
app e para o Gravador de Voz. Uma skill que inventa causa em aparelho limpo manda o dono trocar
app por app à toa.

Um teste falha se alguém puser comando de escrita dentro do diagnóstico.

### O limite, dito sem rodeio

O Android **não permite** escolher o perfil de captura (`VOICE_COMMUNICATION`) pelo navegador.
O `echoCancellation: true` num `getUserMedia` costuma chegar lá no Chrome — mas o JARVIS usa o
`webkitSpeechRecognition`, que entrega o stream ao navegador sem aceitar constraints. Um
caminho alternativo (gravar com `getUserMedia` e transcrever no servidor) existe, mas: o
`requirements.txt` não tem engine de transcrição, cada envio subiria áudio pela rede, e em
`http://192.168.x.x` o navegador nem oferece o microfone. **O que conserta de verdade é a
entrada de áudio estar certa** — que é exatamente o que a skill mede.

Suíte: **4656 passed** (6 falhas de ambiente). Skill count 371.

---

## 0.99.17 — "jogando, do nada a tela dá umas paradas por alguns segundos"

Pergunta feita **antes** de atualizar: *o JARVIS consegue arrumar o travamento de frame?*

### O que já existia (e eu tinha esquecido)

`celular.diagnostico` já lê `gfxinfo` — quadros travados por app, com corte em 10% e 25% — e já
lia temperatura do `/sys/class/thermal`. Ou seja: a maior parte disso estava pronta desde a 0.92.4.

### O que faltava para o caso dele

| O sintoma | O que mede | Por que |
|---|---|---|
| Lentidão **contínua** no rolar | `gfxinfo` (jank) | já existia |
| Parada **repentina e temporária** | `dumpsys display` (taxa) | taxa caindo 120→60→30 Hz |
| "uns segundos e volta" com aparelho quente | `dumpsys thermalservice` | throttling explícito |

A diferença importa: jank é quadro que passou de 16 ms — dá sensação de lentidão. A parada de
alguns segundos que **volta sozinha** tem outra assinatura: o Sistema mudou a taxa de
atualização ou se limitou por calor. São medidas diferentes porque são defeitos diferentes.

### A causa que faltava na matriz

`CAUSAS` já tinha calor, app travado (ANR), memória e armazenamento. Faltava **`jogo-pesado`**:
o jogo pedindo mais do que a CPU/GPU entregam. Com os sintomas relatados, a fila subia app
travado na frente e mandava o dono limpar cache de um jogo que não tem defeito nenhum.

Agora, com `tela-prende` + `frame-lento` + `esquenta`, a fila abre em **"o jogo exige mais do
que o aparelho entrega"** — e o teste de cada causa é honesto: *"baixe a qualidade gráfica um
nível e jogue o mesmo trecho; se a parada sumir, era carga"*.

### O limite, dito na cara

Isto **mede**, não conserta. Nenhuma skill faz um A34 renderizar como um topo de linha, e
desligar o throttling exige root — e não é recomendado. O que o JARVIS faz é dizer se a parada
vem do calor, da taxa de atualização ou do próprio jogo, para o dono parar de trocar app por
app à toa.

### Testes que pegaram o que eu esqueci

- `test_plano_acao.py` recusou os dois ids novos até entrarem em `IDS_DO_SCANNER` — o mesmo
  tipo de guarda que eu elogiei na 0.99.15, funcionando contra mim.
- `test_varredura.py` recusou as leituras novas sem saída de exemplo, e recusou o número fixo
  "29 leituras" (agora 31).

Suíte: **4663 passed** (6 falhas de ambiente).

---

## 0.99.18 — imagem do dono: janela preta, sem som, e o diagnóstico que não aparecia

A tela entregava tudo de uma vez: `SM-A346M` com janela **preta**, e na resposta do
espelhamento o comando:

```
scrcpy.exe -s adb-RXCW400ZV3F-NuFml5._adb-tls-connect._tcp --stay-awake
```

### 1. O serial mDNS passou por "cabo"

O Android 11+ anuncia o aparelho por mDNS com este nome, que **não é `IP:porta`**. A 0.99.14
corrigiu a duplicata só para `IP:porta` — então este serial continuou sendo tratado como cabo:

- ganhou `--stay-awake`, que em TCP/IP não faz nada;
- e foi escolhido como alvo do `-s` mesmo havendo `192.168.15.22:33881` do **mesmo** aparelho.

Correção: `_serial_mdns()` reconhece o formato, `_por_rede()` une os dois casos, e havendo
`IP:porta` do mesmo aparelho ele é preferido.

### 2. Tela preta é o encoder, não a rede

Issue #6469 do scrcpy: Samsung em Android 15/16 com h264 abre a janela e não desenha. A
resposta do próprio mantenedor é trocar o codec. Agora `codec` existe na skill (lista fechada —
isto vira linha de comando) e há botão **Espelhar (h265)** na tela.

### 3. Som: o scrcpy não avisa, ele fica mudo

Áudio no scrcpy depende de o aparelho liberar a captura e autorizar o shell. Não há como o
JARVIS *forçar* isso por `adb` — então a resposta diz o que conferir, em vez de prometer som.

### 4. "rodar diagnostico" não achava o diagnóstico

O pedido caía em `agencia.executar`, e o maestro recusou: *"não tenho procedimento para esse
pedido"*. O procedimento `consertar-erro` aceita a palavra **"diagnostic"**, mas exige um erro
colado junto — e "diagnóstico", sozinho, em português, quer dizer o diagnóstico do celular.

Agora o pedido é reconhecido e encaminhado. E o diagnóstico **ganhou botão** em Máquina →
Celular: ele só existia como skill, e o dono procurou na tela.

Suíte: **4667 passed** (6 falhas de ambiente).

---

## 0.99.19 — "por que a IA se recusa e não é coerente?"

### A arquitetura, que explica as duas queixas de uma vez

Desde a 0.79.0 o chat faz **skill primeiro, modelo depois**. O motivo é bom: o modelo não pode
inventar que executou algo. Mas isso cria uma armadilha que cresce com o número de skills.

Medido com as **372** skills reais:

| Pergunta | Skill mais parecida | Score | Fortes |
|---|---|---|---|
| `qual a capital da frança` | `celular.acesso` | 0,33 | 1 |
| `quem descobriu o brasil` | `celular.sem-fio` | 0,44 | 1 |
| `me explica o que é o sol` | `celular.sem-fio` | 0,62 | **0** |

### Os três destinos

- **`score ≥ 0,50` e ≥ 1 termo forte** → executa a skill. Quem responde **não é a IA**.
- **`0,25 ≤ score < 0,50`**, com 0,15 de vantagem sobre a segunda → o agente responde
  *"Encontrei a skill X, mas falta o campo Y"*. E o front trata `faltando` com confiança
  ≥ 0,5 como resposta de skill: **o modelo nunca é chamado.** É a recusa sem motivo aparente.
- **sem casamento, ou `fortes == 0`** → vai para o modelo, que pode falhar por chave no limite.

### A skill `ia.porque`

Ela **não conserta a arquitetura** — mede o caminho e mostra a saída: reformular com
*"pesquise na web sobre…"* contorna o casamento e chega ao modelo.

### O erro que eu cometi no meio

Minha primeira versão dizia *"o problema foi o casamento"* para `me explica o que é o sol`
(score 0,62). Errado: sem termo forte nenhum skill age, e a pergunta segue para o modelo. Eu
tinha lido o score e ignorado o `fortes`. Um dos testes novos guarda exatamente isso.

Suíte: **4670 passed** (6 falhas de ambiente). Skills: 372.

---

## 0.99.20 — o som pode ficar no celular (e era isso que faltava)

Pergunta do dono: *"pode deixar o PC transmitir a imagem mas o som continua saindo do celular ou
no bluetooth se estiver conectado?"*

**Pode — e era a causa do silêncio.**

### O padrão do scrcpy não é neutro

A documentação, para `--audio-source=output` (o padrão):

> *"forwards the whole audio output, **and disables playback on the device**"*

Ou seja: ao espelhar, o scrcpy **calava o celular** para capturar o áudio — e no PC o som podia
não sair por outros motivos (encoder, permissão). Resultado: **mudo dos dois lados**, que é
exatamente o que o dono relatou.

### `--no-audio` é a resposta

Significa "não capture áudio" (como `--no-video` significa "não capture vídeo"). O aparelho
continua tocando normalmente e o **Bluetooth continua roteando como sempre**. A imagem vem
igual.

Agora é o **padrão**: `som="celular"` → `--no-audio`. Quem quiser o áudio no PC pede
`som="pc"`, e a resposta avisa que o aparelho fica mudo enquanto espelha.

### Por que isso não é gambiarra

Capturar áudio e continuar tocando no aparelho **ao mesmo tempo** existe, mas exige
`--audio-source=playback --audio-dup`, é **Android 13+**, e apps podem recusar a captura. Para o
caso do dono — ver a tela sem perder o som do celular — `--no-audio` é o mecanismo certo, direto
e suportado em qualquer versão.

Suíte: **4674 passed** (6 falhas de ambiente).

---

## 0.99.21 — gestos da mão controlam o PC (com trava)

Pedido: *"quero que o JARVIS tenha acesso à câmera para ver o movimento que eu fizer com a mão,
aí ele arrasta a tela para cima ou para baixo, curte um vídeo, abre ou fecha com algum
movimento."*

### A divisão que o navegador **obriga**

Uma página não pode apertar tecla no Windows. Então:

```
câmera → MediaPipe HandLandmarker (no aparelho) → nome do gesto → servidor → keybd_event
```

O vídeo **não sobe** para lugar nenhum: só o nome do gesto e a confiança. Isso não é
economia de banda, é privacidade — a câmera fica no aparelho do dono.

### A trava (escolha explícita do dono)

O A34 dele tem **toque fantasma**. Um sistema que reage a gesto é, na prática, mais uma
fonte de movimento involuntário. Então:

- **não liga sozinho** — `ligar()` explícito, e o servidor recusa sem ele;
- **confiança mínima 72%** — gesto duvidoso não vira tecla;
- **0,4 s entre repetições** — sem isso, mão parada dispara dezenas de teclas;
- **desliga em 2 min sem gesto** — câmera esquecida é privacidade e bateria;
- **ação em lista fechada** — o nome vem do navegador, não pode ser texto livre.

### Curtir está desligado

Errar "curtir" **publica para outra pessoa**. Fica fora do padrão e exige pedido explícito.
Ninguém deveria descobrir isso depois.

### Dois defeitos que os testes acharam

1. **Polegar dobrado era lido como esticado** — o punho fechado virava "joinha". Corrigido
   exigindo que o polegar esteja longe do indicador e do pulso.
2. **A forma parada vencia o movimento.** A checagem de "palma aberta" vinha antes da de
   velocidade, então a mesma mão que sobe era sempre "palma" e **"mão subindo" nunca
   aconteceria** — a ideia inteira do dono não funcionaria. Movimento agora vem primeiro.

O segundo só apareceu porque o teste comparava dois quadros. Nenhuma revisão de leitura teria
pegado.

### O modelo não vai no Git

`hand_landmarker.task` tem ~7 MB e é binário. O download é feito **no PC do dono**
(`gestos.preparar_modelo`), com recusa explícita quando o arquivo baixado é pequeno demais —
rede que devolve página de erro não pode virar "modelo pronto".

Suíte: **4689 passed** (6 falhas de ambiente). Front: 259 testes.

## 0.99.22 — h265 no caminho inteiro

O dono abriu o espelhamento e viu na tela o comando que o JARVIS tinha rodado:
`--no-audio --keep-active`, **sem** `--video-codec`. A janela veio preta.

O `h265` já era o padrão de `celular.espelhar()`. Mas quem manda no valor é o **modelo da
skill**: `EspelharInput.codec` tinha `default=""`, e o modelo chega sempre preenchido — o
vazio sobrescrevia o padrão da função.

A lição não é sobre codec, é sobre **onde testar**: verificar a função não pegaria. O teste
tem de ir pelo caminho real, `skill → handler → linhas de comando do scrcpy`, e conferir o
que o `Popen` recebeu.

## 0.99.23 — a tela preta era a versão

Depois do h265 o dono respondeu: *"o som continuou saindo no cll mas a tela ainda segue
preta"*. O som resolveu; a imagem não. Então não era codec.

O A34 dele está no **Android 16**. O PC tinha **scrcpy 3.3.1**. No Android 16 o
`DisplayManager` mudou e a versão antiga abre a janela preta **sem nenhuma mensagem de
erro** — o mínimo é 3.3.4, e a atual é a 5.0.1. O código já sabia baixar a última release;
o que faltava era **chegar lá**.

### Três portas fechadas no caminho da atualização

1. **`_ja_instalado()` só perguntava se o arquivo existia.** Com a 3.3.1 no disco, "preparar
   celular" respondia *"as duas ferramentas já estavam instaladas, não baixei nada"*. O dono
   pedia, recebia "tudo pronto" e a tela continuava preta — sem nada para clicar.
2. **`_achar()` escolhia por ordem alfabética.** Depois de atualizar ficam duas pastas,
   `scrcpy-win64-v3.3.1` e `...v5.0.1`, e `"3"` vem antes de `"5"`. O dono teria atualizado,
   visto "atualizado" na tela e continuado na versão velha. Agora **a versão decide**.
3. **`versao_do_scrcpy()` devolvia `None`.** O caminho é do Windows (`D:\...\v3.3.1\`), e
   `Path` do Linux — onde os testes rodam — não entende `\`: `parent` virava o nome do
   arquivo. Com `PureWindowsPath` a versão é lida nos dois sistemas.

### O que a tela faz agora

- "preparar celular" **baixa só o scrcpy** quando o problema é a versão (o `adb` já responde;
  90 MB a menos num pendrive de 4 GB), mostra a versão que ficou e **apaga a pasta velha**.
- `espelhar` **recusa abrir** quando tem certeza das duas medidas (versão lida do disco e
  Android lido do aparelho): a janela preta é certa e não oferece nada para clicar. A resposta
  vem com `ok: false` e o botão de atualizar ao lado do aviso.
- A versão e `scrcpy_suporta_android_16` aparecem em `celular.ferramentas`, que é o que a
  página Máquina lê.

Recusar só vale com **certeza**: se a versão não pôde ser lida ou o Android não respondeu, o
espelhamento abre normalmente e o aviso vira texto. Medir mal não pode impedir de usar.

## 0.99.24 — a atualização que não entrava, e o selo que faltava

Duas coisas no mesmo dia, tiradas de **duas imagens da tela do dono**.

### 1. O caminho da tela denunciou o layout

O print mostrava o comando:

```
D:\JARVIS\storage\ferramentas\scrcpy\scrcpy.exe -s ... --video-codec h265
```

Repare: **`ferramentas\scrcpy\scrcpy.exe`** — pasta plana, sem `vX.Y.Z` no nome. Os testes
cobriam o layout `scrcpy/scrcpy-win64-v3.3.1/`, que é o que o zip cria. Não é o que está no
PC dele.

Com esse layout, `normalizar()`:

1. achava o executável;
2. via que o nome da pasta **já era** `scrcpy`;
3. devolvia o destino — **sem fazer nada**.

A versão nova era extraída em `scrcpy-win64-v5.0.1/`, ao lado, e nunca entrava em uso. O dono
clicaria em "preparar celular", leria *"atualizei para 5.0.1"* e continuaria rodando a 3.3.1.
**Pior que não atualizar é dizer que atualizou.**

Agora a pasta versionada **toma o lugar** da plana: a plana vira `.antigo`, a nova entra, e a
`.antigo` é apagada. `os.replace` não sobrescreve diretório — mover para o lado é obrigatório,
não estilo.

Junto com isso, `_achar()` deixou de devolver o caminho fixo antes de comparar: ele entrava na
mesma disputa e ganhava por ser mais curto. **A versão decide**, sempre.

E um detalhe do layout plano: a versão **não está no nome**. Ela só sai do `--version`, que
roda uma vez no `preparar` e no aviso — nunca no `_achar`, que roda a cada leitura de status.

### 2. "Acho que é com chave, nem eu tenho certeza"

Depois de semanas de uso, o dono não sabia se falava com um modelo ou com o entendimento local
por expressão regular. A informação existia em três lugares (selo no topo, tela de
Configurações, comando "testar ia") e em nenhum onde a dúvida nasce.

`IABadge` põe a resposta no topo do chat, em português:

- com chave: **"Conversando com `deepseek/…:free` — via OpenRouter"**;
- sem chave: **"Sem chave: eu respondo sozinho"**;
- desligada pelo dono: diz **desligada**, que é diferente de não ter chave.

A regra é **não adivinhar**: sem `configured`, ele nunca mostra um nome de modelo.

### O que este dia ensinou

As duas correções vieram de **olhar a tela**, não de ler o código. O texto do erro estava
certo, os testes passavam, e mesmo assim o dono não tinha o que ele precisava: saber em que
estado o próprio assistente estava.

## 0.99.25 — o rename que apagou a medida

Três prints do dono, na mesma noite. O do meio era a janela `SM-A346M` **preta** outra vez —
e o da direita mostrava o texto do JARVIS dizendo *"Abri o espelhamento"*. Ele **abriu**.

A pergunta certa não era "por que ainda está preto": era **por que o JARVIS abriu**, já que a
0.99.23 tinha ensinado ele a recusar sabendo que viria preto.

### O ciclo, passo a passo

1. a 0.99.24 passou a trocar a pasta plana pela versionada — correto;
2. mas `normalizar()` **renomeava** `scrcpy-win64-v5.0.1/` para `scrcpy/`, "para o caminho
   ficar previsível";
3. a versão **só existia no nome da pasta**. Renomeada, restou uma medida: executar
   `--version`;
4. quando o `--version` não responde (antivírus, DLL, saída diferente), a versão vira `None`;
5. o código fazia `bool(versao) and versao < minimo` — com `None`, a expressão é `False`,
   ou seja: **"não sei a versão" passou a significar "está boa"**;
6. resultado: janela preta, com o texto na tela dizendo que tinha dado certo.

A 0.99.24 consertou a troca de pasta e, no mesmo movimento, **destruiu a medida que
funcionava sem executar nada**. Duas correções, um defeito novo.

### O que ficou valendo

- **pasta com versão no nome não é renomeada.** O `_achar` já sabe achar nas duas formas; o
  nome canônico não valia o preço.
- **"não sei" não é "está boa".** Sem versão medida, `espelhar` recusa — com texto honesto:
  *"não consegui medir a versão"*, sem afirmar que é a 3.3.1, porque isso também seria inventar.
- **`preparar` não diz "atualizei" sem medir** o que ficou no disco. Se não mediu, diz que não
  mediu e pede o que olhar.
- **a versão aparece na tela** da página Máquina: `scrcpy 3.3.1 — antigo para o Android 16`,
  com o botão de atualizar ao lado. O dono não deveria descobrir a versão perguntando para mim.

### A lição que se repetiu

Nas três noites seguidas, o defeito nasceu de **uma correção anterior**. Não de código ruim:
de corrigir olhando só o sintoma que o dono relatou. O teste que faltava não era do scrcpy —
era do **estado** entre duas correções: *"depois de atualizar, a versão continua sabível?"*

## 0.99.26 — o `--version` que derrubou a página

O dono abriu **Máquina** e leu, em vermelho: *"A skill excedeu o tempo limite de execução."*

Não foi o celular. Fui eu, na 0.99.25.

### O que estava errado

Para mostrar a versão na tela, eu chamei `versao_do_scrcpy()` dentro de `ferramentas()`. Parece
inofensivo — é só ler a versão. Mas:

- `ferramentas()` é chamada **18 vezes** por leitura de estado (status, resumo, espelhar,
  preparar, diagnóstico, a página, o chat);
- quando a pasta não tem versão no nome, a versão sai de **executar** `scrcpy --version`;
- no Windows cada execução é um processo, e o antivírus escaneia o executável;
- e `procurarAparelhos()` roda **a cada 2 segundos** enquanto o celular está conectado.

Uma função de leitura que executa processo, multiplicada por 18, dentro de um laço de 2 s.

### A regra que faltava

**Leitura de estado não executa nada.** Ela lê o que já está sabido:

- versão pelo **nome da pasta**, quando existe;
- senão, **cache** (por caminho + data de modificação) preenchido uma única vez.

Quem mede de propósito é o `celular.status` — que a página chama **uma vez** ao entrar na aba —
e o `preparar`, que precisa medir o que acabou de instalar. Todos os outros leem o cache.

### Duas correções de front no mesmo dia

1. o `celular.status` saiu de dentro de `procurarAparelhos` (laço de 2 s) para um `useEffect`
   próprio de entrada na aba;
2. o teste novo garante o contrato: **`ferramentas()` com 18 chamadas e `_rodar` armado para
   falhar** — se alguém puser execução ali de novo, a suíte acusa.

### O padrão, terceira vez seguida

0.99.24, 0.99.25 e 0.99.26 tiveram a mesma forma: uma correção criou o defeito seguinte
porque ninguém perguntou *"quantas vezes isso roda?"*. A correção certa não foi mais código —
foi tirar a execução do caminho quente.

## 0.99.27 — o cache que guardava o fracasso, e a tela que não dizia a versão

O dono mandou três imagens sem escrever nada. Elas bastaram:

1. o toast **"Abri o espelhamento — ... --video-codec h265 --keep-active"**;
2. a página **Máquina sem nenhuma linha com o número do scrcpy**;
3. a janela **SM-A346M preta**, outra vez.

Reproduzi as três no código, uma por uma. Nenhuma era o celular.

### 1. O cache que guardava a falha para sempre

Na 0.99.26 eu passei a medir a versão uma vez e guardar. Mas gravei o resultado
**inclusive quando não havia resultado**:

```python
_CACHE_VERSAO[caminho] = (marca, medido)   # medido = None quando falhou
```

E a primeira medição é justamente a pior possível: acontece quando o antivírus
está escaneando o `scrcpy.exe` recém-baixado. Ela estoura por tempo, e o `None`
ficava **colado no arquivo** — porque a data de modificação nunca mais muda. Daí
em diante: a tela não mostrava número, e o `espelhar` recusava para sempre.

**Falha é transitória e não se guarda. Só o sucesso.**

### 2. A recusa que dependia de duas medições

A recusa do scrcpy velho (0.99.23) exigia duas coisas no mesmo pedido: a versão
do `scrcpy` **e** o Android do aparelho. A segunda é um `adb shell getprop` — o
processo mais frágil dos dois. Quando ele estoura, `props` fica vazio, o teste
de Android 16 responde falso, e **o aviso desaba inteiro**.

Foi o que o toast do dono mostrou: 3.3.1 na mão, janela preta aberta.

O erro foi de raciocínio: usei a versão para *decidir* e o Android para
*precisar*. Uma versão sabidamente abaixo da 3.3.4 já basta para recusar — e o
que já se sabia do aparelho agora fica lembrado por serial, então um `getprop`
que falhe depois não apaga a resposta anterior.

**Versão desconhecida continua exigindo Android 16**: num aparelho antigo a
3.3.1 funciona bem, e recusar ali seria inventar defeito. A suíte me corrigiu
nisso — a minha recusa larga quebrou 14 testes legítimos.

### 3. A linha que sumia

```tsx
{!!ferramentasCelular?.versao_scrcpy && ( <p>scrcpy {…}</p> )}
```

Sem número, a linha **não existia**. O dono via o espelhamento recusado e nenhuma
explicação: o silêncio parecia "está tudo bem". Agora aparece `scrcpy instalado —
ainda não medi a versão`, com o botão.

### 4. A versão que ele nunca via

Ele mandou três prints de correções que eu tinha acabado de commitar, e nenhuma
aparecia. A versão existia no rodapé da barra lateral — e na tela de 1024 px o
rodapé fica **atrás da barra de tarefas**. O aviso do topo? `display: none`
abaixo de 1240 px.

Ou seja: o único lugar que diria "a tela que você está vendo é a 0.99.24, o
servidor é a 0.99.27" estava escondido exatamente na tela dele.

Agora o topo mostra `v0.99.27` sempre, e em âmbar — `v0.99.27 · TELA v0.99.24
(velha)` — quando o build não chegou. A decisão ficou numa função pura
(`estadoDaVersao`), testada, em vez de espalhada em JSX.

### O padrão, quarta vez

0.99.24: uma pasta renomeada. 0.99.25: uma medida apagada. 0.99.26: um processo
no laço. 0.99.27: um fracasso no cache.

Todas da mesma família: **eu trato o resultado da minha otimização como se fosse
a verdade**. O cache não é a verdade; o disco é. A recusa não é a verdade; o
dispositivo é. E a tela que ele vê não é a que eu commitei.

## 0.99.28 — o código que nunca saiu da minha máquina

O dono escreveu quatro palavras: **"nao deu de novo"**. Junto, quatro prints com o
mesmo toast velho, a janela preta e — o detalhe decisivo — **nenhuma versão no
topo da tela**, que a 0.99.27 tinha acabado de colocar lá.

Se o código novo estivesse rodando, o topo teria número. Não tinha.

### A causa

O JARVIS roda a interface **embutida**: `web-dist/`, versionada de propósito,
para funcionar sem Node. O `dist/` é gerado e está no `.gitignore`.

Em quatro versões seguidas eu rodei:

```bash
npm run build        # escreve em dist/  -> ignorado pelo git
```

O `web-dist/` — o único que o `atualizar.bat` baixa — continuou com o
**JavaScript da 0.99.22**. E o `versao.json` dele, que eu atualizava com um
script, dizia 0.99.27.

Resultado: o teste `test_a_interface_embutida_do_repositorio_tem_carimbo`
**passava**, comparando número com número, enquanto dentro da pasta o código era
de quatro versões atrás.

### O que eu fazia com a evidência

Cada print que o dono mandava, eu respondia com uma correção de backend e uma
teoria nova sobre o celular. A evidência de que **nada chegava** estava nos
prints desde a 0.99.24: o mesmo toast, o mesmo caminho plano, a mesma janela
preta. Eu não olhei para o que era constante — olhei para o que era diferente.

### As três travas

1. **O bundle tem de conter os textos das versões novas** —
   `test_a_interface_embutida_nao_e_mais_velha_que_o_codigo`.
2. **O conteúdo de `web-dist` tem de ser o do `dist`** — hash de `assets/`,
   comparado em `test_a_interface_embutida_do_repositorio_tem_o_conteudo_do_build`.
3. **A API compara conteúdo, não número** — `interface_web.carimbo_dos_assets`
   grava `assets.sha256` no build; `/api/health` devolve `interfaceVelha`, o
   `conferir-versao.bat` explica, e o topo da tela mostra
   `v0.99.28 · TELA VELHA` em âmbar.

### O padrão, quinta vez — e a diferença

0.99.24: uma pasta renomeada. 0.99.25: uma medida apagada. 0.99.26: um processo
no laço. 0.99.27: um fracasso no cache. 0.99.28: **o produto não saía daqui.**

As quatro primeiras eram defeitos no que eu escrevia. Esta é diferente: é um
defeito no que eu **entregava**. O código estava certo e não chegava. Pior: o
teste que existia para pegar isso media a coisa errada, e eu confiei nele.

A lição que fica não é "rodar o comando certo" — é que **verde no teste não é
prova de que o dono recebeu**. A prova é o artefato que viaja.

## 0.99.29 — o JARVIS não ouvia o scrcpy

A 0.99.28 finalmente chegou: o dono mandou o print com **`v0.99.28` no topo**.
Aí ele mandou o **console do scrcpy**, e o console entregou o culpado em seis
linhas:

```
INFO: Renderer: direct3d
INFO: D3D11VA not available: the renderer is not Direct3D 11
INFO: D3D11VA interop unavailable
INFO: Interop: software
INFO: Video decoding: software
ERROR: Frame update failed          <- repetia sem parar
```

Traduzindo: o scrcpy 5.x estava **rodando**, o aparelho estava **conectado**, o
servidor estava **de pé**, e o quadro era **decodificado** — mas o renderizador
**Direct3D 9** (o padrão do scrcpy no Windows) não conseguia desenhar. Janela
preta, com a versão certa.

### O que faltava não era correção: era escuta

```python
subprocess.Popen(argumentos, shell=False, close_fds=True)
return {"aberto": True, "resposta": "Abri o espelhamento ..."}
```

O JARVIS abria o processo e ia embora. **Nenhuma daquelas seis linhas chegava a
ele.** Por isso, cinco versões seguidas, a resposta dizia "abri, a janela deve
aparecer" enquanto o dono olhava uma tela preta — e eu procurava o defeito no
aparelho, na versão, no cache, no build, em tudo menos em **ouvir**.

### Agora

1. o `espelhar` lê a saída por 3 s (numa thread — `readline` bloqueado
   transformava 3 s em 30);
2. se aparecer `Frame update failed` ou `D3D11VA not available`, **fecha** a
   janela que não desenha e reabre com `--render-driver=opengl`;
3. se o OpenGL também falhar, tenta `software`;
4. a resposta diz qual renderizador foi usado, e a tela mostra
   `Renderizador do PC: opengl`;
5. se nenhum funcionar, o veredito é **driver de vídeo do PC** — não o celular.

### O que este caso ensinou sobre os anteriores

As cinco versões anteriores foram perseguição a um defeito que mudava de lugar.
Esta mostrou por quê: **o programa não olhava para o resultado do que ele mesmo
fazia**. Ele abria e afirmava sucesso. O dono era o único lendo a saída — e por
isso ele sabia mais do que eu.

A regra vale para o resto do projeto: **quem abre um processo, lê o que ele
diz.** "Abri" não é resultado; imagem na tela é.

## 0.99.30 — eu fechava a janela que funcionava

O dono respondeu em nove palavras:

> abriu imagens no segundo que gerei mas se fechou

A 0.99.29 **funcionou**. O `--render-driver=opengl` desenhou a imagem. O que ele
viu fechar no terceiro segundo não foi o scrcpy: **era este código**.

```python
_MARCAS_DE_RENDERIZADOR_RUIM = (
    "d3d11va not available",   # <- isto não é erro
    ...
)
```

`D3D11VA not available: the renderer is not Direct3D 11` é uma linha
**informativa**: diz que a decodificação não usou a GPU e caiu para software. O
scrcpy a imprime **também com `opengl`** — que desenha perfeitamente. Eu a li
como "renderizador ruim", esperei 3 s e matei a janela. E, para fechar o
quadro, devolvi a ele: *"atualize o driver de vídeo do PC"*.

**A máquina dele nunca teve defeito. O defeito era eu classificando uma
mensagem informativa como falha e matando o processo que estava certo.**

### O que mudou

1. **Só falha de desenho é falha.** `Frame update failed`, `Could not create
   renderer`, `Renderer couldn't recover`. Informativo não entra na lista.
2. **Falha isolada não é janela preta.** O scrcpy se recupera de um solavanco e
   segue desenhando; foi o laço do console dele que provou o defeito. Agora são
   precisas **duas** ocorrências, não uma.
3. **O que desenhou fica lembrado.** `storage/celular.json` guarda, por
   instalação do scrcpy, o renderizador que mostrou a imagem: o próximo clique
   abre **direto** com ele, sem 3 s de janela preta e sem reabrir.
4. **Nada de culpar o PC.** A frase de falha total não manda mais atualizar
   driver de vídeo.

### A lição

Três versões seguidas erraram o **mesmo alvo por lados opostos**:

| versão | erro |
|---|---|
| até 0.99.28 | não lia a saída do scrcpy |
| 0.99.29 | lia, e lia **demais**: tratava aviso como falha e matava a janela boa |
| 0.99.30 | lê o que é falha — e deixa viva a janela que desenha |

O padrão comum: **agir sobre o processo em vez de olhar o resultado dele**. Abrir
não é resultado; desenhar é. E aviso não é erro.

## 0.100.0 — a imagem chegou; o atraso é outra coisa

A 0.99.30 fez a janela desenhar. O dono olhou a janela com a imagem dentro e
escreveu a frase que abre esta versão:

> **agr ta mostarndo imagem o problema e o delay de telha do celular para o pc o
> celular responde rapido mas o pc demora para mostrar a imagem**

Duas coisas na mesma frase, e só uma delas é elogio. A imagem apareceu. O atraso
não é "o scrcpy é lento" — é o que o console do PC dele já vinha dizendo desde a
0.99.29 e que eu **classifiquei como aviso e ignorei**:

```
INFO: D3D11VA not available: the renderer is not Direct3D 11
INFO: Interop: software
INFO: Video decoding: software
```

Sem aceleração de vídeo, o PC decodifica e desenha cada quadro no processador.
O A34 manda a tela inteira (1080×2340) a até 120 quadros por segundo. O
processador não acompanha, os quadros ficam na fila e a imagem chega atrasada —
enquanto o aparelho, do lado dele, responde na hora. A documentação do scrcpy
diz a mesma coisa em uma linha: *"menos pixels = menos carga para a CPU e,
portanto, menos atraso"*.

### O que mudou

1. **Modo rápido.** `celular.espelhar` abre com `--max-size=1024 --max-fps=30
   --video-bit-rate=4M` quando sabe que este PC decodifica por software. A mesma
   tela, com um quinto dos pixels e no máximo 30 quadros por segundo.
2. **O console vira memória.** `storage/celular.json` guarda `sem_aceleracao`
   por instalação do scrcpy: o próximo clique já abre no modo certo, sem o dono
   pedir nada. É a mesma ideia da memória do renderizador — descobrir uma vez,
   acertar depois.
3. **Pista para o primeiro espelhamento.** Antes de saber qualquer coisa, PC com
   até 4,5 GB de RAM já abre no modo rápido (o dele reporta 3,7 GB). É só uma
   pista: depois, quem manda é o console.
4. **Silêncio não é prova.** A ausência de "software" não grava "tem
   aceleração". Só a linha que **nomeia** a aceleração (D3D11VA sem a ressalva)
   faz isso.
5. **Não esperar à toa.** A leitura da saída do scrcpy para assim que a falha
   está provada: 0,5 s em vez de 3 s por tentativa. No **sucesso** ela continua
   esperando o prazo inteiro — `Renderer:` e `Texture:` saem *antes* do primeiro
   quadro, e sair cedo declararia "desenhou" numa janela que ia ficar preta.
6. **O dono escolhe.** `modo="qualidade"` devolve a tela inteira; `modo="rapido"`
   força o modo rápido.

### A lição

| versão | erro |
|---|---|
| até 0.99.28 | não lia a saída do scrcpy |
| 0.99.29 | lia, e lia **demais**: tratava aviso como falha e matava a janela boa |
| 0.99.30 | lê o que é falha — e deixa viva a janela que desenha |
| 0.100.0 | lê o que é **informação**: `Video decoding: software` não é erro, é a explicação do atraso |

O padrão das três primeiras era agir sobre o processo sem olhar o resultado. O
desta é o avesso: o resultado estava certo (a imagem aparece) e o **aviso** que
eu ignorei era a explicação do que faltava. Aviso ignorado não vira nada; vira
atraso.

E a parte que não cabe em teste: **o atraso não pode ser medido daqui**. O que
foi medido é a espera que era minha (3,0 s → 0,5 s). O resto é conta de pixels e
quadros — a redução de carga é certa, o ganho em milissegundos na tela dele só
ele pode dizer.

## 0.100.0 — a lista de dinheiro, como ficha e não como documento

O dono mandou nove repositórios (trading, conteúdo, automação) e três pedidos:
**o que presta e o que é furada**, **qual caminho vale começar** e — a frase que
define o recorte — *"quero o JARVIS fazendo isso por mim"*.

Um documento solto responderia ao primeiro e deixaria os outros dois para trás.
Um catálogo de programas responderia ao segundo e mentiria no terceiro: nenhum
daqueles programas roda sozinho no PC dele.

O que entrou no código:

- **`server/mercado.py`** — a única coisa da lista que cabe no PC e no orçamento:
  ler preço. Cotação da B3 pela brapi.dev, câmbio pela AwesomeAPI, só com
  `httpx` (que já estava lá). Quatro skills: `mercado.cotacao`, `mercado.cambio`,
  `mercado.carteira`, `mercado.token`. **Modo leitura**: nenhuma delas compra,
  vende ou manda operar.
- **`ferramentas_fora.py`** — as nove fichas com o veredito **desta máquina**:
  roda, não roda, por quê, quanto pesa, por onde começar. E `plano_do_dinheiro()`,
  que responde à pergunta que o dono fez — não "o que existe", mas **por qual
  eu começo**.
- **O que já existia e foi ligado à resposta**: `conectores` (IMAP lê o Gmail),
  `correio` (triagem), `acoes.enviar_email`, `habilidades.importar` (as skills de
  day trade são texto: 200 KB, não instalam nada).

O veredito em uma linha: **bot operando sozinho não é o primeiro passo** — exige
corretora com API, chave e dinheiro em risco, e a decisão de arriscar dinheiro
não é de um programa. O que paga primeiro é publicar com constância (conteúdo) e
decidir com preço na mão (trading) — e as duas coisas já funcionam hoje sem
instalar nada.

## 0.101.0 — a tela na vertical ou na horizontal, e o teclado que os jogos veem

O dono, com o espelho funcionando:

> **agr ta funcionando bem mas para melhorar crie um menu para poder deixar a
> tela na vertical ou na horizontal e tambem vou querer mapear o teclado no
> celular para poder jogar**

Duas coisas, e a segunda tem duas metades — uma que o scrcpy faz e outra que
ele **não** faz.

### A tela que gira é a do aparelho

O scrcpy tem `--orientation=90`, mas ele gira só a **imagem no PC**: o conteúdo
fica de lado. Para jogar, isso não serve. O que o dono pediu é o Android
girando o visor de verdade — que é o que o atalho `Alt+R` do scrcpy faz, e que
não tem opção de linha de comando.

O menu faz o mesmo, sem o dono decorar atalho:

```
cmd window user-rotation lock 0     # vertical
cmd window user-rotation lock 1     # horizontal
cmd window user-rotation free       # automática
```

`cmd window user-rotation` só existe do Android 12 em diante; em aparelho
antigo o caminho é o par `accelerometer_rotation` + `user_rotation`.

E a prova é a **leitura de volta**, não o código de saída do adb: um comando que
"passa" e não gira existe, e responder "pronto" nesse caso seria mentira. O
`settings get` devolve o valor como último token — alguns aparelhos escrevem
uma linha de aviso antes, e ler a linha crua como valor fazia toda leitura
virar "desconhecida".

### O teclado de jogos é o `uhid` — e só isso

`--keyboard=uhid` faz o aparelho ver um teclado **físico** de verdade (funciona
por Wi-Fi, ao contrário do `aoa`), que é o que os jogos que aceitam teclado
esperam. A escolha fica lembrada, como o renderizador e a aceleração.

**Mapear tecla → ponto da tela o scrcpy não faz.** Não é falta de esforço: o
scrcpy é um espelho, não um emulador. A ferramenta que faz isso é o QtScrcpy
(Apache-2.0, com editor visual de mapeamento), que é **outro programa**, com a
própria janela. O teste `test_o_espelho_nao_promete_mapeamento_de_teclas`
existe para a resposta do JARVIS não deixar isso no ar.

### A lição

O pedido tinha duas partes com naturezas diferentes: uma que cabia em uma
função, outra que cabia em uma frase honesta. Entregar a segunda como se fosse a
primeira — "mapeamento de teclas" no menu, sem mapeamento nenhum — faria o dono
abrir um jogo, apertar uma tecla e concluir que o JARVIS está quebrado.

## 0.102.0 — o primeiro tijolo do mapeamento de teclas

O dono, depois do menu da 0.101.0:

> **Um call of duty mobile um forza um need for speed e por ai vai ou jogos de
> luta**

Os quatro são jogos de **toque**. O `--keyboard=uhid` da 0.101.0 entrega um
teclado físico de verdade, e nenhum deles sabe o que fazer com um: o boneco só
anda com o dedo no vidro. O que falta é traduzir tecla em toque — e isso o
scrcpy não faz, porque ele é um espelho e não um emulador.

O que cabe aqui é o **primeiro tijolo**, e é de propósito que ele é pequeno: a
parte que não dá para testar sem o aparelho do dono.

### A conexão que toca

O scrcpy já sabe injetar toque — é assim que o clique do mouse vira toque. Ele
faz isso por uma conexão de controle com o `scrcpy-server` rodando no aparelho.
O JARVIS abre uma **segunda** conexão dessas, só de controle:

```
adb shell CLASSPATH=/data/local/tmp/scrcpy-server-jarvis-mapa.jar app_process / \
    com.genymobile.scrcpy.Server 5.0.1 scid=<hex> tunnel_forward=true \
    video=false audio=false control=true send_device_meta=false \
    send_dummy_byte=false clipboard_autosync=false cleanup=false power_on=false
adb forward tcp:0 localabstract:scrcpy_<hex>
```

O `video=false` é o que deixa a segunda conexão barata: sem vídeo, o servidor
usa a coordenada **crua** (não há transformação de imagem para desfazer) e o
aparelho não gasta nada decodificando. O jar tem nome próprio para o servidor
não tocar no `scrcpy-server.jar` do espelho principal, e `cleanup=false` para
ele não mexer em ajuste que não foi ele quem mudou.

A mensagem de toque tem **32 bytes**, e o formato foi lido na fonte do scrcpy
5.0.1 nas duas pontas (`app/src/control_msg.c` e
`server/.../ControlMessageReader.java`):

```
1 byte  tipo (2 = INJECT_TOUCH_EVENT)     1 byte  ação (0 descer, 1 soltar, 2 mover)
8 bytes id do ponteiro                    4 bytes x        4 bytes y
2 bytes largura da tela                   2 bytes altura da tela
2 bytes pressão (0xffff = 1,0)            4 bytes botão da ação   4 bytes botões
```

Os ids 100..109 são os dedos do JARVIS: o scrcpy reserva -1 para o mouse e -2/-3
para os dedos dele. São até 10, e o servidor transforma o segundo dedo em
`ACTION_POINTER_DOWN` sozinho.

### O que só a fonte pegou

Três coisas que nenhum teste com dublê alcança, porque o dublê não é o aparelho:

- **O nome do socket.** `DesktopConnection.java` diz
  `SOCKET_NAME_PREFIX = "scrcpy"` + `"_%08x"`. A primeira versão do código usava
  `scpy_` — sem o "rc". No aparelho real o túnel apontaria para um socket que
  não existe, e o teste pararia em "o servidor não atendeu". Hoje há um teste
  que fixa o nome.
- **A rotação.** O `user_rotation` sozinho mente: com a rotação automática
  ligada ele guarda o último valor travado, e o aparelho deitado na mesa
  responderia "0". A verdade é o `cur=` do `dumpsys window displays`, que já vem
  na rotação de agora; o `user_rotation` ficou como fallback.
- **A bolinha do toque.** O `--show-touches` do scrcpy só age pelo `CleanUp`,
  que só roda com `cleanup=true` — e aí o servidor mexe em mais coisa. O JARVIS
  liga o `show_touches` por conta própria e **restaura** como estava.

### O que o dono vê

No painel **Opções** do cartão do celular, o botão **Testar o toque**: com a
tela do aparelho acesa, o JARVIS faz um arrasto curto no meio da tela e a
bolinha branca aparece e desliza. O relatório mostra cada passo, e é esse
relatório que ele manda se algo parar. Com a tela apagada o teste **para antes**
de subir o servidor: o toque até entraria, mas não daria para ver — e um
"passou" que o dono não viu não vale.

### O que ainda não existe

Ler as teclas do PC sem atrapalhar o resto do teclado, e o mapa de botões de
cada jogo — que depende de onde os botões estão na tela do celular dele. A
`explicar()` da skill `celular.mapeamento` diz isso em vez de prometer, do
mesmo jeito que a 0.101.0 não prometeu pelo espelho.

`test_mapeamento.py` (**41**): os 32 bytes, a ordem dos passos, o túnel no
socket certo, dois dedos ao mesmo tempo, o dedo solto antes de fechar, a
bolinha restaurada, a tela girada, a tela apagada, a versão de scrcpy não
conferida, e o relatório que diz onde parou. Skill nova: `celular.mapeamento`
(**379** no total).

## 0.103.0 — o vigia do espelho, a palavra de ativação e o celular fora da rede

O dono, depois de duas versões de tijolo de mapeamento:

> **tava rodando tudo muito bem mas do nd a taxa de quadros caiu e ficou todo
> embaralhado, mas os proximos passos vai ser eu conseguir chamar o jarvis como
> se fosse um gloogle assistente e conseguir manter a conecçao mesmo sem estar
> na mesma rede**

Três pedidos, três entregas — e a mesma regra de sempre: o que só o aparelho
dele prova não entra como "pronto".

### 1. O vigia do espelho (`server/celular.py`)

O `espelhar` subia o scrcpy, lia o console por 3 s (`_ler_a_saida`) para saber
se a janela tinha imagem e ia embora. Depois disso, ninguém olhava mais: a
conexão podia cair, a imagem podia quebrar, e o JARVIS só saberia se o dono
reclamasse. Era exatamente o relato.

Agora `_ler_a_saida` recebe `destino`: a lista de linhas continua sendo
alimentada por uma thread daemon depois que a função volta, e o `espelhar`
registra o espelho (`_registrar_espelho`) e sobe a thread `vigia-do-espelho`
(`_vigiar_espelho`) — só quando o processo é um `subprocess.Popen` de verdade;
nos testes, que injetam um dublê, nada é registrado.

O console do scrcpy distingue três casos:

| O que o console diz | O que é | O que o vigia faz |
|---|---|---|
| `Device disconnected`, `Demuxer error`, `Server error`, `Connection reset/closed/aborted` | a rede caiu | `_recuperar_espelho`: de 5 em 5 s, por até 120 s, chama `espelhar(_automatico=True)` com as mesmas opções |
| `concealing N DC`, `error while decoding`, `Invalid NAL`, `corrupt`, `missing reference`, `Frame update failed`, `Could not decode/render frame` — **três vezes** desde a abertura | a imagem quebrou | mata a janela ruim e reabre no perfil `jogo` (720p/20 fps/3M); no máximo 2 vezes; na terceira, `desistiu` e pede print |
| nada, e o processo terminou | o dono fechou a janela **ou** o scrcpy morreu calado | `medir()`: com o aparelho ainda `device` no adb, é o dono fechando — marca `fechado` e não reabre; sem aparelho, trata como queda |

Um aviso de imagem sozinho não derruba nada: tropeço de Wi-Fi é um aviso,
"todo embaralhado" é uma fila deles (`_VIGIA_RUINS_PARA_DEGRADAR = 3`).

Cada espelho aberto é uma **geração** (`_ESPELHO["geracao"]`). O dono clicando
Espelhar de novo abre geração nova, e o vigia antigo sai do caminho no primeiro
`dormir` — sem isso, dois vigias se disputariam. `estado_do_espelho()` devolve
`aberto`, `saude`, `motivo`, `serial`, `perfil`, `reaberturas`, `qps`,
`pulados` e as últimas 12 linhas do console; o `celular.status` carrega isso, e
a tela mostra em Máquina → Opções (`lerSaudeDoEspelho`, relida a cada 5 s
enquanto o espelho está aberto).

`--print-fps` passou a ser sempre ligado: é ele que enche `qps` e `pulados`.
O perfil `jogo` é o `leve` com menos ainda, e existe só para a reabertura.

### 2. A palavra de ativação (`palavraDeAtivacao.ts`, `useEscutaContinua.ts`, `fala.ts`)

`encontrarAtivacao` procura a palavra na frase e devolve o que veio **depois**
dela — na última ocorrência, com acento ou sem, colada em pontuação ou não.
"jardim", "jarra" e "jarvisão" não chamam; "Jarvez", "Charvis", "Darvis" e
"Travis" chamam, porque é assim que o reconhecedor escreve "Jarvis" em
português.

O hook mantém o reconhecimento do navegador (`SpeechRecognition`/`webkit`,
Chrome e Edge) em `continuous`, `pt-BR`, só resultados finais:

- "Jarvis, que horas são?" — uma frase, um pedido.
- "Jarvis" sozinho — bip e janela de 12 s; a frase seguinte é o pedido.
- Enquanto o JARVIS fala, o reconhecimento é **abortado** e religa no fim: a
  resposta falada contém "JARVIS" e, sem isso, ela mesma chamaria o JARVIS de
  novo, em laço.
- Pedido com o JARVIS ocupado fica guardado e sai quando ele termina.
- Erro que não passa sozinho desliga e diz o que fazer: permissão negada,
  contexto inseguro (`http://` numa rede), três falhas de rede seguidas.

`enviarPorVoz` marca o pedido como falado e a resposta sai em voz alta, em
pedaços de até 180 caracteres (`dividirParaFalar`): o `speechSynthesis` do
Chrome corta fala longa, e um pedaço que nunca termina deixaria o microfone
surdo. Cada pedaço tem um prazo de segurança.

### 3. O celular fora da mesma rede (`fora_da_rede.py`, `celular.fora-da-rede`)

Fora do mesmo Wi-Fi não há mDNS nem rota: quem atravessa é um túnel. O
Tailscale dá um IP fixo da faixa `100.64.0.0/10` ao PC e ao celular, e é por
ele que o `adb` conversa.

- `estado_do_tunel` lê `tailscale status --json` e nunca levanta: devolve
  `instalado`, `conectado`, o IP da máquina e os aparelhos (com `celular` para
  `OS == "android"`).
- `diagnosticar` monta só os passos que faltam. `seriais_por_tunel` reconhece
  no `adb devices` o serial `100.x.y.z:porta` — o aparelho já ligado pelo túnel.
- `conectar` escolhe o celular pelo nome/IP do túnel, exige a porta da
  Depuração sem fio (que só aparece na tela do aparelho) e chama
  `sem_fio.conectar`, que só responde `ok` com o aparelho `device`.

O JARVIS não instala o túnel (conta do dono, permissão de administrador) nem
adivinha a porta. A resposta leva `limites`: o `adb` por túnel com o celular em
4G não foi rodado no aparelho dele.

### Testes

`test_celular_espelho.py` (**26**): o console lido como queda e como imagem
ruim, o limiar de três avisos, a reabertura com as mesmas opções, a janela
fechada pelo dono que não reabre, o processo morto sem aparelho, a contagem de
reaberturas, o prazo, a desistência, a geração nova, o estado, o `--print-fps`,
o perfil `jogo`, o `offline` que tenta reconectar e o `celular.status`.
`test_fora_da_rede.py` (**43**): o túnel instalado/parado/fora do ar, a faixa
`100.64.0.0/10`, os passos, a escolha do aparelho, a porta inválida, a recusa
do adb, o dry-run da skill e o roteamento (as frases do dono chegam na skill; as de
`celular.sem-fio` não são roubadas). Web: **320** (28 da palavra, 9 da fala, 6 da saúde
do espelho). Skills: **380**.

## 0.103.1 — o passo a passo do Tailscale dentro da skill

O dono aceitou o embed e voltou com um medo:

> **sim mas vi q iisso tem plano gratuito ou seja limitado uma hr vai acabar**

A resposta não podia ser só "não é assim": tinha que estar **na skill**, para
que ele perguntasse "celular fora da rede" no chat e recebesse o que fazer.

### O que a resposta diz

`PLANO_GRATUITO` e `PERMANENTE` (`server/fora_da_rede.py`) são listas de
frases, e `montar_passos` passou a escrever o passo do celular mesmo quando o
túnel ainda não está instalado no PC — antes o passo do aparelho só aparecia
depois do login do PC, e era justamente nessa hora que o dono perguntava.

`diagnosticar` e `conectar` devolvem `permanente`, `sobre_o_plano` e
`mensagem`. A `mensagem` existe porque o formatador genérico do chat
(`formatar_resultado`) **ignora lista e dicionário**: sem ela, a tela mostrava
só `ok`, `resumo` e `ligado_por_tunel` — os passos nunca chegavam. O
`_formatar_fora_da_rede` devolve a `mensagem` inteira, cortada em
`LIMITE_RESPOSTA`.

O plano gratuito, pela página de preços da Tailscale lida em 08/12/2026:
Personal é **$0 "Free forever"**, e os 1.000 minutos por mês são só para
recursos efêmeros (CI/CD, pods de Kubernetes). PC e celular são dispositivos
de usuário, ilimitados. **Não existe limite de 1 hora.**

### O "sim, pode" que não devia existir

Ao testar a resposta de ponta a ponta, o chat respondeu ao diagnóstico com
*"baixa, grava ou executa algo… Responda “sim, pode”"*. A skill declara
`acoes_que_confirmam=("conectar",)`, e a API (`app.py`) já respeita isso por
`precisa_confirmar`; o chat, não: `entrada_de_skill` lia só
`requiresConfirmation` e `_executar_skill` perguntava para a skill inteira.
Não era só do `celular.fora-da-rede` — o `celular.sem-fio` sofria do mesmo:
`listar`, `estado` e `explicar` pediam confirmação.

`Entrada` ganhou `acoes_que_confirmam` e `_pede_confirmacao` repete a regra
de `precisa_confirmar`, inclusive o caso sem ação explícita (quem manda é o
padrão do formulário). `conectar`, que roda `adb connect`, continua esperando
o "sim".

### Testes

`test_fora_da_rede.py` (**50**): os 43 da 0.103.0, mais o passo do celular sem
túnel no PC, a permanência, o plano gratuito, o `conectar` com plano e
permanência, a `mensagem` que o chat mostra (com `formatar_resultado`), a
pergunta do dono de ponta a ponta (`atender`) e o `conectar` que ainda pede o
"sim".

## 0.103.1 — o botão de voz que não volta em silêncio

O dono mandou três prints do celular em `localhost:8000`: o botão do meio em
"Estou ouvindo." e, dez segundos depois, "Como posso ajudar?" — sem aviso, sem
texto. A frase: *"Acho q o áudio no celular ainda nao está funcionando"*.

O sintoma é o de 0.99.16 (*"meu áudio do Chrome não funciona, mas quando
atendo uma ligação funciona; nem mandar áudio no WhatsApp"*), e a causa
continua sem medida: o reconhecedor do navegador encerra a sessão e o
`useSpeechInput` voltava para o estado ocioso sem dizer nada.

### O que o hook faz agora (`src/hooks/useSpeechInput.ts`)

| Situação | Antes (0.103.0) | Agora |
|---|---|---|
| sessão termina sem texto | volta para "Como posso ajudar?" | relatório na tela + medição do microfone |
| `no-speech` (o Android encerra a cada pausa de ~3 s) | fim da tentativa | recomeça sozinho, até 3 vezes |
| texto só provisório, sem resultado final | descartado | enviado |
| reconhecedor que não devolve nenhum evento | "ouvindo" para sempre | relógio de 15 s → relatório |
| dois reconhecedores abertos (botão do meio + conversa + escuta) | disputavam o microfone | um dono por vez (`lib/microfone.ts`) |
| causa no áudio do aparelho | o dono teria de pedir o diagnóstico | o servidor lê o `dumpsys audio` e o relatório mostra |

A medição (`lib/medirMicrofone.ts`) abre o microfone com cancelamento de eco,
supressão de ruído e ganho automático **desligados** — com eles o Android
"corrige" o sinal e um microfone mudo vira ruído de fundo —, lê o sinal por
2,5 s com um `AnalyserNode` e solta o microfone no fim. `medirCom` recebe o
analisador de fora, então o laço é testado sem navegador; `abrirAnalisadorDoMicrofone`
é a única parte que toca em `getUserMedia`.

`lib/vozDiagnostico.ts` decide: o código do reconhecedor, o contexto da página
e a medição viram uma causa (`mudo`, `baixo`, `microfone-ocupado`,
`sem-permissao`, `sem-rede`, `nao-ouvi`, `sem-resposta`…) e um texto que o dono
entende. A tabela inteira é testada — inclusive que nenhuma causa vira "não
consigo ouvir" genérico.

### A leitura do aparelho, que não podia dizer "normal" sem ter lido

`POST /api/voz/falha` roda `diagnostico_de_audio_do_celular` (o `dumpsys audio`
da skill `celular.audio`, só leitura) numa thread com prazo de 20 s, guarda a
última leitura por 15 s e responde `lido: False` quando não há aparelho.

A leitura de 0.99.16 procurava `mode:` e a primeira linha `Devices:`. O Android
12+ não imprime nenhuma das duas assim: o modo vem como
`mAudioModeOwner: AudioModeInfo: mMode=MODE_NORMAL` e `Devices:` é o aparelho
de **um** fluxo de volume. O resultado era `modo: ""` → "o áudio está normal"
sem ter lido nada. Agora `_modo_do_audio` e `_dispositivos_do_audio` leem os
formatos que existem (`mMode=`, `mode:`, `Devices:`,
`Connected devices:`, `mBluetoothName=`, `mScoAudioState:`; o `Current:`,
que a 0.103.1 chegou a ler, saiu na 0.103.2 — ver adiante), ficam de fora da
lista de dispositivos *disponíveis* do `AudioPolicyManager` (o que o aparelho
suporta não é o que está plugado) e `_interpretar_audio` só diz "normal"
quando leu o modo — quando não leu, diz que não conseguiu.

### Testes

`test_voz_falha.py` (**17**): a rota com e sem aparelho, o `adb` que estoura, as
causas que não pedem leitura, a página de fora recusada (CSRF), a medida fora da
escala, duas falhas em sequência virando um `adb shell` só, e a leitura dos
formatos real e antigo — com o `Ringer mode: NORMAL` que não pode virar modo de
áudio e a lista de disponíveis que não pode virar fone fantasma. Web: **371**
(+51: `vozDiagnostico` 28, `medirMicrofone` 15, `microfone` 8).

## 0.103.2 — a leitura do áudio que olhava a tabela de volumes

O dono mandou o print do relatório da 0.103.1 no celular (`v0.103.1`, 07:51):
*"O microfone não entregou som"*, *"pico 1%"* e, em "No aparelho", a lista
`earpiece, speaker, bt_sco, bt_sco_hs, bt_a2dp, ble_headset, speaker(2),
bt_a2dp_hp, bt_a2dp_spk, remote_submix, headset, headphone, usb_headset,
ble_broadcast`.

### `Current:` não é o que está plugado

No Android 12+ cada fluxo de volume imprime `Current:` com **todos** os
aparelhos para os quais ele guarda volume — plugados ou não. A 0.103.1 lia
essa linha em `_dispositivos_do_audio` como estado de conexão, e por isso
dizia "o aparelho acha que há um fone/áudio externo ativo" para um celular sem
fone. O texto cru do print foi o que denunciou: a lista é a tabela de volumes.

Agora só contam `Devices:` (o aparelho do fluxo), `Connected devices:`,
`mBluetoothName=`, `mBluetoothHeadsetDevice:`, `mScoAudioState:` (≠ INACTIVE)
e `DeviceInfo:` — a mesma lista que a seção anterior já usava, sem `Current:`.

### A prova vai junto com a conclusão

`linhas_de_audio(texto, limite=4)` devolve as linhas do `dumpsys` que a leitura
usou (`Devices:`, `mMode=`, `mode:`, `mBluetoothName=`,
`mBluetoothHeadsetDevice:`, `mScoAudioState:`, `DeviceInfo:`; no máximo 4,
cortadas em 110 caracteres, sem repetir). `audio_do_celular`,
`_interpretar_audio` e `diagnostico_de_audio_do_celular` carregam `linhas`, e
`POST /api/voz/falha` as repassa — inclusive respondendo `linhas: []` quando
não leu. O relatório da tela mostra as linhas em "O que o aparelho respondeu".

### O relatório que o dono lê

- `limparMarcacao` tira `**`, `*` e crase: o cartão é texto puro, e a marcação
  do chat aparecia crua.
- `motivoDoNavegador` traduz o código do reconhecedor ("não ouviu fala", "a
  sessão terminou sem aviso", "o sistema não entregou áudio", "sem rede",
  "permissão negada"); código desconhecido aparece como veio.
- `juntarPassos` acrescenta os passos do servidor sem repetir os da tela
  (ignorando marcação, caixa e espaço sobrando).
- **Testar de novo** (`medirDeNovo` no hook): a medição de 2,5 s roda depois da
  falha, sem garantia de que o dono estava falando — "pico 1%" pode ser "não
  falei" ou "microfone mudo". A segunda medição dura 3,5 s e é a que separa os
  dois. `medirEClassificar` passou a ser o caminho único das duas.

### Testes

`test_voz_falha.py` (**25**, +8): o `dumpsys` do print do dono não vira fone;
o fone de verdade no inventário continua sendo lido com a tabela de volumes na
frente; `Devices: headset` ainda manda; as linhas da prova (sem `Current:`,
com limite e sem repetição); a rota devolve `linhas` e não inventa quando não
leu. Web: **382** (+11 em `vozDiagnostico`: marcação, motivo do navegador,
passos sem repetição, o relatório sem asterisco e o "Testar de novo" no caso
mudo). Skills: **380**.

**Não testado:** nada rodou no Galaxy A34 do dono. A causa do microfone mudo
continua sem prova no aparelho.

## 0.103.3 — a tela que se fechou na horizontal

O dono: *"o celular tava na horizontal ai quando fui entrar no jogo a tela se
fechou"*. Os prints de 08/12 (`v0.103.1`): 07:53 e 07:57 com o diálogo do
Windows "scrcpy.exe parou de funcionar" e a janela `SM-A346M (Não está
respondendo)` preta; 07:54 com o Testar o toque parando em `[WinError 10053]
Uma conexão estabelecida foi anulada pelo software no computador host`.

O que os prints provam é que o scrcpy travou ou morreu e que o socket de toque
foi abortado do lado do PC. O que não provam é a causa: o console do scrcpy
não diz nada de um travamento (e `poll()` diz que o processo está vivo), e o
log do servidor de toque não chegava ao relatório. A leitura do código do
scrcpy 5.0.1 e do JARVIS não achou defeito conhecido que case "horizontal +
travamento" — a 0.103.3 não afirma causa: dá ao JARVIS os dois instrumentos
que faltavam.

### 1. O vigia que enxerga a janela travada (`server/celular.py`)

- `janela_do_scrcpy_respondendo(pid)` — `True` (responde), `False` (o Windows
  a considera travada) ou `None` (não há como saber). É `IsHungAppWindow`, a
  mesma função do shell que põe "(Não está respondendo)" no título; só leitura,
  por `ctypes`, fora do Windows devolve `None`.
- Sem janela para olhar, o console decide: com `--print-fps` o scrcpy escreve
  uma linha por segundo (no Windows ele desliga o buffer de saída de propósito,
  e o contador imprime mesmo sem quadro novo, "0 fps"), então
  `_VIGIA_SILENCIO_MAXIMO` (15 s) sem nenhuma linha é travamento;
  `_VIGIA_SILENCIO_INICIAL` (45 s) é a paciência antes da primeira linha.
- `_vigiar_espelho` ganhou `eventos` e `janela` por parâmetro (o resto do
  vigia é testado sem Windows). O scrcpy que **morre sozinho** — código de
  saída diferente de zero com o aparelho ainda `device` — entra no mesmo
  caminho (`saude="morreu"`); a janela que o dono fechou (código 0) continua
  não sendo reaberta; o código 2 sem accuse no console é queda.
- `_tratar_travamento` fecha a janela morta, espera 1 s, lê
  `eventos_do_windows_do_scrcpy` (`wevtutil qe Application`, erros e avisos dos
  últimos 15 min, no máximo 40, só o que fala do scrcpy;
  `_resumir_eventos_do_windows` identifica a descrição pela forma — um
  cabeçalho sozinho na linha — e por isso funciona com o Windows em português)
  e reabre: 1ª vez com as mesmas opções, 2ª no perfil `jogo`, na 3ª
  (`_VIGIA_MAX_TRAVAMENTOS` = 2) desiste e mostra o que o Windows registrou.
  O dono abrindo de novo zera a contagem.
- `estado_do_espelho()` devolve `travamentos`, `eventos` e `codigo_de_saida`.

### 2. A conexão de toque que cai (`server/mapeamento.py`)

`SessaoDeToque.evidencias()` mede, na hora em que o envio falha, o que ficou de
pé: se o servidor de toque do aparelho continua rodando (e com que código
morreu), o estado do aparelho no adb, se o túnel `adb forward` continua aberto,
as linhas do `logcat` que falam do scrcpy e o console do servidor — cada
pergunta com o seu prazo (`_PRAZO_DA_EVIDENCIA` = 4 s) e sem derrubar o
relatório quando o adb não responde. `_enviar` e `testar` põem isso no erro e
em `log`, e a tela mostra em "O que eu medi logo depois". É o que separa
"o servidor de toque morreu", "o túnel sumiu (outro adb reiniciou o servidor do
PC)" e "o aparelho desconectou".

### 3. Tela

`opcoesEspelho.ts`: saúde `travado` e `morreu` (pedem atenção), `eventos` do
Windows, e o motivo sempre junto das medições. `MaquinaPage.tsx` mostra os
eventos e o `log` do teste do toque; `maquina.css` estiliza os dois.

### Testes

`test_celular_espelho.py` (**42**, +16): a janela que não responde é fechada e
reaberta (e o pid certo é perguntado); a que responde com o console calado não
é morta; a partida lenta não é travamento; o scrcpy que morre sozinho não é
tratado como janela fechada; a segunda vez reabre mais leve; a terceira desiste
com o que o Windows registrou; o código de desconexão é queda; o resumo dos
eventos em inglês e em português; fora do Windows (e sem Win32) não há como
saber. `test_mapeamento.py` (**45**, +4): a conexão que cai no envio mede o
que ficou de pé, a evidência diz quando o servidor de toque morreu, o adb que
falha não derruba o relatório, e o relatório de falha traz o que foi medido.
Web: **385** (+3 em `opcoesEspelho`). Skills: **380**.

**Não testado:** nada rodou em Windows de verdade nem no Galaxy A34 do dono —
`IsHungAppWindow` e `wevtutil` foram testados com dublês. A causa do travamento
continua sem prova.

## 0.104.0 — o jogo no celular: reconhecer e adaptar os controles

O dono: *"faça o jarvis reconhecer o jogo e se adaptar ao meu jogo pfv"*. E
escolheu como: **a tecla do PC vira toque no botão do jogo**, e a posição de
cada botão é aprendida **do próprio toque dele** no aparelho. O jogo não é
Mortal Kombat e o nome ainda não foi dito — o JARVIS não precisa do nome: ele lê
o app que está na frente da tela.

### 1. Ler o toque do aparelho (`server/toque_do_aparelho.py`)

`dumpsys input` é só leitura e diz onde o dedo está **agora**. Os formatos foram
conferidos na fonte do AOSP (`TouchInputMapper`, `InputReader`, `InputDevice`,
`Transform`, `DisplayViewport`), não num Samsung:

- `tela_e_giro` — a tela atual (`dumpsys window displays`, `cur=` manda sobre o
  `user_rotation`, que mente com a rotação automática ligada) e o giro;
- `ler_dispositivos_de_toque` / `escolher_touchscreen` — `Device <id>: <nome>`,
  `Touch Input Mapper (mode - DIRECT)`, `DisplayBounds`, `Viewport …:
  orientation=…, logicalFrame=…, deviceSize=…`;
- `ler_ultimo_toque` — `Last Cooked Touch: pointerCount=N` e as linhas
  `[i]: id=…, x=…, y=…`;
- `para_logica` / `para_natural` — o `Last Cooked Touch` vem no espaço natural
  do painel (1080×2340 mesmo deitado); a sessão injeta no espaço da tela atual,
  então o ponto é convertido pelas fórmulas de ROT_90/180/270;
- `capturar_toque` devolve `{ok, x, y, fx, fy, tela, dispositivo, natural,
  leituras, esperou_s}`. Sem toque: *"Não vi nenhum toque novo em N s. Toque no
  botão do jogo e **segure por um segundo**"* — só conta com o dedo na tela.

### 2. Ouvir o teclado do PC (`server/teclado_do_pc.py`)

Gancho `WH_KEYBOARD_LL` por `ctypes`, sem dependência nova. `OuvinteDeTeclas`
só **enfileira**; quem decide se engole a tecla é a sessão. Ele nunca engole
tecla com `Ctrl`/`Alt`. `canonicalizar` aceita `KeyJ`, `Digit1`, `Numpad1`,
`ArrowLeft`, `Space`, `" "`, `espaço`, `seta para cima`; `Esc`, `Alt`, `Ctrl`,
`Delete`, `Backspace`, `MetaLeft`, `CapsLock` não são teclas de jogo.
`codigos_do_navegador(nome)` devolve os `KeyboardEvent.code` que a página
intercepta (`["KeyJ"]`, `["Digit1"]`, `["ArrowLeft"]`,
`["ShiftLeft","ShiftRight"]`, `[]` para `Escape`). Fora do Windows:
`TecladoError` "só existe no Windows".

### 3. Reconhecer, aprender e jogar (`server/jogo_no_celular.py`)

- Mapa em `dados.raiz()/celular/jogos.json` (escrita atômica `.tmp` +
  `os.replace`): `{pacote: {nome, teclas: [{tecla, rotulo, codigos, fx, fy}]}}`.
  O normalizador descarta pacote inválido, tecla não canônica, ponto fora de
  0..1 e jogo sem teclas.
- `reconhecer` / `relatar` nunca levantam: `{ok, erro, serial, pacote,
  atividade, do_sistema, reconhecido, nome, teclas, jogos, tela, sessao}`.
  `aparelho_atual` = serial pedido → espelho → primeiro `device`.
- `aprender` espera o toque e devolve `{ok, serial, pacote, atividade, ponto,
  resposta}`; `salvar_tecla` sem `fx/fy` usa o ponto pendente e devolve também
  `tecla` e `ponto`; `esquecer` tira a tecla ou o jogo.
- `SessaoDeJogo` — a sessão tecla → toque: abre a conexão de toque do
  `mapeamento` com `video=false`, um vigia a cada `INTERVALO_DO_VIGIA` (1,5 s)
  acompanha o app da tela (com `relatar` respondendo pelo vigia, sem chamar
  `adb`), e `_FALHAS_ATE_SEGURANCA` (4) falhas seguidas desligam por segurança.
  `apertar`/`soltar`/`tocar` devolvem `{"x","y"}` (ou `None`), com até dez
  dedos (ids 100..109). A página em foco tem a preferência: o gancho só engole
  as teclas do jogo enquanto o jogo está na tela **e** a página não está em
  foco (`VALIDADE_DO_FOCO_DA_PAGINA` = 6 s, renewed pelo "ainda estou em foco"
  que a página manda a cada 3 s).

### 4. API (`server/app.py`)

`GET /api/celular/jogo` (200 sempre; sem aparelho vem `ok: False` + `erro` +
`jogos`); `GET …/tela` (PNG, **só para a própria máquina** — outro aparelho da
rede ou página de outro site recebem 403 antes de qualquer captura; GET não
passa por `_mesma_origem` no middleware, então a proteção é da rota);
`POST …/aprender` (`espera` 5..60, `to_thread` + `wait_for(espera+25)`; 409 em
`JogoError`, 504 no estouro); `POST …/salvar`, `…/esquecer`, `…/ligar`,
`…/desligar`, `…/tecla` (`apertar|soltar|tocar`), `…/teclado`; e
`POST …/teclas` — **uma requisição longa**, uma linha JSON por evento
(`apertar`/`soltar`/`tocar`/`foco`). É por causa do limite de 40 POST por
minuto: uma tecla por requisição viraria 429 no meio de uma luta. Linha vazia,
JSON quebrado, ação desconhecida e `JogoError` não derrubam o fluxo; linha
>4096 bytes → 400; a última linha sem `\n` é processada; `ClientDisconnect` é
tratado; `relatar_foco_da_pagina(True)` na abertura e `False` no `finally`.

### 5. Skill e chat

`celular.jogo` (`server/skill_registry.py`): `CelularJogoInput` com `acao`
(`reconhecer|listar|aprender|salvar|esquecer|ligar|desligar|tocar|explicar`),
`pacote`, `tecla`, `nome`, `extra="forbid"`. Confirmação só nas seis que mexem
(`acoes_que_confirmam`); dry-run não toca nem grava; o handler converte
`JogoError` em `SkillError` e devolve sempre `fonte` e `mensagem` — o texto que
`_formatar_jogo_celular` (`server/agente_local.py`) mostra no chat.

### 6. Tela

`src/lib/jogoCelular.ts`: leitura defensiva do JSON, `pontoDoClique` (fração da
imagem, 4 casas), `deveInterceptar` (ignora `repeat` e Ctrl/Alt/Meta, só aceita
`code` presente em `codigos`), `ehCampoDeTexto` (digitando no chat a tecla é do
dono), `linhaDoEvento` e `FluxoDeTeclas` — `fetch` com corpo `ReadableStream` e
`duplex: 'half'`; `fechar()` fecha o corpo (os últimos `soltar` chegam) e só
corta a conexão se o servidor não responder em 2 s; `abortar()` corta na hora;
cada requisição guarda a sua própria fila, para a anterior que ainda está
acabando não derrubar a nova. `baixarFotoDaTela` mostra o motivo do servidor
quando a foto é recusada.

`src/components/JogoNoCelular.tsx` (em Máquina → Opções): o app da tela,
**Aprender do meu toque** (pede para segurar o toque por um segundo), a foto
com a mira e o ajuste por clique, a tecla por captura ou por nome, a lista de
teclas com **Testar** e **Esquecer**, **Ligar/Desligar controles** e **Testar o
teclado**. Com os controles ligados e a página em foco, abre o fluxo de teclas;
perdeu o foco, solta o que estava abaixado e fecha (o gancho do Windows
reassume). `src/maquina.css` estiliza o painel.

### Testes

`test_toque_do_aparelho.py` (**29**), `test_teclado_do_pc.py` (**53**),
`test_jogo_no_celular.py` (**59**, com a skill e o chat), `test_api_jogo.py`
(**27**). Web: **410** (+25: `jogoCelular.test.ts` 23, `JogoNoCelular.test.tsx`
2). Skills: **381**. web-dist regerado. Manifesto regerado por último.

**Não testado:** nada rodou em Windows de verdade nem no Galaxy A34. A leitura
do toque foi testada com despejos sintéticos, e a igualdade entre o ponto lido
e o ponto injetado não foi medida no aparelho. A coexistência da sessão de
toque com o espelho aberto não foi medida.

## 0.105.0 — o layout que o JARVIS monta, o analógico e a voz que não sai

O dono: *"foi meio ruim para configurar o analógico e o teclado não funcionou, e
o som tb não funcionou"* e *"a ideia e o jarvis ver o layout q o jogo da e ele
mesmo montar as configurações, ai se eu quiser mudar o botão ou arrumar a
posição vc deixa disponível"*. Perguntado, o som é a voz do JARVIS no celular:
**não fala** e **não ouve**.

### 1. Ver o layout do jogo (`server/layout_do_jogo.py`)

`detectar(bytes)` devolve `{ok, largura, altura, analogico|None, botoes[{fx, fy,
raio, raio_fy, desvio, grande}], resposta, tempo_s}`; bytes inválidos →
`LayoutError`. Pillow puro (o projeto não tem `numpy`):

- a foto é reduzida para 640 px de largura; o traço fino dos controles sai por
  **top-hat** (9 px) com limiar 28, e saturação ≤ 50 corta o cenário;
- os componentes são 8-vizinhos; um botão é o que tem área ≥ 20, raio entre 0,03
  e 0,13 da largura e é redondo (o anel do analógico e o ícone de dentro não
  podem se mesclar: por isso **não** há dilatação);
- o analógico é o anel de raio 0,13 a 0,5 abaixo de `TOPO_DOS_CONTROLES` (0,2);
  a tela girada 180° põe os controles no topo e eles são ignorados — a foto
  precisa estar na rotação atual;
- testado no recorte da tela de luta do dono (`/tmp/arena-edit/arena_luta.png`:
  analógico em 0,177 × 0,718; botões em 0,871 × 0,534, 0,800 × 0,687, 0,898 ×
  0,736, 0,829 × 0,887) e em brilho ×0,8/×1,2, JPEG q60/q30, resize, espelho e
  ruído. Brilho ×1,2 perde o analógico; JPEG q30 cria um falso botão — a tela
  deixa o dono tirar.

### 2. O analógico e o layout (`server/jogo_no_celular.py`)

- `TIPOS_DE_TECLA = ("botao", "analogico")`; a tecla tem `tipo` e, no analógico,
  `destino` (`{fx, fy}`). Sem destino válido, o analógico volta a botão.
- `salvar_tecla(..., tipo=None, destino=None)`: sem `fx/fy` usa o ponto
  pendente; a `sugestao` do ponto pendente (arrasto ≥ 40 px) vira o tipo; no
  analógico, o destino é o ponto final do arrasto.
- `montar(pacote, teclas, *, nome, raiz)`: até 40 itens
  `{tecla, tipo, fx, fy, destino?, substitui?}`; valida tudo antes de gravar;
  tecla repetida → "duas vezes"; não apaga o que ficou de fora; devolve
  `salvas` e `removidas`.
- `montar_proposta(deteccao, existentes)`: o analógico vira W/A/S/D (setas se W
  já for botão longe do direcional) com destino a 80% do raio; o botão que
  **contém** a tecla guardada (`_dentro_do_botao`, raio × 1,2) mantém a tecla;
  o botão novo ganha um numérico livre (se o jogo já usa numérico) ou
  `J,K,L,I,U,O,H,Y,N,M,SPACE,ENTER`.
- `propor_layout(*, rodar, serial, raiz)` só lê: `{ok, serial, pacote,
  atividade, nome, tela, analogico, botoes, teclas, resposta}`; foco em
  `systemui` → "barra do sistema"; sem app → "nenhum app aberto".
- A sessão: desce no centro, três `MOVE` até a direção
  (`_PASSOS_DO_ANALOGICO = (0.34, 0.67, 1.0)`), direções do mesmo direcional
  somam (diagonal), só move quem precisa, e ao soltar sai de onde o dedo estava.

### 3. Os consertos da 0.104.0

- `server/mapeamento.py`: `echo $$; exec env CLASSPATH=… app_process …` (o
  `CLASSPATH=…` sem `env` era executado como comando); `_soquete_vivo`
  (`recv(1, MSG_PEEK)` com 0,15 s) e nova tentativa em `_conectar`.
- `server/teclado_do_pc.py`: `nome_de(vk, *, scan, estendida)` — com o NumLock
  desligado o Windows entrega o VK de navegação das teclas do numérico, e o
  código de varredura desambigua (`nome_de(0x28, scan=0x50) == "NUMPAD_2"`); o
  gancho enfileira `("tecla", nome, abaixada)`.
- `server/toque_do_aparelho.py`: `capturar_toque` devolve `inicio` e `arrasto`
  (`{dx, dy, distancia}`); o `Last Cooked Touch` vem no espaço natural e a
  sessão injeta no espaço atual.

### 4. A voz que não sai (`src/lib/vozSaida.ts`, `src/components/RelatorioDeVoz.tsx`)

- `falarCom(sintetizador, criar, texto, opcoes)`: os pedaços de `fala.ts` são
  falados em ordem; sem `onstart` em `PRAZO_DE_INICIO_MS` (4 s) a promise volta
  com `falha: "nao-iniciou"` e o sintetizador é cancelado (uma fala atrasada
  não toca depois do relatório); `onerror` vira falha com o código;
  `canceled`/`interrupted` que o próprio JARVIS pediu não vira nada; a fala só
  começa `PAUSA_APOS_CANCELAR_MS` (120 ms) depois de `cancel()`.
- `relatorioDaVoz({codigo, vozes})`: `sem-suporte`, `sem-vozes` (nenhuma voz no
  aparelho), `nao-iniciou`, `sem-motor` (`language-unavailable`,
  `voice-unavailable`, `synthesis-unavailable`, `synthesis-failed`),
  `sem-permissao`, `ocupado`, `rede`, `erro`. Só as que o aparelho explica
  pedem a leitura (`/api/voz/falha` com `causa: "voz-muda"`).
- `AppContext`: `relatorioDeVoz`, `testarVoz` (fala mesmo com "Responder por
  voz" desligado) e `fecharRelatorioDeVoz`; o cartão aparece no painel, na
  conversa e nas Configurações.

### 5. O que a leitura do aparelho passou a ver (`server/celular.py`)

`diagnostico_de_audio_do_celular` agora roda **dois** `dumpsys` (ambos só
leitura): `audio` e `sensor_privacy`. O `foco` decide o que o resumo conta:
`"microfone"` (o que explica o microfone mudo), `"voz"` (o volume de mídia, por
onde a fala sai), `"chamada"` (o modo do áudio durante o teste do modo chamada)
ou `"tudo"` (a skill `celular.audio`); a rota `/api/voz/falha` usa
`causa == "voz-muda"` para escolher, e o cache de 15 s é por foco. A causa
`chamada-de-teste` **não** usa o cache: a leitura tem de ser do momento do
teste, e o teste seguinte não pode herdar o modo do anterior.

- `_volume_da_midia`: o bloco `- STREAM_MUSIC` (`Muted:`, `Max:`, `Current:`,
  `Devices:`); o volume que vale é o do aparelho do fluxo (`Devices: speaker(2)`
  → `2 (speaker): 7`), não o de um fone da tabela. Sem o bloco, `None`.
- `_modo_do_toque` (`mode (internal) = SILENT|VIBRATE|NORMAL`) e
  `_microfone_mudo_no_sistema` (`mic mute … from system=`).
- `_privacidade_do_microfone`: no Android 12+ o texto sai em blocos `sensor=1`
  (microfone; `2` é a câmera) com `toggles` (`toggle_type=1` é o botão "Acesso
  ao microfone" do painel rápido, `2` a chave física) e `state_type` (`1` =
  ENABLED = privacidade ligada = microfone bloqueado; `2` = liberado). Outro
  usuário (perfil de trabalho) não decide. Sem bloco de microfone, `None` — e o
  relatório pede para o dono conferir o botão, em vez de dizer que está tudo bem.
- O passo "Grave 5 segundos no Gravador de Voz da Samsung" virou "Grave um
  áudio de 5 segundos no WhatsApp": o dono não tem aquele app.
- Quando o aparelho acusa fone/áudio externo, o passo distingue os dois casos:
  sem fone nenhum é fone fantasma (tirar e limpar a porta USB-C); com o fone
  colocado de propósito, o microfone do fone é o que os apps vão ouvir.

### 6. O teste do modo chamada (`src/lib/chamadaDeTeste.ts`)

O dono: *"mas nao tem como fazer o jarvis usar a funçao de chamada ou de
ligaçao? q e oq faz o audio pegar?"*. Numa ligação de verdade não dá: o áudio
vai do chip do aparelho para a operadora e o Android não deixa um app comum
colocar som dentro dela nem ouvir o que passa por ela. O que a página pode é
abrir uma **chamada de internet consigo mesma**, que põe o aparelho em modo de
comunicação — o modo das chamadas de internet, com o volume da chamada.

- `testarChamada({preferencia, aoFase, …})`: abre o microfone (com o
  `deviceId` do auscultador ou do viva-voz, quando o navegador oferece),
  liga dois `RTCPeerConnection` da página para ela mesma, envia a faixa de um
  bip (`MediaStreamAudioDestinationNode`, 880 Hz, 3 bips de 300 ms) e a faixa
  do microfone; a faixa do bip que chega é tocada por um `<audio>`; a faixa do
  microfone que chega é medida com `medirCom`. No fim — e em qualquer erro —
  fecha os pares, para as faixas e fecha o contexto, para o aparelho sair do
  modo chamada. Devolve `{ok, motivo, dispositivos, dispositivoUsado, bips,
  microfoneMedido, picoMicrofone}`.
- `escolherDispositivo(dispositivos, preferencia)`: rótulo do auscultador
  (`Earpiece`, `Receiver`, `Handset`, `Auricular`…) ou do viva-voz
  (`Speakerphone`, `Viva-voz`…); "Speaker phone" é viva-voz; sem o rótulo
  pedido, quem escolhe é o navegador.
- Por que funciona no Chrome do Android (conferido na fonte do Chromium, não
  num aparelho): ao abrir um fluxo de entrada com efeitos, o
  `AudioManagerAndroid` liga `MODE_IN_COMMUNICATION`; o fluxo de saída de baixa
  latência passa a usar `AAUDIO_USAGE_VOICE_COMMUNICATION`
  (`SL_ANDROID_STREAM_VOICE`); e o `deviceId` do microfone escolhe o
  "communication device" (o par entrada/saída) de todos os fluxos de
  comunicação. Sem efeitos (como em `medirMicrofone`) o modo não muda.
- `RelatorioDeVoz.tsx` ganhou o bloco do teste ("Testar no ouvido" / "Testar no
  viva-voz", "Você ouviu o bip?", o microfone dentro da chamada e o modo lido
  do aparelho por `lerModoDeChamadaDoAparelho`, em `src/lib/api.ts`).
- O que **não** faz: tocar a voz do JARVIS por dentro da chamada. A voz do
  navegador sai pelo canal de mídia, que o modo chamada não muda; isso exigiria
  gerar a voz como áudio e enviá-la pela chamada.

**Não testado:** nada rodou no Galaxy A34 nem em Windows de verdade. A leitura
do `sensor_privacy` foi conferida na fonte do AOSP (Android 14), não num
Samsung; a detecção do layout foi testada no recorte da tela do dono e em
variações sintéticas.

### 7. O que os prints de 09/12 mudaram

**O jogo** (print da página Máquina, 20:33). O dono: *"ele nao ta montando os
controles conectados com o teclado e ta funcionando muito mal aperto S ou D por
exemplo e ele pula"*. A lista mostrava `A 14% × 70%` e `D 27% × 69%` como
**botões** (sem "analógico"): W, A, S e D eram quatro toques parados nos lados
do anel, e `Montar sozinho` não propunha analógico nenhum.

- **A segunda leitura do analógico** (`layout_do_jogo.py`): o anel do jogo é um
  traço fino e transparente por cima de um cenário cheio de cor; o traço se
  quebra e a leitura por componente (que exige um anel inteiro e redondo) não o
  vê. Quando ela não acha analógico, o JARVIS procura o **disco** do analógico
  (claro, sem cor, cheio; a abertura de 5 px apaga um talo por cima) e, em
  volta dele, o raio em que o traço aparece em mais direções
  (`_cobertura_do_anel`, 180 direções; cobertura ≥ 0,6 e ≥ 0,2 acima da mediana
  dos raios; com a máscara larga — traço ≥ 18, saturação ≤ 110 — cobertura
  ≥ 0,75, ≥ 0,3 acima da mediana e ≥ 0,35 na estreita). No recorte da foto do
  dono (394×182) o anel sai em 0,187 × 0,717, raio 0,099 da largura — o mesmo
  que o ajuste de círculo por mínimos quadrados (0,189 × 0,723, 0,102).
- **O direcional pelas teclas do dono** (`_analogico_das_teclas`): sem anel na
  foto, se W, A, S e D (ou as setas) já estão ensinadas como botões e formam
  uma cruz — o meio de W com S e o de A com D no mesmo lugar, os dois raios
  com o mesmo tamanho em pixels —, o analógico é montado em cima delas: o
  centro é o meio das quatro e a direção de cada tecla é onde o dono já tocava.
  `propor_layout` diz isso na resposta.
- **O dedo que ficava preso** (`SessaoDeJogo`): o gancho parava de engolir a
  tecla quando a janela trocava (a página ganhava o foco, o jogo saía da frente
  da tela) e o "soltar" nunca chegava; o dedo ficava na tela. Agora
  `_definir_teclas_ativas` solta os dedos presos e avança a **época** das
  teclas: um pedido de apertar feito antes da troca solta o dedo logo que ele
  desce, e a tecla que o gancho engoliu antes da troca não desce dedo nenhum.
  `recarregar` (o layout mudou) também solta. `ligar` resolve o contexto antes
  de voltar, para a primeira leitura do vigia não contar como troca.
- **Baixar a foto** (`JogoNoCelular.tsx`): a foto inteira da tela, sem as
  miras, para o dono mandar.

**O som** (print do relatório do microfone, 20:17, v0.105.0): "O microfone não
entregou som", pico 1%, "a sessão terminou sem aviso", e o passo "No painel
rápido do celular, confira se Acesso ao microfone está ligado" **duas vezes** —
o do servidor (`server/celular.py`) e o da tela (`vozDiagnostico.ts`), com
textos diferentes, e `juntarPassos` só funde texto igual.

- o passo do servidor passou a ser o da tela, palavra por palavra (um teste
  confere os dois);
- a frase "A ligação e a câmera usam os dois microfones; a gravação usa só o de
  baixo" saiu: a ligação usa outro caminho de áudio e os apps usam o microfone
  principal;
- quando o `dumpsys sensor_privacy` não traz o bloco do microfone, o relatório
  diz "Não consegui ler o botão" e mostra o que o aparelho respondeu
  (`sensor_privacy: …`); a leitura dos campos passou a ser por ordem de
  `campo=valor` (o bloco pode vir numa linha só; `ENABLED` vale como `1`);
- a prova do `dumpsys audio` traz primeiro o modo (`mMode=…`) e o microfone
  mudo (`mic mute … from system=…`), que sustentam a conclusão;
- o teste do modo chamada aparece também no relatório do microfone
  (`BlocoDaChamadaDoMicrofone`), nas causas `mudo`, `baixo` e `sem-audio`, e
  nunca duas vezes na mesma tela.

**Não testado:** a segunda leitura do anel e o conserto do dedo preso rodaram
com imagens sintéticas, o recorte do print e um `adb` de mentira — não no
aparelho nem no PC do dono.
