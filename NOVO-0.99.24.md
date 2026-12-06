# 0.99.24 — a atualização que dizia "pronto" sem trocar nada

Você me mandou duas coisas de uma vez, e as duas valeram.

## Primeiro: a IA. Confirmado, funciona

> **"A IA externa respondeu em 980 ms (provedor OpenRouter)"**

**Você tem chave, e ela está no ar.** Isso deixa de ser dúvida: quando você conversa com o
JARVIS e o assunto não é um comando, quem responde é um **modelo de verdade**, não regra de
texto.

E eu já sei o que faltava ali: **a tela não te contava isso**. Você usou o JARVIS por semanas
sem saber com quem estava falando. Agora o topo do chat mostra, sempre:

> ✅ **Conversando com `deepseek/…:free`** — via OpenRouter

Se um dia a chave cair ou você desligar o modelo, ele diz **isso** — em vez de fingir que
está tudo normal.

## Segundo: o print do espelhamento me mostrou um erro meu

Repare no caminho que aparece na sua tela:

```
D:\JARVIS\storage\ferramentas\scrcpy\scrcpy.exe
```

Não tem **pasta de versão**. É uma pasta "plana". E o meu código, ao atualizar, fazia isto:

1. via que `ferramentas\scrcpy` já existia;
2. **devolvia pronto, sem fazer nada**.

O `scrcpy-win64-v5.0.1` era baixado e extraído **ao lado** — e nunca entrava em uso. Você
clicaria em "preparar celular", leria *"atualizei para 5.0.1"* e a janela continuaria preta,
rodando a 3.3.1.

**Isso é pior que não atualizar.** Agora a pasta nova **toma o lugar** da velha, e a velha é
apagada.

## O que fazer

1. **Espelhar** → ele deve recusar abrir e avisar que a ferramenta está velha.
2. **preparar o celular** → baixa só o scrcpy, **troca de verdade** e mostra a versão.
3. **Espelhar** de novo.

Se depois disso a versão na tela **não** for 5.0.1, me diga o número que apareceu: aí o
problema é outro e eu paro de chutar.

## O que eu consertei de fato

| Antes | Agora |
|---|---|
| "já está instalado" só porque o arquivo existia | mede a versão e compara |
| atualizava ao lado, sem entrar em uso | troca a pasta, apaga a velha |
| escolhia por ordem alfabética (`v3` antes de `v5`) | **a versão decide** |
| escolhia o caminho mais curto | versão medida ganha da pasta plana |
| você não sabia se tinha chave | o chat diz, sempre |

## Um detalhe honesto

A versão do seu scrcpy **não está no nome da pasta** — só o `--version` dela sabe. Então eu
pergunto ao próprio programa, uma vez, na hora de preparar. Se ele não responder, eu **não
invento** um número: aí eu digo que não consegui medir, e o espelhamento abre normalmente em
vez de te bloquear por causa de uma medida que falhou.
