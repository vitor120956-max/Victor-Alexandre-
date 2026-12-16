export type AndroidDriveSyncFile = 'jarvis-shared-data.enc' | 'jarvis-shared-vault.enc';

interface AndroidDriveBridge {
  available(): boolean;
  hasFolder(): boolean;
  folderLabel(): string;
  chooseFolder(): void;
  chooseParentAndCreateSyncFolder(): void;
  readFileBase64(name: AndroidDriveSyncFile): string;
  writeFileBase64(name: AndroidDriveSyncFile, encoded: string): string;
}

declare global {
  interface Window {
    jarvisAndroidDrive?: AndroidDriveBridge;
  }
}

interface BridgeResult {
  ok: boolean;
  message: string;
  data?: string;
}

export function androidDriveDisponivel(): boolean {
  try {
    return typeof window !== 'undefined' && window.jarvisAndroidDrive?.available() === true;
  } catch {
    return false;
  }
}

export function androidDriveTemPasta(): boolean {
  try {
    return androidDriveDisponivel() && window.jarvisAndroidDrive!.hasFolder();
  } catch {
    return false;
  }
}

export function androidDriveNomePasta(): string {
  try {
    return androidDriveTemPasta() ? window.jarvisAndroidDrive!.folderLabel() : '';
  } catch {
    return '';
  }
}

export function escolherPastaAndroidDrive(): void {
  if (!androidDriveDisponivel()) throw new Error('O armazenamento Drive nativo não está disponível neste aparelho.');
  window.jarvisAndroidDrive!.chooseFolder();
}

export function criarPastaSincronizacaoAndroidDrive(): void {
  if (!androidDriveDisponivel()) throw new Error('O armazenamento Drive nativo não está disponível neste aparelho.');
  window.jarvisAndroidDrive!.chooseParentAndCreateSyncFolder();
}

function decodeResult(raw: string): BridgeResult {
  try {
    return JSON.parse(raw) as BridgeResult;
  } catch {
    throw new Error('Resposta inválida do armazenamento Android.');
  }
}

function bytesToBase64(bytes: Uint8Array): string {
  let binary = '';
  const step = 0x8000;
  for (let index = 0; index < bytes.length; index += step) {
    binary += String.fromCharCode(...bytes.subarray(index, index + step));
  }
  return btoa(binary);
}

export function lerArquivoAndroidDrive(name: AndroidDriveSyncFile): Uint8Array | null {
  if (!androidDriveTemPasta()) throw new Error('Vincule uma pasta do Google Drive neste aparelho primeiro.');
  const result = decodeResult(window.jarvisAndroidDrive!.readFileBase64(name));
  if (!result.ok) throw new Error(result.message || 'Não consegui ler o arquivo do Drive.');
  if (result.message === 'not-found') return null;
  if (!result.data) throw new Error('O arquivo de sincronização está vazio.');
  const binary = atob(result.data);
  return Uint8Array.from(binary, (character) => character.charCodeAt(0));
}

export function gravarArquivoAndroidDrive(name: AndroidDriveSyncFile, bytes: Uint8Array): void {
  if (!androidDriveTemPasta()) throw new Error('Vincule uma pasta do Google Drive neste aparelho primeiro.');
  const result = decodeResult(window.jarvisAndroidDrive!.writeFileBase64(name, bytesToBase64(bytes)));
  if (!result.ok) throw new Error(result.message || 'Não consegui gravar o arquivo no Drive.');
}
