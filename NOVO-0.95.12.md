# 0.95.12 — "descobre o celular na rede?" e o código de 6 dígitos que não existia

Você perguntou se o caminho era `atualizar.bat` e depois pedir **"descobre o
celular na rede?"**. Eu fui rodar essa frase em vez de responder de cabeça — e
ela estava quebrada em três pontos. O primeiro é o mais feio:

```
A skill "Depuração por Wi-Fi (sem cabo)" baixa, grava ou executa algo.
Vou usar: codigo=descobre o celular na rede?. Responda "sim, pode" para eu seguir.
```

Se você dissesse "sim, pode", viria `Parâmetros inválidos: codigo.` — e nenhuma
pista do que fazer.

## 1. A frase inteira virou o código de pareamento

O extrator de parâmetros contava os campos de texto **antes** de descartar os que
já têm valor padrão. Sobrando `codigo` (ou `ip`, ou `endereco`) sozinho na
contagem, a regra "é o único campo de texto, então recebe o corpo do pedido"
disparava — e o corpo do pedido era a sua frase.

Pior: `codigo` estava na lista de "campo de texto livre" porque em outra skill
ele significa *trecho de código*. Em `celular.sem-fio` é o código de **6
dígitos** do pareamento; em `escritorio.erros`, o código de saída. Agora é caso
próprio, e o valor precisa ter dígito.

## 2. "descobre" não escolhia "descobrir"

A ação ficava no padrão (`estado`) porque o casamento era só a palavra exata.
Agora a conjugação escolhe a ação — com uma regra que importa: **particípio não
é ordem**.

| Frase | Ação |
|---|---|
| "descobre o celular na rede" | `descobrir` ✅ |
| "conecta o celular no wifi" | `conectar` ✅ |
| "quais aparelhos estão conectad**os**" | **nenhuma** — descreve, não manda ❌ |

Sem essa distinção, pedir a lista da rede virava pedido de confirmação para
**conectar** um aparelho.

## 3. Quem só lê a rede vencia toda frase curta

Com o extrator consertado, "descobre o celular na rede" ia para `celular.rede` —
a skill que varre a tabela ARP e **não conecta nada**. A causa não estava na
frase: duas notas empatadas em 1.00 eram decididas pelo **id**, e
`celular.rede` < `celular.sem-fio`. Toda frase curta de celular pedia
confirmação para varrer a rede — inclusive "status do celular".

Três consertos, cada um com teste:

- **sinônimo não conta como termo forte** — "celular" → "aparelho" ajuda a achar,
  mas não pode encher a nota (duas palavras já saturavam);
- **bônus de nome exige o nome inteiro** — bastava "rede" aparecer para
  "Dispositivos na rede local (quem está no Wi-Fi)" levar +0.25;
- **o verbo do formulário vale como evidência** — quem declara a ação
  `descobrir`/`conectar`/`parear` faz o pedido; skill de retrato não declara
  ação nenhuma, então não ganha por acidente.

10 frases suas ficam presas num teste só, porque essa é a parte que se quebra em
silêncio.

## 4. O `.bat` não ligava o celular

`iniciar-jarvis.bat` ligava a manutenção (`JARVIS_HOST_ARRUMAR`) e a rede, e não
ligava o celular. Se o seu `.env` veio do `.env.example` (que publica
`JARVIS_HOST_CELULAR=0`), a frase morreria em:

> "Acrescente `set JARVIS_HOST_CELULAR=1` no iniciar-jarvis.bat, feche e abra de novo."

Você já disse **"quero fazer nada manual"** — mandar digitar `set` num prompt é
o oposto disso. Agora:

- o `.bat` liga o celular sozinho;
- o `.env.example` publica `JARVIS_HOST_CELULAR=1`;
- as mensagens de erro apontam **iniciar-jarvis.bat, duplo clique** — e só
  mencionam `.env` para quem desligou de propósito.

## Resposta à sua pergunta, direto

**Sim, o caminho é esse.** `atualizar.bat` → fechar e reabrir →
`iniciar-jarvis.bat` → no chat:

> **"descobre o celular na rede?"**

O JARVIS responde pedindo o "sim, pode" (essa skill executa algo), e aí roda
`adb mdns services` → `adb connect`, **sem cabo e sem você digitar IP**. Se o
mDNS estiver filtrado, ele diz qual das três causas é e mostra o endereço que
está na tela do celular.

E se você perguntar **"quais aparelhos estão conectados no wifi"**, agora vai
para `celular.rede` — que **lista** em vez de conectar. Eram perguntas
diferentes, e eu estava tratando como a mesma.

## Números

- `server/agente_local.py` — extrator (campo com default, código com dígito,
  verbo conjugado contra particípio), ranking (sinônimo, bônus de nome, verbo do
  formulário);
- `server/skill_registry.py` — mensagem de erro de validação explica campo,
  motivo e opção; nome e palavras-chave de `celular.rede`;
- `server/acoes.py`, `server/anatomia.py`, `server/diagnostico_celular.py` —
  mensagens apontam o `.bat`, não o prompt;
- `iniciar-jarvis.bat` — liga o celular; `.env.example` — padrão `=1`;
- testes: **+13** em `test_agente_local.py`, 1 corrigido em `test_celular.py`
  (a asserção de 0.95.9 que mandava "quais aparelhos conectados" para a skill
  que conecta), 2 em `test_anatomia.py`, 1 em `test_diagnostico_celular.py`;
- suíte: **4419 passed**, 7 skipped, com as mesmas 6 falhas de ambiente (pendrive,
  modo dono, varredura).
