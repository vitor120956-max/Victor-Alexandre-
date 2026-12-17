/**
 * 0.105.0 — a voz do JARVIS que não sai: `falarCom` e `relatorioDaVoz`.
 *
 * O que estes testes seguram:
 *
 * 1. os pedaços são falados em ordem e a promise só resolve no fim;
 * 2. sem `onstart` no prazo, a fala vira `nao-iniciou` — e o sintetizador é
 *    cancelado, para uma fala atrasada não tocar depois do relatório;
 * 3. `onerror` do navegador vira falha com o código; `canceled`/`interrupted`
 *    que o próprio JARVIS pediu não vira nada;
 * 4. uma fala mais nova toma o lugar da antiga sem falhar;
 * 5. o prazo de segurança do pedaço (o Chrome engole o `onend`) avança;
 * 6. a tabela do relatório: cada código vira uma causa, um texto e passos, e
 *    só as causas que o aparelho explica pedem a leitura do volume de mídia.
 */
import { describe, expect, it, vi } from 'vitest';
import {
  CAUSAS_DE_VOZ_QUE_MERECEM_LEITURA,
  PAUSA_APOS_CANCELAR_MS,
  PRAZO_DE_INICIO_MS,
  classificarVoz,
  falarCom,
  mereceLeituraDoAparelho,
  relatorioDaVoz,
  vozDoIdioma,
  type RelogioLike,
  type SintetizadorLike,
  type UtteranceLike,
} from './vozSaida';

// Os eventos do dublê são mais simples que os do navegador: `onstart` e `onend`
// sem argumento, `onerror` só com o `error`.
interface UtteranceFalso extends Omit<UtteranceLike, 'onstart' | 'onend' | 'onerror'> {
  texto: string;
  onstart: (() => void) | null;
  onend: (() => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
}

class SintetizadorFalso implements SintetizadorLike {
  falas: UtteranceFalso[] = [];
  cancelamentos = 0;
  vozes: Array<{ lang: string }>;

  constructor(vozes: Array<{ lang: string }> = [{ lang: 'pt-BR' }]) {
    this.vozes = vozes;
  }

  speak(utterance: UtteranceLike): void {
    this.falas.push(utterance as UtteranceFalso);
  }

  cancel(): void {
    this.cancelamentos += 1;
  }

