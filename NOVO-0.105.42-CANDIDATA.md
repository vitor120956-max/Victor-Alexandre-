# Candidata 0.105.42 — captions públicos com yt-dlp opcional

> **Complementada por pedido posterior:** o usuário autorizou download de mídia e uso opt-in de cookies locais. Consulte [`docs/VIDEO-BAIXAR.md`](docs/VIDEO-BAIXAR.md); o comportamento novo fica em `video.baixar` e não altera o modo de leitura `/watch`.

## Pedido registrado

Comparar as capacidades citadas pelo usuário com o JARVIS, acrescentar o que faltasse com revisão, documentar tudo e deixar pendentes os testes no aparelho para abrir música no YouTube ReVanced e enviar mensagem no WhatsApp por voz.

## Alterações da candidata

O pedido `/watch v0.1.3` foi registrado, mas não há bump de versão oficial nesta candidata. “Super Fast THROUGHPUT” também foi registrado; sem definir a fonte/implementação de throughput e métrica de aceite, nenhuma alegação ou otimização desse nome foi publicada.

- A skill `video.watch` continua rápida e captions-first. Mantém o caminho nativo de YouTube e agora pode usar `yt-dlp` **opcional** para buscar somente legendas públicas em YouTube, TikTok, Vimeo, X, Instagram, Facebook e Twitch.
- O fallback usa allowlist HTTPS, `argv` sem shell, ignora arquivos de configuração do yt-dlp, não usa cookies ou login, não baixa vídeo/áudio, não executa ASR e limpa arquivos temporários. Recusa domínios fora da lista, credenciais na URL e portas não padrão; remove query de tracking/autenticação e fragmentos, mantendo apenas `v`/`video_id` públicos. Falha de legenda ou bloqueio é informado sem tentar contornar controles do site.
- A ficha `.agents/skills/watch/SKILL.md`, o inventário de skills e os contratos de contagem foram atualizados. A comparação integral dos demais projetos candidatos e as decisões de não integrar cada app estão em [`docs/REVISAO-REPOSITORIOS-CANDIDATOS.md`](docs/REVISAO-REPOSITORIOS-CANDIDATOS.md).

## Verificações

- Revisão inicial: 74 testes direcionados passaram. Complemento para download de mídia: 1.685 testes direcionados em 24 módulos passaram; inclui rotas com confirmação, link de download, seleção de navegador em mock e contagens atualizadas para 385 skills.
- Inventário verificado e `git diff --check` aprovado.
- Não foi possível testar acesso real a TikTok: o yt-dlp não está instalado neste sandbox. A instalação na máquina do JARVIS é manual e opcional.

## Bloqueios antes de publicar

Esta é uma candidata no branch; **não é um release assinado nem um APK pronto**. Não alterei versão Android nem código de controle por voz. A API de preview precisa reiniciar para carregar o novo catálogo. O usuário ainda fará os testes físicos de abrir música no ReVanced e enviar mensagem por voz no WhatsApp; não publicar como validado antes do resultado desses testes. A suíte Python inteira não terminou em 180 segundos numa tentativa anterior; só os testes direcionados acima foram confirmados nesta candidata.
