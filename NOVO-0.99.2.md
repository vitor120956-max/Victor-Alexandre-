# 0.99.2 — "Permission denied" não era permissão

O erro que você viu:

> `[Errno 13] Permission denied: 'D:\JARVIS\storage\ferramentas\platform-tools\adb.exe'`

A leitura óbvia seria "a pasta está sem permissão". **É a errada.**

## O que estava acontecendo

No Windows, **arquivo em uso devolve exatamente esse erro**. E o `adb.exe` é
segurado pelo **servidor do adb** — aquele que já está rodando na porta 5037,
deixado por uma tentativa anterior.

A mensagem te mandava procurar um problema de permissão que você não tinha.

**E havia um segundo caso, pior.** O código abria o arquivo para escrita *antes*
de escrever — e isso **trunca** o que já estava lá. Uma tentativa interrompida
deixava um `adb.exe` pela metade, e a próxima falhava igual, **para sempre**,
porque o arquivo já existia quebrado.

## O que mudou

1. **Escreve ao lado e troca** de uma vez — arquivo travado nunca fica pela
   metade, e o que já estava lá sobrevive a uma falha.
2. **Continua com os outros arquivos** mesmo se um falhar.
3. **Diz o que solta**, em vez de repetir o erro: fechar o JARVIS, `adb kill-server`, repetir.
4. **Antes de baixar 90 MB, pergunta ao que já está lá.** Se o `adb` responde
   `version`, não baixa nada.

Essa última é a que mais te ajuda agora: se o `adb.exe` que está na tua pasta
funciona, o `preparar celular` vai responder *"já estavam instaladas"* e não
tocar em nada.

## O que fazer

**Feche o JARVIS e abra pelo `.bat`** (para pegar esta versão). Depois:

> **preparar celular**

Se responder **"já estavam instaladas"** — ótimo, o `adb` estava bom o tempo
todo, e você pode ir direto para **lista os aparelhos da rede**.

Se ainda der erro de arquivo em uso, ele agora te diz o comando exato. Mas antes
de rodar isso, feche o JARVIS — é ele quem mantém o `adb` vivo.

Suíte: **4568 passed** (6 falhas de ambiente, as mesmas de sempre).
