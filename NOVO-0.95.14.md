# 0.95.14 — "abri" e, dois minutos depois, "troque o cabo"

A sua sequência, na mesma janela, diz três coisas incompatíveis sobre o mesmo
aparelho:

1. `ok: sim, como: mdns, serial: 192.168.15.22:42077` — **conectado, sem cabo**;
2. *"Abri o espelhamento — scrcpy.exe --turn-screen-off"* — disse que abriu;
3. *"Aparelho em estado offline"* + trocar cabo, porta USB, modo Download às
   cegas, assistência técnica.

O aparelho estava **no Wi-Fi, com a permissão dada e a conexão feita dois minutos
antes**. O item 3 mandaria você comprar cabo e procurar assistência técnica por
causa de um problema de rede. É o erro mais caro que este projeto pode cometer.

## 1. Por que o plano mandou trocar o cabo

`offline` não tinha ramo próprio no `plano()`: caía no plano de **"nenhum aparelho
aparece no adb"**. Mas `offline` é o oposto disso — o adb **vê** o aparelho e a
sessão caiu. E a causa mais comum, no Wi-Fi, não é cabo: é a conexão ter caído
(tela apagada, economia de bateria, IP novo).

Agora o plano pergunta **por onde** antes de sugerir qualquer coisa. Serial com
`:` é rede:

> **1. Isto é conexão de rede, não cabo** — `celular.sem-fio` acao: "desconectar"
> e depois acao: "descobrir". Sem cabo e sem reinstalar nada.

E se o serial não tiver `:`, aí sim fala de cabo — mas do aviso "Permitir
depuração USB?" na tela, não de driver.

## 2. Por que o espelhamento disse "abri"

`espelhar()` abria o processo e devolvia `aberto: True` **sem olhar**. Um `scrcpy`
que morre no primeiro segundo recebia a mesma resposta de um que funcionou.

Dois motivos prováveis no seu caso, e os dois agora aparecem:

- **o processo morreu** — o erro diz o que o scrcpy respondeu, em vez de "abri";
- **havia duas conexões** com o mesmo aparelho (`descobrir` rodou duas vezes:
  portas **42077** e **37887**) — e o scrcpy recusa com *"more than one device"*.
  Agora ele fixa o serial com `-s` e, quando há duas conexões vivas, diz o que
  fazer antes de tentar.

## 3. E seis mensagens mandavam você digitar `set` no prompt

Achei varrendo o código: **seis** mensagens (e duas delas eu tinha quebrado na
0.95.12, virando só *"Acrescente `set `"*) diziam para digitar
`set JARVIS_HOST_...=1`. Além de ser trabalho manual, **não funciona**: `set` no
prompt morre quando a janela fecha.

Todas apontam o `.bat` de duplo clique agora, e entrou um teste que percorre
`server/*.py` para a frase não voltar.

## O que fazer agora, na ordem

O espelhamento é o único passo que falhou — e provavelmente por causa das duas
conexões. Então:

1. **`celular.sem-fio` acao: "desconectar"** — derruba as conexões antigas (as
   duas portas).
2. **`celular.sem-fio` acao: "descobrir"** — conecta de novo, uma só.
3. **"espelha a tela do celular"** — aí sim, com uma conexão só.

Se ainda não abrir a janela, a resposta agora vai dizer **o que o scrcpy
respondeu** — e é isso que eu preciso para saber se falta driver no Windows
(aquele passo existe, mas só depois de o scrcpy reclamar, não antes).

## Números

- `server/celular.py` — `_plano_offline()` (rede × cabo), `resumo()` do offline
  sem afirmar cabo, `espelhar()` mede antes de abrir, escolhe o serial com `-s`,
  recusa duas conexões vivas, devolve o serial usado e não mente dizendo "abri";
- mensagens de celular/rede/PC/manutenção apontam `.bat` em vez de variável;
- testes: **+6** em `test_celular.py` (174 no arquivo), **+1** em
  `test_agente_local.py` (varredura de mensagens), 6 testes antigos atualizados
  para cobrar o `.bat` em vez da frase da variável;
- suíte: **4430 passed**, 7 skipped, com as mesmas 6 falhas de ambiente.
