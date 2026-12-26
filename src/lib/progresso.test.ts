import { describe, expect, it } from 'vitest';
import { avisoDaSituacao, formatarDecorrido, rotuloDoPedido, situacao, LIMITE_PADRAO_S } from './progresso';

describe('progresso do chat', () => {
  it('mostra tempo decorrido em mm:ss, nunca negativo', () => {
    expect(formatarDecorrido(0)).toBe('00:00');
    expect(formatarDecorrido(7_000)).toBe('00:07');
    expect(formatarDecorrido(83_000)).toBe('01:23');
    expect(formatarDecorrido(725_000)).toBe('12:05');
    expect(formatarDecorrido(-500)).toBe('00:00');
  });

  it('deduz o rótulo e o limite do pedido', () => {
    expect(rotuloDoPedido('arruma o pc').rotulo).toContain('Arrumando');
    expect(rotuloDoPedido('arruma o pc').limiteSegundos).toBe(300);
    expect(rotuloDoPedido('desfaz a última limpeza').rotulo).toContain('Desfazendo');
    expect(rotuloDoPedido('desfaz a última limpeza').limiteSegundos).toBe(180);
    expect(rotuloDoPedido('analisar texto: a vida é bela').rotulo).toContain('Lendo');
    expect(rotuloDoPedido('qualquer outra coisa').rotulo).toContain('Procurando');
    expect(rotuloDoPedido('').limiteSegundos).toBeGreaterThan(0);
  });

  it('marca demorando em 40% do limite e estourou no limite', () => {
    expect(situacao(1_000, 300)).toBe('trabalhando');
    expect(situacao(120_000, 300)).toBe('demorando');
    expect(situacao(300_000, 300)).toBe('estourou');
    // Limite zero ou negativo não pode virar divisão por zero.
    expect(situacao(1_000, 0)).toBe('estourou');
  });

  it('o aviso diz o limite real, sem inventar previsão', () => {
    expect(avisoDaSituacao(1_000, 300)).toBe('Limite desta skill: 300 s.');
    expect(avisoDaSituacao(200_000, 300)).toContain('Ainda rodando');
    expect(avisoDaSituacao(400_000, 300)).toContain('Passou do limite de 300 s');
    expect(avisoDaSituacao(400_000, 300)).toContain('API');
  });
});

// 0.95.15 — "jarvis tem atualização?" e "aplica a atualização" não podem cair no
// rótulo genérico: o limite real do servidor é 120 s (verificar), 600 s
// (preparar) e 300 s (aplicar) — nunca os 120 s do padrão para tudo.
describe('atualização tem rótulo e limite próprios', () => {
  it('reconhece os pedidos de atualização do dono', () => {
    for (const pedido of ['jarvis tem atualização?', 'atualiza o jarvis', 'aplica a atualização', 'reinicia o jarvis']) {
      const { rotulo, limiteSegundos } = rotuloDoPedido(pedido);
      expect(rotulo).toBe('Atualizando o JARVIS');
      expect(limiteSegundos).toBeGreaterThanOrEqual(600);
    }
  });

  it('o limite é o do servidor, não o padrão de 120 s', () => {
    // `atualizacao.preparar` tem timeout_seconds=600 no registro; antes a tela
    // avisava "Passou do limite de 120 s" enquanto ainda baixava.
    expect(rotuloDoPedido('atualiza o jarvis').limiteSegundos).not.toBe(LIMITE_PADRAO_S);
  });
});

describe('Google Workspace mostra o progresso e limite da skill', () => {
  it('reconhece a conexão e não declara travamento aos 120 segundos', () => {
    const progresso = rotuloDoPedido('Conecte o Google Workspace ao JARVIS.');
    expect(progresso).toEqual({ rotulo: 'Configurando Google Workspace', limiteSegundos: 1200 });
    expect(avisoDaSituacao(139_000, progresso.limiteSegundos)).not.toContain('Passou do limite');
  });
});
