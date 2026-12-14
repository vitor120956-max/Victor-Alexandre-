# 0.98.2 — o QR de pareamento

**Tem, sim — e é melhor que digitar código.**

O Android desenhou assim: o PC sorteia um serviço e uma senha e mostra num QR.
Você abre no celular **Depuração sem fio → Parear dispositivo com QR code**,
aponta a câmera, e o celular **se anuncia** na rede. O JARVIS pega o endereço
**do anúncio do próprio celular** e fecha o pareamento.

Sem digitar IP. Sem digitar código. Sem endereço inventado — que foi o que
quebrou a tentativa de ontem.

## Onde está

**Máquina → aba Celular → “Gerar QR de pareamento”.**

O QR aparece na tela do PC, e é de lá que você escaneia.

Ele **não** aparece no chat de propósito: o chat mostra texto, e um QR dentro de
texto não é escaneável. Seria dar um código que não funciona.

## Atenção — isto importa

Escaneie **só** por dentro do diálogo de pareamento do Android.

O QR começa com `WIFI:` (é o formato do Android Studio). Se você apontar a
**câmera normal** ou o Google Lens, o celular entende **“entrar nesta rede”**:
derruba seu Wi-Fi e salva uma rede falsa. O aviso aparece junto do QR na tela.

## Depois de escanear

Diga no chat: **pareou?**

Eu procuro o anúncio, acho o endereço certo e fecho o pareamento. A senha fica
guardada só até isso acontecer e depois sai do disco.

## O caminho antigo continua

Se estiver no celular e não puder escanear a própria tela: use o código de seis
dígitos em *Parear com código* e diga **“pareia com o código NNNNNN”**.

## Uma coisa que fiz errado e vale contar

Escrevi o gerador de QR de memória e **errei nove vezes** — a matriz saía com
módulos fora do lugar. Um QR errado não avisa: o celular simplesmente não lê.

Só confiei quando a matriz ficou **idêntica à da biblioteca de referência** e o
PNG **decodificou de volta** para o texto original. Os testes agora exigem essas
duas provas, então isso não volta sem alguém notar.

Suíte: **4536 passed**, 8 skipped.
