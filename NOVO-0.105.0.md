# 0.105.0 — o JARVIS monta o layout do jogo sozinho, o analógico funciona e a voz explica quando não sai

Sua mensagem: *"foi meio ruim para configurar o analógico e o teclado não
funcionou, e o som tb não funcionou"* e *"a ideia e o jarvis ver o layout q o
jogo da e ele mesmo montar as configurações, ai se eu quiser mudar o botão ou
arrumar a posição vc deixa disponível"*.

## 1. O jogo: o JARVIS vê o layout e monta

Abra **Máquina → Opções → Jogo no celular** com o jogo na tela do celular.

**Montar sozinho.** O JARVIS tira uma foto da tela do jogo, procura o analógico
(o anel grande) e os botões (os círculos), e propõe as teclas: **W, A, S, D** no
analógico, e nos botões o que você já usava — o que ele não souber, ele sugere
(J, K, L, I… ou o numérico, se o jogo já usa numérico). A proposta aparece em
cima da foto. **Nada é gravado até você clicar em Aplicar layout.**

**O que você quiser mudar, você muda.** Na lista embaixo da foto, cada controle
tem:

- o **campo da tecla**: aperte a tecla do PC (o JARVIS pega o nome sozinho) ou
  clique em **Digitar** e escreva ("J", "espaço", "seta para cima");
- **Virar analógico / Virar botão**: o analógico desce no centro e desliza até a
  direção; o botão é um toque parado;
- o **clique na imagem** ajusta a posição do controle selecionado — o centro, ou
  a direção do analógico (a linha tracejada mostra o caminho);
- **Tirar** (no layout inteiro) e **+ Acrescentar botão**.

O que você já tinha e não entrou na lista continua como estava. E cada tecla já
salva tem um botão **Mudar** ao lado, para trocar só ela.

**O analógico.** Antes, W, S e D eram toques parados e não moviam o direcional.
Agora o analógico tem **centro e direção**: ele é aprendido do seu arrasto
(encoste no centro, arraste até a direção e segure) ou do layout lido da tela.

## 2. Os consertos do que não funcionou na 0.104.0

- **"Controles ligados" não subia.** O comando que inicia o servidor de toque no
  aparelho estava errado (`CLASSPATH=… app_process`): o shell do Android tentava
  executar `CLASSPATH=…` como se fosse um programa. Agora é `exec env CLASSPATH=…`.
  E quando o túnel do `adb` aceitava a conexão mas o aparelho não atendia, o
  JARVIS dizia "ligado" com uma conexão morta — agora ele confere e tenta de novo.
- **O teclado não funcionou.** Com o **NumLock desligado**, o Windows entrega as
  teclas do numérico como se fossem as de navegação (setas, Home, End), e o
  JARVIS não reconhecia "NUM 1", "NUM 2". Agora ele usa o código de varredura da
  tecla para saber qual foi pressionada, com ou sem NumLock.
- **Configurar o analógico era ruim.** Agora a tela mostra o centro e a direção
  na imagem, e o "Aprender do meu toque" lê o caminho do dedo.

## 3. O que mudou depois do seu print (09/12)

Você mandou o print da tela **Máquina** com o jogo aberto e disse: *"o jarvis
não tá montando os controles conectados com o teclado e tá funcionando muito
mal: aperto S ou D, por exemplo, e ele pula — coisa que só deveria acontecer se
eu apertar o W"*.

**O que o print mostrava.** W, A, S e D estavam salvos como **quatro botões
soltos** nos lados do anel do analógico (A em 14% × 70%, D em 27% × 69%), não
como um analógico. E o **Montar sozinho** não tinha proposto analógico nenhum:
no seu jogo o anel é um traço fino e transparente por cima do cenário, e o
JARVIS não o enxergava.

**O que mudou.**

- O JARVIS agora procura o **disco** do analógico e o anel em volta dele. No
  recorte da sua foto, o anel sai em 19% × 72% da tela — em cima do analógico.
- Quando a foto não mostra o anel, o JARVIS usa as teclas **W, A, S e D que
  você já ensinou**: se elas formam uma cruz (uma em cada lado do anel), o
  meio das quatro é o centro do direcional e cada uma é a sua direção. A
  proposta diz isso na tela.
- **O dedo que podia ficar preso.** Para cada tecla apertada o JARVIS desce um
  dedo na tela do celular e o tira quando a tecla é solta. Se você trocava de
  janela (ou o jogo saía da frente da tela) com uma tecla ainda apertada, o
  "soltar" nunca chegava e o dedo ficava na tela. Num direcional, o boneco
  pula sem parar — e apertar S ou D parece causar o pulo. Agora o JARVIS tira
  o dedo da tela sempre que a janela troca. Não tenho como ver o seu aparelho
  para dizer se era isso o que você viu; se S ou D ainda fizerem o boneco pular,
  me diga (o passo 3 lá embaixo diz como).
