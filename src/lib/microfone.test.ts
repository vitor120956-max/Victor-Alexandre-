import { beforeEach, describe, expect, it, vi } from 'vitest';
import { donoDoMicrofone, liberarMicrofone, novoNomeDeMicrofone, pedirMicrofone } from './microfone';

describe('o microfone tem um dono por vez', () => {
  beforeEach(() => {
    // Cada teste começa sem dono: o módulo é um singleton de página.
    for (let indice = 1; indice <= 50; indice += 1) {
      liberarMicrofone(`voz-${indice}`);
      liberarMicrofone(`escuta-${indice}`);
      liberarMicrofone(`medicao-${indice}`);
    }
  });

  it('começa sem dono', () => {
    expect(donoDoMicrofone()).toBeNull();
  });

  it('quem pede vira o dono', () => {
    pedirMicrofone('voz-1', () => undefined);
    expect(donoDoMicrofone()).toBe('voz-1');
    liberarMicrofone('voz-1');
  });

  it('o segundo dono expulsa o primeiro, e o primeiro é avisado uma vez', () => {
    const perder = vi.fn();
    pedirMicrofone('voz-1', perder);
    pedirMicrofone('escuta-2', () => undefined);

    expect(perder).toHaveBeenCalledTimes(1);
    expect(donoDoMicrofone()).toBe('escuta-2');
    liberarMicrofone('escuta-2');
  });

  it('quem perdeu não solta o microfone do novo dono', () => {
    pedirMicrofone('voz-1', () => undefined);
    pedirMicrofone('escuta-2', () => undefined);

    // O hook que perdeu chama `liberarMicrofone` no próprio cleanup.
    liberarMicrofone('voz-1');

    expect(donoDoMicrofone()).toBe('escuta-2');
    liberarMicrofone('escuta-2');
  });

  it('pedir de novo com o mesmo nome não expulsa ninguém', () => {
    const perder = vi.fn();
    pedirMicrofone('voz-1', perder);
    pedirMicrofone('voz-1', perder);

    expect(perder).not.toHaveBeenCalled();
    expect(donoDoMicrofone()).toBe('voz-1');
    liberarMicrofone('voz-1');
  });

  it('um `aoPerder` que estoura não impede o novo dono de ficar com o microfone', () => {
    pedirMicrofone('voz-1', () => {
      throw new Error('já parado');
    });

    expect(() => pedirMicrofone('escuta-2', () => undefined)).not.toThrow();
    expect(donoDoMicrofone()).toBe('escuta-2');
    liberarMicrofone('escuta-2');
  });

  it('soltar sem ser dono não muda nada', () => {
    pedirMicrofone('voz-1', () => undefined);
    liberarMicrofone('voz-9');
    expect(donoDoMicrofone()).toBe('voz-1');
    liberarMicrofone('voz-1');
    expect(donoDoMicrofone()).toBeNull();
  });

  it('cada instância recebe um nome diferente', () => {
    const nomes = new Set([novoNomeDeMicrofone('voz'), novoNomeDeMicrofone('voz'), novoNomeDeMicrofone('escuta')]);
    expect(nomes.size).toBe(3);
  });
});
