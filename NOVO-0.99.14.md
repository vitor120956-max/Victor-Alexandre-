# 0.99.14 — o túnel foi ligado na porta do `adb`

Suas três imagens mostram o problema inteiro, e os três defeitos são meus.

## O que você viu

- Celular em **`localhost:5555`** → `ERR_EMPTY_RESPONSE`
- PC dizendo **"Abra no celular: http://localhost:5555"**
- **"Há mais de uma conexão com o aparelho"** com dois botões Espelhar

## 1. A porta errada — a causa de tudo

O campo `porta` da skill tem padrão **5555**, que é a porta do `adb tcpip`. Eu
escrevi:

```python
porta=data.porta or 8000
```

**`5555 or 8000` é `5555`.** O `or` só cai no padrão quando o valor é vazio — e
ele nunca é, porque tem default. Então o túnel mapeou `5555 → 5555`, o celular
abriu a porta em que o **`adbd`** atende, e o navegador recebeu uma resposta vazia.

`ERR_EMPTY_RESPONSE` é literalmente isso: alguém atendeu e não disse nada. Você
falou com o servidor de depuração do Android, não com o JARVIS.

Agora 5555 é lido como "não disse" e vale a porta do JARVIS: **`localhost:8000`**.

## 2. O mesmo aparelho contado duas vezes

`192.168.15.22:35469` **e** `adb-RXCW400ZV3F-nuFml5...` — é o mesmo A34, visto
pelo IP e pelo nome de rede. A tela oferecia Espelhar nos dois, e o programa
recusava os dois com *"rode desconectar e descobrir"*.

Isso é te mandar resolver o que o programa sabe resolver. O `adb` informa
`model` e `device` de cada conexão, e são iguais nos dois: **é o mesmo aparelho**.
Agora ele reconhece, escolhe a conexão por IP (que sobrevive ao serviço de rede
cair) e espelha. A recusa fica só para aparelhos **diferentes** de verdade.

## 3. Túnel antigo acumulando

Cada tentativa empilhava um mapeamento. Depois de testar duas versões, o aparelho
tinha `5555` e `8000` ao mesmo tempo. Agora limpa antes de refazer.

---

## O que fazer

1. **Rode `atualizar.bat`** (a 0.99.13 já corrigiu o delta, deve ser rápido agora)
2. Abra o JARVIS, vá em **Máquina → Celular**
3. **Procurar** → **Conectar**
4. Clique em **"Abrir no celular (com voz)"**
5. No celular, abra **`http://localhost:8000`**

> Se o seu navegador tiver o endereço antigo salvo, digite de novo — `localhost:5555`
> continua na barra e vai falhar igual.

6. Toque no microfone e fale.

**Sobre o espelhamento:** com as duas conexões, ele agora escolhe sozinho em vez de
recusar. A janela deve abrir.

---

## O padrão que se repetiu

Nas três correções, o programa **já tinha a informação e não usava**: sabia a porta
do JARVIS e usou outra; sabia que era o mesmo aparelho e te pediu para decidir;
sabia dos mapeamentos velhos e deixou lá. Você pagou com três telas de erro.

**Números:** 4646 passed, 6 falhas de ambiente. Manifesto 738 @ 0.99.14.
