# 0.98.1 — a lista que não apareceu e o pareamento que não abriu

Você pediu **lista os aparelhos da rede**. Respondeu `ok: sim` e **nenhum
aparelho**. Foi erro meu, três vezes.

## 1. A lista existia e não foi mostrada

Ela vinha numa lista separada, e a conversa passa pela **IA externa** — que
repassa texto e descarta listas. Você leu *"Achei aparelho(s) na rede"* e não
viu nenhum. Um resumo que anuncia sem mostrar é pior que não listar: não há o
que escolher.

**Agora a lista vem escrita no texto**, um aparelho por linha.

## 2. Por que o celular não mostrou pareamento

Aqui está a causa real, e ela é técnica. O Android publica **duas portas
diferentes**:

- uma para **conectar** (`_adb-tls-connect`)
- outra para **parear** (`_adb-tls-pairing`) — e essa só abre enquanto o
  diálogo do código está na tela

O código jogava fora essa diferença e tratava as duas como iguais. Seu código
`519751` foi gasto na porta errada: o `adb` falhou e **o celular não tinha por
que mostrar diálogo**.

**Agora:** a lista marca `PAREAMENTO` na porta certa, e o `parear` se recusa a
gastar o código numa porta que não pareia — ele te diz qual usar.

## 3. O endereço foi inventado

Este é o ponto mais importante: `192,168,15,22:33871` **não veio da lista** — a
IA externa inventou a partir da minha mensagem de exemplo. Um pareamento em
endereço inventado nunca abre diálogo.

**Agora**, endereço que nenhum aparelho anuncia é recusado **antes** de gastar
o código.

E as vírgulas (`192,168,15,22` é como o teclado do celular digita) passaram a ser
aceitas em vez de recusadas.

## O que fazer, nesta ordem

1. Feche o JARVIS e abra pelo `.bat` (sem isso, nada disso vale).
2. Peça **lista os aparelhos da rede** — agora a lista aparece escrita.
3. Se disser `falta: o adb`, peça **preparar celular**.
4. Com a lista na mão, me manda a linha que começa com `•` (o endereço).
   **Não mande código de pareamento antes de eu te dar o endereço certo** —
   o código expira em minutos e cada tentativa na porta errada gasta um.

Um detalhe do que já medimos: seu celular (`192.168.15.22`) **respondeu no
roteador**. O Wi-Fi está certo. O que falta é a Depuração sem fio anunciar na
rede — ligue e desligue ela no aparelho, com a tela acesa, e liste de novo.

Suíte: **4522 passed** (6 falhas de ambiente, as mesmas no commit base).
