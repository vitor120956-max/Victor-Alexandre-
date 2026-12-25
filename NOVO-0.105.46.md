# JARVIS 0.105.46 — evita autoescuta do TTS na conversa Android

## Motivo

Os testes físicos registrados anteriormente confirmaram a abertura de app após confirmação falada, mas ainda não comprovaram que uma ordem seguinte seja reconhecida/resolvida enquanto YouTube/ReVanced permanece em primeiro plano. A revisão de código mostrou que a captura foreground podia reiniciar enquanto o TTS falava, além de a interface não esperar explicitamente o TTS acabar antes de solicitar a próxima tentativa. Isso podia fazer o reconhecedor ouvir a própria resposta do JARVIS. É uma hipótese técnica corrigida no fluxo; só teste físico confirmará que essa era a causa da falha observada.

## Mudanças

- `JarvisListeningService`: ao iniciar fala do JARVIS numa conversa ativa, pausa/cancela a tentativa CAMCORDER e impede reinícios enquanto o TTS fala; ao concluir ou interromper a fala, permite retomada controlada. A notificação/status distingue “JARVIS falando · microfone pausado” de “Retomando a escuta”.
- `NativeVoiceBridge`: liga o ciclo do serviço ao ciclo de TTS e ignora callbacks antigos de fala quando um TTS novo começou ou a fala foi interrompida, evitando que callback atrasado retome a captura no meio de uma resposta nova.
- `ChatPanel`: não inicia/reinicia reconhecimento de conversa durante TTS. CAMCORDER e reconhecimento local foram preservados; não há fallback de nuvem nem gravação de áudio.
- `server/tests/test_android_contratos.py`: regressão de contrato para pausa/retomada, invalidação de callbacks antigos e gate UI durante TTS.
- README Android detalha o teste físico proposto: abrir ReVanced com confirmação, aguardar a fala/status, dar ordem curta com app ainda em primeiro plano, observar a resposta e interromper explicitamente.

## Limites e validação

Esta mudança é uma correção de sincronização no código, não confirmação de que a transcrição/ordem funciona em aparelho real. Acesso ao microfone ainda depende de `RECORD_AUDIO`, Android 13+, serviço offline instalado e política de energia do fabricante; a escuta permanece visível na notificação e pode ser interrompida pelo Android. O serviço segue escutando só após ação/consentimento do usuário e pode ser parado pela notificação ou por “Jarvis pare”.

- Testes web, contratos Python/Android, build embutido e verificações de manifesto/inventário serão registrados após execução.
- Build Android Debug Full/BankSafe será validado no GitHub Actions.
- **Pendente:** reteste físico no Galaxy A34 com ReVanced em primeiro plano. O usuário deve informar o que a notificação exibiu e se a ordem curta foi respondida. Não declarar voz ao vivo corrigida até esse relato.