/**
 * 0.103.0 — a palavra que chama o JARVIS.
 *
 * O dono quer chamar o JARVIS como se chama um assistente: diz "Jarvis" e ele
 * escuta. O navegador entrega a fala já em texto; o que este arquivo faz é
 * achar a palavra no meio da frase e separar o que veio depois dela — que é o
 * pedido.
 *
 * Duas regras que os testes prendem:
 *
 * 1. A palavra pode estar no começo ("Jarvis, que horas são?") ou no meio
 *    ("oi Jarvis, abre o bloco de notas"); o pedido é o que vem **depois** da
 *    última vez que ela aparece. Pedido antes da palavra não é capturado — é
 *    o que o Google Assistant faz também.
 * 2. Palavra parecida não é palavra: "jardim", "jarra" e "jarvisão" não
 *    chamam ninguém.
 */

/** Como o reconhecedor costuma escrever "Jarvis" em português. */
export const PALAVRAS_DE_ATIVACAO: readonly string[] = Object.freeze([
  'jarvis',
  'jarvez',
  'jarves',
  'jarvix',
  'javis',
  'charvis',
  'darvis',
  'travis',
]);

export interface Ativacao {
  /** A palavra de ativação apareceu na frase. */
  achou: boolean;
  /** O que veio depois da palavra, sem a pontuação de ligação. Vazio quando ela veio sozinha ou por último. */
  comando: string;
  /** A palavra encontrada, sem acento e em minúsculas. */
  palavra: string;
}

const FONTE = PALAVRAS_DE_ATIVACAO.map((palavra) => palavra.replace(/a/g, '[aá]')).join('|');
const PADRAO = new RegExp(`(^|[^\\p{L}\\p{N}])(${FONTE})(?![\\p{L}\\p{N}])`, 'giu');

export function normalizar(texto: string): string {
  return String(texto ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

const COMANDOS_DE_MUDO = new Set([
  'fique em silencio',
  'desligar',
  'desligue',
  'mutar',
  'mute',
  'silenciar',
  'mudo',
]);

/** Reconhece ordens curtas de mudo sem aceitar frases acidentalmente parecidas. */
export function ehComandoDeMudo(texto: string): boolean {
  const frase = normalizar(texto).replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  return COMANDOS_DE_MUDO.has(frase);
}

export function encontrarAtivacao(texto: string): Ativacao {
  const frase = String(texto ?? '');
  let ultima: RegExpExecArray | null = null;
  PADRAO.lastIndex = 0;
  for (let achado = PADRAO.exec(frase); achado; achado = PADRAO.exec(frase)) {
    ultima = achado;
  }
  if (!ultima) return { achou: false, comando: '', palavra: '' };
  const resto = frase.slice(ultima.index + ultima[0].length);
  return {
    achou: true,
    comando: resto.replace(/^[\s,.;:!?)\]}\-–—'"“”]+/, '').trim(),
    palavra: normalizar(ultima[2]),
  };
}
