# JARVIS Android 0.105.81 — restaura a rota allowlisted de mídia da .70

## Problema e causa de código

A .70 era a versão mais próxima do comportamento observado pela usuária: a busca foi submetida e uma lista de quatro resultados ficou acessível; a seleção automática do índice zero não foi confirmada. A .73 acrescentou lógica de ordinal sobre a busca ativa, mas isso nunca foi validado fisicamente. Na refatoração que preparou a .76, foi retirada da conversa gerenciada a recuperação allowlisted de parciais de mídia que existia em .70; a falha/no-match passou a deixar o parcial na UI sem enviá-lo à busca. O relatório físico da .79 é compatível com essa regressão: parcial coerente, final vazio/no-match e evento `parcial_preservado_sem_envio`.

## Correção nesta candidata

- Reintroduz a allowlist `parcialPodeExecutarComandoMidia`, cobrindo busca por mídia, controles allowlisted e escolha ordinal após silêncio/no-match/timeout recuperável. A opção só fica ativa quando a conversa contextual está na fase **Mídia** do YouTube/ReVanced.
- Encaminha candidato parcial explícito ao handler atual da conversa; ele não é registrado como resultado final ASR. Não libera fala geral, perguntas, conversa WhatsApp, BUSY ou falha fatal.
- Preserva a proteção de .73: a ordem primeira/segunda deve ser aplicada apenas à lista atual identificável, sem enviar a busca outra vez. Não confundir clique aceito com seleção ou player confirmado.
- Rejeita candidato de consulta que termina só em preposição (ex.: “colocar música de”) e não recupera fala genérica.
- Adiciona casos de teste de partial→busca, primeira/segunda opção, códigos de erro permitidos, BUSY/erro fatal, pergunta geral e texto incompleto.

## Validação e limite

- **Passou localmente:** 712 testes web em 34 arquivos; `npm run build:embutido` (182 assets, 2,22 MB); 38 contratos Android; 40 testes de voz/ponte; `git diff --check`.
- **Passou no CI Android run `52669956471`:** build de APK debug/unsigned release e simulador instrumentado de mídia Android 14.
- A suíte API/Python completa não foi repetida nesta candidata; a falha independente de estado `test_rota_de_estado_responde_sem_trava` continua anotada no Palácio.
- **Pendente:** instalação e reteste físico pela usuária; esta candidata não foi assinada nem publicada como release. Testes determinísticos e simulador não comprovam que o serviço offline do aparelho emita o parcial/erro esperados, que a fase da conversa esteja correta no instante da falha, nem que o ReVanced exponha resultados/controle do player. Não declarar reparo físico até a usuária confirmar no aparelho.
