# 0.95.16 — o comando que o JARVIS mandava colar e não sabia ler

O print tem três pedidos e três respostas que não dizem nada:

```
celular.sem-fio acao: "desconectar"   →  ok: sim / caminho: nenhum
celular.sem-fio acao: "descobrir"     →  ok: sim / caminho: nenhum
espelha a tela do celular             →  scrcpy.exe --turn-screen-off   (sem -s)
```

**Nada foi desconectado nem descoberto.** A tela mostrou um retrato do aparelho e
chamou de "ok".

## Por que você digitou naquele formato

Porque **a mensagem do JARVIS mandava**. Ela listava, como "o que fazer":

```
celular.sem-fio  acao: "desconectar"
```

E o chat não sabia ler o próprio comando:

- as **aspas colavam na palavra**, então `"desconectar"` não casava com a ação e
  ela caía no padrão `estado` — que só lê;
- sem ação escolhida, o verbo sobrava e ia para o campo **`ip`**: `ip=desconectar`.
  A skill então "desconectava" um endereço que não existe e respondia `ok`.

O pior não é errar: é errar dizendo "ok". Você pediu uma ação e recebeu um retrato
com cara de sucesso.

## O que muda

**Aspas não atrapalham mais.** `acao: "desconectar"` agora escolhe `desconectar`.

**`ip` só aceita endereço.** IPv4 (com porta) ou `localhost`. Palavra solta vai
para lugar nenhum — antes ela virava "endereço".

**Seus verbos valem.** "derruba as conexões antigas" → desconectar. "descobre de
novo" → descobrir. E quando a frase serve para duas ações ("liga o sem fio"),
ele **não sorteia**: fica no modo que só lê e pergunta.

**Nenhuma mensagem manda colar comando.** As quatro viraram frases de gente, e um
teste percorre o código para a forma não voltar.

**Porta e código não roubam mais pedaço do IP.** `192.168.15.22:37887` dava
`porta=192.168` e `codigo=37887`. Agora dá `ip` inteiro e `porta=37887`.

## O `-s` que sumiu

O espelhamento abriu **sem `-s`** — exatamente o que a 0.95.14 tinha corrigido.
A correção estava certa dentro da função, mas **o handler nunca a ligava**: ele
chamava `espelhar()` sem o medidor, então a função não media nada, não achava o
aparelho e abria sem `-s`. A correção existia e não estava conectada em nada.

Agora mede. O teste novo passa pelo caminho real (registro → handler → função),
não por um atalho que esconde o encanamento.

## De passagem

- `conferir-versao.bat` e `teclado-pelo-pc.bat` estavam carimbados 0.95.14 — a
  entrega de ontem mudou a versão canônica e esqueceu os dois;
- o `web-dist` (a interface que o servidor serve) ainda era **0.95.14**: a
  correção do rótulo de atualização de ontem nunca chegou ao seu navegador.
  Recompilei.

## Testes

`test_agente_local.py` **+14**, `test_celular.py` **+1**. Suíte: **4452 passed**,
7 skipped, e as 6 falhas de ambiente de sempre (`checar_pendrive` ×3, `modo_dono`
×1, `varredura` ×2).
