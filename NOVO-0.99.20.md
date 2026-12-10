# 0.99.20 — o som pode ficar no celular. E era isso que faltava.

Sua pergunta resolveu o mistério do silêncio:

> *"pode deixar o PC transmitir a imagem mas o som continua saindo do celular ou no bluetooth?"*

**Pode. E o padrão do scrcpy fazia o contrário do que você queria.**

## Por que você ficava sem som dos dois lados

A documentação do scrcpy, sobre o modo padrão de áudio:

> *"forwards the whole audio output, **and disables playback on the device**"*

Traduzindo: para capturar o áudio, o scrcpy **cala o celular**. Ele transfere o som — e o
aparelho fica mudo.

Então quando você espelhava:

- o **celular** parava de tocar (porque o áudio foi capturado)
- o **PC** podia não reproduzir (encoder, permissão, cota de decodificação)

Resultado: **silêncio nos dois**. Exatamente o que você viu.

## A correção: `--no-audio`

Isso quer dizer "não capture áudio" — igual `--no-video` quer dizer "não capture vídeo".

- **imagem no PC** ✅
- **som no celular** ✅
- **Bluetooth continua roteando** ✅ — o fone que estiver pareado segue recebendo

**Agora é o padrão.** Você espelha e o aparelho continua tocando como sempre.

## Se quiser o som no PC

Botão **"Som no PC"** — ele manda o áudio para o computador, e avisa: *o aparelho vai ficar mudo
enquanto espelha.* É assim que o scrcpy funciona, não é defeito.

## Por que não faço os dois ao mesmo tempo

Existe (`--audio-dup`), mas: **só Android 13+**, e os apps podem **recusar** a captura — fica
imprevisível. Para o seu caso — ver a tela e ouvir pelo celular ou Bluetooth — `--no-audio` é o
mecanismo certo, direto e funciona em qualquer versão.

---

## Faça

1. `atualizar.bat`
2. **Máquina → Celular → "Espelhar (h265)"**

A imagem deve aparecer **e o som continuar no seu celular**. Se tiver fone Bluetooth conectado,
ele continua tocando.

Se a imagem não vier, clique em "Som no PC" uma vez — aí eu sei separar qual dos dois falhou.

**Números:** 4674 passed, 6 falhas de ambiente. Manifesto 744 @ 0.99.20.
