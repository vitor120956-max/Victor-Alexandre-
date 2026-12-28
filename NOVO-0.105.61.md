# JARVIS Android 0.105.61 — rastreador local do fluxo de voz e ações

## O que entrou

- A conversa Android ganhou **Iniciar diagnóstico**, **Copiar relatório** e **Apagar diagnóstico**. O registro só começa após toque explícito no botão e acompanha o uso real seguinte do JARVIS — inclusive a tentativa de voz depois que um app externo já está aberto.
- Uma trilha local correlaciona início/retomada do serviço foreground, permissão, pedido CAMCORDER, disponibilidade e callbacks do ASR offline, níveis PCM agregados, resultado parcial/final/erro, despacho pela ponte nativa/WebView, callback JS, fase da conversa, classificação local do comando e respostas da Acessibilidade.
- Para busca no YouTube/ReVanced, o relatório registra contagem de campos de busca/resultados, foco, aceitação/recusa de `ACTION_SET_TEXT`, envio da busca e clique único aceito/recusado. Não guarda o termo, o rótulo visível nem o conteúdo da tela.
- A análise automática do relatório aponta o último limite comprovado (captura/sinal, ASR, ponte/WebView, callback/conversa, interpretação ou Acessibilidade). É evidência de eventos do código, não prova de que o usuário falou nem de que a reprodução começou.

## Privacidade e limites

- O registro é opt-in, fica no armazenamento privado do app, é limitado a 300 eventos e expira em 24 horas; o botão **Apagar diagnóstico** remove imediatamente os dados.
- Não grava nem copia áudio, transcrição, tela, contato, mensagem, token, cookie, OTP/MFA, identificador de aparelho ou dados de conta. Eventos guardam códigos/etapas, horários, contagens e pico PCM; o relatório só sai do telefone após o usuário tocar em **Copiar relatório** e escolher onde colar.
- O modo não inicia microfone nem executa uma ação de teste. Ele observa a próxima interação real. Para confirmar a rota completa, o usuário inicia o registro, reproduz o fluxo que falha após abrir o app, retorna ao JARVIS e copia o relatório. Este chat não recebe telemetria automática do telefone.
- CAMCORDER foi preservado. Nenhum clique ou preenchimento ambíguo foi liberado; a automação de mídia continua exigindo controles únicos acessíveis.

## Validação

- A validar nesta preparação: contratos estáticos Android, testes web, build embutido e `git diff --check`.
- O sandbox pode não ter JDK; o build/JUnit Android deve ser confirmado pelo CI antes da publicação assinada. Nenhum teste físico foi feito nesta etapa, então a causa do problema no aparelho continua desconhecida até haver um relatório de uso real.
