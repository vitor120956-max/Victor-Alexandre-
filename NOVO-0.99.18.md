# 0.99.18 — a janela preta e os três outros problemas da sua imagem

Sua captura de tela entregou tudo. Vamos por partes.

## 1. A janela preta: era o **codec**, não a rede

O comando que apareceu na sua tela:

```
scrcpy.exe -s adb-RXCW400ZV3F-NuFml5._adb-tls-connect._tcp --stay-awake
```

Duas coisas erradas aí, e a segunda explica a tela preta.

**O serial.** O Android 11+ anuncia o aparelho por um nome comprido (`_adb-tls-connect._tcp`).
Em 0.99.14 eu ensinei o JARVIS a reconhecer rede — mas **só** no formato `IP:porta`. Esse nome
passou batido, e por isso o aparelho foi tratado como se estivesse **no cabo**: levou
`--stay-awake` (que em Wi-Fi não faz nada) e foi escolhido como alvo mesmo existindo
`192.168.15.22:33881` do mesmo aparelho.

**A tela preta.** Isso é o **encoder h264 da Samsung**. É um bug conhecido do scrcpy (issue
#6469), com Samsung em Android 15/16: a janela abre e não desenha nada. A resposta do próprio
criador do scrcpy é sempre a mesma: **trocar o codec**.

**Botão novo: "Espelhar (h265)".** Clique nele em vez do Espelhar normal.

## 2. O som: preciso ser honesto

O scrcpy **não avisa que está mudo** — ele simplesmente não manda áudio. Isso depende de duas
permissões no aparelho (captura de áudio liberada e shell autorizado) que o Android **não**
deixa o JARVIS ligar por conta própria sem root.

Então: eu não vou te prometer som. Se a imagem vier e o som não, o caminho é conferir essas
permissões nas Opções do desenvolvedor — e eu te disse isso na resposta do espelhamento em vez
de deixar você achando que estava quebrado.

## 3. "Não apareceu a parte de diagnóstico" — você estava certo

**Eu errei.** Criei o diagnóstico como *skill* (conversa) e não como botão. Você procurou na
tela, como qualquer pessoa faria, e não existia.

Agora existe: **Máquina → Celular → "Diagnóstico"**.

## 4. "Rodar diagnostico" e o JARVIS recusando

Quando você digita *"rodar diagnostico"*, o JARVIS mandava para o **agente de programação**,
que respondeu:

> *"não tenho procedimento para esse pedido"*

O motivo: existe um procedimento que aceita a palavra "diagnostic", mas ele exige um **erro
colado junto**. E "diagnóstico", sozinho em português, quer dizer o diagnóstico do **celular**.

Corrigido: agora esse pedido vai direto para o diagnóstico do celular.

---

## O que fazer agora

1. `atualizar.bat` — atualiza para 0.99.18
2. **Máquina → Celular → "Espelhar (h265)"** ← a imagem deve aparecer
3. Se aparecer, me diga se saiu **som**
4. **Máquina → Celular → "Diagnóstico"** ← agora está na tela

## Uma coisa que eu quero dizer

Você pediu diagnóstico **antes** de atualizar. Se eu tivesse feito esse teste de verdade na
0.99.15 — em vez de validar só com simulação — teria visto o mês errado do serial e a tela
preta. Aprendi: **simulação não substitui o aparelho na frente do programa.**

**Números:** 4667 passed, 6 falhas de ambiente. Manifesto 742 @ 0.99.18.
