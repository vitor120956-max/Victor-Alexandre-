# JARVIS Android 0.105.74 — anunciar opções e confirmar escuta antes do ordinal

## Evidência e correção do diagnóstico

- A usuária esclareceu o vídeo `Screen_Recording_20261228_225026_YouTube ReVanced.mp4`: ela pediu a segunda opção, mas o JARVIS pareceu não estar ouvindo e não apresentou a lista. A prévia inline na tela do YouTube **não** significa que o JARVIS selecionou qualquer resultado; não há prova de seleção nem de reprodução iniciada pelo JARVIS.
- A gravação mostra a tela do JARVIS aguardando confirmação para abrir ReVanced e, depois, a busca visível `300 no 7`. O histórico contém a sugestão `sete dos casados`, que não deve ser confundida com resultado atual. A linha do vídeo/playlist visível não demonstra que o JARVIS anunciou uma lista ordinal.
- Causa identificada no fluxo atual: `solicitarEscolhaResultado` montava títulos e instruções, mas só atualizava estado da conversa e enviava evento ao WebView em segundo plano; não lia a lista em voz alta. Também não verificava que o serviço de conversa CAMCORDER ainda estava ativo antes de deixar uma escolha ordinal pendente.

## Alteração candidata

- Em lista ambígua, exige sessão de conversa ativa, anuncia localmente os títulos e ordinais com TextToSpeech offline, pausa a captura enquanto o JARVIS fala e retoma a escuta após o fim da fala.
- Se a sessão não estiver ouvindo, a voz offline não estiver disponível ou o anúncio falhar, cancela a escolha pendente sem clique, informa que nada foi selecionado e instrui a voltar ao JARVIS. O ordinal não fica armado sem que a lista tenha sido apresentada.
- A resposta ordinal continua a reler a árvore atual da consulta ativa, não reenvia a busca e clica apenas no índice/título que existe na lista acessível atual. A confirmação de reprodução segue exigindo evidência acessível do player.
- Recuperação allowlisted de fala parcial quando o ASR finaliza vazio continua sendo uma frente separada; esta alteração não converte texto parcial em resultado final.

## Validação

- `server/tests/test_android_contratos.py` — passou localmente após acrescentar contrato de anúncio/escuta e cancelamento seguro.
- Compilação JUnit/Android local não executada: o sandbox não tem `java`/JDK. Requer CI Android antes de qualquer publicação estável.
- Canal estável atual: 0.105.73. Não sugerir APK debug nem “JARVIS (teste)”; não houve reteste físico da 0.105.74.
