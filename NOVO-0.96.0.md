# 0.96.0 — a lista de melhorias, separada em três naturezas

Sua lista tinha **três tipos de coisa diferentes**. Tratá-las igual é o que produz os
defeitos que você vem encontrando, então a primeira decisão foi separar.

## 1. O que dá para executar (virou skill)

| skill | o que faz |
|---|---|
| `estudo.laboratorio` | **mede** se o PC aguenta o lab antes de baixar qualquer ISO |
| `estudo.trilha` | programação, segurança/tecnólogo, PC·CBM·Guarda, certificações |
| `estudo.missao` | o jogo: uma pergunta, retorno imediato, XP |
| `estudo.corrigir` | errou? recebe **o que revisar**, não uma nota |
| `privacidade.exposicao` | OSINT apontado para **você** |

## 2. O que é só link (não virou skill, e é de propósito)

freeCodeCamp, Frontend Mentor, TryHackMe, public-apis, Cisco, IBM, AWS.

Sete skills para abrir sete sites piorariam o problema que a 0.95.19 mediu: **316 das
363 skills já estavam sem palavra-chave**. Eles entraram como **recurso dentro da trilha
certa** — freeCodeCamp em programação, TryHackMe em segurança, Cisco/IBM/AWS na trilha
de certificação. Você pede `minha trilha de segurança` e eles aparecem no lugar onde
fazem sentido.

## 3. Primeiro resultado: seu PC não aguenta o laboratório

Medido com os números da sua varredura (7,3 GB de RAM):

```
RAM: 7.3 GB de 8 GB — duas VMs + Windows não cabem;
o PC não fica lento, ele congela.
caminho: laboratório web
```

Kali + Metasploitable + Windows ao mesmo tempo não roda em 7,3 GB. E é melhor saber
isso **antes** de baixar 15 GB de ISO. A skill mede RAM, disco, núcleos e se o VT-x
está ligado na BIOS; sem medida ela diz que não sabe — nunca "deve funcionar".

O laboratório web é o que você mesmo propôs: **empresa fictícia com setores** (RH,
financeiro, TI, diretoria), cada setor com uma falha clássica na ordem da trilha.

## O X-OSINT: você escolheu "ver a MINHA exposição"

Isso mudou o módulo inteiro, e a diferença é a única que importa: ele **não consulta
serviço externo**.

Todo site de "veja se seu e-mail vazou" recebe o e-mail que você digita. Consultar por
você seria entregar o dado a um terceiro para protegê-lo de terceiros. Então ele monta
o roteiro e você confere no site oficial.

**CPF e senha são recusados por código** — não é configuração, é `raise`. CPF é dado
sensível por lei, e senha não se testa em site nenhum.

## O professor é trilha, não aula

Você disse: *"como um jogo interativo"*. A unidade é **missão**, não aula:

```
você: "me da uma missao"
JARVIS: "Quantas vezes o corpo de `for i in range(3)` roda?"
você: "2"
JARVIS: "range(3) conta 0, 1, 2 — começa no zero e para antes do três."
```

Errar não tira XP. Jogo que pune o erro ensina a não tentar.

## Dois atalhos que eu tive de consertar

`_RE_PC_CONFIG` pegava "meu pc aguenta o laboratório?" pelo "meu pc". E "missão" é
palavra da **família** — as duas skills de missão a têm, empatavam em 1.00, e o
desempate alfabético fazia você **pedir exercício e receber correção**.

O segundo só se resolve com atalho pelo verbo: pedir (me dá, quero, próxima) ×
resultado (acertei, errei). Mesmo recurso usado em atualização desde a 0.95.15.

## Testes

`test_laboratorio` **5**, `test_professor` **8**, `test_exposicao` **6**,
`test_agente_local` **+10**. Suíte: **4505 passed**.

## O que ficou de fora, e por quê

- **Kafka, VS Code, git, DevTools**: ficaram para a próxima entrega. VS Code e git já
  têm `sistema.*` e `acoes.*` que os abrem; o que falta é a **trilha** que os usa no
  momento certo, e isso é conteúdo, não código.
- **"Ensinar hack ético"** como skill solta: não. O laboratório é onde o treino
  acontece, com alvo que você mesmo sobe e cerca de rede privada. Skill de "ensinar
  hack" sem alvo definido é a mesma coisa que arma sem alvo.
