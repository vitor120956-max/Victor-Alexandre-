# 0.95.19 — "aplicada no disco" e o código velho rodando

**Não é um bug novo.** A 0.95.18 estava certa, no disco, desde as 00:13. O que
respondeu às 00:20 era o processo de antes.

```
00:13  "Atualização 0.95.18 aplicada no disco. 8 arquivo(s) substituído(s)."
       "...para valer: atualizar.bat ou o botão Reiniciar"
00:20  scrcpy ... --turn-screen-off          <-- sem --stay-awake
```

## O defeito é meu, e é de julgamento

Eu confirmei a aplicação e **joguei o reinício na sua mão**. Você já tinha dito que
não quer nada manual — e eu respondi "para valer, rode o .bat ou aperte o botão".

Pior: a skill se chama **"Aplicar e reiniciar"**. O padrão era *não* reiniciar.

Agora aplicar **reinicia por padrão**. Quando o reinício não completar, a mensagem diz
**"Isto ainda não está valendo"** e o porquê — em vez de "aplicada", que parece
concluído e não é.

## O print mostrou outros dois defeitos

**"fecha o com.dti.telefonica no celular"** foi para **`armazenamento.drive-app`** —
"Abrir ou fechar o **Drive**", o do Google. A skill pediu só `acao=fechar`, você
confirmou, e veio "Nome de pacote inválido".

A causa é estrutural e vale registrar: **316 das 363 skills não têm palavra-chave
nenhuma**. Elas competem só pela descrição, e "fechar" sozinho não separa "fechar o
Drive" de "fechar um app no celular".

Não dá para inventar 316 listas sem inventar erro. Mas esse caso é inequívoco: **nome
com dois pontos e minúsculas é pacote de Android**, não app do PC. Agora é reconhecido
antes do ranking, e as duas skills ganharam palavras-chave.

## O que eu errei no caminho

Escrevi "no celular" e "do celular" como palavras-chave. Elas roubaram **"o que tem no
celular"** e **"como ta o celular"** — perguntas de estado viraram ação de fechar app.
O teste de estado pegou na hora e elas saíram.

É o mesmo tipo de erro que a 0.95.13 já tinha corrigido: palavra que **toda** a família
tem não separa nada. Eu repeti.

## Para você agora

1. `atualiza o jarvis` → `aplica a atualização` (agora reinicia sozinho)
2. `espelha a tela do celular` → deve sair com `--stay-awake`

Se o comando aparecer **com** `--stay-awake`, a 0.95.18 valeu. Se aparecer sem, a API
ainda não reiniciou — e a mensagem da atualização vai dizer isso, em vez de "aplicada".

## Testes

`test_agente_local.py` **+4**, `test_atualizacao.py` **+2**.
Suíte: **4479 passed**, 7 skipped, e as 6 falhas de ambiente de sempre.
