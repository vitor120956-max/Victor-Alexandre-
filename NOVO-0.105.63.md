# JARVIS Android 0.105.63 — diagnóstico local correlacionado por fase e tentativa

## Evidência e razão

O relatório físico 0.105.62 mostrava duas fases misturadas: uma recuperação parcial allowlisted levou ao fluxo de confirmação/abertura do ReVanced, mas tentativas depois da abertura voltaram a `resultado_final_vazio`/`no-match`. Também havia `stop` repetidos sem origem. O resumo não separava abertura do app, ASR pós-abertura, entrega/roteamento e encerramento. Não havia evidência de que o problema pós-abertura fosse uma falha da Acessibilidade.

## Mudanças desta versão

- O diário local ganha ID aleatório curto de sessão, sequência monotônica dos eventos, fase allowlisted do fluxo e ID sequencial de tentativa (`T01`, `T02`...). Cada linha permite correlacionar serviço, ponte, WebView, callback e ação sem conteúdo de fala.
- Fases explícitas: inicial, solicitação de abertura, confirmação, abertura, pós-abertura, ação de mídia e encerramento. O classificador prioriza o padrão “app aberto + no-match pós-abertura + nenhum final/encaminhamento pós-abertura” e diz que a evidência está antes do roteamento; recuperação de parcial não é tratada como ASR final nem como ação concluída.
- PCM conserva os totais da janela e agora resume pico, quantidade de intervalos e zeros por tentativa ao encerrá-la; o nível do PCM não é prova de que a voz foi compreendida.
- Cada cancelamento/encerramento da captura registra categoria e origem; os pedidos de parada conhecidos distinguem notificação, botão/mudo, fim do chat, saída da Activity, política de app protegido e troca de app-alvo. `onDestroy` sem solicitação explícita é descrito como causa ainda não determinada, não como “parada do Android” presumida.
- A interface atualiza a orientação de diagnóstico: iniciar o diário, fazer uma abertura e uma única ordem pós-abertura e copiar o relatório. CAMCORDER permanece obrigatório; nenhuma gravação, transcrição, tela, envio remoto, ADB ou pareamento é introduzido. Retenção local continua limitada a 24 h e 300 eventos.

## Validação local e CI

- `npm run test:web`: 665 testes/33 arquivos passaram. `.venv/bin/python -m pytest server/tests/test_android_contratos.py server/tests/test_regras_do_projeto.py -q`: 36 testes passaram.
- `npm run build:embutido`: TypeScript + 1.753 módulos, 118 chunks/179 arquivos, 2,21 MB; maior JS 499.295 bytes, abaixo do limite de 500.000.
- `python scripts/gerar-manifesto.py`: gerou 1.138 entradas para 0.105.63; `--conferir`, `git diff --cached --check` e `git diff --check` passaram.
- Build Android CI [52334144939](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52334144939) passou JUnit `testFullDebugUnitTest` e as variantes Full/BankSafe Debug + Release unsigned. PR [#40](https://github.com/vitor120956-max/Victor-Alexandre-/pull/40) foi mesclado em `7af1090d36721af8d3b4bd3e7463042823e799d0`.

## Publicação assinada

- Workflow [52334715574](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52334715574) passou builds Release assinadas Full/BankSafe, validação de applicationId/versionCode/versionName, continuidade do certificado estável, publicação versionada e atualização do canal `android-latest`.
- Release [android-v0.105.63-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.63-auto-update), versionCode `105063`. APK Full: 51.440.347 bytes, SHA-256 `1cddf61006ac11ac87374e55841614956e4f4342328f57830b997b0169f24882`; BankSafe: 51.440.243 bytes, SHA-256 `ceabf06e7eec7a088155c2901ee60162000addd79a8a2e1bb2ab67d29fc700f6`; manifesto 244 bytes, SHA-256 `e1691e1e2ea5dec22c37997cdd5ae91b8babef03502dd196035efc74f82c4257`. A API confirma que `android-latest` tem o mesmo digest do manifesto versionado.
- A versão melhora observabilidade e classificação; **não altera o reconhecedor, parâmetros acústicos ou fonte CAMCORDER** e não corrige por si só o `no-match` pós-abertura.

## Passo a passo de reteste físico após a release assinada

1. No JARVIS já instalado, aceite a atualização pelo aviso normal do app e a confirmação de instalação do Android; não use APK Debug nem instale artefato manual. Confirme que o relatório identifica `0.105.63-auto-update`.
2. Abra a conversa no JARVIS e toque em **Iniciar diagnóstico**. O diário é local/opt-in; não ativa a captura sozinho.
3. Use o fluxo habitual de abrir YouTube ReVanced e confirmar. Isso é um controle do fluxo de abertura já conhecido; não é necessário fazer várias confirmações.
4. Depois que o JARVIS terminar de falar e a notificação indicar conversa ativa/escuta CAMCORDER, diga **uma única ordem curta e não destrutiva** que queira testar no ReVanced (por exemplo, uma ordem simples de mídia). Não fale durante a fala do JARVIS nem repita a ordem enquanto a captura estiver retomando.
5. Aguarde alguns segundos para uma resposta/ação. Se a conversa encerrar ou a escuta ficar desligada, **não reinicie nem repita o comando**: a origem do stop é parte da evidência.
6. Volte ao chat do JARVIS, toque em **Copiar relatório** e cole o texto nesta conversa. Junto, informe apenas qual era a ordem pretendida e se viu resposta/ação no ReVanced; não precisa enviar áudio, vídeo ou captura de tela.

O novo relatório deve mostrar sessão, sequência, fase (`pos_abertura` etc.), tentativa (`T01`, `T02`...), métricas PCM por tentativa e origem de `stop`/cancel quando conhecida. Se houver `no-match` pós-abertura, isso ainda aponta para a etapa de finalização ASR; só investigar roteamento se houver evidência de resultado final entregue nessa fase. Não usar outro microfone, ADB, pareamento ou gravar áudio.
