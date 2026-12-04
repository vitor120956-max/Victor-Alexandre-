# 0.95.15 — atualizar sem fechar o servidor

O print mostrava **"Procurando a skill certa — 02:15 de 120s"** depois de "aplica a
atualização". Parecia que a cópia tinha travado. Não tinha: eu medi antes de mexer.

## O que estava acontecendo de verdade

| | |
|---|---|
| Aplicar 62 arquivos | **0,01 s** (backup feito, nenhum recusado) |
| O que a tela esperava | **120 s** — o limite padrão, para qualquer pedido |
| O que a skill de baixar precisa | **600 s** |
| O que a skill de aplicar precisa | **300 s** |

Eram três defeitos somando, nenhum deles a cópia:

**1. O limite na tela era inventado.** A tela só sabia o limite de três tipos de pedido
(desfazer, arrumar, analisar). Todo o resto caía em **120 s** com o rótulo genérico
"Procurando a skill certa". Atualização era um desses. Agora tem rótulo próprio
("Atualizando o JARVIS") e o limite real de 600 s.

**2. As quatro skills de atualização estavam sem palavra-chave.** Isso é o pior dos
três: "atualiza o jarvis sem fechar" ia para **`armazenamento.drive-app`**. "atualiza
o jarvis" ia para `acoes.estado`. Nenhuma das duas atualiza nada — então a espera longa
era procurar a skill errada, não fazer o trabalho.

**3. Não existia jeito de reiniciar sem fechar a janela.** Era literalmente a última
frase da resposta: *"Feche a janela da API no X e rode iniciar-jarvis.bat"*. E o
`atualizar.bat` repetia a mesma ordem no fim. O `iniciar.py` roda sem `reload`, então
o processo em memória fica no código velho — e no Windows é ele que segura os `.py`
abertos, o que fazia a cópia falhar no meio.

## O que muda agora

**Arquivo ocupado não aborta mais a atualização.** Cada arquivo tem seu próprio
tratamento. Um `.py` aberto pelo processo entra numa lista de `falharam` com o motivo,
o resto é aplicado, e o relatório diz qual ficou de fora — em vez de estourar no meio
com metade aplicada e nenhum relatório.

**O reinício é automático.** A skill ganhou a opção `reiniciar`. Ligada, ela confere
pelo `/api/health` que quem responde é o JARVIS, procura o processo dono da porta,
encerra, espera a porta liberar e sobe o novo. Você não fecha janela nem digita nada.

Três desfechos, e a resposta diferencia os três:

- **não consegui encerrar** — diz o motivo (inclusive quando a porta é de *outro*
  programa) e aponta o plano B;
- **encerrei mas não subiu** — o pior estado, porta livre e nada respondendo: dito com
  todas as letras, não escondido atrás de um "pronto";
- **reiniciei** — a tela reconecta em alguns segundos.

**O `atualizar.bat` reinicia sozinho.** Ele já aplicava; agora chama o reinício no fim.
O "Pronto. Agora: 1) feche a janela da API no X" virou "a API já foi reiniciada
sozinha — não feche janela nenhuma".

## Como usar no dia a dia

No chat: **"atualiza o jarvis"** → confirma → baixa → confirma → aplica e reinicia.
Ou duplo clique no `atualizar.bat`, que faz o mesmo caminho sem chat.

## Testes

`test_atualizacao.py` fechou em **65** (+9): arquivo ocupado vira pendência e o restante
entra; `reiniciar()` não mente em nenhum dos três desfechos; as frases do dono
("atualiza o jarvis sem fechar o servidor", "aplica e reinicia") chegam na skill certa;
o `.bat` usa `--reiniciar`, não manda fechar janela, e continua ASCII com CRLF.
`progresso.test.ts` +2.

Suíte: **4439 passed**, 7 skipped, e as mesmas 6 falhas de ambiente de sempre
(`checar_pendrive` ×3, `modo_dono` ×1, `varredura` ×2).
