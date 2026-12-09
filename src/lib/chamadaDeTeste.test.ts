/**
 * 0.105.0 — o teste do "modo chamada": `escolherDispositivo` e `testarChamada`.
 *
 * O que estes testes seguram:
 *
 * 1. o microfone pedido (ouvido ou viva-voz) é o que tem o rótulo certo, e um
 *    rótulo ambíguo ("Speaker phone") não vira auscultador;
 * 2. o caminho inteiro, com um navegador de mentira: a chamada liga, os três
 *    bips são enviados, o microfone é medido **dentro** da chamada e tudo é
 *    solto no fim — faixas, pares, áudio e contexto;
 * 3. nada estoura: permissão negada, navegador sem WebRTC, chamada que não
 *    conecta, que cai, cuja oferta falha, sem a faixa do bip ou sem a faixa do
 *    microfone viram `motivo` — e o aparelho nunca fica em modo chamada por
 *    causa de um teste que falhou.
 */
import { describe, expect, it, vi } from 'vitest';
import {
  BIPS_DO_TESTE,
  DURACAO_DO_BIP_MS,
  ESPACO_ENTRE_BIPS_MS,
  FOLGA_ANTES_DO_BIP_MS,
  LIMITE_DE_CONEXAO_MS,
  VOLUME_DO_BIP,
  escolherDispositivo,
  testarChamada,
  type AudioLike,
  type ContextoLike,
  type DispositivoLike,
  type FaixaLike,
  type FaseDaChamada,
  type FluxoLike,
  type MidiaLike,
  type ParLike,
} from './chamadaDeTeste';

const MICROFONES: DispositivoLike[] = [
  { kind: 'audioinput', deviceId: 'id-padrao', label: 'Default' },
  { kind: 'audioinput', deviceId: 'id-viva-voz', label: 'Speakerphone' },
  { kind: 'audioinput', deviceId: 'id-ouvido', label: 'Earpiece' },
  { kind: 'audiooutput', deviceId: 'id-caixa', label: 'Earpiece' },
];

function relogioFalso() {
  let tempo = 0;
  return {
    agora: () => tempo,
    dormir: async (ms: number) => {
      tempo += ms;
    },
  };
}

interface FaixaFalsa extends FaixaLike {
  parada: boolean;
}

function faixaFalsa(): FaixaFalsa {
  return {
    parada: false,
    stop() {
      this.parada = true;
    },
  };
}

interface ParFalso extends ParLike {
  fechado: boolean;
  candidatos: number;
  rejeitados: number;
  faixas: number;
  temDescricaoRemota: boolean;
}

/** Os dois lados da chamada: A envia, B recebe. */
function salaDePares(opcoes: {
  estadoFinal?: string;
  entregaFaixas?: boolean;
  soBip?: boolean;
  ofertaFalha?: boolean;
} = {}) {
  const sala = {
    faixas: [] as Array<{ faixa: FaixaLike; fluxo: FluxoLike }>,
    pares: [] as ParFalso[],
  };
  const criarPar = (): ParLike => {
    const par: ParFalso = {
      connectionState: 'new',
      onicecandidate: null,
      ontrack: null,
      fechado: false,
      candidatos: 0,
      rejeitados: 0,
      faixas: 0,
      temDescricaoRemota: false,
      addTrack(faixa, fluxo) {
        sala.faixas.push({ faixa, fluxo });
        par.faixas += 1;
      },
      async createOffer() {
        if (opcoes.ofertaFalha) throw new Error('oferta falhou');
        return { type: 'offer', sdp: 'oferta' };
      },
      async createAnswer() {
        return { type: 'answer', sdp: 'resposta' };
      },
      async setLocalDescription() {
        par.onicecandidate?.({ candidate: { candidate: 'candidato' } });
      },
      async setRemoteDescription(descricao: unknown) {
        par.temDescricaoRemota = true;
        if ((descricao as { type?: string }).type === 'offer') {
          if (opcoes.entregaFaixas === false) return;
          const entregues = opcoes.soBip ? sala.faixas.slice(0, 1) : sala.faixas;
          for (const item of entregues) par.ontrack?.({ track: item.faixa, streams: [item.fluxo] });
        } else {
          par.connectionState = opcoes.estadoFinal ?? 'connected';
        }
      },
      async addIceCandidate() {
        // Como no navegador: candidato antes da descrição remota é recusado.
        if (!par.temDescricaoRemota) {
          par.rejeitados += 1;
          throw new Error('InvalidStateError');
        }
        par.candidatos += 1;
      },
      close() {
        par.fechado = true;
        par.connectionState = 'closed';
      },
    };
    sala.pares.push(par);
    return par;
  };
  return { criarPar, sala };
}

