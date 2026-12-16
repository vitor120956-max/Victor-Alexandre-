const MAGIC = 'JARVIS-DRIVE-SYNC';
const VERSION = 1;
const MAX_PLAIN_BYTES = 5 * 1024 * 1024;
const PBKDF2_ITERATIONS = 310_000;

interface Envelope {
  format: typeof MAGIC;
  version: typeof VERSION;
  kdf: 'PBKDF2-SHA-256';
  iterations: number;
  cipher: 'AES-256-GCM';
  salt: string;
  nonce: string;
  ciphertext: string;
}

function toBase64(bytes: Uint8Array): string {
  let binary = '';
  const block = 0x8000;
  for (let index = 0; index < bytes.length; index += block) {
    binary += String.fromCharCode(...bytes.subarray(index, index + block));
  }
  return btoa(binary);
}

function fromBase64(value: string): Uint8Array {
  if (!/^[A-Za-z0-9+/]+={0,2}$/.test(value) || value.length > 8 * 1024 * 1024 * 2) {
    throw new Error('O arquivo sincronizado está inválido.');
  }
  const binary = atob(value);
  return Uint8Array.from(binary, (character) => character.charCodeAt(0));
}

async function deriveKey(passphrase: string, salt: Uint8Array): Promise<CryptoKey> {
  if (passphrase.length < 12 || passphrase.length > 1024) {
    throw new Error('Use a frase-senha de sincronização com pelo menos 12 caracteres.');
  }
  if (!globalThis.crypto?.subtle) {
    throw new Error('A criptografia segura do navegador não está disponível nesta origem.');
  }
  const material = await crypto.subtle.importKey('raw', new TextEncoder().encode(passphrase), 'PBKDF2', false, ['deriveKey']);
  return crypto.subtle.deriveKey(
    { name: 'PBKDF2', hash: 'SHA-256', salt, iterations: PBKDF2_ITERATIONS },
    material,
    { name: 'AES-GCM', length: 256 },
    false,
    ['encrypt', 'decrypt'],
  );
}

export async function criptografarSyncDrive(value: unknown, passphrase: string): Promise<Uint8Array> {
  const plain = new TextEncoder().encode(JSON.stringify(value));
  if (!plain.length || plain.length > MAX_PLAIN_BYTES) throw new Error('Os dados selecionados excedem o limite seguro de 5 MiB.');
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const nonce = crypto.getRandomValues(new Uint8Array(12));
  const key = await deriveKey(passphrase, salt);
  const ciphertext = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: nonce, additionalData: new TextEncoder().encode(`${MAGIC}:${VERSION}`) }, key, plain));
  const envelope: Envelope = {
    format: MAGIC,
    version: VERSION,
    kdf: 'PBKDF2-SHA-256',
    iterations: PBKDF2_ITERATIONS,
    cipher: 'AES-256-GCM',
    salt: toBase64(salt),
    nonce: toBase64(nonce),
    ciphertext: toBase64(ciphertext),
  };
  const result = new TextEncoder().encode(JSON.stringify(envelope));
  if (result.length > 8 * 1024 * 1024) throw new Error('O arquivo cifrado excede o limite de 8 MiB.');
  return result;
}

export async function descriptografarSyncDrive<T>(bytes: Uint8Array, passphrase: string): Promise<T> {
  if (!bytes.length || bytes.length > 8 * 1024 * 1024) throw new Error('O arquivo sincronizado está vazio ou excede 8 MiB.');
  let envelope: Envelope;
  try {
    envelope = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes)) as Envelope;
  } catch {
    throw new Error('O arquivo sincronizado não é válido.');
  }
  if (envelope.format !== MAGIC || envelope.version !== VERSION || envelope.kdf !== 'PBKDF2-SHA-256'
      || envelope.iterations !== PBKDF2_ITERATIONS || envelope.cipher !== 'AES-256-GCM') {
    throw new Error('Formato de sincronização JARVIS incompatível.');
  }
  try {
    const salt = fromBase64(envelope.salt);
    const nonce = fromBase64(envelope.nonce);
    const ciphertext = fromBase64(envelope.ciphertext);
    if (salt.length !== 16 || nonce.length !== 12 || ciphertext.length < 16 || ciphertext.length > MAX_PLAIN_BYTES + 16) {
      throw new Error('O arquivo sincronizado está inválido.');
    }
    const key = await deriveKey(passphrase, salt);
    const plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: nonce, additionalData: new TextEncoder().encode(`${MAGIC}:${VERSION}`) }, key, ciphertext);
    return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(plain)) as T;
  } catch {
    throw new Error('Senha incorreta ou arquivo sincronizado inválido.');
  }
}
