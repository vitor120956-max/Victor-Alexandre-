/**
 * 0.103.1 — medir o que o microfone entrega.
 *
 * O reconhecedor de voz do navegador não diz por que não devolveu texto: "não
 * ouvi nada" pode ser o dono em silêncio, o microfone mudo, o microfone preso
 * por outro app ou o serviço de voz sem rede. O que separa esses casos é uma
 * medição: abrir o microfone e ver se chega sinal.
 *
 * Duas partes, de propósito:
 *
 * - `medirCom` faz o laço de amostragem e recebe o analisador de fora — é o
 *   que os testes exercitam, sem navegador;
 * - `abrirAnalisadorDoMicrofone` é a cola do navegador (`getUserMedia` +
 *   `AnalyserNode`), e solta o microfone no fim: no Android, um fluxo aberto
 *   deixa o reconhecedor de voz sem áudio.
 */

export interface MedicaoDoMicrofone {
  /** `false` quando o navegador não deixou abrir o microfone. */
  feita: boolean;
  /** RMS médio das amostras (0 a 1). */
  nivel: number;
  /** Maior pico absoluto das amostras (0 a 1). */
  pico: number;
  /** Nome do erro do `getUserMedia` (`NotAllowedError`, `NotReadableError`…). */
  erro?: string;
  /**
   * 0.105.86 — rótulo da faixa que o navegador abriu (ex.: "Padrão - Áudio CD
   * (VIA HD Audio)"). É o que separa "o microfone está mudo" de "abriu um
   * dispositivo virtual de loopback, que nem microfone é".
   */
  dispositivo?: string;
}

export interface AnalisadorDeAudio {
  /** Amostras do último quadro, em -1 a 1. */
  ler: () => ArrayLike<number>;
  /** Solta o microfone. Chamado sempre, mesmo quando a medição falha. */
  parar: () => void;
  /** Rótulo do dispositivo aberto, quando o navegador o expõe. */
  dispositivo?: string;
}

export interface OpcoesDaMedicao {
  duracaoMs?: number;
  intervaloMs?: number;
  /** Chamado a cada quadro, com o RMS e o maior pico até ali. */
  aoNivel?: (nivel: number, pico: number) => void;
  /** Devolve `true` para parar a medição antes do tempo (o microfone foi tomado). */
  interromper?: () => boolean;
  agora?: () => number;
  dormir?: (ms: number) => Promise<void>;
}

export function analisarAmostras(amostras: ArrayLike<number>): { nivel: number; pico: number } {
  const total = amostras.length;
  let soma = 0;
  let pico = 0;
  for (let indice = 0; indice < total; indice += 1) {
    const valor = Math.abs(Number(amostras[indice]) || 0);
    soma += valor * valor;
    if (valor > pico) pico = valor;
  }
  return { nivel: total ? Math.sqrt(soma / total) : 0, pico };
}

export function nomeDoErro(erro: unknown): string {
  if (erro instanceof Error) return erro.name || 'Error';
  return String(erro);
}

const dormirPadrao = (ms: number) => new Promise<void>((resolve) => {
  setTimeout(resolve, ms);
});

export async function medirCom(
  analisador: AnalisadorDeAudio,
  opcoes: OpcoesDaMedicao = {},
): Promise<MedicaoDoMicrofone> {
  const duracao = opcoes.duracaoMs ?? 2500;
  const intervalo = opcoes.intervaloMs ?? 80;
  const agora = opcoes.agora ?? (() => Date.now());
  const dormir = opcoes.dormir ?? dormirPadrao;
  const dispositivo = analisador.dispositivo?.trim() || undefined;
  let somaDosNiveis = 0;
  let quadros = 0;
  let pico = 0;
  try {
    const inicio = agora();
    while (agora() - inicio < duracao) {
      if (opcoes.interromper?.()) return { feita: false, nivel: 0, pico: 0, erro: 'Interrompido' };
      const quadro = analisarAmostras(analisador.ler());
      somaDosNiveis += quadro.nivel;
      quadros += 1;
      if (quadro.pico > pico) pico = quadro.pico;
      opcoes.aoNivel?.(quadro.nivel, pico);
      await dormir(intervalo);
    }
    return {
      feita: true,
      nivel: quadros ? somaDosNiveis / quadros : 0,
      pico,
      ...(dispositivo ? { dispositivo } : {}),
    };
  } catch (erro) {
    return { feita: false, nivel: 0, pico: 0, erro: nomeDoErro(erro) };
  } finally {
    try {
      analisador.parar();
    } catch {
      // Já estava parado; o microfone segue liberado.
    }
  }
}

