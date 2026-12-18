# Spec: planejador por modelo no Maestro

**Status: proposta; não implementada.** O Maestro atual continua declarativo e determinístico. Este documento descreve uma futura integração sem alterar o contrato de `maestro.planejar` nem `maestro.executar`.

## Objetivo e fronteira de confiança

O modelo pode sugerir uma sequência de chamadas a skills conhecidas. Não executa tools, não cria skills, não escolhe comandos livres e não aprova efeitos colaterais. A saída do modelo é dado não confiável; o Maestro e o registry continuam sendo a autoridade.

O fluxo teria duas operações distintas:

1. **Propor:** receber pedido e contexto expressamente permitido; pedir JSON estruturado ao modelo; validar o documento inteiro; devolver plano, avisos e falhas de validação para revisão.
2. **Executar:** usar o mecanismo já existente, com autorização explícita para os passos com efeito e confirmação da API/UI exigida por cada skill. Receber um plano do modelo nunca define `autorizar=true`, `confirmed=true` nem uma confirmação do Serviço de Acessibilidade.

A rota determinística atual continua sendo o padrão e fallback. A rota por modelo só é chamada mediante escolha explícita do usuário; falha do modelo não dispara execução nem converte automaticamente o pedido em ação.

## Contrato JSON proposto

Formato fechado, sem Markdown/fences, sem chaves adicionais:

```json
{
  "version": 1,
  "steps": [
    {
      "skill": "files.read",
      "input": { "path": "notas/plano.md" },
      "reason": "Ler o material indicado antes de resumir"
    }
  ],
  "summary": "Ler o arquivo e preparar um resumo para revisão"
}
```

Regras de validação, antes de executar qualquer passo:

- `version` deve ser exatamente `1`; `steps` deve ter de 1 a um teto curto configurado pelo servidor; `summary` e `reason` têm limites de tamanho.
- Cada `skill` precisa existir no `SkillRegistry` carregado para aquela instalação. IDs fora do catálogo são rejeitados — sem alias, shell, Python, URL de ferramenta ou criação dinâmica.
- Cada `input` é validado integralmente pelo `input_model` da skill (`extra="forbid"` quando o modelo de entrada o declara). Erro em um único passo rejeita o plano inteiro; nenhum passo anterior roda.
- O validador recalcula `side_effects`, `requires_confirmation`, `dry_run_supported` e campos de autorização a partir da definição real da skill. Não aceita essas capacidades declaradas pelo modelo.
- Dependências entre passos e interpolação de saídas só podem usar a linguagem mínima já interpretada pelo Maestro. Sem expressão, template arbitrário, import ou avaliação de código.
- O limite de tamanho, passos, tokens/custo e timeout é aplicado antes da chamada ao modelo e novamente depois do parse. JSON inválido ou resposta truncada é recusa fechada.
- O resultado validado é mostrado como proposta. Execução é uma chamada posterior separada, sujeita às confirmações existentes. Replanejar invalida qualquer aprovação antiga.

## Contexto visual em degraus

Enviar contexto não textual é uma opção separada, desligada por padrão. A ordem de preferência:

1. **Somente pedido textual** — padrão e suficiente para o Maestro atual.
2. **Texto sanitizado da árvore de acessibilidade** — opção explícita para uma tarefa que dependa da tela. Capturar somente o app/janela escolhidos, limitar profundidade e caracteres, remover campos marcados como senha e evitar nomes de pacote, notificações e conteúdo fora do alvo sempre que detectável. Mostrar uma prévia local do conteúdo e pedir consentimento antes de enviá-lo ao provedor. A árvore pode conter dados pessoais mesmo depois da sanitização.
3. **Imagem** — não tentar se a árvore textual for suficiente. Exige seleção explícita de “usar imagem nesta solicitação”, prévia da captura e confirmação do envio ao provedor. Captura localmente só a janela/app ativo escolhido; aplicar corte/redação local quando possível; nunca inferir consentimento de uma confirmação anterior. Não guardar a imagem após a requisição, salvo opção separada e explícita.

Se árvore ou imagem não estiver disponível, o modelo recebe apenas o pedido textual e a limitação é informada. Um modelo que não suporte a modalidade pedida é recusado antes do upload. O provedor, o modelo, o custo estimado, o fato de que conteúdo sai do dispositivo e o botão de cancelar precisam estar visíveis antes do envio. Segredos, campos de senha, notificações e apps excluídos pelo usuário não podem ser enviados.

## Critérios de aceite para implementação futura

- Um modelo propondo skill inexistente, chave extra, input inválido ou passo acima do limite não executa nenhuma skill.
- Plano válido não é executado só por ter sido gerado; `autorizar` e confirmação continuam falsos/ausentes até decisão separada do usuário.
- Testes demonstram que planner nenhum alcança o clique de envio do Serviço de Acessibilidade e não pode preencher sua confirmação pendente.
- A opção padrão não captura árvore nem imagem; escolher árvore nunca envia pixels; escolher imagem exige consentimento novo e específico para aquela captura.
- Logs e erros não guardam chave, texto confidencial, árvore completa ou imagem; o provedor/modelo e os limites de retenção são informados.
- Testes de contrato, política, privacidade, custo, acessibilidade e validação em dispositivo são separados. Testes de contrato não substituem validação de ações com efeitos reais.
