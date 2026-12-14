# 0.99.16 — "a ligação funciona, o app não grava"

Você está certo duas vezes: **o JARVIS não tem culpa**, e a sua observação é que destrava o
diagnóstico. Fui verificar o código antes de responder:

```
getUserMedia → 0 ocorrências
MediaRecorder → 0 ocorrências
captura de áudio → 0 ocorrências
```

O programa fala no PC (lê as respostas). **Não toca no microfone do seu celular.**

## A ligação funcionando é a pista, não o mistério

O Android tem **dois caminhos de áudio** diferentes:

| | Perfil | Pode ser desviado para |
|---|---|---|
| **Chamada** | `MODE_IN_COMMUNICATION` | microfone principal, com cancelamento de eco |
| **Gravação de app** | `MODE_NORMAL` / `SOURCE_MIC` | **qualquer entrada** — inclusive uma que não existe |

É exatamente por isso que seu microfone pode estar perfeito na chamada e mudo no WhatsApp:
o caminho da gravação aceita ser desviado para um **fone fantasma**. Um fiapo na porta
USB-C, um headset que o sistema acha que está plugado, um Bluetooth antigo — e o app grava
silêncio de um microfone que não existe. A chamada não passa por esse desvio; por isso ela
funciona e te faz pensar que o defeito é dos apps.

## O que entrou: `Microfone e áudio do celular`

Botão novo em **Máquina → Celular**. Ele roda `adb shell dumpsys audio` — **só leitura, não
muda nada no aparelho** — e responde duas perguntas concretas:

1. **O áudio está preso em modo de chamada?** Assistente de voz (Bixby, Google, app de
   gravação esquecido) segurando o microfone deixa o aparelho em `IN_COMMUNICATION`. Isso
   derruba a gravação dos outros apps.
2. **O sistema acha que há fone?** Se aparecer `headset`/`usb`/`bluetooth` sem nada plugado,
   é o fone fantasma.

E — o mais importante — **se estiver tudo limpo, ele diz que está limpo**. Não vou inventar
culpado no seu aparelho limpo e te fazer trocar app por app à toa.

Você também pode pedir por voz: *"JARVIS, vê o microfone do celular"*.

## Sobre "fazer o JARVIS usar o sistema da chamada"

Sua ideia está tecnicamente correta: no Chrome do Android, pedir o microfone com
cancelamento de eco (`echoCancellation: true`) abre o áudio pelo **mesmo caminho da chamada** —
`VOICE_COMMUNICATION`. É real.

**Mas não dá para fazer isso no JARVIS hoje**, e o motivo é técnico:

- O JARVIS usa o `webkitSpeechRecognition` do navegador. Ele **não aceita** parâmetros de
  áudio — entrega o stream direto ao sistema de reconhecimento.
- O Android **não expõe** a escolha do perfil de captura para a página. Não existe botão.

O caminho alternativo existe (gravar com `getUserMedia` + transcrever no servidor), mas tem
três custos que eu não vou esconder: não há engine de transcrição nas dependências, cada
envio subiria seu áudio pela rede, e em `http://192.168.x.x` o navegador **nem oferece** o
microfone. Não vale trocar um recurso que funciona por isso.

**O que conserta de verdade é a entrada de áudio estar certa** — e é justamente o que o
diagnóstico mede.

## Sobre "arrumar e consertar o que der"

O JARVIS mede, isola e diz o próximo passo. Ele **não conserta hardware** — e no seu caso
temos três sintomas no mesmo aparelho (toque fantasma, travamento de tela, microfone), todos
**anteriores** ao JARVIS. Isso deixa de ser coincidência e passa a ser um aparelho.

O que eu consigo fazer: dizer se o problema está **no sistema** (fone fantasma, modo de
chamada) ou **nos apps** (permissão) — e, se os dois estiverem limpos e o Gravador de Voz
também falhar, dizer com clareza que é o aparelho, não você, não os apps, não o JARVIS.

---

## Faça agora

1. `atualizar.bat`
2. **Máquina → Celular → "Áudio do celular"**
3. Me manda o que ele respondeu

Se aparecer **fone fantasma**, o passo é limpar a porta USB-C com luz e um palito sem ponta.
Se aparecer **modo de chamada**, fechar o assistente de voz e reiniciar resolve.
Se disser **"está normal"**, aí vamos para o Gravador de Voz — e eu já te digo que o
suspeito passa a ser o aparelho.

**Números:** 4656 passed, 6 falhas de ambiente. Manifesto 740 @ 0.99.16.
