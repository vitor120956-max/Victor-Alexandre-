# 0.95.18 — a tela apagada que apagou o próprio espelhamento

Você acertou a causa antes de mim: *"parou e apagou a tela; por consequência da tela
apagada o jarvis foi desconectado"*.

O comando estava no próprio print:

```
scrcpy.exe -s 192.168.15.22:35461 --turn-screen-off
```

## O que faltava

`--turn-screen-off` faz **duas** coisas: apaga o painel do celular e mantém a imagem na
janela do PC. Não faz a terceira — **impedir o aparelho de dormir**.

Apagar a tela e ficar acordado são flags diferentes. No Android, dormindo é o Wi-Fi que
solta a sessão do `adb`. A janela não morreu sozinha: morreu **porque a conexão morreu**.

A documentação do scrcpy: *"keep the phone awake with `--stay-awake`"*, e sobre Wi-Fi,
em quatro palavras: *drops when phones sleep*.

Então era exatamente o que você suspeitou na pergunta anterior — **sim, tem como
evitar**, e agora está evitado: `--stay-awake` entra sempre, com ou sem
`--turn-screen-off`.

## A segunda pista do print

Olhe as portas: **`:35461` às 23:52** e **`:45727` às 23:54**. Mesmo aparelho, dois
minutos, porta diferente.

Cada "conecta" abria uma conexão **nova**, e o `adb` acumula: o aparelho passa a
aparecer em várias entradas ao mesmo tempo. O scrcpy escolhe uma delas sem saber qual
está viva — e uma conexão morta ocupando lugar é o que faz o programa recusar.

Duas correções:

- se já existe uma conexão **viva**, ela serve — o JARVIS usa a existente em vez de
  abrir outra;
- conexão **morta** é descartada antes de procurar de novo, em vez de ficar no meio.

## O que muda para você

| antes | agora |
|---|---|
| espelha, tela apaga, celular dorme, janela morre | o aparelho fica acordado enquanto a janela estiver aberta |
| cada "conecta" abria outra porta | reaproveita a conexão que já está viva |
| mensagem mandava rodar `celular.plano` | diz o que fazer: "reconecta o celular" e abre de novo |

## Testes

`test_celular.py` **+3**: `--stay-awake` presente com e sem `--turn-screen-off`;
`descobrir` prefere a sessão viva em vez de abrir outra; conexão morta é limpa antes.

Suíte: **4472 passed**, 7 skipped, e as 6 falhas de ambiente de sempre.
