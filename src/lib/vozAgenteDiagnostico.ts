/**
 * 0.105.66 — agente de diagnóstico do fluxo de voz e comando (PC).
 *
 * O dono está testando o JARVIS no PC e quer saber, ao final de cada pedido
 * falado ou digitado: o que funcionou, o que não funcionou, qual rota/função
 * cada etapa usou, e **onde a rota saiu de contexto ou se perdeu** — ou seja,
 * quando o que foi executado não correspondeu à ordem pedida.
 *
 * Este módulo é um **observador**: não abre microfone, não reconhece, não
 * envia comandos. Os pontos de entrada do fluxo (orbe, escuta contínua,
 * campo de texto, envio) registram eventos aqui. A análise é pura — por
 * isso os testes cobrem a lógica inteira sem DOM nem rede.
 *
 * Escopo PC: a captura e o reconhecimento do PC passam pela Web Speech API
 * do navegador (Chrome/Edge). O caminho CAMCORDER do Android é outro e não
 * passa por este agente — a captura/vida do áudio do PC permanece
 * independente, e a regra CAMCORDER do celular não é tocada.
 *
 * Cada evento carrega a `rota` que o gerou (nome da função), para o
 * relatório responder "qual rota tal função usa". A análise detecta:
 *
 * - **O que funcionou**: etapas que concluíram com sucesso.
 * - **O que não funcionou**: etapas que falharam ou ficaram perdidas.
 * - **Contexto**: eventos fora de contexto — reconhecimento sem ativação,
 *   envio sem reconhecimento, resposta sem envio, reconhecedor abortado
 *   enquanto a ordem ainda não havia sido cumprida.
 * - **Ordem**: se os pedidos (falados/digitados) foram executados na ordem
 *   em que chegaram, ou se algum foi perdido/desordenado.
 */

export type Etapa =
  | 'ativacao'
  | 'reconhecimento'
  | 'envio'
  | 'processamento'
  | 'resposta'
  | 'falha'
  | 'contexto'
  | 'ordem';

export type Estado = 'ok' | 'falhou' | 'perdeu' | 'fora-contexto' | 'aguardando';

export type Origem = 'falado' | 'digitado';

export interface EventoDoAgente {
  /** Identificador sequencial dentro da sessão. */
  id: number;
  /** Milissegundos desde o início da sessão. */
  t: number;
  etapa: Etapa;
  /** Nome da rota/função que gerou o evento (ex.: 'useSpeechInput.start'). */
  rota: string;
  estado: Estado;
  detalhe?: string;
  /** Texto relevante: o que foi reconhecido ou o comando enviado. */
  texto?: string;
  origem?: Origem;
}

/** Uma sessão de teste: uma sequência de eventos logueados pelo agente. */
export interface SessaoDeDiagnostico {
  iniciadoEm: number;
  eventos: EventoDoAgente[];
  /** Contagem de pedidos na ordem em que chegaram (falados + digitados). */
  pedidos: { texto: string; origem: Origem; id: number }[];
}

export interface RelatorioDeDiagnostico {
  total: number;
  oQueFuncionou: EventoDoAgente[];
  oQueNaoFuncionou: EventoDoAgente[];
  /** Rota usada por cada etapa que ocorreu (a primeira ocorrência). */
  rotaPorEtapa: Partial<Record<Etapa, string>>;
  /** Eventos marcados como fora de contexto. */
  foraDeContexto: EventoDoAgente[];
  /** Análise de ordem dos pedidos vs execução. */
  ordem: OrdemAnalisada;
  resumo: string;
}

export interface OrdemAnalisada {
  /** Os pedidos na ordem em que o usuário fez (falado/digitado). */
  pedidos: { texto: string; origem: Origem }[];
  /** Os envio/resposta na ordem em que ocorreram. */
  execucoes: { texto: string; origem: Origem; etapa: Etapa }[];
  /** Pedido(s) que não tiveram envio/resposta correspondente. */
  perdidos: { texto: string; origem: Origem }[];
  /** O pedido cuja execução saiu da ordem (desordenado). */
  desordenado: { texto: string; origem: Origem } | null;
  /** true quando a ordem dos pedidos foi seguida pela execução. */
  ordemSeguida: boolean;
}

