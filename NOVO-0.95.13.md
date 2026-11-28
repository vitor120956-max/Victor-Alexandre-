# 0.95.13 — "e agr?" — funcionou, e o print mostrou duas coisas para arrumar

O seu print responde a pergunta anterior melhor do que qualquer explicação minha:

```
- ok: sim
- como: mdns
- serial: 192.168.15.22:42077
- nome: adb-RXCW400ZV3F-nuFm5
- sem_cabo: sim
```

**Sem cabo. Sem você digitar IP.** E repare na porta: `42077`, não `38625`. Ela
muda a cada vez que a Depuração sem fio é religada — é exatamente por isso que
adivinhar IP/porta estava errado desde o começo, e por isso o mDNS vale tanto: ele
lê o que o aparelho está anunciando **agora**.

## O que arrumei olhando o print

### 1. O token apareceu na conversa

Estava lá, na tela: `autorizacao=_kf_9G...`. A tela de confirmação listava todos os
parâmetros — inclusive o token de host. Ele não muda o que vai rodar, mas a
resposta **inteira** fica no histórico do chat e vai no print. Token em conversa
é vazamento. Fora da tela.

### 2. "como ta o celular" ia abrir um app

Essa é a séria. Pergunta de estado caía em `celular.abrir-app`, empatada em 1.00
com outras três, e o desempate era o **id** — alfabeticamente, `abrir-app` vem
primeiro. Com o aparelho conectado (como agora), essa skill **abriria um app** em
vez de responder como o celular está.

A causa é a mesma da 0.95.12 com outra roupa: **"celular" está no id das 18 skills
de celular**, então vale 1.00 para todas e não distingue nada. A regra que entrou:

- a palavra que **toda a família** tem (o nome da família) vale pouco e nunca
  decide — mas continua contando como assunto, senão a skill desaparece;
- frase-chave de duas palavras declarada pela skill ("como ta o celular", "o que
  tem no celular") casa por **conteúdo** — antes "como" e "ta" são palavras
  vazias e sumiam;
- sinônimo em frase de uma palavra vale quase nada ("pareia o celular" dava o
  mesmo tanto a qualquer skill de celular por causa de "aparelho").

E um erro **meu** no caminho, que o teste antigo pegou: a primeira versão chamava
de "genérico" tudo que aparecesse na interseção das skills parecidas — e
"planilha", que separa *Ler planilha* de *Exportar planilha*, virou genérico.
"planilha do mes passado" ficou sem resposta. A regra ficou estreita: genérico é
o nome da família, nada além.

## O que você pode pedir agora

Medido de ponta a ponta, com o aparelho conectado:

| Você digita | Ele faz |
|---|---|
| "como ta o celular" | `celular.status` — **responde**, não age |
| "o que tem no celular" | `celular.varredura` — passa por tudo |
| "quanta bateria tem o celular" | `celular.diagnostico` |
| "quais aparelhos estão conectados no wifi" | `celular.rede` — só lista |
| "descobre o celular na rede" | `celular.sem-fio` — acha e conecta |
| "pareia o celular" / "conecta o celular no wifi" | `celular.sem-fio` |
| "espelha a tela do celular" | `celular.espelhar` — abre o scrcpy |
| "puxa as fotos do celular" | `celular.puxar` (copia, com confirmação) |
| "faz uma varredura do celular" | `celular.varredura` |

Três coisas para experimentar, na ordem que eu faria:

1. **"espelha a tela do celular"** — a tela do celular vira janela do Windows, com
   mouse e teclado. Só funciona agora porque a conexão está de pé.
2. **"faz uma varredura do celular"** — o retrato completo numa passada: o que o
   aparelho é, o que está errado e o mapa de pastas.
3. **"quais aparelhos estão conectados no wifi"** — a rede da casa, com fabricante
   por MAC.

## Números

- `server/agente_local.py` — token fora da confirmação; palavra da família não
  decide; frase-chave por conteúdo; sinônimo fraco em frase curta;
- `server/skill_registry.py` — `celular.status`, `celular.varredura` e
  `celular.diagnostico` ganharam as palavras que o dono usa ("como ta o celular",
  "o que tem no celular", "bateria");
- testes: **+3** em `test_agente_local.py` (280 no arquivo); 12 frases reais
  medidas de ponta a ponta;
- suíte: **4423 passed**, 7 skipped, com as mesmas 6 falhas de ambiente
  (pendrive, modo dono, varredura — dependem da máquina).
