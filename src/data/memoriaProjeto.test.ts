import { describe, expect, it } from 'vitest';
import type { MemoryNote } from '../types';
import { incluirMemoriaProjeto, MEMORIA_PROJETO_VOZ } from './memoriaProjeto';

const notaPessoal: MemoryNote = {
  id: 'nota-pessoal',
  content: 'Preferência do usuário que deve continuar preservada.',
  tag: 'Pessoal',
  createdAt: '2026-12-10T12:00:00.000Z',
};

describe('memória operacional do projeto', () => {
  it('acrescenta a regra de voz sem apagar notas existentes', () => {
    const result = incluirMemoriaProjeto([notaPessoal]);

    expect(result).toEqual([MEMORIA_PROJETO_VOZ, notaPessoal]);
  });

  it('é idempotente e não duplica uma memória já migrada', () => {
    const existing = [notaPessoal, MEMORIA_PROJETO_VOZ];

    expect(incluirMemoriaProjeto(existing)).toBe(existing);
  });
});
