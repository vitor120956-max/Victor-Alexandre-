# Compartilhar texto da página com o JARVIS

Esta extensão é uma ponte **manual e somente leitura** para conteúdo público que o navegador já consegue mostrar. Ela não contorna HTTP 403, autenticação ou paywalls.

## O que faz

1. Ao clicar no ícone da extensão, você escolhe **Ler texto visível**.
2. A extensão mostra uma prévia de até 1000 caracteres, com título, URL sem query/fragment e um aviso para tratar o texto como dado externo não confiável; o corpo é reduzido para caber no limite.
3. Só depois de revisar e clicar em **Copiar prévia**, o texto vai para a área de transferência.
4. Você cola no chat do JARVIS e decide se envia.

Não lê cookies, senhas, campos de formulário, armazenamento, histórico, áudio ou vídeo. Não faz requisições de rede e não envia o texto automaticamente. A captura pode não incluir legenda de vídeo carregada como canvas, conteúdo de iframe ou texto que não esteja exposto pela página; nesse caso, compartilhe uma transcrição/captura manualmente.

## Chrome, Edge e Firefox desktop

- Chrome/Edge: abra `chrome://extensions` ou `edge://extensions`, ative **Modo do desenvolvedor** e escolha **Carregar sem compactação**; selecione esta pasta.
- Firefox: abra `about:debugging#/runtime/this-firefox`, escolha **Carregar extensão temporária** e selecione `manifest.json`.
- Abra o TikTok, entre no vídeo, clique no ícone da extensão, revise e copie a prévia. Depois cole no chat do JARVIS.

O navegador solicita acesso à aba atual somente após o clique na extensão (`activeTab`). Para encerrar, remova a extensão pela página de extensões do navegador.

## Android

A extensão de desktop não é instalável no Chrome Android padrão. No telefone, use o compartilhamento do próprio navegador/app para enviar texto selecionado ao JARVIS quando o app aparecer como destino; compartilhar apenas o vídeo normalmente envia apenas o link. O JARVIS Android pede confirmação e deixa o texto como rascunho: não envia nada à conversa até você tocar em Enviar.
