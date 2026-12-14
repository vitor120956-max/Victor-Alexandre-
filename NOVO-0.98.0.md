# 0.98.0 — a lista para escolher o celular

## O que você viu

Pediu conectar: **`ok: não`**. E a lista de parâmetros que apareceu
(`sem_cabo`, `como`, `serial`, `nome`) **não é a da skill** — esses são campos de
retorno. A real tem `acao`, `ip`, `porta`, `endereco`, `codigo`, `confirmado` —
e agora `escolha`.

## Por que deu `ok: não`

Não foi permissão, senha nem o aparelho. O `descobrir` chama o `adb` e o erro
dele era **engolido**: "o `adb` não está instalado" virava lista vazia, e a
mensagem que sobrava culpava o pareamento, o firewall ou o roteador.

Três caminhos — e o problema era o quarto.

Agora a resposta diz o que falta e manda para **`celular.preparar`** (baixa o
platform-tools do Google, confere o SHA-256).

## A descoberta que importa para o seu caso

A varredura antiga procurava a porta **5555**. Isso vale para `adb tcpip 5555`.

Na **Depuração por Wi-Fi** — a que o seu celular usa — o Android **sorteia a
porta** (`192.168.15.22:45513`, e outra a cada pareamento) e a anuncia por
mDNS. É por isso que o celular estava na rede e **não aparecia na lista**.

Quem acha é `adb mdns services`.

## O que fazer agora

Peça:

> **lista os aparelhos da rede**

Você recebe duas listas:

- **prontos** — o adb já fala com eles. Escolher é usar na hora.
- **só anunciados** — apareceram, mas ainda não conectados (`pronto: false`).
- **vizinhos do roteador** — TV, impressora, este PC, para você reconhecer o
  celular pelo nome/MAC.

Cada linha traz o **serial** — e é ele que você diz de volta:

> **conecta no 192.168.15.22:45513**

Nada de digitar IP.

## Bug antigo que apareceu no caminho

O `reconectar` lia `estado()["aparelhos"]` — chave que **não existe** (a real é
`conectados`). Ele nunca funcionou: com o celular já conectado, não dizia "já
está"; abria outra sessão. Corrigido, com teste.

## A volta do espelhamento (celular ver o PC)

`scrcpy` mostra o Android no PC. O contrário não existe: agora o JARVIS
**captura a tela do PC** e serve a foto ao navegador do celular.

É **foto sob demanda**, não vídeo — não vou prometer tempo real.

A rota exige o token do host: o celular não vem de `127.0.0.1`, então o modo
dono não vale ali — e a tela do PC mostra senha, extrato e conversa.
**Sem token: 401.**

## Para esta versão valer no seu PC

1. Feche o JARVIS e abra de novo (duplo clique no `.bat`).
2. Peça **lista os aparelhos da rede**.
3. Se aparecer `falta: o adb`, peça **preparar celular** e depois liste de novo.

Suíte: **4514 passed** (6 falhas de ambiente, as mesmas no commit base).
