import { describe, expect, it } from 'vitest';
import { lerOpcoesDoEspelho, lerSaudeDoEspelho } from './opcoesEspelho';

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

describe('lerSaudeDoEspelho', () => {
  it('sem espelho na resposta não há bloco para mostrar', () => {
    expect(lerSaudeDoEspelho({})).toBeNull();
    expect(lerSaudeDoEspelho(null)).toBeNull();
    expect(lerSaudeDoEspelho({ espelho: { aberto: false, saude: 'fechado' } })).toBeNull();
  });

  it('espelho estável mostra a taxa de quadros e o perfil', () => {
    const estado = lerSaudeDoEspelho({
      espelho: { aberto: true, saude: 'ok', qps: [29, 30, 28], pulados: [0, 0, 0], perfil: 'leve', reaberturas: 0 },
    });

    expect(estado).toEqual({
      aberto: true,
      saude: 'ok',
      titulo: 'Espelho aberto e estável',
      detalhe: '28 quadros por segundo · perfil leve',
      atencao: false,
    });
  });

  it('queda de quadros aparece com o mínimo e os quadros pulados', () => {
    const estado = lerSaudeDoEspelho({
      espelho: { aberto: true, saude: 'ok', qps: [30, 12, 9, 11], pulados: [0, 3, 5, 2], perfil: 'leve', reaberturas: 0 },
    });

    expect(estado?.detalhe).toBe('11 quadros por segundo (mínimo 9) · 10 quadros pulados · perfil leve');
  });

  it('queda de conexão e imagem quebrada pedem atenção', () => {
    const caido = lerSaudeDoEspelho({ espelho: { aberto: false, saude: 'caido', motivo: 'WARN: Device disconnected' } });
    const degradado = lerSaudeDoEspelho({ espelho: { aberto: true, saude: 'degradado', qps: [7], pulados: [4] } });

    expect(caido?.atencao).toBe(true);
    expect(caido?.titulo).toBe('A conexão do espelho caiu');
    expect(caido?.detalhe).toBe('WARN: Device disconnected');
    expect(degradado?.atencao).toBe(true);
  });

  it('reabertura e desistência entram no detalhe', () => {
    const recuperando = lerSaudeDoEspelho({ espelho: { aberto: false, saude: 'recuperando', reaberturas: 1 } });
    const desistiu = lerSaudeDoEspelho({ espelho: { aberto: false, saude: 'desistiu', reaberturas: 2, motivo: 'Invalid NAL' } });

    expect(recuperando?.atencao).toBe(false);
    expect(recuperando?.detalhe).toBe('reaberto 1×');
    expect(desistiu?.atencao).toBe(true);
    expect(desistiu?.detalhe).toBe('reaberto 2×');
  });

  it('saúde desconhecida não vira valor inventado', () => {
    expect(lerSaudeDoEspelho({ espelho: { aberto: true, saude: 'otimo' } })?.saude).toBe('ok');
    expect(lerSaudeDoEspelho({ espelho: { aberto: false, saude: 'otimo' } })).toBeNull();
  });
});
