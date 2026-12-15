# JARVIS Android autônomo + PC como companheiro

**Decisão confirmada pelo dono em 15/12/2026.** Este documento registra o próximo objetivo; não significa que a migração já foi implementada.

## Objetivo

O APK deve funcionar no celular sem depender do PC para as funções centrais. O JARVIS poderá sincronizar dados selecionados com o Google Drive. Quando o PC estiver ligado e conectado, o celular poderá pedir ações no PC por um canal separado e protegido. O PC é opcional para uso móvel, mas continua sendo um executor de capacidades que só existem no Windows.

## Estado atual — importante

A release assinada `0.105.8-auto-update` é um cliente Android/WebView: carrega a interface e a API do servidor JARVIS que roda no PC. O Google Drive é, nesta instalação, uma pasta sincronizada pelo Google Drive para computador no PC. O APK atual **não** autentica no Drive nem funciona de forma autônoma se o servidor do PC estiver desligado.

A base já tem operações de PC no backend, incluindo abrir sites/programas permitidos e desligar/hibernar. O desligamento já tem confirmação, atraso e comando de cancelamento no backend; a futura ponte Android→PC precisa preservar esses controles, não contorná-los.

## Comportamento desejado

1. **Celular sem PC:** abrir o app, conversar e usar as funções locais que forem migradas. Notas, lembretes e conversas devem permanecer no armazenamento local do aparelho. O que precisar de Drive/IA externa ainda exige internet; “autônomo” significa não depender do servidor do PC, não funcionar sem rede para serviços de nuvem.
2. **Drive:** o app deve obter autorização Google explícita no próprio aparelho e acessar só os arquivos/pastas necessários. A sincronização deve ter estado visível, tratamento de conflitos e opção de desconectar/remover os dados locais. Não colocar tokens no Git, em logs ou no chat.
3. **PC ligado:** permitir pedidos móveis para capacidades Windows específicas, inicialmente na rede local confiável. Exemplos confirmados: abrir um site/programa permitido, fazer uma pesquisa no navegador do PC, registrar uma nota e desligar o PC. Para desligamento, exigir confirmação separada, mostrar atraso/cancelamento e nunca executar só por uma frase ambígua.
4. **Segurança do PC:** pareamento explícito entre aparelho e PC; autenticação revogável; lista fechada de ações; nenhum endpoint público no roteador, shell arbitrário ou execução de texto livre. Para acesso fora da rede doméstica, desenhar uma opção segura (por exemplo, VPN) em etapa própria — não expor a porta do PC à internet.
5. **Voz:** manter reconhecimento no aparelho quando possível. A escuta por palavra de ativação deve ser opt-in, ter controle liga/desliga e notificação persistente no Android; o Android pode limitar o serviço e o uso contínuo consome bateria. Durante a fala, permitir interrupção por comando de voz sem tratar o áudio do próprio JARVIS como nova solicitação. Selecionar entre vozes TTS instaladas em português; não prometer uma cópia exata da voz de um ator/personagem.

## Plano incremental

1. Inventariar o que já roda no frontend, no backend Python, no Windows e no Drive; separar funções locais, nuvem e PC.
2. Definir o núcleo móvel e seus dados locais, mantendo o servidor atual como opção durante a migração.
3. Empacotar a interface no APK e migrar primeiro as funções centrais e notas/lembretes, para que o app abra com o PC desligado.
4. Implementar login/autorização Google e sincronização seletiva com o Drive, com testes de desconexão, rede offline e conflitos.
5. Criar o agente companheiro Windows com pareamento revogável e API local autenticada; ligar somente as capacidades aprovadas e cobrir cada uma com confirmação/testes.
6. Integrar seleção de TTS e escuta/interrupção Android; compilar no GitHub Actions e testar em aparelho antes de publicar uma nova versão estável.

## Critérios de aceitação para chamar a migração de concluída

- Com o PC desligado, o APK abre e as funções locais migradas continuam utilizáveis.
- Com internet desligada, dados locais continuam acessíveis; o app informa que Drive e IA de nuvem estão indisponíveis, sem perder alterações.
- Depois que a rede volta, a sincronização com a conta/pasta autorizada funciona sem duplicar ou sobrescrever silenciosamente alterações conflitantes.
- PC desligado/inacessível não bloqueia conversa e recursos móveis; a interface informa claramente que uma ação de PC não pode ser executada.
- Ação no PC exige pareamento válido e confirmação adequada; desligamento pode ser cancelado no prazo exibido.
- Escuta contínua só funciona depois de ativação explícita e pode ser encerrada pelo app/notificação; nenhuma gravação contínua é salva.
- Teste em aparelho confirma voz escolhida, ativação e interrupção durante TTS; nenhuma release é declarada estável antes de build, assinatura e teste físico.

## Fora do escopo sem nova autorização

- Abrir porta do roteador ou deixar o agente do PC exposto à internet.
- Ler todo o Drive por padrão, acessar conteúdo sem consentimento ou enviar áudio bruto ao PC/IA.
- Executar shell/comandos arbitrários no Windows.
- Instalar atualizações silenciosamente ou desligar o PC sem uma etapa de confirmação visível.
