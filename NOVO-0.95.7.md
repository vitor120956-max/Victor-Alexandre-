# 0.95.7 — "falta o driver" era palpite, e o JARVIS não podia provar

A sua tela tem uma contradição que não fecha:

- **varredura 1:** leu o A34 inteiro — 84,4 GB, 7,3 GB de RAM, o ANR do `com.dti.telefonica`.
- **varredura 4:** *"falta o driver da Samsung"*.

**Driver não se desinstala sozinho.** Nada foi instalado entre as duas. Então uma
das duas frases estava errada — e a culpa é da segunda.

## O que a frase antiga fazia

Ela olhava só o **nome** do dispositivo. Se o Windows mostrava "USB Composite
Device" com o identificador da Samsung, ela concluía "falta o driver".

O problema: o mesmo celular aparece **três vezes** na lista do Windows quando
está funcionando —

| interface | para que serve |
|---|---|
| `SAMSUNG Android ADB Interface` | **depuração** (é a que o `adb` usa) |
| `Dispositivo MTP USB` | pasta de arquivos |
| `USB Composite Device` | agrupador das duas |

Se qualquer uma delas tiver nome genérico, a frase antiga disparava — mesmo com a
interface ADB presente. **Isso manda instalar 33 MB por cima do que já está lá.**

## O que ele faz agora: prova antes de mandar instalar

```
1. existe dispositivo Samsung com "ADB" no nome?  → o driver ESTÁ lá
2. só MTP, sem ADB?                               → aí sim é driver
3. o Windows não responde?                        → "não consegui confirmar"
```

E as três respostas mudam a instrução:

| diagnóstico | o que o JARVIS manda fazer |
|---|---|
| interface ADB presente | **não instalar nada** — desbloquear, religar a Depuração USB, aceitar "Permitir", trocar de porta |
| só MTP, sem ADB | rodar `instalar-driver-celular.bat` |
| sem resposta do Windows | não acusar ninguém; pedir a checagem na tela do aparelho |

## Isso também explica a varredura que funcionou

O `adb` leu o A34 inteiro **antes** de qualquer driver ser instalado. Isso sempre
esteve na sua tela e eu deveria ter dado o peso certo: **o driver nunca foi o
problema.** O problema é que o aparelho aparece e some — e agora o JARVIS diz
qual dos três casos é, em vez de repetir a mesma frase.

## E uma coisa que eu vi na sua tela

Você mandou o **`RXCW400ZV3F`** no print sem saber: aquilo é o **número de série**
do seu aparelho, que não muda nunca. O relatório que fica no disco agora guarda
só um código curto:

```
RXCW400ZV3F  →  aparelho-a76ffcbb1f
```

Serve para comparar dois relatórios do mesmo aparelho e **não serve para
identificar você**. O serial inteiro continua só no aparelho.

## O que fazer agora

Rode `atualizar.bat` e depois `escanear-celular.bat`, **com o celular conectado
e a tela desbloqueada**. A frase vai ser uma das três da tabela acima — e a
diferença entre elas é a informação que eu preciso.

Se aparecer "interface ADB presente": **não instale driver nenhum.** O caminho é
religar a Depuração USB com a tela acesa e aceitar o aviso.

## Testes

4 novos, e o principal reproduz exatamente a sua contradição:

- com a interface ADB presente, a frase **não** manda instalar driver e fala de
  autorização;
- só MTP sem ADB → manda o `.bat`;
- sem resposta do Windows → "não consegui confirmar", sem acusar o driver;
- o serial virou código curto, estável e sem colisão.
