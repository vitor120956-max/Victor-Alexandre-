# Android 0.105.68 — aceitar “colocar 300 no set” sem wake word e não confundir sugestão com faixa

## Evidência do diagnóstico e do vídeo do usuário

- Relatório local: 0.105.67, API 36, sessão `6c29ba95`; permissão concedida, serviço de escuta desligado ao fim do relatório, Acessibilidade habilitada/conectada. PCM: 100 intervalos, nenhum zero, pico de 71,1%; rota física desconhecida e microfones ativos listados=0. CAMCORDER continua sendo a única fonte exigida.
- T03/T04/T05 terminaram com `resultado_final_vazio`/`no-match`; o relatório guarda só comprimentos dos parciais (não a frase), então não identificar o que o ASR ouviu nem confirmar se havia “Jarvis”. T05, porém, prova que um parcial recuperável chegou à Acessibilidade e iniciou ação de mídia.
- Lacuna encontrada: a allowlist TypeScript para recuperar parciais tinha `coloque `, mas não `colocar ` nem `coloca ` genéricos. O classificador final Java aceitava `colocar`; com no-match e fala sem “música”, o parcial podia ser descartado. Cobrir `colocar/coloca/botar/bota/bote <consulta>` explicitamente, sem wake word, só no contexto validado de conversa YouTube.
- T05: botão semântico único para abrir busca encontrado; `ACTION_SET_TEXT` aceito; ação IME aceita e teclado fechou; um candidato combinou com a consulta, `ACTION_CLICK` foi aceito e o diário marcou primeira opção. Isso prova a tentativa/ação de interface, não a identidade do nó clicado.
- Revisão visual do vídeo de tela enviado: a consulta `300 no set` aparece junto de sugestões/teclado persistentes, enquanto há conteúdo de vídeo em mini player. A sequência é compatível com clique em sugestão/histórico e não comprova que a faixa da busca foi aberta. Não analisei o áudio nem inferi a frase exata.
- Causa técnica provável: o coletor anterior aceitava qualquer nó visível cujo rótulo contivesse a consulta; isso pode incluir itens de histórico/typeahead. O patch exclui ancestrais com IDs de sugestão/histórico e só relata seleção/playback após busca/sugestões/IME desaparecerem e controle `Pausar` ficar visível. Se não confirmar, não clica em Buscar novamente nem declara seleção/reprodução.

## Alterações e validação

- Candidata 0.105.68: TypeScript/Python cobrem “colocar 300 no set”, exclusão de sugestões/histórico e gate fail-closed. JUnit cobre IDs semânticos e evidência de fechamento do teclado, remoção de sugestões e controle Pausar. Sem fallback de coordenadas; CAMCORDER intocado.
- Build embutido passou (1.753 módulos, 118 chunks/179 arquivos; maior JS 499.688 bytes) e 665 testes web/33 arquivos passaram; 37 testes Python focados passaram. Build Android/JUnit CI, manifesto/diff final e publicação ainda pendentes.
- 0.105.67 continua estável. Mesmo depois da candidata, reteste do usuário no aparelho será necessário para confirmar se comando sem wake word foi roteado e se o player realmente abriu; o app não declarará sucesso quando sugestões/teclado persistirem.
