# 0.99.21 — gestos da mão controlam o PC (com a trava que você pediu)

Sua ideia está no ar. Mas tem **uma coisa que você precisa saber antes de testar**: eu não
consegui entregar 100% nesta versão, e vou dizer exatamente o que falta.

## O que já funciona

- A tela **Gestos** (menu lateral)
- A câmera abre quando **você clica** em ligar
- O JARVIS reconhece **6 gestos** e mostra na tela **o que ele entendeu** e com quanta certeza
- O servidor aperta a tecla no Windows
- **Todas as travas** que você escolheu

## O que falta: o modelo da mão

O reconhecimento usa o `hand_landmarker.task` (~7 MB, do Google). **Eu não consegui baixá-lo
do meu lado** — o servidor dele está fora do meu acesso. Mas o download é simples e roda no
**seu** PC.

**No chat, peça:**

> **"prepara o modelo dos gestos"**

Ele baixa do endereço oficial do Google e confere se o arquivo é o modelo de verdade (arquivo
pequeno demais é recusado e apagado — já vi a rede devolver página de erro em vez de binário).

*(O `atualizar.bat` deixou isso pendente de propósito: baixar binário da internet é efeito
colateral e eu não faço sem você pedir.)*

## Como funciona (e por que não é tudo no computador)

Uma página **não pode** apertar tecla no Windows — é trava do navegador. Então a divisão é:

```
câmera → reconhecimento no aparelho → nome do gesto → servidor → tecla
```

**O vídeo não sai do seu aparelho.** Só o nome do gesto e a confiança vão para o servidor. Isso
é privacidade, não economia.

## Os gestos

| Gesto | O que faz |
|---|---|
| **Palma aberta** | tocar / pausar |
| **Mão aberta subindo** | rolar para cima (descendo, para baixo) |
| **Dois dedos subindo** | volume (descendo, para baixo) |
| **Dois dedos em pé** | próxima faixa |

**Joinha não curte nada.** Curtir quando erra **publica para outra pessoa** — fica desligado a
menos que você peça.

## Sua trava, com números

- Não liga sozinho — a câmera só abre no seu clique
- Gesto com **menos de 72% de certeza** é ignorado
- **0,4 s** entre repetições (senão mão parada rolaria a tela sem parar)
- **Desliga sozinho em 2 minutos** sem gesto

## Dois bugs que os testes pegaram — e eram graves

**1. Punho fechado era lido como "joinha".** O polegar dobrado estava sendo contado como
esticado. Com a tecla ligada, isso seria um curtir acidental.

**2. A mesma mão que sobe era sempre "palma".** A checagem de forma vinha **antes** da de
movimento — então **"mão subindo" nunca aconteceria**. Sua ideia inteira não funcionaria, e
era um bug de uma linha. Só apareceu porque o teste comparava dois quadros seguidos.

## O que eu não fiz (e por quê)

**Abrir e fechar apps por gesto.** Isso mexe em coisas que você não vê, no meio do que você
está fazendo. Antes de existir, quero os 4 gestos acima estáveis no seu aparelho — e o modelo
baixado.

---

## Faça

1. `atualizar.bat`
2. No chat: **"prepara o modelo dos gestos"**
3. Menu **Gestos** → **Ligar a câmera**
4. Levante a mão aberta e veja se aparece **"Palma aberta"** na tela

**A câmera exige `localhost` ou `https://`.** Pelo túnel (`http://localhost:8000`) funciona;
por `http://192.168.x.x` o navegador nem oferece — o mesmo motivo do microfone.

Se o gesto não for reconhecido, me diga **o que apareceu na tela** ("Nenhum" ou um gesto
errado). Com isso eu ajusto o limiar.

**Números:** 4689 passed + 259 front, 6 falhas de ambiente. Manifesto 751 @ 0.99.21.
