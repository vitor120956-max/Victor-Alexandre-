import { describe, expect, it, beforeEach } from 'vitest';
import {
  definirRelogio,
  finalizarSessao,
  iniciarSessao,
  limparSessao,
  registrarEvento,
  registrarPedido,
  sessaoAtual,
  ROTA_POR_ETAPA,
} from './vozAgenteDiagnostico';

let now: number;
beforeEach(() => {
  now = 1_000_000;
  definirRelogio(() => now);
  iniciarSessao();
});

describe('agente de diagnóstico da voz — sessão', () => {
  it('registra eventos com timestamp relativo ao início da sessão', () => {
    registrarEvento('ativacao', 'orbe.alternarOrb', 'ok');
    now += 500;
    registrarEvento('reconhecimento', 'navegador.onresult', 'ok', { texto: 'abrir chrome' });
    const eventos = sessaoAtual()!.eventos;
    expect(eventos[0].t).toBe(0);
    expect(eventos[1].t).toBe(500);
    expect(eventos[1].texto).toBe('abrir chrome');
  });

  it('sem sessão, registrarEvento não grava e devolve null', () => {
    limparSessao();
    expect(registrarEvento('ativacao', 'x', 'ok')).toBeNull();
    expect(finalizarSessao().total).toBe(0);
  });
});

describe('análise — o que funcionou e o que não', () => {
  it('separa etapas que funcionaram das que falharam', () => {
    registrarEvento('ativacao', 'orbe', 'ok');
    registrarEvento('reconhecimento', 'navegador', 'ok', { texto: 'abrir chrome' });
    registrarEvento('falha', 'vozDiagnostico', 'falhou', { detalhe: 'sem permissão' });
    const r = finalizarSessao();
    expect(r.oQueFuncionou.map((e) => e.etapa)).toEqual(['ativacao', 'reconhecimento']);
    expect(r.oQueNaoFuncionou.map((e) => e.etapa)).toEqual(['falha']);
  });

  it('mapeia a rota por etapa (qual rota cada etapa usa)', () => {
    registrarEvento('ativacao', 'orbe.alternarOrb', 'ok');
    registrarEvento('reconhecimento', 'navegador.SpeechRecognition', 'ok');
    registrarEvento('envio', 'AppContext.enviarPorVoz', 'ok');
    const r = finalizarSessao();
    expect(r.rotaPorEtapa.ativacao).toBe('orbe.alternarOrb');
    expect(r.rotaPorEtapa.reconhecimento).toBe('navegador.SpeechRecognition');
    expect(r.rotaPorEtapa.envio).toBe('AppContext.enviarPorVoz');
  });

  it('o resumo conta etapas funcionadas, não funcionadas e fora de contexto', () => {
    registrarEvento('ativacao', 'orbe', 'ok');
    registrarEvento('falha', 'vozDiagnostico', 'falhou');
    registrarEvento('contexto', 'escuta.desligar', 'fora-contexto', { detalhe: 'comando pendente' });
    const r = finalizarSessao();
    expect(r.resumo).toContain('1 etapa(s) funcionaram');
    expect(r.resumo).toContain('1 não funcionaram');
    expect(r.resumo).toContain('1 fora de contexto');
  });
});

describe('análise — ordem pedida vs execução', () => {
  it('ordem seguida quando os envio/resposta casam com os pedidos', () => {
    registrarPedido('abrir chrome', 'falado');
    registrarPedido('resumo do dia', 'digitado');
    registrarEvento('envio', 'AppContext.enviarPorVoz', 'ok', { texto: 'abrir chrome', origem: 'falado' });
    registrarEvento('envio', 'AppContext.sendMessage', 'ok', { texto: 'resumo do dia', origem: 'digitado' });
    const r = finalizarSessao();
    expect(r.ordem.ordemSeguida).toBe(true);
    expect(r.ordem.perdidos).toHaveLength(0);
    expect(r.ordem.desordenado).toBeNull();
  });

  it('detecta pedido perdido quando não foi executado', () => {
    registrarPedido('abrir chrome', 'falado');
    registrarPedido('resumo do dia', 'digitado');
    registrarEvento('envio', 'AppContext.enviarPorVoz', 'ok', { texto: 'abrir chrome', origem: 'falado' });
    const r = finalizarSessao();
    expect(r.ordem.ordemSeguida).toBe(false);
    expect(r.ordem.perdidos.map((p) => p.texto)).toEqual(['resumo do dia']);
  });

  it('detecta execução desordenada (saiu da ordem pedida)', () => {
    registrarPedido('abrir chrome', 'falado');
    registrarPedido('resumo do dia', 'digitado');
    registrarEvento('envio', 'AppContext.enviarPorVoz', 'ok', { texto: 'resumo do dia', origem: 'digitado' });
    const r = finalizarSessao();
    expect(r.ordem.ordemSeguida).toBe(false);
    expect(r.ordem.desordenado?.texto).toBe('resumo do dia');
  });

  it('compara texto tolerante a caixa e espaços', () => {
    registrarPedido('Abrir Chrome', 'falado');
    registrarEvento('envio', 'AppContext.enviarPorVoz', 'ok', { texto: 'abrir chrome', origem: 'falado' });
    const r = finalizarSessao();
    expect(r.ordem.ordemSeguida).toBe(true);
  });

  it('sem pedidos, não há ordem a violar', () => {
    registrarEvento('resposta', 'AppContext', 'ok', { texto: 'pronto' });
    const r = finalizarSessao();
    expect(r.ordem.ordemSeguida).toBe(true);
    expect(r.ordem.pedidos).toHaveLength(0);
  });
});

describe('ROTA_POR_ETAPA', () => {
  it('expõe a rota esperada de cada etapa do fluxo do PC', () => {
    expect(ROTA_POR_ETAPA.reconhecimento).toContain('Web Speech API');
    expect(ROTA_POR_ETAPA.envio).toContain('enviarPorVoz');
    expect(ROTA_POR_ETAPA.resposta).toContain('TTS');
    expect(ROTA_POR_ETAPA.falha).toContain('vozDiagnostico');
  });
});
