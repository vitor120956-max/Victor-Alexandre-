# 0.104.0 — o JARVIS reconhece o jogo e adapta os controles a ele

Sua mensagem: *"faça o jarvis reconhecer o jogo e se adaptar ao meu jogo pfv"*.

## 1. O que você escolheu — e o que eu ainda não sei

Você escolheu que o JARVIS adapte **os controles**: a tecla do PC vira um toque
no botão do jogo. E escolheu que a posição de cada botão seja aprendida **do seu
próprio toque** no celular — o JARVIS não adivinha onde fica o botão de soco.

Você disse que o jogo não é Mortal Kombat, mas ainda não me disse o nome. O
JARVIS não precisa do nome para funcionar: ele lê qual app está na frente da
tela do celular. Se você me disser o nome, ele aparece com nome bonito na tela
em vez do nome do pacote.

## 2. O que o JARVIS faz agora

Abra **Máquina → Opções → Jogo no celular**.

**Reconhecer.** O painel mostra o app que está na frente da tela do celular e
se já existem controles aprendidos para ele. O JARVIS só age sobre um jogo que
ele reconheceu: sem jogo na tela, nenhuma tecla vira toque.

**Aprender do meu toque.** Clique no botão e o JARVIS espera você tocar no
botão do jogo — **segure o dedo por um segundo**, porque ele só lê o toque
enquanto o dedo está na tela. Ele mostra uma foto da tela do celular com a mira
onde o dedo encostou. Se a mira não caiu exatamente no botão, clique na imagem
para ajustar (ou escolha o ponto direto na imagem, sem tocar no celular).

**Salvar a tecla.** Escolha a tecla do PC — apertando a tecla ou escrevendo o
nome ("J", "espaço", "seta para cima") — e clique em **Salvar tecla**. Fica
guardado por jogo, em `storage/celular/jogos.json`.

**Ligar controles.** Abre a conexão de toque com o celular e, no Windows, passa
a ouvir o teclado do PC. A partir daí:

- com a **página do JARVIS em foco**, as teclas aprendidas viram toque no jogo, e
  você continua podendo digitar no chat normalmente;
- com a **janela do espelho na frente** (a página sem foco), no Windows o JARVIS
  continua ouvindo o teclado do PC. Fora do Windows, as teclas só chegam com a
  página em foco;
- só as teclas do jogo são engolidas, e só enquanto o jogo está na tela do
  celular. O resto do teclado continua seu.

**Testar.** O botão **Testar** ao lado de cada tecla dá um toque naquele ponto,
para você ver a bolinha no celular. **Testar o teclado** confirma que o JARVIS
está ouvindo o teclado do PC (aperte uma tecla em até 10 s).

**Esquecer.** Apaga uma tecla ou o jogo inteiro.

Pelo chat também dá: *"qual jogo está na tela do celular"*, *"ligar os controles
do jogo"*, *"explica os controles do jogo"*. As ações que mexem (aprender,
salvar, esquecer, ligar, desligar, tocar) pedem o "sim, pode" de sempre.

## 3. O que não é inventado

- Sem jogo reconhecido, nenhuma tecla vira toque.
- Sem toque lido, o JARVIS diz que não viu nenhum toque — não chuta uma posição.
- Tecla que o jogo não tem continua sendo sua; atalho com Ctrl ou Alt também.

## 4. O que não foi testado

- **Nada disso rodou no seu Galaxy A34 nem em um Windows de verdade.** Aqui não
  há celular nem Windows. O gancho de teclado do Windows foi testado com dublês,
  e o resto com `adb` e processos de mentira.
- **A leitura do toque** (`dumpsys input` do aparelho) foi testada com despejos
  de exemplo, conferidos na fonte do Android — não num Samsung. Que o ponto lido
  caia em cima do botão que você tocou é a primeira coisa a conferir no aparelho.
- **O espelho aberto junto com os controles ligados** não foi medido. A sessão
  de toque é uma segunda conexão com o scrcpy; se o espelho cair ao ligar os
  controles, me diga.

## 5. O que eu preciso de você

1. Atualize o JARVIS e confira **`v0.104.0`** no topo da página.
2. Abra o jogo no celular, clique em **Aprender do meu toque**, toque no botão e
   segure um segundo. Me diga se a mira caiu em cima do botão.
3. Salve a tecla, clique em **Ligar controles** e aperte a tecla com a página do
   JARVIS em foco: o botão do jogo deve ser tocado. Depois tire o foco da página
   (deixe a janela do espelho na frente) e aperte de novo: no Windows também
   deve funcionar.
4. Me diga o **nome do jogo**.
5. Se puder, rode o **Testar o toque** (o da 0.103.3) e me mande o relatório.

## Testes

| Arquivo | Quantos | O que prova |
|---|---|---|
| `test_toque_do_aparelho.py` | 29 | a leitura do `dumpsys input` (tela em pé e deitada, com e sem `Last Cooked Touch`), a escolha do touchscreen certo, e o aviso "segure por um segundo" quando não há toque |
| `test_teclado_do_pc.py` | 53 | o gancho de teclado só engole as teclas do jogo, nada com Ctrl/Alt; o nome de cada tecla; a lista de códigos que a página usa; fora do Windows ele diz que não existe |
| `test_jogo_no_celular.py` | 59 | reconhecer o app, aprender o ponto, salvar e esquecer (nada é inventado: sem toque lido ou sem jogo reconhecido, o JARVIS diz o que falta); a sessão tecla → toque com até dez dedos; a página em foco tem a preferência; a skill e o chat |
| `test_api_jogo.py` | 27 | as rotas: a foto da tela só para o próprio PC (outro aparelho da rede e página de outro site recebem 403, sem captura); o fluxo de teclas é uma requisição só, processa cada linha assim que chega e não morre com linha quebrada; página de fora não dispara nada |
| tela (web) | 410 (+25) | a leitura defensiva do que o servidor devolve; a fração do clique na imagem; quais teclas a página intercepta; o fluxo de teclas que reabre sem perder a nova requisição; a foto que mostra o motivo quando o servidor recusa; o painel aparece com o que o dono precisa ver |

Skills: 381.

---

**Continua pendente da 0.103.2:** o microfone do A34. Toque no microfone, fale
durante a barra do **Testar de novo** e me mande o print; se der tempo, grave 5
segundos no **Gravador de Voz** da Samsung.

**Continua pendente da 0.103.3:** se o espelho travar ou fechar ao entrar no
jogo na horizontal e o JARVIS desistir (terceira vez), o print do painel de
saúde com "O que o Windows registrou".
