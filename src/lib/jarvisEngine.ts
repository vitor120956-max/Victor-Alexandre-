import type { Priority } from '../types';
import { normalizeText, todayISO } from './utils';

export type Intent =
  | { type: 'help' }
  | { type: 'greeting' }
  | { type: 'thanks' }
  | { type: 'identity' }
  | { type: 'ai:testar' }
  | { type: 'tempo:previsao'; cidade: string; quando: 'hoje' | 'amanha' }
  | { type: 'time' }
  | { type: 'date'; conferir?: string; amanha?: boolean; alvo?: string }
  | { type: 'calendario:feriados'; nome?: string; ano?: number; proximo?: boolean }
  | { type: 'jogo:analisar'; arquivo?: string; todos?: boolean }
  | { type: 'jogo:iphone' }
  | { type: 'status' }
  | { type: 'clear' }
  | { type: 'calculate'; expression: string }
  | { type: 'task:add'; title: string; priority: Priority; dueDate: string }
  | { type: 'task:list' }
  | { type: 'task:complete'; query: string }
  | { type: 'note:add'; content: string }
  | { type: 'note:list' }
  | { type: 'focus:start'; minutes: number }
  | { type: 'focus:pause' }
  | { type: 'focus:resume' }
  | { type: 'focus:stop' }
  | { type: 'focus:status' }
  | { type: 'web:search'; query: string }
  | { type: 'pesquisa:responder'; pergunta: string; fonte?: FonteWeb }
  | { type: 'agente:skills' }
  | { type: 'agente:executar'; pedido: string }
  | { type: 'agente:corrigir'; alvo: string }
  | { type: 'agente:pesquisar' }
  | { type: 'agente:esquecer'; pedido: string }
  | { type: 'host:token'; token: string }
  | { type: 'web:open'; destination: string; url: string }
  | { type: 'automation:summary' }
  | { type: 'automation:organize' }
  | { type: 'automation:backup' }
  | { type: 'voice:toggle' }
  | { type: 'python:analyze'; text: string }
  | { type: 'python:status' }
  | { type: 'legal:search'; query: string; documentId: string }
  | { type: 'legal:article'; documentId: string; article: string }
  | { type: 'legal:sources' }
  | { type: 'document:list' }
  | { type: 'document:read'; path: string }
  | { type: 'document:workspace' }
  | { type: 'files:organize' }
  | { type: 'engineering:workspace' }
  | { type: 'engineering:review'; code: string; language: string }
  | { type: 'engineering:webvitals'; lcpMs: number; inpMs: number; cls: number }
  | { type: 'planning:list' }
  | { type: 'planning:resume'; planId: string }
  | { type: 'planning:gate'; planId: string }
  | { type: 'planning:workspace' }
  | { type: 'reverse:inspect'; path: string }
  | { type: 'reverse:strings'; path: string }
  | { type: 'reverse:entropy'; path: string }
  | { type: 'reverse:analyze'; path: string }
  | { type: 'reverse:compare'; left: string; right: string }
  | { type: 'reverse:workspace' }
  | { type: 'lean:review'; diff: string }
  | { type: 'lean:audit'; path: string }
  | { type: 'lean:debt'; path: string }
  | { type: 'lean:workspace' }
  | { type: 'agency:workspace' }
  | { type: 'studio:workspace' }
  | { type: 'taste:workspace' }
  | { type: 'diagram:workspace' }
  | { type: 'career:workspace' }
  | { type: 'office:workspace' }
  | { type: 'browser:workspace' }
  | { type: 'estacao:workspace' }
  | { type: 'meeting:analyze'; transcript: string }
  | { type: 'changelog:generate'; commits: string; version: string }
  | { type: 'random:pick'; entries: string; count: number }
  | { type: 'unknown' };

const legalDocumentAliases: Record<string, string> = {
  constituicao: 'constituicao',
  'constituicao federal': 'constituicao',
  cf: 'constituicao',
  'codigo civil': 'codigo-civil',
  civil: 'codigo-civil',
  'lei 10406': 'codigo-civil',
  'lei 10 406': 'codigo-civil',
  'codigo penal': 'codigo-penal',
  penal: 'codigo-penal',
  'lei 2848': 'codigo-penal',
  clt: 'clt',
  'consolidacao das leis do trabalho': 'clt',
  'lei 5452': 'clt',
  eca: 'eca',
  'estatuto da crianca': 'eca',
  'estatuto da crianca e do adolescente': 'eca',
  'estatuto da crianca e adolescente': 'eca',
  'lei 8069': 'eca',
  cdc: 'cdc',
  'codigo de defesa do consumidor': 'cdc',
  'defesa do consumidor': 'cdc',
  'lei 8078': 'cdc',
  lgpd: 'lgpd',
  'lei geral de protecao de dados': 'lgpd',
  'lei geral de protecao de dados pessoais': 'lgpd',
  'lei 13709': 'lgpd',
  'marco civil': 'marco-civil',
  'marco civil da internet': 'marco-civil',
  'lei 12965': 'marco-civil',
};

function resolveLegalDocument(value: string): string | null {
  const normalized = normalizeText(value).replace(/[^a-z0-9]+/g, ' ').trim();
  return legalDocumentAliases[normalized] ?? null;
}

const destinations: Record<string, { label: string; url: string }> = {
  github: { label: 'GitHub', url: 'https://github.com' },
  youtube: { label: 'YouTube', url: 'https://www.youtube.com' },
  google: { label: 'Google', url: 'https://www.google.com' },
  gov: { label: 'gov.br', url: 'https://www.gov.br' },
  'gov.br': { label: 'gov.br', url: 'https://www.gov.br' },
  gmail: { label: 'Gmail', url: 'https://mail.google.com' },
  drive: { label: 'Google Drive', url: 'https://drive.google.com' },
  'google drive': { label: 'Google Drive', url: 'https://drive.google.com' },
  notion: { label: 'Notion', url: 'https://www.notion.so' },
};

