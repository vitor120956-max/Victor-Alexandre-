# 0.103.1 — Tailscale sem mistério e o áudio do celular medido

Suas frases:

> **na mesma conta. O JARVIS não instala porque precisa da sua conta e de
> permissão de administrador. tailscale para q serve e como faz para aceitar e
> ter permissao permanente**

> **sim mas vi q iisso tem plano gratuito ou seja limitado uma hr vai acabar**

> **Acho q o áudio no celular ainda nao está funcionando**

## 1. O plano gratuito não acaba em 1 hora

**Não existe limite de 1 hora.** Li a página de preços da Tailscale
(`tailscale.com/pricing`) em 08/12/2026 e ela diz:

| O que | Quanto |
|---|---|
| Plano pessoal | **US$ 0 — "Free forever"** |
| PC e celular | aparelhos de usuário: **ilimitados e gratuitos** |
| Os "1.000 minutos por mês" | só para **recursos efêmeros** — robôs de CI/CD e pods de Kubernetes, coisas de vida curta |
| Usuários | até 6 |
| Entrar com Gmail ou outra conta pessoal | plano gratuito |
| Entrar com e-mail de domínio próprio | tratado como empresa: começa um teste de 14 dias |

Os minutos são para máquinas que sobem e somem sozinhas. O seu PC e o seu
celular ficam o tempo que você quiser, e a Tailscale escreve "Free forever" no
plano pessoal.

**Se eles mudarem a página depois**, esse texto fica desatualizado — a fonte é
ela, não eu.

## 2. Para que serve

Fora do mesmo Wi-Fi, o PC e o celular não se enxergam. O Tailscale é um túnel:
instalado nos dois e na mesma conta, ele dá um IP fixo para cada um, e o JARVIS
usa esse IP para falar com o celular mesmo no 4G.

## 3. Como aceitar

**No PC**

1. Baixe em `tailscale.com/download/windows` e abra.
2. O Windows pergunta se pode fazer alterações: clique em **Sim**. É a
   permissão de administrador, e ele só pede nessa hora.
3. Botão direito no ícone do Tailscale perto do relógio (às vezes ele fica
   atrás da setinha **^**) → **Log in** → entre com sua conta Google.

**No celular (Galaxy A34)**

1. Play Store → procure **Tailscale** → instale e abra → **Get Started**.
2. O Android pergunta se o Tailscale pode configurar uma VPN: toque em
   **OK/Permitir**. Ele só pergunta uma vez.
3. Toque em **Sign in with Google** — a **mesma conta** do PC.

O JARVIS não instala nada disso: quem clica **Sim** e quem entra na conta é
você.

## 4. Como ficar permanente

**No PC**

- Botão direito no ícone do Tailscale → **Preferences** → **Run unattended** →
  **Yes**. Sem isso, o túnel desconecta quando você sai da conta do Windows ou
  reinicia.
- Em `login.tailscale.com` → **Machines** → os três pontinhos do PC →
  **Disable key expiry**. A chave expira em 180 dias e pediria login de novo.

**No celular** (o Samsung fecha apps em segundo plano)

- Ajustes → Aplicativos → Tailscale → Bateria → **Sem restrições**.
- Ajustes → Bateria → Limites de uso em segundo plano → **Apps que nunca
  entram em suspensão** → **+** → Tailscale.
- Ajustes → Conexões → Mais configurações de conexão → VPN → engrenagem do
  Tailscale → ligue **VPN sempre ativa**.
- **Não** ligue "Bloquear conexões sem VPN": se o Tailscale cair, o celular
  fica sem internet.

Os nomes dos menus podem mudar de um modelo para outro; se não achar, use a
busca dos Ajustes.

## 5. O que mudou no JARVIS

- **O passo a passo agora está dentro da skill.** Peça **"celular fora da
  rede"** no chat e a resposta traz: o que falta no PC, o que falta no celular,
  como ficar permanente, o plano gratuito e o que não foi testado.
- **Corrigi um defeito que aparecia justamente aí.** Antes, ao perguntar
  "celular fora da rede", o JARVIS respondia *"baixa, grava ou executa algo…
  Responda “sim, pode”"* — e não mostrava nada. A pergunta só lê a situação do
  túnel; ela não precisava de permissão. O mesmo defeito atingia o
  `celular.sem-fio` (`listar`, `estado`, `explicar`).
