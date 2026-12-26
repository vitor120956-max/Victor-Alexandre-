# JARVIS Android 0.105.57 — release com OCR local em memória para o formulário Google Cloud

## Evidência que motivou a correção

No reteste real da 0.105.56, a captura do usuário mostrava o formulário “Novo projeto” e o campo “Nome do projeto”, mas a árvore de Acessibilidade do Chrome não expunha um campo editável que o seletor pudesse usar. O JARVIS parou sem digitar nem clicar. Nenhuma criação de projeto foi comprovada.

## Correção implementada

- Adicionado fallback pontual de visão local com o modelo bundled do Google ML Kit Text Recognition (Latin), sem chamar Google Lens, modelo remoto ou outro serviço de rede.
- O Android `AccessibilityService.takeScreenshot` fornece um frame temporário em memória somente depois da confirmação explícita da skill e quando a automação já reconheceu a página de criação do Cloud Console. O hardware buffer é fechado; os bitmaps temporários são reciclados. O código não grava imagem, não cria arquivo/cache da tela e não envia pixels pela rede.
- O OCR só considera uma ocorrência inequívoca do rótulo “Nome do projeto” e um valor esperado (JARVIS Workspace) ou o padrão reconhecido do Console (`My Project 12345`/`Meu projeto 12345`). Se houver ambiguidade, não toca em nada.
- Se o valor padrão estiver no campo, o JARVIS toca somente dentro da caixa OCR desse valor; em seguida mapeia a posição à única caixa de texto editável que o Android exponha e reutiliza `ACTION_SET_TEXT`. O nome aplicado continua sendo verificado antes do clique semântico em Criar. O OCR nunca clica em Criar.
- Se a tela não puder ser capturada, o modelo falhar, o campo não for único ou o Chrome continuar sem expor o controle editável, a ação termina com diagnóstico claro e sem digitar/clicar em Criar. Acesso a login, senha, MFA, consentimento e armazenamento da imagem não é adicionado.
- OCR remoto/Google Lens não foi ligado: não há contrato verificado de zero retenção para enviar uma tela autenticada. ML Kit local atende à leitura visual sem tráfego de imagem.

## Reteste físico da 0.105.57 — falha segura confirmada

O usuário confirmou que o aparelho estava na 0.105.57 e forneceu a mensagem final do chat: “A skill ‘Configurar e conectar Google Workspace’ recusou o pedido: Nem a árvore de Acessibilidade nem o OCR local localizaram um campo Nome do projeto seguro. Parei sem digitar nem clicar.” Portanto, a automação terminou em falha segura antes de preencher ou acionar o formulário; não há indicação de criação do projeto ou conexão OAuth.

A captura anterior (14:54) ainda mostra o formulário “Novo projeto”, valor padrão “My Project 98541” e snackbar “Novo projeto – Console do Google Cloud fechada” com “Desfazer”. Isso não demonstra criação e não invalida o status final explícito do JARVIS. A captura isolada não permite determinar a origem do snackbar, mas o JARVIS reportou que não digitou nem clicou.

O fallback ML Kit como foi implementado não resolveu a localização no aparelho. Não repetir a tentativa nessa versão nem tocar em “Criar”. Antes de novo reteste, melhorar e validar o reconhecimento do campo em segurança; não atribuir a causa exata ao OCR, às coordenadas ou à captura sem telemetria apropriada. Nenhum print adicional é necessário.

## Validação

- Contrato novo em `server/tests/test_android_contratos.py` cobre modelo local bundled, captura em memória, liberação de buffers, ausência de escrita/rede e limite de ação ao campo identificado.
- `.venv/bin/python -m pytest -q server/tests`: suíte completa passou (warnings deprecados existentes). Os testes de contrato Android/OAuth e versão/manifesto passaram. `npm run test:web`: 665 testes/33 arquivos; `npm run build:embutido`: passou (1.753 módulos, 118 chunks, 179 arquivos/2,20 MB). Manifesto e inventário passaram.
- Primeira build Android Debug CI detectou classes Kotlin duplicadas (`kotlin-stdlib` com os artefatos antigos `jdk7/jdk8`) trazidas pela dependência bundled do ML Kit. Excluídos os dois artefatos redundantes; CI [51978780059](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51978780059) e CI do head final [51979181460](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51979181460) passaram as variantes Full/BankSafe Debug/Release unsigned.
- PR [#32](https://github.com/vitor120956-max/Victor-Alexandre-/pull/32) mesclado no commit `d7d4e6f8af341303ece1532ebde50fd8e63c779`.
- Publicação assinada [51979662971](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51979662971) passou identidade `com.vitoralexandre.jarvis`, `versionCode=105057`, continuidade do certificado Full/BankSafe e atualização do canal. Release [android-v0.105.57-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.57-auto-update). APK Full: 51.375.015 bytes, SHA-256 `6ef8953511fdd345393147cc4f83907cbb7867237e203f735043e749b17ccd74`; BankSafe: 51.373.951 bytes, SHA-256 `d97311daa77aa7755501498af0e2ade7cfaa456ec6cfa33e9cc352d552b64baf`; `android-update.json` 244 bytes, SHA-256 `04fb3e0db733fd79351d0dd964f2f740ae3fae0f479ef566b88728eec8b02240`, idêntico ao canal `android-latest` verificado pela API GitHub.
- Reteste físico confirmado na 0.105.57: versão conferida; a skill informou que Acessibilidade e OCR não localizaram campo seguro e parou sem digitar nem clicar. O fallback não resolveu o caso real; projeto/OAuth não confirmados. Não repetir essa versão nem tocar em Criar até corrigir e validar a localização. Login, MFA, consentimento e habilitação das APIs continuam humanos. O patch `review-8780f80-fe995d5.patch` permanece preservado.
