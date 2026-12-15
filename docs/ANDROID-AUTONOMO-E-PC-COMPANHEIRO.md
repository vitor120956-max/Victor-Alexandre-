# JARVIS Android autônomo + PC como companheiro

**Decisão confirmada pelo dono em 15/12/2026.** O dono pediu três modos: celular independente; celular→PC; PC→celular. Também pediu que o controle PC→celular considere notas/lembretes, aviso/toque, abrir app/página, volume, rolagem/gestos, tela dividida/dois apps, curtir/abrir comentários/salvar mídia/compartilhar. Este documento registra o objetivo; não significa que a migração ou esses controles já foram implementados.

## Objetivo

O APK deve funcionar no celular sem depender do PC para as funções centrais. O JARVIS poderá sincronizar dados selecionados com o Google Drive. Quando o PC estiver ligado e conectado, haverá comunicação nos dois sentidos: o celular poderá pedir ações Windows e o JARVIS do PC poderá encaminhar pedidos ao Android pareado. O PC é opcional para uso móvel, mas continua sendo um executor de capacidades que só existem no Windows.

## Estado atual — importante

A release assinada `0.105.8-auto-update` é um cliente Android/WebView: carrega a interface e a API do servidor JARVIS que roda no PC. O Google Drive é, nesta instalação, uma pasta sincronizada pelo Google Drive para computador no PC. O APK atual **não** autentica no Drive nem funciona de forma autônoma se o servidor do PC estiver desligado.

A base já tem operações de PC no backend, incluindo abrir sites/programas permitidos e desligar/hibernar. O desligamento já tem confirmação, atraso e comando de cancelamento no backend; a futura ponte Android→PC precisa preservar esses controles, não contorná-los.

## Comportamento desejado

1. **Celular sem PC:** abrir o app, conversar e usar as funções locais que forem migradas. Notas, lembretes e conversas devem permanecer no armazenamento local do aparelho. O que precisar de Drive/IA externa ainda exige internet; “autônomo” significa não depender do servidor do PC, não funcionar sem rede para serviços de nuvem.
2. **Drive:** o app deve obter autorização Google explícita no próprio aparelho e acessar só os arquivos/pastas necessários. A sincronização deve ter estado visível, tratamento de conflitos e opção de desconectar/remover os dados locais. Não colocar tokens no Git, em logs ou no chat.
3. **Celular→PC:** permitir pedidos móveis para capacidades Windows específicas, inicialmente na rede local confiável. Exemplos confirmados: abrir um site/programa permitido, fazer uma pesquisa no navegador do PC, registrar uma nota e desligar o PC. Para desligamento, exigir confirmação separada, mostrar atraso/cancelamento e nunca executar só por uma frase ambígua.
4. **PC→celular:** permitir que o JARVIS do PC envie tarefas ao Android pareado. Prioridades solicitadas: criar nota/lembrete; enviar notificação ou tocar som para chamar/localizar; abrir app ou página; ajustar volume, rolar/gesticular na tela, alternar ou tentar dividir tela e usar dois apps; em apps visíveis, curtir, abrir comentários, salvar mídia pelas opções oficiais do app e compartilhar. O app deve informar o que vai fazer e respeitar confirmação do Android. Ações que publicam, enviam ou compartilham externamente (curtir, comentar, compartilhar) exigem confirmação final no telefone, mostrando o destino/conteúdo; não executar em lote nem com tela bloqueada. Salvar música/vídeo só pelo recurso oficial disponibilizado pelo app, sem contornar DRM ou restrições. Acessibilidade só pode agir sobre a interface que o Android expõe; automação depende de o aparelho estar disponível/desbloqueado e de cada app oferecer controles acessíveis. Android pode exigir toque do usuário para abrir outro app ou janela dividida, e alguns apps não suportam tela dividida.
5. **Segurança bidirecional:** pareamento explícito e revogável entre aparelho e PC, autenticação nos dois sentidos e lista fechada de ações. Notas/lembretes podem ser enfileirados quando o telefone estiver offline; tarefas de interface expiram e nunca devem ser executadas mais tarde sem contexto/consentimento. O canal começa na rede local confiável; nenhum endpoint público no roteador, shell arbitrário, gravação/captura invisível ou controle irrestrito. Para acesso fora da rede doméstica, desenhar uma opção segura (por exemplo, VPN) em etapa própria — não expor a porta do PC à internet.
6. **Voz:** manter reconhecimento no aparelho quando possível. A escuta por palavra de ativação deve ser opt-in, ter controle liga/desliga e notificação persistente no Android; o Android pode limitar o serviço e o uso contínuo consome bateria. Durante a fala, permitir interrupção por comando de voz sem tratar o áudio do próprio JARVIS como nova solicitação. Selecionar entre vozes TTS instaladas em português; não prometer uma cópia exata da voz de um ator/personagem.

