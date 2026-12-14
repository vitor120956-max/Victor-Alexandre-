# 0.99.19 — por que a IA se recusa e por que a resposta sai sem sentido

Fui medir em vez de opinar. A resposta está na **arquitetura do chat** — e as duas queixas
têm a mesma raiz.

## O chat tenta a skill ANTES do modelo

Desde a versão 0.79.0, o JARVIS faz assim:

1. procura uma **skill** que combine com a sua frase
2. se nenhuma servir, **aí** chama a IA

O motivo é bom: sem isso a IA inventava que tinha executado coisas. Mas com **372 skills**
instaladas, isso virou uma armadilha.

## Os números que eu medi

Perguntas normais, testadas contra as skills reais:

| Sua pergunta | Skill que "casou" | Pontuação |
|---|---|---|
| `qual a capital da frança` | `celular.acesso` | 0,33 |
| `quem descobriu o brasil` | `celular.sem-fio` | 0,44 |
| `me explica o que é o sol` | `celular.sem-fio` | 0,62 |

**Nenhuma dessas tem nada a ver com celular.** Mas o casamento é por vocabulário, e
"capital", "descobriu" e "sol" batem em algum lugar.

## É exatamente aí que nasce a recusa

Na faixa do meio, o JARVIS responde:

> *"Encontrei a skill 'X', mas falta o campo Y."*

**E a IA nunca é chamada.** Você pergunta uma coisa, ele pede um parâmetro de uma skill que
não tem relação nenhuma. Parece que ele "se recusa" — mas ele só pegou o caminho errado.

Isso é a **incoerência** que você viu. Não é a IA respondendo mal: é a IA **não sendo chamada**.

## O que entrou: "Por que a IA não respondeu"

Pergunte no chat:

> **"por que a IA não respondeu: qual a capital da frança"**

Ele vai te dizer:
- qual skill capturou sua pergunta, com a pontuação medida
- em qual dos três caminhos ela caiu
- **e o que digitar para chegar de verdade à IA**

## A saída, hoje

Escreva assim:

> **"pesquise na web sobre a capital da França"**

Esse caminho **não passa pelo casamento de skill** — vai direto para a busca e para o modelo.

Se a resposta continuar ruim por aí, o problema é outro: a **chave da IA** (cota no limite).
O diagnóstico também avisa isso.

## Um erro meu, no meio do caminho

Minha primeira versão disse que "o sol" foi capturado pela skill `celular.sem-fio`, porque vi
pontuação 0,62. **Errado.** Aquela pontuação veio sem nenhum termo forte — coincidência de
vocabulário. Sem termo forte, nenhuma skill age e a pergunta segue para a IA.

Eu tinha lido o número e ignorado a coluna do lado. Corrigi, e **escrevi um teste que guarda
esse erro** para não repetir.

---

## Faça

1. `atualizar.bat`
2. No chat: **"por que a IA não respondeu: [sua pergunta]"**
3. Me manda o que ele respondeu

Com o número na mão eu consigo dizer se é o casamento de skill ou a chave.

**Números:** 4670 passed, 6 falhas de ambiente. 372 skills. Manifesto 743 @ 0.99.19.
