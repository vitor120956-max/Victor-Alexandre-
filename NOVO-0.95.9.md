# 0.95.9 — depuração por Wi-Fi: o JARVIS sabia explicar, agora sabe fazer

Você perguntou: **"pq q a gente nao faz depuraçao por wifi ne?"**

A resposta honesta é: **o projeto sabia que dava, escreveu a explicação, e não
fazia.** O módulo `celular.rede` dizia, desde a 0.92, que existem duas formas.
Descrever não resolveu nada — você passou cinco turnos com o celular aparecendo e
sumindo, e o sumiço é exatamente o que o Wi-Fi explica.

Agora existe `celular.sem-fio`, que **executa** as duas.

## As duas formas, e por que não são a mesma

| forma | o que exige | quanto dura |
|---|---|---|
| **`adb tcpip 5555`** | cabo **uma vez** — é ele que manda o aparelho escutar em rede | até o aparelho **reiniciar** |
| **Depuração sem fio** (Android 11+) | **parear** com código de 6 dígitos na tela | até sair da mesma rede |

Depois de `adb tcpip 5555`, o `adb connect IP:5555` funciona **sem cabo nenhum**.
O seu A34 é Android 16, então **as duas** funcionam nele — e a segunda nunca
precisa de cabo.

## Como usar

No chat:

> **"liga a depuração por wifi"**

E ele responde conforme o seu caso:

| o que ele vê | o que faz |
|---|---|
| aparelho **no cabo** | oferece mudar para Wi-Fi (`tcpip`, uma vez) |
| aparelho **em rede** | diz que já está, e o cabo não é necessário |
| nenhum | explica as duas formas e qual serve |

Ou pelo terminal:

```
celular.sem-fio   acao: "explicar"     -> as duas formas, em português
celular.sem-fio   acao: "estado"       -> quem está por cabo, quem está por rede
celular.sem-fio   acao: "ligar"        -> tcpip (exige confirmado: true)
celular.sem-fio   acao: "parear"       -> Android 11+, com endereco e codigo
celular.sem-fio   acao: "conectar"     -> adb connect IP:porta
celular.sem-fio   acao: "desconectar"  -> `adb usb` no aparelho, ou sai da rede
```

## A regra: não adivinhar

O IP, a porta de pareamento e o código de seis dígitos **vêm da tela do celular**.
Chutar qualquer um dos três significa conectar no aparelho errado da casa — e há
vizinho com celular na mesma rede.

Por isso:

- **sem IP**, `ligar` para depois do `tcpip` e **pede** o endereço, em vez de
  tentar o primeiro da lista;
- a **porta de pareamento não é a 5555** e muda a cada sessão — o módulo recusa
  um endereço sem porta e explica isso;
- **código de seis dígitos**, aceitando `123 456` digitado da tela (você lê com
  espaço, digita com espaço).

## Por que isso importa para o seu caso

A sequência que parecia impossível agora tem explicação:

```
varredura 1  → leu tudo        (pela rede)
varredura 4  → nada no cabo    (a conexão sem fio caiu)
varredura 5  → leu tudo        (reconectou)
```

**Depuração sem fio e Depuração USB brigam pela mesma interface.** Quando uma
está ativa, a outra some. Se o celular estava pela rede, o cabo nunca ia
funcionar — e o driver nunca teve culpa nenhuma.

## Um limite que continua

O Android **não** abre porta de depuração sozinho. Sem `tcpip` (que precisa do
cabo uma vez) ou sem pareamento, não há Wi-Fi que resolva. Isso não é limitação
do JARVIS: é o desenho de segurança do Android.

## Testes

16 novos em `test_sem_fio.py`, e os mais importantes são os de **não adivinhar**:

- pareamento exige `IP:PORTA` (e diz que a porta não é a 5555);
- código errado ou curto é recusado com instrução, não com erro seco;
- `tcpip` sem cabo **recusa e aponta o pareamento** como alternativa;
- `tcpip` sem `confirmado` devolve o plano e não executa;
- depois do `tcpip`, **sem IP ele para** — nenhum `connect` às cegas;
- conexão recusada explica que o Android não abre a porta sozinho;
- a frase "dá para acessar o celular pelo wifi" agora vai para a skill que faz,
  não para a que descreve (e o teste antigo de `celular.rede` foi separado em
  dois, porque as duas perguntas deixaram de ser a mesma).