function contextoFalso(opcoes: { pico?: number; semFaixaDoBip?: boolean; closeFalha?: boolean } = {}) {
  const faixaDoBip = faixaFalsa();
  const oscilador = {
    type: 'sine',
    frequency: { value: 0 },
    connect: vi.fn(),
    start: vi.fn(),
    stop: vi.fn(),
  };
  const ganho = {
    gain: { value: 1, setValueAtTime: vi.fn(), linearRampToValueAtTime: vi.fn() },
    connect: vi.fn(),
    disconnect: vi.fn(),
  };
  const contexto = {
    currentTime: 0,
    resume: vi.fn(async () => undefined),
    close: vi.fn(async () => {
      if (opcoes.closeFalha) throw new Error('contexto já fechado');
    }),
    createMediaStreamDestination: () => ({
      stream: { id: 'fluxo-do-bip', getTracks: () => (opcoes.semFaixaDoBip ? [] : [faixaDoBip]) },
    }),
    createMediaStreamSource: vi.fn(() => ({ connect: vi.fn(), disconnect: vi.fn() })),
    createOscillator: () => oscilador,
    createGain: () => ganho,
    createAnalyser: () => ({
      fftSize: 0,
      getFloatTimeDomainData: (buffer: Float32Array) => {
        buffer.fill(opcoes.pico ?? 0.5);
      },
    }),
    faixaDoBip,
    oscilador,
    ganho,
  };
  return contexto;
}

function midiaFalsa(opcoes: {
  dispositivos?: DispositivoLike[];
  erro?: Error;
  semEnumerar?: boolean;
} = {}) {
  const faixa = faixaFalsa();
  const fluxo: FluxoLike = { id: 'fluxo-do-microfone', getTracks: () => [faixa] };
  const restricoes: unknown[] = [];
  const midia: MidiaLike & { restricoes: unknown[]; faixa: FaixaFalsa } = {
    getUserMedia: async (restricao: unknown) => {
      restricoes.push(restricao);
      if (opcoes.erro) throw opcoes.erro;
      return fluxo;
    },
    enumerateDevices: opcoes.semEnumerar
      ? undefined
      : async () => opcoes.dispositivos ?? MICROFONES,
    restricoes,
    faixa,
  };
  return midia;
}

function audioFalso(opcoes: { playFalha?: boolean } = {}) {
  // `atribuido` guarda o que foi ligado ao elemento: no fim o teste solta o
  // som (`srcObject = null`) e o que importa é o que foi tocado.
  let atual: unknown = null;
  const atribuido: unknown[] = [];
  const audio = {
    atribuido,
    muted: false,
    get srcObject(): unknown {
      return atual;
    },
    set srcObject(valor: unknown) {
      atual = valor;
      if (valor) atribuido.push(valor);
    },
    play: vi.fn(async () => {
      if (opcoes.playFalha) throw new Error('sem gesto do dono');
    }),
    pause: vi.fn(),
  };
  return audio;
}

const criarFluxo = (faixas: FaixaLike[]): FluxoLike => ({ id: 'fluxo-remoto', getTracks: () => faixas });

