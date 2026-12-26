# JARVIS Android 0.105.55 — cancelamento real da automação OAuth e progresso correto

## O que motivou

As capturas do Galaxy mostraram o formulário “Novo projeto” ainda sem alteração, enquanto o chat continuava em “Procurando a skill certa / 120s”. Depois, o usuário cancelou a execução. A causa foi separada em três pontos de código: a UI usava o limite genérico de 120 s apesar do timeout OAuth de 1200 s; AbortController encerrava apenas a espera HTTP no chat e não sinalizava o Serviço de Acessibilidade Android; o seletor do campo dependia de um label exposto diretamente no próprio nó editável.

## Correções

- **Cancelar interrompe a automação nativa:** o chat chama `POST /api/agente/cancelar` antes de abortar a espera original. No APK integrado, a rota chama `JarvisAccessibilityService.cancelarCriacaoProjetoGoogle()`. O serviço marca um cancelamento `volatile` imediatamente, remove as callbacks pendentes e verifica o sinal antes de preencher o nome ou tocar em “Criar”. Desktop/Termux respondem como no-op; o cancelamento não desfaz uma ação já concluída.
- **Seletor acessível mais robusto e restrito:** não lê o valor do campo editável para identificá-lo. Usa hint/content description/view ID e `getLabeledBy`; se a página mostrar explicitamente “Nome do projeto”/“Project name”, só aceita um único campo editável, visível e habilitado como fallback. Botão “Criar” continua exigindo correspondência exata única. Login, senha e MFA não são preenchidos.
- **Indicador do chat:** pedidos Google Workspace/OAuth mostram “Configurando Google Workspace” e o limite real de 1200 s, em vez de declarar travado aos 120 s.
- **Mensagem de cancelamento:** não sugere `maquina.desfazer` nem garante incorretamente que nada aconteceu; instrui a conferir visualmente o app e esclarece que ações concluídas não são revertidas.

## Limites e estado real

Não houve automação contra a conta Google real nem teste físico deste código no Galaxy. As capturas enviadas mostravam o formulário ainda aberto e sem projeto criado naquele momento; a publicação não será tratada como prova de que o projeto foi criado. Login/MFA e consentimento continuam manuais. No Android, habilitar APIs Workspace e criar o OAuth Desktop Client permanecem passos do usuário, conforme o Console permitir.

## Validação e publicação

- `.venv/bin/python -m pytest -q server/tests`: suíte completa passou; somente skipped/deprecation warnings existentes.
- `npm run test:web`: 665 testes em 33 arquivos passaram.
- `npm run build:embutido`: 1.753 módulos, 118 chunks, maior bundle 496.329 bytes (abaixo do limite 500.000), 179 arquivos/2,20 MB; versão 0.105.55.
- Manifesto, inventário, `py_compile` dos módulos Python alterados e `git diff --check` passaram.
- Build Android Debug passou em [51963615618](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51963615618). Primeira execução falhou por typo `rotulosVisivel` versus `rotuloVisivel`, corrigido no commit `6c8fded`; build repetido passou.
- PR [#29](https://github.com/vitor120956-max/Victor-Alexandre-/pull/29) mesclado em `15f2c0e26998ec450bf05272ebf0c7d1050d4321`. Workflow assinado [51963922262](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51963922262) passou e publicou [android-v0.105.55-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.55-auto-update); `android-latest` foi atualizado e seu digest confere.
- APK Full: 34.981.083 bytes, SHA-256 `5f59540bbd2ed2e3c455577fddbba7cf2e4aa41e398f9d4361f34767622a240d`; BankSafe: 34.980.283 bytes, SHA-256 `e7605c363b95be9168e0a8239685715825c9622990353a006498e3539c0f463e`; manifesto 244 bytes, SHA-256 `fcb563b5df42e92c6117a157fd147d614c1fb74634347339506200ba97ecba2b`.
- O patch preexistente `review-8780f80-fe995d5.patch` foi preservado. Não houve login/MFA/consentimento Google nem teste físico; o usuário precisa atualizar e testar.
