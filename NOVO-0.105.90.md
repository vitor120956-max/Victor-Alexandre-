# JARVIS Android 0.105.90 — silêncio depois de tocar, sem “Menu de ações” e conversa de mídia que sobrevive à volta ao JARVIS

## O que a usuária relatou (0.105.89, 01:02, print da página de canal)

1. O fluxo de busca/tocar funcionou, mas **depois de voltar para o JARVIS** e retornar ao ReVanced, ele **não reconheceu mais a aba de pesquisa** como conversa de mídia.
2. Ele **narrou o passo a passo**: “Pesquisei ‘300 no site’, selecionei a primeira opção acessível (‘Menu de ações’); o player roda em segundo plano, sem controle na tela, mas o áudio de mídia do sistema ficou ativo depois do toque, então a reprodução começou.” Ela foi direta: **não é para falar isso — na verdade, não é para falar nada**.
3. O print mostra que o “primeiro resultado” era o botão **“Menu de ações”** e que a tela aberta era a **página de um canal** (`Sorriso Maroto`, “Inscrever-se”, “Ver canal”, “YouTube Music”), não um vídeo.

## O que mudou

### 1. Silêncio quando a reprodução é confirmada
- Novo campo `confirmado` no evento nativo `comando-midia` (`NativeVoiceBridge`); `concluirComandoMedia` passa a distinguir **“a página abriu”** de **“a reprodução começou”**.
- No `AppContext.tsx`, `appendJarvisMessage` ganhou o parâmetro `falarAlto`: sucesso confirmado entra no chat **sem falar nada**; o anúncio “Entendido, senhor. Vou procurar isso agora.” também deixou de ser narrado.
- Mensagens de sucesso ficaram curtas: “Tocando ‘<título>’, senhor.” e “Playlist ‘<nome>’ tocando, senhor.”.
- Sem confirmação de áudio, continua falando **uma frase curta e honesta** (“Abri a página do vídeo, mas não consigo afirmar que o áudio já começou.”), porque fingir que tocou seria pior.

### 2. “Menu de ações” e página de canal não são faixa
- `MediaResultChoice`: `menu de ações`, `mais opções`, `menu de opções`, `ações`, `opções`, `YouTube Music`, `abrir menu` etc. passam a ser rótulos de navegação — nunca título de faixa.
- Card de canal também é rejeitado: título começando com `@` ou linha com “inscritos”/“subscribers”.
- `JarvisAccessibilityService.paginaDeCanalVisivel()`: se existem ações de vídeo (`Curtir`, `Compartilhar`, `Salvar`, `Comentários`), não é página de canal; se só há `YouTube Music`/`Ver canal`, é canal e **não** conta como página de vídeo.
- Se o toque abrir um canal, o JARVIS encerra com `pagina_de_canal_aberta_sem_video` e diz: “O toque abriu a página de um canal, não um vídeo; não confirmei reprodução.” — sem repetir busca e sem clicar em outra coisa.

### 3. Conversa de mídia do YouTube sobrevive à ida ao chat do JARVIS
- Ao iniciar a conversa do YouTube, a Acessibilidade grava `media_youtube_conversation_at` (SharedPreferences).
- `conversaDeMidiaYouTubeAtiva()`: a conversa continua válida se o ReVanced está de fato em primeiro plano.
- `rearmarConversaDeMidiaYouTube()`: se a pessoa passou pelo chat (o que trocava o alvo da escuta para “JARVIS”) e voltou ao ReVanced em até **30 minutos**, a conversa é retomada (`conversa_de_midia_retomada`) sem reabrir o app.
- `JarvisListeningService` passou a usar `conversaDeMidiaAtiva()`, que combina o estado local com o da Acessibilidade — antes, bastava abrir o microfone do chat para o próximo pedido de música virar conversa comum.

## Validação

- Web 717/717; `tsc --noEmit` limpo; `build:embutido` ok (versão 0.105.90 no `web-dist`).
- Contratos Python: Android + confirmação de Acessibilidade + recomendação + novo `server/tests/test_midia_silenciosa_e_retomada.py` — **61/61** focados.
- JUnit: `rejectsActionMenuLabelsAsTrackTitles` (Menu de ações / Mais opções / card de canal recusados; título real aceito).
- CI [53246750285](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/53246750285): `Build debug APK (Android 13+)` (JUnit incluído) e `Instrumented media simulator` passaram em `1fc6fd2`.
- Release assinada [android-v0.105.90-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.90-auto-update), versionCode 105090, workflow [53247107583](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/53247107583). Full 51.569.495 bytes; BankSafe 51.569.215 bytes; `android-update.json` 244 bytes.
- Dois contratos antigos foram atualizados de propósito: o roteamento agora é `conversaDeMidiaAtiva()` (não só `isYouTubeMediaConversation()`) e a narração de sucesso deixou de existir, então a asserção passou a exigir a pergunta ordinal (“Qual você quer? Diga …”) e a frase curta “Tocando …”.

## Limite honesto

Nada disso está confirmado no aparelho ainda. O diagnóstico físico de 01:02 não trouxe relatório completo; a causa exata de “não reconheceu a aba de pesquisa” é **hipótese** (alvo da escuta trocado para “JARVIS” ao usar o chat, preservando a conversa só na Acessibilidade). A retomada de 30 minutos é a correção dessa hipótese. Se voltar a falhar, o caminho é o relatório ligado, com o journal `conversa_de_midia_retomada`.

## Reteste sugerido

1. Conferir **0.105.90** no relatório (ligado).
2. Abrir o YouTube pelo JARVIS, pedir “tocar 300 no site” e **não ouvir narração** quando a música começar.
3. Ir ao chat do JARVIS, falar qualquer coisa e voltar ao ReVanced; pedir outra música e ver se continua sendo tratado como mídia.
4. Buscar “sorriso maroto”, pedir para tocar e confirmar que ele **não** anuncia “Menu de ações” nem finge reprodução numa página de canal.
