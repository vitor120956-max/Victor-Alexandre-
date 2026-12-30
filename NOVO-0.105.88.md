# JARVIS Android — esclarecimento do caso “Tom de Voz” (sem nova build)

## O que ficou esclarecido

- **“Tom de voz” é o nome da música**, não um erro de transcrição. A usuária confirmou.
- Naquela tentativa o **relatório de diagnóstico estava desligado**, então não há evento do que o ASR entregou. Sem isso, não é possível afirmar se a frase chegou com o verbo “tocar” ou só com o nome.
- **Por que não respondeu como IA:** com verbo de mídia (“tocar …”), o pedido é consumido pela camada de Acessibilidade e vira `comando-midia`; ela executa e relata, não conversa. Sem verbo de mídia, a frase vai para o chat (`resultado_encaminhado_ao_chat`) e o modelo responde normalmente.
- **Na 0.105.87 isso muda para o caso dela:** dentro da conversa do YouTube, `tom de voz de marília mendonça` é aceito como nome de faixa (`consulta_de_midia_por_nome`) e vira busca — não depende mais do verbo.

## O que fazer no próximo teste

1. Ativar o **relatório de diagnóstico** antes de falar.
2. Confirmar a versão **0.105.87** no cabeçalho do relatório.
3. Dizer “tocar Tom de Voz de Marília Mendonça” **com** e **sem** o verbo “tocar”, na conversa do YouTube.
4. Enviar o relatório: os eventos `consulta_de_midia_por_nome`, `roteamento/resultado_encaminhado_ao_chat`, `busca_envio_observado`, `resultados_visiveis_*`, `toque_aceito` e `reproducao_confirmada_*` mostram exatamente onde o fluxo andou.

Sem essa evidência, nada é declarado corrigido.
