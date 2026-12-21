import { loadWhisper } from 'tempest-react-sdk/speech';

const MODEL_BASE_URL = 'https://cdn.jsdelivr.net/npm/tempest-whisper-base@1.0.0/model';
const MODEL_CACHE = 'jarvis-whisper-base-int8-v1';
const MODEL_FILES = [
  { path: 'config.json', bytes: 2_243, sha256: 'f4d0608f7d918166da7edb3e188de5ef1bfe70d9802e785d271fd88111e9cf4b' },
  { path: 'generation_config.json', bytes: 3_832, sha256: '61070cf8de25b1e9256e8e102ded49d8d24a8369ed36ef84fdf21549e68125a0' },
  { path: 'tokenizer.json', bytes: 2_480_466, sha256: '27fc476bfe7f17299480be2273fc0608e4d5a99aba2ab5dec5374b4482d1a566' },
  { path: 'onnx/encoder_model_int8.onnx', bytes: 23_201_297, sha256: 'ca6177401f86a2c6b4dc5f7fc02fbca680678906bd0c22f6d89f0b80f124253f' },
  { path: 'onnx/decoder_model_merged_int8.onnx', bytes: 53_693_315, sha256: 'fa3ef9902734ce5ae6f9ef2bdb2ba9a6c4b5785b09f4f420ce036573dc9d090b' },
] as const;
const MODEL_BYTES = MODEL_FILES.reduce((total, file) => total + file.bytes, 0);

type Progresso = (mensagem: string) => void;

let modelPromise: ReturnType<typeof loadWhisper> | null = null;
let preparoPromise: Promise<void> | null = null;

function paraHex(bytes: ArrayBuffer): string {
  return Array.from(new Uint8Array(bytes), (byte) => byte.toString(16).padStart(2, '0')).join('');
}

async function validarECachearModelo(progress: Progresso): Promise<void> {
  if (!globalThis.caches || !globalThis.crypto?.subtle) {
    throw new Error('O armazenamento seguro do modelo local não está disponível neste WebView.');
  }
  const cache = await caches.open(MODEL_CACHE);
  let carregados = 0;
  for (const file of MODEL_FILES) {
    const url = `${MODEL_BASE_URL}/${file.path}`;
    const existente = await cache.match(url);
    if (existente) {
      const bytes = await existente.arrayBuffer();
      const correto = bytes.byteLength === file.bytes
        && paraHex(await crypto.subtle.digest('SHA-256', bytes)) === file.sha256;
      if (correto) {
        carregados += file.bytes;
        progress(`Modelo local validado: ${Math.floor((carregados / MODEL_BYTES) * 100)}%.`);
        continue;
      }
      await cache.delete(url);
    }

    const response = await fetch(url, { mode: 'cors', cache: 'no-store' });
    if (!response.ok) throw new Error(`Não consegui baixar o modelo local Whisper (${response.status}).`);
    const buffer = await response.arrayBuffer();
    if (buffer.byteLength !== file.bytes) throw new Error(`O arquivo ${file.path} veio incompleto; descartei o modelo.`);
    if (paraHex(await crypto.subtle.digest('SHA-256', buffer)) !== file.sha256) {
      throw new Error(`A verificação de integridade falhou para ${file.path}; descartei o arquivo.`);
    }
    await cache.put(url, new Response(buffer.slice(0), {
      headers: { 'content-type': 'application/octet-stream', 'content-length': String(file.bytes) },
    }));
    carregados += file.bytes;
    progress(`Baixando e validando o modelo Whisper local: ${Math.floor((carregados / MODEL_BYTES) * 100)}%. O áudio continua só no aparelho.`);
  }
}

async function carregarModelo(progress: Progresso) {
  if (!preparoPromise) {
    preparoPromise = validarECachearModelo(progress).catch((error: unknown) => {
      preparoPromise = null;
      throw error;
    });
  }
  await preparoPromise;
  if (!modelPromise) {
    modelPromise = loadWhisper({
      baseUrl: MODEL_BASE_URL,
      dtype: 'int8',
      providers: ['wasm'],
      cacheName: MODEL_CACHE,
      worker: new Worker(new URL('./whisperWorker.ts', import.meta.url), { type: 'module' }),
    }).catch((error: unknown) => {
      modelPromise = null;
      throw error;
    });
  }
  return modelPromise;
}

/** Transcribes mono 16 kHz PCM on-device. Only model weights are downloaded and cached; user audio is never sent. */
export async function transcreverPcmWhisper(pcm16: Uint8Array, progress: Progresso): Promise<string> {
  if (pcm16.byteLength < 2 || pcm16.byteLength % 2 !== 0) throw new Error('O trecho PCM recebido está vazio ou incompleto.');
  progress('Preparando o Whisper local. Na primeira execução, o JARVIS baixa e verifica o modelo (~76 MiB) e carrega o runtime; o áudio não sai do aparelho.');
  const model = await carregarModelo(progress);
  const samples = new Float32Array(pcm16.byteLength / 2);
  const view = new DataView(pcm16.buffer, pcm16.byteOffset, pcm16.byteLength);
  for (let index = 0; index < samples.length; index += 1) samples[index] = view.getInt16(index * 2, true) / 32768;
  progress(`Transcrevendo ${Math.round(samples.length / 16000)} segundos com Whisper offline…`);
  try {
    const result = await model.transcribe(samples, { language: 'pt', task: 'transcribe' });
    return result.text.trim();
  } finally {
    samples.fill(0);
  }
}

export async function liberarWhisperLocal(): Promise<void> {
  const model = await modelPromise?.catch(() => null);
  modelPromise = null;
  if (model) await model.release();
}
