import { describe, expect, it, vi } from 'vitest';
import {
  analisarAmostras,
  definirGravarComMicrofone,
  deveAtivarGravacao,
  escolherMicrofoneAutomatico,
  garantirMicrofonePreferido,
  gravarComMicrofoneEscolhido,
  listarMicrofonesDoNavegador,
  medirCom,
  medirMicrofone,
  microfonePreferido,
  nomeDoErro,
  salvarMicrofonePreferido,
  type AnalisadorDeAudio,
} from './medirMicrofone';

/** Relógio de mentira: cada chamada anda `passo` milissegundos. */
function relogio(passo: number): () => number {
  let agora = 0;
  return () => {
    const atual = agora;
    agora += passo;
    return atual;
  };
}

function analisadorDe(
  quadros: number[][],
  parar = vi.fn(),
  dispositivo?: string,
): AnalisadorDeAudio & { chamadas: number } {
  const estado = { chamadas: 0 };
  return {
    get chamadas() {
      return estado.chamadas;
    },
    ler: () => {
      const quadro = quadros[Math.min(estado.chamadas, quadros.length - 1)];
      estado.chamadas += 1;
      return quadro;
    },
    parar,
    ...(dispositivo ? { dispositivo } : {}),
  };
}

describe('analisarAmostras', () => {
  it('silêncio dá zero', () => {
    expect(analisarAmostras([0, 0, 0, 0])).toEqual({ nivel: 0, pico: 0 });
  });

  it('o pico é o maior valor absoluto, e o nível é o RMS', () => {
    const { nivel, pico } = analisarAmostras([0.5, -0.5, 0, 0]);
    expect(pico).toBe(0.5);
    expect(nivel).toBeCloseTo(Math.sqrt((0.25 + 0.25) / 4), 6);
  });

  it('sinal negativo conta como positivo', () => {
    expect(analisarAmostras([-0.8, -0.8]).pico).toBe(0.8);
  });

  it('quadro vazio não quebra', () => {
    expect(analisarAmostras([])).toEqual({ nivel: 0, pico: 0 });
  });
});