- **O que continua pedindo "sim, pode":** "conecta no celular fora da rede na
  porta NNNNN", porque isso roda o `adb connect` de verdade.

## 6. O que não foi testado

- Nada disso foi rodado no seu PC nem no seu Galaxy A34. Aqui só o caminho do
  código foi testado, com dublês.
- O `adb` por túnel com o celular em 4G continua sem teste no aparelho.
- A porta da Depuração sem fio muda quando ela é desligada ou o celular
  reinicia.

## 6. O áudio do celular: o JARVIS agora mede em vez de voltar em silêncio

Sua frase, com três prints do celular em `localhost:8000`:

> **Acho q o áudio no celular ainda nao está funcionando**

**O que os prints mostram:** às 22:14 o botão do meio estava em "Estou
ouvindo."; dez segundos depois, "Como posso ajudar?" — sem aviso, sem texto,
sem nada. (O celular também está em modo silencioso ou vibrar; isso muda o
toque, não o volume de mídia — se a voz do JARVIS não sair, o volume de mídia
é que está no zero.)

**O que eu não sei — e não vou chutar:** por que a escuta terminou. São três
possibilidades, e só o seu aparelho separa:

1. o microfone de gravação do aparelho está mudo para os apps — o mesmo sintoma
   que você descreveu antes: a ligação funciona e o WhatsApp não grava;
2. outro app está com o microfone (Google Assistant, Bixby);
3. o reconhecedor de voz do Chrome não devolveu texto (sem rede ou travado).

**O que mudou:**

- **O botão nunca mais volta em silêncio.** Toda falha mostra um relatório que
  fica na tela, com a causa e o que fazer.
- **A falha é medida.** Depois de uma escuta sem texto, o JARVIS abre o
  microfone e mede o sinal por 2,5 segundos, com uma barra ao vivo. Se você
  falar e a barra não mexer, o microfone está mudo — medido, não palpitado.
- **O Android não derruba a tentativa na primeira pausa.** Ele encerra a escuta
  depois de uns 3 segundos de silêncio; a tentativa recomeça sozinha, até três
  vezes, sem pedir outro toque.
- **Reconhecedor que não responde** é percebido em 15 segundos, em vez de o
  botão ficar "ouvindo" para sempre.
- **Um microfone, um dono por vez.** O botão do meio, o microfone da conversa
  e a escuta pelo "Jarvis" não abrem dois reconhecedores juntos — no Android o
  segundo fica sem áudio.
- **O aparelho é lido, não você.** Quando a causa é do áudio do aparelho, o
  JARVIS lê sozinho o `dumpsys audio` do celular ligado ao PC (só leitura) e
  mostra o que encontrou.

**O que eu corrigi no diagnóstico do aparelho:** a leitura antiga procurava
duas linhas que o Android 12 em diante não imprime daquele jeito, e respondia
"o áudio está normal" sem ter lido o modo. Agora lê os formatos reais, e quando
não reconhece diz que não conseguiu — não diz "normal".

**O que não foi testado:** nada disso rodou no seu celular. Aqui foram testados
a decisão (28 casos), a medição (15), o árbitro do microfone (8) e a rota do
servidor (17). A barra, o som e o reconhecedor só o seu aparelho mostra.

**Se o celular continuar mudo:** o relatório vai dizer "O microfone não entregou
som". O passo seguinte é do aparelho: grave 5 segundos no Gravador de Voz da
Samsung. Se sair mudo, é o microfone de baixo (o de gravação) — a ligação e a
câmera usam os dois, por isso funcionam. Me mande o print do relatório.

## Testes

| Arquivo | Quantos | O que prova |
|---|---|---|
| `test_fora_da_rede.py` | 50 | os passos do PC e do celular, a permanência, o plano gratuito, a resposta que aparece no chat, o "sim, pode" que ficou só no `conectar` |
| `test_voz_falha.py` | 17 | a leitura do áudio do aparelho, sem aparelho, página de fora recusada, só leitura, os formatos real e antigo do `dumpsys` |
| tela (web) | 371 | a decisão da falha de voz (28), a medição do microfone (15), o árbitro do microfone (8) |

Skills: 380.

---

**Continua pendente da 0.102.0:** rodar o **Testar o toque** (Máquina →
Opções) e me mandar o relatório. É dele que depende o próximo passo do
mapeamento de teclas para os jogos.
