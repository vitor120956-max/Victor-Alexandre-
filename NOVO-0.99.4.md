# JARVIS 0.99.4 — teu JARVIS parou, e não era culpa tua

## Primeiro: o que fazer AGORA, sem esperar nada

Teu JARVIS está quebrado no disco. A saída é rápida:

**Clique duas vezes em `consertar-arquivos.bat`.**

Mas tem um detalhe: o `consertar-arquivos.bat` que está na tua pasta é o
**antigo**, e ele só sabe procurar arquivo faltando ou vazio. No teu caso os
arquivos existem e são grandes — ele ia dizer "tudo no lugar" e não consertar
nada. Então, na prática:

**Baixe o zip de novo e descompacte por cima**, mantendo `.env`, `storage` e
`.venv`. É o único jeito de consertar com o que está aí. Depois desta versão
(0.99.4), o `consertar-arquivos.bat` passa a enxergar o problema sozinho e você
não precisa mais fazer isso na mão.

## O que aconteceu

Duas mensagens, e elas contam a história inteira:

```
A atualização não veio inteira — seguindo com a versão atual. (o download não fechou)
```

```
ImportError: cannot import name 'LeanError' from 'server.lean'
```

A primeira não te disse nada — e isso era um defeito meu. "o download não fechou"
era o texto genérico. O código **sabia** qual arquivo tinha falhado e por quê, mas
jogava essa informação fora antes de te mostrar. Agora ele diz:
`web-dist/assets/index.js: ConnectError (e mais 3)`.

A segunda é o resultado: metade dos arquivos ficou nova, metade ficou velha. O
`skill_registry.py` novo pede `LeanError`, e o `lean.py` do teu disco é de uma
versão em que essa classe ainda não existia. Não é arquivo corrompido — é arquivo
**de outra época**, com o tamanho normal. Por isso nenhuma checagem de "o arquivo
está aí e tem 30 KB?" ia pegar.

## As três coisas que faltavam

**1. Conferir depois de copiar.** O zip inteiro copiava e ia embora sem olhar
para trás. Agora, terminada a cópia, ele pergunta ao Python se cada arquivo novo
encontra tudo o que importa. Não encontra → fala alto.

**2. Voltar.** O backup sempre foi gravado em `atualizacao/backup-<data>` — e
nunca ninguém leu aquilo. Backup que ninguém restaura não é backup. Agora existe
volta: árvore que não fecha depois de aplicar, o JARVIS volta o backup sozinho,
antes de tentar subir.

**3. Saber quando está misturada.** O `consertar-arquivos.bat` agora pergunta ao
Python se a versão dos arquivos combina entre si. Se não combinar, ele baixa e
copia por cima — em vez de dizer "tudo no lugar".

## O que você faz depois do zip

1. `consertar-arquivos.bat` (ou o zip por cima, como falei)
2. `iniciar-jarvis.bat`
3. Preparar celular → listar aparelhos → escolher o A34

Testes desta versão: **4584 passando**.

## Uma coisa que eu preciso te dizer

Errei feio no 0.99.3. Eu vi a mensagem do `NameError`, achei a causa e corrigi —
mas não perguntei **por que** o `lean.py` estava velho. Corrigi o sintoma e deixei
a causa de pé, então ela voltou na subida seguinte com outra cara. As três coisas
acima são a causa, não o sintoma.
