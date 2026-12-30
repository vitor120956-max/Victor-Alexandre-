import { describe, expect, it, vi } from 'vitest';
import { autorizacaoParaConfirmar, pendenciaDeConfirmacao, respostaAfirmaConfirmacao, respostaConfirmacaoAberturaApp, respostaConfirmacaoEnvioWhatsApp } from './confirmacao';

describe('confirmação do chat', () => {
  it('registra o pedido original só quando o agente pede confirmação', () => {
    expect(pendenciaDeConfirmacao('confirmar', 'abrir site youtube no pc')).toEqual({
      pedido: 'abrir site youtube no pc',
    });
    expect(pendenciaDeConfirmacao('executado', 'desligar o pc')).toBeNull();
  });

  it.each(['sim', 'sim,', 'sim, pode', 'pode', 'pd', 'pod', 'pode sim', 'isso', 'ok', 'confirmo', 'autorizo'])('reconhece “%s” como confirmação', (texto) => {
    expect(respostaAfirmaConfirmacao(texto)).toBe(true);
  });

  it.each(['não', 'nao', 'talvez', 'abre o YouTube no PC', 'pode abrir o Gmail', 'sim, pode desligar', 'sim, mas não'])('não aceita “%s” como confirmação', (texto) => {
    expect(respostaAfirmaConfirmacao(texto)).toBe(false);
  });
});

describe('confirmação falada para abrir app', () => {
  it.each(['sim', 'sim, pode', 'pode', 'pd', 'pod', 'pode sim', 'isso', 'ok'])('aceita “%s”', (texto) => {
    expect(respostaConfirmacaoAberturaApp(texto)).toBe('confirmar');
  });

  it.each(['não', 'nao', 'cancelar', 'cancela'])('cancela com “%s”', (texto) => {
    expect(respostaConfirmacaoAberturaApp(texto)).toBe('cancelar');
  });

  it.each(['sim, pode abrir', 'pode desligar', 'talvez', 'abrir YouTube'])('não trata “%s” como confirmação/cancelamento', (texto) => {
    expect(respostaConfirmacaoAberturaApp(texto)).toBeNull();
  });
});

describe('confirmação falada para enviar WhatsApp', () => {
  it.each(['sim', 'sim.', 'sim pode enviar', 'sim, pode enviar!'])('aceita apenas o “sim” explícito: %s', (texto) => {
    expect(respostaConfirmacaoEnvioWhatsApp(texto)).toBe('confirmar');
  });

  it.each(['não', 'nao', 'cancelar'])('permite cancelar com “%s”', (texto) => {
    expect(respostaConfirmacaoEnvioWhatsApp(texto)).toBe('cancelar');
  });

  it.each(['ok', 'pode', 'isso', 'sim pode', 'manda', 'sim, envie a mensagem', 'talvez'])('não envia com confirmação vaga “%s”', (texto) => {
    expect(respostaConfirmacaoEnvioWhatsApp(texto)).toBeNull();
  });
});

describe('autorizacaoParaConfirmar', () => {
  it('no modo dono manda vazio, para o servidor preencher na própria máquina', () => {
    expect(autorizacaoParaConfirmar(true, 'token-da-tela')).toBe('');
    expect(autorizacaoParaConfirmar(true, '')).toBe('');
    expect(autorizacaoParaConfirmar(true, null)).toBe('');
  });

  it('sem modo dono manda o token que está na tela', () => {
    expect(autorizacaoParaConfirmar(false, 'abc123')).toBe('abc123');
    expect(autorizacaoParaConfirmar(false, '  abc123  ')).toBe('abc123');
    expect(autorizacaoParaConfirmar(false, undefined)).toBe('');
  });

  it('não existe caminho que devolva texto de conversa como token', () => {
    // Guarda contra a regressão da 0.74.0: a confirmação mandava "sim, pode".
    const texto = 'sim, pode';
    expect(autorizacaoParaConfirmar(true, texto)).toBe('');
    expect(autorizacaoParaConfirmar(false, texto)).toBe(texto);
    // sem modo dono o valor é o campo do token, nunca a mensagem do chat
    expect(autorizacaoParaConfirmar(false, '') === '').toBe(true);
  });
});

// --- 0.77.0: chaves de IA pela tela -------------------------------------
// O teste que importa não é "o cartão aparece": é que nada da chave fique
// guardado no navegador. A chave vai uma vez para a API local e é esquecida.

describe('chaves de IA', () => {
  it('a lista de mascaradas não contém chave utilizável', async () => {
    const { __mascararParaTeste } = await import('./api');
    const chave = 'gsk_AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA';
    const mascarada = __mascararParaTeste(chave);
    expect(mascarada).not.toBe(chave);
    expect(mascarada).not.toContain(chave);
    expect(mascarada.length).toBeLessThan(chave.length);
  });

  it('as funções de chave nunca gravam em localStorage', async () => {
    // O ambiente do vitest é node: não existe `Storage`. Um localStorage falso
    // serve para provar que ninguém chama `setItem` com a chave.
    const gravar = vi.fn();
    vi.stubGlobal('localStorage', { setItem: gravar, getItem: vi.fn(), removeItem: vi.fn() });
    const { getChavesIA } = await import('./api');
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({
      ok: true, quantidade: 1, mascaradas: ['gsk_a…BkXV'], provedor: 'Groq',
      base: 'https://api.groq.com/openai/v1', modelo: 'llama-3.3-70b-versatile',
      local: false, arquivo: 'D:/JARVIS/.env', maximo: 10, podeEditar: true,
    }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    const estado = await getChavesIA();
    expect(estado.quantidade).toBe(1);
    expect(gravar).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });
});
