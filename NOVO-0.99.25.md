# 0.99.25 — a versão sumia do nome, e eu abria a janela preta mesmo assim

Seus três prints mostraram uma coisa que eu não esperava: **o JARVIS abriu o espelhamento**.
O texto na tela diz *"Abri o espelhamento"*. Ele não devia ter aberto — a versão anterior
tinha ensinado ele a recusar quando sabe que vem preto.

Então eu fui atrás de **por que ele não sabia**.

## O ciclo, e ele é meu

1. Ontem eu fiz o JARVIS trocar a pasta velha pela nova. **Certo.**
2. Mas eu também **renomeava** `scrcpy-win64-v5.0.1` para `scrcpy` — "para ficar mais fácil".
3. A versão existia **só no nome da pasta**. Renomeada, sumiu.
4. Sobrou um jeito de descobrir: perguntar ao programa (`--version`).
5. Quando ele não responde — antivírus, arquivo em uso, saída diferente — eu não sabia a versão.
6. E aí eu fazia a conta errada: **"não sei a versão" virava "a versão está boa"**.
7. Janela preta. Com o texto dizendo que tinha dado certo.

**Eu criei o problema na correção anterior.** Não foi o scrcpy, não foi o seu PC: foi eu
apagando a única informação que funcionava sem depender de nada.

## O que mudou

| Antes | Agora |
|---|---|
| renomeava a pasta e perdia a versão | pasta com versão **fica como está** |
| "não sei a versão" = "pode abrir" | **"não sei" também recusa**, com texto próprio |
| "atualizei" sem medir | só diz "atualizei" se **mediu** o que ficou |
| a versão não aparecia em lugar nenhum | **aparece na página Máquina** |

Agora, na página Máquina, fica escrito:

> **scrcpy 3.3.1** — antigo para o Android 16, a janela abre preta. **[atualizar o scrcpy]**

E depois de atualizar: **scrcpy 5.0.1 — versão que suporta o Android 16.**

## O que fazer, na ordem

1. Entre em **Máquina**. O número da versão deve aparecer perto da lista de aparelhos.
2. Se estiver **3.3.1**, clique em **atualizar o scrcpy** (ou "preparar o celular").
3. Espere terminar, e **confira o número mudou** — é a prova, não a minha palavra.
4. Só então clique em **Espelhar**.

## Se o número não aparecer

Aí é informação nova e importante: significa que a leitura do disco está falhando. Me diga
**o que está escrito na página Máquina** e eu vou por esse caminho em vez de continuar
mexendo no scrcpy.

## Uma coisa que eu devo dizer

Há três versões seguidas eu corrijo o mesmo assunto — e cada correção trouxe um defeito novo.
Isso não é azar: é eu consertando o sintoma que você relatou sem testar **o que acontece
depois**. O teste que faltava não era do scrcpy, era este: *"depois de atualizar, eu ainda sei
qual versão está instalada?"* Agora esse teste existe e está travado.
