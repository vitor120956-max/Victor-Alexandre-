# JARVIS Android 0.105.27

- Mantém o reconhecimento de voz local/offline em português do Brasil e a escuta contínua até o usuário parar.
- A tela inicial passa a deixar o serviço Android `SpeechRecognizer` gerenciar diretamente o microfone, removendo o `AudioRecord` paralelo e o pipe de áudio que o serviço poderia ignorar.
- Mostra o nível reportado pelo reconhecedor e diferencia áudio reportado de texto transcrito; silêncio/timeouts recuperáveis reiniciam a escuta enquanto ela estiver ativa.
- Um comando só é encaminhado depois de uma transcrição final; texto parcial não executa ações.
- Não há fallback para reconhecimento de voz online.
- Testes automatizados e builds confirmam compilação; o reconhecimento real no Galaxy A34 ainda depende de validação física e não é declarado confirmado.
