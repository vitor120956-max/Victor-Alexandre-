# JARVIS Android 0.105.56 — reconhecimento do campo Google Cloud e falha rápida

## Evidência

O usuário confirmou que o aparelho já mostrava JARVIS v0.105.55. Às 12:06, o chat exibia “Configurando Google Workspace — 05:13 de 1200s”, enquanto o Chrome seguia no formulário “Novo projeto” com o valor padrão “My Project 47321”. Isso confirma que a 0.105.55 não conseguiu manipular a tela no aparelho; o ID sugerido pelo Console não prova criação de projeto. Não repetir tentativa nem clicar manualmente em “Criar”.

## Correções desta candidata

- A árvore acessível do Chrome pode representar um campo web editável por `ACTION_SET_TEXT`/`inputType` sem marcar `isEditable()`. A identificação agora considera também essas capacidades, mas só seleciona por label inequívoco ou quando o rótulo “Nome do projeto” está visível e existe exatamente um campo de texto visível/habilitado.
- O coletor deixa de ler o texto de nós que aceitam entrada para identificá-los. Depois de encontrar com segurança o único campo Nome do projeto, lê somente esse campo específico para conferir que “JARVIS Workspace” foi aplicado; se não confirmar, repete com limite e nunca clica em Criar. O nome só é definido após confirmação explícita.
- A busca percorre até 3.000 nós e só tenta preencher o campo uma vez. Se não encontrar campo após 10 tentativas (~16 s) ou botão “Criar” único após 15 tentativas (~21 s), retorna erro explícito, sem clique; não deixa o dono esperando vários minutos sem diagnóstico.
- Mantém a parada nativa introduzida na 0.105.55 e o indicador real de 1200 s. A parada não reverte algo que já tenha sido completado.

## Limites

A tela e a árvore do Console ainda precisam de confirmação em aparelho real. Não houve criação de projeto, login/MFA, consentimento nem teste físico desta candidata. APIs Workspace e OAuth Desktop Client no Android continuam sendo etapas humanas no Console; não tocar manualmente em “Criar” durante o teste assistido.

## Validação local

- `.venv/bin/python -m pytest -q server/tests`: suíte completa passou; somente skipped/deprecation warnings existentes.
- `npm run test:web`: 665 testes/33 arquivos passaram; `npm run build:embutido`: 1.753 módulos, 118 chunks, maior bundle 496.329 bytes, 179 arquivos/2,20 MB.
- Manifesto (1.129 arquivos), inventário, `py_compile` dos módulos Python alterados e `git diff --check` passaram.
- Build Android CI, revisão de PR e publicação assinada ainda pendentes. Nenhuma conta ou aparelho real foi usado; o patch preexistente `review-8780f80-fe995d5.patch` precisa permanecer preservado.
