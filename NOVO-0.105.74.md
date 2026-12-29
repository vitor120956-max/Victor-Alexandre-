# JARVIS Android 0.105.74 — anunciar opções e confirmar escuta antes do ordinal

## Evidência e diagnóstico corrigido

- A usuária esclareceu o vídeo `Screen_Recording_20261228_225026_YouTube ReVanced.mp4`: ela pediu a segunda opção, mas o JARVIS pareceu não estar ouvindo e não apresentou a lista. A prévia inline na tela do YouTube **não** significa que o JARVIS selecionou qualquer resultado; não há prova de seleção nem de reprodução iniciada pelo JARVIS.
- A gravação mostra a tela do JARVIS aguardando confirmação para abrir ReVanced e, depois, a busca visível `300 no 7`. O histórico contém a sugestão `sete dos casados`, que não deve ser confundida com resultado atual. A linha do vídeo/playlist visível não demonstra que o JARVIS anunciou uma lista ordinal.
- Causa identificada no código: `solicitarEscolhaResultado` montava títulos e instruções, mas só atualizava estado da conversa e enviava evento ao WebView em segundo plano; não lia a lista em voz alta. Também não verificava que o serviço de conversa CAMCORDER ainda estava ativo antes de deixar uma escolha ordinal pendente.

## Correção entregue

- Em lista ambígua, exige sessão de conversa ativa, anuncia localmente os títulos e ordinais com TextToSpeech offline, pausa a captura enquanto o JARVIS fala e retoma a escuta após o fim da fala.
- Se a sessão não estiver ouvindo, a voz offline não estiver disponível ou o anúncio falhar, cancela a escolha pendente sem clique, informa que nada foi selecionado e instrui a voltar ao JARVIS. O ordinal não fica armado sem que a lista tenha sido apresentada.
- A resposta ordinal relê a árvore atual da consulta ativa, não reenvia a busca e clica apenas no índice/título existente na lista acessível atual. A reprodução só é confirmada com evidência acessível do player.
- Recuperação allowlisted de fala parcial quando o ASR finaliza vazio permanece uma frente separada; esta alteração não converte texto parcial em resultado final.

## Validação e publicação estável

- Web: 680 testes/34 arquivos. Python: `server/tests/test_android_contratos.py`, 35 testes passaram. `npm run build:embutido`: 1.756 módulos, 121 chunks, 182 arquivos/2,22 MB. Manifesto conferido: 1.162 arquivos.
- Android/JUnit/build de variantes CI [52430982267](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52430982267) passou. O sandbox não tem JDK para compilação Android local.
- PR [#62](https://github.com/vitor120956-max/Victor-Alexandre-/pull/62) mesclado em `2fe170ae2f44189a1fcd6241bc6e29f7e5db3127`.
- Publicação assinada concluída pelo workflow [52431399877](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52431399877), incluindo validação da identidade/versão, continuidade do certificado, release e atualização do manifesto estável. Release [android-v0.105.74-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.74-auto-update), versionCode `105074`. APK Full 51.519.675 bytes; BankSafe 51.519.207 bytes; `android-update.json` 244 bytes. Canal `android-latest` atualizado.
- **Reteste físico ainda pendente.** A publicação torna 0.105.74 disponível pelo canal estável, mas não prova o comportamento no aparelho. Não enviar nem orientar APK debug/“JARVIS (teste)”.
