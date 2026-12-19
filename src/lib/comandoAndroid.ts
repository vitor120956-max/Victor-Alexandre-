import { normalizeText } from './utils';

export type AppAndroidPermitido = 'whatsapp' | 'youtube';

/** Detecção deliberadamente fechada: só comandos explícitos de abrir os apps. */
export function detectarPedidoAbrirAppAndroid(texto: string): AppAndroidPermitido | null {
  const comando = normalizeText(texto).trim().replace(/[.!?]+$/g, '');
  const correspondencia = comando.match(
    /^(?:(?:por favor),?\s+)?(?:abrir|abre|abra|quero abrir|quero que abra|pode abrir)(?:\s+o)?\s+(whatsapp|youtube)(?:\s+(?:no app|no aplicativo|aplicativo))?$/,
  );
  if (!correspondencia) return null;
  return correspondencia[1] as AppAndroidPermitido;
}

export function nomeDoAppAndroid(app: AppAndroidPermitido): string {
  return app === 'youtube' ? 'YouTube' : 'WhatsApp';
}
