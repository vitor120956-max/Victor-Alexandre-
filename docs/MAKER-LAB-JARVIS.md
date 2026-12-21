# JARVIS Maker Lab — protótipo inicial

## O que foi preparado

- A rota **Maker Lab** (`/maker`) traz um rosto de robô simulado, controles de expressão/luz/servo demonstrativos e uma oficina que pede à IA rascunhos de páginas HTML ou firmware ESP32.
- A página HTML gerada aparece num `iframe` isolado, com política de conteúdo que bloqueia rede, formulários, fontes externas e recursos remotos. O usuário pode baixar o arquivo; o JARVIS não o publica nem executa no computador.
- O firmware é apenas texto para revisão. Não é compilado, carregado ou executado pela tela.
- A simulação não envia comandos por Wi-Fi, Bluetooth ou USB. Controle físico precisa de placa, firmware revisado e uma ponte de dispositivo, ainda não incluída.

## O que aparece no vídeo

Nos quadros analisados aparecem um protótipo de bancada com display OLED que mostra olhos, luzes, buzzer e um microservo; o notebook alterna entre WhatsApp, VS Code e uma página no navegador. Não dá para confirmar só pelos quadros se há uma integração direta do WhatsApp com a placa. O Maker Lab começa pelas duas partes que conseguimos preparar sem inventar essa integração: geração de página e simulação do robô.

## Kit inicial recomendado

- ESP32 DevKit V1 (lógica de 3,3 V; versão e layout dos pinos variam entre placas).
- OLED SSD1306 I²C 128×64, normalmente no endereço `0x3C`.
- LEDs de baixa corrente, cada um com resistor de 220–330 Ω.
- Buzzer ativo compatível com 3,3 V; use transistor se o componente exigir mais corrente/tensão.
- Microservo SG90 e fonte regulada de 5 V dimensionada para o servo.
- Protoboard, jumpers, cabo USB de dados e uma alimentação estável.

Rascunho de pinos para o perfil que o gerador usa: OLED SDA 21 / SCL 22, servo sinal GPIO 18, buzzer GPIO 25 e LED integrado da placa. **Confirme o pinout da placa e dos módulos comprados antes de ligar.** Alimente o servo pela fonte de 5 V, una o GND dessa fonte ao GND do ESP32 e nunca ligue o servo ao pino de 3,3 V. Desconecte a alimentação antes de alterar os fios.

## Etapas para chegar ao protótipo físico

1. Adquirir a placa e os componentes; conferir modelos e tensões.
2. Montar primeiro só o display e um LED, testando cada ligação separadamente.
3. Revisar o firmware gerado; compilar manualmente no Arduino IDE/PlatformIO e carregar somente após conferir o código e os pinos.
4. Calibrar o servo sem mecanismo preso e adicionar buzzer/LEDs.
5. Definir uma ponte autenticada e restrita à rede local para receber comandos tipados do JARVIS; não expor uma porta do ESP32 à internet e nunca aceitar código arbitrário pela rede.
6. Só então implementar e testar o envio de comandos do app/servidor para a placa.

A integração física e o comportamento mostrado no vídeo ainda **não foram testados**. O rascunho da tela pode usar IA externa conforme o provedor configurado no JARVIS; ele não é uma validação elétrica nem garante que um firmware compilará na placa escolhida.
