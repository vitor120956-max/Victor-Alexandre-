# JARVIS Android 0.105.32

- **Objetivo do teste:** disponibilizar ao usuário uma atualização instalável para testar os controles de mudo, a retomada explícita da fala e as ordens curtas de silêncio no Android.
- O botão de mudo interrompe a fala e os reconhecedores ativos; impede reativação automática. Tocar novamente reativa a saída de voz, mas não religa a escuta.
- Ordens curtas reconhecidas como mudo: “fique em silêncio”, “desligar”, “desligue”, “mutar”, “silenciar” e “mudo”. Na interface web, a palavra de ativação “Jarvis” continua exigida para pedidos comuns; somente as ordens de mudo são aceitas sem a palavra de ativação.
- A integração Android para mudo para o TTS, a sessão ativa do serviço de Acessibilidade e o serviço foreground de microfone. A rota de captura não foi alterada; CAMCORDER continua sendo o caminho que deve ser preservado para o fluxo de reconhecimento já validado.
- Enquanto a escuta contínua estiver ligada, falhas de rede não encerram o modo: as tentativas continuam com backoff limitado a 8 segundos. A escuta ainda depende da permissão do sistema e do suporte do reconhecedor.
- Foram ampliadas algumas formas de pedir abertura de WhatsApp, YouTube e ReVanced. Após abertura, o JARVIS oferece orientação contextual sem iniciar conteúdo por conta própria.
- **Limites desta versão:** o fluxo integral de WhatsApp que pergunta contato e mensagem e exige “sim” falado, e o fluxo de agenda com confirmação de data/hora, não foram implementados por este release. Nenhuma mensagem foi enviada e nenhum evento foi criado. Não tratar a mensagem contextual como prova de que esses fluxos já funcionam.
- Validação local: `npm run test:web` passou com 638 testes em 31 arquivos; `npm run build` passou; `git diff --check` passou. O build Android local não foi possível porque Java não está instalado neste ambiente; aguardar o workflow Android no GitHub Actions antes de liberar o teste físico.
- Ainda sem teste físico desta versão. O usuário fará os testes no aparelho após a atualização assinada. Não declarar o mudo por voz, interrupção imediata do serviço Android ou captação contínua como validados até receber esse resultado.
- Publicação estável e atualização do canal `android-latest` somente devem ser registradas como concluídas depois que o workflow assinado, a validação de certificado, a release e o asset do canal forem confirmados.