let sessao: SessaoDeDiagnostico | null = null;
let proximoId = 1;
let agora: () => number = () => Date.now();

/** Testes injectam um relógio; produção usa `Date.now`. */
export function definirRelogio(relogio: (() => number) | null): void {
  agora = relogio ?? (() => Date.now());
}

/** Inicia (ou reinicia) uma sessão de teste. */
export function iniciarSessao(): SessaoDeDiagnostico {
  sessao = { iniciadoEm: agora(), eventos: [], pedidos: [] };
  proximoId = 1;
  return sessao;
}

/** Finaliza a sessão e devolve o relatório analisado. */
export function finalizarSessao(): RelatorioDeDiagnostico {
  const s = sessao;
  if (!s) return relatorioVazio();
  const eventos = s.eventos;
  sessao = null;
  return analisar(eventos, s.pedidos);
}

/** Registrar um evento. `t` é relativo ao início da sessão. */
export function registrarEvento(
  etapa: Etapa,
  rota: string,
  estado: Estado,
  opts: { detalhe?: string; texto?: string; origem?: Origem } = {},
): EventoDoAgente | null {
  if (!sessao) return null;
  const ev: EventoDoAgente = {
    id: proximoId++,
    t: agora() - sessao.iniciadoEm,
    etapa,
    rota,
    estado,
    detalhe: opts.detalhe,
    texto: opts.texto,
    origem: opts.origem,
  };
  sessao.eventos.push(ev);
  return ev;
}

/** Registra um pedido falado ou digitado, na ordem em que chegou. */
export function registrarPedido(texto: string, origem: Origem): EventoDoAgente | null {
  if (!sessao) return null;
  const ev = registrarEvento('envio', 'agente.registrarPedido', 'aguardando', {
    texto,
    origem,
  });
  sessao.pedidos.push({ texto, origem, id: ev?.id ?? 0 });
  return ev;
}

/** Limpa a sessão atual (sem produzir relatório). */
export function limparSessao(): void {
  sessao = null;
  proximoId = 1;
}

export function sessaoAtual(): SessaoDeDiagnostico | null {
  return sessao;
}

function relatorioVazio(): RelatorioDeDiagnostico {
  return {
    total: 0,
    oQueFuncionou: [],
    oQueNaoFuncionou: [],
    rotaPorEtapa: {},
    foraDeContexto: [],
    ordem: {
      pedidos: [],
      execucoes: [],
      perdidos: [],
      desordenado: null,
      ordemSeguida: true,
    },
    resumo: 'Sem eventos registrados nesta sessão.',
  };
}

function analisar(
  eventos: EventoDoAgente[],
  pedidos: { texto: string; origem: Origem; id: number }[],
): RelatorioDeDiagnostico {
  const oQueFuncionou = eventos.filter((e) => e.estado === 'ok');
  // `fora-contexto` é contado só na categoria de contexto, não duplicado aqui.
  const oQueNaoFuncionou = eventos.filter(
    (e) => e.estado === 'falhou' || e.estado === 'perdeu',
  );
  const foraDeContexto = eventos.filter((e) => e.estado === 'fora-contexto');

  const rotaPorEtapa: Partial<Record<Etapa, string>> = {};
  for (const ev of eventos) {
    if (!rotaPorEtapa[ev.etapa]) rotaPorEtapa[ev.etapa] = ev.rota;
  }

  const ordem = analisarOrdem(eventos, pedidos);

  return {
    total: eventos.length,
    oQueFuncionou,
    oQueNaoFuncionou,
    rotaPorEtapa,
    foraDeContexto,
    ordem,
    resumo: montarResumo(oQueFuncionou, oQueNaoFuncionou, foraDeContexto, ordem),
  };
}

/**
 * Análise de ordem: os pedidos (falados/digitados) foram executados na
 * ordem em que chegaram, ou algum foi perdido/desordenado?
 *
 * Uma "execução" é um envio com estado que não é `aguardando` (ou seja,
 * o comando efetivamente partiu) ou uma resposta concluída. Se a sequência
 * de execução não encaixar na sequência de pedidos, o pedido extra ou
 * faltante é a perda/desordeno.
 */