describe('medirCom', () => {
  it('mede durante a duração pedida e devolve o maior pico', async () => {
    const analisador = analisadorDe([[0.1, 0.1], [0.4, -0.6], [0.05, 0.05]]);
    const medicao = await medirCom(analisador, { duracaoMs: 400, intervaloMs: 100, agora: relogio(100), dormir: async () => undefined });

    expect(medicao.feita).toBe(true);
    expect(medicao.pico).toBeCloseTo(0.6, 6);
    expect(medicao.nivel).toBeGreaterThan(0);
    expect(analisador.chamadas).toBe(3);
  });

  it('avisa o nível a cada quadro, com o pico acumulado', async () => {
    const analisador = analisadorDe([[0.1], [0.5], [0.2]]);
    const niveis: Array<[number, number]> = [];

    await medirCom(analisador, {
      duracaoMs: 400,
      intervaloMs: 100,
      agora: relogio(100),
      dormir: async () => undefined,
      aoNivel: (nivel, pico) => niveis.push([nivel, pico]),
    });

    expect(niveis.map(([, pico]) => pico)).toEqual([0.1, 0.5, 0.5]);
  });

  it('propaga o nome do dispositivo que o navegador abriu', async () => {
    const analisador = analisadorDe([[0, 0]], vi.fn(), 'Padrão - Áudio CD (VIA HD Audio)');
    const medicao = await medirCom(analisador, { duracaoMs: 200, intervaloMs: 100, agora: relogio(100), dormir: async () => undefined });

    expect(medicao.dispositivo).toBe('Padrão - Áudio CD (VIA HD Audio)');
  });

  it('microfone mudo devolve zero, e não "sem medição"', async () => {
    const analisador = analisadorDe([[0, 0, 0]]);
    const medicao = await medirCom(analisador, { duracaoMs: 200, intervaloMs: 100, agora: relogio(100), dormir: async () => undefined });

    expect(medicao).toEqual({ feita: true, nivel: 0, pico: 0 });
  });

  it('solta o microfone no fim', async () => {
    const parar = vi.fn();
    await medirCom(analisadorDe([[0.1]], parar), { duracaoMs: 100, intervaloMs: 100, agora: relogio(100), dormir: async () => undefined });
    expect(parar).toHaveBeenCalledTimes(1);
  });

  it('solta o microfone mesmo quando a leitura estoura', async () => {
    const parar = vi.fn();
    const analisador: AnalisadorDeAudio = {
      ler: () => {
        throw new Error('sem áudio');
      },
      parar,
    };

    const medicao = await medirCom(analisador, { duracaoMs: 200, intervaloMs: 100, agora: relogio(100), dormir: async () => undefined });

    expect(medicao.feita).toBe(false);
    expect(medicao.erro).toBe('Error');
    expect(parar).toHaveBeenCalledTimes(1);
  });

  it('um `parar` que estoura não esconde a medição', async () => {
    const analisador: AnalisadorDeAudio = {
      ler: () => [0.3],
      parar: () => {
        throw new Error('já parado');
      },
    };

    const medicao = await medirCom(analisador, { duracaoMs: 200, intervaloMs: 100, agora: relogio(100), dormir: async () => undefined });
    expect(medicao.feita).toBe(true);
    expect(medicao.pico).toBeCloseTo(0.3, 6);
  });

  it('para quando mandam parar, e solta o microfone', async () => {
    const parar = vi.fn();
    const analisador = analisadorDe([[0.9]], parar);
    let chamadas = 0;

    const medicao = await medirCom(analisador, {
      duracaoMs: 1000,
      intervaloMs: 100,
      agora: relogio(100),
      dormir: async () => undefined,
      interromper: () => {
        chamadas += 1;
        return chamadas > 2;
      },
    });

    expect(medicao).toEqual({ feita: false, nivel: 0, pico: 0, erro: 'Interrompido' });
    expect(analisador.chamadas).toBe(2);
    expect(parar).toHaveBeenCalledTimes(1);
  });

  it('duração zero não lê nenhum quadro', async () => {
    const analisador = analisadorDe([[0.9]]);
    const medicao = await medirCom(analisador, { duracaoMs: 0, agora: relogio(100), dormir: async () => undefined });

    expect(analisador.chamadas).toBe(0);
    expect(medicao).toEqual({ feita: true, nivel: 0, pico: 0 });
  });
});