function montar(opcoes: Parameters<typeof salaDePares>[0] & {
  midia?: ReturnType<typeof midiaFalsa>;
  contexto?: ReturnType<typeof contextoFalso>;
  audio?: ReturnType<typeof audioFalso>;
} = {}) {
  const { criarPar, sala } = salaDePares(opcoes);
  const contexto = opcoes.contexto ?? contextoFalso();
  const audios: ReturnType<typeof audioFalso>[] = [];
  const midia = opcoes.midia ?? midiaFalsa();
  const relogio = relogioFalso();
  const fases: FaseDaChamada[] = [];
  return {
    sala,
    contexto,
    audios,
    midia,
    fases,
    dependencias: {
      midia,
      criarPar,
      criarContexto: () => contexto as unknown as ContextoLike,
      criarAudio: () => {
        const novo = opcoes.audio ?? audioFalso();
        audios.push(novo);
        return novo as unknown as AudioLike;
      },
      criarFluxo,
      agora: relogio.agora,
      dormir: relogio.dormir,
      aoFase: (fase: FaseDaChamada) => fases.push(fase),
    },
  };
}

describe('escolherDispositivo', () => {
  it('o ouvido é o microfone com o rótulo do auscultador', () => {
    expect(escolherDispositivo(MICROFONES, 'ouvido')?.deviceId).toBe('id-ouvido');
    expect(escolherDispositivo([{ kind: 'audioinput', deviceId: 'x', label: 'Auricular' }], 'ouvido')?.deviceId).toBe('x');
  });

  it('o viva-voz é o microfone com o rótulo do viva-voz', () => {
    expect(escolherDispositivo(MICROFONES, 'viva-voz')?.deviceId).toBe('id-viva-voz');
    expect(escolherDispositivo([{ kind: 'audioinput', deviceId: 'y', label: 'Viva-voz' }], 'viva-voz')?.deviceId).toBe('y');
  });

  it('sem o rótulo pedido, quem escolhe é o navegador', () => {
    expect(escolherDispositivo([{ kind: 'audioinput', deviceId: 'id-padrao', label: 'Default' }], 'ouvido')).toBeNull();
    expect(escolherDispositivo([], 'viva-voz')).toBeNull();
  });

  it('"Speaker phone" é viva-voz, não auscultador', () => {
    const dispositivos = [{ kind: 'audioinput', deviceId: 'id', label: 'Speaker phone' }];
    expect(escolherDispositivo(dispositivos, 'ouvido')).toBeNull();
    expect(escolherDispositivo(dispositivos, 'viva-voz')?.deviceId).toBe('id');
  });

  it('saída de áudio e microfone sem rótulo não entram', () => {
    const dispositivos = [
      { kind: 'audiooutput', deviceId: 'saida', label: 'Earpiece' },
      { kind: 'audioinput', deviceId: 'mudo', label: '' },
    ];
    expect(escolherDispositivo(dispositivos, 'ouvido')).toBeNull();
  });

  it('a preferência padrão não escolhe ninguém', () => {
    expect(escolherDispositivo(MICROFONES, 'padrao')).toBeNull();
  });
});

