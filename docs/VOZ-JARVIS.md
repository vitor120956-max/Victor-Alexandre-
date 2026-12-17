# Perfil vocal do JARVIS

## Perfil original

Em Configurações → Voz e respostas, o perfil **Calmo e observador** aplica uma redução moderada de velocidade e tom ao mecanismo de síntese que já está disponível no aparelho. **Neutro** não aplica essa modulação. O controle de velocidade continua ajustável e “Testar a voz” usa o perfil escolhido.

O perfil não é uma cópia, clone, imitação biométrica nem promessa de reproduzir Simon Baker ou Patrick Jane. Ele ajusta apenas parâmetros genéricos de prosódia; idioma, timbre e qualidade dependem da voz PT-BR instalada no navegador ou no mecanismo Android. Em alguns dispositivos, o mecanismo pode ignorar ou limitar o tom.

## Pedido de licença

`docs/RASCUNHO-LICENCA-VOZ.md` contém modelos em português e inglês para consultar os canais oficiais do artista/representantes e, se necessário, os titulares da série. O pedido não foi enviado. Não use gravações públicas para treinar uma voz sem autorização escrita que cubra explicitamente essa finalidade. Uma futura integração de uma voz externa deve respeitar a licença, privacidade, requisitos de atribuição e condições de exclusão aplicáveis.

## Privacidade e validação

O app delega a fala ao Web Speech no navegador comum ou ao `TextToSpeech` do Android no wrapper; não chama um serviço de voz próprio nem envia áudio ao JARVIS. O processamento local ou em nuvem depende do mecanismo/voz instalado e de suas configurações. APKs existentes continuam compatíveis: os antigos recebem a nova velocidade, mas só aplicam o tom quando forem atualizados por uma release Android própria. Os testes automatizados verificam que os parâmetros de tom e velocidade chegam aos caminhos web e Android novo; a compilação Android ainda requer um ambiente com Java/Android SDK e teste no aparelho.