## Plano incremental

1. Inventariar o que já roda no frontend, no backend Python, no Windows e no Drive; separar funções locais, nuvem e PC.
2. Definir o núcleo móvel e seus dados locais, mantendo o servidor atual como opção durante a migração.
3. Empacotar a interface no APK e migrar primeiro as funções centrais e notas/lembretes, para que o app abra com o PC desligado.
4. Implementar login/autorização Google e sincronização seletiva com o Drive, com testes de desconexão, rede offline e conflitos.
5. Criar o pareamento revogável e canal autenticado bidirecional entre agente Windows e app Android, inicialmente apenas na rede local.
6. Implementar primeiro ações seguras PC→celular (nota/lembrete, notificação/som, abrir app/página) e depois as ações de interface acessível. Curtir/comentar/compartilhar precisam de confirmação final no aparelho; validar tela dividida e gestos em cada Android/app compatível.
7. Integrar seleção de TTS e escuta/interrupção Android; compilar no GitHub Actions e testar cada ação no aparelho antes de publicar uma nova versão estável.

## Critérios de aceitação para chamar a migração de concluída

- Com o PC desligado, o APK abre e as funções locais migradas continuam utilizáveis.
- Com internet desligada, dados locais continuam acessíveis; o app informa que Drive e IA de nuvem estão indisponíveis, sem perder alterações.
- Depois que a rede volta, a sincronização com a conta/pasta autorizada funciona sem duplicar ou sobrescrever silenciosamente alterações conflitantes.
- PC desligado/inacessível não bloqueia conversa e recursos móveis; a interface informa claramente que uma ação de PC não pode ser executada.
- Ação em qualquer sentido exige pareamento válido e autorização por capacidade; desligamento do PC pode ser cancelado no prazo exibido.
- Ação Android que publica, envia ou compartilha conteúdo apresenta resumo/destino e espera confirmação no telefone; nenhuma ação de UI fica enfileirada para rodar depois sem consentimento.
- Gestos, volume, alternância/divisão de tela e tarefas em dois apps só são considerados suportados quando o Android/aplicativo os expõe; não há automação invisível com aparelho bloqueado.
- Escuta contínua só funciona depois de ativação explícita e pode ser encerrada pelo app/notificação; nenhuma gravação contínua é salva.
- Teste em aparelho confirma voz escolhida, ativação e interrupção durante TTS; nenhuma release é declarada estável antes de build, assinatura e teste físico.

## Fora do escopo sem nova autorização

- Abrir porta do roteador ou deixar o agente do PC exposto à internet.
- Ler todo o Drive por padrão, acessar conteúdo sem consentimento ou enviar áudio bruto ao PC/IA.
- Executar shell/comandos arbitrários no Windows ou comandos de interface sem limites/consentimento no Android.
- Curtir, comentar, publicar, enviar ou compartilhar conteúdo externamente sem confirmação específica no telefone.
- Contornar DRM, paywalls ou restrições do app para salvar mídia.
- Instalar atualizações silenciosamente ou desligar o PC sem uma etapa de confirmação visível.
