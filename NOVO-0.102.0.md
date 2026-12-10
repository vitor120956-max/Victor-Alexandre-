# 0.102.0 — o primeiro passo para jogar com o teclado

Sua frase:

> **Um call of duty mobile um forza um need for speed e por ai vai ou jogos de
> luta**

## O diagnóstico

Esses quatro — Call of Duty Mobile, Forza, Need for Speed e os de luta — são
jogos de **toque**. O boneco só anda com o dedo no vidro.

O teclado "Físico (jogos)" que entrou na 0.101.0 entrega um teclado de verdade
ao celular, e **não resolve para eles**: o jogo não sabe o que fazer com um
teclado. Por isso, na 0.101.0, eu disse que mapear tecla para um ponto da tela o
scrcpy não faz.

## O que eu fiz nesta versão

O primeiro tijolo: **o JARVIS agora sabe tocar na tela do seu celular sozinho.**
É o que o mouse faz na janela do espelho, só que por uma conexão própria, sem
precisar do espelho aberto.

Para você ver funcionando, tem um botão novo: **Máquina → Opções → Testar o
toque**.

1. Deixe a **tela do celular ligada**.
2. Clique em **Testar o toque**.
3. Olhe o celular: uma **bolinha branca** aparece no meio da tela e desliza um
   pouco para a direita.

Abaixo do botão aparece o que aconteceu em cada passo. **Se não der, me mande
um print dessa parte** — com ele eu sei onde parou.

## O que esta versão ainda não faz

Apertar uma tecla e o boneco andar. Esse é o próximo passo, e ele depende de
três coisas:

| O que falta | Por quê |
|---|---|
| este teste passar no seu celular | é a única parte que eu não consigo testar daqui |
| ler as teclas do PC | para saber qual tecla foi apertada |
| o mapa de botões de cada jogo | depende de onde os botões estão na tela do seu celular |

O plano, se o teste passar, é este:

| Jogo | O que o mapeamento faz |
|---|---|
| Call of Duty Mobile | WASD vira o direcional; os botões de tiro e de mirar viram teclas |
| Forza / Need for Speed | as setas viram os botões de direção, acelerador e freio |
| Luta | cada botão de golpe vira uma tecla |

É o que os emuladores de Android fazem. **Não é instantâneo**: mirar com o
mouse, por exemplo, é a parte mais difícil, e eu só vou saber depois de testar
no seu aparelho.

## Testes

`test_mapeamento.py` (41 novos): o formato do toque conferido byte a byte com a
fonte do scrcpy 5.0.1, a ordem dos passos, o dedo que não fica preso quando a
conexão cai, a bolinha que é restaurada, a tela apagada que para o teste, e o
relatório que diz onde parou.