function tomorrowISO(): string {
  const date = new Date();
  date.setDate(date.getDate() + 1);
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function cleanTaskTitle(value: string): string {
  return value
    .replace(/[.!?]+$/g, '')
    .replace(/\s+(?:para\s+)?amanh[ãa](?=\s|$|[,.!?])/gi, '')
    .replace(/\s+(?:com\s+)?prioridade\s+(?:alta|m[ée]dia|baixa)\b/gi, '')
    .replace(/\s+(?:é\s+)?urgente\b/gi, '')
    .trim();
}

/**
 * Tira a cortesia do pedido para reconhecer "quero que você abra o YouTube"
 * com a mesma regra que reconhece "abrir YouTube".
 */
const SAUDACAO = /^(?:ei|oi|ola|jarvis|chat|assistente|por favor|pf|pfv)[\s,:!.-]+/i;

export function normalizarPedidoDeAbertura(text: string): string {
  let saida = text.trim();
  // Tira as palavras de chamada em qualquer combinação: "chat", "chat:",
  // "jarvis chat", "oi jarvis". Antes só saía a primeira.
  while (SAUDACAO.test(saida)) {
    saida = saida.replace(SAUDACAO, '');
  }
  saida = saida
    .replace(/^(?:eu\s+)?(?:quero|queria|gostaria)(?:\s+(?:que|q)\s+(?:voce|vc|tu))?\s+/, '')
    .replace(/^(?:voce\s+)?(?:pode|poderia|consegue|consegues|da\s+pra|da\s+para)\s+/, '')
    .replace(/^(?:me\s+)/, '');
  saida = saida
    .replace(/\b(?:pra mim|para mim|no meu pc|no pc|no meu computador|aqui|agora)\b/g, '')
    .replace(/\s+/g, ' ')
    .trim();
  return saida;
}

const ALIASES_DE_SITE_NO_PC: Record<string, string> = {
  youtube: 'youtube',
  'you tube': 'youtube',
  yt: 'youtube',
  gov: 'gov',
  'gov br': 'gov',
  'gov.br': 'gov',
  drive: 'drive',
  'google drive': 'drive',
  gmail: 'gmail',
};

/** Roteia explicitamente ao PC; sem “no PC”, abrir site continua no aparelho atual. */
export function lerPedidoDeSiteNoPc(text: string): Intent | null {
  if (!/\b(?:no|para o|pro|no meu|para meu)\s+(?:pc|computador)\b/.test(text)) return null;
  const semAlvo = text.replace(/\b(?:no|para o|pro|no meu|para meu)\s+(?:pc|computador)\b/g, ' ');
  const pedido = normalizarPedidoDeAbertura(semAlvo);
  const abrir = pedido.match(
    /^(?:abrir|abra|abre|acessar|acesse)\s+(?:(?:o|a|um|uma)\s+)?(?:(?:site|pagina|tela)\s+)?(?:d[oa]\s+|de\s+)?(.+)$/,
  );
  if (!abrir?.[1]) return null;
  const alvo = abrir[1].replace(/[?!.]+$/g, '').replace(/\s+/g, ' ').trim();
  const site = ALIASES_DE_SITE_NO_PC[alvo];
  if (!site) return null;
  return { type: 'agente:executar', pedido: `abrir site ${site} no pc` };
}

/** Desligamento pelo celular só é enviado como ação explícita ao agente do PC. */
export function lerPedidoDeEnergiaDoPc(text: string): Intent | null {
  const pedido = normalizarPedidoDeAbertura(text);
  if (/^(?:cancelar|cancela|cancele|abortar|aborta)\s+(?:o\s+)?desligamento(?:\s+do\s+(?:pc|computador))?\??$/.test(pedido)) {
    return { type: 'agente:executar', pedido: 'cancelar desligamento do pc' };
  }
  if (/^(?:desligar|desliga|desligue|hibernar|hiberna|hiberne|suspender|suspende|suspenda)\s+(?:(?:o|meu)\s+)?(?:pc|computador)\b/.test(pedido)) {
    return { type: 'agente:executar', pedido };
  }
  return null;
}

/** Palavras que não são cidade, mesmo vindo depois de “de/em”: “de hoje”. */
const NAO_E_CIDADE = new Set([
  'hoje', 'hj', 'amanha', 'agora', 'tarde', 'noite', 'manha', 'madrugada', 'fim', 'semana',
  'tempo', 'clima', 'previsao', 'chuva', 'sol', 'frio', 'calor', 'umidade', 'temperatura',
  'guarda', 'guarda-chuva', 'la', 'aqui', 'casa', 'o', 'a', 'os', 'as', 'um', 'uma',
]);

/** Sobrou só isso? Não é cidade — e mandar “guarda” para o geocoding seria ruído. */
const RUIDO = new Set([
  'tempo', 'clima', 'previsao', 'chuva', 'sol', 'frio', 'calor', 'guarda', 'umidade', 'temperatura',
]);

/**
 * A cidade dita na frase, se houver: “em São José”, “para o Rio de Janeiro”.
 *
 * A limpeza é de propósito: “previsão do tempo em São José” começa em “do tempo”,
 * e “tempo” não é lugar. Sem cidade, quem manda é o `.env` (JARVIS_CIDADE) — e a
 * resposta diz qual foi, para ninguém achar que ele adivinhou onde você está.
 */
export function cidadeDoPedido(input: string): string {
  const achado = input.match(
    /\b(?:em|de|do|da|no|na|para)\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'\-]*(?:[ ,]+[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'\-]*){0,3})/i,
  );
  if (!achado?.[1]) return '';
  const partes = achado[1].split(',')[0].trim().split(/\s+/);
  // “do tempo em São José” → “em São José” → “São José”.
  while (partes.length && (NAO_E_CIDADE.has(normalizeText(partes[0])) || /^(?:em|de|do|da|no|na|para)$/.test(normalizeText(partes[0])))) partes.shift();
  while (partes.length && NAO_E_CIDADE.has(normalizeText(partes[partes.length - 1]))) partes.pop();
  const nome = partes.join(' ').trim();
  if (nome.length < 2 || RUIDO.has(normalizeText(nome))) return '';
  return nome;
}

/**
 * “vai chover?”, “como está a previsão do tempo hoje?”, “que tempo faz amanhã?”.
 * Deixa passar quem pediu busca na web — aí a pessoa quer a página, não o dado.
 */
export function lerPedidoDeTempo(text: string, input: string): Intent | null {
  if (/^(?:pesquis|procur|busc|procure|busque|pesquise)/.test(text)) return null;
  const sobreChuva = /\b(?:vai chover|chover|chove|vai fazer sol|vai fazer frio|vai fazer calor|guarda-chuva|guarda chuva)\b/.test(text);
  const sobreTempo = /\b(?:previsao do tempo|previsao|como (?:esta|ta) o tempo|que tempo (?:faz|esta)|como (?:esta|ta) o clima|clima (?:de|em|hoje|amanha)|temperatura (?:agora|hoje|de|em))\b/.test(text);
  if (!sobreChuva && !sobreTempo) return null;
  const quando: 'hoje' | 'amanha' = /\bamanha\b/.test(text) ? 'amanha' : 'hoje';
  return { type: 'tempo:previsao', cidade: cidadeDoPedido(input), quando };
}

/** Nomes de feriado que se pergunta pelo nome: “quanto falta para o Natal?”. */
/** “testar no meu iphone”, “como rodo o jogo no iphone”, “jogar no iphone”. */
export function lerPedidoDeIphone(text: string): Intent | null {
  if (!/\b(?:iphone|ios)\b/.test(text)) return null;
  // “qual o preço do iphone 17” é compra, não teste do jogo.
  if (/\b(?:pre[çc]o|comprar|vale a pena|review|lan[çc]amento)\b/.test(text)) return null;
  if (/^(?:pesquis|procur|busc|procure|busque|pesquise)/.test(text)) return null;
  const falaDeTeste = /\b(?:test|rod|jog|abr|instal|public|port|pass|export)\w*\b/.test(text);
  const falaDeJogo = /\b(?:jogo|apk|app|aplicativo)\b/.test(text);
  if (!falaDeTeste && !falaDeJogo) return null;
  return { type: 'jogo:iphone' };
}

