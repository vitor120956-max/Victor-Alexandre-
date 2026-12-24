# Candidata original 0.105.42 — captions públicos com yt-dlp opcional (histórico)

> Este arquivo registra o checkpoint candidato anterior ao fechamento da release. Foi supersedido pela nota final [`NOVO-0.105.42.md`](NOVO-0.105.42.md): a versão estável assinada foi publicada e o canal `android-latest` atualizado. Os limites de teste físico descritos abaixo continuam válidos.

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

## Estado naquele checkpoint pré-publicação

Naquele ponto, ainda não havia release assinado, a API de preview precisava reiniciar, e a tentativa ampla de pytest havia excedido 180 segundos; isso era estado histórico, não conclusão da versão final. Depois, a suíte Python completa passou, o produto foi versionado como 0.105.42, o build Android passou e a release assinada foi publicada. Ver testes e links atuais em [`NOVO-0.105.42.md`](NOVO-0.105.42.md). Os testes físicos do usuário para abrir/reproduzir música no ReVanced e enviar mensagem por voz no WhatsApp continuam pendentes e não devem ser tratados como validados.
