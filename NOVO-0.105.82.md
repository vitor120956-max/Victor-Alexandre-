# JARVIS Android 0.105.82 — não confundir sugestões da busca com lista de faixas

## Evidência física da 0.105.81

No reteste da 0.105.81 (`android-v0.105.81-auto-update`, Android API 36, sessão `fa045966`), a recuperação allowlisted e o envio da busca funcionaram: `comando_midia_parcial_recuperado` (T06, parcial `colocar 300 no site` após `resultado_final_vazio`), `fase=acao_midia`, `set_text_aceito`, `ime_busca_acao_aceita` e `busca_envio_observado`. A usuária confirmou: recebeu a fala, a barra abriu e **apareceram opções de música, não uma lista de faixas**; depois o JARVIS apertou para voltar à barra/lista de pesquisa e as opções de faixas do YouTube sumiram.

O diário mostra que, ~0,75 s após o envio, o coletor viu **um único candidato** com rótulo idêntico ao termo pesquisado (`resultados_visiveis_1`, `1. 300 no site`) e clicou automaticamente (`toque_aceito`), porque `shouldAskBeforeClick(1, false)` é `false`. Seguiu-se `selecao_nao_confirmada_busca_visivel` e `acao_midia | falhou`. Sem seleção confirmada e sem reprodução. **A .81 falhou para a meta de voz ao vivo.**

## Correção nesta candidata

- **Guarda antes de coletar/clicar:** se o teclado da busca ou nós de sugestão continuam visíveis, `selecionarResultadoDaBusca` não toca; aguarda a transição em ciclos limitados (`entrada_busca_ainda_visivel_sem_clique`) e, se a entrada da busca persistir, falha fechada com `lista_nao_confirmada_sem_clique`, sem clique e sem reenviar a pesquisa. Antes, `sugestoesDeBuscaVisiveis()` e `tecladoDeBuscaVisivel()` só eram consultados **depois** do clique.
- **Rejeição de eco da consulta:** `MediaResultChoice.isQueryEchoCandidate(label, query)` exclui rótulos que apenas repetem o termo digitado (ex.: “300 no site” para a consulta “300 no site”), tanto no nó quanto na subida até o ancestral clicável em `coletarResultadosCorrespondentes`. Isso impede tratar histórico/sugestão/caixa de pesquisa como card de vídeo sem inventar IDs específicos do ReVanced.
- **Confirmação de candidato único:** sem escolha ordinal explícita nem autorização genérica, um único candidato é relido uma vez após 600 ms antes de autorizar clique automático, evitando tocar em sugestão transitória logo após o envio. Escolhas ordinais explícitas e “tocar qualquer música” não sofrem esse atraso extra.
- **Diagnóstico mais preciso:** a análise automática do relatório passa a apontar a passagem da entrada da busca para a lista de resultados/candidato quando aparece `selecao_nao_confirmada_busca_visivel` ou `lista_nao_confirmada_sem_clique`, sem inferir reprodução.
- Preserva a recuperação allowlisted da .81, os gates de sugestão/IME, a seleção ordinal contra a lista ativa e a exigência de controle `Pausar` para confirmar player. Nenhum toque por coordenadas e nenhum reenvio automático da busca.

## Validação e limite

- **Passou localmente:** 712 testes web em 34 arquivos; `npm run build:embutido` (182 assets, 2,22 MB); 39 contratos Android; `git diff --check`; manifesto conferido.
- **CI Android [52676397802](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52676397802):** passou nos dois jobs — `testFullDebugUnitTest` (inclui o novo `rejectsQueryEchoAsVideoCandidate`) + builds debug/unsigned release, e simulador instrumentado de mídia Android 14.
- **Publicação estável assinada:** [android-v0.105.82-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.82-auto-update), versionCode 105082, workflow [52676941956](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52676941956) passou metadados, assinatura e continuidade de certificado; `android-latest` atualizado. Full 51.535.687 bytes; BankSafe 51.535.259 bytes.
- **Pendente:** reteste físico pelo canal estável no mesmo cenário da .81. Testes determinísticos, JUnit, simulador e APK assinado **não provam** que o ReVanced exponha os resultados de forma acessível nem que a seleção/player funcionem no aparelho. Só considerar corrigido após a usuária confirmar o mesmo cenário numa versão identificada.
