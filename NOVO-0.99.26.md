# 0.99.26 — eu derrubei a página com a minha própria correção

Você viu, em vermelho: **"A skill excedeu o tempo limite de execução."**

Não foi o celular. Fui eu.

## O que eu fiz de errado

Para mostrar a versão do scrcpy na tela, eu coloquei a leitura **dentro de uma função chamada 18 vezes**
por consulta de estado. E, quando a pasta não tem versão no nome, ler a versão significa **executar**
o `scrcpy --version`.

No Windows, cada execução é um processo — e o antivírus escaneia o arquivo.

Pior: o `celular.status` foi pendurado num trecho que roda **a cada 2 segundos** enquanto o
celular está conectado.

**Uma leitura que executa programa, multiplicada por 18, dentro de um laço de 2 segundos.**
A página não tinha como aguentar.

## A regra que faltava

> **Leitura de estado não executa nada.**

Agora:

- a versão sai do **nome da pasta**, quando existe;
- quando não existe, usa um **cache** (por arquivo e data) preenchido **uma única vez**;
- quem mede de propósito é o `celular.status` — **uma vez**, ao abrir a aba;
- o laço de 2 s só pergunta "o celular caiu?", nada mais.

Resultado medido: **1 execução, 18 leituras, versão na tela** — antes eram 18 execuções.

## O que você vai ver

Ao abrir **Máquina**, perto da lista de aparelhos:

> **scrcpy 3.3.1** — antigo para o Android 16, a janela abre preta. **[atualizar o scrcpy]**

E, depois de atualizar:

> **scrcpy 5.0.1** — versão que suporta o Android 16.

**Sem** o erro de tempo limite.

## Uma coisa que eu preciso dizer com clareza

Três versões seguidas, três defeitos meus, todos da mesma forma: eu consertei o sintoma que você
mostrou e **não perguntei quantas vezes aquilo roda**. O primeiro foi uma pasta renomeada, o segundo
uma medida apagada, o terceiro um processo dentro de um laço.

O teste que trava isso agora é o mais importante do dia:

> chamar `ferramentas()` 18 vezes com um "espião" que **explode se algo for executado**.

Se alguém puser execução ali de novo, a suíte acusa na hora.

## O que fazer

1. Abra **Máquina** — não deve mais aparecer o erro vermelho.
2. Veja o número do scrcpy perto dos aparelhos.
3. Se for **3.3.1**, clique em **atualizar o scrcpy**.
4. Espere, e **confira o número mudou**.
5. Então clique em **Espelhar**.

Se a página ainda demorar ou der erro, me diga **qual mensagem apareceu** — agora eu tenho onde
procurar sem chutar.
