# JARVIS 0.105.49 — editor de vídeo compatível com Android integrado

## Mudança

- O backend Android não tenta executar o FFmpeg portátil de desktop: usa `MediaExtractor` e `MediaMuxer` nativos para dividir vídeo local ou baixado do Drive em MP4.
- A prévia no Android escolhe o quadro-chave mais próximo do meio para que a segunda parte comece em um ponto reproduzível. As duas partes podem ter alguns segundos de diferença; codecs ou contêineres não aceitos pelo muxer Android são recusados sem alterar o original.
- Desktop continua usando FFmpeg para reencodar no ponto médio exato. Ambos os caminhos mantêm confirmação, `JARVIS_ACOES=1`, limite de 512 MiB e proteção contra sobrescrita.
- Atualizadas as descrições da skill e a documentação para informar diferenças de plataforma, dependências e limites reais.

## Validação

Inclui teste de integração Python simulado para garantir que a rota Android não exige FFmpeg desktop, além de contrato estático para as APIs nativas. Builds e testes automatizados são necessários antes de publicar; a remuxagem ainda precisa de ensaio em aparelho Android real com arquivos de codecs variados.
