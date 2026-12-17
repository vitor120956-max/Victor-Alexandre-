import { describe, expect, it } from 'vitest';
import { criptografarSyncDrive, descriptografarSyncDrive } from './driveSyncCrypto';

const SENHA = 'frase privada para sincronizar o JARVIS';

describe('cópia cifrada do Drive', () => {
  it('cifra o estado completo e o recupera com a frase-senha correta', async () => {
    const dados = {
      version: 1,
      tasks: [{ id: 'task-1', title: 'Conteúdo privado de teste' }],
      notes: [{ id: 'note-1', content: 'memória confidencial' }],
      automations: [],
      messages: [],
      preferences: { name: 'Pessoa' },
      activities: [],
      focus: { status: 'idle' },
    };
    const cifrado = await criptografarSyncDrive(dados, SENHA);
    expect(new TextDecoder().decode(cifrado)).not.toContain('Conteúdo privado de teste');
    expect(await descriptografarSyncDrive<typeof dados>(cifrado, SENHA)).toEqual(dados);
  });

  it('rejeita senha incorreta, pacote adulterado e senha curta', async () => {
    const cifrado = await criptografarSyncDrive({ version: 1 }, SENHA);
    await expect(descriptografarSyncDrive(cifrado, 'outra frase incorreta')).rejects.toThrow('Senha incorreta');
    const adulterado = new Uint8Array(cifrado);
    adulterado[adulterado.length - 1] ^= 1;
    await expect(descriptografarSyncDrive(adulterado, SENHA)).rejects.toThrow();
    await expect(criptografarSyncDrive({}, 'abcde')).rejects.toThrow('pelo menos 6 caracteres');
    const senhaMinima = await criptografarSyncDrive({ ok: true }, 'abc123');
    expect(await descriptografarSyncDrive(senhaMinima, 'abc123')).toEqual({ ok: true });
  });
});
