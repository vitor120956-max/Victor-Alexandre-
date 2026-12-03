# 0.99.15 — a tela não apagou "do nada": fui eu

Seu log entregou o culpado. Estava escrito na resposta do espelhamento:

```
scrcpy.exe -s 192.168.15.22:34333 --turn-screen-off --stay-awake
```

## `--turn-screen-off` significa "apague a tela"

A documentação do scrcpy: *"turn the device screen off while mirroring"*.

Não é efeito colateral. Não é bug do aparelho. **É a flag fazendo o que promete**,
e ela está no comando desde a versão 0.95.18.

E o contexto não podia ser pior: seu celular tem **toque fantasma**, e apagar a
tela é exatamente o que você faz para o fantasma parar. O programa passou a fazer
isso sozinho, sem você pedir. Da sua cadeira, o celular apagou *do nada*. Da
minha, eu tinha mandado apagar.

## Por que a janela fechou quando você desbloqueou

Tela apagada → o `adbd` encerra a sessão sem fio por economia → o `scrcpy` perde a
conexão → **fecha a janela**.

Você desbloqueou e a janela sumiu no mesmo segundo. Não é coincidência: é a
consequência direta.

## O `--stay-awake` nunca ajudou ali

Na 0.95.18 tentei consertar com `--stay-awake`. A documentação do scrcpy diz, com
todas as letras:

> *"If the device is not plugged in (i.e. only connected over TCP/IP), `--stay-awake`
> has no effect (this is the Android behavior)."*

Você está em Wi-Fi. **A flag não fazia nada** — e o comentário no código, escrito
por mim, afirmava que fazia. Consertar com uma flag inerte é pior que não
consertar: dá a impressão de que o problema foi resolvido.

## O que mudou

- **Padrão: não mexer no painel.** Na função, no modelo e na tela — em três
  lugares ela mandava `true`.
- **Em Wi-Fi:** entram `--keep-active` (sinaliza atividade de tempos em tempos) e
  `stay_on_while_plugged_in=7` no aparelho (aceita carga sem fio, sem root) — o
  mesmo ajuste de *Opções do desenvolvedor → Manter tela ativa*.
- **Por cabo:** `--stay-awake`, que ali funciona de verdade.
- **Se você pedir** a tela apagada, ele faz — e avisa o preço antes.

## Os testes aprovavam o defeito

Três testes exigiam `--turn-screen-off` no comando e `--stay-awake` em Wi-Fi. Eles
passavam havia versões, com selo de aprovado, **certificando o comportamento que
te machucou**.

Um teste que congela a decisão errada é pior que teste nenhum: ele impede a
correção. Os três foram reescritos para o contrato certo.

---

## O que fazer

1. `atualizar.bat`
2. **Máquina → Celular → Espelhar**

Agora **sua tela não apaga**. Ela fica acesa e o aparelho fica acordado.

> Se ainda quiser apagar a tela (economia), o JARVIS faz — mas em Wi-Fi isso
> derruba a conexão e a janela fechará. É a mesma coisa que você já viu, agora
> com aviso antes.

**Números:** 4651 passed, 6 falhas de ambiente. Manifesto 739 @ 0.99.15.