- **Baixar a foto**: embaixo da imagem da tela do celular há um botão novo.
  Se as marcas do Montar sozinho não caírem em cima dos controles, mande a
  foto — é por ela que eu ajusto a leitura para o seu jogo.

**O som.** No print do relatório do microfone (20:17), o passo "confira se
Acesso ao microfone está ligado" aparecia **duas vezes** e havia uma frase
errada ("a ligação e a câmera usam os dois microfones"). Os dois foram
corrigidos. Além disso:

- quando o JARVIS não consegue ler o botão "Acesso ao microfone" do seu
  aparelho, o relatório agora **diz isso** e mostra o que o aparelho respondeu;
- o **teste do modo chamada** agora aparece também no relatório do microfone
  (antes só no cartão da voz que não sai): "O som só sai em chamada?".

## 4. O som

Você disse que o JARVIS **não fala** e **não ouve** no celular.

**Não fala.** Agora o JARVIS sabe quando a voz não sai. Se o navegador não
começar a falar em 4 segundos, ou recusar a fala, aparece um cartão na tela com
o motivo e um botão **Testar a voz**. O JARVIS também lê do aparelho (só
leitura) o **volume de mídia** — é por ele que a voz sai — e diz se está mudo
ou em zero. O mesmo teste está em **Configurações → Voz e respostas → Testar voz
do navegador**.

**Não ouve.** O relatório do microfone agora lê o botão **"Acesso ao
microfone"** do painel rápido do Android. Com ele desligado, todo app recebe
silêncio, sem erro nenhum — e a medição mostra "pico 0%". Se for isso, o
relatório diz "o acesso ao microfone está desligado" e o passo é ligar o botão
no painel rápido. Como você não tem o Gravador de Voz da Samsung, o teste que
separa "é o aparelho" de "é o app" passou a ser um áudio de 5 segundos no
**WhatsApp**.

Você confirmou depois: **no seu celular o áudio só funciona em chamada; em app
normal, não.** Isso bate com o que o JARVIS mediu (pico 0% para os apps). A
ligação e os apps usam caminhos de áudio diferentes do aparelho: na ligação o
som sai pelo auscultador (o alto-falante do ouvido) ou pelo viva-voz, e entra
pelo microfone da chamada; nos apps o som sai pelo alto-falante principal e
entra pelo microfone principal — no A34 os dois ficam na parte de baixo, junto
da porta USB-C.
Então o "não ouve" é do aparelho — não há o que consertar no JARVIS, e o
relatório do microfone vai continuar aparecendo até o celular ser consertado.
Duas saídas enquanto isso:

- **um fone com microfone** (Bluetooth ou USB-C): o aparelho passa a gravar pelo
  microfone do fone, e o JARVIS ouve. O relatório deixa de mandar tirar um fone
  que você colocou de propósito;
- **falar com o JARVIS pelo PC**: a mesma página, no Chrome ou no Edge, usa o
  microfone e a caixa de som do PC.

O "não fala" ainda pode ter duas causas, e o relatório da 0.105.0 separa: o
volume de mídia mudo ou em zero (aí é só aumentar) ou o volume normal e mesmo
assim sem som (aí é o aparelho, como no microfone).

**"Não tem como o JARVIS usar a função de chamada?"** Numa **ligação de
verdade, não**: o áudio da ligação vai do chip do aparelho direto para a
operadora, e o Android não deixa um app comum — nem uma página — colocar som
dentro dela nem ouvir o que passa por ela.

Mas o aparelho tem um **modo chamada que não precisa de ligação**. Quando uma
página abre uma chamada de internet com o microfone, o Chrome do Android põe o
aparelho em modo de comunicação — o modo das chamadas de internet, com o
volume da chamada — e toca o som no auscultador ou no viva-voz, conforme o
microfone escolhido. É o que o teste novo faz. No cartão da voz, toque em
**Testar no ouvido** ou **Testar no viva-voz**: o JARVIS abre uma chamada da
página para ela mesma, sem ligar para ninguém, envia 3 bips e depois mede o
microfone dentro da chamada. O volume que vale é o da chamada.

O que o teste mostra:

- **Você ouviu o bip?** Se sim, o caminho da chamada funciona para a página — e
  o próximo passo é fazer a voz do JARVIS passar por dentro dele. A voz de hoje
  sai pelo canal de mídia, que o modo chamada não muda.
- **O microfone dentro da chamada** — o pico medido. Se continuar 0%, o
  microfone não entrega som nem em modo chamada.
- **O aparelho estava em modo chamada?** O JARVIS lê do aparelho durante o
  teste. Se disser que não, feche a escuta do microfone do JARVIS e repita.

Esse teste não rodou no seu celular — aqui só há um navegador de mentira. E o
comportamento do Chrome foi conferido na fonte dele, não num Samsung.

## 5. O que não foi testado

- **Nada disso rodou no seu Galaxy A34 nem em um Windows de verdade.** Aqui não
  há celular nem Windows. O que foi testado: os comandos e as leituras, com
  `adb`, processos e despejos de mentira; a detecção do layout, na foto da sua
  tela de luta e em variações dela (claro, escuro, JPEG, girada, espelhada).