function analisarOrdem(
  eventos: EventoDoAgente[],
  pedidos: { texto: string; origem: Origem; id: number }[],
): OrdemAnalisada {
  const envioConcluido = eventos.filter(
    (e) => e.etapa === 'envio' && e.estado !== 'aguardando' && e.texto,
  );
  const respostas = eventos.filter((e) => e.etapa === 'resposta' && e.estado === 'ok' && e.texto);
  const execucoes = [
    ...envioConcluido.map((e) => ({
      texto: e.texto ?? '',
      origem: e.origem ?? 'falado',
      etapa: 'envio' as Etapa,
    })),
    ...respostas.map((e) => ({
      texto: e.texto ?? '',
      origem: e.origem ?? 'falado',
      etapa: 'resposta' as Etapa,
    })),
  ];

  const pedidosLista = pedidos.map((p) => ({ texto: p.texto, origem: p.origem }));

  // Caso sem pedidos registrados: não há ordem a violar.
  if (pedidosLista.length === 0) {
    return { pedidos: [], execucoes, perdidos: [], desordenado: null, ordemSeguida: true };
  }

  // Encaixa as execuções na sequência de pedidos, na ordem.
  const perdidos: { texto: string; origem: Origem }[] = [];
  let cursor = 0;
  let desordenado: { texto: string; origem: Origem } | null = null;

  for (const exec of execucoes) {
    const corresponde = cursor < pedidosLista.length
      && textoIgual(exec.texto, pedidosLista[cursor].texto);
    if (corresponde) {
      cursor += 1;
    } else {
      // A execução não corresponde ao próximo pedido: ela saiu da ordem.
      if (!desordenado) desordenado = { texto: exec.texto, origem: exec.origem };
    }
  }
  // O que restou no final da fila de pedidos não foi executado.
  for (let i = cursor; i < pedidosLista.length; i += 1) {
    perdidos.push(pedidosLista[i]);
  }

  const ordemSeguida = perdidos.length === 0 && desordenado === null;
  return { pedidos: pedidosLista, execucoes, perdidos, desordenado, ordemSeguida };
}

/** Comparação tolerante: o reconhecimento pode insetar espaços/caixa. */
function textoIgual(a: string, b: string): boolean {
  return a.trim().toLowerCase() === b.trim().toLowerCase();
}

function montarResumo(
  funcionaram: EventoDoAgente[],
  naoFuncionaram: EventoDoAgente[],
  foraContexto: EventoDoAgente[],
  ordem: OrdemAnalisada,
): string {
  const partes: string[] = [];
  partes.push(`${funcionaram.length} etapa(s) funcionaram`);
  if (naoFuncionaram.length) {
    partes.push(`${naoFuncionaram.length} não funcionaram`);
  }
  if (foraContexto.length) {
    partes.push(`${foraContexto.length} fora de contexto`);
  }
  if (!ordem.ordemSeguida) {
    if (ordem.desordenado) {
      partes.push(
        `a ordem saiu do pedido: "${ordem.desordenado.texto}" executado fora da sequência`,
      );
    }
    if (ordem.perdidos.length) {
      partes.push(
        `pedido(s) perdido(s): ${ordem.perdidos.map((p) => `"${p.texto}"`).join(', ')}`,
      );
    }
  } else if (ordem.pedidos.length) {
    partes.push(`a ordem de ${ordem.pedidos.length} pedido(s) foi seguida`);
  }
  return partes.join('; ') + '.';
}

/** Nome da rota por etapa, para o relatório responder "qual rota usa". */
export const ROTA_POR_ETAPA: Partial<Record<Etapa, string>> = {
  ativacao: 'orbe/botão de voz ou palavra de ativação',
  reconhecimento: 'Web Speech API do navegador (Chrome/Edge)',
  envio: 'enviarPorVoz / sendMessage',
  processamento: 'AppContext (IA/Python skill)',
  resposta: 'fala do JARVIS (TTS)',
  falha: 'vozDiagnostico (classificação da falha)',
  contexto: 'agente de diagnóstico (verificação de contexto)',
  ordem: 'agente de diagnóstico (verificação de ordem)',
};
