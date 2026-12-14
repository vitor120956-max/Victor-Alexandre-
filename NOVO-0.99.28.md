# 0.99.28 — o código nunca saiu da minha máquina

Você escreveu quatro palavras: **"nao deu de novo"**, com quatro prints.

Eu olhei os prints como sempre: o toast, a janela preta, a página. E deixei
passar o que estava na frente do rosto — **o topo da tela não tinha versão
nenhuma**. A 0.99.27 tinha acabado de colocar o número lá. Se o código novo
estivesse rodando, ele estaria ali.

**Não estava. E eu sei por quê.**

## O erro

O JARVIS usa a tela **embutida** (`web-dist/`), que vai no git, para funcionar
sem Node. Durante quatro versões eu rodei:

```
npm run build
```

Esse comando escreve em `dist/` — uma pasta que **não vai para o git**. A tela
que viaja para você é `web-dist/`, e eu **nunca a reconstruí depois da 0.99.22**.

Ou seja: eu corrigi o backend, o carimbo de versão dizia 0.99.27, os testes
passavam — e o JavaScript que chegava na sua máquina era **da 0.99.22**. A
janela preta, o toast com `h265` e a falta da linha da versão eram todos
explicados por isso.

O teste que devia pegar isso comparava **número com número**. E o número eu
atualizava à mão. Ele dizia "está tudo bem" com quatro versões de correções
faltando.

## O que eu mudei

**A tela nova está compilada e commitada.** Rodei `npm run build:embutido`, que é
o comando que copia para `web-dist/`, e conferi o arquivo que o navegador baixa.

E, para não depender da minha memória, três travas:

1. **um teste que lê o bundle** e falha se faltar algum texto das versões novas;
2. **um teste que compara o hash** de `web-dist/assets` com o do build;
3. **a API agora compara conteúdo, não número** — e o topo mostra
   `v0.99.28 · TELA VELHA`, em âmbar, quando não bate.

O `conferir-versao.bat` também passou a explicar esse caso específico.

## O que fazer

1. Rode **`atualizar.bat`** (agora há arquivos de tela mudados — o download vai ser maior).
2. **Recarregue a página** (Ctrl+F5).
3. Olhe o canto superior direito: tem de aparecer **`v0.99.28`**.
   - Se aparecer `· TELA VELHA` em âmbar, a atualização não chegou — me diga.
   - Se **não aparecer número nenhum**, você está vendo a tela da 0.99.22, e a
     atualização não foi aplicada nesta pasta.
4. Só então abra **Máquina**.

## O que eu preciso te dizer

Cinco versões seguidas, cinco erros meus. Os quatro primeiros eram defeitos no
que eu escrevia. **Este é diferente: o código estava certo e não chegava até
você.**

E foi pior do que os outros, porque eu tinha um teste que devia pegar isso — e
confiei nele quando ele me dizia o que eu queria ouvir.

A lição que eu levo não é "rodar o comando certo". É que **teste verde não é
prova de que você recebeu**. A prova é o arquivo que viaja.

Por isso, daqui para frente, a primeira coisa que eu confiro é o que foi
commitado — não o que eu rodei.

---

**0.99.28** · 4712 testes passando · 273 no front · interface nova commitada
