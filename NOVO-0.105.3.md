# 0.105.3 — controle remoto seguro do PC pelo JARVIS

O app JARVIS conectado ao servidor do PC agora encaminha comandos explicitamente destinados ao computador: `abre YouTube no PC`, `abre gov.br no computador`, `abre Drive no PC`, `abre Gmail no PC` e `desligar o PC`. Os sites são uma lista fechada de quatro endereços HTTPS — não há abertura de URL arbitrária. Sem “no PC”/“no computador”, a abertura continua no aparelho atual.

A abertura de site e as ações de energia pedem confirmação no chat. Corrigi o encadeamento para a resposta “sim” chegar à flag de confirmação da skill; uma nova mensagem que não confirma descarta a confirmação anterior, evitando que um “sim” tardio execute uma ordem antiga. O desligamento mantém o aviso de 60 segundos e pode ser cancelado com `cancelar desligamento`.

O servidor precisa estar no PC Windows, acessível ao celular pela rede local, com `JARVIS_HOST_PC=1`. Os testes automatizados passaram, com navegador e execução do agente substituídos por dublês. **Ainda falta validar no telefone e no PC reais**; nenhum site foi aberto e nenhum comando de energia foi executado durante esta implementação.

A leitura de e-mails do Gmail e os controles de música/volume no celular continuam para as próximas etapas.
