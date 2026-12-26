# JARVIS Android 0.105.56 — reconhecimento do campo Google Cloud e falha rápida

## Evidência

O usuário confirmou que o aparelho já mostrava JARVIS v0.105.55. Às 12:06, o chat exibia “Configurando Google Workspace — 05:13 de 1200s”, enquanto o Chrome seguia no formulário “Novo projeto” com o valor padrão “My Project 47321”. Isso confirma que a 0.105.55 não conseguiu manipular a tela no aparelho; o ID sugerido pelo Console não prova criação de projeto. Não repetir tentativa nem clicar manualmente em “Criar”.

## Correções desta candidata

- A árvore acessível do Chrome pode representar um campo web editável por `ACTION_SET_TEXT`/`inputType` sem marcar `isEditable()`. A identificação agora considera também essas capacidades, mas só seleciona por label inequívoco ou quando o rótulo “Nome do projeto” está visível e existe exatamente um campo de texto visível/habilitado.
- O coletor deixa de ler o texto de nós que aceitam entrada para identificá-los. Depois de encontrar com segurança o único campo Nome do projeto, lê somente esse campo específico para conferir que “JARVIS Workspace” foi aplicado; se não confirmar, repete com limite e nunca clica em Criar. O nome só é definido após confirmação explícita.
- A busca percorre até 3.000 nós e só tenta preencher o campo uma vez. Se não encontrar campo após 10 tentativas (~16 s) ou botão “Criar” único após 15 tentativas (~21 s), retorna erro explícito, sem clique; não deixa o dono esperando vários minutos sem diagnóstico.
- Mantém a parada nativa introduzida na 0.105.55 e o indicador real de 1200 s. A parada não reverte algo que já tenha sido completado.

## Reteste físico — falhou em reconhecer o campo

Na nova tentativa real em v0.105.56, o usuário confirmou a execução às 12:45. Às 12:46, o JARVIS respondeu: “O Chrome não expõe um campo Nome do projeto que o Android permita editar. Parei sem digitar nem clicar”. A captura simultânea do Chrome mostra que o formulário existe visualmente, incluindo o campo “Nome do projeto”, o valor padrão “My Project 79795” e os botões “Criar” e “Cancelar”. Isso prova uma divergência entre o que aparece na tela e o que o AccessibilityNodeInfo expõe/identifica; não prova que o serviço esteja desligado nem que o projeto tenha sido criado. A skill parou antes de digitar ou clicar. O Project ID visível sob o nome é apenas uma sugestão enquanto o formulário não é enviado.

O código da 0.105.56 não usava OCR nem visão por API nessa automação. O reteste confirmou que a melhoria da árvore semântica não resolveu o campo neste aparelho. Essa falha motivou o fallback local em memória da candidata 0.105.57; ver `NOVO-0.105.57.md`. A 0.105.56 deve continuar sem ser usada para repetir o fluxo; não tocar manualmente em “Criar”.

## Limites

Não houve criação de projeto, login/MFA concluídos, consentimento ou conexão OAuth. APIs Workspace e OAuth Desktop Client no Android continuam etapas humanas no Console. A release 0.105.56 está publicada, mas não foi validada com sucesso no aparelho.

## Validação e publicação

- `.venv/bin/python -m pytest -q server/tests`: suíte completa passou; somente skipped/deprecation warnings existentes.
- `npm run test:web`: 665 testes/33 arquivos passaram; `npm run build:embutido`: 1.753 módulos, 118 chunks, maior bundle 496.329 bytes, 179 arquivos/2,20 MB.
- Manifesto (1.129 arquivos), inventário, `py_compile` dos módulos Python alterados e `git diff --check` passaram.
- PR [#31](https://github.com/vitor120956-max/Victor-Alexandre-/pull/31), commit `36b23e5`, mesclado em `e67213888c847989b6ab05e14db0fe99be5ad9fd`. Build Android Debug passou em [51969036302](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51969036302).
- Publicação assinada workflow [51969307688](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51969307688) passou build Full/BankSafe, identidade/versionCode `105056`, continuidade do certificado e atualização do canal. Release pública [android-v0.105.56-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.56-auto-update); `android-latest` tem o mesmo digest do manifesto versionado.
- APK Full, SHA-256 `42ce31c5dd05d8dc4bac028c5148f075be7cff57876caec6c18b8435837428c0`; APK BankSafe, SHA-256 `9df824b9ed8e9189779da4b97df9a0925351a409d19eecb25cca12a592242dd4`; `android-update.json` 244 bytes, SHA-256 `5280b692e6817a4f9dbdf28d0ce336f1dfb2b1f3bcf455dbfd8b650c6e31864e`.
- Nenhuma conta Google ou aparelho real foi usado na validação; a nova versão ainda precisa ser instalada e testada pelo usuário. O patch preexistente `review-8780f80-fe995d5.patch` foi preservado.
