# 0.99.0 — desligar e ligar o PC

Sua resposta decidiu o desenho: **os dois** (celular e chat), **a qualquer
momento**, e o PC **no cabo**. Com cabo, o caminho existe. Mas há uma escolha
técnica que muda a confiabilidade — e ela não é óbvia.

## O que ficou pronto

Peça no chat:

> **desliga o pc** · **hiberna** · **cancela o desligamento** · **diagnostico de energia**

## A escolha que importa: hibernar bate desligar

Você quer ligar a qualquer momento. Os dois caminhos existem, mas **não são
iguais**:

| | Acorda no horário | Acorda por rede |
|---|---|---|
| **Hibernar** | sempre | quase sempre |
| **Desligar** | depende | **só se a BIOS aceitar** |

O motivo: hibernando, o Windows **arma** a placa de rede e o firmware guarda o
pedido. Desligado de verdade, o Windows **não arma nada** — só a BIOS pode
salvar, e isso não é universal entre placas.

**Por isso eu recomendo hibernar.** Acorda sozinho no horário que você marcar, e
por rede na maioria das máquinas.

## Primeiro passo: medir

> **diagnostico de energia**

Isso lê: é cabo ou Wi-Fi, qual o MAC, a opção "acordar com pacote mágico" está
ligada, e o **Fast Startup** está ativo.

Duas coisas quebram o plano e são as causas nº 1:
- **Wi-Fi** em vez de cabo — quase nunca acorda
- **Fast Startup ligado** — faz "desligar" hibernar o kernel *sem* armar a placa

Se o diagnóstico disser que falta algo, ele diz **o que** e **onde**.

## A parte honesta sobre a BIOS

**Não dá para ligar/desligar pela BIOS pelo JARVIS.** A UEFI roda antes do
sistema: sem rede, sem serviço, sem porta. Não existe comando.

O que dá: **ler** o que ela decidiu e te dizer o que falta. Mudar exige uma
pessoa no teclado durante o boot — e essa é a única parte que sobra para você,
não por preguiça minha, mas porque fisicamente não há outro caminho.

Se precisar mexer, é: `Power On By PCI-E` (ASUS), `Wake on LAN` (Dell) ou
`Resume by LAN` — e **desligar** `ErP`/`Deep Sleep`, que cortam a energia da
placa.

## Uma limitação que nenhum código resolve

O **desligar** chega de qualquer aparelho: você pede pelo celular, o servidor
roda `shutdown`.

O **ligar** não pode sair do próprio PC. Precisa de alguém acordado mandando o
pacote — o celular, o roteador, ou o timer que o PC agendou antes de dormir.
Quando o PC está desligado, não há JARVIS para pedir.

**Desligar pede confirmação e dá 60 segundos** para cancelar. Depois disso não há
volta pelo chat — o chat vai junto com o PC.

Suíte: **4557 passed** (6 falhas de ambiente, as mesmas no commit base).