/** “analisar jogo meu.apk”, “melhorar meu jogo”, “analisa o apk do jogo”. */
export function lerPedidoDeJogo(text: string, input: string): Intent | null {
  // 0.91.41 — “os dois jogos”: plural conta. Só “jogo” deixava “analisar os
  // dois jogos” cair em `unknown` e ir para o modelo, que não vê APK nenhum.
  const menciona = /\b(?:jogo|jogos|apk|apks)\b/.test(text);
  const todos = /\b(?:os dois|as duas|ambos|todos|todas)\b/.test(text);
  if (!menciona && !(todos && /^(?:analis|avali|confer|revis|inspecion)/.test(text))) return null;
  if (/^(?:pesquis|procur|busc|procure|busque|pesquise)/.test(text)) return null;
  const querAnalise =
    /\b(?:analis|avali|revis|melhor|otimiz|diagnostic|confer|inspecion)\w*\b/.test(text)
    || /\b(?:o que|como)\b.*\b(?:melhorar|deixar melhor|otimizar)\b/.test(text);
  if (!querAnalise) return null;
  // O nome pode vir com a pasta na frente — é assim que o chat identifica um
  // APK quando há dois: “analisar jogo build-teste-1/build-teste-1.apk”.
  const achado = input.match(/([A-Za-z0-9._\-/ ]+\.(?:apk|aab|apks|xapk))\b/i);
  const bruto = achado?.[1]?.trim().split(/\s+/).pop() ?? '';
  const arquivo = bruto.replace(/^\/+/, '');
  return {
    type: 'jogo:analisar',
    ...(arquivo ? { arquivo } : {}),
    // “os dois” só vale como “todos” quando nenhum arquivo foi nomeado.
    ...(todos && !arquivo ? { todos: true } : {}),
  };
}

const FERIADOS_POR_NOME: ReadonlyArray<readonly [RegExp, string]> = [
  [/\bnatal\b/, 'Natal'],
  [/\bcarnaval\b/, 'Carnaval'],
  [/\bpascoa\b/, 'Páscoa'],
  [/\bsexta[ -]?feira santa\b/, 'Sexta-feira Santa'],
  [/\bcorpus christi\b/, 'Corpus Christi'],
  [/\btiradentes\b/, 'Tiradentes'],
  [/\bfinados\b/, 'Finados'],
  [/\bindependencia\b/, 'Independência do Brasil'],
  [/\baparecida\b/, 'Nossa Senhora Aparecida'],
  [/\bconsciencia negra\b/, 'Dia da Consciência Negra'],
  [/\bconfraternizacao\b/, 'Confraternização Universal'],
  [/\bdia do trabalho\b/, 'Dia do Trabalho'],
];

/** Dia da semana citado numa frase (“hoje é quinta?”). Vazio quando não há. */
export function diaCitado(text: string): string {
  const achado = text.match(
    /\b(domingo|segunda(?:[ -]?feira)?|terca(?:[ -]?feira)?|quarta(?:[ -]?feira)?|quinta(?:[ -]?feira)?|sexta(?:[ -]?feira)?|sabado)\b/,
  );
  return achado?.[1] ? achado[1].replace(/[ -]?feira$/, '') : '';
}

/**
 * “que dia é hoje?”, “hoje é quarta?”, “quanto falta para sexta?” e os feriados
 * (0.91.37). Conta de calendário: não passa pelo modelo, que não tem relógio.
 */
export function lerPedidoDeCalendario(text: string): Intent | null {
  if (/^(?:pesquis|procur|busc|procure|busque|pesquise)/.test(text)) return null;

  const anoCitado = text.match(/\b(?:em|de|para|no)\s+(20\d{2})\b/);
  const ano = anoCitado ? Number(anoCitado[1]) : undefined;
  const citado = diaCitado(text);
  const falaDeFeriado = /\bferiado/.test(text) || /\bferiad\w*\b/.test(text);
  const nomeDeFeriado = FERIADOS_POR_NOME.find(([padrao]) => padrao.test(text))?.[1];
  const perguntaDeData = /\b(?:quanto (?:falta|tem|demora)|quantos dias|quando (?:e|cai|vai ser)|que dia (?:e|cai|vai ser)|falta quanto)\b/.test(text);
  const falaDeFimDeSemana = /\b(?:fim de semana|final de semana|sabado|domingo)\b/.test(text);

  // Feriado pelo nome, com ou sem a palavra “feriado” na frase.
  if (nomeDeFeriado && (falaDeFeriado || perguntaDeData)) {
    return { type: 'calendario:feriados', nome: nomeDeFeriado, ano, proximo: !/\bferiados\b/.test(text) };
  }
  if (falaDeFeriado) {
    return {
      type: 'calendario:feriados',
      ...(ano ? { ano } : {}),
      ...(ano ? {} : { proximo: /\bproximo\b/.test(text) || !/\bferiados\b/.test(text) }),
    };
  }

  // “hoje é quinta?”, “hoje é quinta-feira”
  const palpite = text.match(/\b(?:hoje|hj)\s+(?:e|eh|ta|esta|sera)\s+(.+)$/);
  if (palpite) {
    const dia = diaCitado(palpite[1]);
    if (dia) return { type: 'date', conferir: dia };
  }
  const palpite2 = text.match(/^(?:e|eh)\s+(?:hoje\s+)?(domingo|segunda[ -]?feira|terca[ -]?feira|quarta[ -]?feira|quinta[ -]?feira|sexta[ -]?feira|sabado)\??$/);
  if (palpite2?.[1]) return { type: 'date', conferir: diaCitado(palpite2[1]) };

  // “que dia é amanhã?”
  if (/\b(?:que dia (?:e|sera|vai ser) amanha|amanha e (?:que dia|dia de|dia da semana)|que dia da semana e amanha)\b/.test(text)) {
    return { type: 'date', amanha: true };
  }

  // “quantos dias faltam para o fim de semana / para sexta?”
  if (perguntaDeData && (falaDeFimDeSemana || citado)) {
    if (/\b(?:fim de semana|final de semana)\b/.test(text)) return { type: 'date', alvo: 'sabado' };
    if (citado) return { type: 'date', alvo: citado };
  }

  // “que dia da semana é hoje”, “estamos em que dia”
  if (/\b(?:que dia da semana|dia da semana (?:e|de) hoje|estamos em que dia|em que dia da semana)\b/.test(text)) {
    return { type: 'date' };
  }
  return null;
}

