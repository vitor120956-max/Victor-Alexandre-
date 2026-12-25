# JARVIS 0.105.50 — comandos de mídia por voz fora da WebView

## Correção

- Em uma conversa explicitamente iniciada ao abrir YouTube/YouTube ReVanced, o resultado final reconhecido pelo serviço foreground é encaminhado diretamente ao serviço de Acessibilidade para comandos de mídia, mesmo quando a Activity/WebView do JARVIS está em segundo plano.
- A rota fica restrita a pedidos de música/mídia reconhecíveis e ao escopo do YouTube. Busca, seleção e reprodução continuam condicionadas ao app-alvo estar em primeiro plano; resultados ambíguos ou inacessíveis não são clicados.
- A notificação do microfone passa a refletir o estado do comando enquanto o usuário está no app externo. O resultado detalhado permanece na conversa e pode ser entregue quando o JARVIS voltar ao primeiro plano.
- Comandos fora desse conjunto continuam bufferizados para a conversa, sem serem interpretados como ações do player por engano.

## Limites e validação

O comando de mídia usa os textos/controles acessíveis do app e não garante seleção em telas sem rótulos acessíveis, conteúdo com anúncios ou resultados ambíguos. O contrato Android está coberto por teste estático; o ensaio de reprodução real no aparelho ainda é necessário.