- **O anel transparente do seu jogo**: a leitura nova foi testada no recorte da
  foto do seu print (com as miras por cima) e em telas desenhadas aqui, não na
  foto de verdade da tela do celular. Se a proposta sair sem analógico, mande a
  foto (botão **Baixar a foto**).
- **O dedo que ficava preso**: o conserto foi testado com um `adb` e um socket
  de mentira, não no seu PC.
- **A detecção do layout** funciona melhor com a foto na rotação em que o jogo
  está. Em tela muito clara ou muito escura ela pode errar: por isso a proposta
  aparece para você conferir e tirar o que não for controle.
- **O botão "Acesso ao microfone"**: a leitura do `dumpsys sensor_privacy` foi
  conferida na fonte do Android 14, não num Samsung. Se o aparelho não responder
  a essa leitura, o relatório diz que não leu e pede para você conferir o botão
  no painel rápido.
- **O teste do modo chamada**: rodou só com um navegador de mentira, e o
  comportamento do Chrome foi conferido na fonte do Chromium, não num Samsung.
  Se o bip não sair, pode ser o aparelho — ou o navegador que não deixa a página
  escolher o auscultador.

## 6. O que eu preciso de você

1. Atualize o JARVIS e confira **`v0.105.0`** no topo da página.
2. Abra o jogo, clique em **Montar sozinho** e veja a foto: o analógico aparece
   marcado (W, A, S, D com as setas saindo do centro)? Ajuste o que quiser e
   clique em **Aplicar layout**.
3. Clique em **Ligar controles** e teste: **W** (pula), **S** (abaixa), **A** e
   **D** (andam). Se S ou D ainda fizerem o boneco pular, clique em **Testar**
   na linha do S e me diga **onde a bolinha branca do toque aparece** (em cima
   do S, embaixo do anel?) e o que o boneco faz.
4. Se as marcas do Montar sozinho não caírem em cima dos controles, clique em
   **Baixar a foto** (embaixo da imagem) e me mande o arquivo.
5. No celular, toque no microfone. No relatório, procure **"O som só sai em
   chamada?"**, toque em **Testar no ouvido** e depois em **Testar no
   viva-voz**, e me diga: ouviu o bip em algum dos dois? O que apareceu em
   "microfone dentro da chamada" e em "o aparelho estava em modo chamada"?
6. Grave um áudio de 5 segundos no **WhatsApp** e ouça: sai a sua voz ou sai
   mudo?
7. Se quiser, me diga o **nome do jogo**.

## Testes

| Arquivo | Quantos | O que prova |
|---|---|---|
| `test_layout_do_jogo.py` | 15 | a detecção do analógico e dos botões na foto da sua tela de luta e em variações (brilho, JPEG, giro, espelho, ruído); o que não é controle não entra; o anel transparente em volta do disco do analógico (e o disco sem anel, que não vira controle) |
| `test_jogo_no_celular.py` | 91 | o analógico com centro e direção; a sessão que desliza até a direção e solta; montar o layout inteiro sem apagar o que ficou de fora; a proposta que mantém a tecla que você já usava; sem anel na foto, o direcional montado com as quatro teclas do dono; o dedo que sai da tela quando a janela troca; a skill e o chat |
| `test_api_jogo.py` | 32 | as rotas novas (`layout` só leitura, `montar` valida tudo antes de gravar) e as da 0.104.0 |
| `test_mapeamento.py` | 47 | o servidor de toque sobe com `exec env CLASSPATH=…`; a conexão morta é percebida e tentada de novo |
| `test_teclado_do_pc.py` | 53 | a tecla do numérico com o NumLock desligado; o gancho só engole as teclas do jogo |
| `test_toque_do_aparelho.py` | 31 | a leitura do arrasto do dedo (onde encostou e onde parou) |
| `test_voz_falha.py` | 53 | a leitura do volume de mídia, do modo de toque, do microfone mudo e do "Acesso ao microfone" (inclusive com o bloco numa linha só); sem o bloco do microfone, o relatório diz que não leu e mostra o que o aparelho respondeu; a prova traz o modo e o microfone mudo; o passo do botão é o mesmo da tela; o relatório da fala não recebe a conclusão do microfone; sem leitura, o JARVIS não inventa; a leitura do modo chamada durante o teste é nova e não mexe no cache |
| tela (web) | 486 | a fala que não começa vira relatório; a tabela de causas da voz; o texto do microfone mudo sem a frase errada e com o passo do botão igual ao do servidor; as causas que mostram o teste do modo chamada; o editor do layout; a leitura do analógico; o teste do modo chamada (o microfone pedido, os três bips, a medição dentro da chamada e tudo solto no fim) |

Skills: 381.

---

**Continua pendente da 0.103.3:** se o espelho travar ou fechar ao entrar no
jogo na horizontal e o JARVIS desistir, o print do painel de saúde com "O que o
Windows registrou".
