# 0.95.11 — "o roteador bloqueia todos?" e a senha dele

Duas perguntas na sua mensagem, e as duas merecem resposta de máquina — não de
achismo:

> *"o roteador bloquea todos? e se eu pegar o usuario e senha no roteador e passar
> ate para o caso de eu pedir para q ele melhore minha internet ou verificar
> dispositivos indesejaveis"*

## 1. Não, o roteador não bloqueia "todos"

Ele pode bloquear **uma coisa específica**, e a 0.95.10 só sabia disso quando dava
errado. Agora mede antes: `sem_fio.mdns_funciona()` roda `adb mdns check` e responde
uma de três coisas.

| Resultado | O que significa |
|---|---|
| `funciona: true` | O anúncio na rede está de pé. Se o celular não aparece, o problema é o aparelho, não o roteador. |
| `funciona: false` | Algo está filtrando. As três causas vêm em ordem: firewall do Windows (5353/UDP), isolamento de clientes do roteador, rede de visitante. |
| `None` | O seu `adb` é antigo e nem tem o subcomando. **Ferramenta velha não é prova de rede bloqueada** — e o JARVIS não vai culpar o roteador por isso. |

O firewall é o suspeito número um no seu PC, e tem um detalhe que engana muita
gente: no Windows, a mesma regra libera na rede **privada** e bloqueia na rede
**pública**. Se o Windows perguntou "quer que este PC seja detectável?" e você
disse não, o mDNS morre aí — sem o roteador ter culpa nenhuma.

**E o caminho que não depende de nada disso** continua de pé: ler o endereço na tela
do celular e conectar por ele.

```
celular.sem-fio  acao: "conectar"  endereco: "192.168.15.22:38625"
```

## 2. A senha do roteador não é necessária para o que você pediu

"Verificar dispositivos indesejáveis" é **leitura**, e leitura não precisa de senha.
Entrou `casa.py`, com a skill `casa.rede`:

```python
casa.avaliar(conhecidos=["192.168.15.22", "A4:50:46:..."])
```

Ele lê a tabela ARP do PC, traduz o OUI em fabricante (Samsung, Apple, Intel, Xiaomi,
Motorola, LG, Sony, Microsoft, TP-Link, Espressif, Tuya, Amazon, Google, Raspberry),
chuta o tipo pelo nome de host e cruza com os aparelhos que você declara seus. O que
sobra é o que merece olhada.

**O que ele não faz, de propósito:** acusar intruso por engano. Celular com
"endereço MAC aleatório" (privacidade de Wi-Fi do iOS e do Android) tem um bit
marcado no MAC que parece suspeito e é rotina. O teste cobra isso explicitamente.
Sem lista de conhecidos, o módulo diz que **não dá para afirmar** — em vez de
apontar o seu próprio celular como invasor.

## 3. Por que eu não guardo usuário e senha do roteador

A oferta é legítima, e a resposta não é "não quero" — é "não desse jeito":

- o `.env` é **texto puro**; qualquer skill que rodar no JARVIS consegue ler;
- ele entra no **backup do pendrive**, então a senha sairia de casa junto com os logs;
- uma senha de roteador é a chave de **tudo** na sua casa, não só do Wi-Fi.

`casa.sobre_a_senha()` deixa isso escrito no próprio código, para a decisão não se
perder: o que a senha compraria (ver aparelho **desligado** na lista DHCP, trocar
canal, bloquear aparelho, ver o nome que o roteador deu) está listado junto do que
não compraria.

Se você insistir, o caminho existe e é outro projeto: **token de uso único**, pedido
na hora, usado uma vez, nunca gravado em disco. Me diga e eu abro como projeto
separado — não misturado com os scanners.

## Números

- `server/casa.py` (novo) — `classificar()`, `_mac_aleatorio()`, `avaliar()`,
  `sobre_a_senha()`, `em_texto()`;
- `server/tests/test_casa.py` (**10**) — inclui "MAC aleatório não é intruso" e
  "sem conhecidos não acusa";
- `server/tests/test_sem_fio.py` (**21**, +3) — `mdns_funciona()` nos três estados;
- skill `casa.rede` (**363** no registro);
- suíte: **4409 passed**, 7 skipped, com as mesmas 6 falhas de ambiente de sempre
  (pendrive, modo dono, varredura — dependem da máquina, não do código).
