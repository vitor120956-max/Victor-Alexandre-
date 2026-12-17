import { normalizeText } from './utils';
import type { GoogleDriveFinanceLedger } from './api';

export type ComandoFinanceiro =
  | { tipo: 'saldo'; valorCentavos: number }
  | { tipo: 'receita'; valorCentavos: number; descricao: string; categoria: string; data: string }
  | { tipo: 'despesa'; valorCentavos: number; descricao: string; categoria: string; data: string }
  | { tipo: 'relatorio'; periodo: 'dia' | 'mes' }
  | { tipo: 'confirmar' }
  | { tipo: 'cancelar' };

function dataLocal(date = new Date()): string {
  const ano = date.getFullYear();
  const mes = String(date.getMonth() + 1).padStart(2, '0');
  const dia = String(date.getDate()).padStart(2, '0');
  return `${ano}-${mes}-${dia}`;
}

function extrairValorCentavos(text: string): { centavos: number; inicio: number; fim: number } | null {
  const match = /(?:R\$\s*)?(-?\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|-?\d+(?:[,.]\d{1,2})?)/i.exec(text);
  if (!match || match.index === undefined) return null;
  const bruto = match[1];
  let normalizado: string;
  if (bruto.includes(',')) normalizado = bruto.replace(/\./g, '').replace(',', '.');
  else if (/^-?\d{1,3}(?:\.\d{3})+$/.test(bruto)) normalizado = bruto.replace(/\./g, '');
  else normalizado = bruto.replace(',', '.');
  const reais = Number(normalizado);
  if (!Number.isFinite(reais) || Math.abs(reais) > 10_000_000_000) return null;
  return { centavos: Math.round(reais * 100), inicio: match.index, fim: match.index + match[0].length };
}

export function analisarComandoFinanceiro(raw: string, agora = new Date()): ComandoFinanceiro | null {
  const text = normalizeText(raw).replace(/[.!?]+$/g, '').trim();
  if (/^(?:confirmar|confirma|pode salvar|salvar lancamento)$/.test(text)) return { tipo: 'confirmar' };
  if (/^(?:cancelar|cancela|nao|corrigir)$/.test(text)) return { tipo: 'cancelar' };
  if (/^(?:quanto gastei|quanto ganhei|resumo financeiro|resumo de gastos).*(?:hoje|dia)$/.test(text)
    || /^(?:quanto gastei|quanto ganhei|resumo financeiro|resumo de gastos) hoje$/.test(text)) return { tipo: 'relatorio', periodo: 'dia' };
  if (/^(?:quanto gastei|quanto ganhei|resumo financeiro|resumo de gastos).*(?:mes|mensal)$/.test(text)) return { tipo: 'relatorio', periodo: 'mes' };
  if (/^(?:saldo|saldo atual|meu saldo|saldo da conta)\b/.test(text)) {
    const amount = extrairValorCentavos(text);
    return amount ? { tipo: 'saldo', valorCentavos: amount.centavos } : null;
  }

  const amount = extrairValorCentavos(text);
  if (!amount || amount.centavos <= 0) return null;
  const prefixo = text.slice(0, amount.inicio).trim();
  const resto = text.slice(amount.fim).trim();
  const tipoReceita = /\b(?:adicionar|adicione|lancar|lance|recebi|entrou|ganhei|salario|renda)\b/.test(prefixo);
  const tipoDespesa = /\b(?:gastei|paguei|comprei|despesa|gasto|gastar)\b/.test(prefixo);
  if (!tipoReceita && !tipoDespesa) return null;
  const tipo = tipoReceita ? 'receita' : 'despesa';
  const descricaoBruta = (prefixo + ' ' + resto)
    .replace(/\b(?:adicionar|adicione|lancar|lance|recebi|entrou|ganhei|gastei|paguei|comprei|despesa|gasto|gastar|r\$|valor|de|do|da|em|com|para|meu|minha|uma|um|no|na|salario|renda)\b/gi, ' ')
    .replace(/\s+/g, ' ').trim();
  const descricao = descricaoBruta || (tipo === 'receita' ? 'Salário' : 'Despesa');
  const data = /\bontem\b/.test(text)
    ? dataLocal(new Date(agora.getTime() - 86_400_000))
    : dataLocal(agora);
  const categoria = tipo === 'receita' && /\bsalario\b/.test(text) ? 'Salário' : 'Geral';
  return { tipo, valorCentavos: amount.centavos, descricao: descricao.slice(0, 180), categoria, data };
}

export function moedaBRL(centavos: number): string {
  return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(centavos / 100);
}

export function resumirFinanceiro(livro: GoogleDriveFinanceLedger, agora = new Date()) {
  const hoje = dataLocal(agora);
  const mes = hoje.slice(0, 7);
  const soma = (lancamentos: GoogleDriveFinanceLedger['lancamentos'], tipo: 'receita' | 'despesa') =>
    lancamentos.filter((item) => item.tipo === tipo).reduce((total, item) => total + item.valor_centavos, 0);
  const dia = livro.lancamentos.filter((item) => item.data === hoje);
  const mesAtual = livro.lancamentos.filter((item) => item.data.startsWith(mes));
  const limite = Date.parse(livro.saldo_inicial_em);
  const movimentosDepoisDoSaldo = livro.lancamentos.filter((item) => Date.parse(item.criado_em) > limite);
  const estimado = livro.saldo_inicial_centavos
    + soma(movimentosDepoisDoSaldo, 'receita')
    - soma(movimentosDepoisDoSaldo, 'despesa');
  return {
    estimado,
    dia: { receitas: soma(dia, 'receita'), despesas: soma(dia, 'despesa') },
    mes: { receitas: soma(mesAtual, 'receita'), despesas: soma(mesAtual, 'despesa') },
  };
}

export function livroFinanceiroVazio(agora = new Date()): GoogleDriveFinanceLedger {
  return {
    schema: 1,
    saldo_inicial_centavos: 0,
    data_saldo_inicial: dataLocal(agora),
    saldo_inicial_em: agora.toISOString(),
    lancamentos: [],
  };
}
