/**
 * Qual valor vai no campo `autorizacao` de uma skill de host.
 *
 * Regra única para toda a interface (era o bug da 0.74.0): o texto que a pessoa
 * digitou no chat **nunca** é token. Antes, o "sim, pode" que liberava a
 * confirmação ia junto como autorização e a skill recusava com "token inválido",
 * mesmo a pessoa estando na própria máquina.
 *
 * - modo dono ligado (JARVIS_HOST_CONFIAR_LOCAL=1): manda vazio. Quem decide é o
 *   servidor, que preenche o token sozinho quando a requisição vem do próprio PC —
 *   e continua exigindo token de qualquer outra máquina da rede.
 * - modo dono desligado: manda o token que está na tela.
 */
export function autorizacaoParaConfirmar(modoDono: boolean, hostToken: string | null | undefined): string {
  if (modoDono) return '';
  return (hostToken ?? '').trim();
}

/** Somente uma resposta curta e afirmativa libera a ação pendente. */
export function respostaAfirmaConfirmacao(texto: string): boolean {
  const valor = (texto || '')
    .trim()
    .replace(/[.!?,;:]+$/g, '')
    .trim()
    .replace(/\s+/g, ' ')
    .toLocaleLowerCase('pt-BR');
  // Resposta curta, sem verbo/objeto novo: “pode abrir o Gmail” não pode
  // confirmar por engano uma ordem pendente de desligamento.
  return /^(?:sim(?:,?\s+pode)?|pode|pd|pod|pode sim|isso|confirmo|autorizo|vai|manda|beleza|ok)$/.test(valor);
}

/**
 * WhatsApp send is stricter than opening an app: only an explicit spoken
 * “sim” (or “sim, pode enviar”) confirms. Generic “ok”/“pode” do not send.
 */
export function respostaConfirmacaoEnvioWhatsApp(texto: string): 'confirmar' | 'cancelar' | null {
  const valor = (texto || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .trim()
    .replace(/[.!?,;:]+/g, '')
    .trim()
    .replace(/\s+/g, ' ')
    .toLocaleLowerCase('pt-BR');
  if (/^(?:sim|sim pode enviar)$/.test(valor)) return 'confirmar';
  if (/^(?:nao|cancelar|cancela)$/.test(valor)) return 'cancelar';
  return null;
}

/** Respostas curtas aceitas apenas para a confirmação leve de abertura de app. */
export function respostaConfirmacaoAberturaApp(texto: string): 'confirmar' | 'cancelar' | null {
  const valor = (texto || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .trim()
    .replace(/[.!?,;:]+$/g, '')
    .trim()
    .replace(/\s+/g, ' ')
    .toLocaleLowerCase('pt-BR');
  if (/^(?:sim|pode|pd|pod|pode sim|sim pode|isso|ok)$/.test(valor)) return 'confirmar';
  if (/^(?:nao|cancelar|cancela)$/.test(valor)) return 'cancelar';
  return null;
}

/** Registra o pedido original quando o agente devolve uma confirmação pendente. */
export function pendenciaDeConfirmacao(acao: string, pedido: string): { pedido: string } | null {
  return acao === 'confirmar' ? { pedido } : null;
}
