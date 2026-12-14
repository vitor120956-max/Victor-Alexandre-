# 0.95.10 — "mas eu não preciso conectar o cabo" — e não precisava

O seu print devia ter encerrado a discussão antes:

```
Depuração por Wi-Fi
  Ativado                                    [ligado]
  Nome do dispositivo  A34
  Endereço IP e porta  192.168.15.22:38625
  Dispositivos pareados
  pc@DESKTOP-CKOQTOI                              ⚙
```

**`pc@DESKTOP-CKOQTOI` é o seu PC, já pareado.** O endereço está na tela. Não
falta cabo, não falta `tcpip`, não falta nada. Só faltava o JARVIS saber olhar.

## O que eu escrevi de errado

Na 0.95.9 eu pus, na mesma explicação:

1. *"Depuração sem fio (Android 11+): não precisa de cabo em momento nenhum"* ✅
2. *"O `tcpip` precisa do cabo nesta primeira vez"* — e era **esse** o caminho que
   o código oferecia quando não achava cabo ❌

O `plano_ligar()` tratava "sem cabo" como impossível e devolvia
`alternativa: depuracao-sem-fio`, como se a outra forma fosse consolo. Não era:
era o caminho principal no seu caso.

## O que existe agora: `descobrir`

```
celular.sem-fio   acao: "descobrir"
```

O `adb mdns services` lista o que o aparelho **anuncia na rede**. O `adb` acha o
endereço, conecta, e o celular aparece — **sem cabo e sem você digitar IP**.

E o `ligar` mudou de resposta:

| antes | agora |
|---|---|
| sem cabo → "impossível, use pareamento" | sem cabo **e pareado** → `pode: true, sem_cabo: true` |

## O caminho completo, sem cabo nenhum

**1.** No PC, rode `atualizar.bat` (0.95.10).

**2.** No chat:

> **"descobre o celular na rede"**

**3.** Se o mDNS estiver bloqueado no seu roteador (acontece em rede de
visitante), ele vai responder que não achou — e aí o caminho é o endereço da
tela:

```
celular.sem-fio   acao: "conectar"   endereco: "192.168.15.22:38625"
```

**4.** Daí o `escanear-celular.bat` lê pelo Wi-Fi. Tira o cabo se quiser.

## Um detalhe que o teste cobra

Quando o mDNS anuncia o serviço **sem resolver o endereço** (rede com mDNS
filtrado), a entrada é descartada. Transformar isso num `adb connect` daria um
erro confuso; o certo é a instrução de onde ler o endereço na tela.

## E uma correção de rota honesta

Você me corrigiu três vezes sobre o cabo, e as três estavam certas. O padrão nos
últimos turnos foi eu tratar o caminho que eu tinha desenhado como o único
possível — `tcpip` precisa de cabo, logo Wi-Fi precisa de cabo. Isso é o mesmo
erro de raciocínio do "falta o driver": **concluir pela lógica em vez de medir no
aparelho.**

## Testes

5 novos em `test_sem_fio.py` (21 no arquivo):

- `descobrir` conecta pelo endereço que o mDNS deu, sem cabo e sem IP;
- serviço sem endereço resolvido é descartado;
- rede com mDNS bloqueado recebe a instrução certa;
- **aparelho pareado, sem cabo** → `pode: true, sem_cabo: true`;
- "achou mas não conectou" cita o pareamento e registra as tentativas.
