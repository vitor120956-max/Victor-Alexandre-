# 0.99.23 — a tela preta não era o codec: era a **versão** do scrcpy

Você disse: *"o som continuou saindo no cll mas a tela ainda segue preta"*.

**Boa notícia pela metade:** o som está resolvido — isso era a 0.99.20, e ela funcionou.
**A imagem tem outra causa**, e ela não estava no código do JARVIS.

## O que eu descobri

| O que eu achei | O que isso significa |
|---|---|
| Seu celular está no **Android 16** | o Android mudou uma peça interna (o `DisplayManager`) |
| Seu PC tem **scrcpy 3.3.1** | essa versão foi feita **antes** dessa mudança |
| Resultado | a janela abre **preta**, **sem nenhuma mensagem de erro** |

O mínimo que funciona no Android 16 é a **3.3.4**. A versão atual é a **5.0.1**.

**Não foi nada que você fez.** E não é o codec: o h265 já estava certo desde a 0.99.22.

## Por que pedir "preparar celular" não resolveu

Aqui é onde eu errei — e eram **três portas fechadas** no caminho:

1. **O JARVIS só conferia se o arquivo existia.** Com a 3.3.1 no disco, ele respondia
   *"as duas ferramentas já estavam instaladas, não baixei nada"*. Você pedia, recebia
   "pronto" e a tela continuava preta — **sem nada para clicar**.
2. **Ele escolhia a pasta pelo alfabeto.** Depois de atualizar ficam duas pastas
   (`v3.3.1` e `v5.0.1`) — e o `3` vem antes do `5`. Você teria atualizado, lido
   "atualizado" na tela e continuado na **versão velha**.
3. **A versão saía "desconhecida".** O caminho é do Windows e a leitura não entendia isso.

## O que fazer — dois cliques

1. **Espelhar** → o JARVIS vai **recusar abrir** e dizer na tela que a ferramenta está velha.
   *(Antes ele abria a janela preta de novo. Não vou mais te fazer olhar para uma tela preta
   que eu já sei que vem preta.)*
2. Clique em **preparar o celular** → ele baixa **só o scrcpy** (o `adb` fica como está — são
   90 MB a menos no pendrive), apaga a pasta velha e mostra a versão que ficou.

Depois disso: **Espelhar** de novo. A imagem deve aparecer, e o som continua no celular.

## O que esperar

| O que | Como deve ficar |
|---|---|
| **Imagem** | a tela do celular na janela |
| **Som** | continua no **celular** (ou no Bluetooth, se estiver com fone) |
| **Na tela** | a versão do scrcpy aparece junto do aviso, não só no log |

## Se ainda vier preto

Aí eu preciso da informação exata, e ela está fácil: **a versão que aparece na tela**.
Com ela eu sei se o download pegou ou se o problema é outro. Sem ela, eu chuto — e chutar
já custou duas idas e voltas.

## Detalhe honesto

A recusa em abrir a janela só acontece quando eu tenho **certeza**: a versão foi lida no
disco **e** o Android respondeu. Se qualquer uma das duas não puder ser medida, o
espelhamento abre normalmente e o aviso fica só como texto. **Medir mal não pode te impedir
de usar** — seria trocar um problema por outro.
