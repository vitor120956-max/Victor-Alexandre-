import { normalizeText } from './utils';

export type AppAndroidPermitido = 'whatsapp' | 'youtube' | 'youtube-revanced';

export const PRAZO_DE_CONFIRMACAO_DE_APP_MS = 30_000;

function normalizarPedidoDeAbrirAndroid(texto: string): string {
  let comando = normalizeText(texto).replace(/[^a-z0-9\s_-]/g, ' ').trim().replace(/\s+/g, ' ');
  comando = comando.replace(/^(?:(?:ei|oi|jarvis|assistente|chat|por favor)[\s,:-]+)+/, '');
  // O reconhecedor offline às vezes transcreve “Jarvis, abrir” como “já abriu”
  // ou “abri”. Só normalizamos a forma verbal no início; o destino continua
  // limitado à allowlist.
  comando = comando.replace(/^ja\s+(?:abri(?:u)?|abrir|abre|abra)\s+/, 'abrir ');
  comando = comando.replace(/^(?:abri(?:u)?|abre|abra)\s+/, 'abrir ');
  comando = comando.replace(/^(?:eu\s+)?(?:quero|queria|gostaria)(?:\s+(?:que|q)(?:\s+(?:voce|vc))?)?\s+/, '');
  // Formas de navegação ditadas no teste: “entrar no”, “ir para” e “acessar”.
  // Continuam sujeitas à mesma allowlist e à confirmação explícita do app.
  comando = comando.replace(/^(?:(?:pode|poderia)\s+)?(?:entrar|entre)\s+(?:no|na|em|ao|a)\s+/, 'abrir ');
  comando = comando.replace(/^(?:(?:pode|poderia)\s+)?(?:ir|va|vai)\s+(?:para|pra|pro|ao|a|ate)\s+/, 'abrir ');
  comando = comando.replace(/^(?:(?:pode|poderia)\s+)?(?:acessar|acesse|iniciar|inicie)\s+/, 'abrir ');
  comando = comando.replace(/\s*,?\s*(?:por favor|pfv|pf)$/, '');
  return comando.trim();
}

function alvoDoPedido(comando: string): string[] {
  return comando
    .replace(/^(?:(?:pode|poderia)\s+)?(?:abrir|abre|abra)\s+/, '')
    .replace(/\s+(?:no app|no aplicativo|aplicativo)$/, '')
    .split(/\s+/)
    .filter((palavra) => palavra && !['eu', 'o', 'a', 'de', 'do', 'da'].includes(palavra));
}

function distanciaDeEdicao(a: string, b: string): number {
  const linha = Array.from({ length: b.length + 1 }, (_, indice) => indice);
  for (let i = 1; i <= a.length; i += 1) {
    let diagonal = linha[0];
    linha[0] = i;
    for (let j = 1; j <= b.length; j += 1) {
      const acima = linha[j];
      linha[j] = Math.min(
        linha[j] + 1,
        linha[j - 1] + 1,
        diagonal + (a[i - 1] === b[j - 1] ? 0 : 1),
      );
      diagonal = acima;
    }
  }
  return linha[b.length];
}

function ehReVanced(palavra: string): boolean {
  return palavra.startsWith('reva')
    || palavra.startsWith('riva')
    || (palavra.length >= 6 && distanciaDeEdicao(palavra, 'revanced') <= 2);
}

function alvoYouTubeReVanced(comando: string): boolean {
  const palavras = alvoDoPedido(comando);
  const semYouTube = palavras.filter((palavra) => palavra !== 'youtube');
  return semYouTube.length === 1 && ehReVanced(semYouTube[0]);
}

/** Detecta pedido explícito de abrir app; também aceita “ReVanced” sozinho como atalho. */
export function ehPedidoDeAbrirAppAndroid(texto: string): boolean {
  const comando = normalizarPedidoDeAbrirAndroid(texto);
  const pedidoExplicito = /^(?:(?:pode|poderia)\s+)?(?:abrir|abre|abra)\s+(?:(?:o|a)\s+)?[a-z0-9][a-z0-9 ._-]*(?:\s+(?:no app|no aplicativo|aplicativo))?$/.test(comando);
  const palavraDeAtivacao = alvoYouTubeReVanced(comando) && !/^(?:(?:pode|poderia)\s+)?(?:abrir|abre|abra)\s+/.test(comando);
  return pedidoExplicito || palavraDeAtivacao;
}

/** Destinos nativos fechados: WhatsApp, YouTube comum e YouTube ReVanced reconhecido. */
export function detectarPedidoAbrirAppAndroid(texto: string): AppAndroidPermitido | null {
  const comando = normalizarPedidoDeAbrirAndroid(texto);
  const palavras = alvoDoPedido(comando);
  const semYouTube = palavras.filter((palavra) => palavra !== 'youtube');
  if (semYouTube.length === 1 && semYouTube[0] === 'whatsapp') return 'whatsapp';
  if (palavras.length === 1 && palavras[0] === 'youtube') return 'youtube';
  if (alvoYouTubeReVanced(comando)) return 'youtube-revanced';
  return null;
}

/** Devolve o conteúdo de uma fala dirigida ao JARVIS, com o nome no início ou no fim. */
export function extrairFalaDirigidaAoJarvis(texto: string): string | null {
  let comando = normalizeText(texto).replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim();
  const chamadaNoInicio = /^(?:(?:ei|oi)\s+)?jarvis(?:\s+|$)/.test(comando);
  const chamadaNoFim = /(?:^|\s)jarvis$/.test(comando);
  if (!chamadaNoInicio && !chamadaNoFim) return null;
  if (chamadaNoInicio) comando = comando.replace(/^(?:(?:ei|oi)\s+)?jarvis\s*/, '');
  if (chamadaNoFim) comando = comando.replace(/(?:^|\s)jarvis$/, '').trim();
  return comando || null;
}

/** Pergunta curta de presença que deve receber uma resposta imediata mesmo no app externo. */
export function ehPerguntaDePresencaJarvis(texto: string): boolean {
  const comando = normalizeText(texto).replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim();
  if (comando === 'jarvis') return true;
  return /\b(?:voce|vc)\s+(?:esta|ta)\s+(?:(?:me)\s+)?(?:ouvindo|escutando|ai|aqui)\b/.test(comando)
    || /\b(?:esta|ta)\s+(?:me\s+)?(?:ouvindo|escutando)\b/.test(comando)
    || /\bme\s+(?:ouve|escuta)\b/.test(comando);
}

export function nomeDoAppAndroid(app: AppAndroidPermitido): string {
  if (app === 'youtube-revanced') return 'YouTube ReVanced';
  return app === 'youtube' ? 'YouTube' : 'WhatsApp';
}