describe('microfone escolhido (0.105.105)', () => {
  it('pede o deviceId exato ao abrir o microfone', async () => {
    let restricoes: MediaStreamConstraints | undefined;
    const stream = {
      getTracks: () => [{ stop: () => undefined }],
      getAudioTracks: () => [{ label: 'Microfone (VIA HD Audio)' }],
    };
    const getUserMedia = vi.fn(async (c: MediaStreamConstraints) => {
      restricoes = c;
      return stream;
    });
    class ContextoFalso {
      state = 'running';
      async resume() { return undefined; }
      createMediaStreamSource() { return { connect: () => undefined, disconnect: () => undefined }; }
      createAnalyser() {
        return {
          fftSize: 2048,
          getFloatTimeDomainData: (arr: Float32Array) => { arr.fill(0.25); },
        };
      }
      async close() { return undefined; }
    }

    vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } });
    vi.stubGlobal('AudioContext', ContextoFalso);
    try {
      const medicao = await medirMicrofone({ duracaoMs: 5, intervaloMs: 1, deviceId: 'mic-via' });

      expect((restricoes?.audio as MediaTrackConstraints)?.deviceId).toEqual({ exact: 'mic-via' });
      expect(medicao.feita).toBe(true);
      expect(medicao.dispositivo).toBe('Microfone (VIA HD Audio)');
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('lista só entradas de áudio, com rótulo de reserva', async () => {
    const enumerateDevices = vi.fn(async () => [
      { kind: 'audioinput', deviceId: 'a', label: 'Microfone (VIA HD Audio)' },
      { kind: 'videoinput', deviceId: 'c', label: 'Câmera' },
      { kind: 'audioinput', deviceId: '', label: 'Sem id' },
      { kind: 'audioinput', deviceId: 'b', label: '' },
    ]);

    vi.stubGlobal('navigator', { mediaDevices: { enumerateDevices } });
    try {
      await expect(listarMicrofonesDoNavegador()).resolves.toEqual([
        { deviceId: 'a', rotulo: 'Microfone (VIA HD Audio)' },
        { deviceId: 'b', rotulo: 'Microfone' },
      ]);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('a escolha do seletor fica salva e limpar volta ao padrão', () => {
    const memoria = new Map<string, string>();
    vi.stubGlobal('localStorage', {
      getItem: (k: string) => memoria.get(k) ?? null,
      setItem: (k: string, v: string) => { memoria.set(k, v); },
      removeItem: (k: string) => { memoria.delete(k); },
    });
    try {
      expect(microfonePreferido()).toBe('');
      salvarMicrofonePreferido('mic-via');
      expect(microfonePreferido()).toBe('mic-via');
      salvarMicrofonePreferido('');
      expect(microfonePreferido()).toBe('');
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe('adaptador do navegador', () => {
  it('solta o microfone e fecha o contexto quando criar a fonte de áudio falha', async () => {
    const pararFaixa = vi.fn();
    const getUserMedia = vi.fn(async () => ({ getTracks: () => [{ stop: pararFaixa }] }));
    const retomar = vi.fn(async () => undefined);
    const fechar = vi.fn(async () => undefined);
    const criarFonte = vi.fn(() => {
      throw new Error('fonte indisponível');
    });
    class ContextoFalso {
      state = 'running';
      resume() { return retomar(); }
      createMediaStreamSource() { return criarFonte(); }
      close() { return fechar(); }
    }

    vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } });
    vi.stubGlobal('AudioContext', ContextoFalso);
    try {
      const medicao = await medirMicrofone();

      expect(medicao.feita).toBe(false);
      expect(medicao.erro).toBe('Error');
      expect(getUserMedia).toHaveBeenCalledOnce();
      expect(criarFonte).toHaveBeenCalledOnce();
      expect(pararFaixa).toHaveBeenCalledOnce();
      expect(fechar).toHaveBeenCalledOnce();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('não devolve silêncio quando o AudioContext continua suspenso', async () => {
    const pararFaixa = vi.fn();
    const fechar = vi.fn(async () => undefined);
    const retomar = vi.fn(async () => { throw new Error('sem gesto de áudio'); });
    const getUserMedia = vi.fn(async () => ({ getTracks: () => [{ stop: pararFaixa }] }));
    const criarFonte = vi.fn();
    class ContextoFalso {
      state = 'suspended';
      resume() { return retomar(); }
      createMediaStreamSource() { return criarFonte(); }
      close() { return fechar(); }
    }

    vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } });
    vi.stubGlobal('AudioContext', ContextoFalso);
    try {
      const medicao = await medirMicrofone();

      expect(medicao).toEqual({ feita: false, nivel: 0, pico: 0, erro: 'AudioContextSuspenso' });
      expect(criarFonte).not.toHaveBeenCalled();
      expect(pararFaixa).toHaveBeenCalledOnce();
      expect(fechar).toHaveBeenCalledOnce();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('um callback aoAbrir que falha também libera o microfone', async () => {
    const pararFaixa = vi.fn();
    const desconectar = vi.fn();
    const fechar = vi.fn(async () => undefined);
    const getUserMedia = vi.fn(async () => ({ getTracks: () => [{ stop: pararFaixa }] }));
    class ContextoFalso {
      state = 'running';
      async resume() {}
      createMediaStreamSource() { return { connect: vi.fn(), disconnect: desconectar }; }
      createAnalyser() {
        return { fftSize: 16, getFloatTimeDomainData: (buffer: Float32Array) => buffer.fill(0) };
      }
      close() { return fechar(); }
    }

    vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } });
    vi.stubGlobal('AudioContext', ContextoFalso);
    try {
      const medicao = await medirMicrofone({
        aoAbrir: () => { throw new Error('callback falhou'); },
      });

      expect(medicao.feita).toBe(false);
      expect(medicao.erro).toBe('Error');
      expect(pararFaixa).toHaveBeenCalledOnce();
      expect(desconectar).toHaveBeenCalledOnce();
      expect(fechar).toHaveBeenCalledOnce();
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe('nomeDoErro', () => {
  it('usa o nome do erro', () => {
    const erro = new Error('x');
    erro.name = 'NotReadableError';
    expect(nomeDoErro(erro)).toBe('NotReadableError');
  });

  it('erro sem nome vira Error', () => {
    const erro = new Error('x');
    erro.name = '';
    expect(nomeDoErro(erro)).toBe('Error');
  });

  it('valor que não é erro vira texto', () => {
    expect(nomeDoErro('falhou')).toBe('falhou');
  });
});


describe('caminho automático gravar+transcrever (0.105.106)', () => {
  function localStorageFalso() {
    const mapa = new Map<string, string>();
    return {
      getItem: (k: string) => mapa.get(k) ?? null,
      setItem: (k: string, v: string) => mapa.set(k, v),
      removeItem: (k: string) => mapa.delete(k),
    };
  }

  it('chave gravarComMicrofone salva, lê e limpa', () => {
    const storage = localStorageFalso();
    vi.stubGlobal('localStorage', storage);
    expect(gravarComMicrofoneEscolhido()).toBe(false);
    definirGravarComMicrofone(true);
    expect(gravarComMicrofoneEscolhido()).toBe(true);
    definirGravarComMicrofone(false);
    expect(gravarComMicrofoneEscolhido()).toBe(false);
    vi.unstubAllGlobals();
  });

  it('escolhe o microfone de verdade pelo nome e pula loopback', () => {
    expect(
      escolherMicrofoneAutomatico([
        { deviceId: 'a', rotulo: 'Microfone (VIA HD Audio)' },
        { deviceId: 'b', rotulo: 'Mixagem estéreo' },
      ]),
    ).toBe('a');
    expect(
      escolherMicrofoneAutomatico([{ deviceId: 'x', rotulo: 'Microfone (loopback)' }]),
    ).toBe('');
    expect(escolherMicrofoneAutomatico([])).toBe('');
  });

  it('garante preferência: salva a automática uma vez só e respeita a salva', () => {
    const storage = localStorageFalso();
    vi.stubGlobal('localStorage', storage);
    const lista = [{ deviceId: 'auto1', rotulo: 'Headset Mic Realtek' }];
    expect(garantirMicrofonePreferido(lista)).toBe('auto1');
    expect(microfonePreferido()).toBe('auto1');
    expect(garantirMicrofonePreferido([{ deviceId: 'outro', rotulo: 'Microphone USB' }])).toBe('auto1');
    vi.unstubAllGlobals();
  });

  it('só liga a gravação com medição audível + dispositivo + fora do celular', () => {
    const medicao = { feita: true, pico: 0.2 } as never;
    expect(deveAtivarGravacao(medicao, 'dev1', false)).toBe(true);
    expect( deveAtivarGravacao(medicao, '', false)).toBe(false);
    expect(deveAtivarGravacao(medicao, 'dev1', true)).toBe(false);
    expect(deveAtivarGravacao({ feita: true, pico: 0.01 } as never, 'dev1', false)).toBe(false);
    expect(deveAtivarGravacao(null, 'dev1', false)).toBe(false);
  });
});