export function parseCommand(rawInput: string): Intent {
  const raw = rawInput.trim();
  const input = raw.replace(/\s+/g, ' ');
  const text = normalizeText(input);
  if (!input) return { type: 'unknown' };

  if (/^(?:ajuda|comandos|o que voce pode fazer\??|o que voce faz\??|me ajuda)$/.test(text)) {
    return { type: 'help' };
  }
  const saudacaoFalado = text
    .replace(/[.,!?;:]+/g, ' ')
    .replace(/\bjarvis\b/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\s+(?:(?:ja\s+)?(?:(?:ta|esta)\s+)?tudo bem|como vai|como voce (?:esta|ta))$/, '')
    .trim();
  if (/^(?:oi|ola|eae|hey|bom dia|boa tarde|boa noite)$/.test(saudacaoFalado)) return { type: 'greeting' };
  if (/^(?:obrigado|obrigada|valeu|brigado|muito obrigado)[!.\s]*$/.test(text)) return { type: 'thanks' };
  if (/^(?:quem e voce|o que e voce|seu nome)\??$/.test(text)) return { type: 'identity' };
  // 0.91.34 — “funcionou?” precisa de prova. `oi` e `que horas são` são
  // respostas locais: não passam pelo modelo e não provam nada sobre ele.
  if (
    /^(?:testar|testa|teste|conferir|confere|verificar|verifica)\s+(?:a\s+)?ia(?:\s+externa)?\??$/.test(text)
    || /^(?:a\s+)?ia(?:\s+externa)?\s+(?:esta\s+)?(?:funcionando|responde|ok|online|configurada)\??$/.test(text)
    || /^(?:status|estado)\s+(?:da|de)\s+ia(?:\s+externa)?\??$/.test(text)
  ) {
    return { type: 'ai:testar' };
  }

  // 0.91.36 — “vai chover hoje?” não é pergunta para o modelo: ele não vê o
  // tempo e pode inventar uma temperatura plausível. Aqui a frase vira uma
  // consulta ao serviço de previsão, que devolve a fonte e a hora da leitura.
  const tempo = lerPedidoDeTempo(text, input);
  if (tempo) return tempo;

  // 0.91.39 — “testar no iPhone” tem de vir antes da análise do APK: a
  // resposta não é sobre o pacote, é sobre o caminho (APK não roda no iOS).
  const iphone = lerPedidoDeIphone(text);
  if (iphone) return iphone;

  // 0.91.38 — “analisa meu jogo” é sobre o pacote, não sobre o modelo: o
  // diagnóstico sai do APK (manifesto, motor, tamanho, assinatura).
  const jogo = lerPedidoDeJogo(text, input);
  if (jogo) return jogo;

  if (/^(?:limpar|apagar|limpe|apague)(?: a| o)? (?:conversa|chat|historico)$/.test(text)) {
    return { type: 'clear' };
  }
  if (/^(?:ativar|desativar|ligar|desligar)(?: a| o)? (?:voz|resposta por voz)$/.test(text)) {
    return { type: 'voice:toggle' };
  }
  if (/^(?:minhas |listar |liste |ver |quais )?skills (?:locais|criadas)$/.test(text)) {
    return { type: 'agente:skills' };
  }
  const agenteExplicito = input.match(/^(?:skill|agente|modo local)\s*[:,]?\s*(.+)$/i);
  if (agenteExplicito?.[1].trim()) {
    return { type: 'agente:executar', pedido: agenteExplicito[1].trim() };
  }
  const correcao = input.match(/^(?:n[aã]o [ée] (?:essa|esse|isso)[,\s]*)?(?:corrigir|corrija|use a skill|usar a skill|é a skill|e a skill|deveria ser(?: a skill)?)\s*[:,]?\s*(.+)$/i);
  if (correcao?.[1].trim()) {
    return { type: 'agente:corrigir', alvo: correcao[1].trim() };
  }
  if (/^(?:n[aã]o sabe[?,]?\s*)?(?:procure|procura|pesquise|pesquisa|busque|busca)\s+(?:na web\s+)?(?:sobre\s+)?(?:isso|isto)(?:\s+na web)?$/.test(text)) {
    return { type: 'agente:pesquisar' };
  }
  const esquecer = input.match(/^(?:esque[cç]a|esquecer|apague o apelido de)\s+(.+)$/i);
  if (esquecer?.[1].trim()) {
    return { type: 'agente:esquecer', pedido: esquecer[1].trim() };
  }

  if (/que horas|horas agora|^hora\??$/.test(text)) return { type: 'time' };
  // 0.91.37 — “quantos dias faltam para o fim de semana”, “hoje é quinta?” e os
  // feriados iam para o modelo, que não tem relógio. Agora são conta local.
  const calendario = lerPedidoDeCalendario(text);
  if (calendario) return calendario;
  if (/que dia (?:e hoje|estamos)|data de hoje|^data\??$/.test(text)) return { type: 'date' };
  if (/status do sistema|como voce esta|como esta o sistema|resumo do sistema/.test(text)) {
    return { type: 'status' };
  }

  const calculation = input.match(/^(?:calcular|calcule|quanto\s+(?:é|e|dá|da))\s+(.+)$/i);
  const mathOnly = /^[\d\s.,+\-*/%^()×x÷−–]+$/i.test(input) && /\d/.test(input) && /[+\-*/%^()×x÷−–]/i.test(input);
  if (calculation || mathOnly) {
    const expression = (calculation?.[1] ?? input).replace(/[?=]+$/g, '').trim();
    return { type: 'calculate', expression };
  }

  if (/^(?:python|api python)\s+(?:status|info)$/.test(text)) return { type: 'python:status' };
  const analyzeText = input.match(/^(?:python\s+)?analisar(?:\s+o)?\s+texto\s+(.+)$/i)
    ?? input.match(/^contar\s+palavras\s+(?:de|em)\s+(.+)$/i);
  if (analyzeText) return { type: 'python:analyze', text: analyzeText[1].trim() };

  const meeting = raw.match(/^(?:analisar|analis[ae]|resumir|resuma)\s+(?:a\s+|esta\s+|essa\s+)?reuni[aã]o\s*:?\s+([\s\S]+)$/i);
  if (meeting?.[1].trim()) return { type: 'meeting:analyze', transcript: meeting[1].trim() };
  const changelog = raw.match(/^(?:gerar|gere|criar|crie)\s+changelog(?:\s+(?:vers[aã]o\s+)?([0-9][a-z0-9._-]*))?\s*:\s*([\s\S]+)$/i);
  if (changelog?.[2].trim()) return { type: 'changelog:generate', version: changelog[1] ?? 'Próxima versão', commits: changelog[2].trim() };
  const draw = input.match(/^sortear(?:\s+(\d+))?\s+entre\s+(.+)$/i) ?? input.match(/^sortear\s+(.+)$/i);
  if (draw) {
    const explicitCount = draw.length === 3 ? Number(draw[1] ?? 1) : 1;
    const entries = draw.length === 3 ? draw[2] : draw[1];
    if (Number.isInteger(explicitCount) && explicitCount >= 1 && explicitCount <= 100 && entries.trim()) {
      return { type: 'random:pick', entries: entries.trim(), count: explicitCount };
    }
  }

  if (/^(?:meus documentos|listar documentos|liste documentos|mostrar documentos|mostre documentos|listar arquivos|liste arquivos)$/.test(text)) {
    return { type: 'document:list' };
  }
  const documentRead = input.match(/^(?:ler|leia|extrair|extraia)\s+(?:o\s+|a\s+)?(?:documento|pdf|planilha|apresenta[cç][aã]o|docx|xlsx|pptx)\s+(.+)$/i);
  if (documentRead) return { type: 'document:read', path: documentRead[1].trim().replace(/^[\"']|[\"']$/g, '') };
  if (/^(?:criar|crie|novo|nova|abrir|abra)(?: um| uma)? (?:documento|docx|planilha|xlsx|apresentacao|pptx|pdf|documentos)$/.test(text)) {
    return { type: 'document:workspace' };
  }
  if (/^(?:organizar|organize|organizacao de|simular organizacao de|simule organizacao de)(?: os)? arquivos$/.test(text)) {
    return { type: 'files:organize' };
  }

  if (/^(?:meus planos|listar planos|liste planos|mostrar planos|mostre planos)$/.test(text)) {
    return { type: 'planning:list' };
  }
  const planningResume = raw.match(/^(?:retomar|retome|recuperar|recupere)\s+(?:o\s+)?plano\s+([a-z0-9][a-z0-9-]{0,79})$/i);
  if (planningResume) return { type: 'planning:resume', planId: planningResume[1].toLowerCase() };
  const planningGate = raw.match(/^(?:verificar|verifique|checar|cheque|mostrar|mostre)?\s*gate\s+(?:do|de|para)\s+plano\s+([a-z0-9][a-z0-9-]{0,79})$/i);
  if (planningGate) return { type: 'planning:gate', planId: planningGate[1].toLowerCase() };
  if (/^(?:criar plano|crie plano|novo plano|abrir planejamento|abra planejamento|planejamento persistente|retomar plano|retome plano|gate do plano)$/.test(text)) {
    return { type: 'planning:workspace' };
  }
  const artifact = '([A-Za-z0-9][A-Za-z0-9._/-]{0,199})';
  const inspectArtifact = input.match(new RegExp(`^(?:inspecionar|inspecione|analisar|analise)\\s+(?:o\\s+)?artefato\\s+${artifact}$`, 'i'));
  if (inspectArtifact) return { type: 'reverse:inspect', path: inspectArtifact[1] };
  const artifactStrings = input.match(new RegExp(`^(?:(?:extrair|extraia|listar|liste|mostrar|mostre)\\s+)?strings\\s+(?:de|do|da)\\s+${artifact}$`, 'i'));
  if (artifactStrings) return { type: 'reverse:strings', path: artifactStrings[1] };
  const artifactEntropy = input.match(new RegExp(`^(?:(?:medir|meca|meça|calcular|calcule|mostrar|mostre)\\s+)?entropia\\s+(?:de|do|da)\\s+${artifact}$`, 'i'));
  if (artifactEntropy) return { type: 'reverse:entropy', path: artifactEntropy[1] };
  const analyzeJavascript = input.match(new RegExp(`^(?:analisar|analise)\\s+(?:o\\s+)?(?:javascript|electron|aplicativo|app)\\s+${artifact}$`, 'i'));
  if (analyzeJavascript) return { type: 'reverse:analyze', path: analyzeJavascript[1] };
  const compareArtifacts = input.match(new RegExp(`^comparar\\s+artefatos?\\s+${artifact}\\s+e\\s+${artifact}$`, 'i'));
  if (compareArtifacts) return { type: 'reverse:compare', left: compareArtifacts[1], right: compareArtifacts[2] };
  if (/^(?:engenharia reversa|analise reversa|abrir reversa|abrir engenharia reversa|analisar binario|inspecionar binario|analisar artefato|inspecionar artefato)$/.test(text)) {
    return { type: 'reverse:workspace' };
  }

  const leanReview = raw.match(/^(?:revisar|revise|revis[ãa]o)\s+(?:a\s+)?(?:mudan[çc]a|diff|altera[çc][ãa]o)(?:\s+(?:lean|enxuta))?\s*:\s*([\s\S]+)$/i);
  if (leanReview?.[1].trim()) {
    return { type: 'lean:review', diff: leanReview[1].trim() };
  }
  const leanAudit = input.match(/^(?:auditar|audite|auditoria)\s+(?:o\s+)?(?:c[óo]digo|projeto)\s+([A-Za-z0-9][A-Za-z0-9._/-]{0,199})$/i);
  if (leanAudit) return { type: 'lean:audit', path: leanAudit[1] };
  const leanDebt = input.match(/^(?:d[íi]vida\s+de\s+atalhos|atalhos)\s+(?:em|no|na|de|do|da)\s+([A-Za-z0-9][A-Za-z0-9._/-]{0,199})$/i);
  if (leanDebt) return { type: 'lean:debt', path: leanDebt[1] };
  if (/^(?:abrir (?:enxuto|lean)|engenharia enxuta|modo enxuto|escada lean|revis[ãa]o lean|d[íi]vida de atalhos|auditoria lean)$/.test(text)) {
    return { type: 'lean:workspace' };
  }
  if (/^(?:abrir (?:agentes?|governo)|governo de agentes|governan[çc]a de agentes|revisar equipe de agentes|revisar or[çc]amento de agentes|watchdog de tarefas?|permiss[õo]es de agentes)$/.test(text)) {
    return { type: 'agency:workspace' };
  }
  if (/^(?:abrir (?:est[úu]dio|design)|est[úu]dio de design|design system|sistema de design|revisar (?:contrato|design|design system)|revisar contraste|criticar design|revisar artefato de design)$/.test(text)) {
    return { type: 'studio:workspace' };
  }
  if (/^(?:abrir (?:dire[çc][ãa]o(?: de arte)?|gosto)|dire[çc][ãa]o de arte|revisar copy|auditar copy|deck de copy|registro de tells|tells|j[úu]ri de design|auditar argumento|revisar argumento)$/.test(text)) {
    return { type: 'taste:workspace' };
  }
  if (/^(?:abrir (?:diagramas?|desenho)|diagramas?|desenhar (?:diagrama|arquitetura|fluxo|sequ[êe]ncia)|diagrama de (?:arquitetura|sequ[êe]ncia|estados|dados|classes|entidades)|validar (?:ir|diagrama)|exportar mermaid)$/.test(text)) {
    return { type: 'diagram:workspace' };
  }
  if (/^(?:abrir (?:carreira|triagem de vaga)|carreira|triagem de vaga|triar vaga|avaliar vaga|revisar curr[íi]culo|checar ats|auditar bullets|carta de apresenta[çc][ãa]o|plano de entrevista|funil de candidaturas)$/.test(text)) {
    return { type: 'career:workspace' };
  }
  if (/^(?:abrir (?:navegador|browser)|navegador|browser|ler snapshot|snapshot(?: da p[áa]gina)?|resolver alvo|locator|roteiro de navega[çc][ãa]o|rodadas de navegador|checar plano de navegador|recibos de execu[çc][ãa]o|limites do navegador)$/.test(text)) {
    return { type: 'browser:workspace' };
  }
  if (/^(?:abrir (?:escrit[óo]rio)|escrit[óo]rio|google workspace|workspace|montar comando gws|comando gws|gws|receita gws|paginar resultados|ler p[áa]ginas|planejar lote|revisar escopos|escopos do google|triar erro gws|erro do gws)$/.test(text)) {
    return { type: 'office:workspace' };
  }
  if (/^(?:abrir (?:esta[çc][ãa]o)|esta[çc][ãa]o|permiss[õo]es do agente|matriz de permiss[õo]es|pol[íi]tica do agente|aprova[çc][ãa]o (?:do agente|pendente)|recupera[çc][ãa]o ap[óo]s queda|recibos do agente|agenda de automa[çc][õo]es|limites do agente|mem[óo]ria do agente|auditar notas|revisar skills)$/.test(text)) {
    return { type: 'estacao:workspace' };
  }

  const engineeringReview = raw.match(/^(?:revisar|revise|analisar|analis[ae])\s+c[óo]digo\s+(python|javascript|typescript|jsx|tsx)\s*:\s*([\s\S]+)$/i);
  if (engineeringReview?.[2].trim()) {
    return { type: 'engineering:review', language: engineeringReview[1].toLowerCase(), code: engineeringReview[2].trim() };
  }
  if (/^(?:revisar|revise|analisar|analis[ae])\s+c[óo]digo\b/i.test(raw)) return { type: 'engineering:workspace' };
  if (/^(?:avaliar|avalie|classificar|classifique)\s+(?:os\s+)?(?:core\s+)?web\s*vitals\b/i.test(raw)) {
    const lcp = raw.match(/\blcp\s*[:=]?\s*(\d+(?:[.,]\d+)?)/i);
    const inp = raw.match(/\binp\s*[:=]?\s*(\d+(?:[.,]\d+)?)/i);
    const cls = raw.match(/\bcls\s*[:=]?\s*(\d+(?:[.,]\d+)?)/i);
    if (lcp && inp && cls) {
      const values = [lcp[1], inp[1], cls[1]].map((value) => Number(value.replace(',', '.')));
      if (values.every((value) => Number.isFinite(value) && value >= 0)) {
        return { type: 'engineering:webvitals', lcpMs: values[0], inpMs: values[1], cls: values[2] };
      }
    }
    return { type: 'engineering:workspace' };
  }
  if (/^(?:abrir engenharia|workflows de engenharia|criar especificacao|criar adr|planejar feature|planejar funcionalidade|matriz de testes|modelo de ameacas|gate de release)$/.test(text)) {
    return { type: 'engineering:workspace' };
  }

  if (/^(?:quais leis voce (?:tem|possui|conhece)|catalogo de leis|fontes da legislacao|listar leis|mostrar leis|leis disponiveis|normas disponiveis)$/.test(text)) {
    return { type: 'legal:sources' };
  }
  const legalArticle = input.match(/^(?:(?:consultar|consulte|mostrar|mostre|ler|leia|ver|veja)\s+)?(?:o\s+)?art(?:igo)?\.?\s*(\d{1,3}(?:\.\d{3})+|\d+)\s*(?:º)?\s*(?:-\s*([a-zA-Z]))?\s+(?:da|do|de|na|no)\s+(.+)$/i);
  if (legalArticle) {
    const documentId = resolveLegalDocument(legalArticle[3]);
    if (documentId) {
      return {
        type: 'legal:article',
        documentId,
        article: `${legalArticle[1]}${legalArticle[2] ? `-${legalArticle[2].toUpperCase()}` : ''}`,
      };
    }
  }
  const legalTopic = input.match(/^(?:pesquisar|pesquise|procurar|procure|buscar|busque)\s+(?:na\s+|no\s+)?(?:legisla[cç][aã]o|leis|lei)\s+(?:sobre|por)\s+(.+)$/i)
    ?? input.match(/^(?:legisla[cç][aã]o|lei)\s+sobre\s+(.+)$/i)
    ?? input.match(/^o\s+que\s+(?:a\s+lei\s+diz|diz\s+a\s+lei)\s+sobre\s+(.+)$/i);
  if (legalTopic) return { type: 'legal:search', query: legalTopic[1].replace(/[?]+$/g, '').trim(), documentId: '' };
  const legalDocumentSearch = input.match(/^(?:pesquisar|pesquise|procurar|procure|buscar|busque)\s+(?:na|no)\s+(.+?)\s+(?:sobre|por)\s+(.+)$/i);
  if (legalDocumentSearch) {
    const documentId = resolveLegalDocument(legalDocumentSearch[1]);
    if (documentId) return { type: 'legal:search', query: legalDocumentSearch[2].replace(/[?]+$/g, '').trim(), documentId };
  }

  const completeTask = input.match(/^(?:concluir|conclua|finalizar|finalize|marcar)\s+(?:a\s+)?tarefa\s+(.+)$/i);
  if (completeTask) return { type: 'task:complete', query: cleanTaskTitle(completeTask[1]) };

  if (/(?:mostrar|mostre|listar|liste|ver|veja|quais)(?: as| minhas)? tarefas/.test(text) || text === 'tarefas') {
    return { type: 'task:list' };
  }

  const task = input.match(/^(?:criar|crie|adicionar|adicione)\s+(?:uma\s+)?tarefa\s*:?[ \t]*(?:para\s+|de\s+)?(.+)$/i)
    ?? input.match(/^nova\s+tarefa\s*:?[ \t]*(?:para\s+|de\s+)?(.+)$/i);
  if (task) {
    const title = cleanTaskTitle(task[1]);
    if (!title) return { type: 'task:list' };
    const priority: Priority = /urgente|prioridade alta|importante/i.test(task[1])
      ? 'alta'
      : /prioridade baixa/i.test(task[1])
        ? 'baixa'
        : 'media';
    return {
      type: 'task:add',
      title,
      priority,
      dueDate: /amanh[ãa]/i.test(task[1]) ? tomorrowISO() : todayISO(),
    };
  }

  if (/(?:mostrar|mostre|listar|liste|ver|veja)(?: as| minhas)? (?:notas|memorias)/.test(text) || text === 'notas') {
    return { type: 'note:list' };
  }
  const note = input.match(/^(?:anotar|anote|anota|guardar|guarde|lembrar|lembre)(?:\s+que)?\s+(.+)$/i);
  if (note) return { type: 'note:add', content: note[1].replace(/[.!?]+$/g, '').trim() };

  if (/^(?:pausar|pause|pausa)(?: o)? foco$/.test(text)) return { type: 'focus:pause' };
  if (/^(?:retomar|retome|continuar|continue)(?: o)? foco$/.test(text)) return { type: 'focus:resume' };
  if (/^(?:parar|pare|cancelar|cancele|encerrar|encerre)(?: o)? foco$/.test(text)) return { type: 'focus:stop' };
  if (/^(?:status|tempo)(?: do)? foco$/.test(text) || /quanto tempo.*foco/.test(text)) return { type: 'focus:status' };
  const focus = text.match(/^(?:iniciar|inicie|comecar|comece|ativar|ative)(?: uma| um| o)? (?:sessao de )?foco(?: de)?\s*(\d+)?/);
  if (focus) {
    const minutes = Math.min(180, Math.max(1, Number(focus[1] ?? 25)));
    return { type: 'focus:start', minutes };
  }

  if (/executar resumo|resumo do dia|resumo de hoje/.test(text)) return { type: 'automation:summary' };
  if (/organizar prioridades|organizar tarefas|ordene (?:as )?tarefas/.test(text)) return { type: 'automation:organize' };
  if (/exportar (?:memoria|dados|backup)|fazer backup|backup da memoria/.test(text)) return { type: 'automation:backup' };

  const token = input.match(/^(?:token|chave de host)\s+([A-Za-z0-9_\-+=/.]{8,})$/) ?? raw.match(/^(?:token|chave de host)\s+(\S{8,})$/);
  if (token) return { type: 'host:token', token: token[1] };

  const pesquisaRespondida = input.match(
    /^(?:pesquis(?:ar|e|a)|busc(?:ar|e|a))\s+(?:(?:na|pela)\s+(?:web|internet)\s+)?e\s+(?:me\s+)?(?:responder|responda|explicar|explique|explica|resumir|resuma|dizer|diga)\s+(?:sobre\s+|por\s+)?(.+)$/i,
  )
    ?? input.match(/^(?:respond(?:a|er)|explic(?:a|ar))\s+com\s+(?:as\s+)?fontes?\s+(.+)$/i);
  if (pesquisaRespondida?.[1]?.trim()) {
    return { type: 'pesquisa:responder', pergunta: pesquisaRespondida[1].replace(/[?]+$/g, '').trim() };
  }

  const search = input.match(/^(?:pesquis(?:ar|e|a)|procur(?:ar|e|a)|busc(?:ar|e|a))(?:(?:\s+(?:na|pela)\s+(?:web|internet))|(?:\s+(?:no|na|pelo|pela)\s+(?:youtube|wikipedia|wiki|duckduckgo|ddg|google)))?\s+(?:por\s+|sobre\s+)?(.+)$/i);
  if (search?.[1]?.trim()) {
    const fonte = fonteDoPedido(input);
    const consulta = limparConsulta(search[1]);
    // Fonte dita (youtube, wikipédia, duckduckgo, google) vai para a busca de
    // verdade e devolve fontes + trecho, sem token; sem fonte, continua abrindo
    // o Google numa aba nova.
    if (fonte) return { type: 'pesquisa:responder', pergunta: consulta, fonte };
    return { type: 'web:search', query: consulta };
  }

  // 0.105.3 — “no PC” muda o destino da ação: encaminha pelo servidor local,
  // em vez de abrir a aba no celular onde o chat está sendo usado.
  const siteNoPc = lerPedidoDeSiteNoPc(text);
  if (siteNoPc) return siteNoPc;
  const energiaPc = lerPedidoDeEnergiaDoPc(text);
  if (energiaPc) return energiaPc;

  // 0.105.2 — a formulação curta pede uma resposta com fontes, sem obrigar a
  // pessoa a dizer “pesquise e me responda”.
  const noticia = lerPedidoCurtoDeNoticias(text, input);
  if (noticia) return noticia;

  const pedido = normalizarPedidoDeAbertura(text);
  const open = pedido.match(/^(?:abrir|abra|abre|acessar|acesse)\s+(?:(?:o|a|uma)\s+)?(?:tela\s+)?(?:d[oa]\s+|de\s+)?(.+)$/);
  if (open) {
    const key = open[1].replace(/[!.\s]+$/g, '').trim();
    const destination = destinations[key];
    if (destination) return { type: 'web:open', destination: destination.label, url: destination.url };
  }

  return { type: 'unknown' };
}

export type FonteWeb = 'auto' | 'duckduckgo' | 'wikipedia' | 'youtube';

const FONTES_DO_PEDIDO: Record<string, FonteWeb> = {
  youtube: 'youtube',
  wikipedia: 'wikipedia',
  wiki: 'wikipedia',
  duckduckgo: 'duckduckgo',
  ddg: 'duckduckgo',
  // O Google não entrega resultado parseável sem chave paga: responde com as três.
  google: 'auto',
};

/** “no youtube” → `youtube`; “no google” → `auto`; sem fonte dita → `undefined`. */
export function fonteDoPedido(texto: string): FonteWeb | undefined {
  const achado = texto.match(/\b(?:no|na|pelo|pela|do|da|em)\s+(youtube|wikipedia|wiki|duckduckgo|ddg|google)\b/i);
  return achado ? FONTES_DO_PEDIDO[achado[1].toLowerCase()] : undefined;
}

function limparConsulta(texto: string): string {
  return texto
    .replace(/\b(?:no|na|pelo|pela|do|da|em)\s+(?:youtube|wikipedia|wiki|duckduckgo|ddg|google|web|internet)\b/i, ' ')
    .replace(/^(?:o|a|os|as)?\s*(?:sobre|por|de)\s+/i, ' ')
    .replace(/[?]+$/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

/** “notícias de hoje” é um pedido implícito de pesquisa atual, não de conversa local. */
export function lerPedidoCurtoDeNoticias(text: string, input: string): Intent | null {
  const pedido = normalizarPedidoDeAbertura(text).replace(/[?!.,;:]+$/g, '').trim();
  const falaDeNoticias = /\b(?:noticias?|manchetes?)\b/.test(pedido);
  const falaDeAtualidade = /\b(?:hoje|hj|do dia|ultimas?|recentes|atuais|agora)\b/.test(pedido);
  if (!falaDeNoticias || !falaDeAtualidade) return null;

  const pergunta = input
    .replace(/^\s*(?:(?:ei|oi|ol[aá]|jarvis|chat|assistente|por favor|pfv|pf)[\s,:!.-]+)+/i, '')
    .replace(/[?!.,;:]+$/g, '')
    .trim();
  return { type: 'pesquisa:responder', pergunta: pergunta || pedido };
}

export const helpText = [
  'Estas são as skills que já posso executar localmente:',
  '• Tarefas — “criar tarefa revisar o projeto” ou “concluir tarefa revisar”.',
  '• Memória — “anotar minha ideia sobre o JARVIS” ou “mostrar notas”.',
  '• Foco — “iniciar foco de 25 minutos”, “pausar foco” ou “retomar foco”.',
  '• Cálculos — “calcular (1250 * 0,18) + 40”.',
  '• Web — “pesquisar por automação pessoal” abre a busca no Google numa aba nova; o JARVIS não lê os resultados.',
  '• Pesquisa com fonte — “pesquisar e responder quem foi Machado de Assis” busca, lê as primeiras páginas e pede a resposta ao modelo. “Quais são as notícias de hoje?” também inicia a pesquisa atual direto. Precisa só da rede ligada (JARVIS_HOST_REDE=1): buscar e ler não pede token desde a 0.49.0. A busca usa DuckDuckGo, Wikipédia e YouTube sem chave; diga “no youtube”, “na wikipedia” ou “no google” para escolher. Sem IA configurada, ele devolve as fontes e o trecho lido, sem resumo (a skill “Busca e leitura na web” faz só encontrar e ler).',
  '• Python — “analisar texto JARVIS organiza minha rotina” ou “python status”.',
  '• Legislação — “artigo 49 do CDC” ou “pesquisar na legislação sobre proteção de dados”.',
  '• Documentos — “listar documentos” ou “ler PDF documentos/relatorio.pdf”. Criação exige confirmação na página Documentos.',
  '• Produtividade — “analisar reunião: Ana: revisar proposta”, “gerar changelog: feat: nova skill” ou “sortear 2 entre Ana, Bruno, Carla”.',
  '• Arquivos — “organizar arquivos” executa apenas uma simulação; a gravação exige confirmação em Skills.',
  '• Engenharia — “revisar código python: eval(entrada)” ou “avaliar web vitals LCP 2600 INP 180 CLS 0,05”.',
  '• Planos — “listar planos”, “retomar plano ID” ou “gate do plano ID”. Criação e atualização exigem confirmação na página Planos.',
  '• Reversa — “inspecionar artefato app/main.js”, “strings de app.asar”, “entropia de firmware.bin”, “analisar javascript app” ou “comparar artefatos a.bin e b.bin”. Nada é executado.',
  '• Enxuto — “revisar mudança: <diff>”, “auditar código app”, “dívida de atalhos em app” ou “abrir lean”. Análise estática, sem executar nada.',
  '• Agentes — “abrir agentes” ou “governo de agentes”. Revisa equipe, quadro, orçamento, parada de trabalho e permissões declaradas, sem executar agentes.',
  '• Estúdio — “abrir estúdio”, “design system” ou “revisar contraste”. Confere contrato de design, contraste WCAG, crítica em cinco dimensões e clichês no HTML, sem compilar nem publicar.',
  '• Habilidades de fora — “importa a habilidade https://github.com/dono/repo/blob/main/SKILL.md” puxa o texto e guarda; “quais habilidades você importou” lista; “usa a habilidade <nome> para <pedido>” devolve o roteiro. Guarda texto, não instala nada, não pede token.',
  '• Correio exportado — “filtra meus e-mails por importância” classifica faturas, intimações, governo e segurança; “analisa meus e-mails enviados” mede o seu estilo; “escreve um e-mail para a Ana sobre o relatório: ponto 1; ponto 2” monta o rascunho no seu padrão. Lê `.eml` e `.mbox` de storage/correio — não abre o Gmail e não envia.',
  '• Gmail no navegador — “abre o gmail com as faturas” devolve a busca pronta (faturas, intimações, governo, segurança ou não lidos) para abrir na sua sessão já logada. Nada é lido pelo JARVIS e nenhuma chave é pedida.',
  '• Catálogo de skills — “carrega o catálogo de skills” lê a planilha CSV, tira duplicata e guarda o índice; “quais skills de design tem no catálogo” filtra; “importa as 5 primeiras do catálogo” traz o `SKILL.md` de cada uma, até 10 por chamada.',
  '• Tópico do GitHub — “pega as skills do tópico agent-skills do github” lê os repositórios do tópico, acha cada `SKILL.md` e soma ao catálogo (até 15 repositórios por chamada; 60 pedidos por hora no GitHub sem token).',
  '• Livros livres — “onde acho livros completos de graça” mostra Gutenberg, Standard Ebooks, Open Library, Wikisource, Domínio Público, LibriVox e DOAB; “procura o livro Dom Casmurro” busca; “baixa o livro 59863” guarda o texto na biblioteca; “faz uma persona do livro Dom Casmurro” mede o estilo — sem inventar citação e sem obra protegida.',
  '• Adaptar o que vem de fora — “adapta a habilidade frontend-design para mim” transforma o guia importado em skill local `local.proc-…`, que responde pelo nome. Continua sendo roteiro, não código executando sozinho.',
  '• Instalador — “onde você salva o instalador?”, “meu pc aguenta o programa X?”, “o setup.exe roda no meu pc”, “baixa o programa do link …”. As pastas vêm com espaço livre real; o cabeçalho do arquivo é lido (bits, arquitetura, Windows mínimo declarado, .NET, MSIX, assinatura) e comparado com o PC medido: roda, roda com ressalva, não roda ou não dá para saber. Quem instala é `sistema.executar`, com token.',
  '• Celular — “onde está o adb do celular?”, “meu celular não tem tela, dá para usar?”, “espelha o celular aqui”, “puxa as fotos do celular”. Baixa adb e scrcpy com hash, mede o aparelho com `adb devices`, abre a tela do celular numa janela do Windows e copia as pastas de mídia. Quando a depuração USB nunca foi ligada, ele monta o plano com a sequência de teclas do `scrcpy --otg` e o TalkBack — e diz, sem rodeio, que o toque em “Permitir” é do Android e nenhum programa no PC substitui. Com o aparelho no Wi-Fi, ele varre a rede local e mostra IP, MAC, nome e portas abertas de cada dispositivo — e explica por que isso não substitui o cabo.',
  '• Scanner do celular — “passa um scanner no meu celular”, “o que está deixando meu celular lento?”, “meu celular está esquentando”. Ele mede o aparelho por `adb` (só leitura: armazenamento, memória, bateria, temperatura, patch, apps que travaram) e devolve achados com a medida, a causa, o passo a passo e o limite — mais as otimizações, dizendo quando o ganho é sensação e não número. Não desinstala, não limpa cache e não reinicia: quem mexe é você, na tela do aparelho.',
  '• Agenda — "marca audiência amanhã às 14h", "o que eu tenho para hoje", "minha agenda da semana", "conclui o compromisso audiência". A data é lida sem modelo e devolvida por extenso (terça-feira, 27/10/2026 às 14:00); se a frase não tiver data reconhecível, ele recusa em vez de adivinhar. Não avisa sozinho — você pergunta, ele responde.',
  '• Lembrete automático — a tela consulta a agenda a cada 45 segundos e avisa o que está chegando (o compromisso diz quantos minutos antes: 30 por padrão). Mesmo compromisso não avisa duas vezes; com a janela fechada, ninguém avisa.',
  '• O que ele já instalou — `sistema.instalados` lê o registro de auditoria e lista o que terminou com código 0, com o comando exato. Para .deb e .rpm ele sugere a remoção e o painel oferece o botão Desinstalar; para .msi e .exe, diz o que o Windows exige em vez de inventar.',
  '• Backup — "faz backup dos meus dados em E:/JARVIS-backups", "quanto vai pesar o backup", "quais backups eu tenho", "restaura o backup … para D:/restaurado". Compacta storage/ sem .venv, node_modules e .git, grava SHA-256 ao lado, confere o zip depois de escrever e avisa quando o destino está no mesmo disco dos dados.',
  '• Git só de leitura — "como está o git", "o que mudou no git", "últimos commits do git", "qual o remoto do git". Quatro consultas com argumentos fixos e shell=False; não faz commit, push, pull nem checkout, porque não existe campo para linha de comando.',
  '• Habilidades de fora — “importa as 8 habilidades do skills.sh” puxa o `SKILL.md` das oito pela API do GitHub; “usa a habilidade frontend-design para …” devolve o roteiro junto com o seu pedido. É texto de apoio, não código rodando.',
  '• PC — “abre o bloco de notas”, “abre o arquivo contrato.pdf”, “qual é o meu ip”, “quanto tem de espaço em disco”. Programa e comando saem de lista fechada (nada de linha livre), cada ação pede confirmação e exige `JARVIS_HOST_PC=1`; no Linux/macOS ele recusa.',
  '• Controle remoto do PC — no JARVIS conectado ao servidor do PC, diga “abre YouTube no PC”, “abre gov.br no computador”, “abre Drive no PC”, “abre Gmail no PC” ou “desligar o PC”. Abrir site e desligar pedem confirmação; o desligamento aguarda 60 segundos e pode ser cancelado. Sem “no PC”, abrir site continua no aparelho atual. O celular e o PC precisam alcançar o servidor na mesma rede, e `JARVIS_HOST_PC=1` deve estar ativo.',
  '• Várias habilidades — cole até 20 links depois de “importa estas habilidades” e ele importa em lote, um link que falha não derruba os outros.',
  '• GitHub — “ficha do repositório vercel-labs/agent-skills”, “lista os arquivos”, “lê o SKILL.md” ou “busca repositório de agent skills”. API pública, sem token, 60 pedidos por hora.',
  '• Correção — “não é essa, é a skill legal.article” ensina a correlação; “procure na web sobre isso” busca e guarda a resposta; “esqueça <pedido>” apaga as duas.',
  '• Agente local — quando a frase não é um comando conhecido, ele procura a skill certa, preenche os campos a partir da própria frase e executa sem modelo nenhum. Se não achar, monta uma skill local a partir de 20 receitas prontas (contar palavras, somar, converter unidades, datas…) e executa na hora. “minhas skills locais” mostra o que já foi criado.',
  '• Testar a IA de verdade — “testar ia” manda um pedido de verdade ao modelo, cronometra e diz qual provedor respondeu. As respostas de “oi”, “que horas são” e dos comandos são locais: não passam pelo modelo e não gastam nada.',
  '• Previsão do tempo — “vai chover hoje?”, “previsão do tempo em São José” ou “que tempo faz amanhã?”. A resposta vem do Open-Meteo, com a hora da leitura: não passa pelo modelo e não gasta cota. Sem cidade na frase ele usa JARVIS_CIDADE (padrão: Palhoça).',
  '• Calendário — “que dia é hoje?”, “hoje é quinta?”, “quantos dias faltam para o fim de semana?” e “quais os próximos feriados?”. '
  + 'É conta de calendário feita no PC: feriados nacionais fixos e os móveis (Carnaval, Sexta-feira Santa, Corpus Christi) calculados pela Páscoa — sem modelo e sem internet.',
  '• Seu jogo (APK) — “analisar jogo meu.apk” ou “como melhorar meu jogo?”. Ele lê o manifesto, descobre o motor (Unity, Godot, Unreal…), '
  + 'mede o que pesa e diz o ajuste certo em cada achado — arraste um ou dois APKs no analisar-jogo.bat. Nada sai da sua máquina.',
  '• Dois APKs — “analisar os dois jogos”: cada pacote fica na pasta dele, com o APK, o analise.txt e o analise.json juntos.',
  '• Testar no iPhone — “quero testar no meu iphone”: o APK não roda no iOS (a Apple só deixa app assinado por ela). '
  + 'O caminho de graça é exportar o MESMO jogo em WebGL/HTML5 e arrastar a pasta no testar-no-iphone.bat — '
  + 'ele sobe o jogo no seu Wi-Fi e mostra o endereço para abrir no Safari.',
  '• Sistema — “que horas são?”, “status do sistema” ou “executar resumo do dia”.',
].join('\n');
