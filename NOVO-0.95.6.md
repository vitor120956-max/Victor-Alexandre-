# 0.95.6 — Mickey e ARTEX: o que são, e onde travam no seu PC

Você mandou quatro coisas. Investiguei cada uma antes de escrever, porque três
delas **são o mesmo programa** e duas não rodam na sua máquina.

## São quatro pedidos, mas três são a mesma coisa

| o que você mandou | o que é de verdade |
|---|---|
| **mickey.hypedeveloper.com** | **Mickey** — 283 estrelas, Rust, GPL-3.0, v0.6.0 |
| **BaaRai/ARTEX** | **ARTEX** — 24.520 estrelas, Go, AGPL-3.0 |
| **jiwoochris/artex-global** | o **mesmo ARTEX**, edição em inglês/coreano — 5.281 estrelas |
| **DevComputaria/ARTEX** | o **mesmo ARTEX**, cópia sem descrição e **sem estrelas** |

Manter os três ARTEX instalados ao mesmo tempo não faz sentido: é o mesmo código.
Escolha **um**.

## Mickey — o que é

Compartilha **um teclado e um mouse** entre vários PCs na mesma rede. O cursor
atravessa a borda da tela e aparece no outro computador; o Ctrl+C de um vira
Ctrl+V no outro, com o conteúdo **cifrado**. Pareia com código de seis dígitos.

```
Windows: Mickey-Setup-0.6.0.exe  (5,4 MB, assinado)
Linux:   tar xf mickey-linux-x86_64.tar.gz && ./install.sh
```

**Roda no seu PC: sim.** Mas ele serve para ligar **dois ou mais** computadores —
com um só, não há o que atravessar. Não é defeito, é o caso de uso.

## ARTEX — o que é

Plataforma **autônoma de teste de invasão (pentest)** com LLM, que roda na sua
máquina. Um planejador divide o objetivo, agentes executam ferramentas de
verdade, e **cada achado fica preso à requisição e à resposta que o comprova**.
Tem aprovação humana, regra de escopo e teto de gasto.

⚠️ É ferramenta **ofensiva**. Usar em alvo que não é seu, ou sem autorização
escrita, é crime no Brasil (Lei 12.737/2012).

## E aqui está o problema: o ARTEX não roda no seu PC

O ARTEX exige **Docker**. E o Docker Desktop:

> exige **Windows 10 build 19044 (21H2) ou superior**. Builds mais antigos são
> **bloqueados na instalação** — não é configuração, o instalador recusa.

O seu Windows é **build 14393** (2016). O `0.95.4` já mostrou isso na sua tela.

Então a resposta honesta é **não**, com três saídas:

1. **Máquina Linux ou VM com Docker** — é o ambiente previsto para o ARTEX;
2. **VirtualBox no seu Windows** — funciona na build 14393; uma VM Ubuntu roda o
   `docker compose` inteiro;
3. **Atualizar o Windows** para 21H2+ — destrava o Docker Desktop, mas é decisão
   sua e mexe no sistema todo.

Nenhuma dessas eu faço sozinho daqui: a 2 e a 3 mudam o seu PC de verdade.

## A cópia do DevComputaria

Não está marcada como *fork* no GitHub, mas tem a mesma linguagem, a mesma licença
e os commits recentes vieram de ramos `DevComputaria/...` misturados ao histórico
do BaaRai. **Sem releases.** Instalar essa em vez da original significa não
receber correção de segurança. Se a ideia é contribuir, o PR vai no original.

## Como pedir

No chat: **"o Mickey roda aqui?"**, **"o que é o ARTEX?"**

Ou:

```
escanear-celular.py --ferramentas
escanear-celular.py --ferramentas --uma artex
```

## Testes

15 novos. Os que importam:

- **Windows build 14393** → ARTEX `roda_aqui: false`, com o número do build e o
  mínimo exigido na frase, e com as três alternativas;
- **Windows 19045** → libera;
- **Linux com Docker** → roda;
- o ARTEX **avisa que é ferramenta ofensiva** e que sem autorização é crime;
- a cópia do DevComputaria manda para o original;
- `test_todo_o_registro_de_skills_compila` — **eu esqueci a vírgula no fim de um
  `SkillDefinition` três vezes** (0.95.2, 0.95.5 e agora). Agora um teste compila
  o arquivo antes de importar e aponta a linha.
