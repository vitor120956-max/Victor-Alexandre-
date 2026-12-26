# JARVIS Android 0.105.57 — OCR local em memória para o formulário Google Cloud

## Evidência que motivou a correção

No reteste real da 0.105.56, a captura do usuário mostrava o formulário “Novo projeto” e o campo “Nome do projeto”, mas a árvore de Acessibilidade do Chrome não expunha um campo editável que o seletor pudesse usar. O JARVIS parou sem digitar nem clicar. Nenhuma criação de projeto foi comprovada.

## Correção candidata

- Adicionado fallback pontual de visão local com o modelo bundled do Google ML Kit Text Recognition (Latin), sem chamar Google Lens, modelo remoto ou outro serviço de rede.
- O Android `AccessibilityService.takeScreenshot` fornece um frame temporário em memória somente depois da confirmação explícita da skill e quando a automação já reconheceu a página de criação do Cloud Console. O hardware buffer é fechado; os bitmaps temporários são reciclados. O código não grava imagem, não cria arquivo/cache da tela e não envia pixels pela rede.
- O OCR só considera uma ocorrência inequívoca do rótulo “Nome do projeto” e um valor esperado (JARVIS Workspace) ou o padrão reconhecido do Console (`My Project 12345`/`Meu projeto 12345`). Se houver ambiguidade, não toca em nada.
- Se o valor padrão estiver no campo, o JARVIS toca somente dentro da caixa OCR desse valor; em seguida mapeia a posição à única caixa de texto editável que o Android exponha e reutiliza `ACTION_SET_TEXT`. O nome aplicado continua sendo verificado antes do clique semântico em Criar. O OCR nunca clica em Criar.
- Se a tela não puder ser capturada, o modelo falhar, o campo não for único ou o Chrome continuar sem expor o controle editável, a ação termina com diagnóstico claro e sem digitar/clicar em Criar. Acesso a login, senha, MFA, consentimento e armazenamento da imagem não é adicionado.
- OCR remoto/Google Lens não foi ligado: não há contrato verificado de zero retenção para enviar uma tela autenticada. ML Kit local atende à leitura visual sem tráfego de imagem.

## Validação

- Contrato novo em `server/tests/test_android_contratos.py` cobre modelo local bundled, captura em memória, liberação de buffers, ausência de escrita/rede e limite de ação ao campo identificado.
- `.venv/bin/python -m pytest -q server/tests`: suíte completa passou (warnings deprecados existentes). Os testes de contrato Android/OAuth e versão/manifesto passaram. `npm run test:web`: 665 testes/33 arquivos; `npm run build:embutido`: passou (1.753 módulos, 118 chunks, 179 arquivos/2,20 MB). Manifesto e inventário passaram.
- Primeira build Android Debug CI detectou classes Kotlin duplicadas (`kotlin-stdlib` com os artefatos antigos `jdk7/jdk8`) trazidas pela dependência bundled do ML Kit. A candidata exclui esses artefatos split redundantes; nova build [51978780059](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51978780059) passou `assembleFullDebug`, `assembleBankSafeDebug`, `assembleFullRelease` e `assembleBankSafeRelease`.
- PR [#32](https://github.com/vitor120956-max/Victor-Alexandre-/pull/32) está aberto. APK assinado/publicação e teste físico ainda pendem; o workflow exige confirmação `PUBLICAR` para publicar. Não declarar projeto criado nem OAuth conectado até confirmação visível no Console.
- Patch não rastreado `review-8780f80-fe995d5.patch` deve continuar preservado.
