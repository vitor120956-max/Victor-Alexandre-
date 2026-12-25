# JARVIS 0.105.47 — para o microfone ao remover JARVIS dos Recentes

## Incidente observado

Em 2026-12-25, o usuário informou que o indicador do microfone continuava aceso depois de fechar JARVIS. A captura de Quick Settings exibe o indicador de privacidade Android verde, que indica microfone ativo naquele instante; a captura sozinha não revela qual app é o proprietário. A inspeção do código encontrou uma explicação concreta possível: `JarvisListeningService.onTaskRemoved()` registrava que a sessão continuava ativa, sem cancelar CAMCORDER nem encerrar a sessão quando a tarefa era removida.

## Mudanças

- `JarvisListeningService.onTaskRemoved()` agora trata remover a tarefa do JARVIS em Recentes como encerramento: invalida reinícios, cancela CAMCORDER, encerra a sessão de Acessibilidade, registra “Desligada” e para o foreground service.
- `MainActivity.onDestroy()` envia o comando de parada se a Activity estiver realmente terminando e o serviço estiver ativo, para cobrir saída pelo botão Voltar sem interferir na troca normal para app externo.
- O callback de conclusão gerado por `capture.cancel()` não pode substituir depois o diagnóstico “Desligada” nem reiniciar captura.
- Só remover JARVIS de Recentes encerra. Alternar normalmente do JARVIS ao app externo aprovado mantém a tarefa no histórico e a conversa contextual segue ativa. A notificação ainda oferece **Encerrar conversa**.
- Versão incrementada para `0.105.47`; gates de confirmação para abrir app/enviar mensagem, CAMCORDER e ASR offline permanecem.

## Teste e limites

O novo contrato verifica o código-fonte e não comprova o estado de microfone no Android. Validar fisicamente no Galaxy A34: (1) iniciar conversa e alternar para ReVanced — o microfone deve continuar disponível; (2) voltar a Recentes e remover a tarefa JARVIS — notificação e indicador devem desaparecer; (3) se o indicador verde ficar, tocar nele para identificar o app que ainda usa o microfone. Não confundir saída de uma tela com encerramento de sessão; para parar sem remover a tarefa, usar **Encerrar conversa** na notificação.

Validação local concluída: 664 testes web/33 arquivos, 22 contratos Android, build embutido 179 arquivos/2,20 MB, manifesto 1.112 arquivos e diff-check passaram. Android CI Full/BankSafe Debug e Release unsigned passou no run [51795649692](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51795649692); artifact `jarvis-android-apk-variants` ID `17852830766` (expira em 2027-01-24). A build não confirma que o indicador desaparece nem substitui validação física.