import { normalizeText } from './utils';

/**
 * Recomendação musical pedida por voz dentro da conversa do YouTube.
 *
 * Regra combinada com a usuária: o JARVIS fala sempre que vai procurar
 * recomendações; usa a IA dele para sugerir música + artista; e, ao falar,
 * comenta **um único** dado sorteado (hora, dia da semana ou temperatura),
 * nunca todos. Sem IA, responde “IA fora do ar” e pergunta o que ela quer ouvir.
 */
export type SugestaoMusical = { musica: string; artista: string; genero?: string };

export type ContextoDoDia = {
  hora?: number | null;
  diaSemana?: string | null;
  temperaturaC?: number | null;
};

const PEDIDOS_DE_RECOMENDACAO = [
  /recomend/,
  /sugest/,
  /suger/,
  /indica/,
  /qual (a )?melhor (musica|som|faixa)/,
  /que (musica|som|faixa) (eu )?(ouco|coloco|toco|escut)/,
  /o que (eu )?(ouco|coloco|toco|escut) (hoje|agora)/,
  /me (poe|coloca|bota) (uma|alguma) (musica|coisa)/,
];

const RESPOSTAS_DE_SIM = [
  /^(sim|si)\b/,
  /^(pode|pode ser|pode sim)\b/,
  /^(isso|isso mesmo|claro|com certeza|aceito)\b/,
  /^(quero|quero sim|bora|vamos)\b/,
  /^(coloque|coloca|colocar|poe|poem|ponha|bota|bote|toca|toque|manda|play)\b/,
  /^(ok|okay|beleza|blz|tranquilo)\b/,
  /^(sim,? pode|aham|uhum)\b/,
];

const RESPOSTAS_DE_NAO = [
  /^nao\b/,
  /^(dispenso|deixa|deixa pra la|outra|outra hora)\b/,
  /^(no)\b/,
];

/** Detecta “que música você me recomenda para hoje?” e variantes. */
export function detectarPedidoDeRecomendacao(texto: string): boolean {
  const t = normalizeText(texto || '');
  if (!t) return false;
  const falaDeMusica = /musica|som|faixa|playlist|ouvir|escutar|tocar|ouco|toco|coloc/.test(t);
  if (!falaDeMusica && !/recomend|sugest|indica/.test(t)) return false;
  return PEDIDOS_DE_RECOMENDACAO.some((padrao) => padrao.test(t));
}

/** “sim”/“não” para a sugestão pendente; null quando é outra ordem. */
export function respostaDeConfirmacaoDaSugestao(texto: string): 'sim' | 'nao' | null {
  const t = normalizeText(texto || '').replace(/[.,!?]+$/g, '').trim();
  if (!t) return null;
  const negacaoPrimeiro = RESPOSTAS_DE_NAO.some((padrao) => padrao.test(t));
  if (negacaoPrimeiro) return 'nao';
  if (RESPOSTAS_DE_SIM.some((padrao) => padrao.test(t))) return 'sim';
  return null;
}

/**
 * Lê a resposta da IA. Aceita JSON estrito e, como plano B, a forma
 * “Sugestão: Artista – Música”, sem inventar nada quando não houver sugestão.
 */
export function extrairSugestaoDaIA(resposta: string): SugestaoMusical | null {
  const bruto = (resposta || '').trim();
  if (!bruto) return null;
  const json = bruto.match(/\{[\s\S]*\}/);
  if (json) {
    try {
      const dados = JSON.parse(json[0]) as Record<string, unknown>;
      const musica = String(dados.musica ?? dados.música ?? dados.song ?? '').trim();
      const artista = String(dados.artista ?? dados.artist ?? '').trim();
      const genero = String(dados.genero ?? dados.gênero ?? dados.genre ?? '').trim();
      if (musica || artista) {
        return { musica: musica || artista, artista: artista || musica, ...(genero ? { genero } : {}) };
      }
    } catch {
      // segue para o plano B
    }
  }
  const linha = bruto.match(/(?:sugest[aã]o|recomendo|indico)\s*[:\-]\s*(.+)/i);
  const alvo = (linha ? linha[1] : bruto).split('\n')[0].trim().replace(/[.“”"]+$/g, '');
  const partes = alvo.split(/\s+[-–—]\s+/);
  if (partes.length >= 2) {
    const artista = partes[0].trim();
    const musica = partes.slice(1).join(' - ').trim();
    if (artista && musica) return { musica, artista };
  }
  return null;
}

const INTRODUCOES = {
  hora: (hora: number) => (hora < 12 ? 'Nesta manhã,' : hora < 18 ? 'Nesta tarde,' : 'Nesta noite,'),
  diaSemana: (dia: string) => `Como hoje é ${dia},`,
  temperatura: (temperatura: number) => `Com ${Math.round(temperatura)} graus agora,`,
};

/** Sorteia **um** dado disponível; nunca devolve dois. */
export function escolherIntroducao(
  contexto: ContextoDoDia,
  sortear: () => number = Math.random,
): string | null {
  const opcoes: Array<() => string> = [];
  if (typeof contexto.hora === 'number' && Number.isFinite(contexto.hora)) {
    opcoes.push(() => INTRODUCOES.hora(contexto.hora as number));
  }
  if (contexto.diaSemana) opcoes.push(() => INTRODUCOES.diaSemana(contexto.diaSemana as string));
  if (typeof contexto.temperaturaC === 'number' && Number.isFinite(contexto.temperaturaC)) {
    opcoes.push(() => INTRODUCOES.temperatura(contexto.temperaturaC as number));
  }
  if (!opcoes.length) return null;
  const indice = Math.min(opcoes.length - 1, Math.max(0, Math.floor(sortear() * opcoes.length)));
  return opcoes[indice]();
}

/** Frase final: um dado + sugestão + pergunta de confirmação. */
export function montarFraseSugestao(introducao: string | null, sugestao: SugestaoMusical): string {
  const nome = [sugestao.artista, sugestao.musica]
    .filter((parte) => Boolean(parte && parte.trim()))
    .filter((parte, indice, lista) => lista.indexOf(parte) === indice)
    .join(' – ');
  const inicio = introducao ? `${introducao} ` : '';
  return `${inicio}Sugestão: ${nome}. Deseja ouvir isso, senhor?`;
}

/** Texto enviado à camada de mídia quando ela aceita a sugestão. */
export function comandoParaTocarSugestao(sugestao: SugestaoMusical): string {
  return `tocar ${sugestao.musica} ${sugestao.artista}`.replace(/\s+/g, ' ').trim();
}
