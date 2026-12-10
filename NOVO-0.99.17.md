# 0.99.17 — "jogando, do nada a tela dá umas paradas por alguns segundos"

Pergunta feita na hora certa: **antes** de atualizar.

## Resposta curta

**Medir, ele mede — e agora mede o seu caso. Consertar, não.** E o mais importante: a maior
parte disso **já existia** desde a 0.92.4, e eu tinha esquecido de te contar.

## O que já existia

A skill `celular.diagnostico` já lê:

- **quadros travados** (`gfxinfo`) — quais apps desenham devagar, com corte em 10% e 25%
- **temperatura** de CPU e bateria
- **ANR** — qual app travou e por quê

## O que faltava — e é justamente o seu sintoma

| O que você sente | O que mede | Já existia? |
|---|---|---|
| Lentidão **contínua** no rolar | jank (`gfxinfo`) | ✅ |
| Parada **repentina**, de alguns segundos, que volta | **taxa de atualização** (`dumpsys display`) | ❌ agora |
| "uns segundos e volta" com aparelho quente | **throttling** (`dumpsys thermalservice`) | ❌ agora |

A diferença importa: jank é quadro lento — dá sensação de arrasto. **A sua parada que volta
sozinha tem outra assinatura**: o Android baixou a taxa de atualização (120 → 60 → 30 Hz) ou se
limitou por calor. São defeitos diferentes e agora são medidas diferentes.

## A causa que faltava na fila

Já existiam: calor, app travado, memória, armazenamento. **Faltava o jogo.**

E isso importava: com os sintomas que você descreveu, a fila colocava **"app travado"** na
frente — te mandando limpar cache de um jogo que não tem defeito nenhum. Agora ela abre em:

> **"O jogo exige mais do que o aparelho entrega"** — com o teste honesto:
> *baixe a qualidade gráfica um nível e jogue o mesmo trecho; se a parada sumir, era carga.*

## O limite, sem rodeio

**Isto mede, não conserta.** Nenhuma linha de código faz um A34 renderizar como um topo de
linha, e desligar o throttling exige root — o que não é recomendado.

O que ele faz: dizer se a parada vem do **calor**, da **taxa de atualização** ou do **próprio
jogo**. Assim você para de trocar app por app à toa.

## Um detalhe que vale ouro no seu caso

Você tem **três** sintomas no mesmo A34 (toque, frame, microfone), todos anteriores ao JARVIS.
Se o diagnóstico mostrar **throttling severo** ou **taxa reduzida**, isso liga os três: um
aparelho que esquenta e se limita explica travamento de tela, e o mesmo calor castiga o resto.

### Testes que me pegaram

- `test_plano_acao.py` recusou os dois achados novos até eu registrar os ids
- `test_varredura.py` recusou as leituras sem exemplo **e** o número fixo "29 leituras"

---

## Depois de atualizar, faça

1. `atualizar.bat`
2. **Máquina → Celular → Diagnóstico**
3. Marque os sintomas: **"A tela prende e depois volta"**, **"O frame fica lento"**,
   **"Esquenta antes de ficar lento"**
4. Me manda o que ele respondeu — especialmente **temperatura** e **taxa de atualização**

Com esses três números eu te digo se é o jogo, o calor ou o aparelho. E aí sim vale tentar
alguma coisa — não antes.

**Números:** 4663 passed, 6 falhas de ambiente. Manifesto 741 @ 0.99.17.
