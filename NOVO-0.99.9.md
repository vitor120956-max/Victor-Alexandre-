# 0.99.9 — ele parou de esperar você avisar

Você escaneou o QR. O celular ficou em **"Pareando dispositivo..."**. E do lado
do PC não aconteceu nada — porque nada estava procurando.

O defeito não era o QR: era **quem devia olhar**. O JARVIS gravava o serviço e a
senha do QR e ficava esperando você digitar *"pareou?"* no chat. Só então ele ia
à rede. Se você não digitasse, ele nunca sabia que o celular tinha escaneado —
e o celular ficava girando para sempre, parecendo travado.

Pela documentação do Android, depois que você escaneia, **o celular** anuncia na
rede uma porta de pareamento com o nome que veio no QR. O PC só precisa achar
esse anúncio e parear. Quem anuncia é o celular. **Quem percebe é o assistente.**
E ele não estava percebendo.

## O que muda

**Ele procura sozinho.** Quando você gera o QR, o servidor começa a olhar a rede
a cada segundo. Não precisa digitar nada, não precisa pedir. Assim que o celular
anuncia, ele pareia, conecta e segue.

**Ele escolhe o anúncio certo.** Numa casa com outros aparelhos, o primeiro
anúncio pode ser de outra pessoa. Parear no aparelho errado devolve *"protocol
fault"* — que parece defeito do programa e é só escolha errada. Agora ele casa
pelo nome exato que veio no **seu** QR.

**A tela conta o andamento.** Três estados, na tela Máquina:
- *"Esperando você escanear…"* (com o relógio do QR)
- *"Escaneou — procurando o anúncio do celular…"*
- *"Conectado — pode espelhar a tela."*

**Ele desiste com um motivo, não com um silêncio.** O QR vale 2 minutos, como no
Android. Depois disso ele diz "o QR venceu, gere outro" em vez de procurar para
sempre. Se em 90 segundos nada aparecer, a resposta aponta o que costuma ser: o
**Firewall do Windows** (a rede precisa estar marcada como *Privada*, senão o
`adb` não recebe o anúncio) ou o **isolamento de clientes** do roteador. Nunca
"tente de novo".

## O que ainda pode dar errado — e não é código

Se o celular não anunciar, ou anunciar e o anúncio não chegar neste PC, nenhum
programa resolve: o bloqueio está no aparelho (depuração sem fio caiu, tela
bloqueada) ou no caminho (firewall, rede de visitante, isolamento). O que mudou
é que agora você fica sabendo **em 90 segundos, com o nome do que conferir**, em
vez de ficar olhando uma tela parada.

## Como testar

1. Abra **Máquina** → *Depuração sem fio* → gerar QR.
2. Escaneie e **não faça mais nada**. Observe o andamento embaixo do código.
3. Se conectar: *"Conectado — pode espelhar a tela."*. Aí é só pedir o espelhamento.
4. Se não conectar em 90 s, a tela diz o que conferir — me manda o texto que
   aparece que eu sigo daí.

## Números

- Suíte: **4616 passed** (6 falhas de ambiente, como sempre).
- `test_sem_fio.py`: **55** testes (7 novos só do pareamento automático).
- Manifesto: **733 arquivos** @ 0.99.9.

Depois dos passos 1 e 2 e 3, a missão que você deu — conectar o celular, chamar
o JARVIS por ele, e abrir algo no PC pelo celular — volta a andar. O passo 1 era
este.
