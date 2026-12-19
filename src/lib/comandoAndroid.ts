import { normalizeText } from './utils';

export type AppAndroidPermitido = 'whatsapp' | 'youtube' | 'youtube-revanced';

function normalizarPedidoDeAbrirAndroid(texto: string): string {
  let comando = normalizeText(texto).trim().replace(/[.!?]+$/g, '');
  comando = comando.replace(/^(?:(?:ei|oi|jarvis|assistente|chat|por favor)[\s,:-]+)+/, '');
  comando = comando.replace(/^(?:eu\s+)?(?:quero|queria|gostaria)(?:\s+(?:que|q)(?:\s+(?:voce|vc))?)?\s+/, '');
  comando = comando.replace(/\s*,?\s*(?:por favor|pfv|pf)$/, '');
  return comando.trim();
}

/** Detecta pedido explícito de abrir um aplicativo, sem confundir navegação/pesquisa. */
export function ehPedidoDeAbrirAppAndroid(texto: string): boolean {
  const comando = normalizarPedidoDeAbrirAndroid(texto);
  return /^(?:(?:pode|poderia)\s+)?(?:abrir|abre|abra)\s+(?:(?:o|a)\s+)?[a-z0-9][a-z0-9 ._-]*(?:\s+(?:no app|no aplicativo|aplicativo))?$/.test(comando);
}

/** Detecção de destino deliberadamente fechada: só WhatsApp e YouTube. */
export function detectarPedidoAbrirAppAndroid(texto: string): AppAndroidPermitido | null {
  const comando = normalizarPedidoDeAbrirAndroid(texto);
  const correspondencia = comando.match(
    /^(?:(?:pode|poderia)\s+)?(?:abrir|abre|abra)\s+(?:(?:o|a)\s+)?(whatsapp|youtube\s+revanced|revanced|youtube)(?:\s+(?:no app|no aplicativo|aplicativo))?$/,
  );
  if (!correspondencia) return null;
  if (correspondencia[1] === 'whatsapp') return 'whatsapp';
  if (correspondencia[1] === 'youtube') return 'youtube';
  return 'youtube-revanced';
}

export function nomeDoAppAndroid(app: AppAndroidPermitido): string {
  if (app === 'youtube-revanced') return 'YouTube ReVanced';
  return app === 'youtube' ? 'YouTube' : 'WhatsApp';
}
