# 0.105.1 — a voz parcial não se perde e o JARVIS responde

Os dois vídeos recentes enviados pelo Drive mostram a fala aparecendo na tela —
por exemplo, “Boa noite, Jarvis” — e, em seguida, o reconhecedor local encerrando
com erro antes do resultado final. A interface mostrava a transcrição, mas
esperava apenas o evento final; por isso descartava o texto e não enviava o
pedido.

## O que foi corrigido

- Se o serviço Android encerrar depois de entregar uma transcrição parcial, o
  JARVIS agora aproveita o último texto reconhecido e o envia uma única vez, em
  vez de apagar a fala e mostrar somente o aviso de erro.
- O microfone manual do painel e da conversa agora marca a solicitação como
  falada; a resposta do JARVIS é enviada para leitura em voz alta. Mensagens
  digitadas continuam respeitando a opção “Responder por voz”.
- Saudações como “Olá, Jarvis”, “Boa noite Jarvis” e “Boa noite, tudo bem?”
  agora caem na resposta local de saudação, em vez de serem encaminhadas como
  pedido desconhecido para as skills.
- O campo de texto da conversa não volta a preencher com uma transcrição depois
  que ela já foi enviada.

Estas correções são da interface servida pelo PC. **Não exigem baixar nem
reinstalar o APK.** Atualize/reinicie o JARVIS no PC e recarregue a tela do
aplicativo no telefone. Ainda é necessário testar esta correção no Galaxy A34;
a transcrição parcial não prova, por si só, que o serviço Android consumiu a
rota física `CAMCORDER`, e a saída de voz depende do suporte de fala do aparelho.
