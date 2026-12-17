import { describe, expect, it } from 'vitest';
import { analisarComandoFinanceiro, livroFinanceiroVazio, resumirFinanceiro } from './financeiro';

const agora = new Date('2026-12-11T15:00:00.000Z');

describe('comandos financeiros', () => {
  it('interpreta saldo, incluindo zero e saldo negativo', () => {
    expect(analisarComandoFinanceiro('saldo atual é R$ 0,00', agora)).toEqual({ tipo: 'saldo', valorCentavos: 0 });
    expect(analisarComandoFinanceiro('meu saldo R$ -1.250,35', agora)).toEqual({ tipo: 'saldo', valorCentavos: -125035 });
  });

  it('interpreta salário e despesa em centavos, com datas locais', () => {
    expect(analisarComandoFinanceiro('adicionar salário R$ 3.500,00', agora)).toMatchObject({
      tipo: 'receita', valorCentavos: 350000, descricao: 'Salário', categoria: 'Salário', data: '2026-12-11',
    });
    expect(analisarComandoFinanceiro('gastei R$ 42,50 em mercado ontem', agora)).toMatchObject({
      tipo: 'despesa', valorCentavos: 4250, descricao: 'mercado ontem', categoria: 'Geral', data: '2026-12-10',
    });
    expect(analisarComandoFinanceiro('gastei R$ 0,00 em mercado', agora)).toBeNull();
  });

  it('não executa escrita sem comando explícito de confirmação e reconhece cancelamento', () => {
    expect(analisarComandoFinanceiro('confirmar', agora)).toEqual({ tipo: 'confirmar' });
    expect(analisarComandoFinanceiro('cancelar', agora)).toEqual({ tipo: 'cancelar' });
    expect(analisarComandoFinanceiro('paguei a conta', agora)).toBeNull();
  });

  it('inicia em saldo zero e calcula o saldo estimado apenas pelos movimentos posteriores à referência', () => {
    const livro = livroFinanceiroVazio(agora);
    expect(resumirFinanceiro(livro, agora).estimado).toBe(0);
    livro.saldo_inicial_centavos = 100_000;
    livro.lancamentos = [
      { id: 'antigo', tipo: 'receita', valor_centavos: 50_000, descricao: 'anterior', categoria: 'Geral', conta: 'Principal', data: '2026-12-11', criado_em: '2026-12-11T14:59:59.000Z' },
      { id: 'depois', tipo: 'despesa', valor_centavos: 12_500, descricao: 'depois', categoria: 'Geral', conta: 'Principal', data: '2026-12-11', criado_em: '2026-12-11T15:00:01.000Z' },
    ];
    expect(resumirFinanceiro(livro, agora).estimado).toBe(87_500);
  });
});
