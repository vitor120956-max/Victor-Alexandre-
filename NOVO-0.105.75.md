# JARVIS Android 0.105.75 — não tocar em ações de edição da busca

## Evidência do aparelho

O relatório opt-in da 0.105.74 registrou PCM não zerado e eventos de voz chegando à Acessibilidade, mas os callbacks finais do ASR vieram vazios/no-match. A rota limitada recuperou um parcial ordinal. Na árvore do YouTube apareceu um candidato acessível com rótulo de edição de sugestão da busca; `ACTION_CLICK` foi aceito, porém não apareceu controle Pausar. Isso não comprova seleção nem reprodução. Sem a árvore completa ou screenshot, a hipótese é que a ação de editar a consulta tenha sido confundida com um card de vídeo.

## Alteração candidata

- A seleção de mídia ignora rótulos acessíveis conhecidos de edição/sugestão de consulta, em português e inglês.
- A filtragem é aplicada ao próprio candidato e aos ancestrais examinados. Ao encontrar essa ação, a busca pela árvore para em vez de clicar no contêiner.
- Se não houver candidato de vídeo acessível, JARVIS deve falhar sem afirmar seleção/reprodução nem clicar na barra/sugestão.
- O parser de fala parcial continua separado: esta alteração não corrige os resultados finais vazios do ASR.

## Validação e publicação

- Regressões: `MediaSearchQueryTest` protege os rótulos de edição, um título normal e o uso comum de “sugestão”; `server/tests/test_android_contratos.py` protege a filtragem no caminho de ancestrais.
- O código candidato em `e22dd15` passou build de variantes e testes instrumentados no CI [52491289379](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52491289379). A validação em API 34 não exerce YouTube/ReVanced real.
- Versionamento para 0.105.75 preparado para produzir atualização assinada após CI e merge da PR #64. **Ainda não publicada nem assinada.** Somente a instalação pelo canal estável, seguida de novo relatório opt-in, poderá validar esse fluxo no aparelho. Nenhum APK debug deve ser usado.
