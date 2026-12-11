import { describe, expect, it } from 'vitest';
import { LIMITE_DO_PEDACO, dividirParaFalar } from './fala';

describe('dividirParaFalar', () => {
  it('devolve a frase curta inteira', () => {
    expect(dividirParaFalar('Pronto, feito.')).toEqual(['Pronto, feito.']);
  });

  it('texto vazio não vira pedaço', () => {
    expect(dividirParaFalar('')).toEqual([]);
    expect(dividirParaFalar('   \n  ')).toEqual([]);
  });

  it('junta frases curtas até o limite', () => {
    expect(dividirParaFalar('Oi. Tudo bem? Sim.', 40)).toEqual(['Oi. Tudo bem? Sim.']);
  });

  it('separa quando a próxima frase não cabe', () => {
    expect(dividirParaFalar('Primeira frase. Segunda frase.', 20)).toEqual(['Primeira frase.', 'Segunda frase.']);
  });

  it('não quebra número com ponto', () => {
    expect(dividirParaFalar('A cotação está em 3.5 reais.', 40)).toEqual(['A cotação está em 3.5 reais.']);

    const pedacos = dividirParaFalar('A cotação está em 3.5 reais.', 12);
    expect(pedacos).toEqual(['A cotação', 'está em 3.5', 'reais.']);
    expect(pedacos.some((p) => p.endsWith('3.'))).toBe(false);
  });

  it('nenhum pedaço passa do limite e nenhuma palavra some', () => {
    const texto = Array.from({ length: 120 }, (_, i) => `palavra${i}`).join(' ');
    const pedacos = dividirParaFalar(texto, 50);

    expect(pedacos.every((p) => p.length <= 50)).toBe(true);
    expect(pedacos.join(' ')).toBe(texto);
  });

  it('frase enorme sem pontuação é quebrada por palavra', () => {
    const pedacos = dividirParaFalar('a'.repeat(10) + ' ' + 'b'.repeat(10) + ' ' + 'c'.repeat(10), 25);

    expect(pedacos).toEqual([`${'a'.repeat(10)} ${'b'.repeat(10)}`, 'c'.repeat(10)]);
  });

  it('tira marcação que o navegador leria como pontuação', () => {
    expect(dividirParaFalar('Use `npm run build` • depois **reinicie**')).toEqual(['Use npm run build depois reinicie']);
  });

  it('o limite padrão é o da fala', () => {
    expect(LIMITE_DO_PEDACO).toBe(180);
  });
});
