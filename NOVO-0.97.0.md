# 0.97.0 — o celular como microfone, e o que nenhum APK resolve

Suas três metas: conectar no celular, funcionar por áudio, e chamar como ao Google.
E a informação que muda tudo: **seu PC não tem microfone**, então **o celular vira o
microfone**.

Antes de escrever o modo de escuta, medi três coisas. Duas deram **não**.

## 1. O celular nunca alcançava o JARVIS (e não era falta de app)

O `iniciar-jarvis.bat` chamava o `iniciar.py` **sem `--host`**. O servidor subia em
`127.0.0.1` — que só aceita conexão **do próprio PC**. O seu celular não é o PC.

Nenhum APK resolveria isso: o servidor simplesmente não aceita conexão de fora.

**Corrigido:** o `.bat` agora sobe na rede (`--host 0.0.0.0`), e o banner passa a
imprimir o **endereço que você digita no celular** (o IP do PC). Antes ele dizia
`127.0.0.1`, que no celular aponta para o próprio celular.

## 2. Em `http://` numa rede, o navegador **não entrega o microfone**

Não é permissão negada. O Chrome deixa `navigator.mediaDevices` como `undefined`:
o botão **não faz nada**, sem aviso. Você concluiria que está quebrado.

A regra é do navegador: microfone só em **contexto seguro** (HTTPS ou `localhost`).
O JARVIS agora diz isso na tela, com os três caminhos:

| caminho | o que é |
|---|---|
| **Túnel HTTPS** (Tailscale) | grátis para uso pessoal, endereço `https://` no celular, sem abrir porta no roteador |
| Certificado local (mkcert) | mais passos, o celular precisa confiar no certificado |
| Testar no próprio PC | `localhost` funciona sem HTTPS — mas seu PC não tem microfone |

## 3. O APK que você imaginou não contorna o item 2

Um APK que abre a mesma página **herda a mesma regra** do navegador. Só um app com
captura de áudio **nativa** contorna — e isso é outro programa, com outro código de
áudio (e o áudio sairia do celular por uma API da Google do mesmo jeito).

Digo isso agora para economizar uma semana sua.

## O erro que o meu próprio código pegou

O diagnóstico aprovou o IP `169.254.0.21` do meu ambiente como "o celular alcança".
`169.254.x.x` é **link-local** — o que aparece quando a rede *não* entregou endereço.
Aprovada, viraria uma URL que o celular nunca abre. Agora é recusada, e sem URL.

## O que já existia (não precisei construir)

- **entrada de voz**: `useSpeechInput` (web speech)
- **saída de voz**: `speechSynthesis` já configurado
- **a interface**: pronta, servida pelo próprio JARVIS

## As três metas, com honestidade

| meta | estado |
|---|---|
| conectar no celular | **base pronta** — o `.bat` sobe na rede e o endereço aparece na tela |
| áudio no celular | **falta HTTPS** — sem túnel, o microfone do navegador não abre |
| "ok Google" | **próxima** — falta a palavra de ativação e a reconexão do microfone |
| linha telefônica | **não dá** — exige número, operadora e custo mensal |
| sempre escutando, com o JARVIS fechado | **só com programa nativo** — a aba em segundo plano perde o microfone |

## Sua próxima ação (uma só)

Feche a janela da API e **dê duplo clique no `iniciar-jarvis.bat`**. Ele sobe na rede
e imprime uma linha `no celular: http://192.168.15.x:8000`.

Digite isso no celular. A tela vai abrir. A caixa de voz **não** vai funcionar ainda
— e agora a tela diz por quê, em vez de ficar em silêncio.

## Testes

`test_acesso_celular.py` **8**: endereço nunca é loopback; `.bat` sobe na rede;
link-local recusado; `http://` na rede avisa que o microfone não funciona;
`localhost` funciona; sem IP medido não inventa endereço.

Suíte: **4499 passed**, 6 skipped, e as 6 falhas de ambiente de sempre.
