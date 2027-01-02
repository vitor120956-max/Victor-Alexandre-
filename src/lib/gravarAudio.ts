/**
 * 0.105.106 — gravar do microfone ESCOLHIDO, sem depender do padrão.
 *
 * O botão de voz do navegador (`SpeechRecognition`) não aceita escolher o
 * dispositivo: ele usa o padrão do navegador, que no PC do dono é um caminho
 * mudo — enquanto o mesmo microfone entrega voz no diagnóstico do servidor
 * (RMS subindo ao falar). Página web nenhuma consegue mexer em
 * `chrome://settings` para corrigir isso.
 *
 * O contorno é não usar o reconhecedor do navegador quando o microfone
 * escolhido já foi provado bom na medição: grava com `getUserMedia`
 * apontado para ESTE `deviceId` (`MediaRecorder`) e transcreve aqui mesmo
 * com o Whisper local (`transcricaoWhisper`), que pede PCM16 a 16 kHz.
 */
import { analisarAmostras } from './medirMicrofone';

export interface AudioBufferMinimo {
  numberOfChannels: number;
  sampleRate: number;
  getChannelData(channel: number): Float32Array;
}

/**
 * Áudio decodificado → PCM16 mono a 16 kHz (o formato do Whisper local):
 * mistura os canais, reamostra por interpolação linear e limita em [-1, 1].
 */
export function pcm16DeAudio(buffer: AudioBufferMinimo): Uint8Array {
  const canais = Math.max(1, buffer.numberOfChannels | 0);
  const taxa = buffer.sampleRate > 0 ? buffer.sampleRate : 16000;
  const origem: Float32Array[] = [];
  let quadros = 0;
  for (let c = 0; c < canais; c += 1) {
    const dados = buffer.getChannelData(c);
    origem.push(dados);
    if (c === 0) quadros = dados.length;
  }
  const misturado = new Float32Array(quadros);
  for (let i = 0; i < quadros; i += 1) {
    let soma = 0;
    for (const dados of origem) soma += dados[i] ?? 0;
    misturado[i] = soma / canais;
  }
  const alvo = 16000;
  const totalAmostras = Math.floor((quadros * alvo) / taxa);
  const saida = new Uint8Array(totalAmostras * 2);
  const vista = new DataView(saida.buffer);
  for (let i = 0; i < totalAmostras; i += 1) {
    const pos = (i * taxa) / alvo;
    const base = Math.floor(pos);
    const frac = pos - base;
    const a = misturado[Math.min(base, Math.max(quadros - 1, 0))] ?? 0;
    const b = misturado[Math.min(base + 1, Math.max(quadros - 1, 0))] ?? 0;
    const valor = Math.max(-1, Math.min(1, a + (b - a) * frac));
    vista.setInt16(i * 2, Math.round(valor * 32767), true);
  }
  return saida;
}

export interface GravadorAtivo {
  /** Para e entrega o PCM16 16kHz pronto para `transcreverPcmWhisper`. */
  parar: () => Promise<Uint8Array>;
  /** Descarta sem entregar (cancelou, perdeu o microfone, desmontou). */
  pararSemEntregar: () => void;
}

export interface OpcoesDeGravacao {
  deviceId?: string;
  /** Pico ao vivo (0 a 1) para a barra já existente da escuta. */
  aoNivel?: (pico: number) => void;
}

/**
 * Começa a gravar do microfone escolhido (ou do padrão, sem `deviceId`).
 * O nível ao vivo é melhor esforço: sem `AudioContext`, grava mesmo assim.
 */
export async function comecarAGravar(opcoes: OpcoesDeGravacao = {}): Promise<GravadorAtivo> {
  const navegador = typeof navigator === 'undefined' ? undefined : navigator;
  const midia = navegador?.mediaDevices;
  if (!midia?.getUserMedia || typeof MediaRecorder === 'undefined') {
    const erro = new Error('Este navegador não grava áudio nesta página.');
    erro.name = 'SemMidia';
    throw erro;
  }
  const stream = await midia.getUserMedia({
    audio: {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
      ...(opcoes.deviceId ? { deviceId: { exact: opcoes.deviceId } } : {}),
    },
  });

  let contexto: AudioContext | null = null;
  let temporizador: number | null = null;
  try {
    contexto = new AudioContext();
    void contexto.resume().catch(() => undefined);
    const fonte = contexto.createMediaStreamSource(stream);
    const analisador = contexto.createAnalyser();
    analisador.fftSize = 2048;
    fonte.connect(analisador);
    const buffer = new Float32Array(analisador.fftSize);
    temporizador = window.setInterval(() => {
      try {
        analisador.getFloatTimeDomainData(buffer);
        opcoes.aoNivel?.(analisarAmostras(buffer).pico);
      } catch {
        // A barra é acessória; a gravação continua.
      }
    }, 80);
  } catch {
    contexto = null;
  }

  const partes: Blob[] = [];
  const recorder = new MediaRecorder(stream);
  recorder.ondataavailable = (evento) => {
    if (evento.data && evento.data.size > 0) partes.push(evento.data);
  };
  recorder.start();

  let encerrando = false;
  const limpar = () => {
    if (temporizador !== null) {
      window.clearInterval(temporizador);
      temporizador = null;
    }
    if (contexto) {
      const ctx = contexto;
      contexto = null;
      void ctx.close().catch(() => undefined);
    }
    for (const faixa of stream.getTracks()) {
      try {
        faixa.stop();
      } catch {
        // Já parada.
      }
    }
  };

  return {
    parar: () =>
      new Promise<Uint8Array>((resolve, reject) => {
        if (encerrando) {
          reject(new Error('A gravação já está encerrando.'));
          return;
        }
        encerrando = true;
        recorder.onstop = () => {
          void (async () => {
            limpar();
            try {
              const blob = new Blob(partes, { type: recorder.mimeType || 'audio/webm' });
              const ctx = new AudioContext();
              try {
                const audio = await ctx.decodeAudioData(await blob.arrayBuffer());
                resolve(pcm16DeAudio(audio));
              } finally {
                void ctx.close().catch(() => undefined);
              }
            } catch (erro) {
              reject(erro instanceof Error ? erro : new Error(String(erro)));
            }
          })();
        };
        try {
          recorder.stop();
        } catch (erro) {
          limpar();
          reject(erro instanceof Error ? erro : new Error('A gravação não parou.'));
        }
      }),
    pararSemEntregar: () => {
      if (encerrando) return;
      encerrando = true;
      try {
        recorder.stop();
      } catch {
        // Já parado.
      }
      limpar();
    },
  };
}
