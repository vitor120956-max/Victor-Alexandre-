# 0.101.0 — tela na vertical ou na horizontal, e teclado para jogar

Sua frase:

> **agr ta funcionando bem mas para melhorar crie um menu para poder deixar a
> tela na vertical ou na horizontal e tambem vou querer mapear o teclado no
> celular para poder jogar**

Bom saber que está funcionando. Fiz o menu — e preciso ser reto numa parte do
pedido.

## O menu

Na tela **Máquina**, no cartão do celular, agora tem um botão **Opções**:

| Tela do celular | O que faz |
|---|---|
| **Automática** | o celular gira sozinho, como sempre |
| **Vertical** | a tela do celular fica em pé |
| **Horizontal** | a tela do celular fica deitada |

Muda **na hora**, mesmo com o espelho aberto: a janela do PC acompanha. A tela
que gira é a **do aparelho** — não é a imagem deitada no PC (isso o scrcpy já
fazia, mas o conteúdo fica de lado e não serve para jogar).

O menu faz o mesmo que o atalho `Alt+R` dentro da janela do scrcpy. Agora você
não precisa decorar atalho.

Um aviso: se o app aberto só funciona em uma posição (jogo travado em retrato),
ele aparece deitado dentro da tela girada. Não é defeito.

## O teclado para jogar

| Teclado | O que faz |
|---|---|
| **Padrão** | para digitar |
| **Físico (jogos)** | o celular passa a ver um teclado de verdade, como se tivesse um ligado nele |

Escolha e clique em **Espelhar** de novo. **Na primeira vez**, aperte **Alt+K**
na janela do celular e confira o layout (Português) — sem isso as teclas podem
sair trocadas.

## O que eu não fiz, e por quê

**Mapear uma tecla para um ponto da tela** (tipo WASD virar o direcional do
jogo) o scrcpy **não faz**. Ele é um espelho, não um emulador. Não existe
opção, atalho ou configuração que ligue uma tecla a um toque na tela.

O programa que faz isso é o **QtScrcpy**: é gratuito, de código aberto, e tem um
editor visual em que você arrasta a tecla para cima do botão do jogo. Só que ele
é **outro programa**, com a própria janela — não dá para colocar dentro do menu
do JARVIS sem trocar o espelho inteiro.

**Me diga qual jogo você quer jogar.** Com isso eu te digo se:
- o jogo aceita teclado (aí o "Físico (jogos)" já resolve, sem instalar nada), ou
- o jogo só aceita toque (aí o caminho é o QtScrcpy, e eu te mostro como trazer
  ele para o PC — e o que muda no seu, que tem 3,7 GB de memória).

## Testes

`test_celular_tela.py` (23 novos): os três modos, o caminho de Android antigo, a
leitura de volta que desmascara comando que "passa" sem girar, o teclado
lembrado, a troca de renderizador que não perde o `--keyboard`.
`opcoesEspelho.test.ts` (4): o menu ignora valor que não existe em vez de ficar
em branco.
