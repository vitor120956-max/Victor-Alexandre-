# Downloads de vídeo e cookies locais

## Pedido

O usuário pediu que o JARVIS possa baixar mídia, usar cookies/fazer login e instalar/baixar o próprio `yt-dlp`.

## Implementação

- O JARVIS ganha a skill `video.baixar`, distinta de `/watch`. `/watch` permanece captions-first e não baixa mídia nem usa cookies.
- `video.baixar` exige confirmação explícita, aceita uma URL HTTPS dos hosts públicos permitidos pelo módulo de vídeo, baixa apenas um arquivo por chamada e grava em `videos/` dentro da área de arquivos do JARVIS. Limite configurado: 512 MiB. O resultado mostra tamanho, SHA-256 e URL interna de download; os tipos de mídia aceitos na rota incluem MP4, MKV, WebM, MOV, M4V, MP3, M4A, Opus, Ogg e WAV.
- A dependência `yt-dlp` foi adicionada a `requirements.txt` e será instalada junto com as dependências normais do JARVIS. Para uma instalação já existente, atualizar/instalar as dependências ou usar a skill existente `sistema.instalar` com `pacote="pip:yt-dlp"`, após habilitar as proteções de instalação do host. Não instalar pacotes automaticamente durante a inicialização do servidor.
- Autenticação opcional: o usuário entra manualmente na conta no navegador instalado **no host do backend** e seleciona o navegador/perfil ao pedir o download. A implementação usa `--cookies-from-browser` apenas naquele download; não aceita senha no chat, não grava cookie em arquivo, não devolve cookie nem o registra em logs. Navegadores aceitos: Chrome, Chromium, Edge, Firefox, Brave, Opera e Vivaldi.
- `video.watch` e `/watch` continuam sem cookies. Não usar cookies do app ReVanced/WhatsApp ou cookies do telefone por meio da ponte de compartilhamento.
- O código não desativa verificações TLS, não usa configuração externa do yt-dlp, não baixa playlists e não tenta contornar DRM, paywall, bloqueio de acesso ou conteúdo sem permissão. A URL é reduzida a identificadores públicos `v`/`video_id` antes de passar ao yt-dlp, removendo tracking e possíveis tokens na query.

## Validação necessária

Os testes automatizados simulam o processo do `yt-dlp`; eles não fazem login nem acessam plataformas reais. O ambiente de teste não usa cookies pessoais e não testa a execução autenticada. O usuário deve confirmar que o `yt-dlp` está instalado na máquina do backend, entrar no navegador local escolhido e experimentar um vídeo ao qual sua conta tenha acesso. A disponibilidade depende do site e das limitações do próprio `yt-dlp`.


## Editor local: dividir um vídeo

As skills `video.dividir` e `video.drive_dividir` dividem um arquivo local ou um vídeo escolhido no Google Drive em duas partes. No desktop, o FFmpeg reencoda no ponto médio exato. No Android integrado, o app usa `MediaExtractor`/`MediaMuxer` do sistema, sem depender de um binário FFmpeg de desktop: o corte usa o quadro-chave mais próximo do meio, então as durações podem diferir alguns segundos. O Android suporta somente os formatos/codecs de entrada que o decodificador e muxer do próprio sistema aceitam em MP4; se não forem compatíveis, a ação explica o motivo e preserva o original. `video.drive_dividir` usa o `id` que `google.listar` mostra na lista do Drive e faz download do arquivo selecionado com o OAuth já configurado no JARVIS; não precisa copiar o arquivo manualmente. A prévia informa a duração, o ponto de corte previsto e os dois nomes de saída. Ambas só gravam depois de confirmação explícita e com `JARVIS_ACOES=1`. O arquivo original não é alterado, e saídas já existentes nunca são sobrescritas.

- Exemplos: **“Divida `videos/gravacao.mp4` em duas partes iguais.”** ou **“Baixe e divida `gravacao.mp4` do Google Drive.”** O JARVIS localiza por nome exato (ou pode receber o ID da lista `google.listar`).
- Saídas: `videos/gravacao_parte_1.mp4` e `videos/gravacao_parte_2.mp4`, com links de download na resposta.
- Formatos de entrada: MP4, MOV, MKV, WebM, AVI, M4V, 3GP, MPEG e TS; limite de 512 MiB; mínimo de 2 segundos.
- No desktop, o JARVIS reencoda em MP4 no ponto médio com FFmpeg (do sistema ou fornecido por `imageio-ffmpeg`). No Android, remuxa as faixas diretamente via APIs multimídia nativas, sem instalar FFmpeg, e escolhe um quadro-chave próximo ao meio para manter a segunda parte reproduzível. As partes Android podem ter durações ligeiramente diferentes; codecs não aceitos pelo `MediaMuxer` são recusados com segurança.
- O editor atua em arquivos dentro da área do JARVIS. O fluxo existente `video.baixar` atende plataformas públicas permitidas; a nova `video.drive_dividir` baixa um arquivo selecionado do Google Drive e já o divide, com o token OAuth de leitura do Drive.

As duas skills exigem confirmação e `JARVIS_ACOES=1`; a operação do Drive também precisa de `JARVIS_GOOGLE_TOKEN` com escopo de leitura. A confirmação impede gravação acidental; o limite e a execução por argumentos fixos impedem o uso de shell arbitrário. O teste automatizado simula o processo FFmpeg; uma validação com arquivo real ainda deve ser feita no ambiente instalado.
