import { describe, expect, it } from 'vitest';
import { montarRespostaAgente, respostaVeioDeSkill } from './agenteResposta';
import type { AgenteResultado } from './api';

function resultado(patch: Partial<AgenteResultado> = {}): AgenteResultado {
  return {
    ok: true,
    pedido: 'pedido',
    acao: 'nada',
    skill: null,
    confianca: 0,
    parametros: {},
    faltando: [],
    resposta: '',
    alternativas: [],
    fontes: [],
    avisos: [],
    limites: [],
    ...patch,
  };
}

describe('montarRespostaAgente', () => {
  it('junta resposta e avisos novos', () => {
    const texto = montarRespostaAgente(resultado({ resposta: 'Achei isto.', avisos: ['Fonte sem data.'] }));
    expect(texto).toBe('Achei isto.\n\nFonte sem data.');
  });

  it('não repete o aviso que já está dentro da resposta', () => {
    const aviso = 'Modo host exige o token de storage/host-token.txt.';
    const texto = montarRespostaAgente(
      resultado({ resposta: `Não achei skill nem receita, e a busca falhou: ${aviso}`, avisos: [aviso] }),
    );
    expect(texto.match(/Modo host exige/g)).toHaveLength(1);
  });

  it('ignora aviso vazio e resposta vazia', () => {
    expect(montarRespostaAgente(resultado({ resposta: '', avisos: ['', '  '] }))).toBe('');
  });

  it('mantém os dois avisos quando são diferentes da resposta', () => {
    const texto = montarRespostaAgente(resultado({ resposta: 'Ok.', avisos: ['Primeiro.', 'Segundo.'] }));
    expect(texto).toBe('Ok.\n\nPrimeiro.\n\nSegundo.');
  });
});

describe('respostaVeioDeSkill', () => {
  it('skill executada com texto responde pelo chat', () => {
    expect(respostaVeioDeSkill(resultado({ acao: 'executado', resposta: 'Feito.' }))).toBe(true);
    expect(respostaVeioDeSkill(resultado({ acao: 'criado', resposta: 'Criei.' }))).toBe(true);
    expect(respostaVeioDeSkill(resultado({ acao: 'guardado', resposta: 'Guardada.' }))).toBe(true);
    expect(respostaVeioDeSkill(resultado({ acao: 'biblioteca', resposta: 'Do livro.' }))).toBe(true);
  });

  it('confirmação vale mesmo sem texto: é o pedido de autorização', () => {
    expect(respostaVeioDeSkill(resultado({ acao: 'confirmar', resposta: '' }))).toBe(true);
  });

  it('sem skill, o modelo responde', () => {
    expect(respostaVeioDeSkill(resultado({ acao: 'nada' }))).toBe(false);
    expect(respostaVeioDeSkill(resultado({ acao: 'sugerir', confianca: 0.4 }))).toBe(false);
    // `nada` genérico (não achou skill/receita/web) continua indo ao modelo.
    expect(respostaVeioDeSkill(resultado({
      acao: 'nada',
      resposta: 'Não achei skill, receita nem web para este pedido.',
    }))).toBe(false);
  });

  it('skill que casou e recusou conta como resposta de skill, não vai ao modelo', () => {
    // Forma que o `_resolver` devolve quando a execução falha: acao `nada`,
    // mas com skill e confiança do casamento. Antes disto, o chat jogava a
    // recusa fora e o modelo inventava "não tenho essa habilidade".
    expect(respostaVeioDeSkill(resultado({
      acao: 'nada',
      confianca: 1.0,
      skill: { id: 'pc.microfone', nome: 'Diagnosticar e consertar o microfone do PC', categoria: 'PC', descricao: '' },
      resposta: 'A skill “Diagnosticar e consertar o microfone do PC” recusou o pedido: JARVIS_HOST_PC desligado',
    }))).toBe(true);
  });

  it('“falta um campo” só vale com confiança alta', () => {
    expect(respostaVeioDeSkill(resultado({ acao: 'faltando', confianca: 0.62 }))).toBe(true);
    expect(respostaVeioDeSkill(resultado({ acao: 'faltando', confianca: 0.31 }))).toBe(false);
  });
});
