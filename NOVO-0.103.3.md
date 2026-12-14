# 0.103.3 — a tela que se fechou na horizontal

Sua mensagem: *"o celular tava na horizontal ai quando fui entrar no jogo a tela
se fechou"*. Os prints de 08/12 (página em `v0.103.1`):

- **07:53 e 07:57** — o Windows com "scrcpy.exe parou de funcionar" e a janela
  do espelho `SM-A346M (Não está respondendo)`, preta;
- **07:54** — o **Testar o toque** parando em `[WinError 10053] Uma conexão
  estabelecida foi anulada pelo software no computador host`;
- 07/12, 20:13 — o espelho na horizontal com a imagem quadriculada.

## 1. O que os prints provam — e o que não provam

**Provam:** que o scrcpy travou ou morreu (o próprio Windows escreveu "parou de
funcionar" e pôs "Não está respondendo" no título da janela), e que a conexão
de toque foi abortada do lado do PC, não recusada pelo celular.

**Não provam:** por que o scrcpy travou (qual peça falhou) nem quem abortou a
conexão de toque. O console do scrcpy não diz nada de um travamento, e o log do
servidor de toque não chegava ao relatório — sem isso, a causa ficava entre
três coisas que só o seu aparelho separa: o servidor de toque morreu, o túnel
do adb sumiu ou o celular desconectou.

Antes de mexer, li o código do scrcpy 5.0.1 e o do JARVIS. Não há defeito
conhecido do scrcpy que case "horizontal + travamento" — então não vou dizer
que achei a causa. O que eu fiz foi dar ao JARVIS os dois instrumentos que
faltavam: enxergar o travamento e medir o que ficou de pé.

## 2. O que o JARVIS faz agora

**O vigia do espelho enxerga a janela travada.** Antes ele só olhava se o
processo do scrcpy ainda existia — e um scrcpy travado continua existindo, então
o JARVIS achava que estava tudo bem enquanto você ficava com a janela morta na
frente. Agora:

- a janela que o Windows marca como "Não está respondendo" é fechada, o JARVIS
  lê o que o Windows registrou (Visualizador de Eventos → Aplicativo, últimos
  15 minutos, só o que fala do scrcpy) e **reabre o espelho**: na primeira vez
  com as mesmas opções, na segunda mais leve, na terceira desiste e mostra o que
  o Windows registrou;
- o scrcpy que **morre sozinho** (código de saída diferente de zero, com o
  celular ainda conectado) recebe o mesmo tratamento;
- a janela que **você fechou** continua não sendo reaberta — é o código de saída
  zero que separa um caso do outro;
- sem janela para olhar, 15 s sem nenhuma linha no console valem por
  travamento. Com `--print-fps` o scrcpy escreve uma linha por segundo, mesmo
  com a tela do celular apagada; antes da primeira linha a paciência é de 45 s,
  porque a partida pode demorar.

**O relatório do Testar o toque mostra o que ficou de pé.** Quando a conexão
cai no meio do envio, o JARVIS mede na hora e o relatório traz em "O que eu
medi logo depois":

- se o servidor de toque no celular continua rodando ou morreu;
- o estado do aparelho no adb;
- se o túnel do adb continua aberto ou sumiu;
- as linhas do `logcat` do aparelho que falam do scrcpy;
- o console do servidor de toque.

**O painel de saúde do espelho** (Máquina → Opções) mostra o motivo junto das
medições e os eventos do Windows.

## 3. O que não foi testado

- **Nada disso rodou no seu Galaxy A34 nem em um Windows de verdade.** Aqui não
  há celular nem Windows. A pergunta ao Windows (`IsHungAppWindow`, a mesma
  função que põe "Não está respondendo" no título) e a leitura do log
  (`wevtutil`) foram testadas com dublês; o resto do caminho, com processo e
  adb de mentira.
- **A causa do travamento continua sem prova.** O que falta é o registro do
  Windows — que o JARVIS agora lê sozinho e mostra na tela.

## 4. O que eu preciso de você

1. Atualize o JARVIS e confira **`v0.103.3`** no topo da página.
2. Espelhe, deixe o celular na horizontal e entre no jogo. Se a tela travar ou
   fechar, o JARVIS fecha a janela morta e reabre. Se ele desistir (terceira
   vez), me mande o print do painel de saúde — com "O que o Windows registrou".
3. Rode o **Testar o toque** de novo e me mande o relatório — agora com "O que
   eu medi logo depois".

## Testes

| Arquivo | Quantos | O que prova |
|---|---|---|
| `test_celular_espelho.py` | 42 (+16) | a janela que não responde é fechada e reaberta; a que responde com o console calado não é morta; a partida lenta não é travamento; o scrcpy que morre sozinho não é tratado como janela fechada pelo dono; a segunda vez reabre mais leve; a terceira desiste com o que o Windows registrou; o código de desconexão é queda, não travamento; o resumo dos eventos do Windows em inglês e em português; fora do Windows não há como saber |
| `test_mapeamento.py` | 45 (+4) | a conexão que cai no envio mede o que ficou de pé (servidor, adb, túnel, `logcat`, console); a evidência diz quando o servidor de toque morreu; o adb que falha não derruba o relatório; o relatório de falha traz o que foi medido |
| tela (web) | 385 (+3) | a saúde `travado` e `morreu` pede atenção e mostra os eventos do Windows; o motivo aparece junto das medições; evento que não é texto não entra na lista |

Skills: 380.

---

**Continua pendente da 0.103.2:** o microfone do A34. Toque no microfone, fale
durante a barra do **Testar de novo** e me mande o print; se der tempo, grave 5
segundos no **Gravador de Voz** da Samsung.
