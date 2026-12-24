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
