# JARVIS Android 0.105.75 — não tocar em ações de edição da busca

## Evidência do aparelho

O relatório opt-in da 0.105.74 registrou PCM não zerado e eventos de voz chegando à Acessibilidade, mas os callbacks finais do ASR vieram vazios/no-match. A rota limitada recuperou um parcial ordinal. Na árvore do YouTube apareceu um candidato acessível com rótulo de edição de sugestão da busca; `ACTION_CLICK` foi aceito, porém não apareceu controle Pausar. Isso não comprova seleção nem reprodução. Sem a árvore completa ou screenshot, a hipótese é que a ação de editar a consulta tenha sido confundida com um card de vídeo.

## Alteração candidata

- A seleção de mídia ignora rótulos acessíveis conhecidos de edição/sugestão de consulta, em português e inglês.
- A filtragem é aplicada ao próprio candidato e aos ancestrais examinados. Ao encontrar essa ação, a busca pela árvore para em vez de clicar no contêiner.
- Se não houver candidato de vídeo acessível, JARVIS deve falhar sem afirmar seleção/reprodução nem clicar na barra/sugestão.
- O parser de fala parcial continua separado: esta alteração não corrige os resultados finais vazios do ASR.

## Validação e publicação

- Regressões: `MediaSearchQueryTest` protege rótulos de edição, título normal e uso comum de “sugestão”; `server/tests/test_android_contratos.py` protege a filtragem ao subir pelos ancestrais.
- CI do código corretivo [52491289379](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52491289379) passou. Com a versão `0.105.75`, build de variantes e emulador/testes instrumentados passaram no [52494660027](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52494660027). API 34 de teste não exerce YouTube/ReVanced real.
- PR [#64](https://github.com/vitor120956-max/Victor-Alexandre-/pull/64) foi mesclada em `1658440903afecd15297e7b11978d0f08e54ba60`.
- Publicação assinada [android-v0.105.75-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.75-auto-update), versionCode `105075`, concluída pelo workflow [52495315759](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52495315759). Build, identidade/versão, continuidade do certificado, release e canal `android-latest` passaram. Full: 51.525.075 bytes; BankSafe: 51.524.275 bytes.
- **Reteste físico ainda pendente.** A 0.105.75 assinada está no canal estável para testar a busca e o comando ordinal. O filtro evita o clique na ação `Editar sugestão` conhecida, mas não prova que o ASR produza texto final nem que o card de vídeo fique acessível. Só registrar seleção/reprodução se aparecer evidência do player. Não usar APK debug.
