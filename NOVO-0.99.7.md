# JARVIS 0.99.7 — "conectado" que não conectava

## A boa notícia primeiro

O aparelho **apareceu na lista**:

```
adb-RXCW400ZV3F-nuFml5
192.168.15.22:34179 · Wi-Fi · pareado, ainda não conectado
```

A interface do Bluetooth funcionou. O que falhou foi o clique em Conectar — e por
um motivo que eu não tinha visto.

## `connected to` não é estar conectado

O `adb connect` responde **`connected to 192.168.15.22:34179`** e o aparelho
continua `offline` em `adb devices`. Traduzindo: a ligação de rede abriu, mas a
**autorização não passou**. O JARVIS lia a frase, dava `ok: True` e considerava
serviço feito.

Resultado na tua tela: o botão voltava ao normal, nada conectava, e não havia
nada para ler. Você ficou procurando defeito no lugar errado.

**Agora quem decide é o `adb devices`:**

| O que o `adb devices` diz | O que o JARVIS responde |
|---|---|
| `device` | conectado, pode espelhar |
| `offline` | a ligação abriu, a autorização não passou |
| `unauthorized` | o celular não autorizou este PC |
| não aparece | o pareamento não foi completo |

E em cada caso a tela mostra a razão e o que fazer.

## O QR pareou — e o JARVIS culpou o diálogo

O segundo defeito, e é sutil: o celular anuncia a porta de pareamento **só
enquanto o diálogo do QR está na tela**. Quando o pareamento dá certo, o celular
fecha o diálogo — e o anúncio some. Justamente porque funcionou.

O JARVIS então respondia: *"nenhum anúncio, confirme que o diálogo está aberto"*.
Ou seja, mandava repetir um pareamento que já tinha valido.

**Corrigido:** sem anúncio de pareamento, ele procura o de **conexão**. Se
achar — o que significa que o pareamento valeu — ele conecta direto e responde
`conectado`.

## E um erro de porta

O `fechar_pareamento` pegava o **primeiro** anúncio mDNS que aparecesse. O
Android anuncia **dois**: um para parear, outro para conectar, cada um numa porta
sorteada. Mandar a porta de conexão para o `adb pair` falha **sempre**, mesmo com
a senha certa — o `adb` até culpa o código.

Agora só o anúncio de tipo `pareamento` é usado.

## Um teste que protegia o defeito

O `test_conectar_sem_porta_usa_5555` exigia `ok: True` com a lista de aparelhos
**sempre vazia** — isto é, exigia que `connected to` bastasse. O teste estava
escrito para o comportamento errado. Corrigido junto com o código.

## O que fazer agora

1. Deixe atualizar (ou `atualizar.bat`)
2. **Máquina → Celular** → o aparelho aparece
3. **Conectar** — se falhar, agora diz **por quê** e o que fazer
4. Se o pareamento tiver expirado: **Gerar QR** → escanear → **"pareou"**

4596 testes passando.
