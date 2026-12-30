# JARVIS Android 0.105.89 — recomendação musical em duas etapas, com aviso antes e resposta sim/não

## O que a usuária pediu

1. A abertura do YouTube deve ser **só**: “YouTube ReVanced aberto, senhor. Qual música ou vídeo deseja ouvir agora?” — sem anunciar playlist nem pedir sugestão.
2. Quando ela pedir uma recomendação, o JARVIS deve **sempre falar antes**: “Procurando recomendações para hoje…”.
3. A sugestão deve trazer **um único dado** de contexto (hora do dia, dia da semana, temperatura, mais tocadas) **sorteado**, mais **música e artista**, e perguntar “Deseja ouvir isso?”.
4. Sem IA, dizer **“IA fora do ar”** e então perguntar “Então o que deseja ouvir hoje?”.
5. “sim/pode/põe/coloque” → tocar a música pelo fluxo atual (busca → lista → escolha → player → confirmação por `Pausar`/áudio).
6. “não/não coloque/não quero” → “Então o que deseja ouvir hoje?” e **esperar a fala dela**, sem sugerir outra coisa sozinho.

## O que entrou nesta versão

- **Abertura curta:** a pergunta de abertura ficou apenas “Qual música ou vídeo deseja ouvir agora?”; os extras “Também posso abrir uma playlist…” e “Se quiser uma sugestão…” saíram (as capacidades continuam existindo para quando ela pedir).
- **Novo módulo `src/lib/recomendacaoMidia.ts`:**
  - `detectarPedidoDeRecomendacao` reconhece “qual música você me recomenda”, “o que eu ouço hoje”, “me sugere algo”, “qual a mais tocada”, etc., exigindo fala de música (`ouvir|escutar|tocar|toco|ouco|coloc…`) sem confundir com título (“tocar tom de voz de Marília Mendonça”) nem com pedido de playlist no aleatório.
  - `respostaDeConfirmacaoDaSugestao` classifica `sim` (“sim”, “pode”, “põe”, “coloque”, “manda”, “bora”) e `nao` (“não”, “não coloque”, “não quero”, “deixa”, “depois”); qualquer outra fala devolve `null`.
  - `extrairSugestaoDaIA` lê JSON `{musica, artista, genero}` ou o formato `Sugestão: Artista – Música`.
  - `escolherIntroducao` sorteia **um só** entre “Nesta manhã/tarde/noite,”, “Como hoje é <dia>,” e “Com <N> graus agora,”; sem dado, devolve `null` (não inventa).
  - `montarFraseSugestao` + `comandoParaTocarSugestao` (`tocar <música> <artista>`).
- **Integração no `AppContext.tsx`:** estado `sugestaoPendenteRef`; `pedirRecomendacaoDeMusica` fala o aviso, consulta `/api/tempo` apenas para ter a temperatura disponível, pede a sugestão em JSON ao `/api/ai/chat`, sorteia o dado e fala a frase com “Deseja ouvir isso?”; em erro de rede/IA fala “IA fora do ar. Então o que deseja ouvir hoje, senhor?”. Um `sim` chama `executarComandoMedia` pelo mesmo `iniciarAcao('executando-midia', …)` já existente; um `não` limpa a sugestão e devolve a pergunta, aguardando a fala dela; qualquer outra ordem descarta a sugestão e segue o pedido novo.
- **Fala em sequência protegida:** como o TTS nativo usa `QUEUE_FLUSH`, o JARVIS espera o aviso terminar antes de falar a sugestão (limite de 6 s), para não cortar “Procurando recomendações…”.

## Validação

- 717/717 testes web (`npm run test:web`), incluindo `recomendacaoMidia.test.ts` (5 casos: detecção, sim/não, extração JSON e texto, “só um dado”, frase/comando).
- `npx tsc --noEmit` limpo; `npm run build:embutido` ok, `web-dist` regravado na versão 0.105.89.
- Contratos estáticos: novo `server/tests/test_recomendacao_por_voz.py` (4 casos) — abertura sem anúncio de playlist, aviso antes da IA, `sim` tocando pelo fluxo de mídia, um único dado sorteado; contratos Android seguem passando.
- CI [52799144266](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52799144266): `Build debug APK (Android 13+)` (JUnit incluído) e `Instrumented media simulator (Android emulator)` passaram em `d39e16e`.
- Release assinada [android-v0.105.89-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.89-auto-update), versionCode 105089, workflow [52799892881](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52799892881). Full 51.567.255 bytes; BankSafe 51.566.711 bytes; `android-update.json` 244 bytes.
- JUnit: novo `playsAiSuggestionWithSongAndArtist` em `MediaSearchQueryTest.java` — `tocar Tom de Voz Marília Mendonça` vira a consulta `Tom de Voz Marília Mendonça` (música + artista preservados).

## Limite honesto

A recomendação depende de o provedor de IA responder; quando o aparelho estiver sem rede ou sem chave configurada, o esperado é **“IA fora do ar”**, não uma sugestão inventada. O sorteio do dado é local e nunca inventa temperatura: se `/api/tempo` falhar, a opção de temperatura simplesmente não entra.

## Reteste sugerido

1. Confirmar **0.105.89** no relatório (ligado).
2. Abrir o YouTube pelo JARVIS e conferir que a abertura termina em “Qual música ou vídeo deseja ouvir agora?”.
3. Dizer “qual música você me recomenda para hoje?” e ouvir, nesta ordem: “Procurando recomendações para hoje…”, um dado de contexto, música e artista, “Deseja ouvir isso?”.
4. Responder “sim, pode” e verificar busca, escolha e início da faixa (confirmação por `Pausar`/áudio).
5. Repetir e responder “não quero”: deve perguntar “Então o que deseja ouvir hoje?” e aguardar a fala dela.
6. Com o aparelho sem dados móveis/IA indisponível, confirmar a fala “IA fora do ar” seguida da pergunta.
