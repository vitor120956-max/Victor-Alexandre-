# JARVIS Android 0.105.87 — card com público ao vivo e nome de música dito sem verbo

## O que o teste de 12:32 mostrou

- **Ponto positivo confirmado:** o `set dos casados` **iniciou sozinho** na 0.105.86. O fluxo de abrir a faixa finalmente funcionou no aparelho.
- **Falha 1 — Marília Mendonça não tocou:** no print, a busca `Marilia Mendonça` mostra um cabeçalho de canal (`Inscrever-se`, `Ver canal`, `YouTube Music`, `27,8 mi de inscritos · 308 vídeos`) e **um card de vídeo cuja linha de metadados é `Marília Mendonça ✓ · 77 assistindo`**. O reconhecimento exigia `visualizações`/`views` nessa linha; como o card mostra **público ao vivo**, ele não era considerado música → nenhum card válido → nenhum toque.
- **Falha 2 — pedido sem verbo não reconhecido:** ao dizer algo como “tom de voz de Marília Mendonça”, sem o verbo “tocar”, o filtro de mídia exigia prefixo de ação e o pedido foi tratado como conversa comum.

## Mudanças nesta candidata

1. **Metadados com público ao vivo contam como card de vídeo:** `isVideoMetadataLine` aceita `assistindo`, `watching`, `ao vivo`, `transmitindo`, `streaming`, `premiere`, `estreia` (sempre exigindo número) e **rejeita** linhas de inscritos (`27,8 mi de inscritos · 308 vídeos`). Assim `Marília Mendonça ✓ · 77 assistindo` vira card válido e o título real (`Marília Mendonça para Sempre`) é usado no anúncio e no clique.
2. **Nome de música sem verbo, só dentro da conversa do YouTube:** `MediaResultChoice.isBareMediaName` aceita 2 a 8 palavras quando não é pergunta nem frase de conversa (`qual`, `que`, `voce`, `oi`, `sim`, `queria saber`, …). O evento fica registrado como `consulta_de_midia_por_nome`. Fora da conversa de mídia do YouTube nada muda.
3. Preservados: prateleiras de canal rejeitadas, títulos duplicados removidos, lista dinâmica por estrutura, ordinais sobre a lista viva, sem coordenadas, `Pausar`/áudio novo como confirmação, registro de fechamento inesperado e proteção `catch (Throwable)` no fluxo de mídia.

## Validação local

- `npm run test:web`: 712/712.
- `npm run build:embutido`: ok, `versao.json` em `0.105.87`.
- Contratos Android: **49/49**, incluindo `test_card_com_publico_ao_vivo_tambem_e_reconhecido_como_musica` e `test_nome_de_musica_sem_verbo_vira_busca_apenas_na_conversa_do_youtube`.
- JUnit: `recognizesCardsThatShowLiveViewersInsteadOfViewCounts` e `acceptsSongNameWithoutVerbOnlyInsideYoutubeMediaConversation`.
- CI [52784022970](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52784022970): `Build debug APK` + simulador instrumentado Android 14, head `504f417`.
- Release assinada [android-v0.105.87-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.87-auto-update), versionCode 105087, workflow [52784759339](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52784759339), com assinatura, continuidade de certificado e `android-latest` validados. Full 51.545.983 bytes; BankSafe 51.545.315 bytes.

## Limite honesto e o que pedir no reteste

Não recebi o relatório de diagnóstico da tentativa da Marília Mendonça; sem ele não sei se o ASR entregou `tocar tom de voz…` ou só `tom de voz…`. A correção cobre os dois casos, mas a confirmação é física:

1. Atualize e confirme **0.105.87**.
2. Teste **Marília Mendonça** (card com “assistindo”): esperado abrir sozinho e anunciar `Marília Mendonça para Sempre`.
3. Teste o mesmo pedido **sem o verbo** (“tom de voz de Marília Mendonça”) dentro da conversa do YouTube.
4. Envie o relatório de diagnóstico dessas tentativas — e, se o app fechar, ele já traz a seção “Último fechamento inesperado registrado” com a exceção e a pilha.
