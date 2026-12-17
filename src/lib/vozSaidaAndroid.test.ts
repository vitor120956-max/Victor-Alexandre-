import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { PonteDeSaidaAndroid } from './vozSaidaAndroid';
import {
  EVENTO_DE_SAIDA_ANDROID,
  falarComAndroid,
  ponteDeSaidaAndroid,
} from './vozSaidaAndroid';
import { PRAZO_DE_INICIO_MS, type RelogioLike } from './vozSaida';

const contextoGlobal = globalThis as unknown as { window?: Window };
const janelaOriginal = contextoGlobal.window;
const DUAS_FRASES = `${'a'.repeat(100)}. ${'b'.repeat(100)}.`;
let ponteAnterior: PonteDeSaidaAndroid | undefined;

beforeEach(() => {
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    writable: true,
    value: new EventTarget() as Window,
  });
  ponteAnterior = window.jarvisAndroidTts;
});

afterEach(() => {
  if (ponteAnterior) window.jarvisAndroidTts = ponteAnterior;
  else Reflect.deleteProperty(window, 'jarvisAndroidTts');

  if (janelaOriginal === undefined) delete contextoGlobal.window;
  else {
    Object.defineProperty(globalThis, 'window', {
      configurable: true,
      writable: true,
      value: janelaOriginal,
    });
  }
});

function criarRelogio() {
  const pendentes = new Map<number, { fn: () => void; ms: number }>();
  let proximoId = 0;
  const relogio: RelogioLike & { avancar: (ms: number) => void; quantos: () => number } = {
    agendar: (fn, ms) => {
      proximoId += 1;
      pendentes.set(proximoId, { fn, ms });
      return proximoId;
    },
    cancelar: (id) => {
      pendentes.delete(id);
    },
    avancar: (ms) => {
      for (const [id, item] of [...pendentes]) {
        if (item.ms <= ms && pendentes.has(id)) {
          pendentes.delete(id);
          item.fn();
        }
      }
    },
    quantos: () => pendentes.size,
  };
  return relogio;
}

function emitir(tipo: 'start' | 'done' | 'error', id: string, codigo?: string) {
  window.dispatchEvent(new CustomEvent(EVENTO_DE_SAIDA_ANDROID, {
    detail: { tipo, id, ...(codigo ? { codigo } : {}) },
  }));
}

function criarPonte() {
  return {
    falar: vi.fn(),
    parar: vi.fn(),
  } satisfies PonteDeSaidaAndroid;
}

describe('saída de voz nativa Android', () => {
  it('detecta apenas a ponte de TextToSpeech, sem confundi-la com o microfone', () => {
    expect(ponteDeSaidaAndroid()).toBeNull();
    const ponte = criarPonte();
    window.jarvisAndroidTts = ponte;
    expect(ponteDeSaidaAndroid()).toBe(ponte);
  });

  it('fala os pedaços em ordem e só termina após os callbacks nativos', async () => {
    const ponte = criarPonte();
    const relogio = criarRelogio();
    const estados: boolean[] = [];
    const promise = falarComAndroid(ponte, DUAS_FRASES, {
      taxa: 1.1,
      relogio,
      aoEstado: (estado) => estados.push(estado),
    });

    expect(ponte.falar).toHaveBeenCalledTimes(1);
    const [primeiroTexto, primeiroId, primeiraTaxa] = ponte.falar.mock.calls[0];
    expect(primeiroTexto).toBe(`${'a'.repeat(100)}.`);
    expect(primeiraTaxa).toBe(1.1);
    expect(estados).toEqual([true]);

    emitir('start', primeiroId);
    emitir('done', primeiroId);
    expect(ponte.falar).toHaveBeenCalledTimes(2);
    const [segundoTexto, segundoId] = ponte.falar.mock.calls[1];
    expect(segundoTexto).toBe(`${'b'.repeat(100)}.`);

    emitir('start', segundoId);
    emitir('done', segundoId);
    await expect(promise).resolves.toEqual({ terminou: true, falha: '', vozes: 1, pedacos: 2 });
    expect(estados).toEqual([true, false]);
    expect(relogio.quantos()).toBe(0);
  });

  it('envia o tom ao APK novo sem quebrar a ponte dos APKs antigos', async () => {
    const falarComTom = vi.fn();
    const ponte = { ...criarPonte(), falarComTom } satisfies PonteDeSaidaAndroid;
    const promise = falarComAndroid(ponte, 'Olá.', { tom: 0.92 });
    const [texto, id, taxa, tom] = falarComTom.mock.calls[0];

    expect(texto).toBe('Olá.');
    expect(taxa).toBe(1);
    expect(tom).toBe(0.92);
    emitir('start', id);
    emitir('done', id);
    await expect(promise).resolves.toMatchObject({ terminou: true, falha: '' });
  });

  it('dá um diagnóstico se o Android não confirmar o início e interrompe a fala atrasada', async () => {
    const ponte = criarPonte();
    const relogio = criarRelogio();
    const promise = falarComAndroid(ponte, 'Olá, JARVIS.', { relogio });
    const id = ponte.falar.mock.calls[0][1];

    relogio.avancar(PRAZO_DE_INICIO_MS);

    await expect(promise).resolves.toEqual({
      terminou: false,
      falha: 'android-tts-timeout',
      vozes: 1,
      pedacos: 0,
    });
    expect(ponte.parar).toHaveBeenCalledWith(id);
    expect(relogio.quantos()).toBe(0);
  });

  it('detecta uma fala que iniciou mas não concluiu', async () => {
    const ponte = criarPonte();
    const relogio = criarRelogio();
    const promise = falarComAndroid(ponte, 'Teste de voz.', { relogio });
    const id = ponte.falar.mock.calls[0][1];

    emitir('start', id);
    relogio.avancar(PRAZO_DE_INICIO_MS);

    await expect(promise).resolves.toMatchObject({ terminou: false, falha: 'synthesis-failed' });
    expect(ponte.parar).toHaveBeenCalledWith(id);
  });

  it('propaga uma falha explícita do mecanismo Android', async () => {
    const ponte = criarPonte();
    const promise = falarComAndroid(ponte, 'Teste de voz.');
    const id = ponte.falar.mock.calls[0][1];

    emitir('error', id, 'language-unavailable');

    await expect(promise).resolves.toMatchObject({
      terminou: false,
      falha: 'language-unavailable',
      pedacos: 0,
    });
  });

  it('ignora evento de uma fala antiga e trata interrupção como cancelamento, não como erro', async () => {
    const ponte = criarPonte();
    const promise = falarComAndroid(ponte, 'Teste de voz.');
    const id = ponte.falar.mock.calls[0][1];

    emitir('done', 'jarvis-tts-antigo-0');
    expect(ponte.falar).toHaveBeenCalledTimes(1);
    emitir('error', id, 'interrupted');

    await expect(promise).resolves.toMatchObject({ terminou: false, falha: '' });
  });
});
