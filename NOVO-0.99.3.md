# JARVIS 0.99.3 — o erro vinha *depois* de aplicar

## A parte boa: o delta funcionou

O que você colou tem duas linhas, e a primeira é a notícia que eu queria:

```
Versão nova: 0.99.2 (a sua é 0.99.1). 15 arquivo(s), 673 KB — em vez do zip inteiro.
```

**15 arquivos.** Não 726. O delta da 0.99.1 funcionou do jeito certo.
"Baixei 15 arquivo(s), 673 KB, para o palco" também está certo.

## O defeito: `NameError: name 'reiniciar' is not defined`

O erro era meu, e do pior tipo: só aparecia no caminho que **você** usa.

No arquivo `server/atualizacao.py`, o bloco que roda o programa estava na
**linha 999**, e a função de reiniciar na **linha 1048**. Quando o Windows roda
`python -m server.atualizacao --aplicar --sim --reiniciar`, o Python executa o
programa **antes** de chegar na linha 1048 — então, na hora de reiniciar, a
função ainda não existia. Rodando por importação (que é o que todos os meus
testes faziam), o arquivo carrega inteiro e funciona. Por isso nunca falhou
aqui.

Corrigido: o bloco de entrada agora é a última coisa do arquivo.

## E o mais chato

O erro vinha **depois** de os 15 arquivos serem copiados. Ou seja: o código novo
**já estava no seu disco** — e o `.bat`, vendo o erro, achou que o delta tinha
falhado e começou a baixar o zip inteiro de 4,8 MB por cima de arquivos que já
estavam certos.

O teste novo roda o módulo **em outro processo**, exatamente como o `.bat` faz —
era essa diferença que os testes antigos não pegavam.

## O que fazer

Nada de manual: esta atualização chega pelo caminho normal. O zip em curso
termina na 0.99.2, e a 0.99.3 vem em seguida com 15 arquivos, não com o pacote
inteiro.

Depois dela, a missão principal continua no ponto em que estava:
1. **Preparar celular** (se ele já disser "já estavam instaladas", é sinal de
   que está tudo lá)
2. **Listar os aparelhos da rede** e você escolhe o A34
3. Chamar o JARVIS pelo navegador do celular
