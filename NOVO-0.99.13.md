# 0.99.13 — o log da atualização valeu mais que dez testes

Obrigado por colar o log. Ele mostra **dois erros meus**, e nenhum é do seu PC.
Responda **N** se acontecer de novo — mas a pergunta não deve mais aparecer.

---

## Erro 1: o manifesto estava velho

```
[delta] Baixei 26 e falharam 2: docs/ARVORE.md: sha256 não confere
```

**O que aconteceu:** eu gerei o `manifest.json` da 0.99.12 e **depois** editei
`docs/ARVORE.md` e `docs/TESTES.md`. O manifesto publicou o sha256 antigo de
dois arquivos. O seu atualizador conferiu, viu que não batia, e estava **certo**
em recusar — o hash é a prova.

**O que me incomoda:** a ferramenta que responde exatamente isso **já existia**.
O `gerar-manifesto.py --conferir` imprime *"manifest.json está velho"*. O problema
nunca foi falta de ferramenta — foi falta de alguém perguntar. E eu não perguntei.

**Correção:** agora a suíte pergunta sozinha. Um teste compara o manifesto com o
disco e reprova se divergir. Durante essa própria versão ele me pegou **duas
vezes** — depois de eu editar o `.ps1` e depois do bump de versão. É a prova de
que o buraco era real.

---

## Erro 2: o Windows perguntou o que nunca deveria

```
24%  178 de 739 arquivos  4:37   Deseja finalizar o arquivo em lotes (S/N)?
```

**O que aconteceu:** o atualizador copia os 739 arquivos para `D:\JARVIS` —
inclusive o **`atualizar.bat`, que estava rodando naquele momento**. O Windows
detecta que o arquivo mudou e pergunta.

**Por que é ruim:** qualquer resposta é ruim.
- **S** → mata a atualização em 24%.
- **N** → deixa o `.bat` velho, sem avisar.

E o pior: o próprio código **já tinha um comentário** dizendo *"o próprio .bat em
execução não pode ser sobrescrito"* — e tentava assim mesmo. Saber e não agir é a
pior forma de saber.

**Correção:** `.bat` e `.ps1` não entram mais na cópia. Uma linha na tela avisa
que eles vão na próxima vez, para não parecer falha. São poucos arquivos e o
`.bat` já se atualizava na execução seguinte de qualquer jeito.

---

## O que isso ensina

O contrato escrito no cabeçalho do script diz: *"o que roda em memória não é
tocado até você mandar"*. A cópia violava esse contrato **em silêncio** — e
silêncio é o que faz um erro pequeno custar 4,8 MB e 6 minutos no PC de alguém.

Dois testes agora cobram:
1. o manifesto tem de descrever o repositório de verdade;
2. a cópia não pode tocar no que está rodando.

---

## Para você, agora

**A atualização que estava rodando: responda `N`** e deixe terminar. Ela é a
0.99.12 (que tem o botão Espelhar, o túnel do microfone e o diagnóstico honesto).

Depois que ela terminar, rode `atualizar.bat` **de novo**. Aí:
- o delta vai funcionar (o manifesto está em dia);
- os scripts novos entram;
- e a pergunta não aparece mais.

**Números:** 4643 passed, 6 falhas de ambiente. Manifesto 737 @ 0.99.13.
