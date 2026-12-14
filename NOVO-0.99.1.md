# 0.99.1 — a atualização baixava tudo (e por quê)

Você disse: *"está dando erro, demorando muito, baixando todos os arquivos em
vez de só os que foram alterados"*.

**Você estava certo, e a causa é real.** Medi.

## O que estava acontecendo

A atualização inteligente baixa **arquivo por arquivo** — mas ela só sabia usar
**um caminho**: `raw.githubusercontent.com`.

Testei daqui: esse caminho devolve **`000`** (conexão derrubada), enquanto
`api.github.com` responde **200 com o mesmo arquivo**.

Sem esse caminho:
1. O **manifesto** (a lista do que mudou) não era baixado — então ele nem
   conseguia comparar.
2. Sobrava baixar o **zip inteiro**: ~3,5 MB e ~460 arquivos, para trocar 5.

Era isso que você viu: o zip completo, toda vez.

## A correção

Agora existe uma **segunda rota** — a API do GitHub — que entrega arquivo por
arquivo. Ela entra **antes** de desistir e cair no zip.

E não afrouxei nada: o `sha256` do manifesto continua conferindo cada arquivo.
Uma rota alternativa que entregasse conteúdo errado continua sendo recusada —
tem teste que prova isso.

## E a camada do PC — ligada

Como você pediu, `JARVIS_HOST_PC=1` entrou no `iniciar-jarvis.bat`.

Agora **"abre o bloco de notas" pelo celular funciona** — era isso que respondia
"a camada do PC está desligada".

Confiança na rede de casa, como você escolheu. A confirmação continua em cada
pedido: quem está na rede abre programa, mas nada abre sozinho. Se quiser
desligar: `JARVIS_HOST_PC=0` no `.env`.

## Para aplicar

Feche o JARVIS e abra pelo `.bat`. Ele atualiza sozinho — e desta vez deve levar
poucos segundos, só com o que mudou.

Se ainda demorar, me diga quantos arquivos ele disse que baixou. O número é a
prova: se for ~460, a rota ainda está bloqueada; se for ~20, é o delta
funcionando.

Suíte: **4561 passed** (6 falhas de ambiente, as mesmas de sempre).
