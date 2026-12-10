# 0.99.22 — o botão do espelhamento agora é um só, e é o certo

Você disse: **vamos por partes, primeiro o espelhar.** Certo.

Mas antes de você clicar, achei uma armadilha que eu mesmo criei:

## O problema

Eu tinha deixado **dois botões**:

- **Espelhar** ← usa h264 = **tela preta no seu Samsung**
- Espelhar (h265) ← o que funciona

Ou seja: você clicaria no botão que parece o normal, veria a janela preta de novo e concluiria
que nada foi consertado. **Botão cujo resultado depende de você lembrar de escolher o outro
botão é armadilha.**

## O que mudou

- **h265 virou o padrão** no servidor
- **Sobrou um botão só:** "Espelhar" — e ele já faz o certo
- O botão "Som no PC" continua, para quando você quiser o áudio no computador

## O que esperar ao clicar

| O que | Como deve ficar |
|---|---|
| **Imagem** | aparece a tela do celular na janela |
| **Som** | continua saindo do **celular** (ou do fone Bluetooth, se estiver com um) |
| **Sua tela** | **não apaga** — isso foi a 0.99.15 |
| **Janela** | **não fecha** quando você desbloqueia o celular |

## Se não funcionar, me diga exatamente isto

1. A janela abriu **preta** ou apareceu a tela do celular?
2. Saiu **som do celular**?
3. Apareceu alguma mensagem na tela do JARVIS?

Com essas três respostas eu sei qual das cinco correções (0.99.15 a 0.99.22) ainda não pegou.

---

**Faça:** `atualizar.bat` → **Máquina → Celular → Espelhar**

Uma coisa só, e me conta o que aconteceu. Sem pressa com os gestos — eles ficam esperando.

**Números:** 4689 passed, 6 falhas de ambiente. Manifesto 752 @ 0.99.22.
