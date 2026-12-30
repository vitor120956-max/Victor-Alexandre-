# JARVIS Android 0.105.80 — recuperação limitada de pedido musical após no-match

## Mudanças

- Na conversa contextual em estado **Mídia**, o JARVIS guarda um parcial que contém um pedido completo e explícito no formato “colocar/coloque/coloca/botar/bota/bote [uma] música [de] X”.
- Se o reconhecedor offline encerra com resultado vazio (`no-match`/`recognizer-7`), a consulta allowlisted pode seguir ao fluxo existente de busca e receber o retorno falado normal. O parcial continua sendo diagnóstico/candidato, não é apresentado como resultado final do ASR.
- O gate não se aplica a conversas WhatsApp, perguntas gerais, outros comandos, consulta incompleta, `recognizer-8`, timeouts nem falhas fatais. Parciais fora dessa rota continuam sem execução.
- A tela de conversa só ativa essa recuperação quando a fase da conversa Android é `midia`; a mesma captura usada no WhatsApp não ganha essa permissão.
- Adicionados testes para exemplos “colocar música J Vila”, “colocar música de J Vila”, “botar uma música Set dos Casados”, casos incompletos, pergunta geral, outro comando e códigos de erro.

## Diagnóstico que motivou a mudança

O relatório opt-in de 2026-12-30 mostrou parciais coerentes nas tentativas T03–T06 e `onEndOfSpeech`, mas ASR final vazio/no-match; o callback chegou à WebView como `parcial_preservado_sem_envio`. Logo, a fala não alcançou interpretação/rota de mídia nessas tentativas.

A gravação Drive de 44,745 s foi revisada visualmente: nos primeiros segundos mostra a tela do JARVIS; por volta de 16 s mostra um vídeo no YouTube/ReVanced com título “SET RESENHA FIM DE ANO - MC Jvila, MC Poze…”, e depois recomendações/mini-player com a mensagem “Vídeo pausado. Quer continuar assistindo? Sim”. A gravação não mostra resposta do JARVIS e não prova que a reprodução foi iniciada pela ordem de voz; o áudio não foi transcrito. A leitura local temporária do vídeo foi removida após análise.

## Validação e limite

- **Passou localmente:** 708 testes web em 34 arquivos; `npm run build`; `npm run build:embutido` (182 assets, 2,22 MB); 38 contratos Android; 3 testes direcionados do manifesto; `git diff --check`; manifesto conferido em 1.175 arquivos.
- **API/Python:** a suíte completa não terminou com verde neste ambiente e foi interrompida após várias falhas. O primeiro teste isolado com `-x`, `test_rota_de_estado_responde_sem_trava`, esperava `ligado=false`, recebeu `true`; o app reportou modo host e token em `storage/host-token.txt`. Isso é anterior/fora dos arquivos de recuperação de fala, mas a suíte Python completa permanece sem validação.
- **CI Android:** build APK/JUnit + simulador instrumentado Android 14 passaram no [workflow 52664841054](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52664841054).
- **Publicação:** releases assinadas passaram metadados e continuidade do certificado no [workflow 52665395039](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52665395039); `android-latest` foi atualizado. [Release 0.105.80](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.80-auto-update) · [APK completo](https://github.com/vitor120956-max/Victor-Alexandre-/releases/download/android-v0.105.80-auto-update/jarvis-android.apk) · [APK BankSafe](https://github.com/vitor120956-max/Victor-Alexandre-/releases/download/android-v0.105.80-auto-update/jarvis-android-banksafe.apk).
- **Ainda pendente:** reteste físico. CI/emulador pode testar compilação, contrato e simulação, mas não comprova ASR/TTS reais, busca ou reprodução no ReVanced. Não declarar correção no aparelho até novo teste físico.