describe('testarChamada', () => {
  it('caminho feliz: bip enviado, microfone medido dentro da chamada, tudo solto', async () => {
    const { sala, contexto, audios, midia, fases, dependencias } = montar();

    const resultado = await testarChamada({ ...dependencias, preferencia: 'ouvido' });

    expect(resultado.ok).toBe(true);
    expect(resultado.motivo).toBe('');
    expect(resultado.bips).toBe(BIPS_DO_TESTE);
    expect(resultado.dispositivoUsado).toBe('Earpiece');
    expect(resultado.dispositivos).toEqual(['Default', 'Speakerphone', 'Earpiece']);
    expect(resultado.microfoneMedido).toBe(true);
    expect(resultado.picoMicrofone).toBeCloseTo(0.5, 5);
    expect(fases).toEqual(['conectando', 'bip', 'microfone']);
    // O microfone aberto é o do auscultador.
    expect(midia.restricoes).toEqual([{ audio: { deviceId: { exact: 'id-ouvido' } } }]);
    // O som da chamada foi tocado pelo elemento de áudio, com a faixa do bip.
    expect(audios).toHaveLength(2);
    expect(audios[0].play).toHaveBeenCalledTimes(1);
    expect(audios[0].muted).toBe(false);
    expect(audios[0].atribuido).toHaveLength(1);
    expect((audios[0].atribuido[0] as FluxoLike).getTracks()).toEqual([contexto.faixaDoBip]);
    // A faixa do microfone é puxada por um elemento mudo, e não vira som.
    expect(audios[1].muted).toBe(true);
    expect(audios[1].play).toHaveBeenCalledTimes(1);
    expect((audios[1].atribuido[0] as FluxoLike).getTracks()).toEqual([midia.faixa]);
    // Os três bips, na frequência e no volume do teste.
    const comeco = FOLGA_ANTES_DO_BIP_MS / 1000;
    const passo = (DURACAO_DO_BIP_MS + ESPACO_ENTRE_BIPS_MS) / 1000;
    expect(contexto.oscilador.frequency.value).toBe(880);
    expect(contexto.oscilador.start).toHaveBeenCalledWith(comeco);
    expect(contexto.oscilador.stop).toHaveBeenCalledWith(comeco + BIPS_DO_TESTE * passo);
    expect(contexto.ganho.gain.setValueAtTime).toHaveBeenCalledTimes(BIPS_DO_TESTE * 2);
    expect(contexto.ganho.gain.linearRampToValueAtTime).toHaveBeenCalledTimes(BIPS_DO_TESTE * 2);
    expect(contexto.ganho.gain.linearRampToValueAtTime).toHaveBeenCalledWith(VOLUME_DO_BIP, comeco + 0.02);
    // A chamada é da página para ela mesma: dois lados, candidatos trocados.
    expect(sala.pares).toHaveLength(2);
    expect(sala.pares[0].faixas).toBe(2);
    expect(sala.pares[0].candidatos).toBe(1);
    expect(sala.pares[1].candidatos).toBe(1);
    // O candidato que nasce antes da descrição remota fica na fila e é
    // entregue depois: se fosse recusado, a chamada não conectaria.
    expect(sala.pares.every((par) => par.rejeitados === 0)).toBe(true);
    // E nada fica aberto: o aparelho sai do modo chamada.
    expect(sala.pares.every((par) => par.fechado)).toBe(true);
    expect(midia.faixa.parada).toBe(true);
    expect(audios.every((elemento) => elemento.pause.mock.calls.length === 1)).toBe(true);
    expect(audios.every((elemento) => elemento.srcObject === null)).toBe(true);
    expect(contexto.close).toHaveBeenCalledTimes(1);
  });

  it('sem o microfone pedido, usa o padrão do navegador', async () => {
    const { midia, dependencias } = montar({ midia: midiaFalsa({ dispositivos: [{ kind: 'audioinput', deviceId: 'p', label: 'Default' }] }) });

    const resultado = await testarChamada({ ...dependencias, preferencia: 'viva-voz' });

    expect(resultado.ok).toBe(true);
    expect(resultado.dispositivoUsado).toBe('padrão do navegador');
    expect(midia.restricoes).toEqual([{ audio: true }]);
  });

  it('sem microfone na página, diz isso e não tenta', async () => {
    const resultado = await testarChamada({ midia: null });

    expect(resultado.ok).toBe(false);
    expect(resultado.motivo).toContain('microfone');
    expect(resultado.bips).toBe(0);
  });

  it('permissão negada vira motivo, e nada fica aberto', async () => {
    const { sala, contexto, dependencias } = montar();
    const erro = new Error('negado');
    erro.name = 'NotAllowedError';

    const resultado = await testarChamada({ ...dependencias, midia: midiaFalsa({ erro }) });

    expect(resultado.ok).toBe(false);
    expect(resultado.motivo).toContain('permissão');
    expect(sala.pares).toHaveLength(0);
    expect(contexto.close).not.toHaveBeenCalled();
  });

  it('sem WebRTC, diz que o navegador não faz chamadas', async () => {
    vi.stubGlobal('RTCPeerConnection', undefined);
    try {
      const resultado = await testarChamada({ midia: midiaFalsa() });

      expect(resultado.ok).toBe(false);
      expect(resultado.motivo).toContain('WebRTC');
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('não conectou no prazo: motivo com o tempo, e tudo solto', async () => {
    const { sala, contexto, audios, midia, dependencias } = montar({ estadoFinal: 'connecting' });

    const resultado = await testarChamada(dependencias);

    expect(resultado.ok).toBe(false);
    expect(resultado.motivo).toBe(`A chamada não conectou em ${LIMITE_DE_CONEXAO_MS / 1000} s.`);
    expect(resultado.bips).toBe(0);
    expect(sala.pares.every((par) => par.fechado)).toBe(true);
    expect(midia.faixa.parada).toBe(true);
    expect(audios).toHaveLength(0);
    expect(contexto.close).toHaveBeenCalledTimes(1);
  });

  it('a chamada que cai antes de conectar vira motivo', async () => {
    const { sala, dependencias } = montar({ estadoFinal: 'failed' });

    const resultado = await testarChamada(dependencias);

    expect(resultado.ok).toBe(false);
    expect(resultado.motivo).toContain('caiu');
    expect(sala.pares.every((par) => par.fechado)).toBe(true);
  });

  it('a oferta que falha vira motivo, e tudo é solto', async () => {
    const { sala, contexto, midia, dependencias } = montar({ ofertaFalha: true });

    const resultado = await testarChamada(dependencias);

    expect(resultado.ok).toBe(false);
    expect(resultado.motivo).toContain('oferta falhou');
    expect(sala.pares.every((par) => par.fechado)).toBe(true);
    expect(midia.faixa.parada).toBe(true);
    expect(contexto.close).toHaveBeenCalledTimes(1);
  });

  it('sem a faixa do bip, o teste não inventa que o som saiu', async () => {
    const { contexto, audios, dependencias } = montar({ contexto: contextoFalso({ semFaixaDoBip: true }) });

    const resultado = await testarChamada(dependencias);

    expect(resultado.ok).toBe(false);
    expect(resultado.motivo).toContain('som');
    expect(resultado.bips).toBe(0);
    expect(audios).toHaveLength(0);
    expect(contexto.close).toHaveBeenCalledTimes(1);
  });

  it('sem a faixa do microfone, o teste diz que não mediu', async () => {
    const { audios, dependencias } = montar({ soBip: true });

    const resultado = await testarChamada(dependencias);

    expect(resultado.ok).toBe(true);
    expect(resultado.bips).toBe(BIPS_DO_TESTE);
    expect(resultado.microfoneMedido).toBe(false);
    expect(resultado.picoMicrofone).toBe(0);
    expect(audios).toHaveLength(1);
  });

  it('a faixa do bip que nunca chega vira motivo', async () => {
    const { audios, dependencias } = montar({ entregaFaixas: false });

    const resultado = await testarChamada(dependencias);

    expect(resultado.ok).toBe(false);
    expect(resultado.motivo).toContain('som');
    expect(audios).toHaveLength(0);
  });

  it('o play que o navegador segura não derruba o teste', async () => {
    const { dependencias } = montar({ audio: audioFalso({ playFalha: true }) });

    const resultado = await testarChamada(dependencias);

    expect(resultado.ok).toBe(true);
    expect(resultado.bips).toBe(BIPS_DO_TESTE);
  });

  it('a lista de microfones que estoura não derruba o teste', async () => {
    const midia = midiaFalsa({ semEnumerar: true });
    const { dependencias } = montar({ midia });

    const resultado = await testarChamada(dependencias);

    expect(resultado.ok).toBe(true);
    expect(resultado.dispositivos).toEqual([]);
    expect(resultado.dispositivoUsado).toBe('padrão do navegador');
  });

  it('o contexto que não fecha não derruba o teste', async () => {
    const { dependencias } = montar({ contexto: contextoFalso({ closeFalha: true }) });

    const resultado = await testarChamada(dependencias);

    expect(resultado.ok).toBe(true);
  });
});