  getVoices(): ArrayLike<{ lang: string }> {
    return this.vozes;
  }
}

function relogioFalso() {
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
        // Um relógio que foi cancelado no meio do laço não dispara.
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

const criar = (texto: string): UtteranceFalso => ({
  texto,
  lang: '',
  rate: 1,
  pitch: 1,
  voice: null,
  onstart: null,
  onend: null,
  onerror: null,
});

// Duas frases que não cabem juntas no limite de um pedaço (180 caracteres).
const DUAS_FRASES = `${'a'.repeat(100)}. ${'b'.repeat(100)}.`;

function comecar(texto: string, sintetizador = new SintetizadorFalso(), extra: Record<string, unknown> = {}) {
  const relogio = relogioFalso();
  const estados: boolean[] = [];
  const promise = falarCom(sintetizador, criar, texto, {
    relogio,
    aoEstado: (falando) => estados.push(falando),
    ...extra,
  });
  // A fala só começa depois da pausa que o Android precisa.
  relogio.avancar(PAUSA_APOS_CANCELAR_MS);
  return { promise, relogio, sintetizador, estados };
}

describe('falarCom', () => {
  it('fala os pedaços em ordem e termina', async () => {
    const { promise, sintetizador, estados, relogio } = comecar(DUAS_FRASES);

    // Um pedaço de cada vez: o segundo só entra depois do `onend` do primeiro.
    expect(sintetizador.falas.map((fala) => fala.texto)).toEqual([`${'a'.repeat(100)}.`]);
    expect(sintetizador.falas[0].lang).toBe('pt-BR');
    expect(estados).toEqual([true, true]);

    sintetizador.falas[0].onstart?.();
    sintetizador.falas[0].onend?.();
    expect(sintetizador.falas.map((fala) => fala.texto)).toEqual([`${'a'.repeat(100)}.`, `${'b'.repeat(100)}.`]);
    sintetizador.falas[1].onstart?.();
    sintetizador.falas[1].onend?.();

    await expect(promise).resolves.toEqual({ terminou: true, falha: '', vozes: 1, pedacos: 2 });
    expect(estados.at(-1)).toBe(false);
    expect(relogio.quantos()).toBe(0);
  });

  it('sem onstart no prazo, a fala vira falha e o sintetizador é cancelado', async () => {
    const { promise, sintetizador, relogio } = comecar('Olá, dono.');
    const cancelamentosAntes = sintetizador.cancelamentos;

    relogio.avancar(PRAZO_DE_INICIO_MS);

    await expect(promise).resolves.toEqual({ terminou: false, falha: 'nao-iniciou', vozes: 1, pedacos: 0 });
    // O cancelamento inicial mais o da falha: uma fala atrasada não toca
    // depois de o relatório aparecer.
    expect(sintetizador.cancelamentos).toBe(cancelamentosAntes + 1);
  });

  it('o onstart no prazo desarma o relógio da falha', async () => {
    const { promise, sintetizador, relogio } = comecar('Olá, dono.');

    sintetizador.falas[0].onstart?.();
    relogio.avancar(PRAZO_DE_INICIO_MS * 3);
    sintetizador.falas[0].onend?.();

    await expect(promise).resolves.toMatchObject({ terminou: true, falha: '' });
  });

  it('erro do navegador vira falha com o código', async () => {
    const { promise, sintetizador } = comecar('Olá, dono.');

    sintetizador.falas[0].onerror?.({ error: 'not-allowed' });

    await expect(promise).resolves.toMatchObject({ terminou: false, falha: 'not-allowed' });
  });

  it('erro sem código não vira string vazia', async () => {
    const { promise, sintetizador } = comecar('Olá, dono.');

    sintetizador.falas[0].onerror?.({});

    await expect(promise).resolves.toMatchObject({ falha: 'erro' });
  });

  it('cancelado por fora para a fala sem virar falha', async () => {
    const { promise, sintetizador } = comecar(DUAS_FRASES);

    sintetizador.falas[0].onstart?.();
    sintetizador.falas[0].onerror?.({ error: 'interrupted' });

    await expect(promise).resolves.toEqual({ terminou: false, falha: '', vozes: 1, pedacos: 0 });
    expect(sintetizador.falas).toHaveLength(1);
  });

  it('uma fala mais nova toma o lugar da antiga sem falhar', async () => {
    let dono = true;
    const { promise, sintetizador, relogio } = comecar(DUAS_FRASES, new SintetizadorFalso(), {
      ativo: () => dono,
    });

    dono = false;
    sintetizador.falas[0].onstart?.();
    sintetizador.falas[0].onend?.();

    await expect(promise).resolves.toEqual({ terminou: false, falha: '', vozes: 1, pedacos: 1 });
    expect(sintetizador.falas).toHaveLength(1);
    expect(relogio.quantos()).toBe(0);
  });

  it('fala mais nova que começa antes da pausa: a antiga nem fala', async () => {
    let dono = true;
    const sintetizador = new SintetizadorFalso();
    const relogio = relogioFalso();
    const promise = falarCom(sintetizador, criar, 'Primeira.', { relogio, ativo: () => dono });

    dono = false;
    relogio.avancar(PAUSA_APOS_CANCELAR_MS);

    await expect(promise).resolves.toMatchObject({ terminou: false, falha: '' });
    expect(sintetizador.falas).toHaveLength(0);
  });

  it('o prazo de segurança do pedaço avança quando o Chrome engole o onend', async () => {
    const { promise, sintetizador, relogio } = comecar(DUAS_FRASES);

    sintetizador.falas[0].onstart?.();
    // O prazo do pedaço é o maior entre 4 s e 160 ms por caractere.
    relogio.avancar(101 * 160);
    // O `cancel()` do prazo dispara `onerror` com `canceled` no mesmo instante:
    // é deste pedaço, então não pode encerrar a fala.
    sintetizador.falas[0].onerror?.({ error: 'canceled' });

    expect(sintetizador.falas).toHaveLength(2);
    sintetizador.falas[1].onstart?.();
    sintetizador.falas[1].onend?.();

    await expect(promise).resolves.toEqual({ terminou: true, falha: '', vozes: 1, pedacos: 2 });
  });

  it('texto vazio não fala nem cancela', async () => {
    const sintetizador = new SintetizadorFalso();
    const relogio = relogioFalso();

    await expect(falarCom(sintetizador, criar, '   ', { relogio })).resolves.toEqual({
      terminou: true,
      falha: '',
      vozes: 1,
      pedacos: 0,
    });
    expect(sintetizador.falas).toHaveLength(0);
    expect(sintetizador.cancelamentos).toBe(0);
  });

  it('escolhe a voz em português e a taxa', () => {
    const sintetizador = new SintetizadorFalso([{ lang: 'en-US' }, { lang: 'pt-BR' }]);
    const relogio = relogioFalso();

    void falarCom(sintetizador, criar, 'Olá.', { relogio, taxa: 1.2, tom: 0.92 });
    relogio.avancar(PAUSA_APOS_CANCELAR_MS);

    expect(sintetizador.falas[0].voice).toBe(sintetizador.vozes[1]);
    expect(sintetizador.falas[0].rate).toBe(1.2);
    expect(sintetizador.falas[0].pitch).toBe(0.92);
  });

  it('sem voz em português, fala sem voz escolhida', () => {
    const sintetizador = new SintetizadorFalso([{ lang: 'en-US' }]);
    const relogio = relogioFalso();

    void falarCom(sintetizador, criar, 'Olá.', { relogio });
    relogio.avancar(PAUSA_APOS_CANCELAR_MS);

    expect(sintetizador.falas[0].voice).toBeNull();
  });

  it('sem pausa, a fala começa na hora', () => {
    const sintetizador = new SintetizadorFalso();
    const relogio = relogioFalso();

    void falarCom(sintetizador, criar, 'Olá.', { relogio, pausaAposCancelarMs: 0 });

    expect(sintetizador.falas).toHaveLength(1);
  });

  it('o relógio padrão é o do navegador', async () => {
    vi.useFakeTimers();
    try {
      const sintetizador = new SintetizadorFalso();
      const promise = falarCom(sintetizador, criar, 'Olá.');
      vi.advanceTimersByTime(PAUSA_APOS_CANCELAR_MS);
      expect(sintetizador.falas).toHaveLength(1);
      sintetizador.falas[0].onstart?.();
      sintetizador.falas[0].onend?.();
      await expect(promise).resolves.toMatchObject({ terminou: true });
    } finally {
      vi.useRealTimers();
    }
  });
});

describe('vozDoIdioma', () => {
  it('pega a primeira voz do idioma', () => {
    expect(vozDoIdioma([{ lang: 'en-US' }, { lang: 'PT-br' }], 'pt-BR')).toEqual({ lang: 'PT-br' });
  });

  it('sem voz do idioma, devolve undefined', () => {
    expect(vozDoIdioma([{ lang: 'en-US' }], 'pt-BR')).toBeUndefined();
    expect(vozDoIdioma([], 'pt-BR')).toBeUndefined();
  });
});

describe('relatorioDaVoz', () => {
  const casos: Array<[string, number, string]> = [
    ['sem-suporte', 0, 'sem-suporte'],
    ['nao-iniciou', 0, 'sem-vozes'],
    ['nao-iniciou', 3, 'nao-iniciou'],
    ['android-tts-timeout', 1, 'nao-iniciou'],
    ['language-unavailable', 2, 'sem-motor'],
    ['voice-unavailable', 2, 'sem-motor'],
    ['synthesis-unavailable', 2, 'sem-motor'],
    ['synthesis-failed', 2, 'sem-motor'],
    ['not-allowed', 2, 'sem-permissao'],
    ['audio-busy', 2, 'ocupado'],
    ['audio-hardware', 2, 'ocupado'],
    ['network', 2, 'rede'],
    ['text-too-long', 2, 'erro'],
    ['', 2, 'erro'],
  ];

  it.each(casos)('código %s com %i vozes vira %s', (codigo, vozes, causa) => {
    expect(classificarVoz({ codigo, vozes })).toBe(causa);
  });

  it.each(casos)('o relatório de %s com %i vozes tem título, texto e passos', (codigo, vozes, causa) => {
    const relatorio = relatorioDaVoz({ codigo, vozes });

    expect(relatorio.causa).toBe(causa);
    expect(relatorio.titulo.length).toBeGreaterThan(5);
    expect(relatorio.texto.length).toBeGreaterThan(10);
    expect(relatorio.passos.length).toBeGreaterThan(0);
    expect(relatorio.codigo).toBe(codigo);
    const tudo = [relatorio.titulo, relatorio.texto, ...relatorio.passos].join(' ');
    expect(tudo).not.toMatch(/\*\*|`/);
  });

  it('sem voz nenhuma, o relatório diz que o aparelho não tem voz', () => {
    const relatorio = relatorioDaVoz({ codigo: 'nao-iniciou', vozes: 0 });

    expect(relatorio.causa).toBe('sem-vozes');
    expect(relatorio.texto).toContain('nenhuma voz');
    expect(relatorio.passos.join(' ')).toContain('Texto para voz');
  });

  it('com vozes, o relatório diz quantas são e quanto tempo esperou', () => {
    const relatorio = relatorioDaVoz({ codigo: 'nao-iniciou', vozes: 1 });

    expect(relatorio.causa).toBe('nao-iniciou');
    expect(relatorio.texto).toContain('1 voz');
    expect(relatorio.texto).toContain(`${PRAZO_DE_INICIO_MS / 1000} segundos`);
    expect(relatorio.passos.join(' ')).toContain('volume de mídia');
  });

  it('com várias vozes, o plural está certo', () => {
    expect(relatorioDaVoz({ codigo: 'nao-iniciou', vozes: 4 }).texto).toContain('4 vozes');
  });

  it('explica especificamente quando o TextToSpeech Android não iniciou', () => {
    const relatorio = relatorioDaVoz({ codigo: 'android-tts-timeout', vozes: 1 });
    expect(relatorio.causa).toBe('nao-iniciou');
    expect(relatorio.texto).toContain('Android não confirmou');
    expect(relatorio.passos.join(' ')).toContain('Texto para voz');
  });

  it('código desconhecido aparece no texto', () => {
    expect(relatorioDaVoz({ codigo: 'text-too-long', vozes: 2 }).texto).toContain('text-too-long');
  });

  it('só as causas que o aparelho explica pedem a leitura', () => {
    expect(CAUSAS_DE_VOZ_QUE_MERECEM_LEITURA.has('sem-suporte')).toBe(false);
    expect(CAUSAS_DE_VOZ_QUE_MERECEM_LEITURA.has('sem-permissao')).toBe(false);
    expect(mereceLeituraDoAparelho('sem-suporte')).toBe(false);
    expect(mereceLeituraDoAparelho('sem-permissao')).toBe(false);
    for (const causa of ['sem-vozes', 'nao-iniciou', 'sem-motor', 'ocupado', 'rede', 'erro'] as const) {
      expect(mereceLeituraDoAparelho(causa)).toBe(true);
    }
  });
});
