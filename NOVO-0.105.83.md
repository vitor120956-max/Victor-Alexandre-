# JARVIS Android 0.105.83 — reconhecer a lista de músicas por estrutura, não pelo texto digitado

## Evidência física da 0.105.82

A usuária confirmou no aparelho que a 0.105.82 **parou na parte certa**: a busca submetida por “colocar 300 no site” chegou à lista de vídeos do YouTube ReVanced (print com `300 no site` no campo e resultados: opção 1 *MC GP, MC J VILA, MC LUUKY – 300 no 7 (DJ YURI PEDRADA) [VIDEOCLIPE OFICIAL]…*, `74 mi de visualizações · há 2 anos`; opção 2 *MC GP – 300 no 7 (DJ YURI PEDRADA)*, `50 mil visualizações · há 1 dia`). Pedido: reconhecer que isso é uma lista de músicas, identificar opção 1, opção 2… e saber onde clicar; a lista muda para cada música pesquisada, sem fixes por título.

**Lacuna no código:** `coletarResultadosCorrespondentes` só aceitava nós cujo rótulo continha literalmente o termo digitado (`resultadoContemConsulta`). Com consulta `300 no site` e títulos `300 no 7`, nenhum card real passaria no filtro — mesmo com a lista na tela.

## Mudanças nesta candidata

- **Reconhecimento estrutural da lista (`coletarResultadosEstruturais`):** antes do fallback por texto, procura cards cuja subárvore contenha uma linha de metadados de vídeo (`visualizações`/`views`/`vistas` + número, PT/EN/ES) e um título válido, sobe até o ancestral clicável, deduplica por limites e ordena de cima para baixo. Não exige que o título contenha a consulta. Registra `lista_musicas_reconhecida_por_estrutura`.
- **Título legível para cada opção (`tituloDoResultado`):** lê o título dentro do card para `titulos_midia`, assinatura da lista, anúncio TTS dos ordinais e nome do item escolhido, mesmo quando o nó clicável não tem rótulo próprio. Exclui metadados, duração (`3:53`), sugestões e eco exato da consulta.
- **Preservado integralmente:** recuperação allowlisted de parcial e extração genérica de consulta (o mesmo caminho que digitou `300 no site`), guarda de teclado/sugestões antes de clicar, rejeição de eco da consulta, espera de confirmação de candidato único, ordinais explícitos validados contra a lista viva sem reenviar busca, exigência de `Pausar` para confirmar player, sem toque por coordenadas.
- **Testes:** `MediaSearchQueryTest.recognizesVideoListStructureRegardlessOfQueryText` com os títulos e metadados reais do print e uma segunda consulta diferente; novo contrato Python `test_lista_de_musicas_e_reconhecida_por_estrutura_sem_exigir_termo_no_titulo`.

## Validação e limite

- **Passou localmente:** 712/712 testes web; `npm run build:embutido` (180 assets, 2,20 MB); 40 contratos Android; `git diff --check`; manifesto conferido.
- **CI Android [52680269514](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52680269514):** passou `testFullDebugUnitTest` + builds debug/unsigned release e simulador instrumentado Android 14. O run anterior [52679734263](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52679734263) falhou por resolução transitória do plugin Chaquopy no Gradle, sem relação com o código; o instrumentado passou naquele run e o retry passou nos dois jobs.
- **Publicação estável assinada:** [android-v0.105.83-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.83-auto-update), versionCode 105083, workflow [52680731934](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52680731934); metadados, assinatura e continuidade do certificado validados, `android-latest` atualizado. Full 51.524.407 bytes; BankSafe 51.524.007 bytes.
- **Limite:** a extração de qualquer outro pedido musical usa a mesma regra genérica de sempre, mas a chegada depende de o ASR entregar um parcial completo na fase Mídia; o simulador e o JUnit não reproduzem o ReVanced real nem o ASR offline do aparelho. Só considerar corrigido após a usuária testar **duas músicas diferentes** no aparelho e confirmar lista reconhecida, ordinal e player.
