import { describe, expect, it, vi } from 'vitest';
import { comecarAGravar, pcm16DeAudio } from './gravarAudio';

function bufferFalso(canais: number[][], taxa = 48000) {
  return {
    numberOfChannels: canais.length,
    sampleRate: taxa,
    getChannelData: (c: number) => new Float32Array(canais[c]),
  };
}

describe('pcm16DeAudio (0.105.106)', () => {
  it('remuda multi-canal, reamostra para 16k e limita em [-1, 1]', () => {
    const pcm = pcm16DeAudio(bufferFalso([[0.5, -0.5, 2, -2], [0.5, 0.5, 2, 0]]));
    // 4 quadros a 48k -> 1 amostra a 16k (o primeiro quadro, média 0.5)
    expect(pcm.length).toBe(2);
    const vista = new DataView(pcm.buffer);
    expect(vista.getInt16(0, true)).toBe(16384);
  });

  it('mantém a taxa quando já é 16k', () => {
    const pcm = pcm16DeAudio(bufferFalso([[1, -1, 0.25]], 16000));
    expect(pcm.length).toBe(6);
    const vista = new DataView(pcm.buffer);
    expect(vista.getInt16(0, true)).toBe(32767);
    expect(vista.getInt16(2, true)).toBe(-32767);
    expect(vista.getInt16(4, true)).toBe(8192);
  });

  it('buffer vazio vira PCM vazio (sem estourar)', () => {
    const pcm = pcm16DeAudio(bufferFalso([[]]));
    expect(pcm.length).toBe(0);
  });
});

describe('comecarAGravar fail-safe (0.105.106)', () => {
  it('lança nome SemMidia quando o navegador não tem getUserMedia', async () => {
    vi.stubGlobal('navigator', { mediaDevices: {} });
    await expect(comecarAGravar()).rejects.toMatchObject({ name: 'SemMidia' });
    vi.unstubAllGlobals();
  });
});
