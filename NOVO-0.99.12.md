# Como espelhar e como testar o microfone

Antes do passo a passo, uma confissão: **não dava para espelhar pela tela.** A aba
Máquina dizia *"Conectado — pode espelhar a tela"* e não tinha botão nenhum. Para
espelhar era preciso saber que existia uma skill chamada `celular.espelhar` e
digitá-la no chat. Você não tem obrigação de saber isso, e a tela não sugeria.

Corrigido: cada aparelho conectado agora tem o botão **Espelhar**.

---

## Espelhamento — na ordem

**1. Uma vez só: ligue a camada do celular**

Dê duplo clique em **`ligar-celular.bat`** (na pasta `D:\JARVIS`).

Isso garante `JARVIS_HOST_CELULAR=1` no `.env`. Sem isso, o espelhamento recusa com
*"Operar o celular está desligado"*. Esse `.bat` resolve um problema real: o Bloco
de Notas salva `.env` como `.env.txt` e aí o JARVIS lê um arquivo que não existe.

**2. Suba o JARVIS**

Duplo clique em **`iniciar-jarvis.bat`** (se já estava rodando, feche e abra).

**3. No JARVIS: Máquina → painel Celular**

- **Procurar aparelhos** → seu A34 aparece
- **Conectar** → o selo fica "conectado"

**4. Clique em ESPELHAR**

Aparece ao lado do selo. A janela do celular abre no PC.

Se o `scrcpy` não estiver instalado, a tela **oferece baixar** ali mesmo (botão
"preparar o celular") — em vez de te mandar rodar um comando interno.

> **Sobre o toque fantasma:** com a janela do espelhamento aberta você pode mexer
> no celular pelo **mouse e teclado do PC**, sem encostar na tela. É a saída
> prática enquanto o painel estiver com defeito. Também existe o `celular.otg`
> (`scrcpy --otg`), que envia teclas sem nem espelhar a imagem.

---

## Microfone — o teste

**1. Conectado** (passos acima).

**2. Clique em "Abrir no celular (com voz)"**

Fica ao lado de "Procurar aparelhos". Ele liga o túnel e mostra um endereço:
**`http://localhost:8000`**.

**3. No celular, abra esse endereço no Chrome**

Digite exatamente isso — `localhost:8000`. Não é o IP do PC.

**4. Toque no microfone do chat e fale**

O Chrome vai pedir permissão do microfone → **aceite**.

**5. Confira que funcionou**

Sua fala aparece no campo de texto e é enviada. Se não aparecer nada, veja
abaixo.

### Se não funcionar

| O que aparece | O que significa |
|---|---|
| "Microfone indisponível neste endereço" | Você abriu pelo IP (`192.168...`), não pelo `localhost`. Use o túnel. |
| Nada acontece ao tocar no microfone | Mesmo caso: contexto inseguro. O botão agora avisa antes de tentar. |
| "Não consegui ouvir" | O microfone funciona — só não captou. Fale mais perto. |
| "Permita o uso do microfone" | Aí sim é permissão: bloqueou no Chrome. Libere nas configurações do site. |

**Por que só funciona em `localhost`:** em `http://192.168.x.x` o Chrome entrega
`navigator.mediaDevices` como `undefined`. Não é permissão negada — ele nem
oferece. `localhost` é tratado como conexão segura pela especificação, então o
microfone existe. O túnel faz o `localhost` **do celular** apontar para o PC, e
o tráfego vai pelo `adb` — nada aberto no roteador.

### Detalhe importante

O túnel morre quando a conexão cai (e ela cai quando você apaga a tela, para
parar o fantasma). **A reconexão automática refaz o túnel também.** Se ainda
assim o `localhost` não abrir, clique em "Abrir no celular (com voz)" de novo.

---

## O que mais mudou

O botão de voz antes dizia *"Permita o uso do microfone"* quando o problema era
endereço inseguro. Isso te mandava procurar uma permissão **que não existe** — e
parece que você errou, quando o erro é do programa. Agora ele sabe a diferença e
te manda para o lugar certo.

**Números:** 4639 passed, 6 falhas de ambiente. Manifesto 736 @ 0.99.12.

Testa e me conta: a janela do espelhamento abriu? O microfone pegou sua voz?
