# 0.103.2 — a leitura do áudio que olhava a tabela errada

Seu print (08/12, 07:51, `v0.103.1`):

> **O microfone não entregou som**
> "Durante o teste o microfone ficou em silêncio (pico 1%)"
> **No aparelho:** earpiece, speaker, bt_sco, bt_sco_hs, bt_a2dp, ble_headset,
> speaker(2), bt_a2dp_hp, bt_a2dp_spk, remote_submix, headset, headphone,
> usb_headset, ble_broadcast

## 1. O erro que o print mostrou

Essa lista "No aparelho" fez o JARVIS dizer que havia um fone. **Não havia.**

A linha `Current:` de cada fluxo do `dumpsys audio` (Android 12 em diante) é a
**tabela de volumes**: ela traz *todos* os aparelhos para os quais aquele fluxo
guarda volume, plugados ou não. A 0.103.1 leu essa linha como se fosse "o que
está ligado" — e por isso a lista veio com `headset`, `headphone`, `usb_headset`
e `bt_a2dp` num celular sem fone nenhum.

Agora a leitura só olha o que é estado de conexão: `Devices:` (o aparelho do
fluxo), `Connected devices:`, `mBluetoothName=`, `mBluetoothHeadsetDevice:`,
`mScoAudioState:` e `DeviceInfo:`.

## 2. O que o relatório mostra agora

- a conclusão, em "No aparelho";
- **as linhas que a leitura usou**, em "O que o aparelho respondeu" — a prova,
  não só a conclusão. Foi o texto cru que mostrou o defeito, então ele agora vai
  junto;
- o motivo que o navegador deu para encerrar, em português ("não ouviu fala",
  "a sessão terminou sem aviso", "o sistema não entregou áudio"…);
- o botão **Testar de novo**.

E sem asterisco nem crase: a marcação que o chat usa aparecia crua no cartão.

## 3. O "pico 1%" ainda não prova nada sozinho

A medição de 2,5 segundos roda **depois** da falha, e ninguém garante que você
estava falando naquele momento. Pico 1% pode ser:

- você não estava falando; ou
- o microfone de gravação do aparelho está mudo para os apps.

São coisas diferentes, e o relatório diz isso com todas as letras: *"Se você
estava falando, o microfone de gravação do aparelho está mudo para os apps."*

O **Testar de novo** mede por 3,5 segundos, e você fala durante a barra:

| O que acontecer | O que significa |
|---|---|
| a barra mexer e mesmo assim não sair texto | o microfone está bom; o problema é o reconhecedor de voz do Chrome (rede ou serviço de voz) |
| a barra não mexer com você falando | o microfone de gravação do aparelho está mudo para os apps |

## 4. O que não foi testado

- **Nada disso rodou no seu Galaxy A34.** Aqui foram testados o caminho do
  código e a decisão: 25 testes da rota e da leitura do aparelho, 39 da decisão
  na tela, 382 no total da tela.
- **A causa do microfone mudo continua sem prova no aparelho.** O pico 1% é um
  indício forte, mas indício não é medida no seu celular.

## 5. O que eu preciso de você

1. Atualize o JARVIS e abra no celular. O topo tem que mostrar **`v0.103.2`**.
2. Toque no microfone e fale. Se o relatório aparecer, toque em **Testar de
   novo** e fale durante a barra.
3. Me mande o print do relatório — agora com as linhas em "O que o aparelho
   respondeu".
4. Se der tempo: grave 5 segundos no **Gravador de Voz** da Samsung. Se sair
   mudo, é o microfone de baixo do aparelho (a ligação e a câmera usam os dois,
   por isso funcionam) — e a gente para de procurar no JARVIS.

## Testes

| Arquivo | Quantos | O que prova |
|---|---|---|
| `test_voz_falha.py` | 25 | a tabela de volumes (`Current:`) não vira fone; o fone de verdade continua sendo lido; as linhas da prova chegam na rota; sem leitura, a rota não inventa linhas |
| tela (web) | 382 | a decisão da falha de voz (39, +11): nada de marcação no relatório, o motivo do navegador em português, os passos sem repetição, o "Testar de novo" no caso de microfone mudo |

Skills: 380.

---

**Continua pendente da 0.102.0:** rodar o **Testar o toque** (Máquina →
Opções) e me mandar o relatório. É dele que depende o próximo passo do
mapeamento de teclas para os jogos.
