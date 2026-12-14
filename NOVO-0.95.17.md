# 0.95.17 — "ficar conectado" não existe. Mas "cair e não voltar" também não devia.

Sua pergunta foi melhor que a minha resposta. Você separou as três causas antes de mim:

**reinício** (o modo rede volta ao padrão no boot) · **troca de IP** (DHCP dá outro
endereço) · **tela apagada** (economia de bateria derruba a sessão).

E aí perguntou o que importa: *"não tem como evitar isso?"*

## A resposta honesta: daqui, não

Quem fecha a conexão é o `adbd` do **celular**. O PC não tem como manter uma sessão
aberta à força. Se eu dissesse "agora fica conectado", você descobriria que era
mentira no pior momento — na hora de espelhar. Então a resposta agora começa pela
verdade, em vez de te deixar descobrir sozinho.

## Mas tinha duas coisas erradas do meu lado

**1. Eu te mandava digitar um IP que você não tem como saber.**

```
você: "conecta no meu celular"
eu:   “” não é IP:PORTA
```

O IP muda por DHCP. E o endereço **nem precisa existir na conversa**: o `adb` acha o
celular pareado pelo mDNS — é isso que a descoberta sem fio faz. Eu mandava você
fazer, à mão, exatamente o que o programa já sabia fazer sozinho.

Agora `conecta no meu celular` acha o aparelho na rede e conecta. E se você digitar
um endereço, ele usa o seu — não sai procurando outro.

**2. Queda não é ordem de derrubar.**

"o celular caiu de novo", "o celular desconectou", "quero deixar o celular sempre
conectado" — todas caíam em **`sugerir`**, que é eu desconversando: sem skill, sem
passo, sem nada.

Agora existe a ação **`reconectar`**: se já está conectado, não mexe em nada e diz
isso; se caiu, procura e volta. E separei o vocabulário de propósito — "caiu" e
"desconectou" são **queda** (quer voltar), "derruba" e "desliga" são **ordem** (quer
derrubar). Se eu misturar as duas, desligo o aparelho de quem pediu para religar.

## O espelhamento se defende sozinho

Antes, com a conexão caída, ele parava em "não há aparelho". Agora tenta reconectar
uma vez antes de desistir — e quando funciona, diz: *"A conexão tinha caído e eu
reconectei sozinho"*. Quando não funciona, mostra o motivo real que o `adb` devolveu,
em vez de engolir.

## O que você pede, na prática

| você diz | o que acontece |
|---|---|
| "conecta no meu celular" | acha na rede (mDNS) e conecta, **sem IP** |
| "reconecta o celular" | se caiu, volta; se está conectado, não mexe |
| "o celular caiu de novo" | a mesma coisa |
| "como está o sem fio" | mostra o estado antes de tentar |
| "espelha a tela do celular" | reconecta sozinho se precisar, e abre com `-s` |

Depois do `conecta`, o espelhamento funciona direto — sem repetir nada.

## Testes

`test_agente_local.py` **+12** (frases de queda, e a separação queda × ordem),
`test_celular.py` **+4** (reconexão no espelhamento, motivo real quando falha,
conectar sem IP, conectar com IP não desvia).

Suíte: **4469 passed**, 7 skipped, e as 6 falhas de ambiente de sempre.