/**
 * Abre o microfone do navegador e devolve um analisador que lê o sinal.
 *
 * As restrições de áudio vêm desligadas (sem cancelamento de eco, sem
 * supressão de ruído, sem ganho automático): com elas ligadas o Android
 * "corrige" o sinal e um microfone mudo pode virar ruído de fundo — que é
 * exatamente o que não queremos medir.
 */
export async function abrirAnalisadorDoMicrofone(): Promise<AnalisadorDeAudio> {
  const navegador = typeof navigator === 'undefined' ? undefined : navigator;
  const midia = navegador?.mediaDevices;
  if (!midia?.getUserMedia) {
    const erro = new Error('Este navegador não oferece microfone nesta página.');
    erro.name = 'SemMidia';
    throw erro;
  }
  const ConstrutorDeAudioContext = globalThis.AudioContext;
  if (typeof ConstrutorDeAudioContext !== 'function') {
    const erro = new Error('Este navegador não oferece análise de áudio nesta página.');
    erro.name = 'SemAudio';
    throw erro;
  }

  const stream = await midia.getUserMedia({
    audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
  });
  // 0.105.86 — o rótulo diz QUAL dispositivo abriu ("Áudio CD", "Microfone
  // (Realtek…)"): sem ele, uma entrada de loopback muda parece mic mudo.
  // Leitura defensiva: stream sem o rótulo não pode derrubar a medição.
  let dispositivo: string | undefined;
  try {
    const faixasDeAudio = typeof stream.getAudioTracks === 'function'
      ? stream.getAudioTracks()
      : stream.getTracks().filter((faixa) => faixa.kind === 'audio');
    dispositivo = faixasDeAudio[0]?.label?.trim() || undefined;
  } catch {
    dispositivo = undefined;
  }
  let contexto: AudioContext | null = null;
  let fonte: MediaStreamAudioSourceNode | null = null;
  let liberado = false;
  const liberar = () => {
    if (liberado) return;
    liberado = true;
    let faixas: MediaStreamTrack[] = [];
    try {
      faixas = stream.getTracks();
    } catch {
      // O fluxo pode ter sido encerrado pelo navegador.
    }
    for (const faixa of faixas) {
      try {
        faixa.stop();
      } catch {
        // Solta as demais faixas mesmo se uma já estiver parada.
      }
    }
    try {
      fonte?.disconnect();
    } catch {
      // A fonte ainda pode não ter sido conectada.
    }
    if (contexto) {
      try {
        void contexto.close().catch(() => undefined);
      } catch {
        // O contexto pode já ter sido fechado.
      }
    }
  };

  try {
    contexto = new ConstrutorDeAudioContext();
    try {
      await contexto.resume();
    } catch {
      // O estado abaixo separa uma medição real de um analisador ainda suspenso.
    }
    if (contexto.state !== 'running') {
      const erro = new Error('O navegador manteve a análise de áudio suspensa.');
      erro.name = 'AudioContextSuspenso';
      throw erro;
    }
    fonte = contexto.createMediaStreamSource(stream);
    const analisador = contexto.createAnalyser();
    analisador.fftSize = 2048;
    fonte.connect(analisador);
    const buffer = new Float32Array(analisador.fftSize);
    return {
      ler: () => {
        analisador.getFloatTimeDomainData(buffer);
        return buffer;
      },
      parar: liberar,
      ...(dispositivo ? { dispositivo } : {}),
    };
  } catch (erro) {
    // Se AudioContext ou qualquer nó falhar depois de abrir o microfone, não
    // deixe o fluxo preso: o reconhecedor seguinte precisa poder usá-lo.
    liberar();
    throw erro;
  }
}

/**
 * A medição inteira: abre, mede, solta. Nunca estoura — o erro vira `erro`.
 * `aoAbrir` entrega o analisador assim que o microfone abre, para quem chama
 * poder soltá-lo se o microfone for tomado por outro.
 */
export async function medirMicrofone(
  opcoes: OpcoesDaMedicao & { aoAbrir?: (analisador: AnalisadorDeAudio) => void } = {},
): Promise<MedicaoDoMicrofone> {
  let analisador: AnalisadorDeAudio;
  try {
    analisador = await abrirAnalisadorDoMicrofone();
  } catch (erro) {
    return { feita: false, nivel: 0, pico: 0, erro: nomeDoErro(erro) };
  }
  try {
    opcoes.aoAbrir?.(analisador);
  } catch (erro) {
    try {
      analisador.parar();
    } catch {
      // O erro do callback não pode manter o microfone aberto.
    }
    return { feita: false, nivel: 0, pico: 0, erro: nomeDoErro(erro) };
  }
  return medirCom(analisador, opcoes);
}
