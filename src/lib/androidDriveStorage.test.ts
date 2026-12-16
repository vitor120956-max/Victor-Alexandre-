import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  androidDriveDisponivel,
  androidDriveTemPasta,
  criarPastaSincronizacaoAndroidDrive,
  gravarArquivoAndroidDrive,
  lerArquivoAndroidDrive,
} from './androidDriveStorage';

function installBridge(overrides: Partial<Window['jarvisAndroidDrive']> = {}) {
  let saved = '';
  const bridge = {
    available: () => true,
    hasFolder: () => true,
    folderLabel: () => 'JARVIS-SYNC',
    chooseFolder: () => undefined,
    chooseParentAndCreateSyncFolder: () => undefined,
    readFileBase64: () => JSON.stringify({ ok: true, message: 'not-found' }),
    writeFileBase64: (_name: string, encoded: string) => {
      saved = encoded;
      return JSON.stringify({ ok: true, message: 'ok' });
    },
    ...overrides,
  };
  vi.stubGlobal('window', { jarvisAndroidDrive: bridge });
  return { bridge, getSaved: () => saved };
}

afterEach(() => vi.unstubAllGlobals());

describe('ponte SAF cifrada do Android', () => {
  it('usa só a ponte nativa quando ela declara origem local e permissão de pasta', () => {
    installBridge();
    expect(androidDriveDisponivel()).toBe(true);
    expect(androidDriveTemPasta()).toBe(true);
  });

  it('solicita ao bridge SAF a criação da pasta no local escolhido pelo usuário', () => {
    const create = vi.fn();
    installBridge({ chooseParentAndCreateSyncFolder: create });
    criarPastaSincronizacaoAndroidDrive();
    expect(create).toHaveBeenCalledOnce();
  });

  it('transporta bytes opacos nos dois sentidos e trata ausência de cópia', () => {
    const { getSaved } = installBridge({
      readFileBase64: () => JSON.stringify({ ok: true, message: 'ok', data: btoa('ciphertext-only') }),
    });
    const bytes = lerArquivoAndroidDrive('jarvis-shared-data.enc');
    if (!bytes) throw new Error('Expected the mocked ciphertext file to exist.');
    expect(new TextDecoder().decode(bytes)).toBe('ciphertext-only');
    gravarArquivoAndroidDrive('jarvis-shared-vault.enc', new TextEncoder().encode('vault-ciphertext'));
    expect(atob(getSaved())).toBe('vault-ciphertext');
  });

  it('não confunde ausência do arquivo com erro nativo', () => {
    installBridge();
    expect(lerArquivoAndroidDrive('jarvis-shared-data.enc')).toBeNull();
  });
});
