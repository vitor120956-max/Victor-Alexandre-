# JARVIS Android 0.105.79 — conversa por voz em apps externos

## Mudanças

- Perguntas de presença como “Jarvis, você está aí?” e “você está me escutando?” recebem resposta local falada: “Estou, senhor. Às suas ordens.”
- Perguntas dirigidas ao JARVIS com o nome no começo ou no fim — por exemplo, “Jarvis, você entendeu o que eu pedi?” e “Você entendeu o que eu pedi, Jarvis?” — seguem para o chat/IA enquanto a conversa contextual com o app continua ativa.
- Respostas de interações originadas por fala e respostas de presença passam a marcar explicitamente que devem ser faladas, sem depender da preferência global de resposta por voz.
- Corrige a ponte do comando de mídia: quando o serviço Android reconhece e executa diretamente a fala, agora registra o ID da solicitação na conversa da interface antes da ação. Antes, o serviço podia gerar um UUID que o `AppContext` não conhecia e o retorno final era descartado pelo filtro de IDs — uma falha de código compatível com o silêncio relatado.
- Se um comando de mídia ficar sem conclusão por 20 segundos, a sessão encaminha uma resposta de falha ao chat e retoma a escuta, em vez de deixar só um aviso na notificação.
- Acrescentados testes de classificação das chamadas ao JARVIS e da forma “colocar música”.

## Validação e limite

A versão anterior (0.105.78) foi publicada e assinada. Nesta 0.105.79, os 697 testes web em 34 arquivos, build web/embutido e conferência do manifesto (1.057 arquivos) passaram localmente; a CI Android também passou (build de APK e simulador instrumentado Android 14). A usuária instruiu que versões para teste sejam sempre publicadas e assinadas e que todo trabalho seja registrado no Palácio de Memórias. A release assinada foi publicada em [android-v0.105.79-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.79-auto-update) pelo workflow [52652245565](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52652245565); continuidade do certificado e metadados passaram, e `android-latest` foi atualizado. O reteste físico continua pendente; CI/emulação não comprova captura, ASR/TTS ao vivo, busca nem reprodução no ReVanced.
