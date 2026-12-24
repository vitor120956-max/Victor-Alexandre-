# JARVIS 0.105.42 — catálogo de projetos, vídeo, ponte de navegador e voz Android

## Escopo publicado

Esta versão consolida as alterações acumuladas desde a publicação 0.105.41. Inclui as fichas dos repositórios solicitados, ferramentas de leitura/download de vídeo, compartilhamento deliberado de páginas para o JARVIS e correções delimitadas no fluxo de mídia/voz Android. Não significa que os projetos externos foram instalados, que as ações Android foram testadas no aparelho ou que o reconhecimento em segundo plano foi comprovado.

## Catálogo de projetos externos

A skill `sistema.ferramenta-externa` agora inclui fichas pesquisáveis para FreeCAD, KDE Kdenlive, PeerTube, Focalboard, Karakeep, OpenCut, Ollama, ComfyUI, CrewAI e Transformers. n8n já existia e foi mantido sem duplicação. Cada ficha documenta finalidade, fonte/repositório canônico, requisitos preliminares, compatibilidade/instalação e licença consultada. As fichas são orientação, não instalação nem auditoria jurídica/segurança.

Licenças registradas: FreeCAD LGPL-2.1; Kdenlive GPL-3.0; PeerTube AGPL-3.0; Karakeep AGPL-3.0; OpenCut MIT; Ollama MIT; ComfyUI GPL-3.0; CrewAI MIT; Transformers Apache-2.0. Focalboard tem termos distintos para código-fonte (AGPLv3 ou comercial) e builds oficiais; n8n usa Sustainable Use License e arquivos Enterprise sob termos separados. Pesos, plugins, codecs e modelos podem ter termos adicionais. Ollama existente significa suporte a endpoint/protocolo, não servidor instalado no host.

A triagem e as decisões para não importar projetos inteiros estão em [`docs/REVISAO-REPOSITORIOS-CANDIDATOS.md`](docs/REVISAO-REPOSITORIOS-CANDIDATOS.md); o catálogo de skills está em [`docs/INVENTARIO-SKILLS.md`](docs/INVENTARIO-SKILLS.md).

## Vídeo e downloads

- `video.watch` continua captions-first e usa `yt-dlp` como fallback opcional somente para legendas públicas nos domínios permitidos. Sem login/cookies, sem baixar vídeo ou áudio, sem ASR e sem tentar contornar bloqueios.
- `video.baixar` é ferramenta separada: pede confirmação antes de baixar, impõe limite de 512 MiB, salva na área de vídeos e fornece link. A sessão de navegador é opcional e lida somente do navegador local do host escolhido pelo usuário; o JARVIS não pede senha, não armazena cookies e não reutiliza sessão do Android/ReVanced. Limites/avisos: [`docs/VIDEO-BAIXAR.md`](docs/VIDEO-BAIXAR.md).
- `yt-dlp` foi incluído nas dependências normais, mas nenhum download, login, cookie ou instalação real foi executado durante a validação.
- `/watch v0.1.3` segue anotado como pedido de produto, sem bump separado. “Super Fast THROUGHPUT” não recebeu alegação nem otimização porque fonte de throughput e critério de medição continuam indefinidos.

## Ponte de compartilhamento de páginas

Adicionada ponte para compartilhar uma página com o JARVIS tanto no navegador desktop como no Android. A ação é iniciada explicitamente pelo usuário via compartilhamento/abertura da página; conteúdo recebido é somente leitura e tratado como entrada externa não confiável. Não transmite cookies, senhas nem credenciais. Esse caminho é separado do download, cujo uso opcional de cookies locais ocorre somente no host, por decisão explícita.

## Android / voz

- Mantida a arquitetura local/offline e CAMCORDER solicitado; não foi trocado para `MIC`, não foi adicionado envio de áudio à nuvem nem captura automática por coordenadas.
- Recuperação delimitada de parciais de comandos de mídia contempla silêncio/no-match e timeout, somente na fase de mídia e para comandos explicitamente permitidos; não autoriza texto genérico, erros terminais nem o caminho de WhatsApp.
- O fluxo de mensagem WhatsApp continua exigindo confirmação falada explícita no JARVIS e revalida campo, texto, app e botão antes do clique. O contrato verifica os caminhos confiáveis da ponte Android e da conversa, além de bloquear origem/frame não confiáveis.
- O novo método de busca/tocar faixa requer correspondência única de controle acessível com o pedido; não escolhe arbitrariamente nem usa coordenadas. Se não verificar reprodução, a interface não afirma que a música tocou.
- Build/testes automatizados não são teste físico. O usuário ainda precisa confirmar pessoalmente no telefone os testes de música no YouTube ReVanced e de mensagem WhatsApp por voz. Não declarar a voz ao vivo em segundo plano resolvida.

## Validação e publicação

- `npm run test:web`: **663 testes em 32 arquivos passaram**.
- `npm run test:web`: 663 testes em 32 arquivos passaram.
- `.venv/bin/python -m pytest server/tests -q`: suíte completa passou (exit code 0; 5.316 testes coletados, com skips previstos e avisos de depreciação de Starlette/Pillow).
- A suíte ampla revelou e ajudou a corrigir: inventário/manifesto desatualizados e caminhos inexistentes de `web-dist`, selo e CRLF/ASCII do `teclado-pelo-pc.bat`, além de linhas faltantes em `docs/TESTES.md` para versões Android anteriores. A suíte final passou após essas correções.
- `npm run build:embutido`: passou; 176 arquivos, 2,18 MB; maior chunk JS 495.156 bytes (abaixo do limite de 500.000).
- `npm audit --omit=dev`: zero vulnerabilidades. Inventário e `manifest.json` foram regenerados e conferidos; `git diff --check` passou.
- Build Android Full/BankSafe Debug e Release unsigned passou na CI [run 51487849886](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51487849886). Publicação assinada passou no [run 51488259471](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51488259471): pacote/versão e continuidade da assinatura foram validados; APKs Full (34.882.755 bytes) e BankSafe (34.882.199 bytes) e manifesto foram publicados. Release [android-v0.105.42-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.42-auto-update); manifesto `android-update.json` atualizado em `android-latest`. A API confirma assets nos canais. Os logs baixáveis não ficaram acessíveis para obter hashes; nenhum SHA-256 foi inferido.
- PR [#5](https://github.com/vitor120956-max/Victor-Alexandre-/pull/5) aberto para `main`; alterações do branch atual ainda não foram mescladas. Publicação assinada/build não é instalação nem teste físico.

## Notas relacionadas

- Revisão dos projetos: [`docs/REVISAO-REPOSITORIOS-CANDIDATOS.md`](docs/REVISAO-REPOSITORIOS-CANDIDATOS.md).
- Ponte de navegador: fontes `src/lib/compartilhamentoPagina.ts`, `src/pages/NavegadorPage.tsx` e `public/browser-handoff/`.
- Vídeo: `server/video.py`, `server/biblioteca.py`, `server/workspace.py`, `server/app.py` e testes correspondentes.
- Voz/Android: `android/app/src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java`, `NativeVoiceBridge.java`, `MainActivity.java` e contratos.
