# 0.100.0 — a imagem chegou. Agora sem fila.

Sua frase:

> **agr ta mostarndo imagem o problema e o delay de telha do celular para o pc o
> celular responde rapido mas o pc demora para mostrar a imagem**

## A boa notícia primeiro

**A 0.99.30 funcionou.** A imagem aparece. O que sobrou é o atraso — e ele tem
causa, não é "o scrcpy é lento".

## Por que o PC demora

O console do seu PC já vinha dizendo isto, e eu tinha lido como aviso sem
importância:

```
INFO: D3D11VA not available: the renderer is not Direct3D 11
INFO: Interop: software
INFO: Video decoding: software
```

Traduzindo: **o seu PC não usa placa de vídeo para decodificar a imagem do
celular — usa o processador.** E o seu celular manda a tela inteira (o A34 é
1080×2340) a até 120 quadros por segundo. O processador não acompanha, os
quadros ficam na fila, e a imagem chega atrasada. Por isso o celular responde na
hora e o PC demora: o atraso está na fila do PC, não no aparelho.

A documentação do scrcpy diz o mesmo em uma linha: *"menos pixels = menos carga
para a CPU e, portanto, menos atraso"*.

## O que o JARVIS faz agora

| | antes | agora |
|---|---|---|
| imagem enviada ao PC | tela inteira, até 120 quadros/s | **1024 de lado, no máximo 30 quadros/s** |
| quem decide | você não tinha escolha | o JARVIS, pelo que o seu PC mostrou |
| próximo clique | de novo a fila | **já abre no modo certo** (fica lembrado) |
| quando o renderizador falha | 3 s de janela preta por tentativa | **0,5 s** — a falha provada não espera |
| tela inteira | — | peça **"espelha em qualidade total"** |

O **modo rápido** é a mesma tela com menos trabalho para o PC: cerca de um quinto
dos pixels e no máximo 30 quadros por segundo. A imagem fica menor na tela — se
quiser a tela inteira, é só pedir.

Uma coisa a mais, já que o atraso é o assunto: você está por **Wi-Fi**. Com o
cabo USB o atraso cai mais ainda.

## O que eu não sei

**Não tenho como medir o atraso aí no seu PC.** O que eu medi foi a espera que
era minha: 3,0 s → 0,5 s quando o renderizador falha. O resto é conta: cerca de um quinto
dos pixels e no máximo 30 quadros por segundo (o aparelho pode mandar até 120). A redução de carga é certa; o
ganho em milissegundos na sua tela, só você pode dizer. **Me diga se melhorou** —
se não melhorou, o próximo passo é trocar o codec, e eu sei qual.

## E a lista que você mandou

Você pediu três coisas: o que presta, qual caminho vale começar, e *"quero o
JARVIS fazendo isso por mim"*. As três estão aqui.

**O que o JARVIS já faz, sem instalar nada:**

- **Cotação e câmbio** — 4 skills novas: `mercado.cotacao`, `mercado.cambio`,
  `mercado.carteira`, `mercado.token`. Só leitura: ele informa o preço, não opera.
- **Gmail** — ele já lê a caixa por IMAP e tria por importância.
- **Fila de posts** — escrever e organizar o texto; publicar é pelo navegador.
- **Skills de day trade** — são texto (200 KB), o JARVIS importa e usa como
  roteiro de disciplina.

**O veredito dos nove:**

| programa | roda no seu PC? | veredito |
|---|---|---|
| **Riskfolio-Lib** | sim | o único da lista que faz sentido aqui — mas com 3 meses de histórico grátis o cálculo é chute com fórmula |
| **11 skills de day trade** | sim | texto, não pesa nada; não preveem preço, são rotinas de disciplina |
| **Freqtrade** | só em teste | operar de verdade exige corretora, chave de API e dinheiro em risco; sem estratégia, o otimizador só ajusta ruído |
| **Howtrader** | só em teste | o mesmo que o Freqtrade, com menos gente para ajudar quando quebra |
| **n8n** | roda, mas não fica de pé | o gatilho precisa de alguém ouvindo 24 h, e o seu PC desliga |
| **MoneyPrinterTurbo** | roda, mas trava | 2 GB; renderizar um vídeo de 60 s toma a máquina inteira por minutos |
| **PeakCut** | roda, mas trava | sem placa de vídeo, 1 h de vídeo pode levar mais de 1 h |
| **Postiz** | não | Docker não instala no seu Windows e o agendador precisa de VPS |
| **StockSharp** | não | é .NET; seria uma segunda plataforma inteira para manter |

**Qual caminho vale começar:** nenhum dos dois é "o programa". O que paga primeiro
é **publicar com constância** (conteúdo) e **decidir com preço na mão**
(trading) — e as duas coisas já funcionam hoje sem instalar nada.

**O que não entra agora:** bot operando sozinho. Não é só o PC: operar exige
corretora com API, chave e dinheiro em risco, e a decisão de arriscar dinheiro
não é de um programa. O JARVIS lê e informa; quem decide é você.

Para ver a ordem completa, peça: **"qual o plano do dinheiro?"**

## Testes

`test_celular_atraso.py` (23 novos): a decisão do modo, os argumentos do scrcpy,
a memória que sobrevive ao fechar do programa, a prova de que silêncio não é
aceleração, e o tempo de espera medido com um scrcpy de verdade.
`test_mercado.py` (12) e `test_ferramentas_fora.py` (27).
