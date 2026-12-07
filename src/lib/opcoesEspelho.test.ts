import { describe, expect, it } from 'vitest';
import { lerOpcoesDoEspelho } from './opcoesEspelho';

describe('lerOpcoesDoEspelho', () => {
  it('lê a orientação do aparelho e o teclado lembrado', () => {
    expect(lerOpcoesDoEspelho({ opcoes: { orientacao: 'horizontal', teclado: 'jogos' } })).toEqual({
      orientacao: 'horizontal',
      teclado: 'jogos',
    });
  });

  it('ignora o que o menu não tem, em vez de devolver valor inválido', () => {
    // O aparelho pode estar em 270° (paisagem para o outro lado) ou a leitura
    // pode ter falhado: o menu não inventa uma opção que não existe.
    expect(lerOpcoesDoEspelho({ opcoes: { orientacao: 'horizontal-270', teclado: 'jogos' } })).toEqual({
      teclado: 'jogos',
    });
    expect(lerOpcoesDoEspelho({ opcoes: { orientacao: 'desconhecida' } })).toEqual({});
    expect(lerOpcoesDoEspelho({ opcoes: { teclado: 'gamer' } })).toEqual({});
  });

  it('resposta sem `opcoes` (servidor antigo) não quebra a tela', () => {
    expect(lerOpcoesDoEspelho({})).toEqual({});
    expect(lerOpcoesDoEspelho({ opcoes: null })).toEqual({});
    expect(lerOpcoesDoEspelho(undefined)).toEqual({});
    expect(lerOpcoesDoEspelho('erro')).toEqual({});
  });

  it('não confunde tipo: número ou objeto onde deveria ser texto', () => {
    expect(lerOpcoesDoEspelho({ opcoes: { orientacao: 0, teclado: { nome: 'jogos' } } })).toEqual({});
  });
});
