# JARVIS 0.105.48 — editor local de vídeo: dividir em duas partes

## Mudança

- As skills `video.dividir` (arquivo local) e `video.drive_dividir` (ID selecionado do Google Drive) cortam vídeos em dois segmentos de mesma duração e reencodam para MP4, de modo que o ponto de corte não fique preso a um keyframe. A skill do Drive usa o OAuth já configurado e realiza download + corte numa única ação confirmada.
- Mantém o arquivo original, cria as duas saídas ao lado dele, recusa sobrescrita e oferece links para baixar as partes.
- Usa FFmpeg com argumentos montados pelo código, limite de 512 MiB, confirmação explícita e `JARVIS_ACOES=1`; baixar do Drive também exige token OAuth com leitura.
- A dependência `imageio-ffmpeg` fornece um binário portátil quando não existe FFmpeg do sistema.

## Testes e limites

Os testes cobrem prévia, confirmação, download do Drive simulado, execução FFmpeg simulada, preservação da fonte e bloqueio sem a trava. Eles não substituem um ensaio com vídeo real após instalar/atualizar o JARVIS. Esta é a primeira função de edição; não é uma timeline completa nem faz análise visual automática do conteúdo.
