# JARVIS 0.99.6 — a lista de aparelhos, igual à do Bluetooth

## Por que o QR não saía

A mensagem vermelha na tua tela era a resposta:

> Confirme a gravação antes de executar esta skill.

A skill do celular tem 11 ações e estava marcada **inteira** como "pede
confirmação". Mas gerar o QR não grava nada — é só desenhar um código. O botão
exigia que você confirmasse uma gravação que não existia, e o QR nunca aparecia.

Agora só pede confirmação quem de fato mexe no aparelho:

| Não pede (só lê ou desenha) | Pede confirmação (muda o aparelho) |
|---|---|
| `qrcode`, `listar`, `explicar`, `estado` | `ligar`, `conectar`, `parear`, `desconectar` |

**Testado no servidor:** o QR agora sai — um PNG de 921 bytes, QR de verdade.

## A interface estilo Bluetooth

Era o que faltava. Agora a aba **Máquina → Celular** é como o Bluetooth do
Windows:

1. Abre a aba e ela já procura sozinha
2. O aparelho aparece com nome e endereço
3. **Conectar** — sem digitar IP, sem código

O aparelho que já está conectado ganha um selo verde em vez do botão.

O QR **continua**, mas recolhido, embaixo, com o título *"O celular não aparece
na lista — parear por QR"*. É exatamente para isso que ele serve: quando o
celular não se anuncia na rede.

## Um terceiro defeito, achado no caminho

Você perguntou se dava para gerar pelo chat. **Dava, mas estava errado:** ao
dizer "gera o QR de pareamento", o JARVIS entendia `parear` — que é **parear de
verdade**, e exige código e serviço. Ele tentava parear em vez de desenhar o
código.

Corrigido: a palavra "QR" agora decide a ação. E "pareou" continua sendo
"pareou", "listar aparelhos" continua listando.

**Depois de atualizar, teste pelo chat:** *gera o QR de pareamento*

## O que fazer

1. Deixe o JARVIS se atualizar (ou `atualizar.bat`)
2. Aba **Máquina → Celular**
3. Com a Depuração sem fio ligada no celular, ele deve aparecer na lista
4. Se não aparecer, abra o QR e escaneie

4590 testes passando.
